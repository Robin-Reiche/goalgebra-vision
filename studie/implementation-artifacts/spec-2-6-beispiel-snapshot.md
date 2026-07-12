---
title: 'Story 2.6: Beispiel-Snapshot als kanonische Test-Fixture des Match-Centers'
type: 'feature'
created: '2026-07-12'
status: 'done'
baseline_revision: 'd4ebe876c9a9616e1403a7b2b1d7c1245fcba649'
final_revision: '3e0eafcc0549456ed9cb315077c7d78f4ec933e1'
review_loop_iteration: 0
followup_review_recommended: true
context:
  - '{project-root}/studie/implementation-artifacts/epic-2-context.md'
warnings: [oversized]
---

<intent-contract>

## Intent

**Problem:** Es gibt keinen aktuellen Beispiel-Snapshot mit Epic-2-Inhalten: seed/ trägt noch den Epic-1-Stand (1,8 MB, ohne Events/Stats/Momentum/Lineups), die geforderten Belegfälle live und anstehend existieren im Datenstand nicht mehr (Saison vorbei, alles beendet) und keine Testsuite nutzt die seed-Kopie als Fixture.

**Approach:** Config-getriebene Beispiel-Fixierung als optionale Build-Phase (kuratierte game_ids werden konsistent auf live mit Spielminute bzw. anstehend fixiert, Panels entsprechend gekappt, Raw-Cache bleibt unangetastet), regulärer Voll-Build mit Fixierung, mark-example, kuratierte Repo-Kopie nach seed/, Integrationstests aller Match-Center-Endpoints gegen die seed-Fixture.

## Boundaries & Constraints

**Always:**
- Die Beispiel-Mechanik aus Story 1.4 wird unverändert genutzt (mark-example schreibt example.json, seed-import mit Schema-/Manifest-Check statt DQ, dev.sh ruft den Import): keine zweite Implementierung (AR-4). Der Beispiel-Snapshot ist ein regulärer Voll-Build ohne Lizenz-Filter (Repo privat); das Quellen-Filter-Profil bleibt deferred und ungenutzt.
- Beispiel-Fixierung: neue Datei `configs/beispiel_fixierung.yaml` (kuratierte game_ids mit Ziel-Status und Begründungs-Kommentar: genau ein Spiel live mit Spielminute-Tupel, mindestens ein Spiel anstehend), angewendet als eigene Build-Phase nur bei `squadvector-pipeline build --beispiel`, nach den Panel-Phasen und vor dem DQ-Gate. Der Raw-Cache wird nie mutiert, reguläre Builds bleiben unberührt.
- Die Fixierung ist datenstand-konsistent (datenstand-first, AR-8): live-Spiel bekommt status live und Minuten-Tupel, der Spielstand wird aus den Events bis zur fixierten Minute abgeleitet (Zwischenstand, nie der Endstand), Events und Momentum-Punkte nach der fixierten Minute werden entfernt, End-Statistiken (match_stats) des Spiels entfernt (live-Absence-Text greift); anstehend-Spiel bekommt status anstehend, Tore NULL, seine Events/Statistiken/Momentum/Aufstellungen werden entfernt (Aufstellungs-Absence no_prediction greift). Das Manifest weist die fixierten game_ids samt Ziel-Status aus.
- Belegfälle im Beispiel-Snapshot (per Integrationstest gesichert): Tagesliste eines Datums mit mehreren Wettbewerben, ein beendetes Spiel mit Events, Statistiken, Momentum und Aufstellung, das fixierte live-Spiel mit Spielminute, das fixierte anstehende Spiel, ein Spiel mit Datenlücken je Absence-Fall (not_covered, no_prediction; source_failed bleibt fixture-getestet).
- Repo-Kopie: das markierte Beispiel-Verzeichnis wird nach `seed/<version>/` kopiert (manifest.json, squadvector.duckdb, models/.gitkeep), die alte Epic-1-Version ersetzt, seed/README aktualisiert; die Kopie ist zur Laufzeit nie Build- oder Lese-Quelle (nur seed-import übernimmt sie bei leerem DATA_DIR).
- Integrationstests: neues Modul, das die Repo-seed einmalig per `seed_import` in ein tmp-DATA_DIR übernimmt (session-scoped) und read-only testet: Tagesliste inklusive Berlin-Bucketing und kuratierter Reihenfolge, Spieldetail (Spielkopf, H2H, Form), Statistiken mit Perioden, Timeline, Momentum, Aufstellungen mit Koordinaten-Wertebereich, live-Spiel (status live, Minute aus dem Snapshot), anstehendes Spiel (Absencen), Absence-Verträge (200 mit Absence für registrierte IDs, 404 problem+json für unbekannte), grobe Latenz-Schranke (< 2 s je Endpoint-Aufruf gegen den lokalen Snapshot, NFR-6-Beleg).
- Deutsche Texte, bestehende Muster, keine Web-Änderungen nötig (Leerzustands-Aktion existiert seit 2.1); codegen nur falls API-Schema sich ändert (erwartet: nein).

