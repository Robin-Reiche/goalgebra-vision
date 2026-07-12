---
title: 'Story 2.1: Spieldaten-Ingest und Tagesliste mit Datums-Navigation und Status-Filter'
type: 'feature'
created: '2026-07-12'
status: 'done'
baseline_revision: '9411f9e91461c5e2823d5e5f599c76d854f8c73e'
final_revision: 'de57d12c5aa32ffbbd8f4c71e6f03df231173aa4'
review_loop_iteration: 0
followup_review_recommended: true
context:
  - '{project-root}/studie/implementation-artifacts/epic-2-context.md'
warnings: []
---

<intent-contract>

## Intent

**Problem:** Die App hat keinen navigierbaren Spieltag: `core.game` kennt weder Anstoßzeit noch Ergebnis noch Spielstatus, es gibt keinen Games-Endpoint und `/spiele` ist ein Platzhalter.

**Approach:** Pipeline-Ingest erweitern (Kickoff UTC, Endstand, datenstand-first Status-Enum mit Minuten-Tupel, `core.competition` mit kuratierter Sortierung), darauf ein Tages-Endpoint mit Europe/Berlin-Bucketing und typisiertem Absence-Objekt, darauf die Tagesliste mit Datums-Navigation und Status-Filter.

## Boundaries & Constraints

**Always:**
- Status-Enum (`anstehend`, `live`, `beendet`) und Quell-Status-Mapping gehören dem `core`-Package (`squadvector_core`); Pipeline und API nutzen es nur. Beendet nur bei vorliegendem Endstand (inkl. Verlängerung/Elfmeterschießen), live nur bei ingestierten In-Spiel-Daten ohne End-/Sonderstatus, sonst anstehend, auch bei Anpfiff vor dem Snapshot-Stichtag. Sonderausgänge (Abbruch, Annullierung, Verlegung) nie live.
- Spielminute als Tupel (Periode, Minute, Zusatzminute), z. B. aus ESPN `displayClock` "90'+14'". NULL heißt unbekannt, nie 0.
- Anstoßzeiten UTC ISO-8601. Tages-Bucketing genau einmal in der API auf Europe/Berlin-Basis (stdlib `zoneinfo`).
- Kanonische Schlüssel: Transfermarkt-IDs, Wettbewerbe über kuratierte Codes. Kuratierte Anzeige-Sortierung in `configs/domain.yaml`, beim Build in `meta.parameters` des Snapshots geschrieben (Laufzeit liest nur den Snapshot); Unkonfiguriertes alphabetisch dahinter.
- Quell-Zugriff cache-first, sequenziell je Quelle, Rate Limits über bestehende `Throttle`/`BudgetGuard`; kein Re-Scraping vorhandener Spiele (Refresh nutzt die registrierte `EspnRefreshSource` aus Story 1.7 unverändert).
- Absence-Vertrag erstmals einführen, wiederverwendbar für Folge-Stories: pro Feld `data` ODER `absence {code: not_covered|below_threshold|source_failed|no_prediction, erklaerung: deutscher Text}`. Jede Response trägt `meta` mit snapshot_id und Datenstand.
- Frontend lädt ausschließlich über TanStack-Query-Hooks gegen `types.gen.ts`; Status/Spielminute nie aus der Systemuhr.
- Bestehende API-Muster übernehmen: sync-Endpoints, Envelope `XxxData`+`XxxResponse`, `_response_meta`, `_problem()` RFC-9457, definierte Verweigerung bei Alt-Snapshot (`CatalogException`), deutsche Texte.

**Block If:**
- Das ESPN-Roh-Schedule-JSON enthält weder Status- noch Score-Felder (dann ist live/beendet für die laufende Saison nicht datenbasiert ableitbar).
- Die Erweiterung von `core.game` lässt sich nicht ohne Bruch des bestehenden Mapping-Ingests (`mapping/run.py`-Phase) integrieren.

