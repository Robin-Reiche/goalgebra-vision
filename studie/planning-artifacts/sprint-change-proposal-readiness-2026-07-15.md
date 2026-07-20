# Sprint Change Proposal: Implementation Readiness

**Projekt:** wbs_final_project / Goalgebra  
**Datum:** 2026-07-15  
**Auslöser:** `implementation-readiness-report-2026-07-15.md`  
**Änderungsklasse:** Moderate  
**Status:** Freigegeben und synchronisiert  
**Ausführungsmodus:** Batch

## 1. Issue Summary

Der Implementation-Readiness-Report bewertet die Planung mit **NEEDS WORK**. Die fachliche Abdeckung ist vollständig (50 von 50 FRs), aber einzelne Planungsartefakte widersprechen einander oder lassen spätere Abnahmen offen:

- Das PRD-Addendum verwendet noch den alten Namen SquadVector, die alte Momentum-Kaskade und unzulässig breite Gesundheitssignale.
- AD-8 verbietet alle Browser-Requests außerhalb `/api/*`, obwohl die bereits umgesetzte Foto-/Wappen-Funktion eng begrenzte Hotlinks nutzt.
- AD-11 erlaubt zunächst Verletzungs-Tags und schränkt dies erst im Folgeabsatz wieder ein.
- Story 2.4 verweist rückwirkend auf Epic 10.
- Story 5.3 macht das NFR-6-Ziel für `/vorhersagen` nicht messbar.
- Mehrere spätere Stories verschieben fachliche Entscheidungen oder Qualitätsgrenzen in die Umsetzung.
- Die tatsächliche Lieferreihenfolge und die geteilten Gates der Epics 7 und 9 sind nur als Prosa dokumentiert.

Die Probleme wurden nach der Forecast-first-Kurskorrektur entdeckt. Sie ändern weder Produktvision noch FR-Umfang, können aber Gate A und spätere Abnahmen uneindeutig machen.

### Evidenz

- PRD, UX und Epics verlangen Spielerfoto-Hotlinks mit Fallback; AD-8 schließt sie wörtlich aus.
- `configs/domain.yaml` enthält bereits aktivierte Vorlagen für Spielerfotos und Vereinswappen.
- AD-11 enthält gleichzeitig die alte Ausnahme für Verletzungs-/Sperren-Tags und die neuere, engere Availability-Regel.
- Story 2.4 beginnt ein Momentum-AC mit „die in Epic 10 vervollständigten Momentum-Datenbasen“.
- PRD NFR-6 umfasst die Forecast-Übersicht; Story 5.3 enthält keinen Performance-Check.
- Epic 5 ist noch `backlog`; die Korrekturen können vor Gate A ohne Rollback erfolgen.
- Es ist kein Git-Remote und keine bestehende CI-Konfiguration vorhanden.

## 2. Impact Analysis

### Epic- und Story-Auswirkung

| Bereich | Auswirkung |
|---|---|
| Epics 1, 2 und 10 | Bleiben `done`. Keine nachträgliche Aufteilung; Enabler-/Remediation-Charakter und Lessons Learned werden dokumentiert. |
| Epic 5 | Bleibt nächstes Produkt-Gate. Story 5.3 erhält den fehlenden Performance-Vertrag. |
| Epics 3, 4, 6 und 8 | IDs bleiben stabil. Offene Entscheidungen und große Stories erhalten vorgeschaltete beziehungsweise interne Abnahme-Gates. |
| Epic 7 | Bleibt ein Epic, erhält aber getrennte Teilgates 7A und 7B. |
| Epic 9 | Bleibt ein Epic, erhält getrennte Teilgates 9A und 9B sowie einen festen Scout-Finalscope. |
| Sprint-Status | Keine Statusänderung, da keine Epics oder Stories hinzugefügt, entfernt oder umnummeriert werden. |

### Artefaktkonflikte

- **PRD/Addendum:** Branding, Momentum, Availability-Grenze und UJ-Traceability.
- **Architecture Spine:** AD-8 und AD-11 sind widersprüchlich; Deferred-Entscheidungen brauchen Wiedervorlage vor der jeweiligen Story.
- **UX:** Bibliothekswahl ist noch als offen formuliert; das Zwei-Sekunden-Ziel fehlt als Surface-Vertrag.
- **Epics:** Vorwärtsabhängigkeit, fehlendes Forecast-Performance-AC, unbestimmter Finalscope und offene Qualitätsentscheidungen.
- **CI:** derzeit nicht anwendbar, weil kein Remote-Repository konfiguriert ist.

