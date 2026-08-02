"""CLI-Tests: Parser plus der Backfill-Job (Story 10.1).

Netzfrei: alle Sofascore-Antworten kommen als JSON-Fixtures ueber den
injizierbaren ``fetch_json``-Parameter (Muster aus
test_snapshot_match_stats.py), der no_network-Guard sichert das ab.
"""

import json
from datetime import datetime, timezone

import duckdb
import pytest
import yaml
from snapshot_fixtures import domain_yaml

from squadvector_core.jobs import JobsConfig, read_status
from squadvector_pipeline.cli import main
from squadvector_pipeline.inventory.throttle import Throttle
from squadvector_pipeline.snapshot.backfill import (
    lade_zielspiele,
    round_robin,
    run_backfill,
)
from squadvector_pipeline.snapshot.match_stats import (
    SOFASCORE_API,
    FetchFehler,
    TargetGame,
)

pytestmark = pytest.mark.usefixtures("no_network")

JOBS_CONFIG = JobsConfig(heartbeat_seconds=5, orphan_after_seconds=30, keep_last=10)
JOB_ID = "20260714T120000Z_a1b2c3"

START_TS = int(datetime(2026, 5, 9, 13, 30, tzinfo=timezone.utc).timestamp())

SEASONS_URL = f"{SOFASCORE_API}/unique-tournament/35/seasons"
EVENTS_URL = f"{SOFASCORE_API}/unique-tournament/35/season/77333/events/round/33"
STATS_URL = f"{SOFASCORE_API}/event/111/statistics"
GRAPH_URL = f"{SOFASCORE_API}/event/111/graph"
INCIDENTS_URL = f"{SOFASCORE_API}/event/111/incidents"
LINEUPS_URL = f"{SOFASCORE_API}/event/111/lineups"
SHOTMAP_URL = f"{SOFASCORE_API}/event/111/shotmap"

SEASONS_PAYLOAD = {"seasons": [{"year": "24/25", "id": 77333}]}
EVENTS_PAYLOAD = {
    "events": [
        {
            "id": 111,
            "startTimestamp": START_TS,
            "homeTeam": {"name": "FC Bayern München"},
            "awayTeam": {"name": "Bayer 04 Leverkusen"},
        }
    ]
}

# Backfill-Fenster mit genau einer Stufe (L1 2024).
FENSTER_YAML = """\
sofascore:
  backfill:
    request_budget: 50
    throttle_seconds: 1.0
    abort_on_status: [403, 429]
    max_fehler_serie: 10
    fenster:
      - ligen: [L1]
        saisons: [2024]
cache:
  strip_fields:
    lineups: [missingPlayers]
"""

L1_SPIEL = [
    1001, "L1", 2024, "33. Matchday", "2026-05-09",
    "FC Bayern München", "Bayer 04 Leverkusen",
]


class _Fetcher:
    """Fixture-Fetcher: URL -> Payload oder Exception, zaehlt Aufrufe."""

    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def __call__(self, url):
        self.calls.append(url)
        result = self.responses[url]
        if isinstance(result, Exception):
            raise result
        return result


def _happy_fetcher():
    return _Fetcher(
        {
            SEASONS_URL: SEASONS_PAYLOAD,
            EVENTS_URL: EVENTS_PAYLOAD,
            STATS_URL: {"statistics": [{"period": "ALL", "groups": []}]},
            GRAPH_URL: {"graphPoints": [{"minute": 1, "value": 10}]},
            INCIDENTS_URL: {"incidents": [{"incidentType": "period"}]},
            LINEUPS_URL: {"home": {"players": []}, "away": {"players": []}},
            SHOTMAP_URL: {"shotmap": []},
        }
    )


@pytest.fixture
def configs_dir(tmp_path, monkeypatch):
    cfg = tmp_path / "configs"
    cfg.mkdir()
    (cfg / "domain.yaml").write_text(
        domain_yaml(sofascore_section=FENSTER_YAML), encoding="utf-8"
    )
    monkeypatch.setenv("CONFIGS_DIR", str(cfg))
    return cfg


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    d = tmp_path / "data"
    d.mkdir()
    monkeypatch.setenv("DATA_DIR", str(d))
    return d


