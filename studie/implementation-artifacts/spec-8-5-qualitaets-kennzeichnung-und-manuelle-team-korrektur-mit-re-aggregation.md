---
title: 'Story 8.5: Qualitäts-Kennzeichnung und manuelle Team-Korrektur mit Re-Aggregation'
type: 'feature'
created: '2026-07-24'
status: 'done'
review_loop_iteration: 0
followup_review_recommended: false
baseline_revision: '0e7454b4afbe5b1cfde72652ff36b98210e8aedc'
final_revision: 'fc8b763'
context: []
warnings: [oversized, multiple-goals]
---

<intent-contract>

## Intent

**Problem:** Die CV-Ergebnisansicht (Story 8.4) zeigt Kennzahlen ohne ihre Qualität und ohne Korrekturmöglichkeit. Die Track-Abdeckung liegt zwar je Track vor, wird aber nicht angezeigt, es gibt keine Kalibrierungsgüte an den Kennzahlen und keinen Weg, eine falsche Team-Zuordnung zu korrigieren. Damit fehlt die Datenehrlichkeit (Kern des Epics) und der Gate-B-Vollpfad.

**Approach:** Die von 8.3 geschriebenen Qualitäts-Artefakte (`quality/guete.json`) werden gelesen und gegen die Schwellen aus `configs/domain.yaml` verglichen, betroffene Kennzahlen sichtbar als eingeschränkt belastbar markiert. Team-Korrekturen werden als neue `cv_korrektur`-Zeilen im Nutzer-Store gespeichert (API einziger Schreiber) und beim Lesen der Ergebnisansicht deterministisch on-demand angewendet: die betroffenen Team-Aggregate werden in-memory neu gerechnet, die Roh-Artefakte nie überschrieben.

## Boundaries & Constraints

**Always:**
- Re-Aggregation läuft im Serving-Prozess, in-memory, zur Lesezeit. Sie überschreibt **keine** Roh-Artefakte unter `data/cv/<analyse-id>/` (AR-7, NFR-4). Der einzige persistierte Zustand ist die `cv_korrektur`-Zeile in `data/app.db`, einziger Schreiber die API (AR-6).
- Nur team-bezogene Aggregate ändern sich (Ballbesitz je Team, Pässe, Schüsse, Team-Heatmaps). Spielerbezogene Kennzahlen (Distanz, Geschwindigkeiten, Sprints) bleiben bit-identisch (FR-43).
- Korrekturen sind an `manifest.lauf_utc` des Laufs gebunden. Ein Neu-Lauf vergibt neue Track-IDs und ein neues `lauf_utc`, gespeicherte Korrekturen des Vorlaufs sind dann nicht anwendbar und werden markiert statt angewendet (AR-7, AR-11).
- Personenbezug: weder Korrektur-Zeile noch Response tragen `player_id`, Trikotnummer oder Namen. Team-Encoding bleibt generisch (a/b plus Legende).
- Alle Schwellen (Track-Abdeckung, Reprojektionsfehler) kommen aus `configs/domain.yaml` über `meta.parameters`, kein Hardcoding in Pipeline oder UI (AR-13).
- Fachliche Degradations-Entscheidung fällt im Backend (Vergleich guete gegen `config.qualitaet`), das Frontend rendert nur.

**Block If:**
- Die pure Aggregationslogik ließe sich nicht ohne den CV-Stack (torch/cv2) ins Serving holen. (Nicht erwartet: `team_kennzahlen` und Helfer sind pure numpy/polars-Funktionen, verschiebbar nach `core`.)

