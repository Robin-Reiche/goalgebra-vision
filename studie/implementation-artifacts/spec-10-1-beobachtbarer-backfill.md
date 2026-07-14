---
title: 'Story 10.1: Beobachtbarer und resumierbarer Quellen-Backfill'
type: 'feature'
created: '2026-07-14'
status: 'done'
baseline_revision: 'c6c55375e357f02ff24ffa7618c8e0b1b1e0fe06'
review_loop_iteration: 1
final_revision: 'c7a343ea714c67983eb485c1b90ea7a89d3e0e54'
followup_review_recommended: true
context:
  - '{project-root}/studie/implementation-artifacts/epic-10-context.md'
warnings: [oversized]
---

<intent-contract>

## Intent

**Problem:** Ein Sofascore-Backfill kann heute still kaputtgehen: der Fehlerpfad überspringt jeden Nicht-404 mit einer Warnzeile und verbrennt das Budget weiter (`match_stats.py:621-645`), die Zuordnung Spiel zu Sofascore-event-id lebt nur im Speicher und wird jeden Build neu gefuzzt (`match_stats.py:902`), das Manifest kennt keinen Request-Zähler (AR-18 fordert einen), Sofascore steht in `meta.sources` mit `coverage_rows = 0` und kein DQ-Check prüft Vollständigkeit. Eine 403-Wand nach Request N erzeugt damit einen Snapshot mit halb gefüllten Daten, grünem Gate und sauberem Manifest.

**Approach:** Den bestehenden `_SofascoreClient` und die Build-Phasen um vier Fähigkeiten erweitern, ohne neue Quelle und ohne neuen Endpunkt: Zuordnung nach `core.source_map_game` persistieren und cache-first wiederlesen, Request-Verbrauch je Quelle und Endpunkt ins Manifest und ins Job-Log, harter Stopp der Quellen-Phase bei 403/429 mit Resume aus Cache plus Zuordnung, dazu ein Vollständigkeits-DQ-Check je Liga und Saison plus ein Backfill-Modus im CLI mit eigenem Budget und verteilter Abrufreihenfolge. Der `missingPlayers`-Strip landet generisch im Cache-Write, bevor Story 10.2 den ersten lineups-Request auslöst.

## Boundaries & Constraints

**Always:**
- Sofascore-Zuordnung persistiert als zusätzliche Quelle in `core.source_map_game` mit dem bestehenden Zeilentyp aus `mapping/engine.py` (`source, source_entity_id, canonical_id, status, method, score`). Die Tabelle entsteht weiterhin genau einmal in `mapping/report.py`, die Snapshot-Phasen hängen ihre Zeilen an, sie legen sie nie neu an. Folge-Läufe lesen die Zuordnung zuerst und fuzzen nur noch, was fehlt. Kanonische game_id bleibt die Transfermarkt-ID, die Quell-ID steht daneben, nie an ihrer Stelle (AR-5).
- Request-Bilanz je Quelle und Endpunkt: angefordert, aus Cache bedient, real übers Netz, durch Budget abgeschnitten. Fließt aus den Snapshot-Phasen ins Manifest (`build.py:710-731`, `parse_manifest` toleriert Zusatzschlüssel) und über den bestehenden `JobRunner.source_finished` ins Job-Log. Budget-Werte kommen ausschließlich aus `configs/domain.yaml` und fließen als `meta.parameters` aus (AR-13).
- Zweistufiger Fehlerpfad: 404 bleibt Einzelfall mit Negativ-Cache und Skip. 403 und 429 sind Sperren und stoppen die Phase dieser Quelle sofort ohne weiteren Request. Der Stopp betrifft nur diese Quelle, andere Phasen laufen weiter, es gibt keinen Gesamtabbruch (NFR-3). Die Phase endet mit Bilanz im Job-Log und im Manifest (Quelle, Endpunkt, Statuscode, erfolgreiche Requests bis dahin, letztes vollständig geschriebenes Spiel), deutscher Klartext.
- Resume ohne Zusatzargument: bereits abgerufene Spiele sind über Cache und `core.source_map_game` erkennbar und kosten null Requests.
- Backfill-Modus als eigenes CLI-Subkommando mit eigenem Budget aus `configs/domain.yaml`, getrennt vom Tagesbudget (bleibt 400 je Phase). Abrufreihenfolge deterministisch und über Liga mal Saison des Fensters verteilt (Round-Robin, innerhalb stabil sortiert), nicht mehr `ORDER BY date DESC`. Fortschritts-Einträge ins Job-Log. Cache-first, strikt sequenziell, mindestens 1 s Drossel, keine Parallelisierung (NFR-2). Nimmt dasselbe `pipeline_lock`.
- `missingPlayers` wird im Cache-Write entfernt, bevor das Payload auf Platte geht (Gesundheitsdaten, Art. 9 DSGVO). Generisch konfiguriert, nicht am Aufrufer. Ein bereits vorhandener Cache-Eintrag mit dem Feld wird beim nächsten Zugriff nachträglich bereinigt.
- Neuer DQ-Check-Typ `completeness`: Mindest-Abdeckung je Ziel-Tabelle, Liga und Saison, Severity und Schwellen aus `configs/domain.yaml`. Kombinationen außerhalb des konfigurierten Backfill-Fensters oder ohne Quelle (L2, L3) melden `nicht_anwendbar` statt eines Befunds, sonst steht das Gate für Altsaisons dauerhaft rot. Fügt sich in das bestehende Muster aus `snapshot/dq.py` (Check-Typ, `targets`, `_target_severity`).
- Sofascore und Transfermarkt melden ihre Felder über den bestehenden Inventur-Pfad, sodass `meta.coverage` Zeilen je Quelle, Endpunkt, Liga und Saison trägt und `meta.sources` echte `coverage_rows` führt statt 0.
- Alt-Snapshots ohne die neuen Manifest- und meta-Felder bleiben lesbar: fehlende Felder als typisierte Absenz mit deutschem Erklärtext, nie 0, nie Fehler (AR-11).

