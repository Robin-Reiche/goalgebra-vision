---
title: 'Story 8.6: Messbasis und physikalischer Plausibilitäts-Filter'
type: 'feature'
created: '2026-07-26'
status: 'done'
review_loop_iteration: 0
followup_review_recommended: false
baseline_revision: '58c81b5a50d765b0725b9e6731f44bfc9c359d07'
final_revision: '1e33d5af68f8a0fb2ef78f80f5379c42d2d5414c'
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
- [x] `configs/domain.yaml` -- `vision.aggregation`: `glaettung_fenster_frames` 5 → 9, neu `glaettung_ordnung: 2`, neu `max_beschleunigung_m_s2: 8.0`. Kommentar nennt MIDAS (arXiv:2408.10878, Abschnitt 5.1) als Beleg und den Grund für Savitzky-Golay statt gleitendem Mittel: ein Mittelwert schneidet genau die Spitzen weg, die Spitzengeschwindigkeit und Sprint-Zählung tragen. Keine zweite `plausibilitaet`-Sektion (AR-13).
- [x] `core/src/squadvector_core/vision.py` -- `AggregationConfig` um `glaettung_ordnung: int` und `max_beschleunigung_m_s2: float`; `_load_aggregation` liest beide, plus Guard `glaettung_ordnung < glaettung_fenster_frames` mit deutscher Klartext-Meldung (eine Ordnung ≥ Fenster hat keine Lösung und der Fit entgleist).
- [x] `core/src/squadvector_core/vision_aggregation.py` -- (a) `_glaette` → `_savgol(werte, fenster, ordnung, np)`: Savitzky-Golay, reines numpy, Rand wie `scipy.signal.savgol_filter(mode="interp")` (das über das Randfenster gefittete Polynom an der Randstelle ausgewertet). Fenster wird auf die größte ungerade Länge ≤ Reihenlänge gekürzt; ist sie ≤ Ordnung oder < 3, bleibt die Reihe unverändert. (b) Neu `_fragmente(frames, frame_schritt)`: Indexgrenzen der maximalen Läufe, in denen die Frame-Differenz genau `frame_schritt` beträgt. (c) `track_kennzahlen` rechnet je Fragment: glätten, differenzieren, Plausibilitäts-Gate (`tempo > max_geschwindigkeit_m_s` ODER `|Δtempo/Δt| > max_beschleunigung_m_s2`), Distanz und gehaltene Zeit summieren, `_sprints` je Fragment aufrufen und die Episoden addieren. Über eine Fragmentgrenze wird nichts gerechnet — die Luftlinie einer Lücke entsteht gar nicht erst. Spitze = Maximum über alle gehaltenen Schritte aller Fragmente, `verworfene_schritte` = Summe. `frame_schritt` kommt aus `config.tracking`, die Signatur bleibt unverändert.
- [x] `pipeline/src/squadvector_pipeline/vision/kennzahlen.py` -- Re-Export-Liste an die neuen Symbolnamen anpassen (`_savgol`, `_fragmente` statt `_glaette`), sonst chirurgisch unverändert.
- [x] `pipeline/src/squadvector_pipeline/vision/messbasis.py` -- NEU. `run_messbasis(data_dir, config, *, video, gsr, minuten, ausgabe) -> int` nach dem Muster von `run_auswahl_gate`: Seeds setzen, Segment über fps und `--minuten` abgrenzen, GSR-Bilder/Annotationen und Pitch-Polygon über die Loader aus `auswahl_gate` laden, `angleichung` anwenden. Reihenfolge bewusst **Befund 2 zuerst** (braucht keine Detektion, ist in Minuten fertig), danach ein einziger Detektions-/Tracking-Durchlauf über `heuristik_gate._tracks_aus_video` für Befund 1 und 3. Jedes Artefakt wird geschrieben, sobald es fertig ist. Exit-Codes wie `run_auswahl_gate`: 0 erfolgreich, 2 Aufruf- oder Materialfehler.
  - **Befund 1 (`<ausgabe>-fragmentlaengen.md/.json`):** je GT-Spieler-Track die Folge der zugeordneten Vorhersage-Track-IDs aufbauen (Muster `bewerte_tracks`), daraus die maximalen Läufe derselben ID. Berichtet werden Anzahl der Fragmente, Median, p90 und Maximum in Frames und Sekunden, ein Histogramm über Sekunden-Klassen sowie je Fragment die im Pitch-Frame zurückgelegte Strecke in Metern (`positionen` aus derselben Kette). Das ist die "Feldkoordinaten"-Hälfte des ACs.
  - **Befund 2 (`<ausgabe>-reprojektion-nach-entfernung.md/.json`):** `sammle_linienpunkte` → `fitte_homographie` → `fitte_segmente`, dann je Korrespondenz der **ungeklemmte** Abstand zwischen projiziertem Bildpunkt und Landmarke in Metern. Kamera-Standpunkt: die Pitch-Projektion des unteren Bildmittelpunkts `(video_breite/2, video_hoehe)`, ungeklemmt, aus derselben Kalibrierung — er wird berichtet, nicht angenommen. Ausgabe: je Entfernungsklasse (Dezile der Korrespondenz-Entfernungen) Anzahl, Median und Mittelwert des Fehlers, dazu die Roh-Paare `(entfernung_m, fehler_m)` im JSON.
  - **Befund 3 (`<ausgabe>-team-zuordnung.md/.json`):** GT-Instanzen je Frame über `_zuordnen_fusspunkt` den Vorhersage-Boxen zuordnen, unsere `team`-Spalte (`a`/`b` aus `_teams`) gegen `attributes.team` der GSR-Annotation halten. Da unsere Labels frei benannt sind, wird die bessere der beiden Zuordnungen gewählt und die gewählte Permutation im Bericht genannt. Getrennt ausgewiesen: Gesamt-Trefferquote, Trefferquote je GSR-Rolle (Spieler, Torhüter, Schiedsrichter) und der Anteil ohne Team (`null`, nie als Fehler gezählt). Fehlt das Team-Attribut, ist die Trefferquote `null` mit `status: "ungemessen"`.
  - Jedes der drei Artefakte trägt im Kopf: Segment (Video- und GSR-Pfad, Minuten), Frame-Anzahl, fps, Auflösungs-Angleichung, den vollständigen Parameterstand der beteiligten Config-Abschnitte, Hardware, Laufzeit und `lauf_utc` (AR-22).
