"""Nachtraining und sein Gate (Story 8.8).

Konstruierte Eingaben, kein Modell und kein Video. Die Erkennungsguete misst
allein der echte Gate-Lauf gegen echtes Panorama-Material, dieselbe Trennung
wie in ``test_vision_auswahl_gate.py``.

Eine Ausnahme mit Absicht: der Ueberschneidungs-Guard wird ueber den echten
Einstieg ``run_nachtraining_gate`` geprueft, weil die AC den Abbruch DES
GATE-LAUFS verlangt und nicht nur das Urteil der reinen Funktion. Der Test
zieht damit torch in die Suite und setzt prozessweit
``torch.use_deterministic_algorithms(True)``; er bricht vor jeder Rechnung
ab, GPU braucht er nicht.

Die Grenzen kommen aus der Config, nicht als Literal aus dem Test: sonst
prueft der Test seine eigene Kopie der Schwellen statt der Schwellen, gegen
die der Lauf entscheidet (AR-13).
"""

import json

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")

from squadvector_core.vision import PITCH_BREITE_M, PITCH_LAENGE_M  # noqa: E402
from squadvector_pipeline.vision import nachtraining, tracking  # noqa: E402

from test_vision_preflight import vision_config  # noqa: E402

BREITE, HOEHE = 400, 300
RASEN = (60, 130, 60)  # BGR, liegt im HSV-Gruenbereich von preflight.rasen_maske

CONFIG = vision_config()
NACH = CONFIG.nachtraining


def _kalibrierung(sx: float = PITCH_LAENGE_M / BREITE, sy: float = PITCH_BREITE_M / HOEHE):
    """Konstruierte Homographie: Pixel mal Skala ergibt Meter.

    Mit den Vorgabewerten bildet das ganze Bild in das Feldrechteck ab, mit
    groesseren Skalen faellt der Fusspunkt heraus. Kein Video noetig.
    """
    matrix = [[sx, 0.0, 0.0], [0.0, sy, 0.0], [0.0, 0.0, 1.0]]
    return {
        "segmente": [
            {
                "x_von": 0.0,
                "x_bis": 1e6,
                "matrix": matrix,
                "korrespondenzen": 8,
                "quelle": "global",
            }
        ],
        "ueberlappung_px": 0.0,
        "global": matrix,
    }


def _maske(rechtecke) -> np.ndarray:
    """Rasenmaske (255 = Rasen) mit den angegebenen Nicht-Rasen-Rechtecken."""
    maske = np.full((HOEHE, BREITE), 255, dtype=np.uint8)
    for x, y, breite, hoehe in rechtecke:
        maske[y : y + hoehe, x : x + breite] = 0
    return maske


def _blob_zaehler(rechtecke, *, kandidaten=(), kalibrierung=None) -> dict:
    behalten, zaehler = nachtraining.blob_kandidaten(
        _maske(rechtecke),
        list(kandidaten),
        kalibrierung or _kalibrierung(),
        CONFIG,
        cv2,
        np,
    )
    zaehler["_behalten"] = behalten
    return zaehler


# --- Blob-Suche -------------------------------------------------------------


def test_plausibler_blob_wird_uebernommen():
    """Ein Blob innerhalb aller Grenzen, mit Fusspunkt auf Rasen und im Feld."""
    zaehler = _blob_zaehler([(100, 100, 20, 30)])
    assert zaehler["blob"] == 1
    assert zaehler["_behalten"] == [(100.0, 100.0, 120.0, 130.0)]


@pytest.mark.parametrize(
    "rechteck,erwartet",
    [
        # Unter der Mindestflaeche (150 px² gegen blob_min_flaeche_px).
        ((100, 100, 10, 15), "blob_verworfen_flaeche"),
        # Ueber der Hoechstflaeche (20.000 px² gegen blob_max_flaeche_px).
        ((100, 100, 200, 100), "blob_verworfen_flaeche"),
        # Seitenverhaeltnis 0,5: breiter als hoch, also keine stehende Person.
        ((100, 100, 40, 20), "blob_verworfen_form"),
        # Seitenverhaeltnis 5,0: schlanker als jede Person, eher ein Mast.
        ((100, 100, 10, 50), "blob_verworfen_form"),
    ],
)
def test_blob_faellt_durch_flaeche_und_form(rechteck, erwartet):
    zaehler = _blob_zaehler([rechteck])
    assert zaehler[erwartet] == 1
    assert zaehler["blob"] == 0


