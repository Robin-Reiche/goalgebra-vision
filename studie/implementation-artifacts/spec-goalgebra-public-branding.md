---
title: 'Goalgebra: sichtbare Laufzeitmarke'
type: 'refactor'
created: '2026-07-15'
status: 'done'
review_loop_iteration: 0
baseline_commit: '780f174e86d34abd01b9fc6c8eede489e98c17c6'
context:
  - '{project-root}/studie/implementation-artifacts/spec-goalgebra-brand-contract.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** Goalgebra ist als Produktname entschieden und technisch als `PRODUCT_NAME` verfügbar, aber Weboberfläche, Dokumenttitel, API, Pipeline-Hilfe, externe HTTP-Kennung und Projektbeschreibungen zeigen weiterhin SquadVector. Dadurch widersprechen sich die sichtbare Anwendung und der bereits freigegebene Brand-Vertrag.

**Approach:** Alle aktuellen Laufzeitoberflächen konsumieren den jeweiligen Phase-1-Brand-Vertrag und zeigen Goalgebra konsistent. Der FastAPI-Vertrag und seine generierte OpenAPI-Datei werden synchron aktualisiert; interne `squadvector_*`-Kennungen bleiben als stabile technische Kompatibilitätsschicht erhalten.

## Boundaries & Constraints

**Always:** Next.js importiert `PRODUCT_NAME` aus `@/lib/brand`; Python leitet sichtbare Strings aus `PRODUCT_NAME` in `squadvector_core` ab; Sidebar-Wordmark und Next-Titelschema verwenden Goalgebra; FastAPI heißt `Goalgebra API`; die Pipeline-Hilfe beschreibt `Goalgebra Daten-Pipeline`, behält aber `prog="squadvector-pipeline"`; Pipeline-spezifische Brand-Strings besitzen innerhalb des Pipeline-Packages eine gemeinsame Quelle; externe Pipeline-Requests senden `Goalgebra-Pipeline`, Inventur-Requests `Goalgebra-Inventur` mit bestehendem Browser-Präfix, wo vorhanden; die vier `pyproject.toml`-Beschreibungen nennen Goalgebra, während alle `name`-, Dependency- und Script-Felder unverändert bleiben; `api/openapi.json` wird ausschließlich aus der App regeneriert; bestehende Testmuster und UTF-8 erhalten.

**Ask First:** Neue CLI- oder Env-Aliase, Migration von Paket-/Modulnamen, Default-Datenpfad oder Snapshot-Datei; Änderungen am Logo, Design-System oder an Modulnamen; Ausweitung auf README, Werkzeug-Planungsartefakte oder historische Dokumente.

**Never:** Kein globales Suchen-und-Ersetzen; keine Änderung an `squadvector_core`, `squadvector_pipeline`, `squadvector_api`, `squadvector-pipeline`, `SQUADVECTOR_*`, `$HOME/squadvector-data`, `squadvector.duckdb` oder Logger-Namensräumen; `uv.lock` und generierte Artefakte nie manuell editieren; die bereits lokal veränderten Dateien `scripts/dev.sh`, `web/scripts/codegen.sh` und `web/scripts/check-drift.sh` weder bearbeiten noch committen.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Web-Start | Root- oder Bereichsseite rendert | Sidebar zeigt Goalgebra; Dokumenttitel endet mit `· Goalgebra` | Bestehende Fallback-Titel bleiben über dasselbe Template gebrandet |
| API-Schema | App oder exportiertes OpenAPI wird gelesen | Titel ist exakt `Goalgebra API` | Generiertes Schema darf nicht vom App-Objekt abweichen |
| CLI-Hilfe | `squadvector-pipeline --help` | Programmbefehl bleibt technisch stabil, Beschreibung nennt Goalgebra | Keine neue oder entfernte CLI-Route |
| Externer HTTP-Request | Pipeline oder Inventur baut einen Request | User-Agent leitet sich aus `PRODUCT_NAME` ab | Browser-Präfix der Ergänzungsquellen bleibt erhalten |
| Workspace-Metadaten | uv liest Root- und Paket-Metadaten | Beschreibungen nennen Goalgebra; Paketauflösung bleibt unverändert | Lockfile bleibt gültig und ohne manuelle Änderung |

