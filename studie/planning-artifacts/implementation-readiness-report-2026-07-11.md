---
stepsCompleted: ['step-01-document-discovery', 'step-02-prd-analysis', 'step-03-epic-coverage-validation', 'step-04-ux-alignment', 'step-05-epic-quality-review', 'step-06-final-assessment']
documentsIncluded:
  prd:
    - studie/planning-artifacts/prds/prd-wbs_final_project-2026-07-10/prd.md
    - studie/planning-artifacts/prds/prd-wbs_final_project-2026-07-10/addendum.md
  architecture:
    - studie/planning-artifacts/architecture/architecture-wbs_final_project-2026-07-10/ARCHITECTURE-SPINE.md
  epics:
    - studie/planning-artifacts/epics.md
  ux:
    - studie/planning-artifacts/ux-designs/ux-wbs_final_project-2026-07-10/DESIGN.md
    - studie/planning-artifacts/ux-designs/ux-wbs_final_project-2026-07-10/EXPERIENCE.md
  kontext:
    - studie/planning-artifacts/briefs/brief-wbs_final_project-2026-07-10/brief.md
    - studie/planning-artifacts/briefs/brief-wbs_final_project-2026-07-10/addendum.md
    - docs/daten-katalog.md
    - docs/datengrundlage-und-rechtslage.md
    - docs/datenquellen-recherche.md
---

# Implementation Readiness Assessment Report

**Date:** 2026-07-11
**Project:** wbs_final_project

## Dokumenten-Inventar

| Typ | Datei | Stand |
|---|---|---|
| PRD | `prds/prd-wbs_final_project-2026-07-10/prd.md` (+ `addendum.md`) | 10.07.2026 |
| Architecture | `architecture/architecture-wbs_final_project-2026-07-10/ARCHITECTURE-SPINE.md` | 10.07.2026 |
| Epics & Stories | `epics.md` (Gesamtdokument) | 11.07.2026 |
| UX Design | `ux-designs/ux-wbs_final_project-2026-07-10/DESIGN.md` + `EXPERIENCE.md` | 10.07.2026 |

Keine Duplikate (whole + sharded). Keine fehlenden Pflichtdokumente. Zusatzkontext: Brief (brief.md + addendum.md) und `docs/` (Daten-Katalog, Datengrundlage/Rechtslage, Datenquellen-Recherche).

## PRD Analysis

Quelle: `prd.md` (Status: final, 2026-07-10) + `addendum.md`. PRD vollständig gelesen, alle Anforderungen extrahiert.

### Functional Requirements

**4.1 Spielübersicht (Startscreen)**

- **FR-1 Tagesliste:** Der Nutzer sieht für ein gewähltes Datum alle Spiele der abgedeckten Wettbewerbe, gruppiert nach Wettbewerb mit Liga-Header, Top-Ligen zuerst. Testbar: n Gruppen mit korrekten Liga-Headern, je Zeile Anstoßzeit/Minute/Status, Teams, Ergebnis, Leerzustand ohne Fehler.
- **FR-2 Datums-Navigation und Status-Filter:** Datumswechsel (vor/zurück, Kalender) und Status-Filter (alle, live, beendet, anstehend). Testbar: Default heutiges Datum, "live" ergibt sich aus letztem Refresh, Datenstand sichtbar, snapshot-basiert mit nutzergesteuertem Refresh, kein Live-Polling.
- **FR-3 Vorhersage-Badge:** Anstehende Spiele zeigen in der Zeile eine kompakte Vorhersage (1X2-Tendenz). Testbar: Badge für jedes abgedeckte anstehende Spiel, Spiele ohne Vorhersage zeigen kein Badge und keinen Fehler.
- **FR-4 Navigation zum Spieldetail:** Klick auf Spielzeile öffnet die korrekte Spieldetailseite.

**4.2 Spieldetailseite**

- **FR-5 Spielkopf mit Kontext:** Teams, Ergebnis/Anstoßzeit, Wettbewerb, Spieltag, Datum, Stadion, Wetter zum Anpfiff. Testbar: Wetter nur bei geocodiertem Stadion, sonst ausgeblendet.
- **FR-6 Event-Timeline:** Tore (Schütze, Vorlage), Karten, Wechsel mit Minute und verlinkten Spielern. Testbar: korrekte Minutenreihenfolge inkl. Nachspielzeit (45+2), Spielernamen verlinken aufs Profil.
- **FR-7 Match-Statistiken:** Team-Statistiken (Ballbesitz, Schüsse, Schüsse aufs Tor, Ecken, Fouls, xG wo verfügbar) mit Perioden-Filter wo Datenlage vorhanden. Testbar: Balken-Gegenüberstellung, fehlende Kategorien weggelassen statt 0.
- **FR-8 Momentum-Graph:** Verlaufskurve der Spielkontrolle mit Tor-Markern. Testbar: Graph bei Datenbasis, sonst Sektion ausgeblendet. [ANNAHME: bevorzugt eigene Event-Berechnung, Quell-Daten als Fallback, entscheidet Architektur]
- **FR-9 Aufstellungen:** Formation auf Spielfeld-Grafik mit Bank und Wechseln. Vor Anpfiff voraussichtliche Aufstellung (als Prognose gekennzeichnet, mit Konfidenz und historischer Trefferquote je Team), nach Anpfiff real, plus Abgleich prognostiziert vs. real (wie viele der 11 Starter trafen zu).
- **FR-10 Spieler-Scores im Spiel:** SV-Match-Rating je Aufstellungsspieler, beste Spieler hervorgehoben, Profil-Links. Testbar: Rating ab Minuten-Schwelle, darunter "zu kurz für Rating".
- **FR-11 H2H und Form:** Letzte Duelle beider Teams und Form (letzte 5 Spiele). Testbar: mindestens letzte 5 Duelle sofern vorhanden.
- **FR-12 Vorhersage-Panel im Spieldetail:** Bei anstehenden Spielen volles Vorhersage-Panel samt Begründung, nach Abpfiff Vorhersage vs. Ergebnis mit Treffer-Kennzeichnung.

**4.3 Spielvorhersage**

- **FR-13 1X2-Wahrscheinlichkeiten mit Empfehlung:** Kalibrierte Wahrscheinlichkeiten Heimsieg/Unentschieden/Auswärtssieg, vorhergesagtes Ergebnis, Empfehlung mit Konfidenz. Testbar: Summe 100 % (±1), Konsistenz Empfehlung/Ergebnis/Wahrscheinlichkeiten, sichtbarer Hinweis "Analyse-Demonstration, keine Wettberatung".
- **FR-14 Vorhersage-Begründung:** Nachvollziehbare Begründung (Form, Elo-Differenz, xG-Trends, H2H, Heimvorteil, Modell-Faktoren). Testbar: mindestens 3 einflussreichste Faktoren mit Richtung.
- **FR-15 Backtest- und Kalibrierungs-Report:** Trefferquote, Brier Score, Log Loss auf historischen Spielzeiten (temporaler Split), Vergleich gegen naive Baselines (Heimvorteil, Elo-only) und Quoten-Benchmark, Kalibrierungsdiagramm. Testbar: identische Testzeiträume, Quoten-Benchmark nur bei Quoten-Abdeckung, laufende Treffer-Statistik aktualisiert je Refresh.
- **FR-16 Vorhersage-Tabelle:** Alle anstehenden Spiele als dichte Tabelle (Forebet-Stil): Anstoß, Teams, 1X2-Prozente, Empfehlung, Ergebnis, Wetter, nach Abpfiff Treffer-Farbcodierung. Testbar: Gruppierung nach Wettbewerb, Sortierung nach Anstoß, Wettbewerbs-Filter, "keine Vorhersage"-Kennzeichnung konsistent zu FR-3.