**Block If:**
- Der Anhang-Vertrag an `core.source_map_game` kollidiert mit dem DQ-Duplikat-Check (`domain.yaml:161`, `key_columns: [source, source_entity_id]`, kritisch) auf eine Weise, die nur durch Schema-Änderung lösbar wäre.
- `parse_manifest` verweigert die neuen Manifest-Felder trotz Zusatzschlüssel-Toleranz.

**Never:**
- Keine neuen Sofascore-Endpunkte (`lineups`, `shotmap` gehören zu 10.2 und 10.3). Kein echter Backfill-Lauf gegen das Netz in dieser Story, nur die Fähigkeit dazu.
- Keine Änderung an der Fuzzy-Schwelle oder am Matching-Algorithmus selbst. Kein Fuzzy-Fallback dort, wo eine persistierte Zuordnung existiert.
- Kein Retry und keine Drossel-Absenkung bei 403 oder 429. Kein Gesamtabbruch des Builds.
- Keine Bilddaten, keine Gesundheitsdaten im Rohbestand.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Erstes Mapping | Spiel ohne Zuordnung, Fuzzy trifft | Zeile in `core.source_map_game` mit `source=sofascore`, `status=auto` | Kein Fehler |
| Zweiter Build | Zuordnung liegt vor, Cache warm | Null Fuzzy-Vergleiche, null Requests, identische Zuordnung | Kein Fehler |
| Fuzzy trifft nicht | Beinahe-Gleichstand oder unter Schwelle | Zeile mit `status=unmatched`, Spiel wird übersprungen | Kein Fehler |
| 404 auf ein Spiel | Endpunkt hat das Spiel nicht | Negativ-Marker, dieses Spiel übersprungen, Phase läuft weiter | Kein Fehler |
| 403 mitten im Lauf | Quelle sperrt | Phase stoppt sofort, kein weiterer Request, Bilanz in Job-Log und Manifest | Phase-Status `gestoppt`, Build läuft weiter |
| 429 mitten im Lauf | Rate-Limit | wie 403 | wie 403 |
| Resume nach Stopp | Teilbefüllter Cache plus Zuordnung | Nur offene Spiele kosten Requests, abgerufene null | Kein Fehler |
| Budget erschöpft | Zähler erreicht Budget | Phase endet regulär mit Bilanz `durch Budget abgeschnitten` | Kein Fehler |
| Unterdeckung im Fenster | `stats.match_stats` halb gefüllt für L1 2024 | Kritischer DQ-Befund, Gate rot, Snapshot bleibt in Staging | Gate rot |
| Saison außerhalb Fenster | 2021/22 ohne Backfill-Stufe | `nicht_anwendbar`, kein Befund, Gate grün | Kein Fehler |
| Liga ohne Quelle | L2, L3 | `nicht_anwendbar` | Kein Fehler |
| Payload mit `missingPlayers` | lineups-Fixture mit Ausfallgründen | Cache-Datei trägt das Feld nicht | Kein Fehler |
| Alt-Cache mit `missingPlayers` | Vorhandene Datei mit dem Feld | Wird beim nächsten Zugriff bereinigt | Kein Fehler |
| Alt-Snapshot | Ohne Request-Zähler und Sofascore-Coverage | Typisierte Absenz, Snapshot voll bedienbar | Kein 500 |

</intent-contract>

## Code Map

