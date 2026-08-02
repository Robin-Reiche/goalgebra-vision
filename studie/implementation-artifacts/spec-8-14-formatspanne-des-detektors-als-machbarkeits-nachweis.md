---
title: 'Story 8.14: Formatspanne des Detektors als Machbarkeits-Nachweis'
type: 'feature'
created: '2026-08-01'
status: 'done'
baseline_revision: 'b02ec30433f8c5bc1c1f9e97da192dfbaa8b8f10'
final_revision: '77de59c10919aa74e35b317ff480d59bd30feecb'
review_loop_iteration: 0
followup_review_recommended: true
context: []
warnings: [oversized]
---

<intent-contract>

## Intent

**Problem:** Jede gemessene Gütezahl dieses Projekts stammt vom Referenzmaterial 117092 (3840x1906, Nachtspiel), also von 2 der 20 Dateien und einem der zehn Venues. Auf 4096x1080 liegen 14 der 20 Dateien und sieben Venues, und dort ist keine einzige Detektionsgüte gemessen. Die These der Studie behauptet über dieses Material am meisten und steht dort auf null Zahlen.

**Approach:** Eine Sonde `cv-formatspanne` inventarisiert das vorhandene Videomaterial, misst je Videoformat auf kurzen Klippen mit derselben Detektions- und Tracking-Kette wie der Voll-Lauf vier GT-freie Größen und schreibt ein Befund-Artefakt-Paar mit Laufzeit, Hardware und vollem Parameterstand. Sonde, kein Feature: kein Job, kein Server, kein Gate, keine Änderung am Auslieferungspfad.

## Boundaries & Constraints

**Always:**
- Ausschließlich GT-freie Größen: Boxen je Frame gegen `vision.qualitaet.erwartete_personen`, Sichtbarkeitsdauer je Track am Stück, Anteil sehr kurzer Sichtbarkeits-Abschnitte, Flackerrate je Frameübergang, dazu die außerhalb des Rasens verworfenen Detektionen. Jede Zahl bezieht sich auf genau einen Klipp und wird je Klipp berichtet, nie über Formate gemittelt.
- Die vier Stabilitäts-Definitionen sind rechnerisch identisch zu `studie/implementation-artifacts/overlay_flackern.py` (Z. 48 bis 97). Nur so ist der 117092-Klipp gegen den bestehenden Overlay-Befund haltbar, und nur dann ist die Formatspanne ein Vergleich statt einer zweiten Skala.
- Gemessen wird mit der Kette des Voll-Laufs und dem in der Config gewählten Kandidaten: `tracking._lade_detektor`, `preflight.rasen_maske`, `tracking._auf_rasen`, `tracking._tracke` mit `tracking._tracker_instanz`. Kein eigener Detektor, keine eigenen Schwellen, keine format-spezifische Kachelung.
- Jeder justierbare Wert genau einmal in `configs/domain.yaml` unter `vision.formatspanne`, geladen über den Core-Loader mit hartem Fehler bei Fehlen (AR-13). Jede Zahl im Block trägt ihre Herkunft im Kommentar.
- Das Artefakt weist Laufzeit je Klipp und gesamt, Hardware und den vollen Parameterstand der beteiligten Config-Abschnitte aus (AR-16, AR-22).
- Das Artefakt benennt in Markdown und JSON ausdrücklich, dass keine dieser Zahlen ein Recall ist, weil für diese Klippe keine Annotation vorliegt.
- Exit 0 heißt "der Bericht ist geschrieben", nie "die Güte ist bestanden". Exit 2 nur bei Aufruf- oder Materialfehlern, immer mit deutschem Klartext-Grund.
- Python-Code und Config-Kommentare in ASCII-Transkription wie im Bestand (`Ueberbrueckung`, `Guete`), das Markdown-Artefakt mit Umlauten.

**Block If:**
- Die Gewichte des in `vision.auswahl_gate.gewaehlt` gesetzten Kandidaten fehlen unter `data/models/` und lassen sich nicht über `cv-modelle-holen` beschaffen. Ohne Detektor gibt es nichts zu messen.
- `files/` enthält kein lesbares Videomaterial mehr.
- CUDA ist nicht verfügbar und die auf CPU hochgerechnete Gesamtlaufzeit liegt über vier Stunden. Ein Tageslauf für eine halbtägige Sonde ist eine Entscheidung, keine Ausführung.

**Never:**
- Keine Zahl, die eine Annotation braucht: kein Recall, keine Präzision, keine Aussage über die Richtigkeit einer einzelnen Box.
- Keine Änderung an `tracking.py`, `kalibrierung.py`, `kennzahlen.py` oder am Job-Pfad, keine neue API-Route, kein Web-Code, kein `npm run codegen`. Diese Story fasst Server und Frontend nicht an.
- Keine Nachjustierung von Schwellen oder Kachelung aufgrund der Messung. Die Sonde misst den ausgelieferten Stand, sie verbessert ihn nicht. Ein auffälliger Wert ist Befund, nicht Auftrag.
- Kein zweites, handgeschriebenes Befund-Dokument neben dem Artefakt-Paar. Das geschriebene Markdown ist der Befund.
- Keine Wiedereröffnung der Stories 8.1 bis 8.13, kein Anlauf auf den Kalibrier-Fit, keiner auf den Ball.
- Keine Videodatei, kein Frame, kein Roh-Track ins Repo.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Normallauf | `files/` mit 20 Dateien in vier Formaten | Inventur aller 20 Dateien im Artefakt, je Format bis zu `klippe_je_format` Klippe und höchstens einer je Venue gemessen, ein Paar `<stamm>.md` und `<stamm>.json`, Exit 0 | Kein Fehler erwartet |
| Video kürzer als Startzeit plus Klipplänge | Datei mit weniger Restlaufzeit ab `start_s` | Klipp beginnt am tatsächlich erreichten Startframe und endet am Dateiende, Artefakt nennt angeforderte und gelesene Framezahl nebeneinander | Kein Fehler, Exit 0 |
| Datei nicht lesbar | defekte oder nicht öffenbare mp4 im Verzeichnis | Inventur-Eintrag mit `status: "nicht lesbar"` und deutschem Grund, übrige Dateien und Formate werden gemessen | Kein Abbruch, Exit 0 |
| Kein einziger Klipp messbar | Verzeichnis ohne lesbare Videodatei | Kein Artefakt, deutscher Grund auf stderr | Exit 2 |
| Klipp ohne Spieler-Detektion | Detektor liefert im ganzen Klipp keine Spieler-Box | `boxen_je_frame_median: 0`, Sichtbarkeit und Flackern `null` statt 0, Klartext-Grund am Klipp | Kein Fehler, Exit 0 |
| Format mit nur einem Venue | 3840x1504, zwei Dateien, ein Venue | genau ein Klipp, Artefakt nennt je Format vorhandene Dateien, vorhandene Venues und gemessene Klippe | Kein Fehler |
| Klipp-Länge per Override gesetzt | `--klipp-s` abweichend von der Config | Artefakt führt Config-Wert und wirksamen Wert nebeneinander und nennt den Lauf ausdrücklich als Messlauf | Kein Fehler |
| Ausgabestamm zeigt in ein fehlendes Verzeichnis | `--ausgabe pfad/ohne/verzeichnis/formatspanne` | Verzeichnis wird angelegt, beide Dateien entstehen | Kein Fehler |

