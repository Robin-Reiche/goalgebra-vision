"""Spieler-Match-Statistik aus Sofascore-lineups (Story 10.2).

Eine neue Phase holt ``event/{id}/lineups`` ueber den in Story 10.1 gehaerteten
``_SofascoreClient`` und den geteilten ``EventResolver`` (die event-id ist
bereits aufgeloest, hier wird NICHT neu gefuzzt), bruesckt jeden Spieler
deterministisch an die kanonische player_id (siehe ``spieler_bruecke``) und
schreibt eine Zeile je gebruecktem Spieler nach ``stats.player_match_stats``.

Das Sofascore-Match-Rating landet physisch getrennt in
``stats.player_match_rating_ref`` — nie in einer Feature-View referenzierbar,
weil es bei Verteidigern stark mit dem Gegentor des Teams korreliert und ein
darauf trainiertes Modell das Spielergebnis statt die Leistung lernen wuerde
(Design Notes der Story). Kostet null zusaetzliche Requests (selbes Payload).

Zero-vs-NULL-Vertrag (AR-17 neue Fassung, Klassifikation aus
``configs/domain.yaml`` ``spalten_klassen``): R1 Ereigniszaehler fehlt heisst 0
(gemessene 0, keine Absenz), R2 Messgroessen fehlt heisst NULL, R3 xG-Familie
ist 0 bei keinem Schuss in einer xG-tragenden Saison und NULL in einer Saison
ohne xG-Abdeckung. Eine Datenbasis-Spalte kennzeichnet mit-xg/ohne-xg, ein Flag
markiert Zeilen unter der Rating-Minuten-Schwelle.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import duckdb

from ..inventory.throttle import Throttle
from . import SnapshotError
from .match_stats import (
    ABORT_STATUS_DEFAULT,
    MAX_FEHLER_SERIE_DEFAULT,
    MIN_INTERVAL_S,
    SOFASCORE_API,
    QuellenSperre,
    SofascoreClient,
    default_fetch_json,
    sperre_bilanz,
)
from .spieler_bruecke import (
    GRUND_DOPPELNUMMER,
    Kandidat,
    bruecke_aufstellung,
)
from .zuordnung import EventResolver

log = logging.getLogger("squadvector.snapshot")

QUELLE = "sofascore"
ENDPUNKT = "lineups"

KLASSE_R1 = "r1_ereigniszaehler"
KLASSE_R2 = "r2_messgroessen"
KLASSE_R3 = "r3_xg_familie"

DATENBASIS_MIT_XG = "mit-xg"
DATENBASIS_OHNE_XG = "ohne-xg"

TYP_STARTELF = "startelf"
TYP_BANK = "bank"

CASE_TYP_KONFLIKT = "spieler_konflikt"

# Strukturelle Zuordnung Sofascore-statistics-Key -> DB-Spalte (wie KATEGORIEN
# in match_stats.py). Die KLASSE je Spalte kommt AUSSCHLIESSLICH aus
# configs/domain.yaml (spalten_klassen), nicht von hier — hier steht nur, WELCHE
# Spalte aus welchem Key gefuellt wird. Die Reihenfolge ist die Spalten-
# Reihenfolge von stats.player_match_stats.
STAT_KEY_SPALTE: tuple[tuple[str, str], ...] = (
    ("goals", "tore"),
    ("goalAssist", "vorlagen"),
    ("onTargetScoringAttempt", "schuesse_aufs_tor"),
    ("shotOffTarget", "schuesse_daneben"),
    ("blockedScoringAttempt", "schuesse_geblockt"),
    ("totalPass", "paesse_gesamt"),
    ("accuratePass", "paesse_angekommen"),
    ("keyPass", "schluesselpaesse"),
    ("totalCross", "flanken_gesamt"),
    ("accurateCross", "flanken_angekommen"),
    ("totalLongBalls", "lange_baelle_gesamt"),
    ("accurateLongBalls", "lange_baelle_angekommen"),
    ("duelWon", "zweikaempfe_gewonnen"),
    ("duelLost", "zweikaempfe_verloren"),
    ("aerialWon", "luftzweikaempfe_gewonnen"),
    ("aerialLost", "luftzweikaempfe_verloren"),
    ("totalContest", "dribblings_versucht"),
    ("wonContest", "dribblings_gewonnen"),
    ("totalTackle", "tacklings"),
    ("interceptionWon", "interceptions"),
    ("totalClearance", "klaerungen"),
    ("outfielderBlock", "geblockte_schuesse"),
    ("touches", "ballkontakte"),
    ("possessionLostCtrl", "ballverluste"),
    ("fouls", "fouls_begangen"),
    ("wasFouled", "gefoult"),
    ("bigChanceCreated", "grosschancen_kreiert"),
    ("bigChanceMissed", "grosschancen_vergeben"),
    ("saves", "paraden"),
    ("minutesPlayed", "minuten_gespielt"),
    ("goalsPrevented", "verhinderte_tore"),
    ("expectedGoals", "xg"),
    ("expectedAssists", "xa"),
)

STAT_SPALTEN: tuple[str, ...] = tuple(spalte for _, spalte in STAT_KEY_SPALTE)
KNOWN_STAT_COLUMNS: frozenset[str] = frozenset(STAT_SPALTEN)
MINUTEN_SPALTE = "minuten_gespielt"

# DB-Typ je Spalte: Gleitkomma-Groessen als DOUBLE, alles andere als BIGINT
# (Ganzzahl-Zaehler). Die Klasse (R1/R2/R3) bleibt davon unabhaengig.
DOUBLE_SPALTEN: frozenset[str] = frozenset({"verhinderte_tore", "xg", "xa"})


def _fail(message: str) -> SnapshotError:
    return SnapshotError(f"configs/domain.yaml: {message}")


def validate_positionsgruppen_config(domain: dict[str, Any]) -> dict[str, Any]:
    """Validiert das 8er-Positionsgruppen-Enum plus die Zuordnungsregel."""
    section = domain.get("positionsgruppen")
    if not isinstance(section, dict):
        raise _fail("Abschnitt 'positionsgruppen' fehlt oder ist kein Mapping.")
    unknown = sorted(str(k) for k in section if k not in ("enum", "zuordnung"))
    if unknown:
        raise _fail(f"positionsgruppen.{unknown[0]} ist unbekannt. Erlaubt: enum, zuordnung.")
    enum = section.get("enum")
    if (
        not isinstance(enum, list)
        or not enum
        or not all(isinstance(g, str) and g.strip() for g in enum)
        or len(set(enum)) != len(enum)
    ):
        raise _fail("positionsgruppen.enum muss eine nicht-leere Liste eindeutiger Codes sein.")
    enum_set = set(enum)
    zuordnung = section.get("zuordnung")
    if not isinstance(zuordnung, dict) or not zuordnung:
        raise _fail("positionsgruppen.zuordnung muss ein nicht-leeres Mapping sein.")
    for grob, regel in zuordnung.items():
        context = f"positionsgruppen.zuordnung.{grob}"
        if not isinstance(regel, dict):
            raise _fail(f"{context}: erwartet ein Mapping mit default (und optional stichworte).")
        unknown = sorted(str(k) for k in regel if k not in ("default", "stichworte"))
        if unknown:
            raise _fail(f"{context}.{unknown[0]} ist unbekannt. Erlaubt: default, stichworte.")
        default = regel.get("default")
        if default not in enum_set:
            raise _fail(f"{context}.default muss ein Code aus positionsgruppen.enum sein.")
        stichworte = regel.get("stichworte")
        if stichworte is not None:
            if not isinstance(stichworte, dict):
                raise _fail(f"{context}.stichworte muss ein Mapping Gruppe -> Stichwortliste sein.")
            for gruppe, worte in stichworte.items():
                if gruppe not in enum_set:
                    raise _fail(f"{context}.stichworte: {gruppe!r} ist kein Code aus positionsgruppen.enum.")
                if (
                    not isinstance(worte, list)
                    or not worte
                    or not all(isinstance(w, str) and w.strip() for w in worte)
                ):
                    raise _fail(f"{context}.stichworte.{gruppe} muss eine nicht-leere Stichwortliste sein.")
    return section


def validate_pools_config(domain: dict[str, Any]) -> dict[str, Any]:
    """Validiert die Pool-Definitionen (Liga x Saison x Positionsgruppe)."""
    section = domain.get("pools")
    if not isinstance(section, dict):
        raise _fail("Abschnitt 'pools' fehlt oder ist kein Mapping.")
    unknown = sorted(str(k) for k in section if k not in ("dimensionen", "min_pool_size"))
    if unknown:
        raise _fail(f"pools.{unknown[0]} ist unbekannt. Erlaubt: dimensionen, min_pool_size.")
    dimensionen = section.get("dimensionen")
    if (
        not isinstance(dimensionen, list)
        or not dimensionen
        or not all(isinstance(d, str) and d.strip() for d in dimensionen)
    ):
        raise _fail("pools.dimensionen muss eine nicht-leere Liste von Dimensionsnamen sein.")
    min_pool = section.get("min_pool_size")
    if not isinstance(min_pool, int) or isinstance(min_pool, bool) or min_pool < 1:
        raise _fail("pools.min_pool_size muss eine Ganzzahl >= 1 sein.")
    return section


def validate_spalten_klassen_config(domain: dict[str, Any]) -> dict[str, Any]:
    """Validiert den Zero-vs-NULL-Vertrag: je Spalte genau eine Klasse.

    Die Vereinigung der drei Klassen muss GENAU die Statistik-Spalten von
    stats.player_match_stats abdecken (KNOWN_STAT_COLUMNS): eine unklassifizierte
    Spalte bricht den Build (kein stiller Fallback), eine unbekannte Spalte
    ebenso, eine doppelte Klassifikation ebenso.
    """
    section = domain.get("spalten_klassen")
    if not isinstance(section, dict):
        raise _fail("Abschnitt 'spalten_klassen' fehlt oder ist kein Mapping.")
    erlaubt = {KLASSE_R1, KLASSE_R2, KLASSE_R3, "ohne_xg_saisons"}
    unknown = sorted(str(k) for k in section if k not in erlaubt)
    if unknown:
        raise _fail(
            f"spalten_klassen.{unknown[0]} ist unbekannt. "
            f"Erlaubt: {', '.join(sorted(erlaubt))}."
        )
    gesehen: dict[str, str] = {}
    for klasse in (KLASSE_R1, KLASSE_R2, KLASSE_R3):
        spalten = section.get(klasse)
        if (
            not isinstance(spalten, list)
            or not spalten
            or not all(isinstance(c, str) and c.strip() for c in spalten)
        ):
            raise _fail(f"spalten_klassen.{klasse} muss eine nicht-leere Liste von Spaltennamen sein.")
        for spalte in spalten:
            if spalte in gesehen:
                raise _fail(
                    f"spalten_klassen: Spalte '{spalte}' ist doppelt klassifiziert "
                    f"({gesehen[spalte]} und {klasse}) — je Spalte genau eine Klasse."
                )
            gesehen[spalte] = klasse
    klassifiziert = set(gesehen)
    fehlend = sorted(KNOWN_STAT_COLUMNS - klassifiziert)
    if fehlend:
        raise _fail(
            f"spalten_klassen: Statistik-Spalte(n) ohne Klassen-Zuordnung: "
            f"{', '.join(fehlend)}. Jede Spalte von stats.player_match_stats "
            "braucht genau eine Klasse (R1/R2/R3)."
        )
    ueberzaehlig = sorted(klassifiziert - KNOWN_STAT_COLUMNS)
    if ueberzaehlig:
        raise _fail(
            f"spalten_klassen: unbekannte Spalte(n) klassifiziert: "
            f"{', '.join(ueberzaehlig)}. Nur Statistik-Spalten von "
            "stats.player_match_stats sind erlaubt."
        )
    saisons = section.get("ohne_xg_saisons")
    if (
        not isinstance(saisons, list)
        or not all(
            isinstance(s, int) and not isinstance(s, bool) and 1990 <= s <= 2100
            for s in saisons
        )
    ):
        raise _fail(
            "spalten_klassen.ohne_xg_saisons muss eine (moeglicherweise leere) "
            "Liste von Startjahren ohne xG-Abdeckung sein."
        )
    return section


def validate_rating_config(domain: dict[str, Any]) -> dict[str, Any]:
    """Validiert die Rating-Minuten-Schwelle (Kurzeinsatz-Flag)."""
    section = domain.get("rating")
    if not isinstance(section, dict):
        raise _fail("Abschnitt 'rating' fehlt oder ist kein Mapping.")
    unknown = sorted(str(k) for k in section if k != "min_minutes")
    if unknown:
        raise _fail(f"rating.{unknown[0]} ist unbekannt. Erlaubt: min_minutes.")
    min_minutes = section.get("min_minutes")
    if not isinstance(min_minutes, int) or isinstance(min_minutes, bool) or min_minutes < 0:
        raise _fail("rating.min_minutes muss eine Ganzzahl >= 0 sein.")
    return section


def pruefe_null_semantics_disjunkt(domain: dict[str, Any]) -> None:
    """Erzwingt die leere Schnittmenge zwischen R1-Spalten und dq.null_semantics.

    Ein R1-Ereigniszaehler traegt bei Fehlen eine gemessene 0 — genau die
    Nullen, die der NULL-Semantik-Check als Schein-Nullen flaggen wuerde. Eine
    R1-Spalte darf deshalb NIE ``target`` in dq.null_semantics sein, sonst
    stuende das Gate strukturell falsch. Der Build bricht hier ab statt spaeter
    einen unsinnigen Befund zu erzeugen.
    """
    r1 = {
        str(c)
        for c in (domain.get("spalten_klassen") or {}).get(KLASSE_R1, [])
        if isinstance(c, str)
    }
    targets = ((domain.get("dq") or {}).get("null_semantics") or {}).get("targets") or []
    kollision = sorted(
        f"{t.get('table')}.{t.get('column')}"
        for t in targets
        if isinstance(t, dict)
        and str(t.get("table")) == "stats.player_match_stats"
        and str(t.get("column")) in r1
    )
    if kollision:
        raise _fail(
            "dq.null_semantics.targets enthaelt R1-Ereigniszaehler "
            f"({', '.join(kollision)}): fehlend heisst dort 0 (gemessen), nicht "
            "unbekannt — der Null-Anteils-Check wuerde legitime Nullen flaggen."
        )


# -- Parsing -----------------------------------------------------------------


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


def positionsgruppe(
    sofascore_position: Any, position_label: Any, zuordnung: dict[str, Any], enum: set[str]
) -> str | None:
    """8er-Positionsgruppe aus grober Sofascore-Position plus position_label.

    Die grobe Position (G/D/M/F) liefert den default, ein Stichwort im
    position_label verfeinert. Unbekannte grobe Position -> None (keine Gruppe
    geraten). Regelquelle: configs/domain.yaml positionsgruppen.zuordnung.
    """
    grob = str(sofascore_position or "").strip().upper()[:1]
    regel = zuordnung.get(grob)
    if not isinstance(regel, dict):
        return None
    gruppe = regel.get("default")
    text = str(position_label or "").lower()
    for kandidat_gruppe, worte in (regel.get("stichworte") or {}).items():
        if any(str(w).lower() in text for w in worte):
            gruppe = kandidat_gruppe
            break
    return gruppe if gruppe in enum else None


def spieler_statistik_werte(
    statistics: Any, *, klasse_je_spalte: dict[str, str], ist_xg_saison: bool
) -> dict[str, Any]:
    """Statistik-Werte eines Spielers nach dem Zero-vs-NULL-Vertrag.

    ``statistics`` ist das statistics-Dict des Sofascore-Spielers (kann leer
    oder fehlend sein). Rueckgabe: {db_spalte: wert}, Wert nach Klasse:
    R1 fehlt -> 0, R2 fehlt -> NULL, R3 xG-frei -> NULL, sonst fehlt -> 0.
    """
    stats = statistics if isinstance(statistics, dict) else {}
    werte: dict[str, Any] = {}
    for key, spalte in STAT_KEY_SPALTE:
        klasse = klasse_je_spalte[spalte]
        ist_double = spalte in DOUBLE_SPALTEN
        zero_wert: Any = 0.0 if ist_double else 0
        caster = _as_number if ist_double else _as_count
        # roh ist None, wenn der Key fehlt ODER der Wert unbrauchbar ist
        # (null, negativ, kein Ganzwert, "3", true) — der Caster filtert das.
        roh = caster(stats.get(key)) if key in stats else None
        if klasse == KLASSE_R3 and not ist_xg_saison:
            werte[spalte] = None  # xG-freie Saison: nie 0, immer NULL
        elif klasse == KLASSE_R2:
            werte[spalte] = roh  # Messgroesse: fehlend/unbrauchbar heisst NULL
        else:
            # R1 oder R3 in xG-Saison: immer gemessen, nie NULL. Fehlt der Key
            # ODER ist der Wert unbrauchbar, gilt die gemessene 0 (Vertrag),
            # nicht ein Fremd-NULL, den die Disjunktheits-Pruefung nicht faengt.
            werte[spalte] = zero_wert if roh is None else roh
    return werte


def _valid_lineups(payload: Any) -> bool:
    """Vertrag des lineups-Endpoints: home/away je mit players-Liste.

    Fuer Spiele ohne Aufstellungs-Coverage liefert Sofascore {'error': ...}
    statt Daten (Katalog): das faellt hier durch und der Client behandelt es
    als Struktur-Fehler (das betroffene Spiel bleibt ohne Zeilen).
    """
    if not isinstance(payload, dict):
        return False
    for seite in ("home", "away"):
        block = payload.get(seite)
        if not isinstance(block, dict) or not isinstance(block.get("players"), list):
            return False
    return True


# -- Bruecken-Eingaben aus der Staging-DB ------------------------------------


def _reep_sofascore_map(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Sofascore-Spieler-ID -> kanonische player_id aus core.source_map_player.

    Nur die Sofascore-Zeilen (Story 10.2, ueber die reep-Bruecke angehaengt),
    nur eindeutig gemappte (status auto/manual, canonical_id gesetzt).
    """
    try:
        rows = con.execute(
            "SELECT source_entity_id, canonical_id FROM core.source_map_player "
            "WHERE source = 'sofascore' AND canonical_id IS NOT NULL "
            "AND status IN ('auto', 'manual')"
        ).fetchall()
    except duckdb.Error:
        return {}
    return {str(row[0]): int(row[1]) for row in rows}


