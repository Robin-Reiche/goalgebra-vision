"""Deterministische Spieler-ID-Bruecke (Story 10.2): die fuenf Wege-Faelle."""

from squadvector_pipeline.snapshot.spieler_bruecke import (
    GRUND_DOPPELNUMMER,
    GRUND_WIDERSPRUCH,
    WEG_BEIDE,
    WEG_NUMMER,
    WEG_REEP,
    Kandidat,
    bruecke_aufstellung,
)


def _bruecke(kandidaten, reep_map=None, nummer_map=None, tm_doppelt=None):
    return bruecke_aufstellung(
        kandidaten,
        reep_map=reep_map or {},
        nummer_map=nummer_map or {},
        tm_doppelnummern=tm_doppelt or set(),
    )


def test_beide_wege_einig_ist_auto_mit_weg_vermerk():
    bilanz = _bruecke(
        [Kandidat("s1", True, 10)],
        reep_map={"s1": 42},
        nummer_map={(True, 10): 42},
    )
    assert bilanz.treffer["s1"].canonical_id == 42
    assert bilanz.treffer["s1"].weg == WEG_BEIDE
    assert not bilanz.queue and not bilanz.verworfen


def test_nur_reep_weg_trifft():
    bilanz = _bruecke([Kandidat("s1", True, 10)], reep_map={"s1": 42})
    assert list(bilanz.treffer) == ["s1"]  # genau ein Treffer, kein anderer
    assert not bilanz.queue and not bilanz.verworfen
    assert bilanz.treffer["s1"].canonical_id == 42
    assert bilanz.treffer["s1"].weg == WEG_REEP


def test_nur_nummer_weg_trifft():
    bilanz = _bruecke([Kandidat("s1", False, 7)], nummer_map={(False, 7): 99})
    assert bilanz.treffer["s1"].canonical_id == 99
    assert bilanz.treffer["s1"].weg == WEG_NUMMER


def test_wege_uneinig_geht_in_die_queue_und_bleibt_unmatched():
    bilanz = _bruecke(
        [Kandidat("s1", True, 10)],
        reep_map={"s1": 42},
        nummer_map={(True, 10): 7},  # Widerspruch: reep 42, Nummer 7
    )
    assert "s1" not in bilanz.treffer
    assert len(bilanz.queue) == 1
    fall = bilanz.queue[0]
    assert fall.grund == GRUND_WIDERSPRUCH
    assert fall.reep_kandidat == 42 and fall.nummer_kandidat == 7


def test_doppelnummer_in_der_aufstellung_beide_unmatched():
    bilanz = _bruecke(
        [Kandidat("s1", True, 10), Kandidat("s2", True, 10)],
        nummer_map={(True, 10): 5},
    )
    assert not bilanz.treffer
    assert len(bilanz.queue) == 2
    assert {f.grund for f in bilanz.queue} == {GRUND_DOPPELNUMMER}


def test_doppelnummer_aus_dem_tm_lineup():
    bilanz = _bruecke(
        [Kandidat("s1", True, 10)],
        tm_doppelt={(True, 10)},
    )
    assert not bilanz.treffer
    assert bilanz.queue[0].grund == GRUND_DOPPELNUMMER


def test_kein_schluessel_verwirft_die_zeile():
    bilanz = _bruecke([Kandidat("s1", None, None)])
    assert not bilanz.treffer and not bilanz.queue
    assert bilanz.verworfen == ["s1"]


def test_zaehlung_summiert_die_wege():
    bilanz = _bruecke(
        [
            Kandidat("s1", True, 10),  # beide
            Kandidat("s2", True, 11),  # reep
            Kandidat("s3", False, 7),  # nummer
            Kandidat("s4", None, None),  # verworfen
        ],
        reep_map={"s1": 1, "s2": 2},
        nummer_map={(True, 10): 1, (False, 7): 3},
    )
    zaehlung = bilanz.zaehlung()
    assert zaehlung["gemappt"] == 3
    assert zaehlung["verworfen"] == 1
    assert zaehlung[f"weg_{WEG_BEIDE}"] == 1
    assert zaehlung[f"weg_{WEG_REEP}"] == 1
    assert zaehlung[f"weg_{WEG_NUMMER}"] == 1
