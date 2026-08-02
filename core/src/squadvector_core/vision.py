"""Vision-Kontrakt (Epic 8): Config-Schwellen, Analyse-IDs, Verzeichnis-Layout.

Geteilt von API und Pipeline, damit beide Seiten dieselben Grenzen und
denselben Pfad-Guard benutzen.

Anders als der Forecast liest Vision ``configs/domain.yaml`` zur LAUFZEIT
(Muster ``jobs.load_jobs_config``) und nicht ueber ``meta.parameters`` des
Snapshots: Epic 8 laeuft vor Epic 5, Vision ist ohne aktiven Snapshot
benutzbar, und ein Upload-Endpoint ohne Grenzen waere ein Loch an einer
Trust-Boundary. Begruendete Abweichung von AD-9 (Story 8.1, E-1). Vision
schreibt nie in den Forecast-Snapshot und liest nichts daraus (AR-22).
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from squadvector_core.config import get_configs_dir

CV_DIRNAME = "cv"
INPUT_DIRNAME = "input"
PREFLIGHT_DIRNAME = "preflight"
TRACKS_DIRNAME = "tracks"
CALIBRATION_DIRNAME = "calibration"
METRICS_DIRNAME = "metrics"
QUALITY_DIRNAME = "quality"
REPLAY_DIRNAME = "replay"
# Reihenfolge = Reihenfolge der Baustufen (Story 8.1 bis 8.4). Der Upload
# legt alle an, weil AC-3 die Struktur woertlich fordert.
SUBDIRS = (
    INPUT_DIRNAME,
    PREFLIGHT_DIRNAME,
    TRACKS_DIRNAME,
    CALIBRATION_DIRNAME,
    METRICS_DIRNAME,
    QUALITY_DIRNAME,
    REPLAY_DIRNAME,
)
MANIFEST_FILENAME = "manifest.json"
BEFUND_FILENAME = "befund.json"
# Modell-Gewichte liegen lokal (NFR-1, Story 8.2 E-5): cv-modelle-holen legt
# sie ab, der Tracking-Job liest sie nur (local_files_only=True).
MODELS_DIRNAME = "models"
# Herkunfts-Eintrag eines selbst nachtrainierten Gewichts (Story 8.8, AR-15).
# Nur der Dateiname wohnt hier, neben den uebrigen Artefakt-Konstanten: den
# Inhalt schreibt und prueft die Pipeline, kein Serving-Pfad liest ihn.
HERKUNFT_FILENAME = "herkunft.json"
LAUF_FILENAME = "lauf.json"
DETEKTIONEN_FILENAME = "detektionen.parquet"
TRACKS_FILENAME = "tracks.parquet"
# Ergebnis-Artefakte aus Story 8.3, je Unterverzeichnis genau ein Name:
# calibration/, metrics/ und quality/ (siehe SUBDIRS).
KALIBRIERUNG_FILENAME = "kalibrierung.json"
KAMERABEWEGUNG_FILENAME = "kamerabewegung.parquet"
POSITIONEN_FILENAME = "positionen.parquet"
TRACK_KENNZAHLEN_FILENAME = "track_kennzahlen.parquet"
TEAM_KENNZAHLEN_FILENAME = "team_kennzahlen.json"
GUETE_FILENAME = "guete.json"
# Der Upload speichert nie unter dem hochgeladenen Namen (angreiferkontrolliert):
# immer <STEM><Endung aus der Allowlist>, siehe Story 8.1 E-6.
INPUT_STEM = "original"

# Analyse-IDs haben das Format der Job-IDs (sortierbar, kollisionsarm), sind
# aber eine eigene Entitaet: eine Analyse ueberlebt viele Jobs.
ANALYSE_ID_PATTERN = re.compile(r"^\d{8}T\d{6}Z_[0-9a-f]{6}$")

# 1 GB = 1.000.000.000 Bytes (dezimal, nicht GiB): so wird die Grenze in der
# Config gelesen UND in den deutschen Meldungen angezeigt.
BYTES_PRO_GB = 1_000_000_000

# Kanonische Feldmasse (AR-14), Basis der Probe-Homographie im Preflight.
PITCH_LAENGE_M = 105.0
PITCH_BREITE_M = 68.0


class VisionConfigError(ValueError):
    """vision-Sektion fehlt, ist unvollstaendig oder unplausibel (deutsche Meldung)."""


@dataclass(frozen=True)
class Kandidat:
    """Eine Detector-/Tracker-Kombination des Auswahl-Gates (AR-21)."""

    name: str
    detector: str
    detector_klasse: str
    tracker: str


@dataclass(frozen=True)
class AuswahlGateConfig:
    """Kandidaten, die Muss-Schwellen und die berichteten Kennzahlen des Gates.

    Neuverankerung Correct-Course 2026-07-22: nur ``detection_precision`` und
    ``detection_recall`` blockieren (Worst-Case-Detektions-Boden, plus die
    Lizenz-Sauberkeit, die der Bericht prueft). ``track_abdeckung`` und
    ``id_wechsel_pro_spieler_10min`` sind auf dem Nacht-Referenz-Segment nicht
    erreichbar (Abdeckung recall-gedeckelt, ID-Wechsel jenseits SOTA); sie
    werden BERICHTET und speisen die "eingeschraenkt belastbar"-Degradation,
    statt den Modell-Entscheid zu blockieren. Beide Zahlen bleiben Felder,
    tragen aber ihren Referenzwert, nicht mehr eine Muss-Schwelle.
    """

    kandidaten: tuple[Kandidat, ...]
    detection_precision: float
    detection_recall: float
    track_abdeckung: float
    id_wechsel_pro_spieler_10min: float
    # Matching-Radius der Fusspunkt-Distanz (Mess-Neuverankerung 2026-07-21,
    # T-9.5): am GT-Positionsrauschen verankert, siehe configs/domain.yaml.
    fusspunkt_radius_px: int
    # Der Gate-Entscheid (T-9.4). None heisst: noch nicht entschieden — kein
    # stiller Fallback auf den ersten Kandidaten, der Aufrufer muss ihn dann
    # ausdruecklich nennen (AR-11: unbekannt ist null, nicht "irgendwas").
    gewaehlt: str | None = None

    def kandidat(self, name: str) -> Kandidat:
        for eintrag in self.kandidaten:
            if eintrag.name == name:
                return eintrag
        erlaubt = ", ".join(k.name for k in self.kandidaten)
        raise VisionConfigError(
            f"Unbekannter Kandidat '{name}'. Erlaubt sind: {erlaubt}."
        )


@dataclass(frozen=True)
class QualitaetConfig:
    """Qualitaets-Schwellen des Laufs; sie wandern ins Manifest (AR-22)."""

    reprojektionsfehler_max_meter: float
    track_abdeckung_min: float
    pass_praezision_min: float
    schuss_praezision_min: float
    # Erwartete Personenzahl auf dem Feld (2 mal 11). Bezugsgroesse der
    # Fragmentzahl in der Ergebnisansicht (Story 8.7), keine Schwelle.
    erwartete_personen: int


@dataclass(frozen=True)
class OverlayConfig:
    """Halte-Fenster und Abruf-Fenster des Video-Overlays (Story 8.12).

    Beide Werte in Sekunden und nicht in Frames: sie gelten unabhaengig von der
    Bildrate des jeweiligen Videos, die Umrechnung macht der Leser mit den fps
    des Laufs. Die Begruendung des Halte-Fensters steht als gemessene Tabelle
    neben dem Wert in configs/domain.yaml.
    """

    halte_fenster_s: float
    fenster_s: float


@dataclass(frozen=True)
class KachelungConfig:
    """Kachel-Raster der Detektion (P-1): Panorama vs. 640er-Modelleingabe."""

    spalten: int
    zeilen: int
    ueberlappung_px: int


@dataclass(frozen=True)
class TrackingConfig:
    """Parameter des Tracking-Laufs (Story 8.2); kein Hardcoding im Job."""

    seed: int
    batch_frames: int
    frame_schritt: int
    detektion_min_konfidenz: float
    team_stichprobe_detektionen: int
    team_max_abstand_lab: float
    rasen_pruef_radius_px: int
    kachelung: KachelungConfig
    # Rechen-Praezision des Detektors, "fp32" oder "fp16". Gilt fuer den
    # Tracking-Job UND das Auswahl-Gate, damit das Gate misst, was der Job
    # faehrt (dieselbe Begruendung wie bei der Kachelung).
    praezision: str


@dataclass(frozen=True)
class StauchungConfig:
    """Gemessene Stauchung der Projektion, out-of-sample (Story 8.13).

    Kein Parameter: nichts hiervon justiert die Kalibrierung. Die Werte speisen
    ausschliesslich den Hinweis an der 2D-Matchansicht, damit dort keine Zahl im
    Code steht (AR-13). ``laengs`` und ``quer`` sind die Faktoren einer
    Regression je Achse (richtig waere 1,0), ``median_m`` der Positionsfehler
    gegen ``stichprobe`` unabhaengige Referenz-Paare, ``quelle`` das Dokument,
    das die Messung traegt. Kein Feld darf ``None`` sein: ein Hinweis mit einer
    Luecke behauptete eine Messung, die er nicht nennen kann.
    """

    laengs: float
    quer: float
    median_m: float
    stichprobe: int
    quelle: str


@dataclass(frozen=True)
class AuslieferungConfig:
    """Grenzen des Auslieferungspfads (Story 8.13).

    ``positionen_max_zeilen`` deckelt den ungefensterten Positionen-Slot des
    Ergebnis-Endpunkts. Darueber verweigert er mit Grund, statt eine Antwort zu
    senden, die niemand mehr laedt. Der Wert stammt aus einer eigenen Messung,
    sie steht als Tabelle neben ihm in configs/domain.yaml.
    """

    positionen_max_zeilen: int


@dataclass(frozen=True)
class KalibrierungConfig:
    """Parameter der Feldkalibrierung und der Drift-Messung (Story 8.3A)."""

    stichproben_frames: int
    min_linien_je_frame: int
    ransac_toleranz_px: float
    # Stueckweise Homographie ist der Normalfall, nicht der Sonderfall: das
    # Referenzmaterial ist ein gestitchtes Panorama. segmente: 1 ist der
    # globale Fall ueber denselben Codepfad.
    segmente: int
    segment_ueberlappung_anteil: float
    min_korrespondenzen: int
    min_korrespondenzen_je_segment: int
    kompensation_intervall_frames: int
    kompensation_max_punkte: int
    drift_toleranz_px: float
    # Ergebnis der Out-of-Sample-Messung dieses Fits, kein Stellrad (Story 8.13).
    gemessene_stauchung: StauchungConfig


@dataclass(frozen=True)
class AggregationConfig:
    """Schwellen der Kennzahlen-Aggregation (Story 8.3B), alle in Meter und Sekunden."""

    glaettung_fenster_frames: int
    glaettung_ordnung: int
    max_geschwindigkeit_m_s: float
    max_beschleunigung_m_s2: float
    sprint_min_geschwindigkeit_m_s: float
    sprint_min_dauer_s: float
    ballbesitz_max_abstand_m: float
    pass_min_distanz_m: float
    pass_max_dauer_s: float
    schuss_min_geschwindigkeit_m_s: float
    schuss_max_dauer_s: float
    tor_halbbreite_m: float
    heuristik_toleranz_s: float


@dataclass(frozen=True)
class HeuristikGueteConfig:
    """Gemessene Guete der Pass- und Schuss-Heuristik aus dem 8.3B-Gate.

    Jedes Messfeld darf ``None`` sein: das heisst "noch nicht gemessen" und
    nie 0 (AR-11). Der Loader verlangt den Schluessel, nicht den Wert.
    """

    pass_praezision: float | int | None
    pass_recall: float | int | None
    pass_stichprobe: float | int | None
    schuss_praezision: float | int | None
    schuss_recall: float | int | None
    schuss_stichprobe: float | int | None
    # Guete der Ball-Erkennung. ``None`` heisst unbelegt und traegt die
    # Verweigerung von Ballbesitz, Paessen und Schuessen (Story 8.7).
    ball_praezision: float | int | None
    ball_recall: float | int | None
    ball_stichprobe: float | int | None
    quelle: str | None


@dataclass(frozen=True)
class NachtrainingConfig:
    """Parameter des selbst-etikettierten Nachtrainings (Story 8.8).

    Label-Filter, Blob-Suche, Augmentierung, Trainings-Parameter und die zwei
    Gate-Boeden. Kein Feld darf ``None`` sein: anders als bei
    ``heuristik_guete`` steht hier kein Messergebnis, sondern der
    Parameterstand eines Laufs, und ein fehlender Parameter ist kein
    "noch nicht gemessen", sondern ein Lauf, der nicht startet.
    """

    label_min_konfidenz: float
    label_frame_schritt: int
    blob_min_flaeche_px: int
    blob_max_flaeche_px: int
    blob_min_hoehe_breite: float
    blob_max_hoehe_breite: float
    blob_max_iou_mit_detektion: float
    augment_zoom_min: float
    augment_zoom_max: float
    augment_spiegeln_anteil: float
    epochen: int
    batch_kacheln: int
    lernrate: float
    gewichtsverfall: float
    validierungs_anteil: float
    gate_precision_min: float
    gate_recall_min: float


@dataclass(frozen=True)
class BallSondeConfig:
    """Parameter der Ball-Sonde (Story 8.10), alle sieben Schwellen.

    Kein Feld darf ``None`` sein: hier steht kein Messergebnis, sondern der
    Parameterstand eines Laufs. Ein fehlender Wert waere eine Sonde, die auf
    einer geratenen Schwelle misst.
    """

    abtast_fps: float
    hintergrund_historie_frames: int
    hintergrund_varianz_schwelle: float
    min_flaeche_px: int
    max_flaeche_px: int
    max_seitenverhaeltnis: float
    treffer_radius_px: int


@dataclass(frozen=True)
class FormatspanneConfig:
    """Parameter der Formatspannen-Sonde (Story 8.14).

    Kein Feld darf ``None`` sein: hier steht kein Messergebnis, sondern der
    Parameterstand eines Messlaufs. Eine Sonde, deren Klipp-Laenge nirgends
    steht, misst auf einer geratenen Zahl.
    """

    start_s: float
    klipp_s: float
    kurz_abschnitt_s: float
    klippe_je_format: int


@dataclass(frozen=True)
class VisionConfig:
    """vision-Sektion aus configs/domain.yaml (AR-13, genau eine Quelle)."""

    formate: tuple[str, ...]
    max_groesse_gb: float
    max_laenge_minuten: float
    stichproben_frames: int
    min_feldlinien: int
    min_frames_mit_feldlinien: int
    homographie_min_treffer: int
    homographie_reprojektionsfehler_max_meter: float
    ffprobe_timeout_s: float
    auswahl_gate: AuswahlGateConfig
    qualitaet: QualitaetConfig
    overlay: OverlayConfig
    auslieferung: AuslieferungConfig
    tracking: TrackingConfig
    kalibrierung: KalibrierungConfig
    aggregation: AggregationConfig
    heuristik_guete: HeuristikGueteConfig
    nachtraining: NachtrainingConfig
    ball_sonde: BallSondeConfig
    formatspanne: FormatspanneConfig

    @property
    def max_groesse_bytes(self) -> int:
        return int(self.max_groesse_gb * BYTES_PRO_GB)

    @property
    def max_laenge_s(self) -> float:
        return self.max_laenge_minuten * 60.0


def _section(data: Any, name: str, parent: str) -> dict:
    if not isinstance(data, dict) or name not in data:
        raise VisionConfigError(
            f"configs/domain.yaml: Abschnitt '{parent}' fehlt. "
            "Vision braucht die Upload-Grenzen und die Preflight-Schwellen; "
            "ohne sie gaebe es einen Upload ohne Grenzen."
        )
    section = data[name]
    if not isinstance(section, dict):
        raise VisionConfigError(f"configs/domain.yaml: '{parent}' muss ein Mapping sein.")
    return section


def _zahl(section: dict, key: str, parent: str, *, minimum: float = 0.0) -> float:
    value = section.get(key)
    if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= minimum:
        raise VisionConfigError(
            f"configs/domain.yaml: {parent}.{key} muss eine Zahl groesser {minimum:g} sein."
        )
    return float(value)


def _ganzzahl(section: dict, key: str, parent: str, *, minimum: int = 1) -> int:
    value = section.get(key)
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        raise VisionConfigError(
            f"configs/domain.yaml: {parent}.{key} muss eine Ganzzahl >= {minimum} sein."
        )
    return value


def _text(section: dict, key: str, parent: str) -> str:
    value = section.get(key)
    if not isinstance(value, str) or not value.strip():
        raise VisionConfigError(
            f"configs/domain.yaml: {parent}.{key} muss ein nicht-leerer Text sein."
        )
    return value.strip()


def _mess_wert(section: dict, key: str, parent: str) -> float | int | None:
    """Ergebnis einer Messung: der Schluessel ist Pflicht, ``null`` ist gueltig.

    ``null`` heisst "noch nicht gemessen" (AR-11) und nie 0. Ein fehlender
    Schluessel bleibt ein Fehler, sonst verschwaende ein Messfeld still.
    """
    if key not in section:
        raise VisionConfigError(
            f"configs/domain.yaml: {parent}.{key} fehlt. Der Schluessel muss "
            "existieren, sein Wert darf null sein (noch nicht gemessen)."
        )
    value = section[key]
    if value is None:
        return None
    if not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0:
        raise VisionConfigError(
            f"configs/domain.yaml: {parent}.{key} muss eine Zahl >= 0 oder null sein."
        )
    return value


def _load_auswahl_gate(vision: dict) -> AuswahlGateConfig:
    gate = _section(vision, "auswahl_gate", "vision.auswahl_gate")
    kandidaten_raw = gate.get("kandidaten")
    if not isinstance(kandidaten_raw, list) or len(kandidaten_raw) < 2:
        raise VisionConfigError(
            "configs/domain.yaml: vision.auswahl_gate.kandidaten braucht "
            "mindestens zwei Eintraege — das Gate vergleicht Kombinationen "
            "gegeneinander, mit weniger als zwei gibt es nichts zu vergleichen."
        )
    kandidaten = []
    for index, eintrag in enumerate(kandidaten_raw):
        parent = f"vision.auswahl_gate.kandidaten[{index}]"
        if not isinstance(eintrag, dict):
            raise VisionConfigError(f"configs/domain.yaml: {parent} muss ein Mapping sein.")
        kandidaten.append(
            Kandidat(
                name=_text(eintrag, "name", parent),
                detector=_text(eintrag, "detector", parent),
                detector_klasse=_text(eintrag, "detector_klasse", parent),
                tracker=_text(eintrag, "tracker", parent),
            )
        )
    namen = [k.name for k in kandidaten]
    if len(set(namen)) != len(namen):
        raise VisionConfigError(
            "configs/domain.yaml: vision.auswahl_gate.kandidaten tragen doppelte "
            f"Namen ({', '.join(namen)}); --kandidat waere nicht eindeutig."
        )
    gewaehlt = gate.get("gewaehlt")
    if gewaehlt is not None:
        if not isinstance(gewaehlt, str) or gewaehlt not in namen:
            raise VisionConfigError(
                f"configs/domain.yaml: vision.auswahl_gate.gewaehlt ist '{gewaehlt}', "
                f"das ist kein Kandidat. Erlaubt sind: {', '.join(namen)}."
            )
    muss_parent = "vision.auswahl_gate.muss_schwellen"
    muss = _section(gate, "muss_schwellen", muss_parent)
    bericht_parent = "vision.auswahl_gate.berichtete_kennzahlen"
    berichtet = _section(gate, "berichtete_kennzahlen", bericht_parent)
    return AuswahlGateConfig(
        gewaehlt=gewaehlt,
        kandidaten=tuple(kandidaten),
        detection_precision=_zahl(muss, "detection_precision", muss_parent),
        detection_recall=_zahl(muss, "detection_recall", muss_parent),
        track_abdeckung=_zahl(berichtet, "track_abdeckung", bericht_parent),
        id_wechsel_pro_spieler_10min=_zahl(
            berichtet, "id_wechsel_pro_spieler_10min", bericht_parent
        ),
        fusspunkt_radius_px=_ganzzahl(gate, "fusspunkt_radius_px", "vision.auswahl_gate"),
    )


def _load_qualitaet(vision: dict) -> QualitaetConfig:
    parent = "vision.qualitaet"
    qualitaet = _section(vision, "qualitaet", parent)
    return QualitaetConfig(
        reprojektionsfehler_max_meter=_zahl(qualitaet, "reprojektionsfehler_max_meter", parent),
        track_abdeckung_min=_zahl(qualitaet, "track_abdeckung_min", parent),
        pass_praezision_min=_zahl(qualitaet, "pass_praezision_min", parent),
        schuss_praezision_min=_zahl(qualitaet, "schuss_praezision_min", parent),
        erwartete_personen=_ganzzahl(qualitaet, "erwartete_personen", parent, minimum=1),
    )


def _load_overlay(vision: dict) -> OverlayConfig:
    parent = "vision.overlay"
    overlay = _section(vision, "overlay", parent)
    return OverlayConfig(
        # ``_zahl`` verwirft 0: ein Halte-Fenster von 0 s waere ein Overlay ohne
        # Ueberbrueckung und ein Abruf-Fenster von 0 s eines ohne Frames. Wer
        # das will, schaltet das Overlay ab, statt eine 0 zu konfigurieren.
        halte_fenster_s=_zahl(overlay, "halte_fenster_s", parent),
        fenster_s=_zahl(overlay, "fenster_s", parent),
    )


def _load_auslieferung(vision: dict) -> AuslieferungConfig:
    parent = "vision.auslieferung"
    auslieferung = _section(vision, "auslieferung", parent)
    return AuslieferungConfig(
        # ``_ganzzahl`` verwirft 0 und negative Werte: eine Grenze von 0 Zeilen
        # verweigerte jeden Lauf, auch den, der heute problemlos durchgeht.
        positionen_max_zeilen=_ganzzahl(auslieferung, "positionen_max_zeilen", parent),
    )


def _load_tracking(vision: dict) -> TrackingConfig:
    parent = "vision.tracking"
    tracking = _section(vision, "tracking", parent)
    konfidenz = _zahl(tracking, "detektion_min_konfidenz", parent)
    if konfidenz > 1.0:
        raise VisionConfigError(
            f"configs/domain.yaml: {parent}.detektion_min_konfidenz ist ein "
            "Score zwischen 0 und 1, keine Prozentzahl."
        )
    praezision = _text(tracking, "praezision", parent).lower()
    if praezision not in ("fp32", "fp16"):
        raise VisionConfigError(
            f"configs/domain.yaml: {parent}.praezision ist '{praezision}'. "
            "Erlaubt sind 'fp32' und 'fp16'."
        )
    kachelung_parent = f"{parent}.kachelung"
    kachelung = _section(tracking, "kachelung", kachelung_parent)
    return TrackingConfig(
        seed=_ganzzahl(tracking, "seed", parent, minimum=0),
        batch_frames=_ganzzahl(tracking, "batch_frames", parent),
        frame_schritt=_ganzzahl(tracking, "frame_schritt", parent),
        detektion_min_konfidenz=konfidenz,
        team_stichprobe_detektionen=_ganzzahl(tracking, "team_stichprobe_detektionen", parent),
        team_max_abstand_lab=_zahl(tracking, "team_max_abstand_lab", parent),
        rasen_pruef_radius_px=_ganzzahl(tracking, "rasen_pruef_radius_px", parent),
        kachelung=KachelungConfig(
            spalten=_ganzzahl(kachelung, "spalten", kachelung_parent),
            zeilen=_ganzzahl(kachelung, "zeilen", kachelung_parent),
            ueberlappung_px=_ganzzahl(kachelung, "ueberlappung_px", kachelung_parent, minimum=0),
        ),
        praezision=praezision,
    )


def _load_kalibrierung(vision: dict) -> KalibrierungConfig:
    parent = "vision.kalibrierung"
    kalibrierung = _section(vision, "kalibrierung", parent)
    # _zahl verlangt echt groesser als minimum, 0.0 ist hier aber gueltig
    # (keine Ueberlappung): deshalb der Bereichs-Check statt einer Untergrenze.
    ueberlappung = _zahl(kalibrierung, "segment_ueberlappung_anteil", parent, minimum=-1.0)
    if not 0.0 <= ueberlappung < 0.5:
        raise VisionConfigError(
            f"configs/domain.yaml: {parent}.segment_ueberlappung_anteil muss in "
            "[0.0, 0.5) liegen; ab 0.5 verschlucken benachbarte Segmente einander "
            "und die Mischung waere nicht mehr eindeutig."
        )
    min_korrespondenzen = _ganzzahl(kalibrierung, "min_korrespondenzen", parent)
    je_segment = _ganzzahl(kalibrierung, "min_korrespondenzen_je_segment", parent)
    if je_segment > min_korrespondenzen:
        raise VisionConfigError(
            f"configs/domain.yaml: {parent}.min_korrespondenzen_je_segment "
            f"({je_segment}) darf min_korrespondenzen ({min_korrespondenzen}) nicht "
            "ueberschreiten, sonst faende ein Lauf, der die globale Schwelle haelt, "
            "nie ein gueltiges Segment."
        )
    stauchung_parent = f"{parent}.gemessene_stauchung"
    stauchung = _section(kalibrierung, "gemessene_stauchung", stauchung_parent)
    return KalibrierungConfig(
        stichproben_frames=_ganzzahl(kalibrierung, "stichproben_frames", parent),
        min_linien_je_frame=_ganzzahl(kalibrierung, "min_linien_je_frame", parent),
        ransac_toleranz_px=_zahl(kalibrierung, "ransac_toleranz_px", parent),
        segmente=_ganzzahl(kalibrierung, "segmente", parent),
        segment_ueberlappung_anteil=ueberlappung,
        min_korrespondenzen=min_korrespondenzen,
        min_korrespondenzen_je_segment=je_segment,
        kompensation_intervall_frames=_ganzzahl(
            kalibrierung, "kompensation_intervall_frames", parent
        ),
        kompensation_max_punkte=_ganzzahl(kalibrierung, "kompensation_max_punkte", parent),
        drift_toleranz_px=_zahl(kalibrierung, "drift_toleranz_px", parent),
        # Kein _mess_wert: null ist hier kein gueltiger Wert. Der Hinweis nennt
        # entweder alle vier Zahlen samt Fundstelle oder er erscheint nicht,
        # eine Luecke darin behauptete eine Messung, die er nicht belegen kann.
        # Ein Faktor von 1,0 waere keine Stauchung, _zahl laesst ihn trotzdem
        # durch: die Messung entscheidet den Wert, nicht der Loader.
        gemessene_stauchung=StauchungConfig(
            laengs=_zahl(stauchung, "laengs", stauchung_parent),
            quer=_zahl(stauchung, "quer", stauchung_parent),
            median_m=_zahl(stauchung, "median_m", stauchung_parent),
            stichprobe=_ganzzahl(stauchung, "stichprobe", stauchung_parent),
            quelle=_text(stauchung, "quelle", stauchung_parent),
        ),
    )


def _load_aggregation(vision: dict) -> AggregationConfig:
    parent = "vision.aggregation"
    aggregation = _section(vision, "aggregation", parent)
    fenster = _ganzzahl(aggregation, "glaettung_fenster_frames", parent)
    if fenster % 2 == 0:
        raise VisionConfigError(
            f"configs/domain.yaml: {parent}.glaettung_fenster_frames ({fenster}) "
            "muss ungerade sein, sonst liegt das gleitende Fenster nicht "
            "symmetrisch um den Frame und die Positionen verschieben sich."
        )
    ordnung = _ganzzahl(aggregation, "glaettung_ordnung", parent, minimum=0)
    if ordnung > fenster - 2:
        raise VisionConfigError(
            f"configs/domain.yaml: {parent}.glaettung_ordnung ({ordnung}) muss "
            f"mindestens 2 unter glaettung_fenster_frames ({fenster}) liegen. "
            "Ab der Ordnung Fenster minus 1 legt das Polynom exakt durch alle "
            "Stuetzstellen: die Reihe kaeme unveraendert zurueck und es wuerde "
            "gar nicht geglaettet. Darueber hat der Fit keine eindeutige "
            "Loesung und entgleist."
        )
    max_geschwindigkeit = _zahl(aggregation, "max_geschwindigkeit_m_s", parent)
    sprint = _zahl(aggregation, "sprint_min_geschwindigkeit_m_s", parent)
    if sprint >= max_geschwindigkeit:
        raise VisionConfigError(
            f"configs/domain.yaml: {parent}.sprint_min_geschwindigkeit_m_s "
            f"({sprint:g}) muss unter max_geschwindigkeit_m_s "
            f"({max_geschwindigkeit:g}) liegen, sonst verwirft der Deckel genau "
            "die Schritte, die als Sprint zaehlen sollen."
        )
    return AggregationConfig(
        glaettung_fenster_frames=fenster,
        glaettung_ordnung=ordnung,
        max_geschwindigkeit_m_s=max_geschwindigkeit,
        max_beschleunigung_m_s2=_zahl(aggregation, "max_beschleunigung_m_s2", parent),
        sprint_min_geschwindigkeit_m_s=sprint,
        sprint_min_dauer_s=_zahl(aggregation, "sprint_min_dauer_s", parent),
        ballbesitz_max_abstand_m=_zahl(aggregation, "ballbesitz_max_abstand_m", parent),
        pass_min_distanz_m=_zahl(aggregation, "pass_min_distanz_m", parent),
        pass_max_dauer_s=_zahl(aggregation, "pass_max_dauer_s", parent),
        schuss_min_geschwindigkeit_m_s=_zahl(
            aggregation, "schuss_min_geschwindigkeit_m_s", parent
        ),
        schuss_max_dauer_s=_zahl(aggregation, "schuss_max_dauer_s", parent),
        tor_halbbreite_m=_zahl(aggregation, "tor_halbbreite_m", parent),
        heuristik_toleranz_s=_zahl(aggregation, "heuristik_toleranz_s", parent),
    )


def _load_heuristik_guete(vision: dict) -> HeuristikGueteConfig:
    parent = "vision.heuristik_guete"
    guete = _section(vision, "heuristik_guete", parent)
    if "quelle" not in guete:
        raise VisionConfigError(
            f"configs/domain.yaml: {parent}.quelle fehlt. Der Schluessel muss "
            "existieren, sein Wert darf null sein (noch nicht gemessen)."
        )
    quelle = guete["quelle"]
    if quelle is not None and (not isinstance(quelle, str) or not quelle.strip()):
        raise VisionConfigError(
            f"configs/domain.yaml: {parent}.quelle muss der Pfad des Berichts "
            "sein, der die Werte belegt, oder null."
        )
    return HeuristikGueteConfig(
        pass_praezision=_mess_wert(guete, "pass_praezision", parent),
        pass_recall=_mess_wert(guete, "pass_recall", parent),
        pass_stichprobe=_mess_wert(guete, "pass_stichprobe", parent),
        schuss_praezision=_mess_wert(guete, "schuss_praezision", parent),
        schuss_recall=_mess_wert(guete, "schuss_recall", parent),
        schuss_stichprobe=_mess_wert(guete, "schuss_stichprobe", parent),
        ball_praezision=_mess_wert(guete, "ball_praezision", parent),
        ball_recall=_mess_wert(guete, "ball_recall", parent),
        ball_stichprobe=_mess_wert(guete, "ball_stichprobe", parent),
        quelle=quelle.strip() if isinstance(quelle, str) else None,
    )


def _load_nachtraining(vision: dict) -> NachtrainingConfig:
    parent = "vision.nachtraining"
    nach = _section(vision, "nachtraining", parent)
    # Kein _mess_wert: null ist hier kein gueltiger Wert. Jeder Schluessel ist
    # Pflicht, sonst liefe das Training auf einem geratenen Parameter.
    zoom_min = _zahl(nach, "augment_zoom_min", parent)
    zoom_max = _zahl(nach, "augment_zoom_max", parent)
    if zoom_min >= zoom_max:
        raise VisionConfigError(
            f"configs/domain.yaml: {parent}.augment_zoom_min ({zoom_min:g}) muss "
            f"unter augment_zoom_max ({zoom_max:g}) liegen. Vertauscht zoege die "
            "Gleichverteilung aus einem leeren Intervall und die Skalen-"
            "Augmentation liefe still gar nicht."
        )
    flaeche_min = _ganzzahl(nach, "blob_min_flaeche_px", parent)
    flaeche_max = _ganzzahl(nach, "blob_max_flaeche_px", parent)
    if flaeche_min >= flaeche_max:
        raise VisionConfigError(
            f"configs/domain.yaml: {parent}.blob_min_flaeche_px ({flaeche_min}) "
            f"muss unter blob_max_flaeche_px ({flaeche_max}) liegen. Vertauscht "
            "verwirft die Blob-Suche jeden Kandidaten und der Zweig, der den "
            "Recall-Gewinn tragen soll, liefert still null Labels."
        )
    form_min = _zahl(nach, "blob_min_hoehe_breite", parent)
    form_max = _zahl(nach, "blob_max_hoehe_breite", parent)
    if form_min >= form_max:
        raise VisionConfigError(
            f"configs/domain.yaml: {parent}.blob_min_hoehe_breite ({form_min:g}) "
            f"muss unter blob_max_hoehe_breite ({form_max:g}) liegen. Vertauscht "
            "faellt jeder Blob durch die Form-Pruefung, ohne dass es auffiele."
        )
    validierung = _zahl(nach, "validierungs_anteil", parent)
    if not 0.0 < validierung < 1.0:
        raise VisionConfigError(
            f"configs/domain.yaml: {parent}.validierungs_anteil ({validierung:g}) "
            "muss zwischen 0 und 1 liegen (ausschliesslich). Bei 0 gaebe es "
            "keine Validierung und damit keinen Stand, gegen den die Epochen "
            "verglichen werden, bei 1 gaebe es kein Training."
        )
    return NachtrainingConfig(
        label_min_konfidenz=_zahl(nach, "label_min_konfidenz", parent),
        label_frame_schritt=_ganzzahl(nach, "label_frame_schritt", parent),
        blob_min_flaeche_px=flaeche_min,
        blob_max_flaeche_px=flaeche_max,
        blob_min_hoehe_breite=form_min,
        blob_max_hoehe_breite=form_max,
        blob_max_iou_mit_detektion=_zahl(nach, "blob_max_iou_mit_detektion", parent),
        augment_zoom_min=zoom_min,
        augment_zoom_max=zoom_max,
        augment_spiegeln_anteil=_zahl(nach, "augment_spiegeln_anteil", parent),
        epochen=_ganzzahl(nach, "epochen", parent),
        batch_kacheln=_ganzzahl(nach, "batch_kacheln", parent),
        lernrate=_zahl(nach, "lernrate", parent),
        gewichtsverfall=_zahl(nach, "gewichtsverfall", parent),
        validierungs_anteil=validierung,
        gate_precision_min=_zahl(nach, "gate_precision_min", parent),
        gate_recall_min=_zahl(nach, "gate_recall_min", parent),
    )


def _load_ball_sonde(vision: dict) -> BallSondeConfig:
    parent = "vision.ball_sonde"
    sonde = _section(vision, "ball_sonde", parent)
    # Ein Verhaeltnis von 1 oder weniger verwirft per Konstruktion jeden Blob:
    # die laengere Seite ist nie kuerzer als die kuerzere.
    seitenverhaeltnis = _zahl(sonde, "max_seitenverhaeltnis", parent, minimum=1.0)
    flaeche_min = _ganzzahl(sonde, "min_flaeche_px", parent, minimum=1)
    flaeche_max = _ganzzahl(sonde, "max_flaeche_px", parent, minimum=1)
    if flaeche_max <= flaeche_min:
        raise VisionConfigError(
            f"configs/domain.yaml: {parent}.max_flaeche_px ({flaeche_max}) muss "
            f"ueber min_flaeche_px ({flaeche_min}) liegen. Vertauscht oder gleich "
            "bleibt hoechstens eine einzige Flaeche uebrig, und die Sonde findet "
            "per Konstruktion so gut wie nichts, ohne dass es irgendwo gemeldet "
            "wuerde."
        )
    return BallSondeConfig(
        abtast_fps=_zahl(sonde, "abtast_fps", parent),
        hintergrund_historie_frames=_ganzzahl(
            sonde, "hintergrund_historie_frames", parent, minimum=1
        ),
        hintergrund_varianz_schwelle=_zahl(sonde, "hintergrund_varianz_schwelle", parent),
        min_flaeche_px=flaeche_min,
        max_flaeche_px=flaeche_max,
        max_seitenverhaeltnis=seitenverhaeltnis,
        treffer_radius_px=_ganzzahl(sonde, "treffer_radius_px", parent, minimum=1),
    )


def _load_formatspanne(vision: dict) -> FormatspanneConfig:
    parent = "vision.formatspanne"
    spanne = _section(vision, "formatspanne", parent)
    # ``_zahl`` verwirft 0 und negative Werte: ein Klipp von 0 s liest keinen
    # Frame, und ein Kurz-Abschnitt von 0 s liesse den Anteil sehr kurzer
    # Abschnitte per Konstruktion auf 0 fallen. Beides waere eine Sonde, die
    # etwas berichtet, das sie nie gemessen hat.
    return FormatspanneConfig(
        # start_s darf nicht 0 sein: der Anfang einer Halbzeit zeigt Anpfiff,
        # Aufstellung und Kameraschwenk statt laufendem Spiel. Der Wert ist am
        # Protokoll der 10-Venue-Sichtpruefung verankert, siehe domain.yaml.
        start_s=_zahl(spanne, "start_s", parent),
        klipp_s=_zahl(spanne, "klipp_s", parent),
        kurz_abschnitt_s=_zahl(spanne, "kurz_abschnitt_s", parent),
        klippe_je_format=_ganzzahl(spanne, "klippe_je_format", parent, minimum=1),
    )


def load_vision_config() -> VisionConfig:
    """Laedt die vision-Sektion; jeder fehlende Wert ist ein harter Fehler.

    Keine stillschweigenden Defaults: die Grenzen dieses Loaders sind die
    einzige Schranke des Upload-Endpoints.
    """
    path = get_configs_dir() / "domain.yaml"
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise VisionConfigError(
            f"configs/domain.yaml fehlt oder ist nicht lesbar ({path}): {exc}"
        ) from exc
    try:
        data = yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        raise VisionConfigError(f"configs/domain.yaml ist kein gueltiges YAML: {exc}") from exc

    vision = _section(data, "vision", "vision")
    upload = _section(vision, "upload", "vision.upload")
    preflight = _section(vision, "preflight", "vision.preflight")

    formate_raw = upload.get("formate")
    if not isinstance(formate_raw, list) or not formate_raw:
        raise VisionConfigError(
            "configs/domain.yaml: vision.upload.formate muss eine nicht-leere Liste sein."
        )
    formate = []
    for eintrag in formate_raw:
        if not isinstance(eintrag, str) or not eintrag.strip():
            raise VisionConfigError(
                "configs/domain.yaml: vision.upload.formate darf nur nicht-leere "
                "Endungen ohne Punkt enthalten, z. B. [mp4, mov]."
            )
        formate.append(eintrag.strip().lower().lstrip("."))

    stichproben_frames = _ganzzahl(preflight, "stichproben_frames", "vision.preflight")
    min_frames = _ganzzahl(preflight, "min_frames_mit_feldlinien", "vision.preflight")
    if min_frames > stichproben_frames:
        raise VisionConfigError(
            "configs/domain.yaml: vision.preflight.min_frames_mit_feldlinien "
            f"({min_frames}) darf stichproben_frames ({stichproben_frames}) nicht "
            "ueberschreiten, sonst waere kein Video jemals geeignet."
        )
    return VisionConfig(
        formate=tuple(formate),
        max_groesse_gb=_zahl(upload, "max_groesse_gb", "vision.upload"),
        max_laenge_minuten=_zahl(upload, "max_laenge_minuten", "vision.upload"),
        stichproben_frames=stichproben_frames,
        min_feldlinien=_ganzzahl(preflight, "min_feldlinien", "vision.preflight"),
        min_frames_mit_feldlinien=min_frames,
        homographie_min_treffer=_ganzzahl(
            preflight, "homographie_min_treffer", "vision.preflight"
        ),
        homographie_reprojektionsfehler_max_meter=_zahl(
            preflight, "homographie_reprojektionsfehler_max_meter", "vision.preflight"
        ),
        ffprobe_timeout_s=_zahl(preflight, "ffprobe_timeout_s", "vision.preflight"),
        auswahl_gate=_load_auswahl_gate(vision),
        qualitaet=_load_qualitaet(vision),
        overlay=_load_overlay(vision),
        auslieferung=_load_auslieferung(vision),
        tracking=_load_tracking(vision),
        kalibrierung=_load_kalibrierung(vision),
        aggregation=_load_aggregation(vision),
        heuristik_guete=_load_heuristik_guete(vision),
        nachtraining=_load_nachtraining(vision),
        ball_sonde=_load_ball_sonde(vision),
        formatspanne=_load_formatspanne(vision),
    )


def new_analyse_id(now: datetime | None = None) -> str:
    """``<UTC-Timestamp>Z_<kurzer Zufall>``: sortierbar und kollisionsarm."""
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    return f"{stamp}_{os.urandom(3).hex()}"


def cv_dir(data_dir: Path) -> Path:
    return data_dir / CV_DIRNAME


def analyse_dir(data_dir: Path, analyse_id: str) -> Path:
    """Verzeichnis einer Analyse. Das ID-Muster ist zugleich der Pfad-Guard."""
    if not isinstance(analyse_id, str) or not ANALYSE_ID_PATTERN.match(analyse_id):
        raise VisionConfigError(
            f"Ungueltige Analyse-ID '{analyse_id}': erwartet wird das Muster "
            "<UTC-Timestamp>Z_<hex>, z. B. 20260719T221530Z_a3f9c1 (keine Pfade)."
        )
    return cv_dir(data_dir) / analyse_id


def befund_path(data_dir: Path, analyse_id: str) -> Path:
    return analyse_dir(data_dir, analyse_id) / PREFLIGHT_DIRNAME / BEFUND_FILENAME


def input_video_path(data_dir: Path, analyse_id: str) -> Path | None:
    """Die hochgeladene Videodatei, ``None`` wenn unter ``input/`` keine liegt.

    Erste regulaere Datei in sortierter Reihenfolge, dieselbe Regel wie im
    Preflight. Die Endung wird gesucht und nicht abgeleitet: sie entstand beim
    Upload aus der Allowlist und lebt seitdem nur im Dateinamen. Der Nutzer-Store
    traegt ``dateiname`` (angreiferkontrolliert, Story 8.1 E-6) und
    ``container_format`` (der ffprobe-format_name), keins von beiden ist die
    Endung auf der Platte. Der ID-Guard von ``analyse_dir`` wirft vorher.
    """
    eingang = analyse_dir(data_dir, analyse_id) / INPUT_DIRNAME
    if not eingang.is_dir():
        return None
    dateien = sorted(p for p in eingang.iterdir() if p.is_file())
    return dateien[0] if dateien else None


def models_dir(data_dir: Path) -> Path:
    return data_dir / MODELS_DIRNAME


def modell_pfad(data_dir: Path, repo_id: str) -> Path:
    """Ablage eines Hugging-Face-Repos: der Slug ersetzt nur den Namens-Slash.

    Genau eine Stelle fuer die Slug-Regel: ``cv-modelle-holen`` schreibt
    hierhin, der Tracking-Job liest von hier. Zwei Schreibweisen waeren ein
    Modell, das der Job nie findet.
    """
    return models_dir(data_dir) / repo_id.replace("/", "--")
