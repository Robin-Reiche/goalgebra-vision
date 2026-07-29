# Befund: Roboflow Universe vollständig gesichtet, ein einziger brauchbarer Fund

Stand 2026-07-29. Anlass war Robins Frage, ob unter den rund 300 fußballbezogenen
Projekten auf Universe etwas liegt, das die gemessenen Lücken schließt. Die
Sichtung ist über die REST-Suche gelaufen und damit vollständig statt
gestichprobt. Reproduzierbar über `rf_ernte.py` und `rf_fernzip.py` in diesem
Verzeichnis.

---

## 1. Kurzfassung

**Nein, mit einer Ausnahme.** 3.431 eindeutige Projekte geerntet, 38 Anfragen,
keine ungemessen. Davon tragen **9** eindeutig fußballspezifische Feld-Klassen,
das größte hat 492 Bilder. Alle vier Kandidaten mit fünfstelliger Bildzahl sind
bei der Sichtprüfung etwas anderes gewesen. Der einzige brauchbare Fund ist ein
kleiner Satz Veo-Material, also feste Weitwinkelkamera, und der taugt als
Domänen-Beleg und Taxonomie-Vorlage, nicht als Trainingssatz.

---

## 2. Zugang und Werkzeug

`universe.roboflow.com` antwortet auch mit Browser-User-Agent mit HTTP 403
(Cloudflare). Die REST-Suche `api.roboflow.com/universe/search?q=` ist dagegen
offen und braucht nur einen kostenlosen API-Key. Gemessene Eigenschaften:

| Eigenschaft | Befund |
|---|---|
| Sperre nach zu vielen Anfragen | **230 Minuten**, nicht dokumentiert |
| `limit=50` / `limit=100` | wirkungslos, `page_size` bleibt 12 |
| `project_type=keypoint-detection` | wirkungslos, Ergebnis bleibt gemischt |
| `q=... images>5000` | **greift serverseitig** |
| `q=class:goalkeeper` | **greift serverseitig** |

`limit` und `project_type` stehen in der Doku beim Python-SDK, die REST-Suche
ignoriert beide. Ein Abstand von 15 Sekunden je Anfrage (4/min) lief 38
Anfragen ohne eine einzige Sperre durch, 5 Sekunden (12/min) lief in die
230-Minuten-Sperre.

**Wichtiger als der Suchweg ist der Lesezugriff.** `rf_fernzip.py` liest einen
Universe-Export über HTTP-Range, ohne ihn herunterzuladen: für die Annotationen
eines 5.189-MB-Exports wurden **7,33 MB** übertragen, für ein Stichprobenbild
0,12 bis 3,13 MB. Damit ist jeder Datensatz in Sekunden auf Zahlen **und**
Augenschein prüfbar. Genau die Sichtprüfung hat vier von vier Großkandidaten
erledigt.

---

## 3. Bestand

| Größe | Wert |
|---|---|
| Projekte | 3.431 |
| Lizenzen | 3.130 CC BY 4.0, 134 Public Domain, 110 MIT, 43 ohne Angabe, 12 BY-NC-SA 4.0, 2 ODbL |
| Typen | 2.788 Objekt-Detektion, 248 Instanz-Segmentierung, 243 Keypoint, 114 Klassifikation, 38 semantische Segmentierung |
| mit fußballspezifischen Feld-Klassen | **9**, größtes 492 Bilder |

---

## 4. Die vier Großkandidaten, alle erledigt

