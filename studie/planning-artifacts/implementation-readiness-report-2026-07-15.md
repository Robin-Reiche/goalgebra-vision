---
stepsCompleted:
  - step-01-document-discovery
  - step-02-prd-analysis
  - step-03-epic-coverage-validation
  - step-04-ux-alignment
  - step-05-epic-quality-review
  - step-06-final-assessment
inputDocuments:
  - studie/planning-artifacts/prds/prd-wbs_final_project-2026-07-10/prd.md
  - studie/planning-artifacts/prds/prd-wbs_final_project-2026-07-10/addendum.md
  - studie/planning-artifacts/architecture/architecture-wbs_final_project-2026-07-10/ARCHITECTURE-SPINE.md
  - studie/planning-artifacts/epics.md
  - studie/planning-artifacts/ux-designs/ux-wbs_final_project-2026-07-10/DESIGN.md
  - studie/planning-artifacts/ux-designs/ux-wbs_final_project-2026-07-10/EXPERIENCE.md
---

# Implementation Readiness Assessment Report

**Date:** 2026-07-15
**Project:** wbs_final_project

## Dokumentenermittlung

### Einbezogene Dokumente

- PRD: `prds/prd-wbs_final_project-2026-07-10/prd.md`
- PRD-Ergänzung: `prds/prd-wbs_final_project-2026-07-10/addendum.md`
- Architektur: `architecture/architecture-wbs_final_project-2026-07-10/ARCHITECTURE-SPINE.md`
- Epics und Stories: `epics.md`
- UX-Design: `ux-designs/ux-wbs_final_project-2026-07-10/DESIGN.md`
- UX-Erlebnis: `ux-designs/ux-wbs_final_project-2026-07-10/EXPERIENCE.md`

### Ausgeschlossene Dokumente

- `epic-10-proposal.md` – zugunsten der neueren konsolidierten Datei `epics.md` ausgeschlossen.
- Review-, Reconciliation-, Arbeits- und Memlog-Dateien – keine primären Planungsartefakte.

Es wurden keine konkurrierenden Gesamt- und Shard-Versionen mit `index.md` gefunden.

## PRD-Analyse

### Funktionale Anforderungen

FR-1: Der Nutzer sieht für ein gewähltes Datum alle Spiele der abgedeckten Wettbewerbe, gruppiert nach Wettbewerb mit Liga-Header, Top-Ligen zuerst.

FR-2: Der Nutzer wechselt das Datum (vor/zurück, Kalender) und filtert nach Status: alle, live, beendet, anstehend.

FR-3: Anstehende Spiele zeigen in der Zeile eine kompakte Vorhersage (Tendenz oder Wahrscheinlichkeiten) als Vorschau auf die Spielvorhersage.

FR-4: Klick auf eine Spielzeile öffnet die Spieldetailseite.

FR-5: Der Spielkopf zeigt Teams, Ergebnis beziehungsweise Anstoßzeit, Wettbewerb und Spieltag, Datum, Stadion und Wetter zum Anpfiff.

FR-6: Die Spieldetailseite zeigt eine chronologische Timeline mit Toren samt Torschütze und Vorlage, Karten und Wechseln, jeweils mit Minute und verlinkten Spielern.

FR-7: Die Spieldetailseite zeigt Team-Statistiken des Spiels (Ballbesitz, Schüsse, Schüsse aufs Tor, Ecken, Fouls und xG, wo verfügbar) mit Periodenfilter, sofern die Datenlage dies ermöglicht.

FR-8: Die Spieldetailseite zeigt eine Verlaufskurve der Spielkontrolle mit Ereignismarkern. Primärquelle ist das unveränderte, ausgewiesene Quell-Momentum; bei fehlendem Quell-Graph dient ein gekennzeichnetes, schussbasiertes Gefahren-Momentum als Fallback.

FR-9: Die Spieldetailseite zeigt Formationen, Bank und Wechsel beider Teams; vor Anpfiff eine gekennzeichnete voraussichtliche Aufstellung mit Konfidenz, danach die reale Aufstellung und den Abgleich zwischen Prognose und Realität.

FR-10: Jeder Spieler der Aufstellung erhält bei ausreichender Einsatzzeit ein SV-Match-Rating; die besten Spieler werden hervorgehoben und Spieler sind mit ihren Profilen verlinkt.

FR-11: Die Spieldetailseite zeigt direkte Duelle beider Teams und deren Form aus den letzten fünf Spielen.

FR-12: Bei anstehenden Spielen zeigt die Spieldetailseite das vollständige Vorhersage-Panel samt Begründung; nach Abpfiff zeigt es Vorhersage gegen tatsächliches Ergebnis mit Trefferkennzeichnung.

FR-13: Für jedes abgedeckte anstehende Spiel werden kalibrierte 1X2-Wahrscheinlichkeiten, ein vorhergesagtes Ergebnis und eine konsistente Empfehlung mit Konfidenzeinordnung ausgegeben; die Darstellung weist sichtbar darauf hin, dass sie keine Wettberatung ist.

FR-14: Jede Vorhersage bietet eine nachvollziehbare Begründungsansicht mit Form, Elo-Differenz, verfügbaren xG-Trends, H2H, Heimvorteil und mindestens den drei einflussreichsten tatsächlichen Modellfaktoren samt Richtung.

FR-15: Ein Modell-Report zeigt Trefferquote, Brier Score und Log Loss auf temporal getrennten historischen Daten, Vergleiche mit Heimvorteil-, Elo- und – bei gleicher Coverage – Quoten-Benchmark sowie Kalibrierung, Reliability/ECE, Coverage, Ausschlüsse und laufende Güte.

FR-16: Der Standardbereich zeigt anstehende Spiele als scanbare Forecast-Tabelle mit Anstoß, Teams, 1X2-Prozenten, Empfehlung, Ergebnisprognose, Freeze-Status, Coverage und Wetter; nach Abpfiff erscheinen Ergebnis und Trefferkennzeichnung, fehlende Prognosen werden explizit ausgewiesen.

FR-17: Die Spielersuche unterstützt Namen und Filter für Positionsgruppe, Rolle, Liga, Alter, Marktwertspanne und Vertragsende; die Namenssuche ist diakritiktolerant und Ergebnisse sind sortierbar.

FR-18: Der Profilkopf zeigt Name, Foto, Verein, Positionsgruppe und Rolle, Geburtsdatum beziehungsweise Alter, Größe, starken Fuß, Nationalitäten, Vertragsende, Marktwert und heuristisch abgeleitete Sprachen; Bilder werden nur gehotlinkt und besitzen einen stabilen Initialen-Fallback.

