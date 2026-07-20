---
name: Goalgebra
type: architecture-spine
purpose: build-substrate
altitude: initiative
paradigm: 'Pipeline → Snapshot → Serving (batch-orientierte Drei-Stationen-Architektur)'
scope: 'Goalgebra Gesamtsystem: Forecast-first Plattform, verpflichtendes Goalgebra Vision, nachgelagertes Goalgebra Scout'
status: final
created: '2026-07-10'
updated: '2026-07-15'
binds: ['FR-1 bis FR-50', 'NFR-1 bis NFR-7']
sources:
  - studie/planning-artifacts/sprint-change-proposal-2026-07-15.md
  - studie/planning-artifacts/prds/prd-wbs_final_project-2026-07-10/
  - studie/planning-artifacts/briefs/brief-wbs_final_project-2026-07-10/
  - studie/planning-artifacts/ux-designs/ux-wbs_final_project-2026-07-10/
  - docs/daten-katalog.md
  - docs/datengrundlage-und-rechtslage.md
  - docs/datenquellen-recherche.md
companions: []
---

# Architecture Spine — Goalgebra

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
- **Rule:** Eine Snapshot-Version liegt unter `data/snapshots/<laufnr>_<datum>/` und enthält genau eine DuckDB-Datei `squadvector.duckdb`, `models/` und `manifest.json`. Der technische Datenbankname bleibt als Kompatibilitätsvertrag stabil. Das Manifest trägt Quellstichtage, globalen Snapshot-Stichtag UTC, DQ, Coverage, Schema-Version und Modellreferenzen. Builds entstehen API-unsichtbar in `.staging/`; ausschließlich die Pipeline aktiviert nach bestandenem DQ-Gate atomar über `active.json`. Die API bindet jeden Request an genau eine Snapshot-Version und schreibt weder Snapshot noch Pointer. Schema-Mismatch verweigert Aktivierung und Öffnen. Aktive und Beispiel-Snapshots sind vor Cleanup geschützt; `example.json` wird ebenfalls nur von der Pipeline geschrieben und ein Seed-Import prüft Schema und Manifest. `data/raw/` ist der versionierte Pipeline-Primärbestand und nie Serving-Lesequelle. Der kumulative Feed-Bestand ist append-only und dedupliziert und enthält ausschließlich Feed-ID, Titel, Teaser, Quelle, Zeitstempel und Originallink; Volltexte und Bilder sind verboten. Snapshot-Builds projizieren ihn als `stats.player_context_item`. Der private Beispiel-Snapshot ist ein regulärer Build; ein späteres Quellen-Filter-Profil erzeugt ebenfalls einen regulären Build statt einer nachträglich gefilterten Kopie. Schema-Namensräume bleiben `core`, `stats`, `ml` und `meta`.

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
- **Rule:** Alles, was nur von Snapshot-Daten abhängt, rechnet die Pipeline vor in `ml`-Tabellen. Genau zwei On-Demand-Ausnahmen bleiben erlaubt: (1) Fit-Score und Transfererfolgs-Prognose gegen Nutzer-Vereinsprofile, (2) CV-Re-Aggregation aus unveränderten Rohtracks. Kandidatenlisten sind persistente Nutzer-Store-Queries und kein Modell. Momentum nutzt die Kaskade Sofascore Source-Momentum → Shot-Danger mit xG → Shot-Danger ohne xG → keine Anzeige; Tore, Karten und Wechsel bleiben Marker, die alte Event-Formel entfällt. Pre-Match-Prognosen leben im kumulativen append-only Ledger unter `data/predictions/{1x2,lineup,player}/`; ausschließlich der Build-Freeze schreibt vor Anpfiff. Jede 1X2-Zeile trägt `game_id`, `snapshot_id`, `model_version`, Feature-Set-Referenz, Feature-Cutoff, Freeze-Zeit, Wahrscheinlichkeiten, Konfidenz, Tendenz und persistierte Faktoren. Die kanonische Zeile ist die jüngste vor realem Anpfiff und wird von Forecast-Startseite, Badge, Matchpanel, Tabelle, Treffer-Ableitung und Backtest identisch gelesen. "Kommende Partie" folgt dem globalen Snapshot-Stichtag; der sichtbare Spielstatus bleibt eine datenstand-basierte Pipeline-Ableitung und wird nie im Frontend aus Systemuhr oder Anstoßzeit rekonstruiert. Training lebt nur in der Pipeline. Jede Feature-Zeile besitzt einen Cutoff; Train, Validierung, Kalibrierung und Test werden separat manifestiert. Schlussquoten sind nur Benchmark. News, Rating, Vision und Nutzer-Store sind aus dem 1X2-Featurevertrag ausgeschlossen.

