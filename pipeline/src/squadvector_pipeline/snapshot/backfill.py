"""Sofascore-Backfill (Story 10.1): beobachtbar, resumierbar, budgetiert.

Eigenes CLI-Subkommando mit eigenem Budget (``sofascore.backfill`` in
configs/domain.yaml), getrennt vom Tagesbudget der Build-Phasen (die bleiben
bei 400 Requests je Phase). Der Backfill nimmt dasselbe ``pipeline_lock`` und
laeuft als Job (status.json, job.log, Fortschritts-Eintraege).

Er waermt den Rohbestand FUER DEN BUILD und holt deshalb genau die Endpunkte,
die der Build braucht: ``statistics`` und ``graph`` (Match-Stats- bzw.
Momentum-Phase) UND ``incidents`` (Events-Phase). Ohne ``incidents`` kostet
jedes Spiel des Fensters im Folge-Build weiter einen Request, und der Backfill
verfehlt seinen einzigen Zweck fuer rund ein Drittel des Volumens.

Abrufreihenfolge: Round-Robin ueber Liga mal Saison des Fensters, innerhalb
stabil (juengste Spiele zuerst). Der Backfill arbeitet ein festes Fenster ab,
und dort ist eine verteilte Reihenfolge richtig: eine Abbruch-Luecke sammelt
sich sonst geschlossen an einem Ende und faellt niemandem auf. Die BUILD-Phasen
behalten dagegen ``ORDER BY date DESC`` — die App zeigt Tagesspiele, ein
gestern beendetes Spiel muss seine Statistik vor einem Spiel aus 2015 bekommen.
Round-Robin loest dort ein Problem, das die Build-Phase gar nicht hat.

Resume kostet nichts: bereits geholte Spiele stehen im Cache und in der
persistierten Zuordnung (snapshot/zuordnung.py) und loesen null Requests aus.
Der Fehler- und Exit-Vertrag ist hart: war kein einziger Abruf nutzbar, ist der
Job ``failed`` und die Quelle ``fehler`` (source_failed), nie ``ok``.
"""

from __future__ import annotations

import logging
import os
import time
from pathlib import Path
from typing import Any, Callable

import duckdb

from squadvector_core.config import get_configs_dir
from squadvector_core.jobs import (
    SOURCE_BUDGET_STOP,
    SOURCE_FAILED,
    SOURCE_OK,
    JobsConfig,
    new_job_id,
)
from squadvector_core.schema import (
    ACTIVE_POINTER_FILENAME,
    SNAPSHOT_DB_FILENAME,
    read_pointer,
)

from ..inventory.throttle import Throttle
from ..jobs import PipelineLockError, pipeline_lock
from ..jobs.runner import JobCancelled, JobRunner
from . import SnapshotError
from .activate import snapshots_dir
from .cache_sweep import sweep_cache
from .game_events import is_valid_graph, is_valid_incidents
from .player_stats import is_valid_lineups
from .match_stats import (
    REPLACEMENTS_FILENAME,
    SOFASCORE_API,
    QuellenSperre,
    SofascoreClient,
    TargetGame,
    default_fetch_json,
    fenster_kombinationen,
    is_valid_events,
    is_valid_seasons,
    is_valid_shotmap,
    is_valid_statistics,
    load_teamname_replacements,
    parse_round_number,
    resolve_event,
    resolve_season_id,
    sperre_bilanz,
)
from .zuordnung import EventResolver

log = logging.getLogger("squadvector.snapshot")

QUELLE = "sofascore"

# Genau die Endpunkte, die der Build je Spiel braucht (Cache-Praefix,
# Validator). statistics und graph holt die Match-Stats- bzw. Events-Phase,
# incidents und lineups die Events- bzw. Spieler-Statistik-Phase (Story 10.2),
# shotmap die Schussdaten-Phase (Story 10.3) — fehlt einer, kostet das Spiel im
# Folge-Build weiter einen Request. incidents gilt nur fuer Spiele mit
# TM-Timeline (Filter unten), lineups und shotmap fuer jedes Fenster-Spiel (jede
# Aufstellung bzw. jeder Schuss ist ein moegliches Ziel).
BACKFILL_ENDPUNKTE: tuple[tuple[str, Callable[[Any], bool]], ...] = (
    ("statistics", is_valid_statistics),
    ("graph", is_valid_graph),
    ("incidents", is_valid_incidents),
    ("lineups", is_valid_lineups),
    ("shotmap", is_valid_shotmap),
)


