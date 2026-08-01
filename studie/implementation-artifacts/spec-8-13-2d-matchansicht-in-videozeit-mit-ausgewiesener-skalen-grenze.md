---
title: 'Story 8.13: 2D-Matchansicht in Videozeit mit ausgewiesener Skalen-Grenze'
type: 'feature'
created: '2026-08-01'
status: 'done'
baseline_revision: 'a098f6777356863f2325af105e1a7333e0bae303'
final_revision: '1b6723e885e25a48ce4d5080d0ab708be7c64122'
review_loop_iteration: 0
followup_review_recommended: false
warnings: [oversized]
context:
  - '{project-root}/studie/implementation-artifacts/epic-8-context.md'
  - '{project-root}/studie/implementation-artifacts/spec-8-12-overlay-ueber-dem-video-mit-luecken-ueberbrueckung.md'
  - '{project-root}/studie/implementation-artifacts/befunde-kalibrierung-out-of-sample-2026-07-28.md'
  - '{project-root}/studie/implementation-artifacts/deferred-work.md'
  - '{project-root}/studie/planning-artifacts/sprint-change-proposal-2026-07-30.md'
---

<intent-contract>

## Intent

**Problem:** Das 2D-Feld-Replay aus Story 8.4 läuft mit einer eigenen konstanten Rate (`BASIS_FPS = 8`, `feld-replay.tsx:83`) und hat keinerlei Bezug zum Video, das seit Story 8.11 daneben läuft. Seine Datenquelle ist der ungefensterte Positionen-Slot des Ergebnis-Endpunkts (`_lies_positionen`, `main.py:4859`, kein Limit): der gemessene Lauf trägt 5.471 Zeilen über 374 Frames (nachgemessen), hochgerechnet auf eine Halbzeit rund 985.000 Zeilen, rund 143 MB und rund 8,8 s Server-Zeit je Aufruf. Und die Ansicht zeigt eine gestauchte Projektion unkommentiert: die Streifen dieser Kalibrierung sind alle drei auf die globale Homographie zurückgefallen (`calibration/kalibrierung.json`, `segmente[].quelle == "global"`, an der realen Analyse nachgesehen), gemessen staucht sie längs um Faktor 1,531 und quer um 2,879.

**Approach:** Ein Lese-Endpunkt `GET /api/vision/analyses/{analyse_id}/positionen?von_frame=` liefert ein festes Frame-Fenster aus `calibration/positionen.parquet` — dieselbe Fenstergröße, dieselbe Ball-Filterung, dieselbe Team-Korrektur und dieselbe Lücken-Überbrückung wie der Overlay-Endpunkt aus Story 8.12, dazu `fps` und `start_time_s` als Zeitanker und einen Hinweis zur Herkunft der Projektion. Im Frontend wandert das `<video>`-Element eine Ebene höher, `FeldReplay` verliert seinen eigenen Zeitgeber samt Transport und folgt dem Frame-Zeiger des Players. Der ungefensterte Slot im Ergebnis-Endpunkt bleibt für die Heatmaps, bekommt aber eine begründete Auslieferungsgrenze mit ehrlicher Verweigerung statt einer 143-MB-Antwort.

## Boundaries & Constraints

**Vorbedingung:**
- Story 8.11 (Video-Endpunkt, `VideoPanel`) und Story 8.12 (Overlay-Endpunkt, `useVideoFrame`, `_ueberbruecke_luecken`, `_filtere_ball`, `_anwendbare_korrekturen`, `_lies_lauf_fps`, `_ffprobe_video_geometrie`) sind `done`. Beide sind es.

**Always:**
- Die Positionen kommen aus `calibration/positionen.parquet` (`_POSITIONEN_SPALTEN`, `main.py:4611`), also im kanonischen Pitch-Frame in Metern. Es wird nichts nachprojiziert, nichts kalibriert und nichts umgerechnet.
- Ball-Filterung, Team-Korrektur, Fensterrechnung und Lücken-Überbrückung laufen durch **dieselben** Funktionen wie der Overlay-Endpunkt (`_filtere_ball`, `_anwendbare_korrekturen`, `_ueberbruecke_luecken`), nie durch eine zweite Kopie (FR-42, FR-43, AR-13).
- Die Fenstergröße ist `vision.overlay.fenster_s`. Beide Ansichten zeigen denselben Moment und müssen deshalb auf denselben Fenstergrenzen einrasten; zwei Zahlen, die gleich sein müssen, wären eine zweite Quelle derselben Zahl (AR-13).
- Überbrückt wird ausschließlich innerhalb eines Fragments, ausschließlich durch Halten der letzten gemessenen Position, ausschließlich für Spieler-Zeilen. Eine überbrückte Markierung trägt `ueberbrueckt: true`, ist sichtbar von einer gemessenen unterschieden und wird in der Statuszeile getrennt gezählt (AR-11).
- Die Umrechnung Videozeit → Frame ist `round((mediaTime - start_time_s) * fps)` und lebt genau einmal, in `useVideoFrame` (`video-overlay.tsx:55`).
- Der Stauchungs-Hinweis erscheint genau dann, wenn mindestens ein Streifen dieses Laufs auf die globale Homographie zurückgefallen ist. Er nennt die gemessenen Faktoren, den Out-of-Sample-Median, die Stichprobengröße und das Befund-Dokument als Herkunft. Die Zahlen stehen in `configs/domain.yaml`, nicht im Code und nicht in der UI (AR-13).
- Der Hinweis sagt ausdrücklich, dass die Zahlen am Referenzvideo gemessen sind und nicht an diesem Lauf. Alles andere behauptete eine Messung, die es je Lauf nicht gibt (AR-11).
- Unbekannte Analyse-ID → 404 problem+json, unlesbarer Nutzer-Store → 409, fehlendes oder kaputtes Artefakt → typisierte Absenz im 200er, nie 500 (AR-7).
- Nach der Modell- und Routen-Änderung `npm run codegen` in `web/` laufen lassen und `api/openapi.json` plus `web/src/lib/api/types.gen.ts` committen, sonst bricht `web/scripts/check-drift.sh` den `npm run build`.
- Alle sichtbaren Texte deutsch, nüchtern, ohne Ausrufezeichen und Emoji. Fachliche Erklärtexte kommen aus dem Backend (UX-DR15, AD-7); Zahlen darin werden im Backend aus dem Config-Stand eingesetzt, im Muster von `_track_kennzahlen_absenz` (`main.py:4695`).
- Vor jeder Änderung in `web/` den passenden Guide unter `web/node_modules/next/dist/docs/` lesen (`web/AGENTS.md`).

**Block If:**
- Die Auslieferungsgrenze des ungefensterten Positionen-Slots lässt sich nicht messen. Der Wert muss aus einer eigenen Messung stammen (Zeilenzahl gegen Server-Zeit und Antwortgröße), ein geschätzter Deckel wäre genau die Sorte Zahl ohne Herkunft, die dieses Projekt nicht mehr schreibt.
- `calibration/kalibrierung.json` trägt kein `segmente[].quelle`. Dann ist die Auslöse-Bedingung des Hinweises nicht belegbar und die Alternative wäre geraten.

