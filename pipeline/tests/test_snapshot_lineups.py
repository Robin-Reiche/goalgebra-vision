"""Aufstellungs-Build-Schritt (Story 2.5): Slot-Mapping, NULL-Semantik, Nachtrag.

Netzfrei: die TM-Datei liegt als kleine CSV-GZ-Fixture unter
DATA_DIR/raw/transfermarkt/ (cache-first heisst: vorhandene Datei wird nie
neu geladen); der no_network-Guard sichert das ab.
"""

import gzip
import io
import logging

import duckdb
import polars as pl
import pytest

from squadvector_pipeline.mapping.ingest import raw_meta_path
from squadvector_pipeline.snapshot import SnapshotError
from squadvector_pipeline.snapshot import lineups as lineups_mod
from squadvector_pipeline.snapshot.lineups import (
    LineupZeile,
    parse_formation,
    position_kategorie,
    run_lineups_step,
    slot_koordinaten,
)

pytestmark = pytest.mark.usefixtures("no_network")


def _spieler(player_id, nummer, position, typ="startelf", heim=True):
    return LineupZeile(
        game_id=1001,
        player_id=player_id,
        club_id=27 if heim else 15,
        name=f"Spieler {player_id}",
        heim=heim,
        typ=typ,
        position_label=position,
        nummer=nummer,
        kapitaen=False,
        datum="2026-05-09",
    )


# Realistische Startelf (Positions-Vokabular live beobachtet).
STARTELF_POSITIONEN = [
    (101, 1, "Goalkeeper"),
    (102, 2, "Right-Back"),
    (103, 3, "Left-Back"),
    (104, 4, "Centre-Back"),
    (105, 5, "Centre-Back"),
    (106, 6, "Defensive Midfield"),
    (107, 7, "Right Winger"),
    (108, 8, "Central Midfield"),
    (109, 9, "Centre-Forward"),
    (110, 10, "Attacking Midfield"),
    (111, 11, "Left Winger"),
]


def _startelf(heim=True):
    return [_spieler(pid, nr, pos, heim=heim) for pid, nr, pos in STARTELF_POSITIONEN]


# --- Formation-Parsing -------------------------------------------------------


def test_parse_formation_akzeptiert_suffixe():
    assert parse_formation("4-2-3-1") == [4, 2, 3, 1]
    assert parse_formation("4-3-3 Attacking") == [4, 3, 3]
    assert parse_formation("4-4-2 double 6") == [4, 4, 2]
    assert parse_formation("3-5-2 flat") == [3, 5, 2]


def test_parse_formation_verwirft_unfug():
    # Unplausible Elf-Strukturen gelten als fehlende Formation.
    assert parse_formation(None) is None
    assert parse_formation("") is None
    assert parse_formation("Attacking") is None
    assert parse_formation("1-1") is None  # Summe 2 statt 10
    assert parse_formation("4-4-3") is None  # Summe 11
    assert parse_formation("2-2-2-2-1-1") is None  # mehr als 5 Reihen


def test_position_kategorie_konservativ():
    assert position_kategorie("Goalkeeper") == "torwart"
    assert position_kategorie("Centre-Back") == "abwehr"
    assert position_kategorie("Sweeper") == "abwehr"
    # Attacking/Defensive Midfield matchen auf Mittelfeld, nie Angriff/Abwehr.
    assert position_kategorie("Attacking Midfield") == "mittelfeld"
    assert position_kategorie("Defensive Midfield") == "mittelfeld"
    assert position_kategorie("midfield") == "mittelfeld"
    assert position_kategorie("Left Winger") == "angriff"
    assert position_kategorie("Second Striker") == "angriff"
    assert position_kategorie("Attack") == "angriff"
    assert position_kategorie("Unbekannter Text") is None
    assert position_kategorie(None) is None


# --- Slot-Koordinaten --------------------------------------------------------