- [x] `pipeline/src/squadvector_pipeline/cli.py` -- Subparser `cv-messbasis` mit `--video`, `--gsr`, `--minuten` (Default 10.0), `--ausgabe`, plus `_cmd_cv_messbasis` und Dispatch, exakt nach dem Muster von `cv-heuristik-gate` (lokale Schwer-Importe). Zwei offene Nits der Vorgänger-Story gleich mitnehmen, sie gelten hier wortgleich: `--minuten <= 0` im Handler mit Exit 2 abweisen (sonst misst der Lauf einen Frame und schreibt mit Exit 0 einen Bericht über "0.0 min"), und das neue Subkommando in der Aufzählung im Modul-Docstring nennen.
- [x] `pipeline/tests/test_vision_kennzahlen.py` -- Tests auf konstruierten Positions-Frames, ohne Video: (a) **AC-3-Regressionstest** — zwei Fragmente desselben Tracks mit 18 m Versatz über die Frame-Lücke, die Distanz enthält die Luftlinie nicht; (b) Schritt über der Geschwindigkeits-Grenze wird verworfen und gezählt; (c) Schritt über der Beschleunigungs-Grenze wird verworfen und gezählt; (d) die Glättung wirkt nicht über die Fragmentgrenze (ein Ausreißer im zweiten Fragment lässt das erste bit-identisch); (e) Sprint-Episode wird nicht über eine Fragmentgrenze fortgeschrieben; (f) Fragment kürzer als das Fenster läuft ohne Fehler durch; (g) `_savgol` stimmt mit `scipy.signal.savgol_filter(..., mode="interp")` auf 1e-9 überein (scipy ist Pipeline-Dependency, dieser Test ist der Beleg für die numpy-Eigenimplementierung).
- [x] `pipeline/tests/test_vision_messbasis.py` -- NEU, nur die reinen Funktionen auf konstruierten Eingaben: Fragmentlängen aus einer bekannten ID-Folge (inklusive Lücken und Rückkehr zur alten ID), Entfernungs-Klassen aus bekannten Fehler-Paaren, Team-Trefferquote inklusive der Permutations-Wahl und des `ungemessen`-Pfads.
- [x] `pipeline/tests/test_vision_preflight.py` -- `vision_config`-Fixture um `glaettung_ordnung` und `max_beschleunigung_m_s2` ergänzen.
- [x] `core/tests/test_vision.py` -- `_GUT`-YAML und `_AGGREGATION_SCHLUESSEL` um beide Schlüssel ergänzen, Wert-Assertions nachziehen (`glaettung_fenster_frames == 9`), Test für den neuen Ordnung-gegen-Fenster-Guard.
- [x] `pipeline/tests/test_cli.py` -- `cv-messbasis` ist geparst und auf `_cmd_cv_messbasis` verdrahtet.
- [x] `studie/implementation-artifacts/` -- die drei Artefakte gegen das versionierte Referenzsegment erzeugen und committen: `messbasis-fragmentlaengen.{md,json}`, `messbasis-reprojektion-nach-entfernung.{md,json}`, `messbasis-team-zuordnung.{md,json}`. Lässt sich das Referenzmaterial auf dieser Maschine nicht auflösen, ist das ein Block, kein stiller Verzicht: die Artefakte sind der halbe Story-Inhalt.