**Never:**
- Keine Reparatur der Kalibrierung, kein neuer Fit, keine radiale Entzerrung, keine Änderung an `segmente`, an `pipeline/.../kalibrierung.py` oder an den Kalibrier-Artefakten. Die Stauchung ist das Ergebnis der Studie und wird ausgewiesen, nicht behoben. Story 8.4 wird nicht wieder eröffnet.
- Keine serverseitige Ausdünnung der Positionen: der Hebel ist das Zeitfenster, damit ein szenenbasiertes Replay später möglich bleibt. Die Auslieferungsgrenze des Ergebnis-Slots ist eine vollständige Verweigerung mit Grund, keine stille Reduktion der Zeilen.
- Kein Zeitfenster am Heatmap-Pfad. Eine Heatmap über 30 Sekunden ist keine Heatmap des Laufs.
- Kein Frame-Zustand in `Ergebnisansicht` und keine Weitergabe des Frames über eine Callback-Prop nach oben. Der Frame ändert sich bis zu 25 mal je Sekunde; im Elternknoten rechnete `HeatmapPanel` dabei seine ungememoisierten Punktlisten je Frame neu (`ergebnisansicht.tsx:574`) und zeichnete bis zu 83 Canvas neu. Jedes Panel ruft `useVideoFrame` selbst auf demselben gehobenen Element auf; die Umrechnungsformel bleibt dabei an genau einer Stelle.
- Keine zweite Umrechnung von Videozeit auf Frame außerhalb von `useVideoFrame`, kein eigener Zeitgeber neben dem Player.
- Keine Änderung am Upload, am Preflight, am Tracking-Job, am Artefakt-Schema, am Nutzer-Store, an den Qualitäts-Schwellen und an `VisionPosition`. Diese Story fügt einen Lesepfad hinzu.
- Keine Trikotnummer, kein Name, keine stabile Personen-Beschriftung, keine `player_id` (AR-5). Keine km/h und keine Meter je Spieler in der 2D-Ansicht.
- Kein `cv2`, `torch`, kein Import von `squadvector_pipeline` in `api/` oder `core/` (AD-6). `ffprobe` als Subprozess bleibt die dokumentierte Ausnahme.
- Keine neue Dependency, weder in Python noch in `web/`.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Erster Abruf | fertiger Lauf, `von_frame` fehlt | 200, `data.data` mit `quelle` (fps, start_time_s), `von_frame: 0`, `bis_frame` = Fenstergröße − 1, Positionen sortiert nach (frame, track_id) | Kein Fehler |
| Fenster mitten im Lauf | `von_frame=750` bei Fenster 750 | 200, `von_frame: 750`, `bis_frame: 1499`, nur Frames dieses Fensters | Kein Fehler |
| Fenster hinter dem Ende | `von_frame` > letzter Frame | 200, `positionen: []`, `quelle` unverändert gefüllt | Kein Fehler, keine Absenz |
| Lücke innerhalb eines Fragments | Track mit Frames 10 und 20, Halte-Fenster 25 Frames | Frames 11 bis 19 tragen die Position von Frame 10 mit `ueberbrueckt: true` | Kein Fehler |
| Lücke größer als das Fenster | Track mit Frames 10 und 40, Halte-Fenster 25 | Frames 11 bis 39 bleiben leer | Kein Fehler |
| Lücke über die Fenstergrenze | Track mit Frames 745 und 755, Abruf `von_frame=750` | Frames 750 bis 754 tragen die überbrückte Position | Kein Fehler |
| Ball im Fenster | Ball-Zeile in Frame 5, Lücke bis Frame 12 | Ball erscheint nur in Frame 5, `ueberbrueckt: false`, nie gehalten | Kein Fehler |
| Ball ohne belegte Genauigkeit | `heuristik_guete.ball_praezision` ist `null` | keine Zeile mit `klasse == "ball"`, `ball_absenz` gesetzt (Text aus dem Backend) | Kein Fehler |
| Team-Korrektur des aktuellen Laufs | Korrektur auf `track_id` 7 nach `b` | jede Position von Track 7 trägt `team: "b"`, überbrückte eingeschlossen | Kein Fehler |
| Korrektur aus einem früheren Lauf | `k.lauf_utc != manifest.lauf_utc` | Korrektur wird nicht angewendet | Kein Fehler |
| Alle Streifen global | `segmente[].quelle` durchgehend `"global"` | `projektion` mit `segmente_gesamt: 3`, `segmente_global: 3` und deutschem Hinweis samt Faktoren, Median, Stichprobe und Herkunft | Kein Fehler |
| Kein Streifen global | jeder Streifen `quelle == "segment"` | `projektion: null`, kein Hinweis: die gemessenen Faktoren gelten für diesen Fit nicht | Kein Fehler |
| Kalibrier-Artefakt fehlt oder kaputt | `calibration/kalibrierung.json` weg, leer oder ohne `segmente` | `projektion` mit `segmente_gesamt: null`, `segmente_global: null` und dem Hinweis, dass die Herkunft der Projektion für diesen Lauf nicht belegbar ist | Kein Fehler, keine Absenz |
| Lauf nicht fertig | `zustand != tracking_fertig` | 200, `data.absence` mit `not_covered` und deutschem Grund | Kein 500 |
| `positionen.parquet` fehlt oder kaputt | Datei weg, leer oder Schema-fremd | 200, `data.absence` mit `source_failed` | Kein 500 |
| `lauf.json` ohne brauchbare fps | Datei weg, `fps: null`, `fps` außerhalb `[1, 240]` | 200, `data.absence` mit `source_failed` | Kein 500 |
| Videodatei weg, Zeile da | `input/` leer | 200, `data.absence` mit `source_failed` (ohne Zeitanker keine Videozeit) | Kein 500 |
| Unbekannte Analyse-ID / ID mit Pfadanteil | keine Store-Zeile bzw. `ANALYSE_ID_PATTERN` verletzt | 404 problem+json | 404, nie 500 |
| `von_frame` negativ | `?von_frame=-1` | 422 aus der FastAPI-Validierung | 422 |
| Ergebnis-Slot unter der Grenze | Positionen-Zeilen ≤ `positionen_max_zeilen` | wie heute: voller Slot für die Heatmaps | Kein Fehler |
| Ergebnis-Slot über der Grenze | Positionen-Zeilen > `positionen_max_zeilen` | `positionen.absence` mit `below_threshold` und deutschem Grund, der gemessene Zeilenzahl und Grenze nennt; die übrigen Slots bleiben `data` | Kein 500 |
| Frontend, Video läuft | Video bei Sekunde t | 2D-Ansicht zeigt die Positionen des Frames `round((t − start_time_s) · fps)`, Statuszeile nennt gemessene und überbrückte Markierungen dieses Frames | Kein Fehler |
| Frontend, vor dem ersten Bild | `frame < 0` (Versatz der Präsentations-Zeitachse) | leeres Feld, Statuszeile sagt "vor dem ersten Bild des Laufs" | Kein Fehler |

</intent-contract>

## Code Map

