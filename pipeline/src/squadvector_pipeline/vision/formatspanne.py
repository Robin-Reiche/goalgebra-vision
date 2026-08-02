"""Formatspanne des Detektors (Story 8.14): eine Sonde, kein Feature.

Jede maschinell geschriebene Guetezahl dieses Projekts stammt vom
Referenzmaterial 117092 (3840x1906, Nachtspiel), also von 2 der 20 Dateien und
einem der zehn Venues. Auf 4096x1080 liegen 14 Dateien und sieben Venues, und
dort gibt es kein einziges Mess-Artefakt mit dem ausgelieferten Stand. Was es
dort gibt, ist die Sichtpruefung vom 2026-07-22 (Boxen je Frame und
Track-Laenge je Venue, von Hand gesichtet, mit der damaligen Kachelung 3x2):
diese Sonde haelt ihre Zahlen ausdruecklich dagegen. Sie inventarisiert das
vorhandene Material und misst je Videoformat auf kurzen Klippen vier GT-freie
Groessen mit derselben Detektions- und Tracking-Kette wie der Voll-Lauf.

Ein Mess-Werkzeug wie ``auswahl_gate.py``, ``heuristik_gate.py`` und
``ball_sonde.py``: kein ``JobRunner``, kein Server, kein Schreiben nach
``data/cv/``. Geschrieben wird ausschliesslich nach ``--ausgabe``, und zwar
genau ein Paar ``<stamm>.md`` und ``<stamm>.json``.

**Exit 0 heisst "der Bericht ist geschrieben", nie "die Guete ist
bestanden".** Die Sonde ist kein Gate. Exit 2 gibt es nur bei Aufruf- oder
Materialfehlern, immer mit deutschem Klartext-Grund.

**Keine dieser Zahlen ist ein Recall.** Fuer die gemessenen Klippe liegt keine
Annotation vor. Gezaehlt wird gegen ``vision.qualitaet.erwartete_personen``
und gegen die zeitliche Stabilitaet der Tracks, nie gegen eine Wahrheit. Ob
die gezaehlten Boxen verschiedene richtige Spieler sind, sagt keine der vier
Groessen.

Die vier Stabilitaets-Definitionen sind rechnerisch identisch zu
``studie/implementation-artifacts/overlay_flackern.py`` (Z. 48 bis 97).
Nur so ist der 117092-Klipp gegen den bestehenden Overlay-Befund haltbar, und
nur dann ist die Formatspanne ein Vergleich statt einer zweiten Skala. Die
bekannte Schwaeche der Rechnung bleibt deshalb stehen (Frames ohne jede Box
gehen nicht in den Median ein) und wird stattdessen sichtbar gemacht:
``frames_ohne_spieler`` steht als eigene Zahl daneben.

Die Kachelung bleibt unveraendert, obwohl 4x2 an 3840x1906 verankert ist: die
Sonde misst den ausgelieferten Stand, sie verbessert ihn nicht. Die
Kachel-Seitenverhaeltnisse stehen je Klipp im Artefakt, damit ein Leser den
Verdacht selbst pruefen kann.

Die schweren Bibliotheken (cv2, torch, numpy, polars, supervision) werden erst
im Lauf importiert (AD-6), nie beim Modul-Import.
"""

from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path

from squadvector_core.vision import VisionConfig, VisionConfigError

from .ball_sonde import BallSondeFehler, _masszahl, _schreibe, pruefe_frame_masse

# Der Satz steht im JSON UND in der Markdown-Datei: der Leser sieht die
# Markdown-Datei, und dort darf keine Kennzahl ohne ihre Grenze stehen. Der
# JSON-Schluessel traegt das Wort "recall" bewusst klein, damit ein Grep nach
# recall/praezision/precision im Artefakt genau hier landet und sonst nirgends.
HINWEIS_KEIN_RECALL = (
    "Keine Zahl dieses Berichts ist ein Recall und keine eine Praezision. "
    "Fuer die gemessenen Klippe liegt keine Annotation vor, es gibt also "
    "nichts, wogegen eine einzelne Box zu halten waere. Gezaehlt wird gegen "
    "die erwartete Personenzahl und gegen die zeitliche Stabilitaet der "
    "Tracks. Ob die gezaehlten Boxen verschiedene richtige Spieler sind, sagt "
    "keine der vier Groessen."
)

# Was die Sonde ausdruecklich NICHT belegt. Zwei Klippe verschiedener Venues
# unterscheiden sich in Licht, Kameraabstand, Zoom, Spielerdichte und Szene.
GRENZEN_DER_AUSSAGE = (
    "Ein Unterschied zwischen zwei Formaten ist nie sauber dem Format "
    "zuzurechnen: die Klippe stammen von verschiedenen Venues und "
    "unterscheiden sich in Licht, Kameraabstand, Zoom, Spielerdichte und "
    "Szene. Die Sonde schliesst die Luecke 'auf diesem Material ist nichts "
    "gemessen', sie liefert keine Kausalitaet zwischen Aufloesung und Guete."
)

OHNE_SPIELER = (
    "Der Detektor lieferte im ganzen Klipp keine einzige Spieler-Box auf dem "
    "Rasen. Boxen je Frame ist damit eine gemessene 0; Sichtbarkeitsdauer, "
    "Anteil kurzer Abschnitte und Flackerrate bleiben null, sie sind ohne "
    "einen einzigen Track nicht definiert (AR-11)."
)

# Zweiter, ausdruecklich anderer Fall: Boxen gab es, der Tracker hat aber
# keine davon zu einem bestaetigten Track gemacht. Eine 0 bei den Boxen je
# Frame waere hier falsch, sie stuende neben einer Detektionszahl groesser 0
# und der Bericht widerspraeche sich selbst.
OHNE_BESTAETIGTEN_TRACK = (
    "Der Detektor lieferte Spieler-Boxen auf dem Rasen, der Tracker hat daraus "
    "aber keinen einzigen bestaetigten Track gebildet. Alle vier Groessen "
    "bleiben null: sie sind ueber Track-IDs definiert, und die Detektionszahl "
    "daneben ist die Zahl, die diesen Klipp beschreibt (AR-11)."
)

OHNE_FRAMES = (
    "Aus diesem Klipp liess sich kein einziges Bild lesen. Der Klipp beginnt "
    "am gemeldeten Startframe, und der Dekoder lieferte dort nichts mehr: die "
    "Framezahl des Containers ist entweder zu hoch angegeben oder die Datei "
    "endet frueher. Alle vier Groessen bleiben null, gemessen wurde nichts."
)

# Der einzige veroeffentlichte Vergleichspunkt des Projekts, gegen den ein
# neues Format ueberhaupt eingeordnet werden kann. Bewusst als Literal und
# nicht aus der Config gelesen: dort steht die Tabelle als Kommentar an
# ``vision.overlay.halte_fenster_s``, also als Text und nicht als Wert. Der
# Bericht zeigt auf das Dokument, statt es abzuschreiben.
ANKER_VENUE = "117092"
ANKER_QUELLE = (
    "implementation-artifacts/befund-overlay-tragfaehigkeit-2026-07-29.md"
)
ANKER_FRAMES = 375
ANKER_SEKUNDEN = 15.0
# Das Venue allein reicht nicht: die Anker-Werte sind auf genau diesem Format
# gemessen. Eine gleichnamige Datei in anderer Aufloesung waere ein anderes
# Messziel, und die Tabelle stellte zwei Formate unter einen Namen.
ANKER_FORMAT = "3840x1906"
# Die veroeffentlichte Zahl "unter 0,5 s" haengt an dieser Schwelle. Kommt die
# Schwelle der Sonde aus der Config und weicht ab, ist die Zeile kein
# Vergleich mehr, sondern zwei Schwellen unter einer Beschriftung.
ANKER_KURZ_S = 0.5
# Was den Anker-Lauf von diesem trennt, ausser dem Zeitfenster: eine andere,
# geschnittene und neu kodierte Quelldatei und der volle Job-Pfad. Beides
# gehoert in die Aufzaehlung der Unterschiede, sonst zaehlt sie Ursachen auf
# und laesst die beiden groessten weg.
ANKER_VIDEO = "soccertrack_v2/excerpt_20m00s_18min/117092_excerpt.mp4"
ANKER_WERTE = {
    "boxen_je_frame_median": 15.0,
    "sichtbarkeit_median_s": 0.24,
    "anteil_abschnitte_unter_kurz": 0.662,
    "flackern_je_frame": 0.105,
}

# Der ZWEITE Bezugspunkt, und der einzige, der die uebrigen neun Venues
# ueberhaupt beruehrt: die 10-Venue-Sichtpruefung vom 2026-07-22
# (planning-artifacts/sprint-change-proposal-2026-07-22.md:24-39), je Halbzeit
# ein Fenster von 24 s ab Minute 10. An ihr haengt auch ``start_s``, siehe den
# Kommentar in configs/domain.yaml.
#
# NICHT dieselbe Kette: gesichtet wurde von Hand mit der damaligen Kachelung
# 3x2, gemessen wird hier mit der ausgelieferten 4x2. Die Zahlen stehen
# deshalb nebeneinander und nicht in einer Abweichungs-Spalte. Uebernommen ist
# allein "Boxen/Frame": die zweite Spalte jener Tabelle ist die Track-LAENGE
# (erster bis letzter Frame eines Tracks), nicht die Sichtbarkeit am Stueck.
# Zwei verschiedene Groessen unter einem Namen waeren genau die zweite Skala,
# die diese Sonde vermeidet.
SICHTPRUEFUNG_QUELLE = "planning-artifacts/sprint-change-proposal-2026-07-22.md"
SICHTPRUEFUNG_FENSTER_S = 24
SICHTPRUEFUNG_KACHELUNG = "3x2"
SICHTPRUEFUNG_BOXEN = {
    "128058": 24,
    "118576": 22,
    "118577": 18,
    "117093": 21,
    "132877": 22,
    "118575": 16,
    "128057": 18,
    "118578": 18,
    "117092": 14,
    "132831": 6,
}


def bezugsgroesse_hinweis(erwartete: int) -> str:
    """Die Bezugsgroesse ist keine Obergrenze.

    Wortlaut sinngemaess aus dem Kommentar an
    ``vision.qualitaet.erwartete_personen`` in configs/domain.yaml: der
    Detektor sieht mit Schiedsrichtern und Auswechselbank mehr Personen.

    Die Zahl kommt aus der Config und steht nicht fest im Text: sonst erklaert
    der Fliesstext eine 22, waehrend jede Tabellenzeile daneben von einer
    anderen Zahl spricht.

    Umlaute statt ASCII-Transkription: dieser Satz geht nur ins Markdown, das
    JSON kennt ihn nicht.
    """
    if erwartete % 2 == 0:
        return (
            f"Die {erwartete} sind 2 mal {erwartete // 2} Feldspieler "
            "inklusive Torwart und ohne Schiedsrichtergespann. Sie sind eine "
            "Bezugsgröße und keine Obergrenze: der Detektor sieht "
            "Schiedsrichter, Betreuer und Auswechselbank mit, ein Wert über "
            f"{erwartete} ist deshalb keine Übererfüllung und ein Wert "
            "darunter kein Fehlbetrag."
        )
    return (
        f"Die {erwartete} sind eine Bezugsgröße und keine Obergrenze: der "
        "Detektor sieht Schiedsrichter, Betreuer und Auswechselbank mit, ein "
        f"Wert über {erwartete} ist deshalb keine Übererfüllung und ein Wert "
        "darunter kein Fehlbetrag."
    )


