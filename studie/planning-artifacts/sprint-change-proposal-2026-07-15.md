# Sprint Change Proposal: Goalgebra Forecast-first

**Projekt:** wbs_final_project  
**Datum:** 2026-07-15  
**Änderungsklasse:** Major  
**Status:** Freigegeben  
**Ausführungsmodus:** Inkrementell; alle Einzelvorschläge durch Robin genehmigt

## 1. Issue Summary

Nach Abschluss der Epics 1, 2 und 10 wurde die öffentliche Marke von SquadVector zu **Goalgebra** weiterentwickelt. Die zugehörige Produktentscheidung positioniert Goalgebra als **Forecast-first Football-Intelligence-Plattform**. PRD, UX und Epic-Reihenfolge beschreiben das Produkt dagegen weiterhin überwiegend als Match-Center mit anschließendem Scouting-Flow. Die zentrale Forecast-Funktion liegt dort erst hinter den noch nicht begonnenen Epics 3 und 4.

Gleichzeitig muss die vollständige CV-Videoanalyse als **Goalgebra Vision** erhalten bleiben. Sie ist kein optionales Forecast-Feature, sondern ein klar abgegrenzter und verpflichtender **Praktikumsstrang**.

Die Abweichung ist strategisch und nicht durch eine einzelne fehlerhafte Story entstanden. Ohne Korrektur würde die nächste Umsetzung mit Epic 3 die alte Scout-first-Positionierung weiter verfestigen und den ersten beweisbaren Produktwert – reproduzierbar evaluierte Fußballprognosen – unnötig verzögern.

### Evidenz

- Epics 1, 2 und 10 sind laut `sprint-status.yaml` abgeschlossen; Epics 3 bis 9 sind noch im Backlog und können ohne Rollback neu geordnet werden.
- Die Naming-/Vision-Arbeit definiert Forecasting als Kern der Marke Goalgebra.
- PRD und UX starten derzeit bei Spielen beziehungsweise Spielerprofilen; Epic 5 „Spielvorhersage“ ist erst Baustufe 6.
- Die Architektur enthält bereits die wesentlichen Forecast-Grundlagen: Pipeline–Snapshot–Serving-Trennung, temporale Splits, Modellartefakte und append-only Prognose-Ledger.
- Epic 8 ist technisch weitgehend separierbar, enthält aber unnötige Abhängigkeiten zu Scout-Heatmaps und teilt derzeit ein globales Job-Lock mit dem Snapshot-Refresh.

### Problem Statement

Die Planungsartefakte und die Backlog-Reihenfolge müssen Goalgebra als Forecast-first Produkt ausrichten, ohne fertige Arbeit zurückzurollen und ohne Goalgebra Vision zu kürzen oder still in den allgemeinen Produktumfang einzugliedern.

## 2. Impact Analysis

### 2.1 Epic- und Sprint-Auswirkung

| Bereich | Aktueller Zustand | Auswirkung |
|---|---|---|
| Epics 1, 2, 10 | erledigt | Bleiben unverändert; bilden Plattform-, Match- und Datenfundament. |
| Epic 5 | Backlog, nach Epic 3/4 eingeplant | Wird zum nächsten Epic und zum Forecast-MVP-Gate. |
| Epic 8 | spätes, risikoreiches CV-Epic | Bleibt vollständig verpflichtend und folgt nach dem frühen Forecast-Showcase. |
| Epics 3 und 4 | nächster geplanter Scout-Block | Werden als Goalgebra Scout klar Post-MVP eingeordnet. |
| Epic 7 | mischt Aufstellung, Spielerforecast und News | Wird fachlich und zeitlich in drei Teilstränge zerlegt. |
| Epic 6 | Transfer-Fit | Bleibt nach Scout Intelligence; keine Abhängigkeit zu News. |
| Epic 9 | nur finales Showcase | Wird in frühes Forecast-Paket und finales Gesamtpaket geteilt. |

Es ist kein Rollback erforderlich. Bereits abgeschlossene Stories bleiben `done`; alle betroffenen Stories sind noch `backlog`.

### 2.2 Artefaktkonflikte

**PRD**

- Marke, Vision, Zielgruppen und Journeys sind Scout-/Match-first.
- MVP enthält den gesamten Funktionsumfang ohne priorisierte Produktgates.
- Forecast-Qualitätsziele sind weniger verbindlich als die neue Positionierung verlangt.
- News-Anforderungen erlauben zu breite Ableitungen über Spieler und Quellen.