**Acceptance Criteria:**
- Given ein Track, dessen Fußpunkt über eine Frame-Lücke weiter springt als die Plausibilitäts-Grenze erlaubt, when seine Distanz berechnet wird, then zählt die Luftlinie über die Lücke nicht als gelaufene Strecke, und ein Test bricht, wenn sie es wieder tut.
- Given dieselben Positions-Artefakte und derselbe Parameterstand, when `track_kennzahlen` zweimal läuft, then sind beide Ergebnisse identisch (NFR-4) und keine Schwelle steht als Literal im Code (AR-13).
- Given eine Analyse mit verworfenen Schritten, when `metrics/track_kennzahlen.parquet` gelesen wird, then trägt jede Zeile ihre `verworfene_schritte`, und weder Distanz noch Sprintzahl noch Spitzengeschwindigkeit enthalten einen verworfenen Schritt, aufgefüllt wird nichts.
- Given das versionierte Referenzsegment mit GSR-Ground-Truth, when `cv-messbasis` gelaufen ist, then liegen drei Befund-Artefakte unter `studie/implementation-artifacts/` vor, jedes mit Segment, Frame-Anzahl, Parameterstand und Datum, und keines enthält `player_id` oder eine Trikotnummer.
- Given die geänderte Aggregation, when die Pass- und Schuss-Kennzahlen aus `configs/domain.yaml` (`vision.heuristik_guete`) betrachtet werden, then sind sie unverändert gültig, weil die Ereignis-Heuristik auf rohen Positionen rechnet und von dieser Story nicht berührt wird.

## Spec Change Log

- 2026-07-26 (Fortsetzungs-Lauf): `baseline_revision` bleibt bewusst auf `866478a`, dem Commit **vor** dem Story-Start. HEAD ist inzwischen `58c81b5` ("wip: Story 8.6 ... Zwischenstand"), und dieser WIP-Commit trägt schon den Großteil der Story. Würde die Baseline auf HEAD nachgezogen, sähe der Review in Schritt 4 nur den Rest-Diff und der bereits committete Story-Code bliebe ungeprüft. Die Baseline zeigt daher weiter auf den Vor-Story-Stand, damit der Review den vollen Story-Diff sieht.
- 2026-07-26 (Fortsetzungs-Lauf): `test_zweimal_gerechnet_ergibt_bit_identische_kennzahlen` in `pipeline/tests/test_vision_kennzahlen.py` ergänzt. Die zweite AC verlangt den Doppellauf-Beleg für NFR-4, und für die Determinismus-Hälfte gab es keinen Test — die Task-Liste zählt unter (a) bis (g) nur die Fragment- und Gate-Tests auf. Die Literal-Hälfte derselben AC trägt der Verification-Grep. Der Test belegt die **Reinheit** von `track_kennzahlen` im selben Prozess: gleiche Eingabe, gleiches Ergebnis, kein verstecktes Zufall- oder Reihenfolge-Element. Prozessübergreifenden Nichtdeterminismus (torch-Kernel, Seeds, Bibliotheks-Versionen) kann er nicht fangen, den tragen die Seeds in `run_messbasis` und `_tracks_aus_video`. Die Eingabe fasst absichtlich Fragmentgrenze, verworfenen Schritt und Sprint-Episode zusammen an.
- 2026-07-26 (Fortsetzungs-Lauf, Materialbefund): Befund 3 weist keine Zeile für Schiedsrichter aus, obwohl die Task-Beschreibung die Rolle nennt. Das GSR-Material des Referenzsegments kennt ausschließlich die Rollen `player` und `goalkeeper`. Es sind rund 22 annotierte Objekte je Frame bei 23 verschiedenen GT-Track-IDs über das Segment, die Differenz ist eine Einwechslung mitten im Segment und kein Zählfehler. `instanzen_gesamt` und `instanzen_mit_gsr_team` sind beide 118.443, es ist also keine Rolle still weggefallen. Gemessen wird, was das Material trägt.
- 2026-07-27 (Nachtrag zum Baseline-Eintrag oben): Der erste Eintrag dieses Logs ist überholt. `baseline_revision` steht jetzt auf `58c81b5`, nicht mehr auf `866478a`. Der Orchestrator hat den Wert korrigiert (Commit `bcd995e`), weil er Baseline und tatsächlichen Startpunkt des Laufs vergleicht und die Differenz als Fehlschlag wertete. Die Folge für den Review ist real und steht hier, damit sie niemand suchen muss: der Diff `58c81b5..HEAD` enthält den bereits im WIP-Commit liegenden Story-Code **nicht**. Gedeckt ist er trotzdem, weil der erste Review-Durchgang gegen `866478a` lief und den vollen Story-Diff gesehen hat.
- 2026-07-26 (Fortsetzungs-Lauf, Hinweis): `messbasis-fragmentlaengen.json` ist 1,86 MB groß, weil der Task die Rohdaten je Fragment verlangt und das Segment 8.431 Fragmente hat. Das Artefakt wird so committet, wie die Task es beschreibt. Wer die Größe später drücken will, kürzt `je_fragment` in `messbasis.py`, nicht das Artefakt von Hand.

## Review Triage Log

### 2026-07-26 — Review pass