**Block If:**
- Der Voll-Build mit Fixierung schlägt am DQ-Gate fehl (Fixierung erzeugt kritische Befunde, die sich nicht über die Fixierungs-Logik beheben lassen).
- Die seed-Kopie überschreitet 100 MB (Repo-Tauglichkeit; aktuell ~16 MB erwartet).

**Never:**
- Kein Mutieren des Raw-Caches, keine erfundenen Quelldaten jenseits der deklarierten Fixierung. Keine zweite Beispiel-Mechanik, kein Lizenz-Filter-Profil (deferred). Keine StatsBomb-Attribution erzwingen (keine StatsBomb-Daten enthalten, AC gilt "sofern enthalten"). Keine Web-UI-Änderungen. Kein git-lfs.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Beispiel-Build | build --beispiel | Fixierungs-Phase loggt fixierte Spiele, DQ-Gate grün, Manifest weist Fixierung aus | Kein Fehler |
| Regulärer Build | build ohne Flag | Keine Fixierung, keine Verhaltensänderung | Kein Fehler |
| Fixierte game_id nicht im Bestand | Unbekannte ID in der Config | Warnung, Spiel übersprungen, Build läuft durch | Kein Abbruch |
| Live-Fixierung | Spiel mit Events | Zwischenstand aus Events ≤ Minute, Events/Momentum gekappt, match_stats entfernt | Kein Fehler |
| Anstehend-Fixierung | Spiel mit Panels | Tore NULL, Panels entfernt, Absencen greifen | Kein Fehler |
| Kaputte Fixierungs-Config | Falsche Struktur | SnapshotError mit deutscher Meldung vor dem Build | Abbruch mit Erklärung |
| seed-import bei leerem DATA_DIR | Repo-seed vorhanden | Snapshot übernommen und aktiviert, App zeigt Belegfälle | Kein Fehler |
| Integrationstest unbekannte ID | GET /api/games/999999999 | 404 problem+json | RFC-9457 |
| Integrationstest live-Spiel | fixierte game_id | status live, Minuten-Tupel gesetzt, nie aus Anstoßzeit abgeleitet | Kein Fehler |

</intent-contract>

## Code Map

- `pipeline/src/squadvector_pipeline/cli.py:22-95,394-415` -- Kommandos, build ohne Flags (Flag ergänzen), mark-example
- `pipeline/src/squadvector_pipeline/snapshot/seed.py:58-104` -- seed-import (Schema-/Manifest-Check), `seed/README.md:21-25` -- manueller Kopier-Prozess
- `pipeline/src/squadvector_pipeline/snapshot/build.py:554ff,612-694` -- build_snapshot-Kwargs, Phasen (Fixierung nach lineups, vor dq-gate), Manifest
- `pipeline/src/squadvector_pipeline/snapshot/activate.py:126-130` -- example.json-Schreiber
- `core/src/squadvector_core/game_status.py` -- STATUS-Konstanten, Minuten-Tupel
- `configs/` -- neue beispiel_fixierung.yaml; domain.yaml unverändert
- `api/tests/conftest.py:6-18` -- isolated_data_dir-Muster; `pipeline/tests/test_snapshot_seed.py:31` -- seed_dir-Fixture-Muster
- `seed/0004_20260712/` -- alte Epic-1-Kopie (ersetzen), `.gitattributes` (*.duckdb binary, kein lfs)
- Aktiver Snapshot `~/squadvector-data/snapshots/0025_20260712/` -- 16 MB, Basis des Beispiel-Builds

## Tasks & Acceptance

