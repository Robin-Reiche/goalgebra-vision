# Sprint Change Proposal, 2026-07-30

**Auslöser:** Das Projektziel ist eine Machbarkeitsstudie, nicht ein Produkt.
Das steht in keinem Artefakt. Die PRD beschreibt seit dem 2026-07-10 eine
"Forecast-first Football-Intelligence-Plattform" mit Goalgebra Forecast als
"Kern und MVP", und jede Folgesitzung leitet daraus Produktarbeit ab.
**Umfang: Major.** Das Ziel, der Epic-Bestand und die Abnahme-Artefakte ändern
sich.
**Betroffen:** PRD Abschnitt 1 und 4, zwei neue FRs, vier neue Stories, Epic 9
in der Rahmung, fünf Epics in der Streichung, `sprint-status.yaml`.

---

## 1. Issue Summary

Das Projekt ist eine **Machbarkeitsstudie**: kann ein CV-Analysepfad für
die Partnerfirma so gebaut werden, dass er auf der Plattform von Scouts und Trainern
mit deren eigenem Bildmaterial läuft? Die Antwort des Projekts ist **nein**, und
die WBS-Abgabe soll belegen, **was geht, was nicht geht und wo die Grenze
verläuft**, gezeigt an einem Showcase auf dem eigenen Videomaterial.

Bisher trägt kein Artefakt dieses Ziel. Die Folgen sind messbar:

- Die PRD führt Goalgebra Forecast als MVP-Kern, obwohl Epic 5 nie gebaut wurde
  und mit dem Vision-only-Schnitt gegenstandslos ist.
- Epic 9 heißt "Zweistufiges Showcase" und plant in Story 9.1 ein
  Forecast-Review-Paket.
- 27 Stories in fünf Epics stehen auf `backlog`, die keinen Beitrag zum Ziel
  mehr leisten.
- Zwölf Befund-Artefakte aus den letzten fünf Tagen dokumentieren Grenzen. Sie
  gelten heute als Schulden im Ledger, obwohl sie **das Ergebnis der Studie**
  sind.

**Kategorie:** Strategischer Schwenk mit rückwirkender Neubewertung des
Bestands. Kein Implementierungsfehler.

---

## 2. Die These der Studie, und eine Korrektur daran

Die Studie braucht eine belegte These, sonst ist sie eine Sammlung von Zahlen.

**Robins Formulierung** war: die Modelle sind zu ungenau, um auf verschiedenem
Bildmaterial von Scouts und Trainern zu laufen.

**Diese Begründung tragen die eigenen Messungen nicht.**
`sprint-change-proposal-2026-07-22.md:19` hält fest:

> Auf dem echten Zielmaterial (10 Amateur-Matches, verschiedene Ligen, Plätze,
> Kameras) trackt dieselbe Off-the-shelf-Pipeline auf **8 von 10 Venues gut bis
> exzellent**, schwach nur auf 2 (Nacht, extreme Fisheye).

Und Zeile 39 desselben Dokuments nennt die zwei harten Venues namentlich:
132831 und **117092**. Damit ist **jede numerische Gütezahl des Projekts auf
einem der beiden schlechtesten Venues gemessen**: Detektions-Recall 0,658, die
15 von 22 Boxen je Frame, die Flackerrate, der Ball, die Kalibrierung. Auch der
15-Sekunden-Klipp im Dashboard ist ein Nachtspiel.

Ein Prüfer, der die Planungsartefakte liest, findet "8 von 10 gut bis exzellent"
und die These in Robins Formulierung fällt.

**Die These, die die Messungen tragen** (und die stärker ist):

> Die Detektion ist auf den meisten Venues brauchbar. Was strukturell nicht
> generalisiert, ist die **Abbildung von Pixel nach Meter**. Ein Fußballfeld
> trägt 22 verwertbare Landmarken, und genau **2 davon liegen im mittleren
> Felddrittel**. Ohne Korrespondenzen dort fällt die stückweise Homographie auf
> eine globale zurück, und jede Meter- und Sekundenzahl ist falsch. Scouts und
> Trainer wollen genau das Metrische. Mehr Trainingsdaten und ein besserer
> Detektor ändern daran nichts.

