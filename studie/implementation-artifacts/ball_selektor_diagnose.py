"""Warum findet der Selektor den Ball nicht? Deckel oder Physik?

Der Selektor liefert Recall 0,0 bis 0,013 gegen eine Obergrenze von 0,932. Das
ist entweder ein Befund ueber die Bewegung, oder es ist ein Artefakt des
Nachbar-Deckels von 16. Diese Diagnose entscheidet das, bevor der Befund
geschrieben wird.

Drei Fragen, jede mit einer Zahl:

1. **Ist der Ball ueberhaupt erreichbar?** Wenn im Umkreis eines Gatters mehr
   als 16 Kandidaten liegen, sieht der Viterbi nur die 16 naechsten. Liegt der
   Ball nicht darunter, kann der Pfad ihn strukturell nie waehlen, und der
   gemessene Recall sagt nichts ueber Bewegung.
2. **Wie dicht steht der Ball im Gewimmel?** Die Zahl der Kandidaten im
   Gatter-Umkreis um die wahre Ballposition ist das Mass der Aufgabe.
3. **Worauf ist der Pfad stattdessen gelaufen?** Ein Pfad, der steht, ist ein
   ortsfester Fehlfund. Ein Pfad, der sich bewegt, ist ein anderer Befund.

Aufruf:
    python ball_selektor_diagnose.py <kandidaten.f32> <ground-truth.json> <ziel.json>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).parent))
from ball_selektor import NACHBARN, lade_kandidaten, viterbi  # noqa: E402

GATTER = 150.0
TREFFER_RADIUS = 50.0


def main() -> int:
    dump = Path(sys.argv[1])
    gt_pfad = Path(sys.argv[2])
    ziel = Path(sys.argv[3])

    meta = json.loads(
        (dump.with_suffix(dump.suffix + ".meta.json")).read_text(encoding="utf-8")
    )
    schritt = int(meta["abtast_schritt"])
    daten, spannen = lade_kandidaten(dump)
    frames = sorted(spannen)
    punkte = {f: daten[s:e, 1:3].astype(np.float64) for f, (s, e) in spannen.items()}
    del daten

    roh = json.loads(gt_pfad.read_text(encoding="utf-8"))["punkte"]
    # Nur die Kontakte, die exakt auf dem Abtastraster liegen: nur dort ist die
    # Ballposition ohne Bewegungsfehler bekannt.
    gt_exakt: list[tuple[int, float, float]] = []
    for p in roh:
        f = int(p["frame_clip"]) - 1
        if f % schritt == 0 and f in punkte:
            gt_exakt.append((f, float(p["ball_px"][0]), float(p["ball_px"][1])))

    dichte: list[int] = []
    rang: list[int] = []
    erreichbar = 0
    ball_gefunden = 0
    vorgaenger_kandidaten: list[int] = []

    for f, bx, by in gt_exakt:
        pos = punkte[f]
        abstand = np.hypot(pos[:, 0] - bx, pos[:, 1] - by)
        ball_index = int(np.argmin(abstand))
        if abstand[ball_index] > TREFFER_RADIUS:
            continue  # Die Sonde hat den Ball hier nicht, das misst der Recall
        ball_gefunden += 1
        ball_pos = pos[ball_index]

        # Frage 2: wie viele Kandidaten stehen im Gatter um den echten Ball?
        dichte.append(int((np.hypot(pos[:, 0] - ball_pos[0], pos[:, 1] - ball_pos[1]) <= GATTER).sum()))

        # Frage 1: waere der Ball vom Vorframe aus in den 16 naechsten?
        vor = f - schritt
        if vor not in punkte:
            continue
        pv = punkte[vor]
        # Alle Vorframe-Kandidaten im Gatter um den Ball. Einer davon MUSS der
        # Ball des Vorframes sein, wenn die Sonde ihn dort auch gefunden hat.
        nahe = np.flatnonzero(np.hypot(pv[:, 0] - ball_pos[0], pv[:, 1] - ball_pos[1]) <= GATTER)
        vorgaenger_kandidaten.append(len(nahe))
        if len(nahe) == 0:
            continue
        # Der guenstigste Fall: gibt es IRGENDEINEN Vorframe-Kandidaten, aus
        # dessen 16 naechsten Nachbarn der Ball erreichbar ist?
        baum = cKDTree(pos)
        _abst, index = baum.query(pv[nahe], k=min(NACHBARN, len(pos)), distance_upper_bound=GATTER)
        index = index[:, None] if index.ndim == 1 else index
        if (index == ball_index).any():
            erreichbar += 1
            # Bester Rang ueber alle zulaessigen Vorgaenger.
            zeilen, spalten = np.nonzero(index == ball_index)
            rang.append(int(spalten.min()))

    # Frage 3: worauf laeuft der Pfad?
    wahl, brueche, saettigung = viterbi(
        frames,
        punkte,
        gatter_px=GATTER,
        kappung_px=60.0,
        min_schritt_px=20.0,
        stillstand_gewicht=1.0,
    )
    pfad = np.array(
        [punkte[f][wahl[f]] for f in frames if f in wahl], dtype=np.float64
    )
    tempo = np.hypot(*np.diff(pfad, axis=0).T) if len(pfad) > 1 else np.zeros(1)

    ergebnis = {
        "frage_1_erreichbarkeit": {
            "ground_truth_auf_raster": len(gt_exakt),
            "davon_von_der_sonde_gefunden": ball_gefunden,
            "davon_ueber_den_nachbar_deckel_erreichbar": erreichbar,
            "anteil_erreichbar": (
                round(erreichbar / ball_gefunden, 4) if ball_gefunden else None
            ),
            "bester_rang_median": float(np.median(rang)) if rang else None,
            "nachbar_deckel": NACHBARN,
            "deutung": (
                "Liegt der Anteil deutlich unter 1, misst der Selektor den Deckel "
                "und nicht die Bewegung."
            ),
        },
        "frage_2_dichte": {
            "kandidaten_im_gatter_um_den_ball_median": (
                float(np.median(dichte)) if dichte else None
            ),
            "p90": float(np.percentile(dichte, 90)) if dichte else None,
            "maximum": int(max(dichte)) if dichte else None,
            "gatter_px": GATTER,
            "vorframe_kandidaten_im_gatter_median": (
                float(np.median(vorgaenger_kandidaten)) if vorgaenger_kandidaten else None
            ),
        },
        "frage_3_pfad": {
            "frames_mit_wahl": len(wahl),
            "brueche": brueche,
            "anteil_am_nachbar_deckel": saettigung,
            "schritt_px_median": round(float(np.median(tempo)), 2),
            "schritt_px_p90": round(float(np.percentile(tempo, 90)), 2),
            "anteil_schritte_unter_5px": round(float((tempo < 5).mean()), 4),
            "deutung": (
                "Ein Median nahe 0 heisst, der Pfad steht: ortsfester Fehlfund. "
                "Ein Median im Bereich der Ballbewegung heisst, er laeuft auf "
                "etwas anderem Bewegten."
            ),
        },
    }
    ziel.write_text(json.dumps(ergebnis, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(ergebnis, ensure_ascii=False, indent=2))
    print(f"\n-> {ziel}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