**Execution:**
- [x] `configs/beispiel_fixierung.yaml` -- kuratierte Fixierung: ein live-Spiel (jüngerer Bundesliga-Spieltag mit Events, Minute z. B. 2. Halbzeit) und mindestens ein anstehend-Spiel, je mit Begründungs-Kommentar
- [x] `pipeline/src/squadvector_pipeline/snapshot/beispiel.py` -- Fixierungs-Phase (Validierung der Config, Status/Zwischenstand/Minuten-Override, Panel-Kappung konsistent, Manifest-Ausweis, Warnung bei unbekannter game_id); Einhängung in build.py hinter `--beispiel`-Flag (cli.py)
- [x] `pipeline/tests/test_snapshot_beispiel.py` -- Fixierungs-Logik mit Fixtures (live-Kappung, Zwischenstand aus Events, anstehend-Bereinigung, Config-Validierung, unbekannte ID), ohne Netz
- [x] Beispiel-Build real fahren (`build --beispiel`), `mark-example`, Verzeichnis nach `seed/<version>/` kopieren (models/.gitkeep), alte seed-Version entfernen, `seed/README.md` um den --beispiel-Schritt ergänzen
- [x] `api/tests/test_seed_integration.py` -- session-scoped seed-import-Fixture (Repo-seed → tmp DATA_DIR), Integrationstests aller Match-Center-Endpoints, Belegfälle, Absence-Verträge, 404, grobe Latenz-Schranke
- [x] Offline-Verifikation: frisches DATA_DIR, `bash scripts/dev.sh` (Seed-Import-Pfad), Tagesliste und Spieldetail funktionieren aus der seed-Kopie

**Acceptance Criteria:**
- Given `build --beispiel`, when er durchläuft, then existiert ein DQ-grüner Snapshot mit fixiertem live-Spiel (Minuten-Tupel, Zwischenstand aus Events) und anstehendem Spiel, Manifest weist Quellen, Stichtage, Schema-Version und Fixierung aus
- Given die Repo-seed, when die Integrationstests laufen, then decken sie Tagesliste, Spieldetail, Statistiken, Timeline, Momentum und Aufstellungen ab, inklusive Absence-Verträgen und 404, alle grün
- Given ein leeres DATA_DIR ohne Netz, when dev.sh startet, then übernimmt der Seed-Import die Kopie und Spielübersicht wie Spieldetail funktionieren vollständig lokal
- Given ein regulärer Build ohne Flag, when er läuft, then verhält er sich unverändert (kein Fixierungs-Einfluss)
- Given alle pytest-Suiten und `npm run build`, when sie laufen, then grün

## Design Notes

Die Fixierung ist die dokumentierte Kuration des "reproduzierbar fixierten" Datenstands aus dem AC: sie stellt den Zustand her, den ein Refresh zum Stichtag mitten im Spieltag ingestiert hätte (In-Spiel-Daten ohne Endstand), ohne auf einen realen Spieltag warten zu müssen (Saison vorbei, nächster Spieltag erst im August). Sie lebt bewusst als Build-Phase hinter einem expliziten Flag plus versionierter Config, nie im Raw-Cache — reguläre Builds und Refreshs bleiben davon frei. seed/0004 (Epic-1-Stand) wird ersetzt; ~16 MB Binary im privaten Repo sind akzeptiert (.gitattributes markiert duckdb als binary). Die Integrationstests öffnen die seed-Kopie über den regulären seed-import in ein tmp-DATA_DIR — damit ist der Import-Pfad selbst Teil der getesteten Strecke.

## Spec Change Log

## Review Triage Log

### 2026-07-12 — Review pass