FR-19: Das Spielerprofil zeigt den Marktwertverlauf über die Karriere mit datierten Datenpunkten und Transfermarkern.

FR-20: Das Spielerprofil zeigt wählbare Saisonstatistiken je Wettbewerb sowie ein Match-Log mit Einsatzminuten, Kernstatistiken, SV-Match-Rating und Links zu den Spielen; unterschiedliche Datentiefe wird transparent behandelt.

FR-21: Das Spielerprofil zeigt eine wählbare Saison-Heatmap sowie eine Shotmap mit Position, xG und Ergebnis je Schuss; bei fehlender Primärabdeckung existiert für ausgewählte Spieler ein Rohdaten-Fallback, ansonsten wird die Datenlücke erklärt.

FR-22: Das Spielerprofil zeigt bekannte Transfers mit Datum, abgebendem und aufnehmendem Verein, Ablöse und ableitbarer Leihekennzeichnung; Betrag, ablösefrei und unbekannt bleiben unterscheidbar.

FR-23: Das Spielerprofil zeigt den Verlauf des SV-Ratings je Spiel und als gleitenden Schnitt über Saison beziehungsweise Karriere, konsistent mit dem Match-Log.

FR-24: Jede Spieler-Saison mit ausreichenden Minuten erhält eine Positionsgruppe und eine datengetriebene Rolle mit deutschem Namen, Beschreibung, Konfidenz und treibenden Merkmalen; fehlende Feature-Tiefe führt zu dokumentierter Granularitätsreduktion.

FR-25: Zu jedem Spieler werden die Top-N ähnlichen Spieler innerhalb seiner Positionsgruppe und optional Rolle mit Score, mindestens drei tragenden Merkmalen sowie Filtern für Liga, Alter, Marktwert und Vertragsende gezeigt.

FR-26: Ein positionsspezifisches Radar zeigt Spielerperzentile relativ zum gewählten Liga-, Saison- und Positionspool.

FR-27: Zwei bis drei Spieler können über Radar, Statistiken, Heatmaps und Soft Facts verglichen werden; ein positionsgruppenübergreifender Vergleich verlangt eine ausdrückliche Bestätigung.

FR-28: Für jeden Spieler mit ausreichenden Minuten wird ein positionsgruppenspezifisches SV-Match-Rating von 1 bis 10 berechnet; Verteilungen werden je Positionsgruppe und Saison berichtet.

FR-29: Ein minutengewichtetes Saison-Rating wird je Spieler, Wettbewerb und Saison erst ab der Mindestspielzeit ausgewiesen, andernfalls als zu kleine Stichprobe gekennzeichnet.

FR-30: Ein Rating-Report weist die Spearman-Rangkorrelation des SV-Ratings mit mindestens einem professionellen Referenz-Rating auf gemeinsamen Spielern und Spielen einschließlich Stichprobengröße und Testzeitraum je Positionsgruppe aus.

FR-31: Für jedes Match-Rating werden mindestens die drei größten positiven und negativen Beitragsfaktoren mit Richtung und Größenordnung erklärt.

FR-32: Nutzer können mehrere Vereinsprofile mit Spielstil, Niveau, Budget und Positionsbedarf lokal anlegen, bearbeiten, löschen und persistent speichern; ein verfügbarer Auto-Vorschlag aus Teamdaten ist gekennzeichnet und editierbar.

FR-33: Für jede Spieler-Vereinsprofil-Kombination wird ein Fit-Score mit sportlichen, stilistischen und Umfeld-Teilscores, dokumentierter Gewichtung sowie erklärten Passungs- und Risikofaktoren gezeigt.

FR-34: Für jede Spieler-Vereins-Kombination wird der Transfererfolg als Verteilung beziehungsweise Spanne des Einsatzminutenanteils der Folgesaison prognostiziert und temporal gegen eine Baseline validiert; unbekannte Ablösen, ablösefreie Wechsel und heuristisch erkannte Leihen werden korrekt getrennt.

FR-35: Nutzer pflegen je Vereinsprofil eine manuell kuratierte, lokal persistierte Kandidatenliste; sie enthält ausschließlich manuell hinzugefügte Spieler, kann nach Budget und Positionsbedarf gefiltert werden und wird nicht automatisch nach Fit-Score gerankt.

FR-36: Für Spieler mit anstehendem Spiel wird experimentell das erwartete SV-Rating als Intervall sowie die Wahrscheinlichkeit einer Torbeteiligung mit Gegner-, Heim-/Auswärts- und Formkontext ausgegeben und gegen das Saisonmittel validiert.

FR-37: Spielerprofile zeigen zulässige Meldungen aus offiziellen Feeds beziehungsweise lizenzierten Schnittstellen mit Feed-ID, Titel, Teaser, Quelle, Zeitstempel und Originallink, ohne Volltexte oder Bilder; Transfermarkt wird ausschließlich über den offiziellen RSS-Feed genutzt.

FR-38: Zugeordnete Meldungen können als zeitgebundene, quellenbelegte Ereignisse kategorisiert werden und tragen Zeitraum, Konfidenz und Status; sie erzeugen keine Charakter-, Persönlichkeits-, Reputations- oder Gesundheitsprofile und fließen nicht in sportliche Modelle oder Rankings ein.

FR-39: Refresh-Läufe sammeln zulässige Feed-Items dedupliziert, ordnen sie über den bekannten Kader Spielern zu und können eine quellengebundene Zusammenfassung mit vollständiger Modell-, Prompt- und Quellenprovenienz erzeugen; unsichere Inhalte werden neutral behandelt oder nicht zusammengefasst.

FR-40: Nutzer laden Videos innerhalb dokumentierter Format-, Größen-, Längen- und Aufnahmegrenzen hoch; grob ungeeignete Aufnahmewinkel werden erkannt und verständlich als blockierender Fehler oder fortsetzbare Warnung behandelt.

FR-41: Die Videoanalyse läuft asynchron über Objekterkennung, Teamzuordnung, Spieler- und Balltracking, Feldkalibrierung und Kamerakompensation mit sichtbarer Phase, Fortschritt und Abbruchmöglichkeit; Ergebnisse bleiben nach Neustart verfügbar.

FR-42: Die Ergebnisansicht zeigt Distanz, Durchschnitts- und Spitzengeschwindigkeit, Sprints, Team-Ballbesitz, heuristisch gekennzeichnete Pässe und Schüsse, 2D-Replay sowie Spieler- und Team-Heatmaps.

