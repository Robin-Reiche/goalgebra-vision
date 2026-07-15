"""Schussdaten und schussbasiertes Fallback-Momentum (Story 10.3).

Eine neue Phase holt ``event/{id}/shotmap`` ueber den in Story 10.1 gehaerteten
``_SofascoreClient`` und den geteilten ``EventResolver`` (die event-id ist
bereits aufgeloest, hier wird NICHT neu gefuzzt) und schreibt je Schuss eine
Zeile nach ``stats.game_shot``: xg (R3, Zero-vs-NULL-Vertrag aus 10.2), xgot,
Minute plus Sekunde, Situation, Koerperteil, Ergebnis, kanonische player_id
(ueber die Spieler-Bruecke aus 10.2 — der bereits gebrueckte
``stats.player_match_stats``-Join, sonst die reep-Bruecke), Heim-Auswaerts-Flag
und Herkunft je Zeile (AR-15).

Pitch-Koordinaten (AR-14): die Schuss-Position (playerCoordinates) wird
AUSSCHLIESSLICH hier beim Ingest in das kanonische Pitch-System 105 x 68
umgerechnet (dieselbe Konvention wie lineups.py: Ursprung unten links, Heim
greift nach rechts an Richtung 105, Auswaerts gespiegelt, Angriffsrichtung als
eigenes Feld). Die goalMouthCoordinates liegen dagegen NICHT im Pitch-Raum,
sondern im Torrahmen (y ueber die Torbreite, z die Hoehe): sie bleiben als
native 0..100-Rohwerte (tor_y, tor_z) erhalten und werden nie durch den
Pitch-Transform gejagt (das waere semantisch falsch verortet). Die
Quell-Konvention verlaesst die Pipeline nie.

Momentum-Fallback: nachdem die Schuesse stehen, bekommt JEDES gemappte Spiel
OHNE Quell-Graph (kein Eintrag in stats.game_momentum aus der Events-Phase),
aber MIT Schuessen ein schussbasiertes Gefahren-Momentum (game_events.
compute_shot_momentum) angehaengt — Datenbasis schuss_xg in xG-Saisons,
schuss_zahl in xG-freien. So faellt die Quellwahl im Build (AR-8): sofascore_graph
vor schuss_xg vor schuss_zahl. Kein stiller Rueckfall auf die geloeschte
Event-Formel.
"""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import duckdb
import polars as pl

from ..inventory.throttle import Throttle
from . import SnapshotError
from .game_events import (
    DATENBASIS_SCHUSS_XG,
    DATENBASIS_SCHUSS_ZAHL,
    KARTE_GELBROT,
    KARTE_ROT,
    compute_shot_momentum,
)
from .lineups import (
    ANGRIFF_LINKS,
    ANGRIFF_RECHTS,
    PITCH_BREITE,
    PITCH_LAENGE,
)
from .match_stats import (
    ABORT_STATUS_DEFAULT,
    MAX_FEHLER_SERIE_DEFAULT,
    MIN_INTERVAL_S,
    SOFASCORE_API,
    QuellenSperre,
    SofascoreClient,
    default_fetch_json,
    is_valid_shotmap,
    sperre_bilanz,
)
from .player_stats import DATENBASIS_MIT_XG, DATENBASIS_OHNE_XG
from .zuordnung import EventResolver

log = logging.getLogger("squadvector.snapshot")

QUELLE = "sofascore"
ENDPUNKT = "shotmap"

# game_shot.datenbasis traegt das R3-Vokabular mit-xg/ohne-xg (Zero-vs-NULL je
# Saison, gemeinsam mit player_stats.py). Das ist ein ANDERES Vokabular als
# stats.game_momentum.datenbasis (sofascore_graph/schuss_xg/schuss_zahl, aus
# game_events.py): zwei Bedeutungen unter demselben Spaltennamen, je Tabelle
# getrennt — nie ueber Tabellen hinweg joinen (siehe CREATE-Kommentare).

