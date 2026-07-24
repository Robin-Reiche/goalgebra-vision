"""Nutzer-Store ``data/app.db`` (AD-4, AR-6): Schema, Migrationskette, Zugriff.

Einziger Schreiber ist die API: nur sie legt die SQLite-Datei an und
migriert (``connect_for_api``). Die Pipeline liest den Store strikt
read-only als einzigen Rueckkanal (``read_latest_decisions``): eine
fehlende oder leere ``app.db`` ist der definierte leere Rueckkanal, eine
``user_version`` oberhalb der bekannten Kette ist ein Befund (deutsche
Meldung, kein Traceback).

Entscheidungen sind append-only mit rebuild-stabilem Schluessel
``(source, source_entity_id, entity_type)``: Widerruf ist eine neue
Entscheidung, die juengste je Schluessel gewinnt (id ist monoton).
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

USERSTORE_FILENAME = "app.db"
USERSTORE_VERSION = 5

ACTION_BESTAETIGT = "bestaetigt"
ACTION_ABGELEHNT = "abgelehnt"
ACTION_MANUELL = "manuell"
ACTIONS = (ACTION_BESTAETIGT, ACTION_ABGELEHNT, ACTION_MANUELL)

ENTITY_TYPES = ("player", "club", "game")

# CV-Analysen (Story 8.1): Lebenszyklus einer hochgeladenen Videoanalyse.
CV_PREFLIGHT_LAEUFT = "preflight_laeuft"
CV_PREFLIGHT_BESTANDEN = "preflight_bestanden"
CV_PREFLIGHT_WARNUNG = "preflight_warnung"
CV_PREFLIGHT_BESTAETIGT = "preflight_bestaetigt"
CV_PREFLIGHT_FEHLGESCHLAGEN = "preflight_fehlgeschlagen"
# Tracking-Voll-Lauf (Story 8.2): der Preflight endete bisher in Sackgassen.
CV_TRACKING_LAEUFT = "tracking_laeuft"
CV_TRACKING_FERTIG = "tracking_fertig"
CV_TRACKING_FEHLGESCHLAGEN = "tracking_fehlgeschlagen"
CV_TRACKING_ABGEBROCHEN = "tracking_abgebrochen"
CV_ZUSTAENDE = (
    CV_PREFLIGHT_LAEUFT,
    CV_PREFLIGHT_BESTANDEN,
    CV_PREFLIGHT_WARNUNG,
    CV_PREFLIGHT_BESTAETIGT,
    CV_PREFLIGHT_FEHLGESCHLAGEN,
    CV_TRACKING_LAEUFT,
    CV_TRACKING_FERTIG,
    CV_TRACKING_FEHLGESCHLAGEN,
    CV_TRACKING_ABGEBROCHEN,
)
# Jeder neue Zustand braucht eine NEUE Migrationsstufe: die CHECK-Listen in
# den bestehenden Migrationen sind eingefrorene Literale und wachsen nie mit.
# Erlaubte Uebergaenge: der Check laeuft, endet in genau einem der drei
# Ergebnisse, eine Warnung laesst sich bestaetigen (AC-4) und ein
# Fehlschlag laesst sich neu starten (AC-6). Alles andere ist ein Fehler.
# Der Voll-Lauf startet nur aus bestandenem oder bestaetigtem Preflight
# (AD-6, Story 8.2 AC-2), aus preflight_warnung heraus nicht. Fehlschlag,
# Abbruch und ein fertiger Lauf sind neu startbar (AC-3, AC-4).
CV_UEBERGAENGE: dict[str, frozenset[str]] = {
    CV_PREFLIGHT_LAEUFT: frozenset(
        {CV_PREFLIGHT_BESTANDEN, CV_PREFLIGHT_WARNUNG, CV_PREFLIGHT_FEHLGESCHLAGEN}
    ),
    CV_PREFLIGHT_BESTANDEN: frozenset({CV_TRACKING_LAEUFT}),
    CV_PREFLIGHT_WARNUNG: frozenset({CV_PREFLIGHT_BESTAETIGT}),
    CV_PREFLIGHT_BESTAETIGT: frozenset({CV_TRACKING_LAEUFT}),
    CV_PREFLIGHT_FEHLGESCHLAGEN: frozenset({CV_PREFLIGHT_LAEUFT}),
    CV_TRACKING_LAEUFT: frozenset(
        {CV_TRACKING_FERTIG, CV_TRACKING_FEHLGESCHLAGEN, CV_TRACKING_ABGEBROCHEN}
    ),
    CV_TRACKING_FERTIG: frozenset({CV_TRACKING_LAEUFT}),
    CV_TRACKING_FEHLGESCHLAGEN: frozenset({CV_TRACKING_LAEUFT}),
    CV_TRACKING_ABGEBROCHEN: frozenset({CV_TRACKING_LAEUFT}),
}

DecisionKey = tuple[str, str, str]  # (source, source_entity_id, entity_type)


class UserStoreError(ValueError):
    """app.db ist unlesbar, zu neu oder verletzt den Schema-Kontrakt."""


@dataclass(frozen=True)
class MappingDecision:
    """Eine append-only-Zeile aus ``mapping_decisions`` (Audit-Trail)."""

    id: int
    entity_type: str
    source: str
    source_entity_id: str
    action: str
    canonical_id: str | None
    created_at: str
    decided_by: str

    @property
    def key(self) -> DecisionKey:
        return (self.source, self.source_entity_id, self.entity_type)


def userstore_path(data_dir: Path) -> Path:
    return data_dir / USERSTORE_FILENAME


def _migrate_to_1(con: sqlite3.Connection) -> None:
    # DDL idempotent (IF NOT EXISTS): repariert auch einen Crash-Zustand,
    # in dem die Tabelle schon existiert, aber user_version noch 0 ist.
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS mapping_decisions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entity_type TEXT NOT NULL
                CHECK (entity_type IN ('player', 'club', 'game')),
            source TEXT NOT NULL,
            source_entity_id TEXT NOT NULL,
            action TEXT NOT NULL
                CHECK (action IN ('bestaetigt', 'abgelehnt', 'manuell')),
            canonical_id TEXT,
            created_at TEXT NOT NULL,
            decided_by TEXT NOT NULL DEFAULT 'app'
        )
        """
    )
    con.execute(
        "CREATE INDEX IF NOT EXISTS idx_mapping_decisions_key "
        "ON mapping_decisions (source, source_entity_id, entity_type)"
    )


