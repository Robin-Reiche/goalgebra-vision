# Sprint Change Proposal — Epic 8 Goalgebra Vision, 2026-07-26

**Auslöser:** Sichtprüfung der CV-Ergebnisansicht durch Robin am 2026-07-25
**Betroffenes Epic:** Epic 8 (Gate B, in-progress)
**Scope-Klassifikation:** Moderate (Backlog-Reorganisation plus PRD-Wortlaut plus eine Architektur-Erweiterung)
**Beleg-Artefakt:** `implementation-artifacts/befunde-cv-genauigkeit-2026-07-26.md`
**Vorgänger:** `sprint-change-proposal-2026-07-22.md` (Neuverankerung des Auswahl-Gates)

---

## 1. Issue Summary

### Was passiert ist

Robin hat am 2026-07-25 die fertige Ergebnisansicht mit einem eigenen 15-Sekunden-Klipp getestet (Analyse `20260725T164213Z_d6683c`). Die Ansicht listet rund 80 anonyme Track-Zeilen statt 22 Spielern. Das 2D-Feld-Replay zeigt in jedem Frame eine andere Spielerzahl, Spieler verschwinden und tauchen wieder auf. Für einen Scout oder Trainer ist daraus keine Aussage ableitbar.

### Kategorie

**Technische Grenze, die während der Umsetzung sichtbar wurde.** Kein Missverständnis der Anforderung, kein Strategiewechsel, kein gescheiterter Ansatz. Die Kette liefert exakt das, was sie misst. Die Anforderung FR-42 hat mehr versprochen, als aus einer Amateur-Weitwinkel-Einzelkamera holbar ist, und Story 8.4 macht diese Lücke zum ersten Mal sichtbar, weil sie die Zahlen zeigt.

### Belege

Auswahl-Gate-Lauf vom 2026-07-25 gegen SoccerTrack-GSR-Ground-Truth, 15.000 Frames, 10 Spielminuten, 23 GT-Tracks, RTX A2000 8GB (`auswahl-gate-cv-modelle-kachel-4x2.json`):

| Größe | Gemessen | Referenz | Status |
|---|---|---|---|
| Detection Precision | 0,693 | Muss-Schwelle 0,60 | bestanden |
| Detection Recall | 0,658 | Muss-Schwelle 0,55 | bestanden |
| Boxen je Frame | 13,9 echt plus 6,2 falsch | 21,2 GT-Personen | 7,3 fehlen, 6,2 Phantome |
| `track_abdeckung` | 0,076 | berichtete Marke 0,90 | verfehlt |
| ID-Wechsel je Spieler je 10 min | 273,6 | berichtete Marke 1,5 | verfehlt |
| Ball Precision | 0,0 (0 Treffer, 4.486 FP) | keine | keine GT-Ballspur im Segment |
| Laufzeit | 0,2436 s/Frame | keine | 9,1 h für 90 Minuten |
| Reprojektionsfehler | 0,82 bis 1,07 m | Schwelle 2,0 m | hält |

Aus dem Nutzer-Lauf: 81 Tracks für rund 22 Spieler, Median-Track-Länge 40 von 374 Frames, `track_abdeckung_gesamt` 0,18, `ball_abdeckung_anteil` 0,069, `pass_recall` 0,03, `schuss_recall` 0,0.

**Ableitung:** Bei 273,6 ID-Wechseln je Spieler je 10 Minuten lebt eine Identität im Mittel rund 2,2 Sekunden. Die 81 Track-Zeilen sind kein Darstellungsfehler, sie sind das ehrliche Abbild der Pipeline.

### Der entscheidende neue Befund

Die Literaturrecherche (sechs Themenfelder, Volltextprüfung, dokumentiert im Beleg-Artefakt) verschiebt die Ursache:

- Mit Ground-Truth-Boxen erreicht ein simpler IoU-plus-Embedding-Tracker im Fußball MOTA 99,9 und IDF1 95 bis 99 (arXiv:2011.10336, Tabelle 6). **Bei perfekten Boxen ist die Assoziation gelöst.** Die 273,6 ID-Wechsel sind überwiegend ein Detektor-Symptom.
- Appearance-Re-ID ist bei fester Vollfeld-Kamera fast wirkungslos: FastReID trifft die Identität über 100 Frames zu 25,5 Prozent, bei Broadcast zu 72,2 (arXiv:2502.21242, Tabelle 3). Feinjustierung bringt in unserer Kamerageometrie 1,3 Prozentpunkte, bei Broadcast 36,5. Das entwertet GTA, SUSHI, Deep-EIoU und CAMELTrack für unser Setting.
- **Detektor-Nachtraining ist ohne jede menschliche Annotation möglich** (arXiv:2011.10336, Code MIT): COCO-Detektor bei hoher Konfidenz laufen lassen, Falsch-Positive mit Rasenmaske und Linienerkennung verwerfen, verpasste Spieler per Blob-Detektion in den Rasenkonturen nachtragen, darauf nachtrainieren. AP50 82,2 auf 92,0 bei den kleinsten Spielern. Der Label-Filter ist genau die Komponente, die bei uns bereits im Kalibrierpfad steht.

Damit fällt der Grund weg, aus dem Fine-Tuning bisher in `deferred-work.md` geparkt war ("braucht annotiertes Zielmaterial, aktuell bewusst nicht beschafft").

---

## 2. Impact Analysis

### 2.1 Epic Impact

**Kann Epic 8 wie geplant abgeschlossen werden? Nein.**

Epic 8 verspricht in seiner Beschreibung "Distanzen, Geschwindigkeiten, Sprints, Ballbesitz, 2D-Replay und Heatmaps mit Qualitäts-Kennzeichnung". Drei dieser sechs Zusagen sind heute nicht belastbar:

- **Distanzen, Geschwindigkeiten, Sprints je Spieler:** setzen eine über die Zeit gehaltene Identität voraus. Bei 2,2 Sekunden mittlerer Track-Lebensdauer existiert diese Größe nicht.
- **Ballbesitz:** steht auf Ball-Precision 0,0. Die 6,9 Prozent Ballabdeckung im Nutzer-Lauf sind mit hoher Wahrscheinlichkeit ein ortsfester Fehlfund.
- **Pässe und Schüsse:** `pass_recall` 0,03, `schuss_recall` 0,0.

Belastbar sind heute: 2D-Replay als Darstellung, Heatmaps als Verteilung, Feldkalibrierung, Qualitäts-Kennzeichnung als Mechanismus.

**Kein Epic wird obsolet, kein Epic wird entfernt.** Epic 8 behält sein Ziel und bekommt fünf neue Stories plus geänderte Zusagen.

### 2.2 Story Impact

| Story | Status | Betroffen | Wie |
|---|---|---|---|
| 8.1 Upload und Preflight | done | nein | Preflight ist modellfrei und unabhängig |
| 8.2 Modellwahl und Tracking-Lauf | review | **ja** | Modellwahl war per AR-21 eingefroren, ein nachtrainierter Detektor ist ein anderes Modell |
| 8.3 Kalibrierung und Aggregation | review | **ja** | 8.3B-Aggregation bekommt einen Plausibilitätsfilter, der Sprintzahlen sichtbar senkt |
| 8.4 Ergebnisansicht | done | **ja** | Ballspur rendert eine erfundene Bahn, Track-Tabelle zeigt Zahlen ohne Verweigerungspfad |
| 8.5 Qualitäts-Kennzeichnung und Korrektur | done | **ja** | Degradations-Schwellen greifen, aber die Kennzeichnung erlaubt keine Verweigerung |

**8.2 und 8.3 stehen beide auf `review`.** Die Code-Reviews vom 2026-07-21 und 2026-07-24 sind gelaufen, alle Befunde liegen als bewusst zurückgestellte Einträge in `deferred-work.md` ("geringe Konsequenz", "kein MVP-Blocker", "bewusste, PO-freigegebene Correct-Course-Entscheidung"). Es gibt keinen offenen blockierenden Befund.

### 2.3 Artefakt-Konflikte

**PRD (`prds/prd-wbs_final_project-2026-07-10/prd.md`)**

- **FR-42 (Zeile 394 bis 397)** verspricht physische Metriken je Spieler ohne jede Bedingung: "Physische Metriken (Distanz, Tempo) sind je getracktem Spieler ausgewiesen". Der Begriff "je getracktem Spieler" ist die stillschweigende Annahme, die nicht hält. Es gibt keine getrackten Spieler, es gibt Fragmente.
- **FR-43 (Zeile 399 bis 402)** definiert Qualität als "Konfidenz-Angaben (Track-Abdeckung, Kalibrierungsgüte)" plus manuelle Team-Korrektur. Ein Konfidenz-Wert neben einer falschen Zahl ist keine Ehrlichkeit, er ist eine Fußnote. FR-43 braucht die Verweigerung als gleichwertigen Ausgang.
- **MVP-Frage:** Der MVP ist nicht gefährdet, aber sein Zuschnitt verschiebt sich. Epic 8 bleibt Gate B und bleibt das CV-Aushängeschild. Was ausgeliefert wird, ändert sich.

