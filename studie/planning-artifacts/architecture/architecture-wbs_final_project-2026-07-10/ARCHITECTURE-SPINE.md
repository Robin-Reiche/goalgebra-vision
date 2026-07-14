---
name: SquadVector
type: architecture-spine
purpose: build-substrate
altitude: initiative
paradigm: 'Pipeline → Snapshot → Serving (batch-orientierte Drei-Stationen-Architektur)'
scope: 'SquadVector Gesamtsystem (Greenfield): Daten-Pipeline, ML, FastAPI-Serving, Next.js-Frontend, CV-Subsystem'
status: final
created: '2026-07-10'
updated: '2026-07-11'
binds: ['FR-1 bis FR-50', 'NFR-1 bis NFR-7']
sources:
  - studie/planning-artifacts/prds/prd-wbs_final_project-2026-07-10/
  - studie/planning-artifacts/briefs/brief-wbs_final_project-2026-07-10/
  - studie/planning-artifacts/ux-designs/ux-wbs_final_project-2026-07-10/
  - docs/daten-katalog.md
  - docs/datengrundlage-und-rechtslage.md
  - docs/datenquellen-recherche.md
companions: []
---

# Architecture Spine — SquadVector

## Design Paradigm

**Pipeline → Snapshot → Serving.** Drei Stationen mit strikter Abhängigkeitsrichtung. Die Pipeline (Batch, CLI) baut versionierte read-only Snapshots. Die API serviert den aktiven Snapshot und besitzt den einzigen mutablen Store. Das Frontend spricht nur mit der API.

```mermaid
graph LR
  WEB["web: Next.js 16 SPA"] -->|"/api/* Rewrite"| API["api: FastAPI"]
  API -->|"read-only"| SNAP[("data/snapshots/ DuckDB je Version + Manifest")]
  API -->|"einziger Schreiber"| USER[("data/app.db Nutzer-Store SQLite")]
  API -.->|"startet detachten Subprozess"| PIPE["pipeline: CLI build / refresh / cv"]
  PIPE -->|"baut versioniert, DQ-Gate"| SNAP
  PIPE -->|"liest read-only (Rückkanal)"| USER
  PIPE -->|"cacht"| RAW[("data/raw/ Quell-Caches")]
  SRC["externe Quellen"] --> PIPE
  PIPE -.->|"data/jobs/<id>/status.json"| API
```

Code-Abhängigkeiten (uv-Workspace):

```mermaid
graph LR
  api --> core
  pipeline --> core
  web -->|"nur generierter OpenAPI-Vertrag"| api
```

## Invariants & Rules

### AD-1 — Pipeline → Snapshot → Serving

- **Binds:** all
- **Prevents:** Scraper oder Trainings-Code im Serving-Prozess, doppelte Wahrheit über das Datenmodell, Lesen an der API vorbei
- **Rule:** Die Pipeline (Ingest, ID-Mapping, Feature Engineering, Training, Precompute) ist eigenständiger CLI-Code und baut versionierte read-only Snapshots. FastAPI liest ausschließlich den aktiven Snapshot plus Nutzer-Store und importiert keinen Pipeline-Code in den Request-Pfad. Das Frontend liest und schreibt ausschließlich über die API. Kein On-Demand-Scraping in Requests (NFR-2).

### AD-2 — Snapshot-Artefakt und atomarer Wechsel

- **Binds:** FR-2, FR-44 bis FR-49, NFR-1, NFR-4
- **Prevents:** inkompatible Snapshot-Layouts, doppelte Update-Semantik, halb aktualisierte Lesestände
- **Rule:** Eine Snapshot-Version ist ein Verzeichnis `data/snapshots/<laufnr>_<datum>/` mit genau einer DuckDB-Datei `squadvector.duckdb`, einem `models/`-Ordner (serialisierte Modell-Artefakte, unveränderlich solange ein Manifest sie referenziert) plus `manifest.json` (Stichtag je Quelle, DQ-Ergebnisse, Coverage, Schema-Version, Modell-Artefakt-Referenzen). Das Manifest trägt zusätzlich einen globalen Snapshot-Stichtag (UTC) als Pflichtfeld, die einzige Uhr für "kommende Partie" und die Freeze-Grenze (AD-5), die Stichtage je Quelle sind reiner Datenstands-Ausweis. `active.json` zeigt auf die aktive Version und hat genau einen Schreiber: Builds laufen in Staging (`data/snapshots/.staging/`, für die API unsichtbar, verwaiste Staging-Verzeichnisse räumt der nächste Build-Start weg), die Pipeline-CLI aktiviert selbst als letzten Build-Schritt nach bestandenem DQ-Gate (FR-48), atomar per write-temp-then-rename. Ein kritischer DQ-Befund heißt: Snapshot existiert, wird nie aktiv. Ein beiliegender Snapshot (Repo-Kopie unter `seed/`) wird per Pipeline-CLI-Import übernommen und aktiviert, Gate ist dort der Schema- und Manifest-Check statt eines DQ-Laufs, die Pipeline bleibt der einzige Pointer-Schreiber, das Start-Script ruft den Import bei leerem `DATA_DIR` (FR-49). Die API schreibt den Pointer nie, sie erkennt den Wechsel und bedient jeden Request vollständig aus genau einer Snapshot-Version (Handle beim Request-Start gebunden). Schema-Kontrakt: `core` besitzt die Konstante der unterstützten Schema-Version, die Pipeline schreibt sie ins Manifest, Aktivierung wie API-Öffnen verweigern bei Mismatch mit definiertem Fehlerzustand, ein Schema-Bump erzwingt einen neuen Beispiel-Snapshot. Aufräumen: die letzten N Versionen bleiben liegen, aktive und Beispiel-Snapshot sind nie löschbar, Löschen tut nur die Pipeline beim Build-Start. `example.json` markiert die Beispiel-Snapshot-Version analog `active.json` (gleicher einziger Schreiber Pipeline-CLI) und gibt Löschschutz, Repo-Kopie und Test-Fixture ein eindeutiges Ziel. `data/raw/` ist Pipeline-intern, nie Lesequelle der App und versionierter Primärbestand statt disposablem Cache: eingefrorene Quell-Stände (Kaggle-Version, reep-Datenstand) werden im Manifest referenziert. Der News-Bestand darin ist append-only und dedupliziert (nur Headline, Teaser, Quelle, Zeitstempel, Link, nie Volltexte), nicht wiederbeschaffbar, kein Aufräum- oder Rebuild-Schritt darf ihn löschen, Snapshot-Builds lesen `stats.news` immer aus diesem kumulativen Bestand. Der Beispiel-Snapshot (FR-49) ist ein regulärer Voll-Build ohne Lizenz-Filter: das Repo ist privat, er enthält alle genutzten Quellen inklusive der gescrapten Bestände, Manifest, DQ und Coverage entstehen aus dem tatsächlich enthaltenen Bestand. Ein Quellen-Filter-Profil (nur weitergabefähige Quellen, Konvention Attribution & Redistribution) bleibt als Build-Fähigkeit definiert und erzeugt dann ebenfalls einen regulären Build, keine nachträglich gefilterte Kopie, sein Einsatz ist deferred bis zu einer Public- oder Weitergabe-Entscheidung. Schema-Namensräume in der Snapshot-DB: `core` (Stammdaten, Register), `stats` (Quelldaten mit Herkunft), `ml` (vorberechnete Artefakte), `meta` (Coverage, DQ, Parameter, Mapping-Audit).

