# Heuristik-Gate: Pass- und Schuss-Erkennung

Erzeugt: 2026-07-23T19:55:51.201314+00:00
Video: `downloaded_files/soccertrack_v2/excerpt_20m00s_18min/117092_excerpt.mp4`
Ground Truth: `downloaded_files/soccertrack_v2/excerpt_20m00s_18min/117092_bas_excerpt.json`
Gemessenes Fenster: 10.0 min (15000 Frames, 25.0 fps)
Matching-Toleranz: 2.0 s
Reprojektionsfehler der Kalibrierung: 0.816 m

## Muss-Schwellen (blockierend laut Spec, Schwellen unveraendert)

| Ereignis | Praezision | Muss-Schwelle | erfuellt |
|---|---|---|---|
| pass | 1.000 | 0.70 | ja |
| schuss | — | 0.60 | — |

## Berichtete Kennzahlen (nicht blockierend)

| Ereignis | Praezision | Recall | richtig positiv | erkannt | Ground Truth (Stichprobe) |
|---|---|---|---|---|---|
| pass | 1.000 | 0.030 | 3 | 3 | 100 |
| schuss | — | 0.000 | 0 | 0 | 8 |

> Eine Praezision unterhalb der Muss-Schwelle wird berichtet, nicht angepasst: der Wert gilt als eingeschraenkt belastbar (SM-V2) und degradiert die betroffene Kennzahl, er blockiert die Story nicht. Null erkannte Ereignisse liefern eine nicht bewertbare Praezision (—).