def _aktiver_snapshot(data_dir, spiele):
    """Minimaler aktiver Snapshot: nur core.game (die Backfill-Zielmenge)."""
    version = "0001_20260712"
    snapshot_dir = data_dir / "snapshots" / version
    snapshot_dir.mkdir(parents=True)
    con = duckdb.connect(str(snapshot_dir / "squadvector.duckdb"))
    try:
        con.execute('CREATE SCHEMA IF NOT EXISTS "core"')
        con.execute(
            "CREATE TABLE core.game (game_id BIGINT, competition_id VARCHAR, "
            "season BIGINT, round VARCHAR, date DATE, home_club_name VARCHAR, "
            "away_club_name VARCHAR, status VARCHAR)"
        )
        con.executemany(
            "INSERT INTO core.game VALUES (?, ?, ?, ?, ?, ?, ?, 'beendet')", spiele
        )
    finally:
        con.close()
    (data_dir / "snapshots" / "active.json").write_text(
        json.dumps({"version": version}), encoding="utf-8"
    )
    return version


def _run_backfill(data_dir, fetcher):
    return run_backfill(
        data_dir,
        JOBS_CONFIG,
        job_id=JOB_ID,
        fetch_json=fetcher,
        throttle=Throttle(0),
    )


def _status(data_dir):
    return read_status(data_dir / "jobs" / JOB_ID)


# --- Parser ---------------------------------------------------------------


def test_cli_help_exits_zero(capsys):
    with pytest.raises(SystemExit) as excinfo:
        main(["--help"])
    assert excinfo.value.code == 0
    # argparse bricht anhand der Terminalbreite um; fuer den Inhaltsvertrag
    # ist die normalisierte Wortfolge relevant, nicht das Layout.
    help_text = " ".join(capsys.readouterr().out.split())
    assert "usage: squadvector-pipeline" in help_text
    assert "Goalgebra Daten-Pipeline." in help_text


def test_cli_without_args_returns_zero():
    assert main([]) == 0


def test_cv_messbasis_ist_geparst_und_verdrahtet(monkeypatch):
    """Story 8.6: das Subkommando erreicht seinen Handler mit allen Argumenten."""
    from squadvector_pipeline import cli

    gesehen = {}

    def fake(args):
        gesehen.update(vars(args))
        return 0

    monkeypatch.setattr(cli, "_cmd_cv_messbasis", fake)
    code = main(
        [
            "cv-messbasis",
            "--video",
            "/tmp/segment.mp4",
            "--gsr",
            "/tmp/segment_gsr.json",
            "--minuten",
            "2.5",
            "--ausgabe",
            "/tmp/messbasis",
        ]
    )
    assert code == 0
    assert gesehen["video"] == "/tmp/segment.mp4"
    assert gesehen["gsr"] == "/tmp/segment_gsr.json"
    assert gesehen["minuten"] == 2.5
    assert gesehen["ausgabe"] == "/tmp/messbasis"


@pytest.mark.parametrize("minuten", ["0", "-1", "nan", "inf"])
def test_cv_messbasis_weist_ein_segment_ohne_dauer_ab(minuten, capsys):
    """--minuten ohne endliche positive Dauer endet mit Exit 2.

    nan und inf passieren jeden Groessenvergleich und brechen erst in der
    Frame-Rechnung mit ValueError bzw. OverflowError, also mit Traceback
    statt mit deutschem Grund.
    """
    code = main(
        [
            "cv-messbasis",
            "--video",
            "/tmp/segment.mp4",
            "--gsr",
            "/tmp/segment_gsr.json",
            "--minuten",
            minuten,
            "--ausgabe",
            "/tmp/messbasis",
        ]
    )
    assert code == 2
    assert "--minuten muss eine endliche Zahl groesser 0 sein" in capsys.readouterr().err


