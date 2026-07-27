---
title: 'Story 8.7: Ehrliche Auslieferung mit Verweigerung statt Scheinpräzision'
type: 'feature'
created: '2026-07-27'
status: 'done'
baseline_revision: 'babe62bd9cf8e966d33d4e78034871b439dd7237'
final_revision: 'dadbba7b35af4ebf07e11da5a02c5a16fb20aaf8'
review_loop_iteration: 0
followup_review_recommended: false
context: []
warnings: [oversized]
---

<intent-contract>

## Intent

**Problem:** Die Ergebnisansicht zeigt heute jede Zahl, die aus den Artefakten kommt, und hängt bei schlechter Qualität nur den Tag "Eingeschränkt belastbar" daneben. Gemessen liegt die Track-Abdeckung bei 0,076 bis 0,18, ein Fragment lebt im Median 4 Frames und die Ball-Erkennung hat nie eine belegte Precision gehabt (Recall der Pässe 0,03, Schüsse 0 von 8). Eine Distanz über 81 Zeilen für rund 22 Personen ist damit keine Spieler-Kennzahl, sondern eine Zahl mit einer Fußnote. Ein Trainer, der nicht weiß, dass die Distanz geraten ist, trifft Aufstellungsentscheidungen darauf.

**Approach:** Die API liefert unterhalb der Belastbarkeitsschwelle keine Zahl mehr, sondern eine typisierte Absenz mit deutschem Erklärtext (AR-11), und das Frontend rendert die betroffenen Zellen als Gapbox. Betroffen sind die vier Track-Kennzahlen unterhalb der Abdeckungs-Schwelle sowie Ballbesitz, Pässe und Schüsse, solange `vision.heuristik_guete.ball_praezision` unbelegt ist. Die Tabelle heißt danach, was sie zeigt: Track-Fragmente, mit ihrer Gesamtzahl neben der erwarteten Personenzahl.

## Boundaries & Constraints

**Always:**
- Alle Schwellen und die erwartete Personenzahl kommen aus `configs/domain.yaml` und fließen über `meta.parameters` aus (AR-13). **Reihenfolge zwingend: erst der Config-Key, dann das Loader-Feld**, ein Loader, der einen fehlenden Schlüssel liest, bricht `load_vision_config` und damit jeden Vision-Pfad.
- Genau eine Quelle je Schwelle. Die Belastbarkeitsschwelle der Track-Kennzahlen ist das bereits vorhandene `vision.qualitaet.track_abdeckung_min`, **kein zweiter Schwellenwert daneben** (Herleitung in den Design Notes).
- Verweigert heißt verweigert: die betroffenen Zahlenfelder werden `null` **und** tragen ihre Absenz. Ein naiver Leser darf keine alte Zahl mehr sehen (AR-11, nie 0, nie Interpolation).
- `abdeckung: null` verweigert **nicht**. Unbekannt ist nicht schlecht, die Regel steht seit Story 8.5 und bleibt.
- Die deutschen Erklärtexte entstehen im Backend aus dem Config-Stand und nennen Grund und Schwelle im Klartext, nie einen Code (AR-11, UX-DR15).
- Die Verweigerung gilt auf beiden Wegen in den Team-Slot: beim Lesen aus `metrics/team_kennzahlen.json` **und** nach einer Team-Korrektur aus der In-Memory-Re-Aggregation. Beide laufen durch `_team_slot_aus_roh`.
- Jede Änderung an den Pydantic-Modellen zieht `npm run codegen` nach sich, sonst bricht der Web-Build am Drift-Check (AD-7).

**Block If:**
- Nichts. Alle Entscheidungen sind hier festgezurrt, die Story hat kein Gate und keine offene Fachfrage.

**Never:**
- Keine Umbenennung von `track_id`, `tracks` oder einer Artefakt-Spalte. Nur die deutsche Beschriftung im Frontend wird zu "Fragment", der API- und Artefakt-Vertrag bleibt unangetastet.
- Kein Untergrenzen-Schwellenwert für die Ball-Precision. Verweigert wird bei **unbelegt** (`null`), nicht bei "zu niedrig", einen Boden ohne Messung zu erfinden wäre genau die Scheinpräzision, die diese Story entfernt.
- Keine Verweigerung von Positionen, Heatmaps, `abdeckung`, `verworfene_schritte`, `frames_mit_ball` oder `ball_abdeckung_anteil`. Das sind Messungen über die Messung selbst und der Beleg der Verweigerung, nicht die verweigerte Behauptung.
- Kein Umbau der Aggregation, der Kalibrierung oder des Trackings. `core/src/squadvector_core/vision_aggregation.py` und alles unter `pipeline/src/squadvector_pipeline/vision/` bleiben unberührt.
- Kein Detektor-Nachtraining, keine metrische Assoziation, keine Ball-Sonde (8.8 bis 8.10).
- Keine neue Runtime-Dependency, kein Import von torch, cv2 oder scipy in `api` oder `core` (AD-6, serving-lean).

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Track unter der Schwelle | `abdeckung` 0,42 bei `track_abdeckung_min` 0,85 | `distanz_m`, `geschwindigkeit_schnitt_m_s`, `geschwindigkeit_spitze_m_s`, `sprints` sind `null`, `kennzahlen_absenz` trägt `below_threshold` plus Erklärtext | Kein Fehler |
| Track auf oder über der Schwelle | `abdeckung` 0,90 | Alle vier Zahlen unverändert, `kennzahlen_absenz` ist `null` | Kein Fehler |
| Track ohne gemessene Abdeckung | `abdeckung` `null` | Keine Verweigerung, die Zahlen kommen unverändert durch (AR-11) | Kein Fehler |
| Ball-Precision unbelegt | `heuristik_guete.ball_praezision` `null` | Je Team `ballbesitz_anteil`, `ballbesitz_frames`, `paesse`, `schuesse` `null`, dazu `schuesse_ohne_team` `null`, `ball_absenz` gesetzt | Kein Fehler |
| Ball-Precision belegt | `ball_praezision` 0,7 | Alle Team-Zahlen unverändert, `ball_absenz` ist `null`, Ball-Positionen bleiben im Slot | Kein Fehler |
| Replay bei unbelegter Ball-Precision | Positionen mit `klasse == "ball"` | Ball-Zeilen fehlen im Positionen-Slot, `ball_absenz` trägt den Grund, das Replay rendert keinen Ball-Marker | Kein Fehler |
| Team-Korrektur bei unbelegter Ball-Precision | POST Korrektur, danach Re-Aggregation | Die neu gerechneten Team-Werte sind ebenso verweigert, der Positionen-Slot behält sein `ball_absenz` und bleibt ohne Ball-Zeile, `manuelle_korrektur` bleibt korrekt gesetzt | Kein Fehler |
| Lauf nicht fertig | `zustand != tracking_fertig` | Unverändert `not_covered` auf allen vier Slots, keine Verweigerungs-Logik | Kein Fehler |
| Artefakt fehlt oder ist kaputt | `track_kennzahlen.parquet` unlesbar | Unverändert `source_failed` auf dem Slot, kein 500er (AR-7) | Kein Fehler |

