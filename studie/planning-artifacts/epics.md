---
stepsCompleted: ['step-01-validate-prerequisites', 'step-02-design-epics', 'step-03-create-stories', 'step-04-final-validation']
reworkRound: 2
reworkSource: studie/planning-artifacts/implementation-readiness-report-2026-07-11.md
courseCorrection: studie/planning-artifacts/sprint-change-proposal-2026-07-15.md
updated: 2026-07-15
planningPreference: "So wenige Epics und Stories wie möglich: verwandte FRs bündeln, grob schneiden, keine feingranulare Auffächerung."
executionOrder:
  - [epic-1]
  - [epic-2]
  - [epic-10]
  - [epic-8]
  - [epic-5]
  - [story-9.1]
  - [epic-3]
  - [epic-4]
  - [epic-6, story-7.1, story-7.2]
  - [story-7.3, story-7.4]
  - [story-9.2, story-9.3]
inputDocuments:
  - studie/planning-artifacts/sprint-change-proposal-2026-07-15.md
  - studie/planning-artifacts/implementation-readiness-report-2026-07-11.md
  - studie/planning-artifacts/prds/prd-wbs_final_project-2026-07-10/prd.md
  - studie/planning-artifacts/prds/prd-wbs_final_project-2026-07-10/addendum.md
  - studie/planning-artifacts/architecture/architecture-wbs_final_project-2026-07-10/ARCHITECTURE-SPINE.md
  - studie/planning-artifacts/ux-designs/ux-wbs_final_project-2026-07-10/DESIGN.md
  - studie/planning-artifacts/ux-designs/ux-wbs_final_project-2026-07-10/EXPERIENCE.md
  - studie/planning-artifacts/briefs/brief-wbs_final_project-2026-07-10/brief.md
  - studie/planning-artifacts/briefs/brief-wbs_final_project-2026-07-10/addendum.md
  - docs/daten-katalog.md
  - docs/datenquellen-recherche.md
  - docs/datengrundlage-und-rechtslage.md
---

# wbs_final_project (Goalgebra) - Epic Breakdown

## Overview

Dieses Dokument zerlegt Goalgebra als Forecast-first Football-Intelligence-Plattform in umsetzbare Epics und Stories. Die Kurskorrekturen vom 2026-07-15 und 2026-07-19 sind bindend: Goalgebra Vision ist der zuerst umzusetzende, vollständige und verpflichtende Praktikumsstrang, Goalgebra Forecast folgt nachrangig, Goalgebra Scout danach. Technische `squadvector_*`-Verträge bleiben stabil.

**Verbindliche Ausführungsreihenfolge:** Epics 1 → 2 → 10 (**done**) → Epic 8 → Epic 5 → Story 9.1 → Epic 3 → Epic 4 → Stufe [Epic 6, Story 7.1, Story 7.2] → Stories 7.3/7.4 → Stories 9.2/9.3. Verbindlich ist der Abschluss von Epic 8 (Gate B); alle nachfolgenden Einträge sind nachrangiger Ausbau. Einträge derselben Stufe sind voneinander unabhängig und dürfen in beliebiger Reihenfolge umgesetzt werden. Das Frontmatter-Feld `executionOrder` ist die maschinenlesbare Quelle; numerische Epic-Reihenfolge ist kein Prioritätssignal.

## Requirements Inventory

### Functional Requirements

FR-1: Tagesliste: alle Spiele eines gewählten Datums über die abgedeckten Wettbewerbe, gruppiert nach Wettbewerb mit Liga-Header, Top-Ligen zuerst. Je Zeile Anstoßzeit bzw. Spielminute/Status, beide Teams, Ergebnis (falls begonnen oder beendet). Datum ohne Spiele zeigt erklärenden Leerzustand, keinen Fehler.

FR-2: Datums-Navigation (vor/zurück, Kalender) und Status-Filter (alle, live, beendet, anstehend). Default ist heute. Live-Status ergibt sich aus dem letzten Refresh, snapshot-basiert mit sichtbarem Datenstand, kein Live-Polling. Ohne aktuellen Refresh werden Spiele des laufenden Tages gemäß Datenstand als anstehend oder beendet gezeigt, nie fälschlich als live.

FR-3: Vorhersage-Badge an anstehenden Spielen abgedeckter Wettbewerbe (1X2-Tendenz). Spiele ohne Vorhersage zeigen kein Badge und keinen Fehler.

FR-4: Klick auf eine Spielzeile öffnet die korrekte Spieldetailseite.

FR-5: Spielkopf mit Teams, Ergebnis bzw. Anstoßzeit, Wettbewerb, Spieltag, Datum, Stadion und Wetter zum Anpfiff (Temperatur, Niederschlag, Wind, nur bei geocodiertem Stadion, sonst ausgeblendet).

FR-6: Event-Timeline mit Toren (Schütze, Vorlage), Karten und Wechseln in korrekter Minutenreihenfolge inklusive Nachspielzeit (45+2), Spielernamen verlinken aufs Profil.

FR-7: Match-Statistiken als Balken-Gegenüberstellung (Ballbesitz, Schüsse, Schüsse aufs Tor, Ecken, Fouls, xG wo verfügbar) mit Perioden-Filter (gesamt, 1. Halbzeit, 2. Halbzeit) wo die Datenlage es hergibt, fehlende Kategorien werden weggelassen statt mit 0 gefüllt.

FR-8: Momentum-Graph über die Spielzeit mit Tor-, Elfmeter- und Karten-Markern. Primärquelle ist das Quell-Momentum (Sofascore-graph) je gemapptem Spiel, unverändert übernommen und als Quelle ausgewiesen. Ein echtes eigenes Momentum bräuchte Ballbesitz und Ballposition je Sekunde, diese Daten exponiert keine erschlossene Quelle. Für Spiele ohne Quell-Graph rendert als gekennzeichneter Fallback ein eigenes Gefahren-Momentum auf Schuss-Basis (kausaler Impuls je Schuss mit exponentiellem Nachhall, xG-gewichtet wo die Saison xG trägt, sonst rein zeitpunktbasiert). Tore, Karten und Wechsel sind Marker auf der Zeitachse, nie Impulse in der Kurve. Die Wahl der Datenbasis fällt im Build (AD-5), die tatsächlich genutzte Quelle steht je Reihe und als Klartext am Graph ("Datenbasis: Quell-Momentum", "Datenbasis: Schüsse mit xG" oder "Datenbasis: Schusszeitpunkte, keine xG-Abdeckung in dieser Saison"). Ohne jede Momentum-Datenbasis wird die Sektion ausgeblendet, nie leer und nie mit Nullen gerendert. Die alte Event-Formel (Tor, Karte, Wechsel) entfällt ersatzlos.

FR-9: Aufstellungen als Spielfeld-Grafik mit Formation, Startelf, Bank und Wechseln. Vor Anpfiff voraussichtliche Aufstellung als gekennzeichnete Prognose mit Konfidenz und historischer Trefferquote je Team, nach Spielende Abgleich prognostiziert vs. real mit der Messgröße, wie viele der elf prognostizierten Starter real in der Startelf standen.

FR-10: SV-Match-Rating je Aufstellungs-Spieler, beste Spieler hervorgehoben, Spieler verlinken aufs Profil. Kurzeinsätze unter der Minuten-Schwelle als "zu kurz für Rating" gekennzeichnet.

FR-11: H2H (mindestens die letzten 5 Duelle, soweit vorhanden) und aktuelle Form beider Teams (letzte 5 Spiele).

FR-12: Vorhersage-Panel im Spieldetail bei anstehenden Spielen (1X2, vorhergesagtes Ergebnis, Empfehlung, Begründung), nach Abpfiff Rückblick Vorhersage vs. Ergebnis mit Treffer-Kennzeichnung.

FR-13: Kalibrierte 1X2-Wahrscheinlichkeiten (Summe 100 % ±1 Punkt), vorhergesagtes Ergebnis und Empfehlung zueinander konsistent: die Empfehlung ist der Ausgang mit der höchsten Wahrscheinlichkeit samt Konfidenz-Einordnung und das vorhergesagte Ergebnis widerspricht der Tendenz nicht. Jede Empfehlung mit sichtbarem Hinweis "Analyse-Demonstration, keine Wettberatung".

FR-14: Vorhersage-Begründung je Spiel: mindestens die 3 einflussreichsten Faktoren mit Richtung. Jeder angezeigte Faktor stammt nachweislich aus dem verwendeten Modell beziehungsweise seinem Feature-Beitrag; keine dekorativen Begründungstexte.

FR-15: Backtest- und Kalibrierungs-Report: Brier Score und Log Loss auf fixiertem temporalem Holdout, Vergleich gegen Heimvorteil und Elo-only auf identischen Zeiträumen sowie gegen den Quoten-Benchmark nur auf vergleichbarer Coverage. Training, Validierung, Kalibrierung und Test sind getrennt und manifestiert; Kalibrierung sieht den Holdout nicht. Reliability/ECE, Coverage, Ausschlüsse und Kalibrierungsdiagramm sind sichtbar. Laufende Treffer-Statistik bleibt vom historischen Backtest getrennt.

FR-16: Forecast-Übersicht als Standardroute: alle anstehenden Spiele mit Anstoß, Teams, 1X2-Prozenten, Empfehlung, vorhergesagtem Ergebnis, Konfidenz, Freeze-Status, Coverage und Wetter. Gruppierung, Sortierung und Wettbewerbsfilter bleiben erhalten. Spiele ohne Vorhersage zeigen einen typisierten Coverage-Grund; nach Abpfiff erscheint der Ergebnisrückblick.

FR-17: Spieler-Suche nach Name, diakritik-tolerant, mit Filtern (Positionsgruppe, Rolle, Liga, Alter, Marktwert-Spanne, Vertragsende) und sortierbarer Ergebnisliste (Name, Alter, Position, Verein, Marktwert, SV-Saisonrating).

FR-18: Profilkopf mit Bio und Soft-Facts (Name, Spielerfoto, Verein, Positionsgruppe/Rolle, Geburtsdatum/Alter, Größe, Fuß, Nationalitäten, Vertragsende, Marktwert, abgeleitete Sprachen als gekennzeichnete Heuristik mit einsehbarer Herleitung über Nationalität und Karrierestationen). Das Spielerfoto wird per Hotlink aus der Statistik-Quelle im Browser geladen und nie ins Repo, in den Snapshot oder unter `seed/` kopiert. Fehlt die Quell-ID, lädt das Bild nicht oder ist die App offline, greift der Initialen-Avatar als Fallback ohne Layout-Sprung. Fehlende Einzelwerte als "unbekannt", das Profil bricht nicht.

FR-19: Marktwert-Historie als Chart über die Karriere mit Stichtagsdatum je Datenpunkt und Transfer-Markern mit Ablöse.

FR-20: Saison-Statistiken je Wettbewerb/Saison (wählbar) und Match-Log (Minuten, Kernstatistiken, SV-Match-Rating, verlinkt auf Spieldetail). Statistik-Tiefe variiert je Liga-Datenlage, fehlende Felder gekennzeichnet.

FR-21: Saison-Heatmap und Shotmap (Position, xG, Ergebnis je Schuss) auf Spielfeld-Grafik, Saison wählbar. Fallback: eigene Dichte-Berechnung aus Roh-Events als Tiefen-Pfad für Fokus-Spieler. Heatmap-Endpoint wird in der Inventur früh verprobt. Unterhalb Big-5 ist die Lücken-Kennzeichnung Normalfall.

FR-22: Transferhistorie (Datum, Vereine, Ablöse, Leihe-Kennzeichnung soweit ableitbar), Ablöse dreiwertig: Betrag, ablösefrei, unbekannt.

FR-23: SV-Rating-Verlauf als Zeitreihe (je Spiel und gleitender Schnitt) über Saison bzw. Karriere, konsistent mit den Match-Ratings des Match-Logs.

FR-24: Rollen-Clustering: jede Spieler-Saison mit ausreichenden Minuten erhält Positionsgruppe und Rolle mit sprechendem deutschen Namen, Kurzbeschreibung und Konfidenz. Je Positionsgruppe existieren mindestens 2 datengetrieben bestimmte Rollen. Die Rollen-Zuordnung ist im Profil einsehbar inklusive der Merkmale, die sie treiben. Unter der Schwelle nur Positionsgruppe. Rollen-Granularität degradiert dokumentiert bei dünner Feature-Basis.

FR-25: Similar-Player-Liste: Top-N innerhalb der Positionsgruppe (optional Rolle), jeder angezeigte Treffer mit Ähnlichkeits-Score und mindestens 3 tragenden Merkmalen, Filter (Liga, Alter, Marktwert, Vertragsende). Kein Ergebnis aus fremder Positionsgruppe. Bekannte Plausibilitätspaare (als Validierungsliste im Modell-Report) erscheinen wechselseitig in Top-N.

FR-26: Radar/Pizza-Chart mit Perzentilen gegen den wählbaren Positionspool (Liga plus Saison), Metrik-Auswahl positionsgruppen-spezifisch.

FR-27: Spieler-Vergleich für 2 bis 3 Spieler: Radar-Overlay, Statistik-Gegenüberstellung, Heatmaps nebeneinander, Soft-Facts-Zeile. Vergleich über Positionsgruppen hinweg nur nach expliziter Bestätigung mit Warnhinweis.

FR-28: SV-Match-Rating auf Skala 1 bis 10 je Positionsgruppe (ab 20 Einsatzminuten), Ratingverteilung je Positionsgruppe und Saison (mindestens Mittel und Streuung) im Modell-Report.

FR-29: Minutengewichtetes Saison-Rating je Spieler, Wettbewerb und Saison, unter Mindest-Einsatzzeit als "Stichprobe zu klein" gekennzeichnet.

FR-30: Rating-Validierungs-Report: Spearman-Korrelation gegen mindestens ein professionelles Referenz-Rating, je Positionsgruppe mit Korrelationswerten, Stichprobengrößen und Testzeitraum.

FR-31: Rating-Erklärbarkeit: je Match-Rating mindestens die Top-3 positiven und negativen Beitragsfaktoren mit Richtung und Größenordnung.

FR-32: Vereinsprofil (Spielstil-Dimensionen, Liga, Budgetrahmen, Positionsbedarf) anleg-, editier- und löschbar, mehrere Profile, lokal persistent über Neustarts. Auto-Vorschlag aus Teamdaten gekennzeichnet und editierbar, nur bei ausreichender Abdeckung.

FR-33: Fit-Score je Spieler und Vereinsprofil mit Teilscores (sportlich: Rolle und Leistungsniveau, stilistisch: Spielstil-Abgleich, Umfeld: Liga-Sprung und Ausland/Sprachraum), dokumentierter Gewichtung und Klartext-Erklärung der stärksten Passungs- und Risiko-Faktoren.

FR-34: Transfererfolgs-Prognose je Spieler-Vereins-Kombination (Zielmaß Einsatzminuten-Anteil der Folgesaison) als Spanne/Verteilung mit Unsicherheitsband, trainiert auf historischen Transfers mit temporalem Split. Prognosegüte auf Held-out-Transferjahrgängen gegen naive Baseline im Report. Ablösefrei und unbekannt getrennt (NULL ist nicht 0). Leihen werden über eine dokumentierte Heuristik erkannt (Hin- und Rücktransfer-Muster, die Quelldaten führen kein Leihe-Flag), deren Präzision gemessen und ausgewiesen ist.

FR-35: Kandidatenliste je Vereinsprofil: manuell kuratiert, Spieler werden aus dem Spielerprofil heraus aufgenommen, lokal gespeichert und über Neustarts persistent. Kein systemgeneriertes Ranking, keine Fit-Score-Sortierung, keine Verfügbarkeits-Heuristik, Default-Reihenfolge ist der Aufnahme-Zeitpunkt (PO-Entscheid 2026-07-11, ersetzt die frühere Fassung Fit-Score mal Verfügbarkeits-Heuristik). Filter nach den Profil-Eingaben (Positionsbedarf, Budget) sind optional, Default ist die volle Liste, ein Eintrag mit NULL-Feld fällt nie stumm aus der Treffermenge (typisierte Feld-Absenz). Der Fit-Score je Kandidat (FR-33) darf angezeigt werden, sofern das Profil die nötigen Angaben enthält.

FR-36: Nächstes-Spiel-Forecast: erwartetes SV-Rating als Intervall und Torbeteiligungs-Wahrscheinlichkeit mit Kontext (Gegnerstärke, Heim/Auswärts, Form), immer mit Unsicherheitsintervall und Label "experimentell", Güte gegen Baseline (Saisonmittel) im Report.

FR-37: Quellengebundener Feed je Spieler aus offiziellen Feeds oder ausdrücklich lizenzierten Schnittstellen. Transfermarkt wird ausschließlich über den offiziellen RSS-Feed angebunden; automatisierter Abruf von Spieler- und Artikelseiten ist verboten. Persistiert werden Feed-ID, Titel, Teaser, Quelle, Zeitstempel und Originallink, nie Volltexte oder Bilder.

FR-38: Quellengebundene Ereignisse der Kategorien Verfügbarkeit, Disziplin, berichtetes Trainingsverhalten, zugeschriebenes Führungs-/Teamverhalten, Transfer und Sonstiges mit Quelle, Datum, Zeitraum, Konfidenz und Status (bestätigt, berichtet, unbestätigt, widersprochen). Dauerhafte Charakter-, Professionalitäts-, Reputations-, Persönlichkeits- oder medizinische Profile und Scores sind verboten. Kein Einfluss auf 1X2, Rating, Similar Player, Fit, Transfer-/Spielerforecast oder Kandidatenliste; nur grobe separat bestätigte Verfügbarkeit darf die Aufstellungsprognose speisen.

FR-39: Feed-Sammlung je Refresh-Lauf, lokal persistiert und dedupliziert, Spieler-Zuordnung über Gazetteer-Abgleich. Optionale KI-Zusammenfassungen trennen belegte Information, Attribution und Widersprüche, persistieren Modell-/Prompt-/Quellitem-Provenienz und verwerfen unbelegte Claims; Template oder keine Zusammenfassung ist der Fallback. UI-Hinweis: „Berichteter Kontext – keine Charakterdiagnose und keine sportliche Bewertung.“

FR-40: Video-Upload mit dokumentierten Aufnahme-Anforderungen (erhöhte, feste Kamera an der Mittellinie, Weitwinkel, Vollfeld) und Grenzen (Format, Größe, Länge). Verstöße blockieren mit verständlicher Meldung, erkennbar ungeeigneter Winkel erzeugt Warnung mit Fortfahren-Option, nie einen stillen Fehllauf.

FR-41: Asynchrone CV-Analyse-Pipeline (Objekterkennung, Team-Zuordnung über Trikotfarbe, Spieler-Tracking, Ball-Tracking, Feldkalibrierung, Kamerabewegungs-Kompensation) mit sichtbarer Phase, Fortschritt und Abbruch-Möglichkeit. Ergebnisse persistiert und nach Neustart aufrufbar.

FR-42: CV-Ergebnisansicht: Distanz, Durchschnitts- und Spitzengeschwindigkeit, Sprints je Spieler, Ballbesitz je Team, erkannte Pässe und Schüsse (als heuristisch gekennzeichnet), 2D-Feld-Replay und Heatmaps je Spieler/Team.

FR-43: Qualitäts-Kennzeichnung (Track-Abdeckung, Kalibrierungsgüte) und manuelle Team-Korrektur je Spieler, betroffene Statistiken (Ballbesitz, Team-Aggregate) rechnen nachvollziehbar neu.

FR-44: Daten-Inventur: alle Quellen einzeln ausführbar, Inventur-Lauf erzeugt einsehbaren Coverage-Report, der ausweist, welche Felder je Quelle, Liga und Saison real ankamen (Ligen, Saisons, Zeilen, Füllgrade der Kernfelder). Endgültige Feld- und Quellenauswahl je Feature fällt auf Report-Basis.

FR-45: Snapshot-Verwaltung: App arbeitet vollständig aus versioniertem lokalem Snapshot, startet und funktioniert offline, Datenstand (Stichtag je Quelle) in der App sichtbar. Scraping und App-Betrieb entkoppelt.

FR-46: ID-Mapping quellenübergreifend: Mapping-Ressourcen zuerst, Fuzzy-Matching (Name, Geburtsdatum, Verein) als konservativer Fallback, unsichere Fälle in bedienbarer Prüf-Queue (bestätigen, ablehnen, manuell zuordnen). Mapping-Report mit Match-Rate sowie Auto-, Manuell- und Unmatched-Anteilen je Quellenpaar und dokumentierter Stichproben-Prüfung der Auto-Matches mit Fehlmatch-Quote.

FR-47: Nutzergesteuerter, inkrementeller Refresh (aktuelle Spieltage, Vorhersagen und erlaubte Feeds) unter Einhaltung aller Rate Limits und Source-Registry-Verträge. Protokoll je Quelle, kein Re-Scraping vorhandener Spiele, Quell-Ausfall degradiert nur betroffene Panels statt den Lauf abzubrechen.

FR-48: Automatisierte Datenqualitäts-Checks je Snapshot-Erstellung (Duplikate, Minuten-Summen je Saison, NULL-Semantik, Ausreißer) mit Befundbericht, kritische Befunde blockieren die Snapshot-Freigabe.

FR-49: Zweistufiger Quickstart: nach Epic 5 ein frühes Forecast-MVP-Review-Paket mit reproduzierbarem Start, Forecast-Startseite und Modellreport; nach allen Pflichtgates eine README-Endfassung mit Beispiel-Snapshot und gemessenem Gesamt-Quickstart unter 15 Minuten.

FR-50: Finales Demo-Video der Kern-Flows mit Goalgebra Forecast, Goalgebra Vision und ausgewählten Goalgebra-Scout-Flows, im README verlinkt. Länge wenige Minuten (PRD-Richtwert). NEUFASSUNG 2026-07-30: Machbarkeitsbericht plus Demo-Video mit zwei Venues nebeneinander, ein gutes und das Nacht-Venue 117092, derselbe Code und sichtbar unterschiedliche Güte.

FR-51: Video-Wiedergabe der Analyse im Dashboard, ausgeliefert über `/api/*` (AR-12), mit Sprüngen in der Zeitachse und ohne Autostart. Fehlende Datei und unbekannte Analyse-ID antworten 404 und nie 500 (AR-7). Das Video erscheint auch während des laufenden Trackings.

FR-52: Overlay über der Video-Wiedergabe: Fußpunkt-Markierung je erkannter Person, Team zweikanalig (UX-DR13), Statusleiste mit erkannten gegen erwartete Personen je Frame. Lücken innerhalb eines Fragments werden bis zu einem konfigurierten Fenster überbrückt und sind als überbrückt erkennbar. Keine Trikotnummer (AR-5), keine km/h und keine Meter je Spieler.

### NonFunctional Requirements

NFR-1: Lokal-first: alle Funktionen laufen vollständig auf einem Entwickler-Rechner (WSL2) ohne Cloud-Abhängigkeiten, Internet nur für Scraping/Refresh.

NFR-2: Scraping-Disziplin: Rate Limits strikt einhalten (FBref max. 8,5 Requests/Minute via 7s-Delay, eigene Drossel um 1 Request/Sekunde für ungedrosselte Reader, keine Parallelisierung innerhalb einer Quelle), historische Daten genau einmal scrapen und cachen.

NFR-3: Degradation statt Ausfall: Ausfall einer fragilen Quelle (Sofascore, WhoScored, SoFIFA) degradiert einzelne Panels mit erklärender Kennzeichnung, niemals ganze Seiten oder Läufe.

NFR-4: Reproduzierbarkeit: dokumentierte Umgebung, versionierte Snapshots, feste Seeds, temporale Train/Test-Splits.

NFR-5: Transparenz: jedes ML-Ergebnis trägt Unsicherheit und Erklärung, jeder Screen zeigt bei Bedarf den Datenstand, Modell-Reports sind Teil des Produkts.

NFR-6: Performance: Kernansichten (Forecast-Übersicht, Spielübersicht, Spieldetail, Profil) laden aus dem lokalen Snapshot in unter 2 Sekunden (PRD-Richtwert, CV-Analyse ausgenommen).

NFR-7: Lizenz-Compliance und Quellen-Disziplin: StatsBomb-Attribution, keine kommerzielle Nutzung, keine News-Volltexte oder -Bilder. Zugriffe auf ToS-Graubereichs-Quellen (Sofascore, WhoScored) laufen cache-first, sequenziell und budgetiert. Spieler-News verwenden nur offizielle Feeds oder lizenzierte Schnittstellen; Transfermarkt ist RSS-only und `article_fetch_allowed: false`. Source Registry, tatsächlicher Verbrauch und Stopps bei 403/429 werden manifestiert. Gesundheitsbezogene Felder aus Quell-Payloads werden beim Cache-Write verworfen und nie persistiert.

### Additional Requirements

Aus dem Architecture Spine (AD-1 bis AD-12, Conventions, Stack, Structural Seed):

- AR-1 (Projekt-Setup, betrifft Epic 1 Story 1): Kein externer Starter. Greenfield gemäß Structural Seed: uv-Workspace mit Members `core`, `pipeline`, `api`, dazu `web` (Next.js 16, App Router, Tailwind 4 CSS-first, shadcn CLI v4, TanStack Query 5), `configs/` und `data/` via `DATA_DIR` auf ext4 im WSL-Home (nie /mnt/c). Stack-Versionen laut Spine sind bindend. Zwei Dev-Prozesse (uvicorn :8000, next dev :3000) über ein Start-Script.
- AR-2 (AD-1): Strikte Drei-Stationen-Trennung Pipeline → Snapshot → Serving. Pipeline ist eigenständige CLI, FastAPI liest nur aktiven Snapshot plus Nutzer-Store, importiert keinen Pipeline-Code im Request-Pfad, Frontend spricht nur die API. Kein On-Demand-Scraping in Requests.
- AR-3 (AD-2): Snapshot als Verzeichnis mit DuckDB, `models/` und `manifest.json` (Stichtage, DQ, Coverage, Schema-Version, globaler Snapshot-Stichtag UTC als einzige Uhr). Builds in Staging, Aktivierung atomar durch die Pipeline nach bestandenem DQ-Gate, `active.json` hat genau einen Schreiber. Schema-Versions-Kontrakt in `core`, Mismatch verweigert definiert. Schema-Namensräume `core`/`stats`/`ml`/`meta`.
- AR-4 (AD-2/AD-14): `data/raw/` ist versionierter Primärbestand. Der Feed-Bestand ist append-only, dedupliziert und auf Feed-ID, Titel, Teaser, Quelle, Zeitstempel und Originallink begrenzt; Volltexte und Bilder sind verboten. Der Beispiel-Snapshot ist ein regulärer Voll-Build, `example.json` markiert die Version analog `active.json`; Repo-Kopien unter `seed/` bleiben reine Bootstrap-/Sicherungsartefakte.
- AR-5 (AD-3): Kanonische IDs sind Transfermarkt-IDs (player_id, club_id, game_id), stabil über Rebuilds, in URLs verwendbar. Wettbewerbe über kuratierte Codes, Saisons als Startjahr-Integer. Unmappbares bleibt unmatched. CV-Tracks anonym ohne Spieler-ID.
- AR-6 (AD-4): Ein Nutzer-Store `data/app.db` (SQLite), einziger Schreiber ist die API: Vereinsprofile, Kandidatenlisten, Prüf-Queue-Entscheidungen (append-only mit rebuild-stabilem Schlüssel und Audit-Trail), CV-Job-Metadaten und Korrekturen. Frontend-localStorage nur für Präsentation (Theme, Vergleichs-Tray). Pipeline liest den Nutzer-Store read-only als Rückkanal (Mapping-Entscheidungen überstimmen die reep-Mapping-Ressource und das Fuzzy-Matching). Schema samt Migrationskette in `core`, nur die API migriert. Prüf-Queue/Mapping-Report als Overlay Snapshot plus Nutzer-Store ("greift ab nächstem Build").
- AR-7 (AD-4): CV-Großartefakte als Dateien unter `data/cv/<analyse-id>/`, Metadaten im Nutzer-Store, Lebenszyklus gehört der API (Zeile vor Job-Start, Löschen Zeile zuerst, fehlende Dateien rendern als typisierte Absenz, nie 500).
- AR-8 (AD-5): ML-Serving batch als Default: Ratings, Rollen, Similar-Top-50, Perzentile, 1X2, Aufstellungs-Prognosen, Spieler-Forecasts, Momentum und Suchindex sind vorberechnete `ml`-/Snapshot-Artefakte. Genau zwei On-Demand-Ausnahmen, weil Nutzer-Input in der Rechnung steckt: (1) Fit-Score (FR-33) und Transfererfolgs-Prognose (FR-34) gegen Vereinsprofile, der FR-34-Güte-Report bleibt Batch, (2) CV-Re-Aggregation. Die Kandidatenliste (FR-35) ist keine dritte Ausnahme und kein Modell, sondern eine Nutzer-Store-Query (AR-6): Default-Reihenfolge Aufnahme-Zeitpunkt, Filter nach den Profil-Eingaben (Positionsbedarf, Budget) als optionale API-Query-Parameter mit der vollen Liste als Default, ein NULL-Feld fällt nie stumm aus der Treffermenge (typisierte Feld-Absenz, AR-11). Auch der Spielstatus ist vorberechnet, kein Uhrzeit-Produkt: die Pipeline rechnet je Spiel ein core-definiertes Status-Enum (anstehend/live/beendet) samt Spielminute als Minuten-Tupel datenstand-first vor: beendet bei vorliegendem Endstand (inklusive Verlängerung und Elfmeterschießen), live nur bei ingestierten In-Spiel-Daten ohne End- oder Sonderstatus, sonst anstehend, auch wenn der Anpfiff vor dem Stichtag liegt. Die geplante Anstoßzeit allein heißt nie begonnen, Sonderausgänge (Abbruch, Annullierung, Verlegung) sind nie live, das Frontend leitet Status und Spielminute nie aus der Systemuhr ab. Training nur in der Pipeline.
- AR-9 (AD-5): Append-only Prognose-Ledger unter `data/predictions/`, geschrieben nur vom Build-Freeze-Schritt, mit eigenem Namespace je Prognose-Typ: `data/predictions/1x2/` und `data/predictions/lineup/` geschlüsselt (game_id, model_version, snapshot_id), `data/predictions/player/` für Spieler-Forecasts geschlüsselt (game_id, player_id, model_version, snapshot_id), jeweils vor Anpfiff geschrieben, nie verändert. Leser lesen je Namespace, nie rekursiv über den Ledger-Root. Kanonische Zeile je Prognose-Typ und Schlüssel (je Spiel für 1X2 und Aufstellung, je Spiel-Spieler-Paar für den Spieler-Forecast) als vorberechnete Sicht, die Badge, Panel, Tabelle und Backtest identisch lesen. Treffer-Ableitung rechnet die Pipeline, nie das Frontend.
- AR-10 (AD-6): Jobs (Refresh, Vision) als detachte Subprozesse mit `data/jobs/<id>/status.json` plus Klartext-Log. API liest nur, re-discovert nach Neustart, markiert verwaiste Jobs; Fortschritt per Kurz-Polling, Abbruch kooperativ mit Haltepunkten in langen Phasen. Snapshot-/Refresh-Jobs nutzen `.snapshot.lock`, Goalgebra Vision nutzt `.vision.lock`; je Domäne Single-Flight, Vision blockiert keinen Forecast-Refresh. Voll-Lauf erst nach bestandenem oder bestätigtem Preflight.
- AR-11 (AD-7): OpenAPI ist Vertragsquelle: Pydantic-Modelle je Response, statischer Schema-Export committed im Repo, ein Befehl regeneriert Schema und TypeScript-Typen, Web-Build bricht bei Drift. Absenz zweistufig: `data` oder `absence`-Objekt mit festem Enum (`not_covered`, `below_threshold`, `source_failed`, `no_prediction`) plus deutschem Erklärtext; `null` heißt unbekannt, nie 0; mehrwertige Felder als explizite Unions (Ablöse: amount | free | unknown). Register-IDs liefern 200 mit Absenz, unbekannte IDs 404 problem+json. Jede Response trägt `meta` mit snapshot_id und Datenstand. Charts liefern Rohreihen, nie Bilder. Fachliche Texte deutsch aus dem Backend, Formatierung nur im Frontend.
- AR-12 (AD-8): Frontend-Datenfluss: ausschließlich TanStack-Query-Hooks gegen generierte Typen, Server Components nur statische Shells, `/api/*`-Rewrite auf FastAPI (ein Origin, kein CORS). Query-Key-Taxonomie nach Snapshot-/Nutzer-Store-/Hybrid-Ressourcen, globale Invalidierung bei snapshot_id-Wechsel. Keine Laufzeit-Requests außer `/api/*`, alle Assets im Repo gebündelt (offline-fähig). Einzige benannte Ausnahme sind Vereinswappen und Spielerfotos als Hotlink auf die Quell-CDN, ohne Proxy und ohne Download: sie sind rein dekorativ, tragen keine Information, die nicht auch als Text dasteht, und degradieren offline auf Wappen- bzw. Initialen-Platzhalter, ohne das Layout zu bewegen. Die URL-Templates stehen in `configs/domain.yaml` (AR-13), das Feature ist per Config abschaltbar.
- AR-13 (AD-9): Eine Quelle für Taxonomien und Schwellen: 8 Positionsgruppen als kanonisches Enum, alle justierbaren Schwellen (Rating-Minuten, Fuzzy-Schwellen, Rundung, Konfidenz) genau einmal in `configs/domain.yaml`, fließen als `meta.parameters` in Snapshot und API. Kein Hardcoding. Pool-Definitionen (Liga × Saison × Positionsgruppe) sind dieselbe Quelle für Rating, Rollen, Similar und Radar. Spielstil-Dimensionen ebenfalls dort (Liste deferred).
- AR-14 (AD-10): Kanonisches Pitch-Koordinatensystem 105 × 68 Meter, Ursprung unten links, match-absolut, Angriffsrichtung als eigenes Feld. Quell-Konvertierung nur beim Ingest. CV-Homographie liefert denselben Frame.
- AR-15 (AD-11): Feature-Lineage: Modell-Features nur aus definierten Feature-Views. Berichteter Spielerkontext ist in 1X2, SV-Rating, Similar Player, Fit, Transfer-/Spielerforecast und Kandidatenliste nicht referenzierbar; nur grobe separat bestätigte Verfügbarkeit darf die Aufstellungsprognose anreichern. Herkunft je `stats`-Zeile, `model_version` plus Feature-Set-Referenz je `ml`-Artefakt. xG-Quellen nie innerhalb eines Features mischen. Modell-Artefakte referenzieren Trainingsdaten samt Lizenz. Für selbst nachtrainierte Gewichte tritt an die Stelle einer fremden Datensatz-Lizenz ein Herkunfts-Eintrag mit vier Pflichtfeldern: Basismodell samt Version und Lizenz, Herkunft des Trainingsmaterials (bei Nutzer-eigenem Material die Analyse-IDs oder Datei-Hashes), Erzeugungsverfahren der Labels (bei Pseudo-Labels das Verfahren samt Filterkriterien und Schwellen aus configs/) und die Angabe, welche fremden annotierten Datensätze eingeflossen sind, entweder der Wert `keine` oder deren Nennung samt Nutzungsbedingung (Feldname `fremde_annotationen`, Neufassung vom 2026-07-27). Ein Gewicht, dessen Trainingsdaten nur für Lehre und Machbarkeitsnachweis frei sind, trägt diese Auflage im selben Feld im Klartext und geht nicht ohne vorher erworbene Lizenz in eine kommerzielle Auslieferung. Ein Test bricht bei einem Gewichts-Artefakt ohne vollständigen Herkunfts-Eintrag.
- AR-16 (AD-12): Reports sind Daten: Modell-, Coverage-, Mapping- und DQ-Reports als strukturierte Snapshot-Tabellen, gerendert als reguläre App-Views über die API. Keine statischen HTML-/Notebook-Artefakte als Produkt-UI.
- AR-17 (Conventions): DB englisch snake_case, API-Pfade englisch kebab-case, Web-Routen deutsch, TS-Typen camelCase. UTC ISO-8601, Tages-Bucketing genau einmal in der API auf Europe/Berlin-Basis, Event-Minute als Tupel (Periode, Minute, Zusatzminute). HTTP-Fehler als RFC-9457 problem+json. Beim Ingest wird jeder Wert außerhalb der Quell-Coverage zu NULL, nie zu 0. Ein im Quell-Payload fehlender Schlüssel ist nur dann NULL, wenn die Quelle das Feld nicht abdeckt. Sparse-Kodierung innerhalb einer abgedeckten Quelle, in der die Abwesenheit eines Schlüssels den Wert 0 bedeutet, ist eine gemessene 0 und keine Absenz. Die Klassenzuordnung je Spalte (Ereigniszähler, Messgröße, xG-Familie) steht genau einmal in `configs/domain.yaml` und fließt als `meta.parameters` aus (AR-13).
- AR-18 (Conventions): Diakritik-Normalisierung als Suchtabelle im Snapshot-Build, nie im Frontend. pytest je Python-Member, die Repo-Kopie des Beispiel-Snapshots unter `seed/` (read-only geöffnet) als kanonische Test-Fixture, OpenAPI-Typgenerierung als Build-Schritt. Quell-Zugriff cache-first, strikt sequenziell je Quelle, Request-Budgets für Graubereichs-Quellen in `configs/`, Verbrauch protokolliert in Job-Log und Manifest.
- AR-19 (Conventions): Attribution und Redistribution: StatsBomb-Nennung auf jeder Visualisierung mit StatsBomb-Daten, Quellenangabe je Panel, Wettberatungs-Disclaimer an jeder Empfehlung. Weitergegebene Artefakte enthalten nur weitergabefähige Quellen. Feste Seeds und temporale Splits je Trainings-Lauf, soccerdata-Configs und Stadion-Geocodes versioniert in `configs/`.
- AR-20 (Betrieb): Self-hosted transfermarkt-api als lokaler Zusatzdienst nur zur Scrape-Zeit (Marktwert/Bio für 2. Bundesliga und 3. Liga), nie im Serving-Pfad. Understat-Scraping ist an die lokale Maschine gebunden.
- AR-21 (Deferred mit Wiedervorlage, planungsrelevant): Transfermarkt-game_id-Verfügbarkeit für kommende Spieltage wird in der Inventur geprüft (sonst Surrogate-Key vor der Vorhersage-Baustufe). Rollen-Taxonomie braucht Clustering-Ergebnisse. Der CV-Modell-/Tracker-Auswahlentscheid ist mit dem Gate-Lauf vom 2026-07-25 (auswahl-gate-cv-modelle-kachel-4x2.json) versioniert und geschlossen. Vor Story 8.9 wird der Nachtrainings-Gate-Entscheid aus Story 8.8 versioniert: Basismodell, Pseudo-Label-Verfahren, Precision und Recall gegen dieselbe Ground Truth, plus die Feststellung, ob der Gate-Boden (Recall 0,80, Precision 0,85) gehalten hat. Vor Story 6.1 wird die Spielstil-Taxonomie als Produkt-/Modellentscheidung eingefroren. Vor Story 3.5 werden Fokus-Spieler und Heatmap-Qualitätsvertrag eingefroren. Ein reproduzierbarer Browser-Performance-Check entsteht mit Story 5.3; CI wird erst bei vorhandenem Remote-Repository verpflichtend. **Mit Epic 10 entschieden und aus der Deferred-Liste gefallen:** (1) Die xG-Quelle ist die Sofascore-Shotmap, ein Wert je Schuss, kein Quellenmix und kein StatsBomb-xG in denselben Features. Saisons ohne xG-Abdeckung tragen NULL statt 0 und werden am Panel als solche ausgewiesen (AR-15, AR-17). (2) Die Referenz-Rating-Quelle ist das Sofascore-Spielerrating, das im selben lineups-Payload liegt wie die Feature-Zähler und deshalb keinen einzigen zusätzlichen Request kostet. Es liegt physisch getrennt in `stats.player_match_rating_ref` und ist in keiner Feature-View referenzierbar, ein Test erzwingt das. (3) Die Quellen- und Feldauswahl je Feature ist mit dem Feld-Katalog aus Epic 10 geschlossen, die Inventur (FR-44) bleibt der Nachweis, nicht mehr der offene Entscheid.
- AR-22 (AD-13): Modulgrenzen `platform → forecast|vision|scout`; nur `scout → player-forecast` ist zusätzlich erlaubt. Eigene API-, Artefakt- und Report-Namespaces, keine direkten Cross-Reads. Vision-/Scout-Ausfälle degradieren Forecast nicht. Shared Pitch-/Heatmap-/Canvas-/Chart-Primitiven liegen zentral und erzeugen keine Epic-3-Abhängigkeit für Vision.
- AR-23 (AD-14): Source Registry je Feed mit Transport, `article_fetch_allowed`, Speicherfeldern, Zusammenfassungsmodus, Retention und Rate Limits. Transfermarkt RSS-only, Seitenscraping testseitig verboten. Ereignismodell und Summary-Provenienz folgen FR-37 bis FR-39.
- AR-24 (AD-5/AD-11/AD-12): Forecast-Gate mit Feature-Cutoff, getrennten Train-/Validierungs-/Kalibrierungs-/Testmanifesten, fixiertem Holdout, Brier/Log Loss, Baselines, Reliability/ECE, Coverage und kanonischer Ledger-Zeile auf allen Oberflächen. Schlussquoten sind ausschließlich Benchmark.

