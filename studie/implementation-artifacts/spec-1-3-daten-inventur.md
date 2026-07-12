---
title: 'Story 1.3: Daten-Inventur mit Coverage-Report'
type: 'feature'
created: '2026-07-11'
status: 'done'
review_loop_iteration: 0
baseline_revision: 'NO_VCS (Hash-Manifest: scratchpad baseline-1-3.txt)'
final_revision: 'NO_VCS'
followup_review_recommended: true
context:
  - '{project-root}/studie/implementation-artifacts/epic-1-context.md'
  - '{project-root}/docs/daten-katalog.md'
  - '{project-root}/studie/planning-artifacts/architecture/architecture-wbs_final_project-2026-07-10/ARCHITECTURE-SPINE.md'
warnings: [oversized]
---

<intent-contract>

## Intent

**Problem:** Die Feld- und Quellenauswahl aller Folge-Epics soll empirisch fallen, aber es existiert keine Inventur-Mechanik: kein Quellen-Ingest, kein Coverage-Report, keine Rate-Limit- oder Budget-Durchsetzung.

**Approach:** Pipeline-CLI `inventory` mit Quellen-Registry über die 12 Katalog-Quellen, cache-first gegen `data/raw/`, erzwungene Rate Limits und Request-Budgets, Fehler-Isolation je Quelle und ein Coverage-Report als DuckDB-Tabellen unter `data/raw/` (Quelle × Liga × Saison × Kernfeld: Zeilenzahl, Füllgrad) samt der zwei Pflicht-Verprobungen (Sofascore-Heatmap-Endpoint, Transfermarkt-game_ids kommender Spieltage).

## Boundaries & Constraints

**Always:**
- `docs/daten-katalog.md` ist die kanonische Referenz für Quellen, Reader, Kernfelder, Rate Limits und Fallstricke. Kernfeld-Listen je Quelle werden daraus in eine versionierte Config destilliert (`configs/`), nicht hart im Code.
- soccerdata ausschließlich als Fork-Pin `git+https://github.com/Robin-Reiche/soccerdata@1da16a4` (nie Upstream, nie PyPI).
- `SOCCERDATA_DIR` und alle Downloader-Caches zeigen auf `$DATA_DIR/raw/`, nie ins Home. `data/raw/` ist versionierter Primärbestand: historische Stände genau einmal laden, kein Lauf löscht Bestand.
- Rate Limits bindend: FBref 7s-Delay und genau eine Reader-Instanz, ungedrosselte Reader auf 1 Request/Sekunde, strikt sequenziell innerhalb einer Quelle, keine Parallelisierung.
- Request-Budgets für ToS-Graubereichs-Quellen (Sofascore, WhoScored, transfermarkt-api-Testinstanz) versioniert in `configs/`; bei Erreichen stoppt nur dieser Quell-Lauf mit Klartext-Befund, Verbrauch wird protokolliert.
- Fehler-Isolation: eine scheiternde Quelle erzeugt einen Fehler-Eintrag im Report, andere Quellen bleiben unabhängig lauffähig, kein Gesamtabbruch.
- Ingest-Konvention: jeder Wert außerhalb der ausgewiesenen Quell-Coverage wird NULL, nie 0. Polars primär, pandas nur an soccerdata-Interop-Rändern.
- Report ist ein strukturiertes Tabellen-Artefakt unter `data/raw/` (DuckDB), per CLI einsehbar — kein HTML, kein Notebook. Die Snapshot-View kommt erst mit Story 1.4.
- Ziel-Ligen: Top-5 (`ENG-Premier League`, `ESP-La Liga`, `GER-Bundesliga`, `ITA-Serie A`, `FRA-Ligue 1`) plus deutsche 2. Bundesliga und 3. Liga über `league_dict.json`-Erweiterung, wo die Quelle es laut Katalog hergibt (FBref, ESPN verifiziert; Understat kann es nicht). Saisons-Scope konfigurierbar, Default 2021 bis 2025 (Startjahr-Integer).
- Live-Läufe dieser Iteration bewusst klein: stabile HTTP-Quellen (ClubElo, ESPN) je eine Liga und Saison, Cache-First-Nachweis per Wiederholungslauf, die zwei Verprobungen mit einstelligen Request-Zahlen. Browser-Quellen (FBref, WhoScored, SoFIFA) werden registriert und sind einzeln startbar, ihr Voll-Lauf ist Betriebsaufgabe nach der Story.
- Niemals `git commit` oder `git push`.