</frozen-after-approval>

## Code Map

- `web/src/lib/brand.ts` -- bestehende TypeScript-Quelle; wird von Layout und Sidebar konsumiert.
- `web/src/app/layout.tsx` + `web/src/components/shell/sidebar.tsx` -- Next-Titelschema und sichtbarer Wordmark.
- `web/src/app/spiele/[gameId]/page.tsx` + `web/src/app/globals.css` -- beschreibende Source-Kommentare an den tatsächlichen Markennamen angleichen.
- `api/src/squadvector_api/main.py` + `api/openapi.json` -- FastAPI-Titel aus Python-Brand-Vertrag und daraus generierter Vertrag.
- `api/tests/test_meta.py` -- öffentlicher API-Titel-Vertrag.
- `pipeline/src/squadvector_pipeline/brand.py` + `pipeline/tests/test_brand.py` -- pipeline-spezifische, aus dem Core-Vertrag abgeleitete Beschreibung und User-Agents samt Vertragstests.
- `pipeline/src/squadvector_pipeline/cli.py` -- sichtbare CLI-Beschreibung bei stabilem technischen Befehl.
- `pipeline/src/squadvector_pipeline/{mapping/ingest.py,snapshot/weather.py,refresh/sources.py,inventory/probes.py,inventory/adapters/ergaenzung.py}` -- extern sichtbare HTTP-User-Agents.
- `pipeline/tests/test_cli.py` -- Hilfe-Vertrag für Marke und stabilen Programmnamen.
- `{pyproject.toml,core/pyproject.toml,pipeline/pyproject.toml,api/pyproject.toml}` -- ausschließlich menschenlesbare Beschreibungen.

## Tasks & Acceptance

**Execution:**
- [x] `web/src/app/layout.tsx` + `web/src/components/shell/sidebar.tsx` -- `PRODUCT_NAME` konsumieren und sichtbare Titel/Wordmark umstellen -- eine Web-Quelle statt verteilter Markenliterale.
- [x] `web/src/app/spiele/[gameId]/page.tsx` + `web/src/app/globals.css` -- veraltete SquadVector-Kommentare auf Goalgebra angleichen -- Source-Dokumentation widerspricht der Laufzeit nicht.
- [x] `api/src/squadvector_api/main.py` + `api/tests/test_meta.py` -- API-Titel aus `PRODUCT_NAME` ableiten und testen -- App-Vertrag ist explizit abgesichert.
- [x] `pipeline/src/squadvector_pipeline/brand.py` + `pipeline/tests/test_brand.py` -- Pipeline-Beschreibung und beide User-Agent-Rollen aus `PRODUCT_NAME` ableiten und testen -- eine pipelineweite Markenquelle verhindert Drift.
- [x] `pipeline/src/squadvector_pipeline/cli.py` + `pipeline/tests/test_cli.py` -- zentralen Beschreibungsvertrag konsumieren und Hilfe testen -- technischer Befehlsname bleibt stabil.
- [x] Fünf Pipeline-Request-Stellen -- zentralen Pipeline- beziehungsweise Inventur-User-Agent konsumieren -- externe Identität ist ohne verteilte Brand-Literale konsistent.
- [x] Vier `pyproject.toml`-Dateien -- nur Beschreibungen auf Goalgebra setzen -- Distributionen und Workspace-Auflösung bleiben kompatibel.
- [x] `api/openapi.json` -- über `api/export_openapi.py` regenerieren -- generierter API-Vertrag folgt der App.

