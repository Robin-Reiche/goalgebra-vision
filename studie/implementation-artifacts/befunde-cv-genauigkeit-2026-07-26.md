# Befunde zur CV-Genauigkeit, Stand 2026-07-26

Beleg-Artefakt für den Correct Course zu Epic 8. Entstanden aus drei Untersuchungen nach Robins Sichtprüfung der Ergebnisansicht am 2026-07-25 (Analyse `20260725T164213Z_d6683c`, Klipp 15, 15 Sekunden): die UI listet rund 80 anonyme Track-Zeilen statt 22 Spielern, das 2D-Replay zeigt je Frame eine andere Spielerzahl.

Alle Zahlen sind entweder aus Repo-Artefakten gemessen oder aus benannten Arbeiten zitiert. Wo eine Zahl hergeleitet ist, steht das dabei.

---

## 1. Gemessene Ausgangslage

Aus `auswahl-gate-cv-modelle-kachel-4x2.json` (Kandidat b, 15.000 Frames, 10 Spielminuten, 23 GT-Tracks, SoccerTrack-GSR-Ground-Truth, RTX A2000 8GB):

| Größe | Gemessen | Referenz im Repo | Status |
|---|---|---|---|
| Detection Precision | 0,693 | Schwelle 0,60 | bestanden |
| Detection Recall | 0,658 | Schwelle 0,55 | bestanden |
| Boxen je Frame | 13,9 echt plus 6,2 falsch | 21,2 GT-Personen | 7,3 Spieler fehlen, 6,2 Phantome |
| track_abdeckung | 0,076 | `qualitaet.track_abdeckung_min: 0.85` | verfehlt |
| ID-Wechsel je Spieler je 10 min | 273,6 (6.292 gesamt) | berichtete Zielmarke 1,5 | verfehlt |
| Ball Precision | 0,0 (0 Treffer, 4.486 Falsch-Positive) | keine | keine GT-Ballspur im Segment |
| Laufzeit | 0,2436 s/Frame | keine | 9,1 h für 90 Minuten |
| Reprojektionsfehler | 0,82 bis 1,07 m | Schwelle 2,0 m | hält |

Aus dem Nutzer-Lauf `20260725T164213Z_d6683c` (374 Frames): 81 Tracks für rund 22 Spieler, Median-Track-Länge 40 Frames, `track_abdeckung_gesamt` 0,18, `ball_abdeckung_anteil` 0,069, `pass_recall` 0,03, `schuss_recall` 0,0.

**Ableitung:** Bei 273,6 ID-Wechseln je Spieler je 10 Minuten lebt eine Identität im Mittel rund 2,2 Sekunden. Hochgerechnet auf 90 Minuten sind das rund 2.460 Fragmente je Spieler und rund 56.600 über die Mannschaft. Der Eckball ist damit nicht die Ausnahme in einem sonst stabilen Lauf, sondern nur die Stelle, an der die durchgehende Instabilität sichtbar wird.

---

## 2. Befunde aus der Prüfung des eigenen Codes

1. **Die Kalibrierung ist die einzige Komponente, die hält.** Reprojektionsfehler 0,82 bis 1,07 m gegen Schwelle 2,0. Manuelles Klicken der Feldlinien durch den Nutzer würde die dreistreifige stückweise Homographie ausschalten, die heute den Stitch-Fehler des Panoramas auffängt, und das Ergebnis dadurch verschlechtern.

2. **OC-SORT verwirft ein bezahltes Konfidenzband.** Detektionen unter 0,60 werden vor der Assoziation verworfen, obwohl der Detektor ab `detektion_min_konfidenz: 0.50` liefert. Das Band 0,50 bis 0,60 wird gerechnet und weggeworfen. ByteTrack und BoTSORT nutzen es in einer zweiten Stufe.

3. **Der Ball ist unvermessen, nicht schlecht vermessen.** Das Referenzsegment trägt keine GT-Ballspur (`gt_tracks: 0`), gleichzeitig entstehen 4.486 Falsch-Positive. Die 6,9 Prozent Ballabdeckung im Nutzer-Lauf sind mit hoher Wahrscheinlichkeit ein ortsfester Fehlfund. Ballbesitz, Pässe und Schüsse stehen damit auf Rauschen.

