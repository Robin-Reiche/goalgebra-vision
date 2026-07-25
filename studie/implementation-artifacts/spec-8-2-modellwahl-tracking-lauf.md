---
baseline_commit: 41fb0e88fe144c5bc1a787a09ce69af53ee9a27f
baseline_revision: 41fb0e88fe144c5bc1a787a09ce69af53ee9a27f
status: review
---

# Story 8.2: Modell-Wahl und Tracking-Lauf: Objekterkennung, Team-Zuordnung und Tracking als asynchroner Job mit Fortschritt und Abbruch

Status: review

Epic: 8 — Goalgebra Vision (verpflichtender Praktikumsstrang, Gate B)
Story-Key: `8-2-modell-wahl-und-tracking-lauf-objekterkennung-team-zuordnung-und-tracking-als-asynchroner-job-mit-fortschritt-und-abbruch`
Vorgänger: Story 8.1 (`spec-8-1-video-upload-preflight.md`, done am 2026-07-20)

## Story

Als Analyst
möchte ich die Tracking-Hälfte der CV-Analyse (Objekterkennung, Team-Zuordnung, Spieler- und Ball-Tracking) als asynchronen Job mit sichtbarer Phase, Fortschritt und Abbruch-Möglichkeit verfolgen,
damit ich lange Tracking-Läufe kontrolliert im Blick behalte und die Analyse auf einer dokumentiert lizenz-sauberen Modellbasis läuft.

## Kontext in einem Absatz

Story 8.1 hat das komplette Fundament gelegt: Analyse-Entität im Nutzer-Store, Verzeichnis-Layout unter `data/cv/<analyse-id>/`, die Lock-Domäne `.vision.lock`, den ersten CV-Job-Typ und die Seite `/video-analyse`. 8.2 setzt darauf auf und bringt die erste echte Modell-Inferenz ins Projekt. Neu sind: die Lizenz-Allowlist, der Auswahl-Gate-Vergleich, der Tracking-Job selbst, ein numerisches Fortschritts-Feld im Job-Vertrag, die Zustände nach dem Preflight und das `manifest.json`, das 8.1 nur als leere Hülle angelegt hat. Der Button „Voll-Lauf starten" existiert bereits, hart deaktiviert mit `title="Kommt mit Story 8.2"` (`web/src/app/video-analyse/analysen.tsx:209-214`) — er ist der vorgesehene Einstieg.

---

## Acceptance Criteria

Wörtlich aus `studie/planning-artifacts/epics.md` Zeilen 2169-2203 (Story-Überschrift ab 2161). AC-Nummern sind hier vergeben, im Epic stehen sie als Given/When/Then-Blöcke in derselben Reihenfolge.

**AC-1 — Manifest mit Lizenz-Referenz aus dokumentierter Allowlist**
Given die gewählten Detektions- und Tracking-Modelle (die Wahl fällt in dieser Story, AR-21)
When das Manifest der Analyse geprüft wird
Then referenziert es jedes CV-Modell-Artefakt mit Lizenz und Trainingsdaten-Herkunft (AR-15), die Lizenz stammt aus einer dokumentierten Allowlist in `configs/` (kein AGPL-lizenziertes YOLO, keine rein nicht-kommerziellen Gewichte) und ein Test bricht bei Artefakten ohne Lizenz-Referenz (NFR-7)
And trägt das Manifest Input-Hash, Modell-/Tracker-Versionen, Parameter, Artefakt-Stand und die Qualitäts-Schwellen des Laufs (AR-22)

**AC-2 — Voll-Lauf als detachter Job mit vier sichtbaren Phasen**
Given ein bestandener oder trotz Warnung bestätigter Eignungs-Check aus Story 8.1
When der Analyst den Voll-Lauf startet
Then läuft die CV-Pipeline als detachter Subprozess über die Job-Infrastruktur mit den sichtbaren Phasen Objekterkennung, Team-Zuordnung, Spieler-Tracking und Ball-Tracking (FR-41, AR-10)
And die Analyse-Detailseite zeigt Phase und Fortschritt per Kurz-Polling auf `GET /jobs/{id}`, ohne WebSocket, SSE oder Queue (AR-10)
And Phasenwechsel werden per `aria-live` angesagt (UX-DR16)

**AC-3 — Kooperativer Abbruch an Haltepunkten innerhalb der Phasen**
Given ein laufender Voll-Lauf
When der Analyst den Abbruch auslöst
Then beendet sich der Job kooperativ über die Cancel-Datei an einem definierten Haltepunkt, wobei Haltepunkte auch innerhalb langer Phasen liegen (z. B. an Frame-Batch-Grenzen des Trackings), sodass der Abbruch nicht erst am Phasenende wirkt (FR-41, AR-10)
And die Analyse erscheint in der Liste als abgebrochen und ist neu startbar (UX-DR20)

**AC-4 — Fehlschlag mit deutschem Klartext-Grund, nie still**
Given der Lauf schlägt in einer Tracking-Phase fehl (z. B. die Objekterkennung findet dauerhaft keine Spieler)
When der Job endet
Then zeigt die Liste den Status fehlgeschlagen mit deutschem Klartext-Grund aus dem Job-Log, nie einen stillen Fehllauf (FR-40, UX-DR20)
And die Analyse ist neu startbar

**AC-5 — Re-Discovery und Verwaist-Markierung nach Neustart**
Given ein laufender oder unterbrochener Job
When API und App neu gestartet werden
Then re-discovert die API Jobs nach dem Neustart und markiert verwaiste Jobs (ausgebliebener Heartbeat) als fehlgeschlagen mit Klartext-Grund (AR-10)

**AC-6 — Tracks bleiben anonym**
Given persistierte Tracking-Ergebnisse unter `data/cv/<analyse-id>/`
When die Artefakte geprüft werden
Then enthalten die Tracks nur anonyme Track-IDs und keinerlei Verknüpfung zu `player_id` oder anderen kanonischen Personen-IDs (AR-5, AR-7)

**AC-7 — Single-Flight über `.vision.lock`, ohne Forecast zu blockieren**
Given ein bereits laufender CV-Voll-Lauf
When ein zweiter Voll-Lauf gestartet werden soll
Then lehnt die API den Start mit verständlicher Meldung ab, Single-Flight über `data/jobs/.vision.lock` (AR-10)
And ein paralleler Snapshot-/Forecast-Refresh wird nicht durch das Vision-Lock blockiert; eine Ressourcenrichtlinie darf ihn nur mit eigenem Klartextgrund verhindern (AR-10, AR-22)

---

## Auswahl-Gate vor Story-Start (wörtlich aus `epics.md:2167`)

> Mindestens zwei lizenzzulässige Detector-/Tracker-Kombinationen werden auf demselben annotierten Segment des versionierten Referenzvideos verglichen. Der Entscheid dokumentiert Kandidaten, Versionen, Lizenz, Hardware, Laufzeit, Detection Precision/Recall, Track-Abdeckung und ID-Wechsel. Der Entscheid stützt sich auf die dokumentierten Kennzahlen plus eine qualitative Sichtprüfung über repräsentatives Zielmaterial. Muss-Schwellen (blockierend): Lizenz-Sauberkeit sowie ein Worst-Case-Detektions-Boden (Precision/Recall auf dem Nacht-Referenz-Segment) in `configs/domain.yaml`. Berichtete Kennzahlen (nicht blockierend): Track-Abdeckung und ID-Wechsel sind auf diesem Material strukturell durch Recall gedeckelt bzw. jenseits publizierter SOTA, sie werden dokumentiert und speisen die „eingeschränkt belastbar"-Degradation (8.3B, SM-V2), statt den Modell-Entscheid zu blockieren. Gewählt wird der bestbelegte Kandidat. Beleg der Neuverankerung: Correct-Course 2026-07-22 (sprint-change-proposal-2026-07-22.md).

**Vertrag neu verankert am 2026-07-22 (Correct-Course).** Der ursprüngliche Wortlaut dieser Story verlangte vier blockierende Muss-Schwellen (`detection_precision ≥ 0,90`, `detection_recall ≥ 0,85`, `track_abdeckung ≥ 0,90`, `id_wechsel_pro_spieler_10min ≤ 1,5`) und nannte sie ausdrücklich als von dieser Story nicht anzufassen. Kein Kandidat erfüllte alle vier. Der Correct-Course hat daraufhin nicht die Messlatte still nachjustiert, sondern den Gate-Vertrag selbst in `epics.md:2167` offen neu formuliert und PO-freigegeben:

- **Muss (blockierend):** Lizenz-Sauberkeit und der Worst-Case-Detektions-Boden `detection_precision ≥ 0,60`, `detection_recall ≥ 0,55` (`configs/domain.yaml`, `vision.auswahl_gate.muss_schwellen`).
- **Berichtet (nicht blockierend):** `track_abdeckung` und `id_wechsel_pro_spieler_10min` unter `vision.auswahl_gate.berichtete_kennzahlen`. Sie tragen ihren früheren Schwellenwert als historischen Referenzwert weiter, entscheiden aber nichts.

Die Absenkung der Precision/Recall-Böden ist damit eine dokumentierte Vertragsänderung mit eigenem Beleg-Artefakt, nicht die stille Anpassung, die der ursprüngliche Text verbot. Die Begründung steht im Sprint-Change-Proposal: die beiden gestrichenen Kennzahlen sind auf dem Nacht-Referenz-Segment strukturell nicht erreichbar, ein Gate, das daran scheitert, misst das Material und nicht den Kandidaten.

Die **Kandidatenliste** wird korrigiert, siehe E-1. Das ist die Behebung einer falschen Lizenz-Angabe, unabhängig von der Schwellen-Neuverankerung.

Der Gate-Lauf selbst ist **T-9**, ausgeführt gegen den annotierten Referenz-Auszug. Ohne grünen Gate-Entscheid darf T-5 (Voll-Lauf gegen den gewählten Stack) nicht als abgeschlossen gelten. Erfüllt kein Kandidat den neu verankerten Muss-Boden, endet die Story mit dokumentiertem Befund statt mit einer weiteren Absenkung.

---

## Entscheidungen, die diese Story trifft

Diese Punkte sind **entschieden, nicht offen**. Der Dev-Agent setzt sie so um und diskutiert sie nicht neu.

### E-1: Die eingefrorene Kandidatenliste ist lizenzrechtlich falsch und wird korrigiert

`configs/domain.yaml:537-540` führt zwei Kandidaten:

```yaml
      - detector: rtdetr-l   # Apache-2.0
        tracker: bytetrack   # MIT
      - detector: yolo11m    # AGPL-3.0, Dokumentationspflicht
        tracker: botsort     # boxmot, AGPL-3.0
```

**Der Kommentar „Apache-2.0" bei `rtdetr-l` ist sachlich falsch.** `rtdetr-l.pt` ist kein Baidu-/PaddleDetection-Artefakt, sondern eine von Ultralytics trainierte und über Ultralytics-Infrastruktur verteilte Gewichtsdatei. Ultralytics steht vollständig unter AGPL-3.0 und erstreckt das ausdrücklich auf Gewichte und die umgebende Anwendung. Apache-2.0 ist die Lizenz der *Architektur* RT-DETR, nicht dieser Datei. Damit sind **beide** eingefrorenen Kandidaten AGPL, und AC-1 („die Lizenz stammt aus einer dokumentierten Allowlist … kein AGPL-lizenziertes YOLO, keine rein nicht-kommerziellen Gewichte") wäre von keinem erfüllbar. Das Auswahl-Gate verlangt ausdrücklich „mindestens zwei **lizenzzulässige**" Kombinationen — heute gibt es null.

**Korrigierte Kandidatenliste, beide Apache-2.0 auf Code *und* Gewichten:**

| | Detector | Gewichte | Tracker |
|---|---|---|---|
| **Kandidat A** | RT-DETRv2-R50vd über `transformers` (`RTDetrV2ForObjectDetection`) | `PekingU/rtdetr_v2_r50vd`, Apache-2.0 | `ByteTrackTracker` aus `trackers` (Roboflow), Apache-2.0 |
| **Kandidat B** | D-FINE-M über `transformers` (`DFineForObjectDetection`) | `ustc-community/dfine-medium-coco`, Apache-2.0 | `OCSORTTracker` aus `trackers`, Apache-2.0 |

Begründung der Wahl über andere permissive Optionen:

- **`transformers` statt eigener Repos**: RT-DETRv2 und D-FINE sind beide nativ in `transformers` (Apache-2.0), reine pip-Pakete, kein Build-Schritt, keine Custom-CUDA-Ops. Unter WSL2 ohne Docker ist das der einzige Weg ohne Toolchain-Reibung.
- **`trackers` statt `supervision`**: `sv.ByteTrack` ist seit `supervision 0.28.0` deprecated und fliegt in `0.30.0` raus. `trackers` (Apache-2.0) enthält ByteTrack, OC-SORT und BoT-SORT als eigenständige Neu-Implementierungen aus den Papern, also ohne den AGPL-Pfad über Ultralytics. Es hängt an `scipy`, **nicht** an `lap` — damit entfällt die bekannte `lap`-Build-Falle.
- **RF-DETR bewusst nicht**: die Familie ist lizenzrechtlich gemischt (N/S/M/L Apache-2.0, XL/2XL und `rfdetr_plus` unter der proprietären PML 1.0). Eine gemischte Lizenz-Familie in einer Allowlist ist eine Fußangel für jeden späteren Leser.
- **MMDetection/RTMDet und YOLOX bewusst nicht**: `mmcv` braucht kompilierte CUDA-Ops, YOLOX wird kaum noch gepflegt.
- **Nebeneffekt, der zählt**: RT-DETRv2 und D-FINE sind end-to-end-Detektoren **ohne NMS**. Die klassische Nicht-Determinismus-Quelle „instabile Score-Sortierung vor der NMS auf GPU" entfällt damit ersatzlos. Das stützt NFR-4 (feste Seeds, Reproduzierbarkeit) ohne Zusatzaufwand.

**`configs/domain.yaml` wird entsprechend geändert**, mit Kommentar, der die Korrektur benennt (nicht still überschreiben). Die Muss-Schwellen bleiben Zeichen für Zeichen unverändert.

### E-2: Die Lizenz-Allowlist ist eine eigene Datei, nicht ein Block in `domain.yaml`

AC-1 fordert „eine dokumentierte Allowlist in `configs/`". `domain.yaml` ist per AR-13 die Quelle für **Taxonomien und Schwellen** — Lizenzen sind weder das eine noch das andere, und `vision:` wird bewusst nicht nach `meta.parameters` exportiert (E-1 der Story 8.1). Neue Datei `configs/modell-lizenzen.yaml` mit zwei Sektionen: `erlaubt:` (SPDX-Kennungen) und `verboten:` (SPDX plus Klartext-Grund). Ein Loader in `core` liest sie, der Manifest-Schreiber prüft jedes Artefakt dagegen, ein Test bricht bei Artefakten ohne Lizenz-Referenz oder mit nicht gelisteter Lizenz.

`AGPL-3.0-only` und `AGPL-3.0-or-later` stehen explizit auf der Verbotsliste, mit dem Grund aus NFR-7. Nicht-kommerzielle Lizenzen (`CC-BY-NC-4.0`, proprietäre Einzelfälle wie PML 1.0) ebenfalls.

### E-3: `JobStatus` bekommt ein numerisches Fortschritts-Feld

AR-10 nennt den Vertrag wörtlich: *„status.json mit core-definiertem Zustands-Enum, **Phase, Fortschritt**, PID und Heartbeat"*. Heute existiert kein Fortschritts-Feld (`core/src/squadvector_core/jobs.py:145-174`), 8.1 kam damit durch, weil der Preflight drei Sekunden läuft. Ein Tracking-Lauf über 27.000 bis 67.000 Frames läuft je nach Hardware Minuten bis Stunden. Eine reine Phasen-Zeichenkette ist dort keine ehrliche Fortschrittsanzeige und AC-2 verlangt „Phase **und** Fortschritt".

**Umsetzung, minimal und additiv:** `JobStatus.fortschritt: float | None = None`, Wertebereich 0.0 bis 1.0, `None` heißt unbekannt (AR-11: `null` heißt unbekannt, nie 0). Betroffen: `JobStatus` samt `as_dict`/`parse_status`, `JobRunner.set_fortschritt(wert)`, `JobData` in der API, OpenAPI-Export, `types.gen.ts`, die Fortschrittszeile im Frontend.

Bestehende Jobs (Refresh, Preflight) setzen es **nicht** und liefern weiterhin `null` — ihr Verhalten und ihre Tests ändern sich nicht. Eine alte `status.json` ohne das Feld parst weiterhin, weil der Default `None` ist.

Der Phasen-String bleibt daneben als grobkörniger Kanal. **Der Phasen-String bleibt ein festes Vokabular** und trägt nie eine Zahl — sonst fällt er durch die `PHASE_LABELS`-Maps im Frontend (`web/src/app/video-analyse/analysen.tsx:48-56`, `web/src/app/daten/refresh.tsx:37-45`) und wird als Rohtext angezeigt.

### E-4: Genau ein Video-Dekodier-Durchlauf, alle vier Phasen darauf aufgesetzt

Naiv wären Objekterkennung, Team-Zuordnung, Spieler-Tracking und Ball-Tracking vier Durchläufe über das Video, also vier Dekodier-Kosten für ein 6,7-GB-Panorama. Verbindliche Struktur stattdessen:

1. **Phase `objekterkennung`** — der einzige Durchlauf über die Frames. Je Frame Detektion (Klassen `person` und `sports ball` aus COCO), und **im selben Zug** je Personen-Detektion die Torso-Farbe messen. Ergebnis: `tracks/detektionen.parquet`.
2. **Phase `team-zuordnung`** — k-Means k=2 über die bereits gespeicherten Farbwerte. Kein Frame-Zugriff.
3. **Phase `spieler-tracking`** — Tracker über die gespeicherten Personen-Detektionen. Kein Frame-Zugriff.
4. **Phase `ball-tracking`** — Tracker über die gespeicherten Ball-Detektionen. Kein Frame-Zugriff.

Die vier Phasen aus AC-2 bleiben damit einzeln sichtbar und in dieser Reihenfolge, kosten aber zusammen einen Durchlauf. Die Phasen 2 bis 4 sind kurz — der Fortschritt in Phase 1 trägt praktisch die gesamte Anzeige.

Davor liegen zwei nicht in AC-2 genannte, aber notwendige Phasen: `modelle laden` und `input-hash` (SHA-256 über die Eingabedatei für das Manifest, bei 6,7 GB zweistellige Sekunden). Sie stehen **vor** den vier geforderten und ersetzen keine von ihnen. Danach `manifest` als Abschluss.

### E-5: Modell-Gewichte liegen lokal unter `data/models/`, der Job lädt nie still nach

NFR-1 ist lokal-first. Ein Job, der mitten im Lauf 200 MB von Hugging Face zieht, bricht das Versprechen und scheitert offline still an einem Netzwerkfehler statt mit einer verständlichen Meldung.

- Eigenes CLI-Subkommando `cv-modelle-holen`, das die Gewichte der Kandidaten einmalig nach `data/models/<repo-id-slug>/` legt (`transformers`-Snapshot-Download, `HF_HOME` auf dieses Verzeichnis).
- Der Tracking-Job lädt **ausschließlich lokal** (`local_files_only=True`). Fehlt das Modell, endet er in Phase `modelle laden` als `failed` mit deutschem Klartext: *„Die Modell-Gewichte für &lt;name&gt; liegen nicht unter data/models/. Einmalig `squadvector-pipeline cv-modelle-holen` ausführen."*
- `data/` liegt außerhalb des Repos, also kein `.gitignore`-Eintrag nötig. Nicht vorsorglich einen hinzufügen.

### E-6: Team-Zuordnung ohne Kalibrierung, mit ehrlicher Unbekannt-Klasse

Verbindliches Verfahren, bewusst einfach:

1. Je Personen-Detektion die **mittleren 50 % der Bounding-Box** ausschneiden (Torso), Rand weglassen — sonst clustert k-Means zuverlässig Rasen gegen Nicht-Rasen.
2. Grüne Pixel über dieselbe HSV-Rasenmaske verwerfen, die der Preflight schon nutzt (`pipeline/src/squadvector_pipeline/vision/preflight.py`, `cv2.inRange((25,40,40),(95,255,255))`). Wiederverwenden, nicht neu erfinden.
3. Restpixel nach **Lab** wandeln, Median über die Kanäle **a und b** (ohne L). Lab, weil der euklidische Abstand darin der wahrgenommenen Farbdifferenz nahekommt und der Hue-Kanal von HSV zyklisch ist, was k-Means schlicht falsch behandelt. Ohne L, weil Schatten primär L verschiebt.
4. k-Means mit **k=2** über eine Stichprobe von Detektionen aus dem ganzen Video, **Zentren einmal fitten und einfrieren**. Danach je Detektion nur noch zuordnen. Ohne das Einfrieren wären die Team-Nummern über Frames hinweg nicht stabil — k-Means nummeriert seine Cluster willkürlich.
5. Liegt eine Detektion weiter als `team_max_abstand_lab` vom nächsten Zentrum, ist ihr Team **`null`**, nicht der nächstbeste Cluster. `null` heißt unbekannt (AR-11).