| Kandidat | Bilder | Lizenz | Was es wirklich ist |
|---|---|---|---|
| `tomcannon/field-keypoints-yzd2x` | 19.981 | MIT | Renderbilder eines Fußball-Videospiels. Pappaufsteller als Zuschauer, Debug-Text `ALTERNATE FUNCTION 4` auf der LED-Bande. Erklärt auch die 28 von 28 sichtbaren Keypoints im Median: ein Renderer kennt auch die Landmarken außerhalb des Bildes. |
| `ai-in-sports/football-field-tkgnq` | 19.824 | CC BY 4.0 | NFL-Broadcast. Klassen `t-50`, `tr-40`, `bl-30` sind Yard-Marken, dazu `yard-numbers`. |
| `football-project-joztn/football-field-pose-sserl` | 8.902 | CC BY 4.0 | Stark augmentierter Broadcast-Ausschnitt, eine Kategorie heißt wörtlich `football-players-detection-3zvbc - v1`. |
| `footballai-cdhbb/football-field-xqbmo` | 2.968 | CC BY 4.0 | NFL, Klasse `touchdown_zone`. |

Das Wort "football" ist die Falle. Alle vier hätten die Metadaten passiert.

---

## 5. Der eine brauchbare Fund

**`sergie/soccer-pitch-lines-qf9ld`**, 492 Bilder, CC BY 4.0, herunterladbar,
Instanz-Segmentierung mit 22 Feld-Elementen: `center_circle`, `center_point`,
`half_line`, `left_penalty_arc`, `right_penalty_arc`, `penalty_spot`,
Torräume, Strafräume, Ecken, Seitenlinien. Dazu
**`labeling-0iw42/football-pitch-ax0cb`**, 92 Bilder, dieselbe Taxonomie.

Beide sind **Veo-Aufnahmen** (Wasserzeichen im Bild), also feste
Weitwinkelkamera auf Amateur- und Halbprofi-Niveau, nachts unter Flutlicht. Das
ist die nächste Verwandtschaft zu unserem Panorama, die auf Universe existiert.
`workspace-gkuoq/football-matchs-pitch` führt dieselben 492 Bilder, ist aber
über keine Version abrufbar.

**Wert nüchtern:** 584 Bilder aus offenbar ein bis zwei Spielen an einem
Stadion. Kein Trainingssatz. Wohl aber der erste In-Domain-Beleg, dass
Mittelkreis, Elfmeterpunkt und Strafraumbogen auf dieser Kameraart annotierbar
sind, und eine von zwei unabhängigen Hochladern bestätigte Taxonomie für die
Mittelfeld-Landmarken, die uns fehlen.

---

## 6. Gemessene Lizenz-Wäsche

Drei Spieler-Datensätze lieferten identische Boxgrößen-Quantile bis zur vierten
Stelle. Per md5 über die Bildinhalte geprüft:

**312 der 372 Bilder des CC-BY-lizenzierten `roboflow-jvuqo/football-players-detection-3zvbc`
liegen byte-identisch im MIT-deklarierten `general-1zdku/football-player-detection-full`**
(83,9 Prozent Überlappung). Die Dateistämme lauten `08fd33_0_10_png`, die
Namenskonvention der DFL Bundesliga Data Shootout auf Kaggle, deren Regeln
"Competition-Use Only" plus Löschpflicht vorsehen.

Derselbe Bildbestand liegt also einmal als CC BY 4.0 und einmal als MIT auf der
Plattform. Für AR-15 ist damit für keinen der beiden ein ehrlicher
Manifest-Eintrag schreibbar. Nebenbei ist es eine Leckage-Falle: wer beide
mischt, hat 84 Prozent Duplikate zwischen Train und Test.

---

## 7. Korrektur einer eigenen Aussage: der Skalen-Abstand ist klein

Die naheliegende Begründung "Broadcast zeigt Spieler mit 100 bis 250 px, wir
haben 44x78 px" ist als **relativer** Vergleich falsch. Gemessen über die
COCO-Exporte, mediane Boxhöhe geteilt durch Bildhöhe (gegen die Vertikal-Skalierung
des Exports invariant):

