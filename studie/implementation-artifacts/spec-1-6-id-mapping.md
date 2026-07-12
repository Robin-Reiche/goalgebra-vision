---
title: 'Story 1.6: Quellenübergreifendes ID-Mapping mit Prüf-Queue'
type: 'feature'
created: '2026-07-12'
status: 'done'
review_loop_iteration: 0
baseline_revision: 'NO_VCS (Hash-Manifest: scratchpad baseline-1-6.txt, chmod 444)'
final_revision: 'NO_VCS'
followup_review_recommended: true
context:
  - '{project-root}/studie/implementation-artifacts/epic-1-context.md'
  - '{project-root}/studie/planning-artifacts/architecture/architecture-wbs_final_project-2026-07-10/ARCHITECTURE-SPINE.md'
  - '{project-root}/docs/daten-katalog.md'
warnings: [oversized]
---

<intent-contract>

## Intent

**Problem:** Daten verschiedener Quellen hängen an quelleigenen IDs. Ohne kanonisches Register mit Mapping sind Joins unmöglich, und ohne Prüf-Queue entscheidet niemand die Zweifelsfälle.

**Approach:** Der Build ingestiert das Transfermarkt-Basisregister (Spieler, Vereine, Spiele der Ziel-Ligen) als kanonischen Anker (core-Register mit Transfermarkt-IDs), spiegelt reep als Mapping-Brücke und mappt die zweite reale Quelle (ESPN aus dem Cache): Mapping-Ressourcen zuerst, Fuzzy (Name, Geburtsdatum, Verein) nur als konservativer Fallback mit Schwellen aus domain.yaml. Unsichere Fälle landen in der Prüf-Queue; Entscheidungen speichert die API append-only im neuen Nutzer-Store `data/app.db` (Schema und Migrationskette in core), die Pipeline liest sie read-only als Rückkanal und sie überstimmen alles. Mapping-Report je Quellenpaar inklusive gezogener Auto-Match-Stichprobe (≥ 50) als App-View, Queue und Report als Overlay aus Snapshot plus Nutzer-Store.

## Boundaries & Constraints

**Always:**
- Kanonische IDs sind Transfermarkt-IDs (player_id, club_id, game_id), stabil über Rebuilds, URL-tauglich. Wettbewerbe über die kuratierten Codes, Saisons als Startjahr-Integer (AD-3).
- Mapping-Reihenfolge bindend: Nutzer-Entscheidungen (Store) > Mapping-Ressourcen (reep) > Fuzzy-Fallback. Fuzzy-Schwellen in `configs/domain.yaml` (auto ≥ 0.92, review ≥ 0.80, darunter unmatched — Spine-Startwerte). Unmappbares bleibt unmatched und hängt an keiner Entität.
- Mapping-Tabellen im Snapshot-`core` mit Match-Status-Enum auto/review/manual/unmatched je Quell-Entität; jede stats-Zeile trägt ihre Herkunft.
- Nutzer-Store `data/app.db` (SQLite): Schema samt Migrationskette in `core` (PRAGMA user_version), NUR die API legt an und migriert, einziger Schreiber ist die API. Entscheidungen append-only mit rebuild-stabilem Schlüssel (source, source_entity_id, entity_type) → kanonische ID oder rejected, Audit-Trail (Zeitpunkt, Aktion), jüngste Entscheidung gewinnt. Die Pipeline liest den Store read-only über den core-Reader, bricht bei unbekannter user_version mit Befund ab und behandelt fehlende/leere app.db als definierten leeren Rückkanal.
- Queue und Report rendern als Overlay aus Snapshot plus Nutzer-Store: entschiedene Fälle verschwinden sofort aus der Queue und stehen im Report als entschieden mit Vermerk "greift ab nächstem Build". Snapshot-Daten selbst ändern sich erst beim Rebuild.
- reep-Regeln aus dem Katalog: CSV mit `dtype=str, keep_default_na=False` laden, auf `type == 'player'` filtern vor Spieler-Joins, Spiegel versioniert unter `data/raw/reep/`.
- Ingest-Scope real: Transfermarkt players/clubs/games (verprobte R2/Dataset-Route, gefiltert auf Ziel-Wettbewerbe GB1/ES1/L1/IT1/FR1/L2/L3 und Saisons ≥ 2021) nach `data/raw/transfermarkt/` und in den Snapshot (core-Register, stats-Herkunftstabellen). ESPN-Teams und -Spiele aus dem vorhandenen Cache als zweite gemappte Quelle (Spiele über den soccerdata-game-Index Datum+Teams, Teams über reep/Fuzzy).
- Auto-Match-Stichprobe: je Quellenpaar mindestens 50 zufällige Auto-Matches (deterministischer Seed aus snapshot_id) als Queue-Einträge vom Typ audit_sample; der Report weist Umfang, Ziehungsdatum und Fehlmatch-Quote aus (Quote = abgelehnte/entschiedene Stichproben-Fälle, "Prüfung ausstehend" solange unentschieden). Bei weniger als 50 Auto-Matches: alle plus Ausweis des Umfangs.
- UI (Daten-Bereich, neue Sektionen): Prüf-Queue mit Quellenwerten nebeneinander, "weicht ab"-Wortlabel, gestricheltes Tag für nicht abgedeckte Quellen, Aktionen bestätigen/ablehnen/manuell zuordnen, Wirkung sofort mit Vermerk, aria-live-Ansage je Speichern, vollständige Tastatur-Bedienbarkeit. Leerzustand definiert. Deutsche Texte aus dem Backend, wo fachlich (Statuslabels, Vermerke).
- API-Endpoints englisch kebab-case: `GET /api/mapping/queue`, `POST /api/mapping/decisions`, `GET /api/mapping/report`.
- Rate-Disziplin: Neue Downloads nur R2/GitHub-Raw (je Datei 1 Request), keine Scraping-Läufe, keine Browser-Quellen.
- Niemals `git commit` oder `git push`.

