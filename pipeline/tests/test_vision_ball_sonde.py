"""Ball-Sonde (Story 8.10): die reinen Auswertungen auf konstruierten Eingaben.

Kein Video, kein Modell, keine echte GSR-Datei: gemessen werden die
Funktionen, die aus einer bekannten Vordergrund-Maske Kandidaten machen, aus
bekannten Kandidaten und bekannter Ground-Truth eine Guete und aus einem
bekannten Bericht die Markdown-Datei, die ein Mensch liest. Der Video-Pfad
laeuft ueber die CLI ``cv-ball-sonde`` und ist keine Test-Fixture (das
Referenzsegment ist 2,9 GB gross).

Kein Test auf die Kachel-Geometrie selbst: ``kachel_grenzen`` ist die eine
Quelle, die auch der Detektionspfad ruft. Ein Vergleich der Grenzen gegen die
Kachelung des Detektors hielte sie gegen sich selbst und koennte per
Konstruktion nicht mehr fallen. Die von Hand gerechneten Grenzen prueft Story
8.8, den Pfad end to end pruefen die zwei Bestandstests in
``test_vision_tracking.py``, und AC-1 dieser Story belegen die Greps auf
``ball_sonde.py`` plus der Artefakt-Block ``kacheln``.
"""

import cv2
import numpy as np
import pytest

from squadvector_core.vision import KachelungConfig

from squadvector_pipeline.vision import auswahl_gate as ag
from squadvector_pipeline.vision import ball_sonde as bs
from squadvector_pipeline.vision.tracking import KLASSE_BALL, KLASSE_SPIELER, kachel_grenzen

# Die Schwellen der Tests sind bewusst eigene Werte und keine Config-Kopie:
# geprueft wird das Verhalten der Funktion an ihren Grenzen, nicht der
# Parameterstand. Den pinnt core/tests/test_vision.py gegen die Repo-Config.
GRENZEN = {"min_flaeche_px": 4, "max_flaeche_px": 300, "max_seitenverhaeltnis": 4.0}


def _maske(hoehe: int = 200, breite: int = 200):
    return np.zeros((hoehe, breite), dtype=np.uint8)


# --- Kandidaten aus der Maske ------------------------------------------------


def test_kandidaten_aus_maske_findet_den_kleinen_runden_blob():
    """Ein grosser Spieler-Blob und ein kleines Ball-Quadrat: genau einer bleibt."""
    maske = _maske()
    maske[10:80, 10:50] = 255      # Spieler: 40x70 px, 2800 px²
    maske[120:128, 140:148] = 255  # Ball: 8x8 px, 64 px²
    kandidaten, verworfen, grosse = bs.kandidaten_aus_maske(maske, cv2, **GRENZEN)
    assert len(kandidaten) == 1
    x1, y1, x2, y2, flaeche, klasse = kandidaten[0]
    assert (x1, y1, x2, y2) == (140, 120, 148, 128)
    assert flaeche == 64.0
    assert klasse == KLASSE_BALL
    assert verworfen["zu_gross"] == 1
    assert len(grosse) == 1


def test_kandidaten_aus_maske_verwirft_zu_klein_zu_gross_und_zu_laenglich():
    """Drei negative Faelle, jeder in seinem eigenen Zaehler.

    ``zu_gross == 1`` und nicht 2 ist der Beleg, dass Label 0 als Hintergrund
    uebersprungen wird: seine Box ist die ganze Kachel und laege sonst als
    Phantom-Treffer in genau diesem Zaehler.
    """
    maske = _maske()
    maske[5:6, 5:6] = 255        # 1x1 px, Flaeche 1
    maske[20:105, 20:60] = 255   # 40x85 px, 3400 px²
    maske[150:190, 150:154] = 255  # 4x40 px, 160 px², Verhaeltnis 10
    kandidaten, verworfen, grosse = bs.kandidaten_aus_maske(maske, cv2, **GRENZEN)
    assert kandidaten == []
    assert verworfen == {"zu_klein": 1, "zu_gross": 1, "zu_laenglich": 1}
    assert len(grosse) == verworfen["zu_gross"]


