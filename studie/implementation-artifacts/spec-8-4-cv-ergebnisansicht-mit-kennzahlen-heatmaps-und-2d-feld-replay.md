---
title: 'Story 8.4: CV-Ergebnisansicht mit Kennzahlen, Heatmaps und 2D-Feld-Replay'
type: 'feature'
created: '2026-07-24'
status: 'done'
baseline_revision: '4ef152eddbcbf222709e70ee02a1a19c6a8a9a49'
final_revision: '7ce2682'
review_loop_iteration: 0
followup_review_recommended: false
context:
  - '{project-root}/studie/implementation-artifacts/epic-8-context.md'
  - '{project-root}/studie/implementation-artifacts/spec-8-3-kalibrierung-kennzahlen.md'
  - '{project-root}/studie/implementation-artifacts/deferred-work.md'
warnings: [oversized]
---

<intent-contract>

## Intent

**Problem:** Story 8.3 persistiert je Lauf Kennzahlen, Positionen und Qualitäts-Artefakte unter `data/cv/<analyse-id>/`, aber kein Endpoint serviert sie und keine UI zeigt sie. Die Analyse endet heute als Datei-Halde ohne Ergebnisansicht.

**Approach:** Ein neuer Lese-Endpoint `GET /api/vision/analyses/{analyse_id}/ergebnis` liefert drei Panels (Track-Kennzahlen, Team-Ballbesitz/Ereignisse, Positionen) je als `data` oder typisierte `absence`. Eine neue Detail-Route `video-analyse/[analyseId]` rendert daraus die sortierbare Kennzahlen-Tabelle, die Ballbesitz-Anzeige mit Heuristik-Tags, Heatmaps je Track und Team über die zentrale Chart-Schicht und ein 2D-Feld-Replay. Die App rechnet nichts nach, sie liest, formatiert und visualisiert.

## Boundaries & Constraints

**Always:**
- Die App rechnet keine Kennzahl nach. Distanz, Geschwindigkeiten, Sprints, Ballbesitz, Pässe, Schüsse kommen unverändert aus den 8.3-Artefakten. Heatmap-Binning und Frame-Gruppierung fürs Replay sind Visualisierung über den persistierten Positionen, keine Metrik-Berechnung.
- `null` heißt unbekannt und rendert als „–", nie als 0 (AR-11). Ball-lose Zeiträume blenden den Ball im Replay aus statt ihn einzufrieren, konsistent zur `hinweis`/`ball_abdeckung_anteil`-Absenz aus 8.3.
- Fehlende oder unlesbare Artefakt-Dateien bei existierender Nutzer-Store-Zeile liefern 200 mit `absence` (`source_failed`) und deutschem Grund, nie 500 (AR-7). Unbekannte Analyse-ID liefert 404 als problem+json.
- Positionen liegen im kanonischen Pitch-Frame 105 × 68 m, Ursprung unten links, `angriffsrichtung` als eigenes Feld (AR-14). Die UI projiziert nur, sie rechnet keine Koordinaten um.
- Justierbare Werte (Sprint-Schwelle, Heuristik-Parameter) kommen über `meta.parameters.aggregation` aus `configs/domain.yaml`, kein Zahlenliteral im Frontend (AR-13).
- Feature-Code importiert nie `d3`/`recharts` direkt. Heatmap und Pitch-Fläche liegen in `web/src/components/charts/`, die Ansicht nutzt nur die Wrapper. Charts liefern immer `aria-label` plus zugängliche Datentabelle über `ChartRahmen`/`SrOnlyDatentabelle`.
- Kein `torch`/`cv2`/`scipy`/`transformers`/`trackers` in `api/` oder `core/` (AD-6). Parquet liest die API über das bereits vorhandene `duckdb`, nicht polars.
- Das Replay startet nie automatisch, ist voll tastaturbedienbar (Leertaste Play/Pause, Pfeile Scrubbing), Accessibility-Floor WCAG AA.

**Block If:**
- Ein Panel bräuchte eine Zahl, die 8.3 nicht persistiert hat (z. B. eine Team-Bezeichnung oder Ereignis-Zeitpunkte), sodass die Ansicht sie nur durch Nachrechnen oder Erfinden liefern könnte.
- Eine eingefrorene Schwelle in `configs/domain.yaml` müsste geändert werden, damit die Ansicht funktioniert.
- Das Positionen-Artefakt trägt entgegen dem 8.3-Schema keine `team`- oder `klasse`-Spalte, sodass das zweikanalige Team-Encoding und die Ball-Trennung nicht möglich sind.