FR-43: Vision-Ergebnisse zeigen Track-Abdeckung und Kalibrierungsgüte; Nutzer können Teamzuordnungen korrigieren und betroffene Aggregate nachvollziehbar neu berechnen lassen.

FR-44: Alle Datenquellen sind separat ausführbar; eine Inventur erzeugt je Quelle, Liga und Saison einen Coverage-Report über reale Felder, Zeilen und Füllgrade und bestimmt damit die endgültige Feld- und Quellenauswahl.

FR-45: Die App arbeitet vollständig aus einem versionierten lokalen Snapshot, getrennt vom Scraping, funktioniert außer Refresh offline und zeigt den Datenstichtag je Quelle.

FR-46: Spieler und Teams werden quellenübergreifend über bestehende Mappings und konservatives Fuzzy Matching verknüpft; unsichere Fälle landen in einer bedienbaren Prüfqueue und Mapping-Qualität sowie Fehlmatch-Quote werden berichtet.

FR-47: Ein manueller, inkrementeller Refresh aktualisiert Spieltage, Prognosen und News rate-limit-konform, nutzt Cache und lokale Dateien, protokolliert Quellergebnisse und degradiert bei Quellausfällen nur betroffene Bereiche.

FR-48: Jede Snapshot-Erstellung führt automatisierte Prüfungen auf Duplikate, Minutensummen, NULL-Semantik und Ausreißer aus; kritische Befunde blockieren die Freigabe.

FR-49: Das Repository enthält Setup-Anweisungen und einen Beispiel-Snapshot, sodass ein frischer Checkout in unter 15 Minuten als gefüllte App startet; das README dokumentiert Architektur, Quellen, Modelle und Modell-Reports.

FR-50: Ein im README verlinktes Demo-Video führt in wenigen Minuten durch Spielübersicht, Spieldetail, Profil, Similar Player, Vorhersage und CV-Analyse.

**Summe funktionaler Anforderungen: 50**

### Nichtfunktionale Anforderungen

NFR-1 – Lokal-first: Alle Funktionen laufen vollständig auf einem Entwickler-Rechner unter WSL2 ohne Cloud-Abhängigkeiten; Internet wird nur für Scraping und Refresh benötigt.

NFR-2 – Scraping-Disziplin: Quelllimits werden strikt eingehalten, Reader werden gedrosselt, innerhalb einer Quelle erfolgt keine Parallelisierung und historische Daten werden genau einmal abgerufen und anschließend gecacht.

NFR-3 – Degradation statt Ausfall: Der Ausfall fragiler Quellen degradiert einzelne Panels mit erklärender Kennzeichnung, niemals vollständige Seiten oder Läufe.

NFR-4 – Reproduzierbarkeit: Umgebung, Datenstände und Modelle sind durch dokumentiertes Setup, versionierte Snapshots, feste Seeds und temporale Splits reproduzierbar.

NFR-5 – Transparenz: Jedes ML-Ergebnis zeigt Unsicherheit und Erklärung, relevante Screens zeigen den Datenstand und Modell-Reports sind Teil des Produkts.

NFR-6 – Performance: Forecast-Übersicht, Spielübersicht, Spieldetail und Spielerprofil laden aus dem lokalen Snapshot in weniger als zwei Sekunden; Vision-Batchläufe sind ausgenommen.

NFR-7 – Lizenz-Compliance und Quellen-Disziplin: Attribution, Nutzungsgrenzen, Cache-first-Zugriffe, sequenzielle Drosselung, zentrale Budgets, protokollierte Backfills, Abbruch bei 403/429, dauerhafter Cache sowie das Verwerfen gesundheitsbezogener Felder beim Cache-Write sind verbindlich.

**Summe explizit nummerierter nichtfunktionaler Anforderungen: 7**

### Zusätzliche Anforderungen und Randbedingungen

- Produktgrenzen: v1 ist lokal, ohne Hosting, Accounts, Login, Live-Ticker, native App, eigenes xG-Modell, Exporte oder kommerzielle Nutzung. Desktop-Browser ist Zielplattform; responsive Darstellung bleibt Qualitätsanspruch.
- Lieferreihenfolge: Forecast ist Gate A und erster Produktwert; das vollständige Goalgebra-Vision-Erlebnis ist verpflichtendes Gate B; Scout-Funktionen folgen danach.
- Forecast-Gates SM-F1 bis SM-F4: Leakage-Ausschluss, temporaler Holdout mit Baselines, getrennte Kalibrierung und eine vor Anpfiff eingefrorene, oberflächenübergreifend identische Ledger-Zeile sind verpflichtend.
- Vision-Gates SM-V1 bis SM-V3: vollständiger Referenzvideolauf, Schwellen für Track-Abdeckung und Reprojektionsfehler sowie deterministische, rohdatenerhaltende Re-Aggregation sind verpflichtend.
- Weitere Modellziele: SV-Rating Spearman ≥ 0,55 je Big-5-Positionsgruppe, ID-Mapping ≥ 95 % Auto-Match bei ≤ 1 % Fehlmatches, Similar-Player-Plausibilität ≥ 80 % und durchschnittlich mindestens 8 von 11 korrekt prognostizierte Starter.
- Gegenmetriken: Trefferquote darf nicht auf Kosten der Kalibrierung, Mapping-Coverage nicht auf Kosten der Fehlmatch-Quote optimiert werden.
- Technischer Arbeitsstand laut Addendum: FastAPI/Python; Next.js/React/TypeScript/Tailwind/shadcn; interaktive Charts; WSL2/Python 3.11; gegebenenfalls separates Environment für inkompatible SPADL-Abhängigkeiten.
- Datenintegrationen umfassen Sofascore, ESPN, FBref, Open-Meteo, football-data.co.uk, ClubElo, Understat, SoFIFA, Transfermarkt-Datensätze/API, reep, RSS-Feeds sowie eine eigene CV-Pipeline. Der Datenkatalog bleibt kanonische Feld- und Quellenreferenz.
- Offene Produktentscheidungen: Tiefe der deutschen Ligen und konkrete Vereinsprofil-Stilachsen.
- Justierbare Annahmen: Minutenschwellen, Quickstart- und Videolänge, Theme-Default, Zwei-Sekunden-Ladeziel und numerische Modell-Gates.

### PRD-Vollständigkeitsbewertung

