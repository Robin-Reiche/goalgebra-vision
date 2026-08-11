# Befund: der Linien-Fit ist lokalisiert, er lebt vom Rauschen

Stand 2026-08-02. Fortsetzung von `befunde-kalibrierung-out-of-sample-2026-07-28.md`, Abschnitt 7 letzter Punkt („Die Ursache im Linien-Fit selbst ist nicht lokalisiert … Der Befund sagt, dass der Fit falsch ist, nicht warum") und Abschnitt 8 Schritt 1 („Den Linien-Fit gegen die GSR-Paare debuggen statt gegen sein eigenes Residuum").

Alle Zahlen sind in dieser Sitzung gemessen. Die Messkette liegt als `kalib_messung.py` und `kalib_decke.py` im Sitzungs-Scratchpad und ist über die genannten Funktionen reproduzierbar.

---

## 1. Kurzfassung

Die Korrespondenz-Gewinnung ist die Bruchstelle, und sie bricht nicht, weil die Linienerkennung schlecht ist, sondern **weil der Fit auf ihr Rauschen angewiesen ist**.

`fitte_homographie` registriert über Schnittpunkte gerader Linien, die auf kanonische Landmarken fallen. Auf einem Tages-Klipp liefert `_linien_segmente` 562 Segmente je Frame, überwiegend Mähstreifen, Baumreihe und Tribüne. Daraus entstehen 19.544 Schnittpunkte, von denen 22 nahe genug an einer Landmarke liegen. Ersetzt man die Linienerkennung durch eine, die tatsächlich Feldlinien findet (45 statt 562 Segmente, sichtbar auf der Seitenlinie), **scheitert derselbe Fit vollständig**: 25 zusammengefasste Segmente ergeben null brauchbare Schnittpunkte, `KalibrierungFehlt` bricht den Lauf ab.

Der Grund ist strukturell. Das Material ist ein aus zwei bis drei Kameras gestitchtes, tonnenverzeichnetes Panorama. Die Feldlinien sind darin Kurven, ihre erkannten Bruchstücke sind untereinander nahezu parallel, und Parallelen liefern keinen brauchbaren Schnittpunkt. Die Methode braucht sich kreuzende Geraden, das Bild hat keine.

Damit ist die Aussage des Projekts präzisierbar. Bisher: der Bruch liegt in der Abbildung von Pixel nach Meter. Belegt ab jetzt: die Homographie-Architektur trägt, ausschließlich die Registrierung bricht, und sie bricht an einer Methoden-Annahme (gerade Linien mit Schnittpunkten), die für gestitchte Panoramen nicht gilt.

---

## 2. Messbasis

- Metrische Messung: `117092_excerpt.mp4` (3840x1906, 18 min) gegen `117092_gsr_excerpt.json`, jeder 50. Frame, 11.880 Paare, Umrechnung `x_repo = x_gsr + 52,5` und `y_repo = 34,0 - y_gsr` wie im Befund vom 2026-07-28.
- Mechanismus-Messung: `klipp-gut-128058-tag.mp4` (4096x1080, 15 s, Tagesaufnahme, Venue 128058), Lauf `20260802T083820Z_eec350`, Artefakt `data/cv/<id>/calibration/kalibrierung.json`.
- Beide Venues sind nötig und keines reicht allein: das Nachtmaterial trägt als einziges Ground Truth, das Tagesmaterial als einziges klar erkennbare Linien.

---

## 3. Vorher-Wert reproduziert

Die Kette `sammle_linienpunkte` → `fitte_homographie` → `fitte_segmente` → `_projiziere` reproduziert den publizierten Stand exakt:

| Größe | Befund 2026-07-28 | diese Messung |
|---|---|---|
| In-Sample über 22 Korrespondenzen | 0,816 m | 0,8156 m |
| Out-of-Sample Median | 13,472 m | 13,471 m |
| p90 | 24,20 m | 24,21 m |
| p99 | 30,42 m | 30,44 m |
| Paare | 11.880 | 11.880 |
| Stauchung längs / quer | 1,531 / 2,879 | 1,531 / 2,878 |

Der Fit ist derselbe. Alles Folgende steht damit auf derselben Skala.

---

## 4. Die Decke, unabhängig nachgerechnet

Dieselbe dreistreifige Architektur, Korrespondenzen aus der GSR-Annotation statt aus erkannten Linien, getrennt nach Frames (gerade fitten, ungerade messen, je 5.940 Paare, kein Messpunkt am Fit beteiligt):

| | Linien-Fit (heute) | Registrierung an der Wahrheit |
|---|---|---|
| In-Sample Median | 0,816 m | 0,672 m |
| **Out-of-Sample Median** | **13,471 m** | **0,668 m** |
| p90 | 24,21 m | 2,15 m |
| p99 | 30,44 m | 4,60 m |
| Streifen mit eigenem Fit | 0 von 3 | **3 von 3** |

Das ist **keine neue Erkenntnis**, sondern eine unabhängige Reproduktion der 0,594 m aus Abschnitt 4 des Befunds vom 2026-07-28, mit einer anderen Trennung (nach Frames statt nach Hälften) und deshalb einem leicht anderen Wert.