def test_blob_ueber_einer_detektion_faellt_als_dublette():
    """IoU 0,4 gegen einen Detektions-Kandidaten ist eine Dublette."""
    box = (100, 100, 20, 30)
    # Deckungsgleich verschoben: IoU deutlich ueber blob_max_iou_mit_detektion.
    kandidat = (105.0, 105.0, 125.0, 135.0)
    zaehler = _blob_zaehler([box], kandidaten=[kandidat])
    assert zaehler["blob_dublette"] == 1
    assert zaehler["blob"] == 0


def test_blob_mit_fusspunkt_ausserhalb_der_rasenmaske_faellt():
    """Der Fusspunkt am unteren Bildrand liegt in einer Nicht-Rasen-Umgebung."""
    zaehler = _blob_zaehler([(100, HOEHE - 30, 20, 30)])
    assert zaehler["blob_verworfen_rasen"] == 1
    assert zaehler["blob"] == 0


def test_blob_ausserhalb_des_feldrechtecks_faellt():
    """Dieselbe Geometrie, aber die Projektion liegt weit hinter der Torlinie."""
    zaehler = _blob_zaehler([(100, 100, 20, 30)], kalibrierung=_kalibrierung(1.0, 1.0))
    assert zaehler["blob_verworfen_feld"] == 1
    assert zaehler["blob"] == 0


# --- Konfidenz-Filter und der Weg durch einen ganzen Frame ------------------


class _FesterDetektor:
    """Liefert feste Boxen je Frame; das echte Modell hat hier nichts zu suchen."""

    def __init__(self, boxen):
        self._boxen = boxen

    def detektiere(self, frames):
        return [list(self._boxen) for _ in frames]


def _frame(rechtecke=()):
    """Rasen-Frame, optional mit dunklen (Nicht-Rasen-)Rechtecken."""
    bild = np.full((HOEHE, BREITE, 3), RASEN, dtype=np.uint8)
    for x, y, breite, hoehe in rechtecke:
        bild[y : y + hoehe, x : x + breite] = (20, 20, 20)
    return bild


def _labele(frame, boxen, kalibrierung=None):
    return nachtraining._labele_frame(
        frame,
        _FesterDetektor(boxen),
        kalibrierung or _kalibrierung(),
        CONFIG,
        cv2,
        np,
    )


def test_konfidenz_knapp_darueber_bleibt_und_knapp_darunter_faellt():
    schwelle = NACH.label_min_konfidenz
    box = (100.0, 100.0, 120.0, 130.0)
    _, ueber, _ = _labele(_frame(), [(*box, schwelle + 0.01, tracking.KLASSE_SPIELER)])
    _, unter, _ = _labele(_frame(), [(*box, schwelle - 0.01, tracking.KLASSE_SPIELER)])
    assert (ueber["detektor"], ueber["verworfen_konfidenz"]) == (1, 0)
    assert (unter["detektor"], unter["verworfen_konfidenz"]) == (0, 1)


def test_ball_detektion_wird_nie_gelabelt():
    box = (100.0, 100.0, 116.0, 116.0)
    _, zaehler, _ = _labele(_frame(), [(*box, 0.99, tracking.KLASSE_BALL)])
    assert (zaehler["verworfen_ball"], zaehler["detektor"]) == (1, 0)


def test_von_der_konfidenz_verworfene_detektion_blockt_den_blob():
    """Die IoU-Pruefung sieht ALLE Kandidaten, nicht nur die behaltenen.

    Sonst kaeme eine von ``label_min_konfidenz`` verworfene Box ueber den
    Blob-Zweig wieder herein und die Konfidenz-Schwelle waere ausgehebelt.
    """
    rechteck = (100, 100, 20, 30)
    schwach = (100.0, 100.0, 120.0, 130.0, NACH.label_min_konfidenz - 0.01,
               tracking.KLASSE_SPIELER)
    _, zaehler, _ = _labele(_frame([rechteck]), [schwach])
    assert zaehler["verworfen_konfidenz"] == 1
    assert zaehler["blob_dublette"] == 1
    assert zaehler["blob"] == 0