- `pipeline/src/squadvector_pipeline/snapshot/match_stats.py:586,582,610` -- `_SofascoreClient.get` (cache-first, Budget, Throttle), Budget-Arithmetik, Request-Zähler nur im Prozess
- `pipeline/src/squadvector_pipeline/snapshot/match_stats.py:224,228,627` -- `_write_cache` (atomar `.part` plus rename), Negativ-Marker `*.leer.json`, Einhängepunkt für den `missingPlayers`-Strip
- `pipeline/src/squadvector_pipeline/snapshot/match_stats.py:621-645` -- heutiger Fehlerpfad: 404 negativ cachen, alles andere nur `fehler` plus Warnung, Lauf läuft weiter
- `pipeline/src/squadvector_pipeline/snapshot/match_stats.py:375-428,902` -- `match_event` (Datums-Bucket plus rapidfuzz), `gematchte_events` lebt nur im Speicher
- `pipeline/src/squadvector_pipeline/snapshot/match_stats.py:700-706` -- Abrufreihenfolge der BUILD-Phase `ORDER BY date DESC`. Bleibt genau so. Round-Robin gehört ausschließlich in den Backfill-Modus (siehe Design Notes)
- `pipeline/src/squadvector_pipeline/snapshot/game_events.py:915ff` -- teilt Client, `match_event` und Budget, jede Vertragsänderung schlägt hier durch. Holt zusätzlich `event/{id}/incidents` je Spiel, dieser Endpunkt gehört in den Backfill
- `configs/inventory.yaml:305ff` und `pipeline/src/squadvector_pipeline/inventory/adapters/transfermarkt.py` -- der TM-Inventur-Adapter führt bereits die Reader `game_events` und `game_lineups` mit dem Liga-Vokabular `GER-Bundesliga`. Neue Coverage-Meldungen dürfen weder Reader-Namen noch Liga-Vokabular kollidieren lassen
- `pipeline/src/squadvector_pipeline/snapshot/build.py:337-415` -- `_write_snapshot_db` erzeugt `meta.coverage` und `meta.sources` am ANFANG des Builds aus `inv.coverage`. Wer erst danach meldet, landet erst im Folge-Build
- `configs/domain.yaml` `match_stats.tournaments` -- die EINZIGE Liste mit Sofascore-Turnier-IDs (L1, GB1, ES1, IT1, FR1). `mapping.register.competitions` enthält zusätzlich L2 und L3 und ist NICHT die richtige Validierungsbasis für Fenster-Ligen
- `pipeline/src/squadvector_pipeline/mapping/report.py:357-380` -- legt `core.source_map_game` genau einmal an (`source, source_entity_id, canonical_id, status, method, score`), heute nur espn (612 Zeilen)
- `pipeline/src/squadvector_pipeline/mapping/engine.py:527-590` -- `map_espn_games` als Vorlage für den Zeilentyp `entity_type="game"`
- `pipeline/src/squadvector_pipeline/snapshot/build.py:628-708,710-731,654,665` -- Phasenfolge, Manifest-Felder, weggeworfene Rückgabewerte der Sofascore-Phasen
- `pipeline/src/squadvector_pipeline/snapshot/build.py:112-160` -- `load_domain_config` plus die `validate_*_config`-Kette, hier hängt die neue Backfill- und Completeness-Validierung ein
- `pipeline/src/squadvector_pipeline/snapshot/dq.py:41,203-285,335,548-614` -- Check-Typen, Config-Härtung, Per-Target-Severity, `nicht_anwendbar` als Vorbild für die Fenster-Regel
- `pipeline/src/squadvector_pipeline/cli.py:50-61` -- Build-Parser kennt nur `--beispiel`, Einhängepunkt für das Backfill-Subkommando
- `pipeline/src/squadvector_pipeline/jobs/runner.py:151` -- `source_finished(status, message, requests, duration_s, protokoll)` trägt die Request-Zahl bereits, sie wird nur nicht ins Manifest gereicht
- `pipeline/src/squadvector_pipeline/refresh/sources.py:46-60,276` -- Registry-Vertrag `RefreshSource`, führt heute nur espn und transfermarkt-register
- `pipeline/src/squadvector_pipeline/inventory/report.py` -- einziger Schreiber der `inv.coverage`-Basis, Sofascore hat dort keinen Adapter
- `pipeline/tests/test_snapshot_match_stats.py:133-157,281,326` -- `_Fetcher`-Mock-Muster, bestehende Erwartungen an den weichen Fehlerpfad (müssen mitwandern)
- `pipeline/tests/snapshot_fixtures.py:121,195` -- `domain_yaml`-Fixture und netzfreier Roh-Bestand, brauchen die neuen Config-Abschnitte

## Tasks & Acceptance