### AD-3 — Kanonische IDs: Transfermarkt-Anker

- **Binds:** all (jede Entitäts-Referenz in Pipeline, Snapshot, API, URLs, Nutzer-Store)
- **Prevents:** inkompatible Schlüsselwelten zwischen Pipeline, ML, API und Frontend-Routing, brechende Referenzen bei Snapshot-Wechseln
- **Rule:** Kanonische Schlüssel sind die Transfermarkt-IDs: Spieler `player_id`, Teams `club_id`, Spiele `game_id`, stabil über Rebuilds, verwendbar in URLs. Jede andere Quelle mappt per reep/Fuzzy darauf (Mapping-Tabellen in `core` mit Match-Status auto/review/manual/unmatched). Unmappbare Quell-Zeilen bleiben unmatched und hängen an keiner Entität. Zwei Ausnahmen: Wettbewerbe laufen über einen eigenen kuratierten Code-Satz (`DE-BL1`, `EN-PL`, ...) mit versionierter Quell-Mapping-Config, Saisons kanonisch als Startjahr-Integer (2025 für 2025/26), Anzeige-Label abgeleitet. CV-Tracks bleiben anonym ohne Spieler-ID.

### AD-4 — State-Grenze: read-only Snapshot, ein Nutzer-Store

- **Binds:** FR-32, FR-35, FR-40 bis FR-43, FR-46
- **Prevents:** doppelte State-Führung (localStorage vs. Backend), verlorene Mapping-Entscheidungen, Frontend-eigene Statusableitungen
- **Rule:** Der Snapshot ist für die App unantastbar. Jede Mutation, die Neustarts überleben oder serverseitig wirken muss, ist eine Zeile im Nutzer-Store `data/app.db` (SQLite), den ausschließlich die API schreibt: Vereinsprofile, Kandidatenlisten, Prüf-Queue-Entscheidungen mit Audit-Trail, CV-Job-Metadaten und Korrekturen. Frontend-localStorage nur für reine Präsentation (Theme, Vergleichs-Tray). Referenzen auf Entitäten laufen über kanonische IDs (AD-3). Rückkanal: die Pipeline liest den Nutzer-Store read-only beim Build, Mapping-Entscheidungen überstimmen reep/Fuzzy. Das ist der einzige Datenfluss App → Pipeline. Prüf-Queue und Mapping-Report liest die API als Overlay aus Snapshot plus Nutzer-Store: entschiedene Fälle verschwinden sofort aus der Queue und stehen im Report als entschieden mit Vermerk "greift ab nächstem Build", die Snapshot-Daten selbst ändern sich erst beim Rebuild. CV-Großartefakte (Video, Rohtracks) liegen als Dateien unter `data/cv/<analyse-id>/`, Metadaten im Nutzer-Store. Das app.db-Schema samt Migrationskette lebt in `core`, nur die API migriert und legt die Datei beim Start an (Version im SQLite-Pragma `user_version`), die Pipeline öffnet strikt read-only über den core-Reader, bricht bei unbekannter Version mit Befund ab und behandelt eine fehlende oder leere app.db als definierten Zustand (leerer Rückkanal, kein Fehler). Den CV-Lebenszyklus besitzt die API: sie vergibt die analyse-id und schreibt die Metadaten-Zeile vor dem Job-Start, Löschen ist Zeile zuerst und Verzeichnis danach, verwaiste Verzeichnisse ohne Zeile darf ein Aufräum-Schritt entfernen, fehlende Dateien bei existierender Zeile rendern als typisierte Absenz, nie als 500er. Mapping-Entscheidungen sind append-only mit rebuild-stabilem Schlüssel (Quelle, Quell-Entitäts-ID) → kanonische ID oder rejected, nie snapshot-interne IDs. Je Schlüssel gewinnt die jüngste Entscheidung, ein Widerruf ist eine neue Entscheidung (zurück auf review/unmatched), abgeleitete ml-Artefakte heilen beim Rebuild, eingefrorene Prognose-Zeilen bleiben stehen. Nutzer-Store-Referenzen werden bei Snapshot-Wechseln nie gelöscht oder kaskadiert, fehlende Entitäten rendern als typisierte Absenz (AD-7), die Zeile bleibt erhalten.

