# Befund: die Kalibrierung hält nicht, sie war nur nie unabhängig geprüft

Stand 2026-07-28. Untersuchung nach der Frage "was holt man aus diesem Material heraus". Alle Zahlen sind in dieser Sitzung gemessen, die Skripte liegen im Sitzungs-Scratchpad und sind über die genannten Funktionen reproduzierbar.

---

## 1. Kurzfassung

Der berichtete Reprojektionsfehler von 0,816 m ist ein **In-Sample-Residuum über 22 Korrespondenzen, die die Homographie selbst gefittet haben**. Gegen 11.880 unabhängige Punkte aus der GSR-Annotation gemessen liegt derselbe Fit bei **13,47 m Median**. Die Projektion staucht das Feld: längs um Faktor 1,53, quer um Faktor 2,88.

Dieselbe dreistreifige Architektur, aber auf GSR-Paaren statt auf erkannten Linien gefittet, erreicht **0,594 m Median out-of-sample**. Das Modell ist also richtig, der Fit ist falsch.

Damit ist der Satz "Die Kalibrierung ist die einzige Komponente, die hält" aus `befunde-cv-genauigkeit-2026-07-26.md` Abschnitt 2 widerlegt.

---

## 2. Messaufbau

Verglichen werden zwei Quellen für dieselbe Größe, die Position eines Spielers auf dem Platz in Metern.

- **Unsere Seite:** Fußpunkt der GSR-Box nach `auswahl_gate._fusspunkt` (Boxmitte unten), projiziert mit `kalibrierung._projiziere(..., klemmen=False)`. Die Kalibrierung entsteht über genau die Kette des Voll-Laufs: `sammle_linienpunkte` auf dem Referenzvideo, dann `fitte_homographie`, dann `fitte_segmente`. Der In-Sample-Fehler dieses Fits ist **0,816 m** und reproduziert damit exakt den Wert aus `messbasis-reprojektion-nach-entfernung.md`, die Kalibrierung ist also dieselbe, die die Pipeline benutzt.
- **Referenz:** das Feld `bbox_pitch.x_bottom_middle` und `y_bottom_middle` der GSR-Annotation, die Platzkoordinate desselben Spielers in Metern.
- **Stichprobe:** jeder 50. Frame des Referenz-Auszugs, alle annotierten Personen, 11.880 Paare. Kein einziges davon ist am Fit beteiligt.

Die GSR rechnet feldzentriert, das Repo mit Ursprung unten links. Die Umrechnung wurde nicht angenommen, sondern aus allen vier Vorzeichen-Kombinationen die beste gewählt, sie lautet `x_repo = x_gsr + 52,5` und `y_repo = 34,0 - y_gsr`.

Die GSR-Konvention ist dreifach belegt: x spannt −55,7 bis 53,6 (Feldlänge 105 m), y spannt −32,6 bis 34,7 (Feldbreite 68 m), und die Torhüter liegen im 5er- und 95er-Perzentil bei x = ∓49,3, also an beiden Torlinien.

---

## 3. Ergebnis

| Messung | Fehler Median | p90 | p99 | n |
|---|---|---|---|---|
| In-Sample, eigener Linien-Fit | 0,816 m (Mittel) | — | — | 22 |
| **Out-of-Sample gegen GSR** | **13,472 m** | 24,20 m | 30,42 m | 11.880 |

Der Fehler ist nicht zufällig, er ist systematisch. Eine Regression `soll = a · ist + b` je Achse liefert:

| Achse | Faktor a | Versatz b | richtig wäre |
|---|---|---|---|
| x (Feldlänge) | 1,531 | −34,5 m | 1,000 |
| y (Feldbreite) | 2,879 | −89,6 m | 1,000 |

Die projizierten Spieler belegen einen Streifen von x 20,5 bis 96,4 m und **y 26,1 bis 49,4 m**. Tatsächlich bespielen sie 0 bis 105 m und 0 bis 68 m. Quer zum Feld wird ein 68-m-Platz auf 23 m zusammengezogen.

Da `kalibrierung.projiziere` zusätzlich auf `[0, 105] × [0, 68]` klemmt, ist das im 2D-Replay direkt sichtbar: alle Spieler stehen in einem schmalen Band in der Feldmitte. Das ist ohne Werkzeug in zehn Sekunden nachprüfbar.

---

## 4. Gegenprobe: liegt es am Modell oder am Fit?

Dieselbe Streifen-Architektur, aber die Homographien auf den GSR-Paaren gefittet (`cv2.findHomography` mit RANSAC, Toleranz 1,0), Hälfte fitten und andere Hälfte messen:

