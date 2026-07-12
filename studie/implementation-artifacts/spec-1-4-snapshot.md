---
title: 'Story 1.4: Versionierter Snapshot als Datenbasis der App'
type: 'feature'
created: '2026-07-12'
status: 'done'
review_loop_iteration: 0
baseline_revision: 'NO_VCS (Hash-Manifest: scratchpad baseline-1-4.txt)'
final_revision: 'NO_VCS'
followup_review_recommended: true
context:
  - '{project-root}/studie/implementation-artifacts/epic-1-context.md'
  - '{project-root}/studie/planning-artifacts/architecture/architecture-wbs_final_project-2026-07-10/ARCHITECTURE-SPINE.md'
warnings: [oversized]
---

<intent-contract>

## Intent

**Problem:** Die App hat keine Datenbasis: kein Snapshot-Build aus dem inventarisierten Roh-Bestand, keine atomare Aktivierung, kein Datenstand in API und UI. Alles Weitere (DQ-Gate, Mapping, sämtliche Fach-Views) setzt auf dieser Mechanik auf.

**Approach:** Pipeline-Build erzeugt versionierte Snapshot-Verzeichnisse (DuckDB mit Namensräumen core/stats/ml/meta, models/, manifest.json) in Staging mit atomarer Aktivierung über `active.json`, dazu `mark-example`/`seed-import`-CLI. Die API liest nur den aktiven Snapshot (Handle je Request, Schema-Versions-Kontrakt aus core), jede Response trägt `meta` mit snapshot_id und Datenstand. Der Daten-Bereich rendert Datenstand je Quelle und die dreistufige Coverage-Matrix, der Datenstand-Chip zeigt den globalen Stichtag.

## Boundaries & Constraints

**Always:**
- Snapshot-Layout bindend (AD-2): `data/snapshots/<laufnr>_<datum>/` mit genau einer `squadvector.duckdb` (Schemas `core`, `stats`, `ml`, `meta`), `models/`-Ordner und `manifest.json` (Stichtag je Quelle, Coverage-Zusammenfassung, Schema-Version, globaler UTC-Stichtag als Pflichtfeld und einzige Uhr).
- Builds laufen in `data/snapshots/.staging/` (für die API unsichtbar), Aktivierung ist der letzte Build-Schritt: write-temp-then-rename auf `active.json`, einziger Schreiber ist die Pipeline-CLI. Verwaiste Staging-Verzeichnisse räumt der nächste Build-Start. Aufräumen: die letzten N Versionen bleiben (N in configs/domain.yaml), aktive und Beispiel-Version sind nie löschbar, Löschen nur beim Build-Start.
- `example.json` markiert die Beispiel-Version analog `active.json`, gleicher einziger Schreiber. Der Beispiel-Snapshot ist ein regulärer Voll-Build ohne Lizenz-Filter.
- Seed-Import: `seed/` enthält die Repo-Kopie des Beispiel-Snapshots; bei leerem `DATA_DIR` ruft das Start-Script den Pipeline-CLI-Import, Gate ist Schema- und Manifest-Check (kein DQ-Lauf), Aktivierung atomar durch die Pipeline.
- Schema-Versions-Kontrakt: `core.SNAPSHOT_SCHEMA_VERSION` ist die Wahrheit, die Pipeline schreibt sie ins Manifest, API wie Aktivierung verweigern bei Mismatch definiert mit deutscher Klartext-Meldung.
- Die API liest ausschließlich den aktiven Snapshot (read-only DuckDB) plus künftig den Nutzer-Store, importiert keinen Pipeline-Code im Request-Pfad, scrapt nie on-demand. Snapshot-Handle wird beim Request-Start gebunden, Pointer-Wechsel erkennt die API selbst.
- Jede API-Response trägt `meta` mit `snapshot_id` und Datenstand; ohne aktiven Snapshot antworten alle Endpoints definiert (`data: null`, `snapshot_id: null`), nie 500.
- Coverage-Stufen-Grenzen (voll/teilweise) leben genau einmal in `configs/domain.yaml` (neu) und fließen als `meta.parameters` in Snapshot und Coverage-API. Kein Hardcoding.
- Frontend: nur TanStack-Query-Hooks gegen regenerierte Typen, Query-Client invalidiert global bei Wechsel der `meta.snapshot_id`. Gapbox für nicht abgedeckte Bereiche, deutsche Texte, Scout-Ton.
- Der Build konsumiert den Gesamt-Bestand aus `data/raw/` (Inventur-DuckDB und Roh-Caches); in dieser Story füllt er `meta` (coverage, sources, parameters) und legt `core`/`stats`/`ml` als Namensräume an — Fach-Tabellen wachsen mit späteren Stories.
- Niemals `git commit` oder `git push`.