Die PRD ist umfangreich, global nummeriert und größtenteils testbar. Sie enthält klare Produktgates, Nichtziele, Qualitätsmetriken, Daten- und Modellregeln sowie explizite Unsicherheiten. Für die Traceability stehen 50 FRs und 7 NFRs zur Verfügung.

Vor der Umsetzung sollten folgende Klarheitsprobleme bereinigt oder ausdrücklich über nachgelagerte Artefakte aufgelöst werden:

- Das Addendum bezeichnet „eigene Momentum-Berechnung“ noch als Primärquelle, während FR-8 diese Entscheidung ausdrücklich umkehrt und Quell-Momentum zur Primärquelle macht. Die PRD vom 15.07.2026 ist neuer; das Addendum ist an dieser Stelle veraltet.
- Das Addendum nennt News-Verletzungssignale als Feature der Aufstellungsprognose. FR-38 und NFR-7 erlauben dagegen nur grobe, separat bestätigte Verfügbarkeit und verbieten die Persistenz gesundheitsbezogener Felder. Die erlaubte Feature-Grenze muss in Architektur und Epics exakt der neueren PRD folgen.
- Mehrere Journey-Verweise wirken historisch verschoben: FR-3 verweist auf UJ-4, Profil/Scout-Sektionen auf UJ-2/UJ-3 und die CV-Sektion auf UJ-5, obwohl die aktuellen Journeys andere Bereiche beschreiben. Die Anforderungen selbst bleiben verständlich, die Traceability über UJ-Referenzen ist jedoch unzuverlässig.
- Der Addendum-Titel „SquadVector“ ist gegenüber dem aktuellen Produktnamen „Goalgebra“ veraltet.
- Die Tiefe deutscher Ligen, Vereinsprofil-Achsen und mehrere numerische Zielwerte bleiben bewusst offen beziehungsweise justierbar. Stories dürfen diese Punkte nicht stillschweigend festlegen.

## Epic-Abdeckungsvalidierung

### Abdeckungsmatrix

| FR | PRD-Anforderung | Epic- und Story-Abdeckung | Status |
| --- | --- | --- | --- |
| FR-1 | Tagesliste | Epic 2, Story 2.1 | ✓ Abgedeckt |
| FR-2 | Datumsnavigation und Statusfilter | Epic 2, Story 2.1 | ✓ Abgedeckt |
| FR-3 | Vorhersage-Badge | Epic 5, Story 5.2 | ✓ Abgedeckt |
| FR-4 | Navigation zum Spieldetail | Epic 2, Story 2.2 | ✓ Abgedeckt |
| FR-5 | Spielkopf mit Kontext und Wetter | Epic 2, Story 2.2 | ✓ Abgedeckt |
| FR-6 | Event-Timeline | Epic 2, Story 2.4; Epic 10, Stories 10.3/10.4 | ✓ Abgedeckt |
| FR-7 | Match-Statistiken | Epic 2, Story 2.3; Epic 10, Story 10.4 | ✓ Abgedeckt |
| FR-8 | Momentum-Graph und Fallback | Epic 2, Story 2.4; Epic 10, Story 10.3 | ✓ Abgedeckt |
| FR-9 | Reale und prognostizierte Aufstellungen | Epic 2, Story 2.5; Epic 7, Story 7.1; Epic 10, Story 10.4 | ✓ Abgedeckt |
| FR-10 | Spieler-Scores im Spiel | Epic 4, Story 4.1 | ✓ Abgedeckt |
| FR-11 | H2H und Form | Epic 2, Story 2.2 | ✓ Abgedeckt |
| FR-12 | Vorhersage-Panel | Epic 5, Story 5.2 | ✓ Abgedeckt |
| FR-13 | Kalibrierte 1X2-Prognose | Epic 5, Stories 5.1–5.3 | ✓ Abgedeckt |
| FR-14 | Modellbasierte Vorhersage-Begründung | Epic 5, Stories 5.1/5.2 | ✓ Abgedeckt |
| FR-15 | Backtest und Kalibrierungsreport | Epic 5, Story 5.4; Epic 9, Story 9.1 | ✓ Abgedeckt |
| FR-16 | Forecast-Übersicht und Standardroute | Epic 5, Story 5.3 | ✓ Abgedeckt |
| FR-17 | Spielersuche und Filter | Epic 3, Story 3.2 | ✓ Abgedeckt |
| FR-18 | Profilkopf und Soft Facts | Epic 3, Story 3.1; Epic 10, Stories 10.2/10.4 | ✓ Abgedeckt |
| FR-19 | Marktwert-Historie | Epic 3, Story 3.3 | ✓ Abgedeckt |
| FR-20 | Saisonstatistiken und Match-Log | Epic 3, Story 3.4; Epic 4, Story 4.3; Epic 10, Story 10.2 | ✓ Abgedeckt |
| FR-21 | Saison-Heatmap und Shotmap | Epic 3, Story 3.5; Epic 10, Story 10.3 | ✓ Abgedeckt |
| FR-22 | Transferhistorie | Epic 3, Story 3.3 | ✓ Abgedeckt |
| FR-23 | SV-Rating-Verlauf | Epic 4, Story 4.3 | ✓ Abgedeckt |
| FR-24 | Rollen-Clustering | Epic 4, Story 4.4 | ✓ Abgedeckt |
| FR-25 | Similar-Player-Liste | Epic 4, Story 4.5 | ✓ Abgedeckt |
| FR-26 | Perzentil-Radar | Epic 4, Story 4.5 | ✓ Abgedeckt |
| FR-27 | Spielervergleich | Epic 4, Story 4.6 | ✓ Abgedeckt |
| FR-28 | SV-Match-Rating | Epic 4, Stories 4.1/4.2; Epic 10, Story 10.2 | ✓ Abgedeckt |
| FR-29 | SV-Saison-Rating | Epic 4, Story 4.3 | ✓ Abgedeckt |
| FR-30 | Rating-Validierungsreport | Epic 4, Stories 4.1/4.2; Epic 10, Story 10.2 | ✓ Abgedeckt |
| FR-31 | Rating-Erklärbarkeit | Epic 4, Story 4.2 | ✓ Abgedeckt |
| FR-32 | Vereinsprofile | Epic 6, Story 6.1 | ✓ Abgedeckt |
| FR-33 | Fit-Score | Epic 6, Stories 6.2/6.5 | ✓ Abgedeckt |
| FR-34 | Transfererfolgs-Prognose | Epic 6, Stories 6.3/6.4 | ✓ Abgedeckt |
| FR-35 | Kuratierte Kandidatenliste | Epic 6, Story 6.5 | ✓ Abgedeckt |
| FR-36 | Experimenteller Spielerforecast | Epic 7, Story 7.2 | ✓ Abgedeckt |
| FR-37 | Offizieller Feed je Spieler | Epic 7, Story 7.3 | ✓ Abgedeckt |
| FR-38 | Quellengebundene Ereignisse und Isolation | Epic 7, Story 7.4 | ✓ Abgedeckt |
| FR-39 | Feed-Sammlung und sichere Zusammenfassung | Epic 7, Stories 7.3/7.4 | ✓ Abgedeckt |
| FR-40 | Video-Upload und Preflight | Epic 8, Stories 8.1–8.3 | ✓ Abgedeckt |
| FR-41 | Asynchrone CV-Pipeline | Epic 8, Stories 8.2/8.3 | ✓ Abgedeckt |
| FR-42 | CV-Ergebnisse | Epic 8, Stories 8.3/8.4 | ✓ Abgedeckt |
| FR-43 | Vision-Qualität und Teamkorrektur | Epic 8, Stories 8.3/8.5 | ✓ Abgedeckt |
| FR-44 | Daten-Inventur und Coverage | Epic 1, Stories 1.3/1.4; Epic 10, Stories 10.1/10.2 | ✓ Abgedeckt |
| FR-45 | Snapshot-Verwaltung | Epic 1, Story 1.4 | ✓ Abgedeckt |
| FR-46 | Quellenübergreifendes ID-Mapping | Epic 1, Story 1.6; Epic 10, Story 10.2 | ✓ Abgedeckt |
| FR-47 | Inkrementeller Refresh | Epic 1, Story 1.7; Epic 2, Story 2.1; Epic 4, Story 4.2; Epic 7, Story 7.3; Epic 10, Story 10.1 | ✓ Abgedeckt |
| FR-48 | Datenqualitätsprüfungen | Epic 1, Story 1.5; Epic 10, Stories 10.1–10.3 | ✓ Abgedeckt |
| FR-49 | Quickstart und Beispiel-Snapshot | Epic 9, Stories 9.1/9.2 | ✓ Abgedeckt |
| FR-50 | Demo-Video | Epic 9, Story 9.3 | ✓ Abgedeckt |