Referenz-Dokumente: `docs/daten-katalog.md` ist die kanonische Quellen- und Feldreferenz (empirisch verifiziert), `docs/datenquellen-recherche.md` die Risiko-Einordnung je Quelle, `docs/datengrundlage-und-rechtslage.md` die Rechts- und CV-Grundlage. Aus ihnen entstehen keine eigenen FRs, sie binden aber die Datenpfad-Entscheidungen der Stories.

### UX Design Requirements

Aus DESIGN.md (Token, Komponenten-Optik) und EXPERIENCE.md (Verhalten, States, Accessibility). Bei Widerspruch gewinnen die Spines gegen jeden Mock.

UX-DR1: Design-Token-Implementierung: alle DESIGN.md-Token (Flächen-Leiter, Text-Stufen, Akzent, SV-Rating-Skala mit -text-Token, Status-Rollen, Heatmap-Thermik, Pitch, Typografie-Rollen, Radius-Band, Spacing-Leiter) genau einmal als Tailwind-4-`@theme`-Block, shadcn-Variablen gemappt. Zwei Themes über Token (Dark Default, Light vollwertig), kein Theme-spezifischer Komponenten-Selektor, Umschaltung via `data-theme` am html, Dark-Default per Inline-Script vor dem ersten Paint.

UX-DR2: App-Shell: persistente Sidebar mit sieben Bereichen in der Reihenfolge Vorhersagen, Spiele, Vision, Spieler, Vergleich, Vereins-Fit, Daten. `/vorhersagen` ist nach Gate A Standardroute. Vision trägt sichtbar „Goalgebra Vision · Praktikumsstrang“. Noch nicht aktive Scout-Bereiche zeigen ihren Reifegrad statt Dummywerte. Datenstand-Chip und Theme-Toggle bleiben unten, globale Suche in der Topbar.

UX-DR3: Panel-Komponente mit Gapbox-Variante: gestrichelte Border, zentrierte Erklärung ("Für diese Liga nicht verfügbar") plus Zeile "Verfügbar: …". Datenlücken rendern nie als Fehler, leere Fläche oder Nullwert.

UX-DR4: Rating-Chip getönt (Mono-Ziffer in -text-Farbe der Stufe auf 10 %-Tint mit 35 %-Border, parametrisch je Rating-Stufe, r-top abweichend) plus große Profilkopf-Variante. Kurzeinsätze zeigen das Label "zu kurz für Rating" statt Chip.

UX-DR5: 1X2-Badge: neutral mit Hairline-Border, Modell-Tipp mit Akzent-Tint plus ▸-Mono-Marker als zweitem Kanal (aria-label "Modell-Tipp: X"), Treffer mit hit-Tint plus Wortlabel "Treffer", Fehltipps neutral. "keine Vorhersage · Datenlage" als Mono-Text. Wettberatungs-Fußzeile "Analyse-Demonstration, keine Wettberatung" an jeder Empfehlung.

UX-DR6: Tag-Komponente (Mono, Uppercase): Varianten Experimentell, Heuristik, "Datentiefe: Basis", gestricheltes Tag für fehlende Werte/nicht abgedeckte Quellen. Rollen-Badge mit Akzent-Tint, sprechendem deutschen Rollennamen und Konfidenz als Mono-Zusatz.

UX-DR7: Tabellen über TanStack Table (headless): Header in label-micro, jede Zahl rechtsbündig in Mono mit tabular-nums, Hairline-Trennung, Hover auf recess. Sortierbare Spaltenköpfe als Buttons mit `aria-sort`, Sortier-Wechsel per aria-live angesagt (Eigenbau, kein shadcn-Erbe). Perzentil-Zellen mit Mono-Zahl plus Mini-Balken.

UX-DR8: Filter-Chips (rounded-full exklusiv für Filter-Chips), sofort wirksam, kombinierbar, aktiver Zustand sichtbar. Wochentabs (Tages-Chips) plus Kalender-Popover für die Datums-Navigation, Status-Filter-Chips. Perioden-Filter, Pool-Auswahl und Saison/Wettbewerb-Auswahl als dasselbe Muster.

UX-DR9: Tabs-Optik (aktiv: 1px-Akzent-Unterkante) inklusive Sticky-Anker-Subnav im Spieler-Profil mit Scrollspy, Anker-Scroll und `scroll-margin-top` in Höhe des Sticky-Stapels. Spieldetail-Tabs (Details, Statistiken, Aufstellungen, Vorhersage) mit statusabhängigen Inhalten vor/nach Anpfiff.

UX-DR10: Vergleichs-Tray: global befüllbar über "Zum Vergleich"-Buttons, 2 bis 3 Slots, voller Tray verlangt Auswahl statt stillem Ersetzen, positionsübergreifender Vergleich nur nach Bestätigungs-Dialog mit Warnhinweis, jede Änderung per aria-live angesagt, kollabiert zu Zähler-Chip, übersteht Navigation und Reload (localStorage), Leeren-Button.

UX-DR11: Chart-Schicht als eigene Komponentenbibliothek: Radar/Linien/Balken über Recharts, Heatmaps/Pitch über D3-Scales plus Canvas. Feature-Code importiert nie recharts/d3 direkt. Zentral erzwungen: Token-Theming beider Themes, Tastatur-erreichbare Tooltips (nie hover-only), aria-label mit Kernaussage plus zugängliche Datentabelle, Legende plus Datenbasis-Angabe je Chart, Datenlücken als Unterbrechung der Linie statt r-none-Punkte.

UX-DR12: Zweikanalige Chart-Encodings: Form-Chips S/U/N mit Buchstabe immer sichtbar, Shotmap (Tor gefüllt, kein Tor offen, geblockt Kreuz, xG über Markergröße, Legende), Momentum als Akzent-Tint-Fläche um die Nullachse mit Teamnamen-Labels, Serienfarben im Vergleich (accent/r-vgood/r-mid) immer mit Namens-Label, Heatmap-Thermik helligkeitsmonoton mit Verlaufs-Legende und 1px-Konturlinie der hot-Zone, Forecast-Bänder mit Median- und Baseline-Marke plus Unsicherheits-Fußnote.

UX-DR13: Spielfeld-Grafiken: pitch-Fläche mit pitch-line, Spieler-Marker als Kreise (einzige Kreis-Ausnahme) mit Rückennummer, Team-Encoding zweikanalig (Heim gefüllt accent, Auswärts offen mit Stroke, Teamnamen-Legende, nie Team-Farben), Rating-Chip am Marker in der Aufstellung. 2D-Feld-Replay: startet nie automatisch, Transportsteuerung Play/Pause plus Scrubbing, tastaturbedienbar (Leertaste, Pfeiltasten), Geschwindigkeitsstufen.

UX-DR14: State-Patterns: Cold-Load als Skeletons in Ziel-Geometrie (kein Layout-Sprung, keine Spinner-Seiten, Puls entfällt bei reduced motion), erklärende Leerzustände mit primärer Aktion und definierten Wortlauten (Datum ohne Spiele, Erst-Lauf Vereins-Fit/Video/Vergleich/Prüf-Queue, leere Suche mit Filter-Reset), Panel-Degradation bei Quell-Ausfall, Live-Status mit Spielminute als zweitem Kanal (Live-Punkt ist die einzige erlaubte Dauerbewegung).

UX-DR15: Microcopy-Katalog deutsch, nüchterne Scout-Sprache (keine Ausrufezeichen, Emojis, kein Wett-Jargon): "unbekannt" für fehlende Einzelwerte, Ablöse dreiwertig, "zu kurz für Rating", "Stichprobe zu klein" (je mit Schwellen-Tooltip aus meta.parameters), "keine Vorhersage · Datenlage", "Prognose · Konfidenz X %". Fachliche Texte (Rollen-Namen, Begründungen, Absenz-Erklärungen) kommen deutsch aus dem Backend.

UX-DR16: Accessibility-Floor (WCAG AA): Zweikanal-Regel auf jeder Surface, Skip-Link plus Landmarks, `lang="de"`, deutsche accessible names, jeder Routenwechsel setzt Dokumenttitel und Fokus/Announcement nach „{Entität} · {Bereich} · Goalgebra“, vollständige Tastatur-Bedienbarkeit, Fokus-Reihenfolge nach Lesereihenfolge, sichtbarer Fokus-Ring und aria-live-Katalog für Jobs, Refresh, Saves, Tray, Ergebniszahl und Sortierung.

UX-DR17: Motion und Interaktion: nur Hover-/Fokus-Transitions 120 bis 160ms, keine Deko-Animationen, nichts bewegt sich länger als 5 Sekunden ohne Pause, `prefers-reduced-motion` schaltet alle Transitions/Animationen ab. Tastatur-Konventionen: Strg K Suche, Esc schließt oberste Ebene mit Fokus-Rückkehr, Pfeiltasten für Tabs/Wochentabs, Enter öffnet fokussierte Zeile. Banned: Auto-Polling/Live-Ticker, Drag-and-drop als einziger Weg, hover-only Information, blinkende Flächen, Wett-Portal-Dringlichkeit.

UX-DR18: Responsive-Verhalten: ≥ ~1280px volle Sidebar plus rechte Seitenspalte (316px) und zweispaltige Panel-Duos, ~1024 bis 1279px Rail-Modus, < ~1024px einspaltig mit horizontalem Scroll in eigenen Containern (nie die Seite), Touch-Ziele ≥ 24px unter 1024px, Zoom 200 % gibt Sticky-Höhe frei. Die Arbeitsbreite der Inhaltsspalte ist auf etwa 1280px gedeckelt und zentriert, breitenproportionale Grafiken (Spielfeld, Charts) wachsen nicht darüber hinaus, ihr Skeleton trägt denselben Deckel in derselben Ziel-Geometrie. Lese-Flows mobil zumutbar, Desktop-Arbeit (Upload, Korrektur, Prüf-Queue) darf mobil nur nicht brechen.

UX-DR19: Elevation und Typografie: Hairlines statt Schatten (einzige Ausnahme Overlays auf surface-3 mit definiertem Ablöse-Schatten je Theme), Inter Variable via next/font/local gebündelt (kein CDN, offline-fähig), Mono-Zahlenkanal überall, Radius-Band 4 bis 10px ohne rounded-2xl, Avatar als Spielerfoto per Hotlink aus der Statistik-Quelle mit Initialen-Platzhalter als Fallback (kein Download, kein Proxy, der Fallback greift bei fehlender Quell-ID, bei Ladefehler und offline, das Layout springt dabei nicht), Hairline-Stroke-Icons sparsam.

UX-DR20: Surface-Spezifika: bestehende Prüf-Queue-, Refresh-, Vereinsprofil-, Kandidatenlisten- und Coverage-Muster bleiben. Goalgebra Vision zeigt ehrliche Job- und Qualitätsstatus. „Berichteter Kontext“ zeigt Titel, Teaser, Quelle, Datum, Originallink, Ereignistyp, Status, Konfidenz und Zeitraum, trennt Fakten/Attribution/Widersprüche und trägt permanent „keine Charakterdiagnose und keine sportliche Bewertung“.

UX-DR21: Datenehrlichkeit auf jeder Surface: kein ML-Punktwert ohne Unsicherheit (Spannen, Bänder, Konfidenz), Konfidenz steht an der Aussage, Erklärbarkeit einen Klick entfernt, Experimentell immer als Dreiklang Tag plus Intervall plus Baseline-Vergleich, Modell-Report aus dem Vorhersagen-Bereich und Rating-Validierungs-Report aus dem Daten-Bereich erreichbar, Datenstand global (Chip) und je Panel/Chart greifbar.

UX-DR22: Forecast-Performance: Auf der dokumentierten Referenzumgebung und mit dem repräsentativen Beispiel-Snapshot ist `/vorhersagen` spätestens 2,0 Sekunden nach Navigation mit Tabelle oder definiertem Leerzustand interaktiv; Skeleton-Zeit zählt mit. Der Messlauf dokumentiert fünf Läufe, schlechtesten Wert und Query-Anzahl; die Query-Anzahl wächst nicht pro Spielzeile.

### FR Coverage Map

FR-1: Epic 2 — Tagesliste der Spielübersicht
FR-2: Epic 2 — Datums-Navigation und Status-Filter
FR-3: Epic 5 — Vorhersage-Badge in der Tagesliste
FR-4: Epic 2 — Navigation zum Spieldetail
FR-5: Epic 2 — Spielkopf mit Kontext und Wetter
FR-6: Epic 2 — Event-Timeline (Tor-Art und Eigentor-Korrektur in Epic 10)
FR-7: Epic 2 — Match-Statistiken (volle Kategorien-Tiefe in Epic 10)
FR-8: Epic 2 — Momentum-Graph (Quell-Momentum flächendeckend, Fallback und Marker-Spuren in Epic 10)
FR-9: Epic 2 (reale Aufstellungen) + Epic 7 (voraussichtliche Aufstellung und Abgleich)
FR-10: Epic 4 — Spieler-Scores im Spieldetail (füllt die Absenz aus Epic 2)
FR-11: Epic 2 — H2H und Form
FR-12: Epic 5 — Vorhersage-Panel im Spieldetail
FR-13: Epic 5 — 1X2-Wahrscheinlichkeiten mit Empfehlung
FR-14: Epic 5 — Vorhersage-Begründung
FR-15: Epic 5 — Backtest- und Kalibrierungs-Report
FR-16: Epic 5 — Forecast-Übersicht und Standardroute
FR-17: Epic 3 — Spieler-Suche
FR-18: Epic 3 — Profilkopf mit Bio und Soft-Facts (Spielerfoto und Soft-Facts-Datenbasis in Epic 10)
FR-19: Epic 3 — Marktwert-Historie
FR-20: Epic 3 — Leistungsdaten Saison und Spiel (Datenschicht stats.player_match_stats in Epic 10)
FR-21: Epic 3 — Heatmap und Shotmap (Schuss-Datenschicht stats.game_shot in Epic 10)
FR-22: Epic 3 — Transferhistorie
FR-23: Epic 4 — SV-Rating-Verlauf im Profil
FR-24: Epic 4 — Rollen-Clustering
FR-25: Epic 4 — Similar-Player-Liste
FR-26: Epic 4 — Radar mit Perzentilen
FR-27: Epic 4 — Spieler-Vergleich
FR-28: Epic 4 — Match-Rating
FR-29: Epic 4 — Saison-Rating
FR-30: Epic 4 — Rating-Validierungs-Report (Referenz-Rating-Ingest in Epic 10)
FR-31: Epic 4 — Rating-Erklärbarkeit
FR-32: Epic 6 — Vereinsprofil anlegen und pflegen
FR-33: Epic 6 — Fit-Score
FR-34: Epic 6 — Transfererfolgs-Prognose
FR-35: Epic 6 — Kandidatenliste
FR-36: Epic 7 — Nächstes-Spiel-Forecast
FR-37: Epic 7 — offizieller Feed-Ingest und Spielerzuordnung
FR-38: Epic 7 — quellengebundene Ereignisse und Modell-Isolation
FR-39: Epic 7 — Sammlung, sichere Zusammenfassung und Kontext-UI
FR-40: Epic 8 — Video-Upload mit Aufnahme-Anforderungen
FR-41: Epic 8 — CV-Analyse-Pipeline
FR-42: Epic 8 — CV-Analyse-Ergebnisse
FR-43: Epic 8 — Qualitäts-Kennzeichnung und Team-Korrektur
FR-44: Epic 1 — Daten-Inventur (Sofascore-Coverage in Epic 10)
FR-45: Epic 1 — Snapshot-Verwaltung
FR-46: Epic 1 — ID-Mapping (deterministische Sofascore-Brücke in Epic 10)
FR-47: Epic 1 — Refresh-Lauf (Backfill-Modus und Quellen-Registrierung in Epic 10)
FR-48: Epic 1 — Datenqualitäts-Checks (Vollständigkeits-Checks in Epic 10)
FR-49: Epic 9 — Forecast-MVP-Paket (9.1, GESTRICHEN 2026-07-30) und finaler Quickstart des Vision-Pfads (9.2)
FR-50: Epic 9 — Machbarkeitsbericht und Demo-Video mit zwei Venues (9.3)
FR-51: Epic 8 — Video-Auslieferung und Player-Panel (8.11)
FR-52: Epic 8 — Overlay über dem Video mit Lücken-Überbrückung (8.12)

## Epic List

### Epic 1: Datenfundament und App-Skelett

Nutzer starten die App offline aus einem versionierten, DQ-geprüften Snapshot und sehen im Daten-Bereich Coverage-Report, Mapping-Report mit bedienbarer Prüf-Queue, DQ-Befunde und Datenstand-Chip. Sie stoßen inkrementelle Refresh-Läufe mit Protokoll je Quelle an.
**FRs covered:** FR-44, FR-45, FR-46, FR-47, FR-48
**Hinweise:** Abgeschlossener technischer Foundation-Enabler, Baustufe 1, keine Abhängigkeiten. Story 1.1 wird nicht rückwirkend geteilt; neue Restarbeit darf sie nicht wieder öffnen, sondern braucht einen separat abnehmbaren Backlog-Eintrag. Story 1.1 trägt das Setup (uv-Workspace, Token-Theme, OpenAPI-Vertragskette: AR-1, AR-11, UX-DR1), Story 1.2 die Shell-UX (UX-DR2, UX-DR16/17/18), die Job-Infrastruktur (AR-10) entsteht bewusst erst mit dem Refresh in Story 1.7, ihrem ersten Consumer. FR-47 als Refresh-Framework, spätere Epics registrieren ihre Quellen (Erweiterung nach hinten, keine Vorwärts-Abhängigkeit). Beispiel-Snapshot-Mechanik gehört zu FR-45: der Beispiel-Snapshot ist ein regulärer Voll-Build ohne Lizenz-Filter (das Repo ist privat, alle Quellen inklusive gescrapter Bestände, AR-4), per `example.json` markiert und über den Pipeline-CLI-Import aus der Repo-Kopie unter `seed/` bei leerem `DATA_DIR` aktivierbar (Story 1.4). Das Quellen-Filter-Profil ist eine deferred Build-Fähigkeit für eine spätere Public-Stellung, kein Bestandteil dieses Epics (AR-19). Die Inventur (AR-21) bindet Feld- und Quellenauswahl aller Folge-Epics, Heatmap-Endpoint und Transfermarkt-game_id für kommende Spieltage werden hier verprobt.

### Epic 2: Match-Center: Spielübersicht und Spieldetail

Nutzer navigieren die Tagesliste aller Spiele mit Datums-Navigation und Status-Filter und öffnen vollwertige Spieldetailseiten: Spielkopf mit Wetter, Event-Timeline, Statistik-Balken mit Perioden-Filter, Momentum, reale Aufstellungen auf Spielfeld-Grafik, H2H und Form.
**FRs covered:** FR-1, FR-2, FR-4, FR-5, FR-6, FR-7, FR-8, FR-9 (reale Aufstellungen), FR-11
**Hinweise:** Baustufe 2. Etabliert Pitch-Koordinatensystem (AR-14) und Chart-Basisschicht (UX-DR11) für Epics 3, 7 und 8. Rating-Chips, Vorhersage-Badge/-Panel und Aufstellungs-Prognose rendern als typisierte Absenz (AR-11), gefüllt von Epics 4, 5 und 7. Der Beispiel-Snapshot entsteht hier als kanonische Test-Fixture (AR-18).

### Epic 3: Goalgebra Scout Basis — Spieler-Profil und Suche — GESTRICHEN

> **GESTRICHEN am 2026-07-30, Entscheid Robin (Correct Course).** Das Projekt ist eine Machbarkeitsstudie zu Goalgebra Vision, dieser Umfang leistet dazu keinen Beitrag. Gestrichen, nicht verschoben (Streichungs-Regel des Correct Course vom 2026-07-26). Der Text bleibt als Beleg des geplanten und bewusst aufgegebenen Umfangs liegen, die Einträge sind aus dem Rumpf von sprint-status.yaml entfernt. Beleg: planning-artifacts/sprint-change-proposal-2026-07-30.md.

Nutzer finden Spieler diakritik-tolerant mit Filtern und sortierbarer Ergebnisliste und lesen vollständige Profile: Bio und Soft-Facts, Marktwert-Historie mit Transfer-Markern, Saison-Statistiken mit Match-Log, Heatmap/Shotmap und Transferhistorie mit dreiwertiger Ablöse.
**FRs covered:** FR-17, FR-18, FR-19, FR-20, FR-21, FR-22
**Hinweise:** Post-MVP nach Goalgebra Vision. Setzt Epics 1, 2 und 10 voraus. Saison-Statistiken und Match-Log lesen `stats.player_match_stats`, die Shotmap `stats.game_shot`. Die Suchtabelle entsteht als Snapshot-Artefakt. Rating, Rollen, Fit, berichteter Kontext und Spielerforecast bleiben typisierte Absenzen bis zu ihren Gates. Story 3.5 konsumiert zentrale Heatmap-/Pitch-Primitiven; sie definiert keine von Vision benötigte gemeinsame Basisschicht.

### Epic 4: Goalgebra Scout Intelligence — SV-Rating, Rollen, Similar-Player und Vergleich — GESTRICHEN

> **GESTRICHEN am 2026-07-30, Entscheid Robin (Correct Course).** Das Projekt ist eine Machbarkeitsstudie zu Goalgebra Vision, dieser Umfang leistet dazu keinen Beitrag. Gestrichen, nicht verschoben (Streichungs-Regel des Correct Course vom 2026-07-26). Der Text bleibt als Beleg des geplanten und bewusst aufgegebenen Umfangs liegen, die Einträge sind aus dem Rumpf von sprint-status.yaml entfernt. Beleg: planning-artifacts/sprint-change-proposal-2026-07-30.md.

Nutzer sehen validierte, erklärbare SV-Ratings im Spieldetail, Match-Log, Profilverlauf und in der Suche, jede Spieler-Saison trägt eine benannte Rolle mit Konfidenz, die Similar-Player-Liste liefert begründete Alternativen mit Filtern, Perzentil-Radare gegen wählbare Pools und der Vergleich stellt 2 bis 3 Spieler mit Radar-Overlay nebeneinander.
**FRs covered:** FR-10, FR-23, FR-24, FR-25, FR-26, FR-27, FR-28, FR-29, FR-30, FR-31
**Hinweise:** Post-MVP nach Epic 3. Rating vor Rollen; beide teilen die aus Epic 10 stammenden Feature-Views, Pools und NULL-Verträge. Füllt die Scout-Absenzen, ist aber ausdrücklich keine Abhängigkeit von Goalgebra Forecast. Sofascore-Rating bleibt ausschließlich Referenz und nie Trainingssignal.

### Epic 5: Goalgebra Forecast MVP — GESTRICHEN

> **GESTRICHEN am 2026-07-30, Entscheid Robin (Correct Course).** Das Projekt ist eine Machbarkeitsstudie zu Goalgebra Vision, dieser Umfang leistet dazu keinen Beitrag. Gestrichen, nicht verschoben (Streichungs-Regel des Correct Course vom 2026-07-26). Der Text bleibt als Beleg des geplanten und bewusst aufgegebenen Umfangs liegen, die Einträge sind aus dem Rumpf von sprint-status.yaml entfernt. Beleg: planning-artifacts/sprint-change-proposal-2026-07-30.md.

Nutzer starten auf einer Forecast-Übersicht und sehen vor Anpfiff eingefrorene 1X2-Prognosen mit Unsicherheit, Modellfaktoren, Freeze-Status und Coverage. Matchpanel, Badge, Übersicht, Evaluation und Ergebnisrückblick lesen dieselbe kanonische Ledger-Zeile.
**FRs covered:** FR-3, FR-12, FR-13, FR-14, FR-15, FR-16
**Hinweise:** Gate A; nachrangig nach Epic 8 (Kurskorrektur 2026-07-19). Vor Story-Start ist die Entscheidungsvorlage entscheidungsvorlage-epic5-2026-07-19.md abzunehmen und einzufrieren. Interne Reihenfolge: 5.1 Modell/Featurevertrag/Ledger → 5.4 Evaluation → 5.3 Forecast-Startseite → 5.2 Match-Integration. Der 1X2-Namespace ist vollständig von News, Rating, Scout, Vision, Aufstellungen und Nutzer-Store isoliert (AR-15, AR-22, AR-24). Kein Quotenfeld ist Modellfeature. Laufende Evaluation hängt am Refresh aus Epic 1.

### Epic 6: Transfer-Fit und Vereins-DNA — GESTRICHEN

> **GESTRICHEN am 2026-07-30, Entscheid Robin (Correct Course).** Das Projekt ist eine Machbarkeitsstudie zu Goalgebra Vision, dieser Umfang leistet dazu keinen Beitrag. Gestrichen, nicht verschoben (Streichungs-Regel des Correct Course vom 2026-07-26). Der Text bleibt als Beleg des geplanten und bewusst aufgegebenen Umfangs liegen, die Einträge sind aus dem Rumpf von sprint-status.yaml entfernt. Beleg: planning-artifacts/sprint-change-proposal-2026-07-30.md.

Nutzer legen persistente Vereinsprofile mit Auto-Vorschlag an, sehen je Spieler einen erklärten Fit-Score mit Teilscores und eine Transfererfolgs-Prognose mit Unsicherheitsband und pflegen je Vereinsprofil eine manuell kuratierte, lokal gespeicherte Kandidatenliste mit optionalen Filtern nach den Profil-Eingaben.
**FRs covered:** FR-32, FR-33, FR-34, FR-35
**Hinweise:** Nach Epic 4 und unabhängig von Stories 7.1/7.2, vor dem berichteten Spielerkontext. Braucht Nutzer-Store, Scout-Profile, Rating und Rollen. Fit und Transfererfolg bleiben On-Demand-Ausnahme; Kandidatenlisten sind kein Modell. News und berichteter Kontext sind in Fit, Transfererfolg und Kandidatenlogik verboten.

### Epic 7: Forecast Plus und berichteter Spielerkontext — GESTRICHEN

> **GESTRICHEN am 2026-07-30, Entscheid Robin (Correct Course).** Das Projekt ist eine Machbarkeitsstudie zu Goalgebra Vision, dieser Umfang leistet dazu keinen Beitrag. Gestrichen, nicht verschoben (Streichungs-Regel des Correct Course vom 2026-07-26). Der Text bleibt als Beleg des geplanten und bewusst aufgegebenen Umfangs liegen, die Einträge sind aus dem Rumpf von sprint-status.yaml entfernt. Beleg: planning-artifacts/sprint-change-proposal-2026-07-30.md.

Nutzer erhalten in getrennten Ausbauschritten eine voraussichtliche Aufstellung, einen experimentellen Spielerforecast und später einen quellengebundenen berichteten Spielerkontext ohne Charakterbewertung oder Einfluss auf sportliche Modelle.
**FRs covered:** FR-9 (Prognose-Teil), FR-36, FR-37, FR-38, FR-39
**Hinweise:** Zwei getrennte Teilgates mit eigenem Abschluss: **Gate 7A – Forecast Plus** umfasst Stories 7.1 und 7.2 nach Epic 4; **Gate 7B – Berichteter Spielerkontext** umfasst Stories 7.3 und 7.4 nach Epic 6. Story 7.3 erstellt Source Registry, offiziellen Feed-Ingest und Gazetteer-Zuordnung. Story 7.4 erstellt Ereignisse, sichere Zusammenfassungen und Kontext-UI. Nur grobe separat bestätigte Verfügbarkeit darf eine separat versionierte Aufstellungsprognose anreichern.

### Epic 8: Goalgebra Vision — verpflichtender Praktikumsstrang

Nutzer laden ein Spielvideo hoch, verfolgen die asynchrone CV-Analyse mit Phase, Fortschritt und Abbruch und erkunden Distanzen, Geschwindigkeiten, Sprints, Ballbesitz, 2D-Replay und Heatmaps mit Qualitäts-Kennzeichnung und manueller Team-Korrektur.

**Pflicht-Gate:** Alle Stories 8.1 bis 8.5 sind Bestandteil des Praktikumsstrangs. Goalgebra Vision hängt nur von Epics 1/2 und gemeinsamen Visualisierungsprimitiven ab, nie von Epic 3. Ein versioniertes Referenzvideo muss den vollständigen Pfad einschließlich Qualitätsgrenzen, Korrektur, Re-Aggregation und Neustart bestehen.
**FRs covered:** FR-40, FR-41, FR-42, FR-43
**Hinweise:** Gate B; erstes umzusetzendes Epic (Kurskorrektur 2026-07-19), vollständiger Pflichtumfang. Referenzvideo-Beschaffung abgeschlossen, siehe implementation-artifacts/beschaffung-referenzvideo-goalgebra-vision.md. Benötigt Epics 1/2 und zentrale Visualisierungsprimitiven, aber nicht Epic 3 oder Scout. Vision nutzt `.vision.lock`, schreibt ausschließlich unter `data/cv/<analyse-id>/` und blockiert Forecast-Refresh nicht. Referenzvideo-Gate prüft Vollpfad, Coverage, Reprojektion, deterministische Korrektur/Re-Aggregation und Restart. CV-Tracks bleiben anonym.

### Epic 9: Zweistufiges Showcase

Der Betreiber kann Goalgebra Forecast unmittelbar nach Gate A reproduzierbar bewerten; nach allen Pflichtgates stehen finaler Gesamt-Quickstart und Demo-Video bereit.
**FRs covered:** FR-49, FR-50
**Hinweise:** **Gate 9A – Forecast Review Package** ist Story 9.1 direkt nach Epic 5 (nachrangig gemäß Kurskorrektur 2026-07-19). **Gate 9B – Finale Showcase-Verpackung** sind Stories 9.2/9.3 nach Gate B und dem festen Scout-Scope 3.1, 3.2, 4.1, 4.2 und 4.5. Story 9.3 ist die letzte Story und darf weitere bereits abgeschlossene Scout-Flows ergänzen.

### Epic 10: Spieler-Statistik-Datenschicht, Gefahren-Momentum und Quellen-Beobachtbarkeit

Nutzer sehen je Spieler und Spiel echte Statistik statt Platzhalter: Zweikämpfe, Pässe, Torschüsse, xG und xA, dazu jeden Schuss sekundengenau mit Position und Qualität, das Quell-Momentum für jedes gemappte Spiel statt für eine Handvoll gecachter Spiele (mit gekennzeichnetem schussbasiertem Fallback, wo der Graph fehlt), und ein Spielerfoto im Profilkopf. Der Betreiber sieht zum ersten Mal, was ein Build wirklich geholt hat: Sofascore steht mit eigenen Zeilen im Coverage-Report, jeder Lauf zählt seine Requests ins Manifest und ein unvollständiger Ingest fällt beim DQ-Gate durch, statt still ein halbes Spielerfeld zu liefern.
**FRs covered:** FR-6 und FR-7 (Tor-Art, Elfmeter und Eigentor getrennt, volle Team-Kategorien), FR-8 (Neufassung, Quell-Momentum primär mit schussbasiertem Fallback), FR-18 (Spielerfoto und Soft-Facts-Datenbasis), FR-20 (Datenschicht `stats.player_match_stats`), FR-21 (Schuss-Datenschicht `stats.game_shot`), FR-30 (Referenz-Rating-Ingest), FR-44, FR-46, FR-47 und FR-48 (Sofascore-Coverage, ID-Brücke, Backfill-Modus, Vollständigkeits-DQ)
**Hinweise:** Abgeschlossenes technisches Remediation-/Enabler-Paket der Baustufe 2b. Die Sammelstories 10.1 bis 10.3 werden nicht rückwirkend geteilt; neue Restarbeit darf sie nicht wieder öffnen, sondern braucht einen separat abnehmbaren Backlog-Eintrag. Das Epic heißt 10, weil die Nummern 1 bis 9 vergeben sind, gebaut wird es aber direkt nach Epic 2 und **vor** Epic 3. Es ist die Datenschicht, die Epic 3, 4 und 7 heute nur voraussetzen: ohne sie hat Story 3.4 keine Spieler-Saisonstatistik, Story 3.5 keine Schüsse, Story 4.1 keine Feature-Views und Story 4.2 kein Referenz-Rating. Quelle ist der bestehende `_SofascoreClient` aus Epic 2, ohne Selenium und ohne neue Abhängigkeit, über die Endpunkte `event/{id}/lineups`, `event/{id}/shotmap` und `event/{id}/graph` plus das Nachparsen der bereits gecachten `event/{id}/statistics`. Der ID-Join läuft deterministisch über (game_id, Seite, Trikotnummer) mit `key_sofascore` aus der reep-Mapping-Ressource als Gegenprobe, der Fuzzy-Fallback aus FR-46 ist auf diesem Pfad bewusst nicht zugelassen (AR-5). Hier entstehen die Feature-Views, die Pool-Definitionen (Liga × Saison × Positionsgruppe), das kanonische 8er-Positionsgruppen-Enum und der Zero-vs-NULL-Vertrag, die Epic 4 unverändert wiederverwendet (AR-13, AR-15, AR-17). Es füllt die Beobachtbarkeits-Absenzen, die Epic 1 offen gelassen hat: die Sofascore-Zuordnung landet als weitere Quelle in der bestehenden `core.source_map_game`, die heute nur espn führt, `meta.coverage` bekommt Sofascore- und Transfermarkt-Zeilen (beide stehen heute mit `coverage_rows = 0` in `meta.sources`), das Manifest bekommt den von AR-18 geforderten Request-Zähler und der Fehlerpfad stoppt bei 403 oder 429 die Quellen-Phase, statt still zu überspringen. Es ändert **FR-8, FR-18, NFR-7, UX-DR18, UX-DR19, AR-12 und AR-17** (neue Wortlaute in Teil 1) und **schließt zwei AR-21-Punkte** (xG-Quelle, Referenz-Rating-Quelle). Der einmalige Backfill (Big-5, Saisons 2024/25 und 2025/26, rund 10.740 Requests inklusive graph) ist die eine dokumentierte Ausnahme des Tagesbudgets nach NFR-7 und läuft ungeprobt, deshalb sind Resume und harter Quellen-Stopp Abnahmekriterium und keine Kür.

## Epic 1: Datenfundament und App-Skelett

Nutzer starten die App offline aus einem versionierten, DQ-geprüften Snapshot und sehen im Daten-Bereich Coverage-Report, Mapping-Report mit bedienbarer Prüf-Queue, DQ-Befunde und Datenstand-Chip. Sie stoßen inkrementelle Refresh-Läufe mit Protokoll je Quelle an.

### Story 1.1: Projekt-Fundament mit Token-Theme und API-Vertragskette

As a Betreiber (Robin),
I want ein lauffähiges Monorepo mit uv-Workspace, FastAPI, Next.js-Grundgerüst, Token-Theme und OpenAPI-Vertragskette, startbar über ein Script,
So that jede weitere Story auf einem konsistenten, typsicheren und offline-fähigen Fundament aufsetzt.

**Acceptance Criteria:**

**Given** ein frisch geklontes Repository auf einem WSL2-Rechner mit dokumentierten Voraussetzungen
**When** das Start-Script ausgeführt wird
**Then** starten FastAPI (uvicorn, Port 8000) und Next.js (next dev, Port 3000) als zwei Dev-Prozesse über genau ein Script (AR-1)
**And** liegt das Datenverzeichnis über `DATA_DIR` auf ext4 im WSL-Home, nie unter /mnt/c (AR-1)
**And** existiert der uv-Workspace mit den Members `core`, `pipeline` und `api`, dazu `web` (Next.js 16, App Router, Tailwind 4 CSS-first, shadcn CLI v4, TanStack Query 5) und `configs/`, die Stack-Versionen entsprechen dem Architecture Spine (AR-1)

**Given** das eingerichtete Repository
**When** die Tests laufen
**Then** läuft pytest je Python-Member mit mindestens einem Beispieltest durch (AR-18)

**Given** die laufende Web-App
**When** das Web-Grundgerüst im Browser rendert
**Then** sind alle DESIGN.md-Token (Flächen-Leiter, Text-Stufen, Akzent, SV-Rating-Skala mit -text-Token, Status-Rollen, Heatmap-Thermik, Pitch, Typografie-Rollen, Radius-Band, Spacing-Leiter) genau einmal als Tailwind-4-`@theme`-Block definiert und die shadcn-Variablen darauf gemappt (UX-DR1)
**And** ist Dark das Default-Theme, gesetzt per Inline-Script vor dem ersten Paint, die Umschaltung läuft über `data-theme` am html-Element und Light ist vollwertig ohne Theme-spezifische Komponenten-Selektoren (UX-DR1)
**And** ist Inter Variable über next/font/local gebündelt, ohne CDN-Zugriff (UX-DR19)

**Given** das Repository
**When** der Typgenerierungs-Befehl läuft
**Then** regeneriert genau ein Befehl das committete OpenAPI-Schema und die TypeScript-Typen aus den Pydantic-Response-Modellen und der Web-Build bricht bei Schema-Drift (AR-11)