</intent-contract>

## Code Map

- `configs/domain.yaml` -- `vision.auswahl_gate` ab Z. 531 (`gewaehlt: b` Z. 582), `vision.tracking` ab Z. 599 (`seed` Z. 600, `batch_frames: 16` Z. 601, `praezision` Z. 609, `detektion_min_konfidenz: 0.50` Z. 610, `rasen_pruef_radius_px: 12` Z. 613, `kachelung` Z. 641 mit dem Kommentar Z. 626 bis 635, der 4x2 ausdrücklich an 3840x1906 verankert), `vision.qualitaet.erwartete_personen: 22` Z. 659, `vision.overlay.halte_fenster_s: 1.0` Z. 681 samt gemessener Tabelle Z. 666 bis 671, `vision.ball_sonde` ab Z. 947 als Muster eines Sonden-Blocks und letzter Unterabschnitt von `vision:`.
- `core/src/squadvector_core/vision.py` -- `QualitaetConfig.erwartete_personen` Z. 144, `KachelungConfig` Z. 162, `BallSondeConfig` Z. 314 (Muster eines Sonden-Blocks), `VisionConfig` ab Z. 332, Guards `_section` Z. 328, `_zahl` Z. 341 (**verwirft `<= 0`**), `_ganzzahl` Z. 350, `_load_ball_sonde` Z. 732 (Muster inklusive Plausibilitäts-Vergleich zweier Werte), `load_vision_config` Z. 761 mit dem Konstruktor-Aufruf Z. 805 und `ball_sonde=` Z. 828.
- `core/tests/test_vision.py` -- Fixture `_GUT` (ein neuer Pflicht-Block muss dort hinein, sonst brechen alle Loader-Tests), `_write_domain`, `_geaendertes_domain`, Pflicht-Sektionsliste, dazu die `test_repo_domain_yaml_carries_*`-Tests gegen die echte `configs/domain.yaml` als Muster.
- `pipeline/src/squadvector_pipeline/vision/tracking.py` -- `KLASSE_SPIELER` Z. 117, `KLASSE_BALL` Z. 118, `COCO_KLASSEN` Z. 124, `_auf_rasen` Z. 191, `_torso_farbe` Z. 208, `_Detektor` Z. 236 mit `detektiere` Z. 304, `_nms_kacheln` Z. 309, `kachel_grenzen` Z. 329, `_KachelDetektor` Z. 372, `_resolve_geraet` Z. 433, `_lade_detektor` Z. 446 (Signatur `(data_dir, kandidat, min_konfidenz, torch, *, kachelung, np, praezision)`), `_teams` Z. 737, `_tracke` Z. 793, `_tracker_instanz` Z. 864, Bilanz-Schlüssel `detektionen_verworfen_ausserhalb_rasen` Z. 733.
- `pipeline/src/squadvector_pipeline/vision/heuristik_gate.py` -- `_tracks_aus_video` Z. 133 bis 254: **der direkte Bauplan** der Frame-Schleife ohne Job-Runner (Detektor laden Z. 145, Batch-Schleife Z. 161 bis 205, Rasen-Filter Z. 166, Tracking Z. 228 bis 246). Der Rasen-Filter zählt dort nichts, er verwirft still.
- `pipeline/src/squadvector_pipeline/vision/preflight.py` -- `rasen_maske` Z. 99, HSV-Grenzen Z. 95 bis 96.
- `pipeline/src/squadvector_pipeline/vision/ball_sonde.py` -- **Formvorbild der Sonde**: `run_ball_sonde` Z. 730 (Guards, Exit-Codes, Seeds Z. 769 bis 773), `_schreibe` Z. 619 (Endung anhängen statt ersetzen, `allow_nan=False`), `_parameterstand` Z. 642, `_herkunft` Z. 656, `_markdown` Z. 438, Bericht-Dict Z. 999 mit `lauf_utc`, `fertig_utc`, `laufzeit_s`, `segment`, `hardware`, `parameter`, `kacheln`.
- `pipeline/src/squadvector_pipeline/vision/auswahl_gate.py` -- `_hardware(torch)` Z. 523 (`cpu`, `kerne`, `gpu`, `geraet`; `torch=None` meldet cpu), `_erkenne_segment` Z. 968 als zweite Vorlage einer Frames-zu-Boxen-Schleife.
- `pipeline/src/squadvector_pipeline/cli.py` -- `_resolve_data_dir` Z. 647, Subparser `cv-ball-sonde` Z. 368 bis 395, Handler `_cmd_cv_ball_sonde` Z. 1125 (lokale Schwer-Importe, Argument-Guard mit `math.isfinite`, `load_vision_config` in `try/except VisionConfigError`), Dispatch Z. 1296.
- `pipeline/tests/test_cli.py` -- `test_cv_ball_sonde_ist_geparst_und_verdrahtet` Z. 239 (Muster: Handler monkeypatchen, Argumente prüfen), Guard-Test Z. 274.
- `pipeline/tests/test_vision_ball_sonde.py` -- Muster der Sonden-Tests: reine Funktionen ohne Video, Markdown-Zusicherungen, `_schreibe`-Tests (Z. 343 Endung, Z. 358 NaN), `test_hardware_ohne_torch_meldet_cpu_und_keine_gpu` Z. 492.
- `pipeline/tests/test_vision_preflight.py` -- Z. 198 `vision.VisionConfig(**werte)`: die einzige handgebaute `VisionConfig` im Repo, sie braucht jedes neue Pflichtfeld.
- `studie/implementation-artifacts/overlay_flackern.py` -- Z. 33 bis 35 Konstanten, Z. 48 bis 97 die vier Definitionen, Z. 109 der Satz "KEIN Recall". Die Quelle der zu spiegelnden Rechnung.
- `files/` -- 20 Panorama-Dateien, alle 25 fps und rund 45 min: 14x 4096x1080 (Venues 117093, 118575, 118576, 118577, 118578, 128057, 128058), 2x 4096x1084 (132877), 2x 3840x1504 (132831), 2x 3840x1906 (117092). Mit ffprobe am 2026-08-01 nachgemessen.