class FormatspanneFehler(Exception):
    """Aufruf- oder Materialfehler der Sonde (deutsche Klartext-Meldung)."""


# --- Reine Auswertungen (ohne Video, direkt testbar) ------------------------


def venue(dateiname: str) -> str:
    """Das Venue einer Datei: der Stamm bis zum ersten Unterstrich.

    Die 20 Panorama-Dateien heissen ``<venue>_panorama_<halbzeit>-<n>.mp4``,
    zwei Halbzeiten desselben Spiels teilen sich den Stamm. Ohne Unterstrich
    ist der ganze Name das Venue: eine fremde Datei wird dann als eigenes
    Venue gefuehrt, statt still mit einer anderen zusammenzufallen.
    """
    name = Path(dateiname).name
    # Ein fuehrender Unterstrich liefert einen leeren Stamm. Mehrere solche
    # Dateien fielen damit zu einem Pseudo-Venue zusammen, und der Deckel je
    # Venue maesse nur die erste davon. Dann gilt derselbe Ausweg wie ohne
    # Unterstrich: der ganze Name ist das Venue.
    stamm = name.split("_", 1)[0] if "_" in name else name
    return stamm or name


def waehle_klippe(inventur: list[dict], klippe_je_format: int) -> list[dict]:
    """Hoechstens ein Klipp je Venue, gedeckelt je Format.

    Gruppiert wird nach ``format`` (``<breite>x<hoehe>``), sortiert nach
    Dateiname, damit die Auswahl ueber Laeufe hinweg dieselbe ist. Nicht
    lesbare Dateien fallen raus: sie stehen in der Inventur mit Grund, aber es
    gibt an ihnen nichts zu messen.

    Zwei Halbzeiten desselben Spiels sind dieselbe Kamera, dasselbe Licht und
    derselbe Platz. Sie zweimal zu messen verdoppelt die Laufzeit und fuegt
    der Aussage nichts hinzu. Der Deckel je Format begrenzt die
    Gesamtlaufzeit, die Venue-Regel sorgt dafuer, dass er in Streuung
    investiert wird statt in Wiederholung.
    """
    je_format: dict[str, list[dict]] = {}
    for eintrag in sorted(
        (e for e in inventur if e.get("status") == "lesbar"),
        key=lambda e: e["datei"],
    ):
        je_format.setdefault(eintrag["format"], []).append(eintrag)
    gewaehlt: list[dict] = []
    for name in sorted(je_format):
        gesehen: set[str] = set()
        for eintrag in je_format[name]:
            if len(gesehen) >= klippe_je_format:
                break
            if eintrag["venue"] in gesehen:
                continue
            gesehen.add(eintrag["venue"])
            gewaehlt.append(eintrag)
    return gewaehlt


def gt_freie_kennzahlen(
    paare: list[tuple[int, int]],
    fps: float,
    erwartete_personen: int,
    halte_frames: int,
    kurz_abschnitt_s: float,
) -> dict:
    """Die vier GT-freien Groessen aus ``(frame, track_id)``-Paaren.

    Rechnerisch identisch zu ``overlay_flackern.py`` Z. 48 bis 97, bis in die
    Rundungen: nur so sind die Zahlen dieser Sonde gegen den veroeffentlichten
    Overlay-Befund haltbar. Eine sauberere Definition, etwa Frames ohne jede
    Box in den Median einzurechnen, machte sie unvergleichbar mit dem einzigen
    Vergleichspunkt, den es gibt.

    ``halte_frames`` ist das Halte-Fenster der Luecken-Ueberbrueckung in
    Frames; 0 ist der rohe Zustand. Ueberbrueckt wird nur INNERHALB eines
    Tracks: eine gehaltene Box behauptet, dass derselbe Spieler noch da ist,
    nicht dass ein neuer erkannt wurde.

    Ohne einen einzigen Track sind alle vier Groessen ``null`` und nie 0
    (AR-11): ein Median ueber null Abschnitte ist keine 0, er ist nicht
    definiert. Wer weiss, dass Frames gelesen wurden, setzt die Boxen je Frame
    danach ausdruecklich auf 0 (siehe ``_kennzahlen_am_klipp``).

    EINZIGE bewusste Abweichung von ``overlay_flackern.py``: gibt es keinen
    einzigen Frameuebergang (alle Sichtbarkeiten liegen in EINEM Frame), ist
    die Flackerrate hier ``null`` statt 0. Das Original rechnet
    ``(neu + weg) / max(sichtbar_gesamt, 1)`` und liefert dann eine 0, die
    sich wie vollkommene Stabilitaet liest, obwohl nie ein Uebergang gemessen
    wurde. Das Original trifft den Fall nicht: es rechnet auf einem
    Voll-Lauf-Artefakt ueber Hunderte Frames. Hier ist er ueber ``--klipp-s``
    und ueber kurzes Material erreichbar, also ein echter Zustand.
    """
    from statistics import median

    if not math.isfinite(fps) or fps <= 0:
        raise FormatspanneFehler(
            "Die Bildrate muss eine endliche Zahl groesser 0 sein, uebergeben "
            f"wurde {fps:g}. Ohne sie liessen sich Frames nicht in Sekunden "
            "umrechnen."
        )
    roh: dict[int, list[int]] = {}
    for frame, track_id in paare:
        roh.setdefault(int(track_id), []).append(int(frame))
    for kennung in roh:
        roh[kennung] = sorted(roh[kennung])

    je_frame: dict[int, set] = {}
    for kennung, frames in roh.items():
        sichtbar = set(frames)
        for a, b in zip(frames, frames[1:]):
            if 1 < b - a <= halte_frames + 1:
                sichtbar.update(range(a + 1, b))
        for f in sichtbar:
            je_frame.setdefault(f, set()).add(kennung)

    folge = sorted(je_frame)
    neu = weg = sichtbar_gesamt = 0
    for a, b in zip(folge, folge[1:]):
        neu += len(je_frame[b] - je_frame[a])
        weg += len(je_frame[a] - je_frame[b])
        sichtbar_gesamt += len(je_frame[a])

    abschnitte: list[int] = []
    for kennung in roh:
        frames = sorted(f for f in je_frame if kennung in je_frame[f])
        if not frames:
            continue
        laenge = 1
        for a, b in zip(frames, frames[1:]):
            if b == a + 1:
                laenge += 1
            else:
                abschnitte.append(laenge)
                laenge = 1
        abschnitte.append(laenge)

    grundwerte = {
        "halte_fenster_frames": halte_frames,
        "halte_fenster_s": round(halte_frames / fps, 2),
        "erwartete_personen": erwartete_personen,
        "kurz_abschnitt_s": kurz_abschnitt_s,
        "tracks": len(roh),
        "abschnitte": len(abschnitte),
    }
    if not abschnitte:
        return {
            **grundwerte,
            "boxen_je_frame_median": None,
            "sichtbarkeit_median_frames": None,
            "sichtbarkeit_median_s": None,
            "anteil_abschnitte_unter_kurz": None,
            "flackern_je_frame": None,
        }
    sicht_median = float(median(abschnitte))
    return {
        **grundwerte,
        "boxen_je_frame_median": float(median([len(v) for v in je_frame.values()])),
        "sichtbarkeit_median_frames": sicht_median,
        "sichtbarkeit_median_s": round(sicht_median / fps, 2),
        "anteil_abschnitte_unter_kurz": round(
            sum(1 for laenge in abschnitte if laenge < kurz_abschnitt_s * fps)
            / len(abschnitte),
            4,
        ),
        "flackern_je_frame": (
            round((neu + weg) / sichtbar_gesamt, 4) if sichtbar_gesamt else None
        ),
    }


def _kennzahlen_am_klipp(
    paare: list[tuple[int, int]],
    *,
    fps: float,
    config: VisionConfig,
    halte_frames: int,
    frames_gelesen: int,
    detektionen: int,
) -> dict:
    """Die vier Groessen eines Klipps, mit der 0 fuer "gemessen und nichts".

    Der einzige Unterschied zur reinen Rechnung: wurden Frames gelesen und
    lieferte der Detektor darin KEINE EINZIGE Spieler-Box, sind die Boxen je
    Frame eine GEMESSENE 0. Sichtbarkeitsdauer und Flackerrate bleiben null,
    sie sind ohne einen einzigen Track nicht definiert.

    ``detektionen`` ist dafuer die entscheidende Zahl und nicht ``paare``:
    lieferte der Detektor Boxen, aus denen der Tracker keinen bestaetigten
    Track gebildet hat, waere eine 0 falsch. Sie stuende neben einer
    Detektionszahl groesser 0, und zwei Zahlen desselben Berichts
    widerspraechen sich.
    """
    werte = gt_freie_kennzahlen(
        paare,
        fps,
        config.qualitaet.erwartete_personen,
        halte_frames,
        config.formatspanne.kurz_abschnitt_s,
    )
    if not paare and frames_gelesen > 0 and detektionen == 0:
        werte["boxen_je_frame_median"] = 0.0
    return werte


def _kachel_form(breite: int, hoehe: int, kachelung) -> dict:
    """Kachelgrenzen und ihre Seitenverhaeltnisse fuer dieses Bildformat.

    Berichtet, nie geaendert: 4x2 ist an 3840x1906 verankert
    (configs/domain.yaml), und genau dieser Stand wird ausgeliefert. Die
    Sonde misst ihn, sie optimiert ihn nicht. Die Zahl hier ist der Beleg,
    an dem ein Leser den Verdacht selbst pruefen kann.
    """
    from .tracking import kachel_grenzen

    grenzen = kachel_grenzen(breite, hoehe, kachelung)
    verhaeltnisse = [
        (x2 - x1) / (y2 - y1) for x1, y1, x2, y2 in grenzen if y2 > y1
    ]
    return {
        "spalten": kachelung.spalten,
        "zeilen": kachelung.zeilen,
        "ueberlappung_px": kachelung.ueberlappung_px,
        "grenzen": [list(grenze) for grenze in grenzen],
        "seitenverhaeltnis_min": min(verhaeltnisse) if verhaeltnisse else None,
        "seitenverhaeltnis_max": max(verhaeltnisse) if verhaeltnisse else None,
    }


