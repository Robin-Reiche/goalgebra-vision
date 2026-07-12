---
review: rubric-walker
target: ARCHITECTURE-SPINE.md
date: 2026-07-10
verdict: pass_mit_fixes
findings: 10 (1 high, 5 medium, 4 low)
---

# Rubric-Review: Architecture Spine SquadVector

Linse: Good-Spine-Checkliste. Bewertet als terser Konsistenz-Vertrag (Invarianten plus minimaler Seed), nicht als Solution-Design-Doku. Geprüft gegen PRD (FR-1 bis FR-50, NFR-1 bis NFR-7, offene Fragen §10), Spine-Memlog und den Anspruch, dass unabhängig bauende Einheiten (core, pipeline, api, web) nicht divergieren können.

## 1. Rubric-Durchgang

| Prüfpunkt | Ergebnis |
| --- | --- |
| Echte Divergenz-Punkte fixiert, keiner übersehen? | Weitgehend ja. Zwei übersehene Punkte: dauerhafter Ort des insert-only-Prognose-Ledgers über Snapshot-Versionen hinweg (F1) und der Schreiber von `active.json` samt Schreib-Ownership je `data/`-Teilbaum (F2). |
| Jede AD-Rule durchsetzbar und verhindert die genannte Divergenz? | 10 von 12 sauber. AD-5-Wortlaut ("genau zwei Ausnahmen") wird vom Seed selbst verletzt (Suchindex in `api/`, F3). AD-6-Wortlaut ("Der Job-Prozess schreibt nur dorthin") widerspricht wörtlich genommen AD-2 und AD-4 (F2). |
| Kann nichts unter Deferred zwei Einheiten divergieren lassen? | Ja. Alle 12 Einträge geprüft: jeder hat Begründung und Wiedervorlage-Trigger, jeder ist entweder in einer Einheit gekapselt (CV-Wahl, SPADL, transfermarkt-api-Betriebsform) oder durch eine stehende Invariante eingehegt (xG nie mischen, Lizenz-Filter, Spielstil-Dimensionen via AD-9 als geteilte Taxonomie gebunden). Vorbildlich gelöst. |
| Capability-Map vollständig gegen FR-1 bis FR-50? | Ja, lückenlos, alle 50 FRs in 12 Zeilen abgedeckt, keine Nummernlücke. NFR-1 bis NFR-7 sind alle einer AD oder Konvention zuordenbar. Eine kosmetische Unschärfe (F10). Beide offene PRD-Fragen (§10) sind adressiert: Ligen-Tiefe als Deferred mit Inventur-Trigger, Spielstil-Dimensionen als Deferred mit AD-9-Bindung. Die PRD-Annahme zu FR-8 (Momentum-Reihenfolge) ist in AD-5 entschieden, die offene Zeitachsen-Frage ("kommende Partie") ebenfalls. |
| Jede Dimension der Altitude entschieden, deferred oder offene Frage? | Betrieb und Umgebung sind explizit entschieden (WSL2, kein Docker, zwei Dev-Prozesse, Start-Script, Hosting-Pfad offen gehalten), das ist die richtige Behandlung. Zwei Dimensionen sind aber komplett stumm: Test- und Verifikations-Strategie (F4) und der physische Ablageort von `data/` im WSL-Dateisystem, obwohl der eigene Memlog `/mnt/c` als langsames 9p-Dateisystem als Constraint festhält (F5). Stumme Dimension ist der Fehler, nicht der schlanke Spine. |

## 2. Findings

### F1 (HIGH, Divergenz-Punkt übersehen): Insert-only-Prognosen haben kein dauerhaftes Zuhause über Snapshot-Versionen hinweg