### Fehlende Anforderungen

Keine. Jede funktionale PRD-Anforderung ist sowohl in der expliziten FR Coverage Map als auch in mindestens einem konkreten Story-Akzeptanzkriterium referenziert. Es wurden keine zusätzlichen FR-Nummern in `epics.md` gefunden, die nicht in der PRD existieren.

### Abdeckungsstatistik

- Funktionale Anforderungen in der PRD: 50
- In Epics deklarierte FRs: 50
- Durch konkrete Stories belegte FRs: 50
- Fehlende FRs: 0
- Formale FR-Abdeckung: 100 %

## UX-Alignment-Bewertung

### Status der UX-Dokumentation

UX-Dokumentation ist vorhanden und als final gekennzeichnet:

- `DESIGN.md`, aktualisiert am 15.07.2026: Design-Token, Themes, Typografie, Layout, Komponenten, Kontrast- und Visualisierungsregeln.
- `EXPERIENCE.md`, aktualisiert am 15.07.2026: Informationsarchitektur, Zustände, Interaktionen, Barrierefreiheit, Datenehrlichkeit, Responsive-Verhalten und fünf aktualisierte User Journeys.

Beide Dokumente wurden vollständig geprüft. Sie behandeln eine klar nutzerseitige Desktop-Webanwendung und sind für das Vorhaben erforderlich.

### UX ↔ PRD

Die UX folgt der aktuellen Forecast-first-Ausrichtung der PRD:

- `/vorhersagen` ist nach Gate A der Einstieg; Spiele dienen als Kontext und Drill-down.
- Goalgebra Vision ist als eigenständiger verpflichtender Praktikumsstrang sichtbar.
- Scout-Bereiche werden erst nach ihrem Gate als aktive Produktoberflächen dargestellt.
- Alle fünf aktuellen User Journeys aus der PRD werden im Experience Spine vollständig und in derselben Reihenfolge abgebildet.
- Prognoseunsicherheit, Modellfaktoren, Coverage, Freeze-Status, Datenstand und Reports sind sichtbare Produktbestandteile.
- Typisierte Absenzen, NULL-vs-0, Quellausfälle und experimentelle Ergebnisse werden ehrlich und konsistent dargestellt.
- Kein Wett-Jargon, keine Live-Ticker-Illusion, keine Exporte und keine Charakter- oder Gesundheitsprofile werden über UX-Hintertüren eingeführt.
- Reale und prognostizierte Aufstellungen, Scout-Vergleich, Vereins-Fit, berichteter Kontext sowie der vollständige Vision-Pfad besitzen definierte Oberflächen und Zustände.

Kleines Traceability-Risiko: Die UX-Journeys sind aktuell und korrekt, während einzelne historische UJ-Verweise innerhalb der PRD-Featuretexte nicht mehr zur aktuellen Journey-Nummerierung passen. Für Implementierung und Abnahme sollten die benannten FRs und die UX-Journeys gelten, nicht diese veralteten Inline-Verweise.

### UX ↔ Architektur

Die Architektur unterstützt den Großteil der UX-Anforderungen ausdrücklich:

- Next.js, React, Tailwind, shadcn, TanStack Query/Table, Recharts und D3/Canvas decken Shell, Tabellen, Dialoge, Charts, Heatmaps, Pitch und Replay ab.
- Eine zentrale Chart-Schicht erzwingt beide Themes, Tastatur-Tooltips, ARIA-Zusammenfassungen, Datentabellen und Datenbasisangaben.
- OpenAPI-Codegenerierung und typisierte Absenzverträge unterstützen alle UX-Zustände ohne Frontend-Heuristiken.
- Vorberechnete Snapshot-Artefakte, Forecast-Listenprojektion ohne N+1 und Query-Invalidierung bei Snapshot-Wechsel unterstützen schnelle, konsistente Oberflächen.
- SQLite-Nutzer-Store und localStorage-Grenze stimmen mit Vereinsprofilen, Kandidatenlisten, Prüfqueue, CV-Korrekturen, Theme und Vergleichs-Tray überein.
- Detachte Jobs mit Datei-Status, Polling, Abbruch und Restart-Recovery unterstützen Refresh und Vision.
- Das kanonische Pitch-Koordinatensystem unterstützt Aufstellungen, Shotmaps, Heatmaps und Vision-Replay gemeinsam.
- Modulgrenzen verhindern, dass Vision- oder Scout-Ausfälle Forecast-Oberflächen beeinträchtigen.