</intent-contract>

## Code Map

- `configs/domain.yaml` -- `vision.auswahl_gate.berichtete_kennzahlen` (Z. 572-574, die zwei neu zu verankernden Werte), `vision.qualitaet` (Z. 634-638, `track_abdeckung_min: 0.85` ist die Belastbarkeitsschwelle), `vision.heuristik_guete` (Z. 700-719, Muster für Messfelder mit `null` und dem `quelle`-Pfad).
- `core/src/squadvector_core/vision.py` -- `QualitaetConfig` (Z. 131), `HeuristikGueteConfig` (Z. 206, Docstring erklärt die `None`-Semantik), `VisionConfig` (Z. 223), `_ganzzahl` (Z. 273), `_mess_wert` (Z. 291, erlaubt `null`, verlangt den Schlüssel), `_load_qualitaet` (Z. 364), `_load_heuristik_guete` (Z. 494, Muster für den Schlüssel-Guard).
- `api/src/squadvector_api/main.py` -- `VisionQualitaetParameters` (Z. 170), `VisionParameters` (Z. 183), `Absence` (Z. 328, Enum `not_covered|below_threshold|source_failed|no_prediction`), `_vision_response_meta` (Z. 3433, `qualitaet`-Block Z. 3474-3479), `VisionTrackKennzahl` (Z. 3545, `abdeckung_degradiert` Z. 3566), `VisionTeamZeile` (Z. 3590), `VisionTeamData` (Z. 3602), `VisionPositionenData` (Z. 3647), `_TRACK_KENNZAHLEN_SPALTEN` (Z. 4505), `_track_degradiert` (Z. 4567, die fertige Prädikat-Funktion), `_lies_track_kennzahlen` (Z. 4576), `_team_slot_aus_roh` (Z. 4600, **beide Wege in den Team-Slot laufen hier durch**), `_lies_team_kennzahlen` (Z. 4634), `_lies_positionen` (Z. 4645), `_wende_team_korrektur_an` (Z. 4767, Rückgabe über `_team_slot_aus_roh` Z. 4870), `_ergebnis_data` (Z. 4873).
- `web/src/app/video-analyse/[analyseId]/ergebnisansicht.tsx` -- `Gapbox` (Z. 64, Panel-Ebene), `BelastbarTag` (Z. 86, das Idiom für die Zell-Gapbox: `FokusTooltip` plus gestrichelter Rahmen), `belastbarGrundAbdeckung` (Z. 116, deutscher Satz aus `meta.parameters`), `KennzahlenTabelle` (Z. 158, `Kopf` Z. 216, Zeilen Z. 331-369), `TeamPanel` (Z. 379), `ReplayPanel` (Z. 495), `Panel` (Z. 506, Titel), Korrektur-Dialog (Z. 730-781, Beschriftung "Track"), `GuetePanel` (Z. 792).
- `web/src/components/empty-state.tsx` -- `EmptyState` (gestrichelte Border, zentrierte Erklärung), die Panel-Gapbox, **nicht** für eine Tabellenzelle geeignet.
- `web/src/components/charts/chart-basis.tsx` -- `formatWert` (Z. 40, `null` wird "–"), `FokusTooltip` (Z. 85, tastatur- und touch-erreichbar, nie hover-only).
- `web/src/components/charts/feld-replay.tsx` -- Ball-Marker (Z. 211-216, rendert nur bei `frame.ball !== null`), `gruppiereFrames` (Z. 53-64, liest `klasse === "ball"`).
- `web/scripts/codegen.sh` und `web/scripts/check-drift.sh` -- die Codegen-Kette, `npm run codegen` in `web/` regeneriert `api/openapi.json` und `web/src/lib/api/types.gen.ts`, der Build bricht bei Drift.
- `api/tests/test_vision_api.py` -- `_TRACK_ZEILEN` (Z. 1382, **Abdeckungen 0,42 und 0,40 liegen unter 0,85, beide Tracks werden nach dieser Story verweigert**), `_TEAM_JSON` (Z. 1398), `_GUETE_JSON` (Z. 1436), `_schreibe_echte_ergebnisse` (Z. 1444), `_echt_fertig` (Z. 1505), `test_ergebnis_fertige_analyse_liefert_drei_data_slots` (Z. 1522), `test_ergebnis_reicht_null_werte_durch_statt_null_zu_nullen` (Z. 1602), `test_track_abdeckung_degradiert_je_zeile` (Z. 1718), `test_meta_parameters_qualitaet_gefuellt` (Z. 1731), `test_korrektur_kippt_ballbesitz_und_korrigiert_label` (Z. 1740).
- `pipeline/tests/test_vision_preflight.py` -- `vision_config(**overrides)` baut die volle `VisionConfig` samt `QualitaetConfig` und `HeuristikGueteConfig` von Hand. **Die Stelle, die diese Story am leichtesten übersieht und die am teuersten bricht**: fünf Testmodule importieren die Fixture. Story 8.6 ist an derselben Stelle schon einmal aufgelaufen, ihr Code Map nennt sie mit demselben Warnhinweis.
- `core/tests/test_vision.py` -- `_GUT`-YAML (Z. 12 ff.), `_HEURISTIK_GUETE_SCHLUESSEL` und `_AGGREGATION_SCHLUESSEL` (Z. 332 ff., parametrisieren die Pflichtschlüssel-Tests), `test_repo_domain_yaml_carries_vision_auswahl_gate` (Assertions auf `berichtete_kennzahlen` Z. 250-253), `test_repo_domain_yaml_carries_vision_heuristik_guete` (Z. 478, prüft die **exakte** Schlüsselmenge).
- `studie/planning-artifacts/sprint-change-proposal-2026-07-26.md` -- Abschnitt 4.1 (FR-42/FR-43 neu) und 4.3 (die Herleitung der zwei berichteten Kennzahlen).
- `studie/implementation-artifacts/befunde-cv-genauigkeit-2026-07-26.md` -- die Messgrundlage jeder Zahl dieser Story.

