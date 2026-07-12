---
title: 'Story 1.7: Job-Infrastruktur und nutzergesteuerter Refresh'
type: 'feature'
created: '2026-07-12'
status: 'done'
review_loop_iteration: 0
baseline_revision: 'NO_VCS (Hash-Manifest: scratchpad baseline-1-7.txt, chmod 444)'
final_revision: 'NO_VCS'
followup_review_recommended: true
context:
  - '{project-root}/studie/implementation-artifacts/epic-1-context.md'
  - '{project-root}/studie/planning-artifacts/architecture/architecture-wbs_final_project-2026-07-10/ARCHITECTURE-SPINE.md'
warnings: [oversized]
---

<intent-contract>

## Intent

**Problem:** Der Datenstand lässt sich nur per manueller CLI aktualisieren. Es fehlt die Job-Infrastruktur (detachte Läufe, Status, Abbruch) und der nutzergesteuerte Refresh mit Protokoll je Quelle — die Andockstelle aller späteren Epics.

**Approach:** Jobs als detachte Subprozesse der Pipeline-CLI mit `data/jobs/<id>/status.json` (festes Enum, Phase, Fortschritt je Quelle, PID, Heartbeat, atomar) und Klartext-Log. Die API startet Refresh-Jobs, liest Status nur (Kurz-Polling `GET /api/jobs/{id}`), re-discovert nach Neustart und markiert verwaiste Jobs. Single-Flight über ein OS-Lockfile `data/jobs/.lock` (vereinheitlicht das 1.4-Build-Lock), Abbruch kooperativ per Cancel-Datei mit dem DQ-Gate als Point of no Return. Der Refresh zieht inkrementell aktuelle Spieltage der über den Registry-Vertrag angemeldeten Quellen (ESPN als verprobte Spielplan-/Ergebnis-Quelle, Transfermarkt-Register-Dateien als zweite reale Quelle), baut danach den Snapshot durch das DQ-Gate und aktiviert. Refresh-Ansicht im Daten-Bereich mit Fortschritt, Protokoll und Einzel-Retry je Quelle.

## Boundaries & Constraints

**Always:**
- Job-Modell bindend (AD-6): Verzeichnis `data/jobs/<id>/` mit `status.json` (Zustands-Enum queued/running/succeeded/failed/cancelled, Phase, Fortschritt je Quelle/Phase, PID, Heartbeat-Timestamp; atomar via Temp plus rename) und Klartext-Log. Der Status-Kanal gehört exklusiv dem Job-Prozess, die API liest nur.
- Kurz-Polling `GET /api/jobs/{id}` nur während aktiver Läufe (Frontend pollt nur bei laufendem Job), kein WebSocket, kein SSE, keine Queue.
- Re-Discovery: API findet Jobs nach Neustart im Dateisystem; verwaist = PID tot oder Heartbeat älter als Schwelle → Status failed mit Klartext-Grund "verwaist".
- Single-Flight: höchstens ein Pipeline-Job gleichzeitig, OS-Lockfile `data/jobs/.lock`, das API-Trigger UND manuelle CLI-Läufe nehmen (build, refresh, seed-import, mark-example) — löst das 1.4-Lock `snapshots/.build.lock` ab (Migration: alte Konstante ersetzen).
- Abbruch kooperativ: API schreibt `data/jobs/<id>/cancel`, der Job pollt an Phasengrenzen; nach bestandenem DQ-Gate ist Cancel wirkungslos (Point of no Return, Endzustand succeeded). Abbruch verwirft den Staging-Snapshot, Quell-Bestand bleibt.
- Refresh inkrementell: nur aktuelle Spieltage der registrierten Quellen (soccerdata current-season-Semantik), kein Re-Scrape vorhandener Spiele, Rate Limits und Sequenzialität wie Inventur (dieselbe Drossel-/Budget-Mechanik). Registrierte Quellen über einen Registry-Vertrag (Name, refresh(ctx)-Fähigkeit), an dem spätere Epics andocken, ohne das Job-Framework zu ändern: mindestens `espn` (verprobte Spielplan-/Ergebnis-Quelle) und `transfermarkt-register` (R2-Dateien neu laden, wenn Remote-Stand neuer — löst den 1.6-Defer "Register-Refresh"), plus Dummy-Quellen-Test.
- Fehler-Isolation: eine ausgefallene Quelle wird als fehlgeschlagen protokolliert (Log plus Coverage mit source_failed-Kennzeichnung in der Matrix), übrige Quellen laufen weiter, kein Gesamtabbruch. Nach den Quell-Läufen: Snapshot-Build durch DQ-Gate, Aktivierung; Chip und globale Query-Invalidierung wirken (bestehende 1.4-Mechanik).
- Job-Verzeichnisse: die letzten N bleiben (domain.yaml), Aufräumen nur per explizitem CLI-Befehl.
- Web (Daten-Bereich, Refresh-Sektion): Start-Button, je Quelle Fortschritt und Status, einsehbares Protokoll je Quelle, Einzel-Retry für fehlgeschlagene Quellen (Refresh nur dieser Quelle), Phasen-Wechsel und Abschluss per aria-live, deutsche Texte.
- Niemals `git commit` oder `git push`.