- `configs/domain.yaml` -- `vision.qualitaet` ab Z. 645, `vision.overlay` ab Z. 660 (`halte_fenster_s` Z. 681, `fenster_s` Z. 687 samt Kommentar, der die 143 MB bereits nennt), `vision.kalibrierung` ab Z. 688 (`segmente: 3` Z. 704, `min_korrespondenzen_je_segment: 6` Z. 710), `vision.heuristik_guete` ab Z. 749 als Muster für einen Mess-Block mit `quelle:`-Textfeld (Z. 776).
- `core/src/squadvector_core/vision.py` -- `KalibrierungConfig` Z. 188, `HeuristikGueteConfig` Z. 226 (Muster Mess-Block), `OverlayConfig` Z. 147, `VisionConfig` Felder Z. 300 bis 317, `load_vision_config` Z. 701 mit den Sub-Loader-Aufrufen Z. 772 bis 780. Guards: `_section` Z. 328, `_zahl` Z. 341 (**verwirft `<= 0`**), `_ganzzahl` Z. 350 (`>= minimum`), `_text` Z. 359. `_load_kalibrierung` Z. 499. Konstanten `CALIBRATION_DIRNAME`, `POSITIONEN_FILENAME`, `KALIBRIERUNG_FILENAME` Z. 30 bis 65.
- `core/tests/test_vision.py` -- Fixture `_GUT` Z. 12 bis 127 (`kalibrierung` ab Z. 54; ein neuer Block muss dort hinein, sonst brechen alle Loader-Tests), `_write_domain` Z. 206, `_geaendertes_domain` Z. 209, Pflicht-Sektionsliste Z. 218, Overlay-Testmuster Z. 716 bis 763 inklusive `test_repo_domain_yaml_carries_vision_overlay` Z. 751.
- `api/src/squadvector_api/main.py` -- `VisionParameters` Z. 199, `_vision_response_meta` Z. 3450, `VisionPosition` Z. 3666, `VisionPositionenData` Z. 3681, `VisionPositionenSlot` Z. 3689, `VisionGueteData` Z. 3702, `_ffprobe_video_geometrie` Z. 3867, `_POSITIONEN_SPALTEN` Z. 4611, `_POSITIONEN_QUELLE_KAPUTT` Z. 4649, `_lies_parquet` Z. 4657 (mit `bedingung`), `_track_kennzahlen_absenz` Z. 4695 (Muster deutscher Text aus Config-Zahlen), `_filtere_ball` Z. 4784, `_ball_absenz` Z. 4673, `_lies_positionen` Z. 4859, `_lies_guete` Z. 4883, `_als_zahl_oder_none` Z. 4919, `_MAX_PLAUSIBLE_FPS`/`_MIN_PLAUSIBLE_FPS` Z. 4971, `_lies_lauf_fps` Z. 4975, `_anwendbare_korrekturen` Z. 5147, `_ergebnis_data` Z. 5174 (Positionen-Slot Z. 5215), `_ueberbruecke_luecken` Z. 5356, `VisionOverlayQuelle` Z. 5398, `_lies_overlay` Z. 5478 (**der direkte Bauplan**), `_OVERLAY_RESPONSES` Z. 5565, `get_vision_analyse_overlay` Z. 5574, `_analyse_oder_404` Z. 4484, `_ziehe_zustand_nach`, `_vision_store`, `_vision_config`.
- `api/tests/test_vision_api.py` -- `_POSITIONEN_DDL` Z. 1378, `_POSITIONEN_ZEILEN` Z. 1413, `_parquet_schreiben` Z. 1462, `_schreibe_echte_ergebnisse` Z. 1502 (Positionen-Parquet Z. 1560, `lauf.json` mit `fps` Z. 1584), `_echt_fertig` Z. 1596, Abschnitt „Story 8.12" ab Z. 2438 mit Konstanten Z. 2445, Fixture `feste_video_geometrie` Z. 2454 und Helfern `_overlay` Z. 2465, `_box` Z. 2469, `_frames` Z. 2474. Datei endet bei Z. 2873, der neue Abschnitt kommt danach.
- `web/src/components/charts/feld-replay.tsx` -- `ReplaySpielerMarker` Z. 21, `ReplayFrame` Z. 22, `gruppiereFrames` Z. 44 (Rückgabe heute ein nach Frame sortiertes Array, kein Frame-Index), `BASIS_FPS` Z. 83, `TEMPO_STUFEN` Z. 84, `zeitText` Z. 86, `Marker` Z. 95, `FeldReplay` Z. 105, rAF-Schleife Z. 133 bis 161, Tastatur Z. 187, Transport Z. 228 bis 273, Statuszeile Z. 275.
- `web/src/components/charts/video-overlay.tsx` -- `useVideoFrame` Z. 55 (Signatur `(video, fps, startTimeS) => number`, negativ heißt vor dem ersten Bild).
- `web/src/app/video-analyse/[analyseId]/ergebnisansicht.tsx` -- `Gapbox` Z. 68, `spielerTeamIds` Z. 552, `HeatmapPanel` Z. 562, `ReplayPanel` Z. 609, `Panel` Z. 635, `VideoPanel` Z. 665 (Player-State Z. 680, `basis` Z. 689, `useVideoFrame` Z. 697, `fensterStart` Z. 705, Vorlauf Z. 738, Statusleiste Z. 793, Legende Z. 865), `GuetePanel` Z. 1223, Früh-Ausstieg Z. 1037, Panel-Stapel Z. 1064 bis 1146.
- `web/src/lib/api/use-vision.ts` -- Typ-Reexporte Z. 8 bis 38, `VISION_QUERY_KEY` Z. 58, `useVisionErgebnis` Z. 86, `useVisionOverlay` Z. 104 (Key-Form, `staleTime` als Funktion Z. 121), `useTeamKorrektur` Z. 252 mit den zwei Invalidierungen Z. 263 und Z. 269.
- `web/src/components/charts/pitch.tsx` -- `PitchFlaeche` Z. 322, `pitchLeftProzent` Z. 95, `pitchTopProzent` Z. 98, `TeamLegende` in `chart-basis.tsx`.

## Tasks & Acceptance

**Execution:**

