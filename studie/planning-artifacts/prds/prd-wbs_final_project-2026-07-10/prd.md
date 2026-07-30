---
title: "PRD: Goalgebra"
status: final
created: 2026-07-10
updated: 2026-07-15
---

# PRD: Goalgebra

## 0. Zweck dieses Dokuments

Diese PRD übersetzt den Product Brief in konkrete, testbare Anforderungen. Leser sind Robin als Product Owner und die nachgelagerten Werkzeug-Workflows (UX-Design, Architektur, Epics und Stories). Sie baut auf vorhandenen Dokumenten auf und dupliziert sie nicht: Product Brief samt Addendum (`studie/planning-artifacts/briefs/brief-wbs_final_project-2026-07-10/`), Datenquellen-Katalog (`docs/daten-katalog.md`, empirisch verifiziert am 2026-07-10), Datenquellen-Recherche (`docs/datenquellen-recherche.md`) und Rechts-/CV-Grundlage (`docs/datengrundlage-und-rechtslage.md`). Vokabular ist im Glossar verankert, Features sind gruppiert mit global nummerierten FRs, Annahmen sind inline mit `[ANNAHME]` markiert und am Ende indexiert. Technologie-Entscheidungen stehen im Addendum, nicht hier.

## 1. Vision

**Projektziel ab 2026-07-30: Machbarkeitsstudie.** Goalgebra beantwortet eine Frage: kann ein CV-Analysepfad so gebaut werden, dass er auf der Plattform der Partnerfirma mit dem eigenen Bildmaterial von Scouts und Trainern läuft? Die belegte Antwort des Projekts ist **nein**, und die Studie zeigt **wo die Grenze verläuft**. Abgeliefert wird ein lauffähiger Showcase auf eigenem Videomaterial plus ein Bericht, der Können und Nicht-Können auseinanderhält. Die These und ihre Belege stehen in `sprint-change-proposal-2026-07-30.md` Abschnitt 2.

Der Umfang ist damit **Goalgebra Vision, und nur Vision**. Die Abschnitte unten zu Forecast und Scout beschreiben den Stand vom 2026-07-15 und bleiben als Historie stehen. Sie sind kein Bauauftrag mehr, ihre Epics 3 bis 7 sind am 2026-07-30 gestrichen.

---

Goalgebra ist eine lokale, webbasierte **Forecast-first Football-Intelligence-Plattform**. Der primäre Produktwert ist eine vor Anpfiff eingefrorene, reproduzierbare und ehrlich evaluierte Fußballprognose mit sichtbarer Unsicherheit, Datenabdeckung und modellbasierten Faktoren. Goalgebra ist eine Analyse-Demonstration und ausdrücklich kein Wettprodukt.

Die Produktfamilie besteht aus drei klar getrennten Bereichen:

1. **Goalgebra Forecast** ist Kern und MVP: 1X2-Prognosen, Match-Kontext, Evaluation und laufender Ergebnisrückblick.
2. **Goalgebra Vision** ist ein eigenständiger, verpflichtender **Praktikumsstrang**: Upload, Preflight, Tracking, Kalibrierung, Metriken, Qualitätsprüfung und Korrektur bleiben vollständig im Projektumfang.
3. **Goalgebra Scout** ist der nachgelagerte Ausbau für Spielerprofile, Ratings, Rollen, Ähnlichkeit, Vereins-Fit und berichteten Spielerkontext.

Das Projekt ist ein Portfolio-Showcase: Es soll potenziellen Arbeitgebern, von Sportdaten-Firmen und Vereinen bis zu allgemeinen DS/AI-Arbeitgebern, in wenigen Minuten belegen, dass hier jemand die ganze Kette beherrscht, von unsauberer Multi-Quellen-Beschaffung über Entity Resolution und Feature Engineering bis zu klassischem ML, Deep Learning, Computer Vision und einem fertigen, modernen Produkt. Der Schwerpunkt liegt auf ML/DL und Computer Vision. Die Anwendung läuft zunächst rein lokal.

## 2. Zielnutzer

### 2.1 Jobs To Be Done

- Als Forecast-Analyst oder technischer Reviewer: Prognosen, Unsicherheit, Datenabdeckung, Leakage-Schutz, Kalibrierung und Modellgüte in wenigen Minuten prüfen.
- Als Showcase-Gutachter: erkennen, dass Modell, Ledger, Evaluation und Produktoberfläche dieselbe reproduzierbare Prognose verwenden.
- Als Praktikumsprüfer oder Trainer: den vollständigen Goalgebra-Vision-Pfad von Video-Upload bis Qualitätsprüfung nachvollziehen.
- Als Scout oder Analyst im Post-MVP-Ausbau: Spieler positions- und rollengerecht vergleichen, Alternativen finden und Vereinspassung einschätzen.
- Als Robin (Builder): die eigene Lernkurve über die volle DS-Kette dokumentieren und vorzeigbar machen.

### 2.2 Nicht-Nutzer (v1)

- Wettende auf der Suche nach Tipps mit Geldeinsatz. Die Vorhersagen sind Analyse-Demonstration, kein Wettprodukt.
- Externe Endnutzer über das Internet. v1 läuft lokal, es gibt keine Accounts.

### 2.3 Zentrale User Journeys

- **UJ-1. Sandra bewertet Goalgebra Forecast.** Sandra startet die App über das frühe Quickstart-Paket und landet auf der Forecast-Übersicht. Sie prüft eine eingefrorene 1X2-Prognose, deren Faktoren, Cutoff und Datenabdeckung, folgt ins Matchdetail und öffnet anschließend den Modell-Report mit Brier Score, Log Loss, Baselines und Kalibrierung. Klimax: Modell, Oberfläche und Ergebnisrückblick sind nachweislich über dieselbe Ledger-Zeile verbunden.
- **UJ-2. Ben verfolgt einen Spieltag.** Ben öffnet Goalgebra vor dem Spieltag, vergleicht Prognosen und Unsicherheit und sieht transparent, für welche Spiele keine Prognose vorliegt. Nach dem Refresh prüft er Vorhersage gegen Ergebnis sowie die getrennte laufende Güte. Klimax: Das Modell erklärt sich und misst sich ehrlich, ohne Wettversprechen.
- **UJ-3. Mehmet absolviert Goalgebra Vision.** Mehmet lädt ein geeignetes Referenzvideo hoch, prüft Preflight und Phasenfortschritt und untersucht nach dem Lauf Tracks, Metriken, Heatmaps, Replay und Qualitätswerte. Eine falsche Teamzuordnung korrigiert er manuell; die Aggregate rechnen deterministisch neu und bleiben nach Neustart verfügbar.
- **UJ-4. Jonas nutzt Goalgebra Scout.** Nach Freigabe des Scout-Gates öffnet Jonas ein Spielerprofil, prüft Rating, Rolle, Ähnlichkeit und Marktwert und vergleicht Kandidaten. Fehlende tiefe Daten werden als typisierte Absenzen gezeigt.
- **UJ-5. Jonas prüft Fit und berichteten Kontext.** Jonas bewertet einen Kandidaten gegen ein Vereinsprofil und liest separat quellengebundene, zeitlich eingeordnete Ereignisse. Der Kontext beeinflusst weder Rating noch Fit oder Kandidatenreihenfolge.

## 3. Glossar