Belege, alle vorhanden:

| Aussage | Beleg |
|---|---|
| 22 Landmarken per Konstruktion, 2 im Mittelstreifen | `befunde-kalibrier-modellklasse-und-pass-decke-2026-07-29.md`, `preflight._landmarken()` |
| Auf dem echten Lauf fallen alle drei Streifen auf global zurück (Belege 10, 2, 10) | `calibration/kalibrierung.json` des Laufs `20260725T164213Z_d6683c` |
| In-Sample 0,816 m gegen Out-of-Sample 13,47 m, Stauchung 1,53 längs und 2,88 quer | `befunde-kalibrierung-out-of-sample-2026-07-28.md` |
| Das Gate prüft gegen die eigenen Fitpunkte und merkt es nicht | `configs/domain.yaml:646` |
| 97,85 Prozent der Positionen in einem 23-m-Band auf 68 m Feld | `befund-video-features` Rekonstruktion, aus `positionen.parquet` |
| Selbst-Nachtraining verschlechtert den Detektor (Recall 0,128 gegen 0,658) | `nachtrainings-gate-cv-detektor.json` |
| Der Ball ist findbar, aber nicht auswählbar | `befund-ball-selektor-2026-07-29.md` |
| Kein Trainingssatz auf Roboflow Universe, 3.431 Projekte gesichtet | `befunde-roboflow-universe-2026-07-29.md` |

**Eine Lücke, die die These offen lässt.** Es gibt 20 Dateien in vier Formaten
(14x 4096x1080, 2x 4096x1084, 2x 3840x1504, 2x 3840x1906). **Keine einzige
Gütezahl ist auf 4096x1080 gemessen**, also auf 14 von 20 Dateien, und dort
behauptet die Studie am meisten. Story 8.14 schließt das.

---

## 3. Impact Analysis

**Epic Impact.**

- **Epic 8 wird wieder eröffnet** (`done` → `in-progress`) und um vier Stories
  verlängert. Die drei Dashboard-Features sind Vision-Arbeit, sie gehören
  fachlich hierher. Die Stories 8.1 bis 8.10 werden **nicht** angefasst und
  nicht rückwirkend geteilt (Hausregel aus Epic 1 und 10).
- **Epic 9 behält seine FRs**, ändert aber die Rahmung von Produkt-Showcase auf
  Machbarkeitsbericht. Story 9.1 wird gestrichen.
- **Epic 3, 4, 5, 6, 7 werden gestrichen**, nicht verschoben. Das ist die
  Streichungs-Regel des Correct Course vom 2026-07-26, hier auf Epic-Ebene. Der
  Epic-Text bleibt als Beleg liegen.

**Story Impact.** Vier neue Stories (8.11 bis 8.14), eine Streichung (9.1), zwei
Neurahmungen (9.2, 9.3), 26 Streichungen in den Epics 3 bis 7.

**Artifact Conflicts.** PRD Abschnitt 1 (Vision) und Abschnitt 4.12
(Showcase-Verpackung), `epics.md` (FR-Liste, Epic-Liste, Epic 8 und 9),
`sprint-status.yaml`.

**Technical Impact.** Kein Code in diesem Vorschlag. Die vier Stories fassen
Code an, dieser Vorschlag nicht.

**Ledger Impact.** Die Befunde wechseln die Rolle von Schuld zu Ergebnis. Der
Ledger bleibt unverändert, aber `ledger-triage-2026-07-29.md` gilt fortan mit
dem Zusatz aus Abschnitt 6.

---

## 4. Detailed Change Proposals

### Ä1 — PRD Abschnitt 1, Vision

**ALT** (erster Absatz)

> Goalgebra ist eine lokale, webbasierte **Forecast-first
> Football-Intelligence-Plattform**. Der primäre Produktwert ist eine vor
> Anpfiff eingefrorene, reproduzierbare und ehrlich evaluierte
> Fußballprognose [...]

**NEU** (vorangestellter Block, der Rest bleibt als Historie stehen)

