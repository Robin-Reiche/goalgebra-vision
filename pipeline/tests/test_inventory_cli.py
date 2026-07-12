"""Netzfreie CLI-Tests: Fehlerpfad unbekannte Quelle, leerer Report."""

from squadvector_pipeline.cli import main


def test_unknown_source_exits_nonzero_with_source_list(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    rc = main(["inventory", "--source", "gibtsnicht"])
    captured = capsys.readouterr()
    assert rc != 0
    assert "Unbekannte Quelle" in captured.err
    assert "clubelo" in captured.err
    assert "espn" in captured.err
    assert "Traceback" not in captured.err


def test_inventory_without_source_lists_registry(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    rc = main(["inventory"])
    captured = capsys.readouterr()
    assert rc != 0
    assert "Registrierte Quellen" in captured.err


def test_league_not_covered_by_source(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    rc = main(["inventory", "--source", "understat", "--league", "GER-2. Bundesliga"])
    captured = capsys.readouterr()
    assert rc != 0
    assert "deckt Liga" in captured.err


def test_empty_report_shows_hint(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    rc = main(["inventory-report"])
    captured = capsys.readouterr()
    assert rc == 0
    assert "Noch kein Coverage-Report vorhanden" in captured.out


def test_probe_and_source_are_mutually_exclusive(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    rc = main(["inventory", "--source", "clubelo", "--probe", "heatmap"])
    captured = capsys.readouterr()
    assert rc != 0
    assert "nicht beides" in captured.err


def test_probe_rejects_league_and_season_filters(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    rc = main(["inventory", "--probe", "heatmap", "--league", "GER-Bundesliga"])
    captured = capsys.readouterr()
    assert rc == 2
    assert "ohne --league/--season" in captured.err


def test_failing_source_exits_one_without_traceback(tmp_path, monkeypatch, capsys):
    # statsbomb ohne lokalen Spiegel: Fehler-Eintrag statt Traceback, Exit 1
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    rc = main(["inventory", "--source", "statsbomb"])
    captured = capsys.readouterr()
    assert rc == 1
    assert "Status fehler" in captured.out
    assert "Traceback" not in captured.out
    assert "Traceback" not in captured.err


def test_empty_source_segment_exits_two(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    rc = main(["inventory", "--source", "clubelo,,espn"])
    captured = capsys.readouterr()
    assert rc == 2
    assert "Leere Quellen-Namen" in captured.err
    assert "clubelo" in captured.err  # Quellen-Liste in der Meldung


def test_duplicate_sources_run_once(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    rc = main(["inventory", "--source", "statsbomb,statsbomb"])
    captured = capsys.readouterr()
    assert rc == 1  # statsbomb-Spiegel fehlt -> fehler
    assert captured.out.count("Quelle statsbomb:") == 1  # dedupliziert


def test_implausible_season_exits_two(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    rc = main(["inventory", "--source", "clubelo", "--season", "1889"])
    captured = capsys.readouterr()
    assert rc == 2
    assert "1990-2026" in captured.err


def test_blank_league_exits_two(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    rc = main(["inventory", "--source", "clubelo", "--league", "   "])
    captured = capsys.readouterr()
    assert rc == 2
    assert "Liga-Filter ist leer" in captured.err
