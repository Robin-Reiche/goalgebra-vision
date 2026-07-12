---
title: 'Story 1.1: Projekt-Fundament mit Token-Theme und API-Vertragskette'
type: 'feature'
created: '2026-07-11'
status: 'done'
review_loop_iteration: 0
baseline_revision: 'NO_VCS'
final_revision: 'NO_VCS'
followup_review_recommended: true
context:
  - '{project-root}/studie/implementation-artifacts/epic-1-context.md'
  - '{project-root}/studie/planning-artifacts/ux-designs/ux-wbs_final_project-2026-07-10/DESIGN.md'
  - '{project-root}/studie/planning-artifacts/architecture/architecture-wbs_final_project-2026-07-10/ARCHITECTURE-SPINE.md'
warnings: [oversized]
---

<intent-contract>

## Intent

**Problem:** SquadVector ist Greenfield ohne eine Zeile Code. Jede Folge-Story braucht ein konsistentes, typsicheres, offline-fähiges Fundament: Monorepo, Token-Theme und eine Vertragskette, die API und Frontend typfest verbindet.

**Approach:** uv-Workspace (core, pipeline, api) plus Next.js-16-Web mit Tailwind-4-`@theme`-Token aus DESIGN.md, FastAPI mit Health-/Meta-Endpoint und RFC-9457-Fehlern, OpenAPI→TypeScript-Codegen mit Drift-Bruch im Web-Build, alles startbar über genau ein Script.

## Boundaries & Constraints

**Always:**
- Stack-Versionen bindend laut Spine: Python 3.11, uv 0.11.x, FastAPI 0.139.x, Pydantic 2.13.x, Next.js 16.2.x, React 19.2.x, TypeScript 5.x, Tailwind 4.3.x (CSS-first), shadcn CLI v4, TanStack Query 5.101.x.
- Verzeichnisse laut Structural Seed: `core/`, `pipeline/`, `api/`, `web/`, `configs/`, `scripts/`. `data/` liegt via `DATA_DIR` (.env) auf ext4 im WSL-Home, nie unter `/mnt/*`; Default `$HOME/squadvector-data`.
- OpenAPI wird statisch aus dem FastAPI-App-Objekt exportiert (ohne laufenden Server) und liegt versioniert im Repo-Baum.
- Frontend-Daten nur über TanStack-Query-Hooks gegen generierte Typen, `/api/*`-Rewrite auf `:8000` (ein Origin, kein CORS). Server Components bleiben statische Shells.
- Alle Assets im Repo gebündelt (Inter Variable via `next/font/local`), keine Laufzeit-Requests außer `/api/*`, kein CDN.
- Fachliche Texte deutsch aus dem Backend, `meta` mit `snapshot_id` (hier: null, definierter Zustand "Kein Snapshot aktiv") in jeder Response.
- `git init` mit `.gitignore` ja, aber niemals `git commit` oder `git push` (macht Robin selbst).

**Block If:**
- Eine bindende Stack-Version ist in der Registry nicht auflösbar (z. B. Next 16.2.x oder FastAPI 0.139.x existiert nicht) — nicht stillschweigend eine andere Major/Minor nehmen.
- Inter-Variable-Fontdatei ist aus keiner legitimen Quelle beschaffbar (OFL-Lizenz beilegen).

