"""DQ-Check-Framework fuer die Snapshot-Freigabe (FR-48, AD-2, AD-12).

Laeuft je Build in Staging, direkt vor der Aktivierung: vier Check-Typen
(Duplikate, Minuten-Summen je Saison, NULL-Semantik, Ausreisser) lesen ihre
Schwellen und Schweregrade ausschliesslich aus der dq-Sektion von
``configs/domain.yaml`` (AR-13, kein Hardcoding). Befunde landen als
strukturierte Snapshot-Tabelle ``meta.dq_findings``, der Pruefumfang als
``meta.dq_scope`` — beides rendert die App als regulaere View (AD-12).

Check-Vertrag (bewusst schlank, kein Plugin-System): eine feste Liste von
Checks, jeder deklariert Typ und Ziel und liefert Befunde (leer = gruen).
Ziel-Tabellen, die im Snapshot (noch) nicht existieren oder leer sind,
melden "nicht_anwendbar" statt zu scheitern — der Pruefumfang bleibt
sichtbar und waechst mit den Daten spaeterer Epics. Ein intern crashender
Check wird konservativ zum kritischen Befund (Gate blockiert), nie zum
Build-Traceback.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any, Callable

import duckdb

from . import SnapshotError

SEVERITY_KRITISCH = "kritisch"
SEVERITY_UNKRITISCH = "unkritisch"
SEVERITIES = (SEVERITY_KRITISCH, SEVERITY_UNKRITISCH)

STATUS_GEPRUEFT = "geprueft"
STATUS_NICHT_ANWENDBAR = "nicht_anwendbar"
STATUS_FEHLGESCHLAGEN = "fehlgeschlagen"

GATE_BESTANDEN = "bestanden"
GATE_BLOCKIERT = "blockiert"

CHECK_TYPES = (
    "duplicates",
    "minutes_sum",
    "null_semantics",
    "outliers",
    "completeness",
)

# Erlaubte Keys je Target: unbekannte Keys (Tippfehler, verrutschte
# Einrueckung) lehnt die Validierung ab, statt sie still zu ignorieren.
_TARGET_KEYS: dict[str, frozenset[str]] = {
    "duplicates": frozenset({"table", "severity", "key_columns", "max_duplicates"}),
    "minutes_sum": frozenset(
        {
            "table",
            "severity",
            "player_column",
            "season_column",
            "minutes_column",
            "min_minutes",
            "max_minutes",
        }
    ),
    "null_semantics": frozenset({"table", "severity", "column", "max_zero_share"}),
    "outliers": frozenset({"table", "severity", "column", "min", "max"}),
    "completeness": frozenset({"table", "severity", "game_column", "min_coverage"}),
}

# Nenner-Definition des Vollstaendigkeits-Checks (Story 10.1): nur
# strukturell erreichbare Spiele — beendet, mit Datum und mit numerischer
# Spieltags-Runde. Benannte Sonderrunden ("Relegation 1st leg", "Final")
# haben keinen Quell-Discovery-Pfad (siehe snapshot/match_stats.py,
# _ROUND_LABEL) und wuerden die Abdeckung dauerhaft unter 1 druecken: das
# Gate stuende rot, ohne dass irgendein Backfill das je beheben koennte.
_SPIELTAGS_RUNDE = r"\s*\d+(\.\s*(Matchday|Spieltag))?\s*"
_NENNER_WHERE = (
    "g.status = 'beendet' AND g.date IS NOT NULL AND g.round IS NOT NULL "
    "AND g.home_club_name IS NOT NULL AND g.away_club_name IS NOT NULL "
    "AND g.competition_id = ? AND g.season = ? "
    f"AND regexp_full_match(CAST(g.round AS VARCHAR), '{_SPIELTAGS_RUNDE}')"
)

# Tabellen kommen als "<schema>.<tabelle>" aus der Config und werden nur
# als validierte, gequotete Identifier in SQL eingesetzt.
_TABLE_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*$")
_COLUMN_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


@dataclass(frozen=True)
class DqFinding:
    """Eine Zeile des Befundberichts (meta.dq_findings)."""

    check_type: str
    severity: str
    table_name: str
    column_name: str | None
    measured: float | None
    threshold: float | None
    description: str


@dataclass(frozen=True)
class DqScopeEntry:
    """Pruefumfang je Check und Ziel (meta.dq_scope)."""

    check_type: str
    target: str
    status: str
    reason: str | None


@dataclass(frozen=True)
class DqResult:
    findings: list[DqFinding]
    scope: list[DqScopeEntry]

    @property
    def counts(self) -> dict[str, int]:
        return {
            severity: sum(1 for f in self.findings if f.severity == severity)
            for severity in SEVERITIES
        }

    @property
    def critical_findings(self) -> list[DqFinding]:
        return [f for f in self.findings if f.severity == SEVERITY_KRITISCH]

    @property
    def passed(self) -> bool:
        return not self.critical_findings

    @property
    def gate(self) -> str:
        return GATE_BESTANDEN if self.passed else GATE_BLOCKIERT

    def summary(self) -> dict[str, Any]:
        """Manifest-Zusammenfassung: Entscheid, Zaehler, Pruefumfang."""
        return {
            "gate": self.gate,
            "findings": self.counts,
            "scope": [
                {
                    "check_type": s.check_type,
                    "target": s.target,
                    "status": s.status,
                    "reason": s.reason,
                }
                for s in self.scope
            ],
        }


def _fail(message: str) -> SnapshotError:
    return SnapshotError(f"configs/domain.yaml: {message}")


def _require_number(
    target: dict[str, Any], key: str, *, context: str
) -> float:
    value = target.get(key)
    if (
        not isinstance(value, (int, float))
        or isinstance(value, bool)
        or not math.isfinite(value)
    ):
        raise _fail(f"{context}: '{key}' muss eine endliche Zahl sein.")
    return float(value)


def _require_column(target: dict[str, Any], key: str, *, context: str) -> str:
    value = target.get(key)
    if not isinstance(value, str) or not _COLUMN_PATTERN.match(value):
        raise _fail(
            f"{context}: '{key}' muss ein Spaltenname sein (Buchstaben, "
            "Ziffern, Unterstriche)."
        )
    return value


def _validate_severity_override(target: dict[str, Any], *, context: str) -> None:
    """Per-Target-severity: nur exakt 'kritisch'/'unkritisch' (getrimmt).

    Der getrimmte Wert wird zurueckgeschrieben, damit Checks und
    meta.parameters denselben normalisierten Wert sehen.
    """
    if "severity" not in target:
        return
    value = target["severity"]
    if isinstance(value, str):
        value = value.strip()
    if value not in SEVERITIES:
        raise _fail(
            f"{context}: severity muss '{SEVERITY_KRITISCH}' oder "
            f"'{SEVERITY_UNKRITISCH}' sein."
        )
    target["severity"] = value


def _validate_targets(section: dict[str, Any], *, check: str) -> list[dict[str, Any]]:
    targets = section.get("targets")
    if not isinstance(targets, list) or not targets:
        raise _fail(f"dq.{check}: 'targets' muss eine nicht-leere Liste sein.")
    allowed = _TARGET_KEYS[check]
    for index, target in enumerate(targets):
        context = f"dq.{check}.targets[{index}]"
        if not isinstance(target, dict):
            raise _fail(f"{context}: erwartet ein Mapping.")
        unknown = sorted(str(key) for key in target if key not in allowed)
        if unknown:
            raise _fail(
                f"{context}: unbekannte(r) Schluessel: {', '.join(unknown)}. "
                f"Erlaubt sind: {', '.join(sorted(allowed))}."
            )
        table = target.get("table")
        if not isinstance(table, str) or not _TABLE_PATTERN.match(table):
            raise _fail(
                f"{context}: 'table' muss '<schema>.<tabelle>' sein, "
                f"z. B. meta.coverage."
            )
        _validate_severity_override(target, context=context)
    return targets


def validate_dq_config(domain: dict[str, Any]) -> dict[str, Any]:
    """Validiert die dq-Sektion von configs/domain.yaml (AR-13).

    Wirft SnapshotError mit deutscher Meldung — der Build bricht damit vor
    den Checks ab, ein kaputtes Schwellen-Setup erreicht nie das Gate.
    """
    dq = domain.get("dq")
    if not isinstance(dq, dict):
        raise _fail("Abschnitt 'dq' fehlt oder ist kein Mapping.")
    unknown_checks = sorted(str(key) for key in dq if key not in CHECK_TYPES)
    if unknown_checks:
        raise _fail(
            f"dq.{unknown_checks[0]} ist kein bekannter Check-Typ. "
            f"Bekannte Typen: {', '.join(CHECK_TYPES)}."
        )
    for check in CHECK_TYPES:
        section = dq.get(check)
        if not isinstance(section, dict):
            raise _fail(f"dq.{check} fehlt oder ist kein Mapping.")
        if section.get("severity") not in SEVERITIES:
            raise _fail(
                f"dq.{check}.severity muss '{SEVERITY_KRITISCH}' oder "
                f"'{SEVERITY_UNKRITISCH}' sein."
            )
        targets = _validate_targets(section, check=check)
        if check == "duplicates":
            max_duplicates = section.get("max_duplicates")
            if (
                not isinstance(max_duplicates, int)
                or isinstance(max_duplicates, bool)
                or max_duplicates < 0
            ):
                raise _fail("dq.duplicates.max_duplicates muss eine Ganzzahl >= 0 sein.")
            for index, target in enumerate(targets):
                context = f"dq.duplicates.targets[{index}]"
                key_columns = target.get("key_columns")
                if not isinstance(key_columns, list) or not key_columns:
                    raise _fail(f"{context}: 'key_columns' muss eine nicht-leere Liste sein.")
                for column in key_columns:
                    if not isinstance(column, str) or not _COLUMN_PATTERN.match(column):
                        raise _fail(f"{context}: ungueltiger Spaltenname in 'key_columns'.")
                if "max_duplicates" in target:
                    target_max = target["max_duplicates"]
                    if (
                        not isinstance(target_max, int)
                        or isinstance(target_max, bool)
                        or target_max < 0
                    ):
                        raise _fail(f"{context}: max_duplicates muss eine Ganzzahl >= 0 sein.")
        elif check == "minutes_sum":
            for index, target in enumerate(targets):
                context = f"dq.minutes_sum.targets[{index}]"
                for key in ("player_column", "season_column", "minutes_column"):
                    _require_column(target, key, context=context)
                lo = _require_number(target, "min_minutes", context=context)
                hi = _require_number(target, "max_minutes", context=context)
                if lo > hi:
                    raise _fail(f"{context}: min_minutes darf nicht ueber max_minutes liegen.")
        elif check == "null_semantics":
            for index, target in enumerate(targets):
                context = f"dq.null_semantics.targets[{index}]"
                _require_column(target, "column", context=context)
                share = _require_number(target, "max_zero_share", context=context)
                if not 0 <= share <= 1:
                    raise _fail(f"{context}: max_zero_share muss zwischen 0 und 1 liegen.")
        elif check == "outliers":
            for index, target in enumerate(targets):
                context = f"dq.outliers.targets[{index}]"
                _require_column(target, "column", context=context)
                lo = _require_number(target, "min", context=context)
                hi = _require_number(target, "max", context=context)
                if lo > hi:
                    raise _fail(f"{context}: min darf nicht ueber max liegen.")
        else:  # completeness
            for index, target in enumerate(targets):
                context = f"dq.completeness.targets[{index}]"
                _require_column(target, "game_column", context=context)
                anteil = _require_number(target, "min_coverage", context=context)
                if not 0 <= anteil <= 1:
                    raise _fail(f"{context}: min_coverage muss zwischen 0 und 1 liegen.")
        # Doppelte Targets (gleiches Label) waeren im Bericht nicht
        # unterscheidbar und deuten auf einen Config-Fehler.
        labels = [_target_label(check, target) for target in targets]
        duplicate_labels = sorted({label for label in labels if labels.count(label) > 1})
        if duplicate_labels:
            raise _fail(
                f"dq.{check}: doppelte Targets ({', '.join(duplicate_labels)}). "
                "Jedes Ziel darf nur einmal konfiguriert sein."
            )
    return dq


def _quote_table(table: str) -> str:
    schema_name, table_name = table.split(".", 1)
    return f'"{schema_name}"."{table_name}"'


def _quote_column(column: str) -> str:
    return f'"{column}"'


def _table_row_count(con: duckdb.DuckDBPyConnection, table: str) -> int | None:
    """Zeilenzahl der Ziel-Tabelle; None, wenn sie nicht existiert.

    information_schema.tables deckt auch Views ab (duckdb_tables() nicht),
    der Vergleich ist case-insensitiv wie DuckDBs Identifier-Aufloesung.
    """
    schema_name, table_name = table.split(".", 1)
    exists = con.execute(
        "SELECT count(*) FROM information_schema.tables "
        "WHERE lower(table_schema) = lower(?) AND lower(table_name) = lower(?)",
        [schema_name, table_name],
    ).fetchone()[0]
    if not exists:
        return None
    return con.execute(f"SELECT count(*) FROM {_quote_table(table)}").fetchone()[0]


def _fmt(value: float) -> str:
    """Zahl fuer die deutsche Befund-Beschreibung (Komma-Dezimale)."""
    if float(value).is_integer():
        return str(int(value))
    return f"{value:.6g}".replace(".", ",")


def _fmt_pair(measured: float, threshold: float) -> tuple[str, str]:
    """Messwert und Schwelle gemeinsam formatieren.

    Faellt der Messwert nach Formatierung auf den Schwellen-Text zusammen,
    obwohl die Werte differieren ("Maximum 6000, erlaubt bis 6000"),
    bekommen beide repr-nahe Praezision, damit der Grenzbefund lesbar bleibt.
    """
    measured_text, threshold_text = _fmt(measured), _fmt(threshold)
    if measured_text == threshold_text and float(measured) != float(threshold):
        measured_text = repr(float(measured)).replace(".", ",")
        threshold_text = repr(float(threshold)).replace(".", ",")
    return measured_text, threshold_text


def _target_severity(section: dict[str, Any], target: dict[str, Any]) -> str:
    """Per-Target-Override schlaegt den Typ-Default (AD-9, nur per Config)."""
    return target.get("severity", section["severity"])


def _check_duplicates(
    con: duckdb.DuckDBPyConnection, section: dict[str, Any], target: dict[str, Any]
) -> list[DqFinding]:
    table = target["table"]
    key_columns = list(target["key_columns"])
    max_duplicates = int(target.get("max_duplicates", section["max_duplicates"]))
    columns_sql = ", ".join(_quote_column(c) for c in key_columns)
    surplus = con.execute(
        f"SELECT coalesce(sum(cnt - 1), 0) FROM ("
        f"SELECT count(*) AS cnt FROM {_quote_table(table)} GROUP BY {columns_sql}"
        f") AS grouped WHERE cnt > 1"
    ).fetchone()[0]
    if surplus <= max_duplicates:
        return []
    return [
        DqFinding(
            check_type="duplicates",
            severity=_target_severity(section, target),
            table_name=table,
            column_name=None,
            measured=float(surplus),
            threshold=float(max_duplicates),
            description=(
                f"{_fmt(surplus)} doppelte Zeilen fuer den Schluessel "
                f"({', '.join(key_columns)}) in {table}, erlaubt sind "
                f"{_fmt(max_duplicates)}."
            ),
        )
    ]


def _check_minutes_sum(
    con: duckdb.DuckDBPyConnection, section: dict[str, Any], target: dict[str, Any]
) -> list[DqFinding]:
    table = target["table"]
    minutes = _quote_column(target["minutes_column"])
    lo = float(target["min_minutes"])
    hi = float(target["max_minutes"])
    group_sql = (
        f"SELECT sum({minutes}) AS total FROM {_quote_table(table)} "
        f"GROUP BY {_quote_column(target['player_column'])}, "
        f"{_quote_column(target['season_column'])}"
    )
    # Spieler-Saisons ohne bekannte Minuten (Summe NULL) verletzen nichts:
    # NULL heisst unbekannt, nie 0.
    below_cnt, below_min = con.execute(
        f"SELECT count(*), min(total) FROM ({group_sql}) AS sums WHERE total < ?", [lo]
    ).fetchone()
    above_cnt, above_max = con.execute(
        f"SELECT count(*), max(total) FROM ({group_sql}) AS sums WHERE total > ?", [hi]
    ).fetchone()
    findings: list[DqFinding] = []
    severity = _target_severity(section, target)
    if below_cnt:
        measured_text, threshold_text = _fmt_pair(below_min, lo)
        findings.append(
            DqFinding(
                check_type="minutes_sum",
                severity=severity,
                table_name=table,
                column_name=target["minutes_column"],
                measured=float(below_min),
                threshold=lo,
                description=(
                    f"{_fmt(below_cnt)} Spieler-Saison(s) in {table} mit "
                    f"Minuten-Summe unter dem Plausibilitaetsband (Minimum "
                    f"{measured_text}, erlaubt ab {threshold_text})."
                ),
            )
        )
    if above_cnt:
        measured_text, threshold_text = _fmt_pair(above_max, hi)
        findings.append(
            DqFinding(
                check_type="minutes_sum",
                severity=severity,
                table_name=table,
                column_name=target["minutes_column"],
                measured=float(above_max),
                threshold=hi,
                description=(
                    f"{_fmt(above_cnt)} Spieler-Saison(s) in {table} mit "
                    f"Minuten-Summe ueber dem Plausibilitaetsband (Maximum "
                    f"{measured_text}, erlaubt bis {threshold_text})."
                ),
            )
        )
    return findings


def _check_null_semantics(
    con: duckdb.DuckDBPyConnection, section: dict[str, Any], target: dict[str, Any]
) -> list[DqFinding]:
    table = target["table"]
    column = target["column"]
    max_zero_share = float(target["max_zero_share"])
    quoted = _quote_column(column)
    zero_count, non_null_count = con.execute(
        f"SELECT count(*) FILTER (WHERE {quoted} = 0), count({quoted}) "
        f"FROM {_quote_table(table)}"
    ).fetchone()
    if not non_null_count:
        # Spalte traegt nur NULL: das ist die korrekte Absenz-Kodierung.
        return []
    share = zero_count / non_null_count
    if share <= max_zero_share:
        return []
    measured_text, threshold_text = _fmt_pair(share, max_zero_share)
    return [
        DqFinding(
            check_type="null_semantics",
            severity=_target_severity(section, target),
            table_name=table,
            column_name=column,
            measured=share,
            threshold=max_zero_share,
            description=(
                f"{_fmt(zero_count)} von {_fmt(non_null_count)} Werten in "
                f"{table}.{column} sind exakt 0 (Anteil {measured_text}, erlaubt "
                f"bis {threshold_text}): Schein-Nullen verletzen die "
                f"NULL-Konvention (NULL heisst unbekannt, nie 0)."
            ),
        )
    ]


def _check_outliers(
    con: duckdb.DuckDBPyConnection, section: dict[str, Any], target: dict[str, Any]
) -> list[DqFinding]:
    table = target["table"]
    column = target["column"]
    lo = float(target["min"])
    hi = float(target["max"])
    severity = _target_severity(section, target)
    quoted = _quote_column(column)
    below_cnt, below_min = con.execute(
        f"SELECT count(*) FILTER (WHERE {quoted} < ?), min({quoted}) "
        f"FILTER (WHERE {quoted} < ?) FROM {_quote_table(table)}",
        [lo, lo],
    ).fetchone()
    above_cnt, above_max = con.execute(
        f"SELECT count(*) FILTER (WHERE {quoted} > ?), max({quoted}) "
        f"FILTER (WHERE {quoted} > ?) FROM {_quote_table(table)}",
        [hi, hi],
    ).fetchone()
    findings: list[DqFinding] = []
    if below_cnt:
        measured_text, threshold_text = _fmt_pair(below_min, lo)
        findings.append(
            DqFinding(
                check_type="outliers",
                severity=severity,
                table_name=table,
                column_name=column,
                measured=float(below_min),
                threshold=lo,
                description=(
                    f"{_fmt(below_cnt)} Wert(e) in {table}.{column} unter dem "
                    f"Wertebereich (Minimum {measured_text}, erlaubt ab {threshold_text})."
                ),
            )
        )
    if above_cnt:
        measured_text, threshold_text = _fmt_pair(above_max, hi)
        findings.append(
            DqFinding(
                check_type="outliers",
                severity=severity,
                table_name=table,
                column_name=column,
                measured=float(above_max),
                threshold=hi,
                description=(
                    f"{_fmt(above_cnt)} Wert(e) in {table}.{column} ueber dem "
                    f"Wertebereich (Maximum {measured_text}, erlaubt bis {threshold_text})."
                ),
            )
        )
    return findings


def _check_completeness(
    con: duckdb.DuckDBPyConnection,
    section: dict[str, Any],
    target: dict[str, Any],
    *,
    fenster: set[tuple[str, int]],
    tournaments: set[str],
    quellseitig_leer: dict[str, set[int]] | None = None,
) -> tuple[list[DqFinding], list[DqScopeEntry]]:
    """Mindest-Abdeckung je Ziel-Tabelle, Liga und Saison (Story 10.1).

    Eigener Scope-Pfad: der Check meldet je (Liga, Saison) des Backfill-
    Fensters, nicht je Tabelle — nur so ist "nicht anwendbar" von "geprueft"
    unterscheidbar. Drei Faelle sind nicht anwendbar und faerben nie rot:
    ein leeres Fenster, eine Liga ohne Eintrag in match_stats.tournaments
    (L2/L3: Sofascore-IDs existieren, aber ohne Spiel-Spine im TM-Dataset
    gibt es keinen Eintrag) und eine Kombination ohne strukturell
    erreichbare Spiele.
    Alles ausserhalb des Fensters wird gar nicht erst geprueft — sonst stuende
    das Gate fuer jede Altsaison dauerhaft rot.

    ``quellseitig_leer`` ist ENDPUNKT-spezifisch (Tabelle -> game_ids): Spiele,
    fuer die die Quelle des jeweiligen Ziels strukturell nichts hat (404- oder
    error-Marker des passenden Endpunkts — statistics fuer stats.match_stats,
    lineups fuer stats.player_match_stats). Sie koennen NIE eine Zeile bekommen
    und fallen aus dem Nenner, sonst stuende ein Fenster mit ueber 10 % solcher
    Spiele dauerhaft rot, ohne dass ein Backfill das je heben koennte (M3, H3).
    Spiele ohne Teamnamen sind nie Backfill-Ziel und stehen ueber
    ``_NENNER_WHERE`` ebenfalls nicht im Nenner.
    """
    table = target["table"]
    game_column = target["game_column"]
    min_coverage = float(target["min_coverage"])
    severity = _target_severity(section, target)
    label = _target_label("completeness", target)
    findings: list[DqFinding] = []
    scope: list[DqScopeEntry] = []

    # Quellseitig leere Spiele DIESES Ziels aus dem Nenner nehmen (dieselbe
    # Klausel in Zaehler und Nenner, sonst verschoebe sich das Verhaeltnis).
    leer_ids = sorted((quellseitig_leer or {}).get(table) or ())
    leer_klausel = ""
    leer_params: list[Any] = []
    if leer_ids:
        platzhalter = ", ".join("?" for _ in leer_ids)
        leer_klausel = f" AND g.game_id NOT IN ({platzhalter})"
        leer_params = list(leer_ids)

    if not fenster:
        return findings, [
            DqScopeEntry(
                check_type="completeness",
                target=label,
                status=STATUS_NICHT_ANWENDBAR,
                reason=(
                    "Kein Backfill-Fenster konfiguriert "
                    "(sofascore.backfill.fenster ist leer): ohne Zielmenge gibt "
                    "es keine Vollstaendigkeit zu pruefen."
                ),
            )
        ]

    for liga, saison in sorted(fenster):
        ziel = f"{label} [{liga} {saison}]"
        if liga not in tournaments:
            scope.append(
                DqScopeEntry(
                    check_type="completeness",
                    target=ziel,
                    status=STATUS_NICHT_ANWENDBAR,
                    reason=(
                        f"Liga {liga} hat keine Sofascore-Turnier-ID "
                        "(match_stats.tournaments): fuer sie gibt es keine Quelle."
                    ),
                )
            )
            continue
        nenner = con.execute(
            f"SELECT count(*) FROM core.game g WHERE {_NENNER_WHERE}{leer_klausel}",
            [liga, saison, *leer_params],
        ).fetchone()[0]
        if not nenner:
            scope.append(
                DqScopeEntry(
                    check_type="completeness",
                    target=ziel,
                    status=STATUS_NICHT_ANWENDBAR,
                    reason=(
                        f"Keine strukturell erreichbaren Spiele fuer {liga} {saison} "
                        "(beendet, mit Datum, mit Spieltags-Runde, mit Teamnamen, "
                        "quellseitig nicht leer) im Bestand."
                    ),
                )
            )
            continue
        zaehler = con.execute(
            f"SELECT count(DISTINCT g.game_id) FROM core.game g "
            f"JOIN {_quote_table(table)} t "
            f"ON t.{_quote_column(game_column)} = g.game_id "
            f"WHERE {_NENNER_WHERE}{leer_klausel}",
            [liga, saison, *leer_params],
        ).fetchone()[0]
        abdeckung = zaehler / nenner
        scope.append(
            DqScopeEntry(
                check_type="completeness",
                target=ziel,
                status=STATUS_GEPRUEFT,
                reason=None,
            )
        )
        if abdeckung >= min_coverage:
            continue
        measured_text, threshold_text = _fmt_pair(abdeckung, min_coverage)
        findings.append(
            DqFinding(
                check_type="completeness",
                severity=severity,
                table_name=table,
                column_name=None,
                measured=abdeckung,
                threshold=min_coverage,
                description=(
                    f"{_fmt(zaehler)} von {_fmt(nenner)} erreichbaren Spielen in "
                    f"{liga} {saison} haben Zeilen in {table} (Abdeckung "
                    f"{measured_text}, gefordert ab {threshold_text}): die "
                    f"Kombination liegt im Backfill-Fenster und ist unterdeckt."
                ),
            )
        )
    return findings, scope


def _target_label(check_type: str, target: dict[str, Any]) -> str:
    column = target.get("column") or (
        target.get("minutes_column") if check_type == "minutes_sum" else None
    )
    return f"{target['table']}.{column}" if column else str(target["table"])


def _exception_summary(exc: Exception, limit: int = 160) -> str:
    """Kompakter technischer Grund: Exception-Klasse plus erste Zeile, gekuerzt."""
    text = str(exc).strip()
    first_line = text.splitlines()[0].strip() if text else ""
    summary = f"{type(exc).__name__}: {first_line}" if first_line else type(exc).__name__
    if len(summary) > limit:
        summary = summary[: limit - 1].rstrip() + "…"
    return summary


_CHECK_RUNNERS: list[
    tuple[str, Callable[[duckdb.DuckDBPyConnection, dict[str, Any], dict[str, Any]], list[DqFinding]]]
] = [
    ("duplicates", _check_duplicates),
    ("minutes_sum", _check_minutes_sum),
    ("null_semantics", _check_null_semantics),
    ("outliers", _check_outliers),
]


def _section(dq_config: dict[str, Any], check_type: str) -> dict[str, Any]:
    """Defensiver Config-Zugriff: eine dq-Config ohne den Abschnitt liefert
    die deutsche SnapshotError, nie einen nackten KeyError."""
    section = dq_config.get(check_type)
    if not isinstance(section, dict):
        raise _fail(
            f"dq.{check_type} fehlt oder ist kein Mapping — der Check-Typ ist "
            "konfiguriert, seine Schwellen fehlen aber."
        )
    return section


def run_dq_checks(
    con: duckdb.DuckDBPyConnection,
    dq_config: dict[str, Any],
    *,
    fenster: set[tuple[str, int]] | None = None,
    tournaments: set[str] | None = None,
    quellseitig_leer: dict[str, set[int]] | None = None,
) -> DqResult:
    """Fuehrt alle konfigurierten Checks gegen die Staging-DB aus.

    ``fenster`` (Liga, Saison) und ``tournaments`` (Ligen mit Sofascore-
    Turnier-ID) speisen den Vollstaendigkeits-Check; ohne sie meldet er
    "nicht anwendbar" statt eines Befunds. ``quellseitig_leer`` (Tabelle ->
    game_ids) nimmt je Ziel-Tabelle die Spiele aus dem Nenner, fuer die die
    Quelle des passenden Endpunkts strukturell nichts hat (H3).
    """
    findings: list[DqFinding] = []
    scope: list[DqScopeEntry] = []
    for check_type, runner in _CHECK_RUNNERS:
        section = _section(dq_config, check_type)
        for target in section["targets"]:
            label = _target_label(check_type, target)
            try:
                row_count = _table_row_count(con, target["table"])
                if row_count is None:
                    scope.append(
                        DqScopeEntry(
                            check_type=check_type,
                            target=label,
                            status=STATUS_NICHT_ANWENDBAR,
                            reason=f"Tabelle {target['table']} existiert im Snapshot nicht.",
                        )
                    )
                    continue
                if row_count == 0:
                    scope.append(
                        DqScopeEntry(
                            check_type=check_type,
                            target=label,
                            status=STATUS_NICHT_ANWENDBAR,
                            reason=f"Tabelle {target['table']} ist leer.",
                        )
                    )
                    continue
                target_findings = runner(con, section, target)
            except Exception as exc:  # noqa: BLE001 — konservativ: nie Build-Traceback
                # Crashender Check (z. B. konfigurierte Spalte fehlt in einer
                # existierenden Tabelle) wird kritischer Befund, Gate blockiert.
                # Der Pruefumfang weist das Ziel als "fehlgeschlagen" aus,
                # nie als "geprueft".
                findings.append(
                    DqFinding(
                        check_type=check_type,
                        severity=SEVERITY_KRITISCH,
                        table_name=str(target["table"]),
                        column_name=target.get("column") or target.get("minutes_column"),
                        measured=None,
                        threshold=None,
                        description=(
                            f"Check {check_type} auf {label} abgebrochen, der Befund "
                            f"zaehlt konservativ als kritisch "
                            f"({_exception_summary(exc)})."
                        ),
                    )
                )
                scope.append(
                    DqScopeEntry(
                        check_type=check_type,
                        target=label,
                        status=STATUS_FEHLGESCHLAGEN,
                        reason="Check abgebrochen",
                    )
                )
                continue
            findings.extend(target_findings)
            scope.append(
                DqScopeEntry(
                    check_type=check_type, target=label, status=STATUS_GEPRUEFT, reason=None
                )
            )

    # Vollstaendigkeit (Story 10.1): eigener Scope-Pfad je (Liga, Saison) —
    # die generische Ziel-Schleife oben kennt nur ein Ergebnis je Tabelle und
    # wuerde eine LEERE Ziel-Tabelle als "nicht anwendbar" durchwinken. Genau
    # das waere hier der schwerste Befund (Abdeckung 0 im Fenster).
    completeness = _section(dq_config, "completeness")
    for target in completeness["targets"]:
        label = _target_label("completeness", target)
        try:
            if _table_row_count(con, target["table"]) is None:
                scope.append(
                    DqScopeEntry(
                        check_type="completeness",
                        target=label,
                        status=STATUS_NICHT_ANWENDBAR,
                        reason=(
                            f"Tabelle {target['table']} existiert im Snapshot nicht."
                        ),
                    )
                )
                continue
            target_findings, target_scope = _check_completeness(
                con,
                completeness,
                target,
                fenster=fenster or set(),
                tournaments=tournaments or set(),
                quellseitig_leer=quellseitig_leer,
            )
        except Exception as exc:  # noqa: BLE001 — konservativ: nie Build-Traceback
            findings.append(
                DqFinding(
                    check_type="completeness",
                    severity=SEVERITY_KRITISCH,
                    table_name=str(target["table"]),
                    column_name=None,
                    measured=None,
                    threshold=None,
                    description=(
                        f"Check completeness auf {label} abgebrochen, der Befund "
                        f"zaehlt konservativ als kritisch ({_exception_summary(exc)})."
                    ),
                )
            )
            scope.append(
                DqScopeEntry(
                    check_type="completeness",
                    target=label,
                    status=STATUS_FEHLGESCHLAGEN,
                    reason="Check abgebrochen",
                )
            )
            continue
        findings.extend(target_findings)
        scope.extend(target_scope)
    return DqResult(findings=findings, scope=scope)


def _finite_or_none(value: float | None) -> float | None:
    """NaN/inf sind in JSON nicht darstellbar: beim Persistieren auf None."""
    if value is None or not math.isfinite(value):
        return None
    return value


def write_dq_tables(con: duckdb.DuckDBPyConnection, result: DqResult) -> None:
    """Schreibt Befundbericht und Pruefumfang als meta-Tabellen (AD-12)."""
    con.execute(
        "CREATE TABLE meta.dq_findings ("
        "check_type VARCHAR NOT NULL, severity VARCHAR NOT NULL, "
        "table_name VARCHAR NOT NULL, column_name VARCHAR, "
        "measured DOUBLE, threshold DOUBLE, description VARCHAR NOT NULL)"
    )
    if result.findings:
        con.executemany(
            "INSERT INTO meta.dq_findings VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                [
                    f.check_type,
                    f.severity,
                    f.table_name,
                    f.column_name,
                    _finite_or_none(f.measured),
                    _finite_or_none(f.threshold),
                    f.description,
                ]
                for f in result.findings
            ],
        )
    con.execute(
        "CREATE TABLE meta.dq_scope ("
        "check_type VARCHAR NOT NULL, target VARCHAR NOT NULL, "
        "status VARCHAR NOT NULL, reason VARCHAR)"
    )
    con.executemany(
        "INSERT INTO meta.dq_scope VALUES (?, ?, ?, ?)",
        [[s.check_type, s.target, s.status, s.reason] for s in result.scope],
    )


def run_dq_gate(
    db_path: Any,
    dq_config: dict[str, Any],
    *,
    fenster: set[tuple[str, int]] | None = None,
    tournaments: set[str] | None = None,
    quellseitig_leer: dict[str, set[int]] | None = None,
) -> DqResult:
    """DQ-Lauf gegen die Staging-DB: Checks ausfuehren, Bericht schreiben.

    Den Gate-Entscheid (kritisch blockiert) zieht der Build zwischen
    Manifest-Schreiben und rename — hier entsteht nur das Ergebnis.
    """
    try:
        con = duckdb.connect(str(db_path))
    except duckdb.Error as exc:
        raise SnapshotError(
            f"DQ-Checks: Staging-DB {db_path} laesst sich nicht oeffnen: {exc}"
        ) from exc
    try:
        result = run_dq_checks(
            con,
            dq_config,
            fenster=fenster,
            tournaments=tournaments,
            quellseitig_leer=quellseitig_leer,
        )
        write_dq_tables(con, result)
    except duckdb.Error as exc:
        raise SnapshotError(f"DQ-Bericht laesst sich nicht schreiben: {exc}") from exc
    finally:
        con.close()
    return result