### Alignment-Probleme

1. **Foto-Hotlink widerspricht dem Netzwerk-Invariant.** FR-18, `DESIGN.md`, `EXPERIENCE.md` und Epic 10 erlauben Spielerfotos als direkten Browser-Hotlink mit Initialen-Fallback. AD-8 der aktuellen `ARCHITECTURE-SPINE.md` verbietet dagegen weiterhin sämtliche Laufzeit-Requests außer `/api/*` und bezeichnet alle Assets als lokal gebündelt. Die Architektur muss die eng begrenzte Ausnahme für Spielerfotos und gegebenenfalls Vereinswappen ausdrücklich aufnehmen oder die Fotoanforderung zurücknehmen. Die neuere Epic-Fassung enthält diese Ausnahme bereits, der Architecture Spine noch nicht.

2. **Signal-Isolation ist innerhalb der Architektur widersprüchlich.** AD-11 erlaubt zunächst „Verletzungs- und Sperren-Tags“ als Feature der Aufstellungsprognose. Die Kurskorrektur direkt darunter, FR-38, NFR-7, UX und Epics erlauben nur grobe, separat bestätigte Verfügbarkeit und verbieten gesundheitsbezogene Persistenz. Der ältere Satz muss entfernt oder auf die neuere, engere Regel reduziert werden.

3. **Forecast-Performance ist architektonisch unterstützt, aber nicht als messbarer UX-Vertrag vollständig durchgezogen.** Die PRD fordert unter zwei Sekunden auch für die Forecast-Übersicht. AD-5/AD-8 unterstützen dies durch Batch-Artefakte und eine Listenprojektion ohne N+1; `EXPERIENCE.md` nennt das globale Ziel jedoch nicht explizit je Surface. Die Abnahme sollte für `/vorhersagen` denselben messbaren Grenzwert wie für Spielübersicht, Spieldetail und Profil enthalten.

### Warnungen

- `EXPERIENCE.md` enthält zahlreiche ausdrücklich markierte Annahmen zu Breakpoints, Wortlauten, Tray-Platzierung, Sortierung, Replay-Geschwindigkeiten und Detailverhalten. Viele davon wurden bereits in `epics.md` konkretisiert. Wo eine Story keine Konkretisierung enthält, bleibt die Annahme keine stillschweigende Produktentscheidung.
- Die UX nennt bei der Chart-Bibliothek noch Recharts oder visx als ursprünglich offene Wahl; die Architektur entscheidet verbindlich Recharts plus D3/Canvas. Das ist aufgelöst, aber die UX-Formulierung könnte zur Vermeidung erneuter Diskussion aktualisiert werden.

## Epic-Qualitätsprüfung

Geprüft wurden 10 Epics und 49 Stories einschließlich sämtlicher Akzeptanzkriterien, Abhängigkeiten, Entitätszeitpunkte und Fehlerpfade.

### Epic-Checkliste

| Epic | Nutzerwert | Unabhängigkeit gemäß Ausführungsreihenfolge | Story-Größe | Keine Vorwärtsabhängigkeit | Tabellen bei Erstbedarf | Testbare ACs | FR-Traceability |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 – Datenfundament/App-Skelett | Teilweise | Ja | Problematisch | Ja | Ja | Stark | Vollständig |
| 2 – Match-Center | Ja | Nein | Überwiegend angemessen | Nein | Ja | Stark | Vollständig |
| 10 – Statistik-Datenschicht | Teilweise/technisch | Ja, nach Epic 2 | Nicht angemessen | Ja | Ja | Stark | Vollständig |
| 3 – Scout Basis | Ja | Ja, wenn Epic 10 vorher gilt | Überwiegend angemessen | Numerisch nein | Ja | Stark | Vollständig |
| 4 – Scout Intelligence | Ja | Ja, wenn Epic 3/10 vorher gelten | Teilweise zu groß | Numerisch nein | Ja | Stark | Vollständig |
| 5 – Forecast MVP | Ja | Ja | Angemessen | Ja | Ja | Stark | Vollständig |
| 6 – Transfer-Fit | Ja | Ja | Überwiegend angemessen | Unklare Zusatzreihenfolge | Ja | Stark | Vollständig |
| 7 – Forecast Plus/Kontext | Gemischt | Teilweise | Angemessen | Durch geteilte Gates problematisch | Ja | Stark | Vollständig |
| 8 – Goalgebra Vision | Ja | Ja | Teilweise zu groß | Ja | Ja | Stark | Vollständig |
| 9 – Showcase | Ja | Nein als zusammenhängendes Epic | Angemessen | Durch geteilte Gates problematisch | Nicht relevant | Stark, mit Scope-Lücke | Vollständig |

### Kritische Verstöße

1. **Epic 10 ist primär ein technischer Meilenstein.** Titel, Ziel und drei von vier Stories organisieren Backfill, Tabellen, ID-Brücken, Quellbeobachtbarkeit und DQ-Infrastruktur. Nutzerwert existiert, ist aber nicht der führende Epic-Schnitt. Empfehlung: Den bereits erledigten technischen Rework als abgeschlossenes Enabler-/Remediation-Paket kennzeichnen und künftige Epics wieder strikt nach nutzbaren Produktinkrementen schneiden. Ein erneutes Umschneiden bereits implementierter Arbeit ist nicht erforderlich, die Abweichung muss aber bewusst dokumentiert bleiben.

2. **Story 2.4 besitzt eine echte Vorwärtsabhängigkeit.** Ihr Akzeptanzkriterium beginnt mit den „in Epic 10 vervollständigten Momentum-Datenbasen“. Damit war Story 2.4 bei Abschluss von Epic 2 nicht eigenständig vollständig abnehmbar. Empfehlung: Entweder die Story als zwei Lieferstände ausweisen – Basis-Timeline in 2.4, vervollständigtes Momentum in 10.3 – oder das endgültige Momentum-AC ausschließlich Story 10.3 zuordnen.

