"""Decke der Pass-Heuristik bei perfekter Eingabe, in drei Skalen.

Frage: erklaert die falsche Kalibrier-Skala den Pass-Recall von 0,03 wirklich
"ohne Rest" (so das Artefakt vom 2026-07-28), oder bleibt auch bei richtiger
Skala ein Rest?

Aufbau ohne Detektor und ohne Tracking. Eingabe sind die 370 aus BAS mal GSR
aufgeloesten Ballkontakte: Zeit, Label, Team und Ballposition, letztere sowohl
in Bildpixeln als auch in annotierten Platzmetern. Jeder Kontakt ist eine
Besitz-Episode, damit ist die Kette genau die von
``vision_aggregation._pass_ereignisse``: aufeinanderfolgende Episoden
desselben Teams, Luecke bis ``pass_max_dauer_s``, Weg ab
``pass_min_distanz_m``.

Drei Skalen:
  wahr      GSR-Platzmeter, also die Wahrheit
  gestaucht dieselbe Wahrheit durch die GEMESSENE Fehlabbildung der heutigen
            Kalibrierung geschoben (x mal 1/1,531, y mal 1/2,879; Regression
            aus befunde-kalibrierung-out-of-sample-2026-07-28.md)
  radial6   Ballpixel durch das in dieser Sitzung beste Modell projiziert
            (radiale Entzerrung plus 6 Streifen, 0,40 m out-of-sample)
"""

import json
import statistics
import sys

import numpy as np

sys.path.insert(0, "/mnt/c/dev/wbs_final_project/core/src")
from squadvector_core.vision import load_vision_config

PITCH_LAENGE_M, PITCH_BREITE_M = 105.0, 68.0
# Pass-artige BAS-Labels. DRIVE ist Ballfuehrung und kein Pass.
PASS_LABEL = {"PASS", "HIGH PASS", "CROSS"}
# Gemessene Fehlabbildung der heutigen Kalibrierung (Regression soll = a*ist+b).
STAUCHUNG_X, STAUCHUNG_Y = 1.531, 2.879


def gsr_nach_pitch(p):
    return np.stack([p[:, 0] + PITCH_LAENGE_M / 2, PITCH_BREITE_M / 2 - p[:, 1]], axis=1)


def regel_trifft(a, b, cfg):
    """Die Pass-Regel des Repos auf ein Episodenpaar."""
    if a["team"] != b["team"] or a["team"] is None:
        return False, None
    dauer = b["t"] - a["t"]
    if dauer < 0 or dauer > cfg.pass_max_dauer_s:
        return False, None
    weg = float(np.hypot(b["x"] - a["x"], b["y"] - a["y"]))
    return weg >= cfg.pass_min_distanz_m, weg


def bewerte(punkte, koord, cfg, name):
    episoden = [
        {"t": p["ms"] / 1000.0, "team": p["team_bas"], "x": k[0], "y": k[1], "label": p["label"]}
        for p, k in zip(punkte, koord)
    ]
    episoden.sort(key=lambda e: e["t"])

    gt, treffer, wege = 0, 0, []
    gruende = {"anderes_team": 0, "zu_kurz": 0, "zu_lang_in_zeit": 0, "kein_nachfolger": 0}
    for i, e in enumerate(episoden):
        if e["label"] not in PASS_LABEL:
            continue
        gt += 1
        if i + 1 >= len(episoden):
            gruende["kein_nachfolger"] += 1
            continue
        n = episoden[i + 1]
        ok, weg = regel_trifft(e, n, cfg)
        if ok:
            treffer += 1
            wege.append(weg)
        elif e["team"] != n["team"]:
            gruende["anderes_team"] += 1
        elif n["t"] - e["t"] > cfg.pass_max_dauer_s:
            gruende["zu_lang_in_zeit"] += 1
        else:
            gruende["zu_kurz"] += 1
            wege.append(weg if weg is not None else 0.0)

    alle_wege = []
    for i, e in enumerate(episoden[:-1]):
        if e["label"] in PASS_LABEL and e["team"] == episoden[i + 1]["team"]:
            alle_wege.append(
                float(np.hypot(episoden[i + 1]["x"] - e["x"], episoden[i + 1]["y"] - e["y"]))
            )
    return {
        "skala": name,
        "gt_paesse": gt,
        "regel_feuert": treffer,
        "decke_recall": round(treffer / gt, 4) if gt else None,
        "gruende": gruende,
        "pass_weg_median_m": round(statistics.median(alle_wege), 2) if alle_wege else None,
        "pass_weg_unter_schwelle": sum(1 for w in alle_wege if w < cfg.pass_min_distanz_m),
        "pass_weg_n": len(alle_wege),
    }


def main() -> int:
    ernte = json.loads(open(sys.argv[1], encoding="utf-8").read())
    punkte = ernte["ball_gt"]["punkte"]
    cfg = load_vision_config().aggregation

    gsr = np.asarray([p["ball_pitch_gsr_m"] for p in punkte], dtype="float64")
    wahr = gsr_nach_pitch(gsr)

    # Die heutige Kalibrierung staucht: was real 1 m ist, misst 1/Faktor.
    gestaucht = np.stack([wahr[:, 0] / STAUCHUNG_X, wahr[:, 1] / STAUCHUNG_Y], axis=1)

    ergebnis = {
        "schwellen": {
            "pass_min_distanz_m": cfg.pass_min_distanz_m,
            "pass_max_dauer_s": cfg.pass_max_dauer_s,
        },
        "kontakte": len(punkte),
        "messungen": [
            bewerte(punkte, wahr, cfg, "wahr (GSR-Platzmeter)"),
            bewerte(punkte, gestaucht, cfg, "gestaucht (heutige Kalibrierung)"),
        ],
    }

    for m in ergebnis["messungen"]:
        print(f"{m['skala']:34s} GT {m['gt_paesse']:3d}  Regel feuert {m['regel_feuert']:3d}  "
              f"Decke {m['decke_recall']:.3f}  Weg-Median {m['pass_weg_median_m']} m  "
              f"unter Schwelle {m['pass_weg_unter_schwelle']}/{m['pass_weg_n']}")
        print(f"   Ausfallgruende: {m['gruende']}")

    open(sys.argv[2], "w", encoding="utf-8").write(
        json.dumps(ergebnis, ensure_ascii=False, indent=2)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
