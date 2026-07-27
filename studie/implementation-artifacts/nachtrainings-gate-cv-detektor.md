# Nachtrainings-Gate CV-Detektor (Story 8.8, AR-21)

Erzeugt: 2026-07-27T18:04:32.903129+00:00 · `squadvector-pipeline cv-nachtraining-gate`

## Urteil

**NICHT BESTANDEN**: Precision 0.531 gegen Boden 0.85, Recall 0.128 gegen Boden 0.8. Beide Boeden stehen in configs/domain.yaml (vision.nachtraining), eine nicht bestimmte Kennzahl besteht nicht.

Zero-shot-Referenz ueber dasselbe Segment: Precision 0.693, Recall 0.658 (Quelle: `implementation-artifacts/auswahl-gate-cv-modelle-kachel-4x2.json`, Kandidat b).

## Reichweite des Ergebnisses

> Trainingsmaterial und Gate-Segment stammen aus derselben Partie 117092, dieselbe Kamera, dasselbe Stadion, dieselben zwei Mannschaften, dieselbe Beleuchtung. Der gemessene Wert gilt damit fuer diese Partie und ist keine belegte Aussage ueber fremdes Material. Frame-disjunkt ist die Wahl belegbar, domaenen-disjunkt ist sie nicht.

> Der sha256-Guard vergleicht Datei-Hashes: er faengt die identische Datei, nicht den Fall, dass ein Trainingsvideo die Gate-Frames als Teilmenge enthaelt. Genau dieser Fall existiert real, files/117092_panorama_1st_half-005.mp4 enthaelt den Gate-Auszug. Der Schutz ist damit teils organisatorisch.

## Messbasis

- Video: `/mnt/c/Users/robin/wbs_referenzmaterial/soccertrack_v2/excerpt_20m00s_18min/117092_excerpt.mp4`
- GSR-Ground-Truth: `/mnt/c/Users/robin/wbs_referenzmaterial/soccertrack_v2/excerpt_20m00s_18min/117092_gsr_excerpt.json`
- Segment: 10.0 min, 15000 Frames bei 25.0 fps
- Matching: Fusspunkt-Distanz <= 48 px, Feld-Filter pitch-polygon aus GSR-Seitenlinien (317865 von 329978 GT-Instanzen im Feld)
- Tracker unveraendert: ocsort, Kachelung 4x2 mit 128 px Ueberlappung

## Basismodell und Herkunft

- Basismodell: `ustc-community/dfine-medium-coco` (DFineForObjectDetection), Version 4ab9f5e466432f4fcf9a9a023da6aa5ecc9c9829, Lizenz apache-2.0
- Nachtrainiertes Gewicht: `goalgebra/dfine-medium-nachtrainiert`, sha256 963987275eee
- Label-Verfahren: Selbst-etikettiert: Detektionen des zero-shot-Detektors ab label_min_konfidenz, gefiltert ueber die Rasenmaske am Fusspunkt und das ungeklemmt projizierte Feldrechteck, ergaenzt um eine Blob-Suche in den Rasenkonturen (arXiv:2011.10336) mit denselben zwei Fusspunkt-Filtern plus IoU-Pruefung gegen alle Detektions-Kandidaten des Frames. Kein fremder annotierter Datensatz.
- Labels: 16632 Kacheln, 13262 vom Detektor, 16203 aus der Blob-Suche, labels.jsonl sha256 239f5719ea40

| Trainingsvideo | sha256 | Aufloesung | Frame-Bereich | Datenlizenz |
|---|---|---|---|---|
| `117092_panorama_2nd_half-010.mp4` | eb088f442ca0 | 3840x1906 | 0 bis 67525 | CC-BY-4.0 |

> Attribution: SoccerTrack v2 (Atom Scott, Ikuma Uchida, Kento Kuroda, Yufi Kim, Keisuke Fujii), https://atomscott.github.io/SoccerTrack-v2/, arXiv:2508.01802, CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Aenderung gegenueber dem Original: aus den Bildern selbst erzeugte Pseudo-Labels und ein darauf nachtrainiertes Detektor-Gewicht.

## Hardware und Laufzeit

- CPU: 12th Gen Intel(R) Core(TM) i9-12950HX (12 Kerne)
- GPU: NVIDIA RTX A2000 8GB Laptop GPU, Geraet cuda
- Gate-Lauf (Detektion und Tracking): 3276.4 s
- Label-Erzeugung und Training: Label-Erzeugung und Training laufen im eigenen Kommando cv-nachtraining; ihre Laufzeiten stehen als laufzeit_label_s und laufzeit_training_s in der bilanz.json des Arbeitsverzeichnisses.

## Kennzahlen

| Klasse | Precision | Recall | Treffer | Falsch-Positiv | Verpasst |
|---|---|---|---|---|---|
| Spieler (nachtrainiert) | 0.531 | 0.128 | 40560 | 35820 | 277305 |
| Spieler (zero-shot) | 0.693 | 0.658 | — | — | — |
| Ball (nachtrainiert) | — | — | 0 | 0 | 0 |
| Ball (zero-shot) | 0.000 | — | 0 | 4486 | — |

> Trainiert wurde ausschliesslich auf `person`. Jede Ball-Vorhersage in einer Trainingskachel wurde damit als Hintergrund bestraft, die Ball-Faehigkeit degradiert. Das wird gemessen und berichtet statt versteckt; nutzersichtbar regrediert nichts, weil Story 8.7 alle ballbezogenen Kennzahlen ohnehin verweigert, solange ball_praezision null ist.

