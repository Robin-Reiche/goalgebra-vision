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
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import date, datetime, time as dt_time, timedelta, timezone
from pathlib import Path
from typing import Any, AsyncIterator, Callable, Literal
from zoneinfo import ZoneInfo

import duckdb
from fastapi import (
    FastAPI,
    HTTPException,
    Path as PathParam,
    Query,
    Request,
    Response,
    UploadFile,
)
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ValidationError, model_validator
from starlette.exceptions import HTTPException as StarletteHTTPException

from squadvector_api import __version__, snapshot
from squadvector_core import PRODUCT_NAME, SNAPSHOT_SCHEMA_VERSION
from squadvector_core import jobs as core_jobs
from squadvector_core import vision as core_vision
from squadvector_core.config import get_configs_dir, get_data_dir
from squadvector_core.userstore import (
    ACTION_ABGELEHNT,
    ACTION_BESTAETIGT,
    ACTION_MANUELL,
    CV_PREFLIGHT_BESTAETIGT,
    CV_PREFLIGHT_BESTANDEN,
    CV_PREFLIGHT_FEHLGESCHLAGEN,
    CV_PREFLIGHT_LAEUFT,
    CV_PREFLIGHT_WARNUNG,
    CV_TRACKING_ABGEBROCHEN,
    CV_TRACKING_FEHLGESCHLAGEN,
    CV_TRACKING_FERTIG,
    CV_TRACKING_LAEUFT,
    CvAnalyse,
    CvKorrektur,
    UserStoreError,
    connect_for_api,
    delete_cv_analyse,
    get_cv_analyse,
    insert_cv_analyse,
    insert_decision,
    lies_cv_korrekturen,
    list_cv_analysen,
    loesche_cv_korrektur,
    read_latest_decisions,
    set_cv_analyse_zustand,
    setze_cv_korrektur,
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


class VisionUploadParameters(BaseModel):
    """Upload-Grenzen aus configs/domain.yaml (AC-1, kein Hardcoding im UI)."""

    formate: list[str]
    max_groesse_gb: float
    max_laenge_minuten: float


class VisionPreflightParameters(BaseModel):
    """Eignungs-Schwellen des Pre-Flight-Checks (AC-3)."""

    stichproben_frames: int
    min_feldlinien: int
    min_frames_mit_feldlinien: int
    homographie_min_treffer: int
    homographie_reprojektionsfehler_max_meter: float


class VisionTrackingParameters(BaseModel):
    """Justierbare Parameter des Voll-Laufs (AR-13) plus der Gate-Entscheid.

    ``kandidat`` ist der in configs/domain.yaml eingetragene gewaehlte Stack
    (vision.auswahl_gate.gewaehlt). null heisst: der Gate-Entscheid steht noch
    aus, ein Start braucht dann den Kandidaten ausdruecklich (AR-11).
    """

    seed: int
    batch_frames: int
    frame_schritt: int
    detektion_min_konfidenz: float
    # Kachel-Raster der Detektion (P-1, 2026-07-21): "3x2" plus Ueberlappung.
    kachelung_raster: str
    kachelung_ueberlappung_px: int
    kandidat: str | None
    kandidaten: list[str]


class VisionAggregationParameters(BaseModel):
    """Justierbare Schwellen der Kennzahlen-Aggregation (Story 8.3B, AR-13).

    Die Ergebnisansicht erklaert damit die Sprint-Schwelle und die Pass-/
    Schuss-Heuristik, ohne ein Zahlenliteral im Frontend zu tragen (UX-DR15).
    """

    sprint_min_geschwindigkeit_m_s: float
    pass_min_distanz_m: float
    schuss_min_geschwindigkeit_m_s: float


class VisionQualitaetParameters(BaseModel):
    """Degradations-Schwellen aus configs/domain.yaml (Story 8.5, AR-13).

    Die Ergebnisansicht erklaert damit „Eingeschränkt belastbar" (Track-
    Abdeckung und Reprojektionsfehler), ohne ein Zahlenliteral im Frontend zu
    tragen. Die fachliche Degradations-Entscheidung faellt im Backend, das
    Frontend rendert nur (die Flags kommen aus dem guete-Slot).
    """

    reprojektionsfehler_max_meter: float
    track_abdeckung_min: float
    # Erwartete Personenzahl auf dem Feld (2 mal 11). Bezugsgroesse der
    # Fragmentzahl ueber der Track-Tabelle (Story 8.7), keine Schwelle.
    erwartete_personen: int


class VisionOverlayParameters(BaseModel):
    """Fenster des Video-Overlays aus configs/domain.yaml (Story 8.12, AR-13).

    ``halte_fenster_s`` erklaert der Statusleiste, wie lange eine Box ohne neue
    Detektion gehalten wird; aus ``fenster_s`` und den fps der Quelle rechnet
    das Frontend denselben Fensteranfang wie der Server. Kein Zahlenliteral in
    der UI.
    """

    halte_fenster_s: float
    fenster_s: float


class VisionParameters(BaseModel):
    upload: VisionUploadParameters
    preflight: VisionPreflightParameters
    tracking: VisionTrackingParameters
    aggregation: VisionAggregationParameters
    qualitaet: VisionQualitaetParameters
    overlay: VisionOverlayParameters


class ResponseMeta(BaseModel):
    """Envelope-Meta jeder Response (AD-7): Snapshot-Bezug und Datenstand.

    snapshot_id null ist der definierte Zustand "Kein Snapshot aktiv" oder
    "Laden definiert verweigert" — data_status traegt die deutsche Meldung.
    cutoff_utc ist der globale Snapshot-Stichtag (UTC ISO-8601, einzige Uhr).
    parameters fuellen der Coverage-Endpoint (Stufen-Grenzen) und die
    Vision-Endpoints (Upload-Grenzen plus Preflight-Schwellen); Vision liest
    sie zur Laufzeit aus configs/domain.yaml, nicht aus dem Snapshot (E-1).
    """

    snapshot_id: str | None
    data_status: str
    cutoff_utc: str | None = None
    parameters: CoverageParameters | VisionParameters | None = None


class MetaData(BaseModel):
    """App- und Datenstand. ``bild_templates`` traegt die Foto-/Wappen-Hotlink-
    Vorlagen aus meta.parameters (Story 10.4, AR-12): das Frontend liest den
    Bild-Host nur von hier, nicht aus dem Code. Null (Alt-Snapshot ohne die
    Vorlagen oder kein aktiver Snapshot): das UI zeigt Initialen-Avatar bzw.
    leeres Wappen, kein Bruch."""

    app_version: str
    schema_version: int
    bild_templates: dict[str, Any] | None = None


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


# --- Tagesliste (Story 2.1): Absence-Vertrag, Spielzeilen, Gruppen ----------

# Tages-Bucketing genau einmal in der API auf Europe/Berlin-Basis (AD-7):
# Snapshot-Zeiten sind UTC, das Frontend rechnet nichts um.
BERLIN_TZ = ZoneInfo("Europe/Berlin")

NO_PREDICTION_TEXT = (
    "Für dieses Spiel liegt noch keine Vorhersage vor: das Vorhersage-Modell "
    "folgt in einer späteren Ausbaustufe."
)

_GAMES_MISSING_STATUS = (
    "Der aktive Snapshot trägt keine Spieldaten. "
    "Ein neuer Build (squadvector-pipeline build) schreibt sie."
)


class Absence(BaseModel):
    """Typisiertes Absence-Objekt (AD-7), wiederverwendbar fuer Folge-Stories:
    ein Feld traegt entweder ``data`` oder dieses Objekt. Die deutsche
    Erklaerung kommt immer aus dem Backend, das Frontend rendert sie
    unveraendert. ``verfuegbar`` ist die optionale Zeile "Verfügbar: …"
    (UX-DR3): wo der Datenbestand das Panel tatsaechlich fuellen kann,
    wiederverwendbar fuer alle Panels."""

    code: Literal["not_covered", "below_threshold", "source_failed", "no_prediction"]
    erklaerung: str
    verfuegbar: str | None = None


class VorhersageSlot(BaseModel):
    """Vorhersage-Slot je Spielzeile (Absence-Vertrag): genau eines von
    data/absence. ``data`` bleibt bis Epic 5 null — der Slot existiert,
    damit das UI spaeter ein Badge ergaenzt, ohne umzubauen."""

    data: None = None
    absence: Absence | None = None


class GameMinute(BaseModel):
    """Spielminute als Tupel (Periode, Minute, Zusatzminute), z. B. (1, 45, 2)
    aus ESPN displayClock "45'+2'". Nur bei Status live gesetzt; null heisst
    unbekannt, nie 0."""

    period: int | None
    minute: int | None
    added: int | None


class GameRow(BaseModel):
    """Eine Zeile der Tagesliste: Status und Minute kommen ausschliesslich
    aus dem Snapshot (datenstand-first, AR-8), nie aus der Systemuhr."""

    game_id: int
    kickoff_utc: str | None
    status: Literal["anstehend", "live", "beendet"]
    minute: GameMinute | None
    home_club_id: int | None
    home_name: str | None
    away_club_id: int | None
    away_name: str | None
    home_goals: int | None
    away_goals: int | None
    vorhersage: VorhersageSlot | None


class GamesGroup(BaseModel):
    """Spiele eines Wettbewerbs (Liga-Header); die Gruppen-Reihenfolge folgt
    der kuratierten Sortierung aus meta.parameters, Unkonfiguriertes
    alphabetisch dahinter."""

    code: str
    name: str
    country: str | None
    spiele: list[GameRow]


class GamesData(BaseModel):
    """Tagesliste eines Berlin-Tages; ``juengster_spieltag`` ist das juengste
    Datum mit Spielen im Snapshot (Leerzustands-Aktion)."""

    datum: str
    gruppen: list[GamesGroup]
    juengster_spieltag: str | None


class GamesResponse(BaseModel):
    data: GamesData | None
    meta: ResponseMeta


# --- Spieldetail (Story 2.2): Spielkopf, Wetter, H2H, Form, Panel-Slots -----

STATS_NOT_COVERED_TEXT = (
    "Für dieses Spiel sind noch keine Match-Statistiken im Datenbestand: "
    "der Statistik-Backfill läuft schrittweise, spätere Datenstände können "
    "sie ergänzen."
)
STATS_NOT_COVERED_TEXT_ANSTEHEND = (
    "Match-Statistiken entstehen erst nach Anpfiff: für dieses Spiel liegen "
    "noch keine vor."
)
STATS_NOT_COVERED_TEXT_LIVE = (
    "Das Spiel läuft noch: Match-Statistiken sind noch nicht im "
    "Datenbestand."
)
# Kaputter Bestand ist kein fehlender Bestand: ehrlicher source_failed-Text
# statt "noch keine Match-Statistiken".
STATS_SOURCE_FAILED_TEXT = (
    "Für dieses Spiel liegen Match-Statistiken im Datenbestand, sie lassen "
    "sich aber nicht lesen. Ein neuer Build (squadvector-pipeline build) "
    "schreibt den Bestand neu."
)
LINEUPS_NOT_COVERED_TEXT = (
    "Für dieses Spiel sind noch keine Aufstellungen im Datenbestand: "
    "der Aufstellungs-Backfill läuft schrittweise, spätere Datenstände "
    "können sie ergänzen."
)
# Anstehende Spiele (Story 2.5): kein leeres Spielfeld, sondern die
# typisierte no_prediction-Absence — die Aufstellungs-Prognose folgt in
# Epic 7 und füllt den Slot ohne UI-Umbau.
LINEUPS_NO_PREDICTION_TEXT = (
    "Die Aufstellungen werden erst kurz vor Anpfiff bekannt: eine "
    "Aufstellungs-Prognose folgt in einer späteren Ausbaustufe."
)
LINEUPS_SOURCE_FAILED_TEXT = (
    "Für dieses Spiel liegen Aufstellungen im Datenbestand, sie lassen "
    "sich aber nicht lesen. Ein neuer Build (squadvector-pipeline build) "
    "schreibt den Bestand neu."
)
# Rating je Aufstellungs-Spieler (AR-11): typisiertes Absence-Objekt, bis
# Epic 4 das SV-Rating liefert — der Chip-Slot am Marker bleibt vorgesehen.
RATING_ABSENCE_TEXT = (
    "SV-Rating folgt: die Spieler-Bewertung entsteht in einer späteren "
    "Ausbaustufe."
)
# Timeline-Absence-Texte (Story 2.4): statusabhängig wie die Statistiken.
# Anstehende Spiele bekommen laut UI gar keine Timeline-Sektion — die API
# liefert die Absence trotzdem typisiert, das Web blendet die Sektion aus.
TIMELINE_NOT_COVERED_TEXT = (
    "Für dieses Spiel sind noch keine Spielereignisse im Datenbestand: "
    "der Event-Backfill läuft schrittweise, spätere Datenstände können "
    "sie ergänzen."
)
TIMELINE_NOT_COVERED_TEXT_ANSTEHEND = (
    "Die Event-Timeline entsteht erst nach Anpfiff: für dieses Spiel "
    "liegen noch keine Ereignisse vor."
)
TIMELINE_NOT_COVERED_TEXT_LIVE = (
    "Das Spiel läuft noch: Spielereignisse sind noch nicht im Datenbestand."
)
TIMELINE_SOURCE_FAILED_TEXT = (
    "Für dieses Spiel liegen Spielereignisse im Datenbestand, sie lassen "
    "sich aber nicht lesen. Ein neuer Build (squadvector-pipeline build) "
    "schreibt den Bestand neu."
)


class GameWeather(BaseModel):
    """Wetter zur Kickoff-Stunde (Open-Meteo, im Build vorberechnet).

    NULL-Felder bleiben null (unbekannt, nie 0); das UI zeigt die Zeile nur,
    wenn mindestens ein Wert vorliegt, fehlende Einzelwerte entfallen
    kommentarlos. ``quelle`` weist die Herkunft aus (archive vs forecast).
    """

    temperatur_c: float | None
    niederschlag_mm: float | None
    wind_kmh: float | None
    quelle: str | None


# --- Aufstellungen (Story 2.5): Pitch-Slots, Bank, Wechselminuten -----------


class AufstellungSpieler(BaseModel):
    """Ein Startelf-Spieler auf der Spielfeld-Grafik.

    x/y sind kanonische Pitch-Koordinaten aus dem Build (105 x 68 Meter,
    Ursprung unten links, match-absolut, AR-14) — die API rechnet nichts
    um. x/y null heisst keine ableitbare Position: das UI rendert den
    Spieler in einer Restreihe, nie an erfundener Stelle.
    ``angriffsrichtung`` weist die Konvention der Grafik je Zeile aus
    (Heim greift nach rechts an). ``rating`` ist ein typisiertes
    Absence-Objekt (AR-11): Epic 4 fuellt den vorgesehenen Chip-Slot am
    Marker ohne UI-Umbau. ``foto_id`` ist die Sofascore-Spieler-ID aus
    core.source_map_player (Story 10.4), NIE eine Bild-URL und nie ein Blob:
    das Frontend setzt sie in das Foto-URL-Template aus meta.parameters ein
    und hotlinkt das Bild direkt. Fehlt die Bruecke, steht sie auf NULL
    (unbekannt, nie 0), das UI zeigt den Initialen-Avatar (AR-17)."""

    player_id: int | None
    name: str | None
    nummer: int | None
    kapitaen: bool
    position_label: str | None
    x: float | None
    y: float | None
    angriffsrichtung: Literal["rechts", "links"] | None
    rating: Absence
    foto_id: int | None


class BankSpieler(BaseModel):
    """Ein Bank-Spieler unter der Grafik; ``einwechsel_minute`` kommt aus
    stats.game_event (Wechsel-Zeilen via player_in_id), null heisst nicht
    eingewechselt oder unbekannt, nie 0 (AR-17)."""

    player_id: int | None
    name: str | None
    nummer: int | None
    kapitaen: bool
    position_label: str | None
    einwechsel_minute: int | None
    rating: Absence


class AufstellungenData(BaseModel):
    """Aufstellungen beider Teams: Formation (TM-Freitext wie "4-2-3-1"),
    Startelf mit Pitch-Koordinaten, Bank mit Einwechselminuten, Herkunft."""

    formation_heim: str | None
    formation_auswaerts: str | None
    startelf_heim: list[AufstellungSpieler]
    startelf_auswaerts: list[AufstellungSpieler]
    bank_heim: list[BankSpieler]
    bank_auswaerts: list[BankSpieler]
    quelle: str


class AufstellungenSlot(BaseModel):
    """Aufstellungen-Slot (Absence-Vertrag): genau eines von data/absence."""

    data: AufstellungenData | None = None
    absence: Absence | None = None

    @model_validator(mode="after")
    def _genau_eines(self) -> "AufstellungenSlot":
        # Absence-Vertrag (AD-7) erzwungen im Schema: nie beides, nie keines.
        if (self.data is None) == (self.absence is None):
            raise ValueError(
                "AufstellungenSlot braucht genau eines von data/absence."
            )
        return self


# --- Match-Statistiken (Story 2.3/10.4): Perioden mit Kategorien-Reihen ------

# Fallback-Katalog der schmalen stats.match_stats (sechs Kern-Kategorien je
# feste Spalte): Key, Label, Anzeige-Gruppe, Einheit und Nachkommastellen. Er
# greift nur fuer Alt-Snapshots OHNE die Lang-Tabelle stats.match_stats_kategorie
# (Story 10.4); neue Snapshots liefern den vollen Katalog aus der Lang-Tabelle
# (Auswahl und Gruppen stehen in configs/domain.yaml, nicht hier). Kategorien
# ohne Wert fehlen in der Response, nie 0 (AR-17).
#
# Bewusste Duplikation (M1): Label und Anzeige-Gruppe der sechs Kern-Kategorien
# stehen hier UND in configs/domain.yaml (statistik_kategorien), damit dieser
# API-Fallback Alt-Snapshots ohne Config-Zugriff bedienen kann. Die sechs sind
# eine Teilmenge des Config-Katalogs — Label und Gruppe MUESSEN deckungsgleich
# bleiben, sonst gruppieren Alt- und Neu-Snapshots dieselbe Kennzahl anders.
# test_fallback_katalog_deckt_sich_mit_config bindet beide Stellen gegen die
# Config (bricht bei einer Gruppen- oder Label-Umbenennung).
_STATS_KATEGORIEN: tuple[tuple[str, str, str, str | None, int], ...] = (
    ("ballbesitz_pct", "Ballbesitz", "Spielübersicht", "%", 0),
    ("schuesse", "Torschüsse", "Schüsse", None, 0),
    ("schuesse_aufs_tor", "Schüsse aufs Tor", "Schüsse", None, 0),
    ("ecken", "Ecken", "Spielübersicht", None, 0),
    ("fouls", "Fouls", "Spielübersicht", None, 0),
    ("xg", "Expected Goals (xG)", "Spielübersicht", None, 2),
)
_STATS_PERIODEN = ("gesamt", "1hz", "2hz")


class StatsKategorie(BaseModel):
    """Eine Kategorien-Reihe der Gegenueberstellung: heim/auswaerts plus
    Anzeige-Gruppe (Story 10.4) und Herkunft. Die xG-Reihe traegt ihre eigene
    Quelle (``xg_quelle`` der Tabelle, AR-15) — Quellen werden nie innerhalb
    einer Kennzahl gemischt. ``einheit`` und ``nachkommastellen`` steuern die
    Anzeige (z. B. "%" bzw. 2 fuer xG), null heisst Standard (ganze Zahl ohne
    Einheit)."""

    kategorie: str
    label: str
    gruppe: str
    heim: float | None
    auswaerts: float | None
    einheit: str | None = None
    nachkommastellen: int | None = None
    quelle: str


class StatsPeriode(BaseModel):
    """Kategorien-Reihen einer Periode in Anzeige-Reihenfolge (nach Gruppe
    gebuendelt); Perioden ohne Daten fehlen in der Response (keine toten
    Filter-Optionen). Eine nur als Gesamtwert vorliegende Kategorie erscheint
    allein unter "gesamt" und nie im Halbzeit-Filter."""

    periode: Literal["gesamt", "1hz", "2hz"]
    kategorien: list[StatsKategorie]


class StatistikenData(BaseModel):
    perioden: list[StatsPeriode]


class StatistikenSlot(BaseModel):
    """Statistiken-Slot (Absence-Vertrag): genau eines von data/absence."""

    data: StatistikenData | None = None
    absence: Absence | None = None

    @model_validator(mode="after")
    def _genau_eines(self) -> "StatistikenSlot":
        # Absence-Vertrag (AD-7) erzwungen im Schema: nie beides, nie keines.
        if (self.data is None) == (self.absence is None):
            raise ValueError(
                "StatistikenSlot braucht genau eines von data/absence."
            )
        return self


# --- Event-Timeline und Momentum (Story 2.4) --------------------------------


class SpielerRef(BaseModel):
    """Spieler-Referenz eines Events: kanonische player_id plus Name aus dem
    core.player-Join. Ohne player_id rendert das UI keinen Link (AR-5);
    None heisst unbekannt, nie ein geratener Spieler."""

    player_id: int | None
    name: str | None


class TimelineEvent(BaseModel):
    """Ein Spielereignis in Minutenreihenfolge (Tupel Periode/Minute/Zusatz,
    AR-17: null heisst unbekannt). ``quelle`` weist die Herkunft je Zeile
    aus (AR-15); ``spieler`` ist der Torschuetze/Verwarnte/Ausgewechselte,
    ``spieler_ein`` der Eingewechselte, ``assist`` der Vorlagengeber."""

    event_id: str
    typ: Literal["tor", "karte", "wechsel"]
    periode: int | None
    minute: int | None
    minute_added: int | None
    karten_typ: Literal["gelb", "rot", "gelbrot"] | None
    # tor_art (Story 10.3): nur bei typ=tor gesetzt. Fehlend heisst regular
    # (Alt-Snapshot, AR-11); Eigentor zaehlt fuers Team in ``heim``, der
    # Schuetze bleibt ``spieler``.
    tor_art: Literal["regular", "elfmeter", "eigentor"] | None = None
    heim: bool | None
    spieler: SpielerRef | None
    assist: SpielerRef | None
    spieler_ein: SpielerRef | None
    quelle: str


class TimelineData(BaseModel):
    events: list[TimelineEvent]


class TimelineSlot(BaseModel):
    """Timeline-Slot (Absence-Vertrag): genau eines von data/absence."""

    data: TimelineData | None = None
    absence: Absence | None = None

    @model_validator(mode="after")
    def _genau_eines(self) -> "TimelineSlot":
        # Absence-Vertrag (AD-7) erzwungen im Schema: nie beides, nie keines.
        if (self.data is None) == (self.absence is None):
            raise ValueError("TimelineSlot braucht genau eines von data/absence.")
        return self


class MomentumPunkt(BaseModel):
    """Ein Punkt der Momentum-Reihe: minute (Nachspielzeit der Quell-Reihe
    als Dezimalschritt moeglich), wert -100..100 (positiv = Heim)."""

    minute: float
    wert: float


class MomentumTor(BaseModel):
    """Tor-Marker auf der Momentum-Achse: flache Minute inklusive Zusatz.
    ``tor_art`` unterscheidet regular/elfmeter/eigentor (Story 10.3)."""

    minute: float
    heim: bool | None
    spieler_name: str | None
    tor_art: Literal["regular", "elfmeter", "eigentor"] | None = None


class MomentumKarte(BaseModel):
    """Karten-Marker auf der Momentum-Achse (Story 10.3): flache Minute inklusive
    Zusatz, Kartenfarbe als eigener Kanal."""

    minute: float
    heim: bool | None
    karten_typ: Literal["gelb", "rot", "gelbrot"] | None
    spieler_name: str | None


class MomentumData(BaseModel):
    """Momentum-Reihe mit Tor- und Karten-Markern (Story 10.3). ``datenbasis``
    weist die tatsaechliche Quellwahl je Spiel aus (sofascore_graph, schuss_xg,
    schuss_zahl), ``quelle`` die Herkunft (AR-15). Kein Slot: momentum null
    heisst laut FR-8 Sektion ausblenden, keine Absence."""

    punkte: list[MomentumPunkt]
    tore: list[MomentumTor]
    karten: list[MomentumKarte]
    datenbasis: str
    quelle: str


class H2hEntry(BaseModel):
    """Ein frueheres Duell beider Vereine (nur beendete Spiele)."""

    game_id: int
    datum: str | None
    home_club_id: int | None
    home_name: str | None
    away_club_id: int | None
    away_name: str | None
    home_goals: int | None
    away_goals: int | None


class FormEntry(BaseModel):
    """Ausgang eines beendeten Spiels aus Team-Perspektive (S/U/N)."""

    game_id: int
    datum: str | None
    ausgang: Literal["S", "U", "N"]


class TeamForm(BaseModel):
    """Form eines Teams: die letzten 5 beendeten Spiele vor diesem Spiel,
    chronologisch (aeltestes zuerst, juengstes rechts am Chip-Band)."""

    club_id: int | None
    name: str | None
    spiele: list[FormEntry]


class GameDetailData(BaseModel):
    """Spieldetail: ``spiel`` traegt den Spielkopf-Kern (Story-2.1-Zeile),
    daneben Wettbewerbs-Kontext, Stadion, Wetter, H2H, Form und die
    typisierten Panel-Slots der Tabs (Absence-Vertrag)."""

    spiel: GameRow
    wettbewerb_code: str | None
    wettbewerb_name: str | None
    wettbewerb_country: str | None
    saison: int | None
    spieltag: str | None
    datum: str | None
    stadion: str | None
    wetter: GameWeather | None
    h2h: list[H2hEntry]
    # Immer gesetzt (nie null): _team_form liefert auch ohne club_id ein
    # TeamForm mit leerer Spieleliste — das UI braucht keine Null-Zweige.
    form_heim: TeamForm
    form_auswaerts: TeamForm
    statistiken: StatistikenSlot
    timeline: TimelineSlot
    # null heisst: Sektion ausblenden (FR-8), bewusst keine Absence.
    momentum: MomentumData | None
    aufstellungen: AufstellungenSlot
    vorhersage: VorhersageSlot


class GameDetailResponse(BaseModel):
    data: GameDetailData | None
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
    # null heisst unbekannt, nie 0 (AR-11): Jobs ohne messbaren Fortschritt
    # liefern das Feld leer, die Anzeige zeigt dann nur die Phase.
    fortschritt: float | None = None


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


app = FastAPI(title=f"{PRODUCT_NAME} API", version=__version__, lifespan=_lifespan)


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
    state: snapshot.SnapshotState,
    parameters: CoverageParameters | VisionParameters | None = None,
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
    # schema_version ist die Version des AKTIVEN Snapshots, nicht die von der App
    # unterstuetzte Konstante (M3): ein v1-Seed meldet 1, nicht 2 — sonst leitet
    # ein Konsument aus der 2 faelschlich ab, die neuen Tabellen existierten.
    # Ohne aktiven Snapshot faellt sie auf die App-Version zurueck (es gibt dann
    # keine Snapshot-Version zu melden).
    schema_version = (
        state.manifest.schema_version if state.manifest else SNAPSHOT_SCHEMA_VERSION
    )
    # Bild-Hotlink-Vorlagen (Story 10.4) aus meta.parameters des aktiven
    # Snapshots. Ein Alt-Snapshot ohne den Parameter oder ein Lesefehler
    # degradiert nur die Vorlagen zu null (Initialen-Avatar/leeres Wappen), nie
    # die meta-Response.
    # Bewusst einfach (N1): je meta-Aufruf eine frische Verbindung fuer diesen
    # statischen Parameter. /api/meta ist kein Hot-Path (der Datenstand-Chip
    # fragt es einmal je Seitenaufruf) und die Query ist ein Einzelzeilen-Lookup
    # — ein Cache in SnapshotState waere Kopplung ohne messbaren Gewinn.
    bild_templates: dict[str, Any] | None = None
    if state.is_active:
        try:
            con = snapshot.open_connection(state)
            try:
                raw = con.execute(
                    "SELECT value_json FROM meta.parameters WHERE key = 'bild_templates'"
                ).fetchone()
            finally:
                con.close()
            if raw:
                parsed = json.loads(raw[0])
                if isinstance(parsed, dict):
                    bild_templates = parsed
        except (duckdb.Error, ValueError, TypeError):
            bild_templates = None
    return MetaResponse(
        data=MetaData(
            app_version=__version__,
            schema_version=schema_version,
            bild_templates=bild_templates,
        ),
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


def _berlin_day_bounds_utc(day: date) -> tuple[datetime, datetime]:
    """UTC-Fenster [Start, Ende) eines Europe/Berlin-Kalendertages, naiv
    (Snapshot-TIMESTAMPs sind naive UTC-Zeiten). stdlib zoneinfo, DST-fest."""
    start = datetime.combine(day, dt_time.min, tzinfo=BERLIN_TZ)
    end = datetime.combine(day + timedelta(days=1), dt_time.min, tzinfo=BERLIN_TZ)
    return (
        start.astimezone(timezone.utc).replace(tzinfo=None),
        end.astimezone(timezone.utc).replace(tzinfo=None),
    )


def _games_missing_meta() -> ResponseMeta:
    return _response_meta(
        snapshot.SnapshotState(
            snapshot_id=None,
            manifest=None,
            db_path=None,
            status=_GAMES_MISSING_STATUS,
        )
    )


def _game_row(row: tuple) -> GameRow:
    (
        game_id,
        kickoff_utc,
        status,
        minute_period,
        minute,
        minute_added,
        home_club_id,
        home_name,
        away_club_id,
        away_name,
        home_goals,
        away_goals,
    ) = row
    minute_tuple = None
    if minute_period is not None or minute is not None or minute_added is not None:
        minute_tuple = GameMinute(
            period=None if minute_period is None else int(minute_period),
            minute=None if minute is None else int(minute),
            added=None if minute_added is None else int(minute_added),
        )
    # Vorhersage-Absence je anstehendem Spiel (Absence-Vertrag): kein Badge,
    # nur der typisierte Slot — Epic 5 fuellt data.
    vorhersage = (
        VorhersageSlot(absence=Absence(code="no_prediction", erklaerung=NO_PREDICTION_TEXT))
        if status == "anstehend"
        else None
    )
    return GameRow(
        game_id=int(game_id),
        kickoff_utc=_as_utc_iso(kickoff_utc),
        status=status,
        minute=minute_tuple,
        home_club_id=None if home_club_id is None else int(home_club_id),
        home_name=home_name,
        away_club_id=None if away_club_id is None else int(away_club_id),
        away_name=away_name,
        home_goals=None if home_goals is None else int(home_goals),
        away_goals=None if away_goals is None else int(away_goals),
        vorhersage=vorhersage,
    )


@app.get(
    "/api/games",
    response_model=GamesResponse,
    summary="Tagesliste: Spiele eines Tages (Europe/Berlin), gruppiert je Wettbewerb",
    responses=_PROBLEM_RESPONSES,
)
def get_games(
    day: date = Query(
        alias="date",
        description="Kalendertag (Europe/Berlin) im Format YYYY-MM-DD",
    ),
) -> GamesResponse:
    # Pydantic akzeptiert jedes gueltige ISO-Datum, aber Extremwerte wie
    # 0001-01-01 wuerden im Zeitzonen-Umgang zu OverflowError und damit zu
    # einem 500 fuehren — Verweigerung als 422 statt Absturz.
    if not 1900 <= day.year <= 2100:
        raise HTTPException(
            status_code=422,
            detail="Datum ausserhalb des unterstuetzten Bereichs (1900 bis 2100).",
        )
    state = snapshot.get_state()
    if not state.is_active:
        return GamesResponse(data=None, meta=_response_meta(state))
    day_start, day_end = _berlin_day_bounds_utc(day)
    try:
        con = snapshot.open_connection(state)
        try:
            # Bucketing: Spiele mit Anstosszeit ueber das UTC-Fenster des
            # Berlin-Tages, TM-historische Spiele (kickoff NULL) ueber ihr
            # Quell-Kalenderdatum — eine bewusste Naeherung: das Register
            # traegt das lokale Kalenderdatum des Spielorts, fuer spaete
            # Anstoesse auslaendischer Ligen kann das vom Berlin-Tag abweichen.
            # Zeilen-Reihenfolge: Anstosszeit, dann game_id.
            rows = con.execute(
                """
                SELECT g.game_id, g.kickoff_utc, g.status,
                       g.minute_period, g.minute, g.minute_added,
                       g.home_club_id, g.home_club_name,
                       g.away_club_id, g.away_club_name,
                       g.home_goals, g.away_goals,
                       g.competition_id, c.name, c.country
                FROM core.game g
                LEFT JOIN core.competition c ON c.code = g.competition_id
                WHERE (g.kickoff_utc IS NOT NULL
                       AND g.kickoff_utc >= ? AND g.kickoff_utc < ?)
                   OR (g.kickoff_utc IS NULL AND g.date = ?)
                ORDER BY g.kickoff_utc NULLS LAST, g.game_id
                """,
                [day_start, day_end, day],
            ).fetchall()
            # Begrenzt auf den Datenstand (Stichtag): zukuenftige Fixtures im
            # Snapshot sind nie der "juengste" Spieltag, sonst spraenge der
            # Leerzustands-Button ans Saisonende.
            cutoff_dt = datetime.fromisoformat(state.cutoff_utc)
            if cutoff_dt.tzinfo is None:
                cutoff_dt = cutoff_dt.replace(tzinfo=timezone.utc)
            cutoff_berlin_day = cutoff_dt.astimezone(BERLIN_TZ).date()
            cutoff_naive_utc = cutoff_dt.astimezone(timezone.utc).replace(tzinfo=None)
            latest_plain, latest_kickoff = con.execute(
                "SELECT max(date) FILTER (WHERE kickoff_utc IS NULL AND date <= ?), "
                "max(kickoff_utc) FILTER (WHERE kickoff_utc <= ?) FROM core.game",
                [cutoff_berlin_day, cutoff_naive_utc],
            ).fetchone()
            raw_order = con.execute(
                "SELECT value_json FROM meta.parameters WHERE key = 'competitions'"
            ).fetchone()
        finally:
            con.close()
    except (duckdb.CatalogException, duckdb.BinderException):
        # Alt-Snapshot von vor Story 2.1 ohne core.competition bzw. ohne die
        # neuen core.game-Spalten: definierte Verweigerung mit
        # Handlungsanleitung statt englischem Catalog-Fehler.
        return GamesResponse(data=None, meta=_games_missing_meta())
    except duckdb.Error as exc:
        return GamesResponse(data=None, meta=_response_meta(_refused_state(state, exc)))

    # Kaputte Parameter oder unerwartete Zellwerte (Status ausserhalb des
    # Enums, falsche Typen) sind definierte Verweigerungszustaende, nie 500.
    try:
        display_order: list[str] = []
        if raw_order:
            parsed = json.loads(raw_order[0])
            if not isinstance(parsed, dict) or not isinstance(
                parsed.get("display_order"), list
            ):
                raise TypeError("meta.parameters['competitions'] ist kein Objekt")
            display_order = [str(code) for code in parsed["display_order"]]
        order_index = {code: index for index, code in enumerate(display_order)}

        # juengster_spieltag = MAX(Berlin-Datum) ueber alle Spiele im
        # Datenstand (<= Stichtag, siehe Filter oben).
        latest_day: date | None = latest_plain
        if latest_kickoff is not None:
            kickoff_day = (
                latest_kickoff.replace(tzinfo=timezone.utc)
                .astimezone(BERLIN_TZ)
                .date()
            )
            if latest_day is None or kickoff_day > latest_day:
                latest_day = kickoff_day

        groups: dict[str, GamesGroup] = {}
        for row in rows:
            # NULL-competition_id wird eine definierte Gruppe statt einer
            # Kopfzeile "None"; landet ohne sort_order alphabetisch hinten.
            code = str(row[12]) if row[12] is not None else "unbekannt"
            group = groups.get(code)
            if group is None:
                group = GamesGroup(
                    code=code,
                    # Wettbewerb ohne Register-Zeile: der Code bleibt lesbares
                    # Fallback-Label, nie eine leere Kopfzeile.
                    name=(
                        "Unbekannter Wettbewerb"
                        if row[12] is None
                        else row[13] or code
                    ),
                    country=row[14],
                    spiele=[],
                )
                groups[code] = group
            group.spiele.append(_game_row(row[:12]))
        # Kuratierte Reihenfolge aus meta.parameters (Laufzeit liest nur den
        # Snapshot), Unkonfiguriertes alphabetisch dahinter.
        ordered = sorted(
            groups.values(),
            key=lambda g: (
                (0, order_index[g.code], "")
                if g.code in order_index
                else (1, 0, g.name.lower())
            ),
        )
        data = GamesData(
            datum=day.isoformat(),
            gruppen=ordered,
            juengster_spieltag=latest_day.isoformat() if latest_day else None,
        )
    except (ValueError, TypeError) as exc:
        return GamesResponse(data=None, meta=_response_meta(_refused_state(state, exc)))
    return GamesResponse(data=data, meta=_response_meta(state))


def _as_iso_date(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, (date, datetime)):
        return value.strftime("%Y-%m-%d")
    return str(value)


def _team_form(
    con: duckdb.DuckDBPyConnection,
    club_id: Any,
    name: str | None,
    *,
    game_id: int,
    game_date: Any,
) -> TeamForm:
    """Die letzten 5 beendeten Spiele des Teams VOR diesem Spiel als S/U/N.

    "Vor" heisst: aelteres Quell-Kalenderdatum (date <= Quell-Kalenderdatum),
    das Spiel selbst zaehlt nie mit — die Form beschreibt den Stand zum
    Spielzeitpunkt, fuer anstehende Spiele ist das automatisch der juengste
    Stand. Ein anderes Spiel am selben Kalendertag kann dabei mitzaehlen,
    auch wenn es spaeter angepfiffen wurde — eine bewusste Naeherung,
    Doppeltermine sind im Fussball praktisch inexistent. Nur Spiele mit
    beiden Endstaenden zaehlen (NULL heisst unbekannt, nie 0:0). Liefert
    immer ein TeamForm, nie None (ohne club_id mit leerer Spieleliste).
    """
    if club_id is None:
        return TeamForm(club_id=None, name=name, spiele=[])
    rows = con.execute(
        """
        SELECT game_id, date, home_club_id, home_goals, away_goals
        FROM core.game
        WHERE status = 'beendet' AND game_id != ?
          AND (home_club_id = ? OR away_club_id = ?)
          AND (? IS NULL OR date <= ?)
          AND home_goals IS NOT NULL AND away_goals IS NOT NULL
        ORDER BY date DESC, game_id DESC
        LIMIT 5
        """,
        [game_id, club_id, club_id, game_date, game_date],
    ).fetchall()
    entries = []
    for row_id, row_date, home_id, home_goals, away_goals in rows:
        eigene, gegner = (
            (home_goals, away_goals) if home_id == club_id else (away_goals, home_goals)
        )
        ausgang = "S" if eigene > gegner else "N" if eigene < gegner else "U"
        entries.append(
            FormEntry(game_id=int(row_id), datum=_as_iso_date(row_date), ausgang=ausgang)
        )
    # Chronologisch (aeltestes zuerst): das Chip-Band liest links -> rechts.
    entries.reverse()
    return TeamForm(
        club_id=int(club_id),
        name=name,
        spiele=entries,
    )


def _verfuegbar_zeile(rows: list[tuple]) -> str | None:
    """Deutsche Zeile "Verfügbar: …" aus (Liga, Saison)-Paaren mit
    Statistik-Zeilen im Snapshot; None ohne jede Abdeckung.

    Kaputte Einzelwerte werden uebersprungen: die Zeile ist Beiwerk der
    Absence und darf den Slot nie zusaetzlich degradieren.
    """
    eintraege: list[str] = []
    for liga, season in rows:
        if liga is None:
            continue
        try:
            jahr = None if season is None else int(season)
        except (TypeError, ValueError):
            continue
        text = str(liga) if jahr is None else f"{liga} {jahr}/{(jahr + 1) % 100:02d}"
        if text not in eintraege:
            eintraege.append(text)
    if not eintraege:
        return None
    return "Verfügbar: " + ", ".join(eintraege)


def _stats_perioden(rows: list[tuple]) -> list[StatsPeriode]:
    """StatsPeriode-Liste aus stats.match_stats-Zeilen eines Spiels.

    Feste Reihenfolge gesamt/1hz/2hz; Perioden und Kategorien ohne Werte
    fehlen (nie 0). Unfug (unbekannte Periode, kaputte Zellen, fehlende
    Herkunft trotz Wert) wirft ValueError/TypeError — der Aufrufer
    degradiert dann nur den Slot.
    """
    je_periode: dict[str, list[StatsKategorie]] = {}
    for row in rows:
        periode = row[0]
        if periode not in _STATS_PERIODEN:
            raise ValueError(f"unbekannte periode {periode!r}")
        if periode in je_periode:
            # Das DQ-Gate garantiert genau eine Zeile je (game_id, periode);
            # ein Duplikat waere kaputter Bestand.
            raise ValueError(f"doppelte periode {periode!r}")
        xg_quelle, quelle = row[13], row[14]
        kategorien: list[StatsKategorie] = []
        for index, (key, label, gruppe, einheit, nachkomma) in enumerate(
            _STATS_KATEGORIEN
        ):
            heim = _finite_or_none(row[1 + index * 2])
            auswaerts = _finite_or_none(row[2 + index * 2])
            if heim is None and auswaerts is None:
                continue  # Kategorie ohne Wert fehlt in der Response
            herkunft = xg_quelle if key == "xg" else quelle
            if herkunft is None:
                raise ValueError(f"Kategorie {key} ohne Herkunfts-Angabe")
            kategorien.append(
                StatsKategorie(
                    kategorie=key,
                    label=label,
                    gruppe=gruppe,
                    heim=heim,
                    auswaerts=auswaerts,
                    einheit=einheit,
                    nachkommastellen=nachkomma,
                    quelle=str(herkunft),
                )
            )
        if kategorien:
            je_periode[periode] = kategorien
    return [
        StatsPeriode(periode=periode, kategorien=je_periode[periode])
        for periode in _STATS_PERIODEN
        if periode in je_periode
    ]


def _stats_perioden_kategorie(rows: list[tuple]) -> list[StatsPeriode]:
    """StatsPeriode-Liste aus der Lang-Tabelle stats.match_stats_kategorie (Story 10.4).

    Volle Team-Kategorien in Anzeige-Reihenfolge (nach Gruppe gebuendelt); die
    SQL liefert bereits nach (gruppe_reihenfolge, reihenfolge) sortiert. Feste
    Perioden-Reihenfolge gesamt/1hz/2hz; Perioden und Kategorien ohne Wert
    fehlen (nie 0). Unfug (unbekannte Periode, kaputte Zellen, fehlende
    Herkunft) wirft ValueError/TypeError — der Aufrufer degradiert dann nur den
    Slot. Zeilenlayout: periode, gruppe, kategorie, label, einheit, ganzzahl,
    heim, auswaerts, quelle.
    """
    je_periode: dict[str, list[StatsKategorie]] = {}
    gesehen: set[tuple[str, str]] = set()
    for row in rows:
        periode, gruppe, kategorie, label, einheit, ganzzahl, heim, auswaerts, quelle = row
        if periode not in _STATS_PERIODEN:
            raise ValueError(f"unbekannte periode {periode!r}")
        # Das DQ-Gate garantiert genau eine Zeile je (game_id, periode,
        # kategorie); ein Duplikat waere kaputter Bestand und wuerde sonst als
        # doppelter Balken rendern — wie im schmalen Pfad degradiert der
        # Aufrufer dann nur den Slot (source_failed).
        schluessel = (periode, str(kategorie))
        if schluessel in gesehen:
            raise ValueError(
                f"doppelte Kategorie {kategorie!r} in Periode {periode!r}"
            )
        gesehen.add(schluessel)
        heim_f = _finite_or_none(heim)
        auswaerts_f = _finite_or_none(auswaerts)
        if heim_f is None and auswaerts_f is None:
            continue  # Kategorie ohne Wert fehlt in der Response (nie 0)
        if quelle is None:
            raise ValueError(f"Kategorie {kategorie} ohne Herkunfts-Angabe")
        # ganzzahl steuert nur die Anzeige-Nachkommastellen (0 vs 2); die
        # Werte selbst bleiben unveraendert.
        nachkomma = 0 if bool(ganzzahl) else 2
        je_periode.setdefault(periode, []).append(
            StatsKategorie(
                kategorie=str(kategorie),
                label=str(label),
                gruppe=str(gruppe),
                heim=heim_f,
                auswaerts=auswaerts_f,
                einheit=None if einheit is None else str(einheit),
                nachkommastellen=nachkomma,
                quelle=str(quelle),
            )
        )
    return [
        StatsPeriode(periode=periode, kategorien=je_periode[periode])
        for periode in _STATS_PERIODEN
        if periode in je_periode
    ]


def _statistiken_slot(
    perioden: list[StatsPeriode],
    kaputt: bool,
    verfuegbar_rows: list[tuple],
    erklaerung: str,
) -> StatistikenSlot:
    """Statistiken-Slot: data bei Perioden-Zeilen, sonst Absence mit
    "Verfügbar: …"-Zeile. Kaputter Bestand (``kaputt``) wird ehrlich als
    source_failed ausgewiesen, nie als "noch keine Match-Statistiken"."""
    if perioden:
        return StatistikenSlot(data=StatistikenData(perioden=perioden))
    if kaputt:
        return StatistikenSlot(
            absence=Absence(
                code="source_failed",
                erklaerung=STATS_SOURCE_FAILED_TEXT,
                verfuegbar=_verfuegbar_zeile(verfuegbar_rows),
            )
        )
    return StatistikenSlot(
        absence=Absence(
            code="not_covered",
            erklaerung=erklaerung,
            verfuegbar=_verfuegbar_zeile(verfuegbar_rows),
        )
    )


_TIMELINE_TYPEN = ("tor", "karte", "wechsel")
_KARTEN_TYPEN = ("gelb", "rot", "gelbrot")
_TOR_ARTEN = ("regular", "elfmeter", "eigentor")


def _spieler_ref(player_id: Any, name: Any) -> SpielerRef | None:
    """Referenz nur, wenn die Zeile ueberhaupt einen Spieler traegt."""
    if player_id is None and name is None:
        return None
    return SpielerRef(
        player_id=None if player_id is None else int(player_id),
        name=None if name is None else str(name),
    )


def _timeline_events(rows: list[tuple]) -> list[TimelineEvent]:
    """TimelineEvent-Liste aus stats.game_event-Zeilen (mit Namens-Join).

    Unfug (unbekannter Typ, fehlende Herkunft, kaputte Zellen) wirft
    ValueError/TypeError — der Aufrufer degradiert dann nur den Slot
    (source_failed), nie die Seite.
    """
    events: list[TimelineEvent] = []
    for row in rows:
        (
            event_id, typ, periode, minute, minute_added, karten_typ, heim,
            quelle, tor_art, player_id, player_name, assist_id, assist_name,
            in_id, in_name,
        ) = row
        if typ not in _TIMELINE_TYPEN:
            raise ValueError(f"unbekannter Event-Typ {typ!r}")
        if karten_typ is not None and karten_typ not in _KARTEN_TYPEN:
            raise ValueError(f"unbekannter Karten-Typ {karten_typ!r}")
        if quelle is None:
            raise ValueError("Event ohne Herkunfts-Angabe")
        # tor_art nur bei typ=tor; Alt-Snapshot (NULL) rendert als regular
        # (AR-11), Unfug-Werte werden ebenfalls zu regular verworfen, nie 500.
        art = None
        if typ == "tor":
            art = str(tor_art) if tor_art in _TOR_ARTEN else "regular"
        events.append(
            TimelineEvent(
                event_id=str(event_id),
                typ=typ,
                periode=None if periode is None else int(periode),
                minute=None if minute is None else int(minute),
                minute_added=None if minute_added is None else int(minute_added),
                karten_typ=karten_typ,
                tor_art=art,
                heim=None if heim is None else bool(heim),
                spieler=_spieler_ref(player_id, player_name),
                assist=_spieler_ref(assist_id, assist_name),
                spieler_ein=_spieler_ref(in_id, in_name),
                quelle=str(quelle),
            )
        )
    return events


def _timeline_slot(
    events: list[TimelineEvent], kaputt: bool, erklaerung: str
) -> TimelineSlot:
    """Timeline-Slot: data bei Events, sonst Absence. Kaputter Bestand wird
    ehrlich als source_failed ausgewiesen, nie als "noch keine"."""
    if events:
        return TimelineSlot(data=TimelineData(events=events))
    if kaputt:
        return TimelineSlot(
            absence=Absence(
                code="source_failed", erklaerung=TIMELINE_SOURCE_FAILED_TEXT
            )
        )
    return TimelineSlot(absence=Absence(code="not_covered", erklaerung=erklaerung))


_LINEUP_TYPEN = ("startelf", "bank")


def _rating_absence() -> Absence:
    """Rating-Absence je Spieler (AR-11): Epic 4 fuellt data ohne UI-Umbau."""
    return Absence(code="no_prediction", erklaerung=RATING_ABSENCE_TEXT)


def _aufstellungen_data(
    rows: list[tuple],
    formationen: tuple[Any, Any],
    wechsel_minuten: dict[int, int],
    foto_ids: dict[int, int] | None = None,
) -> AufstellungenData:
    """AufstellungenData aus stats.game_lineup-Zeilen (mit Namens-Join).

    Unfug (unbekannter typ, fehlende Herkunft, kaputte Zellen) wirft
    ValueError/TypeError — der Aufrufer degradiert dann nur den Slot
    (source_failed), nie die Seite. Zeilen ohne Heim/Auswaerts-Zuordnung
    werden uebersprungen (keiner Seite zuordenbar, AR-5: nie geraten);
    Koordinaten ausserhalb von [0,105]x[0,68] werden NULL (Restreihe),
    nie erfunden.
    """
    startelf: dict[bool, list[AufstellungSpieler]] = {True: [], False: []}
    bank: dict[bool, list[BankSpieler]] = {True: [], False: []}
    foto_ids = foto_ids or {}
    quellen: list[str] = []
    gesehen: set[tuple[bool, int]] = set()
    for row in rows:
        (
            player_id, name, heim, typ, position_label, nummer, kapitaen,
            x, y, angriffsrichtung, quelle,
        ) = row
        if typ not in _LINEUP_TYPEN:
            raise ValueError(f"unbekannter Aufstellungs-Typ {typ!r}")
        if quelle is None:
            raise ValueError("Aufstellungszeile ohne Herkunfts-Angabe")
        if str(quelle) not in quellen:
            quellen.append(str(quelle))
        if heim is None:
            continue  # Seite unbekannt: auf keiner Haelfte darstellbar
        pid = None if player_id is None else int(player_id)
        # Duplikat-Guard (keep first): doppelte Snapshot-Zeilen desselben
        # Spielers je Seite erzeugen sonst doppelte Marker und doppelte
        # React-Keys — das DQ-Gate schuetzt den Build, nicht das Serving.
        if pid is not None:
            schluessel = (bool(heim), pid)
            if schluessel in gesehen:
                continue
            gesehen.add(schluessel)
        nummer_int = None if nummer is None else int(nummer)
        if typ == "bank":
            bank[bool(heim)].append(
                BankSpieler(
                    player_id=pid,
                    name=None if name is None else str(name),
                    nummer=nummer_int,
                    kapitaen=bool(kapitaen),
                    position_label=position_label,
                    einwechsel_minute=(
                        wechsel_minuten.get(pid) if pid is not None else None
                    ),
                    rating=_rating_absence(),
                )
            )
            continue
        x_f = _finite_or_none(x)
        y_f = _finite_or_none(y)
        # Unfug-Koordinate (I/O-Matrix): ausserhalb des kanonischen
        # Wertebereichs wird das Paar NULL (Restreihe), nie geklemmt
        # serviert — der Build haette geklemmt, der Bestand ist unplausibel.
        if (
            x_f is None
            or y_f is None
            or not 0 <= x_f <= 105
            or not 0 <= y_f <= 68
        ):
            x_f = None
            y_f = None
        richtung = angriffsrichtung if angriffsrichtung in ("rechts", "links") else None
        startelf[bool(heim)].append(
            AufstellungSpieler(
                player_id=pid,
                name=None if name is None else str(name),
                nummer=nummer_int,
                kapitaen=bool(kapitaen),
                position_label=position_label,
                x=x_f,
                y=y_f,
                angriffsrichtung=richtung,
                rating=_rating_absence(),
                foto_id=foto_ids.get(pid) if pid is not None else None,
            )
        )
    # Stabile Reihenfolge: Startelf je Team vom eigenen Tor zur Spitze —
    # Heim (greift nach rechts an) aufsteigend nach x, Auswaerts gespiegelt
    # absteigend nach x; Restreihe ohne Koordinate zuletzt. Die Grafik
    # positioniert ohnehin ueber x/y, die Reihenfolge traegt die sr-only-
    # Datentabelle; Bank nach Nummer.
    for seite in (True, False):
        faktor = 1.0 if seite else -1.0
        startelf[seite].sort(
            key=lambda s, faktor=faktor: (
                s.x is None,
                faktor * (s.x if s.x is not None else 0.0),
                s.y if s.y is not None else 0.0,
                s.nummer if s.nummer is not None else 1000,
            )
        )
        bank[seite].sort(
            key=lambda s: (
                s.nummer is None,
                s.nummer if s.nummer is not None else 0,
                s.player_id if s.player_id is not None else 0,
            )
        )
    return AufstellungenData(
        formation_heim=None if formationen[0] is None else str(formationen[0]),
        formation_auswaerts=None if formationen[1] is None else str(formationen[1]),
        startelf_heim=startelf[True],
        startelf_auswaerts=startelf[False],
        bank_heim=bank[True],
        bank_auswaerts=bank[False],
        quelle=", ".join(quellen),
    )


def _aufstellungen_slot(
    data: AufstellungenData | None,
    kaputt: bool,
    verfuegbar: str | None,
    status: str,
) -> AufstellungenSlot:
    """Aufstellungen-Slot: data nur mit mindestens einer Startelf-Zeile,
    sonst statusabhaengige Absence — eine reine Bank (keine Startelf im
    Bestand) waere ein leeres Spielfeld, nie eine "Aufstellung".

    Kaputter Bestand wird ehrlich als source_failed ausgewiesen; anstehende
    Spiele bekommen no_prediction (Aufstellungs-Prognose folgt, Epic 7),
    sonst not_covered mit der Zeile "Verfügbar: …" (UX-DR3).
    """
    if data is not None and (data.startelf_heim or data.startelf_auswaerts):
        return AufstellungenSlot(data=data)
    if kaputt:
        return AufstellungenSlot(
            absence=Absence(
                code="source_failed", erklaerung=LINEUPS_SOURCE_FAILED_TEXT
            )
        )
    if status == "anstehend":
        return AufstellungenSlot(
            absence=Absence(
                code="no_prediction", erklaerung=LINEUPS_NO_PREDICTION_TEXT
            )
        )
    return AufstellungenSlot(
        absence=Absence(
            code="not_covered",
            erklaerung=LINEUPS_NOT_COVERED_TEXT,
            verfuegbar=verfuegbar,
        )
    )


# Memo der "Verfügbar: …"-Zeile fuer den Aufstellungen-Slot je Snapshot:
# der DISTINCT-Scan ueber stats.game_lineup (Millionen Zeilen) ist zu teuer
# fuer jeden Request. Genau ein Eintrag (der aktive Snapshot, dessen
# Bestand unveraenderlich ist) — ein Snapshot-Wechsel verdraengt den alten
# Schluessel.
_LINEUPS_VERFUEGBAR_MEMO: dict[str | None, str | None] = {}


def _lineups_verfuegbar(
    con: duckdb.DuckDBPyConnection, snapshot_id: str | None
) -> str | None:
    """Verfuegbar-Zeile (UX-DR3) der Ligen/Saisons mit Lineup-Zeilen im
    Snapshot, memoisiert je snapshot_id (siehe _LINEUPS_VERFUEGBAR_MEMO).
    """
    if snapshot_id in _LINEUPS_VERFUEGBAR_MEMO:
        return _LINEUPS_VERFUEGBAR_MEMO[snapshot_id]
    try:
        rows = con.execute(
            """
            SELECT DISTINCT
                   coalesce(c.name, g.competition_id) AS liga,
                   g.season
            FROM stats.game_lineup gl
            JOIN core.game g ON g.game_id = gl.game_id
            LEFT JOIN core.competition c
              ON c.code = g.competition_id
            ORDER BY liga, g.season
            """
        ).fetchall()
    except (duckdb.CatalogException, duckdb.BinderException):
        rows = []
    zeile = _verfuegbar_zeile(rows)
    _LINEUPS_VERFUEGBAR_MEMO.clear()
    _LINEUPS_VERFUEGBAR_MEMO[snapshot_id] = zeile
    return zeile


def _momentum_marker_minute(
    event: TimelineEvent, min_minute: float, max_minute: float
) -> float:
    """Flache Marker-Minute inklusive Zusatz, in die Reihen-Domain geklemmt.

    Periode 1 bleibt bei 45 gedeckelt (45+2 waechst nie ueber die
    Halbzeit-Basis); die Sofascore-graph-Reihe traegt Nachspielzeit als
    Dezimalschritte (45.5, 90.5, ...), deshalb wird in [min, max] geklemmt,
    damit kein Marker neben der Achse haengt.
    """
    basis = (min(event.minute, 45) if event.periode == 1 else event.minute)
    return max(min_minute, min(max_minute, float(basis + (event.minute_added or 0))))


def _momentum_data(
    rows: list[tuple], events: list[TimelineEvent]
) -> MomentumData | None:
    """Momentum-Reihe aus stats.game_momentum plus Tor- und Karten-Marker aus
    den Timeline-Events. Kaputte Zellen (NaN, falsche Typen, fehlende, leere
    oder ueber die Reihe gemischte Datenbasis/Herkunft) liefern None: die
    Sektion wird ausgeblendet (FR-8), nie ein 500er.
    """
    if not rows:
        return None
    punkte: list[MomentumPunkt] = []
    datenbasis: str | None = None
    quelle: str | None = None
    for minute, wert, row_datenbasis, row_quelle in rows:
        minute_f = _finite_or_none(minute)
        wert_f = _finite_or_none(wert)
        # Leere Datenbasis/Herkunft ("") ist wie fehlende kaputter Bestand.
        if minute_f is None or wert_f is None or not row_datenbasis or not row_quelle:
            return None
        # Gemischte Datenbasis innerhalb eines Spiels ist kaputter Bestand
        # (der Build schreibt je Spiel genau eine): Sektion ausblenden (None),
        # nie eine Datenbasis erfinden.
        if datenbasis is None:
            datenbasis = str(row_datenbasis)
            quelle = str(row_quelle)
        elif datenbasis != str(row_datenbasis) or quelle != str(row_quelle):
            return None
        punkte.append(MomentumPunkt(minute=minute_f, wert=wert_f))
    min_minute = min(p.minute for p in punkte)
    max_minute = max(p.minute for p in punkte)
    tore = [
        MomentumTor(
            minute=_momentum_marker_minute(event, min_minute, max_minute),
            heim=event.heim,
            spieler_name=event.spieler.name if event.spieler else None,
            tor_art=event.tor_art,
        )
        for event in events
        if event.typ == "tor" and event.minute is not None
    ]
    # Karten-Marker (Story 10.3): erstmals im Graphen, in eigener Spur.
    karten = [
        MomentumKarte(
            minute=_momentum_marker_minute(event, min_minute, max_minute),
            heim=event.heim,
            karten_typ=event.karten_typ,
            spieler_name=event.spieler.name if event.spieler else None,
        )
        for event in events
        if event.typ == "karte" and event.minute is not None
    ]
    return MomentumData(
        punkte=punkte, tore=tore, karten=karten, datenbasis=datenbasis, quelle=quelle
    )


@app.get(
    "/api/games/{game_id}",
    response_model=GameDetailResponse,
    summary="Spieldetail: Spielkopf, Wetter, H2H, Form, Panel-Slots",
    responses=_PROBLEM_RESPONSES,
)
def get_game_detail(
    game_id: int = PathParam(
        ge=1,
        le=2**63 - 1,
        description="Kanonische Transfermarkt-game_id",
    ),
) -> GameDetailResponse:
    state = snapshot.get_state()
    if not state.is_active:
        return GameDetailResponse(data=None, meta=_response_meta(state))
    try:
        con = snapshot.open_connection(state)
        try:
            row = con.execute(
                """
                SELECT g.game_id, g.kickoff_utc, g.status,
                       g.minute_period, g.minute, g.minute_added,
                       g.home_club_id, g.home_club_name,
                       g.away_club_id, g.away_club_name,
                       g.home_goals, g.away_goals,
                       g.competition_id, c.name, c.country,
                       g.season, g.round, g.date, hc.stadium_name
                FROM core.game g
                LEFT JOIN core.competition c ON c.code = g.competition_id
                LEFT JOIN core.club hc ON hc.club_id = g.home_club_id
                WHERE g.game_id = ?
                """,
                [game_id],
            ).fetchone()
            if row is None:
                raise HTTPException(
                    status_code=404,
                    detail=f"Unbekanntes Spiel '{game_id}'.",
                )
            game_date = row[17]
            # Wetter einzeln abfangen (I/O-Matrix): ein Alt-Snapshot ohne
            # stats.game_weather verliert nur die Wetterzeile, nie die Seite.
            try:
                # Das DQ-Gate garantiert genau eine Wetterzeile je Spiel;
                # das ORDER BY ist nur eine Determinismus-Sicherung, falls
                # ein Snapshot diese Zusicherung doch einmal verletzt.
                weather_row = con.execute(
                    "SELECT temperatur_c, niederschlag_mm, wind_kmh, quelle "
                    "FROM stats.game_weather WHERE game_id = ? "
                    "ORDER BY quelle LIMIT 1",
                    [game_id],
                ).fetchone()
            except (duckdb.CatalogException, duckdb.BinderException):
                weather_row = None
            # Match-Statistiken einzeln abfangen: ein Alt-Snapshot ohne die
            # Tabellen degradiert nur den Statistiken-Slot zur Absence, nie die
            # Seite. Story 10.4: die volle Lang-Tabelle stats.match_stats_kategorie
            # (alle Kategorien in Gruppen) ist der Primaerpfad; fehlt sie
            # (Alt-Snapshot vor 10.4), faellt es auf die schmale stats.match_stats
            # mit ihren sechs Kern-Kategorien zurueck (AR-11).
            stats_rows: list[tuple] = []
            stats_use_kategorie = False
            try:
                stats_rows = con.execute(
                    "SELECT periode, gruppe, kategorie, label, einheit, "
                    "ganzzahl, heim, auswaerts, quelle "
                    "FROM stats.match_stats_kategorie WHERE game_id = ? "
                    "ORDER BY gruppe_reihenfolge, reihenfolge",
                    [game_id],
                ).fetchall()
                # Nur wirklich vorhandene Lang-Zeilen aktivieren den Lang-Pfad:
                # existiert die Tabelle (v4-Snapshot), traegt aber 0 Zeilen fuer
                # dieses Spiel, faellt es unten auf die schmale stats.match_stats
                # zurueck (die die sechs Kern-Kategorien traegt) — sonst laege
                # eine leere Statistik vor, obwohl die schmale Tabelle Werte hat.
                stats_use_kategorie = bool(stats_rows)
            except (duckdb.CatalogException, duckdb.BinderException):
                stats_use_kategorie = False
            if not stats_use_kategorie:
                # Lang-Tabelle fehlt ODER traegt 0 Zeilen fuers Spiel: schmale
                # stats.match_stats mit ihren sechs Kern-Kategorien (AR-11).
                try:
                    stats_rows = con.execute(
                        "SELECT periode, "
                        "ballbesitz_pct_heim, ballbesitz_pct_auswaerts, "
                        "schuesse_heim, schuesse_auswaerts, "
                        "schuesse_aufs_tor_heim, schuesse_aufs_tor_auswaerts, "
                        "ecken_heim, ecken_auswaerts, "
                        "fouls_heim, fouls_auswaerts, "
                        "xg_heim, xg_auswaerts, xg_quelle, quelle "
                        "FROM stats.match_stats WHERE game_id = ?",
                        [game_id],
                    ).fetchall()
                except (duckdb.CatalogException, duckdb.BinderException):
                    stats_rows = []
            # Kaputte Zeilen degradieren nur diesen Slot — als source_failed
            # (Bestand vorhanden, aber nicht lesbar), nie als not_covered.
            stats_kaputt = False
            try:
                stats_perioden = (
                    _stats_perioden_kategorie(stats_rows)
                    if stats_use_kategorie
                    else _stats_perioden(stats_rows)
                )
            except (ValueError, TypeError):
                stats_perioden = []
                stats_kaputt = bool(stats_rows)
            # "Verfügbar: …" (UX-DR3): welche Ligen/Saisons im Snapshot
            # ueberhaupt Statistik-Zeilen tragen. Nur im Absence-Zweig
            # abfragen (nie bei jedem Request) und nie fuer anstehende
            # Spiele: deren Text "entstehen erst nach Anpfiff" steht allein.
            verfuegbar_rows: list[tuple] = []
            if not stats_perioden and row[2] != "anstehend":
                try:
                    verfuegbar_rows = con.execute(
                        """
                        SELECT DISTINCT
                               coalesce(c.name, g.competition_id) AS liga,
                               g.season
                        FROM stats.match_stats ms
                        JOIN core.game g ON g.game_id = ms.game_id
                        LEFT JOIN core.competition c
                          ON c.code = g.competition_id
                        ORDER BY liga, g.season
                        """
                    ).fetchall()
                except (duckdb.CatalogException, duckdb.BinderException):
                    verfuegbar_rows = []
            # Event-Timeline (Story 2.4) einzeln abfangen: ein Alt-Snapshot
            # ohne stats.game_event degradiert nur den Timeline-Slot zur
            # Absence, nie die Seite. Reihenfolge: die sort-stabile event_id
            # traegt die Minutenreihenfolge (im Build vergeben).
            def _event_query(tor_art_expr: str) -> str:
                # tor_art als eingesetzter Ausdruck: "e.tor_art" fuer neue
                # Snapshots, "NULL" als Fallback fuer Alt-Snapshots ohne die
                # Spalte (AR-11) — die Timeline bricht nie an einer fehlenden
                # Spalte.
                return f"""
                    SELECT e.event_id, e.typ, e.periode, e.minute,
                           e.minute_added, e.karten_typ, e.heim, e.quelle,
                           {tor_art_expr} AS tor_art,
                           e.player_id, ps.name,
                           e.assist_player_id, pa.name,
                           e.player_in_id, pe.name
                    FROM stats.game_event e
                    LEFT JOIN core.player ps ON ps.player_id = e.player_id
                    LEFT JOIN core.player pa ON pa.player_id = e.assist_player_id
                    LEFT JOIN core.player pe ON pe.player_id = e.player_in_id
                    WHERE e.game_id = ?
                    ORDER BY e.event_id
                    """

            try:
                event_rows = con.execute(
                    _event_query("e.tor_art"), [game_id]
                ).fetchall()
            except duckdb.BinderException:
                # Alt-Snapshot ohne tor_art-Spalte: dieselbe Abfrage ohne sie,
                # Tore rendern als regular (kein Bruch).
                try:
                    event_rows = con.execute(
                        _event_query("NULL"), [game_id]
                    ).fetchall()
                except (duckdb.CatalogException, duckdb.BinderException):
                    event_rows = []
            except duckdb.CatalogException:
                event_rows = []
            # Momentum (Story 2.4) einzeln abfangen: ohne Tabelle oder ohne
            # Zeilen bleibt momentum null (Sektion ausblenden, FR-8).
            try:
                momentum_rows = con.execute(
                    "SELECT minute, wert, datenbasis, quelle FROM stats.game_momentum "
                    "WHERE game_id = ? ORDER BY minute",
                    [game_id],
                ).fetchall()
            except duckdb.BinderException:
                # Alt-Snapshot (Story 2.4): game_momentum trug nur ``quelle``
                # (sofascore/eigene-berechnung). Die alte quelle wird zur
                # Datenbasis, sofascore -> sofascore_graph, damit die Sektion
                # ohne Bruch rendert (AR-11). Die Herkunft (quelle) bleibt die
                # TATSAECHLICHE alte quelle — nie hart "sofascore", sonst luegt
                # eine eigene-berechnung-Reihe ueber ihre Herkunft (M2).
                try:
                    momentum_rows = [
                        (
                            minute,
                            wert,
                            "sofascore_graph" if q == "sofascore" else q,
                            q,
                        )
                        for minute, wert, q in con.execute(
                            "SELECT minute, wert, quelle FROM stats.game_momentum "
                            "WHERE game_id = ? ORDER BY minute",
                            [game_id],
                        ).fetchall()
                    ]
                except (duckdb.CatalogException, duckdb.BinderException):
                    momentum_rows = []
            except duckdb.CatalogException:
                momentum_rows = []
            # Formationen (Story 2.5) einzeln abfangen: die Spalten sind neu
            # in core.game — ein Alt-Snapshot ohne sie verliert nur die
            # Formations-Anzeige, nie die Spielkopf-Abfrage oben.
            try:
                formation_row = con.execute(
                    "SELECT home_formation, away_formation FROM core.game "
                    "WHERE game_id = ?",
                    [game_id],
                ).fetchone()
            except (duckdb.CatalogException, duckdb.BinderException):
                formation_row = None
            # Aufstellungen (Story 2.5) einzeln abfangen: ein Alt-Snapshot
            # ohne stats.game_lineup degradiert nur den Aufstellungen-Slot
            # zur Absence, nie die Seite.
            try:
                lineup_rows = con.execute(
                    """
                    SELECT l.player_id, p.name, l.heim, l.typ,
                           l.position_label, l.nummer, l.kapitaen,
                           l.x, l.y, l.angriffsrichtung, l.quelle
                    FROM stats.game_lineup l
                    LEFT JOIN core.player p ON p.player_id = l.player_id
                    WHERE l.game_id = ?
                    ORDER BY l.typ, l.heim DESC, l.nummer NULLS LAST,
                             l.player_id
                    """,
                    [game_id],
                ).fetchall()
            except (duckdb.CatalogException, duckdb.BinderException):
                lineup_rows = []
            # Foto-ID je Aufstellungs-Spieler (Story 10.4): die Sofascore-
            # Spieler-ID aus der Bruecke von 10.2 (core.source_map_player,
            # source=sofascore). Getrennte Abfrage statt Join, damit ein
            # Alt-Snapshot ohne die Mapping-Tabelle nur die Fotos verliert, nie
            # die Aufstellung. Null Zusatz-Requests: die ID kommt aus dem
            # Snapshot, das Frontend hotlinkt das Bild direkt (AR-12).
            foto_ids: dict[int, int] = {}
            try:
                foto_rows = con.execute(
                    """
                    SELECT smp.canonical_id, smp.source_entity_id
                    FROM core.source_map_player smp
                    JOIN stats.game_lineup l ON l.player_id = smp.canonical_id
                    WHERE l.game_id = ? AND smp.source = 'sofascore'
                      AND smp.canonical_id IS NOT NULL
                      AND smp.status IN ('auto', 'manual')
                    """,
                    [game_id],
                ).fetchall()
                # core.source_map_player garantiert nur (source, source_entity_id)
                # eindeutig, NICHT canonical_id: zwei Sofascore-Profile koennen
                # auf denselben kanonischen Spieler zeigen. Mehrdeutigkeit wie in
                # der 10.2-Bruecke (map_reep_sofascore_players) als "kein Foto"
                # behandeln — der Initialen-Avatar ist ehrlicher als das
                # willkuerlich letzte Profil-Foto. Der status-Filter spiegelt die
                # Schwester-Bruecke (_reep_sofascore_map).
                kandidaten: dict[int, set[int]] = {}
                for canonical_id, sofascore_id in foto_rows:
                    if canonical_id is None or sofascore_id is None:
                        continue
                    try:
                        kandidaten.setdefault(int(canonical_id), set()).add(
                            int(sofascore_id)
                        )
                    except (TypeError, ValueError):
                        # Nicht-numerische Quell-ID: kein Foto (Degradation auf
                        # Initialen-Avatar), nie ein Fehler.
                        continue
                foto_ids = {
                    cid: next(iter(ids))
                    for cid, ids in kandidaten.items()
                    if len(ids) == 1
                }
            except (duckdb.CatalogException, duckdb.BinderException):
                foto_ids = {}
            # "Verfügbar: …" fuer den Aufstellungen-Slot (UX-DR3), nie fuer
            # anstehende Spiele (deren Prognose-Text steht allein). Auch
            # mit Lineup-Zeilen holen: der zusammengesetzte Slot kann
            # trotzdem leer enden (nur Bank, alle Zeilen uebersprungen)
            # und faellt dann in die Absence — memoisiert je Snapshot ist
            # das nach dem ersten Request praktisch gratis.
            lineups_verfuegbar: str | None = None
            if row[2] not in (None, "anstehend"):
                lineups_verfuegbar = _lineups_verfuegbar(con, state.snapshot_id)
            # H2H: die letzten 5 frueheren Duelle (beide Orientierungen, nur
            # beendete Spiele mit beiden Endstaenden, wie _team_form),
            # weniger als 5 ohne Auffuellung. "Frueher" heisst date <=
            # Quell-Kalenderdatum: ein spaeteres Duell am selben Kalendertag
            # kann mitzaehlen — bewusste Naeherung, Doppeltermine sind im
            # Fussball praktisch inexistent.
            h2h_rows = con.execute(
                """
                SELECT game_id, date, home_club_id, home_club_name,
                       away_club_id, away_club_name, home_goals, away_goals
                FROM core.game
                WHERE status = 'beendet' AND game_id != ?
                  AND ((home_club_id = ? AND away_club_id = ?)
                       OR (home_club_id = ? AND away_club_id = ?))
                  AND (? IS NULL OR date <= ?)
                  AND home_goals IS NOT NULL AND away_goals IS NOT NULL
                ORDER BY date DESC, game_id DESC
                LIMIT 5
                """,
                [
                    game_id,
                    row[6], row[8],
                    row[8], row[6],
                    game_date, game_date,
                ],
            ).fetchall()
            form_heim = _team_form(
                con, row[6], row[7], game_id=game_id, game_date=game_date
            )
            form_auswaerts = _team_form(
                con, row[8], row[9], game_id=game_id, game_date=game_date
            )
        finally:
            con.close()
    except (duckdb.CatalogException, duckdb.BinderException):
        # Alt-Snapshot von vor Story 2.1 ohne Spieltabellen: definierte
        # Verweigerung mit Handlungsanleitung, nie ein 500er.
        return GameDetailResponse(data=None, meta=_games_missing_meta())
    except duckdb.Error as exc:
        return GameDetailResponse(data=None, meta=_response_meta(_refused_state(state, exc)))

    # Unerwartete Zellwerte sind definierte Verweigerungszustaende, nie 500.
    try:
        spiel = _game_row(row[:12])
        wetter = None
        if weather_row is not None:
            # Eine kaputte Wetterzeile degradiert nur die Wetterzeile, nie
            # die Seite — der umgebende Verweigerungspfad bleibt fuer alles
            # andere zustaendig.
            try:
                werte = (
                    _finite_or_none(weather_row[0]),
                    _finite_or_none(weather_row[1]),
                    _finite_or_none(weather_row[2]),
                )
                # Zeile nur mit mindestens einem Wert (sonst wie "kein Wetter").
                if any(wert is not None for wert in werte):
                    wetter = GameWeather(
                        temperatur_c=werte[0],
                        niederschlag_mm=werte[1],
                        wind_kmh=werte[2],
                        quelle=weather_row[3],
                    )
            except (ValueError, TypeError):
                wetter = None
        h2h = [
            H2hEntry(
                game_id=int(h[0]),
                datum=_as_iso_date(h[1]),
                home_club_id=None if h[2] is None else int(h[2]),
                home_name=h[3],
                away_club_id=None if h[4] is None else int(h[4]),
                away_name=h[5],
                home_goals=None if h[6] is None else int(h[6]),
                away_goals=None if h[7] is None else int(h[7]),
            )
            for h in h2h_rows
        ]
        # Statusabhaengig sind nur die Texte (Design Note): der Code bleibt
        # not_covered. Statistiken fuellt Story 2.3 (der Text greift nur noch
        # ohne match_stats-Zeilen), Vorhersage folgt Epic 5. 'live' bekommt
        # bei den Statistiken einen eigenen Text (das Spiel laeuft noch);
        # die Aufstellungs-Absencen entscheidet _aufstellungen_slot.
        if spiel.status == "anstehend":
            stats_text = STATS_NOT_COVERED_TEXT_ANSTEHEND
            timeline_text = TIMELINE_NOT_COVERED_TEXT_ANSTEHEND
        elif spiel.status == "live":
            stats_text = STATS_NOT_COVERED_TEXT_LIVE
            timeline_text = TIMELINE_NOT_COVERED_TEXT_LIVE
        else:
            stats_text = STATS_NOT_COVERED_TEXT
            timeline_text = TIMELINE_NOT_COVERED_TEXT
        # Kaputte Event-Zeilen degradieren nur den Timeline-Slot (source_
        # failed) und ziehen keine Tor-Marker in die Momentum-Reihe.
        timeline_kaputt = False
        try:
            timeline_events = _timeline_events(event_rows)
        except (ValueError, TypeError):
            timeline_events = []
            timeline_kaputt = bool(event_rows)
        # Kaputte Momentum-Zeilen blenden nur die Sektion aus (null, FR-8).
        try:
            momentum = _momentum_data(momentum_rows, timeline_events)
        except (ValueError, TypeError):
            momentum = None
        # Einwechselminuten (Story 2.5) aus den Wechsel-Events (nie aus den
        # Lineups): erste bekannte Minute je eingewechseltem Spieler. Eine
        # kaputte Timeline liefert leere Events — Bank ohne Minute (NULL,
        # nie 0), der Aufstellungen-Slot bleibt intakt.
        wechsel_minuten: dict[int, int] = {}
        for event in timeline_events:
            if (
                event.typ == "wechsel"
                and event.spieler_ein is not None
                and event.spieler_ein.player_id is not None
                and event.minute is not None
            ):
                wechsel_minuten.setdefault(
                    event.spieler_ein.player_id, event.minute
                )
        # Kaputte Aufstellungszeilen degradieren nur den Slot (source_failed).
        lineups_kaputt = False
        try:
            aufstellungen_data = (
                _aufstellungen_data(
                    lineup_rows,
                    formation_row if formation_row is not None else (None, None),
                    wechsel_minuten,
                    foto_ids,
                )
                if lineup_rows
                else None
            )
        except (ValueError, TypeError):
            aufstellungen_data = None
            lineups_kaputt = True
        data = GameDetailData(
            spiel=spiel,
            wettbewerb_code=None if row[12] is None else str(row[12]),
            wettbewerb_name=row[13],
            wettbewerb_country=row[14],
            saison=None if row[15] is None else int(row[15]),
            spieltag=row[16],
            datum=_as_iso_date(game_date),
            stadion=row[18],
            wetter=wetter,
            h2h=h2h,
            form_heim=form_heim,
            form_auswaerts=form_auswaerts,
            statistiken=_statistiken_slot(
                stats_perioden, stats_kaputt, verfuegbar_rows, stats_text
            ),
            timeline=_timeline_slot(timeline_events, timeline_kaputt, timeline_text),
            momentum=momentum,
            aufstellungen=_aufstellungen_slot(
                aufstellungen_data,
                lineups_kaputt,
                lineups_verfuegbar,
                spiel.status,
            ),
            vorhersage=VorhersageSlot(
                absence=Absence(code="no_prediction", erklaerung=NO_PREDICTION_TEXT)
            ),
        )
    except (ValueError, TypeError) as exc:
        return GameDetailResponse(data=None, meta=_response_meta(_refused_state(state, exc)))
    return GameDetailResponse(data=data, meta=_response_meta(state))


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
# Job-Typen je Lock-Domaene (AD-6): je Domaene laeuft hoechstens ein Job,
# aber Vision blockiert keinen Forecast-Refresh und taucht auch nicht in
# der Forecast-Job-Historie auf.
_VISION_JOB_TYPES = frozenset({"cv-preflight", "cv-tracking"})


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
        fortschritt=status.fortschritt,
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


def _active_job_id(
    data_dir,
    config: core_jobs.JobsConfig,
    *,
    vision: bool = False,
) -> str | None:
    """Juengster nicht-terminaler, nicht-verwaister Job der Domaene
    (Kaltstart-Fenster: das Lock existiert erst, wenn der Job-Prozess
    angelaufen ist). Fremde Domaenen zaehlen nicht: ein Vision-Lauf
    blockiert keinen Refresh (AD-6)."""
    gesehen = 0
    for job_id in core_jobs.list_job_ids(data_dir):
        if gesehen >= _JOBS_LIST_LIMIT:
            break
        try:
            status = core_jobs.read_status(core_jobs.job_dir(data_dir, job_id))
        except core_jobs.JobStatusError:
            continue
        if (status.job_type in _VISION_JOB_TYPES) != vision:
            continue
        gesehen += 1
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
        fortschritt=None,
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
    # Nur die Snapshot-Domaene: ein laufender Eignungs-Check ist keine
    # Aktualisierung und darf auf der Daten-Seite auch nicht so aussehen.
    # Gefiltert wird vor dem Limit, sonst draengen Vision-Laeufe echte
    # Refresh-Laeufe aus der Historie.
    for job_id in core_jobs.list_job_ids(data_dir):
        if len(jobs) >= _JOBS_LIST_LIMIT:
            break
        try:
            status = _read_job_checked(core_jobs.job_dir(data_dir, job_id), config)
        except core_jobs.JobStatusError:
            # Unlesbare Reste (halber Schreibvorgang, kaputter Lauf) machen
            # die Liste nicht kaputt; GET /api/jobs/{id} nennt den Grund.
            continue
        if status.job_type in _VISION_JOB_TYPES:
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


# --- Vision (Epic 8): Video-Upload und Pre-Flight-Eignungs-Check -----------
#
# Der Upload ist die erste Trust-Boundary dieser Art in der App: Grenzen
# blockieren VOR jedem Job-Start (AC-2), der hochgeladene Dateiname wird nie
# zum Pfadbestandteil (E-6), und der Groessen-Cap greift waehrend des
# Streamings, nicht danach (E-4). Der Job selbst laeuft in der Pipeline
# (OpenCV, AD-6); die API startet ihn detacht und liest nur seinen Status.

_VISION_CHUNK_BYTES = 1024 * 1024
# Nach dem Loeschen-Abbruch auf einen terminalen Zustand warten: laenger
# reagiert ein kooperativer Abbruch zwischen zwei Stichproben-Frames nicht.
_VISION_CANCEL_TIMEOUT_S = 15.0
_VISION_CANCEL_POLL_S = 0.2
# Nach dem Upload muss neben der Datei noch Luft bleiben: eine volle Platte
# trifft sonst auch data/app.db und die Snapshots.
_VISION_RESERVE_BYTES = 5 * core_vision.BYTES_PRO_GB


class FfprobeFehler(Exception):
    """ffprobe fehlt, bricht ab oder liefert keine lesbaren Werte (deutscher Text)."""


class _VideoZuGross(Exception):
    """Der Byte-Zaehler hat die Groessen-Grenze waehrend des Streamings gerissen.

    ``ungefaehr`` heisst: die echte Dateigroesse war nicht zu ermitteln, der
    Wert ist der Zaehlerstand im Abbruchmoment und damit eine Untergrenze.
    """

    def __init__(self, bytes_: int, ungefaehr: bool = False) -> None:
        self.bytes_ = bytes_
        self.ungefaehr = ungefaehr
        super().__init__(str(bytes_))


# mtime-Cache der vision-Config, exakt wie _jobs_config().
_vision_config_cache: tuple[str, float, core_vision.VisionConfig] | None = None


def _vision_config() -> core_vision.VisionConfig:
    global _vision_config_cache
    path = get_configs_dir() / "domain.yaml"
    try:
        mtime = path.stat().st_mtime
    except OSError:
        mtime = -1.0
    cached = _vision_config_cache
    if cached is not None and cached[0] == str(path) and cached[1] == mtime:
        return cached[2]
    try:
        config = core_vision.load_vision_config()
    except core_vision.VisionConfigError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    _vision_config_cache = (str(path), mtime, config)
    return config


def _vision_response_meta(
    state: snapshot.SnapshotState, config: core_vision.VisionConfig
) -> ResponseMeta:
    return _response_meta(
        state,
        VisionParameters(
            upload=VisionUploadParameters(
                formate=list(config.formate),
                max_groesse_gb=config.max_groesse_gb,
                max_laenge_minuten=config.max_laenge_minuten,
            ),
            preflight=VisionPreflightParameters(
                stichproben_frames=config.stichproben_frames,
                min_feldlinien=config.min_feldlinien,
                min_frames_mit_feldlinien=config.min_frames_mit_feldlinien,
                homographie_min_treffer=config.homographie_min_treffer,
                homographie_reprojektionsfehler_max_meter=(
                    config.homographie_reprojektionsfehler_max_meter
                ),
            ),
            tracking=VisionTrackingParameters(
                seed=config.tracking.seed,
                batch_frames=config.tracking.batch_frames,
                frame_schritt=config.tracking.frame_schritt,
                detektion_min_konfidenz=config.tracking.detektion_min_konfidenz,
                kachelung_raster=(
                    f"{config.tracking.kachelung.spalten}x"
                    f"{config.tracking.kachelung.zeilen}"
                ),
                kachelung_ueberlappung_px=config.tracking.kachelung.ueberlappung_px,
                kandidat=config.auswahl_gate.gewaehlt,
                kandidaten=[k.name for k in config.auswahl_gate.kandidaten],
            ),
            aggregation=VisionAggregationParameters(
                sprint_min_geschwindigkeit_m_s=(
                    config.aggregation.sprint_min_geschwindigkeit_m_s
                ),
                pass_min_distanz_m=config.aggregation.pass_min_distanz_m,
                schuss_min_geschwindigkeit_m_s=(
                    config.aggregation.schuss_min_geschwindigkeit_m_s
                ),
            ),
            qualitaet=VisionQualitaetParameters(
                reprojektionsfehler_max_meter=(
                    config.qualitaet.reprojektionsfehler_max_meter
                ),
                track_abdeckung_min=config.qualitaet.track_abdeckung_min,
                erwartete_personen=config.qualitaet.erwartete_personen,
            ),
            overlay=VisionOverlayParameters(
                halte_fenster_s=config.overlay.halte_fenster_s,
                fenster_s=config.overlay.fenster_s,
            ),
        ),
    )


# Ehrlicher Lebenszyklus-Zustand einer Analyse (AR-8). Als Alias, damit die
# Ergebnisansicht (VisionErgebnisData) exakt dieselben Werte fuehrt.
VisionZustand = Literal[
    "preflight_laeuft",
    "preflight_bestanden",
    "preflight_warnung",
    "preflight_bestaetigt",
    "preflight_fehlgeschlagen",
    "tracking_laeuft",
    "tracking_fertig",
    "tracking_fehlgeschlagen",
    "tracking_abgebrochen",
]


class VisionAnalyseData(BaseModel):
    """Eine Analyse-Zeile: Datei-Metadaten, ehrlicher Zustand, Befund, Grund."""

    analyse_id: str
    dateiname: str
    groesse_bytes: int
    dauer_s: float
    container_format: str
    zustand: VisionZustand
    preflight_job_id: str | None
    tracking_job_id: str | None
    # Der Befund kommt woertlich aus befund.json (Kriterien mit gemessenem
    # Wert, Schwelle und deutschem Erklaertext): das Frontend formatiert nur.
    befund: dict[str, Any] | None
    grund: str | None
    phase: str | None
    # 0.0 bis 1.0. null heisst unbekannt, nie 0 (AR-11): kurze Phasen und
    # abgeschlossene Laeufe tragen keinen Fortschritt.
    fortschritt: float | None
    angelegt_utc: str
    geaendert_utc: str


class VisionAnalyseResponse(BaseModel):
    data: VisionAnalyseData
    meta: ResponseMeta


class VisionAnalysenListData(BaseModel):
    analysen: list[VisionAnalyseData]


class VisionAnalysenListResponse(BaseModel):
    data: VisionAnalysenListData
    meta: ResponseMeta


# --- Ergebnisansicht (Story 8.4): drei data|absence-Slots -------------------
#
# Ein Endpoint spiegelt das 8.3-Artefakt-Layout: Track-Kennzahlen, Team-
# Ballbesitz/Ereignisse und Positionen liegen getrennt und tragen je eigene
# Absenz-Moeglichkeit. Alle Zahlen kommen unveraendert aus den Artefakten,
# ``null`` heisst unbekannt (AR-11). Tracks bleiben anonym (AR-5).


class VisionTrackKennzahl(BaseModel):
    """Kennzahlen eines anonymen Tracks aus metrics/track_kennzahlen.parquet.

    ``track_id`` ist lauf-lokal und anonym (AR-5), nie eine player_id. null in
    den Geschwindigkeiten heisst nicht ableitbar (zu wenige Positionen), nie 0.
    """

    track_id: int
    klasse: str
    team: str | None
    positionen: int
    distanz_m: float | None
    geschwindigkeit_schnitt_m_s: float | None
    geschwindigkeit_spitze_m_s: float | None
    sprints: int | None
    verworfene_schritte: int | None
    abdeckung: float | None
    # Story 8.5: Track-Abdeckung dieser Zeile unter der Degradations-Schwelle
    # (config.qualitaet.track_abdeckung_min). Die Entscheidung faellt im Backend,
    # das Frontend haengt daran nur den Tag „Eingeschränkt belastbar". null-
    # Abdeckung ist nie degradiert (unbekannt, nicht schlecht, AR-11).
    abdeckung_degradiert: bool = False
    # Story 8.7: ist dieses Feld gesetzt, sind ``distanz_m``,
    # ``geschwindigkeit_schnitt_m_s``, ``geschwindigkeit_spitze_m_s`` und
    # ``sprints`` null und duerfen nie als Zahl gerendert werden. Die Abdeckung
    # dieses Tracks liegt unter der Belastbarkeitsschwelle, die vier Kennzahlen
    # waeren dann keine Spieler-Kennzahlen mehr, sondern Zahlen mit Fussnote.
    kennzahlen_absenz: Absence | None = None
    # Story 8.5: das Team dieses Tracks wurde manuell korrigiert (aktueller Lauf).
    # Treibt den Tag „Manuell korrigiert" der betroffenen Zeile, reload-fest, weil
    # es aus der angewandten cv_korrektur-Zeile stammt, nicht aus UI-Zustand.
    manuell_korrigiert: bool = False


class VisionKennzahlenData(BaseModel):
    tracks: list[VisionTrackKennzahl]


class VisionKennzahlenSlot(BaseModel):
    """Kennzahlen-Slot (Absence-Vertrag): genau eines von data/absence."""

    data: VisionKennzahlenData | None = None
    absence: Absence | None = None

    @model_validator(mode="after")
    def _genau_eines(self) -> "VisionKennzahlenSlot":
        if (self.data is None) == (self.absence is None):
            raise ValueError("VisionKennzahlenSlot braucht genau eines von data/absence.")
        return self


class VisionTeamZeile(BaseModel):
    """Team-Aggregate aus metrics/team_kennzahlen.json. null heisst unbekannt
    (kein erkannter Ball), nie 0. ``team`` ist eine generische Bezeichnung
    (Team A / Team B), nie ein Vereinsname (AR-5)."""

    team: str
    ballbesitz_anteil: float | None
    ballbesitz_frames: int | None
    paesse: int | None
    schuesse: int | None


class VisionTeamData(BaseModel):
    """Team-Ballbesitz und -Ereignisse plus die Ball-Abdeckung (AC-2).

    ``ball_abdeckung_anteil`` ist der einzige Qualitaets-Ausweis dieser Story
    (Story 8.5 traegt den Rest). ``hinweis`` ist der deutsche Absenz-Text aus
    8.3, wenn nie ein Ball erkannt wurde.
    """

    frames_verarbeitet: int | None
    frames_mit_ball: int | None
    frames_mit_ballbesitz: int | None
    ball_abdeckung_anteil: float | None
    schuesse_ohne_team: int | None
    teams: list[VisionTeamZeile]
    hinweis: str | None
    # Story 8.7: gesetzt, wenn fuer die Ball-Erkennung dieses Laufs keine
    # belegte Genauigkeit vorliegt. Dann sind ``ballbesitz_anteil``,
    # ``ballbesitz_frames``, ``paesse``, ``schuesse`` und ``schuesse_ohne_team``
    # null. Die Frame-Zaehler und ``ball_abdeckung_anteil`` bleiben: sie sind
    # der Beleg der Verweigerung, nicht die verweigerte Behauptung.
    ball_absenz: Absence | None = None


class VisionTeamSlot(BaseModel):
    """Team-Slot (Absence-Vertrag): genau eines von data/absence."""

    data: VisionTeamData | None = None
    absence: Absence | None = None

    @model_validator(mode="after")
    def _genau_eines(self) -> "VisionTeamSlot":
        if (self.data is None) == (self.absence is None):
            raise ValueError("VisionTeamSlot braucht genau eines von data/absence.")
        return self


class VisionPosition(BaseModel):
    """Eine Positions-Zeile aus calibration/positionen.parquet, kanonischer
    Pitch-Frame 105 x 68 m, Ursprung unten links (AR-14). ``klasse`` ist
    ``spieler`` oder ``ball``; die App projiziert nur, sie rechnet nichts um."""

    frame: int
    zeit_s: float | None
    track_id: int
    klasse: str
    team: str | None
    x_m: float | None
    y_m: float | None
    angriffsrichtung: str | None


class VisionPositionenData(BaseModel):
    positionen: list[VisionPosition]
    # Story 8.7: gesetzt, wenn fuer die Ball-Erkennung keine belegte Genauigkeit
    # vorliegt. Dann traegt ``positionen`` keine Zeile mit ``klasse == "ball"``,
    # das Replay kann strukturell keinen Ball-Marker zeigen (UX-DR13).
    ball_absenz: Absence | None = None


class VisionPositionenSlot(BaseModel):
    """Positionen-Slot (Absence-Vertrag): genau eines von data/absence."""

    data: VisionPositionenData | None = None
    absence: Absence | None = None

    @model_validator(mode="after")
    def _genau_eines(self) -> "VisionPositionenSlot":
        if (self.data is None) == (self.absence is None):
            raise ValueError("VisionPositionenSlot braucht genau eines von data/absence.")
        return self


class VisionGueteData(BaseModel):
    """Qualitaets-Kennzeichnung des Laufs aus quality/guete.json, bewertet gegen
    config.qualitaet (Story 8.5). Die Roh-Messwerte plus die im Backend
    gefaellte Degradations-Entscheidung; das Frontend rendert nur.

    ``null`` heisst unbekannt (AR-11): ein nicht gemessener Wert wird nie mit 0
    aufgefuellt und nie als degradiert markiert. guete ist team-unabhaengig und
    damit orthogonal zu einer Team-Korrektur.
    """

    track_abdeckung_gesamt: float | None
    reprojektionsfehler_meter: float | None
    track_abdeckung_degradiert: bool
    kalibrierung_degradiert: bool


class VisionGueteSlot(BaseModel):
    """Guete-Slot (Absence-Vertrag): genau eines von data/absence. Fehlt oder
    kaputt ist ``source_failed`` — die uebrigen Slots bleiben davon unberuehrt
    (kein 500)."""

    data: VisionGueteData | None = None
    absence: Absence | None = None

    @model_validator(mode="after")
    def _genau_eines(self) -> "VisionGueteSlot":
        if (self.data is None) == (self.absence is None):
            raise ValueError("VisionGueteSlot braucht genau eines von data/absence.")
        return self


class VisionErgebnisData(BaseModel):
    """Die drei Ergebnis-Panels plus Qualitaets-Kennzeichnung und Korrektur-Stand.

    Bei ``zustand != tracking_fertig`` tragen alle Slots ``not_covered``; die
    Detail-Seite zeigt dann den Lauf-Status statt der Panels.

    ``manuelle_korrektur`` ist true, wenn mindestens eine Team-Korrektur des
    aktuellen Laufs angewandt wurde. ``veraltete_korrekturen`` zaehlt die
    gespeicherten Korrekturen eines fruehen Laufs (anderes ``lauf_utc``), die
    nach einem Neu-Lauf nicht mehr anwendbar sind (AR-11) — sie werden nur
    vermerkt, nie angewandt.
    """

    zustand: VisionZustand
    kennzahlen: VisionKennzahlenSlot
    team: VisionTeamSlot
    positionen: VisionPositionenSlot
    guete: VisionGueteSlot
    manuelle_korrektur: bool = False
    veraltete_korrekturen: int = 0


class VisionErgebnisResponse(BaseModel):
    data: VisionErgebnisData
    meta: ResponseMeta


def _gb_text(bytes_: float) -> str:
    return f"{bytes_ / core_vision.BYTES_PRO_GB:.1f}".replace(".", ",")


def _minuten_text(minuten: float) -> str:
    """Ganze Minuten ohne Nachkommastelle, angebrochene mit einer."""
    if abs(minuten - round(minuten)) < 0.05:
        return str(int(round(minuten)))
    return f"{minuten:.1f}".replace(".", ",")


def _endung_aus_allowlist(dateiname: str | None, config: core_vision.VisionConfig) -> str:
    """Die gematchte Allowlist-Endung — nie die Eingabe selbst (E-6)."""
    if not dateiname or not str(dateiname).strip():
        raise _problem_422(
            "Die Anfrage trägt keinen Dateinamen. Bitte die Videodatei erneut auswählen."
        )
    klein = str(dateiname).lower()
    for erlaubt in config.formate:
        if klein.endswith(f".{erlaubt}"):
            return f".{erlaubt}"
    endung = Path(str(dateiname)).suffix or "(ohne Endung)"
    raise _problem_422(
        f"Format {endung} wird nicht unterstützt. "
        f"Erlaubt sind: {', '.join(config.formate)}."
    )


def _zu_gross_413(bytes_: int, ungefaehr: bool, config: core_vision.VisionConfig) -> HTTPException:
    gemessen = f"mehr als {_gb_text(bytes_)}" if ungefaehr else _gb_text(bytes_)
    return HTTPException(
        status_code=413,
        detail=(
            f"Die Datei ist {gemessen} GB groß, erlaubt "
            f"sind höchstens {_gb_text(config.max_groesse_bytes)} GB."
        ),
    )


def _freier_platz_bytes(pfad) -> int:
    try:
        return shutil.disk_usage(pfad).free
    except OSError:
        # Ohne Auskunft nicht blockieren: der Groessen-Cap beim Streaming
        # faengt den Ueberlauf ohnehin ab.
        return sys.maxsize


def _ffprobe_format_und_dauer(pfad: Path, config: core_vision.VisionConfig) -> tuple[str, float]:
    """Containerformat und Dauer via ffprobe (kein OpenCV im Serving, AD-6).

    Listen-Argumente plus ``--`` vor dem Pfad: ohne ``--`` liest ffprobe
    einen mit '-' beginnenden Pfad als Option (Argument-Injection auch ohne
    Shell). Der Pfad ist nach der Sanitisierung ohnehin harmlos.
    """
    werkzeug = shutil.which("ffprobe")
    if werkzeug is None:
        raise HTTPException(
            status_code=500,
            detail=(
                "Das Werkzeug ffprobe ist auf diesem System nicht installiert. "
                "Ohne ffprobe lassen sich Format und Länge des Videos nicht "
                "prüfen. Bitte ffmpeg installieren."
            ),
        )
    try:
        fertig = subprocess.run(  # noqa: S603 - Listen-Argumente, kein Shell
            [
                werkzeug,
                "-v",
                "error",
                "-show_entries",
                "format=duration,format_name",
                "-of",
                "json",
                "--",
                str(pfad),
            ],
            capture_output=True,
            timeout=config.ffprobe_timeout_s,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise FfprobeFehler(
            "Die Prüfung des Videos hat zu lange gedauert und wurde abgebrochen. "
            "Bitte eine kleinere Datei versuchen."
        ) from exc
    except OSError as exc:
        raise FfprobeFehler(f"Das Video lässt sich nicht prüfen: {exc}") from exc
    if fertig.returncode != 0:
        raise FfprobeFehler(
            "Die Datei lässt sich nicht als Video lesen. Bitte eine unbeschädigte "
            "Aufnahme in einem der erlaubten Formate hochladen."
        )
    try:
        daten = json.loads(fertig.stdout.decode("utf-8", errors="replace"))
        format_block = daten["format"]
        dauer = float(format_block["duration"])
        container = str(format_block["format_name"])
    except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        raise FfprobeFehler(
            "Das Video trägt keine lesbare Längenangabe. Bitte die Datei prüfen "
            "und erneut hochladen."
        ) from exc
    return container, dauer


def _ffprobe_video_geometrie(
    pfad: Path, config: core_vision.VisionConfig
) -> tuple[int, int, float] | None:
    """Breite, Hoehe und ``start_time`` des Videostroms (Story 8.12).

    Zweiter, rein lesender ffprobe-Aufruf neben ``_ffprobe_format_und_dauer``
    (die haengt am Upload und bleibt unangetastet): die Quellgeometrie steht
    nirgends persistiert, und ohne sie ist keine Box im Bild platzierbar.
    ``start_time`` traegt den Versatz einer leeren Edit-List, aus dem die
    Frame-Rechnung ``round((t - start_time) * fps)`` folgt. Dieselben
    Vorsichtsmassnahmen wie oben: Listen-Argumente plus ``--`` vor dem Pfad.

    ``None`` (statt Wurf) bei fehlendem Werkzeug, Zeitueberschreitung,
    Fehlerausgang, unlesbarer Ausgabe oder Bildmassen <= 0: dieser Lesepfad
    liefert eine typisierte Absenz und nie einen 500er (AR-7). Fehlt
    ``start_time``, ist das ebenfalls None und kein geratener Wert: ein
    geratener Versatz verschoebe jede Box.
    """
    werkzeug = shutil.which("ffprobe")
    if werkzeug is None:
        return None
    try:
        fertig = subprocess.run(  # noqa: S603 - Listen-Argumente, kein Shell
            [
                werkzeug,
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=width,height,start_time",
                "-of",
                "json",
                "--",
                str(pfad),
            ],
            capture_output=True,
            timeout=config.ffprobe_timeout_s,
            check=False,
        )
    except (subprocess.TimeoutExpired, OSError):
        return None
    if fertig.returncode != 0:
        return None
    try:
        strom = json.loads(fertig.stdout.decode("utf-8", errors="replace"))["streams"][0]
        breite = int(strom["width"])
        hoehe = int(strom["height"])
        start_time_s = float(strom["start_time"])
    except (json.JSONDecodeError, KeyError, IndexError, TypeError, ValueError):
        return None
    if breite <= 0 or hoehe <= 0 or not math.isfinite(start_time_s):
        return None
    return breite, hoehe, start_time_s


def _entferne_verzeichnis(verzeichnis: Path) -> None:
    try:
        shutil.rmtree(verzeichnis, ignore_errors=True)
    except OSError as exc:  # pragma: no cover - ignore_errors deckt den Normalfall
        log.warning("Analyse-Verzeichnis %s liess sich nicht raeumen: %s", verzeichnis, exc)


def _vision_store():
    try:
        return connect_for_api(get_data_dir())
    except (UserStoreError, ValueError, OSError) as exc:
        raise HTTPException(
            status_code=409, detail=f"Nutzer-Store nicht verfügbar: {exc}"
        ) from exc


def _analyse_data(
    analyse: CvAnalyse, *, phase: str | None = None, fortschritt: float | None = None
) -> VisionAnalyseData:
    befund: dict[str, Any] | None = None
    if analyse.befund_json:
        try:
            geladen = json.loads(analyse.befund_json)
            befund = geladen if isinstance(geladen, dict) else None
        except json.JSONDecodeError:
            befund = None  # kaputter Befund ist Absenz, kein 500 (AR-7)
    return VisionAnalyseData(
        analyse_id=analyse.analyse_id,
        dateiname=analyse.dateiname,
        groesse_bytes=analyse.groesse_bytes,
        dauer_s=analyse.dauer_s,
        container_format=analyse.container_format,
        zustand=analyse.zustand,
        preflight_job_id=analyse.preflight_job_id,
        tracking_job_id=analyse.tracking_job_id,
        befund=befund,
        grund=analyse.grund,
        phase=phase,
        fortschritt=fortschritt,
        angelegt_utc=analyse.angelegt_utc,
        geaendert_utc=analyse.geaendert_utc,
    )


def _lies_befund(data_dir, analyse_id: str) -> dict[str, Any] | None:
    try:
        roh = core_vision.befund_path(data_dir, analyse_id).read_text(encoding="utf-8")
        geladen = json.loads(roh)
    except (OSError, json.JSONDecodeError, core_vision.VisionConfigError):
        return None
    return geladen if isinstance(geladen, dict) else None


def _juenger_als_verwaist_schwelle(zeitpunkt_utc: str, config: core_jobs.JobsConfig) -> bool:
    """Liegt der Zeitpunkt innerhalb des Kaltstart-Fensters?

    Grosszuegig bemessen: der Job-Prozess importiert vom Repo unter /mnt/c
    (9p) und braucht mit OpenCV zweistellige Sekunden bis zum ersten
    status.json. Bei unlesbarem Zeitstempel gilt konservativ "jung", damit
    eine kaputte Zeitangabe nie einen laufenden Check abschiesst.
    """
    try:
        gesetzt = datetime.fromisoformat(zeitpunkt_utc)
    except (TypeError, ValueError):
        return True
    if gesetzt.tzinfo is None:
        gesetzt = gesetzt.replace(tzinfo=timezone.utc)
    alter = (datetime.now(timezone.utc) - gesetzt).total_seconds()
    return alter <= config.orphan_after_seconds + _JOB_START_TIMEOUT_S


def _tracking_artefakte_fehlen(data_dir, analyse_id: str) -> str | None:
    """Deutscher Grund, wenn ein succeeded-Lauf sein Ergebnis nicht hinterlegt hat.

    Story 8.1 legt manifest.json als leere Huelle ``{}`` an: eine reine
    Existenzpruefung wuerde einen Lauf durchwinken, der nichts geschrieben hat.
    Geprueft wird deshalb auf ein gefuelltes Manifest.
    """
    try:
        verzeichnis = core_vision.analyse_dir(data_dir, analyse_id)
    except core_vision.VisionConfigError:
        return "Die Analyse-ID ist unbrauchbar; die Artefakte des Laufs sind nicht auffindbar."
    # Story 8.3: der Voll-Lauf endet erst nach Kalibrierung, Kamerakompensation
    # und Kennzahlen-Aggregation. Jedes Pflicht-Artefakt bekommt seinen eigenen
    # deutschen Grund, damit die Liste nennt, welcher Schritt kein Ergebnis
    # hinterlegt hat, statt pauschal "keine Tracks".
    pflicht = (
        (
            core_vision.TRACKS_DIRNAME,
            core_vision.TRACKS_FILENAME,
            "keine Tracks",
        ),
        (
            core_vision.CALIBRATION_DIRNAME,
            core_vision.POSITIONEN_FILENAME,
            "keine kalibrierten Positionsdaten",
        ),
        (
            core_vision.METRICS_DIRNAME,
            core_vision.TRACK_KENNZAHLEN_FILENAME,
            "keine Track-Kennzahlen",
        ),
        (
            core_vision.METRICS_DIRNAME,
            core_vision.TEAM_KENNZAHLEN_FILENAME,
            "keine Team-Kennzahlen",
        ),
        (
            core_vision.QUALITY_DIRNAME,
            core_vision.GUETE_FILENAME,
            "keine Qualitaets-Kennzeichnung",
        ),
    )
    for unterordner, datei, was in pflicht:
        if not (verzeichnis / unterordner / datei).is_file():
            return (
                f"Der Voll-Lauf meldet Erfolg, hat aber {was} hinterlegt. "
                "Bitte den Lauf neu starten."
            )
    try:
        manifest = json.loads(
            (verzeichnis / core_vision.MANIFEST_FILENAME).read_text(encoding="utf-8")
        )
    except (OSError, json.JSONDecodeError):
        manifest = None
    if not isinstance(manifest, dict) or not manifest:
        return (
            "Der Voll-Lauf meldet Erfolg, hat aber kein lesbares Manifest hinterlegt. "
            "Bitte den Lauf neu starten."
        )
    return None


def _ziehe_tracking_nach(
    store, data_dir, config, analyse: CvAnalyse
) -> tuple[CvAnalyse, str | None, float | None]:
    """Gleicht einen laufenden Voll-Lauf gegen seinen Job ab (AC-2 bis AC-5).

    Gleiche Ehrlichkeitsregeln wie beim Preflight: kein Statuskanal heisst
    innerhalb des Kaltstart-Fensters "noch nichts", danach fehlgeschlagen mit
    deutschem Grund. Ein Abbruch ist abgebrochen, nicht fehlgeschlagen (AC-3),
    und ein fehlendes Artefakt trotz succeeded ist typisierte Absenz, nie 500
    (AR-7).
    """
    try:
        verzeichnis = core_jobs.job_dir(data_dir, analyse.tracking_job_id)
        status = _read_job_checked(verzeichnis, config)
    except core_jobs.JobStatusError:
        if _juenger_als_verwaist_schwelle(analyse.geaendert_utc, config):
            return analyse, None, None
        return (
            set_cv_analyse_zustand(
                store,
                analyse.analyse_id,
                CV_TRACKING_FEHLGESCHLAGEN,
                grund=(
                    "Der Voll-Lauf hat keinen lesbaren Status hinterlassen und läuft "
                    "nicht mehr. Bitte den Lauf neu starten."
                ),
            ),
            None,
            None,
        )
    if status.state not in core_jobs.TERMINAL_STATES:
        return analyse, status.phase, status.fortschritt
    if status.state == core_jobs.STATE_SUCCEEDED:
        fehlt = _tracking_artefakte_fehlen(data_dir, analyse.analyse_id)
        neuer_zustand = CV_TRACKING_FERTIG if fehlt is None else CV_TRACKING_FEHLGESCHLAGEN
        return (
            set_cv_analyse_zustand(store, analyse.analyse_id, neuer_zustand, grund=fehlt),
            None,
            None,
        )
    if status.state == core_jobs.STATE_CANCELLED:
        return (
            set_cv_analyse_zustand(
                store,
                analyse.analyse_id,
                CV_TRACKING_ABGEBROCHEN,
                grund=status.message or "Der Voll-Lauf wurde abgebrochen.",
            ),
            None,
            None,
        )
    # failed — auch die Verwaist-Ueberlagerung landet hier, ihr Grund steht
    # dann in status.message (AC-5).
    return (
        set_cv_analyse_zustand(
            store,
            analyse.analyse_id,
            CV_TRACKING_FEHLGESCHLAGEN,
            grund=(
                status.message or "Der Voll-Lauf ist ohne Angabe eines Grundes fehlgeschlagen."
            ),
        ),
        None,
        None,
    )


def _ziehe_zustand_nach(
    store, data_dir, config, analyse: CvAnalyse
) -> tuple[CvAnalyse, str | None, float | None]:
    """Gleicht eine laufende Analyse gegen ihren Job ab (AC-4 bis AC-6).

    Der Job schreibt nie in app.db (AR-6): die API liest Job-Status plus
    befund.json und pflegt die Zeile. Fehlt der Befund trotz succeeded, ist
    das typisierte Absenz mit deutschem Grund, nie ein 500 (AR-7).
    """
    if analyse.zustand == CV_TRACKING_LAEUFT and analyse.tracking_job_id:
        return _ziehe_tracking_nach(store, data_dir, config, analyse)
    if analyse.zustand != CV_PREFLIGHT_LAEUFT or not analyse.preflight_job_id:
        return analyse, None, None
    try:
        verzeichnis = core_jobs.job_dir(data_dir, analyse.preflight_job_id)
        status = _read_job_checked(verzeichnis, config)
    except core_jobs.JobStatusError:
        # Kein lesbarer Status: der Job ist noch nicht angelaufen (Kaltstart)
        # oder sein Verzeichnis wurde geraeumt. Solange die Zeile jung ist,
        # ist das kein Fehlerzustand. Danach greift der Zeit-Fallback: ohne
        # ihn bliebe die Zeile ewig auf "laeuft" stehen und waere wegen des
        # Neustart-Gates (nur aus preflight_fehlgeschlagen) auch nicht mehr
        # anstossbar — beide Haelften von AC-6 fielen aus.
        if _juenger_als_verwaist_schwelle(analyse.geaendert_utc, config):
            return analyse, None, None
        return (
            set_cv_analyse_zustand(
                store,
                analyse.analyse_id,
                CV_PREFLIGHT_FEHLGESCHLAGEN,
                grund=(
                    "Der Eignungs-Check hat keinen lesbaren Status hinterlassen "
                    "und läuft nicht mehr. Bitte den Check neu starten."
                ),
            ),
            None,
            None,
        )
    if status.state not in core_jobs.TERMINAL_STATES:
        return analyse, status.phase, None
    if status.state == core_jobs.STATE_SUCCEEDED:
        befund = _lies_befund(data_dir, analyse.analyse_id)
        if befund is None:
            return (
                set_cv_analyse_zustand(
                    store,
                    analyse.analyse_id,
                    CV_PREFLIGHT_FEHLGESCHLAGEN,
                    grund=(
                        "Der Eignungs-Check meldet Erfolg, hat aber keinen lesbaren "
                        "Befund hinterlassen. Bitte den Check neu starten."
                    ),
                ),
                None,
                None,
            )
        geeignet = bool(befund.get("geeignet"))
        return (
            set_cv_analyse_zustand(
                store,
                analyse.analyse_id,
                CV_PREFLIGHT_BESTANDEN if geeignet else CV_PREFLIGHT_WARNUNG,
                befund_json=json.dumps(befund, ensure_ascii=False),
            ),
            None,
            None,
        )
    grund = status.message or (
        "Der Eignungs-Check wurde abgebrochen."
        if status.state == core_jobs.STATE_CANCELLED
        else "Der Eignungs-Check ist ohne Angabe eines Grundes fehlgeschlagen."
    )
    return (
        set_cv_analyse_zustand(store, analyse.analyse_id, CV_PREFLIGHT_FEHLGESCHLAGEN, grund=grund),
        None,
        None,
    )


def _preflight_command(job_id: str, analyse_id: str) -> list[str]:
    return [
        sys.executable,
        "-m",
        "squadvector_pipeline.cli",
        "cv-preflight",
        "--job-id",
        job_id,
        "--analyse-id",
        analyse_id,
    ]


def _pruefe_vision_domaene_frei(data_dir, config, belegt_detail: str) -> None:
    """Single-Flight der Vision-Domaene, wirft 409 wenn belegt (AR-10).

    Eigene Funktion, damit ein Aufrufer den 409 holen kann, BEVOR er etwas
    Zerstoerendes tut. Der Voll-Lauf raeumt alte Tracks weg, und ein 409 danach
    haette den vorigen Lauf geloescht, obwohl die Zeile weiter 'fertig' zeigt.
    """
    _reap_spawned_jobs()
    owner = core_jobs.probe_lock_owner(data_dir, domain=core_jobs.LOCK_DOMAIN_VISION)
    # Zweite Haelfte des Single-Flight (Muster post_jobs_refresh): das Lock
    # existiert erst, wenn der Job-Prozess angelaufen ist. Ohne die
    # Kaltstart-Pruefung endet ein zweiter, schnell nachgeschobener Upload
    # erst am flock als failed statt hier sauber mit 409.
    if owner is not None or _active_job_id(data_dir, config, vision=True):
        raise HTTPException(status_code=409, detail=belegt_detail)


def _starte_vision_job(
    data_dir,
    config,
    *,
    job_type: str,
    kommando: Callable[[str], list[str]],
    bezeichnung: str,
    belegt_detail: str,
) -> str:
    """Detachter Job-Start nach dem Muster post_jobs_refresh (AD-6).

    Beide Vision-Jobs (Eignungs-Check und Voll-Lauf) teilen sich denselben
    Ablauf: Single-Flight ueber die Vision-Domaene inklusive Kaltstart-Fenster,
    Popen mit Log-Datei, kurzer Poll auf das erste status.json und ein echter
    Platzhalter-Status bei Timeout. Nur Kommando, Job-Typ und die deutschen
    Texte unterscheiden sich.

    Wirft HTTPException(409), wenn die Vision-Domaene belegt ist; das
    Aufraeumen der Zeile entscheidet der Aufrufer (der Upload behaelt sie,
    damit der Nutzer nicht erneut hochladen muss).
    """
    _pruefe_vision_domaene_frei(data_dir, config, belegt_detail)
    job_id = core_jobs.new_job_id()
    directory = core_jobs.job_dir(data_dir, job_id)
    try:
        directory.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Job-Verzeichnis {directory} lässt sich nicht anlegen: {exc}",
        ) from exc
    try:
        with open(directory / core_jobs.LOG_FILENAME, "a", encoding="utf-8") as log_handle:
            proc = subprocess.Popen(  # noqa: S603 - Listen-Argumente, validierte IDs
                kommando(job_id),
                start_new_session=True,
                stdout=log_handle,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
            )
    except OSError as exc:
        raise HTTPException(
            status_code=500,
            detail=f"{bezeichnung} lässt sich nicht starten: {exc}",
        ) from exc
    with _spawned_jobs_lock:
        _spawned_jobs.append(proc)

    # Kurz auf das erste status.json warten (Muster post_jobs_refresh): erst
    # mit einer lesbaren Marke findet ein Abbruch etwas vor, an dem er
    # ansetzen kann.
    deadline = time.monotonic() + _JOB_START_TIMEOUT_S
    while time.monotonic() < deadline:
        try:
            core_jobs.read_status(directory)
            return job_id
        except core_jobs.JobStatusError:
            time.sleep(0.05)
    # Timeout ohne status.json: kein Fehler, der Prozess laeuft weiter. Die
    # API hinterlegt einen synthetischen queued-Status, sonst faende ein
    # Loeschen im Kaltstart-Fenster keinen Status, kaeme still zurueck und
    # raeumte die Dateien unter dem laufenden Job weg (AC-7). PID und
    # Heartbeat sind echt, damit der Eintrag nicht sofort als verwaist gilt
    # und der Job-Prozess ihn mit seinem eigenen Status ueberschreibt.
    log.warning(
        "%s (Job %s): nach %.0fs noch kein status.json.",
        bezeichnung,
        job_id,
        _JOB_START_TIMEOUT_S,
    )
    jetzt = core_jobs.utc_now_iso()
    try:
        core_jobs.write_status(
            directory,
            core_jobs.JobStatus(
                job_id=job_id,
                job_type=job_type,
                state=core_jobs.STATE_QUEUED,
                phase="wartet",
                pid=proc.pid,
                heartbeat_utc=jetzt,
                started_at_utc=jetzt,
                finished_at_utc=None,
                message=(
                    "Start dauert laenger, Status folgt: der Prozess laeuft weiter "
                    "und meldet sich, sobald er seinen Status schreibt."
                ),
                cancel_requested=False,
                sources=[],
                fortschritt=None,
            ),
        )
    except OSError as exc:
        # Der Status-Kanal gehoert dem Job-Prozess: schlaegt das Schreiben
        # fehl, bleibt es beim Verhalten von vorher.
        log.warning(
            "%s (Job %s): Platzhalter-Status nicht schreibbar: %s", bezeichnung, job_id, exc
        )
    return job_id


def _starte_preflight(data_dir, config, analyse_id: str) -> str:
    return _starte_vision_job(
        data_dir,
        config,
        job_type="cv-preflight",
        kommando=lambda job_id: _preflight_command(job_id, analyse_id),
        bezeichnung="Der Eignungs-Check",
        belegt_detail=(
            "Ein anderer Vision-Lauf ist aktiv. Der Eignungs-Check lässt sich "
            "über 'Neu starten' erneut anstoßen."
        ),
    )


def _tracking_command(job_id: str, analyse_id: str, kandidat: str) -> list[str]:
    return [
        sys.executable,
        "-m",
        "squadvector_pipeline.cli",
        "cv-tracking",
        "--job-id",
        job_id,
        "--analyse-id",
        analyse_id,
        "--kandidat",
        kandidat,
    ]


_TRACKING_BELEGT_DETAIL = (
    "Ein anderer Vision-Lauf ist aktiv. Der Voll-Lauf lässt sich starten, sobald er beendet ist."
)


def _starte_tracking(data_dir, config, analyse_id: str, kandidat: str) -> str:
    return _starte_vision_job(
        data_dir,
        config,
        job_type="cv-tracking",
        kommando=lambda job_id: _tracking_command(job_id, analyse_id, kandidat),
        bezeichnung="Der Voll-Lauf",
        belegt_detail=_TRACKING_BELEGT_DETAIL,
    )


@app.post(
    "/api/vision/analyses",
    response_model=VisionAnalyseResponse,
    summary="Video hochladen und Pre-Flight-Eignungs-Check starten",
    responses=_PROBLEM_RESPONSES,
)
def post_vision_analyse(request: Request, datei: UploadFile) -> VisionAnalyseResponse:
    state = snapshot.get_state()
    data_dir = _jobs_data_dir()
    jobs_config = _jobs_config()
    config = _vision_config()

    # 1. Endung gegen die Allowlist — bevor ein einziges Byte geschrieben wird.
    endung = _endung_aus_allowlist(datei.filename, config)

    # 2. Angekuendigte Groesse: sie deckt den ganzen Multipart-Body ab und
    # liegt damit knapp ueber der Datei. Erst jenseits eines Chunks Spielraum
    # ablehnen, sonst kippt eine Datei exakt an der Grenze am Rahmen-Overhead.
    angekuendigt = request.headers.get("content-length")
    if angekuendigt and angekuendigt.isdigit():
        laenge = int(angekuendigt)
        if laenge > config.max_groesse_bytes + _VISION_CHUNK_BYTES:
            raise _zu_gross_413(laenge, False, config)

    # 3. Plattenplatz: nach dem Upload muss noch Luft bleiben (E-6). Auch im
    # Temp-Verzeichnis, denn dorthin spoolt Starlette den Datei-Teil und das
    # kann ein anderer Mount als data_dir sein.
    if (
        min(_freier_platz_bytes(data_dir), _freier_platz_bytes(tempfile.gettempdir()))
        < config.max_groesse_bytes + _VISION_RESERVE_BYTES
    ):
        raise HTTPException(
            status_code=507,
            detail="Auf dem Datenträger ist zu wenig Platz für einen Upload dieser Größe.",
        )

    analyse_id = core_vision.new_analyse_id()
    verzeichnis = core_vision.analyse_dir(data_dir, analyse_id)
    ziel = verzeichnis / core_vision.INPUT_DIRNAME / f"{core_vision.INPUT_STEM}{endung}"
    try:
        for name in core_vision.SUBDIRS:
            (verzeichnis / name).mkdir(parents=True, exist_ok=True)
        # manifest.json entsteht leer: Modelle, Lizenzen und Input-Hash
        # traegt Story 8.2 nach (AD-13).
        (verzeichnis / core_vision.MANIFEST_FILENAME).write_text("{}\n", encoding="utf-8")
        # 4. Streamen mit laufendem Byte-Zaehler: der 413 haelt eine zu grosse
        # Datei aus dem Analyse-Verzeichnis heraus. Frueher abbrechen kann er
        # nicht: Starlette hat den Multipart-Teil zu diesem Zeitpunkt schon
        # vollstaendig ins Temp-Verzeichnis gespoolt (spool_max_size 1 MiB).
        # Die Content-Length-Pruefung oben faengt normale Clients ab, ein
        # Client ohne oder mit gelogener Angabe spoolt weiterhin voll. Ein
        # echter Frueh-Abbruch braeuchte einen eigenen Multipart-Parser auf
        # request.stream(), lohnt sich erst, wenn das Temp-Verzeichnis in der
        # Praxis volllaeuft.
        geschrieben = 0
        with open(ziel, "wb") as ausgabe:
            while True:
                block = datei.file.read(_VISION_CHUNK_BYTES)
                if not block:
                    break
                geschrieben += len(block)
                if geschrieben > config.max_groesse_bytes:
                    # Die echte Groesse nennen, nicht den Zaehlerstand im
                    # Abbruchmoment: der liegt hoechstens einen Chunk ueber
                    # der Grenze und ergaebe zweimal dieselbe Zahl. AC-2
                    # verlangt den gemessenen Wert der Datei, damit der Scout
                    # abschaetzen kann, ob ein Zuschnitt reicht. Starlette
                    # spoolt den Part ohnehin vollstaendig, deshalb liegt
                    # `size` vor (Fallback auf den Zaehler, falls nicht).
                    raise _VideoZuGross(datei.size or geschrieben, datei.size is None)
                ausgabe.write(block)
    except _VideoZuGross as exc:
        _entferne_verzeichnis(verzeichnis)
        raise _zu_gross_413(exc.bytes_, exc.ungefaehr, config) from None
    except OSError as exc:
        _entferne_verzeichnis(verzeichnis)
        raise HTTPException(
            status_code=500, detail=f"Das Video lässt sich nicht speichern: {exc}"
        ) from exc

    # 5. Format und Laenge messen (ffprobe, kein OpenCV im Serving-Prozess).
    try:
        container, dauer_s = _ffprobe_format_und_dauer(ziel, config)
    except FfprobeFehler as exc:
        _entferne_verzeichnis(verzeichnis)
        raise _problem_422(str(exc)) from None
    except HTTPException:
        _entferne_verzeichnis(verzeichnis)
        raise
    container_teile = {t.strip().lower() for t in container.split(",") if t.strip()}
    if not container_teile & set(config.formate):
        _entferne_verzeichnis(verzeichnis)
        raise _problem_422(
            f"Format {container} wird nicht unterstützt. "
            f"Erlaubt sind: {', '.join(config.formate)}."
        )
    if dauer_s > config.max_laenge_s:
        _entferne_verzeichnis(verzeichnis)
        # Eine Nachkommastelle: auf ganze Minuten gerundet ergaebe eine
        # Ueberschreitung um Sekunden den widerspruechlichen Satz "ist 130
        # Minuten lang, erlaubt sind hoechstens 130 Minuten".
        raise _problem_422(
            f"Das Video ist {_minuten_text(dauer_s / 60)} Minuten lang, erlaubt sind "
            f"höchstens {_minuten_text(config.max_laenge_minuten)} Minuten."
        )

    # 6. Erst jetzt entsteht die Zeile, davor gibt es weder Eintrag noch Job
    # (AC-2). Die Zeile entsteht vor dem Job-Start (AR-7, E-7).
    store = _vision_store()
    try:
        analyse = insert_cv_analyse(
            store,
            analyse_id=analyse_id,
            dateiname=str(datei.filename),
            groesse_bytes=geschrieben,
            dauer_s=dauer_s,
            container_format=container,
        )
        try:
            job_id = _starte_preflight(data_dir, jobs_config, analyse_id)
        except HTTPException as exc:
            if exc.status_code == 409:
                # Vision-Lock belegt: Zeile und Video bleiben erhalten, der
                # Nutzer stoesst den Check spaeter ueber 'Neu starten' an.
                set_cv_analyse_zustand(
                    store,
                    analyse_id,
                    CV_PREFLIGHT_FEHLGESCHLAGEN,
                    grund=str(exc.detail),
                )
                raise
            # Prozess-Start selbst gescheitert: kein Analyse-Eintrag ohne Job.
            delete_cv_analyse(store, analyse_id)
            _entferne_verzeichnis(verzeichnis)
            raise
        analyse = set_cv_analyse_zustand(
            store, analyse_id, CV_PREFLIGHT_LAEUFT, preflight_job_id=job_id
        )
    except UserStoreError as exc:
        _entferne_verzeichnis(verzeichnis)
        raise HTTPException(
            status_code=409, detail=f"Nutzer-Store nicht beschreibbar: {exc}"
        ) from exc
    finally:
        store.close()
    return VisionAnalyseResponse(
        data=_analyse_data(analyse), meta=_vision_response_meta(state, config)
    )


@app.get(
    "/api/vision/analyses",
    response_model=VisionAnalysenListResponse,
    summary="Hochgeladene Video-Analysen mit ehrlichem Status",
    responses=_PROBLEM_RESPONSES,
)
def get_vision_analysen() -> VisionAnalysenListResponse:
    state = snapshot.get_state()
    data_dir = _jobs_data_dir()
    jobs_config = _jobs_config()
    config = _vision_config()
    _reap_spawned_jobs()
    store = _vision_store()
    try:
        zeilen = []
        for analyse in list_cv_analysen(store):
            aktuell, phase, fortschritt = _ziehe_zustand_nach(
                store, data_dir, jobs_config, analyse
            )
            zeilen.append(_analyse_data(aktuell, phase=phase, fortschritt=fortschritt))
    except UserStoreError as exc:
        raise HTTPException(status_code=409, detail=f"Nutzer-Store nicht lesbar: {exc}") from exc
    finally:
        store.close()
    return VisionAnalysenListResponse(
        data=VisionAnalysenListData(analysen=zeilen),
        meta=_vision_response_meta(state, config),
    )


def _analyse_oder_404(store, analyse_id: str) -> CvAnalyse:
    try:
        analyse = get_cv_analyse(store, analyse_id)
    except UserStoreError as exc:
        raise HTTPException(status_code=409, detail=f"Nutzer-Store nicht lesbar: {exc}") from exc
    if analyse is None:
        raise HTTPException(status_code=404, detail=f"Unbekannte Analyse '{analyse_id}'.")
    return analyse


@app.get(
    "/api/vision/analyses/{analyse_id}",
    response_model=VisionAnalyseResponse,
    summary="Eine Video-Analyse mit Befund und Status",
    responses=_PROBLEM_RESPONSES,
)
def get_vision_analyse(analyse_id: str) -> VisionAnalyseResponse:
    state = snapshot.get_state()
    data_dir = _jobs_data_dir()
    jobs_config = _jobs_config()
    config = _vision_config()
    _reap_spawned_jobs()
    store = _vision_store()
    try:
        analyse = _analyse_oder_404(store, analyse_id)
        analyse, phase, fortschritt = _ziehe_zustand_nach(store, data_dir, jobs_config, analyse)
    except UserStoreError as exc:
        raise HTTPException(status_code=409, detail=f"Nutzer-Store nicht lesbar: {exc}") from exc
    finally:
        store.close()
    return VisionAnalyseResponse(
        data=_analyse_data(analyse, phase=phase, fortschritt=fortschritt),
        meta=_vision_response_meta(state, config),
    )


# --- Ergebnisansicht lesen (Story 8.4) --------------------------------------
#
# Spaltenvertraege der 8.3-Parquet-Artefakte, hier gespiegelt: die API darf
# das Pipeline-Modul nicht importieren (AD-6), die Spaltennamen sind Teil des
# Artefakt-Kontrakts aus Story 8.3.
_TRACK_KENNZAHLEN_SPALTEN = (
    "track_id",
    "klasse",
    "team",
    "positionen",
    "distanz_m",
    "geschwindigkeit_schnitt_m_s",
    "geschwindigkeit_spitze_m_s",
    "sprints",
    "verworfene_schritte",
    "abdeckung",
)
_POSITIONEN_SPALTEN = (
    "frame",
    "zeit_s",
    "track_id",
    "klasse",
    "team",
    "x_m",
    "y_m",
    "angriffsrichtung",
)
# Spalten von tracks/tracks.parquet, Boxen in Quellpixeln des Videos (Story
# 8.12). Spiegelt TRACKS_SPALTEN der Pipeline; die API importiert
# squadvector_pipeline nicht (AD-6), deshalb steht die Liste hier ein zweites
# Mal, wie _POSITIONEN_SPALTEN. Sie ist zugleich der Schema-Guard von
# _lies_parquet: fehlt eine Spalte, ist die Datei schema-fremd.
_TRACKS_SPALTEN = (
    "frame",
    "zeit_s",
    "track_id",
    "klasse",
    "team",
    "bbox_x",
    "bbox_y",
    "bbox_w",
    "bbox_h",
    "konfidenz",
)

_ERGEBNIS_NICHT_FERTIG_TEXT = (
    "Der Voll-Lauf ist noch nicht abgeschlossen. Kennzahlen, Ballbesitz und "
    "Positionen liegen erst nach einem fertigen Lauf vor."
)
_KENNZAHLEN_QUELLE_KAPUTT = (
    "Die Track-Kennzahlen sind nicht lesbar: die Datei fehlt oder ist beschädigt."
)
_TEAM_QUELLE_KAPUTT = (
    "Die Team-Kennzahlen sind nicht lesbar: die Datei fehlt oder ist beschädigt."
)
_POSITIONEN_QUELLE_KAPUTT = (
    "Die Positionsdaten sind nicht lesbar: die Datei fehlt oder ist beschädigt."
)
_GUETE_QUELLE_KAPUTT = (
    "Die Qualitäts-Kennzeichnung ist nicht lesbar: die Datei fehlt oder ist beschädigt."
)


def _lies_parquet(
    pfad: Path, spalten: tuple[str, ...], *, bedingung: str | None = None
) -> list[dict[str, Any]] | None:
    """Die genannten Spalten eines Parquet-Artefakts als Zeilen-Dicts.

    None (statt Wurf) bei fehlender, unlesbarer oder schema-fremder Datei — der
    Aufrufer macht daraus eine typisierte Absenz (AR-7), nie einen 500er.
    Frische In-Memory-Verbindung je Aufruf, weil FastAPI die Endpoints im
    Threadpool faehrt und die duckdb-Default-Verbindung nicht geteilt wird.

    ``bedingung`` ist ein optionaler SQL-Filter, der VOR der Projektion greift:
    ein Fenster-Abruf liest damit nur seinen Ausschnitt statt der ganzen Datei
    (Story 8.12). Ohne Angabe bleibt der Vollabruf unveraendert.
    """
    con = duckdb.connect()
    try:
        rel = con.read_parquet(str(pfad))
        if not set(spalten).issubset(set(rel.columns)):
            return None
        if bedingung is not None:
            rel = rel.filter(bedingung)
        zeilen = rel.project(", ".join(spalten)).fetchall()
    except (duckdb.Error, OSError, ValueError):
        return None
    finally:
        con.close()
    return [dict(zip(spalten, zeile)) for zeile in zeilen]


def _zaehle_parquet(pfad: Path, spalten: tuple[str, ...]) -> int | None:
    """Zeilenzahl eines Parquet-Artefakts, ohne es zu materialisieren.

    Gleicher Schema-Guard und dieselbe None-Semantik wie ``_lies_parquet``: der
    Aufrufer macht aus None eine typisierte Absenz (AR-7). Getrennt davon, weil
    eine Auslieferungsgrenze, die erst nach dem Materialisieren greift, genau
    die Kosten bezahlt, die sie verhindern soll: fuer eine Million Zeilen
    derselben Datei gemessen 2,891 s Materialisieren gegen 0,016 s Zaehlen
    (schlechtester von fuenf Laeufen, Block ``zaehlung_gegen_lesen`` in
    implementation-artifacts/positionen-auslieferung.json, reproduzierbar ueber
    ``positionen_auslieferung.py ... --zaehlung``).
    """
    con = duckdb.connect()
    try:
        rel = con.read_parquet(str(pfad))
        if not set(spalten).issubset(set(rel.columns)):
            return None
        return rel.count("*").fetchone()[0]
    except (duckdb.Error, OSError, ValueError, TypeError):
        return None
    finally:
        con.close()


def _track_degradiert(abdeckung: Any, config: core_vision.VisionConfig) -> bool:
    """Track-Abdeckung dieser Zeile unter der Schwelle? null ist nie degradiert."""
    return (
        isinstance(abdeckung, (int, float))
        and not isinstance(abdeckung, bool)
        and abdeckung < config.qualitaet.track_abdeckung_min
    )


def _track_kennzahlen_absenz(
    abdeckung: Any, config: core_vision.VisionConfig
) -> Absence:
    """Deutscher Erklaertext der Verweigerung, aus dem Config-Stand gebaut.

    Nennt gemessene Abdeckung und Schwelle in Prozent und die vier betroffenen
    Kennzahlen im Klartext, nie einen Code (AR-11, UX-DR15)."""
    return Absence(
        code="below_threshold",
        erklaerung=(
            # Schreibweise wie die Prozentzahlen der Oberflaeche: Zahl, Leerzeichen,
            # Zeichen. f"{x:.0%}" haengt das Zeichen ohne Leerzeichen an.
            # Abgerundet, nicht kaufmaennisch: 0,8451 rundete sonst auf 85 und der
            # Satz widerlegte seine eigene Verweigerung ("nur in 85 %, belastbar ab
            # 85 %"). Abgerundet liegt der genannte Wert immer echt unter der
            # Schwelle. Das Epsilon faengt 0,29 * 100 = 28,999... ab.
            f"Dieses Fragment ist nur in {math.floor(abdeckung * 100 + 1e-9):.0f} % der verarbeiteten "
            f"Frames verfolgt, belastbar ab "
            f"{config.qualitaet.track_abdeckung_min * 100:.0f} %. "
            "Distanz, Durchschnitts- und Spitzengeschwindigkeit sowie Sprints "
            "wären darunter geraten und werden deshalb nicht als Zahl "
            "ausgeliefert."
        ),
    )


def _lies_track_kennzahlen(
    verzeichnis: Path, config: core_vision.VisionConfig
) -> VisionKennzahlenSlot:
    pfad = verzeichnis / core_vision.METRICS_DIRNAME / core_vision.TRACK_KENNZAHLEN_FILENAME
    zeilen = _lies_parquet(pfad, _TRACK_KENNZAHLEN_SPALTEN)
    if zeilen is None:
        return VisionKennzahlenSlot(
            absence=Absence(code="source_failed", erklaerung=_KENNZAHLEN_QUELLE_KAPUTT)
        )
    try:
        tracks = []
        for zeile in zeilen:
            degradiert = _track_degradiert(zeile.get("abdeckung"), config)
            if degradiert:
                # Verweigert heisst verweigert (Story 8.7): die vier Kennzahlen
                # werden null UND tragen ihre Absenz. Ein naiver Leser darf keine
                # alte Zahl mehr sehen, nie 0, nie Interpolation (AR-11).
                zeile = {
                    **zeile,
                    "distanz_m": None,
                    "geschwindigkeit_schnitt_m_s": None,
                    "geschwindigkeit_spitze_m_s": None,
                    "sprints": None,
                }
            tracks.append(
                VisionTrackKennzahl(
                    **zeile,
                    abdeckung_degradiert=degradiert,
                    kennzahlen_absenz=(
                        _track_kennzahlen_absenz(zeile.get("abdeckung"), config)
                        if degradiert
                        else None
                    ),
                )
            )
    except ValidationError:
        return VisionKennzahlenSlot(
            absence=Absence(code="source_failed", erklaerung=_KENNZAHLEN_QUELLE_KAPUTT)
        )
    return VisionKennzahlenSlot(data=VisionKennzahlenData(tracks=tracks))


def _ball_unbelegt(config: core_vision.VisionConfig) -> bool:
    """Liegt fuer die Ball-Erkennung keine belegte Genauigkeit vor (Story 8.7)?

    Die Verweigerung haengt an ``None`` (unbelegt), nicht an einem Precision-
    Boden: einen Boden ohne Messung zu erfinden waere genau die Scheinpraezision,
    die diese Story entfernt."""
    return config.heuristik_guete.ball_praezision is None


def _ball_absenz() -> Absence:
    return Absence(
        code="below_threshold",
        erklaerung=(
            "Für die Ball-Erkennung dieses Laufs liegt keine belegte Genauigkeit "
            "vor. Ballbesitz, Pässe und Schüsse zählen erkannte Bälle und wären "
            "ohne diesen Beleg geraten, sie werden deshalb nicht als Zahl "
            "ausgeliefert."
        ),
    )


def _filtere_ball(
    zeilen: list[dict[str, Any]], config: core_vision.VisionConfig
) -> tuple[list[dict[str, Any]], bool]:
    """Ohne belegte Ball-Genauigkeit fallen die Ball-Zeilen weg (Story 8.7).

    Fehlt die Zeile, kann die Ansicht strukturell keinen Ball-Marker und keine
    Ball-Box bauen, statt sich auf eine Frontend-Abschaltung zu verlassen
    (UX-DR13). Der zweite Rueckgabewert sagt, ob wirklich etwas entfernt wurde:
    nur dann traegt die Antwort ``ball_absenz``. Sonst erklaerte die Ansicht
    jeden leeren Slot mit der Ball-Verweigerung, auch wenn der Lauf nie eine
    Ball-Zeile erzeugt hat.

    Positionen und Overlay lesen dieselbe Regel aus dieser einen Funktion
    (FR-42, FR-43).
    """
    if not _ball_unbelegt(config):
        return zeilen, False
    gefiltert = [z for z in zeilen if z.get("klasse") != "ball"]
    return gefiltert, len(gefiltert) != len(zeilen)


def _team_slot_aus_roh(roh: Any, config: core_vision.VisionConfig) -> VisionTeamSlot:
    """Baut den Team-Slot aus dem team_kennzahlen-Dict — dieselbe Form, ob aus
    team_kennzahlen.json gelesen oder bei einer Korrektur neu gerechnet.

    Beide Wege laufen hier durch, deshalb faellt die Ball-Verweigerung (Story
    8.7) auch hier: ohne belegte Ball-Genauigkeit werden Ballbesitz, Paesse und
    Schuesse null und der Slot traegt ``ball_absenz``. Die Frame-Zaehler, die
    Ball-Abdeckung und der Hinweis bleiben, sie sind der Beleg."""
    if not isinstance(roh, dict):
        return VisionTeamSlot(
            absence=Absence(code="source_failed", erklaerung=_TEAM_QUELLE_KAPUTT)
        )
    verweigert = _ball_unbelegt(config)
    try:
        teams = [
            VisionTeamZeile(
                team=str(zeile["team"]),
                ballbesitz_anteil=None if verweigert else zeile.get("ballbesitz_anteil"),
                ballbesitz_frames=None if verweigert else zeile.get("ballbesitz_frames"),
                paesse=None if verweigert else zeile.get("paesse"),
                schuesse=None if verweigert else zeile.get("schuesse"),
            )
            for zeile in roh.get("teams", [])
        ]
        data = VisionTeamData(
            frames_verarbeitet=roh.get("frames_verarbeitet"),
            frames_mit_ball=roh.get("frames_mit_ball"),
            frames_mit_ballbesitz=roh.get("frames_mit_ballbesitz"),
            ball_abdeckung_anteil=roh.get("ball_abdeckung_anteil"),
            schuesse_ohne_team=None if verweigert else roh.get("schuesse_ohne_team"),
            teams=teams,
            hinweis=roh.get("hinweis"),
            ball_absenz=_ball_absenz() if verweigert else None,
        )
    except (ValidationError, KeyError, TypeError):
        return VisionTeamSlot(
            absence=Absence(code="source_failed", erklaerung=_TEAM_QUELLE_KAPUTT)
        )
    return VisionTeamSlot(data=data)


def _lies_team_kennzahlen(
    verzeichnis: Path, config: core_vision.VisionConfig
) -> VisionTeamSlot:
    pfad = verzeichnis / core_vision.METRICS_DIRNAME / core_vision.TEAM_KENNZAHLEN_FILENAME
    try:
        roh = json.loads(pfad.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError):
        return VisionTeamSlot(
            absence=Absence(code="source_failed", erklaerung=_TEAM_QUELLE_KAPUTT)
        )
    return _team_slot_aus_roh(roh, config)


def _tausenderpunkte(zahl: int) -> str:
    """Deutsche Tausenderpunkte: 50000 liest sich als 50.000."""
    return f"{zahl:,}".replace(",", ".")


def _positionen_grenze_absenz(zeilen: int, config: core_vision.VisionConfig) -> Absence:
    """Deutscher Erklaertext der Auslieferungsgrenze, aus dem Config-Stand gebaut.

    Nennt die gemessene Zeilenzahl und die Grenze im Klartext, nie einen Code
    (AR-11, UX-DR15), im Muster von ``_track_kennzahlen_absenz``. Der Satz zur
    2D-Ansicht steht dabei: sie holt ihre Positionen ueber den gefensterten
    Endpunkt und bleibt bedienbar, waehrend die Heatmaps hier leer bleiben."""
    return Absence(
        code="below_threshold",
        erklaerung=(
            f"Dieser Lauf trägt {_tausenderpunkte(zeilen)} Positions-Zeilen, "
            f"ausgeliefert werden höchstens "
            f"{_tausenderpunkte(config.auslieferung.positionen_max_zeilen)}. "
            "Die Heatmaps brauchen den ganzen Lauf und werden deshalb nicht "
            "ausgedünnt, sondern hier nicht ausgeliefert. Die 2D-Matchansicht "
            "ist davon nicht betroffen, sie holt ihre Positionen je Zeitfenster."
        ),
    )


def _lies_positionen(
    verzeichnis: Path, config: core_vision.VisionConfig
) -> VisionPositionenSlot:
    pfad = verzeichnis / core_vision.CALIBRATION_DIRNAME / core_vision.POSITIONEN_FILENAME
    # Gemessene Auslieferungsgrenze (Story 8.13). Die Zeilenzahl kommt aus einer
    # Zaehlung VOR dem Lesen: eine Grenze, die erst am materialisierten Ergebnis
    # greift, kostet genau die Server-Zeit, die sie deckeln soll. Gezaehlt wird
    # die Zeilenzahl des Artefakts und nicht die nach der Ball-Filterung: die
    # Messung hinter der Grenze lief auf reinen Spieler-Zeilen, also auf dem
    # Fall, in dem jede gelesene Zeile auch ausgeliefert wird. Verweigert wird
    # vollstaendig, nie ausgeduennt: eine Heatmap ueber ausgeduennten Positionen
    # waere eine andere Heatmap.
    anzahl = _zaehle_parquet(pfad, _POSITIONEN_SPALTEN)
    if anzahl is None:
        return VisionPositionenSlot(
            absence=Absence(code="source_failed", erklaerung=_POSITIONEN_QUELLE_KAPUTT)
        )
    if anzahl > config.auslieferung.positionen_max_zeilen:
        return VisionPositionenSlot(absence=_positionen_grenze_absenz(anzahl, config))
    zeilen = _lies_parquet(pfad, _POSITIONEN_SPALTEN)
    if zeilen is None:
        return VisionPositionenSlot(
            absence=Absence(code="source_failed", erklaerung=_POSITIONEN_QUELLE_KAPUTT)
        )
    zeilen, verweigert = _filtere_ball(zeilen, config)
    try:
        positionen = [VisionPosition(**zeile) for zeile in zeilen]
    except ValidationError:
        return VisionPositionenSlot(
            absence=Absence(code="source_failed", erklaerung=_POSITIONEN_QUELLE_KAPUTT)
        )
    return VisionPositionenSlot(
        data=VisionPositionenData(
            positionen=positionen,
            ball_absenz=_ball_absenz() if verweigert else None,
        )
    )


def _lies_guete(verzeichnis: Path, config: core_vision.VisionConfig) -> VisionGueteSlot:
    """quality/guete.json gegen config.qualitaet bewerten (Story 8.5).

    Die Degradations-Entscheidung faellt hier im Backend: Track-Abdeckung unter
    ``track_abdeckung_min`` bzw. Reprojektionsfehler ueber
    ``reprojektionsfehler_max_meter``. Fehlt oder kaputt → ``source_failed``,
    die uebrigen Slots bleiben ``data`` (kein 500). null-Messwerte sind nie
    degradiert (unbekannt, nicht schlecht, AR-11)."""
    pfad = verzeichnis / core_vision.QUALITY_DIRNAME / core_vision.GUETE_FILENAME
    try:
        roh = json.loads(pfad.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError):
        return VisionGueteSlot(
            absence=Absence(code="source_failed", erklaerung=_GUETE_QUELLE_KAPUTT)
        )
    if not isinstance(roh, dict):
        return VisionGueteSlot(
            absence=Absence(code="source_failed", erklaerung=_GUETE_QUELLE_KAPUTT)
        )
    abdeckung = _als_zahl_oder_none(roh.get("track_abdeckung_gesamt"))
    reproj = _als_zahl_oder_none(roh.get("reprojektionsfehler_meter"))
    return VisionGueteSlot(
        data=VisionGueteData(
            track_abdeckung_gesamt=abdeckung,
            reprojektionsfehler_meter=reproj,
            track_abdeckung_degradiert=(
                abdeckung is not None and abdeckung < config.qualitaet.track_abdeckung_min
            ),
            # Der Reprojektionsfehler ist ein IN-SAMPLE-Residuum ueber genau die
            # Korrespondenzen, die den Fit erzeugt haben. Er beschreibt die
            # Passung des Fits, nicht die Genauigkeit der Projektion, und kann
            # beliebig klein sein, ohne dass die Abbildung stimmt: derselbe
            # Fit-Typ liegt out-of-sample bei 13,47 m gegen 11.880 unabhaengige
            # Punkte (implementation-artifacts/befunde-kalibrierung-out-of-
            # sample-2026-07-28.md, bestaetigt in befund-linien-fit-lokalisiert-
            # 2026-08-02.md). Er darf die Kalibrierung deshalb nur zusaetzlich
            # verwerfen und sie nie freigeben (jener Befund, Abschnitt 8,
            # Schritt 2).
            # AR-11 bleibt gewahrt: ein null-Messwert wird nicht als schlecht
            # gelesen. Degradiert ist ein Lauf ohne unabhaengigen Beleg, weil
            # ueber die Genauigkeit der Projektion nichts belegt IST, und das
            # ist etwas anderes als ein schlechter Messwert.
            kalibrierung_degradiert=(
                not _kalibrierung_unabhaengig_belegt(verzeichnis)
                or (
                    reproj is not None
                    and reproj > config.qualitaet.reprojektionsfehler_max_meter
                )
            ),
        )
    )


def _kalibrierung_unabhaengig_belegt(verzeichnis: Path) -> bool:
    """Traegt die Kalibrierung einen Fehler gegen NICHT selbst gefittete Punkte?

    Heute schreibt keine Pipeline diesen Wert, die Funktion liefert also
    durchgehend False und jede Kalibrierung gilt als eingeschraenkt belastbar.
    Das ist die ehrliche Vorbelegung und keine Uebergangsloesung: solange nur
    ein In-Sample-Residuum vorliegt, ist ueber die Genauigkeit der Projektion
    nichts belegt.

    Die Funktion ist die eine Stelle, an der eine kreuzvalidierte oder gegen
    Ground Truth gemessene Kalibrierung die Freigabe zurueckbekommt, ohne dass
    die Regel dafuer wandert.
    """
    pfad = verzeichnis / core_vision.CALIBRATION_DIRNAME / core_vision.KALIBRIERUNG_FILENAME
    try:
        roh = json.loads(pfad.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError):
        return False
    if not isinstance(roh, dict):
        return False
    return _als_zahl_oder_none(roh.get("reprojektionsfehler_out_of_sample_meter")) is not None


def _als_zahl_oder_none(wert: Any) -> float | None:
    # NaN/Infinity (json.loads akzeptiert diese Tokens) sind kein bekannter
    # Messwert: als null behandeln. Sonst leckt ein ungueltiges JSON-Token in die
    # Response und der Client-JSON-Parser bricht, und die Degradations-Schwelle
    # vergliche gegen NaN (immer False).
    if isinstance(wert, (int, float)) and not isinstance(wert, bool) and math.isfinite(wert):
        return float(wert)
    return None


def _lies_lauf_utc(verzeichnis: Path) -> str | None:
    """``manifest.lauf_utc`` des aktuellen Laufs; None bei fehlendem/leerem
    Manifest. Die Korrektur bindet daran: ein Neu-Lauf vergibt ein neues
    lauf_utc und macht Alt-Korrekturen unanwendbar (AR-11)."""
    try:
        roh = json.loads(
            (verzeichnis / core_vision.MANIFEST_FILENAME).read_text(encoding="utf-8")
        )
    except (OSError, json.JSONDecodeError, ValueError):
        return None
    wert = roh.get("lauf_utc") if isinstance(roh, dict) else None
    return wert if isinstance(wert, str) and wert.strip() else None


def _lies_frames_verarbeitet(verzeichnis: Path) -> int:
    """``frames_verarbeitet`` des Laufs — Basis der Re-Aggregation.

    Primaer aus metrics/team_kennzahlen.json (autoritativ, team-unabhaengig, fuer
    einen fertigen Lauf garantiert vorhanden), Fallback tracks/lauf.json. So
    bleibt ``ball_abdeckung_anteil`` unter einer Team-Korrektur unveraendert,
    statt bei fehlender lauf.json still auf 0/null zu kippen. Ein float-Wert
    (z. B. 4.0) zaehlt ebenso, fehlt der Wert ueberall, ist er 0."""
    for pfad in (
        verzeichnis / core_vision.METRICS_DIRNAME / core_vision.TEAM_KENNZAHLEN_FILENAME,
        verzeichnis / core_vision.TRACKS_DIRNAME / core_vision.LAUF_FILENAME,
    ):
        try:
            roh = json.loads(pfad.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, ValueError):
            continue
        wert = roh.get("frames_verarbeitet") if isinstance(roh, dict) else None
        if isinstance(wert, (int, float)) and not isinstance(wert, bool) and math.isfinite(wert):
            return int(wert)
    return 0


# Grenzen einer plausiblen Bildrate fuer Spielaufnahmen. Nach oben faengt der
# Wert die Zeitbasis eines kaputten Containers ab (90000 liegt weit darueber);
# eine echte Hochgeschwindigkeitsaufnahme laege ebenfalls darueber, die ist
# aber kein Material dieser Pipeline. Nach unten faengt er denselben Fehler in
# die andere Richtung ab: unter einem Bild je Sekunde ist keine Bewegung mehr
# abgetastet, und das Halte-Fenster fiele auf null Frames.
_MAX_PLAUSIBLE_FPS = 240.0
_MIN_PLAUSIBLE_FPS = 1.0


def _lies_lauf_fps(verzeichnis: Path) -> float | None:
    """``fps`` des Laufs aus tracks/lauf.json; None ohne brauchbaren Wert.

    Die Bildrate, mit der das Track-Artefakt geschrieben wurde, ist die Zahl,
    die Videozeit und Frame verbindet. Ein zweiter ffprobe-Wert waere eine
    zweite Quelle derselben Zahl (AR-13). Der Schreiber setzt sie auf null,
    wenn keine gelesen werden konnte, dann fehlt sie hier ebenso, und der
    Aufrufer macht daraus eine typisierte Absenz statt einer geratenen Rate.

    Beide Grenzen fangen den kaputten Container ab: ``cv2.CAP_PROP_FPS`` gibt
    dort schon mal die Zeitbasis statt der Bildrate zurueck (etwa 90000), und
    aus einer solchen Zahl entstuende ein Abruf-Fenster von Millionen Frames,
    also genau der Vollabruf, den das Fenster verhindert. Unterhalb von einem
    Bild je Sekunde kippt dieselbe Rechnung in die Gegenrichtung: das
    Halte-Fenster wird auf null Frames gerundet und die Ueberbrueckung, die
    diese Story begruendet, faende still nicht mehr statt."""
    try:
        roh = json.loads(
            (
                verzeichnis / core_vision.TRACKS_DIRNAME / core_vision.LAUF_FILENAME
            ).read_text(encoding="utf-8")
        )
    except (OSError, json.JSONDecodeError, ValueError):
        return None
    wert = roh.get("fps") if isinstance(roh, dict) else None
    if (
        isinstance(wert, (int, float))
        and not isinstance(wert, bool)
        and math.isfinite(wert)
        and _MIN_PLAUSIBLE_FPS <= wert <= _MAX_PLAUSIBLE_FPS
    ):
        return float(wert)
    return None


def _track_ids_im_lauf(verzeichnis: Path) -> set[int] | None:
    """Korrigierbare Track-IDs aus track_kennzahlen.parquet; None bei unlesbarer
    Datei. Nur Spieler-Tracks: der Ball-Track hat kein Team, eine Korrektur
    darauf ist sinnlos und wuerde nur eine Schein-Kennzeichnung erzeugen
    (Story 8.5)."""
    pfad = verzeichnis / core_vision.METRICS_DIRNAME / core_vision.TRACK_KENNZAHLEN_FILENAME
    zeilen = _lies_parquet(pfad, ("track_id", "klasse"))
    if zeilen is None:
        return None
    ids: set[int] = set()
    for z in zeilen:
        tid = z.get("track_id")
        # Ein Spieler-Track mit null/nicht-numerischer track_id (kaputtes Artefakt)
        # darf keinen int(None)-500 werfen: der Endpoint verspricht 409/422 (AR-7).
        if (
            z.get("klasse") == "spieler"
            and isinstance(tid, (int, float))
            and not isinstance(tid, bool)
            and math.isfinite(tid)
        ):
            ids.add(int(tid))
    return ids


def _wende_team_korrektur_an(
    verzeichnis: Path,
    config: core_vision.VisionConfig,
    override: dict[int, str],
    kennzahlen: VisionKennzahlenSlot,
    team: VisionTeamSlot,
    positionen: VisionPositionenSlot,
) -> tuple[VisionKennzahlenSlot, VisionTeamSlot, VisionPositionenSlot, bool]:
    """In-memory-Re-Aggregation einer Team-Korrektur (Story 8.5, AR-7).

    Die Team-Spalte im Track-Slot und in den Positionen wird per
    ``{track_id -> team}``-Map ueberlagert, ``team_kennzahlen`` aus den
    ueberlagerten Positionen neu gerechnet. Kein Roh-Artefakt wird geschrieben.
    Spieler-Metriken (Distanz/Geschwindigkeit/Sprints) haengen nur an x/y/t und
    bleiben bit-identisch. Rueckgabe zusaetzlich, ob tatsaechlich etwas
    ueberlagert wurde (``manuelle_korrektur``).

    ``manuelle_korrektur`` folgt allein der Team-Neu-Aggregation: nur wenn
    ``team_kennzahlen`` tatsaechlich neu gerechnet wurde, trifft der
    TeamPanel-Vermerk auf korrigierte Zahlen. Das Label je Track traegt seinen
    eigenen ``manuell_korrigiert``-Flag, unabhaengig davon. So entsteht kein
    Vermerk auf unveraenderten Roh-Zahlen, falls die Positionen mal unlesbar
    sind (kennzahlen intakt, Re-Aggregation faellt aus)."""
    if kennzahlen.data is not None:
        neue_tracks = [
            t.model_copy(update={"team": override[t.track_id], "manuell_korrigiert": True})
            if t.track_id in override
            else t
            for t in kennzahlen.data.tracks
        ]
        kennzahlen = VisionKennzahlenSlot(data=VisionKennzahlenData(tracks=neue_tracks))

    if positionen.data is not None:
        # Nur die Team-Spalte wird ueberlagert. ``angriffsrichtung`` ist
        # team-abgeleitet und bleibt lauf-original; sie treibt heute keine
        # Kennzahl und keinen Team-Heatmap-/Replay-Consumer (die keyen auf team).
        neue_pos = [
            p.model_copy(update={"team": override[p.track_id]})
            if p.track_id in override
            else p
            for p in positionen.data.positionen
        ]
        # ``ball_absenz`` wandert mit: sonst verliert das Replay nach einer
        # Korrektur seine Erklaerung, warum kein Ball zu sehen ist (Story 8.7).
        positionen = VisionPositionenSlot(
            data=VisionPositionenData(
                positionen=neue_pos,
                ball_absenz=positionen.data.ball_absenz,
            )
        )

    neu = _rechne_team_kennzahlen_neu(verzeichnis, config, override)
    manuelle = neu is not None
    if manuelle:
        team = neu
    return kennzahlen, team, positionen, manuelle


def _rechne_team_kennzahlen_neu(
    verzeichnis: Path, config: core_vision.VisionConfig, override: dict[int, str]
) -> VisionTeamSlot | None:
    """``team_kennzahlen`` aus den in-memory ueberlagerten Positionen (Story 8.5).

    Liest calibration/positionen.parquet frisch mit polars, ueberlagert die
    Team-Spalte per Map und ruft die pure Aggregation aus
    ``squadvector_core.vision_aggregation``. None bei unlesbaren Positionen —
    der Aufrufer behaelt dann den Roh-Team-Slot."""
    import numpy as np
    import polars as pl

    from squadvector_core import vision_aggregation

    pos_pfad = (
        verzeichnis / core_vision.CALIBRATION_DIRNAME / core_vision.POSITIONEN_FILENAME
    )
    try:
        df = pl.read_parquet(pos_pfad)
    except Exception:  # noqa: BLE001 — unlesbare/kaputte Positionen sind Absenz, kein 500
        log.warning("Positionen fuer Team-Re-Aggregation unlesbar", exc_info=True)
        return None
    frames_verarbeitet = _lies_frames_verarbeitet(verzeichnis)
    # Der Join/Coalesce und die Aggregation im selben Guard: fehlen die Spalten
    # track_id/team (Schema-Drift), wirft polars — das ist Absenz, kein 500 (AR-7).
    try:
        if override:
            # Trägt keine der korrigierten Track-IDs in den Positionen (leere oder
            # desynchronisierte Positionen bei intakter track_kennzahlen), wäre die
            # Re-Aggregation ein reiner Roh-Recompute: sie würde den Vermerk
            # „Manuell korrigiert" über unveränderten Zahlen erzeugen. Dann nichts
            # anwenden, Roh-Team behalten.
            if "track_id" not in df.columns or df.filter(
                pl.col("track_id").is_in(list(override.keys()))
            ).is_empty():
                return None
            ov = pl.DataFrame(
                {
                    "track_id": list(override.keys()),
                    "_neues_team": list(override.values()),
                },
                schema={"track_id": pl.Int64, "_neues_team": pl.Utf8},
            )
            df = (
                df.join(ov, on="track_id", how="left")
                .with_columns(pl.coalesce(["_neues_team", "team"]).alias("team"))
                .drop("_neues_team")
            )
        roh = vision_aggregation.team_kennzahlen(df, config, frames_verarbeitet, np, pl)
    except Exception:  # noqa: BLE001 — schema-fremde/kaputte Positionen sind Absenz, kein 500
        log.warning("Team-Re-Aggregation fehlgeschlagen", exc_info=True)
        return None
    return _team_slot_aus_roh(roh, config)


def _anwendbare_korrekturen(
    verzeichnis: Path, korrekturen: list[CvKorrektur]
) -> tuple[dict[int, str], int]:
    """Korrekturen nach ``manifest.lauf_utc`` partitionieren (Story 8.5).

    Anwendbar ist genau, was ``k.lauf_utc == manifest.lauf_utc`` erfuellt: ein
    Neu-Lauf vergibt ein neues lauf_utc und macht Alt-Korrekturen unanwendbar,
    sie werden nur noch vermerkt (AR-11). Ist das Manifest transient unlesbar
    (lauf_utc None), lassen sich Korrekturen nicht zuordnen: dann nichts
    anwenden UND nichts als "aus einem frueheren Lauf" vermerken (falsche
    Ursache), die Werte kommen beim naechsten Lesen zurueck.

    Rueckgabe: die ``{track_id -> team}``-Ueberlagerung und die Zahl der
    veralteten Korrekturen. Ergebnisansicht und Overlay lesen dieselbe Regel
    aus dieser einen Funktion."""
    lauf_utc = _lies_lauf_utc(verzeichnis)
    anwendbar = {
        k.track_id: k.neues_team
        for k in korrekturen
        if lauf_utc is not None and k.lauf_utc == lauf_utc
    }
    veraltet = sum(
        1 for k in korrekturen if lauf_utc is not None and k.lauf_utc != lauf_utc
    )
    return anwendbar, veraltet


def _ergebnis_data(
    data_dir,
    analyse: CvAnalyse,
    config: core_vision.VisionConfig,
    korrekturen: list[CvKorrektur],
) -> VisionErgebnisData:
    """Baut die Ergebnis-Slots plus Qualitaets-Kennzeichnung und wendet
    anwendbare Team-Korrekturen in-memory an. Kein 500er: jede fehlende/kaputte
    Quelle wird zur typisierten Absenz (AR-7). Vor ``tracking_fertig`` liegt kein
    Artefakt vor, alle Slots tragen ``not_covered``."""
    if analyse.zustand != CV_TRACKING_FERTIG:
        absence = Absence(code="not_covered", erklaerung=_ERGEBNIS_NICHT_FERTIG_TEXT)
        return VisionErgebnisData(
            zustand=analyse.zustand,
            kennzahlen=VisionKennzahlenSlot(absence=absence),
            team=VisionTeamSlot(absence=absence),
            positionen=VisionPositionenSlot(absence=absence),
            guete=VisionGueteSlot(absence=absence),
        )
    try:
        verzeichnis = core_vision.analyse_dir(data_dir, analyse.analyse_id)
    except core_vision.VisionConfigError:
        # ID-Guard: der Store-Eintrag existiert, aber der Pfad ist unbrauchbar.
        # Alle Panels als source_failed statt 500.
        return VisionErgebnisData(
            zustand=analyse.zustand,
            kennzahlen=VisionKennzahlenSlot(
                absence=Absence(code="source_failed", erklaerung=_KENNZAHLEN_QUELLE_KAPUTT)
            ),
            team=VisionTeamSlot(
                absence=Absence(code="source_failed", erklaerung=_TEAM_QUELLE_KAPUTT)
            ),
            positionen=VisionPositionenSlot(
                absence=Absence(code="source_failed", erklaerung=_POSITIONEN_QUELLE_KAPUTT)
            ),
            guete=VisionGueteSlot(
                absence=Absence(code="source_failed", erklaerung=_GUETE_QUELLE_KAPUTT)
            ),
        )
    kennzahlen = _lies_track_kennzahlen(verzeichnis, config)
    team = _lies_team_kennzahlen(verzeichnis, config)
    positionen = _lies_positionen(verzeichnis, config)
    guete = _lies_guete(verzeichnis, config)

    anwendbar, veraltet = _anwendbare_korrekturen(verzeichnis, korrekturen)
    manuelle = False
    if anwendbar:
        kennzahlen, team, positionen, manuelle = _wende_team_korrektur_an(
            verzeichnis, config, anwendbar, kennzahlen, team, positionen
        )
    return VisionErgebnisData(
        zustand=analyse.zustand,
        kennzahlen=kennzahlen,
        team=team,
        positionen=positionen,
        guete=guete,
        manuelle_korrektur=manuelle,
        veraltete_korrekturen=veraltet,
    )


@app.get(
    "/api/vision/analyses/{analyse_id}/ergebnis",
    response_model=VisionErgebnisResponse,
    summary="Ergebnisse einer abgeschlossenen Video-Analyse (Kennzahlen, Team, Positionen)",
    responses=_PROBLEM_RESPONSES,
)
def get_vision_analyse_ergebnis(analyse_id: str) -> VisionErgebnisResponse:
    state = snapshot.get_state()
    data_dir = _jobs_data_dir()
    jobs_config = _jobs_config()
    config = _vision_config()
    _reap_spawned_jobs()
    store = _vision_store()
    try:
        analyse = _analyse_oder_404(store, analyse_id)
        analyse, _phase, _fortschritt = _ziehe_zustand_nach(
            store, data_dir, jobs_config, analyse
        )
        # Korrekturen unter der offenen Verbindung lesen, bevor sie schliesst.
        korrekturen = lies_cv_korrekturen(store, analyse_id)
    except UserStoreError as exc:
        raise HTTPException(status_code=409, detail=f"Nutzer-Store nicht lesbar: {exc}") from exc
    finally:
        store.close()
    return VisionErgebnisResponse(
        data=_ergebnis_data(data_dir, analyse, config, korrekturen),
        meta=_vision_response_meta(state, config),
    )


# --- Video ausliefern (Story 8.11) ------------------------------------------
#
# Explizite Abbildung statt mimetypes.guess_type: die Allowlist steht in
# configs/domain.yaml (vision.upload.formate), eine eigene Tabelle ist testbar
# und haengt nicht an der mime.types des Betriebssystems.
_VIDEO_MIME_TYPES = {".mp4": "video/mp4", ".mov": "video/quicktime"}
_VIDEO_FEHLT_DETAIL = "Die Videodatei dieser Analyse liegt nicht mehr vor."

_VIDEO_RESPONSES: dict[int | str, dict[str, Any]] = {
    **_PROBLEM_RESPONSES,
    200: {
        "description": "Die hochgeladene Videodatei",
        "content": {"video/mp4": {"schema": {"type": "string", "format": "binary"}}},
    },
    404: {
        "description": "Analyse unbekannt oder Videodatei nicht mehr vorhanden",
        "content": {PROBLEM_JSON: {"schema": Problem.model_json_schema()}},
    },
}


@app.get(
    "/api/vision/analyses/{analyse_id}/video",
    response_class=FileResponse,
    summary="Das hochgeladene Video einer Analyse ausliefern (Range-fähig)",
    responses=_VIDEO_RESPONSES,
)
def get_vision_analyse_video(analyse_id: str) -> FileResponse:
    """Die rohe Datei, ohne Overlay und ohne Transkodierung (AD-6).

    Range, ``accept-ranges``, 206 und 416 kommen vollstaendig aus Starlettes
    ``FileResponse``. Diese Route ergaenzt genau zwei Dinge: den Pfad-Guard
    (das ID-Muster in ``core_vision.analyse_dir``) und die Existenzpruefung,
    die eine geloeschte Datei zu 404 macht statt zu 500 (AR-7). Kein
    ``filename=``, denn nur das erzeugt ein ``content-disposition`` und damit
    einen Download statt einer Wiedergabe.
    """
    data_dir = _jobs_data_dir()
    store = _vision_store()
    try:
        _analyse_oder_404(store, analyse_id)
    finally:
        store.close()
    try:
        pfad = core_vision.input_video_path(data_dir, analyse_id)
    except core_vision.VisionConfigError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except OSError as exc:
        # Nicht lesbares input/ (iterdir wirft PermissionError). AR-7 verlangt
        # hier 404 und keinen 500er.
        raise HTTPException(status_code=404, detail=_VIDEO_FEHLT_DETAIL) from exc
    # Zeile ohne Datei ist ein realer Zustand: delete_vision_analyse raeumt die
    # Zeile zuerst und das Verzeichnis danach, ein Abbruch dazwischen laesst
    # genau das zurueck.
    #
    # Geprueft wird mit einem echten Oeffnen und nicht mit is_file(): os.stat
    # gelingt auch ohne Leserecht, FileResponse haette dann die 200-Header samt
    # content-length schon gesendet und braeche erst beim Lesen ab. Ein leerer
    # Body unter 200 waere genau der stille Fehler, den AR-7 ausschliesst.
    if pfad is None:
        raise HTTPException(status_code=404, detail=_VIDEO_FEHLT_DETAIL)
    try:
        with pfad.open("rb"):
            pass
    except OSError as exc:
        raise HTTPException(status_code=404, detail=_VIDEO_FEHLT_DETAIL) from exc
    return FileResponse(
        pfad,
        media_type=_VIDEO_MIME_TYPES.get(pfad.suffix.lower(), "application/octet-stream"),
    )


# --- Overlay ueber dem Video (Story 8.12) -----------------------------------
#
# Ein Lesepfad auf tracks/tracks.parquet: Boxen in Quellpixeln, ein Fenster je
# Abruf, Luecken innerhalb eines Fragments serverseitig ueberbrueckt. Es wird
# nichts projiziert und nichts umgerechnet, calibration/ bleibt unberuehrt.

_OVERLAY_QUELLE_KAPUTT = (
    "Die Track-Boxen sind nicht lesbar: die Datei fehlt oder ist beschädigt."
)
_OVERLAY_FPS_FEHLT = (
    "Für diesen Lauf ist keine Bildrate hinterlegt. Ohne sie lässt sich die "
    "Videozeit keinem Frame zuordnen."
)
_OVERLAY_GEOMETRIE_FEHLT = (
    "Die Bildmaße des Videos sind nicht messbar: die Datei fehlt oder lässt sich "
    "nicht lesen. Ohne sie lässt sich keine Box im Bild platzieren."
)


def _ueberbruecke_luecken(
    zeilen: list[dict[str, Any]],
    halte_fenster_frames: int,
    *,
    leere_felder: tuple[str, ...] = ("konfidenz",),
) -> list[dict[str, Any]]:
    """Luecken innerhalb eines Fragments durch Halten der letzten Box fuellen.

    Je ``track_id`` werden die gemessenen Frames sortiert; fuer ein benachbartes
    Paar (a, b) mit einer Luecke von hoechstens ``halte_fenster_frames`` Frames
    traegt jeder Frame dazwischen eine Kopie der Zeile von a. Keine
    Interpolation, keine Verlaengerung ueber die letzte Detektion eines Tracks
    hinaus, kein Erfinden eines nie erkannten Spielers. Identische Semantik zur
    Messung in studie/implementation-artifacts/overlay_flackern.py
    (Z. 52 bis 57): nur so gilt die dort gemessene Tabelle fuer das, was
    tatsaechlich gezeichnet wird.

    Eine gehaltene Box traegt ``ueberbrueckt=True`` und ``konfidenz=None``: die
    Konfidenz wurde in einem frueheren Frame gemessen, sie hier mitzuliefern
    waere eine Messung, die in diesem Frame nicht stattgefunden hat (AR-11).
    Ergebnis sortiert nach (frame, track_id).

    ``leere_felder`` nennt die Felder, die in der gehaltenen Kopie auf ``None``
    fallen. Der Default haelt das Overlay unveraendert; die Positionen-Zeile des
    2D-Fensters (Story 8.13) uebergibt ``("zeit_s",)``, weil ihr Schema gar
    keine Konfidenz traegt, dafuer aber die Videozeit ihres Frames, die aus der
    Stuetzstelle kopiert den falschen Moment benennte.
    """
    je_track: dict[Any, dict[Any, dict[str, Any]]] = {}
    for zeile in zeilen:
        je_track.setdefault(zeile["track_id"], {})[zeile["frame"]] = zeile
    ergebnis: list[dict[str, Any]] = []
    for gemessen in je_track.values():
        frames = sorted(gemessen)
        for frame in frames:
            ergebnis.append({**gemessen[frame], "ueberbrueckt": False})
        for a, b in zip(frames, frames[1:]):
            if 0 < b - a - 1 <= halte_fenster_frames:
                for frame in range(a + 1, b):
                    ergebnis.append(
                        {
                            **gemessen[a],
                            **{feld: None for feld in leere_felder},
                            "frame": frame,
                            "ueberbrueckt": True,
                        }
                    )
    ergebnis.sort(key=lambda z: (z["frame"], z["track_id"]))
    return ergebnis


class VisionOverlayQuelle(BaseModel):
    """Geometrie und Zeitachse der Videodatei, ueber der das Overlay liegt.

    ``breite``/``hoehe`` sind die Quellpixel, in denen die Boxen stehen (das
    Frontend skaliert sie ueber die viewBox mit dem Player). ``fps`` kommt aus
    tracks/lauf.json, also aus dem Lauf, der die Boxen geschrieben hat;
    ``start_time_s`` aus ffprobe. Aus beiden folgt der Frame zu einer
    Videozeit: ``round((t - start_time_s) * fps)``."""

    breite: int
    hoehe: int
    fps: float
    start_time_s: float


class VisionOverlayBox(BaseModel):
    """Eine Box aus tracks/tracks.parquet in Quellpixeln (Story 8.12).

    Kein Personenbezug: nur die lauf-lokale ``track_id`` und das generische
    Team, nie player_id, Trikotnummer oder Name (AR-5). ``ueberbrueckt`` heisst
    gehalten statt gemessen, dann ist ``konfidenz`` null. Eine Messung, die in
    diesem Frame nicht stattgefunden hat, wird nicht behauptet (AR-11)."""

    frame: int
    track_id: int
    # ``spieler`` oder ``ball``: ohne die Klasse waere eine Ball-Box von einem
    # Spieler ohne Team nicht zu unterscheiden, die Statusleiste zaehlte sie
    # gegen die erwartete Personenzahl mit und die Legende beschriftete sie
    # falsch. Der Ball erscheint nur bei belegter Ball-Genauigkeit (Story 8.7).
    klasse: str
    team: str | None
    bbox_x: float
    bbox_y: float
    bbox_w: float
    bbox_h: float
    konfidenz: float | None
    ueberbrueckt: bool


class VisionOverlayData(BaseModel):
    quelle: VisionOverlayQuelle
    von_frame: int
    bis_frame: int
    # Das Halte-Fenster in Frames dieses Laufs, also die Sekunden aus der Config
    # mit der fps der Quelle umgerechnet. Es belegt, wie weit eine gehaltene Box
    # von ihrer Stuetzstelle entfernt sein kann; die UI erklaert die
    # Ueberbrueckung in Sekunden aus meta.parameters.
    halte_fenster_frames: int
    boxen: list[VisionOverlayBox]
    # Story 8.7: gesetzt, wenn fuer die Ball-Erkennung keine belegte Genauigkeit
    # vorliegt. Dann traegt ``boxen`` keine Box des Ball-Tracks.
    ball_absenz: Absence | None = None


class VisionOverlaySlot(BaseModel):
    """Overlay-Slot (Absence-Vertrag): genau eines von data/absence.

    Quellgeometrie und Boxen sind untrennbar, ohne Geometrie ist keine Box
    platzierbar. Deshalb ein gemeinsamer Slot statt zwei."""

    data: VisionOverlayData | None = None
    absence: Absence | None = None

    @model_validator(mode="after")
    def _genau_eines(self) -> "VisionOverlaySlot":
        if (self.data is None) == (self.absence is None):
            raise ValueError("VisionOverlaySlot braucht genau eines von data/absence.")
        return self


class VisionOverlayResponse(BaseModel):
    data: VisionOverlaySlot
    meta: ResponseMeta


def _lies_overlay(
    verzeichnis: Path,
    video: Path | None,
    config: core_vision.VisionConfig,
    von_frame: int,
    override: dict[int, str],
) -> VisionOverlaySlot:
    """Ein Frame-Fenster der Track-Boxen, mit ueberbrueckten Luecken.

    Fenster und Halte-Fenster kommen als Sekunden aus der Config und werden mit
    den fps des Laufs in Frames umgerechnet. Gelesen wird um ``halte_frames``
    mehr als das Fenster breit ist: eine Luecke, deren Stuetzstelle vor oder
    hinter dem Fenster liegt, muss im Fenster trotzdem ueberbrueckt erscheinen.
    Beschnitten wird erst nach der Ueberbrueckung.

    Jede fehlende oder unlesbare Quelle wird zur typisierten Absenz mit eigenem
    deutschen Grund (AR-7), nie zu einem 500er. Ein Fenster hinter dem Videoende
    ist dagegen kein Fehler, sondern eine leere Liste."""
    fps = _lies_lauf_fps(verzeichnis)
    if fps is None:
        return VisionOverlaySlot(
            absence=Absence(code="source_failed", erklaerung=_OVERLAY_FPS_FEHLT)
        )
    geometrie = _ffprobe_video_geometrie(video, config) if video is not None else None
    if geometrie is None:
        return VisionOverlaySlot(
            absence=Absence(code="source_failed", erklaerung=_OVERLAY_GEOMETRIE_FEHLT)
        )
    breite, hoehe, start_time_s = geometrie
    fenster_frames = max(1, round(config.overlay.fenster_s * fps))
    halte_frames = round(config.overlay.halte_fenster_s * fps)
    bis_frame = von_frame + fenster_frames - 1
    pfad = verzeichnis / core_vision.TRACKS_DIRNAME / core_vision.TRACKS_FILENAME
    # Beide Grenzen sind Ganzzahlen aus der validierten Query und der Config,
    # nichts davon ist angreiferkontrollierter Text.
    zeilen = _lies_parquet(
        pfad,
        _TRACKS_SPALTEN,
        bedingung=(
            f"frame >= {von_frame - halte_frames - 1} "
            f"AND frame <= {bis_frame + halte_frames + 1}"
        ),
    )
    if zeilen is None:
        return VisionOverlaySlot(
            absence=Absence(code="source_failed", erklaerung=_OVERLAY_QUELLE_KAPUTT)
        )
    zeilen, verweigert = _filtere_ball(zeilen, config)
    try:
        # Die Korrektur wirkt VOR der Ueberbrueckung: eine gehaltene Box ist
        # eine Kopie ihrer Stuetzstelle und traegt das korrigierte Team damit
        # von selbst (Story 8.5).
        if override:
            zeilen = [
                {**z, "team": override[z["track_id"]]} if z["track_id"] in override else z
                for z in zeilen
            ]
        # Nur Spieler-Zeilen werden ueberbrueckt. Die Messung, die das
        # Halte-Fenster begruendet, hat den Ball vorher weggeworfen
        # (overlay_flackern.py Z. 42), die Tabelle gilt also nicht fuer ihn.
        # Eine gehaltene Ball-Box behauptete eine Ballposition, fuer die es
        # weder eine Detektion in diesem Frame noch eine Messung gibt.
        spieler = [z for z in zeilen if z.get("klasse") != "ball"]
        gezeichnet = _ueberbruecke_luecken(spieler, halte_frames) + [
            {**z, "ueberbrueckt": False} for z in zeilen if z.get("klasse") == "ball"
        ]
        boxen = [
            VisionOverlayBox(**zeile)
            for zeile in sorted(gezeichnet, key=lambda z: (z["frame"], z["track_id"]))
            if von_frame <= zeile["frame"] <= bis_frame
        ]
    except (ValidationError, TypeError):
        # TypeError deckt das schema-konforme, aber kaputte Artefakt ab (eine
        # null in frame oder track_id laesst das Sortieren werfen). Auch das
        # ist eine Absenz, kein 500er (AR-7).
        return VisionOverlaySlot(
            absence=Absence(code="source_failed", erklaerung=_OVERLAY_QUELLE_KAPUTT)
        )
    return VisionOverlaySlot(
        data=VisionOverlayData(
            quelle=VisionOverlayQuelle(
                breite=breite, hoehe=hoehe, fps=fps, start_time_s=start_time_s
            ),
            von_frame=von_frame,
            bis_frame=bis_frame,
            halte_fenster_frames=halte_frames,
            boxen=boxen,
            ball_absenz=_ball_absenz() if verweigert else None,
        )
    )


_OVERLAY_RESPONSES: dict[int | str, dict[str, Any]] = {
    **_PROBLEM_RESPONSES,
    404: {
        "description": "Analyse unbekannt",
        "content": {PROBLEM_JSON: {"schema": Problem.model_json_schema()}},
    },
}


@app.get(
    "/api/vision/analyses/{analyse_id}/overlay",
    response_model=VisionOverlayResponse,
    summary="Track-Boxen eines Frame-Fensters in Bildkoordinaten (Overlay)",
    responses=_OVERLAY_RESPONSES,
)
def get_vision_analyse_overlay(
    analyse_id: str, von_frame: int = Query(0, ge=0)
) -> VisionOverlayResponse:
    """Dieselbe Fehler- und Absenz-Kette wie die Geschwister-Endpoints.

    Die Fenstergroesse steht in der Config und nicht in der Anfrage: ein
    Vollabruf ueber eine Halbzeit waeren rund 1,3 Millionen Zeilen, und ein
    freier Fenster-Parameter waere eine zweite Quelle derselben Zahl (AR-13).
    """
    state = snapshot.get_state()
    data_dir = _jobs_data_dir()
    jobs_config = _jobs_config()
    config = _vision_config()
    _reap_spawned_jobs()
    store = _vision_store()
    try:
        analyse = _analyse_oder_404(store, analyse_id)
        analyse, _phase, _fortschritt = _ziehe_zustand_nach(
            store, data_dir, jobs_config, analyse
        )
        # Korrekturen unter der offenen Verbindung lesen, bevor sie schliesst.
        korrekturen = lies_cv_korrekturen(store, analyse_id)
    except UserStoreError as exc:
        raise HTTPException(status_code=409, detail=f"Nutzer-Store nicht lesbar: {exc}") from exc
    finally:
        store.close()
    meta = _vision_response_meta(state, config)
    if analyse.zustand != CV_TRACKING_FERTIG:
        # Vor tracking_fertig existiert kein Track-Artefakt; derselbe Text wie in
        # der Ergebnisansicht, damit die Seite nicht zwei Gruende fuer denselben
        # Zustand nennt.
        return VisionOverlayResponse(
            data=VisionOverlaySlot(
                absence=Absence(code="not_covered", erklaerung=_ERGEBNIS_NICHT_FERTIG_TEXT)
            ),
            meta=meta,
        )
    try:
        verzeichnis = core_vision.analyse_dir(data_dir, analyse.analyse_id)
    except core_vision.VisionConfigError:
        # ID-Guard: der Store-Eintrag existiert, aber der Pfad ist unbrauchbar.
        return VisionOverlayResponse(
            data=VisionOverlaySlot(
                absence=Absence(code="source_failed", erklaerung=_OVERLAY_QUELLE_KAPUTT)
            ),
            meta=meta,
        )
    try:
        video = core_vision.input_video_path(data_dir, analyse.analyse_id)
    except OSError:
        # Nicht lesbares input/ (iterdir wirft PermissionError): ohne Datei
        # keine Geometrie, also dieselbe Absenz wie bei fehlendem Video.
        video = None
    anwendbar, _veraltet = _anwendbare_korrekturen(verzeichnis, korrekturen)
    return VisionOverlayResponse(
        data=_lies_overlay(verzeichnis, video, config, von_frame, anwendbar),
        meta=meta,
    )


# --- 2D-Matchansicht in Videozeit (Story 8.13) ------------------------------
#
# Derselbe Lesepfad wie das Overlay, nur auf calibration/positionen.parquet:
# ein Frame-Fenster im kanonischen Pitch-Frame, dieselbe Fenstergroesse,
# dieselbe Ball-Filterung, dieselbe Ueberbrueckung. Es wird nichts projiziert,
# nichts kalibriert und nichts umgerechnet; dass die vorhandene Projektion das
# Feld staucht, wird ausgewiesen statt behoben.

_POSITIONEN_FENSTER_FPS_FEHLT = (
    "Für diesen Lauf ist keine Bildrate hinterlegt. Ohne sie lässt sich die "
    "Videozeit keinem Frame der 2D-Ansicht zuordnen."
)
_POSITIONEN_FENSTER_ZEITANKER_FEHLT = (
    "Der Zeitanker des Videos ist nicht messbar: die Datei fehlt oder lässt sich "
    "nicht lesen. Ohne ihn lässt sich die Videozeit keinem Frame zuordnen."
)
_PROJEKTION_UNBELEGBAR = (
    "Die Herkunft der Projektion ist für diesen Lauf nicht belegbar: die "
    "Kalibrier-Datei fehlt, ist beschädigt oder führt keine Streifen. Ob dieser "
    "Fit auf die globale Homographie zurückgefallen ist, lässt sich damit nicht "
    "sagen, und die am Referenzvideo gemessene Stauchung gilt nur für einen "
    "solchen Rückfall."
)


def _komma(wert: float, stellen: int) -> str:
    """Deutsches Dezimalkomma: 1.531 liest sich als 1,531."""
    return f"{wert:.{stellen}f}".replace(".", ",")


class VisionProjektion(BaseModel):
    """Herkunft der Projektion dieses Laufs plus der Hinweis dazu (Story 8.13).

    ``segmente_gesamt`` und ``segmente_global`` zaehlen die Streifen aus
    calibration/kalibrierung.json und die davon, die auf die globale Homographie
    zurueckgefallen sind (``segmente[].quelle == "global"``). Beide sind ``None``,
    wenn die Datei fehlt oder keine Streifen fuehrt: "nicht belegbar" ist eine
    andere Aussage als "traegt keinen Rueckfall" (AR-11).

    ``hinweis`` ist der fertige deutsche Text, die Zahlen darin kommen aus
    ``config.kalibrierung.gemessene_stauchung``. Die UI rendert ihn unveraendert
    und traegt kein Zahlenliteral (AR-13, UX-DR15)."""

    segmente_gesamt: int | None
    segmente_global: int | None
    hinweis: str


class VisionFensterPosition(VisionPosition):
    """Eine Positions-Zeile des 2D-Fensters, gemessen oder gehalten.

    Erbt das Schema des Ergebnis-Slots und ergaenzt genau ein Feld.
    ``VisionPosition`` selbst bleibt unveraendert: dort waere ``ueberbrueckt``
    immer false und behauptete eine Unterscheidung, die der ungefensterte Slot
    gar nicht trifft."""

    ueberbrueckt: bool


class VisionPositionenFensterData(BaseModel):
    # Dieselbe Quelle wie das Overlay: gleiche Herkunft (tracks/lauf.json plus
    # ffprobe), gleiche Formel, ein Schema. Breite und Hoehe braucht die
    # 2D-Ansicht nicht, ein zweites Modell fuer denselben Zeitanker waere aber
    # eine zweite Quelle derselben Zahl (AR-13).
    quelle: VisionOverlayQuelle
    von_frame: int
    bis_frame: int
    positionen: list[VisionFensterPosition]
    # Story 8.7: gesetzt, wenn fuer die Ball-Erkennung keine belegte Genauigkeit
    # vorliegt. Dann traegt ``positionen`` keine Zeile mit ``klasse == "ball"``.
    ball_absenz: Absence | None = None
    # None heisst: kein Streifen dieses Fits ist auf die globale Homographie
    # zurueckgefallen. Dann schweigt der Hinweis, weil die gemessenen Faktoren
    # fuer einen anderen Fit nicht belegt sind.
    projektion: VisionProjektion | None = None


class VisionPositionenFensterSlot(BaseModel):
    """Fenster-Slot (Absence-Vertrag): genau eines von data/absence.

    Zeitanker und Positionen sind untrennbar: ohne fps und ``start_time_s``
    laesst sich keine Videozeit einem Frame zuordnen, und ohne diese Zuordnung
    zeigt die Ansicht nicht den Moment des Videos."""

    data: VisionPositionenFensterData | None = None
    absence: Absence | None = None

    @model_validator(mode="after")
    def _genau_eines(self) -> "VisionPositionenFensterSlot":
        if (self.data is None) == (self.absence is None):
            raise ValueError(
                "VisionPositionenFensterSlot braucht genau eines von data/absence."
            )
        return self


class VisionPositionenFensterResponse(BaseModel):
    data: VisionPositionenFensterSlot
    meta: ResponseMeta


def _lies_projektion(
    verzeichnis: Path, config: core_vision.VisionConfig
) -> VisionProjektion | None:
    """Ist dieser Fit auf die globale Homographie zurueckgefallen (Story 8.13)?

    ``calibration/kalibrierung.json`` traegt je Streifen ein ``quelle``-Feld mit
    "global" oder "segment" (die Pipeline schreibt es, gelesen hat es bisher
    niemand). Faellt mindestens ein Streifen zurueck, ist die am Referenzvideo
    gemessene Stauchung einschlaegig und wird ausgewiesen. Faellt keiner zurueck,
    schweigt der Hinweis: die Faktoren stammen aus der Messung an genau einem
    solchen Fit und gelten fuer einen echten Streifen-Fit nicht.

    Fehlende oder kaputte Datei ist kein Fehler und keine Absenz des Slots,
    sondern die dritte Aussage: die Herkunft ist fuer diesen Lauf nicht
    belegbar. Eine unkommentierte gestauchte Darstellung schliesst AR-11 aus,
    und "nicht belegbar" ist etwas anderes als "kein Rueckfall"."""
    pfad = verzeichnis / core_vision.CALIBRATION_DIRNAME / core_vision.KALIBRIERUNG_FILENAME
    try:
        roh = json.loads(pfad.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError):
        roh = None
    segmente = roh.get("segmente") if isinstance(roh, dict) else None
    if not isinstance(segmente, list) or not segmente:
        return VisionProjektion(
            segmente_gesamt=None, segmente_global=None, hinweis=_PROJEKTION_UNBELEGBAR
        )
    # Belegen muss JEDER Streifen, wohin er gehoert. Ein Eintrag ohne lesbares
    # ``quelle`` (Alt-Artefakt, umbenanntes Feld, kein Mapping) belegt weder
    # "zurueckgefallen" noch "echter Streifen-Fit", und beide Aussagen waeren
    # daraus geraten — genau der Fall, den die Block-If dieser Story
    # ausschliesst. Die Pruefung steht VOR der Zaehlung, weil sie in beide
    # Richtungen gilt: neben einem globalen Streifen ginge ein unlesbarer
    # Nachbar sonst still als "nicht zurueckgefallen" durch, und
    # ``segmente_global`` naennte eine Zahl, die das Artefakt nicht traegt.
    if not all(
        isinstance(s, dict) and s.get("quelle") in ("global", "segment")
        for s in segmente
    ):
        return VisionProjektion(
            segmente_gesamt=None, segmente_global=None, hinweis=_PROJEKTION_UNBELEGBAR
        )
    global_anzahl = sum(1 for s in segmente if s["quelle"] == "global")
    if global_anzahl == 0:
        return None
    stauchung = config.kalibrierung.gemessene_stauchung
    return VisionProjektion(
        segmente_gesamt=len(segmente),
        segmente_global=global_anzahl,
        hinweis=(
            f"{global_anzahl} von {len(segmente)} Streifen dieser Kalibrierung "
            f"{'ist' if global_anzahl == 1 else 'sind'} auf die globale "
            "Homographie zurückgefallen. Für genau einen "
            "solchen Fit ist am Referenzvideo gemessen worden, dass die "
            "Projektion das Feld staucht: längs um Faktor "
            f"{_komma(stauchung.laengs, 3)}, quer um Faktor "
            f"{_komma(stauchung.quer, 3)}, bei einem Positionsfehler von "
            f"{_komma(stauchung.median_m, 2)} m im Median gegen "
            f"{_tausenderpunkte(stauchung.stichprobe)} unabhängig annotierte "
            "Punkte. Diese Zahlen stammen aus dieser einen Messung und nicht "
            "aus dem vorliegenden Lauf. Die Ansicht zeigt die Positionen "
            "unverändert: die Faktoren beschreiben den Fehler, sie zu "
            "verrechnen wäre eine zweite, unbelegte Kalibrierung. Herkunft: "
            f"{stauchung.quelle}."
        ),
    )


def _lies_positionen_fenster(
    verzeichnis: Path,
    video: Path | None,
    config: core_vision.VisionConfig,
    von_frame: int,
    override: dict[int, str],
) -> VisionPositionenFensterSlot:
    """Ein Frame-Fenster der Positionen, mit ueberbrueckten Luecken.

    Gebaut wie ``_lies_overlay`` und aus denselben Funktionen: dieselbe
    Fenstergroesse aus ``config.overlay``, dieselbe Ball-Filterung, dieselbe
    Team-Korrektur, dieselbe Ueberbrueckung. Nur so rasten 2D-Ansicht und
    Overlay auf denselben Fenstergrenzen ein und zeigen denselben Moment.

    Die Positionen kommen im kanonischen Pitch-Frame in Metern aus dem
    Artefakt; es wird nichts nachprojiziert und nichts umgerechnet. Wie die
    Projektion zustande kam, sagt ``_lies_projektion``."""
    fps = _lies_lauf_fps(verzeichnis)
    if fps is None:
        return VisionPositionenFensterSlot(
            absence=Absence(code="source_failed", erklaerung=_POSITIONEN_FENSTER_FPS_FEHLT)
        )
    geometrie = _ffprobe_video_geometrie(video, config) if video is not None else None
    if geometrie is None:
        return VisionPositionenFensterSlot(
            absence=Absence(
                code="source_failed", erklaerung=_POSITIONEN_FENSTER_ZEITANKER_FEHLT
            )
        )
    breite, hoehe, start_time_s = geometrie
    fenster_frames = max(1, round(config.overlay.fenster_s * fps))
    halte_frames = round(config.overlay.halte_fenster_s * fps)
    bis_frame = von_frame + fenster_frames - 1
    pfad = verzeichnis / core_vision.CALIBRATION_DIRNAME / core_vision.POSITIONEN_FILENAME
    # Vor- und Nachlauf um das Halte-Fenster: eine Luecke, deren Stuetzstelle
    # ausserhalb des Fensters liegt, muss im Fenster trotzdem ueberbrueckt
    # erscheinen. Beide Grenzen sind Ganzzahlen aus der validierten Query und
    # der Config, nichts davon ist angreiferkontrollierter Text.
    zeilen = _lies_parquet(
        pfad,
        _POSITIONEN_SPALTEN,
        bedingung=(
            f"frame >= {von_frame - halte_frames - 1} "
            f"AND frame <= {bis_frame + halte_frames + 1}"
        ),
    )
    if zeilen is None:
        return VisionPositionenFensterSlot(
            absence=Absence(code="source_failed", erklaerung=_POSITIONEN_QUELLE_KAPUTT)
        )
    zeilen, verweigert = _filtere_ball(zeilen, config)
    try:
        # Die Korrektur wirkt VOR der Ueberbrueckung: eine gehaltene Position
        # ist eine Kopie ihrer Stuetzstelle und traegt das korrigierte Team
        # damit von selbst (Story 8.5).
        if override:
            zeilen = [
                {**z, "team": override[z["track_id"]]} if z["track_id"] in override else z
                for z in zeilen
            ]
        # Nur Spieler-Zeilen werden ueberbrueckt, wie im Overlay: die Messung,
        # die das Halte-Fenster begruendet, hat den Ball vorher weggeworfen.
        # Geleert wird ``zeit_s`` statt ``konfidenz``: eine Positions-Zeile
        # traegt keine Konfidenz, dafuer die Videozeit ihres Frames. Aus der
        # Stuetzstelle kopiert benannte sie den falschen Moment, und die
        # Statuszeile der 2D-Ansicht liest genau dieses Feld (AR-11).
        spieler = [z for z in zeilen if z.get("klasse") != "ball"]
        gezeichnet = [
            # Danach traegt die gehaltene Zeile die Videozeit IHRES Frames.
            # ``zeit_s`` ist keine Messung, sondern der Frame-Index in Sekunden:
            # die Pipeline schreibt ihn als ``frame / fps`` (tracking.py:671),
            # aus derselben fps, die ``_lies_lauf_fps`` hier liest. Bliebe das
            # Feld null, meldete die Statuszeile "Spielzeit –", sobald ein Frame
            # nur gehaltene Zeilen traegt — bei der gemessenen Fragmentierung
            # (Median-Sichtbarkeit 0,24 s) im Normalbetrieb.
            {**z, "zeit_s": z["frame"] / fps} if z["ueberbrueckt"] else z
            for z in _ueberbruecke_luecken(
                spieler, halte_frames, leere_felder=("zeit_s",)
            )
        ] + [
            {**z, "ueberbrueckt": False} for z in zeilen if z.get("klasse") == "ball"
        ]
        positionen = [
            VisionFensterPosition(**zeile)
            for zeile in sorted(gezeichnet, key=lambda z: (z["frame"], z["track_id"]))
            if von_frame <= zeile["frame"] <= bis_frame
        ]
    except (ValidationError, TypeError):
        # TypeError deckt das schema-konforme, aber kaputte Artefakt ab (eine
        # null in frame oder track_id laesst das Sortieren werfen). Auch das
        # ist eine Absenz, kein 500er (AR-7).
        return VisionPositionenFensterSlot(
            absence=Absence(code="source_failed", erklaerung=_POSITIONEN_QUELLE_KAPUTT)
        )
    return VisionPositionenFensterSlot(
        data=VisionPositionenFensterData(
            quelle=VisionOverlayQuelle(
                breite=breite, hoehe=hoehe, fps=fps, start_time_s=start_time_s
            ),
            von_frame=von_frame,
            bis_frame=bis_frame,
            positionen=positionen,
            ball_absenz=_ball_absenz() if verweigert else None,
            projektion=_lies_projektion(verzeichnis, config),
        )
    )


@app.get(
    "/api/vision/analyses/{analyse_id}/positionen",
    response_model=VisionPositionenFensterResponse,
    summary="Positionen eines Frame-Fensters im Pitch-Frame (2D-Matchansicht)",
    responses=_OVERLAY_RESPONSES,
)
def get_vision_analyse_positionen(
    analyse_id: str, von_frame: int = Query(0, ge=0)
) -> VisionPositionenFensterResponse:
    """Dieselbe Fehler- und Absenz-Kette wie der Overlay-Endpoint.

    Der ungefensterte Positionen-Slot des Ergebnis-Endpoints bleibt daneben
    bestehen: die Heatmaps brauchen den ganzen Lauf, die 2D-Ansicht braucht
    einen Moment. Zwei Verbraucher mit gegensaetzlichem Bedarf, zwei Vertraege.
    """
    state = snapshot.get_state()
    data_dir = _jobs_data_dir()
    jobs_config = _jobs_config()
    config = _vision_config()
    _reap_spawned_jobs()
    store = _vision_store()
    try:
        analyse = _analyse_oder_404(store, analyse_id)
        analyse, _phase, _fortschritt = _ziehe_zustand_nach(
            store, data_dir, jobs_config, analyse
        )
        # Korrekturen unter der offenen Verbindung lesen, bevor sie schliesst.
        korrekturen = lies_cv_korrekturen(store, analyse_id)
    except UserStoreError as exc:
        raise HTTPException(status_code=409, detail=f"Nutzer-Store nicht lesbar: {exc}") from exc
    finally:
        store.close()
    meta = _vision_response_meta(state, config)
    if analyse.zustand != CV_TRACKING_FERTIG:
        # Vor tracking_fertig existiert kein Positions-Artefakt; derselbe Text
        # wie in der Ergebnisansicht, damit die Seite nicht zwei Gruende fuer
        # denselben Zustand nennt.
        return VisionPositionenFensterResponse(
            data=VisionPositionenFensterSlot(
                absence=Absence(code="not_covered", erklaerung=_ERGEBNIS_NICHT_FERTIG_TEXT)
            ),
            meta=meta,
        )
    try:
        verzeichnis = core_vision.analyse_dir(data_dir, analyse.analyse_id)
    except core_vision.VisionConfigError:
        # ID-Guard: der Store-Eintrag existiert, aber der Pfad ist unbrauchbar.
        return VisionPositionenFensterResponse(
            data=VisionPositionenFensterSlot(
                absence=Absence(code="source_failed", erklaerung=_POSITIONEN_QUELLE_KAPUTT)
            ),
            meta=meta,
        )
    try:
        video = core_vision.input_video_path(data_dir, analyse.analyse_id)
    except OSError:
        # Nicht lesbares input/ (iterdir wirft PermissionError): ohne Datei kein
        # Zeitanker, also dieselbe Absenz wie bei fehlendem Video.
        video = None
    anwendbar, _veraltet = _anwendbare_korrekturen(verzeichnis, korrekturen)
    return VisionPositionenFensterResponse(
        data=_lies_positionen_fenster(verzeichnis, video, config, von_frame, anwendbar),
        meta=meta,
    )


class VisionKorrekturRequest(BaseModel):
    """Manuelle Team-Korrektur eines anonymen Tracks (Story 8.5). ``team=null``
    setzt die Korrektur zurueck (loescht die Zeile). Kein Personenbezug: nur die
    lauf-lokale ``track_id`` und das generische Ziel-Team (a/b), nie player_id,
    Trikotnummer oder Name (AR-5)."""

    track_id: int
    team: Literal["a", "b"] | None = None


_KORREKTUR_NICHT_FERTIG_DETAIL = (
    "Eine Team-Korrektur ist erst nach einem abgeschlossenen Voll-Lauf möglich. "
    "Diese Analyse steht auf '{zustand}'."
)


@app.post(
    "/api/vision/analyses/{analyse_id}/korrektur",
    response_model=VisionErgebnisResponse,
    summary="Team-Zuordnung eines Tracks manuell korrigieren oder zurücksetzen",
    responses=_PROBLEM_RESPONSES,
)
def post_vision_analyse_korrektur(
    analyse_id: str, anfrage: VisionKorrekturRequest
) -> VisionErgebnisResponse:
    state = snapshot.get_state()
    data_dir = _jobs_data_dir()
    jobs_config = _jobs_config()
    config = _vision_config()
    _reap_spawned_jobs()
    store = _vision_store()
    try:
        analyse = _analyse_oder_404(store, analyse_id)
        analyse, _phase, _fortschritt = _ziehe_zustand_nach(
            store, data_dir, jobs_config, analyse
        )
        if analyse.zustand != CV_TRACKING_FERTIG:
            raise HTTPException(
                status_code=409,
                detail=_KORREKTUR_NICHT_FERTIG_DETAIL.format(zustand=analyse.zustand),
            )
        try:
            verzeichnis = core_vision.analyse_dir(data_dir, analyse_id)
        except core_vision.VisionConfigError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        # Die Korrektur bindet an manifest.lauf_utc. Ein leeres Manifest ({})
        # traegt kein lauf_utc: der Lauf hat kein Ergebnis hinterlegt (409).
        lauf_utc = _lies_lauf_utc(verzeichnis)
        if lauf_utc is None:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Der Lauf hat kein lesbares Manifest mit Lauf-Zeitstempel "
                    "hinterlegt; eine Team-Korrektur lässt sich nicht binden. "
                    "Bitte den Voll-Lauf neu starten."
                ),
            )
        track_ids = _track_ids_im_lauf(verzeichnis)
        if track_ids is None:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Die Track-Kennzahlen dieses Laufs sind nicht lesbar; die "
                    "Track-Zuordnung lässt sich nicht prüfen. Bitte den Voll-Lauf "
                    "neu starten."
                ),
            )
        if anfrage.track_id not in track_ids:
            raise HTTPException(
                status_code=422,
                detail=(
                    f"Track {anfrage.track_id} ist in diesem Lauf kein korrigierbarer "
                    "Spieler-Track. Nur ein Spieler-Track dieses Laufs ist korrigierbar."
                ),
            )
        try:
            if anfrage.team is None:
                loesche_cv_korrektur(
                    store,
                    analyse_id=analyse_id,
                    lauf_utc=lauf_utc,
                    track_id=anfrage.track_id,
                )
            else:
                setze_cv_korrektur(
                    store,
                    analyse_id=analyse_id,
                    lauf_utc=lauf_utc,
                    track_id=anfrage.track_id,
                    neues_team=anfrage.team,
                )
            korrekturen = lies_cv_korrekturen(store, analyse_id)
        except UserStoreError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
    finally:
        store.close()
    return VisionErgebnisResponse(
        data=_ergebnis_data(data_dir, analyse, config, korrekturen),
        meta=_vision_response_meta(state, config),
    )