def _lineup_nummern(
    con: duckdb.DuckDBPyConnection, game_id: int
) -> tuple[dict[tuple[bool, int], int], set[tuple[bool, int]], dict[int, str | None]]:
    """(heim, nummer) -> player_id, Doppelnummern, position_label je player_id.

    Der Label-Lookup laeuft ueber die kanonische player_id, NICHT ueber die
    (rohe Sofascore-)Trikotnummer: brueckt ein Spieler ueber reep mit einer von
    Transfermarkt abweichenden Nummer, truege ein Nummern-Lookup sonst das
    falsche oder gar kein Label (N2). Die Nummer bleibt allein der Join-
    Schluessel von Weg 2 (nummer_map).
    """
    try:
        rows = con.execute(
            "SELECT heim, nummer, player_id, position_label FROM stats.game_lineup "
            "WHERE game_id = ? AND player_id IS NOT NULL",
            [game_id],
        ).fetchall()
    except duckdb.Error:
        return {}, set(), {}
    nummer_map: dict[tuple[bool, int], int] = {}
    labels_by_pid: dict[int, str | None] = {}
    zaehler: dict[tuple[bool, int], int] = {}
    for heim, nummer, player_id, label in rows:
        labels_by_pid[int(player_id)] = label
        if heim is None or nummer is None:
            continue
        schluessel = (bool(heim), int(nummer))
        zaehler[schluessel] = zaehler.get(schluessel, 0) + 1
        nummer_map[schluessel] = int(player_id)
    doppelt = {s for s, n in zaehler.items() if n > 1}
    for schluessel in doppelt:
        nummer_map.pop(schluessel, None)  # ambig: kein Schluessel mehr
    return nummer_map, doppelt, labels_by_pid