4. **Es existiert ein billiger Messweg.** `_teams` und `_tracke` rechnen ausschließlich auf `detektionen.parquet`. Ein Wiedereinstieg ab der Phase Team-Zuordnung überspringt die teure Detektion und macht Experimente zu Messungen statt zu Wetten.

5. **Der einzige nachweislich frame-unabhängige manuelle Prior ist die Team-Farbe.** Trikotfarbe bewegt sich nicht, ein gesetzter Farb-Seed wirkt über den ganzen Lauf. Jeder identitätsbezogene Prior verfällt mit der Track-Lebensdauer von rund 2,2 Sekunden.

6. **Die Messbasis passt nicht zum Material.** Von 20 Videos in `files/` haben 14 die Auflösung 4096x1080, gemessen wurde ausschließlich auf 3840x1906. Das Material trägt vier Formate, nicht zwei: 14x 4096x1080, 2x 4096x1084, 2x 3840x1504, 2x 3840x1906 (ffprobe über alle 20 Dateien, 2026-07-29). Auf den 14 Dateien ergibt die aktive 4x2-Kachelung Kacheln im Seitenverhältnis 1,725 bis 1,916, die auf den quadratischen Modelleingang gequetscht werden. Der dokumentierte Recall-Gewinn von 0,609 auf 0,658 gilt für die Geometrie, in der 4x2 zufällig fast quadratisch ist.

7. **Story 8.5 bindet Korrekturen an `lauf_utc` und verwirft sie beim Neulauf.** Jede Pipeline-Verbesserung löscht rückwirkend jede Minute Nutzer-Klickarbeit. Das ist technisch richtig und schließt Klick-Features aus, solange die Pipeline nicht stabil ist.

---

## 3. Befunde zur Machbarkeit interaktiver Korrektur

Anlass: Vorschlag, dem Nutzer Unsicherheits-Intervalle anzuzeigen, Korrekturen zu erlauben und diese über die folgenden Frames zu propagieren.

**Die Modelle existieren und sind lizenzsauber.** Auf der RTX A2000 8GB selbst gemessen:

| Modell | Lizenz Code und Gewichte | 1 Objekt | 23 Objekte |
|---|---|---|---|
| SAM 2.1 base-plus | Apache-2.0 | 0,30 s/Frame | 2,04 s/Frame |
| EdgeTAM | Apache-2.0, braucht `timm` | 0,11 s/Frame | 0,83 s/Frame |

VRAM ist nirgends der Engpass (184 bis 1.257 MiB). Zeit ist es: 23 Objekte über 90 Minuten sind 31 bis 77 Stunden gegen die heutigen 9,1 Stunden. Beide Modelle stauchen jeden Frame fest auf 1024x1024 quadratisch, das 4096x1080-Panorama also 4:1. SAM 2 verarbeitet Objekte ohne Kommunikation untereinander, zwei Spieler können dieselbe Maske erhalten (Paper Appendix C). Eine Fußball-Messung berichtet 100 Prozent Erfolg bei leichter Verdeckung und 8,66 Prozent bei Verdeckung über 15 Frames.

**Aufwandsrechnung Korrektur-Editor:** 56.600 Nahtstellen je Spiel, selbst mit 90 Prozent Automatik bleiben 5.660 Fragen, bei 10 bis 20 Sekunden je Frage 16 bis 31 Stunden. Vollständige Handannotation im Teamsport liegt bei 15,7 Stunden je Spiel. Der Editor unterbietet Handarbeit nicht.

**Erwartungs-Anker gegen "100 Prozent genau":** SoccerNet Game State Reconstruction, Sieger 2024 GS-HOTA 63,81, Sieger 2025 63,90. Auf fester 4K-Weitwinkelkamera über das ganze Feld (Spiideo SynLoc 2026) erreicht der Sieger 81,91 Prozent fehlerfreie Frames, reine Detektion ohne Identität. FIFA-Studie zu drei kommerziellen Broadcast-Anbietern: Gesamtlaufdistanz minus 21,8 bis plus 24,3 Prozent. TRACAB Gen5 mit 16 Kameras erreicht 0,08 m RMSE, hat Verdeckungssituationen wie Ecken aber ausdrücklich nicht getestet.

---

## 4. Befunde aus der Literatur

Systematische Recherche über sechs Themenfelder, beste Treffer im Volltext geprüft.