@app.post(
    "/api/vision/analyses/{analyse_id}/confirm",
    response_model=VisionAnalyseResponse,
    summary="Warnung des Eignungs-Checks bestätigen (startet keinen Lauf)",
    responses=_PROBLEM_RESPONSES,
)
def post_vision_analyse_confirm(analyse_id: str) -> VisionAnalyseResponse:
    state = snapshot.get_state()
    config = _vision_config()
    store = _vision_store()
    try:
        analyse = _analyse_oder_404(store, analyse_id)
        if analyse.zustand != CV_PREFLIGHT_WARNUNG:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Bestätigen ist nur möglich, solange der Eignungs-Check auf eine "
                    "Bestätigung wartet. Diese Analyse steht auf "
                    f"'{analyse.zustand}'."
                ),
            )
        try:
            analyse = set_cv_analyse_zustand(store, analyse_id, CV_PREFLIGHT_BESTAETIGT)
        except UserStoreError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
    finally:
        store.close()
    return VisionAnalyseResponse(
        data=_analyse_data(analyse), meta=_vision_response_meta(state, config)
    )


@app.post(
    "/api/vision/analyses/{analyse_id}/preflight",
    response_model=VisionAnalyseResponse,
    summary="Fehlgeschlagenen Eignungs-Check neu starten",
    responses=_PROBLEM_RESPONSES,
)
def post_vision_analyse_preflight(analyse_id: str) -> VisionAnalyseResponse:
    state = snapshot.get_state()
    data_dir = _jobs_data_dir()
    jobs_config = _jobs_config()
    config = _vision_config()
    store = _vision_store()
    try:
        analyse = _analyse_oder_404(store, analyse_id)
        if analyse.zustand != CV_PREFLIGHT_FEHLGESCHLAGEN:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Neu starten ist nur nach einem fehlgeschlagenen Eignungs-Check "
                    f"möglich. Diese Analyse steht auf '{analyse.zustand}'."
                ),
            )
        # Alten Befund wegräumen: ein Rest würde neben dem neuen Lauf stehen.
        verzeichnis = core_vision.analyse_dir(data_dir, analyse_id)
        _entferne_verzeichnis(verzeichnis / core_vision.PREFLIGHT_DIRNAME)
        try:
            (verzeichnis / core_vision.PREFLIGHT_DIRNAME).mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise HTTPException(
                status_code=500, detail=f"Der Eignungs-Check lässt sich nicht vorbereiten: {exc}"
            ) from exc
        job_id = _starte_preflight(data_dir, jobs_config, analyse_id)
        try:
            analyse = set_cv_analyse_zustand(
                store, analyse_id, CV_PREFLIGHT_LAEUFT, preflight_job_id=job_id
            )
        except UserStoreError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
    finally:
        store.close()
    return VisionAnalyseResponse(
        data=_analyse_data(analyse), meta=_vision_response_meta(state, config)
    )


