"""Positionen-Ableitung (Story 8.3B) plus Fassade der Kennzahlen-Aggregation.

``positionen()`` ist der einzige cv2-Nutzer (ueber ``kalibrierung`` und
``kamerabewegung``) und bleibt deshalb hier in der Pipeline. Die puren
Aggregations-Funktionen (Track- und Team-Kennzahlen, Ereignis-Heuristik,
Angriffsrichtung) sind nach ``squadvector_core.vision_aggregation`` gewandert,
damit die API sie bei der On-Demand-Re-Aggregation einer Team-Korrektur (Story
8.5) ohne den cv2/torch-Stack aufrufen kann. Sie werden hier re-exportiert,
damit ``tracking.py``, ``heuristik_gate.py`` und die Pipeline-Tests unveraendert
weiter ueber dieses Modul importieren.

``numpy`` und ``polars`` kommen als Parameter herein (AD-6).
"""

from __future__ import annotations

from squadvector_core.vision import VisionConfig
from squadvector_core.vision_aggregation import (  # noqa: F401 (Fassade, re-exportiert)
    KLASSE_BALL,
    KLASSE_SPIELER,
    OHNE_BALL_HINWEIS,
    POSITIONEN_SPALTEN,
    TRACK_KENNZAHLEN_SPALTEN,
    _baelle_je_frame,
    _besitz,
    _episoden,
    _glaette,
    _kennzahlen_schema,
    _pass_ereignisse,
    _schuss_ereignisse,
    _sprints,
    _team_zum_zeitpunkt,
    _trifft_tor,
    _zaehle_pro_team,
    angriffsrichtung,
    erkenne_ereignisse,
    team_kennzahlen,
    track_kennzahlen,
)

from .kalibrierung import projiziere
from .kamerabewegung import kompensiere


def _positions_schema(pl) -> dict:
    return {
        "frame": pl.Int64,
        "zeit_s": pl.Float64,
        "track_id": pl.Int64,
        "klasse": pl.Utf8,
        "team": pl.Utf8,
        "x_m": pl.Float64,
        "y_m": pl.Float64,
        "angriffsrichtung": pl.Utf8,
    }


# --- Positionen -------------------------------------------------------------


def positionen(tracks, kalibrierung: dict, drift_tabelle, config: VisionConfig, np, pl):
    """Track-Zeilen -> Positionen in Metern im kanonischen Pitch-Frame.

    Fusspunkt der Box ist ``(bbox_x + bbox_w/2, bbox_y + bbox_h)``: die
    Standflaeche, nicht der Mittelpunkt. Darauf wirkt erst die
    Kamerabewegungs-Kompensation, dann die Homographie.

    ``config`` steht in der Signatur, damit Job, Gate und Tests dieselbe
    Aufruf-Form benutzen; die Aggregations-Schwellen greifen erst in
    ``track_kennzahlen`` und ``team_kennzahlen``.
    """
    if tracks.height == 0:
        return pl.DataFrame(schema=_positions_schema(pl))
    fuss = np.column_stack(
        (
            (tracks["bbox_x"] + tracks["bbox_w"] / 2.0).to_numpy(),
            (tracks["bbox_y"] + tracks["bbox_h"]).to_numpy(),
        )
    )
    meter = projiziere(
        kompensiere(fuss, tracks["frame"].to_numpy(), drift_tabelle, np),
        kalibrierung,
        np,
    )
    # Ein Fusspunkt nahe dem projektiven Horizont (w ~ 0, bei sehr fernen
    # Spielern im 3840er-Panorama) projiziert auf NaN; das Klemmen in
    # ``projiziere`` laesst NaN unberuehrt. Eine NaN-Position ist keine
    # messbare Position: die Zeile faellt raus (nicht auf 0, AR-11), sonst
    # zoege sie in ``_glaette`` per cumsum die ganze Distanz eines Tracks auf
    # 0 und verletzte den Pitch-Frame-Vertrag (AR-14).
    endlich = np.isfinite(meter[:, 0]) & np.isfinite(meter[:, 1])
    if not endlich.all():
        tracks = tracks.filter(pl.Series(endlich))
        meter = meter[endlich]
    if tracks.height == 0:
        return pl.DataFrame(schema=_positions_schema(pl))
    frame = tracks.select("frame", "zeit_s", "track_id", "klasse", "team").with_columns(
        pl.Series("x_m", meter[:, 0], dtype=pl.Float64),
        pl.Series("y_m", meter[:, 1], dtype=pl.Float64),
    )
    richtungen = angriffsrichtung(frame, pl)
    return frame.with_columns(
        pl.Series(
            "angriffsrichtung",
            [richtungen.get(team) for team in frame["team"].to_list()],
            dtype=pl.Utf8,
        )
    ).select(POSITIONEN_SPALTEN)