**Block If:**
- Der Fork-Pin `Robin-Reiche/soccerdata@1da16a4` ist nicht installierbar (Repo weg, Commit fehlt) — nicht auf Upstream ausweichen.
- Ein Live-Pflichtlauf (ClubElo, ESPN, die zwei Verprobungen) scheitert an fehlender Internetverbindung.

**Never:**
- Kein Voll-Scrape der Historie in dieser Iteration, keine Selenium-Volläufe, kein Understat-Massenabruf.
- Kein Snapshot-Build, keine DuckDB-Snapshot-Namensräume, kein ID-Mapping (Stories 1.4 und 1.6), keine App-/API-View des Reports, kein News-Archiv-Ingest (Epic 7).
- Keine Parallelisierung über Quellen hinweg in dieser Story (Job-Infrastruktur kommt in 1.7), CLI läuft synchron im Vordergrund.
- Kein xG aus FBref erwarten (seit 2026-01-20 entfernt, Katalog "Was NICHT geht").

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Einzel-Quelle | `inventory --source clubelo` | Nur diese Quelle läuft, sequenziell, Daten unter `data/raw/`, Coverage-Zeilen im Report | No error expected |
| Wiederholung | Zweiter identischer Lauf | Daten aus Cache, 0 neue HTTP-Requests (nachweisbar im Protokoll) | No error expected |
| Rate Limit | Quelle ohne eigenes Delay | Requests ≥ 1s Abstand, FBref ≥ 7s, im Protokoll sichtbar | No error expected |
| Budget erreicht | Graubereichs-Quelle, Budget n erreicht | Quell-Lauf stoppt, Klartext-Befund im Report, Verbrauch protokolliert | Kein Crash, andere Quellen unberührt |
| Quelle tot | Nicht erreichbare Quelle (z. B. MatchHistory-503) | Fehler-Eintrag im Report mit Grund, Exit des Gesamtlaufs bleibt nutzbar | Kein Gesamtabbruch |
| Unbekannte Quelle | `inventory --source gibtsnicht` | Deutsche Fehlermeldung mit Liste registrierter Quellen, Exit ≠ 0 | Kein Traceback |
| Heatmap-Verprobung | `inventory --probe heatmap` | Realer Sofascore-Request, Befund (Verfügbarkeit, Struktur, Liga-Abdeckung) als Report-Zeile | Negativ-Befund ist gültiges Ergebnis |
| game_id-Verprobung | `inventory --probe tm-game-ids` | Prüfung kommender Spieltage, Befund im Report, bei Nichtverfügbarkeit Vermerk "Surrogate-Key vor Vorhersage-Baustufe nötig" | Negativ-Befund ist gültiges Ergebnis |
| Report ansehen | `inventory-report` | Tabellarische Ausgabe je Quelle/Liga/Saison mit Zeilenzahlen und Füllgraden | Leerer Report zeigt erklärenden Hinweis |

</intent-contract>

## Code Map

Bestand (erweitern):

- `pipeline/pyproject.toml` — bekommt Dependencies: soccerdata (Fork-Pin), duckdb, polars, curl_cffi, PyYAML; Dependency auf `core` (Config-Loader)
- `pipeline/src/squadvector_pipeline/cli.py` — CLI-Stub aus 1.1, bekommt Subcommands `inventory` und `inventory-report`
- `core/src/squadvector_core/config.py` — `get_data_dir()` vorhanden; ggf. Loader für configs/-Dateien ergänzen (eine Funktion, kein Framework)
- `.env.example` / `scripts/dev.sh` — unverändert (Pipeline-CLI läuft eigenständig, nutzt dieselbe DATA_DIR-Auflösung)

Neu:

- `configs/league_dict.json` — quellenübergreifende Liga-Definitionen (Top-5 plus DE-2/3 je Quelle laut Katalog)
- `configs/teamname_replacements.json` — Startstand (leer bzw. Katalog-Minimum), aktiv gepflegt ab Mapping-Story
- `configs/inventory.yaml` — Quellen-Liste mit Kernfeld-Listen je Quelle/Reader (aus daten-katalog.md destilliert), Ziel-Saisons, Request-Budgets (sofascore, whoscored, transfermarkt_api)
- `pipeline/src/squadvector_pipeline/inventory/__init__.py` + `registry.py` — Quellen-Registry: Name → Adapter (die 12 Katalog-Quellen)
- `pipeline/src/squadvector_pipeline/inventory/adapters/*.py` — ein Adapter je Quelle: soccerdata-Reader-basiert (clubelo, espn, fbref, understat, sofascore, whoscored, sofifa, matchhistory) plus Sonderpfade (statsbomb, transfermarkt, reep, ergaenzung); jeder Adapter deklariert Reader-Methoden, Kernfelder, Drossel und Budget
- `pipeline/src/squadvector_pipeline/inventory/throttle.py` — Ratenbegrenzer (min. Abstand je Quelle) und Request-Zähler/Budget-Wächter mit Protokoll
- `pipeline/src/squadvector_pipeline/inventory/report.py` — Coverage-Berechnung (Polars: Zeilen, non-NULL je Kernfeld) und DuckDB-Schreiber (`data/raw/inventory/inventory.duckdb`: Tabellen `runs`, `coverage`, `findings`)
- `pipeline/src/squadvector_pipeline/inventory/probes.py` — die zwei Verprobungen (Sofascore-Heatmap via curl_cffi, Transfermarkt-game_ids kommender Spieltage)
- `pipeline/tests/test_inventory_*.py` — netzfreie Tests mit synthetischer Quelle

## Tasks & Acceptance

**Execution:**
- [x] `pipeline/pyproject.toml` -- Dependencies ergänzen (soccerdata Fork-Pin als git-Quelle, duckdb, polars, curl_cffi, PyYAML, core-Workspace-Dependency), `uv sync` grün -- AR-1, Spine-Stack
- [x] `configs/league_dict.json` + `configs/teamname_replacements.json` + `configs/inventory.yaml` -- Ligen, Kernfeld-Listen je Quelle (aus daten-katalog.md, je Quelle die dokumentierten Reader und deren Kernfelder), Saisons-Default 2021-2025, Request-Budgets -- FR-44, NFR-7
- [x] `pipeline/.../inventory/throttle.py` -- Drossel (konfigurierbarer Mindestabstand, FBref 7s, Default 1s) plus Budget-Wächter (Zähler je Quelle und Lauf, Stopp mit Klartext-Befund) inkl. Protokollierung -- NFR-2, NFR-7
- [x] `pipeline/.../inventory/registry.py` + `adapters/*` -- 12 Adapter mit einheitlichem Vertrag (fetch je Liga/Saison → Frames mit Herkunft, deklarierte Kernfelder, cache-first via SOCCERDATA_DIR=$DATA_DIR/raw bzw. eigene versionierte Ablage), NULL-statt-0-Konvention an der Ingest-Kante -- FR-44, AR-4, AR-17
- [x] `pipeline/.../inventory/report.py` -- Coverage je Quelle × Liga × Saison × Kernfeld (Zeilenzahl, Füllgrad) nach `data/raw/inventory/inventory.duckdb` (runs, coverage, findings), append je Lauf -- FR-44, AR-12-Konvention "Reports sind Daten"
- [x] `pipeline/.../inventory/probes.py` -- Heatmap-Probe (Sofascore-Endpoint real, Struktur und Liga-Abdeckung als findings-Zeile) und TM-game_id-Probe (kommende Spieltage, Befund inkl. Surrogate-Vermerk bei Negativ) -- FR-44, AR-21
- [x] `pipeline/.../cli.py` -- `inventory --source <name> [--league] [--season] [--probe heatmap|tm-game-ids]` und `inventory-report` (tabellarische Ausgabe aus DuckDB), deutsche Meldungen, unbekannte Quelle mit Registry-Liste -- FR-44, AR-18
- [x] `pipeline/tests/` -- netzfrei: Drossel-Abstände, Budget-Stopp, Fehler-Isolation (Fake-Quelle wirft), NULL-Konvention, Report-Schema und Füllgrad-Rechnung, CLI-Fehlerpfad unbekannte Quelle -- AR-18, I/O-Matrix
- [x] Live-Pflichtläufe -- ClubElo und ESPN (je 1 Liga/Saison), Wiederholungslauf mit 0-Request-Nachweis, beide Probes real, Ergebnisse in inventory.duckdb -- FR-44, NFR-2, AR-21
- [x] Verifikation -- alle Commands unten, Ergebnisse festhalten -- Testable-Standard