# Aus diesen Zustaenden darf ein Voll-Lauf starten. preflight_warnung fehlt
# bewusst: AD-6 verlangt einen bestandenen ODER ausdruecklich bestaetigten
# Eignungs-Check, der Nutzer muss erst ueber /confirm.
_TRACKING_START_ZUSTAENDE = frozenset(
    {
        CV_PREFLIGHT_BESTANDEN,
        CV_PREFLIGHT_BESTAETIGT,
        CV_TRACKING_FEHLGESCHLAGEN,
        CV_TRACKING_ABGEBROCHEN,
        CV_TRACKING_FERTIG,
    }
)


class VisionTrackingRequest(BaseModel):
    """Optionaler Kandidat. null heisst: den Gate-Entscheid aus der Config nehmen."""

    kandidat: str | None = None


def _kandidat_fuer_lauf(config: core_vision.VisionConfig, gewuenscht: str | None) -> str:
    """Der Kandidat des Laufs: ausdrueckliche Angabe vor Gate-Entscheid.

    Ohne Angabe UND ohne Eintrag unter vision.auswahl_gate.gewaehlt gibt es
    keinen stillen Fallback auf den ersten Kandidaten — die Modellwahl waere
    dann nicht nachvollziehbar, und genau das fordert AR-21.

    Geprueft wird nur, DASS ein Kandidat entschieden ist, nicht ob er das
    Auswahl-Gate bestanden hat: `gewaehlt` wird bewusst NICHT gegen die
    `bestanden`-Liste des letzten Gate-Berichts gegengeprueft. Der Eintrag ist
    per AD-6/AR-21 die menschliche Entscheidung, sie steht in versionierter
    Config und geht damit ueber Review. Ein von Hand auf einen durchgefallenen
    Kandidaten gesetztes `gewaehlt` startet also Voll-Laeufe. Das ist der Preis
    dafuer, dass ein ausdruecklicher Vergleichslauf moeglich bleibt, ohne den
    Start an ein Berichts-Artefakt zu koppeln, das fehlen oder veralten kann.
    """
    if gewuenscht is not None:
        try:
            return config.auswahl_gate.kandidat(gewuenscht.strip()).name
        except core_vision.VisionConfigError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    gewaehlt = config.auswahl_gate.gewaehlt
    if gewaehlt is None:
        erlaubt = ", ".join(k.name for k in config.auswahl_gate.kandidaten)
        raise HTTPException(
            status_code=409,
            detail=(
                "Es ist noch kein Modell-Stack entschieden: configs/domain.yaml trägt "
                "unter vision.auswahl_gate.gewaehlt keinen Kandidaten. Bitte den Lauf "
                f"mit einem ausdrücklichen Kandidaten starten ({erlaubt}) oder den "
                "Entscheid des Auswahl-Gates eintragen."
            ),
        )
    return gewaehlt