### 4.1 Blinde Flecken, die das Projekt bisher nicht betrachtet hat

**Selbst-Etikettierung des Detektors ohne jede Annotation.** *Self-Supervised Small Soccer Player Detection and Tracking* (arXiv:2011.10336, MMSports 2020, Code MIT). Generischen COCO-Detektor bei hoher Konfidenz über unannotiertes Material laufen lassen, Falsch-Positive mit Rasenmaske und Linienerkennung verwerfen, verpasste kleine Spieler per Blob-Detektion in den Rasenkonturen nachtragen, Detektor auf diesen Pseudo-Labels nachtrainieren, mit aggressiver Skalen-Augmentation. AP50 auf dem Datensatz mit den kleinsten Spielern 82,2 auf 92,0. Der Label-Filter ist genau die Komponente, die bei uns bereits im Kalibrierpfad steht. Die veröffentlichten Gewichte sind auf SoccerNet trainiert und damit nicht nutzbar, das Rezept ist es. Realistische Erwartung: Recall von 0,658 in Richtung 0,80 bis 0,85, nicht Verdopplung.

**Physikalischer Ausreißerfilter vor der Aggregation.** Aus *MIDAS* (arXiv:2408.10878, ECML-PKDD 2025), Abschnitt 5.1: Geschwindigkeiten über 12 m/s und Beschleunigungen über 8 m/s² verwerfen, linear ersetzen, Savitzky-Golay auf das Geschwindigkeitssignal, dann erst Distanz summieren und Sprints zählen. Ohne den Filter überschätzen vergleichbare Verfahren die Sprintzahl um 26,29 bis 53,62 Prozent. Bei 273,6 ID-Wechseln fällt jeder Identitätssprung als Positionssprung in dieselbe Aggregation. Rund 15 Zeilen mit scipy.

**Assoziation in Meter-Platzkoordinaten mit Kardinalitätsgrenze.** *Basketball-SORT* (arXiv:2406.19655, MTAP 2024). Box-Fußpunkt durch die vorhandene Homographie projizieren, Kalman-Zustand in Metern führen, Kostenmatrix als euklidische Distanz mit physikalischem Gate, dazu harte Obergrenze gleichzeitig aktiver Tracks. Laut Ablation Tabelle 2 bringt die Projektion allein HOTA 61,96 gegen 59,70, die halbierten ID-Wechsel (20,1 auf 8,6) kommen allein aus der Kardinalitätsgrenze und kosten FN (239,6 auf 491,2 je Clip). FP fällt um 79 Prozent. Kein Code veröffentlicht, Mechanismus vollständig in Abschnitt 3.1 und 3.2. Gate bei uns physikalisch ableitbar: 10 m/s bei 25 fps sind 0,4 m je Frame plus Reprojektionsfehler, also rund 1,5 bis 2 m.

**WASB-Balldetektion auf den vorhandenen Kacheln.** *Widely Applicable Strong Baseline for Sports Ball Detection and Tracking* (arXiv:2311.05237, BMVC 2023, Code MIT, Copyright NTT Communications). Drei aufeinanderfolgende Frames rein, Heatmap raus, hochauflösende Merkmalsextraktion ohne frühes Downsampling. Auf ISSIA-CNR F1 88,3 gegen TrackNetV2 86,6. WASB skaliert fest auf 288x512, das volle Panorama ergäbe einen Ball unter 1,2 Pixeln, die bestehenden Kacheln ergeben 2,5 bis 5 Pixel und damit den Maßstab, auf dem trainiert wurde. Offener Punkt: die Soccer-Gewichte sind auf ISSIA-CNR trainiert, für diesen Datensatz ist keine Lizenz veröffentlicht. Laufzeit ohne Ballabtastung 12 bis 19 Stunden zusätzlich, mit 5-fps-Abtastung tragbar.

**Feldwölbung als Fehlerachse.** *ESC: Evolutionary Stitched Camera Calibration in the Wild* (arXiv:2404.12694, 2024). Einzige gefundene Arbeit auf unserem Setting: feste Weitwinkelkameras, echte Plätze, gestitchte Ansicht, 3840x2160. Kernpunkt: ein Fußballplatz ist zur Entwässerung in der Mitte erhöht. Unsere dreistreifige Homographie läuft über die Feldlänge und erfasst die Wölbung über die Feldbreite strukturell nicht. Prüfbar in einer Stunde durch Auftragen des Reprojektionsfehlers nach Entfernung vom Kamerastandort. Kein Code veröffentlicht.