def round_robin(games: list[TargetGame]) -> list[TargetGame]:
    """Verteilt die Zielspiele ueber Liga mal Saison, innerhalb stabil.

    Deterministisch: die Gruppen laufen in sortierter Reihenfolge, innerhalb
    einer Gruppe bleibt die Eingabe-Reihenfolge (juengste Spiele zuerst).
    """
    gruppen: dict[tuple[str, int], list[TargetGame]] = {}
    for game in games:
        gruppen.setdefault((game.competition_id, game.season), []).append(game)
    reihen = [gruppen[key] for key in sorted(gruppen)]
    if not reihen:
        return []
    verteilt: list[TargetGame] = []
    for index in range(max(len(reihe) for reihe in reihen)):
        for reihe in reihen:
            if index < len(reihe):
                verteilt.append(reihe[index])
    return verteilt


def lade_zielspiele(
    data_dir: Path, kombis: set[tuple[str, int]]
) -> list[TargetGame]:
    """Zielspiele des Fensters aus core.game des AKTIVEN Snapshots.

    Der Backfill laeuft ohne Build: die Staging-DB existiert nicht, der aktive
    Snapshot ist der einzige Ort mit dem kanonischen Bestand.
    """
    root = snapshots_dir(data_dir)
    version = read_pointer(root / ACTIVE_POINTER_FILENAME)
    if not version:
        raise SnapshotError(
            "Kein aktiver Snapshot: der Backfill liest seine Zielspiele aus "
            "core.game des aktiven Snapshots. Erst einen Snapshot bauen, z. B.: "
            "squadvector-pipeline build"
        )
    db_path = root / version / SNAPSHOT_DB_FILENAME
    if not db_path.is_file():
        raise SnapshotError(
            f"Aktiver Snapshot {version} ohne Datenbank ({db_path}) — der "
            "Backfill hat keine Zielspiele."
        )
    try:
        con = duckdb.connect(str(db_path), read_only=True)
    except duckdb.Error as exc:
        raise SnapshotError(
            f"Backfill: Snapshot-DB {db_path} laesst sich nicht oeffnen: {exc}"
        ) from exc
    try:
        rows = con.execute(
            "SELECT game_id, competition_id, season, round, date, "
            "home_club_name, away_club_name FROM core.game "
            "WHERE status = 'beendet' AND date IS NOT NULL "
            "ORDER BY date DESC, game_id"
        ).fetchall()
    except duckdb.Error as exc:
        raise SnapshotError(f"Backfill: Snapshot-DB-Fehler: {exc}") from exc
    finally:
        con.close()
    targets: list[TargetGame] = []
    for game_id, comp, season, round_label, game_date, home, away in rows:
        comp = None if comp is None else str(comp)
        if comp is None or season is None or (comp, int(season)) not in kombis:
            continue
        round_number = parse_round_number(round_label)
        if round_number is None or not home or not away:
            continue
        targets.append(
            TargetGame(
                game_id=int(game_id),
                competition_id=comp,
                season=int(season),
                round_number=round_number,
                date=game_date,
                home_name=str(home),
                away_name=str(away),
            )
        )
    return targets


def _letztes_gueltiges_spiel(
    gewaermt: list[int], resolver: EventResolver
) -> int | None:
    """Das zuletzt vollstaendig gewaermte Spiel mit NOCH gueltiger Zuordnung.

    Ein Spiel, dessen Zuordnung der Resolver hinterher als Kollision verwirft,
    ist kein gueltiger Resume-Anker (seine event-id gehoert nun keinem Spiel
    mehr) — es wird uebersprungen (N5).
    """
    for game_id in reversed(gewaermt):
        if game_id not in resolver.kollidierte_spiele:
            return game_id
    return None