### AD-6 — Job-Modell: detachte Subprozesse, Datei-Status

- **Binds:** FR-40 bis FR-43, FR-47, NFR-2, NFR-3
- **Prevents:** Pipeline-Import im Serving-Prozess, inkompatible Job-Statusmodelle, Queue-Infrastruktur ohne Bedarf
- **Rule:** Refresh- und Goalgebra-Vision-Läufe sind detachte Subprozesse der Pipeline-CLIs. Je Job existieren `data/jobs/<id>/status.json` mit core-definiertem Zustands-Enum, Phase, Fortschritt, PID und Heartbeat sowie ein Klartext-Log. Der Job schreibt Status atomar; die API liest, re-discovered nach Neustart und markiert verwaiste Jobs als fehlgeschlagen. Fortschritt wird nur während aktiver Läufe über Kurz-Polling gelesen. Abbruch ist kooperativ über `data/jobs/<id>/cancel`; lange Phasen besitzen Haltepunkte an Batch-Grenzen. Snapshot-/Refresh-Jobs nehmen `data/jobs/.snapshot.lock`, Vision-Preflight und -Voll-Läufe `data/jobs/.vision.lock`. Je Domäne läuft höchstens ein Job, aber Vision blockiert keinen Forecast-Refresh. Eine separate Ressourcenrichtlinie darf konkurrierende rechenintensive Läufe mit Klartextgrund verhindern, ohne Artefakt- oder Lock-Domänen zu koppeln. Nach bestandenem DQ-Gate ist Snapshot-Cancel wirkungslos. Der Vision-Voll-Lauf startet erst nach bestandenem oder explizit bestätigtem Preflight. Die Pipeline bleibt alleiniger Snapshot-Pointer-Schreiber.

### AD-7 — API-Contract: OpenAPI-Codegen und typisierte Absenz

- **Binds:** all (jeder Endpoint), speziell FR-1, FR-7, FR-10, FR-18, FR-20 bis FR-22, FR-29, FR-34, NFR-3, NFR-5
- **Prevents:** 0-vs-fehlt-Verwechslung, Frontend-Heuristiken über Lücken, handgepflegte doppelte Typdefinitionen
- **Rule:** OpenAPI ist die Vertragsquelle. Pydantic-Modelle definieren jede Response, das OpenAPI-Dokument wird statisch aus dem FastAPI-App-Objekt exportiert (ohne laufenden Server), liegt committed im Repo, ein Befehl regeneriert Schema und TypeScript-Typen zusammen, der Web-Build bricht bei Drift. Absenz zweistufig: auf Panel-Ebene liefert jede abwesenheitsfähige Ressource entweder `data` oder ein `absence`-Objekt mit festem Enum (`not_covered`, `below_threshold`, `source_failed`, `no_prediction`) plus deutschem Erklärtext. Auf Feld-Ebene heißt `null` immer "unbekannt", nie 0. Mehrwertige Domänenfelder sind explizite Unions (Ablöse: `amount | free | unknown`). Entitätsgrenze: das `core`-Register führt jede jemals ingestierte Entität dauerhaft, eine ID im Register liefert 200 mit Absenz je Panel, eine ID außerhalb liefert 404 problem+json. Jede Response trägt `meta` mit `snapshot_id` und Datenstand je beteiligter Quelle. Charts liefern Rohreihen plus Datenbasis-Angabe, nie gerenderte Bilder. Konfidenz ist reguläres Schema-Feld, wo die UX sie zeigt. Fachliche Texte (Rollen-Namen, Begründungen, Absenz-Erklärungen) kommen deutsch aus dem Backend, Zahlen- und Datumsformatierung macht ausschließlich das Frontend.