**Architecture Spine**

- Die Grundarchitektur unterstützt den Kurswechsel, aber explizite Modulgrenzen fehlen.
- Forecast-Feature-Ausschlüsse und Cutoff-Regeln müssen als Invarianten präzisiert werden.
- Vision besitzt unnötige Scout-Abhängigkeiten und konkurriert über ein globales Lock mit Forecast-Refreshes.
- AD-5 beschreibt noch eigenes Event-Momentum als primär und widerspricht der bereits beschlossenen und implementierten Source-first-Kaskade.
- Für quellengebundenen Spielerkontext fehlen Daten-, Provenienz- und Profiling-Grenzen.

**UX**

- „Spiele“ statt „Vorhersagen“ ist der Standard-Einstieg.
- Forecast, Vision und Scout werden nicht als Produktfamilie mit unterschiedlichen Gates dargestellt.
- Für News fehlen sichere Muster für Quellenstatus, Widersprüche und zeitgebundene Ereignisse.

**Epics und Sprint-Tracking**

- Die aktuelle Reihenfolge erzeugt den falschen nächsten Implementierungsschritt.
- Epic 7 koppelt Funktionen mit unterschiedlichen Abhängigkeiten.
- Epic 8 hängt für eine Darstellungsprimitive unnötig von Epic 3 ab.
- Epic 9 liefert Beurteilbarkeit erst am Projektende.

## 3. Recommended Approach

Empfohlen wird eine Kombination aus **MVP-Neuschnitt** und **direkter Anpassung**:

1. Keine Rücknahme abgeschlossener Epics.
2. Forecast als eigenständiges, unmittelbar umzusetzendes MVP-Gate.
3. Frühes, reproduzierbares Forecast-Showcase vor weiteren Produktsträngen.
4. Goalgebra Vision danach als vollständiges, verpflichtendes Praktikums-Gate.
5. Goalgebra Scout und Forecast-Plus schrittweise nachgelagert.
6. Architektur- und UX-Verträge werden vor der nächsten Story synchronisiert.

### Abgewogene Alternativen

| Option | Bewertung |
|---|---|
| Nur direkte Backlog-Anpassung | Machbar, aber unzureichend: PRD, UX und Architektur würden weiter ein anderes Produkt versprechen. Aufwand mittel, Risiko mittel. |
| Rollback abgeschlossener Arbeit | Abgelehnt: hoher Aufwand und hohes Risiko bei geringem Nutzen. Das bestehende Fundament ist wiederverwendbar. |
| Vollständiger MVP-Review | Notwendig, aber allein zu abstrakt; muss mit konkreten Artefaktänderungen kombiniert werden. |

### Aufwand, Risiko und Zeitwirkung

- **Planungsaufwand:** mittel – mehrere Artefakte werden konsistent überarbeitet.
- **Implementierungsrisiko:** mittel – Epic 5 rückt vor, basiert aber auf dem fertigen Daten- und Match-Fundament.
- **Vision-Risiko:** hoch, aber isoliert – Modell-/Tracker-Wahl und Videoqualität bleiben die größten technischen Unsicherheiten.
- **Zeitwirkung:** früherer beweisbarer Produktwert durch Forecast-MVP; das vollständige Projekt wird nicht verkürzt, sondern in prüfbare Gates gegliedert.
- **Scope-Klassifikation:** Major; PM-/Architektur-/PO-Abstimmung ist erforderlich.

## 4. Detailed Change Proposals

## 4.1 PRD

### PRD-1: Titel und Vision

**ALT:** SquadVector als datengetriebene Scouting-Plattform mit Match-Center, Spielerprofilen, Ratings, Similar Player, Fit, Prognosen und CV in weitgehend gleichrangigem Umfang.

**NEU:** Goalgebra ist eine **Forecast-first Football-Intelligence-Plattform** ohne Wettprodukt-Positionierung. Die Produktfamilie besteht aus:

1. **Goalgebra Forecast** – Kern und MVP.
2. **Goalgebra Vision** – klar abgegrenzter, verpflichtender Praktikumsstrang.
3. **Goalgebra Scout** – nachgelagerte Profile, Ratings, Rollen, Ähnlichkeit, Fit und berichteter Spielerkontext.

