---
title: 'Goalgebra: Markenentscheidung und Brand-Vertrag'
type: 'refactor'
created: '2026-07-15'
status: 'done'
review_loop_iteration: 0
baseline_commit: '958ac437fe6ea562bfa62aa19aa406fa486dab09'
context:
  - '{project-root}/studie/brainstorming/brainstorm-produktname-2026-07-15/.memlog.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** Der Nutzer hat Goalgebra als neuen Produktnamen gewählt, aber die abgeschlossene Namensfindung weist weiterhin NinetySigma als Gewinner aus und im Code existiert noch kein stabiler Brand-Vertrag für die schrittweise Umstellung.

**Approach:** Die menschliche Auswahl wird als jüngste, verbindliche Entscheidung dokumentiert und in der visuellen Auswertung als Gewinner dargestellt. Python und Next.js erhalten jeweils eine kleine, importierbare Konstante mit der exakten Schreibweise `Goalgebra`; bestehende technische SquadVector-Verträge bleiben in dieser Phase unverändert.

## Boundaries & Constraints

**Always:** `Goalgebra` exakt so schreiben; die frühere Coach-Empfehlung im Memlog als historische Herleitung erhalten; die spätere Nutzerentscheidung eindeutig als maßgeblich markieren; die drei anschlussfähigen Modulnamen `Goalgebra Forecast`, `Goalgebra Vision` und `Goalgebra Scout` im Ergebnisartefakt zeigen; Python-Konstante über das bestehende Core-Package exportieren; TypeScript-Konstante ohne neue Build- oder Laufzeitabhängigkeit bereitstellen; UTF-8 der deutschen Artefakte erhalten.

**Ask First:** Jede Ausweitung auf sichtbare Laufzeitoberflächen, API-/CLI-Titel, Paketmetadaten, Umgebungsvariablen oder andere Produkt-/Modulnamen; jede Entfernung oder Umschreibung historischer Brainstorming-Entscheidungen.

**Never:** Kein globales Suchen-und-Ersetzen; keine Umbenennung von `squadvector_*`-Namespaces, Distributionen, CLI-Befehlen, Loggern oder Env-Variablen; keine Änderung von `$HOME/squadvector-data`, `squadvector.duckdb`, Snapshot-Verträgen oder bestehenden Imports; keine Aussage, Goalgebra sei marken- oder domainrechtlich abschließend geprüft; keine Berührung der bereits lokal geänderten Start-/Codegen-Skripte.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Nutzerwahl nach Coach-Empfehlung | Memlog endet mit NinetySigma als Coach-Empfehlung | Neue Nutzerentscheidung zu Goalgebra steht danach und ist eindeutig final | Historische Empfehlung nicht löschen oder rückdatieren |
| Visuelle Auswertung | HTML zeigt bisher NinetySigma als Gewinner | Siegerbereich, Module, Shortlist-Rolle und Footer weisen Goalgebra als gewählte Dachmarke aus | Kollisionshinweis und übrige Shortlist erhalten |
| Python-Verbraucher | `from squadvector_core import PRODUCT_NAME` | Import liefert exakt `"Goalgebra"` | Kein Fallback auf verstreute String-Literale |
| TypeScript-Verbraucher | Import aus `@/lib/brand` | `PRODUCT_NAME` ist der Literalwert `"Goalgebra"` | Keine Abhängigkeit auf Python oder eine Laufzeitdatei |

</frozen-after-approval>

## Code Map

- `studie/brainstorming/brainstorm-produktname-2026-07-15/.memlog.md` -- append-only Entscheidungsprovenienz; Zeitstempel aktualisieren und Nutzerwahl anhängen.
- `studie/brainstorming/brainstorm-produktname-2026-07-15/brainstorm.html` -- statische Ergebnisdarstellung; Gewinner, Module, Shortlist-Rollen und Footer an die Nutzerwahl angleichen.
- `core/src/squadvector_core/brand.py` -- neuer Python-Brand-Vertrag mit `PRODUCT_NAME` und dokumentierter Namespace-Kompatibilität.
- `core/src/squadvector_core/__init__.py` -- `PRODUCT_NAME` wie bestehende öffentliche Core-Kontrakte re-exportieren.
- `core/tests/test_core.py` -- öffentlicher Import- und Schreibweisen-Vertrag.
- `web/src/lib/brand.ts` -- neuer TypeScript-Brand-Vertrag ohne Barrel oder Cross-Runtime-Kopplung.

## Tasks & Acceptance