def _migrate_to_2(con: sqlite3.Connection) -> None:
    # Append-only auch DB-seitig: UPDATE und DELETE brechen hart ab,
    # unabhaengig davon, wer die Datei oeffnet.
    con.execute(
        """
        CREATE TRIGGER IF NOT EXISTS trg_mapping_decisions_no_update
        BEFORE UPDATE ON mapping_decisions
        BEGIN
            SELECT RAISE(ABORT, 'append-only');
        END
        """
    )
    con.execute(
        """
        CREATE TRIGGER IF NOT EXISTS trg_mapping_decisions_no_delete
        BEFORE DELETE ON mapping_decisions
        BEGIN
            SELECT RAISE(ABORT, 'append-only');
        END
        """
    )


def _migrate_to_3(con: sqlite3.Connection) -> None:
    # CV-Analysen (Story 8.1). Anders als mapping_decisions NICHT append-only:
    # der Zustand aendert sich ueber den Lebenszyklus und AC-7 verlangt
    # echtes Loeschen — deshalb keine no_update/no_delete-Trigger.
    # CHECK-Liste als eingefrorenes Literal (Stand Story 8.1): wuerde sie aus
    # CV_ZUSTAENDE interpoliert, aenderte jede Zustandserweiterung diese
    # bestehende Stufe rueckwirkend.
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS cv_analysen (
            analyse_id        TEXT PRIMARY KEY,
            dateiname         TEXT NOT NULL,
            groesse_bytes     INTEGER NOT NULL,
            dauer_s           REAL NOT NULL,
            container_format  TEXT NOT NULL,
            zustand           TEXT NOT NULL CHECK (zustand IN (
                                  'preflight_laeuft', 'preflight_bestanden',
                                  'preflight_warnung', 'preflight_bestaetigt',
                                  'preflight_fehlgeschlagen')),
            preflight_job_id  TEXT,
            befund_json       TEXT,
            grund             TEXT,
            angelegt_utc      TEXT NOT NULL,
            geaendert_utc     TEXT NOT NULL
        )
        """
    )
    con.execute(
        "CREATE INDEX IF NOT EXISTS idx_cv_analysen_angelegt "
        "ON cv_analysen (angelegt_utc DESC)"
    )


def _migrate_to_4(con: sqlite3.Connection) -> None:
    # Story 8.2: die vier Tracking-Zustaende gehoeren in den CHECK-Constraint
    # und der Voll-Lauf braucht seine eigene Job-Referenz. SQLite kann einen
    # CHECK-Constraint nicht per ALTER TABLE aendern, deshalb Tabellen-Neubau
    # statt Spalten-Anbau: neu anlegen, Zeilen kopieren, alte droppen,
    # umbenennen, Index neu anlegen (der alte faellt mit der Tabelle).
    # CHECK-Liste als eingefrorenes Literal (Stand Story 8.2): kuenftige
    # Zustaende bekommen eine neue Stufe, diese hier bleibt unveraendert.
    con.execute("DROP TABLE IF EXISTS cv_analysen_neu")
    con.execute(
        """
        CREATE TABLE cv_analysen_neu (
            analyse_id        TEXT PRIMARY KEY,
            dateiname         TEXT NOT NULL,
            groesse_bytes     INTEGER NOT NULL,
            dauer_s           REAL NOT NULL,
            container_format  TEXT NOT NULL,
            zustand           TEXT NOT NULL CHECK (zustand IN (
                                  'preflight_laeuft', 'preflight_bestanden',
                                  'preflight_warnung', 'preflight_bestaetigt',
                                  'preflight_fehlgeschlagen',
                                  'tracking_laeuft', 'tracking_fertig',
                                  'tracking_fehlgeschlagen',
                                  'tracking_abgebrochen')),
            preflight_job_id  TEXT,
            befund_json       TEXT,
            grund             TEXT,
            angelegt_utc      TEXT NOT NULL,
            geaendert_utc     TEXT NOT NULL,
            tracking_job_id   TEXT
        )
        """
    )
    con.execute(
        "INSERT INTO cv_analysen_neu (analyse_id, dateiname, groesse_bytes, dauer_s, "
        "container_format, zustand, preflight_job_id, befund_json, grund, "
        "angelegt_utc, geaendert_utc) "
        "SELECT analyse_id, dateiname, groesse_bytes, dauer_s, container_format, "
        "zustand, preflight_job_id, befund_json, grund, angelegt_utc, geaendert_utc "
        "FROM cv_analysen"
    )
    con.execute("DROP TABLE cv_analysen")
    con.execute("ALTER TABLE cv_analysen_neu RENAME TO cv_analysen")
    con.execute(
        "CREATE INDEX IF NOT EXISTS idx_cv_analysen_angelegt "
        "ON cv_analysen (angelegt_utc DESC)"
    )


def _migrate_to_5(con: sqlite3.Connection) -> None:
    # Manuelle Team-Korrekturen (Story 8.5). Rein additiv wie _migrate_to_3:
    # eine neue Tabelle plus Index, IF NOT EXISTS, kein Tabellen-Neubau. Die
    # Korrektur bindet an (analyse_id, lauf_utc, track_id): ein Neu-Lauf vergibt
    # ein neues lauf_utc und neue Track-IDs, die alte Korrektur ist dann beim
    # Lesen nicht mehr anwendbar (AR-11). Kein Personenbezug: nur die anonyme,
    # lauf-lokale track_id und das generische Ziel-Team (a/b). Die CHECK-Liste
    # ist ein eingefrorenes Literal ('a','b'), nie aus einer Python-Konstante
    # interpoliert — sonst aenderte eine kuenftige Team-Erweiterung diese Stufe
    # rueckwirkend.
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS cv_korrektur (
            analyse_id    TEXT NOT NULL,
            lauf_utc      TEXT NOT NULL,
            track_id      INTEGER NOT NULL,
            neues_team    TEXT NOT NULL CHECK (neues_team IN ('a', 'b')),
            angelegt_utc  TEXT NOT NULL,
            geaendert_utc TEXT NOT NULL,
            PRIMARY KEY (analyse_id, lauf_utc, track_id)
        )
        """
    )
    con.execute(
        "CREATE INDEX IF NOT EXISTS idx_cv_korrektur_analyse "
        "ON cv_korrektur (analyse_id)"
    )