Das Portfolio zeigt weiterhin die vollständige Data-Science-Kette; der erste Produktwert ist jedoch eine vor Anpfiff eingefrorene, ehrlich evaluierte Prognose.

### PRD-2: Zielgruppen und Journeys

**ALT:** Hauptjourney Spiel → Profil → Similar Player; Forecast und Vision sind ergänzende Funktionen.

**NEU:** Primäre Jobs-to-be-done sind Forecast-Analyse, Modellprüfung und Bewertung des Vision-Praktikumsstrangs. Vorgesehene Journeys:

- Forecast-Analystin prüft Prognosen, Unsicherheit, Faktoren und Modellreport.
- Nutzer verfolgt eine eingefrorene Prognose über den Spieltag bis zum Ergebnis.
- Praktikumsprüfer führt Goalgebra Vision von Upload und Preflight bis Qualitätsprüfung und Korrektur aus.
- Scout nutzt Profile, Ratings, Ähnlichkeit, Fit und Kontext erst in den Post-MVP-Gates.

### PRD-3: MVP und Builder-Reihenfolge

**ALT:** Der vollständige Funktionsumfang gilt als MVP; Aufwand ist kein Kürzungskriterium. Forecast folgt erst nach Spielerprofil und Scouting Intelligence.

**NEU:** Drei Produktgates:

**Gate A – Goalgebra Forecast MVP**

- vorhandenes Plattform-, Daten- und Match-Fundament,
- eingefrorene 1X2-Prognosen,
- modellbasierte Erklärungen und transparente Absenzen,
- temporale Evaluation mit Brier Score, Log Loss, Baselines und Kalibrierung,
- Forecast als Standard-Einstieg mit Match-Drill-down,
- Quickstart und frühe Demonstrierbarkeit,
- sichtbarer Hinweis „Analyse-Demonstration, keine Wettberatung“.

**Gate B – Goalgebra Vision, verpflichtend**

- Upload und Aufnahmebedingungen,
- Preflight,
- Detektion, Tracking und Teamzuordnung,
- Kalibrierung und Kamerakompensation,
- Metriken, Heatmaps und 2D-Replay,
- Qualitätswerte und deterministische Teamkorrektur.

**Post-MVP – Goalgebra Scout und Forecast Plus**

- Profile und Suche,
- Rating, Rollen, Ähnlichkeit und Vergleich,
- Aufstellungs- und Spielerprognosen,
- Vereins-Fit und Transfererfolg,
- quellengebundener Spielerkontext.

### PRD-4: News und berichteter Spielerkontext (FR-37 bis FR-39)

**ALT:** News können gesammelt, Spielern zugeordnet, getaggt und zur Ableitung von Stärken, Schwächen oder Softskills verwendet werden.

**NEU:**

- Nur offizielle Feeds oder ausdrücklich lizenzierte Schnittstellen werden verwendet. Für Transfermarkt ist ausschließlich der offizielle RSS-Feed vorgesehen; Spieler- und Artikelseiten werden nicht automatisiert abgerufen.
- Gespeichert werden Feed-ID, Titel, Teaser, Quelle, Zeitpunkt und Originallink – keine vollständigen Artikeltexte oder Bilder.
- Ereignistypen sind Verfügbarkeit, Disziplin, berichtetes Trainingsverhalten, zugeschriebenes Führungs-/Teamverhalten, Transfer und Sonstiges.
- Jedes Ereignis trägt Quelle, Datum, Konfidenz, Zeitraum und Status: bestätigt, berichtet, unbestätigt oder widersprochen.
- Vorfälle bleiben zeitgebundene Ereignisse; dauerhafte Charakter-, Professionalitäts-, Reputations- oder medizinische Profile sind ausgeschlossen.
- Eine optionale KI-Zusammenfassung muss quellengebunden Fakten, Attribution und offene Widersprüche trennen. Unbelegte Aussagen werden verworfen; neutrale Templates sind der Fallback.
- News beeinflussen weder 1X2, Rating, Similar Player, Vereins-Fit, Transfer-/Spielerprognosen noch Kandidaten-Rankings. Nur ein grober, separat bestätigter Verfügbarkeitsstatus darf später die Aufstellungsprognose unterstützen.
- UI-Hinweis: **„Berichteter Kontext – keine Charakterdiagnose und keine sportliche Bewertung.“**

