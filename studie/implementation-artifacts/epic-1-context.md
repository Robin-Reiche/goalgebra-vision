# Epic 1 Context: Datenfundament und App-Skelett

<!-- Generated from planning artifacts. Regenerate with compile-epic-context if planning docs change. -->

## Goal

Nutzer starten die App offline aus einem versionierten, DQ-geprüften Snapshot und sehen im Daten-Bereich Coverage-Report, Mapping-Report mit bedienbarer Prüf-Queue, DQ-Befunde und Datenstand-Chip. Sie stoßen inkrementelle Refresh-Läufe mit Protokoll je Quelle an. Das Epic ist Baustufe 1 ohne Abhängigkeiten und legt das Fundament, auf dem alle Folge-Epics aufsetzen: Projekt-Setup, App-Shell, Snapshot-Mechanik, DQ-Gate, ID-Mapping und Job-Infrastruktur.

## Stories

- Story 1.1: Projekt-Fundament mit Token-Theme und API-Vertragskette
- Story 1.2: App-Shell mit Navigation, Accessibility-Floor und Responsive-Verhalten
- Story 1.3: Daten-Inventur mit Coverage-Report
- Story 1.4: Versionierter Snapshot als Datenbasis der App
- Story 1.5: Datenqualitäts-Gate für die Snapshot-Freigabe
- Story 1.6: Quellenübergreifendes ID-Mapping mit Prüf-Queue
- Story 1.7: Job-Infrastruktur und nutzergesteuerter Refresh

## Requirements & Constraints

- Lokal-first: alles läuft vollständig auf einem WSL2-Entwickler-Rechner, Internet nur für Scraping/Refresh. Die App startet und funktioniert offline aus dem Snapshot, Scraping und App-Betrieb sind entkoppelt.
- Scraping-Disziplin: FBref mit 7s-Delay (max. 8,5 Requests/Minute), ungedrosselte Reader auf 1 Request/Sekunde gedrosselt, keine Parallelisierung innerhalb einer Quelle, strikt sequenziell, cache-first. Historische Daten genau einmal scrapen, ein Wiederholungslauf löst keine erneuten Requests aus. ToS-Graubereichs-Quellen haben konfigurierte Request-Budgets, bei Erreichen stoppt der Quell-Lauf mit Klartext-Befund, Verbrauch wird protokolliert.
- Degradation statt Ausfall: eine nicht erreichbare Quelle erzeugt einen Fehler-Eintrag, andere Quellen laufen unabhängig weiter, kein Gesamtabbruch. In der UI degradieren nur betroffene Panels mit erklärender Kennzeichnung.
- Inventur: jede Quelle einzeln per Pipeline-CLI ausführbar, Coverage-Report je Quelle, Liga und Saison mit Zeilenzahlen und Füllgraden der Kernfelder, als strukturierte Tabellen unter `data/raw/` schon vor der App-View einsehbar. Kanonische Feldreferenz ist `docs/daten-katalog.md`. Zwei Verprobungen sind Pflicht: Heatmap-Endpoint (Verfügbarkeit, Struktur, Liga-Abdeckung) und Transfermarkt-game_ids für kommende Spieltage (sonst Vermerk: Surrogate-Key vor der Vorhersage-Baustufe nötig). Das Inventur-Ergebnis bindet die Feld- und Quellenauswahl aller Folge-Epics.
- DQ-Gate: Checks je Snapshot-Build mindestens auf Duplikate, Minuten-Summen je Saison, NULL-Semantik und Ausreißer, Befundbericht als Snapshot-Tabelle. Kritische Befunde blockieren die Aktivierung (Snapshot bleibt in Staging), unkritische aktivieren mit Ausweis im Manifest. pytest belegt beide Pfade über synthetische Befunde.
- ID-Mapping: Mapping-Ressourcen zuerst, Fuzzy-Matching (Name, Geburtsdatum, Verein) nur als konservativer Fallback, Unmappbares bleibt unmatched statt falsch zugeordnet. Unsichere Fälle landen in einer bedienbaren Prüf-Queue (bestätigen, ablehnen, manuell zuordnen). Mapping-Report je Quellenpaar: Match-Rate, Auto-/Manuell-/Unmatched-Anteile plus dokumentierte Stichproben-Prüfung der Auto-Matches (mindestens 50 zufällige je Quellenpaar, mit Umfang, Datum, Fehlmatch-Quote).
- Refresh: nutzergesteuert, inkrementell (nur aktuelle Spieltage, kein Re-Scraping vorhandener Spiele), Protokoll und Einzel-Retry je Quelle. Quellen melden sich über einen Registry-Vertrag an, spätere Epics erweitern nach hinten ohne Änderung am Job-Framework. Für die Abnahme ist mindestens die verprobte Spielplan-/Ergebnis-Quelle registriert plus ein Test mit Dummy-Quelle.
- Performance-Richtwert: Kernansichten laden aus dem Snapshot in unter 2 Sekunden.