# Migrationskette (AR-6): streng aufsteigend, jede Stufe genau einmal.
# Neue Stufen werden hinten angehaengt, bestehende nie veraendert.
_MIGRATIONS: list[tuple[int, Callable[[sqlite3.Connection], None]]] = [
    (1, _migrate_to_1),
    (2, _migrate_to_2),
    (3, _migrate_to_3),
    (4, _migrate_to_4),
    (5, _migrate_to_5),
]


def _read_user_version(con: sqlite3.Connection) -> int:
    return int(con.execute("PRAGMA user_version").fetchone()[0])


def _too_new_error(found: int) -> UserStoreError:
    return UserStoreError(
        f"Nutzer-Store app.db traegt Schema-Version {found}, diese "
        f"App-Version kennt nur Version {USERSTORE_VERSION}. Bitte die "
        "App-Version aktualisieren; die Datei wird nicht angefasst."
    )


def connect_for_api(data_dir: Path) -> sqlite3.Connection:
    """Oeffnet app.db fuer die API: legt an und migriert (einziger Schreiber).

    Wirft UserStoreError mit deutscher Meldung, wenn die Datei eine
    unbekannt neue user_version traegt oder nicht beschreibbar ist.
    """
    path = userstore_path(data_dir)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # isolation_level=None: kein Legacy-Autocommit-Modus. Der Python-
        # Default startet vor DDL/PRAGMA keine Transaktion, die Migration
        # liefe sonst ohne echte Transaktionsklammer.
        con = sqlite3.connect(path, isolation_level=None)
    except (OSError, sqlite3.Error) as exc:
        raise UserStoreError(
            f"Nutzer-Store {path} laesst sich nicht oeffnen oder anlegen: {exc}"
        ) from exc
    try:
        version = _read_user_version(con)
        if version > USERSTORE_VERSION:
            raise _too_new_error(version)
        for target, migration in _MIGRATIONS:
            if version >= target:
                continue
            # Migration und Versions-Bump atomar unter der Schreibsperre:
            # BEGIN IMMEDIATE serialisiert parallele Starts, der Re-Check
            # unter der Sperre verhindert doppelte Migrationslaeufe, bei
            # Abbruch rollt alles zurueck (user_version bleibt alt).
            con.execute("BEGIN IMMEDIATE")
            try:
                if _read_user_version(con) < target:
                    migration(con)
                    con.execute(f"PRAGMA user_version = {int(target)}")
                con.execute("COMMIT")
            except BaseException:
                con.execute("ROLLBACK")
                raise
            version = target
    except sqlite3.Error as exc:
        con.close()
        raise UserStoreError(f"Nutzer-Store {path}: Migration fehlgeschlagen: {exc}") from exc
    except UserStoreError:
        con.close()
        raise
    return con


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def insert_decision(
    con: sqlite3.Connection,
    *,
    entity_type: str,
    source: str,
    source_entity_id: str,
    action: str,
    canonical_id: str | None,
    decided_by: str = "app",
) -> MappingDecision:
    """Haengt eine Entscheidung append-only an (nur die API ruft das auf)."""
    if entity_type not in ENTITY_TYPES:
        raise UserStoreError(
            f"Unbekannter Entitaets-Typ '{entity_type}'. "
            f"Erlaubt: {', '.join(ENTITY_TYPES)}."
        )
    if not str(source).strip():
        raise UserStoreError("Eine Entscheidung braucht eine nicht-leere Quelle (source).")
    if not str(source_entity_id).strip():
        raise UserStoreError(
            "Eine Entscheidung braucht eine nicht-leere Quell-ID (source_entity_id)."
        )
    if action not in ACTIONS:
        raise UserStoreError(
            f"Unbekannte Aktion '{action}'. Erlaubt: {', '.join(ACTIONS)}."
        )
    if action == ACTION_ABGELEHNT and canonical_id is not None:
        raise UserStoreError("Aktion 'abgelehnt' traegt keine kanonische ID.")
    if action != ACTION_ABGELEHNT and (canonical_id is None or not str(canonical_id).strip()):
        raise UserStoreError(f"Aktion '{action}' braucht eine kanonische ID.")
    created_at = utc_now_iso()
    try:
        with con:
            cursor = con.execute(
                "INSERT INTO mapping_decisions "
                "(entity_type, source, source_entity_id, action, canonical_id, "
                "created_at, decided_by) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    entity_type,
                    source,
                    str(source_entity_id),
                    action,
                    None if canonical_id is None else str(canonical_id),
                    created_at,
                    decided_by,
                ),
            )
    except sqlite3.Error as exc:
        raise UserStoreError(
            f"Nutzer-Store: Entscheidung laesst sich nicht speichern: {exc}"
        ) from exc
    return MappingDecision(
        id=int(cursor.lastrowid),
        entity_type=entity_type,
        source=source,
        source_entity_id=str(source_entity_id),
        action=action,
        canonical_id=None if canonical_id is None else str(canonical_id),
        created_at=created_at,
        decided_by=decided_by,
    )