- **Spiel** — eine Partie zweier Teams in einem Wettbewerb, mit Status anstehend, live oder beendet.
- **Spielübersicht** — Startscreen: Liste aller Spiele eines Datums über die abgedeckten Wettbewerbe, gruppiert nach Wettbewerb.
- **Spieldetailseite** — Detailansicht eines Spiels mit Timeline, Statistiken, Momentum, Aufstellungen, Spieler-Scores, Wetter und (bei anstehenden Spielen) Vorhersage.
- **Event-Timeline** — chronologische Liste der Spielereignisse: Tore, Karten, Ein- und Auswechslungen mit Minute und Spieler.
- **Momentum** — Verlaufskurve der Spielkontrolle bzw. Angriffsintensität über die Spielzeit.
- **Aufstellung** — Startelf plus Bank eines Teams in einem Spiel, als voraussichtliche Aufstellung (vor Anpfiff, prognostiziert) oder reale Aufstellung (offiziell).
- **Spieler-Profil** — Detailansicht eines Spielers: Bio, Soft-Facts, Marktwert, Leistungsdaten, Rating, Rolle, Visualisierungen, Transferhistorie.
- **Soft-Facts** — nicht-leistungsbezogene Spielermerkmale: Geburtsdatum, Größe, starker Fuß, Nationalitäten, Positionen, Vertragsende, abgeleitete Sprachen.
- **Positionsgruppe** — grobe Einteilung (Torwart, Innenverteidigung, Außenverteidigung, defensives/zentrales/offensives Mittelfeld, Flügel, Sturm), Grundlage aller fairen Vergleiche.
- **Rolle** — per Clustering entdeckte Unterrolle innerhalb einer Positionsgruppe (z.B. Abräumer vs. tiefer Spielmacher), mit sprechendem Namen.
- **SV-Rating** — der bestehende technische Name des Goalgebra-Spielerratings, je Spiel und als Saisonwert, positionsspezifisch berechnet und gegen Referenz-Ratings validiert.
- **Abgedeckte Wettbewerbe** — die im Snapshot enthaltenen Wettbewerbe: die Big-5-Erstligen sind gesetzt, deutsche Ligen (2. Bundesliga, 3. Liga, tiefer nach Datenlage) folgen dem Inventur-Entscheid (FR-44).
- **Similar-Player-Liste** — Rangliste der ähnlichsten Spieler zu einem Bezugsspieler innerhalb seiner Positionsgruppe bzw. Rolle, mit Ähnlichkeits-Score.
- **Radar** — Perzentil-Diagramm eines Spielers gegen seinen Positionspool (Liga/Saison-Pool wählbar).
- **Heatmap** — räumliche Dichte der Aktionen bzw. Aufenthalte eines Spielers auf dem Feld. **Shotmap** — Schusspositionen mit xG.
- **Spielvorhersage** — Modell-Ausgabe je anstehendem Spiel: Wahrscheinlichkeiten für Sieg, Unentschieden und Niederlage (1X2), vorhergesagtes Ergebnis und Empfehlung.
- **Empfehlung** — der wahrscheinlichste Ausgang laut Modell samt Konfidenz-Einordnung, ausdrücklich keine Wettberatung.
- **Vereinsprofil** — hinterlegtes Profil eines Vereins: Spielstil-Dimensionen, Liga, Budgetrahmen, Positionsbedarf.
- **Fit-Score** — Bewertung der Passung Spieler zu Vereinsprofil, mit Teilscores und Erklärung.
- **Transfererfolgs-Prognose** — Vorhersage, wie wahrscheinlich ein Spieler nach einem Wechsel weiter performt, primäres Zielmaß Einsatzminuten-Anteil, mit Unsicherheitsband.
- **Spieler-Forecast** — Vorhersage der Leistung eines Spielers im nächsten Spiel als Verteilung mit Unsicherheit, experimentell.
- **Berichteter Spielerkontext** — quellengebundene, zeitlich eingeordnete Ereignisse aus erlaubten Feeds; keine Charakterdiagnose und kein Modellfeature.
- **Goalgebra Vision** — verpflichtender Praktikumsstrang zur Computer-Vision-Auswertung eines hochgeladenen Spielvideos.
- **Snapshot** — versionierter lokaler Datenbestand, aus dem die App vollständig funktioniert. Ein Refresh-Lauf erzeugt eine neue Snapshot-Version, ältere Stände bleiben reproduzierbar.
- **Daten-Inventur** — initialer Lauf aller Scraper mit Coverage-Report, Grundlage der endgültigen Feld- und Quellenauswahl.
- **ID-Mapping** — quellenübergreifende Verknüpfung von Spieler- und Team-Identitäten.

## 4. Features

### 4.1 Spielübersicht

**Beschreibung:** Match-Kontext und Drill-down für Goalgebra Forecast. Alle Spiele des gewählten Datums über die abgedeckten Wettbewerbe, gruppiert nach Wettbewerb. Die Forecast-Übersicht ist der Startscreen; von ihr und dieser Liste führt ein Klick in die Spieldetailseite.

**Funktionale Anforderungen:**

#### FR-1: Tagesliste
Der Nutzer sieht für ein gewähltes Datum alle Spiele der abgedeckten Wettbewerbe, gruppiert nach Wettbewerb mit Liga-Header, Top-Ligen zuerst.
**Konsequenzen (testbar):**
- Für ein Datum mit Spielen in n Wettbewerben erscheinen n Gruppen mit korrekten Liga-Headern.
- Je Spielzeile sichtbar: Anstoßzeit bzw. Spielminute/Status, beide Teams, Ergebnis (falls begonnen/beendet).
- Ein Datum ohne Spiele zeigt einen erklärenden Leerzustand, keinen Fehler.

#### FR-2: Datums-Navigation und Status-Filter
Der Nutzer wechselt das Datum (vor/zurück, Kalender) und filtert nach Status: alle, live, beendet, anstehend.
**Konsequenzen (testbar):**
- Datumswechsel lädt die Liste des Zieldatums, Default beim Öffnen ist das heutige Datum.
- Der Status "live" ergibt sich aus dem letzten Daten-Refresh. Ohne aktuellen Refresh werden Spiele des laufenden Tages gemäß Datenstand als anstehend oder beendet gezeigt, der Datenstand ist sichtbar. v1 arbeitet snapshot-basiert mit nutzergesteuertem Refresh, echtes Live-Polling ist keine Anforderung (bestätigt).

#### FR-3: Vorhersage-Badge
Anstehende Spiele zeigen in der Zeile eine kompakte Vorhersage (Tendenz oder Wahrscheinlichkeiten) als Vorschau auf die Spielvorhersage. Realisiert UJ-2.
**Konsequenzen (testbar):**
- Für jedes anstehende Spiel eines vom 1X2-Modell abgedeckten Wettbewerbs erscheint ein Badge mit 1X2-Tendenz.
- Spiele ohne Vorhersage (Datenlage unzureichend) zeigen kein Badge und keinen Fehler.

#### FR-4: Navigation zum Spieldetail
Klick auf eine Spielzeile öffnet die Spieldetailseite.
**Konsequenzen (testbar):**
- Jede Spielzeile ist klickbar und führt zur korrekten Spieldetailseite.

### 4.2 Spieldetailseite

**Beschreibung:** Vollwertige Detailansicht je Spiel nach Sofascore-Vorbild, in Sektionen bzw. Tabs organisiert: Übersicht (Timeline, Momentum, Kern-Statistiken, beste Spieler), Statistiken, Aufstellungen, H2H. Bei anstehenden Spielen zeigt die Detailseite statt der Ergebnis-Sektionen das Vorhersage-Panel, nach Abpfiff wird daraus der Vorhersage-Rückblick (Vorhersage gegen Ergebnis). Realisiert UJ-1 und UJ-2.

**Funktionale Anforderungen:**

#### FR-5: Spielkopf mit Kontext
Kopfbereich mit Teams, Ergebnis bzw. Anstoßzeit, Wettbewerb und Spieltag, Datum, Stadion und Wetter zum Anpfiff.
**Konsequenzen (testbar):**
- Wetter (Temperatur, Niederschlag, Wind) erscheint für Spiele, deren Stadion geocodiert ist, sonst wird das Feld ausgeblendet.

#### FR-6: Event-Timeline
Chronologische Timeline mit Toren (Torschütze, Vorlage), Karten und Wechseln, je mit Minute und verlinkten Spielern.
**Konsequenzen (testbar):**
- Alle Tore, Karten und Wechsel des Spiels erscheinen in korrekter Minutenreihenfolge, Nachspielzeit-Minuten (45+2) korrekt einsortiert.
- Spielernamen in der Timeline verlinken auf das Spieler-Profil.

#### FR-7: Match-Statistiken
Team-Statistiken des Spiels (Ballbesitz, Schüsse, Schüsse aufs Tor, Ecken, Fouls, xG wo verfügbar), mit Perioden-Filter (gesamt, 1. Halbzeit, 2. Halbzeit) wo die Datenlage es hergibt.
**Konsequenzen (testbar):**
- Verfügbare Statistiken werden als Balken-Gegenüberstellung gezeigt, fehlende Kategorien werden weggelassen statt mit 0 gefüllt.

