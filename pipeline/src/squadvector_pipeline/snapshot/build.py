"""Snapshot-Build (AD-2): Staging, DuckDB-Namensraeume, Manifest, Aktivierung.

Der Build liest den inventarisierten Bestand aus ``data/raw/`` (die
Inventur-DuckDB wird nur ATTACH READ_ONLY geoeffnet). Der Mapping-Ingest
(FR-46) schreibt dagegen beim Erst-Lauf selbst nach ``data/raw/``: die
Transfermarkt- und reep-Spiegel werden cache-first geladen — der allererste
Build braucht dafuer Netz, danach laeuft alles aus dem Cache. Fehlt beides
(kein Cache, kein Netz), bricht der Build mit deutscher Meldung ab.
Geschrieben werden die ``meta``-Tabellen (coverage, coverage_levels,
sources, parameters, findings) plus Register-/Mapping-Tabellen in ``core``
und ``stats``; ``ml`` bleibt leerer Namensraum mit Schema-Marker. Gebaut
wird in ``data/snapshots/.staging/`` (fuer die API unsichtbar), der Wechsel
nach ``data/snapshots/<laufnr>_<datum>/`` ist ein rename im selben
Dateisystem, die Aktivierung der letzte Schritt. Das DQ-Gate (FR-48,
``dq.py``) sitzt genau davor: kritische Befunde blockieren den rename, der
Snapshot bleibt in Staging und ``active.json`` unveraendert.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator

import duckdb
import yaml

from squadvector_core import get_configs_dir
from squadvector_core.schema import (
    ACTIVE_POINTER_FILENAME,
    EXAMPLE_POINTER_FILENAME,
    MANIFEST_FILENAME,
    MODELS_DIRNAME,
    SNAPSHOT_DB_FILENAME,
    SNAPSHOT_SCHEMA_VERSION,
    PointerError,
    SnapshotManifest,
    parse_manifest,
    read_pointer,
)

from ..inventory.adapters.base import InventoryError
from ..inventory.report import (
    ReportStore,
    inventory_league_names,
    new_run_id,
    sofascore_cache_stand,
    sofascore_coverage_rows,
    transfermarkt_cache_stand,
    transfermarkt_coverage_rows,
)
from ..jobs import pipeline_lock
from ..mapping import run_mapping_step
from ..mapping.engine import validate_mapping_config
from ..mapping.report import append_source_map_rows
from . import SnapshotError
from .activate import VERSION_PATTERN, activate, fsync_dir, snapshots_dir, staging_dir
from .beispiel import (
    BEISPIEL_CONFIG_FILENAME,
    load_beispiel_config,
    run_beispiel_step,
)
from .dq import run_dq_gate, validate_dq_config
from .feature_views import run_feature_views_step, validate_feature_views_config
from .game_events import (
    run_game_events_step,
    validate_game_events_config,
    validate_momentum_config,
)
from .lineups import run_lineups_step
from .match_stats import (
    REPLACEMENTS_FILENAME,
    fenster_kombinationen,
    load_teamname_replacements,
    run_match_stats_step,
    validate_bild_templates_config,
    validate_cache_config,
    validate_match_stats_config,
    validate_sofascore_config,
    validate_statistik_kategorien_config,
)
from .momentum_calibration import run_momentum_calibration_step
from .player_stats import (
    pruefe_null_semantics_disjunkt,
    run_player_stats_step,
    validate_pools_config,
    validate_positionsgruppen_config,
    validate_rating_config,
    validate_spalten_klassen_config,
)
from .shotmap import run_shotmap_step
from .weather import GEOCODES_FILENAME, load_stadion_geocodes, run_weather_step
from .zuordnung import EventResolver

log = logging.getLogger("squadvector.snapshot")

# Phasen-Hook des Build (AD-6): der Refresh-Job meldet darueber Phasenwechsel
# und pollt die Cancel-Marke. cancellable=False heisst: das DQ-Gate ist
# entschieden, der Point of no Return ueberschritten.
PhaseCallback = Callable[[str, bool], None]


@dataclass(frozen=True)
class BuildResult:
    snapshot_id: str
    path: Path
    manifest: SnapshotManifest


class _UniqueKeyLoader(yaml.SafeLoader):
    """SafeLoader, der doppelte Mapping-Keys ablehnt statt still zu ueberschreiben.

    YAML-Standardverhalten waere "letzter gewinnt": ein doppelter dq-Block
    wuerde Schwellen kommentarlos verwerfen.
    """

    def construct_mapping(self, node: yaml.Node, deep: bool = False) -> dict[Any, Any]:
        seen: set[Any] = set()
        for key_node, _value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            try:
                duplicate = key in seen
            except TypeError:
                continue  # unhashbare Keys lehnt der SafeLoader selbst ab
            if duplicate:
                raise yaml.MarkedYAMLError(
                    problem=f"doppelter Schluessel '{key}' im Mapping",
                    problem_mark=key_node.start_mark,
                )
            seen.add(key)
        return super().construct_mapping(node, deep=deep)


def load_domain_config() -> dict[str, Any]:
    """Laedt und validiert configs/domain.yaml (einzige Schwellen-Quelle, AR-13)."""
    path = get_configs_dir() / "domain.yaml"
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise SnapshotError(
            f"configs/domain.yaml fehlt oder ist nicht lesbar ({path}): {exc}"
        ) from exc
    try:
        data = yaml.load(raw, Loader=_UniqueKeyLoader)  # noqa: S506 — SafeLoader-Subklasse
    except yaml.YAMLError as exc:
        raise SnapshotError(f"configs/domain.yaml ist kein gueltiges YAML: {exc}") from exc
    if not isinstance(data, dict):
        raise SnapshotError("configs/domain.yaml: erwartet ein Mapping auf oberster Ebene.")

    coverage = data.get("coverage")
    if not isinstance(coverage, dict):
        raise SnapshotError("configs/domain.yaml: Abschnitt 'coverage' fehlt.")
    for key in ("voll", "teilweise"):
        value = coverage.get(key)
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not 0 <= value <= 1:
            raise SnapshotError(
                f"configs/domain.yaml: coverage.{key} muss eine Zahl zwischen 0 und 1 sein."
            )
    if coverage["voll"] < coverage["teilweise"]:
        raise SnapshotError(
            "configs/domain.yaml: coverage.voll darf nicht unter coverage.teilweise liegen."
        )

    keep_last = data.get("snapshot_keep_last")
    if not isinstance(keep_last, int) or isinstance(keep_last, bool) or keep_last < 1:
        raise SnapshotError(
            "configs/domain.yaml: snapshot_keep_last muss eine Ganzzahl >= 1 sein."
        )
    # Wettbewerbs-Anzeige-Sortierung (Story 2.1, AR-13): kuratierte Codes,
    # Unkonfiguriertes sortiert die API alphabetisch dahinter.
    _validate_competitions_config(data)
    # DQ-Schwellen (FR-48): kaputte dq-Sektion bricht vor den Checks ab.
    validate_dq_config(data)
    # Mapping-Schwellen (FR-46, AR-13): gleiche Haerte wie dq.
    validate_mapping_config(data)
    # Match-Statistiken (Story 2.3): Budget und Join-Schwelle, gleiche Haerte.
    validate_match_stats_config(data)
    # Team-Statistik-Kategorien und Bild-Hotlink-Vorlagen (Story 10.4): der
    # volle Kategorie-Katalog mit Gruppen und die Foto-/Wappen-URL-Vorlagen,
    # gleiche Haerte (AR-13/AR-12).
    validate_statistik_kategorien_config(data)
    validate_bild_templates_config(data)
    # Event-Timeline und Momentum (Story 2.4): Budget bzw. Fenster/Gewichte/
    # Glaettung, gleiche Haerte.
    validate_game_events_config(data)
    validate_momentum_config(data)
    # Quellen-Disziplin und Roh-Cache (Story 10.1): Backfill-Budget, Drossel,
    # Sperr-Codes, Fenster-Stufen (Ligen gegen match_stats.tournaments, NICHT
    # gegen mapping.register.competitions: L2/L3 stehen im Register, haben
    # aber keinen Spiel-Spine im TM-Dataset) und die Art.-9-Strip-Felder.
    # Gleiche Haerte.
    validate_sofascore_config(data)
    validate_cache_config(data)
    # Spieler-Match-Statistik (Story 10.2): Positionsgruppen-Enum, Pools, der
    # Zero-vs-NULL-Vertrag (je Spalte genau eine Klasse, disjunkt von
    # dq.null_semantics), die Rating-Minuten-Schwelle und die Feature-View-
    # Sperrliste. Gleiche Haerte.
    validate_positionsgruppen_config(data)
    validate_pools_config(data)
    validate_spalten_klassen_config(data)
    validate_rating_config(data)
    validate_feature_views_config(data)
    pruefe_null_semantics_disjunkt(data)
    return data


def _validate_competitions_config(data: dict[str, Any]) -> None:
    competitions = data.get("competitions")
    if not isinstance(competitions, dict):
        raise SnapshotError(
            "configs/domain.yaml: Abschnitt 'competitions' fehlt oder ist kein Mapping."
        )
    allowed = {"display_order", "display_names"}
    unknown = sorted(str(k) for k in competitions if k not in allowed)
    if unknown:
        raise SnapshotError(
            f"configs/domain.yaml: competitions.{unknown[0]} ist unbekannt. "
            "Erlaubt: display_order, display_names."
        )
    display_order = competitions.get("display_order")
    if (
        not isinstance(display_order, list)
        or not display_order
        or not all(isinstance(c, str) and c.strip() for c in display_order)
    ):
        raise SnapshotError(
            "configs/domain.yaml: competitions.display_order muss eine "
            "nicht-leere Liste von Wettbewerbs-Codes sein."
        )
    if len(set(display_order)) != len(display_order):
        raise SnapshotError(
            "configs/domain.yaml: competitions.display_order enthaelt "
            "doppelte Wettbewerbs-Codes."
        )
    # Tippfehler-Schutz: ein Code ausserhalb des Register-Scopes wuerde die
    # kuratierte Sortierung sonst still ins alphabetische Ende rutschen lassen.
    register = data.get("mapping", {}).get("register", {})
    register_codes = {str(c) for c in register.get("competitions", [])}
    if register_codes:
        outside = sorted(set(display_order) - register_codes)
        if outside:
            raise SnapshotError(
                f"configs/domain.yaml: competitions.display_order enthaelt "
                f"Codes ausserhalb von mapping.register.competitions: "
                f"{', '.join(outside)}."
            )
    display_names = competitions.get("display_names")
    if display_names is not None:
        if not isinstance(display_names, dict) or not all(
            isinstance(k, str)
            and k.strip()
            and isinstance(v, str)
            and v.strip()
            for k, v in display_names.items()
        ):
            raise SnapshotError(
                "configs/domain.yaml: competitions.display_names muss ein "
                "Mapping Code -> Anzeigename sein."
            )
        if register_codes:
            outside = sorted(set(display_names) - register_codes)
            if outside:
                raise SnapshotError(
                    f"configs/domain.yaml: competitions.display_names enthaelt "
                    f"Codes ausserhalb von mapping.register.competitions: "
                    f"{', '.join(outside)}."
                )


def _clean_staging(data_dir: Path) -> None:
    """Raeumt verwaiste Staging-Verzeichnisse (Build-Abbrueche) beim Start.

    Die Logzeile macht das Raeumen nachvollziehbar: hier verschwinden auch
    DQ-blockierte Snapshots samt Befundbericht (Forensik), nie kommentarlos.
    """
    root = staging_dir(data_dir)
    if not root.is_dir():
        return
    for entry in root.iterdir():
        if entry.is_dir():
            shutil.rmtree(entry)
        else:
            entry.unlink()
        log.info(
            "Staging-Rest %s geraeumt (Abbruch oder DQ-blockierter Build).", entry.name
        )


def _protected_versions(data_dir: Path) -> set[str]:
    """Aktive und Beispiel-Version sind nie loeschbar (AD-2)."""
    protected: set[str] = set()
    root = snapshots_dir(data_dir)
    for name in (ACTIVE_POINTER_FILENAME, EXAMPLE_POINTER_FILENAME):
        try:
            version = read_pointer(root / name)
        except PointerError as exc:
            # Unlesbarer Pointer: der Loeschschutz ist nicht bestimmbar,
            # die Aufbewahrung bricht ab statt etwas freizugeben.
            raise SnapshotError(
                f"Aufbewahrung abgebrochen, {name} ist unlesbar und der "
                f"Loeschschutz nicht bestimmbar: {exc}"
            ) from exc
        if version:
            protected.add(version)
    return protected


def _apply_retention(data_dir: Path, keep_last: int) -> list[str]:
    """Loescht alte Versionen beim Build-Start: die letzten N bleiben."""
    root = snapshots_dir(data_dir)
    if not root.is_dir():
        return []
    versions = sorted(
        p.name for p in root.iterdir() if p.is_dir() and VERSION_PATTERN.match(p.name)
    )
    protected = _protected_versions(data_dir)
    # Die Aufbewahrung greift nur beim Build-Start: nach einem Build liegen
    # deshalb transient keep_last + 1 Versionen — gewollt.
    removable = [v for v in versions[:-keep_last] if v not in protected]
    for version in removable:
        shutil.rmtree(root / version)
    return removable


def _next_snapshot_id(data_dir: Path, cutoff: datetime) -> str:
    """<laufnr>_<datum>: laufnr fortlaufend ueber data/snapshots/, Datum UTC."""
    root = snapshots_dir(data_dir)
    highest = 0
    if root.is_dir():
        for entry in root.iterdir():
            match = VERSION_PATTERN.match(entry.name)
            if entry.is_dir() and match:
                highest = max(highest, int(match.group(1)))
    return f"{highest + 1:04d}_{cutoff.strftime('%Y%m%d')}"


def _as_utc_iso(value: datetime | None) -> str | None:
    """DuckDB-TIMESTAMP kommt naiv (UTC-Konvention der Inventur) zurueck."""
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def _write_snapshot_db(
    db_path: Path,
    inventory_db: Path,
    domain: dict[str, Any],
    failed_sources: Iterable[str] = (),
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Erzeugt die Snapshot-DuckDB und liefert (sources, coverage_summary)."""
    voll = float(domain["coverage"]["voll"])
    teilweise = float(domain["coverage"]["teilweise"])
    try:
        con = duckdb.connect(str(db_path))
    except duckdb.Error as exc:
        raise SnapshotError(
            f"Snapshot-DuckDB {db_path} laesst sich nicht anlegen: {exc}"
        ) from exc
    try:
        for schema in ("core", "stats", "ml", "meta"):
            con.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
        # Pfad als SQL-Literal: einfache Quotes verdoppeln (ATTACH kennt
        # keine Parameter-Bindung fuer den Pfad).
        attach_path = str(inventory_db).replace("'", "''")
        con.execute(f"ATTACH '{attach_path}' AS inv (READ_ONLY)")

        # Juengster Stand je (Quelle, Liga, Saison, Reader, Feld) — dieselbe
        # Projektion wie ReportStore.latest_coverage, plus created_at.
        con.execute(
            """
            CREATE TABLE meta.coverage AS
            SELECT source, league, season, reader, field,
                   row_count, non_null_count, fill_rate, status, created_at
            FROM (
                SELECT *, row_number() OVER (
                    PARTITION BY source, coalesce(league, ''),
                                 coalesce(season, -1), reader, field
                    ORDER BY created_at DESC, run_id DESC
                ) AS rn
                FROM inv.coverage
            )
            WHERE rn = 1
            ORDER BY source, league NULLS FIRST, season NULLS FIRST, reader, field
            """
        )

        con.execute(
            """
            CREATE TABLE meta.findings AS
            SELECT source, probe, befund, detail, created_at
            FROM (
                SELECT *, row_number() OVER (
                    PARTITION BY source, probe
                    ORDER BY created_at DESC, run_id DESC
                ) AS rn
                FROM inv.findings
            )
            WHERE rn = 1
            ORDER BY created_at
            """
        )

        # Stichtag je Quelle auf derselben Laeufe-Basis wie die Coverage:
        # der juengste Lauf, dessen Coverage-Zeilen tatsaechlich in die
        # uebernommene latest-Coverage eingeflossen sind. Quellen ohne
        # Coverage (nur Verprobung) fallen auf den juengsten ok-Lauf zurueck
        # und erscheinen mit coverage_rows 0.
        con.execute(
            """
            CREATE TABLE meta.sources AS
            WITH latest_runs AS (
                SELECT DISTINCT source, run_id
                FROM (
                    SELECT source, run_id, row_number() OVER (
                        PARTITION BY source, coalesce(league, ''),
                                     coalesce(season, -1), reader, field
                        ORDER BY created_at DESC, run_id DESC
                    ) AS rn
                    FROM inv.coverage
                )
                WHERE rn = 1
            ),
            contributing AS (
                SELECT l.source, max(r.finished_at) AS cutoff_utc
                FROM latest_runs l
                JOIN inv.runs r USING (source, run_id)
                GROUP BY l.source
            ),
            ok_runs AS (
                SELECT source, max(finished_at) AS cutoff_utc
                FROM inv.runs WHERE status = 'ok' GROUP BY source
            ),
            cov AS (
                SELECT source, count(*) AS coverage_rows
                FROM meta.coverage GROUP BY source
            ),
            all_sources AS (
                SELECT source FROM ok_runs
                UNION
                SELECT source FROM cov
                UNION
                SELECT DISTINCT source FROM meta.findings
            )
            SELECT s.source,
                   coalesce(k.cutoff_utc, o.cutoff_utc) AS cutoff_utc,
                   coalesce(c.coverage_rows, 0) AS coverage_rows
            FROM all_sources s
            LEFT JOIN contributing k USING (source)
            LEFT JOIN ok_runs o USING (source)
            LEFT JOIN cov c USING (source)
            ORDER BY s.source
            """
        )

        # Dreistufige Coverage-Matrix (Aggregationsregel im Build, nie im
        # Frontend): voll, wenn alle Kernfeld-Zeilen der Kombination die
        # voll-Grenze erreichen; fehlt, wenn kein Feld die teilweise-Grenze
        # erreicht (auch: keine Zeilen, fill_rate ueberall NULL); sonst
        # teilweise. Beide Grenzen kommen aus configs/domain.yaml (AR-13).
        con.execute(
            """
            CREATE TABLE meta.coverage_levels AS
            SELECT source, league, season,
                   count(*) AS fields_total,
                   count(*) FILTER (
                       WHERE fill_rate IS NOT NULL AND fill_rate >= ?
                   ) AS fields_full,
                   CASE
                       WHEN count(*) FILTER (
                           WHERE fill_rate IS NOT NULL AND fill_rate >= ?
                       ) = 0 THEN 'fehlt'
                       WHEN count(*) FILTER (
                           WHERE fill_rate IS NOT NULL AND fill_rate >= ?
                       ) = count(*) THEN 'voll'
                       ELSE 'teilweise'
                   END AS level
            FROM meta.coverage
            GROUP BY source, league, season
            ORDER BY source, league NULLS FIRST, season NULLS FIRST
            """,
            [voll, teilweise, voll],
        )

        # source_failed-Kennzeichnung (FR-47, UX-DR3): Quellen, deren
        # Refresh-Lauf fehlgeschlagen ist, werden in der Matrix als Flag
        # ausgewiesen — die Stufe bleibt (bestehendes Absenz-Muster, kein
        # neues Enum). Ohne Refresh-Kontext bleibt das Flag ueberall false.
        con.execute(
            "ALTER TABLE meta.coverage_levels ADD COLUMN source_failed BOOLEAN DEFAULT FALSE"
        )
        failed = sorted(set(failed_sources))
        if failed:
            placeholders = ", ".join("?" for _ in failed)
            con.execute(
                f"UPDATE meta.coverage_levels SET source_failed = TRUE "
                f"WHERE source IN ({placeholders})",
                failed,
            )
            # Fehlgeschlagene Quellen ohne eigene Coverage-Zeilen (z. B.
            # transfermarkt vor der ersten Inventur) bekommen eine
            # Fallback-Zeile: das Flag darf nie unsichtbar verschwinden.
            for source in failed:
                exists = con.execute(
                    "SELECT count(*) FROM meta.coverage_levels WHERE source = ?",
                    [source],
                ).fetchone()[0]
                if not exists:
                    con.execute(
                        "INSERT INTO meta.coverage_levels "
                        "(source, league, season, fields_total, fields_full, "
                        "level, source_failed) "
                        "VALUES (?, NULL, NULL, 0, 0, 'fehlt', TRUE)",
                        [source],
                    )

        con.execute(
            "CREATE TABLE meta.parameters (key VARCHAR NOT NULL, value_json VARCHAR NOT NULL)"
        )
        # YAML kann Werte liefern, die JSON nicht kennt (z. B. Datumstypen):
        # dann deutscher Config-Fehler statt Traceback.
        try:
            dq_json = json.dumps(domain["dq"], ensure_ascii=False)
            mapping_json = json.dumps(domain["mapping"], ensure_ascii=False)
            competitions_json = json.dumps(domain["competitions"], ensure_ascii=False)
            match_stats_json = json.dumps(domain["match_stats"], ensure_ascii=False)
            statistik_kategorien_json = json.dumps(
                domain["statistik_kategorien"], ensure_ascii=False
            )
            bild_templates_json = json.dumps(domain["bild_templates"], ensure_ascii=False)
            game_events_json = json.dumps(domain["game_events"], ensure_ascii=False)
            momentum_json = json.dumps(domain["momentum"], ensure_ascii=False)
            sofascore_json = json.dumps(domain["sofascore"], ensure_ascii=False)
            cache_json = json.dumps(domain["cache"], ensure_ascii=False)
            positionsgruppen_json = json.dumps(domain["positionsgruppen"], ensure_ascii=False)
            pools_json = json.dumps(domain["pools"], ensure_ascii=False)
            spalten_klassen_json = json.dumps(domain["spalten_klassen"], ensure_ascii=False)
            rating_json = json.dumps(domain["rating"], ensure_ascii=False)
            feature_views_json = json.dumps(domain["feature_views"], ensure_ascii=False)
        except (TypeError, ValueError) as exc:
            raise SnapshotError(
                f"configs/domain.yaml: dq-/mapping-/competitions-/match_stats-/"
                f"statistik_kategorien-/bild_templates-/game_events-/momentum-/"
                f"sofascore-/cache-/positionsgruppen-/pools-/spalten_klassen-/"
                f"rating-/feature_views-Sektion nicht JSON-serialisierbar: {exc}"
            ) from exc
        con.executemany(
            "INSERT INTO meta.parameters (key, value_json) VALUES (?, ?)",
            [
                ["coverage.voll", json.dumps(voll)],
                ["coverage.teilweise", json.dumps(teilweise)],
                ["snapshot_keep_last", json.dumps(domain["snapshot_keep_last"])],
                ["dq", dq_json],
                ["mapping", mapping_json],
                # Kuratierte Wettbewerbs-Sortierung (Story 2.1): die API liest
                # zur Laufzeit nur den Snapshot, nie die Live-Config.
                ["competitions", competitions_json],
                # Statistik-Budget und Join-Schwelle (Story 2.3, AR-13).
                ["match_stats", match_stats_json],
                # Voller Team-Kategorie-Katalog mit Gruppen und die Bild-
                # Hotlink-Vorlagen (Foto/Wappen, Story 10.4, AR-13/AR-12).
                ["statistik_kategorien", statistik_kategorien_json],
                ["bild_templates", bild_templates_json],
                # Event-Budget und Momentum-Parameter (Story 2.4, AR-13).
                ["game_events", game_events_json],
                ["momentum", momentum_json],
                # Backfill-Budget, Drossel, Sperr-Codes, Fenster und die
                # Art.-9-Strip-Felder (Story 10.1, AR-13).
                ["sofascore", sofascore_json],
                ["cache", cache_json],
                # Spieler-Match-Statistik (Story 10.2): Positionsgruppen, Pools,
                # Zero-vs-NULL-Vertrag, Rating-Schwelle, Feature-Sperrliste.
                ["positionsgruppen", positionsgruppen_json],
                ["pools", pools_json],
                ["spalten_klassen", spalten_klassen_json],
                ["rating", rating_json],
                ["feature_views", feature_views_json],
            ],
        )

        sources = [
            {
                "source": row[0],
                "cutoff_utc": _as_utc_iso(row[1]),
                "coverage_rows": int(row[2]),
            }
            for row in con.execute(
                "SELECT source, cutoff_utc, coverage_rows FROM meta.sources ORDER BY source"
            ).fetchall()
        ]
        coverage_rows = con.execute("SELECT count(*) FROM meta.coverage").fetchone()[0]
        level_counts = dict(
            con.execute(
                "SELECT level, count(*) FROM meta.coverage_levels GROUP BY level"
            ).fetchall()
        )
        summary = {
            "rows": int(coverage_rows),
            "combinations": int(sum(level_counts.values())),
            "voll": int(level_counts.get("voll", 0)),
            "teilweise": int(level_counts.get("teilweise", 0)),
            "fehlt": int(level_counts.get("fehlt", 0)),
        }
        return sources, summary
    except duckdb.Error as exc:
        raise SnapshotError(f"Snapshot-DuckDB {db_path}: Build fehlgeschlagen: {exc}") from exc
    finally:
        con.close()