### AD-8 — Frontend-Datenfluss: Client-first, eine Chart-Schicht, eine Token-Quelle

- **Binds:** alle Web-Surfaces, DESIGN.md/EXPERIENCE.md
- **Prevents:** gemischte Fetch-Welten (RSC vs. Client), zwei Chart-Stacks im Bundle, driftende Token-Kopien, Falsch-Theme-Flash
- **Rule:** Alle Daten fließen ausschließlich über TanStack-Query-Hooks gegen die generierten API-Typen. Server Components sind statische Layout-Shells ohne Datenfetching. Next rewritet `/api/*` auf FastAPI, ein Origin, kein CORS. Query-Key-Taxonomie: Snapshot-Ressourcen keyen (snapshot_id, ...), Nutzer-Store-Ressourcen keyen ohne snapshot_id und invalidieren per Mutation, Hybrid-Ressourcen (Fit-Score, Kandidatenliste) keyen (snapshot_id, Profil-Änderungsstand) und invalidieren zusätzlich per Mutation ihrer Nutzer-Store-Anteile (Profil-Edit, Kandidat aufnehmen oder entfernen). Der Query-Client vergleicht `meta.snapshot_id` jeder Response mit der zuletzt gesehenen und invalidiert global bei Abweichung, damit wirken auch CLI-getriggerte Snapshot-Wechsel. Chart-Schicht: Radar, Linien und Balken über Recharts, Heatmaps und Pitch-Renders über D3-Scales plus Canvas. Feature-Code importiert nie recharts oder d3 direkt, nur die eigenen Chart-Komponenten, die Token-Theming (beide Themes), Tastatur-Tooltips, aria-label plus Datentabelle und Lücken-als-Unterbrechung zentral erzwingen. Die DESIGN.md-Token leben genau einmal als `@theme`-Block der globalen CSS (Tailwind 4), shadcn-Variablen mappen darauf, Theme-Umschaltung via `data-theme` am `html`, Dark-Default per Inline-Script vor dem ersten Paint. Das Frontend macht zur Laufzeit keine Requests außerhalb `/api/*`, mit genau einer Asset-Ausnahme: Spielerfotos und Vereinswappen dürfen als Browser-`img` von den in `meta.parameters.bild_templates` ausgewiesenen Hosts geladen werden. Keine URL wird im Feature-Code hartkodiert, kein Bild wird durch API, Repo, Snapshot oder `seed/` geleitet. Bei deaktivierter Vorlage, Offline-Betrieb, fehlender ID oder Ladefehler greift der definierte Initialen-/Leer-Fallback ohne Layout-Sprung. Andere Skripte, Fonts, Styles und Assets bleiben lokal gebündelt, ohne CDN oder Font-Host (Offline-Vollbetrieb, UJ-1).

**Forecast-first Serving-Präzisierung:** `/vorhersagen` ist nach Gate A die Standardroute, `/spiele` liefert Kontext und Drill-down. Forecast-Queries lesen ausschließlich Forecast-/Match-Projektionen und dürfen weder Vision- noch Scout-Namespaces querlesen. Fehlende Prognosen sind typisierte Absenzen mit Coverage-Grund; die Forecast-Übersicht muss ohne N+1-Abfragen aus einer vorbereiteten Listenprojektion rendern.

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
- **Rule:** Modell-Feature-Erzeugung liest nur aus definierten Feature-Views der Pipeline. Berichteter Spielerkontext ist dort nicht referenzierbar und als Feature in 1X2, SV-Rating, Similar Player, Vereins-Fit, Transfererfolgs-Prognose, Kandidatenliste und Spielerforecast verboten. Ausschließlich ein grober, separat bestätigter Verfügbarkeitsstatus darf eine eigenständig versionierte `model_version` der Aufstellungsprognose anreichern; Quelle, Status und Lineage werden ausgewiesen. Gesundheitsbezogene Gründe oder Klartexte werden vor dem Cache-Write verworfen und nie persistiert. Ein Lineage-Test erzwingt diese Grenze. Jede `stats`-Zeile trägt eine Herkunfts-Spalte, jedes `ml`-Artefakt trägt `model_version` plus Feature-Set-Referenz. xG-Werte verschiedener Quellen werden nie innerhalb eines Features gemischt, die xG-Quelle je Feature wird im Produkt ausgewiesen. Jedes Modell-Artefakt, auch extern übernommene Gewichte (CV), referenziert im Manifest seine Trainingsdaten-Quellen samt Lizenz. Forecast-Backtest, Kalibrierung und laufende Live-Evaluation werden getrennt ausgewiesen; Coverage und ausgeschlossene Spiele gehören zum Report.