**Given** die laufende API
**When** das Frontend den Health-/Meta-Endpoint konsumiert oder ein unbekannter API-Pfad aufgerufen wird
**Then** liefert der Health-/Meta-Endpoint eine typisierte Response, die das Frontend ausschließlich über den `/api/*`-Rewrite (ein Origin, kein CORS) per TanStack-Query-Hook gegen generierte Typen konsumiert (AR-11, AR-12)
**And** antwortet ein unbekannter API-Pfad mit RFC-9457 problem+json (AR-17)

**Given** eine getrennte Internetverbindung
**When** die App startet
**Then** rendert das Grundgerüst vollständig, es gibt keine Laufzeit-Requests außer `/api/*` und alle Assets sind im Repo gebündelt (AR-12, NFR-1)

### Story 1.2: App-Shell mit Navigation, Accessibility-Floor und Responsive-Verhalten

As a Scout,
I want eine vollständige App-Shell mit Sidebar-Navigation, globaler Such-Palette und durchgängiger Tastatur-Bedienbarkeit,
So that ich mich von der ersten Ausbaustufe an barrierefrei und konsistent durch alle Bereiche bewege.

**Acceptance Criteria:**

**Given** das Fundament aus Story 1.1
**When** ein Nutzer eine beliebige Route öffnet
**Then** zeigt die persistente Sidebar (216px, Rail-Modus 52px mit Tooltips auch bei Tastatur-Fokus) die 7 Bereiche, unten Datenstand-Chip und Theme-Toggle, dazu die Topbar (46px) mit globaler Suche (UX-DR2)
**And** öffnet Strg K die Command-Palette und Esc schließt sie mit Fokus-Rückkehr auf das auslösende Element (UX-DR2, UX-DR17)
**And** sind die Web-Routen deutsch benannt und die API-Pfade englisch in kebab-case (AR-17)
**And** existieren Skip-Link, Landmark-Struktur, `lang="de"` und deutsche aria-labels für alle Icon-only-Controls, jeder Routenwechsel setzt den Dokumenttitel nach dem Schema "{Entität} · {Bereich} · Goalgebra" (UX-DR16)
**And** tragen alle interaktiven Elemente einen einheitlichen Fokus-Ring (2px accent mit 2px Offset) und die Fokus-Reihenfolge folgt der Lesereihenfolge (UX-DR16)

**Given** Bereiche, deren Inhalte erst spätere Epics liefern
**When** ein Nutzer einen solchen Bereich oder die Command-Palette ohne Suchindex öffnet
**Then** rendert der Bereich einen erklärenden Platzhalter-Leerzustand nach UX-DR14 statt 404 oder leerer Seite
**And** zeigt die Command-Palette ohne Suchindex einen erklärenden Leerzustand (UX-DR14)

**Given** die laufende Shell in verschiedenen Viewport-Breiten
**When** die Breite variiert wird
**Then** zeigt die Shell ab ~1280px die volle Sidebar und in Detail-Layouts den Platz für Hauptspalte plus rechte Seitenspalte (316px), zwischen ~1024 und 1279px klappt die Sidebar in den Rail-Modus, unter ~1024px wird das Layout einspaltig (UX-DR18)
**And** scrollen breite Inhalte (Tabellen, Spielfeld-Grafiken) horizontal nur im eigenen Container, nie die Seite (UX-DR18)
**And** halten Chips und Badges unter 1024px eine Hit-Area von mindestens 24px und bei Zoom 200 % gibt der Sticky-Stapel Höhe frei (UX-DR18)

**Given** noch kein aktiver Snapshot
**When** die Sidebar rendert
**Then** zeigt der Datenstand-Chip den erklärenden Zustand "Kein Snapshot aktiv" statt eines Fehlers oder Nullwerts und verlinkt in den Daten-Bereich (UX-DR2, UX-DR3)

**Given** die laufende Shell
**When** die API nicht erreichbar ist
**Then** zeigt die Shell einen erklärenden Fehlerzustand statt einer leeren Seite (UX-DR14)

**Given** die laufende Shell
**When** Hover- oder Fokus-Interaktionen stattfinden
**Then** liegen Hover- und Fokus-Transitions bei 120 bis 160ms (UX-DR17)
**And** schaltet ein gesetztes `prefers-reduced-motion` alle Transitions und Animationen ab (UX-DR17)

### Story 1.3: Daten-Inventur mit Coverage-Report

As a Betreiber (Robin),
I want jede Datenquelle einzeln per Pipeline-CLI inventarisieren und daraus einen Coverage-Report mit Füllgraden erzeugen,
So that die endgültige Feld- und Quellenauswahl je Feature auf empirischer Basis statt auf Annahmen fällt.

**Acceptance Criteria:**

**Given** die in `configs/` versionierten Quell-Konfigurationen (soccerdata-Configs, Request-Budgets) gemäß daten-katalog.md
**When** die Inventur für eine einzelne Quelle per Pipeline-CLI gestartet wird
**Then** läuft ausschließlich diese Quelle, strikt sequenziell und cache-first (FR-44, AR-18)
**And** hält der Lauf die Rate Limits ein: 7 Sekunden Delay für FBref, maximal 1 Request pro Sekunde für ungedrosselte Reader, keine Parallelisierung innerhalb einer Quelle (NFR-2)

**Given** abgeschlossene Inventur-Läufe
**When** der Coverage-Report erzeugt wird
**Then** weist er je Quelle, Liga und Saison aus, welche Felder real ankamen, mit Zeilenzahlen und Füllgraden der Kernfelder (Kernfeld-Liste je Quelle gemäß daten-katalog.md), als strukturierte, einsehbare Tabellen (FR-44)
**And** liegt der Report als strukturiertes Tabellen-Artefakt unter `data/raw/` (per CLI und DuckDB einsehbar), sodass die Story ohne die Snapshot-View aus Story 1.4 objektiv abnehmbar ist
**And** liegt der Roh-Bestand versioniert unter `data/raw/` als Primärbestand (AR-4)
**And** wird beim Ingest jeder Wert außerhalb der Quell-Coverage zu NULL, nie zu 0 (AR-17)

**Given** eine bereits vollständig inventarisierte Quelle
**When** die Inventur derselben Quelle erneut läuft
**Then** kommen historische Daten aus dem Cache und es gehen keine erneuten Requests an die Quelle (NFR-2)

**Given** der Inventur-Lauf der betreffenden Quellen
**When** die Verprobungen laufen
**Then** wird der Heatmap-Endpoint real abgefragt und das Ergebnis (Verfügbarkeit, Struktur, Liga-Abdeckung) im Coverage-Report dokumentiert (FR-44, AR-21)
**And** wird die Verfügbarkeit von Transfermarkt-game_ids für kommende Spieltage geprüft und als Befund festgehalten, bei Nichtverfügbarkeit inklusive Vermerk, dass vor der Vorhersage-Baustufe ein Surrogate-Key nötig ist (AR-21)

**Given** eine ToS-Graubereichs-Quelle mit konfiguriertem Request-Budget
**When** das Budget im Lauf erreicht ist
**Then** stoppt der Lauf dieser Quelle mit Klartext-Befund und der Verbrauch ist im Protokoll dokumentiert (NFR-7, AR-18)

**Given** eine nicht erreichbare Quelle
**When** deren Inventur startet
**Then** endet der Lauf dieser Quelle mit einem Fehler-Eintrag im Report, andere Quellen bleiben unabhängig ausführbar und es gibt keinen Gesamtabbruch (NFR-3)

### Story 1.4: Versionierter Snapshot als Datenbasis der App

As a Scout,
I want die App vollständig aus einem versionierten lokalen Snapshot bedienen und den Datenstand jederzeit sehen,
So that ich offline mit einem klaren, verlässlichen Datenstand arbeite statt von Live-Quellen abzuhängen.

**Acceptance Criteria:**

**Given** der inventarisierte Roh-Bestand aus `data/raw/`
**When** der Pipeline-Build läuft
**Then** entsteht ein Snapshot-Verzeichnis mit DuckDB (Schema-Namensräume `core`/`stats`/`ml`/`meta`), `models/` und `manifest.json` mit Stichtag je Quelle, Coverage, Schema-Version und globalem UTC-Snapshot-Stichtag als einziger Uhr (AR-3)

**Given** ein laufender Build
**When** er fehlschlägt oder abgebrochen wird
**Then** bleibt der bisher aktive Snapshot unverändert nutzbar, weil Builds in Staging laufen und die Aktivierung atomar über `active.json` mit genau einem Schreiber erfolgt (AR-3)

**Given** ein aktiver Snapshot und eine getrennte Internetverbindung
**When** die App startet und der Daten-Bereich geöffnet wird
**Then** funktioniert die App vollständig offline aus dem Snapshot, Scraping und App-Betrieb sind entkoppelt (FR-45, NFR-1)
**And** liest die API ausschließlich den aktiven Snapshot, importiert keinen Pipeline-Code im Request-Pfad und scrapt nie on-demand (AR-2)

**Given** ein Snapshot mit inkompatibler Schema-Version
**When** die API ihn lädt
**Then** verweigert sie definiert mit deutscher Klartext-Meldung gemäß dem Schema-Versions-Kontrakt in `core` (AR-3)

**Given** ein aktiver Snapshot
**When** eine beliebige Seite rendert
**Then** zeigt der Datenstand-Chip in der Sidebar den globalen Stichtag und verlinkt in den Daten-Bereich, wo der Stichtag je Quelle sichtbar ist (FR-45, UX-DR2)
**And** trägt jede API-Response ein `meta`-Objekt mit snapshot_id und Datenstand (AR-11)

**Given** der Coverage-Report aus der Inventur als Snapshot-Tabellen
**When** ein Nutzer die Coverage-Matrix im Daten-Bereich öffnet
**Then** rendert sie als reguläre App-View über die API, dreistufig voll/teilweise/fehlt je Quelle und Liga/Saison (FR-44, AR-16, UX-DR20), die Stufen-Grenzen für voll/teilweise liegen in configs/domain.yaml und fließen als meta.parameters aus (AR-13)
**And** rendern nicht abgedeckte Bereiche als Gapbox mit zentrierter Erklärung, nie als Fehler, leere Fläche oder Nullwert (UX-DR3)

**Given** ein regulärer Voll-Build ohne Lizenz-Filter (das Repo ist privat, der Build enthält alle genutzten Quellen inklusive der gescrapten Bestände)
**When** die Pipeline-CLI ihn als Beispiel-Snapshot markiert
**Then** zeigt `example.json` analog `active.json` auf diese Version, mit der Pipeline-CLI als einzigem Schreiber (FR-45, AR-4)
**And** entstehen Manifest, DQ-Ergebnisse und Coverage aus dem tatsächlich enthaltenen Voll-Bestand, ohne Quellen-Filter-Profil (AR-3, AR-4)

**Given** ein leeres `DATA_DIR` und die Repo-Kopie des Beispiel-Snapshots unter `seed/`
**When** das Start-Script ausgeführt wird
**Then** ruft es den Pipeline-CLI-Import, der den Seed nach Schema- und Manifest-Check statt eines DQ-Laufs übernimmt und atomar aktiviert, die Pipeline-CLI bleibt einziger Schreiber von `active.json` (FR-45, AR-3)

**Given** kein aktiver Snapshot
**When** das Frontend Daten anfragt
**Then** antwortet die API definiert statt mit 500 und das Web zeigt einen erklärenden Leerzustand mit Handlungsanleitung zum Build statt eines Crashs (UX-DR14)

### Story 1.5: Datenqualitäts-Gate für die Snapshot-Freigabe

As an Analyst,
I want automatisierte Datenqualitäts-Checks mit Befundbericht bei jeder Snapshot-Erstellung,
So that ich auf geprüfter Datenbasis arbeite und fehlerhafte Datenstände nie aktiv werden.

**Acceptance Criteria:**

**Given** ein Snapshot-Build in Staging
**When** die DQ-Checks laufen
**Then** prüfen sie mindestens Duplikate, Minuten-Summen je Saison, NULL-Semantik und Ausreißer und schreiben einen Befundbericht als strukturierte Snapshot-Tabelle (FR-48, AR-16)
**And** liegen die justierbaren DQ-Schwellen und die Schweregrad-Klassifikation je Check-Typ (kritisch/unkritisch) genau einmal in `configs/domain.yaml` und fließen als `meta.parameters` in Snapshot und API (AR-13)

**Given** eine Test-Fixture mit einem synthetischen kritischen und einem synthetischen unkritischen Befund
**When** die Gate-Tests laufen
**Then** belegt pytest, dass der kritische Befund die Aktivierung blockiert und der unkritische mit Ausweis im Manifest aktiviert (FR-48, AR-18)

**Given** ein Build mit mindestens einem kritischen Befund
**When** das DQ-Gate entscheidet
**Then** wird die Aktivierung blockiert, der Snapshot bleibt in Staging, der bisher aktive Snapshot bleibt unverändert und das Build-Log nennt den blockierenden Befund im Klartext (FR-48, AR-3)

**Given** ein Build mit ausschließlich unkritischen Befunden
**When** das DQ-Gate entscheidet
**Then** wird der Snapshot aktiviert und die Befunde sind im Manifest und im Befundbericht ausgewiesen (FR-48, AR-3)

**Given** ein aktiver Snapshot mit Befundbericht
**When** ein Nutzer die DQ-Befunde im Daten-Bereich öffnet
**Then** rendert der Bericht als reguläre App-View mit Schweregrad, betroffener Tabelle/Quelle und deutscher Beschreibung aus dem Backend (AR-16, AR-11)

**Given** ein Snapshot ohne Befunde
**When** die DQ-View öffnet
**Then** zeigt sie einen erklärenden Leerzustand mit sichtbarem Prüfumfang statt einer leeren Fläche (UX-DR14)

### Story 1.6: Quellenübergreifendes ID-Mapping mit Prüf-Queue

As an Analyst,
I want quellenübergreifend gemappte Spieler, Vereine und Spiele mit einer bedienbaren Prüf-Queue für unsichere Fälle,
So that Daten verschiedener Quellen verlässlich derselben Entität zugeordnet sind und ich Zweifelsfälle selbst entscheide.

**Acceptance Criteria:**

**Given** Roh-Daten mehrerer Quellen im Build
**When** das ID-Mapping läuft
**Then** greifen Mapping-Ressourcen zuerst und Fuzzy-Matching über Name, Geburtsdatum und Verein nur als konservativer Fallback, die Fuzzy-Schwellen kommen aus `configs/domain.yaml` (FR-46, AR-13)
**And** sind die kanonischen IDs Transfermarkt-IDs (player_id, club_id, game_id), stabil über Rebuilds und in URLs verwendbar (AR-5)
**And** bleibt Unmappbares unmatched statt falsch zugeordnet (AR-5)

**Given** ein Mapping-Lauf mit unsicheren Kandidaten
**When** der Build abschließt
**Then** landen die unsicheren Fälle in der Prüf-Queue und sichere Fälle werden ohne Nutzer-Interaktion gemappt (FR-46)

**Given** offene Fälle in der Prüf-Queue
**When** ein Analyst einen Fall im Daten-Bereich öffnet
**Then** stehen die Quellenwerte nebeneinander mit "weicht ab"-Wortlabel und gestricheltem Tag für nicht abgedeckte Quellen (UX-DR20)
**And** stehen die Aktionen bestätigen, ablehnen und manuell zuordnen zur Verfügung und wirken sofort mit dem Vermerk "greift ab nächstem Build" (FR-46, UX-DR20)
**And** wird jedes Speichern per aria-live angesagt und jede Aktion ist vollständig per Tastatur bedienbar (UX-DR16)

**Given** eine Entscheidung in der Prüf-Queue
**When** die API sie speichert
**Then** landet sie im Nutzer-Store `data/app.db` (SQLite) append-only mit rebuild-stabilem Schlüssel und Audit-Trail, die API ist einziger Schreiber, Schema und Migrationskette liegen in `core` und nur die API migriert (AR-6)

**Given** gespeicherte Prüf-Queue-Entscheidungen
**When** der nächste Snapshot-Build läuft
**Then** liest die Pipeline den Nutzer-Store read-only, die Entscheidungen überstimmen Mapping-Ressourcen und Fuzzy-Matching und entschiedene Fälle erscheinen nicht erneut in der Queue (AR-6)

**Given** ein abgeschlossener Mapping-Lauf
**When** ein Nutzer den Mapping-Report im Daten-Bereich öffnet
**Then** zeigt er je Quellenpaar Match-Rate sowie Auto-, Manuell- und Unmatched-Anteile und die dokumentierte Stichproben-Prüfung der Auto-Matches (mindestens 50 zufällige Auto-Matches je Quellenpaar, mit Umfang, Datum und Fehlmatch-Quote als Report-Feldern) als reguläre App-View, dargestellt als Overlay aus Snapshot und Nutzer-Store (FR-46, AR-16, AR-6)

**Given** eine leere Prüf-Queue
**When** die Queue öffnet
**Then** erscheint der definierte erklärende Leerzustand statt einer leeren Fläche oder eines Fehlers (UX-DR14)

### Story 1.7: Job-Infrastruktur und nutzergesteuerter Refresh

As a Scout,
I want aktuelle Spieltage per Klick nachziehen, mit sichtbarem Fortschritt, Abbruch-Möglichkeit und Protokoll je Quelle,
So that mein Datenstand aktuell bleibt, ohne Rate Limits zu verletzen oder die App-Stabilität zu riskieren.

**Acceptance Criteria:**

**Given** ein aus der App gestarteter Refresh
**When** der Job anläuft
**Then** läuft er als detachter Subprozess mit `data/jobs/<id>/status.json` (festes Zustands-Enum, Phase, Fortschritt, PID, Heartbeat, atomar geschrieben) und Klartext-Log (AR-10)
**And** liest die API den Status nur und liefert ihn über Kurz-Polling `GET /jobs/{id}`, ohne WebSocket, SSE oder Queue (AR-10)

**Given** ein laufender Job und ein Neustart der API
**When** die API wieder startet
**Then** re-discovert sie die Jobs aus dem Dateisystem und der laufende Job bleibt sichtbar (AR-10)
**And** wird ein Job ohne aktuellen Heartbeat als verwaist erkannt und als fehlgeschlagen mit dem Klartext-Grund "verwaist" markiert statt als laufend angezeigt (AR-10, dieselbe Semantik gilt für CV-Jobs in Epic 8)

**Given** ein laufender Refresh
**When** ein zweiter Refresh gestartet wird
**Then** lehnt das OS-Lockfile den Start definiert ab, mit Verweis auf den laufenden Job (AR-10)
**And** wirkt ein Abbruch kooperativ über die Cancel-Datei, nach dem DQ-Gate als Point of no Return ist kein Abbruch mehr möglich (AR-10)

**Given** ein vorhandener Datenbestand
**When** der Refresh läuft
**Then** zieht er nur inkrementelle Inhalte der registrierten Quellen (aktuelle Spieltage) nach und re-scrapt keine vorhandenen Spiele (FR-47), für die Abnahme dieser Story ist mindestens die in der Inventur verprobte Spielplan-/Ergebnis-Quelle registriert
**And** hält er alle Rate Limits ein und arbeitet strikt sequenziell je Quelle (NFR-2, AR-18)
**And** ein Test registriert eine zweite Dummy-Quelle über die Quellen-Registry, der Refresh führt sie aus und die Refresh-UI zeigt sie an, ohne Änderung am Job-Framework-Code; über diesen Registry-Vertrag melden spätere Epics ihre Quellen an (FR-47)

**Given** eine ausgefallene Quelle während des Laufs
**When** der Refresh fortsetzt
**Then** wird nur diese Quelle als fehlgeschlagen protokolliert, die übrigen Quellen laufen weiter und der Lauf bricht nicht ab (FR-47, NFR-3)
**And** degradieren nur die betroffenen Panels mit erklärender Kennzeichnung statt ganzer Seiten, im Epic-1-Stand konkret sichtbar an den Daten-Bereich-Views (Coverage-Matrix mit source_failed-Kennzeichnung) (NFR-3, UX-DR3)

**Given** die Refresh-Ansicht im Daten-Bereich
**When** ein Lauf läuft oder abgeschlossen ist
**Then** zeigt sie je Quelle Fortschritt und Status, ein einsehbares Protokoll je Quelle und einen Einzel-Retry für fehlgeschlagene Quellen (FR-47, UX-DR20)
**And** werden Phasen-Wechsel und der Abschluss per aria-live angesagt (UX-DR16)

**Given** ein erfolgreich abgeschlossener Refresh
**When** der neue Snapshot das DQ-Gate besteht und aktiviert wird
**Then** aktualisiert sich der Datenstand-Chip und das Frontend invalidiert beim snapshot_id-Wechsel global alle Queries (AR-12, UX-DR2)

## Epic 2: Match-Center: Spielübersicht und Spieldetail

Nutzer navigieren die Tagesliste aller Spiele mit Datums-Navigation und Status-Filter und öffnen vollwertige Spieldetailseiten: Spielkopf mit Wetter, Event-Timeline, Statistik-Balken mit Perioden-Filter, Momentum, reale Aufstellungen auf Spielfeld-Grafik, H2H und Form.

### Story 2.1: Spieldaten-Ingest und Tagesliste mit Datums-Navigation und Status-Filter

As a Scout,
I want alle Spiele eines gewählten Datums über die abgedeckten Wettbewerbe sehen, gruppiert nach Wettbewerb und filterbar nach Datum und Status,
So that ich jeden Spieltag schnell überblicke und die für mich relevanten Spiele finde.

**Acceptance Criteria:**

**Given** die Snapshot-Pipeline aus Epic 1 und die per Inventur-Report festgelegten Quellen für Spielpläne und Ergebnisse (AR-21)
**When** ein Snapshot-Build läuft
**Then** legt die Pipeline die Tabellen für Wettbewerbe, Vereine und Spiele (inklusive historischer Saisons) im core-Namensraum an (AR-3), mit Transfermarkt-IDs als kanonischen Schlüsseln und kuratierten Wettbewerbs-Codes (AR-5)
**And** Anstoßzeiten liegen als UTC ISO-8601 vor und jeder Wert außerhalb der Quell-Coverage wird NULL, nie 0 (AR-17)
**And** die Pipeline rechnet je Spiel den Spielstatus datenstand-first als core-definiertes Enum (anstehend, live, beendet) samt Spielminute als Minuten-Tupel vor: beendet bei vorliegendem Endstand (inklusive Verlängerung und Elfmeterschießen), live nur bei ingestierten In-Spiel-Daten (Zwischenstand, Events oder Spielminute) ohne End- oder Sonderstatus, sonst anstehend, auch wenn der Anpfiff vor dem Snapshot-Stichtag liegt, Sonderausgänge laut Quell-Status (Abbruch, Annullierung, Verlegung) sind nie live und ihr Mapping auf das Enum besitzt core (FR-2, AR-8, AR-17)
**And** der Quell-Zugriff läuft cache-first und strikt sequenziell je Quelle unter Einhaltung der Rate Limits (AR-18, NFR-2)

**Given** der aktive Snapshot enthält Spiele für ein Datum
**When** der Scout die Spielübersicht für dieses Datum öffnet
**Then** liefert die API alle Spiele des Tages über einen Endpoint, der das Tages-Bucketing genau einmal auf Europe/Berlin-Basis rechnet (AR-17) und dabei ausschließlich den aktiven Snapshot liest (AR-2)
**And** die Liste gruppiert nach Wettbewerb mit Liga-Header, Top-Ligen zuerst (Reihenfolge aus einer kuratierten Wettbewerbs-Sortierung in configs/domain.yaml, unkonfigurierte Wettbewerbe alphabetisch dahinter, AR-13), jede Zeile zeigt Anstoßzeit bzw. Spielminute/Status, beide Teams und das Ergebnis, falls das Spiel begonnen oder beendet ist (FR-1)
**And** die Response trägt meta mit snapshot_id und Datenstand (AR-11), das Frontend lädt ausschließlich über TanStack-Query-Hooks gegen generierte Typen (AR-12)

**Given** die Spielübersicht wird ohne Datumsangabe geöffnet
**When** die Seite lädt
**Then** ist heute als Datum vorausgewählt (FR-2)
**And** Wochentabs plus Kalender-Popover und Vor/Zurück-Navigation wechseln das Datum (FR-2, UX-DR8), die Wochentabs sind per Pfeiltasten bedienbar (UX-DR17)

**Given** Spiele mit den Status live, beendet und anstehend am gewählten Datum
**When** der Scout einen Status-Filter-Chip wählt (alle, live, beendet, anstehend)
**Then** filtert die Liste sofort, der aktive Chip ist sichtbar markiert und der Filter ist mit der Datumswahl kombinierbar (FR-2, UX-DR8)
**And** der Status kommt datenstand-first vorberechnet aus dem Snapshot (core-Enum aus dem Ingest dieser Story) und ergibt sich damit snapshot-basiert aus dem letzten Refresh mit sichtbarem Datenstand, ohne Live-Polling (FR-2): die geplante Anstoßzeit allein heißt nie begonnen, ein Spiel mit Anpfiff vor dem Snapshot-Stichtag ohne ingestierte In-Spiel-Daten bleibt anstehend und nie fälschlich live, das Frontend leitet Status und Spielminute nie aus der Systemuhr ab (AR-8), der Live-Punkt trägt die Spielminute aus dem Minuten-Tupel als zweiten Kanal (UX-DR14)

**Given** das Refresh-Framework aus Epic 1 (FR-47)
**When** der Scout einen inkrementellen Refresh anstößt
**Then** nutzt der Lauf die bereits in Story 1.7 registrierte Spielplan-/Ergebnis-Quelle und aktualisiert Ergebnisse und Status der aktuellen Spieltage ohne Re-Scraping vorhandener Spiele (FR-47, AR-18)
**And** der Datenstand des letzten Refreshs ist an der Tagesliste sichtbar (FR-2)

**Given** ein Datum ohne Spiele
**When** der Scout dorthin navigiert
**Then** erscheint ein erklärender Leerzustand mit definiertem Wortlaut und primärer Aktion statt eines Fehlers (FR-1, UX-DR14)

**Given** ein Cold-Load der Spielübersicht
**When** die Daten noch laden
**Then** rendern Skeletons in Ziel-Geometrie ohne Layout-Sprung, der Puls entfällt bei reduced motion (UX-DR14)
**And** die Ansicht lädt aus dem lokalen Snapshot in unter 2 Sekunden (NFR-6)

**Given** es existiert noch kein Vorhersage-Modell
**When** die Tagesliste anstehende Spiele rendert
**Then** liefert die API das Vorhersage-Feld je Spiel als typisiertes absence-Objekt mit Enum no_prediction und deutschem Erklärtext (AR-11)
**And** die Zeile rendert kein Badge und keinen Fehler, der Slot füllt sich in Epic 5 ohne UI-Umbau

### Story 2.2: Spieldetail-Grundgerüst: Spielkopf, statusabhängige Tabs, H2H und Form

As a Scout,
I want von der Tagesliste ins Spieldetail springen und dort Spielkopf mit Kontext und Wetter, H2H und die aktuelle Form beider Teams sehen,
So that ich ein Spiel vor der tieferen Analyse schnell einordnen kann.

**Acceptance Criteria:**

**Given** die Tagesliste zeigt Spiele
**When** der Scout eine Spielzeile anklickt oder die fokussierte Zeile mit Enter öffnet (UX-DR17)
**Then** öffnet sich die korrekte Spieldetailseite unter deutscher Route mit der kanonischen game_id in der URL (FR-4, AR-5, AR-17)
**And** der Routenwechsel setzt den Dokumenttitel nach dem Schema "{Begegnung} · Spiele · Goalgebra" und Fokus/Announcement (UX-DR16)

**Given** ein Spiel mit vollständigen Kontextdaten im Snapshot
**When** die Spieldetailseite lädt
**Then** zeigt der Spielkopf Teams, Ergebnis bzw. Anstoßzeit, Wettbewerb, Spieltag, Datum und Stadion (FR-5)
**And** Wetter zum Anpfiff (Temperatur, Niederschlag, Wind) erscheint nur bei geocodiertem Stadion, sonst wird die Wetterzeile ohne Platzhalter und ohne Fehler ausgeblendet (FR-5)
**And** fehlende Wetterwerte trotz Geocode (Abruf fehlgeschlagen oder NULL) verhalten sich identisch zum nicht geocodierten Fall: Zeile ausgeblendet, Werte bleiben NULL und werden nie 0 (AR-11, AR-17)
**And** die Wetterdaten legt der Build je Spiel mit Geocode ab, Stadion-Geocodes liegen versioniert in configs/ (AR-19)

**Given** die Spieldetailseite eines anstehenden bzw. beendeten Spiels
**When** sie rendert
**Then** zeigt sie die Tabs Details, Statistiken, Aufstellungen und Vorhersage mit statusabhängigen Inhalten vor und nach Anpfiff, aktiver Tab mit 1px-Akzent-Unterkante (UX-DR9), Tabs per Pfeiltasten bedienbar (UX-DR17)
**And** der Vorhersage-Tab rendert eine typisierte Absenz (no_prediction) mit deutschem Erklärtext statt leerer Fläche (AR-11), die Tabs Statistiken und Aufstellungen nutzen bis zu den Stories 2.3 bis 2.5 dieselbe Absenz-Mechanik

**Given** beide Teams haben frühere Duelle im Snapshot
**When** der Details-Tab rendert
**Then** erscheinen mindestens die letzten 5 Duelle mit Datum und Ergebnis, soweit vorhanden (FR-11)
**And** bei weniger als 5 vorhandenen Duellen erscheinen nur die vorhandenen ohne Auffüllung, ganz ohne Duelle rendert das Panel als Gapbox mit Erklärung statt leerer Fläche (UX-DR3)

**Given** beide Teams haben zurückliegende Spiele im Snapshot
**When** der Details-Tab rendert
**Then** zeigt die aktuelle Form beider Teams die letzten 5 Spiele als Form-Chips S/U/N mit immer sichtbarem Buchstaben als zweitem Kanal neben der Farbe (FR-11, UX-DR12, UX-DR16)

**Given** eine unbekannte game_id in der URL
**When** die Spieldetailseite direkt aufgerufen wird
**Then** antwortet die API mit 404 als RFC-9457 problem+json (AR-11, AR-17) und das Frontend zeigt eine erklärende Nicht-gefunden-Ansicht
**And** eine registrierte game_id mit fehlenden Panel-Daten liefert 200 mit typisierten absence-Objekten je Panel (AR-11)

### Story 2.3: Chart-Basisschicht und Match-Statistiken mit Perioden-Filter

As an Analyst,
I want Match-Statistiken als Balken-Gegenüberstellung mit Perioden-Filter,
So that ich das Kräfteverhältnis eines Spiels auf einen Blick erfasse und nach Spielabschnitten differenzieren kann.

**Acceptance Criteria:**

**Given** das web-Package mit dem Token-Theme aus Epic 1
**When** die Chart-Basisschicht implementiert wird
**Then** entsteht eine eigene Komponentenbibliothek: Balken- und Linien-Charts als Recharts-Wrapper, Feature-Code importiert nie recharts oder d3 direkt (UX-DR11)
**And** die Schicht erzwingt zentral: Token-Theming beider Themes, tastatur-erreichbare Tooltips (nie hover-only), aria-label mit Kernaussage plus zugängliche Datentabelle, Legende plus Datenbasis-Angabe je Chart und Datenlücken als Linien-Unterbrechung (UX-DR11)
**And** Quellenangabe je Panel und StatsBomb-Attribution auf jeder Visualisierung mit StatsBomb-Daten sind Teil der Schicht (AR-19)
**And** Charts beziehen Rohreihen aus der API, nie Bilder (AR-11)

**Given** die per Inventur-Report festgelegten Statistik-Quellen (AR-21)
**When** ein Snapshot-Build läuft
**Then** legt die Pipeline Match-Statistik-Tabellen je Spiel und Periode im stats-Namensraum an (AR-3), jede Zeile mit Herkunfts-Spalte (AR-15)
**And** fehlende Kategorien und Perioden liegen als NULL vor, nie als 0 (AR-17)

**Given** ein beendetes Spiel mit Statistiken im Snapshot
**When** der Analyst den Statistiken-Tab öffnet
**Then** erscheint die Balken-Gegenüberstellung mit Ballbesitz, Schüssen, Schüssen aufs Tor, Ecken, Fouls und xG wo verfügbar (FR-7)
**And** fehlende Kategorien werden weggelassen statt mit 0 gefüllt (FR-7)
**And** xG trägt die ausgewiesene Quelle und mischt nie Quellen innerhalb einer Kennzahl (AR-15)

**Given** Statistiken liegen je Periode vor
**When** der Analyst einen Perioden-Filter-Chip wählt
**Then** bietet der Filter die Perioden gesamt, 1. Halbzeit und 2. Halbzeit an, wo die Datenlage sie hergibt, und die Gegenüberstellung aktualisiert sofort auf die gewählte Periode, der aktive Chip ist sichtbar markiert (FR-7, UX-DR8)
**And** liegen nur Gesamtwerte vor, zeigt der Filter ausschließlich "Gesamt" ohne tote Optionen

**Given** eine Liga ohne Match-Statistiken bzw. eine im letzten Refresh ausgefallene Statistik-Quelle
**When** der Statistiken-Tab öffnet
**Then** liefert die API ein absence-Objekt mit passendem Enum (not_covered bzw. source_failed) und deutschem Erklärtext (AR-11)
**And** das Panel rendert als Gapbox mit gestrichelter Border, zentrierter Erklärung ("Für diese Liga nicht verfügbar") und der Zeile "Verfügbar: …" statt Fehler oder Nullwerten (UX-DR3, NFR-3)

### Story 2.4: Event-Timeline und Momentum-Graph

As a Trainer,
I want den Spielverlauf als Event-Timeline und Momentum-Graph nachvollziehen,
So that ich Schlüsselmomente und Druckphasen eines Spiels schnell erkenne.

**Acceptance Criteria:**

**Given** die per Inventur-Report festgelegten Event-Quellen (AR-21)
**When** ein Snapshot-Build läuft
**Then** legt die Pipeline Event-Tabellen für Tore, Karten und Wechsel an, jede Event-Minute als Tupel aus Periode, Minute und Zusatzminute (AR-17)
**And** legt der Build die minimale core-Spieler-Tabelle an (kanonische player_id gemäß AR-5, Name), befüllt aus den Event-Quellen, erster Consumer sind die Spielername-Links der Timeline, unmappbare Akteure bleiben unmatched statt falsch zugeordnet (AR-5), Epic 3 reichert diese Tabelle nur an

**Given** ein beendetes Spiel mit Events im Snapshot
**When** der Details-Tab rendert
**Then** zeigt die Event-Timeline Tore (mit Schütze und Vorlage), Karten und Wechsel in korrekter Minutenreihenfolge inklusive Nachspielzeit im Format "45+2" (FR-6)
**And** Spielernamen verlinken auf die kanonische Profil-URL mit player_id (FR-6, AR-5)
**And** diese Story legt die Profil-Route als typisierte-Absenz-Platzhalterseite an (deutscher Erklärtext "Spieler-Profil folgt in einer späteren Ausbaustufe", AR-11, UX-DR3), sodass kein Link vor Epic 3 in einem nackten 404 endet und Epic 3 die Route ohne Umbau füllt
**And** Event-Typen sind zweikanalig kodiert (Symbol plus Text, Farbe nie alleiniger Träger) (UX-DR16)

**Abnahmeverantwortung:** Story 2.4 besitzt Timeline, generischen Graph-Consumer und Absenzverhalten. Story 10.3 besitzt exklusiv Shotmap-Ingest, finale Quellkaskade, Fallback-Berechnung, Kalibrierungsreport sowie Tor-/Karten-/Elfmeter-Marker. Beide Stories bleiben `done`; Story 2.4 setzt Epic 10 nicht rückwirkend voraus.

**Given** ein Spiel mit Momentum-Reihe
**When** der Details-Tab rendert
**Then** zeigt der Momentum-Graph die Spielzeit als Akzent-Tint-Fläche um die Nullachse mit Teamnamen-Labels und Tor-Markern (FR-8, UX-DR12)
**And** der Graph nutzt die Chart-Basisschicht aus Story 2.3 mit tastatur-erreichbaren Tooltips und Datenbasis-Angabe inklusive Herkunft (Quell-Momentum, Schüsse mit xG oder Schusszeitpunkte ohne xG) (UX-DR11)

**Given** ein Spiel ohne Quell-Momentum und ohne Schussdaten
**When** der Details-Tab rendert
**Then** wird die Momentum-Sektion ausgeblendet statt leer oder fehlerhaft zu rendern (FR-8)
**And** für die Timeline liefert die API ein absence-Objekt (not_covered bzw. source_failed) und das Panel rendert als Gapbox (AR-11, UX-DR3)
**And** bei anstehenden Spielen zeigt der Details-Tab den statusgerechten Vor-Anpfiff-Inhalt (H2H und Form) ohne leere Timeline (UX-DR9)

### Story 2.5: Pitch-Koordinatensystem, Spielfeld-Grafik und reale Aufstellungen

As a Scout,
I want Aufstellungen als Spielfeld-Grafik mit Formation, Startelf, Bank und Wechseln,
So that ich sehe, wer wo aufgestellt war und wie sich das Spiel personell entwickelt hat.

**Acceptance Criteria:**

**Given** Positions- und Formationsdaten unterschiedlicher Quellkonventionen
**When** die Pipeline sie ingestiert
**Then** konvertiert sie alle Koordinaten in das kanonische Pitch-Koordinatensystem: 105 × 68 Meter, Ursprung unten links, match-absolut, Angriffsrichtung als eigenes Feld (AR-14)
**And** die Konvertierung passiert ausschließlich beim Ingest, Serving und Frontend rechnen keine Quell-Konventionen um (AR-14)
**And** ergänzt der Ingest die core-Spieler-Tabelle aus Story 2.4 um Akteure und Rückennummern aus den Aufstellungsquellen, unmappbare Akteure bleiben unmatched (AR-5)

**Given** die Chart-Basisschicht aus Story 2.3
**When** die Spielfeld-Komponente gebaut wird
**Then** erweitert sie die Chart-Schicht um eine wiederverwendbare Pitch-Grafik über D3-Scales, Feature-Code importiert d3 weiterhin nicht direkt (UX-DR11)
**And** die pitch-Fläche nutzt die pitch- und pitch-line-Token, Spieler-Marker sind Kreise mit Rückennummer (einzige Kreis-Ausnahme), Team-Encoding zweikanalig: Heim gefüllt in accent, Auswärts offen mit Stroke, dazu Teamnamen-Legende, nie Team-Farben (UX-DR13)

**Given** ein beendetes oder laufendes Spiel mit realen Aufstellungsdaten im Snapshot
**When** der Scout den Aufstellungen-Tab öffnet
**Then** zeigt die Spielfeld-Grafik Formation und Startelf beider Teams auf ihren Positionen, dazu Bank und Wechsel mit Einwechselminute (FR-9)
**And** Spielernamen verlinken auf die kanonische Profil-URL mit player_id (AR-5), bis Epic 3 rendert sie über die Absenz-Platzhalterseite aus Story 2.4

**Given** es existiert noch kein SV-Rating (Epic 4)
**When** die Aufstellung rendert
**Then** liefert die API das Rating-Feld je Aufstellungs-Spieler als typisiertes absence-Objekt mit deutschem Erklärtext (AR-11)
**And** der Marker rendert ohne Rating-Chip, die Chip-Position am Marker ist gemäß UX-DR13 und UX-DR4 vorgesehen, sodass Epic 4 sie ohne UI-Umbau füllt

