---
title: 'Story 1.5: Datenqualitäts-Gate für die Snapshot-Freigabe'
type: 'feature'
created: '2026-07-12'
status: 'done'
review_loop_iteration: 0
baseline_revision: 'NO_VCS (Hash-Manifest: scratchpad baseline-1-5.txt)'
final_revision: 'NO_VCS'
followup_review_recommended: false
context:
  - '{project-root}/studie/implementation-artifacts/epic-1-context.md'
  - '{project-root}/studie/planning-artifacts/architecture/architecture-wbs_final_project-2026-07-10/ARCHITECTURE-SPINE.md'
warnings: []
---

<intent-contract>

## Intent

**Problem:** Der Snapshot-Build aus 1.4 aktiviert ungeprüft. Fehlerhafte Datenstände (Duplikate, kaputte Summen, Schein-Nullen, Ausreißer) würden aktiv und vergiften alle Folge-Features.

**Approach:** DQ-Check-Framework, das je Build in Staging läuft: mindestens die vier Check-Typen Duplikate, Minuten-Summen je Saison, NULL-Semantik und Ausreißer, Befunde als Snapshot-Tabelle `meta.dq_findings` plus Manifest-Zusammenfassung. Das Gate sitzt zwischen Build und Aktivierung: kritische Befunde blockieren (Snapshot bleibt in Staging, aktiver Snapshot unverändert, Klartext im Log), unkritische aktivieren mit Ausweis. Schwellen und Schweregrade je Check-Typ leben in `configs/domain.yaml` und fließen als `meta.parameters`. Der Daten-Bereich rendert die Befunde als App-View.

## Boundaries & Constraints

**Always:**
- Das Gate ist der letzte Schritt vor `activate()` (die 1.4-Schnittstelle bleibt: build → DQ → activate). Bei kritischem Befund: kein rename nach `snapshots/`, Verzeichnis bleibt in `.staging/`, `active.json` unangetastet, Build-Exit ≠ 0 mit dem blockierenden Befund im Klartext.
- Check-Typen mindestens: Duplikate (konfigurierte Key-Spalten je Tabelle), Minuten-Summen je Saison (Spieler-Einsatzminuten gegen Plausibilitätsband), NULL-Semantik (Schein-Null-Häufung in Spalten, die laut Konvention NULL tragen), Ausreißer (numerische Spalten gegen konfigurierte Wertebereiche). Checks, deren Ziel-Tabellen im Snapshot (noch) nicht existieren oder leer sind, melden den Status "nicht anwendbar" statt zu scheitern — der Prüfumfang bleibt sichtbar und wächst mit den Daten späterer Epics.
- Alle Schwellen und die Schweregrad-Klassifikation (kritisch/unkritisch) je Check-Typ genau einmal in `configs/domain.yaml` (dq-Sektion), als `meta.parameters` in Snapshot und API. Kein Hardcoding.
- Befundbericht ist eine strukturierte Snapshot-Tabelle (`meta.dq_findings`: Check-Typ, Schweregrad, Tabelle/Quelle, Messwert, Schwelle, deutsche Beschreibung), Manifest trägt die Zusammenfassung (Anzahl je Schweregrad, Gate-Entscheid).
- Seed-Import bleibt DQ-frei (Gate ist dort der Schema/Manifest-Check, AD-2).
- API: `GET /api/data/dq` mit meta-Envelope (Befunde plus Prüfumfang), ohne Snapshot data null. Web: DQ-Sektion im Daten-Bereich, deutsche Beschreibungen kommen aus dem Backend, Leerzustand ohne Befunde zeigt den Prüfumfang.
- pytest belegt beide Gate-Pfade über synthetische Fixtures (ein kritischer, ein unkritischer Befund).
- Niemals `git commit` oder `git push`.

**Block If:**
- (keine über die Standard-Blocker hinaus)