| Streifen | In-Sample Median | Out-of-Sample Median | p90 | p99 |
|---|---|---|---|---|
| 1 | 2,402 m | 2,386 m | 18,72 m | 33,72 m |
| 2 | 0,861 m | 0,853 m | 4,86 m | 15,42 m |
| **3 (unsere Zahl)** | 0,606 m | **0,594 m** | 2,16 m | 5,17 m |
| 4 | 0,588 m | 0,579 m | 1,68 m | 4,51 m |
| 6 | 0,473 m | 0,471 m | 1,09 m | 2,11 m |
| 8 | 0,416 m | 0,415 m | 0,92 m | 1,50 m |

Zwei Aussagen stehen darin.

1. **Das Modell trägt.** Mit denselben drei Streifen sind 0,594 m out-of-sample erreichbar, also das 23-fache der heutigen Güte. Die dreistreifige stückweise Homographie ist die richtige Antwort auf den Stitch-Fehler, ein einzelner globaler Fit fällt erwartungsgemäß auf 2,39 m mit p90 18,7 m ab.
2. **Mehr Streifen helfen weiter.** Von 3 auf 6 fällt der Median um ein Viertel und p90 halbiert sich. Der Gewinn liegt fast vollständig in den Ausreißern, was zum Stitch aus zwei bis drei Teilkameras passt.

---

## 5. Warum es niemand gemerkt hat

Der Qualitätsvertrag prüft `reprojektionsfehler_max_meter: 2.0` gegen genau die 0,816 m, die der Fit auf seinen eigenen 22 Punkten erreicht. Ein In-Sample-Residuum kann beliebig klein sein, ohne dass die Abbildung stimmt, und wird bei 22 Punkten und einer stückweisen Abbildung mit drei Homographien fast zwangsläufig klein. Das Gate misst die Passung des Fits und nicht die Genauigkeit der Projektion, und es gibt im Repo keine zweite Messung, die den Unterschied aufdecken könnte.

Der Befund vom 2026-07-26 hat den Vorbehalt korrekt notiert ("Er beschreibt die Passung des Fits, nicht die Genauigkeit auf ungesehenen Punkten, und ist damit die optimistische Seite"), die Tabelle in Abschnitt 1 desselben Dokuments führt die Kalibrierung aber trotzdem als "hält".

---

## 6. Was daran hängt

Alle Meter- und Sekunden-Kennzahlen der Aggregation stehen auf dieser Projektion. Gemessene Strecken sind längs um Faktor 0,65 und quer um Faktor 0,35 zu klein. Umgekehrt gelesen bedeuten die eingefrorenen Schwellen aus `vision.aggregation` real:

| Schwelle | konfiguriert | entspricht real |
|---|---|---|
| `pass_min_distanz_m` | 5,0 m | 7,7 bis 14,4 m |
| `schuss_min_geschwindigkeit_m_s` | 12,0 m/s | 18,4 bis 34,5 m/s |
| `ballbesitz_max_abstand_m` | 3,0 m | 4,6 bis 8,6 m |
| `max_geschwindigkeit_m_s` (Ausreißerfilter) | 12,0 m/s | 18,4 bis 34,5 m/s |
| `sprint_min_geschwindigkeit_m_s` | 5,5 m/s | 8,4 bis 15,8 m/s |

Das erklärt einen Teil zweier bisher dem Ball zugeschriebener Befunde:

- **Pass-Recall 0,03 bei Präzision 1,000** (`heuristik-gate-cv.md`, 3 von 100). Ein realer Pass über 8 m misst rund 4 m und fällt unter `pass_min_distanz_m: 5.0`. Was übrig bleibt, sind die wenigen sehr langen Bälle, und die sind dann auch richtig, daher die Präzision von 1,000.
- **Schuss-Recall 0,000** (0 von 8). Ein Schuss müsste real über 18 m/s liegen, um die Schwelle zu reißen. Amateurschüsse liegen typisch darunter.

**Nachtrag 2026-07-29:** Das "ohne Rest" ist gemessen falsch und ist oben
gestrichen. Bei wahren GSR-Platzmetern feuert die Pass-Regel auf 140 von 186
pass-artigen BAS-Labels (Decke 0,753), durch die gemessene Stauchung geschoben
auf 110 (0,591), der Produktivwert ist 0,03. Die Stauchung drückt 31
zusätzliche Pässe unter `pass_min_distanz_m: 5.0`, nicht 97. Die Kalibrierung
erklärt damit rund ein Sechstel der Lücke, der Rest ist die Ballauswahl. Beleg:
`befunde-kalibrier-modellklasse-und-pass-decke-2026-07-29.md` und
`befund-ball-kandidaten-recall-2026-07-29.md`.

Betroffen sind außerdem Laufdistanz, Sprintzahl, Ballbesitzdauer, Mannschaftslänge und jede Heatmap, also die Substanz des Hauptfeatures.