- [x] `configs/domain.yaml` -- Block `vision.kalibrierung.gemessene_stauchung` mit `laengs`, `quer`, `median_m`, `stichprobe` und `quelle` einfügen, Werte 1.531 / 2.879 / 13.472 / 11880 und die Fundstelle `implementation-artifacts/befunde-kalibrierung-out-of-sample-2026-07-28.md`. Kommentar nennt die Herkunft (GSR-Annotation des Referenzvideos, 11.880 unabhängige Paare, keins am Fit beteiligt) und stellt den In-Sample-Wert 0,816 m über 22 Korrespondenzen daneben. Dazu neuer Block `vision.auslieferung` mit `positionen_max_zeilen`, dessen Kommentar die eigene Messung trägt. Den Kommentar an `vision.overlay.fenster_s` um den Satz ergänzen, dass der Positionen-Endpunkt dieselbe Fenstergröße benutzt. Rationale: gemessene Werte und ihre Herkunft gehören nebeneinander, und der Hinweis darf keine Zahl tragen, die im Code steht.
- [x] `core/src/squadvector_core/vision.py` -- `@dataclass(frozen=True) class StauchungConfig` (`laengs`, `quer`, `median_m: float`, `stichprobe: int`, `quelle: str`) und `@dataclass(frozen=True) class AuslieferungConfig` (`positionen_max_zeilen: int`). `gemessene_stauchung` als Feld in `KalibrierungConfig`, `_load_kalibrierung` um den Unterabschnitt erweitern (`_section` + `_zahl` + `_ganzzahl` + `_text`), `auslieferung: AuslieferungConfig` als Feld in `VisionConfig` mit eigenem `_load_auslieferung` und Aufruf in `load_vision_config`. Rationale: eine Quelle für justierbare und gemessene Werte (AR-13), harter Fehler statt stillem Default.
- [x] `core/tests/test_vision.py` -- beide Blöcke in die Fixture `_GUT` aufnehmen (sonst schlagen alle bestehenden Loader-Tests fehl), dazu Happy-Path-Zusicherung beider Blöcke, je ein Rejection-Test für fehlenden Block, fehlenden Schlüssel und einen Wert `<= 0` beziehungsweise leeren `quelle`-Text, sowie `test_repo_domain_yaml_carries_vision_auslieferung` und `test_repo_domain_yaml_carries_gemessene_stauchung` gegen die echte `configs/domain.yaml`.
- [x] `api/src/squadvector_api/main.py` -- `_ueberbruecke_luecken` um ein Schlüsselwort `leere_felder: tuple[str, ...] = ("konfidenz",)` erweitern, das die genannten Felder in der gehaltenen Kopie auf `None` setzt. Default lässt Story 8.12 unverändert; der Positionen-Aufruf übergibt `()`, weil eine Positions-Zeile keine Konfidenz trägt. Rationale: dieselbe gemessene Regel, eine Implementierung, kein zweites `konfidenz`-Feld in einem fremden Schema.
- [x] `api/src/squadvector_api/main.py` -- `_lies_positionen` (Z. 4859) um die Auslieferungsgrenze erweitern: übersteigt die Zeilenzahl `config.auslieferung.positionen_max_zeilen`, liefert der Slot `Absence(code="below_threshold", ...)` mit einem deutschen Grund, der gemessene Zeilenzahl und Grenze nennt und sagt, dass die 2D-Ansicht davon nicht betroffen ist. Rationale: der Heatmap-Pfad braucht den Vollabruf, aber eine 143-MB-Antwort ist keine Auslieferung. Verweigern mit Grund ist die Regel dieses Projekts (Story 8.7), stilles Ausdünnen ist ausgeschlossen.
- [x] `api/src/squadvector_api/main.py` -- `_lies_projektion(verzeichnis, config) -> VisionProjektion | None`: liest `calibration/kalibrierung.json`, zählt `segmente` gesamt und die mit `quelle == "global"`. Kein globaler Streifen → `None`. Mindestens einer → Hinweis mit Faktoren, Out-of-Sample-Median, Stichprobe und `quelle` aus `config.kalibrierung.gemessene_stauchung`, ausdrücklich als Messung am Referenzvideo ausgewiesen. Datei fehlt, ist kaputt oder trägt keine `segmente`-Liste → Hinweis mit `segmente_gesamt: null`, `segmente_global: null` und dem Text, dass die Herkunft der Projektion für diesen Lauf nicht belegbar ist. Rationale: AR-11 verbietet die unkommentierte Darstellung, und „nicht belegbar" ist eine andere Aussage als „trägt".
- [x] `api/src/squadvector_api/main.py` -- Modelle `VisionProjektion` (`segmente_gesamt: int | None`, `segmente_global: int | None`, `hinweis: str`), `VisionFensterPosition(VisionPosition)` mit zusätzlichem `ueberbrueckt: bool`, `VisionPositionenFensterData` (`quelle: VisionOverlayQuelle`, `von_frame`, `bis_frame`, `positionen`, `ball_absenz`, `projektion`), `VisionPositionenFensterSlot` (data xor absence, `model_validator` im Muster von `VisionOverlaySlot`) und `VisionPositionenFensterResponse`. `VisionOverlayQuelle` wird wiederverwendet statt kopiert: gleiche Herkunft (`_lies_lauf_fps` plus `_ffprobe_video_geometrie`), gleiche Formel, ein Schema. `VisionPosition` selbst bleibt unverändert, sonst trüge der Heatmap-Slot ein Feld, das dort immer `false` wäre.
- [x] `api/src/squadvector_api/main.py` -- `_lies_positionen_fenster(verzeichnis, video, config, von_frame, override)` als Slot-Bauer, gebaut nach `_lies_overlay` (Z. 5478): `_lies_lauf_fps` und `_ffprobe_video_geometrie` (fehlt eines → `source_failed` mit eigenem deutschen Grund), `fenster_frames = max(1, round(config.overlay.fenster_s * fps))`, `halte_frames = round(config.overlay.halte_fenster_s * fps)`, `_lies_parquet` über `calibration/positionen.parquet` mit `_POSITIONEN_SPALTEN` und derselben `bedingung` mit Vor- und Nachlauf um `halte_frames`, `_filtere_ball`, Team-Override, Spieler überbrücken und Ball ungehalten anhängen, auf `[von_frame, bis_frame]` beschneiden, `_lies_projektion` anhängen. Rationale: der Vorlauf ist nötig, damit eine Lücke mit Stützstelle außerhalb des Fensters im Fenster korrekt überbrückt erscheint.
- [x] `api/src/squadvector_api/main.py` -- Route `GET /api/vision/analyses/{analyse_id}/positionen` mit Handler `get_vision_analyse_positionen(analyse_id, von_frame: int = Query(0, ge=0))` hinter `get_vision_analyse_overlay`, Ablauf und `responses=` identisch zum Overlay-Handler (Store öffnen, `_analyse_oder_404`, Zustand nachziehen, Korrekturen lesen, Store im `finally` schließen, vor `tracking_fertig` ein `not_covered`-Slot mit `_ERGEBNIS_NICHT_FERTIG_TEXT`, `analyse_dir` in `try/except VisionConfigError` → `source_failed`).
- [x] `api/openapi.json`, `web/src/lib/api/types.gen.ts` -- `npm run codegen` in `web/` laufen lassen und beide generierten Dateien committen. Erwarteter Diff: die neuen `VisionPositionenFenster*`- und `VisionProjektion`-Schemata und die neue Route mit `von_frame`-Query plus 422er. Ohne diesen Schritt bricht der Drift-Check in `npm run build`.
- [x] `api/tests/test_vision_api.py` -- neuer Abschnitt „Story 8.13" nach Z. 2873, `feste_video_geometrie` wiederverwendet: jede Zeile der I/O-Matrix bekommt einen Fall, dazu (a) die drei Projektions-Fälle über selbst geschriebene `calibration/kalibrierung.json`, (b) die Auslieferungsgrenze des Ergebnis-Slots mit einem Lauf knapp darunter und knapp darüber, (c) ein Test, dass der Ball nie überbrückt wird, (d) ein direkter Test von `_ueberbruecke_luecken` mit `leere_felder=()` gegen eine Zeile ohne `konfidenz`-Spalte, (e) ein Test, dass Fenstergrenzen und Überbrückung identisch zum Overlay-Endpunkt rasten (gleicher `von_frame` → gleiches `bis_frame`). `_schreibe_echte_ergebnisse` um das Schreiben von `calibration/kalibrierung.json` erweitern.
- [x] `web/src/lib/api/use-vision.ts` -- Typ-Reexporte für die neuen Schemata und `useVisionPositionen(analyseId, vonFrame, aktiv)` im Muster von `useVisionOverlay` (Key `[...VISION_QUERY_KEY, "positionen", analyseId, vonFrame]`, `staleTime` als Funktion mit 0 bei Absenz), dazu eine dritte Invalidierung in `useTeamKorrektur` auf `["vision", "positionen", analyseId]`. Rationale: ohne sie behielte das gefensterte Replay nach einer Team-Korrektur die alte Farbe bis zum Neuladen, genau der Befund aus dem 8.12-Review.
- [x] `web/src/components/charts/feld-replay.tsx` -- `FeldReplay` auf den externen Frame-Zeiger umstellen: neue Props `frame: number`, `frames: Map<number, ReplayFrame>` statt Array, `ReplaySpielerMarker` um `ueberbrueckt: boolean` erweitert, `gruppiereFrames` liefert die Map und trägt das Flag durch. `BASIS_FPS`, `TEMPO_STUFEN`, die rAF-Schleife, Play/Pause, Zeitleiste, Geschwindigkeitsstufen und der Tastatur-Handler entfallen — der Transport ist der Player, der seinerseits tastaturbedienbar ist. Überbrückte Marker werden mit reduzierter Deckkraft gezeichnet, unabhängig vom Team-Kanal. Statuszeile und `figcaption` nennen Frame, Spielzeit sowie gemessene und überbrückte Markierungen dieses Frames, nie eine Laufzahl. Ob der Lauf überhaupt einen Ball zeigt, kommt als `hatBall`-Prop aus der lauf-weiten Ball-Absenz und nicht mehr aus `frames.some(...)` (Z. 167): über einem Fenster kippte diese Aussage in der Bildunterschrift von Fenster zu Fenster. Rationale: zwei konkurrierende Transporte für dieselbe Zeitachse sind eine Fehlerquelle, und die konstante Rate war genau das, was die Story ablöst.
- [x] `web/src/app/video-analyse/[analyseId]/ergebnisansicht.tsx` -- den Player-State aus `VideoPanel` (Z. 680) nach `Ergebnisansicht` heben und als `player`/`setPlayer` wieder hineingeben, an beiden Aufrufstellen (Z. 1049 im nicht fertigen Fall, Z. 1068 im Panel-Stapel); `VideoPanel` behält seinen eigenen `useVideoFrame`-Aufruf und sein Overlay-Fenster unverändert. Rationale: nur so kann ein Geschwister-Panel demselben Element folgen, ohne dass der Frame in den Elternzustand wandert und die Heatmaps je Frame neu rechnen.
- [x] `web/src/app/video-analyse/[analyseId]/ergebnisansicht.tsx` -- `ReplayPanel` auf den neuen Hook umstellen: Props `analyseId`, `player`, `teamIds`; eigene gemerkte Basis (Quelle, Fenstergröße, Ball-Absenz, Projektions-Hinweis) im Muster von `VideoPanel`, `useVideoFrame`, abgeleiteter Fensteranfang, Vorlauf auf das Folgefenster, Lade-, Absenz- und Fehlerzustand mit deutschem Grund. Die Team-Ids kommen lauf-weit aus `daten.kennzahlen.data.tracks` und nicht mehr aus dem Fenster: sonst kippte die Kanal-Zuordnung in einem Fenster, in dem nur ein Team vorkommt. Der Stauchungs-Hinweis steht sichtbar über der Spielfeld-Fläche, sein Text kommt unverändert aus dem Backend.
- [x] `web/src/app/video-analyse/[analyseId]/ergebnisansicht.tsx` -- das Heatmap-Panel um den neuen `below_threshold`-Fall ergänzen (die bestehende `Gapbox` deckt ihn ab, sobald der Slot eine Absenz trägt — prüfen und den Text nicht umformulieren), und den Aufruf des Replay-Panels im Panel-Stapel (Z. 1120) auf die neue Signatur umstellen. Der Positionen-Slot des Ergebnis-Endpunkts speist danach ausschließlich die Heatmaps.
- [x] `studie/implementation-artifacts/deferred-work.md` -- Einträge ergänzen: (a) das Heatmap-Panel rendert je Fragment eine eigene Canvas und rechnet seine Punktlisten ungememoisiert, es skaliert unabhängig von der Auslieferungsgrenze nicht auf eine Halbzeit — fällig, sobald die erste Analyse über wenigen Minuten existiert; (b) die 2D-Ansicht braucht zwingend ein lesbares Video (Zeitanker über ffprobe), ohne Videodatei gibt es kein Replay mehr, anders als vor dieser Story — fällig, sobald ein Lauf ohne Originaldatei aufbewahrt werden soll; (c) Overlay- und Positionen-Fenster ziehen je Fensterwechsel einen eigenen ffprobe-Subprozess, jetzt zwei statt einen — fällig zusammen mit dem bestehenden Eintrag zur Abruf-Vervielfachung.

