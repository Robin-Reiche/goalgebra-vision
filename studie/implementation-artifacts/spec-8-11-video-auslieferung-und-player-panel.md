---
title: 'Story 8.11: Video-Auslieferung und Player-Panel'
type: 'feature'
created: '2026-07-30'
status: 'done'
baseline_revision: 'bc18cab24d3e06afdfdc8f9c33b09481ed618784'
final_revision: '2d21549a42de5ed16afadde5587332cf35b5bb83'
review_loop_iteration: 0
followup_review_recommended: false
warnings: [oversized]
context:
  - '{project-root}/studie/implementation-artifacts/epic-8-context.md'
  - '{project-root}/studie/implementation-artifacts/spec-8-1-video-upload-preflight.md'
  - '{project-root}/studie/implementation-artifacts/spec-8-4-cv-ergebnisansicht-mit-kennzahlen-heatmaps-und-2d-feld-replay.md'
  - '{project-root}/studie/implementation-artifacts/deferred-work.md'
  - '{project-root}/studie/planning-artifacts/sprint-change-proposal-2026-07-30.md'
---

<intent-contract>

## Intent

**Problem:** Das hochgeladene Video liegt seit Story 8.1 unter `data/cv/<analyse-id>/input/original.<endung>` und kein Endpunkt liefert es aus. Das Dashboard zeigt Zahlen über einem Video, das niemand sehen kann. Für die Machbarkeitsstudie ist genau das die Belegkette: ein Prüfer muss das Bildmaterial neben den Kennzahlen sehen, sonst steht die Aussage über die Detektionsgüte auf einer Tabelle allein. Zweitens dauert ein Voll-Lauf je Halbzeit rund 4,5 Stunden. In dieser Zeit ist die Detailseite heute ein Leerzustand mit einem Rückweg zur Liste.

**Approach:** Ein Lese-Endpunkt `GET /api/vision/analyses/{analyse_id}/video` liefert die Datei über Starlettes `FileResponse`. Der Range-Vertrag (200 mit `accept-ranges`, 206 mit `content-range`, 416 jenseits der Datei) kommt vollständig aus Starlette und wird nicht nachgebaut. Die Story ergänzt genau zwei Dinge darüber: die Auflösung des Dateipfads als geteilte Funktion in `core.vision` und eine eigene Existenzprüfung, die eine gelöschte Datei zu 404 macht statt zu 500. Im Frontend entsteht ein Video-Panel im bestehenden Panel-Stapel der Ergebnisansicht, sichtbar auch vor `tracking_fertig`, plus ein Einstieg aus der Analysenliste für laufende Läufe.

## Boundaries & Constraints

**Vorbedingung:**
- Story 8.1 (Upload-Layout, Analyse-Lebenszyklus, Löschpfad) und Story 8.4 (Detail-Route, Panel-Stapel) sind `done`. Beide sind es.

**Always:**
- Der Range-Vertrag kommt aus `starlette.responses.FileResponse` (starlette 1.3.1, verifiziert in `.venv/lib/python3.11/site-packages/starlette/responses.py`: `accept-ranges` Z. 318, Range-Parsing Z. 361 bis 379, 206 plus `content-range` Z. 402 bis 404, 416 plus `Content-Range: bytes */<size>` Z. 372). Kein eigener Range-Parser, kein eigenes Chunking, kein `StreamingResponse` mit handgerechneten Offsets.
- Der Dateipfad wird über `core_vision.analyse_dir` gebildet. Das ID-Muster ist dort der Pfad-Guard (`core/src/squadvector_core/vision.py:753`), der `analyse_id`-Parameter erreicht nie ungeprüft das Dateisystem.
- Unbekannte Analyse-ID, unbrauchbare Analyse-ID und fehlende Videodatei antworten 404 als RFC-9457 problem+json mit deutschem `detail`, nie 500 (AR-7, AR-17).
- Die Auslieferung läuft über den bestehenden `/api/*`-Rewrite auf die FastAPI. Ein Origin, kein CORS, kein zweiter Port, keine Kopie unter `web/public/` (AR-12).
- Das Video-Panel ist auch sichtbar, wenn `zustand` nicht `tracking_fertig` ist. Der heutige Früh-Ausstieg in `ergebnisansicht.tsx:757` rendert dann statt der Panels einen Leerzustand, das Video-Panel muss vor diesem Ausstieg stehen.
- `<video>` ohne `autoPlay`, mit `controls` und `preload="metadata"`. Der Player startet nie von selbst (UX-DR13, UX-DR17: nichts bewegt sich ohne Auslösung).
- Kein `content-disposition`-Header. `FileResponse` setzt ihn ausschließlich, wenn `filename=` übergeben wird (responses.py Z. 319 bis 325). Also `filename` weglassen, dann gibt es keinen Download-Header.
- Nach der Modell- beziehungsweise Routen-Änderung `npm run codegen` laufen lassen und `api/openapi.json` plus `web/src/lib/api/types.gen.ts` committen. Ohne das bricht `web/scripts/check-drift.sh` den `npm run build`.
- Alle sichtbaren Texte deutsch, nüchtern, ohne Ausrufezeichen und Emoji (UX-DR15).

**Block If:**
- Der `/api/*`-Rewrite von Next 16.2.10 reicht `Range`-Anfragen oder 206-Antworten nicht durch (Messung ist Pflicht, siehe Verification T-V3). Dann ist der Fallback in den Design Notes beschrieben und wird angewendet, nicht improvisiert.
- Die Auflösung des Dateipfads ist nicht eindeutig, weil unter `input/` mehr als eine Datei liegt. Das darf nach dem Upload-Pfad nicht vorkommen (`api/src/squadvector_api/main.py:4342` schreibt genau `original<endung>`), ein Fund wäre ein Befund und keine Rate-Entscheidung.