def test_kachel_ohne_label_wird_nicht_geschrieben():
    """Eine Kachel ohne ein einziges Label zaehlt als leer und faellt weg."""
    box = (100.0, 100.0, 120.0, 130.0)
    _, zaehler, kacheln = _labele(_frame(), [(*box, 0.99, tracking.KLASSE_SPIELER)])
    kachelung = CONFIG.tracking.kachelung
    gesamt = kachelung.spalten * kachelung.zeilen
    # Keine geschriebene Kachel ohne Label, und jede uebrige zaehlt als leer.
    # Dass die eine Box in mehreren Kacheln liegt, ist kein Fehler: die
    # Kacheln ueberlappen, im Inferenzpfad sieht sie der Detektor genauso oft.
    assert kacheln
    assert all(boxen for _, _, boxen in kacheln)
    assert len(kacheln) + zaehler["kacheln_leer"] == gesamt


# --- Feld-Filter ------------------------------------------------------------


def test_feld_filter_trennt_innen_und_aussen():
    """Gerechnet auf einer konstruierten Homographie, ohne Video."""
    kalibrierung = _kalibrierung(1.0, 1.0)
    # Knapp innerhalb: der Rand um das Feld gehoert dazu.
    assert nachtraining.im_feldrechteck(PITCH_LAENGE_M, PITCH_BREITE_M, kalibrierung, np)
    # Deutlich dahinter: Tribuene statt Feld.
    assert not nachtraining.im_feldrechteck(
        PITCH_LAENGE_M + 20.0, PITCH_BREITE_M, kalibrierung, np
    )
    assert not nachtraining.im_feldrechteck(
        PITCH_LAENGE_M, PITCH_BREITE_M + 20.0, kalibrierung, np
    )


# --- Augmentierung ----------------------------------------------------------


def _bild(breite=100, hoehe=100):
    bild = np.zeros((hoehe, breite, 3), dtype=np.uint8)
    bild[:, :, 0] = np.arange(breite, dtype=np.uint8)
    return bild


def test_zoom_ausschnitt_versetzt_die_boxen():
    """Ausschnitt (Fenster kleiner als die Kachel): Boxen wandern mit."""
    boxen = [{"box": [30.0, 40.0, 20.0, 20.0], "herkunft": "detektor"}]
    bild, neue = nachtraining.wende_zoom_an(_bild(), boxen, (20, 30, 50, 50), np)
    assert bild.shape[:2] == (50, 50)
    assert neue[0]["box"] == [10.0, 10.0, 20.0, 20.0]
    assert neue[0]["herkunft"] == "detektor"


def test_zoom_einbettung_versetzt_die_boxen():
    """Einbettung (Fenster groesser als die Kachel): der Rand bleibt leer."""
    boxen = [{"box": [30.0, 40.0, 20.0, 20.0], "herkunft": "blob"}]
    bild, neue = nachtraining.wende_zoom_an(_bild(), boxen, (-25, -25, 150, 150), np)
    assert bild.shape[:2] == (150, 150)
    assert neue[0]["box"] == [55.0, 65.0, 20.0, 20.0]
    assert int(bild[0, 0, 0]) == 0  # ausserhalb der Kachel bleibt leer


def test_box_mit_mitte_ausserhalb_des_ausschnitts_verschwindet_ganz():
    """Nicht geklemmt: eine Randbox lehrte den Detektor eine Person, die dort
    nicht steht."""
    boxen = [{"box": [0.0, 0.0, 20.0, 20.0], "herkunft": "detektor"}]
    _, neue = nachtraining.wende_zoom_an(_bild(), boxen, (15, 15, 50, 50), np)
    assert neue == []


def test_augmentierung_verwirft_den_zoom_statt_eine_leere_kachel_zu_liefern():
    """Schneidet das Fenster ALLE Box-Mitten weg, bleibt die Kachel ungezoomt.

    Sonst entstuende genau die Kachel ohne Label, die der Label-Pfad verwirft,
    und sie traegt dem Modell die Personen ab, die es ohnehin verpasst.
    """

    class _NurGrossterZoom:
        """Zieht immer den groessten Faktor und spiegelt nie."""

        def uniform(self, a, b):
            return b

        def randint(self, a, b):
            return b

        def random(self):
            return 1.0

    config = vision_config()
    boxen = [{"box": [0.0, 0.0, 4.0, 4.0], "herkunft": "detektor"}]
    bild, neue = nachtraining._augmentiere(_bild(), boxen, config, _NurGrossterZoom(), np)
    assert neue == boxen
    assert bild.shape[:2] == (100, 100)