**Given** ein anstehendes Spiel
**When** der Aufstellungen-Tab öffnet
**Then** rendert statt einer Aufstellung eine typisierte Absenz (no_prediction) mit deutschem Erklärtext zur später folgenden Aufstellungs-Prognose (AR-11, UX-DR9)
**And** es erscheint weder eine leere Spielfeld-Grafik noch ein Fehler (UX-DR3)

**Given** eine Liga ohne Aufstellungsdaten
**When** der Aufstellungen-Tab öffnet
**Then** liefert die API absence not_covered und das Panel rendert als Gapbox mit "Für diese Liga nicht verfügbar" plus der Zeile "Verfügbar: …" (AR-11, UX-DR3)

### Story 2.6: Beispiel-Snapshot als kanonische Test-Fixture des Match-Centers

As a Betreiber (Robin),
I want einen Beispiel-Snapshot als regulären Voll-Build, der alle Match-Center-Inhalte abdeckt und als kanonische Test-Fixture eingebunden ist,
So that Tests, Quickstart und Demo auf demselben reproduzierbaren Datenstand laufen.

**Acceptance Criteria:**

**Given** die Beispiel-Snapshot-Mechanik aus Epic 1 (AR-4)
**When** der Beispiel-Snapshot gebaut wird
**Then** nutzt er die Beispiel-Snapshot-Mechanik aus Story 1.4 ohne zweite Implementierung: ein regulärer Voll-Build ohne Lizenz-Filter mit allen genutzten Quellen inklusive der gescrapten Bestände, denn das Repo ist privat, das Quellen-Filter-Profil bleibt als deferred Build-Fähigkeit für eine spätere Public-Stellung definiert und ungenutzt (AR-4)
**And** example.json markiert die Beispiel-Version analog active.json, einziger Schreiber ist die Pipeline-CLI (AR-3)
**And** er enthält je Match-Center-Feature mindestens einen Beleg-Fall: eine Tagesliste mit mehreren Wettbewerben, ein beendetes Spiel mit Events, Statistiken, Momentum und Aufstellung, ein anstehendes Spiel, ein Spiel im Status live mit Spielminute (reproduzierbar fixiert über zum Snapshot-Stichtag ingestierte In-Spiel-Daten ohne Endstand, datenstand-first gemäß Story 2.1, nie aus der Anstoßzeit abgeleitet) und ein Spiel mit Datenlücken je Absenz-Fall
**And** das Manifest weist Quellen, Stichtage und Schema-Version aus (AR-3)
**And** die kuratierte Repo-Kopie des Beispiel-Snapshots liegt unter seed/ und ist nie Build- oder Lese-Quelle zur Laufzeit, der Pipeline-CLI-Import aus Story 1.4 übernimmt und aktiviert sie bei leerem DATA_DIR über den Schema- und Manifest-Check statt eines DQ-Laufs, das Start-Script ruft den Import (AR-3, AR-4)
**And** der Leerzustand eines Tages ohne Spiele führt als primäre Aktion auf den jüngsten Spieltag im Datenstand (UX-DR14), sodass ein Scout aus dem Beispiel-Snapshot ohne Suchen zu gefüllten Ansichten kommt

**Given** die pytest-Suiten der Python-Member (AR-18)
**When** die Tests laufen
**Then** ist die seed-Kopie des Beispiel-Snapshots read-only geöffnet als kanonische Test-Fixture eingebunden (AR-18)
**And** Integrationstests decken die Match-Center-Endpoints gegen die Fixture ab: Tagesliste inklusive Tages-Bucketing, Spieldetail, Statistiken, Events, Momentum und Aufstellungen
**And** die Absenz-Verträge sind getestet: absence-Enums je Panel, 200 mit Absenz für registrierte IDs, 404 problem+json für unbekannte IDs (AR-11)

**Given** die App startet ohne Internetverbindung mit dem per Seed-Import aus seed/ übernommenen und aktivierten Beispiel-Snapshot (Mechanik aus Story 1.4)
**When** ein Scout Spielübersicht und Spieldetail öffnet
**Then** funktionieren beide Ansichten vollständig aus dem lokalen Snapshot (NFR-1)
**And** sie laden in unter 2 Sekunden (NFR-6)
**And** StatsBomb-Attribution und Quellenangaben je Panel sind auf den enthaltenen Visualisierungen sichtbar, sofern StatsBomb-Daten enthalten sind (AR-19)

## Epic 10: Spieler-Statistik-Datenschicht, Gefahren-Momentum und Quellen-Beobachtbarkeit

Nutzer sehen je Spieler und Spiel echte Statistik statt Platzhalter: Zweikämpfe, Pässe, Torschüsse, xG und xA, dazu jeden Schuss sekundengenau mit Position und Qualität, das Quell-Momentum für jedes gemappte Spiel statt für eine Handvoll gecachter Spiele (mit gekennzeichnetem schussbasiertem Fallback, wo der Graph fehlt), und ein Spielerfoto im Profilkopf. Der Betreiber sieht zum ersten Mal, was ein Build wirklich geholt hat: Sofascore steht mit eigenen Zeilen im Coverage-Report, jeder Lauf zählt seine Requests ins Manifest und ein unvollständiger Ingest fällt beim DQ-Gate durch, statt still ein halbes Spielerfeld zu liefern.

### Story 10.1: Beobachtbarer und resumierbarer Quellen-Backfill

As a Betreiber (Robin),
I want einen Quellen-Backfill, der seine Zuordnung persistiert, seinen Verbrauch protokolliert, bei einer Sperre die Quellen-Phase stoppt und dessen Unterdeckung das DQ-Gate rot färbt,
So that ein halb gelaufener Backfill als Fehlschlag sichtbar wird, statt als vollständiger Snapshot mit grünem Gate durchzugehen.

**Hinweis:** Diese Story präzisiert NFR-7 (neuer Wortlaut in Teil 1): cache-first, strikt sequenziell, mindestens 1 Sekunde Drossel, genau ein dokumentierter einmaliger Backfill je Quelle mit eigenem Budget, danach wieder Tagesbudget 400 Requests je Phase. Sie bricht die Regel nicht, sie schreibt sie so auf, wie das Projekt sie tatsächlich braucht. Der `missingPlayers`-Strip gehört vollständig hierher, weil der erste Backfill-Request in dieser Story rausgeht.

**Acceptance Criteria:**

**Given** ein Build-Lauf, der ein Spiel des Registers einer Sofascore-event-id zuordnet
**When** die Zuordnung über Datum und Teamnamen gefunden ist
**Then** schreibt die Snapshot-Phase sie als weitere Quelle in die bestehende `core.source_map_game` mit deren Spalten (source, source_entity_id, canonical_id, status, method, score), die heute nur espn führt, statt die Zuordnung im Speicher zu halten und am Laufende zu verwerfen (AR-5, AR-3)
**And** legt die Mapping-Phase die Tabelle wie bisher genau einmal an, die Snapshot-Phase hängt ihre Zeilen über denselben Writer an und legt sie nie ein zweites Mal an (AR-3, AR-5)
**And** liest jeder Folge-Lauf die Zuordnung zuerst aus `core.source_map_game` und fuzzt nur noch die Spiele, die dort fehlen (AR-5, AR-18)
**And** bleibt die Zuordnung über Rebuilds stabil, weil die kanonische game_id die Transfermarkt-ID ist und die Quell-ID daneben steht, nie an ihrer Stelle (AR-5)
**And** belegt pytest, dass ein zweiter Build mit unverändertem Cache dieselbe Zuordnung ohne einen einzigen Fuzzy-Vergleich reproduziert (AR-18).

**Given** ein Build-Lauf, der Sofascore-Endpunkte abruft (events/round, statistics, incidents, graph, lineups, shotmap)
**When** der Lauf endet
**Then** melden die Sofascore-Phasen ihre Felder über den bestehenden Inventur-Pfad (`reader` ist der Endpunkt, `field` die Spalte), sodass `meta.coverage` je Quelle, Endpunkt, Liga und Saison Zeilen mit Zeilenzahl und Füllgrad trägt und Sofascore dort erstmals überhaupt erscheint (FR-44, AR-16)
**And** führt `meta.sources` sofascore mit echten coverage_rows statt mit 0, und dieselbe Meldepflicht gilt für die Transfermarkt-Reader, die heute ebenfalls mit `coverage_rows = 0` dastehen, sodass keine Massenquelle mehr unbeobachtet läuft (FR-44, AR-16)
**And** trägt jede geschriebene stats-Zeile ihre Herkunfts-Spalte, damit Endpunkt und Quelle je Zeile rückverfolgbar bleiben (AR-15)
**And** rendert die Coverage-Matrix im Daten-Bereich die neuen Zeilen ohne UI-Änderung dreistufig voll, teilweise oder fehlt (FR-44, AR-16, UX-DR20).

**Given** ein abgeschlossener Lauf mit echten Netz-Requests
**When** das Manifest geschrieben wird
**Then** enthält es einen Request-Zähler je Quelle und Endpunkt (angefordert, aus Cache bedient, real übers Netz gegangen, durch Budget abgeschnitten) (AR-18, NFR-7)
**And** steht derselbe Verbrauch im Job-Log des Laufs, damit ein laufender Backfill vor dem Manifest beobachtbar ist (AR-18, AR-10)
**And** fließen die Budget-Werte als `meta.parameters` aus, weil sie ausschließlich in `configs/domain.yaml` stehen (AR-13)
**And** ist die Quelle mit ihren Endpunkten über den Registry-Vertrag aus Story 1.7 im Refresh-Framework angemeldet, der reguläre Refresh zieht sie inkrementell nach und die Refresh-Ansicht zeigt ihren Fortschritt, ihr Protokoll und den Einzel-Retry (FR-47, UX-DR20).

**Given** ein Backfill über das konfigurierte Fenster (Big-5, Saisons 2024/25 und 2025/26)
**When** der Backfill per Pipeline-CLI im Backfill-Modus startet
**Then** läuft er mit einem eigenen Backfill-Budget aus `configs/domain.yaml`, getrennt vom Tagesbudget des regulären Builds, das unverändert bei 400 Requests je Phase bleibt (NFR-7, AR-13)
**And** ruft er die Spiele in einer deterministischen, über Ligen und Saisons des Fensters verteilten Reihenfolge ab (Round-Robin über Liga × Saison, innerhalb stabil sortiert, kein `ORDER BY date DESC`), sodass eine Abbruch-Lücke sich gleichmäßig über das Fenster streut statt geschlossen an einem Ende zu liegen (AR-18)
**And** schreibt er alle N Spiele einen Fortschritts-Eintrag ins Job-Log mit verbrauchtem Budget, abgearbeiteten und offenen Spielen (AR-10, AR-18)
**And** läuft der Zugriff cache-first, strikt sequenziell je Quelle und mit mindestens 1 Sekunde Drossel, ohne jede Parallelisierung (NFR-2, AR-18)
**And** ist der Backfill mit Fenster, Endpunkten, erwarteter Request-Zahl und tatsächlichem Verbrauch im Repo dokumentiert (NFR-7, AR-18)
**And** ist ein zweiter Backfill über dasselbe Fenster ein reiner Cache-Lauf mit null Requests (NFR-2, AR-18).

**Given** eine lineups-Antwort, die einen `missingPlayers`-Block mit Ausfallgründen im Klartext und Spielernamen trägt (Gesundheitsdaten nach Art. 9 DSGVO)
**When** die Pipeline die Antwort in den Roh-Cache unter `data/raw/` schreibt
**Then** entfernt der Cache-Write den Block, bevor die Antwort auf Platte geht, das Feld erreicht den Rohbestand nie und kein Snapshot führt es (NFR-7, AR-4)
**And** belegt ein pytest gegen ein Fixture mit gefülltem `missingPlayers`, dass der geschriebene Cache-Eintrag das Feld nicht mehr trägt, und dieser Test läuft grün, bevor der erste Backfill-Request rausgeht (AR-18)
**And** wird ein bereits vorhandener Cache-Eintrag mit dem Feld beim nächsten Zugriff nachträglich bereinigt statt unangetastet gelassen (NFR-7, AR-4).

**Given** ein laufender Backfill, der auf einen Fehler der Quelle trifft
**When** die Quelle antwortet
**Then** unterscheidet der Fehlerpfad zwei Fälle: ein 404 auf ein einzelnes Spiel ist ein Einzelfall, geht in den Negativ-Cache und überspringt genau dieses Spiel. Ein 403 oder 429 ist eine Sperre und stoppt die Phase dieser Quelle sofort, ohne weiteren Request (NFR-7, AR-18)
**And** betrifft der Stopp nur diese Quelle, andere Quellen des Laufs laufen unabhängig weiter und es gibt keinen Gesamtabbruch, wie in Story 1.3 und Story 1.7 bereits festgelegt (FR-47, NFR-3)
**And** endet die gestoppte Phase mit klarem Status im Job-Log und im Manifest (Quelle, Endpunkt, Statuscode, Anzahl bis dahin erfolgreicher Requests, letztes vollständig geschriebenes Spiel), im deutschen Klartext (AR-10, AR-16)
**And** bleibt der Cache konsistent, weil eine abgebrochene Antwort nie halb geschrieben wird (AR-4).

**Given** ein zuvor bei 403 gestoppter Backfill
**When** derselbe Backfill-Befehl erneut startet
**Then** setzt er ohne Zusatzargument dort fort, wo er stand, weil die bereits abgerufenen Spiele über `core.source_map_game` und den Cache erkennbar sind und null Requests kosten (AR-5, NFR-2)
**And** verbraucht der Resume-Lauf sein Budget ausschließlich für die noch offenen Spiele (AR-18)
**And** belegt pytest gegen eine Fixture mit teilbefülltem Cache, dass ein Resume-Lauf für ein bereits abgerufenes Spiel keinen Request auslöst (AR-18).

**Given** ein Snapshot-Build, dessen Quell-Abdeckung je erwarteter Tabelle, Liga und Saison unter der Schwelle aus `configs/domain.yaml` liegt (etwa weil ein Backfill nach einer 403-Wand stoppte)
**When** die DQ-Checks laufen
**Then** meldet der Vollständigkeits-Check je Ziel-Tabelle (`stats.match_stats`, `stats.game_lineup`, `stats.player_match_stats`, `stats.game_shot`, `stats.game_momentum`), Liga und Saison einen kritischen Befund und das Gate ist rot, der Snapshot bleibt in Staging und der bisher aktive Snapshot unverändert nutzbar (FR-48, AR-3)
**And** nennt der Befundbericht die betroffene Tabelle, Liga, Saison, den Ist- und den Soll-Anteil in deutschem Klartext (FR-48, AR-16)
**And** liegen Schwelle, Ziel-Tabellen, Abdeckungsfenster und Schweregrad des Checks genau einmal in `configs/domain.yaml` und fließen als `meta.parameters` aus (AR-13)
**And** belegt pytest gegen eine Fixture mit künstlich halb gefüllter `stats.match_stats`, dass das Gate rot wird, wo es heute grün wäre (FR-48, AR-18).

**Given** eine Kombination aus Tabelle, Liga und Saison, die legitim nicht abgedeckt ist (Liga ohne Sofascore-Quelle wie L2 und L3, oder Saison außerhalb des konfigurierten Backfill-Fensters)
**When** der Vollständigkeits-Check darauf trifft
**Then** meldet er "nicht anwendbar" statt einen kritischen Befund, damit eine bekannte Absenz nie zum Fehlalarm wird und das Gate für 2021/22 bis 2023/24 nicht dauerhaft rot steht (FR-48, AR-11)
**And** erscheint dieselbe Absenz in der Coverage-Matrix als Gapbox mit Erklärung, nie als Fehler, leere Fläche oder Nullwert (UX-DR3, AR-11).

**Given** ein Alt-Snapshot, der vor dieser Story gebaut wurde und weder Request-Zähler im Manifest noch Sofascore-Zeilen in `meta.coverage` trägt
**When** API und Daten-Bereich ihn lesen
**Then** liefern sie die fehlenden Felder als typisiertes absence-Objekt mit Enum `not_covered` und deutschem Erklärtext, nie als 0 und nie als Fehler (AR-11)
**And** bleibt der Alt-Snapshot vollständig bedienbar, weil das Fehlen der neuen meta-Felder kein Schema-Bruch ist (AR-3, AR-11).

### Story 10.2: Spieler-Match-Statistik aus Sofascore-lineups mit deterministischer ID-Brücke

As an Analyst,
I want je Spiel und Spieler die vollständige Match-Statistik im Snapshot, sauber an die kanonische player_id gebrückt und strikt getrennt vom Sofascore-Referenz-Rating,
So that Epic 4 auf einer ehrlichen Feature-Basis rechnet und die Spielerfotos einen deterministischen Schlüssel haben.

**Hinweis:** Mit dieser Story ist die Referenz-Rating-Quelle für Story 4.2 ingestiert, der offene Punkt aus dem Readiness-Report vom 2026-07-11 ist geschlossen. Sie kostet null zusätzliche Requests, weil das Rating im selben Payload liegt wie die Feature-Zähler.

**Acceptance Criteria:**

**Given** die gehärtete Sofascore-Anbindung aus Story 10.1 (cache-first, Request-Budget, Resume, Quellen-Stopp bei 403 oder 429) und ein Spiel im abgedeckten Backfill-Fenster
**When** der Snapshot-Build die Lineup-Phase ausführt
**Then** holt sie `event/{id}/lineups` über den bestehenden endpunkt-agnostischen `_SofascoreClient`, ein Request je Spiel, strikt sequenziell, mit Drossel, Negativ-Cache für 404 und Verbrauchs-Protokollierung in Job-Log und Manifest (NFR-2, NFR-7, AR-18)
**And** entsteht die Tabelle `stats.player_match_stats` im stats-Namensraum, geschlüsselt über kanonische game_id und player_id (Transfermarkt-Anker), eine Zeile je Spieler und Spiel, mit allen gelieferten Ereigniszählern, Messgrößen und der xG-Familie (FR-20, AR-3, AR-5)
**And** trägt jede Zeile eine Herkunfts-Spalte mit Quelle, Endpunkt und Abrufzeitpunkt (AR-15)
**And** trägt jede Zeile ihre Positionsgruppe nach dem kanonischen 8er-Enum (TW, IV, AV, DM, ZM, OM, FL, ST), dessen Definition und Zuordnungsregel hier erstmals und genau einmal in `configs/domain.yaml` entsteht und als `meta.parameters` ausfließt (AR-13)
**And** greift der `missingPlayers`-Strip aus Story 10.1 bereits beim Cache-Write, kein Snapshot und kein Roh-Payload führt Ausfallgründe (NFR-7, AR-4)
**And** meldet die Phase ihre Coverage über den Inventur-Pfad nach `meta.coverage` je Liga und Saison, sodass der Bestand im Daten-Bereich sichtbar wird (FR-44, AR-16)
**And** prüft ein Duplikat-Check aus `configs/domain.yaml` das Ziel `stats.player_match_stats (game_id, player_id)`, sodass "eine Zeile je Spieler und Spiel" nicht nur behauptet, sondern belegt ist (FR-48, AR-13).

**Given** dasselbe lineups-Payload, das neben den Zählern auch das Sofascore-Spieler-Rating trägt
**When** der Build die Zeilen schreibt
**Then** landet das Sofascore-Rating ausschließlich in der eigenen Tabelle `stats.player_match_rating_ref`, physisch getrennt von `stats.player_match_stats` und von jeder Feature-View, und kostet null zusätzliche Requests, weil es im selben Payload liegt (FR-30, AR-15)
**And** verbietet ein Test, dass eine Spalte aus `stats.player_match_rating_ref` in einer Feature-View referenziert wird, und schlägt fehl, sobald eine Feature-View sie joint (AR-15, AR-18)
**And** steht die Begründung in der Spec: Sofascores Verteidiger-Rating hängt am Gegentor des Teams (Spearman rho gegen Gegentore: -0,60 bei IV, -0,57 bei AV, -0,54 bei TW, aber nur -0,06 bei ST), ein darauf trainiertes Modell lernt bei fast der Hälfte aller Feldspieler primär das Spielergebnis zu lesen, deshalb ist die Referenz ausschließlich Vergleichsmaßstab für den Validierungs-Report aus Story 4.2 und nie Trainingssignal (FR-30).

**Given** ein Spiel mit Sofascore-Lineup und der zugehörigen Transfermarkt-Aufstellung in `stats.game_lineup`
**When** die ID-Brücke läuft
**Then** greifen zwei deterministische Wege: die Mapping-Ressource `raw/reep/people.csv` mit der Spalte `key_sofascore` (der Ingest-Select wird von 6 Spalten auf die dafür nötigen erweitert) und der Join über (game_id, Seite, Trikotnummer) gegen `stats.game_lineup` (FR-46, AR-5)
**And** ist der Fall automatisch gemappt, wenn beide Wege übereinstimmen, ohne Nutzer-Interaktion (FR-46)
**And** gilt der Treffer, wenn nur einer der Wege einen liefert, weil beide deterministisch sind, und die Zeile vermerkt, über welchen Weg sie gebrückt wurde (AR-5, AR-15)
**And** ist der Fuzzy-Fallback aus FR-46 auf diesem Pfad bewusst nicht zugelassen, weil zwei deterministische Wege existieren, unmappbare Spieler bleiben unmatched (FR-46, AR-5).

**Given** ein Spieler, bei dem `key_sofascore` und der Trikotnummern-Join auf verschiedene kanonische player_ids zeigen, oder eine Trikotnummer, die in derselben Aufstellung doppelt vorkommt
**When** die ID-Brücke den Fall auflöst
**Then** gewinnt kein Weg still, der Fall geht als unsicherer Kandidat in die Prüf-Queue aus Story 1.6 und die betroffene Statistik-Zeile bleibt bis zur Entscheidung unmatched statt falsch zugeordnet (FR-46, AR-5, AR-6)
**And** zeigt die Prüf-Queue die Quellenwerte beider Wege nebeneinander. Die Entscheidung liegt append-only im Nutzer-Store, den der nächste Build read-only liest und der beide Wege überstimmt (AR-6, UX-DR20)
**And** bleibt ein Spieler ohne `key_sofascore` und ohne Trikotnummer im Quell-Payload unmatched, seine Statistik-Zeile wird verworfen statt geraten. Der Mapping-Report weist den Anteil aus (FR-46, AR-5, AR-16).

**Given** den gemessenen Zero-vs-NULL-Vertrag der Quelle (das statistics-Dict ist sparse)
**When** der Ingest eine Zeile schreibt
**Then** gilt die in `configs/domain.yaml` als einzige Quelle hinterlegte Spalten-Klassifikation, die als `meta.parameters` ausfließt (AR-13, AR-17 in der neuen Fassung): R1 Ereigniszähler (totalPass, totalShots, duelWon, totalTackle und die übrigen Zähler) fehlen im Payload genau dann, wenn ihr wahrer Wert 0 ist, also wird fehlend zu 0. R2 Messgrößen (kilometersCovered, topSpeed) sind bei Fehlen unbekannt, also NULL. R3 die xG-Familie ist 0, wenn der Spieler in einer xG-tragenden Saison keinen Schuss hatte, und NULL, wenn die Saison kein xG trägt
**And** steht keine R1-Spalte je als `target` in `dq.null_semantics`, weil deren hoher Null-Anteil der wahre Wert ist, und ein pytest erzwingt, dass die Schnittmenge aus `dq.null_semantics.targets` und den R1-Spalten leer bleibt (FR-48, AR-13, AR-18)
**And** belegt ein pytest gegen ein Fixture mit fehlenden Keys aus allen drei Klassen die Regel je Klasse, und ein zweiter Test schlägt fehl, sobald eine neue Spalte ohne Klassen-Zuordnung in `configs/domain.yaml` auftaucht (AR-17, AR-18).

**Given** ein Spiel aus einer Saison, die bei der Quelle kein xG trägt (verifiziert für 2021/22)
**When** der Build die Zeilen dieser Saison schreibt
**Then** sind alle Spalten der xG-Familie NULL statt 0, denn NULL heißt unbekannt (AR-17)
**And** trägt jede Zeile eine Spalte, die ihre Datenbasis kennzeichnet (mit xG oder ohne xG), sodass kein Downstream-Feature xG-tragende und xG-freie Saisons still vermischt (AR-15)
**And** filtert eine Feature-View, die xG braucht, über diese Spalte und weist die ausgeschlossenen Saisons im Feature-Report aus, statt sie unsichtbar zu verlieren (AR-15, AR-16).

**Given** die geschriebene `stats.player_match_stats` und das Positionsgruppen-Enum
**When** der Build die Feature-Schicht anlegt
**Then** entstehen die Feature-Views je Positionsgruppe als benannte Snapshot-Views mit Herkunfts-Spalte je Zeile, News-Daten sind dort nicht referenzierbar und xG-Quellen werden innerhalb eines Features nie gemischt (AR-15)
**And** liegen die Pool-Definitionen (Liga × Saison × Positionsgruppe) genau einmal in `configs/domain.yaml` und fließen als `meta.parameters` aus, Rating, Rollen, Similar und Radar lesen sie unverändert und definieren sie nie ein zweites Mal (AR-13)
**And** bricht ein Test den Build, wenn eine Feature-View eine Spalte aus `stats.player_match_rating_ref` oder eine Ergebnisgröße von der Sperrliste (Gegentore, Tordifferenz, Endstand und Ableitungen) referenziert (AR-15, AR-18).

**Given** ein Spiel im Snapshot, für das kein Lineup-Payload vorliegt, etwa weil die Quelle das Spiel nicht kennt (404) oder der Backfill es noch nicht erreicht hat
**When** die API die Spieler-Statistik dieses Spiels liefert
**Then** antwortet sie mit 200 und einem absence-Objekt (Enum `not_covered` bei 404 der Quelle, `source_failed` bei gestoppter Phase) mit deutschem Erklärtext, nie mit Fehler und nie mit 0-Werten (AR-11, AR-17)
**And** rendert das Frontend die betroffene Stelle als Gapbox mit zentrierter Erklärung und "Verfügbar: …"-Zeile, die übrigen Panels des Spieldetails bleiben unberührt (NFR-3, UX-DR3)
**And** prüft der Vollständigkeits-Check aus Story 10.1 `stats.player_match_stats` gegen die Menge der beendeten Spiele im Abdeckungsfenster und meldet eine Lücke oberhalb der Schwelle aus `configs/domain.yaml` als Befund, sodass ein halb gefüllter Bestand nicht mit grünem Gate durchrutscht (FR-48, AR-13).

**Given** ein Einwechselspieler mit weniger Einsatzminuten als die Rating-Minuten-Schwelle aus `configs/domain.yaml` (20 Minuten laut FR-28)
**When** der Build seine Zeile schreibt
**Then** wird die Zeile vollständig geschrieben, denn die Roh-Statistik ist unabhängig von der Rating-Eignung, und trägt ein Flag, das sie unterhalb der Schwelle markiert (FR-20, AR-13)
**And** filtern die Feature-Views für Epic 4 über dieses Flag, statt die Schwelle erneut zu hardcoden, die Schwelle steht genau einmal in `configs/domain.yaml` und fließt als `meta.parameters` aus (AR-13)
**And** zählt die Aggregation auf Saison-Ebene die Zeile bei den Einsatzminuten mit und lässt sie bei p90-Kennzahlen unterhalb der Schwelle heraus, die Regel steht in `configs/domain.yaml` (AR-13).

**Given** `raw/reep/players.csv.gz` mit gefülltem Geburtsdatum und der heutige Ingest, der bei 0 von 7.989 Spielern ein `date_of_birth` schreibt
**When** der Ingest läuft
**Then** ist der Bug in `_ensure_date` behoben (das per `try_parse_dates` erzeugte Datetime wird nicht mehr über `cast(Utf8)` und `str.to_date(format="%Y-%m-%d")` zu NULL zerlegt) und das Geburtsdatum ist für die Spieler gefüllt, für die die Quelle es trägt (FR-46, AR-17)
**And** belegt ein pytest gegen ein Fixture mit einer Datetime-Spalte und einer String-Spalte beide Pfade und schlägt fehl, sobald wieder NULL herauskommt (AR-18)
**And** sind `height_in_cm` und `foot` zusätzlich im Select und stehen als Soft-Facts im core-Namensraum bereit, jeder Wert außerhalb der Quell-Coverage bleibt NULL (FR-18, AR-17)
**And** weist der Mapping-Report die Match-Rate vor und nach dem Fix aus, weil das Geburtsdatum im Fuzzy-Fallback das Gewicht 0,20 trägt und der Fix die Mapping-Qualität hebt (FR-46, AR-16).

**Given** ein aktiver Snapshot aus der Zeit vor dieser Story, der `stats.player_match_stats` und `stats.player_match_rating_ref` nicht führt
**When** die API ihn lädt und eine Spieler-Statistik angefragt wird
**Then** entscheidet der Schema-Versions-Kontrakt in `core`: bei inkompatibler Version verweigert die API definiert mit deutscher Klartext-Meldung, bei kompatibler Version antwortet sie mit einem absence-Objekt (Enum `not_covered`) statt mit 500 oder 0-Werten (AR-3, AR-11)
**And** bleibt der Beispiel-Snapshot aus Story 2.6 als Fixture gültig, bis ein Build ihn mit den neuen Tabellen neu erzeugt (AR-4).

### Story 10.3: Schussdaten, flächendeckendes Quell-Momentum und Tor-Art

As a Trainer,
I want das Momentum für jedes gemappte Spiel, jeden Schuss mit xG im Snapshot und korrekt ausgewiesene Tor-Arten,
So that ich Spielverläufe und Chancenqualität ablesen kann, ohne dass eine Formel ohne Datenbasis sie erfindet.

**Hinweis:** Die Produktentscheidung vom 2026-07-12 (Sofascore-graph primär) bleibt bestehen und Story 2.4 bleibt done. Diese Story besitzt exklusiv Shotmap-Ingest, finale Momentum-Quellkaskade, Fallback-Berechnung, Kalibrierungsreport sowie Tor-/Karten-/Elfmeter-Marker; Story 2.4 bleibt der generische UI-Consumer. Ein echtes eigenes Momentum bräuchte Ballbesitz und Ballposition je Sekunde. Sofascore erhebt diese Daten intern und exponiert nur die fertige Kurve, öffentlich gibt es sie allein bei WhoScored als Opta-Event-Feed (Selenium, rund 52 Stunden Backfill, bewusst nicht Teil dieses Epics). Die schussbasierte Kurve erklärt rund 30 Prozent der Varianz des Quell-Graphen (gemessen an 10 Spielen, in-sample) und ist deshalb Fallback, nie Ersatz. Die alte Event-Formel (r = +0,127 gegen Rauschboden +0,089) wird ersatzlos gelöscht.

**Acceptance Criteria:**

**Given** die Sofascore-event-id je Spiel aus `core.source_map_game` (Story 10.1) und den bestehenden endpunkt-agnostischen Client
**When** ein Snapshot-Build läuft
**Then** lädt die Pipeline `event/{id}/shotmap` cache-first mit genau einem Request je Spiel und legt die Schüsse in der neuen Tabelle `stats.game_shot` ab (FR-21, AR-3, NFR-7)
**And** stehen je Schuss xg, xgot, Minute und Sekunde aus timeSeconds, Situation, Körperteil, Schussart, Ergebnis, kanonische player_id, Heim-Auswärts-Flag und die Herkunfts-Spalte (FR-21, AR-15)
**And** werden die Quell-Koordinaten (playerCoordinates, goalMouthCoordinates) ausschließlich beim Ingest in das kanonische Pitch-System 105 × 68 Meter mit Angriffsrichtung als eigenem Feld umgerechnet, die Quell-Konvention verlässt die Pipeline nie (AR-14)
**And** prüft ein Duplikat-Check aus `configs/domain.yaml` das Ziel `stats.game_shot` auf seinem Schlüssel (FR-48, AR-13)
**And** ist damit der offene AR-21-Punkt zur xG-Quelle entschieden: xG kommt aus der Sofascore-shotmap, kein StatsBomb, kein Quellenmix innerhalb eines Features, und Story 3.5 baut ihre Shotmap auf `stats.game_shot` statt auf einer offenen Quellenfrage auf (AR-15, AR-21).

**Given** die Sofascore-event-id je Spiel aus `core.source_map_game` und das Backfill-Fenster
**When** der Backfill oder ein regulärer Build läuft
**Then** lädt die Pipeline `event/{id}/graph` cache-first mit genau einem Request je Spiel und `stats.game_momentum` trägt das Quell-Momentum als Primärquelle je gemapptem Spiel, unverändert übernommen, positiv gleich Heim (FR-8, AR-15, NFR-7)
**And** zählt der graph-Endpunkt im Request-Zähler und im Backfill-Budget aus Story 10.1 mit (AR-18)
**And** ist die Momentum-Abdeckung Teil des Vollständigkeits-Checks je Liga und Saison innerhalb des Backfill-Fensters (FR-48, AR-13).

**Given** ein gemapptes Spiel ohne Quell-Graph (Abruf fehlgeschlagen, Budget erschöpft oder von der Quelle nicht abgedeckt)
**When** die Pipeline die Momentum-Reihe berechnet
**Then** rechnet sie als Fallback das Gefahren-Momentum aus `stats.game_shot`: je Schuss ein kausaler Impuls mit exponentiellem Nachhall, S(m) gleich Summe über w_e mal exp(-ln2 mal (m - t_e) / halbwertszeit_minuten) für t_e kleiner gleich m, Ausgabe M(m) gleich 100 mal tanh(glaettung(S)(m) / skala), positiv gleich Heim (FR-8)
**And** liegen alle Parameter genau einmal in `configs/domain.yaml` unter der bestehenden `momentum`-Sektion mit deutschen Keys (`halbwertszeit_minuten`, `glaettung_minuten`, `skala`, `gewichte.schuss_basis`, `gewichte.xg`, `gewichte.tor`, `gewichte.wechsel`, `gewichte.rote_karte_shift`, `gewichte.rote_karte_aktiv`) und fließen als `meta.parameters` aus, kein Wert steht im Code (AR-13)
**And** stehen `gewichte.tor` und `gewichte.wechsel` bewusst auf 0: der Torschuss trägt über sein hohes xG ohnehin maximal, ein zusätzlicher Tor-Impuls verschlechtert die Korrelation gegen den Referenzgraphen messbar (0,517 mit gegenüber 0,537 ohne), Tore gehören in die Marker und nicht in die Kurve (FR-8)
**And** liegt `gewichte.rote_karte_shift` als Level-Shift zum Gegner mit dem Startwert 0,8 vor, ist aber über `gewichte.rote_karte_aktiv: false` abgeschaltet, weil die Probe zu wenige rote Karten enthielt. Der Schalter wird erst nach dem Güte-Lauf dieser Story scharf gestellt (AR-13)
**And** deckt die Reihe die gesamte Spielzeit inklusive Nachspielzeit ab, es gibt keine blinden Minuten und die Marker liegen zeitlich innerhalb der Spielzeit (Plausibilitäts-Test)
**And** wird die alte Event-Formel (Tor, Karte, Wechsel) ersatzlos entfernt, kein Pfad fällt still auf sie zurück (FR-8).

**Given** `stats.game_momentum` als vorberechnetes Snapshot-Artefakt (AR-8)
**When** der Build die Quelle je Spiel wählt
**Then** trägt jede Reihe eine Datenbasis-Spalte mit den Werten sofascore_graph, schuss_xg oder schuss_zahl, dazu die Herkunfts-Spalte je Reihe (AR-15)
**And** fällt die Reihenfolge der Quellwahl im Build und nicht zur Laufzeit (AR-8): sofascore_graph vor schuss_xg vor schuss_zahl.

**Given** ein Spiel im Fallback-Pfad, dessen Saison bei der Quelle kein xG trägt (verifiziert für 2021/22, betrifft 1.826 von 8.908 Spielen)
**When** die Pipeline das Fallback-Momentum berechnet
**Then** fällt sie auf die reinen Schusszeitpunkte zurück, jeder Schuss trägt `gewichte.schuss_basis`, und die Datenbasis-Spalte steht auf schuss_zahl (FR-8, AR-15)
**And** ist die xg-Spalte in `stats.game_shot` für diese Spiele NULL und nie 0, weil unbekannt nicht null bedeutet (AR-17)
**And** zeigt der Null-Anteils-Check nie auf die xG-Spalte einer Saison ohne xG, sondern respektiert den Zero-vs-NULL-Vertrag aus Story 10.2 (FR-48, AR-13).

**Given** ein Spiel ohne Quell-Graph und ohne Shotmap
**When** der Build läuft und der Details-Tab rendert
**Then** wird die Momentum-Sektion ausgeblendet, wie FR-8 und der bestehende API-Vertrag es festlegen (momentum null heißt Sektion ausblenden, keine Absence), es entsteht weder eine leere Fläche noch ein Fehler (FR-8, AR-11, NFR-3)
**And** führt das nie zu einer stillen Rückkehr zur alten Event-Formel (FR-8).

**Given** die 343 Spiele, für die der Quell-Graph bereits im Cache liegt und deren Shotmaps der Backfill ohnehin holt (null zusätzliche Requests)
**When** der Fallback-Güte-Lauf startet
**Then** misst er die schussbasierte Kurve gegen den Quell-Graphen mit temporalem Split und festem Seed, Parameter werden ausschließlich auf dem Trainingsteil gefittet und ausschließlich auf dem Holdout bewertet (NFR-4)
**And** landet das Ergebnis als strukturierte Snapshot-Tabelle `stats.momentum_calibration` (Split, Spielzahl, Spearman, Pearson, Vorzeichen-Übereinstimmung, Lag-Maximum, Parametersatz), nicht als Notebook und nicht als Markdown-Notiz (AR-16, AR-18)
**And** ist der Report die dokumentierte Güte-Aussage für die Datenbasis-Zeile des Fallbacks und keine Umschalt-Automatik: die Primärquelle bleibt der Quell-Graph unabhängig vom Ergebnis (FR-8).

**Given** eine Momentum-Reihe
**When** der Details-Tab rendert
**Then** weist die Datenbasis-Zeile die tatsächlich genutzte Quelle je Spiel aus (Quell-Momentum, Schüsse mit xG oder Schusszeitpunkte) (FR-8, AR-19, UX-DR11)
**And** trägt der Fallback den ehrlichen Titel "Gefahren-Momentum" und nennt die Grenze im Klartext: Druckphasen ohne Abschluss bleiben unsichtbar, und Ecken sind zeitpunktgenau gar nicht verfügbar, weil die Quelle sie nur als Halbzeit-Aggregat führt (UX-DR11, NFR-3)
**And** nutzt der Graph weiter die Chart-Basisschicht aus Story 2.3 mit tastatur-erreichbarem Tooltip und zugänglicher Datentabelle (UX-DR11).

**Given** Tore, Elfmeter und Karten zu einem Spiel mit Momentum-Reihe
**When** der Momentum-Graph rendert
**Then** liegen die Marker in eigenen Spuren über und unter der Chart-Fläche statt als Punkt auf der Balkenspitze, sie verschwinden nie im Balken (FR-8, UX-DR12)
**And** ist jeder Marker zweikanalig kodiert (Icon plus Position in der Team-Spur plus Text im Tooltip, Farbe nie alleiniger Träger), die Icons kommen aus lucide, kein Emoji (UX-DR16)
**And** erscheinen Karten überhaupt erstmals im Graphen, Elfmeter sind vom regulären Tor unterscheidbar (FR-6, FR-8).