**Never:**
- Kein `import` von Pipeline-Code in der API und kein `cv2`, `torch`, `ffmpeg` im Request-Pfad (AD-6). Es wird nicht transkodiert, nicht remuxt und nichts thumbnailt.
- Kein Overlay, keine Boxen, keine Statusleiste, keine Frame-Zuordnung, kein `start_time`. Das ist Story 8.12 und hängt an FR-52.
- Keine 2D-Synchronisation, kein Zeitfenster-Parameter am Positionen-Endpunkt, kein Umbau von `FeldReplay`. Das ist Story 8.13.
- Kein vorgerendertes Overlay-mp4 und überhaupt keine zweite Videodatei unter `data/cv/<analyse-id>/`. Ein Artefakt unter `replay/` überlebt einen Neu-Lauf stumm falsch, weil `replay/` nicht in `_ERGEBNIS_DIRNAMES` steht (Epic-Hinweis zu 8.11 bis 8.14).
- Keine Änderung an Upload, Preflight, Tracking-Job, Artefakt-Schema, `configs/domain.yaml` oder den Qualitäts-Schwellen. Diese Story fügt einen Lesepfad hinzu, sie ändert keinen Schreibpfad.
- Kein Polling der Ergebnis-Query und keine Fortschrittsanzeige auf der Detailseite. Phase und Fortschritt leben in der Analysenliste (`analysen.tsx`), die dafür bereits das Kurz-Polling nach AD-6 fährt.
- Keine neue Dependency, weder in Python noch in `web/`. Kein Video-Player-Paket, das native `<video>`-Element reicht.
- Keine `player_id`, keine Trikotnummer, kein Name (AR-5). Das Panel zeigt Dateiname und Videozeit, sonst nichts über Personen.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Vollabruf | Zeile da, `input/original.mp4` da, kein `Range`-Header | 200, `accept-ranges: bytes`, `content-type: video/mp4`, `content-length` gleich Dateigröße, voller Inhalt, **kein** `content-disposition` | Kein Fehler |
| Bereichsabruf | `Range: bytes=0-3` bei 1024 Byte Datei | 206, `content-range: bytes 0-3/1024`, `content-length: 4`, genau die ersten vier Bytes | Kein Fehler |
| Offener Bereich | `Range: bytes=512-` | 206, `content-range: bytes 512-1023/1024` | Kein Fehler |
| Bereich jenseits der Datei | `Range: bytes=4096-5000` bei 1024 Byte Datei | 416, `content-range: bytes */1024` | 416, kein 500 |
| Unbekannte Analyse-ID | keine Nutzer-Store-Zeile | 404 `application/problem+json`, deutscher `detail` | 404 |
| Unbrauchbare Analyse-ID | `analyse_id` verletzt `ANALYSE_ID_PATTERN` (Pfad-Versuch) | 404 problem+json, kein Dateisystem-Zugriff außerhalb `data/cv/` | 404, nie 500 |
| Zeile da, Videodatei gelöscht | `input/` leer oder Verzeichnis weg | 404 problem+json, eigener deutscher Grund („Die Videodatei dieser Analyse liegt nicht mehr vor.") | 404, nie 500 |
| Nutzer-Store nicht lesbar | `app.db` gesperrt oder kaputt | 409 mit deutschem Grund, Muster `_analyse_oder_404` | 409 |
| `.mov`-Upload | `input/original.mov` | 200, `content-type: video/quicktime`; ob der Browser es abspielt, entscheidet der Browser | Kein Serverfehler, Panel zeigt die native Fehlermeldung des `<video>`-Elements plus deutschen Hinweis |
| Detailseite bei laufendem Lauf | `zustand = tracking_laeuft` | Video-Panel sichtbar und bedienbar, darunter der bestehende Status-Leerzustand mit Rückweg zur Liste | Kein Fehler |
| Detailseite bei fertigem Lauf | `zustand = tracking_fertig` | Video-Panel als erstes Panel über dem bestehenden Stapel, alle 8.4-/8.5-Panels unverändert | Kein Fehler |
| Detailseite direkt nach Upload | `zustand = preflight_laeuft` | Video-Panel sichtbar (das Video liegt seit dem Upload) | Kein Fehler |

</intent-contract>

## Code Map

- `api/src/squadvector_api/main.py` -- Andockpunkt ist `get_vision_analyse_ergebnis` (Z. 5066), die neue Route gehört daneben. `_analyse_oder_404` (Z. 4484) liefert 404 bei unbekannter ID und 409 bei unlesbarem Store. `_vision_store()` (Z. 3856), `_jobs_data_dir()`, `_vision_config()` (Z. 3418, mtime-Cache). `_PROBLEM_RESPONSES` (Z. 1046) trägt heute nur den 500er, die neue Route braucht zusätzlich 404 und den binären 200er in `responses=`. Der Upload schreibt das Video nach `verzeichnis / INPUT_DIRNAME / f"{INPUT_STEM}{endung}"` (Z. 4342), `endung` kommt aus `_endung_aus_allowlist` (Z. 3753) und ist immer eine der Allowlist-Endungen. `delete_vision_analyse` (Z. 5537) räumt Zeile zuerst und Verzeichnis danach, deshalb ist „Zeile ohne Datei" ein realer Zustand.
- `core/src/squadvector_core/vision.py` -- `analyse_dir` (Z. 753, ID-Muster ist der Pfad-Guard), `INPUT_DIRNAME` (Z. 28), `INPUT_STEM` (Z. 68), `VisionConfigError` (Z. 83), `befund_path` (Z. 763) als Vorlage für einen Pfad-Helfer. `VisionConfig.formate` kommt aus `configs/domain.yaml` `vision.upload.formate: [mp4, mov]`.
- `pipeline/src/squadvector_pipeline/vision/preflight.py:278` -- `_finde_video(verzeichnis)` nimmt die erste Datei in `input/`. Dieselbe Regel wird jetzt in `core.vision` gebraucht, weil die API keinen Pipeline-Code importieren darf (AD-6). Diese Story legt die Funktion in `core` an und **fasst `preflight.py` nicht an**, die Angleichung steht als Ledger-Eintrag (siehe Tasks).
- `api/tests/test_vision_api.py` -- `VIDEO = b"\x00\x01" * 512` (1024 Byte, Z. 32), `_upload()` (Z. 74), Fixture `kein_echter_job` (Z. 51, autouse), Fixture `kein_ffprobe_bedarf` (Z. 64), `_analysen` (Z. 81), `_cv_verzeichnisse` (Z. 89). `conftest.py` liefert `isolated_data_dir`. `test_upload_legt_layout_zeile_und_job_an` (Z. 245) belegt, dass nach `_upload()` genau `input/original.mp4` mit `VIDEO`-Inhalt existiert.
- `web/src/app/video-analyse/[analyseId]/ergebnisansicht.tsx` -- `Ergebnisansicht` (Z. 661), `Panel` (Z. 631, Rahmen mit `<h2>`), `kopf` (Z. 684), Früh-Ausstieg `query.isPending` (Z. 692), `query.isError` (Z. 701) und der entscheidende `daten.zustand !== "tracking_fertig"` (Z. 757), Panel-Stapel (Z. 782 bis 859), `ErgebnisSkeleton` (Z. 648), `NICHT_FERTIG_TITEL` (Z. 57).
- `web/src/app/video-analyse/analysen.tsx` -- `AnalyseZeile` (Z. 189), Link „Ergebnisse öffnen" ausschließlich bei `tracking_fertig` (Z. 249 bis 256), `trackingLaeuft` (Z. 206), `buttonVariants`-Muster für Links.
- `web/src/lib/api/use-vision.ts` -- `useVisionErgebnis` (Z. 77), `VISION_QUERY_KEY` (Z. 49), `fetchApi` (`use-data.ts` Z. 31). Für das Video ist **kein** Hook nötig, das `<video src>` lädt der Browser selbst.
- `web/next.config.ts` -- Rewrite `/api/:path*` auf `SQUADVECTOR_API_BASE` (Default `http://localhost:8000`), kein `proxyClientMaxBodySize`. `web/src/app/api/vision/upload/route.ts` ist der dokumentierte Präzedenzfall dafür, dass ein Next-Route-Handler den Rewrite für genau einen Pfad ersetzen darf, samt Begründung und Messwerten.
- `web/scripts/{codegen.sh,check-drift.sh}` -- `npm run codegen` regeneriert Schema plus Typen, `npm run build` bricht bei Drift.
- `web/AGENTS.md` -- „This is NOT the Next.js you know". Vor jeder Next-Änderung den passenden Guide unter `web/node_modules/next/dist/docs/` lesen.

## Tasks & Acceptance

**Execution:**

- [x] `core/src/squadvector_core/vision.py` -- Funktion `input_video_path(data_dir: Path, analyse_id: str) -> Path | None` neben `befund_path` (Z. 763) anlegen: über `analyse_dir` das Verzeichnis bilden (der ID-Guard wirft dabei `VisionConfigError`), dann die erste reguläre Datei in `input/` in sortierter Reihenfolge zurückgeben, sonst `None`. Genau dieselbe Regel wie `preflight._finde_video`, aber im geteilten Kontrakt statt im Pipeline-Modul, weil die API kein Pipeline-Modul importieren darf (AD-6). Rationale: die Endung liegt nirgends als Feld vor, `container_format` im Nutzer-Store ist der ffprobe-`format_name` (`mov,mp4,m4a,3gp,3g2,mj2`) und keine Datei-Endung. Kein Ableiten aus `dateiname`: der ist angreiferkontrolliert und wurde beim Upload bewusst verworfen (Story 8.1, E-6).
- [x] `core/tests/test_vision.py` -- Tests für `input_video_path`: (1) Datei da, Pfad kommt zurück; (2) `input/` leer, `None`; (3) Verzeichnis fehlt ganz, `None`; (4) unbrauchbare `analyse_id`, `VisionConfigError`.
- [x] `api/src/squadvector_api/main.py` -- Route `GET /api/vision/analyses/{analyse_id}/video` mit Handler `get_vision_analyse_video` direkt hinter `get_vision_analyse_ergebnis` (Z. 5066). Ablauf: `_vision_store()` öffnen, `_analyse_oder_404` (404 bei unbekannter ID, 409 bei kaputtem Store), Store im `finally` schließen, danach `core_vision.input_video_path(data_dir, analyse_id)` in `try/except core_vision.VisionConfigError` (Ausnahme wird 404). Ist der Rückgabewert `None` oder die Datei kein `is_file()`, dann 404 mit eigenem deutschen `detail`. Sonst `FileResponse(pfad, media_type=<aus der Endung>)` ohne `filename=`. Dekorator: `response_class=FileResponse`, kein `response_model`, `responses=` um 404 (problem+json) und den 200er mit `content={"video/mp4": {"schema": {"type": "string", "format": "binary"}}}` ergänzen. Rationale: Starlette liefert Range, `accept-ranges`, 206 und 416 vollständig; alles, was diese Story zusätzlich braucht, ist die Existenzprüfung und der Pfad-Guard.
- [x] `api/src/squadvector_api/main.py` -- kleine Abbildung Endung nach MIME direkt beim Handler, ohne `mimetypes`-Rateweg: `.mp4` nach `video/mp4`, `.mov` nach `video/quicktime`, alles andere nach `application/octet-stream`. Rationale: die Allowlist steht in `configs/domain.yaml` (`vision.upload.formate: [mp4, mov]`), eine explizite Abbildung ist testbar und hängt nicht an der `mime.types` des Betriebssystems. `mimetypes.guess_type` liefert in diesem venv zwar dieselben zwei Werte (geprüft), das ist aber keine Zusage der Umgebung.
- [x] `api/openapi.json` und `web/src/lib/api/types.gen.ts` -- `npm run codegen` in `web/` laufen lassen und beide generierten Dateien committen. Ohne diesen Schritt bricht der Drift-Check in `npm run build`. Erwarteter Diff: der 200er mit dem `video/mp4`-Binärschema, der 404er, **und** ein automatisch erzeugter `422 HTTPValidationError`, den FastAPI wegen des Pfadparameters anhängt. Der 422er ist kein Fehler im Dekorator und wird nicht wegkonfiguriert.
- [x] `api/tests/test_vision_api.py` -- neuer Abschnitt am Ende, Muster der bestehenden Vision-Tests (`isolated_data_dir`, `kein_ffprobe_bedarf`, `_upload()`). Fälle: (1) Vollabruf 200, `accept-ranges: bytes`, `content-type: video/mp4`, Body gleich `VIDEO`, `content-disposition` **nicht** in den Headern; (2) `Range: bytes=0-3` gibt 206, `content-range: bytes 0-3/1024`, vier Bytes; (3) `Range: bytes=512-` gibt 206 und `content-range: bytes 512-1023/1024`; (4) `Range: bytes=4096-5000` gibt 416 mit `content-range: bytes */1024`; (5) unbekannte Analyse-ID gibt 404 problem+json; (6) Analyse-ID mit Pfadanteil (`../`, absoluter Pfad) gibt 404 und liest nichts außerhalb von `data/cv/`; (7) Zeile bleibt, Datei unter `input/` gelöscht, gibt 404 mit dem eigenen deutschen Grund und keinen 500er; (8) Analyse mit `input/original.mov` gibt 200 mit `content-type: video/quicktime`, das ist der einzige Nachweis für den zweiten Zweig der MIME-Abbildung; (9) eine Datei mit Endung außerhalb der Allowlist unter `input/` gibt 200 mit `application/octet-stream`. Deckt die I/O-Matrix ab. Zwei Fallen: kein `raise_for_status()` auf die 416-Antwort (httpx wirft dort `HTTPStatusError`, gemessen), und `TestClient` läuft mit `raise_server_exceptions=True`, ein ungewollter 500er käme also als Exception statt als Response an.
- [x] `web/src/app/video-analyse/[analyseId]/ergebnisansicht.tsx` -- Komponente `VideoPanel({ analyseId })` ergänzen und im `Panel`-Rahmen mit dem Titel „Video" rendern. Inhalt: `<video controls preload="metadata" src={`/api/vision/analyses/${encodeURIComponent(analyseId)}/video`} className="w-full max-w-[48rem] rounded-lg">` mit deutschem Fallback-Text im Element für Browser ohne `<video>`-Unterstützung, kein `autoPlay`, kein `loop`, kein `muted`. Darunter eine Zeile `text-meta text-text-muted` mit dem Hinweis, dass die Wiedergabe das hochgeladene Original zeigt und keine Analyse-Überlagerung trägt. Rationale: die Rohdatei ist der Beleg, das Overlay kommt mit Story 8.12.
- [x] `web/src/app/video-analyse/[analyseId]/ergebnisansicht.tsx` -- den Früh-Ausstieg bei `daten.zustand !== "tracking_fertig"` (Z. 757) so umbauen, dass **zuerst** das Video-Panel und **danach** der bestehende `EmptyState` mit `NICHT_FERTIG_TITEL` gerendert wird, im selben `flex flex-col gap-s5`-Stapel wie der fertige Fall. Der Text des Leerzustands und der Rückweg zur Liste bleiben unverändert. Im fertigen Fall steht das Video-Panel als erstes Panel über `GuetePanel`. Rationale: AC-3 verlangt das Panel während des Laufs, und ohne diesen Umbau schluckt der Ausstieg es.
- [x] `web/src/app/video-analyse/analysen.tsx` -- den Einstieg in die Detailseite auf `tracking_laeuft` ausweiten (Z. 249): bei `tracking_fertig` bleibt die Beschriftung „Ergebnisse öffnen", bei `tracking_laeuft` heißt derselbe Link „Video ansehen". Zwei Beschriftungen, ein Ziel. Rationale: ohne Einstieg wäre das Panel während des Laufs nur per Direkt-URL erreichbar, und AC-3 verlangt „sichtbar und bedienbar". Kein Link in den übrigen Zuständen, das ist bewusst außerhalb des AC.
- [x] `studie/implementation-artifacts/deferred-work.md` -- Eintrag ergänzen: `preflight._finde_video` (Z. 278) und `core.vision.input_video_path` tragen dieselbe Regel zweimal. Fällig, sobald `preflight.py` aus einem anderen Grund angefasst wird, dann delegiert `_finde_video` an `core.vision`. Bewusst nicht in dieser Story, weil ein Edit an `preflight.py` den Job-Pfad berührt, den diese Story sonst nicht anfasst.

**Acceptance Criteria:**

- Given eine bestehende Analyse mit hochgeladenem Video, when das Video über `GET /api/vision/analyses/{analyse_id}/video` abgerufen wird, then antwortet ein Vollabruf 200 mit `accept-ranges`, ein Bereichsabruf 206 mit `content-range` und ein Bereich jenseits der Datei 416.
- Given dieselbe Analyse, when die Antwort geprüft wird, then läuft die Auslieferung über `/api/*` und nie über einen zweiten Origin oder `/public`, und die Antwort trägt keinen `content-disposition`-Header (AR-12).
- Given eine unbekannte Analyse-ID, eine Analyse-ID mit Pfadanteil oder eine gelöschte Videodatei bei bestehender Nutzer-Store-Zeile, when der Endpunkt aufgerufen wird, then antwortet er 404 als problem+json mit deutschem Grund und nie 500 (AR-7).
- Given eine Analyse, deren Tracking-Lauf noch läuft, when die Ergebnisansicht geöffnet wird, then ist das Video-Panel sichtbar und bedienbar, und der bestehende Status-Leerzustand steht unverändert darunter.
- Given dieselbe laufende Analyse, when die Analysenliste geöffnet wird, then führt ein tastaturfokussierbarer Link „Video ansehen" auf die Detailseite.
- Given das Video-Panel in jedem Zustand, when die Seite geladen ist, then startet das Video nie von selbst und bietet keinen Download an.
- Given eine Analyse, deren Video als `.mov` vorliegt, when das Video abgerufen wird, then antwortet der Endpunkt 200 mit `content-type: video/quicktime` und meldet keinen Serverfehler.
- Given eine abgeschlossene Analyse, when die Ergebnisansicht geöffnet wird, then rendern Güte-Panel, Track-Fragmente, Ballbesitz, Heatmaps und 2D-Feld-Replay unverändert wie vor dieser Story, mit dem Video-Panel als zusätzlichem ersten Panel.

## Design Notes

**Starlette trägt den ganzen Range-Vertrag.** Die drei geforderten Antworten sind nicht drei Aufgaben, sondern eine Zeile. `FileResponse.__init__` setzt `accept-ranges: bytes` (responses.py Z. 318), `_handle_single_range` schickt 206 mit `content-range: bytes {start}-{end-1}/{size}` (Z. 402 bis 404), und ein Start jenseits der Datei landet über `RangeNotSatisfiable` bei 416 mit `Content-Range: bytes */{size}` (Z. 372 bis 374). Die 416-Antwort ist ein `PlainTextResponse` und kein problem+json, ebenso der 400er, den ein syntaktisch kaputter Range-Header auslöst (`MalformedRangeHeader`, responses.py Z. 369 bis 370). Beides ist hingenommen: das AC nennt den Status, und die Antwort kommt aus dem Framework und nicht aus einem eigenen Fehlerpfad. Die problem+json-Zusage aus AR-17 gilt den Fehlern, die dieser Handler selbst erzeugt, also den drei 404ern und dem 409er.

**Der Download-Header entsteht nur durch `filename=`.** `FileResponse` setzt `content-disposition` ausschließlich, wenn `filename` übergeben wird (Z. 319 bis 325). Das AC „lädt nicht als Download herunter" ist damit eine Weglassung und keine Gegenmaßnahme. `controlsList="nodownload"` am `<video>` ist ein reiner Browser-Hinweis ohne Zusage und darf die serverseitige Wahrheit nicht ersetzen. Wer es zusätzlich setzen will, tut das als Kosmetik, nicht als Erfüllung des AC.

**Warum die Endung gesucht und nicht abgeleitet wird.** Der Nutzer-Store trägt `dateiname` (roh, angreiferkontrolliert) und `container_format` (der ffprobe-`format_name`, für ein mp4 also `mov,mp4,m4a,3gp,3g2,mj2`). Keins von beiden ist die Endung auf der Platte. Die Endung entstand beim Upload aus `_endung_aus_allowlist` und lebt seitdem nur im Dateinamen. Ein zweites Ableiten aus `dateiname` würde brechen, sobald die Allowlist in `configs/domain.yaml` sich ändert, denn dann wirft der Helfer 422 für eine Datei, die längst korrekt auf der Platte liegt. Die Suche im Verzeichnis ist die einzige Auflösung, die den Zustand liest statt ihn zu rekonstruieren.

**Die Existenzprüfung ist der eigentliche Story-Anteil.** `delete_vision_analyse` löscht Zeile zuerst und Verzeichnis danach (Z. 5537 bis 5571), und ein fehlgeschlagenes Aufräumen ist dort ausdrücklich kein Fehlschlag der Aktion. Der umgekehrte Zustand, Zeile ohne Datei, entsteht genauso: bei einem abgebrochenen Aufräumen, bei manuellem Eingriff in `DATA_DIR` oder bei einem Plattenfehler. AR-7 verlangt für genau diesen Fall eine ehrliche Antwort. Für einen binären Endpunkt gibt es keine typisierte Absenz, weil es kein JSON-Panel gibt, das eine tragen könnte. Die im Epic-Text stehende Formulierung „404 mit typisierter Absenz" ist damit als 404 problem+json mit deutschem Grund umgesetzt, im Muster von `_analyse_oder_404`. Das ist dieselbe Auflösung, die AR-11 für unbekannte IDs vorschreibt.

**Der Rewrite ist das einzige echte Risiko.** Der Browser spricht Port 3000, die Datei liegt hinter Port 8000. Ob Next 16.2.10 den `Range`-Header hinschickt und die 206-Antwort samt `content-range` unverändert zurückgibt, ist in `web/node_modules/next/dist/docs/` nicht dokumentiert (geprüft, kein Treffer auf `accept-ranges` oder `range request`). Es muss gemessen werden, und zwar gegen beide Ports. Fällt die Messung negativ aus, ist der Fallback ein Next-Route-Handler unter `web/src/app/api/vision/analyses/[analyseId]/video/route.ts`, der die Anfrage samt `Range`-Header per `node:http` an die FastAPI weiterreicht und Status, `content-range`, `content-length`, `content-type` und `accept-ranges` unverändert durchreicht. Der Präzedenzfall samt Begründung und Messwerten steht in `web/src/app/api/vision/upload/route.ts`: ein Route Handler gewinnt gegen den Rewrite, er übernimmt aber den ganzen Pfad. Bei einem Blattpfad wie `/video` ist das folgenlos, die Geschwister `/ergebnis` und `/korrektur` bleiben auf dem Rewrite. AD-8 bleibt gewahrt, der Browser spricht weiterhin genau einen Origin. Ohne negative Messung wird der Handler **nicht** gebaut.

**`.mov` bleibt eine ehrliche Grenze.** Die Allowlist erlaubt `mp4` und `mov`. Ein QuickTime-Container mit einem Codec, den der Browser nicht kennt, spielt nicht ab. Das ist kein Serverfehler und wird auch nicht zu einem gemacht: die API liefert 200 mit `video/quicktime`, das `<video>`-Element meldet den Fehler selbst, und der Hinweistext unter dem Player nennt in einem deutschen Satz, dass die Wiedergabe vom Browser abhängt. Transkodieren wäre der falsche Weg (kein ffmpeg im Serving-Pfad, AD-6) und für eine Machbarkeitsstudie auf eigenem Material auch nicht nötig: alle 20 gemessenen Dateien sind mp4.

**Kein Hook für das Video.** Der Player lädt über das `src`-Attribut, nicht über TanStack Query. AR-12 verlangt, dass **Daten** über Query-Hooks gegen generierte Typen fließen. Ein Medienstrom ist keine Datenressource in diesem Sinn, ein `useQuery` darüber würde die Datei in den Query-Cache ziehen und den Range-Vertrag genau umgehen, den das AC verlangt. Dasselbe Muster wie die Spielerfotos, die als Browser-`img` laden und nicht durch einen Hook.

**Warum das Panel über dem Güte-Panel steht.** Die Panel-Reihenfolge der Ergebnisansicht geht heute von der Vertrauensfrage zu den Zahlen. Das Video ist die Ebene darunter: es zeigt, worüber überhaupt geredet wird. Deshalb steht es an erster Stelle und nicht zwischen Heatmaps und Replay.

## Verification

**Commands:**
- `uv run --package squadvector_api pytest api/` -- erwartet: alle Tests grün, die neun neuen Video-Tests inklusive. Baseline vor dieser Story: 267 passed (gemessen am 2026-07-30).
- `uv run --package squadvector_core pytest core/` -- erwartet: alle Tests grün, die vier neuen `input_video_path`-Tests inklusive. Baseline vor dieser Story: 253 passed (gemessen am 2026-07-30).
- `cd web && npm run codegen` -- erwartet: `api/openapi.json` und `web/src/lib/api/types.gen.ts` neu erzeugt und committet.
- `cd web && npm run build` -- erwartet: Drift-Check ohne Befund, Build Exit 0.
- `grep -rEn "import (torch|cv2|scipy|transformers|trackers)" api/src core/src` -- erwartet: keine Treffer (AD-6).
- `grep -rEn "^\s*(from|import) squadvector_pipeline" api/src core/src` -- erwartet: keine Treffer (AD-6). Bewusst auf Importe verengt: ein unverengtes `grep -rn "squadvector_pipeline"` trifft die drei Subprozess-Kommandolisten in `main.py` (Z. 3098, 4132, 4277), die AR-10 ausdrücklich vorschreibt.
- `grep -rn "autoPlay\|autoplay" web/src/app/video-analyse` -- erwartet: keine Treffer.

**T-V3, Pflicht-Messung des Rewrite-Pfads.** Bei laufendem `scripts/dev.sh` und einer bestehenden Analyse-ID, beide Ports vergleichen. **Kein `curl -I`:** das schickt HEAD, und FastAPI trägt für eine `@app.get`-Route kein HEAD nach (routing.py Z. 1025 bis 1027, anders als Starlette). Gemessen an der laufenden App antwortet HEAD auf einen bestehenden Vision-Endpunkt mit `405` und `allow: GET`. Deshalb GET mit verworfenem Body und ausgegebenen Headern:
- `curl -s -o /dev/null -D - http://localhost:8000/api/vision/analyses/<id>/video` -- erwartet: `200`, `accept-ranges: bytes`, kein `content-disposition`.
- `curl -s -o /dev/null -D - -H "Range: bytes=0-3" http://localhost:8000/api/vision/analyses/<id>/video` -- erwartet: `206`, `content-range: bytes 0-3/<size>`.
- Dieselben zwei Aufrufe gegen `http://localhost:3000/...` -- erwartet: identische Statuscodes und identischer `content-range`. Weicht Port 3000 ab, greift der Route-Handler-Fallback aus den Design Notes, und das Messergebnis wird im Debug Log dieser Story festgehalten.
- `curl -s -o /dev/null -D - -H "Range: bytes=99999999999-" http://localhost:3000/api/vision/analyses/<id>/video` -- erwartet: `416`.

**Manual checks (kein Web-Test-Runner, deferred seit Story 1.2):**
- Detailseite einer Analyse im Zustand `tracking_laeuft` öffnen: das Video-Panel ist da, spielt nicht von selbst, lässt sich starten, pausieren und in der Zeitachse springen; darunter steht unverändert „Voll-Lauf läuft" mit dem Rückweg zur Liste.
- In der Analysenliste bei einem laufenden Lauf: der Link „Video ansehen" ist per Tab erreichbar und trägt einen sichtbaren Fokus-Ring.
- Detailseite einer fertigen Analyse: Video-Panel oben, darunter Güte, Track-Fragmente, Ballbesitz, Heatmaps und Replay unverändert.
- Im Netzwerk-Tab prüfen, dass das Springen in der Zeitachse 206-Antworten erzeugt und nicht die volle Datei erneut lädt.
- Rechtsklick auf den Player: der Browser bietet „Video speichern unter" an. Das ist Browser-Verhalten und kein `content-disposition`. Der Header-Check aus T-V3 ist die Zusage, nicht das Kontextmenü.

## Spec Change Log

- 2026-07-30: Story angelegt aus Epic 8 (epics.md Z. 2494 bis 2516) und FR-51. Entscheidung und Belege in `planning-artifacts/sprint-change-proposal-2026-07-30.md`.
- 2026-07-30: Der Epic-AC schreibt wörtlich „404 mit typisierter Absenz und nie 500 (AR-7)". Ein binärer Endpunkt kann keine typisierte Absenz tragen, es gibt keine JSON-Hülle dafür (die Absenz lebt in `_ergebnis_data`, main.py Z. 5002 bis 5030, als `Absence` in Slots). Umgesetzt als 404 problem+json mit deutschem Grund, im Muster von `_analyse_oder_404`. Das ist dieselbe Auflösung, die AR-11 für unbekannte IDs vorschreibt. KEEP: diese Umdeutung nicht rückgängig machen, ein Review, das Epic gegen Spec hält, findet die Begründung hier.

## Review Triage Log

### 2026-08-01 — Review pass

- intent_gap: 0
- bad_spec: 0
- patch: 3: (high 0, medium 3, low 0)
- defer: 4: (high 0, medium 2, low 2)
- reject: 4: (high 0, medium 0, low 4)
- addressed_findings:
  - `[medium]` `[patch]` `api/src/squadvector_api/main.py` -- ein nicht lesbares `input/` liess `Path.iterdir` mit `PermissionError` durchlaufen, die Antwort war 500 statt 404 (selbst nachgemessen, `chmod 0o111`). Behoben: `except OSError` am Aufruf von `input_video_path`, Abbildung auf denselben 404 wie die fehlende Datei. Der Guard sitzt in der API und nicht in `core.vision`, damit der geteilte Helfer weiter wirft und der Preflight-Job seinen eigenen Fehlerpfad behaelt. Test: `test_video_bei_nicht_lesbarem_eingang_ist_404_und_kein_500er`.
  - `[medium]` `[patch]` `api/src/squadvector_api/main.py` -- `pfad.is_file()` belegt Existenz, nicht Lesbarkeit. Bei `chmod 000` gelingt `os.stat` (selbst nachgemessen), `FileResponse` sendet die 200-Header samt `content-length` und bricht erst beim Oeffnen ab: ein leerer Body unter 200 statt einer ehrlichen Antwort. Behoben: die Existenzpruefung ist jetzt ein echtes `pfad.open("rb")` in `try/except OSError`, das deckt fehlende Datei, fehlendes Leserecht und Nicht-Datei in einem Guard. Test: `test_video_ohne_leserecht_ist_404_und_kein_halber_200er`.
  - `[medium]` `[patch]` `web/src/app/video-analyse/[analyseId]/ergebnisansicht.tsx` -- der Fallback-Text im `<video>` greift nur bei Browsern ohne `<video>`-Unterstuetzung, nicht bei einem Ladefehler. Ein 404 (Datei geloescht) oder ein nicht abspielbarer Container blieb ein leerer Rahmen ohne Grund, also die stumme Leerflaeche, die UX-DR14 ausschliesst. Behoben: `onError` setzt einen Fehlerzustand, das Panel rendert dann den projektueblichen `EmptyState` mit deutschem Grund. Nicht im Browser nachgeprueft, es gibt keinen Web-Test-Runner (seit Story 1.2 deferred).

## Auto Run Result

Status: done

**Was gebaut wurde.** Das hochgeladene Video ist jetzt abrufbar und steht als erstes Panel neben den Kennzahlen. Serverseitig liefert `GET /api/vision/analyses/{analyse_id}/video` die Rohdatei über Starlettes `FileResponse`, der ganze Range-Vertrag (200 mit `accept-ranges`, 206 mit `content-range`, 416 jenseits der Datei) kommt aus dem Framework und ist nicht nachgebaut. Eigener Anteil sind der Pfad-Guard über `core_vision.analyse_dir`, die Existenz- und Lesbarkeitsprüfung und die MIME-Abbildung. Frontendseitig zeigt die Ergebnisansicht ein Video-Panel, auch während ein Voll-Lauf läuft, und die Analysenliste führt bei `tracking_laeuft` mit „Video ansehen" auf dieselbe Detailseite.

**Geänderte Dateien.**

- [`core/src/squadvector_core/vision.py`](../../core/src/squadvector_core/vision.py) -- neue Funktion `input_video_path`, löst die hochgeladene Datei unter `input/` auf (erste reguläre Datei sortiert, `None` bei leerem oder fehlendem Verzeichnis, `VisionConfigError` über den ID-Guard).
- [`core/tests/test_vision.py`](../../core/tests/test_vision.py) -- vier Tests für die vier Zweige der Auflösung.
- [`api/src/squadvector_api/main.py`](../../api/src/squadvector_api/main.py) -- Route `get_vision_analyse_video` samt `_VIDEO_MIME_TYPES`, `_VIDEO_FEHLT_DETAIL` und `_VIDEO_RESPONSES`, `FileResponse` importiert. Kein `filename=`, also kein `content-disposition`.
- [`api/tests/test_vision_api.py`](../../api/tests/test_vision_api.py) -- 12 neue Testfunktionen (16 Instanzen mit Parametrisierung) über Range-Vertrag, alle 404-Pfade, MIME-Abbildung und die beiden Rechte-Fälle aus dem Review.
- [`api/openapi.json`](../../api/openapi.json), [`web/src/lib/api/types.gen.ts`](../../web/src/lib/api/types.gen.ts) -- über `npm run codegen` regeneriert: 200 mit `video/mp4`-Binärschema, 404 problem+json, der von FastAPI angehängte 422er und der 500er.
- [`web/src/app/video-analyse/[analyseId]/ergebnisansicht.tsx`](../../web/src/app/video-analyse/[analyseId]/ergebnisansicht.tsx) -- Komponente `VideoPanel` mit `onError`-Fehlerzustand, gerendert vor dem Leerzustand im nicht fertigen Fall und vor `GuetePanel` im fertigen Fall.
- [`web/src/app/video-analyse/analysen.tsx`](../../web/src/app/video-analyse/analysen.tsx) -- der Link auf die Detailseite erscheint jetzt auch bei `tracking_laeuft`, dort mit der Beschriftung „Video ansehen".
- [`studie/implementation-artifacts/deferred-work.md`](deferred-work.md) -- fünf Einträge: die Doppelung `preflight._finde_video` gegen `core.vision.input_video_path` plus die vier zurückgestellten Review-Befunde.

**Review-Befunde.** Drei Patches angewendet (alle `medium`, siehe Review Triage Log): 404 statt 500 bei nicht lesbarem `input/`, 404 statt eines halben 200ers bei nicht lesbarer Videodatei, und ein sichtbarer Fehlerzustand im Player statt einer stummen Leerfläche. Vier Befunde zurückgestellt und im Ledger belegt: das Restfenster zwischen Prüfung und Auslieferung, eine Fremddatei unter `input/`, das fehlende Panel in den Query-Früh-Ausstiegen und die Verengung des 200ers im Schema. Vier Befunde verworfen: der Symlink-Ausbruch (setzt Schreibzugriff auf `DATA_DIR` voraus, der ID-Guard deckt den Parameter), fehlendes Polling auf der Detailseite (die Story verbietet es ausdrücklich), der nicht deklarierte 409er (projektweite Konvention, `_PROBLEM_RESPONSES` trägt überall nur den 500er) und „T-V3 unbelegt" (die Messung ist in diesem Lauf gelaufen, siehe unten).

**Kein Folge-Review empfohlen.** Die drei Patches sitzen in genau einem Handler und einer Komponente, sind fachlich eng umrissen und durch zwei neue Tests plus grüne Suites abgedeckt. Für den Frontend-Patch ist ein Blick im Browser wertvoller als ein weiterer Lese-Review.

**Verification (alles in diesem Lauf ausgeführt).**

- `uv run --package squadvector_core pytest core/` -- 257 passed (Baseline 253).
- `uv run --package squadvector_api pytest api/` -- 281 passed (Baseline 267).
- `cd web && npm run codegen` -- Exit 0, beide generierten Dateien im Diff.
- `cd web && npm run build` -- „Drift-Check ok", Exit 0.
- `grep -rEn "import (torch|cv2|scipy|transformers|trackers)" api/src core/src` -- keine Treffer.
- `grep -rEn "^\s*(from|import) squadvector_pipeline" api/src core/src` -- keine Treffer.
- `grep -rn "autoPlay\|autoplay" web/src/app/video-analyse` -- keine Treffer.
- Kein Python-Lint gelaufen: im Repo ist keins konfiguriert (kein ruff, kein mypy, kein `lint`-Script in `web/package.json`). Bekannter offener Punkt aus Story 1.1, kein neuer Befund.

**T-V3, Pflicht-Messung des Rewrite-Pfads: bestanden, Block-If nicht eingetreten.** Gemessen bei laufendem `scripts/dev.sh` gegen die echte Analyse `20260725T164213Z_d6683c` (`input/original.mp4`, 37.282.452 Byte). Der API-Port dieses Repos ist 8001 und nicht 8000: `.env` setzt `SQUADVECTOR_API_PORT=8001`, weil auf 8000 der Docker-Container `transfermarkt-api` läuft. Die Kommandos der Verification-Sektion nennen 8000, das ist dort zu korrigieren, sobald die Datei wieder angefasst wird.

| Aufruf | Port 8001 (FastAPI) | Port 3000 (Next-Rewrite) |
|---|---|---|
| Vollabruf | 200, `accept-ranges: bytes`, `content-type: video/mp4`, `content-length: 37282452`, kein `content-disposition` | identisch |
| `Range: bytes=0-3` | 206, `content-range: bytes 0-3/37282452`, `content-length: 4` | identisch |
| `Range: bytes=99999999999-` | 416, `content-range: bytes */37282452` | identisch |
| unbekannte Analyse-ID | (nicht gemessen) | 404, `application/problem+json`, `detail: "Unbekannte Analyse '20260719T221530Z_ffffff'."` |

Der Rewrite reicht `Range` und 206 unverändert durch. Der Route-Handler-Fallback aus den Design Notes wurde deshalb **nicht** gebaut, wie die Story es ohne negative Messung vorschreibt.

**Residuale Risiken.**

- Die fünf Manual Checks der Story sind nicht gelaufen: das Video-Panel im Zustand `tracking_laeuft` bedienen, der Fokus-Ring des Links „Video ansehen", die 206-Antworten beim Springen im Netzwerk-Tab, das Kontextmenü des Players und der neue `onError`-Fehlerzustand. Es gibt keinen Web-Test-Runner (seit Story 1.2 deferred), und die einzige vorhandene Analyse steht auf `tracking_fertig`, der Zustand `tracking_laeuft` liesse sich ohne einen 4,5-Stunden-Lauf nicht echt herstellen. Der neue Fehlerzustand im Player ist damit nur gelesen, nicht gesehen.
- Das Restfenster zwischen Prüfung und Auslieferung (Löschen während eines laufenden Range-Requests) bleibt offen und ist im Ledger belegt. Es lässt sich innerhalb der Grenzen dieser Story nicht schliessen.
- `.mov` bleibt eine ehrliche Grenze: die API liefert 200 mit `video/quicktime`, ob der Browser den Codec kennt, entscheidet er selbst. Das Panel zeigt jetzt in beiden Fällen einen deutschen Grund.