### AD-5 — ML-Serving: Batch als Default, zwei On-Demand-Ausnahmen

- **Binds:** FR-1 bis FR-3, FR-9, FR-12 bis FR-16, FR-24 bis FR-31, FR-33 bis FR-36, NFR-6
- **Prevents:** inkonsistente Anzeigen derselben Vorhersage, Leakage im Backtest, Trainings-Code im Request-Pfad, Schlüsselkollisionen im Prognose-Ledger, uhrzeitbasierte Schein-Live-Status
- **Rule:** Alles, was nur von Snapshot-Daten abhängt, rechnet die Pipeline vor in `ml`-Tabellen (Ratings, Rollen, Similar-Top-50, Perzentile je enumeriertem Pool, 1X2, Aufstellungs-Prognosen, Spieler-Forecasts (FR-36), Momentum). Genau zwei On-Demand-Ausnahmen, weil Nutzer-Input in der Rechnung steckt: (1) Fit-Score (FR-33) und Transfererfolgs-Prognose (FR-34) gegen Vereinsprofile (Rechnungen mit Nutzer-Profil-Input, die FR-34-Prognose existiert nur on demand, ihr Güte-Report auf Held-out-Jahrgängen bleibt Batch, AD-12), (2) CV-Re-Aggregation aus Rohtracks. Die Kandidatenliste (FR-35) ist keine dritte Ausnahme und kein Modell: eine manuell kuratierte Nutzer-Store-Liste (AD-4), Default-Reihenfolge ist der Aufnahme-Zeitpunkt, ohne Score-Sortierung und ohne systemgeneriertes Ranking. Die Filter nach den Profil-Eingaben (Positionsbedarf, Budget) sind optionale Query-Parameter der API (Default ist die volle Liste, gefiltert wird nur in der API), ein NULL-Feld fällt nie stumm aus der Treffermenge, der Eintrag bleibt mit typisierter Feld-Absenz enthalten (AD-7). Momentum wird primär aus eigener Event-Berechnung vorgerechnet, Quell-Momentum ist nur Fallback: die Wahl fällt ausschließlich im Build, die ml-Zeile trägt die Herkunft, das Frontend zeigt nur an. Auch der Suchindex (diakritik-normalisierte Suchtabelle) ist ein Snapshot-Build-Artefakt, kein API-Laufzeit-Zustand. Alle Pre-Match-Prognosen (1X2, Aufstellungs-Prognose, Spieler-Forecast) leben in einem kumulativen, append-only Prognose-Ledger unter `data/predictions/`, den nur der Build-Freeze-Schritt der Pipeline schreibt und kein Rebuild je löscht, mit einem eigenen Namespace je Prognose-Typ: `data/predictions/1x2/` und `data/predictions/lineup/` geschlüsselt (game_id, model_version, snapshot_id), `data/predictions/player/` (Spieler-Forecasts, FR-36) geschlüsselt (game_id, player_id, model_version, snapshot_id), jeweils vor Anpfiff geschrieben, nach Anpfiff nie verändert. Leser lesen je Namespace, nie rekursiv über den Ledger-Root. Die Prognose-Tabellen im Snapshot-`ml` sind read-only-Projektionen daraus. Die kanonische Zeile gilt je Prognose-Typ und Schlüssel (je Spiel für 1X2 und Aufstellung, je Spiel-Spieler-Paar für den Spieler-Forecast) und ist die jüngste mit Stichtag vor realem Anpfiff (bei Spielverlegung entscheidet der reale Anpfiff), als vorberechnete Sicht, die Badge, Panel, Tabelle und Backtest identisch lesen. "Kommende Partie" heißt Anpfiff nach dem globalen Snapshot-Stichtag (AD-2). Auch der Spielstatus ist eine Snapshot-Ableitung, kein Uhrzeit-Produkt: die Pipeline rechnet je Spiel ein core-definiertes Status-Enum (anstehend/live/beendet) samt Spielminute gegen den ingestierten Datenstand vor, datenstand-first mit Fallback: beendet, wenn ein Endstand vorliegt (finales Resultat laut Quelle, inklusive Verlängerung und Elfmeterschießen), live nur, wenn In-Spiel-Daten ingestiert sind (Zwischenstand, Events oder Spielminute) und kein End- oder Sonderstatus vorliegt, sonst anstehend, auch wenn der Anpfiff vor dem Stichtag liegt (FR-2: ohne aktuellen Refresh nie fälschlich live). Die geplante Anstoßzeit allein heißt nie begonnen. Sonderausgänge laut Quell-Status (Abbruch, Annullierung, Verlegung) sind nie live, ihr Mapping auf das Enum besitzt `core`. Die Spielminute folgt der Minuten-Tupel-Konvention (Zeit & Zahlen). Status-anstehend (datenstand-basiert) und "kommende Partie" (stichtag-basiert, Freeze- und Prognose-Scope) fallen an dieser Kante bewusst auseinander. Die API serviert das Status-Feld unverändert, das Frontend leitet nie Status oder Spielminute aus Anstoßzeit und Systemuhr ab. Die Treffer-Ableitung (prognostiziert vs. real) rechnet die Pipeline, nie das Frontend. Training lebt nur in der Pipeline, die API lädt ausschließlich serialisierte, im Manifest referenzierte Artefakte für die zwei Ausnahmen.

### AD-6 — Job-Modell: detachte Subprozesse, Datei-Status