def test_kandidaten_aus_maske_versetzt_in_frame_koordinaten():
    """Mit Versatz liegt die Box um genau diesen Versatz verschoben."""
    maske = _maske()
    maske[120:128, 140:148] = 255
    ohne, _, _ = bs.kandidaten_aus_maske(maske, cv2, **GRENZEN)
    mit, _, _ = bs.kandidaten_aus_maske(maske, cv2, versatz=(832, 825), **GRENZEN)
    assert mit[0][:4] == (
        ohne[0][0] + 832,
        ohne[0][1] + 825,
        ohne[0][2] + 832,
        ohne[0][3] + 825,
    )


def test_ein_ball_in_zwei_ueberlappenden_kacheln_bleibt_ein_kandidat():
    """Derselbe Blob in der Ueberlappung kommt genau einmal zurueck."""
    breite, hoehe = 400, 200
    kachelung = KachelungConfig(spalten=2, zeilen=1, ueberlappung_px=40)
    grenzen = kachel_grenzen(breite, hoehe, kachelung)
    frame = _maske(hoehe, breite)
    # x 195 bis 203 liegt in beiden Kacheln (Ueberlappung 160 bis 240).
    frame[100:108, 195:203] = 255
    masken = [
        np.ascontiguousarray(frame[y1:y2, x1:x2]) for x1, y1, x2, y2 in grenzen
    ]
    kandidaten, verworfen, _ = bs.kandidaten_im_frame(masken, grenzen, cv2, **GRENZEN)
    assert len(kandidaten) == 1
    assert kandidaten[0][:4] == (195, 100, 203, 108)
    assert verworfen["entdoppelt"] == 1


# --- Guete -------------------------------------------------------------------


def _kandidaten_frames(boxen_je_frame: dict) -> dict:
    return {
        frame: [{"klasse": KLASSE_BALL, "box": box} for box in boxen]
        for frame, boxen in boxen_je_frame.items()
    }


def test_bewerte_kandidaten_ohne_ball_ground_truth_ist_ungemessen_und_nie_null_prozent():
    """Kein Ball in der Ground-Truth: null, nie 0,0.

    ``auswahl_gate.bewerte_detektion`` liefert bei leerer Ground-Truth per
    Konstruktion ``precision: 0.0``. Genau diese Scheinpraezision darf im
    Sonden-Artefakt nicht landen.
    """
    gt = {0: [{"klasse": KLASSE_SPIELER, "box": (0.0, 0.0, 40.0, 80.0)}]}
    guete = bs.bewerte_kandidaten(
        _kandidaten_frames({0: [(100.0, 100.0, 110.0, 110.0)]}), gt, radius=24.0
    )
    assert guete["status"] == "ungemessen"
    assert guete["praezision"] is None
    assert guete["praezision"] != 0.0
    assert guete["recall"] is None
    assert guete["stichprobe"] == 0
    assert guete["treffer"] is None and guete["falsch_positiv"] is None
    assert "Ball-Rolle" in guete["grund"] and "ungemessen" in guete["grund"]


def test_bewerte_kandidaten_mit_ball_ground_truth_misst_praezision_recall_und_stichprobe():
    """Zwei Ball-Frames der Ground-Truth gegen drei Kandidaten."""
    gt = {
        0: [{"klasse": KLASSE_BALL, "box": (100.0, 100.0, 110.0, 110.0)}],
        1: [{"klasse": KLASSE_BALL, "box": (200.0, 200.0, 210.0, 210.0)}],
    }
    kandidaten = _kandidaten_frames(
        {
            0: [(100.0, 100.0, 110.0, 110.0)],
            1: [(200.0, 200.0, 210.0, 210.0), (500.0, 500.0, 510.0, 510.0)],
        }
    )
    guete = bs.bewerte_kandidaten(kandidaten, gt, radius=24.0)
    assert guete["status"] == "gemessen"
    assert guete["treffer"] == 2
    assert guete["falsch_positiv"] == 1
    assert guete["verpasst"] == 0
    assert guete["praezision"] == pytest.approx(2 / 3)
    assert guete["recall"] == 1.0
    assert guete["stichprobe"] == 2
    assert guete["grund"] is None


