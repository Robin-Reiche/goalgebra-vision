"""Tracking-Lauf (Story 8.2, AC-2 bis AC-6): Detektion, Team, Tracks.

Genau EIN Dekodier-Durchlauf ueber das Video (E-4). Die vier von AC-2
geforderten Phasen bleiben einzeln sichtbar, kosten aber zusammen nur
diesen einen Durchlauf:

1. ``objekterkennung`` — der Durchlauf. Je Frame Detektion (COCO ``person``
   und ``sports ball``), Feld-Akteur-Filter ueber die Rasenmaske am
   Fusspunkt (E-7) und im selben Zug die Torso-Farbe je Person (E-6).
   Ergebnis: ``tracks/detektionen.parquet``, je Batch als Row-Group
   gestreamt statt als Dict-Liste im RAM.
2. ``team-zuordnung`` — k-Means k=2 ueber die Farben aus dem Parquet,
   Zentren einmal gefittet und eingefroren. Kein Frame-Zugriff.
3. ``spieler-tracking`` / 4. ``ball-tracking`` — Tracker ueber die
   Detektionen der jeweiligen Klasse aus dem Parquet. Kein Frame-Zugriff.

Story 8.3 haengt drei weitere sichtbare Phasen an: ``feldkalibrierung``
(Homographie Bild -> kanonischer Pitch-Frame), ``kamerakompensation``
(Drift der festen Kamera plus die Positionen in Metern) und ``kennzahlen``
(physische Metriken je Track, Ballbesitz sowie Pass- und Schuss-Heuristik je
Team). Sie rechnen in den Modulen ``kalibrierung``, ``kamerabewegung`` und
``kennzahlen``; dieser Job ruft sie nur auf und schreibt die Artefakte.

Davor liegen ``modelle laden`` und ``input-hash``, danach ``manifest``.

Die Tracks tragen ausschliesslich anonyme, lauf-lokale Track-IDs: keine
``player_id``, keine Trikotnummer, kein Name, auch nicht zum Debuggen
(AC-6, AR-5, AD-3). Der Job schreibt nach ``tracks/``, ``manifest.json``
und seinen Job-Status, NIE in ``data/app.db`` (AR-6). Modell-Gewichte
kommen ausschliesslich lokal aus ``data/models/`` (E-5, NFR-1).
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import logging
import os
import queue
import sys
import threading
import time
from pathlib import Path

from squadvector_core.jobs import (
    LOCK_DOMAIN_VISION,
    LOG_FILENAME,
    JobsConfig,
    JobStatusError,
    job_dir,
    utc_now_iso,
)
from squadvector_core.lizenzen import LizenzAllowlist, LizenzError, load_lizenz_allowlist
from squadvector_core.vision import (
    CALIBRATION_DIRNAME,
    DETEKTIONEN_FILENAME,
    GUETE_FILENAME,
    HERKUNFT_FILENAME,
    INPUT_DIRNAME,
    KALIBRIERUNG_FILENAME,
    KAMERABEWEGUNG_FILENAME,
    LAUF_FILENAME,
    MANIFEST_FILENAME,
    METRICS_DIRNAME,
    PITCH_BREITE_M,
    PITCH_LAENGE_M,
    POSITIONEN_FILENAME,
    QUALITY_DIRNAME,
    TEAM_KENNZAHLEN_FILENAME,
    TRACK_KENNZAHLEN_FILENAME,
    TRACKS_DIRNAME,
    TRACKS_FILENAME,
    Kandidat,
    VisionConfig,
    VisionConfigError,
    analyse_dir,
    modell_pfad,
)

from ..jobs import PipelineLockError, pipeline_lock
from ..jobs.runner import JobCancelled, JobRunner
from ..refresh import _stderr_targets
from .kalibrierung import (
    KalibrierungFehlt,
    fitte_homographie,
    fitte_segmente,
    projiziere,
    reprojektionsfehler,
    sammle_linienpunkte,
)
from .kamerabewegung import DRIFT_SPALTEN, schaetze_drift
from .kennzahlen import positionen as berechne_positionen
from .kennzahlen import team_kennzahlen, track_kennzahlen
from .preflight import VideoUnlesbar, _finde_video, rasen_maske

log = logging.getLogger("squadvector.vision")

JOB_TYPE = "cv-tracking"

# Festes Vokabular in Ausfuehrungsreihenfolge: der Phasen-String traegt nie
# eine Zahl, sonst faellt er durch die PHASE_LABELS-Map im Frontend und
# erscheint dort als Rohtext (E-3). Der Fortschritt ist der eigene Kanal.
PHASEN = (
    "modelle laden",
    "input-hash",
    "objekterkennung",
    "team-zuordnung",
    "spieler-tracking",
    "ball-tracking",
    "feldkalibrierung",
    "kamerakompensation",
    "kennzahlen",
    "manifest",
)

KLASSE_SPIELER = "spieler"
KLASSE_BALL = "ball"

# COCO-Klassennamen beider Kandidaten-Detektoren auf unser Vokabular. Beide
# Modelle sind COCO-vortrainiert und kennen keine Torwart- oder
# Schiedsrichter-Klasse — das ist der dokumentierte Grund, warum Story 8.5
# die manuelle Team-Korrektur nachreicht (E-6).
COCO_KLASSEN = {"person": KLASSE_SPIELER, "sports ball": KLASSE_BALL}

TRACKER_KLASSEN = {"bytetrack": "ByteTrackTracker", "ocsort": "OCSORTTracker"}

# Spalten von tracks.parquet. Diese Liste IST der Vertrag aus AC-6: keine
# player_id, keine club_id, keine Trikotnummer, kein Name, nichts, was auf
# eine kanonische Personen-ID fuehrt. Ein Test vergleicht das geschriebene
# Schema gegen genau diese Liste.
TRACKS_SPALTEN = (
    "frame",
    "zeit_s",
    "track_id",
    "klasse",
    "team",
    "bbox_x",
    "bbox_y",
    "bbox_w",
    "bbox_h",
    "konfidenz",
)

# Beide Kandidaten laufen als COCO-vortrainierte Modelle, ohne Fine-Tuning
# (E-11). Die LIZENZ steht bewusst nicht hier: sie wird aus der Model-Card
# des lokal abgelegten Snapshots gelesen statt hier behauptet.
DETEKTOR_TRAININGSDATEN = "COCO 2017 (CC-BY-4.0 Annotationen, Bilder nach Flickr-Terms)"
# ByteTrack und OC-SORT sind reine Zuordnungs-Algorithmen ohne Gewichte.
# "trainingsfrei" ist eine gueltige Herkunft, leer waere ein AC-1-Verstoss.
TRACKER_TRAININGSDATEN = "keine (trainingsfrei)"
TRACKER_LIZENZ = "Apache-2.0"  # roboflow/trackers, bestaetigt im Paket-Metadatum
TRACKER_QUELLE = "https://github.com/roboflow/trackers"


# Die vier Pflichtfelder des Herkunfts-Eintrags eines selbst nachtrainierten
# Gewichts (AR-15 in der Fassung vom 2026-07-27). Schreiber (nachtraining.py)
# und Leser (_modell_eintraege) stehen auf genau dieser Liste.
# ``fremde_annotationen`` ist eine Angabe, keine Zusicherung: entweder "keine"
# oder der benannte fremde Datensatz samt seiner Nutzungsbedingung. Der Vorname
# ``keine_fremden_annotationen`` liess nur die Antwort "ja" zu und war damit
# fuer jedes fremdvortrainierte Gewicht nur wahrheitswidrig zu fuellen.
HERKUNFT_PFLICHTFELDER = (
    "basismodell",
    "trainingsmaterial",
    "label_verfahren",
    "fremde_annotationen",
)


class ModellFehlt(Exception):
    """Die Gewichte liegen nicht lokal; der Job laedt nie still nach (E-5)."""


class HerkunftUnvollstaendig(Exception):
    """Ein nachtrainiertes Gewicht ohne vollstaendigen Herkunfts-Eintrag (AR-15).

    Der Lauf endet damit failed, bevor ein Manifest entsteht: ein Artefakt,
    das seine Trainings-Herkunft nicht belegt, darf gar nicht erst
    ausgewiesen werden.
    """


class KeineDetektionen(Exception):
    """Der ganze Lauf fand keine einzige Personen-Detektion (AC-4)."""


# --- Bildverarbeitung -------------------------------------------------------


def _auf_rasen(maske, x: float, y: float, radius: int, np) -> bool:
    """Feld-Akteur-Filter (E-7): liegt der Fusspunkt in einer Rasen-Umgebung?

    Modellfreier Ersatz fuer die Pitch-Polygon-Filterung, die erst mit der
    Homographie aus Story 8.3A moeglich ist. Zuschauer, Betreuer und
    Ersatzbank stehen nicht auf Rasen und fallen damit raus.
    """
    hoehe, breite = maske.shape[:2]
    xi, yi = int(round(x)), int(round(y))
    y0, y1 = max(0, yi - radius), min(hoehe, yi + radius + 1)
    x0, x1 = max(0, xi - radius), min(breite, xi + radius + 1)
    if y0 >= y1 or x0 >= x1:
        return False
    umgebung = maske[y0:y1, x0:x1]
    return int(np.count_nonzero(umgebung)) * 2 > umgebung.size


def _torso_farbe(lab, maske, box, np) -> tuple[float | None, float | None]:
    """Median von Lab-a und Lab-b der Nicht-Rasen-Pixel im Torso (E-6).

    Nur die mittleren 50 % der Box: der Rand traegt vor allem Rasen, sonst
    clustert k-Means zuverlaessig Rasen gegen Nicht-Rasen statt Trikot
    gegen Trikot. L bleibt aussen vor, weil Schatten primaer L verschieben.
    """
    x1, y1, x2, y2 = box
    bbreite, bhoehe = x2 - x1, y2 - y1
    hoehe, breite = maske.shape[:2]
    cx0 = max(0, int(round(x1 + bbreite * 0.25)))
    cx1 = min(breite, int(round(x1 + bbreite * 0.75)))
    cy0 = max(0, int(round(y1 + bhoehe * 0.25)))
    cy1 = min(hoehe, int(round(y1 + bhoehe * 0.75)))
    if cx1 <= cx0 or cy1 <= cy0:
        return None, None
    nicht_rasen = maske[cy0:cy1, cx0:cx1] == 0
    if not nicht_rasen.any():
        # Nur Rasen im Torso: keine Trikotfarbe messbar. null heisst
        # unbekannt, nie 0 (AR-11).
        return None, None
    pixel = lab[cy0:cy1, cx0:cx1][nicht_rasen]
    return float(np.median(pixel[:, 1])), float(np.median(pixel[:, 2]))


# --- Detektor ---------------------------------------------------------------


class _Detektor:
    """Adapter um den transformers-Detektor: Frames rein, Boxen raus.

    Eigene, schmale Schnittstelle, damit die Tests sie ersetzen koennen
    (``_lade_detektor`` per Monkeypatch): ein 200-MB-Modell gehoert in
    keine Test-Suite, und geprueft wird hier die Job-Mechanik, nicht die
    Modellguete. Die misst allein das Auswahl-Gate gegen echtes Material.
    """

    def __init__(
        self,
        modell,
        prozessor,
        torch,
        min_konfidenz: float,
        id2klasse: dict,
        geraet: str = "cpu",
        halb: bool = False,
    ) -> None:
        self._modell = modell
        self._prozessor = prozessor
        self._torch = torch
        self._min_konfidenz = min_konfidenz
        self._id2klasse = id2klasse
        self._geraet = geraet
        self._halb = halb

    def vorbereiten(self, frames: list):
        """Der CPU-Anteil: BGR nach RGB, Skalieren, Normalisieren.

        Getrennt von ``detektiere_vorbereitet``, damit der Tracking-Job ihn
        in einen Vorlauf-Thread legen kann: gemessen kostet er 60 der 260 ms
        je Frame und lief bisher zwangslaeufig waehrend die GPU wartete
        (Messung 2026-07-25). Beruehrt bewusst kein CUDA — ein Tensor auf
        dem Geraet gehoert dem rechnenden Thread.
        """
        # cv2 liefert BGR, die Prozessoren erwarten RGB. copy(), weil der
        # negative Stride sonst bis in torch.from_numpy durchschlaegt.
        rgb = [frame[:, :, ::-1].copy() for frame in frames]
        eingabe = self._prozessor(images=rgb, return_tensors="pt")
        return eingabe, [[f.shape[0], f.shape[1]] for f in frames]

    def detektiere_vorbereitet(self, vorbereitet) -> list[list[tuple]]:
        """Der GPU-Anteil zu ``vorbereiten``: je Bild eine Boxenliste."""
        eingabe, masse = vorbereitet
        eingabe = eingabe.to(self._geraet)
        if self._halb:
            eingabe["pixel_values"] = eingabe["pixel_values"].half()
        with self._torch.inference_mode():
            ausgabe = self._modell(**eingabe)
        groessen = self._torch.tensor(masse, device=self._geraet)
        ergebnisse = self._prozessor.post_process_object_detection(
            ausgabe, threshold=self._min_konfidenz, target_sizes=groessen
        )
        gefunden = []
        for ergebnis in ergebnisse:
            boxen = []
            for box, score, label in zip(
                ergebnis["boxes"].tolist(),
                ergebnis["scores"].tolist(),
                ergebnis["labels"].tolist(),
            ):
                klasse = self._id2klasse.get(int(label))
                if klasse is not None:
                    boxen.append((*box, float(score), klasse))
            gefunden.append(boxen)
        return gefunden

    def detektiere(self, frames: list) -> list[list[tuple]]:
        """Je Frame eine Liste ``(x1, y1, x2, y2, score, klasse)``."""
        return self.detektiere_vorbereitet(self.vorbereiten(frames))


def _nms_kacheln(boxen: list[tuple], iou_max: float = 0.6) -> list[tuple]:
    """Greedy-NMS ueber Kachel-Grenzen: in der Ueberlappung sieht jede
    Detektion doppelt aus, die konfidenzstaerkere gewinnt (je Klasse)."""

    def iou(a, b):
        x1, y1 = max(a[0], b[0]), max(a[1], b[1])
        x2, y2 = min(a[2], b[2]), min(a[3], b[3])
        if x2 <= x1 or y2 <= y1:
            return 0.0
        schnitt = (x2 - x1) * (y2 - y1)
        union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - schnitt
        return schnitt / union if union > 0 else 0.0

    behalten: list[tuple] = []
    for box in sorted(boxen, key=lambda b: -b[4]):
        if all(b[5] != box[5] or iou(box, b) < iou_max for b in behalten):
            behalten.append(box)
    return behalten


def kachel_grenzen(breite: int, hoehe: int, kachelung) -> list[tuple[int, int, int, int]]:
    """Die Kachel-Rechtecke ``(x1, y1, x2, y2)`` eines Frames in Frame-Koordinaten.

    Reine Rechnung ohne Bilddaten und ohne numpy. Genau EINE Quelle der
    Kachel-Geometrie: die Trainings-Kacheln des Nachtrainings (Story 8.8)
    muessen dieselben Ausschnitte sein wie die Inferenz-Kacheln, sonst
    trainiert das Nachtraining auf einer anderen Verzerrung als das Gate
    misst. Eine zweite Fassung dieser Rechnung waere genau dieser Fehler.
    """
    spalten = kachelung.spalten
    zeilen = kachelung.zeilen
    rand = kachelung.ueberlappung_px
    grenzen = []
    for zeile in range(zeilen):
        for spalte in range(spalten):
            x1 = max(0, spalte * breite // spalten - (rand if spalte else 0))
            x2 = min(
                breite,
                (spalte + 1) * breite // spalten + (rand if spalte < spalten - 1 else 0),
            )
            y1 = max(0, zeile * hoehe // zeilen - (rand if zeile else 0))
            y2 = min(
                hoehe,
                (zeile + 1) * hoehe // zeilen + (rand if zeile < zeilen - 1 else 0),
            )
            grenzen.append((x1, y1, x2, y2))
    return grenzen


def kachel_schnitt(frame, kachelung, np):
    """Die Kachel-Ausschnitte eines Frames plus ihre Versaetze.

    Setzt auf ``kachel_grenzen`` auf. Wer nur die Rechtecke braucht, ruft
    die, wer die Bilddaten braucht, diese hier.
    """
    hoehe, breite = frame.shape[:2]
    kacheln, versaetze = [], []
    for x1, y1, x2, y2 in kachel_grenzen(breite, hoehe, kachelung):
        kacheln.append(np.ascontiguousarray(frame[y1:y2, x1:x2]))
        versaetze.append((x1, y1))
    return kacheln, versaetze


class _KachelDetektor:
    """Kachelt jeden Frame vor der Detektion (P-1, config: vision.tracking.kachelung).

    Das 3840er-Panorama wird vom Prozessor auf 640x640 skaliert, Spieler
    sind dann ~5 px klein und fallen unter die Konfidenz-Schwelle
    (gemessener Recall ohne Kachelung ~0.09, mit 3x2 ~0.45; spec-8-2,
    Debug Log 2026-07-21). Die Kacheln eines Frames laufen als ein Batch
    durch den Basis-Detektor, Boxen werden zurueckversetzt und ueber die
    Ueberlappung per NMS dedupliziert.
    """

    def __init__(self, basis: _Detektor, kachelung, np):
        self._basis = basis
        self._kachelung = kachelung
        self._np = np
        # Ein Basis-Detektor ohne Zweiteilung ist zulaessig: die Kachelung
        # braucht von ihm nur Boxen je Bild. Einmal aufgeloest statt je Frame.
        self._basis_vorbereiten = getattr(basis, "vorbereiten", None)

    def _schneiden(self, frame):
        return kachel_schnitt(frame, self._kachelung, self._np)

    def vorbereiten(self, frames: list):
        """Schneiden und Vorverarbeiten je Frame, ohne GPU (siehe _Detektor).

        Die Kacheln eines Frames bleiben ihr eigener Basis-Aufruf: gemessen
        sind groessere Buendel auf der 8-GB-Karte langsamer, nicht schneller
        (Kachel-Batch 48 auf 0.68x, Messung 2026-07-25).
        """
        vorbereitet = []
        for frame in frames:
            kacheln, versaetze = self._schneiden(frame)
            vorbereitet.append(
                (
                    self._basis_vorbereiten(kacheln)
                    if self._basis_vorbereiten
                    else kacheln,
                    versaetze,
                )
            )
        return vorbereitet

    def detektiere_vorbereitet(self, vorbereitet) -> list[list[tuple]]:
        gefunden = []
        for basis_vorbereitet, versaetze in vorbereitet:
            kachel_ergebnisse = (
                self._basis.detektiere_vorbereitet(basis_vorbereitet)
                if self._basis_vorbereiten
                else self._basis.detektiere(basis_vorbereitet)
            )
            boxen = []
            for (vx, vy), kachel_boxen in zip(versaetze, kachel_ergebnisse):
                for x1, y1, x2, y2, score, klasse in kachel_boxen:
                    boxen.append((x1 + vx, y1 + vy, x2 + vx, y2 + vy, score, klasse))
            gefunden.append(_nms_kacheln(boxen))
        return gefunden

    def detektiere(self, frames: list) -> list[list[tuple]]:
        return self.detektiere_vorbereitet(self.vorbereiten(frames))


def _resolve_geraet(torch) -> str:
    """CUDA wenn verfuegbar, sonst CPU (P-4-Entscheid 2026-07-21).

    Override per ``SQUADVECTOR_VISION_GERAET=cpu|cuda`` — der Schalter aus
    P-4, z. B. fuer Repro-Vergleiche: der Determinismus-Vertrag (E-9) gilt
    je Plattform, Bit-Identitaet zwischen CPU und GPU gibt es nicht.
    """
    override = os.environ.get("SQUADVECTOR_VISION_GERAET", "").strip().lower()
    if override in ("cpu", "cuda"):
        return override
    return "cuda" if torch.cuda.is_available() else "cpu"


def _lade_detektor(
    data_dir: Path,
    kandidat: Kandidat,
    min_konfidenz: float,
    torch,
    *,
    kachelung=None,
    np=None,
    praezision: str = "fp32",
):
    """Laedt Prozessor und Modell AUSSCHLIESSLICH lokal (E-5, NFR-1).

    Mit ``kachelung`` (KachelungConfig) und ``np`` kommt der Detektor
    gekachelt zurueck (P-1); ohne beides roh — die Tests ersetzen diese
    Funktion komplett und bleiben von der Kachelung unberuehrt.

    ``praezision='fp16'`` haelt die Gewichte in halber Genauigkeit. Nur auf
    CUDA: auf der CPU ist fp16 emuliert und damit langsamer statt schneller.
    """
    pfad = modell_pfad(data_dir, kandidat.detector)
    if not (pfad / "config.json").is_file():
        raise ModellFehlt(
            f"Die Modell-Gewichte für {kandidat.detector} liegen nicht unter "
            "data/models/. Einmalig `squadvector-pipeline cv-modelle-holen` ausführen."
        )
    import transformers

    modell_klasse = getattr(transformers, kandidat.detector_klasse, None)
    if modell_klasse is None:
        raise ModellFehlt(
            f"Die Detektor-Klasse '{kandidat.detector_klasse}' aus "
            f"configs/domain.yaml kennt transformers {transformers.__version__} "
            "nicht. Bitte den Kandidaten-Eintrag prüfen."
        )
    prozessor = transformers.AutoImageProcessor.from_pretrained(pfad, local_files_only=True)
    modell = modell_klasse.from_pretrained(pfad, local_files_only=True)
    modell.eval()
    id2klasse = {
        int(kennung): COCO_KLASSEN[str(name).lower()]
        for kennung, name in modell.config.id2label.items()
        if str(name).lower() in COCO_KLASSEN
    }
    if not id2klasse:
        raise ModellFehlt(
            f"Das Modell {kandidat.detector} kennt weder die COCO-Klasse "
            "'person' noch 'sports ball'. Für einen Tracking-Lauf ist es "
            "ungeeignet."
        )
    geraet = _resolve_geraet(torch)
    modell.to(geraet)
    halb = praezision == "fp16" and geraet == "cuda"
    if halb:
        modell.half()
    detektor = _Detektor(
        modell, prozessor, torch, min_konfidenz, id2klasse, geraet, halb
    )
    if kachelung is not None and np is not None:
        return _KachelDetektor(detektor, kachelung, np)
    return detektor


# --- Phasen -----------------------------------------------------------------


def _input_hash(video: Path, runner: JobRunner) -> str:
    """SHA-256 in Bloecken; der Fortschritt kommt aus den gelesenen Bytes.

    Haltepunkt je Block (AC-3): ueber einer 8-GB-Datei dauert der Hash
    Minuten, ein Abbruch darf nicht bis zum Phasenende warten. Der
    Fortschritt wird nur je vollem Prozentpunkt geschrieben, sonst
    erzeugte jeder 4-MiB-Block einen fsync auf status.json.
    """
    groesse = video.stat().st_size
    digest = hashlib.sha256()
    gelesen = 0
    letzter_prozent = -1
    with open(video, "rb") as handle:
        while block := handle.read(4 * 1024 * 1024):
            digest.update(block)
            gelesen += len(block)
            runner.check_cancel("input-hash")
            if groesse > 0:
                prozent = gelesen * 100 // groesse
                if prozent > letzter_prozent:
                    letzter_prozent = prozent
                    runner.set_fortschritt(gelesen / groesse)
    return digest.hexdigest()


def _erkenne(
    video: Path,
    detektor: _Detektor,
    config: VisionConfig,
    runner: JobRunner,
    ziel: Path,
    cv2,
    np,
) -> tuple[dict, list[int]]:
    """Der einzige Dekodier-Durchlauf (E-4): schreibt ``detektionen.parquet``.

    Jeder Batch geht als Row-Group direkt in die Datei, statt als
    Dict-Liste im RAM zu wachsen: bei 27.000 bis 67.000 Frames waeren das
    ueber eine Million Dicts und mehrere GB. Die ``team``-Spalte ist hier
    noch durchgehend null; die Phase ``team-zuordnung`` fuellt sie und
    schreibt die Datei neu (E-4, T-5.7).

    Haltepunkt nach jedem Batch, nicht erst am Phasenende (AC-3, E-10).
    Liefert die Lauf-Bilanz und die Indizes der verarbeiteten Frames.
    """
    # Lokal wie die anderen schweren Importe (T-5.2); pyarrow ist ueber
    # polars ohnehin im Lock.
    import pyarrow as pa
    import pyarrow.parquet as pq

    schema = pa.schema(
        [
            ("frame", pa.int64()),
            ("zeit_s", pa.float64()),
            ("klasse", pa.string()),
            ("team", pa.string()),
            ("bbox_x", pa.float64()),
            ("bbox_y", pa.float64()),
            ("bbox_w", pa.float64()),
            ("bbox_h", pa.float64()),
            ("konfidenz", pa.float64()),
            ("lab_a", pa.float64()),
            ("lab_b", pa.float64()),
        ]
    )
    tracking = config.tracking
    capture = cv2.VideoCapture(str(video))
    if not capture.isOpened():
        raise VideoUnlesbar(
            f"Das Video {video.name} lässt sich nicht öffnen. Der Voll-Lauf "
            "braucht dieselbe Datei, die den Eignungs-Check bestanden hat."
        )
    verworfen = 0
    spieler = 0
    verarbeitete: list[int] = []
    # Vorlauf-Thread: Dekodieren, Rasen-Maske, Lab und die CPU-Vorbereitung
    # des Detektors laufen, waehrend die GPU am vorigen Frame rechnet.
    # Gemessen 1.36x, ohne jeden Einfluss auf das Ergebnis (2026-07-25):
    # von 260 ms je Frame sind 94 ms reine CPU-Arbeit, die bisher
    # zwangslaeufig anfiel, waehrend die Karte wartete. Die Schlange bleibt
    # kurz — ein Posten traegt Maske und Lab eines 4K-Frames, das sind rund
    # 46 MB.
    schlange: queue.Queue = queue.Queue(maxsize=2)
    stopp = threading.Event()
    vorlauf_fehler: list[BaseException] = []
    vorbereiten = getattr(detektor, "vorbereiten", None)
    gesamt = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
    erwartet = max(1, -(-gesamt // tracking.frame_schritt)) if gesamt > 0 else 0
    gelesen = 0

    def vorlauf() -> None:
        nonlocal gelesen
        index = 0
        try:
            while not stopp.is_set():
                ok, frame = capture.read()
                if not ok or frame is None:
                    break
                gelesen = index + 1
                if index % tracking.frame_schritt == 0:
                    posten = (
                        index,
                        rasen_maske(frame, cv2),
                        cv2.cvtColor(frame, cv2.COLOR_BGR2LAB),
                        vorbereiten([frame]) if vorbereiten else frame,
                    )
                    # Der Roh-Frame wird ab hier nicht mehr gebraucht und
                    # gehoert nicht in die Schlange: 12,6 MB je Stueck.
                    while not stopp.is_set():
                        try:
                            schlange.put(posten, timeout=0.5)
                            break
                        except queue.Full:
                            continue
                index += 1
        except BaseException as exc:  # noqa: BLE001 - im Konsumenten geworfen
            vorlauf_fehler.append(exc)
        finally:
            schlange.put(None)

    faden = threading.Thread(target=vorlauf, name="cv-vorlauf", daemon=True)
    try:
        with pq.ParquetWriter(ziel, schema) as schreiber:
            faden.start()
            batch: list[tuple[int, object, object, object]] = []

            def batch_abarbeiten() -> None:
                nonlocal verworfen, spieler
                zeilen: list[dict] = []
                if vorbereiten:
                    alle_boxen = [
                        detektor.detektiere_vorbereitet(v)[0] for *_, v in batch
                    ]
                else:
                    alle_boxen = detektor.detektiere([f for *_, f in batch])
                for (nummer, maske, lab, _), boxen in zip(batch, alle_boxen):
                    for x1, y1, x2, y2, score, klasse in boxen:
                        # Der Rasen-Filter gilt NUR noch fuer Spieler (E-7,
                        # Story 8.3). Der Fusspunkt eines fliegenden Balls liegt
                        # in der Luft und nie auf Rasen; der bisherige Filter
                        # verwarf damit genau die Ballphasen, die Paesse und
                        # Schuesse tragen (echter Lauf ueber 375 Frames: null
                        # Ball-Tracks). Ball-Detektionen laufen ungefiltert durch
                        # und werden erst nach der Projektion in Meter ueber das
                        # Pitch-Polygon verworfen.
                        if klasse == KLASSE_SPIELER:
                            if not _auf_rasen(
                                maske, (x1 + x2) / 2.0, y2, tracking.rasen_pruef_radius_px, np
                            ):
                                verworfen += 1
                                continue
                            spieler += 1
                        lab_a, lab_b = (
                            _torso_farbe(lab, maske, (x1, y1, x2, y2), np)
                            if klasse == KLASSE_SPIELER
                            else (None, None)
                        )
                        zeilen.append(
                            {
                                "frame": nummer,
                                "zeit_s": (nummer / fps) if fps > 0 else None,
                                "klasse": klasse,
                                "team": None,
                                "bbox_x": float(x1),
                                "bbox_y": float(y1),
                                "bbox_w": float(x2 - x1),
                                "bbox_h": float(y2 - y1),
                                "konfidenz": float(score),
                                "lab_a": lab_a,
                                "lab_b": lab_b,
                            }
                        )
                verarbeitete.extend(nummer for nummer, *_ in batch)
                if zeilen:
                    schreiber.write_table(pa.Table.from_pylist(zeilen, schema=schema))

            while True:
                posten = schlange.get()
                if posten is None:
                    break
                batch.append(posten)
                if len(batch) >= tracking.batch_frames:
                    batch_abarbeiten()
                    batch = []
                    if erwartet:
                        runner.set_fortschritt(len(verarbeitete) / erwartet)
                    runner.check_cancel("objekterkennung")
            if batch:
                batch_abarbeiten()
            if vorlauf_fehler:
                raise vorlauf_fehler[0]
    finally:
        # Auch bei Abbruch und Fehler: den Vorlauf anhalten, die Schlange
        # leeren damit er nicht auf put() haengt, dann erst das Video
        # schliessen — er liest bis zuletzt daraus.
        stopp.set()
        while not schlange.empty():
            try:
                schlange.get_nowait()
            except queue.Empty:
                break
        if faden.is_alive():
            faden.join(timeout=10.0)
        capture.release()

    if gelesen == 0:
        raise VideoUnlesbar(
            f"Aus dem Video {video.name} ließ sich kein einziges Bild lesen. "
            "Der Voll-Lauf braucht eine unbeschädigte Datei."
        )
    if spieler == 0:
        raise KeineDetektionen(
            f"Die Objekterkennung fand in {len(verarbeitete)} verarbeiteten Frames "
            "keine einzige Spieler-Detektion auf dem Rasen "
            f"({verworfen} Detektion(en) lagen außerhalb der Rasenfläche). "
            "Ohne Spieler gibt es nichts zu tracken."
        )
    runner.set_fortschritt(1.0)
    return {
        "frames_gesamt": gesamt if gesamt > 0 else None,
        "frames_verarbeitet": len(verarbeitete),
        "fps": fps if fps > 0 else None,
        "detektionen_verworfen_ausserhalb_rasen": verworfen,
    }, verarbeitete


def _teams(detektionen, config: VisionConfig, np, pl) -> tuple[object, int]:
    """k-Means k=2 ueber die Torso-Farben; fuellt die ``team``-Spalte (E-6).

    Rechnet auf dem DataFrame aus ``detektionen.parquet``, kein
    Frame-Zugriff (E-4). Liefert den DataFrame mit gefuellter
    ``team``-Spalte und die Zahl der zugeordneten Detektionen.

    Die Zentren werden EINMAL auf einer Stichprobe gefittet und dann
    eingefroren: ohne das waeren die Team-Nummern ueber Frames hinweg nicht
    stabil, k-Means nummeriert seine Cluster willkuerlich. Die Zentren
    werden zusaetzlich sortiert, damit 'a' ueber Laeufe hinweg dasselbe
    Cluster bezeichnet.

    Liegt eine Detektion weiter als ``team_max_abstand_lab`` vom naechsten
    Zentrum, ist ihr Team null statt des naechstbesten Clusters (AR-11).
    """
    from scipy.cluster.vq import ClusterError, kmeans2

    ohne = detektionen.with_columns(pl.lit(None, dtype=pl.Utf8).alias("team"))
    messbar = (
        detektionen["lab_a"].is_not_null() & detektionen["lab_b"].is_not_null()
    ).to_numpy()
    if int(messbar.sum()) < 2:
        return ohne, 0
    farben = (
        detektionen.filter(pl.Series(messbar)).select("lab_a", "lab_b").to_numpy()
    )
    schritt = max(1, len(farben) // config.tracking.team_stichprobe_detektionen)
    try:
        zentren, _ = kmeans2(
            farben[::schritt], 2, minit="++", missing="raise", rng=config.tracking.seed
        )
    except ClusterError:
        # Alle Torso-Farben fallen in einen Punkt (z. B. nur ein Team im
        # Bild). Dann gibt es keine zwei Cluster, und jede Zuordnung waere
        # geraten: alle Detektionen bleiben ohne Team (AR-11).
        log.warning(
            "Team-Zuordnung: die Torso-Farben bilden kein zweites Cluster. "
            "Alle Detektionen bleiben ohne Team."
        )
        return ohne, 0
    # Lexikografisch sortieren: der Cluster mit dem kleineren (a, b) ist
    # immer 'a'. Sonst haengt die Team-Benennung an der k-Means-Initialisierung.
    zentren = zentren[np.lexsort((zentren[:, 1], zentren[:, 0]))]
    abstaende = np.linalg.norm(farben[:, None, :] - zentren[None, :, :], axis=2)
    nachbar = np.argmin(abstaende, axis=1)
    naehe = abstaende[np.arange(len(farben)), nachbar]
    nah = naehe <= config.tracking.team_max_abstand_lab
    teams = np.full(detektionen.height, None, dtype=object)
    teams[np.flatnonzero(messbar)[nah]] = np.where(nachbar[nah] == 0, "a", "b")
    return (
        detektionen.with_columns(pl.Series("team", teams.tolist(), dtype=pl.Utf8)),
        int(nah.sum()),
    )


def _tracke(
    detektionen,
    track_ids: list,
    klasse: str,
    tracker,
    frame_indizes: list[int],
    np,
    sv,
    id_versatz: int,
) -> int:
    """Tracker ueber die gespeicherten Detektionen einer Klasse (kein Frame-Zugriff).

    Fuellt ``track_ids`` an den Zeilen-Positionen der Klasse und liefert
    die naechste freie ID zurueck. Der Versatz haelt die IDs ueber beide
    Klassen hinweg eindeutig: jede Tracker-Instanz zaehlt fuer sich ab 0,
    ohne Versatz truege ein Ball dieselbe ID wie ein Spieler.

    Der Tracker bekommt JEDEN verarbeiteten Frame ein Update, fuer Frames
    ohne Detektionen der Klasse ein leeres: er ist mit ``frame_rate``
    instanziert, nur so altert sein lost-Buffer mit der echten Zeitbasis
    statt mit der Zahl der Detektions-Frames.
    """
    frames = detektionen["frame"].to_numpy()
    x1 = detektionen["bbox_x"].to_numpy()
    y1 = detektionen["bbox_y"].to_numpy()
    x2 = x1 + detektionen["bbox_w"].to_numpy()
    y2 = y1 + detektionen["bbox_h"].to_numpy()
    konfidenz = detektionen["konfidenz"].to_numpy()
    nach_frame: dict[int, list[int]] = {}
    for index in np.flatnonzero((detektionen["klasse"] == klasse).to_numpy()):
        nach_frame.setdefault(int(frames[index]), []).append(int(index))
    naechste = id_versatz
    for nummer in frame_indizes:
        gruppe = nach_frame.get(nummer, [])
        if gruppe:
            eingabe = sv.Detections(
                xyxy=np.stack((x1[gruppe], y1[gruppe], x2[gruppe], y2[gruppe]), axis=1),
                confidence=konfidenz[gruppe],
            )
        else:
            eingabe = sv.Detections.empty()
        ergebnis = tracker.update(eingabe)
        if not gruppe or ergebnis.tracker_id is None:
            continue
        # Die Tracker duerfen die Reihenfolge aendern; die Rueck-Zuordnung
        # laeuft ueber die Box-Ecke, global greedy und eins-zu-eins: alle
        # Paar-Distanzen aufsteigend, jede Tracker-Ausgabe und jede
        # Detektion hoechstens einmal. Ohne die Garantie ueberschriebe
        # eine spaetere Ausgabe einen frueheren Treffer still.
        kennungen = ergebnis.tracker_id.tolist()
        paare: list[tuple[float, int, int]] = []
        for a, (box, kennung) in enumerate(zip(ergebnis.xyxy.tolist(), kennungen)):
            if int(kennung) < 0:
                continue
            for g, zeile in enumerate(gruppe):
                paare.append(
                    (abs(x1[zeile] - box[0]) + abs(y1[zeile] - box[1]), a, g)
                )
        paare.sort()
        vergeben_a: set[int] = set()
        vergeben_g: set[int] = set()
        for _, a, g in paare:
            if a in vergeben_a or g in vergeben_g:
                continue
            vergeben_a.add(a)
            vergeben_g.add(g)
            track_ids[gruppe[g]] = int(kennungen[a]) + id_versatz
            naechste = max(naechste, int(kennungen[a]) + id_versatz + 1)
    return naechste


def _tracker_instanz(name: str, fps: float | None):
    import trackers

    klasse = getattr(trackers, TRACKER_KLASSEN.get(name, ""), None)
    if klasse is None:
        erlaubt = ", ".join(sorted(TRACKER_KLASSEN))
        raise VisionConfigError(
            f"Unbekannter Tracker '{name}' in configs/domain.yaml. "
            f"Unterstützt sind: {erlaubt}."
        )
    return klasse(frame_rate=fps) if fps else klasse()


# --- Artefakte --------------------------------------------------------------


def _sha256(pfad: Path) -> str:
    digest = hashlib.sha256()
    with open(pfad, "rb") as handle:
        while block := handle.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def _schreibe_json(ziel: Path, inhalt: dict) -> None:
    """Atomar wie core.jobs.write_status: Temp-Datei im Zielordner, dann rename."""
    ziel.parent.mkdir(parents=True, exist_ok=True)
    tmp = ziel.with_name(f".{ziel.name}.tmp-{os.getpid()}-{os.urandom(2).hex()}")
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(inhalt, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, ziel)


def _model_card_lizenz(pfad: Path) -> str:
    """SPDX-Kennung aus dem YAML-Frontmatter der Model-Card des Snapshots.

    Aus dem Artefakt gelesen, nicht im Code behauptet: eine hier
    hinterlegte Lizenz-Tabelle koennte still von den Gewichten abweichen,
    die tatsaechlich auf der Platte liegen (AC-1, NFR-7).
    """
    karte = pfad / "README.md"
    if not karte.is_file():
        return ""
    zeilen = karte.read_text(encoding="utf-8", errors="replace").splitlines()
    if not zeilen or zeilen[0].strip() != "---":
        return ""
    for zeile in zeilen[1:]:
        if zeile.strip() == "---":
            break
        if zeile.lower().startswith("license:"):
            return zeile.split(":", 1)[1].strip().strip("\"'")
    return ""


def _spdx(roh: str, allowlist: LizenzAllowlist) -> str:
    """Model-Cards fuehren SPDX klein (``apache-2.0``), die Allowlist kanonisch.

    Gross- und Kleinschreibung ist in SPDX nicht bedeutungstragend. Eine
    unbekannte Kennung geht unveraendert weiter: ``pruefe`` wirft gleich
    darauf mit Klartext, statt sie hier still zu verschlucken.
    """
    for kennung in (*allowlist.erlaubt, *allowlist.verboten):
        if kennung.lower() == roh.strip().lower():
            return kennung
    return roh.strip()


def pruefe_herkunft(eintrag) -> None:
    """Die vier Pflichtfelder des Herkunfts-Eintrags nach AR-15.

    Reine Pruefung, kein Datei-Zugriff: sie steht hier neben
    ``_model_card_lizenz``, weil ``_modell_eintraege`` die einzige Stelle
    ist, an der Modell-Metadaten ins Manifest kommen, und der Vertrag damit
    direkt neben dem Lizenz-Gate liegt. ``nachtraining.py`` importiert sie
    von hier, umgekehrt importiert dieses Modul nichts von dort: der
    Produktivpfad haengt nie an einem Mess- und Werkzeug-Modul.
    """
    if not isinstance(eintrag, dict):
        raise HerkunftUnvollstaendig(
            f"Der Herkunfts-Eintrag ({HERKUNFT_FILENAME}) des Gewichts ist kein "
            "Mapping. Ohne ihn laesst sich nicht belegen, woraus das Gewicht "
            "entstanden ist (AR-15)."
        )
    for feld in HERKUNFT_PFLICHTFELDER:
        if not eintrag.get(feld):
            raise HerkunftUnvollstaendig(
                f"Der Herkunfts-Eintrag ({HERKUNFT_FILENAME}) des Gewichts traegt "
                f"das Pflichtfeld '{feld}' nicht, oder es ist leer. Nach AR-15 "
                "braucht ein selbst nachtrainiertes Gewicht alle vier "
                f"Pflichtfelder ({', '.join(HERKUNFT_PFLICHTFELDER)}), sonst "
                "entsteht gar kein Manifest."
            )
    # Truthiness allein reicht an dieser Vertrauensgrenze nicht: die Datei ist
    # fremde Eingabe, und ein truthy "basismodell": "irgendwas" passiert die
    # Schleife oben und bricht erst beim Leser mit TypeError statt mit Grund.
    for feld, form in (("basismodell", dict), ("trainingsmaterial", list), ("label_verfahren", dict)):
        if not isinstance(eintrag[feld], form):
            raise HerkunftUnvollstaendig(
                f"Der Herkunfts-Eintrag ({HERKUNFT_FILENAME}) des Gewichts traegt "
                f"das Pflichtfeld '{feld}' in der falschen Form "
                f"({type(eintrag[feld]).__name__} statt {form.__name__}). Nach "
                "AR-15 ist der Eintrag damit nicht auswertbar."
            )
    for unterfeld in ("repo_id", "detector_klasse"):
        if not eintrag["basismodell"].get(unterfeld):
            raise HerkunftUnvollstaendig(
                f"Der Herkunfts-Eintrag ({HERKUNFT_FILENAME}) des Gewichts nennt "
                f"unter 'basismodell' kein '{unterfeld}'. Ohne beide laesst sich "
                "das Gewicht weder zuordnen noch laden (AR-15)."
            )
    # Dieselbe Vertrauensgrenze eine Ebene tiefer: der Ueberschneidungs-Guard
    # des Nachtrainings-Gates liest je Eintrag den sha256. Eine Liste aus
    # blossen Dateinamen passiert die Form-Pruefung oben und braeche dort mit
    # AttributeError statt mit Grund.
    for material in eintrag["trainingsmaterial"]:
        if not isinstance(material, dict) or not material.get("sha256"):
            raise HerkunftUnvollstaendig(
                f"Der Herkunfts-Eintrag ({HERKUNFT_FILENAME}) des Gewichts fuehrt "
                "unter 'trainingsmaterial' einen Eintrag ohne 'sha256'. Ohne "
                "Datei-Hash je Material ist weder die Herkunft belegt noch die "
                "Ueberschneidung mit einem Gate-Segment pruefbar (AR-15)."
            )


def _paket_version(name: str) -> str | None:
    """Version eines installierten Pakets; ``trackers`` hat kein __version__."""
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version(name)
    except PackageNotFoundError:
        return None  # null heisst unbekannt, nie "" (AR-11)


def _modell_eintraege(
    data_dir: Path, kandidat: Kandidat, allowlist: LizenzAllowlist
) -> list[dict]:
    """Die ``modelle``-Liste des Manifests, jede Lizenz gegen die Allowlist geprueft.

    Fehlt eine Lizenz oder steht sie auf der Verbotsliste, wirft das hier
    und der Job endet failed: ein Manifest mit unbelegter Lizenz darf gar
    nicht erst entstehen (AC-1, NFR-7).
    """
    detektor_pfad = modell_pfad(data_dir, kandidat.detector)
    trees = detektor_pfad / ".cache" / "huggingface" / "trees"
    revisionen = sorted(p.stem for p in trees.glob("*.json")) if trees.is_dir() else []
    detektor = {
        "rolle": "detector",
        "name": kandidat.detector,
        "version": revisionen[0] if len(revisionen) == 1 else None,
        "lizenz": _spdx(_model_card_lizenz(detektor_pfad), allowlist),
        "trainingsdaten": DETEKTOR_TRAININGSDATEN,
        "quelle": f"https://huggingface.co/{kandidat.detector}",
    }
    # Ein selbst nachtrainiertes Gewicht traegt seine Herkunft daneben
    # (Story 8.8, AR-15). Ohne die Datei bleibt jedes Verhalten exakt wie
    # bisher: das ist der Bestandsschutz der beiden zero-shot-Gewichte.
    herkunft_pfad = detektor_pfad / HERKUNFT_FILENAME
    if herkunft_pfad.is_file():
        try:
            herkunft = json.loads(herkunft_pfad.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise HerkunftUnvollstaendig(
                f"Der Herkunfts-Eintrag {herkunft_pfad} ist kein gueltiges JSON "
                f"({exc}). Ein Gewicht mit unlesbarer Herkunft geht nicht ins "
                "Manifest."
            ) from exc
        pruefe_herkunft(herkunft)
        # Alle drei Felder waeren sonst dieselbe Unwahrheit: COCO als
        # Trainingsdaten, eine nie existierende huggingface.co-URL als Quelle
        # und null als Version. Das lokale Verzeichnis und der Gewichts-Hash
        # sind die einzigen Werte, die ein lokales Artefakt ehrlich traegt.
        # Fallback statt null: 'trainingsdaten' ist kein AR-15-Pflichtfeld und
        # darf deshalb fehlen, aber AR-15 verlangt zugleich, dass ein
        # Modell-Artefakt seine Trainingsdaten nennt. Ein null hier waere ein
        # Rueckschritt gegen den Bestand, der immer einen Text trug.
        detektor["trainingsdaten"] = (
            herkunft.get("trainingsdaten")
            or f"unbekannt (Herkunfts-Eintrag ohne 'trainingsdaten', siehe {HERKUNFT_FILENAME})"
        )
        detektor["quelle"] = str(detektor_pfad.relative_to(data_dir))
        detektor["version"] = (herkunft.get("gewichte_sha256") or "")[:12] or None
        detektor["herkunft"] = herkunft
    eintraege = [
        detektor,
        {
            "rolle": "tracker",
            "name": kandidat.tracker,
            "version": f"trackers {_paket_version('trackers')}",
            "lizenz": TRACKER_LIZENZ,
            "trainingsdaten": TRACKER_TRAININGSDATEN,
            "quelle": TRACKER_QUELLE,
        },
    ]
    for eintrag in eintraege:
        allowlist.pruefe(eintrag["lizenz"])
    return eintraege


def _artefakt(verzeichnis: Path, relativ: str, zeilen: int | None = None) -> dict:
    eintrag = {"pfad": relativ, "sha256": _sha256(verzeichnis / relativ)}
    if zeilen is not None:
        eintrag["zeilen"] = zeilen
    return eintrag


def _leere_artefakte(verzeichnis: Path) -> None:
    """Teil-Artefakte nach Abbruch oder Fehlschlag verwerfen (E-10).

    Raeumt ``tracks/``, ``calibration/``, ``metrics/`` und ``quality/``: ein
    halber Ergebnis-Satz, der aussieht wie ein ganzer, ist die schlimmere
    Variante. Video, ``input/`` und ``preflight/`` bleiben unangetastet.
    """
    for name in (TRACKS_DIRNAME, CALIBRATION_DIRNAME, METRICS_DIRNAME, QUALITY_DIRNAME):
        ordner = verzeichnis / name
        if not ordner.is_dir():
            continue
        for pfad in ordner.iterdir():
            if pfad.is_file():
                try:
                    pfad.unlink()
                except OSError as exc:  # ein Rest ist harmlos, der Neu-Lauf raeumt
                    log.warning("Teil-Artefakt %s nicht loeschbar: %s", pfad, exc)


def _drift_schema(pl) -> dict:
    """Spalten von calibration/kamerabewegung.parquet (DRIFT_SPALTEN).

    ``frame`` ist ganzzahlig, ``stabil`` boolesch (mit ``null`` fuer
    Keyframes ohne fitbare Transformation), die sechs Affin-Werte plus
    ``dx``/``dy`` sind Fliesskomma.
    """
    schema = {name: pl.Float64 for name in DRIFT_SPALTEN}
    schema["frame"] = pl.Int64
    schema["stabil"] = pl.Boolean
    return schema


# Rand um das Feld: ein Ball knapp im Aus ist noch Spielgeschehen, kein
# Tribuenen-Fehlfund. Reine Feldgeometrie, keine Justierschraube.
_PITCH_RAND_M = 2.0


def _filtere_ball_ausserhalb_pitch(tracks, kalibrierung: dict, drift_tabelle, np, pl):
    """Ball-Zeilen mit projiziertem Fusspunkt ausserhalb des Pitch-Polygons raus.

    Story 8.3, Task 2, Wurzelfix: der Ball laeuft ungefiltert durch die
    Detektion (sein Fusspunkt liegt beim Flug in der Luft, nie auf Rasen).
    Erst nach der Projektion in Meter faellt eine Ball-Detektion weit
    ausserhalb des Feldes (``[-2, 107] x [-2, 70]`` m) als Fehldetektion raus.
    Spieler bleiben unberuehrt. Liefert die gefilterten Tracks und die Zahl
    der verworfenen Ball-Zeilen.
    """
    from .kalibrierung import _projiziere
    from .kamerabewegung import kompensiere

    ist_ball = (tracks["klasse"] == KLASSE_BALL).to_numpy()
    if not ist_ball.any():
        return tracks, 0
    fuss = np.column_stack(
        (
            (tracks["bbox_x"] + tracks["bbox_w"] / 2.0).to_numpy(),
            (tracks["bbox_y"] + tracks["bbox_h"]).to_numpy(),
        )
    )
    # UNGEKLEMMT: die Klemmung von ``projiziere`` zoege jeden Fehlfit auf den
    # Feldrand und machte den Ausserhalb-Test wirkungslos.
    meter = _projiziere(
        kompensiere(fuss, tracks["frame"].to_numpy(), drift_tabelle, np),
        kalibrierung,
        np,
        klemmen=False,
    )
    innerhalb = (
        (meter[:, 0] >= -_PITCH_RAND_M)
        & (meter[:, 0] <= PITCH_LAENGE_M + _PITCH_RAND_M)
        & (meter[:, 1] >= -_PITCH_RAND_M)
        & (meter[:, 1] <= PITCH_BREITE_M + _PITCH_RAND_M)
    )
    verworfen = int((ist_ball & ~innerhalb).sum())
    if verworfen == 0:
        return tracks, 0
    behalten = ~ist_ball | innerhalb
    return tracks.filter(pl.Series(behalten)), verworfen


# --- Job --------------------------------------------------------------------


def run_tracking(
    data_dir: Path,
    jobs_config: JobsConfig,
    vision_config: VisionConfig,
    *,
    job_id: str,
    analyse_id: str,
    kandidat: str,
) -> int:
    """Fuehrt den Tracking-Voll-Lauf aus (CLI-Prozess = Job-Prozess, AD-6).

    Exit-Codes: 0 succeeded, 1 failed/cancelled, 2 Aufruf-Fehler.
    """
    # CUBLAS_WORKSPACE_CONFIG muss VOR dem torch-Import stehen, spaeter
    # wirkt es nicht mehr zuverlaessig (E-9, NFR-4).
    os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")

    try:
        job_dir(data_dir, job_id)  # validiert das ID-Muster (Pfad-Guard)
        verzeichnis = analyse_dir(data_dir, analyse_id)
        gewaehlt = vision_config.auswahl_gate.kandidat(kandidat)
    except (JobStatusError, VisionConfigError) as exc:
        print(str(exc), file=sys.stderr)
        return 2

    # Der Heartbeat startet VOR den schweren Importen, nicht danach. torch und
    # cv2 kosten vom Repo unter /mnt/c (9p) bis zu 100 Sekunden. Solange keine
    # status.json existiert, sieht die API nur ihren eigenen Platzhalter mit
    # eingefrorenem Heartbeat, ueberlagert ihn nach jobs.orphan_after_seconds
    # (30 s) als verwaist und schreibt die Analyse-Zeile terminal auf
    # tracking_fehlgeschlagen, waehrend der Job in Ruhe weiterrechnet. Terminal
    # heisst: der Zustands-Abgleich fasst die Zeile nie wieder an.
    runner = JobRunner(
        data_dir,
        job_id,
        job_type=JOB_TYPE,
        source_names=[],
        heartbeat_seconds=jobs_config.heartbeat_seconds,
        pid=os.getpid(),
    )
    if not _stderr_targets(runner.job_dir / LOG_FILENAME):
        runner.attach_log_file()
    runner.start()
    log.info("Tracking-Job %s gestartet (PID %d, Analyse %s).", job_id, os.getpid(), analyse_id)

    try:
        import random

        import cv2
        import numpy as np
        import polars as pl
        import supervision as sv
        import torch
    except ImportError as exc:
        # Eigener Fang: die Kaskade unten nennt cv2.error und waere hier selbst
        # ein NameError. Ein queued ohne Terminal darf nie stehen bleiben.
        runner.finish_failed(
            f"Die Bibliotheken für den Tracking-Lauf fehlen: {exc}. "
            "Einmalig `uv sync` ausführen."
        )
        return 1

    dauer: dict[str, float] = {}

    try:
        # Das Seeding gehoert in den Try, nicht davor: eine abgebrochene
        # Installation hinterlaesst site-packages/torch/ ohne __init__.py,
        # Python macht daraus ein leeres Namespace-Paket. Der Import oben
        # gelingt dann, erst der Attributzugriff wirft — als AttributeError,
        # den der ImportError-Fang nicht sieht. Ausserhalb des Try starb der
        # Prozess hier ohne Endzustand und die API konnte nur melden, dass die
        # PID verschwunden ist ("verwaist"), statt den Grund zu nennen (AD-6).
        seed = vision_config.tracking.seed
        random.seed(seed)
        np.random.seed(seed)
        torch.manual_seed(seed)
        torch.use_deterministic_algorithms(True)
        torch.backends.cudnn.benchmark = False
        torch.backends.cudnn.deterministic = True
        # TF32 auf Ampere und neuer: gemessen 1.30x bei bitgleichen Boxen
        # (2026-07-25). Anders als cudnn.benchmark waehlt TF32 keinen
        # Algorithmus zur Laufzeit aus, es rechnet nur die Matrixkerne mit
        # kuerzerer Mantisse — der Determinismus-Vertrag (E-9) bleibt.
        torch.backends.cuda.matmul.allow_tf32 = True
        torch.backends.cudnn.allow_tf32 = True
        # Die RANSAC-Schritte der Kalibrierung (findHomography) und der
        # Kamerakompensation (estimateAffinePartial2D) ziehen aus dem OpenCV-RNG.
        # Ohne festen Seed waeren positionen.parquet und die Kennzahlen zwischen
        # zwei Laeufen minimal verschieden (E-9, NFR-4).
        cv2.setRNGSeed(seed)

        with pipeline_lock(data_dir, owner=f"job:{job_id}", domain=LOCK_DOMAIN_VISION):
            takt = time.monotonic()
            aktuelle = PHASEN[0]

            def phase(name: str, fortschritt: float | None = None) -> None:
                nonlocal takt, aktuelle
                jetzt = time.monotonic()
                dauer[aktuelle] = round(jetzt - takt, 2)  # vorherige abrechnen
                takt, aktuelle = jetzt, name
                runner.set_phase(name)
                runner.set_fortschritt(fortschritt)

            runner.set_running(aktuelle)
            allowlist = load_lizenz_allowlist()
            detektor = _lade_detektor(
                data_dir,
                gewaehlt,
                vision_config.tracking.detektion_min_konfidenz,
                torch,
                kachelung=vision_config.tracking.kachelung,
                np=np,
                praezision=vision_config.tracking.praezision,
            )

            video = _finde_video(verzeichnis)
            if video is None:
                raise VideoUnlesbar(
                    "Zu dieser Analyse liegt keine Videodatei mehr vor. Bitte die "
                    "Analyse löschen und das Video erneut hochladen."
                )
            phase("input-hash", 0.0)
            eingabe_hash = _input_hash(video, runner)

            phase("objekterkennung", 0.0)
            runner.check_cancel("objekterkennung")
            ordner = verzeichnis / TRACKS_DIRNAME
            ordner.mkdir(parents=True, exist_ok=True)
            bilanz, frame_indizes = _erkenne(
                video,
                detektor,
                vision_config,
                runner,
                ordner / DETEKTIONEN_FILENAME,
                cv2,
                np,
            )

            phase("team-zuordnung")
            runner.check_cancel("team-zuordnung")
            # Ab hier rechnen die Phasen auf dem Parquet, nicht auf Frames
            # (E-4). Die Team-Phase fuellt die team-Spalte und schreibt die
            # Datei mit unveraendertem Schema neu.
            detektionen, mit_team = _teams(
                pl.read_parquet(ordner / DETEKTIONEN_FILENAME), vision_config, np, pl
            )
            detektionen.write_parquet(ordner / DETEKTIONEN_FILENAME)

            phase("spieler-tracking")
            runner.check_cancel("spieler-tracking")
            track_ids: list[int | None] = [None] * detektionen.height
            naechste_id = _tracke(
                detektionen,
                track_ids,
                KLASSE_SPIELER,
                _tracker_instanz(gewaehlt.tracker, bilanz["fps"]),
                frame_indizes,
                np,
                sv,
                0,
            )

            phase("ball-tracking")
            runner.check_cancel("ball-tracking")
            _tracke(
                detektionen,
                track_ids,
                KLASSE_BALL,
                _tracker_instanz(gewaehlt.tracker, bilanz["fps"]),
                frame_indizes,
                np,
                sv,
                naechste_id,
            )

            # Nur getrackte Zeilen, und ausschliesslich die erlaubten Spalten
            # in fester Reihenfolge (AC-6). Ab hier brauchen die drei
            # Kennzahlen-Phasen die Tracks; geschrieben werden sie erst in der
            # Manifest-Phase.
            tracks = (
                detektionen.with_columns(
                    pl.Series("track_id", track_ids, dtype=pl.Int64)
                )
                .filter(pl.col("track_id").is_not_null())
                .select(TRACKS_SPALTEN)
                .sort(["frame", "track_id"])
            )

            # --- Feldkalibrierung: Homographie Bild -> Pitch-Frame -----------
            phase("feldkalibrierung", 0.0)
            runner.check_cancel("feldkalibrierung")
            linienpunkte, kalib_bilanz = sammle_linienpunkte(
                video, vision_config, cv2, np, runner=runner
            )
            homographie, korrespondenzen = fitte_homographie(
                linienpunkte, vision_config, cv2, np
            )
            kalibrierung = fitte_segmente(
                korrespondenzen, homographie, vision_config, cv2, np
            )
            reproj_meter = reprojektionsfehler(korrespondenzen, kalibrierung, np)
            referenz_frame = (
                frame_indizes[len(frame_indizes) // 2] if frame_indizes else 0
            )
            calib_dir = verzeichnis / CALIBRATION_DIRNAME
            calib_dir.mkdir(parents=True, exist_ok=True)
            _schreibe_json(
                calib_dir / KALIBRIERUNG_FILENAME,
                {
                    **kalibrierung,
                    "referenz_frame": referenz_frame,
                    "korrespondenzen": len(korrespondenzen),
                    "stichproben_verworfen": kalib_bilanz["frames_verworfen"],
                    "reprojektionsfehler_meter": reproj_meter,
                    "bilanz": kalib_bilanz,
                },
            )

            # --- Kamerakompensation: Drift messen, Positionen in Meter -------
            phase("kamerakompensation", 0.0)
            runner.check_cancel("kamerakompensation")
            drift = schaetze_drift(
                video,
                referenz_frame,
                vision_config,
                cv2,
                np,
                runner=runner,
                phase="kamerakompensation",
            )
            pl.DataFrame(drift, schema=_drift_schema(pl)).write_parquet(
                calib_dir / KAMERABEWEGUNG_FILENAME
            )
            tracks_im_pitch, ball_verworfen = _filtere_ball_ausserhalb_pitch(
                tracks, kalibrierung, drift, np, pl
            )
            positionen = berechne_positionen(
                tracks_im_pitch, kalibrierung, drift, vision_config, np, pl
            )
            positionen.write_parquet(calib_dir / POSITIONEN_FILENAME)

            # --- Kennzahlen: Track- und Team-Metriken, Qualitaet -------------
            phase("kennzahlen", 0.0)
            runner.check_cancel("kennzahlen")
            frames_verarbeitet = bilanz["frames_verarbeitet"]
            track_kz = track_kennzahlen(
                positionen, vision_config, frames_verarbeitet, np, pl
            )
            metrics_dir = verzeichnis / METRICS_DIRNAME
            metrics_dir.mkdir(parents=True, exist_ok=True)
            track_kz.write_parquet(metrics_dir / TRACK_KENNZAHLEN_FILENAME)
            team_kz = team_kennzahlen(positionen, vision_config, frames_verarbeitet, np, pl)
            _schreibe_json(metrics_dir / TEAM_KENNZAHLEN_FILENAME, team_kz)
            spieler_kz = track_kz.filter(pl.col("klasse") == KLASSE_SPIELER)
            abdeckungen = spieler_kz["abdeckung"].drop_nulls()
            track_abdeckung_gesamt = (
                float(abdeckungen.mean()) if abdeckungen.len() else None
            )
            quality_dir = verzeichnis / QUALITY_DIRNAME
            quality_dir.mkdir(parents=True, exist_ok=True)
            _schreibe_json(
                quality_dir / GUETE_FILENAME,
                {
                    "track_abdeckung_gesamt": track_abdeckung_gesamt,
                    "reprojektionsfehler_meter": reproj_meter,
                    "ball_abdeckung_anteil": team_kz["ball_abdeckung_anteil"],
                    "definition": (
                        "track_abdeckung_gesamt ist der Anteil der verarbeiteten "
                        "Frames, in denen ein Spieler-Track existiert, gemittelt "
                        "über alle Spieler-Tracks. Das ist NICHT die "
                        "Ground-Truth-basierte Track-Abdeckung des Auswahl-Gates "
                        "(Story 8.2); zur Laufzeit gibt es keine Ground Truth."
                    ),
                    "heuristik_guete": dataclasses.asdict(vision_config.heuristik_guete),
                },
            )

            phase("manifest")
            tracks.write_parquet(ordner / TRACKS_FILENAME)

            spieler_tracks = tracks.filter(pl.col("klasse") == KLASSE_SPIELER)["track_id"]
            ball_tracks = tracks.filter(pl.col("klasse") == KLASSE_BALL)["track_id"]
            dauer[aktuelle] = round(time.monotonic() - takt, 2)
            lauf = {
                "lauf_utc": utc_now_iso(),
                "kandidat": gewaehlt.name,
                **bilanz,
                "detektionen_gesamt": detektionen.height,
                "spieler_tracks": int(spieler_tracks.n_unique()),
                "ball_tracks": int(ball_tracks.n_unique()),
                # Ball-Detektionen, deren projizierter Fusspunkt ausserhalb des
                # Pitch-Polygons [-2, 107] x [-2, 70] m lag (Story 8.3, Task 2).
                "ball_detektionen_verworfen_ausserhalb_pitch": ball_verworfen,
                "detektionen_ohne_team": detektionen.filter(
                    (pl.col("klasse") == KLASSE_SPIELER) & pl.col("team").is_null()
                ).height,
                "detektionen_mit_team": mit_team,
                # Bekannte, nicht geloeste Fehlerquelle (E-6): Torhueter und
                # Schiedsrichter tragen abweichende Trikots und landen im
                # falschen Cluster oder auf null. Story 8.5 korrigiert manuell.
                "hinweis_team": (
                    "Torhüter und Schiedsrichter tragen abweichende Trikots und "
                    "landen im falschen Cluster oder ohne Team. Die manuelle "
                    "Korrektur kommt mit Story 8.5."
                ),
                "dauer_je_phase_s": dauer,
            }
            _schreibe_json(ordner / LAUF_FILENAME, lauf)

            manifest = {
                "schema_version": 1,
                "analyse_id": analyse_id,
                "lauf_utc": lauf["lauf_utc"],
                "input": {
                    "datei": f"{INPUT_DIRNAME}/{video.name}",
                    "sha256": eingabe_hash,
                    "groesse_bytes": video.stat().st_size,
                    "dauer_s": (
                        bilanz["frames_gesamt"] / bilanz["fps"]
                        if bilanz["frames_gesamt"] and bilanz["fps"]
                        else None
                    ),
                },
                "modelle": _modell_eintraege(data_dir, gewaehlt, allowlist),
                "laufzeit": {
                    "python": sys.version.split()[0],
                    "torch": torch.__version__,
                    "transformers": _paket_version("transformers"),
                    "trackers": _paket_version("trackers"),
                    "opencv": cv2.__version__,
                    "geraet": _resolve_geraet(torch),
                    # Der Determinismus-Vertrag (E-9) gilt innerhalb einer
                    # Plattform und dieser Torch-Version. Bit-Identitaet
                    # zwischen CPU und GPU ist nicht herstellbar.
                    "determinismus": (
                        "feste Seeds, deterministische Kernel; reproduzierbar "
                        "innerhalb dieser Plattform und Paket-Versionen"
                    ),
                },
                "parameter": {
                    "kandidat": gewaehlt.name,
                    "seed": seed,
                    "batch_frames": vision_config.tracking.batch_frames,
                    "frame_schritt": vision_config.tracking.frame_schritt,
                    "detektion_min_konfidenz": vision_config.tracking.detektion_min_konfidenz,
                    "team_stichprobe_detektionen": (
                        vision_config.tracking.team_stichprobe_detektionen
                    ),
                    "team_max_abstand_lab": vision_config.tracking.team_max_abstand_lab,
                    "rasen_pruef_radius_px": vision_config.tracking.rasen_pruef_radius_px,
                    "kachelung": {
                        "spalten": vision_config.tracking.kachelung.spalten,
                        "zeilen": vision_config.tracking.kachelung.zeilen,
                        "ueberlappung_px": vision_config.tracking.kachelung.ueberlappung_px,
                    },
                    "kalibrierung": dataclasses.asdict(vision_config.kalibrierung),
                    "aggregation": dataclasses.asdict(vision_config.aggregation),
                },
                "heuristik_guete": dataclasses.asdict(vision_config.heuristik_guete),
                "qualitaets_schwellen": {
                    "reprojektionsfehler_max_meter": (
                        vision_config.qualitaet.reprojektionsfehler_max_meter
                    ),
                    "track_abdeckung_min": vision_config.qualitaet.track_abdeckung_min,
                    "pass_praezision_min": vision_config.qualitaet.pass_praezision_min,
                    "schuss_praezision_min": vision_config.qualitaet.schuss_praezision_min,
                },
                "artefakte": [
                    _artefakt(
                        verzeichnis,
                        f"{TRACKS_DIRNAME}/{DETEKTIONEN_FILENAME}",
                        detektionen.height,
                    ),
                    _artefakt(
                        verzeichnis, f"{TRACKS_DIRNAME}/{TRACKS_FILENAME}", tracks.height
                    ),
                    _artefakt(verzeichnis, f"{TRACKS_DIRNAME}/{LAUF_FILENAME}"),
                    _artefakt(
                        verzeichnis, f"{CALIBRATION_DIRNAME}/{KALIBRIERUNG_FILENAME}"
                    ),
                    _artefakt(
                        verzeichnis, f"{CALIBRATION_DIRNAME}/{KAMERABEWEGUNG_FILENAME}"
                    ),
                    _artefakt(
                        verzeichnis,
                        f"{CALIBRATION_DIRNAME}/{POSITIONEN_FILENAME}",
                        positionen.height,
                    ),
                    _artefakt(
                        verzeichnis,
                        f"{METRICS_DIRNAME}/{TRACK_KENNZAHLEN_FILENAME}",
                        track_kz.height,
                    ),
                    _artefakt(
                        verzeichnis, f"{METRICS_DIRNAME}/{TEAM_KENNZAHLEN_FILENAME}"
                    ),
                    _artefakt(verzeichnis, f"{QUALITY_DIRNAME}/{GUETE_FILENAME}"),
                ],
            }
            _schreibe_json(verzeichnis / MANIFEST_FILENAME, manifest)
    except PipelineLockError as exc:
        # Kein _leere_artefakte: die Dateien unter tracks/ gehoeren dem Job,
        # der den Lock haelt.
        runner.finish_failed(str(exc))
        print(str(exc), file=sys.stderr)
        return 1
    except JobCancelled as exc:
        _leere_artefakte(verzeichnis)
        message = (
            f"{exc} Die Zwischenstände unter tracks/ wurden verworfen; "
            "das Video und der Eignungs-Befund bleiben erhalten, der "
            "Voll-Lauf ist neu startbar."
        )
        runner.finish_cancelled(message)
        log.info("Tracking-Job %s abgebrochen: %s", job_id, message)
        print(message)
        return 1
    except (
        ModellFehlt,
        HerkunftUnvollstaendig,
        VideoUnlesbar,
        KeineDetektionen,
        KalibrierungFehlt,
    ) as exc:
        # Auch failed raeumt die Teil-Artefakte (E-10): ein Fehlschlag nach
        # geschriebenen Parquets (z. B. Lizenz-Gate in der Manifest-Phase oder
        # eine Kalibrierung, die das Feld nicht findet) laesst sonst
        # vollstaendig aussehende Ergebnis-Dateien liegen.
        _leere_artefakte(verzeichnis)
        runner.finish_failed(str(exc))
        log.error("Tracking-Job %s: %s", job_id, exc)
        print(str(exc), file=sys.stderr)
        return 1
    except (JobStatusError, VisionConfigError, LizenzError, OSError, cv2.error) as exc:
        _leere_artefakte(verzeichnis)
        message = f"Tracking-Lauf fehlgeschlagen: {exc}"
        runner.finish_failed(message)
        log.error("Tracking-Job %s: %s", job_id, message)
        print(message, file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001 - der Job-Endzustand ist der Kern
        # des Kontrakts (AD-6): auch ein unerwarteter Fehler darf nie ein
        # eingefrorenes running/queued in status.json hinterlassen.
        _leere_artefakte(verzeichnis)
        message = f"Tracking-Lauf unerwartet fehlgeschlagen ({type(exc).__name__}): {exc}"
        runner.finish_failed(message)
        log.exception("Tracking-Job %s: %s", job_id, message)
        print(message, file=sys.stderr)
        return 1

    message = (
        f"Tracking-Lauf abgeschlossen: {lauf['spieler_tracks']} Spieler-Track(s) "
        f"und {lauf['ball_tracks']} Ball-Track(s) aus "
        f"{lauf['frames_verarbeitet']} verarbeiteten Frames."
    )
    runner.finish_succeeded(message)
    log.info("Tracking-Job %s: %s", job_id, message)
    print(message)
    return 0
