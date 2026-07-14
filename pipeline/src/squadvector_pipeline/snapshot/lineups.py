"""Aufstellungs-Build-Schritt (Story 2.5): TM-Lineups, Pitch-Koordinaten.

Laeuft nach der Events- und Wetter-Phase und vor dem DQ-Gate: laedt
``game_lineups.csv.gz`` von der verprobten TM-R2-Route (cache-first ueber
``download_raw_file``, ~113 MB gz / ~350 MB CSV / 3,15 Mio. Zeilen, genau
1 Request beim Erst-Lauf), prueft die Spalten gegen den Datenkatalog
(Z. 3748ff), parst mit Spalten-Projektion (nur benoetigte Spalten; das gz
wird dafuer einmal voll entpackt und geparst, erst danach greift der
Filter auf die game_ids in ``core.game``) und schreibt ``stats.game_lineup``
(Startelf/Bank, kanonische Pitch-Koordinaten, Herkunft je Zeile) in die
Staging-DB. Quell-Ausfaelle degradieren die Phase mit Logzeile (leere
Tabelle), nie den Build.

Kanonisches Pitch-System (AR-14/AD-10): 105 x 68 Meter, Ursprung unten
links, match-absolut. Die Formations-Slot-Konvertierung passiert
AUSSCHLIESSLICH hier beim Ingest (Serving und Frontend rechnen nichts um):

- Reihen aus dem Formations-String (Torwart plus Formationszahlen,
  z. B. "4-2-3-1" -> Reihen [1, 4, 2, 3, 1]); Suffixe wie "Attacking"
  oder "double 6" werden ignoriert, unplausible Strings (Summe != 10)
  gelten als fehlende Formation.
- Fehlt die Formation, entstehen die Reihen aus dem Positions-Vokabular
  (Torwart/Abwehr/Mittelfeld/Angriff der tatsaechlichen Startelf).
- Startelf-Spieler werden konservativ ueber das Positions-Freitext-
  Vokabular Reihen zugeordnet (Goalkeeper -> Torwart-Reihe, Back/Defender/
  Sweeper -> Abwehrreihe, Midfield -> Mittelfeld-Reihen mit
  defensiv/offensiv-Feinordnung, Winger/Forward/Striker/Attack ->
  Angriffsreihe); Unzuordenbares und Ueberlauf fuellen freie Slots in
  stabiler Reihenfolge (Nummer, dann player_id) auf.
- x je Reihe aequidistant ueber die Feldhaelfte des Teams (Heim greift
  nach rechts an: x aufsteigend Richtung 105, Auswaerts gespiegelt --
  Konvention dieser Grafik, je Zeile im Feld ``angriffsrichtung``
  ausgewiesen); y innerhalb der Reihe gleichverteilt ueber [0, 68] mit
  Links/Mitte/Rechts-Hinweisen aus dem Positionstext (Left -> kleines y
  bei Heim, gespiegelt bei Auswaerts).
- Werte werden auf [0, 105] x [0, 68] geklemmt; Startelf-Spieler ohne
  ableitbare Koordinate (kein Slot, unbekannte Teamseite) bekommen
  x/y NULL und rendern im UI in einer Restreihe -- nie an erfundener
  Position (NULL heisst unbekannt, nie 0).

core.player-Nachtrag (Muster Story 2.4, AR-5): Lineup-Spieler ohne
Register-Eintrag bekommen eine Minimal-Zeile (player_id, name aus dem
denormalisierten ``player_name``); zusaetzlich fuellt die Phase die neue
Spalte ``rueckennummer`` mit der juengsten bekannten Nummer je Spieler aus
den Lineups. Unmappbare Akteure bleiben unmatched.
"""

from __future__ import annotations

import gzip
import io
import logging
import re
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb
import polars as pl

from ..mapping.ingest import R2_BASE, download_raw_file, raw_meta_path
from . import SnapshotError

log = logging.getLogger("squadvector.snapshot")

GAME_LINEUPS_FILENAME = "game_lineups.csv.gz"

QUELLE_TM = "transfermarkt"

TYP_STARTELF = "startelf"
TYP_BANK = "bank"

# TM-type -> kanonischer typ (Katalog Z. 3756); unbekannte Typen werden
# gezaehlt verworfen, nie geraten.
TM_TYPEN = {"starting_lineup": TYP_STARTELF, "substitutes": TYP_BANK}