**Acceptance Criteria:**

- Given eine Analyse über eine ganze Halbzeit, when die Positionen für die 2D-Ansicht abgerufen werden, then begrenzt `von_frame` zusammen mit der Fenstergröße aus der Config die Antwort auf ein Frame-Fenster, und der Server dünnt innerhalb des Fensters keine Zeile aus.
- Given dasselbe Fenster, when es gegen den Overlay-Endpunkt mit demselben `von_frame` gehalten wird, then tragen beide Antworten dasselbe `bis_frame` und dieselbe `quelle`, weil beide auf dieselbe Config-Zahl und dieselbe Bildrate zurückgehen.
- Given ein laufendes Video und die 2D-Ansicht darunter, when das Video abgespielt, gespult oder pausiert wird, then folgt die 2D-Ansicht ohne eigenen Zeitgeber, und `feld-replay.tsx` trägt weder `BASIS_FPS` noch eine eigene Transportsteuerung.
- Given eine Kalibrierung, deren Streifen alle drei auf die globale Homographie zurückgefallen sind, when die 2D-Ansicht gerendert wird, then steht ein sichtbarer deutscher Hinweis daran, der die gemessenen Stauchungsfaktoren, den Out-of-Sample-Median, die Stichprobengröße und das Befund-Dokument nennt und ausweist, dass diese Zahlen am Referenzvideo gemessen sind.
- Given dieselbe Ansicht, when eine Kalibrierung ohne globalen Rückfall vorläge, then erscheint kein Stauchungs-Hinweis, weil die gemessenen Faktoren für einen anderen Fit nicht belegt sind.
- Given der Positionen-Slot des Ergebnis-Endpunkts, when ein Lauf mehr Zeilen trägt als die Auslieferungsgrenze, then liefert er eine typisierte Absenz mit gemessener Zeilenzahl und Grenze im Text, die übrigen Slots bleiben unverändert, und die 2D-Ansicht bleibt bedienbar.
- Given die Grenze selbst, when `configs/domain.yaml` gelesen wird, then steht daneben die eigene Messung, aus der sie stammt, und der Wert erreicht die API ausschließlich über den Config-Loader.
- Given eine überbrückte und eine gemessene Markierung im selben Frame, when die 2D-Ansicht gerendert wird, then unterscheiden sie sich sichtbar, und die Statuszeile zählt beide getrennt für genau diesen Frame.
- Given eine abgeschlossene Analyse, when die Ergebnisansicht geöffnet wird, then rendern Video-Panel mit Overlay, Güte-Panel, Track-Fragmente und Ballbesitz unverändert wie vor dieser Story.

## Spec Change Log

## Review Triage Log

### 2026-08-01 — Review pass
- intent_gap: 0
- bad_spec: 0
- patch: 6: (high 0, medium 3, low 3)
- defer: 2: (high 0, medium 1, low 1)
- reject: 10: (high 0, medium 0, low 10)
- addressed_findings:
  - `[medium]` `[patch]` Eine überbrückte Positions-Zeile trug die `zeit_s` ihrer Stützstelle weiter, also die Videozeit eines anderen Frames. Im Overlay fiel das nicht auf (`VisionOverlayBox` führt kein `zeit_s`), `VisionFensterPosition` erbt es. Die Statuszeile der 2D-Ansicht liest genau dieses Feld. Behoben durch `leere_felder=("zeit_s",)` am Positionen-Aufruf statt `()`, Test erweitert um beide Richtungen (gemessen gesetzt, gehalten null).
  - `[medium]` `[patch]` `_lies_projektion` las `segmente`-Einträge ohne lesbares `quelle` als „kein Rückfall" und schwieg. Die Block-If dieser Story verlangt für genau diesen Fall „nicht belegbar". Behoben: Schweigen nur, wenn jeder Streifen ein `quelle` aus `{global, segment}` trägt, sonst `_PROJEKTION_UNBELEGBAR`. Neuer parametrisierter Test über vier Varianten.
  - `[medium]` `[patch]` Die Auslieferungsgrenze griff erst am materialisierten Ergebnis und bezahlte damit die Server-Zeit, die sie deckeln soll: nachgemessen 3,03 s für eine Million Zeilen gegen 0,003 s für eine reine Zählung. Behoben durch `_zaehle_parquet` vor `_lies_parquet`, Reihenfolge der Absenzen unverändert (schema-fremd bleibt `source_failed`). Zwei neue Tests, einer davon lässt `_lies_parquet` auf dem Positionen-Pfad werfen.
  - `[low]` `[patch]` Eine Absenz des Fensters fiel im `ReplayPanel` in den Normalpfad und die Statuszeile meldete „0 gemessene und 0 überbrückte Markierungen", also eine Null, die nie gemessen wurde (AR-11). Behoben durch `ohneFenster` als eigenen Zustand in `FeldReplay`.
  - `[low]` `[patch]` `ball_absenz` meldet nur, was im jeweiligen Fenster entfernt wurde. Trug das erste Fenster keine Ball-Zeile, blieb die lauf-weite Verweigerung für den ganzen Besuch unsichtbar und die Bildunterschrift kündigte einen Ball an. Behoben: die Ball-Absenz rastet im `basis`-State ein, sobald ein Fenster sie meldet.
  - `[low]` `[patch]` `test_ergebnis_positionen_ueber_der_grenze_verweigern_mit_grund` prüfte nur einzelne Ziffern und hielt damit auch bei einer falschen Zeilenzahl. Auf die wörtlichen Zahlen umgestellt.