def test_slot_koordinaten_4231_heim():
    koordinaten = slot_koordinaten(_startelf(), "4-2-3-1", heim=True)
    assert len(koordinaten) == 11
    # 5 Reihen (Torwart + 4 Formationszahlen), aequidistant in [0, 52.5].
    x_werte = sorted({xy[0] for xy in koordinaten.values()})
    assert x_werte == [5.25, 15.75, 26.25, 36.75, 47.25]
    # Torwart steht am eigenen Tor (kleinstes x).
    assert koordinaten[101][0] == 5.25
    # Abwehrreihe: Left-Back kleines y, Right-Back grosses y (Design Note).
    abwehr_y = {pid: koordinaten[pid][1] for pid in (102, 103, 104, 105)}
    assert abwehr_y[103] == min(abwehr_y.values())  # Left-Back
    assert abwehr_y[102] == max(abwehr_y.values())  # Right-Back
    # Doppelsechs in der zweiten Reihe, Zehner-Reihe dahinter.
    assert koordinaten[106][0] == 26.25
    assert koordinaten[108][0] == 26.25
    assert koordinaten[110][0] == 36.75
    # Angriffsreihe (ein Slot) ist besetzt, Ueberlauf fuellt die Zehner-Reihe.
    assert sum(1 for xy in koordinaten.values() if xy[0] == 47.25) == 1
    assert sum(1 for xy in koordinaten.values() if xy[0] == 36.75) == 3


def test_slot_koordinaten_auswaerts_gespiegelt():
    heim = slot_koordinaten(_startelf(heim=True), "4-2-3-1", heim=True)
    auswaerts = slot_koordinaten(_startelf(heim=False), "4-2-3-1", heim=False)
    # Match-absolut: Auswaerts greift nach links an, x und y gespiegelt.
    for pid, (x, y) in heim.items():
        ax, ay = auswaerts[pid]
        assert ax == pytest.approx(105.0 - x)
        assert ay == pytest.approx(68.0 - y)
    assert auswaerts[101][0] == 99.75  # Torwart am rechten Tor


def test_slot_koordinaten_ohne_formation_nutzt_vokabular():
    koordinaten = slot_koordinaten(_startelf(), None, heim=True)
    # Reihen aus dem Vokabular: Torwart + Abwehr(4) + Mittelfeld(3) + Angriff(3).
    assert len(koordinaten) == 11
    assert len({xy[0] for xy in koordinaten.values()}) == 4


def test_slot_koordinaten_restreihe_ohne_vokabular_basis():
    # Kein einziger zuordenbarer Positionstext und keine Formation:
    # keine Reihen-Basis, alle bleiben ohne Koordinate (nie erfunden).
    spieler = [_spieler(200 + i, i + 1, "Unbekannt") for i in range(11)]
    assert slot_koordinaten(spieler, None, heim=True) == {}


def test_slot_koordinaten_ueberzaehlige_bleiben_restreihe():
    # 12 Startelf-Zeilen auf 11 Slots: genau einer bleibt ohne Koordinate.
    spieler = _startelf() + [_spieler(199, 23, "Centre-Forward")]
    koordinaten = slot_koordinaten(spieler, "4-2-3-1", heim=True)
    assert len(koordinaten) == 11
    assert 199 not in koordinaten  # hoechste Nummer verliert die stabile Vergabe


def test_slot_koordinaten_wertebereich():
    # Wertebereichs-Garantie (I/O-Matrix) ueber verschiedene Konstellationen.
    faelle = [
        (_startelf(True), "4-2-3-1", True),
        (_startelf(False), "3-4-3", False),
        (_startelf(True), "5-4-1 Diamond", True),
        (_startelf(False), None, False),
        ([_spieler(301, 1, "Goalkeeper")], "4-4-2", True),
    ]
    for spieler, formation, heim in faelle:
        for x, y in slot_koordinaten(spieler, formation, heim=heim).values():
            assert 0.0 <= x <= 105.0
            assert 0.0 <= y <= 68.0


