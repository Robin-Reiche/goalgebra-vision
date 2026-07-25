"""Auswahl-Gate der Modell-Wahl (Story 8.2, T-9.2).

Kein Modell, kein Referenzvideo: geprueft wird die Metrik-Rechnung selbst,
gegen eine synthetische Mini-GSR-Datei und synthetische Vorhersagen.

Der Kern des Tests ist die Lehre aus dem 8.1-Review: **ein Kriterium, das
per Konstruktion nie fehlschlagen kann, ist kein Kriterium.** Fuer jede der
vier Muss-Kennzahlen faehrt hier ein bewusst schlechter Kandidat mit, und
jeder macht genau seine Kennzahl rot. Der gute Kandidat besteht alle vier.
"""

import json
from types import SimpleNamespace

import pytest

from squadvector_core.vision import load_vision_config
from squadvector_pipeline.vision import auswahl_gate as gate

GATE = load_vision_config().auswahl_gate

# 10 Ground-Truth-Tracks ueber 250 Frames. dauer_s = 600 macht den Faktor
# der Kennzahl "je 10 Minuten" zu 1: die gezaehlten Wechsel je Spieler sind
# damit direkt die berichtete Zahl.
TRACKS = 10
FRAMES = 250
DAUER_S = 600.0


def _gt():
    """Je Frame TRACKS Spieler-Boxen plus eine Ball-Box."""
    nach_frame = {}
    for frame in range(FRAMES):
        eintraege = [
            {
                "track_id": f"gt{i}",
                "klasse": gate.KLASSE_SPIELER,
                "box": (100.0 * i, 200.0 + frame, 100.0 * i + 40.0, 300.0 + frame),
            }
            for i in range(TRACKS)
        ]
        eintraege.append(
            {"track_id": "gtball", "klasse": gate.KLASSE_BALL, "box": (500.0, 500.0, 516.0, 516.0)}
        )
        nach_frame[frame] = eintraege
    return nach_frame


def _pred_perfekt(gt):
    """Deckungsgleich mit der Ground-Truth, stabile Track-IDs."""
    return {
        frame: [
            {**e, "track_id": f"p_{e['track_id']}", "konfidenz": 0.9} for e in eintraege
        ]
        for frame, eintraege in gt.items()
    }


def _pred_viele_falsch_positive(gt):
    """Zusaetzliche Geister-Boxen: Precision faellt, Recall bleibt."""
    pred = _pred_perfekt(gt)
    for frame, eintraege in pred.items():
        for i in range(8):
            eintraege.append(
                {
                    "track_id": f"geist{i}",
                    "klasse": gate.KLASSE_SPIELER,
                    "box": (2000.0 + 60.0 * i, 100.0, 2040.0 + 60.0 * i, 200.0),
                    "konfidenz": 0.6,
                }
            )
    return pred


def _pred_verpasst(gt):
    """Fuenf der zehn Spieler werden nie erkannt: Recall 0,5, unter dem
    Worst-Case-Boden 0,55 (Correct-Course 2026-07-22)."""
    pred = _pred_perfekt(gt)
    stumm = {f"p_gt{i}" for i in range(5)}
    return {
        frame: [e for e in eintraege if e["track_id"] not in stumm]
        for frame, eintraege in pred.items()
    }


def _pred_flatternde_ids(gt):
    """Boxen stimmen, aber die Track-ID springt jeden Frame: Abdeckung faellt."""
    pred = _pred_perfekt(gt)
    for frame, eintraege in pred.items():
        for e in eintraege:
            e["track_id"] = f"{e['track_id']}_{frame % 3}"
    return pred


def _pred_wenige_id_wechsel(gt):
    """Nur zwei kurze Ausrutscher je Track: Abdeckung bleibt gruen, Wechsel nicht.

    Das ist der scharfe Fall: die Abdeckung liegt bei 0,992 und damit ueber
    ihrer Schwelle, die ID-Wechsel-Kennzahl reisst trotzdem. Ohne eine
    eigene Wechsel-Zaehlung wuerde dieser Kandidat unbemerkt durchgehen.
    """
    pred = _pred_perfekt(gt)
    for frame in (50, 150):
        for e in pred[frame]:
            if e["klasse"] == gate.KLASSE_SPIELER:
                e["track_id"] = f"{e['track_id']}_alt"
    return pred