**Given** die vorhandenen Roh-Events (Sofascore-incidentClass mit penalty und ownGoal, Transfermarkt-description mit den Mustern "Penalty" und "Own-goal")
**When** ein Snapshot-Build läuft
**Then** trägt `stats.game_event` die neue Spalte `tor_art` mit den Werten regular, elfmeter und eigentor, gefüllt ohne einen einzigen zusätzlichen Request (FR-6, AR-15)
**And** wird ein Eigentor nicht länger als Tor des Schützen gezählt, das repariert die 751 Tor-Zeilen von 25.033, in denen der Torschütze heute im Lineup des Gegners steht und damit jede Spielerstatistik verfälscht (FR-6)
**And** ist die Herkunft der Tor-Art je Zeile ausgewiesen (Sofascore-incidentClass oder TM-description), die Quellen werden innerhalb der Spalte nie gemischt, sondern nach Vorrang gewählt (AR-15)
**And** prüft ein Regressionstest an einem bekannten Eigentor-Spiel aus dem Beispiel-Snapshot, dass das Tor dem profitierenden Team und nicht dem Schützen als Torerfolg zugerechnet wird (FR-6, AR-18).

**Given** ein Spiel mit Eigentor im Snapshot
**When** die Event-Timeline rendert
**Then** erscheint das Eigentor als eigener Event-Typ mit Zusatz "Eigentor" beim Schützen, das Tor zählt für das gegnerische Team im Spielstand (FR-6, UX-DR16)
**And** trägt ein Elfmetertor den Zusatz "Elfmeter", zweikanalig über Icon und Text (FR-6, UX-DR16)
**And** bleibt die Timeline bei fehlender `tor_art` (Alt-Snapshot ohne die neue Spalte) funktionsfähig und rendert das Tor als regular, ohne zu brechen (AR-11).

### Story 10.4: Spielerfotos, volle Team-Statistiken und kompakte Aufstellung

As a Scout,
I want Spielerfotos an den Aufstellungs-Markern, den vollen Satz Team-Statistiken und ein Spielfeld in lesbarer Größe,
So that ich Spieler auf einen Blick wiedererkenne, das Kräfteverhältnis eines Spiels vollständig statt in sechs Kategorien lese und die Aufstellung ohne Scrollen erfasse.

**Hinweis:** Diese Story zieht den Owner-Entscheid "Spielerfotos ja" in FR-18, UX-DR19 und AR-12 nach (neue Wortlaute in Teil 1). Der Initialen-Avatar bleibt der dokumentierte Fallback für fehlende Quell-ID, Ladefehler und Offline-Betrieb. Der Entscheid steht datiert und begründet im Spec Change Log, er wird nicht still gemacht.

**Acceptance Criteria:**

**Given** die Sofascore-Spieler-ID liegt aus dem lineups-Ingest von Story 10.2 je Aufstellungs-Zeile im Snapshot (sie fällt dort ohne eigenen Request an)
**When** die Pipeline den Snapshot baut und die API die Aufstellung ausliefert
**Then** enthält die Response je Spieler die Sofascore-Spieler-ID als eigenes Feld, mehr nicht (keine Bild-URL, kein Bild-Blob), das Frontend setzt sie in das URL-Template aus `meta.parameters` ein und lädt das Bild direkt im Browser des Nutzers (verifiziert: 200, image/webp, ca. 4,2 KB, `access-control-allow-origin: *`, `cache-control: max-age=86400`) (FR-18, AR-11, AR-13)
**And** gibt es keinen Bild-Proxy, keinen Server-seitigen Bild-Fetch und keinen eigenen Bild-Cache, kein einziges Byte Bilddaten liegt im Repo, im Snapshot oder unter `seed/`, weitergegebene Artefakte bleiben bildfrei (AR-12 in der neuen Fassung, AR-19)
**And** weist der Request-Zähler im Manifest für dieses Feature null zusätzliche Sofascore-Requests im Build aus, das Tagesbudget aus Story 10.1 bleibt unberührt (AR-18, NFR-7)
**And** steht das Feld auf NULL, wenn die Sofascore-ID fehlt, nie auf 0 oder Leerstring (AR-17).

**Given** ein Spieler mit Sofascore-ID in der Aufstellung oder im Profilkopf
**When** die Ansicht rendert
**Then** zeigt der Avatar das Spielerfoto in der Ziel-Geometrie des bisherigen Initialen-Avatars, mit fester Box, `loading="lazy"` und deutschem alt-Text aus dem Spielernamen (FR-18, UX-DR16)
**And** ersetzt das Foto den Platzhalter maßgleich, es entsteht weder beim Laden noch beim Fehlschlag ein Layout-Sprung (UX-DR14)
**And** bleibt der Avatar Hairline-gerahmt im Radius-Band, keine neue Elevation, keine Deko-Animation beim Laden (UX-DR17, UX-DR19).

**Given** ein Spieler ohne Sofascore-ID, weil sein Spiel keinen Lineup-Payload hat oder er in der ID-Brücke aus Story 10.2 unmatched blieb
**When** die Aufstellung oder der Profilkopf rendert
**Then** rendert der bestehende Initialen-Avatar als Fallback, ohne Bild-Request, ohne Absenz-Panel und ohne Lücke im Marker (FR-18, UX-DR19)
**And** bleibt die Aufstellung vollständig, ein fehlendes Foto degradiert nie den Spieler-Marker, den Namen oder die Rückennummer (NFR-3).

**Given** das Bild lädt nicht (App offline gemäß NFR-1, Netzfehler, 403 oder 404 von der Bild-URL)
**When** der Browser den Fehler meldet
**Then** schaltet der Avatar per `onError` auf den Initialen-Avatar um, es erscheint kein kaputtes Bild-Symbol, keine Fehlermeldung und kein Retry-Sturm (NFR-3, UX-DR14)
**And** funktionieren Aufstellung, Profilkopf und der gesamte Rest der Seite ohne Internetverbindung vollständig aus dem lokalen Snapshot, das Foto ist bewusst der einzige Inhalt, der Netz braucht, und sein Ausfall ist folgenlos (NFR-1, AR-12).

**Given** die statistics-JSONs liegen für 997 Spiele bereits im Quell-Cache (bis zu 47 Kategorien in der Periode gesamt, rund 37 je Halbzeit), `parse_statistics_rows` liest davon heute 6
**When** der Snapshot-Build läuft
**Then** parst die Pipeline alle verfügbaren Kategorien je Periode aus dem Cache, ohne einen einzigen zusätzlichen Netz-Request (FR-7, AR-18)
**And** steht die Auswahl der ausgelieferten Kategorien samt ihrer Gruppierung nach den sieben Quell-Gruppen (Spielübersicht, Schüsse, Angriff, Pässe, Zweikämpfe, Defensive, Torwart) genau einmal in `configs/domain.yaml` und fließt als `meta.parameters` aus, keine Kategorien-Liste als Konstante im Code (AR-13)
**And** trägt jede Statistik-Zeile die Herkunfts-Spalte, fehlende Kategorien und Perioden liegen als NULL vor, nie als 0 (AR-15, AR-17).

**Given** ein beendetes Spiel mit vollem Statistik-Bestand im Snapshot
**When** der Scout den Statistiken-Tab öffnet und die Perioden-Filter-Chips aus Story 2.3 nutzt
**Then** erscheinen die Kategorien in benannten Gruppen statt als eine lange Liste, die Balken-Gegenüberstellung und der Perioden-Filter bleiben die Komponenten aus Story 2.3 ohne zweite Implementierung (FR-7, UX-DR8, UX-DR11)
**And** werden nur tatsächlich vorhandene Kategorien gerendert, keine wird mit 0 gefüllt, und jedes Panel trägt Quellenangabe und Datenbasis (FR-7, AR-19)
**And** erscheint eine Kategorie, die nur als Gesamtwert vorliegt, unter "Gesamt" und nicht als tote Option in den Halbzeit-Filtern (FR-7, UX-DR8).

**Given** ein Viewport von 1920px, das Spielfeld trägt heute `aspect-[105/68] w-full` ohne Deckel und wird über 1000px hoch
**When** der Scout den Aufstellungen-Tab öffnet
**Then** deckelt die Pitch-Komponente ihre Breite auf die Arbeitsbreite von etwa 1280px und zentriert das Feld, das Seitenverhältnis 105 zu 68 und das kanonische Pitch-Koordinatensystem bleiben unverändert (AR-14, UX-DR13, UX-DR18 in der neuen Fassung)
**And** trägt das Aufstellungs-Skeleton denselben Deckel in derselben Ziel-Geometrie, sodass beim Übergang von Skeleton zu Feld kein Layout-Sprung entsteht (UX-DR14, UX-DR18)
**And** bleibt die Darstellung unter etwa 1024px einspaltig und scrollt horizontal ausschließlich im eigenen Container, nie die Seite (UX-DR18).

**Given** ein beendetes Spiel mit Karten und Wechseln, deren Events bereits im selben API-Response liegen wie die Aufstellung
**When** die Spielfeld-Grafik rendert
**Then** trägt der Spieler-Marker seine Karten- und Wechsel-Icons, das Frontend joint die Events über die player_id ohne API-Änderung und ohne zweiten Request (FR-6, FR-9, AR-5)
**And** sind die Marker-Icons zweikanalig kodiert (Symbol plus deutscher aria-Text mit Minute im Format "45+2", Farbe nie alleiniger Träger), Ein- und Auswechselminute stehen am jeweiligen Spieler (UX-DR13, UX-DR16, AR-17)
**And** bleibt der Rating-Chip-Slot am Marker die typisierte Absenz aus Story 2.5 mit deutschem Erklärtext, diese Story füllt ihn nicht, Epic 4 füllt ihn ohne UI-Umbau (AR-11, UX-DR13).

**Given** ein aktiver Snapshot aus der Zeit vor dieser Story, der weder die Sofascore-Spieler-ID an der Aufstellung noch die erweiterten Statistik-Kategorien führt
**When** Aufstellungen-Tab und Statistiken-Tab rendern
**Then** liefert die API die Foto-ID als NULL und die fehlenden Kategorien gar nicht, der Initialen-Avatar greift und die bekannten sechs Kategorien rendern unverändert (AR-11, AR-17)
**And** entsteht kein Fehler, kein 0-Wert und keine leere Kategorie-Gruppe, der Alt-Snapshot bleibt vollständig bedienbar (AR-3, UX-DR3).

## Epic 3: Goalgebra Scout Basis — Spieler-Profil und Suche — GESTRICHEN

> **GESTRICHEN am 2026-07-30, Entscheid Robin (Correct Course).** Das Projekt ist eine Machbarkeitsstudie zu Goalgebra Vision, dieser Umfang leistet dazu keinen Beitrag. Gestrichen, nicht verschoben (Streichungs-Regel des Correct Course vom 2026-07-26). Der Text bleibt als Beleg des geplanten und bewusst aufgegebenen Umfangs liegen, die Einträge sind aus dem Rumpf von sprint-status.yaml entfernt. Beleg: planning-artifacts/sprint-change-proposal-2026-07-30.md.

Nutzer finden Spieler diakritik-tolerant mit Filtern und sortierbarer Ergebnisliste und lesen vollständige Profile: Bio und Soft-Facts, Marktwert-Historie mit Transfer-Markern, Saison-Statistiken mit Match-Log, Heatmap/Shotmap und Transferhistorie mit dreiwertiger Ablöse.

### Story 3.1: Spieler-Profilseite mit Profilkopf, Soft-Facts und Absenz-Slots

As a Scout,
I want für jeden Spieler eine Profilseite mit Bio und Soft-Facts,
So that ich Eckdaten wie Verein, Alter, Vertrag und Marktwert auf einen Blick erfassen und einordnen kann.

**Acceptance Criteria:**

**Given** ein Snapshot-Build mit ID-gemappten Spieler-Stammdaten aus den per Inventur ausgewählten Quellen (AR-21)
**When** der Build abschließt
**Then** reichert der Build die minimale core-Spieler-Tabelle aus Story 2.4 zur Stammtabelle an (Bio, Soft-Facts, Marktwert), weiterhin geschlüsselt über die kanonische Transfermarkt-player_id, ohne zweite Tabellen-Anlage (AR-3, AR-5)
**And** Bio-Daten für 2. Bundesliga und 3. Liga kommen über die self-hosted transfermarkt-api, die ausschließlich zur Scrape-Zeit läuft und nie im Serving-Pfad (AR-20)
**And** jeder Wert außerhalb der Quell-Coverage wird beim Ingest zu NULL, nie zu 0 (AR-17)
**And** der Quell-Zugriff läuft cache-first und strikt sequenziell je Quelle unter Einhaltung der Rate Limits (AR-18, NFR-2).

**Given** ein Spieler mit vollständigen Stammdaten im aktiven Snapshot
**When** ich sein Profil über die URL mit der Transfermarkt-player_id öffne (AR-5), etwa über einen Spielernamen-Link aus dem Spieldetail von Epic 2
**Then** zeigt der Profilkopf Name, Spielerfoto per Hotlink mit Initialen-Avatar als Fallback (UX-DR19 in der neuen Fassung, Story 10.4), Verein, Positionsgruppe, Geburtsdatum mit abgeleitetem Alter, Größe, Fuß, Nationalitäten, Vertragsende und Marktwert (FR-18)
**And** die abgeleiteten Sprachen tragen ein sichtbares Heuristik-Tag und ihre Herleitung (Nationalitäten und Karrierestationen als Quellen) ist tastaturbedienbar einsehbar, mit deutschem Erklärtext aus dem Backend (FR-18, UX-DR6, UX-DR16, AR-11)
**And** die Seite lädt aus dem lokalen Snapshot in unter 2 Sekunden (NFR-6).

**Given** ein Spieler, bei dem Einzelwerte fehlen, etwa Größe und Fuß
**When** ich das Profil öffne
**Then** zeigen genau die fehlenden Felder den Wortlaut "unbekannt" (UX-DR15), alle anderen Felder ihre Werte
**And** das Profil rendert vollständig ohne Fehler oder Layoutbruch (FR-18)
**And** die API liefert für unbekannte Werte null, nie 0 (AR-11).

**Given** ein geöffnetes Profil
**When** ich scrolle oder einen Eintrag der Anker-Subnav wähle
**Then** ist das Profil eine durchscrollbare Seite mit Sticky-Anker-Subnav, das Scrollspy markiert die aktive Sektion und Anker-Sprünge respektieren scroll-margin-top in Höhe des Sticky-Stapels (UX-DR9)
**And** der Dokumenttitel folgt dem Schema "{Spielername} · Spieler · Goalgebra" und der Routenwechsel setzt Fokus und Announcement (UX-DR16)
**And** beim Cold-Load erscheinen Skeletons in Ziel-Geometrie ohne Layout-Sprung (UX-DR14).

**Given** der aktive Snapshot enthält noch keine Artefakte für Rating, Rollen, Fit, News oder Forecast
**When** ich das Profil öffne
**Then** rendern die Sektionen Rating-Verlauf, Rollen-Badge, Vereins-Fit, News und Nächstes-Spiel-Forecast als typisierte Absenz: absence-Objekt mit festem Enum und deutschem Erklärtext aus dem Backend, nie als Fehler, leere Fläche oder Nullwert (AR-11, UX-DR3)
**And** die zugehörigen Subnav-Anker und API-Felder existieren bereits, sodass die Epics 4, 6 und 7 sie ohne UI-Umbau füllen
**And** jede Response trägt meta mit snapshot_id und Datenstand (AR-11).

**Given** eine player_id, die in keinem Register des Snapshots existiert
**When** ich die Profil-URL direkt aufrufe
**Then** antwortet die API mit 404 als problem+json (AR-11)
**And** das Frontend zeigt eine erklärende Nicht-gefunden-Seite statt eines Absturzes
**And** eine registrierte player_id ohne Profildaten liefert 200 mit Absenz statt 404 (AR-11).

### Story 3.2: Diakritik-tolerante Spieler-Suche und globale Suche

As a Scout,
I want Spieler über Namenssuche mit Filtern finden, auch ohne die korrekten Sonderzeichen zu kennen,
So that ich Kandidaten schnell aufrufe, ohne exakte Schreibweisen nachschlagen zu müssen.

**Acceptance Criteria:**

**Given** ein Snapshot-Build
**When** der Build läuft
**Then** erzeugt er die diakritik-normalisierte Suchtabelle als vorberechnetes Snapshot-Artefakt (AR-8, AR-18)
**And** die Normalisierung liegt ausschließlich im Build, nie im Frontend (AR-18).

**Given** ein Spieler mit Diakritika im Namen, etwa "João" oder "Öztürk", im aktiven Snapshot
**When** ich "Joao" bzw. "Ozturk" in die Spieler-Suche eingebe
**Then** erscheint der Spieler in der Ergebnisliste (FR-17)
**And** die Eingabe mit Diakritika findet denselben Spieler ebenfalls.

**Given** die Ergebnisliste der Spieler-Suche
**When** ich Filter für Positionsgruppe, Liga, Alter, Marktwert-Spanne und Vertragsende setze
**Then** wirken die Filter-Chips sofort, sind kombinierbar und der aktive Zustand ist sichtbar (FR-17, UX-DR8)
**And** die Positionsgruppen kommen aus dem kanonischen 8er-Enum in configs/domain.yaml, kein Hardcoding (AR-13)
**And** der Rollen-Filter ist sichtbar, aber als typisierte Absenz mit Erklärtext deaktiviert, bis Rollen-Artefakte im Snapshot liegen (AR-11).

**Given** eine Ergebnisliste mit mehreren Treffern
**When** ich einen Spaltenkopf (Name, Alter, Position, Verein, Marktwert, SV-Saisonrating) aktiviere
**Then** sortiert die Liste nach dieser Spalte, Spaltenköpfe sind Buttons mit aria-sort und der Sortier-Wechsel wird per aria-live angesagt (FR-17, UX-DR7)
**And** die Tabelle läuft über TanStack Table headless mit Headern in label-micro, Hairline-Zeilentrennung und Hover auf recess, die Sortier-Buttons sind Eigenbau ohne shadcn-Erbe (UX-DR7)
**And** jede Zahl steht rechtsbündig in Mono mit tabular-nums (UX-DR7)
**And** die SV-Saisonrating-Spalte rendert als typisierte Absenz, ihr Sortier-Button ist bis zum Vorliegen der Rating-Artefakte deaktiviert mit Absenz-Erklärtext (AR-11)
**And** Klick oder Enter auf einer Zeile öffnet das Spieler-Profil aus Story 3.1 (UX-DR17).

**Given** eine Such- und Filter-Kombination ohne Treffer
**When** die Suche ausgeführt ist
**Then** erscheint der definierte Leerzustand mit Filter-Reset als primärer Aktion statt einer leeren Tabelle (UX-DR14)
**And** die Ergebniszahl wird bei jeder Änderung per aria-live angesagt (UX-DR16).

**Given** eine beliebige Seite der App
**When** ich Strg K drücke
**Then** öffnet die Command-Palette der Topbar mit globaler Suche über Spieler, Vereine und Spiele (UX-DR2)
**And** ein Spieler-Treffer öffnet das Profil aus Story 3.1, ein Spiel-Treffer das Spieldetail aus Epic 2 und ein Vereins-Treffer die Spieler-Suche mit den Spielern dieses Vereins
**And** Esc schließt die Palette mit Fokus-Rückkehr (UX-DR17)
**And** die globale Suche nutzt dieselbe diakritik-tolerante Suchtabelle aus dem Snapshot (AR-18).

### Story 3.3: Marktwert-Historie und Transferhistorie

As a Scout,
I want die Marktwert-Entwicklung und alle Transfers eines Spielers auf dem Profil sehen,
So that ich Preisentwicklung und Karriereweg für eine Transferempfehlung einschätzen kann.

**Acceptance Criteria:**

**Given** ein Snapshot-Build mit Transfermarkt-Quelldaten
**When** der Build abschließt
**Then** enthält der Snapshot je Spieler die Marktwert-Historie mit Stichtagsdatum je Datenpunkt und die Transferhistorie
**And** Marktwert- und Transferdaten für 2. Bundesliga und 3. Liga kommen über die self-hosted transfermarkt-api, die ausschließlich zur Scrape-Zeit läuft und nie im Serving-Pfad (AR-20, der Bio-Teil ist in Story 3.1 verankert).

**Given** ein Spieler mit Marktwert-Historie im aktiven Snapshot
**When** ich die Marktwert-Sektion des Profils ansehe
**Then** zeigt ein Chart die Marktwert-Historie über die Karriere und jeder Datenpunkt trägt sein Stichtagsdatum (FR-19)
**And** Transfers erscheinen als Marker im Chart mit zugehöriger Ablöse (FR-19)
**And** das Chart läuft über die zentrale Chart-Schicht aus Epic 2 mit tastatur-erreichbaren Tooltips, aria-label mit Kernaussage, zugänglicher Datentabelle, Legende und Datenbasis-Angabe (UX-DR11)
**And** die API liefert die Rohreihe, nie ein Bild (AR-11).

**Given** Transfers mit bezifferter Ablöse, ablösefreiem Wechsel und unbekannter Ablöse
**When** ich die Transferhistorie-Tabelle ansehe
**Then** zeigt jede Zeile Datum, abgebenden und aufnehmenden Verein sowie die Ablöse dreiwertig: Betrag, "ablösefrei" oder "unbekannt" (FR-22, UX-DR15)
**And** die API modelliert die Ablöse als explizite Union amount | free | unknown, unbekannt ist nie 0 (AR-11).

**Given** ein Transfer, der aus den Quelldaten als Leihe ableitbar ist
**When** ich die Transferhistorie ansehe
**Then** trägt die Zeile eine Leihe-Kennzeichnung (FR-22)
**And** nicht ableitbare Fälle bleiben ohne Kennzeichnung statt geratener Werte (AR-17).

**Given** ein Spieler ohne Marktwert-Historie oder ohne erfasste Transfers
**When** ich die Sektionen öffne
**Then** rendert die betroffene Sektion als Gapbox mit erklärendem Text statt leerem Chart, leerer Tabelle oder Fehler (UX-DR3, NFR-3).

### Story 3.4: Saison-Statistiken und Match-Log

As an Analyst,
I want Saison-Statistiken je Wettbewerb und Saison sowie ein Match-Log je Spieler,
So that ich Leistungsdaten auf Saison- und Spielebene prüfen und einzelne Spiele direkt nachschlagen kann.

**Acceptance Criteria:**

**Given** ein Snapshot-Build mit den per Inventur-Report festgelegten Statistik-Quellen (AR-21)
**When** der Build abschließt
**Then** legt die Pipeline die Saison-Statistik- und Match-Log-Tabellen je Spieler im stats-Namensraum an, geschlüsselt über kanonische player_id, Wettbewerbs-Code und Saison-Startjahr (AR-3, AR-5), jede Zeile mit Herkunfts-Spalte (AR-15)
**And** jeder Wert außerhalb der Quell-Coverage wird beim Ingest zu NULL, nie zu 0 (AR-17)
**And** der Quell-Zugriff läuft cache-first und strikt sequenziell je Quelle unter Einhaltung der Rate Limits (AR-18, NFR-2).

**Given** ein Spieler mit Einsätzen in mehreren Wettbewerben und Saisons
**When** ich Wettbewerb und Saison über die Auswahl wechsle (UX-DR8)
**Then** zeigen die Saison-Statistiken die Werte genau des gewählten Paars (FR-20)
**And** Saisons sind als Startjahr-Integer geschlüsselt und Wettbewerbe über kuratierte Codes (AR-5).

**Given** ein Spieler in einer Liga mit dünner Datenlage unterhalb der Big-5
**When** ich die Saison-Statistiken ansehe
**Then** sind nicht abgedeckte Felder mit gestricheltem Tag bzw. "Datentiefe: Basis" gekennzeichnet statt mit 0 gefüllt (FR-20, UX-DR6, AR-17)
**And** das Panel trägt eine Quellenangabe (AR-19).

**Given** ein gewähltes Wettbewerb/Saison-Paar mit Einsätzen
**When** ich das Match-Log ansehe
**Then** listet die Tabelle je Spiel Gegner, Minuten und Kernstatistiken, sortierbar über Spaltenkopf-Buttons mit aria-sort und aria-live-Ansage (FR-20, UX-DR7)
**And** jede Zeile verlinkt auf die Spieldetailseite aus Epic 2, Enter auf der fokussierten Zeile öffnet sie (UX-DR17)
**And** die SV-Match-Rating-Spalte rendert als typisierte Absenz mit Erklärtext, bis Epic 4 sie füllt (AR-11).

**Given** ein Wettbewerb/Saison-Paar ohne abgedeckte Statistikdaten
**When** ich es auswähle
**Then** rendert die Sektion als Gapbox mit "Für diese Liga nicht verfügbar" und der Zeile "Verfügbar: …" mit den vorhandenen Paaren (UX-DR3)
**And** die Auswahl bricht nicht und die übrigen Profil-Sektionen bleiben unberührt (NFR-3).

### Story 3.5: Saison-Heatmap und Shotmap

As a Scout,
I want die Saison-Heatmap und Shotmap eines Spielers auf einer Spielfeld-Grafik,
So that ich Aktionsräume und Abschlussqualität räumlich beurteilen kann.

**Vorabentscheidung Tiefenpfad:** Vor Story-Start wird `configs/domain.yaml` um eine begrenzte `heatmaps.fokus_spieler_ids`-Liste ergänzt. Zulässig sind höchstens 20 kanonische Spieler-IDs mit mindestens fünf abgedeckten Spielen und 200 nutzbaren Roh-Events. Der Fallback rendert ausschließlich diese IDs. Sein Qualitätscheck erzwingt gültige Pitch-Grenzen, nichtnegative Dichte, eine auf 1 ± 1 % normalisierte Dichtesumme sowie sichtbare Spiel-/Event-Coverage. Reicht die Basis nicht, erscheint die bestehende Gapbox.

**Acceptance Criteria:**

**Given** die per Inventur verprobten Heatmap-Quellen und die mit Epic 10 entschiedene Schuss- und xG-Quelle stats.game_shot (Sofascore-Shotmap, AR-21 in der neuen Fassung)
**When** der Snapshot-Build läuft
**Then** erzeugt die Pipeline Heatmap- und Shot-Artefakte je Spieler und Saison über den Endpoint-Primärpfad, die Shotmap baut auf stats.game_shot aus Epic 10 auf statt auf einer offenen Quellenfrage, mit Herkunfts-Spalte je Zeile und ausgewiesener xG-Quelle, die innerhalb eines Features nie gemischt wird (FR-21, AR-15, AR-21).

**Given** ein Spieler mit Schussdaten in der gewählten Saison
**When** ich die Shotmap ansehe
**Then** zeigt sie jeden Schuss mit Position, xG und Ergebnis auf der Spielfeld-Grafik: Tor gefüllt, kein Tor offen, geblockt als Kreuz, xG über Markergröße, mit Legende (FR-21, UX-DR12)
**And** die Positionen liegen im kanonischen Pitch-Koordinatensystem 105 × 68 Meter mit Angriffsrichtung als eigenem Feld (AR-14)
**And** die Spielfeld-Grafik nutzt pitch-Fläche und pitch-line-Token (UX-DR13) sowie die zentrale Pitch-Rendering-Schicht aus Epic 2 (UX-DR11)
**And** je Schuss existiert ein tastatur-erreichbarer Tooltip plus zugängliche Datentabelle (UX-DR11).

**Given** ein Spieler mit Heatmap-Daten in der gewählten Saison
**When** ich die Heatmap ansehe
**Then** rendert die Heatmap auf der Spielfeld-Grafik, die Thermik helligkeitsmonoton mit Verlaufs-Legende und 1px-Konturlinie der hot-Zone, token-basiert in beiden Themes (FR-21, UX-DR11, UX-DR12)
**And** die Saison ist über dasselbe Auswahl-Muster wie in Story 3.4 wählbar (FR-21, UX-DR8).

**Given** ein Fokus-Spieler, für den der in der Inventur verprobte Heatmap-Endpoint keine Daten liefert, aber Roh-Events vorliegen (AR-21)
**When** der Snapshot-Build läuft
**Then** berechnet die Pipeline die Dichte aus Roh-Events als eigenen Tiefen-Pfad (FR-21)
**And** die Herkunft der Dichte-Daten ist als Herkunfts-Spalte hinterlegt und am Panel ausgewiesen (AR-15).

**Given** ein Spieler unterhalb der Big-5-Abdeckung ohne Event-Daten
**When** ich die Sektion öffne
**Then** rendert sie als Gapbox mit "Für diese Liga nicht verfügbar" und der Zeile "Verfügbar: …", die Lücken-Kennzeichnung ist der Normalfall und nie ein Fehler (FR-21, UX-DR3, NFR-3).

**Given** eine Shotmap oder Heatmap auf StatsBomb-Datenbasis
**When** die Visualisierung rendert
**Then** trägt sie die StatsBomb-Nennung und eine Quellenangabe am Panel (AR-19, NFR-7)
**And** die xG-Quelle ist ausgewiesen (für die Shotmap die Sofascore-Shotmap aus stats.game_shot, Epic 10) und wird innerhalb eines Features nie gemischt (AR-15, AR-21).

## Epic 4: Goalgebra Scout Intelligence — SV-Rating, Rollen, Similar-Player und Vergleich — GESTRICHEN

> **GESTRICHEN am 2026-07-30, Entscheid Robin (Correct Course).** Das Projekt ist eine Machbarkeitsstudie zu Goalgebra Vision, dieser Umfang leistet dazu keinen Beitrag. Gestrichen, nicht verschoben (Streichungs-Regel des Correct Course vom 2026-07-26). Der Text bleibt als Beleg des geplanten und bewusst aufgegebenen Umfangs liegen, die Einträge sind aus dem Rumpf von sprint-status.yaml entfernt. Beleg: planning-artifacts/sprint-change-proposal-2026-07-30.md.

Nutzer sehen validierte, erklärbare SV-Ratings im Spieldetail, Match-Log, Profilverlauf und in der Suche, jede Spieler-Saison trägt eine benannte Rolle mit Konfidenz, die Similar-Player-Liste liefert begründete Alternativen mit Filtern, Perzentil-Radare gegen wählbare Pools und der Vergleich stellt 2 bis 3 Spieler mit Radar-Overlay nebeneinander.

### Story 4.1: SV-Match-Rating: Modell, Feature-Views und Rating-Chips im Spieldetail

As a Scout,
I want für jeden Aufstellungs-Spieler eines Spiels ein SV-Match-Rating auf der Skala 1 bis 10 sehen,
So that ich auf einen Blick erkenne, wer in einem Spiel überzeugt hat, und starke Spieler direkt weiterverfolgen kann.

**Getrennte Abnahme-Gates:** **4.1A Modell/Leakage** umfasst Feature-View-Isolation, Ergebnis- und Referenzrating-Sperren, temporale Validierung und Rating-Artefakt. **4.1B Serving/UI** umfasst API-Projektion und Rating-Chips und beginnt erst nach grünem 4.1A. Der Story-Status wird erst `done`, wenn beide Gates einzeln belegt sind.

**Acceptance Criteria:**

**Given** ein Snapshot-Build mit den Spiel-, Einsatz- und Statistikdaten der abgedeckten Ligen
**When** die Pipeline den Rating-Trainings- und Scoring-Schritt ausführt
**Then** erhält jeder Spieler-Einsatz ab der Minuten-Schwelle aus configs/domain.yaml (initialer Wert 20 Minuten) ein SV-Match-Rating auf der Skala 1 bis 10, modelliert je Positionsgruppe (FR-28, AR-13)
**And** Minuten-Schwelle, Rundung und Skalen-Parameter stehen genau einmal in configs/domain.yaml und fließen als meta.parameters in Snapshot und API, kein Hardcoding (AR-13)
**And** die Pool-Definitionen (Liga × Saison × Positionsgruppe) liegen ebenfalls genau einmal in configs/domain.yaml und fließen als meta.parameters aus (AR-13), die Wiederverwendungs-Pflicht ist als eigene AC in den Stories 4.4 und 4.5 verankert
**And** alle Modell-Features stammen ausschließlich aus definierten Feature-Views mit Herkunfts-Spalte je stats-Zeile, News-Daten sind dort nicht referenzierbar und xG-Quellen werden innerhalb eines Features nie gemischt (AR-15)
**And** die Handgewichte je Positionsgruppe sind das Rückgrat des Ratings: sie stehen genau einmal in configs/domain.yaml, fließen als meta.parameters aus und die Offensivgruppen (ST, FL, OM, ZM) sind ergebnisverankert nachgeschärft auf (expectedGoals + expectedAssists) p90, während die Defensivgruppen (IV, DM, AV, TW) handgewichtet bleiben, bis Ballbesitz-Sequenzen verfügbar sind (AR-13, AR-21)
**And** das Sofascore-Rating ist niemals Trainingsziel: es liegt ausschließlich in stats.player_match_rating_ref aus Story 10.2, dient allein dem Validierungs-Report aus Story 4.2 und ein Test verbietet seine Referenz in jeder Feature-View (FR-30, AR-15)
**And** Ergebnisinformation ist als Feature verboten: die Sperrliste (Gegentore, Tordifferenz, Endstand und Ableitungen) steht in configs/domain.yaml und ein Test bricht den Build, sobald eine Feature-View eine Sperrlisten-Größe referenziert (AR-13, AR-15)
**And** goalsPrevented wird selbst aus der Shotmap gerechnet (xGOT der Schüsse aufs Tor aus stats.game_shot minus kassierte Tore) und nie als Quell-Spalte übernommen (AR-15)
**And** seltene Katastrophen (verschossener Elfmeter, verursachter Elfmeter, Eigentor, Fehler vor Gegentor, Platzverweis) tragen ein festes Handgewicht aus configs/domain.yaml und werden von keinem Prävalenzfilter aussortiert (AR-13)
**And** das Rating-Artefakt liegt vorberechnet im ml-Namensraum des Snapshots und trägt model_version plus Feature-Set-Referenz, im Request-Pfad findet weder Training noch Berechnung statt (AR-8, AR-15)
**And** der Trainings-Lauf nutzt feste Seeds und einen temporalen Train/Test-Split (NFR-4).

**Given** ein beendetes Spiel mit berechneten Match-Ratings im aktiven Snapshot
**When** ich im Spieldetail die Aufstellungs-Ansicht öffne
**Then** zeigt jeder Aufstellungs-Spieler seinen Rating-Chip am Spieler-Marker: Mono-Ziffer in der -text-Farbe der Rating-Stufe auf 10 %-Tint mit 35 %-Border, parametrisch je Stufe, r-top abweichend (FR-10, UX-DR4)
**And** die besten Spieler des Spiels sind über die r-top-Stufe visuell hervorgehoben (FR-10)
**And** jeder Aufstellungs-Spieler verlinkt aufs Spieler-Profil (FR-10)
**And** die in Epic 2 als typisierte Absenz gerenderte Rating-Stelle ist damit ohne UI-Umbau gefüllt.

**Given** ein Einwechselspieler mit weniger Einsatzminuten als die Schwelle aus configs/domain.yaml
**When** die Aufstellung rendert
**Then** zeigt er statt eines Chips das Label "zu kurz für Rating" mit Schwellen-Tooltip aus meta.parameters (FR-10, FR-28, UX-DR4, UX-DR15).

**Given** ein Spiel aus einer Liga, deren Datenbasis kein Rating trägt
**When** die API die Aufstellung liefert
**Then** antwortet sie mit 200 und einem absence-Objekt (Enum not_covered mit deutschem Erklärtext), nie mit Fehler oder 0-Werten, denn null heißt unbekannt (AR-11, AR-17)
**And** das Frontend rendert die Rating-Stellen als Gapbox mit zentrierter Erklärung und "Verfügbar: …"-Zeile (UX-DR3).

**Given** ein Spiel, dessen von der Pipeline vorberechneter Spielstatus beendet ist (Endstand ingestiert), dessen Match-Ratings aber noch nicht im aktiven Snapshot liegen, etwa weil die Statistik-Quelle dem Ergebnis-Ingest hinterherläuft
**When** die Aufstellung rendert
**Then** liefert die API eine typisierte Absenz mit deutschem Erklärtext zum Datenstand (Verhalten identisch zu Nach-Stichtag-Spielen aus Epic 2), nie 0-Werte oder einen Fehler (AR-11)
**And** der Spielstatus stammt ausschließlich aus dem vorberechneten Status-Feld des Snapshots, nie aus Anstoßzeit und Systemuhr: ein real bereits gespieltes Spiel ohne ingestierte Spieldaten gilt als anstehend und seine Rating-Stelle bleibt die typisierte Absenz aus Epic 2 (AR-8, AR-11).

### Story 4.2: Rating-Transparenz: Erklärbarkeit und Validierungs-Report

As an Analyst,
I want je Match-Rating die stärksten Beitragsfaktoren und einen Validierungs-Report gegen ein professionelles Referenz-Rating einsehen,
So that ich die Aussagekraft des SV-Ratings nachvollziehen und bewerten kann.

**Acceptance Criteria:**

**Given** ein Snapshot-Build mit dem Rating-Artefakt aus Story 4.1
**When** die Pipeline den Erklärbarkeits-Schritt ausführt
**Then** liegen je Match-Rating mindestens die Top-3 positiven und die Top-3 negativen Beitragsfaktoren mit Richtung und Größenordnung als vorberechnetes ml-Artefakt vor (FR-31, AR-8)
**And** die Faktor-Bezeichnungen sind deutsche Klartexte aus dem Backend, keine Frontend-Übersetzung (AR-11, UX-DR15).

**Given** ein angezeigter Rating-Chip im Spieldetail
**When** ich die Rating-Erklärung öffne
**Then** ist sie genau einen Klick entfernt und zeigt die Beitragsfaktoren mit Richtung und Größenordnung (FR-31, UX-DR21)
**And** der Trigger ist tastaturbedienbar und die Information nie hover-only (UX-DR16, UX-DR17).

**Given** die mit Epic 10 entschiedene Referenz-Rating-Quelle: das Sofascore-Spielerrating aus demselben lineups-Payload wie die Feature-Zähler (AR-21 in der neuen Fassung)
**When** der lineups-Ingest aus Story 10.2 läuft
**Then** liegen Referenz-Ratings auf kanonische player_id und game_id gemappt im stats-Namensraum mit Herkunfts-Spalte vor (AR-5, AR-15), sie kosten null zusätzliche Requests, weil sie im selben Payload liegen wie die Feature-Zähler (NFR-2, NFR-7)
**And** die Referenz ist keine eigene Quelle im Refresh-Framework, sondern ein Nebenprodukt des lineups-Ingests aus Story 10.2, der reguläre Refresh zieht sie mit den Lineups nach (FR-47)
**And** die Referenz liegt ausschließlich in stats.player_match_rating_ref, physisch getrennt von stats.player_match_stats und von jeder Feature-View (FR-30, AR-15)
**And** ein Test verbietet die Referenzierung von stats.player_match_rating_ref in jeder Feature-View und schlägt fehl, sobald eine Feature-View sie joint (AR-15, AR-18).

