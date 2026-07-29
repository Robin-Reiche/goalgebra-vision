"""Wie stabil waere ein Overlay, und was bringt eine Luecken-Ueberbrueckung?

Die Frage "traegt das Overlay" entscheidet nicht der Recall, sondern die
zeitliche Stabilitaet: eine Box, die im Median 0,24 s sichtbar ist, flackert wie
ein Stroboskop, auch wenn sie jedes Mal richtig sitzt.

Gemessen werden vier GT-freie Groessen, denn fuer den Dashboard-Lauf existiert
keine Ground Truth (siehe `klipp_versatz_finden.py`):

  - Boxen je Frame gegen die erwartete Spielerzahl,
  - wie lange eine Box am Stueck sichtbar bleibt,
  - der Anteil sehr kurzer Sichtbarkeits-Abschnitte,
  - wie viele Boxen je Frameuebergang ein- oder ausblenden.

Alle vier je Halte-Fenster, damit der Nutzen der Ueberbrueckung eine Zahl hat
statt einer Vermutung. Ueberbrueckt wird nur INNERHALB eines Tracks: eine
gehaltene Box behauptet, dass derselbe Spieler noch da ist, nicht dass ein
neuer erkannt wurde.

Aufruf:
    python overlay_flackern.py <lauf-verzeichnis> <ziel.json>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import polars as pl

ERWARTETE_SPIELER = 22
HALTE_FENSTER = (0, 5, 12, 25, 50)
KURZ_S = 0.5


def main() -> int:
    lauf = Path(sys.argv[1])
    ziel = Path(sys.argv[2])

    tracks = pl.read_parquet(lauf / "tracks/tracks.parquet").filter(
        pl.col("klasse") != "ball"
    )
    fps = float(json.loads((lauf / "tracks/lauf.json").read_text())["fps"])
    roh = {tid: sorted(g["frame"].to_list()) for tid, g in tracks.group_by("track_id")}

    zeilen = []
    for halten in HALTE_FENSTER:
        je_frame: dict[int, set] = {}
        for tid, frames in roh.items():
            sichtbar = set(frames)
            for a, b in zip(frames, frames[1:]):
                if 1 < b - a <= halten + 1:
                    sichtbar.update(range(a + 1, b))
            for f in sichtbar:
                je_frame.setdefault(f, set()).add(tid)

        folge = sorted(je_frame)
        neu = weg = sichtbar_gesamt = 0
        for a, b in zip(folge, folge[1:]):
            neu += len(je_frame[b] - je_frame[a])
            weg += len(je_frame[a] - je_frame[b])
            sichtbar_gesamt += len(je_frame[a])

        abschnitte = []
        for tid in roh:
            frames = sorted(f for f in je_frame if tid in je_frame[f])
            if not frames:
                continue
            laenge = 1
            for a, b in zip(frames, frames[1:]):
                if b == a + 1:
                    laenge += 1
                else:
                    abschnitte.append(laenge)
                    laenge = 1
            abschnitte.append(laenge)

        a = np.array(abschnitte)
        boxen = np.array([len(v) for v in je_frame.values()])
        zeilen.append(
            {
                "halte_fenster_frames": halten,
                "halte_fenster_s": round(halten / fps, 2),
                "boxen_je_frame_median": float(np.median(boxen)),
                "erwartete_spieler": ERWARTETE_SPIELER,
                "sichtbarkeit_median_frames": float(np.median(a)),
                "sichtbarkeit_median_s": round(float(np.median(a)) / fps, 2),
                "anteil_abschnitte_unter_halbe_sekunde": round(
                    float((a < KURZ_S * fps).mean()), 4
                ),
                "flackern_je_frame": round(
                    (neu + weg) / max(sichtbar_gesamt, 1), 4
                ),
            }
        )

    ergebnis = {
        "beschreibung": (
            "Zeitliche Stabilitaet eines Overlays auf den vorhandenen Tracks, je "
            "Halte-Fenster. GT-frei, weil fuer diesen Lauf keine Ground Truth "
            "existiert."
        ),
        "lauf": lauf.name,
        "fps": fps,
        "tracks": len(roh),
        "frames": int(tracks["frame"].n_unique()),
        "hinweis": (
            "boxen_je_frame_median ist eine Zaehlung gegen die erwartete "
            "Spielerzahl, KEIN Recall. Ob die gezeichneten Boxen verschiedene "
            "richtige Spieler sind, ist ohne Ground Truth nicht belegbar."
        ),
        "messungen": zeilen,
    }
    ziel.write_text(json.dumps(ergebnis, ensure_ascii=False, indent=2), encoding="utf-8")
    for z in zeilen:
        print(
            f"Halten {z['halte_fenster_s']:>4.2f} s: "
            f"{z['boxen_je_frame_median']:.0f} von {ERWARTETE_SPIELER} Boxen, "
            f"Sichtbarkeit {z['sichtbarkeit_median_s']:.2f} s, "
            f"unter 0,5 s {z['anteil_abschnitte_unter_halbe_sekunde']:.1%}, "
            f"Flackern {z['flackern_je_frame']:.1%}"
        )
    print(f"\n-> {ziel}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