**Execution:**
- [ ] `configs/domain.yaml` -- Neue Sektionen: `sofascore.backfill` (Budget, `throttle_seconds` mindestens 1.0, `abort_on_status: [403, 429]`, `fenster` als Stufenliste mit Ligen und Saisons, Default `fenster: []`), `cache.strip_fields` (Endpunkt zu Feldliste, `lineups: [missingPlayers]`), `dq.completeness` (Ziel-Tabellen, Mindest-Abdeckung, Severity). Tagesbudgets bleiben unverändert. Die Kommentare in `match_stats` und `game_events` sagen heute "juengste beendete Spiele zuerst" und müssen wahr bleiben, also nicht ändern.
- [ ] `pipeline/src/squadvector_pipeline/snapshot/match_stats.py` -- Strip beim Cache-Write (generisch aus `cache.strip_fields`, plus Bereinigung beim Cache-Read), zweistufiger Fehlerpfad (404 negativ cachen und skippen, 403/429 als `QuellenSperre` die die Phase stoppt), Request-Bilanz je Endpunkt im Summary, geteilter `EventResolver` mit persistierter Zuordnung. **Abrufreihenfolge der Build-Phase bleibt `ORDER BY date DESC`** (die App zeigt Tagesspiele, frisch beendete Spiele müssen ihre Statistik zuerst bekommen). Zusätzlich: eine Serie von N aufeinanderfolgenden Fehlern ohne einen einzigen Erfolg gilt ebenfalls als Sperre (Schwelle aus `configs/domain.yaml`), sonst verbrennt eine Quelle, die mit 503 oder Nicht-JSON blockt, das volle Budget.
- [ ] `pipeline/src/squadvector_pipeline/snapshot/game_events.py` -- Client-Vertragsänderung nachziehen (Sperre, Bilanz, geteilter Resolver statt eigener Fuzzy-Runde). Abrufreihenfolge bleibt ebenfalls unverändert.
- [ ] `pipeline/src/squadvector_pipeline/mapping/report.py` -- Anhang-Vertrag für `core.source_map_game`: Snapshot-Phasen hängen Zeilen an, ohne die Tabelle neu anzulegen (INSERT ohne CREATE)
- [ ] `pipeline/src/squadvector_pipeline/snapshot/zuordnung.py` (neu) -- `EventResolver` plus persistierter Speicher im Rohbestand. **Eindeutigkeits-Vertrag:** eine Sofascore-event-id gehört höchstens einem Spiel und ein Spiel höchstens einer event-id. Kollidieren zwei Spiele auf dieselbe event-id, wird KEINE der beiden Zuordnungen persistiert, beide gelten als unmatched und die Kollision wird geloggt. Der rapidfuzz-`score` wird durchgereicht, nicht auf NULL gesetzt, sonst ist eine Grenzwert-Zuordnung nicht mehr von einem exakten Treffer unterscheidbar. Beim Laden wird die Formatversion geprüft, ein unbekanntes Format gilt als leer plus Logzeile. Zeilen mit einer `canonical_id`, die `core.game` nicht mehr kennt, werden beim Projizieren gefiltert.
- [ ] `pipeline/src/squadvector_pipeline/snapshot/dq.py` -- Check-Typ `completeness` je Ziel-Tabelle, Liga und Saison. **`nicht_anwendbar` in drei Fällen:** Saison außerhalb des konfigurierten Fensters, Liga ohne Eintrag in `match_stats.tournaments` (nicht: ohne Eintrag in `mapping.register.competitions`), und leeres Fenster. **Nenner-Definition:** nur Spiele, die strukturell erreichbar sind (beendet, mit Datum, mit Spieltags-Runde). Relegations- und Sonderspiele ohne numerische Runde gehören nicht in den Nenner, sonst hat die Abdeckung ein Dauer-Maximum unter 1 und das Gate ist rot ohne mögliche Abhilfe. Config-Zugriff defensiv (`.get`), eine dq-Config ohne den neuen Abschnitt muss die deutsche `SnapshotError` liefern, keinen nackten `KeyError`.
- [ ] `pipeline/src/squadvector_pipeline/snapshot/build.py` -- Sofascore-Summaries ins Manifest (Request-Bilanz je Phase und Endpunkt unter `requests`, die Zuordnungs-Statistik eine Ebene DANEBEN, nicht in die Phasen-Map gemischt), Backfill- und Completeness-Parameter validieren, `meta.parameters` erweitern. **Die Coverage-Meldung muss VOR `_write_snapshot_db` laufen**, sonst trägt der erzeugende Snapshot weiterhin `coverage_rows = 0` und die Zahlen beschreiben immer den vorherigen Build. Fenster-Ligen gegen `match_stats.tournaments` validieren, nicht gegen `mapping.register.competitions`.
- [ ] `pipeline/src/squadvector_pipeline/cli.py` und `pipeline/src/squadvector_pipeline/snapshot/backfill.py` (neu) -- Subkommando `backfill`. **Wärmt ALLE Endpunkte, die der Build nutzt: `statistics`, `graph` und `incidents`.** Ohne `incidents` kostet jedes Spiel im Folge-Build weiter einen Request und der Backfill verfehlt sein Ziel. **Fehler- und Exit-Vertrag:** `quell_fehler` zählen, war kein einziger Abruf nutzbar, ist der Job `failed` und die Quelle `source_failed`, nicht `ok`. Eine Exception aus dem Backfill meldet die Quelle als `failed` und lässt sie nie auf `laeuft` stehen. **Nach erschöpftem Budget bricht die Schleife ab**, sie läuft nicht die Restmenge mit Cache-Reads durch, und `budget_offen` zählt Spiele, nicht Endpunkt-Einträge. `letztes_spiel` in der Bilanz nennt nur ein tatsächlich vollständig geschriebenes Spiel.
- [ ] `pipeline/src/squadvector_pipeline/inventory/report.py` -- Coverage-Meldung je Endpunkt. **Eigener Reader-Namensraum**, der nicht mit dem bestehenden TM-Adapter kollidiert (der führt `game_events` und `game_lineups` bereits mit dem Liga-Vokabular `GER-Bundesliga`). Entweder dasselbe Liga-Vokabular nutzen oder eindeutig andere Reader-Namen. **Der Stichtag darf nicht wandern:** eine Coverage-Meldung ist kein Abruf-Lauf und darf `meta.sources.cutoff_utc` nicht auf die Bauzeit schieben, sonst sieht ein Wochen altes TM-Dataset bei jedem Build frisch aus.
- [ ] `pipeline/src/squadvector_pipeline/snapshot/cache_sweep.py` oder als CLI-Flag -- Einmaliger Sweep über `data/raw/sofascore/`, der `cache.strip_fields` auf ALLE vorhandenen Dateien anwendet, nicht nur auf die, die zufällig noch gelesen werden. Für ein Art.-9-Argument reicht "wird bereinigt, falls wir nochmal hinschauen" nicht.
- [ ] `pipeline/tests/snapshot_fixtures.py` -- `domain_yaml` um die neuen Sektionen erweitern, Fixture mit vorbelegter Zuordnung und teilbefülltem Cache
- [ ] `pipeline/tests/test_snapshot_match_stats.py` -- Bestehende Fehlerpfad-Erwartungen auf den zweistufigen Pfad umstellen. Neue Tests: 403 stoppt die Phase ohne weiteren Request, Fehler-Serie ohne Erfolg gilt als Sperre, Resume löst für abgerufene Spiele keinen Request aus, zweiter Build fuzzt nicht mehr, Strip greift beim Schreiben und beim Lesen, **Build-Phase holt weiterhin das jüngste beendete Spiel zuerst**, Kollision zweier Spiele auf eine event-id persistiert nichts
- [ ] `pipeline/tests/test_snapshot_dq.py` -- `completeness`: rot bei Unterdeckung im Fenster, `nicht_anwendbar` außerhalb des Fensters, für Ligen ohne Turnier-ID und bei leerem Fenster, Relegationsspiele nicht im Nenner, fehlender Config-Abschnitt liefert `SnapshotError`
- [ ] `pipeline/tests/test_cli.py` -- Backfill: wärmt alle drei Endpunkte, bricht bei erschöpftem Budget ab, meldet `failed` wenn kein Abruf nutzbar war, meldet `failed` bei Exception
- [ ] `pipeline/tests/test_snapshot_build.py` -- Manifest trägt die Request-Bilanz in der vereinbarten Form, `meta.parameters` trägt Budget und Fenster, **`meta.sources` trägt für sofascore echte `coverage_rows` im ERZEUGENDEN Build**
- [ ] `api/tests/` -- Regressionstest gegen den **realen Vor-10.1-Snapshot** unter `seed/0028_20260712/` (nicht gegen eine handgeschriebene Minimal-Fixture, das wäre tautologisch): die Daten-Endpunkte bleiben voll bedienbar, kein 500. Kein Produktionscode in `api/` ändert sich (verifiziert: `check_type` ist ein freier String und `nicht_anwendbar` ein gültiger Scope-Status)