def _formate_uebersicht(inventur: list[dict], klippe: list[dict]) -> list[dict]:
    """Je Format: vorhandene Dateien, vorhandene Venues, gemessene Klippe.

    Der Abdeckungsgrad der Aussage muss sichtbar sein und nicht behauptet
    werden: ein Format mit sieben Venues und einem gemessenen Klipp sagt etwas
    anderes als eines mit einem Venue und einem Klipp.

    Nicht lesbare Dateien tauchen hier NICHT auf. Ihr Format ist unbekannt,
    und ein Eimer "unbekannt" waere ein Pseudo-Format: er stuende in der
    Abdeckungstabelle, bekaeme einen leeren Abschnitt im Bericht und liefe in
    die Zahl der Formate ein. Sie stehen mit Grund in der Inventur, und ihre
    Zahl steht als eigene Angabe im Kopf des Berichts.
    """
    formate: dict[str, dict] = {}
    for eintrag in inventur:
        if eintrag["status"] != "lesbar":
            continue
        name = eintrag["format"]
        eimer = formate.setdefault(
            name,
            {
                "format": name,
                "breite": eintrag["breite"],
                "hoehe": eintrag["hoehe"],
                "dateien": 0,
                "venues": set(),
                "klippe_gemessen": 0,
            },
        )
        eimer["dateien"] += 1
        eimer["venues"].add(eintrag["venue"])
    # Nur wirklich gemessene Klippe zaehlen. Ein fehlgeschlagener Klipp steht
    # mit Grund im Bericht, aber er ist keine Abdeckung: genau diese Spalte
    # soll den Abdeckungsgrad sichtbar machen, statt ihn zu behaupten.
    for klipp in klippe:
        if klipp["status"] == "gemessen" and klipp["format"] in formate:
            formate[klipp["format"]]["klippe_gemessen"] += 1
    ausgabe = []
    for name in sorted(formate):
        eimer = dict(formate[name])
        eimer["venues"] = len(eimer["venues"])
        ausgabe.append(eimer)
    return ausgabe


def _parameterstand(config: VisionConfig, kandidat) -> dict:
    """Der volle Parameterstand der beteiligten Config-Abschnitte (AR-22)."""
    import dataclasses

    return {
        "formatspanne": dataclasses.asdict(config.formatspanne),
        # Die Schluessel tragen ihre Config-Namen, damit sich der
        # Parameterstand Schluessel fuer Schluessel gegen configs/domain.yaml
        # halten laesst.
        "tracking": {
            "kachelung": dataclasses.asdict(config.tracking.kachelung),
            "detektion_min_konfidenz": config.tracking.detektion_min_konfidenz,
            "seed": config.tracking.seed,
            "batch_frames": config.tracking.batch_frames,
            "rasen_pruef_radius_px": config.tracking.rasen_pruef_radius_px,
            # Rechen-Genauigkeit der Gewichte, gefahren wie im Voll-Lauf. Ohne
            # CUDA wirkungslos, der Lauf rechnet dann in fp32 auf der CPU.
            "praezision": config.tracking.praezision,
            # Steht hier als Parameterstand und ist fuer diese Sonde
            # WIRKUNGSLOS: sie liest jeden Frame des Klipps, der Schritt aus
            # der Config wird nicht angewendet. Er gehoert trotzdem in den
            # Abgleich gegen configs/domain.yaml, sonst faellt beim naechsten
            # Wechsel auf einen Wert groesser 1 nicht auf, dass diese Zahlen
            # auf jedem Frame gemessen sind und die des Voll-Laufs nicht.
            "frame_schritt": config.tracking.frame_schritt,
        },
        "qualitaet": {"erwartete_personen": config.qualitaet.erwartete_personen},
        "overlay": {"halte_fenster_s": config.overlay.halte_fenster_s},
        "detektor": {
            "kandidat": kandidat.name,
            "detector": kandidat.detector,
            "detector_klasse": kandidat.detector_klasse,
            "tracker": kandidat.tracker,
        },
    }


# --- Bericht ----------------------------------------------------------------


def _dezimal(wert: float, stellen: int = 2, *, vorzeichen: bool = False) -> str:
    """Deutsche Schreibweise: Komma statt Punkt.

    Der Bericht ist ein deutsches Dokument. Ohne diese Stelle steht im
    Anker-Abschnitt "0.24" in der Tabelle und "0,24" zwei Zeilen darunter im
    Fliesstext, und beide beschreiben dieselbe Groesse. Die Rohzahlen bleiben
    unberuehrt: das JSON traegt Zahlen, kein formatiertes Deutsch.
    """
    text = f"{wert:{'+' if vorzeichen else ''}.{stellen}f}"
    return text.replace(".", ",")


def _zahl(wert, stellen: int = 2) -> str:
    return "—" if wert is None else _dezimal(wert, stellen)


def _prozent(wert) -> str:
    return "—" if wert is None else f"{_dezimal(wert * 100, 1)} %"


def _zeile(klipp: dict, schluessel: str) -> str:
    werte = klipp[schluessel]
    return (
        f"| {klipp['venue']} | {'roh' if schluessel == 'roh' else 'überbrückt'} | "
        f"{_zahl(werte['boxen_je_frame_median'], 1)} von "
        f"{werte['erwartete_personen']} | "
        f"{_zahl(werte['sichtbarkeit_median_s'])} s | "
        f"{_prozent(werte['anteil_abschnitte_unter_kurz'])} | "
        f"{_prozent(werte['flackern_je_frame'])} | "
        f"{werte['tracks'] if werte['tracks'] is not None else '—'} |"
    )


def _kurzfassung(bericht: dict) -> list[str]:
    """Was der Lauf gezeigt hat, aus den Daten erzeugt und nicht als Prosa.

    Ohne diesen Abschnitt steht die auffaelligste Zahl des Laufs kommentarlos
    in einer Nebentabelle, und der Bericht sagt nirgends, was er zeigt. Er
    ordnet NICHT ein: er nennt die Extremwerte mit Venue und Format und
    ueberlaesst die Deutung dem Leser, der die Grenzen zwei Abschnitte weiter
    unten liest.
    """
    gemessen = [k for k in bericht["klippe"] if k["status"] == "gemessen"]
    mit_boxen = [
        k for k in gemessen if k["roh"]["boxen_je_frame_median"] is not None
    ]
    mit_verwurf = [k for k in gemessen if k["verworfen_anteil"] is not None]
    fehlgeschlagen = [k for k in bericht["klippe"] if k["status"] != "gemessen"]
    # Die Fehlschlag-Zeile wird VOR dem fruehen Ausstieg gebildet: ein Lauf,
    # in dem jeder Klipp abgebrochen ist, darf nicht nur "nichts messbar"
    # melden und die Abbrueche verschweigen.
    fehlschlag_zeile = (
        [
            f"- {len(fehlgeschlagen)} Klipp(e) wurden nicht zu Ende gemessen: "
            + ", ".join(f"{k['venue']} ({k['format']})" for k in fehlgeschlagen)
            + ". Der Grund steht am jeweiligen Klipp."
        ]
        if fehlgeschlagen
        else []
    )
    if not mit_boxen:
        return [
            "## Kurzfassung",
            "",
            "Kein Klipp lieferte eine messbare Größe.",
            *fehlschlag_zeile,
            "",
        ]
    formate = ", ".join(e["format"] for e in bericht["formate"])
    # "einer je Venue" gilt nur, solange der Deckel je Format kein Venue
    # abschneidet. Sonst nennt die Zeile die tatsaechliche Abdeckung, statt
    # eine zuzusichern, die der Lauf nicht erreicht hat.
    venues_vorhanden = sum(e["venues"] for e in bericht["formate"])
    abdeckung = (
        "einer je Venue"
        if len(gemessen) >= venues_vorhanden
        else f"aus {len(gemessen)} der {venues_vorhanden} vorhandenen Venues"
    )
    zeilen = [
        "## Kurzfassung",
        "",
        f"- Der Lauf schließt die Lücke, dass jedes bisherige Mess-Artefakt "
        f"des Projekts vom Venue {ANKER_VENUE} stammt. Gemessen sind jetzt "
        f"{len(gemessen)} Klippe aus {len(bericht['formate'])} Formaten "
        f"({formate}), {abdeckung}. Die übrigen Venues sind damit nicht zum "
        f"ersten Mal angesehen: die Sichtprüfung vom 2026-07-22 nennt für "
        f"jedes von ihnen Boxen je Frame, von Hand und mit der damaligen "
        f"Kachelung {SICHTPRUEFUNG_KACHELUNG} (siehe den Abschnitt "
        f"\"Zweiter Bezugspunkt\").",
    ]
    if len(mit_boxen) == 1:
        einzig = mit_boxen[0]
        zeilen.append(
            f"- Einziger Klipp mit messbaren Boxen: {einzig['venue']} "
            f"({einzig['format']}) mit "
            f"{_zahl(einzig['roh']['boxen_je_frame_median'], 1)} Boxen je Frame "
            f"und {_prozent(einzig['roh']['flackern_je_frame'])} Flackern. Eine "
            "Spanne ergibt ein einzelner Klipp nicht."
        )
    else:
        # "Staerkster" und "schwaechster" waeren genau die Rangfolge, die der
        # Abschnitt "Was diese Zahlen nicht sind" ausschliesst: 24 von 22 ist
        # keine Uebererfuellung. Benannt wird deshalb die gemessene Groesse.
        # Gleichstand wird genannt und nicht von ``max`` still aufgeloest.
        for beschriftung, auswahl in (
            ("Meiste rohe Boxen je Frame", max),
            ("Wenigste rohe Boxen je Frame", min),
        ):
            wert = auswahl(k["roh"]["boxen_je_frame_median"] for k in mit_boxen)
            treffer = [
                k for k in mit_boxen if k["roh"]["boxen_je_frame_median"] == wert
            ]
            benannt = ", ".join(f"{k['venue']} ({k['format']})" for k in treffer)
            flackern = ", ".join(
                _prozent(k["roh"]["flackern_je_frame"]) for k in treffer
            )
            zeilen.append(
                f"- {beschriftung}: {benannt} mit {_zahl(wert, 1)} Boxen je "
                f"Frame und {flackern} Flackern."
                + (" Gleichstand." if len(treffer) > 1 else "")
            )
    if mit_verwurf:
        viel = max(mit_verwurf, key=lambda k: k["verworfen_anteil"])
        wenig = min(mit_verwurf, key=lambda k: k["verworfen_anteil"])
        spanne = (viel["verworfen_anteil"] - wenig["verworfen_anteil"]) * 100
        # Keine Rangfolge und kein Urteil: die Spanne wird beziffert, die
        # Deutung bleibt beim Leser, der die Grenzen weiter unten liest.
        zeilen.append(
            f"- Der Rasen-Filter verwirft je nach Venue "
            f"{_prozent(wenig['verworfen_anteil'])} ({wenig['venue']}, "
            f"{wenig['format']}) bis {_prozent(viel['verworfen_anteil'])} "
            f"({viel['venue']}, {viel['format']}) aller Personen-Boxen des "
            f"Detektors, also {_dezimal(spanne, 1)} Prozentpunkte "
            "Unterschied. Ob dort Zuschauer oder Spieler fallen, ist nicht "
            "gemessen."
        )
    zeilen += fehlschlag_zeile
    zeilen.append("")
    return zeilen


