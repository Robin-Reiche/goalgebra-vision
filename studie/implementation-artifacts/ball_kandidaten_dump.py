"""Schreibt die Kandidaten der Ball-Sonde als Strom auf die Platte.

Phase A des Selektor-Versuchs. Ein Selektor ueber Bewegung braucht die
Kandidaten ZUSAMMENHAENGENDER Frames, nicht nur die der Ground-Truth-Frames wie
``ball_kandidaten_recall.py``. Der volle Lauf haelt sie heute im
Arbeitsspeicher (rund 1,7 GB, Ledger-Eintrag zur Story 8.10), deshalb schreibt
diese Fassung jeden Frame sofort weg und haelt nie mehr als einen Frame.

Damit faellt der 70-bis-100-Minuten-Lauf genau einmal an. Phase B
(``ball_selektor.py``) liest den Dump und ist danach in Sekunden wiederholbar,
was der eigentliche Zweck der Trennung ist: der Selektor selbst wird oft
angefasst, die Kandidaten nicht.

Format: rohes float32-Array, sechs Werte je Kandidat.
    frame, mitte_x, mitte_y, flaeche, breite, hoehe
Frame-Nummern sind Frame-Nummern des Videos, nicht des Abtastrasters.
Daneben ``<ziel>.meta.json`` mit Video, Abtastschritt und Kandidatenzahl.

Aufruf:
    python ball_kandidaten_dump.py <ziel.f32> [<video>]
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from squadvector_core.vision import load_vision_config
from squadvector_pipeline.vision.ball_sonde import abtast_schritt, kandidaten_im_frame
from squadvector_pipeline.vision.tracking import kachel_grenzen

VIDEO_VORGABE = Path(
    "/mnt/c/Users/robin/wbs_referenzmaterial/soccertrack_v2/excerpt_20m00s_18min/117092_excerpt.mp4"
)
SPALTEN = 6


def main() -> int:
    ziel = Path(sys.argv[1])
    video = Path(sys.argv[2]) if len(sys.argv) > 2 else VIDEO_VORGABE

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

    print(
        f"Video {video.name}: {frames_gesamt} Frames, {fps:.1f} fps, {breite}x{hoehe}\n"
        f"Abtastschritt {schritt} ({sonde.abtast_fps} fps)\n"
        f"Kachelung {config.tracking.kachelung.spalten}x{config.tracking.kachelung.zeilen}, "
        f"Ueberlappung {config.tracking.kachelung.ueberlappung_px} px\n"
        f"Filter: flaeche {sonde.min_flaeche_px} bis {sonde.max_flaeche_px} px, "
        f"Seitenverhaeltnis <= {sonde.max_seitenverhaeltnis}\n"
        f"-> {ziel}",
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

    beginn = time.monotonic()
    ausgewertet = 0
    kandidaten_gesamt = 0
    je_frame: list[int] = []
    with ziel.open("wb") as strom:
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
            je_frame.append(len(gefunden))
            kandidaten_gesamt += len(gefunden)
            if gefunden:
                # Sofort wegschreiben. Nie mehr als ein Frame im Speicher, das
                # ist der ganze Unterschied zum Voll-Lauf.
                block = np.empty((len(gefunden), SPALTEN), dtype=np.float32)
                for i, kandidat in enumerate(gefunden):
                    # (x1, y1, x2, y2, flaeche, klasse). flaeche ist die
                    # Komponentenflaeche aus CC_STAT_AREA, nicht die Boxflaeche.
                    x1, y1, x2, y2, flaeche = kandidat[0], kandidat[1], kandidat[2], kandidat[3], kandidat[4]
                    block[i] = (
                        nummer,
                        (x1 + x2) / 2.0,
                        (y1 + y2) / 2.0,
                        flaeche,
                        x2 - x1,
                        y2 - y1,
                    )
                block.tofile(strom)
            if ausgewertet % 500 == 0:
                verstrichen = time.monotonic() - beginn
                print(
                    f"  {ausgewertet} ausgewertet (Frame {nummer}), "
                    f"{kandidaten_gesamt} Kandidaten, {verstrichen / 60:.1f} min",
                    flush=True,
                )
    capture.release()

    laufzeit = time.monotonic() - beginn
    meta = {
        "video": video.name,
        "video_pfad": str(video),
        "breite": breite,
        "hoehe": hoehe,
        "fps": fps,
        "frames_gesamt": frames_gesamt,
        "abtast_schritt": schritt,
        "frames_ausgewertet": ausgewertet,
        "kandidaten_gesamt": kandidaten_gesamt,
        "kandidaten_je_frame_median": (
            float(np.median(je_frame)) if je_frame else None
        ),
        "spalten": ["frame", "mitte_x", "mitte_y", "flaeche", "breite", "hoehe"],
        "dtype": "float32",
        "laufzeit_s": round(laufzeit, 2),
        "sonde": {
            "abtast_fps": sonde.abtast_fps,
            "min_flaeche_px": sonde.min_flaeche_px,
            "max_flaeche_px": sonde.max_flaeche_px,
            "max_seitenverhaeltnis": sonde.max_seitenverhaeltnis,
            "hintergrund_historie_frames": sonde.hintergrund_historie_frames,
            "hintergrund_varianz_schwelle": sonde.hintergrund_varianz_schwelle,
        },
        "kachelung": {
            "spalten": config.tracking.kachelung.spalten,
            "zeilen": config.tracking.kachelung.zeilen,
            "ueberlappung_px": config.tracking.kachelung.ueberlappung_px,
        },
    }
    meta_pfad = ziel.with_suffix(ziel.suffix + ".meta.json")
    meta_pfad.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    print(
        f"\nFertig: {ausgewertet} Frames, {kandidaten_gesamt} Kandidaten, "
        f"Median {meta['kandidaten_je_frame_median']} je Frame, "
        f"{laufzeit / 60:.1f} min\n-> {ziel}\n-> {meta_pfad}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
