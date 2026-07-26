---
title: 'Story 8.6: Messbasis und physikalischer Plausibilitäts-Filter'
type: 'feature'
created: '2026-07-26'
status: 'ready-for-dev'
review_loop_iteration: 0
followup_review_recommended: false
baseline_revision: 'e859de67fadcdbcc646440fa155241d6e0c9702a'
context: []
warnings: [oversized, multiple-goals]
---

<intent-contract>

## Intent

**Problem:** Bei 273,6 ID-Wechseln je Spieler je 10 Minuten lebt eine Identität rund 2,2 Sekunden. Jeder Identitätssprung fällt heute als Positionssprung in dieselbe Aggregation: `track_kennzahlen` glättet über die ganze Track-Zeile hinweg, überbrückt Frame-Lücken mit der Luftlinie und kennt nur einen Geschwindigkeits-Deckel, keine Beschleunigungs-Grenze. Vergleichbare Verfahren überschätzen die Sprintzahl ohne diesen Filter um 26,29 bis 53,62 Prozent (MIDAS, arXiv:2408.10878, Abschnitt 5.1). Parallel fehlen drei Größen, an denen jede Folgeentscheidung von Epic 8 hängt und die nie gemessen wurden.

**Approach:** `track_kennzahlen` rechnet fragmentweise statt trackweise: eine Frame-Lücke bricht das Fragment, es wird nichts über die Grenze hinweg geglättet, differenziert oder summiert. Innerhalb eines Fragments verwirft ein Plausibilitäts-Gate jeden Schritt über der Geschwindigkeits- ODER Beschleunigungs-Grenze aus `configs/domain.yaml`, ohne ihn zu ersetzen. Die Glättung wird Savitzky-Golay (Fenster und Ordnung aus der Config), damit Spitzengeschwindigkeit und Sprint-Episoden nicht wegmitteln. Dazu kommt ein neues Pipeline-Kommando `cv-messbasis`, das über dieselbe Referenzstrecke wie die bestehenden Gates drei Befund-Artefakte erzeugt.

## Boundaries & Constraints

**Always:**
- Alle Grenzen und Fenster kommen aus `vision.aggregation` in `configs/domain.yaml` und fließen über `meta.parameters` aus (AR-13). **Reihenfolge zwingend: erst der Config-Key, dann das Loader-Feld** — ein Loader, der einen fehlenden Schlüssel liest, bricht `load_vision_config` und damit jeden Vision-Pfad.
- Genau eine Quelle je Schwelle. `max_geschwindigkeit_m_s` und `glaettung_fenster_frames` liegen bereits unter `vision.aggregation`; die neuen Werte kommen daneben, **nicht** in eine zweite `plausibilitaet`-Sektion.
- Ein verworfener Schritt wird verworfen: weder 0 noch Interpolation, weder als Distanz noch als Sprint (AR-11). Seine Zahl je Track steht in der bestehenden Spalte `verworfene_schritte`.
- Schritte ohne messbare Zeitdifferenz (`zeit_s` null) bleiben "nicht bewertbar" und zählen weiterhin **nicht** als verworfen. Die Unterscheidung existiert heute und bleibt.
- Die Befund-Artefakte lesen aus den GSR-Annotationen ausschließlich `track_id`, `bbox_image`, Rolle und Team. `player_id` und Trikotnummer werden nicht gelesen und erscheinen in keinem Artefakt (AR-5, AD-3).
- `messbasis.py` ist ein Mess-Werkzeug ohne Job-Rahmen, wie `auswahl_gate.py` und `heuristik_gate.py`: kein `JobRunner`, kein Server, kein Schreiben nach `data/cv/`. Schwere Importe (cv2, torch, numpy, polars, supervision) erst im Aufruf, nie auf Modulebene (AD-6).
- `core` bleibt frei von cv2/torch/scipy. `vision_aggregation.py` wird von der API zur Lesezeit importiert (Story 8.5).

**Block If:**
- Die Kalibrierung des Referenz-Segments schlägt fehl (`KalibrierungFehlt`) — dann ist Befund 2 und 3 nicht messbar und der Lauf endet mit deutschem Klartext-Grund statt mit einer geschätzten Zahl.
- Die GSR-Annotation trägt kein Team-Attribut — dann ist Befund 3 ungemessen und wird ausdrücklich als ungemessen berichtet, nicht als 0.