def _tm_game_ids(data_dir: Path) -> set[int] | None:
    """game_ids mit TM-Timeline aus dem R2-Spiegel (fuer den incidents-Filter).

    None heisst "unbekannt" (Datei fehlt oder unlesbar): dann waermt der
    Backfill incidents fuer alle Spiele, statt still welche auszulassen. Der
    Build holt incidents nur fuer Spiele MIT TM-Timeline — der Backfill spart
    so die Requests, die der Build ohnehin nie stellen wuerde (N6).
    """
    from ..mapping.ingest import read_csv_gz
    from .game_events import GAME_EVENTS_FILENAME

    path = data_dir / "raw" / "transfermarkt" / GAME_EVENTS_FILENAME
    if not path.is_file():
        return None
    try:
        frame = read_csv_gz(path)
    except Exception:  # noqa: BLE001 — Degradation, nie den Backfill abbrechen
        return None
    if "game_id" not in frame.columns:
        return None
    import polars as pl

    ids = frame.get_column("game_id").cast(pl.Int64, strict=False).drop_nulls()
    return {int(g) for g in ids.to_list()}


def backfill_fenster(
    data_dir: Path,
    *,
    domain: dict[str, Any],
    fetch_json: Callable[[str], Any],
    throttle: Throttle | None = None,
    summary: dict[str, Any] | None = None,
    check_cancel: Callable[[], None] | None = None,
) -> dict[str, Any]:
    """Waermt Cache und Zuordnung fuer das konfigurierte Fenster.

    Liefert die Bilanz. Der Aufrufer kann ``summary`` uebergeben (dieselbe
    Referenz wird befuellt), damit er die Bilanz AUCH hat, wenn die Funktion
    ueber eine ``QuellenSperre`` oder eine unerwartete Exception verlaesst —
    sonst gingen verbrauchte Requests und der Resume-Anker verloren (M7).
    ``check_cancel`` wird je Zielspiel gerufen und wirft ``JobCancelled``,
    wenn die Cancel-Marke gesetzt ist (M6).
    """
    backfill_cfg = domain["sofascore"]["backfill"]
    match_stats_cfg = domain["match_stats"]
    tournaments = {str(k): int(v) for k, v in match_stats_cfg["tournaments"].items()}
    threshold = float(match_stats_cfg["fuzzy_threshold"])
    budget = int(backfill_cfg["request_budget"])
    strip_fields = {
        str(k): [str(f) for f in v]
        for k, v in domain["cache"]["strip_fields"].items()
    }
    kombis = fenster_kombinationen(backfill_cfg["fenster"])

    if summary is None:
        summary = {}
    summary.update(
        {
            "spiele_gesamt": 0,
            "spiele_gewaermt": 0,
            "requests": 0,
            # Erfolgreiche Netz-Requests: die einzige ehrliche Basis fuer den
            # Exit-Vertrag (quell_fehler zaehlt Spiele, nicht Requests).
            "netz_ok": 0,
            "cache_treffer": 0,
            "uebersprungen_404": 0,
            # Zahl der SPIELE, die wegen erschoepftem Budget offen bleiben
            # (nicht Requests — die stehen je Endpunkt als budget_abgeschnitten).
            "spiele_budget_offen": 0,
            "quell_fehler": 0,
            "unzuordenbar": 0,
            "kollisionen": 0,
            "endpunkte": {},
            "sperre": None,
            "letztes_spiel": None,
            "fenster": sorted(f"{liga} {saison}" for liga, saison in kombis),
        }
    )
    if not kombis:
        return summary

    # Art.-9-Strip auf den Altbestand, BEVOR der erste Request rausgeht.
    sweep = sweep_cache(data_dir, strip_fields)
    if sweep["bereinigt"]:
        log.info(
            "Backfill: Cache-Sweep hat %d Datei(en) bereinigt (%d Feld(er)).",
            sweep["bereinigt"],
            sweep["felder"],
        )

    targets = round_robin(lade_zielspiele(data_dir, kombis))
    summary["spiele_gesamt"] = len(targets)
    if not targets:
        log.info(
            "Backfill: kein Spiel im Fenster (%s) — nichts zu holen.",
            ", ".join(summary["fenster"]),
        )
        return summary

    # incidents holt der Build nur fuer Spiele MIT TM-Timeline: derselbe Filter
    # hier spart die Requests, die der Build ohnehin nie stellen wuerde (N6).
    tm_game_ids = _tm_game_ids(data_dir)

    replacements = load_teamname_replacements(
        get_configs_dir() / REPLACEMENTS_FILENAME
    )
    resolver = EventResolver(data_dir)
    client = SofascoreClient(
        data_dir,
        budget,
        fetch_json,
        throttle or Throttle(float(backfill_cfg["throttle_seconds"])),
        summary,
        label="Backfill",
        abort_status=backfill_cfg["abort_on_status"],
        max_fehler_serie=int(backfill_cfg["max_fehler_serie"]),
        strip_fields=strip_fields,
    )
    season_payloads: dict[int, Any] = {}
    events_payloads: dict[tuple[int, int, int], Any] = {}
    gewaermt: list[int] = []

    log.info(
        "Backfill: %d Spiel(e) im Fenster (%s), Budget %d Request(s), "
        "Drossel %.1f s — Round-Robin ueber Liga mal Saison.",
        len(targets),
        ", ".join(summary["fenster"]),
        budget,
        float(backfill_cfg["throttle_seconds"]),
    )

    def _budget_stop(index: int) -> None:
        # budget_offen zaehlt SPIELE ab dem AKTUELLEN Index: das gerade halb
        # geholte Spiel gehoert dazu, nicht erst das naechste (M2).
        summary["spiele_budget_offen"] = len(targets) - index
        log.info(
            "Backfill: Budget (%d) erschoepft — %d Spiel(e) bleiben fuer den "
            "naechsten Lauf (Resume kostet fuer bereits geholte Spiele null "
            "Requests).",
            budget,
            summary["spiele_budget_offen"],
        )

    try:
        for index, game in enumerate(targets):
            if check_cancel is not None:
                check_cancel()
            if client.budget_erschoepft:
                _budget_stop(index)
                break

            tournament_id = tournaments[game.competition_id]
            if tournament_id not in season_payloads:
                payload, status = client.get(
                    f"{SOFASCORE_API}/unique-tournament/{tournament_id}/seasons",
                    f"seasons_{tournament_id}.json",
                    is_valid_seasons,
                )
                if status == "kein_budget":
                    _budget_stop(index)
                    break
                season_payloads[tournament_id] = payload
            seasons = season_payloads[tournament_id]
            if seasons is None:
                summary["quell_fehler"] += 1
                continue
            season_id = resolve_season_id(seasons, game.season)
            if season_id is None:
                summary["unzuordenbar"] += 1
                continue

            events_key = (tournament_id, season_id, game.round_number)
            if events_key not in events_payloads:
                payload, status = client.get(
                    f"{SOFASCORE_API}/unique-tournament/{tournament_id}"
                    f"/season/{season_id}/events/round/{game.round_number}",
                    f"events_{tournament_id}_{season_id}_r{game.round_number}.json",
                    is_valid_events,
                )
                if status == "kein_budget":
                    _budget_stop(index)
                    break
                events_payloads[events_key] = payload
                if payload is not None:
                    resolver.merke_events(payload["events"])
            round_events = events_payloads[events_key]
            if round_events is None:
                summary["quell_fehler"] += 1
                continue

            event_id, _event = resolve_event(
                resolver, game, round_events["events"], threshold, replacements
            )
            if event_id is None:
                summary["unzuordenbar"] += 1
                continue

            # ALLE Endpunkte, die der Build nutzt — incidents nur, wenn der
            # Build sie fuer dieses Spiel auch holte (TM-Timeline vorhanden).
            vollstaendig = True
            budget_aus = False
            for endpunkt, validator in BACKFILL_ENDPUNKTE:
                if (
                    endpunkt == "incidents"
                    and tm_game_ids is not None
                    and game.game_id not in tm_game_ids
                ):
                    continue
                _payload, status = client.get(
                    f"{SOFASCORE_API}/event/{event_id}/{endpunkt}",
                    f"{endpunkt}_{event_id}.json",
                    validator,
                )
                if status == "kein_budget":
                    vollstaendig = False
                    budget_aus = True
                    break
                if status == "fehler":
                    summary["quell_fehler"] += 1
                    vollstaendig = False
                # "kein_inhalt" (404) ist ein abgeschlossener Fall: die Quelle
                # hat fuer dieses Event nichts, ein Folge-Lauf fragt nie wieder.
            if budget_aus:
                _budget_stop(index)
                break
            if vollstaendig:
                summary["spiele_gewaermt"] += 1
                gewaermt.append(game.game_id)
                if summary["spiele_gewaermt"] % 25 == 0:
                    log.info(
                        "Backfill: %d von %d Spiel(en) gewaermt (%d Request(s), "
                        "%d Cache-Treffer).",
                        summary["spiele_gewaermt"],
                        len(targets),
                        summary["requests"],
                        summary["cache_treffer"],
                    )
    except QuellenSperre as exc:
        # letztes_spiel nennt nur ein vollstaendig gewaermtes Spiel mit noch
        # gueltiger Zuordnung (N5): nie eines, dessen event-id hinterher
        # kollidierte.
        summary["sperre"] = sperre_bilanz(
            exc, client, _letztes_gueltiges_spiel(gewaermt, resolver)
        )
        raise
    finally:
        summary["endpunkte"] = client.endpunkte
        summary["netz_ok"] = client.netz_ok
        summary["kollisionen"] = len(resolver.kollidierte_events)
        summary["letztes_spiel"] = _letztes_gueltiges_spiel(gewaermt, resolver)
        # Zuordnung IMMER persistieren (M5): auch bei Sperre oder unerwarteter
        # Exception liegen die Payloads schon auf Platte, die gefuzzten
        # Zuordnungen duerfen nicht verloren gehen.
        resolver.save()
    return summary