**Never:**
- Kein Qualitäts-Panel, keine sichtbare Degradations-Kennzeichnung und kein Vergleich von Rohwerten gegen die Qualitäts-Schwellen. `quality/guete.json` wird in dieser Story weder gelesen noch angezeigt. Das ist Story 8.5. Einzige Qualitäts-Angabe hier ist der `ball_abdeckung_anteil` aus dem Team-Artefakt an der Ballbesitz-Anzeige (AC verlangt genau das).
- Keine manuelle Team-Korrektur, keine Re-Aggregation, kein Schreibpfad. Story 8.4 ist reine Lese-Ansicht. Story 8.5.
- Keine Änderung an Pipeline, Job-Kette, Artefakt-Schema oder den Schwellen. Kein Umbau von `Pitch` über die Extraktion der Spielfeld-Fläche hinaus.
- Kein neues Python-Dependency (`duckdb` liest Parquet) und kein neues Web-Dependency (`@tanstack/react-table` wird nicht eingeführt, die eine sortierbare Tabelle wird handgerollt).
- Keine echten Personen-IDs, Trikotnummern oder Namen. Tracks bleiben anonym (AR-5); das Team-Encoding nutzt generische Bezeichnungen (Team A / Team B) plus Legende.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Fertige Analyse, alle Artefakte valide | `zustand = tracking_fertig`, valide Parquet/JSON | 200, alle drei Panels als `data`; Tabelle, Ballbesitz, Heatmaps, Replay rendern | Kein Fehler |
| Analyse-ID unbekannt | keine Nutzer-Store-Zeile | 404 als `application/problem+json` mit deutschem `detail` | 404 |
| Lauf nicht abgeschlossen | `zustand ≠ tracking_fertig` (läuft, abgebrochen, fehlgeschlagen) | 200, alle drei Panels `absence` `not_covered` mit deutschem Grund; Detail-Seite zeigt den Lauf-Status und Neustart-Affordanz wie in der Liste | Kein 500 |
| Einzelnes Artefakt fehlt oder unlesbar | z. B. `metrics/track_kennzahlen.parquet` weg/kaputt, Zeile da | betroffenes Panel `absence` `source_failed` mit eigenem deutschen Grund, übrige Panels `data`; Frontend rendert Gapbox nur für das betroffene Panel | Kein 500 |
| Ball nie erkannt | `team_kennzahlen.hinweis` gesetzt, `paesse`/`schuesse`/`ballbesitz_anteil` `null`, `ball_abdeckung_anteil = 0.0` | Team-Panel `data` mit „–"-Werten plus sichtbarem `hinweis`; Replay blendet den Ball-Marker durchgehend aus | Kein Fehler |
| Track ohne ableitbare Geschwindigkeit | `geschwindigkeit_schnitt_m_s`/`_spitze_m_s` `null` | Tabellenzellen zeigen „–", Zeile bleibt sortierbar (null sortiert konsistent ans Ende) | Kein Fehler |
| Ball zeitweise erkannt | `ball_abdeckung_anteil = 0.4` | Anteil an der Ballbesitz-Anzeige ausgewiesen; Replay zeigt den Ball nur in abgedeckten Frames | Kein Fehler |
| Positionen fehlen, Kennzahlen da | nur `positionen.parquet` weg | Positionen-Panel `absence`; Kennzahlen/Team `data`; Replay und Heatmaps als Gapbox, Tabelle rendert | Kein 500 |

</intent-contract>

## Code Map