**Acceptance Criteria:**
- Given eine sichtbare Web-, API- oder CLI-Oberfläche, when ihr Produktname gerendert wird, then lautet er Goalgebra und stammt zur Laufzeit aus dem passenden Phase-1-Vertrag.
- Given einen externen Pipeline-Request, when sein User-Agent inspiziert wird, then enthält er Goalgebra und die bisherige Rollenkennung `Pipeline` beziehungsweise `Inventur`.
- Given den vollständigen Phase-2-Diff, when technische Kompatibilitätskennungen und der Dirty-Tree geprüft werden, then sind alle ausgeschlossenen Namen, Pfade, Skripte und fremden Änderungen unverändert.
- Given OpenAPI, Python-Tests und Web-Build, when die Verifikation läuft, then besteht kein Titel-/Codegen-Drift und alle Gates sind grün.

## Spec Change Log

## Design Notes

Der Core-Vertrag bleibt produktzentriert und kennt weder FastAPI noch Pipeline-spezifische Präsentationsdetails. Das Pipeline-Package bündelt seine wiederverwendeten Ableitungen selbst; API und Web leiten ihren einzelnen Titel lokal ab. TypeScript und Python bleiben ohne Cross-Runtime-Datei gekoppelt.

## Verification

**Commands:**
- `uv run --package squadvector-api pytest api/tests/test_meta.py -q` -- expected: API inklusive Titel-Vertrag grün.
- `uv run --package squadvector-pipeline pytest pipeline/tests/test_brand.py pipeline/tests/test_cli.py -q` -- expected: Pipeline-Brand-Verträge und CLI-Hilfe netzfrei grün.
- `uv run --package squadvector-api python api/export_openapi.py` -- expected: `api/openapi.json` trägt `Goalgebra API`.
- `cd web && npm exec tsc -- --noEmit && npm run build` -- expected: TypeScript und Next-Produktion inklusive OpenAPI-Driftcheck grün.
- `uv lock --check` -- expected: Workspace-Metadaten gültig, `uv.lock` unverändert.
- `git diff --check` -- expected: keine Whitespace- oder Patchfehler.

**Manual checks (if no CLI):**
- `/spiele` im Browser öffnen; Sidebar zeigt Goalgebra und der Tab-Titel endet mit `· Goalgebra`.

## Suggested Review Order

**Weboberfläche**

- Das Layout bindet die Marke einmalig in Default- und Seitentitel ein.
  [`layout.tsx:22`](../../web/src/app/layout.tsx#L22)

- Die Sidebar konsumiert denselben Vertrag für den sichtbaren Wordmark.
  [`sidebar.tsx:57`](../../web/src/components/shell/sidebar.tsx#L57)

**Backend und externe Identität**

- FastAPI leitet seinen öffentlichen Titel direkt aus dem Core-Vertrag ab.
  [`main.py:887`](../../api/src/squadvector_api/main.py#L887)

- Das Pipeline-Package bündelt Beschreibung und beide User-Agent-Rollen zentral.
  [`brand.py:5`](../../pipeline/src/squadvector_pipeline/brand.py#L5)

- Der Mapping-Download zeigt die Verdrahtung des Pipeline-User-Agents exemplarisch.
  [`ingest.py:107`](../../pipeline/src/squadvector_pipeline/mapping/ingest.py#L107)

- Die Inventur-Probe nutzt getrennt den passenden Inventur-User-Agent.
  [`probes.py:254`](../../pipeline/src/squadvector_pipeline/inventory/probes.py#L254)

**Generierter Vertrag und Metadaten**

- Das regenerierte OpenAPI-Schema veröffentlicht denselben API-Titel.
  [`openapi.json:2840`](../../api/openapi.json#L2840)

- Die Root-Metadaten ändern nur die Beschreibung, nicht den technischen Paketnamen.
  [`pyproject.toml:4`](../../pyproject.toml#L4)

**Absicherung**

- Der API-Test schützt abgeleiteten und exakten OpenAPI-App-Titel.
  [`test_meta.py:20`](../../api/tests/test_meta.py#L20)

- Pipeline-Tests sichern sämtliche zentralen Brand-Ableitungen.
  [`test_brand.py:10`](../../pipeline/tests/test_brand.py#L10)

- Der Hilfe-Test bleibt durch Whitespace-Normalisierung terminalbreitenunabhängig.
  [`test_cli.py:168`](../../pipeline/tests/test_cli.py#L168)