## Tasks & Acceptance

**Execution:**
- [x] `configs/domain.yaml` -- drei Edits, keine weiteren. (a) `vision.auswahl_gate.berichtete_kennzahlen`: `track_abdeckung: 0.60` und `id_wechsel_pro_spieler_10min: 30.0`, mit Beleg-Kommentar im Wortlaut des Correct Course vom 2026-07-26, Abschnitt 4.3 (1,5 wird in der gesichteten Literatur von keiner Arbeit erreicht, der beste Wert für ein vergleichbares Setting liegt hochgerechnet bei 15 bis 45, arXiv:2204.04049, und 0,90 ist bei Recall 0,658 selbst bei perfekter Assoziation unerreichbar). Sie bleiben berichtet und nicht blockierend. (b) `vision.qualitaet`: neu `erwartete_personen: 22`, Kommentar nennt 2 mal 11 Feldspieler als die Zahl, gegen die die Fragmentzahl gestellt wird, und dass ein späterer Slot-Deckel (Story 8.9) davon abgeleitet würde, statt eine zweite Quelle aufzumachen. (c) `vision.heuristik_guete`: neu `ball_praezision: null`, `ball_recall: null`, `ball_stichprobe: null`, Kommentar sagt, dass `null` die Ausgangslage ist und Ballbesitz, Pässe und Schüsse deshalb verweigert werden, bis eine belegte Ball-Precision vorliegt. Nicht schreiben, dass Story 8.10 die Werte liefert: 8.10 ist eine Sonde und stellt zuerst fest, ob auf dem vorhandenen Material überhaupt messbar ist, das Referenzsegment trägt keine Ball-Annotation.
- [x] `core/src/squadvector_core/vision.py` -- `QualitaetConfig` um `erwartete_personen: int`, `_load_qualitaet` liest es über `_ganzzahl(..., minimum=1)`. `HeuristikGueteConfig` um `ball_praezision`, `ball_recall`, `ball_stichprobe`, `_load_heuristik_guete` liest alle drei über `_mess_wert` (Schlüssel Pflicht, Wert darf `null` sein). Keine weiteren Felder, keine Guards über die bestehenden hinaus.
- [x] `core/tests/test_vision.py` -- `_GUT`-YAML um die vier neuen Schlüssel ergänzen, `_HEURISTIK_GUETE_SCHLUESSEL` um die drei Ball-Felder, ein `_QUALITAET_SCHLUESSEL`-Analog für die Pflichtschlüssel-Parametrisierung von `vision.qualitaet` anlegen (heute deckt sie nur kalibrierung, aggregation und heuristik_guete ab). Assertions nachziehen: `berichtete_kennzahlen == {"track_abdeckung": 0.60, "id_wechsel_pro_spieler_10min": 30.0}`, `qualitaet.erwartete_personen == 22`, die drei Ball-Messfelder sind in der Repo-Config vorhanden und `null`.
- [x] `api/src/squadvector_api/main.py` -- der Verweigerungs-Pfad, chirurgisch:
  - `VisionQualitaetParameters` um `erwartete_personen: int`, in `_vision_response_meta` aus `config.qualitaet` befüllen.
  - `VisionTrackKennzahl` um `kennzahlen_absenz: Absence | None = None`. Docstring sagt: ist es gesetzt, sind `distanz_m`, `geschwindigkeit_schnitt_m_s`, `geschwindigkeit_spitze_m_s` und `sprints` `null` und dürfen nie als Zahl gerendert werden.
  - `_lies_track_kennzahlen`: greift `_track_degradiert` (dieselbe Schwelle, dieselbe null-Regel) und nullt bei `True` die vier Felder, bevor das Modell gebaut wird, plus `kennzahlen_absenz=Absence(code="below_threshold", erklaerung=...)`. Der Text nennt gemessene Abdeckung und Schwelle in Prozent und die vier betroffenen Kennzahlen, gebaut aus `config.qualitaet.track_abdeckung_min`, kein Zahlen-Literal.
  - `VisionTeamData` um `ball_absenz: Absence | None = None`. `_team_slot_aus_roh` bekommt die Config als Parameter: ist `config.heuristik_guete.ball_praezision is None`, werden je Team-Zeile `ballbesitz_anteil`, `ballbesitz_frames`, `paesse` und `schuesse` sowie `schuesse_ohne_team` auf `null` gesetzt und `ball_absenz` gefüllt (`below_threshold`, deutscher Grund: für die Ball-Erkennung dieses Laufs liegt keine belegte Genauigkeit vor). `frames_verarbeitet`, `frames_mit_ball`, `frames_mit_ballbesitz`, `ball_abdeckung_anteil` und `hinweis` bleiben, sie sind der Beleg. Beide Aufrufer (`_lies_team_kennzahlen`, `_wende_team_korrektur_an`) reichen die Config durch.
  - `VisionPositionenData` um `ball_absenz: Absence | None = None`. `_lies_positionen` bekommt die Config: bei unbelegter Ball-Precision fallen die Zeilen mit `klasse == "ball"` aus dem Slot und `ball_absenz` trägt denselben Grund. Die Spieler-Zeilen bleiben unangetastet, Heatmaps ändern sich nicht.
  - `_wende_team_korrektur_an` baut den Positionen-Slot neu auf (`VisionPositionenData(positionen=neue_pos)`, Z. 4809) und würde `ball_absenz` dabei fallen lassen. Das Feld muss mitgenommen werden, sonst verliert das Replay nach einer Korrektur seine Erklärung. Der Kennzahlen-Slot ist davon nicht betroffen, `model_copy` erhält `kennzahlen_absenz`. Die Re-Aggregation selbst liest die Positionen frisch aus dem Parquet (`_rechne_team_kennzahlen_neu`, Z. 4819) und ist von den entfernten Ball-Zeilen unabhängig.
  - `_ergebnis_data` reicht `config` an `_lies_positionen` und `_lies_team_kennzahlen` durch. Kein sonstiger Umbau, die `not_covered`- und `source_failed`-Zweige bleiben wie sie sind.