**Never:**
- Kein Rewrite von `positionen.parquet`, `track_kennzahlen.parquet`, `team_kennzahlen.json` oder `guete.json` bei einer Korrektur.
- Kein Subprozess/Job je Korrektur (synchrone On-Demand-Ausnahme, nicht Batch).
- Keine `squadvector-pipeline` als Serving-Runtime-Dependency (würde torch/cv2/CUDA ziehen, bricht AD-6 und den serving-lean-Vertrag in `api/pyproject.toml`).
- Kein Auffüllen mit 0 bei unbekannten Werten, `null` bleibt `null`.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Fertige Analyse, keine Korrektur | `zustand=tracking_fertig`, keine `cv_korrektur`-Zeile | GET ergebnis wie 8.4 plus `guete`-Slot `data` mit Degradations-Flags; `manuelle_korrektur=false` | Kein Fehler |
| Team-Korrektur setzen | POST `{track_id gültig, team:"b"}` auf `tracking_fertig` | 200; Zeile unter aktuellem `lauf_utc` upserted; folgendes GET: `team_kennzahlen` neu gerechnet, Team-Label des Tracks korrigiert, `manuelle_korrektur=true`; Spielermetriken unverändert | Kein Fehler |
| Korrektur zurücksetzen | POST `{track_id, team:null}` | 200; Zeile gelöscht; GET liefert wieder die Roh-Team-Zuordnung | Kein Fehler |
| Korrektur auf nicht fertigem Lauf | `zustand ≠ tracking_fertig` oder Manifest `{}` | 409 problem+json mit deutschem `detail` | 409 |
| Unbekannte track_id | `track_id` nicht in `track_kennzahlen.parquet` des Laufs | 422 problem+json, deutscher Grund | 422 |
| Neu-Lauf nach Korrektur | gespeicherte Korrektur mit altem `lauf_utc`, Manifest trägt neues `lauf_utc` | GET: Korrektur NICHT angewendet, Roh-Werte gezeigt, `veraltete_korrekturen>0` als Vermerk | Kein Fehler |
| guete-Artefakt fehlt/kaputt | `quality/guete.json` weg oder unlesbar | `guete`-Slot `absence` `source_failed`, übrige Slots `data`, kein 500 | Kein 500 |
| Qualität unter Schwelle | `track_abdeckung_gesamt < track_abdeckung_min` oder `reprojektionsfehler_meter > reprojektionsfehler_max_meter` | `guete.data` mit `track_abdeckung_degradiert`/`kalibrierung_degradiert=true`; betroffene Kennzahlen tragen Tag „Eingeschränkt belastbar" | Kein Fehler |
| Neustart | Korrektur gespeichert, API und App neu gestartet | GET liest `cv_korrektur` erneut aus `app.db` und wendet sie an | Kein Fehler |

</intent-contract>

## Code Map