## Tasks & Acceptance

**Execution:**

- [x] `configs/domain.yaml` -- Block `vision.formatspanne` als neuer letzter Unterabschnitt von `vision:` (nach `ball_sonde`, Z. 947) mit `start_s`, `klipp_s`, `kurz_abschnitt_s` und `klippe_je_format`. Jede Zahl trägt ihre Herkunft im Kommentar: `start_s: 600.0` folgt dem Protokoll der 10-Venue-Sichtprüfung (`planning-artifacts/sprint-change-proposal-2026-07-22.md:24-39`, Fenster ab Minute 10), `kurz_abschnitt_s: 0.5` ist die Schwelle aus `overlay_flackern.py:35`. `klipp_s` und `klippe_je_format` stehen zunächst provisorisch (30.0 und 7, damit der Loader und die Tests laufen) und werden **nach T-V1 in einem zweiten Durchgang festgesetzt**, dann mit der gemessenen Laufzeit je Klipp und der Hochrechnung im Kommentar. Rationale: AR-13, und eine Sonde, deren Klipp-Länge nirgends begründet ist, misst auf einer geratenen Zahl.
- [x] `core/src/squadvector_core/vision.py` -- `@dataclass(frozen=True) class FormatspanneConfig` (`start_s: float`, `klipp_s: float`, `kurz_abschnitt_s: float`, `klippe_je_format: int`), `_load_formatspanne` im Muster von `_load_ball_sonde` (`_section` plus `_zahl` plus `_ganzzahl`, `klippe_je_format` mit `minimum=1`), Pflichtfeld `formatspanne: FormatspanneConfig` in `VisionConfig` und der Aufruf in `load_vision_config`. Rationale: harter Fehler statt stillem Default, sonst misst ein Lauf ohne Config-Block auf eingebauten Zahlen.
- [x] `core/tests/test_vision.py` -- den Block in die Fixture `_GUT` aufnehmen (sonst schlagen alle bestehenden Loader-Tests fehl), dazu Happy-Path-Zusicherung, je ein Rejection-Test für fehlenden Block, fehlenden Schlüssel und einen Wert `<= 0`, sowie `test_repo_domain_yaml_carries_vision_formatspanne` gegen die echte `configs/domain.yaml`.
- [x] `pipeline/tests/test_vision_preflight.py` -- die handgebaute `VisionConfig` (Z. 198) um das neue Pflichtfeld ergänzen. Rationale: ohne diesen Schritt bricht die gesamte Preflight-Test-Datei mit `TypeError`.
- [x] `pipeline/src/squadvector_pipeline/vision/formatspanne.py` -- neues Modul, schwere Importe strikt lokal im Lauf (AD-6). Reine, ohne Video testbare Funktionen: `venue(dateiname)` (Stamm bis zum ersten Unterstrich, sonst der ganze Name), `waehle_klippe(inventur, klippe_je_format)` (gruppiert nach `breite x hoehe`, sortiert nach Dateiname, höchstens ein Klipp je Venue, Deckel je Format, nicht lesbare Dateien fallen raus) und `gt_freie_kennzahlen(paare, fps, erwartete_personen, halte_frames, kurz_abschnitt_s)`, die aus `(frame, track_id)`-Paaren die vier Größen exakt nach `overlay_flackern.py:48-97` rechnet und bei leerer Eingabe `null` statt 0 liefert. Dazu `_inventur` (je Datei Breite, Höhe, fps, Frames, Dauer, Venue, Status), `_klipp_messen` (Frame-Schleife nach dem Bauplan `heuristik_gate._tracks_aus_video`, aber mit Zähler für die vom Rasen-Filter verworfenen Spieler-Detektionen, ohne `_teams`, mit `cv2.CAP_PROP_POS_FRAMES` auf den Startframe und dem tatsächlich erreichten Startframe im Ergebnis) und `run_formatspanne(config, *, verzeichnis, ausgabe, data_dir, klipp_s=None) -> int`. Ausgabe über `ball_sonde._schreibe`, Hardware über `auswahl_gate._hardware(torch)`, Parameterstand über ein eigenes `_parameterstand` mit `formatspanne`, `tracking` (Kachelung, Konfidenz, Seed, Batch, Rasen-Radius), `qualitaet.erwartete_personen`, `overlay.halte_fenster_s` und dem gewählten Kandidaten samt Tracker. Rationale: die Sonde ist ein Messwerkzeug im Pipeline-Paket, weil dort der Detektor lebt; sie schreibt nie unter `data/` und läuft nie im Job-Pfad.
- [x] `pipeline/src/squadvector_pipeline/vision/formatspanne.py` -- die vier Größen je Klipp doppelt berichten: roh (`halte_frames = 0`) und mit `round(config.overlay.halte_fenster_s * fps)` überbrückt, dazu je Klipp `frames_gelesen`, `frames_ohne_spieler`, `spieler_detektionen`, `verworfen_ausserhalb_rasen` samt Anteil, `tracks`, `laufzeit_s`, Kachelgrenzen und Kachel-Seitenverhältnis. Markdown-Bericht mit einer Tabelle je Format, dem Inventur-Abschnitt, einem Abschnitt "Was diese Zahlen nicht sind" (kein Recall, kein Vergleich zwischen Venues bei unterschiedlicher Szene, keine Aussage über die Kalibrierung) und der Laufzeit-Tabelle. JSON trägt `hinweis_kein_recall` als eigenen Top-Level-Schlüssel. Rationale: das Dashboard zeigt den überbrückten Zustand, der Detektor liefert den rohen; nur beide nebeneinander sind gegen den bestehenden Overlay-Befund haltbar (`configs/domain.yaml:666-671`).
- [x] `pipeline/src/squadvector_pipeline/cli.py` -- Subparser `cv-formatspanne` nach `cv-ball-sonde` mit `--verzeichnis` (Pflicht), `--ausgabe` (Pflicht, Stamm) und `--klipp-s` (optional, Messlauf-Override), Handler `_cmd_cv_formatspanne` (lokale Schwer-Importe, `_resolve_data_dir`, `load_vision_config` in `try/except VisionConfigError`, `--klipp-s` nur endlich und größer 0 sonst Exit 2 mit deutschem Grund) und die Dispatch-Zeile. Rationale: ohne Dispatch-Zeile fällt der Subparser still auf die Hilfe zurück und liefert Exit 0, ohne je gemessen zu haben.
- [x] `pipeline/tests/test_vision_formatspanne.py` -- Tests ohne Video für: `venue`, `waehle_klippe` (Venue-Deckel, Format-Deckel, Sortierung deterministisch, nicht lesbare Dateien fallen raus, Format mit einem Venue liefert einen Klipp), `gt_freie_kennzahlen` (handgerechnete Werte an einem kleinen Beispiel, Überbrückung nur innerhalb eines Tracks, leere Eingabe liefert `null` statt 0, ein Track ohne Lücke liefert genau einen Abschnitt) und ein Gegenprobe-Test, der dieselbe Eingabe durch die Rechnung aus `overlay_flackern.py` schickt und Gleichheit zusichert. Dazu je ein Test für die Matrix-Zeilen "Video kürzer als Startzeit plus Klipplänge", "Datei nicht lesbar", "kein einziger Klipp messbar" und "Klipp ohne Spieler-Detektion" über eine Attrappe des Detektors und ein mit `cv2.VideoWriter` erzeugtes Mini-Video im `tmp_path`.
- [x] `pipeline/tests/test_cli.py` -- Verdrahtungstest `test_cv_formatspanne_ist_geparst_und_verdrahtet` nach dem Muster Z. 239 und ein Guard-Test für `--klipp-s` mit `0`, `-1`, `nan` und `inf`.
- [x] `studie/implementation-artifacts/formatspanne-detektor.md` und `formatspanne-detektor.json` -- der echte Lauf über `files/`, beide Artefakte committet. Rationale: das ist die Abgabe dieser Story, nicht der Code.
- [x] `studie/implementation-artifacts/deferred-work.md` -- Einträge ergänzen: (a) die vier Stabilitäts-Definitionen liegen jetzt zweimal im Repo, in `overlay_flackern.py` und in `formatspanne.py`, gehalten allein durch den Gegenprobe-Test; (b) die Kachelung 4x2 ist an 3840x1906 verankert und wird für 4096x1080 nicht angepasst, die Sonde berichtet die Kachel-Seitenverhältnisse je Format, ändert sie aber nicht; (c) was der Lauf selbst an Auffälligem zeigt, mit gemessener Zahl und Fälligkeits-Bedingung.