def test_spiegelung_spiegelt_die_x_mitte_und_haelt_die_masse():
    boxen = [{"box": [10.0, 40.0, 20.0, 30.0], "herkunft": "detektor"}]
    bild, neue = nachtraining.spiegele(_bild(), boxen, np)
    assert bild.shape == (100, 100, 3)
    assert neue[0]["box"] == [70.0, 40.0, 20.0, 30.0]


# --- Zeitlicher Split -------------------------------------------------------


def test_zeitlicher_split_nimmt_den_letzten_teil_als_validierung():
    frames = list(range(10))
    training, validierung = nachtraining.zeitlicher_split(frames, 0.2)
    assert training == list(range(8))
    assert validierung == [8, 9]
    assert not set(training) & set(validierung)


def test_zeitlicher_split_laesst_die_validierung_nie_leer():
    """Drei gelabelte Frames bei 0,2: die Validierung bekommt trotzdem einen."""
    training, validierung = nachtraining.zeitlicher_split([4, 5, 6], 0.2)
    assert validierung == [6]
    assert training == [4, 5]
    # Ein einziger Frame heisst: keine Trainingsseite. Das ist kein
    # Trainingsmaterial und wird im Training mit Grund uebersprungen.
    training, validierung = nachtraining.zeitlicher_split([7], 0.2)
    assert (training, validierung) == ([], [7])


# --- Herkunftsvertrag -------------------------------------------------------


def _herkunft() -> dict:
    return {
        "basismodell": {
            "repo_id": "ustc-community/dfine-medium-coco",
            "version": None,
            "lizenz": "apache-2.0",
            "detector_klasse": "DFineForObjectDetection",
        },
        "trainingsmaterial": [
            {
                "datei": "117092_panorama_2nd_half-010.mp4",
                "sha256": "a" * 64,
                "aufloesung": [3840, 1906],
                "frame_bereich": [0, 2700],
                "lizenz": "CC-BY-4.0",
                "attribution": "SoccerTrack v2",
            }
        ],
        "label_verfahren": {
            "beschreibung": "Pseudo-Labels",
            "filterkriterien": {"label_min_konfidenz": NACH.label_min_konfidenz},
            "parameterstand": {},
            "labels_sha256": "b" * 64,
            "labels_zeilen": 12,
            "labels_detektor": 10,
            "labels_blob": 2,
        },
        "fremde_annotationen": "keine",
        "trainingsdaten": "Selbst etikettiert",
        "gewichte_sha256": "c" * 64,
        "lauf_utc": "2026-07-27T10:00:00Z",
    }


def test_vollstaendige_herkunft_besteht():
    tracking.pruefe_herkunft(_herkunft())


def test_benannter_fremder_datensatz_besteht():
    """``fremde_annotationen`` ist eine Angabe, nicht die Zusicherung "keine".

    Der Vorname des Feldes liess nur "ja, sauber" zu. Ein Gewicht auf fremdem
    annotiertem Material war damit nur wahrheitswidrig einzutragen (AR-15 in
    der Fassung vom 2026-07-27).
    """
    eintrag = _herkunft()
    eintrag["fremde_annotationen"] = (
        "SoccerNet-Tracking 2023, NDA, nur Lehre und PoC, kommerziell zu lizenzieren"
    )
    tracking.pruefe_herkunft(eintrag)


@pytest.mark.parametrize("feld", tracking.HERKUNFT_PFLICHTFELDER)
@pytest.mark.parametrize("wie", ["fehlt", "leer"])
def test_unvollstaendige_herkunft_faellt_durch(feld, wie):
    """Jedes der vier Pflichtfelder einzeln, fehlend und leer (AR-15)."""
    eintrag = _herkunft()
    if wie == "fehlt":
        eintrag.pop(feld)
    else:
        eintrag[feld] = [] if isinstance(eintrag[feld], list) else type(eintrag[feld])()
    with pytest.raises(tracking.HerkunftUnvollstaendig, match=feld):
        tracking.pruefe_herkunft(eintrag)


@pytest.mark.parametrize(
    ("feld", "wert"),
    [
        ("basismodell", "ustc-community/dfine-medium-coco"),
        ("trainingsmaterial", {"datei": "a.mp4"}),
        ("label_verfahren", "Pseudo-Labels"),
    ],
)
def test_herkunft_in_falscher_form_faellt_durch(feld, wert):
    """Truthy, aber falsch geformt: die Datei ist fremde Eingabe.

    Ohne diese Pruefung passiert der Eintrag die Pflichtfeld-Schleife und
    bricht erst beim Leser mit TypeError statt mit deutschem Grund.
    """
    eintrag = _herkunft()
    eintrag[feld] = wert
    with pytest.raises(tracking.HerkunftUnvollstaendig, match=feld):
        tracking.pruefe_herkunft(eintrag)


