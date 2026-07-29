"""An welcher Stelle des Referenzvideos beginnt der Dashboard-Klipp?

Der 15-Sekunden-Klipp der einzigen echten CV-Analyse stammt sichtbar aus
demselben Venue wie das GSR-Referenzvideo 117092: gleiche Aufloesung, gleiche
Framerate, gleicher Hintergrund. Ein Pixelvergleich von Frame 0 belegt das
NICHT, weil bei fester Nachtkamera der Hintergrund dominiert und die Spieler
weniger als ein Prozent der Bildflaeche einnehmen. Eine mittlere Differenz von
3,0 von 255 entsteht auch zwischen zwei beliebigen Frames desselben Videos.

Dieses Skript bestimmt den Versatz ueber den Inhalt statt ueber die Pixel: es
nimmt die Fusspunkte der Detektionen eines Klipp-Frames und sucht den
Referenzframe, dessen annotierte Spieler am besten dazu passen. Bei 22 Spielern
auf einem Feld ist die Anordnung je Frame praktisch eindeutig.

Aufruf:
    python klipp_versatz_finden.py <ziel.json>
"""

from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

import ijson
import numpy as np
import polars as pl

GSR = Path(
    "/mnt/c/Users/robin/wbs_referenzmaterial/soccertrack_v2/excerpt_20m00s_18min"
    "/117092_gsr_excerpt.json"
)
LAUF = Path("/home/robinreiche/squadvector-data/cv/20260725T164213Z_d6683c")
FRAME_OFFSET = 30000
# Klipp-Frames, gegen die gesucht wird. Mehrere, damit ein Zufallstreffer
# auffliegt: der Versatz muss fuer alle derselbe sein.
SONDEN = (100, 200, 300)


def main() -> int:
    ziel = Path(sys.argv[1])

    t = pl.read_parquet(LAUF / "tracks/tracks.parquet").filter(
        pl.col("klasse") != "ball"
    )
    sonden = {}
    for f in SONDEN:
        z = t.filter(pl.col("frame") == f)
        sonden[f] = np.column_stack(
            (
                (z["bbox_x"] + z["bbox_w"] / 2).to_numpy(),
                (z["bbox_y"] + z["bbox_h"]).to_numpy(),
            )
        )
        print(f"Klipp-Frame {f}: {len(z)} Detektionen", flush=True)

    print("GSR einlesen, das dauert rund zwei Minuten ...", flush=True)
    gt: dict[int, list[tuple[float, float]]] = collections.defaultdict(list)
    with GSR.open("rb") as fh:
        for a in ijson.items(fh, "annotations.item"):
            if (a.get("attributes") or {}).get("role") not in ("player", "goalkeeper"):
                continue
            box = a.get("bbox_image")
            if not box:
                continue
            frame = int(a["image_id"][1:]) - FRAME_OFFSET - 1
            gt[frame].append(
                (float(box["x"]) + float(box["w"]) / 2.0,
                 float(box["y"]) + float(box["h"]))
            )
    frames = sorted(gt)
    punkte = {f: np.array(gt[f], dtype=float) for f in frames}
    print(f"Ground Truth: {len(frames)} Frames, {sum(len(v) for v in gt.values())} Boxen",
          flush=True)

    def guete(det: np.ndarray, wahr: np.ndarray) -> float:
        """Mittlerer Abstand jeder Detektion zum naechsten wahren Spieler."""
        if len(det) == 0 or len(wahr) == 0:
            return float("inf")
        d = np.hypot(
            det[:, None, 0] - wahr[None, :, 0], det[:, None, 1] - wahr[None, :, 1]
        )
        return float(d.min(axis=1).mean())

    ergebnis = {"sonden": {}}
    for klipp_frame, det in sonden.items():
        werte = np.array([guete(det, punkte[f]) for f in frames])
        beste = int(np.argmin(werte))
        ergebnis["sonden"][str(klipp_frame)] = {
            "bester_referenzframe": int(frames[beste]),
            "versatz": int(frames[beste]) - klipp_frame,
            "mittlerer_abstand_px": round(float(werte[beste]), 2),
            "zweitbester_abstand_px": round(float(np.sort(werte)[1]), 2),
            "median_abstand_ueber_alle_frames_px": round(float(np.median(werte)), 2),
        }
        print(
            f"Klipp-Frame {klipp_frame}: bester Referenzframe "
            f"{frames[beste]}, Versatz {frames[beste] - klipp_frame}, "
            f"Abstand {werte[beste]:.2f} px (Median ueber alle Frames "
            f"{np.median(werte):.0f} px)",
            flush=True,
        )

    versaetze = {v["versatz"] for v in ergebnis["sonden"].values()}
    ergebnis["versatz_eindeutig"] = len(versaetze) == 1
    ergebnis["versatz"] = versaetze.pop() if len(versaetze) == 1 else None
    ergebnis["deutung"] = (
        "Ein fuer alle Sonden gleicher Versatz mit einem Abstand deutlich unter "
        "dem Median belegt die Herkunft. Sonst stammt der Klipp nicht aus diesem "
        "Referenzvideo und es gibt fuer den Dashboard-Lauf keine Ground Truth."
    )
    ziel.write_text(json.dumps(ergebnis, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nVersatz eindeutig: {ergebnis['versatz_eindeutig']}, "
          f"Versatz: {ergebnis['versatz']}\n-> {ziel}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