**Acceptance Criteria:**
- Given die in `configs/` versionierten Quell-Konfigurationen gemäß daten-katalog.md, when die Inventur für eine einzelne Quelle per Pipeline-CLI startet, then läuft ausschließlich diese Quelle, strikt sequenziell und cache-first, und hält die Rate Limits ein (FBref 7s, ungedrosselt max. 1 Request/s, keine Parallelisierung) (FR-44, NFR-2, AR-18).
- Given abgeschlossene Inventur-Läufe, when der Coverage-Report erzeugt wird, then weist er je Quelle, Liga und Saison die real angekommenen Felder mit Zeilenzahlen und Füllgraden der Kernfelder aus (Kernfeld-Listen gemäß daten-katalog.md), als strukturierte Tabellen in `data/raw/` (per CLI und DuckDB einsehbar), der Roh-Bestand liegt versioniert unter `data/raw/` und Werte außerhalb der Quell-Coverage sind NULL, nie 0 (FR-44, AR-4, AR-17).
- Given eine bereits inventarisierte Quelle, when dieselbe Inventur erneut läuft, then kommen historische Daten aus dem Cache ohne erneute Requests (NFR-2).
- Given der Inventur-Lauf, when die Verprobungen laufen, then ist der Heatmap-Endpoint real abgefragt und dokumentiert (Verfügbarkeit, Struktur, Liga-Abdeckung), und die Verfügbarkeit von Transfermarkt-game_ids für kommende Spieltage ist geprüft und festgehalten, bei Nichtverfügbarkeit mit Surrogate-Key-Vermerk (FR-44, AR-21).
- Given eine ToS-Graubereichs-Quelle mit konfiguriertem Budget, when das Budget erreicht ist, then stoppt der Lauf dieser Quelle mit Klartext-Befund und protokolliertem Verbrauch (NFR-7, AR-18).
- Given eine nicht erreichbare Quelle, when deren Inventur startet, then endet dieser Quell-Lauf mit Fehler-Eintrag im Report, andere Quellen bleiben unabhängig ausführbar, kein Gesamtabbruch (NFR-3).

## Spec Change Log

## Review Triage Log

### 2026-07-12 — Review pass
- intent_gap: 0
- bad_spec: 0
- patch: 24: (high 1, medium 7, low 16)
- defer: 1: (high 0, medium 1, low 0)
- reject: 3
- addressed_findings:
  - `[high]` `[patch]` FBref-MultiIndex-Spalten machten die Coverage inhaltlich falsch (str(tuple)-Namen, kaputte Identitätsspalten, alles "fehlt") — Flattening in to_polars mit MultiIndex-Fixture-Test
  - `[medium]` `[patch]` Budget zählte Reader-Aufrufe statt Requests (konnte nie greifen) — konservative Vorab-Schätzung (Ligen×Saisons) stoppt vor dem Call, Cache-Datei-Delta bucht nach, beide Zahlen im Protokoll
  - `[medium]` `[patch]` Cache-Beweis zählte nur neue Dateien, Überschreibungen unsichtbar — mtime/size-Snapshot-Diff, .git ausgeschlossen
  - `[medium]` `[patch]` Probes ohne Fehler-Isolation (roher Traceback statt Befund, ComputeError bei String-Datum, korrupte gz-Datei dauerhaft, Heatmap-Status ok bei Totalausfall, Cap-Rechnung erlaubte 10-11 Requests) — try-Pfade mit deutschen Befunden, atomare Downloads, korrekte Cap-Reserve, 404-Spieler-Fallback
  - `[medium]` `[patch]` Exit-Code invertiert (0 sobald irgendeine Quelle ok) — Exit 1 sobald eine Quelle nicht ok ist
  - `[medium]` `[patch]` DuckDB-Persistenzfehler brach den Gesamtlauf (Fehler-Isolation verletzt) — try um record_*, Abbruch-Eintrag bei SIGINT
  - `[medium]` `[patch]` fill_rate 0.0 für fehlende Spalten kollidierte mit NULL-Konvention — NULL bei Status fehlt, benannte INSERT-Spaltenlisten, schema_version-Tabelle (DuckDB kennt kein PRAGMA user_version), Tie-Break run_id
  - `[medium]` `[patch]` headless=True erzwungen gegen WhoScored-Fork-Default (geblockt), Chrome-Pfad hart — headless nur bei expliziter Config, SQUADVECTOR_CHROME-Override mit Existenz-Check
  - `[low]` `[patch]` CLI-Hygiene (Config-Fehler, Probe+Filter, Dedupe, Season-Plausibilität, leere Argumente), Registry-Validierung (yaml leer, reader_class, Budget-Key), StopIteration/KeyError/NoDataError-Guards in 5 Adaptern, atomare reep-Downloads, Throttle-Floor 1s/7s, DB-Öffnungs-Fehlermeldung, jüngste-Befunde-Ansicht, soccerdata==1.9.0-Constraint, object-Spalten-Fallback, sorted(GLOBAL_TABLES) (16 Einzel-Patches)