### 2026-08-01 — Review pass
- intent_gap: 0
- bad_spec: 0
- patch: 8: (high 0, medium 2, low 6)
- defer: 2: (high 0, medium 1, low 1)
- reject: 10: (high 0, medium 0, low 10)
- addressed_findings:
  - `[medium]` `[patch]` `_lies_projektion` prüfte erst innerhalb des Zweigs `global_anzahl == 0`, ob jeder Streifen seine Herkunft belegt. Neben einem globalen Streifen ging ein Eintrag ohne lesbares `quelle` still als „nicht zurückgefallen" durch, und `segmente_global` nannte eine Zahl, die das Artefakt nicht trägt — genau die Aussage, die die Block-If verbietet. Die Prüfung steht jetzt vor der Zählung, neuer Parameter-Fall `unlesbar-neben-global`.
  - `[medium]` `[patch]` Eine überbrückte Positions-Zeile trug seit dem letzten Pass `zeit_s: null`. Ein Frame, in dem keine einzige Zeile gemessen ist, hatte damit gar keine Zeit, und die Statuszeile meldete „Spielzeit –", obwohl Frame, fps und `start_time_s` alle bekannt sind. Die gehaltene Zeile trägt jetzt die Videozeit IHRES Frames (`frame / fps`, dieselbe Formel, mit der die Pipeline sie schreibt, `tracking.py:671`). Test auf beide Richtungen erweitert.
  - `[low]` `[patch]` Der Docstring von `_ueberbruecke_luecken` behauptete weiter, der 8.13-Aufrufer übergebe `leere_felder=()`. Er übergibt seit dem letzten Pass `("zeit_s",)`.
  - `[low]` `[patch]` Der Stauchungs-Hinweis schrieb „1 von 3 Streifen … sind zurückgefallen". Singular/Plural richten sich jetzt nach der Zahl, Zusicherung im bestehenden Test.
  - `[low]` `[patch]` Der Kommentar an `vision.overlay.fenster_s` trug weiter die Schätzung aus epics.md (143 MB, 8,8 s), dreißig Zeilen über der eigenen Messung derselben Größe (134,9 MB, 7,56 s für eine Million Zeilen). Er nennt jetzt die Messung und die Schätzung als das, was sie ist.
  - `[low]` `[patch]` Der Docstring von `_zaehle_parquet` begründete die Reihenfolge mit „3,03 s gegen 0,003 s", einem Paar, das in keinem versionierten Artefakt steht. Nachgemessen an einer Million Zeilen: 2,891 s Materialisieren gegen 0,016 s Zählen (schlechtester von fünf Läufen). Die Messung liegt jetzt als eigener Block `zaehlung_gegen_lesen` in `positionen-auslieferung.json` und ist über `positionen_auslieferung.py … --zaehlung` reproduzierbar; die Stufentabelle daneben bleibt unangetastet.
  - `[low]` `[patch]` Die `TeamLegende` der 2D-Ansicht benannte zwei Teams, auch wenn keine Team-Id bekannt ist (der Kennzahlen-Slot trägt seine Absenz, alle Marker stehen dann im neutralen Kanal). `teams` ist jetzt `ReplayTeams | null`, ohne bekannte Zuordnung steht der Grund statt der Legende.
  - `[low]` `[patch]` Der Kommentar an `positionen_max_zeilen` nannte nur die Halbzeit als verweigerten Fall. Die Grenze greift bei der gemessenen Dichte schon ab rund 2 min 17 s Videomaterial; das steht jetzt daneben, samt Verweis auf den eigentlichen Hebel im Ledger.

### 2026-08-01 — Review pass
- intent_gap: 0
- bad_spec: 0
- patch: 3: (high 0, medium 1, low 2)
- defer: 2: (high 0, medium 0, low 2)
- reject: 13: (high 0, medium 0, low 13)
- addressed_findings:
  - `[medium]` `[patch]` Ohne Player fror die 2D-Ansicht auf ihrem letzten Frame ein und zählte dessen Markierungen weiter, als wäre es der laufende Moment. `VideoPanel` steigt bei einem Medienfehler früh aus, damit hängt sich das `<video>` aus und `ref={setPlayer}` meldet `null`; `useVideoFrame` behält seinen letzten Frame. Über der eingefrorenen Fläche stand dann "Video nicht abspielbar". Behoben durch `ohnePlayer` als eigenen Zustand in `FeldReplay`, im Muster von `ohneFenster`.
  - `[low]` `[patch]` Ein Frame, für den das gelieferte Fenster keine Zeile trägt, meldete "0 gemessene und 0 überbrückte Markierungen, Spielzeit –". Hinter dem letzten verarbeiteten Frame hat der Job nie hingesehen, und ob er hingesehen und nichts gefunden hat, sagt die Antwort nicht: eine Null, die nie gemessen wurde (AR-11). Die Statuszeile zählt für diesen Fall nicht mehr. Der offene Ledger-Eintrag aus Story 8.12 (`frames_verarbeitet` mitliefern, um "nicht ausgewertet" von "nichts erkannt" zu trennen) bleibt davon unberührt.
  - `[low]` `[patch]` `positionen_auslieferung.py` las die JSON-Größe außerhalb der Wiederholungs-Schleife, entschied die Größen-Schranke also über den letzten Lauf, während die Zeit-Schranke den schlechtesten nimmt. Der eigene Docstring sagt "der schlechteste Lauf entscheidet". Auf `max(...)` umgestellt. Die eingetragenen Werte ändern sich nicht: serialisiert wird je Stufe dieselbe Zeilenmenge, und die JSON-Länge hängt nicht von der Zeilenreihenfolge ab.

## Design Notes

**Warum ein zweiter Endpunkt und kein Parameter am Ergebnis-Endpunkt.** Der Positionen-Slot hat zwei Verbraucher mit gegensätzlichem Bedarf: das Replay will ein Fenster, die Heatmaps wollen den ganzen Lauf (`ergebnisansicht.tsx:1106` und Z. 1121). Ein Fenster-Parameter am Ergebnis-Endpunkt machte die ganze Antwort fensterabhängig, also auch Kennzahlen, Team und Güte, und der Query-Cache zöge sie je Fensterwechsel neu. Zwei Wege, zwei Verträge. Der Vollabruf bleibt, wo er gebraucht wird, und bekommt statt eines Fensters eine Grenze mit Grund.

