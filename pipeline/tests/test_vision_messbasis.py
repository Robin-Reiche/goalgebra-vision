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


def test_laeufe_brechen_an_einer_luecke_in_der_frame_nummer():
    """Fehlt die GT-Instanz in einem Frame GANZ, steht dafuer kein None da.

    Das Pitch-Polygon verwirft Instanzen ausserhalb des Feldes, und die
    landen nicht als ``None`` in der Folge, sondern gar nicht. Ohne den
    Bruch an der Frame-Luecke ueberbrueckte der Lauf das Loch still, und
    ``frames`` passte nicht mehr zur Frame-Spanne.
    """
    gefunden = mb.laeufe(_folge([(0, 7), (1, 7), (300, 7), (301, 7)]))
    assert [(lauf["frame_von"], lauf["frame_bis"], lauf["frames"]) for lauf in gefunden] == [
        (0, 1, 2),
        (300, 301, 2),
    ]
    for lauf in gefunden:
        assert lauf["frames"] == lauf["frame_bis"] - lauf["frame_von"] + 1


def test_fragment_strecke_ueberbrueckt_keine_frame_luecke():
    """Die Luftlinie ueber ein Loch ist keine gelaufene Strecke (Story 8.6).

    Genau diesen Fehler entfernt dieselbe Story aus ``track_kennzahlen``.
    Ein Mess-Werkzeug darf ihn nicht in der eigenen Zahl tragen.
    """
    # 0,4 m je Frame bei 25 fps sind 10 m/s und damit plausibel. Die
    # Luftlinie ueber die Luecke waeren 29,6 m.
    punkte = {
        (5, 0): (0.0, 0.0),
        (5, 1): (0.4, 0.0),
        (5, 40): (30.0, 0.0),
        (5, 41): (30.4, 0.0),
    }
    strecke, verworfen = mb._fragment_strecke(
        punkte, 5, 0, 41, fps=25.0, max_tempo_m_s=12.0
    )
    assert strecke == pytest.approx(0.8)
    assert verworfen == 0


def test_fragment_strecke_verwirft_den_unplausiblen_schritt():
    """Ein Sprung innerhalb des Fragments ist ein Tracker-Sprung, keine Strecke."""
    punkte = {
        (5, 0): (0.0, 0.0),
        (5, 1): (0.4, 0.0),
        (5, 2): (20.0, 0.0),  # 19,6 m in 1/25 s sind 490 m/s
        (5, 3): (20.4, 0.0),
    }
    strecke, verworfen = mb._fragment_strecke(
        punkte, 5, 0, 3, fps=25.0, max_tempo_m_s=12.0
    )
    assert strecke == pytest.approx(0.8)
    assert verworfen == 1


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


def test_team_trefferquote_mit_nur_einem_gsr_team_ist_ungemessen():
    """Ohne zweites GSR-Team gibt es keine Permutation und keine Aussage.

    Vorher lief dieser Fall auf ``status: gemessen`` mit Trefferquote 0.0
    hinaus, weil die leere Permutations-Liste auf ein leeres Mapping
    zurueckfiel und damit nie traf. 0 hiesse gemessen und immer falsch.
    """
    ergebnis = mb.team_trefferquote([_instanz("left", "a"), _instanz("left", "b")])
    assert ergebnis["status"] == "ungemessen"
    assert ergebnis["trefferquote"] is None
    assert "weniger als zwei" in ergebnis["grund"]
    assert ergebnis["instanzen_mit_gsr_team"] == 2


def test_team_trefferquote_mit_je_einem_team_je_seite_ist_ungemessen_statt_perfekt():
    """Ein GSR-Team gegen ein eigenes Label traefe immer, ohne etwas zu trennen.

    Der Guard verglich vorher nur die Anzahl beider Seiten. Bei 1 zu 1 lief
    er durch, die einzige Permutation traf jede Instanz, und 1.0 stand als
    ``gemessen`` da, obwohl kein einziges Team unterschieden wurde.
    """
    ergebnis = mb.team_trefferquote([_instanz("left", "a"), _instanz("left", "a")])
    assert ergebnis["status"] == "ungemessen"
    assert ergebnis["trefferquote"] is None


def test_team_trefferquote_ohne_zuordnung_nennt_die_detektion_als_grund():
    """Leere Zuordnung ist ein Detektions-Ausfall, kein Mangel des GSR-Materials."""
    ergebnis = mb.team_trefferquote([])
    assert ergebnis["status"] == "ungemessen"
    assert "Detektion" in ergebnis["grund"]
    assert "kein Team-Attribut" not in ergebnis["grund"]


def test_team_trefferquote_ohne_eigene_labels_ist_ungemessen():
    """Traegt keine Instanz unser Team, gibt es nichts zu vergleichen."""
    ergebnis = mb.team_trefferquote([_instanz("left", None), _instanz("right", None)])
    assert ergebnis["status"] == "ungemessen"
    assert ergebnis["trefferquote"] is None
    assert "eigenes Team-Label" in ergebnis["grund"]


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


# --- Ground-Truth-Loader ------------------------------------------------------


def _akteure(tmp_path, **overrides):
    """``_gsr_akteure`` auf der Mini-GSR-Fixture des Auswahl-Gates."""
    from squadvector_pipeline.vision import auswahl_gate as gate

    from test_vision_auswahl_gate import _schreibe_gsr

    pfad = tmp_path / "gsr.json"
    _schreibe_gsr(pfad, **overrides)
    id_zu_frame, _, _ = gate._gsr_bilder(pfad, 3)
    return mb._gsr_akteure(pfad, id_zu_frame, (1.0, 1.0))


