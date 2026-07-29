# Befund: der Ball ist gefunden, er ist nur nicht ausgewählt

Stand 2026-07-29. Beantwortet die offene Frage der Story 8.10 und den
zugehörigen Ledger-Eintrag. Reproduzierbar über
`ball_kandidaten_recall.py`, Rohergebnis in `ball-kandidaten-recall.json`.

---

## 1. Kurzfassung

Die klassische Ball-Sonde **findet den Ball fast immer**. Gegen die 370 aus
BAS mal GSR aufgelösten Ballkontakte gemessen liegt ein Kandidat im Median
**18,4 px** neben der wahren Ballposition, und in **keinem einzigen**
Ground-Truth-Frame fehlt jeder Kandidat.

Das Problem ist nicht die Erkennung, sondern die Auswahl: die Sonde liefert im
Median **969 Kandidaten je Frame**. Bei einem Ball je Frame ist das eine
rechnerische Präzision von 0,001.

Damit ist die bisherige Lesart falsch. "Ball-Precision 0,0 bei 4.486
Falsch-Positiven" war nie eine Messung der Erkennung, sondern die Folge einer
fehlenden Ground-Truth. Jetzt liegt eine vor, und sie sagt: der Detektionsteil
ist gelöst, der Diskriminator fehlt.

---

## 2. Messaufbau

- **Eingabe:** exakt die Produktions-Sonde. `kandidaten_im_frame` und
  `kachel_grenzen` werden importiert, nicht nachgebaut, samt der acht Kacheln,
  MOG2 mit `history: 250` und `varThreshold: 16.0`, sowie den Filtern
  `min_flaeche_px: 4`, `max_flaeche_px: 300`, `max_seitenverhaeltnis: 4.0`.
  Abtastung 5 fps, also jeder fünfte Frame.
- **Referenz:** die 370 Ballpositionen zum Kontaktzeitpunkt aus
  `ball-ground-truth-aus-bas.md`, in Bildpixeln.
- **Segment:** 117092, 27.000 Frames, davon 5.400 ausgewertet, 8.484.062
  Kandidaten insgesamt.
- **Zwei Ablesungen**, weil nicht jeder Kontakt auf dem 5-fps-Raster liegt:
  *exakt* nutzt nur die 77 Kontakte, die die Sonde ohnehin auswertet, ohne
  Bewegungsfehler. *nächster* nutzt alle 370 gegen den nächstgelegenen
  ausgewerteten Frame, dafür bewegt sich der Ball bis zu zwei Frames weit,
  bei 6 m/s und rund 30 px je Meter also rund 15 px.

---

## 3. Ergebnis

| Trefferradius | exakt (n=77) | nächster (n=370) |
|---|---|---|
| 24 px (konfiguriert) | 0,649 | 0,665 |
| 50 px | **0,909** | **0,932** |
| 100 px | 1,000 | 0,995 |
| 200 px | 1,000 | 1,000 |

| Größe | exakt | nächster |
|---|---|---|
| Frames ohne jeden Kandidaten | **0** | **0** |
| Abstand zum nächsten Kandidaten, Median | 17,8 px | 18,4 px |
| dasselbe, p10 | 8,0 px | 6,7 px |
| dasselbe, Minimum | 3,6 px | 0,5 px |

**Der konfigurierte Radius von 24 px ist zu streng für diese Ground-Truth.**
Sie ist der Fußpunkt der Spielerbox zum Kontakt und nicht der vermessene Ball,
sie trägt also selbst rund 1 m, bei rund 30 px je Meter also rund 30 px
Unsicherheit. Der ehrliche Arbeitspunkt ist 50 px, und dort steht der Recall
bei 0,91 bis 0,93. Der Median-Abstand von 18 px liegt innerhalb der
Referenz-Unsicherheit: der Kandidat sitzt praktisch auf dem Ball.

---

## 4. Was daraus folgt

**Nicht bauen:** ein Heatmap-Modell (WASB, TrackNetX) als Ersatz für die Sonde.
Es würde ein Problem lösen, das gemessen keines ist. Die Sonde findet den Ball
in über neun von zehn Fällen.

**Bauen:** einen Selektor über die vorhandenen Kandidaten. Der Ball ist das
einzige Objekt in der Kandidatenmenge, das sich über Frames hinweg glatt und
ballistisch bewegt. Ein Pfad über die Kandidaten mehrerer Frames mit einem
Bewegungskosten-Term (dynamische Programmierung über ein Kandidaten-Gitter)
wählt genau ihn aus, ohne Modell, ohne GPU, ohne Lizenzfrage. Gegen dieselben
370 Punkte ist der Selektor in Sekunden bewertbar.

**Erwartung, ausdrücklich keine Messung:** 969 Kandidaten je Frame sind rund
970-mal zu viele. Ein Bewegungsprior muss also drei Größenordnungen
wegschneiden. Ob das reicht, entscheidet der erste Selektor-Lauf. Der Recall
von 0,93 ist dabei die Obergrenze, unter die er drückt.

**Nebenbefund zur Reihenfolge.** Zusammen mit
`befunde-kalibrier-modellklasse-und-pass-decke-2026-07-29.md` ergibt sich die
Kette vollständig: die Pass-Heuristik erreicht bei perfekter Eingabe eine Decke
von 0,753, die heutige Kalibrier-Skala drückt sie auf 0,591, und der
Produktivwert von 0,03 entsteht darunter fast vollständig daraus, dass aus 969
Kandidaten je Frame nicht der Ball ausgewählt wird. Der Selektor ist damit der
Hebel mit dem größten Abstand zwischen Aufwand und Wirkung.

---

## 5. Grenzen

- Die Ground-Truth belegt den Ball **nur zum Kontaktzeitpunkt**. Über Flugphasen,
  Luftbälle und Verdeckungen sagt diese Messung nichts. Ein Selektor, der nur
  auf Kontakten bewertet wird, kann in der Luft beliebig schlecht sein.
- Gemessen auf einem Video (117092, 3840x1906). Die anderen 19 Dateien haben
  drei weitere Formate.
- Die Sonde tastet mit 5 fps ab. Ein Selektor über Bewegung profitiert von
  dichterer Abtastung, und die kostet Laufzeit.
- `frames_ohne_kandidaten: 0` heißt nicht, dass in jedem Frame des Videos
  Kandidaten liegen, sondern nur in jedem der ausgewerteten
  Ground-Truth-Frames.