## Technical Decisions

- Greenfield ohne Starter: uv-Workspace mit Members `core` (Schemas, Enums, Absenz-Codes, Config-Loader), `pipeline` (CLI: Ingest, Mapping, Build, Refresh), `api` (FastAPI), dazu `web`, `configs/`, `seed/` und `data/` via `DATA_DIR` auf ext4 im WSL-Home, nie /mnt/c. Zwei Dev-Prozesse (uvicorn :8000, next dev :3000) über genau ein Start-Script.
- Bindende Stack-Versionen: Python 3.11, uv 0.11.x, FastAPI 0.139.x, Pydantic 2.13.x, Polars 1.42.x (primär, pandas 3.0.x nur Interop), DuckDB 1.5.x, soccerdata 1.9.0 als git-Install vom eigenen Fork Robin-Reiche/soccerdata (Commit 1da16a4), Next.js 16.2.x, React 19.2.x, Tailwind 4.3.x, shadcn CLI v4, TanStack Query 5.101.x.
- Drei-Stationen-Trennung: Pipeline (eigenständige CLI) baut versionierte read-only Snapshots, FastAPI liest nur aktiven Snapshot plus Nutzer-Store und importiert keinen Pipeline-Code im Request-Pfad, Frontend spricht nur die API. Kein On-Demand-Scraping in Requests.
- Snapshot: Verzeichnis mit einer DuckDB (Schema-Namensräume `core`/`stats`/`ml`/`meta`), `models/` und `manifest.json` (Stichtag je Quelle, DQ, Coverage, Schema-Version, globaler UTC-Stichtag als einzige Uhr). Builds in Staging, Aktivierung atomar per write-temp-then-rename über `active.json` mit der Pipeline-CLI als einzigem Schreiber. Schema-Versions-Kontrakt lebt in `core`, Mismatch verweigert definiert mit deutscher Meldung.
- `data/raw/` ist versionierter Primärbestand, nie Lesequelle der App. `SOCCERDATA_DIR` und alle Downloader-Caches zeigen dorthin. Beispiel-Snapshot ist ein regulärer Voll-Build ohne Lizenz-Filter, markiert per `example.json` (gleicher einziger Schreiber). Repo-Kopie unter `seed/`, bei leerem `DATA_DIR` ruft das Start-Script den Pipeline-CLI-Import, Gate ist der Schema- und Manifest-Check statt eines DQ-Laufs.
- Kanonische IDs sind Transfermarkt-IDs (player_id, club_id, game_id), stabil über Rebuilds, URL-tauglich. Wettbewerbe über kuratierte Codes, Saisons als Startjahr-Integer.
- Nutzer-Store `data/app.db` (SQLite): einziger Schreiber ist die API, Schema samt Migrationskette in `core`, nur die API migriert. Prüf-Queue-Entscheidungen append-only mit rebuild-stabilem Schlüssel (Quelle, Quell-Entitäts-ID) und Audit-Trail, jüngste Entscheidung gewinnt. Die Pipeline liest den Store read-only als einzigen Rückkanal, Entscheidungen überstimmen Mapping-Ressourcen und Fuzzy. Queue und Report rendern als Overlay aus Snapshot plus Nutzer-Store.
- Jobs: detachte Subprozesse mit `data/jobs/<id>/status.json` (festes Zustands-Enum, Phase, Fortschritt, PID, Heartbeat, atomar geschrieben) plus Klartext-Log. API liest nur, liefert per Kurz-Polling `GET /jobs/{id}` (kein WebSocket/SSE/Queue), re-discovert nach Neustart, markiert Jobs ohne Heartbeat als verwaist/fehlgeschlagen. Abbruch kooperativ per Cancel-Datei, DQ-Gate ist Point of no Return, Single-Flight per OS-Lockfile.
- API-Vertrag: OpenAPI als Quelle, Pydantic-Modelle je Response, committeter Schema-Export, ein Befehl regeneriert Schema und TypeScript-Typen, Web-Build bricht bei Drift. Absenz zweistufig (`data` oder `absence` mit Enum not_covered/below_threshold/source_failed/no_prediction plus deutschem Erklärtext), `null` heißt unbekannt, nie 0. Jede Response trägt `meta` mit snapshot_id und Datenstand. Fehler als RFC-9457 problem+json. Fachliche Texte deutsch aus dem Backend.
- Frontend-Datenfluss: nur TanStack-Query-Hooks gegen generierte Typen, Server Components als statische Shells, `/api/*`-Rewrite auf FastAPI (ein Origin, kein CORS), globale Query-Invalidierung bei snapshot_id-Wechsel. Keine Laufzeit-Requests außer `/api/*`, alle Assets gebündelt (offline-fähig).
- Alle justierbaren Schwellen (DQ-Schwellen und Schweregrade, Fuzzy-Schwellen, Coverage-Stufen-Grenzen) genau einmal in `configs/domain.yaml`, fließen als `meta.parameters` in Snapshot und API. Kein Hardcoding. soccerdata-Configs und Request-Budgets versioniert in `configs/`.
- Konventionen: DB englisch snake_case, API-Pfade englisch kebab-case, Web-Routen deutsch, TS camelCase. UTC ISO-8601, Ingest-Werte außerhalb der Quell-Coverage werden NULL, nie 0. pytest je Python-Member. Reports (Coverage, Mapping, DQ) sind strukturierte Snapshot-Tabellen, gerendert als reguläre App-Views, nie statisches HTML oder Notebooks.

