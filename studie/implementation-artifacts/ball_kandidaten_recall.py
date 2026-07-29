"""Liegt der echte Ball ueberhaupt in der Kandidatenmenge der Sonde?

Das ist die offene Frage der Story 8.10. ``run_ball_sonde`` haelt nur Aggregate
(Kandidaten gesamt, je Frame, Ortsfestigkeit), keine Positionen, und das
Referenzsegment traegt in der GSR keine Ball-Spur. Seit der BAS-mal-GSR-Ernte
gibt es eine: 370 Ballpositionen zum Kontaktzeitpunkt
(``ball-ground-truth-aus-bas.md``).

Diese Sonde faehrt genau die Kachelung, die Hintergrund-Parameter und die
Kandidaten-Filter der Produktions-Sonde (importiert, nicht nachgebaut) und
schreibt die Kandidaten AUSSCHLIESSLICH auf den Ground-Truth-Frames mit. Damit
faellt nebenbei der Speicherfehler weg, den der Ledger zur Story 8.10 fuehrt:
der volle Lauf haelt rund 1,7 GB Kandidaten im Arbeitsspeicher, hier sind es
die Kandidaten von hoechstens 370 Frames.

Zwei Messungen, weil die Sonde mit 5 fps abtastet und nicht jeder Kontakt auf
dem Abtastraster liegt:

  exakt    nur Kontakte, deren Frame die Sonde ohnehin auswertet. Kein
           Bewegungsfehler, dafuer kleinere Stichprobe.
  naechster jeder Kontakt gegen den naechstgelegenen ausgewerteten Frame. Volle
           Stichprobe, dafuer bewegt sich der Ball zwischen beiden Frames um bis
           zu zwei Frames, bei 6 m/s und rund 30 px je Meter also rund 15 px.

Aufruf:
    python ball_kandidaten_recall.py <gsr_ernte.json> <ziel.json> [<video>]
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

import cv2
import numpy as np
from squadvector_core.vision import load_vision_config
from squadvector_pipeline.vision.ball_sonde import abtast_schritt, kandidaten_im_frame
from squadvector_pipeline.vision.tracking import kachel_grenzen

VIDEO_VORGABE = Path(
    "/mnt/c/Users/robin/wbs_referenzmaterial/soccertrack_v2/excerpt_20m00s_18min/117092_excerpt.mp4"
)
# Der konfigurierte Treffer-Radius (24 px) ist am Ball verankert, die
# Ground-Truth traegt aber selbst rund 1 m Unsicherheit: sie ist der Fusspunkt
# der Spielerbox zum Kontakt, nicht der vermessene Ball. Deshalb wird der
# Recall ueber mehrere Radien berichtet statt auf einen festgelegt.
RADIEN_PX = (24.0, 50.0, 100.0, 200.0)


def naechster_gerasterter(frame: int, schritt: int) -> int:
    return int(round(frame / schritt)) * schritt


def main() -> int:
    ernte = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    ziel = Path(sys.argv[2])
    video = Path(sys.argv[3]) if len(sys.argv) > 3 else VIDEO_VORGABE

    config = load_vision_config()
    sonde = config.ball_sonde

    capture = cv2.VideoCapture(str(video))
    if not capture.isOpened():
        raise SystemExit(f"Video nicht lesbar: {video}")
    fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
    breite = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
    hoehe = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    frames_gesamt = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    schritt = abtast_schritt(fps, sonde.abtast_fps)

    punkte = ernte["ball_gt"]["punkte"]
    # frame_clip ist 1-basiert (round(ms/1000*fps), mindestens 1), die
    # Frame-Schleife zaehlt ab 0. Ohne diese Korrektur waere jede Messung um
    # genau einen Frame versetzt.
    gt_exakt: dict[int, list[tuple[float, float]]] = {}
    gt_naechster: dict[int, list[tuple[float, float]]] = {}
    for p in punkte:
        f = int(p["frame_clip"]) - 1
        pos = (float(p["ball_px"][0]), float(p["ball_px"][1]))
        if f % schritt == 0:
            gt_exakt.setdefault(f, []).append(pos)
        gt_naechster.setdefault(naechster_gerasterter(f, schritt), []).append(pos)

    gebraucht = set(gt_exakt) | set(gt_naechster)
    print(
        f"Video {video.name}: {frames_gesamt} Frames, {fps:.1f} fps, {breite}x{hoehe}\n"
        f"Abtastschritt {schritt} ({sonde.abtast_fps} fps)\n"
        f"Ground-Truth: {len(punkte)} Kontakte, {len(gt_exakt)} exakt auf dem Raster, "
        f"{len(gebraucht)} ausgewertete Frames mit Bezug",
        flush=True,
    )

    grenzen = kachel_grenzen(breite, hoehe, config.tracking.kachelung)
    modelle = [
        cv2.createBackgroundSubtractorMOG2(
            history=sonde.hintergrund_historie_frames,
            varThreshold=sonde.hintergrund_varianz_schwelle,
            detectShadows=False,
        )
        for _ in grenzen
    ]

    mitten: dict[int, list[tuple[float, float]]] = {}
    je_frame: list[float] = []
    ausgewertet = 0
    for nummer in range(frames_gesamt or 10**9):
        if not capture.grab():
            break
        if nummer % schritt:
            continue
        gelesen, frame = capture.retrieve()
        if not gelesen or frame is None:
            break
        ausgewertet += 1
        masken = [
            modell.apply(np.ascontiguousarray(frame[y1:y2, x1:x2]))
            for (x1, y1, x2, y2), modell in zip(grenzen, modelle)
        ]
        gefunden, _verworfen, _grosse = kandidaten_im_frame(
            masken,
            grenzen,
            cv2,
            min_flaeche_px=sonde.min_flaeche_px,
            max_flaeche_px=sonde.max_flaeche_px,
            max_seitenverhaeltnis=sonde.max_seitenverhaeltnis,
        )
        je_frame.append(float(len(gefunden)))
        # NUR auf den Ground-Truth-Frames behalten: der volle Lauf haelt sonst
        # Millionen Kandidaten im Speicher (Ledger-Eintrag zur Story 8.10).
        if nummer in gebraucht:
            mitten[nummer] = [
                ((e[0] + e[2]) / 2.0, (e[1] + e[3]) / 2.0) for e in gefunden
            ]
        if ausgewertet % 500 == 0:
            print(f"  {ausgewertet} ausgewertet (Frame {nummer})", flush=True)
    capture.release()

    def messe(gt: dict[int, list[tuple[float, float]]], name: str) -> dict:
        treffer = {r: 0 for r in RADIEN_PX}
        abstaende: list[float] = []
        gesamt = ohne_kandidaten = 0
        for f, positionen in gt.items():
            kandidaten = mitten.get(f)
            for bx, by in positionen:
                gesamt += 1
                if not kandidaten:
                    ohne_kandidaten += 1
                    continue
                d = min(float(np.hypot(kx - bx, ky - by)) for kx, ky in kandidaten)
                abstaende.append(d)
                for r in RADIEN_PX:
                    if d <= r:
                        treffer[r] += 1
        return {
            "name": name,
            "ground_truth_punkte": gesamt,
            "frames_ohne_kandidaten": ohne_kandidaten,
            "recall_je_radius": {
                str(r): (round(treffer[r] / gesamt, 4) if gesamt else None)
                for r in RADIEN_PX
            },
            "abstand_px": {
                "median": round(statistics.median(abstaende), 1) if abstaende else None,
                "p10": round(sorted(abstaende)[len(abstaende) // 10], 1) if abstaende else None,
                "min": round(min(abstaende), 1) if abstaende else None,
                "anzahl": len(abstaende),
            },
        }

    ergebnis = {
        "video": video.name,
        "frames_ausgewertet": ausgewertet,
        "abtast_schritt": schritt,
        "kandidaten_je_frame_median": (
            round(statistics.median(je_frame), 1) if je_frame else None
        ),
        "kandidaten_gesamt": int(sum(je_frame)),
        "messungen": [
            messe(gt_exakt, "exakt auf dem Abtastraster"),
            messe(gt_naechster, "naechster ausgewerteter Frame"),
        ],
    }
    ziel.write_text(json.dumps(ergebnis, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\nKandidaten je Frame (Median): {ergebnis['kandidaten_je_frame_median']}")
    for m in ergebnis["messungen"]:
        print(f"\n{m['name']}: {m['ground_truth_punkte']} Punkte, "
              f"{m['frames_ohne_kandidaten']} ohne jeden Kandidaten")
        for r, wert in m["recall_je_radius"].items():
            print(f"  Recall bei {r:>5} px: {wert}")
        print(f"  Abstand zum naechsten Kandidaten: {m['abstand_px']}")
    print(f"\n-> {ziel}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
