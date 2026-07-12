"""FastAPI-App: Meta- und Daten-Endpoints, RFC-9457-Fehlerformat (problem+json).

Die API liest ausschliesslich den aktiven Snapshot (read-only DuckDB ueber
``squadvector_api.snapshot``), importiert keinen Pipeline-Code im
Request-Pfad und antwortet ohne aktiven Snapshot definiert
(``data: null``, ``snapshot_id: null``), nie mit 500.

Nutzer-Store (AR-6): die API ist der einzige Schreiber von ``data/app.db``
(Anlage und Migration beim Start, Entscheidungen append-only ueber
``POST /api/mapping/decisions``); Queue und Report rendern als Overlay aus
Snapshot plus Store.
"""

import json
import logging
import math
import re
import subprocess
import sys
import threading
import time
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import datetime, timezone
from typing import Any, AsyncIterator, Literal

import duckdb
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from squadvector_api import __version__, snapshot
from squadvector_core import SNAPSHOT_SCHEMA_VERSION
from squadvector_core import jobs as core_jobs
from squadvector_core.config import get_configs_dir, get_data_dir
from squadvector_core.userstore import (
    ACTION_ABGELEHNT,
    ACTION_BESTAETIGT,
    ACTION_MANUELL,
    UserStoreError,
    connect_for_api,
    insert_decision,
    read_latest_decisions,
)

log = logging.getLogger("squadvector.api")

PROBLEM_JSON = "application/problem+json"

_STATUS_TITLES = {
    404: "Nicht gefunden",
    405: "Methode nicht erlaubt",
    409: "Konflikt",
    422: "Ungültige Anfrage",
    500: "Interner Serverfehler",
}


def _status_title(status: int) -> str:
    if status in _STATUS_TITLES:
        return _STATUS_TITLES[status]
    if 400 <= status < 500:
        return "Anfragefehler"
    if 500 <= status < 600:
        return "Serverfehler"
    return "Fehler"


class Problem(BaseModel):
    """RFC-9457-Fehlerkörper, ausgeliefert als application/problem+json."""

    type: str = "about:blank"
    title: str
    status: int
    detail: str
    instance: str | None = None


class CoverageParameters(BaseModel):
    """Coverage-Stufen-Grenzen aus configs/domain.yaml via Snapshot (AR-13)."""

    voll: float
    teilweise: float


class ResponseMeta(BaseModel):
    """Envelope-Meta jeder Response (AD-7): Snapshot-Bezug und Datenstand.

    snapshot_id null ist der definierte Zustand "Kein Snapshot aktiv" oder
    "Laden definiert verweigert" — data_status traegt die deutsche Meldung.
    cutoff_utc ist der globale Snapshot-Stichtag (UTC ISO-8601, einzige Uhr).
    parameters fuellt nur der Coverage-Endpoint (Stufen-Grenzen).
    """

    snapshot_id: str | None
    data_status: str
    cutoff_utc: str | None = None
    parameters: CoverageParameters | None = None


class MetaData(BaseModel):
    app_version: str
    schema_version: int


class MetaResponse(BaseModel):
    data: MetaData
    meta: ResponseMeta


class SourceRow(BaseModel):
    """Datenstand je Quelle: Stichtag ist reiner Datenstands-Ausweis (AD-2)."""

    source: str
    cutoff_utc: str | None
    coverage_rows: int


class SourcesData(BaseModel):
    sources: list[SourceRow]


class SourcesResponse(BaseModel):
    data: SourcesData | None
    meta: ResponseMeta


class CoverageRow(BaseModel):
    """Eine Zeile der dreistufigen Coverage-Matrix (Aggregation im Build).

    ``source_failed`` kennzeichnet Quellen, deren letzter Refresh-Lauf
    fehlgeschlagen ist (FR-47, UX-DR3): die Stufe bleibt, die Matrix zeigt
    das Flag. Alt-Snapshots ohne die Spalte liefern False.
    """

    source: str
    league: str | None
    season: int | None
    level: Literal["voll", "teilweise", "fehlt"]
    fields_total: int
    fields_full: int
    source_failed: bool = False


class CoverageData(BaseModel):
    rows: list[CoverageRow]


class CoverageResponse(BaseModel):
    data: CoverageData | None
    meta: ResponseMeta


class DqFindingRow(BaseModel):
    """Eine Zeile des DQ-Befundberichts (meta.dq_findings, FR-48/AD-12).

    ``description`` ist die deutsche Befund-Beschreibung aus der Pipeline,
    das Frontend rendert sie unveraendert.
    """

    check_type: str
    severity: Literal["kritisch", "unkritisch"]
    table_name: str
    column_name: str | None
    measured: float | None
    threshold: float | None
    description: str


class DqScopeRow(BaseModel):
    """Pruefumfang je Check und Ziel (meta.dq_scope): was lief, was nicht.

    ``fehlgeschlagen`` heisst: der Check ist intern abgebrochen und wurde
    konservativ als kritischer Befund gewertet (nie als "geprueft").
    """

    check_type: str
    target: str
    status: Literal["geprueft", "nicht_anwendbar", "fehlgeschlagen"]
    reason: str | None


class DqData(BaseModel):
    """Befunde plus Pruefumfang; ``parameters`` traegt die dq-Sektion aus
    meta.parameters (Schwellen und Schweregrade, AR-13)."""

    findings: list[DqFindingRow]
    scope: list[DqScopeRow]
    parameters: dict[str, Any]


class DqResponse(BaseModel):
    data: DqData | None
    meta: ResponseMeta


ENTITY_TYPE_LABELS = {"player": "Spieler", "club": "Verein", "game": "Spiel"}
CASE_TYPE_LABELS = {"review": "Prüffall", "audit_sample": "Stichprobe"}
METHOD_LABELS = {
    "user": "Nutzer-Entscheidung",
    "reep": "reep-Brücke",
    "fuzzy": "Fuzzy-Vorschlag",
    "game_index": "Spiel-Index",
}
DECISION_VERMERK = "Gespeichert, greift ab dem nächsten Build."
SAMPLE_PENDING = "Prüfung ausstehend"
SAMPLE_EMPTY = "Keine Auto-Matches zu prüfen"

_MAPPING_REPORT_MISSING_STATUS = (
    "Der aktive Snapshot trägt keinen Mapping-Bericht. "
    "Ein neuer Build (squadvector-pipeline build) schreibt ihn."
)