**Architektur (`ARCHITECTURE-SPINE.md` und AR-Register in `epics.md`)**

- **AR-15 (AD-11), Zeile 181:** "Modell-Artefakte referenzieren Trainingsdaten samt Lizenz." Für ein Modell, das auf Robins eigenen 20 Videos mit selbst erzeugten Pseudo-Labels nachtrainiert wurde, existiert dieser Eintragstyp nicht. Das ist keine Umgehung der Regel, sondern eine fehlende Ausprägung. **Erweiterung nötig.**
- **AR-21, Zeile 187:** "Vor Story 8.2 werden CV-Modell-/Tracker-Kandidaten, Muss-Schwellen und der Auswahlentscheid versioniert." Der Punkt ist mit dem Gate-Lauf vom 2026-07-25 erfüllt und schließt. Der neue Entscheid braucht eine eigene Verankerung.
- **AR-13 (AD-9), Zeile 179:** Die Regel bleibt unverändert. Nur die Werte in `configs/domain.yaml` ändern sich.
- **AR-5, AR-7, AR-8, AR-10, AR-11, AR-14, AR-22:** unverändert. Insbesondere bleibt AR-5 gewahrt, es entstehen keine Personen-IDs.

**UX (`ux-designs/.../DESIGN.md`, `EXPERIENCE.md`)**

- **UX-DR20 (Degradation)** und **UX-DR21 (Qualität an der Kennzahl)** sind gebaut und tragen. Die Mechanik stimmt, ihr fehlt nur ein dritter Zustand: nicht nur "eingeschränkt belastbar", sondern auch "wird nicht gezeigt".
- **UX-DR13 (Replay)**: der Ball-Marker rendert aktuell eine Bahn, die zu über 90 Prozent aus Falschfunden besteht. Das ist der einzige Punkt, an dem die UI aktiv eine Unwahrheit zeigt statt eine schwache Wahrheit.
- Kein Wireframe-Umbau, keine neue Interaktion, keine Accessibility-Regression.

**Sonstige Artefakte**

- `configs/domain.yaml`: `berichtete_kennzahlen.track_abdeckung: 0.9` und `id_wechsel_pro_spieler_10min: 1.5` sind unerreichbar. 1,5 wird in der gesamten gesichteten Literatur von keiner Arbeit erreicht, der beste vergleichbare Wert liegt hochgerechnet bei 15 bis 45 (arXiv:2204.04049).
- `deferred-work.md`: die Einträge zu Fine-Tuning, Entzerrung und Neubewertung der Detektionsböden werden von den neuen Stories aufgenommen.
- `auswahl_gate.py` und `core/vision.py`: brauchen den neuen Gate-Vertrag.
- Testfixtures und `openapi.json`: Vertragsänderung durch die Absenz-Erweiterung, Codegen-Lauf nötig.

### 2.4 Technischer Impact

Keine neue Laufzeit-Abhängigkeit im Serving-Pfad. Das Nachtraining läuft in der Pipeline, nicht in der API, und erzeugt ein lokales Gewichts-Artefakt unter `data/models/`. Die Modulgrenze aus AR-22 bleibt unberührt, Vision degradiert Forecast nicht.

Offene Laufzeit-Frage bleibt: 0,2436 s je Frame sind 9,1 Stunden für 90 Minuten. Das ist in diesem Proposal nicht gelöst und gehört als eigener Punkt in die Wiedervorlage.

---

## 3. Recommended Approach

### Bewertete Optionen

**Option 1, Direct Adjustment: viabel.** Bestehende Stories bleiben, neue Stories tragen die Änderung, PRD-Wortlaut wird geschärft. Aufwand mittel, Risiko mittel.

**Option 2, Rollback: nicht viabel.** Nichts Gebautes ist falsch. 8.4 und 8.5 funktionieren, sie zeigen nur ehrlich schlechte Daten. Ein Rollback würde eine tragfähige Oberfläche zerstören und das eigentliche Problem nicht anfassen.