- **Binds:** FR-40 bis FR-43, FR-47, NFR-2, NFR-3
- **Prevents:** Pipeline-Import im Serving-Prozess, inkompatible Job-Statusmodelle, Queue-Infrastruktur ohne Bedarf
- **Rule:** Refresh- und CV-Läufe sind detachte Subprozesse der Pipeline-CLIs (auch manuell aufrufbar). Je Job ein Verzeichnis `data/jobs/<id>/` mit `status.json` (core-definiertes Modell mit festem Zustands-Enum queued/running/succeeded/failed/cancelled, Phase, Fortschritt je Quelle/Phase, PID, Heartbeat-Timestamp, atomar geschrieben via Temp-Datei plus rename) und Klartext-Log. Der Status-Kanal gehört exklusiv dem Job-Prozess (seine Arbeits-Schreibrechte regelt die Konvention Daten-Ownership), die API liest nur, re-discovert Jobs nach Neustart und markiert verwaiste Jobs (PID tot, Heartbeat alt) als fehlgeschlagen. Fortschrittskanal: Kurz-Polling `GET /jobs/{id}` nur während aktiver Läufe (Auslegung: das UX-Polling-Verbot betrifft Live-Spielstände, nicht Job-Fortschritt). Kein WebSocket, kein SSE, keine Task-Queue. Abbruch kooperativ per Cancel-Marke (Datei `data/jobs/<id>/cancel`, geschrieben von der API, gepollt an Phasengrenzen), Quell-Bestand bleibt erhalten, Staging-Snapshot wird verworfen. Nach bestandenem DQ-Gate ist Cancel wirkungslos, das Gate ist der Point of no Return (Endzustand succeeded). Job-Verzeichnisse: die letzten N bleiben, Aufräumen nur per explizitem CLI-Befehl. Single-Flight: höchstens ein Pipeline-Job gleichzeitig, CV seriell, durchgesetzt über ein OS-Lockfile (`data/jobs/.lock`), das API-Trigger und manuelle CLI-Läufe gleichermaßen nehmen. Der CV-Eignungs-Check (Kamerawinkel, FR-40) läuft als eigener kurzer Pre-Flight-Job und endet mit Befund, der Voll-Lauf startet erst nach Nutzer-Bestätigung als neuer Job (kein Wartezustand im Job, keine zweite Kanal-Mechanik). Die refresh-CLI ist je Quelle parametrisierbar (Einzel-Retry einer Quelle), der Snapshot-Build konsumiert immer den Gesamt-Bestand aus `data/raw/`. Nach Job-Ende schreibt die API nur Nutzer-Store-Einträge (CV-Ergebnisse) und liest den Snapshot-Pointer neu ein, den Pointer setzt allein die Pipeline (AD-2).

### AD-7 — API-Contract: OpenAPI-Codegen und typisierte Absenz

- **Binds:** all (jeder Endpoint), speziell FR-1, FR-7, FR-10, FR-18, FR-20 bis FR-22, FR-29, FR-34, NFR-3, NFR-5
- **Prevents:** 0-vs-fehlt-Verwechslung, Frontend-Heuristiken über Lücken, handgepflegte doppelte Typdefinitionen
- **Rule:** OpenAPI ist die Vertragsquelle. Pydantic-Modelle definieren jede Response, das OpenAPI-Dokument wird statisch aus dem FastAPI-App-Objekt exportiert (ohne laufenden Server), liegt committed im Repo, ein Befehl regeneriert Schema und TypeScript-Typen zusammen, der Web-Build bricht bei Drift. Absenz zweistufig: auf Panel-Ebene liefert jede abwesenheitsfähige Ressource entweder `data` oder ein `absence`-Objekt mit festem Enum (`not_covered`, `below_threshold`, `source_failed`, `no_prediction`) plus deutschem Erklärtext. Auf Feld-Ebene heißt `null` immer "unbekannt", nie 0. Mehrwertige Domänenfelder sind explizite Unions (Ablöse: `amount | free | unknown`). Entitätsgrenze: das `core`-Register führt jede jemals ingestierte Entität dauerhaft, eine ID im Register liefert 200 mit Absenz je Panel, eine ID außerhalb liefert 404 problem+json. Jede Response trägt `meta` mit `snapshot_id` und Datenstand je beteiligter Quelle. Charts liefern Rohreihen plus Datenbasis-Angabe, nie gerenderte Bilder. Konfidenz ist reguläres Schema-Feld, wo die UX sie zeigt. Fachliche Texte (Rollen-Namen, Begründungen, Absenz-Erklärungen) kommen deutsch aus dem Backend, Zahlen- und Datumsformatierung macht ausschließlich das Frontend.

### AD-8 — Frontend-Datenfluss: Client-first, eine Chart-Schicht, eine Token-Quelle

- **Binds:** alle Web-Surfaces, DESIGN.md/EXPERIENCE.md
- **Prevents:** gemischte Fetch-Welten (RSC vs. Client), zwei Chart-Stacks im Bundle, driftende Token-Kopien, Falsch-Theme-Flash
- **Rule:** Alle Daten fließen ausschließlich über TanStack-Query-Hooks gegen die generierten API-Typen. Server Components sind statische Layout-Shells ohne Datenfetching. Next rewritet `/api/*` auf FastAPI, ein Origin, kein CORS. Query-Key-Taxonomie: Snapshot-Ressourcen keyen (snapshot_id, ...), Nutzer-Store-Ressourcen keyen ohne snapshot_id und invalidieren per Mutation, Hybrid-Ressourcen (Fit-Score, Kandidatenliste) keyen (snapshot_id, Profil-Änderungsstand) und invalidieren zusätzlich per Mutation ihrer Nutzer-Store-Anteile (Profil-Edit, Kandidat aufnehmen oder entfernen). Der Query-Client vergleicht `meta.snapshot_id` jeder Response mit der zuletzt gesehenen und invalidiert global bei Abweichung, damit wirken auch CLI-getriggerte Snapshot-Wechsel. Chart-Schicht: Radar, Linien und Balken über Recharts, Heatmaps und Pitch-Renders über D3-Scales plus Canvas. Feature-Code importiert nie recharts oder d3 direkt, nur die eigenen Chart-Komponenten, die Token-Theming (beide Themes), Tastatur-Tooltips, aria-label plus Datentabelle und Lücken-als-Unterbrechung zentral erzwingen. Die DESIGN.md-Token leben genau einmal als `@theme`-Block der globalen CSS (Tailwind 4), shadcn-Variablen mappen darauf, Theme-Umschaltung via `data-theme` am `html`, Dark-Default per Inline-Script vor dem ersten Paint. Das Frontend macht zur Laufzeit keine Requests außer `/api/*`: alle Assets (Inter Variable via next/font/local, Icons, Skripte) sind im Repo gebündelt, kein CDN, kein Font-Host (Offline-Vollbetrieb, UJ-1).