def test_guete_misst_nur_die_abgetasteten_frames_und_deckelt_den_recall_nicht():
    """Ohne die Einschraenkung waere der Recall per Konstruktion 1/schritt.

    Der Ball steht in jedem Frame, Kandidaten entstehen nur auf jedem fuenften.
    Gegen die volle Ground-Truth gehalten laege der Recall bei 0,2 und die
    Stichprobe bei 10 statt bei 2, also eine Zahl ueber die Abtastung statt
    ueber die Erkennung. Auf dem heutigen Material ohne Ball-Annotation faellt
    das nicht auf, es faellt erst mit der handannotierten Ground-Truth auf.
    """
    box = (100.0, 100.0, 110.0, 110.0)
    gt_alle = {n: [{"klasse": KLASSE_BALL, "box": box}] for n in range(10)}
    kandidaten = _kandidaten_frames({0: [box], 5: [box]})

    gedeckelt = bs.bewerte_kandidaten(kandidaten, gt_alle, radius=24.0)
    assert gedeckelt["recall"] == pytest.approx(0.2)
    assert gedeckelt["stichprobe"] == 10

    abgetastet = bs.bewerte_kandidaten(
        kandidaten, bs.abgetastete_ground_truth(gt_alle, 5), radius=24.0
    )
    assert abgetastet["recall"] == 1.0
    assert abgetastet["stichprobe"] == 2
    assert abgetastet["verpasst"] == 0


def test_abgetastete_ground_truth_endet_beim_letzten_ausgewerteten_frame():
    """Ein Dekodier-Abbruch darf den Recall nicht druecken.

    Bricht ``capture.grab()`` mitten im Segment ab, sind die Frames dahinter
    nie angesehen worden. Zaehlten ihre Baelle trotzdem als verpasst, waere der
    Recall eine Zahl ueber den Abbruch und nicht ueber die Erkennung: derselbe
    Fehler wie ohne die Abtast-Grenze, nur eine Ebene tiefer.
    """
    box = (100.0, 100.0, 110.0, 110.0)
    gt_alle = {n: [{"klasse": KLASSE_BALL, "box": box}] for n in range(20)}
    kandidaten = _kandidaten_frames({0: [box], 5: [box]})

    # Der Lauf endete nach Frame 5, gemessen werden nur die Frames 0 und 5.
    bis_abbruch = bs.abgetastete_ground_truth(gt_alle, 5, letzter=5)
    assert sorted(bis_abbruch) == [0, 5]
    guete = bs.bewerte_kandidaten(kandidaten, bis_abbruch, radius=24.0)
    assert guete["recall"] == 1.0
    assert guete["stichprobe"] == 2
    assert guete["verpasst"] == 0

    # Ohne die Grenze zaehlten die Frames 10 und 15 als verpasst.
    ohne_grenze = bs.bewerte_kandidaten(
        kandidaten, bs.abgetastete_ground_truth(gt_alle, 5), radius=24.0
    )
    assert ohne_grenze["recall"] == pytest.approx(0.5)
    assert ohne_grenze["verpasst"] == 2


def test_bewerte_kandidaten_liefert_in_beiden_zweigen_dieselben_schluessel():
    """Ein Feldname je Groesse, egal welches Material vorliegt."""
    ohne = bs.bewerte_kandidaten({}, {}, radius=24.0)
    mit = bs.bewerte_kandidaten(
        _kandidaten_frames({0: [(100.0, 100.0, 110.0, 110.0)]}),
        {0: [{"klasse": KLASSE_BALL, "box": (100.0, 100.0, 110.0, 110.0)}]},
        radius=24.0,
    )
    assert set(ohne) == set(mit)
    assert "praezision" in set(ohne)
    assert "precision" not in set(ohne)


# --- Bericht -----------------------------------------------------------------