**Acceptance Criteria:**

- Given das vorhandene Videomaterial in `files/`, when die Sonde läuft, then trägt das Artefakt für jedes der vier gemessenen Formate mindestens einen Klipp mit allen vier GT-freien Größen, und das Format 4096x1080 ist darunter.
- Given dasselbe Artefakt, when ein Prüfer es liest, then nennt es je Format die Zahl vorhandener Dateien, die Zahl vorhandener Venues und die Zahl gemessener Klippe, sodass der Abdeckungsgrad der Aussage sichtbar ist und nicht behauptet werden muss.
- Given einen fertigen Lauf, when das JSON gelesen wird, then trägt es `laufzeit_s` gesamt und je Klipp, den Hardware-Block mit `cpu`, `kerne`, `gpu` und `geraet` sowie den vollen Parameterstand der beteiligten Config-Abschnitte.
- Given dasselbe Artefakt, when nach Recall gesucht wird, then steht in Markdown und JSON ausdrücklich, dass keine dieser Zahlen ein Recall ist und warum (keine Annotation für diese Klippe), und es taucht nirgends eine Präzisions- oder Recall-Zahl auf.
- Given den 117092-Klipp, when seine rohen Werte gegen `befund-overlay-tragfaehigkeit-2026-07-29.md` gehalten werden, then sind sie mit derselben Rechnung entstanden und die Abweichung erklärt sich allein aus Zeitfenster und Klipp-Länge, nicht aus einer anderen Definition.
- Given einen Lauf mit `--klipp-s`, when das Artefakt geschrieben wird, then stehen Config-Wert und wirksamer Wert nebeneinander und der Lauf ist als Messlauf gekennzeichnet.
- Given den Produktionspfad, when die Story fertig ist, then sind `api/`, `web/` und die Job-Kette unverändert, `api/openapi.json` trägt keinen Diff und es lief kein `npm run codegen`.

## Spec Change Log

## Review Triage Log