### MVP-Auswirkung

Gate A und Gate B bleiben unverändert. Gate A darf erst starten, wenn Addendum, AD-8, AD-11 und Story 5.3 konsistent sind. Für spätere Stories werden Entscheidungen vorgezogen; es entsteht kein zusätzlicher Produktumfang.

## 3. Recommended Approach

**Gewählt: Direct Adjustment.**

1. Inkonsistente Verträge direkt korrigieren.
2. Erledigte Epics nicht kosmetisch neu schneiden.
3. Keine neuen Epic-/Story-IDs anlegen; große Backlog-Stories intern in prüfbare Gates teilen.
4. Die Lieferreihenfolge maschinenlesbar als Stufenliste dokumentieren.
5. Fachliche Entscheidungen spätestens vor Start der betroffenen Story versioniert einfrieren.

### Alternativen

| Option | Bewertung |
|---|---|
| Rollback von Epics 2/10 | Nicht sinnvoll: hoher Aufwand, kein zusätzlicher Nutzerwert. |
| Komplette Neunummerierung | Nicht sinnvoll: erzeugt Referenz- und Tracking-Arbeit ohne fachlichen Gewinn. |
| Neue Epics/Stories für jeden Befund | Nicht sinnvoll: widerspricht der Projektpräferenz für wenige, grobe Stories. Interne Gates genügen. |
| MVP-Verkleinerung | Nicht erforderlich: FR-Abdeckung und Gate-Ziele bleiben erreichbar. |

**Aufwand:** niedrig für Gate-A-Korrekturen, mittel für alle Backlog-Verträge.  
**Risiko:** niedrig nach den unmittelbaren Korrekturen; CV bleibt technisch hochriskant, aber isoliert.  
**Zeitwirkung:** kein Rollback; kurze Planungsbereinigung vor Gate A, spätere Entscheidungsarbeit wird vor die jeweilige Story gezogen.

## 4. Detailed Change Proposals

### 4.1 PRD-Addendum

#### ADD-1: Name

**ALT:** `# PRD-Addendum: SquadVector`

**NEU:** `# PRD-Addendum: Goalgebra`

**Begründung:** Öffentlicher Produktname ist seit der freigegebenen Kurskorrektur Goalgebra; stabile technische `squadvector_*`-Namen bleiben davon unberührt.

#### ADD-2: Momentum

**ALT:** Eigene Momentum-Berechnung ist Primärquelle, Sofascore-Momentum Fallback.

**NEU:** Verbindliche Kaskade:

1. unverändertes Sofascore-Quell-Momentum,
2. Gefahren-Momentum aus Schüssen mit xG,
3. Gefahren-Momentum aus Schusszeitpunkten ohne xG,
4. keine Anzeige ohne Datenbasis.

Tore, Karten und Wechsel sind Marker, keine Impulse; die alte Event-Formel bleibt entfernt.

#### ADD-3: Aufstellungsprognose

**ALT:** Features umfassen „Sperren, News-Verletzungssignale“.

**NEU:** Die Basisprognose bleibt kontextfrei. Nur ein grober, separat bestätigter Verfügbarkeitsstatus darf eine eigene, versionierte Modellfassung anreichern. Verletzungsgründe und gesundheitliche Klartexte werden weder persistiert noch als Feature verwendet.

### 4.2 PRD-Traceability

Nur historische Inline-Verweise werden korrigiert; FR-Inhalte bleiben unverändert:

| Abschnitt | ALT | NEU |
|---|---|---|
| FR-3 Vorhersage-Badge | UJ-4 | UJ-2 |
| Spieldetailbeschreibung | UJ-1, UJ-2, UJ-4 | UJ-1, UJ-2 |
| Spieler-Profil und Suche | UJ-2, UJ-3 | UJ-4 |
| Similar Player/Rollen/Vergleich | UJ-2 | UJ-4 |
| SV-Rating | UJ-1, UJ-2 | UJ-4 |
| CV-Videoanalyse | UJ-5 | UJ-3 |