@contextmanager
def _noop_lock() -> Iterator[None]:
    """Platzhalter, wenn der Aufrufer (Refresh-Job) das Lock schon haelt."""
    yield


def _melde_coverage(
    store: ReportStore,
    source: str,
    stand: datetime | None,
    baue_zeilen: Callable[[str, datetime], list[dict[str, Any]]],
) -> int:
    """Eine Quellen-Coverage in den append-only Inventur-Report melden.

    Idempotenz-Guard: ein Build, der denselben Datenstand (``stand``) meldet,
    schreibt keine zweite Runde. ``stand`` ist der Datenstand des Rohbestands
    (juengste Mtime), NIE die Bauzeit — sonst saehe ein Wochen altes Dataset
    bei jedem Build frisch aus.
    """
    if stand is None:
        return 0
    bekannt = store.latest_coverage_created_at(source)
    # Die Report-DB haelt TIMESTAMP UTC-naiv (siehe report._utc_naive).
    if bekannt is not None and bekannt >= stand.replace(tzinfo=None):
        return 0
    run_id = new_run_id()
    rows = baue_zeilen(run_id, stand)
    if not rows:
        return 0
    store.record_run(
        {
            "run_id": run_id,
            "source": source,
            "status": "ok",
            "message": (
                "Coverage-Meldung aus dem Rohbestand (kein Abruf-Lauf, "
                "0 Requests)."
            ),
            "requests": 0,
            "started_at": stand,
            "finished_at": stand,
        }
    )
    store.record_coverage(rows)
    log.info(
        "Coverage: %d %s-Zeile(n) je Reader, Liga und Saison gemeldet "
        "(Datenstand des Rohbestands: %s).",
        len(rows),
        source,
        stand.isoformat(),
    )
    return len(rows)


