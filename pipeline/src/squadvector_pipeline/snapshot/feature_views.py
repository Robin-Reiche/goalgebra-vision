"""Feature-Views je Positionsgruppe im ml-Namensraum (Story 10.2).

Was diese Story liefert, ist der MECHANISMUS plus die Leakage-Sperre, damit
Epic 4 die Views nur fuellt statt erfindet und die Anti-Leakage-Invariante von
Anfang an erzwungen ist. Die finale Feature-Auswahl je Position bleibt Epic 4;
hier entstehen minimale Ruempfe (gemeinsame Zaehler und Quoten je Gruppe).

Anti-Leakage (Design Notes): alle Feature-Views bauen AUSSCHLIESSLICH ueber die
kuratierte Basis-View ``ml.feature_base``, die ihrerseits nur aus
``stats.player_match_stats`` liest — dort steht KEIN Sofascore-Rating (das liegt
physisch getrennt in ``stats.player_match_rating_ref``) und KEINE Ergebnisgroesse
(kein Join auf core.game). ``pruefe_feature_leakage`` erzwingt das STATISCH und
zweifach: (1) ein Inhalts-Scan des gespeicherten View-SQL bricht bei einem Join
auf die rating_ref-Tabelle oder einer Sperrlisten-Groesse (Gegentore,
Tordifferenz, Endstand, Rating); (2) ein STRUKTUR-Beweis erzwingt, dass jede
ml-View ausser ``feature_base`` ausschliesslich ueber ``ml.feature_base`` baut
und ``feature_base`` nur ueber ``stats.player_match_stats``. Damit ist rating_ref
oder eine Ergebnisgroesse auch ueber eine Zwischen-View in einem ANDEREN Schema
unerreichbar — der direkte Inhalts-Scan allein saehe die nicht (M2).
"""

from __future__ import annotations

import logging
import re
from typing import Any

import duckdb

from . import SnapshotError

log = logging.getLogger("squadvector.snapshot")

RATING_REF_TABELLE = "player_match_rating_ref"

# Struktureller Anti-Leakage-Beweis (M2): feature_base ist die einzige ml-View,
# die aus stats.* liest (genau aus player_match_stats), jede andere ml-View liest
# ausschliesslich aus ml.feature_base. feature_base traegt per Konstruktion kein
# Rating und keine Ergebnisgroesse, also ist Leakage strukturell ausgeschlossen.
BASIS_VIEW = "feature_base"
BASIS_QUELLE = "stats.player_match_stats"

# Schema-qualifizierte Objekt-Referenzen: nur die vier DB-Schemata zaehlen,
# Spalten ueber Tabellen-Aliase (g.game_id) tragen kein Schema-Praefix.
_OBJEKT_REF = re.compile(r"(?<![a-z0-9_])(core|stats|meta|ml)\.([a-z_][a-z0-9_]*)", re.I)

# Spalten der Basis-View: Kontext plus alle Statistik-Spalten von
# stats.player_match_stats OHNE Herkunft/Rating/Ergebnis. Die Liste wird aus
# player_stats importiert, damit sie eine Quelle bleibt.
from .player_stats import STAT_SPALTEN  # noqa: E402

BASIS_KONTEXT = (
    "game_id",
    "player_id",
    "club_id",
    "heim",
    "competition_id",
    "season",
    "positionsgruppe",
    "typ",
    "datenbasis",
    "unter_rating_minuten",
    "quelle",
)


def _fail(message: str) -> SnapshotError:
    return SnapshotError(f"configs/domain.yaml: {message}")


def validate_feature_views_config(domain: dict[str, Any]) -> dict[str, Any]:
    """Validiert die Feature-View-Sperrliste (Anti-Leakage)."""
    section = domain.get("feature_views")
    if not isinstance(section, dict):
        raise _fail("Abschnitt 'feature_views' fehlt oder ist kein Mapping.")
    unknown = sorted(str(k) for k in section if k != "sperrliste")
    if unknown:
        raise _fail(f"feature_views.{unknown[0]} ist unbekannt. Erlaubt: sperrliste.")
    sperrliste = section.get("sperrliste")
    if (
        not isinstance(sperrliste, list)
        or not sperrliste
        or not all(isinstance(s, str) and s.strip() for s in sperrliste)
    ):
        raise _fail("feature_views.sperrliste muss eine nicht-leere Liste von Groessen sein.")
    return section