**Never:**
- Kein ID-Mapping, keine Prüf-Queue (1.6), keine Jobs (1.7). Keine neuen Datenquellen oder stats-Tabellen — die Minuten-Summen- und weitere daten-abhängige Checks werden implementiert und synthetisch getestet, laufen im Realbestand als "nicht anwendbar", bis die Tabellen existieren.
- Kein Umbau der 1.4-Aktivierungs-Mechanik über den Gate-Einschub hinaus.
- Keine Auto-Reparatur von Befunden (nur Bericht und Gate).

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Sauberer Build | Realbestand ohne Befunde | DQ läuft, 0 Befunde, Aktivierung, Manifest weist Gate-Entscheid und Prüfumfang aus | No error expected |
| Kritischer Befund | Fixture-Build mit kritischem Befund | Keine Aktivierung, Verzeichnis bleibt in .staging, active.json unverändert, Exit ≠ 0, Befund im Log | Klartext, kein Traceback |
| Unkritischer Befund | Fixture-Build mit unkritischem Befund | Aktivierung, Befund in meta.dq_findings und Manifest ausgewiesen | No error expected |
| Nicht anwendbar | Check-Ziel-Tabelle fehlt/leer | Check meldet "nicht anwendbar" im Bericht, kein Fehler, Gate unbeeinflusst | No error expected |
| Check crasht | Check wirft intern | Befund "Check fehlgeschlagen" mit Schweregrad kritisch (konservativ), Gate blockiert | Kein Build-Traceback |
| DQ-View | Aktiver Snapshot mit Befunden | Tabelle mit Schweregrad, Tabelle/Quelle, deutscher Beschreibung | No error expected |
| DQ-View leer | Aktiver Snapshot ohne Befunde | Leerzustand mit sichtbarem Prüfumfang (welche Checks liefen, welche nicht anwendbar) | No error expected |
| Schwellen kaputt | domain.yaml dq-Sektion fehlt/invalid | Build bricht vor den Checks mit deutscher Meldung | Exit ≠ 0, Klartext |

</intent-contract>

## Code Map

Bestand (erweitern):

- `configs/domain.yaml` — dq-Sektion: je Check-Typ Schwellen und severity (kritisch/unkritisch), Ziel-Tabellen/Spalten-Konfiguration
- `pipeline/src/squadvector_pipeline/snapshot/build.py` — Gate-Einschub zwischen Manifest-Schreiben und rename/activate; Manifest um dq-Zusammenfassung
- `core/src/squadvector_core/schema.py` — Manifest-Modell um dq-Feld (Zusammenfassung) erweitern
- `api/src/squadvector_api/main.py` — `GET /api/data/dq` (Befunde + Prüfumfang, meta-Envelope, def nicht async)
- `web/src/app/daten/daten-uebersicht.tsx` + `web/src/lib/api/use-data.ts` — DQ-Sektion (Befund-Tabelle, Leerzustand mit Prüfumfang)
- Codegen-Artefakte (openapi.json, types.gen.ts)

Neu:

- `pipeline/src/squadvector_pipeline/snapshot/dq.py` — Check-Framework: Check-Vertrag (name, typ, ziel, run(con, cfg) → Befunde/nicht-anwendbar), die vier Check-Implementierungen, Gate-Entscheid, Schreiben von `meta.dq_findings`
- `pipeline/tests/test_snapshot_dq.py` — synthetische Fixtures: kritischer Befund blockiert, unkritischer aktiviert, nicht-anwendbar, crashender Check → kritisch, Schwellen-Validierung

## Tasks & Acceptance

**Execution:**
- [x] `configs/domain.yaml` -- dq-Sektion: duplicates (Key-Spalten je Tabelle, Schwelle 0 Duplikate, kritisch), minutes_sum (Plausibilitätsband je Spieler-Saison, unkritisch), null_semantics (max. 0-Anteil je konfigurierter Spalte, unkritisch), outliers (Wertebereiche je Spalte, unkritisch; Beispiel: Füllgrade [0,1] auf meta.coverage, kritisch bei Verletzung) — Startwerte justierbar -- AR-13
- [x] `pipeline/.../snapshot/dq.py` -- Check-Vertrag plus vier Checks, nicht-anwendbar-Status, crashender Check wird konservativ kritischer Befund, Gate-Entscheid (kritisch blockiert), `meta.dq_findings`-Schreiber -- FR-48, AR-16
- [x] `build.py` + `schema.py` -- Gate zwischen Manifest und rename: bei kritisch bleibt das Verzeichnis in .staging und der Build endet Exit ≠ 0 mit Klartext; Manifest-dq-Zusammenfassung (counts je Schweregrad, Entscheid, Prüfumfang) -- FR-48, AR-3
- [x] `pipeline/tests/test_snapshot_dq.py` -- beide Gate-Pfade synthetisch (kritisch blockiert und active.json unverändert; unkritisch aktiviert mit Ausweis), nicht-anwendbar, Check-Crash, kaputte dq-Config -- FR-48, AR-18
- [x] `api/` -- `GET /api/data/dq` (Befunde, Prüfumfang, parameters), Tests (mit/ohne Befunde, ohne Snapshot) -- AR-11, AR-16
- [x] Codegen + `web/` -- DQ-Sektion im Daten-Bereich: Befund-Tabelle (Schweregrad-Label Klartext, Tabelle/Quelle, Beschreibung), Leerzustand mit Prüfumfang -- AR-16, UX-DR14
- [x] Realer Build -- `build` gegen den Bestand: DQ läuft, Gate-Entscheid im Manifest, neuer Snapshot aktiv (erwartet 0 kritische Befunde; falls real kritisch: Gate-Blockade ist das korrekte Verhalten, Befund dokumentieren) -- FR-48
- [x] Verifikation -- Commands unten -- Testable-Standard