- intent_gap: 0
- bad_spec: 0
- patch: 24: (high 2, medium 14, low 8)
- defer: 5: (high 0, medium 3, low 2)
- reject: 7
- addressed_findings:
  - `[high]` `[patch]` `_schreibe` kürzte den Ausgabepfad mit `Path.with_suffix`, das alles hinter dem letzten Punkt ersetzt. Ein Stamm wie `messbasis_10.0min` schrieb alle drei Befunde nach `messbasis_10.md` und `messbasis_10.json`, zwei davon still überschrieben. Endung wird jetzt angehängt, Test `test_schreibe_haengt_die_endung_an_statt_sie_zu_ersetzen`.
  - `[high]` `[patch]` `_fragment_strecke` überbrückte Frame-Lücken mit der Luftlinie und kannte kein Plausibilitäts-Gate, also genau der Fehler, den diese Story aus `track_kennzahlen` entfernt. Im Voll-Lauf implizierten vier Fragmente Geschwindigkeiten über dem Deckel. Gezählt werden jetzt nur benachbarte Frames, ein Schritt über `max_geschwindigkeit_m_s` fällt heraus und wird gezählt, die Summe steht im Artefakt. Zwei Tests.
  - `[medium]` `[patch]` `laeufe` brach den Lauf nicht an einer Lücke in der Frame-Nummer. Eine vom Pitch-Polygon verworfene GT-Instanz hinterlässt keinen `None`-Eintrag, sondern gar keinen, und der Lauf überbrückte das Loch still. Jetzt gilt `frames == frame_bis - frame_von + 1`, Test `test_laeufe_brechen_an_einer_luecke_in_der_frame_nummer`.
  - `[medium]` `[patch]` `team_trefferquote` berichtete `status: gemessen` mit Trefferquote 0.0, wenn das Segment weniger verschiedene GSR-Teams trägt als wir eigene Labels: die leere Permutations-Liste fiel auf ein leeres Mapping zurück, das nie traf. Genau das verbietet der Befund. Eigener `ungemessen`-Zweig, Test.
  - `[medium]` `[patch]` Der eine `ungemessen`-Grund beschuldigte das GSR-Material auch dann, wenn die Detektion ausgefallen war oder unsere eigenen Team-Labels fehlten. Vier getrennte Gründe, die die tatsächliche Ursache nennen, zwei Tests.
  - `[medium]` `[patch]` `_gsr_akteure` akzeptierte das Team-Attribut nur als `str`. Ein GSR-Export mit `team: 0/1` kippte damit den ganzen Befund 3 still auf `ungemessen`. Wird jetzt stringifiziert, Test.
  - `[medium]` `[patch]` Eine fehlende GSR-Rolle wurde `None` und erschien in der Rollen-Aufschlüsselung als Schlüssel `"None"`, wie eine echte Rolle. Jetzt `"unbekannt"`. Dazu eine Akteur-Allowlist (`player`, `goalkeeper`), damit ein Schiedsrichter oder eine rollenlose Instanz nicht als GT-Spieler-Track in Befund 1 und 3 mitläuft; die Zahl der ausgeschlossenen Instanzen steht im Kopf. Zwei Tests.
  - `[medium]` `[patch]` Kein `cv2.setRNGSeed`, obwohl `tracking.py` und `heuristik_gate.py` es setzen. RANSAC in `fitte_homographie`, `fitte_segmente` und `schaetze_drift` zog aus dem globalen cv2-RNG, Befund 2 war damit nicht reproduzierbar (NFR-4). Seed gesetzt.
  - `[medium]` `[patch]` `--minuten nan` und `inf` passierten den Größenvergleich und brachen erst in der Frame-Rechnung mit `ValueError` bzw. `OverflowError`, also mit Traceback statt deutschem Grund. `math.isfinite` mitgeprüft, Test-Parametrisierung erweitert.
  - `[medium]` `[patch]` Ein abgeschnittenes oder defektes GSR-JSON wirft `ijson.JSONError`, das kein `OSError` ist und nicht gefangen wurde. Jetzt Exit 2 mit deutschem Grund, wie `heuristik_gate` es für seine BAS-Datei tut.
  - `[medium]` `[patch]` Befund 3 berichtete die Laufzeit des Tracking-Durchlaufs als seine eigene (5316 s für eine Auswertung, die Millisekunden dauert), und alle drei Artefakte trugen dasselbe `lauf_utc`, obwohl Befund 1 und 3 rund 1,5 h später fertig waren. Eigene Uhr, `laufzeit_tracking_s` daneben, `fertig_utc` je Artefakt.
  - `[medium]` `[patch]` `DAUER_KLASSEN_S` und `ENTFERNUNGS_KLASSEN` standen in keinem Parameter-Block, Histogramm und Entfernungs-Tabelle waren aus dem Artefakt allein nicht reproduzierbar (AR-22). Eigener Abschnitt `bericht` im Parameterstand.
  - `[medium]` `[patch]` Die Fußnote von Befund 2 nannte den berichteten Punkt einen gemessenen Kamera-Standpunkt. Eine Homographie der Bodenebene kann das Kamerazentrum nicht liefern, berichtet wird der Feldpunkt unter dem unteren Bildmittelpunkt. Umformuliert, dazu der Hinweis, dass der Fehler ein In-Sample-Residuum des Fits ist, dass die Dezile über 22 Korrespondenzen keinen Entfernungs-Trend belegen, und die Guard-Untergrenzen neben der Korrespondenz-Zahl.
  - `[medium]` `[patch]` Projizierte der untere Bildmittelpunkt nahe dem Fluchtpunkt auf NaN, landete das Literal `NaN` im JSON, das kein strikter Parser liest. Jetzt `null` plus deutscher Grund für die leere Klassen-Tabelle.
  - `[medium]` `[patch]` Leerte der Polygon-Filter die Ground-Truth vollständig, lief der Befund mit `gt_tracks: 0` und Exit 0 durch. Jetzt `MessbasisFehler` mit Grund: eine leere Messung ist keine Messung.
  - `[medium]` `[patch]` Der Loader-Guard ließ `glaettung_ordnung == glaettung_fenster_frames - 1` passieren. Ein Polynom dieses Grades interpoliert exakt durch alle Stützstellen, die Reihe käme unverändert zurück und es würde still gar nicht geglättet. Guard auf `> fenster - 2` verschärft, Testfall ergänzt.
  - `[low]` `[patch]` Modul-Docstring und Fußnote von Befund 1 versprachen die Haltezeit einer Identität, gemessen werden Läufe getroffener Frames. Beide umformuliert, samt der Aufzählung, was ein Fragment bricht, und der Aussage, dass die Zahl die Untergrenze ist.
  - `[low]` `[patch]` Der Kommentar über dem Beschleunigungs-Gate behauptete, ein Schritt hinter einem verworfenen Schritt zahle nicht zweimal. Das gilt nur hinter einem tempo-verworfenen Schritt. Kommentar korrigiert, beide blinden Stellen benannt (erster Schritt eines Fragments ohne Vorgänger, Rückweg hinter einem beschleunigungs-verworfenen Schritt), dazu die Begründung für den `dt`-Nenner.
  - `[low]` `[patch]` `import ast` stand in `_attribute`, das je Annotation läuft, im Referenzlauf 330.000 Mal. Auf Modulebene gezogen, `ast` ist stdlib.
  - `[low]` `[patch]` `test_glaettung_wirkt_nicht_ueber_die_fragmentgrenze` prüfte nur die Additivität von Distanz und verworfenen Schritten, nicht die im Docstring behauptete Trennung. Spitzengeschwindigkeit und Sprints mitgeprüft.
  - `[low]` `[patch]` Ein `frame_schritt != 1` hätte jedes Fragment auf einen Frame verkürzt, ohne es zu sagen. Guard mit deutschem Grund.
  - `[low]` `[patch]` Der Kopf von Befund 1 nannte nicht, wie viele Frames tatsächlich verarbeitet wurden. `verarbeitete_frames` ergänzt.
  - `[low]` `[patch]` Die Fußnote von Befund 3 nannte nicht, dass die nachträgliche Permutations-Wahl den Boden der Quote bei zwei Teams auf 0,5 legt. Satz ergänzt.
  - `[low]` `[patch]` Zwei eigene Aussagen im Spec Change Log waren zu stark: der Determinismus-Test belegt die Reinheit von `track_kennzahlen`, nicht prozessübergreifenden Determinismus, und "exakt 22 Objekte je Frame" stand neben `gt_tracks: 23` (eine Einwechslung im Segment). Beide korrigiert.
  - Nicht übernommen, mit Grund: Fixture-Fenster in `test_vision_preflight.py` von 5 auf 9 ziehen (versucht, kippt `test_sprint_zaehlt_an_der_schwelle_und_knapp_darunter_nicht`, weil die Glättung bei Fenster 9 auf einer exakt konstanten Bahn Rauschen von 1e-15 einträgt und der Test genau AUF der 5,5-m/s-Schwelle prüft; Begründung steht jetzt an der Fixture). Ebenso `video_hoehe - 1` statt `video_hoehe` (die Spec nennt die Formel wörtlich, 1 px von 1906), Dezil-Zahl auf `len/5` senken (die Spec sagt Dezile, stattdessen der Caveat-Satz), Leave-one-out-Reprojektion (über die Spec hinaus, stattdessen der In-Sample-Hinweis), Caching der Vandermonde-Pseudoinversen (ohne Messung verfrüht), `je_fragment` kürzen (der Task verlangt die Rohdaten), Status in `sprint-status.yaml` (führt der äußere Loop, nicht diese Änderung).