def test_cv_ball_sonde_ist_geparst_und_verdrahtet(monkeypatch):
    """Story 8.10: das Subkommando erreicht seinen Handler mit allen Argumenten.

    Ein Subparser ohne Dispatch-Zeile faellt still auf die Hilfe zurueck und
    gibt Exit 0, ohne je gemessen zu haben.
    """
    from squadvector_pipeline import cli

    gesehen = {}

    def fake(args):
        gesehen.update(vars(args))
        return 0

    monkeypatch.setattr(cli, "_cmd_cv_ball_sonde", fake)
    code = main(
        [
            "cv-ball-sonde",
            "--video",
            "/tmp/segment.mp4",
            "--gsr",
            "/tmp/segment_gsr.json",
            "--minuten",
            "2.5",
            "--ausgabe",
            "/tmp/ball-sonde",
        ]
    )
    assert code == 0
    assert gesehen["video"] == "/tmp/segment.mp4"
    assert gesehen["gsr"] == "/tmp/segment_gsr.json"
    assert gesehen["minuten"] == 2.5
    assert gesehen["ausgabe"] == "/tmp/ball-sonde"


@pytest.mark.parametrize("minuten", ["0", "-1", "nan", "inf"])
def test_cv_ball_sonde_weist_ein_segment_ohne_dauer_ab(minuten, capsys):
    """--minuten ohne endliche positive Dauer endet mit Exit 2 und deutschem Grund."""
    code = main(
        [
            "cv-ball-sonde",
            "--video",
            "/tmp/segment.mp4",
            "--gsr",
            "/tmp/segment_gsr.json",
            "--minuten",
            minuten,
            "--ausgabe",
            "/tmp/ball-sonde",
        ]
    )
    assert code == 2
    assert "--minuten muss eine endliche Zahl groesser 0 sein" in capsys.readouterr().err


def test_cv_formatspanne_ist_geparst_und_verdrahtet(monkeypatch):
    """Story 8.14: das Subkommando erreicht seinen Handler mit allen Argumenten.

    Ein Subparser ohne Dispatch-Zeile faellt still auf die Hilfe zurueck und
    gibt Exit 0, ohne je gemessen zu haben.
    """
    from squadvector_pipeline import cli

    gesehen = {}

    def fake(args):
        gesehen.update(vars(args))
        return 0

    monkeypatch.setattr(cli, "_cmd_cv_formatspanne", fake)
    code = main(
        [
            "cv-formatspanne",
            "--verzeichnis",
            "files",
            "--ausgabe",
            "/tmp/formatspanne",
            "--klipp-s",
            "10",
        ]
    )
    assert code == 0
    assert gesehen["verzeichnis"] == "files"
    assert gesehen["ausgabe"] == "/tmp/formatspanne"
    assert gesehen["klipp_s"] == 10.0


def test_cv_formatspanne_ohne_klipp_s_reicht_none_durch(monkeypatch):
    """Ohne Override bleibt der Config-Wert wirksam, der Handler bekommt None."""
    from squadvector_pipeline import cli

    gesehen = {}

    monkeypatch.setattr(cli, "_cmd_cv_formatspanne", lambda args: gesehen.update(vars(args)) or 0)
    code = main(["cv-formatspanne", "--verzeichnis", "files", "--ausgabe", "/tmp/formatspanne"])
    assert code == 0
    assert gesehen["klipp_s"] is None


@pytest.mark.parametrize("klipp_s", ["0", "-1", "nan", "inf"])
def test_cv_formatspanne_weist_einen_klipp_ohne_dauer_ab(klipp_s, capsys):
    """--klipp-s ohne endliche positive Dauer endet mit Exit 2 und deutschem Grund."""
    code = main(
        [
            "cv-formatspanne",
            "--verzeichnis",
            "files",
            "--ausgabe",
            "/tmp/formatspanne",
            "--klipp-s",
            klipp_s,
        ]
    )
    assert code == 2
    assert "--klipp-s muss eine endliche Zahl groesser 0 sein" in capsys.readouterr().err