# Die API ist ein Prozess und sync-Handler laufen im Threadpool: dieses Lock
# serialisiert Domaenen-Check, Beiseitestellen und Job-Start des Voll-Laufs.
# Ohne das Lock belegt ein paralleler Request die Vision-Domaene zwischen
# Check und Re-Check in _starte_vision_job, und der 409 kaeme erst NACH dem
# Wegraeumen der alten Artefakte.
_vision_start_lock = threading.Lock()

# Beiseitegestellte Artefakte eines Neu-Laufs, bis der Start verbucht ist.
# Der Stash ist ein Container: er nimmt tracks/, calibration/, metrics/ und
# quality/ je als Unterverzeichnis auf, dazu das alte Manifest.
_TRACKS_STASH_DIRNAME = ".ergebnis.alt"

# Die Ergebnis-Ordner eines Voll-Laufs (Story 8.2 tracks/, Story 8.3 der Rest).
# Ein Neu-Lauf schreibt neue anonyme Track-IDs; alte und neue Dateien duerfen
# sich nie mischen, deshalb wandern beim Neustart alle vier beiseite.
_ERGEBNIS_DIRNAMES = (
    core_vision.TRACKS_DIRNAME,
    core_vision.CALIBRATION_DIRNAME,
    core_vision.METRICS_DIRNAME,
    core_vision.QUALITY_DIRNAME,
)