- [x] `api/tests/test_vision_api.py` -- die Fixtures tragen heute Abdeckungen unter der Schwelle und keine belegte Ball-Precision, die bestehenden Ergebnis-Tests gehen deshalb rot. Erst die Fixture erweitern, dann die Tests nachziehen:
  - `_schreibe_echte_ergebnisse` um einen Parameter `track_zeilen=None` (Default `_TRACK_ZEILEN`), damit ein Test eine Zeile über der Schwelle schreiben kann, plus einen Helfer, der `main._vision_config` mit einer über `dataclasses.replace` belegten `ball_praezision` monkeypatcht.
  - Neue Tests: Track unter der Schwelle liefert vier `null` plus `kennzahlen_absenz.code == "below_threshold"`, Track über der Schwelle liefert die Zahlen ohne Absenz, `abdeckung: null` verweigert nicht, unbelegte Ball-Precision nullt die vier Team-Felder plus `schuesse_ohne_team` und setzt `ball_absenz`, belegte Ball-Precision liefert alles unverändert, der Positionen-Slot trägt bei unbelegter Precision keine Ball-Zeile und ein `ball_absenz`, nach einer Team-Korrektur bleibt die Verweigerung bestehen (Regression auf den zweiten Weg durch `_team_slot_aus_roh`), `meta.parameters.qualitaet.erwartete_personen == 22`.
  - Bestehende Tests anpassen statt löschen: `test_ergebnis_fertige_analyse_liefert_drei_data_slots` prüft die Zahlen künftig gegen eine Zeile über der Schwelle, `test_ergebnis_reicht_null_werte_durch_statt_null_zu_nullen` behält seine Aussage (der Unterschied zwischen "unbekannt" und "verweigert" muss danach sichtbar bleiben), `test_korrektur_kippt_ballbesitz_und_korrigiert_label` läuft gegen die belegte Ball-Precision, sonst prüft er eine Verweigerung statt eines Ballbesitz-Wechsels.
- [x] `pipeline/tests/test_vision_preflight.py` -- die Fixture `vision_config(**overrides)` baut `QualitaetConfig` und `HeuristikGueteConfig` von Hand auf. Beide sind frozen dataclasses ohne Defaults, ein neues Pflichtfeld bricht sie mit `TypeError`. `qualitaet=` um `erwartete_personen=22`, `heuristik_guete=` um `ball_praezision=None`, `ball_recall=None`, `ball_stichprobe=None` ergänzen. **Ohne diesen Task gehen fünf Testmodule rot**, die die Fixture importieren: `test_vision_tracking.py`, `test_vision_kennzahlen.py`, `test_vision_kalibrierung.py`, `test_vision_kamerabewegung.py` und `test_vision_heuristik_gate.py`. Sonst bleibt `pipeline/` unangetastet.
- [x] `studie/planning-artifacts/prds/prd-wbs_final_project-2026-07-10/prd.md` -- FR-42 und FR-43 auf die im Correct Course beschlossene Fassung ziehen, wörtlich aus `studie/planning-artifacts/sprint-change-proposal-2026-07-26.md` Abschnitt 4.1. FR-42 ersetzt den ersten Konsequenzen-Spiegelstrich (physische Metriken je anonymem Track, nur bei erreichter Track-Abdeckung als Spieler-Kennzahl lesbar, darunter typisierte Absenz). FR-43 ersetzt den Beschreibungssatz (Unterschreitung der Belastbarkeitsschwelle liefert typisierte Absenz statt einer Zahl). Diese Story implementiert genau diese zwei Sätze, sie darf sie nicht ungeschrieben lassen. AR-15 und AR-21 bleiben unangetastet, die trägt Story 8.8.
- [x] `api/openapi.json` und `web/src/lib/api/types.gen.ts` -- über `npm run codegen` in `web/` regenerieren und beide Dateien committen. Nicht von Hand editieren.
- [x] `web/src/app/video-analyse/[analyseId]/ergebnisansicht.tsx` -- die ehrliche Oberfläche:
  - Neue Zell-Komponente `GapZelle({ absence })` nach dem Idiom von `BelastbarTag`: gestrichelter Rahmen, Mono-Kurztext "nicht belegt", der volle `absence.erklaerung` hängt an `FokusTooltip` (tastatur- und touch-erreichbar) und am `aria-label`. Nie eine leere Zelle, nie ein Fehler (UX-DR3).
  - Track-Tabelle: trägt `kennzahlen_absenz` eine Absenz, rendern die vier Kennzahl-Zellen `GapZelle` statt `formatWert`. Der bisherige `BelastbarTag` an der Abdeckungs-Zelle entfällt für diese Zeilen, die Verweigerung ist die stärkere Aussage und beides nebeneinander ist Rauschen.
  - Beschriftung: Panel-Titel "Track-Fragmente", Spaltenkopf und Zeilenkopf "Fragment" statt "Track", ebenso die `sr-only`-Texte, der Korrektur-Button und der Dialog-Titel. Feldnamen und IDs bleiben unverändert.
  - Über der Tabelle: die Gesamtzahl der Spieler-Fragmente neben `meta.parameters.qualitaet.erwartete_personen`, dazu ein deutscher Satz, warum eine Person in mehreren Zeilen auftauchen kann (verliert die Erkennung sie kurz, beginnt ein neues Fragment mit neuer Nummer). Die Zahl kommt aus `meta.parameters`, kein Literal im Code.
  - Team-Panel: bei gesetztem `ball_absenz` rendern Ballbesitz, Pässe und Schüsse als `GapZelle`, der Erklärtext kommt aus dem Backend.
  - Replay-Panel: bei gesetztem `ball_absenz` auf dem Positionen-Slot eine Zeile unter dem Replay mit dem Erklärtext, warum kein Ball zu sehen ist.