### AD-12 — Reports sind Daten

- **Binds:** FR-15, FR-30, FR-44, FR-46, FR-48, NFR-5
- **Prevents:** Trainings-Strang liefert Notebooks, App-Strang erwartet strukturierte Daten
- **Rule:** Modell-, Coverage-, Mapping- und DQ-Reports sind strukturierte Snapshot-Tabellen (`meta`/`ml`) und werden als reguläre App-Views über die API gerendert. Keine statischen HTML- oder Notebook-Artefakte als Produkt-UI. Trainings-Läufe dürfen zusätzlich Entwickler-Artefakte schreiben, die App liest nur Tabellen.

### AD-13 — Produktmodule und Abhängigkeitsrichtung

- **Context:** Goalgebra muss Forecast als stabilen Kern priorisieren, Goalgebra Vision als verpflichtenden Praktikumsstrang erhalten und Scout später ausbauen, ohne versteckte Cross-Feature-Abhängigkeiten.
- **Decision:** Gemeinsames Fundament verzweigt in drei Produktmodule: `platform → forecast`, `platform → vision`, `platform → scout`; nur `scout → player-forecast` ist eine erlaubte fachliche Zusatzkante. Forecast hängt nur von Plattform-, Spiel- und Teamdaten ab. Vision nutzt ausschließlich gemeinsame Job-, API-, Pitch-, Chart-, Canvas- und Accessibility-Primitiven. Scout darf Forecasts anzeigen, aber eingefrorene 1X2-Zeilen nie verändern. Jedes Modul erhält eigene API-, Artefakt- und Report-Namespaces. Module lesen keine fremden Artefaktverzeichnisse direkt. Fehler oder fehlende Artefakte in Vision oder Scout dürfen Forecast weder blockieren noch degradieren. Öffentliche und menschenlesbare Namen verwenden Goalgebra; technische Verträge wie `squadvector.duckdb`, `squadvector_*`, Paketnamen, CLI und Datenpfade bleiben stabil.
- **Vision-Artefakte:** Ein Lauf besitzt `data/cv/<analyse-id>/{input,preflight,tracks,calibration,metrics,quality,replay,manifest.json}`. Vision schreibt nie in den Forecast-Snapshot, Forecast liest nie aus Vision. `app.db` hält nur Metadaten und Korrekturen. Das Vision-Manifest trägt Modelle, Lizenzen, Parameter und Input-Hash. Ein versioniertes Referenzvideo prüft Phasenabschluss, Track-Abdeckung, Reprojektion, deterministische Metriken, Teamkorrektur, Re-Aggregation und Neustart.
- **Shared UI:** Pitch-, Heatmap-, Canvas- und zugängliche Chart-Primitiven gehören zur gemeinsamen Visualisierungsschicht. Goalgebra Vision hängt dafür nicht von Epic 3 beziehungsweise Goalgebra Scout ab.
- **Prevents:** Forecast-Ausfälle durch CV-Jobs, versteckte Scout-Features im 1X2-Modell, direkte Artefakt-Cross-Reads, Umbenennung stabiler technischer Verträge aus Branding-Gründen.

### AD-14 — Quellengebundener Spielerkontext