def _stelle_tracks_zurueck(verzeichnis: Path) -> None:
    """Beiseitegestellte Artefakte nach einem Fehlstart zurueckstellen.

    Nur aktiv, wenn das Beiseitestellen ueberhaupt stattfand; die frischen
    Ergebnis-Ordner tragen zu diesem Zeitpunkt hoechstens leere Verzeichnisse.
    Best effort: schlaegt das Zurueckstellen selbst fehl, bleibt der Stash
    liegen und der naechste Start raeumt ihn weg. Der urspruengliche Fehler
    geht in jedem Fall unveraendert an den Client.
    """
    stash = verzeichnis / _TRACKS_STASH_DIRNAME
    if not stash.is_dir():
        return  # das Beiseitestellen kam nie zustande, die Ordner sind unangetastet
    try:
        for name in _ERGEBNIS_DIRNAMES:
            gestasht = stash / name
            if gestasht.is_dir():
                _entferne_verzeichnis(verzeichnis / name)  # das frische, leere
                gestasht.replace(verzeichnis / name)
        altes_manifest = stash / core_vision.MANIFEST_FILENAME
        if altes_manifest.is_file():
            altes_manifest.replace(verzeichnis / core_vision.MANIFEST_FILENAME)
        _entferne_verzeichnis(stash)
    except OSError as exc:
        log.warning(
            "Alte Tracking-Artefakte unter %s liessen sich nicht zurueckstellen: %s",
            stash,
            exc,
        )