## Design Notes

- Adapter-Vertrag schlank halten: eine Basis-Klasse für soccerdata-Reader (Konstruktor-Args: leagues, seasons, data_dir, ggf. path_to_browser='/usr/bin/google-chrome'), Sonder-Adapter überschreiben fetch. Kein Plugin-System, die Registry ist ein Dict.
- Cache-First-Nachweis: der Throttle zählt tatsächliche HTTP-Zugriffe nicht zuverlässig durch soccerdata hindurch — stattdessen misst der Adapter Läufe über die Cache-Verzeichnis-Statistik (neue Dateien unter `data/raw/<quelle>/`) plus soccerdata-Logging; der Wiederholungs-Nachweis gilt als erbracht, wenn keine neuen Cache-Dateien entstehen und die Laufzeit um Größenordnungen fällt. Im Protokoll festhalten.
- FBref-Drossel: soccerdata drosselt teils selbst; unsere Drossel ist die bindende Untergrenze obendrauf (Doppel-Drossel ist erlaubt, Unterschreitung nie).
- MatchHistory ist laut Katalog aktuell 503-geblockt: als realer Beleg für den Fehler-Eintrag-Pfad nutzbar, nicht fixen (Workaround ist Betriebsthema).
- Die transfermarkt-Datenpfade (Kaggle-Dataset, R2-DuckDB, Test-API mit 2 Requests/3s) stehen im Katalog §10; für die game_id-Probe die günstigste real verfügbare Route wählen und die Wahl im Befund dokumentieren. Die self-hosted transfermarkt-api bleibt deferred.
- DuckDB-Report bewusst unter `data/raw/inventory/` (Primärbestand-Teilbaum, einziger Schreiber ist die Inventur-CLI) — nicht `data/snapshots/` (gehört Story 1.4).
- reep-CSVs mit `dtype=str, keep_default_na=False` laden (führende Nullen), StatsBomb Open Data einmal lokal spiegeln statt requests_cache zu vertrauen (Katalog quellenübergreifende Hinweise).

## Verification

**Commands:**
- `uv sync` -- expected: Fork-Pin aufgelöst (soccerdata @ 1da16a4), alle neuen Dependencies installiert
- `uv run --package squadvector-pipeline pytest pipeline/ -q` -- expected: alle Tests grün, netzfrei lauffähig
- `uv run squadvector-pipeline inventory --source clubelo` (mit DATA_DIR gesetzt) -- expected: Exit 0, Daten unter `data/raw/`, coverage-Zeilen in inventory.duckdb
- Wiederholung desselben Befehls -- expected: 0 neue Cache-Dateien, Protokoll vermerkt Cache-Treffer
- `uv run squadvector-pipeline inventory --source espn --league "GER-Bundesliga" --season 2024` -- expected: Exit 0, Coverage-Zeilen mit Füllgraden
- `uv run squadvector-pipeline inventory --probe heatmap` und `--probe tm-game-ids` -- expected: je eine findings-Zeile mit Befund
- `uv run squadvector-pipeline inventory --source gibtsnicht` -- expected: Exit ≠ 0, deutsche Meldung mit Quellen-Liste
- `uv run squadvector-pipeline inventory-report` -- expected: tabellarische Ausgabe der gesammelten Coverage
- `python3 -c "import duckdb; print(duckdb.connect('<DATA_DIR>/raw/inventory/inventory.duckdb').sql('select source, count(*) from coverage group by 1').fetchall())"` -- expected: Zeilen für clubelo und espn