- `core/src/squadvector_core/userstore.py` -- Migrationskette `_MIGRATIONS` (Z. 240), `USERSTORE_VERSION=4` (Z. 24), Template `_migrate_to_3` (Z. 156, additive Tabelle + Index), `connect_for_api` (Z. 260). `cv_analysen` (Z. 200), `CvAnalyse`/`_CV_COLUMNS`/`_row_to_cv_analyse` (Z. 456/474/480), `insert_cv_analyse` (Z. 497), `get_cv_analyse` (Z. 565), `UserStoreError` (Z. 82), `utc_now_iso` (Z. 307). Frozen-CHECK-Regel (Z. 55-56, 160-162).
- `pipeline/src/squadvector_pipeline/vision/kennzahlen.py` -- pure numpy/polars-Funktionen, np/pl injiziert: `team_kennzahlen` (Z. 523) plus Helfer `_besitz` (Z. 302), `_pass_ereignisse` (Z. 387), `_schuss_ereignisse`, `_team_zum_zeitpunkt`, `_baelle_je_frame`, `_episoden`; `track_kennzahlen` (Z. 228), `erkenne_ereignisse` (Z. 507), `angriffsrichtung` (Z. 162), Konstanten `POSITIONEN_SPALTEN` (Z. 41). `positionen()` (Z. 112) ist der EINZIGE cv2-Nutzer (bleibt in pipeline). Callers: `tracking.py:90`, `heuristik_gate.py:272`, Tests `pipeline/tests/test_vision_kennzahlen.py`.
- `pipeline/.../vision/tracking.py` -- `run_tracking` (Z. 1123-1162) verdrahtet die puren Funktionen; `guete.json`-Writer (Z. 1147-1160): `{track_abdeckung_gesamt, reprojektionsfehler_meter, heuristik_guete, definition}`; `manifest`-Dict (Z. 1196-1286), `lauf_utc` (Z. 1199), Track-IDs run-lokal neu je Lauf.
- `core/src/squadvector_core/vision.py` -- `QualitaetConfig` (Z. 131: `reprojektionsfehler_max_meter`, `track_abdeckung_min`, `pass_praezision_min`, `schuss_praezision_min`), `_load_qualitaet` (Z. 358), `config.qualitaet` (Z. 230). `analyse_dir` (Z. 571), `SUBDIRS`/Dateikonstanten.
- `configs/domain.yaml` -- `vision.qualitaet` (Z. 609): `reprojektionsfehler_max_meter: 2.0`, `track_abdeckung_min: 0.85`.
- `api/src/squadvector_api/main.py` -- `get_vision_analyse_ergebnis` (Z. 4599), `_ergebnis_data` (Z. 4562, Slot-Assembler), Modell `VisionErgebnisData` (Z. 3631). Reader `_lies_track_kennzahlen`/`_lies_team_kennzahlen`/`_lies_positionen` (Z. 4491/4507/4546), `_lies_parquet` (Z. 4470, duckdb). Manifest-Read (Z. 3875). `VisionParameters` (Z. 166), `VisionAggregationParameters` (Z. 154), `_vision_response_meta` (Z. 3415, aggregation-Wiring Z. 3448). Mutations-Template `post_vision_analyse_tracking` (Z. 4804) + Body-Modell (Z. 4718). `_vision_store` (Z. 3763, Fehler→409), `_analyse_oder_404` (Z. 4391), `_problem` (Z. 978), `_PROBLEM_RESPONSES`. Store-Import-Block (Z. 52-75).
- `api/pyproject.toml` -- Serving-Runtime-Deps (Z. 6-14: duckdb, fastapi, pydantic, python-multipart, squadvector-core, uvicorn); `squadvector-pipeline` nur `dependency-groups.dev` (Z. 16-19). `core/pyproject.toml` -- nur `pyyaml` (Z. 8). `pipeline/pyproject.toml` -- `polars>=1.42,<1.43` (Z. 12), `numpy>=1.26,<3` (Z. 29).
- `api/tests/test_vision_api.py` -- `_schreibe_echte_ergebnisse` (Z. 1433, echtes Parquet via duckdb `_parquet_schreiben` Z. 1420, keine polars/numpy im Test), `_echt_fertig` (Z. 1483), `_bestandene_analyse` (Z. 770), guete-Fixture (Z. 1475). `conftest.py` `isolated_data_dir`, `kein_echter_job` (Z. 51).
- `core/tests/test_userstore.py` -- `data_dir`-Fixture (Z. 22), `_insert` (Z. 327), Migrations-Muster `test_migration_v3_to_v4_keeps_existing_rows` (Z. 480) mit `_v3_store` (Z. 461), `test_migration_3_check_bleibt_eingefroren` (Z. 504).
- `web/src/app/video-analyse/[analyseId]/ergebnisansicht.tsx` -- `Ergebnisansicht` (Z. 419), `KennzahlenTabelle` (Z. 91, Team-Zelle Z. 253, `abdeckung` ungenutzt), `TeamPanel` (Z. 279), `HeatmapPanel` (Z. 331), `Gapbox`/`ABSENZ_TITEL` (Z. 36, `below_threshold`→„Eingeschränkt belastbar" Z. 39), `HeuristikTag` (Z. 63), `teamName` (Z. 24).
- `web/src/lib/api/use-vision.ts` -- `VISION_QUERY_KEY=["vision"]` (Z. 45), `useVisionErgebnis` Key `["vision","ergebnis",id]` (Z. 73), `visionPost` (Z. 118), `deleteAnalyse` (Z. 181). Mutations-Muster `web/src/app/daten/pruef-queue.tsx` (Z. 202, await-invalidate + aria-live, keine optimistic updates). Primitive: `FokusTooltip` (`chart-basis.tsx:85`), `EmptyState`, `Skeleton`, `components/ui/{dialog,button}.tsx`. `web/package.json` -- kein `test`-Script (Web-Tests deferred).

## Tasks & Acceptance

**Execution:**
- [x] `core/src/squadvector_core/vision_aggregation.py` -- NEU. Die puren Aggregationsfunktionen (`team_kennzahlen` plus alle team-Helfer, `track_kennzahlen`, `erkenne_ereignisse`, `angriffsrichtung`, `POSITIONEN_SPALTEN`/`KLASSE_*`) unverändert aus `kennzahlen.py` hierher verschieben, np/pl bleiben injizierte Parameter. Rationale: `core` ist Runtime-Dep von api UND pipeline und bleibt cv2/torch-frei, so gewinnt das Serving nur reine numpy/polars-Wheels. `positionen()` bleibt in pipeline (einziger cv2-Nutzer).
- [x] `pipeline/src/squadvector_pipeline/vision/kennzahlen.py` -- behält `positionen()` und re-exportiert die verschobenen Symbole aus `squadvector_core.vision_aggregation`, damit `tracking.py`, `heuristik_gate.py` und die pipeline-Tests unverändert weiter über `kennzahlen` importieren. Chirurgischer Move, kein Verhaltens-Umbau.
- [x] `core/pyproject.toml` und `api/pyproject.toml` -- `polars>=1.42,<1.43` und `numpy>=1.26,<3` als Runtime-Dep ergänzen (Versionen wie pipeline). Rationale: On-Demand-Re-Aggregation läuft synchron im Serving.
- [x] `core/src/squadvector_core/userstore.py` -- `_migrate_to_5` (Template `_migrate_to_3`): Tabelle `cv_korrektur (analyse_id TEXT, lauf_utc TEXT, track_id INTEGER, neues_team TEXT NOT NULL CHECK(neues_team IN ('a','b')), angelegt_utc TEXT, geaendert_utc TEXT, PRIMARY KEY(analyse_id, lauf_utc, track_id))` plus Index, `IF NOT EXISTS`, frozener CHECK-Literal. `USERSTORE_VERSION=5`, an `_MIGRATIONS` anhängen. `CvKorrektur`-Dataclass, `_KORREKTUR_COLUMNS`, `_row_to_cv_korrektur`; `setze_cv_korrektur(con,*,analyse_id,lauf_utc,track_id,neues_team)` (Upsert via `ON CONFLICT ... DO UPDATE`, `with con:`, `sqlite3.Error→UserStoreError`), `loesche_cv_korrektur(con,*,analyse_id,lauf_utc,track_id)->bool`, `lies_cv_korrekturen(con,analyse_id)->list[CvKorrektur]` (alle lauf_utc). Symbole im `main.py`-Import-Block ergänzen.
- [x] `core/tests/test_userstore.py` -- `_v4_store`-Helfer plus `test_migration_v4_to_v5_keeps_existing_rows`, `test_migration_5_check_bleibt_eingefroren`, Round-Trip setze/lies/loesche und Upsert (zweites setze überschreibt neues_team, ändert geaendert_utc).
- [x] `api/src/squadvector_api/main.py` -- (a) `VisionQualitaetParameters` plus Feld `qualitaet` an `VisionParameters`, in `_vision_response_meta` aus `config.qualitaet` befüllen. (b) `VisionGueteData`/`VisionGueteSlot` und `_lies_guete(verzeichnis, config)` (liest `quality/guete.json`, setzt `track_abdeckung_degradiert = track_abdeckung_gesamt < track_abdeckung_min`, `kalibrierung_degradiert = reprojektionsfehler_meter > reprojektionsfehler_max_meter`; fehlt/kaputt → `Absence("source_failed")`); Feld `abdeckung_degradiert` an `VisionTrackKennzahl`; `guete`-Slot in `_ergebnis_data` verdrahten. (c) `_ergebnis_data` um Korrektur-Anwendung erweitern: `lies_cv_korrekturen`, nach `manifest.lauf_utc` partitionieren; anwendbare in-memory anwenden — Team-Spalte in positionen und track-Slot per Map überschreiben, `team_kennzahlen` via `core.vision_aggregation` auf `pl.read_parquet(positionen)` + Override neu rechnen (`frames_verarbeitet` aus `tracks/lauf.json`), `manuelle_korrektur`/`veraltete_korrekturen` an `VisionErgebnisData`; Roh-Dateien nie schreiben. (d) NEU `POST /api/vision/analyses/{id}/korrektur`, Body `VisionKorrekturRequest{track_id:int, team:Literal["a","b"]|None}`: `_analyse_oder_404`, 409 wenn nicht `tracking_fertig` oder Manifest `{}`, 422 wenn `track_id` nicht in `track_kennzahlen.parquet`; `team=null`→`loesche`, sonst `setze` unter aktuellem `lauf_utc`; Response `{data, meta}`.
- [x] `api/openapi.json` und `web/src/lib/api/types.gen.ts` -- `npm run codegen`, beide committen (sonst bricht das Drift-Gate in `npm run build`).
- [x] `api/tests/test_vision_api.py` -- `_schreibe_echte_ergebnisse` um eine possession-tragende `positionen`-Fixture erweitern (wenige Frames, ein Ball nahe eines Spielers je Team) plus setzbare guete-Werte. Tests: guete-Slot `data` mit Degradations-Flags gegen `config.qualitaet` und `source_failed` bei fehlendem Artefakt; `meta.parameters.qualitaet` gefüllt; POST Korrektur → GET `team_kennzahlen` neu gerechnet (Ballbesitz kippt), Team-Label korrigiert, `manuelle_korrektur=true`, Spielermetriken unverändert; Reset revertiert; POST auf nicht-fertig→409, unbekannte track_id→422; veralteter `lauf_utc`→nicht angewendet, `veraltete_korrekturen>0`; Persistenz über neue Store-Verbindung.
- [x] `web/src/lib/api/use-vision.ts` -- `korrigiereTeam(analyseId, trackId, team)` als `visionPost`-Wrapper (`{track_id, team}`), `useTeamKorrektur`-Mutation nach dem pruef-queue-Muster: `onSuccess` `await queryClient.invalidateQueries({queryKey:[...VISION_QUERY_KEY,"ergebnis",analyseId]})` plus aria-live-Ansage, `onError` deutscher Fehlertext, keine optimistic updates.
- [x] `web/src/app/video-analyse/[analyseId]/ergebnisansicht.tsx` -- Track-Abdeckung je Zeile und Kalibrierungsgüte an den Kennzahlen anzeigen; Tag „Eingeschränkt belastbar" auf degradierte Track-Zeilen (`abdeckung_degradiert`) und bei `kalibrierung_degradiert` auf die positionsabgeleiteten Kennzahlen (Idiom `HeuristikTag`, Erklärung via `FokusTooltip` aus `meta.parameters.qualitaet`). Team-Zelle bekommt eine Dialog-Aktion „Team ändern" (A/B) und „Zurücksetzen", verdrahtet an `useTeamKorrektur`. Bei `manuelle_korrektur` Tag „Manuell korrigiert" an `TeamPanel` und den betroffenen Zeilen; bei `veraltete_korrekturen>0` ein nüchterner Vermerk. Reuse Dialog/Button/EmptyState, keine neue Viz-Lib, kein Schwellen-Literal im Code.

**Acceptance Criteria:**
- Given eine gespeicherte Team-Korrektur, when API und App neu gestartet werden, then liest der Endpoint `cv_korrektur` erneut aus `data/app.db` und die korrigierten Team-Werte erscheinen wieder, ohne dass ein Roh-Artefakt verändert wurde.
- Given eine angewendete Korrektur, when die Roh-Artefakte unter `data/cv/<analyse-id>/` vor und nach der Korrektur verglichen werden, then sind `positionen.parquet`, `track_kennzahlen.parquet`, `team_kennzahlen.json` und `guete.json` byte-identisch (SHA-256 unverändert).
- Given mehrere Korrekturen nacheinander samt Zurücksetzen, when jede gespeichert wird, then entspricht das Ergebnis stets der deterministischen Neu-Aggregation aus unveränderten Roh-Artefakten plus aktuellem Korrektur-Stand.
- Given Korrektur und Response, when auf Personenbezug geprüft wird, then trägt keine `cv_korrektur`-Zeile und keine Response eine `player_id`, Trikotnummer oder einen Namen.
- Given das versionierte Referenzvideo, when das Gate-B-End-to-End-Szenario läuft, then bestehen Upload, Preflight, alle Jobphasen, Track-Abdeckung, Reprojektionsgrenze, persistierte Metriken, Replay und Qualitätsdarstellung, und Teamkorrektur, Zurücksetzen sowie Neu-Lauf erzeugen deterministisch den erwarteten Artefaktstand ohne Rohtracks zu überschreiben.

## Spec Change Log

Keine Einträge — kein bad_spec-Loopback in diesem Lauf.

## Review Triage Log

### 2026-07-24 — Review pass
- intent_gap: 0
- bad_spec: 0
- patch: 8: (high 0, medium 6, low 2)
- defer: 1
- reject: 2
- addressed_findings:
  - `[medium]` `[patch]` `delete_cv_analyse` ließ die `cv_korrektur`-Zeilen einer gelöschten Analyse verwaist zurück (Tabelle wuchs unbegrenzt). Löscht jetzt kaskadierend in derselben Transaktion, Core-Test ergänzt.
  - `[medium]` `[patch]` Der Ball-Track (klasse=ball) war team-korrigierbar: POST setzte eine Schein-Kennzeichnung und der Ball konnte über die Positionen-Überlagerung in eine Team-Heatmap lecken. `_track_ids_im_lauf` liefert jetzt nur Spieler-Tracks, sonst 422, API-Test ergänzt.
  - `[medium]` `[patch]` `_rechne_team_kennzahlen_neu` ließ den polars-Join/Coalesce ungeschützt: schema-fremde Positionen (track_id/team fehlt) warfen einen unbehandelten `PolarsError` → 500 statt Absenz. Join und Aggregation stehen jetzt im selben `try`, Rückgabe None (Roh-Team behalten).
  - `[medium]` `[patch]` `manuelle_korrektur` wurde schon vom Label-Loop gesetzt, unabhängig von der Team-Neu-Aggregation: bei unlesbaren Positionen trug der TeamPanel den Vermerk „Manuell korrigiert" über unveränderten Roh-Zahlen. Der Vermerk folgt jetzt allein dem `team_kennzahlen`-Recompute.
  - `[medium]` `[patch]` `_lies_frames_verarbeitet` bezog `frames_verarbeitet` aus tracks/lauf.json und kippte bei fehlender Datei oder float-Wert auf 0, sodass eine Korrektur `ball_abdeckung_anteil` still auf null zog. Bezieht den Wert jetzt primär aus dem autoritativen team_kennzahlen.json und akzeptiert float.
  - `[medium]` `[patch]` Der Determinismus-Kern (Endpoint-Recompute == pure Kern-Aggregation) war ungetestet, da die Team-JSON-Fixture nicht zur Positionen-Fixture passte. Identitäts-Test ergänzt (Selbst-Korrektur, Vergleich der frames-unabhängigen Team-Felder gegen `vision_aggregation.team_kennzahlen`).
  - `[low]` `[patch]` Ein transient unlesbares Manifest (lauf_utc None) markierte alle Korrekturen als „aus einem früheren Lauf" (falsche Ursache). `veraltete_korrekturen` zählt jetzt nur echte lauf_utc-Abweichungen.
  - `[low]` `[patch]` Die Positionen-Überlagerung ließ die team-abgeleitete `angriffsrichtung` lauf-original (kein aktueller Consumer). Als bewusste Grenze im Code kommentiert.

### 2026-07-24 — Review pass (Follow-up)
- intent_gap: 0
- bad_spec: 0
- patch: 6: (high 0, medium 3, low 3)
- defer: 2
- reject: 9
- addressed_findings:
  - `[medium]` `[patch]` `_als_zahl_oder_none` behandelte NaN/Infinity aus guete.json (json.loads akzeptiert die Tokens) als bekannten Messwert: nie degradiert und als ungültiges JSON-Token in die Response geleckt, sodass der Client-JSON-Parser bricht. Guard mit `math.isfinite`, nicht-finite wird `null`. End-to-End-Test ergänzt.
  - `[medium]` `[patch]` `_lies_frames_verarbeitet` rief `int(wert)` ohne Finit-Prüfung: ein NaN/Infinity-`frames_verarbeitet` in team_kennzahlen.json warf während einer Korrektur-Re-Aggregation `ValueError`/`OverflowError` → 500 statt Absenz (bricht AR-7 „kein 500"). `math.isfinite`-Guard ergänzt.
  - `[medium]` `[patch]` Der POST-Fehler wurde nur an die aria-live-Region gemeldet, der Dialog blieb für sehende Nutzer stumm offen (kein sichtbarer Fehler, Buttons wieder aktiv → erneutes Klicken). Sichtbarer Fehlertext im Dialog ergänzt, plus `korrektur.reset()` beim Öffnen für einen neuen Track, damit kein Alt-Fehler stale hängt.
  - `[low]` `[patch]` `_track_ids_im_lauf` warf bei einem Spieler-Track mit null/nicht-numerischer track_id `int(None)` → 500 im POST statt des vertraglichen 409/422. Guard auf finite Zahl.
  - `[low]` `[patch]` `_rechne_team_kennzahlen_neu` gab bei leeren/desynchronisierten Positionen ohne die korrigierte Track-ID einen Platzhalter-Recompute zurück (nicht None), sodass `manuelle_korrektur=true` „Manuell korrigiert" über null-Team-Zahlen setzte. Gibt jetzt None zurück, wenn keine Override-Track-ID in den Positionen liegt, Roh-Team bleibt.
  - `[low]` `[patch]` Die zwei breiten `except Exception`-Blöcke der Re-Aggregation schluckten jeden Fehler stumm (ein echter Recompute-Bug hätte unbemerkt Roh-Zahlen serviert). `log.warning(exc_info=True)` ergänzt, der breite Catch (kein 500) bleibt.

## Design Notes

**Re-Aggregation zur Lesezeit, nie auf Platte.** „Roh-Tracks nie überschrieben" (AR-7, NFR-4) heißt: die Korrektur lebt nur als `cv_korrektur`-Zeile in `app.db`. Der Ergebnis-Endpoint liest die unveränderten Roh-Artefakte, überlagert die Team-Spalte per `{track_id→team}`-Map in-memory und rechnet `team_kennzahlen` neu. Spielermetriken (Distanz/Geschwindigkeit/Sprints) hängen nur an x/y/t und bleiben damit identisch. Team-Heatmaps entstehen frontend-seitig aus dem positionen-Slot, dessen Team-Spalte bereits überlagert ist, also genügt ein Refetch.

**Warum polars/numpy in core+api (Option b).** Drei Wege: (a) api hängt an pipeline — kleinster Diff, aber zieht torch/cv2/CUDA ins Serving und bricht den serving-lean-Vertrag (AD-6, `api/pyproject.toml:16-19`); (b) pure Funktionen nach `core`, polars/numpy dort und in api — Serving gewinnt nur reine Wheels, der Grep `import (torch|cv2|...)` bleibt leer; (c) Subprozess je Request — unpassend für eine synchrone On-Demand-Ausnahme. Gewählt (b): die Logik ist bereits pur (nur `positionen()` nutzt cv2), der Move ist mechanisch und `kennzahlen.py` bleibt als Fassade.

**Lauf-Bindung über `lauf_utc`.** Es gibt kein `artefakt_stand`-Feld; `manifest.lauf_utc` wechselt bei jedem Lauf und der Neu-Lauf vergibt neue Track-IDs. Korrekturen werden unter dem aktuellen `lauf_utc` gestempelt, ein Neu-Lauf macht sie beim Lesen automatisch nicht anwendbar (AR-11). `guete.json` ist team-unabhängig, die Qualitätsanzeige damit orthogonal zur Korrektur.

## Verification

**Commands:**
- `uv run --package squadvector_core pytest core/` -- erwartet: grün, Migration v4→v5 und Store-Methoden inklusive.
- `uv run --package squadvector_api pytest api/` -- erwartet: grün, neue guete-, Korrektur- und Re-Aggregations-Tests inklusive, Stand ≥ 8.4.
- `grep -rEn "import (torch|cv2|scipy|transformers|trackers)" api/src core/src` -- erwartet: keine Treffer (polars/numpy sind erlaubt, der CV-Stack bleibt draußen).
- `uv run --package squadvector_api python -c "import squadvector_api.main"` -- erwartet: importiert ohne torch/cv2 (serving-lean hält).
- `cd web && npm run codegen && npm run build` -- erwartet: Drift-Check ohne Befund, Build Exit 0.
- `grep -rEn "0\.85|2\.0" web/src/app/video-analyse` -- erwartet: kein Schwellen-Literal, Werte aus `meta.parameters.qualitaet`.

**Manual checks (if no CLI):**
- `web/` hat keinen Test-Runner (deferred). Gegen eine fertige Analyse im laufenden `scripts/dev.sh`: Track-Abdeckung und Kalibrierungsgüte sichtbar an den Kennzahlen, degradierte Werte tragen „Eingeschränkt belastbar"; „Team ändern" schreibt die Korrektur, Ballbesitz/Team-Heatmaps aktualisieren ohne Neustart, „Manuell korrigiert"-Vermerk erscheint, Spielerwerte bleiben gleich; „Zurücksetzen" revertiert.
- Gate-B-Referenzvideo: Vollpfad inklusive Korrektur, Zurücksetzen und Neustart deterministisch, SHA der Roh-Artefakte vor/nach Korrektur unverändert.


## Auto Run Result

Status: done (Follow-up-Review-Pass)

**Zusammenfassung:** Follow-up-Review der bereits umgesetzten Story 8.5. Blind Hunter und Edge Case Hunter liefen adversarial gegen den Vollen Diff seit `0e7454b`. Aus 18 Roh-Befunden nach Dedup und Triage: 6 Patches angewandt, 2 neue Ledger-Einträge, 9 verworfen. Kein intent_gap, kein bad_spec, also kein Loopback. Alle sechs Fixes sind lokal begrenzte Härtung gegen kaputte Artefakte plus eine sichtbare Fehlermeldung im Korrektur-Dialog, kein Umbau am Verhalten oder Vertrag.

**Geänderte Dateien:**
- `api/src/squadvector_api/main.py` -- vier Backend-Guards: `math.isfinite` in `_als_zahl_oder_none` und `_lies_frames_verarbeitet` (NaN/Infinity aus JSON-Artefakten), Finit-Guard in `_track_ids_im_lauf` (kein int(None)-500 im POST), `_rechne_team_kennzahlen_neu` gibt None zurück, wenn keine korrigierte Track-ID in den Positionen liegt, plus `log.warning(exc_info=True)` in den beiden breiten except-Blöcken.
- `api/tests/test_vision_api.py` -- `test_guete_nichtfinite_werte_sind_null_ohne_500` (NaN/Infinity in guete.json → null, keine Degradation, 200).
- `web/src/app/video-analyse/[analyseId]/ergebnisansicht.tsx` -- sichtbarer Fehlertext im Team-ändern-Dialog plus `korrektur.reset()` beim Öffnen für einen neuen Track.
- `studie/implementation-artifacts/deferred-work.md` -- zwei neue Einträge (No-Op-Selbst-Korrektur, Test-Abdeckungslücken).

**Review-Befunde:**
- patch (6): 3 medium (guete-NaN-Leak in die Response, int(NaN)-500 bei der Re-Aggregation, unsichtbarer POST-Fehler im Dialog), 3 low (int(None)-500 im POST, Platzhalter-Recompute markiert null-Zahlen als korrigiert, stumm geschluckte Recompute-Fehler ohne Log).
- defer (2): No-Op-Selbst-Korrektur (aktuelles Team im Dialog nicht deaktiviert), ungetestete Zweige (gemischte aktuelle plus veraltete Korrektur, Feld-Vollständigkeit der Determinismus-Identität).
- reject (9): read-time-Recompute-Kosten (per Spec-Design), OpenAPI ohne typisierte 409/422 (etablierte Repo-Konvention über alle Endpoints), unbegrenztes cv_korrektur-Wachstum (bereits im Ledger), redundanter Index (harmloser Nit auf einer Run-Migration), Ball-Track-Degradationstag (nicht reproduzierbar, Tabelle filtert auf Spieler), idempotenter Reset, Partial-Overlay-Inkonsistenz (kommentierte Design-Grenze, pathologischer Trigger), verbreiterte core-Deps (gewähltes Design Option b), lauf-originale angriffsrichtung (kommentierte Grenze ohne Consumer).

**Verifikation:**
- `uv run --package squadvector_api pytest api/` -- 258 passed.
- `uv run --package squadvector_core pytest core/` -- 206 passed.
- `grep -rEn "import (torch|cv2|scipy|transformers|trackers)" api/src core/src` -- keine Treffer.
- `uv run --package squadvector_api python -c "import squadvector_api.main"` -- import ok.
- `cd web && npm run codegen && npm run build` -- kein Drift an openapi.json/types.gen.ts (Vertrag unverändert), Build grün.
- `grep -rEn "0\.85|2\.0" web/src/app/video-analyse` -- kein Schwellen-Literal.

**Restrisiken:**
- Die sichtbare Dialog-Fehlermeldung ist nicht automatisiert geprüft, `web/` hat weiterhin keinen Test-Runner (steht als bestehender Ledger-Eintrag). Manuell gegen `scripts/dev.sh` prüfbar.
- Die Nicht-finit-Guards decken kaputte, maschinengeschriebene Artefakte ab. Realistisch bei einer degenerierten Kalibrierung (0/0 → NaN im Reprojektionsfehler), sonst selten.