### 2026-07-27 — Review pass

- intent_gap: 0
- bad_spec: 0
- patch: 11: (high 0, medium 3, low 8)
- defer: 4: (high 0, medium 2, low 2)
- reject: 11
- addressed_findings:
  - `[medium]` `[patch]` `team_trefferquote` ließ ein GSR-Team gegen ein eigenes Label als `gemessen` durch. Der Guard verglich nur die Anzahl beider Seiten, bei 1 zu 1 traf die einzige Permutation jede Instanz und 1,0 stand als gemessene Trefferquote da, obwohl nichts getrennt wurde. Jetzt sind zwei Werte je Seite Pflicht, Test.
  - `[medium]` `[patch]` Die im letzten Pass eingezogene Rollen-Allowlist konnte die Ground-Truth vollständig leeren, ohne dass jemand es merkt: benennt ein GSR-Export seine Rollen anders als `player`/`goalkeeper`, lief Befund 1 mit 0 Fragmenten und Exit 0 durch, und Befund 3 beschuldigte die Detektion. Der Nachbar-Guard eine Ebene höher verbietet genau das ("eine leere Messung ist keine Messung"). Eigener Guard mit deutschem Grund.
  - `[medium]` `[patch]` Befund 2 setzte `fehler_mittel_m` und `fehler_median_m` auf null, wenn der Bezugspunkt auf NaN projiziert. Der Reprojektionsfehler hängt gar nicht am Bezugspunkt, nur seine Einteilung nach Entfernung tut das: die Kernzahl des Befunds wäre aus einem unbeteiligten Grund verschwunden. Wird jetzt über alle endlichen Fehler gerechnet, die Klassen-Tabelle bleibt leer.
  - `[low]` `[patch]` Der Grund für den fehlenden Bezugspunkt stand nur im JSON. Die Markdown-Datei, die ein Mensch liest, zeigte "x = — m" und eine leere Tabelle ohne ein Wort Erklärung. Wird jetzt gerendert, Test `test_markdown_reprojektion_nennt_den_grund_wenn_der_bezugspunkt_fehlt` (erster Test überhaupt auf einem der drei Markdown-Renderer).
  - `[low]` `[patch]` `verarbeitete_frames` stand im JSON von Befund 1, aber nicht in seinem Markdown-Kopf, obwohl der letzte Pass genau das als erledigt geführt hat. Ergänzt.
  - `[low]` `[patch]` Die Fußnote von Befund 1 nannte die Strecken-Regel "dieselbe Regel wie in `track_kennzahlen`". `_fragment_strecke` rechnet auf rohen Positionen und nur gegen den Geschwindigkeits-Deckel, `track_kennzahlen` glättet zuerst und fährt zusätzlich das Beschleunigungs-Gate. Die beiden Zahlen sind nicht vergleichbar, und die Fußnote sagt das jetzt.
  - `[low]` `[patch]` Befund 3 fehlte der Caveat, den Befund 2 bekommen hat: die 0,805 sind auf den 118.443 von 317.865 Ground-Truth-Instanzen gemessen, die Detektion und Fußpunkt-Zuordnung überhaupt getroffen haben. Wer nicht gefunden wird, kann auch kein falsches Team bekommen. Satz ergänzt.
  - `[low]` `[patch]` Die Manual-Checks widersprachen sich in zwei aufeinanderfolgenden Zeilen: die eine sagte, der Vorher-Nachher-Vergleich sei nicht gefahren, die andere beschrieb im Präsens, was er zeigt. Zu einer Zeile zusammengezogen.
  - `[low]` `[patch]` Der erste Eintrag des Spec Change Log begründete ausführlich, warum `baseline_revision` auf `866478a` bleiben muss, während das Frontmatter längst auf `58c81b5` stand. Nachtrag im Change Log, samt der Folge für diesen Review-Pass.
  - `[low]` `[patch]` Die fünfte AC (Heuristik-Kennzahlen bleiben gültig) war nur argumentativ abgehakt, im Verification-Block stand kein Check. Grep über den Story-Diff der Ereignis-Funktionen ergänzt und gefahren, Ergebnis 0 Treffer.
  - `[low]` `[patch]` Seit die Fixture das Glättungs-Fenster bei 5 festhält, fuhr kein einziger Test mehr den Produktionsstand aus `configs/domain.yaml`. Ein Test auf Fenster 9 ergänzt: eine gerade Bahn muss die Glättung unverändert lassen.
  - Nicht übernommen, mit Grund: Die Laufzeit-Regel von `_savgol` (`breite <= ordnung`) lässt den exakt interpolierenden Fall zu, den der Loader-Guard verbietet — die I/O-Matrix im Intent-Contract schreibt genau diese Regel wörtlich, und der Unterschied ist ein Identitäts-Fit, also Rauschen. `laufzeit_tracking_s` umfasst auch Befund 2 und die Auswertung von Befund 1 (wenige Prozent von 5500 s, der Fix hieße ein 1,5-Stunden-Neulauf ohne Erkenntnisgewinn). Die JSON-Schlüssel `kamera_pitch_m`/`kamera_bildpunkt_px` umbenennen (die Prosa daneben korrigiert die Lesart bereits, Umbenennen hieße Neulauf). Symmetrisches Beschleunigungs-Gate und der Wert 8,0 (Config-Entscheidung der Spec, nicht des Codes). Die I/O-Matrix-Zeile "Befund 1 bleibt trotzdem geschrieben" (konditional formuliert, und das Block-If nennt Befund 3 ausdrücklich als ohne Kalibrierung nicht messbar). Guard gegen doppelte `track_id` im selben Frame (fehlerhaftes Material, kein Guard für Unmögliches). Eigene Fehlermeldung für `glaettung_fenster_frames < 3` (niemand schaltet die Glättung per Config ab). `klassifizierte_paare` zusätzlich ins JSON (die Klassen-Tabelle zählt bereits je Klasse). Determinismus-Test auf Fenster 1 (er misst Reinheit, den Produktionsstand fährt jetzt der neue Test). `status`, `warnings` und `review_loop_iteration` im Frontmatter (Sache des äußeren Loops bzw. per Definition korrekt).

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