#### FR-8: Momentum-Graph
Verlaufskurve der Spielkontrolle über die Spielzeit, mit Tor-, Elfmeter- und Karten-Markern. Primärquelle ist das Quell-Momentum (Sofascore-graph) je gemapptem Spiel, unverändert übernommen und als Quelle ausgewiesen. Ein echtes eigenes Momentum bräuchte Ballbesitz und Ballposition je Sekunde, diese Daten exponiert keine erschlossene Quelle. Für Spiele ohne Quell-Graph rendert als gekennzeichneter Fallback ein eigenes Gefahren-Momentum auf Schuss-Basis (kausaler Impuls je Schuss mit exponentiellem Nachhall, xG-gewichtet wo die Saison xG trägt, sonst rein zeitpunktbasiert).
**Konsequenzen (testbar):**
- Für Spiele mit Momentum-Datenbasis erscheint der Graph in der Übersicht, andernfalls wird die Sektion ausgeblendet, nie leer und nie mit Nullen gerendert.
- Die Wahl der Datenbasis fällt im Build, die tatsächlich genutzte Quelle steht je Reihe und als Klartext am Graph ("Datenbasis: Quell-Momentum", "Datenbasis: Schüsse mit xG" oder "Datenbasis: Schusszeitpunkte, keine xG-Abdeckung in dieser Saison").
- Tore, Karten und Wechsel sind Marker auf der Zeitachse, nie Impulse in der Kurve. Die alte Event-Formel (Tor, Karte, Wechsel) entfällt ersatzlos.
- `[AUFGELÖST 2026-07-12: Die frühere Annahme (Momentum bevorzugt aus eigenen Event-Berechnungen, fertige Quell-Daten als Fallback) ist per Produktentscheidung umgekehrt entschieden. Quell-Momentum ist die Primärquelle, das schussbasierte Gefahren-Momentum der gekennzeichnete Fallback.]`

#### FR-9: Aufstellungen
Formation beider Teams auf einer Spielfeld-Grafik, mit Bank und Wechseln. Vor Anpfiff die voraussichtliche Aufstellung (als Prognose gekennzeichnet, mit Konfidenz), nach Anpfiff die reale, plus Abgleich prognostiziert vs. real.
**Konsequenzen (testbar):**
- Reale Aufstellungen zeigen Formation, Startelf, Bank und Einwechslungen.
- Voraussichtliche Aufstellungen sind visuell klar als Prognose gekennzeichnet und nennen die Prognosegüte des Modells (historische Trefferquote je Team).
- Nach Spielende ist der Abgleich einsehbar: wie viele der elf prognostizierten Starter standen real in der Startelf.

#### FR-10: Spieler-Scores im Spiel
Je Spieler der Aufstellung das SV-Rating für dieses Spiel, hervorgehoben die besten Spieler des Spiels. Spieler verlinken auf ihr Profil.
**Konsequenzen (testbar):**
- Jeder Spieler mit ausreichenden Einsatzminuten erhält ein Match-Rating, Kurzeinsätze unter einer Minuten-Schwelle sind als "zu kurz für Rating" gekennzeichnet.

#### FR-11: H2H und Form
Direkte Duelle beider Teams (letzte Begegnungen mit Ergebnissen) und deren aktuelle Form (letzte 5 Spiele).
**Konsequenzen (testbar):**
- H2H zeigt mindestens die letzten 5 Duelle, sofern vorhanden, sonst die verfügbaren.

#### FR-12: Vorhersage-Panel im Spieldetail
Bei anstehenden Spielen zeigt die Detailseite das volle Vorhersage-Panel (siehe 4.3) samt Begründung.
**Konsequenzen (testbar):**
- Vor Anpfiff: Panel sichtbar mit 1X2-Wahrscheinlichkeiten, vorhergesagtem Ergebnis und Empfehlung. Nach Abpfiff: Panel zeigt Vorhersage vs. tatsächliches Ergebnis mit Treffer-Kennzeichnung.

### 4.3 Spielvorhersage

**Beschreibung:** Primärer Produktbereich und Goalgebra-Forecast-MVP. Vor Anpfiff eingefrorene ML-Vorhersagen erscheinen auf der Forecast-Übersicht und konsistent in Spielübersicht und Spieldetail. Ehrliche Evaluation, Cutoff, Coverage und Absenzen gehören zum Feature; das Modell misst sich sichtbar gegen Baselines und einen vergleichbaren Quoten-Benchmark. Realisiert UJ-1 und UJ-2.

**Funktionale Anforderungen:**

#### FR-13: 1X2-Wahrscheinlichkeiten mit Empfehlung
Je anstehendem Spiel: kalibrierte Wahrscheinlichkeiten für Heimsieg, Unentschieden und Auswärtssieg, ein vorhergesagtes Ergebnis und eine Empfehlung (wahrscheinlichster Ausgang mit Konfidenz-Einordnung).
**Konsequenzen (testbar):**
- Die drei Wahrscheinlichkeiten summieren sich auf 100 Prozent (Rundung ±1 Punkt).
- Empfehlung, vorhergesagtes Ergebnis und Wahrscheinlichkeiten sind zueinander konsistent: die Empfehlung ist der Ausgang mit der höchsten Wahrscheinlichkeit und das vorhergesagte Ergebnis widerspricht der Tendenz nicht.
- Jede Empfehlung trägt den sichtbaren Hinweis, dass es sich um eine Analyse-Demonstration handelt, nicht um Wettberatung.

#### FR-14: Vorhersage-Begründung
Je Vorhersage eine nachvollziehbare Begründungs-Ansicht: Team-Form, Elo-Differenz, xG-Trends (wo verfügbar), H2H, Heimvorteil und die wichtigsten Modell-Faktoren.
**Konsequenzen (testbar):**
- Die Begründung nennt mindestens die 3 einflussreichsten Faktoren der konkreten Vorhersage mit Richtung (für wen sie spricht); alle angezeigten Faktoren stammen nachweislich aus dem verwendeten Modell beziehungsweise seinem Feature-Beitrag.

#### FR-15: Backtest- und Kalibrierungs-Report
Ein einsehbarer Modell-Report: Trefferquote, Brier Score und Log Loss auf historischen Spielzeiten (temporaler Split), Vergleich gegen naive Baselines (Heimvorteil, Elo-only) und gegen den Quoten-Benchmark, plus Kalibrierungsdiagramm. Realisiert UJ-1.
**Konsequenzen (testbar):**
- Der Report weist Baselines und Modell auf identischen Testzeiträumen aus.
- Der Quoten-Benchmark gilt nur für Wettbewerbe mit Quoten-Abdeckung, andere werden ausschließlich gegen die Baselines gemessen.
- Training, Validierung, Kalibrierung und fixer Holdout sind temporal getrennt und manifestiert; Kalibrierung sieht den Holdout nicht.
- Coverage, ausgeschlossene Spiele, Reliability/ECE und die Gründe für fehlende Prognosen sind sichtbar.
- Nach jedem abgeschlossenen Spieltag mit Refresh aktualisiert sich die laufende Treffer-Statistik.

#### FR-16: Forecast-Übersicht
Der Standardbereich zeigt alle anstehenden Spiele als dichte, scanbare Forecast-Tabelle: Anstoß, Teams, 1X2-Prozente, Empfehlung, vorhergesagtes Ergebnis, Freeze-Status, Coverage und Wetter. Nach Abpfiff erscheint das Ergebnis mit Treffer-Kennzeichnung.
**Konsequenzen (testbar):**
- Tabelle gruppiert nach Wettbewerb, sortiert nach Anstoßzeit, Filter auf Wettbewerb möglich.
- Spiele ohne Vorhersage erscheinen in der Tabelle mit der Kennzeichnung "keine Vorhersage", konsistent zum Badge-Verhalten (FR-3).

### 4.4 Spieler-Profil und Suche

**Beschreibung:** Die Scouting-Kernansicht je Spieler: Bio und Soft-Facts, Marktwert-Historie, Leistungsdaten auf Saison- und Spielebene, SV-Rating-Verlauf, Heatmap/Shotmap, Radar, Transferhistorie, Similar-Player-Einstieg. Erreichbar über Suche und über alle Spieler-Links der App. Realisiert UJ-4.

**Funktionale Anforderungen:**

#### FR-17: Spieler-Suche
Suche nach Name mit Filtern: Positionsgruppe, Rolle, Liga, Alter, Marktwert-Spanne, Vertragsende.
**Konsequenzen (testbar):**
- Namenssuche findet Spieler diakritik-tolerant (Suche "Ozil" findet Özil).
- Filterkombinationen liefern eine sortierbare Ergebnisliste (Spalten mindestens Name, Alter, Position, Verein, Marktwert, SV-Saisonrating).

#### FR-18: Profilkopf mit Bio und Soft-Facts
Kopfbereich: Name, Spielerfoto, Verein, Positionsgruppe und Rolle, Geburtsdatum/Alter, Größe, starker Fuß, Nationalitäten, Vertragsende, aktueller Marktwert, abgeleitete Sprachen.
**Konsequenzen (testbar):**
- Das Spielerfoto wird per Hotlink aus der Statistik-Quelle im Browser geladen und nie ins Repo, in den Snapshot oder unter `seed/` kopiert.
- Fehlt die Quell-ID, lädt das Bild nicht oder ist die App offline, greift der Initialen-Avatar als Fallback ohne Layout-Sprung.
- Abgeleitete Sprachen sind als Heuristik gekennzeichnet (Herleitung über Nationalität und Karrierestationen einsehbar).
- Fehlende Einzelwerte werden als "unbekannt" gezeigt, das Profil bricht nicht.