### 4.3 Architecture Spine

#### ARCH-1: AD-8 Hotlink-Ausnahme

**ALT:** „Das Frontend macht zur Laufzeit keine Requests außer `/api/*`: alle Assets sind im Repo gebündelt.“

**NEU:** Das Frontend macht zur Laufzeit keine Requests außerhalb `/api/*`, mit genau einer Asset-Ausnahme: Spielerfotos und Vereinswappen dürfen als Browser-`img` von den in `meta.parameters.bild_templates` ausgewiesenen Hosts geladen werden. Keine URL wird im Feature-Code hartkodiert, kein Bild wird durch API, Repo, Snapshot oder `seed/` geleitet. Bei deaktivierter Vorlage, Offline-Betrieb, fehlender ID oder Ladefehler greift der definierte Initialen-/Leer-Fallback ohne Layout-Sprung. Andere Skripte, Fonts, Styles und Assets bleiben lokal gebündelt.

**Begründung:** Entspricht dem bereits umgesetzten, konfigurierbaren Vertrag und hält die Ausnahme eng.

#### ARCH-2: AD-11 Signal-Isolation

**ALT:** „einzige dokumentierte Ausnahme: Verletzungs- und Sperren-Tags als ausgewiesenes Feature der Aufstellungs-Prognose“ plus widersprechende Kurskorrektur.

**NEU:** Berichteter Spielerkontext ist in allen sportlichen Feature-Views nicht referenzierbar. Ausschließlich ein grober, separat bestätigter Verfügbarkeitsstatus darf eine eigene `model_version` der Aufstellungsprognose anreichern. Quelle, Status und Lineage werden ausgewiesen. Gesundheitsbezogene Gründe oder Klartexte werden vor dem Cache-Write verworfen und nie persistiert. Ein Lineage-Test erzwingt die Grenze.

Der nachgestellte Kurskorrektur-Absatz wird in diese eine Regel integriert, damit keine zwei Wahrheiten verbleiben.

#### ARCH-3: Deferred-Entscheidungen

Die Wiedervorlage wird präzisiert:

- Spielstil-Taxonomie: Entscheidung vor Story 6.1, nicht in Story 6.1.
- CV-Modell/Tracker: Auswahl-Gate vor Story 8.2.
- Heatmap-Tiefenpfad: Fokusliste und Qualitätsvertrag vor Story 3.5.
- Web-E2E/CI: erst bei vorhandenem Remote-Repository; aktuell N/A.

### 4.4 UX Experience Spine

#### UX-1: Bibliothekswahl

**ALT:** „Radar über Recharts oder visx … offene Architektur-Entscheidung“.

**NEU:** Radar, Linien und Balken verwenden Recharts; Heatmaps und Pitch verwenden D3-Scales plus Canvas. Feature-Code greift nur über die gemeinsame Chart-Schicht darauf zu.

#### UX-2: Performance-Vertrag

Unter `State Patterns` wird ergänzt:

> **Forecast-Übersicht bereit:** Auf der dokumentierten Referenzumgebung und mit dem repräsentativen Beispiel-Snapshot ist `/vorhersagen` spätestens 2,0 Sekunden nach Navigation mit Tabelle oder definiertem Leerzustand interaktiv. Skeleton-Zeit zählt mit. Der Messlauf dokumentiert Umgebung, Snapshot, Dauer und Query-Anzahl; die Query-Anzahl wächst nicht pro Spielzeile.

### 4.5 Epics und Stories

#### EPIC-1: Maschinenlesbare Lieferstufen

Im Frontmatter von `epics.md` wird ergänzt:

```yaml
executionOrder:
  - [epic-1]
  - [epic-2]
  - [epic-10]
  - [epic-5]
  - [story-9.1]
  - [epic-8]
  - [epic-3]
  - [epic-4]
  - [epic-6, story-7.1, story-7.2]
  - [story-7.3, story-7.4]
  - [story-9.2, story-9.3]
```

Einträge derselben Stufe sind voneinander unabhängig und dürfen in beliebiger Reihenfolge umgesetzt werden. Damit entfällt die unbegründete Sequenzbindung von Epic 6 an Story 7.2.