**Never:**
- Kein Umbau der Ereignis-Heuristik. `erkenne_ereignisse`, `_besitz`, `_pass_ereignisse`, `_schuss_ereignisse` rechnen auf rohen Positionen und bleiben unangetastet — die gemessenen Werte in `vision.heuristik_guete` bleiben damit gültig, das 8.3B-Gate wird **nicht** neu gefahren.
- Keine Änderung an `TRACK_KENNZAHLEN_SPALTEN`, `POSITIONEN_SPALTEN` oder `TRACKS_SPALTEN` (API-Leser hängen daran).
- Keine neue Runtime-Dependency in `core` oder `api`. `scipy` ist Pipeline-Dependency und darf im Pipeline-Test verwendet werden, nicht im Produktivpfad von `core`.
- Keine UI, kein API-Endpoint, kein Verweigerungs-Pfad — das ist Story 8.7.
- Kein Detektor-Nachtraining, keine metrische Assoziation, keine Ball-Sonde (8.8 bis 8.10).

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Lückenlose Bahn, plausibles Tempo | Track, Frames 0..9 lückenlos, 2 m/s | Distanz = Summe der Schritte, `verworfene_schritte` = 0, Sprints wie bisher | Kein Fehler |
| Lücke mit Sprung | Frames 0..4, dann Frames 40..44, Fußpunkt 18 m weiter | Die Luftlinie über die Lücke zählt **nicht** zur Distanz; zwei Fragmente, jedes für sich gerechnet | Kein Fehler |
| Unplausible Geschwindigkeit | Schritt innerhalb eines Fragments mit `tempo > max_geschwindigkeit_m_s` | Schritt verworfen, nicht in Distanz/Spitze/Sprint, `verworfene_schritte` += 1 | Kein Fehler |
| Unplausible Beschleunigung | Schritt mit plausiblem Tempo, aber `|Δtempo/Δt| > max_beschleunigung_m_s2` | Schritt verworfen und gezählt wie oben | Kein Fehler |
| Fragment kürzer als Glättungs-Fenster | Fragment mit 3 Positionen, Fenster 9 | Fenster auf die größte ungerade Länge ≤ Fragmentlänge gekürzt; ist sie ≤ Ordnung, bleibt das Fragment ungeglättet | Kein Fehler |
| Sprint über eine Fragmentgrenze | Schnelle Episode endet an der Lücke, geht danach weiter | Jedes Fragment zählt seine eigenen Episoden; nichts wird über die Grenze fortgeschrieben | Kein Fehler |
| Track mit einer Position | Eine Zeile | Distanz 0.0, Geschwindigkeiten null, Sprints 0, `verworfene_schritte` 0 (bestehendes Verhalten) | Kein Fehler |
| `cv-messbasis`, Video oder GSR fehlt | Pfad existiert nicht | Exit 2, deutsche Klartext-Meldung, kein Artefakt | Exit 2 |
| `cv-messbasis`, Kalibrierung scheitert | Zu wenige Korrespondenzen | Exit 2 mit dem Grund aus `KalibrierungFehlt`, Befund 1 bleibt trotzdem geschrieben, wenn er vorher fertig war | Exit 2 |
| `cv-messbasis`, GSR ohne Team-Attribut | Annotationen ohne `attributes.team` | Befund 3 schreibt `trefferquote: null` plus `status: "ungemessen"` mit deutschem Grund, nie 0 | Kein Fehler |

</intent-contract>

## Code Map