### 2026-08-02 — Review pass
- intent_gap: 0
- bad_spec: 0
- patch: 21: (high 0, medium 8, low 13)
- defer: 2: (high 0, medium 1, low 1)
- reject: 5
- addressed_findings:
  - `[medium]` `[patch]` Ein Klipp mit Detektionen, aber ohne bestätigte Track-ID meldete gleichzeitig `boxen_je_frame_median: 0`, tausende Spieler-Detektionen und den Text „keine einzige Spieler-Box". Beide Stellen prüften auf `paare` statt auf `detektionen`; die Fälle sind jetzt getrennt und tragen eigene Texte.
  - `[medium]` `[patch]` Eine Ausnahme im achten Klipp verwarf den ganzen Lauf samt 20 Minuten Messung. Jeder Klipp läuft jetzt in eigenem `try/except` und wird bei Fehlschlag mit Grund im Bericht geführt.
  - `[medium]` `[patch]` `pruefe_frame_masse` aus `ball_sonde` blieb ungenutzt, obwohl Kachelgrenzen und Format-Label auf den Container-Massen stehen und der dekodierte Frame geschnitten wird. Wird jetzt am ersten Frame jedes Klipps gerufen.
  - `[medium]` `[patch]` Nicht lesbare Dateien bildeten einen Pseudo-Format-Eimer „unbekannt" in Abdeckungstabelle und Format-Zählung. Sie stehen jetzt ausschließlich in der Inventur, ihre Zahl im Kopf des Berichts.
  - `[medium]` `[patch]` Der Bericht sagte nirgends, was der Lauf gezeigt hat: die auffälligste Zahl (132831 verliert 66,7 Prozent der Detektionen im Rasen-Filter) stand kommentarlos in einer Nebentabelle. Neuer Abschnitt „Kurzfassung", aus den Daten erzeugt.
  - `[medium]` `[patch]` „24 von 22" las sich als Übererfüllung. Die im Repo bereits vorhandene Einordnung (Bezugsgröße, keine Obergrenze, Schiedsrichter und Bank zählen mit) steht jetzt an den Tabellen und in „Was diese Zahlen nicht sind".
  - `[medium]` `[patch]` Der Anker fehlte: weder `befund-overlay-tragfaehigkeit-2026-07-29.md` noch dessen Werte standen im Bericht. Neuer Abschnitt mit Vergleichstabelle und beziffertem Abstand.
  - `[medium]` `[patch]` Zwei Laufzeiten (1293,8 s monoton gegen 1437,2 s Systemuhr) standen unkommentiert nebeneinander. Beide werden jetzt geführt und die Differenz als WSL2-Uhren-Drift benannt.
  - `[low]` `[patch]` 13 weitere Fixes: Grund bei null gelesenen Frames; Flackerrate `null` statt 0,0 ohne Frameübergang (einzige dokumentierte Abweichung von `overlay_flackern.py`); Hinweis wenn das Halte-Fenster auf 0 Frames rundet; `start_frame_gemeldet` ehrlich benannt; Überlauf-Guard auf `start_s * fps` und `klipp_s * fps`; leerer Ausgabe-Stamm abgewiesen; Schreibprobe vor dem Modell-Laden; `praezision` und `frame_schritt` unter ihren Config-Namen im Parameterstand statt als umbenannter `rechen_modus`; Grundgesamtheit der Verwurf-Quote als eigene Spalte; Unterschied zwischen behaltenen Detektionen und Boxen je Frame erklärt; Container-Vorbehalt an der Inventur; Config-Kommentar trennt Vorabmessung und Voll-Lauf; Docstring der Gegenprobe-Transkription geradegezogen.