def _anker(bericht: dict) -> list[str]:
    """Der 117092-Klipp gegen den einzigen veroeffentlichten Vergleichspunkt.

    Ohne diesen Abschnitt steht die Formatspanne neben einem Befund, den
    niemand daneben legt. Behauptet wird NICHT, dass die Werte reproduziert
    sind: gedruckt werden beide Zahlen und die Abweichung, und die Erklaerung
    nennt Zeitfenster und Klipp-Laenge als Ursache.
    """
    klipp = next(
        (
            k
            for k in bericht["klippe"]
            if k["venue"] == ANKER_VENUE
            and k["format"] == ANKER_FORMAT
            and k["status"] == "gemessen"
        ),
        None,
    )
    if klipp is None:
        return []
    kurz_s = bericht["parameter"]["formatspanne"]["kurz_abschnitt_s"]
    beschriftung = [
        ("boxen_je_frame_median", "Boxen je Frame (Median)", 1, False),
        ("sichtbarkeit_median_s", "Sichtbarkeit Median (s)", 2, False),
        # Die Zeile nur, wenn beide Seiten dieselbe Schwelle meinen. Sonst
        # stuenden zwei Schwellen unter der Beschriftung der
        # veroeffentlichten, und die Abweichung waere eine erfundene.
        *(
            [
                (
                    "anteil_abschnitte_unter_kurz",
                    f"Abschnitte unter {_zahl(kurz_s, 1)} s",
                    3,
                    True,
                )
            ]
            if kurz_s == ANKER_KURZ_S
            else []
        ),
        ("flackern_je_frame", "Flackern je Frameübergang", 3, True),
    ]
    zeilen = [
        f"## Anker: {ANKER_VENUE} gegen den veröffentlichten Overlay-Befund",
        "",
        f"Die rohen Werte des {ANKER_VENUE}-Klipps stehen hier neben den Werten "
        f"aus `{ANKER_QUELLE}`, Abschnitt 1. Jene Messung lief über "
        f"{ANKER_FRAMES} Frames desselben Venues, diese über "
        f"{klipp['frames_gelesen']} Frames ab Sekunde {bericht['start_s']:.0f}. "
        "Beide benutzen dieselbe Rechnung (`overlay_flackern.py` Z. 48 bis 97).",
        "",
        "| Größe | veröffentlicht | dieser Lauf | Abweichung (relativ) |",
        "|---|---|---|---|",
    ]
    for schluessel, name, stellen, als_prozent in beschriftung:
        alt = ANKER_WERTE[schluessel]
        neu = klipp["roh"][schluessel]
        if als_prozent:
            alt_text, neu_text = _prozent(alt), _prozent(neu)
        else:
            alt_text, neu_text = _zahl(alt, stellen), _zahl(neu, stellen)
        if neu is None or not alt:
            abweichung = "—"
        else:
            relativ = (neu - alt) / alt * 100
            # ``+0 %`` liest sich wie eine gerichtete Abweichung, die es nicht
            # gibt: gerundet ist der Unterschied hier keiner.
            abweichung = "±0 %" if abs(relativ) < 0.5 else f"{relativ:+.0f} %"
        zeilen.append(f"| {name} | {alt_text} | {neu_text} | {abweichung} |")
    # Der Beispielsatz wird aus dem Klipp gerechnet und nicht geschrieben: ein
    # fest einkodiertes "0,28 gegen 0,24 s" widerspraeche der Tabelle zwei
    # Zeilen darueber, sobald ein Lauf andere Werte misst.
    sicht_neu = klipp["roh"]["sichtbarkeit_median_s"]
    sicht_alt = ANKER_WERTE["sichtbarkeit_median_s"]
    if sicht_neu is None or not sicht_alt:
        beispiel = "Die Sichtbarkeit dieses Klipps ist nicht messbar. "
    else:
        beispiel = (
            f"Der Unterschied bei der Sichtbarkeit beträgt {_zahl(sicht_neu)} "
            f"gegen {_zahl(sicht_alt)} s, rund "
            f"{_dezimal(abs(sicht_neu - sicht_alt) / sicht_alt * 100, 0)} "
            "Prozent, beim Flackern liegt er in derselben Größenordnung. "
        )
    # "Die doppelte Klipp-Laenge" war fest eingetragen und galt nur bei 30 s
    # gegen 15 s. Ein Messlauf mit --klipp-s widerlegte den Satz, ohne dass
    # ihm das anzusehen waere.
    laenge = bericht["klipp_s_wirksam"]
    verhaeltnis = (
        f"die {_zahl(laenge / ANKER_SEKUNDEN, 1)}-fache Klipp-Länge "
        f"({_zahl(laenge, 1)} gegen {_zahl(ANKER_SEKUNDEN, 1)} s)"
        if ANKER_SEKUNDEN
        else f"eine Klipp-Länge von {_zahl(laenge, 1)} s"
    )
    zeilen += [
        "",
        "> Die Werte sind nicht identisch und sollen es nicht sein. Vier "
        "Unterschiede stehen zwischen den beiden Messungen, und keiner davon "
        f"ist die Definition: ein anderes Zeitfenster derselben Halbzeit, "
        f"{verhaeltnis}, eine andere Quelldatei (jener Lauf las den "
        f"geschnittenen und neu kodierten Auszug `{ANKER_VIDEO}`, dieser die "
        "Originaldatei der Inventur) und ein anderer Code-Pfad (jener der "
        "volle Job-Lauf mit Team-Zuordnung und Ball, dieser die verkürzte "
        "Kette ohne beides). " + beispiel + "Welcher Anteil der Abweichung "
        "auf welchen der vier Unterschiede entfällt, ist nicht gemessen. "
        "Gleich ist allein die Rechnung, und nur darauf kommt es hier an: die "
        "Zahlen der übrigen Formate stehen damit auf derselben Skala wie der "
        "veröffentlichte Befund.",
        "",
    ]
    return zeilen


def _sichtpruefung(bericht: dict) -> list[str]:
    """Die gemessenen Klippe gegen die 10-Venue-Sichtpruefung vom 2026-07-22.

    Ohne diesen Abschnitt behauptet der Bericht, auf den uebrigen neun Venues
    sei nichts gemessen, waehrend das Dokument, an dem seine eigene Startzeit
    haengt, fuer jedes von ihnen eine Zahl fuehrt. Der Abschnitt stellt sie
    daneben und benennt in einem Satz, warum das kein Anker ist: andere
    Kachelung, Sichtpruefung statt Artefakt, nur EINE der vier Groessen
    ueberhaupt vergleichbar.
    """
    klippe = [
        k
        for k in bericht["klippe"]
        if k["status"] == "gemessen"
        and k["venue"] in SICHTPRUEFUNG_BOXEN
        and k["roh"]["boxen_je_frame_median"] is not None
    ]
    if not klippe:
        return []
    zeilen = [
        "## Zweiter Bezugspunkt: die 10-Venue-Sichtprüfung vom 2026-07-22",
        "",
        f"`{SICHTPRUEFUNG_QUELLE}` nennt für alle zehn Venues Boxen je Frame, "
        f"gesichtet auf einem Fenster von {SICHTPRUEFUNG_FENSTER_S} s ab "
        "Minute 10, also auf demselben Zeitfenster wie dieser Lauf (daher "
        "stammt `start_s`). **Kein Anker, sondern eine Einordnung:** jene "
        f"Zahlen entstanden von Hand mit der damaligen Kachelung "
        f"{SICHTPRUEFUNG_KACHELUNG}, diese maschinell mit der ausgelieferten "
        f"{bericht['parameter']['tracking']['kachelung']['spalten']}x"
        f"{bericht['parameter']['tracking']['kachelung']['zeilen']}. Die "
        "Spalten stehen deshalb nebeneinander und tragen keine "
        "Abweichungs-Spalte.",
        "",
        f"| Venue | Format | Sichtprüfung ({SICHTPRUEFUNG_KACHELUNG}, von "
        "Hand) | dieser Lauf (roh) |",
        "|---|---|---|---|",
    ]
    for klipp in sorted(klippe, key=lambda k: (k["format"], k["venue"])):
        zeilen.append(
            f"| {klipp['venue']} | {klipp['format']} | "
            f"{SICHTPRUEFUNG_BOXEN[klipp['venue']]} | "
            f"{_zahl(klipp['roh']['boxen_je_frame_median'], 1)} |"
        )
    zeilen += [
        "",
        "> Verglichen wird allein **Boxen je Frame**. Die zweite Spalte jener "
        "Tabelle ist die Track-**Länge** (erster bis letzter Frame eines "
        "Tracks), nicht die Sichtbarkeit am Stück: zwei verschiedene Größen, "
        "die nur ähnlich heißen. Sichtbarkeit, Anteil kurzer Abschnitte und "
        "Flackerrate sind auf diesen Venues vor diesem Lauf nirgends gemessen.",
        "",
    ]
    fehlend = sorted(set(SICHTPRUEFUNG_BOXEN) - {k["venue"] for k in klippe})
    if fehlend:
        zeilen += [
            "> Aus der Sichtprüfung, in diesem Lauf aber ohne messbare Zahl "
            "und deshalb ohne Zeile: " + ", ".join(fehlend) + ".",
            "",
        ]
    return zeilen