**Never:**
- Keine Spieldetail-Route und keine Zeilen-Links (kommt in Story 2.2). Kein Vorhersage-Badge (Epic 5), nur der Absence-Slot. Kein Live-Polling, keine neuen Quellen jenseits ESPN/Transfermarkt-Register, kein Scraping im Request-Pfad, keine Team-Farben, `rounded-full` nur für Filter-Chips.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Tag mit Spielen | GET /api/games?date=2026-05-09 | Spiele des Berlin-Tages, gruppiert je Wettbewerb, kuratierte Reihenfolge, je Zeile Kickoff/Status/Minute/Teams/Score | Kein Fehler |
| Tag ohne Spiele | Datum im Abdeckungszeitraum, 0 Spiele | `data` mit leerer Gruppenliste plus `juengster_spieltag` (jüngstes Datum mit Spielen im Snapshot) | Kein Fehler |
| Ungültiges Datum | `date=2026-13-99` oder fehlend ohne Default | 422 problem+json mit deutscher Meldung | RFC-9457 |
| Kein aktiver Snapshot | Pointer fehlt | `data: null`, `meta` mit data_status | Kein 500 |
| Alt-Snapshot | Snapshot ohne neue Spalten/Tabellen | Definierte Verweigerung mit Handlungsanleitung | `CatalogException`-Muster |
| Anpfiff vor Stichtag, keine In-Spiel-Daten | TM-Spiel ohne Endstand, Kickoff < cutoff | Status `anstehend`, nie fälschlich live | Kein Fehler |
| In-Spiel-Daten ohne Endstand | ESPN state=in, displayClock "45'+2'" | Status `live`, Minuten-Tupel (1, 45, 2) | Kein Fehler |
| Sonderstatus | ESPN abgebrochen/verlegt | Nie `live`; Mapping laut core-Enum | Kein Fehler |
| Kickoff unbekannt | TM-historisch (nur Datum) | Zeile ohne Uhrzeit, kickoff_utc NULL, nie 00:00 | Kein Fehler |
| Anstehendes Spiel, kein Modell | Tagesliste rendert Zeile | `vorhersage` als absence `no_prediction` mit Erklärtext, kein Badge, kein Fehler | Kein Fehler |

</intent-contract>

## Code Map

- `core/src/squadvector_core/` -- neues Modul `game_status.py`: Status-Enum, Minuten-Tupel, Quell-Status-Mapping (Eigentum core)
- `pipeline/src/squadvector_pipeline/mapping/ingest.py` -- bestehender core.game/club-Ingest (Z. 415ff.), hier erweitern; ESPN-Raw-Cache `$DATA_DIR/raw/data/espn/Schedule_*.json`, TM `raw/transfermarkt/games.csv.gz`, `competitions.csv` via R2-Route
- `pipeline/src/squadvector_pipeline/mapping/engine.py:527` -- `map_espn_games` (Join Datum+Club-IDs) für Kickoff/Status-Anreicherung
- `pipeline/src/squadvector_pipeline/snapshot/build.py` -- Build-Phasen, `meta.parameters`-Schreibweg
- `configs/domain.yaml` -- DQ-Targets deklarativ, neue Sektion Wettbewerbs-Sortierung
- `pipeline/src/squadvector_pipeline/refresh/sources.py:63` -- `EspnRefreshSource` (Story 1.7, unverändert nutzen)
- `api/src/squadvector_api/main.py` -- Endpoint-Muster (`get_data_coverage` Z. 568), `_response_meta`, `_problem`, `_as_utc_iso` Z. 471
- `api/tests/test_snapshot_api.py` -- `_make_snapshot()`-Fixture-Muster
- `web/src/lib/api/use-data.ts` -- `fetchApi`-Hook-Muster; `web/src/components/shell/datenstand-chip.tsx` -- `formatStichtag`
- `web/src/app/spiele/page.tsx` -- Platzhalter ersetzen; `web/src/app/daten/` -- Muster server page + colocated client components
- `web/src/components/empty-state.tsx` -- Gapbox/Leerzustand; `web/src/app/globals.css` -- Tokens (`--color-live`, `num`-Utility, Chips)