**Block If:**
- (keine über die Standard-Blocker hinaus)

**Never:**
- Keine CV-Jobs (Epic 8 nutzt dasselbe Framework später), keine neuen Scraping-Quellen, keine Browser-Quellen im Refresh dieser Iteration.
- Kein Live-Polling von Spielständen (das UX-Polling-Verbot betrifft Live-Scores; Job-Fortschritt ist die erlaubte Ausnahme laut AD-6).
- Kein Task-Queue-Framework, kein Prozess-Manager über subprocess/OS-Mittel hinaus.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Refresh-Start | POST /api/jobs/refresh | Job-ID, detachter Prozess, status.json queued→running, UI pollt | No error expected |
| Doppel-Start | Zweiter Start während Lauf | Definierte Ablehnung mit Verweis auf laufenden Job (Lock) | 409 problem+json deutsch |
| API-Neustart | Laufender Job, API restart | Job re-discovert, weiter sichtbar | No error expected |
| Verwaist | PID tot oder Heartbeat alt | Status failed, Grund "verwaist", UI zeigt es | Kein Dauerläufer |
| Abbruch | Cancel während Quell-Phase | Job endet cancelled an Phasengrenze, Staging verworfen, Bestand intakt | No error expected |
| Abbruch spät | Cancel nach DQ-Gate | Wirkungslos, Job endet succeeded | Vermerk im Log |
| Quelle fällt aus | Eine Quelle wirft | Quelle failed im Protokoll, übrige laufen, Coverage zeigt source_failed | Kein Gesamtabbruch |
| Einzel-Retry | Retry der gescheiterten Quelle | Neuer Job nur für diese Quelle | No error expected |
| Dummy-Quelle | Test registriert Dummy | Refresh führt sie aus, UI zeigt sie, kein Framework-Code geändert | No error expected |
| Inkrementell | Vorhandener Bestand | Nur aktuelle Spieltage neu, historische Dateien unangetastet | No error expected |
| Job-Status-API | GET /api/jobs/{id} unbekannt | 404 problem+json deutsch | Kein 500 |
| Erfolg | Refresh + Gate bestanden | Neuer Snapshot aktiv, Chip aktualisiert, Queries invalidiert | No error expected |

</intent-contract>

## Code Map

Bestand (erweitern):