class MappingFieldValue(BaseModel):
    """Ein Quellenwert eines Feld-Vergleichs; ``abgedeckt`` False rendert
    als gestricheltes Tag (Quelle deckt das Feld nicht ab)."""

    quelle: str
    wert: str | None
    abgedeckt: bool


class MappingField(BaseModel):
    """Feld-Vergleich der Pruef-Queue: Quellenwerte nebeneinander (UX-DR20)."""

    label: str
    werte: list[MappingFieldValue]
    weicht_ab: bool


class MappingQueueCase(BaseModel):
    """Ein offener Fall der Pruef-Queue (review oder audit_sample)."""

    case_id: str
    case_type: Literal["review", "audit_sample"]
    case_type_label: str
    source_pair: str
    source: str
    entity_type: Literal["player", "club", "game"]
    entity_type_label: str
    source_entity_id: str
    source_label: str
    candidate_id: str | None
    candidate_label: str | None
    score: float | None
    method: str | None
    method_label: str | None
    fields: list[MappingField]


class MappingQueueData(BaseModel):
    cases: list[MappingQueueCase]
    offene_gesamt: int


class MappingQueueResponse(BaseModel):
    data: MappingQueueData | None
    meta: ResponseMeta


class MappingDecisionRequest(BaseModel):
    """Entscheidung zu einem Queue-Fall (rebuild-stabiler Schluessel)."""

    source: str
    entity_type: Literal["player", "club", "game"]
    source_entity_id: str
    action: Literal["bestaetigt", "abgelehnt", "manuell"]
    canonical_id: str | None = None


class MappingDecisionData(BaseModel):
    source: str
    entity_type: str
    source_entity_id: str
    action: str
    canonical_id: str | None
    created_at: str
    vermerk: str


class MappingDecisionResponse(BaseModel):
    data: MappingDecisionData
    meta: ResponseMeta


class MappingReportRow(BaseModel):
    """Zaehlzeile je Quellenpaar und Entitaets-Typ (FR-46).

    ``entschieden`` zaehlt Faelle dieses Paars/Typs mit neuer
    Nutzer-Entscheidung seit dem Build (Overlay): sie greifen ab dem
    naechsten Build.
    """

    source_pair: str
    entity_type: Literal["player", "club", "game"]
    entity_type_label: str
    total: int
    auto: int
    review: int
    manual: int
    unmatched: int
    match_rate: float | None
    entschieden: int


class MappingSampleRow(BaseModel):
    """Stichproben-Ausweis je Quellenpaar (AR-16): Umfang, Datum, Quote."""

    source_pair: str
    sample_size: int
    planned_size: int
    auto_total: int
    drawn_at_utc: str
    geprueft: int
    fehlmatch: int
    fehlmatch_quote: float | None
    status_text: str


class MappingReportData(BaseModel):
    rows: list[MappingReportRow]
    samples: list[MappingSampleRow]
    entschieden_gesamt: int
    vermerk: str | None


class MappingReportResponse(BaseModel):
    data: MappingReportData | None
    meta: ResponseMeta


class JobSourceRow(BaseModel):
    """Fortschritt je Quelle eines Jobs (AD-6): Status, Meldung, Protokoll-Auszug."""

    name: str
    status: Literal["ausstehend", "laeuft", "ok", "fehler", "budget_stopp"]
    message: str
    requests: int
    duration_s: float
    protokoll: list[str]


class JobData(BaseModel):
    """Inhalt von status.json (AD-6): festes Zustands-Enum, Phase, PID, Heartbeat.

    ``message`` traegt die deutsche Abschluss- oder Fehlermeldung (bei
    verwaisten Jobs den Grund "verwaist: ...").
    """

    job_id: str
    job_type: str
    state: Literal["queued", "running", "succeeded", "failed", "cancelled"]
    phase: str
    pid: int | None
    heartbeat_utc: str | None
    started_at_utc: str | None
    finished_at_utc: str | None
    message: str | None
    cancel_requested: bool
    sources: list[JobSourceRow]


class JobResponse(BaseModel):
    data: JobData
    meta: ResponseMeta


class JobListData(BaseModel):
    jobs: list[JobData]


class JobListResponse(BaseModel):
    data: JobListData
    meta: ResponseMeta