def melde_sofascore_coverage(data_dir: Path, tournaments: dict[str, int]) -> int:
    """Sofascore- UND Transfermarkt-Coverage in den Inventur-Report melden.

    Laeuft VOR ``_write_snapshot_db``: dort entstehen meta.coverage und
    meta.sources aus ``inv.coverage``. Wer erst danach meldet, landet erst im
    Folge-Build — der erzeugende Snapshot truege weiterhin coverage_rows 0 und
    die Zahlen beschrieben immer den vorherigen Lauf.

    Beide Quellen melden ihre Felder ueber DENSELBEN Inventur-Pfad, sodass
    meta.coverage Zeilen je Quelle, Endpunkt, Liga und Saison traegt und
    meta.sources echte coverage_rows fuehrt statt 0 (Intent-Contract). Das
    Liga-Vokabular (GER-Bundesliga statt L1) kommt aus dem Inventur-Adapter,
    damit meta.coverage_levels die Bundesliga nicht doppelt fuehrt.
    """
    store = ReportStore(data_dir)
    if not store.exists():
        return 0
    league_names = inventory_league_names()
    seasons = sorted({int(s) for s in _inventory_seasons(store)})
    gesamt = _melde_coverage(
        store,
        "sofascore",
        sofascore_cache_stand(data_dir),
        lambda run_id, stand: sofascore_coverage_rows(
            data_dir, tournaments, league_names, run_id=run_id, created_at=stand
        ),
    )
    gesamt += _melde_coverage(
        store,
        "transfermarkt",
        transfermarkt_cache_stand(data_dir),
        lambda run_id, stand: transfermarkt_coverage_rows(
            data_dir, league_names, seasons, run_id=run_id, created_at=stand
        ),
    )
    return gesamt