def _kennzahlen(pred, gt, klasse=None):
    """Kombinierte Kennzahlen wie in run_auswahl_gate: Detektion + Tracks.

    In diesen Fixtures tragen alle Vorhersagen Track-IDs, deshalb dient
    dieselbe Struktur als det_frames UND track_frames.
    """
    klasse = klasse or gate.KLASSE_SPIELER
    radius = float(GATE.fusspunkt_radius_px)
    return {
        **gate.bewerte_detektion(gt, pred, klasse=klasse, radius=radius),
        **gate.bewerte_tracks(gt, pred, klasse=klasse, dauer_s=DAUER_S, radius=radius),
    }


def test_guter_kandidat_besteht_den_muss_boden():
    """Muss = Precision/Recall (Correct-Course 2026-07-22). Ein perfekter
    Kandidat besteht beide, und die berichteten Kennzahlen tragen ihre Werte."""
    gt = _gt()
    kennzahlen = _kennzahlen(_pred_perfekt(gt), gt)
    pruefung = gate.pruefe_schwellen(kennzahlen, GATE)
    assert set(pruefung) == {"detection_precision", "detection_recall"}
    assert all(p["bestanden"] for p in pruefung.values()), pruefung
    assert pruefung["detection_precision"]["wert"] == 1.0
    berichtet = gate.berichtete_werte(kennzahlen, GATE)
    assert berichtet["track_abdeckung"]["wert"] == 1.0
    assert berichtet["id_wechsel_pro_spieler_10min"]["wert"] == 0.0
    # Berichtete Kennzahlen tragen kein bestanden — sie blockieren nicht.
    assert "bestanden" not in berichtet["track_abdeckung"]


@pytest.mark.parametrize(
    ("bauer", "kennzahl"),
    [
        (_pred_viele_falsch_positive, "detection_precision"),
        (_pred_verpasst, "detection_recall"),
    ],
)
def test_jede_muss_kennzahl_wird_rot(bauer, kennzahl):
    """Keine der beiden Muss-Schwellen kann per Konstruktion nur bestehen."""
    gt = _gt()
    pruefung = gate.pruefe_schwellen(_kennzahlen(bauer(gt), gt), GATE)
    assert not pruefung[kennzahl]["bestanden"], pruefung[kennzahl]
    assert not all(p["bestanden"] for p in pruefung.values())


@pytest.mark.parametrize(
    ("bauer", "kennzahl"),
    [
        (_pred_flatternde_ids, "track_abdeckung"),
        (_pred_wenige_id_wechsel, "id_wechsel_pro_spieler_10min"),
    ],
)
def test_berichtete_kennzahl_blockiert_nicht(bauer, kennzahl):
    """Abdeckung und ID-Wechsel werden gemessen, blockieren aber den Muss-Boden
    nicht mehr: ein sonst guter Kandidat besteht trotz schlechter Werte."""
    gt = _gt()
    kennzahlen = _kennzahlen(bauer(gt), gt)
    pruefung = gate.pruefe_schwellen(kennzahlen, GATE)
    assert all(p["bestanden"] for p in pruefung.values()), pruefung
    # Der schlechte Wert steht im berichteten Block, nicht als Muss.
    assert kennzahl in gate.berichtete_werte(kennzahlen, GATE)


