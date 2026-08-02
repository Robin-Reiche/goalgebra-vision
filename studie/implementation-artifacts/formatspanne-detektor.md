# Formatspanne des Detektors (Story 8.14)

Lauf gestartet: 2026-08-02T00:04:40.108061+00:00, fertig: 2026-08-02T00:28:37.261706+00:00 · `squadvector-pipeline cv-formatspanne`

> Keine Zahl dieses Berichts ist ein Recall und keine eine Praezision. Fuer die gemessenen Klippe liegt keine Annotation vor, es gibt also nichts, wogegen eine einzelne Box zu halten waere. Gezaehlt wird gegen die erwartete Personenzahl und gegen die zeitliche Stabilitaet der Tracks. Ob die gezaehlten Boxen verschiedene richtige Spieler sind, sagt keine der vier Groessen.

## Kurzfassung

- Der Lauf schließt die Lücke, dass jedes bisherige Mess-Artefakt des Projekts vom Venue 117092 stammt. Gemessen sind jetzt 10 Klippe aus 4 Formaten (3840x1504, 3840x1906, 4096x1080, 4096x1084), einer je Venue. Die übrigen Venues sind damit nicht zum ersten Mal angesehen: die Sichtprüfung vom 2026-07-22 nennt für jedes von ihnen Boxen je Frame, von Hand und mit der damaligen Kachelung 3x2 (siehe den Abschnitt "Zweiter Bezugspunkt").
- Meiste rohe Boxen je Frame: 117093 (4096x1080), 128058 (4096x1080), 132877 (4096x1084) mit 24,0 Boxen je Frame und 3,9 %, 2,1 %, 2,5 % Flackern. Gleichstand.
- Wenigste rohe Boxen je Frame: 132831 (3840x1504) mit 8,0 Boxen je Frame und 6,0 % Flackern.
- Der Rasen-Filter verwirft je nach Venue 1,4 % (128057, 4096x1080) bis 66,7 % (132831, 3840x1504) aller Personen-Boxen des Detektors, also 65,3 Prozentpunkte Unterschied. Ob dort Zuschauer oder Spieler fallen, ist nicht gemessen.

## Messbasis

- Material: `files`, 20 Dateien, davon 20 lesbar und 0 nicht lesbar (die nicht lesbaren stehen mit Grund in der Inventur und bilden kein Format). Gezählt sind nur Dateien mit einer der in `vision.upload.formate` erlaubten Endungen: eine Datei mit anderer Endung taucht in diesem Bericht nirgends auf, auch nicht als nicht lesbar
- Startzeit je Klipp: 600 s (Protokoll der 10-Venue-Sichtprüfung, Fenster ab Minute 10)
- Klipp-Länge: 30,0 s wirksam, 30,0 s in der Config (kein Override, der Config-Wert ist wirksam)
- Detektor: ustc-community/dfine-medium-coco (Kandidat b), Tracker ocsort, Rechen-Präzision fp16, Gerät cuda
- Kachelung: 4 mal 2, unverändert aus `vision.tracking.kachelung`
- Hardware: 12th Gen Intel(R) Core(TM) i9-12950HX (12 Kerne), GPU NVIDIA RTX A2000 8GB Laptop GPU, Gerät cuda
- Laufzeit: 1293,8 s auf der monotonen Uhr des Prozesses, 1437,2 s auf der Systemuhr zwischen Start und Ende, davon 75,0 s Modell laden (zur Differenz siehe den Laufzeit-Abschnitt)

<details><summary>Parameterstand der beteiligten Config-Abschnitte</summary>

```json
{
  "formatspanne": {
    "start_s": 600.0,
    "klipp_s": 30.0,
    "kurz_abschnitt_s": 0.5,
    "klippe_je_format": 7
  },
  "tracking": {
    "kachelung": {
      "spalten": 4,
      "zeilen": 2,
      "ueberlappung_px": 128
    },
    "detektion_min_konfidenz": 0.5,
    "seed": 20260720,
    "batch_frames": 16,
    "rasen_pruef_radius_px": 12,
    "praezision": "fp16",
    "frame_schritt": 1
  },
  "qualitaet": {
    "erwartete_personen": 22
  },
  "overlay": {
    "halte_fenster_s": 1.0
  },
  "detektor": {
    "kandidat": "b",
    "detector": "ustc-community/dfine-medium-coco",
    "detector_klasse": "DFineForObjectDetection",
    "tracker": "ocsort"
  }
}
```