#### FR-19: Marktwert-Historie
Marktwertverlauf als Chart über die Karriere, mit Transfer-Markern.
**Konsequenzen (testbar):**
- Jeder Marktwert-Datenpunkt trägt sein Stichtagsdatum, Transfers erscheinen als Marker mit Ablöse (falls bekannt).

#### FR-20: Leistungsdaten Saison und Spiel
Saison-Statistiken je Wettbewerb und Saison (wählbar) und ein Match-Log: je Spiel Einsatzminuten, Kernstatistiken und SV-Match-Rating, verlinkt auf die Spieldetailseite.
**Konsequenzen (testbar):**
- Saison/Wettbewerb-Auswahl ändert die angezeigten Werte konsistent.
- Statistik-Tiefe variiert je Liga-Datenlage, verfügbare Felder werden gezeigt, fehlende gekennzeichnet (realisiert den Edge Case aus UJ-2).

#### FR-21: Heatmap und Shotmap
Saison-Heatmap des Spielers und Shotmap mit xG je Schuss, beide auf Spielfeld-Grafik, Saison wählbar.
**Konsequenzen (testbar):**
- Für Spieler mit Datenbasis rendert die Heatmap als Dichte-Overlay, die Shotmap zeigt je Schuss Position, xG und Ergebnis (Tor/kein Tor).
- Fällt die primäre Heatmap-Quelle aus oder deckt sie einen Spieler nicht ab, existiert ein Fallback: eigene Dichte-Berechnung aus Roh-Eventdaten als gezielter Tiefen-Pfad für ausgewählte Spieler, nicht flächendeckend (Datenpfad im Addendum).
- Der Saison-Heatmap-Endpoint der Primärquelle wird in der Daten-Inventur (FR-44) früh verprobt, bevor das Feature fest eingeplant wird.
- Unterhalb der Big-5 ist die erklärende Lücken-Kennzeichnung ("für diese Liga nicht verfügbar") der Normalfall, kein Fehler.

#### FR-22: Transferhistorie
Alle bekannten Wechsel des Spielers: Datum, abgebender und aufnehmender Verein, Ablöse, Leihe-Kennzeichnung soweit ableitbar.
**Konsequenzen (testbar):**
- Ablöse unterscheidet sichtbar: Betrag, ablösefrei, unbekannt.

#### FR-23: SV-Rating-Verlauf
Zeitreihe des SV-Ratings (je Spiel und gleitender Schnitt) über die gewählte Saison bzw. Karriere.
**Konsequenzen (testbar):**
- Der Verlauf ist konsistent mit den Match-Ratings des Match-Logs.

### 4.5 Similar-Player, Rollen und Vergleich

**Beschreibung:** Das ML-Herzstück des Scoutings. Jede Spieler-Saison erhält per Clustering eine Rolle innerhalb ihrer Positionsgruppe. Die Similar-Player-Suche findet die ähnlichsten Spieler innerhalb der Positionsgruppe bzw. Rolle. Der Vergleich stellt Spieler nebeneinander (Radar-Overlay, Statistik-Tabelle, Heatmaps). Vergleiche laufen grundsätzlich innerhalb der Positionsgruppe: Torwart gegen Stürmer passiert nie stillschweigend, sondern nur nach ausdrücklicher Bestätigung (FR-27). Realisiert UJ-4.

**Funktionale Anforderungen:**

#### FR-24: Rollen-Clustering
Jede Spieler-Saison mit ausreichenden Einsatzminuten erhält eine Positionsgruppe und eine per Clustering entdeckte Rolle mit sprechendem Namen und Zuordnungs-Konfidenz.
**Konsequenzen (testbar):**
- Rollen existieren je Positionsgruppe (mindestens 2, datengetrieben bestimmt), jede hat einen sprechenden deutschen Namen und eine Kurzbeschreibung der prägenden Merkmale.
- Spieler unter der Minuten-Schwelle erhalten nur die Positionsgruppe, keine Rolle.
- Die Rollen-Zuordnung ist im Profil einsehbar inklusive der Merkmale, die sie treiben.
- Über die verfügbare Feature-Basis je Liga entscheidet die Inventur (FR-44). Wo Metriken fehlen, degradiert die Rollen-Granularität dokumentiert (weniger und gröbere Rollen) statt still falsche Rollen zu vergeben.

#### FR-25: Similar-Player-Liste
Zu jedem Spieler die Top-N ähnlichsten Spieler innerhalb seiner Positionsgruppe (optional enger: Rolle), mit Ähnlichkeits-Score und den Merkmalen, die die Ähnlichkeit tragen. Filter: Liga, Alter, Marktwert-Spanne, Vertragsende.
**Konsequenzen (testbar):**
- Kein Ergebnis stammt aus einer fremden Positionsgruppe.
- Jeder Treffer zeigt den Ähnlichkeits-Score und mindestens 3 tragende Merkmale.
- Bekannte Plausibilitätspaare (Validierungsliste im Modell-Report) erscheinen wechselseitig in den Top-N.

#### FR-26: Radar mit Perzentilen
Radar/Pizza-Chart eines Spielers: Perzentile seiner Kernmetriken gegen den Positionspool (Pool wählbar: Liga plus Saison).
**Konsequenzen (testbar):**
- Perzentile beziehen sich ausschließlich auf die gewählte Positionsgruppe im gewählten Pool.
- Metrik-Auswahl ist positionsgruppen-spezifisch (Torwart-Radar zeigt andere Achsen als Stürmer-Radar).

#### FR-27: Spieler-Vergleich
Vergleichsansicht für 2 bis 3 Spieler: Radar-Overlay, Statistik-Gegenüberstellung, Heatmaps nebeneinander, Soft-Facts-Zeile.
**Konsequenzen (testbar):**
- Vergleich über Positionsgruppen hinweg erfordert eine explizite Bestätigung mit Warnhinweis.

### 4.6 SV-Rating

**Beschreibung:** Das eigene Spielerrating, je Spiel und als Saisonwert, positionsspezifisch (v1) und per-90-normalisiert. Die Rollen-Verfeinerung ist Ausbaustufe, sobald das Rollen-Clustering (4.5) steht, denn das Rating wird vor den Rollen gebaut. Es speist Spieldetail (Spieler-Scores), Profil (Verlauf) und Suche. Ehrliche Validierung gegen professionelle Referenz-Ratings gehört zum Feature. Minuten-Schwellen: Match-Rating ab 20 Einsatzminuten, Saison-Rating und Rollen-Zuordnung ab 450 Saisonminuten. `[ANNAHME: Schwellenwerte, justierbar]` Realisiert UJ-4.

**Funktionale Anforderungen:**

#### FR-28: Match-Rating
Je Spieler und Spiel mit ausreichenden Minuten ein SV-Match-Rating auf der Skala 1 bis 10 (analog Sofascore, bestätigt).
**Konsequenzen (testbar):**
- Ratings sind je Positionsgruppe berechnet (ein Innenverteidiger wird nicht an Stürmer-Metriken gemessen).
- Die Ratingverteilung je Positionsgruppe und Saison ist im Modell-Report einsehbar (Mittel, Streuung).

#### FR-29: Saison-Rating
Minutengewichtetes Saison-Aggregat des Match-Ratings je Spieler, Wettbewerb und Saison.
**Konsequenzen (testbar):**
- Saison-Rating erscheint erst ab einer Mindest-Einsatzzeit, darunter als "Stichprobe zu klein" gekennzeichnet.

#### FR-30: Rating-Validierungs-Report
Einsehbarer Report: Rangkorrelation (Spearman) des SV-Ratings gegen mindestens ein professionelles Referenz-Rating auf gemeinsamen Spielern/Spielen, je Positionsgruppe ausgewiesen.
**Konsequenzen (testbar):**
- Report nennt Korrelationswerte, Stichprobengrößen und Testzeitraum je Positionsgruppe.

#### FR-31: Rating-Erklärbarkeit
Je Match-Rating sind die größten positiven und negativen Beitragsfaktoren einsehbar.
**Konsequenzen (testbar):**
- Mindestens die Top-3-Faktoren je Rating mit Richtung und Größenordnung.

### 4.7 Transfer-Fit und Vereins-DNA

