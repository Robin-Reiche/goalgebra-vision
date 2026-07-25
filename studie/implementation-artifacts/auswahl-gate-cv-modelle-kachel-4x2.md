# Auswahl-Gate CV-Modelle (Story 8.2, T-9, Vertrag neu verankert im Correct-Course 2026-07-22)

Erzeugt: 2026-07-25T15:17:24.984717+00:00 · `squadvector-pipeline cv-auswahl-gate`

## Messbasis

- Video: `/mnt/c/Users/robin/wbs_referenzmaterial/soccertrack_v2/excerpt_20m00s_18min/117092_excerpt.mp4`
- GSR-Ground-Truth: `/mnt/c/Users/robin/wbs_referenzmaterial/soccertrack_v2/excerpt_20m00s_18min/117092_gsr_excerpt.json`
- Segment: 10.0 min, 15000 Frames bei 25.0 fps (beide Kandidaten laufen ueber dasselbe Segment)
- Matching: Fusspunkt-Distanz <= 48 px (Mess-Neuverankerung 2026-07-21, T-9.5: die GT-Boxgroessen sind regressions-geschaetzt, IoU misst dagegen die GT-Konvention statt der Kandidaten; Begruendung in spec-8-2)
- Feld-Akteur-Filter: pitch-polygon aus GSR-Seitenlinien, auf Ground-Truth UND Detektionen (317865 von 329978 GT-Instanzen im Feld)
- Detection-Kennzahlen auf ROHEN Detektionen, Track-Kennzahlen auf tracker-bestaetigten Boxen
- Kachelung: 4x2, Ueberlappung 128 px (P-1)
- **Angleichung der Auflösung:** identisch (3840x1906), keine Angleichung noetig

## Hardware

- CPU: 12th Gen Intel(R) Core(TM) i9-12950HX (16 Kerne)
- GPU: NVIDIA RTX A2000 8GB Laptop GPU
- Geraet des Laufs: cuda

## Muss-Schwellen (blockierend, configs/domain.yaml)

Neuverankerung Correct-Course 2026-07-22: Muss ist der Worst-Case-Detektions-Boden plus die Lizenz-Sauberkeit. Track-Abdeckung und ID-Wechsel sind auf dem Nacht-Referenz-Segment strukturell nicht erreichbar (Abdeckung recall-gedeckelt, ID-Wechsel jenseits SOTA) und werden berichtet, statt zu blockieren.

| Kennzahl | Schwelle |
|---|---|
| Detection Precision | >= 0.6 |
| Detection Recall | >= 0.55 |
| Lizenz-Sauberkeit | auf configs/modell-lizenzen.yaml |

## Berichtete Kennzahlen (nicht blockierend, speisen die Degradation 8.3B/SM-V2)

| Kennzahl | Referenzwert |
|---|---|
| Track-Abdeckung | >= 0.9 |
| ID-Wechsel je Spieler je 10 min | <= 1.5 |

Der Ball ist ausgewiesene Kennzahl **ohne** Muss-Schwelle.

## Kandidat a

- Detector: `PekingU/rtdetr_v2_r50vd` (RTDetrV2ForObjectDetection)
- Tracker: `bytetrack`

### Versionen

| Paket | Version |
|---|---|
| python | 3.11.15 |
| torch | 2.13.0+cu130 |
| transformers | 5.14.1 |
| trackers | 2.5.0.post0 |
| opencv | 4.13.0 |
| numpy | 2.4.6 |

### Lizenzen (Code und Gewichte getrennt)

| Artefakt | Lizenz |
|---|---|
| Detector-Code (`transformers`) | Apache-2.0 |
| Detector-Gewichte | Apache-2.0 |
| Tracker-Code (`trackers`) | Apache-2.0 |
| Tracker-Gewichte | keine (trainingsfrei) |

Alle gegen `configs/modell-lizenzen.yaml` geprueft: ja

### Laufzeit: 5464.0 s (364 ms/Frame)

### Muss-Kennzahlen (blockierend)

| Kennzahl | Wert | Schwelle | Ergebnis |
|---|---|---|---|
| detection_precision | 0.682 | >= 0.6 | bestanden |
| detection_recall | 0.645 | >= 0.55 | bestanden |
| lizenz_sauber | ja | auf Allowlist | bestanden |

### Berichtete Kennzahlen (nicht blockierend)

| Kennzahl | Wert | Referenz |
|---|---|---|
| track_abdeckung | 0.090 | >= 0.9 |
| id_wechsel_pro_spieler_10min | 357.043 | <= 1.5 |

**Ergebnis Kandidat a: BESTANDEN**

### Ball (ausgewiesen, ohne Muss-Schwelle)

- Precision: 0.000, Recall: —
- Track-Abdeckung: —

## Kandidat b

- Detector: `ustc-community/dfine-medium-coco` (DFineForObjectDetection)
- Tracker: `ocsort`

### Versionen

| Paket | Version |
|---|---|
| python | 3.11.15 |
| torch | 2.13.0+cu130 |
| transformers | 5.14.1 |
| trackers | 2.5.0.post0 |
| opencv | 4.13.0 |
| numpy | 2.4.6 |

### Lizenzen (Code und Gewichte getrennt)

| Artefakt | Lizenz |
|---|---|
| Detector-Code (`transformers`) | Apache-2.0 |
| Detector-Gewichte | Apache-2.0 |
| Tracker-Code (`trackers`) | Apache-2.0 |
| Tracker-Gewichte | keine (trainingsfrei) |

Alle gegen `configs/modell-lizenzen.yaml` geprueft: ja

### Laufzeit: 3654.5 s (244 ms/Frame)

### Muss-Kennzahlen (blockierend)

| Kennzahl | Wert | Schwelle | Ergebnis |
|---|---|---|---|
| detection_precision | 0.693 | >= 0.6 | bestanden |
| detection_recall | 0.658 | >= 0.55 | bestanden |
| lizenz_sauber | ja | auf Allowlist | bestanden |

### Berichtete Kennzahlen (nicht blockierend)

| Kennzahl | Wert | Referenz |
|---|---|---|
| track_abdeckung | 0.076 | >= 0.9 |
| id_wechsel_pro_spieler_10min | 273.565 | <= 1.5 |

**Ergebnis Kandidat b: BESTANDEN**

### Ball (ausgewiesen, ohne Muss-Schwelle)

- Precision: 0.000, Recall: —
- Track-Abdeckung: —

## Entscheid

Bestanden (Muss: Precision/Recall plus Lizenz-Sauberkeit) haben: Kandidat a, Kandidat b. Track-Abdeckung und ID-Wechsel sind berichtete, NICHT blockierende Kennzahlen (Correct-Course 2026-07-22): auf dem Nacht-Referenz-Segment ist die Abdeckung strukturell recall-gedeckelt und die ID-Wechsel-Schwelle liegt jenseits publizierter SOTA. Ihr Referenzwert dient nur der Einordnung; ob eine Ergebniszeile als "eingeschraenkt belastbar" gilt (8.3B, SM-V2), entscheidet zur Laufzeit vision.qualitaet.track_abdeckung_min, nicht dieser Bericht. Gewaehlter Stack (configs/domain.yaml): Kandidat b.