@app.post(
    "/api/vision/analyses/{analyse_id}/tracking",
    response_model=VisionAnalyseResponse,
    summary="Voll-Lauf starten: Objekterkennung, Team-Zuordnung und Tracking",
    responses=_PROBLEM_RESPONSES,
)
def post_vision_analyse_tracking(
    analyse_id: str, anfrage: VisionTrackingRequest | None = None
) -> VisionAnalyseResponse:
    state = snapshot.get_state()
    data_dir = _jobs_data_dir()
    jobs_config = _jobs_config()
    config = _vision_config()
    store = _vision_store()
    try:
        analyse = _analyse_oder_404(store, analyse_id)
        if analyse.zustand not in _TRACKING_START_ZUSTAENDE:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Der Voll-Lauf braucht einen bestandenen oder ausdrücklich "
                    "bestätigten Eignungs-Check. Diese Analyse steht auf "
                    f"'{analyse.zustand}'."
                ),
            )
        # Kandidat erst NACH Analyse und Zustand aufloesen (T-6.4): eine
        # unbekannte Analyse ist ein 404, kein 409 oder 422 wegen des
        # Kandidaten.
        kandidat = _kandidat_fuer_lauf(config, anfrage.kandidat if anfrage else None)
        verzeichnis = core_vision.analyse_dir(data_dir, analyse_id)
        stash = verzeichnis / _TRACKS_STASH_DIRNAME
        manifest_pfad = verzeichnis / core_vision.MANIFEST_FILENAME
        # Single-Flight, Beiseitestellen und Start unter dem Lock: ein 409
        # nach dem Wegräumen hätte die Artefakte des vorigen Laufs gelöscht,
        # während die Zeile weiter 'fertig' anzeigt.
        with _vision_start_lock:
            _pruefe_vision_domaene_frei(data_dir, jobs_config, _TRACKING_BELEGT_DETAIL)
            # Alle Ergebnis-Ordner (tracks/, calibration/, metrics/, quality/)
            # und das Manifest nicht löschen, sondern beiseitestellen: endgültig
            # überflüssig sind sie erst, wenn der neue Lauf gestartet UND in der
            # Zeile verbucht ist. Ein neuer Lauf vergibt neue anonyme Track-IDs,
            # die frischen Ordner sind per Konstruktion leer, alte und neue
            # Dateien mischen sich nie (Story 8.3).
            try:
                _entferne_verzeichnis(stash)  # Rest eines früheren Fehlstarts
                stash.mkdir(parents=True, exist_ok=True)
                for name in _ERGEBNIS_DIRNAMES:
                    ordner = verzeichnis / name
                    if ordner.is_dir():
                        ordner.replace(stash / name)
                    ordner.mkdir(parents=True, exist_ok=True)
                if manifest_pfad.is_file():
                    manifest_pfad.replace(stash / core_vision.MANIFEST_FILENAME)
                # manifest.json frisch als leere Hülle, wie der Upload sie
                # anlegt: das alte Manifest beschriebe nach Abbruch oder
                # Fehlschlag des Neu-Laufs gelöschte Artefakte. Atomar wie
                # core_jobs.write_status (Temp-Datei, dann rename).
                tmp = manifest_pfad.with_name(
                    f".{core_vision.MANIFEST_FILENAME}.tmp-{threading.get_ident()}"
                )
                try:
                    tmp.write_text("{}\n", encoding="utf-8")
                    tmp.replace(manifest_pfad)
                finally:
                    tmp.unlink(missing_ok=True)
            except OSError as exc:
                _stelle_tracks_zurueck(verzeichnis)
                raise HTTPException(
                    status_code=500, detail=f"Der Voll-Lauf lässt sich nicht vorbereiten: {exc}"
                ) from exc
            # Erst starten, dann die Zeile umschreiben (Muster Preflight-Neustart):
            # es entsteht nie ein 'tracking_laeuft' ohne Job.
            try:
                job_id = _starte_tracking(data_dir, jobs_config, analyse_id, kandidat)
            except HTTPException:
                # 409 aus dem Re-Check oder Popen-Fehler: das frische tracks/
                # ist wertlos, die alten Artefakte kommen unverändert zurück.
                _stelle_tracks_zurueck(verzeichnis)
                raise
            try:
                analyse = set_cv_analyse_zustand(
                    store, analyse_id, CV_TRACKING_LAEUFT, tracking_job_id=job_id
                )
            except UserStoreError as exc:
                # Der Job läuft, aber keine Zeile kennt ihn: ohne Marke
                # rechnete er unbeobachtet weiter und würde nie eingesammelt.
                # tracks/ gehört jetzt dem laufenden Job, kein Zurückstellen.
                _setze_cancel_marke(data_dir, jobs_config, job_id)
                raise HTTPException(
                    status_code=409,
                    detail=(
                        f"Nutzer-Store nicht beschreibbar: {exc}. Der bereits "
                        "gestartete Voll-Lauf wird abgebrochen."
                    ),
                ) from exc
            # Erst jetzt sind die alten Artefakte endgültig überflüssig.
            _entferne_verzeichnis(stash)
    finally:
        store.close()
    return VisionAnalyseResponse(
        data=_analyse_data(analyse), meta=_vision_response_meta(state, config)
    )