**Acceptance Criteria:**
- Given eine fertige Analyse, when die Ergebnis-Response gelesen wird, then trägt keine Track-Zeile unterhalb von `qualitaet.track_abdeckung_min` eine der vier Kennzahlen als Zahl, jede trägt stattdessen `kennzahlen_absenz` mit deutschem Erklärtext, und ein Test bricht, wenn wieder eine Zahl erscheint.
- Given `heuristik_guete.ball_praezision` ist `null`, when Ballbesitz, Pässe und Schüsse angefragt werden, then sind alle drei je Team `null` mit gesetztem `ball_absenz`, nichts ist mit 0 aufgefüllt, und der Positionen-Slot trägt keine Ball-Zeile.
- Given dieselbe Analyse und eine angewandte Team-Korrektur, when die Ergebnis-Response erneut gelesen wird, then gilt dieselbe Verweigerung, weil beide Wege in den Team-Slot durch dieselbe Funktion laufen.
- Given die Ergebnis-Response, when `meta.parameters` gelesen wird, then stehen dort `track_abdeckung_min` und `erwartete_personen`, und in `api/src` steht keine dieser Zahlen als Literal.
- Given `configs/domain.yaml`, when `vision.auswahl_gate.berichtete_kennzahlen` gelesen wird, then trägt es `track_abdeckung: 0.60` und `id_wechsel_pro_spieler_10min: 30.0` mit Beleg-Kommentar, beide weiterhin berichtet und nicht blockierend.
- Given die geänderten Pydantic-Modelle, when der Web-Build läuft, then besteht der Drift-Check, weil `api/openapi.json` und `web/src/lib/api/types.gen.ts` mitregeneriert wurden.
- Given der Correct Course vom 2026-07-26, when FR-42 und FR-43 im PRD gelesen werden, then tragen beide die dort beschlossene Fassung, in der eine Kennzahl unterhalb ihrer Belastbarkeitsschwelle als typisierte Absenz mit deutschem Erklärtext statt als Zahl ausgeliefert wird. Story 8.6 hat diese zwei Sätze ausdrücklich dieser Story zugeordnet.

## Spec Change Log

## Review Triage Log

### 2026-07-27 — Review pass
- intent_gap: 0
- bad_spec: 0
- patch: 10: (high 0, medium 2, low 8)
- defer: 5: (high 0, medium 3, low 2)
- reject: 5: (high 0, medium 1, low 4)
- addressed_findings:
  - `[medium]` `[patch]` Der Erklärtext der Ball-Verweigerung hing ausschließlich in den Team-Karten und wäre unsichtbar gewesen, sobald der Lauf keine Team-Zeile erzeugt. Neue Komponente `GapGrund` rendert ihn einmal auf Panel-Ebene, oberhalb des Team-Grids.
  - `[medium]` `[patch]` `GapZelle` kapselte `FokusTooltip` und erzeugte damit vier Tab-Stopps je verweigerter Zeile mit demselben Vierzig-Wort-Label, bei 81 Fragmenten 324 Stück. `GapZelle` ist jetzt ein reiner, nicht fokussierbarer Kurztext, der Grund steht einmal sichtbar über der Tabelle (`GapGrund`). Sichtbarer Text erfüllt UX-DR17 strenger als ein Tooltip, den man erst ansteuern muss.
  - `[low]` `[patch]` Der Kurztext "nicht belegt" widersprach in den Track-Zellen der danebenstehenden Abdeckungszahl. Track-Zellen tragen jetzt "zu wenig Spur", die Ball-Zellen weiterhin "nicht belegt".
  - `[low]` `[patch]` Der Positionen-Slot kann leer sein, weil die Ball-Zeilen entfernt wurden. Der `EmptyState` nannte dann "Ohne aufgezeichnete Feldpositionen gibt es kein Replay" als Ursache. Neuer Zweig prüft zuerst `ball_absenz` und zeigt dessen Erklärtext.
  - `[low]` `[patch]` Der Korrektur-Dialog sagte zu, Ballbesitz, Pässe und Schüsse neu zu rechnen, während dieselbe Story sie verweigert. Der Satz ist jetzt an `ball_absenz` konditioniert.
  - `[low]` `[patch]` Der Backend-Erklärtext schrieb "42%", die Oberfläche schreibt überall "42 %". Die Formatierung liegt jetzt auf `{x * 100:.0f} %`.
  - `[low]` `[patch]` Der neue Testkommentar nannte die neu verankerten Kennzahlen "erreichbar", ohne Messung dieses Systems. Ersetzt durch die Herkunft (Literatur- und Recall-Ableitung) samt gemessenem Ist-Stand.
  - `[low]` `[patch]` `erwartete_personen: 22` war als "2 mal 11 Feldspieler" und im UI als "erwartete Personen auf dem Feld" beschriftet. 11 je Team schließt den Torwart ein, und Personen auf dem Feld sind mit Schiedsrichtergespann mehr. Kommentar und UI-Satz sagen jetzt "Spieler" und nennen die Zahl ausdrücklich als Bezugsgröße, nicht als Obergrenze.
  - `[low]` `[patch]` Die Umbenennung Track auf Fragment war unvollständig: Heatmap-Überschrift, Heatmap-Legende, Heatmap-`aria-label` und der leere Tabellenzustand trugen weiter "Track". Alle vier nachgezogen, Feldnamen und IDs unverändert.
  - `[low]` `[patch]` Die Kante `abdeckung == track_abdeckung_min` war von keinem Test gedeckt, ein Wechsel von `<` auf `<=` wäre unbemerkt durchgegangen. `_TRACK_ZEILEN_BELASTBAR` trägt jetzt eine Zeile mit exakt 0,85, der Test prüft sie auf `kennzahlen_absenz is None`.