</details>

## Abdeckung je Format

| Format | Dateien | Venues | gemessene Klippe |
|---|---|---|---|
| 3840x1504 | 2 | 1 | 1 |
| 3840x1906 | 2 | 1 | 1 |
| 4096x1080 | 14 | 7 | 7 |
| 4096x1084 | 2 | 1 | 1 |

> Die Spalten stehen nebeneinander, damit der Abdeckungsgrad sichtbar ist und nicht behauptet werden muss: höchstens ein Klipp je Venue, gedeckelt bei 7 Klippen je Format.

## Gemessene Klippe

> Die 22 sind 2 mal 11 Feldspieler inklusive Torwart und ohne Schiedsrichtergespann. Sie sind eine Bezugsgröße und keine Obergrenze: der Detektor sieht Schiedsrichter, Betreuer und Auswechselbank mit, ein Wert über 22 ist deshalb keine Übererfüllung und ein Wert darunter kein Fehlbetrag.

> Der Startframe ist der Wert, den der Container nach dem Positionieren MELDET, keine Bestätigung: `CAP_PROP_POS_FRAMES` gibt nach dem Setzen den angeforderten Wert zurück, unabhängig davon, wo der Dekoder tatsächlich steht. Bei einem Container ohne verlässliche Indextabelle kann das gelesene Bild daneben liegen.

> "Behalten" sind die Detektionen nach dem Rasen-Filter, "Boxen je Frame" zählt davon nur die mit bestätigter Track-ID und nimmt den Median über die Frames. Beide Zahlen beschreiben denselben Klipp und sind trotzdem verschieden: behaltene Detektionen geteilt durch gelesene Frames liegt regelmäßig über dem Median, weil der Tracker nicht jede Box bestätigt und ein Median keine Mittelung ist.

### 3840x1504

Kachel-Seitenverhältnis bei 4x2: 1,236 bis 1,382 (berichtet, nicht angepasst)

| Venue | Zustand | Boxen je Frame | Sichtbarkeit Median | unter Kurz-Schwelle | Flackern | Tracks |
|---|---|---|---|---|---|---|
| 132831 | roh | 8,0 von 22 | 0,38 s | 57,0 % | 6,0 % | 74 |
| 132831 | überbrückt | 9,0 von 22 | 1,96 s | 27,6 % | 2,0 % | 74 |

| Venue | Datei | Startframe (gemeldet) | Frames gelesen | Frames ohne Spieler | Detektionen vor Rasen-Filter | davon verworfen | behalten |
|---|---|---|---|---|---|---|---|
| 132831 | `132831_panorama_1st_half-009.mp4` | 15000 | 750 von 750 | 0 | 21463 | 14318 (66,7 %) | 7145 |

### 3840x1906

Kachel-Seitenverhältnis bei 4x2: 1,006 bis 1,125 (berichtet, nicht angepasst)

| Venue | Zustand | Boxen je Frame | Sichtbarkeit Median | unter Kurz-Schwelle | Flackern | Tracks |
|---|---|---|---|---|---|---|
| 117092 | roh | 15,0 von 22 | 0,28 s | 64,6 % | 10,2 % | 118 |
| 117092 | überbrückt | 19,0 von 22 | 2,40 s | 18,8 % | 1,8 % | 118 |

| Venue | Datei | Startframe (gemeldet) | Frames gelesen | Frames ohne Spieler | Detektionen vor Rasen-Filter | davon verworfen | behalten |
|---|---|---|---|---|---|---|---|
| 117092 | `117092_panorama_1st_half-005.mp4` | 15000 | 750 von 750 | 0 | 25642 | 10721 (41,8 %) | 14921 |