@app.post(
    "/api/vision/analyses/{analyse_id}/tracking/cancel",
    response_model=VisionAnalyseResponse,
    summary="Laufenden Voll-Lauf abbrechen (löscht nichts)",
    responses=_PROBLEM_RESPONSES,
)
def post_vision_analyse_tracking_cancel(analyse_id: str) -> VisionAnalyseResponse:
    state = snapshot.get_state()
    data_dir = _jobs_data_dir()
    jobs_config = _jobs_config()
    config = _vision_config()
    _reap_spawned_jobs()
    store = _vision_store()
    try:
        analyse = _analyse_oder_404(store, analyse_id)
        # Erst nachziehen: ein terminaler Job steht danach nicht mehr auf
        # 'tracking_laeuft' und der Abbruch ist ehrlich ein 409.
        analyse, phase, fortschritt = _ziehe_zustand_nach(store, data_dir, jobs_config, analyse)
        if analyse.zustand != CV_TRACKING_LAEUFT or not analyse.tracking_job_id:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Abbrechen ist nur möglich, solange der Voll-Lauf läuft. Diese "
                    f"Analyse steht auf '{analyse.zustand}'."
                ),
            )
        # Nur die Marke setzen und zurückkommen: der Job hält an seinem nächsten
        # Haltepunkt an (AC-3), das Frontend pollt den Zustandswechsel. Die
        # Analyse bleibt bestehen und ist neu startbar — anders als beim Löschen
        # wird hier nichts entfernt.
        if _setze_cancel_marke(data_dir, jobs_config, analyse.tracking_job_id) is None:
            # Das Fenster nach dem Nachziehen: der Job ist gerade eben terminal
            # geworden. Ein 200 sähe nach einem gesetzten Abbruch aus, den es
            # nie gab.
            raise HTTPException(
                status_code=409,
                detail=(
                    "Der Voll-Lauf ist inzwischen beendet, es gibt nichts mehr "
                    "abzubrechen. Die Ansicht aktualisiert sich beim nächsten Abruf."
                ),
            )
    finally:
        store.close()
    return VisionAnalyseResponse(
        data=_analyse_data(analyse, phase=phase, fortschritt=fortschritt),
        meta=_vision_response_meta(state, config),
    )