**Option 3, MVP Review: teilweise nötig.** FR-42 verspricht mehr, als die Technik hergibt. Das ist eine echte Scope-Frage und keine Implementierungsfrage. Sie muss beantwortet werden, aber sie kippt den MVP nicht, sie präzisiert ihn.

### Gewählter Weg: Hybrid aus Option 1 und Option 3

**Kern der Entscheidung:** Der Engpass ist die Detektion, nicht die Assoziation und nicht die Oberfläche. Deshalb wird zuerst der Detektor repariert, und zwar mit einem Verfahren, das keine Annotation braucht. Bis das messbar gewirkt hat, wird die Oberfläche ehrlich gemacht statt schöner.

**Begründung:**

1. **Belegte Kausalität statt Vermutung.** Bei Ground-Truth-Boxen liegt IDF1 bei 95 bis 99. Jede Investition in Tracker, Stitching oder Korrektur-Oberflächen bei Recall 0,658 ist verbrannte Zeit, weil sie das Symptom behandelt.
2. **Der Hebel ist billig geworden.** Fine-Tuning stand nur wegen des Annotationsaufwands still. Der fällt weg.
3. **Ehrlichkeit ist sofort auslieferbar.** Die Verweigerungslogik hängt an keinem Modell und macht das Produkt heute vertrauenswürdig, statt in drei Wochen.
4. **Harte Gates statt Hoffnung.** Wird der Recall nicht gehoben, sind die Folgeschritte nicht messbar und werden gestrichen, nicht verschoben.

**Verworfen:** allgemeiner Korrektur-Editor (16 bis 31 Stunden Nutzerzeit je Spiel gegen 15,7 Stunden für volle Handannotation), SAM 2 und EdgeTAM als Tracking-Rückgrat (31 bis 77 Stunden je Spiel, auf der A2000 gemessen), manuelles Klicken der Feldlinien (verbessert die einzige Metrik, die hält, und schaltet die dreistreifige Homographie ab), Rückennummern (6 bis 16 Pixel Ziffernhöhe), Offline-Stitching als eigener Bauschritt, appearance-basiertes Re-ID.

### Aufwand und Risiko

| Schritt | Aufwand | Risiko | Gate |
|---|---|---|---|
| 8.6 Messbasis und Plausibilitätsfilter | 1 Tag | niedrig | keins |
| 8.7 Ehrliche Auslieferung | 2 Tage | niedrig | keins |
| 8.8 Detektor-Nachtraining | 2 bis 4 Tage | **mittel bis hoch** | Recall ≥ 0,80 und Precision ≥ 0,85 |
| 8.9 Metrische Assoziation | 1 bis 2 Tage | mittel | nur nach 8.8 |
| 8.10 Ball-Sonde | 1 Tag | niedrig | nur nach 8.7 |

**Hauptrisiko:** Das Nachtraining erreicht das Gate nicht. Der Pseudo-Label-Filter aus dem Paper wurde auf Profi-Optik in 720x1280 ohne Stitching-Naht gemessen, unser Material ist ein gestitchtes 4096x1080-Panorama mit anderer Ausgangslage. Eine Bewegung von 0,658 in Richtung 0,80 bis 0,85 ist die realistische Erwartung, eine Verdopplung wäre unbelegt. Bei Verfehlen greift die Regel aus 8.8: 8.9 wird gestrichen, das Produkt bleibt auf dem Stand von 8.7 und ist dann ehrlich statt falsch.

---

## 4. Detailed Change Proposals

### 4.1 PRD

**FR-42, Konsequenzen (testbar), erster Spiegelstrich**

OLD:
```
- Physische Metriken (Distanz, Tempo) sind je getracktem Spieler ausgewiesen,
  Event-Metriken (Pässe, Schüsse) als heuristisch gekennzeichnet.
```

NEW:
```
- Physische Metriken (Distanz, Tempo) sind je anonymem Track ausgewiesen und nur dann als
  Spieler-Kennzahl lesbar, wenn die Track-Abdeckung dieses Tracks die Schwelle aus
  configs/domain.yaml erreicht. Darunter erscheinen sie als typisierte Absenz mit deutschem
  Erklärtext statt als Zahl. Event-Metriken (Pässe, Schüsse) sind als heuristisch
  gekennzeichnet und unterliegen derselben Regel.
```