**Block If:**
- Die Transfermarkt-Dataset-Route (R2) oder reep (GitHub Raw) ist nicht erreichbar — ohne Anker-Register ist die Story nicht sinnvoll implementierbar.

**Never:**
- Keine Jobs/kein Refresh (1.7) — Mapping läuft im synchronen Build. Kein CV, keine News.
- Keine Löschung oder Mutation bestehender Store-Zeilen (append-only, Widerruf = neue Entscheidung).
- Kein Understat/WhoScored/Sofascore-Mapping in dieser Iteration (Quellen ohne ingestierte Entitäten) — die Mechanik ist generisch, weitere Quellen docken beim jeweiligen Ingest an.
- Keine Vorwegnahme der Spieler-Suche oder Fach-Views (Epic 2/3) — das Register dient hier nur Mapping, Queue und Report.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Build mit Mapping | TM-Register + reep + ESPN-Cache | core-Register + source_maps mit auto/review/manual/unmatched, Report-Tabellen, Stichprobe gezogen | No error expected |
| Sicherer Fall | reep-Brücke eindeutig | Status auto, kein Queue-Eintrag (außer ggf. als Stichprobe) | No error expected |
| Unsicherer Fall | Fuzzy zwischen review- und auto-Schwelle | Queue-Eintrag mit Kandidat, Status review | No error expected |
| Unmappbar | Kein Kandidat über review-Schwelle | unmatched, hängt an keiner Entität, zählt im Report | No error expected |
| Entscheidung | POST decision (bestätigen/ablehnen/manuell) | Append-only-Zeile in app.db mit Audit, Queue-Eintrag verschwindet sofort, Vermerk "greift ab nächstem Build" | Ungültige Ziel-ID → 422 problem+json deutsch |
| Rückkanal | Nächster Build nach Entscheidungen | Entscheidung überstimmt reep/Fuzzy, Fall erscheint nicht erneut in der Queue | No error expected |
| Store fehlt | Pipeline-Build ohne app.db | Definierter leerer Rückkanal, kein Fehler | No error expected |
| Store zu neu | app.db user_version > core-Kette | Pipeline bricht mit deutschem Befund ab | Kein Traceback |
| Doppel-Entscheidung | Zwei Entscheidungen zum selben Schlüssel | Jüngste gewinnt (Overlay wie Rückkanal), beide im Audit | No error expected |
| Leere Queue | Alles entschieden/sicher | Erklärender Leerzustand | No error expected |
| Kein Snapshot | Queue/Report ohne aktiven Snapshot | data null, definierte Meldung (bestehendes Muster) | Kein 500 |