def _markdown(bericht: dict) -> str:
    """Der Bericht, den ein Mensch liest. Er steht fuer sich, ohne zweites Dokument."""
    hardware = bericht["hardware"]
    kachelung = bericht["parameter"]["tracking"]["kachelung"]
    erwartete = bericht["parameter"]["qualitaet"]["erwartete_personen"]
    differenz = bericht["wanduhr_s"] - bericht["laufzeit_s"]
    summe_klippe = sum(
        k["laufzeit_s"] for k in bericht["klippe"] if k["laufzeit_s"] is not None
    )
    # Ein fehlgeschlagener Klipp traegt keine Laufzeit, hat aber welche
    # verbraucht: ein Abbruch im achten von zehn Klippen schoebe seine
    # Minuten sonst in die Restzeit, und der Bericht schriebe sie der
    # Inventur zu.
    ohne_zeit = sum(
        1
        for k in bericht["klippe"]
        if k["laufzeit_s"] is None and k["status"] != "gemessen"
    )
    text = [
        "# Formatspanne des Detektors (Story 8.14)",
        "",
        f"Lauf gestartet: {bericht['lauf_utc']}, fertig: "
        f"{bericht.get('fertig_utc') or 'unbekannt'} · "
        "`squadvector-pipeline cv-formatspanne`",
        "",
        "> " + bericht["hinweis_kein_recall"],
        "",
        *_kurzfassung(bericht),
        "## Messbasis",
        "",
        f"- Material: `{bericht['verzeichnis']}`, {bericht['dateien_gesamt']} "
        f"Dateien, davon {bericht['dateien_lesbar']} lesbar und "
        f"{bericht['dateien_nicht_lesbar']} nicht lesbar (die nicht lesbaren "
        "stehen mit Grund in der Inventur und bilden kein Format). Gezählt "
        "sind nur Dateien mit einer der in `vision.upload.formate` erlaubten "
        "Endungen: eine Datei mit anderer Endung taucht in diesem Bericht "
        "nirgends auf, auch nicht als nicht lesbar",
        f"- Startzeit je Klipp: {bericht['start_s']:.0f} s"
        + (
            " (Protokoll der 10-Venue-Sichtprüfung, Fenster ab Minute 10)"
            if bericht["start_s"] == 600.0
            else " (abweichend vom Protokoll der 10-Venue-Sichtprüfung, das "
            "ein Fenster ab Minute 10 gesichtet hat)"
        ),
        f"- Klipp-Länge: {_zahl(bericht['klipp_s_wirksam'], 1)} s wirksam, "
        f"{_zahl(bericht['klipp_s_config'], 1)} s in der Config"
        + (
            (
                " — **Messlauf**, die Klipp-Länge kam per `--klipp-s` von "
                "außen und weicht vom Config-Wert ab."
                if bericht["klipp_s_wirksam"] != bericht["klipp_s_config"]
                # Ein Override, der den Config-Wert trifft, ist trotzdem
                # einer. Behauptet werden darf aber keine Abweichung, wenn
                # zwei identische Zahlen daneben stehen.
                else " — **Messlauf**, die Klipp-Länge kam per `--klipp-s` "
                "von außen und trifft den Config-Wert."
            )
            if bericht["messlauf"]
            else " (kein Override, der Config-Wert ist wirksam)"
        ),
        f"- Detektor: {bericht['detektor']['detector']} (Kandidat "
        f"{bericht['detektor']['kandidat']}), Tracker "
        f"{bericht['detektor']['tracker']}, Rechen-Präzision "
        f"{bericht['parameter']['tracking']['praezision']}, Gerät "
        f"{bericht['detektor']['geraet']}",
        f"- Kachelung: {kachelung['spalten']} mal {kachelung['zeilen']}, "
        "unverändert aus `vision.tracking.kachelung`",
        # Liegt die Kurz-Schwelle nicht unter der Klipp-Laenge, ist per
        # Konstruktion jeder Abschnitt kurz, und die Spalte meldet 100 Prozent
        # ohne dass etwas daran gemessen waere.
        *(
            [
                f"- **Achtung:** die Kurz-Schwelle "
                f"({_zahl(bericht['parameter']['formatspanne']['kurz_abschnitt_s'], 2)} s) "
                f"liegt nicht unter der wirksamen Klipp-Länge "
                f"({_zahl(bericht['klipp_s_wirksam'], 1)} s). Die Spalte "
                "\"unter Kurz-Schwelle\" steht damit per Konstruktion bei "
                "100 Prozent und misst nichts."
            ]
            if bericht["parameter"]["formatspanne"]["kurz_abschnitt_s"]
            >= bericht["klipp_s_wirksam"]
            else []
        ),
        f"- Hardware: {hardware['cpu'] or 'unbekannt'} ({hardware['kerne']} "
        f"Kerne), GPU {hardware['gpu'] or 'keine'}, Gerät {hardware['geraet']}",
        f"- Laufzeit: {_zahl(bericht['laufzeit_s'], 1)} s auf der monotonen Uhr "
        f"des Prozesses, {_zahl(bericht['wanduhr_s'], 1)} s auf der Systemuhr "
        f"zwischen Start und Ende, davon "
        f"{_zahl(bericht['modell_ladezeit_s'], 1)} s Modell "
        "laden (zur Differenz siehe den Laufzeit-Abschnitt)",
        "",
        "<details><summary>Parameterstand der beteiligten Config-Abschnitte</summary>",
        "",
        "```json",
        json.dumps(bericht["parameter"], ensure_ascii=False, indent=2),
        "```",
        "",
        "</details>",
        "",
        "## Abdeckung je Format",
        "",
        "| Format | Dateien | Venues | gemessene Klippe |",
        "|---|---|---|---|",
    ]
    for eintrag in bericht["formate"]:
        text.append(
            f"| {eintrag['format']} | {eintrag['dateien']} | {eintrag['venues']} | "
            f"{eintrag['klippe_gemessen']} |"
        )
    text += [
        "",
        "> Die Spalten stehen nebeneinander, damit der Abdeckungsgrad sichtbar "
        "ist und nicht behauptet werden muss: höchstens ein Klipp je Venue, "
        f"gedeckelt bei {bericht['parameter']['formatspanne']['klippe_je_format']} "
        "Klippen je Format.",
        "",
        "## Gemessene Klippe",
        "",
        # Die drei Vorbehalte gelten fuer jede Tabelle dieses Abschnitts und
        # stehen deshalb einmal davor. Je Format wiederholt waeren sie bei
        # vier Formaten zwoelf gleichlautende Absaetze, und was oft dasteht,
        # liest niemand mehr.
        f"> {bezugsgroesse_hinweis(erwartete)}",
        "",
        "> Der Startframe ist der Wert, den der Container nach dem "
        "Positionieren MELDET, keine Bestätigung: `CAP_PROP_POS_FRAMES` gibt "
        "nach dem Setzen den angeforderten Wert zurück, unabhängig davon, wo "
        "der Dekoder tatsächlich steht. Bei einem Container ohne verlässliche "
        "Indextabelle kann das gelesene Bild daneben liegen.",
        "",
        "> \"Behalten\" sind die Detektionen nach dem Rasen-Filter, \"Boxen je "
        "Frame\" zählt davon nur die mit bestätigter Track-ID und nimmt den "
        "Median über die Frames. Beide Zahlen beschreiben denselben Klipp und "
        "sind trotzdem verschieden: behaltene Detektionen geteilt durch "
        "gelesene Frames liegt regelmäßig über dem Median, weil der Tracker "
        "nicht jede Box bestätigt und ein Median keine Mittelung ist.",
        "",
    ]
    for eintrag in bericht["formate"]:
        klippe = [k for k in bericht["klippe"] if k["format"] == eintrag["format"]]
        kachelform = next(
            (k["kacheln"] for k in klippe if k["kacheln"] is not None), None
        )
        text += [
            f"### {eintrag['format']}",
            "",
            f"Kachel-Seitenverhältnis bei "
            f"{kachelung['spalten']}x{kachelung['zeilen']}: "
            # ``kacheln`` ist ``None``, wenn der Klipp vor der ersten
            # Massenpruefung fehlschlug. Der Zugriff darauf stand ungeprueft
            # neben dem Guard, der ihn setzt.
            + (
                f"{_zahl(kachelform['seitenverhaeltnis_min'], 3)} bis "
                f"{_zahl(kachelform['seitenverhaeltnis_max'], 3)}"
                if kachelform
                else "—"
            )
            + " (berichtet, nicht angepasst)",
            "",
        ]
        if not klippe:
            # Erreichbar nur, wenn die Auswahl fuer ein Format keinen Klipp
            # liefert, obwohl es lesbare Dateien hat. Der Grund bleibt
            # deshalb offen statt eine Ursache zu nennen, die nicht zutrifft.
            text += [
                "Kein Klipp in diesem Format ausgewählt.",
                "",
            ]
            continue
        text += [
            "| Venue | Zustand | Boxen je Frame | Sichtbarkeit Median | "
            "unter Kurz-Schwelle | Flackern | Tracks |",
            "|---|---|---|---|---|---|---|",
        ]
        for klipp in klippe:
            text.append(_zeile(klipp, "roh"))
            text.append(_zeile(klipp, "ueberbrueckt"))
        text += [
            "",
            "| Venue | Datei | Startframe (gemeldet) | Frames gelesen | "
            "Frames ohne Spieler | Detektionen vor Rasen-Filter | "
            "davon verworfen | behalten |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for klipp in klippe:
            text.append(
                f"| {klipp['venue']} | `{klipp['datei']}` | "
                f"{klipp['start_frame_gemeldet'] if klipp['start_frame_gemeldet'] is not None else '—'} | "
                f"{klipp['frames_gelesen']} von "
                f"{klipp['frames_angefordert'] if klipp['frames_angefordert'] is not None else '—'} | "
                f"{klipp['frames_ohne_spieler'] if klipp['frames_ohne_spieler'] is not None else '—'} | "
                f"{klipp['detektionen_vor_rasenfilter'] if klipp['detektionen_vor_rasenfilter'] is not None else '—'} | "
                f"{klipp['verworfen_ausserhalb_rasen'] if klipp['verworfen_ausserhalb_rasen'] is not None else '—'} "
                f"({_prozent(klipp['verworfen_anteil'])}) | "
                f"{klipp['spieler_detektionen'] if klipp['spieler_detektionen'] is not None else '—'} |"
            )
        text.append("")
        for klipp in klippe:
            if klipp["grund"]:
                text += [f"> {klipp['venue']}: {klipp['grund']}", ""]
            if klipp["hinweis"]:
                text += [f"> {klipp['venue']}: {klipp['hinweis']}", ""]
    text += [
        *_anker(bericht),
        *_sichtpruefung(bericht),
        "## Was diese Zahlen nicht sind",
        "",
        "- " + bericht["hinweis_kein_recall"],
        "- " + GRENZEN_DER_AUSSAGE,
        "- Keine Erfüllungsquote. " + bezugsgroesse_hinweis(erwartete),
        "- Keine Aussage über die Kalibrierung. Die vier Größen leben in "
        "Pixeln und Frames, nicht in Metern; der Positionsfehler der "
        "Projektion ist an anderer Stelle gemessen "
        "(`vision.kalibrierung.gemessene_stauchung`).",
        "- Kein Vergleich zwischen Venues bei unterschiedlicher Szene. Ein "
        "Nachtspiel mit dichter Szene und ein Tagesspiel mit weiter Kamera "
        "sind zwei verschiedene Aufgaben, auch bei gleichem Format.",
        "- Kein Auftrag. Ein auffälliger Wert ist ein Befund: die Sonde misst "
        "den ausgelieferten Stand, sie justiert weder Schwellen noch "
        "Kachelung nach.",
        "",
        "## Laufzeit",
        "",
        "| Venue | Format | Frames gelesen | Laufzeit | je Videosekunde |",
        "|---|---|---|---|---|",
    ]
    for klipp in bericht["klippe"]:
        je_sekunde = (
            klipp["laufzeit_s"] / (klipp["frames_gelesen"] / klipp["fps"])
            if klipp["laufzeit_s"] is not None
            and klipp["frames_gelesen"] > 0
            and klipp["fps"]
            else None
        )
        text.append(
            f"| {klipp['venue']} | {klipp['format']} | {klipp['frames_gelesen']} | "
            f"{_zahl(klipp['laufzeit_s'], 1)} s | {_zahl(je_sekunde, 2)} s |"
        )
    # ``laufzeit_s`` wird gestempelt, BEVOR Markdown und JSON entstehen. Der
    # Rest ist deshalb die Inventur und die Vorbereitung, nicht das Schreiben:
    # das steht ausserhalb der gemessenen Zeit.
    rest = bericht["laufzeit_s"] - summe_klippe - bericht["modell_ladezeit_s"]
    # Die Drift-Erklaerung nur, wenn es etwas zu erklaeren gibt. Bei einem
    # Unterschied unter einer Sekunde behauptete sie eine Ursache fuer nichts.
    drift = (
        "Die Differenz zur Systemuhr ist nicht gemessen und hat zwei "
        "plausible Ursachen: unter WSL2 wird die Systemuhr gegen den Host "
        "nachgeführt und die monotone Uhr nicht, und eine Unterbrechung des "
        "Hosts zählt die monotone Uhr ebenfalls nicht mit. Welche der beiden "
        "hier greift, sagt der Lauf nicht. "
        if abs(differenz) >= 1.0
        else ""
    )
    # Ein Fehlschlag traegt keine Laufzeit. Ohne diesen Satz laesst die
    # Restzeit-Rechnung seine Minuten in der Inventur verschwinden.
    unverbucht = (
        f"Nicht enthalten in den {_zahl(summe_klippe, 1)} s sind "
        f"{ohne_zeit} abgebrochene(r) Klipp(e): sie haben Zeit verbraucht, "
        "aber keine gestempelt, und stecken deshalb in der Restzeit. "
        if ohne_zeit
        else ""
    )
    text += [
        f"| **Klippe zusammen** | | | **{_zahl(summe_klippe, 1)} s** | |",
        "",
        f"Dazu {_zahl(bericht['modell_ladezeit_s'], 1)} s Modell laden, "
        f"einmalig für den ganzen Lauf: zusammen "
        f"{_zahl(summe_klippe + bericht['modell_ladezeit_s'], 1)} s.",
        "",
        f"> Der Lauf meldet zwei Gesamtzeiten: "
        f"{_zahl(bericht['laufzeit_s'], 1)} s auf der monotonen Uhr des "
        f"Prozesses und {_zahl(bericht['wanduhr_s'], 1)} s auf der Systemuhr "
        f"zwischen `lauf_utc` und `fertig_utc`, also "
        f"{_dezimal(differenz, 1, vorzeichen=True)} s Unterschied. Auf die "
        f"monotone Zahl führen die Klipp-Zeiten plus das Modell-Laden "
        f"({_zahl(summe_klippe + bericht['modell_ladezeit_s'], 1)} s); die "
        f"restlichen {_zahl(rest, 1)} s sind die Inventur über alle Dateien "
        "und die Vorbereitung des Laufs. " + unverbucht + "Das Schreiben der "
        "beiden Artefakte steckt in keiner der beiden Zahlen: die Laufzeit "
        "wird gestempelt, bevor der Bericht entsteht. " + drift + "Für die Kosten je "
        "Videosekunde gilt die monotone Zahl, für die Frage, wie lange ein "
        "Mensch gewartet hat, die Systemuhr.",
        "",
        "## Inventur",
        "",
        "| Datei | Venue | Format | fps | Frames | Dauer | Status |",
        "|---|---|---|---|---|---|---|",
    ]
    for eintrag in bericht["inventur"]:
        dauer = (
            f"{_zahl(eintrag['dauer_s'] / 60.0, 1)} min"
            if eintrag["dauer_s"] is not None
            else "—"
        )
        text.append(
            f"| `{eintrag['datei']}` | {eintrag['venue']} | {eintrag['format']} | "
            f"{_zahl(eintrag['fps'], 1)} | {eintrag['frames'] or '—'} | {dauer} | "
            f"{eintrag['status']} |"
        )
    text += [
        "",
        "> Auflösung, Bildrate, Framezahl und Dauer sind ANGABEN DES "
        "CONTAINERS (`CAP_PROP_*`), keine eigene Messung: nachgezählt hat sie "
        "niemand. Gegen den dekodierten Frame geprüft wird allein die "
        "Auflösung, und zwar am ersten Bild jedes gemessenen Klipps, weil die "
        "Kachelgrenzen auf ihr stehen.",
        "",
    ]
    for eintrag in bericht["inventur"]:
        if eintrag["grund"]:
            text += [f"> `{eintrag['datei']}`: {eintrag['grund']}", ""]
    text += [
        "> Exit 0 dieses Laufs heißt: der Bericht ist geschrieben. Die Sonde "
        "ist kein Gate, und keine der Zahlen oben ist bestanden oder "
        "durchgefallen.",
        "",
    ]
    return "\n".join(text) + "\n"


# --- Material ---------------------------------------------------------------


def _inventur(verzeichnis: Path, formate: tuple[str, ...], cv2) -> list[dict]:
    """Je Videodatei Breite, Hoehe, fps, Frames, Dauer, Venue und Status.

    Die Endungs-Allowlist kommt aus ``vision.upload.formate`` und nicht aus
    einem zweiten Literal hier: was das Projekt als Video annimmt, steht genau
    einmal (AR-13).

    Eine nicht lesbare Datei ist kein Abbruch. Sie steht mit Grund in der
    Inventur, und die uebrigen Dateien und Formate werden gemessen.
    """
    eintraege: list[dict] = []
    erlaubt = {f".{endung.lower().lstrip('.')}" for endung in formate}
    for pfad in sorted(p for p in verzeichnis.iterdir() if p.is_file()):
        if pfad.suffix.lower() not in erlaubt:
            continue
        eintrag = {
            "datei": pfad.name,
            "pfad": str(pfad),
            "venue": venue(pfad.name),
            "breite": None,
            "hoehe": None,
            "format": "unbekannt",
            "fps": None,
            "frames": None,
            "dauer_s": None,
            "status": "lesbar",
            "grund": None,
        }
        capture = cv2.VideoCapture(str(pfad))
        try:
            if not capture.isOpened():
                eintrag["status"] = "nicht lesbar"
                eintrag["grund"] = (
                    "Die Datei laesst sich nicht als Video oeffnen (Container "
                    "defekt oder Codec nicht verfuegbar)."
                )
                eintraege.append(eintrag)
                continue
            breite = _masszahl(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
            hoehe = _masszahl(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
            fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
            frames = _masszahl(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        finally:
            capture.release()
        # ``isfinite`` gehoert in denselben Guard wie der Groessenvergleich:
        # ein Container, der ``nan`` als Bildrate meldet, kaeme durch
        # ``fps <= 0`` durch und riesse spaeter einen ValueError aus
        # ``int(round(...))``, also einen Traceback statt eines Inventur-
        # Eintrags mit Grund.
        if breite <= 0 or hoehe <= 0 or not math.isfinite(fps) or fps <= 0:
            eintrag["status"] = "nicht lesbar"
            eintrag["grund"] = (
                f"Die Datei nennt keine brauchbaren Masse (gelesen wurden "
                f"{breite}x{hoehe} bei {fps:g} fps). Ohne sie laesst sich "
                "weder ein Format bilden noch ein Klipp abgrenzen."
            )
            eintraege.append(eintrag)
            continue
        eintrag.update(
            {
                "breite": breite,
                "hoehe": hoehe,
                "format": f"{breite}x{hoehe}",
                "fps": fps,
                "frames": frames,
                "dauer_s": (frames / fps) if frames > 0 else None,
            }
        )
        eintraege.append(eintrag)
    return eintraege


def _klipp_messen(
    eintrag: dict,
    *,
    config: VisionConfig,
    detektor,
    tracker_name: str,
    klipp_s: float,
    cv2,
    np,
    pl,
    sv,
) -> dict:
    """Ein Klipp durch dieselbe Kette wie der Voll-Lauf.

    Bauplan ist ``heuristik_gate._tracks_aus_video``: derselbe Detektor,
    derselbe Rasen-Filter, derselbe Tracker mit derselben Bildrate. Zwei
    Unterschiede, beide gewollt:

    - der Rasen-Filter ZAEHLT hier, was er verwirft. Im Gate verwirft er
      still, und genau diese Zahl ist auf fremdem Material eine der
      interessanten (ein Filter, der auf einer weiten Kamera zu viel
      wegschneidet, sieht in den Boxen je Frame aus wie ein schwacher
      Detektor).
    - ``_teams`` laeuft nicht. Die vier Groessen brauchen keine Trikotfarbe,
      und der k-Means-Fit kostete Laufzeit ohne Beitrag.

    Der Ball wird nicht getrackt: keine der vier Groessen ist ueber ihn
    definiert, und eine zweite Tracker-Instanz kostete Laufzeit fuer eine
    Zahl, die im Bericht nicht vorkommt.
    """
    from . import tracking
    from .preflight import rasen_maske

    beginn = time.monotonic()
    video = Path(eintrag["pfad"])
    fps = float(eintrag["fps"])
    gesamt = int(eintrag["frames"] or 0)
    hinweise: list[str] = []
    # Beide Produkte VOR der Rundung gegen die Unendlichkeit pruefen: eine
    # endliche, aber riesige Klipp-Laenge (der Parser laesst 1e308 durch)
    # ergibt mit der Bildrate ``inf``, und ``round(inf)`` wirft einen
    # OverflowError an den except-Klauseln des Laufs vorbei.
    for wert, name in (
        (config.formatspanne.start_s * fps, "start_s"),
        (klipp_s * fps, "klipp_s"),
    ):
        if not math.isfinite(wert):
            raise FormatspanneFehler(
                f"Aus {name} und der Bildrate {fps:g} fps laesst sich keine "
                "Framezahl bilden, das Produkt laeuft ueber."
            )
    start_angefordert = int(round(config.formatspanne.start_s * fps))
    start_frame = start_angefordert
    # Liegt die Startzeit hinter dem Dateiende, beginnt der Klipp am Anfang
    # statt gar nicht: ein Positionieren hinter das letzte Bild liefert kein
    # Frame, und der Klipp fiele still aus. Beide Zahlen stehen nebeneinander
    # im Ergebnis, damit niemand den Klipp fuer das angeforderte Fenster haelt.
    if gesamt > 0 and start_frame >= gesamt:
        start_frame = 0
        hinweise.append(
            f"Die Datei ist kuerzer als die Startzeit: angefordert war Frame "
            f"{start_angefordert}, die Datei meldet {gesamt} Frames. Der Klipp "
            "beginnt deshalb am Dateianfang."
        )
    elif gesamt <= 0:
        # Ohne Framezahl greift der Vergleich oben nicht. Ist die Datei
        # kuerzer als die Startzeit, liefert das Positionieren je nach
        # Container entweder nichts oder den Dateianfang, also den Anpfiff
        # statt laufendem Spiel. Beides waere dem Klipp sonst nicht anzusehen.
        hinweise.append(
            "Die Datei nennt keine Framezahl. Ob der Startframe erreicht "
            "wurde, ist damit unbestaetigt, und eine zu kurze Datei faellt "
            "hier nicht auf."
        )
    angeforderte_frames = max(1, int(round(klipp_s * fps)))

    capture = cv2.VideoCapture(str(video))
    if not capture.isOpened():
        raise FormatspanneFehler(f"Das Video {video} laesst sich nicht oeffnen.")
    zeilen: list[dict] = []
    verarbeitet: list[int] = []
    verworfen = 0
    frames_ohne_spieler = 0
    try:
        if start_frame:
            capture.set(cv2.CAP_PROP_POS_FRAMES, start_frame)
        # GEMELDET, nicht bestaetigt: ``CAP_PROP_POS_FRAMES`` liefert nach dem
        # ``set`` den angeforderten Wert zurueck, unabhaengig davon, wo der
        # Dekoder tatsaechlich steht. Bei einem Container ohne verlaessliche
        # Indextabelle kann das echte Bild daneben liegen. Der Name des Feldes
        # sagt das, und der Bericht schreibt den Vorbehalt an die Zahl.
        start_gemeldet = _masszahl(capture.get(cv2.CAP_PROP_POS_FRAMES))
        batch: list[tuple[int, object]] = []
        masse_geprueft = False

        def abarbeiten() -> None:
            nonlocal verworfen, frames_ohne_spieler
            erkannt = detektor.detektiere([f for _, f in batch])
            for (nummer, frame), boxen in zip(batch, erkannt):
                maske = rasen_maske(frame, cv2)
                im_frame = 0
                for x1, y1, x2, y2, score, klasse in boxen:
                    if klasse != tracking.KLASSE_SPIELER:
                        continue
                    if not tracking._auf_rasen(
                        maske,
                        (x1 + x2) / 2.0,
                        y2,
                        config.tracking.rasen_pruef_radius_px,
                        np,
                    ):
                        verworfen += 1
                        continue
                    im_frame += 1
                    zeilen.append(
                        {
                            "frame": nummer,
                            "klasse": klasse,
                            "bbox_x": float(x1),
                            "bbox_y": float(y1),
                            "bbox_w": float(x2 - x1),
                            "bbox_h": float(y2 - y1),
                            "konfidenz": float(score),
                        }
                    )
                if im_frame == 0:
                    frames_ohne_spieler += 1
            verarbeitet.extend(nummer for nummer, _ in batch)

        gelesen = 0
        while gelesen < angeforderte_frames:
            ok, frame = capture.read()
            if not ok or frame is None:
                break
            if not masse_geprueft:
                # Einmal je Klipp: die Kachelgrenzen und das Format-Label
                # stehen auf den Massen, die der Container meldet, geschnitten
                # wird aber der dekodierte Frame. Weichen sie ab, misst dieser
                # Klipp auf einer anderen Geometrie als der Bericht ausweist,
                # und ausgerechnet das Format ist das Thema dieser Story.
                pruefe_frame_masse(frame, eintrag["breite"], eintrag["hoehe"])
                masse_geprueft = True
            batch.append((start_gemeldet + gelesen, frame))
            gelesen += 1
            if len(batch) >= config.tracking.batch_frames:
                abarbeiten()
                batch = []
        if batch:
            abarbeiten()
    finally:
        capture.release()

    frames_gelesen = len(verarbeitet)
    if frames_gelesen < angeforderte_frames:
        hinweise.append(
            f"Gelesen wurden {frames_gelesen} von {angeforderte_frames} "
            "angeforderten Frames, das Video endete vorher."
        )

    detektionen = pl.DataFrame(
        zeilen,
        schema={
            "frame": pl.Int64,
            "klasse": pl.Utf8,
            "bbox_x": pl.Float64,
            "bbox_y": pl.Float64,
            "bbox_w": pl.Float64,
            "bbox_h": pl.Float64,
            "konfidenz": pl.Float64,
        },
    )
    track_ids: list[int | None] = [None] * detektionen.height
    if detektionen.height:
        tracking._tracke(
            detektionen,
            track_ids,
            tracking.KLASSE_SPIELER,
            tracking._tracker_instanz(tracker_name, fps),
            verarbeitet,
            np,
            sv,
            0,
        )
    paare = [
        (int(zeile["frame"]), int(kennung))
        for zeile, kennung in zip(zeilen, track_ids)
        if kennung is not None
    ]

    halte_frames = int(round(config.overlay.halte_fenster_s * fps))
    if halte_frames == 0:
        # Sonst stuenden im Bericht zwei identische Zeilen unter zwei
        # verschiedenen Ueberschriften, und der Leser haelt die
        # Ueberbrueckung fuer wirkungslos statt fuer nicht stattgefunden.
        hinweise.append(
            f"Das Halte-Fenster {config.overlay.halte_fenster_s:g} s ergibt bei "
            f"{fps:g} fps gerundet 0 Frames: die Zeile 'ueberbrueckt' ist "
            "deshalb Zeichen fuer Zeichen die rohe Zeile, es wurde keine "
            "einzige Luecke ueberbrueckt."
        )
    roh = _kennzahlen_am_klipp(
        paare,
        fps=fps,
        config=config,
        halte_frames=0,
        frames_gelesen=frames_gelesen,
        detektionen=len(zeilen),
    )
    ueberbrueckt = _kennzahlen_am_klipp(
        paare,
        fps=fps,
        config=config,
        halte_frames=halte_frames,
        frames_gelesen=frames_gelesen,
        detektionen=len(zeilen),
    )
    # Ein Klipp ohne ein einziges gelesenes Bild ist keine Abdeckung. Als
    # "gemessen" gefuehrt liefe er in die Spalte "gemessene Klippe" und in die
    # Kurzfassung ein, also genau in die Zahlen, die den Abdeckungsgrad
    # sichtbar machen sollen.
    status = "gemessen"
    if frames_gelesen == 0:
        grund = OHNE_FRAMES
        status = "ohne Bild"
    elif not zeilen:
        grund = OHNE_SPIELER
    elif not paare:
        grund = OHNE_BESTAETIGTEN_TRACK
    else:
        grund = None
    return {
        "datei": eintrag["datei"],
        "venue": eintrag["venue"],
        "format": eintrag["format"],
        "breite": eintrag["breite"],
        "hoehe": eintrag["hoehe"],
        "fps": fps,
        "start_s": config.formatspanne.start_s,
        "start_frame_angefordert": start_angefordert,
        "start_frame_gemeldet": start_gemeldet,
        "frames_angefordert": angeforderte_frames,
        "frames_gelesen": frames_gelesen,
        "frames_ohne_spieler": frames_ohne_spieler,
        "spieler_detektionen": len(zeilen),
        # Alle Personen-Boxen, die der Detektor lieferte, also die
        # Grundgesamtheit des Verwurf-Anteils. Ohne sie muesste der Leser
        # addieren, um die Prozentzahl einordnen zu koennen.
        "detektionen_vor_rasenfilter": verworfen + len(zeilen),
        "verworfen_ausserhalb_rasen": verworfen,
        # Anteil an ALLEN Spieler-Detektionen vor dem Filter: die Zahl allein
        # sagt ohne ihre Grundgesamtheit nichts.
        "verworfen_anteil": (
            verworfen / (verworfen + len(zeilen)) if (verworfen + len(zeilen)) else None
        ),
        "tracks": roh["tracks"],
        "laufzeit_s": time.monotonic() - beginn,
        "kacheln": _kachel_form(
            eintrag["breite"], eintrag["hoehe"], config.tracking.kachelung
        ),
        "roh": roh,
        "ueberbrueckt": ueberbrueckt,
        "hinweis": " ".join(hinweise) if hinweise else None,
        "grund": grund,
        "status": status,
    }


def _klipp_fehlschlag(eintrag: dict, config: VisionConfig, grund: str) -> dict:
    """Ein Klipp, der nicht zu Ende gemessen wurde, mit denselben Schluesseln.

    Ein Fehlschlag im achten von zehn Klippen darf nicht 20 Minuten Messung
    mitreissen. Der Klipp steht mit Grund im Bericht, alle Zahlen bleiben
    ``null``, und der Lauf faehrt weiter: ein fehlender Klipp mit Grund ist
    ein ehrliches Ergebnis, ein abgebrochener Lauf ohne Bericht keins.
    """
    leer = {
        "halte_fenster_frames": None,
        "halte_fenster_s": None,
        "erwartete_personen": config.qualitaet.erwartete_personen,
        "kurz_abschnitt_s": config.formatspanne.kurz_abschnitt_s,
        "tracks": None,
        "abschnitte": None,
        "boxen_je_frame_median": None,
        "sichtbarkeit_median_frames": None,
        "sichtbarkeit_median_s": None,
        "anteil_abschnitte_unter_kurz": None,
        "flackern_je_frame": None,
    }
    return {
        "datei": eintrag["datei"],
        "venue": eintrag["venue"],
        "format": eintrag["format"],
        "breite": eintrag["breite"],
        "hoehe": eintrag["hoehe"],
        "fps": eintrag["fps"],
        "start_s": config.formatspanne.start_s,
        "start_frame_angefordert": None,
        "start_frame_gemeldet": None,
        "frames_angefordert": None,
        "frames_gelesen": 0,
        "frames_ohne_spieler": None,
        "spieler_detektionen": None,
        "detektionen_vor_rasenfilter": None,
        "verworfen_ausserhalb_rasen": None,
        "verworfen_anteil": None,
        "tracks": None,
        "laufzeit_s": None,
        "kacheln": (
            _kachel_form(eintrag["breite"], eintrag["hoehe"], config.tracking.kachelung)
            if eintrag["breite"] and eintrag["hoehe"]
            else None
        ),
        "roh": dict(leer),
        "ueberbrueckt": dict(leer),
        "hinweis": None,
        "grund": grund,
        "status": "fehlgeschlagen",
    }


# --- Lauf -------------------------------------------------------------------


def run_formatspanne(
    config: VisionConfig,
    *,
    verzeichnis: Path,
    ausgabe: Path,
    data_dir: Path,
    klipp_s: float | None = None,
) -> int:
    """Inventarisiert das Material und misst je Format bis zu N Klippe.

    Exit-Codes: 0 der Bericht ist geschrieben (auch wenn ein Klipp nichts
    findet, die Sonde ist kein Gate), 2 Aufruf- oder Materialfehler mit
    deutschem Grund.
    """
    import random

    import cv2
    import numpy as np
    import polars as pl
    import supervision as sv
    import torch

    from squadvector_core.jobs import utc_now_iso

    from . import tracking
    from .auswahl_gate import _hardware

    seed = config.tracking.seed
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    cv2.setRNGSeed(seed)

    stamm = ausgabe.parent / ausgabe.name.removesuffix(".md").removesuffix(".json")
    beginn = time.monotonic()
    wanduhr_beginn = time.time()
    lauf_utc = utc_now_iso()
    ladezeit = 0.0
    try:
        # Ein Stamm ohne Namen schriebe eine versteckte ``.md`` und ``.json``
        # ins Elternverzeichnis: ``--ausgabe .`` oder ``--ausgabe /`` sieht
        # aus wie ein Pfad und ist keiner.
        if stamm.name in ("", ".", ".."):
            raise FormatspanneFehler(
                f"Aus --ausgabe {ausgabe} laesst sich kein Dateistamm bilden. "
                "Erwartet wird ein Pfad, der auf einen Namen endet, zum "
                "Beispiel studie/implementation-artifacts/formatspanne."
            )
        # Dieselbe Kette wie der Voll-Lauf heisst auch: dieselbe Bildfolge.
        # Der Voll-Lauf duennt ueber ``frame_schritt`` aus (tracking.py), die
        # Sonde liest jeden Frame. Bei einem Schritt > 1 stuenden Sichtbarkeit
        # und Flackern auf einer anderen Zeitbasis als jede bisher gemessene
        # Zahl, ohne dass es dem Bericht anzusehen waere. Dasselbe Muster wie
        # in ``messbasis.py``.
        if config.tracking.frame_schritt != 1:
            raise FormatspanneFehler(
                "Die Sonde misst dieselbe Kette wie der Voll-Lauf und liest "
                "dafuer jeden Frame, konfiguriert ist aber "
                f"vision.tracking.frame_schritt = {config.tracking.frame_schritt}. "
                "Sichtbarkeit und Flackern stuenden damit auf einer anderen "
                "Zeitbasis als der veroeffentlichte Overlay-Befund."
            )
        # Der Guard steht hier UND in der CLI: die Funktion ist die
        # Vertrauensgrenze, der Parser nur ein Aufrufer. Ohne ihn liefe ``inf``
        # in ``int(round(...))`` und riesse einen OverflowError, ``nan`` einen
        # ValueError, beides an den except-Klauseln unten vorbei.
        wirksam = config.formatspanne.klipp_s if klipp_s is None else float(klipp_s)
        if not math.isfinite(wirksam) or wirksam <= 0:
            raise FormatspanneFehler(
                "Die Klipp-Laenge muss eine endliche Zahl groesser 0 Sekunden "
                f"sein, angegeben war {wirksam:g}."
            )
        if not verzeichnis.is_dir():
            raise FormatspanneFehler(
                f"Das Verzeichnis {verzeichnis} existiert nicht oder ist kein "
                "Verzeichnis. Ohne Material gibt es nichts zu messen."
            )
        inventur = _inventur(verzeichnis, config.formate, cv2)
        auswahl = waehle_klippe(inventur, config.formatspanne.klippe_je_format)
        if not auswahl:
            raise FormatspanneFehler(
                f"In {verzeichnis} liegt keine lesbare Videodatei mit einer der "
                f"Endungen {', '.join(config.formate)} ({len(inventur)} Datei(en) "
                "geprueft). Ohne lesbares Material gibt es keinen Klipp und "
                "damit keinen Bericht."
            )
        # Ein endlicher, aber absurder Wert (der Parser laesst 1e308 durch)
        # laeuft erst mit der Bildrate ueber. Der Klipp-Guard faengt das je
        # Klipp ab, und der Lauf endete mit Exit 0 und einem Bericht ohne eine
        # einzige Messung. Ein Aufruffehler ist er trotzdem, also faellt er
        # hier gegen die Bildraten der gewaehlten Dateien und wird Exit 2.
        for wert, name in (
            (config.formatspanne.start_s, "vision.formatspanne.start_s"),
            (wirksam, "die wirksame Klipp-Laenge"),
            (config.overlay.halte_fenster_s, "vision.overlay.halte_fenster_s"),
            # Auch diese Schwelle wird mit der Bildrate multipliziert
            # (``laenge < kurz_abschnitt_s * fps``). Mit ``nan`` faellt der
            # Vergleich still auf 0 Prozent, mit ``inf`` auf 100, und danach
            # wirft ``_schreibe`` mit ``allow_nan=False`` nach der letzten
            # Messung. Der zentrale Guard in ``_zahl`` deckt es nicht ab,
            # siehe den Ledger-Eintrag zum Vision-Loader.
            (
                config.formatspanne.kurz_abschnitt_s,
                "vision.formatspanne.kurz_abschnitt_s",
            ),
        ):
            if any(not math.isfinite(wert * float(e["fps"])) for e in auswahl):
                raise FormatspanneFehler(
                    f"Aus {name} ({wert:g}) und der Bildrate des Materials "
                    "laesst sich keine Framezahl bilden, das Produkt laeuft "
                    "ueber."
                )
        kandidat = config.auswahl_gate.kandidat(
            config.auswahl_gate.gewaehlt or config.auswahl_gate.kandidaten[0].name
        )
        # Schreibprobe VOR dem Modell-Laden: ein nicht schreibbares Ziel faellt
        # sonst erst nach der letzten Messung auf, also nach rund 22 Minuten,
        # und der ganze Lauf waere verloren. Die Probe legt das Verzeichnis
        # gleich mit an (dieselbe Zusage wie ``_schreibe``).
        try:
            stamm.parent.mkdir(parents=True, exist_ok=True)
            probe = stamm.parent / f".{stamm.name}.schreibprobe"
            probe.write_text("", encoding="utf-8")
            probe.unlink()
            # Das Verzeichnis allein reicht nicht: liegt eines der beiden
            # Ziele schreibgeschuetzt oder als Verzeichnis vor, faellt der
            # Fehler sonst erst nach der letzten Messung auf, also genau der
            # Fall, den die Probe verhindern soll. Angelegt wird dabei nichts:
            # geprueft wird nur, was schon da ist.
            for ziel in (
                stamm.parent / f"{stamm.name}.md",
                stamm.parent / f"{stamm.name}.json",
            ):
                if ziel.exists():
                    with ziel.open("a", encoding="utf-8"):
                        pass
        except OSError as exc:
            raise FormatspanneFehler(
                f"Nach {stamm.parent} laesst sich nicht schreiben ({exc}). Der "
                "Lauf endet hier statt nach der letzten Messung."
            ) from exc
        lade_beginn = time.monotonic()
        try:
            detektor = tracking._lade_detektor(
                data_dir,
                kandidat,
                config.tracking.detektion_min_konfidenz,
                torch,
                kachelung=config.tracking.kachelung,
                np=np,
                praezision=config.tracking.praezision,
            )
        # Dieselbe Einordnung wie je Klipp: ein CUDA-OOM oder ein kaputter
        # Snapshot ist eine Sache der Umgebung und kein Programmierfehler. Ohne
        # diese Stelle endete er als Traceback statt als Exit 2 mit Grund.
        except RuntimeError as exc:
            raise FormatspanneFehler(
                f"Der Detektor liess sich nicht laden: {exc}"
            ) from exc
        ladezeit = time.monotonic() - lade_beginn
        klippe = []
        for eintrag in auswahl:
            print(f"Klipp {eintrag['datei']} ({eintrag['format']}) ...", flush=True)
            try:
                klippe.append(
                    _klipp_messen(
                        eintrag,
                        config=config,
                        detektor=detektor,
                        tracker_name=kandidat.tracker,
                        klipp_s=wirksam,
                        cv2=cv2,
                        np=np,
                        pl=pl,
                        sv=sv,
                    )
                )
            # Jeder Klipp faellt fuer sich: eine zwischen Inventur und Messung
            # verschwundene Datei (OSError), eine Masse-Abweichung
            # (BallSondeFehler), ein CUDA-OOM (RuntimeError) oder ein
            # Dekodier-Fehler (cv2.error) kosten diesen einen Klipp und nicht
            # die uebrigen neun samt Bericht. Weiter gefasst wird bewusst
            # nicht: ein Programmierfehler soll laut brechen.
            except (
                FormatspanneFehler,
                BallSondeFehler,
                OSError,
                RuntimeError,
                cv2.error,
            ) as exc:
                # Der Text landet als ``> {grund}`` im Markdown. ``cv2.error``
                # und CUDA-Meldungen sind mehrzeilig: ohne das Zusammenziehen
                # verlaesst die zweite Zeile das Blockquote und wird mit einem
                # fuehrenden ``|`` oder ``#`` zur Tabellenzeile oder
                # Ueberschrift der Abgabe.
                meldung = " ".join(str(exc).split()) or exc.__class__.__name__
                grund = (
                    f"Dieser Klipp wurde nicht zu Ende gemessen: {meldung}. "
                    "Die uebrigen Klippe des Laufs sind davon unberuehrt."
                )
                print(f"  fehlgeschlagen: {exc}", file=sys.stderr, flush=True)
                klippe.append(_klipp_fehlschlag(eintrag, config, grund))
        bericht = {
            "lauf_utc": lauf_utc,
            "fertig_utc": utc_now_iso(),
            # Zwei Laufzeiten, weil sie unter WSL2 auseinanderlaufen:
            # ``laufzeit_s`` ist die monotone Uhr des Prozesses und die Basis,
            # zu der sich die Klipp-Laufzeiten plus Modell-Laden addieren.
            # ``wanduhr_s`` ist die Differenz der Systemuhr zwischen lauf_utc
            # und fertig_utc und liegt regelmaessig darueber. Der Bericht
            # nennt beide und die Differenz.
            "laufzeit_s": time.monotonic() - beginn,
            "wanduhr_s": time.time() - wanduhr_beginn,
            "modell_ladezeit_s": ladezeit,
            # Top-Level und nicht in einer Fussnote: wer das JSON maschinell
            # liest, sieht die Grenze vor der ersten Zahl.
            "hinweis_kein_recall": HINWEIS_KEIN_RECALL,
            "grenzen_der_aussage": GRENZEN_DER_AUSSAGE,
            "verzeichnis": str(verzeichnis),
            "dateien_gesamt": len(inventur),
            "dateien_lesbar": sum(1 for e in inventur if e["status"] == "lesbar"),
            # Eigene Angabe statt eines Pseudo-Formats "unbekannt" in der
            # Abdeckungstabelle: das Format einer nicht lesbaren Datei ist
            # nicht bekannt, und ein Eimer dafuer liefe in die Zahl der
            # gemessenen Formate ein.
            "dateien_nicht_lesbar": sum(
                1 for e in inventur if e["status"] != "lesbar"
            ),
            "start_s": config.formatspanne.start_s,
            "klipp_s_config": config.formatspanne.klipp_s,
            "klipp_s_wirksam": wirksam,
            # Ein Lauf mit --klipp-s misst eine andere Klipp-Laenge als die
            # Config. Beide Zahlen stehen nebeneinander, und der Lauf ist
            # ausdruecklich als Messlauf gekennzeichnet.
            "messlauf": klipp_s is not None,
            "hardware": _hardware(torch),
            "parameter": _parameterstand(config, kandidat),
            # Was tatsaechlich gerechnet hat. Die Config-Werte dazu stehen
            # unter ``parameter``, hier steht ihr aufgeloester Zustand: das
            # Geraet ist keine Config-Angabe, sondern das Ergebnis von
            # ``_resolve_geraet``.
            "detektor": {
                "kandidat": kandidat.name,
                "detector": kandidat.detector,
                "tracker": kandidat.tracker,
                "geraet": tracking._resolve_geraet(torch),
            },
            "formate": _formate_uebersicht(inventur, klippe),
            "klippe": klippe,
            "inventur": [
                {k: v for k, v in eintrag.items() if k != "pfad"}
                for eintrag in inventur
            ],
        }
        try:
            md_pfad, json_pfad = _schreibe(stamm, bericht, _markdown(bericht))
        # ``_schreibe`` faehrt ``allow_nan=False``. Ein nicht endlicher Wert
        # aus einem der Config-Abschnitte im Parameterstand endete hier sonst
        # als Traceback nach der letzten Messung, statt als Exit 2 mit Grund.
        except ValueError as exc:
            raise FormatspanneFehler(
                f"Der Bericht liess sich nicht schreiben: {exc}. Vermutlich "
                "traegt ein Wert der beteiligten Config-Abschnitte .inf oder "
                ".nan."
            ) from exc
    except (FormatspanneFehler, tracking.ModellFehlt, VisionConfigError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (OSError, cv2.error) as exc:
        print(f"Formatspannen-Sonde fehlgeschlagen: {exc}", file=sys.stderr)
        return 2
    gemessen = [k for k in klippe if k["status"] == "gemessen"]
    print(f"Bericht: {md_pfad}")
    print(f"Rohzahlen: {json_pfad}")
    print(
        f"Gemessene Klippe: {len(gemessen)} von {len(klippe)} in "
        f"{len(bericht['formate'])} Formaten"
    )
    return 0