**Beschreibung:** Der "Stats Libuda"-Gedanke: Vereine hinterlegen ihr Profil, Goalgebra bewertet die Passung von Spielern und prognostiziert den Transfererfolg aus historischen Wechseln. Realisiert UJ-5.

**Funktionale Anforderungen:**

#### FR-32: Vereinsprofil anlegen und pflegen
Der Nutzer legt ein Vereinsprofil an: Spielstil-Dimensionen, Liga/Niveau, Budgetrahmen, Positionsbedarf. Teile des Profils können aus den Daten des Vereins vorbefüllt werden. Umsetzung als Formular mit Auto-Vorschlag aus Teamdaten, ohne Login lokal gespeichert, mehrere Profile möglich (bestätigt).
**Konsequenzen (testbar):**
- Profil ist anleg-, editier- und löschbar und übersteht einen App-Neustart (lokale Persistenz).
- Der Auto-Vorschlag ist als solcher gekennzeichnet und editierbar. Er existiert nur für Vereine mit ausreichender Teamdaten-Abdeckung, andernfalls ist das Profil rein manuell (der Regionalligist aus UJ-3 pflegt seines von Hand).

#### FR-33: Fit-Score
Je Spieler und Vereinsprofil ein Fit-Score mit Teilscores (sportlich: Rolle und Leistungsniveau, stilistisch: Spielstil-Abgleich, Umfeld: Liga-Sprung, Ausland/Sprachraum) und Erklärung.
**Konsequenzen (testbar):**
- Teilscores und Gesamtscore sind einzeln einsehbar, die Gewichtung ist dokumentiert.
- Die Erklärung nennt die stärksten Passungs- und Risiko-Faktoren in Klartext.

#### FR-34: Transfererfolgs-Prognose
Je Spieler-Vereins-Kombination eine Prognose des Transfererfolgs (primäres Zielmaß: Einsatzminuten-Anteil in der Folgesaison) mit Unsicherheitsband, trainiert auf historischen Transfers mit temporalem Split.
**Konsequenzen (testbar):**
- Ausgabe ist eine Spanne bzw. Verteilung, nie ein einzelner Punktwert ohne Unsicherheit.
- Der Modell-Report weist die Prognosegüte auf Held-out-Transferjahrgängen aus, inklusive Vergleich gegen eine naive Baseline.
- Ablösefreie Wechsel und unbekannte Ablösen werden getrennt behandelt (transfer_fee NULL ist nicht 0).
- Leihen werden über eine dokumentierte Heuristik erkannt (Hin- und Rücktransfer-Muster), deren Präzision gemessen und im Modell-Report ausgewiesen ist. Die Quelldaten führen kein Leihe-Flag.

#### FR-35: Kandidatenliste
Je Vereinsprofil pflegt der Scout eine manuell kuratierte, lokal gespeicherte Kandidatenliste: Spieler werden aus dem Spielerprofil heraus aufgenommen ("Zur Kandidatenliste hinzufügen", UX-Lesart). Es gibt kein systemgeneriertes Ranking und keine Score-Sortierung, die Liste wird nach den Profil-Eingaben gefiltert (Positionsbedarf, Budget). (Entschieden 2026-07-11, ersetzt die frühere Fassung "sortierte Kandidatenliste aus Fit-Score mal Verfügbarkeits-Heuristik".)
**Konsequenzen (testbar):**
- Die Liste enthält ausschließlich manuell aufgenommene Spieler und überlebt App-Neustarts.
- Filter nach den Profil-Eingaben (Budget, Positionsbedarf) sind anwendbar, eine Sortierung nach Fit-Score findet nicht statt. Der Fit-Score je Kandidat (FR-33) darf angezeigt werden, sofern das Profil die nötigen Angaben enthält.

### 4.8 Spieler-Forecast (experimentell)

**Beschreibung:** Vorhersage der Leistung eines Spielers im nächsten Spiel, klar als experimentell gelabelt. Realisiert die "wie schneidet er nächstes Spiel ab"-Idee ehrlich: als Verteilung, nicht als Versprechen.

**Funktionale Anforderungen:**

#### FR-36: Nächstes-Spiel-Forecast
Je Spieler mit anstehendem Spiel: erwartetes SV-Rating als Intervall und Wahrscheinlichkeit einer Torbeteiligung, mit Kontext (Gegnerstärke, Heim/Auswärts, Form) und Baseline-Vergleich.
**Konsequenzen (testbar):**
- Ausgabe enthält immer ein Unsicherheitsintervall und das Label "experimentell".
- Der Modell-Report weist die Forecast-Güte gegen die naive Baseline (Saisonmittel des Spielers) aus.

### 4.9 Berichteter Spielerkontext

**Beschreibung:** Spielerbezogene Meldungen werden im Post-MVP-Bereich Goalgebra Scout als quellengebundene, zeitlich eingeordnete Ereignisse gebündelt. Das Panel ist sichtbar von sportlichen Modellen getrennt und dient weder als Charakterdiagnose noch als Rating- oder Ranking-Signal.

**Funktionale Anforderungen:**

#### FR-37: Quellengebundener Feed je Spieler
Das Spieler-Profil zeigt aktuelle Meldungen aus offiziellen Feeds oder ausdrücklich lizenzierten Schnittstellen mit Quelle, Zeitstempel und Originallink. Für Transfermarkt wird ausschließlich der offizielle RSS-Feed genutzt; Spieler- und Artikelseiten werden nicht automatisiert abgerufen.
**Konsequenzen (testbar):**
- Persistiert werden Feed-ID, Titel, Teaser, Quelle, Zeitpunkt und Originallink; keine Artikel-Volltexte oder Bilder.
- Jede Meldung verlinkt auf die Originalquelle und wird über Feed-ID beziehungsweise normalisierten Link dedupliziert.
- Ein automatisierter Test belegt für die Transfermarkt-Quelle, dass keine Spieler- oder Artikelseite abgerufen wird.

#### FR-38: Quellengebundene Ereignisse
Zugeordnete Meldungen können in die Kategorien Verfügbarkeit, Disziplin, berichtetes Trainingsverhalten, zugeschriebenes Führungs-/Teamverhalten, Transfer und Sonstiges eingeordnet werden.
**Konsequenzen (testbar):**
- Jedes Ereignis trägt Quelle, Datum, betrachteten Zeitraum, Konfidenz und Status: bestätigt, berichtet, unbestätigt oder widersprochen.
- Vorfälle bleiben zeitgebunden. Charakter-, Professionalitäts-, Reputations-, Persönlichkeits- und medizinische Profile oder Scores sind ausgeschlossen.
- Ereignisse fließen nachweislich nicht in 1X2, SV-Rating, Similar Player, Fit-Score, Transfer-/Spielerprognosen oder Kandidatenlisten ein. Nur grobe, separat bestätigte Verfügbarkeit darf die voraussichtliche Aufstellung (FR-9) speisen und ist dort als Quelle ausgewiesen.

#### FR-39: Sammlung und optionale Zusammenfassung
Das System sammelt zulässige Feed-Items je Refresh-Lauf, ordnet sie über den bekannten Kader-Gazetteer Spielern zu und kann daraus eine quellengebundene Zusammenfassung erzeugen.
**Konsequenzen (testbar):**
- Zweimaliges Pollen derselben Items erzeugt keine Duplikate.
- Spieler-Zuordnung erfolgt über den bekannten Spieler-Kader (Gazetteer-Abgleich), Trefferqualität ist stichprobenhaft geprüft.
- Eine KI-Zusammenfassung trennt belegte Information, Attribution und offene beziehungsweise widersprüchliche Angaben und persistiert Modell-, Prompt- und Quellitem-Provenienz.
- Unbelegte Aussagen werden verworfen; bei zu geringer oder widersprüchlicher Quellenlage erscheint eine neutrale Template-Zusammenfassung oder keine Zusammenfassung.
- Das Panel trägt permanent den Hinweis: „Berichteter Kontext – keine Charakterdiagnose und keine sportliche Bewertung.“

### 4.10 CV-Videoanalyse

**Beschreibung:** Das Computer-Vision-Aushängeschild: Aus einem einzelnen, erhöht und mittig aufgenommenen Weitwinkel-Video eines Spiels werden Spielstatistiken berechnet. Kette: Erkennung (Spieler, Torwart, Schiedsrichter, Ball), Team-Zuordnung, Tracking, Feldkalibrierung (Homographie), Metriken. Rechtliche und technische Grundlage: `docs/datengrundlage-und-rechtslage.md`. Realisiert UJ-3.

**Funktionale Anforderungen:**