### 2026-07-27 — Review pass (Folge-Review)
- intent_gap: 0
- bad_spec: 0
- patch: 5: (high 0, medium 1, low 4)
- defer: 1: (high 0, medium 0, low 1)
- reject: 14: (high 0, medium 5, low 9)
- addressed_findings:
  - `[medium]` `[patch]` Der über die Tabelle gehobene Erklärtext war zeilengenau ("Dieses Fragment ist nur in 42 %") und stammte aus der ersten verweigerten Zeile der unsortierten Liste. Über 81 Fragmenten mit verschiedenen Abdeckungen behauptete er die Zahl einer einzelnen Zeile für alle. Neuer Helfer `verweigerungsGrundAbdeckung` nennt über der Tabelle nur die Schwelle aus `meta.parameters` (Idiom von `belastbarGrundAbdeckung`), der zeilengenaue Backend-Satz hängt jetzt als `sr-only` an der ersten verweigerten Zelle seiner Zeile, ohne einen Tab-Stopp zu erzeugen.
  - `[low]` `[patch]` `ball_absenz` wurde am Positionen-Slot gesetzt, sobald `ball_praezision` unbelegt war, auch wenn der Lauf gar keine Ball-Zeile erzeugt hatte. Der leere Slot bekam dann die Ball-Verweigerung als Ursache, obwohl nichts entfernt wurde. `_lies_positionen` setzt das Feld jetzt nur noch, wenn wirklich eine Zeile weggefallen ist, ein neuer Test pinnt das.
  - `[low]` `[patch]` Der Verweigerungstext rundete kaufmännisch: bei einer Abdeckung von 0,8451 stand dort "nur in 85 % der verarbeiteten Frames verfolgt, belastbar ab 85 %", ein Satz, der die eigene Verweigerung widerlegt. Die gemessene Abdeckung wird jetzt abgerundet, ein Test pinnt die Kante.
  - `[low]` `[patch]` Die `figcaption` des Replays kündigte Screenreadern weiterhin "Spieler- und Ball-Positionen" an, während der Ball strukturell nie erscheinen kann. Der Satz hängt jetzt daran, ob überhaupt ein Frame einen Ball trägt.
  - `[low]` `[patch]` Die Fragmentzahl über der Tabelle hatte keine Einzahlform ("1 Spieler-Fragmente").

## Design Notes

**Warum keine zweite Schwelle neben `track_abdeckung_min`.** Naheliegend wäre ein zweistufiges Modell: oberhalb der Schwelle die Zahl, dazwischen der Tag "Eingeschränkt belastbar" aus Story 8.5, darunter die Verweigerung. Das kostet einen zweiten Config-Wert, und für den gibt es keinen Messpunkt. 0,85 ist die einzige belegte Marke, die wir haben, jeder zweite Wert daneben wäre geraten, also genau die Scheinpräzision, die diese Story entfernt (AR-13, eine Quelle je Schwelle). Die Folge ist gewollt und muss beim Review nicht als Regression von 8.5 gemeldet werden: der Zeilen-Tag "Eingeschränkt belastbar" verschwindet, weil jede Zeile, die ihn getragen hätte, jetzt ihre Kennzahlen verweigert. Der Tag bleibt dort, wo er weiterhin trägt, an der Gesamt-Abdeckung und an der Kalibrierungs-Degradation im Qualitäts-Panel, und `abdeckung_degradiert` bleibt im Vertrag, weil es die Verweigerung ist, die die API selbst fällt.

**Warum die Verweigerung an `null` hängt und nicht an einem Precision-Boden.** Für den Ball gibt es heute überhaupt keine Messung, `ball_praezision` startet als `null`. Ein Boden wie 0,5 wäre eine Zahl ohne Herkunft. Story 8.10 setzt eine Sonde an und stellt zuerst fest, ob auf dem vorhandenen Material überhaupt gemessen werden kann: das Referenzsegment trägt keine Ball-Annotation, die Güte kann dort ausgewiesen ungemessen bleiben. Solange keine belegte Precision vorliegt, ist "unbelegt" der einzige ehrliche Zustand, und die Regel dafür ist eine Zeile. Ob ein Boden nötig wird, entscheidet erst die Story, die eine belegte Zahl in der Hand hat.

**Warum ein Absenz-Objekt je Zeile und nicht je Feld.** Ein Slot-Objekt `{data, absence}` je Kennzahl wäre der lehrbuchreine Weg, kostet aber vier verschachtelte Modelle, den Spread-Konstruktor aus dem Parquet und einen Frontend-Umbau der ganzen Tabelle. Der Grund ist für alle vier Kennzahlen derselbe (die Abdeckung dieser Zeile), also trägt ein Objekt je Zeile dieselbe Information bei einem Bruchteil des Diffs. Dasselbe gilt für den Team-Slot: ein `ball_absenz` deckt Ballbesitz, Pässe und Schüsse beider Teams ab, weil ein einziger fehlender Beleg alle drei trägt.