AD-5 verlangt: Pre-Match-Prognosen sind insert-only, vor Anpfiff geschrieben, nie verändert, "spätere Builds werten eingefrorene Zeilen gegen reale Ergebnisse aus". Aber `ml.predictions` liegt in der Snapshot-DuckDB, und jede Snapshot-Version ist per AD-2 ein frisch gebautes Verzeichnis. Woraus liest Build N+1 die eingefrorenen Zeilen von Build N? Der Spine sagt es nicht. `data/raw/` ist als Primärbestand nur für Quell-Stände und den News-Bestand definiert, Prognosen sind aber Pipeline-Erzeugnisse, keine Quelldaten. Zwei Bauende können hier real divergieren: Einer trägt Zeilen aus dem letzten aktiven Snapshot vor (bricht bei Rollback oder gelöschtem Snapshot, und "insert-only" wird faktisch copy-forward), der andere erfindet einen kumulativen Ablageort. Genau der analoge Fall (News, nicht wiederbeschaffbar) ist in AD-2 explizit geregelt, was die Lücke doppelt sichtbar macht. FR-15 (laufende Treffer-Statistik, Backtest) und der Quoten-Benchmark hängen direkt daran.

**Fix:** In AD-2 oder AD-5 einen kumulativen Prognose-Ledger als Primärbestand deklarieren, analog zum News-Bestand: append-only, von der Pipeline geschrieben (z.B. `data/raw/predictions/` oder eigene Ledger-Datei), kein Aufräum- oder Rebuild-Schritt darf ihn löschen. `ml.predictions` im Snapshot ist eine read-only-Projektion daraus, Auswertungszeilen (prognostiziert vs. real) werden dort angehängt.

### F2 (MEDIUM, Regel-Widerspruch): Schreiber von `active.json` uneindeutig, Schreib-Ownership je `data/`-Teilbaum nicht fixiert

Drei Stellen reiben sich. AD-2 formuliert den Pointer-Wechsel passiv ("erst dann wird der Pointer umgesetzt"). AD-6 sagt "Nach Job-Ende übernimmt die API (Pointer-Wechsel ...)". Gleichzeitig sind die Pipeline-CLIs laut AD-6 ausdrücklich auch manuell aufrufbar: aktiviert ein manueller Build seinen Snapshot dann selbst oder nie? Zwei Schreiber von `active.json` (API im Job-Pfad, CLI im manuellen Pfad) sind genau die Divergenz, die AD-2 verhindern soll. Dazu kommt der Wortlaut "Der Job-Prozess schreibt nur dorthin" (AD-6, gemeint ist `data/jobs/<id>/`), der wörtlich genommen jedem Pipeline-Lauf das Schreiben von Snapshots, `data/raw/` und CV-Rohtracks verbietet und damit AD-2 und AD-4 widerspricht. Ungeklärt bleibt auch, wer die hochgeladene Videodatei und die CV-Ergebnisdateien unter `data/cv/<analyse-id>/` schreibt (API beim Upload, CV-Job bei Tracks und Ergebnissen?).

**Fix:** Genau einen Schreiber für `active.json` benennen. Empfehlung: die Pipeline-CLI aktiviert selbst nach bestandenem DQ-Gate, dann verhalten sich Job-Pfad und manueller Pfad identisch und die API liest den Pointer nur (re-read nach Job-Ende bleibt wie beschrieben). AD-6-Satz auf den Status-Kanal einschränken ("In `data/jobs/<id>/` schreibt nur der Job-Prozess, die API liest nur"). Ergänzend eine Mini-Ownership-Zeile in den Konventionen: `raw/` und `snapshots/` schreibt die Pipeline, `jobs/<id>/` der jeweilige Job, `cv/<id>/` API (Upload) und CV-Job (Tracks, Ergebnisse), `app.db` nur die API.

### F3 (MEDIUM, Durchsetzbarkeit): Der Suchindex verletzt den AD-5-Wortlaut "genau zwei Ausnahmen"

AD-5: alles, was nur von Snapshot-Daten abhängt, rechnet die Pipeline vor, genau zwei On-Demand-Ausnahmen (Nutzer-Input in der Rechnung). Der Suchindex (FR-17, Diakritik-Normalisierung) hängt nur von Snapshot-Daten ab, liegt laut Seed und Capability-Map aber in `api/`. Damit ist die Regel am eigenen Seed nicht durchsetzbar: Wer sie ernst nimmt, baut den Index in den Snapshot (DuckDB-FTS wäre der konsequente Weg), wer den Seed liest, baut ihn in der API. Zusätzlich ungeregelt: Wann wird der API-seitige Index neu gebaut (Pointer-Wechsel)?