**Given** mindestens ein professionelles Referenz-Rating im Rohbestand
**When** die Pipeline den Validierungs-Schritt ausführt
**Then** entsteht der Rating-Validierungs-Report als strukturierte Snapshot-Tabelle: Spearman-Korrelation gegen das Referenz-Rating je Positionsgruppe mit Korrelationswert, Stichprobengröße und Testzeitraum (FR-30, AR-16)
**And** der Modell-Report enthält die Ratingverteilung je Positionsgruppe und Saison mit mindestens Mittel und Streuung (FR-28, AR-16).

**Given** ein aktiver Snapshot mit Validierungs-Report
**When** ich den Report aus dem Daten-Bereich öffne
**Then** rendert er als reguläre App-View über die API, kein statisches HTML- oder Notebook-Artefakt (AR-16, UX-DR21)
**And** die Report-Tabellen zeigen jede Zahl rechtsbündig in Mono mit tabular-nums und sortierbare Spaltenköpfe mit aria-sort (UX-DR7).

**Given** eine Positionsgruppe, deren Referenz-Stichprobe unter der Mindestgröße aus configs/domain.yaml liegt
**When** der Report rendert
**Then** zeigt die Zeile die Kennzeichnung "Stichprobe zu klein" mit Schwellen-Tooltip statt eines Korrelationswerts ohne Aussagekraft (AR-13, UX-DR15, NFR-5).

### Story 4.3: Saison-Rating und Rating-Verlauf in Profil und Suche

As a Trainer,
I want das minutengewichtete Saison-Rating und den Rating-Verlauf eines Spielers sehen,
So that ich Formkurven und Entwicklung über Saison und Karriere erkenne.

**Acceptance Criteria:**

**Given** Match-Ratings im Snapshot
**When** die Pipeline den Aggregations-Schritt ausführt
**Then** liegt je Spieler, Wettbewerb und Saison ein minutengewichtetes Saison-Rating als vorberechnetes ml-Artefakt vor (FR-29, AR-8)
**And** Spieler unter der Mindest-Einsatzzeit aus configs/domain.yaml tragen die Kennzeichnung "Stichprobe zu klein" statt eines Werts, Schwelle sichtbar über meta.parameters (FR-29, AR-13, UX-DR15).

**Given** ein Spieler-Profil mit Saison-Rating im aktiven Snapshot
**When** ich das Profil öffne
**Then** zeigt der Profilkopf das Saison-Rating in der großen Rating-Chip-Variante (UX-DR4)
**And** das Match-Log zeigt je Spiel das SV-Match-Rating in eigener Spalte, identisch mit dem Rating im Spieldetail, und füllt damit die Rating-Absenz des Match-Logs aus Epic 3 (FR-20, FR-23).

**Given** ein Spieler mit Ratings über mehrere Spiele und Saisons
**When** ich den Abschnitt Rating-Verlauf im Profil öffne
**Then** sehe ich eine Zeitreihe je Spiel plus gleitendem Schnitt, umschaltbar zwischen Saison und Karriere (FR-23)
**And** die angezeigten Werte sind konsistent mit den Match-Ratings des Match-Logs (FR-23)
**And** der Chart läuft über die zentrale Chart-Schicht: Token-Theming beider Themes, tastatur-erreichbare Tooltips, aria-label mit Kernaussage und zugängliche Datentabelle (UX-DR11)
**And** Spiele ohne Rating (z. B. Kurzeinsätze) erscheinen als Unterbrechung der Linie, nie als Null-Punkte (UX-DR11, AR-17).

**Given** die Spieler-Suche aus Epic 3
**When** die Ergebnisliste rendert
**Then** ist die Spalte SV-Saisonrating gefüllt und sortierbar, der Sortier-Wechsel wird per aria-live angesagt (UX-DR7)
**And** Spieler ohne belastbares Saison-Rating zeigen in der kompakten Tabellenzelle ein gestricheltes Tag und im Detail-Kontext das Label "Stichprobe zu klein" mit Schwellen-Tooltip, nie 0 (AR-11, UX-DR6, UX-DR15).

**Given** der aktive Snapshot mit allen Rating-Artefakten
**When** ich ein Spieler-Profil lade
**Then** lädt es inklusive Rating-Sektionen in unter 2 Sekunden aus dem lokalen Snapshot, weil im Request-Pfad nur vorberechnete Artefakte gelesen werden (NFR-6, AR-8).

### Story 4.4: Rollen-Clustering mit Rollen-Badge und Such-Filter

As a Scout,
I want dass jede Spieler-Saison eine benannte Rolle mit Kurzbeschreibung und Konfidenz trägt und ich in der Suche nach Rollen filtern kann,
So that ich Spielertypen jenseits der nominellen Position erkenne und gezielt danach suche.

**Acceptance Criteria:**

**Given** ein Snapshot-Build mit den Feature-Views und Pool-Definitionen aus Story 10.2 und den Saison-Ratings aus den Stories 4.1 und 4.3
**When** die Pipeline den Rollen-Clustering-Schritt ausführt
**Then** erhält jede Spieler-Saison mit ausreichenden Minuten (Schwelle aus configs/domain.yaml) eine Positionsgruppe aus dem kanonischen 8er-Enum und eine Rolle mit sprechendem deutschen Namen, Kurzbeschreibung und Konfidenz (FR-24, AR-13)
**And** das Clustering nutzt dieselben Pool-Definitionen aus configs/domain.yaml wie das Rating, ohne eigene Pool-Definition: die Pools (Liga × Saison × Positionsgruppe) und das kanonische 8er-Positionsgruppen-Enum entstehen in Story 10.2 und werden hier unverändert wiederverwendet, nie ein zweites Mal definiert (AR-13)
**And** die Rollen-Taxonomie wird nach dem ersten Clustering-Lauf benannt und dokumentiert, Namen und Beschreibungen kommen deutsch aus dem Backend (AR-21, UX-DR15)
**And** das Rollen-Artefakt liegt vorberechnet im ml-Namensraum mit model_version und Feature-Set-Referenz (AR-8, AR-15)
**And** je Positionsgruppe mit ausreichender Feature-Basis existieren mindestens 2 datengetrieben bestimmte Rollen, Unterschreitungen gelten als dokumentierte Degradation und sind im Modell-Report ausgewiesen (FR-24, AR-16).

**Given** eine Spieler-Saison unter der Minuten-Schwelle
**When** das Profil rendert
**Then** zeigt es nur die Positionsgruppe ohne Rolle, mit Schwellen-Tooltip aus meta.parameters (FR-24, UX-DR15).

**Given** eine Liga mit dünner Feature-Basis
**When** das Clustering läuft
**Then** degradiert die Rollen-Granularität dokumentiert (gröbere Rollen statt keiner Rollen), die Degradation ist im Modell-Report ausgewiesen (FR-24, AR-16)
**And** betroffene Profile tragen das Tag "Datentiefe: Basis" (UX-DR6).

**Given** ein Spieler mit Rolle im aktiven Snapshot
**When** der Profilkopf rendert
**Then** zeigt er das Rollen-Badge mit Akzent-Tint, deutschem Rollennamen und Konfidenz als Mono-Zusatz (UX-DR6)
**And** die Kurzbeschreibung der Rolle ist tastaturbedienbar erreichbar, nie hover-only (UX-DR16)
**And** die Rollen-Zuordnung ist im Profil einsehbar inklusive der Merkmale, die sie treiben (analog zu den Beitragsfaktoren aus Story 4.2), einen Klick entfernt und tastaturbedienbar (FR-24, UX-DR21, UX-DR16).

**Given** die Spieler-Suche aus Epic 3
**When** ich den Rollen-Filter nutze
**Then** wirkt der Filter-Chip sofort, ist mit den bestehenden Filtern kombinierbar und zeigt seinen aktiven Zustand sichtbar (UX-DR8)
**And** die neue Ergebniszahl wird per aria-live angesagt (UX-DR16)
**And** die Rollen-Filter-Absenz aus Epic 3 ist damit gefüllt.

### Story 4.5: Perzentil-Radar und Similar-Player-Liste

As a Scout,
I want das Leistungsprofil eines Spielers als Perzentil-Radar gegen wählbare Pools sehen und begründete ähnliche Spieler mit Filtern finden,
So that ich Stärken korrekt einordne und realistische Alternativen für eine Position entdecke.

**Acceptance Criteria:**

**Given** ein Snapshot-Build mit den Feature-Views und Pool-Definitionen aus Story 10.2
**When** die Pipeline den Perzentil-Schritt ausführt
**Then** liegen je Spieler-Saison Perzentile gegen jeden zugehörigen Positionspool (Liga plus Saison) vorberechnet im ml-Namensraum (FR-26, AR-8)
**And** die Metrik-Auswahl ist positionsgruppen-spezifisch definiert und nutzt dieselben Pool-Definitionen aus configs/domain.yaml wie Rating und Rollen, die Pools und das kanonische 8er-Positionsgruppen-Enum entstehen in Story 10.2 und werden hier nie ein zweites Mal definiert (FR-26, AR-13).

**Given** ein Spieler-Profil mit Perzentilen
**When** ich die Radar-Sektion öffne
**Then** zeigt ein Radar/Pizza-Chart die Perzentile gegen den gewählten Pool, die Pool-Auswahl (Liga plus Saison) folgt dem Filter-Chip-Muster (FR-26, UX-DR8)
**And** der Chart läuft über die zentrale Chart-Schicht mit Legende, Datenbasis-Angabe (Pool, Saison) und zugänglicher Datentabelle (UX-DR11).

**Given** Feature-Views, Rollen und Pools im Snapshot
**When** die Pipeline den Similar-Schritt ausführt
**Then** liegen je Spieler die Similar-Top-50 innerhalb seiner Positionsgruppe mit Ähnlichkeits-Score vorberechnet vor (FR-25, AR-8)
**And** je Paar sind mindestens 3 tragende Merkmale mit deutschen Bezeichnungen aus dem Backend hinterlegt (FR-25, AR-11).

**Given** die Similar-Sektion im Profil
**When** ich nach Liga, Alter, Marktwert-Spanne, Vertragsende oder optional Rolle filtere
**Then** zeigt die Liste die Top-N (N als justierbarer Parameter in configs/domain.yaml, ausgeliefert als meta.parameters, AR-13), jeder angezeigte Treffer mit Ähnlichkeits-Score und mindestens 3 tragenden Merkmalen, Filter sofort wirksam und kombinierbar (FR-25, UX-DR8)
**And** kein Ergebnis stammt aus einer fremden Positionsgruppe, auch nicht nach Filterung (FR-25).

**Given** eine Filter-Kombination, die alle vorberechneten Similar-Top-50 eines Spielers ausfiltert
**When** die Similar-Sektion rendert
**Then** zeigt sie einen erklärenden Leerzustand mit definiertem Wortlaut statt einer leeren Fläche oder eines Fehlers: die Filter wirken nur innerhalb der vorberechneten Top-50, Kandidaten jenseits davon werden nicht nachberechnet (bewusste Grenze der Batch-Vorberechnung, FR-25, AR-8, UX-DR14)
**And** der Leerzustand bietet den Filter-Reset als primäre Aktion an (UX-DR8, UX-DR14).

**Given** die im Beispiel-Snapshot kuratierten Plausibilitätspaare (kanonische Test-Fixture, AR-18)
**When** der Artefakt-Test für Similar läuft
**Then** existiert die kuratierte Paar-Liste als versioniertes Fixture-Artefakt mit mindestens 10 bekannten Vergleichspaaren (diese Story kuratiert sie)
**And** erscheinen mindestens der Schwellwert-Anteil aus configs/domain.yaml (initial 80 Prozent, SM-4) der Paare wechselseitig in den Top-N des jeweils anderen, sonst ist die Story nicht abnehmbar (FR-25, AR-13)
**And** die Plausibilitätspaare samt Prüfergebnis (wechselseitig in Top-N ja/nein) sind als Validierungsliste im Modell-Report als reguläre App-View einsehbar (FR-25, AR-16).

**Given** ein Spieler unter der Minuten-Schwelle oder aus einer Liga ohne ausreichende Feature-Basis
**When** Radar oder Similar-Liste angefragt werden
**Then** liefert die API 200 mit absence-Objekt (below_threshold bzw. not_covered) plus deutschem Erklärtext (AR-11)
**And** das Frontend rendert eine Gapbox mit Erklärung und "Verfügbar: …"-Zeile statt Fehler oder leerer Fläche (UX-DR3).

### Story 4.6: Spieler-Vergleich mit globalem Vergleichs-Tray

As an Analyst,
I want 2 bis 3 Spieler über einen globalen Vergleichs-Tray sammeln und nebeneinander vergleichen,
So that ich Kandidaten direkt gegeneinander abwäge statt zwischen Profilen zu springen.

**Acceptance Criteria:**

**Given** "Zum Vergleich"-Buttons auf Profil, Such-Ergebnisliste und Similar-Liste
**When** ich einen Spieler hinzufüge
**Then** landet er im globalen Vergleichs-Tray mit 2 bis 3 Slots und die Änderung wird per aria-live angesagt (FR-27, UX-DR10)
**And** der Tray kollabiert zu einem Zähler-Chip, übersteht Navigation und Reload über localStorage (nur Präsentation, AR-6) und bietet einen Leeren-Button (UX-DR10).

**Given** ein voller Tray mit 3 Spielern
**When** ich einen weiteren Spieler hinzufüge
**Then** verlangt die App eine explizite Auswahl, welcher Slot ersetzt wird, kein stilles Ersetzen (UX-DR10).

**Given** 2 oder 3 Spieler derselben Positionsgruppe im Tray
**When** ich den Vergleich öffne
**Then** zeigt das Radar-Overlay die Serien in accent, r-vgood und r-mid, jede Serie mit Namens-Label als zweitem Kanal (FR-27, UX-DR12)
**And** darunter stehen die Statistik-Gegenüberstellung mit rechtsbündigen Mono-Zahlen (UX-DR7), die Heatmaps nebeneinander und eine Soft-Facts-Zeile (FR-27)
**And** Perzentil-Zellen kombinieren die Mono-Zahl mit einem Mini-Balken in accent auf recess-Track (UX-DR7)
**And** die Pool-Basis des Radars ist als Datenbasis-Angabe ausgewiesen (UX-DR11).

**Given** ein Spieler im Vergleich ohne Heatmap-Daten für seine Liga
**When** die Vergleichsseite rendert
**Then** rendert nur seine Heatmap-Kachel als Gapbox, der restliche Vergleich bleibt vollständig nutzbar (UX-DR3, NFR-3).

**Given** ein Spieler im Tray ohne Perzentile (below_threshold oder not_covered)
**When** die Vergleichsseite rendert
**Then** zeigt das Radar-Overlay die vorhandenen Serien und der Spieler erscheint als benannte Absenz in Legende und Perzentil-Zeilen (Gapbox-Logik), der restliche Vergleich bleibt nutzbar (AR-11, UX-DR3).

**Given** Spieler aus unterschiedlichen Positionsgruppen im Tray
**When** ich den Vergleich starte
**Then** erscheint ein Bestätigungs-Dialog mit Warnhinweis und der Vergleich öffnet erst nach expliziter Bestätigung (FR-27, UX-DR10)
**And** der Dialog ist vollständig tastaturbedienbar und Esc schließt ihn mit Fokus-Rückkehr (UX-DR16, UX-DR17).

**Given** ein leerer Tray
**When** ich den Vergleichs-Bereich öffne
**Then** zeigt er den definierten Erst-Lauf-Leerzustand mit erklärendem Text und primärer Aktion zur Spieler-Suche (UX-DR14).

## Epic 5: Goalgebra Forecast MVP — GESTRICHEN

> **GESTRICHEN am 2026-07-30, Entscheid Robin (Correct Course).** Das Projekt ist eine Machbarkeitsstudie zu Goalgebra Vision, dieser Umfang leistet dazu keinen Beitrag. Gestrichen, nicht verschoben (Streichungs-Regel des Correct Course vom 2026-07-26). Der Text bleibt als Beleg des geplanten und bewusst aufgegebenen Umfangs liegen, die Einträge sind aus dem Rumpf von sprint-status.yaml entfernt. Beleg: planning-artifacts/sprint-change-proposal-2026-07-30.md.

Nutzer starten auf der Forecast-Übersicht und sehen vor Anpfiff eingefrorene 1X2-Prognosen mit Unsicherheit, Modellfaktoren, Freeze-Status und Coverage. Matchpanel, Badge, Übersicht, Evaluation und Ergebnisrückblick lesen dieselbe kanonische Ledger-Zeile.

**Ausführungsreihenfolge innerhalb des Epics:** 5.1 → 5.4 → 5.3 → 5.2. Die Dokumentreihenfolge bleibt aus Gründen stabiler Story-IDs erhalten.

### Story 5.1: Kalibriertes 1X2-Modell mit Prognose-Ledger und kanonischer Vorhersage-Zeile

As a Betreiber (Robin),
I want dass die Pipeline je Snapshot-Build kalibrierte 1X2-Vorhersagen samt Empfehlung und Begründung berechnet und sie im Build-Freeze-Schritt in einen unveränderlichen Prognose-Ledger schreibt,
So that Badge, Panel, Tabelle und Treffer-Statistik nachweislich dieselbe, vor Anpfiff eingefrorene Vorhersage lesen und ich die Modellgüte später ehrlich belegen kann.

**Acceptance Criteria:**

**Given** ein Snapshot-Build mit historischen Spieldaten der abgedeckten Wettbewerbe
**When** die Pipeline das 1X2-Modell trainiert
**Then** läuft das Training ausschließlich in der Pipeline mit festem Seed und separat manifestierten temporalen Train-, Validierungs-, Kalibrierungs- und Testzeiträumen (AR-8, AR-19, AR-24, NFR-4)
**And** jede Feature-Zeile trägt einen Feature-Cutoff vor dem Prognose-Freeze; Leakage-Tests schlagen fehl, sobald ein Quellzeitpunkt nach Cutoff eingeht (AR-24)
**And** die Modell-Features stammen nur aus definierten Feature-Views, in denen Aufstellungs-, News-, Rating-, Vision- und Nutzer-Store-Signale sowie Schlussquoten nicht referenzierbar sind (AR-15, AR-22, AR-24)
**And** das ml-Artefakt trägt model_version und Feature-Set-Referenz, das Manifest referenziert Trainingsdaten, Splitzeiträume und Lizenz (AR-15, AR-24)

**Given** eine kommende Partie eines abgedeckten Wettbewerbs (Anpfiff nach dem globalen Snapshot-Stichtag, AR-3) mit ausreichender Datenbasis
**When** die Pipeline die Vorhersage berechnet
**Then** summieren sich die kalibrierten 1X2-Wahrscheinlichkeiten auf 100 % ± 1 Punkt (FR-13)
**And** wendet die Pipeline eine explizite Kalibrierungsmethode (z. B. isotone Regression oder Platt-Scaling) auf einem vom Training getrennten Validierungs-Split an, Methode und Split-Referenz stehen am ml-Artefakt und ein Pipeline-Test belegt, dass der Kalibrierungs-Schritt gelaufen ist (FR-13, NFR-4)
**And** die Schwelle für "ausreichende Datenbasis" (Mindestanzahl historischer Spiele je Team im Feature-Fenster) liegt justierbar in configs/domain.yaml (AR-13)
**And** vorhergesagtes Ergebnis und Empfehlung sind deterministisch konsistent zur wahrscheinlichsten Tendenz abgeleitet, ein Widerspruch zwischen den dreien ist per Test ausgeschlossen, und die Empfehlung trägt eine persistierte Konfidenz-Einordnung, deren Stufen und Schwellenwerte justierbar in configs/domain.yaml liegen (FR-13, AR-13)
**And** je Vorhersage werden mindestens die 3 einflussreichsten tatsächlich aus Modell beziehungsweise Feature-Beitrag abgeleiteten Faktoren mit Richtung und deutschem Erklärungstext persistiert; ein Test verhindert dekorative Faktoren ohne Modellreferenz (FR-14, AR-11, AR-24)

**Given** der Build-Freeze-Schritt eines Snapshot-Builds
**When** Vorhersagen für kommende Partien vorliegen
**Then** schreibt ausschließlich dieser Schritt sie append-only in den 1X2-Namespace unter `data/predictions/1x2/`, geschlüsselt über game_id, model_version und snapshot_id, mit Feature-Set, Cutoff, Freeze-Zeitstempel, 1X2-Verteilung, Konfidenz, Tendenz und Faktoren (AR-5, AR-9, AR-24)
**And** bereits geschriebene Ledger-Zeilen werden von keinem späteren Build oder Aufräum-Schritt verändert oder gelöscht, ein zweiter Build mit gleichem Stand erzeugt keine Duplikate (AR-9)
**And** ein Spiel, dessen Anpfiff nicht nach dem globalen Snapshot-Stichtag liegt oder zum Freeze-Zeitpunkt bereits vorbei ist, erhält keine neue Ledger-Zeile: maßgeblich ist die stichtag-basierte kommende Partie (AR-3) und nicht der datenstand-basierte Spielstatus, bei Spielverlegung entscheidet der reale Anpfiff

**Given** ein abgeschlossener Build-Freeze
**When** die Pipeline die kanonische Vorhersage-Sicht erzeugt
**Then** existiert je Spiel genau eine kanonische Zeile (die jüngste vor dem realen Anpfiff eingefrorene Vorhersage, bei Spielverlegung entscheidet der reale Anpfiff) als vorberechnetes Snapshot-Artefakt, das Badge, Panel, Tabelle und Backtest identisch lesen, ohne On-Demand-Berechnung im Serving, die Sicht liest ausschließlich den 1X2-Namespace data/predictions/1x2/ und nie rekursiv über den Ledger-Root (AR-8, AR-9)
**And** eine kommende Partie ohne ausreichende Datenbasis erhält keine Ledger-Zeile, die kanonische Sicht liefert dafür die typisierte Absenz no_prediction mit deutschem Erklärtext, der den Grund nennt (Datenbasis unter der Schwelle aus configs/domain.yaml), statt einer Nullzeile (AR-11)

**Given** ein Spiel mit Ledger-Zeile hat den vorberechneten Spielstatus beendet (core-Enum, Endstand inklusive Verlängerung und Elfmeterschießen) und das Endergebnis liegt im Snapshot vor
**When** die Pipeline läuft
**Then** leitet die Pipeline den Treffer-Status (Tendenz getroffen oder nicht) ab und persistiert ihn an der kanonischen Zeile, das Frontend rechnet nie selbst Treffer aus (AR-9)

### Story 5.2: Vorhersage-Badge in der Tagesliste und Vorhersage-Panel im Spieldetail

As a Scout,
I want die 1X2-Tendenz als Badge an anstehenden Spielen der Tagesliste und ein vollständiges Vorhersage-Panel im Spieldetail mit Begründung und Treffer-Rückblick,
So that ich die Modell-Einschätzung direkt beim Sichten der Spiele einordnen und nach Abpfiff überprüfen kann.

**Acceptance Criteria:**

**Given** ein anstehendes Spiel eines abgedeckten Wettbewerbs mit kanonischer Vorhersage-Zeile
**When** die Tagesliste rendert
**Then** zeigt die Spielzeile ein 1X2-Badge: alle drei Tendenzen neutral mit Hairline-Border, der Modell-Tipp mit Akzent-Tint plus ▸-Mono-Marker als zweitem Kanal und aria-label "Modell-Tipp: X" (FR-3, UX-DR5)
**And** das Badge liest über die API dieselbe kanonische Zeile wie Panel und Tabelle (AR-9)
**And** ob eine Spielzeile als anstehend oder beendet behandelt wird, kommt ausschließlich aus dem vorberechneten Spielstatus-Feld der API (core-Enum der Pipeline), das Frontend leitet Status und Spielminute nie aus Anstoßzeit und Systemuhr ab (AR-8)

**Given** ein anstehendes Spiel ohne Vorhersage
**When** die Tagesliste rendert
**Then** zeigt die Zeile kein Badge, keinen Fehler und keine leere Badge-Fläche, die übrigen Zeileninhalte bleiben vollständig (FR-3)

**Given** ein Spiel im vorberechneten Spielstatus beendet mit eingefrorener Vorhersage
**When** die Tagesliste rendert
**Then** zeigt das Badge den vorberechneten Treffer-Status der Pipeline: Treffer mit hit-Tint plus Wortlabel "Treffer", Fehltipp neutral ohne Fehlerfärbung (UX-DR5, AR-9)

**Given** das Spieldetail eines anstehenden Spiels mit Vorhersage
**When** der Vorhersage-Tab öffnet
**Then** zeigt das Panel die kalibrierten 1X2-Wahrscheinlichkeiten, das vorhergesagte Ergebnis und die Empfehlung mit sichtbarer Konfidenz-Einordnung konsistent zueinander (FR-12, FR-13)
**And** die Begründung nennt mindestens die 3 einflussreichsten Faktoren mit Richtung in den deutschen Backend-Texten (FR-14)
**And** an der Empfehlung steht sichtbar die Fußzeile "Analyse-Demonstration, keine Wettberatung" (FR-13, UX-DR5, AR-19)
**And** kein Wahrscheinlichkeits- oder Tipp-Wert erscheint ohne sichtbare Unsicherheit an der Aussage (UX-DR21)

**Given** das Spieldetail eines beendeten Spiels mit Vorhersage
**When** der Vorhersage-Tab öffnet
**Then** zeigt das Panel den Rückblick Vorhersage vs. reales Ergebnis mit Treffer-Kennzeichnung zweikanalig (Tint plus Wortlabel), basierend auf dem Pipeline-Treffer-Status (FR-12, UX-DR5, AR-9)

**Given** das Spieldetail eines Spiels ohne Vorhersage
**When** der Vorhersage-Tab öffnet
**Then** rendert das Panel die typisierte Absenz no_prediction als Gapbox mit deutschem Erklärtext, nie als Fehler, leere Fläche oder Nullwerte (AR-11, UX-DR3)

### Story 5.3: Forecast-first Übersicht und Standardroute

As an Analyst,
I want Goalgebra auf einer Forecast-Übersicht mit Prognosen, Freeze-Status, Coverage, Filter und Ergebnisrückblick öffnen,
So that ich Modellstand und Grenzen sofort erkenne und jede Prognose in Match und Report nachvollziehen kann.

**Acceptance Criteria:**

**Given** Gate A ist freigegeben und ein aktiver Snapshot enthält anstehende Spiele
**When** der Nutzer `/` oder `/vorhersagen` öffnet (UX-DR2)
**Then** listet sie alle Spiele der abgedeckten Wettbewerbe im vorberechneten Spielstatus anstehend (core-Enum der Pipeline, nie aus Anstoßzeit und Systemuhr abgeleitet), gruppiert nach Wettbewerb und innerhalb sortiert nach Anstoßzeit (FR-16, AR-8)
**And** `/` führt zur Forecast-Übersicht; vor Gate A zeigt die Route einen typisierten Entwicklungszustand statt eines stillen Match-first Redirects (UX-DR2)
**And** jede Zeile zeigt Anstoß, Teams, 1X2-Wahrscheinlichkeiten, Ergebnis, Empfehlung, Konfidenz, Freeze-Zeit, Coverage und Modellstand aus derselben kanonischen Zeile wie Badge und Panel sowie Wetter aus dem Snapshot (FR-16, FR-13, AR-9, AR-24)
**And** die Empfehlungs-Spalte trägt sichtbar den Hinweis "Analyse-Demonstration, keine Wettberatung" (FR-13, AR-19)

**Given** anstehende Spiele ohne Vorhersage in der Liste
**When** die Tabelle rendert
**Then** tragen diese Zeilen die Kennzeichnung "keine Vorhersage · Datenlage" plus den vorberechneten Coverage-Grund statt leerer Zellen oder Fehler (FR-16, UX-DR5, UX-DR15, AR-24)

**Given** die geöffnete Tabelle
**When** der Nutzer einen Wettbewerbs-Filter-Chip aktiviert
**Then** filtert die Liste sofort auf den gewählten Wettbewerb, der aktive Chip ist sichtbar markiert und Mehrfachauswahl von Wettbewerbs-Chips ist möglich (FR-16, UX-DR8)

**Given** die geöffnete Tabelle
**When** der Nutzer einen sortierbaren Spaltenkopf bedient
**Then** sind die Spaltenköpfe Buttons mit aria-sort, der Sortier-Wechsel wird per aria-live angesagt, alle Zahlen stehen rechtsbündig in Mono mit tabular-nums (UX-DR7)

**Given** Spiele im vorberechneten Spielstatus beendet mit eingefrorener Vorhersage
**When** die Tabelle rendert
**Then** zeigen diese Zeilen das reale Ergebnis mit Treffer-Farbcodierung zweikanalig: Treffer mit hit-Tint plus Wortlabel, Fehltipp neutral, der Status kommt vorberechnet aus der Pipeline (FR-16, UX-DR5, AR-9)

**Given** ein Snapshot ohne anstehende Spiele
**When** die Tabelle öffnet
**Then** erscheint ein erklärender Leerzustand mit Hinweis auf den Datenstand statt einer leeren Tabelle oder eines Fehlers (UX-DR14)

**Given** der repräsentative Beispiel-Snapshot und die dokumentierte Referenzumgebung
**When** `/vorhersagen` in einem reproduzierbaren Performance-Check geöffnet wird
**Then** ist Tabelle oder definierter Leerzustand einschließlich Skeleton-Zeit in weniger als 2,0 Sekunden interaktiv (NFR-6)
**And** dokumentiert der Check Snapshot, Umgebung, fünf Messläufe und den schlechtesten Wert
**And** bleibt die Query-Anzahl bei wachsender Spielzahl konstant; ein Query je Zeile lässt den Check scheitern

### Story 5.4: Backtest- und Kalibrierungs-Report mit laufender Treffer-Statistik

As an Analyst,
I want den Backtest- und Kalibrierungs-Report des Vorhersagemodells als reguläre App-View inklusive einer laufenden Treffer-Statistik über die eingefrorenen Vorhersagen,
So that ich die Modellgüte gegen naive Baselines und den Quoten-Benchmark transparent und reproduzierbar prüfen kann.

**Acceptance Criteria:**

**Given** die abgedeckten Wettbewerbe mit Quoten-Abdeckung laut Daten-Katalog
**When** die Pipeline den Quoten-Bestand ingestiert
**Then** liest sie historische 1X2-Schlussquoten aus der per Inventur bestätigten Quelle (football-data.co.uk gemäß daten-katalog.md), legt sie im stats-Namensraum mit Herkunfts-Spalte ab und referenziert sie im Manifest samt Lizenz (AR-15)
**And** der Quell-Zugriff läuft cache-first, strikt sequenziell und unter Einhaltung der Rate Limits (NFR-2, AR-18)

**Given** ein Snapshot-Build mit trainiertem 1X2-Modell
**When** die Pipeline den Backtest rechnet
**Then** liegen Trefferquote, Brier Score und Log Loss auf einem fixierten temporalen Holdout als strukturierte Snapshot-Tabellen vor, mit model_version, Feature-Set, Splitmanifest und Testzeitraum je Kennzahl (FR-15, AR-16, AR-24, NFR-4)
**And** der Report enthält den Vergleich gegen die naiven Baselines Heimvorteil (konstante 1X2-Wahrscheinlichkeiten aus den Tendenz-Basisraten des Trainingszeitraums) und Elo-only (1X2-Wahrscheinlichkeiten allein aus der Elo-Differenz der Teams) sowie den Quoten-Benchmark auf identischen Testzeiträumen, die Baseline-Definitionen samt Parametern liegen justierbar in configs/domain.yaml (FR-15, AR-13)
**And** die Kalibrierungsdaten, Reliability/ECE und Coverage inklusive ausgeschlossener Spiele und Gründe liegen als strukturierte Rohreihen vor, nie als gerenderte Bilder (AR-11, AR-24)
**And** ein Test belegt, dass die Kalibrierungsmethode ausschließlich den getrennten Kalibrierungssplit sieht und der Holdout bis zur finalen Evaluation verborgen bleibt (AR-24)

**Given** fehlende Quoten für einen Teil des Testzeitraums
**When** die Pipeline den Quoten-Benchmark rechnet
**Then** wird der Benchmark nur auf dem quoten-abgedeckten Zeitraum ausgewiesen und diese Einschränkung im Report sichtbar gekennzeichnet, fehlende Quoten werden nie als 0 gewertet (AR-11, UX-DR21)
**And** gilt der Quoten-Benchmark je Wettbewerb nur bei Quoten-Abdeckung, Wettbewerbe ohne Quoten erscheinen im Report ausschließlich im Baseline-Vergleich mit sichtbarer Kennzeichnung (FR-15)
**And** ist das Schlagen des Quoten-Benchmarks kein Freigabekriterium; er dient ausschließlich als transparent eingeschränkter Vergleich (AR-24)

**Given** ein aktiver Snapshot mit Report-Tabellen
**When** der Nutzer den Modell-Report aus dem Vorhersagen-Bereich öffnet (UX-DR21)
**Then** rendert die App den Report als reguläre View über die API, keine statischen HTML- oder Notebook-Artefakte (AR-16)
**And** das Kalibrierungsdiagramm läuft über die zentrale Chart-Schicht mit tastatur-erreichbaren Tooltips, aria-label mit Kernaussage und zugänglicher Datentabelle (UX-DR11)
**And** die View zeigt model_version, Testzeitraum und Datenstand des Snapshots (NFR-5)

**Given** Spiele im vorberechneten Spielstatus beendet mit Ledger-Vorhersagen und ein nutzergesteuerter Refresh-Lauf aus Epic 1
**When** der Refresh neue Endergebnisse einliest
**Then** aktualisiert der Lauf die laufende Treffer-Statistik (Treffer, Fehltipps, Quote) ausschließlich auf Basis der eingefrorenen Ledger-Zeilen aus dem 1X2-Namespace data/predictions/1x2/ (FR-15, AR-9)
**And** der Report weist die laufende Statistik getrennt vom historischen Backtest aus, mit Zeitraum und Anzahl ausgewerteter Spiele (UX-DR21)

**Given** noch keine beendeten Spiele mit eingefrorener Vorhersage
**When** der Nutzer den Report öffnet
**Then** zeigt die laufende Treffer-Statistik einen erklärenden Leerzustand statt 0-%-Scheinwerten, der historische Backtest bleibt vollständig sichtbar (UX-DR14, AR-11)

## Epic 6: Transfer-Fit und Vereins-DNA — GESTRICHEN

> **GESTRICHEN am 2026-07-30, Entscheid Robin (Correct Course).** Das Projekt ist eine Machbarkeitsstudie zu Goalgebra Vision, dieser Umfang leistet dazu keinen Beitrag. Gestrichen, nicht verschoben (Streichungs-Regel des Correct Course vom 2026-07-26). Der Text bleibt als Beleg des geplanten und bewusst aufgegebenen Umfangs liegen, die Einträge sind aus dem Rumpf von sprint-status.yaml entfernt. Beleg: planning-artifacts/sprint-change-proposal-2026-07-30.md.

Nutzer legen persistente Vereinsprofile mit Auto-Vorschlag an, sehen je Spieler einen erklärten Fit-Score mit Teilscores und eine Transfererfolgs-Prognose mit Unsicherheitsband und pflegen je Vereinsprofil eine manuell kuratierte, lokal gespeicherte Kandidatenliste mit optionalen Filtern nach den Profil-Eingaben.

### Story 6.1: Vereinsprofile mit Spielstil-Dimensionen und Auto-Vorschlag

As a Scout,
I want Vereinsprofile mit Spielstil-Dimensionen, Liga, Budgetrahmen und Positionsbedarf anlegen, editieren und löschen, mit einem gekennzeichneten Auto-Vorschlag aus Teamdaten,
So that ich die Vereins-DNA einmal sauber festhalte und alle Fit-Bewertungen darauf aufbauen.

**Vorabentscheidung Spielstil-Taxonomie:** Sofern die Dateninventur keinen Widerspruch zeigt, gelten Ballbesitzorientierung (Ballbesitz-Perzentil), Direktheit (Anteil langer Bälle und Vorwärtsprogression), Flügelnutzung (Flanken- und Außenbahnanteil) und Defensivaktivität (Tacklings, Interceptions und Balleroberungen je gegnerischem Besitz). Alle Dimensionen liegen als Liga-/Saison-Perzentile auf 0 bis 100; nicht belegbare Dimensionen sind `null`, nie 0. Die Entscheidung wird vor Story-Start versioniert und anschließend in `configs/domain.yaml` übertragen.

**Acceptance Criteria:**

**Given** die vor Story-Start versionierte Spielstil-Taxonomie
**When** der Snapshot gebaut und die API gestartet wird
**Then** steht die Dimensionsliste samt Wertebereichen genau einmal in `configs/domain.yaml` und ist nirgends im Code hartkodiert (AR-13, AR-21)
**And** die API liefert Dimensionen und Schwellen als `meta.parameters` aus, sodass Formular und Fit-Score dieselbe Quelle nutzen (AR-13)

**Given** der Nutzer-Store `data/app.db` aus Epic 1
**When** die API mit dieser Story erstmals startet
**Then** legt die Migrationskette aus `core` die Vereinsprofil-Tabelle an und ausschließlich die API schreibt darauf (AR-6)
**And** gespeicherte Vereinsprofile überstehen App-Neustarts ohne Datenverlust (FR-32)

**Given** das Vereinsprofil-Formular im Bereich Vereins-Fit
**When** der Scout ein neues Profil ausfüllt
**Then** ist Speichern erst aktiv, wenn Vereinsname und Liga gesetzt sind (UX-DR20)
**And** Budgetrahmen und Positionsbedarf sind als Profilfelder erfassbar, editierbar und werden mit dem Profil in `app.db` persistiert (FR-32)
**And** jede Spielstil-Dimension zeigt ihren Zustand sichtbar an: Vorschlag, manuell gesetzt oder leer (UX-DR20)

**Given** mindestens ein gespeichertes Vereinsprofil
**When** der Scout es editiert, ein weiteres anlegt oder eines löscht
**Then** wirken alle drei Operationen über die API auf `app.db` und die Profil-Liste zeigt danach den korrekten Stand, mehrere Profile parallel sind möglich (FR-32, AR-6)
**And** Löschen verlangt eine Bestätigung und entfernt nur das gewählte Profil

**Given** ein Verein, dessen Teamdaten die Abdeckungs-Schwelle aus `configs/domain.yaml` erreichen
**When** der Scout den Auto-Vorschlag anfordert
**Then** werden die Spielstil-Dimensionen aus dem je Team vorberechneten Spielstil-Vektor vorbefüllt, den die Pipeline als Snapshot-Tabelle rechnet und die API nur liest (AR-8), jede vorgeschlagene Dimension ist als Vorschlag gekennzeichnet (FR-32)
**And** die Ableitungsvorschrift je Dimension (Quell-Metriken und Normierung auf den Wertebereich aus configs/domain.yaml) ist dokumentiert und im Daten-Bereich einsehbar (AR-13, NFR-5)
**And** jede Dimension bleibt einzeln editierbar und bietet die Aktion "Auf Vorschlag zurücksetzen" (UX-DR20)