Begründung: "je getracktem Spieler" unterstellt eine über die Zeit gehaltene Identität. Bei 2,2 Sekunden mittlerer Track-Lebensdauer existiert diese Größe nicht, die Formulierung verspricht damit etwas Unmögliches. Die neue Fassung sagt, was messbar ist, und macht die Bedingung testbar.

**FR-43, Beschreibungssatz**

OLD:
```
Jedes Ergebnis trägt Konfidenz-Angaben (Track-Abdeckung, Kalibrierungsgüte). Der Nutzer kann
die Team-Zuordnung einzelner Spieler manuell korrigieren, betroffene Statistiken werden neu
berechnet.
```

NEW:
```
Jedes Ergebnis trägt Konfidenz-Angaben (Track-Abdeckung, Kalibrierungsgüte). Unterschreitet
eine Kennzahl ihre dokumentierte Belastbarkeitsschwelle, wird sie nicht als Zahl ausgeliefert,
sondern als typisierte Absenz mit deutschem Erklärtext. Der Nutzer kann die Team-Zuordnung
einzelner Spieler manuell korrigieren, betroffene Statistiken werden neu berechnet.
```

Begründung: Ein Konfidenz-Wert neben einer falschen Zahl schützt niemanden. Ein Trainer, der nicht weiß, dass eine Distanz geraten ist, trifft Aufstellungsentscheidungen darauf. Die Verweigerung wird gleichwertiger Ausgang neben der Kennzeichnung.

### 4.2 Architektur

**AR-15 (Zeile 181 in `epics.md`), letzter Satz**

OLD:
```
Modell-Artefakte referenzieren Trainingsdaten samt Lizenz.
```

NEW:
```
Modell-Artefakte referenzieren Trainingsdaten samt Lizenz. Für selbst nachtrainierte Gewichte
tritt an die Stelle einer fremden Datensatz-Lizenz ein Herkunfts-Eintrag mit vier Pflichtfeldern:
Basismodell samt Version und Lizenz, Herkunft des Trainingsmaterials (bei Nutzer-eigenem Material
die Analyse-IDs oder Datei-Hashes), Erzeugungsverfahren der Labels (bei Pseudo-Labels das
Verfahren samt Filterkriterien und Schwellen aus configs/) und die Feststellung, dass kein
fremder annotierter Datensatz eingeflossen ist. Ein Test bricht bei einem Gewichts-Artefakt
ohne vollständigen Herkunfts-Eintrag.
```

Begründung: Die Regel verlangt heute eine Lizenz für Trainingsdaten. Bei Pseudo-Labels aus eigenem Material gibt es keine fremde Lizenz, aber es gibt eine Herkunft, und genau die muss nachweisbar sein. Ohne diese Ausprägung wäre selbst trainiertes Gewicht entweder regelwidrig oder ungeprüft. Der Eintragstyp schließt zugleich aus, dass unbemerkt SoccerNet-Gewichte hereinkommen, deren Datenherkunft eine Forschungsvereinbarung ist.

**AR-21 (Zeile 187 in `epics.md`)**

OLD (Teilsatz):
```
Vor Story 8.2 werden CV-Modell-/Tracker-Kandidaten, Muss-Schwellen und der Auswahlentscheid
versioniert.
```

NEW (Teilsatz):
```
Der CV-Modell-/Tracker-Auswahlentscheid ist mit dem Gate-Lauf vom 2026-07-25
(auswahl-gate-cv-modelle-kachel-4x2.json) versioniert und geschlossen. Vor Story 8.9 wird der
Nachtrainings-Gate-Entscheid aus Story 8.8 versioniert: Basismodell, Pseudo-Label-Verfahren,
Precision und Recall gegen dieselbe Ground Truth, plus die Feststellung, ob der Gate-Boden
(Recall 0,80, Precision 0,85) gehalten hat.
```

Begründung: Der alte Punkt ist erfüllt. Der neue Entscheid braucht dieselbe Versionierungspflicht, sonst entsteht ein Modellwechsel ohne dokumentierte Grundlage.

### 4.3 Konfiguration (`configs/domain.yaml`)

**`vision.auswahl_gate.berichtete_kennzahlen`**

OLD:
```yaml
berichtete_kennzahlen:
  track_abdeckung: 0.9
  id_wechsel_pro_spieler_10min: 1.5
```