**Acceptance Criteria:**
- Given ein Build mit warmem Cache und vorhandener Zuordnung, when er läuft, then kostet die Sofascore-Phase null Requests und führt null Fuzzy-Vergleiche, und die Zuordnung ist byte-identisch zur vorherigen
- Given ein Lauf, der auf 403 trifft, when die Quelle antwortet, then endet die Phase sofort ohne weiteren Request, die Bilanz steht im Job-Log und im Manifest, und der Build läuft mit den übrigen Phasen weiter
- Given ein regulärer Build mit begrenztem Tagesbudget, when die Sofascore-Phase läuft, then bekommt das jüngste beendete Spiel seine Statistik vor jedem älteren, die Reihenfolge der Build-Phase ist unverändert
- Given ein vollständig gelaufener Backfill über ein Fenster, when danach ein regulärer Build läuft, then kostet dieses Fenster null Netz-Requests, auch für `incidents`
- Given ein Backfill, bei dem jeder Abruf fehlschlägt, when er endet, then ist der Job `failed` und die Quelle `source_failed`, nie `ok`
- Given ein Snapshot mit halb gefüllter `stats.match_stats` im Backfill-Fenster, when das DQ-Gate läuft, then ist es rot und der Snapshot bleibt in Staging, wo es heute grün wäre
- Given eine Saison außerhalb des Fensters, eine Liga ohne Sofascore-Turnier-ID oder ein leeres Fenster, when der Completeness-Check läuft, then meldet er `nicht_anwendbar` und färbt nichts rot
- Given ein Build, der Sofascore-Daten schreibt, when er das Manifest schreibt, then trägt `meta.sources` für sofascore echte `coverage_rows` und `cutoff_utc` zeigt nicht auf die Bauzeit
- Given `uv run pytest core/ pipeline/ api/` und `cd web && npm run codegen && npm run build`, when sie laufen, then grün inklusive Drift-Check

## Spec Change Log

### 2026-07-14 — Round-Robin falsch skaliert, fehlende Verträge in den Tasks (Review-Pass 1)

**Auslösende Befunde:** Sieben bad_spec-Befunde aus dem adversarialen Review. Der schwerste: Code Map und Tasks haben Round-Robin pauschal auf die Build-Phase ausgeweitet, obwohl der Intent-Contract es ausdrücklich auf den Backfill-Modus scopet. Dazu sechs Verträge, die die Tasks nie benannt haben und die die Implementierung deshalb frei erfinden musste.

