"""Integrationstests gegen die Repo-Seed-Kopie (Story 2.6, AC-2/NFR-6).

Die seed/-Kopie des Beispiel-Snapshots wird EINMAL je Testlauf ueber den
regulaeren ``seed_import`` in ein tmp-DATA_DIR uebernommen (der Import-Pfad
ist damit selbst Teil der getesteten Strecke) und danach nur read-only
ueber die API gelesen — komplett lokal, kein Netz.

Belegtag ist der 2026-05-09 (Europe/Berlin): vier Wettbewerbe, die drei
Status beendet/live/anstehend nebeneinander. Die Fixierung ist in
``configs/beispiel_fixierung.yaml`` kuratiert und im Manifest der Kopie
unter ``beispiel_fixierung`` ausgewiesen.
"""

import json
import socket
import time

import pytest
from fastapi.testclient import TestClient

from squadvector_api import main, snapshot
from squadvector_api.main import app
from squadvector_pipeline.snapshot.seed import (
    default_seed_dir,
    find_seed_snapshot,
    seed_import,
)

client = TestClient(app)

# Die Repo-Kopie traegt einen ungefilterten Voll-Build und liegt deshalb nicht
# im oeffentlichen Repo (Lizenz-Grenze, ARCHITECTURE-SPINE.md "Attribution &
# Redistribution"). Ohne Kopie fehlt die Fixture, nicht die Funktion: die
# Strecke ist dann unbelegt, nicht kaputt, und ein Fehlschlag waere die falsche
# Aussage. Auf einer Arbeitskopie mit seed/ laufen die Tests unveraendert.
pytestmark = pytest.mark.skipif(
    find_seed_snapshot(default_seed_dir()) is None,
    reason="Keine seed/-Kopie im Repo, Snapshot lokal bauen (siehe seed/README.md)",
)

_LOKALE_HOSTS = ("localhost", "127.0.0.1", "::1")