def _inventory_seasons(store: ReportStore) -> set[int]:
    """Saisons des Inventur-Scopes (configs/inventory.yaml, Default-Scope).

    Die TM-Coverage meldet nur die inventarisierten Saisons; ein leeres
    Ergebnis faellt auf den bekannten Default-Scope zurueck, damit die Meldung
    nie an einer fehlenden Config still verschwindet.
    """
    import yaml

    from squadvector_core.config import get_configs_dir

    try:
        data = yaml.safe_load(
            (get_configs_dir() / "inventory.yaml").read_text(encoding="utf-8")
        )
    except (OSError, yaml.YAMLError):
        data = None
    default = (((data or {}).get("seasons") or {}).get("default")) if isinstance(
        data, dict
    ) else None
    if isinstance(default, list) and default:
        return {int(s) for s in default if isinstance(s, int) and not isinstance(s, bool)}
    return {2021, 2022, 2023, 2024, 2025}


def _momentum_quellseitig_leer(
    graph_leer: set[int],
    shotmap_leer: set[int],
    mit_momentum_reihe: set[int],
    mit_schuessen: set[int],
) -> set[int]:
    """Spiele, die NIE eine game_momentum-Reihe bekommen koennen (M3).

    Der Completeness-Nenner darf ein Spiel nur ausschliessen, wenn es
    quellseitig leer ist, nicht schon bei der blossen Marker-Schnittmenge:
    ein Spiel mit leerem Graph, aber Shotmap-Inhalt ohne nutzbare Schuesse
    (kein Impuls, keine Fallback-Reihe) wuerde sonst im Nenner haengen bleiben
    und die Coverage druecken. Ausgeschlossen wird ein Spiel genau dann, wenn
    der Graph quellseitig leer ist UND kein Fallback moeglich war: es hat keine
    Momentum-Reihe erzeugt UND die Shotmap ist entweder ebenfalls leer oder
    lieferte Schuesse, die keine Reihe ergaben. Ein Spiel, das eine Reihe
    erzeugt hat, steht ohnehin im Zaehler; ein Spiel mit noch ungeholter Quelle
    (Budget) bleibt im Nenner (ein kuenftiger Build fuellt es).
    """
    return {
        game_id
        for game_id in graph_leer
        if game_id not in mit_momentum_reihe
        and (game_id in shotmap_leer or game_id in mit_schuessen)
    }