def test_cv_nachtraining_ist_geparst_und_verdrahtet(monkeypatch):
    """Story 8.8: --video ist wiederholbar und erreicht den Handler als Liste."""
    from squadvector_pipeline import cli

    gesehen = {}

    def fake(args):
        gesehen.update(vars(args))
        return 0

    monkeypatch.setattr(cli, "_cmd_cv_nachtraining", fake)
    code = main(
        [
            "cv-nachtraining",
            "--video",
            "/tmp/eins.mp4",
            "--video",
            "/tmp/zwei.mp4",
            "--max-frames-je-video",
            "60",
            "--arbeitsverzeichnis",
            "/tmp/nachtraining",
            "--ausgabe",
            "goalgebra/dfine-medium-probe",
        ]
    )
    assert code == 0
    assert gesehen["video"] == ["/tmp/eins.mp4", "/tmp/zwei.mp4"]
    assert gesehen["max_frames_je_video"] == 60
    assert gesehen["arbeitsverzeichnis"] == "/tmp/nachtraining"
    assert gesehen["ausgabe"] == "goalgebra/dfine-medium-probe"


def test_cv_nachtraining_gate_ist_geparst_und_verdrahtet(monkeypatch):
    from squadvector_pipeline import cli

    gesehen = {}

    def fake(args):
        gesehen.update(vars(args))
        return 0

    monkeypatch.setattr(cli, "_cmd_cv_nachtraining_gate", fake)
    code = main(
        [
            "cv-nachtraining-gate",
            "--video",
            "/tmp/segment.mp4",
            "--gsr",
            "/tmp/segment_gsr.json",
            "--gewichte",
            "goalgebra/dfine-medium-nachtrainiert",
            "--ausgabe",
            "/tmp/nachtrainings-gate",
        ]
    )
    assert code == 0
    assert gesehen["video"] == "/tmp/segment.mp4"
    assert gesehen["gsr"] == "/tmp/segment_gsr.json"
    assert gesehen["gewichte"] == "goalgebra/dfine-medium-nachtrainiert"
    assert gesehen["minuten"] == 10.0  # Default
    assert gesehen["ausgabe"] == "/tmp/nachtrainings-gate"


@pytest.mark.parametrize("minuten", ["0", "-1", "nan", "inf"])
def test_cv_nachtraining_gate_weist_ein_segment_ohne_dauer_ab(minuten, capsys):
    """nan und inf passieren jeden Groessenvergleich und braechen sonst mit
    Traceback statt mit deutschem Grund."""
    code = main(
        [
            "cv-nachtraining-gate",
            "--video",
            "/tmp/segment.mp4",
            "--gsr",
            "/tmp/segment_gsr.json",
            "--minuten",
            minuten,
            "--gewichte",
            "goalgebra/dfine-medium-nachtrainiert",
            "--ausgabe",
            "/tmp/nachtrainings-gate",
        ]
    )
    assert code == 2
    assert "--minuten muss eine endliche Zahl groesser 0 sein" in capsys.readouterr().err


# --- Backfill (Story 10.1) ------------------------------------------------


def test_backfill_waermt_alle_endpunkte(data_dir, configs_dir):
    """Der Backfill waermt den Bestand FUER DEN BUILD und holt deshalb genau
    die Endpunkte, die der Build braucht: statistics, graph, incidents,
    lineups (Story 10.2) UND shotmap (Story 10.3). Ohne einen davon kostet
    jedes Spiel im Folge-Build weiter einen Request."""
    _aktiver_snapshot(data_dir, [L1_SPIEL])
    fetcher = _happy_fetcher()
    assert _run_backfill(data_dir, fetcher) == 0
    assert STATS_URL in fetcher.calls
    assert GRAPH_URL in fetcher.calls
    assert INCIDENTS_URL in fetcher.calls
    assert LINEUPS_URL in fetcher.calls
    assert SHOTMAP_URL in fetcher.calls
    raw = data_dir / "raw" / "sofascore"
    assert (raw / "statistics_111.json").exists()
    assert (raw / "graph_111.json").exists()
    assert (raw / "incidents_111.json").exists()
    assert (raw / "lineups_111.json").exists()
    assert (raw / "shotmap_111.json").exists()
    # Persistierte Zuordnung: der Folge-Build liest sie und fuzzt nicht mehr.
    zuordnung = json.loads((raw / "event_map.json").read_text(encoding="utf-8"))
    assert zuordnung["zuordnungen"]["1001"]["event_id"] == 111
    status = _status(data_dir)
    assert status.state == "succeeded"
    assert status.sources[0].status == "ok"