</intent-contract>

## Code Map

Bestand (erweitern):

- `configs/domain.yaml` — mapping-Sektion: Fuzzy-Schwellen (auto 0.92, review 0.80), Stichproben-Mindestumfang 50
- `configs/inventory.yaml` — bleibt; Transfermarkt-Downloads laufen über den bestehenden transfermarkt-Adapter-Pfad (R2), erweitert um players/clubs
- `core/src/squadvector_core/` — NEU `userstore.py`: app.db-Schema (Tabelle mapping_decisions), Migrationskette (user_version), read-only-Reader für die Pipeline, Writer-Helfer für die API
- `pipeline/src/squadvector_pipeline/snapshot/build.py` — Ingest-Schritt (TM-Register, reep-Spiegel, ESPN-Entitäten) und Mapping-Schritt vor dem DQ-Gate
- `api/src/squadvector_api/main.py` — Queue/Decisions/Report-Endpoints, app.db-Anlage/Migration beim Start
- `web/src/app/daten/daten-uebersicht.tsx` + `use-data.ts` — Sektionen Prüf-Queue und Mapping-Report
- Codegen-Artefakte

Neu:

- `pipeline/src/squadvector_pipeline/mapping/{__init__,ingest,engine,report}.py` — TM/reep/ESPN-Ingest in Roh-Ablage und Snapshot, Mapping-Engine (Store > reep > Fuzzy mit rapidfuzz), Report-Tabellen (je Quellenpaar: Match-Rate, Anteile, Stichprobe)
- `web/src/app/daten/pruef-queue.tsx` — Queue-Sektion (Client Component, Mutations)
- `pipeline/tests/test_mapping_*.py`, `core/tests/test_userstore.py`, `api/tests/test_mapping_api.py`

## Tasks & Acceptance

**Execution:**
- [x] `configs/domain.yaml` -- mapping-Sektion (Schwellen, Stichprobenumfang), Validierung analog dq -- AR-13
- [x] `core/.../userstore.py` + Tests -- Schema mapping_decisions (id, entity_type, source, source_entity_id, action bestätigt/abgelehnt/manuell, canonical_id nullable, created_at UTC, decided_by 'app'), Migrationskette user_version=1, API-Writer, Pipeline-Reader (read-only, fehlend = leer, zu neu = Befund) -- AR-6
- [x] `pipeline/.../mapping/ingest.py` -- TM players/clubs/games (R2-Route, Filter Ziel-Wettbewerbe/Saisons) nach data/raw/transfermarkt/ und als core-Register + stats-Tabellen in den Staging-Snapshot; reep-Spiegel nach data/raw/reep/ (dtype=str, type-Filter); ESPN-Entitäten aus Cache -- AR-4, AR-5
- [x] `pipeline/.../mapping/engine.py` -- Reihenfolge Store > reep > Fuzzy (rapidfuzz: Name normalisiert, Geburtsdatum, Verein), Match-Status-Enum, source_map-Tabellen (player/club/game), game-Mapping über Datum+gemappte Teams, unmatched bleibt unmatched -- FR-46, AR-5, AR-13
- [x] `pipeline/.../mapping/report.py` -- je Quellenpaar Match-Rate, Auto-/Manuell-/Unmatched-Anteile, Stichproben-Ziehung (deterministischer Seed, ≥ 50 oder alle) als meta-Tabellen; Stichproben-Fälle als Queue-Einträge Typ audit_sample -- FR-46, AR-16
- [x] `build.py`-Integration -- Ingest + Mapping vor dem DQ-Gate, Manifest um Mapping-Zusammenfassung, DQ-Duplikat-Check-Targets um core-Register ergänzen -- AR-3
- [x] `api/` -- app.db-Anlage/Migration beim Start; `GET /api/mapping/queue` (offene review- und audit_sample-Fälle als Overlay, Quellenwerte nebeneinander inkl. "weicht ab"-Flags und nicht-abgedeckt-Markern), `POST /api/mapping/decisions` (Validierung: bekannter Fall, gültige Ziel-ID bei manuell; append-only), `GET /api/mapping/report` (inkl. Stichproben-Feldern und Entschieden-Vermerken); Tests -- AR-6, AR-11, FR-46
- [x] Codegen + `web/` -- Queue-Sektion (Fälle mit Quellenwerten nebeneinander, drei Aktionen als Buttons, Tastatur-bedienbar, aria-live-Ansage je Speichern, sofortige Entfernung mit Vermerk) und Report-Sektion (Quellenpaar-Tabelle, Stichproben-Status), Leerzustände -- UX-DR20, UX-DR16, UX-DR14
- [x] Realer Build-Lauf -- TM+reep-Download (wenige Requests), Mapping läuft, Snapshot aktiviert, Queue real befüllt (review-Fälle und Stichprobe) -- FR-46
- [x] Rückkanal-Beweis -- eine Entscheidung per API speichern, erneuter Build: Entscheidung überstimmt, Fall nicht erneut in Queue -- AR-6
- [x] Verifikation -- Commands unten -- Testable-Standard