**Warum die Ball-Zeilen aus dem Positionen-Slot fallen.** Das Replay darf keinen Ball zeigen (UX-DR13). Das ließe sich im Frontend abschalten, wäre dann aber ein Versprechen, das ein späterer Umbau still bricht. Fehlen die Zeilen, kann kein Marker entstehen, die Garantie ist strukturell. `gruppiereFrames` behandelt ballfreie Frames bereits als `ball: null` (feld-replay.tsx Z. 53-64), es ist am Frontend nichts zu ändern außer dem Erklärsatz.

**Nebenwirkung auf die Sortierung.** Die Tabelle sortiert per Default absteigend nach `distanz_m`. Sind alle Distanzen verweigert, greift der bestehende Tiebreaker über die Fragment-Nummer, und die Reihenfolge bleibt deterministisch. Das ist kein Fehler und braucht keinen Umbau der Sortierung. Die Sortierköpfe bleiben bedienbar, weil ein Lauf mit besserem Material wieder Zahlen liefert.

**Fixture-Falle.** `_TRACK_ZEILEN` in `api/tests/test_vision_api.py` trägt Abdeckungen von 0,42 und 0,40, `_TEAM_JSON` trägt Ballbesitz und Ereignisse, und die Tests lesen die echte `configs/domain.yaml`. Nach dem API-Edit sind alle Ergebnis-Tests rot, bevor eine Zeile Testcode falsch ist. Das ist erwartet, nicht überraschend, und die Reihenfolge im Task-Block (erst Fixture-Parameter, dann Tests) fängt es ab.

## Verification

**Commands:**
- `uv run --package squadvector_core pytest core/` -- erwartet: alle Tests grün, mindestens auf dem Stand von 210, neue Config-Schlüssel-Tests inklusive.
- `uv run --package squadvector_api pytest api/` -- erwartet: alle Tests grün, mindestens auf dem Stand von 258, neue Verweigerungs-Tests inklusive.
- `uv run --package squadvector_pipeline pytest pipeline/` -- erwartet: grün, mindestens auf dem Stand von 666, ohne neue Tests. Berührt wird hier ausschließlich die Fixture `vision_config`. Ein `TypeError` in `test_vision_tracking`, `test_vision_kennzahlen`, `test_vision_kalibrierung`, `test_vision_kamerabewegung` oder `test_vision_heuristik_gate` heißt, dass die Fixture nicht um die neuen Pflichtfelder ergänzt wurde. Ein Fehler beim Laden der Config heißt dagegen, dass der Loader vor dem Config-Key editiert wurde.
- `uv run --package squadvector_core python -c "from squadvector_core.vision import load_vision_config as l; c=l(); print(c.qualitaet.erwartete_personen, c.heuristik_guete.ball_praezision, c.auswahl_gate.track_abdeckung, c.auswahl_gate.id_wechsel_pro_spieler_10min)"` -- erwartet: `22 None 0.6 30.0`, belegt Config und Loader gemeinsam.
- `grep -nE "0\.85|22|track_abdeckung_min|erwartete_personen" api/src/squadvector_api/main.py` -- erwartet: nur Zugriffe über `config.qualitaet.<name>`, kein Zahlen-Literal einer Schwelle (AR-13).
- `grep -rEn "import (torch|cv2|scipy|transformers|trackers)" api/src core/src` -- erwartet: keine Treffer (AD-6, serving-lean).
- `git status --porcelain core/src/squadvector_core/vision_aggregation.py pipeline/src/` -- erwartet: leer. Die Story fasst weder die Aggregation noch Pipeline-Produktivcode an, nur die Test-Fixture unter `pipeline/tests/`.
- `cd web && npm run codegen && npm run build` -- erwartet: Drift-Check ok, Build grün. Der Build ist zugleich der Typecheck der Frontend-Änderung, eine eigene Web-Test-Infrastruktur gibt es nicht (deferred-work.md, Story 1.2).

**Manual checks (if no CLI):**
- Die Ergebnisansicht einer Analyse mit schlechtem Material öffnen: die Tabelle heißt "Track-Fragmente", nennt Fragmentzahl und erwartete Personenzahl, die vier Kennzahl-Spalten stehen als gestrichelte Zellen mit Erklärung im Tooltip, Ballbesitz, Pässe und Schüsse ebenso, das Replay zeigt keinen Ball und sagt darunter warum.
- Die Erklärtexte per Tastatur erreichen (Tab auf die Zelle, Tooltip erscheint), nicht nur per Maus-Hover (UX-DR17, hover-only ist verboten).

## Auto Run Result

Status: done

### Umgesetzte Änderung

Die API liefert unterhalb der Belastbarkeitsschwelle keine Zahl mehr, sondern eine typisierte Absenz mit deutschem Erklärtext. Betroffen sind die vier Track-Kennzahlen jeder Zeile, deren Abdeckung unter `vision.qualitaet.track_abdeckung_min` liegt, sowie Ballbesitz, Pässe und Schüsse beider Teams samt `schuesse_ohne_team`, solange `vision.heuristik_guete.ball_praezision` unbelegt ist. Die Ball-Zeilen fallen zusätzlich aus dem Positionen-Slot, damit das Replay strukturell keinen Ball-Marker bauen kann. Beide Wege in den Team-Slot laufen durch `_team_slot_aus_roh`, die Verweigerung überlebt deshalb eine manuelle Team-Korrektur. Die Oberfläche heißt die Tabelle jetzt "Track-Fragmente", nennt die Fragmentzahl neben der erwarteten Spielerzahl aus `meta.parameters` und rendert verweigerte Werte als gestrichelte Zellen mit einem einmal sichtbaren Erklärsatz.