def test_backfill_resume_kostet_null_requests(data_dir, configs_dir):
    """Bereits geholte Spiele stehen im Cache und in der Zuordnung: der
    zweite Lauf loest keinen einzigen Request aus."""
    _aktiver_snapshot(data_dir, [L1_SPIEL])
    assert _run_backfill(data_dir, _happy_fetcher()) == 0
    zweiter = _Fetcher({})  # jeder Netz-Zugriff waere ein KeyError
    assert _run_backfill(data_dir, zweiter) == 0
    assert zweiter.calls == []


def test_backfill_bricht_bei_erschoepftem_budget_ab(data_dir, configs_dir):
    """Nach erschoepftem Budget bricht die Schleife ab: die Restmenge wird
    nicht mit Cache-Reads durchlaufen. budget_offen zaehlt SPIELE."""
    spiele = [
        [1000 + i, "L1", 2024, "33. Matchday", "2026-05-09",
         f"Heimverein {i}", f"Gastverein {i}"]
        for i in range(3)
    ]
    _aktiver_snapshot(data_dir, spiele)
    (configs_dir / "domain.yaml").write_text(
        domain_yaml(
            sofascore_section=FENSTER_YAML.replace(
                "request_budget: 50", "request_budget: 2"
            )
        ),
        encoding="utf-8",
    )
    fetcher = _Fetcher({SEASONS_URL: SEASONS_PAYLOAD, EVENTS_URL: EVENTS_PAYLOAD})
    assert _run_backfill(data_dir, fetcher) == 0
    # Budget 2: die Discovery verbraucht es, danach bricht die Schleife ab.
    assert fetcher.calls == [SEASONS_URL, EVENTS_URL]
    status = _status(data_dir)
    assert status.sources[0].status == "budget_stopp"
    assert "wegen Budget offen" in status.sources[0].message


def test_backfill_ohne_nutzbaren_abruf_meldet_failed(data_dir, configs_dir):
    """Fehler- und Exit-Vertrag: scheitert jeder Abruf, ist der Job failed und
    die Quelle source_failed — nie ok."""
    _aktiver_snapshot(data_dir, [L1_SPIEL])
    fetcher = _Fetcher({SEASONS_URL: FetchFehler("HTTP 503", status=503)})
    assert _run_backfill(data_dir, fetcher) == 1
    status = _status(data_dir)
    assert status.state == "failed"
    assert status.sources[0].status == "fehler"
    assert "kein einziges Spiel gewaermt" in status.sources[0].message


def test_backfill_sperre_meldet_failed(data_dir, configs_dir):
    """403 stoppt den Backfill: der Lauf ist nicht abgeschlossen und meldet
    das auch so (kein stilles ok)."""
    _aktiver_snapshot(data_dir, [L1_SPIEL])
    fetcher = _Fetcher({SEASONS_URL: FetchFehler("HTTP 403", status=403)})
    assert _run_backfill(data_dir, fetcher) == 1
    status = _status(data_dir)
    assert status.state == "failed"
    assert status.sources[0].status == "fehler"
    assert "gesperrt" in status.sources[0].message