**Acceptance Criteria:**
- Given ein Snapshot-Build in Staging, when die DQ-Checks laufen, then prüfen sie mindestens Duplikate, Minuten-Summen je Saison, NULL-Semantik und Ausreißer und schreiben einen Befundbericht als strukturierte Snapshot-Tabelle, mit Schwellen und Schweregrad-Klassifikation genau einmal in configs/domain.yaml als meta.parameters (FR-48, AR-16, AR-13).
- Given eine Test-Fixture mit synthetischem kritischem und unkritischem Befund, when die Gate-Tests laufen, then belegt pytest Blockade bzw. Aktivierung mit Ausweis (FR-48, AR-18).
- Given ein Build mit kritischem Befund, when das Gate entscheidet, then bleibt der Snapshot in Staging, der aktive Snapshot unverändert und das Log nennt den Befund im Klartext (FR-48, AR-3).
- Given ein Build mit ausschließlich unkritischen Befunden, when das Gate entscheidet, then aktiviert der Snapshot mit Ausweis in Manifest und Befundbericht (FR-48, AR-3).
- Given ein aktiver Snapshot mit Befundbericht, when die DQ-Befunde im Daten-Bereich öffnen, then rendert der Bericht als App-View mit Schweregrad, Tabelle/Quelle und deutscher Beschreibung aus dem Backend (AR-16, AR-11).
- Given ein Snapshot ohne Befunde, when die DQ-View öffnet, then zeigt sie einen Leerzustand mit sichtbarem Prüfumfang (UX-DR14).

## Spec Change Log

## Review Triage Log

### 2026-07-12 — Review pass
- intent_gap: 0
- bad_spec: 0
- patch: 18: (high 0, medium 5, low 13)
- defer: 0
- reject: 2
- addressed_findings:
  - `[medium]` `[patch]` Per-Target-severity wurde außer bei outliers still ignoriert (stille Fehlklassifikation des Gates) — Override für alle vier Check-Typen mit strikter Validierung
  - `[medium]` `[patch]` Unbekannte Check-Typen und Target-Keys liefen still ins Leere — Config-Validierung lehnt ab und nennt die bekannten Typen
  - `[medium]` `[patch]` Crash-Pfad meldete "geprueft" im Scope und leakte englische Exception-Texte — Status "fehlgeschlagen", deutsche Beschreibung mit kompaktem Grund, column-Fallback
  - `[medium]` `[patch]` NaN-Kette: .nan-Schwellen akzeptiert, NaN-Messwerte hätten ungültiges JSON/500 erzeugt — isfinite-Validierung, NaN→NULL beim Schreiben und im API-Mapping
  - `[medium]` `[patch]` Aktiver Snapshot ohne DQ-Tabellen (Alt-Seed) hätte englischen CatalogError als data_status gezeigt — definierte deutsche Verweigerung mit Build-Anleitung
  - `[low]` `[patch]` Grenzbefund-Formatierung (6g plus Kollisions-Präzision), Staging-Räum-Logzeile, json.dumps-Guard, YAML-Duplikat-Keys, doppelte Targets plus max_duplicates je Target, check_type-Vereinheitlichung, View-taugliche Existenz-Probe, Grenzwert-/Recovery-/Sortierungs-Tests, Web-Sammel (Leerzustände differenziert, Envelope-Konsistenz, React-Keys, Beschreibungs-Umbruch) (13 Einzel-Patches)