def _phasen_bilanz(summary: dict[str, Any]) -> dict[str, Any]:
    """Request- und Sperr-Bilanz einer Sofascore-Phase fuers Manifest.

    Eindeutige Einheiten (N4): ``spiele_offen`` zaehlt SPIELE, die wegen Budget
    fuer den naechsten Lauf offen bleiben; die Request-Einheit steht je Endpunkt
    unter ``endpunkte.<endpunkt>.budget_abgeschnitten``. Beide nicht mehr gleich
    ``budget_*`` nennen, sonst mischt das Manifest Spiele und Requests.
    """
    return {
        "quelle": "sofascore",
        "requests": int(summary.get("requests", 0)),
        "cache_treffer": int(summary.get("cache_treffer", 0)),
        "spiele_offen": int(summary.get("budget_offen", 0)),
        "endpunkte": summary.get("endpunkte") or {},
        "sperre": summary.get("sperre"),
    }


def _append_zuordnung(db_path: Path, resolver: EventResolver) -> int:
    """Sofascore-Zuordnung an core.source_map_game anhaengen (INSERT ohne CREATE).

    Genau EINMAL je Build, nach beiden Sofascore-Phasen: liefe die Projektion
    je Phase, schriebe jede event-id zweimal und der kritische DQ-Duplikat-
    Check auf (source, source_entity_id) wuerde das Gate blockieren.
    """
    try:
        con = duckdb.connect(str(db_path))
    except duckdb.Error as exc:
        raise SnapshotError(
            f"Zuordnung: Staging-DB {db_path} laesst sich nicht oeffnen: {exc}"
        ) from exc
    try:
        bekannte = {
            int(row[0])
            for row in con.execute("SELECT game_id FROM core.game").fetchall()
        }
        rows = resolver.source_map_rows(bekannte)
        geschrieben = append_source_map_rows(con, "game", rows)
    except duckdb.Error as exc:
        raise SnapshotError(f"Zuordnung: Staging-DB-Fehler: {exc}") from exc
    finally:
        con.close()
    if geschrieben:
        log.info(
            "Zuordnung: %d Sofascore-Zeile(n) an core.source_map_game angehaengt "
            "(kanonisch bleibt die Transfermarkt-game_id).",
            geschrieben,
        )
    return geschrieben


def _entferne_kollidierte_stats(db_path: Path, resolver: EventResolver) -> int:
    """Loescht Sofascore-Zeilen kollidierter Spiele NACH beiden Phasen.

    Der geteilte Resolver akkumuliert die Kollisionen ueber beide Sofascore-
    Phasen (Match-Stats und Events). Entdeckt erst die Events-Phase eine
    Kollision, sind die stats.match_stats-Zeilen des betroffenen Spiels aus der
    frueheren Match-Stats-Phase laengst geschrieben — die phasenlokale
    Ruecknahme dort kennt sie nicht. Hier, an EINER Stelle nach beiden Phasen,
    fallen alle Sofascore-Zeilen der kollidierten Spiele weg: lieber keine
    Zeile als die Statistik eines fremden Spiels (AR-5). Ohne Zuordnung in
    core.source_map_game (dort erscheint das Event als unmatched) waere eine
    fremde Statistik sonst ohne Provenienz.
    """
    kollidiert = sorted(resolver.kollidierte_spiele)
    if not kollidiert:
        return 0
    try:
        con = duckdb.connect(str(db_path))
    except duckdb.Error as exc:
        raise SnapshotError(
            f"Kollisions-Ruecknahme: Staging-DB {db_path} laesst sich nicht "
            f"oeffnen: {exc}"
        ) from exc
    platzhalter = ", ".join("?" for _ in kollidiert)
    entfernt = 0
    try:
        # stats.match_stats stammt ausschliesslich aus Sofascore (kein
        # quelle-Filter noetig); game_event und game_momentum mischen Quellen,
        # deshalb nur die Sofascore-Zeilen (die TM-Timeline bleibt).
        loeschungen = (
            (f"DELETE FROM stats.match_stats WHERE game_id IN ({platzhalter})",
             list(kollidiert)),
            # Volle Team-Kategorien (Story 10.4) stammen ebenfalls nur aus
            # Sofascore und muessen mit der schmalen Tabelle verschwinden, sonst
            # bliebe die Statistik eines fremden Events ueber den Lang-Pfad
            # sichtbar (die API bevorzugt die Lang-Tabelle).
            (f"DELETE FROM stats.match_stats_kategorie "
             f"WHERE game_id IN ({platzhalter})", list(kollidiert)),
            (f"DELETE FROM stats.game_event WHERE quelle = 'sofascore' "
             f"AND game_id IN ({platzhalter})", list(kollidiert)),
            (f"DELETE FROM stats.game_momentum WHERE quelle = 'sofascore' "
             f"AND game_id IN ({platzhalter})", list(kollidiert)),
        )
        for sql, params in loeschungen:
            cur = con.execute(sql, params)
            geloescht = cur.fetchone()
            entfernt += int(geloescht[0]) if geloescht and geloescht[0] else 0
    except duckdb.Error as exc:
        raise SnapshotError(
            f"Kollisions-Ruecknahme: Staging-DB-Fehler: {exc}"
        ) from exc
    finally:
        con.close()
    if entfernt:
        log.warning(
            "Kollisions-Ruecknahme: %d Sofascore-Zeile(n) von %d kollidierten "
            "Spiel(en) entfernt (%s) — keines behaelt die Statistik eines "
            "fremden Events.",
            entfernt,
            len(kollidiert),
            ", ".join(str(gid) for gid in kollidiert),
        )
    return entfernt