**Acceptance Criteria:**
- Given Roh-Daten mehrerer Quellen im Build, when das Mapping läuft, then greifen Mapping-Ressourcen zuerst und Fuzzy (Name, Geburtsdatum, Verein) nur als konservativer Fallback mit Schwellen aus configs/domain.yaml, kanonische IDs sind Transfermarkt-IDs (stabil, URL-tauglich) und Unmappbares bleibt unmatched (FR-46, AR-5, AR-13).
- Given ein Mapping-Lauf mit unsicheren Kandidaten, when der Build abschließt, then landen unsichere Fälle in der Prüf-Queue und sichere werden ohne Interaktion gemappt (FR-46).
- Given offene Fälle, when ein Analyst einen Fall öffnet, then stehen Quellenwerte nebeneinander mit "weicht ab"-Wortlabel und gestricheltem Tag für nicht abgedeckte Quellen, die Aktionen bestätigen/ablehnen/manuell zuordnen wirken sofort mit Vermerk "greift ab nächstem Build", jedes Speichern wird per aria-live angesagt und alles ist per Tastatur bedienbar (UX-DR20, UX-DR16, FR-46).
- Given eine Entscheidung, when die API speichert, then landet sie append-only mit rebuild-stabilem Schlüssel und Audit-Trail in data/app.db, die API ist einziger Schreiber, Schema/Migrationskette in core, nur die API migriert (AR-6).
- Given gespeicherte Entscheidungen, when der nächste Build läuft, then liest die Pipeline den Store read-only, Entscheidungen überstimmen reep und Fuzzy, entschiedene Fälle erscheinen nicht erneut (AR-6).
- Given ein abgeschlossener Mapping-Lauf, when der Mapping-Report öffnet, then zeigt er je Quellenpaar Match-Rate, Auto-/Manuell-/Unmatched-Anteile und die dokumentierte Stichproben-Prüfung (≥ 50 zufällige Auto-Matches, Umfang, Datum, Fehlmatch-Quote) als App-View im Overlay aus Snapshot und Store (FR-46, AR-16, AR-6).
- Given eine leere Queue, when sie öffnet, then erscheint der definierte Leerzustand (UX-DR14).

## Spec Change Log

## Review Triage Log