def _bilanz_text(summary: dict[str, Any]) -> str:
    return (
        f"{summary.get('spiele_gewaermt', 0)} von "
        f"{summary.get('spiele_gesamt', 0)} Spiel(en) vollstaendig gewaermt "
        f"(statistics, graph, incidents, lineups, shotmap); {summary.get('requests', 0)} "
        f"Request(s), {summary.get('cache_treffer', 0)} Cache-Treffer, "
        f"{summary.get('spiele_budget_offen', 0)} Spiel(e) wegen Budget offen, "
        f"{summary.get('quell_fehler', 0)} Quell-Fehler, "
        f"{summary.get('unzuordenbar', 0)} unzuordenbar."
    )


def run_backfill(
    data_dir: Path,
    jobs_config: JobsConfig,
    *,
    job_id: str | None = None,
    fetch_json: Callable[[str], Any] = default_fetch_json,
    throttle: Throttle | None = None,
) -> int:
    """Fuehrt den Backfill-Job aus (CLI-Prozess = Job-Prozess, AD-6).

    Exit-Codes: 0 succeeded, 1 failed. Der Quellen-Status ist NIE ``ok``, wenn
    kein einziger Abruf nutzbar war — dann ist er ``fehler`` (source_failed)
    und der Job ``failed``. Auch eine unerwartete Exception laesst die Quelle
    nie auf ``laeuft`` stehen.
    """
    from .build import load_domain_config

    if job_id is None:
        job_id = new_job_id()

    # JobRunner.start() VOR der Fenster- und Config-Pruefung (M8): der Aufrufer
    # pollt data/jobs/<job-id>/status.json — ein leeres Fenster oder eine
    # kaputte Config darf ihn nie ins Leere pollen lassen, der Job endet immer
    # mit finish_succeeded/finish_failed.
    runner = JobRunner(
        data_dir,
        job_id,
        job_type="backfill",
        source_names=[QUELLE],
        heartbeat_seconds=jobs_config.heartbeat_seconds,
        pid=os.getpid(),
    )
    runner.attach_log_file()
    runner.start()
    log.info("Backfill-Job %s gestartet (PID %d).", job_id, os.getpid())

    try:
        domain = load_domain_config()
    except SnapshotError as exc:
        runner.finish_failed(str(exc))
        print(str(exc))
        return 1

    fenster = domain["sofascore"]["backfill"]["fenster"]
    if not fenster:
        message = (
            "Kein Backfill-Fenster konfiguriert (sofascore.backfill.fenster ist "
            "leer). Nichts zu holen."
        )
        runner.finish_succeeded(message)
        print(message)
        return 0

    runner.set_running("backfill")

    t0 = time.monotonic()
    # Der Aufrufer haelt die Referenz: die Bilanz (verbrauchte Requests,
    # letztes Spiel, Endpunkte) ueberlebt auch eine Sperre oder Exception aus
    # backfill_fenster, statt als requests=0 verloren zu gehen (M7).
    summary: dict[str, Any] = {}
    try:
        with pipeline_lock(data_dir, owner=f"job:{job_id}"):
            runner.source_started(QUELLE)
            with runner.capture_source_log() as capture:
                try:
                    backfill_fenster(
                        data_dir,
                        domain=domain,
                        fetch_json=fetch_json,
                        throttle=throttle,
                        summary=summary,
                        check_cancel=lambda: runner.check_cancel("backfill"),
                    )
                except JobCancelled as exc:
                    # Cancel wirkt an der Zielspiel-Grenze (M6): der Lauf ist
                    # resumierbar (Cache-first), die verbrauchte Bilanz zaehlt.
                    message = f"Backfill abgebrochen: {exc} {_bilanz_text(summary)}"
                    runner.source_finished(
                        QUELLE,
                        status=SOURCE_FAILED,
                        message=message,
                        requests=summary.get("requests", 0),
                        duration_s=time.monotonic() - t0,
                        protokoll=capture.lines,
                    )
                    runner.finish_cancelled(message)
                    log.info("Backfill-Job %s abgebrochen: %s", job_id, message)
                    print(message)
                    return 1
                except QuellenSperre as exc:
                    # Die Quelle sperrt: der Lauf ist nicht abgeschlossen und
                    # meldet das auch so. Ein "ok" waere eine Luege.
                    message = f"Backfill gestoppt: {exc} {_bilanz_text(summary)}"
                    runner.source_finished(
                        QUELLE,
                        status=SOURCE_FAILED,
                        message=message,
                        requests=summary.get("requests", 0),
                        duration_s=time.monotonic() - t0,
                        protokoll=capture.lines,
                    )
                    runner.finish_failed(message)
                    log.warning("Backfill-Job %s: %s", job_id, message)
                    print(message)
                    return 1
                except Exception as exc:  # noqa: BLE001 — Endzustand ist Vertrag
                    message = (
                        f"Backfill unerwartet fehlgeschlagen "
                        f"({type(exc).__name__}): {exc}"
                    )
                    runner.source_finished(
                        QUELLE,
                        status=SOURCE_FAILED,
                        message=message,
                        requests=summary.get("requests", 0),
                        duration_s=time.monotonic() - t0,
                        protokoll=capture.lines,
                    )
                    runner.finish_failed(message)
                    log.exception("Backfill-Job %s: %s", job_id, message)
                    print(message)
                    return 1
                # Fehler- und Exit-Vertrag: wurde kein einziges Spiel gewaermt,
                # obwohl es welche zu holen gab (und es kein Budget-Stopp war),
                # ist die Quelle source_failed und der Job failed — nie ok
                # (M1: zwei erfolgreiche Discovery-Requests sind kein Erfolg).
                kein_erfolg = (
                    summary["spiele_gewaermt"] == 0
                    and summary["spiele_gesamt"] > 0
                    and not summary["spiele_budget_offen"]
                )
                bilanz = _bilanz_text(summary)
                if kein_erfolg:
                    message = (
                        "Backfill fehlgeschlagen: kein einziges Spiel gewaermt "
                        f"({summary['quell_fehler']} Quell-Fehler, "
                        f"{summary['unzuordenbar']} unzuordenbar, "
                        f"{summary['requests']} Request(s)). {bilanz}"
                    )
                    runner.source_finished(
                        QUELLE,
                        status=SOURCE_FAILED,
                        message=message,
                        requests=summary["requests"],
                        duration_s=time.monotonic() - t0,
                        protokoll=capture.lines,
                    )
                    runner.finish_failed(message)
                    log.error("Backfill-Job %s: %s", job_id, message)
                    print(message)
                    return 1
                status = (
                    SOURCE_BUDGET_STOP if summary["spiele_budget_offen"] else SOURCE_OK
                )
                runner.source_finished(
                    QUELLE,
                    status=status,
                    message=bilanz,
                    requests=summary["requests"],
                    duration_s=time.monotonic() - t0,
                    protokoll=capture.lines,
                )
    except PipelineLockError as exc:
        # Das Lock haelt ein anderer Lauf: die Quelle wurde nie gestartet und
        # steht deshalb weiter auf "ausstehend", nie auf "laeuft".
        runner.finish_failed(str(exc))
        print(str(exc))
        return 1

    message = f"Backfill abgeschlossen: {_bilanz_text(summary)}"
    runner.finish_succeeded(message)
    log.info("Backfill-Job %s: %s", job_id, message)
    print(message)
    return 0