@pytest.mark.parametrize("unterfeld", ["repo_id", "detector_klasse"])
def test_herkunft_ohne_basismodell_unterfeld_faellt_durch(unterfeld):
    """Ohne beide laesst sich das Gewicht weder zuordnen noch laden."""
    eintrag = _herkunft()
    eintrag["basismodell"].pop(unterfeld)
    with pytest.raises(tracking.HerkunftUnvollstaendig, match=unterfeld):
        tracking.pruefe_herkunft(eintrag)


def test_berichtsfelder_fallen_auf_ersatz_statt_auf_keyerror():
    """Der Bericht liest ein Dutzend Felder, die AR-15 nicht zur Pflicht macht.

    Eine fremde herkunft.json mit nur den vier Pflichtfeldern passiert
    ``pruefe_herkunft`` und braeche im Markdown sonst mit KeyError, und zwar
    erst nach der vollen Messstunde.
    """
    mager = {"trainingsmaterial": [{"sha256": "d" * 64}]}
    assert nachtraining._feld(mager, "gewichte_sha256") == "unbekannt"
    assert nachtraining._feld(mager["trainingsmaterial"][0], "lizenz") == "unbekannt"
    assert nachtraining._feld(mager["trainingsmaterial"][0], "sha256") == "d" * 64
    assert nachtraining._paar(mager["trainingsmaterial"][0], "aufloesung") == ("?", "?")
    assert nachtraining._paar({"aufloesung": [3840, 1906]}, "aufloesung") == (3840, 1906)


@pytest.mark.parametrize("material", ["117092_panorama_2nd_half-010.mp4", {"datei": "a.mp4"}])
def test_herkunft_mit_material_ohne_sha256_faellt_durch(material):
    """Der Ueberschneidungs-Guard liest je Eintrag den sha256.

    Eine Liste aus blossen Dateinamen passiert die Form-Pruefung der Liste
    und braeche dort mit AttributeError statt mit deutschem Grund.
    """
    eintrag = _herkunft()
    eintrag["trainingsmaterial"] = [material]
    with pytest.raises(tracking.HerkunftUnvollstaendig, match="sha256"):
        tracking.pruefe_herkunft(eintrag)


def test_ueberschneidungs_guard_bricht_den_gate_lauf_ab(tmp_path, capsys):
    """Steht der sha256 des Gate-Videos in der Herkunft, gibt es keine Zahl."""
    from squadvector_core.vision import HERKUNFT_FILENAME, modell_pfad

    data_dir = tmp_path / "data"
    video = tmp_path / "gate.mp4"
    video.write_bytes(b"kein echtes video, nur ein Hash-Traeger")
    gsr = tmp_path / "gate_gsr.json"
    gsr.write_text("{}", encoding="utf-8")
    pfad = modell_pfad(data_dir, "goalgebra/dfine-medium-nachtrainiert")
    pfad.mkdir(parents=True, exist_ok=True)
    (pfad / "config.json").write_text("{}", encoding="utf-8")
    (pfad / "preprocessor_config.json").write_text("{}", encoding="utf-8")
    (pfad / "README.md").write_text(
        "---\nlicense: apache-2.0\n---\n", encoding="utf-8"
    )
    herkunft = _herkunft()
    herkunft["trainingsmaterial"][0]["sha256"] = tracking._sha256(video)
    (pfad / HERKUNFT_FILENAME).write_text(
        json.dumps(herkunft, ensure_ascii=False), encoding="utf-8"
    )

    code = nachtraining.run_nachtraining_gate(
        data_dir,
        CONFIG,
        video=video,
        gsr=gsr,
        minuten=10.0,
        gewichte="goalgebra/dfine-medium-nachtrainiert",
        ausgabe=tmp_path / "gate",
    )
    assert code == 2
    assert "steht mit demselben sha256" in capsys.readouterr().err
    assert not (tmp_path / "gate.json").exists()


# --- Gate-Entscheid ---------------------------------------------------------


