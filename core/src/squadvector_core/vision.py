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