- `git diff 58c81b5 HEAD -- core/src/squadvector_core/vision_aggregation.py | grep -cE "^[+-].*(erkenne_ereignisse|_besitz|_pass_ereignisse|_schuss_ereignisse)"` -- erwartet: 0. Das ist der Beleg der fünften AC: die Ereignis-Heuristik ist von dieser Story nicht berührt, `vision.heuristik_guete` bleibt gültig.

**Manual checks (if no CLI):**
- Der Vergleich eines vorhandenen Laufs unter `data/cv/<analyse-id>/` vor und nach der Änderung (sinkende Sprintzahlen, `verworfene_schritte` ungleich 0, unveränderte `team_kennzahlen.json`) ist **nicht** gefahren. Er steht unter "Manual checks (if no CLI)", und die CLI existiert; die Wirkungsmessung der Änderung auf Distanz und Sprintzahl liegt als eigener Eintrag im Deferred-Work-Ledger.
- Die drei Artefakte werden gelesen: jedes nennt Segment, Frame-Anzahl, Parameterstand und Datum, jedes trägt seine Kennzahl als Zahl oder als ausgewiesenes `ungemessen`, keines enthält `player_id` oder eine Trikotnummer.


## Auto Run Result

Status: done
Blocking condition: keine

### Was die Story geändert hat