**Given** ein Verein mit Teamdaten-Abdeckung unter der Schwelle
**When** der Scout den Auto-Vorschlag anfordert
**Then** erscheint kein Vorschlag, sondern eine erklärende Kennzeichnung mit dem Grund (Abdeckung unzureichend), kein Fehler und keine still leer gelassenen Felder (FR-32, UX-DR3)

**Given** es existiert noch kein Vereinsprofil
**When** der Scout den Bereich Vereins-Fit öffnet
**Then** erscheint der definierte Erst-Lauf-Leerzustand mit primärer Aktion zum Profil-Anlegen statt einer leeren Fläche (UX-DR14)

### Story 6.2: Fit-Score je Spieler und Vereinsprofil mit Teilscores und Erklärung

As a Scout,
I want je Spieler einen Fit-Score gegen ein wählbares Vereinsprofil mit Teilscores und Klartext-Erklärung,
So that ich Passung und Risiken eines Kandidaten für genau meinen Verein bewerten kann statt nur eine abstrakte Qualität.

**Acceptance Criteria:**

**Given** ein gespeichertes Vereinsprofil und der aktive Snapshot
**When** das Frontend den Fit-Score für einen Spieler anfragt
**Then** berechnet die API ihn on demand aus vorberechneten Snapshot-Artefakten (SV-Rating, Rolle, Perzentile aus Epic 4, Marktwert, Vertrag und Transfers aus Epic 3) plus dem Vereinsprofil aus `app.db`, als die dafür vorgesehene On-Demand-Ausnahme (AR-8)
**And** im Request-Pfad findet kein Training und kein Pipeline-Import statt (AR-2, AR-8)
**And** die Response trägt `meta` mit snapshot_id und Datenstand (AR-11)

**Given** ein berechneter Fit-Score
**When** er ausgeliefert wird
**Then** enthält er die Teilscores sportlich (Rolle und Leistungsniveau), stilistisch (Spielstil-Abgleich gegen das Vereinsprofil) und Umfeld (Liga-Sprung über die Elo-Differenz der Ligen, Ausland/Sprachraum über Nationalitäten und abgeleitete Sprachen aus Epic 3) plus Gesamtscore auf der Skala 0 bis 100 (Skala in configs/domain.yaml festgelegt) (FR-33)
**And** die Gewichtung der Teilscores steht dokumentiert in `configs/domain.yaml` und wird als `meta.parameters` mitgeliefert, kein Hardcoding (FR-33, AR-13)

**Given** ein berechneter Fit-Score
**When** der Nutzer die Erklärung öffnet
**Then** nennt eine Klartext-Erklärung mindestens je die zwei stärksten Passungs- und die zwei stärksten Risiko-Faktoren (Mindestanzahl als justierbarer Parameter in `configs/domain.yaml`, AR-13), deutsch aus dem Backend (FR-33, AR-11)
**And** die Erklärung ist von der Score-Anzeige aus einen Klick entfernt erreichbar (UX-DR21)

**Given** mindestens ein Vereinsprofil existiert
**When** ein Nutzer den Fit-Tab eines Spielerprofils öffnet
**Then** kann er ein Vereinsprofil wählen und sieht Fit-Score, Teilscores und Erklärung, der Absenz-Platzhalter aus Epic 3 ist damit gefüllt

**Given** es existiert noch kein Vereinsprofil
**When** ein Nutzer den Fit-Tab eines Spielerprofils öffnet
**Then** erscheint der erklärende Leerzustand mit primärer Aktion zum Anlegen eines Vereinsprofils, kein Fehler (UX-DR14)

**Given** ein Spieler ohne SV-Saisonrating oder ohne Rollen-Zuordnung (etwa unter der Minuten-Schwelle)
**When** der Fit-Score berechnet wird
**Then** wird der betroffene Teilscore mit Absenz-Grund aus dem festen Enum (etwa `below_threshold`) und deutschem Erklärtext als eingeschränkt gekennzeichnet statt einen vorgetäuschten Punktwert zu zeigen (AR-11)
**And** der Gesamtscore weist die reduzierte Konfidenz sichtbar an der Aussage aus, kein ML-Punktwert ohne Unsicherheit (UX-DR21)

**Given** derselbe Spieler, dasselbe Vereinsprofil und derselbe Snapshot
**When** der Fit-Score mehrfach angefragt wird
**Then** ist das Ergebnis deterministisch identisch (NFR-4)

### Story 6.3: Transfererfolgs-Modell: Training, Feature-Kodierungen und Güte-Report

As an Analyst,
I want ein auf historischen Transfers trainiertes Transfererfolgs-Modell mit dokumentierter Leihe-Heuristik und einem Güte-Report gegen eine benannte naive Baseline,
So that die Prognose auf belegter, reproduzierbarer Modellbasis steht und ich ihre Grenzen kenne.

**Acceptance Criteria:**

**Given** historische Transfers im Snapshot (Transferhistorie aus Epic 3)
**When** die Pipeline das Transfererfolgs-Modell trainiert
**Then** ist das Zielmaß der Einsatzminuten-Anteil der Folgesaison, trainiert mit temporalem Train/Test-Split auf Held-out-Transferjahrgängen und festen Seeds (FR-34, NFR-4)
**And** das Training läuft ausschließlich in der Pipeline, das serialisierte Modell-Artefakt liegt im Manifest referenziert mit model_version und Feature-Set-Referenz (AR-8, AR-15)
**And** die Story ist über pytest und Snapshot-Inspektion abnehmbar, ohne UI-Anteile

**Given** Transfers mit Ablöse-Betrag, ablösefreie Transfers und Transfers mit unbekannter Ablöse
**When** die Features aufbereitet werden
**Then** werden ablösefrei und unbekannt als getrennte Ausprägungen kodiert und unbekannt wird nie zu 0 (FR-34, AR-11, AR-17)
**And** ein Test belegt, dass die drei Fälle drei unterschiedliche Feature-Kodierungen erzeugen

**Given** die Leihe-Kennzeichnung ist nur heuristisch ableitbar (die Quelldaten führen kein Leihe-Flag)
**When** die Pipeline Leihen erkennt
**Then** nutzt sie die dokumentierte Hin- und Rücktransfer-Muster-Heuristik, deren Verfahrensbeschreibung Teil des Güte-Reports ist (FR-34)
**And** wird die Präzision der Heuristik auf einer dokumentierten Stichprobe von mindestens 50 manuell verifizierten Transfers gemessen und mit Umfang und Datum im Report ausgewiesen (FR-34)

**Given** ein abgeschlossener Trainings-Lauf
**When** der Snapshot gebaut wird
**Then** enthält er den Güte-Report (Prognosegüte gegen die naive Baseline "Vorsaison-Einsatzminuten-Anteil des Spielers" auf identischem Testzeitraum) als strukturierte Snapshot-Tabelle (FR-34, AR-16)

### Story 6.4: Transfererfolgs-Prognose mit Unsicherheitsband im Fit-Tab

As an Analyst,
I want je Spieler-Vereins-Kombination eine Transfererfolgs-Prognose als Spanne mit Unsicherheitsband im Fit-Tab sehen und den Güte-Report als App-View öffnen,
So that ich das Risiko eines Transfers datenbasiert einschätzen kann.

**Acceptance Criteria:**

**Given** das trainierte Modell-Artefakt aus Story 6.3 und ein gewähltes Vereinsprofil
**When** das Frontend die Prognose anfragt
**Then** rechnet die API sie on demand aus Spieler-Features und Vereinsprofil unter derselben On-Demand-Ausnahme wie der Fit-Score (FR-34, AR-8), ohne Training und ohne Pipeline-Import im Request-Pfad (AR-2)

**Given** ein Spieler und ein gewähltes Vereinsprofil
**When** die Vereins-Fit-Sektion seines Profils geöffnet wird
**Then** erscheint die Prognose für genau diese Spieler-Vereins-Kombination als Spanne mit Unsicherheitsband, Median-Marke und Baseline-Marke samt Unsicherheits-Fußnote (FR-34, UX-DR12)
**And** sie trägt den Experimentell-Dreiklang aus Tag "Experimentell", Intervall und Baseline-Vergleich, nie einen nackten Punktwert (UX-DR21, UX-DR6)
**And** dieselbe Spieler-ID liefert gegen zwei verschiedene Vereinsprofile unterschiedliche, je Profil deterministische Prognosen (FR-34, NFR-4)

**Given** der Güte-Report aus Story 6.3 im aktiven Snapshot
**When** ein Nutzer ihn öffnet
**Then** rendert er als reguläre App-View über die API, erreichbar aus dem Vereins-Fit-Bereich (analog zum Report-Muster aus UX-DR21), kein statisches HTML- oder Notebook-Artefakt (AR-16)

**Given** ein Spieler ohne ausreichende Datenbasis für die Prognose
**When** der Fit-Tab geöffnet wird
**Then** rendert die Prognose-Sektion als typisierte Absenz mit deutschem Erklärtext (Gapbox), nie als Fehler oder leere Fläche (AR-11, UX-DR3)

### Story 6.5: Kuratierte Kandidatenliste je Vereinsprofil

As a Scout,
I want je Vereinsprofil eine manuell kuratierte, lokal gespeicherte Kandidatenliste, die ich aus dem Spielerprofil heraus befülle und optional nach meinen Profil-Eingaben filtere,
So that ich meine Shortlist für den eigenen Verein selbst pflege und sie nach Neustart noch da ist.

**Acceptance Criteria:**

**Given** ein gespeichertes Vereinsprofil und ein geöffnetes Spielerprofil
**When** der Scout in der Vereins-Fit-Sektion des Profils die Aktion "In die Kandidatenliste aufnehmen" für ein gewähltes Vereinsprofil ausführt
**Then** persistiert die API den Kandidaten als Zeile im Nutzer-Store `app.db` (kanonische player_id, Vereinsprofil-Referenz, Aufnahme-Zeitpunkt), einziger Schreiber ist die API (FR-35, AR-5, AR-6)
**And** die Liste enthält ausschließlich manuell aufgenommene Spieler: kein systemgeneriertes Ranking, keine Fit-Score-Sortierung, keine Verfügbarkeits-Heuristik, keine automatische Befüllung (FR-35)
**And** die erneute Aufnahme desselben Spielers in dieselbe Liste erzeugt keinen Duplikat-Eintrag, sondern eine erklärende Rückmeldung (FR-35)

**Given** eine Kandidatenliste mit mindestens zwei Einträgen
**When** der Scout sie im Vereins-Fit-Bereich öffnet
**Then** liest die API sie als reguläre Nutzer-Store-Abfrage, im Request-Pfad läuft keine Rechnung über den Spielerbestand, die Kandidatenliste ist keine dritte On-Demand-Ausnahme (AR-6, AR-8)
**And** die Default-Reihenfolge ist der Aufnahme-Zeitpunkt, neue Einträge stehen am Ende, eine Score-Sortierung findet nicht statt (FR-35, UX-DR20)
**And** je Kandidat wird der Fit-Score (FR-33) mit Teilscores angezeigt, sofern das Vereinsprofil die dafür nötigen Angaben enthält, andernfalls rendert die Fit-Anzeige als typisierte Absenz mit deutschem Erklärtext (FR-33, AR-11)
**And** Kandidaten mit eingeschränkter Datenbasis (etwa Teilscore unter der Minuten-Schwelle) erscheinen degradiert gekennzeichnet mit Grund als deutschem Erklärtext statt mit Scheinpräzision (UX-DR20, AR-11)

**Given** eine Kandidatenliste mit Einträgen
**When** der Scout einen Kandidaten entfernt
**Then** entfernt die API genau diesen Eintrag aus `app.db` und die Liste zeigt danach den korrekten Stand (FR-35, AR-6)

**Given** eine gepflegte Kandidatenliste
**When** die App neu gestartet wird
**Then** ist die Liste unverändert und in derselben Reihenfolge abrufbar (FR-35, AR-6)

**Given** ein Vereinsprofil mit gepflegtem Positionsbedarf und Budgetrahmen
**When** der Scout die optionalen Filter nach den Profil-Eingaben aktiviert
**Then** filtert die API die Liste über optionale Query-Parameter (Positionsbedarf, Budget), ohne aktivierte Filter liefert sie die volle Liste als Default (FR-35)
**And** ein Kandidat mit NULL im gefilterten Feld (etwa unbekannter Marktwert) fällt nie stumm aus der Treffermenge, sondern bleibt mit typisierter Feld-Absenz und der Kennzeichnung "unbekannt" enthalten, NULL ist nie 0 (AR-11, AR-17, UX-DR15)
**And** lassen die aktiven Filter keinen Kandidaten übrig, erscheint ein erklärender Leerzustand mit Hinweis auf die aktiven Filter, kein Fehler und keine leere Tabelle (UX-DR14)

**Given** ein Vereinsprofil ohne gepflegten Positionsbedarf (in Story 6.1 optional)
**When** der Scout die Kandidatenliste öffnet
**Then** zeigt sie die volle Liste, der Positionsbedarf-Filter ist als nicht verfügbar gekennzeichnet mit dem Grund (kein Positionsbedarf im Profil), kein Fehler und kein Leerzustand (FR-35, UX-DR3)

**Given** die Kandidatenliste als Hybrid-Ressource (Fit-Anzeige aus dem Snapshot, Listen-Einträge aus dem Nutzer-Store)
**When** das Frontend sie lädt oder mutiert
**Then** keyt der Query-Hook auf (snapshot_id, Profil-Änderungsstand) und jede Listen-Mutation (aufnehmen, entfernen) sowie jeder Profil-Edit invalidieren die Query (AR-12)

**Given** eine Kandidatenliste mit einem Spieler, der im neu aktivierten Snapshot nicht enthalten ist
**When** die Liste nach dem Snapshot-Wechsel geöffnet wird
**Then** bleibt der Eintrag erhalten (Nutzer-Store-Referenzen werden bei Snapshot-Wechseln nie gelöscht oder kaskadiert) und rendert als typisierte Absenz mit deutschem Erklärtext (AR-6, AR-11)

**Given** ein Vereinsprofil ohne aufgenommene Kandidaten
**When** der Scout die Kandidatenliste öffnet
**Then** erscheint der definierte Erst-Lauf-Leerzustand mit erklärendem Hinweis, dass Kandidaten aus dem Spielerprofil heraus aufgenommen werden, kein Fehler (UX-DR14)

## Epic 7: Forecast Plus und berichteter Spielerkontext — GESTRICHEN

> **GESTRICHEN am 2026-07-30, Entscheid Robin (Correct Course).** Das Projekt ist eine Machbarkeitsstudie zu Goalgebra Vision, dieser Umfang leistet dazu keinen Beitrag. Gestrichen, nicht verschoben (Streichungs-Regel des Correct Course vom 2026-07-26). Der Text bleibt als Beleg des geplanten und bewusst aufgegebenen Umfangs liegen, die Einträge sind aus dem Rumpf von sprint-status.yaml entfernt. Beleg: planning-artifacts/sprint-change-proposal-2026-07-30.md.

Nutzer erhalten in getrennten Ausbauschritten eine voraussichtliche Aufstellung, einen experimentellen Spielerforecast und später einen quellengebundenen berichteten Spielerkontext ohne Charakterbewertung oder Einfluss auf sportliche Modelle.

**Gate 7A – Forecast Plus:** Stories 7.1 und 7.2 nach Epic 4, mit eigenem Abschluss.

**Gate 7B – Berichteter Spielerkontext:** Stories 7.3 und 7.4 nach Epic 6, mit eigenem Abschluss.

Epic 6 und Gate 7A sind voneinander unabhängig. Die Basis-Aufstellungsprognose und der Spielerforecast bleiben kontext-/newsfrei.

### Story 7.1: Voraussichtliche Aufstellung mit Konfidenz und Abgleich

As a Trainer,
I want vor Anpfiff die voraussichtliche Aufstellung beider Teams mit Konfidenz und historischer Trefferquote sehen und nach Spielende den Abgleich prognostiziert vs. real,
So that ich meine Spielvorbereitung auf die wahrscheinlichste Gegner-Elf ausrichten kann und weiß, wie verlässlich die Prognose ist.

**Acceptance Criteria:**

**Given** ein anstehendes Spiel eines abgedeckten Wettbewerbs mit ausreichender historischer Aufstellungs-Datenbasis mindestens eines Teams
**When** der Snapshot-Build den Freeze-Schritt ausführt
**Then** erzeugt die Pipeline je Team mit ausreichender Datenbasis eine Aufstellungs-Prognose (Formation plus elf Starter) als vorberechnetes ml-Artefakt (FR-9, AR-8)
**And** schreibt sie vor Anpfiff in den Aufstellungs-Namespace des append-only Prognose-Ledgers (data/predictions/lineup/, Schlüssel game_id, model_version, snapshot_id), alle erzeugten Team-Prognosen eines Spiels liegen in genau einer kanonischen Ledger-Zeile und ein Team ohne Datenbasis ist darin als Absenz vermerkt, nach Anpfiff nie verändert, Leser lesen den Aufstellungs-Namespace, nie rekursiv über den Ledger-Root (AR-9)
**And** die Basis-Prognose bezieht ihre Features ausschließlich aus definierten Feature-Views ohne berichteten Spielerkontext, nachweisbar über die Feature-Set-Referenz (AR-15)
**And** der Lineage-Test belegt, dass diese Basis-Version unabhängig von Stories 7.3/7.4 reproduzierbar bleibt; eine spätere verfügbarkeitsangereicherte Version erhält eine eigene model_version

**Given** ein anstehendes Spiel mit geschriebener Aufstellungs-Prognose
**When** ein Nutzer den Aufstellungen-Tab des Spieldetails öffnet
**Then** zeigt die Spielfeld-Grafik aus Epic 2 die prognostizierte Startelf mit Formation, Rückennummern und zweikanaligem Team-Encoding (UX-DR13)
**And** ist die Ansicht klar als Prognose gekennzeichnet mit dem Wortlaut "Prognose · Konfidenz X %" (FR-9, UX-DR15)
**And** nennt sie die historische Trefferquote des Modells je Team, berechnet von der Pipeline auf temporalem Split mit festen Seeds (FR-9, NFR-4)

**Given** ein beendetes Spiel, für das vor Anpfiff eine Prognose im Ledger liegt
**When** ein Nutzer den Aufstellungen-Tab öffnet
**Then** ist der Abgleich einsehbar: wie viele der elf prognostizierten Starter real in der Startelf standen (FR-9)
**And** die Treffer-Ableitung stammt aus der Pipeline, das Frontend rechnet sie nie selbst (AR-9)
**And** getroffene und verfehlte Prognose-Spieler sind zweikanalig unterscheidbar, Farbe ist nie alleiniger Träger (UX-DR16)

**Given** ein anstehendes Spiel, bei dem nur ein Team die Datenschwelle aus configs/domain.yaml erreicht (AR-13)
**When** der Aufstellungen-Tab geöffnet wird
**Then** zeigt der Tab die einseitige Prognose des abgedeckten Teams und das andere Team rendert als Gapbox mit Absenz-Erklärtext (AR-11, UX-DR3)

**Given** ein beendetes Spiel mit Ledger-Prognose, dessen reale Aufstellung nicht im Snapshot liegt
**When** der Aufstellungen-Tab geöffnet wird
**Then** rendert der Abgleich als typisierte Absenz mit deutschem Erklärtext statt falscher oder leerer Werte (AR-11)

**Given** ein anstehendes Spiel ohne Aufstellungs-Prognose, etwa weil die Datenbasis beider Teams unter der Schwelle aus configs/domain.yaml liegt (AR-13)
**When** der Aufstellungen-Tab geöffnet wird
**Then** liefert die API eine typisierte Absenz mit Enum no_prediction und deutschem Erklärtext statt Fehler oder Nullwerten (AR-11)
**And** das Frontend rendert den bereits in Epic 2 angelegten Absenz-Zustand als Gapbox, ohne UI-Umbau (UX-DR3)

### Story 7.2: Experimenteller Nächstes-Spiel-Forecast je Spieler

As a Scout,
I want je Spieler mit anstehendem Spiel einen als experimentell gekennzeichneten Forecast des erwarteten SV-Ratings und der Torbeteiligungs-Wahrscheinlichkeit,
So that ich vor dem Spieltag eine ehrliche, mit Unsicherheit ausgewiesene Einschätzung habe, wie der Spieler abschneiden dürfte.

**Acceptance Criteria:**

**Given** ein Spieler mit anstehendem Spiel und ausreichender SV-Rating-Historie aus Epic 4
**When** der Snapshot-Build den Freeze-Schritt ausführt
**Then** berechnet die Pipeline den Forecast als vorberechnetes ml-Artefakt: erwartetes SV-Rating als Intervall und Torbeteiligungs-Wahrscheinlichkeit (AR-8)
**And** schreibt ihn vor Anpfiff append-only in den Spieler-Namespace des Prognose-Ledgers (data/predictions/player/, Schlüssel game_id, player_id, model_version, snapshot_id), kanonische Zeile je Spiel-Spieler-Paar, nach Anpfiff nie verändert, Leser lesen den Spieler-Namespace, nie rekursiv über den Ledger-Root (AR-9)
**And** jedes Artefakt trägt model_version und Feature-Set-Referenz, News-Daten sind in den Feature-Views nicht referenzierbar (AR-15)

**Given** ein Spielerprofil mit vorliegendem Forecast
**When** ein Nutzer das Profil öffnet
**Then** füllt der Forecast den in Epic 3 angelegten Absenz-Platzhalter: Rating-Intervall als Band mit Median-Marke, Baseline-Marke (Saisonmittel des Spielers) und Unsicherheits-Fußnote (UX-DR12)
**And** zeigt die Torbeteiligungs-Wahrscheinlichkeit als Prozentwert mit Unsicherheitsausweis (FR-36, NFR-5) neben dem Rating-Band, ebenfalls unter dem Experimentell-Tag
**And** trägt den vollständigen Experimentell-Dreiklang aus Tag "Experimentell" (UX-DR6), Unsicherheitsintervall und Baseline-Vergleich (UX-DR21)
**And** nennt den Kontext des anstehenden Spiels: Gegnerstärke (ClubElo-Rating des Gegnervereins zum Snapshot-Stichtag als Proxy), Heim/Auswärts und aktuelle Form (Punkteschnitt der letzten N Spiele, N aus configs/domain.yaml, AR-13)

**Given** der Modell-Report im aktiven Snapshot
**When** ein Analyst ihn aus dem Vorhersagen-Bereich öffnet (UX-DR21)
**Then** weist er die Forecast-Güte gegen die naive Baseline (Saisonmittel des Spielers) auf temporalem Split mit festen Seeds aus (NFR-4)
**And** liegt als strukturierte Snapshot-Tabelle vor und rendert als reguläre App-View über die API, nicht als statisches HTML- oder Notebook-Artefakt (AR-16)

**Given** ein Spieler ohne anstehendes Spiel oder mit Einsatzzeit unter der Minuten-Schwelle aus configs/domain.yaml (AR-13)
**When** sein Profil geöffnet wird
**Then** liefert die API eine typisierte Absenz (no_prediction bzw. below_threshold) mit deutschem Erklärtext, nie eine 0 als Ersatzwert (AR-11)

### Story 7.3: Offizieller Feed-Ingest und Spielerzuordnung

As an Analyst,
I want zugelassene offizielle Feeds regelkonform sammeln, deduplizieren und sicher Spielern zuordnen,
So that Goalgebra später berichteten Kontext mit überprüfbarer Herkunft anzeigen kann, ohne Artikel zu scrapen oder Volltexte zu kopieren.

**Acceptance Criteria:**

**Given** die Source Registry
**When** eine Feed-Quelle registriert wird
**Then** definiert sie Transport, `article_fetch_allowed`, zulässige Speicherfelder, Zusammenfassungsmodus, Retention und Rate Limits genau einmal (AR-23)
**And** ist für Transfermarkt der Transport `rss` und `article_fetch_allowed: false`; ein Netzwerktest schlägt bei Zugriffen auf Spieler- oder Artikelseiten fehl (FR-37, NFR-7)

**Given** ein laufender Refresh mit einer zugelassenen Feed-Quelle
**When** der Feed-Schritt ausgeführt wird
**Then** persistiert die Pipeline ausschließlich Feed-ID, Titel, Teaser, Quelle, Zeitstempel und Originallink im append-only Raw-Bestand, nie Volltext oder Bild (AR-4, AR-23, NFR-7)
**And** dedupliziert sie über Feed-ID beziehungsweise normalisierten Link und Zeitfenster; wiederholtes Pollen erzeugt kein Duplikat (FR-39)
**And** protokolliert sie Rate-Limit-Verbrauch und Quellfehler, ohne den Gesamt-Refresh abzubrechen (FR-47)

**Given** gesammelte Feed-Items und der Gazetteer aus Epic 3
**When** der Snapshot-Build die Spielerzuordnung rechnet
**Then** werden sichere Treffer Spielern zugeordnet und unsichere Items bleiben unmatched (AR-5)
**And** weist ein strukturierter Stichprobenreport Umfang, Datum und False-positive-Quote aus; unmatched ist besser als falsch zugeordnet (FR-39)

### Story 7.4: Quellengebundene Ereignisse, Zusammenfassung und Kontext-UI

As a Scout,
I want zeitgebundene berichtete Ereignisse mit Herkunft, Status und vorsichtiger Zusammenfassung im Spielerprofil lesen,
So that ich Recherchekontext erhalte, ohne dass Goalgebra daraus Charakterurteile oder sportliche Scores erzeugt.

**Acceptance Criteria:**

**Given** gesammelte, Spielern zugeordnete Feed-Items aus Story 7.3
**When** der Snapshot-Build läuft
**Then** kann daraus ein Ereignis der Kategorien Verfügbarkeit, Disziplin, berichtetes Trainingsverhalten, zugeschriebenes Führungs-/Teamverhalten, Transfer oder Sonstiges entstehen (FR-38)
**And** trägt jedes Ereignis Quellitem-Referenzen, Datum, Zeitraum, Konfidenz und Status `confirmed`, `reported`, `unconfirmed` oder `disputed` (AR-23)
**And** verbietet das Schema Felder und Scores für Charakter, Professionalität, Reputation, Persönlichkeit und medizinische Diagnose (FR-38)

**Given** eine Quelle mit `summary_mode: llm`
**When** eine Zusammenfassung erzeugt wird
**Then** persistiert sie Modell-, Prompt- und Quellitem-Provenienz und trennt belegte Information, Attribution und Widersprüche (FR-39, AR-23)
**And** werden unbelegte Claims verworfen; bei Ambiguität oder zu geringer Quellenlage erscheint ein neutrales Template oder keine Zusammenfassung (FR-39)

**Given** die Feature-Views aller sportlichen Modelle und Kandidatenqueries
**When** ein Lineage-Test die Feature-Set-Referenzen aller ml-Artefakte prüft
**Then** referenzieren 1X2, Rating, Similar Player, Fit, Transfer-/Spielerforecast und Kandidatenliste weder Feed-Items noch Ereignisse oder Zusammenfassungen (AR-15, FR-38)
**And** darf ausschließlich grobe, separat bestätigte Verfügbarkeit eine neue model_version der Aufstellungsprognose anreichern; Quelle und Status werden am betroffenen Spieler ausgewiesen (AR-15)

**Given** ein Spielerprofil mit zugeordnetem Kontext
**When** der Nutzer „Berichteter Kontext“ öffnet
**Then** zeigt jede Karte Titel, Teaser, Quelle, Datum, Originallink, Ereignistyp, Status, Konfidenz und Zeitraum (UX-DR20)
**And** steht permanent „Berichteter Kontext – keine Charakterdiagnose und keine sportliche Bewertung.“ (FR-39)
**And** rendert fehlender oder widersprüchlicher Kontext als erklärender Leer-/Disputed-Zustand, nie als Fehler oder definitive Charakteraussage (UX-DR14)

## Epic 8: Goalgebra Vision — verpflichtender Praktikumsstrang

Nutzer laden ein Spielvideo hoch, verfolgen die asynchrone CV-Analyse mit Phase, Fortschritt und Abbruch und erkunden Distanzen, Geschwindigkeiten, Sprints, Ballbesitz, 2D-Replay und Heatmaps mit Qualitäts-Kennzeichnung und manueller Team-Korrektur.

### Story 8.1: Video-Upload mit Aufnahme-Anforderungen und Pre-Flight-Eignungs-Check

As a Scout,
I want ein Spielvideo mit klar dokumentierten Aufnahme-Anforderungen hochladen und vor der teuren Voll-Analyse einen schnellen Eignungs-Check erhalten,
So that ich keine Rechenzeit auf ungeeignetes Material verschwende und ungeeignete Aufnahmen sofort verständlich erklärt bekomme statt still zu scheitern.

**Acceptance Criteria:**

**Given** der Video-Analyse-Bereich enthält noch keine Analysen
**When** der Scout den Bereich öffnet
**Then** erscheint der Erst-Lauf-Leerzustand mit primärer Upload-Aktion, den dokumentierten Aufnahme-Anforderungen (erhöhte, feste Kamera an der Mittellinie, Weitwinkel, Vollfeld) und den Grenzen für Format, Größe und Länge (FR-40, UX-DR14)
**And** die Grenzwerte kommen aus configs/domain.yaml und erscheinen als meta.parameters in der API, kein Hardcoding (AR-13)

**Given** eine Videodatei verletzt eine der dokumentierten Grenzen (Format, Größe oder Länge)
**When** der Scout den Upload startet
**Then** blockiert die API den Upload vor jedem Job-Start mit einer verständlichen deutschen Meldung, die die verletzte Grenze und den gemessenen Wert der Datei nennt (FR-40)
**And** der Fehler kommt als RFC-9457 problem+json (AR-17)
**And** es entsteht weder ein Analyse-Eintrag noch ein Job, kein stiller Fehllauf

**Given** eine Videodatei innerhalb aller Grenzen
**When** der Upload abgeschlossen ist
**Then** legt die API zuerst die Analyse-Metadaten-Zeile im Nutzer-Store an und speichert das Video unter `data/cv/<analyse-id>/input/`; weitere Artefakte folgen der Struktur `preflight/`, `tracks/`, `calibration/`, `metrics/`, `quality/`, `replay/` plus `manifest.json` (AR-7, AR-22)
**And** startet danach den Pre-Flight-Eignungs-Check als eigenen detachten Job mit atomar geschriebener status.json (Zustands-Enum, Phase, Fortschritt, PID, Heartbeat) und Klartext-Log (AR-10)
**And** der Check misst definierte Eignungs-Kriterien modellfrei über klassische Bildverarbeitung (Mindestanzahl detektierter Feldlinien in N Stichproben-Frames und eine erfolgreiche Probe-Homographie), ohne Abhängigkeit zur Detektionsmodell-Wahl aus Story 8.2, die Schwellen und die Frame-Anzahl liegen in configs/domain.yaml und erscheinen als meta.parameters (FR-40, AR-13)
**And** der Voll-Lauf startet nicht automatisch

**Given** der Pre-Flight-Check unterschreitet mindestens eine Eignungs-Schwelle aus configs/domain.yaml (z. B. zu wenige detektierte Feldlinien für die Kalibrierung)
**When** das Check-Ergebnis in der App ankommt
**Then** zeigt die App eine Warnung, die die unterschrittene Schwelle und den gemessenen Wert auf Deutsch nennt, mit einer expliziten Fortfahren-Option (FR-40)
**And** die Bestätigung wird als Zustand der Analyse im Nutzer-Store persistiert und kein Job startet automatisch, das Gate-Verhalten des Voll-Laufs prüft Story 8.2 über ihr Given (AR-10)

**Given** der Pre-Flight-Check bestätigt die Eignung
**When** das Ergebnis vorliegt
**Then** zeigt die App den Eignungs-Befund und die Aktion zum Start des Voll-Laufs, ohne den Lauf automatisch zu beginnen (AR-10)

**Given** mindestens eine hochgeladene Analyse existiert
**When** der Scout die Analyse-Liste öffnet
**Then** zeigt jede Zeile einen ehrlichen Status (Eignungs-Check läuft, wartet auf Bestätigung, fehlgeschlagen mit Klartext-Grund) (UX-DR20)
**And** ein fehlgeschlagener Eignungs-Check ist neu startbar (UX-DR20)

**Given** eine vorhandene Analyse in beliebigem Status
**When** der Scout sie löscht
**Then** bricht die API einen laufenden Job der Analyse kooperativ ab, löscht zuerst die Nutzer-Store-Zeile und danach die Dateien unter data/cv/<analyse-id>/ (AR-7, AR-10)
**And** die Analyse verschwindet aus der Liste, ohne dass verwaiste Metadaten zurückbleiben

### Story 8.2: Modell-Wahl und Tracking-Lauf: Objekterkennung, Team-Zuordnung und Tracking als asynchroner Job mit Fortschritt und Abbruch

As an Analyst,
I want die Tracking-Hälfte der CV-Analyse (Objekterkennung, Team-Zuordnung, Spieler- und Ball-Tracking) als asynchronen Job mit sichtbarer Phase, Fortschritt und Abbruch-Möglichkeit verfolgen,
So that ich lange Tracking-Läufe kontrolliert im Blick behalte und die Analyse auf einer dokumentiert lizenz-sauberen Modellbasis läuft.

**Auswahl-Gate vor Story-Start:** Mindestens zwei lizenzzulässige Detector-/Tracker-Kombinationen werden auf demselben annotierten Segment des versionierten Referenzvideos verglichen. Der Entscheid dokumentiert Kandidaten, Versionen, Lizenz, Hardware, Laufzeit, Detection Precision/Recall, Track-Abdeckung und ID-Wechsel. Der Entscheid stützt sich auf die dokumentierten Kennzahlen plus eine qualitative Sichtprüfung über repräsentatives Zielmaterial. Muss-Schwellen (blockierend): Lizenz-Sauberkeit sowie ein Worst-Case-Detektions-Boden (Precision/Recall auf dem Nacht-Referenz-Segment) in `configs/domain.yaml`. Berichtete Kennzahlen (nicht blockierend): Track-Abdeckung und ID-Wechsel sind auf diesem Material strukturell durch Recall gedeckelt bzw. jenseits publizierter SOTA, sie werden dokumentiert und speisen die „eingeschränkt belastbar"-Degradation (8.3B, SM-V2), statt den Modell-Entscheid zu blockieren. Gewählt wird der bestbelegte Kandidat. Beleg der Neuverankerung: Correct-Course 2026-07-22 (sprint-change-proposal-2026-07-22.md).

**Acceptance Criteria:**

**Given** die gewählten Detektions- und Tracking-Modelle (die Wahl fällt in dieser Story, AR-21)
**When** das Manifest der Analyse geprüft wird
**Then** referenziert es jedes CV-Modell-Artefakt mit Lizenz und Trainingsdaten-Herkunft (AR-15), die Lizenz stammt aus einer dokumentierten Allowlist in configs/ (kein AGPL-lizenziertes YOLO, keine rein nicht-kommerziellen Gewichte) und ein Test bricht bei Artefakten ohne Lizenz-Referenz (NFR-7)
**And** trägt das Manifest Input-Hash, Modell-/Tracker-Versionen, Parameter, Artefakt-Stand und die Qualitäts-Schwellen des Laufs (AR-22)

**Given** ein bestandener oder trotz Warnung bestätigter Eignungs-Check aus Story 8.1
**When** der Analyst den Voll-Lauf startet
**Then** läuft die CV-Pipeline als detachter Subprozess über die Job-Infrastruktur mit den sichtbaren Phasen Objekterkennung, Team-Zuordnung, Spieler-Tracking und Ball-Tracking (FR-41, AR-10)
**And** die Analyse-Detailseite zeigt Phase und Fortschritt per Kurz-Polling auf GET /jobs/{id}, ohne WebSocket, SSE oder Queue (AR-10)
**And** Phasenwechsel werden per aria-live angesagt (UX-DR16)

**Given** ein laufender Voll-Lauf
**When** der Analyst den Abbruch auslöst
**Then** beendet sich der Job kooperativ über die Cancel-Datei an einem definierten Haltepunkt, wobei Haltepunkte auch innerhalb langer Phasen liegen (z. B. an Frame-Batch-Grenzen des Trackings), sodass der Abbruch nicht erst am Phasenende wirkt (FR-41, AR-10)
**And** die Analyse erscheint in der Liste als abgebrochen und ist neu startbar (UX-DR20)

**Given** der Lauf schlägt in einer Tracking-Phase fehl (z. B. die Objekterkennung findet dauerhaft keine Spieler)
**When** der Job endet
**Then** zeigt die Liste den Status fehlgeschlagen mit deutschem Klartext-Grund aus dem Job-Log, nie einen stillen Fehllauf (FR-40, UX-DR20)
**And** die Analyse ist neu startbar

**Given** ein laufender oder unterbrochener Job
**When** API und App neu gestartet werden
**Then** re-discovert die API Jobs nach dem Neustart und markiert verwaiste Jobs (ausgebliebener Heartbeat) als fehlgeschlagen mit Klartext-Grund (AR-10)

**Given** persistierte Tracking-Ergebnisse unter data/cv/<analyse-id>/
**When** die Artefakte geprüft werden
**Then** enthalten die Tracks nur anonyme Track-IDs und keinerlei Verknüpfung zu player_id oder anderen kanonischen Personen-IDs (AR-5, AR-7)

**Given** ein bereits laufender CV-Voll-Lauf
**When** ein zweiter Voll-Lauf gestartet werden soll
**Then** lehnt die API den Start mit verständlicher Meldung ab, Single-Flight über `data/jobs/.vision.lock` (AR-10)
**And** ein paralleler Snapshot-/Forecast-Refresh wird nicht durch das Vision-Lock blockiert; eine Ressourcenrichtlinie darf ihn nur mit eigenem Klartextgrund verhindern (AR-10, AR-22)

### Story 8.3: Feldkalibrierung, Kamerabewegungs-Kompensation und Kennzahlen-Aggregation mit persistenten Ergebnissen

As an Analyst,
I want dass die Analyse die Tracks über Feldkalibrierung und Kamerabewegungs-Kompensation in reale Feldkoordinaten bringt und daraus Distanzen, Geschwindigkeiten, Sprints, Ballbesitz sowie Pass- und Schuss-Heuristiken als persistierte Artefakte berechnet,
So that die Ergebnisansicht auf fertigen Kennzahlen aufsetzt und ich Ergebnisse auch nach einem Neustart wieder aufrufen kann.

**Getrennte Abnahme-Gates:** **8.3A Geometrie** umfasst Feldkalibrierung, Kamerakompensation, Pitch-Koordinaten und Reprojektionsgüte. **8.3B Aggregation** umfasst physische Metriken, Ballbesitz sowie Pass-/Schuss-Heuristiken und beginnt erst nach grünem 8.3A. Pass-/Schuss-Heuristiken werden gegen mindestens zehn annotierte Videominuten ausgewiesen. Startschwellen sind Pass-Präzision ≥ 0,70 und Schuss-Präzision ≥ 0,60; Recall und Stichprobengröße werden immer berichtet. Unterhalb der Schwelle bleibt der Wert sichtbar als „eingeschränkt belastbar“ degradiert und darf Gate B nicht als belastbare Kennzahl passieren.

**Acceptance Criteria:**

**Given** die Tracking-Phasen aus Story 8.2
**When** der Voll-Lauf weiterläuft
**Then** durchläuft derselbe Job die zusätzlichen sichtbaren Phasen Feldkalibrierung und Kamerabewegungs-Kompensation mit Phase, Fortschritt und Abbruch wie in Story 8.2 (FR-41, AR-10)