def _bericht(guete: dict) -> dict:
    """Minimaler, vollstaendiger Bericht fuer die Markdown-Ausgabe."""
    spanne = {"median": 1.0, "p90": 2.0, "max": 3.0, "anzahl": 4}
    return {
        "lauf_utc": "2026-07-28T00:00:00Z",
        "fertig_utc": "2026-07-28T00:05:00Z",
        "laufzeit_s": 300.0,
        "segment": {
            "video": "v.mp4",
            "gsr": "g.json",
            "minuten": 10.0,
            "frames": 15000,
            "fps": 25.0,
            "dauer_s": 600.0,
            "video_aufloesung": "3840x1906",
            "gsr_aufloesung": "3840x1906",
            "angleichung": "identisch",
        },
        "hardware": {"cpu": "test", "kerne": 1, "gpu": None, "geraet": "cpu"},
        "parameter": {},
        "kacheln": {
            "spalten": 4,
            "zeilen": 2,
            "ueberlappung_px": 128,
            "grenzen": [[0, 0, 1, 1]] * 8,
            "flaeche_px_je_frame": 9962496,
            "anteil_frame_flaeche": 1.3611,
            "nms_iou_max": 0.6,
        },
        "abtastung": {
            "video_fps": 25.0,
            "abtast_fps": 5.0,
            "frame_schritt": 5,
            "dekodierte_frames": 15000,
            "ausgewertete_frames": 3000,
            "hinweis": "Jeder 5. Frame wurde ausgewertet.",
        },
        "kandidaten": {
            "gesamt": 12,
            "je_frame": spanne,
            "entdoppelt": 2,
            "verworfen": {"zu_klein": 5, "zu_gross": 6, "zu_laenglich": 7},
        },
        "lage": {
            "status": "gemessen",
            "grund": None,
            "im_feld": {"anzahl": 8, "anteil": 0.66},
            "ausserhalb_feld": {"anzahl": 4, "anteil": 0.33},
            "in_grosser_komponente": {"anzahl": 1, "anteil": 0.08},
        },
        "ortsfestigkeit": {
            "zellkante_px": 24,
            "zellen_belegt": 3,
            "belegung_je_zelle": spanne,
            "top_zelle": {
                "zelle_x": 1,
                "zelle_y": 2,
                "kandidaten": 5,
                "kandidaten_je_ausgewertetem_frame": 0.0016,
            },
        },
        "guete": guete,
        "herkunft": bs._herkunft(bs.Path("v.mp4"), bs.Path("g.json")),
    }


def test_markdown_nennt_den_grund_der_ungemessenen_guete():
    """Der Grund gehoert dorthin, wo ein Mensch liest, nicht nur ins JSON."""
    guete = bs.bewerte_kandidaten({}, {}, radius=24.0)
    text = bs._markdown(_bericht(guete))
    assert guete["grund"] in text


def test_markdown_nennt_bei_ungemessener_guete_nie_ein_bestanden():
    """Ungemessen wird nie als bestandenes Ergebnis berichtet (AC-2)."""
    text = bs._markdown(_bericht(bs.bewerte_kandidaten({}, {}, radius=24.0)))
    assert "bestand" not in text.lower()
    assert "ungemessen" in text.lower()
    assert "ungemessen ist kein Nachweis und kein Erfolg" in text


def test_markdown_nennt_einen_vorzeitig_beendeten_lauf(tmp_path):
    """Der Abbruch-Hinweis gehoert dorthin, wo ein Mensch liest.

    ``abtastung.hinweis`` traegt im Abbruch-Fall den Satz, dass der Lauf
    vorzeitig endete und die Guete nur bis zum letzten gemessenen Frame
    reicht. Stand er nur im JSON, las sich ein abgebrochener Lauf in der
    Markdown-Datei wie ein voller: dort stehen dann 7500 dekodierte neben 15000
    Segment-Frames, ohne dass eine Zeile die Differenz benennt.
    """
    bericht = _bericht(bs.bewerte_kandidaten({}, {}, radius=24.0))
    bericht["abtastung"]["dekodierte_frames"] = 7500
    bericht["abtastung"]["hinweis"] = (
        "Jeder 5. Frame wurde ausgewertet. Der Lauf endete VORZEITIG: das "
        "Segment umfasst 15000 Frames, dekodiert wurden 7500."
    )
    text = bs._markdown(bericht)
    assert "VORZEITIG" in text
    assert bericht["abtastung"]["hinweis"] in text


def test_markdown_stellt_angeforderte_und_gemessene_segmentdauer_nebeneinander():
    """``minuten`` ist das Argument, ``frames`` wird gekuerzt.

    Ohne die gemessene Dauer daneben widerspraeche der Kopf sich bei jedem
    Segment, das kuerzer ist als angefordert: "10.0 min" neben 7500 Frames bei
    25 fps sind fuenf Minuten.
    """
    bericht = _bericht(bs.bewerte_kandidaten({}, {}, radius=24.0))
    bericht["segment"]["frames"] = 7500
    bericht["segment"]["dauer_s"] = 300.0
    text = bs._markdown(bericht)
    assert "10.0 min angefordert" in text
    assert "7500 Frames bei 25.0 fps (300.0 s)" in text