_DECISION_COLUMNS = (
    "id, entity_type, source, source_entity_id, action, canonical_id, "
    "created_at, decided_by"
)


def _row_to_decision(row: tuple) -> MappingDecision:
    return MappingDecision(
        id=int(row[0]),
        entity_type=row[1],
        source=row[2],
        source_entity_id=row[3],
        action=row[4],
        canonical_id=row[5],
        created_at=row[6],
        decided_by=row[7],
    )


def latest_decisions(con: sqlite3.Connection) -> dict[DecisionKey, MappingDecision]:
    """Juengste Entscheidung je Schluessel (id monoton, append-only)."""
    try:
        rows = con.execute(
            f"SELECT {_DECISION_COLUMNS} FROM mapping_decisions "
            "WHERE id IN (SELECT max(id) FROM mapping_decisions "
            "GROUP BY source, source_entity_id, entity_type)"
        ).fetchall()
    except sqlite3.Error as exc:
        raise UserStoreError(f"Nutzer-Store ist nicht lesbar: {exc}") from exc
    decisions = (_row_to_decision(row) for row in rows)
    return {d.key: d for d in decisions}


def all_decisions(con: sqlite3.Connection) -> list[MappingDecision]:
    """Voller Audit-Trail in Einfuege-Reihenfolge."""
    try:
        rows = con.execute(
            f"SELECT {_DECISION_COLUMNS} FROM mapping_decisions ORDER BY id"
        ).fetchall()
    except sqlite3.Error as exc:
        raise UserStoreError(f"Nutzer-Store ist nicht lesbar: {exc}") from exc
    return [_row_to_decision(row) for row in rows]