#### FR-40: Video-Upload mit Aufnahme-Anforderungen
Der Nutzer lädt eine Videodatei hoch. Die Anforderungen an die Aufnahme (erhöhte, feste Kamera an der Mittellinie, Weitwinkel, Vollfeld) sind am Upload dokumentiert, grobe Verstöße werden erkannt und gemeldet.
**Konsequenzen (testbar):**
- Unterstützte Formate und Grenzen (Dateigröße, Länge) sind dokumentiert, Verstöße blockieren den Upload mit verständlicher Meldung.
- Ein erkennbar ungeeigneter Aufnahmewinkel (z.B. Bodenkamera) erzeugt eine Warnung mit Fortfahren-Option, nie einen stillen Fehllauf.

#### FR-41: Analyse-Pipeline
Die Analyse läuft asynchron mit Fortschrittsanzeige: Objekterkennung, Team-Zuordnung (Trikotfarbe), Spieler-Tracking, Ball-Tracking, Feldkalibrierung, Kamerabewegungs-Kompensation.
**Konsequenzen (testbar):**
- Der Nutzer sieht Phase und Fortschritt, ein Abbruch ist möglich.
- Ergebnisse sind persistiert und nach App-Neustart wieder aufrufbar.

#### FR-42: Analyse-Ergebnisse
Ergebnisansicht je analysiertem Spiel: Distanz, Durchschnitts- und Spitzengeschwindigkeit, Sprints je Spieler, Ballbesitz je Team, erkannte Pässe und Schüsse (heuristisch), 2D-Feld-Replay und Heatmaps je Spieler/Team.
**Konsequenzen (testbar):**
- Physische Metriken (Distanz, Tempo) sind je anonymem Track ausgewiesen und nur dann als Spieler-Kennzahl lesbar, wenn die Track-Abdeckung dieses Tracks die Schwelle aus configs/domain.yaml erreicht. Darunter erscheinen sie als typisierte Absenz mit deutschem Erklärtext statt als Zahl. Event-Metriken (Pässe, Schüsse) sind als heuristisch gekennzeichnet und unterliegen einer eigenen Regel: sie erscheinen als typisierte Absenz, solange die Ball-Genauigkeit (`vision.heuristik_guete.ball_praezision`) unbelegt ist, unabhängig von der Track-Abdeckung.

#### FR-43: Qualitäts-Kennzeichnung und Korrektur
Jedes Ergebnis trägt Konfidenz-Angaben (Track-Abdeckung, Kalibrierungsgüte). Unterschreitet eine Kennzahl ihre dokumentierte Belastbarkeitsschwelle, wird sie nicht als Zahl ausgeliefert, sondern als typisierte Absenz mit deutschem Erklärtext. Der Nutzer kann die Team-Zuordnung einzelner Spieler manuell korrigieren, betroffene Statistiken werden neu berechnet.
**Konsequenzen (testbar):**
- Nach einer manuellen Team-Korrektur ändern sich Ballbesitz und Team-Aggregate nachvollziehbar, sofern die Ball-Genauigkeit belegt ist. Ist sie unbelegt, verweigert die API den Ballbesitz nach FR-42, und die Korrektur wirkt sichtbar nur auf die Team-Aggregate, die nicht an der Ballspur hängen.

### 4.11 Datenfundament

**Beschreibung:** Die unglamouröse Basis, auf der alles steht: Scraper, Snapshot, ID-Mapping, Datenqualität. Für das Showcase ist dieses Feature sichtbar (Datenstand, Coverage-Reports, Mapping-Qualität), nicht versteckt. Kanonische Referenz der Quellen und Felder: `docs/daten-katalog.md`.

**Funktionale Anforderungen:**

#### FR-44: Daten-Inventur
Alle angebundenen Quellen sind einzeln ausführbar, ein Inventur-Lauf erzeugt einen Coverage-Report: welche Felder kamen je Quelle, Liga und Saison real an. Die endgültige Feld- und Quellenauswahl je Feature fällt auf Basis dieses Reports, nicht vorab.
**Konsequenzen (testbar):**
- Der Coverage-Report existiert als einsehbares Artefakt (je Quelle: Ligen, Saisons, Zeilen, Füllgrade der Kernfelder).

#### FR-45: Snapshot-Verwaltung
Die App arbeitet vollständig aus einem versionierten lokalen Snapshot. Scraping und App-Betrieb sind entkoppelt.
**Konsequenzen (testbar):**
- Die App startet und funktioniert ohne Internetverbindung vollständig aus dem Snapshot (alle Ansichten außer Live-Refresh).
- Der Datenstand (Stichtag je Quelle) ist in der App sichtbar.

#### FR-46: ID-Mapping
Spieler und Teams sind quellenübergreifend verknüpft: vorhandene Mapping-Ressourcen zuerst, Fuzzy-Matching (Name plus Geburtsdatum plus Verein) als Fallback mit konservativen Schwellen. Unsichere Fälle landen in einer Prüf-Queue statt automatisch zugeordnet zu werden.
**Konsequenzen (testbar):**
- Ein Mapping-Report weist je Quellenpaar Match-Rate, Auto-/Manuell-/Unmatched-Anteile aus.
- Eine Stichproben-Prüfung der Auto-Matches ist dokumentiert (Fehlmatch-Quote).
- Die Prüf-Queue ist in der App bedienbar (bestätigen, ablehnen, manuell zuordnen).

#### FR-47: Refresh-Lauf
Ein nutzergesteuerter Refresh aktualisiert aktuelle Spieltage, Vorhersagen und News unter Einhaltung aller Rate Limits. Der Refresh arbeitet inkrementell: bereits gescrapte Spiele kommen aus dem Cache bzw. aus lokalen Dateien, gescrapt wird nur, was neu ist. Kein Dauerbetrieb.
**Konsequenzen (testbar):**
- Ein Refresh-Lauf protokolliert je Quelle Erfolg/Fehlschlag und aktualisiert den sichtbaren Datenstand.
- Ein wiederholter Refresh ohne neue Spiele löst keine erneuten Quell-Requests für bereits vorhandene Spiele aus.
- Der Ausfall einer fragilen Quelle bricht den Lauf nicht ab, sondern wird protokolliert und degradiert nur die betroffenen Panels.

#### FR-48: Datenqualitäts-Checks
Automatisierte Plausibilitätsprüfungen auf dem Snapshot: Duplikate, Minuten-Summen je Saison, NULL-Semantik (z.B. Ablöse unbekannt vs. ablösefrei), Ausreißer.
**Konsequenzen (testbar):**
- Checks laufen je Snapshot-Erstellung und erzeugen einen Befundbericht, kritische Befunde blockieren die Snapshot-Freigabe.

### 4.12 Showcase-Verpackung

**Beschreibung:** Der Erstkontakt ist selbst eine Anforderung: Ein Gutachter muss ohne Vorwissen in Minuten zu einer laufenden, gefüllten App kommen und die Substanz finden. Realisiert UJ-1.

**Funktionale Anforderungen:**

#### FR-49: Quickstart mit Beispiel-Snapshot
Das Repository enthält ein README mit Setup-Anleitung und einen mitgelieferten Beispiel-Snapshot, aus dem die App ohne eigenes Scraping startet.
**Konsequenzen (testbar):**
- Frischer Checkout plus dokumentierte Schritte führen zu einer lauffähigen, gefüllten App in unter 15 Minuten. `[ANNAHME: Richtwert]`
- Das README nennt Architektur, Datenquellen, Modelle und verlinkt die Modell-Reports (FR-15, FR-30, FR-46).

#### FR-50: Demo-Video
Ein kurzes Demo-Video führt durch die Kern-Flows (Spielübersicht, Spieldetail, Profil, Similar-Player, Vorhersage, CV-Analyse) und ist im README verlinkt.
**Konsequenzen (testbar):**
- Das Video existiert als verlinktes Artefakt und deckt die genannten Flows ab. `[ANNAHME: Länge wenige Minuten]`

### 4.13 Video-Ansicht der CV-Analyse

**Beschreibung:** Die Analyse wird am Bild nachvollziehbar, nicht nur an einer Tabelle. Ergänzt am 2026-07-30 mit dem Machbarkeits-Ziel: der Showcase muss zeigen, was der Detektor am laufenden Bild leistet, damit ein Prüfer Können und Nicht-Können selbst beurteilen kann. Beide FRs hängen weder an der Ballspur noch an der Feldkalibrierung.

**Funktionale Anforderungen:**