@pytest.mark.parametrize(
    ("bauer", "auf_allowlist", "erwartet"),
    [
        (_pred_perfekt, True, True),
        (_pred_perfekt, False, False),
        (_pred_verpasst, True, False),
        (_pred_verpasst, False, False),
    ],
)
def test_muss_boden_verlangt_kennzahlen_und_lizenz(bauer, auf_allowlist, erwartet):
    """Beide Muss-Bedingungen sind notwendig (Correct-Course 2026-07-22).

    Vor allem der zweite Fall: gute Detektion, aber Lizenz nicht auf der
    Allowlist, muss durchfallen. Sonst waere die harte Randbedingung
    "kein AGPL" allein von der Messung ueberstimmbar.
    """
    gt = _gt()
    pruefung = gate.pruefe_schwellen(_kennzahlen(bauer(gt), gt), GATE)
    assert gate.besteht_muss(pruefung, {"auf_allowlist": auf_allowlist}) is erwartet


def test_nicht_bestimmte_kennzahl_besteht_nicht():
    """null heisst unbekannt, nicht gut: ein leerer Lauf darf nie durchgehen."""
    pruefung = gate.pruefe_schwellen(_kennzahlen({}, {}), GATE)
    assert not any(p["bestanden"] for p in pruefung.values())
    assert all(p["wert"] is None for p in pruefung.values())


def test_ball_wird_gemessen_aber_nicht_gegen_eine_schwelle_geprueft():
    gt = _gt()
    ball = _kennzahlen(_pred_perfekt(gt), gt, klasse=gate.KLASSE_BALL)
    assert ball["precision"] == 1.0
    assert ball["gt_tracks"] == 1
    assert set(gate.pruefe_schwellen(_kennzahlen(_pred_perfekt(gt), gt), GATE)) == {
        "detection_precision",
        "detection_recall",
    }


# --- Auflösungs-Angleichung -------------------------------------------------


def test_gleiche_aufloesung_braucht_keine_angleichung():
    sx, sy, text = gate.angleichung(1920, 1080, 1920, 1080)
    assert (sx, sy) == (1.0, 1.0)
    assert "keine Angleichung" in text


def test_gleichmaessige_skalierung_wird_angewandt_und_benannt():
    sx, sy, text = gate.angleichung(1920, 1080, 3840, 2160)
    assert (sx, sy) == (2.0, 2.0)
    assert "3840x2160" in text and "2.0000" in text


def test_referenzvideo_mismatch_bricht_mit_deutscher_meldung_ab():
    """3840x1504 gegen 3840x1906 (Caveat 1): kein Faktor, also kein Rateversuch."""
    with pytest.raises(gate.AuswahlGateFehler) as fehler:
        gate.angleichung(3840, 1504, 3840, 1906)
    text = str(fehler.value)
    assert "3840x1504" in text and "3840x1906" in text
    assert "geraten" in text and "beschnitten" in text


# --- GSR-Streaming ----------------------------------------------------------


def _schreibe_gsr(pfad, *, breite=1920, hoehe=1080, id_schluessel="image_id"):
    """Mini-GSR im COCO-artigen Format des Referenz-Auszugs.

    ``images[]`` traegt den ID-Schluessel uneinheitlich (``image_id`` ODER
    ``id``); beide Formen kommen im Material vor.
    """
    bilder = [
        {id_schluessel: f"f{i}", "width": breite, "height": hoehe} for i in range(3)
    ]
    annotationen = [
        {
            "image_id": "f0",
            "track_id": 7,
            "bbox_image": {"x": 10, "y": 20, "w": 30, "h": 40},
            "attributes": {"role": "player", "jersey": "9"},
            "player_id": "geheim",
        },
        {
            "image_id": "f1",
            "track_id": 8,
            "bbox_image": [50, 60, 10, 10],
            "attributes": {"role": "ball"},
        },
        {"image_id": "f99", "track_id": 9, "bbox_image": [0, 0, 5, 5]},
    ]
    pfad.write_text(
        json.dumps({"info": {}, "images": bilder, "annotations": annotationen})
    )