def test_schreibe_haengt_die_endung_an_statt_sie_zu_ersetzen(tmp_path):
    """Ein Punkt im Ausgabe-Stamm darf die Endung nicht verschlucken.

    ``Path.with_suffix`` ersetzte alles hinter dem letzten Punkt: aus
    ``ball-sonde_10.0min`` wuerde ``ball-sonde_10.md``. Zwischen Stamm und
    Endung steht kein Infix, anders als bei ``messbasis._schreibe``: dort
    liegen drei Befunde nebeneinander, hier ist es einer.
    """
    stamm = tmp_path / "ball-sonde_10.0min"
    md_pfad, json_pfad = bs._schreibe(stamm, {"guete": {}}, "# Ball-Sonde\n")
    assert md_pfad.name == "ball-sonde_10.0min.md"
    assert json_pfad.name == "ball-sonde_10.0min.json"
    assert md_pfad.read_text(encoding="utf-8") == "# Ball-Sonde\n"


def test_schreibe_verweigert_ein_nan_statt_unparsbares_json_zu_schreiben(tmp_path):
    """``allow_nan=False`` ist die Zusage der letzten AC, nicht eine Vorliebe.

    Der Default schriebe ``NaN`` als Literal, und das liest kein strikter
    Parser mehr. Ohne diesen Test bliebe die Suite auch dann gruen, wenn das
    Argument wieder verschwaende, und das Artefakt waere erst beim Lesen kaputt.
    """
    with pytest.raises(ValueError):
        bs._schreibe(tmp_path / "ball-sonde", {"laufzeit_s": float("nan")}, "# x\n")


# --- Abtastung und Ortsfestigkeit -------------------------------------------


def test_abtastschritt_folgt_der_konfigurierten_bildrate():
    """Ueber der Bildrate bleibt der Schritt 1: ``round(0.5)`` ist in Python 0."""
    assert bs.abtast_schritt(25.0, 5.0) == 5
    assert bs.abtast_schritt(25.0, 50.0) == 1


@pytest.mark.parametrize(
    ("video_fps", "abtast_fps"),
    [
        (float("nan"), 5.0),
        (float("inf"), 5.0),
        (25.0, float("nan")),
        (25.0, float("inf")),
        (0.0, 5.0),
        (25.0, 0.0),
    ],
)
def test_abtastschritt_weist_eine_nicht_endliche_bildrate_ab(video_fps, abtast_fps):
    """``nan`` passiert jeden Groessenvergleich, ``round(nan)`` wirft danach.

    Ohne ``isfinite`` im Guard endete ein Container mit ``nan`` als Bildrate
    oder eine Config mit ``.inf`` als Abtastrate in einem ValueError statt in
    der deutschen Klartext-Meldung, auf die die Exit-2-Zusage steht.
    """
    with pytest.raises(bs.BallSondeFehler):
        bs.abtast_schritt(video_fps, abtast_fps)


def test_abtastschritt_weist_einen_ueberlaufenden_quotienten_ab():
    """Beide Seiten endlich, der Quotient trotzdem nicht.

    ``5e-324`` ist die kleinste denormale Zahl, sie ist groesser 0 und endlich
    und passiert damit den Guard oben. ``25.0 / 5e-324`` laeuft auf ``inf``
    ueber, und ``round(inf)`` wirft einen OverflowError, den keine
    except-Klausel des Laufs faengt.
    """
    with pytest.raises(bs.BallSondeFehler):
        bs.abtast_schritt(25.0, 5e-324)


# --- Video-Masse -------------------------------------------------------------


def test_masszahl_macht_aus_nan_und_inf_eine_null():
    """``CAP_PROP_*`` liefert Gleitkomma, ``int(nan)`` wirft.

    Ohne diesen Umweg endete ein Container, der ``nan`` als Breite meldet, im
    ValueError statt in der deutschen Exit-2-Meldung.
    """
    assert bs._masszahl(3840.0) == 3840
    assert bs._masszahl(float("nan")) == 0
    assert bs._masszahl(float("inf")) == 0
    assert bs._masszahl(None) == 0