> **Projektziel ab 2026-07-30: Machbarkeitsstudie.** Goalgebra beantwortet eine
> Frage: kann ein CV-Analysepfad so gebaut werden, dass er auf der
> Plattform der Partnerfirma mit dem eigenen Bildmaterial von Scouts und Trainern
> läuft? Die belegte Antwort des Projekts ist **nein**, und die Studie zeigt
> **wo die Grenze verläuft**. Abgeliefert wird ein lauffähiger Showcase auf
> eigenem Videomaterial plus ein Bericht, der Können und Nicht-Können
> auseinanderhält. Die These und ihre Belege stehen in
> `sprint-change-proposal-2026-07-30.md` Abschnitt 2.
>
> Der Umfang ist damit **Goalgebra Vision, und nur Vision**. Die Abschnitte
> unten zu Forecast und Scout beschreiben den Stand vom 2026-07-15 und bleiben
> als Historie stehen. Sie sind kein Bauauftrag mehr.

### Ä2 — neue FR-51, Video-Wiedergabe der Analyse

> #### FR-51: Video-Wiedergabe der Analyse
>
> Das hochgeladene Video ist im Dashboard abspielbar. Die Auslieferung läuft
> über `/api/*` (AR-12), erlaubt Sprünge in der Zeitachse und startet nie von
> selbst.
>
> **Konsequenzen (testbar):**
>
> - Ein Vollabruf antwortet 200 mit `accept-ranges`, ein Bereichsabruf 206 mit
>   `content-range`, ein Bereich jenseits der Datei 416.
> - Eine unbekannte Analyse-ID und eine gelöschte Datei antworten 404, nie 500
>   (AR-7).
> - Das Video erscheint auch, solange der Tracking-Lauf noch läuft. Bei einer
>   Laufzeit von rund 4,5 Stunden je Halbzeit ist es die einzige
>   Rücklaufinformation.

### Ä3 — neue FR-52, Overlay über der Video-Wiedergabe

> #### FR-52: Overlay über der Video-Wiedergabe
>
> Die erkannten Personen werden über dem laufenden Video markiert. Die
> Markierung sitzt am Fußpunkt, das Team ist zweikanalig kodiert (UX-DR13). Eine
> Statusleiste nennt je Frame die Zahl erkannter Personen gegen die erwartete
> Zahl, damit die Lücke sichtbar ist statt vermutet.
>
> **Konsequenzen (testbar):**
>
> - Die Boxen kommen aus `tracks.parquet` in Bildkoordinaten. Die manuelle
>   Team-Korrektur ist angewendet, und die Ball-Filterung ist dieselbe wie im
>   Positionen-Slot, nicht eine zweite (Story 8.7).
> - Lücken **innerhalb** eines Fragments werden bis zu einem konfigurierten
>   Fenster überbrückt. Eine überbrückte Markierung ist von einer gemessenen
>   visuell unterscheidbar, weil sie sonst eine Detektion behauptet, die in dem
>   Frame nicht stattgefunden hat.
> - Die Antwort trägt Quellgeometrie und `start_time`, damit die
>   Frame-Zuordnung bei allen vier Videoformaten stimmt (14 von 20 Dateien
>   starten bei 1,0 s).
> - Keine Trikotnummer und keine stabile Personen-Beschriftung (AR-5). Keine
>   km/h und keine Meter je Spieler. Fragmentnummer und Konfidenz nur bei
>   Zeigerkontakt.

### Ä4 — vier neue Stories in Epic 8

**Story 8.11: Video-Auslieferung und Player-Panel**

> As an Analyst,
> I want das hochgeladene Video im Dashboard abspielen,
> So that ich sehe, worauf sich die Kennzahlen daneben beziehen.

Trägt FR-51. Umfang: ein GET-Endpunkt mit eigener Existenzprüfung plus ein
Panel im bestehenden Panel-Stapel. Kein Autostart, kein Download-Header.

**Story 8.12: Overlay über dem Video mit Lücken-Überbrückung**

> As an Analyst,
> I want die erkannten Personen über dem laufenden Video markiert sehen, mit
> einer Statusleiste, die je Frame die Erkennungslücke nennt,
> So that ich die Leistung des Detektors am Bild beurteilen kann statt an einer
> Tabelle.