**Warum die Fenstergröße aus `vision.overlay` kommt.** Beide Ansichten zeigen denselben Frame und rasten deshalb auf dieselben Blöcke ein. Zwei Config-Werte, die gleich sein müssen, damit Overlay und 2D-Ansicht gleichzeitig umschalten, wären genau die zweite Quelle derselben Zahl, die AR-13 ausschließt. Der Preis ist ein Schlüsselname, der nach der älteren der beiden Stories heißt; das steht als Kommentar an der Stelle.

**Warum der Frame-Zeiger nicht in den Elternknoten wandert.** `useVideoFrame` setzt bis zu 25 mal je Sekunde State. Läge er in `Ergebnisansicht`, liefe bei jedem Bild der ganze Panel-Stapel durch: `HeatmapPanel` bildet seine Punktlisten in einer ungememoisierten Funktion (`ergebnisansicht.tsx:574`) und gäbe bis zu 83 Canvas neue Prop-Identitäten. Deshalb wandert nur das `<video>`-Element nach oben — es ändert sich genau einmal — und jedes Panel rechnet seinen Frame selbst. Zwei `requestVideoFrameCallback`-Registrierungen auf einem Element sind zulässig und kosten nichts, was ein Re-Render des Stapels nicht teurer machte.

**Warum die 2D-Ansicht überbrückt.** Die Positionen stammen aus denselben Tracks wie die Boxen und tragen dieselbe Fragmentierung: gemessen 14,56 Spieler-Zeilen je Frame gegen 22 erwartete, bei einer Median-Sichtbarkeit von 0,24 s (`befund-overlay-tragfaehigkeit-2026-07-29.md`). Ohne Überbrückung flackerte die 2D-Ansicht wie das naive Overlay, und „Spielzüge verfolgen" wäre nicht möglich. Dieselbe Regel, dieselbe Funktion, dieselbe gemessene Begründung, dieselbe Kennzeichnung. Der Ball bleibt ausgenommen: die begründende Tabelle wurde ohne ihn gemessen.

**Warum der Hinweis an der Rückfall-Bedingung hängt.** `calibration/kalibrierung.json` trägt je Streifen ein `quelle`-Feld mit `"global"` oder `"segment"` (`pipeline/.../kalibrierung.py:371`). Für den einzigen existierenden Lauf steht es dreimal auf `"global"` (nachgesehen), der Lauf ist also faktisch eine globale Homographie, obwohl das Manifest `segmente: 3` ausweist. Genau für diesen Fit ist die Stauchung gemessen: 1,531 längs, 2,879 quer, 13,472 m Median gegen 11.880 unabhängig annotierte Punkte, gegenüber 0,816 m In-Sample über 22 selbst gefittete Korrespondenzen. Für einen Lauf mit echten Streifen-Fits gelten diese Zahlen nicht — dort schweigt der Hinweis, statt eine fremde Messung zu behaupten. Das Feld wird heute von niemandem gelesen; diese Story ist sein erster Verbraucher.

**Was der Hinweis nicht sagt.** Er nennt keine Korrektur und keinen Umrechnungsfaktor. Die Faktoren stammen aus einer Regression über die Referenz-Annotation, nicht aus einer Kalibrierung dieses Laufs; sie zur Entzerrung der Anzeige zu benutzen wäre eine zweite, unbelegte Kalibrierung. Die Ansicht bleibt gestaucht und sagt, dass sie es ist.

## Verification

**Commands:**
- `uv run --package squadvector_core pytest core/` -- erwartet: alle Tests grün, die neuen Config-Tests inklusive. Baseline vor dieser Story: 264 passed (Stand Story 8.12).
- `uv run --package squadvector_api pytest api/` -- erwartet: alle Tests grün, der neue Story-8.13-Abschnitt inklusive. Baseline vor dieser Story: 314 passed.
- `uv run --package squadvector_pipeline pytest pipeline/` -- erwartet: unverändert grün (757 passed). Die Test-Fixture baut `VisionConfig` von Hand und braucht die neuen Pflichtfelder.
- `cd web && npm run codegen` -- erwartet: `api/openapi.json` und `web/src/lib/api/types.gen.ts` neu erzeugt und committet.
- `cd web && npm run build` -- erwartet: „Drift-Check ok", Build Exit 0. Das ist zugleich der Typecheck, ein Web-Test-Runner existiert nicht (seit Story 1.2 offen).
- `grep -rn "BASIS_FPS\|TEMPO_STUFEN" web/src` -- erwartet: keine Treffer.
- `grep -rEn "import (torch|cv2|scipy|transformers|trackers)" api/src core/src` -- erwartet: keine Treffer (AD-6).
- `grep -rEn "^\s*(from|import) squadvector_pipeline" api/src core/src` -- erwartet: keine Treffer (AD-6).
- `grep -rn "d3-\|recharts" web/src/app/video-analyse` -- erwartet: keine Treffer.

**T-V1, Pflicht-Messung der Auslieferungsgrenze.** Vor dem Eintragen von `positionen_max_zeilen`: ein Skript unter `studie/implementation-artifacts/` schreibt synthetische `positionen.parquet` wachsender Zeilenzahl (aus der gemessenen Rate von 5.471 Zeilen je 374 Frames hochskaliert), ruft `_lies_positionen` plus die Pydantic-Serialisierung und misst Wanduhr-Zeit und JSON-Größe je Stufe. Der eingetragene Wert ist die größte gemessene Stufe unter einer im Kommentar genannten Zeit- und Größen-Schranke. Messwerte und Hardware kommen in den Config-Kommentar (AR-16, AR-22).

**T-V2, Pflicht-Messung des Endpunkts.** Bei laufendem `scripts/dev.sh` gegen die reale Analyse `20260725T164213Z_d6683c`. Der API-Port dieses Repos ist **8001** und nicht 8000 (`.env` setzt `SQUADVECTOR_API_PORT=8001`).
- `curl -s "http://localhost:8001/api/vision/analyses/20260725T164213Z_d6683c/positionen"` -- erwartet: `quelle` mit fps 25,0 und `start_time_s` 0,0, `von_frame` 0, dasselbe `bis_frame` wie beim Overlay-Abruf mit `von_frame=0`, mehr Positionen als die 5.445 Spieler-Rohzeilen des Laufs (die Überbrückung fügt Zeilen hinzu), und `projektion` mit `segmente_gesamt: 3`, `segmente_global: 3`.
- `curl -s -o /dev/null -w "%{http_code}\n" ".../positionen?von_frame=-1"` -- erwartet: `422`. Gegen eine unbekannte ID: `404`.
- Gegenprobe der Fenstergrenzen: `bis_frame` des Positionen-Abrufs gleich `bis_frame` des Overlay-Abrufs bei gleichem `von_frame`.

**Manual checks (kein Web-Test-Runner, deferred seit Story 1.2):**
- Detailseite der fertigen Analyse öffnen, Video abspielen: die 2D-Ansicht läuft mit, Marker springen im Takt des Videos und nicht mit eigener Rate.
- Video pausieren und Frame für Frame über die Player-Tastatur spulen: die 2D-Ansicht folgt jedem Schritt, die Statuszeile nennt denselben Frame wie die Overlay-Statusleiste.
- Stauchungs-Hinweis lesen: er steht sichtbar an der Ansicht, nennt Faktoren, Median, Stichprobe und Fundstelle und behauptet keine Messung an diesem Lauf.
- Überbrückte Marker im Standbild: ohne Farbwahrnehmung von gemessenen unterscheidbar (Screenshot in Graustufen prüfen).
- Team-Korrektur ausführen: die Farbe des korrigierten Fragments ändert sich in der 2D-Ansicht ohne Neuladen.
- Heatmaps und Güte-Panel unverändert; die 2D-Ansicht trägt keine Transportsteuerung mehr.