ANGRIFF_RECHTS = "rechts"
ANGRIFF_LINKS = "links"

# Pitch-Masse (AR-14): 105 x 68 Meter, Ursprung unten links.
PITCH_LAENGE = 105.0
PITCH_BREITE = 68.0

# Spalten laut Datenkatalog (Z. 3748ff), auf denen der Parse aufbaut; mehr
# wird nie geladen (Speicher). Eine strukturell abweichende Datei
# degradiert die Phase mit Logzeile (Block-If der Story ist damit ein
# Laufzeit-Guard, kein Absturz).
TM_LINEUP_SPALTEN = (
    "date",
    "game_id",
    "player_id",
    "club_id",
    "player_name",
    "type",
    "position",
    "number",
    "team_captain",
)

# Formations-String: fuehrende Zahlenkette ("4-2-3-1"), Suffixe wie
# "Attacking"/"double 6"/"Diamond" (live beobachtet) bleiben unbeachtet.
_FORMATION_MUSTER = re.compile(r"^\s*(\d+(?:-\d+)+)")

# Positions-Vokabular (live beobachtet: Goalkeeper, Centre-Back, Left-Back,
# Right-Back, Defender, Sweeper, Defensive/Central/Attacking/Left/Right
# Midfield, "midfield", Left/Right Winger, Centre-Forward, Second Striker,
# "Attack"). Reihenfolge wichtig: "Defensive Midfield" und "Attacking
# Midfield" muessen VOR den Abwehr-/Angriffs-Mustern auf Mittelfeld matchen.
KATEGORIE_TORWART = "torwart"
KATEGORIE_ABWEHR = "abwehr"
KATEGORIE_MITTELFELD = "mittelfeld"
KATEGORIE_ANGRIFF = "angriff"

_VOKABULAR = (
    (KATEGORIE_TORWART, ("goalkeeper", "keeper", "torwart")),
    (KATEGORIE_MITTELFELD, ("midfield",)),
    (KATEGORIE_ABWEHR, ("back", "defender", "defence", "defense", "sweeper", "libero")),
    (KATEGORIE_ANGRIFF, ("winger", "forward", "striker", "attack")),
)


def parse_formation(text: Any) -> list[int] | None:
    """Reihen-Zahlen aus dem Formations-String, konservativ: sonst None.

    Akzeptiert nur plausible Elf-Strukturen (2 bis 5 Reihen-Zahlen, jede
    1..10, Summe exakt 10 Feldspieler) -- alles andere gilt als fehlende
    Formation und faellt aufs Positions-Vokabular zurueck.
    """
    if text is None:
        return None
    match = _FORMATION_MUSTER.match(str(text))
    if match is None:
        return None
    zahlen = [int(teil) for teil in match.group(1).split("-")]
    if not 2 <= len(zahlen) <= 5:
        return None
    if any(not 1 <= zahl <= 10 for zahl in zahlen):
        return None
    if sum(zahlen) != 10:
        return None
    return zahlen


def position_kategorie(text: Any) -> str | None:
    """Konservatives Vokabular-Mapping: Kategorie oder None (unzuordenbar)."""
    if text is None:
        return None
    lower = str(text).lower()
    for kategorie, muster in _VOKABULAR:
        if any(teil in lower for teil in muster):
            return kategorie
    return None


def _seiten_hinweis(text: Any) -> int:
    """Links/Mitte/Rechts-Hinweis aus dem Positionstext: 0/1/2 (Sortierung).

    Left sortiert bei Heim auf kleines y (Design Note der Story), die
    Auswaerts-Spiegelung passiert in der Koordinaten-Rechnung.
    """
    lower = str(text or "").lower()
    if "left" in lower:
        return 0
    if "right" in lower:
        return 2
    return 1


def _mittelfeld_rang(text: Any) -> int:
    """Feinordnung mehrerer Mittelfeld-Reihen: defensiv vor zentral vor offensiv."""
    lower = str(text or "").lower()
    if "defensive" in lower:
        return 0
    if "attacking" in lower:
        return 2
    return 1


@dataclass(frozen=True)
class LineupZeile:
    """Eine kanonische Aufstellungszeile vor der Koordinaten-Vergabe."""

    game_id: int
    player_id: int
    club_id: int | None
    name: str | None
    heim: bool | None
    typ: str
    position_label: str | None
    nummer: int | None
    kapitaen: bool
    datum: str | None  # ISO-Datum der Quelle (Rueckennummern-Rezenz)