def test_backfill_exception_laesst_quelle_nie_auf_laeuft(data_dir, configs_dir):
    """Auch eine unerwartete Exception meldet die Quelle als failed."""
    _aktiver_snapshot(data_dir, [L1_SPIEL])

    def _boom(url):
        raise RuntimeError("etwas ganz anderes")

    assert _run_backfill(data_dir, _boom) == 1
    status = _status(data_dir)
    assert status.state == "failed"
    assert status.sources[0].status == "fehler"


def test_backfill_ohne_aktiven_snapshot_meldet_failed(data_dir, configs_dir):
    """Der Backfill liest die Zielspiele aus core.game des aktiven Snapshots:
    ohne ihn gibt es keine Zielmenge (deutsche Meldung, kein Traceback)."""
    assert _run_backfill(data_dir, _Fetcher({})) == 1
    status = _status(data_dir)
    assert status.state == "failed"
    assert "Kein aktiver Snapshot" in status.sources[0].message


def test_backfill_ohne_fenster_ist_ein_no_op(data_dir, tmp_path, monkeypatch, capsys):
    """Repo-Default fenster: []: nichts zu holen, Exit 0."""
    cfg = tmp_path / "configs"
    cfg.mkdir()
    (cfg / "domain.yaml").write_text(domain_yaml(), encoding="utf-8")
    monkeypatch.setenv("CONFIGS_DIR", str(cfg))
    assert run_backfill(data_dir, JOBS_CONFIG, fetch_json=_Fetcher({})) == 0
    assert "Kein Backfill-Fenster konfiguriert" in capsys.readouterr().out


def test_backfill_fenster_liga_ohne_turnier_id_bricht_die_config_ab():
    """Fenster-Ligen werden gegen match_stats.tournaments validiert, NICHT
    gegen mapping.register.competitions (das L2 und L3 enthaelt): eine
    L2-Stufe waere sonst ein dauerhaft rotes DQ-Gate."""
    from squadvector_pipeline.snapshot import SnapshotError
    from squadvector_pipeline.snapshot.match_stats import validate_sofascore_config

    domain = yaml.safe_load(
        domain_yaml(sofascore_section=FENSTER_YAML.replace("[L1]", "[L2]"))
    )
    with pytest.raises(SnapshotError, match="ohne Sofascore-Turnier-ID"):
        validate_sofascore_config(domain)


def test_backfill_cancel_stoppt_an_der_zielspiel_grenze(data_dir, configs_dir):
    """M6: Abbruch (Cancel) wirkt — der Backfill pollt die Cancel-Marke an der
    Zielspiel-Grenze und laeuft nicht bis zum Budget-Ende weiter."""
    _aktiver_snapshot(data_dir, [L1_SPIEL])
    job_dir = data_dir / "jobs" / JOB_ID
    job_dir.mkdir(parents=True)
    (job_dir / "cancel").write_text("", encoding="utf-8")
    fetcher = _happy_fetcher()
    assert _run_backfill(data_dir, fetcher) == 1
    # Cancel greift VOR dem ersten Abruf: kein Request geht raus.
    assert fetcher.calls == []
    status = _status(data_dir)
    assert status.state == "cancelled"


def test_zuordnung_invalidieren_ganz(data_dir, configs_dir):
    """M13: ohne Filter wird die ganze Zuordnung verworfen (event_map.json
    zurueckgesetzt), damit ein Folge-Build neu fuzzt."""
    raw = data_dir / "raw" / "sofascore"
    raw.mkdir(parents=True)
    (raw / "event_map.json").write_text(
        json.dumps(
            {
                "format": 1,
                "quelle": "sofascore",
                "zuordnungen": {"1001": {"event_id": 111, "score": 0.9, "method": "fuzzy"}},
            }
        ),
        encoding="utf-8",
    )
    assert main(["zuordnung-invalidieren"]) == 0
    daten = json.loads((raw / "event_map.json").read_text(encoding="utf-8"))
    assert daten["zuordnungen"] == {}