**Was geändert wurde (alles außerhalb des Intent-Contracts):**
- Code Map: die Zeile zu `match_stats.py:700-706` sagte "ersetzen durch Round-Robin". Sie sagt jetzt, dass die Build-Reihenfolge unverändert bleibt. Vier neue Einträge: TM-Inventur-Adapter (Reader- und Liga-Vokabular-Kollision), `_write_snapshot_db`-Reihenfolge, `match_stats.tournaments` als richtige Validierungsbasis, `incidents` in der events-Phase.
- Tasks: Endpunkt-Liste des Backfills (`incidents` fehlte), Fehler- und Exit-Vertrag des Backfills, Eindeutigkeits-Vertrag der Zuordnung plus Durchreichen des Fuzzy-Scores, Validierungsbasis der Fenster-Ligen, Nenner-Definition des Completeness-Checks, Reihenfolge der Coverage-Meldung, Reader-Namensraum und Stichtag-Invariante, Cache-Sweep statt Bereinigung nur bei Zufallszugriff, Fehler-Serie als Sperre, Abbruch nach Budget-Erschöpfung.
- Acceptance Criteria: fünf neue, die genau diese Verträge prüfbar machen.
- Design Notes: drei neue Abschnitte mit der Begründung.

**Vermiedener Bekannt-Schlecht-Zustand:** Ein Backfill, der sein eigenes Ziel für ein Drittel des Volumens verfehlt (kein `incidents`), eine Build-Phase, die frisch beendete Spiele gegen Spiele aus 2015 um das Tagesbudget konkurrieren lässt, ein DQ-Gate, das bei einer L2-Fenster-Stufe dauerhaft rot steht, ein Backfill, der Erfolg meldet, während jeder Abruf scheitert, und eine persistierte Fehlzuordnung, die einem Spiel dauerhaft die Statistik eines anderen zuweist.

**KEEP (muss die Neuableitung überleben):**
- `QuellenSperre` als eigener Kontrollfluss (Exception bis zur Phasengrenze), nicht als Rückgabewert. Das war genau richtig.
- Generischer Strip im Cache-Write über `cache.strip_fields` plus Bereinigung im Cache-Read, verankert im Client statt beim Aufrufer.
- Geteilter `EventResolver` zwischen `match_stats.py` und `game_events.py`, keine zweite Fuzzy-Runde.
- Persistenz der Zuordnung im Rohbestand (`data/raw/sofascore/event_map.json`) statt in der DB, mit `core.source_map_game` als Projektion je Build. Die Begründung trägt: die Staging-DB entsteht je Build neu, der Backfill läuft ganz ohne Build.
- `append_source_map_rows`: INSERT ohne CREATE als dokumentierter Anhang-Vertrag.
- `completeness` als eigener Check-Typ mit eigenem Scope-Pfad und `nicht_anwendbar`.
- `fenster: []` als Repo-Default (kein Fenster heißt kein Befund).
- Round-Robin im Backfill selbst. Dort war es richtig.
- Das netzfreie Test-Muster (`_Fetcher`, `Throttle(0)`, `no_network`-Fixture).

## Review Triage Log

### 2026-07-14 — Review pass
- intent_gap: 0
- bad_spec: 7: (high 4, medium 3)
- patch: 0
- defer: 0
- reject: 9
- addressed_findings:
  - `[high]` `[bad_spec]` Round-Robin auf die Build-Phase ausgeweitet, obwohl der Intent-Contract es auf den Backfill scopet. Folge: frisch beendete Spiele konkurrieren mit Altsaisons ums Tagesbudget. Code Map und Tasks korrigiert, Build-Reihenfolge bleibt `ORDER BY date DESC`, neues AC.
  - `[high]` `[bad_spec]` Tasks benennen die Endpunkt-Liste des Backfills nicht, `incidents` fehlt. Folge: jedes Spiel kostet im Folge-Build weiter einen Request, der Backfill verfehlt sein Ziel. Task und Design Note ergänzt, neues AC.
  - `[high]` `[bad_spec]` Fenster-Ligen wurden gegen `mapping.register.competitions` validiert (enthält L2, L3) statt gegen `match_stats.tournaments`. Folge: eine L2-Stufe färbt das DQ-Gate dauerhaft rot. Validierungsbasis in Tasks und Code Map festgeschrieben, `nicht_anwendbar` um den Fall "Liga ohne Turnier-ID" erweitert.
  - `[high]` `[bad_spec]` Der Backfill hat keinen Fehler- und Exit-Vertrag. Folge: alle Abrufe scheitern, Job meldet trotzdem Erfolg. Vertrag in den Tasks festgeschrieben, neues AC.
  - `[medium]` `[bad_spec]` Die Zuordnungs-Persistenz hatte keinen Eindeutigkeits-Vertrag und verlor den Fuzzy-Score. Folge: ein lauf-lokaler Fehlmatch wird dauerhaft eingefroren, ein Spiel bekommt die Statistik eines anderen. Eigene Task plus Design Note.
  - `[medium]` `[bad_spec]` Tasks fordern nicht, dass `meta.coverage` und `meta.sources` im ERZEUGENDEN Build echt sind. Folge: Coverage ist immer einen Build alt, das AC war nicht erfüllt. Reihenfolge der Meldung festgeschrieben, neues AC.
  - `[medium]` `[bad_spec]` Coverage-Meldung schiebt `cutoff_utc` auf die Bauzeit und kollidiert im Reader-Namensraum mit dem TM-Inventur-Adapter (`L1` gegen `GER-Bundesliga`). Folge: ein Wochen altes Dataset sieht bei jedem Build frisch aus, der Report führt zwei Liga-Vokabulare. Invariante in Tasks und Code Map.