#### EPIC-2: Geteilte Liefergates ohne neue IDs

- **Gate 7A – Forecast Plus:** Stories 7.1 und 7.2; abgeschlossen unabhängig vom berichteten Kontext.
- **Gate 7B – Berichteter Spielerkontext:** Stories 7.3 und 7.4; eigener Abschlussstatus nach Epic 6.
- **Gate 9A – Forecast Review Package:** Story 9.1.
- **Gate 9B – Finale Showcase-Verpackung:** Stories 9.2 und 9.3.

Epic 7 und Epic 9 bleiben aus Stabilitätsgründen bestehen; Teilstatus werden in `epics.md` dokumentiert, nicht als neue Sprint-Status-IDs erzeugt.

#### STORY-1: Story 2.4 / 10.3 entflechten

**Story 2.4 ALT:** „Given die in Epic 10 vervollständigten Momentum-Datenbasen …“

**Story 2.4 NEU:**

> **Given** eine im Snapshot vorhandene Momentum-Reihe  
> **When** der Details-Tab rendert  
> **Then** zeigt die bestehende Graph-Komponente Reihe, Herkunft, zugängliche Datentabelle und Marker; fehlt die Reihe, bleibt die Sektion ausgeblendet.

Story 2.4 besitzt Timeline, generischen Graph-Consumer und Absenzverhalten. Story 10.3 besitzt exklusiv Shotmap-Ingest, finale Quellkaskade, Fallback-Berechnung, Kalibrierungsreport sowie Tor-/Karten-/Elfmeter-Marker. Beide Stories bleiben `done`; die Änderung korrigiert nur die Abnahmeverantwortung.

#### STORY-2: Story 5.3 Performance

Ergänztes AC:

> **Given** der repräsentative Beispiel-Snapshot und die dokumentierte Referenzumgebung  
> **When** `/vorhersagen` in einem reproduzierbaren Performance-Check geöffnet wird  
> **Then** ist Tabelle oder definierter Leerzustand einschließlich Skeleton-Zeit in weniger als 2,0 Sekunden interaktiv (NFR-6)  
> **And** dokumentiert der Check Snapshot, Umgebung, fünf Messläufe und den schlechtesten Wert  
> **And** bleibt die Query-Anzahl bei wachsender Spielzahl konstant; ein Query je Zeile lässt den Check scheitern.

Zusätzlich wird NFR-6 im Requirements Inventory um die Forecast-Übersicht ergänzt.

#### STORY-3: Story 9.2 fester Finalscope

**ALT:** „Gate A und Gate B sowie die für den Abschluss ausgewählten Scout-Stories“.

**NEU:** Pflicht für Gate 9B sind Gate A, Gate B sowie die user-facing Scout-Stories **3.1, 3.2, 4.1, 4.2 und 4.5**. Weitere abgeschlossene Scout-Stories dürfen dokumentiert und demonstriert werden, sind aber keine Gate-Voraussetzung.

Damit sind Spielerprofil und Suche, Rating samt Validierung sowie Similar Player/Radar der feste Scout-Nachweis. Vereins-Fit und berichteter Kontext bleiben Post-MVP-Ausbau.

#### STORY-4: Story 6.1 Taxonomie vorziehen

Vor Story 6.1 wird eine kurze Produkt-/Modellentscheidung versioniert. Default, sofern die Dateninventur keinen Widerspruch zeigt:

| Dimension | Wertebereich | Ableitungsbasis |
|---|---:|---|
| Ballbesitzorientierung | 0–100 | Ballbesitz-Perzentil |
| Direktheit | 0–100 | Anteil langer Bälle und Vorwärtsprogression |
| Flügelnutzung | 0–100 | Flanken- und Außenbahnanteil |
| Defensivaktivität | 0–100 | Tacklings, Interceptions und Balleroberungen je gegnerischem Besitz |

Alle Werte sind Liga-/Saison-Perzentile; nicht belegbare Dimensionen sind `null`, nie 0. Story 6.1 konsumiert die Entscheidung und definiert die Liste nicht mehr erstmals selbst.

#### STORY-5: Story 3.5 Heatmap-Tiefenpfad