- **Context:** Spielerbezogene Meldungen sind nützlich, dürfen aber weder gegen Quellenbedingungen verstoßen noch aus Pressefragmenten dauerhafte Persönlichkeitsprofile erzeugen.
- **Decision:** Eine Source Registry definiert je Quelle `transport`, `article_fetch_allowed`, zulässige Speicherfelder, `summary_mode`, Retention und Rate Limits. Transfermarkt nutzt ausschließlich den offiziellen RSS-Feed; `article_fetch_allowed` ist `false`, automatisierte Spieler-/Artikelabrufe werden durch Tests verhindert. Persistiert werden Feed-ID, Titel, Teaser, Quelle, Zeitstempel und Originallink, nie Volltexte oder Bilder. Deduplizierung erfolgt über Feed-ID beziehungsweise normalisierten Link und Zeitfenster.
- **Ereignismodell:** Zulässige Kategorien sind Verfügbarkeit, Disziplin, berichtetes Trainingsverhalten, zugeschriebenes Führungs-/Teamverhalten, Transfer und Sonstiges. Jedes Ereignis trägt Quelle, Datum, Zeitraum, Konfidenz und Status (`confirmed`, `reported`, `unconfirmed`, `disputed`). Verboten sind Felder oder Scores für Charakter, Professionalität, Reputation, Persönlichkeit und medizinische Diagnose.
- **Zusammenfassung:** Generative Zusammenfassung ist nur bei `summary_mode: llm` zulässig und persistiert Modell-, Prompt- und Quellitem-Provenienz. Belegte Fakten, Attribution und Widersprüche bleiben getrennt; unbelegte Claims werden verworfen. Bei Ambiguität gilt ein neutrales Template als Fallback. Die Oberfläche zeigt permanent „Berichteter Kontext – keine Charakterdiagnose und keine sportliche Bewertung.“
- **Isolation:** Die Feature-Ausschlüsse aus AD-11 sind bindend. Nur grobe, separat bestätigte Verfügbarkeit darf die Aufstellungsprognose anreichern.
- **Prevents:** Terms-Verstöße durch Seitenscraping, Volltextkopien, unbelegte KI-Claims, dauerhafte Charakterprofile und versteckten Einfluss auf sportliche Modelle.

## Consistency Conventions