Trägt FR-52. Das Halte-Fenster kommt mit der gemessenen Tabelle aus
`befund-overlay-tragfaehigkeit-2026-07-29.md` in `configs/domain.yaml`, nicht als
geratener Wert. Arbeitspunkt eine Sekunde: Sichtbarkeit von 0,24 auf 2,04 s,
Flackern von 10,5 auf 2,2 Prozent, Abdeckung von 15 auf 19 von 22.

**Story 8.13: 2D-Matchansicht in Videozeit mit ausgewiesener Skalen-Grenze**

> As an Analyst,
> I want die 2D-Ansicht synchron zum Video und über eine ganze Halbzeit
> bedienbar, mit sichtbarem Hinweis auf die Grenze der Projektion,
> So that ich die Spielzüge verfolgen kann, ohne die gestauchte Darstellung für
> die Wahrheit zu halten.

**Zuschnitt:** Diese Story **reparieren die Kalibrierung nicht**. Die Stauchung
ist das Ergebnis der Studie und bleibt stehen, sie wird ausgewiesen. Drei Teile:
ein Zeitfenster-Parameter am Positionen-Endpunkt (heute 143 MB je Halbzeit, kein
Limit), der Zeitanker statt `BASIS_FPS = 8` samt Prop für einen externen
Frame-Zeiger, und ein Hinweis, der die gemessene Stauchung benennt. Story 8.4
bleibt `done` und wird nicht wieder eröffnet.

**Story 8.14: Formatspanne des Detektors als Machbarkeits-Nachweis**

> As a Prüfer der Studie,
> I want die Detektionsgüte über alle vier Videoformate belegt, nicht nur über
> das Referenzformat,
> So that die Aussage "das trägt nicht auf fremdem Material" auf Zahlen steht
> und nicht auf einem Venue.

**Zuschnitt:** Sonde, kein Feature. Ohne Ground Truth sind nur GT-freie Größen
belegbar (Boxen je Frame gegen die erwartete Zahl, Sichtbarkeitsdauer,
Flackerrate, verworfene Detektionen außerhalb des Rasens), und genau die trägt
die 10-Venue-Sichtprüfung schon. Kurze Klippe genügen: 375 Frames kosteten 90 s,
ein 30-Sekunden-Klipp je Format also Minuten. Das Befund-Artefakt weist
ausdrücklich aus, dass es kein Recall ist.

### Ä5 — Epic 9 umrahmen

**Epic-Titel ALT:** "Zweistufiges Showcase"
**NEU:** "Showcase und Machbarkeitsbericht"

**Story 9.1 (`forecast-mvp-quickstart-und-review-paket`): GESTRICHEN.**
Begründung: Gate A und Epic 5 sind mit dem Vision-only-Schnitt gegenstandslos,
es gibt kein Forecast-MVP zu verpacken. Der Story-Text bleibt als Beleg liegen.

**Story 9.2 ALT:** "Finale README und gemessener Gesamt-Quickstart"
**NEU:** "Finale README und gemessener Quickstart des Vision-Pfads". Der
Quickstart führt durch genau den Pfad aus dem Ziel: Video rein, Preflight, Lauf
mit Fortschritt, Dashboard mit Video, Overlay, 2D-Ansicht, Kennzahlen mit
Qualitätsangabe und Team-Korrektur über einen Neustart hinweg.

**Story 9.3 ALT:** "Finales Demo-Video der Goalgebra-Kernflows"
**NEU:** "Machbarkeitsbericht und Demo-Video mit zwei Venues". Der Bericht
trennt Können von Nicht-Können und führt die These aus Abschnitt 2 mit ihren
Belegen. Das Demo-Video zeigt **zwei Läufe nebeneinander**, ein gutes Venue und
117092 als Nachtfall: derselbe Code, dieselben Ansichten, sichtbar
unterschiedliche Güte. Das ist die Studie als Bild und braucht keinen
Erklärsatz.

### Ä6 — fünf Epics streichen