**Execution:**
- [x] `core/src/squadvector_core/brand.py` + `core/src/squadvector_core/__init__.py` -- `PRODUCT_NAME = "Goalgebra"` definieren und öffentlich exportieren -- zentrale Python-Quelle für spätere Phasen.
- [x] `core/tests/test_core.py` -- Vertragstest für den öffentlichen Import und exakten Wert ergänzen -- versehentliche Schreibweisendrift verhindern.
- [x] `web/src/lib/brand.ts` -- `PRODUCT_NAME = "Goalgebra" as const` exportieren -- typsichere Next.js-Quelle für Phase 2.
- [x] `studie/brainstorming/brainstorm-produktname-2026-07-15/.memlog.md` -- finale Nutzerentscheidung append-only dokumentieren -- Coach-Empfehlung und Nutzerwahl korrekt unterscheiden.
- [x] `studie/brainstorming/brainstorm-produktname-2026-07-15/brainstorm.html` -- Goalgebra als gewählte Dachmarke darstellen -- Ergebnisartefakt an die tatsächliche Entscheidung angleichen.

**Acceptance Criteria:**
- Given die abgeschlossene Namensfindung, when Memlog und HTML gemeinsam gelesen werden, then ist Goalgebra eindeutig die jüngste menschliche Auswahl und NinetySigma nur noch die frühere Coach-Empfehlung.
- Given einen Python- oder TypeScript-Verbraucher, when er die jeweilige Brand-Konstante importiert, then erhält er den exakten Literalwert `Goalgebra` ohne neue runtimeübergreifende Abhängigkeit.
- Given den Phase-1-Diff, when technische Identifikatoren geprüft werden, then bleiben Namespaces, CLI, Env-Verträge, Datenpfade, Snapshot-Dateiname und sichtbare App-Oberflächen unverändert.

## Spec Change Log

## Design Notes

Python und TypeScript erhalten bewusst je eine lokale Konstante. Eine gemeinsame JSON-Datei würde für einen einzelnen statischen Namen unnötige Build- und Laufzeitkopplung erzeugen. Die beiden Verträge werden in Phase 2 von ihren jeweiligen Oberflächen konsumiert.

## Verification

**Commands:**
- `uv run --package squadvector-core pytest core/tests/test_core.py -q` -- expected: Core-Vertragstest inklusive `PRODUCT_NAME` grün.
- `uv run --package squadvector-core python -c "from squadvector_core import PRODUCT_NAME; assert PRODUCT_NAME == 'Goalgebra'"` -- expected: öffentlicher Python-Import erfolgreich.
- `cd web && npm exec tsc -- --noEmit` -- expected: TypeScript-Vertrag kompiliert ohne Fehler.
- `rg --hidden -n "decision by user|Gewählte Dachmarke|Goalgebra" studie/brainstorming/brainstorm-produktname-2026-07-15` -- expected: finale Entscheidung in Memlog und HTML sichtbar.
- `git diff --check` -- expected: keine Whitespace- oder Patchfehler.

**Manual checks (if no CLI):**
- `brainstorm.html` im Browser öffnen; Goalgebra muss im Siegerbereich stehen, die Shortlist und der Hinweis zur nur groben Kollisionsprüfung müssen erhalten bleiben.

## Suggested Review Order

**Markenentscheidung**

- Die späteste Nutzerentscheidung macht Goalgebra zur verbindlichen Dachmarke.
  [`.memlog.md:180`](../brainstorming/brainstorm-produktname-2026-07-15/.memlog.md#L180)

- Der Siegerbereich übersetzt die Entscheidung in Marke und drei anschlussfähige Module.
  [`brainstorm.html:33`](../brainstorming/brainstorm-produktname-2026-07-15/brainstorm.html#L33)

- Shortlist und Footer unterscheiden sauber Nutzerwahl und frühere Coach-Empfehlung.
  [`brainstorm.html:45`](../brainstorming/brainstorm-produktname-2026-07-15/brainstorm.html#L45)

**Brand-Verträge**

- Der Python-Vertrag hält Produktmarke und stabile technische Kennungen bewusst auseinander.
  [`brand.py:7`](../../core/src/squadvector_core/brand.py#L7)

- Der Core-Package-Export macht den Vertrag für Python-Verbraucher öffentlich.
  [`__init__.py:1`](../../core/src/squadvector_core/__init__.py#L1)

- Der TypeScript-Literalvertrag schafft dieselbe Schreibweise ohne Cross-Runtime-Kopplung.
  [`brand.ts:1`](../../web/src/lib/brand.ts#L1)

**Absicherung**

- Der Importtest schützt öffentlichen Export und exakte Schreibweise vor Drift.
  [`test_core.py:8`](../../core/tests/test_core.py#L8)