- `core/src/squadvector_core/vision_aggregation.py` -- `_glaette` (Z. 126, zentrierter gleitender Mittelwert, wird ersetzt), `_sprints` (Z. 139, Episoden-Zählung), `track_kennzahlen` (Z. 162, Gruppierung `group_by(["track_id"])`, Geschwindigkeits-Deckel Z. 213, `verworfene_schritte` Z. 227), `_kennzahlen_schema` (Z. 81), `TRACK_KENNZAHLEN_SPALTEN` (Z. 53). Unangetastet ab Z. 233 (Team-Kennzahlen, Ereignis-Heuristik).
- `core/src/squadvector_core/vision.py` -- `AggregationConfig` (Z. 187), `_load_aggregation` (Z. 444, Guard "Fenster ungerade" Z. 448, Guard "Sprint < Deckel" Z. 456), `_ganzzahl` (Z. 271), `_zahl` (Z. 262).
- `configs/domain.yaml` -- `vision.aggregation` (Z. 667-686), `vision.tracking.frame_schritt` (Z. 595), `vision.auswahl_gate.berichtete_kennzahlen` (Z. 572).
- `pipeline/src/squadvector_pipeline/vision/kennzahlen.py` -- Fassade, re-exportiert die Kern-Symbole (Z. 18-39). `positionen()` (Z. 61) bleibt der einzige cv2-Nutzer.
- `pipeline/src/squadvector_pipeline/vision/heuristik_gate.py` -- `_tracks_aus_video` (Z. 131-254): Detektion mit Rasenmaske und Lab-Farben, `_teams`, `_tracke` für Spieler und Ball, liefert `(tracks, verarbeitet, fps)` — **die fertige Harness für Befund 1 und 3, wiederverwenden statt nachbauen**. `_erkenne_ereignisse_aus_video` (Z. 257) zeigt die Kette bis `positionen`. `_markdown`/`_schreibe`-Muster für md+json (Z. 317 ff.).
- `pipeline/src/squadvector_pipeline/vision/auswahl_gate.py` -- `_gsr_bilder` (Z. 130), `_gsr_annotationen` (Z. 177, liest bewusst nur track_id/box/Rolle), `_gsr_klasse` (Z. 122), `angleichung` (Z. 218), `_pitch_polygon` (Z. 389), `_im_polygon` (Z. 449), `_fusspunkt` (Z. 267), `_zuordnen_fusspunkt` (Z. 272, Greedy 1:1 über Fußpunkt-Distanz, Radius aus `auswahl_gate.fusspunkt_radius_px`), `bewerte_tracks` (Z. 334, Verlaufs-Aufbau GT-Track → Folge der Vorhersage-IDs — Vorlage für die Fragmentlängen), `_schreibe_ausgabe` (Z. 915, .md + .json unter normalisiertem Pfad), `_hardware` (Z. 523), `run_auswahl_gate` (Z. 937, Seeds/Determinismus Z. 953-969, Segment-Abgrenzung Z. 977-1013).
- `pipeline/src/squadvector_pipeline/vision/kalibrierung.py` -- `sammle_linienpunkte` (Z. 77), `fitte_homographie` (Z. 262, liefert `(matrix, korrespondenzen)` mit Korrespondenz = `((bild_x, bild_y), (pitch_x, pitch_y))`), `fitte_segmente` (Z. 325), `_projiziere(..., klemmen=False)` (Z. 417, ungeklemmt — für den ehrlichen Fehler), `reprojektionsfehler` (Z. 444, Mittelwert; Befund 2 braucht die Einzelwerte), `KalibrierungFehlt` (Z. 66).
- `pipeline/src/squadvector_pipeline/vision/tracking.py` -- `_teams` (Z. 690, k-Means über Torso-Farben, Labels `a`/`b` lexikografisch stabilisiert), `TRACKS_SPALTEN` (Z. 131), `KLASSE_SPIELER`/`KLASSE_BALL` (Z. 116).
- `pipeline/src/squadvector_pipeline/cli.py` -- Subparser-Muster `cv-heuristik-gate` (Z. 230-257), Dispatch (Z. 992-994), `_cmd_cv_heuristik_gate` (Z. 840, lokale Schwer-Importe, `_resolve_data_dir`, `load_vision_config`).
- `pipeline/tests/test_vision_kennzahlen.py` -- `_bahn` (Z. 55, erzeugt lückenlose Frames, `start`-Parameter für ein zweites Fragment), `_zeile`/`_positionen` (Z. 30/44), `_config(**aggregation)` (Z. 22, `dataclasses.replace` auf `AggregationConfig`).
- `pipeline/tests/test_vision_preflight.py` -- `vision_config(**overrides)` (Z. 39): baut die volle `VisionConfig`-Dataclass, **muss die neuen Aggregations-Felder tragen**, sonst bricht jeder Vision-Pipeline-Test.
- `core/tests/test_vision.py` -- `_GUT`-YAML (`vision.aggregation` Z. 61-72), `_AGGREGATION_SCHLUESSEL` (Z. 330, parametrisiert die Pflichtschlüssel-Tests Z. 373-383), `test_load_vision_config_reads_kalibrierung_aggregation_und_guete` (Z. 354), `test_repo_domain_yaml_carries_vision_*` (Z. 240 ff., prüft die echte Repo-Config).
- `studie/implementation-artifacts/befunde-cv-genauigkeit-2026-07-26.md` -- Messgrundlage und Herleitung jeder Zahl in dieser Story.