## UX & Interaction Patterns

- Design-Token genau einmal als Tailwind-4-`@theme`-Block, shadcn-Variablen gemappt. Dark ist Default per Inline-Script vor dem ersten Paint, Light vollwertig, Umschaltung über `data-theme` am html, keine Theme-spezifischen Komponenten-Selektoren. Inter Variable via next/font/local, kein CDN.
- App-Shell: persistente Sidebar (216px, Rail-Modus 52px mit Tooltips auch bei Tastatur-Fokus) mit 7 Bereichen, unten Datenstand-Chip (verlinkt in den Daten-Bereich) und Theme-Toggle. Topbar 46px mit globaler Suche (Strg K Command-Palette, Esc mit Fokus-Rückkehr). Bereiche ohne Inhalt und die Palette ohne Suchindex zeigen erklärende Leerzustände statt 404 oder leerer Fläche.
- Accessibility-Floor (WCAG AA): Skip-Link, Landmarks, `lang="de"`, deutsche aria-labels für Icon-only-Controls, Dokumenttitel-Schema "{Entität} · {Bereich} · SquadVector" je Routenwechsel, Fokus-Ring 2px accent mit 2px Offset, vollständige Tastatur-Bedienbarkeit. aria-live für Refresh-Phasen, Prüf-Queue-Saves und Abschlüsse.
- Responsive: ≥ ~1280px volle Sidebar plus rechte Seitenspalte (316px), ~1024 bis 1279px Rail-Modus, < ~1024px einspaltig. Breite Inhalte scrollen horizontal nur im eigenen Container, nie die Seite. Touch-Ziele ≥ 24px unter 1024px, Zoom 200 % gibt Sticky-Höhe frei.
- Motion: nur Hover-/Fokus-Transitions 120 bis 160ms, `prefers-reduced-motion` schaltet alles ab.
- Datenlücken rendern als Gapbox (gestrichelte Border, zentrierte Erklärung), nie als Fehler, leere Fläche oder Nullwert. Ohne aktiven Snapshot zeigt der Datenstand-Chip "Kein Snapshot aktiv", die API antwortet definiert statt 500, das Web zeigt eine Handlungsanleitung zum Build.
- Daten-Bereich-Surfaces: Coverage-Matrix dreistufig (voll/teilweise/fehlt), Prüf-Queue mit Quellenwerten nebeneinander ("weicht ab"-Wortlabel, gestricheltes Tag für nicht abgedeckte Quellen, Aktionen wirken sofort mit Vermerk "greift ab nächstem Build"), Refresh-Ansicht mit Fortschritt, Status, Protokoll und Einzel-Retry je Quelle. Microcopy deutsch in nüchterner Scout-Sprache, keine Ausrufezeichen oder Emojis.

## Cross-Story Dependencies

- Story 1.1 trägt Setup und Vertragskette, 1.2 die Shell: alle weiteren Stories bauen darauf auf. 1.3 (Inventur) liefert den Roh-Bestand für den Snapshot-Build in 1.4, 1.5 (DQ-Gate) hängt sich in diesen Build ein, 1.6 (Mapping) läuft im Build und braucht Nutzer-Store plus Daten-Bereich-Views.
- Die Job-Infrastruktur entsteht bewusst erst in Story 1.7 mit ihrem ersten Consumer (Refresh), nicht vorab.
- Nach außen: der Quellen-Registry-Vertrag aus 1.7 ist die Andockstelle späterer Epics (Erweiterung nach hinten, keine Vorwärts-Abhängigkeit). Die Inventur-Befunde binden die Feld- und Quellenauswahl aller Folge-Epics, insbesondere Heatmap-Endpoint (Epic 3) und Transfermarkt-game_id für kommende Spieltage (Epic 5). Die Seed-Import-Mechanik aus 1.4 nutzt Epic 9, der reale Beispiel-Snapshot als Test-Fixture entsteht erst in Epic 2. Job-Infrastruktur (1.7) und Nutzer-Store-Migrationskette (1.6) braucht Epic 8, den Refresh-Hook Epics 5 und 7.
