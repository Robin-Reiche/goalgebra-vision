# Befund: das Overlay trägt, aber nur mit Lücken-Überbrückung

Stand 2026-07-29. Beantwortet die Frage, ob Feature B (Overlay-Video) angesichts
der gemessenen Detektionsgüte sinnvoll baubar ist. Gemessen auf dem einzigen
echten CV-Lauf, `/home/robinreiche/squadvector-data/cv/20260725T164213Z_d6683c`,
15 s, 375 Frames, 3840x1906. Reproduzierbar über `overlay_flackern.py`.

---

## 1. Kurzfassung

**Ja, das Overlay ist baubar, und die Detektionsqualität ist nicht das Problem.**
Wo eine Box gezeichnet wird, sitzt sie genau auf einem Spieler. Das Problem ist
die **zeitliche Stabilität**: naiv gezeichnet flackert das Overlay wie ein
Stroboskop, weil eine Box im Median nur **6 Frames, also 0,24 s** am Stück
sichtbar ist und **66,2 Prozent aller Sichtbarkeits-Abschnitte unter einer
halben Sekunde** dauern.

Eine Lücken-Überbrückung von einer Sekunde behebt das messbar und hebt
gleichzeitig die Abdeckung:

| Halte-Fenster | Boxen je Frame | Sichtbarkeit Median | unter 0,5 s | Flackern je Frame |
|---|---|---|---|---|
| aus | 15 von 22 | 0,24 s | 66,2 % | 10,5 % |
| 0,20 s | 16 von 22 | 0,74 s | 40,0 % | 5,3 % |
| 0,48 s | 17 von 22 | 1,48 s | 32,1 % | 2,9 % |
| **1,00 s** | **19 von 22** | **2,04 s** | **20,2 %** | **2,2 %** |
| 2,00 s | 20 von 22 | 2,06 s | 20,0 % | 1,9 % |

Der Gewinn ist bei einer Sekunde praktisch ausgereizt, danach kommt fast nichts
mehr dazu. Das ist der empfohlene Wert.

---

## 2. Was der Augenschein zeigt

Vier Frames wurden mit Boxen gerendert und angesehen, nicht nur gezählt.

**Die Boxen sitzen.** Sie umschließen den Spieler eng und stehen an der
richtigen Stelle. Es gibt keinen systematischen Versatz und im Feldbereich kaum
Phantome. Die wenigen sichtbaren Fehlboxen liegen am Bildrand auf Zuschauern
neben dem Platz.

**Die Lücken sind das Problem, und sie sind sichtbar.** Im schlechtesten Frame
(134, 8 Boxen) trägt der Zweikampf am Mittelkreis, also das Einzige worauf ein
Zuschauer schaut, keine einzige Box, während vier herumstehende Spieler am
rechten Rand eine haben. Das ist der Fall, den ein Betrachter sofort bemerkt.

---

## 3. Was NICHT gemessen werden konnte, und warum

**Für diesen Lauf existiert keine Ground Truth.** Ich hatte zunächst
angenommen, der Klipp sei der Anfang des GSR-Referenzvideos 117092, weil die
mittlere Pixeldifferenz in Frame 0 bei 3,0 von 255 liegt. **Diese Annahme ist
falsch**, und der Beleg taugt nicht: bei einer festen Nachtkamera dominiert der
unveränderte Hintergrund, die Spieler nehmen unter einem Prozent der Bildfläche
ein, und eine Differenz von 3,0 entsteht auch zwischen zwei beliebigen Frames
desselben Videos.

Die inhaltliche Prüfung über `klipp_versatz_finden.py` widerlegt die Herkunft:
gesucht wurde für drei Klipp-Frames der Referenzframe mit der besten
Übereinstimmung der Spielerpositionen über alle 27.000 annotierten Frames. Die
Versätze sind 7.191, 7.660 und 22.524, also nicht konsistent, und die besten
Abstände (55, 114 und 52 px) liegen kaum unter dem Median über alle Frames
(121, 182 und 109 px). Es gibt keinen Treffer.

**Folge:** Recall und Precision dieses Laufs sind nicht bezifferbar. Die
belastbaren Güte-Zahlen (Recall 0,658, Precision 0,693 bei 4x2) stammen vom
Referenzvideo, nicht von diesem Klipp. Alle Zahlen dieses Befunds sind
GT-freie Größen: Boxen je Frame, Sichtbarkeitsdauer, Flackerrate.

---

## 4. Bedingungen, unter denen das Overlay ehrlich bleibt

1. **Eine überbrückte Box muss als solche erkennbar sein**, etwa dünner oder
   gestrichelt. Sie behauptet sonst eine Detektion, die in diesem Frame nicht
   stattgefunden hat. Die Never-Liste von Story 8.7 erlaubt Positionen und
   Boxen ohne Verweigerung, sie erlaubt keine erfundene Messung.
2. **Das Halte-Fenster gehört in `configs/domain.yaml`**, mit der gemessenen
   Tabelle aus Abschnitt 1 als Begründung, nicht als geratener Wert.
3. **Die Statusleiste zählt je Frame live**, also "17 von 22 erkannt" statt
   einer Laufzahl. Nur dann sieht der Betrachter die Lücke, statt die Boxen für
   die vollständige Mannschaft zu halten.
4. **Kein Ball.** Gemessen erledigt, siehe `befund-ball-selektor-2026-07-29.md`.
5. **Keine km/h und keine Meter am Spieler.** Doppelt gesperrt über die
   Track-Abdeckung und über die gestauchte Projektion.

---

## 5. Grenzen

- Ein Lauf, 15 Sekunden, ein Venue, Nachtaufnahme. Die Flackerrate anderer
  Venues ist nicht gemessen.
- Ohne Ground Truth ist "19 von 22" eine Zählung gegen die erwartete
  Spielerzahl, kein Recall. Ob die 19 Boxen 19 verschiedene richtige Spieler
  sind, ist für diesen Lauf nicht belegbar.
- Die Überbrückung interpoliert nicht, sie hält die letzte bekannte Box. Bei
  einem laufenden Spieler wandert die Box damit für bis zu einer Sekunde nicht
  mit. Ob das besser aussieht als das Flackern, ist eine Gestaltungsfrage und
  gehört am echten Video entschieden, nicht am Datensatz.
- Der schlechteste Frame bleibt schlecht: eine Überbrückung füllt Lücken
  innerhalb eines Fragments, sie erfindet keinen Spieler, der nie erkannt wurde.