class JobStartRequest(BaseModel):
    """Refresh-Start; ``source`` filtert auf genau eine Quelle (Einzel-Retry)."""

    source: str | None = None


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Startup: app.db anlegen und migrieren (AR-6, einziger Schreiber).

    Ein Fehler (z. B. DATA_DIR unter /mnt) verhindert den Start nicht:
    Snapshot-Endpoints degradieren definiert, Entscheidungen antworten
    mit problem+json.
    """
    try:
        connect_for_api(get_data_dir()).close()
    except (UserStoreError, ValueError, OSError) as exc:
        log.warning("Nutzer-Store beim Start nicht verfuegbar: %s", exc)
    yield


app = FastAPI(title="SquadVector API", version=__version__, lifespan=_lifespan)


def _problem(
    request: Request,
    status: int,
    detail: str,
    extra: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    content: dict[str, Any] = Problem(
        title=_status_title(status),
        status=status,
        detail=detail,
        instance=request.url.path,
    ).model_dump()
    if extra:
        content.update(extra)
    return JSONResponse(
        content=content, status_code=status, media_type=PROBLEM_JSON, headers=headers
    )


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    detail = exc.detail if isinstance(exc.detail, str) else "Anfrage fehlgeschlagen."
    if detail == "Not Found":
        detail = "Der angeforderte Pfad existiert nicht."
    return _problem(request, exc.status_code, detail, headers=exc.headers)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    return _problem(
        request,
        422,
        "Die Anfrage enthält ungültige Parameter.",
        extra={"errors": jsonable_encoder(exc.errors())},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    return _problem(request, 500, "Ein unerwarteter Fehler ist aufgetreten.")


_PROBLEM_RESPONSES = {
    500: {
        "description": "Interner Serverfehler",
        "content": {PROBLEM_JSON: {"schema": Problem.model_json_schema()}},
    },
}


def _response_meta(
    state: snapshot.SnapshotState, parameters: CoverageParameters | None = None
) -> ResponseMeta:
    return ResponseMeta(
        snapshot_id=state.snapshot_id,
        data_status=state.status,
        cutoff_utc=state.cutoff_utc,
        parameters=parameters,
    )


def _as_utc_iso(value: Any) -> str | None:
    """DuckDB-TIMESTAMP kommt naiv zurueck (UTC-Konvention der Pipeline)."""
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat()
    return str(value)


def _refused_state(state: snapshot.SnapshotState, exc: Exception) -> snapshot.SnapshotState:
    """Lesefehler an der Snapshot-DB sind definierte Zustaende, nie 500."""
    return snapshot.SnapshotState(
        snapshot_id=None,
        manifest=None,
        db_path=None,
        status=f"Aktiver Snapshot {state.snapshot_id} laesst sich nicht lesen: {exc}",
    )


_DQ_REPORT_MISSING_STATUS = (
    "Der aktive Snapshot trägt keinen DQ-Bericht. "
    "Ein neuer Build (squadvector-pipeline build) schreibt ihn."
)


def _finite_or_none(value: Any) -> float | None:
    """NaN/inf aus der Snapshot-DB defensiv auf None: JSON kennt beides nicht."""
    if value is None:
        return None
    number = float(value)
    return number if math.isfinite(number) else None


# Die Endpoints sind bewusst sync (def, nicht async def): FastAPI fuehrt sie
# im Threadpool aus, das blockierende DuckDB-I/O haelt so nie den Event-Loop.


@app.get(
    "/api/meta",
    response_model=MetaResponse,
    summary="App- und Datenstand",
    responses=_PROBLEM_RESPONSES,
)
def get_meta() -> MetaResponse:
    state = snapshot.get_state()
    return MetaResponse(
        data=MetaData(app_version=__version__, schema_version=SNAPSHOT_SCHEMA_VERSION),
        meta=_response_meta(state),
    )


@app.get(
    "/api/data/sources",
    response_model=SourcesResponse,
    summary="Datenstand je Quelle",
    responses=_PROBLEM_RESPONSES,
)
def get_data_sources() -> SourcesResponse:
    state = snapshot.get_state()
    if not state.is_active:
        return SourcesResponse(data=None, meta=_response_meta(state))
    try:
        con = snapshot.open_connection(state)
        try:
            rows = con.execute(
                "SELECT source, cutoff_utc, coverage_rows FROM meta.sources ORDER BY source"
            ).fetchall()
        finally:
            con.close()
    except duckdb.Error as exc:
        return SourcesResponse(data=None, meta=_response_meta(_refused_state(state, exc)))
    # Unerwartete Zellwerte (NULL statt Zahl, falscher Typ) sind ein
    # definierter Verweigerungszustand, nie ein 500er.
    try:
        data = SourcesData(
            sources=[
                SourceRow(
                    source=row[0],
                    cutoff_utc=_as_utc_iso(row[1]),
                    coverage_rows=int(row[2]),
                )
                for row in rows
            ]
        )
    except (ValueError, TypeError) as exc:
        return SourcesResponse(data=None, meta=_response_meta(_refused_state(state, exc)))
    return SourcesResponse(data=data, meta=_response_meta(state))


@app.get(
    "/api/data/coverage",
    response_model=CoverageResponse,
    summary="Coverage-Matrix (dreistufig, Grenzen aus meta.parameters)",
    responses=_PROBLEM_RESPONSES,
)
def get_data_coverage() -> CoverageResponse:
    state = snapshot.get_state()
    if not state.is_active:
        return CoverageResponse(data=None, meta=_response_meta(state))
    try:
        con = snapshot.open_connection(state)
        try:
            try:
                rows = con.execute(
                    """
                    SELECT source, league, season, level, fields_total, fields_full,
                           source_failed
                    FROM meta.coverage_levels
                    ORDER BY source, league NULLS FIRST, season NULLS FIRST
                    """
                ).fetchall()
            except duckdb.BinderException:
                # Alt-Snapshot von vor Story 1.7 ohne source_failed-Spalte:
                # Flag defensiv False, die Matrix bleibt ladbar.
                rows = [
                    (*row, False)
                    for row in con.execute(
                        """
                        SELECT source, league, season, level, fields_total, fields_full
                        FROM meta.coverage_levels
                        ORDER BY source, league NULLS FIRST, season NULLS FIRST
                        """
                    ).fetchall()
                ]
            raw_params = dict(
                con.execute("SELECT key, value_json FROM meta.parameters").fetchall()
            )
        finally:
            con.close()
    except duckdb.Error as exc:
        return CoverageResponse(data=None, meta=_response_meta(_refused_state(state, exc)))

    # Kaputte Parameter (ungueltiges JSON, falsche Typen) und unerwartete
    # Zellwerte (level ausserhalb der drei Stufen, NULL statt Zahl) sind
    # definierte Verweigerungszustaende, nie ein 500er.
    parameters: CoverageParameters | None = None
    try:
        if "coverage.voll" in raw_params and "coverage.teilweise" in raw_params:
            parameters = CoverageParameters(
                voll=json.loads(raw_params["coverage.voll"]),
                teilweise=json.loads(raw_params["coverage.teilweise"]),
            )
    except (ValueError, TypeError) as exc:
        return CoverageResponse(data=None, meta=_response_meta(_refused_state(state, exc)))
    try:
        data = CoverageData(
            rows=[
                CoverageRow(
                    source=row[0],
                    league=row[1],
                    season=row[2],
                    level=row[3],
                    fields_total=int(row[4]),
                    fields_full=int(row[5]),
                    source_failed=bool(row[6]),
                )
                for row in rows
            ]
        )
    except (ValueError, TypeError) as exc:
        return CoverageResponse(data=None, meta=_response_meta(_refused_state(state, exc)))
    return CoverageResponse(data=data, meta=_response_meta(state, parameters=parameters))


@app.get(
    "/api/data/dq",
    response_model=DqResponse,
    summary="DQ-Befunde und Pruefumfang des aktiven Snapshots",
    responses=_PROBLEM_RESPONSES,
)
def get_data_dq() -> DqResponse:
    state = snapshot.get_state()
    if not state.is_active:
        return DqResponse(data=None, meta=_response_meta(state))
    try:
        con = snapshot.open_connection(state)
        try:
            finding_rows = con.execute(
                """
                SELECT check_type, severity, table_name, column_name,
                       measured, threshold, description
                FROM meta.dq_findings
                ORDER BY CASE severity WHEN 'kritisch' THEN 0 ELSE 1 END,
                         check_type, table_name, column_name NULLS FIRST
                """
            ).fetchall()
            scope_rows = con.execute(
                "SELECT check_type, target, status, reason FROM meta.dq_scope "
                "ORDER BY check_type, target"
            ).fetchall()
            raw_params = con.execute(
                "SELECT value_json FROM meta.parameters WHERE key = 'dq'"
            ).fetchone()
        finally:
            con.close()
    except duckdb.CatalogException:
        # Alt-Snapshot von vor Story 1.5 ohne dq-Tabellen: definierte
        # Verweigerung mit Handlungsanleitung statt englischem Catalog-Fehler.
        return DqResponse(
            data=None,
            meta=_response_meta(
                snapshot.SnapshotState(
                    snapshot_id=None,
                    manifest=None,
                    db_path=None,
                    status=_DQ_REPORT_MISSING_STATUS,
                )
            ),
        )
    except duckdb.Error as exc:
        return DqResponse(data=None, meta=_response_meta(_refused_state(state, exc)))
    # Kaputte Parameter oder unerwartete Zellwerte (severity/status ausserhalb
    # der Enums, falsche Typen) sind definierte Verweigerungszustaende.
    try:
        parameters = json.loads(raw_params[0]) if raw_params else {}
        if not isinstance(parameters, dict):
            raise TypeError("meta.parameters['dq'] ist kein Objekt")
        data = DqData(
            findings=[
                DqFindingRow(
                    check_type=row[0],
                    severity=row[1],
                    table_name=row[2],
                    column_name=row[3],
                    measured=_finite_or_none(row[4]),
                    threshold=_finite_or_none(row[5]),
                    description=row[6],
                )
                for row in finding_rows
            ],
            scope=[
                DqScopeRow(check_type=row[0], target=row[1], status=row[2], reason=row[3])
                for row in scope_rows
            ],
            parameters=parameters,
        )
    except (ValueError, TypeError) as exc:
        return DqResponse(data=None, meta=_response_meta(_refused_state(state, exc)))
    return DqResponse(data=data, meta=_response_meta(state))


def _store_latest_decisions() -> dict:
    """Juengste Entscheidung je Schluessel, strikt read-only (AR-6).

    GET-Pfade legen den Store nie an und migrieren nie: eine fehlende
    app.db ist der definierte leere Overlay. connect_for_api (anlegen,
    migrieren) laeuft nur im lifespan und im POST-Pfad.
    """
    return read_latest_decisions(get_data_dir())


_QUEUE_COLUMNS = (
    "case_id, case_type, source_pair, source, entity_type, source_entity_id, "
    "source_label, candidate_id, candidate_label, score, method, fields_json"
)


def _queue_case_from_row(row: tuple) -> MappingQueueCase:
    fields_raw = json.loads(row[11])
    if not isinstance(fields_raw, list):
        raise TypeError("fields_json ist keine Liste")
    return MappingQueueCase(
        case_id=row[0],
        case_type=row[1],
        case_type_label=CASE_TYPE_LABELS.get(row[1], row[1]),
        source_pair=row[2],
        source=row[3],
        entity_type=row[4],
        entity_type_label=ENTITY_TYPE_LABELS.get(row[4], row[4]),
        source_entity_id=row[5],
        source_label=row[6],
        candidate_id=None if row[7] is None else str(row[7]),
        candidate_label=row[8],
        score=_finite_or_none(row[9]),
        method=row[10],
        method_label=METHOD_LABELS.get(row[10]) if row[10] else None,
        fields=[MappingField(**f) for f in fields_raw],
    )


@app.get(
    "/api/mapping/queue",
    response_model=MappingQueueResponse,
    summary="Prüf-Queue: offene review- und Stichproben-Fälle (Overlay)",
    responses=_PROBLEM_RESPONSES,
)
def get_mapping_queue(
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
) -> MappingQueueResponse:
    state = snapshot.get_state()
    if not state.is_active:
        return MappingQueueResponse(data=None, meta=_response_meta(state))
    try:
        con = snapshot.open_connection(state)
        try:
            rows = con.execute(
                f"SELECT {_QUEUE_COLUMNS} FROM meta.mapping_queue "
                "ORDER BY CASE case_type WHEN 'review' THEN 0 ELSE 1 END, "
                "source_pair, entity_type, source_label, source_entity_id"
            ).fetchall()
        finally:
            con.close()
    except duckdb.CatalogException:
        # Alt-Snapshot von vor Story 1.6 ohne Mapping-Tabellen: definierte
        # Verweigerung mit Handlungsanleitung.
        return MappingQueueResponse(
            data=None,
            meta=_response_meta(
                snapshot.SnapshotState(
                    snapshot_id=None,
                    manifest=None,
                    db_path=None,
                    status=_MAPPING_REPORT_MISSING_STATUS,
                )
            ),
        )
    except duckdb.Error as exc:
        return MappingQueueResponse(data=None, meta=_response_meta(_refused_state(state, exc)))
    # Overlay (AR-6): entschiedene Faelle verschwinden sofort aus der Queue,
    # der Snapshot selbst aendert sich erst beim Rebuild.
    try:
        decisions = _store_latest_decisions()
    except (UserStoreError, ValueError, OSError) as exc:
        return MappingQueueResponse(data=None, meta=_response_meta(_refused_state(state, exc)))
    # offene_gesamt zaehlt ueber den vollen Overlay, cases ist die Seite
    # [offset, offset+limit) — die UI laedt mit "Mehr anzeigen" nach.
    try:
        open_rows = [row for row in rows if (row[3], row[5], row[4]) not in decisions]
        cases = [
            _queue_case_from_row(row) for row in open_rows[offset : offset + limit]
        ]
    except (ValueError, TypeError) as exc:
        return MappingQueueResponse(data=None, meta=_response_meta(_refused_state(state, exc)))
    return MappingQueueResponse(
        data=MappingQueueData(cases=cases, offene_gesamt=len(open_rows)),
        meta=_response_meta(state),
    )


def _problem_422(detail: str) -> HTTPException:
    return HTTPException(status_code=422, detail=detail)


def _validate_manual_target(
    con: duckdb.DuckDBPyConnection, entity_type: str, canonical_id: str | None
) -> int:
    """Gueltige Ziel-ID bei manueller Zuordnung: existiert im core-Register."""
    if canonical_id is None or not str(canonical_id).strip():
        raise _problem_422(
            "Für die manuelle Zuordnung fehlt die kanonische Ziel-ID."
        )
    try:
        target = int(str(canonical_id).strip())
    except ValueError:
        raise _problem_422(
            f"Ungültige Ziel-ID '{canonical_id}': erwartet wird eine "
            "numerische Transfermarkt-ID."
        ) from None
    # BIGINT-Range vor der DB-Abfrage pruefen: ein Überlauf ist ein
    # Eingabefehler (422), kein Snapshot-Lesefehler (409).
    if not -(2**63) <= target < 2**63:
        raise _problem_422(
            f"Ungültige Ziel-ID '{target}': außerhalb des gültigen ID-Bereichs."
        )
    table = {"player": "core.player", "club": "core.club", "game": "core.game"}[entity_type]
    id_column = {"player": "player_id", "club": "club_id", "game": "game_id"}[entity_type]
    exists = con.execute(
        f"SELECT count(*) FROM {table} WHERE {id_column} = ?", [target]
    ).fetchone()[0]
    if not exists:
        raise _problem_422(
            f"Ungültige Ziel-ID '{target}': im Register ({table}) des aktiven "
            "Snapshots nicht vorhanden."
        )
    return target


@app.post(
    "/api/mapping/decisions",
    response_model=MappingDecisionResponse,
    summary="Entscheidung zu einem Queue-Fall speichern (append-only)",
    responses=_PROBLEM_RESPONSES,
)
def post_mapping_decision(request: MappingDecisionRequest) -> MappingDecisionResponse:
    state = snapshot.get_state()
    if not state.is_active:
        raise HTTPException(
            status_code=409,
            detail=(
                "Kein Snapshot aktiv: ohne aktiven Snapshot gibt es keine "
                "bekannten Fälle. Erst einen Build ausführen "
                "(squadvector-pipeline build)."
            ),
        )
    try:
        con = snapshot.open_connection(state)
        try:
            case_row = con.execute(
                "SELECT candidate_id FROM meta.mapping_queue "
                "WHERE source = ? AND entity_type = ? AND source_entity_id = ? "
                "LIMIT 1",
                [request.source, request.entity_type, request.source_entity_id],
            ).fetchone()
            if case_row is None:
                raise _problem_422(
                    "Unbekannter Fall: der Schlüssel "
                    f"({request.source}, {request.entity_type}, "
                    f"{request.source_entity_id}) steht nicht in der Prüf-Queue "
                    "des aktiven Snapshots."
                )
            if request.action == ACTION_BESTAETIGT:
                if case_row[0] is None:
                    raise _problem_422(
                        "Der Fall trägt keinen Kandidaten: bestätigen ist nicht "
                        "möglich, bitte manuell zuordnen oder ablehnen."
                    )
                canonical: str | None = str(int(case_row[0]))
                # Bestätigt bestaetigt immer den Kandidaten des Falls: eine
                # mitgesendete abweichende Ziel-ID waere ein stiller Konflikt.
                if (
                    request.canonical_id is not None
                    and str(request.canonical_id).strip() != canonical
                ):
                    raise _problem_422(
                        "Bestätigen trägt keine eigene Ziel-ID: der Fall wird "
                        f"auf den Kandidaten (ID {canonical}) bestätigt. Für "
                        "eine andere Ziel-ID bitte manuell zuordnen."
                    )
            elif request.action == ACTION_MANUELL:
                canonical = str(
                    _validate_manual_target(con, request.entity_type, request.canonical_id)
                )
            else:  # abgelehnt
                if request.canonical_id is not None:
                    raise _problem_422(
                        "Ablehnen trägt keine Ziel-ID: bitte das Feld leer lassen."
                    )
                canonical = None
        finally:
            con.close()
    except duckdb.CatalogException:
        raise HTTPException(status_code=409, detail=_MAPPING_REPORT_MISSING_STATUS) from None
    except duckdb.Error as exc:
        raise HTTPException(
            status_code=409,
            detail=f"Aktiver Snapshot {state.snapshot_id} lässt sich nicht lesen: {exc}",
        ) from exc

    try:
        store = connect_for_api(get_data_dir())
        try:
            decision = insert_decision(
                store,
                entity_type=request.entity_type,
                source=request.source,
                source_entity_id=request.source_entity_id,
                action=request.action,
                canonical_id=canonical,
            )
        finally:
            store.close()
    except (UserStoreError, ValueError, OSError) as exc:
        raise HTTPException(
            status_code=409, detail=f"Nutzer-Store nicht beschreibbar: {exc}"
        ) from exc
    return MappingDecisionResponse(
        data=MappingDecisionData(
            source=decision.source,
            entity_type=decision.entity_type,
            source_entity_id=decision.source_entity_id,
            action=decision.action,
            canonical_id=decision.canonical_id,
            created_at=decision.created_at,
            vermerk=DECISION_VERMERK,
        ),
        meta=_response_meta(state),
    )


@app.get(
    "/api/mapping/report",
    response_model=MappingReportResponse,
    summary="Mapping-Report je Quellenpaar inkl. Stichprobe (Overlay)",
    responses=_PROBLEM_RESPONSES,
)
def get_mapping_report() -> MappingReportResponse:
    state = snapshot.get_state()
    if not state.is_active:
        return MappingReportResponse(data=None, meta=_response_meta(state))
    try:
        con = snapshot.open_connection(state)
        try:
            report_rows = con.execute(
                "SELECT source_pair, entity_type, total, auto, review, manual, "
                "unmatched, match_rate FROM meta.mapping_report "
                "ORDER BY source_pair, entity_type"
            ).fetchall()
            sample_rows = con.execute(
                "SELECT source_pair, sample_size, planned_size, auto_total, "
                "drawn_at_utc FROM meta.mapping_sample ORDER BY source_pair"
            ).fetchall()
            queue_keys = con.execute(
                "SELECT source, entity_type, source_entity_id, source_pair, "
                "case_type, candidate_id FROM meta.mapping_queue"
            ).fetchall()
        finally:
            con.close()
    except duckdb.CatalogException:
        return MappingReportResponse(
            data=None,
            meta=_response_meta(
                snapshot.SnapshotState(
                    snapshot_id=None,
                    manifest=None,
                    db_path=None,
                    status=_MAPPING_REPORT_MISSING_STATUS,
                )
            ),
        )
    except duckdb.Error as exc:
        return MappingReportResponse(
            data=None, meta=_response_meta(_refused_state(state, exc))
        )
    try:
        decisions = _store_latest_decisions()
    except (UserStoreError, ValueError, OSError) as exc:
        return MappingReportResponse(
            data=None, meta=_response_meta(_refused_state(state, exc))
        )

    # Overlay: Entscheidungen zu Faellen dieses Snapshots zaehlen als
    # "entschieden, greift ab naechstem Build"; Stichproben-Entscheidungen
    # bilden die Fehlmatch-Quote (abgelehnt/manuell = Fehlmatch).
    decided_by_row: dict[tuple[str, str], int] = {}
    sample_checked: dict[str, int] = {}
    sample_fehlmatch: dict[str, int] = {}
    entschieden_gesamt = 0
    for source, entity_type, source_entity_id, source_pair, case_type, candidate_id in queue_keys:
        decision = decisions.get((source, source_entity_id, entity_type))
        if decision is None:
            continue
        entschieden_gesamt += 1
        key = (source_pair, entity_type)
        decided_by_row[key] = decided_by_row.get(key, 0) + 1
        if case_type == "audit_sample":
            sample_checked[source_pair] = sample_checked.get(source_pair, 0) + 1
            # Fehlmatch: abgelehnt oder manuell auf eine ANDERE ID.
            # Manuell mit ID == Kandidat ist inhaltlich eine Bestätigung.
            fehlmatch = decision.action == ACTION_ABGELEHNT or (
                decision.action == ACTION_MANUELL
                and (
                    candidate_id is None
                    or str(decision.canonical_id) != str(int(candidate_id))
                )
            )
            if fehlmatch:
                sample_fehlmatch[source_pair] = sample_fehlmatch.get(source_pair, 0) + 1

    try:
        rows = [
            MappingReportRow(
                source_pair=row[0],
                entity_type=row[1],
                entity_type_label=ENTITY_TYPE_LABELS.get(row[1], row[1]),
                total=int(row[2]),
                auto=int(row[3]),
                review=int(row[4]),
                manual=int(row[5]),
                unmatched=int(row[6]),
                match_rate=_finite_or_none(row[7]),
                entschieden=decided_by_row.get((row[0], row[1]), 0),
            )
            for row in report_rows
        ]
        samples = []
        for row in sample_rows:
            pair = row[0]
            geprueft = sample_checked.get(pair, 0)
            fehlmatch = sample_fehlmatch.get(pair, 0)
            if int(row[1]) == 0:
                # Leere Stichprobe (keine Auto-Matches im Pool): definierter
                # Status statt einem irrefuehrenden "Prüfung ausstehend".
                quote = None
                status_text = SAMPLE_EMPTY
            elif geprueft:
                quote = fehlmatch / geprueft
                status_text = (
                    f"{geprueft} von {int(row[1])} geprüft, "
                    f"{fehlmatch} Fehlmatch(es)"
                )
            else:
                quote = None
                status_text = SAMPLE_PENDING
            samples.append(
                MappingSampleRow(
                    source_pair=pair,
                    sample_size=int(row[1]),
                    planned_size=int(row[2]),
                    auto_total=int(row[3]),
                    drawn_at_utc=str(row[4]),
                    geprueft=geprueft,
                    fehlmatch=fehlmatch,
                    fehlmatch_quote=quote,
                    status_text=status_text,
                )
            )
    except (ValueError, TypeError) as exc:
        return MappingReportResponse(
            data=None, meta=_response_meta(_refused_state(state, exc))
        )
    vermerk = (
        f"{entschieden_gesamt} Entscheidung(en) gespeichert, sie greifen ab "
        "dem nächsten Build."
        if entschieden_gesamt
        else None
    )
    return MappingReportResponse(
        data=MappingReportData(
            rows=rows,
            samples=samples,
            entschieden_gesamt=entschieden_gesamt,
            vermerk=vermerk,
        ),
        meta=_response_meta(state),
    )


# --- Jobs (AD-6): API startet detacht, liest Status nur, pollt kurz ---------

_JOBS_LIST_LIMIT = 20
# Nach dem detachten Start kurz auf status.json warten (der Job-Prozess
# schreibt sie beim Anlaufen): laenger als diese Frist ohne Datei heisst,
# der Prozess ist nicht angelaufen. Grosszuegig bemessen: die Python-Importe
# des Job-Prozesses kommen vom Repo unter /mnt/c (9p-Dateisystem) und
# brauchen im Kaltstart zweistellige Sekunden.
_JOB_START_TIMEOUT_S = 20.0


def _jobs_data_dir():
    try:
        return get_data_dir()
    except (ValueError, OSError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


# mtime-Cache der jobs-Config: domain.yaml aendert sich praktisch nie, das
# YAML-Parsen muss nicht auf jedem Poll-Request laufen. Schluessel ist
# (Pfad, mtime): ein editiertes File laedt beim naechsten Request frisch.
_jobs_config_cache: tuple[str, float, core_jobs.JobsConfig] | None = None


def _jobs_config() -> core_jobs.JobsConfig:
    global _jobs_config_cache
    path = get_configs_dir() / "domain.yaml"
    try:
        mtime = path.stat().st_mtime
    except OSError:
        mtime = -1.0
    cached = _jobs_config_cache
    if cached is not None and cached[0] == str(path) and cached[1] == mtime:
        return cached[2]
    try:
        config = core_jobs.load_jobs_config()
    except core_jobs.JobStatusError as exc:
        # Kaputte domain.yaml ist ein Server-Konfigurationsfehler: deutsche
        # Meldung statt generischem Traceback-500.
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    _jobs_config_cache = (str(path), mtime, config)
    return config


# Vom API-Prozess detacht gestartete Job-Prozesse: die Kinder muessen
# nicht-blockierend gewartet werden (poll), sonst haengen sie nach dem
# Ende als Zombies am uvicorn-Parent — os.kill(pid, 0) meldet sie dann
# ewig als lebendig und die Sicher-tot-Persistenz griffe nie.
_spawned_jobs: list[subprocess.Popen] = []
_spawned_jobs_lock = threading.Lock()


def _reap_spawned_jobs() -> None:
    """Nicht-blockierendes Reaping bei jedem Job-Read/-Start."""
    with _spawned_jobs_lock:
        _spawned_jobs[:] = [proc for proc in _spawned_jobs if proc.poll() is None]


def _job_data(status: core_jobs.JobStatus) -> JobData:
    return JobData(
        job_id=status.job_id,
        job_type=status.job_type,
        state=status.state,
        phase=status.phase,
        pid=status.pid,
        heartbeat_utc=status.heartbeat_utc,
        started_at_utc=status.started_at_utc,
        finished_at_utc=status.finished_at_utc,
        message=status.message,
        cancel_requested=status.cancel_requested,
        sources=[
            JobSourceRow(
                name=s.name,
                status=s.status,
                message=s.message,
                requests=s.requests,
                duration_s=s.duration_s,
                protokoll=s.protokoll,
            )
            for s in status.sources
        ],
    )


def _read_job_checked(directory, config: core_jobs.JobsConfig) -> core_jobs.JobStatus:
    """Liest einen Job und ueberlagert die Verwaist-Markierung (AD-6).

    Der Status-Kanal gehoert dem Job-Prozess: die API persistiert die
    Markierung grundsaetzlich NICHT, sie ueberlagert nur beim Lesen.
    Einzige dokumentierte Ausnahme (AC "markiert", Design Note): ist der
    Prozess sicher tot (PID weg), schreibt die API den finalen
    failed-Status atomar — es gibt keinen lebenden Schreiber mehr, der
    kollidieren koennte, und der Endzustand bleibt so ueber Neustarts stabil.
    """
    status = core_jobs.read_status(directory)
    reason = core_jobs.orphan_reason(
        status, orphan_after_seconds=config.orphan_after_seconds
    )
    if reason is None:
        return status
    if status.pid is not None and not core_jobs.pid_alive(status.pid):
        # TOCTOU-Schutz: zwischen Status-Read und PID-Pruefung kann der Job
        # legitim terminiert sein — den Status ERNEUT lesen und nur einen
        # weiterhin nicht-terminalen Zustand persistieren, sonst wuerde die
        # API einen echten Endzustand mit failed ueberschreiben.
        try:
            fresh = core_jobs.read_status(directory)
        except core_jobs.JobStatusError:
            fresh = status
        if fresh.state in core_jobs.TERMINAL_STATES:
            return fresh
        overlaid = core_jobs.orphaned_status(fresh, reason)
        try:
            core_jobs.write_status(directory, overlaid)
        except OSError:
            # Persistenz ist Komfort (stabiler Endzustand ueber Neustarts),
            # kein Kontrakt: bei Schreibfehlern reicht die Ueberlagerung.
            pass
        return overlaid
    return core_jobs.orphaned_status(status, reason)


def _job_dir_or_404(data_dir, job_id: str):
    try:
        directory = core_jobs.job_dir(data_dir, job_id)
    except core_jobs.JobStatusError:
        raise HTTPException(
            status_code=404, detail=f"Unbekannter Job '{job_id}'."
        ) from None
    if not directory.is_dir():
        raise HTTPException(status_code=404, detail=f"Unbekannter Job '{job_id}'.")
    return directory


def _refresh_command(job_id: str, source: str | None) -> list[str]:
    """Detachter Start ueber den Interpreter der API (uv-Workspace-venv):
    unabhaengig von cwd und PATH, die Pipeline ist im selben venv installiert."""
    command = [sys.executable, "-m", "squadvector_pipeline.cli", "refresh", "--job-id", job_id]
    if source:
        command += ["--source", source]
    return command


# Quellen-Namen sind technische Bezeichner (Registry-Keys), keine freien
# Texte: der Guard haelt Argument-artige ('-x') und Sonderzeichen-Eingaben
# von der Kommandozeile des Job-Prozesses fern.
_SOURCE_NAME_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")


def _validated_source(raw: str | None) -> str | None:
    if raw is None:
        return None
    source = raw.strip()
    if not source or source.startswith("-") or not _SOURCE_NAME_PATTERN.match(source):
        raise HTTPException(
            status_code=422,
            detail=(
                f"Ungueltiger Quellen-Name '{raw}': erlaubt sind Buchstaben, "
                "Ziffern, '_' und '-' (ohne fuehrendes '-')."
            ),
        )
    return source


def _active_job_id(data_dir, config: core_jobs.JobsConfig) -> str | None:
    """Juengster nicht-terminaler, nicht-verwaister Job (Kaltstart-Fenster:
    das Lock existiert erst, wenn der Job-Prozess angelaufen ist)."""
    for job_id in core_jobs.list_job_ids(data_dir)[:_JOBS_LIST_LIMIT]:
        try:
            status = core_jobs.read_status(core_jobs.job_dir(data_dir, job_id))
        except core_jobs.JobStatusError:
            continue
        if status.state in core_jobs.TERMINAL_STATES:
            continue
        if (
            core_jobs.orphan_reason(
                status, orphan_after_seconds=config.orphan_after_seconds
            )
            is None
        ):
            return job_id
    return None


@app.post(
    "/api/jobs/refresh",
    response_model=JobResponse,
    summary="Refresh-Job detacht starten (Single-Flight, 409 bei laufendem Lauf)",
    responses=_PROBLEM_RESPONSES,
)
def post_jobs_refresh(request: JobStartRequest) -> JobResponse:
    state = snapshot.get_state()
    data_dir = _jobs_data_dir()
    config = _jobs_config()
    source = _validated_source(request.source)
    _reap_spawned_jobs()

    # Single-Flight (AD-6): das OS-Lockfile entscheidet. Die Probe liest die
    # Owner-Datei des Lock-Halters (kein flock) fuer die 409-Meldung; das
    # Restrisiko des Rennfensters faengt das echte Lock im Job-Prozess ab
    # (failed-Job statt Doppel-Lauf).
    owner = core_jobs.probe_lock_owner(data_dir)
    if owner is not None:
        running_id = owner.removeprefix("job:") if owner.startswith("job:") else None
        detail = (
            f"Ein Pipeline-Lauf ist bereits aktiv (Job {running_id}). "
            "Bitte warten, bis er beendet ist."
            if running_id
            else f"Ein Pipeline-Lauf ist bereits aktiv ({owner}). "
            "Bitte warten, bis er beendet ist."
        )
        raise HTTPException(status_code=409, detail=detail)

    # Kaltstart-Fenster schliessen: ein frisch gestarteter Job hat das Lock
    # eventuell noch nicht genommen (Python-Importe unter /mnt/c brauchen
    # Sekunden) — ein nicht-terminaler, nicht-verwaister Job zaehlt als aktiv.
    active_id = _active_job_id(data_dir, config)
    if active_id is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Ein Pipeline-Lauf ist bereits aktiv (Job {active_id}). "
                "Bitte warten, bis er beendet ist."
            ),
        )

    job_id = core_jobs.new_job_id()
    directory = core_jobs.job_dir(data_dir, job_id)
    try:
        directory.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Job-Verzeichnis {directory} laesst sich nicht anlegen: {exc}",
        ) from exc
    log_path = directory / core_jobs.LOG_FILENAME
    try:
        # stdout/stderr in die Log-Datei (Design Note AD-6): auch Fehler vor
        # dem ersten status.json-Schreiben (Importfehler) bleiben sichtbar.
        # Append-Modus, der Job-Prozess loggt ueber stderr in dieselbe Datei.
        with open(log_path, "a", encoding="utf-8") as log_handle:
            proc = subprocess.Popen(  # noqa: S603 - Kommandozeile mit validiertem source
                _refresh_command(job_id, source),
                start_new_session=True,  # detacht: ueberlebt den API-Prozess
                stdout=log_handle,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
            )
    except OSError as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Der Refresh-Prozess laesst sich nicht starten: {exc}",
        ) from exc
    with _spawned_jobs_lock:
        _spawned_jobs.append(proc)

    # Kurz auf das erste status.json warten (der Job-Prozess schreibt es beim
    # Anlaufen): die Antwort traegt dann den echten queued/running-Zustand.
    deadline = time.monotonic() + _JOB_START_TIMEOUT_S
    while time.monotonic() < deadline:
        try:
            status = _read_job_checked(directory, config)
            return JobResponse(data=_job_data(status), meta=_response_meta(state))
        except core_jobs.JobStatusError:
            time.sleep(0.05)
    # Timeout ohne status.json: kein Fehler — der Prozess laeuft weiter und
    # wird ueber die Job-Liste sichtbar, sobald er sein status.json schreibt.
    # Die Antwort ist ein synthetischer queued-Status mit Hinweis.
    log.warning(
        "Refresh-Job %s: nach %.0fs noch kein status.json (Log: %s).",
        job_id,
        _JOB_START_TIMEOUT_S,
        log_path,
    )
    synthetic = core_jobs.JobStatus(
        job_id=job_id,
        job_type="refresh",
        state=core_jobs.STATE_QUEUED,
        phase="wartet",
        pid=None,
        heartbeat_utc=None,
        started_at_utc=core_jobs.utc_now_iso(),
        finished_at_utc=None,
        message=(
            "Start dauert laenger, Status folgt: der Prozess laeuft weiter "
            "und erscheint in der Liste, sobald er seinen Status schreibt."
        ),
        cancel_requested=False,
        sources=[],
    )
    return JobResponse(data=_job_data(synthetic), meta=_response_meta(state))


@app.get(
    "/api/jobs",
    response_model=JobListResponse,
    summary="Jobs aus dem Dateisystem (Re-Discovery, neueste zuerst)",
    responses=_PROBLEM_RESPONSES,
)
def get_jobs() -> JobListResponse:
    state = snapshot.get_state()
    data_dir = _jobs_data_dir()
    config = _jobs_config()
    _reap_spawned_jobs()
    jobs: list[JobData] = []
    for job_id in core_jobs.list_job_ids(data_dir)[:_JOBS_LIST_LIMIT]:
        try:
            status = _read_job_checked(core_jobs.job_dir(data_dir, job_id), config)
        except core_jobs.JobStatusError:
            # Unlesbare Reste (halber Schreibvorgang, kaputter Lauf) machen
            # die Liste nicht kaputt; GET /api/jobs/{id} nennt den Grund.
            continue
        jobs.append(_job_data(status))
    return JobListResponse(data=JobListData(jobs=jobs), meta=_response_meta(state))


@app.get(
    "/api/jobs/{job_id}",
    response_model=JobResponse,
    summary="Job-Status (Kurz-Polling waehrend aktiver Laeufe)",
    responses=_PROBLEM_RESPONSES,
)
def get_job(job_id: str) -> JobResponse:
    state = snapshot.get_state()
    data_dir = _jobs_data_dir()
    config = _jobs_config()
    _reap_spawned_jobs()
    directory = _job_dir_or_404(data_dir, job_id)
    try:
        status = _read_job_checked(directory, config)
    except core_jobs.JobStatusError as exc:
        # Kein 500: ein Job ohne lesbaren Status ist "nicht auffindbar",
        # die deutsche Meldung nennt den Grund.
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return JobResponse(data=_job_data(status), meta=_response_meta(state))


@app.post(
    "/api/jobs/{job_id}/cancel",
    response_model=JobResponse,
    summary="Kooperativer Abbruch: Cancel-Datei setzen (Phasengrenzen-Poll)",
    responses=_PROBLEM_RESPONSES,
)
def post_job_cancel(job_id: str) -> JobResponse:
    state = snapshot.get_state()
    data_dir = _jobs_data_dir()
    config = _jobs_config()
    _reap_spawned_jobs()
    directory = _job_dir_or_404(data_dir, job_id)
    try:
        status = _read_job_checked(directory, config)
    except core_jobs.JobStatusError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if status.state in core_jobs.TERMINAL_STATES:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Job {job_id} ist bereits beendet ({status.state}): "
                "Abbruch ist nicht mehr moeglich."
            ),
        )
    # Die Cancel-Marke ist laut AD-6 der API-Schreibkanal; der Job pollt sie
    # an Phasengrenzen, nach dem DQ-Gate ist sie wirkungslos.
    try:
        (directory / core_jobs.CANCEL_FILENAME).touch()
    except OSError as exc:
        raise HTTPException(
            status_code=409, detail=f"Cancel-Datei laesst sich nicht schreiben: {exc}"
        ) from exc
    # Re-Read nach dem Setzen der Marke: ist der Job zwischen Pruefung und
    # touch terminal geworden, ist die Marke wirkungslos — sie wird
    # zurueckgenommen und der Abbruch als 409 verweigert.
    try:
        current = _read_job_checked(directory, config)
    except core_jobs.JobStatusError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if current.state in core_jobs.TERMINAL_STATES:
        try:
            (directory / core_jobs.CANCEL_FILENAME).unlink(missing_ok=True)
        except OSError:
            pass  # terminaler Job liest die Marke ohnehin nie mehr
        raise HTTPException(
            status_code=409,
            detail=(
                f"Job {job_id} ist bereits beendet ({current.state}): "
                "Abbruch ist nicht mehr moeglich."
            ),
        )
    # Lese-Ueberlagerung fuer die Antwort: der Job-Prozess spiegelt die
    # Marke beim naechsten Status-Schreiben selbst.
    return JobResponse(
        data=_job_data(replace(current, cancel_requested=True)),
        meta=_response_meta(state),
    )