| Datensatz | Boxen | Anteil Bildhöhe | Faktor gegen uns |
|---|---|---|---|
| `roboflow-jvuqo/football-players-detection-3zvbc` | 8.578 | 4,92 % | 1,20 |
| `general-1zdku/football-player-detection-full` | 22.413 | 4,92 % | 1,20 |
| `puzzles-vision/football-3vfzp` | 7.181 | 4,92 % | 1,20 |
| `bballtracker-q5s29/ball-player-gk-scoreboard-ref` | 33.282 | 5,63 % | 1,37 |
| `esprit-po5qf/powerfoot` | 91.719 | 20,16 % | 4,93 |

Unser Referenzwert ist 78/1906 = 4,09 Prozent. Vier von fünf liegen bei Faktor
1,2 bis 1,4. Nach der Kachelung sind unsere Spieler im Modelleingang sogar
größer als deren. **Die Skala schließt Universe nicht aus, die Herkunft tut es.**

---

## 8. Was das Umfeld beigetragen hat, ohne dass es auf Universe liegt

**Der Kalibrierweg der Datensatz-Autoren.** Unser Referenzmaterial ist belegt
SoccerTrack v2 (`ATTRIBUTION.md` im Referenzverzeichnis, Spiel 117092,
CC BY 4.0). Deren `docs/calibration.md` nennt als Dateistruktur
`raw/<match_id>/<match_id>_panorama_1st_half.mp4`, also wörtlich unser
Dateinamensmuster, und deren Kette ist Fisheye-Entzerrung vor der Homographie.
Die Übertragung auf unsere Eingabe scheitert, der Hinweis auf die radiale
Verzeichnung trägt trotzdem. Siehe
`befunde-kalibrier-modellklasse-und-pass-decke-2026-07-29.md`.

**Die Landmarken-Topologie.** `roboflow/sports` (MIT) führt 32 Vertices, darunter
Mittelkreis-Schnittpunkte und Elfmeterpunkte. Achtung: deren `soccer.py` rechnet
mit `length: 12000` und `width: 7000`, also 120x70 m. Unser Platz ist 105x68.
Topologie übernehmen, Konstanten nie.

---

## 9. Nicht verfolgen

- **Universe-Gewichte generell.** Manueller Gewichts-Download ist zahlenden
  Plänen vorbehalten, und kein Universe-Gewicht trägt eine deklarierte
  Trainingsdaten-Herkunft. Der Manifest-Test bricht unabhängig vom Preisplan.
- **`roboflow/sports` ViewTransformer als Kalibrierung.** Inhalt ist
  `cv2.findHomography` ohne RANSAC. Eine einzelne globale Homographie liegt bei
  uns gemessen bei 2,8 m out-of-sample gegen 0,40 m des besten Modells.
- **RF-DETR als Ersatz für D-FINE-M.** Bei identischer Messmethodik steht
  D-FINE-M mit 55,0 COCO AP gegen RF-DETR-M mit 54,7, bei 19,2M gegen 33,7M
  Parametern.
- **PnLCalib, No-Bells-Just-Whistles, sn-gamestate.** GPL-2.0 bzw. GPL-3.0,
  außerhalb der Allowlist. Falle am Rande: eine Websuche zu PnLCalib meldet
  CC BY 4.0, das ist die Lizenz des Papiers und nicht die des Codes.
- **WASB-Soccer-Gewichte.** Trainingsdatensatz ISSIA-CNR ist ausdrücklich
  non-commercial.

---

## 10. Grenzen dieses Befunds

- Die Klassenlisten der Suchantwort sind gekürzt. Bei
  `ai-in-sports/football-field-tkgnq` waren `yard-numbers` und `ref` deshalb
  zunächst nicht sichtbar. Ein Kandidat gilt erst nach dem Export als geprüft.
- Die Domänen-Urteile stützen sich auf ein bis drei Stichprobenbilder je
  Datensatz, nicht auf eine Durchsicht.
- Die Bildzahlen und Lizenzen stammen aus der Roboflow-API. Die Lizenz ist eine
  Selbstauskunft des Hochladenden, wie Abschnitt 6 zeigt.