@app.delete(
    "/api/vision/analyses/{analyse_id}",
    status_code=204,
    summary="Analyse löschen: Job abbrechen, Zeile zuerst, Dateien danach",
    responses=_PROBLEM_RESPONSES,
)
def delete_vision_analyse(analyse_id: str) -> Response:
    data_dir = _jobs_data_dir()
    jobs_config = _jobs_config()
    _reap_spawned_jobs()
    store = _vision_store()
    try:
        analyse = _analyse_oder_404(store, analyse_id)
        # 1. Laufenden Job kooperativ abbrechen und auf den Endzustand warten.
        # Beide Job-Kanäle: ein Löschen während eines Voll-Laufs würde sonst
        # Zeile und Dateien unter dem laufenden Job wegräumen.
        if analyse.preflight_job_id:
            _brich_vision_job_ab(
                data_dir, jobs_config, analyse.preflight_job_id, bezeichnung="Der Eignungs-Check"
            )
        if analyse.tracking_job_id:
            _brich_vision_job_ab(
                data_dir, jobs_config, analyse.tracking_job_id, bezeichnung="Der Voll-Lauf"
            )
        # 2. Zeile zuerst (AR-7): Dateien ohne Zeile sind ein Rest, den ein
        # Aufraeumschritt entfernt — eine Zeile ohne Dateien waere schlimmer.
        try:
            delete_cv_analyse(store, analyse_id)
        except UserStoreError as exc:
            raise HTTPException(
                status_code=409, detail=f"Nutzer-Store nicht beschreibbar: {exc}"
            ) from exc
    finally:
        store.close()
    # 3. Dateien danach. Ein Fehler hier ist kein Fehlschlag der Aktion.
    _entferne_verzeichnis(core_vision.analyse_dir(data_dir, analyse_id))
    return Response(status_code=204)


def _setze_cancel_marke(data_dir, jobs_config, job_id: str):
    """Cancel-Marke setzen. None heisst: es gibt nichts abzubrechen.

    Gemeinsame Haelfte von Abbruch (Story 8.2, AC-3) und Loeschen (Story 8.1,
    AC-7): der Abbruch-Endpunkt kommt danach sofort zurueck, das Loeschen
    wartet zusaetzlich auf den Endzustand.
    """
    try:
        directory = core_jobs.job_dir(data_dir, job_id)
    except core_jobs.JobStatusError:
        return None  # kaputte Job-ID in der Zeile: nichts abzubrechen
    if not directory.is_dir():
        return None
    try:
        status = _read_job_checked(directory, jobs_config)
    except core_jobs.JobStatusError:
        return None
    if status.state in core_jobs.TERMINAL_STATES:
        return None
    try:
        (directory / core_jobs.CANCEL_FILENAME).touch()
    except OSError as exc:
        raise HTTPException(
            status_code=409, detail=f"Cancel-Datei lässt sich nicht schreiben: {exc}"
        ) from exc
    return directory


def _brich_vision_job_ab(data_dir, jobs_config, job_id: str, *, bezeichnung: str) -> None:
    """Cancel-Marke setzen und auf einen terminalen Zustand warten (AC-7)."""
    directory = _setze_cancel_marke(data_dir, jobs_config, job_id)
    if directory is None:
        return
    deadline = time.monotonic() + _VISION_CANCEL_TIMEOUT_S
    while time.monotonic() < deadline:
        time.sleep(_VISION_CANCEL_POLL_S)
        try:
            aktuell = _read_job_checked(directory, jobs_config)
        except core_jobs.JobStatusError:
            return
        if aktuell.state in core_jobs.TERMINAL_STATES:
            return
    raise HTTPException(
        status_code=409,
        detail=(
            f"{bezeichnung} läuft noch und reagiert nicht auf den Abbruch. "
            "Bitte in ein paar Sekunden erneut löschen."
        ),
    )