@pytest.mark.parametrize("id_schluessel", ["image_id", "id"])
def test_gsr_bilder_liest_beide_id_schluessel(tmp_path, id_schluessel):
    pfad = tmp_path / "gsr.json"
    _schreibe_gsr(pfad, id_schluessel=id_schluessel)
    id_zu_frame, breite, hoehe = gate._gsr_bilder(pfad, 3)
    assert id_zu_frame == {"f0": 0, "f1": 1, "f2": 2}
    assert (breite, hoehe) == (1920, 1080)


def test_gsr_annotationen_werden_skaliert_und_klassifiziert(tmp_path):
    pfad = tmp_path / "gsr.json"
    _schreibe_gsr(pfad)
    id_zu_frame, _, _ = gate._gsr_bilder(pfad, 3)
    frames = gate._gsr_annotationen(pfad, id_zu_frame, (2.0, 2.0))
    assert frames[0] == [
        {"track_id": "7", "klasse": gate.KLASSE_SPIELER, "box": (20.0, 40.0, 80.0, 120.0)}
    ]
    assert frames[1][0]["klasse"] == gate.KLASSE_BALL
    # Frame ausserhalb des Segments faellt raus.
    assert set(frames) == {0, 1}


def test_gsr_annotationen_tragen_keine_personen_id(tmp_path):
    """player_id und Trikotnummer duerfen das Gate nicht verlassen (AR-5, AD-3)."""
    pfad = tmp_path / "gsr.json"
    _schreibe_gsr(pfad)
    id_zu_frame, _, _ = gate._gsr_bilder(pfad, 3)
    frames = gate._gsr_annotationen(pfad, id_zu_frame, (1.0, 1.0))
    felder = {schluessel for eintraege in frames.values() for e in eintraege for schluessel in e}
    assert felder == {"track_id", "klasse", "box"}


def _bericht():
    """Vollstaendiges Bericht-Dict, wie es ``run_auswahl_gate`` zusammensetzt."""
    gt = _gt()
    kandidat = {
        "name": "a",
        "detector": "PekingU/rtdetr_v2_r50vd",
        "detector_klasse": "RTDetrV2ForObjectDetection",
        "tracker": "bytetrack",
        "versionen": {"torch": "2.13.0", "transformers": "5.14.1"},
        "lizenzen": {
            "detector_code": "Apache-2.0",
            "detector_gewichte": "Apache-2.0",
            "tracker_code": "Apache-2.0",
            "tracker_gewichte": "keine (trainingsfrei)",
            "auf_allowlist": True,
        },
        "laufzeit_s": 42.5,
        "spieler": _kennzahlen(_pred_perfekt(gt), gt),
        "ball": _kennzahlen(_pred_perfekt(gt), gt, klasse=gate.KLASSE_BALL),
        "pruefung": gate.pruefe_schwellen(_kennzahlen(_pred_verpasst(gt), gt), GATE),
        "berichtet": gate.berichtete_werte(_kennzahlen(_pred_verpasst(gt), gt), GATE),
        "bestanden": False,
    }
    return {
        "lauf_utc": "2026-07-20T00:00:00Z",
        "segment": {
            "video": "v.mp4",
            "gsr": "g.json",
            "minuten": 10.0,
            "frames": FRAMES,
            "fps": 25.0,
            "angleichung": "GSR 1920x1080 auf Video 3840x2160 skaliert, Faktor 2.0000",
            "matching": "fusspunkt-distanz",
            "fusspunkt_radius_px": GATE.fusspunkt_radius_px,
            "feld_filter": {
                "art": "pitch-polygon aus GSR-Seitenlinien",
                "gt_roh": 2750,
                "gt_im_feld": 2750,
            },
            "kachelung": {"spalten": 3, "zeilen": 2, "ueberlappung_px": 128},
        },
        "hardware": {"cpu": "Testkern", "kerne": 8, "gpu": None, "geraet": "cpu"},
        "schwellen": {
            "detection_precision": GATE.detection_precision,
            "detection_recall": GATE.detection_recall,
        },
        "berichtete_kennzahlen": {
            "track_abdeckung": GATE.track_abdeckung,
            "id_wechsel_pro_spieler_10min": GATE.id_wechsel_pro_spieler_10min,
        },
        "gewaehlt": GATE.gewaehlt,
        "kandidaten": [kandidat],
        "entscheid": "Kein Kandidat besteht.",
    }