| Concern | Convention |
| --- | --- |
| Naming | DB-Tabellen und -Spalten englisch snake_case in den Schemas `core` / `stats` / `ml` / `meta` (AD-2). API-Pfade englisch kebab-case (`/api/players/{player_id}`). Web-Routen deutsch gemäß UX-IA (`/spieler/{player_id}`). Generierte TS-Typen camelCase. |
| IDs & Codes | Entitäts-IDs sind Transfermarkt-Integer (AD-3). Wettbewerbe über kuratierte Codes, Saisons als Startjahr-Integer. |
| Zeit & Zahlen | Speicherung und API in UTC ISO-8601, Anstoßzeit mit Zeitzonen-Feld. Produkt-Zeitzone ist Europe/Berlin: Tages-Bucketing (Spielübersicht FR-1) passiert genau einmal in der API auf dieser Basis, das Frontend zieht nie eigene Tagesgrenzen. Event-Minute als Tupel (Periode, Minute, Zusatzminute), nie Integer-Minute allein (45+2, FR-6). API liefert Rohzahlen, deutsche Formatierung (Komma-Dezimale) nur im Frontend. |
| Fehler & Lücken | HTTP-Fehler als RFC-9457 problem+json. Datenlücken sind nie Fehler, sondern typisierte Absenz (AD-7). `null` heißt unbekannt, nie 0. Beim Ingest wird jeder Metrik-Wert außerhalb der ausgewiesenen Quell-Coverage (Coverage-Matrix) zu NULL, nie zu 0, damit Schein-Nullen keine Perzentil-Pools und Ratings vergiften. |
| State & Mutation | Mutationen nur über die API in `data/app.db` (AD-4). Keine Auth in v1, keine Secrets. Fachliche Config in `configs/domain.yaml`, technische in `.env`. |
| Daten-Ownership | Je `data/`-Teilbaum genau ein Schreiber: `snapshots/` und `active.json` die Pipeline (Aktivierung nur im activate-Schritt), `raw/` nur Refresh/Ingest, `predictions/` nur der Build-Freeze-Schritt, `cv/<analyse-id>/` nur der jeweilige CV-Job, `jobs/<id>/` nur der jeweilige Job-Prozess, `app.db` nur die API. `data/` liegt via `DATA_DIR` (.env) auf ext4 im WSL-Home, nie auf /mnt/c (9p-Dateisystem, SQLite-Locking, NFR-6). Im Repo liegen unter `seed/` versionierte Kopien des Beispiel-Snapshots (Voll-Build, AD-2) und des Prognose-Ledgers, der lebende Bestand bleibt in `DATA_DIR`, `raw/` und `cv/` kommen nie ins Repo (Größe, ständiges Wachstum). Die Seed-Kopien sind nie Build- oder Lese-Quelle zur Laufzeit, es gibt genau zwei Flüsse: Bootstrap `seed/` → leeres `DATA_DIR` per Pipeline-CLI-Import (AD-2), Sicherung `DATA_DIR` → `seed/predictions/` nach jedem Build-Freeze als append-only Merge (Union je Namespace und Schlüssel, nie Überschreiben, Schreiber ist der Freeze-Schritt, committet wird nur manuell). Die nicht wiederbeschaffbaren Bestände (News-Archiv in `raw/`, `predictions/`) gehören in jeden Backup- oder Export-Pfad, `predictions/` ist über die Seed-Kopie gesichert, das News-Archiv braucht einen eigenen Backup-Pfad. |
| Lock-Domänen | `data/jobs/.snapshot.lock` schützt Snapshot/Refresh, `data/jobs/.vision.lock` schützt Goalgebra Vision. Die frühere globale `.lock`-Konvention ist ersetzt (AD-6, AD-13). |
| Spielerkontext | Source Registry ist einzige Quelle für Transport, Abrufrechte, Speicherfelder, Zusammenfassungsmodus, Retention und Rate Limits; Transfermarkt ist RSS-only (AD-14). |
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
    jobs/        #   <id>/status.json + Klartext-Log, .snapshot.lock + .vision.lock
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
| Goalgebra Forecast (FR-13 bis 16) | pipeline `ml.predictions` + web | AD-5 (insert-only), AD-11, AD-12, AD-13 |
| Profil & Suche (FR-17 bis 23) | web + `api /players`, Suchtabelle aus dem Snapshot | AD-3, AD-5, AD-7, Konvention Suche |
| Rollen, Similar, Vergleich (FR-24 bis 27) | pipeline `ml` + web | AD-5, AD-9, AD-11 |
| SV-Rating (FR-28 bis 31) | pipeline `ml` + web | AD-5, AD-9, AD-11, AD-12 |
| Transfer-Fit (FR-32 bis 35) | api On-Demand (FR-33/34) + Nutzer-Store-Query (FR-35) | AD-4, AD-5 (Ausnahme 1 nur FR-33/34), AD-9 |
| Spieler-Forecast (FR-36) | pipeline `ml` | AD-5, AD-11 |
| Berichteter Spielerkontext (FR-37 bis 39) | pipeline `stats.player_context_item` + web Panel | AD-7, AD-11 (Isolation), AD-14 |
| Goalgebra Vision (FR-40 bis 43) | pipeline CLI `cv` + `data/cv/` + api | AD-3 (anonym), AD-4, AD-5 (Ausnahme 2), AD-6, AD-10, AD-13 |
| Datenfundament (FR-44 bis 48) | pipeline + `meta` + web Daten-Bereich | AD-2, AD-3, AD-4 (Rückkanal), AD-6, AD-12 |
| Showcase (FR-49, FR-50) | Repo-Root, Beispiel-Snapshot | AD-2, Structural Seed |

## Deferred