### 2026-07-15 — Review pass (Iteration 2, Neuableitung)
- intent_gap: 0
- bad_spec: 0
- patch: 24: (high 4, medium 13, low 7)
- defer: 0
- reject: 3
- addressed_findings:
  - `[high]` `[patch]` Kollisions-Rollback war nur phasenlokal, die match_stats-Zeile des Partnerspiels blieb geschrieben. Fix: `_entferne_kollidierte_stats` nach beiden Phasen in build.py, Resolver akkumuliert Kollisionen phasenübergreifend.
  - `[high]` `[patch]` Stichtag wanderte wieder auf die Bauzeit, weil `event_map.json` im Cache-Glob lag. Fix: Glob auf echte Endpunkt-Präfixe eingeschränkt, `event_map.json` und `.leer.json` ausgeschlossen. Verifiziert: sofascore cutoff 2026-07-14T22:05, nicht die Bauzeit.
  - `[high]` `[patch]` Transfermarkt-Coverage fehlte komplett, obwohl der Intent-Contract beide Quellen fordert. Fix: `transfermarkt_coverage_rows` plus `transfermarkt_cache_stand`, meta.sources trägt jetzt 300 echte coverage_rows.
  - `[high]` `[patch]` Liga-Vokabular kollidierte innerhalb der Quelle sofascore (`L1` gegen `GER-Bundesliga` des bestehenden Inventur-Adapters). Fix: eigener Reader-Namensraum plus `inventory_league_names()`, keine doppelten (source, league, season) mehr.
  - `[medium]` `[patch]` Backfill meldete ok bei null gewärmten Spielen, budget_offen zählte ein Spiel zu wenig, Completeness-Nenner kannte den 404-Cache und fehlende Teamnamen nicht, cache-sweep ohne pipeline_lock, Zuordnung ging bei Exception verloren, Cancel wirkte nicht, requests=0 bei Sperre, status.json fehlte bei leerem Fenster, InventoryError durchgereicht, Kollisionszustand nicht persistiert (Dauer-Flackern), Rohbestand bei jedem Build neu geparst, leere Antworten als fehlende Coverage, Fehlzuordnung nicht korrigierbar. 13 Fixes, alle mit Test wo Verhaltensunterschied.
  - `[low]` `[patch]` Sieben Härtungen: leeres tournaments als Fehler statt Übersprung, endpunkt_name mit Allow-List, fehler_serie-Reset bei Cache-Treffer, Manifest-Einheiten getrennt benannt, letztes_spiel nur gültig zugeordnet, incidents nur für TM-Timeline-Spiele, Strip-Feld gegen Validator-Pflichtfeld geprüft.

## Design Notes

Der `missingPlayers`-Strip gehört in diese Story, obwohl der lineups-Endpunkt erst in 10.2 abgerufen wird: der Strip muss stehen, **bevor** der erste lineups-Request rausgeht, sonst liegen Verletzungsdiagnosen mit Klarnamen im Rohbestand. Er wird deshalb generisch über `cache.strip_fields` konfiguriert und im Cache-Write verankert, nicht am Aufrufer.

Die Sperre ist ein eigener Kontrollfluss, kein Rückgabewert: eine `QuellenSperre`-Exception aus `_SofascoreClient.get` propagiert bis zur Phasengrenze, wird dort gefangen, in eine Phasen-Bilanz übersetzt und beendet die Phase. Das verhindert, dass ein Aufrufer sie versehentlich wie ein normales `fehler` behandelt und weiterläuft.

**Round-Robin gehört ausschließlich in den Backfill, nie in die Build-Phase.** Die beiden Reihenfolgen lösen verschiedene Probleme. Der Backfill arbeitet ein festes Fenster ab, und dort ist eine verteilte Reihenfolge richtig, weil eine Abbruch-Lücke sich sonst geschlossen an einem Ende sammelt und niemandem auffällt. Die Build-Phase arbeitet dagegen den ganzen Bestand mit einem kleinen Tagesbudget ab, und dort ist `ORDER BY date DESC` richtig, weil die App Tagesspiele zeigt: ein gestern beendetes Spiel muss seine Statistik vor einem Spiel aus 2015 bekommen. Wer beide gleichschaltet, verschlechtert die Aktualität der App, um ein Problem zu lösen, das die Build-Phase gar nicht hat.

**Der Backfill wärmt den Bestand für den Build, also muss er genau die Endpunkte holen, die der Build braucht.** Das sind heute drei: `statistics` und `graph` aus der match-stats-Phase und `incidents` aus der events-Phase. Lässt man `incidents` weg, kostet jedes Spiel des Fensters im Folge-Build weiter einen Request, und der Backfill verfehlt seinen einzigen Zweck für rund ein Drittel des Volumens.

**Der Eindeutigkeits-Vertrag der Zuordnung ist nötig, weil Persistenz Fehler einfriert.** Ein Fuzzy-Match, der zwei Spiele derselben Runde auf dieselbe event-id zieht, war früher ein lauf-lokaler Fehler und nach dem nächsten Build weg. Persistiert wird daraus ein dauerhafter Fehler: ein Spiel bekommt die Statistik eines anderen. Der bestehende DQ-Duplikat-Check greift nicht, weil er auf `[source, source_entity_id]` schlüsselt und nicht auf `canonical_id`. Deshalb: kollidieren zwei Spiele, wird keine der beiden Zuordnungen persistiert.