### 2026-07-12 — Review pass
- intent_gap: 0
- bad_spec: 0
- patch: 24: (high 1, medium 10, low 13)
- defer: 1: (high 0, medium 1, low 0)
- reject: 1
- addressed_findings:
  - `[high]` `[patch]` Nutzer-Store-Migration war nicht atomar (Crash zwischen CREATE TABLE und PRAGMA hätte den Store dauerhaft unbrauchbar gemacht, Parallel-Start-Race) — BEGIN IMMEDIATE mit Re-Check, idempotente DDL, Crash-Reparatur-Tests
  - `[medium]` `[patch]` Store-Härtung (sqlite3.Error → definierte Zustände statt 500, append-only-Trigger DB-seitig, Eingabe-Validierung)
  - `[medium]` `[patch]` GET-Endpoints öffneten den Store im Schreibmodus — strikt read-only-Reader
  - `[medium]` `[patch]` Store-Entscheidungen auf entfallene Register-IDs erzeugten dangling references — Validierung, orphaned-Zähler im Manifest
  - `[medium]` `[patch]` Fuzzy: leere Namen matchten mit Score 1.0, kein Margin-Guard, DOB-Formatvergleich hart — Guards, mapping.fuzzy.margin, tolerantes Datums-Parsen mit 1900-Platzhalter
  - `[medium]` `[patch]` reep-Match-Rate war konstruktionsbedingt immer 1,0 — Semantik auf Register-Nenner gedreht (real jetzt 0,85 Spieler / 0,99 Vereine), reep-Dedupe
  - `[medium]` `[patch]` Ingest-Dedupe neutralisierte das DQ-Duplikat-Gate unsichtbar — Duplikat-Zähler in Log und Manifest
  - `[medium]` `[patch]` Register-Scope (Wettbewerbe, Mindest-Saison) hart im Code — nach domain.yaml (AD-9)
  - `[medium]` `[patch]` Ingest-Fehlerpfade (zlib/NoDataError/Typ-Drift/leerer Filter/ESPN-Struktur, korrupter Cache blieb dauerhaft) — deutsche SnapshotErrors, Cache-Invalidierung, ambiguity-Guard im Game-Join
  - `[medium]` `[patch]` Queue-UI: globale Sperre aber nicht doppelklickfest, kein Fokus-Management, aria-live-Wiederholungen stumm, unbegrenztes Rendering — Busy je Fall, Fokus auf Sektions-Heading, nummerierte Ansagen, API-Pagination (limit/offset, offene_gesamt)
  - `[low]` `[patch]` 13 weitere (422-Präzisierungen, Fehlmatch-Quote bei manuell==Kandidat, audit-Provenienz bleibt auto, Envelope-Check erweitert, sample_size-0-Status, no_network-Guards, Docstring/Offline-Meldung u. a.)
- Defer: Register-Refresh-Pfad (Cache-first lädt nie neu) gehört zur Refresh-Story 1.7. Reject: Netz-Bedarf beim Erst-Ingest ist cache-first by design.

## Design Notes

- Namens-Normalisierung fürs Fuzzy: casefold, Diakritika-Fold (unicodedata NFD, combining strippen), Sonderzeichen raus — dieselbe Normalisierung wird später der Suchindex nutzen (AD-5), lebt darum in core.
- Fuzzy-Score: gewichteter Mix aus Namens-Ähnlichkeit (rapidfuzz token_sort_ratio), Geburtsdatums-Gleichheit (hart: Mismatch disqualifiziert, fehlend = neutral) und Vereins-Kontext (Bonus). Gewichte in domain.yaml (justierbar), Score normalisiert [0,1].
- ESPN-game-Mapping über den soccerdata-game-Index (Datum + normalisierte Teamnamen) gegen TM-games — das ist die Katalog-Join-Strategie, kein Fuzzy nötig; ungejointe Spiele unmatched.
- Queue-Overlay-SQL: review/audit_sample-Fälle aus dem Snapshot LEFT JOIN Store-Entscheidungen (jüngste je Schlüssel), WHERE decision IS NULL. Report zählt entschiedene mit Vermerk.
- audit_sample-Entscheidungen: bestätigen = Match korrekt, ablehnen = Fehlmatch (zählt in die Quote), manuell = Fehlmatch mit Korrektur.
- app.db liegt unter DATA_DIR (ext4-Guard aus core greift). API legt sie beim Startup an (lifespan), Tests mit Temp-DATA_DIR (bestehendes conftest-Muster).
- rapidfuzz als pipeline-Dependency (nicht api — die API rechnet kein Fuzzy).
- Transfermarkt-R2-Downloads atomar (.part → rename, bestehendes Muster aus den Probes), Dateien versioniert unter data/raw/transfermarkt/ mit Datenstand im Manifest (AD-2: eingefrorene Quell-Stände referenziert).
- Die /daten-Seite bekommt mit Queue und Report ihre letzten beiden Sektionen dieser Baustufe; wird die Seite unhandlich, ist eine Anker-Subnav der Nachbesserungs-Auslöser (Kommentar im Code).