## Tasks & Acceptance

**Execution:**
- [ ] `configs/domain.yaml` -- `vision.aggregation`: `glaettung_fenster_frames` 5 → 9, neu `glaettung_ordnung: 2`, neu `max_beschleunigung_m_s2: 8.0`. Kommentar nennt MIDAS (arXiv:2408.10878, Abschnitt 5.1) als Beleg und den Grund für Savitzky-Golay statt gleitendem Mittel: ein Mittelwert schneidet genau die Spitzen weg, die Spitzengeschwindigkeit und Sprint-Zählung tragen. Keine zweite `plausibilitaet`-Sektion (AR-13).
- [ ] `core/src/squadvector_core/vision.py` -- `AggregationConfig` um `glaettung_ordnung: int` und `max_beschleunigung_m_s2: float`; `_load_aggregation` liest beide, plus Guard `glaettung_ordnung < glaettung_fenster_frames` mit deutscher Klartext-Meldung (eine Ordnung ≥ Fenster hat keine Lösung und der Fit entgleist).
- [ ] `core/src/squadvector_core/vision_aggregation.py` -- (a) `_glaette` → `_savgol(werte, fenster, ordnung, np)`: Savitzky-Golay, reines numpy, Rand wie `scipy.signal.savgol_filter(mode="interp")` (das über das Randfenster gefittete Polynom an der Randstelle ausgewertet). Fenster wird auf die größte ungerade Länge ≤ Reihenlänge gekürzt; ist sie ≤ Ordnung oder < 3, bleibt die Reihe unverändert. (b) Neu `_fragmente(frames, frame_schritt)`: Indexgrenzen der maximalen Läufe, in denen die Frame-Differenz genau `frame_schritt` beträgt. (c) `track_kennzahlen` rechnet je Fragment: glätten, differenzieren, Plausibilitäts-Gate (`tempo > max_geschwindigkeit_m_s` ODER `|Δtempo/Δt| > max_beschleunigung_m_s2`), Distanz und gehaltene Zeit summieren, `_sprints` je Fragment aufrufen und die Episoden addieren. Über eine Fragmentgrenze wird nichts gerechnet — die Luftlinie einer Lücke entsteht gar nicht erst. Spitze = Maximum über alle gehaltenen Schritte aller Fragmente, `verworfene_schritte` = Summe. `frame_schritt` kommt aus `config.tracking`, die Signatur bleibt unverändert.
- [ ] `pipeline/src/squadvector_pipeline/vision/kennzahlen.py` -- Re-Export-Liste an die neuen Symbolnamen anpassen (`_savgol`, `_fragmente` statt `_glaette`), sonst chirurgisch unverändert.
- [ ] `pipeline/src/squadvector_pipeline/vision/messbasis.py` -- NEU. `run_messbasis(data_dir, config, *, video, gsr, minuten, ausgabe) -> int` nach dem Muster von `run_auswahl_gate`: Seeds setzen, Segment über fps und `--minuten` abgrenzen, GSR-Bilder/Annotationen und Pitch-Polygon über die Loader aus `auswahl_gate` laden, `angleichung` anwenden. Reihenfolge bewusst **Befund 2 zuerst** (braucht keine Detektion, ist in Minuten fertig), danach ein einziger Detektions-/Tracking-Durchlauf über `heuristik_gate._tracks_aus_video` für Befund 1 und 3. Jedes Artefakt wird geschrieben, sobald es fertig ist. Exit-Codes wie `run_auswahl_gate`: 0 erfolgreich, 2 Aufruf- oder Materialfehler.
  - **Befund 1 (`<ausgabe>-fragmentlaengen.md/.json`):** je GT-Spieler-Track die Folge der zugeordneten Vorhersage-Track-IDs aufbauen (Muster `bewerte_tracks`), daraus die maximalen Läufe derselben ID. Berichtet werden Anzahl der Fragmente, Median, p90 und Maximum in Frames und Sekunden, ein Histogramm über Sekunden-Klassen sowie je Fragment die im Pitch-Frame zurückgelegte Strecke in Metern (`positionen` aus derselben Kette). Das ist die "Feldkoordinaten"-Hälfte des ACs.
  - **Befund 2 (`<ausgabe>-reprojektion-nach-entfernung.md/.json`):** `sammle_linienpunkte` → `fitte_homographie` → `fitte_segmente`, dann je Korrespondenz der **ungeklemmte** Abstand zwischen projiziertem Bildpunkt und Landmarke in Metern. Kamera-Standpunkt: die Pitch-Projektion des unteren Bildmittelpunkts `(video_breite/2, video_hoehe)`, ungeklemmt, aus derselben Kalibrierung — er wird berichtet, nicht angenommen. Ausgabe: je Entfernungsklasse (Dezile der Korrespondenz-Entfernungen) Anzahl, Median und Mittelwert des Fehlers, dazu die Roh-Paare `(entfernung_m, fehler_m)` im JSON.
  - **Befund 3 (`<ausgabe>-team-zuordnung.md/.json`):** GT-Instanzen je Frame über `_zuordnen_fusspunkt` den Vorhersage-Boxen zuordnen, unsere `team`-Spalte (`a`/`b` aus `_teams`) gegen `attributes.team` der GSR-Annotation halten. Da unsere Labels frei benannt sind, wird die bessere der beiden Zuordnungen gewählt und die gewählte Permutation im Bericht genannt. Getrennt ausgewiesen: Gesamt-Trefferquote, Trefferquote je GSR-Rolle (Spieler, Torhüter, Schiedsrichter) und der Anteil ohne Team (`null`, nie als Fehler gezählt). Fehlt das Team-Attribut, ist die Trefferquote `null` mit `status: "ungemessen"`.
  - Jedes der drei Artefakte trägt im Kopf: Segment (Video- und GSR-Pfad, Minuten), Frame-Anzahl, fps, Auflösungs-Angleichung, den vollständigen Parameterstand der beteiligten Config-Abschnitte, Hardware, Laufzeit und `lauf_utc` (AR-22).
