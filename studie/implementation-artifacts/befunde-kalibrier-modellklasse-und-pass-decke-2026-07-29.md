# Befunde: die Kalibrierung ist nicht der Engpass des Hauptfeatures

Stand 2026-07-29. Zwei Messungen, beide in dieser Sitzung gerechnet, beide
reproduzierbar über die Skripte `fisheye_pruefung.py` und `pass_decke.py` in
diesem Verzeichnis. Sie korrigieren zwei Aussagen aus
`befunde-kalibrierung-out-of-sample-2026-07-28.md` und drehen die empfohlene
Reihenfolge um.

---

## 1. Kurzfassung

1. **Der zweistufige Kalibrierweg der Datensatz-Autoren überträgt sich nicht.**
   SoccerTrack v2 entzerrt erst per `cv2.fisheye`, dann eine einzelne
   Homographie. Auf unseren Eingabedaten scheitert `cv2.fisheye.calibrate` in
   zwei von vier Splits und liefert sonst 1,935 m out-of-sample. Die Streifen
   sind keine Krücke für ein fehlendes Kameramodell.
2. **Radiale Verzeichnung ist trotzdem real und wird heute nicht modelliert.**
   Ein einziger zusätzlicher Parameter senkt den Fehler jeder Streifenzahl.
   Bester stabiler Wert: **radiale Entzerrung plus 6 Streifen, 0,401 m** im
   Median über vier Splits, gegen 0,422 m bei 8 Streifen ohne Entzerrung.
3. **Die falsche Kalibrier-Skala erklärt den Pass-Recall von 0,03 nicht.**
   Bei perfektem Ball und perfekten Positionen kostet die Stauchung
   16 Prozentpunkte an der Decke (0,753 auf 0,591). Der Produktivwert ist 0,03.
   Rund fünf Sechstel der Lücke liegen woanders, und das ist der Ball.

---

## 2. Messung A: welche Kalibrier-Modellklasse trägt?

**Aufbau.** Die 11.880 GSR-Paare (Fußpunkt der annotierten Spielerbox gegen
`bbox_pitch` in Metern) werden zufällig halbiert, auf der einen Hälfte
gefittet, auf der anderen bewertet. Vier Splits mit festen Seeds. Die
Streifen-Nachbildung verzichtet bewusst auf die Rand-Mischung des Repos: die
Mischung kann den Fehler nur senken, der Vergleich ist damit konservativ
zugunsten der Streifen.

**Ergebnis, Median out-of-sample in Metern:**

| Modellklasse | Split 1 | 2 | 3 | 4 | Urteil |
|---|---|---|---|---|---|
| global, 1 Homographie | 2,827 | — | — | — | unbrauchbar, wie bekannt |
| Streifen x3 (heutige Klasse) | 0,622 | 0,611 | 0,633 | 0,644 | stabil |
| Streifen x6 | 0,497 | 0,486 | 0,491 | 0,468 | stabil |
| Streifen x8 | 0,410 | 0,419 | 0,424 | 0,437 | stabil |
| radial + 1 Homographie | 0,627 | 0,519 | 0,554 | 0,940 | **instabil** |
| fisheye (SoccerTrack) + 1 Homographie | 1,935 | Fit scheitert | 0,645 | Fit scheitert | **unbrauchbar** |
| radial + Streifen x3 | 0,462 | 0,388 | 0,430 | 0,585 | variabel |
| **radial + Streifen x6** | **0,386** | **0,399** | **0,403** | **0,414** | **bester stabiler Wert** |

Die Basiswerte reproduzieren die Vorsitzung (Streifen 3 dort 0,594, hier 0,611
bis 0,644; Streifen 8 dort 0,415, hier 0,410 bis 0,437). Die Messschleife ist
damit gegengeprüft.

**Warum das Fisheye-Modell scheitert.** `cv2.fisheye.calibrate` bekommt hier
5.940 koplanare Punkte aus einer einzigen Ansicht. Das ist schlecht gestellt.
Die Autoren fitten auf handgeklickte Feld-Landmarken, die das Bild anders
ausfüllen, und ihre Kette ist deshalb kein Gegenbeleg, sie ist nur nicht auf
Spieler-Fußpunkte übertragbar. Beleg für ihre Kette:
`AtomScott/SoccerTrack-v2`, `src/calibration/generate_calibration_mappings.py`,
Code MIT, Daten CC BY 4.0, am 2026-07-28 abgerufen.

**Das verwendete Verzeichnungsmodell** ist das Divisionsmodell (Fitzgibbon
2001), ein Parameter: `x_u = x_d / (1 + λ·r²)` mit auf die Bildmitte normiertem
r. Gefunden wurde λ = −0,772 auf der Fit-Hälfte.

**Grenzen.**

- Gefittet wird auf GSR-Paaren. Die gibt es in Nutzervideos nicht. Gemessen ist
  die **Decke der Modellklasse**, nicht der Produktweg.
- Der Split ist zufällig über Punkte, nicht über Frames. Punkte desselben
  Frames sind korreliert. Bei fester Kamera zählt die räumliche Abdeckung mehr
  als die zeitliche, unabhängig ist der Split trotzdem nicht.