Der Folge-Review dieses Laufs hat die Erklärtexte nachgeschärft: der sichtbare Satz über der Tabelle nennt nur noch die Schwelle, der zeilengenaue Satz bleibt an seiner Zeile, und `ball_absenz` am Positionen-Slot behauptet keine Verweigerung mehr, wenn gar keine Ball-Zeile entfernt wurde.

### Geänderte Dateien

- `configs/domain.yaml` — `berichtete_kennzahlen` neu verankert (0,60 und 30,0) mit Beleg-Kommentar, `qualitaet.erwartete_personen: 22`, `heuristik_guete.ball_praezision`, `ball_recall` und `ball_stichprobe` als `null`.
- `core/src/squadvector_core/vision.py` — `QualitaetConfig.erwartete_personen` über `_ganzzahl(minimum=1)`, `HeuristikGueteConfig` um die drei Ball-Messfelder über `_mess_wert`.
- `core/tests/test_vision.py` — `_GUT`-YAML, `_HEURISTIK_GUETE_SCHLUESSEL`, neues `_QUALITAET_SCHLUESSEL` in der Pflichtschlüssel-Parametrisierung, Repo-Assertions nachgezogen.
- `api/src/squadvector_api/main.py` — `kennzahlen_absenz` auf `VisionTrackKennzahl`, `ball_absenz` auf `VisionTeamData` und `VisionPositionenData`, `erwartete_personen` in `meta.parameters`, Verweigerungs-Logik in `_lies_track_kennzahlen`, `_team_slot_aus_roh` und `_lies_positionen`, Config-Durchreichung durch alle Aufrufer. Folge-Review: Abrundung der genannten Abdeckung, `ball_absenz` nur bei tatsächlich entfernter Ball-Zeile.
- `api/tests/test_vision_api.py` — `track_zeilen`- und `positionen_zeilen`-Parameter, Helfer für belegte Ball-Precision, drei Zeilen-Fixtures, zehn neue Verweigerungs-Tests, sechs bestehende Tests nachgezogen.
- `pipeline/tests/test_vision_preflight.py` — Fixture `vision_config` um die vier neuen Pflichtfelder, sonst unberührt.
- `studie/planning-artifacts/prds/.../prd.md` — FR-42 und FR-43 auf die Correct-Course-Fassung vom 2026-07-26.
- `api/openapi.json`, `web/src/lib/api/types.gen.ts` — ausschließlich über `npm run codegen`.
- `web/src/app/video-analyse/[analyseId]/ergebnisansicht.tsx` — `GapZelle` und `GapGrund`, Verweigerung in Track-Tabelle, Team-Panel und Replay, Fragment-Beschriftung durchgängig, Fragmentzahl gegen `erwartete_personen`. Folge-Review: `verweigerungsGrundAbdeckung` über der Tabelle, zeilengenauer Satz als `sr-only` an der Zelle, Einzahlform der Fragmentzahl.
- `web/src/components/charts/feld-replay.tsx` — die Bildunterschrift kündigt Ball-Positionen nur noch an, wenn ein Frame einen Ball trägt.

### Review-Befunde

Erster Durchgang: 10 Patches (2 medium, 8 low), 5 Punkte deferred, 5 verworfen. Einzelheiten im Triage-Log.

Folge-Review: 5 Patches (1 medium, 4 low), 1 Punkt deferred (die eingecheckten Gate-Berichte tragen weiter die alten Referenzwerte), 14 verworfen. Die verworfenen Befunde kritisieren überwiegend Entscheidungen, die der Intent-Contract oder die Design Notes ausdrücklich getroffen haben (Verweigerung als Dauerzustand bei der gemessenen Abdeckung, toter `BelastbarTag`-Zweig, `frames_mit_ballbesitz` als Beleg, Absenz-Code `below_threshold` für den Ball, die ungenutzten Felder `ball_recall` und `ball_stichprobe`) oder wiederholen bereits im Ledger stehende Punkte (NaN in `abdeckung`, Ball-Precision 0,0, fehlende Web-Test-Infrastruktur).

### Verifikation

| Kommando | Ergebnis |
|---|---|
| `uv run --package squadvector_core pytest core/` | 219 passed (Soll ≥ 210) |
| `uv run --package squadvector_api pytest api/` | 267 passed (Soll ≥ 258) |
| `uv run --package squadvector_pipeline pytest pipeline/` | 666 passed im ersten Durchgang, im Folge-Review nicht erneut gelaufen: weder `pipeline/` noch `core/src` wurden dort angefasst |
| Loader-Smoke | `22 None 0.6 30.0` |
| `grep` Schwellen-Literale in `api/src` | nur `config.qualitaet.<name>`-Zugriffe |
| `grep` schwere Imports in `api/src core/src` | keine Treffer |
| `git status` auf `vision_aggregation.py` und `pipeline/src/` | leer |
| `cd web && npm run codegen && npm run build` | Drift-Check ok, Build grün, kein regenerierter Diff |

### Restrisiken

- Die Frontend-Änderung ist nur durch den Next-Build typgeprüft, eine Web-Test-Infrastruktur gibt es nicht (deferred-work.md, Story 1.2). Die Verweigerungs-Logik selbst liegt im Backend und ist dort getestet.
- Die Zell-Gapbox weicht bewusst von der in den Tasks vorgeschriebenen Tooltip-Form ab: der Grund steht sichtbar über der Tabelle, der zeilengenaue Satz als `sr-only` an der Zelle. Kein Tab-Stopp je verweigerter Zelle.
- Bei der gemessenen Abdeckung von 0,076 bis 0,18 verweigert jede Zeile. Das ist der gewollte Endzustand dieser Story, die Tabelle wird erst mit einem besseren Detektor wieder Zahlen zeigen (Story 8.8).

