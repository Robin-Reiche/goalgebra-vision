"""Heuristik-Gate (Story 8.3B): Matching-Logik gegen die BAS-Ground-Truth.

Getestet wird ohne Video: das Matching, die BAS-Label-Zuordnung und die
Praezision/Recall-Bildung. Der volle Voll-Lauf gegen echtes Panorama-Material
laeuft ueber die CLI ``cv-heuristik-gate`` und ist keine Test-Fixture.
"""

import pytest

from squadvector_pipeline.vision import heuristik_gate as hg

from test_vision_preflight import vision_config  # noqa: E402


def _bas(*paare):
    """BAS-Dokument aus (label, position_ms)-Paaren."""
    return {"actions": [{"label": label, "position": str(pos)} for label, pos in paare]}


def test_bas_labels_werden_auf_pass_und_schuss_gemappt():
    bas = _bas(
        ("PASS", 1000),
        ("HIGH PASS", 2000),
        ("CROSS", 3000),
        ("SHOT", 4000),
        ("GOAL", 5000),
        ("DRIVE", 6000),
        ("THROW IN", 7000),
    )
    ereignisse = hg._bas_ereignisse(bas, minuten=10.0)
    typen = [e["typ"] for e in ereignisse]
    # DRIVE und THROW IN sind keine erkennbaren Ereignisse und fallen raus.
    assert typen == ["pass", "pass", "pass", "schuss", "schuss"]
    assert ereignisse[0]["zeit_s"] == 1.0


def test_bas_fenster_schneidet_nach_minuten():
    bas = _bas(("PASS", 60_000), ("PASS", 601_000))  # 60 s und 601 s
    ereignisse = hg._bas_ereignisse(bas, minuten=10.0)  # Grenze 600 s
    assert [e["zeit_s"] for e in ereignisse] == [60.0]


def test_match_trifft_innerhalb_und_verfehlt_ausserhalb_der_toleranz():
    innerhalb = hg._matche([10.0], [11.5], toleranz_s=2.0)
    assert innerhalb["richtig_positiv"] == 1
    assert innerhalb["praezision"] == 1.0
    assert innerhalb["recall"] == 1.0

    ausserhalb = hg._matche([10.0], [13.0], toleranz_s=2.0)
    assert ausserhalb["richtig_positiv"] == 0
    assert ausserhalb["praezision"] == 0.0
    assert ausserhalb["recall"] == 0.0


def test_ein_ground_truth_wird_nur_einmal_getroffen():
    """Zwei erkannte Ereignisse nahe an EINEM GT: nur eines ist richtig positiv."""
    ergebnis = hg._matche([10.0, 10.3], [10.1], toleranz_s=2.0)
    assert ergebnis["richtig_positiv"] == 1
    assert ergebnis["erkannt_gesamt"] == 2
    assert ergebnis["wahr_gesamt"] == 1
    assert ergebnis["praezision"] == 0.5
    assert ergebnis["recall"] == 1.0


def test_null_erkannte_ereignisse_geben_praezision_null_und_recall_null_komma_null():
    ergebnis = hg._matche([], [10.0, 20.0], toleranz_s=2.0)
    assert ergebnis["praezision"] is None  # 0/0 ist nicht bewertbar (AR-11)
    assert ergebnis["recall"] == 0.0
    assert ergebnis["wahr_gesamt"] == 2


def test_ohne_ground_truth_ist_recall_null():
    ergebnis = hg._matche([10.0], [], toleranz_s=2.0)
    assert ergebnis["recall"] is None
    assert ergebnis["praezision"] == 0.0
    assert ergebnis["wahr_gesamt"] == 0


def test_bewerte_trennt_pass_und_schuss():
    erkannt = [
        {"typ": "pass", "zeit_s": 10.0},
        {"typ": "schuss", "zeit_s": 30.0},
    ]
    wahr = [
        {"typ": "pass", "zeit_s": 10.5},
        {"typ": "pass", "zeit_s": 90.0},
        {"typ": "schuss", "zeit_s": 31.0},
    ]
    ergebnis = hg.bewerte(erkannt, wahr, vision_config())
    assert ergebnis["pass"]["richtig_positiv"] == 1
    assert ergebnis["pass"]["wahr_gesamt"] == 2
    assert ergebnis["pass"]["recall"] == 0.5
    assert ergebnis["schuss"]["richtig_positiv"] == 1
    assert ergebnis["schuss"]["praezision"] == 1.0


def test_markdown_bericht_nennt_muss_und_berichtete_kennzahlen():
    bericht = {
        "erzeugt_utc": "2026-07-23T00:00:00Z",
        "video": "v.mp4",
        "ground_truth": "b.json",
        "minuten": 10.0,
        "toleranz_s": 2.0,
        "muss_schwellen": {"pass_praezision_min": 0.70, "schuss_praezision_min": 0.60},
        "bilanz": {
            "frames_verarbeitet": 15000,
            "fps": 25.0,
            "reprojektionsfehler_meter": 0.5,
        },
        "ereignisse": {
            "pass": {
                "richtig_positiv": 7,
                "erkannt_gesamt": 10,
                "wahr_gesamt": 20,
                "praezision": 0.7,
                "recall": 0.35,
                "toleranz_s": 2.0,
            },
            "schuss": {
                "richtig_positiv": 0,
                "erkannt_gesamt": 0,
                "wahr_gesamt": 3,
                "praezision": None,
                "recall": 0.0,
                "toleranz_s": 2.0,
            },
        },
    }
    text = hg._markdown(bericht)
    assert "Muss-Schwellen" in text
    assert "Berichtete Kennzahlen" in text
    assert "0.70" in text  # Pass-Muss-Schwelle
    assert "—" in text  # nicht bewertbare Schuss-Praezision


def test_schreibt_md_und_json(tmp_path):
    bericht = {
        "erzeugt_utc": "2026-07-23T00:00:00Z",
        "video": "v.mp4",
        "ground_truth": "b.json",
        "minuten": 1.0,
        "toleranz_s": 2.0,
        "muss_schwellen": {"pass_praezision_min": 0.70, "schuss_praezision_min": 0.60},
        "bilanz": {"frames_verarbeitet": 1, "fps": 25.0, "reprojektionsfehler_meter": None},
        "ereignisse": {
            "pass": {
                "richtig_positiv": 0,
                "erkannt_gesamt": 0,
                "wahr_gesamt": 0,
                "praezision": None,
                "recall": None,
                "toleranz_s": 2.0,
            },
            "schuss": {
                "richtig_positiv": 0,
                "erkannt_gesamt": 0,
                "wahr_gesamt": 0,
                "praezision": None,
                "recall": None,
                "toleranz_s": 2.0,
            },
        },
    }
    md_pfad, json_pfad = hg._schreibe_ausgabe(tmp_path / "bericht", bericht)
    assert md_pfad.is_file()
    assert json_pfad.is_file()
    import json as _json

    wieder = _json.loads(json_pfad.read_text(encoding="utf-8"))
    assert wieder["ereignisse"]["pass"]["praezision"] is None