**Never:**
- Keine App-Shell, Sidebar, Navigation oder Suche (Story 1.2). Keine Datenlogik, Snapshots, DuckDB, Jobs oder Nutzer-Store (Stories 1.3 bis 1.7). Kein `domain.yaml`-Inhalt erfinden — `configs/` bleibt leeres Verzeichnis mit `.gitkeep`.
- Kein Docker, keine Auth, keine Secrets, kein CORS-Middleware-Setup, kein WebSocket.
- Keine Theme-spezifischen Komponenten-Selektoren; Umschaltung ausschließlich über `data-theme` am `html`.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Start frisch | `scripts/dev.sh` auf frischem Checkout | uvicorn :8000 und next dev :3000 laufen, `DATA_DIR` wird angelegt | No error expected |
| DATA_DIR auf /mnt | `DATA_DIR=/mnt/c/...` in .env | Script bricht vor Prozessstart ab | Deutsche Klartext-Meldung mit Grund (ext4-Pflicht) |
| Meta-Abruf | `GET /api/meta` | 200, typisierte Response, `snapshot_id: null` als definierter Zustand | Kein 500 ohne Snapshot |
| Unbekannter Pfad | `GET /api/gibtesnicht` | 404 | RFC-9457 `application/problem+json` |
| Schema-Drift | Pydantic-Response-Modell geändert, Typen nicht regeneriert | `web`-Build schlägt fehl | Drift-Check-Fehler benennt Regenerier-Befehl |
| Offline | Internet getrennt, App gestartet | Grundgerüst rendert vollständig, nur `/api/*`-Requests | No error expected |

</intent-contract>

## Code Map

Greenfield — Projekt-Root `/mnt/c/dev/wbs_final_project/` enthält nur Planungsartefakte (`_werkzeug*`, `docs/`, `design-artifacts/`, `downloaded_files/` — nicht anfassen). Alles Folgende wird neu angelegt:

- `pyproject.toml` — uv-Workspace-Root, members core/pipeline/api, Python `>=3.11,<3.12`
- `core/` — Paket `squadvector_core`: Schema-Versions-Konstante (`SNAPSHOT_SCHEMA_VERSION = 1`), Config-Loader-Stub für `DATA_DIR`
- `api/` — Paket `squadvector_api`: FastAPI-App, `GET /api/meta`, problem+json-Handler, `export_openapi.py`
- `api/openapi.json` — committeter Schema-Export (Codegen-Quelle)
- `pipeline/` — Paket `squadvector_pipeline`: CLI-Entrypoint mit `--help` (Stub für spätere Subcommands)
- `web/` — Next.js 16 App Router; `next.config.ts` (Rewrite), `src/app/globals.css` (`@theme`), `src/app/layout.tsx` (Font, Theme-Inline-Script), `src/app/page.tsx` (Meta-Anzeige), `src/lib/api/` (generierte Typen + Query-Hook)
- `scripts/dev.sh` — das eine Start-Script
- `.env.example`, `.gitignore`, `README.md` — Voraussetzungen (WSL2, uv, Node ≥ 20.9), Setup-Schritte

## Tasks & Acceptance

**Execution:**
- [x] `.gitignore` + `git init` + `README.md` + `.env.example` -- Repo-Basics, dokumentierte Voraussetzungen, `DATA_DIR`-Doku -- Given-Voraussetzung aller ACs
- [x] `pyproject.toml` + `core/` + `pipeline/` + `api/` -- uv-Workspace mit drei Members, je Member `pytest` mit mindestens einem echten Beispieltest (core: Schema-Konstante, pipeline: CLI `--help` Exit 0, api: `GET /api/meta` via TestClient) -- AR-1, AR-18
- [x] `api/` -- `GET /api/meta` mit Pydantic-Response (`meta.snapshot_id` nullable, App-Version, Schema-Version aus core), Exception-Handler für RFC-9457 problem+json auf 404/422/500 -- AR-11, AR-17
- [x] `api/export_openapi.py` -- statischer OpenAPI-Export aus dem App-Objekt nach `api/openapi.json` -- AR-11
- [x] `web/` -- Next 16.2.x scaffolden (App Router, TS), Tailwind 4.3.x CSS-first, shadcn CLI v4 init, TanStack-Query-Provider als Client-Boundary -- AR-1
- [x] `web/src/app/globals.css` -- alle DESIGN.md-Token (Flächen-Leiter, Text-Stufen, Akzent, SV-Rating-Skala mit -text-Token, Status-Rollen, Heatmap-Thermik, Pitch, Typografie-Rollen, Radius-Band, Spacing-Leiter) genau einmal als `@theme`-Block, Light-Werte via `data-theme`-Override, shadcn-Variablen auf Token gemappt -- UX-DR1
- [x] `web/src/app/layout.tsx` -- Inter Variable via `next/font/local` (Fontdatei + OFL ins Repo), Inline-Script setzt `data-theme` (Dark-Default, localStorage-Präferenz) vor dem ersten Paint, `lang="de"` -- UX-DR1, UX-DR19
- [x] Codegen-Kette -- genau ein Befehl (`npm run codegen` in `web/`, ruft uv-Export + openapi-typescript) regeneriert `api/openapi.json` und `web/src/lib/api/types.gen.ts`; `web`-Build führt Drift-Check aus (Regenerat != committeter Stand → Abbruch) -- AR-11
- [x] `web/src/app/page.tsx` + `web/src/lib/api/` -- Startseite konsumiert `/api/meta` per TanStack-Query-Hook gegen generierte Typen, zeigt Datenstand-Zustand ("Kein Snapshot aktiv") deutsch an -- AR-11, AR-12
- [x] `scripts/dev.sh` -- prüft uv/node, lädt `.env`, validiert `DATA_DIR` (ext4, nie `/mnt/*`, legt Default an), startet uvicorn :8000 + next dev :3000, sauberes Beenden beider Prozesse -- AR-1
- [x] Edge-Cases der I/O-Matrix testen -- pytest (Meta-Response, problem+json), Script-Abbruch bei `/mnt/*`-DATA_DIR manuell verifizieren -- Testable-Standard