**Block If:**
- (keine über die Standard-Blocker hinaus — alle Entscheidungen sind durch Spine und ACs gedeckt)

**Never:**
- Kein DQ-Gate (Story 1.5 — der Build aktiviert in dieser Story nach erfolgreichem Schreiben, der Gate-Einschub kommt in 1.5), kein ID-Mapping (1.6), keine Jobs/kein Refresh (1.7), keine Prüf-Queue.
- Keine Fach-Endpoints (Spiele, Spieler), keine ml-Inhalte, kein Nutzer-Store.
- Kein Löschen oder Umbau von `data/raw/` (Primärbestand), der Build liest nur.
- Keine Kuration des Beispiel-Snapshots (Zielgröße/Teilmengen deferred laut Spine) — der aktuelle kleine Voll-Bestand ist der Beispiel-Kandidat.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Build | `build` mit Roh-Bestand | Neues Snapshot-Verzeichnis, manifest.json vollständig, active.json zeigt atomar darauf | No error expected |
| Build-Abbruch | Fehler/Abbruch mitten im Build | Bisheriger aktiver Snapshot unverändert nutzbar, Staging-Rest wird beim nächsten Build geräumt | Kein halber Aktiv-Zustand |
| Schema-Mismatch | Manifest mit fremder Schema-Version | API verweigert Laden definiert, deutsche Meldung; Aktivierung/Import verweigern ebenso | Kein Crash, kein 500 |
| Offline-Betrieb | Aktiver Snapshot, Internet getrennt | App voll funktionsfähig, Daten-Bereich zeigt Stichtage, keine Requests außer /api/* | No error expected |
| Kein Snapshot | Frontend fragt Daten an | API antwortet definiert (data null, snapshot_id null), Web zeigt Leerzustand mit Build-Anleitung | Kein 500, kein Crash |
| Chip | Aktiver Snapshot, beliebige Seite | Chip zeigt globalen Stichtag, Link in den Daten-Bereich mit Stichtag je Quelle | No error expected |
| Coverage-Matrix | Coverage-Tabellen im Snapshot | Dreistufig voll/teilweise/fehlt je Quelle × Liga/Saison, Grenzen aus meta.parameters | Nicht abgedeckt → Gapbox |
| mark-example | `mark-example <version>` | example.json zeigt atomar auf die Version | Unbekannte Version → deutsche Meldung, Exit ≠ 0 |
| Seed-Import | Leeres DATA_DIR, seed/ vorhanden, Start-Script | Import nach Schema/Manifest-Check, atomare Aktivierung, App startet mit Daten | Kaputter Seed → Klartext, kein halber Zustand |
| Snapshot-Wechsel | Neuer Build während App läuft | API bedient laufende Requests aus dem gebundenen Handle, neue aus der neuen Version; Web invalidiert Queries global | No error expected |

</intent-contract>

## Code Map

Bestand (erweitern):

- `core/src/squadvector_core/schema.py` — `SNAPSHOT_SCHEMA_VERSION` existiert; ergänzen: Manifest-Modell/Validierung und Pointer-Lese-Helfer (`read_pointer`), von Pipeline und API geteilt
- `core/src/squadvector_core/config.py` — `get_data_dir()`, `get_configs_dir()` vorhanden
- `pipeline/src/squadvector_pipeline/cli.py` — Subcommands `build`, `mark-example`, `seed-import` ergänzen
- `api/src/squadvector_api/main.py` — Meta-Endpoint erweitern (globaler Stichtag), neue Endpoints `/api/data/sources`, `/api/data/coverage`, Snapshot-Reader mit Handle-Bindung und Schema-Check, duckdb-Dependency in `api/pyproject.toml`
- `api/openapi.json` + `web/src/lib/api/types.gen.ts` — Codegen nach API-Erweiterung
- `web/src/components/shell/datenstand-chip.tsx` — zeigt globalen Stichtag (deutsch formatiert) statt nur data_status
- `web/src/app/daten/page.tsx` — ersetzt Platzhalter: Datenstand je Quelle, Coverage-Matrix, Leerzustand mit Build-Anleitung
- `web/src/app/providers.tsx` — globale Query-Invalidierung bei snapshot_id-Wechsel
- `scripts/dev.sh` — Seed-Import-Hook bei leerem DATA_DIR
- `configs/domain.yaml` — NEU: Coverage-Stufen-Grenzen, Snapshot-Aufbewahrung N

Neu:

- `pipeline/src/squadvector_pipeline/snapshot/{__init__,build,activate,seed}.py` — Build (Staging → DuckDB-Namensräume, meta-Tabellen aus Inventur, manifest.json), atomare Pointer-Schreiber (active/example, write-temp-then-rename), Aufräumen, Seed-Import
- `api/src/squadvector_api/snapshot.py` — read-only Snapshot-Zugriff (Pointer lesen, Handle je Request, Schema-Check, Cache des Handles bis Pointer-Wechsel)
- `web/src/lib/api/use-data.ts` (o. ä.) — Hooks für sources/coverage
- `pipeline/tests/test_snapshot_*.py`, `api/tests/test_snapshot_api.py` — Staging-Abbruch, Atomarität, Schema-Mismatch, Seed-Import, API ohne Snapshot, meta-Envelope
- `seed/` — Repo-Kopie des ersten Beispiel-Voll-Builds (Verzeichnis, wird nach dem Build befüllt)

## Tasks & Acceptance

**Execution:**
- [ ] `configs/domain.yaml` -- anlegen: coverage-Stufen (voll ≥ 0.90, teilweise ≥ 0.30 als justierbare Startwerte), snapshot_keep_last: 5 -- AR-13, einzige Schwellen-Quelle
- [ ] `core/.../schema.py` -- Manifest-Modell (Pflichtfelder inkl. globalem UTC-Stichtag), Validierung, Pointer-Helfer; pytest -- AR-3, geteilter Kontrakt
- [ ] `pipeline/.../snapshot/build.py` + `activate.py` -- Build in Staging (DuckDB mit 4 Namensräumen, meta.coverage/meta.sources aus inventory.duckdb, meta.parameters aus domain.yaml, manifest.json, leerer models/), atomare Aktivierung als letzter Schritt, Staging-Räumung beim Start, Aufbewahrung N mit Schutz für aktiv/Beispiel -- AR-3, AR-4
- [ ] `pipeline/.../snapshot/seed.py` + `cli.py` -- `build`, `mark-example <version>`, `seed-import` (Schema- und Manifest-Check statt DQ, atomare Aktivierung); deutsche Meldungen -- FR-45, AR-3
- [ ] `api/` -- snapshot.py (Pointer-Watch, Handle je Request, read-only, Schema-Mismatch → definierte deutsche Fehlerantwort), Meta-Endpoint um globalen Stichtag erweitert, `GET /api/data/sources` (Stichtag je Quelle) und `GET /api/data/coverage` (Matrix-Zeilen plus meta.parameters mit Stufen-Grenzen), alle Responses mit meta-Envelope, ohne Snapshot data null statt 500; pytest mit Test-Snapshot-Fixture -- AR-2, AR-11, FR-45
- [ ] Codegen -- `npm run codegen`, Build grün -- AR-11
- [ ] `web/src/app/daten/page.tsx` + `use-data.ts` -- Datenstand je Quelle, Coverage-Matrix dreistufig (voll/teilweise/fehlt aus meta.parameters-Grenzen), Gapbox für nicht abgedeckte Kombinationen, Leerzustand ohne Snapshot mit Handlungsanleitung (`squadvector-pipeline build`) -- FR-44, UX-DR20, UX-DR14
- [ ] `web/.../datenstand-chip.tsx` + `providers.tsx` -- Chip zeigt globalen Stichtag deutsch formatiert, Query-Invalidierung bei snapshot_id-Wechsel -- FR-45, UX-DR2, AR-12
- [ ] `scripts/dev.sh` -- bei fehlendem `active.json` und vorhandenem `seed/`-Snapshot den `seed-import` aufrufen -- FR-45
- [ ] Beispiel-Snapshot -- realen Voll-Build fahren, per `mark-example` markieren, nach `seed/` kopieren -- FR-45, AR-4
- [ ] Verifikation -- Commands unten, inkl. Abbruch-Szenario und Schema-Mismatch real -- Testable-Standard

**Acceptance Criteria:**
- Given der inventarisierte Roh-Bestand, when der Build läuft, then entsteht ein Snapshot-Verzeichnis mit DuckDB (core/stats/ml/meta), models/ und manifest.json mit Stichtag je Quelle, Coverage, Schema-Version und globalem UTC-Stichtag (AR-3).
- Given ein laufender Build, when er fehlschlägt oder abbricht, then bleibt der aktive Snapshot unverändert nutzbar (Staging plus atomare Aktivierung mit genau einem Schreiber) (AR-3).
- Given ein aktiver Snapshot und getrennte Internetverbindung, when App und Daten-Bereich laufen, then funktioniert alles offline aus dem Snapshot, die API liest nur den aktiven Snapshot ohne Pipeline-Import und scrapt nie on-demand (FR-45, NFR-1, AR-2).
- Given ein Snapshot mit inkompatibler Schema-Version, when die API ihn lädt, then verweigert sie definiert mit deutscher Klartext-Meldung gemäß core-Kontrakt (AR-3).
- Given ein aktiver Snapshot, when eine Seite rendert, then zeigt der Datenstand-Chip den globalen Stichtag und verlinkt in den Daten-Bereich mit Stichtag je Quelle, und jede API-Response trägt meta mit snapshot_id und Datenstand (FR-45, UX-DR2, AR-11).
- Given der Coverage-Report als Snapshot-Tabellen, when die Coverage-Matrix im Daten-Bereich öffnet, then rendert sie als App-View über die API, dreistufig mit Grenzen aus configs/domain.yaml als meta.parameters, nicht abgedeckte Bereiche als Gapbox (FR-44, AR-13, AR-16, UX-DR20, UX-DR3).
- Given ein regulärer Voll-Build, when die CLI ihn als Beispiel markiert, then zeigt example.json atomar auf die Version (einziger Schreiber Pipeline-CLI), Manifest/Coverage entstehen aus dem tatsächlichen Voll-Bestand (FR-45, AR-3, AR-4).
- Given leeres DATA_DIR und seed/-Kopie, when das Start-Script läuft, then importiert der Pipeline-CLI-Import den Seed nach Schema- und Manifest-Check und aktiviert atomar (FR-45, AR-3).
- Given kein aktiver Snapshot, when das Frontend anfragt, then antwortet die API definiert statt 500 und das Web zeigt einen Leerzustand mit Build-Anleitung (UX-DR14).

## Spec Change Log

## Review Triage Log

### 2026-07-12 — Review pass
- intent_gap: 0
- bad_spec: 0
- patch: 24: (high 1, medium 6, low 17)
- defer: 0
- reject: 0
- addressed_findings:
  - `[high]` `[patch]` Zeitzonen-Bug: DuckDB speicherte tz-aware Timestamps in Session-Lokalzeit, alle Quellen-Stichtage +2h verschoben und falsch als UTC etikettiert (im Seed-Manifest bewiesen: Quellen jünger als der Build) — UTC-naive Schreibkonvention, Bestandskorrektur mit Backup, Roundtrip-Test unter TZ=Europe/Berlin, Snapshot und Seed neu gebaut (0002_20260712)
  - `[medium]` `[patch]` Leeres seed/models/ wäre nach Clone weg (git trackt keine leeren Verzeichnisse) — .gitkeep
  - `[medium]` `[patch]` teilweise-Grenze wurde nie angewendet, UI behauptete die Regel — dreistufige Aggregation komplett, Grenzfall-Tests
  - `[medium]` `[patch]` API konnte doch 500 werfen (parameters-JSON, Literal-Level, int(None)) und blockierte den Event-Loop (async def mit DuckDB-I/O) — try-Wraps auf definierte Verweigerung, def-Endpoints
  - `[medium]` `[patch]` Frontend klassifizierte über Backend-Wortlaut-Stringvergleich und nutzte bei Mischzuständen die falsche meta-Quelle — snapshot_id-basiert, failing-meta, TypeError-Mapping, Leerzustand, NULL-League-Sentinel
  - `[medium]` `[patch]` Kein Schreib-Lock (parallele Builds konnten Staging gegenseitig löschen und auf dieselbe ID rennen) — fcntl-Build-Lock, Kollisionen als deutsche SnapshotError
  - `[medium]` `[patch]` Korrupter Pointer gab den Retention-Schutz frei (aktive Version löschbar) — PointerError bricht Aufbewahrung ab
  - `[low]` `[patch]` dir-fsync nach Pointer/rename, Versions-Pattern d{4,} plus Argument-Validierung, ATTACH-Quoting und except-Breite, Stichtag-Coverage-Konsistenz, Quellen-cutoff- und genau-eine-duckdb-Validierung, richtungsabhängige Mismatch-Meldung, providers-Invalidierung ohne null-Flackern, *.duckdb binary, Seed-Idempotenz repariert Teilbestand, dev.sh delegiert an seed-import, Mikrosekunden-Parsing im Chip u. a. (17 Einzel-Patches)

## Design Notes

- snapshot_id = Verzeichnisname `<laufnr>_<datum>` (laufnr fortlaufend über data/snapshots/, Datum UTC YYYYMMDD). Der globale Stichtag ist der Build-Startzeitpunkt UTC (ISO-8601) im Manifest.
- Pointer-Dateien (`active.json`, `example.json`) tragen `{"version": "<snapshot_id>"}`; Lese-Helfer in core, Schreib-Helfer nur in der Pipeline.
- API-Handle-Mechanik einfach halten: Modul-globaler Cache (version → read-only duckdb-Connection), je Request Pointer-mtime prüfen, bei Wechsel neue Connection öffnen, alte nach Drain schließen (einfachste Variante: Connection je Request öffnen ist bei lokalem DuckDB auch vertretbar — entscheide nach Messung, unter 2s-Richtwert bleiben).
- Der Build in dieser Story: `meta.coverage` und `meta.sources` als Kopien/Projektionen aus `data/raw/inventory/inventory.duckdb` (latest je Key), `meta.parameters` aus domain.yaml, `meta.findings` (Probe-Befunde) mitnehmen. `core`/`stats`/`ml` bleiben leere Namensräume mit Schema-Marker.
- Aktivierung in 1.4 direkt nach erfolgreichem Build-Schreiben; Story 1.5 schiebt das DQ-Gate genau zwischen Build und Aktivierung (Schnittstelle: activate() als eigener Schritt halten).
- Coverage-Stufe je (Quelle, Liga, Saison): Aggregation über die Kernfeld-Füllgrade (voll wenn alle Kernfelder ≥ voll-Grenze, fehlt wenn keine Daten, sonst teilweise) — Aggregationsregel im Build, nicht im Frontend.
- seed/-Kopie: Verzeichnis-Kopie des markierten Beispiel-Snapshots plus `seed/README.md` (Herkunft, Datum). Der aktuelle Bestand (ClubElo/ESPN-Inventur) ist klein genug fürs Repo.
- dev.sh-Hook: nur wenn `active.json` fehlt UND `seed/` einen Snapshot enthält; Meldung, was passiert.

## Verification

**Commands:**
- `uv run --package squadvector-core pytest core/ -q && uv run --package squadvector-pipeline pytest pipeline/ -q && uv run --package squadvector-api pytest api/ -q` -- expected: grün inkl. neuer Snapshot-Tests
- `DATA_DIR=$HOME/squadvector-data uv run squadvector-pipeline build` -- expected: Exit 0, neues Verzeichnis unter data/snapshots/, active.json zeigt darauf
- Abbruch-Szenario: Build mit injiziertem Fehler (Test) -- expected: active.json unverändert, kein halber Snapshot außerhalb .staging/
- `uv run squadvector-pipeline mark-example <version>` und Kopie nach seed/ -- expected: example.json korrekt
- Seed-Import gegen frisches TMP-DATA_DIR (`DATA_DIR=/tmp-ähnlicher ext4-Pfad im WSL-Home`) -- expected: Import + Aktivierung, API startet mit Daten
- Schema-Mismatch: Manifest-Kopie mit schema_version 99 -- expected: API-Antwort definiert deutsch, Aktivierung verweigert
- `cd web && npm run codegen && npm run build` -- expected: grün, Drift-Check ok
- dev.sh starten, curls: `/api/meta` (snapshot_id gesetzt, Stichtag), `/api/data/sources`, `/api/data/coverage` (Zeilen + parameters), Web `/daten` (Matrix im SSR/Client) -- expected: alles 200, deutsche Inhalte
- API-Stopp-Test entfällt (unverändert aus 1.2) -- Chip-Fehlerpfad besteht

**Manual checks (if no CLI):**
- Browser /daten: Matrix dreistufig sichtbar, Gapbox bei fehlenden Kombinationen, Chip zeigt Stichtag


## Auto Run Result

Status: done

**Umgesetzte Änderung:** Story 1.4 komplett — versionierter Snapshot als Datenbasis: Pipeline-Build in Staging (DuckDB mit core/stats/ml/meta, models/, manifest.json mit Stichtag je Quelle, Coverage, Schema-Version und globalem UTC-Stichtag), atomare Aktivierung über active.json (einziger Schreiber Pipeline-CLI, fcntl-Lock, fsync-gehärtet), example.json plus Seed-Import mit Schema/Manifest-Check und dev.sh-Hook, Retention mit Schutz für aktiv/Beispiel. API liest nur den aktiven Snapshot (Handle je Request, read-only, Schema-Mismatch definiert deutsch), jede Response trägt meta mit snapshot_id/cutoff, GET /api/data/sources und /api/data/coverage. Web: Datenstand-Chip mit globalem Stichtag, Daten-Bereich mit Quellen-Stichtagen und dreistufiger Coverage-Matrix (Grenzen aus configs/domain.yaml als meta.parameters), globale Query-Invalidierung bei Snapshot-Wechsel. Realer Snapshot 0002_20260712 aktiv, als Beispiel markiert und als seed/-Repo-Kopie abgelegt.

**Review-Befunde:** 24 Patches (1 high: Zeitzonen-Bug machte alle Quellen-Stichtage falsch — Konvention, Bestandskorrektur und Neubau; 6 medium, 17 low), 0 defer, 0 reject. Kein intent_gap, kein bad_spec.

**Verifikation:** pytest 27+72+14 grün (inkl. TZ-Roundtrip unter Europe/Berlin, Grenzfall-Aggregation, API-Verweigerungszustände, Retention-Schutz, Doppelstart-Lock), realer Build/mark-example/seed-import inkl. frischem DATA_DIR, Abbruch-Szenario ohne halben Aktiv-Zustand, Schema-Mismatch definiert, Codegen und Web-Build mit Drift-Check grün, API-Smoke konsistent mit Manifest (31 Kombinationen, voll 6/teilweise 25/fehlt 0).

**Restrisiken:** OS-Crash-Fenster zwischen Snapshot-rename und Pointer-Write bleibt theoretisch (beide einzeln gefsynct, API behandelt Inkonsistenz definiert). seed/-Binärdatei (~1,6 MB DuckDB) wächst die Repo-Historie bei jedem Seed-Refresh. Kein Commit (Projektregel).