**Fix:** Entweder den Suchindex in den Snapshot-Build ziehen (DuckDB-FTS-Index im Snapshot, sauberste Lösung im Sinne von AD-5) oder AD-5 um eine benannte dritte Ausnahme-Klasse ergänzen (derivierte Laufzeit-Indizes ohne fachliche Semantik, Neuaufbau bei jedem Pointer-Wechsel verpflichtend).

### F4 (MEDIUM, stumme Dimension): Test- und Verifikations-Strategie ist weder entschieden noch deferred noch offene Frage

Der Spine sagt kein Wort zu Tests, obwohl das PRD jede FR mit testbaren Konsequenzen formuliert und das DQ-Gate (FR-48) faktisch ein Datentest mit Blockier-Wirkung ist. Divergenz-Potenzial ist real, auch solo: Test-Framework und Test-Lage je uv-Member (pytest wo, Fixtures gegen welchen Snapshot, Beispiel-Snapshot als Test-Fixture?), Web-Seite (vitest, Playwright) und die Frage, ob generierte API-Typen im CI-losen Setup als Drift-Check im Build laufen. Eine komplett stumme Dimension ist laut Rubric der Fehler, nicht der schlanke Spine.

**Fix:** Eine Konventions-Zeile genügt der Altitude: pytest für core, pipeline und api (Tests je Member), Beispiel-Snapshot als kanonische Test-Fixture, Typgenerierung als Build-Schritt mit Compile-Fehler bei Drift, Web-Testansatz benennen oder explizit deferren mit Wiedervorlage Baustufe 1.

### F5 (MEDIUM, stumme Dimension): Physischer Ablageort von `data/` ignoriert den eigenen 9p-Constraint

Der Spine-Memlog hält als Umgebungs-Constraint fest, dass `/mnt/c` ein langsames 9p-Dateisystem ist. Das Repo liegt unter `/mnt/c/dev/wbs_final_project` und der Seed legt `data/` (Snapshots-DuckDB, `app.db`, `raw/`, CV-Videos) in den Repo-Baum. Das gefährdet NFR-6 (Kernansichten unter 2 Sekunden aus dem lokalen Snapshot) und ist für SQLite besonders heikel: File-Locking über 9p ist notorisch unzuverlässig, was den einzigen mutablen Store (AD-4) trifft. Der Constraint wurde erhoben und dann im Spine nicht verarbeitet, die Betriebs-Dimension ist hier stumm geblieben.

**Fix:** Konvention ergänzen: `data/` liegt auf ext4 im WSL-Home, Pfad via `.env` (`DATA_DIR`), im Repo bleibt nur der eingecheckte Beispiel-Snapshot. Alternativ Repo-Umzug nach ext4, dann reicht ein Satz im Structural Seed.

### F6 (MEDIUM): Nutzer-Store-Schema ist ein Zwei-Parteien-Vertrag ohne benannten Ort und ohne Versionierung

`app.db` schreibt nur die API, aber die Pipeline liest sie im Rückkanal (AD-4). Damit ist das app.db-Schema ein geteilter Vertrag zwischen api und pipeline. Der Spine sagt nicht, wo es definiert ist (naheliegend `core/`, dort stehen "geteilte Schemas", aber app.db ist nicht genannt) und wie es sich über Versionen entwickelt (der Snapshot hat eine Schema-Version im Manifest, `app.db` hat nichts Vergleichbares, obwohl sie als einziger Bestand nie neu gebaut wird und Migration daher wirklich braucht).

**Fix:** In AD-4 oder im Seed festhalten: app.db-Schema ist in `core/` definiert, Versionierung über SQLite `user_version` mit Vorwärts-Migration beim API-Start.

### F7 (LOW): Nicht wiederbeschaffbare Bestände ohne Schutz-Konvention