**Acceptance Criteria:**
- Given ein frisch geklontes Repository auf WSL2 mit dokumentierten Voraussetzungen, when `scripts/dev.sh` läuft, then starten FastAPI (:8000) und Next.js (:3000) als zwei Prozesse über genau ein Script, `DATA_DIR` liegt auf ext4 im WSL-Home und der uv-Workspace enthält core, pipeline, api plus `web/` und `configs/` mit Spine-konformen Versionen (AR-1).
- Given das eingerichtete Repository, when die Tests laufen, then läuft pytest je Python-Member mit mindestens einem Beispieltest durch (AR-18).
- Given die laufende Web-App, when das Grundgerüst rendert, then sind alle DESIGN.md-Token genau einmal als Tailwind-4-`@theme`-Block definiert, shadcn-Variablen darauf gemappt, Dark ist Default per Inline-Script vor dem ersten Paint, Umschaltung über `data-theme`, Light vollwertig ohne Theme-spezifische Selektoren und Inter Variable via `next/font/local` ohne CDN gebündelt (UX-DR1, UX-DR19).
- Given das Repository, when der Codegen-Befehl läuft, then regeneriert genau ein Befehl OpenAPI-Schema und TypeScript-Typen aus den Pydantic-Modellen, ein zweiter Lauf ist diff-frei und der Web-Build bricht bei Schema-Drift (AR-11).
- Given die laufende API, when das Frontend `/api/meta` konsumiert oder ein unbekannter Pfad aufgerufen wird, then liefert der Meta-Endpoint eine typisierte Response, konsumiert ausschließlich über den `/api/*`-Rewrite per TanStack-Query-Hook gegen generierte Typen, und unbekannte Pfade antworten RFC-9457 problem+json (AR-11, AR-12, AR-17).
- Given eine getrennte Internetverbindung, when die App startet, then rendert das Grundgerüst vollständig ohne Laufzeit-Requests außer `/api/*`, alle Assets gebündelt (AR-12, NFR-1).

## Spec Change Log

## Review Triage Log

