"""Güte-Lauf des schussbasierten Fallback-Momentums (Story 10.3).

Misst, wie gut das schussbasierte Gefahren-Momentum (game_events.
compute_shot_momentum) den Sofascore-Quell-Graph nachbildet — auf genau den
Spielen, die BEIDES im Bestand haben (Quell-Graph in stats.game_momentum plus
Schuesse in stats.game_shot). Temporaler Split mit festem Seed: die aeltesten
Spiele sind Train, die juengsten der Holdout-Anteil (NFR-4). Die Kennzahlen
(Spearman, Pearson, Vorzeichen-Uebereinstimmung, Lag-Maximum) landen je Split in
stats.momentum_calibration.

Der Report DOKUMENTIERT nur die Güte der Datenbasis-Zeile, er schaltet die
Primaerquelle NIE um: die Entscheidung Graph-vor-Schuss ist eine
Produktentscheidung, keine Metrik-Frage. Netzfrei (liest nur die Staging-DB).
"""

from __future__ import annotations

import json
import logging
import math
from pathlib import Path
from typing import Any

import duckdb

from . import SnapshotError
from .game_events import DATENBASIS_GRAPH
from .momentum_calibration_helpers import (  # noqa: F401 — re-export fuer Tests
    pearson,
    spearman,
    vorzeichen_uebereinstimmung,
)

log = logging.getLogger("squadvector.snapshot")

SPLIT_TRAIN = "train"
SPLIT_HOLDOUT = "holdout"

# Maximaler Versatz (in Minuten) fuer das Lag-Maximum der Kreuzkorrelation.
_MAX_LAG = 5


def _bester_lag(graph: dict[int, float], schuss: dict[int, float]) -> tuple[int, float]:
    """Lag (Minuten), bei dem die Pearson-Korrelation maximal ist, plus Wert.

    Positives Lag heisst: die Schuss-Reihe eilt dem Graphen voraus (der Graph
    reagiert spaeter). Ohne verwertbare Ueberlappung (-)-> (0, nan).
    """
    bestes_lag = 0
    bester_wert = float("nan")
    for lag in range(-_MAX_LAG, _MAX_LAG + 1):
        xs: list[float] = []
        ys: list[float] = []
        for minute, g in graph.items():
            s = schuss.get(minute + lag)
            if s is not None:
                xs.append(g)
                ys.append(s)
        r = pearson(xs, ys)
        if not math.isnan(r) and (math.isnan(bester_wert) or r > bester_wert):
            bester_wert = r
            bestes_lag = lag
    return bestes_lag, bester_wert


def _graph_reihe(rows: list[tuple[float, float]]) -> dict[int, float]:
    """Graph-Reihe auf ganze Minuten runden (erste gewinnt) fuer die Alignment."""
    reihe: dict[int, float] = {}
    for minute, wert in rows:
        m = int(round(float(minute)))
        reihe.setdefault(m, float(wert))
    return reihe


def _spiel_metriken(
    graph_reihe: dict[int, float], schuss_reihe: list[tuple[float, float]]
) -> dict[str, float] | None:
    """Kennzahlen eines Spiels aus Graph- und Schuss-Reihe; None ohne Ueberlappung."""
    schuss = {int(round(minute)): wert for minute, wert in schuss_reihe}
    gemeinsame = sorted(set(graph_reihe) & set(schuss))
    if len(gemeinsame) < 2:
        return None
    xs = [graph_reihe[m] for m in gemeinsame]
    ys = [schuss[m] for m in gemeinsame]
    lag, _ = _bester_lag(graph_reihe, schuss)
    return {
        "pearson": pearson(xs, ys),
        "spearman": spearman(xs, ys),
        "vorzeichen": vorzeichen_uebereinstimmung(xs, ys),
        "lag": float(lag),
    }


def _mittel(werte: list[float]) -> float | None:
    gueltig = [w for w in werte if not math.isnan(w)]
    return sum(gueltig) / len(gueltig) if gueltig else None