### AD-9 — Geteilte Taxonomien und Schwellen: eine Quelle

- **Binds:** FR-10, FR-24 bis FR-31, FR-46, alle ML-Features und deren UI-Kennzeichnungen
- **Prevents:** UI kennzeichnet mit anderen Grenzen als das Modell rechnet, vier Features mit vier Peer-Gruppen-Definitionen
- **Rule:** Die 8 Positionsgruppen (PRD-Glossar) sind ein kanonisches Enum, definiert genau einmal in `configs/domain.yaml`. Jede Quell-Positionscodierung mappt in der Pipeline darauf, das Enum landet als `core`-Tabelle im Snapshot und als OpenAPI-Enum. Alle justierbaren fachlichen Schwellen (Match-Rating 20 Min, Saison/Rolle 450 Min, Fuzzy-Schwellen 0,80/0,92, 1X2-Rundung, Konfidenz-Schwellen) leben genau einmal in `configs/domain.yaml`, fließen als `meta.parameters` in den Snapshot und via API ans Frontend. Kein Hardcoding in Modell oder UI. Pool-Definitionen (Liga × Saison × Positionsgruppe) sind dieselbe Quelle für Rating, Rollen, Similar und Radar. Auch die Spielstil-Dimensionen des Vereinsprofils sind eine geteilte Taxonomie in `configs/domain.yaml`, die Profilformular, Auto-Vorschlag und Fit-Modell identisch nutzen (konkrete Dimensions-Liste deferred). Zur Laufzeit gilt für alle Rechnungen und Kennzeichnungen ausschließlich `meta.parameters` des aktiven Snapshots, die Live-Config liest nur die Pipeline beim Build.

### AD-10 — Kanonisches Pitch-Koordinatensystem

- **Binds:** FR-8, FR-21, FR-40 bis FR-43, Heatmaps, Shotmaps, 2D-Replay
- **Prevents:** Daten-Layer und Visualisierungs-Layer rendern geometrisch inkompatibel
- **Rule:** Alle Event- und Track-Koordinaten im Snapshot sind kanonisch 105 × 68 Meter, Ursprung unten links, gespeichert match-absolut in einem Frame: der Seitenwechsel wird beim Ingest aufgelöst, die Angriffsrichtung je Team und Periode ist ein eigenes Feld. Team-perspektivische Normalisierung (Angriff immer nach rechts) ist reine Ableitung im Precompute oder in der Chart-Schicht. Quell-Konvertierung (Opta 0-100, StatsBomb 120 × 80 Yards, Understat 0-1, Sofascore-Raster) passiert ausschließlich beim Pipeline-Ingest. Die CV-Homographie liefert denselben absoluten Frame.

### AD-11 — Feature-Lineage und Signal-Isolation

- **Binds:** FR-28 bis FR-31, FR-33, FR-36 bis FR-38
- **Prevents:** unbeweisbare News-Isolation, quellengemischte xG-Widersprüche im UI
- **Rule:** Modell-Feature-Erzeugung liest nur aus definierten Feature-Views der Pipeline. News-Daten sind dort nicht referenzierbar, einzige dokumentierte Ausnahme: Verletzungs- und Sperren-Tags als ausgewiesenes Feature der Aufstellungs-Prognose (FR-9/FR-38). Jede `stats`-Zeile trägt eine Herkunfts-Spalte, jedes `ml`-Artefakt trägt `model_version` plus Feature-Set-Referenz. xG-Werte verschiedener Quellen werden nie innerhalb eines Features gemischt, die xG-Quelle je Feature wird im Produkt ausgewiesen. Jedes Modell-Artefakt, auch extern übernommene Gewichte (CV), referenziert im Manifest seine Trainingsdaten-Quellen samt Lizenz.

### AD-12 — Reports sind Daten

- **Binds:** FR-15, FR-30, FR-44, FR-46, FR-48, NFR-5
- **Prevents:** Trainings-Strang liefert Notebooks, App-Strang erwartet strukturierte Daten
- **Rule:** Modell-, Coverage-, Mapping- und DQ-Reports sind strukturierte Snapshot-Tabellen (`meta`/`ml`) und werden als reguläre App-Views über die API gerendert. Keine statischen HTML- oder Notebook-Artefakte als Produkt-UI. Trainings-Läufe dürfen zusätzlich Entwickler-Artefakte schreiben, die App liest nur Tabellen.

## Consistency Conventions