### 2026-07-11 — Review pass
- intent_gap: 0
- bad_spec: 0
- patch: 18: (high 1, medium 6, low 11)
- defer: 2: (high 0, medium 2, low 0)
- reject: 8
- addressed_findings:
  - `[high]` `[patch]` Spacing-Leiter kollidierte mit Tailwinds numerischer Skala (h-7=20px, h-8=32px, nicht monoton) — Token auf `--spacing-s1..s7` umbenannt, Default-Skala wiederhergestellt
  - `[medium]` `[patch]` shadcn-Variante `secondary` renderte unstyled — `--secondary`/`--secondary-foreground` auf Flächen-Leiter gemappt
  - `[medium]` `[patch]` HTTPException-Handler verwarf `exc.headers` (405 ohne Allow) und kannte nur einen Titel — Header durchgereicht, Titel-Map je Statusklasse
  - `[medium]` `[patch]` RFC-9457-Format fehlte im OpenAPI-Vertrag, `use-meta.ts` verwarf den Problem-Body — Pydantic-Modell `Problem`, 500 als problem+json deklariert, Frontend parst detail/title und differenziert Netz- vs. API-Fehler
  - `[medium]` `[patch]` check-drift.sh verschluckte openapi-typescript-Diagnose und fehldiagnostizierte fehlende openapi.json als Drift — Output gefangen, Existenz-Check
  - `[medium]` `[patch]` dev.sh ohne Fail-fast bei Prozess-Tod — `wait -n` plus Cleanup und Exit-Status
  - `[medium]` `[patch]` /mnt-Guard lebte nur im Shell-Script — `get_data_dir()` wirft ValueError, mit Test
  - `[low]` `[patch]` uvicorn `--reload`; .env.example ohne `$HOME`-Literal; `__version__` via importlib.metadata; web/README statt Boilerplate; 422/500-Handler-Tests; `role="status"` und Fehlerfarbe im Meta-Panel; `shadcn` nach devDependencies; CRLF-Strip für DATA_DIR; realpath-Guard; robuster Node-Check; `.gitattributes` eol=lf (11 Einzel-Patches)

## Design Notes

- Python-Pakete heißen `squadvector_core` / `squadvector_pipeline` / `squadvector_api` (Verzeichnisse bleiben `core/` `pipeline/` `api/` laut Seed) — vermeidet Namenskollisionen mit PyPI/stdlib.
- Drift-Check-Mechanik: Build-Step exportiert Schema in Temp, `diff` gegen `api/openapi.json` und gegen frisch generierte Typen; jede Abweichung bricht mit Hinweis auf den Codegen-Befehl. Kein Netz, kein laufender Server nötig.
- `python3.11` ist nicht global installiert: uv managed die Python-Version über `requires-python` + `uv python install` (Teil der README-Voraussetzungen, Script prüft).
- DESIGN.md (Zeilen 251 bis 393) ist die einzige Token-Quelle — Werte 1:1 übernehmen, nichts erfinden, OKLCH bevorzugt (shadcn v4).
- FastAPI serviert selbst unter `/api/*` (Spine-Konvention: API-Pfade tragen das Präfix), der Next-Rewrite mappt `/api/:path*` 1:1 auf `http://localhost:8000/api/:path*`.
- Der Meta-Endpoint ist der Keim von AD-7: Response-Envelope mit `meta` (snapshot_id, Datenstand) so bauen, dass spätere Endpoints das Muster übernehmen können, aber keine Absenz-Enum-Maschinerie vorbauen (kommt mit erstem abwesenheitsfähigem Panel).

## Verification

**Commands:**
- `uv sync` -- expected: Workspace löst alle drei Members mit gepinnten Versionen auf
- `uv run --package squadvector_core pytest core/ && uv run --package squadvector_pipeline pytest pipeline/ && uv run --package squadvector_api pytest api/` -- expected: je Member mindestens 1 Test, alle grün
- `cd web && npm run codegen && npm run codegen` -- expected: zweiter Lauf erzeugt keinerlei Datei-Änderung (idempotent)
- `cd web && npm run build` -- expected: grün; nach manueller Änderung eines Pydantic-Modells ohne Regenerierung: bricht mit Drift-Meldung
- `scripts/dev.sh` (im Hintergrund) + `curl -s localhost:8000/api/meta` + `curl -si localhost:8000/api/gibtesnicht | grep -i problem+json` + `curl -s localhost:3000` -- expected: Meta-JSON mit `snapshot_id: null`, 404 mit problem+json, HTML der Startseite

**Manual checks (if no CLI):**
- Browser: Dark rendert ohne Falsch-Theme-Flash beim Harten Reload, Umschalten auf Light via `data-theme` im DevTools-DOM wirkt vollständig
- DevTools Network offline: Seite lädt aus Bundle, einzige Requests gehen an `/api/*`