Diese Eingrenzung folgt dem offiziellen [Transfermarkt-RSS-Angebot](https://www.transfermarkt.de/intern/rssguide) und respektiert die in den [Transfermarkt-ANB](https://www.transfermarkt.de/intern/anb) formulierten Grenzen für automatisiertes Auslesen und KI-Nutzung.

### PRD-5: Informationsarchitektur

**ALT:** Einstieg über „Spiele“; Profil- und Vergleichsflows prägen die Wahrnehmung.

**NEU:** Hauptnavigation:

`Vorhersagen · Spiele · Vision · Spieler · Vergleich · Vereins-Fit · Daten`

- `/` führt nach Gate A zu `/vorhersagen`.
- Prognosen verlinken stets in das zugehörige Match.
- Vision besitzt eine eigene Route und das sichtbare Label „Goalgebra Vision · Praktikumsstrang“.
- Noch nicht freigegebene Scout-Bereiche zeigen keine Dummywerte und werden erst mit ihrem Gate aktiviert.
- Vor Abschluss des Forecast-MVP wird ein typisierter Entwicklungszustand gezeigt, kein stiller Rückfall auf eine Match-first Startseite.

### PRD-6: Forecast- und Vision-Qualitätsgates

**Forecast**

- Leakage- und Cutoff-Tests sind verpflichtend.
- Train-, Validierungs-, Kalibrierungs- und Testzeitraum sind getrennt und manifestiert.
- Brier Score und Log Loss werden auf einem fixierten Holdout gegen Heimvorteil- und Elo-only-Baselines ausgewiesen.
- Schlussquoten dienen nur als vergleichbarer Benchmark; sie müssen nicht geschlagen werden.
- Reliability/ECE und Kalibrierungsdiagramm sind verpflichtend; Kalibrierung nutzt niemals den Test-Split.
- Prognosen werden vor Anpfiff eingefroren und auf allen Oberflächen aus derselben Ledger-Zeile gelesen.
- Coverage, Absenzen und ausgeschlossene Spiele werden transparent berichtet.
- Mindestens drei angezeigte Faktoren müssen tatsächlich aus dem Modell beziehungsweise seinem Feature-Beitrag stammen.

**Vision**

- Ein versioniertes Referenzvideo durchläuft den vollständigen End-to-End-Pfad.
- Track-Abdeckung und Reprojektionsfehler werden gegen konfigurierbare Schwellen geprüft.
- Eingeschränkt belastbare Metriken werden sichtbar degradiert.
- Teamkorrektur und Re-Aggregation sind deterministisch und restart-sicher.

## 4.2 Architecture Spine

### ARCH-1: Produktmodule und Abhängigkeitsrichtung

**ALT:** Gemeinsame Plattform mit Feature-Modulen, aber ohne ausdrücklichen Forecast-/Vision-/Scout-Vertrag.

**NEU – AD-13:**

```text
Platform/Data Foundation
├── Goalgebra Forecast
├── Goalgebra Vision
└── Goalgebra Scout
    └── Player Forecast
```

- Forecast hängt nur von Plattform-, Spiel- und Teamdaten ab; keine Abhängigkeit zu Scout, Rating, News oder Vision.
- Vision nutzt nur gemeinsame Job-, API-, Pitch-, Chart- und Canvas-Primitiven; keine Forecast- oder Scout-Logik.
- Scout darf Forecasts anzeigen, aber eingefrorene 1X2-Zeilen nicht verändern.
- Nur der Spielerforecast ist ein Forecast-Unterbereich mit expliziter Scout-Abhängigkeit.
- Module erhalten eigene API-, Artefakt- und Report-Namespaces.
- Direkte Cross-Reads fremder Artefaktverzeichnisse sind untersagt.
- Fehler in Vision oder Scout dürfen Forecast nicht degradieren.

Öffentliche und menschenlesbare Architekturnamen werden auf Goalgebra umgestellt. Technische Namen wie `squadvector.duckdb`, `squadvector_*`, bestehende Paketnamen und CLI-Verträge bleiben stabil.

### ARCH-2: Forecast-Invarianten und Serving

**ALT:** Temporale Splits und Ledger sind vorhanden, aber Feature-Cutoff, Coverage und Modul-Ausschlüsse sind nicht vollständig als Invarianten beschrieben.

**NEU:**

- Jede Feature-Zeile besitzt einen Cutoff; Informationen nach dem Freeze sind unzulässig.
- Train/Validation/Calibration/Test werden separat manifestiert.
- Schlussquoten sind Benchmark, niemals Modellfeature.
- News, Rating, Vision und Nutzer-Store sind aus dem 1X2-Featurevertrag ausgeschlossen.
- Ledger-Zeilen enthalten mindestens `game_id`, `snapshot_id`, Modell-/Feature-Version, Cutoff, Freeze-Zeit, Wahrscheinlichkeiten, Konfidenz, erwartete Tendenz und Faktoren.
- Badge, Startseite, Matchpanel und Ergebnisrückblick lesen dieselbe kanonische Projektion.
- Backtest, Kalibrierung und laufende Live-Evaluation werden getrennt ausgewiesen.
- `/vorhersagen` ist der Root des MVP; `/spiele` liefert Kontext und Drill-down.
- Keine N+1-Abfragen, keine Serving-Berechnung und keine Querabfragen in Vision-/Scout-Namespaces.

### ARCH-3: Goalgebra-Vision-Isolation

**ALT:** Epic 8 hängt von Heatmap-Thermik aus Epic 3 ab und teilt ein globales Single-Flight-Lock mit dem Snapshot-Refresh.

**NEU:**

- Vision-Artefakte liegen ausschließlich unter  
  `data/cv/<analyse-id>/{input,preflight,tracks,calibration,metrics,quality,replay,manifest.json}`.
- Vision schreibt nie in Forecast-Snapshots; Forecast liest nie aus Vision-Artefakten.
- `app.db` enthält nur Metadaten und Nutzerkorrekturen.
- Das Analysemanifest dokumentiert Modelle, Lizenzen, Parameter und Input-Hash.
- Das globale Lock wird in `.snapshot.lock` und `.vision.lock` getrennt. Je Jobklasse läuft höchstens ein Job; Vision blockiert keinen Forecast-Refresh.
- Eine separate Ressourcenrichtlinie darf konkurrierende rechenintensive Jobs warnen oder verhindern, ohne die Module wieder fachlich zu koppeln.
- Pitch-, Heatmap-, Canvas- und Accessibility-Primitiven liegen in der gemeinsamen Visualisierungsschicht; Vision hängt dafür nicht von Epic 3 ab.
- Referenzvideo-Tests prüfen Phasenabschluss, Coverage, Reprojektion, deterministische Metriken, Korrektur und Neustart.

### ARCH-4: Quellengebundener Spielerkontext – AD-14

**ALT:** News-Sammlung ohne hinreichenden Quellen-, Provenienz- und Profiling-Vertrag.

**NEU:**

- Eine Source Registry definiert Transport, zulässige Felder, `article_fetch_allowed`, Zusammenfassungsmodus, Retention und Rate Limits.
- Transfermarkt verwendet ausschließlich RSS; automatisierter Seitenabruf ist durch Tests ausgeschlossen.
- Deduplizierung erfolgt über Feed-ID beziehungsweise normalisierten Link und Zeitfenster.
- Das Ereignismodell verbietet Felder für Charakter, Professionalität, Reputation, Persönlichkeit und medizinische Diagnose.
- Generative Zusammenfassungen sind nur bei `summary_mode: llm` erlaubt und speichern Modell-, Prompt- und Quellitem-Provenienz.
- Unbelegte Claims werden verworfen; bei Ambiguität oder Widersprüchen wird ein Template verwendet.
- Ein Architektur-Gate verbietet News als Feature in 1X2, Rating, Ähnlichkeit, Fit, Transfer-, Kandidaten- und Spielerforecast. Nur grobe bestätigte Verfügbarkeit darf in den Aufstellungsforecast eingehen.

### ARCH-5: Momentum-Widerspruch

**ALT:** AD-5 nennt eigenes Event-Momentum als primäre Quelle und Source-Momentum als Fallback.

**NEU:** Verbindliche Kaskade:

1. Sofascore Source-Momentum,
2. Shot-Danger mit xG,
3. Shot-Danger ohne xG,
4. keine Momentum-Anzeige, falls keine Grundlage vorhanden ist.

Tore, Karten und Wechsel sind Marker und keine künstlichen Impulse. Die verwendete Datengrundlage wird persistiert und angezeigt. Die alte Event-Formel bleibt kein Fallback.

## 4.3 UX-Spezifikation

### UX-1: Forecast-first Einstieg

**ALT:** Spiele sind Einstieg; Forecast ist ergänzendes Badge/Panel.

**NEU:** Primärer Flow:

`Forecast-Übersicht → Prognose prüfen → Faktoren/Unsicherheit → Matchdetails → Ergebnis/Modellgüte`

Die Forecast-Übersicht zeigt 1X2-Wahrscheinlichkeiten, Modellstand, Freeze-Status, Coverage, Absenzen, Faktoren und Matchlink. Vision erhält eine eigene Route und sichtbare Praktikumskennzeichnung.

### UX-2: Produktfamilie und Reifegrad

**ALT:** Ein einheitliches SquadVector-Produkt mit weitgehend gleichrangigen Bereichen.

**NEU:** Sichtbare Gliederung in Goalgebra Forecast, Goalgebra Vision und Goalgebra Scout. Jeder Bereich zeigt seinen Reifegrad: MVP, verpflichtender Praktikumsstrang, Post-MVP oder nicht verfügbar. Die gemeinsame App-Shell bleibt erhalten; öffentliche Texte verwenden Goalgebra.

### UX-3: Player-Detail „Berichteter Kontext“

**ALT:** News und KI-abgeleitete Stärken/Schwächen ohne hinreichende Begrenzung.

**NEU:** Ereigniskarten zeigen Titel, Teaser, Quelle, Datum, Originallink, Ereignistyp, Status, Konfidenz und Zeitraum. Belegte Information, Attribution und Widersprüche werden getrennt. Dauerhafte Charakterlabels und Scores sind ausgeschlossen. Bei unzureichender Quellenlage erscheint eine neutrale Template-Zusammenfassung oder keine Zusammenfassung.

## 4.4 Epics und Stories

### EPIC-1: Epic 5 wird Forecast-MVP

**ALT:** „Spielvorhersage“, Baustufe 6 nach Epics 3 und 4.

**NEU:** **Epic 5: Goalgebra Forecast MVP**, unmittelbar als nächstes Epic.

Empfohlene Ausführungsreihenfolge:

1. **5.1 Modell, Featurevertrag und Ledger** – ergänzt Cutoff-, Leakage-, Split- und Coverage-Verträge.
2. **5.4 Evaluation und laufende Güte** – wird vor der Produktoberfläche umgesetzt; ergänzt fixierten Holdout, Reliability/ECE und Baseline-Gates.
3. **5.3 Forecast-first Übersicht** – ersetzt die reine „Forebet-Stil“-Einordnung und wird Standardroute.
4. **5.2 Match-Integration** – Badge, Panel und Ergebnisrückblick als Drill-down aus derselben Ledger-Zeile.

Die Story-IDs bleiben stabil; nur die Ausführungsreihenfolge ändert sich.

### EPIC-2: Epic 9 wird zweistufiges Showcase

**ALT:** README-Endfassung und Demo-Video ausschließlich nach allen anderen Epics.

**NEU:**

- **9.1 Forecast-MVP Quickstart und Review-Paket** direkt nach Epic 5: reproduzierbarer Start, Forecast-Startseite, Modellreport, Datenstand und dokumentierter Demo-Pfad.
- **9.2 Finale README und gemessener Gesamt-Quickstart** nach allen verpflichtenden Produktgates.
- **9.3 Finales Demo-Video** als letzte Projektstory mit Forecast, Vision und ausgewählten Scout-Flows.

### EPIC-3: Epic 8 wird verpflichtendes Goalgebra Vision

**ALT:** „CV-Videoanalyse“, Baustufe 10, abhängig von Epic 3.

**NEU:** **Epic 8: Goalgebra Vision – verpflichtender Praktikumsstrang**, direkt nach Story 9.1.

- Stories 8.1 bis 8.5 bleiben vollständig im Pflichtumfang.
- Abhängigkeiten beschränken sich auf Epics 1/2 und gemeinsame Visualisierungsprimitiven.
- Story 8.2 nutzt das Vision-Lock und dokumentiert die Ressourcenpolitik.
- Story 8.3 persistiert das vollständige Qualitätsmanifest.
- Stories 8.4/8.5 müssen das Referenzvideo-Gate einschließlich Restart und deterministischer Re-Aggregation erfüllen.

### EPIC-4: Epics 3 und 4 werden Goalgebra Scout

**ALT:** Spielerprofil und Scouting Intelligence sind Vorbedingungen für Forecast.

**NEU:**

- **Epic 3: Goalgebra Scout Basis – Spielerprofile und Suche**.
- **Epic 4: Goalgebra Scout Intelligence – Rating, Rollen, Ähnlichkeit und Vergleich**.
- Beide folgen nach Goalgebra Vision und sind keine Abhängigkeit für den 1X2-Forecast.
- Heatmap-/Chart-Primitiven werden aus Story 3.5 als gemeinsame Abhängigkeit herausgelöst; Story 3.5 bleibt nur Consumer.

### EPIC-5: Epic 7 wird entkoppelt

**ALT:** Ein Epic mischt Aufstellungsforecast, Spielerforecast, News-Ingest und News-Anreicherung.

**NEU:** **Epic 7: Forecast Plus und berichteter Spielerkontext** mit getrennten Ausführungsfenstern:

- **7.1 Aufstellungsprognose** – nach Vision beziehungsweise sobald Match-/Lineup-Daten genügen; Basisversion bleibt newsfrei.
- **7.2 Experimenteller Spielerforecast** – erst nach Epic 4, weil Rating-Historie benötigt wird; News sind als Feature ausgeschlossen.
- **7.3 Offizieller Feed-Ingest und Spielerzuordnung** – spät im Scout-Strang; Source Registry, RSS-only für Transfermarkt, Deduplizierung, Gazetteer-Zuordnung und Originallinks.
- **7.4 Berichtete Ereignisse, Zusammenfassung und Kontext-UI** – Status/Zeitraum/Provenienz, sichere Templates, keine Charakterbewertung. Nur grobe bestätigte Verfügbarkeit darf eine separat versionierte Aufstellungsprognose anreichern.

### EPIC-6: Epic 6 bleibt nach Scout Intelligence

**ALT/NEU:** Funktionsumfang bleibt erhalten, wird aber ausdrücklich vor dem News-Kontext und nach Epic 4 ausgeführt. News und berichtete Softskills sind keine Features von Fit-Score, Transfererfolg oder Kandidatenliste.

## 4.5 Verbindliche MVP- und Implementierungsreihenfolge

| Reihenfolge | Einheit | Gate/Ergebnis |
|---:|---|---|
| 1 | Epics 1, 2, 10 | **Erledigt:** Plattform, Match und Spieler-/Sofascore-Datenschicht |
| 2 | Epic 5 | **Gate A:** Goalgebra Forecast MVP |
| 3 | Story 9.1 | Frühes Forecast-Showcase und Review-Paket |
| 4 | Epic 8 | **Gate B:** Goalgebra Vision, verpflichtender Praktikumsstrang |
| 5 | Epic 3 | Goalgebra Scout Basis |
| 6 | Epic 4 | Goalgebra Scout Intelligence |
| 7 | Story 7.1 | Forecast Plus: Aufstellungsprognose |
| 8 | Story 7.2 | Forecast Plus: Spielerprognose |
| 9 | Epic 6 | Vereins-Fit und Transfererfolg |
| 10 | Stories 7.3–7.4 | Berichteter Spielerkontext |
| 11 | Stories 9.2–9.3 | Finaler Quickstart und Gesamt-Demo |

### Definition der Gates

- **Gate A bestanden:** Forecast-Qualitätsgates grün, Standardroute aktiv, kanonischer Ledger auf allen Oberflächen, Quickstart reproduzierbar.
- **Gate B bestanden:** Referenzvideo läuft vollständig, Qualitätsmetriken sichtbar, Korrektur deterministisch, Neustart-/Artefakttests grün.
- **Final bestanden:** verpflichtende Forecast- und Vision-Gates plus die für die Abschlussbewertung ausgewählten Scout-Flows sind im finalen Quickstart und Demo belegt.

## 5. Sprint Status Changes After Approval

Nach finaler Freigabe:

- `epic-1`, `epic-2` und `epic-10` sowie deren Stories bleiben unverändert `done`.
- Epics 3 bis 9 bleiben bis zum tatsächlichen Start `backlog`.
- Epic-/Story-Bezeichnungen werden an die neue Struktur angepasst.
- Für Epic 9 werden die Backlog-Einträge 9.1 bis 9.3 angelegt beziehungsweise umbenannt.
- Epic 7 erhält die neu zugeschnittenen Story-Titel bei stabilen IDs 7.1 bis 7.4.
- Ein Kommentar dokumentiert die verbindliche Prioritätsreihenfolge und die beiden Gates.
- Es wird kein Epic allein durch diese Planungsänderung auf `in-progress` gesetzt.

## 6. Handoff Plan

**Klassifikation:** Major scope change.

**PM/PO**

- PRD-Vision, Zielgruppen, Journeys, Scope-Gates und FR-37 bis FR-39 aktualisieren.
- Epics und Stories gemäß Abschnitt 4.4 neu formulieren.
- Scope-Grenze zwischen verpflichtendem Vision-Strang und Post-MVP Scout sichtbar halten.

**Architektur**

- AD-13 Modulgrenzen und AD-14 Quellenkontext ergänzen.
- Forecast-Cutoff-/Feature-Invarianten, Vision-Locks und Momentum-Kaskade korrigieren.
- Shared-Primitives so dokumentieren, dass Vision nicht von Epic 3 abhängt.

**UX**

- EXPERIENCE und DESIGN auf Forecast-first Navigation, Produktfamilie, Reifegrade und sicheres Kontextpanel umstellen.
- Leere, deaktivierte und noch nicht verfügbare Zustände spezifizieren.

**Entwicklung**

- Nach Artefaktsynchronisierung mit Epic 5 starten.
- Keine Migration stabiler technischer `squadvector_*`-Verträge allein aus Branding-Gründen.
- Vision- und Snapshot-Jobs technisch isolieren, bevor Epic 8 umgesetzt wird.

**Review/QA**

- Gate A und Gate B separat abnehmen.
- Leakage, Ledger-Konsistenz, Coverage, Quellenpolitik und verbotene News-Featurepfade automatisiert prüfen.

## 7. Correct-Course Checklist Status

| Abschnitt | Status | Ergebnis |
|---|---|---|
| 1. Trigger und Kontext | Erledigt | Strategischer Kurswechsel nach Epic 10 bestätigt. |
| 2. Epic Impact | Erledigt | Keine Rücknahme; Epics neu geordnet und Epic 7/9 neu geschnitten. |
| 3. Artefaktkonflikte | Erledigt | PRD, Architektur, UX, Epics und Sprint-Tracking betroffen. |
| 4. Path Forward | Erledigt | MVP-Review plus direkte Anpassung; Rollback abgelehnt. |
| 5. Change Proposal | Erledigt | Dieses Dokument enthält Issue, Impact, Approach und konkrete Deltas. |
| 6. Final Review | Erledigt | Finale Gesamtfreigabe durch Robin am 2026-07-15 erteilt. |

## 8. Approval Record

Die Änderungen wurden im inkrementellen Modus einzeln vorgestellt. Robin genehmigte die vorgelegten PRD-, Architektur- und UX-Deltas und erteilte anschließend die Sammelgenehmigung: **„bestätige einfach alles was noch kommt.“** Diese Sammelgenehmigung umfasst die verbleibenden Epic-, Story-, Reihenfolge- und Sprint-Tracking-Vorschläge. Die vom Workflow geforderte finale Gesamtfreigabe des konsolidierten Dokuments wurde am 2026-07-15 mit **„passt“** erteilt.

## 9. Synchronisierungsnachweis

Nach der finalen Freigabe wurden am 2026-07-15 folgende Artefakte aktualisiert:

- PRD: Goalgebra-Vision, Forecast-MVP, Qualitätsgates, Navigation und berichteter Spielerkontext.
- Architecture Spine: Goalgebra-Name, Forecast-Invarianten, getrennte Locks, AD-13 Modulgrenzen, AD-14 Quellenkontext und Source-first Momentum.
- UX EXPERIENCE/DESIGN: Forecast-first IA, Produktfamilie, Reifegrade, Vision-Kennzeichnung und Kontextpanel.
- `epics.md`: neuer Epic-/Story-Zuschnitt und verbindliche Ausführungsreihenfolge.
- `sprint-status.yaml`: Backlog-Bezeichnungen und Reihenfolge aktualisiert; erledigte Status unverändert, kein Epic künstlich gestartet.