# --- Voller Step gegen Staging-DB und Datei-Fixture --------------------------


LINEUP_HEADER = (
    "game_lineups_id,date,game_id,player_id,club_id,player_name,type,"
    "position,number,team_captain"
)

# Spiel 1001: Bayern (27, heim) gegen Leverkusen (15). Kompakte Startelf
# (3 Zeilen je Team reichen fuer Koordinaten), Bank, Grenzfaelle.
LINEUP_ROWS = [
    "l01,2026-05-09,1001,501,27,Manuel Neuer,starting_lineup,Goalkeeper,1,1",
    "l02,2026-05-09,1001,502,27,Abwehr Links,starting_lineup,Left-Back,3,0",
    "l03,2026-05-09,1001,503,27,Sturm Mann,starting_lineup,Centre-Forward,9,0",
    # Startelf ohne zuordenbare Position UND ohne freien Slot-Anspruch:
    # bekommt trotzdem einen freien Slot (Formation traegt 11) — der
    # Restreihen-Fall kommt ueber Team ohne Reihen-Basis (Spiel 1002).
    "l04,2026-05-09,1001,504,27,Ohne Position,starting_lineup,,17,0",
    # Bank: nie Koordinaten, Nummer "-" bleibt NULL.
    "l05,2026-05-09,1001,505,27,Bank Mann,substitutes,Centre-Forward,-,0",
    # Auswaerts-Startelf.
    "l06,2026-05-09,1001,601,15,Keeper Gast,starting_lineup,Goalkeeper,1,0",
    "l07,2026-05-09,1001,602,15,Gast Sturm,starting_lineup,Right Winger,7,0",
    # club_id ausserhalb beider Seiten: heim NULL, keine Koordinate.
    "l08,2026-05-09,1001,603,99,Falscher Club,starting_lineup,Goalkeeper,1,0",
    # Duplikat (game_id, player_id): keep first.
    "l09,2026-05-09,1001,501,27,Manuel Neuer,starting_lineup,Goalkeeper,1,1",
    # Unbekannter type: gezaehlt verworfen.
    "l10,2026-05-09,1001,506,27,Kaputt Typ,unfug,Goalkeeper,13,0",
    # Spiel ausserhalb von core.game: gefiltert.
    "l11,2026-05-09,9999,507,27,Fremdes Spiel,starting_lineup,Goalkeeper,1,0",
    # Spiel 1002 ohne Formation und ohne Vokabular-Basis: Restreihe.
    "l12,2026-05-10,1002,701,27,Nur Text,starting_lineup,Mystery Role,8,0",
    # Spieler 501 juenger in Spiel 1002 mit anderer Nummer: Rezenz gewinnt.
    "l13,2026-05-10,1002,501,27,Manuel Neuer,starting_lineup,Goalkeeper,25,0",
]


def _write_lineups_gz(data_dir, header=LINEUP_HEADER, rows=LINEUP_ROWS):
    path = data_dir / "raw" / "transfermarkt" / "game_lineups.csv.gz"
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = "\n".join([header, *rows]) + "\n"
    path.write_bytes(gzip.compress(payload.encode("utf-8")))
    return path