**4.4 Spieler-Profil und Suche**

- **FR-17 Spieler-Suche:** Namenssuche mit Filtern (Positionsgruppe, Rolle, Liga, Alter, Marktwert-Spanne, Vertragsende). Testbar: diakritik-tolerant, sortierbare Ergebnisliste (Name, Alter, Position, Verein, Marktwert, SV-Saisonrating).
- **FR-18 Profilkopf mit Bio und Soft-Facts:** Name, Foto-Platzhalter, Verein, Positionsgruppe/Rolle, Geburtsdatum/Alter, Größe, Fuß, Nationalitäten, Vertragsende, Marktwert, abgeleitete Sprachen. Testbar: Sprachen als Heuristik gekennzeichnet, fehlende Werte als "unbekannt", Profil bricht nicht.
- **FR-19 Marktwert-Historie:** Karriere-Chart mit Transfer-Markern. Testbar: Stichtagsdatum je Datenpunkt, Transfer-Marker mit Ablöse.
- **FR-20 Leistungsdaten Saison und Spiel:** Saison-Statistiken je Wettbewerb/Saison (wählbar) und Match-Log (Minuten, Kernstatistiken, SV-Match-Rating, Spieldetail-Links). Testbar: konsistente Auswahl, Statistik-Tiefe variiert je Liga, fehlende Felder gekennzeichnet.
- **FR-21 Heatmap und Shotmap:** Saison-Heatmap und Shotmap mit xG je Schuss, Saison wählbar. Testbar: Dichte-Overlay, Shotmap mit Position/xG/Ergebnis, Fallback eigene Dichte-Berechnung als Tiefen-Pfad für ausgewählte Spieler, Endpoint-Verprobung in Inventur (FR-44), unterhalb Big-5 Lücken-Kennzeichnung als Normalfall.
- **FR-22 Transferhistorie:** Alle Wechsel (Datum, Vereine, Ablöse, Leihe-Kennzeichnung soweit ableitbar). Testbar: Ablöse unterscheidet Betrag / ablösefrei / unbekannt.
- **FR-23 SV-Rating-Verlauf:** Zeitreihe (je Spiel, gleitender Schnitt) über Saison/Karriere. Testbar: konsistent mit Match-Log.

**4.5 Similar-Player, Rollen und Vergleich**

- **FR-24 Rollen-Clustering:** Jede Spieler-Saison mit ausreichenden Minuten erhält Positionsgruppe + geclusterte Rolle mit sprechendem Namen und Konfidenz. Testbar: mindestens 2 Rollen je Positionsgruppe, deutsche Namen + Kurzbeschreibung, unter Minuten-Schwelle nur Positionsgruppe, Zuordnung im Profil einsehbar, Rollen-Granularität degradiert dokumentiert je Liga-Datenlage (Inventur FR-44).
- **FR-25 Similar-Player-Liste:** Top-N ähnlichste Spieler innerhalb Positionsgruppe (optional Rolle) mit Score und tragenden Merkmalen, Filter Liga/Alter/Marktwert/Vertragsende. Testbar: keine fremde Positionsgruppe, mindestens 3 Merkmale je Treffer, Plausibilitätspaare wechselseitig in Top-N.
- **FR-26 Radar mit Perzentilen:** Perzentile gegen Positionspool (Liga+Saison wählbar). Testbar: Perzentile nur innerhalb Positionsgruppe/Pool, positionsgruppen-spezifische Metrik-Auswahl.
- **FR-27 Spieler-Vergleich:** 2 bis 3 Spieler: Radar-Overlay, Statistik-Gegenüberstellung, Heatmaps nebeneinander, Soft-Facts. Testbar: Vergleich über Positionsgruppen nur nach expliziter Bestätigung mit Warnhinweis.

**4.6 SV-Rating** (Minuten-Schwellen: Match-Rating ab 20 Min., Saison-Rating/Rolle ab 450 Saisonminuten [ANNAHME, justierbar])

- **FR-28 Match-Rating:** Je Spieler/Spiel Rating 1 bis 10, positionsspezifisch. Testbar: je Positionsgruppe berechnet, Verteilung im Modell-Report einsehbar.
- **FR-29 Saison-Rating:** Minutengewichtetes Aggregat je Spieler/Wettbewerb/Saison. Testbar: erst ab Mindest-Einsatzzeit, sonst "Stichprobe zu klein".
- **FR-30 Rating-Validierungs-Report:** Spearman-Korrelation gegen mindestens ein professionelles Referenz-Rating, je Positionsgruppe. Testbar: Korrelationswerte, Stichprobengrößen, Testzeitraum.
- **FR-31 Rating-Erklärbarkeit:** Größte positive/negative Beitragsfaktoren je Match-Rating. Testbar: Top-3-Faktoren mit Richtung und Größenordnung.

**4.7 Transfer-Fit und Vereins-DNA**

- **FR-32 Vereinsprofil anlegen und pflegen:** Spielstil-Dimensionen, Liga/Niveau, Budget, Positionsbedarf, teilweise vorbefüllt, Formular ohne Login, lokal, mehrere Profile. Testbar: anleg-/editier-/löschbar, übersteht Neustart, Auto-Vorschlag gekennzeichnet und nur bei ausreichender Teamdaten-Abdeckung.
- **FR-33 Fit-Score:** Je Spieler/Vereinsprofil mit Teilscores (sportlich, stilistisch, Umfeld) und Erklärung. Testbar: Teilscores einzeln einsehbar, Gewichtung dokumentiert, Klartext-Erklärung mit Passungs- und Risikofaktoren.
- **FR-34 Transfererfolgs-Prognose:** Zielmaß Einsatzminuten-Anteil Folgesaison, Unsicherheitsband, temporaler Split. Testbar: nie Punktwert ohne Unsicherheit, Prognosegüte auf Held-out-Jahrgängen inkl. Baseline-Vergleich, transfer_fee NULL ≠ 0, Leihe-Heuristik mit gemessener Präzision im Report.
- **FR-35 Kandidaten-Ranking:** Sortierte, lokal gespeicherte Kandidatenliste (Fit-Score × Verfügbarkeits-Heuristik). Testbar: respektiert Profil-Filter, nennt Score-Bestandteile.

**4.8 Spieler-Forecast (experimentell)**

- **FR-36 Nächstes-Spiel-Forecast:** Erwartetes SV-Rating als Intervall + Torbeteiligungs-Wahrscheinlichkeit mit Kontext und Baseline-Vergleich. Testbar: immer Unsicherheitsintervall + Label "experimentell", Report weist Güte gegen Baseline (Saisonmittel) aus.

**4.9 News-Signal**

- **FR-37 News-Feed je Spieler:** Schlagzeilen aus RSS-Quellen mit Quelle, Zeitstempel, Link, nur Headline/Teaser. Testbar: Link auf Original, keine Volltexte gespeichert/angezeigt.
- **FR-38 Ereignis-Tags:** Heuristische/modellbasierte Tags (Verletzung, Sperre, Skandal, Wechselgerücht, Sonstiges) mit Konfidenz. Testbar: Tags fließen nicht in SV-Rating, Fit-Score oder Spielvorhersage, einzige Ausnahme: Verletzung/Sperre darf die Aufstellungs-Prognose (FR-9) speisen, dort als Quelle ausgewiesen.
- **FR-39 News-Sammlung:** RSS-Polling je Refresh mit lokaler Persistenz (RSS hat kein Archiv). Testbar: keine Duplikate bei Doppel-Poll, Spieler-Zuordnung via Gazetteer-Abgleich, stichprobenhaft geprüft.

**4.10 CV-Videoanalyse**

