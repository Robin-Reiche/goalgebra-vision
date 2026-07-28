"""Out-of-Sample-Pruefung der eigenen Homographie gegen die GSR-Platzkoordinaten.

Der berichtete Reprojektionsfehler von 0,816 m ist ein IN-SAMPLE-Residuum ueber
22 Korrespondenzen, die die Homographie selbst gefittet haben (steht so im
Artefakt messbasis-reprojektion-nach-entfernung.md). Hier wird dieselbe
Kalibrierung gegen 11.880 UNABHAENGIGE Punkte gehalten: den Fusspunkt jeder
GSR-Spielerbox gegen deren annotierte Platzkoordinate ``bbox_pitch``.

Die GSR rechnet in feldzentrierten Metern, das Repo in einem Frame mit Ursprung
unten links. Die Umrechnung wird nicht angenommen, sondern aus allen vier
Vorzeichen-Kombinationen die beste gewaehlt und ausdruecklich berichtet.
"""

import json
import statistics
import sys
from pathlib import Path

import cv2
import numpy as np

from squadvector_core.vision import PITCH_BREITE_M, PITCH_LAENGE_M, load_vision_config
from squadvector_pipeline.vision.kalibrierung import (
    _projiziere,
    fitte_homographie,
    fitte_segmente,
    reprojektionsfehler,
    sammle_linienpunkte,
)

VIDEO = Path(
    "/mnt/c/Users/robin/wbs_referenzmaterial/soccertrack_v2/excerpt_20m00s_18min/117092_excerpt.mp4"
)


def konventionen():
    """Die vier moeglichen Abbildungen GSR-Meter -> kanonischer Pitch-Frame."""
    return {
        "x+L/2, y+B/2": lambda x, y: (x + PITCH_LAENGE_M / 2, y + PITCH_BREITE_M / 2),
        "x+L/2, B/2-y": lambda x, y: (x + PITCH_LAENGE_M / 2, PITCH_BREITE_M / 2 - y),
        "L/2-x, y+B/2": lambda x, y: (PITCH_LAENGE_M / 2 - x, y + PITCH_BREITE_M / 2),
        "L/2-x, B/2-y": lambda x, y: (PITCH_LAENGE_M / 2 - x, PITCH_BREITE_M / 2 - y),
    }


def spanne(werte):
    if not werte:
        return {"median": None, "mittel": None, "p90": None, "p99": None, "max": None, "anzahl": 0}
    s = sorted(werte)
    return {
        "median": statistics.median(s),
        "mittel": statistics.fmean(s),
        "p90": s[min(len(s) - 1, int(0.90 * len(s)))],
        "p99": s[min(len(s) - 1, int(0.99 * len(s)))],
        "max": s[-1],
        "anzahl": len(s),
    }


def main() -> int:
    ernte = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    ziel = Path(sys.argv[2])
    config = load_vision_config()

    print("Kalibrierung fitten (wie im Voll-Lauf) ...", flush=True)
    linienpunkte, bilanz = sammle_linienpunkte(VIDEO, config, cv2, np)
    homographie, korrespondenzen = fitte_homographie(linienpunkte, config, cv2, np)
    kalib = fitte_segmente(korrespondenzen, homographie, config, cv2, np)
    insample = reprojektionsfehler(korrespondenzen, kalib, np)
    print(f"  Korrespondenzen: {len(korrespondenzen)}, In-Sample-Fehler: {insample:.3f} m")

    paare = ernte["kalibrier_paare"]["paare"]
    px = np.asarray([[p[0], p[1]] for p in paare], dtype="float64")
    gsr = np.asarray([[p[2], p[3]] for p in paare], dtype="float64")
    rollen = [p[4] for p in paare]

    ist = _projiziere(px, kalib, np, klemmen=False)
    endlich = np.isfinite(ist).all(axis=1)
    print(f"  Punkte: {len(paare)}, davon endlich projiziert: {int(endlich.sum())}")

    beste = None
    for name, fn in konventionen().items():
        sx, sy = fn(gsr[:, 0], gsr[:, 1])
        soll = np.stack([sx, sy], axis=1)
        fehler = np.hypot(ist[:, 0] - soll[:, 0], ist[:, 1] - soll[:, 1])
        gueltig = endlich & np.isfinite(fehler)
        med = float(np.median(fehler[gueltig])) if gueltig.any() else float("inf")
        print(f"  Konvention {name:<16} Median {med:8.3f} m")
        if beste is None or med < beste[1]:
            beste = (name, med, soll, fehler, gueltig)

    name, _med, soll, fehler, gueltig = beste
    f = fehler[gueltig]
    ergebnis = {
        "kalibrierung": {
            "korrespondenzen": len(korrespondenzen),
            "in_sample_fehler_m": insample,
            "linien_bilanz": {k: v for k, v in bilanz.items() if not isinstance(v, (list, dict))},
        },
        "konvention_gsr_nach_pitch": name,
        "out_of_sample": {
            "punkte_gesamt": len(paare),
            "punkte_bewertet": int(gueltig.sum()),
            "fehler_m": spanne([float(x) for x in f]),
        },
        "nach_rolle": {},
        "nach_entfernung": [],
    }

    for rolle in sorted(set(rollen)):
        maske = gueltig & np.asarray([r == rolle for r in rollen])
        ergebnis["nach_rolle"][rolle] = spanne([float(x) for x in fehler[maske]])

    # Fehler ueber die Feldlaenge: die Achse, auf der die dreistreifige
    # Homographie ihre Segmente hat, plus die Achse der Feldwoelbung.
    for i in range(7):
        lo, hi = i * 15.0, (i + 1) * 15.0
        maske = gueltig & (soll[:, 0] >= lo) & (soll[:, 0] < hi)
        s = spanne([float(x) for x in fehler[maske]])
        ergebnis["nach_entfernung"].append({"x_von_m": lo, "x_bis_m": hi, **s})

    # Und ueber die Feldbreite, die Achse, die die Streifen NICHT erfassen.
    ergebnis["nach_breite"] = []
    for i in range(7):
        lo, hi = i * 68.0 / 7, (i + 1) * 68.0 / 7
        maske = gueltig & (soll[:, 1] >= lo) & (soll[:, 1] < hi)
        s = spanne([float(x) for x in fehler[maske]])
        ergebnis["nach_breite"].append({"y_von_m": round(lo, 1), "y_bis_m": round(hi, 1), **s})

    ziel.write_text(json.dumps(ergebnis, ensure_ascii=False, indent=2), encoding="utf-8")
    o = ergebnis["out_of_sample"]["fehler_m"]
    print()
    print(f"Konvention: {name}")
    print(f"IN-SAMPLE  (22 Korrespondenzen, eigener Fit): {insample:.3f} m")
    print(
        f"OUT-OF-SAMPLE ({o['anzahl']} GSR-Punkte): Median {o['median']:.3f} m, "
        f"Mittel {o['mittel']:.3f} m, p90 {o['p90']:.3f} m, p99 {o['p99']:.3f} m, max {o['max']:.1f} m"
    )
    for e in ergebnis["nach_entfernung"]:
        if e["anzahl"]:
            print(f"  x {e['x_von_m']:>5.0f} bis {e['x_bis_m']:>5.0f} m: Median {e['median']:6.3f} m  (n={e['anzahl']})")
    for e in ergebnis["nach_breite"]:
        if e["anzahl"]:
            print(f"  y {e['y_von_m']:>5.1f} bis {e['y_bis_m']:>5.1f} m: Median {e['median']:6.3f} m  (n={e['anzahl']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