- `configs/domain.yaml` — jobs-Sektion: heartbeat_intervall/verwaist-Schwelle (Sekunden), jobs_keep_last
- `pipeline/src/squadvector_pipeline/cli.py` — Subcommands `refresh [--source X] [--job-id ID]`, `jobs-cleanup`; build/seed-import/mark-example auf das neue Lock umstellen
- `pipeline/src/squadvector_pipeline/snapshot/build.py` — Lock-Konstante ersetzen (data/jobs/.lock), Cancel-Check-Hook an Phasengrenzen (vor DQ = abbrechbar, danach nicht)
- `pipeline/src/squadvector_pipeline/inventory/` — Drossel/Budget wiederverwenden (Import, keine Kopie)
- `api/src/squadvector_api/main.py` — POST /api/jobs/refresh (detacht, mit optionalem source-Filter), GET /api/jobs/{id}, GET /api/jobs (aktueller/letzte), Re-Discovery und Verwaist-Erkennung beim Lesen
- `web/src/app/daten/daten-uebersicht.tsx` — Refresh-Sektion einbinden
- Codegen-Artefakte

Neu:

- `core/src/squadvector_core/jobs.py` — Job-Status-Modell (Enum, Phasen, Fortschritt je Quelle), atomare Schreib-/Lese-Helfer, Verwaist-Logik (geteilt von Pipeline und API)
- `pipeline/src/squadvector_pipeline/jobs/{__init__,runner}.py` — Job-Prozess-Rahmen: status.json-Pflege mit Heartbeat-Thread, Log-Datei, Cancel-Polling, Lock-Nahme
- `pipeline/src/squadvector_pipeline/refresh/{__init__,sources}.py` — Refresh-Registry-Vertrag plus Quellen espn (current-season-Delta) und transfermarkt-register (Remote-Stand-Vergleich, Neuladen bei neuer)
- `web/src/app/daten/refresh.tsx` — Refresh-Sektion (Start, Fortschritt je Quelle, Protokoll-Anzeige, Einzel-Retry, aria-live, Polling nur bei aktivem Job)
- Tests: `core/tests/test_jobs.py`, `pipeline/tests/test_jobs_runner.py`, `test_refresh_sources.py` (inkl. Dummy-Quellen-Registrierung), `api/tests/test_jobs_api.py`

## Tasks & Acceptance

**Execution:**
- [x] `configs/domain.yaml` + `core/jobs.py` + Tests -- Status-Modell (Enum, Phase, Fortschritt je Quelle, PID, Heartbeat), atomares Schreiben/Lesen, Verwaist-Prüfung (PID via os.kill(pid,0), Heartbeat-Schwelle) -- AR-10
- [x] `pipeline/jobs/runner.py` + Lock-Vereinheitlichung -- Job-Rahmen (Verzeichnis, status.json-Pflege, Heartbeat, Log, Cancel-Poll an Phasengrenzen, Lock data/jobs/.lock), build/seed-import/mark-example auf dasselbe Lock, altes .build.lock entfernt -- AR-10
- [x] `pipeline/refresh/` + CLI `refresh` -- Registry-Vertrag, espn-Refresh (nur aktuelle Saison/Spieltage, kein Re-Scrape: bestehende Cache-Dateien historischer Saisons bleiben byte-identisch), transfermarkt-register-Refresh (Remote-Last-Modified-Vergleich, 1 HEAD/GET je Datei), danach Build durch DQ-Gate mit Aktivierung; Fehler-Isolation je Quelle mit source_failed in die Coverage -- FR-47, NFR-2, NFR-3
- [x] Dummy-Quellen-Test -- Test registriert eine Dummy-Quelle über den Registry-Vertrag, Refresh führt sie aus, ohne Job-Framework-Änderung (Nachweis: kein Diff an runner.py nötig) -- FR-47
- [x] `api/` -- POST /api/jobs/refresh (Lock-Ablehnung 409 mit laufender Job-ID, detachter Start via Popen start_new_session, optional source), GET /api/jobs/{id} und /api/jobs (Re-Discovery, Verwaist-Markierung beim Lesen, 404 problem+json), POST /api/jobs/{id}/cancel (Cancel-Datei); Tests mit Fake-Job-Verzeichnissen -- AR-10, AR-11
- [x] Codegen + `web/refresh.tsx` -- Start-Button, Quellen-Tabelle (Fortschritt, Status, Log-Auszug aufklappbar), Einzel-Retry-Button je gescheiterter Quelle, Abbrechen-Button, aria-live für Phasenwechsel/Abschluss, Polling (2s) nur bei aktivem Job -- FR-47, UX-DR20, UX-DR16
- [x] Realer Lauf -- Refresh aus der API starten (espn plus transfermarkt-register), Job durchläuft, Snapshot aktiviert, Chip/Invalidierung wirken; Abbruch-Test real (Cancel in Quell-Phase); Verwaist-Test (Job-Prozess killen) -- FR-47, AR-10
- [x] Verifikation -- Commands unten -- Testable-Standard