def _as_int(value: Any) -> int | None:
    """Zell-Wert tolerant nach int; alles Unplausible bleibt NULL."""
    if value is None or isinstance(value, bool):
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    if not number.is_integer():
        return None
    return int(number)


def _parse_nummer(value: Any) -> int | None:
    """Rueckennummer (String laut Katalog) tolerant nach int 1..99, sonst NULL."""
    nummer = _as_int(value)
    if nummer is None or not 1 <= nummer <= 99:
        return None
    return nummer


# Nur exakte ISO-Daten (JJJJ-MM-TT) sind lexikalisch rezenz-vergleichbar.
_ISO_DATUM_MUSTER = re.compile(r"\d{4}-\d{2}-\d{2}")


def _iso_datum(value: Any) -> str | None:
    """Datums-Guard fuer die Rueckennummern-Rezenz: nur JJJJ-MM-TT bleibt,
    alles andere wird None -- ein Rohtext wie "2026/05/12" sortiert sonst
    lexikalisch ueber echte ISO-Daten und gewinnt faelschlich als
    "juengster" Eintrag.
    """
    if value is None:
        return None
    text = str(value).strip()
    if not text or _ISO_DATUM_MUSTER.fullmatch(text) is None:
        return None
    return text


def _sortier_nummer(zeile: LineupZeile) -> int:
    """Stabile Reihenfolge nach Nummer: unbekannte Nummern hinten."""
    return zeile.nummer if zeile.nummer is not None else 1000


def _vokabular_reihen(spieler: list[LineupZeile]) -> list[int] | None:
    """Reihen-Zahlen (ohne Torwart) aus den tatsaechlichen Kategorien.

    Fallback ohne Formations-String: Abwehr/Mittelfeld/Angriff der Startelf
    werden je eine Reihe (leere Kategorien entfallen). Ohne eine einzige
    zuordenbare Kategorie gibt es keine Reihen-Basis (None): alle Spieler
    bleiben ohne Koordinate (Restreihe im UI), nie an erfundener Position.
    """
    zaehler = {KATEGORIE_ABWEHR: 0, KATEGORIE_MITTELFELD: 0, KATEGORIE_ANGRIFF: 0}
    for zeile in spieler:
        kategorie = position_kategorie(zeile.position_label)
        if kategorie in zaehler:
            zaehler[kategorie] += 1
    reihen = [
        zaehler[k]
        for k in (KATEGORIE_ABWEHR, KATEGORIE_MITTELFELD, KATEGORIE_ANGRIFF)
        if zaehler[k] > 0
    ]
    return reihen or None