@pytest.fixture(autouse=True)
def kein_netz(monkeypatch):
    """Netzfrei-Guard (Spiegel von pipeline/tests/conftest.no_network):
    Socket-Verbindungen ausser localhost sind ein Testfehler — "kein Netz"
    wird damit erzwungen, nicht nur behauptet. Der TestClient laeuft
    in-process und braucht selbst keine Sockets."""
    original_connect = socket.socket.connect

    def _guarded_connect(self, address, *args, **kwargs):
        # AF_INET/AF_INET6-Adressen sind Tupel (host, port, ...);
        # AF_UNIX-Pfade (str/bytes) sind lokal und bleiben erlaubt.
        if isinstance(address, tuple):
            host = address[0]
            if isinstance(host, bytes):
                host = host.decode("utf-8", "replace")
            if host not in _LOKALE_HOSTS:
                raise AssertionError(
                    f"Test hat versucht, das Netz zu erreichen: {address!r}"
                )
        return original_connect(self, address, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", _guarded_connect)

FIXIERUNGS_TAG = "2026-05-09"
LIVE_GAME_ID = 4634535  # VfL Wolfsburg - Bayern Muenchen, live Minute 63, 0:1
ANSTEHEND_GAME_ID = 4646011  # Atletico - Celta, anstehend (Panels entfernt)
BEENDET_GAME_ID = 4634536  # FC Augsburg - Gladbach 3:1, alle Panels gefuellt
NOT_COVERED_GAME_ID = 4626152  # Liverpool - Chelsea (GB1): keine match_stats
UNBEKANNTE_GAME_ID = 999999999

# Grobe Latenz-Schranke (NFR-6): geprueft in einem eigenen Latenz-Test
# (test_latenz_*), nie in den funktionalen Tests — eine langsame CI-Platte
# soll keinen Fach-Test kippen.
LATENZ_SCHRANKE_S = 2.0


@pytest.fixture(scope="session")
def seed_import_session(tmp_path_factory):
    """Einmaliger seed-import der Repo-Kopie in ein Session-DATA_DIR."""
    data_dir = tmp_path_factory.mktemp("seed-data")
    version = seed_import(data_dir, default_seed_dir())
    return data_dir, version


@pytest.fixture(scope="session")
def api_aufgewaermt(seed_import_session):
    """Einmalige Aufwaermung je Testlauf (ersetzt das fruehere Modul-Global):
    die allerersten Requests zahlen Prozess-Startkosten, die nichts mit der
    Endpoint-Latenz gegen den lokalen Snapshot (NFR-6) zu tun haben — duckdb
    importiert beim ersten date-Parameter lazy pandas, was aus einem
    /mnt-venv (9p) mehrere Sekunden kosten kann. Aufgewaermt werden
    Tagesliste UND Detail; danach messen die Tests den stationaeren
    Zustand."""
    data_dir, _version = seed_import_session
    mp = pytest.MonkeyPatch()
    mp.setenv("DATA_DIR", str(data_dir))
    snapshot.reset_cache()
    main._LINEUPS_VERFUEGBAR_MEMO.clear()
    try:
        client.get("/api/games", params={"date": FIXIERUNGS_TAG})
        client.get(f"/api/games/{BEENDET_GAME_ID}")
    finally:
        mp.undo()
        snapshot.reset_cache()
        main._LINEUPS_VERFUEGBAR_MEMO.clear()


@pytest.fixture(autouse=True)
def seed_data_dir(
    seed_import_session, api_aufgewaermt, isolated_data_dir, monkeypatch
):
    """Ueberstimmt das leere DATA_DIR aus conftest.isolated_data_dir mit dem
    Session-Import (Abhaengigkeit erzwingt die Reihenfolge); der
    Cache-Reset je Test bleibt beim conftest-Teardown."""
    data_dir, version = seed_import_session
    monkeypatch.setenv("DATA_DIR", str(data_dir))
    snapshot.reset_cache()
    main._LINEUPS_VERFUEGBAR_MEMO.clear()
    yield version
    snapshot.reset_cache()
    main._LINEUPS_VERFUEGBAR_MEMO.clear()


def _detail(game_id: int) -> dict:
    response = client.get(f"/api/games/{game_id}")
    assert response.status_code == 200
    body = response.json()
    assert body["data"] is not None
    return body["data"]


# --- Tagesliste --------------------------------------------------------------


def test_tagesliste_belegtag_mehrere_wettbewerbe_kuratiert(seed_data_dir):
    response = client.get("/api/games", params={"date": FIXIERUNGS_TAG})
    assert response.status_code == 200
    body = response.json()
    assert body["meta"]["snapshot_id"] == seed_data_dir
    gruppen = body["data"]["gruppen"]
    # Mehrere Wettbewerbe am Belegtag, kuratierte Reihenfolge aus
    # configs/domain.yaml (L1 vor GB1 vor ES1 vor IT1).
    assert [g["code"] for g in gruppen] == ["L1", "GB1", "ES1", "IT1"]
    assert gruppen[0]["name"] == "Bundesliga"
    # Alle drei Status nebeneinander (Gutachter-Demo).
    status = {
        spiel["status"] for gruppe in gruppen for spiel in gruppe["spiele"]
    }
    assert status == {"beendet", "live", "anstehend"}


def test_tagesliste_berlin_bucketing(seed_data_dir):
    """Anstoss 16:30 UTC = 18:30 Berlin gehoert zum 09., nie zum 10.;
    TM-historische Spiele ohne Anstosszeit bucketen ueber ihr Quell-Datum."""
    tag = client.get("/api/games", params={"date": FIXIERUNGS_TAG}).json()["data"]
    ids = {
        spiel["game_id"]
        for gruppe in tag["gruppen"]
        for spiel in gruppe["spiele"]
    }
    assert LIVE_GAME_ID in ids  # kickoff_utc-Bucketing (UTC-Fenster)
    assert ANSTEHEND_GAME_ID in ids  # date-Bucketing (kickoff NULL)

    folgetag = client.get("/api/games", params={"date": "2026-05-10"}).json()["data"]
    folge_ids = {
        spiel["game_id"]
        for gruppe in folgetag["gruppen"]
        for spiel in gruppe["spiele"]
    }
    assert LIVE_GAME_ID not in folge_ids


def test_tagesliste_live_zeile_mit_minute_und_zwischenstand(seed_data_dir):
    tag = client.get("/api/games", params={"date": FIXIERUNGS_TAG}).json()["data"]
    zeilen = {
        spiel["game_id"]: spiel
        for gruppe in tag["gruppen"]
        for spiel in gruppe["spiele"]
    }
    live = zeilen[LIVE_GAME_ID]
    # Status und Minute kommen aus dem Snapshot (nie aus der Systemuhr/
    # Anstosszeit): fixiertes Tupel 2. Halbzeit, Minute 63.
    assert live["status"] == "live"
    assert live["minute"] == {"period": 2, "minute": 63, "added": None}
    assert (live["home_goals"], live["away_goals"]) == (0, 1)  # Zwischenstand

    anstehend = zeilen[ANSTEHEND_GAME_ID]
    assert anstehend["status"] == "anstehend"
    assert anstehend["minute"] is None
    assert anstehend["home_goals"] is None and anstehend["away_goals"] is None
    assert anstehend["vorhersage"]["absence"]["code"] == "no_prediction"


# --- Spieldetail beendet ------------------------------------------------------


def test_spieldetail_beendet_spielkopf_h2h_form(seed_data_dir):
    data = _detail(BEENDET_GAME_ID)
    spiel = data["spiel"]
    assert spiel["status"] == "beendet"
    assert spiel["home_name"] == "FC Augsburg"
    assert (spiel["home_goals"], spiel["away_goals"]) == (3, 1)
    assert data["wettbewerb_name"] == "Bundesliga"
    assert data["datum"] == FIXIERUNGS_TAG
    assert data["spieltag"] == "33. Matchday"
    # H2H: fruehere Duelle vorhanden (keine Auffuellung noetig), Form beider
    # Teams als volle 5er-Baender.
    assert 1 <= len(data["h2h"]) <= 5
    assert all(h["home_goals"] is not None for h in data["h2h"])
    assert len(data["form_heim"]["spiele"]) == 5
    assert len(data["form_auswaerts"]["spiele"]) == 5
    assert all(
        f["ausgang"] in ("S", "U", "N") for f in data["form_heim"]["spiele"]
    )


def test_spieldetail_beendet_statistiken_mit_perioden(seed_data_dir):
    statistiken = _detail(BEENDET_GAME_ID)["statistiken"]
    assert statistiken["absence"] is None
    perioden = statistiken["data"]["perioden"]
    assert [p["periode"] for p in perioden] == ["gesamt", "1hz", "2hz"]
    for periode in perioden:
        assert periode["kategorien"], "Periode ohne Kategorien"
        for kategorie in periode["kategorien"]:
            assert kategorie["quelle"]


def test_spieldetail_beendet_timeline_sortiert(seed_data_dir):
    timeline = _detail(BEENDET_GAME_ID)["timeline"]
    assert timeline["absence"] is None
    events = timeline["data"]["events"]
    assert events
    tupel = [
        (e["periode"], e["minute"], e["minute_added"] or 0) for e in events
    ]
    assert tupel == sorted(tupel), "Events nicht in Minutenreihenfolge"
    tore = [e for e in events if e["typ"] == "tor"]
    assert len(tore) == 4  # Endstand 3:1
    assert all(t["spieler"] is not None for t in tore)


def test_spieldetail_beendet_momentum(seed_data_dir):
    momentum = _detail(BEENDET_GAME_ID)["momentum"]
    assert momentum is not None
    # Alt-Seed (Schema 1, ohne datenbasis-Spalte): die API bildet die
    # alte quelle "eigene-berechnung" auf die Datenbasis ab, die Herkunft
    # (quelle) bleibt die tatsaechliche alte quelle, nie hart "sofascore"
    # (M2, AR-11).
    assert momentum["datenbasis"] == "eigene-berechnung"
    assert momentum["quelle"] == "eigene-berechnung"
    assert len(momentum["punkte"]) >= 90
    assert all(-100 <= p["wert"] <= 100 for p in momentum["punkte"])
    assert len(momentum["tore"]) == 4


def test_spieldetail_beendet_aufstellungen_koordinaten(seed_data_dir):
    aufstellungen = _detail(BEENDET_GAME_ID)["aufstellungen"]
    assert aufstellungen["absence"] is None
    data = aufstellungen["data"]
    for seite in ("startelf_heim", "startelf_auswaerts"):
        startelf = data[seite]
        assert len(startelf) == 11
        # Kanonischer Wertebereich (AR-14): [0, 105] x [0, 68].
        for spieler in startelf:
            assert spieler["x"] is not None and 0 <= spieler["x"] <= 105
            assert spieler["y"] is not None and 0 <= spieler["y"] <= 68
    assert data["bank_heim"] and data["bank_auswaerts"]
    assert data["quelle"] == "transfermarkt"


# --- Fixierte Belegfaelle: live und anstehend ---------------------------------


def test_live_spiel_status_und_minute_aus_dem_snapshot(seed_data_dir):
    data = _detail(LIVE_GAME_ID)
    spiel = data["spiel"]
    assert spiel["status"] == "live"
    assert spiel["minute"] == {"period": 2, "minute": 63, "added": None}
    # Zwischenstand aus den Events bis Minute 63, nie der Endstand.
    assert (spiel["home_goals"], spiel["away_goals"]) == (0, 1)
    # End-Statistiken sind entfernt: der live-Absence-Text greift.
    assert data["statistiken"]["data"] is None
    assert data["statistiken"]["absence"]["code"] == "not_covered"
    assert "läuft noch" in data["statistiken"]["absence"]["erklaerung"]
    # Timeline und Momentum sind bis zur fixierten Minute gekappt.
    events = data["timeline"]["data"]["events"]
    assert events
    assert max(e["minute"] + (e["minute_added"] or 0) for e in events) <= 63
    assert max(p["minute"] for p in data["momentum"]["punkte"]) <= 63
    # Live zeigt reale Aufstellungen (Story 2.5), keine Absence.
    assert data["aufstellungen"]["data"] is not None
    assert len(data["aufstellungen"]["data"]["startelf_heim"]) == 11


def test_anstehendes_spiel_absencen(seed_data_dir):
    data = _detail(ANSTEHEND_GAME_ID)
    spiel = data["spiel"]
    assert spiel["status"] == "anstehend"
    assert spiel["minute"] is None
    assert spiel["home_goals"] is None and spiel["away_goals"] is None
    # Aufstellungs-Absence no_prediction (Prognose folgt, Epic 7).
    assert data["aufstellungen"]["data"] is None
    assert data["aufstellungen"]["absence"]["code"] == "no_prediction"
    # Vorhersage-Slot: typisierte no_prediction-Absence (Epic 5 fuellt data).
    assert data["vorhersage"]["data"] is None
    assert data["vorhersage"]["absence"]["code"] == "no_prediction"
    assert spiel["vorhersage"]["absence"]["code"] == "no_prediction"
    # Panels sind entfernt: Statistiken/Timeline als Absence, Momentum null.
    assert data["statistiken"]["absence"]["code"] == "not_covered"
    assert data["timeline"]["absence"]["code"] == "not_covered"
    assert data["momentum"] is None


# --- Absence-Vertraege und 404 ------------------------------------------------


def test_registrierte_id_ohne_statistiken_liefert_200_mit_absence(seed_data_dir):
    """not_covered-Belegfall: beendetes Premier-League-Spiel ohne
    match_stats-Zeilen — 200 mit typisierter Absence samt Verfuegbar-Zeile."""
    response = client.get(f"/api/games/{NOT_COVERED_GAME_ID}")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["spiel"]["status"] == "beendet"
    absence = data["statistiken"]["absence"]
    assert absence["code"] == "not_covered"
    assert absence["erklaerung"]
    assert absence["verfuegbar"] and absence["verfuegbar"].startswith("Verfügbar:")


def test_unbekannte_id_liefert_404_problem_json(seed_data_dir):
    response = client.get(f"/api/games/{UNBEKANNTE_GAME_ID}")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    problem = response.json()
    assert problem["status"] == 404
    assert str(UNBEKANNTE_GAME_ID) in problem["detail"]
    assert problem["title"]


def test_meta_endpoint_traegt_snapshot_und_datenstand(seed_data_dir):
    body = client.get("/api/meta").json()
    assert body["meta"]["snapshot_id"] == seed_data_dir
    assert body["meta"]["cutoff_utc"]
    # schema_version meldet die Version des AKTIVEN Snapshots (M3): der Seed
    # traegt 1, nicht die von der App unterstuetzte 2 — sonst leitet ein
    # Konsument aus der 2 faelschlich ab, die neuen Tabellen existierten.
    assert body["data"]["schema_version"] == 1


# --- Latenz (NFR-6) -----------------------------------------------------------


def test_latenz_endpoints_unter_schranke(seed_data_dir):
    """NFR-6 separat vom Funktionalen: im aufgewaermten Zustand (Session-
    Warmup fuer Tagesliste und Detail) bleibt jeder Endpoint-Aufruf gegen
    den lokalen Snapshot deutlich unter der Schranke."""
    faelle = [
        ("/api/games", {"params": {"date": FIXIERUNGS_TAG}}),
        (f"/api/games/{BEENDET_GAME_ID}", {}),
        (f"/api/games/{LIVE_GAME_ID}", {}),
        ("/api/meta", {}),
    ]
    for pfad, kwargs in faelle:
        start = time.perf_counter()
        response = client.get(pfad, **kwargs)
        dauer = time.perf_counter() - start
        assert response.status_code == 200
        assert dauer < LATENZ_SCHRANKE_S, (
            f"{pfad} brauchte {dauer:.2f}s (>= {LATENZ_SCHRANKE_S:.0f}s)"
        )


# --- Alt-Snapshot-Regression (Story 10.1) ------------------------------------


def test_vor_10_1_snapshot_bleibt_voll_bedienbar(seed_data_dir):
    """Der reale Snapshot unter seed/0028_20260712/ stammt VOR Story 10.1: er
    kennt weder die Request-Bilanz noch die Zuordnungs-Statistik im Manifest,
    weder die sofascore-/cache-Parameter noch den Check-Typ completeness.

    Genau das ist der Alt-Snapshot-Fall (AR-11): fehlende Felder sind eine
    typisierte Absenz, nie 0 und nie ein 500. Der Test laeuft bewusst gegen die
    echte Repo-Kopie und nicht gegen eine handgeschriebene Minimal-Fixture —
    die haette genau die Felder, die hier fehlen sollen.
    """
    seed_dir = next(p for p in default_seed_dir().iterdir() if p.is_dir())
    manifest = json.loads((seed_dir / "manifest.json").read_text(encoding="utf-8"))
    # Vorbedingung des Tests: die 10.1-Felder fehlen wirklich.
    assert "requests" not in manifest
    assert "zuordnung" not in manifest
    assert "sofascore" not in manifest["parameters"]
    assert {s["source"]: s["coverage_rows"] for s in manifest["sources"]}[
        "sofascore"
    ] == 0

    # Alle Daten-Endpunkte bleiben voll bedienbar.
    for pfad, params in (
        ("/api/meta", None),
        ("/api/data/sources", None),
        ("/api/data/coverage", None),
        ("/api/data/dq", None),
        ("/api/games", {"date": FIXIERUNGS_TAG}),
        (f"/api/games/{BEENDET_GAME_ID}", None),
        (f"/api/games/{LIVE_GAME_ID}", None),
        (f"/api/games/{ANSTEHEND_GAME_ID}", None),
        (f"/api/games/{NOT_COVERED_GAME_ID}", None),
        ("/api/mapping/report", None),
        ("/api/mapping/queue", None),
    ):
        response = client.get(pfad, params=params)
        assert response.status_code == 200, f"{pfad}: {response.status_code}"
        assert response.json()["data"] is not None

    # Der Pruefumfang des Alt-Snapshots kennt den Check-Typ completeness nicht:
    # check_type ist ein freier String, die API rendert ihn unveraendert.
    dq = client.get("/api/data/dq").json()["data"]
    check_typen = {eintrag["check_type"] for eintrag in dq["scope"]}
    assert "completeness" not in check_typen
    assert check_typen  # der Pruefumfang bleibt sichtbar, nie leer


def test_alt_seed_v1_bleibt_unter_gebumpter_schema_version_bedienbar(seed_data_dir):
    """Story 10.2: der Bump auf Schema-Version 2 verweigert den v1-Seed NICHT.

    Der Seed traegt Schema-Version 1 und kennt die neuen Spieler-Statistik-
    Tabellen nicht. Er liegt aber im kompatiblen Bereich
    [MIN_SUPPORTED_SCHEMA_VERSION, SNAPSHOT_SCHEMA_VERSION]: die API bedient ihn
    voll (200), statt ihn wegen Schema-Mismatch zu verweigern oder mit 500 zu
    scheitern (AR-11). Der Seed ist offline nicht neu baubar (kein Roh-Bestand
    im Repo), deshalb ist der Kompatibilitaets-Bereich der saubere Pfad.
    """
    from squadvector_core.schema import (
        MIN_SUPPORTED_SCHEMA_VERSION,
        SNAPSHOT_SCHEMA_VERSION,
    )

    assert SNAPSHOT_SCHEMA_VERSION == 4
    assert MIN_SUPPORTED_SCHEMA_VERSION <= 1 <= SNAPSHOT_SCHEMA_VERSION
    # Der Seed selbst traegt weiterhin Schema-Version 1 (kein Neu-Build).
    seed_dir = next(p for p in default_seed_dir().iterdir() if p.is_dir())
    manifest = json.loads((seed_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["schema_version"] == 1
    # Er wird trotzdem aktiviert und bedient, nicht wegen Schema-Mismatch
    # verweigert (kompatibler Bereich).
    body = client.get("/api/meta").json()
    assert body["meta"]["snapshot_id"] == seed_data_dir
    # meta.data.schema_version meldet die Version des SERVIERTEN Snapshots (1),
    # nicht die App-Konstante (2) — so weiss ein Konsument, dass die neuen
    # Tabellen hier fehlen (M3).
    assert body["data"]["schema_version"] == 1
    # Detail-Endpunkt voll bedienbar trotz fehlender player_match_stats-Tabelle.
    assert client.get(f"/api/games/{BEENDET_GAME_ID}").status_code == 200