- intent_gap: 0
- bad_spec: 0
- patch: 15 (high 0, medium 2, low 13)
- defer: 0
- reject: 1
- addressed_findings:
  - `[medium]` `[patch]` --beispiel-Build gelang auch bei null Fixierungen (Demo ohne Belegfälle) — Aggregat-Guard, Abbruch bei gescheiterter live-Fixierung
  - `[medium]` `[patch]` Events-Gate prüfte die Gesamtzahl statt der nach Kappung verbleibenden Events (live mit leerer Timeline möglich) — verbleibende Events gezählt, Skip bei 0
  - `[low]` `[patch]` Datenstand-Widerspruch (cutoff Juli vs. Live-Spiel Mai) undokumentiert — hinweis-Key im Manifest plus README-Satz
  - `[low]` `[patch]` Integrationstest importierte pipeline ohne deklarierte Dependency — api-dev-Gruppe erweitert
  - `[low]` `[patch]` Refresh ersetzte den fixierten Stand kommentarlos — deutsche Logzeile (Beispiel-Version bleibt markiert)
  - `[low]` `[patch]` Momentum-Kappung an der Halbzeitgrenze inkonsistent — Periode-1-Kappung auf flache Minute, Ambiguitätszone 46-49 im Validator abgelehnt
  - `[low]` `[patch]` Zwischenstand ignorierte Tore mit heim NULL still — Warnung ergänzt
  - `[low]` `[patch]` period: true passierte die Validierung (True == 1) — Bool-Guard
  - `[low]` `[patch]` added ohne Obergrenze — minute + added > 130 abgelehnt
  - `[low]` `[patch]` Latenz-Assertion in jedem Funktionstest (flaky auf /mnt-venv) — separater Latenz-Test, Session-Warmup beider Endpoints, Modul-Global entfernt
  - `[low]` `[patch]` "kein Netz" behauptet, nicht erzwungen — modul-lokaler Socket-Guard
  - `[low]` `[patch]` added-Kappungspfad ungetestet — Test 90+3 ergänzt
  - `[low]` `[patch]` zwei Zählmuster für dieselbe Sache — einheitlich DELETE RETURNING
  - `[low]` `[patch]` Config-Schema-Asymmetrie unkommentiert — als bewusste Entscheidung dokumentiert
  - `[low]` `[reject]` Diff-Erzeugung des Reviews ließ seed/README aus — Review-Artefakt, Reviewer las die Datei direkt (kompensiert)

## Verification

**Commands:**
- `uv run pytest core/ pipeline/ api/` -- expected: alle grün inkl. neuer Integrationstests
- `uv run squadvector-pipeline build --beispiel && uv run squadvector-pipeline mark-example <version>` -- expected: Fixierung geloggt, DQ grün, example.json gesetzt
- `DATA_DIR=$(mktemp -d) uv run squadvector-pipeline seed-import` -- expected: seed-Kopie übernommen und aktiviert
- `cd web && npm run build` -- expected: grün (keine Schema-Änderung erwartet)

**Manual checks (if no CLI):**
- Frisches DATA_DIR, dev.sh, http://localhost:3001/spiele: Tagesliste mit Wettbewerben, live-Spiel mit Minute in der Liste, Spieldetail des beendeten Belegfalls vollständig

## Auto Run Result

**Status:** done (Review-Pass mit 15 Patches, kein Loopback)

**Umgesetzte Änderung:** Beispiel-Fixierung als optionale Build-Phase (`build --beispiel`, config-getrieben über `configs/beispiel_fixierung.yaml`, hart validiert): Belegtag 09.05.2026 mit 15 beendeten Spielen in vier Wettbewerben, Wolfsburg–Bayern live fixiert bei Minute 63 (Zwischenstand 0:1 aus den Events, Panels konsistent gekappt) und Atlético–Celta anstehend (Panels bereinigt, Absencen greifen). Beispiel-Snapshot 0028 gebaut, per mark-example markiert und als 17-MB-Repo-Kopie nach `seed/0028_20260712/` übernommen (ersetzt den Epic-1-Stand). Neues Integrationstest-Modul `api/tests/test_seed_integration.py` (14 Tests) nutzt die Repo-seed über den regulären seed-import als kanonische Fixture: alle Match-Center-Endpoints, Absence-Verträge, 404, Latenz-Schranke.

**Review-Befunde:** 15 Patches (2 medium, 13 low), 0 deferred, 1 rejected. Details im Review Triage Log.

**Verifikation:** 601 pytest grün (inkl. Integrationstests gegen die committete seed-Kopie); Beispiel-Build DQ-grün mit Fixierungs-Ausweis im Manifest; Offline-Gutachter-Flow real geprüft: leeres DATA_DIR, dev.sh, Seed-Import übernimmt 0028 automatisch, Tagesliste des 09.05. zeigt beendet/live (roter Punkt, 63')/anstehend im Browser (Screenshot); regulärer Folge-Build 0029 aktiv, Beispiel-Version bleibt markiert; npm run build grün.

**Restrisiken:** Die Fixierung ist eine deklarierte Demo-Überlagerung (cutoff bleibt der reale Stichtag, im Manifest und README dokumentiert). Beim nächsten seed-Update den --beispiel-Schritt aus dem README befolgen. StatsBomb-Attribution entfällt (keine StatsBomb-Daten enthalten, AC-konform).