def slot_koordinaten(
    spieler: list[LineupZeile],
    formation: str | None,
    *,
    heim: bool,
) -> dict[int, tuple[float, float]]:
    """Kanonische (x, y) je Startelf-Spieler eines Teams; fehlende Eintraege
    heissen "keine ableitbare Koordinate" (x/y NULL, Restreihe im UI).

    Ablauf (Design-Notes der Story): Reihen aus Formation bzw. Vokabular,
    Kategorien-Zuordnung mit Ueberlauf in die Rest-Slots, y-Ordnung je
    Reihe ueber Links/Mitte/Rechts-Hinweise, x je Reihe aequidistant ueber
    die eigene Feldhaelfte (Heim Richtung 105, Auswaerts gespiegelt).
    """
    if not spieler:
        return {}
    zahlen = parse_formation(formation)
    if zahlen is None:
        zahlen = _vokabular_reihen(spieler)
    if zahlen is None:
        return {}
    # Reihen inkl. Torwart-Reihe; Reihen-Index 0 steht am eigenen Tor.
    reihen_groessen = [1, *zahlen]
    anzahl_reihen = len(reihen_groessen)
    slots: list[list[LineupZeile]] = [[] for _ in reihen_groessen]

    n = len(zahlen)
    abwehr_reihe = 1
    angriff_reihe = n if n >= 2 else 1
    mittelfeld_reihen = list(range(2, n)) if n >= 3 else []

    def _fuelle(kandidaten: list[LineupZeile], reihen: list[int]) -> list[LineupZeile]:
        """Kandidaten der Reihe(n) zuordnen; Ueberlauf kommt zurueck."""
        rest: list[LineupZeile] = []
        index = 0
        for zeile in kandidaten:
            while index < len(reihen) and (
                len(slots[reihen[index]]) >= reihen_groessen[reihen[index]]
            ):
                index += 1
            if index >= len(reihen):
                rest.append(zeile)
            else:
                slots[reihen[index]].append(zeile)
        return rest

    torwaerte: list[LineupZeile] = []
    abwehr: list[LineupZeile] = []
    mittelfeld: list[LineupZeile] = []
    angriff: list[LineupZeile] = []
    unzuordenbar: list[LineupZeile] = []
    for zeile in sorted(spieler, key=lambda z: (_sortier_nummer(z), z.player_id)):
        kategorie = position_kategorie(zeile.position_label)
        if kategorie == KATEGORIE_TORWART:
            torwaerte.append(zeile)
        elif kategorie == KATEGORIE_ABWEHR:
            abwehr.append(zeile)
        elif kategorie == KATEGORIE_MITTELFELD:
            mittelfeld.append(zeile)
        elif kategorie == KATEGORIE_ANGRIFF:
            angriff.append(zeile)
        else:
            unzuordenbar.append(zeile)

    # Mittelfeld-Feinordnung: defensive Sechser in die tornahe, offensive
    # Zehner in die tornferne Mittelfeld-Reihe (stabil ueber Nummer).
    mittelfeld.sort(
        key=lambda z: (_mittelfeld_rang(z.position_label), _sortier_nummer(z), z.player_id)
    )

    rest = _fuelle(torwaerte, [0])
    rest += _fuelle(abwehr, [abwehr_reihe])
    # Ohne eigene Mittelfeld-Reihe (nur 2 Reihen-Zahlen) gehen Mittelfeld-
    # Spieler in die stabile Rest-Auffuellung, nie in eine falsche Reihe.
    rest += _fuelle(mittelfeld, mittelfeld_reihen)
    rest += _fuelle(angriff, [angriff_reihe])
    # Unzuordenbares und Ueberlauf fuellen freie Slots in stabiler
    # Reihenfolge (Nummer, player_id) ueber alle Reihen; was dann noch
    # uebrig ist, bleibt ohne Koordinate (Restreihe).
    rest = sorted(
        rest + unzuordenbar, key=lambda z: (_sortier_nummer(z), z.player_id)
    )
    _fuelle(rest, list(range(anzahl_reihen)))

    koordinaten: dict[int, tuple[float, float]] = {}
    for reihe_index, besetzung in enumerate(slots):
        if not besetzung:
            continue
        # x aequidistant ueber die eigene Feldhaelfte: Heim [0, 52.5]
        # aufsteigend Richtung Mittellinie, Auswaerts gespiegelt.
        x = (PITCH_LAENGE / 2.0) * (reihe_index + 0.5) / anzahl_reihen
        if not heim:
            x = PITCH_LAENGE - x
        # y-Ordnung je Reihe: Left-Hinweis zuerst (kleines y bei Heim),
        # Auswaerts wird gespiegelt -- die Grafik stellt beide Teams
        # einander gegenueber.
        geordnet = sorted(
            besetzung,
            key=lambda z: (_seiten_hinweis(z.position_label), _sortier_nummer(z), z.player_id),
        )
        m = len(geordnet)
        for slot_index, zeile in enumerate(geordnet):
            y = PITCH_BREITE * (slot_index + 0.5) / m
            if not heim:
                y = PITCH_BREITE - y
            # Wertebereich-Garantie (I/O-Matrix): geklemmt, nie erfunden.
            x_final = min(max(x, 0.0), PITCH_LAENGE)
            y_final = min(max(y, 0.0), PITCH_BREITE)
            koordinaten[zeile.player_id] = (round(x_final, 2), round(y_final, 2))
    return koordinaten