| Entscheidung | Warum sie warten kann, Wiedervorlage |
| --- | --- |
| Quellen- und Feldauswahl je Feature | Entschieden mit Epic 10 (2026-07-14): der Feld-Katalog aus Epic 10 schließt die Auswahl, die Inventur (FR-44) bleibt der Nachweis und nicht mehr der offene Entscheid. Ebenfalls mit Epic 10 entschieden ist die Referenz-Rating-Quelle: das Sofascore-Spielerrating aus dem lineups-Payload, physisch getrennt in `stats.player_match_rating_ref`, nie in Feature-Views referenzierbar. |
| xG-Quelle je Feature | Entschieden mit Epic 10 (2026-07-14): xG kommt aus der Sofascore-Shotmap, ein Wert je Schuss, kein Quellenmix. Die Invariante aus AD-11 (nie mischen, ausweisen) bleibt bindend. |
| Escape-Hatch für Entitäten ohne Transfermarkt-Präsenz | Wiedervorlage vorgezogen in die Inventur (FR-44): dort prüfen, ob Transfermarkt-game_ids für komplette kommende Spieltage rechtzeitig existieren (AD-5 braucht sie vor Anpfiff), sonst Surrogate-game_key mit späterem Transfermarkt-Merge vor der Vorhersage-Baustufe definieren. |
| Rollen-Taxonomie (deutsche Namen, Anzahl je Positionsgruppe) | Braucht Clustering-Ergebnisse. Wiedervorlage: Baustufe Rollen. |
| CV-Modell- und Tracker-Wahl samt Versionen | Vor Story 8.2 werden mindestens zwei lizenzzulässige Kombinationen auf demselben annotierten Referenzsegment anhand Detection Precision/Recall, Track-Abdeckung, ID-Wechsel und Laufzeit verglichen. Kandidaten, Muss-Schwellen und Entscheid werden vor dem Lauf versioniert; keine stille Auswahl in der Implementierung. |
| Beispiel-Snapshot-Kuration (Teilmengen-Kriterien, Zielgröße) | Entsteht als Nebenprodukt von Bauschritt 2. "Voll" in AD-2 meint die Quellen (kein Lizenz-Filter), die Umfangs-Kuration der Repo-Kopie (Zeitraum, Ligen-Teilmenge, Zielgröße) bleibt davon unberührt offen. Wiedervorlage: erster Snapshot-Build. |
| Quellen-Filter-Profil für Public-Stellung oder Weitergabe | Repo ist privat, die Lizenz-Grenze (Konvention Attribution & Redistribution) greift erst bei Public-Stellung, Hosting oder Weitergabe, dann ggf. ganz ohne Datenbestand. Ob und wann Repo-Zugriff Dritter als Weitergabe zählt, entscheidet Robin. Wiedervorlage: Public-, Hosting- oder Weitergabe-Entscheidung. |
| Spielstil-Dimensionen des Vereinsprofils (konkrete Liste) | Vor Story 6.1 als versionierte Produkt-/Modellentscheidung festlegen; Story 6.1 konsumiert die Taxonomie und definiert sie nicht erstmals selbst. Default laut Epic-Vertrag: Ballbesitzorientierung, Direktheit, Flügelnutzung und Defensivaktivität als Liga-/Saison-Perzentile. |
| Betriebsform der self-hosted transfermarkt-api | Nur-Scrape-Zeit-Dienst ist gesetzt (Structural Seed), wie er läuft (Prozess vs. Container) nicht. Wiedervorlage: Baustufe 1 / Inventur. |
| Web-E2E-/CI-Test-Ansatz | Python-Testkonvention steht. Ein reproduzierbarer Browser-Performance-Check entsteht mit Story 5.3. Eine CI-Pipeline wird erst bei vorhandenem Remote-Repository verpflichtend; aktuell existiert keines. |
| Ligen unterhalb der 3. Liga | Inventur-Entscheid laut PRD §10. Wiedervorlage: Inventur. |
| SPADL-Konvertierung (Zweit-venv) | Nur bei nachgewiesenem Bedarf (socceraction inkompatibel mit Projekt-venv). Wiedervorlage: falls VAEP-artige Features gebraucht werden. |
| Heatmap-Tiefenpfad (Fokus-Spieler-Auswahl, Dichte-Render-Details) | Vor Story 3.5 werden höchstens 20 kanonische Fokus-Spieler-IDs in `configs/domain.yaml` eingefroren; Mindestbasis sind fünf Spiele und 200 nutzbare Roh-Events. Der Epic-Vertrag definiert den Qualitätscheck und die Gapbox-Degradation. |
| Read-only-Hosting | Explizit nur "nicht verbauen" (PRD §8.2), Structural Seed hält den Pfad offen. Wiedervorlage: Zeitpuffer am Projektende. |