### 4.2 Widerlegte Annahmen

**Mannschafts-Kennzahlen sind nicht robust gegen fehlende Spieler.** *Training-Free Off-Screen Player Imputation* (arXiv:2607.11548, MIT) misst bei 32 Prozent Ausfall, wir haben 34: Team-Control-Anteil verzerrt um 11,1 bis 13,4 Prozentpunkte, Pitch-Control in der verdeckten Zone um 25,1 bis 26,9 Punkte. Detektionsausfälle sind räumlich strukturiert und mitteln sich nicht heraus. Verschärfend sind die trainer-validierten Kennzahlen (doi 10.1177/17479541241238991) Extremwert-Statistiken wie Mannschaftslänge, und Extremwerte brechen schneller als Mittelwerte. Formationserkennung entfällt: der Survey doi 10.3389/fspor.2024.1512386 nennt als offene Schwäche des Feldes, dass die Verfahren zehn Feldspieler fest annehmen.

**Ballbesitz braucht keine Balldetektion.** *PathCRF* (arXiv:2602.12080, KDD 2026, MPL-2.0) erreicht 92,40 Prozent teamweise Ballbesitz-Klassifikation je Frame ohne Balldetektion. *Predicting the in-game status in soccer with machine learning* (doi 10.1038/s41598-022-19948-1) erreicht 92 Prozent Frame-Genauigkeit aus reinen Spielerpositionen mit vier scikit-learn-Klassifikatoren und nennt Amateurfußball ohne Ballposition ausdrücklich als Zielfall. *BallRadar* (arXiv:2306.08206) schätzt die Ballposition auf 3,66 m ohne Ballbeobachtung. Alle drei setzen 22 identifizierte, team-zugeordnete Bahnen voraus und messen auf Profi-Tracking, nicht auf CV-Trajektorien.

**Offline-Stitching ist nicht der beste Hebel gegen ID-Wechsel.** *GTA: Global Tracklet Association* (arXiv:2411.08216, MIT) berichtet auf SoccerNet minus 58 Prozent ID-Wechsel, misst laut Abschnitt 4.2 aber mit Oracle Detection.

**Appearance-Re-ID ist bei fester Vollfeld-Kamera fast wirkungslos.** *Towards long-term player tracking with graph hierarchies and domain-specific features* (arXiv:2502.21242, 2025), Tabelle 3: bei stationärer Kamera aufs ganze Feld trifft FastReID die Identität über 100 Frames zu 25,5 Prozent, nach Feinjustierung auf genau diesem Material zu 26,8. Bei Broadcast 35,7 auf 72,2. Feinjustierung bringt in unserer Kamerageometrie 1,3 Punkte, bei Broadcast 36,5. Das entwertet GTA, SUSHI, Deep-EIoU und CAMELTrack für unser Setting, da alle appearance-getrieben sind.

**Die 273,6 ID-Wechsel sind überwiegend ein Detektor-Symptom.** *Self-Supervised Small Soccer Player Detection and Tracking* (2020), Tabelle 6: ein simpler IoU-plus-Embedding-Tracker erreicht auf Ground-Truth-Boxen MOTA 99,9 bis 100,0 und IDF1 95,0 bis 99,3. Bei perfekten Boxen ist die Assoziation im Fußball gelöst.

### 4.3 Was die Literatur nicht löst

