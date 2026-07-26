"""Messbasis (Story 8.6): die reinen Auswertungen auf konstruierten Eingaben.

Kein Video, kein Modell, keine GSR-Datei: gemessen werden die Funktionen,
die aus einer bekannten ID-Folge Fragmente, aus bekannten Fehler-Paaren
Entfernungs-Klassen und aus bekannten Team-Zuordnungen eine Trefferquote
machen. Der Video-Pfad laeuft ueber die CLI ``cv-messbasis`` und ist keine
Test-Fixture (das Referenzsegment ist 2,9 GB gross).
"""

import pytest

from squadvector_pipeline.vision import messbasis as mb


# --- Befund 1: Fragmentlaengen ----------------------------------------------


def _folge(paare):
    return [(frame, kennung) for frame, kennung in paare]


def test_laeufe_trennen_bei_id_wechsel():
    gefunden = mb.laeufe(_folge([(0, 7), (1, 7), (2, 8), (3, 8), (4, 8)]))
    assert [(lauf["track_id"], lauf["frames"]) for lauf in gefunden] == [(7, 2), (8, 3)]
    assert gefunden[0]["frame_von"] == 0 and gefunden[0]["frame_bis"] == 1
    assert gefunden[1]["frame_von"] == 2 and gefunden[1]["frame_bis"] == 4


def test_laeufe_brechen_an_einer_luecke_und_zaehlen_die_rueckkehr_neu():
    """Ein Frame ohne Treffer bricht den Lauf, auch wenn danach dieselbe ID kommt.

    Zwischen den beiden Abschnitten ist unbekannt, was passiert ist. Das
    wird nicht ueberbrueckt, sonst waere die gemessene Fragmentlaenge zu gut.
    """
    gefunden = mb.laeufe(_folge([(0, 7), (1, 7), (2, None), (3, 7), (4, 7)]))
    assert [(lauf["track_id"], lauf["frames"]) for lauf in gefunden] == [(7, 2), (7, 2)]
    assert gefunden[1]["frame_von"] == 3


def test_laeufe_ohne_treffer_sind_leer():
    assert mb.laeufe(_folge([(0, None), (1, None)])) == []


def test_dauer_histogramm_faellt_in_die_erwarteten_klassen():
    klassen = mb.dauer_histogramm([0.2, 0.9, 1.5, 7.0, 120.0])
    getroffen = {(k["von_s"], k["bis_s"]): k["anzahl"] for k in klassen if k["anzahl"]}
    assert getroffen == {
        (0.0, 0.5): 1,
        (0.5, 1.0): 1,
        (1.0, 2.0): 1,
        (5.0, 10.0): 1,
        (30.0, None): 1,
    }


def test_spanne_ist_null_ohne_werte():
    """null heisst unbekannt, nie 0 (AR-11)."""
    leer = mb._spanne([])
    assert leer["median"] is None and leer["p90"] is None and leer["max"] is None
    assert leer["anzahl"] == 0


# --- Befund 2: Entfernungs-Klassen ------------------------------------------


def test_entfernungs_klassen_sind_dezile_mit_median_und_mittel():
    paare = [(float(i), float(i) / 10.0) for i in range(1, 21)]
    klassen = mb.entfernungs_klassen(paare)
    assert len(klassen) == 10
    assert [k["anzahl"] for k in klassen] == [2] * 10
    assert klassen[0]["entfernung_von_m"] == 1.0
    assert klassen[0]["entfernung_bis_m"] == 2.0
    assert klassen[0]["fehler_median_m"] == pytest.approx(0.15)
    assert klassen[-1]["fehler_mittel_m"] == pytest.approx(1.95)


def test_entfernungs_klassen_sortieren_nach_entfernung():
    """Die Klassen entstehen aus den Entfernungen, nicht aus der Eingabefolge."""
    klassen = mb.entfernungs_klassen([(9.0, 1.0), (1.0, 5.0), (5.0, 3.0)], klassen=3)
    assert [k["entfernung_von_m"] for k in klassen] == [1.0, 5.0, 9.0]
    assert [k["fehler_median_m"] for k in klassen] == [5.0, 3.0, 1.0]


def test_entfernungs_klassen_ohne_paare_sind_leer():
    assert mb.entfernungs_klassen([]) == []


# --- Befund 3: Team-Trefferquote --------------------------------------------


def _instanz(gsr_team, unser_team, rolle="player"):
    return {"gsr_team": gsr_team, "unser_team": unser_team, "rolle": rolle}


def test_team_trefferquote_waehlt_die_bessere_permutation():
    """Unsere Labels sind frei benannt: a auf right zu legen ist keine Annahme."""
    instanzen = [_instanz("right", "a") for _ in range(8)] + [
        _instanz("left", "b") for _ in range(2)
    ]
    ergebnis = mb.team_trefferquote(instanzen)
    assert ergebnis["status"] == "gemessen"
    assert ergebnis["zuordnung"] == {"a": "right", "b": "left"}
    assert ergebnis["trefferquote"] == pytest.approx(1.0)


def test_team_trefferquote_zaehlt_ohne_unser_team_nicht_als_fehler():
    instanzen = [
        _instanz("right", "a"),
        _instanz("right", "a"),
        _instanz("left", None),
        _instanz("left", "b"),
    ]
    ergebnis = mb.team_trefferquote(instanzen)
    assert ergebnis["instanzen_mit_gsr_team"] == 4
    assert ergebnis["instanzen_mit_beiden_teams"] == 3
    assert ergebnis["trefferquote"] == pytest.approx(1.0)
    assert ergebnis["ohne_unser_team_anteil"] == pytest.approx(0.25)


def test_team_trefferquote_weist_je_rolle_getrennt_aus():
    instanzen = [
        _instanz("right", "a"),
        _instanz("right", "a"),
        _instanz("left", "b"),
        _instanz("right", "b", rolle="goalkeeper"),
        _instanz("left", "a", rolle="referee"),
    ]
    ergebnis = mb.team_trefferquote(instanzen)
    assert ergebnis["zuordnung"] == {"a": "right", "b": "left"}
    assert ergebnis["je_rolle"]["player"]["trefferquote"] == pytest.approx(1.0)
    assert ergebnis["je_rolle"]["goalkeeper"]["trefferquote"] == pytest.approx(0.0)
    assert ergebnis["je_rolle"]["referee"]["trefferquote"] == pytest.approx(0.0)


def test_team_trefferquote_ohne_gsr_team_ist_ungemessen_und_nie_null_prozent():
    ergebnis = mb.team_trefferquote([_instanz(None, "a"), _instanz(None, "b")])
    assert ergebnis["status"] == "ungemessen"
    assert ergebnis["trefferquote"] is None
    assert "kein Team-Attribut" in ergebnis["grund"]


# --- Attribute-Parser --------------------------------------------------------


def test_attribute_liest_mapping_und_stringifiziertes_dict():
    """Der GSR-Export des Referenzmaterials speichert attributes als Repr-String."""
    assert mb._attribute({"role": "player"}) == {"role": "player"}
    assert mb._attribute("{'role': 'player', 'team': 'right'}") == {
        "role": "player",
        "team": "right",
    }
    assert mb._attribute("kein dict") == {}
    assert mb._attribute(None) == {}
