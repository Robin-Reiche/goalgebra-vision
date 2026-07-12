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
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

USERSTORE_FILENAME = "app.db"
USERSTORE_VERSION = 2

ACTION_BESTAETIGT = "bestaetigt"
ACTION_ABGELEHNT = "abgelehnt"
ACTION_MANUELL = "manuell"
ACTIONS = (ACTION_BESTAETIGT, ACTION_ABGELEHNT, ACTION_MANUELL)

ENTITY_TYPES = ("player", "club", "game")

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


# Migrationskette (AR-6): streng aufsteigend, jede Stufe genau einmal.
# Neue Stufen werden hinten angehaengt, bestehende nie veraendert.
_MIGRATIONS: list[tuple[int, Callable[[sqlite3.Connection], None]]] = [
    (1, _migrate_to_1),
    (2, _migrate_to_2),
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