- Track-Abdeckung: 0.013, ID-Wechsel je Spieler je 10 min: 29.5
- Lizenzen: {"detector_code": "Apache-2.0", "detector_gewichte": "Apache-2.0", "tracker_code": "Apache-2.0", "tracker_gewichte": "keine (trainingsfrei)", "auf_allowlist": true}

## Befund: warum der Recall einbricht

Von Hand ergaenzt nach dem Lauf, die Zahlen stammen aus `bilanz.json` des Arbeitsverzeichnisses und aus der Messbasis oben.

Das Nachtraining hat den Detektor nicht verbessert, sondern deutlich verschlechtert: Recall 0.658 auf 0.128, Precision 0.693 auf 0.531. Die Ursache steht in der Label-Bilanz und ist keine Vermutung.

Der Trainingssatz etikettiert 10.92 Personen je Frame (4.92 vom Detektor, 6.01 aus der Blob-Suche, ueber 2698 gelabelte Frames). Im Gate-Segment sind 21.2 Personen je Frame tatsaechlich anwesend. Rund die Haelfte der Personen in jeder behaltenen Trainingskachel trug also kein Label und wurde als Hintergrund trainiert. Genau diesen Mechanismus beschreibt die Design Note "Warum Kacheln ohne Label verworfen werden" fuer leere Kacheln, und die dort getroffene Regel schuetzt nicht davor: sie verwirft die Kachel ohne jedes Label, aber nicht die unetikettierte Person neben einer etikettierten. Bei Ausgangs-Recall 0.658 ist das kein Randfall, sondern der Normalfall.

Zwei Verstaerker kommen dazu:

- `label_min_konfidenz: 0.80` haelt 13262 von 86246 Detektions-Kandidaten, also 15.4 Prozent. Der Wert war ausdruecklich geraten (siehe Restrisiko der Story), und er hat den Detektor-Zweig auf ein Sechstel eingedampft, statt nur die Phantome abzuschneiden.
- Die Blob-Suche stellt mit 6.01 Labels je Frame die Mehrheit gegen 4.92 vom Detektor. Ihre Treffergenauigkeit ist auf diesem Material nie gemessen worden, das stand als Restrisiko in der Story und ist damit der groesste unbelegte Anteil am Trainingssatz.

Drei weitere Ursachen sind mit diesem Lauf **nicht ausgeschlossen** und stehen als eigene Eintraege im Deferred-Work-Ledger. Sie stammen aus der Pruefung nach dem Lauf und sind hier genannt, damit der Befund nicht mehr behauptet, als er belegt:

- Eine Box landet nur in der Kachel, die ihre Mitte enthaelt. Bei 4x2-Kachelung mit 128 px Ueberlappung ist jede Person im Ueberlappungsstreifen in der Nachbarkachel sichtbar, traegt dort aber kein Label und wurde als Hintergrund trainiert. Das ist derselbe Mechanismus wie oben, nur aus dem Code statt aus der Schwelle.
- Das Trainings-Rezept faehrt Backbone und Kopf mit derselben Lernrate, ohne Warmup, ohne Schedule und ohne Gradient-Clipping, und der beste Stand wird ueber den Validierungsverlust auf denselben Pseudo-Labels gewaehlt. Das misst Treue zu fehlerhaften Labels und nicht Erkennungsguete.
- Die Zoom-Augmentierung bettet die Kachel bei Faktor unter 1 in schwarze Flaeche ein, eine Bildstatistik, die der Inferenzpfad nie liefert.

Der Befund bleibt damit: **dieser Lauf** hat den Detektor verschlechtert. Dass selbst-etikettiertes Nachtraining auf diesem Material grundsaetzlich nicht traegt, ist damit nicht belegt. Ein neuer Anlauf braucht zuerst die drei Punkte oben und danach eine neue Messung gegen dieselbe Ground Truth.

**Die ID-Wechsel-Zahl darf nicht als Verbesserung gelesen werden.** 29.5 ID-Wechsel je Spieler je 10 Minuten gegen 273.6 in der Messbasis sieht wie ein Gewinn aus, ist aber die Folge des Recall-Einbruchs: die Track-Abdeckung liegt bei 0.013, es wird kaum noch etwas detektiert, das die Identitaet wechseln koennte. Weniger Messung ist keine bessere Messung.

## Folge

Der Boden ist verfehlt. Der zero-shot-Detektor bleibt in Betrieb, vision.auswahl_gate.gewaehlt bleibt unveraendert, und Story 8.9 entfaellt. Die Story ist damit fertig, nicht gescheitert.

<details><summary>Parameterstand des Laufs</summary>

```json
{
  "nachtraining": {
    "label_min_konfidenz": 0.8,
    "label_frame_schritt": 25,
    "blob_min_flaeche_px": 400,
    "blob_max_flaeche_px": 8000,
    "blob_min_hoehe_breite": 1.0,
    "blob_max_hoehe_breite": 4.0,
    "blob_max_iou_mit_detektion": 0.1,
    "augment_zoom_min": 0.5,
    "augment_zoom_max": 2.0,
    "augment_spiegeln_anteil": 0.5,
    "epochen": 2,
    "batch_kacheln": 4,
    "lernrate": 0.0001,
    "gewichtsverfall": 0.0001,
    "validierungs_anteil": 0.2,
    "gate_precision_min": 0.85,
    "gate_recall_min": 0.8
  },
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
  "auswahl_gate": {
    "gewaehlt": "b",
    "fusspunkt_radius_px": 48
  }
}
```

</details>