## Tasks & Acceptance

**Execution:**
- [x] `core/src/squadvector_core/game_status.py` -- Status-Enum, Minuten-Tupel-Parsing (displayClock), datenstand-first Ableitung aus (Endstand?, In-Spiel-Daten?, Quell-Sonderstatus) -- Eigentum laut AR-8
- [x] `core/tests/test_game_status.py` -- Unit-Tests der I/O-Matrix-Statusfälle inkl. Nachspielzeit-Parsing und Sonderausgängen
- [x] `pipeline/src/squadvector_pipeline/mapping/ingest.py` -- core.game um kickoff_utc, home/away_goals, status, minute_period/minute/minute_added erweitern (ESPN-Raw-JSON über bestehendes Spiel-Mapping, TM-Endstände historisch); `core.competition` (code, name, country, sort_order aus domain.yaml) anlegen -- ein Ingest, keine Paralleltabelle
- [x] `configs/domain.yaml` -- Sektion Wettbewerbs-Anzeige-Sortierung + DQ-Target `duplicates` für `core.competition`; Build schreibt Sortierung in `meta.parameters`
- [x] `pipeline/tests/test_mapping_ingest.py` (bzw. bestehende Datei erweitern) -- Ingest-Tests: NULL-Semantik, Status aus Fixtures, competition-Tabelle
- [x] `api/src/squadvector_api/main.py` -- Absence-Modell (wiederverwendbar) + GET /api/games?date= mit Berlin-Bucketing, Gruppierung/Sortierung aus meta.parameters, `juengster_spieltag`, Vorhersage-Absence je anstehendem Spiel
- [x] `api/tests/test_games_api.py` -- Endpoint-Tests laut I/O-Matrix (Fixture um Spiele/Wettbewerbe erweitern)
- [x] `web/` -- `npx shadcn add popover calendar` (Base-UI-Style base-nova); `npm run codegen` und beide Artefakte committen
- [x] `web/src/lib/api/use-games.ts` -- `useGames(date)`-Hook gegen generierte Typen, Query-Key `["games", date]`
- [x] `web/src/app/spiele/page.tsx` + colocated `tagesliste.tsx`, `datums-navigation.tsx`, `status-filter.tsx` -- Wochentabs (roving tabindex, Pfeiltasten), Kalender-Popover, Vor/Zurück, heute als Default, Status-Chips (sofort, kombinierbar, aktiv markiert), Liga-Header-Gruppen, Zeile mit Zeit bzw. Live-Punkt (`--color-live`) + Minute (`num`), Ergebnis, Datenstand-Zeile (`formatStichtag`), Leerzustand mit Aktion "Zum jüngsten Spieltag"
- [x] `web/src/components/skeleton.tsx` (oder colocated) -- Skeletons in Ziel-Geometrie der Tagesliste, Puls via CSS (reduced-motion-Kill-Switch greift)

**Acceptance Criteria:**
- Given ein frischer Snapshot-Build, when er durchläuft, then enthält er `core.competition` und das erweiterte `core.game` mit Status/Minute/Kickoff/Score datenstand-first, DQ-Gate grün
- Given die Tagesliste ohne Datumsangabe, when sie lädt, then ist heute (Europe/Berlin) vorausgewählt und Wochentabs/Kalender/Vor-Zurück wechseln das Datum, Wochentabs per Pfeiltasten
- Given Spiele mit gemischten Status, when ein Status-Chip gewählt wird, then filtert die Liste sofort clientseitig, Chip sichtbar aktiv, kombinierbar mit Datum
- Given die Antwort der API, when das Frontend rendert, then stammen Status und Minute ausschließlich aus der Response (kein `Date.now()`/`new Date()` zur Statusableitung im Feature-Code)
- Given ein Cold-Load, when Daten laden, then Skeletons in Ziel-Geometrie ohne Layout-Sprung
- Given `npm run build` und alle pytest-Suiten, when sie laufen, then grün inkl. Drift-Check