def test_pruefe_frame_masse_weist_ein_bild_neben_der_gemeldeten_aufloesung_ab():
    """Der schwerste Ausgang des Moduls, und er hinterliesse keine Meldung.

    Die Kachelgrenzen stehen auf den gemeldeten Massen. Liegt eine Kachel ganz
    ausserhalb des dekodierten Bildes, ist ihr Ausschnitt leer, ``MOG2.apply``
    liefert darauf ``None`` ohne Ausnahme und
    ``connectedComponentsWithStats(None, ...)`` reisst den Prozess mit SIGSEGV
    ab: kein Traceback, keine Meldung, kein Bericht.
    """
    frame = np.zeros((1906, 3840, 3), dtype=np.uint8)
    bs.pruefe_frame_masse(frame, 3840, 1906)
    with pytest.raises(bs.BallSondeFehler) as fehler:
        bs.pruefe_frame_masse(np.zeros((800, 3840, 3), dtype=np.uint8), 3840, 1906)
    assert "3840x800" in str(fehler.value)


def test_ortsfestigkeit_ohne_kandidaten_liefert_null_statt_einer_null_kennzahl():
    """Gezaehlte Nullen bleiben Nullen, abgeleitete Kennzahlen werden null."""
    ort = bs.ortsfestigkeit([], 24, 3000)
    assert ort["zellen_belegt"] == 0
    assert ort["top_zelle"] is None
    belegung = ort["belegung_je_zelle"]
    assert belegung["median"] is None
    assert belegung["p90"] is None
    assert belegung["max"] is None
    # anzahl ist wie zellen_belegt eine gezaehlte 0, keine Kennzahl.
    assert belegung["anzahl"] == 0


def test_ortsfestigkeit_zaehlt_kandidaten_am_selben_ort_in_dieselbe_zelle():
    """Zwei Punkte innerhalb einer Rasterkante sind derselbe Ort."""
    ort = bs.ortsfestigkeit([(10.0, 10.0), (20.0, 20.0), (400.0, 400.0)], 24, 100)
    assert ort["zellen_belegt"] == 2
    assert ort["top_zelle"]["kandidaten"] == 2
    assert ort["top_zelle"]["kandidaten_je_ausgewertetem_frame"] == pytest.approx(0.02)


# --- Herkunft ----------------------------------------------------------------


def test_herkunft_nennt_eine_fehlende_lizenz_datei_statt_sie_zu_behaupten(tmp_path):
    """AC-3 wird geprueft, nicht per Stringkonkatenation behauptet.

    Ohne den ``is_file``-Test truege das Artefakt einen Lizenz-Pfad und den
    Satz, Lizenz und Namensnennung staenden neben dem Material, auch wenn dort
    nichts liegt. Ein Pfad, den niemand angesehen hat, ist keine Belegstelle.
    """
    gsr = tmp_path / "gsr.json"
    video = tmp_path / "video.mp4"
    fehlend = bs._herkunft(video, gsr)["auswertungsmaterial"]
    assert fehlend["lizenz_datei"].startswith("fehlt neben dem Material")
    assert fehlend["attribution_datei"].startswith("fehlt neben dem Material")
    assert "NICHT neben dem Material" in fehlend["hinweis"]

    (tmp_path / "LICENSE-DATA").write_text("CC-BY-4.0", encoding="utf-8")
    (tmp_path / "ATTRIBUTION.md").write_text("SoccerTrack", encoding="utf-8")
    vorhanden = bs._herkunft(video, gsr)["auswertungsmaterial"]
    assert vorhanden["lizenz_datei"] == str(tmp_path / "LICENSE-DATA")
    assert vorhanden["attribution_datei"] == str(tmp_path / "ATTRIBUTION.md")
    assert "stehen unveraendert" in vorhanden["hinweis"]


# --- Hardware ----------------------------------------------------------------


def test_hardware_ohne_torch_meldet_cpu_und_keine_gpu():
    """Der neue Zweig liegt in geteiltem Code, den die Nachbarstories nur lesen.

    Ohne diesen Einzeiler bliebe die Suite auch dann gruen, wenn ``_hardware``
    ``cuda`` meldete oder mit ``AttributeError`` braeche — und das Artefakt
    truege ein Geraet, an dem die Sonde nie gerechnet hat.
    """
    hardware = ag._hardware(None)
    assert hardware["geraet"] == "cpu"
    assert hardware["gpu"] is None
    assert set(hardware) == {"cpu", "kerne", "gpu", "geraet"}