**Acceptance Criteria:**
- Given ein aus der App gestarteter Refresh, when der Job anläuft, then läuft er als detachter Subprozess mit status.json (Enum, Phase, Fortschritt, PID, Heartbeat, atomar) und Klartext-Log, die API liest nur und liefert per Kurz-Polling GET /jobs/{id} ohne WebSocket/SSE/Queue (AR-10).
- Given ein laufender Job und ein API-Neustart, when die API startet, then re-discovert sie Jobs aus dem Dateisystem, und Jobs ohne aktuellen Heartbeat werden als fehlgeschlagen mit Grund "verwaist" markiert (AR-10).
- Given ein laufender Refresh, when ein zweiter startet, then lehnt das OS-Lockfile definiert ab mit Verweis auf den laufenden Job, und Abbruch wirkt kooperativ über die Cancel-Datei mit dem DQ-Gate als Point of no Return (AR-10).
- Given ein vorhandener Bestand, when der Refresh läuft, then zieht er nur inkrementelle Inhalte der registrierten Quellen ohne Re-Scrape vorhandener Spiele, hält Rate Limits sequenziell ein, mindestens die verprobte Spielplan-/Ergebnis-Quelle ist registriert, und ein Test registriert eine Dummy-Quelle über den Registry-Vertrag ohne Framework-Änderung (FR-47, NFR-2, AR-18).
- Given eine ausgefallene Quelle, when der Refresh fortsetzt, then ist nur diese Quelle fehlgeschlagen protokolliert, die übrigen laufen weiter, und die Daten-Bereich-Views kennzeichnen source_failed statt ganzer Seiten (FR-47, NFR-3, UX-DR3).
- Given die Refresh-Ansicht, when ein Lauf läuft oder abgeschlossen ist, then zeigt sie je Quelle Fortschritt, Status, einsehbares Protokoll und Einzel-Retry, mit aria-live-Ansagen für Phasen und Abschluss (FR-47, UX-DR20, UX-DR16).
- Given ein erfolgreicher Refresh, when der neue Snapshot das Gate besteht und aktiviert, then aktualisiert sich der Datenstand-Chip und das Frontend invalidiert global (AR-12, UX-DR2).

## Spec Change Log

## Review Triage Log