def _lineup_players(payload: dict[str, Any]) -> list[tuple[bool, dict[str, Any]]]:
    """Alle Spieler beider Aufstellungen als (heim, spieler-dict)."""
    players: list[tuple[bool, dict[str, Any]]] = []
    for seite, ist_heim in (("home", True), ("away", False)):
        for spieler in payload[seite]["players"]:
            if isinstance(spieler, dict):
                players.append((ist_heim, spieler))
    return players


def _spieler_nummer(spieler: dict[str, Any]) -> int | None:
    nummer = spieler.get("shirtNumber")
    if nummer is None:
        stamm = spieler.get("player")
        nummer = stamm.get("jerseyNumber") if isinstance(stamm, dict) else None
    return _as_count(nummer)


def _spieler_pid(spieler: dict[str, Any]) -> str | None:
    stamm = spieler.get("player")
    pid = stamm.get("id") if isinstance(stamm, dict) else None
    if isinstance(pid, bool) or not isinstance(pid, (int, str)):
        return None
    text = str(pid).strip()
    return text or None


# -- Phase -------------------------------------------------------------------


def run_player_stats_step(
    db_path: Path,
    data_dir: Path,
    *,
    positionsgruppen: dict[str, Any],
    spalten_klassen: dict[str, Any],
    rating: dict[str, Any],
    tournaments: dict[str, int],
    cutoff: datetime,
    sofascore: dict[str, Any] | None = None,
    strip_fields: dict[str, list[str]] | None = None,
    resolver: EventResolver | None = None,
    fetch_json: Callable[[str], Any] = default_fetch_json,
    throttle: Throttle | None = None,
) -> dict[str, Any]:
    """Schreibt stats.player_match_stats und stats.player_match_rating_ref.

    ``resolver`` ist die geteilte, bereits aufgeloeste Zuordnung aus den
    Match-Stats- und Events-Phasen (hier wird NICHT gefuzzt); ``cutoff`` ist der
    Herkunfts-Abrufzeitpunkt je Zeile (AR-15). Sofascore-Ausfall degradiert nur
    die Statistik (Zeilen fehlen), bricht nie den Build.

    Budget und Drossel kommen aus dem TAGESbudget ``sofascore.lineups`` (Story
    10.2, analog zu match_stats/game_events), NICHT aus dem Backfill-Budget
    (NFR-7, getrennt gehalten). Die Sperr-Codes und die Fehler-Serie gelten
    quellenweit und stehen weiterhin unter ``sofascore.backfill``.
    """
    lineups_cfg = (sofascore or {}).get("lineups", {})
    budget = int(lineups_cfg.get("request_budget", 0))
    throttle_seconds = float(lineups_cfg.get("throttle_seconds", MIN_INTERVAL_S))
    backfill_cfg = (sofascore or {}).get("backfill", {})
    abort_status = backfill_cfg.get("abort_on_status", ABORT_STATUS_DEFAULT)
    max_fehler_serie = int(backfill_cfg.get("max_fehler_serie", MAX_FEHLER_SERIE_DEFAULT))
    resolver = resolver if resolver is not None else EventResolver(data_dir)

    enum = set(positionsgruppen["enum"])
    zuordnung = positionsgruppen["zuordnung"]
    klasse_je_spalte: dict[str, str] = {}
    for klasse in (KLASSE_R1, KLASSE_R2, KLASSE_R3):
        for spalte in spalten_klassen[klasse]:
            klasse_je_spalte[str(spalte)] = klasse
    ohne_xg = {int(s) for s in spalten_klassen.get("ohne_xg_saisons", [])}
    min_minutes = int(rating["min_minutes"])
    abgerufen_am = cutoff.replace(tzinfo=None)

    try:
        con = duckdb.connect(str(db_path))
    except duckdb.Error as exc:
        raise SnapshotError(
            f"Spieler-Statistik: Staging-DB {db_path} laesst sich nicht oeffnen: {exc}"
        ) from exc
    try:
        _create_tables(con)
        games = con.execute(
            "SELECT game_id, competition_id, season, home_club_id, away_club_id "
            "FROM core.game WHERE status = 'beendet' "
            "ORDER BY date DESC NULLS LAST, game_id"
        ).fetchall()

        summary: dict[str, Any] = {
            "spiele_kandidaten": 0,
            "spiele_mit_statistik": 0,
            "zeilen": 0,
            "rating_zeilen": 0,
            "gemappt": 0,
            "queue": 0,
            "verworfen": 0,
            "kurzeinsatz": 0,
            "ohne_xg": 0,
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

        reep_map = _reep_sofascore_map(con)
        client = SofascoreClient(
            data_dir,
            budget,
            fetch_json,
            throttle or Throttle(throttle_seconds),
            summary,
            label="Spieler-Statistik",
            abort_status=abort_status,
            max_fehler_serie=max_fehler_serie,
            strip_fields=strip_fields,
        )

        stat_rows: list[list[Any]] = []
        rating_rows: list[list[Any]] = []
        queue_rows: list[list[Any]] = []
        try:
            for game_id, comp, season, home_club, away_club in games:
                comp = None if comp is None else str(comp)
                if comp not in tournaments:
                    continue
                if resolver.kollidiert(int(game_id)):
                    summary["kollisionen"] += 1
                    continue
                bekannt = resolver.zugeordnet(int(game_id))
                if bekannt is None:
                    # Kein aufgeloestes Event (die Match-Stats-/Events-Phase hat
                    # dieses Spiel nicht zugeordnet): keine Statistik, aber der
                    # Zaehler haelt die Manifest-Bilanz vollstaendig (N3).
                    summary["unzuordenbar"] += 1
                    continue
                summary["spiele_kandidaten"] += 1
                payload, status = client.get(
                    f"{SOFASCORE_API}/event/{bekannt.event_id}/lineups",
                    f"lineups_{bekannt.event_id}.json",
                    _valid_lineups,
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

                ergebnis = _verarbeite_spiel(
                    payload,
                    con,
                    game_id=int(game_id),
                    competition_id=comp,
                    season=int(season) if season is not None else None,
                    home_club=None if home_club is None else int(home_club),
                    away_club=None if away_club is None else int(away_club),
                    reep_map=reep_map,
                    zuordnung=zuordnung,
                    enum=enum,
                    klasse_je_spalte=klasse_je_spalte,
                    ohne_xg=ohne_xg,
                    min_minutes=min_minutes,
                    abgerufen_am=abgerufen_am,
                )
                stat_rows.extend(ergebnis["stat_rows"])
                rating_rows.extend(ergebnis["rating_rows"])
                queue_rows.extend(ergebnis["queue_rows"])
                summary["gemappt"] += ergebnis["gemappt"]
                summary["queue"] += ergebnis["queue"]
                summary["verworfen"] += ergebnis["verworfen"]
                summary["kurzeinsatz"] += ergebnis["kurzeinsatz"]
                summary["ohne_xg"] += ergebnis["ohne_xg"]
                if ergebnis["stat_rows"]:
                    summary["spiele_mit_statistik"] += 1
        except QuellenSperre as exc:
            summary["sperre"] = sperre_bilanz(exc, client, None)
            log.warning("Spieler-Statistik: %s", exc)

        summary["endpunkte"] = client.endpunkte
        _schreibe_zeilen(con, stat_rows, rating_rows, queue_rows)
        summary["zeilen"] = len(stat_rows)
        summary["rating_zeilen"] = len(rating_rows)

        log.info(
            "Spieler-Statistik: %d von %d Kandidatenspielen mit Aufstellung "
            "(%d Zeile(n), %d Rating getrennt; %d gebrueckt, %d in der "
            "Pruef-Queue, %d ohne Schluessel verworfen; %d Request(s), "
            "%d Cache-Treffer).",
            summary["spiele_mit_statistik"],
            summary["spiele_kandidaten"],
            summary["zeilen"],
            summary["rating_zeilen"],
            summary["gemappt"],
            summary["queue"],
            summary["verworfen"],
            summary["requests"],
            summary["cache_treffer"],
        )
        return summary
    except duckdb.Error as exc:
        raise SnapshotError(f"Spieler-Statistik: Staging-DB-Fehler: {exc}") from exc
    finally:
        con.close()


def _verarbeite_spiel(
    payload: dict[str, Any],
    con: duckdb.DuckDBPyConnection,
    *,
    game_id: int,
    competition_id: str,
    season: int | None,
    home_club: int | None,
    away_club: int | None,
    reep_map: dict[str, int],
    zuordnung: dict[str, Any],
    enum: set[str],
    klasse_je_spalte: dict[str, str],
    ohne_xg: set[int],
    min_minutes: int,
    abgerufen_am: datetime,
) -> dict[str, Any]:
    """Baut Statistik-, Rating- und Queue-Zeilen eines Spiels."""
    nummer_map, tm_doppelt, labels = _lineup_nummern(con, game_id)
    spieler = _lineup_players(payload)

    kandidaten = [
        Kandidat(pid, ist_heim, _spieler_nummer(s))
        for ist_heim, s in spieler
        if (pid := _spieler_pid(s)) is not None
    ]
    bilanz = bruecke_aufstellung(
        kandidaten,
        reep_map=reep_map,
        nummer_map=nummer_map,
        tm_doppelnummern=tm_doppelt,
    )

    ist_xg = season is not None and season not in ohne_xg
    datenbasis = DATENBASIS_MIT_XG if ist_xg else DATENBASIS_OHNE_XG

    stat_rows: list[list[Any]] = []
    rating_rows: list[list[Any]] = []
    queue_rows: list[list[Any]] = []
    gesehene_player: set[int] = set()
    kurzeinsatz = 0
    for ist_heim, s in spieler:
        pid = _spieler_pid(s)
        if pid is None:
            continue
        treffer = bilanz.treffer.get(pid)
        if treffer is None:
            continue  # Queue oder verworfen: keine Statistik-Zeile
        canonical = treffer.canonical_id
        if canonical in gesehene_player:
            continue  # Doppel-Mapping auf denselben kanonischen Spieler: keep first
        gesehene_player.add(canonical)

        nummer = _spieler_nummer(s)
        # Label ueber die kanonische player_id, nicht ueber die Sofascore-Nummer.
        label = labels.get(canonical)
        gruppe = positionsgruppe(s.get("position"), label, zuordnung, enum)
        werte = spieler_statistik_werte(
            s.get("statistics"), klasse_je_spalte=klasse_je_spalte, ist_xg_saison=ist_xg
        )
        minuten = werte.get(MINUTEN_SPALTE)
        unter_schwelle = minuten is None or minuten < min_minutes
        if unter_schwelle:
            kurzeinsatz += 1
        typ = TYP_BANK if s.get("substitute") is True else TYP_STARTELF
        club_id = home_club if ist_heim else away_club

        stat_rows.append(
            [
                game_id,
                canonical,
                pid,
                club_id,
                ist_heim,
                competition_id,
                season,
                gruppe,
                typ,
                nummer,
                datenbasis,
                unter_schwelle,
                treffer.weg,
                *[werte[spalte] for spalte in STAT_SPALTEN],
                QUELLE,
                ENDPUNKT,
                abgerufen_am,
            ]
        )
        rating = _spieler_rating(s.get("statistics"))
        if rating is not None:
            rating_rows.append(
                [game_id, canonical, pid, rating, QUELLE, ENDPUNKT, abgerufen_am]
            )

    for fall in bilanz.queue:
        queue_rows.append(
            [
                f"{CASE_TYP_KONFLIKT}:{game_id}:{fall.sofascore_pid}",
                CASE_TYP_KONFLIKT,
                "sofascore-transfermarkt",
                "sofascore",
                "player",
                fall.sofascore_pid,
                f"Sofascore-Spieler {fall.sofascore_pid} (Spiel {game_id})",
                fall.reep_kandidat if fall.reep_kandidat is not None else fall.nummer_kandidat,
                None,
                None,
                "deterministisch",
                json.dumps(
                    {
                        "grund": fall.grund,
                        "reep_kandidat": fall.reep_kandidat,
                        "nummer_kandidat": fall.nummer_kandidat,
                        "hinweis": (
                            "Deterministische Spieler-Bruecke unsicher: "
                            + (
                                "Trikotnummer in der Aufstellung doppelt vergeben."
                                if fall.grund == GRUND_DOPPELNUMMER
                                else "reep-Schluessel und Trikotnummer-Join zeigen "
                                "auf verschiedene Spieler."
                            )
                        ),
                    },
                    ensure_ascii=False,
                ),
            ]
        )

    return {
        "stat_rows": stat_rows,
        "rating_rows": rating_rows,
        "queue_rows": queue_rows,
        "gemappt": len(bilanz.treffer),
        "queue": len(bilanz.queue),
        "verworfen": len(bilanz.verworfen),
        "kurzeinsatz": kurzeinsatz,
        "ohne_xg": 1 if not ist_xg else 0,
    }


def _spieler_rating(statistics: Any) -> float | None:
    if not isinstance(statistics, dict):
        return None
    return _as_number(statistics.get("rating"))


def _stat_spalten_ddl() -> str:
    teile = []
    for spalte in STAT_SPALTEN:
        typ = "DOUBLE" if spalte in DOUBLE_SPALTEN else "BIGINT"
        teile.append(f"{spalte} {typ}")
    return ", ".join(teile)


def _create_tables(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        "CREATE OR REPLACE TABLE stats.player_match_stats ("
        "game_id BIGINT, player_id BIGINT, sofascore_player_id VARCHAR, "
        "club_id BIGINT, heim BOOLEAN, competition_id VARCHAR, season BIGINT, "
        "positionsgruppe VARCHAR, typ VARCHAR, nummer BIGINT, "
        "datenbasis VARCHAR, unter_rating_minuten BOOLEAN, bruecke_weg VARCHAR, "
        f"{_stat_spalten_ddl()}, "
        "quelle VARCHAR, endpunkt VARCHAR, abgerufen_am TIMESTAMP)"
    )
    # Rating physisch getrennt (Design Notes): eigene Tabelle, in keiner
    # Feature-View referenzierbar (Leakage-Sperre in feature_views.py).
    con.execute(
        "CREATE OR REPLACE TABLE stats.player_match_rating_ref ("
        "game_id BIGINT, player_id BIGINT, sofascore_player_id VARCHAR, "
        "rating DOUBLE, quelle VARCHAR, endpunkt VARCHAR, abgerufen_am TIMESTAMP)"
    )


def _schreibe_zeilen(
    con: duckdb.DuckDBPyConnection,
    stat_rows: list[list[Any]],
    rating_rows: list[list[Any]],
    queue_rows: list[list[Any]],
) -> None:
    if stat_rows:
        breite = 13 + len(STAT_SPALTEN) + 3  # Kontext + Statistik + Herkunft
        platzhalter = ", ".join("?" for _ in range(breite))
        con.executemany(
            f"INSERT INTO stats.player_match_stats VALUES ({platzhalter})", stat_rows
        )
    if rating_rows:
        con.executemany(
            "INSERT INTO stats.player_match_rating_ref VALUES (?, ?, ?, ?, ?, ?, ?)",
            rating_rows,
        )
    if queue_rows:
        # Anhang an die vom Mapping-Schritt angelegte meta.mapping_queue (INSERT
        # ohne CREATE): die Spieler-Bruecken-Konflikte erscheinen in derselben
        # Pruef-Queue wie die Mapping-Review-Faelle (AR-6).
        con.executemany(
            "INSERT INTO meta.mapping_queue VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            queue_rows,
        )


# Oeffentlicher Name fuer den Backfill (snapshot/backfill.py) und die Tests:
# derselbe lineups-Validator wie die In-Build-Phase, keine _privaten Importe
# ueber Modulgrenzen (Muster aus match_stats.py).
is_valid_lineups = _valid_lineups

# Oeffentliche Namen fuer den Build und die Tests.
__all__ = [
    "run_player_stats_step",
    "validate_positionsgruppen_config",
    "validate_pools_config",
    "validate_spalten_klassen_config",
    "validate_rating_config",
    "pruefe_null_semantics_disjunkt",
    "positionsgruppe",
    "spieler_statistik_werte",
    "is_valid_lineups",
    "KNOWN_STAT_COLUMNS",
    "STAT_SPALTEN",
]
