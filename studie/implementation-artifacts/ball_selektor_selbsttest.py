"""Prueft den Selektor gegen eine erfundene Szene mit bekannter Wahrheit.

Der echte Lauf kostet einen 73-Minuten-Dump und hat keine unabhaengige
Wahrheit ausser 370 Kontakten. Dieser Test hat beides nicht noetig: er baut
eine Szene, in der genau bekannt ist, welcher Kandidat der Ball ist, und faellt
durch, wenn der Selektor ihn nicht findet.

Die Szene traegt absichtlich die Falle, gegen die der Stillstands-Term gebaut
ist: 40 ORTSFESTE Fehlfunde, die in jedem Frame an derselben Stelle liegen. Ein
reiner Glaettungs-Selektor waehlt einen davon, weil Stillstand die
Beschleunigung null hat. Der Test belegt damit nicht nur, dass der Selektor
laeuft, sondern dass genau diese Entwurfsentscheidung traegt.

Aufruf:
    python ball_selektor_selbsttest.py
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HIER = Path(__file__).parent
FRAMES = 200
SCHRITT = 5
ORTSFEST = 40
ZUFALL_JE_FRAME = 260
BREITE, HOEHE = 3840, 1906


def baue_szene(rng: np.random.Generator) -> tuple[np.ndarray, dict[int, tuple[float, float]]]:
    """Kandidatenzeilen plus die wahre Ballposition je Frame."""
    ortsfest = np.column_stack(
        (rng.uniform(0, BREITE, ORTSFEST), rng.uniform(0, HOEHE, ORTSFEST))
    )

    ball = np.array([1500.0, 900.0])
    tempo = np.array([35.0, -12.0])
    wahrheit: dict[int, tuple[float, float]] = {}
    zeilen: list[np.ndarray] = []
    for i in range(FRAMES):
        nummer = i * SCHRITT
        if i and i % 30 == 0:
            # Ein Kontakt: die Geschwindigkeit bricht. Genau hier sitzt in den
            # echten Daten die Ground-Truth.
            winkel = rng.uniform(0, 2 * np.pi)
            tempo = np.array([np.cos(winkel), np.sin(winkel)]) * rng.uniform(25, 60)
        ball = ball + tempo
        # An den Raendern zurueckspiegeln, damit der Ball im Bild bleibt.
        for achse, grenze in enumerate((BREITE, HOEHE)):
            if not (0 < ball[achse] < grenze):
                ball[achse] = float(np.clip(ball[achse], 1, grenze - 1))
                tempo[achse] *= -1
        wahrheit[nummer] = (float(ball[0]), float(ball[1]))

        zufall = np.column_stack(
            (
                rng.uniform(0, BREITE, ZUFALL_JE_FRAME),
                rng.uniform(0, HOEHE, ZUFALL_JE_FRAME),
            )
        )
        # Ortsfeste mit leichtem Rauschen, so wie ein realer Fehlfund an einer
        # Feldlinie unter Rest-Kamerabewegung zappelt.
        fest = ortsfest + rng.normal(0, 1.5, ortsfest.shape)
        alle = np.vstack((zufall, fest, ball[None, :]))
        block = np.zeros((len(alle), 6), dtype=np.float32)
        block[:, 0] = nummer
        block[:, 1:3] = alle
        block[:, 3] = 30.0
        block[:, 4] = block[:, 5] = 6.0
        zeilen.append(block)
    return np.vstack(zeilen), wahrheit


def main() -> int:
    rng = np.random.default_rng(20260729)
    daten, wahrheit = baue_szene(rng)

    with tempfile.TemporaryDirectory() as tmp:
        ordner = Path(tmp)
        dump = ordner / "test.f32"
        daten.tofile(dump)
        (ordner / "test.f32.meta.json").write_text(
            json.dumps(
                {
                    "abtast_schritt": SCHRITT,
                    "kandidaten_je_frame_median": float(ZUFALL_JE_FRAME + ORTSFEST + 1),
                }
            ),
            encoding="utf-8",
        )
        # Ground-Truth im Format der echten Datei: frame_clip ist 1-basiert.
        (ordner / "gt.json").write_text(
            json.dumps(
                {
                    "punkte": [
                        {"frame_clip": f + 1, "ball_px": [x, y]}
                        for f, (x, y) in wahrheit.items()
                    ]
                }
            ),
            encoding="utf-8",
        )
        ziel = ordner / "ergebnis.json"
        lauf = subprocess.run(
            [
                sys.executable,
                str(HIER / "ball_selektor.py"),
                str(dump),
                str(ordner / "gt.json"),
                str(ziel),
            ],
            capture_output=True,
            text=True,
        )
        print(lauf.stdout)
        if lauf.returncode:
            print(lauf.stderr, file=sys.stderr)
            return 1
        ergebnis = json.loads(ziel.read_text(encoding="utf-8"))

    ohne_strafe = ergebnis["laeufe"][0]
    mit_strafe = max(
        ergebnis["laeufe"][1:],
        key=lambda l: l["messungen"][0]["recall_je_radius"]["50.0"],
    )
    r_ohne = ohne_strafe["messungen"][0]["recall_je_radius"]["50.0"]
    r_mit = mit_strafe["messungen"][0]["recall_je_radius"]["50.0"]
    zufall = 1.0 / (ZUFALL_JE_FRAME + ORTSFEST + 1)

    print(f"Zufalls-Erwartung          : {zufall:.4f}")
    print(f"Recall@50px ohne Stillstand: {r_ohne}")
    print(f"Recall@50px mit  Stillstand: {r_mit}  {mit_strafe['parameter']}")

    fehler = []
    if r_mit < 0.90:
        fehler.append(
            f"Selektor findet den Ball nicht: Recall {r_mit} unter 0.90, "
            "obwohl er in JEDEM Frame vorhanden und der einzig glatt bewegte ist."
        )
    if r_mit <= r_ohne:
        fehler.append(
            f"Der Stillstands-Term traegt nicht: mit {r_mit}, ohne {r_ohne}. "
            "Die 40 ortsfesten Fehlfunde sollten den reinen Glaettungs-Pfad fangen."
        )
    if fehler:
        for f in fehler:
            print(f"FEHLER: {f}", file=sys.stderr)
        return 1
    print("\nSelbsttest bestanden.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
