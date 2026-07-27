# Befund 3: Team-Zuordnung gegen die GSR-Annotation

Lauf gestartet: 2026-07-26T20:15:12.660902+00:00, dieser Befund fertig: 2026-07-26T21:57:35.460876+00:00 · `squadvector-pipeline cv-messbasis`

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

Laufzeit dieses Befunds: 0.1 s

## Ergebnis

- Status: gemessen
- Gewaehlte Permutation unserer Labels: a → left, b → right
- Gesamt-Trefferquote: 0.805
- Bewertete Zuordnungen: 118375 von 118443 mit GSR-Team
- Anteil ohne unser Team (null, nie als Fehler gezaehlt): 0.001

| GSR-Rolle | Trefferquote | bewertet | mit GSR-Team |
|---|---|---|---|
| goalkeeper | 0.977 | 11238 | 11290 |
| player | 0.787 | 107137 | 107153 |

> Unsere Labels ``a`` und ``b`` sind frei benannt (k-Means ueber Torso-Farben). Gewertet wird die bessere der beiden Permutationen, die gewaehlte steht oben. Eine Detektion ohne unser Team zaehlt nie als Fehler, ihr Anteil steht getrennt daneben (AR-11).

> Weil die bessere Permutation nachtraeglich gewaehlt wird, liegt der Boden dieser Quote bei zwei Teams auf 0,5, nicht auf 0. Eine Quote nahe 0,5 heisst: keine Team-Trennung. Der Abstand zu 0,5 ist die Aussage, nicht der Absolutwert.

> Gewertet wird nur, was Detektion und Fusspunkt-Zuordnung getroffen haben: 118443 von 317865 Ground-Truth-Instanzen im Feld. Wie der In-Sample-Hinweis in Befund 2 ist das die optimistische Seite, eine Person, die der Detektor gar nicht findet, kann auch kein falsches Team bekommen.

