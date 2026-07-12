# Epic 2 Context: Match-Center: Spielübersicht und Spieldetail

<!-- Generated from planning artifacts. Regenerate with compile-epic-context if planning docs change. -->

## Goal

Das Match-Center macht den Spieltag navigierbar: eine Tagesliste aller Spiele der abgedeckten Wettbewerbe mit Datums-Navigation und Status-Filter, dahinter vollwertige Spieldetailseiten mit Spielkopf samt Wetter, H2H und Form, Event-Timeline, Statistik-Balken mit Perioden-Filter, Momentum-Graph und realen Aufstellungen auf einer Spielfeld-Grafik. Nebenbei legt das Epic drei projektweite Fundamente: die Chart-Basisschicht, das kanonische Pitch-Koordinatensystem und den Beispiel-Snapshot als kanonische Test-Fixture, die spätere Epics wiederverwenden.

## Stories

- Story 2.1: Spieldaten-Ingest und Tagesliste mit Datums-Navigation und Status-Filter
- Story 2.2: Spieldetail-Grundgerüst: Spielkopf, statusabhängige Tabs, H2H und Form
- Story 2.3: Chart-Basisschicht und Match-Statistiken mit Perioden-Filter
- Story 2.4: Event-Timeline und Momentum-Graph
- Story 2.5: Pitch-Koordinatensystem, Spielfeld-Grafik und reale Aufstellungen
- Story 2.6: Beispiel-Snapshot als kanonische Test-Fixture des Match-Centers

## Requirements & Constraints

- Tagesliste: alle Spiele eines Datums, gruppiert nach Wettbewerb mit Liga-Header, Top-Ligen zuerst (kuratierte Sortierung in configs/domain.yaml, Unkonfiguriertes alphabetisch dahinter). Je Zeile Anstoßzeit bzw. Spielminute/Status, beide Teams und Ergebnis. Default-Datum ist heute.
- Spielstatus ist snapshot-basiert und datenstand-first vorberechnet: beendet nur bei vorliegendem Endstand (inklusive Verlängerung und Elfmeterschießen), live nur bei ingestierten In-Spiel-Daten, sonst anstehend, auch wenn der Anpfiff vor dem Snapshot-Stichtag liegt. Sonderausgänge (Abbruch, Annullierung, Verlegung) sind nie live. Kein Live-Polling, das Frontend leitet Status und Spielminute nie aus der Systemuhr ab.
- Spielkopf: Teams, Ergebnis bzw. Anstoßzeit, Wettbewerb, Spieltag, Datum, Stadion und Wetter zum Anpfiff. Wetter nur bei geocodiertem Stadion, sonst wird die Zeile ohne Platzhalter und ohne Fehler ausgeblendet. H2H mindestens die letzten 5 Duelle soweit vorhanden (keine Auffüllung), Form beider Teams als letzte 5 Spiele.
- Match-Statistiken: Balken-Gegenüberstellung (Ballbesitz, Schüsse, Schüsse aufs Tor, Ecken, Fouls, xG wo verfügbar) mit Perioden-Filter (gesamt, Halbzeiten) je Datenlage. Fehlende Kategorien werden weggelassen statt mit 0 gefüllt, tote Filter-Optionen entfallen.
- Event-Timeline: Tore mit Schütze und Vorlage, Karten und Wechsel in Minutenreihenfolge inklusive Nachspielzeit ("45+2"), Spielernamen verlinken auf die kanonische Profil-URL.
- Momentum: im Build vorberechnet, primär eigene Event-Berechnung mit Quell-Momentum als Fallback, Herkunft je Reihe ausgewiesen. Ohne Datenbasis wird die Sektion ausgeblendet statt leer zu rendern.
- Aufstellungen: Formation, Startelf, Bank und Wechsel mit Einwechselminute auf der Spielfeld-Grafik. Anstehende Spiele und Ligen ohne Daten rendern typisierte Absenzen.
- Datenlücken degradieren nur einzelne Panels mit Erklärung, nie ganze Seiten oder Läufe. NULL heißt unbekannt und wird nie 0.
- Kernansichten laden offline aus dem lokalen Snapshot in unter 2 Sekunden.
- Scraping: Rate Limits strikt, cache-first, sequenziell je Quelle, kein Re-Scraping vorhandener Spiele. Die endgültige Quellen- und Feldauswahl folgt dem Coverage-Report der Inventur aus Epic 1.
- StatsBomb-Attribution auf jeder Visualisierung mit StatsBomb-Daten, Quellenangabe je Panel.

## Technical Decisions