def read_latest_decisions(data_dir: Path) -> dict[DecisionKey, MappingDecision]:
    """Rueckkanal fuer die Pipeline: strikt read-only (AR-6).

    Fehlende Datei = definierter leerer Rueckkanal. Eine user_version
    oberhalb der bekannten Kette bricht mit UserStoreError (Befund) ab —
    die Pipeline darf einen neueren Store nie stillschweigend ignorieren.
    """
    path = userstore_path(data_dir)
    if not path.exists():
        return {}
    try:
        # mode=ro erzwingt read-only auf SQLite-Ebene: die Pipeline kann den
        # Store auch bei einem Programmierfehler nicht veraendern.
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    except sqlite3.Error as exc:
        raise UserStoreError(
            f"Nutzer-Store {path} laesst sich nicht read-only oeffnen: {exc}"
        ) from exc
    try:
        version = _read_user_version(con)
        if version > USERSTORE_VERSION:
            raise _too_new_error(version)
        if version == 0:
            # Angelegte, aber nie migrierte Datei: leerer Rueckkanal.
            return {}
        return latest_decisions(con)
    except sqlite3.Error as exc:
        raise UserStoreError(f"Nutzer-Store {path} ist nicht lesbar: {exc}") from exc
    finally:
        con.close()


# --- CV-Analysen (Story 8.1) ------------------------------------------------
#
# Nur die API schreibt hier (AR-6): der Preflight-Job meldet sein Ergebnis
# ueber befund.json plus Job-Status, die API zieht die Zeile nach.


@dataclass(frozen=True)
class CvAnalyse:
    """Eine Zeile aus ``cv_analysen``: eine hochgeladene Videoanalyse."""

    analyse_id: str
    dateiname: str
    groesse_bytes: int
    dauer_s: float
    container_format: str
    zustand: str
    preflight_job_id: str | None
    befund_json: str | None
    grund: str | None
    angelegt_utc: str
    geaendert_utc: str
    tracking_job_id: str | None = None