## Auto Run Result

Status: done

**Umgesetzte Änderung:** Story 1.1 komplett — Greenfield-Monorepo SquadVector: uv-Workspace (core, pipeline, api), Next.js-16.2-Web mit Tailwind-4-Token-Theme aus DESIGN.md (Dark-Default vor first paint, Inter Variable gebündelt), FastAPI mit `GET /api/meta` (Envelope mit `meta.snapshot_id: null` als definiertem Zustand) und RFC-9457 problem+json, OpenAPI→TypeScript-Codegen (`npm run codegen`, idempotent) mit Drift-Bruch im Web-Build, ein Start-Script `scripts/dev.sh` mit DATA_DIR-Guard (ext4-Pflicht, nie /mnt).

**Geänderte Dateien (neu angelegt):**
- Root: `pyproject.toml` (Workspace), `.gitignore`, `.gitattributes`, `.env.example`, `README.md`, `uv.lock`, `configs/.gitkeep`, `scripts/dev.sh`, `.git/` (init, bewusst ohne Commit)
- `core/`: Paket `squadvector_core` (Schema-Konstante, `get_data_dir()` mit /mnt-Guard), 4 Tests
- `pipeline/`: CLI-Stub `squadvector-pipeline`, 2 Tests
- `api/`: FastAPI-App mit Meta-Endpoint, Problem-Modell, problem+json-Handlern (404/405/422/500, Header-Durchreichung), `export_openapi.py`, committetes `openapi.json`, 4 Tests
- `web/`: Next-16-App (App Router, TS), `globals.css` (`@theme static` mit allen DESIGN.md-Token, `--spacing-s1..s7`, shadcn-Mapping via `@theme inline`), Layout (next/font/local, Theme-Inline-Script, `lang="de"`), Startseite mit TanStack-Query-Hook gegen generierte Typen, `scripts/{codegen,check-drift}.sh`, shadcn-Init (button)

**Review-Befunde:** 18 Patches angewendet (1 high: Spacing-Skala-Kollision, 6 medium, 11 low), 2 deferred (Lint/Typecheck-Gate fehlt, px-Typo-Rampe vs. Browser-Schriftpräferenz — siehe deferred-work.md), 8 rejected (Noise/by design). Kein intent_gap, kein bad_spec, kein Loopback.

**Verifikation:** `uv sync` grün, pytest 4+2+4 passed über drei Members, Codegen doppelt gelaufen und per SHA-256 idempotent belegt, `npm run build` grün inkl. Drift-Check, Drift-Bruch mit Probe-Feld real nachgewiesen (Exit 1 mit Regenerier-Hinweis), dev.sh-Smoke: beide Ports antworten, Rewrite liefert identisches JSON, 404 als problem+json, Fail-fast bei belegtem Port (Exit 3, kein Zombie-Prozess), DATA_DIR=/mnt/... bricht mit deutscher Meldung, gebautes CSS monoton (h-6/7/8 = 24/28/32px), kein externer Host in Build-Artefakten, Font gebündelt.

**Restrisiken:**
- Browser-Checks (Theme-Flash-Freiheit, Light-Vollständigkeit) nur statisch/per curl verifiziert, nicht in echtem Browser — SSR-Attribut `data-theme="dark"` plus synchrones Head-Script machen einen Flash unwahrscheinlich.
- Kein Commit ausgeführt (Projektregel: committen macht Robin). Der gesamte Stand ist untracked, `git add` steht aus, ebenso die Entscheidung über gitignore-Status der Bestandsverzeichnisse (`_werkzeug*`, `docs/`, `.werkzeug/`, `downloaded_files/`).
- `uv sync` hat die alten Explorations-Pakete (soccerdata etc.) aus dem bestehenden `.venv` entfernt — der Workspace besitzt das venv jetzt, der gepinnte soccerdata-Fork kommt mit den Daten-Stories (1.3+) zurück.
- Follow-up-Review empfohlen (`followup_review_recommended: true`): die Review-Patches waren breit (12+ Dateien, API-Vertrag, Theme-Fundament, Start-Script-Verhalten).