`track_kennzahlen` rechnet fragmentweise statt trackweise: eine Frame-Lücke bricht das Fragment, über die Grenze hinweg wird weder geglättet noch differenziert noch summiert. Die Luftlinie über eine Lücke entsteht damit gar nicht erst, statt sie hinterher zu verwerfen. Innerhalb eines Fragments verwirft ein Plausibilitäts-Gate jeden Schritt über der Geschwindigkeits- oder der Beschleunigungs-Grenze, ohne ihn zu ersetzen. Die Glättung ist Savitzky-Golay der Ordnung 2 in reinem numpy, damit `core` scipy-frei bleibt und Spitzengeschwindigkeit und Sprint-Episoden nicht wegmitteln.

Dazu das neue Mess-Werkzeug `cv-messbasis`, das über dieselbe Referenzstrecke wie die bestehenden Gates drei Größen misst, die Epic 8 bis hierher nie gemessen hatte.

### Dateien

- [configs/domain.yaml](../../configs/domain.yaml) -- `vision.aggregation`: Fenster 5 auf 9, neu `glaettung_ordnung: 2` und `max_beschleunigung_m_s2: 8.0`, jeweils mit Beleg im Kommentar. `berichtete_kennzahlen` unangetastet (gehört Story 8.7).
- [core/src/squadvector_core/vision.py](../../core/src/squadvector_core/vision.py) -- `AggregationConfig` um beide Felder, Loader liest sie, Guard: die Ordnung muss mindestens 2 unter dem Fenster liegen.
- [core/src/squadvector_core/vision_aggregation.py](../../core/src/squadvector_core/vision_aggregation.py) -- `_savgol` (Savitzky-Golay in numpy) ersetzt `_glaette`, neu `_fragmente`, `track_kennzahlen` rechnet je Fragment.
- [pipeline/src/squadvector_pipeline/vision/kennzahlen.py](../../pipeline/src/squadvector_pipeline/vision/kennzahlen.py) -- Re-Export auf die neuen Symbolnamen.
- [pipeline/src/squadvector_pipeline/vision/messbasis.py](../../pipeline/src/squadvector_pipeline/vision/messbasis.py) -- neu, das Mess-Werkzeug für die drei Befunde.
- [pipeline/src/squadvector_pipeline/cli.py](../../pipeline/src/squadvector_pipeline/cli.py) -- Subkommando `cv-messbasis`.
- Tests: [test_vision_kennzahlen.py](../../pipeline/tests/test_vision_kennzahlen.py), [test_vision_messbasis.py](../../pipeline/tests/test_vision_messbasis.py) (neu), [test_vision_preflight.py](../../pipeline/tests/test_vision_preflight.py), [test_cli.py](../../pipeline/tests/test_cli.py), [core/tests/test_vision.py](../../core/tests/test_vision.py).
- Artefakte: [messbasis-fragmentlaengen.md](messbasis-fragmentlaengen.md), [messbasis-reprojektion-nach-entfernung.md](messbasis-reprojektion-nach-entfernung.md), [messbasis-team-zuordnung.md](messbasis-team-zuordnung.md), je mit `.json` daneben.

### Was gemessen wurde

Referenzsegment 10 min, 15.000 Frames bei 25 fps, 3840x1906, GSR-Ground-Truth ohne Angleichung.