- [ ] `pipeline/src/squadvector_pipeline/cli.py` -- Subparser `cv-messbasis` mit `--video`, `--gsr`, `--minuten` (Default 10.0), `--ausgabe`, plus `_cmd_cv_messbasis` und Dispatch, exakt nach dem Muster von `cv-heuristik-gate` (lokale Schwer-Importe). Zwei offene Nits der Vorgänger-Story gleich mitnehmen, sie gelten hier wortgleich: `--minuten <= 0` im Handler mit Exit 2 abweisen (sonst misst der Lauf einen Frame und schreibt mit Exit 0 einen Bericht über "0.0 min"), und das neue Subkommando in der Aufzählung im Modul-Docstring nennen.
- [ ] `pipeline/tests/test_vision_kennzahlen.py` -- Tests auf konstruierten Positions-Frames, ohne Video: (a) **AC-3-Regressionstest** — zwei Fragmente desselben Tracks mit 18 m Versatz über die Frame-Lücke, die Distanz enthält die Luftlinie nicht; (b) Schritt über der Geschwindigkeits-Grenze wird verworfen und gezählt; (c) Schritt über der Beschleunigungs-Grenze wird verworfen und gezählt; (d) die Glättung wirkt nicht über die Fragmentgrenze (ein Ausreißer im zweiten Fragment lässt das erste bit-identisch); (e) Sprint-Episode wird nicht über eine Fragmentgrenze fortgeschrieben; (f) Fragment kürzer als das Fenster läuft ohne Fehler durch; (g) `_savgol` stimmt mit `scipy.signal.savgol_filter(..., mode="interp")` auf 1e-9 überein (scipy ist Pipeline-Dependency, dieser Test ist der Beleg für die numpy-Eigenimplementierung).
- [ ] `pipeline/tests/test_vision_messbasis.py` -- NEU, nur die reinen Funktionen auf konstruierten Eingaben: Fragmentlängen aus einer bekannten ID-Folge (inklusive Lücken und Rückkehr zur alten ID), Entfernungs-Klassen aus bekannten Fehler-Paaren, Team-Trefferquote inklusive der Permutations-Wahl und des `ungemessen`-Pfads.
- [ ] `pipeline/tests/test_vision_preflight.py` -- `vision_config`-Fixture um `glaettung_ordnung` und `max_beschleunigung_m_s2` ergänzen.
- [ ] `core/tests/test_vision.py` -- `_GUT`-YAML und `_AGGREGATION_SCHLUESSEL` um beide Schlüssel ergänzen, Wert-Assertions nachziehen (`glaettung_fenster_frames == 9`), Test für den neuen Ordnung-gegen-Fenster-Guard.
- [ ] `pipeline/tests/test_cli.py` -- `cv-messbasis` ist geparst und auf `_cmd_cv_messbasis` verdrahtet.
- [ ] `studie/implementation-artifacts/` -- die drei Artefakte gegen das versionierte Referenzsegment erzeugen und committen: `messbasis-fragmentlaengen.{md,json}`, `messbasis-reprojektion-nach-entfernung.{md,json}`, `messbasis-team-zuordnung.{md,json}`. Lässt sich das Referenzmaterial auf dieser Maschine nicht auflösen, ist das ein Block, kein stiller Verzicht: die Artefakte sind der halbe Story-Inhalt.