def _read_lineups_csv_gz(path: Path) -> pl.DataFrame:
    """game_lineups.csv.gz lesen: Spalten-Check auf dem Header, dann Parse
    mit Spalten-Projektion (nur TM_LINEUP_SPALTEN, alles als String --
    Casts passieren gezielt danach). Ehrlich zum Speicher: das gz wird
    komplett entpackt (~350 MB) und voll geparst; gespart wird nur ueber
    die Spalten-Projektion und den game_id-Filter des Aufrufers NACH dem
    Voll-Parse. Korrupte oder nicht parsebare Cache-Dateien werden samt
    Meta entfernt (naechster Lauf laedt frisch), Struktur-Abweichungen
    vom Katalog sind ein SnapshotError (der Aufrufer degradiert).
    """
    try:
        raw = gzip.decompress(path.read_bytes())
    # MemoryError faengt eine boesartig grosse Datei (gzip-Bombe) ab: die
    # Phase degradiert dann wie bei Korruption, nie der ganze Build.
    except (OSError, gzip.BadGzipFile, EOFError, zlib.error, MemoryError) as exc:
        path.unlink(missing_ok=True)
        raw_meta_path(path).unlink(missing_ok=True)
        raise SnapshotError(
            f"Lineups: {path} ist nicht lesbar oder korrupt: {exc}. "
            "Die Cache-Datei wurde entfernt: erneut bauen laedt frisch."
        ) from exc
    # Spalten-Check VOR dem teuren Parse: nur die Header-Zeile ansehen.
    header_ende = raw.find(b"\n")
    header = raw[: header_ende if header_ende >= 0 else len(raw)].decode(
        "utf-8", errors="replace"
    )
    spalten = [teil.strip().strip('"') for teil in header.split(",")]
    missing = [c for c in TM_LINEUP_SPALTEN if c not in spalten]
    if missing:
        raise SnapshotError(
            f"Lineups: {path.name} weicht strukturell vom Datenkatalog ab "
            f"(fehlende Spalte(n): {', '.join(missing)})."
        )
    try:
        return pl.read_csv(
            io.BytesIO(raw),
            columns=list(TM_LINEUP_SPALTEN),
            infer_schema_length=0,  # alles Utf8: keine Inferenz ueber 350 MB
        )
    except (pl.exceptions.PolarsError, MemoryError) as exc:
        # Cache-Invalidierung wie beim gzip-Fehler (Muster mapping/
        # ingest._read_csv_gz): eine nicht parsebare Datei bliebe sonst
        # liegen und wuerde jeden weiteren Build still degradieren.
        path.unlink(missing_ok=True)
        raw_meta_path(path).unlink(missing_ok=True)
        raise SnapshotError(
            f"Lineups: {path} laesst sich nicht parsen: {exc}. "
            "Die Cache-Datei wurde entfernt: erneut bauen laedt frisch."
        ) from exc


def _lade_tm_lineups(
    data_dir: Path, game_ids: set[int], counters: dict[str, int]
) -> pl.DataFrame | None:
    """game_lineups.csv.gz cache-first laden und sofort auf den Bestand filtern.

    None heisst Degradation (Download-/Parse-Fehler oder Katalog-Abweichung)
    mit Logzeile -- die Phase legt dann nur die leere Tabelle an, der Build
    laeuft weiter. Zeilen, deren game_id nicht nach Int64 castet, zaehlen
    als ``ohne_schluessel`` (sie wuerden sonst still im Filter verschwinden).
    """
    target = data_dir / "raw" / "transfermarkt" / GAME_LINEUPS_FILENAME
    if not target.exists():
        try:
            download_raw_file(
                f"{R2_BASE}/{GAME_LINEUPS_FILENAME}", target, "transfermarkt"
            )
        except SnapshotError as exc:
            log.warning(
                "Lineups: %s laesst sich nicht laden (%s) — Phase degradiert, "
                "keine Aufstellungs-Zeilen in diesem Build.",
                GAME_LINEUPS_FILENAME,
                exc,
            )
            return None
    try:
        frame = _read_lineups_csv_gz(target)
    except SnapshotError as exc:
        log.warning(
            "Lineups: %s ist nicht nutzbar (%s) — Phase degradiert.",
            GAME_LINEUPS_FILENAME,
            exc,
        )
        return None
    frame = frame.with_columns(pl.col("game_id").cast(pl.Int64, strict=False))
    # Nicht castbare game_ids sind nach strict=False NULL und faellen im
    # is_in-Filter raus: vorher zaehlen, nie still verwerfen.
    ohne_schluessel = int(frame.get_column("game_id").null_count())
    if ohne_schluessel:
        counters["ohne_schluessel"] = (
            counters.get("ohne_schluessel", 0) + ohne_schluessel
        )
    return frame.filter(pl.col("game_id").is_in(sorted(game_ids)))