def test_bericht_nennt_je_kandidat_alles_geforderte():
    """Name, Versionen, Lizenzen getrennt, Hardware, Laufzeit, vier Kennzahlen."""
    bericht = _bericht()
    kandidat = bericht["kandidaten"][0]
    text = gate._markdown(bericht)
    assert "PekingU/rtdetr_v2_r50vd" in text and "bytetrack" in text
    assert "Detector-Gewichte" in text and "Tracker-Code" in text  # getrennt
    assert "Testkern" in text and "42.5 s" in text
    assert "Angleichung" in text and "Faktor 2.0000" in text
    for kennzahl in kandidat["pruefung"]:
        assert kennzahl in text
    assert "FEHLGESCHLAGEN" in text and "NICHT BESTANDEN" in text
    assert "ohne Muss-Schwelle" in text
    # Neuverankerung: berichtete Kennzahlen erscheinen getrennt vom Muss-Boden.
    assert "Berichtete Kennzahlen (nicht blockierend)" in text
    for kennzahl in kandidat["berichtet"]:
        assert kennzahl in text


def test_gsr_ohne_bildmasse_bricht_ab(tmp_path):
    pfad = tmp_path / "gsr.json"
    pfad.write_text(json.dumps({"images": [{"image_id": "f0"}], "annotations": []}))
    with pytest.raises(gate.AuswahlGateFehler, match="Bildmasse"):
        gate._gsr_bilder(pfad, 1)


@pytest.mark.parametrize("id_schluessel", ["image_id", "id"])
def test_numerische_bild_id_0_ist_vorhanden_nicht_fehlend(tmp_path, id_schluessel):
    """COCO erlaubt die numerische ID 0: ``or`` haette sie als fehlend verworfen."""
    pfad = tmp_path / "gsr.json"
    bilder = [{id_schluessel: i, "width": 1920, "height": 1080} for i in range(3)]
    pfad.write_text(json.dumps({"images": bilder, "annotations": []}))
    id_zu_frame, _, _ = gate._gsr_bilder(pfad, 3)
    assert id_zu_frame == {"0": 0, "1": 1, "2": 2}


# --- Lizenz-Allowlist ---------------------------------------------------------


def test_kaputte_allowlist_bricht_das_gate_ab(monkeypatch, tmp_path):
    """Ohne pruefbare Allowlist kein Lauf ohne Lizenzpruefung und kein Bericht.

    ``_lizenzen`` wirft VOR jeder Messung und jedem Schreiben; der bestehende
    Except in ``run_auswahl_gate`` macht daraus Exit 2.
    """
    def kaputt():
        raise gate.LizenzError("Abschnitt 'erlaubt' fehlt.")

    monkeypatch.setattr(gate, "load_lizenz_allowlist", kaputt)
    with pytest.raises(gate.AuswahlGateFehler) as fehler:
        gate._lizenzen(tmp_path, SimpleNamespace(detector="egal"))
    text = str(fehler.value)
    assert "modell-lizenzen.yaml" in text and "Lizenzpruefung" in text
    assert "Abschnitt 'erlaubt' fehlt." in text  # der Originalgrund bleibt lesbar
    assert list(tmp_path.iterdir()) == []  # kein Bericht, keine Rohzahlen


# --- Ausgabe-Pfade ------------------------------------------------------------


@pytest.mark.parametrize("name", ["entscheid.json", "entscheid.md", "entscheid"])
def test_ausgabe_pfade_werden_normalisiert(tmp_path, name):
    """--ausgabe mit .json, .md oder ohne Endung: .md und .json getrennt."""
    bericht_pfad, rohzahlen_pfad = gate._schreibe_ausgabe(tmp_path / name, _bericht())
    assert bericht_pfad == tmp_path / "entscheid.md"
    assert rohzahlen_pfad == tmp_path / "entscheid.json"
    assert bericht_pfad.read_text(encoding="utf-8").startswith("# Auswahl-Gate")
    rohzahlen = json.loads(rohzahlen_pfad.read_text(encoding="utf-8"))
    assert rohzahlen["kandidaten"][0]["name"] == "a"