- Der real gemessene Fehler der Pipeline von 13,47 m kommt **nicht** aus der
  Modellklasse, sondern aus der Korrespondenz-Gewinnung. `preflight._landmarken()`
  liefert genau 22 Landmarken, `_korrespondenzen` hält je Landmarke höchstens
  einen Bildpunkt, und im mittleren Felddrittel (x 35 bis 70 m) liegen davon
  exakt 2: (52,5, 0) und (52,5, 68). Die Untergrenze je Segment ist 6. Der
  mittlere Streifen kann sie per Konstruktion nie erreichen. Auch mit der
  32-Punkt-Topologie aus `roboflow/sports` (MIT) wären es nur 5.

---

## 3. Messung B: Decke der Pass-Heuristik bei perfekter Eingabe

**Aufbau ohne Detektor und ohne Tracking.** Die 370 aus BAS mal GSR
aufgelösten Ballkontakte sind je eine Besitz-Episode. Darauf läuft exakt die
Regel aus `vision_aggregation._pass_ereignisse`: aufeinanderfolgende Episoden
desselben Teams, Lücke bis `pass_max_dauer_s` (4,0 s), Weg ab
`pass_min_distanz_m` (5,0 m). Ground Truth sind die 186 pass-artigen
BAS-Labels (PASS 150, HIGH PASS 24, CROSS 12). DRIVE ist Ballführung und zählt
nicht.

Zwei Skalen: die annotierten GSR-Platzmeter, und dieselbe Wahrheit durch die
gemessene Fehlabbildung der heutigen Kalibrierung geschoben (x mal 1/1,531,
y mal 1/2,879, Regression aus dem Befund vom 2026-07-28).

| Skala | GT-Pässe | Regel feuert | Decke | Weg-Median | unter 5-m-Schwelle |
|---|---|---|---|---|---|
| wahr | 186 | 140 | **0,753** | 14,54 m | 6 von 152 |
| gestaucht (heute) | 186 | 110 | **0,591** | 7,13 m | 37 von 152 |

**Was daraus folgt.**

- Die Stauchung kostet 16 Prozentpunkte an der Decke. Der Produktivwert ist
  0,03. Die Kalibrierung erklärt also rund ein Sechstel der Lücke.
- Der Mechanismus aus dem 28.-Dokument stimmt, die Größenordnung nicht: durch
  die Stauchung fallen 31 zusätzliche Pässe unter die 5-m-Schwelle, nicht 97.
- **Die Regel selbst deckelt bei 0,753.** 34 der 186 annotierten Pässe enden
  beim Gegner, die Regel verlangt aber dasselbe Team. Sechs sind zu kurz, sechs
  überschreiten `pass_max_dauer_s`.
- **Der Rest der Lücke ist der Ball.** `erkenne_ereignisse` liefert eine leere
  Liste, sobald `_baelle_je_frame` leer ist. Pass- und Schusserkennung hängen
  vollständig an der Ballspur, und die steht bei `ball_abdeckung_anteil` 0,069
  und unbelegter Precision.

**Grenzen.** Hier ist je annotiertem Kontakt genau eine Episode gesetzt. In der
Pipeline entstehen Episoden aus durchgehender Ballverfolgung, es wären mehr und
andere. Die 0,753 sind die Decke dieser Regel auf dieser Episodenstruktur,
keine Simulation der Pipeline.

---

## 4. Korrekturen an `befunde-kalibrierung-out-of-sample-2026-07-28.md`

1. Abschnitt 6 dort sagt, die Skala erkläre Pass-Recall 0,03 und Schuss-Recall
   0,0 "ohne Rest". Gemessen erklärt sie 16 von rund 72 fehlenden Prozentpunkten.
   Der Satz ist zu streichen.
2. Abschnitt 8 dort empfiehlt als vierten Schritt die Streifenzahl von 3 auf 6.
   Das bleibt richtig, gewinnt aber deutlich, wenn eine radiale Entzerrung
   davorgesetzt wird (0,489 auf 0,401).

## 5. Weitere Korrektur, Messbasis

`befunde-cv-genauigkeit-2026-07-26.md` Abschnitt 2, Punkt 6 nennt "von 20
Videos haben 16 die Auflösung 4096x1080". Mit ffprobe über alle 20 Dateien
gemessen sind es **vier Formate**: 14 mal 4096x1080, 2 mal 4096x1084 (132877),
2 mal 3840x1504 (132831), 2 mal 3840x1906 (117092, das Referenzmaterial).

Daran hängt ein zweiter Fehler. Der Kommentar zu `vision.tracking.kachelung` in
`configs/domain.yaml` begründet 4x2 damit, eine 4x2-Kachel des
4096x1080-Materials liege bei Seitenverhältnis 1,01. Über `kachel_grenzen`
nachgerechnet liegt sie dort bei **1,725 und 1,916**. Die 1,01 gehört zu
3840x1906, also zum Referenzvideo. Für die 14 Dateien mit 4096x1080 ergibt
**8x2** Kacheln von 640x668 (Seitenverhältnis 0,958 und 1,150) und damit nahezu
native Spielergröße im Modelleingang, zum Preis von 16 statt 8 Vorwärtsläufen.