### 2026-08-02 — Review pass (2)
- intent_gap: 0
- bad_spec: 0
- patch: 19: (high 0, medium 4, low 15)
- defer: 1: (high 0, medium 1, low 0)
- reject: 6
- addressed_findings:
  - `[medium]` `[patch]` Die Abdeckungstabelle zählte fehlgeschlagene Klippe als gemessen (`_formate_uebersicht` iterierte ohne Status-Filter). Genau die Spalte, die laut AC-2 den Abdeckungsgrad sichtbar machen soll, behauptete damit eine Abdeckung, die der Lauf nicht erreicht hat. Jetzt zählt sie nur `status == "gemessen"`, der bestehende Fehlschlag-Test prüft es mit.
  - `[medium]` `[patch]` Der Anker-Abschnitt trug den Satz „0,28 gegen 0,24 s, rund 17 Prozent" als festen Text unter einer gerechneten Tabelle. Ein Lauf mit anderen Werten hätte seine eigene Tabelle widerlegt. Der Satz kommt jetzt aus dem Klipp, mit Sonderfall für eine nicht messbare Sichtbarkeit.
  - `[medium]` `[patch]` `--klipp-s 1e308` passierte beide Guards (endlich, größer 0), lief erst je Klipp mit der Bildrate über, wurde pro Klipp abgefangen und endete mit Exit 0 und einem Bericht ohne eine einzige Messung. Ein Aufruffehler fällt jetzt vor dem Modell-Laden gegen die Bildraten des gewählten Materials und wird Exit 2.
  - `[medium]` `[patch]` `vision.tracking.frame_schritt` wurde still ignoriert, während das Modul dieselbe Kette wie der Voll-Lauf zusagt. Bei einem Schritt größer 1 stünden Sichtbarkeit und Flackern auf einer anderen Zeitbasis als jede bisher gemessene Zahl. Harter Abbruch nach dem Muster `messbasis.py:700`.
  - `[low]` `[patch]` 15 weitere Fixes am Bericht und an den Guards: „Das ist die größte einzelne Streuquelle" fiel ein Urteil, das der eigene Docstring ausschließt (jetzt die Spanne in Prozentpunkten); „einer je Venue" stand unbedingt, auch wenn der Deckel je Format Venues abschneidet; drei Klippe auf 24,0 wurden von `max` still zu einem Sieger aufgelöst (Gleichstand wird genannt); ein einzelner messbarer Klipp las sich als Spanne; bei null messbaren Größen verschwieg die Kurzfassung die Abbrüche; „Stärkster/Schwächster Klipp" war genau die Rangfolge, die „Was diese Zahlen nicht sind" ausschließt (jetzt „Meiste/Wenigste rohe Boxen je Frame"); der Laufzeit-Absatz rechnete das Schreiben der Artefakte in eine Zeit, die vor dem Schreiben gestempelt wird; die WSL2-Drift-Erklärung stand auch bei 0,0 s Differenz; `venue()` lieferte bei führendem Unterstrich einen leeren Stamm und ließ mehrere Dateien zu einem Pseudo-Venue verschmelzen; eine Datei ohne Framezahl bekam keinen Hinweis, dass der Startframe unbestätigt ist; ein `RuntimeError` beim Modell-Laden endete als Traceback statt als Exit 2, obwohl der Klipp-Pfad denselben Fall bereits als Umgebungssache führt; `overlay.halte_fenster_s` lief ohne Endlichkeits-Guard in `int(round(...))`; Zahlen standen in den Tabellen englisch und im Fließtext deutsch, im Anker-Abschnitt zwei Zeilen auseinander (Markdown jetzt durchgehend deutsch, das JSON unberührt); der Config-Kommentar datierte Vorabmessung und Voll-Lauf gemeinsam auf 2026-08-01, der Voll-Lauf lief am 2026-08-02; dazu die Testlücken zu `klippe_gemessen`, zur Markdown-Kennzeichnung `**Messlauf**` und zum gerechneten Anker-Satz.

### 2026-08-02 — Review pass (3)
- intent_gap: 0
- bad_spec: 0
- patch: 17: (high 0, medium 4, low 13)
- defer: 1: (high 0, medium 0, low 1)
- reject: 4
- addressed_findings:
  - `[medium]` `[patch]` Der Bericht eröffnete mit der Behauptung, jede bisher gemessene Gütezahl des Projekts stamme vom Venue 117092. Das Dokument, an dem seine eigene Startzeit hängt (`sprint-change-proposal-2026-07-22.md:24-39`), nennt für alle zehn Venues Boxen je Frame, gesichtet auf demselben Fenster ab Minute 10. Die Behauptung ist jetzt auf "Mess-Artefakt" eingeengt, und ein neuer Abschnitt "Zweiter Bezugspunkt" stellt beide Spalten nebeneinander: dieser Lauf liegt auf allen zehn Venues gleichauf oder höher (6 gegen 8, 14 gegen 15, 16 gegen 20, 24 gegen 24). Ausdrücklich kein Anker, weil jene Zahlen von Hand und mit der damaligen Kachelung 3x2 entstanden, und verglichen wird nur Boxen je Frame: die zweite Spalte jener Tabelle ist die Track-Länge, nicht die Sichtbarkeit am Stück.
  - `[medium]` `[patch]` Ein Klipp, aus dem kein einziges Bild gelesen wurde, trug `status: "gemessen"` und zählte damit in der Abdeckungstabelle und in der Kurzfassung als Abdeckung. Das ist genau die überstellte Abdeckung, die der zweite Durchgang mit dem Status-Filter schließen wollte. Eigener Status `ohne Bild`, aus beiden Zählungen heraus, mit Test.
  - `[medium]` `[patch]` `vision.formatspanne.kurz_abschnitt_s` fehlte im Endlichkeits-Guard, den der Lauf für `start_s`, die Klipp-Länge und `halte_fenster_s` fährt. Mit `.nan` fällt der Anteil kurzer Abschnitte still auf 0 Prozent, mit `.inf` auf 100, und danach wirft `_schreibe` mit `allow_nan=False` nach 22 Minuten Messung einen Traceback an beiden `except`-Klauseln vorbei. Jetzt Exit 2 vor dem Modell-Laden, dazu ein enger `ValueError`-Fang um das Schreiben für die übrigen Config-Werte, die der zentrale Guard weiter durchlässt.
  - `[medium]` `[patch]` Der Anker-Absatz zählte die Ursachen der Abweichung auf und ließ die beiden größten weg: jener Lauf las den geschnittenen und neu kodierten Auszug `117092_excerpt.mp4` durch den vollen Job-Pfad, dieser die Originaldatei durch die verkürzte Kette. Alle vier Unterschiede stehen jetzt da, das Längen-Verhältnis wird gerechnet statt als "die doppelte Klipp-Länge" behauptet, und der Absatz sagt, dass die Aufteilung auf die vier nicht gemessen ist.
  - `[low]` `[patch]` 13 weitere Fixes am Bericht und an den Guards: der Anker griff allein über den Venue-Namen und hätte eine gleichnamige Datei in anderer Auflösung gegen 3840x1906-Werte gestellt (der eigene Test schrieb dafür ein 320x180-Video); die Zeile "Abschnitte unter 0,5 s" verglich zwei Schwellen unter der Beschriftung der veröffentlichten, sobald `kurz_abschnitt_s` abweicht; die Spalte "Abweichung" mischte relative Prozent mit absoluten Prozent-Zeilen; die WSL2-Drift stand als Ursache fest, obwohl niemand sie gemessen hat und eine Host-Unterbrechung dieselbe Zahl erklärt; die Laufzeit eines abgebrochenen Klipps wurde stillschweigend der Inventur zugeschlagen; eine mehrzeilige `cv2.error` verließ das Markdown-Blockquote und wurde mit führendem `|` zur Tabellenzeile der Abgabe; `--klipp-s` mit genau dem Config-Wert behauptete eine Abweichung neben zwei identischen Zahlen; die Herkunft der Startzeit war fest dem 10-Venue-Protokoll zugeschrieben; die Bezugsgröße erklärte 22, während die Tabellen daneben aus der Config kommen; der Endungs-Filter aus `vision.upload.formate` war unsichtbar; die Schreibprobe prüfte das Verzeichnis und nicht die beiden Zieldateien; ein unerreichbarer Zweig nannte eine Ursache, die nicht zuträfe, und griff daneben ungeprüft auf `kacheln` zu, das der Fehlschlag-Pfad auf `null` setzen kann; eine Kurz-Schwelle über der Klipp-Länge lieferte per Konstruktion 100 Prozent ohne Hinweis. Dazu fünf neue Tests.

## Design Notes

**Warum die Sonde trackt und nicht nur detektiert.** Zwei der vier Größen, Sichtbarkeitsdauer und Flackerrate, sind ohne Track-IDs nicht definiert: sie messen, wie lange dieselbe Box am Stück steht. Eine reine Detektions-Sonde könnte nur Boxen je Frame zählen und träfe damit genau die Aussage nicht, die die Studie über fremdes Material macht. Die Tracking-Kette ist deshalb Teil der Messung, mit demselben Tracker und derselben Bildrate wie der Voll-Lauf.

**Warum die Definitionen gespiegelt und nicht neu gefasst werden.** Für 117092 existieren veröffentlichte Werte (15 von 22 Boxen je Frame, Sichtbarkeit 0,24 s im Median, 66,2 Prozent der Abschnitte unter 0,5 s, 10,5 Prozent Flackern, `configs/domain.yaml:666-671`). Sie sind der einzige Anker, gegen den ein neues Format überhaupt eingeordnet werden kann. Eine sauberere Definition, etwa Frames ohne jede Box in den Median einzurechnen, machte die neuen Zahlen unvergleichbar mit dem einzigen Vergleichspunkt. Die bekannte Schwäche der Rechnung bleibt deshalb stehen und wird stattdessen sichtbar gemacht: `frames_ohne_spieler` steht als eigene Zahl daneben.

**Warum höchstens ein Klipp je Venue.** Zwei Halbzeiten desselben Spiels sind dieselbe Kamera, dasselbe Licht, derselbe Platz. Sie zweimal zu messen verdoppelt die Laufzeit und fügt der Aussage nichts hinzu. Der Deckel je Format begrenzt die Gesamtlaufzeit, die Venue-Regel sorgt dafür, dass er in Streuung investiert wird statt in Wiederholung.

**Warum die Kachelung unverändert bleibt, obwohl sie erkennbar nicht passt.** 4x2 ist an 3840x1906 verankert (`configs/domain.yaml:626-635`), auf 4096x1080 entstehen dadurch sehr breite Kacheln. Genau dieser Stand wird ausgeliefert, und die Frage der Story lautet, was er auf fremdem Material leistet. Die Kachelung mitzuoptimieren beantwortete eine andere Frage und machte die Zahl unvergleichbar mit allem bisher Gemessenen. Die Kachel-Seitenverhältnisse stehen je Format im Artefakt, damit ein Leser den Verdacht selbst prüfen kann.

**Was die Sonde nicht belegt.** Zwei Klippe verschiedener Venues unterscheiden sich in Licht, Kameraabstand, Zoom, Spielerdichte und Szene. Ein Unterschied zwischen zwei Formaten ist damit nie sauber dem Format zuzurechnen. Das Artefakt sagt das ausdrücklich: es schließt die Lücke "auf 4096x1080 ist nichts gemessen", es liefert keine Kausalität zwischen Auflösung und Güte.

## Verification

**Commands:**
- `uv run --package squadvector_core pytest core/` -- erwartet: alle Tests grün, die neuen Config-Tests inklusive. Baseline am 2026-08-01 vor dieser Story gemessen: 283 passed.
- `uv run --package squadvector_pipeline pytest pipeline/` -- erwartet: alle Tests grün, `test_vision_formatspanne.py` und die ergänzten CLI-Tests inklusive. Baseline: 757 passed.
- `uv run --package squadvector_api pytest api/` -- erwartet: unverändert 357 passed. Die API baut ihre `VisionConfig` über den Loader, das neue Pflichtfeld darf dort nichts brechen.
- `git diff --stat api/ web/` -- erwartet: leer. Diese Story fasst Server und Frontend nicht an.
- `grep -rn "recall\|praezision\|precision" studie/implementation-artifacts/formatspanne-detektor.json` -- erwartet: genau zwei Treffer, der Hinweis-Text zum fehlenden Recall und der Config-Schlüssel `parameter.tracking.praezision` (Rechen-Genauigkeit des Detektors, keine Gütezahl). Der Parameterstand trägt die Config-Schlüssel unter ihren echten Namen. Ein umbenannter Schlüssel würde die Prüfregel um den Bericht herum biegen, statt den Bericht prüfbar zu machen.
- `grep -rEn "^\s*(from|import) squadvector_pipeline" api/src core/src` -- erwartet: keine Treffer (AD-6).

**T-V1, Pflicht-Messung der Klipp-Kosten.** Vor dem Eintragen von `klipp_s` und `klippe_je_format`: ein Lauf mit `--klipp-s 10` über ein Verzeichnis mit genau einer 4096x1080-Datei und einer 3840x1906-Datei. Gemessen werden Wanduhr-Zeit je Klipp und Modell-Ladezeit. Der eingetragene `klipp_s`-Wert und der Deckel je Format sind so zu wählen, dass die hochgerechnete Gesamtlaufzeit über alle Formate unter 90 Minuten bleibt; beide Zahlen und die Hochrechnung kommen in den Config-Kommentar (AR-16, AR-22).

**T-V2, der Lauf selbst.**
- `uv run --package squadvector_pipeline squadvector-pipeline cv-formatspanne --verzeichnis files --ausgabe studie/implementation-artifacts/formatspanne-detektor` -- erwartet: Exit 0, beide Artefakte geschrieben, alle vier Formate im Bericht, Gesamtlaufzeit im Rahmen der Hochrechnung aus T-V1.
- Gegenprobe 117092: die rohen Werte des 117092-Klipps liegen in derselben Größenordnung wie die veröffentlichten 15 von 22 Boxen, 0,24 s Sichtbarkeit und 10,5 Prozent Flackern. Eine grobe Abweichung ist ein Befund und gehört in den Bericht, kein Grund, die Rechnung anzupassen.
- `python3 -c "import json; json.load(open('studie/implementation-artifacts/formatspanne-detektor.json'))"` -- erwartet: parst ohne Fehler, kein `NaN`-Literal.

**Manual checks:**
- Das Markdown einmal von oben lesen: es steht für sich, nennt Datum, Material, Protokoll, Grenzen und das, was es nicht belegt, und braucht kein zweites Dokument daneben.
- Die Inventur im Artefakt gegen `ffprobe` über `files/` halten: 14x 4096x1080, 2x 4096x1084, 2x 3840x1504, 2x 3840x1906, alle 25 fps.


## Auto Run Result

Status: done

**Was dieser Lauf war.** Der dritte Review-Durchgang auf die fertige Story 8.14, kein Implementierungsdurchgang. Zwei unabhängige Reviewer über den vollen Diff seit `b02ec30`, danach 17 Patches, ein neuer Ledger-Eintrag, vier verworfene Befunde. Keine Intent-Lücke, keine Spec-Reparatur.

**Der wichtigste Fund.** Der Bericht eröffnete mit einem Satz, den sein eigenes Quellenmaterial widerlegt: jede bisher gemessene Gütezahl stamme vom Venue 117092. Die 10-Venue-Sichtprüfung vom 2026-07-22 nennt für alle zehn Venues Boxen je Frame, gesichtet auf einem 24-Sekunden-Fenster ab Minute 10, also auf genau dem Fenster, aus dem diese Sonde ihre eigene Startzeit begründet. Der Satz ist jetzt auf "Mess-Artefakt" eingeengt, und ein neuer Abschnitt stellt beide Spalten nebeneinander. Das schwächt die Story nicht, es stützt sie: dieser Lauf liegt auf allen zehn Venues gleichauf oder höher als die damalige Sichtprüfung, bei gleicher Rangfolge, unabhängig gemessen. Ausdrücklich kein zweiter Anker, weil jene Zahlen von Hand und mit der damaligen Kachelung 3x2 entstanden, und verglichen wird nur Boxen je Frame, weil die zweite Spalte jener Tabelle die Track-Länge meint und nicht die Sichtbarkeit am Stück.

**Was sich sonst geändert hat.** Drei Guards, die vorher fehlten: eine nicht endliche Kurz-Schwelle rechnete still auf 0 oder 100 Prozent und endete nach 22 Minuten als Traceback, ein Klipp ohne ein einziges gelesenes Bild zählte als Abdeckung, und die Schreibprobe prüfte das Verzeichnis statt der beiden Zieldateien. Dazu neun Stellen im Bericht, die etwas behaupteten, das ihre Daten nicht tragen: die Ursache der Uhren-Differenz, die Aufteilung der Anker-Abweichung, die Herkunft der Startzeit, die feste 22 in der Bezugsgröße, die Laufzeit abgebrochener Klippe, ein Anker, der nur den Venue-Namen prüfte, und eine mehrzeilige Fehlermeldung, die aus ihrem Blockquote ausbrach.

**Geänderte Dateien in diesem Lauf.**
- `pipeline/src/squadvector_pipeline/vision/formatspanne.py` : neuer Abschnitt `_sichtpruefung` samt der Sichtprüfungs-Tabelle als Konstante, Anker an Format und Kurz-Schwelle gebunden und um die vier echten Unterschiede erweitert, `bezugsgroesse_hinweis` aus der Config statt fest im Text, eigener Status `ohne Bild`, `kurz_abschnitt_s` im Endlichkeits-Guard, enger `ValueError`-Fang um das Schreiben, Schreibprobe auf beiden Zielen, Ausnahmetext einzeilig, Drift- und Restzeit-Absatz ehrlich, Kachel-Zugriff `null`-fest.
- `pipeline/tests/test_vision_formatspanne.py` : fünf neue Tests (Anker-Format, Anker ohne passende Kurz-Schwelle, Schreibprobe auf der Zieldatei, nicht endliche Kurz-Schwelle, mehrzeilige Fehlermeldung), dazu Zusicherungen auf den zweiten Bezugspunkt, auf die aus der Config gezogene Bezugsgröße und darauf, dass ein bildloser Klipp keine Abdeckung zählt.
- `studie/implementation-artifacts/formatspanne-detektor.md` : aus dem committeten JSON neu erzeugt.
- `studie/implementation-artifacts/deferred-work.md` : ein neuer Eintrag.

**Zum Artefakt.** Das Markdown ist aus dem committeten JSON neu erzeugt und nicht neu gemessen, dieselbe Begründung wie im Durchgang davor: `_markdown` ist eine reine Funktion des Bericht-Dicts, und das JSON ist genau dieses Dict. Der Lauf über 22 Minuten wurde nicht wiederholt. Das JSON ist nach dem Neuschreiben unverändert, `git diff` darauf ist leer, keine einzige berichtete Zahl hat sich bewegt. Die zehn Zeilen der neuen Vergleichstabelle stammen aus `formatspanne-detektor.json` und aus `sprint-change-proposal-2026-07-22.md`, beide Seiten habe ich Zeile für Zeile gegen die Quellen gehalten.

**Zurückgestellt.** Ein Eintrag: die Dateiauswahl der Sonde hängt an `vision.upload.formate`, also an der Upload-Politik des Produkts. Material mit anderer Endung taucht im Bericht nirgends auf, auch nicht als nicht lesbar. Der Bericht nennt den Filter jetzt, die Kopplung selbst bleibt offen.

**Verworfen.** Vier Befunde: die dritte Transkription der Stabilitäts-Rechnung im Gegenprobe-Test (steht wortgleich schon im Ledger, und die Rechnung in `overlay_flackern.py` liegt in `main()` und ist nicht aufrufbar), der doppelt gezählte Venue-Nenner in der Kurzfassung (Zähler und Nenner zählen beide je Format, der behauptete Fehlschluss tritt nicht ein, und der Venue-Deckel steht bereits im Ledger), der fehlende Verweis auf den Config-Kommentar zu den Kachel-Seitenverhältnissen (steht ebenfalls im Ledger, und der Bericht kennzeichnet die Zahl als berichtet und nicht angepasst) sowie erneut der nicht implementierte CUDA-Block-If (die Block-If-Bedingungen sind Gates des Entwicklungslaufs, keine Laufzeit-Anforderungen, und der Lauf fand auf CUDA statt).

**Verifikation.** `core` 294 passed, `pipeline` 813 passed (808 vor diesem Lauf, fünf neue Tests), `api` 357 passed. `git diff --stat b02ec30 -- api/ web/` leer. Der Recall-Grep auf dem JSON trifft weiter genau zwei Stellen, Hinweistext und `parameter.tracking.praezision`. Das JSON parst, kein `NaN`-Literal. Kein Pipeline-Import in `api/src` oder `core/src`. Das regenerierte Markdown von oben gelesen: Kurzfassung, Anker-Absatz, der neue zweite Bezugspunkt und der Laufzeit-Absatz stimmen mit den Zahlen darüber überein. Lint und Typecheck sind wie bisher nicht gelaufen, im Repo ist keiner konfiguriert (bestehender Ledger-Eintrag seit Story 1.2).

**Restrisiken.** Die Sichtprüfungs-Tabelle liegt jetzt als Literal im Code, zehn von Hand übernommene Zahlen aus einem Planungsdokument. Sie ist durch keinen Test gegen ihre Quelle gehalten, genauso wenig wie die vier Anker-Werte daneben. Das ist dieselbe Klasse wie der bestehende Ledger-Eintrag zu den doppelt geführten Definitionen, nur eine Stelle mehr. Der Anker ist ab jetzt an `ANKER_FORMAT` gebunden: misst jemand 117092 künftig in anderer Auflösung, verschwindet der Abschnitt wortlos statt falsch zu vergleichen, was gewollt, aber beim Lesen des Berichts nicht zu sehen ist.