## Spec Change Log

## Review Triage Log

### 2026-07-12 — Review pass

- intent_gap: 0
- bad_spec: 0
- patch: 16 (high 0, medium 3, low 13)
- defer: 0
- reject: 5
- addressed_findings:
  - `[medium]` `[patch]` GET /api/games mit Extremdatum (0001-01-01) lief in OverflowError/500 — Bereichs-Guard 1900–2100 mit 422 problem+json ergänzt plus Test
  - `[medium]` `[patch]` ESPN-Duplikat-Dedupe "erstes Vorkommen gewinnt" konnte finale Scores/Status verwerfen — fortgeschrittenster status_state gewinnt (post > in > pre), zwei Tests
  - `[medium]` `[patch]` juengster_spieltag war MAX über alle Spiele inkl. zukünftiger Fixtures — auf den Datenstand (≤ Stichtag) begrenzt, Test ergänzt
  - `[low]` `[patch]` Leerzustands-Titel unterschied Kein-Snapshot und Verweigerung über snapshot_id (immer null) — Unterscheidung über data_status
  - `[low]` `[patch]` NULL-competition_id hätte Liga-Kopfzeile "None" erzeugt — definierte Gruppe "unbekannt"/"Unbekannter Wettbewerb", Test ergänzt
  - `[low]` `[patch]` display_order ohne Cross-Check gegen Register-Scope (Tippfehler versandet still) — harter SnapshotError bei Codes außerhalb
  - `[low]` `[patch]` De-Slug-Anzeige "Laliga" sichtbar falsch — optionales competitions.display_names in domain.yaml (ES1: LaLiga), Test ergänzt
  - `[low]` `[patch]` ESPN-Periode akzeptierte bool (True→1) und verwarf Floats — _parse_period analog _parse_score, Test ergänzt
  - `[low]` `[patch]` completed als String ("false" truthy) hätte Spiele fälschlich beendet — isinstance(bool)-Guard, Test ergänzt
  - `[low]` `[patch]` Unfug-Scores ("1e300") platzten als Int64-Überlauf im Frame-Bau — Schranke 0..999, Test ergänzt
  - `[low]` `[patch]` ESPN-Doppel-Mapping auf dieselbe canonical_id gewann still (letzter Eintrag) — deterministisch Erst-Eintrag plus Warnlog
  - `[low]` `[patch]` DST-Berlin-Tag (23h) und Parameters-ohne-competitions ungetestet — beide Tests ergänzt
  - `[low]` `[patch]` Bucketing-Näherung für kickoff-NULL-Spiele (Quell-Kalenderdatum = Berlin-Tag) undokumentiert — als bewusste Näherung kommentiert
  - `[low]` `[patch]` Home/End auf bereits gewähltem Randtag ließ das Fokus-Flag stehen (Fokus-Diebstahl beim nächsten Wechsel) — No-op-Guard
  - `[low]` `[patch]` Handlungs-Link "Zum Daten-Bereich" des alten Platzhalters war im Kein-Snapshot-Leerzustand entfallen — als hint wieder ergänzt
  - `[low]` `[patch]` addTage war ohne externen Nutzer exportiert — Export entfernt

## Design Notes

ESPN deckt laut Inventur nur GER-Bundesliga 2024/2025 voll ab: Kickoff-Uhrzeit, Live-Status und Minuten-Tupel existieren nur dort; alle TM-historischen Spiele haben kickoff_utc NULL und Status anstehend/beendet rein aus dem Endstand. Das ist erwartetes Verhalten, keine Lücke. Die Reihenfolge im Minuten-Tupel-Mapping: ESPN `status.period` → Periode, `displayClock` → Minute+Zusatz. `juengster_spieltag` = MAX(Berlin-Datum) über die Spiele im Datenstand (≤ Snapshot-Stichtag): zukünftige Fixtures sind nie der jüngste Spieltag.

## Verification