### 4096x1080

Kachel-Seitenverhältnis bei 4x2: 1,725 bis 1,916 (berichtet, nicht angepasst)

| Venue | Zustand | Boxen je Frame | Sichtbarkeit Median | unter Kurz-Schwelle | Flackern | Tracks |
|---|---|---|---|---|---|---|
| 117093 | roh | 24,0 von 22 | 0,44 s | 51,6 % | 3,9 % | 76 |
| 117093 | überbrückt | 27,0 von 22 | 5,50 s | 17,5 % | 0,5 % | 76 |
| 118575 | roh | 20,0 von 22 | 0,44 s | 54,6 % | 4,0 % | 93 |
| 118575 | überbrückt | 23,0 von 22 | 2,72 s | 25,7 % | 1,0 % | 93 |
| 118576 | roh | 23,0 von 22 | 0,44 s | 54,2 % | 3,6 % | 82 |
| 118576 | überbrückt | 25,0 von 22 | 4,20 s | 22,9 % | 0,8 % | 82 |
| 118577 | roh | 19,0 von 22 | 0,44 s | 52,1 % | 2,7 % | 65 |
| 118577 | überbrückt | 21,0 von 22 | 4,52 s | 15,3 % | 0,7 % | 65 |
| 118578 | roh | 20,0 von 22 | 0,52 s | 49,2 % | 4,2 % | 89 |
| 118578 | überbrückt | 23,0 von 22 | 3,12 s | 21,8 % | 0,9 % | 89 |
| 128057 | roh | 22,0 von 22 | 0,48 s | 50,2 % | 2,7 % | 79 |
| 128057 | überbrückt | 24,0 von 22 | 2,88 s | 29,4 % | 0,7 % | 79 |
| 128058 | roh | 24,0 von 22 | 0,52 s | 49,3 % | 2,1 % | 66 |
| 128058 | überbrückt | 25,0 von 22 | 4,80 s | 19,2 % | 0,5 % | 66 |

| Venue | Datei | Startframe (gemeldet) | Frames gelesen | Frames ohne Spieler | Detektionen vor Rasen-Filter | davon verworfen | behalten |
|---|---|---|---|---|---|---|---|
| 117093 | `117093_panorama_1st_half-011.mp4` | 15000 | 750 von 750 | 0 | 25457 | 5011 (19,7 %) | 20446 |
| 118575 | `118575_panorama_1st_half-009.mp4` | 15000 | 750 von 750 | 0 | 20411 | 3294 (16,1 %) | 17117 |
| 118576 | `118576_panorama_1st_half-008.mp4` | 15000 | 750 von 750 | 0 | 24110 | 4066 (16,9 %) | 20044 |
| 118577 | `118577_panorama_1st_half-001.mp4` | 15000 | 750 von 750 | 0 | 18833 | 1814 (9,6 %) | 17019 |
| 118578 | `118578_panorama_1st_half-006.mp4` | 15000 | 750 von 750 | 0 | 21303 | 2413 (11,3 %) | 18890 |
| 128057 | `128057_panorama_1st_half-001.mp4` | 15000 | 750 von 750 | 0 | 19268 | 273 (1,4 %) | 18995 |
| 128058 | `128058_panorama_1st_half-002.mp4` | 15000 | 750 von 750 | 0 | 21498 | 1361 (6,3 %) | 20137 |

### 4096x1084

Kachel-Seitenverhältnis bei 4x2: 1,719 bis 1,910 (berichtet, nicht angepasst)

| Venue | Zustand | Boxen je Frame | Sichtbarkeit Median | unter Kurz-Schwelle | Flackern | Tracks |
|---|---|---|---|---|---|---|
| 132877 | roh | 24,0 von 22 | 0,68 s | 46,8 % | 2,5 % | 88 |
| 132877 | überbrückt | 26,0 von 22 | 3,32 s | 21,5 % | 0,7 % | 88 |