def test_gsr_akteure_tragen_keine_personen_id(tmp_path):
    """AR-5, AD-3: der eigene Loader darf player_id und Trikotnummer nicht durchlassen.

    Spiegel zu ``test_gsr_annotationen_tragen_keine_personen_id``. Befund 3
    braucht Rolle und Team zusaetzlich, und genau deshalb nagelt dieser Test
    den Feldsatz des ZWEITEN Loaders eigenstaendig fest: die Fixture traegt
    ``player_id`` und ``jersey``, und keines von beiden darf erscheinen.
    """
    frames = _akteure(tmp_path)
    felder = {
        schluessel for eintraege in frames.values() for e in eintraege for schluessel in e
    }
    assert felder == {"track_id", "klasse", "rolle", "team", "box"}


def _eine_annotation(tmp_path, attribute):
    """GSR mit genau einer Spieler-Annotation und den gegebenen ``attributes``."""
    import json

    from squadvector_pipeline.vision import auswahl_gate as gate

    pfad = tmp_path / "gsr.json"
    eintrag = {"image_id": "f0", "track_id": 3, "bbox_image": [1, 2, 3, 4]}
    if attribute is not None:
        eintrag["attributes"] = attribute
    pfad.write_text(
        json.dumps(
            {
                "images": [{"image_id": "f0", "width": 100, "height": 100}],
                "annotations": [eintrag],
            }
        )
    )
    id_zu_frame, _, _ = gate._gsr_bilder(pfad, 1)
    return mb._gsr_akteure(pfad, id_zu_frame, (1.0, 1.0))[0][0]


def test_gsr_akteure_ohne_rolle_heissen_unbekannt(tmp_path):
    """Eine fehlende Rolle wird "unbekannt", nie None.

    Sonst taucht sie in der Rollen-Aufschluesselung von Befund 3 als
    Schluessel "None" auf und liest sich wie eine echte GSR-Rolle.
    """
    assert _eine_annotation(tmp_path, None)["rolle"] == "unbekannt"
    assert _eine_annotation(tmp_path, {"team": "left"})["rolle"] == "unbekannt"


def test_gsr_akteure_lesen_auch_ein_nicht_string_team(tmp_path):
    """Ein Export mit team 0/1 statt "left"/"right" darf Befund 3 nicht kippen."""
    eintrag = _eine_annotation(tmp_path, {"role": "player", "team": 0})
    assert eintrag["team"] == "0"


def test_gsr_akteure_ohne_team_bleiben_null(tmp_path):
    """Kein Team-Attribut heisst null, nicht der String "None"."""
    assert _eine_annotation(tmp_path, {"role": "player"})["team"] is None


def _bericht(reprojektion: dict) -> dict:
    """Minimaler Artefakt-Kopf plus Befund-2-Block fuer die Markdown-Ausgabe."""
    return {
        "lauf_utc": "2026-07-27T00:00:00Z",
        "fertig_utc": "2026-07-27T00:01:00Z",
        "laufzeit_s": 1.0,
        "segment": {
            "video": "v.mp4",
            "gsr": "g.json",
            "minuten": 10.0,
            "frames": 100,
            "fps": 25.0,
            "video_aufloesung": "1920x1080",
            "gsr_aufloesung": "1920x1080",
            "angleichung": "keine",
        },
        "hardware": {"cpu": "test", "kerne": 1, "gpu": None, "geraet": "cpu"},
        "parameter": {},
        "reprojektion": {
            "korrespondenzen": 22,
            "min_korrespondenzen": 8,
            "min_korrespondenzen_je_segment": 6,
            "kamera_bildpunkt_px": [960.0, 1080.0],
            "fehler_mittel_m": 0.8,
            "fehler_median_m": 0.4,
            "klassen": [],
            **reprojektion,
        },
    }


def test_markdown_reprojektion_nennt_den_grund_wenn_der_bezugspunkt_fehlt():
    """Ohne Bezugspunkt bleibt die Tabelle leer, der Grund darf nicht im JSON bleiben.

    Der Leser sieht die Markdown-Datei. Stand dort nur "x = — m" und eine
    leere Tabelle, sah der Befund nach einem Fehlschlag aus, obwohl der
    Reprojektionsfehler selbst gemessen ist: er haengt gar nicht am
    Bezugspunkt.
    """
    grund = "Der untere Bildmittelpunkt projiziert nicht auf die Feldebene."
    ohne = mb._markdown_reprojektion(
        _bericht({"kamera_pitch_m": None, "bezugspunkt_grund": grund})
    )
    assert grund in ohne
    assert "0.800" in ohne and "0.400" in ohne
    mit = mb._markdown_reprojektion(
        _bericht({"kamera_pitch_m": [5.0, 2.0], "bezugspunkt_grund": None})
    )
    assert grund not in mit


def test_schreibe_haengt_die_endung_an_statt_sie_zu_ersetzen(tmp_path):
    """Ein Punkt im Ausgabe-Stamm darf nicht alle drei Befunde in eine Datei legen.

    ``Path.with_suffix`` ersetzte alles hinter dem letzten Punkt: aus
    ``messbasis_10.0min-fragmentlaengen`` wurde ``messbasis_10.md``, und die
    drei Befunde ueberschrieben sich still gegenseitig.
    """
    stamm = tmp_path / "messbasis_10.0min"
    pfade = [
        mb._schreibe(stamm, schluessel, {"befund": schluessel}, f"# {schluessel}\n")
        for schluessel in ("fragmentlaengen", "team-zuordnung")
    ]
    assert pfade[0][0].name == "messbasis_10.0min-fragmentlaengen.md"
    assert pfade[1][1].name == "messbasis_10.0min-team-zuordnung.json"
    assert len({p for paar in pfade for p in paar}) == 4