| Concern | Convention |
| --- | --- |
| Naming | DB-Tabellen und -Spalten englisch snake_case in den Schemas `core` / `stats` / `ml` / `meta` (AD-2). API-Pfade englisch kebab-case (`/api/players/{player_id}`). Web-Routen deutsch gemäß UX-IA (`/spieler/{player_id}`). Generierte TS-Typen camelCase. |
| IDs & Codes | Entitäts-IDs sind Transfermarkt-Integer (AD-3). Wettbewerbe über kuratierte Codes, Saisons als Startjahr-Integer. |
| Zeit & Zahlen | Speicherung und API in UTC ISO-8601, Anstoßzeit mit Zeitzonen-Feld. Produkt-Zeitzone ist Europe/Berlin: Tages-Bucketing (Spielübersicht FR-1) passiert genau einmal in der API auf dieser Basis, das Frontend zieht nie eigene Tagesgrenzen. Event-Minute als Tupel (Periode, Minute, Zusatzminute), nie Integer-Minute allein (45+2, FR-6). API liefert Rohzahlen, deutsche Formatierung (Komma-Dezimale) nur im Frontend. |
| Fehler & Lücken | HTTP-Fehler als RFC-9457 problem+json. Datenlücken sind nie Fehler, sondern typisierte Absenz (AD-7). `null` heißt unbekannt, nie 0. Beim Ingest wird jeder Metrik-Wert außerhalb der ausgewiesenen Quell-Coverage (Coverage-Matrix) zu NULL, nie zu 0, damit Schein-Nullen keine Perzentil-Pools und Ratings vergiften. |
| State & Mutation | Mutationen nur über die API in `data/app.db` (AD-4). Keine Auth in v1, keine Secrets. Fachliche Config in `configs/domain.yaml`, technische in `.env`. |
| Daten-Ownership | Je `data/`-Teilbaum genau ein Schreiber: `snapshots/` und `active.json` die Pipeline (Aktivierung nur im activate-Schritt), `raw/` nur Refresh/Ingest, `predictions/` nur der Build-Freeze-Schritt, `cv/<analyse-id>/` nur der jeweilige CV-Job, `jobs/<id>/` nur der jeweilige Job-Prozess, `app.db` nur die API. `data/` liegt via `DATA_DIR` (.env) auf ext4 im WSL-Home, nie auf /mnt/c (9p-Dateisystem, SQLite-Locking, NFR-6). Im Repo liegen unter `seed/` versionierte Kopien des Beispiel-Snapshots (Voll-Build, AD-2) und des Prognose-Ledgers, der lebende Bestand bleibt in `DATA_DIR`, `raw/` und `cv/` kommen nie ins Repo (Größe, ständiges Wachstum). Die Seed-Kopien sind nie Build- oder Lese-Quelle zur Laufzeit, es gibt genau zwei Flüsse: Bootstrap `seed/` → leeres `DATA_DIR` per Pipeline-CLI-Import (AD-2), Sicherung `DATA_DIR` → `seed/predictions/` nach jedem Build-Freeze als append-only Merge (Union je Namespace und Schlüssel, nie Überschreiben, Schreiber ist der Freeze-Schritt, committet wird nur manuell). Die nicht wiederbeschaffbaren Bestände (News-Archiv in `raw/`, `predictions/`) gehören in jeden Backup- oder Export-Pfad, `predictions/` ist über die Seed-Kopie gesichert, das News-Archiv braucht einen eigenen Backup-Pfad. |
| Suche | Diakritik-Normalisierung (Özil/Ozil) entsteht als Suchtabelle im Snapshot-Build (AD-5), die API fragt sie nur ab, nie Normalisierung im Frontend (FR-17). |
| Tests & Verifikation | pytest je Python-Member, die Repo-Kopie des Beispiel-Snapshots (`seed/`, read-only geöffnet) ist die kanonische Test-Fixture (das /mnt/c-Verbot betrifft den lebenden SQLite-Bestand, nicht read-only DuckDB-Fixtures), die OpenAPI-Typgenerierung läuft als Build-Schritt (Contract-Drift wird Compile-Fehler). Web-E2E-Ansatz deferred. |
| Charts | Nur über die gemeinsame Chart-Schicht (AD-8). Jeder Chart mit Datenbasis-Angabe und Datentabellen-Alternative. |
| Quell-Zugriff | Ingest arbeitet cache-first gegen `data/raw/`, pro Quelle strikt sequenziell mit genau einer Reader-Instanz, quellenseitige Rate-Limits sind bindende Untergrenze (FBref 7s-Delay, NFR-2), Refresh lädt nur Deltas. Request-Budgets für Graubereichs-Quellen (Sofascore, WhoScored) leben in `configs/`, jeder Lauf protokolliert den Verbrauch je Quelle in Job-Log und Manifest (NFR-7). Einzige Ausnahme vom Tagesbudget sind dokumentierte einmalige Backfill-Läufe je Quelle und Fenster-Stufe (jede Stufe genau einmal, Stufen in `configs/domain.yaml`) mit eigenem, ebenfalls dort hinterlegtem Backfill-Budget: resume-fähig aus dem Cache, bei 403 oder 429 stoppt die betroffene Quellen-Phase sofort statt still zu überspringen, danach gilt wieder das Tagesbudget (NFR-7 in der neuen Fassung). |
| Attribution & Redistribution | StatsBomb-Nennung auf jeder Visualisierung mit StatsBomb-Daten, Quellenangabe je Panel, Wettberatungs-Disclaimer an jeder Empfehlung (NFR-7, FR-13). Das Repo ist privat, der Beispiel-Snapshot darin ist ein ungefilterter Voll-Build (AD-2). Erst bei Public-Stellung oder Weitergabe greift die Lizenz-Grenze: dann ohne Datenbestand oder über das Quellen-Filter-Profil mit nur weitergabefähigen Quellen (CC0: transfermarkt-datasets, reep. StatsBomb nur im Rahmen der Open-Data-Lizenz mit Attribution, Re-Hosting-Grenze siehe daten-katalog.md), nie gescrapte Sofascore-, WhoScored- oder FBref-Rohbestände. Public-Stellung schließt die Git-Historie ein: einmal committete Voll-Builds bleiben ohne History-Rewrite enthalten. |
| Reproduzierbarkeit | Feste Seeds und temporale Train/Test-Splits in jedem Trainings-Lauf (NFR-4). soccerdata-Configs (`league_dict.json`, `teamname_replacements.json`) und einmalig kuratierte Anreicherungen (Stadion-Geocodes für den Wetter-Join) versioniert in `configs/`, nicht nur im Home-Verzeichnis. `SOCCERDATA_DIR` und alle Downloader-Caches zeigen auf `data/raw/`, keine Quell-Caches im Home-Verzeichnis. |