**Commands:**
- `uv run pytest core/ pipeline/ api/` -- expected: alle grün
- `uv run squadvector-pipeline build` -- expected: Build läuft durch, DQ-Gate ohne kritische Befunde, neuer Snapshot aktiviert
- `cd web && npm run codegen && npm run build` -- expected: kein Drift, Build grün
- `curl -s "http://localhost:8000/api/games?date=<Datum mit Spielen>"` -- expected: Gruppen in kuratierter Reihenfolge, meta.snapshot_id gesetzt

**Manual checks (if no CLI):**
- http://localhost:3001/spiele: heute vorausgewählt, Chips filtern sofort, Leerzustand mit Aktion bei leerem Datum, Skeletons ohne Layout-Sprung

## Auto Run Result

**Status:** done (Review-Pass mit 16 Patches, kein Loopback)

**Umgesetzte Änderung:** Spieldaten-Ingest (Kickoff UTC, Endstände, datenstand-first Status-Enum mit Minuten-Tupel im core-Package, `core.competition` mit kuratierter Sortierung und Namens-Overrides), Endpoint `GET /api/games` mit Europe/Berlin-Bucketing, kuratierter Gruppierung, `juengster_spieltag` (≤ Stichtag) und erstmaligem Absence-Vertrag (`no_prediction`), Tagesliste unter `/spiele` mit Wochentabs (roving tabindex), Kalender-Popover, Status-Chips, Skeletons, Leerzuständen und Datenstand-Zeile.

**Geänderte Dateien (Kern):**
- `core/src/squadvector_core/game_status.py` — Status-Enum, Minuten-Tupel-Parsing, datenstand-first Ableitung (neu)
- `pipeline/src/squadvector_pipeline/mapping/ingest.py` — core.game-Erweiterung, core.competition, ESPN-Status/Score-Parsing mit Duplikat-Rangfolge
- `pipeline/src/squadvector_pipeline/mapping/run.py` — Spiel-Anreicherung verdrahtet, Kollisions-Guard
- `pipeline/src/squadvector_pipeline/snapshot/build.py` — competitions-Validierung (display_order/display_names, Register-Cross-Check), meta.parameters
- `configs/domain.yaml` — competitions-Sektion (display_order, display_names), DQ-Target core.competition
- `api/src/squadvector_api/main.py` — GET /api/games, Absence-Modell, Datums-Guard, Berlin-Bucketing
- `web/src/app/spiele/` — page, tagesliste, datums-navigation, status-filter (neu); `web/src/lib/api/use-games.ts`, `web/src/components/skeleton.tsx`, shadcn popover/calendar
- Tests: `core/tests/test_game_status.py`, `api/tests/test_games_api.py` (neu), Erweiterungen in `pipeline/tests/`; `pipeline/tests/snapshot_fixtures.py` (Baseline-Fix: conftest-Modul-Kollision)

**Review-Befunde:** 16 Patches angewendet (3 medium, 13 low), 0 deferred, 5 rejected (u. a. Snapshot-Invalidierung existiert bereits global, date-fns ist deklarierte shadcn-Dependency). Details im Review Triage Log.

**Verifikation:** `uv run pytest core/ pipeline/ api/` 403 passed; `uv run squadvector-pipeline build` Snapshot 0013_20260712 aktiviert, DQ-Gate bestanden; `npm run codegen`/`npm run build` grün mit Drift-Check ok; Live-Checks auf :8000 (Gruppierung kuratiert, LaLiga-Name, 422 bei Extremdatum) und :3001/spiele (Screenshot: heute vorausgewählt, Chips, Leerzustand mit Aktion, Datenstand-Zeile).

**Restrisiken:** ESPN deckt nur GER-Bundesliga 2024/2025 ab, Live-Status/Minute existieren nur dort (erwartet, per Inventur). Bucketing TM-historischer Spiele nutzt das Quell-Kalenderdatum als Berlin-Näherung (kommentiert). Web-Datums-/Filterlogik bleibt ohne Unit-Tests, solange keine Web-Test-Infrastruktur existiert (bereits im Deferred-Work-Ledger aus Story 1.2).