**Acceptance Criteria:**
- Given ein Track, dessen Fußpunkt über eine Frame-Lücke weiter springt als die Plausibilitäts-Grenze erlaubt, when seine Distanz berechnet wird, then zählt die Luftlinie über die Lücke nicht als gelaufene Strecke, und ein Test bricht, wenn sie es wieder tut.
- Given dieselben Positions-Artefakte und derselbe Parameterstand, when `track_kennzahlen` zweimal läuft, then sind beide Ergebnisse identisch (NFR-4) und keine Schwelle steht als Literal im Code (AR-13).
- Given eine Analyse mit verworfenen Schritten, when `metrics/track_kennzahlen.parquet` gelesen wird, then trägt jede Zeile ihre `verworfene_schritte`, und weder Distanz noch Sprintzahl noch Spitzengeschwindigkeit enthalten einen verworfenen Schritt, aufgefüllt wird nichts.
- Given das versionierte Referenzsegment mit GSR-Ground-Truth, when `cv-messbasis` gelaufen ist, then liegen drei Befund-Artefakte unter `studie/implementation-artifacts/` vor, jedes mit Segment, Frame-Anzahl, Parameterstand und Datum, und keines enthält `player_id` oder eine Trikotnummer.
- Given die geänderte Aggregation, when die Pass- und Schuss-Kennzahlen aus `configs/domain.yaml` (`vision.heuristik_guete`) betrachtet werden, then sind sie unverändert gültig, weil die Ereignis-Heuristik auf rohen Positionen rechnet und von dieser Story nicht berührt wird.

## Spec Change Log

## Review Triage Log

## Design Notes

**Warum fragmentweise und nicht nur ein höherer Deckel.** Eine 18-Meter-Lücke über 2 Sekunden ergibt 9 m/s und passiert jeden physikalisch sinnvollen Geschwindigkeits-Deckel; die Beschleunigung passiert ihn ebenso. Nur die Fragmentgrenze fängt sie zuverlässig. Der Geschwindigkeits- und Beschleunigungs-Filter greift dafür innerhalb eines Fragments, wo der Detektor zwischen zwei Personen springt, ohne dass ein Frame fehlt.

**Warum Savitzky-Golay statt des gleitenden Mittels.** Der gleitende Mittelwert ist Savitzky-Golay der Ordnung 0. Er drückt genau die lokalen Maxima weg, aus denen Spitzengeschwindigkeit und Sprint-Episoden entstehen. Ordnung 2 hält sie und glättet trotzdem das Positionsrauschen.

**Warum `_savgol` in numpy und nicht `scipy.signal`.** `vision_aggregation.py` liegt in `core`, und `core` ist Runtime-Dependency der API (Story 8.5, On-Demand-Re-Aggregation). Ein scipy-Import dort zieht den ganzen Stack ins Serving und bricht den serving-lean-Vertrag in `api/pyproject.toml`. Die Koeffizienten sind die erste Zeile der Pseudoinversen der Vandermonde-Matrix des Fensters, rund fünfzehn Zeilen — und der Gleichheits-Test gegen scipy im Pipeline-Test macht die Eigenimplementierung belegbar statt behauptet:

```python
halb = fenster // 2
stuetzen = np.arange(fenster, dtype="float64")
basis = np.vander(stuetzen, ordnung + 1, increasing=True)
inverse = np.linalg.pinv(basis)                      # (ordnung+1, fenster)
# Gewichte, die den Fit an der Stelle t im Fenster auswerten:
gewichte = lambda t: np.vander([t], ordnung + 1, increasing=True) @ inverse
# Inneres: gewichte(halb) als Faltungskern. Rand: gewichte(i) auf das
# erste bzw. letzte volle Fenster — das ist scipys mode="interp".
```

**Nicht Teil dieser Story.** Der Correct Course vom 2026-07-26 (Abschnitt 4.3) verankert zusätzlich `vision.auswahl_gate.berichtete_kennzahlen` neu (`track_abdeckung` 0.90 → 0.60, `id_wechsel_pro_spieler_10min` 1.5 → 30.0) und ändert AR-15, AR-21 sowie FR-42/FR-43. Nichts davon steht in einer AC von 8.6: AR-15 und AR-21 braucht Story 8.8, die PRD-Sätze braucht Story 8.7, und die zwei berichteten Kennwerte tragen seit dem 2026-07-26 als eigene AC in Story 8.7, wo dieselbe Config ohnehin angefasst wird. Wer hier `configs/domain.yaml` editiert, lässt `berichtete_kennzahlen` unangetastet — sonst kollidiert der Edit mit 8.7 und der zugehörige Test in `core/tests/test_vision.py` (Z. 248-251) wird zweimal angefasst.

## Verification

**Commands:**
- `uv run --package squadvector_core pytest core/` -- erwartet: alle Tests grün, mindestens auf dem Stand von 206.
- `uv run --package squadvector_pipeline pytest pipeline/` -- erwartet: alle Tests grün, mindestens auf dem Stand von 625, neue Kennzahlen- und Messbasis-Tests inklusive.
- `uv run --package squadvector_api pytest api/` -- erwartet: unverändert grün (mindestens 223); der API-Pfad ruft nur `team_kennzahlen`, nicht `track_kennzahlen`.
- `grep -rEn "import (torch|cv2|scipy|transformers|trackers)" api/src core/src` -- erwartet: keine Treffer (AD-6, serving-lean).
- `grep -nE "12\.0|8\.0|max_geschwindigkeit|max_beschleunigung|glaettung" core/src/squadvector_core/vision_aggregation.py` -- erwartet: nur Zugriffe über `aggregation.<name>`, kein Zahlen-Literal einer Schwelle.
- `uv run --package squadvector_core python -c "from squadvector_core.vision import load_vision_config as l; c=l().aggregation; print(c.glaettung_fenster_frames, c.glaettung_ordnung, c.max_beschleunigung_m_s2)"` -- erwartet: `9 2 8.0`, belegt Config und Loader gemeinsam.
- `uv run --package squadvector_pipeline python -m squadvector_pipeline.cli cv-messbasis --video /mnt/c/Users/robin/wbs_referenzmaterial/soccertrack_v2/excerpt_20m00s_18min/117092_excerpt.mp4 --gsr /mnt/c/Users/robin/wbs_referenzmaterial/soccertrack_v2/excerpt_20m00s_18min/117092_gsr_excerpt.json --minuten 10 --ausgabe studie/implementation-artifacts/messbasis` -- erwartet: Exit 0, drei `.md`- und drei `.json`-Dateien; der Detektions-Durchlauf über 15.000 Frames dauert rund eine Stunde auf der A2000, Befund 2 liegt nach wenigen Minuten vor.

**Manual checks (if no CLI):**
- Die drei Artefakte werden gelesen: jedes nennt Segment, Frame-Anzahl, Parameterstand und Datum, jedes trägt seine Kennzahl als Zahl oder als ausgewiesenes `ungemessen`, keines enthält `player_id` oder eine Trikotnummer.
- Ein vorhandener Lauf unter `data/cv/<analyse-id>/` wird vor und nach der Änderung verglichen: die Sprintzahlen sinken sichtbar, `verworfene_schritte` ist ungleich 0, und die Team-Kennzahlen (`team_kennzahlen.json`) sind unverändert.