- `api/src/squadvector_api/main.py` -- Vision-Endpoints (Z. 4048-4595), `get_vision_analyse` (Z. 4238) als Andockpunkt; `_analyse_oder_404` (Z. 4228), `_vision_response_meta` (Z. 3402), `_vision_config` (Z. 3384). `Absence` (Z. 297, codes `not_covered`/`below_threshold`/`source_failed`/`no_prediction`), Slot-Muster mit „genau eines von data/absence" (`StatistikenSlot` Z. 586, Builder `_statistiken_slot` Z. 1707). `ResponseMeta` (Z. 160), `VisionParameters` (Z. 154), `VisionTrackingParameters` (Z. 135). `_problem` (Z. 965), `_tracking_artefakte_fehlen` (Z. 3664, prüft die fünf Pflicht-Artefakte einzeln). `analyse_dir`/ID-Guard in `core.vision` (Z. 571).
- `core/src/squadvector_core/vision.py` -- Datei-Konstanten (Z. 27-61: `POSITIONEN_FILENAME`, `TRACK_KENNZAHLEN_FILENAME`, `TEAM_KENNZAHLEN_FILENAME`), `AggregationConfig` (Z. 183, Feld `sprint_min_geschwindigkeit_m_s`), `PITCH_LAENGE_M`/`PITCH_BREITE_M`.
- Artefakt-Schemas (aus 8.3, verifiziert; die drei von 8.4 gelesenen): `metrics/track_kennzahlen.parquet` Spalten `track_id, klasse, team, positionen, distanz_m, geschwindigkeit_schnitt_m_s, geschwindigkeit_spitze_m_s, sprints, verworfene_schritte, abdeckung`. `metrics/team_kennzahlen.json` `{frames_verarbeitet, frames_mit_ball, frames_mit_ballbesitz, ball_abdeckung_anteil, schuesse_ohne_team, teams:[{team, ballbesitz_anteil, ballbesitz_frames, paesse, schuesse}], hinweis}`. `calibration/positionen.parquet` Spalten `frame, zeit_s, track_id, klasse (spieler|ball), team, x_m, y_m, angriffsrichtung`. `quality/guete.json` wird von 8.4 nicht gelesen (Story 8.5).
- `api/openapi.json` + `web/src/lib/api/types.gen.ts` -- über `npm run codegen` aus den Pydantic-Modellen regeneriert; Drift-Gate in `web/scripts/check-drift.sh` bricht `npm run build` bei Abweichung.
- `api/tests/test_vision_api.py` -- `_bis_fertig` (Z. 813), `_schreibe_ergebnis` (Z. 799, schreibt Platzhalter-Bytes → für den echten Parser ungeeignet), `_bestandene_analyse` (Z. 768), `_zeile` (Z. 725), `kein_echter_job` (Z. 49). `conftest.py` `isolated_data_dir`.
- `web/src/app/video-analyse/analysen.tsx` -- `VideoAnalysen` (Z. 375), `AnalyseZeile` (Z. 188, heute ohne Navigation), Zustands-Rendering, `useVisionAnalysen`.
- `web/src/app/spiele/[gameId]/{page.tsx,spieldetail.tsx,aufstellungen-tab.tsx}` -- Vorlage für async-Detail-Route, `generateMetadata`, `params: Promise`, Slot-Absenz-Rendering (`aufstellungen-tab.tsx` Z. 242, Titel nach `absence.code`).
- `web/src/components/charts/pitch.tsx` -- `Spielfeldlinien` (Z. 276, SVG `viewBox 0 0 105 68`), aspect-Box `bg-pitch` (Z. 414), `xScale`/`yScale` (Z. 85, `scaleLinear`, y invertiert). Für Replay/Heatmap als Fläche zu extrahieren, `Pitch`-Verhalten bleibt unverändert.
- `web/src/components/charts/chart-basis.tsx` -- `ChartRahmen` (Z. 239), `SrOnlyDatentabelle` (Z. 194), `TeamLegende` (Z. 137, gefüllt/offen), `CHART_FARBEN` (Z. 20), `FokusTooltip` (Z. 85), `formatWert` (Z. 40).
- `web/src/lib/api/use-vision.ts` -- `VISION_QUERY_KEY` (Z. 33), `useVisionAnalysen` (Z. 39), `fetchApi` (`use-data.ts` Z. 31). `web/src/components/{empty-state,skeleton}.tsx` (Gapbox, Skeleton). Heat-Tokens `--color-heat-cold/cool/warm/hot` und `num`-Utility in `globals.css`.

## Tasks & Acceptance

**Execution:**