### 2026-07-12 — Review pass
- intent_gap: 0
- bad_spec: 0
- patch: 24: (high 0, medium 9, low 15)
- defer: 0
- reject: 0
- addressed_findings:
  - `[medium]` `[patch]` TOCTOU der Verwaist-Persistenz konnte legitime Endzustände überschreiben — Re-Read vor Persistenz, nur nicht-terminal wird überschrieben
  - `[medium]` `[patch]` Zombie-PIDs galten als lebendig (Persistenz griff nie, Zombies sammelten sich am uvicorn) — /proc-Zombie-Erkennung plus Popen-Reaping
  - `[medium]` `[patch]` Lock-Probe nahm kurz das Exklusiv-Lock (falsche Ablehnungen möglich) — Owner-Datei-Mechanik, Probe rein lesend, 409 nennt den Owner
  - `[medium]` `[patch]` Start-Race-Fenster über den Python-Kaltstart plus 500 nach Start-Timeout trotz laufendem Job — Aktiv-Job-Prüfung vor Spawn, synthetische queued-Antwort
  - `[medium]` `[patch]` source_failed-Kette für transfermarkt-register gerissen (Namens-Mismatch zur Coverage) — coverage_sources-Mapping mit Fallback-Zeile
  - `[medium]` `[patch]` Unerwartete Exceptions ließen Jobs eingefroren auf running — except Exception mit finish_failed (Job-Kontrakt)
  - `[medium]` `[patch]` Heartbeat-Thread starb an transientem Schreibfehler — try im Loop
  - `[medium]` `[patch]` Alle Quellen fehlgeschlagen aktivierte trotzdem einen Snapshot — failed ohne Build
  - `[medium]` `[patch]` Temp-Dateiname nur PID-basiert (Threadpool-Race) plus UI-Sammel (Pin auf terminalen Job, Fehlerpfade ohne Start-Knopf, Poll-Stopp bei Fehler, sichtbarer Ansage-Zähler)
  - `[low]` `[patch]` 15 weitere (Cleanup-Härtung mit Config-Schwelle und Lebend-Schutz, Eingabe-Guards inkl. source-422 und Cancel-Race, Enum-Validierung beim Schreiben, Deque-Cap, TM-Fehler-Isolation je Datei, budget_stopp als eigener Status, Log-Doppelung, öffentliche Ingest-Helfer, Config-Cache u. a.)

## Design Notes

- Job-ID: `<UTC-Timestamp>_<kurzer Zufall aus os.urandom>` — sortierbar und kollisionsfrei; Job-Typ (refresh) im status.json.
- Detach: API startet `uv run squadvector-pipeline refresh --job-id <id> [--source X]` via Popen(start_new_session=True, stdout/stderr → Log-Datei); der CLI-Prozess selbst pflegt status.json (Heartbeat-Thread, daemon).
- Verwaist-Erkennung ausschließlich lesend in core.jobs (PID-Check plus Heartbeat-Alter); die API persistiert die Verwaist-Markierung NICHT (Status-Kanal gehört dem Job), sie überlagert sie beim Lesen — Ausnahme laut AC "markiert": die API darf einen finalen failed-Status atomar schreiben, wenn der Prozess sicher tot ist (PID weg); Kommentar mit dieser Begründung.
- source_failed in der Coverage: der Build kennt die Quell-Ausfälle des Refresh-Laufs (Job-Kontext-Datei) und kennzeichnet betroffene Coverage-Zeilen; die Matrix zeigt das bestehende Absenz-Muster (UX-DR3), kein neues Enum nötig (Stufe bleibt, Kennzeichnung als Flag-Spalte).
- Cancel-Poll-Punkte: zwischen Quellen, vor Ingest, vor Mapping, vor DQ. Nach DQ-Entscheid keine Poll-Punkte mehr (Point of no Return).
- transfermarkt-register-Refresh: HEAD auf die R2-URLs, Last-Modified gegen Meta-Datei; nur bei neuer laden (atomar, bestehendes Muster). reep bleibt statisch (CC0-Register, Refresh bei Bedarf manuell).
- Polling-Hook (useJob) mit refetchInterval nur solange status queued/running; nach Endzustand einmalige Invalidierung der Daten-Queries.
- jobs-Sektion in domain.yaml: heartbeat_seconds 5, orphan_after_seconds 30, jobs_keep_last 10.

## Verification