**Given** eine erfolgreiche Feldkalibrierung
**When** die Positionsdaten persistiert werden
**Then** liegen alle Positionsdaten über die Homographie im kanonischen Pitch-Frame 105 × 68 Meter mit Ursprung unten links, Angriffsrichtung als eigenes Feld (AR-14)

**Given** kompensierte Positionsdaten im Pitch-Frame
**When** die Kennzahlen-Aggregation als letzter Schritt des Voll-Laufs läuft
**Then** berechnet und persistiert der Job je anonymem Track Distanz, Durchschnitts- und Spitzengeschwindigkeit sowie Sprint-Anzahl und je Team Ballbesitz sowie heuristisch erkannte Pässe und Schüsse als Artefakte unter data/cv/<analyse-id>/ (FR-42, AR-7)
**And** persistiert der Job die Track-Abdeckung (Anteil der Videozeit mit gehaltenem Track, je Track und gesamt) und die Kalibrierungsgüte (mittlerer Reprojektionsfehler der Homographie in Metern über definierte Stichproben-Frames) als Qualitäts-Artefakte unter data/cv/<analyse-id>/ (FR-43), Story 8.5 liest sie nur noch und vergleicht gegen die Schwellen aus configs/domain.yaml (AR-13)
**And** die Sprint-Schwelle stammt aus configs/domain.yaml, kein Hardcoding (AR-13)
**And** Zeiträume ohne erkannten Ball fließen nicht in den Ballbesitz ein, der abgedeckte Anteil der Spielzeit wird als eigenes Feld persistiert und nichts wird mit 0 aufgefüllt (AR-11)

**Given** der Voll-Lauf schlägt fehl (z. B. die Kalibrierung verliert das Feld dauerhaft)
**When** der Job endet
**Then** zeigt die Liste den Status fehlgeschlagen mit deutschem Klartext-Grund aus dem Job-Log, nie einen stillen Fehllauf (FR-40, UX-DR20)
**And** die Analyse ist neu startbar

**Given** ein abgeschlossener Voll-Lauf
**When** API und App neu gestartet werden
**Then** liegen alle Ergebnis-Artefakte unter data/cv/<analyse-id>/, die Metadaten im Nutzer-Store und die Analyse ist nach dem Neustart wieder aufrufbar (FR-41, AR-7)

### Story 8.4: CV-Ergebnisansicht mit Kennzahlen, Heatmaps und 2D-Feld-Replay

As a Trainer,
I want die Analyse-Ergebnisse mit Laufleistung, Geschwindigkeiten, Sprints, Ballbesitz, erkannten Pässen und Schüssen, Heatmaps und einem 2D-Feld-Replay erkunden,
So that ich Amateur-Spiele ohne teure Profi-Systeme datenbasiert nachbereiten kann.

**Acceptance Criteria:**

**Given** eine abgeschlossene Analyse
**When** der Trainer die Ergebnisansicht öffnet
**Then** zeigt eine sortierbare Tabelle je anonymem Track Distanz, Durchschnittsgeschwindigkeit, Spitzengeschwindigkeit und Sprint-Anzahl, jede Zahl rechtsbündig in Mono mit tabular-nums und aria-sort auf den Spaltenköpfen (FR-42, UX-DR7)
**And** die Sprint-Schwelle stammt aus configs/domain.yaml und ist per Tooltip aus meta.parameters erklärt (AR-13, UX-DR15)

**Given** die Ergebnisansicht
**When** Ballbesitz und Ereignisse angezeigt werden
**Then** erscheinen Ballbesitz je Team sowie die Zählungen erkannter Pässe und Schüsse, beide Ereignis-Zählungen tragen ein sichtbares Heuristik-Tag (FR-42, UX-DR6)
**And** der vom Ball-Tracking abgedeckte Anteil der Spielzeit wird an der Ballbesitz-Anzeige ausgewiesen, die Berechnungsregel dazu (Zeiträume ohne erkannten Ball fließen nicht ein, nichts wird mit 0 aufgefüllt) liegt in Story 8.3 (AR-11)

**Given** die Ergebnisansicht mit vorhandenen Tracking-Daten
**When** das 2D-Feld-Replay dargestellt wird
**Then** startet es nie automatisch und bietet Transportsteuerung mit Play/Pause, Scrubbing und Geschwindigkeitsstufen, tastaturbedienbar über Leertaste und Pfeiltasten (UX-DR13)
**And** die Spieler-Marker sind Kreise mit zweikanaligem Team-Encoding (ein Team gefüllt accent, das andere offen mit Stroke, Legende mit Team-Bezeichnung) auf der pitch-Fläche im kanonischen Koordinatensystem (UX-DR13, AR-14)
**And** der Ball rendert als eigener Marker und wird in Zeiträumen ohne erkannten Ball ausgeblendet statt an letzter Position eingefroren, konsistent zur Ballbesitz-Absenz-Regel (AR-11)

**Given** die Ergebnisansicht
**When** Heatmaps angezeigt werden
**Then** gibt es Heatmaps je Track und je Team, gerendert über die zentrale Chart-Schicht (D3-Scales plus Canvas, kein Direkt-Import in Feature-Code) mit aria-label und zugänglicher Datentabelle (FR-42, UX-DR11)
**And** die Thermik ist helligkeitsmonoton mit Verlaufs-Legende und 1px-Konturlinie der hot-Zone (UX-DR12)

**Given** die Metadaten einer Analyse existieren im Nutzer-Store, aber Artefakt-Dateien unter data/cv/<analyse-id>/ fehlen
**When** die Ergebnisansicht angefragt wird
**Then** liefert die API 200 mit typisierter Absenz und deutschem Erklärtext statt eines 500 (AR-7, AR-11)
**And** das Frontend rendert die betroffenen Panels als Gapbox statt als Fehler oder leere Fläche (UX-DR3)

### Story 8.5: Qualitäts-Kennzeichnung und manuelle Team-Korrektur mit Re-Aggregation

As an Analyst,
I want eine ehrliche Qualitäts-Kennzeichnung je Analyse und die Möglichkeit, falsch zugeordnete Spieler manuell dem richtigen Team zuzuweisen,
So that ich die Belastbarkeit der Zahlen einschätzen kann und Team-Statistiken nach einer Korrektur wieder stimmen.

**Acceptance Criteria:**

**Given** eine abgeschlossene Analyse
**When** die Ergebnisansicht geladen ist
**Then** zeigt sie Track-Abdeckung (Anteil der Videozeit mit gehaltenem Track, je Track und gesamt) und Kalibrierungsgüte direkt an den Kennzahlen, nicht versteckt (FR-43, UX-DR21)
**And** unterschreitet die Qualität dokumentierte Schwellen aus configs/domain.yaml, werden betroffene Kennzahlen sichtbar als eingeschränkt belastbar gekennzeichnet statt mit Scheinpräzision angezeigt (AR-13, UX-DR20)

**Given** ein Track ist dem falschen Team zugeordnet
**When** der Analyst die Team-Zuordnung dieses Tracks manuell korrigiert
**Then** speichert die API die Korrektur als CV-Korrektur im Nutzer-Store, einziger Schreiber ist die API (FR-43, AR-6)
**And** die Korrektur übersteht App- und API-Neustarts

**Given** eine gespeicherte Team-Korrektur
**When** die Korrektur wirksam wird
**Then** rechnen die betroffenen Statistiken (Ballbesitz je Team, Team-Aggregate, Team-Heatmaps) on-demand neu, als zweite erlaubte On-Demand-Ausnahme neben Fit-Score und Transfererfolgs-Prognose (FR-43, AR-8)
**And** die aktualisierten Werte erscheinen ohne Neustart über TanStack-Query-Invalidierung der betroffenen Ressourcen (AR-12)
**And** ein sichtbarer Vermerk kennzeichnet, dass die Werte eine manuelle Korrektur enthalten (FR-43)

**Given** eine angewendete Team-Korrektur
**When** die spielerbezogenen Kennzahlen des korrigierten Tracks verglichen werden
**Then** bleiben Distanz, Geschwindigkeiten und Sprints unverändert, nur team-bezogene Aggregate ändern sich (FR-43)

**Given** mehrere Korrekturen nacheinander, auch das Zurücksetzen auf die ursprüngliche Zuordnung
**When** jede Korrektur gespeichert wird
**Then** entspricht das Ergebnis stets einer deterministischen Neu-Aggregation aus den unveränderten Roh-Artefakten unter data/cv/<analyse-id>/ plus dem aktuellen Korrektur-Stand, die Roh-Tracks werden nie überschrieben (AR-7, NFR-4)

**Given** ein Neu-Lauf derselben Analyse, der neue anonyme Track-IDs erzeugt
**When** gespeicherte Team-Korrekturen des vorherigen Laufs vorliegen
**Then** sind Korrekturen an den Artefakt-Stand ihres Laufs gebunden und werden beim Neu-Lauf als nicht anwendbar gekennzeichnet statt auf falsche Tracks angewendet zu werden (AR-7, AR-11)

**Given** das versionierte Goalgebra-Vision-Referenzvideo
**When** das Gate-B-End-to-End-Szenario ausgeführt wird
**Then** bestehen Upload, Preflight, alle Jobphasen, Track-Abdeckung, Reprojektionsgrenze, persistierte Metriken, Replay und Qualitätsdarstellung (AR-22)
**And** erzeugen Teamkorrektur, Zurücksetzen und Neustart deterministisch denselben erwarteten Artefaktstand, ohne Rohtracks zu überschreiben (AR-22, NFR-4)

### Story 8.6: Messbasis und physikalischer Plausibilitäts-Filter

As an Analyst,
I want dass physikalisch unmögliche Bewegungen vor der Kennzahlen-Aggregation verworfen werden und dass drei bisher nie gemessene Größen als Befund-Artefakte vorliegen,
So that die ausgewiesenen Distanzen und Sprints nicht durch Identitätssprünge aufgebläht werden und die Folgeentscheidungen auf Messungen statt auf Vermutungen stehen.

**Acceptance Criteria:**

**Given** kompensierte Positionsdaten im Pitch-Frame
**When** die Kennzahlen-Aggregation läuft
**Then** verwirft ein Plausibilitäts-Filter jeden Positionsschritt, dessen implizierte Geschwindigkeit oder Beschleunigung die Grenzen aus configs/domain.yaml überschreitet, bevor Distanz summiert und Sprints gezählt werden (FR-42, AR-13)
**And** die verworfenen Schritte fließen weder als Distanz noch als Sprint ein und werden weder mit 0 noch mit einer Interpolation ersetzt (AR-11)
**And** die Anzahl verworfener Schritte je Track wird als eigenes Feld persistiert, damit die Verwerfungsrate sichtbar bleibt

**Given** die Geschwindigkeitsreihe eines Tracks
**When** Spitzengeschwindigkeit und Sprintzahl berechnet werden
**Then** läuft die Glättung fragmentweise und nie über eine Track-Grenze hinweg, Fenster und Ordnung stammen aus configs/domain.yaml (AR-13)

**Given** ein Track mit einer Lücke, über die der Fußpunkt weiter springt als die Plausibilitäts-Grenze erlaubt
**When** die Distanz dieses Tracks berechnet wird
**Then** zählt die Luftlinie über die Lücke nicht als gelaufene Strecke, und ein Test bricht, wenn sie es wieder tut (FR-42, AR-11)

**Given** das versionierte Referenzsegment mit GSR-Ground-Truth
**When** die Messbasis erhoben wird
**Then** liegen drei Befund-Artefakte unter implementation-artifacts/ vor: die Verteilung der ununterbrochenen Fragmentlängen je Spieler in Feldkoordinaten, der Reprojektionsfehler aufgetragen nach Entfernung vom Kamerastandort und die Trefferquote der Team-Zuordnung gegen die GSR-Team- und Rollen-Annotation (AR-16)
**And** jedes Artefakt nennt Segment, Frame-Anzahl, Parameterstand und Datum, damit es später vergleichbar bleibt (AR-22)

### Story 8.7: Ehrliche Auslieferung mit Verweigerung statt Scheinpräzision

As a Trainer,
I want dass die App mir keine Zahl zeigt, die sie nicht belegen kann,
So that ich den angezeigten Werten vertrauen und Entscheidungen darauf stützen kann.

**Acceptance Criteria:**

**Given** eine abgeschlossene Analyse, deren Track-Abdeckung für einen Track die Belastbarkeits-Schwelle aus configs/domain.yaml unterschreitet
**When** die Ergebnisansicht die Kennzahlen dieses Tracks anfragt
**Then** liefert die API für Distanz, Durchschnitts- und Spitzengeschwindigkeit sowie Sprintzahl eine typisierte Absenz mit deutschem Erklärtext statt einer Zahl (FR-43, AR-11)
**And** das Frontend rendert die betroffenen Zellen als Gapbox mit dem Erklärtext, nicht als leere Fläche und nicht als Fehler (UX-DR3, UX-DR20)

**Given** eine Analyse, deren Ball-Erkennung keine belegte Precision ausweist
**When** Ballbesitz sowie die Zählungen erkannter Pässe und Schüsse angefragt werden
**Then** liefert die API für alle drei eine typisierte Absenz mit deutschem Erklärtext statt einer Zahl, nichts wird mit 0 aufgefüllt (FR-42, FR-43, AR-11)
**And** das 2D-Feld-Replay rendert keinen Ball-Marker, solange keine belegte Ball-Precision vorliegt (UX-DR13)
**And** der Erklärtext benennt den Grund in deutschem Klartext, nicht als Code

**Given** eine Analyse mit deutlich mehr Tracks, als Personen auf dem Feld sein können
**When** die Ergebnisansicht die Tabelle zeigt
**Then** benennt sie die Zeilen als Track-Fragmente und nicht als Spieler und nennt die Gesamtzahl der Fragmente neben der erwarteten Personenzahl aus configs/domain.yaml (UX-DR20, AR-13)
**And** ein Hinweis erklärt in einem deutschen Satz, warum ein Spieler in mehreren Zeilen auftauchen kann

**Given** die Belastbarkeits-Schwellen in configs/domain.yaml
**When** die API antwortet
**Then** erscheinen die angewandten Schwellen als meta.parameters, kein Hardcoding (AR-13)

**Given** die berichteten Kennzahlen des Auswahl-Gates in configs/domain.yaml, deren Referenzwerte aus keinem belegten Vergleichspunkt stammen
**When** dieselbe Konfiguration für die Belastbarkeits-Schwellen dieser Story angefasst wird
**Then** trägt `vision.auswahl_gate.berichtete_kennzahlen` die neu verankerten Werte `track_abdeckung: 0.60` und `id_wechsel_pro_spieler_10min: 30.0` mit Beleg-Kommentar (Correct Course 2026-07-26, Abschnitt 4.3), sie bleiben berichtet und nicht blockierend (AR-13)
**And** die Herleitung steht im Kommentar: 1,5 wird in der gesichteten Literatur von keiner Arbeit erreicht, der beste Wert für ein vergleichbares Setting liegt hochgerechnet bei 15 bis 45 (arXiv:2204.04049), und 0,90 ist bei Recall 0,658 selbst bei perfekter Assoziation unerreichbar

### Story 8.8: Selbst-etikettiertes Detektor-Nachtraining mit Herkunftsvertrag

As an Analyst,
I want einen auf dem eigenen Amateur-Material nachtrainierten Detektor, dessen Trainingslabels ohne menschliche Annotation aus der bestehenden Rasen- und Linienerkennung entstehen,
So that die Erkennungsrate steigt und die nachgelagerten Kennzahlen überhaupt belastbar werden können.

**Gate vor Story 8.9:** Der Nachtrainings-Entscheid wird versioniert (Basismodell, Pseudo-Label-Verfahren, Hardware, Laufzeit, Precision und Recall gegen dieselbe Ground Truth wie das Auswahl-Gate). Muss-Schwellen: Recall ≥ 0,80 und Precision ≥ 0,85. Werden sie verfehlt, entfällt Story 8.9 und der bisherige zero-shot-Detektor bleibt in Betrieb.

**Acceptance Criteria:**

**Given** das vorhandene unannotierte Zielmaterial und der aktuelle zero-shot-Detektor
**When** die Pseudo-Label-Erzeugung läuft
**Then** behält sie nur Detektionen oberhalb einer Konfidenz-Schwelle aus configs/domain.yaml, verwirft Kandidaten außerhalb der Rasenmaske und trägt fehlende kleine Akteure über eine Blob-Suche innerhalb der Rasenkonturen nach (AR-13)
**And** Schwellen, Filterkriterien und Augmentierungs-Parameter stehen genau einmal in configs/domain.yaml, kein Hardcoding (AR-13)
**And** der Lauf ist bei festem Seed deterministisch reproduzierbar (NFR-4)

**Given** erzeugte Pseudo-Labels
**When** das Nachtraining läuft
**Then** läuft es lokal in der Pipeline und nie in der API und legt das Gewichts-Artefakt unter data/models/ ab (AR-8, AR-22)

**Given** ein nachtrainiertes Gewichts-Artefakt
**When** das Manifest einer Analyse geprüft wird
**Then** trägt der Herkunfts-Eintrag Basismodell samt Version und Lizenz, die Herkunft des Trainingsmaterials als Analyse-IDs oder Datei-Hashes, das Label-Erzeugungsverfahren samt Filterkriterien sowie die Feststellung, dass kein fremder annotierter Datensatz eingeflossen ist (AR-15)
**And** ein Test bricht bei einem Gewichts-Artefakt ohne vollständigen Herkunfts-Eintrag (NFR-7)

**Given** der nachtrainierte Detektor und dieselbe Ground Truth wie im Auswahl-Gate
**When** der Gate-Lauf ausgeführt wird
**Then** wird mit unverändertem Tracker gemessen, damit der Effekt eindeutig dem Detektor zurechenbar ist
**And** das Gate besteht nur bei Recall ≥ 0,80 und Precision ≥ 0,85, beide Schwellen aus configs/domain.yaml (AR-13)
**And** der Entscheid wird als Artefakt versioniert und nennt Kandidaten, Verfahren, Hardware, Laufzeit und die erreichten Werte (AR-16, AR-21)

**Given** ein Gate-Lauf, der die Schwellen verfehlt
**When** das Ergebnis vorliegt
**Then** bleibt der bisherige zero-shot-Detektor in Betrieb, Story 8.9 entfällt und der Befund wird im Entscheid-Artefakt festgehalten

### Story 8.9: Metrische Assoziation mit Kardinalitäts-Grenze

As an Analyst,
I want dass Detektionen in Meter-Feldkoordinaten statt in Bildpixeln zu Tracks zugeordnet werden und dass nie mehr Tracks gleichzeitig leben, als Personen auf dem Feld sein können,
So that Phantom-Detektionen keine neuen Identitäten erzeugen und Identitäten über Verdeckungen hinweg halten.

**Vorbedingung:** startet erst nach bestandenem Gate aus Story 8.8, weil der Slot-Deckel verpasste Detektionen kostet und bei niedrigem Recall kippt.

**Acceptance Criteria:**

**Given** eine bestandene Feldkalibrierung aus Story 8.3
**When** die Tracking-Phase Detektionen zuordnet
**Then** projiziert sie den Fußpunkt jeder Box über die vorhandene Homographie in den kanonischen Pitch-Frame und führt den Bewegungszustand in Metern (AR-14)
**And** die Zuordnungskosten sind die euklidische Distanz in Metern, das Gate leitet sich aus maximaler Spielergeschwindigkeit bei der Bildrate plus dem gemessenen Reprojektionsfehler ab, beide Werte aus configs/domain.yaml (AR-13)

**Given** ein laufendes Tracking mit belegten Track-Slots
**When** eine Detektion keiner bestehenden Bahn zugeordnet werden kann
**Then** entsteht nur dann ein neuer Track, wenn ein Slot frei ist, die Slot-Zahl stammt aus configs/domain.yaml und verträgt Auswechslungen sowie Akteure außerhalb des Bildausschnitts (AR-13)
**And** der Deckel wirkt rollierend über den ganzen Lauf, es gibt kein einmaliges Einfrieren eines Anfangs-Kaders

**Given** der umgebaute Assoziationspfad und dieselbe Ground Truth wie im Auswahl-Gate
**When** der Vergleichslauf ausgeführt wird
**Then** berichtet das Artefakt ID-Wechsel je Spieler je 10 Minuten, Track-Abdeckung und Falsch-Positive je Frame jeweils vor und nach dem Umbau (AR-16)
**And** steigt die Zahl verpasster Detektionen durch den Slot-Deckel, wird sie als eigene Zahl ausgewiesen statt verschwiegen

**Given** eine Feldkalibrierung, die für ein Video fehlschlägt
**When** die Assoziation laufen soll
**Then** fällt sie auf den bisherigen bildbasierten Pfad zurück und die Analyse kennzeichnet das als eingeschränkt belastbar, statt den Lauf abzubrechen (AR-11, UX-DR20)

### Story 8.10: Ball-Sonde auf den bestehenden Kacheln

As an Analyst,
I want eine belegte Messung, ob eine bewegungsbasierte Ball-Erkennung auf den ohnehin gerechneten Kacheln über null Treffer hinauskommt,
So that Ballbesitz entweder auf einer messbaren Grundlage steht oder ehrlich als nicht lieferbar bleibt.

**Zuschnitt:** Diese Story ist eine Sonde und liefert ein Befund-Artefakt, kein Feature. Eine Auslieferung entsteht erst, wenn Precision und Lizenzlage belegt sind.

**Acceptance Criteria:**

**Given** die bestehende Kachelung des Detektionspfads
**When** die Ball-Sonde läuft
**Then** arbeitet sie auf denselben Kacheln und nie auf dem vollen Panorama, weil der Ball dort unter zwei Pixel fällt
**And** die Ballabtastung nutzt eine eigene, reduzierte Bildrate aus configs/domain.yaml, damit die Gesamtlaufzeit nicht unkontrolliert wächst (AR-13)

**Given** ein Segment mit belegter Ball-Ground-Truth
**When** die Sonde ausgewertet wird
**Then** weist das Befund-Artefakt Precision, Recall und Stichprobengröße aus, dazu Laufzeit und Hardware (AR-16)
**And** fehlt eine Ball-Ground-Truth, wird das ausdrücklich als ungemessen berichtet und nie als bestandenes Ergebnis

**Given** Gewichte aus einer fremden Quelle
**When** sie im Manifest referenziert werden
**Then** liegen Code-Lizenz und Datenherkunft geklärt vor und stehen auf der Allowlist, sonst bleibt die Sonde ein reines Messartefakt ohne Auslieferung (AR-15, NFR-7)

**Given** ein Sondenergebnis ohne belegte Precision
**When** die Ergebnisansicht Ballbesitz anfragt
**Then** bleibt die Verweigerung aus Story 8.7 unverändert bestehen (FR-43, AR-11)

**Hinweise zu 8.6 bis 8.10 (Correct Course 2026-07-26):** Belege in implementation-artifacts/befunde-cv-genauigkeit-2026-07-26.md, Entscheidung in planning-artifacts/sprint-change-proposal-2026-07-26.md. Der Engpass ist die Detektion, nicht die Assoziation: bei Ground-Truth-Boxen erreicht ein simpler Tracker im Fußball IDF1 95 bis 99 (arXiv:2011.10336, Tab. 6), gemessen wurden dagegen Recall 0,658, track_abdeckung 0,076 und 273,6 ID-Wechsel je Spieler je 10 Minuten. Appearance-Re-ID scheidet aus, es trifft bei fester Vollfeld-Kamera nur 25,5 Prozent über 100 Frames (arXiv:2502.21242, Tab. 3). Interne Reihenfolge: 8.6 und 8.7 unabhängig und parallel möglich, danach 8.8 mit hartem Gate, 8.9 nur bei bestandenem Gate, 8.10 nach 8.7. Verworfen und nicht wieder aufzunehmen ohne neue Messung: allgemeiner Korrektur-Editor, SAM 2 oder EdgeTAM als Tracking-Rückgrat, manuelles Klicken der Feldlinien, Rückennummern-Erkennung, Offline-Stitching als eigener Bauschritt, appearance-basiertes Re-ID. Gekoppeltes Bündel für den Developer: FR-42 und FR-43 im PRD, AR-15 und AR-21 in diesem Register, configs/domain.yaml plus core/vision.py-Loader. Config- und Loader-Edit sind gekoppelt, Config allein bricht das Laden.

### Story 8.11: Video-Auslieferung und Player-Panel

As an Analyst,
I want das hochgeladene Video im Dashboard abspielen,
So that ich sehe, worauf sich die Kennzahlen daneben beziehen.

Trägt FR-51. Ergänzt am 2026-07-30 (Correct Course, Machbarkeits-Ziel).

**Acceptance Criteria:**

**Given** eine bestehende Analyse mit hochgeladenem Video
**When** das Video über den Analyse-Endpunkt abgerufen wird
**Then** antwortet ein Vollabruf 200 mit `accept-ranges`, ein Bereichsabruf 206 mit `content-range` und ein Bereich jenseits der Datei 416
**And** die Auslieferung läuft über `/api/*` und nie über einen zweiten Origin oder `/public` (AR-12)

**Given** eine unbekannte Analyse-ID oder eine gelöschte Videodatei
**When** der Endpunkt aufgerufen wird
**Then** antwortet er 404 mit typisierter Absenz und nie 500 (AR-7)

**Given** eine Analyse, deren Tracking-Lauf noch läuft
**When** die Ergebnisansicht geöffnet wird
**Then** ist das Video-Panel sichtbar und bedienbar, weil es bei rund 4,5 Stunden Laufzeit je Halbzeit die einzige Rücklaufinformation ist
**And** das Video startet nie von selbst und lädt nicht als Download herunter

### Story 8.12: Overlay über dem Video mit Lücken-Überbrückung

As an Analyst,
I want die erkannten Personen über dem laufenden Video markiert sehen, mit einer Statusleiste, die je Frame die Erkennungslücke nennt,
So that ich die Leistung des Detektors am Bild beurteilen kann statt an einer Tabelle.

Trägt FR-52. Ergänzt am 2026-07-30. Belege für den Zuschnitt: implementation-artifacts/befund-overlay-tragfaehigkeit-2026-07-29.md.

**Acceptance Criteria:**

**Given** die persistierten Tracks einer Analyse
**When** die Boxen abgerufen werden
**Then** stehen sie in Bildkoordinaten, die manuelle Team-Korrektur ist angewendet und die Ball-Filterung ist dieselbe gemeinsame Funktion wie im Positionen-Slot, nicht eine zweite (FR-42, FR-43)
**And** die Antwort trägt Quellgeometrie und `start_time`, weil 14 der 20 Dateien bei 1,0 s beginnen und das Overlay sonst 25 Frames daneben sitzt

**Given** ein Fragment mit einer Lücke innerhalb seiner Laufzeit
**When** das Overlay gezeichnet wird
**Then** wird die Lücke bis zu dem in configs/domain.yaml konfigurierten Fenster überbrückt
**And** eine überbrückte Markierung ist von einer gemessenen visuell unterscheidbar, weil sie sonst eine Detektion behauptet, die in diesem Frame nicht stattgefunden hat
**And** der Wert des Fensters ist mit der gemessenen Tabelle begründet und nicht geraten (Arbeitspunkt eine Sekunde: Sichtbarkeit 0,24 auf 2,04 s, Flackern 10,5 auf 2,2 Prozent, Abdeckung 15 auf 19 von 22)

**Given** ein Frame mit weniger erkannten Personen als erwartet
**When** das Overlay läuft
**Then** nennt die Statusleiste die Zahl erkannter gegen erwartete Personen für genau diesen Frame und nie eine Laufzahl
**And** es erscheinen keine Trikotnummer und keine stabile Personen-Beschriftung (AR-5), keine km/h und keine Meter je Spieler, Fragmentnummer und Konfidenz nur bei Zeigerkontakt

### Story 8.13: 2D-Matchansicht in Videozeit mit ausgewiesener Skalen-Grenze

As an Analyst,
I want die 2D-Ansicht synchron zum Video und über eine ganze Halbzeit bedienbar, mit sichtbarem Hinweis auf die Grenze der Projektion,
So that ich die Spielzüge verfolgen kann, ohne die gestauchte Darstellung für die Wahrheit zu halten.

**Zuschnitt:** Diese Story **repariert die Kalibrierung nicht.** Die Stauchung ist ein Ergebnis der Machbarkeitsstudie und bleibt stehen, sie wird ausgewiesen. Story 8.4 bleibt `done` und wird nicht wieder eröffnet.

**Acceptance Criteria:**

**Given** eine Analyse über eine ganze Halbzeit
**When** die Positionen abgerufen werden
**Then** begrenzt ein Zeitfenster-Parameter die Antwort, weil sie heute ohne Limit rund 143 MB und rund 8,8 s Server-Zeit je Aufruf kostet
**And** der Hebel ist ein Zeitfenster und keine serverseitige Ausdünnung, damit ein szenenbasiertes Replay später möglich bleibt

**Given** ein laufendes Video und die 2D-Ansicht daneben
**When** beide abgespielt werden
**Then** läuft die 2D-Ansicht in Videozeit statt mit fester Rate und folgt einem externen Frame-Zeiger
**And** die Umrechnung lautet `frame = round((mediaTime - start_time) * fps)`

**Given** eine Kalibrierung, deren Streifen auf eine globale Homographie zurückgefallen sind
**When** die 2D-Ansicht gerendert wird
**Then** benennt ein sichtbarer Hinweis die gemessene Stauchung und die Herkunft der Zahl, statt die Darstellung unkommentiert zu zeigen (AR-11)

### Story 8.14: Formatspanne des Detektors als Machbarkeits-Nachweis

As a Prüfer der Studie,
I want die Detektionsgüte über alle vier Videoformate belegt, nicht nur über das Referenzformat,
So that die Aussage "das trägt nicht auf fremdem Material" auf Zahlen steht und nicht auf einem Venue.

**Zuschnitt:** Sonde, kein Feature. Sie liefert ein Befund-Artefakt.

**Acceptance Criteria:**

**Given** die vier gemessenen Videoformate (14x 4096x1080, 2x 4096x1084, 2x 3840x1504, 2x 3840x1906)
**When** die Sonde läuft
**Then** wertet sie je Format mindestens einen Klipp aus, weil heute keine einzige Gütezahl auf 4096x1080 gemessen ist, also auf 14 von 20 Dateien
**And** das Artefakt weist Laufzeit und Hardware aus (AR-16, AR-22)

**Given** Klippe ohne Ground Truth
**When** das Artefakt geschrieben wird
**Then** berichtet es ausschließlich GT-freie Größen (Boxen je Frame gegen die erwartete Zahl, Sichtbarkeitsdauer, Flackerrate, außerhalb des Rasens verworfene Detektionen)
**And** es benennt ausdrücklich, dass das kein Recall ist, weil für diese Klippe keine Annotation vorliegt

**Hinweise zu 8.11 bis 8.14 (Correct Course 2026-07-30):** Entscheidung und Belege in planning-artifacts/sprint-change-proposal-2026-07-30.md. Reihenfolge: 8.11 vor 8.12, 8.13 und 8.14 unabhängig davon und parallel möglich. Nicht Teil dieser Stories und ohne neue Messung nicht wieder aufzunehmen: der Kalibrier-Fit (er ist das Ergebnis, siehe befunde-kalibrierung-out-of-sample-2026-07-28.md und befunde-kalibrier-modellklasse-und-pass-decke-2026-07-29.md), jeder weitere Anlauf auf den Ball über dieselben Kandidaten-Merkmale (befund-ball-selektor-2026-07-29.md), ein vorgerendertes Overlay-mp4 (überlebt einen Neu-Lauf stumm falsch, weil `replay/` nicht in `_ERGEBNIS_DIRNAMES` steht), Team-Farben auf Spielfeld-Grafiken (UX-DR13). Nach jeder Backend-Änderung `npm run codegen`, sonst bricht scripts/check-drift.sh den Web-Build.

## Epic 9: Showcase und Machbarkeitsbericht

**Neugefasst am 2026-07-30 (Correct Course).** Nach dem Vision-only-Schnitt gibt es kein Forecast-MVP zu verpacken. Das Epic liefert den Quickstart des Vision-Pfads und den Bericht, der Können und Nicht-Können auseinanderhält.

**Gate 9A – Forecast Review Package:** GESTRICHEN, Story 9.1 entfällt mit Epic 5.

**Gate 9B – Finale Showcase-Verpackung:** Stories 9.2 und 9.3 nach den Stories 8.11 bis 8.14. Die früher hier verlangten Scout-Stories 3.1, 3.2, 4.1, 4.2 und 4.5 sind mit Epic 3 und 4 gestrichen und keine Vorbedingung mehr.

### Story 9.1: Forecast-MVP Quickstart und Review-Paket — GESTRICHEN 2026-07-30

**GESTRICHEN am 2026-07-30, Entscheid Robin (Correct Course, Machbarkeits-Ziel).** Mit dem Vision-only-Schnitt ist Epic 5 gestrichen, es gibt kein Forecast-MVP zu verpacken. Die Streichungs-Regel des Correct Course vom 2026-07-26 greift: streichen statt verschieben. Der Story-Text bleibt als Beleg liegen, der Eintrag ist aus dem Rumpf von sprint-status.yaml entfernt, damit kein Umsetzungs-Lauf-Lauf ihn aufgreift. Beleg: planning-artifacts/sprint-change-proposal-2026-07-30.md.

As a Betreiber (Robin),
I want Goalgebra Forecast unmittelbar nach Epic 5 reproduzierbar starten und bewerten,
So that der erste Produktwert vor Vision und Scout ehrlich demonstrierbar ist.

**Acceptance Criteria:**

**Given** Epic 5 ist abgenommen
**When** der Forecast-MVP-Demo-Pfad gestartet wird
**Then** öffnet die App auf `/vorhersagen` mit Beispielprognosen, Freeze-Status, Coverage und Match-Drill-down aus derselben kanonischen Ledger-Sicht (FR-49, AR-9, AR-24)
**And** sind Modellreport, Splitmanifest, Brier Score, Log Loss, Baselines, Reliability/ECE und Kalibrierungsdaten als App-Views verlinkt (FR-15, AR-16)

**Given** ein frischer lokaler Checkout mit dokumentierten Voraussetzungen
**When** die Forecast-MVP-Schritte ausgeführt werden
**Then** startet Goalgebra offline aus dem Beispiel-Snapshot ohne Scraping und der dokumentierte Pfad Forecast → Match → Report ist vollständig (FR-49, NFR-1)
**And** nennt ein Review-Protokoll Umgebung, Datenstand, Modellversion, Dauer und bekannte Absenzen.

### Story 9.2: Finale README und gemessener Quickstart des Vision-Pfads

**Neugefasst am 2026-07-30 (Correct Course).** Der Quickstart führt durch den Vision-Pfad, nicht durch einen Gesamt-Produktumfang.

As a Betreiber (Robin),
I want eine vollständige README und einen gemessenen Quickstart des Vision-Pfads,
So that ein Prüfer die Studie ohne Suchen nachvollziehen und selbst laufen lassen kann.

**Acceptance Criteria:**

**Given** die Stories 8.11 bis 8.14 sind abgenommen
**When** die README-Endfassung gelesen wird
**Then** beschreibt sie Pipeline–Snapshot–Serving, Modulgrenzen, alle tatsächlich genutzten Quellen und Modelle und verlinkt die Vision-, Mapping- und Coverage-Reports sowie die Befund-Artefakte der Studie (FR-49, AR-16, AR-22)
**And** enthält sie Attribution, Lizenzhinweise, Source-Registry-Grenzen und den Hinweis, dass der Beispiel-Snapshot nicht automatisch weitergabefähig ist (AR-19, AR-23, NFR-7)
**And** benennt sie den gestrichenen Umfang (Epics 3 bis 7) als Entscheidung mit Datum und Grund, damit kein Leser ihn für unfertig hält

**Given** ein frischer Checkout auf einer dokumentierten Umgebung
**When** der Quickstart vollständig ausgeführt und gemessen wird
**Then** führt er ohne Suchen durch den Zielpfad: Video hochladen, Preflight lesen, Lauf mit Fortschritt starten, Dashboard mit Video, Overlay, 2D-Ansicht und Kennzahlen öffnen, eine Team-Zuordnung korrigieren und nach einem Neustart dasselbe Ergebnis wiederfinden
**And** liegen Datum, Umgebung, Dauer und Stolpersteine versioniert vor; fehlende Voraussetzungen besitzen Prüfbefehle mit erwarteter Ausgabe.

### Story 9.3: Machbarkeitsbericht und Demo-Video mit zwei Venues

**Neugefasst am 2026-07-30 (Correct Course).** Diese Story liefert das eigentliche Ergebnis der Studie. Sie ist die letzte des Projekts.

As a Prüfer der Studie,
I want einen Bericht, der Können und Nicht-Können auseinanderhält, plus ein Demo-Video, das die Grenze zeigt statt sie zu beschreiben,
So that ich die Machbarkeits-Antwort ohne eigenes Setup selbst beurteilen kann.

**Acceptance Criteria:**

**Given** die Stories 8.11 bis 8.14 und 9.2 sind abgeschlossen
**When** der Machbarkeitsbericht gelesen wird
**Then** trägt er die These der Studie und trennt belegtes Können von belegtem Nicht-Können, jede Aussage mit Fundstelle (sprint-change-proposal-2026-07-30.md Abschnitt 2)
**And** er benennt ausdrücklich, dass die Detektion auf 8 von 10 Venues gut bis exzellent trägt und der strukturelle Bruch in der Abbildung von Pixel nach Meter liegt, nicht im Detektor
**And** er zieht den Ledger als Quelle heran (62 dokumentierte Grenzen mit Fundstelle, ledger-triage-2026-07-29.md), statt ihn als offene Arbeit auszuweisen

**Given** ein gutes Venue und das Nacht-Venue 117092
**When** das Demo-Video aufgenommen wird
**Then** zeigt es beide Läufe nebeneinander mit demselben Code und denselben Ansichten, sodass die unterschiedliche Güte sichtbar ist und keinen Erklärsatz braucht (FR-50)
**And** es führt den Vision-Pfad von Upload und Preflight über Fortschritt bis Dashboard mit Video, Overlay, 2D-Ansicht, Kennzahlen und Team-Korrektur
**And** die Vision-Sequenz trägt sichtbar „Goalgebra Vision · Praktikumsstrang“ (UX-DR2, AR-19), und die 2D-Sequenz zeigt den Hinweis auf die gemessene Stauchung mit

**Given** das fertige Demo-Video
**When** die README geöffnet wird
**Then** ist das Video dort verlinkt und der Link ohne lokales Setup abrufbar (FR-50)
**And** die README-Änderung bricht keinen Schritt des gemessenen Quickstarts aus Story 9.2

**Given** das veröffentlichte Video
**When** es abgespielt wird
**Then** sind die UI-Texte in der gewählten Auflösung lesbar und jeder Kern-Flow ist über Kapitel oder Zeitmarken im README direkt ansteuerbar (FR-50)
**And** die Videolänge liegt im Richtwert von wenigen Minuten (Zielkorridor 3 bis 5 Minuten), eine Abweichung ist im README kurz begründet (FR-50)