| Venue | Datei | Startframe (gemeldet) | Frames gelesen | Frames ohne Spieler | Detektionen vor Rasen-Filter | davon verworfen | behalten |
|---|---|---|---|---|---|---|---|
| 132877 | `132877_panorama_1st_half-007.mp4` | 15000 | 750 von 750 | 0 | 30988 | 10795 (34,8 %) | 20193 |

## Anker: 117092 gegen den veröffentlichten Overlay-Befund

Die rohen Werte des 117092-Klipps stehen hier neben den Werten aus `implementation-artifacts/befund-overlay-tragfaehigkeit-2026-07-29.md`, Abschnitt 1. Jene Messung lief über 375 Frames desselben Venues, diese über 750 Frames ab Sekunde 600. Beide benutzen dieselbe Rechnung (`overlay_flackern.py` Z. 48 bis 97).

| Größe | veröffentlicht | dieser Lauf | Abweichung (relativ) |
|---|---|---|---|
| Boxen je Frame (Median) | 15,0 | 15,0 | ±0 % |
| Sichtbarkeit Median (s) | 0,24 | 0,28 | +17 % |
| Abschnitte unter 0,5 s | 66,2 % | 64,6 % | -2 % |
| Flackern je Frameübergang | 10,5 % | 10,2 % | -2 % |

> Die Werte sind nicht identisch und sollen es nicht sein. Vier Unterschiede stehen zwischen den beiden Messungen, und keiner davon ist die Definition: ein anderes Zeitfenster derselben Halbzeit, die 2,0-fache Klipp-Länge (30,0 gegen 15,0 s), eine andere Quelldatei (jener Lauf las den geschnittenen und neu kodierten Auszug `soccertrack_v2/excerpt_20m00s_18min/117092_excerpt.mp4`, dieser die Originaldatei der Inventur) und ein anderer Code-Pfad (jener der volle Job-Lauf mit Team-Zuordnung und Ball, dieser die verkürzte Kette ohne beides). Der Unterschied bei der Sichtbarkeit beträgt 0,28 gegen 0,24 s, rund 17 Prozent, beim Flackern liegt er in derselben Größenordnung. Welcher Anteil der Abweichung auf welchen der vier Unterschiede entfällt, ist nicht gemessen. Gleich ist allein die Rechnung, und nur darauf kommt es hier an: die Zahlen der übrigen Formate stehen damit auf derselben Skala wie der veröffentlichte Befund.

## Zweiter Bezugspunkt: die 10-Venue-Sichtprüfung vom 2026-07-22

`planning-artifacts/sprint-change-proposal-2026-07-22.md` nennt für alle zehn Venues Boxen je Frame, gesichtet auf einem Fenster von 24 s ab Minute 10, also auf demselben Zeitfenster wie dieser Lauf (daher stammt `start_s`). **Kein Anker, sondern eine Einordnung:** jene Zahlen entstanden von Hand mit der damaligen Kachelung 3x2, diese maschinell mit der ausgelieferten 4x2. Die Spalten stehen deshalb nebeneinander und tragen keine Abweichungs-Spalte.

| Venue | Format | Sichtprüfung (3x2, von Hand) | dieser Lauf (roh) |
|---|---|---|---|
| 132831 | 3840x1504 | 6 | 8,0 |
| 117092 | 3840x1906 | 14 | 15,0 |
| 117093 | 4096x1080 | 21 | 24,0 |
| 118575 | 4096x1080 | 16 | 20,0 |
| 118576 | 4096x1080 | 22 | 23,0 |
| 118577 | 4096x1080 | 18 | 19,0 |
| 118578 | 4096x1080 | 18 | 20,0 |
| 128057 | 4096x1080 | 18 | 22,0 |
| 128058 | 4096x1080 | 24 | 24,0 |
| 132877 | 4096x1084 | 22 | 24,0 |

> Verglichen wird allein **Boxen je Frame**. Die zweite Spalte jener Tabelle ist die Track-**Länge** (erster bis letzter Frame eines Tracks), nicht die Sichtbarkeit am Stück: zwei verschiedene Größen, die nur ähnlich heißen. Sichtbarkeit, Anteil kurzer Abschnitte und Flackerrate sind auf diesen Venues vor diesem Lauf nirgends gemessen.