**Manual checks (if no CLI):**
- Protokoll eines Laufs zeigt Request-Abstände ≥ 1s (Stichprobe im Log)

## Auto Run Result

Status: done

**Umgesetzte Änderung:** Story 1.3 komplett — Daten-Inventur: Quellen-Registry über die 12 Katalog-Quellen, CLI `inventory`/`inventory-report`, Drossel (1s Floor, FBref 7s) und Request-Budgets mit Vorab-Schätzung plus dateibasierter Nachbuchung, Fehler-Isolation je Quelle, Coverage-Report als DuckDB unter `data/raw/inventory/` (runs, coverage, findings, schema_version), NULL-nie-0-Konvention inkl. MultiIndex-Flattening. Beide Pflicht-Verprobungen real gelaufen: Sofascore-Heatmap-Endpoint verfügbar (100x100-Raster, hasEventPlayerHeatMap-Flag, Bundesliga und Premier League verprobt), Transfermarkt-game_ids für kommende Spieltage NICHT verfügbar — Surrogate-Key-Vermerk für die Vorhersage-Baustufe (Epic 5) ist im Report persistiert.

**Geänderte Dateien:** Neu: `configs/{inventory.yaml,league_dict.json,teamname_replacements.json}`, `pipeline/.../inventory/{registry,runner,throttle,report,probes}.py`, `adapters/{base,clubelo,soccerdata_sources,statsbomb,transfermarkt,reep,ergaenzung}.py`, 5 Test-Module. Geändert: `pipeline/pyproject.toml` (soccerdata==1.9.0 als Fork-Pin git @1da16a4, duckdb, polars, curl_cffi, pyyaml, pyarrow), `cli.py`, `core/config.py` (get_configs_dir), `uv.lock`.

**Review-Befunde:** 24 Patches (1 high: FBref-MultiIndex machte die Coverage inhaltlich falsch — reproduziert und mit Fixture-Test gefixt; 7 medium: Budget-Zählung, Cache-Beweis, Probe-Fehlerpfade, Exit-Code-Semantik, Persistenz-Isolation, fill_rate-NULL, Browser-Quellen-Konfiguration; 16 low), 1 deferred (Transfermarkt-Volllauf-Effizienz), 3 rejected (current-season-Cache-Umgehung und config-Sync-Richtung sind by design, soccerdata-logs kosmetisch). Kein intent_gap, kein bad_spec.

**Verifikation:** 39 pytest grün (netzfrei, inkl. MultiIndex-, Budget-, Exit-Code-, Probe-Fehlerpfad-Tests). Live: ClubElo 240 Coverage-Zeilen und Wiederholungslauf mit 0 neuen und 0 überschriebenen Cache-Dateien, ESPN GER-Bundesliga 2024 (306 Spiele, 7 Kernfelder 100 %), MatchHistory-503 als realer Fehler-Eintrag mit Exit 1, beide Probes mit persistierten Befunden (8 bzw. 1 Request, Budgets eingehalten). Append-only nachgewiesen: Alt-Zeilen checksummenidentisch nach Migration.

**Restrisiken:** Browser-Quellen (FBref, WhoScored, SoFIFA) sind registriert aber nie live gelaufen — erster echter Lauf ist Betriebsaufgabe und kann an Cloudflare/Incapsula scheitern. Die Budget-Nachbuchung approximiert Requests über Cache-Datei-Deltas (soccerdata-interne Retries bleiben unsichtbar). ESPN-Lauf vor den Patches lief mit alter Zählung, Coverage-Daten selbst sind korrekt. Kein Commit (Projektregel).