- Rejects: Staging-Räumung des blockierten Snapshots beim nächsten Build ist AD-2 by design (jetzt mit Logzeile), Ziel-Tabellen-Tippfehler vs. künftige Tabellen prinzipbedingt nicht unterscheidbar (Prüfumfang macht es sichtbar).

## Design Notes

- Check-Vertrag schlank: eine Liste von Check-Objekten (kein Plugin-System), jedes deklariert Typ, Ziel-Tabelle(n) und liest seine Schwellen aus der dq-Config. Rückgabe: Liste Befunde (leer = grün) oder NotApplicable mit Grund.
- Prüfumfang = je Check: gelaufen/nicht anwendbar (mit Grund). Landet in meta.dq_findings (status-Spalte) oder separater kleiner Tabelle meta.dq_scope — eine der beiden, konsistent für API und Leerzustand.
- Minuten-Summen-Check ist auf die künftige Spieler-Saison-Tabelle konfiguriert (stats.player_season_stats, Spalten-Namen in der Config) — im Realbestand nicht anwendbar, per Fixture getestet. Kein Vorbau der Tabelle.
- Die Fixture-Tests bauen Mini-Staging-Snapshots mit synthetischen Tabellen (das 1.4-Test-Muster für Staging/activate wiederverwenden).
- Schweregrad-Klassifikation lebt in der Config je Check-Typ, damit ein Typ später umklassifiziert werden kann, ohne Code anzufassen (AD-9-Prinzip).
- Web: die Daten-Seite wächst um eine Sektion; kein neuer Top-Level-Bereich, keine neue Route.

## Verification

**Commands:**
- `uv run --package squadvector-pipeline pytest pipeline/ -q` -- expected: grün inkl. Gate-Pfade
- `uv run --package squadvector-api pytest api/ -q` -- expected: grün inkl. dq-Endpoint
- `DATA_DIR=$HOME/squadvector-data uv run squadvector-pipeline build` -- expected: DQ läuft, Gate-Entscheid im Log und Manifest, bei 0 kritischen aktiviert
- `cd web && npm run codegen && npm run build` -- expected: grün, Drift-Check ok
- API-Smoke (freier Port): `/api/data/dq` liefert Befunde/Prüfumfang mit meta-Envelope; ohne Snapshot (Test) data null -- expected: 200, deutsch
- Web /daten (Smoke): DQ-Sektion rendert (Befunde oder Leerzustand mit Prüfumfang) -- expected: sichtbar im Client-Bundle/SSR

**Manual checks (if no CLI):**
- Log eines Fixture-Builds mit kritischem Befund nennt den Befund im Klartext vor dem Abbruch


## Auto Run Result

Status: done

**Umgesetzte Änderung:** Story 1.5 komplett — DQ-Gate: Check-Framework mit vier Check-Typen (Duplikate, Minuten-Summen, NULL-Semantik, Ausreißer) läuft je Build in Staging, Befunde als meta.dq_findings plus Prüfumfang meta.dq_scope (geprueft/nicht_anwendbar/fehlgeschlagen), Gate zwischen Manifest und Aktivierung (kritisch blockiert mit Snapshot-in-Staging und Klartext, unkritisch aktiviert mit Ausweis), Schwellen und Schweregrade ausschließlich in configs/domain.yaml mit strikter Validierung (unbekannte Keys, NaN, Duplikat-Keys abgelehnt), GET /api/data/dq und DQ-Sektion im Daten-Bereich mit differenzierten Leerzuständen. Realer Build 0004_20260712 mit bestandenem Gate aktiv, als Beispiel markiert und als seed/-Kopie mit DQ-Bericht abgelegt.

**Review-Befunde:** 18 Patches (5 medium, 13 low), 2 rejects (by design), kein intent_gap, kein bad_spec.

**Verifikation:** pytest 29+107+20 grün (inkl. Gate-Pfade beidseitig, Grenzwerte exakt, Recovery nach Blockade, Crash-Pfad, NaN, Sortierung), Codegen und Web-Build mit Drift-Check grün, realer Build mit Gate-Log, API-Smoke /api/data/dq gültiges JSON mit scope, Seed-Import des neuen Beispiel-Snapshots verifiziert.

**Restrisiken:** minutes_sum- und null_semantics-Checks laufen im Realbestand als "nicht anwendbar", bis Epic 2/3 die stats-Tabellen liefern (synthetisch getestet). Kein Commit (Projektregel).