3. **Stories 10.1, 10.2 und 10.3 sind jeweils epic-groß.**

   - 10.1 kombiniert Source-Mapping, Coverage, Manifest-Telemetrie, Backfill-Orchestrierung, Datenschutzbereinigung, Sperr-/Resume-Verhalten, Vollständigkeits-DQ und Alt-Snapshot-Kompatibilität.
   - 10.2 kombiniert Statistik-Ingest, Referenzrating-Isolation, zwei ID-Brücken, Prüfqueue, Zero-vs-NULL-Vertrag, Feature-Views, Geburtsdatums-Bugfix und Soft Facts.
   - 10.3 kombiniert Shotmap-Ingest, Momentum-Backfill, Fallback-Algorithmus, Kalibrierungsreport, Marker-UI, Eigentor-/Elfmetermodell und Timeline-Korrektur.

   Empfehlung: Für noch nicht erledigte Arbeit wären diese in separat abnehmbare vertikale Stories zu teilen. Da Epic 10 als „done“ markiert ist, ist dies vor allem eine Lessons-learned- und Wartbarkeitswarnung; offene Restarbeit darf nicht wieder unter diesen Sammel-Stories versteckt werden.

### Wesentliche Probleme

1. **Nicht monotone Epic-Nummern verschleiern Abhängigkeiten.** Die verbindliche Reihenfolge `1 → 2 → 10 → 5 → 9.1 → 8 → 3 → 4 → 7.1 → 7.2 → 6 → 7.3/7.4 → 9.2/9.3` weicht stark von der Nummerierung ab. Epic 3 und 4 hängen numerisch vorwärts von Epic 10 ab. Die Reihenfolge ist zwar explizit, aber für automatische Planung und menschliche Übergaben fehleranfällig. Empfehlung: Eine kanonische `executionOrder` je Epic/Story als maschinenlesbares Feld führen oder die Epics bei der nächsten strukturellen Revision neu nummerieren.

2. **Epic 7 bündelt zwei weitgehend unabhängige Produktziele.** Aufstellungs-/Spielerforecast und berichteter Spielerkontext besitzen verschiedene Nutzerwerte, Datenquellen, Risiken und Ausführungsfenster. 7.1/7.2 werden vor Epic 6 gebaut, 7.3/7.4 danach. Empfehlung: in „Forecast Plus“ und „Berichteter Spielerkontext“ trennen oder mindestens zwei explizite Sub-Gates mit eigenständigem Abschlussstatus führen.

3. **Epic 9 ist kein zusammenhängendes Inkrement.** Story 9.1 folgt direkt auf Forecast, während 9.2/9.3 erst nach Vision und ausgewählten Scout-Stories abgeschlossen werden. Empfehlung: „Forecast Review Package“ und „Finale Showcase-Verpackung“ als getrennte Epics/Gates behandeln.

4. **Story 1.1 ist ein technisches Sammelpaket ohne eigenständigen Nutzerwert.** Monorepo, zwei Dev-Prozesse, Token-Theme, Tests, OpenAPI-Codegen, API-Vertrag und Offline-Assets werden gemeinsam eingerichtet. Für ein Greenfield-Projekt ist Setup nötig, der Schnitt ist dennoch breit. Empfehlung: als ausdrücklich technisches Foundation-Enabler kennzeichnen und mindestens Vertragskette sowie UI-Theme getrennt abnehmen.

5. **Story 4.1 ist groß und risikoreich.** Ratingmodell, Feature-View-Isolation, Handgewichtung, Ergebnis-Leakage-Sperren, Rating-Artefakt und UI-Chips landen in einem Inkrement. Empfehlung: Modell-/Leakage-Gate und Serving-/UI-Integration getrennt abnehmen, auch wenn sie im selben Epic bleiben.

6. **Story 8.2 lässt die Modell-/Tracker-Auswahl ohne Auswahl-Gütekriterium offen.** Lizenz-Allowlist und Provenienz sind testbar, aber es fehlt ein Mindestvergleich für Detektions- und Trackingqualität auf dem Referenzvideo. Empfehlung: Auswahlkandidaten, Metriken und Mindestschwelle vor Implementierungsstart festlegen.

7. **Story 8.3 bündelt Kalibrierung, Kamerakompensation und sämtliche Metriken.** Die Story ist für ein CV-Risikopaket sehr groß. Zusätzlich sind Pass-/Schuss-Heuristiken nur als „heuristisch“ gekennzeichnet, aber nicht über eine messbare Güteschwelle validiert. Empfehlung: Kalibrierungs-/Tracking-Koordinaten und Metrikaggregation getrennt abnehmen; Heuristiken mindestens gegen ein annotiertes Segment evaluieren.

8. **Story 6.1 verschiebt die konkrete Spielstil-Taxonomie in die Umsetzung.** Die AC verlangt, dass die Story die Dimensionsliste erstmals definiert, ohne fachliche Mindestdimensionen oder Entscheidungsverfahren vorzugeben. Empfehlung: Taxonomie und Wertebereiche vor Story-Start als Produkt-/Modellentscheidung einfrieren.

9. **Story 3.5 lässt den Heatmap-Tiefenpfad teilweise offen.** Auswahl der Fokus-Spieler und Details des Dichte-Renderings sind weiterhin deferred. Empfehlung: Auswahlregel und minimale Ergebnisqualität vor Beginn der Story festlegen.

10. **Story 9.2 verwendet einen unbestimmten Finalscope.** „Die für den Abschluss ausgewählten Scout-Stories“ ist kein testbarer Scope. Empfehlung: die konkreten Story-IDs als Gate-Voraussetzung eintragen.

11. **Das Zwei-Sekunden-Ziel fehlt bei der Forecast-Übersicht als Akzeptanzkriterium.** Die Architektur verhindert N+1 und precomputet die Listenprojektion, Story 5.3 misst NFR-6 aber nicht. Empfehlung: explizites Performance-AC mit repräsentativem Beispiel-Snapshot ergänzen.

12. **Für das Greenfield-Projekt fehlt ein CI-Qualitätslauf.** Lokale pytest-, Build- und Contract-Drift-Prüfungen sind definiert, aber keine frühe CI-Story beziehungsweise Pipeline. Empfehlung: mindestens einen reproduzierbaren automatisierten Lauf für Python-Tests, Web-Build, OpenAPI-Drift und zentrale Artefakttests festlegen – sofern das Projekt auf einem Remote-Repository bewertet wird.

### Kleinere Bedenken