Vor Story-Start wird `configs/domain.yaml` um eine begrenzte `heatmaps.fokus_spieler_ids`-Liste ergänzt. Zulässig sind höchstens 20 kanonische Spieler-IDs mit mindestens fünf abgedeckten Spielen und 200 nutzbaren Roh-Events. Der Fallback rendert nur diese IDs. Der Qualitätscheck erzwingt gültige Pitch-Grenzen, nichtnegative Dichte, eine auf 1 ± 1 % normalisierte Dichtesumme sowie sichtbare Spiel-/Event-Coverage. Reicht die Basis nicht, erscheint die bestehende Gapbox.

#### STORY-6: Story 4.1 interne Abnahme

Story 4.1 bleibt eine Story, erhält aber zwei getrennte Abnahme-Gates:

1. **4.1A Modell/Leakage:** Feature-View-Isolation, Ergebnis- und Referenzrating-Sperren, temporale Validierung und Rating-Artefakt.
2. **4.1B Serving/UI:** API-Projektion und Rating-Chips; beginnt erst nach grünem 4.1A.

Der Story-Status darf erst `done` werden, wenn beide Gates einzeln belegt sind.

#### STORY-7: Story 8.2 Auswahl-Gate

Vor dem Voll-Lauf werden mindestens zwei lizenzzulässige Detector-/Tracker-Kombinationen auf demselben annotierten Segment des versionierten Referenzvideos verglichen. Der Entscheid dokumentiert Kandidaten, Versionen, Lizenz, Hardware, Laufzeit, Detection Precision/Recall, Track-Abdeckung und ID-Wechsel. Mindestwerte werden vor dem Lauf in `configs/domain.yaml` eingefroren; nur eine Kombination, die alle Muss-Schwellen erfüllt, darf als gewählter Stack in Story 8.2 eingehen. Erfüllt keine Kombination die Schwellen, wird Story 8.2 nicht still fortgesetzt.

#### STORY-8: Story 8.3 interne Gates und Heuristik-Evaluation

Story 8.3 erhält zwei getrennte Abnahme-Gates:

1. **8.3A Geometrie:** Feldkalibrierung, Kamerakompensation, Pitch-Koordinaten und Reprojektionsgüte.
2. **8.3B Aggregation:** physische Metriken, Ballbesitz sowie Pass-/Schuss-Heuristiken; beginnt nach grünem 8.3A.

Pass-/Schuss-Heuristiken werden gegen mindestens zehn annotierte Videominuten ausgewiesen. Startschwellen: Pass-Präzision ≥ 0,70, Schuss-Präzision ≥ 0,60; Recall und Stichprobengröße werden immer berichtet. Unterhalb der Schwelle bleibt der Wert sichtbar als „eingeschränkt belastbar“ degradiert und darf Gate B nicht als belastbare Kennzahl passieren.

#### STORY-9: Erledigte Sammelstories

Epic 1 und Epic 10 werden als abgeschlossene technische Enabler-/Remediation-Pakete markiert. Stories 1.1 sowie 10.1–10.3 werden nicht rückwirkend geteilt. Neue Restarbeit darf nicht in ihnen wiedereröffnet werden, sondern braucht einen separat abnehmbaren Backlog-Eintrag.

#### STORY-10: CI

**N/A im aktuellen Lauf.** Das Repository besitzt keinen konfigurierten Remote und keine CI-Pipeline. Lokale Checks bleiben bindend. Sobald ein Remote zur Bewertung oder Zusammenarbeit eingeführt wird, ist vor dem ersten Remote-Merge ein minimaler Lauf für Python-Tests, Web-Build, OpenAPI-Drift und zentrale Artefakt-/Lineage-Checks erforderlich.

## 5. Implementation Handoff

**Klassifikation:** Moderate.

### Reihenfolge

1. Vor Gate A: Addendum, PRD-UJ-Verweise, AD-8, AD-11, UX-Performance und Story 5.3 aktualisieren.
2. Danach Gate A / Epic 5 umsetzen.
3. Vor Story 8.2: CV-Auswahl-Gate abschließen; vor 8.3 die zwei internen Gates und Heuristik-Schwellen festhalten.
4. Vor Story 3.5: Fokusliste einfrieren.
5. Vor Story 6.1: Spielstil-Taxonomie bestätigen und versionieren.
6. Vor Gate 9B: festen Scout-Scope 3.1, 3.2, 4.1, 4.2 und 4.5 abnehmen.