## Auto Run Result

Status: done

**Umgesetzt.** Die 2D-Matchansicht folgt dem Video statt einer eigenen Rate. Ein Lese-Endpunkt `GET /api/vision/analyses/{analyse_id}/positionen?von_frame=` liefert ein Frame-Fenster aus `calibration/positionen.parquet` mit demselben Zeitanker, derselben Fenstergroesse, derselben Ball-Filterung, derselben Team-Korrektur und derselben Luecken-Ueberbrueckung wie der Overlay-Endpunkt aus Story 8.12, dazu einen Hinweis zur Herkunft der Projektion. Der ungefensterte Positionen-Slot bleibt fuer die Heatmaps und traegt eine gemessene Auslieferungsgrenze mit vollstaendiger Verweigerung. Dieser dritte Review-Durchgang hat drei Befunde gepatcht, alle im Anzeige-Zustand der 2D-Ansicht und im Messskript. Am Server, am Schema und an den Daten hat sich nichts geaendert.

**Geaenderte Dateien (kumuliert seit `a098f67`).**
- `configs/domain.yaml` -- `vision.auslieferung.positionen_max_zeilen: 50000` mit Messtabelle, Hardware und Schranken; `vision.kalibrierung.gemessene_stauchung` mit den out-of-sample gemessenen Faktoren und ihrer Herkunft; Kommentar an `vision.overlay.fenster_s` auf die eigene Messung umgestellt.
- `core/src/squadvector_core/vision.py` -- `StauchungConfig`, `AuslieferungConfig`, beide als Pflichtfelder ueber die bestehenden Guards.
- `api/src/squadvector_api/main.py` -- `_zaehle_parquet`, Auslieferungsgrenze in `_lies_positionen`, `_lies_projektion`, `_lies_positionen_fenster`, die Modelle `VisionProjektion`, `VisionFensterPosition`, `VisionPositionenFenster{Data,Slot,Response}`, die neue Route, `_ueberbruecke_luecken` um `leere_felder`.
- `api/tests/test_vision_api.py`, `core/tests/test_vision.py`, `pipeline/tests/test_vision_preflight.py` -- Abschnitt „Story 8.13", Config-Tests, handgebaute `VisionConfig` um die neuen Pflichtfelder.
- `api/openapi.json`, `web/src/lib/api/types.gen.ts` -- aus `npm run codegen`, Drift-Check gruen.
- `web/src/lib/api/use-vision.ts` -- `useVisionPositionen` plus dritte Invalidierung in `useTeamKorrektur`.
- `web/src/components/charts/feld-replay.tsx` -- externer Frame-Zeiger, Frame-Index als Map, ueberbrueckte Marker als eigener Kanal; eigener Zeitgeber und Transportsteuerung entfallen. In diesem Durchgang um die Zustaende `ohnePlayer` und „Frame ohne Zeile" erweitert.
- `web/src/app/video-analyse/[analyseId]/ergebnisansicht.tsx` -- Player-Element nach oben gehoben, `ReplayPanel` auf den Fenster-Hook umgestellt, Stauchungs-Hinweis sichtbar; in diesem Durchgang gibt es `ohnePlayer` an die Ansicht weiter.
- `studie/implementation-artifacts/positionen_auslieferung.py` und `positionen-auslieferung.json` -- Messgrundlage der Grenze; das Skript entscheidet die Groessen-Schranke jetzt ueber den schlechtesten Lauf, die eingetragenen Werte bleiben unveraendert.
- `studie/implementation-artifacts/deferred-work.md` -- neun Eintraege (drei aus den Tasks, sechs aus den drei Review-Durchgaengen).

**Review, dritter Durchgang.** 0 intent_gap, 0 bad_spec, 3 patch (1 medium, 2 low), 2 defer, 13 reject. Der mittlere Befund: ohne Player behielt `useVideoFrame` seinen letzten Frame, und die 2D-Ansicht zeigte dessen Markierungen samt Zaehlung weiter, waehrend das Video-Panel darueber schon „Video nicht abspielbar" meldete. Verworfen wurden unter anderem die Doppelung des Request-Vorspiels beider Handler (die Spec schreibt „Ablauf identisch zum Overlay-Handler" woertlich vor), der fehlende `studie`-Praefix im `quelle`-Pfad des Stauchungs-Hinweises (repo-weite Konvention, der Test loest ihn auf), die fehlende Obergrenze an `positionen_max_zeilen`, die nicht an `analyseId` geschluesselte `basis` (es gibt keinen Weg von einer Detailseite direkt auf eine andere, nur ueber die Liste) und erneut der Absenz-Code `below_threshold` samt dem Messraster der Grenze, beide woertlich vom Intent-Contract vorgegeben.

**Verifikation (nach den Patches gefahren).**
- `uv run --package squadvector_core pytest core/` -- 283 passed.
- `uv run --package squadvector_api pytest api/` -- 357 passed, 1 Warning.
- `uv run --package squadvector_pipeline pytest pipeline/` -- 757 passed, 2 Warnings.
- `cd web && npm run build` -- „Drift-Check ok: OpenAPI-Schema und generierte Typen sind aktuell", Compile und TypeScript gruen.
- Die drei Patches beruehren kein Python-Produktionsmodul: geaendert sind zwei `.tsx`-Dateien und ein eigenstaendiges Messskript, das von keinem Test importiert wird (nachgeprueft). Die drei pytest-Laeufe stehen als Gegenprobe, nicht als Deckung der Aenderung; fuer die zwei `.tsx`-Dateien ist `npm run build` der Typecheck.

**Nicht gelaufen.** Die manuellen Browser-Checks der Spec (Abspielen, Frame-fuer-Frame-Spulen, Graustufen-Screenshot der ueberbrueckten Marker, Team-Korrektur ohne Neuladen), und damit auch die Sichtpruefung der zwei neuen Statuszeilen-Zustaende. Ein Web-Test-Runner existiert seit Story 1.2 nicht.

**Restrisiken.**
- Der `ohnePlayer`-Zustand ist aus dem Code hergeleitet (frueher Ausstieg in `VideoPanel` haengt das `<video>` aus, `ref` meldet `null`, `useVideoFrame` behaelt seinen Frame) und nicht im Browser beobachtet. Der Ausloeser braucht eine serverseitig lesbare, im Browser nicht dekodierbare Datei oder einen Medienfehler waehrend der Wiedergabe.
- „Nicht ausgewertet" und „ausgewertet, nichts erkannt" bleiben ununterscheidbar. Die Statuszeile behauptet dafuer jetzt keine Null mehr, die Trennung selbst braucht `frames_verarbeitet` in der Antwort und steht als Ledger-Eintrag aus Story 8.12 offen.
- Der Absenz-Code `below_threshold` der Auslieferungsgrenze rendert im Frontend als „Eingeschraenkt belastbar", obwohl die Heatmaps gar nicht ausgeliefert werden. Der Code steht so in der I/O-Matrix des Intent-Contracts.
- Die Deckkraft als Messstatus-Kanal ist in Graustufen ungeprueft, das Overlay derselben Seite kodiert denselben Status ueber das Strichmuster. Seit diesem Durchgang als Ledger-Eintrag notiert.
- Bei genau einer erkannten Team-Id benennt die Legende weiter zwei Teams. Bewusst so belassen: die Legende ist der Schluessel zur Kodierung und kein Inventar des Laufs, genau wie die Legende des Overlay-Panels daneben.


