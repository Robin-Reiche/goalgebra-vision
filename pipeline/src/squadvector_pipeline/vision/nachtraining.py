"""Selbst-etikettiertes Detektor-Nachtraining (Story 8.8) plus eigenes Gate.

Ein Mess- und Werkzeug-Modul wie ``auswahl_gate.py``, ``heuristik_gate.py``
und ``messbasis.py``: kein ``JobRunner``, kein Server, kein Schreiben nach
``data/cv/``. Geschrieben wird nach ``--arbeitsverzeichnis``, nach
``data/models/<slug>/`` und nach ``--ausgabe``.

Drei Teile hinter einem Einstieg:

1. **Pseudo-Labels.** Der vorhandene zero-shot-Detektor etikettiert das
   eigene Material selbst. Behalten wird nur, was die Konfidenz-Schwelle
   haelt, mit dem Fusspunkt auf der Rasenmaske steht UND nach der
   Projektion im Feldrechteck liegt. Was der Detektor uebersieht, traegt
   eine Blob-Suche in den Rasenkonturen nach (arXiv:2011.10336) — durch
   dieselben zwei Fusspunkt-Filter plus eine IoU-Pruefung gegen ALLE
   Detektions-Kandidaten des Frames.
2. **Training.** Reiner torch-Loop auf der vorhandenen Karte, ohne
   ``transformers.Trainer`` und damit ohne ``accelerate`` (nicht
   installiert). Der 80-Klassen-COCO-Kopf bleibt, trainiert wird auf die
   Klasse ``person``: nur so laedt ``_lade_detektor`` das Ergebnis ueber
   den unveraenderten Bestandspfad.
3. **Gate.** Eigener Entscheid gegen ``vision.nachtraining.gate_*``, mit
   UNVERAENDERTEM Tracker und ueber dieselben Loader und Bewerter wie
   ``auswahl_gate`` (importiert, nicht nachgebaut). ``run_auswahl_gate``
   selbst bleibt unberuehrt: sein Entscheid haengt an den nach AR-21
   eingefrorenen Schwellen von Story 8.2.

**Die GPU gehoert dem Training allein.** Dieses Modul nimmt bewusst keinen
Pipeline-Lock (Projektregel fuer Mess-Werkzeuge): waehrend des Trainings
darf kein ``cv-tracking``-Job laufen, sonst reisst der VRAM.

**Datenschutz:** die Labels sind Boxen ohne jede Personen-Referenz. Aus den
GSR-Annotationen liest der Gate-Lauf wie bisher nur ``track_id``,
``bbox_image`` und die Rolle. Weder Artefakt noch Herkunfts-Eintrag noch
Bericht traegt ``player_id`` oder Trikotnummer (AR-5, AD-3).

Die schweren Bibliotheken (cv2, torch, numpy, transformers, supervision)
werden erst im Aufruf importiert (AD-6), nie beim Modul-Import.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from squadvector_core.vision import VisionConfig, VisionConfigError

# Zero-shot-Referenz des gewaehlten Kandidaten b ueber DASSELBE Segment
# (Auswahl-Gate-Lauf 2026-07-25). Sie steht im Entscheid-Artefakt neben den
# neuen Werten, damit ein Leser den Fortschritt ohne zweiten Bericht sieht.
# Keine Schwelle, sondern ein gemessenes Ergebnis: die Schwellen dieser
# Story stehen ausschliesslich in configs/domain.yaml (AR-13).
REFERENZ_QUELLE = "implementation-artifacts/auswahl-gate-cv-modelle-kachel-4x2.json"
REFERENZ_PRECISION = 0.693407052642751
REFERENZ_RECALL = 0.6577163261132871
REFERENZ_BALL_PRECISION = 0.0
REFERENZ_BALL_FALSCH_POSITIV = 4486

# Herkunft des Trainingsmaterials. Alle 22 Dateien unter files/ stammen aus
# demselben Datensatz, und der steht unter CC BY 4.0 mit Attributionspflicht
# und der Auflage, Aenderungen zu benennen (LICENSE-DATA und ATTRIBUTION.md
# des Referenzmaterials). Ein darauf nachtrainiertes Gewicht ist ein
# abgeleitetes Werk dieses Materials, deshalb traegt jeder Eintrag in
# `trainingsmaterial` beides. Kommt Material aus einer anderen Quelle dazu,
# gehoert die Angabe an die Datei statt an dieses Modul.
# Ein Grund fuer beide OOM-Stellen: das Schieben auf die Karte und der
# Trainings-Loop scheitern am selben Speicher und verdienen dieselbe Antwort.
_OOM_GRUND = (
    "Der GPU-Speicher reicht nicht aus. Laeuft parallel ein "
    "cv-tracking-Job auf derselben Karte? Das Training nimmt bewusst keinen "
    "Lock und braucht die GPU allein. Sonst "
    "vision.nachtraining.batch_kacheln senken. Das Arbeitsverzeichnis mit den "
    "geschriebenen Kacheln bleibt erhalten, ein Neustart etikettiert sie neu "
    "und trainiert erneut."
)

MATERIAL_LIZENZ = "CC-BY-4.0"
MATERIAL_ATTRIBUTION = (
    "SoccerTrack v2 (Atom Scott, Ikuma Uchida, Kento Kuroda, Yufi Kim, "
    "Keisuke Fujii), https://atomscott.github.io/SoccerTrack-v2/, "
    "arXiv:2508.01802, CC BY 4.0 "
    "(https://creativecommons.org/licenses/by/4.0/). Aenderung gegenueber "
    "dem Original: aus den Bildern selbst erzeugte Pseudo-Labels und ein "
    "darauf nachtrainiertes Detektor-Gewicht."
)

LABEL_VERFAHREN = (
    "Selbst-etikettiert: Detektionen des zero-shot-Detektors ab "
    "label_min_konfidenz, gefiltert ueber die Rasenmaske am Fusspunkt und "
    "das ungeklemmt projizierte Feldrechteck, ergaenzt um eine Blob-Suche "
    "in den Rasenkonturen (arXiv:2011.10336) mit denselben zwei "
    "Fusspunkt-Filtern plus IoU-Pruefung gegen alle Detektions-Kandidaten "
    "des Frames. Kein fremder annotierter Datensatz."
)

TRAININGSDATEN = (
    "Selbst etikettiertes Pseudo-Label-Nachtraining auf eigenem Material, "
    "Basis COCO 2017"
)

LABELS_FILENAME = "labels.jsonl"
BILANZ_FILENAME = "bilanz.json"
KACHEL_DIRNAME = "kacheln"

# Die zwoelf Zaehler der Label-Bilanz. Die Liste ist abschliessend, ein
# abweichender Name macht die Bilanz zwischen zwei Laeufen unvergleichbar.
ZAEHLER = (
    "detektor",
    "verworfen_konfidenz",
    "verworfen_rasen",
    "verworfen_feld",
    "verworfen_ball",
    "blob",
    "blob_verworfen_flaeche",
    "blob_verworfen_form",
    "blob_dublette",
    "blob_verworfen_rasen",
    "blob_verworfen_feld",
    "kacheln_leer",
)


class NachtrainingFehler(Exception):
    """Aufruf- oder Materialfehler des Nachtrainings (deutscher Klartext)."""


def _neue_zaehler() -> dict:
    return {name: 0 for name in ZAEHLER}


# --- Reine Filter und Rechnungen (ohne Video, ohne Modell) ------------------


def _iou(a, b) -> float:
    """Schnitt durch Vereinigung zweier Boxen ``(x1, y1, x2, y2)``."""
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    if x2 <= x1 or y2 <= y1:
        return 0.0
    schnitt = (x2 - x1) * (y2 - y1)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - schnitt
    return schnitt / union if union > 0 else 0.0


def im_feldrechteck(x: float, y: float, kalibrierung: dict, np) -> bool:
    """Liegt der Fusspunkt nach der Projektion auf dem Feld (plus Rand)?

    UNGEKLEMMT projiziert, wie ``_filtere_ball_ausserhalb_pitch`` es tut:
    das Klemmen zoege jeden Fehlfit auf den Feldrand und machte den
    Ausserhalb-Test wirkungslos. Eine NaN-Projektion (Fluchtpunkt-Naehe)
    faellt durch jeden Vergleich und gilt damit als ausserhalb — das ist
    die ehrliche Seite, denn ein Punkt ohne Meter ist kein belegter
    Feld-Akteur.
    """
    from squadvector_core.vision import PITCH_BREITE_M, PITCH_LAENGE_M

    from .kalibrierung import _projiziere
    from .tracking import _PITCH_RAND_M

    meter = _projiziere([(x, y)], kalibrierung, np, klemmen=False)[0]
    return bool(
        -_PITCH_RAND_M <= meter[0] <= PITCH_LAENGE_M + _PITCH_RAND_M
        and -_PITCH_RAND_M <= meter[1] <= PITCH_BREITE_M + _PITCH_RAND_M
    )


def blob_kandidaten(
    rasen_maske, kandidaten_boxen, kalibrierung: dict, config: VisionConfig, cv2, np
) -> tuple[list[tuple[float, float, float, float]], dict]:
    """Nachtrag fuer die kleinen Akteure, die der Detektor uebersieht.

    ``cv2.connectedComponentsWithStats`` auf der INVERTIERTEN Rasenmaske:
    was auf dem Rasen steht und kein Rasen ist, ist ein Kandidat. Danach in
    dieser Reihenfolge Flaeche, Seitenverhaeltnis, maximale IoU gegen ALLE
    Detektions-Kandidaten des Frames (auch die von der Konfidenz-Schwelle
    verworfenen, sonst kaeme eine verworfene Box als Blob wieder herein und
    die Schwelle waere ausgehebelt) und danach dieselben zwei
    Fusspunkt-Filter wie bei einer Detektion.

    Die zwei Fusspunkt-Filter sind kein Beiwerk: die invertierte Maske
    sieht das ganze Bild, also Tribuene, Bande, Werbeflaeche und Bank, und
    Flaeche plus Seitenverhaeltnis schliessen einen Zuschauer nicht aus.
    Ohne sie verloere ausgerechnet der Zweig, der den Recall-Gewinn tragen
    soll, die Filterung, die die Epic-AC verlangt.

    Liefert die behaltenen Boxen ``(x1, y1, x2, y2)`` und die Zaehler.
    """
    from .tracking import _auf_rasen

    nach = config.nachtraining
    zaehler = _neue_zaehler()
    behalten: list[tuple[float, float, float, float]] = []
    invers = (np.asarray(rasen_maske) == 0).astype(np.uint8)
    anzahl, _, stats, _ = cv2.connectedComponentsWithStats(invers, connectivity=8)
    for index in range(1, anzahl):
        x, y, breite, hoehe, flaeche = (int(w) for w in stats[index][:5])
        if not nach.blob_min_flaeche_px <= flaeche <= nach.blob_max_flaeche_px:
            zaehler["blob_verworfen_flaeche"] += 1
            continue
        verhaeltnis = hoehe / breite if breite else float("inf")
        if not nach.blob_min_hoehe_breite <= verhaeltnis <= nach.blob_max_hoehe_breite:
            zaehler["blob_verworfen_form"] += 1
            continue
        box = (float(x), float(y), float(x + breite), float(y + hoehe))
        if any(_iou(box, b) >= nach.blob_max_iou_mit_detektion for b in kandidaten_boxen):
            zaehler["blob_dublette"] += 1
            continue
        fuss_x, fuss_y = x + breite / 2.0, float(y + hoehe)
        if not _auf_rasen(
            rasen_maske, fuss_x, fuss_y, config.tracking.rasen_pruef_radius_px, np
        ):
            zaehler["blob_verworfen_rasen"] += 1
            continue
        if not im_feldrechteck(fuss_x, fuss_y, kalibrierung, np):
            zaehler["blob_verworfen_feld"] += 1
            continue
        behalten.append(box)
        zaehler["blob"] += 1
    return behalten, zaehler


def wende_zoom_an(bild, boxen: list[dict], fenster: tuple[int, int, int, int], np):
    """Skalen-Augmentation als Ausschnitt bzw. Einbettung.

    ``fenster`` ist ``(x, y, breite, hoehe)`` im Koordinatensystem der
    Kachel und darf ueber ihren Rand hinausragen. Kleiner als die Kachel
    heisst Ausschnitt (die Spieler werden scheinbar groesser), groesser
    heisst Einbettung in eine leere Flaeche (sie werden kleiner). Ein
    blosses Skalieren waere wirkungslos: der Prozessor zieht jede Kachel
    ohnehin auf 640x640, die normalisierten Boxen aendern sich dabei nicht
    einmal.

    Eine Box, deren MITTE aus dem Fenster faellt, verschwindet ganz statt
    auf den Rand geklemmt zu werden: eine an den Rand geklemmte Box lehrt
    den Detektor eine Person, die dort nicht steht.
    """
    fx, fy, fw, fh = fenster
    hoehe, breite = bild.shape[:2]
    ziel = np.zeros((fh, fw, *bild.shape[2:]), dtype=bild.dtype)
    qx1, qy1 = max(0, fx), max(0, fy)
    qx2, qy2 = min(breite, fx + fw), min(hoehe, fy + fh)
    if qx2 > qx1 and qy2 > qy1:
        ziel[qy1 - fy : qy2 - fy, qx1 - fx : qx2 - fx] = bild[qy1:qy2, qx1:qx2]
    neue: list[dict] = []
    for eintrag in boxen:
        x, y, w, h = eintrag["box"]
        mitte_x, mitte_y = x + w / 2.0 - fx, y + h / 2.0 - fy
        if not (0.0 <= mitte_x < fw and 0.0 <= mitte_y < fh):
            continue
        nx1, ny1 = max(0.0, x - fx), max(0.0, y - fy)
        nx2, ny2 = min(float(fw), x - fx + w), min(float(fh), y - fy + h)
        if nx2 <= nx1 or ny2 <= ny1:
            continue
        neue.append({**eintrag, "box": [nx1, ny1, nx2 - nx1, ny2 - ny1]})
    return ziel, neue


def spiegele(bild, boxen: list[dict], np):
    """Horizontale Spiegelung; Breite und Hoehe der Boxen bleiben gleich."""
    breite = bild.shape[1]
    gespiegelt = np.ascontiguousarray(bild[:, ::-1])
    neue = [
        {**e, "box": [breite - (e["box"][0] + e["box"][2]), e["box"][1], e["box"][2], e["box"][3]]}
        for e in boxen
    ]
    return gespiegelt, neue


def zeitlicher_split(frames: list[int], anteil: float) -> tuple[list[int], list[int]]:
    """Die zeitlich LETZTEN ``anteil`` Frames sind Validierung, der Rest Training.

    Zeitlich und nie zufaellig: benachbarte Frames zeigen dieselbe Szene,
    ein zufaelliger Split haette die Validierung im Training (NFR-4). Die
    Validierung bekommt mindestens einen Frame, sonst gaebe es keinen
    Stand, gegen den die Epochen verglichen werden.
    """
    geordnet = sorted(set(frames))
    if not geordnet:
        return [], []
    anzahl = min(len(geordnet), max(1, int(round(len(geordnet) * anteil))))
    schnitt = len(geordnet) - anzahl
    return geordnet[:schnitt], geordnet[schnitt:]


def gate_block(precision, recall, config: VisionConfig) -> dict:
    """Der Entscheid-Block des Artefakts, genau fuenf Schluessel.

    Diese fuenf Namen sind der Vertrag, den Story 8.9 als Vorbedingung
    liest. Eine nicht bestimmte Kennzahl (``None``) besteht NICHT, wie in
    ``auswahl_gate.pruefe_schwellen``: sonst waere "nichts gemessen"
    dasselbe wie "gut gemessen".
    """
    nach = config.nachtraining
    besteht = (
        precision is not None
        and recall is not None
        and precision >= nach.gate_precision_min
        and recall >= nach.gate_recall_min
    )
    return {
        "precision": precision,
        "recall": recall,
        "precision_min": nach.gate_precision_min,
        "recall_min": nach.gate_recall_min,
        "urteil": "bestanden" if besteht else "nicht bestanden",
    }


def _filterkriterien(config: VisionConfig) -> dict:
    """Der volle ``vision.nachtraining``-Stand des Laufs (AR-16, NFR-4)."""
    import dataclasses

    return dataclasses.asdict(config.nachtraining)


def _parameterstand(config: VisionConfig) -> dict:
    """Die uebrigen beteiligten Config-Abschnitte (AR-16, NFR-5)."""
    import dataclasses

    return {
        "tracking": dataclasses.asdict(config.tracking),
        "kalibrierung": dataclasses.asdict(config.kalibrierung),
        "auswahl_gate": {
            "gewaehlt": config.auswahl_gate.gewaehlt,
            "fusspunkt_radius_px": config.auswahl_gate.fusspunkt_radius_px,
        },
    }


def pruefe_ziel_und_basis(data_dir: Path, config: VisionConfig, slug: str) -> None:
    """Was den Lauf wertlos macht, bricht ihn VOR der ersten teuren Phase ab.

    Dieselbe Regel, aus der das Gate sein Gewichts-Verzeichnis vorab prueft:
    beide Fehler waeren sonst erst nach Label-Erzeugung und Trainingsstunde
    sichtbar, und der Lauf ist dann um Stunden zurueckgeworfen.
    """
    from squadvector_core.vision import HERKUNFT_FILENAME, modell_pfad

    from .tracking import _model_card_lizenz

    ziel = modell_pfad(data_dir, slug)
    if ziel.is_dir() and not (ziel / HERKUNFT_FILENAME).is_file():
        # Ein Verzeichnis ohne Herkunft ist ein fremdes zero-shot-Gewicht. Es
        # zu ueberschreiben nimmt dem Produktivpfad sein Modell. Einen eigenen
        # Nachtrainings-Stand darf derselbe Slug weiter ersetzen, der
        # Determinismus-Beleg der Story fuehrt genau das vor.
        raise NachtrainingFehler(
            f"Unter {ziel} liegt bereits ein Gewicht ohne {HERKUNFT_FILENAME}, "
            "also ein fremdes zero-shot-Modell. Das Training wuerde es "
            "ueberschreiben. Bitte einen anderen --ausgabe-Slug waehlen."
        )
    kandidat = _basis_kandidat(config)
    if not _model_card_lizenz(modell_pfad(data_dir, kandidat.detector)):
        raise NachtrainingFehler(
            f"Das Basismodell {kandidat.detector} traegt keine Model-Card mit "
            "'license:' im Frontmatter. Das nachtrainierte Gewicht erbt diese "
            "Lizenz, ohne sie lehnt der naechste Voll-Lauf es ab (AR-15)."
        )


def _basis_kandidat(config: VisionConfig):
    """Der produktive zero-shot-Kandidat, der die Labels erzeugt."""
    gewaehlt = config.auswahl_gate.gewaehlt
    if not gewaehlt:
        raise NachtrainingFehler(
            "vision.auswahl_gate.gewaehlt ist nicht gesetzt. Das Nachtraining "
            "braucht den produktiven zero-shot-Kandidaten als Basis und als "
            "Etikettierer, und der darf nicht geraten werden."
        )
    return config.auswahl_gate.kandidat(gewaehlt)


# --- (1) Label-Erzeugung ----------------------------------------------------


def schreibe_labels(zeilen: list[dict], arbeitsverzeichnis: Path) -> tuple[str, int]:
    """``labels.jsonl`` in fester Ordnung, plus ihr sha256.

    Ordnung: Video-sha256, dann Frame-Nummer, dann Kachel-Index. Serialisiert
    mit festen Separatoren und sortierten Schluesseln, und die Kachel-Pfade
    stehen RELATIV zum Arbeitsverzeichnis. Nur so haengt der Hash am Inhalt
    statt am Ablageort, und nur so ist er als Herkunftsnachweis in
    ``herkunft.json`` ueberhaupt etwas wert (NFR-4).
    """
    import hashlib

    geordnet = sorted(zeilen, key=lambda z: (z["video_sha256"], z["frame"], z["kachel"]))
    ziel = arbeitsverzeichnis / LABELS_FILENAME
    ziel.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    with open(ziel, "w", encoding="utf-8") as handle:
        for zeile in geordnet:
            text = json.dumps(
                zeile, sort_keys=True, separators=(",", ":"), ensure_ascii=False
            )
            handle.write(text + "\n")
            digest.update((text + "\n").encode("utf-8"))
    return digest.hexdigest(), len(geordnet)


def pseudo_labels(
    data_dir: Path,
    config: VisionConfig,
    *,
    videos: list[Path],
    max_frames_je_video: int | None,
    arbeitsverzeichnis: Path,
) -> dict:
    """Etikettiert das Material selbst und schreibt Kacheln plus Labels.

    Setzt selbst KEINE Seeds: der Block steht vollstaendig in
    ``run_nachtraining``, vor beiden Phasen.
    """
    import cv2
    import numpy as np
    import torch

    from squadvector_core.jobs import utc_now_iso

    from .kalibrierung import (
        KalibrierungFehlt,
        fitte_homographie,
        fitte_segmente,
        sammle_linienpunkte,
    )
    from .tracking import _lade_detektor, _sha256

    nach = config.nachtraining
    kandidat = _basis_kandidat(config)
    beginn = time.monotonic()
    arbeitsverzeichnis.mkdir(parents=True, exist_ok=True)
    try:
        detektor = _lade_detektor(
            data_dir,
            kandidat,
            config.tracking.detektion_min_konfidenz,
            torch,
            kachelung=config.tracking.kachelung,
            np=np,
            praezision=config.tracking.praezision,
        )
    except torch.cuda.OutOfMemoryError as exc:
        # Dieselbe Karte, derselbe Grund wie im Trainings-Loop: schon das
        # Schieben des Detektors kann am Speicher scheitern, und ein roher
        # CUDA-Traceback nennt weder den parallelen Job noch den Ausweg.
        raise NachtrainingFehler(_OOM_GRUND) from exc

    zeilen: list[dict] = []
    je_video: list[dict] = []
    uebersprungen: list[dict] = []
    gesamt = _neue_zaehler()
    for video in videos:
        if not video.is_file():
            raise NachtrainingFehler(f"Das Trainingsvideo {video} existiert nicht.")
        capture = cv2.VideoCapture(str(video))
        if not capture.isOpened():
            raise NachtrainingFehler(f"Das Video {video} laesst sich nicht oeffnen.")
        try:
            breite = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
            hoehe = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
            fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
        finally:
            capture.release()
        try:
            punkte, _ = sammle_linienpunkte(video, config, cv2, np)
            homographie, korrespondenzen = fitte_homographie(punkte, config, cv2, np)
            kalibrierung = fitte_segmente(korrespondenzen, homographie, config, cv2, np)
        except KalibrierungFehlt as exc:
            # Ohne Homographie fehlt die geometrische Haelfte des Filters auf
            # BEIDEN Label-Zweigen, und die Rasenmaske allein hat auf dem
            # Nacht-Referenzmaterial 51 Prozent der Ground Truth verworfen.
            # Dieses Video traegt kein Training, die anderen laufen weiter.
            uebersprungen.append({"datei": video.name, "grund": str(exc)})
            print(f"Video {video.name} uebersprungen: {exc}", flush=True)
            continue

        video_sha = _sha256(video)
        zaehler = _neue_zaehler()
        kachel_dir = arbeitsverzeichnis / KACHEL_DIRNAME / video_sha[:12]
        kachel_dir.mkdir(parents=True, exist_ok=True)
        gelabelte_frames: list[int] = []
        kacheln_geschrieben = 0
        capture = cv2.VideoCapture(str(video))
        if not capture.isOpened():
            raise NachtrainingFehler(f"Das Video {video} laesst sich nicht oeffnen.")
        try:
            index = 0
            genommen = 0
            while max_frames_je_video is None or genommen < max_frames_je_video:
                # grab() dekodiert nicht: die uebersprungenen Frames kosten so
                # nur das Lesen, nicht die Farbkonvertierung.
                if not capture.grab():
                    break
                if index % nach.label_frame_schritt:
                    index += 1
                    continue
                ok, frame = capture.retrieve()
                if not ok or frame is None:
                    # grab() hat den Frame geliefert, retrieve() nicht: das ist
                    # das Dateiende nicht, sondern ein Dekodier-Fehler. Ohne
                    # diesen Hinweis traegt die Bilanz einen still gekuerzten
                    # frame_bereich, und niemand sieht, warum das Video frueh
                    # aufhoert.
                    print(
                        f"{video.name}: Frame {index} laesst sich nicht "
                        "dekodieren, die Etikettierung dieses Videos endet hier.",
                        flush=True,
                    )
                    break
                behalten, frame_zaehler, kacheln = _labele_frame(
                    frame, detektor, kalibrierung, config, cv2, np
                )
                for name, wert in frame_zaehler.items():
                    zaehler[name] += wert
                if behalten:
                    gelabelte_frames.append(index)
                for kachel_index, kachel, boxen in kacheln:
                    relativ = (
                        f"{KACHEL_DIRNAME}/{video_sha[:12]}/{index:07d}_{kachel_index}.jpg"
                    )
                    # Die Kacheln gehen EINMAL auf die Platte: ein Epochen-
                    # Durchlauf ueber die Videos zurueck waere ein zweiter
                    # Dekodier-Durchlauf je Epoche und machte gemischtes Ziehen
                    # unmoeglich. Die JPEG-Kompression ist eine bewusst
                    # hingenommene Abweichung vom Inferenzpfad, der das rohe
                    # Frame gibt. Das Arbeitsverzeichnis ist Arbeitsstand und
                    # kein Artefakt, der Beleg ist labels.jsonl samt sha256.
                    if not cv2.imwrite(str(arbeitsverzeichnis / relativ), kachel):
                        # Still scheitern hiesse: eine Label-Zeile ohne Bild,
                        # und der Abbruch kaeme erst Stunden spaeter im
                        # Training mit einem falschen Grund. Ein voller
                        # Datentraeger ist bei rund 5 GB Kacheln real.
                        raise NachtrainingFehler(
                            f"Die Kachel {relativ} liess sich nicht schreiben. "
                            "Ist der Datentraeger unter --arbeitsverzeichnis voll?"
                        )
                    kacheln_geschrieben += 1
                    zeilen.append(
                        {
                            "video_sha256": video_sha,
                            "frame": index,
                            "kachel": kachel_index,
                            "datei": relativ,
                            "breite": int(kachel.shape[1]),
                            "hoehe": int(kachel.shape[0]),
                            "boxen": boxen,
                        }
                    )
                genommen += 1
                index += 1
                if genommen % 100 == 0:
                    print(
                        f"{video.name}: {genommen} gelabelte Frames, "
                        f"{kacheln_geschrieben} Kacheln",
                        flush=True,
                    )
        finally:
            capture.release()

        training_frames, validierungs_frames = zeitlicher_split(
            gelabelte_frames, nach.validierungs_anteil
        )
        hinweis = None
        if gelabelte_frames and not training_frames:
            hinweis = (
                f"{video.name} traegt nur {len(gelabelte_frames)} gelabelte "
                "Frame(s). Die Validierung bekommt mindestens einen davon, "
                "damit bleibt fuer das Training keiner uebrig: das Video ist "
                "kein Trainingsmaterial und wird im Training uebersprungen."
            )
        elif len(gelabelte_frames) < 5:
            hinweis = (
                f"{video.name} traegt nur {len(gelabelte_frames)} gelabelte "
                f"Frame(s); der zeitliche Split legt {len(validierungs_frames)} "
                "davon in die Validierung."
            )
        for name, wert in zaehler.items():
            gesamt[name] += wert
        je_video.append(
            {
                "datei": str(video),
                "name": video.name,
                "sha256": video_sha,
                "aufloesung": [breite, hoehe],
                "fps": fps,
                "frame_bereich": (
                    [min(gelabelte_frames), max(gelabelte_frames)]
                    if gelabelte_frames
                    else None
                ),
                "gelabelte_frames": len(gelabelte_frames),
                "kacheln": kacheln_geschrieben,
                "training_frames": len(training_frames),
                "validierungs_frames": len(validierungs_frames),
                "hinweis": hinweis,
                "zaehler": zaehler,
            }
        )
        print(
            f"{video.name}: {len(gelabelte_frames)} gelabelte Frames, "
            f"{kacheln_geschrieben} Kacheln, {zaehler['detektor']} Detektor- und "
            f"{zaehler['blob']} Blob-Labels",
            flush=True,
        )

    if not je_video:
        raise NachtrainingFehler(
            "Fuer kein einziges Trainingsvideo liess sich eine Homographie "
            "fitten. Damit fehlt die geometrische Haelfte des Label-Filters auf "
            "beiden Zweigen, und die Rasenmaske allein hat auf dem "
            "Nacht-Referenzmaterial 51 Prozent der Ground Truth verworfen. Kein "
            "Training auf halbem Filter. Gruende: "
            + "; ".join(f"{e['datei']}: {e['grund']}" for e in uebersprungen)
        )
    labels_detektor = gesamt["detektor"]
    labels_blob = gesamt["blob"]
    if labels_detektor + labels_blob == 0 or not zeilen:
        raise NachtrainingFehler(
            f"Die Label-Erzeugung behielt {labels_detektor + labels_blob} Labels "
            f"in {len(zeilen)} Kacheln. Eine leere Trainingsmenge ist kein "
            "Training. Die Bilanz je Filterstufe steht im Arbeitsverzeichnis."
        )

    labels_sha256, labels_zeilen = schreibe_labels(zeilen, arbeitsverzeichnis)
    bilanz = {
        "lauf_utc": utc_now_iso(),
        "laufzeit_label_s": time.monotonic() - beginn,
        "basismodell": {
            "repo_id": kandidat.detector,
            "detector_klasse": kandidat.detector_klasse,
            "kandidat": kandidat.name,
        },
        "videos": je_video,
        "uebersprungen": uebersprungen,
        "gesamt": gesamt,
        "kacheln": len(zeilen),
        "labels_sha256": labels_sha256,
        "labels_zeilen": labels_zeilen,
        "labels_detektor": labels_detektor,
        "labels_blob": labels_blob,
        "max_frames_je_video": max_frames_je_video,
        "filterkriterien": _filterkriterien(config),
        "parameterstand": _parameterstand(config),
    }
    (arbeitsverzeichnis / BILANZ_FILENAME).write_text(
        json.dumps(bilanz, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"Labels geschrieben: {labels_zeilen} Kacheln, {labels_detektor} vom "
        f"Detektor, {labels_blob} aus der Blob-Suche, sha256 {labels_sha256}",
        flush=True,
    )
    return bilanz


def _labele_frame(frame, detektor, kalibrierung: dict, config: VisionConfig, cv2, np):
    """Ein Frame: Detektionen filtern, Blobs nachtragen, Kacheln schneiden.

    Liefert ``(behaltene_boxen, zaehler, kacheln)``; ``kacheln`` sind
    ``(index, bild, boxen)`` und enthalten nur Kacheln mit mindestens einem
    Label.
    """
    from .preflight import rasen_maske
    from .tracking import KLASSE_SPIELER as klasse_spieler
    from .tracking import _auf_rasen as auf_rasen
    from .tracking import kachel_schnitt

    nach = config.nachtraining
    zaehler = _neue_zaehler()
    maske = rasen_maske(frame, cv2)
    detektionen = detektor.detektiere([frame])[0]
    # Die IoU-Pruefung des Blob-Zweigs sieht ALLE Kandidaten des Frames,
    # auch die gleich verworfenen: nur so kann eine von label_min_konfidenz
    # verworfene Box nicht als Blob wieder hereinkommen.
    alle_boxen = [(b[0], b[1], b[2], b[3]) for b in detektionen]
    behalten: list[tuple[float, float, float, float, str]] = []
    for x1, y1, x2, y2, score, klasse in detektionen:
        if klasse != klasse_spieler:
            # Kein Ball-Pseudo-Label: die gemessene Ball-Precision auf diesem
            # Material ist 0,0 bei 4486 Falsch-Positiven, Ball-Labels waeren
            # Rauschen (Correct Course 2026-07-26).
            zaehler["verworfen_ball"] += 1
            continue
        if score < nach.label_min_konfidenz:
            zaehler["verworfen_konfidenz"] += 1
            continue
        fuss_x, fuss_y = (x1 + x2) / 2.0, y2
        if not auf_rasen(maske, fuss_x, fuss_y, config.tracking.rasen_pruef_radius_px, np):
            zaehler["verworfen_rasen"] += 1
            continue
        if not im_feldrechteck(fuss_x, fuss_y, kalibrierung, np):
            zaehler["verworfen_feld"] += 1
            continue
        behalten.append((x1, y1, x2, y2, "detektor"))
        zaehler["detektor"] += 1
    blobs, blob_zaehler = blob_kandidaten(maske, alle_boxen, kalibrierung, config, cv2, np)
    for name, wert in blob_zaehler.items():
        zaehler[name] += wert
    behalten.extend((x1, y1, x2, y2, "blob") for x1, y1, x2, y2 in blobs)

    kacheln_bilder, versaetze = kachel_schnitt(frame, config.tracking.kachelung, np)
    kacheln = []
    for kachel_index, (kachel, (vx, vy)) in enumerate(zip(kacheln_bilder, versaetze)):
        kh, kw = kachel.shape[:2]
        boxen = []
        for x1, y1, x2, y2, herkunft in behalten:
            mitte_x, mitte_y = (x1 + x2) / 2.0, (y1 + y2) / 2.0
            if not (vx <= mitte_x < vx + kw and vy <= mitte_y < vy + kh):
                continue
            bx1, by1 = max(0.0, x1 - vx), max(0.0, y1 - vy)
            bx2, by2 = min(float(kw), x2 - vx), min(float(kh), y2 - vy)
            if bx2 <= bx1 or by2 <= by1:
                continue
            boxen.append({"box": [bx1, by1, bx2 - bx1, by2 - by1], "herkunft": herkunft})
        if not boxen:
            # Keine Kachel ohne Label. Naheliegend waere, sie als negatives
            # Beispiel mitzunehmen, das drueckt ueblicherweise die
            # Falsch-Positiv-Rate. Bei Recall 0,658 ist eine leere Kachel aber
            # mit hoher Wahrscheinlichkeit kein leerer Ausschnitt, sondern ein
            # Detektor-Ausfall: sie mitzutrainieren hiesse, dem Modell genau
            # die Personen abzutrainieren, die es ohnehin verpasst. Sobald der
            # Recall ueber 0,80 liegt, ist eine leere Kachel wieder ein Signal
            # statt eines Ausfalls und die Regel gehoert geprueft.
            zaehler["kacheln_leer"] += 1
            continue
        kacheln.append((kachel_index, kachel, boxen))
    return behalten, zaehler, kacheln


# --- (2) Training -----------------------------------------------------------


def _person_klasse(modell) -> int:
    """Die COCO-Klassen-ID von ``person`` im unveraenderten 80er-Kopf.

    Der Kopf bleibt, trainiert wird nur auf diese eine Klasse: so laedt
    ``_lade_detektor`` das Gewicht ueber ``modell.config.id2label`` und
    ``COCO_KLASSEN`` unveraendert.
    """
    for kennung, name in modell.config.id2label.items():
        if str(name).lower() == "person":
            return int(kennung)
    raise NachtrainingFehler(
        "Das Basismodell kennt die COCO-Klasse 'person' nicht. Ohne sie gibt "
        "es keine Klasse, auf die die Pseudo-Labels trainieren koennten."
    )


def _lade_kacheln(zeilen: list[dict], arbeitsverzeichnis: Path, cv2, np):
    """Bilder (RGB) und Boxen eines Batches, aus dem Arbeitsverzeichnis."""
    bilder, boxen = [], []
    for zeile in zeilen:
        pfad = arbeitsverzeichnis / zeile["datei"]
        bild = cv2.imread(str(pfad))
        if bild is None:
            raise NachtrainingFehler(
                f"Die Trainings-Kachel {pfad} laesst sich nicht lesen. Das "
                "Arbeitsverzeichnis gehoert zum Lauf und darf zwischen "
                "Label-Erzeugung und Training nicht geraeumt werden."
            )
        bilder.append(np.ascontiguousarray(bild[:, :, ::-1]))
        boxen.append(list(zeile["boxen"]))
    return bilder, boxen


def _coco_annotationen(boxen_je_bild: list[list[dict]], klasse: int) -> list[dict]:
    """Die Boxen im COCO-Format; der Prozessor normalisiert sie selbst."""
    return [
        {
            "image_id": index,
            "annotations": [
                {
                    "image_id": index,
                    "category_id": klasse,
                    "bbox": [float(w) for w in eintrag["box"]],
                    "area": float(eintrag["box"][2] * eintrag["box"][3]),
                    "iscrowd": 0,
                }
                for eintrag in boxen
            ],
        }
        for index, boxen in enumerate(boxen_je_bild)
    ]


def _augmentiere(bild, boxen: list[dict], config: VisionConfig, rng, np) -> tuple:
    """Skalen-Augmentation plus Spiegelung, nur auf der Trainingsseite."""
    nach = config.nachtraining
    faktor = rng.uniform(nach.augment_zoom_min, nach.augment_zoom_max)
    hoehe, breite = bild.shape[:2]
    # Faktor > 1 heisst kleineres Fenster, also Ausschnitt und scheinbar
    # groessere Spieler; Faktor < 1 heisst groesseres Fenster, also
    # Einbettung und scheinbar kleinere.
    fenster_breite = max(1, int(round(breite / faktor)))
    fenster_hoehe = max(1, int(round(hoehe / faktor)))
    spanne_x = breite - fenster_breite
    spanne_y = hoehe - fenster_hoehe
    fenster = (
        rng.randint(min(0, spanne_x), max(0, spanne_x)),
        rng.randint(min(0, spanne_y), max(0, spanne_y)),
        fenster_breite,
        fenster_hoehe,
    )
    gezoomt, gezoomte_boxen = wende_zoom_an(bild, boxen, fenster, np)
    # Schneidet das Fenster ALLE Box-Mitten weg, bleibt eine Kachel ohne ein
    # einziges Label uebrig, und die traegt dem Modell genau die Personen ab,
    # die es ohnehin schon verpasst (Design Note "keine Kachel ohne Label").
    # Der Label-Pfad verwirft solche Kacheln, hier entstuenden sie neu.
    if gezoomte_boxen:
        bild, boxen = gezoomt, gezoomte_boxen
    if rng.random() < nach.augment_spiegeln_anteil:
        bild, boxen = spiegele(bild, boxen, np)
    return bild, boxen


def trainiere(
    data_dir: Path,
    config: VisionConfig,
    *,
    arbeitsverzeichnis: Path,
    slug: str,
    bilanz: dict,
) -> dict:
    """Reiner torch-Loop ueber die Kacheln, speichert den besten Stand.

    Kein ``transformers.Trainer``: der zieht ``accelerate``, und das steht
    weder in ``pipeline/pyproject.toml`` noch in ``uv.lock``. Der Loop
    selbst ist rund vierzig Zeilen, die Hungarian-Zuordnung im Verlust
    kommt aus ``scipy``, das ohnehin Pipeline-Abhaengigkeit ist.
    """
    import copy
    import math
    import random

    import cv2
    import numpy as np
    import torch
    import transformers

    from squadvector_core.jobs import utc_now_iso
    from squadvector_core.vision import HERKUNFT_FILENAME, modell_pfad

    from .tracking import _model_card_lizenz, _resolve_geraet, _sha256, pruefe_herkunft

    nach = config.nachtraining
    kandidat = _basis_kandidat(config)
    beginn = time.monotonic()
    ziel = modell_pfad(data_dir, slug)
    # Nur fuer diese Phase, und mit Grund: der strenge Modus bricht den
    # Rueckwaertspfad mit "grid_sampler_2d_backward_cuda does not have a
    # deterministic implementation" (gemessen). Ein Nachtraining, das gar
    # nicht laeuft, ist nicht reproduzierbarer als eines mit dokumentierter
    # Abweichung. Die Label-Erzeugung und der Gate-Lauf bleiben streng, und
    # nur fuer sie verlangt die AC den Determinismus (NFR-4).
    torch.use_deterministic_algorithms(True, warn_only=True)

    zeilen = [
        json.loads(z)
        for z in (arbeitsverzeichnis / LABELS_FILENAME)
        .read_text(encoding="utf-8")
        .splitlines()
        if z.strip()
    ]
    training, validierung = [], []
    for eintrag in bilanz["videos"]:
        video_zeilen = [z for z in zeilen if z["video_sha256"] == eintrag["sha256"]]
        train_frames, val_frames = zeitlicher_split(
            sorted({z["frame"] for z in video_zeilen}), nach.validierungs_anteil
        )
        if not train_frames:
            print(
                f"{eintrag['name']} traegt keine Trainingsseite und wird "
                "uebersprungen: "
                + (eintrag["hinweis"] or "keine gelabelten Frames"),
                flush=True,
            )
            continue
        training.extend(z for z in video_zeilen if z["frame"] in set(train_frames))
        validierung.extend(z for z in video_zeilen if z["frame"] in set(val_frames))
    if not training or not validierung:
        raise NachtrainingFehler(
            f"Nach dem zeitlichen Split bleiben {len(training)} Trainings- und "
            f"{len(validierung)} Validierungs-Kacheln. Beide Seiten muessen "
            "belegt sein, sonst gibt es entweder nichts zu lernen oder keinen "
            "Stand, gegen den die Epochen verglichen werden."
        )

    basis_pfad = modell_pfad(data_dir, kandidat.detector)
    prozessor = transformers.AutoImageProcessor.from_pretrained(
        basis_pfad, local_files_only=True
    )
    modell_klasse = getattr(transformers, kandidat.detector_klasse, None)
    if modell_klasse is None:
        raise NachtrainingFehler(
            f"Die Detektor-Klasse '{kandidat.detector_klasse}' aus "
            f"configs/domain.yaml kennt transformers {transformers.__version__} "
            "nicht."
        )
    modell = modell_klasse.from_pretrained(basis_pfad, local_files_only=True)
    geraet = _resolve_geraet(torch)
    try:
        # Auch das Schieben auf die Karte kann schon am Speicher scheitern.
        # Ohne diesen Fang saehe der Nutzer hier einen rohen CUDA-Traceback
        # statt derselben Meldung, die der Trainings-Loop unten gibt.
        modell.to(geraet)
    except torch.cuda.OutOfMemoryError as exc:
        raise NachtrainingFehler(_OOM_GRUND) from exc
    klasse = _person_klasse(modell)
    optimierer = torch.optim.AdamW(
        modell.parameters(), lr=nach.lernrate, weight_decay=nach.gewichtsverfall
    )
    rng = random.Random(config.tracking.seed)

    def schritt(batch: list[dict], augmentieren: bool):
        bilder, boxen_je_bild = _lade_kacheln(batch, arbeitsverzeichnis, cv2, np)
        if augmentieren:
            for index, (bild, boxen) in enumerate(zip(bilder, boxen_je_bild)):
                bilder[index], boxen_je_bild[index] = _augmentiere(
                    bild, boxen, config, rng, np
                )
        eingabe = prozessor(
            images=bilder,
            annotations=_coco_annotationen(boxen_je_bild, klasse),
            return_tensors="pt",
        )
        labels = [
            {name: wert.to(geraet) for name, wert in eintrag.items()}
            for eintrag in eingabe["labels"]
        ]
        ausgabe = modell(
            pixel_values=eingabe["pixel_values"].to(geraet), labels=labels
        )
        return ausgabe.loss

    bester_verlust = None
    bester_stand = None
    verlaeufe = []
    try:
        for epoche in range(1, nach.epochen + 1):
            modell.train()
            gemischt = list(training)
            rng.shuffle(gemischt)
            summe, schritte = 0.0, 0
            for start in range(0, len(gemischt), nach.batch_kacheln):
                batch = gemischt[start : start + nach.batch_kacheln]
                verlust = schritt(batch, augmentieren=True)
                optimierer.zero_grad(set_to_none=True)
                verlust.backward()
                optimierer.step()
                summe += float(verlust.detach())
                schritte += 1
                if schritte % 50 == 0:
                    print(
                        f"Epoche {epoche}: Schritt {schritte} von "
                        f"{-(-len(gemischt) // nach.batch_kacheln)}, "
                        f"Verlust {summe / schritte:.4f}",
                        flush=True,
                    )
            modell.eval()
            val_summe, val_schritte = 0.0, 0
            with torch.no_grad():
                for start in range(0, len(validierung), nach.batch_kacheln):
                    batch = validierung[start : start + nach.batch_kacheln]
                    val_summe += float(schritt(batch, augmentieren=False).detach())
                    val_schritte += 1
            val_verlust = val_summe / val_schritte if val_schritte else float("inf")
            verlaeufe.append(
                {
                    "epoche": epoche,
                    "trainingsverlust": summe / schritte if schritte else None,
                    "validierungsverlust": val_verlust,
                }
            )
            print(
                f"Epoche {epoche} fertig: Trainingsverlust "
                f"{summe / schritte if schritte else float('nan'):.4f}, "
                f"Validierungsverlust {val_verlust:.4f}",
                flush=True,
            )
            if not math.isfinite(val_verlust):
                # Ohne diesen Guard wird ein divergierter Stand in der ersten
                # Epoche zum "besten" (bester_verlust is None greift), landet
                # mit vollem Herkunfts-Eintrag auf der Platte und sieht von
                # aussen aus wie ein gueltiges Gewicht.
                raise NachtrainingFehler(
                    f"Epoche {epoche} liefert den Validierungsverlust "
                    f"{val_verlust}. Der Lauf ist divergiert, ein solcher Stand "
                    "wird nicht gespeichert. Lernrate in "
                    "configs/domain.yaml (vision.nachtraining.lernrate) senken."
                )
            if bester_verlust is None or val_verlust < bester_verlust:
                bester_verlust = val_verlust
                bester_stand = copy.deepcopy(
                    {name: wert.detach().cpu() for name, wert in modell.state_dict().items()}
                )
    except torch.cuda.OutOfMemoryError as exc:
        raise NachtrainingFehler(_OOM_GRUND) from exc

    if bester_stand is not None:
        modell.load_state_dict(bester_stand)
    ziel.mkdir(parents=True, exist_ok=True)
    # Die alte Herkunft faellt VOR den neuen Gewichten. Bricht eine der
    # Zeilen zwischen save_pretrained und dem Schreiben der neuen Datei, laege
    # sonst ein neues Gewicht neben der Herkunft des vorigen Laufs, und der
    # Ueberschneidungs-Guard des Gates prueft gegen dessen Materialliste.
    (ziel / HERKUNFT_FILENAME).unlink(missing_ok=True)
    modell.save_pretrained(ziel)
    prozessor.save_pretrained(ziel)
    lizenz = _model_card_lizenz(basis_pfad)
    # Model-Card, Prozessor und Herkunft entstehen im SELBEN Schritt wie die
    # Gewichte: fehlt eines davon, bricht ein spaeterer Voll-Lauf oder
    # Gate-Lauf, und zwar erst nach der Stunde Training.
    (ziel / "README.md").write_text(
        "---\n"
        "library_name: transformers\n"
        f"license: {lizenz}\n"
        f"base_model: {kandidat.detector}\n"
        "---\n\n"
        f"# {slug}\n\n"
        f"Selbst nachtrainiertes Detektor-Gewicht (Story 8.8). Basis ist "
        f"{kandidat.detector} unter {lizenz or 'unbekannter Lizenz'}, "
        "nachtrainiert auf selbst erzeugten Pseudo-Labels aus eigenem "
        "Material. Es ist kein fremder annotierter Datensatz eingeflossen. "
        f"Herkunft und Filterkriterien stehen vollstaendig in "
        f"`{HERKUNFT_FILENAME}` daneben.\n\n"
        f"Trainingsmaterial: {MATERIAL_ATTRIBUTION}\n",
        encoding="utf-8",
    )
    herkunft = {
        "basismodell": {
            "repo_id": kandidat.detector,
            "version": _basis_version(basis_pfad),
            "lizenz": lizenz or None,
            "detector_klasse": kandidat.detector_klasse,
        },
        "trainingsmaterial": [
            {
                "datei": eintrag["name"],
                "sha256": eintrag["sha256"],
                "aufloesung": eintrag["aufloesung"],
                "frame_bereich": eintrag["frame_bereich"],
                "lizenz": MATERIAL_LIZENZ,
                "attribution": MATERIAL_ATTRIBUTION,
            }
            # Nur Videos, aus denen wirklich Labels kamen: ein Video ohne
            # gelabelte Frames traegt frame_bereich None, ist nie ins Gewicht
            # eingeflossen, und der Ueberschneidungs-Guard des Gates blockierte
            # sonst auf Material, das gar nicht trainiert wurde.
            for eintrag in bilanz["videos"]
            if eintrag["frame_bereich"]
        ],
        "label_verfahren": {
            "beschreibung": LABEL_VERFAHREN,
            "filterkriterien": bilanz["filterkriterien"],
            "parameterstand": bilanz["parameterstand"],
            "labels_sha256": bilanz["labels_sha256"],
            "labels_zeilen": bilanz["labels_zeilen"],
            "labels_detektor": bilanz["labels_detektor"],
            "labels_blob": bilanz["labels_blob"],
        },
        # Angabe, keine Zusicherung (AR-15): dieser Pfad etikettiert selbst,
        # es ist wirklich kein fremder annotierter Datensatz eingeflossen.
        "fremde_annotationen": "keine",
        "trainingsdaten": TRAININGSDATEN,
        "gewichte_sha256": _gewichte_sha256(ziel, _sha256),
        "lauf_utc": utc_now_iso(),
    }
    # Fail-fast auf der eigenen Ausgabe: was `_modell_eintraege` spaeter
    # ablehnen wuerde, darf hier gar nicht erst liegen bleiben.
    pruefe_herkunft(herkunft)
    (ziel / HERKUNFT_FILENAME).write_text(
        json.dumps(herkunft, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    ergebnis = {
        "slug": slug,
        "verzeichnis": str(ziel),
        "geraet": geraet,
        "epochen": verlaeufe,
        "bester_validierungsverlust": bester_verlust,
        "trainings_kacheln": len(training),
        "validierungs_kacheln": len(validierung),
        "laufzeit_training_s": time.monotonic() - beginn,
        "herkunft": herkunft,
    }
    print(
        f"Gewicht gespeichert: {ziel} (bester Validierungsverlust "
        f"{bester_verlust:.4f})",
        flush=True,
    )
    return ergebnis


def _gewichte_sha256(ziel: Path, sha256) -> str:
    """Hash der gespeicherten Gewichte; die einzige ehrliche Version des Artefakts.

    Ein lokal trainiertes Gewicht hat kein ``.cache/huggingface/trees/``-
    Verzeichnis und damit keine Revisions-Marke. Bei mehreren Shards steht
    der Hash ueber den sortierten Einzel-Hashes, damit er stabil bleibt.
    """
    import hashlib

    dateien = sorted(ziel.glob("*.safetensors"))
    if not dateien:
        # Ein leerer Hash passierte pruefe_herkunft (das Feld ist kein
        # Pflichtfeld) und wuerde im Manifest still zu version: null. Ein
        # lokales Gewicht ohne Hash hat gar keine ehrliche Version (AR-15).
        raise NachtrainingFehler(
            f"Unter {ziel} liegt nach dem Speichern keine *.safetensors-Datei. "
            "Ohne Gewichts-Hash gibt es keinen Herkunftsnachweis."
        )
    if len(dateien) == 1:
        return sha256(dateien[0])
    digest = hashlib.sha256()
    for datei in dateien:
        digest.update(sha256(datei).encode("ascii"))
    return digest.hexdigest()


def _basis_version(basis_pfad: Path) -> str | None:
    """Revisions-Marke des Basis-Snapshots, ``None`` wenn unbekannt (AR-11)."""
    trees = basis_pfad / ".cache" / "huggingface" / "trees"
    revisionen = sorted(p.stem for p in trees.glob("*.json")) if trees.is_dir() else []
    return revisionen[0] if len(revisionen) == 1 else None


# --- (0) Einstieg -----------------------------------------------------------


def run_nachtraining(
    data_dir: Path,
    config: VisionConfig,
    *,
    videos: list[Path],
    max_frames_je_video: int | None,
    arbeitsverzeichnis: Path,
    slug: str,
) -> int:
    """Label-Erzeugung und Training in einem Lauf.

    Exit-Codes wie ``run_messbasis``: 0 erfolgreich (Labels geschrieben und
    Gewicht gespeichert), 2 Aufruf- oder Materialfehler mit deutschem Grund.
    """
    import os

    os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")  # VOR torch (E-9)
    import random

    import cv2
    import numpy as np
    import torch

    from .kalibrierung import KalibrierungFehlt
    from .preflight import VideoUnlesbar
    from .tracking import HerkunftUnvollstaendig, ModellFehlt

    seed = config.tracking.seed
    random.seed(seed)
    np.random.seed(seed)
    # cv2 gehoert dazu, und zwar nicht optional: die Homographie-Kette
    # (fitte_homographie, fitte_segmente) zieht ueber RANSAC aus dem globalen
    # cv2-RNG. Ohne diesen Seed sind die Meter-Positionen und damit der
    # Feld-Filter zwischen zwei Laeufen verschieden, labels.jsonl traegt zwei
    # verschiedene sha256 und die eigene AC zum Label-Determinismus faellt
    # durch — aus einem Grund, der nirgends im Label-Code steht (NFR-4).
    cv2.setRNGSeed(seed)
    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True)
    torch.backends.cudnn.benchmark = False
    torch.backends.cudnn.deterministic = True

    try:
        pruefe_ziel_und_basis(data_dir, config, slug)
        bilanz = pseudo_labels(
            data_dir,
            config,
            videos=videos,
            max_frames_je_video=max_frames_je_video,
            arbeitsverzeichnis=arbeitsverzeichnis,
        )
        ergebnis = trainiere(
            data_dir,
            config,
            arbeitsverzeichnis=arbeitsverzeichnis,
            slug=slug,
            bilanz=bilanz,
        )
    except (
        NachtrainingFehler,
        HerkunftUnvollstaendig,
        KalibrierungFehlt,
        VideoUnlesbar,
        ModellFehlt,
        VisionConfigError,
    ) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (OSError, cv2.error) as exc:
        print(f"Nachtraining fehlgeschlagen: {exc}", file=sys.stderr)
        return 2
    print(
        f"Nachtraining abgeschlossen: {bilanz['labels_zeilen']} Kacheln, "
        f"Gewicht unter {ergebnis['verzeichnis']}."
    )
    return 0


# --- (3) Gate ---------------------------------------------------------------


def _lade_herkunft(data_dir: Path, slug: str) -> dict:
    """Herkunft des zu pruefenden Gewichts, mit allen Vollstaendigkeits-Guards.

    Geprueft wird VOR dem Gate-Lauf: Model-Card mit Lizenz,
    ``preprocessor_config.json`` und ``herkunft.json``. Fehlt eines davon,
    liefe die Stunde Messung ins Leere oder ein spaeterer Voll-Lauf endete
    in ``LizenzError``.
    """
    from squadvector_core.vision import HERKUNFT_FILENAME, modell_pfad

    from .tracking import _model_card_lizenz, pruefe_herkunft

    pfad = modell_pfad(data_dir, slug)
    if not (pfad / "config.json").is_file():
        raise NachtrainingFehler(
            f"Unter {pfad} liegt kein Modell-Verzeichnis. Erst "
            "`squadvector-pipeline cv-nachtraining` fahren."
        )
    if not _model_card_lizenz(pfad):
        raise NachtrainingFehler(
            f"Das Gewicht unter {pfad} traegt keine Model-Card mit "
            "Lizenz-Frontmatter. Ein spaeterer Voll-Lauf endete damit in "
            "LizenzError, und zwar erst nach der teuren Phase."
        )
    if not (pfad / "preprocessor_config.json").is_file():
        raise NachtrainingFehler(
            f"Dem Gewicht unter {pfad} fehlt die preprocessor_config.json. "
            "Ohne den mitgespeicherten Prozessor laesst es sich nicht laden."
        )
    herkunft_pfad = pfad / HERKUNFT_FILENAME
    if not herkunft_pfad.is_file():
        raise NachtrainingFehler(
            f"Dem Gewicht unter {pfad} fehlt {HERKUNFT_FILENAME}. Nach AR-15 "
            "gibt es kein Gewichts-Artefakt ohne Herkunfts-Eintrag."
        )
    try:
        herkunft = json.loads(herkunft_pfad.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise NachtrainingFehler(
            f"{herkunft_pfad} ist kein gueltiges JSON: {exc}"
        ) from exc
    pruefe_herkunft(herkunft)
    return herkunft


def pruefe_ueberschneidung(herkunft: dict, video_sha256: str, video_name: str) -> None:
    """Bricht ab, wenn das Gate-Video im Trainingsmaterial steht.

    Der Guard vergleicht Datei-Hashes: er faengt die identische Datei, nicht
    den Fall, dass ein Trainingsvideo die Gate-Frames als Teilmenge enthaelt.
    Genau dieser Fall existiert real (files/117092_panorama_1st_half-005.mp4
    enthaelt den Gate-Auszug), der Schutz ist damit teils organisatorisch und
    das Entscheid-Artefakt sagt das im Klartext.
    """
    for eintrag in herkunft.get("trainingsmaterial") or ():
        if eintrag.get("sha256") == video_sha256:
            raise NachtrainingFehler(
                f"Das Gate-Video {video_name} steht mit demselben sha256 "
                f"({video_sha256[:12]}) in der Herkunft des Gewichts. Dann "
                "misst das Gate auf Trainingsmaterial, und die Zahl waere "
                "wertlos statt optimistisch."
            )


def _feld(quelle: dict, schluessel: str, ersatz: str = "unbekannt"):
    """Liest ein Feld, das nach AR-15 nicht Pflicht ist.

    ``pruefe_herkunft`` erzwingt vier Pflichtfelder, der Bericht liest ein
    Dutzend weitere. Eine fremde oder von Hand geschriebene ``herkunft.json``
    passiert die Pruefung und braeche hier sonst mit KeyError, und zwar erst
    nach der vollen Messstunde.
    """
    wert = quelle.get(schluessel)
    return ersatz if wert in (None, "", [], {}) else wert


def _paar(quelle: dict, schluessel: str) -> tuple:
    """Zwei Zahlen wie ``aufloesung`` oder ``frame_bereich``, sonst Fragezeichen."""
    wert = quelle.get(schluessel)
    if isinstance(wert, (list, tuple)) and len(wert) == 2:
        return tuple(wert)
    return ("?", "?")


def _markdown_gate(bericht: dict) -> str:
    from .auswahl_gate import _zahl_oder_strich

    gate = bericht["gate"]
    referenz = bericht["referenz"]
    herkunft = bericht["herkunft"]
    basis = herkunft["basismodell"]
    label = herkunft["label_verfahren"]
    zeilen = [
        "# Nachtrainings-Gate CV-Detektor (Story 8.8, AR-21)",
        "",
        f"Erzeugt: {bericht['lauf_utc']} · "
        "`squadvector-pipeline cv-nachtraining-gate`",
        "",
        "## Urteil",
        "",
        f"**{gate['urteil'].upper()}**: Precision {_zahl_oder_strich(gate['precision'])} "
        f"gegen Boden {gate['precision_min']:g}, Recall "
        f"{_zahl_oder_strich(gate['recall'])} gegen Boden {gate['recall_min']:g}. "
        "Beide Boeden stehen in configs/domain.yaml (vision.nachtraining), eine "
        "nicht bestimmte Kennzahl besteht nicht.",
        "",
        f"Zero-shot-Referenz ueber dasselbe Segment: Precision "
        f"{referenz['precision']:.3f}, Recall {referenz['recall']:.3f} "
        f"(Quelle: `{referenz['quelle']}`, Kandidat "
        f"{referenz['kandidat']}).",
        "",
        "## Reichweite des Ergebnisses",
        "",
        "> " + bericht["reichweite"],
        "",
        "> " + bericht["ueberschneidungs_guard"],
        "",
        "## Messbasis",
        "",
        f"- Video: `{bericht['segment']['video']}`",
        f"- GSR-Ground-Truth: `{bericht['segment']['gsr']}`",
        f"- Segment: {bericht['segment']['minuten']} min, "
        f"{bericht['segment']['frames']} Frames bei {bericht['segment']['fps']} fps",
        f"- Matching: Fusspunkt-Distanz <= "
        f"{bericht['segment']['fusspunkt_radius_px']} px, Feld-Filter "
        f"{bericht['segment']['feld_filter']['art']} "
        f"({bericht['segment']['feld_filter']['gt_im_feld']} von "
        f"{bericht['segment']['feld_filter']['gt_roh']} GT-Instanzen im Feld)",
        f"- Tracker unveraendert: {bericht['kandidat']['tracker']}, Kachelung "
        f"{bericht['segment']['kachelung']['spalten']}x"
        f"{bericht['segment']['kachelung']['zeilen']} mit "
        f"{bericht['segment']['kachelung']['ueberlappung_px']} px Ueberlappung",
        "",
        "## Basismodell und Herkunft",
        "",
        f"- Basismodell: `{basis['repo_id']}` ({basis['detector_klasse']}), "
        f"Version {_feld(basis, 'version')}, Lizenz "
        f"{_feld(basis, 'lizenz')}",
        f"- Nachtrainiertes Gewicht: `{bericht['kandidat']['detector']}`, "
        f"sha256 {str(_feld(herkunft, 'gewichte_sha256'))[:12]}",
        f"- Label-Verfahren: {_feld(label, 'beschreibung')}",
        f"- Labels: {_feld(label, 'labels_zeilen')} Kacheln, "
        f"{_feld(label, 'labels_detektor')} vom Detektor, "
        f"{_feld(label, 'labels_blob')} aus der Blob-Suche, "
        f"labels.jsonl sha256 {str(_feld(label, 'labels_sha256'))[:12]}",
        "",
        "| Trainingsvideo | sha256 | Aufloesung | Frame-Bereich | Datenlizenz |",
        "|---|---|---|---|---|",
    ]
    for eintrag in herkunft["trainingsmaterial"]:
        bereich = _paar(eintrag, "frame_bereich")
        aufloesung = _paar(eintrag, "aufloesung")
        zeilen.append(
            f"| `{_feld(eintrag, 'datei')}` | {str(_feld(eintrag, 'sha256'))[:12]} | "
            f"{aufloesung[0]}x{aufloesung[1]} | "
            f"{bereich[0]} bis {bereich[1]} | {_feld(eintrag, 'lizenz')} |"
        )
    if herkunft["trainingsmaterial"]:
        # Die Attributionspflicht der Datenlizenz gilt fuer das abgeleitete
        # Werk, also auch fuer diesen Bericht (CC BY 4.0).
        zeilen += [
            "",
            f"> Attribution: {_feld(herkunft['trainingsmaterial'][0], 'attribution')}",
        ]
    zeilen += [
        "",
        "## Hardware und Laufzeit",
        "",
        f"- CPU: {bericht['hardware']['cpu'] or 'unbekannt'} "
        f"({bericht['hardware']['kerne']} Kerne)",
        f"- GPU: {bericht['hardware']['gpu'] or 'keine'}, Geraet "
        f"{bericht['hardware']['geraet']}",
        f"- Gate-Lauf (Detektion und Tracking): "
        f"{bericht['laufzeit']['kandidat_s']:.1f} s",
        f"- Label-Erzeugung und Training: {bericht['laufzeit']['hinweis']}",
        "",
        "## Kennzahlen",
        "",
        "| Klasse | Precision | Recall | Treffer | Falsch-Positiv | Verpasst |",
        "|---|---|---|---|---|---|",
        f"| Spieler (nachtrainiert) | {_zahl_oder_strich(bericht['spieler']['precision'])} "
        f"| {_zahl_oder_strich(bericht['spieler']['recall'])} "
        f"| {bericht['spieler']['treffer']} | {bericht['spieler']['falsch_positiv']} "
        f"| {bericht['spieler']['verpasst']} |",
        f"| Spieler (zero-shot) | {referenz['precision']:.3f} | "
        f"{referenz['recall']:.3f} | — | — | — |",
        f"| Ball (nachtrainiert) | {_zahl_oder_strich(bericht['ball']['precision'])} "
        f"| {_zahl_oder_strich(bericht['ball']['recall'])} "
        f"| {bericht['ball']['treffer']} | {bericht['ball']['falsch_positiv']} "
        f"| {bericht['ball']['verpasst']} |",
        f"| Ball (zero-shot) | {referenz['ball_precision']:.3f} | — | 0 | "
        f"{referenz['ball_falsch_positiv']} | — |",
        "",
        "> Trainiert wurde ausschliesslich auf `person`. Jede Ball-Vorhersage "
        "in einer Trainingskachel wurde damit als Hintergrund bestraft, die "
        "Ball-Faehigkeit degradiert. Das wird gemessen und berichtet statt "
        "versteckt; nutzersichtbar regrediert nichts, weil Story 8.7 alle "
        "ballbezogenen Kennzahlen ohnehin verweigert, solange ball_praezision "
        "null ist.",
        "",
        f"- Track-Abdeckung: {_zahl_oder_strich(bericht['spieler']['track_abdeckung'])}, "
        f"ID-Wechsel je Spieler je 10 min: "
        f"{_zahl_oder_strich(bericht['spieler']['id_wechsel_pro_spieler_10min'], 1)}",
        f"- Lizenzen: {json.dumps(bericht['lizenzen'], ensure_ascii=False)}",
        "",
        "## Folge",
        "",
        bericht["entscheid"],
        "",
        "<details><summary>Parameterstand des Laufs</summary>",
        "",
        "```json",
        json.dumps(bericht["parameter"], ensure_ascii=False, indent=2),
        "```",
        "",
        "</details>",
        "",
    ]
    return "\n".join(zeilen) + "\n"


def _schreibe_gate(ausgabe: Path, bericht: dict) -> tuple[Path, Path]:
    """``.md`` und ``.json`` mit ANGEHAENGTER Endung, nie ueber ``with_suffix``.

    ``with_suffix`` ersetzt alles hinter dem letzten Punkt: ein Stamm wie
    ``gate_10.0min`` liefe damit in ``gate_10.md`` (Befund aus dem Review
    von Story 8.6).
    """
    stamm = ausgabe.parent / ausgabe.name.removesuffix(".md").removesuffix(".json")
    md_pfad = stamm.parent / f"{stamm.name}.md"
    json_pfad = stamm.parent / f"{stamm.name}.json"
    md_pfad.parent.mkdir(parents=True, exist_ok=True)
    # Erst rendern, dann beides schreiben: scheitert das Rendern, liegt sonst
    # ein halbes Artefakt-Paar da, und der Lauf ist nach der vollen Messstunde
    # trotzdem ohne Bericht.
    markdown = _markdown_gate(bericht)
    json_pfad.write_text(
        json.dumps(bericht, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    md_pfad.write_text(markdown, encoding="utf-8")
    return md_pfad, json_pfad


def run_nachtraining_gate(
    data_dir: Path,
    config: VisionConfig,
    *,
    video: Path,
    gsr: Path,
    minuten: float,
    gewichte: str,
    ausgabe: Path,
) -> int:
    """Misst das nachtrainierte Gewicht gegen dieselbe Ground Truth.

    Eigenes Gate statt einer Erweiterung von ``run_auswahl_gate``: dessen
    Entscheid haengt an den nach AR-21 eingefrorenen Schwellen von Story 8.2
    (Precision 0,60, Recall 0,55), diese Story entscheidet gegen 0,85 und
    0,80. Dieselbe Funktion fuer beide Entscheide machte Bericht und
    Exit-Code zweideutig. Gemessen wird trotzdem nachweislich dasselbe: alle
    Loader und Bewerter kommen aus ``auswahl_gate``.

    Exit-Codes: 0 Boden gehalten, 1 Boden verfehlt (Artefakt-Paar steht in
    BEIDEN Faellen), 2 Aufruf- oder Materialfehler.
    """
    import os

    os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")  # VOR torch (E-9)
    import random

    import cv2
    import numpy as np
    import supervision as sv
    import torch

    from squadvector_core.jobs import utc_now_iso
    from squadvector_core.vision import Kandidat

    from .auswahl_gate import (
        AuswahlGateFehler,
        _fusspunkt,
        _gsr_annotationen,
        _gsr_bilder,
        _hardware,
        _im_polygon,
        _laufe_kandidat,
        _lizenzen,
        _paket_version,
        _pitch_polygon,
        angleichung,
        bewerte_detektion,
        bewerte_tracks,
    )
    from .tracking import (
        KLASSE_BALL,
        KLASSE_SPIELER,
        HerkunftUnvollstaendig,
        ModellFehlt,
        _sha256,
    )

    seed = config.tracking.seed
    random.seed(seed)
    np.random.seed(seed)
    # run_auswahl_gate setzt cv2.setRNGSeed nicht, das ist ein bekannter
    # Mangel und wird hier nicht wiederholt (NFR-4).
    cv2.setRNGSeed(seed)
    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True)
    torch.backends.cudnn.benchmark = False
    torch.backends.cudnn.deterministic = True

    beginn = time.monotonic()
    try:
        if not video.is_file():
            raise NachtrainingFehler(f"Das Video {video} existiert nicht.")
        if not gsr.is_file():
            raise NachtrainingFehler(f"Die GSR-Datei {gsr} existiert nicht.")
        herkunft = _lade_herkunft(data_dir, gewichte)
        pruefe_ueberschneidung(herkunft, _sha256(video), video.name)

        basis = _basis_kandidat(config)
        kandidat = Kandidat(
            name="nachtrainiert",
            detector=gewichte,
            detector_klasse=herkunft["basismodell"]["detector_klasse"],
            # Unveraenderter Tracker: nur so ist der gemessene Effekt
            # eindeutig dem Detektor zurechenbar (Epic-AC).
            tracker=basis.tracker,
        )

        capture = cv2.VideoCapture(str(video))
        if not capture.isOpened():
            raise NachtrainingFehler(f"Das Video {video} laesst sich nicht oeffnen.")
        try:
            video_breite = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
            video_hoehe = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
            fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
            gesamt = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        finally:
            capture.release()
        if fps <= 0:
            raise NachtrainingFehler(
                f"Das Video {video.name} nennt keine Bildrate. Ohne sie laesst "
                "sich weder das Segment abgrenzen noch die Kennzahl je 10 "
                "Minuten bilden."
            )
        frames = int(round(minuten * 60.0 * fps))
        if gesamt > 0:
            frames = min(frames, gesamt)
        if frames <= 0:
            raise NachtrainingFehler("Das Segment umfasst null Frames.")

        id_zu_frame, gsr_breite, gsr_hoehe = _gsr_bilder(gsr, frames)
        if len(id_zu_frame) < frames:
            # Wie in run_auswahl_gate, nur im print-Stil dieses Moduls: eine
            # stille Kuerzung liesse im Bericht minuten: 10.0 neben einer
            # kleineren Framezahl stehen.
            print(
                f"Die GSR-Datei deckt nur {len(id_zu_frame)} der {frames} "
                "Segment-Frames ab; das Segment wird darauf gekuerzt.",
                file=sys.stderr,
                flush=True,
            )
        frames = min(frames, len(id_zu_frame))
        sx, sy, angleichung_text = angleichung(
            gsr_breite, gsr_hoehe, video_breite, video_hoehe
        )
        gt_frames = _gsr_annotationen(gsr, id_zu_frame, (sx, sy))
        dauer_s = frames / fps
        ring = _pitch_polygon(gsr, id_zu_frame, (sx, sy), gsr_breite, gsr_hoehe)
        polygon = np.array(ring, dtype=np.float32)
        gt_roh = sum(len(v) for v in gt_frames.values())
        gt_frames = {
            frame: [g for g in eintraege if _im_polygon(polygon, *_fusspunkt(g["box"]), cv2)]
            for frame, eintraege in gt_frames.items()
        }
        gt_feld = sum(len(v) for v in gt_frames.values())

        radius = float(config.auswahl_gate.fusspunkt_radius_px)
        det_frames, track_frames, laufzeit = _laufe_kandidat(
            data_dir, kandidat, config, video, frames, fps, polygon, torch, cv2, np, sv
        )
        spieler = {
            **bewerte_detektion(gt_frames, det_frames, klasse=KLASSE_SPIELER, radius=radius),
            **bewerte_tracks(
                gt_frames, track_frames, klasse=KLASSE_SPIELER, dauer_s=dauer_s, radius=radius
            ),
        }
        ball = {
            **bewerte_detektion(gt_frames, det_frames, klasse=KLASSE_BALL, radius=radius),
            **bewerte_tracks(
                gt_frames, track_frames, klasse=KLASSE_BALL, dauer_s=dauer_s, radius=radius
            ),
        }
        gate = gate_block(spieler["precision"], spieler["recall"], config)
        entscheid = (
            "Der Boden ist gehalten: Story 8.9 startet, und der nachtrainierte "
            "Detektor wird in configs/domain.yaml als Kandidat aufgenommen und "
            "gewaehlt."
            if gate["urteil"] == "bestanden"
            else (
                "Der Boden ist verfehlt. Der zero-shot-Detektor bleibt in "
                "Betrieb, vision.auswahl_gate.gewaehlt bleibt unveraendert, und "
                "Story 8.9 entfaellt. Die Story ist damit fertig, nicht "
                "gescheitert."
            )
        )
        bericht = {
            "schema_version": 1,
            "lauf_utc": utc_now_iso(),
            "gate": gate,
            "referenz": {
                "quelle": REFERENZ_QUELLE,
                "kandidat": basis.name,
                "precision": REFERENZ_PRECISION,
                "recall": REFERENZ_RECALL,
                "ball_precision": REFERENZ_BALL_PRECISION,
                "ball_falsch_positiv": REFERENZ_BALL_FALSCH_POSITIV,
            },
            "reichweite": (
                "Trainingsmaterial und Gate-Segment stammen aus derselben "
                "Partie 117092, dieselbe Kamera, dasselbe Stadion, dieselben "
                "zwei Mannschaften, dieselbe Beleuchtung. Der gemessene Wert "
                "gilt damit fuer diese Partie und ist keine belegte Aussage "
                "ueber fremdes Material. Frame-disjunkt ist die Wahl belegbar, "
                "domaenen-disjunkt ist sie nicht."
            ),
            "ueberschneidungs_guard": (
                "Der sha256-Guard vergleicht Datei-Hashes: er faengt die "
                "identische Datei, nicht den Fall, dass ein Trainingsvideo die "
                "Gate-Frames als Teilmenge enthaelt. Genau dieser Fall "
                "existiert real, files/117092_panorama_1st_half-005.mp4 "
                "enthaelt den Gate-Auszug. Der Schutz ist damit teils "
                "organisatorisch."
            ),
            "kandidat": {
                "name": kandidat.name,
                "detector": kandidat.detector,
                "detector_klasse": kandidat.detector_klasse,
                "tracker": kandidat.tracker,
            },
            "segment": {
                "video": str(video),
                "gsr": str(gsr),
                "minuten": minuten,
                "frames": frames,
                "fps": fps,
                "dauer_s": dauer_s,
                "video_aufloesung": f"{video_breite}x{video_hoehe}",
                "gsr_aufloesung": f"{gsr_breite}x{gsr_hoehe}",
                "angleichung": angleichung_text,
                "matching": "fusspunkt-distanz",
                "fusspunkt_radius_px": config.auswahl_gate.fusspunkt_radius_px,
                "feld_filter": {
                    "art": "pitch-polygon aus GSR-Seitenlinien",
                    "gt_roh": gt_roh,
                    "gt_im_feld": gt_feld,
                },
                "kachelung": {
                    "spalten": config.tracking.kachelung.spalten,
                    "zeilen": config.tracking.kachelung.zeilen,
                    "ueberlappung_px": config.tracking.kachelung.ueberlappung_px,
                },
            },
            "hardware": _hardware(torch),
            "versionen": {
                "python": sys.version.split()[0],
                "torch": torch.__version__,
                "transformers": _paket_version("transformers"),
                "trackers": _paket_version("trackers"),
                "opencv": cv2.__version__,
                "numpy": np.__version__,
            },
            "laufzeit": {
                "kandidat_s": laufzeit,
                "gesamt_s": time.monotonic() - beginn,
                "hinweis": (
                    "Label-Erzeugung und Training laufen im eigenen Kommando "
                    "cv-nachtraining; ihre Laufzeiten stehen als "
                    "laufzeit_label_s und laufzeit_training_s in der "
                    "bilanz.json des Arbeitsverzeichnisses."
                ),
            },
            "spieler": spieler,
            "ball": ball,
            "lizenzen": _lizenzen(data_dir, kandidat),
            "herkunft": herkunft,
            "parameter": {
                "nachtraining": _filterkriterien(config),
                **_parameterstand(config),
            },
            "entscheid": entscheid,
        }
    except (
        NachtrainingFehler,
        HerkunftUnvollstaendig,
        AuswahlGateFehler,
        ModellFehlt,
        VisionConfigError,
    ) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (OSError, cv2.error) as exc:
        print(f"Nachtrainings-Gate fehlgeschlagen: {exc}", file=sys.stderr)
        return 2

    # Schreiben im eigenen try: ein OSError nach stundenlanger Messung ist ein
    # Umgebungsfehler (Exit 2), kein Traceback.
    try:
        md_pfad, json_pfad = _schreibe_gate(ausgabe, bericht)
    except OSError as exc:
        print(
            f"Der Bericht laesst sich nicht nach {ausgabe} schreiben: {exc}",
            file=sys.stderr,
        )
        return 2
    print(f"Bericht: {md_pfad}")
    print(f"Rohzahlen: {json_pfad}")
    print(entscheid)
    return 0 if gate["urteil"] == "bestanden" else 1
