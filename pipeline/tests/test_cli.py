import pytest

from squadvector_pipeline.cli import main


def test_cli_help_exits_zero():
    with pytest.raises(SystemExit) as excinfo:
        main(["--help"])
    assert excinfo.value.code == 0


def test_cli_without_args_returns_zero():
    assert main([]) == 0