- **FR-40 Video-Upload mit Aufnahme-Anforderungen:** Upload mit dokumentierten Anforderungen (erhöhte feste Kamera, Mittellinie, Weitwinkel, Vollfeld), grobe Verstöße erkannt und gemeldet. Testbar: Formate/Grenzen dokumentiert, Verstöße blockieren mit Meldung, ungeeigneter Winkel erzeugt Warnung mit Fortfahren-Option.
- **FR-41 Analyse-Pipeline:** Asynchron mit Fortschrittsanzeige: Objekterkennung, Team-Zuordnung (Trikotfarbe), Spieler-/Ball-Tracking, Feldkalibrierung, Kamerabewegungs-Kompensation. Testbar: Phase + Fortschritt sichtbar, Abbruch möglich, Ergebnisse persistiert und nach Neustart aufrufbar.
- **FR-42 Analyse-Ergebnisse:** Distanz, Durchschnitts-/Spitzengeschwindigkeit, Sprints je Spieler, Ballbesitz je Team, Pässe/Schüsse (heuristisch), 2D-Feld-Replay, Heatmaps. Testbar: physische Metriken je getracktem Spieler, Event-Metriken als heuristisch gekennzeichnet.
- **FR-43 Qualitäts-Kennzeichnung und Korrektur:** Konfidenz-Angaben (Track-Abdeckung, Kalibrierungsgüte), manuelle Team-Korrektur mit Neuberechnung. Testbar: nach Korrektur ändern sich Ballbesitz und Team-Aggregate nachvollziehbar.

**4.11 Datenfundament**

- **FR-44 Daten-Inventur:** Alle Quellen einzeln ausführbar, Inventur-Lauf erzeugt Coverage-Report (Felder je Quelle/Liga/Saison), endgültige Feld-/Quellenauswahl fällt auf dieser Basis. Testbar: Report als einsehbares Artefakt mit Ligen, Saisons, Zeilen, Füllgraden.
- **FR-45 Snapshot-Verwaltung:** App arbeitet vollständig aus versioniertem lokalem Snapshot, Scraping und Betrieb entkoppelt. Testbar: App funktioniert offline vollständig, Datenstand (Stichtag je Quelle) sichtbar.
- **FR-46 ID-Mapping:** Quellenübergreifende Verknüpfung: Mapping-Ressourcen zuerst, Fuzzy-Matching (Name+Geburtsdatum+Verein) als Fallback, unsichere Fälle in Prüf-Queue. Testbar: Mapping-Report je Quellenpaar (Match-Rate, Auto/Manuell/Unmatched), dokumentierte Stichproben-Prüfung, Prüf-Queue in der App bedienbar.
- **FR-47 Refresh-Lauf:** Nutzergesteuert, inkrementell, Rate Limits eingehalten, kein Dauerbetrieb. Testbar: Protokoll je Quelle, kein Re-Scrape vorhandener Spiele, Quell-Ausfall degradiert nur betroffene Panels.
- **FR-48 Datenqualitäts-Checks:** Plausibilitätsprüfungen je Snapshot (Duplikate, Minuten-Summen, NULL-Semantik, Ausreißer). Testbar: Befundbericht je Snapshot, kritische Befunde blockieren Freigabe.

**4.12 Showcase-Verpackung**

- **FR-49 Quickstart mit Beispiel-Snapshot:** README mit Setup + mitgelieferter Beispiel-Snapshot. Testbar: lauffähige App in unter 15 Minuten [ANNAHME], README nennt Architektur, Quellen, Modelle, verlinkt Modell-Reports (FR-15, FR-30, FR-46).
- **FR-50 Demo-Video:** Kurzes Video durch die Kern-Flows, im README verlinkt. Testbar: existiert, deckt genannte Flows ab [ANNAHME: wenige Minuten].

**Total FRs: 50**

### Non-Functional Requirements

- **NFR-1 Lokal-first:** Alle Funktionen laufen vollständig auf einem Entwickler-Rechner (WSL2) ohne Cloud-Abhängigkeiten. Internet nur für Scraping/Refresh.
- **NFR-2 Scraping-Disziplin:** Rate Limits strikt (FBref max. 8,5 Req/Min via 7s-Delay, 1 Req/s für ungedrosselte Reader, keine Parallelisierung innerhalb einer Quelle). Historische Daten genau einmal gescrapt und gecacht.
- **NFR-3 Degradation statt Ausfall:** Ausfall fragiler Quellen (Sofascore, WhoScored, SoFIFA) degradiert einzelne Panels mit Kennzeichnung, nie ganze Seiten oder Läufe.
- **NFR-4 Reproduzierbarkeit:** Dokumentierte Umgebung, versionierte Snapshots, feste Seeds, temporale Train/Test-Splits.
- **NFR-5 Transparenz:** Jedes ML-Ergebnis trägt Unsicherheit und Erklärung, Datenstand je Screen sichtbar, Modell-Reports sind Teil des Produkts.
- **NFR-6 Performance:** Kernansichten laden aus dem Snapshot in unter 2 Sekunden [ANNAHME]. CV-Analyse ausgenommen (Batch).
- **NFR-7 Lizenz-Compliance:** StatsBomb-Attribution, keine kommerzielle Nutzung, keine News-Volltexte, ToS-Graubereichs-Quellen nur mit minimalem Volumen und dokumentiertem Request-Budget je Lauf.

**Total NFRs: 7**

### Additional Requirements

**Qualitätsziele der Modelle (§9, alle Zielwerte [ANNAHME], justierbar):**
- SM-1: SV-Rating Spearman ≥ 0,55 gegen Referenz-Rating je Big-5-Positionsgruppe (validiert FR-28 bis FR-30).
- SM-2: 1X2-Modell schlägt beide Baselines im Brier Score, nahe am Quoten-Benchmark, Kalibrierungsdiagramm (validiert FR-13, FR-15).
- SM-3: ID-Mapping ≥ 95 % Auto-Match bei ≤ 1 % Fehlmatch für Big-5 (validiert FR-46).
- SM-4: Similar-Player-Plausibilitätsliste ≥ 80 % (validiert FR-25).
- SM-5: Aufstellungs-Prognose ≥ 8 von 11 Startern im Backtest (validiert FR-9).
- Gegen-Metriken: SM-C1 (Trefferquote nie auf Kosten der Kalibrierung), SM-C2 (Abdeckung nie auf Kosten der Fehlmatch-Quote).

