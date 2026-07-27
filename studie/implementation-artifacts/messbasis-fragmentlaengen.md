# Befund 1: Fragmentlaengen der Spieler-Identitaeten

Lauf gestartet: 2026-07-26T20:15:12.660902+00:00, dieser Befund fertig: 2026-07-26T21:57:35.202103+00:00 · `squadvector-pipeline cv-messbasis`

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

Laufzeit dieses Befunds: 5500.3 s

## Ergebnis

- Ground-Truth-Spieler-Tracks: 23
- Verarbeitete Frames: 15000
- Fragmente (maximale Laeufe derselben Vorhersage-ID): 8431
- Frames mit Treffer: 118443 von 317865 GT-Frame-Instanzen

| Kennzahl | Frames | Sekunden | Strecke (m) |
|---|---|---|---|
| Median | 4.0 | 0.16 | 0.14 |
| p90 | 31.0 | 1.24 | 1.79 |
| Maximum | 2453.0 | 98.12 | 55.86 |

## Histogramm der Fragment-Dauer

| Klasse | Fragmente |
|---|---|
| ab 0 s bis 0.5 s | 6512 |
| ab 0.5 s bis 1 s | 856 |
| ab 1 s bis 2 s | 558 |
| ab 2 s bis 5 s | 365 |
| ab 5 s bis 10 s | 104 |
| ab 10 s bis 30 s | 34 |
| ab 30 s und mehr | 2 |

> Die Strecke je Fragment ist im kanonischen Pitch-Frame gemessen, aus derselben Kette wie der Voll-Lauf (Kalibrierung, Kamerakompensation, Fusspunkt-Projektion). Sie ist die Feldkoordinaten-Haelfte des Befunds: wie weit eine Identitaet traegt, bevor sie wechselt.

> Was ein Fragment bricht: ein Wechsel der Vorhersage-ID, ein Frame ohne Treffer UND eine Luecke in der Frame-Nummer. Die Zahl mischt damit Identitaets-Wechsel und Detektions-Ausfall und ist die UNTERGRENZE der Identitaets-Haltezeit, nicht die Haltezeit selbst. Wer die beiden Ursachen trennen will, braucht den Grund je Grenze, und den misst dieser Befund nicht.

> Ueber die Fragmentgrenze hinweg wird nichts summiert, und ein Schritt oberhalb von 12.0 m/s faellt aus der Strecke heraus, statt als gelaufener Meter zu zaehlen (AR-11). Verworfen wurden 178 Schritte in 118 Fragmenten.

> Gemessen wird auf ROHEN Positionen und nur gegen den Geschwindigkeits-Deckel. Die Glaettung und das Beschleunigungs-Gate, die `track_kennzahlen` zusaetzlich faehrt, laufen hier nicht: diese Strecke ist die Fragment-Laenge im Feld, nicht die Distanz-Kennzahl des Voll-Laufs, und die beiden Zahlen sind nicht dieselben.