`core.source_map_game` wird heute genau einmal in `mapping/report.py` per CREATE angelegt und aus `MappingEntries` befüllt. Die Snapshot-Phasen laufen danach. Der Anhang-Vertrag muss deshalb explizit sein (INSERT ohne CREATE), sonst überschreibt eine zweite CREATE-Runde die espn-Zeilen. Der DQ-Duplikat-Check auf `[source, source_entity_id]` schützt dabei genau die richtige Invariante.

## Verification

**Commands:**
- `uv run pytest core/ pipeline/ api/` -- expected: grün, inklusive der neuen Tests zu Sperre, Resume, Strip und Completeness
- `uv run squadvector-pipeline build` -- expected: läuft durch, Manifest trägt die Request-Bilanz, DQ-Gate grün (kein Fenster konfiguriert heißt kein Completeness-Befund)
- `cd web && npm run codegen && npm run build` -- expected: grün, kein Schema-Drift

## Auto Run Result

Status: done

**Umgesetzte Änderung:** Der bestehende Sofascore-Client und die Build-Phasen wurden um vier Fähigkeiten erweitert, ohne neue Quelle und ohne neuen Endpunkt: persistierte Spiel-zu-Event-Zuordnung mit Eindeutigkeits-Vertrag, Request-Bilanz je Quelle und Endpunkt im Manifest und im Job-Log, zweistufiger Fehlerpfad (404 skippt, 403/429 stoppt die Quellen-Phase) mit Resume aus Cache, und ein Vollständigkeits-DQ-Check je Liga und Saison. Dazu ein Backfill-Subkommando mit eigenem Budget und Round-Robin, ein Cache-Sweep, der generische missingPlayers-Strip (Art. 9 DSGVO) und echte Coverage-Meldung für Sofascore und Transfermarkt.

**Geänderte Dateien:**
- `configs/domain.yaml` -- Sektionen sofascore.backfill, cache.strip_fields, dq.completeness
- `pipeline/src/squadvector_pipeline/snapshot/match_stats.py` -- QuellenSperre, Strip, Request-Bilanz, geteilter Resolver, Build-Reihenfolge unverändert
- `pipeline/src/squadvector_pipeline/snapshot/game_events.py` -- Sperre, Bilanz, geteilter Resolver
- `pipeline/src/squadvector_pipeline/snapshot/zuordnung.py` (neu) -- EventResolver plus event_map.json mit Eindeutigkeits- und Kollisions-Persistenz
- `pipeline/src/squadvector_pipeline/snapshot/backfill.py` (neu) -- Backfill-Modus, drei Endpunkte, Fehler- und Exit-Vertrag, Cancel, Budget-Abbruch
- `pipeline/src/squadvector_pipeline/snapshot/cache_sweep.py` (neu) -- Sweep über alle Cache-Dateien unter pipeline_lock
- `pipeline/src/squadvector_pipeline/snapshot/dq.py` -- Check-Typ completeness mit nicht_anwendbar-Regeln und bereinigtem Nenner
- `pipeline/src/squadvector_pipeline/snapshot/build.py` -- Coverage vor _write_snapshot_db, Kollisions-Rollback, Manifest-Bilanz, Zuordnungs-Anhang
- `pipeline/src/squadvector_pipeline/mapping/report.py` -- append_source_map_rows (INSERT ohne CREATE)
- `pipeline/src/squadvector_pipeline/inventory/report.py` -- Sofascore- und Transfermarkt-Coverage, Payload-Glob, echter Stichtag
- `pipeline/src/squadvector_pipeline/cli.py` -- Subkommandos backfill, cache-sweep, zuordnung-invalidieren
- 7 Testdateien plus api/tests/test_seed_integration.py (Regression gegen den realen Vor-10.1-Seed)

**Review-Befunde:** Pass 1 fand 7 bad_spec-Befunde (Round-Robin falsch skaliert plus sechs unbenannte Verträge), Spec geschärft und Code neu abgeleitet. Pass 2 fand 24 Patches am neuen Code (4 hoch, 13 mittel, 7 niedrig), alle behoben, 3 Befunde rejected. 0 deferred.

**Verifikation:** uv run pytest core/ pipeline/ api/ -> 668 passed. uv run squadvector-pipeline build -> Snapshot 0035_20260714 gebaut und aktiviert, DQ-Gate bestanden (kritisch 0, unkritisch 0, 14 geprüft, 3 nicht anwendbar). cd web && npm run codegen && npm run build -> grün, kein Schema-Drift. meta.sources trägt echte coverage_rows für sofascore (75) und transfermarkt (300), cutoff_utc für beide nicht die Bauzeit.

**Restrisiken:** Der Backfill mit realen Netz-Requests ist noch nie gegen die Quelle gelaufen (die Story baut nur die Fähigkeit, kein echter Lauf). Ob Sofascore die geplante Request-Zahl durchlässt, bleibt ungeprobt, deshalb sind Resume und harter Stopp die Absicherung. followup_review_recommended ist true, weil Pass 2 mit einem Datenintegritäts-Fix (phasenübergreifender Kollisions-Rollback) substanziell war.