- **Kein geprüftes Verfahren hat einen Messpunkt bei unserem Recall.** Alle messen bei 0,95 bis 0,99 oder mit Oracle-Boxen. Jede übertragene Prozentzahl ist eine Extrapolation.
- **Falsch-Positive kommen in der Imputations- und Aggregationsliteratur nicht vor.** Jede beobachtete Position gilt als wahr. Unsere 6,2 Phantome je Frame wären dort stimmberechtigt.
- **Fragmentierung ist eine eigene Fehlerklasse ohne Namen, Benchmark oder Metrik.** Die Imputationsliteratur behandelt "Lücke in einer identifizierten Zeitreihe", wir haben "Fragment ohne Zuordnung".
- **Kein Verfahren senkt unsere Laufzeit.** Alles kommt oben drauf. Einzige belegbare Hoffnung ist ein Nebenprodukt: skalenrobustes Training könnte die 4x2-Kachelung teilweise überflüssig machen und acht Vorwärtsdurchläufe je Frame auf zwei drücken. Das ist eine Hypothese, keine gemessene Zahl.
- **Rückennummern bei 6 bis 16 Pixel Ziffernhöhe bleiben ausgeschlossen.**
- **Es gibt keinen Benchmark für Amateurfußball.** Sämtliche Trainingsdaten in allen sechs Feldern sind Profi-Tracking.
- **Die Zielmarke 1,5 ID-Wechsel je Spieler je 10 Minuten wird von keiner gesichteten Arbeit erreicht.** Bester Wert für ein vergleichbares Setting sind hochgerechnet 15 bis 45 (arXiv:2204.04049, Rugby Sevens, bewegte Kamera, sieben Spieler je Team).

---

## 5. Betroffene eingefrorene Verträge

1. **Story 8.2, Modellwahl nach AR-21.** Ein auf eigenem Material nachtrainierter Detektor ist ein anderes Modell, keine Parameteränderung.
2. **AR-15 und NFR-7, Manifest-Vertrag.** Jedes Modell-Artefakt braucht Lizenz und Trainingsdaten-Herkunft, ein Test bricht bei fehlender Referenz. Für selbst nachtrainierte Gewichte auf Nutzer-eigenem Material existiert dieser Eintragstyp noch nicht.
3. **Berichtete Kennzahl `id_wechsel_pro_spieler_10min: 1.5` in `configs/domain.yaml`.** Von keiner gesichteten Arbeit erreicht.
4. **Berichtete Kennzahl `track_abdeckung: 0.9`.** Bei Recall 0,658 strukturell unerreichbar, auch bei perfekter Assoziation.
5. **Story 8.3B, Sprint-Zählung.** Der Ausreißerfilter senkt sichtbar die Sprintzahlen.
6. **Story 8.4, Ergebnisansicht.** Die Ballspur zeigt bei Ball-Precision 0,0 eine erfundene Bahn.
7. **`deferred-work.md`**, Einträge zu Fine-Tuning, Entzerrung und Neubewertung der Detektionsböden. Bereits im Correct Course vom 2026-07-22 freigegeben, jetzt konkretisierbar.

---

## 6. Vorgeschlagene Richtung

Reihenfolge nach Nutzen je Aufwand, mit hartem Gate nach Schritt 1.

**Schritt 0, rund ein Tag.** Physikalischer Ausreißerfilter in die Aggregation. Dazu drei Messungen ohne Produktcode: Verteilung der ununterbrochenen Fragmentlängen je Spieler, Reprojektionsfehler aufgetragen nach Entfernung vom Kamerastandort, Team-Zuordnung gegen die GSR-Team- und Rollen-Annotation (nie gemessen, obwohl jede Mannschaftskennzahl daran hängt).

**Schritt 1, zwei bis vier Tage.** Selbst-Etikettierung und Nachtraining von D-FINE auf dem eigenen Material. Gate, gemessen mit unverändertem Tracker: Recall über 0,80 und Precision über 0,85. Wird das verfehlt, ist alles Weitere nicht messbar.

**Schritt 2, ein bis zwei Tage, erst nach bestandenem Gate.** Metrische Assoziation plus rollierender Slot-Deckel. In dieser Reihenfolge, weil der Deckel FN kostet.

**Schritt 3, ein Tag, unabhängig.** WASB auf den bestehenden Kacheln mit 5-fps-Ballabtastung. Bis dahin Ballspur, Ballbesitz, Pässe und Schüsse über den Absence-Vertrag verweigern statt anzeigen.

**Schritt 4, Produktentscheidung.** Mannschafts-Kennzahlen erst nach einem Bias-Test mit der eigenen Ausfallmaske.

**Nicht verfolgen:** allgemeiner Korrektur-Editor, SAM 2 oder EdgeTAM als Tracking-Rückgrat, manuelles Klicken der Feldlinien, Rückennummern, Offline-Stitching als eigener Bauschritt, appearance-basiertes Re-ID.

**Produktversprechen:** Navigation und Mannschaftsebene zusagen, Einzelspieler-Physik nur mit ausgewiesener Unsicherheit oder gar nicht.