NEW:
```yaml
berichtete_kennzahlen:
  # Referenzwerte, nicht blockierend (Correct Course 2026-07-22).
  # Neu verankert am 2026-07-26: die alten Werte 0.9 und 1.5 stammten aus keinem belegten
  # Vergleichspunkt. 1.5 wird in der gesichteten Literatur von keiner Arbeit erreicht, der
  # beste Wert fuer ein vergleichbares Setting liegt hochgerechnet bei 15 bis 45
  # (arXiv:2204.04049, Rugby Sevens, bewegte Kamera, sieben Spieler je Team).
  # 0.9 ist bei Recall 0.658 selbst bei perfekter Assoziation unerreichbar.
  track_abdeckung: 0.60
  id_wechsel_pro_spieler_10min: 30.0
```

Begründung: Eine Referenzmarke, die niemand erreicht, ist kein Maßstab, sondern Rauschen im Report. Die neuen Werte sind erreichbar und belegt hergeleitet, sie bleiben nicht blockierend.

**Neu: `vision.kennzahlen.plausibilitaet`**

```yaml
plausibilitaet:
  # Physikalische Grenzen vor der Aggregation (MIDAS, arXiv:2408.10878, Abschnitt 5.1).
  # Ohne diesen Filter ueberschaetzen vergleichbare Verfahren die Sprintzahl um 26 bis 54
  # Prozent, weil jeder Identitaetssprung als Positionssprung in die Summe faellt.
  max_geschwindigkeit_m_s: 12.0
  max_beschleunigung_m_s2: 8.0
  savgol_fenster_frames: 9
  savgol_ordnung: 2
```

**Neu: `vision.nachtraining`** (Gate-Vertrag für Story 8.8, Werte in der Story festgezurrt)

### 4.4 Epics: fünf neue Stories in Epic 8

**Story 8.6 — Messbasis und physikalischer Plausibilitätsfilter**

As an Analyst, I want dass offensichtlich unmögliche Bewegungen vor der Kennzahlen-Aggregation verworfen werden und dass drei nie gemessene Größen als Befund-Artefakte vorliegen, So that die ausgewiesenen Distanzen und Sprints nicht von Identitätssprüngen aufgebläht werden und die nächsten Entscheidungen auf Messungen statt auf Vermutungen stehen.

Kernpunkte der ACs: Filter aus `configs/domain.yaml` (kein Hardcoding, AR-13), Ausreißer werden verworfen und nicht mit 0 aufgefüllt (AR-11), ein Test bricht, wenn eine 18-Meter-Lücke wieder als Distanz zählt. Dazu drei Messungen als Artefakte unter `implementation-artifacts/`: Verteilung der ununterbrochenen Fragmentlängen je Spieler in Feldkoordinaten, Reprojektionsfehler aufgetragen nach Entfernung vom Kamerastandort, Team-Zuordnung gegen die GSR-Team- und Rollen-Annotation.

Aufwand 1 Tag. Kein Gate. Läuft unabhängig.

**Story 8.7 — Ehrliche Auslieferung: Verweigerung statt Scheinpräzision**

As a Trainer, I want dass die App mir keine Zahl zeigt, die sie nicht belegen kann, So that ich den angezeigten Werten vertrauen und Entscheidungen darauf stützen kann.

Kernpunkte der ACs: Kennzahlen unterhalb ihrer Belastbarkeitsschwelle liefern typisierte Absenz mit deutschem Erklärtext statt einer Zahl (AR-11, FR-43 neu), Frontend rendert sie als Gapbox (UX-DR3). Die Ballspur verschwindet aus dem 2D-Replay und Ballbesitz, Pässe und Schüsse werden verweigert, solange die Ball-Precision unbelegt ist, mit Erklärtext statt stiller Null. Die Track-Tabelle fasst Fragmente nicht zusammen, sondern benennt sie ehrlich als Fragmente und nennt die Fragmentzahl je Analyse.

Aufwand 2 Tage. Kein Gate. **Sofort auslieferbar und unabhängig von allem Weiteren.**

**Story 8.8 — Selbst-etikettiertes Detektor-Nachtraining mit Herkunftsvertrag**

As an Analyst, I want einen auf dem eigenen Amateur-Material nachtrainierten Detektor, dessen Trainingslabels ohne menschliche Annotation aus der bestehenden Rasen- und Linienerkennung entstehen, So that die Erkennungsrate steigt und alle nachgelagerten Kennzahlen überhaupt erst belastbar werden können.