**Constraints und Kontext:**
- 4-Wochen-Timebox, voller Funktionsumfang gesetzt, Baureihenfolge (§8.1, 11 Schritte, match-first) ist zugleich Prioritätsleiter: Offenes wird dokumentierte Ausbaustufe, nicht still gestrichen.
- Nicht-Ziele (§7): kein Wettprodukt, kein Hosting/Login, kein Live-Ticker, keine Mobile-App, kein eigenes xG-Modell, keine FBref-Advanced-Dumps, keine Exporte, keine News-Volltexte, keine kommerzielle Nutzung.
- Technologie (Addendum): FastAPI-Backend, Next.js/TypeScript/Tailwind/shadcn-Frontend, WSL2, venv Python 3.11, soccerdata als git-Install (Fix #944), /mnt/c ist langsames 9p-Dateisystem.
- Datenpfade je Feature im Addendum (kanonisch: docs/daten-katalog.md), inkl. eigenem Beschaffungspfad transfermarkt-api für 2. Bundesliga/3. Liga.
- Offene Fragen (§10): Tiefe der deutschen Ligen (entscheidet Inventur FR-44), Vereinsprofil-Spielstil-Achsen (Vorschlag in Architektur-/Modellphase).
- Annahmen-Index (§11): bestätigt u.a. Snapshot-Betrieb, Rating-Skala 1-10, UI-Sprache Deutsch. Offen: Momentum-Quelle (Architektur), Minuten-Schwellen, Quickstart-Richtwert, Theme-Default (UX), Ladezeit-Richtwert, Modell-Zielwerte.

### PRD Completeness Assessment

Die PRD ist ungewöhnlich vollständig und implementierungsnah: 50 global nummerierte FRs mit testbaren Konsequenzen, 7 NFRs, Modell-Qualitätsziele mit Gegen-Metriken, explizite Nicht-Ziele, Baureihenfolge als Prioritätsleiter und ein gepflegter Annahmen-Index. Annahmen sind inline markiert, Datenpfade und Betriebs-Realität sind ins Addendum ausgelagert. Zwei bewusst offene Fragen (deutsche Ligen-Tiefe, Vereinsprofil-Achsen) sind mit Entscheidungsmechanismus (Inventur FR-44 bzw. Architekturphase) versehen, also keine Blocker, aber prüfwürdig gegen Epics-Abdeckung.

## Epic Coverage Validation

Methode: Abgleich der FR-Coverage-Map (epics.md Z.217-268) gegen die realen Story-ACs, verifiziert durch 8 parallele adversariale Prüf-Agenten (je Epic, jede testbare PRD-Konsequenz einzeln) plus einen Drift-Check PRD-Wortlaut vs. FR-Restatement im Epics-Dokument.

### Coverage Matrix

| FR | Kurztitel | Epic-Zuordnung (Stories) | Status |
|---|---|---|---|
| FR-1 | Tagesliste | Epic 2 (2.1, 2.6) | ✓ Covered |
| FR-2 | Datums-Navigation/Status-Filter | Epic 2 (2.1) | ✓ Covered |
| FR-3 | Vorhersage-Badge | Epic 5 (5.1, 5.2) | ✓ Covered |
| FR-4 | Navigation Spieldetail | Epic 2 (2.2) | ✓ Covered |
| FR-5 | Spielkopf mit Kontext | Epic 2 (2.2) | ✓ Covered |
| FR-6 | Event-Timeline | Epic 2 (2.4) | ✓ Covered |
| FR-7 | Match-Statistiken | Epic 2 (2.3) | ⚠ Partial |
| FR-8 | Momentum-Graph | Epic 2 (2.4) | ✓ Covered |
| FR-9 | Aufstellungen (real + Prognose) | Epic 2 (2.5) + Epic 7 (7.1, 7.4) | ✓ Covered |
| FR-10 | Spieler-Scores im Spiel | Epic 4 (4.1) | ✓ Covered |
| FR-11 | H2H und Form | Epic 2 (2.2) | ✓ Covered |
| FR-12 | Vorhersage-Panel | Epic 5 (5.1, 5.2) | ✓ Covered |
| FR-13 | 1X2 mit Empfehlung | Epic 5 (5.1, 5.2, 5.3) | ⚠ Partial |
| FR-14 | Vorhersage-Begründung | Epic 5 (5.1, 5.2) | ✓ Covered |
| FR-15 | Backtest-/Kalibrierungs-Report | Epic 5 (5.1, 5.4) | ⚠ Partial |
| FR-16 | Vorhersage-Tabelle | Epic 5 (5.1, 5.3) | ⚠ Partial |
| FR-17 | Spieler-Suche | Epic 3 (3.2) + 4.3/4.4 (Rating/Rolle) | ✓ Covered |
| FR-18 | Profilkopf Bio/Soft-Facts | Epic 3 (3.1) + 4.4 (Rolle) | ✓ Covered |
| FR-19 | Marktwert-Historie | Epic 3 (3.3) | ✓ Covered |
| FR-20 | Leistungsdaten Saison/Spiel | Epic 3 (3.4) + 4.3 (Rating-Spalte) | ✓ Covered |
| FR-21 | Heatmap und Shotmap | Epic 3 (3.5) + 1.2 (Verprobung) | ✓ Covered |
| FR-22 | Transferhistorie | Epic 3 (3.3) | ✓ Covered |
| FR-23 | SV-Rating-Verlauf | Epic 4 (4.3) | ✓ Covered |
| FR-24 | Rollen-Clustering | Epic 4 (4.4, 1.2) | ⚠ Partial |
| FR-25 | Similar-Player-Liste | Epic 4 (4.5) | ⚠ Partial |
| FR-26 | Radar mit Perzentilen | Epic 4 (4.5, 4.1) | ✓ Covered |
| FR-27 | Spieler-Vergleich | Epic 4 (4.6) | ✓ Covered |
| FR-28 | Match-Rating | Epic 4 (4.1, 4.2) | ✓ Covered |
| FR-29 | Saison-Rating | Epic 4 (4.3) | ✓ Covered |
| FR-30 | Rating-Validierungs-Report | Epic 4 (4.2) | ✓ Covered |
| FR-31 | Rating-Erklärbarkeit | Epic 4 (4.2) | ✓ Covered |
| FR-32 | Vereinsprofil | Epic 6 (6.1) | ✓ Covered |
| FR-33 | Fit-Score | Epic 6 (6.2) | ⚠ Partial |
| FR-34 | Transfererfolgs-Prognose | Epic 6 (6.3) | ⚠ Partial |
| FR-35 | Kandidaten-Ranking | Epic 6 (6.4) | ✓ Covered |
| FR-36 | Nächstes-Spiel-Forecast | Epic 7 (7.2) | ✓ Covered |
| FR-37 | News-Feed je Spieler | Epic 7 (7.3) | ✓ Covered |
| FR-38 | Ereignis-Tags | Epic 7 (7.4, 7.1) | ✓ Covered |
| FR-39 | News-Sammlung | Epic 7 (7.3) | ✓ Covered |
| FR-40 | Video-Upload | Epic 8 (8.1, 8.2, 8.3) | ✓ Covered |
| FR-41 | CV-Analyse-Pipeline | Epic 8 (8.2, 8.3) | ✓ Covered |
| FR-42 | CV-Ergebnisse | Epic 8 (8.3, 8.4) | ✓ Covered |
| FR-43 | Qualität/Team-Korrektur | Epic 8 (8.5) | ✓ Covered |
| FR-44 | Daten-Inventur | Epic 1 (1.2, 1.3) | ⚠ Partial |
| FR-45 | Snapshot-Verwaltung | Epic 1 (1.1, 1.3) | ✓ Covered |
| FR-46 | ID-Mapping | Epic 1 (1.5) | ✓ Covered |
| FR-47 | Refresh-Lauf | Epic 1 (1.6) + 2.1/5.4/7.3 (Registry) | ✓ Covered |
| FR-48 | Datenqualitäts-Checks | Epic 1 (1.4) | ⚠ Partial |
| FR-49 | Quickstart | Epic 8 (8.6) + 1.3 (Mechanik) + 2.6 (Fixture) | ✓ Covered |
| FR-50 | Demo-Video | Epic 8 (8.7) | ⚠ Partial |

Keine FRs im Epics-Dokument ohne PRD-Entsprechung (FR-1 bis FR-50 mappen 1:1). Die Cross-Epic-Absenz-Slot-Mechanik ist beidseitig verankert und verifiziert (Epic 2/3 legen typisierte Slots an, Epics 4, 5, 6, 7 füllen sie nachweislich per AC).

### Missing Requirements (Teilanforderungs-Lücken)

Kein FR fehlt komplett. 11 FRs haben Teilanforderungen ohne AC-Nachweis. Systematisches Muster: Die Lücken entstehen fast immer schon im FR-Restatement des Epics-Dokuments (Z.25-125), wo Qualifier und Aufzählungen beim Umformulieren wegfallen, die Stories erben den verkürzten Wortlaut.

**Prioritär (inhaltliche Lücke, sollte vor Implementierung gefixt werden):**

1. **FR-33 (Story 6.2):** PRD definiert die Teilscore-Inhalte (sportlich: Rolle + Leistungsniveau, stilistisch: Spielstil-Abgleich, Umfeld: Liga-Sprung, Ausland/Sprachraum). Story nennt nur die nackten Labels. Speziell der Umfeld-Teilscore hat keinen Nachweis: Die Berechnungs-Inputs in 6.2 enthalten weder Liga-Niveau-Vergleich noch Sprachraum-Daten (abgeleitete Sprachen aus FR-18 werden nicht referenziert). Empfehlung: Teilscore-Semantik als AC in 6.2 aufnehmen und die Inputs ergänzen.
2. **FR-24 (Story 4.4):** PRD-Konsequenz "Die Rollen-Zuordnung ist im Profil einsehbar inklusive der Merkmale, die sie treiben" fehlt. Story zeigt nur Badge + generische Kurzbeschreibung. Empfehlung: AC analog zu FR-31-Beitragsfaktoren ergänzen.
3. **FR-15 (Story 5.4):** Die konkret geforderten Baselines (Heimvorteil, Elo-only) sind in keinem AC benannt, nur "naive Baselines". SM-2 ("schlägt beide naiven Baselines") setzt genau diese zwei voraus. Empfehlung: Baselines im AC benennen.
4. **FR-13 (Stories 5.1-5.3):** "Empfehlung mit Konfidenz-Einordnung" hat keinen AC-Nachweis, in der Vorhersage-Tabelle (5.3) fehlt jeder Konfidenz-Bezug an der Empfehlung.
5. **FR-34 (Story 6.3):** Die dokumentierte Leihe-Heuristik (Hin- und Rücktransfer-Muster) fehlt als AC, nur die Präzisions-Messung ist verankert. Eine undokumentierte Blackbox-Heuristik würde alle ACs erfüllen.

**Nachrangig (Qualifier-Verlust, geringe Implementierungs-Gefahr):**

6. **FR-44 (Story 1.2):** "Füllgrade der Kernfelder" wurde zu "Füllgrade" ohne Feld-Dimension je Liga/Saison.
7. **FR-48 (Story 1.4):** "Minuten-Summen je Saison" wurde zu "Minuten-Summen" ohne Saison-Bezug.
8. **FR-7 (Story 2.3):** Perioden-Aufzählung (gesamt, 1. HZ, 2. HZ) fehlt, nur der Degradationsfall ist geregelt.
9. **FR-25 (Story 4.5):** Anzeigepflicht "mindestens 3 tragende Merkmale" gilt nur fürs Pipeline-Artefakt, nicht für die UI-Anzeige.
10. **FR-16 (Story 5.3):** Spalten Anstoß und Teams ohne AC-Nachweis (Sortierung belegt nur die Logik, nicht die sichtbare Spalte).
11. **FR-50 (Story 8.7):** Längen-Richtwert "wenige Minuten" hat keinen Nachweis-Slot (der analoge Quickstart-Richtwert wird in 8.6 gemessen).

### Weitere Befunde der Verifikation

- **Drift-Muster im FR-Restatement:** 15 FRs und 3 NFRs verlieren beim Restatement in epics.md Wortlaut-Präzision (u.a. FR-2 Stale-Tages-Regel, FR-9 Abgleich-Metrik "8 von 11", FR-13 operationale Konsistenz-Regel, FR-14 offene Faktor-Liste, FR-18 einsehbare Sprachen-Herleitung, FR-36 Kontext-Dimensionen, NFR-3/NFR-7 Quellen-Aufzählungen). Da die Stories meist aus dem Restatement schöpfen, ist das die gemeinsame Fehlerquelle. Nicht alle Verluste schlagen auf Story-Ebene durch (viele Stories sind präziser als das Restatement).
- **Stillschweigend aufgelöste [ANNAHME]-Marker:** FR-8 (Momentum-Quelle als fest formuliert statt Architektur-Entscheid, faktisch durch Architektur entschieden), Minuten-Schwellen (als Festwert, aber via AR-13/domain.yaml justierbar abgesichert), FR-49 15-Minuten-Richtwert (jetzt hart gemessen in 8.6, eher Verschärfung), NFR-6 2-Sekunden-Wert. Größtenteils legitime Konkretisierungen durch die Architektur, aber nicht als solche ausgewiesen.
- **SM-3 hängt an keiner Story:** Story 1.5 weist Match-Rate und Fehlmatch-Quote nur aus, kein AC verlangt das Erreichen der Zielwerte (≥95 % / ≤1 %). Als Success Metric vertretbar, sollte aber bewusst sein.
- **Spieldetail-Layout weicht ab:** PRD 4.2 nennt "Übersicht (Timeline, Momentum, Kern-Statistiken, beste Spieler), Statistiken, Aufstellungen, H2H". Story 2.2 definiert Tabs "Details, Statistiken, Aufstellungen, Vorhersage" mit H2H im Details-Tab. Kein harter Widerspruch (PRD sagt "Sektionen bzw. Tabs"), aber Kern-Statistik-Vorschau und Beste-Spieler-Sektion in der Übersicht haben keinen AC.
- **Bewusste Einschränkungen ohne PRD-Anker:** Similar-Vorberechnung auf Top-50 gedeckelt (Filter können ausdünnen), FR-38 "genau ein Tag" je Schlagzeile (PRD lässt Mehrfach-Tags offen), FR-9/FR-36 Datenbasis-Schwellen (durch typisierte Absenz explizit gemacht).
- **Positiv:** Der Prognose-Ledger (5.1) sichert die FR-16-Konsistenzforderung strukturell statt nur textlich. Epic 7 dehnt die News-Isolation strenger aus als FR-38 verlangt. Story 4.2 übererfüllt FR-31 (Top-3 positiv UND negativ).

### Coverage Statistics

- Total PRD FRs: 50
- FRs mit Epic-Zuordnung: 50 (100 %)
- Auf AC-Ebene vollständig nachweisbar: 39 (78 %)
- Partial (Teilanforderung ohne AC-Nachweis): 11 (22 %), davon 5 prioritär
- FRs ohne jede Abdeckung: 0
- Phantom-FRs (in Epics, nicht in PRD): 0

## UX Alignment Assessment

### UX Document Status

**Gefunden:** DESIGN.md (Token, Komponenten-Optik, 393 Z.) + EXPERIENCE.md (IA, Verhalten, States, Accessibility, 246 Z.), beide final vom 10.07.2026, mit eigenem Validation-Report und Accessibility-Review. Methode: 4 parallele Prüf-Agenten (UX↔PRD, UX↔Architektur, Architektur↔PRD, UX-DR-Drift gegen Epics).

### Gesamtbild

Kein kritischer Blocker in keiner der vier Richtungen. UX deckt alle 12 PRD-Feature-Gruppen und alle 5 User Journeys Beat für Beat ab, verteidigt die Nicht-Ziele aktiv als Anti-Patterns, folgt der IA aus PRD §5.1 exakt und hat die offene Theme-Frage entschieden (Dark Default, Light vollwertig, WCAG-nachgerechnet). Die Architektur trägt die UX an den kritischen Stellen wörtlich (Absenz-Enum deckt alle vier UX-Lückenmuster, Chart-Schicht, localStorage-Grenze, Offline-Bündelung, meta.parameters für Schwellen-Tooltips, Prüf-Queue-Overlay). Alle 7 NFRs und beide offene PRD-§10-Fragen sind architektonisch verankert, die §11-Annahmen PRD-konform aufgelöst.

### Alignment Issues

**UX ↔ PRD (3 Warnings):**

1. **FR-35 Kandidaten-Ranking, Mechanik-Widerspruch (PO-Entscheidung nötig):** PRD beschreibt ein systemgeneriertes Ranking ("liefert SquadVector eine sortierte Kandidatenliste", Fit-Score × Verfügbarkeits-Heuristik), die UX ein manuell kuratiertes Shortlist-Werkzeug ("Ins Kandidaten-Ranking aufnehmen"-Button im Profil), ohne ASSUMPTION-Marker. Story 6.4 folgt dem PRD (on-demand-Berechnung über die Positionsgruppe). Dev-Agenten sehen zwei verschiedene Features.
2. **Spieldetail-Tab-Set:** PRD §4.2 "Übersicht, Statistiken, Aufstellungen, H2H" vs. UX/Stories "Details, Statistiken, Aufstellungen, Vorhersage" (H2H im Details-Tab, per ASSUMPTION offengelegt, aber als "entschieden" behauptet). Inhalte vollständig, Wortlaute inkonsistent.
3. **Globale Suche als Scope-Zuwachs:** UX führt die Topbar-Suche über Spieler, Vereine UND Spiele (Strg K, Command-Palette) ein, PRD kennt nur die Spieler-Suche (FR-17). Aufwandsrelevant (Suchindex/Endpoints für 3 Entitätstypen), in Story 3.2 bereits als AC übernommen. Faktisch entschieden, aber ohne PRD-Anker.

**UX ↔ Architektur (4 Warnings):**

4. **Absenz-Vertrag unterhalb der Panel-Ebene:** UX verlangt begründete Absenz je Zelle/Zeile ("zu kurz für Rating" vs. "Stichprobe zu klein"), der API-Vertrag (AD-7) kennt Absenz-Objekte nur auf Panel-Ebene und auf Feld-Ebene nur null=unbekannt. Ein Enum-Glied below_threshold kann die zwei UX-Labels nicht differenzieren. Dev muss den Vertrag selbst erweitern.
5. **status.json ohne strukturierten Fehlergrund:** UX-Analyse-Liste braucht je fehlgeschlagenem Lauf Phase + Klartext-Grund, das core-Statusmodell (AD-6) zählt kein Error-Feld auf, einziger Klartext-Kanal ist das Log.
6. **CV-Abbruch-Latenz:** UX verspricht "Abbruch jederzeit", die Cancel-Marke wird nur an Phasengrenzen gepollt, das Spieler-Tracking dominiert aber die Laufzeit als eine Phase. Poll-Punkte müssen feiner definiert werden.
7. **Spielstatus-Ableitung nicht verortet:** Die Dreiteilung anstehend/live/beendet samt Spielminute braucht die UX überall, das Frontend darf sie nicht selbst ableiten, aber kein AD legt fest, ob Pipeline oder API sie aus welchen Feldern liefert.

**Architektur ↔ PRD (3 Warnings):**

8. **FR-34 ohne Serving-Ort:** Die Transfererfolgs-Prognose fällt durch das AD-5-Raster: nicht vorberechenbar (hängt am Nutzer-Profil), aber nicht Teil der "genau zwei" On-Demand-Ausnahmen. Story 6.3 subsumiert sie still unter Ausnahme 1, der Spine-Wortlaut deckt das nicht.
9. **Similar-Top-50 vs. FR-25-Filter:** Kombinierte Filter (UJ-2: U23 + unter 500k) können die vorberechneten Top-50 leerfiltern, obwohl Kandidaten ab Rang 51 existieren. Kein Dokument benennt die Produktkonsequenz (deckt sich mit Step-3-Befund).
10. **Beispiel-Snapshot vs. Lizenz-Filter (UJ-1-Risiko):** Weitergabefähig sind nur transfermarkt-datasets, reep und StatsBomb Open Data. Die primären Match-Center-Quellen (Sofascore, FBref) sind im Beispiel-Snapshot ausgeschlossen, die "Spielübersicht heute" wäre leer, Timeline/Momentum nur für historische StatsBomb-Wettbewerbe darstellbar. Kein AC fordert den Nachweis, dass die UJ-1-Kernflows im lizenzgefilterten Bestand gefüllt funktionieren (Story 2.6 fordert Beleg-Fälle, adressiert den Konflikt aber nicht explizit).

**UX-DR-Drift (Epics-Restatement vs. UX-Dokumente):** Alle Zahlenwerte exakt übernommen, Accessibility-Floor fast vollständig abgebildet, keine Wert-Verfälschung. Lücken im UX-DR-Katalog (Similar-Karten-Pattern, Video-Upload-Verhalten, CV-Korrektur/Abbruch, "Rolle entfällt" unter Schwelle, News-Isolations-Ausnahme) sind **größtenteils durch die FR-basierten Story-ACs abgefedert** (Stories 4.5, 8.1-8.5, 4.4, 7.4 tragen genau diese Verhalten). Real offen bleiben: die Querverlinkungs-Ketten-Anforderung (kein Bereich Sackgasse) existiert nur verstreut in einzelnen Link-ACs, und der UX-DR20-Vermerk "greift ab nächstem Build" wirkt gegenüber EXPERIENCE.md ("wirkt sofort") erfunden, ist aber durch AD-4 gedeckt (sofortige Overlay-Wirkung in Queue/Report, Snapshot-Daten erst ab Rebuild), also konsistent, nur quellenlos beschriftet.

### Warnings

- Kleinere PRD-Elemente ohne explizite UX-Behandlung (Dev kann aus PRD schließen, Muster existieren): FR-16 Wettbewerbs-Filter der Vorhersage-Tabelle, FR-18 abgeleitete Sprachen (Heuristik-Tag-Muster übertragbar), FR-36 Torbeteiligungs-Wahrscheinlichkeit im Forecast-Band.
- Kaggle-Begriff im Spine mehrdeutig: "Kaggle-Dump" in data/raw/ meint transfermarkt-datasets (CC0), das PRD lehnt einen anderen Kaggle-Bestand (FBref-Advanced) explizit ab. Klarstellung schützt vor Falsch-Anbindung.
- NFR-2-Detail (1 Request/Sekunde für ungedrosselte Reader) und NFR-6-Richtwert (2 Sekunden) sind im Spine nicht als bindende Regel bzw. messbares Budget verankert (in den Story-ACs von 1.2/2.1/3.1 aber jeweils präsent).

## Epic Quality Review

Methode: 8 parallele Story-Qualitäts-Prüfer (je Epic: Story-Form, Sizing, AC-Qualität, Vorwärts-Abhängigkeiten, DB-Timing, Verifizierbarkeit) plus ein Cross-Epic-Prüfer (User-Value, Epic-Unabhängigkeit, Reihenfolge, Greenfield-Check). Basis: create-epics-and-stories-Standards, unter Berücksichtigung der dokumentierten planningPreference (bewusst grober Schnitt).

### Strukturelle Bewertung (bestanden)

- **User-Value:** Alle 8 Epic-Beschreibungen sind nutzerzentriert ("Nutzer starten/navigieren/finden/sehen/laden"). Epic 1 besteht die kritische Technik-Meilenstein-Prüfung: Offline-Start aus DQ-geprüftem Snapshot, bedienbarer Daten-Bereich, Refresh mit Protokoll sind echter Nutzer-/Betreiberwert.
- **Epic-Unabhängigkeit:** Alle deklarierten Abhängigkeiten zeigen rückwärts (Epic N braucht nur Epics < N). Vorwärts-Brücken sind über typisierte Absenz-Slots (AR-11) und den in Story 1.6 per Dummy-Quelle getesteten Registry-Vertrag sauber entschärft. Epic 5 ist bewusst von Epic 7 entkoppelt (FR-38-Isolation).
- **Greenfield-Check:** Architektur sagt "kein externer Starter" (AR-1), Story 1.1 ist die korrekte Setup-Story (uv-Workspace, gepinnte Versionen, ein Start-Script, pytest, OpenAPI-Kette).
- **DB-Timing:** Tabellen entstehen mit ihrem ersten Consumer (core-Spieler-Tabelle in 2.4, Anreicherung in 3.1 "ohne zweite Tabellen-Anlage", Nutzer-Store in 1.5/6.1 per Migrationskette). Kein Big-Design-Upfront.
- **AC-Handwerk:** Durchgängige Given/When/Then-Struktur mit messbaren Werten, systematische Fehler- und Leerzustände, vollständige FR/NFR/AR/UX-DR-Traceability je AC.

### 🔴 Critical Violations

Keine.

### 🟠 Major Issues (18, Nacharbeit vor Sprint-Start)

**Sequencing/Risiko:**
1. **Epic 8 kettet Showcase hinter CV (Cross-Epic):** Stories 8.6 (Quickstart/README, FR-49) und 8.7 (Demo-Video, FR-50) stehen hinter fünf CV-Stories mit dem höchsten technischen Risiko (Modell-/Tracker-Wahl fällt erst dort, AR-21). Läuft CV über, degradieren die gutachterkritischen Abnahme-Artefakte, die laut PRD-Prioritätsleiter nicht degradieren dürfen. Fix: 8.6/8.7 als timebox-geschützte End-Reserve markieren oder als eigenes Mini-Epic abtrennen.

**Sizing:**
2. **Story 1.1 überladen:** Setup + Shell-UX + A11y-Regelwerk + Responsive + OpenAPI-Kette, ~25 prüfbare Klauseln, Klumpenrisiko in Woche 1. Fix: in 1.1a Fundament/Vertragskette und 1.1b Shell-UX teilen.
3. **Story 6.3 bündelt drei Liefergegenstände:** ML-Lebenszyklus (Training, Kodierungs-Tests, Leihe-Messung) + Report-View + Profil-UI. Fix: 6.3a Pipeline, 6.3b Serving+UI.

**Nicht abnehmbare Kern-ACs (fehlende Definitionen):**
4. **Story 1.4:** Kein AC definiert, was einen DQ-Befund "kritisch" macht, das Gate ist nicht objektiv abnehmbar. Fix: Klassifikation je Check-Typ in domain.yaml + zwei synthetische Testfälle (kritisch blockiert, unkritisch aktiviert).
5. **Story 5.1:** "Kalibrierte" Wahrscheinlichkeiten ohne Kalibrierungs-AC (Summe 100 % ist Normalisierung, keine Kalibrierung). Fix: explizite Kalibrierungsmethode + getrennter Validierungs-Split als AC.
6. **Story 5.1:** "Ausreichende Datenbasis" (Grenze Ledger-Zeile vs. no_prediction) undefiniert, steuert aber alle vier Epic-5-Stories. Fix: Schwelle in domain.yaml quantifizieren.
7. **Story 8.1:** Pre-Flight-Eignungs-Kriterien nicht messbar ("erkennbar ungeeigneter Winkel" nur per Beispiel). Fix: Messgröße (z.B. Feldlinien in N Frames / Probe-Homographie) + Schwellen in domain.yaml.

**Fehlende Daten-/Rechen-Zulieferung (verdeckter Scope):**
8. **Story 5.4:** Quoten-Benchmark braucht historische Wettquoten, keine Story ingestiert sie ("Quoten" existiert außerhalb von FR-15/Epic 5 nirgends im Dokument, Quelle football-data.co.uk steht nur im PRD-Addendum). Fix: Quoten-Ingest-AC in 5.1 oder 5.4.
9. **Story 4.2:** Referenz-Rating-Quelle wird vorausgesetzt, aber keine Story ingestiert sie (Inventur wählt nur, beschafft nicht). Fix: Ingest-AC in 4.2.
10. **Story 3.4:** Einzige Epic-3-Story ohne Build-/Ingest-AC, setzt Saison-Statistik- und Match-Log-Daten voraus, die keine frühere Story anlegt. Fix: Build-Given analog 3.1/3.3.
11. **Story 8.3/8.5:** Track-Abdeckung und Kalibrierungsgüte werden in 8.5 angezeigt, aber nirgends berechnet/persistiert. Fix: Persistenz-AC in 8.3.
12. **Story 6.1:** Auto-Vorschlag ohne Rechenort (kollidiert mit AD-5-Batch-Default) und ohne Ableitungsvorschrift Teamdaten → Dimension. Fix: Team-Spielstil-Vektor als Pipeline-Precompute-AC.

**Vertrags-/Semantik-Kollisionen:**
13. **Story 2.4/2.5:** Spielername-Links zeigen auf Profil-URLs, die erst Epic 3 baut, Klick-Verhalten davor undefiniert (nackter 404 widerspricht der eigenen Absenz-Philosophie). Fix: minimale Profil-Absenz-Route in 2.4 oder Namen bis Epic 3 als Text.
14. **Story 7.2:** Spieler-Forecast im Ledger kollidiert mit AR-9-Schlüssel (game_id, model_version, snapshot_id): mehrere Spieler je Spiel = Schlüsselkollision. Betrifft auch den Spine-Wortlaut (AD-5 legt alle Prognosen in denselben Ledger). Fix: eigener Schlüssel/Namespace für Spieler-Forecasts.
15. **Story 7.4:** Nach Anreicherung liegen zwei model_versions je Spiel im Ledger, keine AC sagt, welche der Tab zeigt und worauf Trefferquote/Abgleich rechnen. Fix: Anzeige-Semantik-AC.
16. **Story 4.5:** Plausibilitätspaar-AC widerspricht sich (hartes "erscheinen wechselseitig" vs. Report mit "ja/nein"-Ergebnis, das Scheitern zulässt). Fix: Abnahmesemantik eindeutig machen (Schwelle in domain.yaml).

**Fehlende Qualitäts-Gates an folgenreichen Heuristiken:**
17. **Story 7.3:** Gazetteer-Trefferqualität "stichprobenhaft geprüft" ohne Größe, Metrik, Kriterium (Story 1.5 macht es beim ID-Mapping vor). Fix: analog Mapping-Report konkretisieren.
18. **Story 7.4:** Ereignis-Tags ohne jede Qualitäts-AC, obwohl Verletzungs-/Sperren-Tags als einzige AR-15-Ausnahme die Aufstellungs-Prognose verändern. Fix: Stichproben-Prüfung mindestens für Verletzung/Sperre.

### 🟡 Minor Concerns (42, gebündelt nach Muster)

- **Unbestimmte Parameter ohne domain.yaml-Verortung (AR-13-Spannung):** Top-Ligen-Sortierung (2.1), Dreistufen-Grenze der Coverage-Matrix (1.3), Similar-N (4.5), Fit-Score-Skala und Faktor-Mindestanzahl (6.2), Kandidaten-Pool-Begrenzung (6.4), Momentum-Berechnungsparameter (2.4), Gegnerstärke/Form-Metriken (7.2).
- **Stichproben ohne Mindestgröße/Verfahren:** Mapping-Auto-Matches (1.5), Leihe-Heuristik (6.3), naive Baseline undefiniert (5.4, 6.3).
- **Unabgedeckte Randfälle:** Wetter geocodiert aber NULL (2.2), Live-Beleg-Fall fehlt in Fixture (2.6), "Rating noch nicht berechnet" passt auf keinen Absenz-Code (4.1), Radar-Absenz im Vergleich (4.6), Profil ohne Positionsbedarf (6.4), einseitige Aufstellungs-Prognose und fehlende Real-Aufstellung (7.1), Ball-Marker im Replay (8.4), Team-Korrekturen nach Neu-Lauf auf neuen Track-IDs (8.5).
- **Faktisch ungenaue Epic-Hinweise:** Suchtabelle angeblich aus Epic 1 (real: Story 3.2), Heatmap-/Replay-Komponenten angeblich aus Epic 2 (real: Thermik 3.5, Canvas/Replay neu in 8.4), News-Raw-Bestand angeblich aus Epic 1 (real: 7.3).
- **Sonstige AC-Schärfungen:** Platzhalter für 6 leere Sidebar-Bereiche nach Epic 1 (1.1), Inventur-Report-Artefakt/Format (1.2), konkrete Epic-1-Refresh-Quelle (1.6), Sortierung der Absenz-Spalte SV-Saisonrating (3.2), AR-20-Bio-Bindung in 3.1 spiegeln (3.3), Primärpfad-Build-AC für Heatmaps (3.5), AC-über-Folge-Stories in 4.1, "bzw."-Mehrdeutigkeit (4.3), Wetter sprachlich im Ledger (5.3), nicht definierte "weitere Filter" (5.3), AR-8-Wortlaut um FR-34 ergänzen (6.3), Güte-Report-Verortung in der IA (6.3), Governance-AC in GWT-Verkleidung (8.2), Voll-Lauf-Referenzen in 8.1.
- **Planungs-Korrektur:** Die reale Story-Zahl ist 42 (E1:6, E2:6, E3:5, E4:6, E5:4, E6:4, E7:4, E8:7), rechnerisch über 2 Stories pro Arbeitstag in der 4-Wochen-Timebox, davon 5 ML-Trainings- und 5 CV-Stories. Der Schnitt ist konsistent grob, aber die Gesamtlast kollidiert rechnerisch mit der Timebox. Die PRD-Prioritätsleiter fängt das nur ab, wenn je Story ein abnahmefähiger Kern definiert ist (besonders Epic 8).

## Summary and Recommendations

### Overall Readiness Status

**NEEDS WORK** — nahe an READY. Das Planungs-Set ist ungewöhnlich reif: 100 % FR-Abdeckung ohne Phantom-Anforderungen, nutzerzentrierte Epics ohne Vorwärts-Abhängigkeiten, ein konsistent durchgezogenes Absenz-Slot-Muster, vollständige Traceability je AC und eine Architektur, die PRD und UX an den kritischen Stellen wörtlich trägt. Kein einziger Critical-Befund. Was fehlt, ist Präzision an definierten Stellen: 18 Major-Punkte in den Stories, 5 prioritäre Coverage-Lücken, 10 Alignment-Warnings und eine offene Produkt-Entscheidung. Das ist gezielte Nacharbeit von überschaubarem Umfang (fast ausschließlich in epics.md, drei Punkte im Architecture Spine), kein strukturelles Problem.

### Critical Issues Requiring Immediate Action

Nichts blockiert hart, aber diese Punkte kosten bei Ignorieren am meisten:

1. **PO-Entscheidung FR-35:** PRD/Story 6.4 bauen ein systemgeneriertes Kandidaten-Ranking, die UX ein manuell kuratiertes Shortlist-Werkzeug. Zwei verschiedene Features, ein Dev-Agent wird eines davon falsch bauen. Entscheiden und in UX bzw. Story 6.4 nachziehen.
2. **Epic-8-Sequencing:** Quickstart (8.6) und Demo-Video (8.7) hängen hinter fünf CV-Stories mit dem höchsten technischen Risiko. Ohne Timebox-Schutz degradieren genau die Artefakte, die laut PRD nie degradieren dürfen.
3. **Beispiel-Snapshot vs. Lizenz-Filter:** Die UJ-1-Kern-Flows (Spielübersicht "heute", Timeline, Momentum) sind im weitergabefähigen Beispiel-Snapshot mit den erlaubten Quellen möglicherweise leer. Vor Baustufe 2 klären, wie der Gutachter-Pfad im gefilterten Bestand gefüllt funktioniert (Story 2.6 um diesen Nachweis ergänzen).
4. **Vier fehlende Daten-/Rechen-Zulieferungen:** Wettquoten-Ingest (5.4), Referenz-Rating-Ingest (4.2), Saison-Statistik-Build-AC (3.4), CV-Qualitätskennzahlen-Persistenz (8.3). Jeweils setzt eine Story Daten voraus, die niemand anlegt.
5. **Vier undefinierte Kern-Grenzen:** DQ-"kritisch" (1.4), 1X2-Datenbasis-Schwelle und Kalibrierungs-Nachweis (5.1), Pre-Flight-Eignungskriterien (8.1). Ohne sie sind die Kernversprechen der Stories nicht abnehmbar.
6. **Ledger-Schlüssel für Spieler-Forecasts (7.2):** kollidiert mit AR-9/AD-5, betrifft epics.md UND Architecture Spine.
7. **Restatement-Verwässerung reparieren:** Die 5 prioritären Coverage-Lücken (FR-33 Umfeld-Teilscore-Semantik, FR-24 Rollen-Merkmale im Profil, FR-15 benannte Baselines, FR-13 Konfidenz-Einordnung, FR-34 dokumentierte Leihe-Heuristik) direkt in den betroffenen Story-ACs fixen, nicht nur im FR-Restatement.

### Recommended Next Steps

1. **PO-Entscheidungen treffen (30 Min):** FR-35-Mechanik, Epic-8-Timebox-Schutz, Umgang mit dem Beispiel-Snapshot-Lizenz-Konflikt.
2. **epics.md nacharbeiten (der Großteil):** die 18 Major-Fixes und 5 prioritären Coverage-Fixes als AC-Ergänzungen einarbeiten, dabei die Empfehlungen aus diesem Report als Vorlage nutzen. Die 42 Minors bei Gelegenheit, viele davon sind Einzeiler (Parameter nach domain.yaml verorten, Randfall-AC ergänzen).
3. **Architecture Spine punktuell ergänzen (3 Stellen):** FR-34 explizit in AD-5-Ausnahme 1 aufnehmen, Ledger-Schlüssel für Spieler-Forecasts definieren, Spielstatus-Ableitung (anstehend/live/beendet + Spielminute) verorten. Optional: status.json um ein Fehlergrund-Feld, Absenz-Semantik unterhalb der Panel-Ebene, CV-Cancel-Granularität.
4. **Story 1.1 und 6.3 teilen** (oder bewusst als Marathon-Stories akzeptieren und je einen abnahmefähigen Kern markieren).
5. **Danach direkt starten:** Sprint-Planning (`Sprint-Planning`) und Story-Erstellung. Eine erneute Voll-Prüfung ist nicht nötig, die Fixes sind lokal und die Struktur steht.

### Final Note

Diese Prüfung fand **0 Critical, 18 Major und 42 Minor Story-Befunde, 11 partielle FR-Abdeckungen (5 prioritär), 10 Alignment-Warnings und 1 offene Produkt-Entscheidung** über 6 Prüfkategorien (Dokumente, PRD-Extraktion, FR-Coverage, UX/Architektur-Alignment, Epic-Qualität, Gesamtbewertung), verifiziert durch 22 unabhängige adversariale Prüf-Agenten in drei Workflow-Läufen. Die Befunde können zur Verbesserung der Artefakte genutzt werden, ein Start as-is ist möglich, verlagert die offenen Entscheidungen aber in die Dev-Sessions, wo sie teurer sind.

**Assessor:** Implementation-Readiness-Workflow (Werkzeug), ausgeführt von Werkzeug für Robinreiche
**Datum:** 2026-07-11