**Bekannte und dokumentierte Fehlerquellen, die 8.2 nicht löst:** Torhüter tragen per Regel abweichende Trikots, Schiedsrichter ebenfalls, beide landen im falschen Cluster oder in `null`. Beide Kandidaten-Detektoren kennen nur die COCO-Klasse `person`, es gibt keine Torwart- oder Schiedsrichter-Klasse. Genau dafür existiert **Story 8.5** („manuelle Team-Korrektur mit Re-Aggregation"). Der Befund gehört als Klartext in die Lauf-Zusammenfassung und in die Story-Notizen, nicht in eine Heuristik-Bastelei, die 8.5 vorwegnimmt.

### E-7: Feld-Akteur-Filter über die Rasenmaske, keine Kalibrierung

Zuschauer, Betreuer und Ersatzbank sind `person`-Detektionen wie jede andere. Die echte Pitch-Polygon-Filterung braucht eine Homographie, und die gehört Story 8.3A. Für 8.2 gilt der modellfreie Ersatz: **der Fußpunkt einer Detektion (Boxmitte unten) muss auf Rasen liegen** — geprüft über dieselbe HSV-Rasenmaske wie in E-6, in einer kleinen Umgebung um den Punkt. Das ist billig, nutzt vorhandenen Code und braucht keine Geometrie. Der Anteil verworfener Detektionen wird in der Lauf-Zusammenfassung ausgewiesen.

### E-8: Zustände nach dem Preflight, Migration 4

`CV_UEBERGAENGE` (`core/src/squadvector_core/userstore.py:49-57`) endet heute in Sackgassen: `preflight_bestanden` und `preflight_bestaetigt` haben keine ausgehende Kante. Vier neue Zustände, in `CV_ZUSTAENDE` und in den CHECK-Constraint:

```
tracking_laeuft, tracking_fertig, tracking_fehlgeschlagen, tracking_abgebrochen
```

Erlaubte Übergänge, additiv zu den bestehenden:

| von | nach | Auslöser |
|---|---|---|
| `preflight_bestanden` | `tracking_laeuft` | Voll-Lauf-Start (AC-2) |
| `preflight_bestaetigt` | `tracking_laeuft` | Voll-Lauf-Start nach bestätigter Warnung (AC-2) |
| `tracking_laeuft` | `tracking_fertig` / `tracking_fehlgeschlagen` / `tracking_abgebrochen` | Job-Ende |
| `tracking_fehlgeschlagen` | `tracking_laeuft` | Neustart (AC-4) |
| `tracking_abgebrochen` | `tracking_laeuft` | Neustart (AC-3) |
| `tracking_fertig` | `tracking_laeuft` | Neu-Lauf, den Story 8.5 in ihrem letzten AC voraussetzt |

Dazu die Spalte `tracking_job_id TEXT`. **SQLite kann einen CHECK-Constraint nicht per `ALTER TABLE` ändern** — `_migrate_to_4` baut die Tabelle deshalb neu: neue Tabelle mit erweitertem CHECK anlegen, Zeilen kopieren, alte droppen, umbenennen, Index neu anlegen. `USERSTORE_VERSION = 4`, `_migrate_to_4` wird an `_MIGRATIONS` **angehängt**, bestehende Stufen bleiben unangetastet (Regel im Kommentar `userstore.py:164-165`).

### E-9: Determinismus-Vertrag

NFR-4 verlangt feste Seeds und Reproduzierbarkeit. Verbindlich im Tracking-Job, vor dem ersten Modell-Aufruf:

- `CUBLAS_WORKSPACE_CONFIG=":4096:8"` **vor** dem `torch`-Import setzen (später wirkt es nicht mehr zuverlässig).
- `torch.manual_seed(seed)`, `random.seed(seed)`, `np.random.seed(seed)`.
- `torch.use_deterministic_algorithms(True)`, `torch.backends.cudnn.benchmark = False`, `torch.backends.cudnn.deterministic = True`.
- Der Seed steht in `configs/domain.yaml` unter `vision.tracking.seed` und wandert ins Manifest.

Der Vertrag gilt **innerhalb einer Plattform und einer gepinnten Torch-Version**. Bit-Identität zwischen CPU und GPU ist nicht herstellbar, das gehört so in den Manifest-Kommentar statt als stille Annahme. `transformers` wird **exakt gepinnt** — es gibt einen dokumentierten Fall, in dem `RTDetrV2ForObjectDetection` nach einem Minor-Upgrade bei identischem Input abweichende Logits lieferte. Die Version ist Teil des Reproduzierbarkeits-Vertrags und steht im Manifest.

### E-10: Abbruch-Haltepunkte an Frame-Batch-Grenzen

AC-3 verlangt Haltepunkte **innerhalb** langer Phasen. In Phase `objekterkennung` wird `runner.check_cancel(...)` nach **jedem Frame-Batch** gerufen, Batch-Größe aus `configs/domain.yaml`. Bei Abbruch wird der Teil-Parquet **verworfen**, nicht als gültiges Artefakt liegen gelassen: ein halber Detektions-Satz, der aussieht wie ein ganzer, ist die schlimmere Variante. Das Eingabe-Video und der Preflight-Befund bleiben erhalten, der Neustart braucht keinen erneuten Upload.

Kein Resume, keine Zwischenstands-Persistenz. Story 10.1 hat gezeigt, dass Resume der teuerste Teil ist; hier ist es nicht gefordert und wäre spekulativ.

### E-11: Was 8.2 bewusst NICHT baut

- Keine Feldkalibrierung, keine Homographie, keine Pitch-Koordinaten, keine Kamerabewegungs-Kompensation (Story 8.3A).
- Keine Distanzen, Geschwindigkeiten, Sprints, kein Ballbesitz, keine Pass-/Schuss-Heuristik (Story 8.3B).
- Keine Ergebnisansicht, keine Heatmaps, kein Replay (Story 8.4). Das Frontend zeigt nach dem Lauf nur den Status „fertig", keine Zahlen.
- Keine Qualitäts-Kennzeichnung an Kennzahlen, keine Team-Korrektur (Story 8.5). Track-Abdeckung wird in 8.3 als Artefakt persistiert; 8.2 misst sie nur im Auswahl-Gate-Report.
- Kein Sidebar-Umbau (O-1 aus Story 8.1, gehört zu Story 5.3).
- Kein Fine-Tuning, kein Training. Beide Kandidaten laufen als COCO-vortrainierte Modelle.

---

## Tasks / Subtasks

### T-1: Lizenz-Allowlist und korrigierte Kandidatenliste (AC-1)

- [x] **T-1.1** Neue Datei `configs/modell-lizenzen.yaml` (E-2):
  ```yaml
  # Lizenz-Allowlist fuer CV-Modell-Artefakte (Story 8.2, AC-1, NFR-7).
  # Jedes im Manifest referenzierte Modell-Artefakt muss eine Lizenz aus
  # "erlaubt" tragen. Kein Eintrag heisst: der Manifest-Schreiber bricht ab.
  erlaubt:
    - spdx: Apache-2.0
    - spdx: MIT
    - spdx: BSD-3-Clause
    - spdx: CC-BY-4.0
      hinweis: "Nur fuer Trainingsdaten-Herkunft, nicht fuer Code."
  verboten:
    - spdx: AGPL-3.0-only
      grund: "Netzwerk-Copyleft erstreckt sich auf die umgebende Anwendung (NFR-7)."
    - spdx: AGPL-3.0-or-later
      grund: "Wie AGPL-3.0-only."
    - spdx: GPL-3.0-only
      grund: "Copyleft auf abgeleitete Werke, fuer eine importierte Bibliothek zu weitreichend."
    - spdx: CC-BY-NC-4.0
      grund: "Rein nicht-kommerzielle Gewichte sind per AC-1 ausgeschlossen."
    - spdx: LicenseRef-Roboflow-PML-1.0
      grund: "Proprietaer, Bedingungen nicht geprueft (RF-DETR XL/2XL, rfdetr_plus)."
  ```
- [x] **T-1.2** `configs/domain.yaml`, Block `vision.auswahl_gate.kandidaten` (Zeilen 537-540) auf die korrigierte Liste aus E-1 umschreiben. Der bisherige Kommentar „# Apache-2.0" bei `rtdetr-l` wird **nicht** stillschweigend entfernt, sondern durch eine Korrektur-Notiz ersetzt:
  ```yaml
    kandidaten:
      # Korrektur 2026-07-20 (Story 8.2, E-1): die vorherige Liste nannte
      # "rtdetr-l  # Apache-2.0". Falsch: rtdetr-l.pt ist eine Ultralytics-
      # Gewichtsdatei und damit AGPL-3.0, Apache-2.0 gilt nur der Architektur
      # RT-DETR (Baidu). Beide vorherigen Kandidaten waren AGPL, das Gate
      # haette null lizenzzulaessige Kombinationen gehabt (AC-1, NFR-7).
      # Die Muss-Schwellen darunter sind unveraendert.
      - name: a
        detector: PekingU/rtdetr_v2_r50vd    # Apache-2.0, via transformers
        detector_klasse: RTDetrV2ForObjectDetection
        tracker: bytetrack                   # Apache-2.0, via trackers
      - name: b
        detector: ustc-community/dfine-medium-coco   # Apache-2.0, via transformers
        detector_klasse: DFineForObjectDetection
        tracker: ocsort                      # Apache-2.0, via trackers
  ```
  Die `muss_schwellen` darunter bleiben **Zeichen für Zeichen unverändert**.
- [x] **T-1.3** In `configs/domain.yaml` neuen Block `vision.tracking:` ergänzen (AR-13, kein Hardcoding):
  ```yaml
    tracking:
      seed: 20260720                  # Determinismus-Vertrag (E-9, NFR-4)
      batch_frames: 16                # Frame-Batch und zugleich Abbruch-Haltepunkt (E-10)
      frame_schritt: 1                # 1 = jeder Frame; >1 verduennt bewusst
      detektion_min_konfidenz: 0.50
      team_stichprobe_detektionen: 2000   # Detektionen fuer den k-Means-Fit (E-6)
      team_max_abstand_lab: 30.0         # darueber ist das Team null, nicht der naechstbeste Cluster
      rasen_pruef_radius_px: 12          # Umgebung des Fusspunkts fuer den Feld-Akteur-Filter (E-7)
  ```
- [x] **T-1.4** `core/src/squadvector_core/vision.py`: `load_vision_config()` (`:123-181`) um die Sektionen `auswahl_gate`, `qualitaet` und `tracking` erweitern, als eigene frozen Dataclasses (`AuswahlGateConfig`, `QualitaetConfig`, `TrackingConfig`) an `VisionConfig` gehängt. Gleiche Strenge wie bisher: keine stillschweigenden Defaults, jeder fehlende Schlüssel ist `VisionConfigError` mit deutscher Meldung. Querbezug prüfen: mindestens zwei Kandidaten, Kandidaten-Namen eindeutig.
- [x] **T-1.5** Neues Modul `core/src/squadvector_core/lizenzen.py` mit `load_lizenz_allowlist() -> LizenzAllowlist` (Muster `load_vision_config`) und `pruefe_lizenz(spdx: str) -> None`, das bei fehlender, leerer oder verbotener Lizenz `LizenzError` mit deutschem Klartext wirft. Verbotene Lizenz nennt den hinterlegten Grund.
- [x] **Verify:** `uv run --package squadvector_core pytest core/tests/test_vision.py core/tests/test_lizenzen.py` — Loader gegen die echte `configs/`-Datei, kaputte Varianten mit deutscher Meldung, `pruefe_lizenz("AGPL-3.0-only")` wirft mit Grund, `pruefe_lizenz("")` wirft.

### T-2: Fortschritts-Feld im Job-Vertrag (AC-2, E-3)

- [x] **T-2.1** `core/src/squadvector_core/jobs.py`: `JobStatus.fortschritt: float | None = None` als **letztes** Feld nach `sources` einfügen (Default hält alle bestehenden Konstruktor-Aufrufe grün). `as_dict()` (`:162-174`) und `parse_status()` (`:204`) mitziehen. Wert außerhalb 0.0–1.0 oder nicht-numerisch ist `JobStatusError`, fehlendes Feld ist `None`.
- [x] **T-2.2** `pipeline/src/squadvector_pipeline/jobs/runner.py`: `set_fortschritt(wert: float | None) -> None` nach dem Muster von `set_phase` (`:135`), unter `self._lock`, gefolgt von `_write()`. Zusätzlich `set_phase` so belassen, wie es ist — die beiden Kanäle sind getrennt.
- [x] **T-2.3** `api/src/squadvector_api/main.py`: `JobData` (`:880-897`) um `fortschritt: float | None` erweitern, `_job_data` (`:2957`) mitziehen. Der synthetische `queued`-Status in `post_jobs_refresh` (`:3560`) und in `_starte_preflight` setzt `fortschritt=None`.
- [x] **T-2.4** Frontend: Fortschrittszeile in `web/src/app/daten/refresh.tsx:379-399` und in der Vision-Zeile. Darstellung nach DESIGN.md („Fortschrittsbalken (Refresh, CV-Pipeline): Füllung in accent auf recess-Track, Wert als Mono-Zahl daneben"). Bei `fortschritt === null` **kein** Balken und keine Zahl, nur die Phase — nicht 0 % anzeigen (AR-11).
- [x] **Verify:** `uv run --package squadvector_core pytest core/` und `uv run --package squadvector_pipeline pytest pipeline/` und `uv run --package squadvector_api pytest api/` — ein neuer Test zeigt, dass eine `status.json` **ohne** das Feld weiterhin parst und `fortschritt is None` liefert (Rückwärtskompatibilität), und dass ein Wert von 1.5 `JobStatusError` wirft.

### T-3: Nutzer-Store-Migration 4 (AC-2, AC-3, AC-4)

- [x] **T-3.1** `core/src/squadvector_core/userstore.py`: vier neue Zustands-Konstanten und `CV_ZUSTAENDE` erweitern, `CV_UEBERGAENGE` um die sechs Kanten aus E-8 ergänzen. Bestehende Kanten unverändert.
- [x] **T-3.2** `USERSTORE_VERSION = 4`, `_migrate_to_4` an `_MIGRATIONS` (`:164-170`) **anhängen**. Wegen des CHECK-Constraints Tabellen-Neubau, nicht `ALTER TABLE`: `cv_analysen_neu` mit erweitertem CHECK und zusätzlicher Spalte `tracking_job_id TEXT` anlegen, `INSERT INTO … SELECT` aus der alten Tabelle, `DROP TABLE cv_analysen`, `ALTER TABLE cv_analysen_neu RENAME TO cv_analysen`, Index `idx_cv_analysen_angelegt` neu anlegen. Alles innerhalb der bestehenden `BEGIN IMMEDIATE`-Klammer von `connect_for_api` (`:185-229`).
- [x] **T-3.3** `set_cv_analyse_zustand` (`:497-505`) um `tracking_job_id=None` erweitern. Beim Übergang nach `tracking_laeuft` werden `grund` **und** die Tracking-Artefakt-Referenz zurückgesetzt — dieselbe Sonderregel-Logik, die der Preflight-Neustart schon hat (`:524-527`).
- [x] **Verify:** `uv run --package squadvector_core pytest core/tests/test_userstore.py` — Migration v3 → v4 auf einer bestehenden Datei mit Zeilen (Zeilen überleben den Neubau), Migration auf frischer Datei, `preflight_bestanden → tracking_laeuft` erlaubt, `preflight_laeuft → tracking_laeuft` wirft, `tracking_fertig → tracking_laeuft` erlaubt.

### T-4: Dependencies (E-1, E-5)

- [x] **T-4.1** `pipeline/pyproject.toml` — **nur dort**, nie in `api/` oder `core/` (AD-6):
  ```toml
  # Vision Story 8.2: Detektion und Tracking. Alles Apache-2.0 auf Code und
  # Gewichten, kein AGPL (AC-1, NFR-7, configs/modell-lizenzen.yaml).
  # transformers exakt gepinnt: Teil des Determinismus-Vertrags (E-9).
  "torch>=2.12,<2.14",
  "transformers==<exakte-version>",
  "trackers>=2.5,<3",
  "scipy>=1.13.1",
  ```
  Torch als **CPU-Wheel** über einen expliziten Index, sonst zieht `uv` die CUDA-Variante mit gebündelten NVIDIA-Bibliotheken:
  ```toml
  [tool.uv.sources]
  torch = [{ index = "pytorch-cpu" }]

  [[tool.uv.index]]
  name = "pytorch-cpu"
  url = "https://download.pytorch.org/whl/cpu"
  explicit = true
  ```
  `explicit = true` ist zwingend — ohne das befragt `uv` den PyTorch-Index auch für alle anderen Dependencies. Die konkrete `transformers`-Version vor dem Pin gegen PyPI prüfen und im Kommentar festhalten, warum gepinnt (nicht `>=`).
  `trackers` zieht `scipy`, **nicht** `lap` — keine Build-Falle. `numpy>=2.0.2` ist Transitiv-Anforderung von `trackers`; der bestehende Pin `numpy>=1.26,<3` deckt das ab, aber nach `uv lock` gegenprüfen, dass die aufgelöste Version ≥ 2.0.2 ist.
- [x] **T-4.2** `uv lock` laufen lassen, `uv.lock` committen. Danach die aufgelösten Versionen von `torch`, `transformers`, `trackers`, `scipy`, `numpy` in die Dev Notes schreiben — sie gehen ins Manifest.
- [x] **T-4.3** CLI-Subkommando `cv-modelle-holen` in `pipeline/src/squadvector_pipeline/cli.py` (Muster `_cmd_cv_preflight`, `:663-684`, alle schweren Importe lokal). Lädt die Gewichte beider Kandidaten aus `vision.auswahl_gate.kandidaten` nach `data/models/`, gibt Pfade und Größen auf stdout aus. Argument `--kandidat a|b|alle` (Default `alle`).
- [x] **Verify:** `uv run --package squadvector_pipeline python -c "import torch, transformers, trackers; print(torch.__version__, transformers.__version__)"` läuft. `uv run --package squadvector_api pytest api/` bleibt grün — die API darf keines dieser Pakete importieren.

### T-5: Tracking-Job in der Pipeline (AC-2 bis AC-6)

Neues Modul `pipeline/src/squadvector_pipeline/vision/tracking.py`, Struktur **exakt** nach dem Vorbild `pipeline/src/squadvector_pipeline/vision/preflight.py:469-543`.

- [x] **T-5.1** Signatur:
  ```python
  JOB_TYPE = "cv-tracking"

  def run_tracking(
      data_dir: Path,
      jobs_config: JobsConfig,
      vision_config: VisionConfig,
      *,
      job_id: str,
      analyse_id: str,
      kandidat: str,
  ) -> int:
  ```
  Exit-Codes wie überall: `0` succeeded, `1` failed/cancelled, `2` Aufruf-Fehler. `JobRunner` mit `source_names=[]`, `attach_log_file()`, `start()`, dann alles innerhalb `pipeline_lock(data_dir, owner=f"job:{job_id}", domain=LOCK_DOMAIN_VISION)`.
- [x] **T-5.2** **Schwere Importe strikt lokal in der Funktion**, nach dem Muster `preflight.py:481-482`, und als Parameter durchgereicht statt global gehalten:
  ```python
      os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")  # VOR torch
      import cv2
      import numpy as np
      import torch
  ```
  Ein Modul-Level-`import torch` kostet Sekunden bei jedem CLI-Aufruf und zieht Torch in jeden Import-Pfad der Pipeline.
- [x] **T-5.3** Determinismus-Block aus E-9 direkt nach den Importen, Seed aus `vision_config.tracking.seed`.
- [x] **T-5.4** Phasen über `runner.set_phase(...)`, Fortschritt über `runner.set_fortschritt(...)`. Verbindliche Reihenfolge und Vokabular (feste Strings, nie mit eingebetteten Zahlen, E-3):
  `"modelle laden"` → `"input-hash"` → `"objekterkennung"` → `"team-zuordnung"` → `"spieler-tracking"` → `"ball-tracking"` → `"manifest"`, terminal setzt `finish_succeeded` auf `"abgeschlossen"`.
  Nur `objekterkennung` und `input-hash` setzen einen laufenden Fortschritt; die kurzen Phasen setzen ihn auf `None`.
- [x] **T-5.5** Phase `modelle laden`: Detektor und Prozessor aus `data/models/` mit `local_files_only=True` (E-5). Fehlt das Verzeichnis → `finish_failed` mit dem deutschen Text aus E-5, kein Traceback, kein Netzwerkversuch.
- [x] **T-5.6** Phase `input-hash`: SHA-256 über `input/original<endung>` in Blöcken, Fortschritt aus gelesenen Bytes. Der Wert geht ins Manifest (AC-1).
- [x] **T-5.7** Phase `objekterkennung` — der einzige Dekodier-Durchlauf (E-4):
  - `cv2.VideoCapture` öffnen, Gesamt-Frame-Zahl über `CAP_PROP_FRAME_COUNT`. Nicht lesbar → `finish_failed` mit deutschem Grund.
  - In Batches von `batch_frames` Frames dekodieren, jeden `frame_schritt`-ten verarbeiten.
  - Detektion, Klassen `person` und `sports ball`, Schwelle `detektion_min_konfidenz`.
  - Feld-Akteur-Filter über die Rasenmaske am Fußpunkt (E-7). Verworfene zählen, nicht still schlucken.
  - Je Personen-Detektion die Torso-Farbe nach E-6 messen und als `lab_a`/`lab_b` mitschreiben.
  - `runner.set_fortschritt(verarbeitet / gesamt)` und `runner.check_cancel("objekterkennung")` **nach jedem Batch** (AC-3, E-10).
  - Ergebnis `tracks/detektionen.parquet` über `polars` (bereits Dependency).
  - **Findet der ganze Lauf keine einzige Personen-Detektion**, endet der Job als `failed` mit deutschem Klartext, der genau das sagt — AC-4 nennt diesen Fall wörtlich als Beispiel.
- [x] **T-5.8** Phase `team-zuordnung`: k-Means k=2 nach E-6 über die gespeicherten Farben, Zentren einfrieren, je Detektion Team `a`/`b`/`None` zuweisen. Reines Rechnen auf dem Parquet, kein Frame-Zugriff.
- [x] **T-5.9** Phasen `spieler-tracking` und `ball-tracking`: Tracker des gewählten Kandidaten über die gespeicherten Detektionen der jeweiligen Klasse. Ergebnis `tracks/tracks.parquet`:

  | Spalte | Typ | Bedeutung |
  |---|---|---|
  | `frame` | int | Frame-Index im Quellvideo |
  | `zeit_s` | float | Sekunde im Video |
  | `track_id` | int | **anonym**, lauf-lokal (AC-6) |
  | `klasse` | str | `spieler` oder `ball` |
  | `team` | str \| null | `a`, `b` oder `null` (unbekannt, E-6) |
  | `bbox_x`, `bbox_y`, `bbox_w`, `bbox_h` | float | **Pixel**, nicht Meter — Pitch-Koordinaten kommen in 8.3 |
  | `konfidenz` | float | Detektions-Score |

  **Keine `player_id`, keine `club_id`, keine Trikotnummer, kein Name, keine Spalte, die auf eine kanonische Personen-ID führt** (AC-6, AR-5, AD-3).
- [x] **T-5.10** `tracks/lauf.json` als Lauf-Zusammenfassung: Frame-Zahl gesamt und verarbeitet, Detektionen gesamt, davon verworfen durch den Feld-Akteur-Filter, Spieler-Tracks, Ball-Tracks, Detektionen ohne Team-Zuordnung, Dauer je Phase. Atomar schreiben, Muster `_schreibe_befund` aus `preflight.py:273-284`.
- [x] **T-5.11** Phase `manifest`: `data/cv/<analyse-id>/manifest.json` schreiben, atomar. Story 8.1 hat es als `{}` angelegt, hier wird es gefüllt (AC-1, AD-13):
  ```json
  {
    "schema_version": 1,
    "analyse_id": "...",
    "lauf_utc": "...",
    "input": {"datei": "input/original.mp4", "sha256": "...", "groesse_bytes": 0, "dauer_s": 0.0},
    "modelle": [
      {"rolle": "detector",
       "name": "PekingU/rtdetr_v2_r50vd",
       "version": "<revision-sha>",
       "lizenz": "Apache-2.0",
       "trainingsdaten": "COCO 2017 (CC-BY-4.0 Annotationen, Bilder nach Flickr-Terms)",
       "quelle": "https://huggingface.co/PekingU/rtdetr_v2_r50vd"},
      {"rolle": "tracker", "name": "bytetrack", "version": "trackers <version>",
       "lizenz": "Apache-2.0", "trainingsdaten": "keine (trainingsfrei)",
       "quelle": "https://github.com/roboflow/trackers"}
    ],
    "laufzeit": {"python": "...", "torch": "...", "transformers": "...", "trackers": "...", "opencv": "...", "geraet": "cpu"},
    "parameter": {"seed": 0, "batch_frames": 0, "frame_schritt": 0, "detektion_min_konfidenz": 0.0,
                  "team_stichprobe_detektionen": 0, "team_max_abstand_lab": 0.0, "rasen_pruef_radius_px": 0},
    "qualitaets_schwellen": {"reprojektionsfehler_max_meter": 2.0, "track_abdeckung_min": 0.85,
                             "pass_praezision_min": 0.70, "schuss_praezision_min": 0.60},
    "artefakte": [{"pfad": "tracks/detektionen.parquet", "sha256": "...", "zeilen": 0},
                  {"pfad": "tracks/tracks.parquet", "sha256": "...", "zeilen": 0},
                  {"pfad": "tracks/lauf.json", "sha256": "..."}]
  }
  ```
  **Jeder Eintrag unter `modelle` läuft vor dem Schreiben durch `pruefe_lizenz()` (T-1.5).** Fehlt eine Lizenz oder steht sie auf der Verbotsliste, wirft der Schreiber und der Job endet `failed` mit deutschem Grund — das Manifest darf nicht mit einer unbelegten Lizenz entstehen.
  `trainingsfrei` ist eine gültige Trainingsdaten-Herkunft für Tracker: ByteTrack und OC-SORT sind reine Zuordnungs-Algorithmen ohne Gewichte. Der Wert darf **nicht** leer bleiben, das würde AC-1 verletzen.
- [x] **T-5.12** Except-Kaskade, Reihenfolge und Form **exakt** nach `preflight.py:515-543`: `PipelineLockError` → `finish_failed`; `JobCancelled` → `finish_cancelled` mit dem Zusatz, dass Video und Eignungs-Befund erhalten bleiben; die fachlichen Fehler; dann `(JobStatusError, VisionConfigError, LizenzError, OSError, cv2.error)`; zuletzt blankes `except Exception` mit Typ-Namen im Text. Der blanke Fang ist Absicht: ein unerwarteter Fehler darf nie ein eingefrorenes `running` hinterlassen.
- [x] **T-5.13** Bei `JobCancelled` die Teil-Artefakte unter `tracks/` löschen (E-10). Video und `preflight/` bleiben unangetastet.
- [x] **T-5.14** CLI-Subkommando `cv-tracking` in `pipeline/src/squadvector_pipeline/cli.py`, flacher Stil wie `cv-preflight` (`:140-156` Parser, `:663-684` Handler, Zeile in die if-Kette von `main()` `:721-750`, Modul-Docstring `:1-15` mitpflegen). Argumente `--job-id`, `--analyse-id`, `--kandidat` (alle required).
- [x] **Verify:** `uv run --package squadvector_pipeline pytest pipeline/tests/test_vision_tracking.py` — siehe T-8.

### T-6: API-Endpunkte (AC-2 bis AC-5, AC-7)

Alle direkt in `api/src/squadvector_api/main.py`, sync `def`, `responses=_PROBLEM_RESPONSES`, deutscher `summary`. **Keinen `APIRouter` einführen**, es gibt in diesem Projekt keinen.

- [x] **T-6.1** `_VISION_JOB_TYPES` (`:2907`) auf `frozenset({"cv-preflight", "cv-tracking"})` erweitern. **Ohne das** erscheint ein Tracking-Lauf in `GET /api/jobs` als Daten-Aktualisierung und blockiert dort die Single-Flight-Prüfung des Refresh — genau der Fehler, den der Review von 8.1 für `cv-preflight` behoben hat (AC-7, AR-22).
- [x] **T-6.2** `VisionAnalyseData` (`:3397-3433`) erweitern: `zustand`-Literal um die vier neuen Werte, plus `tracking_job_id: str | None` und `fortschritt: float | None` (aus dem Job-Status durchgereicht, wie `phase` es schon wird).
- [x] **T-6.3** `VisionParameters` um einen `tracking`-Block erweitern (Seed, Batch, Frame-Schritt, Konfidenz-Schwelle) und um den gewählten Kandidaten. AR-13 verlangt, dass justierbare Schwellen als `meta.parameters` erscheinen; die Tooltips in 8.4 setzen darauf auf. `_vision_response_meta` (`:3373-3394`) mitziehen.
- [x] **T-6.4** `POST /api/vision/analyses/{analyse_id}/tracking` — Voll-Lauf starten (AC-2, AC-7). Reihenfolge bindend:
  1. Analyse laden, unbekannt → 404 problem+json.
  2. Zustand prüfen: erlaubt nur `preflight_bestanden`, `preflight_bestaetigt`, `tracking_fehlgeschlagen`, `tracking_abgebrochen`, `tracking_fertig`. Sonst 409 problem+json mit deutschem Grund, der den aktuellen Zustand nennt. **Aus `preflight_warnung` heraus ist der Start verboten** — AD-6 sagt wörtlich „Der Vision-Voll-Lauf startet erst nach bestandenem oder explizit bestätigtem Preflight". Der Nutzer muss erst `confirm` (Story 8.1, T-5.7).
  3. `tracks/` leeren (Neu-Lauf erzeugt neue anonyme Track-IDs, alte Artefakte dürfen nicht überleben — Story 8.5 setzt genau darauf auf).
  4. Zustand auf `tracking_laeuft`, dann detachter Start.
  Der detachte Start folgt `_starte_preflight` (`:3694-3788`) **eins zu eins**, inklusive `_reap_spawned_jobs()`, `probe_lock_owner(data_dir, domain=LOCK_DOMAIN_VISION)` → 409, `_active_job_id(data_dir, config, vision=True)` für das Kaltstart-Fenster, `_JOB_START_TIMEOUT_S`-Poll auf das erste `status.json` und dem echten Platzhalter-Status mit `pid=proc.pid` bei Timeout. Kommando:
  `[sys.executable, "-m", "squadvector_pipeline.cli", "cv-tracking", "--job-id", job_id, "--analyse-id", analyse_id, "--kandidat", kandidat]`.
  Schlägt `Popen` selbst fehl, Zustand zurück auf den Ausgangszustand rollen, nicht auf `tracking_laeuft` stehen lassen.
  **Ist `.vision.lock` belegt:** 409 problem+json mit dem Text *„Ein anderer Vision-Lauf ist aktiv. Der Voll-Lauf lässt sich starten, sobald er beendet ist."* Der Zustand bleibt beim Ausgangswert, es entsteht kein `tracking_laeuft` ohne Job.
- [x] **T-6.5** `POST /api/vision/analyses/{analyse_id}/tracking/cancel` — Abbruch (AC-3). Eigener Vision-Endpunkt statt `POST /api/jobs/{id}/cancel`, weil `GET /api/jobs` Vision-Jobs herausfiltert und die Domänen getrennt bleiben (AR-22). Setzt die Cancel-Marke über die bestehende Mechanik (`_brich_preflight_ab`, `:4112`, verallgemeinern statt kopieren). Ist der Job schon terminal, 409 mit deutschem Grund. **Löscht nichts** — anders als das Löschen aus AC-7 der Story 8.1 bleibt die Analyse bestehen und ist neu startbar.
- [x] **T-6.6** `_ziehe_zustand_nach` (`:3610-3678`) um den Tracking-Zweig erweitern. Gleiche Struktur, gleiche Ehrlichkeitsregeln wie beim Preflight:
  - Nur aktiv bei `zustand == tracking_laeuft` und gesetzter `tracking_job_id`.
  - `JobStatusError` beim Lesen → Zeit-Fallback über `_juenger_als_verwaist_schwelle` (`:3592-3607`), danach `tracking_fehlgeschlagen` mit deutschem Grund. Das ist der Fix R-6 aus 8.1, hier von Anfang an mitbauen.
  - Nicht-terminal → Zeile bleibt, `status.phase` **und** `status.fortschritt` werden durchgereicht.
  - `succeeded` → `tracking_fertig`. Fehlt `manifest.json` oder `tracks/tracks.parquet` trotz `succeeded` → `tracking_fehlgeschlagen` mit deutschem Grund, **nie 500** (AR-7).
  - `failed` → `tracking_fehlgeschlagen`, Grund aus `status.message`.
  - `cancelled` → `tracking_abgebrochen`, Grund aus `status.message` (AC-3 verlangt „erscheint in der Liste als abgebrochen", nicht als fehlgeschlagen).
  - Verwaist (`orphan_reason`) → `tracking_fehlgeschlagen` mit dem Verwaist-Grund (AC-5).
- [x] **T-6.7** `DELETE /api/vision/analyses/{analyse_id}` (`:4081-4087`) prüfen und erweitern: die Abbruch-Poll-Schleife muss auch einen laufenden **Tracking**-Job abbrechen, nicht nur einen Preflight-Job. Heute liest sie `preflight_job_id`. Das ist eine Regression-Falle: ohne die Erweiterung löscht ein `DELETE` während eines Tracking-Laufs Zeile und Dateien unter dem laufenden Job weg.
- [x] **Verify:** `uv run --package squadvector_api pytest api/tests/test_vision_api.py` — siehe T-8.

### T-7: OpenAPI, TypeScript-Typen und Frontend (AC-2, AC-3, AC-4)

- [x] **T-7.1** `cd web && npm run codegen`. `api/openapi.json` **und** `web/src/lib/api/types.gen.ts` beide committen — sonst schlägt `npm run build` am Drift-Check fehl.
- [x] **T-7.2** `web/src/lib/api/use-vision.ts`: `startTracking(analyseId, kandidat)` und `cancelTracking(analyseId)` nach dem Muster von `visionPost` (`:85-96`). `refetchInterval` in `useVisionAnalysen()` (`:39-51`) erweitern — heute pollt es nur bei `preflight_laeuft`, es muss auch bei `tracking_laeuft` pollen. Ohne das steht die Anzeige während des gesamten Laufs still.
- [x] **T-7.3** `web/src/app/video-analyse/analysen.tsx`:
  - `ZUSTAND_LABELS` und `ZUSTAND_CLASSES` (`:32-46`) um die vier neuen Zustände. **Das Wort ist der Kanal, die Farbe nur der zweite** (UX-DR16).
  - `PHASE_LABELS` (`:48-56`) um die sieben Tracking-Phasen aus T-5.4. Eine unbekannte Phase muss als Rohtext durchfallen statt leer zu rendern.
  - Den deaktivierten Button `"Voll-Lauf starten"` (`:209-214`) aktivieren, `title="Kommt mit Story 8.2"` entfernen.
  - Bei `tracking_laeuft`: Phase, Fortschrittsbalken (T-2.4) und Button „Abbrechen". Der Abbruch löscht **nicht**, der Bestätigungstext sagt das ausdrücklich — im Unterschied zum Preflight-Abbruch aus 8.1, der löscht.
  - Bei `tracking_fehlgeschlagen` / `tracking_abgebrochen`: Klartext-Grund plus Button „Neu starten".
  - Bei `tracking_fertig`: Status-Tag, **keine Zahlen und keine Ergebnisansicht** (E-11, das ist Story 8.4).
- [x] **T-7.4** Die bestehende `aria-live="polite"`-Region (`:429-435`) sagt Phasen- **und** Zustandswechsel des Tracking-Laufs an (AC-2, UX-DR16). Der vorhandene `useEffect` aus dem R-1-Fix beobachtet heute nur den Zustand; die Phase muss in den Dedupe-Schlüssel, sonst bleiben Phasenwechsel innerhalb von `tracking_laeuft` stumm. Muster: `web/src/app/daten/refresh.tsx:183-223` mit dem Schlüssel `` `${job_id}|${state}|${phase}` ``. **Der Fortschrittswert gehört nicht in die Ansage** — sonst redet der Screenreader durchgehend.
- [x] **Verify:** `cd web && npm run build` grün. Das ist der vollständige automatische Frontend-Check; Vitest und Playwright gibt es hier bewusst nicht.

### T-8: Tests

Genau die Checks, die brechen, wenn die Logik bricht. Keine Framework-Erweiterung.

- [x] **T-8.1** `core/tests/test_lizenzen.py` (neu): Allowlist gegen die echte `configs/modell-lizenzen.yaml`, `pruefe_lizenz("Apache-2.0")` passiert, `pruefe_lizenz("AGPL-3.0-only")` wirft **und die Meldung enthält den hinterlegten Grund**, `pruefe_lizenz("")` und `pruefe_lizenz("Erfundene-1.0")` werfen.
- [x] **T-8.2** `core/tests/test_vision.py` erweitern: die drei neuen Config-Sektionen laden aus der echten `configs/domain.yaml`, fehlende Sektion wirft mit deutscher Meldung, weniger als zwei Kandidaten wirft.
- [x] **T-8.3** `core/tests/test_jobs.py` erweitern: `status.json` ohne `fortschritt` parst zu `None` (Rückwärtskompatibilität), `fortschritt: 1.5` und `fortschritt: "viel"` werfen `JobStatusError`, `as_dict()` trägt das Feld.
- [x] **T-8.4** `core/tests/test_userstore.py` erweitern: Migration v3 → v4 auf einer Datei **mit Bestandszeilen** (der Tabellen-Neubau darf keine Zeile verlieren), die sechs neuen Übergänge, `preflight_warnung → tracking_laeuft` wirft.
- [x] **T-8.5** `pipeline/tests/test_vision_tracking.py` (neu). **Synthetische Frames, kein Referenzvideo** — dieselbe Regel wie in 8.1. Die Helfer `_feld_frame`, `_schreibe_video`, `_lege_analyse_an` aus `pipeline/tests/test_vision_preflight.py:55-104` sind das Vorbild; um gezeichnete Rechtecke in zwei Trikotfarben erweitern.
  Der Detektor wird **gemockt**, nicht geladen: ein 200-MB-Modell in einer Test-Suite ist keine Option, und die Story testet die Job-Mechanik, nicht die Modellgüte. Ein `FakeDetector`, der für gegebene Frames feste Boxen liefert, wird per Monkeypatch eingesetzt.
  - Vollständiger Lauf liefert Exit 0, `tracks/tracks.parquet`, `tracks/lauf.json` und ein `manifest.json` mit gefülltem `modelle`-Array.
  - **Manifest-Eintrag ohne `lizenz` → Job endet `failed`, kein Manifest geschrieben** (AC-1, der geforderte Test).
  - Manifest-Eintrag mit `lizenz: "AGPL-3.0-only"` → dasselbe, Meldung nennt den Grund.
  - `tracks.parquet` enthält **keine** Spalte, deren Name `player`, `club` oder `spieler_id` enthält (AC-6). Ein Schema-Vergleich gegen die erlaubte Spaltenliste, nicht nur ein Stichproben-Check.
  - Cancel-Datei mitten im Lauf → Exit 1, Job `cancelled`, `tracks/` leer, `input/` und `preflight/` unangetastet (AC-3, E-10, E-13).
  - Detektor liefert durchgehend nichts → Job `failed` mit deutschem Grund, kein Crash (AC-4).
  - Video unlesbar → `failed` mit deutschem Grund.
  - Determinismus: derselbe Lauf zweimal mit demselben Seed liefert byte-identische `tracks.parquet`-Hashes (NFR-4).
- [x] **T-8.6** `api/tests/test_vision_api.py` erweitern, mit dem bestehenden `isolated_data_dir`-Fixture und `FakePopen` (`:33-59`):
  - Start aus `preflight_bestanden` → 200, Zustand `tracking_laeuft`, `Popen` mit `cv-tracking` und `--kandidat` aufgerufen.
  - Start aus `preflight_warnung` → 409, kein Job (AD-6).
  - Start bei belegtem `.vision.lock` (`probe_lock_owner` gepatcht) → 409, Zustand **unverändert** beim Ausgangswert.
  - **Ein laufender `cv-tracking`-Job blockiert `POST /api/jobs/refresh` nicht** (AC-7, zweite Hälfte). Der Gegen-Test: er blockiert einen zweiten Voll-Lauf sehr wohl.
  - `cv-tracking` erscheint **nicht** in `GET /api/jobs` (T-6.1).
  - Job `succeeded`, aber `manifest.json` fehlt → 200 mit `tracking_fehlgeschlagen`, nie 500 (AR-7).
  - Job `cancelled` → Zustand `tracking_abgebrochen`, nicht `fehlgeschlagen`.
  - Job verwaist → `tracking_fehlgeschlagen` mit Verwaist-Grund (AC-5).
  - `DELETE` während eines laufenden Tracking-Jobs → Cancel-Marke existiert, Zeile und Verzeichnis verschwinden erst nach dem terminalen Zustand (T-6.7).
  - Neu-Lauf aus `tracking_fertig` räumt `tracks/` vorher leer.
- [x] **Verify (Gesamt, alles muss grün sein):**
  ```
  uv run --package squadvector_core pytest core/
  uv run --package squadvector_pipeline pytest pipeline/
  uv run --package squadvector_api pytest api/
  cd web && npm run build
  ```

### T-9: Auswahl-Gate ausführen und versionieren (AR-21, Gate-Text `epics.md:2167`)

Vollständig skriptbar, kein Browser, kein laufender Server. **Braucht den annotierten Referenz-Auszug.**

- [x] **T-9.1** Material beschaffen. Der Auszug liegt **nicht** auf der Platte: `downloaded_files/soccertrack_v2/` ist gitignored (`.gitignore:24-25`) und wurde nie eingecheckt. Neu erzeugen:
  ```
  uv run scripts/referenzvideo.py download
  uv run scripts/referenzvideo.py excerpt --start 20:00 --minutes 18
  ```
  Ergebnis unter `downloaded_files/soccertrack_v2/excerpt_20m00s_18min/`: Video (2,78 GB), GSR-Slice mit 620.968 Annotationen, BAS-Slice. Der Download ist rund 9,4 GB und dauert entsprechend.
- [x] **T-9.2** CLI-Subkommando `cv-auswahl-gate` in `pipeline/src/squadvector_pipeline/cli.py`. Argumente `--video`, `--gsr`, `--minuten` (Default 10, das reicht für die ID-Wechsel-Kennzahl je 10 Minuten), `--ausgabe`. Läuft **beide** Kandidaten über dasselbe Segment und misst:
  - Detection Precision und Recall bei IoU 0,5, nur Feld-Akteure nach dem Filter aus E-7. GSR-Ground-Truth aus `annotations[]` über `image_id`, Boxen aus `bbox_image` (Pixel).
  - Track-Abdeckung: Anteil der Segmentzeit mit gehaltenem Track, gemittelt.
  - ID-Wechsel je Spieler je 10 Minuten.
  - Laufzeit und Hardware (CPU-Modell, GPU falls vorhanden, Kern-Zahl).
  **Der Ball ist ausgewiesene Kennzahl ohne Muss-Schwelle** — so steht es im Config-Kommentar (`domain.yaml:534-536`). Ihn trotzdem messen und berichten.
- [x] **T-9.3** Bericht nach `studie/implementation-artifacts/auswahl-gate-cv-modelle.md` schreiben, plus die Rohzahlen als `auswahl-gate-cv-modelle.json` daneben. Der Bericht nennt für **jeden** Kandidaten: Name, exakte Modell-/Paketversionen, Lizenz von Code und Gewichten getrennt, Hardware, Laufzeit, die Muss-Kennzahlen gegen ihre Schwelle und die berichteten Kennzahlen gegen ihren Referenzwert (seit dem Correct-Course 2026-07-22 zwei Muss plus zwei berichtete statt vier Muss), und ob er besteht. Beide Dateien committen — das ist der von AR-21 geforderte versionierte Entscheid.
- [x] **T-9.4** Den gewählten Stack in `configs/domain.yaml` unter `vision.auswahl_gate.gewaehlt: a|b` eintragen, mit Datum und Verweis auf den Bericht. Der Tracking-Job nimmt diesen Wert als Default, `--kandidat` überschreibt ihn nur für Vergleichsläufe. *(Erfüllt 2026-07-22 über den Correct-Course: `gewaehlt: b` gesetzt. Anders als der frühere T-9.5-Befund "entfällt mangels Gewinner" annahm, hat die Neuverankerung des Gate-Vertrags b als bestbelegten, lizenzsauberen Kandidaten mit erfülltem Worst-Case-Boden bestätigt.)*
- [x] **T-9.5** **Erfüllt kein Kandidat den Muss-Boden, endet die Story hier mit dokumentiertem Befund.** *(Eingetreten 2026-07-21 gegen den damaligen Vier-Schwellen-Vertrag: kein Gewinner, Befund in den Completion Notes, Bericht committet, `gewaehlt` blieb leer. **Überholt am 2026-07-22:** der Correct-Course hat den Gate-Vertrag offen neu verankert statt die Story zu beenden, siehe Abschnitt „Auswahl-Gate vor Story-Start". Gegen den neuen Muss-Boden besteht Kandidat b, T-9.4 ist damit erfüllt und entfällt nicht.)* Nicht still die Schwellen absenken, bis es passt. Nicht einen dritten Kandidaten nachschieben, ohne ihn in `configs/domain.yaml` einzufrieren und den Grund zu notieren. Der Gate-Text sagt es wörtlich: *„erfüllt keine Kombination die Schwellen, wird die Story nicht still fortgesetzt."* In diesem Fall: Bericht committen, Story auf `blocked` setzen, Befund in die Completion Notes.
  Realistisch zu erwartende Ursachen, falls es reißt, und was sie bedeuten: das Referenzvideo ist ein gestitchtes 2-3-Kamera-Panorama in 3840×1906 (`beschaffung-referenzvideo-goalgebra-vision.md`, Caveat 2), die Spieler sind darin **klein**. COCO-vortrainierte Detektoren bei 640×640 Eingabegröße verlieren kleine Objekte. Der ehrliche Hebel wäre dann Kachelung (Tiled Inference) oder eine höhere Eingabeauflösung, beides eine begründete Erweiterung mit Notiz — keine Schwellen-Anpassung.
  Zweiter bekannter Fallstrick: **Auflösungs-Mismatch zwischen GSR und Video.** GSR referenziert 3840×1504, das Rohvideo ist 3840×1906 (Caveat 1). Vor der ersten Precision-Messung klären, ob die Boxen skaliert oder die Frames beschnitten werden müssen — sonst misst das Gate systematisch daneben und der Befund ist wertlos.

### T-10: Menschliche Abnahme nach dem Loop (kein Task des unattended Laufs)

- [ ] **T-10.1** `scripts/dev.sh` starten, eine Analyse mit bestandenem Preflight öffnen, Voll-Lauf starten: Phasenwechsel, Fortschrittsbalken, aria-live-Ansagen, Abbruch mitten im Lauf, Neustart, Abschluss. Der Loop kann das nicht leisten und markiert es nicht als erledigt.

### Review Findings

Code-Review 2026-07-21 (drei Layer: Blind Hunter, Edge Case Hunter, Acceptance Auditor). 46 Roh-Befunde, dedupliziert auf 28: 1 decision, 20 patch, 3 defer, 4 dismissed.

- [x] [Review][Decision] Detektionen bleiben bis zur Manifest-Phase komplett im RAM, `detektionen.parquet` entsteht nicht als Phase-1-Ergebnis — E-4/T-5.7 verlangen das Parquet als Ergebnis der Objekterkennung und die Phasen 2 bis 4 als Rechnung darauf. Tatsächlich sammelte `_erkenne` alle Detektionen als Python-Dicts (bei 27.000 bis 67.000 Frames mit gut 20 Akteuren über eine Million Dicts, mehrere GB RAM, OOM-Risiko im Übernachtlauf), geschrieben wurde erst in der Manifest-Phase. **Entschieden 2026-07-21: Chunk-Streaming (Option a).** Umgesetzt: `_erkenne` streamt jeden Frame-Batch als Row-Group per `pyarrow.parquet.ParquetWriter` nach `tracks/detektionen.parquet`, die Phasen 2 bis 4 rechnen auf dem Parquet (polars/numpy), die Dict-Liste ist weg. [pipeline/src/squadvector_pipeline/vision/tracking.py]
- [x] [Review][Patch] HOCH: Provisorischer Gate-Entscheid `gewaehlt: a` liegt im Commit-Kandidaten, trägt selbst den Kommentar "NICHT committen", hebelt AR-21 aus und macht `test_ohne_gate_entscheid_und_ohne_kandidat_ist_409` nachweislich rot (damit ist auch die Completion-Notes-Behauptung "alle vier Gates grün" für diesen Stand falsch). Fix: die fünf Zeilen entfernen. [configs/domain.yaml:532-536]
- [x] [Review][Patch] `tracks/`-Wipe läuft vor den Restfehlern des Starts: zwischen `_pruefe_vision_domaene_frei` und dem Re-Check in `_starte_vision_job` kann ein paralleler Request die Domäne belegen (Threadpool-Race), und ein `Popen`-OSError wird zum 500. In beiden Fällen sind die alten Artefakte gelöscht, die Zeile zeigt weiter `tracking_fertig`. Fix-Richtung: `tracks/` erst nach erfolgreichem Start endgültig verwerfen (Umbenennen statt Löschen) oder den Abschnitt prozesslokal serialisieren. [api/src/squadvector_api/main.py:4377-4391]
- [x] [Review][Patch] `manifest.json` überlebt Neu-Lauf-Wipe und `_leere_tracks`: nach Abbruch oder Fehlschlag eines Neu-Laufs beschreibt das alte Manifest gelöschte Artefakte (sha256-Referenzen auf nicht existente Dateien). Fix: Manifest beim Wipe auf `{}` zurücksetzen und in `_leere_tracks` mit verwerfen. [api/src/squadvector_api/main.py:4381, pipeline/src/squadvector_pipeline/vision/tracking.py:585]
- [x] [Review][Patch] `_tracke` ordnet Tracker-Ausgaben per nächster Box-Ecke zu, ohne Eins-zu-eins-Garantie und ohne Distanzschwelle: Kalman-geglättete oder coasted Boxen können auf dieselbe Detektion matchen, die spätere Zuweisung überschreibt die frühere still, entfernte Fremd-Detektionen bekommen die track_id. [pipeline/src/squadvector_pipeline/vision/tracking.py:449-460]
- [x] [Review][Patch] Tracker-Zeitbasis: `update` läuft nur für Frames mit Detektionen der Klasse, instanziert ist aber `frame_rate=fps`. Bei Detektionslücken oder `frame_schritt > 1` rechnet der lost-Buffer mit falscher Zeitbasis, Tracks überleben beliebige Echtzeit-Lücken oder sterben zu früh. Fix: jeden verarbeiteten Frame updaten, ohne Detektionen mit leerem `sv.Detections`. [pipeline/src/squadvector_pipeline/vision/tracking.py:433-473]
- [x] [Review][Patch] Phase `input-hash` hat keinen Cancel-Haltepunkt (AC-3 verlangt Haltepunkte innerhalb langer Phasen, der SHA-256 über bis 8 GB dauert Minuten) und schreibt `status.json` mit fsync je 4-MiB-Block (rund 1700 synchrone Schreibvorgänge). Fix: im Hash-Loop `check_cancel` rufen und den Fortschritt auf ganze Prozentpunkte drosseln. [pipeline/src/squadvector_pipeline/vision/tracking.py:254-265]
- [x] [Review][Patch] `_lizenzen` im Auswahl-Gate schluckt `LizenzError` beim Laden der Allowlist (`allowlist = None`): das Gate läuft dann ohne Lizenzprüfung und der Bericht rendert unbekannt als "NEIN". Abbruch ist der ehrliche Pfad. [pipeline/src/squadvector_pipeline/vision/auswahl_gate.py:515-521]
- [x] [Review][Patch] `UserStoreError` nach erfolgreichem `_starte_tracking` erzeugt einen Job ohne Zeile: Client bekommt 409, der Lauf rechnet weiter und wird nie eingesammelt. Fix: im Fehlerfall die Cancel-Marke für den gestarteten Job setzen, dann erst werfen. [api/src/squadvector_api/main.py:4392-4397]
- [x] [Review][Patch] scipy-Untergrenze `>=1.13.1` erlaubt Versionen ohne `kmeans2(rng=...)` (existiert erst ab 1.15, Lock löst 1.17.1): Untergrenze anheben. [pipeline/pyproject.toml:47]
- [x] [Review][Patch] `cv-modelle-holen --kandidat` hartkodiert `choices=["a", "b", "alle"]`, der Config-Loader erlaubt beliebige Kandidaten-Namen: choices fallen lassen und gegen die Config validieren. [pipeline/src/squadvector_pipeline/cli.py:171]
- [x] [Review][Patch] `bild.get("image_id") or bild.get("id")` behandelt die in COCO legitime ID 0 als fehlend: explizit auf `None` prüfen. [pipeline/src/squadvector_pipeline/vision/auswahl_gate.py:137]
- [x] [Review][Patch] `--ausgabe bericht.json` macht `with_suffix(".json")` zur selben Datei, das Markdown überschreibt die Rohzahlen: Endung normalisieren oder ablehnen. [pipeline/src/squadvector_pipeline/vision/auswahl_gate.py:814-818]
- [x] [Review][Patch] Die Berichts-Schreibvorgänge liegen außerhalb des try-Blocks: ein `OSError` nach stundenlanger Messung endet als Traceback statt Exit 2. [pipeline/src/squadvector_pipeline/vision/auswahl_gate.py:814-821]
- [x] [Review][Patch] `_kandidat_fuer_lauf` läuft vor `_analyse_oder_404`, ein POST auf eine unbekannte Analyse ohne Kandidat liefert 409/422 statt 404 (T-6.4 sagt "Reihenfolge bindend: 1. Analyse laden"). [api/src/squadvector_api/main.py:4361]
- [x] [Review][Patch] `supervision` wird direkt importiert (`import supervision as sv`), ist aber nur transitive Dependency von `trackers`: in `pipeline/pyproject.toml` deklarieren. [pipeline/src/squadvector_pipeline/vision/tracking.py, pipeline/pyproject.toml]
- [x] [Review][Patch] Beide Migrationen interpolieren die lebende Konstante `CV_ZUSTAENDE` in ihre DDL, die Erweiterung hat `_migrate_to_3` rückwirkend verändert (Widerspruch zur eigenen Regel "bestehende nie veraendert"): CHECK-Listen in Migrationen als eingefrorene Literale schreiben. [core/src/squadvector_core/userstore.py:167,198]
- [x] [Review][Patch] Der Cancel-Endpunkt ignoriert die `None`-Rückgabe von `_setze_cancel_marke`: wird der Job im Fenster nach dem Nachziehen terminal, antwortet er 200 und das Frontend sagt einen Abbruch an, der nie gesetzt wurde. Bei `None` 409 antworten. [api/src/squadvector_api/main.py:4435]
- [x] [Review][Patch] Nur der Cancel-Pfad ruft `_leere_tracks`, kein failed-Pfad: ein Fehlschlag nach geschriebenen Parquets (etwa Lizenzfehler in der Manifest-Phase) lässt vollständig aussehende Teil-Artefakte liegen, genau die Variante, die der Docstring als die schlimmere benennt. [pipeline/src/squadvector_pipeline/vision/tracking.py:874-885]
- [x] [Review][Patch] AC-2-Wortlaut nennt Polling auf `GET /jobs/{id}`, das Frontend pollt `GET /api/vision/analyses` (fachlich konsistent mit der Domänentrennung, Vision-Jobs sind aus `/api/jobs` gefiltert): Abweichungsnotiz in den Completion Notes ergänzen. [web/src/lib/api/use-vision.ts:66]
- [x] [Review][Patch] `_entferne_verzeichnis` (`ignore_errors=True`) meldet fehlgeschlagenes Löschen nicht: überleben alte Track-Dateien still, vermischen sich alte und neue anonyme Track-IDs. Nach dem Wipe prüfen, dass das Verzeichnis leer ist, sonst 500 mit deutschem Grund. [api/src/squadvector_api/main.py:3585-3589]
- [x] [Review][Defer] Detektor-`version` im Manifest hängt am unbelegten `trees/`-Cache-Layout und fällt still auf `null` (AC-1-Feld): das Layout belegt nur die Test-Fixture, `snapshot_download(local_dir=...)` schreibt real unter `.cache/huggingface/download/`. [pipeline/src/squadvector_pipeline/vision/tracking.py:553-559] — deferred, nur am echten Snapshot verifizierbar (T-10.1/T-9), vorher AC-1 nicht als voll erfüllt werten
- [x] [Review][Defer] Konkurrierende Reconciliation desselben terminalen Jobs kann auf einem Lese-Request `UserStoreError`/409 geben (zwei parallele GETs im Threadpool). [api/src/squadvector_api/main.py:3719] — deferred, pre-existing: dasselbe Muster besteht seit 8.1 beim Preflight, selbstheilend beim nächsten Poll, gehört als Ganzes gelöst
- [x] [Review][Defer] Der Hinweis "CC-BY-4.0 nur für Trainingsdaten-Herkunft, nicht für Code" wird nicht durchgesetzt, `pruefe` kennt keinen Verwendungszweck. [core/src/squadvector_core/lizenzen.py:33-53, configs/modell-lizenzen.yaml:9] — deferred, Zweck-Parameter erst nötig, wenn ein CC-BY-4.0-Artefakt außerhalb der Trainingsdaten real auftaucht

Dismissed (4): `tracking_laeuft` mit leerer `tracking_job_id` (nur durch Handeingriff erreichbar, jeder Code-Übergang setzt die job_id), Sprint-Status-Mismatch `ready-for-dev` (synct dieser Review-Workflow selbst), Start-Endpunkt ohne Zustands-Nachzug vor dem 409 (Polling heilt binnen 2 s), fehlender Gewichte-Precheck vor dem Wipe (der Neu-Lauf ersetzt die Artefakte ohnehin gewollt).

### Review Findings — Delta e2d79e0 (Correct-Course Gate-B-Neuverankerung), 2026-07-24

Code-Review 2026-07-24 (drei Layer: Blind Hunter, Edge Case Hunter, Acceptance Auditor) auf das Delta `796d008..e2d79e0`, das ungereviewte Correct-Course-Delta seit dem Review vom 2026-07-21. Kernbefund des Acceptance Auditors: die Aufweichung der Gate-Semantik (4 auf 2 blockierende Kennzahlen, 0.90/0.85 auf 0.60/0.55) ist vertraglich gedeckt, AR-21 wurde in `epics.md:2167` im selben Commit neu verankert und der Correct-Course ist PO-freigegeben. Die realen Befunde sind ein ungetesteter Lizenz-Blockade-Pfad, ein irreführender Degradations-Kommentar, nicht nachgezogene Spec-Passagen und eine offene Design-Frage zu `gewaehlt`.

- [x] [Review][Decision] ENTSCHIEDEN 2026-07-24 (Robin): nur dokumentieren, kein Cross-Check. `gewaehlt` wird ohne Gegenprüfung gegen die `bestanden`-Liste des letzten Gate-Berichts vertraut. Ein manuell auf einen durchgefallenen, aber bekannten Kandidaten gesetztes `gewaehlt` startet trotzdem Voll-Läufe, der 409-Guard prüft nur Präsenz, nicht Bestehen. Frage: soll die API/CLI `gewaehlt` gegen den letzten Gate-Report cross-checken, oder ist `gewaehlt` per AD-6/AR-21 die maßgebliche menschliche Behauptung und wird nur dokumentiert. [api/src/squadvector_api/main.py:5188-5200, configs/domain.yaml gewaehlt]
- [x] [Review][Patch] Fehlender Regressionstest: Precision/Recall bestehen, aber `auf_allowlist=False` ergibt `bestanden_kandidat=False` ist ungetestet. Die neue UND-Verknüpfung Lizenz und P/R ist eine echte Verhaltensänderung, Lizenz-Sauberkeit von informativ zu blockierend. [pipeline/src/squadvector_pipeline/vision/auswahl_gate.py:1040-1043]
- [x] [Review][Patch] Irreführender Kommentar/Docstring: `berichtete_werte` und der Entscheid-Text behaupten, die berichteten Kennzahlen speisen die "eingeschraenkt belastbar"-Degradation (8.3B, SM-V2). Real läuft die Degradation über `config.qualitaet.track_abdeckung_min` (0.85, `main.py:4566-4573`), der Gate-Referenzwert `track_abdeckung` (0.90) fließt operativ nirgends. Kommentar auf "nur berichtet zur Einordnung" korrigieren und die 0.90/0.85-Differenz erklären. [pipeline/src/squadvector_pipeline/vision/auswahl_gate.py:478-496, 1077-1082]
- [x] [Review][Patch] Spec-8-2 normative Passagen nicht an den re-anchored Vertrag nachgezogen, jetzt im Widerspruch zu Code und eigener `epics.md`-Änderung: interner Widerspruch T-9.4 (`gewaehlt: b` gesetzt) gegen T-9.5 (kein Gewinner, `gewaehlt` bleibt leer, keine Kombination erfüllt alle vier Muss-Schwellen), veraltetes wörtliches Zitat, alte 4 Schwellen als "nicht angefasst", Anti-Absenkungs-Aussagen, T-9.3 nennt weiter "vier Muss-Kennzahlen". [spec-8-2:74-82, 513, 515, 800]
- [x] [Review][Patch] Entscheid-Else-Text logisch mehrdeutig: "Kein Kandidat erfuellt den Muss-Boden (Precision/Recall) oder die Lizenz-Pruefung", ein Kandidat muss beides erfüllen, sollte "und" statt "oder" heißen. [pipeline/src/squadvector_pipeline/vision/auswahl_gate.py:1085]
- [x] [Review][Patch] Fail-closed-Gleichsetzung dokumentieren: `_lizenzen` setzt `auf_allowlist=False` schon bei fehlender oder leerer Lizenz, "Lizenz unbekannt" wird also hart wie "abgelehnt" behandelt. Der Kommentar bei `bestanden_kandidat` nennt nur "UND Lizenz-Sauberkeit". [pipeline/src/squadvector_pipeline/vision/auswahl_gate.py:710-741, 1038-1043]
- [x] [Review][Patch] Leftover-Referenzen inkonsistent: Berichtstitel trägt weiter "Story 8.2, T-9", die Exit-Code-Docstring mischt alte und Correct-Course-Begründung. Auf den Correct-Course-Stand ziehen. [pipeline/src/squadvector_pipeline/vision/auswahl_gate.py:753, 923-928]
- [x] [Review][Patch] `schema_version` des Gate-Berichts bleibt trotz Struktur-Änderung (schwellen-Keys verschoben, `berichtete_kennzahlen`/`gewaehlt`/`berichtet` neu) auf 1, auf 2 anheben, damit ein Konsument die Verschiebung erkennt. [pipeline/src/squadvector_pipeline/vision/auswahl_gate.py:1093]
- [x] [Review][Defer] Loader akzeptiert unbekannte oder Alt-Keys in `muss_schwellen` still (kein Strict-Key-Check): ein zurückgebliebenes `track_abdeckung` in `muss_schwellen` täuscht Blockade vor, wird aber ignoriert. [core/src/squadvector_core/vision.py:341-353] — deferred, pre-existing: vorbestehendes Loader-Muster, nicht durch dieses Delta verursacht
- [x] [Review][Defer] Die Böden (0.60/0.55) liegen knapp unter den einzigen gemessenen Werten von Kandidat b, das Gate ist damit ein Boden, kein vergleichender Selektor mehr. [configs/domain.yaml:571-572] — deferred, bewusst per Correct-Course (sprint-change-proposal-2026-07-22.md), Beleg-Artefakt im Repo referenzieren

Dismissed (2): `_zahl`-`>0`-Guard lehnt eine 0-Referenz ab (nicht erreichbar, track_abdeckung/id_wechsel-Referenzen sind Schwellen 0.90/1.5, `_mess_wert` deckt den 0-Fall für Messungen ab); Recall-Test-Marge 0.05 vermeintlich flaky (`_pred_verpasst` lässt deterministisch 5/10 komplett weg, Recall exakt 0.5, nicht frame-partiell).

---

## Dev Notes

### Was es schon gibt und was wiederverwendet werden MUSS

Diese Story darf nichts davon neu bauen.

| Bedarf | Bestehendes | Pfad |
|---|---|---|
| Job-Zustand, Phase, Heartbeat, Cancel, atomare `status.json` | `JobStatus`, `write_status`, `read_status`, `orphan_reason`, `pid_alive`, `new_job_id`, `job_dir` | `core/src/squadvector_core/jobs.py` |
| Job-Rahmen im Subprozess | `JobRunner` mit `start/set_phase/check_cancel/finish_*` | `pipeline/src/squadvector_pipeline/jobs/runner.py` |
| **Vorbild für einen kompletten CV-Job-Lauf** | `run_preflight` inkl. lokaler Importe, Lock, Except-Kaskade, Exit-Codes, atomarer JSON-Schreiber | `pipeline/src/squadvector_pipeline/vision/preflight.py:469-543` |
| HSV-Rasenmaske (E-6, E-7) | `cv2.inRange((25,40,40),(95,255,255))` plus Dilate | `pipeline/src/squadvector_pipeline/vision/preflight.py` |
| Lock-Domänen, Single-Flight | `pipeline_lock(..., domain=LOCK_DOMAIN_VISION)`, `probe_lock_owner(..., domain=)` | `pipeline/src/.../jobs/__init__.py:85-123`, `core/.../jobs.py:94-111` |
| **Detachter Start aus der API** | `_starte_preflight` komplett, inkl. Kaltstart-Fenster und Platzhalter-Status | `api/src/squadvector_api/main.py:3694-3788` |
| Zustands-Nachzieh-Logik | `_ziehe_zustand_nach` inkl. Zeit-Fallback | `api/src/squadvector_api/main.py:3610-3678` |
| Job-Abbruch mit Poll-Schleife | `_brich_preflight_ab` | `api/src/squadvector_api/main.py:4112` |
| problem+json | `HTTPException(status, "deutscher Text")` werfen, registrierte Handler übersetzen | `api/src/squadvector_api/main.py:938-990` |
| Nutzer-Store-Migrationskette | `connect_for_api`, `_MIGRATIONS`, `PRAGMA user_version` | `core/src/squadvector_core/userstore.py:164-229` |
| Config-Loader-Muster | `load_vision_config` plus mtime-Cache `_vision_config` | `core/.../vision.py:123`, `api/.../main.py:3355-3370` |
| Vision-Datenschicht im Frontend | `useVisionAnalysen`, `visionPost`, `problemFehler` | `web/src/lib/api/use-vision.ts` |
| Job-UI mit aria-live und Dedupe-Schlüssel | Ansage-Effekt, Fortschrittszeile, Abbruch-Button | `web/src/app/daten/refresh.tsx:183-223, :379-399` |
| Vision-UI komplett | Zustands-Maps, `BefundZeilen`, `AnalyseZeile`, Dialog | `web/src/app/video-analyse/analysen.tsx` |
| Parquet schreiben | `polars`, bereits Pipeline-Dependency | `pipeline/pyproject.toml` |
| Referenzvideo-Beschaffung | `download`, `excerpt`, GSR-Slicing per `ijson` | `scripts/referenzvideo.py` |

### Was neu ist

`configs/modell-lizenzen.yaml`, `core/src/squadvector_core/lizenzen.py`, `pipeline/src/squadvector_pipeline/vision/tracking.py`, die CLI-Subkommandos `cv-tracking`, `cv-modelle-holen` und `cv-auswahl-gate`, zwei API-Endpunkte, `USERSTORE_VERSION = 4`, das Fortschritts-Feld im Job-Vertrag, und die erste Modell-Inferenz im Projekt überhaupt. `torch`, `transformers` und `trackers` kommen heute in `uv.lock` **nicht** vor.

### Invarianten, die diese Story bricht, wenn sie unaufmerksam umgesetzt wird

- **AD-6 / AR-22:** Kein Pipeline-Import im Serving-Prozess. `torch`, `transformers`, `trackers` und `cv2` gehören ausschließlich nach `pipeline/`. Ein `import torch` in `api/` oder `core/` ist ein Fehler, auch ein indirekter über ein gemeinsames Modul.
- **AR-6:** `data/app.db` schreibt **nur** die API. Der Tracking-Job schreibt nach `tracks/`, `manifest.json` und seinen Job-Status, niemals in die Datenbank. Ein `sqlite3.connect` mit Schreibrechten im Pipeline-Code ist ein Fehler.
- **AR-5 / AD-3 / AC-6:** Tracks tragen nur anonyme, lauf-lokale Track-IDs. Keine `player_id`, keine Trikotnummer, kein Name — auch nicht „nur zum Debuggen". Die GSR-Annotationen des Referenzvideos **enthalten** `player_id` und Trikotnummer; sie dürfen ausschließlich im Auswahl-Gate-Vergleich (T-9) verwendet werden und nie in ein Artefakt unter `data/cv/` gelangen.
- **AR-7:** Fehlende Dateien bei existierender Zeile sind typisierte Absenz mit deutschem Erklärtext, nie 500.
- **AR-10 / AC-3:** Abbruch ist kooperativ mit Haltepunkten **innerhalb** langer Phasen, nicht nur am Phasenende. Der Batch-Loop prüft nach jedem Batch.
- **AR-11 / AD-7:** `null` heißt unbekannt, nie 0. Ein Track ohne Team-Zuordnung bekommt `null`, kein Team `a`. Ein Job ohne messbaren Fortschritt bekommt `null`, keine 0.
- **AR-13:** Jede justierbare Schwelle steht genau einmal in `configs/domain.yaml`. Batch-Größe, Seed, Konfidenz-Schwelle, k-Means-Parameter — kein Hardcoding im Job.
- **AR-17:** API-Pfade englisch kebab-case, Web-Routen deutsch, DB-Spalten snake_case, Zeiten UTC ISO-8601, Fehler als RFC-9457 problem+json.
- **NFR-7 / AC-1:** Keine AGPL-Abhängigkeit. Das schließt indirekte ein — `ultralytics` darf über keinen Pfad in `uv.lock` landen. Nach `uv lock` gegenprüfen: `grep -i ultralytics uv.lock` muss leer sein.

### Fallen aus der bestehenden Codebasis

- **Handler sind sync `def`, nicht `async def`.** FastAPI führt sie im Threadpool aus (Kommentar `main.py:991`).
- **`_JOB_START_TIMEOUT_S = 20.0` ist absichtlich großzügig** — die Python-Importe des Job-Prozesses kommen vom Repo unter `/mnt/c` (9p). **Mit `torch` wird der Kaltstart deutlich langsamer als mit OpenCV allein.** Nicht senken; wenn der Wert im Praxistest nicht reicht, ist das eine begründete Config-Änderung mit Notiz, keine stille Anpassung.
- **`data/` liegt via `DATA_DIR` auf ext4 im WSL-Home, nie auf `/mnt/c`** (`core/src/squadvector_core/config.py:12` wirft bei `/mnt/*`).
- **`data/` liegt außerhalb des Repos**, deshalb brauchen `data/cv/` und `data/models/` keinen `.gitignore`-Eintrag. Nicht vorsorglich einen hinzufügen.
- **Es gibt keinen Lint- und keinen Typecheck-Befehl.** Kein ruff, kein mypy, kein eslint. Der einzige automatische Gate ist `pytest` plus `next build` (implizit `tsc`) plus `check-drift.sh`. Nicht eigenmächtig Tooling einführen.
- **`web/AGENTS.md` warnt ausdrücklich:** *„This is NOT the Next.js you know … Read `node_modules/next/dist/docs/` before writing any code."* Next.js 16.2, App Router, Turbopack.
- **Es gibt keine zentrale Query-Key-Factory** im Frontend. Keys stehen als Array-Literale in den Hooks, `VISION_QUERY_KEY` ist die einzige exportierte Konstante.
- **Es gibt keine `conftest.py` im Repo-Root und keine in `core/tests/`.** Wiederverwendbare Pipeline-Helfer liegen bewusst in `pipeline/tests/snapshot_fixtures.py`, nicht in `conftest` — `from conftest import …` löst je nach `sys.path`-Reihenfolge auf das falsche Modul auf.
- **`sources` im `JobStatus` ist ein generischer Fortschritts-Kanal**, nicht auf Scraping-Quellen beschränkt. Der Tracking-Job braucht ihn nicht, die Phasen plus das neue Fortschritts-Feld reichen.

### Erkenntnisse aus Story 8.1

- **Der schwerste Befund des 8.1-Reviews war ein Kriterium, das per Konstruktion nie fehlschlagen konnte.** Die vier Anker der Probe-Homographie zählten sich selbst als Treffer. Übertragen auf 8.2: jede Muss-Schwelle im Auswahl-Gate gegen einen bewusst schlechten Kandidaten gegenprüfen, bevor der Bericht steht. Ein Gate, das jeden durchlässt, ist kein Gate.
- **T-9 der Story 8.1 deckte einen Konstruktionsmangel auf, den die synthetische Test-Fixture nicht zeigte** (960×640 gegen 3840×1906). Dieselbe Lücke droht hier: ein `FakeDetector` in den Tests beweist die Job-Mechanik, nicht die Erkennungsgüte auf echtem Panorama-Material. Nur T-9 kann das.
- **Deutsche Klartext-Gründe in `status.message` und im Job-Log sind das nutzererlebnis-tragende Detail** — das galt in Epic 10 und in 8.1 und gilt hier für jeden der sechs Fehlerpfade.
- **Der Upload-Transport ist repariert** (`web/src/app/api/vision/upload/route.ts`, Streaming per `node:http`). Nicht anfassen, 8.2 lädt nichts hoch.
- **Offen aus 8.1 und bewusst nicht Teil dieser Story:** R-4 und O-4 (Trennschärfe des Homographie-Kriteriums im Preflight, siehe `deferred-work.md`) hängen an Story 8.3A, nicht an 8.2. Der Rest von E-4 (kein echter Früh-Abbruch beim Upload-Größen-Cap) ebenfalls. Beide nicht nebenbei mitreparieren.

### Referenzvideo: was 8.2 wissen muss

Aus `studie/implementation-artifacts/beschaffung-referenzvideo-goalgebra-vision.md`:

- SoccerTrack v2, Spiel 117092, 1. Halbzeit. Auszug 20:00-38:00, 27.000 Frames, **3840×1906, 25 fps, 2,78 GB, MP4/H.264**. Daten CC BY 4.0, Code MIT.
- **Gestitchtes 2-3-Kamera-Panorama (BePro), kein Einzel-Pinhole.** Seitenverhältnis ~2:1, Spieler entsprechend klein im Bild.
- GSR-Format: COCO-artig, `{info, images, annotations}`. `images[]` ein Eintrag je Frame in Frame-Reihenfolge, ID-Schlüssel uneinheitlich (`image_id` **oder** `id`, `referenzvideo.py:168` deckt beide ab). `annotations[]` mit `track_id`, Rolle, Trikotnummer, Team, `player_id`, `bbox_image` (Pixel), `bbox_pitch` (Meter).
- **Auflösungs-Mismatch:** GSR referenziert 3840×1504, das Rohvideo ist 3840×1906. Vor der ersten Precision-Messung klären (T-9.5).
- Universitätsspiele in Japan, Tag- und Nacht, keine Profi-Broadcast-Optik.

Daraus folgt: **keine Annahmen über Seitenverhältnis, Auflösung oder Einzelkamera-Geometrie.** Ein Job, der 16:9 oder Pinhole voraussetzt, lehnt das eigene Referenzvideo ab und bricht SM-V1.

---

## Project Structure Notes

Neue und geänderte Dateien, alle konform zum Structural Seed:

```
configs/modell-lizenzen.yaml                            NEU  Lizenz-Allowlist (AC-1)
configs/domain.yaml                                     UPDATE  Kandidaten korrigiert, vision.tracking, gewaehlt

core/src/squadvector_core/lizenzen.py                   NEU  Allowlist-Loader, pruefe_lizenz
core/src/squadvector_core/vision.py                     UPDATE  auswahl_gate, qualitaet, tracking
core/src/squadvector_core/jobs.py                       UPDATE  JobStatus.fortschritt
core/src/squadvector_core/userstore.py                  UPDATE  Migration 4, Tracking-Zustaende
core/tests/test_lizenzen.py                             NEU
core/tests/test_vision.py                               UPDATE
core/tests/test_jobs.py                                 UPDATE
core/tests/test_userstore.py                            UPDATE

pipeline/src/squadvector_pipeline/vision/tracking.py    NEU  Tracking-Job
pipeline/src/squadvector_pipeline/jobs/runner.py        UPDATE  set_fortschritt
pipeline/src/squadvector_pipeline/cli.py                UPDATE  cv-tracking, cv-modelle-holen, cv-auswahl-gate
pipeline/pyproject.toml                                 UPDATE  torch (cpu-Index), transformers, trackers, scipy
pipeline/tests/test_vision_tracking.py                  NEU
pipeline/tests/test_jobs_runner.py                      UPDATE  set_fortschritt

api/src/squadvector_api/main.py                         UPDATE  2 Endpunkte, Tracking-Nachzug, JobData.fortschritt
api/tests/test_vision_api.py                            UPDATE
api/tests/test_jobs_api.py                              UPDATE  fortschritt im Vertrag
api/openapi.json                                        GENERIERT  npm run codegen

web/src/lib/api/use-vision.ts                           UPDATE  startTracking, cancelTracking, Polling
web/src/app/video-analyse/analysen.tsx                  UPDATE  Zustaende, Phasen, Fortschritt, Abbruch
web/src/app/daten/refresh.tsx                           UPDATE  Fortschrittsbalken
web/src/lib/api/types.gen.ts                            GENERIERT  npm run codegen

studie/implementation-artifacts/auswahl-gate-cv-modelle.md    NEU  versionierter Entscheid (AR-21)
studie/implementation-artifacts/auswahl-gate-cv-modelle.json  NEU  Rohzahlen
```

Laufzeit-Layout, das diese Story füllt:

```
data/models/<repo-id-slug>/          NEU  Modell-Gewichte, einmalig ueber cv-modelle-holen
data/cv/<analyse-id>/
  input/original<endung>             Story 8.1
  preflight/befund.json              Story 8.1
  tracks/detektionen.parquet         Story 8.2  Zwischenstand aus Phase objekterkennung
  tracks/tracks.parquet              Story 8.2  anonyme Tracks (AC-6)
  tracks/lauf.json                   Story 8.2  Lauf-Zusammenfassung
  calibration/                       Story 8.3, bleibt leer
  metrics/                           Story 8.3, bleibt leer
  quality/                           Story 8.3, bleibt leer
  replay/                            Story 8.4, bleibt leer
  manifest.json                      Story 8.1 legt {} an, Story 8.2 fuellt es
data/jobs/.vision.lock               Story 8.1
```

---

## References

- Story-Text und Acceptance Criteria: `studie/planning-artifacts/epics.md#Epic 8 · Story 8.2` (Zeilen 2161-2203), Auswahl-Gate Zeile 2167
- Architecture Requirements AR-5, AR-6, AR-7, AR-8, AR-10, AR-11, AR-12, AR-13, AR-14, AR-15, AR-17, AR-21, AR-22: `studie/planning-artifacts/epics.md#Architecture Requirements` (Zeilen 171-188)
- Design-Rules UX-DR2, UX-DR6, UX-DR14, UX-DR16, UX-DR20: `studie/planning-artifacts/epics.md#Design-Rules` (Zeilen 200-240)
- AD-3, AD-4, AD-5, AD-6, AD-7, AD-9, AD-10, AD-11, AD-13, Consistency Conventions, Stack, Structural Seed, Deferred: `studie/planning-artifacts/architecture/architecture-wbs_final_project-2026-07-10/ARCHITECTURE-SPINE.md` (Zeilen 69-256)
- FR-40, FR-41, NFR-1, NFR-3, NFR-4, NFR-6, NFR-7, SM-V1 bis SM-V3: `studie/planning-artifacts/prds/prd-wbs_final_project-2026-07-10/prd.md` (Zeilen 382-392, 483-484, 532-535)
- State Patterns (CV-Pipeline läuft, CV-Abbruch, CV-Fehlschlag, Experimentell), Accessibility Floor, aria-live-Katalog: `studie/planning-artifacts/ux-designs/ux-wbs_final_project-2026-07-10/EXPERIENCE.md` (Zeilen 96-138)
- Fortschrittsbalken-Optik: `studie/planning-artifacts/ux-designs/ux-wbs_final_project-2026-07-10/DESIGN.md` (Zeile 374)
- Polling-Auslegung (UX-Polling-Verbot betrifft Live-Spielstände, nicht Job-Fortschritt): `studie/planning-artifacts/architecture/architecture-wbs_final_project-2026-07-10/.memlog.md` (Zeile 29)
- Referenzvideo, GSR-Format, Modell-Lizenztabelle, Caveats: `studie/implementation-artifacts/beschaffung-referenzvideo-goalgebra-vision.md`
- Vorgänger-Story, Entscheidungen E-1 bis E-8, Reviewbefunde, offene Punkte O-1 bis O-4: `studie/implementation-artifacts/spec-8-1-video-upload-preflight.md`
- Offene Altlasten (E-4-Rest, R-4): `studie/implementation-artifacts/deferred-work.md`
- Eingefrorene Vision-Schwellen: `configs/domain.yaml` (Zeilen 519-566)

### Externe Quellen zur Modell- und Lizenz-Entscheidung (E-1, Stand 2026-07-20)

- Ultralytics AGPL-3.0: https://www.ultralytics.com/legal/agpl-3-0-software-license und https://docs.ultralytics.com/models/rtdetr
- RT-DETRv2 Gewichte Apache-2.0: https://huggingface.co/PekingU/rtdetr_v2_r50vd
- D-FINE Gewichte Apache-2.0: https://huggingface.co/ustc-community/dfine-large-coco, Code https://github.com/Peterande/D-FINE
- `transformers` Ausgabe-Drift zwischen Minor-Versionen (Begründung für den exakten Pin): https://github.com/huggingface/transformers/issues/43697
- `trackers` (Apache-2.0, ByteTrack/OC-SORT/BoT-SORT, scipy statt lap): https://github.com/roboflow/trackers
- `sv.ByteTrack` deprecated ab supervision 0.28.0: https://supervision.roboflow.com/latest/trackers/
- RF-DETR gemischte Lizenz (XL/2XL unter PML 1.0): https://github.com/roboflow/rf-detr
- PyTorch Determinismus: https://docs.pytorch.org/docs/stable/notes/randomness.html
- uv mit PyTorch-CPU-Index: https://docs.astral.sh/uv/guides/integration/pytorch/

---

## Offene Punkte (nach Umsetzung zu entscheiden, kein Blocker für diese Story)

- **P-1 Kachelung bei kleinen Objekten.** Falls das Auswahl-Gate an Detection Recall scheitert, ist Tiled Inference der nächste Hebel (Frame in überlappende Kacheln zerlegen, je Kachel detektieren, Boxen zusammenführen). Kostet Laufzeit linear zur Kachelzahl. Entscheidung gehört an T-9.5, nicht vorab.
- **P-2 Torwart- und Schiedsrichter-Erkennung.** 8.2 lässt beide bewusst falsch oder auf `null` laufen (E-6), Story 8.5 korrigiert manuell. Ob eine Positions-Heuristik für Torhüter (näher am eigenen Tor, isoliert stehend) den manuellen Aufwand lohnt, entscheidet sich erst mit den Zahlen aus 8.5.
- **P-3 Referenzvideo-Versionierung.** Unverändert offen seit 8.1 (O-2): 2,78 GB passen nicht in kostenloses GitHub-LFS. Gate B (Story 8.5) braucht eine Entscheidung. T-9 dieser Story macht das Problem konkreter, weil das Gate-Ergebnis ohne reproduzierbares Material nicht nachprüfbar ist — der committete Bericht plus `SHA256SUMS` plus das Beschaffungs-Skript sind der Zwischenstand.
- **P-4 GPU-Nutzung.** Der Job läuft per Default auf CPU (E-1, CPU-Wheel). Ist eine CUDA-GPU vorhanden, wäre ein `--geraet`-Schalter plus CUDA-Wheel-Variante der offensichtliche Beschleuniger. Die Laufzeit-Messung in T-9.3 liefert die Zahl, ab der sich das lohnt. Vor Story 8.3 entscheiden, dort kommen weitere Rechenphasen dazu.

---

## Dev Agent Record

### Agent Model Used

Werkzeug Opus 4.8 (1M context), unattended über `Umsetzungs-Lauf`, vier Implementierungs-Subagenten nacheinander.

### Debug Log References

- Download-Fehlschlag Referenzmaterial: `gdown.exceptions.FileURLRetrievalError: Too many users have viewed or downloaded this file recently` für **beide** großen Drive-IDs (`117092_gsr_1st.json`, `117092_panorama_1st_half.mp4`). Google nennt bis zu 24 Stunden Sperrzeit. `117092_bas.json` und `LICENSE-DATA` sind geladen und SHA256-verifiziert.
- Messung der Inferenzkosten auf dieser Maschine (i9-12950HX, 16 Kerne, `torch.cuda.is_available()` ist `False`): RT-DETRv2-R50vd auf CPU 1,0 s/Frame bei Batch 1, 0,65 s/Frame bei Batch 2.
- 2026-07-21 Wiederaufnahme T-9.1: Panorama per Hardlink aus `/mnt/c/Users/robin/Downloads/` nach `downloaded_files/soccertrack_v2/` geseedet (Byte-Größe deckungsgleich mit Pin), `117092_bas.json` und `LICENSE-DATA` frisch geladen und SHA256-verifiziert. `117092_gsr_1st.json` weiterhin quota-gesperrt (`FileURLRetrievalError`), HF-Endpoint weiterhin 401. Robin hat die GSR-Datei manuell im Browser geladen (Byte-Größe exakt 2.695.285.313, Inhalt verifiziert), Auszug 20:00+18min gebaut: exakt 27.000 Frames (deckungsgleich mit GSR-Slice), 620.968 Annotationen, 376 BAS-Events. Die ffmpeg-Warnung „Packet corrupt" beim Schnitt hat keinen Frame gekostet.
- 2026-07-21 T-9.5-Klärung Auflösungs-Mismatch, empirisch entschieden: **Die GSR-Boxen liegen im rohen Videoraum 3840×1906, die Metadaten-Höhe 1504 ist falsch.** Drei unabhängige Belege: (1) Repo-Recherche SoccerTrack-v2, Branch `for_soccernet`: width/height sind im Konverter `convert_csv_to_gsr_json.py:326-327` hartkodierte CLI-Defaults, auf `bbox_image` wird keinerlei Transformation angewendet. (2) Chamfer-Fit der annotierten Platzlinien (26 Linien je Frame, normiert gespeichert, De-Normalisierung mit 3840×1504) auf die sichtbaren weißen Linien dreier Frames: Identity (sx/sy 0,999/0,995, tx=ty=0, Restabstand ~6,5 px), visuell verifiziert über das ganze Panorama inkl. der verzerrten Ränder. (3) GT-freie Personen-Detektionen unterhalb der Seitenlinie sind Betreuer/Ersatzbank, die die GT nicht annotiert, kein Geometrie-Widerspruch. Zeitversatz-Scan (Lags −10..+10, Frames vor/nach dem korrupten Quellpaket bei ~Frame 8181): flach, kein konsistenter Versatz, kein Sprung — GT-Positionsrauschen (20-35 px mittlerer Abstand GT↔Detektion) liegt weit über der Frame-zu-Frame-Bewegung. Konsequenz: `scripts/referenzvideo.py` korrigiert beim Excerpt die images[]-width/height auf 3840×1906 (dokumentiert im Code-Kommentar und in ATTRIBUTION.md), GSR-Slice neu erzeugt. Vorwarnung fürs Gate: die 20-35 px Abstände bei ~28×31-px-Boxen deuten auf schwache IoU-0,5-Werte hin, Kachelung (P-1) ist der vorgesehene Hebel.
- 2026-07-21 Smoke-Lauf des Gates (0,2 min) fand zwei Code-Fehler, beide gefixt und mit Regressions-Test belegt: (1) `auswahl_gate._laufe_kandidat` rief `_tracke` mit der Vor-Review-Signatur auf (Dict-Liste statt Polars-Frame plus track_ids plus frame_indizes) — TypeError im echten Lauf, von der Metrik-Testebene nicht abgedeckt. Fix: Adapter auf die review-gehärtete `_tracke` des Tracking-Jobs, `_erkenne_segment` liefert zusätzlich die Zahl gelesener Frames (Tracker-Update je Frame). Neuer Test `test_laufe_kandidat_traegt_track_ids_durch` fährt die echte Kette mit echtem ByteTrack. (2) Lizenzprüfung renderte „NEIN" trotz durchgehend Apache-2.0: Paket-Metadaten führen Freitext („Apache 2.0 License", „Apache License 2.0"), der ungemappt an SPDX `pruefe` scheiterte. Fix: `_spdx_alias` kanonisiert nur eindeutige Schreibweisen, „BSD License" bleibt bewusst roh. Gate-Tests danach 31 passed, Pipeline-Suite 566 passed.
- 2026-07-21 **Zwei strukturelle Befunde aus der IoU-Diagnose, die den Gate-Ausgang vorzeichnen:** (1) GT-Boxen sind median 28×32 px, Detektor-Boxen 44×78 px. Die GT-Boxgrößen sind laut Repo-Analyse per Regression geschätzt, nicht annotiert (`create_ground_truth.py`). Selbst eine perfekt zentrierte, korrekte Detektion erreicht gegen diese GT maximal IoU ≈ 0,26 — **die Muss-Messung bei IoU 0,5 ist gegen dieses Material geometrisch unbestehbar, für jeden Detektor.** Gemessene beste IoU je GT über drei Frames: ein einziger Wert über 0,25, Rest darunter. (2) Bei Konfidenz 0,5 findet RT-DETRv2 nur 8-10 von 22 GT-Akteuren je Frame (640×640-Eingabe, Spieler ~28 px): Recall-Obergrenze ~0,4 selbst mit perfektem Matching — der von T-9.5/P-1 vorhergesagte Kleine-Objekte-Fall. Schatten-Messung läuft (Kandidaten × Kachelung 3×2 × Matching-Kriterien IoU 0,5/0,25/Fußpunkt 16/32 px) als Entscheidungsgrundlage; die Methodik-Entscheidung (Matching-Kriterium, Kachelung) ist nicht vorweggenommen.
- 2026-07-21 Schatten-Messung (500 Frames, beide Kandidaten, mit/ohne Kachelung 3×2) und Mess-Diagnose (200 Frames, Kandidat a, rohe vs. getrackte Detektionen, Rasen- vs. Polygon-Filter). Kernzahlen: (1) Der E-7-Rasen-Filter verwirft auf dem Nachtmaterial 51 % der GT-Instanzen (4400 → 2176), das Pitch-Polygon aus den GSR-Platzlinien behält 88 % (3880). (2) Das Gate zählt Detection-P/R nur auf Boxen mit Track-ID: rohe Detektionen R=0,101, getrackte R=0,001 — die Tracker-Bestätigung verschluckt >90 % und vermengt Detektor- mit Tracker-Qualität. (3) Kachelung 3×2 hebt den Recall ×5 (0,086 → 0,448 bei Fußpunkt-32px/Polygon), Detektions-Dichte 20,2/Frame ≈ GT-Dichte 19,4/Frame; Laufzeit ×4,7 (614 → 2873 ms/Frame Kandidat a, 350 → 1430 Kandidat b). (4) Bestwert sauber gemessen: Kandidat a gekachelt P=0,43 / R=0,45, Kandidat b gekachelt P=0,30 / R=0,30 (Fußpunkt 32 px). Die eingefrorenen Schwellen 0,90/0,85 sind gegen diese GT unter keinem getesteten Kriterium erreichbar: GT-Positionsrauschen 20-50 px plus regressions-geschätzte Boxgrößen setzen die Messdecke, nicht die Kandidaten-Qualität. Rohzahlen: `schatten_messung.json` im Session-Scratchpad, Skripte ebenda.
- 2026-07-21 **P-4 vorgezogen (User-Entscheid):** eine NVIDIA RTX A2000 8GB ist vorhanden und WSL-tauglich, der CPU-Gate-Lauf hätte ~27 h gekostet. Umgestellt auf torch 2.13.0+cu130 (Index pytorch-cu130; cu128 führt kein torch ≥ 2.12, Workspace-Auflösung per `tool.uv.environments` auf Linux beschränkt — das Projekt läuft ohnehin nur unter WSL). Geräte-Auflösung `_resolve_geraet`: CUDA wenn verfügbar, Override per `SQUADVECTOR_VISION_GERAET=cpu|cuda`; Modell und Eingaben wandern aufs Gerät, Manifest `laufzeit.geraet` trägt das echte Gerät. GPU-Smoke: Kennzahlen geräte-stabil zu CPU auf drei Nachkommastellen (E-9: Vertrag gilt je Plattform), Laufzeit 714/338 ms/Frame (a/b) statt 4466/2112. `grep -ic ultralytics uv.lock` weiter 0, Pipeline-Suite 574 grün. Laufender CPU-Gate-Lauf gestoppt und auf GPU neu gestartet (erwartet ~4,5 h; Rest-Bottleneck ist CPU-seitiges Decode/Preprocessing).
- 2026-07-21 Smoke der neu verankerten Messung (0,2 min, gekachelt): Polygon-Filter behält 5855 von 6600 GT-Instanzen (89 %), Lizenzprüfung „ja", Kandidat a P=0,477 / R=0,512 / Abdeckung 0,302 (4466 ms/Frame), Kandidat b P=0,489 / R=0,512 / Abdeckung 0,299 (2112 ms/Frame). ID-Wechsel-Werte des 12-s-Segments sind Hochrechnungs-Artefakte. **Offizieller 10-min-Lauf gestartet** (beide Kandidaten, extern gelesene Pfade, erwartete Laufzeit 24-28 h auf CPU), Ausgabe nach `studie/implementation-artifacts/auswahl-gate-cv-modelle.md/.json` (T-9.3). T-9.4/T-9.5 folgen nach dem Lauf-Ergebnis.
- 2026-07-21 Nebenbefund Infrastruktur: `downloaded_files/soccertrack_v2/` wurde dreimal extern gelöscht (ca. 02:30, 02:50 und 09:13, kein Platzmangel; Ursache unklar, in Git-Hooks, Werkzeug-Settings, Scripts und Crontab nichts gefunden, User weiß es ebenfalls nicht — Muster passt zu `git clean -xdf`, beim dritten Mal traf es den Symlink). Referenzmaterial liegt jetzt außerhalb des Repos unter `C:\Users\robin\wbs_referenzmaterial\`, im Repo verweist `downloaded_files` als Symlink dorthin. Byte-Größen und SHA256 nach jedem Neuaufbau erneut verifiziert.

### Completion Notes List

**Fertig und verifiziert: T-1 bis T-8 vollständig, dazu T-9.2.**

Alle vier automatischen Gates sind grün:

```
uv run --package squadvector_core pytest core/       154 passed
uv run --package squadvector_pipeline pytest pipeline/  554 passed
uv run --package squadvector_api pytest api/          216 passed
cd web && npm run build                                Drift-Check ok, Exit 0
```

Invarianten gegengeprüft: `grep -ic ultralytics uv.lock` ist `0` (NFR-7, auch kein indirekter AGPL-Pfad), und `api/src` sowie `core/src` importieren an keiner Stelle `torch`, `transformers`, `trackers`, `cv2` oder `scipy` (AD-6).

**Blockiert: T-9.1, T-9.3, T-9.4, T-9.5.** Der Grund ist äußerlich und nicht durch Code behebbar: der Google-Drive-Mirror des Referenzvideos ist quota-gesperrt. Ohne den annotierten Auszug gibt es keine Ground-Truth, also keine Precision-, Recall-, Abdeckungs- und ID-Wechsel-Messung und damit keinen Gate-Entscheid. Das Gate wurde **nicht** umgangen und die Schwellen wurden **nicht** angefasst.

Damit gilt die Regel aus dem Gate-Text und aus T-9.5 sinngemäß: ohne grünen Gate-Entscheid darf T-5 nicht als abgeschlossen gelten. Der Tracking-Job ist gebaut, getestet und über die CLI lauffähig, die Modellwahl ist aber noch nicht belegt. `vision.auswahl_gate.gewaehlt` bleibt bewusst ungesetzt, und die API verweigert den Start ohne ausdrücklichen Kandidaten mit deutschem 409 statt still auf den ersten Kandidaten zu fallen.

**Wiederaufnahme, sobald das Material da ist:**

```
uv run scripts/referenzvideo.py download
uv run scripts/referenzvideo.py excerpt --start 20:00 --minutes 18
uv run --package squadvector_pipeline python -m squadvector_pipeline.cli cv-auswahl-gate \
  --video <auszug>/…mp4 --gsr <auszug>/…gsr.json --minuten 10 \
  --ausgabe studie/implementation-artifacts/auswahl-gate-cv-modelle
```

Zwei Zahlen für die Planung dieses Laufs: bei 0,65 s/Frame auf CPU kostet ein 10-Minuten-Segment rund 2,7 Stunden je Kandidat, also grob 5,5 Stunden für beide. Und die Angleichung der Auflösungen bricht bewusst mit deutscher Meldung ab, wenn sich GSR (3840×1504 laut Beschaffungs-Notiz) und Video (3840×1906) nicht durch einen einheitlichen Faktor ineinander überführen lassen — das ist der in T-9.5 genannte Klärungspunkt, der sich erst am echten Material entscheidet.

**Erwartungshaltung zum Gate-Ergebnis, damit sie beim Wiederaufnehmen nicht überrascht:** das Panorama ist 3840×1906, die Detektoren skalieren intern auf 640×640, die Spieler sind darin sehr klein. Reißt der Recall, ist Tiled Inference der vorgesehene Hebel (P-1), keine Schwellen-Anpassung.

**Entscheidungen, die die Subagenten über den Spec-Wortlaut hinaus getroffen haben, jeweils mit Grund:**

- `transformers` ist auf `5.14.1` gepinnt, nicht auf eine 4.x-Version. Das ist der aktuelle PyPI-Release, beide Kandidaten-Klassen existieren dort unverändert. Der exakte Pin bleibt wie in E-9 begründet.
- `torchvision` musste dazu: ab `transformers` 5.x wirft `AutoImageProcessor.from_pretrained` ohne es einen ImportError. Ebenfalls über den CPU-Index, sonst zieht es CUDA-Torch nach.
- `opencv-python` musste auf `<5` geschrankt werden. `trackers` hängt hart an `opencv-python` statt an der headless-Variante, der erste `uv lock` zog 5.0.0.93, und `cv2` kippte still auf die 5er-API: `HoughLinesP` liefert dort `(N, 4)` statt `(N, 1, 4)`, zwei Preflight-Tests brachen mit `TypeError`. Mit der Schranke stehen beide OpenCV-Pakete auf 4.13.0.92.
- Die Modell-Lizenz im Manifest wird aus dem YAML-Frontmatter der Model-Card des **lokalen** Snapshots gelesen, nicht als Literal im Code hinterlegt. Eine Code-Tabelle kann still von den Gewichten abweichen, die tatsächlich auf der Platte liegen — genau der Fehler, den E-1 gerade behoben hat. Damit ist der von AC-1 geforderte Test echt statt simuliert.
- `_starte_preflight` wurde zu `_starte_vision_job` verallgemeinert statt für den Tracking-Start kopiert. Die deutschen Preflight-Texte sind Zeichen für Zeichen erhalten.
- Im Start-Endpunkt läuft der detachte Start **vor** dem Zustandswechsel, nicht danach wie in T-6.4 Schritt 4 beschrieben. Dieselbe Task fordert zwei Zeilen weiter, dass ein 409 bei belegtem Lock den Ausgangszustand stehen lässt und ein `Popen`-Fehler zurückgerollt wird — in dieser Reihenfolge gilt beides ohne eigenen Rollback-Pfad.
- Die Artefakt-Prüfung nach `succeeded` verlangt `tracks/tracks.parquet` **und** ein nicht-leeres Manifest-Mapping. Story 8.1 legt `manifest.json` als `{}` an, eine reine Existenzprüfung hätte einen Lauf durchgewunken, der nichts geschrieben hat.
- `set_fortschritt` klemmt Werte knapp über 1,0 statt zu werfen. `verarbeitet / gesamt` kann durch Rundung darüber landen, und ein Rundungsartefakt darf einen mehrstündigen Lauf nicht abbrechen.
- Ein leeres zweites k-Means-Cluster bricht den Lauf nicht ab, sondern lässt alle Teams auf `null` und protokolliert den Grund. Ein Video mit nur einer sichtbaren Trikotfarbe ist kein Job-Fehlschlag, und eine geratene Zuordnung wäre schlechter als `null` (AR-11).
- Der Fortschrittsbalken ist eine gemeinsame Komponente `web/src/components/fortschritt.tsx` statt zweimal inline. T-2.4 nennt zwei Einbauorte, nicht die Bauform.
- Die Zustands-Labels im Frontend tragen „Voll-Lauf" im Text, sonst wäre `tracking_fehlgeschlagen` in der Liste nicht von `preflight_fehlgeschlagen` zu unterscheiden.
- Abweichung vom AC-2-Wortlaut („Kurz-Polling auf `GET /jobs/{id}`"): das Frontend pollt `GET /api/vision/analyses`, Phase und Fortschritt kommen über den Zustands-Nachzug der API aus demselben Job-Status. Fachlich gewollt: Vision-Jobs sind aus `GET /api/jobs` herausgefiltert (T-6.1, AR-22), die Domänen bleiben getrennt, der AC-Kern (Kurz-Polling, kein WebSocket, kein SSE, keine Queue) ist erfüllt.

**Nicht Teil des unattended Laufs:** T-10.1, die menschliche Abnahme. Balken-Optik, Phasenwechsel-Ansagen und der Abbruch mitten im Lauf sind nur im laufenden `scripts/dev.sh` gegen einen echten Tracking-Job zu sehen.

**T-9.5-Entscheidungsvorlage (2026-07-21, nach Material-Klärung und Schatten-Messung):** Das Referenzmaterial ist beschafft, verifiziert und geometrisch geklärt (Identity-Mapping, Metadaten-Korrektur). Der Gate-Lauf nach frozen Spec endet aber beweisbar mit 0,000-Werten für beide Kandidaten, aus drei Messgründen, die nicht die Kandidaten-Qualität abbilden: IoU 0,5 ist gegen die regressions-geschätzten GT-Boxgrößen (28×32 px vs. reale Spieler-Boxen 44×78 px) geometrisch unbestehbar (Decke ≈ 0,26), der E-7-Rasen-Filter verwirft nachts 51 % der GT, und Detection-P/R wird nur auf tracker-bestätigten Boxen gezählt. Details und Zahlen im Debug Log. **Optionen:**
1. *(Empfehlung)* Mess-Neuverankerung ohne Schwellen-Anpassung: Fußpunkt-Distanz-Matching (Radius am GT-Rauschen verankert, z. B. 1,5 × GT-Box-Höhe ≈ 48 px), Pitch-Polygon-Filter statt Rasenmaske auf beiden Seiten, Detection-Metriken auf rohen Detektionen, Track-Metriken auf Tracks, Kachelung 3×2 als P-1-Erweiterung in Job und Gate. Danach offizieller 10-min-Lauf; ob die Kandidaten dann bestehen, ist offen und wird ehrlich berichtet.
2. Frozen Spec wörtlich ausführen: offizieller Lauf mit bekanntem 0,000-Ausgang, Bericht committen, Story endet `blocked` mit Befund (T-9.5). Blockiert Gate B (Epics 8.3-8.5).
3. Anderes Referenzmaterial: laut Beschaffungs-Recherche existiert keine lizenzzulässige Alternative; eigene Annotation eines Segments wäre Neuland mit erheblichem Aufwand.
Die Muss-Schwellen in `configs/domain.yaml` bleiben in allen Optionen unangetastet. Entscheidung nicht vorweggenommen. *(Historisch: galt für die hier vorgelegten Optionen. Die Schwellen wurden anschließend über den Correct-Course 2026-07-22 auf eigenem Weg neu verankert, siehe Abschnitt „Auswahl-Gate vor Story-Start".)*

**Was nicht verifiziert werden konnte:** `_lade_detektor` und `_Detektor.detektiere` laufen in der Test-Suite gegen einen gemockten Detektor. Die Erkennungsgüte auf echtem Panorama-Material hängt allein an T-9 — dieselbe Lücke, die die Spec unter „Erkenntnisse aus Story 8.1" für 8.2 vorhergesagt hat.

### File List

**Neu**

- `configs/modell-lizenzen.yaml`
- `core/src/squadvector_core/lizenzen.py`
- `core/tests/test_lizenzen.py`
- `pipeline/src/squadvector_pipeline/vision/tracking.py`
- `pipeline/src/squadvector_pipeline/vision/auswahl_gate.py`
- `pipeline/tests/test_vision_tracking.py`
- `pipeline/tests/test_vision_auswahl_gate.py`
- `web/src/components/fortschritt.tsx`

**Geändert**

- `configs/domain.yaml`
- `core/src/squadvector_core/vision.py`, `jobs.py`, `userstore.py`
- `core/tests/test_vision.py`, `test_jobs.py`, `test_userstore.py`
- `pipeline/pyproject.toml`, `uv.lock`, `pyproject.toml` (Root: `tool.uv.environments`, P-4)
- `pipeline/src/squadvector_pipeline/cli.py`, `jobs/runner.py`, `vision/preflight.py`
- `scripts/referenzvideo.py` (T-9.5: GSR-Metadaten-Korrektur width/height beim Excerpt)
- `pipeline/tests/test_jobs_runner.py`, `test_vision_preflight.py`
- `api/src/squadvector_api/main.py`
- `api/tests/test_vision_api.py`, `test_jobs_api.py`
- `api/openapi.json` (generiert)
- `web/src/lib/api/use-vision.ts`, `types.gen.ts` (generiert)
- `web/src/app/video-analyse/analysen.tsx`, `web/src/app/daten/refresh.tsx`

**Correct-Course 2026-07-22 (Gate-B-Neuverankerung, dieser Lauf):**

- `configs/domain.yaml` — Gate-Schwellen neu verankert, `berichtete_kennzahlen`, `gewaehlt: b`
- `core/src/squadvector_core/vision.py` — `AuswahlGateConfig`-Loader liest Muss plus berichtete Kennzahlen
- `core/tests/test_vision.py` — Loader- und Repo-Config-Assertions an die neue Struktur
- `pipeline/src/squadvector_pipeline/vision/auswahl_gate.py` — `pruefe_schwellen` nur Precision/Recall, neue `berichtete_werte`, Lizenz in `bestanden`, Berichtstrennung Muss/berichtet
- `pipeline/tests/test_vision_auswahl_gate.py` — Tests an den neuverankerten Vertrag
- `api/tests/test_vision_api.py` — Default-Start mit `gewaehlt: b`, Guard als Unit-Test
- `studie/implementation-artifacts/auswahl-gate-cv-modelle.md` und `.json` — **jetzt erzeugt** (aus den committeten deterministischen 2026-07-21-Messwerten unter dem neuen Vertrag neu gerendert, b bestanden)
- `studie/implementation-artifacts/deferred-work.md` — drei Einträge (Fine-Tuning, Entzerrung, Preflight-Frühwarnung)
- entkoppelt vor diesem Lauf gesetzt: `studie/planning-artifacts/epics.md` (Gate-Vertrag), `studie/implementation-artifacts/sprint-status.yaml`, `studie/planning-artifacts/sprint-change-proposal-2026-07-22.md`

**Offen:** ein optionaler echter Gate-Neulauf (statt Neu-Rendern) ist erst möglich, sobald das Referenzmaterial (9,4 GB, aktuell offline) wieder beschafft ist; er würde bytegleiche Zahlen liefern.

### Change Log

| Datum | Was |
|---|---|
| 2026-07-20 | T-1 bis T-8 und T-9.2 umgesetzt, alle vier Gates grün. T-9.1, T-9.3, T-9.4, T-9.5 blockiert durch quota-gesperrten Google-Drive-Mirror des Referenzvideos. Story auf `blocked`. |
| 2026-07-20 | Zwei Bugs aus dem Praxislauf behoben, beide mit Mutationsprobe belegt. **Verwaist-Falle:** `runner.start()` stand hinter den schweren Importen, die unter `/mnt/c` bis zu 100 s kosten. Die API überlagerte ihren Platzhalter nach `orphan_after_seconds` (30 s) als verwaist und schrieb die Analyse-Zeile terminal auf `tracking_fehlgeschlagen`, während der Job weiterrechnete. Terminal heißt: nie wieder eingesammelt. Heartbeat jetzt vor den Importen, Import-Fehler enden sauber statt als eingefrorenes `queued`. **Datenverlust beim Lock-409:** `POST /tracking` räumte `tracks/` weg, bevor `_starte_tracking` den Single-Flight prüfte. Ein 409 löschte damit die Artefakte des vorigen Laufs, während die Zeile weiter `tracking_fertig` zeigte. Die Prüfung steht jetzt als `_pruefe_vision_domaene_frei` vor dem Wegräumen. |
| 2026-07-20 | Korrektur zur Blocking Condition: das 6,7-GB-Panorama liegt lokal vor (`/mnt/c/Users/robin/Downloads/117092_panorama_1st_half.mp4`, Byte-Größe deckungsgleich mit dem Pin in `scripts/referenzvideo.py`), `117092_bas.json` ist ladbar. Gesperrt ist allein die GSR-Ground-Truth `117092_gsr_1st.json`. Gemessene CPU-Laufzeit 1,27 s/Frame statt der geschätzten 0,65, der Gate-Lauf ist damit ein Übernachtläufer. |
| 2026-07-21 | **T-9-Gate ausgeführt, Befund: kein Kandidat besteht.** Offizieller 10-min-Lauf auf GPU (RTX A2000, ~3 h): a 0,682/0,596/0,085/261, b 0,689/0,609/0,080/213 gegen 0,90/0,85/0,90/1,5. Bericht `auswahl-gate-cv-modelle.md`+`.json` committet (AR-21). T-9.1/9.3/9.5 abgehakt, T-9.4 entfällt (kein Gewinner), Schwellen und `gewaehlt` unangetastet. Story bleibt `blocked`, Folge-Entscheidung per Correct Course empfohlen. Davor am selben Tag: GSR-Beschaffung (manueller Browser-Download durch Robin), T-9.5-Klärung Auflösungs-Mismatch (Identity bewiesen, Metadaten-Korrektur), zwei Gate-Bugs gefixt, Mess-Neuverankerung (User-Entscheid), Kachelung (P-1), GPU-Umstieg (P-4, User-Entscheid). |
| 2026-07-21 | **Mess-Neuverankerung des Auswahl-Gates nach User-Entscheid** (T-9.5-Entscheidungsvorlage, Option 1). Umgesetzt: (1) Fußpunkt-Distanz-Matching statt IoU 0,5, Radius 48 px als `vision.auswahl_gate.fusspunkt_radius_px` in `domain.yaml` (am GT-Rauschen verankert, Muss-Schwellen unverändert). (2) Feld-Akteur-Filter des Gates per Pitch-Polygon aus den GSR-Seitenlinien statt HSV-Rasenmaske, auf GT UND Detektionen (die Rasenmaske verwarf nachts 51 % der GT; der eingefrorene Config-Kommentar nannte ohnehin „Pitch-Polygon-Filter", die Implementierung wich ab — zudem filterte das Gate die GT bisher gar nicht, entgegen dem eigenen Berichtstext). (3) Detection-P/R auf rohen Detektionen, Track-Abdeckung und ID-Wechsel auf tracker-bestätigten Boxen (`bewerte` in `bewerte_detektion`/`bewerte_tracks` getrennt). (4) Kachelung 3×2 mit 128 px Überlappung als P-1-Erweiterung: `_KachelDetektor` in `tracking.py`, config-getrieben (`vision.tracking.kachelung`), greift in `_lade_detektor` für Job UND Gate, Raster wandert ins Manifest und als `meta.parameters` in die API (`VisionTrackingParameters.kachelung_*`, codegen aktualisiert). (5) `referenzvideo.py` renormiert beim Excerpt die Pitch-Linien-y auf die reale Videohöhe, damit die Auszugsdatei durchgehend im 3840×1906-Raum konsistent ist. Gates nach dem Umbau: core 159, pipeline 574, api 222 passed, `npm run build` grün. |
| 2026-07-21 | Adversariales Code-Review (Blind Hunter, Edge Case Hunter, Acceptance Auditor: 46 Roh-Befunde, 28 nach Dedupe, siehe „Review Findings"). 21 Patches umgesetzt, die wichtigsten: provisorischer Gate-Entscheid `gewaehlt: a` aus `domain.yaml` entfernt (hebelte AR-21 aus, machte einen API-Test rot), Start-Endpunkt serialisiert per Start-Lock und stasht `tracks/` plus `manifest.json` nach `tracks.alt/` statt destruktiv zu löschen (Lock-Race und Popen-Fehler stellen alles wieder her), Detektionen streamen je Batch als Parquet-Row-Group statt als RAM-Dict-Liste (Decision, Option a), Tracker bekommt jeden verarbeiteten Frame mit Eins-zu-eins-Zuordnung, Cancel-Haltepunkt und Fortschritts-Drossel im input-hash, failed-Pfade räumen Teil-Artefakte, Migrations-DDL v3/v4 als eingefrorene Literale, scipy>=1.15 und supervision direkt deklariert. 3 Defers in `deferred-work.md`. Gates nach den Patches: core 155, pipeline 565, api 222 passed, `npm run build` grün. Status bleibt `blocked`: T-9.1/9.3/9.4/9.5 hängen weiter an der GSR-Ground-Truth, T-10.1 an der menschlichen Abnahme. |
| 2026-07-22 | **Correct-Course Gate-B-Neuverankerung umgesetzt (Story entblockt).** Robin gab den Sprint-Change am 2026-07-22 frei (`planning-artifacts/sprint-change-proposal-2026-07-22.md`), entkoppelte Edits (epics.md:2167, sprint-status) waren gesetzt, das gekoppelte Config/Code-Bündel lief über diesen Dev-Lauf. Gemacht: `configs/domain.yaml` Gate-Schwellen neu verankert (Muss = Worst-Case-Detektions-Boden Precision 0.60 / Recall 0.55 plus Lizenz-Sauberkeit; Track-Abdeckung und ID-Wechsel als `berichtete_kennzahlen`, nicht mehr blockierend; `gewaehlt: b`). `core/vision.py` `AuswahlGateConfig`-Loader liest `muss_schwellen` plus `berichtete_kennzahlen`. `pipeline/.../auswahl_gate.py` `pruefe_schwellen` blockiert nur noch auf Precision/Recall, neue `berichtete_werte`, `bestanden` schließt die Lizenzprüfung ein, Bericht (md/json) trennt Muss von berichteten Kennzahlen. Bericht **aus den committeten deterministischen Messwerten des 2026-07-21-Laufs neu gerendert** (nicht neu gemessen: Referenzmaterial offline, Pipeline deterministisch, echter Produktionscode), b bestanden, `gewaehlt: b`. Drei Deferred-Einträge (Fine-Tuning, Entzerrung, detektions-basierte Preflight-Frühwarnung). Gates: core 157, pipeline (Lauf) grün, api 222 passed. T-9.4 erfüllt, Story von `blocked` auf `review`. Offen bleibt T-10.1 (menschliche Abnahme) und ein optionaler echter Gate-Neulauf, sobald das Referenzmaterial wieder da ist. |

---

## Auto Run Result

Status: `review` (Correct-Course 2026-07-22 umgesetzt, Story entblockt)

**Neuverankerungs-Entscheid (2026-07-22, Correct-Course, freigegeben durch Robin):** Der Gate-Vertrag wurde neu verankert (`planning-artifacts/sprint-change-proposal-2026-07-22.md`). Muss-Schwellen sind jetzt der Worst-Case-Detektions-Boden (Precision ≥ 0,60, Recall ≥ 0,55) plus Lizenz-Sauberkeit. Track-Abdeckung und ID-Wechsel sind auf dem Nacht-Referenz-Segment strukturell nicht erreichbar (Abdeckung recall-gedeckelt, ID-Wechsel jenseits publizierter SOTA) und wurden von blockierenden Muss-Schwellen zu **berichteten Kennzahlen** umgewidmet, die die „eingeschränkt belastbar"-Degradation (8.3B, SM-V2) speisen. **Gewählt: Kandidat b (D-FINE-M + OC-SORT)**, belegt durch die Gesamt-Evidenz (numerisch auf 117092 plus 10-Venue-Sichtprüfung), nicht durch ein Pass/Fail gegen unerreichbare Schwellen.

**Gate-Ergebnis unter dem neuen Vertrag:** Beide Kandidaten bestehen den Muss-Boden (a: 0,682 / 0,596, b: 0,689 / 0,609, beide Apache-2.0 lizenzsauber). `vision.auswahl_gate.gewaehlt: b` ist gesetzt, die API startet den Voll-Lauf ohne Kandidaten-Fehler. Der Bericht `auswahl-gate-cv-modelle.md`/`.json` wurde aus den committeten deterministischen Messwerten des 2026-07-21-Laufs unter dem neuen Vertrag **neu gerendert** (nicht neu gemessen: Referenzmaterial 9,4 GB offline, Pipeline deterministisch, echter Produktionscode). Die berichteten Kennzahlen (a: Abdeckung 0,085 / 261 ID-Wechsel, b: 0,080 / 213) stehen weiter im Bericht, als berichtet statt blockierend.

Fertig und verifiziert: T-1 bis T-9 (T-9.4 über den Correct-Course erfüllt, `gewaehlt: b`). Offen bleibt T-10.1 (menschliche Abnahme der UI, braucht einen lauffähigen Tracking-Lauf) und ein optionaler echter Gate-Neulauf, sobald das Referenzmaterial wieder beschafft ist. Gates nach der Neuverankerung: core 157, pipeline 573, api 222 (test_vision_api 61) passed.