# --- Kandidaten-Lauf (echte _tracke-Kette) ------------------------------------


def test_laufe_kandidat_traegt_track_ids_durch(monkeypatch, tmp_path):
    """Regression: das Gate faehrt die echte _tracke des Tracking-Jobs.

    Der Signatur-Umbau von _tracke im Review 2026-07-21 (Polars-Frame plus
    track_ids-Liste plus Update je Frame) blieb auf der Metrik-Testebene
    unsichtbar und brach erst im echten Gate-Lauf (T-9). Dieser Test ruft
    _laufe_kandidat mit gestubbtem Detektor, echtem Video und echtem
    Tracker auf und bricht bei jeder erneuten Divergenz der Kette.
    """
    cv2 = pytest.importorskip("cv2")
    np = pytest.importorskip("numpy")
    sv = pytest.importorskip("supervision")

    video = tmp_path / "clip.mp4"
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"mp4v"), 25.0, (640, 240))
    if not writer.isOpened():
        pytest.skip("Kein mp4v-Encoder verfuegbar")
    try:
        bild = np.full((240, 640, 3), (40, 140, 40), dtype=np.uint8)  # Rasen
        for _ in range(8):
            writer.write(bild)
    finally:
        writer.release()

    class StubDetektor:
        def detektiere(self, frames):
            gefunden = [
                (100.0, 100.0, 120.0, 140.0, 0.9, gate.KLASSE_SPIELER),
                (300.0, 100.0, 320.0, 140.0, 0.9, gate.KLASSE_SPIELER),
                (500.0, 120.0, 512.0, 132.0, 0.7, gate.KLASSE_BALL),
            ]
            return [list(gefunden) for _ in frames]

    monkeypatch.setattr(gate, "_lade_detektor", lambda *a, **k: StubDetektor())

    from squadvector_core.vision import load_vision_config as _lvc

    polygon = np.array([(0, 0), (640, 0), (640, 240), (0, 240)], dtype=np.float32)
    det_frames, track_frames, laufzeit = gate._laufe_kandidat(
        tmp_path, GATE.kandidaten[0], _lvc(), video, 8, 25.0, polygon, None, cv2, np, sv
    )

    assert laufzeit >= 0.0
    getrackt = [e for zeilen in track_frames.values() for e in zeilen]
    assert getrackt, "keine einzige tracker-bestaetigte Vorhersage angekommen"
    spieler_ids = {e["track_id"] for e in getrackt if e["klasse"] == gate.KLASSE_SPIELER}
    assert len(spieler_ids) == 2  # zwei statische Spieler -> zwei stabile Tracks
    roh = [e for zeilen in det_frames.values() for e in zeilen]
    assert len(roh) >= len(getrackt)  # Roh-Sicht umfasst die Track-Sicht
    for e in roh:
        assert set(e) == {"track_id", "klasse", "konfidenz", "box"}


# --- SPDX-Aliase der Paket-Metadaten ------------------------------------------


@pytest.mark.parametrize(
    "roh,erwartet",
    [
        ("Apache 2.0 License", "Apache-2.0"),
        ("Apache License 2.0", "Apache-2.0"),
        ("Apache Software License", "Apache-2.0"),
        ("MIT License", "MIT"),
        ("BSD License", "BSD License"),  # mehrdeutig: bleibt roh und faellt in pruefe durch
        (None, None),
    ],
)
def test_spdx_alias_kanonisiert_nur_eindeutige_schreibweisen(roh, erwartet):
    """Paket-Metadaten fuehren Freitext: nur eindeutige Aliase werden SPDX."""
    assert gate._spdx_alias(roh) == erwartet