- [x] `api/src/squadvector_api/main.py` -- neuen Endpoint `GET /api/vision/analyses/{analyse_id}/ergebnis` (Handler `get_vision_analyse_ergebnis`) neben `get_vision_analyse` (Z. 4238) ergänzen. Response `{data: VisionErgebnisData, meta}` mit `VisionErgebnisData = {zustand, kennzahlen: Slot, team: Slot, positionen: Slot}`, jeder Slot mit dem bestehenden „genau eines von data/absence"-Validator. Parquet über `duckdb.read_parquet` lesen (kein polars), JSON direkt. Lese-Helfer je Artefakt (`_lies_track_kennzahlen`, `_lies_team_kennzahlen`, `_lies_positionen`), die bei fehlender/unlesbarer Datei `Absence(code="source_failed", erklaerung=<deutscher Grund>)` liefern statt zu werfen; bei `zustand ≠ tracking_fertig` alle Panels `Absence(code="not_covered", ...)`. `_analyse_oder_404` für die Store-Zeile. Rationale: ein Endpoint, drei Slots, spiegelt das 8.3-Artefakt-Layout und hält den Absenz-Vertrag pro Panel. -- Personenbezug: keine ID/Nummer/Name in die Response.
- [x] `api/src/squadvector_api/main.py` -- `VisionParameters` (Z. 154) um ein `aggregation`-Submodell erweitern, das `AggregationConfig` spiegelt (mindestens `sprint_min_geschwindigkeit_m_s`, `pass_min_distanz_m`, `schuss_min_geschwindigkeit_m_s`), und in `_vision_response_meta` (Z. 3402) aus `config.aggregation` befüllen. Rationale: die Sprint-Schwelle und die Heuristik-Parameter müssen als `meta.parameters` ans Frontend, ohne Hardcoding (AR-13, UX-DR15).
- [x] `api/openapi.json` und `web/src/lib/api/types.gen.ts` -- nach den Modell-Änderungen `npm run codegen` laufen lassen und beide generierten Dateien committen. Ohne diesen Schritt bricht das Drift-Gate in `npm run build`.
- [x] `api/tests/test_vision_api.py` -- neuen Helfer `_schreibe_echte_ergebnisse(data_dir, analyse_id, *, ohne=(), kaputt=())` ergänzen, der echte Parquet-Dateien (über `duckdb` `COPY ... TO ... (FORMAT PARQUET)` oder `pyarrow`, was bereits verfügbar ist) mit den 8.3-Spalten und valide JSON-Artefakte schreibt, `ohne` lässt Artefakte weg, `kaputt` schreibt ungültige Bytes. Tests: (1) fertige Analyse → 200, alle drei Slots `data` mit den erwarteten Feldern; (2) je Pflicht-Artefakt ein Fall `ohne=`/`kaputt=` → betroffener Slot `absence` `source_failed`, übrige `data`, kein 500; (3) `zustand ≠ tracking_fertig` → alle Slots `absence` `not_covered`; (4) unbekannte ID → 404 problem+json; (5) `team_kennzahlen` mit `hinweis` und `null`-Werten → Slot `data` mit `null` durchgereicht, nicht 0; (6) `meta.parameters.aggregation.sprint_min_geschwindigkeit_m_s == 5.5`. Deckt die I/O-Matrix ab.
- [x] `web/src/lib/api/use-vision.ts` -- Hook `useVisionErgebnis(analyseId)` (`useQuery`, Key `[...VISION_QUERY_KEY, "ergebnis", analyseId]`, kein Polling, `enabled` nur bei vorhandener ID) über `fetchApi<...>` gegen den neuen Endpoint ergänzen. Nutzer-Store-Ressource, keyt ohne `snapshot_id`.
- [x] `web/src/components/charts/pitch.tsx` -- die Spielfeld-Fläche (aspect-Box `bg-pitch` + `Spielfeldlinien` + `xScale`/`yScale`) als wiederverwendbaren Baustein `PitchFlaeche` exportieren, den Replay und Heatmap als Untergrund und Koordinaten-Projektion nutzen. `Pitch` selbst baut danach auf `PitchFlaeche` auf und verhält sich unverändert (chirurgische Extraktion, kein Verhaltens-Umbau).
- [x] `web/src/components/charts/feld-heatmap.tsx` -- NEU. Chart-Layer-Primitive `FeldHeatmap({punkte, ariaLabel, legende?, tabelle})`: bint die (x_m, y_m)-Punkte auf ein Pitch-Gitter, rendert die Dichte auf einem Canvas über `PitchFlaeche` helligkeitsmonoton mit den `--color-heat-*`-Tokens, zeichnet eine Verlaufs-Legende und eine 1px-Konturlinie der hot-Zone (Zellen über einem Dichte-Quantil), umschlossen von `ChartRahmen` mit `aria-label` und `SrOnlyDatentabelle` (z. B. Dichte je Feldzone). Wiederverwendet je Track und je Team. Rationale: UX-DR11/DR12, D3-Scales plus Canvas zentral, kein Direkt-Import im Feature-Code.
- [x] `web/src/components/charts/feld-replay.tsx` -- NEU. Chart-Layer-Komponente `FeldReplay({frames, teams})`: 2D-Feld-Replay über `PitchFlaeche`, Spieler-Marker als Kreise mit zweikanaligem Team-Encoding (Team A gefüllt `accent`, Team B offen mit Stroke) plus `TeamLegende`, Ball als eigener Marker der in Frames ohne Ball-Position ausgeblendet wird. Transportsteuerung Play/Pause, Scrubbing (Range-Input) und Geschwindigkeitsstufen, Fortschritt per `requestAnimationFrame`, tastaturbedienbar (Leertaste Play/Pause, Pfeile Frame-Schritt). Startet nie automatisch. Marker über `x/y`→Prozent via den Pitch-Scales positioniert (DOM-Marker nach dem Muster von `SpielerMarker`, keine Koordinaten-Umrechnung). Rationale: UX-DR13, AR-14, AR-11.
- [x] `web/src/app/video-analyse/[analyseId]/page.tsx` -- NEU. Async Server-Komponente nach dem Muster von `spiele/[gameId]/page.tsx`: `params: Promise<{analyseId}>`, `generateMetadata`, delegiert an die Client-Komponente `Ergebnisansicht`.
- [x] `web/src/app/video-analyse/[analyseId]/ergebnisansicht.tsx` -- NEU. Client-Komponente, lädt über `useVisionErgebnis`. Rendert: (a) Kopf mit Analyse-Status; bei `zustand ≠ tracking_fertig` den Lauf-Status plus Neustart-Affordanz statt der Panels. (b) sortierbare Kennzahlen-Tabelle (handgerollt, `useState` für Sortier-Spalte/Richtung, `<th>`-Buttons mit `aria-sort`, Zahlen rechtsbündig `num`/tabular-nums, `null` als „–"); Sprint-Spaltenkopf mit Tooltip aus `meta.parameters.aggregation.sprint_min_geschwindigkeit_m_s`. (c) Ballbesitz-/Ereignis-Panel je Team mit sichtbarem Heuristik-Tag an Pass- und Schuss-Zählung und ausgewiesenem `ball_abdeckung_anteil` plus `hinweis`. (d) Heatmaps je Track und Team über `FeldHeatmap`. (e) `FeldReplay`. Jedes Panel behandelt seine `absence` eigenständig (Gapbox über `EmptyState`, Titel nach `absence.code`), Cold-Load als `Skeleton` in Ziel-Geometrie. Rationale: eine Ansicht, pro Panel unabhängige Absenz, keine Berechnung.
- [x] `web/src/app/video-analyse/analysen.tsx` -- `AnalyseZeile` (Z. 188) für Analysen im Zustand `tracking_fertig` einen Link „Ergebnisse öffnen" auf `/video-analyse/{analyse_id}` ergänzen, tastaturfokussierbar. Rationale: ohne Einstieg ist die neue Route unerreichbar.

**Acceptance Criteria:**

- Given eine abgeschlossene Analyse, when der Trainer die Ergebnisansicht öffnet, then zeigt eine sortierbare Tabelle je anonymem Track Distanz, Durchschnitts- und Spitzengeschwindigkeit sowie Sprint-Anzahl, jede Zahl rechtsbündig in Mono mit tabular-nums, mit `aria-sort` auf den Spaltenköpfen, und die Sprint-Schwelle wird per Tooltip aus `meta.parameters` erklärt.
- Given die Ergebnisansicht, when Ballbesitz und Ereignisse angezeigt werden, then erscheinen Ballbesitz je Team plus die Zählungen erkannter Pässe und Schüsse mit sichtbarem Heuristik-Tag, und der vom Ball-Tracking abgedeckte Anteil der Spielzeit wird an der Ballbesitz-Anzeige ausgewiesen.
- Given vorhandene Positionsdaten, when das 2D-Feld-Replay dargestellt wird, then startet es nie automatisch, bietet Play/Pause, Scrubbing und Geschwindigkeitsstufen tastaturbedienbar über Leertaste und Pfeiltasten, die Spieler-Marker sind Kreise mit zweikanaligem Team-Encoding plus Legende im kanonischen Koordinatensystem, und der Ball rendert als eigener Marker und wird in Zeiträumen ohne erkannten Ball ausgeblendet.
- Given die Ergebnisansicht, when Heatmaps angezeigt werden, then gibt es Heatmaps je Track und je Team über die zentrale Chart-Schicht ohne Direkt-Import von d3/recharts im Feature-Code, helligkeitsmonoton mit Verlaufs-Legende und 1px-Konturlinie der hot-Zone, jeweils mit `aria-label` und zugänglicher Datentabelle.
- Given Metadaten im Nutzer-Store, aber fehlende Artefakt-Dateien unter `data/cv/<analyse-id>/`, when die Ergebnisansicht angefragt wird, then liefert die API 200 mit typisierter Absenz und deutschem Erklärtext statt 500, und das Frontend rendert die betroffenen Panels als Gapbox.
- Given ein abgeschlossener Lauf, when API und App neu gestartet werden, then liest der Endpoint die Artefakte erneut von der Platte und die Ergebnisansicht ist wieder aufrufbar.
- Given die Artefakte und die Response, when sie auf Personenbezug geprüft werden, then trägt keine Antwort und keine Artefakt-Datei eine `player_id`, Trikotnummer oder einen Namen; das Team-Encoding nutzt generische Bezeichnungen plus Legende.

## Review Triage Log

### 2026-07-24 — Review pass
- intent_gap: 0
- bad_spec: 0
- patch: 8: (high 0, medium 2, low 6)
- defer: 0
- reject: 7
- addressed_findings:
  - `[medium]` `[patch]` Ball-Track (`klasse === "ball"`) erschien als reine „–"-Zeile in der Spieler-Kennzahlen-Tabelle. `KennzahlenTabelle` filtert jetzt auf `klasse === "spieler"`; die API spiegelt weiterhin alle Track-Zeilen (Trennung Daten/Darstellung).
  - `[medium]` `[patch]` Sprint-Schwelle nur über nativen `title`-Tooltip erklärt, unzuverlässig bei Tastatur-Fokus und Touch. Ersetzt durch die vorhandene `FokusTooltip`-Komponente (Fokus plus Hover plus Escape, WCAG 1.4.13).
  - `[low]` `[patch]` Replay-Team-Mapping kollidierte: `p.team === null` konnte mit einem `null`-teamA (kein Team erkannt) matchen und alle Marker als Team A färben. `gruppiereFrames` guardt jetzt `p.team === null` explizit auf neutral.
  - `[low]` `[patch]` Test-Fixtures trugen Anzeige-Labels „Team A"/„Team B" statt der realen Cluster-Ids „a"/„b" der Pipeline; die Frontend-Annahme `t.team === "a"` blieb ungeprüft. Fixtures und Assertions auf „a"/„b" korrigiert.
  - `[low]` `[patch]` Test koppelte die Sprint-Schwelle (5.5) mit der Schnittgeschwindigkeit von Track 1 (ebenfalls 5.5), was eine Vertauschung im Meta-Wiring maskiert hätte. Track-1-Speed auf 6.3 entkoppelt.
  - `[low]` `[patch]` `aria-live`-Sortieransage nannte den Maschinen-Key (`geschwindigkeit_schnitt_m_s`) statt des deutschen Spaltenlabels. `SORT_LABEL`-Map ergänzt, Ansage nutzt das Label.
  - `[low]` `[patch]` Gültige aber leere Artefakte (0-Zeilen-Parquet) rendern stumme leere Panels. Leerzustands-Guards für Kennzahlen-Tabelle, Heatmap- und Replay-Panel ergänzt (EmptyState statt Kopf-ohne-Zeilen bzw. „Frame 0 von 0").
  - `[low]` `[patch]` Nicht-fertiger Lauf (nur per Direkt-URL erreichbar) zeigte einen generischen Text statt des konkreten Zustands. `NICHT_FERTIG_TITEL`-Map unterscheidet jetzt läuft/abgebrochen/fehlgeschlagen; voller Grund plus Neustart bleibt in der Liste.
- rejected (nicht dieser Story zuzurechnen oder Rauschen): zwei divergierende Team-Label-Strategien (auf realen „a"/„b"-Daten deckungsgleich), `schuesse_ohne_team` nicht angezeigt (AC verlangt es nicht), `source_failed` als 200 ohne Panel-Retry (Absenz-Vertrag AR-7 by design), voller Positions-Stream ohne Ausdünnung (bereits als ponytail-Schuld in den Design Notes), Heatmap-Observer-Fan-out (verfrüht für ein lokales Werkzeug, Panels re-rendern nicht auf Tabellen-Sortierung), `generateMetadata`-Zweitrequest (spiegelt das bestehende Spiele-Detail-Muster), dreifacher Slot-Validator (entspricht dem bestehenden `StatistikenSlot`-Stil).

### 2026-07-24 — Review pass (Follow-up)
- intent_gap: 0
- bad_spec: 0
- patch: 1: (high 0, medium 0, low 1)
- defer: 0
- reject: 12
- addressed_findings:
  - `[low]` `[patch]` Play/Leertaste am letzten Frame war eine tote Affordanz: die Wiedergabe lief kurz weiter und pausierte sofort wieder am `maxIndex`, ohne sichtbaren Effekt. Neuer gemeinsamer `umschalten()`-Handler (Button plus Leertaste) startet die Wiedergabe am Ende jetzt wieder von Frame 0.
- rejected (Rauschen, Degenerationsfälle oder bereits im Erst-Review verworfen):
  - Team-Label-Divergenz nur bei einem Ein-Cluster-„b"-Lauf (auf realen a/b-Zwei-Team-Daten deckungsgleich; im Erst-Review bereits als kosmetisch verworfen).
  - Heatmap-Fan-out ohne Track-Cap (Spec verlangt Heatmaps je Track, lokales Werkzeug; im Erst-Review verworfen).
  - `retry: 1` auch bei 4xx (entspricht der bestehenden Hook-Konvention `useVisionAnalysen`, eine Extra-Anfrage bei 404).
  - Replay-Legende nennt beide Teams (kosmetisch, nur im Ein-Cluster-Degenerationsfall sichtbar).
  - Ballbesitz-Rundung auf 0 Nachkommastellen (bewusst, 50/50-Illusion bei Grenzwerten für ein Scouting-Werkzeug tolerierbar).
  - Dünne Heatmap wirkt uniform „hot" (Pro-Heatmap-Normalisierung ist eine bewusste Darstellungsentscheidung).
  - `import duckdb` im Stdlib-Block des Tests plus untypisiertes `data_dir` (kein ruff-/isort- oder Typecheck-Gate im Projekt, rein kosmetisch).
  - `generateMetadata`-Zweitrequest (vom Reviewer selbst als „kein Defekt" markiert, spiegelt das Spiele-Detail-Muster).
  - Null-Koordinaten in Heatmap/Zonen-Tabelle (`binne`/`zonenTabelle` überspringen `null` bereits, `max === 0` zeichnet leer statt zu crashen).
  - Positions-Zeile mit `klasse` ungleich `ball`/`spieler` (das 8.3-Schema garantiert `spieler|ball`, defensiv-spekulativ).
  - NaN statt `null` in einer Kennzahl (8.3 persistiert `null`, kein Beleg für NaN-Ausgabe; spekulativ).

## Design Notes

**Ein Endpoint, drei Slots.** Kennzahlen, Team und Positionen liegen in getrennten 8.3-Artefakten mit je eigener Absenz-Möglichkeit. Ein Endpoint mit drei `data|absence`-Slots spiegelt das genau und hält den Absenz-Vertrag pro Panel, statt drei Requests oder ein alles-oder-nichts-Objekt. Die Positionen sind der größte Slot (Frame-Zeilen je Track); für ein lokales Desktop-Werkzeug wird der Stream einmal geladen und von TanStack Query gecacht, Replay und Heatmaps teilen sich ihn. `ponytail: voller Positions-Stream; serverseitig nach Frame gruppieren oder ausdünnen, falls die Payload auf langem Material spürbar bremst`.

**Handgerollte Tabelle statt TanStack Table.** Die Epic-UX nennt „TanStack Table headless", das AC verlangt aber nur sortierbare Spalten, `aria-sort` und tabular-nums. Für eine einzige Tabelle mit vier numerischen Spalten ist `useState` plus `[...zeilen].sort()` plus `aria-sort` kürzer und zieht kein neues Web-Dependency. Bewusste Abweichung von der Implementierungs-Empfehlung, das AC bleibt vollständig erfüllt.

**Binning ist Visualisierung, kein Nachrechnen.** Die „rechnet nichts nach"-Regel meint die Metriken (Distanz, Geschwindigkeit, Ballbesitz, Pässe, Schüsse), die unverändert aus 8.3 kommen. Ein 2D-Histogramm der persistierten Positionen für die Heatmap und die Gruppierung nach Frame fürs Replay sind reine Darstellung derselben Rohpositionen und liegen bewusst im Frontend über der Chart-Schicht (UX).

**Parquet über duckdb.** Die API liest heute kein Parquet, hängt aber bereits an `duckdb`. Der Ergebnis-Endpoint liest die zwei Parquet-Artefakte über `duckdb.read_parquet`, nicht über polars, das kein API-Dependency ist und AD-6 unnötig belasten würde. Die Test-Artefakte müssen echtes Parquet sein; die Platzhalter-Bytes aus `_schreibe_ergebnis` reichen für einen echten Parser nicht.

**Pitch-Fläche extrahieren, Pitch nicht umbauen.** `Pitch` ist auf zwei Startelf-Listen zugeschnitten. Replay und Heatmap brauchen nur die Spielfeld-Fläche plus die Meter→Prozent-Scales. Diese Fläche wird als `PitchFlaeche` herausgezogen und von `Pitch` weiter genutzt, sodass das bestehende Verhalten unverändert bleibt und der Untergrund einmal existiert statt dupliziert.

## Verification

**Commands:**
- `uv run --package squadvector_api pytest api/` -- erwartet: alle Tests grün, Zahl mindestens auf dem Stand von 229, neue Ergebnis-Endpoint-Tests inklusive.
- `cd web && npm run codegen` -- erwartet: `api/openapi.json` und `web/src/lib/api/types.gen.ts` neu generiert und committet.
- `cd web && npm run build` -- erwartet: Drift-Check ohne Befund, Build Exit 0.
- `grep -rEn "from \"(d3|recharts)" web/src/app/video-analyse` -- erwartet: keine Treffer (Feature-Code importiert keine Viz-Lib direkt).
- `grep -rEn "import (torch|cv2|scipy|transformers|trackers)" api/src core/src` -- erwartet: keine Treffer (AD-6).
- `grep -rn "5\.5" web/src/app/video-analyse` -- erwartet: kein Sprint-Schwellen-Literal, der Wert kommt aus `meta.parameters`.

**Manual checks (if no CLI):**
- `web/` hat weiterhin keinen Test-Runner (deferred). Kennzahlen-Tabelle, Ballbesitz-Panel, Heatmaps und Replay werden im laufenden `scripts/dev.sh` gegen eine fertige Analyse gesichtet: Sortierung mit `aria-sort` angesagt, `null` als „–", Replay startet nicht von selbst und ist per Leertaste/Pfeilen bedienbar, Ball blendet in ball-losen Frames aus, Heatmap trägt Verlaufs-Legende und zugängliche Datentabelle.
- Response von `GET /api/vision/analyses/<id>/ergebnis` nach einem echten Lauf: drei Slots als `data`, `meta.parameters.aggregation` gefüllt, keine Personen-ID-Felder.

## Auto Run Result

Status: done

**Zusammenfassung.** Folge-Review der bereits abgeschlossenen Story 8.4 (Lese-Endpoint, Ergebnisansicht, Heatmaps, 2D-Replay). Zwei adversariale Reviewer (Blind Hunter, Edge Case Hunter) auf dem Diff seit `4ef152e`. Alle Befunde gegen den echten Code verifiziert. Ein Low-Befund gepatcht, zwölf als Rauschen, Degenerationsfälle oder bereits im Erst-Review verworfene Punkte abgewiesen. Keine `intent_gap`- oder `bad_spec`-Befunde, keine Deferrals.

**Geänderte Dateien:**
- `web/src/components/charts/feld-replay.tsx` — gemeinsamer `umschalten()`-Handler; Play/Leertaste startet die Wiedergabe am letzten Frame wieder von vorn statt tot zu laufen.

**Befund-Aufschlüsselung:**
- Patches angewandt: 1 (low) — Play-am-Ende-Affordanz im Replay.
- Deferrals: 0.
- Abgewiesen: 12 (Team-Label-Divergenz nur im Ein-Cluster-Degenerationsfall, Heatmap-Fan-out, `retry: 1` bei 4xx als Konvention, Replay-Legende, Ballbesitz-Rundung, dünne Heatmap-Normalisierung, Import-Reihenfolge/untypisiertes `data_dir` ohne Lint-Gate, `generateMetadata`-Zweitrequest, Null-Koordinaten bereits behandelt, `klasse`-Schema-Garantie, spekulativer NaN-Fall).

**Verifikation:**
- `cd web && npm run build` — Exit 0. Drift-Check ok (OpenAPI und generierte Typen aktuell), TypeScript ok, Route `/video-analyse/[analyseId]` erzeugt.
- Der Patch ist ein in sich geschlossener Handler-Refactor ohne Typ- oder API-Änderung, nur die Replay-Komponente ist betroffen.

**Restrisiken:** Keine für das Zielszenario. Die abgewiesenen Team-Label- und Legenden-Befunde treten nur bei einem entarteten Ein-Cluster-Lauf auf, auf realen Zwei-Team-Daten sind alle Mappings deckungsgleich.

**Follow-up-Review empfohlen:** nein — ein einzelner lokaler Low-Fix.