- **Befund 1, Fragmentlängen:** 23 GT-Spieler-Tracks, 8431 Fragmente, 118.443 von 317.865 GT-Frame-Instanzen getroffen. Median 4 Frames (0,16 s, 0,14 m), p90 31 Frames (1,24 s, 1,79 m), Maximum 2453 Frames (98,12 s, 55,86 m). 6512 Fragmente leben unter einer halben Sekunde, 2 über 30 s. Ein Fragment bricht an drei Dingen: Identitäts-Wechsel, Frame ohne Treffer und Lücke in der Frame-Nummer. Die 0,16 s sind damit die Untergrenze der Identitäts-Haltezeit, nicht die Haltezeit selbst.
- **Befund 2, Reprojektionsfehler:** 22 Korrespondenzen, mittlerer Fehler 0,816 m, Median 0,411 m, über die Dezile von 0,013 m bis 1,965 m. In-Sample-Residuum des Fits, ausdrücklich als solches ausgewiesen.
- **Befund 3, Team-Zuordnung:** gemessen, Permutation `a → left`, `b → right`, Gesamt-Trefferquote 0,805 über 118.375 bewertete Zuordnungen. Torhüter 0,977, Feldspieler 0,787. Der Boden der Quote liegt bei 0,5, nicht 0, und gewertet wird nur, was die Detektion getroffen hat.

### Review

Zwei Durchgänge. Der erste (2026-07-26, gegen `866478a`, also über den vollen Story-Diff) wendete 24 Patches an, 2 davon schwer: `_schreibe` hätte bei einem Punkt im Ausgabe-Stamm alle drei Befunde in dieselbe Datei geschrieben, und `_fragment_strecke` überbrückte Frame-Lücken mit der Luftlinie, also genau der Fehler, den diese Story aus `track_kennzahlen` entfernt. Danach wurden die Artefakte neu erzeugt.

Der zweite Durchgang (2026-07-27, gegen `58c81b5`) fand keinen schweren Befund mehr. 11 Patches, davon 3 mittlere, alle drei Guards gegen stille Falsch-Messungen: eine Team-Trefferquote von 1,0 bei nur einem Team je Seite, eine leere Ground-Truth durch die Rollen-Allowlist, und ein Reprojektionsfehler, der wegen eines unbeteiligten NaN-Bezugspunkts als ungemessen verschwunden wäre. Keiner der drei Fälle tritt auf dem Referenzmaterial ein, gemessene Zahlen ändern sich dadurch nicht. Der Rest sind Text-Korrekturen in den Artefakten und in dieser Spec. 4 Punkte gingen in den Deferred-Work-Ledger. Kein intent_gap, kein bad_spec, keine Loopback-Iteration.

Die drei Markdown-Artefakte wurden aus ihrem committeten JSON neu gerendert statt neu gemessen: die Renderer sind reine Funktionen des Berichts-Dicts, und der Diff zeigt nur die drei beabsichtigten Textänderungen. Kein gemessener Wert wurde angefasst.

### Verification

- `uv run --package squadvector_core pytest core/` -- 210 passed.
- `uv run --package squadvector_pipeline pytest pipeline/` -- 666 passed (vorher 663, drei neue Tests).
- `uv run --package squadvector_api pytest api/` -- 258 passed, unverändert.
- `grep -rEn "import (torch|cv2|scipy|transformers|trackers)" api/src core/src` -- keine Treffer, serving-lean hält.
- Schwellen-Grep in `vision_aggregation.py` -- 6 Treffer, alle als `aggregation.<name>`, kein Zahlen-Literal.
- Loader -- `9 2 8.0`.
- Fünfte AC: `git diff 58c81b5 HEAD -- core/src/squadvector_core/vision_aggregation.py` berührt keine Zeile von `erkenne_ereignisse`, `_besitz`, `_pass_ereignisse` oder `_schuss_ereignisse` (0 Treffer), `vision.heuristik_guete` bleibt gültig.
- `grep -rniE "player_id|trikot|jersey|shirt_number" ...messbasis-*` -- keine Treffer (AR-5, AD-3). Alle drei JSON sind strikt parsbar, kein `NaN`-Literal.
- `cv-messbasis` wurde in diesem Pass nicht neu gefahren, weil keine Änderung eine gemessene Zahl berührt.

### Restrisiken

- Befund 1 mischt Identitäts-Wechsel und Detektions-Ausfall in eine Zahl. Die Fußnote sagt es ausdrücklich, die Trennung liegt im Ledger.
- Die Wirkung der Änderung auf Distanz und Sprintzahl eines echten Laufs ist nicht gemessen, sie steht im Ledger. Fragmentweises `_sprints` kann einen durchgehenden Sprint mit einem fehlenden Frame in zwei zu kurze Episoden zerlegen, also gegenläufig zur Absicht wirken.
- Bei einem Median von vier Frames je Fragment kürzt `_savgol` sein Fenster fast immer auf die Fragment-Länge. Ob die Anhebung von 5 auf 9 in der Praxis überhaupt greift, ist damit offen und liegt als eigener Ledger-Eintrag daneben.
- `messbasis-fragmentlaengen.json` ist 1,9 MB groß, weil der Task die Rohdaten je Fragment verlangt.
- Der Beschleunigungs-Filter greift beim ersten Schritt jedes Fragments nicht, weil dort kein Vorgänger existiert. Bei einem Median von vier Frames ist das ein erheblicher Anteil aller Schritte. Der Kommentar im Code benennt die blinde Stelle, geschlossen wird sie erst, wenn die Fragmente länger werden (Story 8.8).