def parse_tm_lineups(
    frame: pl.DataFrame,
    spiele: dict[int, tuple[int | None, int | None]],
    counters: dict[str, int],
) -> list[LineupZeile]:
    """TM-Zeilen (bereits auf core.game gefiltert) kanonisieren.

    ``spiele``: game_id -> (home_club_id, away_club_id) fuer die
    Heim/Auswaerts-Ableitung; ein club_id ausserhalb beider Seiten bleibt
    heim NULL (unbekannt und damit ohne Koordinate), nie geraten. Doppelte
    (game_id, player_id)-Paare werden gezaehlt verworfen (keep first):
    der Schluessel ist DQ-Duplikat-Target. ``counters`` muss nicht
    vorbefuellt sein (fehlende Schluessel starten bei 0).
    """
    zeilen: list[LineupZeile] = []
    gesehen: set[tuple[int, int]] = set()
    for row in frame.iter_rows(named=True):
        typ = TM_TYPEN.get(str(row.get("type") or "").strip())
        if typ is None:
            counters["verworfene_typen"] = counters.get("verworfene_typen", 0) + 1
            continue
        game_id = _as_int(row.get("game_id"))
        player_id = _as_int(row.get("player_id"))
        if game_id is None or player_id is None:
            counters["ohne_schluessel"] = counters.get("ohne_schluessel", 0) + 1
            continue
        if (game_id, player_id) in gesehen:
            counters["duplikate"] = counters.get("duplikate", 0) + 1
            continue
        gesehen.add((game_id, player_id))
        club_id = _as_int(row.get("club_id"))
        home_id, away_id = spiele.get(game_id, (None, None))
        heim: bool | None = None
        if club_id is not None:
            if home_id is not None and club_id == home_id:
                heim = True
            elif away_id is not None and club_id == away_id:
                heim = False
        name = str(row.get("player_name") or "").strip() or None
        position = str(row.get("position") or "").strip() or None
        datum = _iso_datum(row.get("date"))
        zeilen.append(
            LineupZeile(
                game_id=game_id,
                player_id=player_id,
                club_id=club_id,
                name=name,
                heim=heim,
                typ=typ,
                position_label=position,
                nummer=_parse_nummer(row.get("number")),
                kapitaen=_as_int(row.get("team_captain")) == 1,
                datum=datum or None,
            )
        )
    return zeilen


def _backfill_player_register(
    con: duckdb.DuckDBPyConnection,
    zeilen: list[LineupZeile],
    summary: dict[str, int],
) -> None:
    """core.player-Nachtrag plus Rueckennummern (Muster Story 2.4, AR-5).

    Nachtrag: Lineup-Spieler ohne Register-Eintrag bekommen eine
    Minimal-Zeile (player_id, name aus dem juengsten Lineup-Eintrag);
    Zeilen ohne Namen bleiben draussen (Referenz ohne Link statt leerem
    Registereintrag). Rueckennummern: je Spieler die juengste bekannte
    Nummer (Datum, dann game_id als Tiebreaker) fuer ALLE Registerzeilen.
    """
    if not zeilen:
        return
    # Defensive Migration: der Build legt die Spalte im Mapping-Ingest an,
    # aeltere Staging-Fixtures koennten sie noch nicht tragen.
    con.execute(
        "ALTER TABLE core.player ADD COLUMN IF NOT EXISTS rueckennummer BIGINT"
    )
    # Juengster Eintrag je Spieler (Datum ISO-sortierbar, game_id stabil).
    juengste: dict[int, LineupZeile] = {}
    for zeile in zeilen:
        bisher = juengste.get(zeile.player_id)
        if bisher is None or (zeile.datum or "", zeile.game_id) > (
            bisher.datum or "",
            bisher.game_id,
        ):
            juengste[zeile.player_id] = zeile

    vorhandene = {
        int(row[0])
        for row in con.execute("SELECT player_id FROM core.player").fetchall()
    }
    fehlende = sorted(set(juengste) - vorhandene)
    nachtrag = [
        [pid, juengste[pid].name] for pid in fehlende if juengste[pid].name
    ]
    if nachtrag:
        con.executemany(
            "INSERT INTO core.player (player_id, name) VALUES (?, ?)", nachtrag
        )
    summary["nachtrag_spieler"] = len(nachtrag)
    summary["nachtrag_ohne_name"] = len(fehlende) - len(nachtrag)
    if nachtrag:
        log.info(
            "Lineups: %d Aufstellungs-Spieler ohne core.player-Eintrag als "
            "Minimal-Zeile (player_id, name) nachgetragen%s.",
            len(nachtrag),
            (
                f", {summary['nachtrag_ohne_name']} Zeile(n) ohne Namen "
                "bleiben ohne Registereintrag"
                if summary["nachtrag_ohne_name"]
                else ""
            ),
        )

    # Rueckennummern: nur Spieler mit parsebarer juengster Nummer; NULL
    # bleibt NULL (unbekannt, nie 0).
    nummern = [
        {"player_id": pid, "nummer": zeile.nummer}
        for pid, zeile in sorted(juengste.items())
        if zeile.nummer is not None
    ]
    if nummern:
        nummern_frame = pl.DataFrame(
            nummern, schema={"player_id": pl.Int64, "nummer": pl.Int64}
        )
        con.register("df_rueckennummern", nummern_frame.to_arrow())
        con.execute(
            "UPDATE core.player SET rueckennummer = n.nummer "
            "FROM df_rueckennummern n WHERE core.player.player_id = n.player_id"
        )
        con.unregister("df_rueckennummern")
    summary["rueckennummern"] = len(nummern)