_CV_COLUMNS = (
    "analyse_id, dateiname, groesse_bytes, dauer_s, container_format, zustand, "
    "preflight_job_id, befund_json, grund, angelegt_utc, geaendert_utc, tracking_job_id"
)


def _row_to_cv_analyse(row: tuple) -> CvAnalyse:
    return CvAnalyse(
        analyse_id=row[0],
        dateiname=row[1],
        groesse_bytes=int(row[2]),
        dauer_s=float(row[3]),
        container_format=row[4],
        zustand=row[5],
        preflight_job_id=row[6],
        befund_json=row[7],
        grund=row[8],
        angelegt_utc=row[9],
        geaendert_utc=row[10],
        tracking_job_id=row[11],
    )


def insert_cv_analyse(
    con: sqlite3.Connection,
    *,
    analyse_id: str,
    dateiname: str,
    groesse_bytes: int,
    dauer_s: float,
    container_format: str,
    preflight_job_id: str | None = None,
) -> CvAnalyse:
    """Legt die Analyse-Zeile an (Zustand ``preflight_laeuft``, AR-7: vor dem Job-Start)."""
    if not str(analyse_id).strip():
        raise UserStoreError("Eine Analyse braucht eine nicht-leere Analyse-ID.")
    if groesse_bytes < 0 or dauer_s < 0:
        raise UserStoreError("Groesse und Dauer einer Analyse duerfen nicht negativ sein.")
    jetzt = utc_now_iso()
    try:
        with con:
            con.execute(
                f"INSERT INTO cv_analysen ({_CV_COLUMNS}) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    analyse_id,
                    dateiname,
                    int(groesse_bytes),
                    float(dauer_s),
                    container_format,
                    CV_PREFLIGHT_LAEUFT,
                    preflight_job_id,
                    None,
                    None,
                    jetzt,
                    jetzt,
                    None,
                ),
            )
    except sqlite3.IntegrityError as exc:
        raise UserStoreError(
            f"Analyse {analyse_id} existiert bereits im Nutzer-Store: {exc}"
        ) from exc
    except sqlite3.Error as exc:
        raise UserStoreError(f"Nutzer-Store: Analyse laesst sich nicht anlegen: {exc}") from exc
    return CvAnalyse(
        analyse_id=analyse_id,
        dateiname=dateiname,
        groesse_bytes=int(groesse_bytes),
        dauer_s=float(dauer_s),
        container_format=container_format,
        zustand=CV_PREFLIGHT_LAEUFT,
        preflight_job_id=preflight_job_id,
        befund_json=None,
        grund=None,
        angelegt_utc=jetzt,
        geaendert_utc=jetzt,
    )


def list_cv_analysen(con: sqlite3.Connection) -> list[CvAnalyse]:
    """Alle Analysen, neueste zuerst."""
    try:
        rows = con.execute(
            f"SELECT {_CV_COLUMNS} FROM cv_analysen ORDER BY angelegt_utc DESC, analyse_id DESC"
        ).fetchall()
    except sqlite3.Error as exc:
        raise UserStoreError(f"Nutzer-Store ist nicht lesbar: {exc}") from exc
    return [_row_to_cv_analyse(row) for row in rows]


def get_cv_analyse(con: sqlite3.Connection, analyse_id: str) -> CvAnalyse | None:
    try:
        row = con.execute(
            f"SELECT {_CV_COLUMNS} FROM cv_analysen WHERE analyse_id = ?", (analyse_id,)
        ).fetchone()
    except sqlite3.Error as exc:
        raise UserStoreError(f"Nutzer-Store ist nicht lesbar: {exc}") from exc
    return None if row is None else _row_to_cv_analyse(row)