---

## 6b. Ursachensuche: was gefunden ist und was nicht

**Gefunden: die dreistreifige Homographie ist in Wahrheit eine globale.** `fitte_segmente` nimmt die eigene Streifen-Matrix nur, wenn der Streifen mindestens `min_korrespondenzen_je_segment: 6` Belege hat und der Streifen-Fit auf ihnen nicht schlechter ist als die globale Matrix. Gemessen auf dem Referenzvideo:

| Streifen | Bild-x | Korrespondenzen | benutzte Quelle |
|---|---|---|---|
| 0 | −174 bis 1227 | 10 | **global** |
| 1 | 1227 bis 2628 | **2** | **global** |
| 2 | 2628 bis 4029 | 10 | segment |

Zwei von drei Streifen fallen auf die globale Matrix zurück, darunter der mittlere, in dem der größte Teil des Spiels stattfindet. Der mittlere Streifen hat 2 Belege gegen eine Untergrenze von 6, er kann gar nicht eigenständig fitten. Die Komponente, die laut Befund vom 2026-07-26 "den Stitch-Fehler des Panoramas auffängt", fängt ihn auf zwei Dritteln des Bildes nicht auf.

**Und eine globale Homographie kann dieses Bild nicht abbilden.** Selbst auf 5.940 guten GSR-Paaren gefittet erreicht ein einzelner globaler Fit nur 2,39 m Median bei p90 18,7 m, und RANSAC hält nur 2.022 von 5.940 Punkten für Inlier. Das gestitchte Panorama ist keine Ebene-zu-Ebene-Perspektive. Genau deshalb hilft jeder weitere Streifen weiter, von 3 auf 6 fällt p90 von 2,16 m auf 1,09 m.

**Nicht gefunden: der Fehler in der Korrespondenz-Gewinnung.** Eine naheliegende Hypothese wurde geprüft und ist widerlegt. `sammle_linienpunkte` liefert 7.072 Schnittpunkte, davon liegen 801 außerhalb des Bildes, und die 22 tragenden Korrespondenzen spannen Bild-y −78 bis 1821 bei einer Bildhöhe von 1906. Der Verdacht war, dass extrapolierte Schnittpunkte außerhalb des Bildes den Fit verziehen. Filtert man sie vor dem Fit weg, wird das Ergebnis nicht besser, sondern minimal schlechter (15,23 m statt 13,47 m out-of-sample). Die Ursache liegt also nicht dort.

Wer hier weitersucht, hat es ab jetzt leichter: jeder Kandidat lässt sich in Sekunden gegen 11.880 GSR-Punkte bewerten, statt gegen sein eigenes Residuum.

## 7. Grenzen dieses Befunds

- `bbox_pitch` ist selbst eine Rechnung der Datensatz-Autoren und keine Vermessung. Als Referenz taugt es, weil es unabhängig von unserer Pipeline entsteht, die Feldmaße reproduziert und die Torhüter an die Torlinien legt. Ein Restfehler der Referenz ist nicht ausgeschlossen und ginge in die 0,594 m ein.
- Der GSR-basierte Fit ist kein Produktweg. Nutzervideos tragen keine Annotation, der Linien-Fit muss also weiterhin funktionieren. Der Wert der GSR-Paare liegt darin, dass es ab jetzt einen belegten Sollwert gibt, gegen den ein Linien-Fit gemessen werden kann.
- Gemessen wurde auf einer Partie. Ob der Linien-Fit auf den anderen neun Partien ähnlich danebenliegt, ist offen, und zwei weitere GSR-Halbzeiten liegen dafür lokal bereit.
- Die Ursache im Linien-Fit selbst ist nicht lokalisiert. Kandidaten sind die Zuordnung der Schnittpunkte zu den Landmarken in `_korrespondenzen`, die Hypothesen-Auswahl in `fitte_homographie` und die Streifen-Grenzen. Der Befund sagt, dass der Fit falsch ist, nicht warum.

---

## 8. Nächste Schritte

1. Den Linien-Fit gegen die GSR-Paare debuggen statt gegen sein eigenes Residuum. Der Sollwert steht jetzt fest.
2. Das Qualitäts-Gate umstellen: ein In-Sample-Residuum darf keine Kalibrierung freigeben. Wo GSR vorliegt, out-of-sample messen, sonst mindestens Kreuzvalidierung über zurückgehaltene Korrespondenzen.
3. Erst nach einer belegten Kalibrierung die Schwellen der Aggregation neu bewerten. Sie sind heute nicht falsch gewählt, sie stehen auf einer falschen Skala.
4. Die Streifenzahl von 3 auf 6 prüfen, sobald der Fit trägt. Der Gewinn liegt bei p90 und p99, also genau bei den Ausreißern.