# Quell-Konvention der Sofascore-shotmap (Katalog Z. 1383ff, code-/community-
# verifiziert, NICHT live geprobt): playerCoordinates als {x, y, z} auf einer
# 0..100-Skala, x entlang der Laenge Richtung angegriffenes Tor (x nahe der
# Skala = tornah), y ueber die Breite; z ist die Hoehe und wird fuer die
# 2D-Pitch-Position nicht uebernommen. Alle Schuesse sind quellseitig auf EIN
# angegriffenes Tor normalisiert (kein per-Schuss-Richtungsfeld). Die
# goalMouthCoordinates {x, y, z} liegen im Torrahmen, nicht im Pitch: y ist die
# Position ueber die Torbreite, z die Hoehe — beide werden als native
# 0..100-Rohwerte (tor_y, tor_z) gespeichert, ohne Pitch-Transform. ANNAHME,
# klar markiert und testbar: laesst ein echter Payload eine andere Skala
# erkennen, wird ausschliesslich SHOTMAP_QUELL_SKALA geaendert. Werte ausserhalb
# [0, Skala] (plus kleine Toleranz) verletzen die Annahme fuer die Pitch-Position
# und werden zu x/y NULL (unbekannt, nie geraten) — so bleibt eine falsche Skala
# sichtbar statt still verzerrt.
SHOTMAP_QUELL_SKALA = 100.0
_SKALA_TOLERANZ = 1.0