def set_cv_analyse_zustand(
    con: sqlite3.Connection,
    analyse_id: str,
    zustand: str,
    *,
    befund_json: str | None = None,
    grund: str | None = None,
    preflight_job_id: str | None = None,
    tracking_job_id: str | None = None,
) -> CvAnalyse:
    """Setzt den Zustand entlang der erlaubten Uebergaenge (CV_UEBERGAENGE).

    Nicht mitgegebene Felder bleiben stehen. Ausnahme: der Neustart nach
    einem Fehlschlag raeumt Grund und Befund weg, sonst waere der alte
    Fehlertext neben einem laufenden Check zu sehen. Dieselbe Regel gilt
    fuer den Start des Voll-Laufs: er raeumt den Grund des vorherigen
    Tracking-Laufs weg, der Preflight-Befund bleibt (er gehoert zum Video,
    nicht zum Lauf).
    """
    if zustand not in CV_ZUSTAENDE:
        raise UserStoreError(
            f"Unbekannter Zustand '{zustand}'. Erlaubt: {', '.join(CV_ZUSTAENDE)}."
        )
    aktuell = get_cv_analyse(con, analyse_id)
    if aktuell is None:
        raise UserStoreError(f"Unbekannte Analyse '{analyse_id}'.")
    if zustand != aktuell.zustand and zustand not in CV_UEBERGAENGE[aktuell.zustand]:
        raise UserStoreError(
            f"Zustandswechsel von '{aktuell.zustand}' nach '{zustand}' ist nicht "
            "vorgesehen."
        )
    neustart = aktuell.zustand == CV_PREFLIGHT_FEHLGESCHLAGEN and zustand == CV_PREFLIGHT_LAEUFT
    tracking_start = zustand == CV_TRACKING_LAEUFT
    neuer_befund = befund_json if befund_json is not None else (None if neustart else aktuell.befund_json)
    neuer_grund = (
        grund if grund is not None else (None if neustart or tracking_start else aktuell.grund)
    )
    neue_job_id = preflight_job_id if preflight_job_id is not None else aktuell.preflight_job_id
    neue_tracking_job_id = (
        tracking_job_id if tracking_job_id is not None else aktuell.tracking_job_id
    )
    jetzt = utc_now_iso()
    try:
        with con:
            con.execute(
                "UPDATE cv_analysen SET zustand = ?, befund_json = ?, grund = ?, "
                "preflight_job_id = ?, tracking_job_id = ?, geaendert_utc = ? "
                "WHERE analyse_id = ?",
                (
                    zustand,
                    neuer_befund,
                    neuer_grund,
                    neue_job_id,
                    neue_tracking_job_id,
                    jetzt,
                    analyse_id,
                ),
            )
    except sqlite3.Error as exc:
        raise UserStoreError(f"Nutzer-Store: Zustand laesst sich nicht setzen: {exc}") from exc
    return replace(
        aktuell,
        zustand=zustand,
        befund_json=neuer_befund,
        grund=neuer_grund,
        preflight_job_id=neue_job_id,
        tracking_job_id=neue_tracking_job_id,
        geaendert_utc=jetzt,
    )


def delete_cv_analyse(con: sqlite3.Connection, analyse_id: str) -> bool:
    """Loescht die Zeile (AC-7: Zeile zuerst, Dateien danach). True = geloescht.

    Loescht in derselben Transaktion die Team-Korrekturen der Analyse mit: die
    Roh-Artefakte samt Track-IDs verschwinden, verwaiste cv_korrektur-Zeilen
    haetten sonst keinen Bezug mehr und wuechsen unbegrenzt (Story 8.5)."""
    try:
        with con:
            con.execute("DELETE FROM cv_korrektur WHERE analyse_id = ?", (analyse_id,))
            cursor = con.execute("DELETE FROM cv_analysen WHERE analyse_id = ?", (analyse_id,))
    except sqlite3.Error as exc:
        raise UserStoreError(f"Nutzer-Store: Analyse laesst sich nicht loeschen: {exc}") from exc
    return cursor.rowcount > 0


# --- Manuelle Team-Korrekturen (Story 8.5) ----------------------------------
#
# Der einzige persistierte Zustand einer Korrektur (AR-6: nur die API schreibt).
# Die Ergebnisansicht liest die Zeilen, partitioniert nach manifest.lauf_utc und
# wendet die anwendbaren in-memory an — kein Roh-Artefakt wird veraendert.
# Kein Personenbezug: nur die anonyme, lauf-lokale track_id und das generische
# Ziel-Team (a/b), nie player_id, Trikotnummer oder Name (AR-5).