## Was diese Zahlen nicht sind

- Keine Zahl dieses Berichts ist ein Recall und keine eine Praezision. Fuer die gemessenen Klippe liegt keine Annotation vor, es gibt also nichts, wogegen eine einzelne Box zu halten waere. Gezaehlt wird gegen die erwartete Personenzahl und gegen die zeitliche Stabilitaet der Tracks. Ob die gezaehlten Boxen verschiedene richtige Spieler sind, sagt keine der vier Groessen.
- Ein Unterschied zwischen zwei Formaten ist nie sauber dem Format zuzurechnen: die Klippe stammen von verschiedenen Venues und unterscheiden sich in Licht, Kameraabstand, Zoom, Spielerdichte und Szene. Die Sonde schliesst die Luecke 'auf diesem Material ist nichts gemessen', sie liefert keine Kausalitaet zwischen Aufloesung und Guete.
- Keine Erfüllungsquote. Die 22 sind 2 mal 11 Feldspieler inklusive Torwart und ohne Schiedsrichtergespann. Sie sind eine Bezugsgröße und keine Obergrenze: der Detektor sieht Schiedsrichter, Betreuer und Auswechselbank mit, ein Wert über 22 ist deshalb keine Übererfüllung und ein Wert darunter kein Fehlbetrag.
- Keine Aussage über die Kalibrierung. Die vier Größen leben in Pixeln und Frames, nicht in Metern; der Positionsfehler der Projektion ist an anderer Stelle gemessen (`vision.kalibrierung.gemessene_stauchung`).
- Kein Vergleich zwischen Venues bei unterschiedlicher Szene. Ein Nachtspiel mit dichter Szene und ein Tagesspiel mit weiter Kamera sind zwei verschiedene Aufgaben, auch bei gleichem Format.
- Kein Auftrag. Ein auffälliger Wert ist ein Befund: die Sonde misst den ausgelieferten Stand, sie justiert weder Schwellen noch Kachelung nach.

## Laufzeit

| Venue | Format | Frames gelesen | Laufzeit | je Videosekunde |
|---|---|---|---|---|
| 132831 | 3840x1504 | 750 | 129,1 s | 4,30 s |
| 117092 | 3840x1906 | 750 | 137,6 s | 4,59 s |
| 117093 | 4096x1080 | 750 | 119,6 s | 3,99 s |
| 118575 | 4096x1080 | 750 | 118,7 s | 3,96 s |
| 118576 | 4096x1080 | 750 | 118,7 s | 3,96 s |
| 118577 | 4096x1080 | 750 | 118,4 s | 3,95 s |
| 118578 | 4096x1080 | 750 | 117,8 s | 3,93 s |
| 128057 | 4096x1080 | 750 | 118,4 s | 3,95 s |
| 128058 | 4096x1080 | 750 | 118,8 s | 3,96 s |
| 132877 | 4096x1084 | 750 | 119,2 s | 3,97 s |
| **Klippe zusammen** | | | **1216,3 s** | |

Dazu 75,0 s Modell laden, einmalig für den ganzen Lauf: zusammen 1291,2 s.

> Der Lauf meldet zwei Gesamtzeiten: 1293,8 s auf der monotonen Uhr des Prozesses und 1437,2 s auf der Systemuhr zwischen `lauf_utc` und `fertig_utc`, also +143,3 s Unterschied. Auf die monotone Zahl führen die Klipp-Zeiten plus das Modell-Laden (1291,2 s); die restlichen 2,6 s sind die Inventur über alle Dateien und die Vorbereitung des Laufs. Das Schreiben der beiden Artefakte steckt in keiner der beiden Zahlen: die Laufzeit wird gestempelt, bevor der Bericht entsteht. Die Differenz zur Systemuhr ist nicht gemessen und hat zwei plausible Ursachen: unter WSL2 wird die Systemuhr gegen den Host nachgeführt und die monotone Uhr nicht, und eine Unterbrechung des Hosts zählt die monotone Uhr ebenfalls nicht mit. Welche der beiden hier greift, sagt der Lauf nicht. Für die Kosten je Videosekunde gilt die monotone Zahl, für die Frage, wie lange ein Mensch gewartet hat, die Systemuhr.

