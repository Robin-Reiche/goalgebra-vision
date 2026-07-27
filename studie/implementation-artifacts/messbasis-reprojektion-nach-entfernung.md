# Befund 2: Reprojektionsfehler nach Entfernung

Lauf gestartet: 2026-07-26T20:15:12.660902+00:00, dieser Befund fertig: 2026-07-26T20:15:42.213297+00:00 · `squadvector-pipeline cv-messbasis`

## Messbasis

- Video: `/mnt/c/Users/robin/wbs_referenzmaterial/soccertrack_v2/excerpt_20m00s_18min/117092_excerpt.mp4`
- GSR-Ground-Truth: `/mnt/c/Users/robin/wbs_referenzmaterial/soccertrack_v2/excerpt_20m00s_18min/117092_gsr_excerpt.json`
- Segment: 10.0 min, 15000 Frames bei 25.0 fps
- Video-Auflösung: 3840x1906, GSR-Auflösung: 3840x1906
- Angleichung der Auflösung: identisch (3840x1906), keine Angleichung noetig
- Hardware: 12th Gen Intel(R) Core(TM) i9-12950HX (12 Kerne), GPU NVIDIA RTX A2000 8GB Laptop GPU, Geraet cuda

<details><summary>Parameterstand der beteiligten Config-Abschnitte</summary>

```json
{
  "tracking": {
    "seed": 20260720,
    "batch_frames": 16,
    "frame_schritt": 1,
    "detektion_min_konfidenz": 0.5,
    "team_stichprobe_detektionen": 2000,
    "team_max_abstand_lab": 30.0,
    "rasen_pruef_radius_px": 12,
    "kachelung": {
      "spalten": 4,
      "zeilen": 2,
      "ueberlappung_px": 128
    },
    "praezision": "fp16"
  },
  "kalibrierung": {
    "stichproben_frames": 24,
    "min_linien_je_frame": 6,
    "ransac_toleranz_px": 8.0,
    "segmente": 3,
    "segment_ueberlappung_anteil": 0.15,
    "min_korrespondenzen": 8,
    "min_korrespondenzen_je_segment": 6,
    "kompensation_intervall_frames": 25,
    "kompensation_max_punkte": 400,
    "drift_toleranz_px": 2.0
  },
  "aggregation": {
    "glaettung_fenster_frames": 9,
    "glaettung_ordnung": 2,
    "max_geschwindigkeit_m_s": 12.0,
    "max_beschleunigung_m_s2": 8.0,
    "sprint_min_geschwindigkeit_m_s": 5.5,
    "sprint_min_dauer_s": 1.0,
    "ballbesitz_max_abstand_m": 3.0,
    "pass_min_distanz_m": 5.0,
    "pass_max_dauer_s": 4.0,
    "schuss_min_geschwindigkeit_m_s": 12.0,
    "schuss_max_dauer_s": 2.5,
    "tor_halbbreite_m": 3.66,
    "heuristik_toleranz_s": 2.0
  },
  "auswahl_gate": {
    "gewaehlt": "b",
    "fusspunkt_radius_px": 48
  },
  "bericht": {
    "dauer_klassen_s": [
      0.5,
      1.0,
      2.0,
      5.0,
      10.0,
      30.0
    ],
    "entfernungs_klassen": 10,
    "gsr_akteur_rollen": [
      "player",
      "goalkeeper"
    ]
  }
}
```

</details>

Laufzeit dieses Befunds: 26.1 s

## Ergebnis

- Korrespondenzen: 22 (Guard-Untergrenzen: 8 global, 6 je Segment)
- Bezugspunkt der Entfernung im Pitch-Frame (Projektion des unteren Bildmittelpunkts [1920.0, 1906.0], ungeklemmt): x = 58.64 m, y = -3.16 m
- Mittlerer Fehler ueber alle Korrespondenzen: 0.816 m, Median 0.411 m

| Entfernung von (m) | bis (m) | Korrespondenzen | Fehler Median (m) | Fehler Mittel (m) |
|---|---|---|---|---|
| 6.91 | 34.35 | 2 | 1.341 | 1.341 |
| 45.44 | 46.46 | 2 | 0.257 | 0.257 |
| 49.37 | 54.15 | 3 | 0.857 | 0.808 |
| 58.73 | 60.07 | 2 | 0.848 | 0.848 |
| 61.06 | 61.76 | 2 | 0.013 | 0.013 |
| 64.63 | 64.98 | 2 | 0.780 | 0.780 |
| 65.53 | 70.49 | 2 | 0.765 | 0.765 |
| 71.14 | 73.72 | 3 | 0.043 | 0.537 |
| 74.73 | 82.00 | 2 | 0.986 | 0.986 |
| 84.92 | 92.21 | 2 | 1.965 | 1.965 |

> Gemessen wird UNGEKLEMMT. Das Klemmen von ``projiziere`` zoege einen groben Fehlfit auf den Feldrand und schoente die Guete.

> Der Bezugspunkt ist NICHT die Kamera-Position. Eine Homographie der Bodenebene kann das Kamerazentrum gar nicht liefern. Berichtet wird der Feldpunkt unter dem unteren Bildmittelpunkt, also der naechste sichtbare Feldpunkt in Blickrichtung, aus derselben Kalibrierung gemessen. Die Entfernungen sind Abstaende zu diesem Punkt, kein Kamera-Abstand.

> Der Fehler ist ein IN-SAMPLE-Residuum: gemessen wird auf genau den Korrespondenzen, die die Homographie gefittet haben. Er beschreibt die Passung des Fits, nicht die Genauigkeit auf ungesehenen Punkten, und ist damit die optimistische Seite.

> Die Klassen sind Dezile ueber 22 Korrespondenzen, also wenige Werte je Klasse. Die Tabelle zeigt die Streuung, sie belegt bei diesem n keinen Entfernungs-Trend.