### Zuständigkeiten

- **PO/Developer:** PRD/Addendum, Epics, Story-ACs, maschinenlesbare Lieferstufen und Teilgates.
- **Architect:** AD-8, AD-11 und Deferred-Wiedervorlagen.
- **UX:** Recharts/D3-Festlegung und messbarer `/vorhersagen`-Zustand.
- **Developer/QA:** Performance-, Lineage-, CV-Auswahl-, Heatmap- und Heuristik-Nachweise.

### Erfolgskriterien

- Keine widersprüchliche Hotlink- oder Availability-Regel bleibt bestehen.
- Story 2.4 besitzt keine Vorwärtsabhängigkeit.
- `/vorhersagen` hat ein reproduzierbares NFR-6-AC ohne N+1.
- Gate- und Ausführungsreihenfolge sind maschinenlesbar.
- Jede offene Modell-/UX-Entscheidung ist vor der betroffenen Story eingefroren.
- Erledigte Arbeit bleibt unverändert `done`; kein Rollback und keine kosmetische Neunummerierung.

## 6. Correct-Course Checklist

| ID | Status | Ergebnis |
|---|---|---|
| 1.1 | [x] | Kein einzelner Trigger-Story-Fehler; Readiness-Review nach Forecast-first-Synchronisierung. |
| 1.2 | [x] | Artefaktwidersprüche und unvollständige Abnahmeverträge. |
| 1.3 | [x] | Konkrete Textstellen, Statusdatei und vorhandene Config geprüft. |
| 2.1–2.5 | [x] | Bestehende Epics bleiben erreichbar; Reihenfolge wird maschinenlesbar, Teilgates werden ergänzt. |
| 3.1 | [x] | PRD-Ziele/MVP bleiben; Addendum und UJ-Verweise werden korrigiert. |
| 3.2 | [x] | AD-8, AD-11 und Deferred-Wiedervorlagen betroffen. |
| 3.3 | [x] | Bibliothekswahl und Forecast-Performance betroffen; Accessibility bleibt unverändert. |
| 3.4 | [x] | CI aktuell N/A; lokale Checks bleiben. |
| 4.1 | [x] Viable | Direct Adjustment, Aufwand mittel, Risiko niedrig. |
| 4.2 | [x] Not viable | Rollback ohne Nutzen. |
| 4.3 | [x] Not needed | MVP-Scope bleibt erreichbar. |
| 4.4 | [x] | Direct Adjustment gewählt. |
| 5.1–5.5 | [x] | Issue, Impact, Deltas, MVP-Folge und Handoff dokumentiert. |
| 6.1–6.2 | [x] | Vorschlag vollständig und gegen aktuelle Artefakte geprüft. |
| 6.3 | [x] | Robin hat den Gesamtvorschlag am 2026-07-15 mit „passt“ freigegeben. |
| 6.4 | [N/A] | Keine Epic-/Story-IDs oder Statuswerte ändern sich. |
| 6.5 | [x] | Handoff, Reihenfolge und Erfolgskriterien sind verbindlich dokumentiert. |

## 7. Approval Record

Robin hat den vollständigen Vorschlag am 2026-07-15 mit **„passt“** freigegeben. Die Freigabe umfasst alle in Abschnitt 4 beschriebenen Änderungen. `sprint-status.yaml` bleibt unverändert, weil keine Epic-/Story-IDs oder Statuswerte geändert werden.

## 8. Synchronisierungsnachweis

Nach Freigabe wurden aktualisiert:

- PRD-Addendum: Goalgebra-Name, Chart-Stack, Source-first Momentum und Availability-Grenze.
- PRD: historische UJ-Verweise.
- Architecture Spine: AD-8, AD-11 und Deferred-Wiedervorlagen.
- EXPERIENCE: feste Chart-Bibliotheken und messbarer Forecast-Performance-Zustand.
- `epics.md`: maschinenlesbare Lieferstufen, Teilgates, Abnahmeverantwortung, Performance-AC, fester Finalscope sowie vorgeschaltete/interne Qualitätsgates.

Die frühere freigegebene Forecast-first-Kurskorrektur und alle bestehenden Sprint-Statuswerte blieben erhalten.