Kernpunkte der ACs: Pseudo-Label-Erzeugung mit dokumentierten Filterkriterien aus `configs/`, Nachtraining lokal auf der vorhandenen GPU, Gewichts-Artefakt unter `data/models/` mit vollständigem Herkunfts-Eintrag nach erweitertem AR-15, ein Test bricht bei unvollständigem Eintrag. Gate-Lauf gegen dieselbe Ground Truth wie das Auswahl-Gate, mit unverändertem Tracker gemessen. **Harte Muss-Schwellen: Recall ≥ 0,80 und Precision ≥ 0,85.** Der Entscheid wird als Artefakt versioniert (AR-21 neu).

Aufwand 2 bis 4 Tage. **Bei Verfehlen des Gates wird 8.9 gestrichen, nicht verschoben.**

**Story 8.9 — Metrische Assoziation mit Kardinalitätsgrenze**

As an Analyst, I want dass die Zuordnung von Detektionen zu Tracks in Meter-Feldkoordinaten statt in Bildpixeln passiert und dass nie mehr Tracks gleichzeitig leben, als Personen auf dem Feld sein können, So that Phantom-Detektionen keine neuen Identitäten erzeugen und Identitäten über Verdeckungen hinweg halten.

Kernpunkte der ACs: Fußpunkt jeder Box durch die vorhandene Homographie, Kalman-Zustand in Metern, Kostenmatrix als euklidische Distanz mit physikalisch abgeleitetem Gate (maximale Spielergeschwindigkeit bei Bildrate plus Reprojektionsfehler, Werte aus `configs/domain.yaml`), rollierender Slot-Deckel der Track-Geburten blockiert. Bewusst **kein** einmaliges Einfrieren wie im Paper, weil das bei kurzer Track-Lebensdauer zufällige Fragmente konservieren würde. Gemessen wird gegen dieselbe Ground Truth, berichtet werden ID-Wechsel und Track-Abdeckung vorher und nachher.

Aufwand 1 bis 2 Tage. **Startet erst nach bestandenem Gate aus 8.8**, weil der Slot-Deckel Detektionen kostet und bei Recall 0,658 kippen würde.

**Story 8.10 — Ball-Sonde auf den bestehenden Kacheln**

As an Analyst, I want eine belegte Messung, ob eine bewegungsbasierte Ball-Erkennung auf den ohnehin gerechneten Kacheln über null Treffer hinauskommt, So that Ballbesitz entweder auf einer messbaren Grundlage steht oder ehrlich als nicht lieferbar bleibt.

Kernpunkte der ACs: Zero-Shot-Probe auf den bestehenden Kacheln (nicht auf dem vollen Panorama, dort wäre der Ball unter 1,2 Pixeln), Ballabtastung bei reduzierter Bildrate als Laufzeitschutz, Lizenz- und Datenherkunft der Gewichte vor jeder Auslieferung geklärt. Ergebnis ist ein Befund-Artefakt. Bleibt die Precision unbelegt, bleibt die Verweigerung aus 8.7 bestehen.

Aufwand 1 Tag. Nach 8.7. **Explizit als Sonde geschnitten, nicht als Feature.**

### 4.5 Status von 8.2 und 8.3

**Vorschlag: beide auf `done` setzen.**

Begründung: Die Code-Reviews vom 2026-07-21 und 2026-07-24 sind gelaufen. Sämtliche Befunde liegen als bewusst zurückgestellte Einträge in `deferred-work.md`, durchgängig eingestuft als "geringe Konsequenz", "kein MVP-Blocker" oder "bewusste, PO-freigegebene Correct-Course-Entscheidung". Es gibt keinen offenen blockierenden Befund.

Die Minderleistung der Pipeline ist **kein Abnahmefehler dieser Stories**. 8.2 hat geliefert, was ihre ACs verlangen: asynchroner Lauf mit Phasen, Abbruch, Manifest mit Lizenz und Herkunft, anonyme Tracks, Single-Flight. 8.3 ebenso. Was fehlt, ist Qualität, die keine ihrer ACs zugesagt hat. Diese Zusage stand im Epic-Text und im PRD, und genau dort wird sie mit diesem Proposal korrigiert.

Stories dauerhaft auf `review` zu halten, weil das Ergebnis enttäuscht, vermischt Abnahme mit Produktentscheidung.