def run_lineups_step(db_path: Path, data_dir: Path) -> dict[str, int]:
    """Schreibt stats.game_lineup und den core.player-Nachtrag, degradierend.

    Kein fachlicher Parameter in configs/domain.yaml noetig (reiner
    Datei-Ingest ohne Budget); das DQ-Duplikat-Target (game_id, player_id)
    steht in der dq-Sektion.
    """
    try:
        con = duckdb.connect(str(db_path))
    except duckdb.Error as exc:
        raise SnapshotError(
            f"Lineups: Staging-DB {db_path} laesst sich nicht oeffnen: {exc}"
        ) from exc
    try:
        # OR REPLACE: ein Wiederholungs-Lauf gegen dieselbe Staging-DB darf
        # nie am CREATE scheitern oder alte Zeilen doppelt stehen lassen.
        con.execute(
            "CREATE OR REPLACE TABLE stats.game_lineup ("
            "game_id BIGINT, player_id BIGINT, club_id BIGINT, heim BOOLEAN, "
            "typ VARCHAR, position_label VARCHAR, nummer BIGINT, "
            "kapitaen BOOLEAN, x DOUBLE, y DOUBLE, angriffsrichtung VARCHAR, "
            "quelle VARCHAR)"
        )
        games = con.execute(
            "SELECT game_id, home_club_id, away_club_id FROM core.game "
            "ORDER BY game_id"
        ).fetchall()
        formationen: dict[int, tuple[str | None, str | None]] = {}
        try:
            formationen = {
                int(row[0]): (row[1], row[2])
                for row in con.execute(
                    "SELECT game_id, home_formation, away_formation "
                    "FROM core.game"
                ).fetchall()
            }
        except duckdb.Error:
            # Staging ohne Formationsspalten (alte Fixture): die Reihen
            # kommen dann ueberall aus dem Positions-Vokabular.
            log.warning(
                "Lineups: core.game traegt keine Formationsspalten — Reihen "
                "entstehen aus dem Positions-Vokabular."
            )

        summary = {
            "tm_zeilen": 0,
            "lineup_zeilen": 0,
            "spiele_mit_lineups": 0,
            "startelf_zeilen": 0,
            "bank_zeilen": 0,
            "startelf_ohne_koordinate": 0,
            "verworfene_typen": 0,
            "ohne_schluessel": 0,
            "duplikate": 0,
            "nachtrag_spieler": 0,
            "nachtrag_ohne_name": 0,
            "rueckennummern": 0,
        }
        if not games:
            log.info("Lineups: 0 Spiele im Bestand — nichts zu holen.")
            return summary

        spiele_clubs = {
            int(row[0]): (
                None if row[1] is None else int(row[1]),
                None if row[2] is None else int(row[2]),
            )
            for row in games
        }
        frame = _lade_tm_lineups(data_dir, set(spiele_clubs), summary)
        if frame is None:
            return summary
        summary["tm_zeilen"] = frame.height
        zeilen = parse_tm_lineups(frame, spiele_clubs, summary)
        del frame

        # Koordinaten je Spiel und Teamseite (nur Startelf mit bekannter
        # Seite); Bank und Seiten-lose Zeilen bleiben ohne Koordinate.
        je_spiel: dict[int, list[LineupZeile]] = {}
        for zeile in zeilen:
            je_spiel.setdefault(zeile.game_id, []).append(zeile)

        rows: list[list[Any]] = []
        for game_id in sorted(je_spiel):
            home_formation, away_formation = formationen.get(game_id, (None, None))
            koordinaten: dict[tuple[int, int], tuple[float, float]] = {}
            for heim, formation in ((True, home_formation), (False, away_formation)):
                startelf = [
                    z
                    for z in je_spiel[game_id]
                    if z.typ == TYP_STARTELF and z.heim is heim
                ]
                for pid, xy in slot_koordinaten(
                    startelf, formation, heim=heim
                ).items():
                    koordinaten[(1 if heim else 0, pid)] = xy
            # Stabile Zeilen-Reihenfolge: Startelf vor Bank, Heim vor
            # Auswaerts, dann Nummer/player_id.
            for zeile in sorted(
                je_spiel[game_id],
                key=lambda z: (
                    z.typ != TYP_STARTELF,
                    z.heim is not True,
                    _sortier_nummer(z),
                    z.player_id,
                ),
            ):
                xy = None
                if zeile.typ == TYP_STARTELF and zeile.heim is not None:
                    xy = koordinaten.get((1 if zeile.heim else 0, zeile.player_id))
                if zeile.typ == TYP_STARTELF and xy is None:
                    summary["startelf_ohne_koordinate"] += 1
                richtung = None
                if zeile.heim is not None:
                    richtung = ANGRIFF_RECHTS if zeile.heim else ANGRIFF_LINKS
                rows.append(
                    [
                        zeile.game_id,
                        zeile.player_id,
                        zeile.club_id,
                        zeile.heim,
                        zeile.typ,
                        zeile.position_label,
                        zeile.nummer,
                        zeile.kapitaen,
                        None if xy is None else xy[0],
                        None if xy is None else xy[1],
                        richtung,
                        QUELLE_TM,
                    ]
                )
                if zeile.typ == TYP_STARTELF:
                    summary["startelf_zeilen"] += 1
                else:
                    summary["bank_zeilen"] += 1

        if rows:
            # Arrow-Registrierung statt executemany (Muster game_events):
            # sechsstellige Zeilenzahlen.
            lineup_frame = pl.DataFrame(
                rows,
                schema={
                    "game_id": pl.Int64,
                    "player_id": pl.Int64,
                    "club_id": pl.Int64,
                    "heim": pl.Boolean,
                    "typ": pl.Utf8,
                    "position_label": pl.Utf8,
                    "nummer": pl.Int64,
                    "kapitaen": pl.Boolean,
                    "x": pl.Float64,
                    "y": pl.Float64,
                    "angriffsrichtung": pl.Utf8,
                    "quelle": pl.Utf8,
                },
                orient="row",
            )
            con.register("df_game_lineups", lineup_frame.to_arrow())
            con.execute(
                "INSERT INTO stats.game_lineup SELECT * FROM df_game_lineups"
            )
            con.unregister("df_game_lineups")
        summary["lineup_zeilen"] = len(rows)
        summary["spiele_mit_lineups"] = len(je_spiel)

        _backfill_player_register(con, zeilen, summary)

        if summary["verworfene_typen"]:
            log.info(
                "Lineups: %d Zeile(n) mit unbekanntem type verworfen.",
                summary["verworfene_typen"],
            )
        if summary["duplikate"]:
            log.info(
                "Lineups: %d doppelte (game_id, player_id)-Zeile(n) verworfen "
                "(keep first).",
                summary["duplikate"],
            )
        log.info(
            "Lineups: %d Spiel(e) mit Aufstellung (%d Zeile(n) aus %d "
            "TM-Zeilen: %d Startelf, %d Bank; %d Startelf-Zeile(n) ohne "
            "ableitbare Koordinate); %d Spieler nachgetragen, "
            "%d Rueckennummer(n) gesetzt.",
            summary["spiele_mit_lineups"],
            summary["lineup_zeilen"],
            summary["tm_zeilen"],
            summary["startelf_zeilen"],
            summary["bank_zeilen"],
            summary["startelf_ohne_koordinate"],
            summary["nachtrag_spieler"],
            summary["rueckennummern"],
        )
        return summary
    except duckdb.Error as exc:
        raise SnapshotError(f"Lineups: Staging-DB-Fehler: {exc}") from exc
    finally:
        con.close()