def _as_count(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if not number.is_integer() or number < 0:
        return None
    return int(number)


def _as_number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _koordinate(block: Any) -> tuple[float | None, float | None]:
    """(x, y) aus einem Quell-Koordinaten-Dict; sonst (None, None)."""
    if not isinstance(block, dict):
        return None, None
    return _as_number(block.get("x")), _as_number(block.get("y"))


def _tor_mund(block: Any) -> tuple[float | None, float | None]:
    """(tor_y, tor_z) aus goalMouthCoordinates in nativer 0..100-Skala.

    tor_y ist die Position ueber die Torbreite, tor_z die Hoehe im Torrahmen —
    KEIN Pitch-Raum, deshalb kein Pitch-Transform (das waere semantisch falsch
    verortet). Die Rohwerte bleiben, bis Epic 3 sie im Torrahmen zeichnet.
    """
    if not isinstance(block, dict):
        return None, None
    return _as_number(block.get("y")), _as_number(block.get("z"))


def shot_pitch_koordinaten(
    x_src: float | None, y_src: float | None, *, heim: bool | None
) -> tuple[float | None, float | None]:
    """Quell-Koordinate (0..Skala) ins kanonische Pitch-System (105 x 68).

    Heim greift nach rechts an (x Richtung 105, direkte Skalierung), Auswaerts
    gespiegelt (x Richtung 0, wie lineups.py). Unbekannte Seite oder Werte
    ausserhalb der Quell-Skala -> (None, None): nie an erfundener Position.
    """
    if heim is None or x_src is None or y_src is None:
        return None, None
    if not (-_SKALA_TOLERANZ <= x_src <= SHOTMAP_QUELL_SKALA + _SKALA_TOLERANZ):
        return None, None
    if not (-_SKALA_TOLERANZ <= y_src <= SHOTMAP_QUELL_SKALA + _SKALA_TOLERANZ):
        return None, None
    x = x_src / SHOTMAP_QUELL_SKALA * PITCH_LAENGE
    y = y_src / SHOTMAP_QUELL_SKALA * PITCH_BREITE
    if not heim:
        x = PITCH_LAENGE - x
        y = PITCH_BREITE - y
    x = min(max(x, 0.0), PITCH_LAENGE)
    y = min(max(y, 0.0), PITCH_BREITE)
    return round(x, 2), round(y, 2)


def _shot_zeit(shot: dict[str, Any]) -> tuple[int | None, int | None, int | None]:
    """(minute, minute_added, sekunde) eines Schusses (Katalog: time/addedTime/
    timeSeconds). Die Minute kommt aus ``time`` (verlaesslich die Spielminute).
    Die Sekunde stammt aus dem UNABHAENGIGEN ``timeSeconds`` und wird nur
    uebernommen, wenn beide Felder konsistent sind (timeSeconds // 60 gleich der
    flachen Minute inklusive Zusatz): sonst NULL, nie ein gemischter Zeitpunkt
    aus zwei widerspruechlichen Quellen (nie geraten)."""
    minute = _as_count(shot.get("time"))
    added = _as_count(shot.get("addedTime"))
    if added is not None and added < 1:
        added = None  # 0/negativ heisst keine Zusatzminute, nie 0
    ts = _as_count(shot.get("timeSeconds"))
    sekunde = None
    if ts is not None and minute is not None and ts // 60 == minute + (added or 0):
        sekunde = ts % 60
    return minute, added, sekunde


def _shot_minute_float(minute: int | None, added: int | None, sekunde: int | None) -> float | None:
    """Flache Spielminute inklusive Zusatz und Sekunde fuer die Momentum-Achse."""
    if minute is None:
        return None
    return float(minute) + float(added or 0) + (float(sekunde) / 60.0 if sekunde else 0.0)


def _reep_map(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Sofascore-Spieler-ID -> kanonische player_id aus core.source_map_player."""
    try:
        rows = con.execute(
            "SELECT source_entity_id, canonical_id FROM core.source_map_player "
            "WHERE source = 'sofascore' AND canonical_id IS NOT NULL "
            "AND status IN ('auto', 'manual')"
        ).fetchall()
    except duckdb.Error:
        return {}
    return {str(row[0]): int(row[1]) for row in rows}


def _spiel_bruecke(con: duckdb.DuckDBPyConnection, game_id: int) -> dict[str, int]:
    """Sofascore-Spieler-ID -> kanonische player_id fuer dieses Spiel.

    Nutzt die schon in Story 10.2 deterministisch gebrueckte
    stats.player_match_stats (reep plus Trikotnummer), keine zweite Bruecke.
    """
    try:
        rows = con.execute(
            "SELECT sofascore_player_id, player_id FROM stats.player_match_stats "
            "WHERE game_id = ? AND sofascore_player_id IS NOT NULL "
            "AND player_id IS NOT NULL",
            [game_id],
        ).fetchall()
    except duckdb.Error:
        return {}
    return {str(row[0]): int(row[1]) for row in rows}


def _rote_karten(con: duckdb.DuckDBPyConnection, game_id: int) -> list[tuple[float, bool]]:
    """(flache Minute, heim der kartierten Mannschaft) je roter/gelbroter Karte."""
    try:
        rows = con.execute(
            "SELECT minute, minute_added, heim FROM stats.game_event "
            "WHERE game_id = ? AND typ = 'karte' AND karten_typ IN (?, ?) "
            "AND heim IS NOT NULL AND minute IS NOT NULL",
            [game_id, KARTE_ROT, KARTE_GELBROT],
        ).fetchall()
    except duckdb.Error:
        return []
    karten: list[tuple[float, bool]] = []
    for minute, added, heim in rows:
        karten.append((float(minute) + float(added or 0), bool(heim)))
    return karten


def _spieler_pid(shot: dict[str, Any]) -> str | None:
    spieler = shot.get("player")
    pid = spieler.get("id") if isinstance(spieler, dict) else None
    if isinstance(pid, bool) or not isinstance(pid, (int, str)):
        return None
    text = str(pid).strip()
    return text or None


def _create_table(con: duckdb.DuckDBPyConnection) -> None:
    # x/y: Schuss-Position im kanonischen Pitch-System (105 x 68). tor_y/tor_z:
    # goalMouthCoordinates im Torrahmen (native 0..100, y ueber die Torbreite,
    # z die Hoehe) — bewusst KEINE Pitch-Koordinaten (H1). datenbasis: das
    # R3-Vokabular mit-xg/ohne-xg (NICHT das game_momentum-Vokabular
    # sofascore_graph/schuss_xg/schuss_zahl — zwei getrennte Bedeutungen unter
    # gleichem Spaltennamen, nie tabellenuebergreifend joinen).
    con.execute(
        "CREATE OR REPLACE TABLE stats.game_shot ("
        "game_id BIGINT, shot_id VARCHAR, player_id BIGINT, "
        "sofascore_player_id VARCHAR, heim BOOLEAN, minute BIGINT, "
        "minute_added BIGINT, sekunde BIGINT, situation VARCHAR, "
        "koerperteil VARCHAR, ergebnis VARCHAR, xg DOUBLE, xgot DOUBLE, "
        "x DOUBLE, y DOUBLE, tor_y DOUBLE, tor_z DOUBLE, "
        "angriffsrichtung VARCHAR, datenbasis VARCHAR, quelle VARCHAR, "
        "endpunkt VARCHAR, abgerufen_am TIMESTAMP)"
    )


def _verarbeite_shotmap(
    payload: dict[str, Any],
    *,
    game_id: int,
    ist_xg: bool,
    bruecke: dict[str, int],
    reep_map: dict[str, int],
    abgerufen_am: datetime,
) -> tuple[list[list[Any]], list[tuple[float, bool, float | None]], int, int]:
    """Baut die game_shot-Zeilen und die Momentum-Impulse eines Spiels.

    Rueckgabe: (shot_rows, impulse fuer compute_shot_momentum, ohne_link,
    xg_ausreisser). ``impulse``: (flache Minute, heim, xg) je Schuss mit
    bekannter Seite und Minute. ``ohne_link`` zaehlt Schuesse ohne kanonische
    player_id, ``xg_ausreisser`` die auf [0, 1] geklemmten implausiblen xg-Werte.
    """
    datenbasis = DATENBASIS_MIT_XG if ist_xg else DATENBASIS_OHNE_XG
    shot_rows: list[list[Any]] = []
    impulse: list[tuple[float, bool, float | None]] = []
    gesehen: set[str] = set()
    ohne_link = 0
    xg_ausreisser = 0
    for shot in payload["shotmap"]:
        if not isinstance(shot, dict):
            continue
        shot_id = shot.get("id")
        if isinstance(shot_id, bool) or not isinstance(shot_id, (int, str)):
            continue  # ohne Schluessel nicht schluesselbar (Duplikat-Check)
        shot_id = str(shot_id).strip()
        if not shot_id or shot_id in gesehen:
            continue  # Duplikat je Spiel: keep first
        gesehen.add(shot_id)

        heim_raw = shot.get("isHome")
        heim = heim_raw if isinstance(heim_raw, bool) else None
        pid = _spieler_pid(shot)
        canonical = None
        if pid is not None:
            canonical = bruecke.get(pid)
            if canonical is None:
                canonical = reep_map.get(pid)
        if canonical is None:
            ohne_link += 1

        minute, added, sekunde = _shot_zeit(shot)
        # xg als R3: 0 bei Schuss ohne xG in xG-Saison, NULL in xG-freier Saison.
        if ist_xg:
            xg = _as_number(shot.get("xg"))
            if xg is None:
                xg = 0.0
            elif not 0.0 <= xg <= 1.0:
                # Implausibler Roh-xg (negativ oder > 1, malformter Payload): auf
                # [0, 1] geklemmt (nie geraten, nie das Impuls-Vorzeichen kippen)
                # und gezaehlt, statt ihn ungeprueft ins Schuss-Gewicht zu geben.
                xg = min(max(xg, 0.0), 1.0)
                xg_ausreisser += 1
            xgot = _as_number(shot.get("xgot"))  # Messgroesse: fehlend -> NULL
        else:
            xg = None
            xgot = None

        px, py = _koordinate(shot.get("playerCoordinates"))
        x, y = shot_pitch_koordinaten(px, py, heim=heim)
        # goalMouthCoordinates bleiben native (Torrahmen, kein Pitch-Transform).
        tor_y, tor_z = _tor_mund(shot.get("goalMouthCoordinates"))
        richtung = None
        if heim is not None:
            richtung = ANGRIFF_RECHTS if heim else ANGRIFF_LINKS

        situation = shot.get("situation")
        koerperteil = shot.get("bodyPart")
        ergebnis = shot.get("shotType")
        shot_rows.append(
            [
                game_id,
                shot_id,
                canonical,
                pid,
                heim,
                minute,
                added,
                sekunde,
                None if situation is None else str(situation),
                None if koerperteil is None else str(koerperteil),
                None if ergebnis is None else str(ergebnis),
                xg,
                xgot,
                x,
                y,
                tor_y,
                tor_z,
                richtung,
                datenbasis,
                QUELLE,
                ENDPUNKT,
                abgerufen_am,
            ]
        )
        t = _shot_minute_float(minute, added, sekunde)
        if heim is not None and t is not None:
            impulse.append((t, heim, xg))
    return shot_rows, impulse, ohne_link, xg_ausreisser


_SHOT_SCHEMA = {
    "game_id": pl.Int64,
    "shot_id": pl.Utf8,
    "player_id": pl.Int64,
    "sofascore_player_id": pl.Utf8,
    "heim": pl.Boolean,
    "minute": pl.Int64,
    "minute_added": pl.Int64,
    "sekunde": pl.Int64,
    "situation": pl.Utf8,
    "koerperteil": pl.Utf8,
    "ergebnis": pl.Utf8,
    "xg": pl.Float64,
    "xgot": pl.Float64,
    "x": pl.Float64,
    "y": pl.Float64,
    "tor_y": pl.Float64,
    "tor_z": pl.Float64,
    "angriffsrichtung": pl.Utf8,
    "datenbasis": pl.Utf8,
    "quelle": pl.Utf8,
    "endpunkt": pl.Utf8,
    "abgerufen_am": pl.Datetime("us"),
}


def run_shotmap_step(
    db_path: Path,
    data_dir: Path,
    *,
    momentum_config: dict[str, Any],
    spalten_klassen: dict[str, Any],
    tournaments: dict[str, int],
    cutoff: datetime,
    sofascore: dict[str, Any] | None = None,
    strip_fields: dict[str, list[str]] | None = None,
    resolver: EventResolver | None = None,
    fetch_json: Callable[[str], Any] = default_fetch_json,
    throttle: Throttle | None = None,
) -> dict[str, Any]:
    """Schreibt stats.game_shot und haengt das schussbasierte Fallback-Momentum
    an stats.game_momentum (nur fuer Spiele ohne Quell-Graph).

    ``resolver`` ist die geteilte, bereits aufgeloeste Zuordnung (hier wird NICHT
    gefuzzt); ``cutoff`` ist der Herkunfts-Abrufzeitpunkt je Zeile (AR-15).
    Sofascore-Ausfall degradiert nur die Schussdaten (Zeilen fehlen), bricht nie
    den Build. Budget und Drossel kommen aus ``sofascore.shotmap`` (getrennt vom
    Backfill-Budget, NFR-7); Sperr-Codes und Fehler-Serie gelten quellenweit
    (unter ``sofascore.backfill``).
    """
    shotmap_cfg = (sofascore or {}).get("shotmap", {})
    budget = int(shotmap_cfg.get("request_budget", 0))
    throttle_seconds = float(shotmap_cfg.get("throttle_seconds", MIN_INTERVAL_S))
    backfill_cfg = (sofascore or {}).get("backfill", {})
    abort_status = backfill_cfg.get("abort_on_status", ABORT_STATUS_DEFAULT)
    max_fehler_serie = int(backfill_cfg.get("max_fehler_serie", MAX_FEHLER_SERIE_DEFAULT))
    resolver = resolver if resolver is not None else EventResolver(data_dir)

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
    abgerufen_am = cutoff.replace(tzinfo=None)

    try:
        con = duckdb.connect(str(db_path))
    except duckdb.Error as exc:
        raise SnapshotError(
            f"Schussdaten: Staging-DB {db_path} laesst sich nicht oeffnen: {exc}"
        ) from exc
    try:
        _create_table(con)
        games = con.execute(
            "SELECT game_id, competition_id, season FROM core.game "
            "WHERE status = 'beendet' ORDER BY date DESC NULLS LAST, game_id"
        ).fetchall()

        summary: dict[str, Any] = {
            "spiele_kandidaten": 0,
            "spiele_mit_schuessen": 0,
            "schuss_zeilen": 0,
            "schuesse_ohne_link": 0,
            "xg_ausreisser": 0,
            "momentum_fallback_reihen": 0,
            "requests": 0,
            "cache_treffer": 0,
            "unzuordenbar": 0,
            "budget_offen": 0,
            "quell_fehler": 0,
            "uebersprungen_404": 0,
            "kollisionen": 0,
            "endpunkte": {},
            "sperre": None,
        }
        if not games:
            return summary

        reep_map = _reep_map(con)
        client = SofascoreClient(
            data_dir,
            budget,
            fetch_json,
            throttle or Throttle(throttle_seconds),
            summary,
            label="Schussdaten",
            abort_status=abort_status,
            max_fehler_serie=max_fehler_serie,
            strip_fields=strip_fields,
        )

        # Spiele, die aus der Events-Phase bereits eine Momentum-Reihe (Quell-
        # Graph) tragen: sie behalten sie (Quellwahl sofascore_graph vor
        # schuss_*). Der Fallback greift nur fuer die uebrigen.
        try:
            mit_momentum = {
                int(row[0])
                for row in con.execute(
                    "SELECT DISTINCT game_id FROM stats.game_momentum"
                ).fetchall()
            }
        except duckdb.Error:
            mit_momentum = set()

        shot_rows: list[list[Any]] = []
        momentum_rows: list[list[Any]] = []
        try:
            for game_id, comp, season in games:
                comp = None if comp is None else str(comp)
                if comp not in tournaments:
                    continue
                gid = int(game_id)
                if resolver.kollidiert(gid):
                    summary["kollisionen"] += 1
                    continue
                bekannt = resolver.zugeordnet(gid)
                if bekannt is None:
                    summary["unzuordenbar"] += 1
                    continue
                summary["spiele_kandidaten"] += 1
                payload, status = client.get(
                    f"{SOFASCORE_API}/event/{bekannt.event_id}/shotmap",
                    f"shotmap_{bekannt.event_id}.json",
                    is_valid_shotmap,
                )
                if status == "kein_budget":
                    summary["budget_offen"] += 1
                    continue
                if status == "kein_inhalt":
                    summary["uebersprungen_404"] += 1
                    continue
                if payload is None:
                    summary["quell_fehler"] += 1
                    continue

                ist_xg = season is not None and int(season) not in ohne_xg
                bruecke = _spiel_bruecke(con, gid)
                rows, impulse, ohne_link, xg_ausreisser = _verarbeite_shotmap(
                    payload,
                    game_id=gid,
                    ist_xg=ist_xg,
                    bruecke=bruecke,
                    reep_map=reep_map,
                    abgerufen_am=abgerufen_am,
                )
                shot_rows.extend(rows)
                summary["schuesse_ohne_link"] += ohne_link
                summary["xg_ausreisser"] += xg_ausreisser
                if rows:
                    summary["spiele_mit_schuessen"] += 1

                # Fallback-Momentum nur fuer Spiele OHNE Quell-Graph.
                if gid not in mit_momentum and impulse:
                    reihe = compute_shot_momentum(
                        impulse, _rote_karten(con, gid), **momentum_params
                    )
                    if reihe:
                        datenbasis = (
                            DATENBASIS_SCHUSS_XG if ist_xg else DATENBASIS_SCHUSS_ZAHL
                        )
                        summary["momentum_fallback_reihen"] += 1
                        momentum_rows.extend(
                            [gid, minute, wert, datenbasis, QUELLE]
                            for minute, wert in reihe
                        )
        except QuellenSperre as exc:
            summary["sperre"] = sperre_bilanz(exc, client, None)
            log.warning("Schussdaten: %s", exc)

        summary["endpunkte"] = client.endpunkte
        if shot_rows:
            frame = pl.DataFrame(shot_rows, schema=_SHOT_SCHEMA, orient="row")
            con.register("df_game_shot", frame.to_arrow())
            con.execute("INSERT INTO stats.game_shot SELECT * FROM df_game_shot")
            con.unregister("df_game_shot")
        summary["schuss_zeilen"] = len(shot_rows)
        if momentum_rows:
            # game_momentum hat die Events-Phase angelegt; hier nur anhaengen
            # (IF NOT EXISTS deckt den isolierten Test ohne Events-Phase ab).
            con.execute(
                "CREATE TABLE IF NOT EXISTS stats.game_momentum ("
                "game_id BIGINT, minute DOUBLE, wert DOUBLE, datenbasis VARCHAR, "
                "quelle VARCHAR)"
            )
            momentum_frame = pl.DataFrame(
                momentum_rows,
                schema={
                    "game_id": pl.Int64,
                    "minute": pl.Float64,
                    "wert": pl.Float64,
                    "datenbasis": pl.Utf8,
                    "quelle": pl.Utf8,
                },
                orient="row",
            )
            con.register("df_shot_momentum", momentum_frame.to_arrow())
            con.execute(
                "INSERT INTO stats.game_momentum SELECT * FROM df_shot_momentum"
            )
            con.unregister("df_shot_momentum")

        if summary["xg_ausreisser"]:
            log.info(
                "Schussdaten: %d implausible(r) Roh-xg-Wert(e) (negativ oder "
                "> 1) auf [0, 1] geklemmt.",
                summary["xg_ausreisser"],
            )
        log.info(
            "Schussdaten: %d von %d Kandidatenspielen mit Shotmap (%d Schuss-"
            "Zeile(n), %d ohne kanonische player_id; %d schussbasierte "
            "Momentum-Reihe(n) als Fallback; %d Request(s), %d Cache-Treffer).",
            summary["spiele_mit_schuessen"],
            summary["spiele_kandidaten"],
            summary["schuss_zeilen"],
            summary["schuesse_ohne_link"],
            summary["momentum_fallback_reihen"],
            summary["requests"],
            summary["cache_treffer"],
        )
        return summary
    except duckdb.Error as exc:
        raise SnapshotError(f"Schussdaten: Staging-DB-Fehler: {exc}") from exc
    finally:
        con.close()


__all__ = [
    "run_shotmap_step",
    "shot_pitch_koordinaten",
    "SHOTMAP_QUELL_SKALA",
]