---

## 5. Implementation Handoff

### Scope-Klassifikation: Moderate

Backlog-Reorganisation mit fünf neuen Stories, zwei PRD-Wortlautänderungen und einer Architektur-Erweiterung. Kein fundamentaler Replan: Epic 8 behält Ziel, Position als Gate B und Modulgrenzen. Kein Epic entfällt, keine Epic-Reihenfolge ändert sich.

### Empfänger und Verantwortung

| Rolle | Aufgabe |
|---|---|
| **Robin (Entscheider)** | Freigabe dieses Proposals, Entscheidung über 8.2/8.3-Status, Entscheidung über den Gate-Boden in 8.8 |
| **Developer (`Umsetzungs-Schritt`)** | Umsetzung 8.6 bis 8.10 in der genannten Reihenfolge, je Story ein lauffähiger Zwischenstand |
| **Developer (gekoppeltes Bündel)** | PRD-Edits, AR-15- und AR-21-Neufassung in `epics.md`, `configs/domain.yaml` plus `core/vision.py`-Loader. **Achtung: Config- und Loader-Edit sind gekoppelt, Config allein bricht das Laden.** |

### Reihenfolge mit Zwischenständen

```
8.6  Messbasis + Filter        1 Tag      → ehrlichere Sprintzahlen, drei Befunde
8.7  Ehrliche Auslieferung     2 Tage     → auslieferbares, vertrauenswürdiges Produkt
8.8  Detektor-Nachtraining     2-4 Tage   → GATE: Recall ≥ 0,80, Precision ≥ 0,85
8.9  Metrische Assoziation     1-2 Tage   → nur bei bestandenem Gate
8.10 Ball-Sonde                1 Tag      → Befund, kein Feature
```

8.6 und 8.7 laufen unabhängig und dürfen parallel oder in beliebiger Reihenfolge.

### Erfolgskriterien

1. Nach 8.7 zeigt die Ergebnisansicht keine Zahl mehr, die nicht belegt ist. Prüfbar durch eine Analyse mit schlechtem Material: alle Einzelspieler-Kennzahlen und alle ballbezogenen Werte erscheinen als typisierte Absenz mit Erklärtext.
2. Nach 8.8 liegt ein versioniertes Gate-Artefakt vor, das Recall und Precision gegen dieselbe Ground Truth ausweist, plus ein Gewichts-Artefakt mit vollständigem Herkunfts-Eintrag.
3. Nach 8.9 sind ID-Wechsel und Track-Abdeckung vorher und nachher gegen dieselbe Ground Truth berichtet.
4. Kein Schritt verletzt AR-5: es entstehen zu keinem Zeitpunkt Personen-IDs an Tracks.

### Offen und bewusst nicht in diesem Proposal gelöst

- **Laufzeit.** 9,1 Stunden für 90 Minuten. Kein Schritt hier senkt sie, 8.10 erhöht sie sogar. Gehört als eigener Punkt in die Wiedervorlage.
- **Kachelung auf 4096x1080.** 16 von 20 Videos haben diese Geometrie, die aktive 4x2-Kachelung ergibt dort Seitenverhältnis 1,72 und wurde nie gemessen. Ein 7x2-Raster wäre 1,07. Gehört in `deferred-work.md`.
- **Entzerrung für stark verzeichnete Kameras.** Bestehender Eintrag in `deferred-work.md`, unverändert offen.
- **Produktversprechen nach außen.** Die Empfehlung aus dem Beleg-Artefakt lautet, Navigation und Mannschaftsebene zuzusagen statt Einzelspieler-Messung. Das ist eine Produktentscheidung für Epic 9 und kein Gegenstand dieses Proposals.

---

## Checklisten-Status

| Abschnitt | Status |
|---|---|
| 1 Trigger und Kontext | [x] Done |
| 2 Epic Impact | [x] Done |
| 3 Artefakt-Konflikte | [x] Done |
| 4 Path Forward | [x] Done, Hybrid aus Option 1 und 3 |
| 5 Proposal-Komponenten | [x] Done |
| 6.1 bis 6.3 Review und Freigabe | [ ] Action-needed, wartet auf Robin |
| 6.4 sprint-status.yaml | [ ] Action-needed, nach Freigabe |
| 6.5 Handoff bestätigen | [ ] Action-needed, nach Freigabe |