## Stack

Web-verifiziert am 2026-07-10. Der Code besitzt diese Liste, sobald er existiert.

| Name | Version |
| --- | --- |
| Python | 3.11 (bestehendes venv, soccerdata-Constraints) [ADOPTED] |
| uv | 0.11.x (Workspace: core, pipeline, api) |
| FastAPI | 0.139.x |
| Pydantic | 2.13.x |
| Polars (primäres DataFrame-Tool) | 1.42.x |
| pandas (nur Interop-Ränder, Copy-on-Write beachten) | 3.0.x |
| DuckDB | 1.5.x (2.0 laut Release-Kalender Herbst 2026, nicht mitnehmen) |
| SQLite (Nutzer-Store via stdlib) | stdlib des venv (aktuell 3.50.4), nicht separat versionierbar |
| scikit-learn | 1.9.x |
| PyTorch (nur DL-Bausteine: Autoencoder, CV) | 2.12.x (2.13.0 vom 08.07.2026 bewusst zu frisch) |
| soccerdata | 1.9.0 als git-Install vom eigenen Fork Robin-Reiche/soccerdata, Commit 1da16a4 (Upstream b9143f3 plus body-Wrapper-Fallback für #940, eingereicht als PR #956) [ADOPTED] |
| Next.js | 16.2.x (Turbopack, App Router) |
| React | 19.2.x |
| TypeScript | 5.x (Next-16-Minimum 5.1) |
| Tailwind CSS | 4.3.x (CSS-first `@theme`) |
| shadcn/ui | CLI v4 (Tailwind 4, OKLCH) |
| TanStack Query | 5.101.x |
| TanStack Table (headless, nur sortierbare Datentabellen, Optik aus Token) | 8.x (v9 nur Beta, Stand 07/2026) |
| Recharts | 3.9.x |
| D3 (nur d3-scale/-interpolate für Heatmaps) | 7.9.0 |

## Structural Seed

```text
wbs_final_project/
  core/          # uv-Member: geteilte Schemas, Enums, Absenz-Codes, Config-Loader
  pipeline/      # uv-Member: Ingest, ID-Mapping, Features, Training, Snapshot-Build, CLIs (build, refresh, cv)
  api/           # uv-Member: FastAPI-Serving, Nutzer-Store, Job-Trigger
  web/           # Next.js 16 App: App Router, Tailwind 4, shadcn, Chart-Schicht, generierte API-Typen
  configs/       # domain.yaml, Wettbewerbs-Codes, Quell-Mappings, Stadion-Geocodes, Scraping-Budgets, soccerdata-Configs
  seed/          # Repo-Kopien: Beispiel-Snapshot (Voll-Build) und Prognose-Ledger-Sicherung, nie Laufzeit-Quelle (Konvention Daten-Ownership)
  data/          # via DATA_DIR auf ext4 im WSL-Home, Repo-Kopien liegen unter seed/
    snapshots/   #   <laufnr>_<datum>/squadvector.duckdb + manifest.json, active.json
    predictions/ #   kumulativer append-only Prognose-Ledger, Namespace je Prognose-Typ: 1x2/, lineup/, player/ (Primärbestand, AD-5)
    jobs/        #   <id>/status.json + Klartext-Log, .lock (Single-Flight)
    cv/          #   <analyse-id>/ Video, Rohtracks
    raw/         #   Quell-Primärbestand (soccerdata-Cache, Kaggle-Dump, StatsBomb-Klon, News-Archiv)
    app.db       #   Nutzer-Store (SQLite)
  docs/          # bestehende Daten-Docs, Modell-Doku
```

Betrieb und Umgebungen: rein lokal auf WSL2, kein Docker, kein Hosting. Zwei Dev-Prozesse (uvicorn :8000, `next dev` :3000) über ein Start-Script. Die Pipeline ist wegen Understat-Cloud-Block ohnehin an die lokale Maschine gebunden. Die self-hosted transfermarkt-api ist ein lokaler Zusatzdienst ausschließlich zur Scrape-Zeit der Pipeline (Marktwert und Bio für 2. Bundesliga und 3. Liga), nie im Serving-Pfad, Betriebsform deferred. Ein späterer Read-only-Hosting-Pfad bleibt strukturell offen, weil das Frontend nur die API kennt und die API ohne Nutzer-Store-Schreibzugriffe lauffähig ist. Quickstart (FR-49): Checkout, Beispiel-Snapshot liegt bei, Start-Script, unter 15 Minuten.

Kern-Entitäten (Namen und Beziehungen, Attribute besitzt der Code):

```mermaid
erDiagram
  PLAYER ||--o{ PLAYER_SOURCE_MAP : "hat Quell-IDs mit Match-Status"
  PLAYER ||--o{ PLAYER_SEASON : "hat"
  CLUB ||--o{ PLAYER_SEASON : "stellt"
  COMPETITION ||--o{ GAME : "enthaelt"
  GAME ||--o{ GAME_EVENT : "hat"
  GAME ||--o{ PREDICTION : "insert-only"
  PLAYER ||--o{ PREDICTION : "Spieler-Forecast"
  GAME ||--o{ MATCH_RATING : "hat"
  PLAYER_SEASON ||--o{ ROLE_ASSIGNMENT : "hat"
  PLAYER_SEASON ||--o{ SEASON_RATING : "hat"
  PLAYER ||--o{ MATCH_RATING : "hat"
  CLUB_PROFILE ||--o{ CANDIDATE_LIST : "Nutzer-Store"
  PLAYER ||--o{ CANDIDATE_LIST : "manuell aufgenommen"
```

## Capability → Architecture Map

| Capability | Lives in | Governed by |
| --- | --- | --- |
| Spielübersicht (FR-1 bis 4) | web + `api /games` | AD-5, AD-7 |
| Spieldetail / Match-Center (FR-5 bis 12) | web + `api /games/{id}` | AD-3, AD-5, AD-7, AD-10 |
| Spielvorhersage (FR-13 bis 16) | pipeline `ml.predictions` + web | AD-5 (insert-only), AD-11, AD-12 |
| Profil & Suche (FR-17 bis 23) | web + `api /players`, Suchtabelle aus dem Snapshot | AD-3, AD-5, AD-7, Konvention Suche |
| Rollen, Similar, Vergleich (FR-24 bis 27) | pipeline `ml` + web | AD-5, AD-9, AD-11 |
| SV-Rating (FR-28 bis 31) | pipeline `ml` + web | AD-5, AD-9, AD-11, AD-12 |
| Transfer-Fit (FR-32 bis 35) | api On-Demand (FR-33/34) + Nutzer-Store-Query (FR-35) | AD-4, AD-5 (Ausnahme 1 nur FR-33/34), AD-9 |
| Spieler-Forecast (FR-36) | pipeline `ml` | AD-5, AD-11 |
| News-Signal (FR-37 bis 39) | pipeline `stats.news` + web Panel | AD-11 (Isolation), AD-7 |
| CV-Videoanalyse (FR-40 bis 43) | pipeline CLI `cv` + `data/cv/` + api | AD-3 (anonym), AD-4, AD-5 (Ausnahme 2), AD-6, AD-10 |
| Datenfundament (FR-44 bis 48) | pipeline + `meta` + web Daten-Bereich | AD-2, AD-3, AD-4 (Rückkanal), AD-6, AD-12 |
| Showcase (FR-49, FR-50) | Repo-Root, Beispiel-Snapshot | AD-2, Structural Seed |

## Deferred

| Entscheidung | Warum sie warten kann, Wiedervorlage |
| --- | --- |
| Quellen- und Feldauswahl je Feature | Entschieden mit Epic 10 (2026-07-14): der Feld-Katalog aus Epic 10 schließt die Auswahl, die Inventur (FR-44) bleibt der Nachweis und nicht mehr der offene Entscheid. Ebenfalls mit Epic 10 entschieden ist die Referenz-Rating-Quelle: das Sofascore-Spielerrating aus dem lineups-Payload, physisch getrennt in `stats.player_match_rating_ref`, nie in Feature-Views referenzierbar. |
| xG-Quelle je Feature | Entschieden mit Epic 10 (2026-07-14): xG kommt aus der Sofascore-Shotmap, ein Wert je Schuss, kein Quellenmix. Die Invariante aus AD-11 (nie mischen, ausweisen) bleibt bindend. |
| Escape-Hatch für Entitäten ohne Transfermarkt-Präsenz | Wiedervorlage vorgezogen in die Inventur (FR-44): dort prüfen, ob Transfermarkt-game_ids für komplette kommende Spieltage rechtzeitig existieren (AD-5 braucht sie vor Anpfiff), sonst Surrogate-game_key mit späterem Transfermarkt-Merge vor der Vorhersage-Baustufe definieren. |
| Rollen-Taxonomie (deutsche Namen, Anzahl je Positionsgruppe) | Braucht Clustering-Ergebnisse. Wiedervorlage: Baustufe Rollen. |
| CV-Modell- und Tracker-Wahl samt Versionen | Eigene Baustufe (10), akademisch ist YOLO zulässig, ein kommerzieller Pfad bräuchte den Apache/MIT-Stack. Wiedervorlage: Baustufe CV. |
| Beispiel-Snapshot-Kuration (Teilmengen-Kriterien, Zielgröße) | Entsteht als Nebenprodukt von Bauschritt 2. "Voll" in AD-2 meint die Quellen (kein Lizenz-Filter), die Umfangs-Kuration der Repo-Kopie (Zeitraum, Ligen-Teilmenge, Zielgröße) bleibt davon unberührt offen. Wiedervorlage: erster Snapshot-Build. |
| Quellen-Filter-Profil für Public-Stellung oder Weitergabe | Repo ist privat, die Lizenz-Grenze (Konvention Attribution & Redistribution) greift erst bei Public-Stellung, Hosting oder Weitergabe, dann ggf. ganz ohne Datenbestand. Ob und wann Repo-Zugriff Dritter als Weitergabe zählt, entscheidet Robin. Wiedervorlage: Public-, Hosting- oder Weitergabe-Entscheidung. |
| Spielstil-Dimensionen des Vereinsprofils (konkrete Liste) | AD-9 bindet sie als geteilte Taxonomie, die Liste braucht die Modellphase (PRD §10 Frage 2). Wiedervorlage: Baustufe Transfer-Fit. |
| Betriebsform der self-hosted transfermarkt-api | Nur-Scrape-Zeit-Dienst ist gesetzt (Structural Seed), wie er läuft (Prozess vs. Container) nicht. Wiedervorlage: Baustufe 1 / Inventur. |
| Web-E2E-Test-Ansatz | Python-Testkonvention steht (Konvention Tests), der Web-Ansatz braucht die reale App. Wiedervorlage: Baustufe 1. |
| Ligen unterhalb der 3. Liga | Inventur-Entscheid laut PRD §10. Wiedervorlage: Inventur. |
| SPADL-Konvertierung (Zweit-venv) | Nur bei nachgewiesenem Bedarf (socceraction inkompatibel mit Projekt-venv). Wiedervorlage: falls VAEP-artige Features gebraucht werden. |
| Heatmap-Tiefenpfad (Fokus-Spieler-Auswahl, Dichte-Render-Details) | Gezielter Ausbaupfad laut FR-21. Wiedervorlage: Baustufe Heatmaps. |
| Read-only-Hosting | Explizit nur "nicht verbauen" (PRD §8.2), Structural Seed hält den Pfad offen. Wiedervorlage: Zeitpuffer am Projektende. |