#### FR-51: Video-Wiedergabe der Analyse
Das hochgeladene Video ist im Dashboard abspielbar. Die Auslieferung läuft über `/api/*` (AR-12), erlaubt Sprünge in der Zeitachse und startet nie von selbst.
**Konsequenzen (testbar):**
- Ein Vollabruf antwortet 200 mit `accept-ranges`, ein Bereichsabruf 206 mit `content-range`, ein Bereich jenseits der Datei 416.
- Eine unbekannte Analyse-ID und eine gelöschte Datei antworten 404, nie 500 (AR-7).
- Das Video erscheint auch, solange der Tracking-Lauf noch läuft. Bei rund 4,5 Stunden Laufzeit je Halbzeit ist es die einzige Rücklaufinformation.

#### FR-52: Overlay über der Video-Wiedergabe
Die erkannten Personen werden über dem laufenden Video markiert. Die Markierung sitzt am Fußpunkt, das Team ist zweikanalig kodiert (UX-DR13). Eine Statusleiste nennt je Frame die Zahl erkannter Personen gegen die erwartete Zahl, damit die Erkennungslücke sichtbar ist statt vermutet.
**Konsequenzen (testbar):**
- Die Boxen kommen aus `tracks.parquet` in Bildkoordinaten. Die manuelle Team-Korrektur ist angewendet, und die Ball-Filterung ist dieselbe wie im Positionen-Slot, nicht eine zweite (FR-42, Story 8.7).
- Lücken innerhalb eines Fragments werden bis zu einem konfigurierten Fenster überbrückt. Eine überbrückte Markierung ist von einer gemessenen visuell unterscheidbar, weil sie sonst eine Detektion behauptet, die in diesem Frame nicht stattgefunden hat.
- Die Antwort trägt Quellgeometrie und `start_time`, damit die Frame-Zuordnung bei allen vier Videoformaten stimmt (14 von 20 Dateien starten bei 1,0 s).
- Keine Trikotnummer und keine stabile Personen-Beschriftung (AR-5). Keine km/h und keine Meter je Spieler. Fragmentnummer und Konfidenz nur bei Zeigerkontakt.

## 5. Informationsarchitektur und Erscheinungsbild

### 5.1 Oberflächen und Navigation
Top-Level-Bereiche der App, Forecast-first:
1. **Vorhersagen** (Start): Forecast-Übersicht, Coverage, Modell-Report und Ergebnisrückblick.
2. **Spiele**: Spielübersicht und Matchdetails als Kontext und Drill-down.
3. **Vision**: „Goalgebra Vision · Praktikumsstrang“ mit Upload, Analyse und Ergebnissen.
4. **Spieler**: Goalgebra-Scout-Suche und Spielerprofile, erst ab dem Scout-Gate aktiv.
5. **Vergleich**: Spieler-Vergleichsansicht (FR-27), auch direkt aus Profilen erreichbar.
6. **Vereins-Fit**: Vereinsprofile und Kandidatenliste (4.7).
7. **Daten**: Datenstand, Coverage-, Mapping- und Modell-Reports (4.11), das sichtbare Fundament fürs Showcase.

Nach Abschluss des Forecast-MVP führt `/` zu `/vorhersagen`. Vorher zeigt die Route einen typisierten Entwicklungszustand und fällt nicht still auf eine Match-first Startseite zurück. Noch nicht freigegebene Scout-Bereiche erscheinen nicht als scheinbar funktionsfähige Hauptwege und liefern weder Dummywerte noch leere Erfolgszustände.

Alle Entitäten sind kreuzverlinkt: Spieler in Timelines, Aufstellungen und Rankings führen ins Profil, Spiele im Match-Log führen ins Spieldetail.

### 5.2 Erscheinungsbild
Hochmodern und dynamisch anpassbar, im Auftritt einer aktuellen SaaS-Lösung. Referenzen: Sofascore (Informationsdichte), Partnerfirma (Scouting-Layer), moderne SaaS-Dashboards (Klarheit, Komponenten-Disziplin). Anti-Referenz: Daten-Notebook-Ästhetik und überladene Wett-Portale. Charts sind interaktiv (Hover-Details, Filter), nicht statische Bilder. Die UI-Sprache ist Deutsch (bestätigt). `[ANNAHME: dunkles Theme als Default mit hellem Theme als Option, entscheidet der UX-Schritt]` Die visuelle Detailarbeit gehört in den UX-Workflow, nicht in diese PRD.

## 6. Übergreifende NFRs

- **NFR-1 Lokal-first:** Alle Funktionen laufen vollständig auf einem Entwickler-Rechner (WSL2) ohne Cloud-Abhängigkeiten. Internet ist nur für Scraping/Refresh nötig.
- **NFR-2 Scraping-Disziplin:** Rate Limits der Quellen werden strikt eingehalten (FBref max. 8,5 Requests/Minute via 7s-Delay, eigene Drossel um 1 Request/Sekunde für ungedrosselte Reader, keine Parallelisierung innerhalb einer Quelle). Historische Daten werden genau einmal gescrapt und gecacht.
- **NFR-3 Degradation statt Ausfall:** Der Ausfall einer fragilen Quelle (Sofascore, WhoScored, SoFIFA) degradiert einzelne Panels mit erklärender Kennzeichnung, niemals ganze Seiten oder Läufe.
- **NFR-4 Reproduzierbarkeit:** Setup, Datenstände und Modelle sind reproduzierbar: dokumentierte Umgebung, versionierte Snapshots, feste Seeds, temporale Train/Test-Splits.
- **NFR-5 Transparenz:** Jedes ML-Ergebnis trägt Unsicherheit und Erklärung, jeder Screen zeigt bei Bedarf den zugrunde liegenden Datenstand. Modell-Reports sind Teil des Produkts.
- **NFR-6 Performance:** Kernansichten (Forecast-Übersicht, Spielübersicht, Spieldetail, Profil) laden aus dem lokalen Snapshot in unter 2 Sekunden. `[ANNAHME: Richtwert]` Goalgebra-Vision-Läufe sind ausdrücklich ausgenommen (Batch-Charakter).
- **NFR-7 Lizenz-Compliance und Quellen-Disziplin:** StatsBomb-Attribution wird erfüllt, keine kommerzielle Nutzung, keine News-Volltexte. Zugriffe auf ToS-Graubereichs-Quellen (Sofascore, WhoScored) laufen ausnahmslos cache-first, strikt sequenziell je Quelle und mit mindestens 1 Sekunde Drossel je Request, ohne Parallelisierung. News verwenden ausschließlich offizielle Feeds oder lizenzierte Schnittstellen; Transfermarkt wird nur über den offiziellen RSS-Feed angebunden, ohne automatisierten Abruf von Spieler- oder Artikelseiten. Das Tagesbudget je Quelle und Phase steht genau einmal in `configs/domain.yaml`, der tatsächliche Verbrauch ist je Lauf im Job-Log und im Manifest protokolliert. Erlaubt sind zusätzlich dokumentierte einmalige Backfill-Läufe je Quelle und Fenster-Stufe (jede Stufe genau einmal, Stufen in `configs/domain.yaml`) mit eigenem, ebenfalls dort hinterlegtem Backfill-Budget: resume-fähig aus dem Cache, mit sofortigem Stopp der betroffenen Quellen-Phase statt stillem Überspringen bei 403 oder 429 und mit einer Abbruch-Bilanz im Manifest. Nach dem Backfill gilt wieder das Tagesbudget. Historische Daten werden genau einmal geholt und dauerhaft gecacht, ein Re-Scrape derselben Zeile ist ein Fehler und kein Normalfall. Gesundheitsbezogene Felder aus Quell-Payloads (Ausfallgründe, Verletzungsklartexte) werden beim Cache-Write verworfen und nie persistiert (Art. 9 DSGVO).

## 7. Nicht-Ziele (explizit)

- Kein Wettprodukt und keine Einsatz-/Geldempfehlungen. Vorhersagen sind Analyse-Demonstration.
- Kein öffentlicher Betrieb, kein Hosting, keine Accounts und kein Login in v1 (bewusst spätere Ausbaustufe).
- Kein Sekunden-Live-Ticker. Aktualität entsteht durch manuelle Refresh-Läufe.
- Keine native Mobile-App, Zielplattform ist der Desktop-Browser (responsive als Qualitätsanspruch, nicht als eigenes Produkt).
- Kein eigenes xG-Modell in v1, xG kommt aus den Quellen (bestätigt).
- Kein Einbinden historischer FBref-Advanced-Dumps. xG- und Advanced-Metriken kommen aus den lebenden Quellen (bestätigt).
- Keine Export-Funktionen (PDF, CSV, Druckansichten) in v1. Ergebnisse leben in der App (bestätigt).
- Keine Speicherung oder Anzeige von News-Volltexten oder -Bildern, nur Feed-Metadaten und Teaser mit Quellenlink.
- Keine Charakter-, Professionalitäts-, Reputations-, Persönlichkeits- oder medizinischen Profile aus Nachrichtenmeldungen.
- Keine kommerzielle Nutzung oder Datenweitergabe ohne vorherige Lizenz- und Rechtsklärung (siehe Rechts-Doku).