@pytest.mark.parametrize(
    "precision,recall,urteil",
    [
        (0.86, 0.81, "bestanden"),
        (0.86, 0.79, "nicht bestanden"),
        (0.84, 0.81, "nicht bestanden"),
        # Nicht bestimmt besteht nicht: sonst waere "nichts gemessen"
        # dasselbe wie "gut gemessen".
        (None, 0.81, "nicht bestanden"),
        (0.86, None, "nicht bestanden"),
    ],
)
def test_gate_entscheid_haelt_beide_boeden(precision, recall, urteil):
    block = nachtraining.gate_block(precision, recall, CONFIG)
    assert block["urteil"] == urteil
    # Der Vertrag mit Story 8.9: genau diese fuenf Schluessel, sonst liefert
    # ein geratener Pfad dort einen KeyError oder still ein None.
    assert set(block) == {"precision", "recall", "precision_min", "recall_min", "urteil"}
    assert block["urteil"] in ("bestanden", "nicht bestanden")
    assert block["precision_min"] == NACH.gate_precision_min
    assert block["recall_min"] == NACH.gate_recall_min


# --- Kachel-Geometrie -------------------------------------------------------


def test_kachel_grenzen_ohne_ueberlappung():
    """Von Hand gerechnet; ein Vergleich gegen _schneiden waere tautologisch."""
    from types import SimpleNamespace

    kachelung = SimpleNamespace(spalten=2, zeilen=1, ueberlappung_px=0)
    assert tracking.kachel_grenzen(200, 100, kachelung) == [
        (0, 0, 100, 100),
        (100, 0, 200, 100),
    ]


def test_kachel_grenzen_mit_ueberlappung():
    from types import SimpleNamespace

    kachelung = SimpleNamespace(spalten=2, zeilen=1, ueberlappung_px=20)
    assert tracking.kachel_grenzen(200, 100, kachelung) == [
        (0, 0, 120, 100),
        (80, 0, 200, 100),
    ]


def test_kachel_grenzen_decken_den_frame_lueckenlos_ab():
    from types import SimpleNamespace

    kachelung = SimpleNamespace(spalten=4, zeilen=2, ueberlappung_px=128)
    abgedeckt = np.zeros((1906, 3840), dtype=bool)
    for x1, y1, x2, y2 in tracking.kachel_grenzen(3840, 1906, kachelung):
        abgedeckt[y1:y2, x1:x2] = True
    assert abgedeckt.all()


# --- Determinismus der Label-Datei ------------------------------------------


def _zeilen() -> list[dict]:
    return [
        {
            "video_sha256": "b" * 64,
            "frame": 50,
            "kachel": 1,
            "datei": "kacheln/bbbbbbbbbbbb/0000050_1.jpg",
            "breite": 1088,
            "hoehe": 1081,
            "boxen": [{"box": [10.0, 20.0, 30.0, 40.0], "herkunft": "blob"}],
        },
        {
            "video_sha256": "a" * 64,
            "frame": 25,
            "kachel": 0,
            "datei": "kacheln/aaaaaaaaaaaa/0000025_0.jpg",
            "breite": 1088,
            "hoehe": 1081,
            "boxen": [{"box": [1.5, 2.5, 3.5, 4.5], "herkunft": "detektor"}],
        },
    ]


def test_labels_jsonl_ist_ueber_arbeitsverzeichnisse_hinweg_identisch(tmp_path):
    """Zwei Arbeitsverzeichnisse, ein Hash: der Pfad in der Zeile ist relativ.

    Faengt genau den Fehler, der den teuren Verifikations-Lauf sonst aus dem
    falschen Grund rot macht (NFR-4).
    """
    eins = tmp_path / "probe"
    zwei = tmp_path / "probe2"
    hash_eins, zeilen_eins = nachtraining.schreibe_labels(_zeilen(), eins)
    hash_zwei, zeilen_zwei = nachtraining.schreibe_labels(list(reversed(_zeilen())), zwei)
    assert hash_eins == hash_zwei
    assert zeilen_eins == zeilen_zwei == 2
    text_eins = (eins / nachtraining.LABELS_FILENAME).read_text(encoding="utf-8")
    assert text_eins == (zwei / nachtraining.LABELS_FILENAME).read_text(encoding="utf-8")
    # Feste Ordnung: Video-sha256, dann Frame, dann Kachel-Index.
    assert [json.loads(z)["frame"] for z in text_eins.splitlines()] == [25, 50]
    assert str(tmp_path) not in text_eins