def run_feature_views_step(
    db_path: Any, positionsgruppen: dict[str, Any], feature_views: dict[str, Any]
) -> dict[str, Any]:
    """Legt die Feature-Views an und prueft die Leakage-Sperre.

    Eine Verletzung der Sperre ist KEINE Degradation, sondern ein Build-Abbruch
    (SnapshotError propagiert): Epic 4 darf die Views nie mit Ergebnisleakage
    fuellen.
    """
    enum = [str(g) for g in positionsgruppen["enum"]]
    sperrliste = [str(s) for s in feature_views["sperrliste"]]
    try:
        con = duckdb.connect(str(db_path))
    except duckdb.Error as exc:
        raise SnapshotError(
            f"Feature-Views: Staging-DB {db_path} laesst sich nicht oeffnen: {exc}"
        ) from exc
    try:
        _lege_basis_view_an(con)
        for gruppe in enum:
            _lege_gruppen_view_an(con, gruppe)
        _lege_report_view_an(con)
        pruefe_feature_leakage(con, sperrliste)
    except duckdb.Error as exc:
        raise SnapshotError(f"Feature-Views: Staging-DB-Fehler: {exc}") from exc
    finally:
        con.close()
    log.info(
        "Feature-Views: ml.feature_base plus %d Gruppen-View(s) angelegt, "
        "Leakage-Sperre bestanden (%d Sperr-Groesse(n) geprueft).",
        len(enum),
        len(sperrliste),
    )
    return {"gruppen": len(enum), "sperrliste": len(sperrliste)}


def _lege_basis_view_an(con: duckdb.DuckDBPyConnection) -> None:
    """Kuratierte Basis-View: nur sichere Spalten aus player_match_stats.

    Kein Join auf core.game (Ergebnisgroessen bleiben unerreichbar), kein
    Rating (liegt in der getrennten rating_ref-Tabelle). competition_id und
    season stehen denormalisiert in player_match_stats — deshalb braucht die
    Basis-View core.game nicht.
    """
    spalten = ", ".join([*BASIS_KONTEXT, *STAT_SPALTEN])
    con.execute(
        f"CREATE OR REPLACE VIEW ml.feature_base AS "
        f"SELECT {spalten} FROM stats.player_match_stats"
    )


def _lege_gruppen_view_an(con: duckdb.DuckDBPyConnection, gruppe: str) -> None:
    """Minimaler Feature-Rumpf je Positionsgruppe (Zaehler und Quoten).

    Filter ueber die Datenbasis-Spalte (nur mit-xg): so mischt keine View die
    xG-Quellen. Pool-Bezug ueber competition_id/season/positionsgruppe.
    Herkunfts-Spalte je Zeile (quelle). Epic 4 schaerft die Spalten.
    """
    # gruppe kommt aus dem validierten Positionsgruppen-Enum (Buchstaben-Codes),
    # ist also praktisch ungefaehrlich — trotzdem konsistent behandeln: der
    # Identifier gequotet, das SQL-Literal mit verdoppelten Quotes escaped (N6).
    name = f'"feature_{gruppe.lower()}"'
    gruppe_lit = str(gruppe).replace("'", "''")
    con.execute(
        f"CREATE OR REPLACE VIEW ml.{name} AS "
        "SELECT game_id, player_id, competition_id, season, positionsgruppe, "
        "datenbasis, minuten_gespielt, "
        "paesse_gesamt, paesse_angekommen, "
        "CAST(paesse_angekommen AS DOUBLE) / nullif(paesse_gesamt, 0) AS pass_quote, "
        "zweikaempfe_gewonnen, zweikaempfe_verloren, "
        "CAST(zweikaempfe_gewonnen AS DOUBLE) "
        "/ nullif(zweikaempfe_gewonnen + zweikaempfe_verloren, 0) AS zweikampf_quote, "
        "ballkontakte, xg, xa, quelle "
        "FROM ml.feature_base "
        f"WHERE positionsgruppe = '{gruppe_lit}' AND datenbasis = 'mit-xg'"
    )


def _lege_report_view_an(con: duckdb.DuckDBPyConnection) -> None:
    """Feature-Report: je Pool die wegen ohne-xg ausgeschlossenen Zeilen."""
    con.execute(
        "CREATE OR REPLACE VIEW ml.feature_report AS "
        "SELECT competition_id, season, positionsgruppe, "
        "count(*) FILTER (WHERE datenbasis = 'ohne-xg') AS ausgeschlossen_ohne_xg, "
        "count(*) AS gesamt "
        "FROM ml.feature_base "
        "GROUP BY competition_id, season, positionsgruppe"
    )