## Inventur

| Datei | Venue | Format | fps | Frames | Dauer | Status |
|---|---|---|---|---|---|---|
| `117092_panorama_1st_half-005.mp4` | 117092 | 3840x1906 | 25,0 | 67375 | 44,9 min | lesbar |
| `117092_panorama_2nd_half-010.mp4` | 117092 | 3840x1906 | 25,0 | 67550 | 45,0 min | lesbar |
| `117093_panorama_1st_half-011.mp4` | 117093 | 4096x1080 | 25,0 | 67625 | 45,1 min | lesbar |
| `117093_panorama_2nd_half-006.mp4` | 117093 | 4096x1080 | 25,0 | 70475 | 47,0 min | lesbar |
| `118575_panorama_1st_half-009.mp4` | 118575 | 4096x1080 | 25,0 | 71850 | 47,9 min | lesbar |
| `118575_panorama_2nd_half-002.mp4` | 118575 | 4096x1080 | 25,0 | 73425 | 49,0 min | lesbar |
| `118576_panorama_1st_half-008.mp4` | 118576 | 4096x1080 | 25,0 | 72825 | 48,5 min | lesbar |
| `118576_panorama_2nd_half-003.mp4` | 118576 | 4096x1080 | 25,0 | 72775 | 48,5 min | lesbar |
| `118577_panorama_1st_half-001.mp4` | 118577 | 4096x1080 | 25,0 | 72425 | 48,3 min | lesbar |
| `118577_panorama_2nd_half-007.mp4` | 118577 | 4096x1080 | 25,0 | 72475 | 48,3 min | lesbar |
| `118578_panorama_1st_half-006.mp4` | 118578 | 4096x1080 | 25,0 | 70350 | 46,9 min | lesbar |
| `118578_panorama_2nd_half-004.mp4` | 118578 | 4096x1080 | 25,0 | 70975 | 47,3 min | lesbar |
| `128057_panorama_1st_half-001.mp4` | 128057 | 4096x1080 | 25,0 | 67625 | 45,1 min | lesbar |
| `128057_panorama_2nd_half-010.mp4` | 128057 | 4096x1080 | 25,0 | 70350 | 46,9 min | lesbar |
| `128058_panorama_1st_half-002.mp4` | 128058 | 4096x1080 | 25,0 | 68975 | 46,0 min | lesbar |
| `128058_panorama_2nd_half-003.mp4` | 128058 | 4096x1080 | 25,0 | 67750 | 45,2 min | lesbar |
| `132831_panorama_1st_half-009.mp4` | 132831 | 3840x1504 | 25,0 | 67775 | 45,2 min | lesbar |
| `132831_panorama_2nd_half-008.mp4` | 132831 | 3840x1504 | 25,0 | 68375 | 45,6 min | lesbar |
| `132877_panorama_1st_half-007.mp4` | 132877 | 4096x1084 | 25,0 | 67700 | 45,1 min | lesbar |
| `132877_panorama_2nd_half-005.mp4` | 132877 | 4096x1084 | 25,0 | 69350 | 46,2 min | lesbar |

> Auflösung, Bildrate, Framezahl und Dauer sind ANGABEN DES CONTAINERS (`CAP_PROP_*`), keine eigene Messung: nachgezählt hat sie niemand. Gegen den dekodierten Frame geprüft wird allein die Auflösung, und zwar am ersten Bild jedes gemessenen Klipps, weil die Kachelgrenzen auf ihr stehen.

> Exit 0 dieses Laufs heißt: der Bericht ist geschrieben. Die Sonde ist kein Gate, und keine der Zahlen oben ist bestanden oder durchgefallen.