# Ziel-Teams der Korrektur. NUR fuer die Python-Validierung: der SQL-CHECK in
# _migrate_to_5 traegt das Literal ('a','b') eingefroren, es wird nie aus dieser
# Konstante interpoliert.
CV_KORREKTUR_TEAMS = ("a", "b")


@dataclass(frozen=True)
class CvKorrektur:
    """Eine Zeile aus ``cv_korrektur``: die neue Team-Zuordnung eines Tracks."""

    analyse_id: str
    lauf_utc: str
    track_id: int
    neues_team: str
    angelegt_utc: str
    geaendert_utc: str


_KORREKTUR_COLUMNS = "analyse_id, lauf_utc, track_id, neues_team, angelegt_utc, geaendert_utc"


def _row_to_cv_korrektur(row: tuple) -> CvKorrektur:
    return CvKorrektur(
        analyse_id=row[0],
        lauf_utc=row[1],
        track_id=int(row[2]),
        neues_team=row[3],
        angelegt_utc=row[4],
        geaendert_utc=row[5],
    )


def setze_cv_korrektur(
    con: sqlite3.Connection,
    *,
    analyse_id: str,
    lauf_utc: str,
    track_id: int,
    neues_team: str,
) -> CvKorrektur:
    """Upsert einer Team-Korrektur unter (analyse_id, lauf_utc, track_id).

    Ein zweites Setzen desselben Tracks ueberschreibt ``neues_team`` und
    aktualisiert ``geaendert_utc``, ``angelegt_utc`` bleibt der erste Stempel.
    """
    if neues_team not in CV_KORREKTUR_TEAMS:
        raise UserStoreError(
            f"Unbekanntes Team '{neues_team}'. Erlaubt: {', '.join(CV_KORREKTUR_TEAMS)}."
        )
    if not str(analyse_id).strip() or not str(lauf_utc).strip():
        raise UserStoreError("Eine Korrektur braucht eine Analyse-ID und ein lauf_utc.")
    jetzt = utc_now_iso()
    try:
        with con:
            con.execute(
                f"INSERT INTO cv_korrektur ({_KORREKTUR_COLUMNS}) "
                "VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT (analyse_id, lauf_utc, track_id) DO UPDATE SET "
                "neues_team = excluded.neues_team, geaendert_utc = excluded.geaendert_utc",
                (analyse_id, lauf_utc, int(track_id), neues_team, jetzt, jetzt),
            )
            row = con.execute(
                f"SELECT {_KORREKTUR_COLUMNS} FROM cv_korrektur "
                "WHERE analyse_id = ? AND lauf_utc = ? AND track_id = ?",
                (analyse_id, lauf_utc, int(track_id)),
            ).fetchone()
    except sqlite3.Error as exc:
        raise UserStoreError(
            f"Nutzer-Store: Team-Korrektur laesst sich nicht speichern: {exc}"
        ) from exc
    return _row_to_cv_korrektur(row)


def loesche_cv_korrektur(
    con: sqlite3.Connection,
    *,
    analyse_id: str,
    lauf_utc: str,
    track_id: int,
) -> bool:
    """Loescht die Korrektur eines Tracks (Zuruecksetzen). True = geloescht."""
    try:
        with con:
            cursor = con.execute(
                "DELETE FROM cv_korrektur "
                "WHERE analyse_id = ? AND lauf_utc = ? AND track_id = ?",
                (analyse_id, lauf_utc, int(track_id)),
            )
    except sqlite3.Error as exc:
        raise UserStoreError(
            f"Nutzer-Store: Team-Korrektur laesst sich nicht loeschen: {exc}"
        ) from exc
    return cursor.rowcount > 0


def lies_cv_korrekturen(con: sqlite3.Connection, analyse_id: str) -> list[CvKorrektur]:
    """Alle Korrekturen einer Analyse ueber alle Laeufe (jedes lauf_utc)."""
    try:
        rows = con.execute(
            f"SELECT {_KORREKTUR_COLUMNS} FROM cv_korrektur WHERE analyse_id = ? "
            "ORDER BY lauf_utc, track_id",
            (analyse_id,),
        ).fetchall()
    except sqlite3.Error as exc:
        raise UserStoreError(f"Nutzer-Store ist nicht lesbar: {exc}") from exc
    return [_row_to_cv_korrektur(row) for row in rows]