Epic 3 (Scout Basis), 4 (Scout Intelligence), 5 (Forecast MVP), 6 (Vereins-Fit),
7 (Aufstellung und Kontext) werden **gestrichen, nicht verschoben**, samt ihrer
26 Stories. Begründung: Entscheid Robin, das Projekt ist eine Vision-Studie.
Die Epic- und Story-Texte bleiben in `epics.md` als Beleg liegen, die Einträge
verschwinden aus dem Rumpf von `sprint-status.yaml`, damit kein
`Umsetzungs-Lauf`-Lauf sie aufgreift (`.Umsetzungs-Lauf/policy.toml`, `[stories]`,
Quelle `sprint-status`).

FR-1 bis FR-39 sowie FR-44 bis FR-48 bleiben in der PRD stehen. Sie beschreiben
gebaute Funktion (Epics 1, 2, 10) oder gestrichenen Umfang, und beides ist für
den Bericht relevant.

---

## 5. Implementation Handoff

**Scope: Major.** Die Änderung an PRD und Epic-Bestand gehört zum Product Owner,
die vier Stories zum Developer.

**Reihenfolge und Blockaden:**

| # | Schritt | Aufwand | Blockiert von |
|---|---|---|---|
| 1 | Diesen Vorschlag anwenden (PRD, epics.md, sprint-status.yaml) | halber Tag | nichts |
| 2 | Story 8.11 Video-Auslieferung und Panel | ein Tag | 1 |
| 3 | Story 8.12 Overlay | 2 bis 3 Tage | 2 |
| 4 | Story 8.14 Formatspanne | halber Tag | 1, läuft parallel |
| 5 | Story 8.13 2D-Ansicht | ein Tag | 1 |
| 6 | Story 9.2 und 9.3 | 2 Tage | 2 bis 5 |

Summe rund 7 bis 8 Tage. **Die Kalibrierung ist kein Posten mehr**, und das ist
der wichtigste Unterschied zur Reihenfolge vom 2026-07-29: sie war dort Schritt
4 mit dem Vermerk "nicht belastbar zu schätzen" und blockierte Feature C. Als
Ergebnis der Studie statt als Mangel kostet sie null Tage und trägt den Bericht.

**Erfolgskriterien:**

1. Die PRD nennt die Machbarkeitsstudie als Ziel im ersten Absatz.
2. FR-51 und FR-52 stehen in PRD und `epics.md`, beide mit testbaren
   Konsequenzen.
3. `sprint-status.yaml` führt 8.11 bis 8.14 auf `backlog`, Epic 8 auf
   `in-progress`, 9.1 entfernt, die Epics 3 bis 7 samt Stories entfernt.
4. Der Kopfkommentar von `sprint-status.yaml` steht auf dem 2026-07-30 und
   behauptet nicht mehr "alle auf ready-for-dev" (Stand 2026-07-27).
5. Die drei Test-Suiten laufen unverändert grün. Dieser Vorschlag fasst keinen
   Code an, und genau das ist zu belegen.

**Was ausdrücklich NICHT Teil dieses Vorschlags ist:**

- Der Kalibrier-Fit. Er bleibt wie er ist und wird berichtet.
- Ein weiterer Anlauf auf den Ball. Gemessen erledigt.
- Story 8.8 mit einer Ball-Klasse. Wäre der einzige Weg zum Ball, ist aber
  Nachtraining, und das ist auf diesem Material gemessen gescheitert.
- Die Migration des Ledgers auf das DW-Format. Mechanisch, 61 Einträge, nach der
  Abgabe.

---

## 6. Nachtrag zur Ledger-Triage vom 2026-07-29

`ledger-triage-2026-07-29.md` partitioniert 62 Einträge nach Baubarkeit. Mit dem
Machbarkeits-Ziel verschiebt sich die Bedeutung, nicht die Partition: die 46
blockierten und 9 übersprungenen Einträge sind jetzt **Belegmaterial des
Berichts** statt aufgeschobener Arbeit. Der Satz "Das Ledger ist kein
Arbeitsvorrat, es ist eine Risiko-Dokumentation" aus Abschnitt 4 stimmt weiter
und wird zur Stärke: eine Studie, die 62 dokumentierte Grenzen mit Fundstelle
vorweist, belegt ihre eigene Sorgfalt.

Für Story 9.3 ist der Ledger damit eine Quelle und keine Altlast.