- Story 6 wird laut Epic-Hinweis erst nach Story 7.2 ausgeführt, ohne dass ihre ACs eine fachliche Abhängigkeit vom Spielerforecast zeigen. Nicht erforderliche Sequenzbindungen sollten entfernt oder begründet werden.
- `EXPERIENCE.md` und Stories enthalten teils unterschiedliche Reifegrade derselben UX-Annahmen. Die Epics erklären zwar, dass die Spines gewinnen, aber akzeptierte Story-Konkretisierungen sollten in die Spines zurückgeführt werden.
- Viele AC-Blöcke sind außergewöhnlich umfangreich. Sie sind konkret und testbar, erhöhen aber das Risiko, dass eine Story nur als Ganzes auf „done“ gesetzt wird, obwohl einzelne unabhängige Teilverträge fehlen. Ein AC- oder Task-Status je Vertrag wäre bei den großen Stories sinnvoll.

### Positive Befunde

- Alle 49 Stories verwenden klare Nutzer- oder Betreiberperspektiven und überwiegend sauberes Given/When/Then.
- Fehlerpfade, Datenlücken, Offline-Zustände, Restart, Quellausfälle, NULL-Semantik und Barrierefreiheit sind ungewöhnlich gründlich spezifiziert.
- Entitäten und Tabellen werden überwiegend erst beim ersten Consumer angelegt; es gibt keine zentrale „alle Tabellen vorab“-Story.
- Die Architektur verbietet einen externen Starter, und Story 1.1 folgt korrekt dem Structural Seed.
- Es bestehen keine erkannten zyklischen Abhängigkeiten.
- FR-Traceability ist vollständig; die Qualitätsprobleme liegen im Schnitt, in der Reihenfolge und in einzelnen offenen Entscheidungen, nicht in fehlender formaler Abdeckung.

## Zusammenfassung und Empfehlungen

### Gesamtstatus der Umsetzungsreife

**NEEDS WORK**

Die Planungsbasis ist fachlich weit fortgeschritten: PRD, UX, Architektur und Epics sind vorhanden, aktuell, ausführlich und auf FR-Ebene vollständig verbunden. Alle 50 funktionalen Anforderungen besitzen konkrete Story-Akzeptanzkriterien; die formale FR-Abdeckung beträgt 100 %. Fehlerzustände, Datenlücken, Reproduzierbarkeit, Modelltransparenz und Accessibility sind überdurchschnittlich gut spezifiziert.

Ein uneingeschränktes **READY** ist dennoch nicht gerechtfertigt. Zwei bindende Architekturregeln widersprechen der neueren Produkt-/UX-Entscheidung, mindestens eine Story besitzt eine echte Vorwärtsabhängigkeit und mehrere Epics beziehungsweise Stories verletzen den vorgesehenen inkrementellen Zuschnitt. Weitere Entscheidungen sind für spätere Baustufen noch bewusst offen.

### Kritische Punkte mit unmittelbarem Handlungsbedarf

1. **Architecture Spine AD-8 korrigieren:** Den eng begrenzten Browser-Hotlink für Spielerfotos – und nur falls tatsächlich gewollt Vereinswappen – als ausdrückliche Ausnahme vom `/api/*`-only-Laufzeitvertrag aufnehmen. Alternativ FR-18 und die UX-Fotoanforderung zurücknehmen.

2. **Architecture Spine AD-11 vereinheitlichen:** Den älteren Satz zu Verletzungs- und Sperren-Tags entfernen. Bindend darf ausschließlich die neuere Regel sein: grobe, separat bestätigte Verfügbarkeit, keine Persistenz gesundheitsbezogener Felder und eigener Versions-/Lineage-Nachweis der Aufstellungsprognose.

3. **Story 2.4/10.3 fachlich entflechten:** Das endgültige Momentum-Verhalten darf nicht rückwirkend Voraussetzung einer früheren Story sein. Basis-Timeline und finale Momentum-Kaskade müssen getrennte Abnahmeverantwortung besitzen.

4. **Forecast-Performance vor Gate A testbar machen:** Story 5.3 um ein AC ergänzen, das `/vorhersagen` mit repräsentativem Beispiel-Snapshot unter der NFR-6-Grenze von zwei Sekunden misst und N+1-Verhalten ausschließt.

5. **Noch offene Entscheidungen vor ihrer Baustufe einfrieren:** insbesondere Spielstil-Dimensionen vor Story 6.1, CV-Modell-/Tracker-Auswahl samt Gütekriterien vor Story 8.2, Heatmap-Fokusregel vor Story 3.5 und konkrete Scout-Story-IDs vor Story 9.2.

### Empfohlene nächste Schritte

1. PRD-Addendum und Architecture Spine auf den Stand vom 15.07.2026 bringen: Goalgebra-Name, Quell-Momentum als Primärquelle, Foto-Hotlink-Ausnahme und strikte Availability-Grenze konsistent formulieren.
2. Die drei unmittelbar relevanten Story-Verträge aktualisieren: 2.4/10.3-Verantwortung, Performance-AC in 5.3 und eindeutiger Finalscope in 9.2.
3. Eine maschinenlesbare Ausführungsreihenfolge beziehungsweise Gate-Liste einführen, da die numerische Epic-Reihenfolge nicht dem tatsächlichen Ablauf entspricht.
4. Epics 7 und 9 bei der nächsten Planungsrevision in jeweils zwei zusammenhängende Liefergates teilen oder getrennte Teilstatus führen.
5. Offene Modell-/UX-Entscheidungen jeweils vor Start der betroffenen Story als kurze, versionierte Entscheidung festhalten; keine Auswahl erst während der Implementierung treffen.
6. Falls das Projekt über ein Remote-Repository bewertet wird, einen minimalen CI-Lauf für Python-Tests, Web-Build, OpenAPI-Drift und zentrale Artefakt-/Lineage-Tests ergänzen.
7. Bereits erledigtes Epic 10 nicht allein zur Dokumentkosmetik neu schneiden. Stattdessen seine Sammelstory-Probleme als Lessons Learned festhalten und verbleibende Restarbeit nur in kleinen, separat abnehmbaren Stories planen.

### Abschlussnotiz

Die Bewertung identifiziert **27 Punkte mit Aufmerksamkeitbedarf in vier Kategorien**: PRD-/Addendum-Konsistenz, UX-/Architektur-Alignment, Epic-/Story-Struktur und offene Implementierungsentscheidungen. Die fünf oben genannten unmittelbaren Maßnahmen sollten vor dem jeweils betroffenen Implementierungs-Gate erledigt werden. Für den nächsten geplanten Forecast-Schritt sind insbesondere AD-8, AD-11 und Story 5.3 relevant; nach deren Bereinigung kann Gate A mit vertretbarem Planungsrisiko beginnen.

**Bewertungsdatum:** 15.07.2026  
**Assessor:** Codex – Implementation Readiness Review  
**Projekt:** wbs_final_project / Goalgebra