def _write_manifest(target_dir: Path, manifest_data: dict[str, Any]) -> SnapshotManifest:
    manifest = parse_manifest(manifest_data, origin=str(target_dir / MANIFEST_FILENAME))
    # Crash-Haertung: Manifest-Inhalt vor dem Verzeichnis-rename auf Platte
    # zwingen, sonst kann ein sichtbarer Snapshot ein leeres Manifest tragen.
    with open(target_dir / MANIFEST_FILENAME, "w", encoding="utf-8") as handle:
        handle.write(
            json.dumps(manifest_data, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
        )
        handle.flush()
        os.fsync(handle.fileno())
    return manifest


def build_snapshot(
    data_dir: Path,
    *,
    phase_callback: PhaseCallback | None = None,
    failed_sources: Iterable[str] = (),
    hold_lock: bool = True,
    beispiel: bool = False,
) -> BuildResult:
    """Baut einen Snapshot aus dem inventarisierten Roh-Bestand und aktiviert ihn.

    Reihenfolge (AD-2): Staging raeumen, Aufbewahrung anwenden, in Staging
    bauen, DQ-Gate entscheiden (FR-48), per rename sichtbar machen, als
    letzten Schritt atomar aktivieren. Bricht der Build ab oder blockiert
    das Gate, bleibt der aktive Snapshot unveraendert und der Staging-Rest
    wird vom naechsten Build-Start geraeumt.

    ``phase_callback(phase, cancellable)`` ist der Job-Hook (AD-6): er wird
    an jeder Phasengrenze gerufen und darf bei ``cancellable=True`` per
    Exception abbrechen (kooperativer Cancel); nach dem DQ-Entscheid kommt
    nur noch ``cancellable=False`` (Point of no Return). ``failed_sources``
    kennzeichnet Quellen des Refresh-Laufs als source_failed in der
    Coverage. ``hold_lock=False`` nur, wenn der Aufrufer das Pipeline-Lock
    bereits haelt (flock via zweitem fd wuerde sonst gegen sich selbst
    verweigern). ``beispiel=True`` (Story 2.6, nur ``build --beispiel``)
    schaltet die Beispiel-Fixierung als eigene Phase nach den Lineups und
    vor dem DQ-Gate frei; regulaere Builds bleiben unberuehrt.
    """
    cutoff = datetime.now(timezone.utc)  # Build-Start = globaler Stichtag (einzige Uhr)
    domain = load_domain_config()
    # Kaputte Fixierungs-Config bricht VOR dem Build ab (I/O-Matrix), nie
    # erst in der Phase — dieselbe Haerte wie load_domain_config.
    beispiel_config = (
        load_beispiel_config(get_configs_dir() / BEISPIEL_CONFIG_FILENAME)
        if beispiel
        else None
    )

    inventory_db = data_dir / "raw" / "inventory" / "inventory.duckdb"
    if not inventory_db.is_file():
        raise SnapshotError(
            f"Kein inventarisierter Roh-Bestand: {inventory_db} fehlt. Erst die "
            "Inventur ausfuehren, z. B.: squadvector-pipeline inventory --source clubelo"
        )

    def _phase(name: str, cancellable: bool) -> None:
        if phase_callback is not None:
            phase_callback(name, cancellable)

    lock = (
        pipeline_lock(data_dir, owner=f"cli:build:{os.getpid()}")
        if hold_lock
        else _noop_lock()
    )
    with lock:
        snapshots_root = snapshots_dir(data_dir)
        snapshots_root.mkdir(parents=True, exist_ok=True)
        _clean_staging(data_dir)
        _apply_retention(data_dir, keep_last=int(domain["snapshot_keep_last"]))

        snapshot_id = _next_snapshot_id(data_dir, cutoff)
        build_dir = staging_dir(data_dir) / snapshot_id
        try:
            build_dir.mkdir(parents=True)
            (build_dir / MODELS_DIRNAME).mkdir()
        except OSError as exc:
            raise SnapshotError(
                f"Staging-Verzeichnis {build_dir} laesst sich nicht anlegen: {exc}"
            ) from exc

        _phase("ingest", True)
        # Coverage-Meldung der Quellen VOR _write_snapshot_db: die meta-
        # Tabellen entstehen dort aus inv.coverage, eine spaetere Meldung
        # landet erst im Folge-Build.
        tournaments = {
            str(k): int(v) for k, v in domain["match_stats"]["tournaments"].items()
        }
        try:
            melde_sofascore_coverage(data_dir, tournaments)
        except InventoryError as exc:
            # Der Inventur-Report ist ein fremder Fehlertyp: in die deutsche
            # SnapshotError uebersetzen, sonst stirbt der Build an einem
            # Traceback statt an einer Klartext-Meldung.
            raise SnapshotError(
                f"Coverage-Meldung fehlgeschlagen (Inventur-Report): {exc}"
            ) from exc
        sources, coverage_summary = _write_snapshot_db(
            build_dir / SNAPSHOT_DB_FILENAME, inventory_db, domain, failed_sources
        )
        # Ingest + Mapping (FR-46) laufen vor dem DQ-Gate: das Register und
        # die source_map-Tabellen entstehen in Staging und werden mitgeprueft.
        _phase("mapping", True)
        mapping_summary = run_mapping_step(
            build_dir / SNAPSHOT_DB_FILENAME,
            data_dir,
            domain["mapping"],
            snapshot_id=snapshot_id,
            cutoff_utc=cutoff.isoformat(),
            display_order=[str(c) for c in domain["competitions"]["display_order"]],
            display_names={
                str(k): str(v)
                for k, v in (domain["competitions"].get("display_names") or {}).items()
            },
        )
        # Match-Statistiken (Story 2.3): nach dem Mapping, vor dem DQ-Gate —
        # stats.match_stats wird mitgeprueft. Sofascore-Ausfall degradiert
        # nur die Statistiken (Zeilen fehlen, Logzeile), bricht nie den Build.
        _phase("match-stats", True)
        replacements = load_teamname_replacements(
            get_configs_dir() / REPLACEMENTS_FILENAME
        )
        strip_fields = {
            str(k): [str(f) for f in v]
            for k, v in domain["cache"]["strip_fields"].items()
        }
        # Geteilte, persistierte Zuordnung (Story 10.1): beide Sofascore-Phasen
        # nutzen denselben Resolver — genau eine Fuzzy-Runde je Spiel und Lauf,
        # ein Folge-Lauf mit vollstaendiger Zuordnung fuzzt gar nicht mehr.
        resolver = EventResolver(data_dir)
        match_stats_summary = run_match_stats_step(
            build_dir / SNAPSHOT_DB_FILENAME,
            data_dir,
            replacements,
            config=domain["match_stats"],
            statistik_kategorien=validate_statistik_kategorien_config(domain),
            sofascore=domain["sofascore"],
            strip_fields=strip_fields,
            resolver=resolver,
        )
        # Event-Timeline und Momentum (Story 2.4): nach den Match-Stats, vor
        # dem DQ-Gate — stats.game_event und stats.game_momentum werden
        # mitgeprueft. Quell-Ausfaelle (TM-Datei, Sofascore) degradieren nur
        # die Events, bricht nie den Build.
        _phase("events", True)
        events_summary = run_game_events_step(
            build_dir / SNAPSHOT_DB_FILENAME,
            data_dir,
            replacements,
            config=domain["game_events"],
            tournaments=tournaments,
            fuzzy_threshold=float(domain["match_stats"]["fuzzy_threshold"]),
            sofascore=domain["sofascore"],
            strip_fields=strip_fields,
            resolver=resolver,
        )
        resolver.save()
        # Kollisions-Ruecknahme NACH beiden Sofascore-Phasen: der geteilte
        # Resolver hat die Kollisionen beider Phasen akkumuliert. Entdeckt erst
        # die Events-Phase eine Kollision, stehen die match_stats-Zeilen aus der
        # frueheren Phase noch — hier fallen sie weg, bevor das DQ-Gate prueft.
        _entferne_kollidierte_stats(build_dir / SNAPSHOT_DB_FILENAME, resolver)
        # Zuordnung als zusaetzliche Quelle an core.source_map_game anhaengen
        # (Anhang-Vertrag: INSERT ohne CREATE, die Mapping-Phase hat die
        # Tabelle genau einmal angelegt).
        _append_zuordnung(build_dir / SNAPSHOT_DB_FILENAME, resolver)
        # Wetter je Spiel (Story 2.2): seit der Datenparitaet 2026-07-13
        # NACH den Sofascore-Phasen (Match-Stats/Events tragen kickoff_utc
        # aus dem Sofascore-startTimestamp nach — das Wetter-Targeting
        # braucht die Anstosszeit), vor dem DQ-Gate — stats.game_weather
        # wird mitgeprueft. Eine kaputte Geocode-Datei bricht ab
        # (Validierung), ein nicht erreichbares Open-Meteo degradiert nur
        # das Wetter.
        _phase("wetter", True)
        run_weather_step(
            build_dir / SNAPSHOT_DB_FILENAME,
            data_dir,
            load_stadion_geocodes(get_configs_dir() / GEOCODES_FILENAME),
            cutoff=cutoff,
        )
        # Aufstellungen (Story 2.5): nach Events und Wetter, vor dem DQ-Gate —
        # stats.game_lineup wird mitgeprueft (Duplikat-Target in der
        # dq-Sektion, die als Parameter im Manifest steht). Ein Ausfall der
        # TM-Datei degradiert nur die Aufstellungen, bricht nie den Build.
        _phase("lineups", True)
        run_lineups_step(build_dir / SNAPSHOT_DB_FILENAME, data_dir)
        # Spieler-Match-Statistik (Story 10.2): nach den Lineups (der
        # Trikotnummern-Join braucht stats.game_lineup), vor dem DQ-Gate —
        # stats.player_match_stats wird mitgeprueft. Teilt den bereits
        # aufgeloesten Resolver (kein zweites Fuzzing). Sofascore-Ausfall
        # degradiert nur die Spieler-Statistik, bricht nie den Build.
        _phase("spieler-statistik", True)
        player_stats_summary = run_player_stats_step(
            build_dir / SNAPSHOT_DB_FILENAME,
            data_dir,
            positionsgruppen=domain["positionsgruppen"],
            spalten_klassen=domain["spalten_klassen"],
            rating=domain["rating"],
            tournaments=tournaments,
            cutoff=cutoff,
            sofascore=domain["sofascore"],
            strip_fields=strip_fields,
            resolver=resolver,
        )
        # Feature-Views (Story 10.2): benannte Views je Positionsgruppe im
        # ml-Namensraum plus die STATISCHE Leakage-Sperre. Eine Verletzung
        # (rating_ref oder Ergebnisgroesse in einer View) bricht den Build —
        # bewusst keine Degradation.
        _phase("feature-views", True)
        run_feature_views_step(
            build_dir / SNAPSHOT_DB_FILENAME,
            domain["positionsgruppen"],
            domain["feature_views"],
        )
        # Schussdaten (Story 10.3): nach den Events (der Fallback braucht
        # stats.game_event fuer die roten Karten und die schon aufgeloeste
        # Zuordnung) und nach der Spieler-Statistik (die Spieler-Bruecke aus
        # 10.2 liefert die kanonische player_id je Schuss), vor dem DQ-Gate.
        # Schreibt stats.game_shot und haengt das schussbasierte
        # Fallback-Momentum an stats.game_momentum (nur Spiele ohne Quell-Graph):
        # sofascore_graph vor schuss_xg vor schuss_zahl (AR-8). Sofascore-Ausfall
        # degradiert nur die Schussdaten, bricht nie den Build.
        _phase("shotmap", True)
        shotmap_summary = run_shotmap_step(
            build_dir / SNAPSHOT_DB_FILENAME,
            data_dir,
            momentum_config=domain["momentum"],
            spalten_klassen=domain["spalten_klassen"],
            tournaments=tournaments,
            cutoff=cutoff,
            sofascore=domain["sofascore"],
            strip_fields=strip_fields,
            resolver=resolver,
        )
        # Momentum-Kalibrierung (Story 10.3): dokumentierter Güte-Lauf des
        # schussbasierten Fallbacks gegen den Quell-Graph, temporaler Split mit
        # festem Seed. Schaltet die Primaerquelle NIE um, schreibt nur
        # stats.momentum_calibration.
        _phase("momentum-kalibrierung", True)
        kalibrierung_summary = run_momentum_calibration_step(
            build_dir / SNAPSHOT_DB_FILENAME,
            momentum_config=domain["momentum"],
            spalten_klassen=domain["spalten_klassen"],
        )
        # Beispiel-Fixierung (Story 2.6): NUR bei build --beispiel, nach den
        # Panel-Phasen und vor dem DQ-Gate — die fixierten Spiele werden
        # mitgeprueft, der Raw-Cache bleibt unangetastet.
        beispiel_summary = None
        if beispiel_config is not None:
            _phase("beispiel-fixierung", True)
            beispiel_summary = run_beispiel_step(
                build_dir / SNAPSHOT_DB_FILENAME, beispiel_config
            )
        # DQ-Checks laufen in Staging (FR-48): Befundbericht und Pruefumfang
        # landen als meta-Tabellen im Snapshot, die Zusammenfassung im Manifest.
        _phase("dq-gate", True)
        # Quellseitig leere Spiele koennen NIE eine Zeile bekommen und gehoeren
        # nicht in den Completeness-Nenner (M3, H3). Der Marker ist ENDPUNKT-
        # spezifisch: statistics fuer stats.match_stats, lineups fuer
        # stats.player_match_stats — ein Spiel mit lineups-Leermarker darf den
        # match_stats-Nenner nicht druecken und umgekehrt. Ableitbar aus der
        # Zuordnung plus dem 404-/error-Marker im Rohbestand.
        def _leer_ids(endpunkt: str) -> set[int]:
            return {
                game_id
                for game_id, z in resolver.zuordnungen.items()
                if (
                    data_dir / "raw" / "sofascore" / f"{endpunkt}_{z.event_id}.leer.json"
                ).exists()
            }

        # game_shot: shotmap-Leermarker. game_momentum kann NIE eine Reihe
        # bekommen, wenn der Graph quellseitig leer ist UND kein schussbasierter
        # Fallback moeglich war (M3): die Marker-Schnittmenge allein reicht
        # nicht, denn ein Graph-leeres Spiel mit Shotmap-Inhalt ohne nutzbare
        # Schuesse erzeugt ebenfalls keine Reihe. Deshalb aus dem tatsaechlichen
        # Bestand ableiten, welche Spiele eine Reihe tragen bzw. Schuesse haben.
        shotmap_leer = _leer_ids("shotmap")
        mit_momentum_reihe: set[int] = set()
        mit_schuessen: set[int] = set()
        con_leer = duckdb.connect(str(build_dir / SNAPSHOT_DB_FILENAME), read_only=True)
        try:
            try:
                mit_momentum_reihe = {
                    int(r[0])
                    for r in con_leer.execute(
                        "SELECT DISTINCT game_id FROM stats.game_momentum"
                    ).fetchall()
                }
            except (duckdb.CatalogException, duckdb.BinderException):
                mit_momentum_reihe = set()
            try:
                mit_schuessen = {
                    int(r[0])
                    for r in con_leer.execute(
                        "SELECT DISTINCT game_id FROM stats.game_shot"
                    ).fetchall()
                }
            except (duckdb.CatalogException, duckdb.BinderException):
                mit_schuessen = set()
        finally:
            con_leer.close()
        quellseitig_leer = {
            "stats.match_stats": _leer_ids("statistics"),
            "stats.player_match_stats": _leer_ids("lineups"),
            "stats.game_shot": shotmap_leer,
            "stats.game_momentum": _momentum_quellseitig_leer(
                _leer_ids("graph"), shotmap_leer, mit_momentum_reihe, mit_schuessen
            ),
        }
        dq_result = run_dq_gate(
            build_dir / SNAPSHOT_DB_FILENAME,
            domain["dq"],
            fenster=fenster_kombinationen(domain["sofascore"]["backfill"]["fenster"]),
            tournaments=set(tournaments),
            quellseitig_leer=quellseitig_leer,
        )
        manifest_data: dict[str, Any] = {
            "snapshot_id": snapshot_id,
            "schema_version": SNAPSHOT_SCHEMA_VERSION,
            "cutoff_utc": cutoff.isoformat(),
            "sources": sources,
            "coverage": coverage_summary,
            "dq": dq_result.summary(),
            "mapping": mapping_summary,
            # Request-Bilanz je Phase und Endpunkt (AR-18, Story 10.1): was
            # angefordert, aus dem Cache bedient, real ueber das Netz geholt
            # und durch das Budget abgeschnitten wurde — plus die Bilanz einer
            # Quellen-Sperre (403/429, Fehler-Serie).
            "requests": {
                "match-stats": _phasen_bilanz(match_stats_summary),
                "events": _phasen_bilanz(events_summary),
                "spieler-statistik": _phasen_bilanz(player_stats_summary),
                "shotmap": _phasen_bilanz(shotmap_summary),
            },
            # Zuordnungs-Statistik eine Ebene DANEBEN, nicht in die Phasen-Map
            # gemischt: sie gehoert keiner einzelnen Phase, sie ist geteilt.
            "zuordnung": resolver.statistik(),
            # Güte-Lauf des schussbasierten Fallbacks (netzfrei, kein Request):
            # Spiel- und Split-Zahlen als Observability-Spur (M4). Er schaltet
            # die Primaerquelle nie um.
            "momentum_kalibrierung": kalibrierung_summary,
            "parameters": {
                "coverage": {
                    "voll": float(domain["coverage"]["voll"]),
                    "teilweise": float(domain["coverage"]["teilweise"]),
                },
                "snapshot_keep_last": int(domain["snapshot_keep_last"]),
                "dq": domain["dq"],
                "mapping": domain["mapping"],
                "competitions": domain["competitions"],
                "match_stats": domain["match_stats"],
                "statistik_kategorien": domain["statistik_kategorien"],
                "bild_templates": domain["bild_templates"],
                "game_events": domain["game_events"],
                "momentum": domain["momentum"],
                "sofascore": domain["sofascore"],
                "cache": domain["cache"],
                # Spieler-Match-Statistik (Story 10.2).
                "positionsgruppen": domain["positionsgruppen"],
                "pools": domain["pools"],
                "spalten_klassen": domain["spalten_klassen"],
                "rating": domain["rating"],
                "feature_views": domain["feature_views"],
            },
        }
        # Manifest-Ausweis der Fixierung (Story 2.6): nur im Beispiel-Build,
        # regulaere Manifeste tragen den Schluessel nie. Der hinweis benennt
        # die gewollte Diskrepanz zwischen Stichtag und Fixierungstag.
        if beispiel_summary is not None:
            manifest_data["beispiel_fixierung"] = {
                **beispiel_summary,
                "hinweis": (
                    "cutoff_utc ist der reale Build-Stichtag; die Fixierung "
                    "ist eine kuratierte Demo-Ueberlagerung des Belegtags "
                    "aus configs/beispiel_fixierung.yaml, kein Datenstand "
                    "dieses Stichtags."
                ),
            }
        manifest = _write_manifest(build_dir, manifest_data)

        # DQ-Gate (AD-2): kritische Befunde blockieren vor dem rename — das
        # Verzeichnis bleibt in .staging/ (fuer die API unsichtbar, der
        # naechste Build-Start raeumt es), active.json bleibt unangetastet.
        if not dq_result.passed:
            critical = dq_result.critical_findings
            details = "; ".join(
                f"[{f.check_type}] {f.table_name}: {f.description}" for f in critical
            )
            raise SnapshotError(
                f"DQ-Gate blockiert Snapshot {snapshot_id}: "
                f"{len(critical)} kritische(r) Befund(e). {details} "
                f"Der Snapshot bleibt unter {build_dir} in Staging, "
                f"der aktive Snapshot ist unveraendert."
            )

        # Point of no Return (AD-6): das Gate ist bestanden, ab hier ist
        # Cancel wirkungslos — der Hook meldet nur noch die Phase.
        _phase("aktivierung", False)
        target_dir = snapshots_root / snapshot_id
        try:
            build_dir.rename(target_dir)  # gleicher FS: atomarer Verzeichnis-Wechsel
        except OSError as exc:
            raise SnapshotError(
                f"Snapshot {snapshot_id} laesst sich nicht nach {target_dir} "
                f"verschieben (Kollision oder Dateisystem-Fehler): {exc}"
            ) from exc
        fsync_dir(snapshots_root)  # Crash-Haertung: rename auf Platte zwingen
        activate(data_dir, snapshot_id)  # letzter Schritt, nur nach bestandenem DQ-Gate
    return BuildResult(snapshot_id=snapshot_id, path=target_dir, manifest=manifest)