Neu ist die letzte Zeile. Bei sauberer Registrierung bekommt **jeder** der drei Panorama-Streifen einen eigenen Fit, statt auf die globale Matrix zurückzufallen. Die Streifen-Architektur scheitert heute nicht an sich selbst, sondern daran, dass ihr die Belege fehlen.

Und die vorletzte Zeile ist die Diagnose: beim Linien-Fit klaffen In-Sample und Out-of-Sample um Faktor 16 auseinander, bei sauberer Registrierung liegen sie mit 0,672 und 0,668 praktisch aufeinander. Ein Fit, der auf seinen eigenen Punkten sechzehnmal besser ist als auf fremden, hat sich an 22 selbst ausgesuchte Punkte angepasst.

---

## 5. Wie der Fit degeneriert

Gemessen am Lauf `20260802T083820Z_eec350` (4096x1080).

Die gefittete Homographie invertiert und das kanonische 105x68-Feld zurück ins Bild projiziert:

| Feldpunkt | Modell sagt Bildzeile | im Bild tatsächlich |
|---|---|---|
| ferne Seitenlinie bei x = 52,5 m | −41 | sichtbar im oberen Bilddrittel |
| Feldmitte bei x = 52,5 m | 543 | — |
| nahe Seitenlinie bei x = 52,5 m | 1128 | die weiße Kurve deutlich darüber |

Feldecken im Bild: (−197, 1132), (4301, 1124), (4295, −50), (−198, −32) bei einem Bild von 4096x1080. Das Modell ist also nahezu das volle Bildrechteck.

Perspektive kommt praktisch nicht vor. Bild nach Meter gerechnet:

| Bildspalte | Bildzeile 200 | 400 | 690 |
|---|---|---|---|
| u = 2048 | x = 52,7 m | 52,7 m | 52,7 m |
| u = 400 | x = 14,1 m | 14,1 m | 14,1 m |

Die x-Koordinate hängt nicht von der Bildzeile ab. Formal ist die Matrix eine volle Homographie mit acht Freiheitsgraden, die perspektivischen Terme sind aber so klein, dass die Abbildung faktisch affin ist. Ein Spieler auf der nahen Seitenlinie, der 0 m tragen müsste, bekommt 25,5 m. Die 68 Meter Feldbreite quetschen sich in ein Band von rund 36 Metern, und deshalb liegen die Spieler in der 2D-Matchansicht auf einem Haufen.

Der Weg dorthin: `_ecken` (`preflight.py:195`) nimmt die vier diagonal äußersten Schnittpunkte der Punktwolke, und `_hypothese` (`kalibrierung.py:198`) erklärt sie zu den Feldecken. Liegen die äußersten Punkte im Rauschen an den Bildrändern statt auf dem Feld, ist die Hypothese „Bildrechteck ist Feldrechteck", und alle weiteren Korrespondenzen werden gegen genau diese falsche Hypothese eingesammelt.

---

## 6. Die Gegenprobe: sauberere Linien machen es nicht besser, sondern unmöglich

Drei Detektor-Entwürfe, gemessen auf je einem Frame beider Venues:

| Entwurf | Tag 128058, Frame 374 | Nacht 117092, Frame 8000 |
|---|---|---|
| heutige Kette (Canny auf Graubild) | 562 Segmente, überwiegend Mähstreifen | 90 Segmente |
| Top-Hat auf Helligkeit plus Komponenten-Filter | **45 Segmente, auf der Seitenlinie** | 8 Segmente, auf Flutlicht-Flecken |
| Ridge-Test plus Komponenten-Filter | 45 Segmente | Segmente auf weißen Trikots |
| Ridge-Test auf Zeit-Median-Platte | Segmente auf Tribüne und Hecke | 4 Segmente, auf Schlammrändern |

Der Top-Hat-Entwurf auf dem Tagesmaterial ist der klare Gewinner der Erkennung. Durch die echte Fit-Kette geschickt, über dieselben 24 Stichproben-Frames wie `sammle_linienpunkte`:

```
136 Segmente gepoolt -> 25 nach Zusammenfassen -> 0 Schnittpunkte
KalibrierungFehlt: fand nur 0 von 8 noetigen Korrespondenzen
```

Das ist der Kern dieses Befunds. Die saubere Eingabe **nimmt dem Fit die Grundlage**: 25 Segmente, die tatsächlich auf Feldlinien liegen, sind untereinander nahezu parallel (die Seitenlinie ist im Panorama eine Kurve, ihre Bruchstücke laufen fast gleich), und `_schnittpunkte` verwirft nahezu parallele Paare per Konstruktion (`preflight.py:176`, Nenner unter 0,2). Die 19.544 Schnittpunkte des Ist-Zustands entstehen nur, weil sich 562 verrauschte Segmente unter vielen Winkeln kreuzen.

Der Fit funktioniert heute nicht trotz des Rauschens, sondern durch es.

---

## 7. Nebenbefund: das Linien-Signal ist venue-abhängig