def _staging_db(tmp_path, with_formation_columns=True):
    """Minimale Staging-DB: core.game (mit Formationen) und core.player."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    db_path = tmp_path / "staging.duckdb"
    con = duckdb.connect(str(db_path))
    try:
        for schema in ("core", "stats"):
            con.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
        formation_cols = (
            ", home_formation VARCHAR, away_formation VARCHAR"
            if with_formation_columns
            else ""
        )
        con.execute(
            "CREATE TABLE core.game (game_id BIGINT, home_club_id BIGINT, "
            f"away_club_id BIGINT{formation_cols})"
        )
        if with_formation_columns:
            con.execute(
                "INSERT INTO core.game VALUES "
                "(1001, 27, 15, '4-2-3-1', '3-4-3'), (1002, 27, 15, NULL, NULL)"
            )
        else:
            con.execute("INSERT INTO core.game VALUES (1001, 27, 15), (1002, 27, 15)")
        # Bewusst OHNE rueckennummer-Spalte: der Step traegt sie defensiv
        # nach (ALTER ... IF NOT EXISTS), wie bei aelteren Staging-Staenden.
        con.execute("CREATE TABLE core.player (player_id BIGINT, name VARCHAR)")
        con.execute(
            "INSERT INTO core.player VALUES (501, 'Manuel Neuer'), (601, 'Keeper Gast')"
        )
    finally:
        con.close()
    return db_path


def _rows(db_path, where="1=1"):
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        return con.execute(
            "SELECT game_id, player_id, club_id, heim, typ, position_label, "
            "nummer, kapitaen, x, y, angriffsrichtung, quelle "
            f"FROM stats.game_lineup WHERE {where} "
            "ORDER BY game_id, player_id"
        ).fetchall()
    finally:
        con.close()


def test_step_schreibt_lineups_mit_koordinaten(tmp_path, caplog):
    caplog.set_level(logging.INFO, logger="squadvector.snapshot")
    data_dir = tmp_path / "data"
    _write_lineups_gz(data_dir)
    db = _staging_db(tmp_path)
    summary = run_lineups_step(db, data_dir)

    assert summary["spiele_mit_lineups"] == 2
    assert summary["verworfene_typen"] == 1
    assert summary["duplikate"] == 1
    assert summary["startelf_zeilen"] == 9
    assert summary["bank_zeilen"] == 1
    # Ohne Koordinate: 603 (fremder Club, heim NULL) sowie 701 und 501 in
    # Spiel 1002 (keine Formation, kein Feldspieler-Vokabular: keine Basis).
    assert summary["startelf_ohne_koordinate"] == 3
    assert "Aufstellung" in caplog.text

    zeilen = {(r[0], r[1]): r for r in _rows(db)}
    assert (1001, 9999) not in zeilen  # fremdes Spiel gefiltert
    assert (9999, 507) not in zeilen

    torwart = zeilen[(1001, 501)]
    assert torwart[3] is True and torwart[4] == "startelf"
    assert (torwart[6], torwart[7]) == (1, True)  # Nummer, Kapitaen
    assert torwart[10] == "rechts" and torwart[11] == "transfermarkt"
    assert 0.0 <= torwart[8] <= 52.5  # Heim-Haelfte, Richtung 105
    # Auswaerts gespiegelt: Torwart in der rechten Haelfte, Richtung links.
    gast_torwart = zeilen[(1001, 601)]
    assert gast_torwart[3] is False and gast_torwart[10] == "links"
    assert 52.5 <= gast_torwart[8] <= 105.0
    # Alle Koordinaten im kanonischen Wertebereich (AC).
    for r in zeilen.values():
        if r[8] is not None:
            assert 0.0 <= r[8] <= 105.0
            assert 0.0 <= r[9] <= 68.0
    # Bank: nie Koordinaten, Nummer "-" bleibt NULL (nie 0).
    bank = zeilen[(1001, 505)]
    assert bank[4] == "bank"
    assert (bank[6], bank[8], bank[9]) == (None, None, None)
    # Fremder Club: heim NULL, keine Koordinate, keine Angriffsrichtung.
    fremd = zeilen[(1001, 603)]
    assert (fremd[3], fremd[8], fremd[9], fremd[10]) == (None, None, None, None)
    # Ohne Reihen-Basis (Spiel 1002): Startelf mit x/y NULL (Restreihe).
    rest = zeilen[(1002, 701)]
    assert (rest[8], rest[9]) == (None, None)


def test_step_traegt_spieler_und_rueckennummern_nach(tmp_path):
    data_dir = tmp_path / "data"
    _write_lineups_gz(data_dir)
    db = _staging_db(tmp_path)
    summary = run_lineups_step(db, data_dir)
    # Nachtrag: alle Lineup-Spieler ausser 501/601 fehlen im Register
    # (502, 503, 504, 505, 602, 603, 701 — alle mit Namen aus player_name).
    assert summary["nachtrag_spieler"] == 7
    assert summary["nachtrag_ohne_name"] == 0
    con = duckdb.connect(str(db), read_only=True)
    try:
        spieler = dict(
            con.execute(
                "SELECT player_id, rueckennummer FROM core.player"
            ).fetchall()
        )
        namen = dict(
            con.execute("SELECT player_id, name FROM core.player").fetchall()
        )
    finally:
        con.close()
    # Rezenz: 501 hat am 2026-05-10 die Nummer 25 — die juengste gewinnt.
    assert spieler[501] == 25
    assert spieler[601] == 1
    assert namen[502] == "Abwehr Links"
    # Bank-Mann mit Nummer "-": Rueckennummer bleibt NULL (nie 0).
    assert spieler[505] is None


def test_step_degradiert_ohne_datei(tmp_path, caplog, monkeypatch):
    """Download-Fehler beim Erst-Lauf: leere Tabelle, Build laeuft weiter."""
    caplog.set_level(logging.WARNING, logger="squadvector.snapshot")

    def _boom(url, target, quelle):
        raise SnapshotError("Download fehlgeschlagen (Test)")

    monkeypatch.setattr(lineups_mod, "download_raw_file", _boom)
    data_dir = tmp_path / "data"
    db = _staging_db(tmp_path)
    summary = run_lineups_step(db, data_dir)
    assert summary["lineup_zeilen"] == 0
    assert "degradiert" in caplog.text
    assert _rows(db) == []


def test_step_degradiert_bei_spaltenabweichung(tmp_path, caplog):
    """Fehlende Katalog-Spalte (Block-If als Laufzeit-Guard): Degradation."""
    caplog.set_level(logging.WARNING, logger="squadvector.snapshot")
    data_dir = tmp_path / "data"
    header_ohne_position = LINEUP_HEADER.replace("position,", "irgendwas,")
    _write_lineups_gz(data_dir, header=header_ohne_position, rows=[])
    db = _staging_db(tmp_path)
    summary = run_lineups_step(db, data_dir)
    assert summary["lineup_zeilen"] == 0
    assert "Datenkatalog" in caplog.text
    assert _rows(db) == []


def test_step_degradiert_bei_korrupter_datei_und_raeumt_cache(tmp_path, caplog):
    caplog.set_level(logging.WARNING, logger="squadvector.snapshot")
    data_dir = tmp_path / "data"
    path = data_dir / "raw" / "transfermarkt" / "game_lineups.csv.gz"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"kein gzip")
    db = _staging_db(tmp_path)
    summary = run_lineups_step(db, data_dir)
    assert summary["lineup_zeilen"] == 0
    assert not path.exists()  # kaputte Cache-Datei entfernt: naechster Lauf laedt frisch
    assert _rows(db) == []


def test_step_invalidiert_cache_bei_polars_parse_fehler(tmp_path, caplog):
    """Gueltiges gzip, gueltiger Header, aber nicht parsebares CSV (kaputte
    UTF-8-Sequenz): Degradation UND Cache-Invalidierung samt Meta-Datei —
    sonst degradiert jeder weitere Build still gegen dieselbe Datei."""
    caplog.set_level(logging.WARNING, logger="squadvector.snapshot")
    data_dir = tmp_path / "data"
    path = data_dir / "raw" / "transfermarkt" / "game_lineups.csv.gz"
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = (LINEUP_HEADER + "\n").encode("utf-8") + (
        b"l01,2026-05-09,1001,501,27,Ne\xff\xfeuer,"
        b"starting_lineup,Goalkeeper,1,1\n"
    )
    path.write_bytes(gzip.compress(payload))
    meta = raw_meta_path(path)
    meta.write_text("{}", encoding="utf-8")
    db = _staging_db(tmp_path)
    summary = run_lineups_step(db, data_dir)
    assert summary["lineup_zeilen"] == 0
    assert "degradiert" in caplog.text
    assert not path.exists()  # naechster Lauf laedt frisch
    assert not meta.exists()
    assert _rows(db) == []


def test_nicht_castbare_game_id_zaehlt_als_ohne_schluessel(tmp_path):
    """Zeilen, deren game_id nicht nach Int64 castet, verschwinden nicht
    still im Bestand-Filter: sie zaehlen als ohne_schluessel."""
    rows = LINEUP_ROWS + [
        "l90,2026-05-09,unfug,900,27,Kaputte Id,starting_lineup,Goalkeeper,2,0",
    ]
    data_dir = tmp_path / "data"
    _write_lineups_gz(data_dir, rows=rows)
    db = _staging_db(tmp_path)
    summary = run_lineups_step(db, data_dir)
    assert summary["ohne_schluessel"] == 1
    assert summary["spiele_mit_lineups"] == 2  # Rest unveraendert


def test_rueckennummern_rezenz_ignoriert_nicht_iso_daten(tmp_path):
    """Rohtext-Daten ausserhalb von JJJJ-MM-TT duerfen nie als "juengster"
    Eintrag gewinnen: "2026/05/12" sortiert lexikalisch ueber "2026-05-09"
    ('/' > '-'), der Datums-Guard macht daraus None."""
    rows = [
        "l01,2026-05-09,1001,801,27,Guard Spieler,starting_lineup,Goalkeeper,7,0",
        "l02,2026/05/12,1002,801,27,Guard Spieler,starting_lineup,Goalkeeper,99,0",
    ]
    data_dir = tmp_path / "data"
    _write_lineups_gz(data_dir, rows=rows)
    db = _staging_db(tmp_path)
    run_lineups_step(db, data_dir)
    con = duckdb.connect(str(db), read_only=True)
    try:
        nummer = con.execute(
            "SELECT rueckennummer FROM core.player WHERE player_id = 801"
        ).fetchone()[0]
    finally:
        con.close()
    assert nummer == 7  # die ISO-datierte Zeile gewinnt, nie der Rohtext


def test_step_ist_idempotent_gegen_dieselbe_staging_db(tmp_path):
    """Zweiter Lauf gegen dieselbe Staging-DB: kein CREATE-Konflikt, die
    Tabelle traegt den Stand des letzten Laufs (nie doppelte Zeilen)."""
    data_dir = tmp_path / "data"
    _write_lineups_gz(data_dir)
    db = _staging_db(tmp_path)
    erster = run_lineups_step(db, data_dir)
    zweiter = run_lineups_step(db, data_dir)
    assert zweiter["lineup_zeilen"] == erster["lineup_zeilen"]
    assert zweiter["nachtrag_spieler"] == 0  # Register schon vollstaendig
    assert len(_rows(db)) == erster["lineup_zeilen"]


def test_step_ohne_formationsspalten_nutzt_vokabular(tmp_path, caplog):
    """Staging ohne home/away_formation: Reihen aus dem Vokabular, kein Crash."""
    caplog.set_level(logging.WARNING, logger="squadvector.snapshot")
    data_dir = tmp_path / "data"
    _write_lineups_gz(data_dir)
    db = _staging_db(tmp_path, with_formation_columns=False)
    summary = run_lineups_step(db, data_dir)
    assert summary["spiele_mit_lineups"] == 2
    assert "Formationsspalten" in caplog.text
    torwart = _rows(db, "game_id = 1001 AND player_id = 501")[0]
    assert torwart[8] is not None  # Vokabular-Reihen liefern Koordinaten