- Drei Stationen strikt getrennt: die Pipeline-CLI baut Snapshots (DuckDB plus Manifest), die API liest nur den aktiven Snapshot, das Frontend spricht nur die API. Kein Scraping im Request-Pfad.
- Neue Snapshot-Tabellen: Wettbewerbe, Vereine und Spiele (inklusive historischer Saisons) im core-Namensraum, Match-Statistiken je Spiel und Periode im stats-Namensraum mit Herkunfts-Spalte je Zeile, Event-Tabellen (Tore, Karten, Wechsel) sowie die minimale core-Spieler-Tabelle (kanonische player_id, Name, später Rückennummern), befüllt aus Event- und Aufstellungsquellen. Unmappbare Akteure bleiben unmatched statt falsch zugeordnet.
- Kanonische Schlüssel sind Transfermarkt-IDs (game_id, club_id, player_id), stabil und URL-tauglich. Wettbewerbe über kuratierte Codes.
- Zeit-Konventionen: Anstoßzeiten als UTC ISO-8601, Tages-Bucketing genau einmal in der API auf Europe/Berlin-Basis, Event- und Spielminute als Tupel aus Periode, Minute und Zusatzminute.
- Absenz-Vertrag: je Panel entweder data oder ein absence-Objekt mit festem Enum (not_covered, below_threshold, source_failed, no_prediction) und deutschem Erklärtext aus dem Backend. Registrierte IDs liefern 200 mit Absenz, unbekannte IDs 404 als RFC-9457 problem+json. Jede Response trägt meta mit snapshot_id und Datenstand.
- Frontend-Datenfluss ausschließlich über TanStack-Query-Hooks gegen aus OpenAPI generierte Typen. Charts beziehen Rohreihen aus der API, nie Bilder.
- Pitch-Koordinatensystem: 105 × 68 Meter, Ursprung unten links, match-absolut, Angriffsrichtung als eigenes Feld. Konvertierung aus Quell-Konventionen ausschließlich beim Ingest, Serving und Frontend rechnen nichts um.
- Justierbare Parameter (Momentum-Fenster, Gewichtung, Glättung, Wettbewerbs-Sortierung) liegen in configs/domain.yaml, Stadion-Geocodes versioniert in configs/. xG-Quellen nie innerhalb einer Kennzahl mischen, Quelle ausweisen.
- Beispiel-Snapshot: regulärer Voll-Build ohne Lizenz-Filter (Repo privat), markiert über example.json mit der Pipeline-CLI als einzigem Schreiber. Die Repo-Kopie unter seed/ ist read-only pytest-Fixture und wird bei leerem DATA_DIR per Seed-Import (Schema- und Manifest-Check statt DQ-Lauf) übernommen und aktiviert, nie direkt zur Laufzeit gelesen.

## UX & Interaction Patterns

- Filter-Chips (Wochentabs plus Kalender-Popover, Status-Filter, Perioden-Filter) wirken sofort, sind kombinierbar und markieren den aktiven Zustand sichtbar. Wochentabs und Tabs sind per Pfeiltasten bedienbar, Enter öffnet die fokussierte Spielzeile.
- Spieldetail-Tabs (Details, Statistiken, Aufstellungen, Vorhersage) mit statusabhängigen Inhalten vor und nach Anpfiff, aktiver Tab mit 1px-Akzent-Unterkante.
- Gapbox als Standard für Datenlücken: gestrichelte Border, zentrierte Erklärung ("Für diese Liga nicht verfügbar") plus Zeile "Verfügbar: …". Nie Fehler, leere Fläche oder Nullwert.
- Chart-Basisschicht als eigene Komponentenbibliothek (Balken und Linien als Recharts-Wrapper, Pitch über D3-Scales), Feature-Code importiert nie recharts oder d3 direkt. Zentral erzwungen: Token-Theming beider Themes, tastatur-erreichbare Tooltips (nie hover-only), aria-label mit Kernaussage plus zugängliche Datentabelle, Legende und Datenbasis-Angabe je Chart, Datenlücken als Linien-Unterbrechung.
- Zweikanal-Regel überall: Form-Chips S/U/N mit immer sichtbarem Buchstaben, Event-Typen als Symbol plus Text, Live-Punkt mit Spielminute als zweitem Kanal, Momentum als Akzent-Tint-Fläche um die Nullachse mit Teamnamen-Labels und Tor-Markern.
- Spielfeld-Grafik: pitch- und pitch-line-Token, Spieler-Marker als Kreise mit Rückennummer (einzige Kreis-Ausnahme), Heim gefüllt in accent, Auswärts offen mit Stroke, Teamnamen-Legende, nie Team-Farben. Die Rating-Chip-Position am Marker ist vorgesehen und bleibt bis Epic 4 leer.
- States: Skeletons in Ziel-Geometrie ohne Layout-Sprung (Puls entfällt bei reduced motion), erklärende Leerzustände mit primärer Aktion (Datum ohne Spiele führt zum jüngsten Spieltag im Datenstand), Routenwechsel setzt Dokumenttitel ("{Begegnung} · Spiele · SquadVector") und Fokus/Announcement.

## Cross-Story Dependencies

- Innerhalb des Epics: Story 2.1 legt Ingest, core-Tabellen und das Status-Enum für alles Weitere. Story 2.3 liefert die Chart-Basisschicht für 2.4 (Momentum-Graph) und 2.5 (Pitch-Erweiterung). Story 2.4 legt die core-Spieler-Tabelle und die Profil-Platzhalterroute an, 2.5 reichert beide nur an. Story 2.6 setzt alle vorherigen Stories voraus.
- Aus Epic 1: Snapshot-Pipeline mit DQ-Gate und Beispiel-Snapshot-Mechanik (Story 1.4), Refresh-Framework mit registrierter Spielplan-/Ergebnis-Quelle (Story 1.7), Token-Theme und OpenAPI-Vertragskette (Story 1.1), Inventur-Report als Basis der Quellenauswahl.
- Nach vorn: Vorhersage-Slots (Badge, Panel, Tab) füllt Epic 5, Rating-Chips füllt Epic 4, die Aufstellungs-Prognose Epic 7 und die Profil-Route Epic 3, jeweils ohne UI-Umbau über die hier vorbereiteten typisierten Absenzen. Chart-Basisschicht und Pitch-Frame nutzen Epics 3, 7 und 8 weiter, der Beispiel-Snapshot ist die kanonische Test-Fixture des Projekts (bis hin zu Quickstart und Gutachter-Demo in Epic 9).