## Verification

**Commands:**
- `uv run --package squadvector-core pytest core/ -q && uv run --package squadvector-pipeline pytest pipeline/ -q && uv run --package squadvector-api pytest api/ -q` -- expected: grün inkl. userstore-, engine-, overlay-, API-Tests
- `DATA_DIR=$HOME/squadvector-data uv run squadvector-pipeline build` -- expected: Ingest + Mapping laufen, Gate bestanden, Snapshot aktiviert, Manifest mit Mapping-Zusammenfassung
- DuckDB-Checks: core.player/club/game befüllt (Ziel-Ligen), source_maps mit Status-Verteilung, meta-Report-Tabellen vorhanden -- expected: plausible Zahlen, dokumentieren
- API-Smoke (freier Port): `GET /api/mapping/queue` (Fälle mit Quellenwerten), `POST /api/mapping/decisions` (ein realer Fall), erneut queue (Fall weg), `GET /api/mapping/report` (Stichprobe ausgewiesen) -- expected: 200, deutsch, Vermerk
- Rückkanal: erneuter `build`, danach Report/Queue -- expected: Entscheidung überstimmt, Fall nicht erneut offen
- `cd web && npm run codegen && npm run build` -- expected: grün, Drift-Check ok
- Web-Smoke: /daten enthält Queue- und Report-Sektion (Client-Bundle-Marker) -- expected: sichtbar

**Manual checks (if no CLI):**
- Queue im Browser: Tab-Reihenfolge über Fall-Aktionen, aria-live-Region vorhanden (SSR-Grep als Ersatz), "weicht ab"-Label bei divergenten Quellenwerten


## Auto Run Result

Status: done

**Umgesetzte Änderung:** Story 1.6 komplett — quellenübergreifendes ID-Mapping: Transfermarkt-Register als kanonischer Anker (6414 Spieler, 176 Vereine, 8908 Spiele der Ziel-Ligen, Scope aus domain.yaml), reep-Spiegel als Mapping-Brücke, ESPN als zweite gemappte Quelle (Fuzzy mit Margin- und Leerlauf-Guards, game-Index-Join mit Ambiguitäts-Schutz). Nutzer-Store data/app.db mit atomarer Migrationskette in core (append-only per DB-Trigger, nur die API schreibt), Prüf-Queue und Mapping-Report als Overlay (API paginiert, UI mit aria-live, Fokus-Management, drei Aktionen), Auto-Match-Stichprobe (2×50, deterministischer Seed) als audit_sample-Fälle. Rückkanal real bewiesen: gespeicherte St.-Pauli-Entscheidung überstimmt Fuzzy im Folge-Build und hob die Spiel-Match-Rate von 0,43 auf 0,51. Aktiver Snapshot 0007_20260712.

**Review-Befunde:** 24 Patches (1 high: nicht-atomare Store-Migration; 10 medium, 13 low), 1 defer (Register-Refresh → Story 1.7), 1 reject. Kein intent_gap, kein bad_spec.

**Verifikation:** pytest 47+179+39 grün, realer Build mit decisions_applied/orphaned und Duplikat-Zählern im Manifest, API-Smoke gegen Scratch-Kopie (Pagination, 422-Pfade, neue reep-Raten 0,85/0,99), Codegen und Web-Build mit Drift-Check grün, keine neuen Quell-Requests (alles Cache).

**Restrisiken:** Spieler-Fuzzy läuft real erst mit der nächsten Spieler-liefernden Quelle (generisch implementiert, synthetisch getestet). L2/L3 fehlen im Transfermarkt-Dataset-Stand (Filter greift leer) — Inventur-Befund für die Feld-/Quellenauswahl. app.db migriert beim nächsten echten API-Start designgemäß auf v2 (Trigger). Kein Commit (Projektregel).