def _referenzierte_objekte(sql: str) -> set[str]:
    """Schema-qualifizierte Objekt-Referenzen im View-Rumpf (nach dem ersten AS).

    Der CREATE-VIEW-Name steht VOR dem ersten ``AS`` und wird deshalb nicht
    mitgezaehlt (sonst zaehlte die View sich selbst als Referenz). Spalten ueber
    Tabellen-Aliase tragen kein Schema-Praefix und fallen nicht darunter.
    """
    teile = re.split(r"\s+as\s+", sql or "", maxsplit=1, flags=re.I)
    rumpf = teile[1] if len(teile) > 1 else (sql or "")
    return {
        f"{m.group(1).lower()}.{m.group(2).lower()}"
        for m in _OBJEKT_REF.finditer(rumpf)
    }


def pruefe_feature_leakage(con: duckdb.DuckDBPyConnection, sperrliste: list[str]) -> None:
    """Statische Leakage-Pruefung ueber das gespeicherte View-SQL, zweifach.

    DuckDB legt das View-Definitions-SQL in ``duckdb_views().sql`` ab. Der Check
    braucht keine Daten und laeuft je ml-View:

    1. Inhalts-Scan: ein Verweis auf die rating_ref-Tabelle oder eine
       Sperrlisten-Groesse als eigenstaendiger Bezeichner bricht den Build. Die
       Identifier-Grenzen im Regex verhindern Falschtreffer in zusammengesetzten
       Namen (z. B. faellt 'unter_rating_minuten' nicht unter 'rating').

    2. Struktur-Beweis (M2): jede ml-View ausser ``feature_base`` darf
       AUSSCHLIESSLICH ``ml.feature_base`` referenzieren, ``feature_base`` nur
       ``stats.player_match_stats``. Der Inhalts-Scan allein sieht nur direkte
       Referenzen — eine ml-View, die rating_ref oder eine Ergebnisgroesse ueber
       eine Zwischen-View in einem anderen Schema hereinholt, rutschte sonst
       durch. Der Struktur-Beweis schliesst das aus: greift eine ml-View direkt
       auf stats.*/core.*/meta.* oder eine fremde ml-View zu, bricht der Build.
    """
    try:
        views = con.execute(
            "SELECT view_name, sql FROM duckdb_views() WHERE lower(schema_name) = 'ml'"
        ).fetchall()
    except duckdb.Error as exc:
        raise SnapshotError(
            f"Feature-Views: Leakage-Pruefung konnte die View-Definitionen nicht "
            f"lesen: {exc}"
        ) from exc
    for name, sql in views:
        low = (sql or "").lower()
        if RATING_REF_TABELLE in low:
            raise SnapshotError(
                f"Feature-View ml.{name} referenziert die getrennte "
                f"Rating-Tabelle {RATING_REF_TABELLE} — das Sofascore-Rating darf "
                "nie Trainingssignal werden (Leakage-Sperre, Story 10.2)."
            )
        for wort in sperrliste:
            muster = rf"(?<![a-z0-9_]){re.escape(str(wort).lower())}(?![a-z0-9_])"
            if re.search(muster, low):
                raise SnapshotError(
                    f"Feature-View ml.{name} referenziert die gesperrte Groesse "
                    f"'{wort}' (Ergebnis-Leakage): eine Feature-View darf weder "
                    "das Rating noch eine Ergebnisgroesse (Gegentore, Tordifferenz, "
                    "Endstand) joinen (Leakage-Sperre, Story 10.2)."
                )
        # Struktur-Beweis: erlaubte Quelle je nach Rolle der View.
        if str(name).lower() == BASIS_VIEW:
            erlaubt = {BASIS_QUELLE}
            hinweis = f"nur ueber {BASIS_QUELLE}"
        else:
            erlaubt = {f"ml.{BASIS_VIEW}"}
            hinweis = f"nur ueber ml.{BASIS_VIEW}"
        verboten = _referenzierte_objekte(sql) - erlaubt
        if verboten:
            raise SnapshotError(
                f"Feature-View ml.{name} referenziert {', '.join(sorted(verboten))} "
                f"— eine ml-View darf {hinweis} bauen (strukturelle Leakage-Sperre, "
                "Story 10.2): so bleibt rating_ref oder eine Ergebnisgroesse auch "
                "ueber eine Zwischen-View in einem anderen Schema unerreichbar (M2)."
            )
