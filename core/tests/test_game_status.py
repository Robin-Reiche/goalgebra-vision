"""Status-Enum und Minuten-Tupel (AR-8): I/O-Matrix-Faelle aus Story 2.1."""

import pytest

from squadvector_core.game_status import (
    GAME_STATUSES,
    STATUS_ANSTEHEND,
    STATUS_BEENDET,
    STATUS_LIVE,
    derive_game_status,
    is_espn_end_status,
    is_espn_special_status,
    parse_display_clock,
)


def test_enum_has_exactly_three_statuses():
    assert GAME_STATUSES == ("anstehend", "live", "beendet")


# --- Ableitung (Endstand?, In-Spiel-Daten?, Sonderstatus?) ------------------


def test_endstand_means_beendet():
    assert (
        derive_game_status(endstand=True, in_spiel_daten=False, sonderstatus=False)
        == STATUS_BEENDET
    )


def test_kickoff_before_cutoff_without_data_stays_anstehend():
    # I/O-Matrix: TM-Spiel ohne Endstand, Anpfiff vor dem Stichtag —
    # nie faelschlich live, die Ableitung kennt keine Uhr.
    assert (
        derive_game_status(endstand=False, in_spiel_daten=False, sonderstatus=False)
        == STATUS_ANSTEHEND
    )


def test_in_spiel_daten_without_endstand_is_live():
    assert (
        derive_game_status(endstand=False, in_spiel_daten=True, sonderstatus=False)
        == STATUS_LIVE
    )


def test_sonderstatus_is_never_live():
    # Abbruch mitten im Spiel: In-Spiel-Signal liegt vor, Sonderstatus gewinnt.
    assert (
        derive_game_status(endstand=False, in_spiel_daten=True, sonderstatus=True)
        == STATUS_ANSTEHEND
    )


def test_endstand_wins_over_sonderstatus():
    # Gewertetes Spiel mit vorliegendem Endstand bleibt beendet.
    assert (
        derive_game_status(endstand=True, in_spiel_daten=False, sonderstatus=True)
        == STATUS_BEENDET
    )


# --- ESPN-Quell-Status-Mapping ----------------------------------------------


@pytest.mark.parametrize(
    "name",
    ["STATUS_FULL_TIME", "STATUS_FINAL", "STATUS_FINAL_AET", "STATUS_FINAL_PEN"],
)
def test_end_statuses_include_aet_and_pens(name):
    assert is_espn_end_status(name, completed=True)
    assert not is_espn_special_status(name)


@pytest.mark.parametrize(
    "name",
    [
        "STATUS_POSTPONED",
        "STATUS_CANCELED",
        "STATUS_ABANDONED",
        "STATUS_SUSPENDED",
        "STATUS_FORFEIT",
    ],
)
def test_special_statuses_are_never_end_statuses(name):
    assert is_espn_special_status(name)
    # Auch mit completed-Flag der Quelle: Sonderausgang bleibt Sonderausgang.
    assert not is_espn_end_status(name, completed=True)


def test_unknown_completed_status_counts_as_end():
    # completed-Fallback: unbekannte End-Varianten der Quelle fallen nicht
    # still auf anstehend, solange die Quelle sie als beendet markiert.
    assert is_espn_end_status("STATUS_SOMETHING_NEW", completed=True)
    assert not is_espn_end_status("STATUS_SCHEDULED", completed=False)


def test_status_name_none_is_neither_end_nor_special():
    assert not is_espn_special_status(None)
    assert not is_espn_end_status(None, completed=None)


# --- displayClock-Parsing -----------------------------------------------------


def test_parse_display_clock_with_added_time():
    assert parse_display_clock("90'+14'") == (90, 14)
    assert parse_display_clock("45'+2'") == (45, 2)


def test_parse_display_clock_without_added_time():
    assert parse_display_clock("72'") == (72, None)


@pytest.mark.parametrize("text", [None, "", "HT", "45:00", "kaputt"])
def test_parse_display_clock_unknown_is_null_never_zero(text):
    assert parse_display_clock(text) == (None, None)