AD-2 deklariert den News-Bestand als nicht wiederbeschaffbar, `app.db` (Mapping-Entscheidungen mit Audit-Trail, Vereinsprofile) ist es ebenso, beides liegt gitignored ohne Backup-Aussage. "Kein Schritt darf löschen" schützt nicht vor Dateisystem-Unfall. Für ein lokales Portfolio-Projekt klein, aber der Spine benennt die Unersetzlichkeit selbst und lässt die Konsequenz offen.

**Fix:** Eine Zeile: Refresh-Lauf legt vor Beginn eine Kopie von `app.db` und dem News-Bestand ab (rotierend, n=3).

### F8 (LOW): Single-Flight ohne Mechanismus über beide Einstiegspunkte

AD-6 setzt "höchstens ein Pipeline-Job gleichzeitig", nennt aber keinen Durchsetzungs-Mechanismus. Da die CLIs ausdrücklich auch manuell aufrufbar sind, kann ein manueller Lauf parallel zu einem API-getriggerten laufen und das Rate-Limit-Budget (NFR-2) oder den Staging-Bereich verletzen.

**Fix:** Lock-Datei-Konvention (z.B. `data/jobs/.lock`), die CLI selbst prüft und hält, dann gilt sie für beide Einstiegspunkte.

### F9 (LOW): API-Verhalten bei unbekannter Snapshot-Schema-Version ungeregelt

Das Manifest trägt eine Schema-Version, aber es ist nicht gesagt, was die API mit einem aktiven Snapshot inkompatibler Version tut (verweigern, Fallback auf letzte kompatible Version, Fehlermeldung).

**Fix:** Ein Satz in AD-2: Die API aktiviert nur Snapshots mit bekannter Schema-Version, sonst bleibt der alte Pointer-Stand aktiv und der Zustand wird als Fehler ausgewiesen.

### F10 (LOW): Capability-Map-Unschärfe bei FR-1 bis 4

Die Zeile "Spielübersicht (FR-1 bis 4)" nennt AD-2 nicht, obwohl AD-2 explizit FR-2 bindet (Datenstand-Sichtbarkeit, Snapshot-Semantik des Status). Kosmetisch, kostet aber Nachvollziehbarkeit beim Rückwärts-Tracing.

**Fix:** AD-2 in der Zeile ergänzen.

## 3. Positivbefunde

- Capability-Map deckt alle 50 FRs lückenlos, alle 7 NFRs sind einer Invariante oder Konvention zuordenbar.
- Die Deferred-Liste ist die stärkste Sektion: jeder Eintrag mit Begründung und konkretem Wiedervorlage-Trigger, keiner divergenzfähig, die Spielstil-Dimensionen sind trotz Deferral über AD-9 als geteilte Taxonomie gebunden. Genau so gehört deferred gemacht.
- Beide offene PRD-Fragen (§10) und die architektur-adressierten PRD-Annahmen (Momentum-Reihenfolge, Zeitachse "kommende Partie") sind explizit entschieden statt still übernommen.
- Die Betriebs- und Umgebungs-Dimension ist nicht stumm, sondern entschieden (rein lokal, kein Docker, Prozessmodell, Hosting-Pfad bewusst offen gehalten), mit F5 als einziger Restlücke.
- AD-7 (typisierte Absenz zweistufig), AD-9 (eine Quelle für Taxonomien und Schwellen) und AD-10 (kanonische Pitch-Koordinaten) sind präzise, durchsetzbar und treffen exakt die Divergenzen, die sie nennen.

## 4. Verdict

**pass_mit_fixes.** Der Spine ist auf Altitude, terse im richtigen Sinn und fixiert die großen Divergenz-Achsen sauber. Vor dem Parallelbau müssen F1 (Prognose-Ledger) und F2 (Pointer-Schreiber, Schreib-Ownership) geschlossen werden, weil beide echte Zwei-Implementierungen-Ambiguitäten im Kern des Snapshot-Modells sind. F3 bis F5 sind kleine Textänderungen mit großem Konsistenz-Hebel.