def run_momentum_calibration_step(
    db_path: Path,
    *,
    momentum_config: dict[str, Any],
    spalten_klassen: dict[str, Any],
) -> dict[str, Any]:
    """Schreibt stats.momentum_calibration; wechselt die Primaerquelle NIE.

    Liest die Spiele mit BEIDEM (Quell-Graph plus Schuesse), teilt sie temporal
    (fester Seed aus momentum.kalibrierung), bewertet Train und Holdout getrennt.
    Ein Spiel ohne Graph ODER ohne Schuesse zaehlt nicht mit. Fehlt eine der
    Tabellen (Alt-Snapshot), bleibt der Report leer statt zu brechen.
    """
    from .game_events import compute_shot_momentum

    kal = momentum_config["kalibrierung"]
    seed = int(kal["seed"])
    holdout_anteil = float(kal["holdout_anteil"])
    ohne_xg = {int(s) for s in (spalten_klassen or {}).get("ohne_xg_saisons", [])}
    gewichte = momentum_config["gewichte"]
    momentum_params = dict(
        halbwertszeit_minuten=float(momentum_config["halbwertszeit_minuten"]),
        glaettung_minuten=int(momentum_config["glaettung_minuten"]),
        skala=float(momentum_config["skala"]),
        schuss_basis=float(gewichte["schuss_basis"]),
        xg_gewicht=float(gewichte["xg"]),
        rote_karte_shift=float(gewichte["rote_karte_shift"]),
        rote_karte_aktiv=bool(gewichte["rote_karte_aktiv"]),
    )
    parametersatz = json.dumps(
        {"seed": seed, "holdout_anteil": holdout_anteil, **momentum_params},
        ensure_ascii=False,
        sort_keys=True,
    )

    try:
        con = duckdb.connect(str(db_path))
    except duckdb.Error as exc:
        raise SnapshotError(
            f"Momentum-Kalibrierung: Staging-DB {db_path} laesst sich nicht "
            f"oeffnen: {exc}"
        ) from exc
    try:
        _create_table(con)
        summary: dict[str, Any] = {"spiele": 0, "train": 0, "holdout": 0}
        # Spiele mit Quell-Graph UND Schuessen, temporal sortierbar (Datum).
        try:
            kandidaten = con.execute(
                """
                SELECT DISTINCT m.game_id, g.date
                FROM stats.game_momentum m
                JOIN core.game g ON g.game_id = m.game_id
                WHERE m.datenbasis = ?
                  AND EXISTS (SELECT 1 FROM stats.game_shot s
                              WHERE s.game_id = m.game_id)
                ORDER BY g.date NULLS LAST, m.game_id
                """,
                [DATENBASIS_GRAPH],
            ).fetchall()
        except duckdb.Error:
            # Alt-Snapshot ohne eine der Tabellen: leerer Report statt Bruch.
            kandidaten = []

        spiele: list[int] = [int(row[0]) for row in kandidaten]
        summary["spiele"] = len(spiele)
        if not spiele:
            con.execute("DELETE FROM stats.momentum_calibration")
            log.info(
                "Momentum-Kalibrierung: kein Spiel mit Quell-Graph UND Schuessen "
                "im Bestand — Report bleibt leer (Primaerquelle unveraendert)."
            )
            return summary

        # Temporaler Split: die juengsten holdout_anteil sind Holdout, der Rest
        # Train. Der Split ist REIN TEMPORAL — es wird kein RNG geseedet. Der
        # konfigurierte Seed steht bewusst nur im Parametersatz (Provenienz) und
        # ist fuer die Reproduzierbarkeit kuenftiger Zufallsanteile reserviert
        # (z. B. ein spaeterer stratifizierter Split); heute steuert er nichts.
        n_holdout = max(1, int(round(len(spiele) * holdout_anteil)))
        holdout_ids = set(spiele[len(spiele) - n_holdout :])
        train_ids = set(spiele) - holdout_ids

        metriken: dict[str, list[dict[str, float]]] = {SPLIT_TRAIN: [], SPLIT_HOLDOUT: []}
        for gid in spiele:
            graph_rows = con.execute(
                "SELECT minute, wert FROM stats.game_momentum "
                "WHERE game_id = ? AND datenbasis = ? ORDER BY minute",
                [gid, DATENBASIS_GRAPH],
            ).fetchall()
            graph = _graph_reihe([(r[0], r[1]) for r in graph_rows])
            season_row = con.execute(
                "SELECT season FROM core.game WHERE game_id = ?", [gid]
            ).fetchone()
            season = season_row[0] if season_row else None
            ist_xg = season is not None and int(season) not in ohne_xg
            impulse = _spiel_impulse(con, gid, ist_xg=ist_xg)
            reihe = compute_shot_momentum(
                impulse, _rote_karten(con, gid), **momentum_params
            )
            werte = _spiel_metriken(graph, reihe)
            if werte is None:
                continue
            split = SPLIT_HOLDOUT if gid in holdout_ids else SPLIT_TRAIN
            metriken[split].append(werte)

        rows: list[list[Any]] = []
        for split, ids in ((SPLIT_TRAIN, train_ids), (SPLIT_HOLDOUT, holdout_ids)):
            werte = metriken[split]
            summary[split] = len(werte)
            rows.append(
                [
                    split,
                    len(werte),
                    _mittel([w["spearman"] for w in werte]),
                    _mittel([w["pearson"] for w in werte]),
                    _mittel([w["vorzeichen"] for w in werte]),
                    _mittel([w["lag"] for w in werte]),
                    parametersatz,
                ]
            )
        con.execute("DELETE FROM stats.momentum_calibration")
        con.executemany(
            "INSERT INTO stats.momentum_calibration VALUES (?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
        log.info(
            "Momentum-Kalibrierung: %d Spiel(e) mit Graph UND Schuessen "
            "(%d Train, %d Holdout) — Report geschrieben, Primaerquelle bleibt "
            "der Quell-Graph.",
            summary["spiele"],
            summary["train"],
            summary["holdout"],
        )
        return summary
    except duckdb.Error as exc:
        raise SnapshotError(f"Momentum-Kalibrierung: Staging-DB-Fehler: {exc}") from exc
    finally:
        con.close()


def _spiel_impulse(
    con: duckdb.DuckDBPyConnection, game_id: int, *, ist_xg: bool
) -> list[tuple[float, bool, float | None]]:
    """(flache Minute, heim, xg) je Schuss mit bekannter Seite und Minute."""
    rows = con.execute(
        "SELECT minute, minute_added, sekunde, heim, xg FROM stats.game_shot "
        "WHERE game_id = ? AND heim IS NOT NULL AND minute IS NOT NULL",
        [game_id],
    ).fetchall()
    impulse: list[tuple[float, bool, float | None]] = []
    for minute, added, sekunde, heim, xg in rows:
        t = float(minute) + float(added or 0) + (float(sekunde) / 60.0 if sekunde else 0.0)
        impulse.append((t, bool(heim), None if not ist_xg else (None if xg is None else float(xg))))
    return impulse


def _rote_karten(con: duckdb.DuckDBPyConnection, game_id: int) -> list[tuple[float, bool]]:
    from .game_events import KARTE_GELBROT, KARTE_ROT

    try:
        rows = con.execute(
            "SELECT minute, minute_added, heim FROM stats.game_event "
            "WHERE game_id = ? AND typ = 'karte' AND karten_typ IN (?, ?) "
            "AND heim IS NOT NULL AND minute IS NOT NULL",
            [game_id, KARTE_ROT, KARTE_GELBROT],
        ).fetchall()
    except duckdb.Error:
        return []
    return [(float(m) + float(a or 0), bool(h)) for m, a, h in rows]


def _create_table(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        "CREATE TABLE IF NOT EXISTS stats.momentum_calibration ("
        "split VARCHAR, spielzahl BIGINT, spearman DOUBLE, pearson DOUBLE, "
        "vorzeichen_uebereinstimmung DOUBLE, lag_maximum DOUBLE, "
        "parametersatz VARCHAR)"
    )


__all__ = ["run_momentum_calibration_step"]