**Commands:**
- Alle drei pytest-Suiten -- expected: grün inkl. jobs/refresh/api-Tests
- `DATA_DIR=$HOME/squadvector-data uv run squadvector-pipeline refresh` (manuell, ohne API) -- expected: Job-Verzeichnis mit status.json-Verlauf, Log, neuer Snapshot aktiviert
- API-Lauf: POST /api/jobs/refresh, Polling GET /api/jobs/{id} bis Endzustand, danach /api/meta (neue snapshot_id) -- expected: Zustandsfolge queued→running(Phasen)→succeeded
- Doppel-Start während Lauf -- expected: 409 mit laufender Job-ID
- Cancel-Test: Start, sofort POST cancel -- expected: cancelled an Phasengrenze, active.json unverändert, Staging geräumt beim nächsten Lauf
- Verwaist-Test: Job-Prozess killen (SIGKILL), GET /api/jobs/{id} -- expected: failed mit Grund "verwaist"
- `cd web && npm run codegen && npm run build` -- expected: grün
- Web-Smoke: Refresh-Sektion im Bundle (Start, Retry, aria-live-Marker) -- expected: sichtbar
- Inkrementell-Beweis: Hashes der historischen ESPN-Cache-Dateien vor/nach Refresh identisch -- expected: byte-identisch, nur current-season-Dateien neu

**Manual checks (if no CLI):**
- Browser: laufender Job zeigt Fortschritt je Quelle, Abschluss-Ansage, Chip springt auf neuen Stichtag


## Auto Run Result

Status: done

**Umgesetzte Änderung:** Story 1.7 komplett — Job-Infrastruktur und nutzergesteuerter Refresh: detachte Jobs mit atomarem status.json (Enum, Phasen, Fortschritt je Quelle, PID, Heartbeat) und Klartext-Log, API mit POST /api/jobs/refresh (detacht, 409 mit Owner-Info), GET /api/jobs(/id) (Re-Discovery, Verwaist-Überlagerung, TOCTOU-sichere Persistenz nur bei sicher totem PID), POST cancel (kooperativ, DQ-Gate als Point of no Return). Single-Flight über data/jobs/.lock mit Owner-Datei (vereinheitlicht das 1.4-Build-Lock, gilt für build/refresh/seed-import/mark-example). Refresh-Registry (espn current-season-Delta, transfermarkt-register HEAD-Vergleich — löst den 1.6-Defer) mit Fehler-Isolation und source_failed bis in die Coverage-Matrix, danach Build durch das DQ-Gate. Refresh-Sektion im Daten-Bereich (Fortschritt je Quelle, aufklappbares Protokoll, Einzel-Retry, Abbrechen, aria-live, 2s-Polling nur bei aktiven Läufen). jobs-cleanup-CLI mit Lebend-Schutz.

**Review-Befunde:** 24 Patches (9 medium, 15 low), 0 defer, 0 reject. Kein intent_gap, kein bad_spec.

**Verifikation:** pytest final 70+213+63 grün. Reale Nachweise: CLI- und API-Refresh bis succeeded (Snapshots 0008-0011), Doppel-Start-409 mit Job-ID/Owner, Cancel an Phasengrenze mit unverändertem active.json, BEIDE Verwaist-Pfade real (PID-tot mit Persistenz; SIGKILL-Zombie über Heartbeat-Schwelle 32s/30s als Lese-Überlagerung), API-Neustart-Re-Discovery, Inkrementell-Beweis (99/99 historische ESPN-Dateien byte-identisch per sha256, Wiederholungslauf 0 Requests), Dummy-Quelle ohne Framework-Änderung, Codegen/Web-Build mit Drift-Check grün, keine Zombies am Testende.

**Restrisiken:** espn-"aktuelle Saison" ist das Config-Maximum (2025) — beim echten Saisonwechsel muss configs/inventory.yaml erweitert werden (im Protokoll transparent geloggt). Kaltstart des Job-Prozesses vom /mnt/c-Repo dauert zweistellige Sekunden (Timeout-Antwort ist jetzt definiert statt 500). Kein Commit (Projektregel).