## 8. Umfangs- und Baureihenfolge

Der Rahmen ist die 4-Wochen-Timebox des Abschlussprojekts. Der Umfang wird über prüfbare Produktgates statt über einen ungewichteten Gesamt-MVP gesteuert. Goalgebra Vision wird als vollständiger, verpflichtender Praktikumsstrang zuerst gebaut; Goalgebra Forecast folgt nachrangig, wenn die Timebox es zulässt. Goalgebra Scout folgt danach schrittweise. Bereits abgeschlossene Arbeit wird nicht zurückgerollt.

### 8.1 Baureihenfolge
1. **Erledigt:** Plattform- und Datenfundament (Epic 1), Match-Center (Epic 2) und Spieler-/Sofascore-Datenschicht (Epic 10).
2. **Gate B – Goalgebra Vision:** vollständiger verpflichtender Praktikumsstrang (Epic 8).
3. **Gate A – Goalgebra Forecast MVP:** Modell, Feature-Cutoffs, Ledger, Evaluation, Forecast-Startseite und Match-Integration (Epic 5), nachrangig.
4. Frühes Forecast-Showcase mit reproduzierbarem Quickstart und Review-Paket (Story 9.1), direkt nach Epic 5.
5. Goalgebra Scout Basis: Spielerprofile und Suche (Epic 3).
6. Goalgebra Scout Intelligence: Rating, Rollen, Similar Player und Vergleich (Epic 4).
7. Forecast Plus: voraussichtliche Aufstellung (Story 7.1).
8. Forecast Plus: experimenteller Spielerforecast (Story 7.2).
9. Vereins-Fit und Transfererfolg (Epic 6).
10. Berichteter Spielerkontext: Feed-Ingest, Zuordnung, Ereignisse und sichere Zusammenfassung (Stories 7.3 und 7.4).
11. Finale Showcase-Verpackung: gemessener Gesamt-Quickstart und Demo-Video (Stories 9.2 und 9.3).

### 8.2 Außerhalb v1
- Hosting, Multi-Tenant, Login und Rollen/Rechte.
- Live-Produktiv-Datenpipelines statt Snapshot plus manuellem Refresh.
- Kommerzielle Lizenz- und Datenschutzklärung.
- `[NOTE FOR PM]` Login und Hosting sind emotional vorgemerkt ("kommt später"): bei Zeitpuffer zuerst ein einfacher Read-only-Hostingpfad, nicht Multi-Tenant.

## 9. Qualitätsziele der Modelle

Die Qualitätsziele sind verbindliche Gates für Forecast und Vision. Numerische Toleranzen bleiben in `configs/domain.yaml` justierbar; Split-, Leakage-, Provenienz- und Konsistenzregeln sind keine optionalen Annahmen.

**Gate A – Forecast**
- **SM-F1:** Leakage-Tests belegen, dass keine Information nach dem Feature-Cutoff und kein News-, Rating-, Vision- oder Nutzer-Store-Feld in 1X2 eingeht.
- **SM-F2:** Brier Score und Log Loss werden auf einem fixierten temporalen Holdout gegen Heimvorteil und Elo-only ausgewiesen. Ein Quoten-Benchmark wird nur auf identischer Coverage gezeigt; ihn zu schlagen ist kein Freigabekriterium.
- **SM-F3:** Reliability/ECE und Kalibrierungsdaten sind sichtbar; Kalibrierung nutzt ausschließlich den getrennten Validierungs-/Kalibrierungssplit.
- **SM-F4:** Jede Vorhersage ist vor Anpfiff eingefroren und wird auf allen Oberflächen aus derselben Ledger-Zeile gelesen; Coverage und Absenzen werden vollständig ausgewiesen.

**Gate B – Vision**
- **SM-V1:** Ein versioniertes Referenzvideo durchläuft Upload, Preflight, Tracking, Kalibrierung, Aggregation, Ergebnisansicht und Qualitätsprüfung vollständig.
- **SM-V2:** Track-Abdeckung und Reprojektionsfehler werden gegen konfigurierte Schwellen geprüft; degradierte Metriken sind sichtbar gekennzeichnet.
- **SM-V3:** Teamkorrektur und Re-Aggregation sind deterministisch, überschreiben keine Rohtracks und bleiben nach Neustart reproduzierbar.

**Plattform und Scout**
- **SM-1**: SV-Rating korreliert mit einem professionellen Referenz-Rating, Spearman ≥ 0,55 auf einer Held-out-Saison je Big-5-Positionsgruppe. Validiert FR-28 bis FR-30.
- **SM-3**: ID-Mapping erreicht für Big-5-Spieler ≥ 95 Prozent Auto-Match-Rate bei ≤ 1 Prozent Fehlmatch-Quote in der dokumentierten Stichprobe. Validiert FR-46.

**Sekundär**
- **SM-4**: Similar-Player besteht die Plausibilitätsliste (dokumentierte bekannte Vergleichspaare) zu ≥ 80 Prozent. Validiert FR-25.
- **SM-5**: Voraussichtliche Aufstellungen treffen im Backtest im Schnitt ≥ 8 von 11 Startern der Big-5-Teams. Validiert FR-9.

**Gegen-Metriken (nicht optimieren)**
- **SM-C1**: Trefferquote der Empfehlung wird nicht auf Kosten der Kalibrierung optimiert. Ein überkonfidentes Modell mit besserer Trefferquote ist eine Verschlechterung. Balanciert SM-F2 und SM-F3.
- **SM-C2**: Mapping-Abdeckung wird nicht auf Kosten der Fehlmatch-Quote erhöht. Unmatched ist besser als falsch gematcht. Balanciert SM-3.

## 10. Offene Fragen

1. Deutsche Ligen konkret: Wie tief initial (2. Bundesliga, 3. Liga, Regionalligen)? Die Datenlage fällt unterhalb der 3. Liga stark ab, die Inventur (FR-44) liefert die Entscheidungsgrundlage. Zu beachten: Marktwert/Bio für 2. Bundesliga und 3. Liga brauchen einen eigenen Beschaffungspfad (transfermarkt-api statt transfermarkt-datasets, siehe Addendum).
2. Vereinsprofil-Dimensionen: welche Spielstil-Achsen genau (z.B. Pressing-Intensität, Ballbesitz-Neigung, Umschaltgeschwindigkeit, Linienhöhe)? Robin ist sich noch nicht sicher, Vorschlag folgt in der Architektur-/Modellphase.

## 11. Annahmen-Index

Bestätigt im Review vom 2026-07-10: Snapshot-Betrieb mit nutzergesteuertem, inkrementellem Refresh, H2H/Form, Rating-Skala 1 bis 10, Vereinsprofil-Umsetzung, kein eigenes xG-Modell, kein FBref-Advanced-Dump, keine Export-Funktionen, UI-Sprache Deutsch, Heatmap-Fallback als Anforderung (datenrealistisch als Tiefen-Pfad formuliert).

Ersetzt durch die Kurskorrektur vom 2026-07-15: Die frühere match-first-Baureihenfolge und Spielübersicht als Startscreen gelten nicht mehr. Goalgebra ist Forecast-first; Goalgebra Vision bleibt der verpflichtende Praktikumsstrang, Goalgebra Scout folgt Post-MVP.

Aufgelöst:
- §4.2 FR-8 (Produktentscheidung vom 2026-07-12): Quell-Momentum (Sofascore-graph) ist die Primärquelle, das schussbasierte Gefahren-Momentum der gekennzeichnete Fallback. Die ursprüngliche Annahme (eigene Event-Berechnung primär, Quell-Daten als Fallback) ist damit umgekehrt entschieden, die alte Event-Formel entfällt ersatzlos.

Noch offen:
- §4.6: Minuten-Schwellen (Match-Rating ab 20 Minuten, Saison-Rating und Rollen-Zuordnung ab 450 Saisonminuten), justierbar.
- §4.12 FR-49/FR-50: Quickstart-Richtwert 15 Minuten, Demo-Video wenige Minuten.
- §5.2: Dunkles Theme als Default, helles als Option (entscheidet der UX-Schritt).
- §6 NFR-6: Ladezeit-Richtwert unter 2 Sekunden.
- §9: Alle Zielwerte der Qualitätsziele sind Setzungen und justierbar.