def test_zuordnung_invalidieren_je_liga(data_dir, configs_dir):
    """M13: mit --liga werden nur die Spiele dieses Wettbewerbs verworfen; die
    Zielspiele kommen aus core.game des aktiven Snapshots."""
    _aktiver_snapshot(
        data_dir,
        [
            L1_SPIEL,
            [2002, "GB1", 2024, "1. Matchday", "2024-08-24", "A", "B"],
        ],
    )
    raw = data_dir / "raw" / "sofascore"
    raw.mkdir(parents=True, exist_ok=True)
    (raw / "event_map.json").write_text(
        json.dumps(
            {
                "format": 1,
                "quelle": "sofascore",
                "zuordnungen": {
                    "1001": {"event_id": 111, "score": 0.9, "method": "fuzzy"},
                    "2002": {"event_id": 222, "score": 0.9, "method": "fuzzy"},
                },
            }
        ),
        encoding="utf-8",
    )
    assert main(["zuordnung-invalidieren", "--liga", "L1"]) == 0
    daten = json.loads((raw / "event_map.json").read_text(encoding="utf-8"))
    # Nur das L1-Spiel faellt weg, das GB1-Spiel bleibt.
    assert set(daten["zuordnungen"]) == {"2002"}


def test_cache_sweep_subkommando(data_dir, configs_dir, capsys):
    """Der Sweep ist als CLI-Befehl erreichbar (Art. 9 DSGVO)."""
    raw = data_dir / "raw" / "sofascore"
    raw.mkdir(parents=True)
    (raw / "lineups_111.json").write_text(
        json.dumps({"home": {"missingPlayers": [{"reason": 1}]}}), encoding="utf-8"
    )
    assert main(["cache-sweep"]) == 0
    ausgabe = capsys.readouterr().out
    assert "1 bereinigt" in ausgabe
    assert "missingPlayers" not in (raw / "lineups_111.json").read_text(encoding="utf-8")


# --- Round-Robin (nur im Backfill, nie in der Build-Phase) -----------------


def _target(game_id, liga, saison):
    return TargetGame(
        game_id=game_id,
        competition_id=liga,
        season=saison,
        round_number=1,
        date=datetime(2024, 8, 24).date(),
        home_name="H",
        away_name="A",
    )


def test_round_robin_verteilt_ueber_liga_mal_saison():
    """Der Backfill verteilt ueber Liga mal Saison: eine Abbruch-Luecke
    sammelt sich nicht geschlossen an einem Ende des Fensters. Innerhalb
    einer Gruppe bleibt die Eingabe-Reihenfolge stabil."""
    games = [
        _target(1, "L1", 2024), _target(2, "L1", 2024), _target(3, "L1", 2024),
        _target(4, "GB1", 2024), _target(5, "GB1", 2024),
        _target(6, "L1", 2023),
    ]
    verteilt = [g.game_id for g in round_robin(games)]
    # Gruppen sortiert: (GB1, 2024), (L1, 2023), (L1, 2024).
    assert verteilt == [4, 6, 1, 5, 2, 3]
    assert round_robin([]) == []


def test_backfill_reihenfolge_ist_round_robin_nicht_date_desc(data_dir, configs_dir):
    """Der Backfill-Modus nutzt Round-Robin — im Gegensatz zur BUILD-Phase,
    die ORDER BY date DESC behaelt (die App zeigt Tagesspiele, frisch beendete
    Spiele brauchen ihre Statistik zuerst)."""
    spiele = [
        [1, "L1", 2024, "1. Matchday", "2024-08-24", "A", "B"],
        [2, "L1", 2024, "2. Matchday", "2024-09-01", "C", "D"],
        [3, "GB1", 2024, "1. Matchday", "2024-08-25", "E", "F"],
    ]
    _aktiver_snapshot(data_dir, spiele)
    targets = lade_zielspiele(data_dir, {("L1", 2024), ("GB1", 2024)})
    # lade_zielspiele liefert date DESC, round_robin verteilt danach.
    assert [g.game_id for g in targets] == [2, 3, 1]
    assert [g.game_id for g in round_robin(targets)] == [3, 2, 1]