Im Nacht-Referenzvideo tragen die Feldlinien 5 bis 15 Helligkeitseinheiten Kontrast gegen ausgetretenen, schlammigen Rasen (Profile quer zur Mittellinie und zur nahen Seitenlinie, Frame 8000). Die hellsten dünnen Strukturen im Bild sind die weißen Trikots, nicht die Linien. Ein Zeit-Median über 24 Stichproben-Frames löscht die Spieler sauber weg, danach dominieren die Schlammränder.

Auf dem Tagesmaterial sind die Linien klar und mit einem geeigneten Detektor sicher zu finden.

Daraus folgt eine unangenehme Asymmetrie für jede weitere Arbeit: **das einzige Venue mit Ground Truth ist das mit dem schwächsten Linien-Signal.** Eine Verbesserung auf dem Tagesmaterial ließe sich zeigen, aber nicht messen.

---

## 8. Was daran noch hängt: der geometrische Ausschluss von Nicht-Spielern

Der Detektor kennt nur `person` und `sports ball` (`tracking.py:124`), die Team-Zuordnung ist k-Means mit k=2 über Torso-Farben (`tracking.py:738`). Schiedsrichter und Assistenten bekommen deshalb ein Team.

Über die Farbe ist das nicht zu trennen. Für den Assistenten an der Seitenlinie des Tages-Klipps (Track 0) gemessen: bei k von 2 bis 6 landet er stets in einer großen Gruppe, bei k=2 in einer mit 42 Prozent aller Detektionen, bei k=5 in einer mit 21 Prozent. Was die Farb-Ausreißer stattdessen finden, sind die Torhüter.

Über die Geometrie ist es zu trennen. Fußpunkte gegen eine aus dem Bild gefittete nahe Seitenlinie, Frame 374, alle 23 erkannten Personen:

| | Abstand zur Seitenlinie |
|---|---|
| Track 0, der Assistent | 17 px **außerhalb** |
| nächste Person danach | 129 px innerhalb |
| übrige 21 Personen | 154 bis 389 px innerhalb |

Er ist der einzige außerhalb, mit 147 px Abstand zum Nächsten. Diesen Test kann die Pipeline heute nicht führen, weil die Kalibrierung die nahe Seitenlinie 440 Bildzeilen zu tief verortet (Abschnitt 5). Eine tragfähige Registrierung löst damit zwei Beanstandungen auf einmal.

---

## 9. Was diese Zahlen nicht sind

- **Kein ausgelieferter Detektor.** Der Top-Hat-Entwurf ist eine Sonde, kein Patch. Er liegt im Scratchpad, die Pipeline ist unverändert. Ihn einzubauen würde die Kalibrierung nach Abschnitt 6 zum Scheitern bringen, nicht verbessern.
- **Keine Kausalität zwischen Format und Güte.** Die beiden Venues unterscheiden sich in Licht, Rasenzustand, Kameraabstand und Auflösung zugleich.
- **Ein Frame je Venue** trägt die Detektor-Vergleiche in Abschnitt 6 und den Seitenlinien-Test in Abschnitt 8. Die metrischen Zahlen der Abschnitte 3 und 4 stehen dagegen auf 11.880 Paaren.
- **Die 0,668 m sind eine Obergrenze**, gemessen mit Korrespondenzen aus der Annotation. Eine echte Registrierung hat keine Annotation, sie hat Linienpixel. Der Abstand zwischen beiden ist genau das offene Risiko.
- **Keine Aussage über die übrigen acht Venues.** Zwei weitere GSR-Halbzeiten liegen laut Befund vom 2026-07-28 lokal bereit, sie sind hier nicht gemessen.
- **Kein Auftrag.** Der Befund lokalisiert, er repariert nicht.

---

## 10. Was daraus folgt

1. **Abschnitt 8 Schritt 2 des Befunds vom 2026-07-28 ist überfällig.** Dort steht seit dem 28.07.: „ein In-Sample-Residuum darf keine Kalibrierung freigeben". Die App tut es weiterhin. Sie zeigt für den Lauf `20260802T083820Z_eec350` einen Reprojektionsfehler von 0,218 m gegen die Schwelle `reprojektionsfehler_max_meter: 2.0` und kennzeichnet die Kalibrierung damit als nicht degradiert, obwohl derselbe Fit-Typ out-of-sample bei 13,47 m liegt. Dieser Wert entscheidet über die Belastbarkeits-Kennzeichnung aller Meter-Kennzahlen.
2. **Eine bessere Linienerkennung ist kein Weg mehr.** Sie ist gemessen kein Teilschritt zur Lösung, sondern lässt die bestehende Kette abbrechen. Wer die Registrierung repariert, muss die Methode wechseln, nicht die Eingabe verbessern: Linsenentzerrung plus Anpassung des Feldmodells an die Linien-Maske statt an Schnittpunkte.
3. **Für den Showcase (Story 9.3) ist die manuelle Kalibrierung je Venue der kurze Weg.** Sechs bis acht Bildpunkte mit Meter-Koordinaten aus einer Konfigurationsdatei, ausdrücklich als manuell im Manifest gekennzeichnet. Sie ist gegen dieselben 11.880 Paare messbar und behauptet keine Automatik.
