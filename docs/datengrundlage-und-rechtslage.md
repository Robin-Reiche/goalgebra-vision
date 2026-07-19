# Videoanalyse von Fußballspielen: Datengrundlage, Rechtslage und Technik

Rechercheergebnis für das WBS-Abschlussprojekt und den geplanten kommerziellen Ausbau.
Stand: Juli 2026. Alle Lizenz- und Rechtsangaben wurden adversarial gegengeprüft.

> Hinweis: Dies ist keine Rechtsberatung. Vor dem kommerziellen Launch gehört ein Fachanwalt für IP und Datenschutz einmal über das Konzept. Die juristische Lage zum KI-Training ist in Teilen ungeklärt und länderabhängig.

---

## 1. Kontext und Zielsetzung

**Ziel:** Fußballspiele per Videoanalyse statistisch auswerten (gelaufene Kilometer, Pässe, Zweikämpfe, Schüsse aufs Tor und so weiter).

**Referenz-Repos:** [Shrimpstanot/Football_analysis](https://github.com/Shrimpstanot/Football_analysis) und [JanSkn/football-computer-vision](https://github.com/JanSkn/football-computer-vision). Beide sind Varianten derselben bekannten Tutorial-Pipeline:

- YOLOv5 Objekterkennung für Spieler, Torwart, Schiedsrichter und Ball
- KMeans-Clustering auf Trikotfarbe für die Team-Zuordnung
- Optical Flow für die Schätzung der Kamerabewegung
- Perspektivische Transformation (Homographie) aufs 2D-Feld

Beide liefern ein fertig trainiertes Modell plus Demo-Video als Google-Drive-Link, ohne dokumentierte Datenquelle. Zum reinen Ausprobieren braucht man also zunächst keine eigenen Daten.

**Zwei Geltungsbereiche, die im ganzen Dokument getrennt bleiben:**

1. **WBS-Abschlussprojekt (nicht-kommerziell, akademisch):** Nahezu alles ist erlaubt. Nicht-kommerzielle Forschung und Ausbildung sind über alle relevanten Datensätze gedeckt. Nur die Quellen sauber dokumentieren.
2. **Kommerzieller Ausbau (Bezahltool für Scouts):** Hier greifen Lizenz-, Urheber- und Datenschutzgrenzen. Der ganze Abschnitt 4 und die Abschnitte 8 und 9 gelten nur hierfür.

**Zielszenario des kommerziellen Produkts:** Scouts der 4. bis 6. Liga (Regionalliga, Oberliga, Verbandsliga) oder Vereine stellen eine feste Kamera erhöht am Mittelkreis auf, filmen 90 Minuten Vollfeld aus starrem Winkel, laden die Datei hoch, das Programm liefert die Statistik. Also **Single-Broadcast-Kamera-KI mit fester Weitwinkelperspektive**, nicht TV-Broadcast.

---

## 2. Was die Modelle brauchen

| Schritt | Modell/Methode | Benötigte Trainingsdaten |
|---|---|---|
| Detektion | YOLO (bzw. Alternative) | Bilder mit Bounding-Boxes: Ball, Torwart, Spieler, Schiedsrichter |
| Team-Zuordnung | KMeans auf Trikotfarbe | keine gelabelten Daten nötig (unsupervised) |
| Kamerabewegung | Optical Flow | keine (klassisch, kein Training) |
| Feld-Transformation | Pitch-Keypoints plus Homographie | Bilder mit Feld-Keypoints, ODER bei fester Kamera einmalige Kalibrierung |
| Events (Pass, Zweikampf, Schuss) | Ballbesitz-Logik plus optional Action-Spotting | für Heuristik keine, für Modell eigene gelabelte Events |

Physische Werte (Distanz, Tempo) sind gut automatisierbar. Die Event-Erkennung aus einer einzigen Kamera ist der schwere, fehleranfällige Teil. Die Profis kombinieren CV hier mit menschlicher Nachkontrolle.

---

## 3. Freie Datensätze für Training und Test

### 3.1 Broadcast-Domäne (gezoomt, geschwenkt, geschnitten)

Passt zur Tutorial-Pipeline, aber NICHT zur festen Amateur-Weitwinkelkamera. Für das kommerzielle Zielszenario nur als generisches Vortraining brauchbar.

| Datensatz | Umfang | Inhalt | Lizenz | Kommerziell |
|---|---|---|---|---|
| Roboflow **football-players-detection-3zvbc** (Tutorial-Dataset) | ~600 Bilder | 4 Klassen (ball, goalkeeper, player, referee) | CC BY 4.0 | Annotationen ja, Frames grau (DFL-Broadcast) |
| Roboflow **soccer-tracking-1fcpe** | 927 Bilder | 4 Klassen | CC BY 4.0 | wie oben |
| Roboflow **football-ball-detection-rejhg** | ~1.237 Bilder | nur Ball | CC BY 4.0 | wie oben |
| **keremberke/football-object-detection** (HuggingFace) | 1.232 Bilder | player, ball | CC BY 4.0 | wie oben |
| **DFL Bundesliga Data Shootout** (Kaggle) | ~12 lange Videos plus Clips | echtes Broadcast-Video plus Event-Labels | Kaggle-Wettbewerbsregeln (Sec. 7A/7B) | **Nein** (jede Nutzung nach Wettbewerbsende untersagt, Download abgeschaltet, siehe Update unten) |
| **SoccerNet** (500+50 Spiele) | ~764 h plus Tracking, Kalibrierung, Re-ID, Jersey | Broadcast plus reiche Labels | NDA, research-only | **Nein** |
| **SportsMOT** | 240 Clips, 1,6 Mio. Boxen | Player-Tracking, 3 Sportarten | CC BY-NC 4.0 | **Nein** |

Achtung Provenienz: Die CC-BY-4.0-Roboflow-Sets decken nur die Annotationen. Die Frames stammen meist aus DFL-Bundesliga-Broadcast, das konnte der Uploader nicht mitlizenzieren. Für nicht-kommerziell egal, kommerziell ein Reststrisiko.

### 3.2 Pitch-Keypoints (Feld-Transformation)

| Datensatz | Umfang | Lizenz | Kommerziell |
|---|---|---|---|
| Roboflow **football-field-detection-f07vi** | 317 Bilder, 32 Keypoints | CC BY 4.0 | ja (Frames grau) |
| Roboflow **soccer_pitch_calibration** (ProjectKICK) | 2.410 Bilder | CC BY 4.0 | ja (Frames grau) |
| **SoccerNet Calibration** | ~22.000 Bilder plus Kameraparameter | research-only (kein Repo-License, NDA) | **Nein** |
| WorldCup 2014, TS-WorldCup | 395 bzw. 3.812 Bilder | research (kein explizites License) | **Nein** |

Bei fester Kamera brauchst du das kaum: Homographie einmal pro Platz manuell kalibrieren (Feldlinien anklicken) ist robuster als ein Keypoint-Modell.

---

## 4. Lizenzrecht für die KOMMERZIELLE Nutzung

### 4.1 Der zentrale Denkfehler

Die Annahme "die Trainingsdaten bleiben privat, also ist es sicher" trifft die falsche Stelle. Es gibt zwei getrennte Ebenen:

1. **Vertragsrecht (der eigentliche Haken):** Mit dem Akzeptieren der Kaggle-Regeln, der SoccerNet-NDA oder der CC-NC-Bedingungen hast du dich zu nicht-kommerzieller Nutzung verpflichtet. Ein kommerzielles Modell darauf zu trainieren ist Vertragsbruch, unabhängig davon, ob die Daten geheim bleiben oder im Modell "stecken".
2. **Urheberrecht:** Ob Training auf geschützten Frames kommerziell überhaupt erlaubt ist, ist ungeklärt. In der EU/DE (§44b UrhG, Art. 4 DSM) ist kommerzielles Text-and-Data-Mining nur bei rechtmäßigem Zugang und ohne Opt-out des Rechteinhabers erlaubt. Eine Nur-Forschungs-Lizenz verschafft keinen rechtmäßigen Zugang für den kommerziellen Zweck. Das Argument "das Modell enthält die Daten ja nicht" ist strittig, nicht der sichere Hafen. Das US Copyright Office (Mai 2025) hält Modellgewichte für potenziell datenhaltig und kommerzielle Nutzung seltener für Fair Use.

### 4.2 Datensatz-Verdikt für kommerziell

| Datensatz | Kommerziell | Grund |
|---|---|---|
| DFL Bundesliga Data Shootout | **Nein** | Wettbewerbsregeln untersagen jede Nutzung nach Wettbewerbsende und verlangen Löschung aller Kopien (Sec. 7A), vertraglich bindend |
| SoccerNet | **Nein** | NDA nicht-kommerziell, FAQ: "sammle eigene Videos für ein Business" |
| SportsMOT | **Nein** | CC BY-NC |
| Roboflow CC-BY-4.0-Sets | **Grau** | Annotationen frei, Broadcast-Frames mit Restrisiko |
| **SoccerTrack v2** | **Ja** | CC BY 4.0, selbst gefilmt mit Einwilligung |
| **SoccerSynth-Detection** | **Ja** | Apache-2.0, synthetisch |

Wichtig: Die fertig trainierten Gewichte der beiden Tutorial-Repos sind auf DFL-Daten trainiert, also für den Verkauf tabu. Kommerziell muss auf sauberen Daten neu trainiert werden.

### 4.3 Präzedenzfälle

- **Thomson Reuters v. Ross Intelligence** (D. Del., Feb 2025): kommerzielle KI auf Daten trainiert, die der Eigentümer nicht lizenzieren wollte, kein Fair Use, Produkt praktisch dicht. Direkt übertragbar, war ein nicht-generatives Modell wie deins.
- **Bartz v. Anthropic** (Alsup, Juni 2025): Training auf raubkopierten Werken ist kein Fair Use für die Beschaffung.
- **Kadrey v. Meta** (Chhabria, Juni 2025): Fair Use gewonnen, aber ausdrücklich faktenabhängig und knapp.

### 4.4 Wie ein Verstoß auffliegt (ehrlich)

Der forensische Weg (Membership-Inference aus dem Modell) ist schwach. Ein Paper heißt wörtlich "Membership Inference Attacks Cannot Prove that a Model Was Trained On Your Data". Die reale Haftung braucht aber keine Forensik:

- **Due Diligence:** Investoren und Käufer prüfen die Herkunft der Trainingsdaten als Standard-Posten. Offenlegen killt den Deal, Verschweigen in Zusicherungen ist Betrug.
- **Menschen:** Entwickler, Mitgründer, Konkurrenten, Whistleblower. Kleiner Markt, wehrhafte Rechteinhaber (DFL).
- **Vertragsbruch:** braucht keinen Urheberrechtsnachweis, der einfache Sieg des Rechteinhabers.

Das Downside ist unbegrenzt und schlägt genau bei Finanzierungsrunde oder Exit zu. Deshalb der saubere Weg (Abschnitt 7 und 8).

---

## 5. YOLO-Alternativen: der lizenzsaubere Stack

YOLO (Ultralytics YOLOv5/v8/v11) steht unter **AGPL-3.0**. Für eine Bezahl-SaaS heißt das: kompletten Quellcode offenlegen (AGPL greift auch bei reinem Cloud-Betrieb) ODER Ultralytics Enterprise License kaufen. Das ist der schärfste, konkreteste Blocker, dringender als die Datenfrage.

Vollständig kommerziell nutzbarer Ersatz (nur Namensnennung, kein Offenlegen):

| Baustein | Empfehlung | Lizenz |
|---|---|---|
| Detektor | **RF-DETR** (Nano bis Large) | Apache-2.0 |
| Detektor-Alternativen | YOLOX, RTMDet, D-FINE, RT-DETR (Baidu-Original) | Apache-2.0 |
| Pose (Skelett) | RTMPose, ViTPose | Apache-2.0 |
| Tracking | **ByteTrack**, BoT-SORT, OC-SORT | MIT |
| Referenz-Pipeline | **roboflow/sports** | MIT |

Fallen: **YOLO-NAS** Code Apache, aber Gewichte nicht-kommerziell. **YOLOv7 und Original-DeepSORT** GPL-3.0 (bei reinem Server-SaaS ok, beim Ausliefern eines Binarys problematisch). Einfach den Apache/MIT-Weg nehmen.

**Wie die Kennzahlen entstehen:**
- Distanz und Tempo: Tracking plus Homographie, Fußpunkt jedes Spielers ins 105x68m-Feld projizieren, Weg pro Zeit (m/s mal 3,6 = km/h), glätten.
- Pässe, Zweikämpfe, Schüsse: Ballbesitz per nächstem Spieler in Metrik-Koordinaten, Team per Trikotfarb-Clustering, dann Heuristik oder ein auf eigenen Daten trainiertes Action-Spotting-Modell.

---

## 6. Wie Profivereine arbeiten

Vereine trainieren so gut wie nie eigene Detektoren, sie kaufen Daten. Zwei Architekturen:

**A) Kalibrierte Multi-Kamera-Rigs im Stadion** (TRACAB, jetzt EA / Genius Sports mit Second Spectrum / Sportec für die Bundesliga): 12 bis 30 synchronisierte Kameras, 3D-Triangulation, Skelett-Pose, ~7cm genau, offizielle Ligadaten plus VAR/Abseits. Braucht Stadion-Hardware plus Ligavertrag.

**B) Single-Broadcast-Kamera-KI** (SkillCorner, Opta Vision, PFF FC, Hudl/StatsBomb, Sportlogiq, Track160, Metrica): ein TV-Feed, Detektion plus Homographie plus Tracking plus Off-Screen-Schätzung. Billig, skaliert auf 100+ Wettbewerbe. Das, was die meisten Klubs fürs Scouting kaufen.

Dein Projekt ist Architektur B. Realitätscheck: Die Profis kombinieren CV mit massiver menschlicher Event-Kontrolle (Opta, Hudl, PFF). Physische Werte automatisch gut, Event-Erkennung der schwere Teil.

---

## 7. Der konkrete Fall: feste Amateur-Weitwinkelkamera

### 7.1 Reicht das freie Trainingsmaterial?

Deine feste, erhöhte Vollfeldkamera ist eine andere Domäne als Broadcast (Spieler klein, kein Zoom/Schnitt). Broadcast-Modelle übertragen sich schlecht. Für genau diese Domäne:

| Datensatz | Passung | Lizenz | Nutzen |
|---|---|---|---|
| **SoccerTrack v2** | stark (feste Panorama-Vollfeldkamera, Amateur, 10 Spiele ~900 min) | CC BY 4.0 | bester echter Match, aber Hauptlabels sind Pitch-Koordinaten/IDs, volle Boxes nur Teil-Subset, JP-Uni-Domänenlücke |
| **SoccerSynth-Detection** | teilweise (synthetisch, Einzel-Vollbild) | Apache-2.0 | 54k Bilder mit YOLO-Boxen, gut zum Vortrainieren |
| **Google Research Football** | DIY (eigene feste Winkel rendern) | Apache-2.0 | kostenlose Boxen, stilisiert, Sim-to-Real-Aufwand |
| Football-Tactical-Camera (Roboflow) | richtige Perspektive, ~124 Bilder | MIT (unbestätigt) | nur Eval/Seed |

Nicht brauchbar: Alfheim (perfekte Geometrie, aber keine Boxen plus nicht-kommerziell), ISSIA (Halbfeld, research-only), SoccerTrack v1 und TeamTrack (Fisheye/Drohne, Lizenz unklar oder Share-Alike).

**Fazit:** Freie Daten allein reichen nicht für ein Produktionsmodell in dieser Nische, aber zum Bootstrappen. Rezept: SoccerSynth vortrainieren, auf SoccerTrack v2 feinjustieren, dann **eigenes annotiertes Amateur-Material** draufsetzen. Nur ein paar hundert bis wenige tausend Frames nötig, nicht zehntausende.

### 7.2 Technischer Vorteil der festen Kamera

Weil die Kamera fest steht, wird die Homographie **einmal pro Platz** kalibriert, nicht pro Frame. Damit fällt der fragilste Teil der Pipeline weg. Schwerer Teil bleibt: Erkennung sehr kleiner Spieler und Tracking durch Verdeckungen.

---

## 8. Deutsche Rechtslage bei selbst gefilmtem Amateurmaterial

Hier dreht sich die Lage gegenüber dem Broadcast-Fall zum Positiven. Aber nur auf der IP-Ebene.

### 8.1 Urheberrecht: saubere Kette (gute Nachricht)

- Wer die Aufnahme organisiert und verantwortet (Scout oder Verein), ist **Filmhersteller nach §95 i.V.m. §94 UrhG** (Laufbildschutz), hält ein übertragbares, 50 Jahre laufendes Leistungsschutzrecht und kann es der SaaS einräumen (§31 UrhG).
- **Kein konkurrierendes Sender- oder Veranstalterrecht** auf Amateurebene. BGH **Hartplatzhelden** (I ZR 60/09): Spieler haben kein Leistungsschutzrecht an ihrer Leistung, ein Veranstalterrecht existiert im deutschen Recht nicht. Der Profi-Broadcast-Blocker fällt weg.
- Kontrolle läuft über das **Hausrecht** des Heimvereins (§§858 ff., 903, 1004 BGB): Heimspiel-Filmerlaubnis kann er erteilen, am fremden Platz nicht. DFB und Landesverbände können über abgeleitete Rechte Regelungen treffen.

Der Plan "Nutzer räumt Trainingsrechte per Vertrag ein" funktioniert damit für die IP-Ebene.

### 8.2 Bildrecht und DSGVO: der reale Engpass

Der Verein kann nur eigene Rechte lizenzieren. Nicht ihm gehören:

- **Recht am eigenen Bild (§§22, 23 KUG)** jedes Spielers. Bloße Teilnahme ist keine Einwilligung.
- **DSGVO-Rechte** der abgebildeten Spieler. Die DSGVO gilt voll, Haushaltsausnahme und Medienprivileg greifen bei Scouting nicht (so das DFB-Positionspapier).

Rechtsgrundlagen:
- Vereinsinterne Analyse: berechtigtes Interesse (Art. 6 Abs. 1 lit. f) mit Widerspruchsrecht (Art. 21) und kurzer Speicherdauer.
- **Kommerzielles Modelltraining durch die SaaS ist ein neuer Zweck (Art. 6 Abs. 4 DSGVO).** Das berechtigte Interesse des Vereins trägt es NICHT. Nötig ist eine eigene Grundlage: zweckbezogene Einwilligung oder echte Anonymisierung vor dem Training. "Anonym" funktioniert schwer, weil Trikotnummer plus Kader plus Gang re-identifizieren.
- Sobald die SaaS für eigene Modelle trainiert, ist sie **eigener Verantwortlicher (Art. 4 Nr. 7 / Art. 26)**, nicht mehr nur Auftragsverarbeiter. Ein AV-Vertrag (Art. 28) reicht dann nicht.
- **Informationspflichten** gegenüber den Spielern (Art. 13/14 DSGVO), bei reiner Beobachtung genügt gut sichtbarer Aushang (Art. 11).

### 8.3 Jugendspieler: hartes Limit

DFB-Positionspapier staffelt nach Alter. Unter 14 grundsätzlich kein Videoeinsatz, und **Sichtungsmaßnahmen durch private Scouts sind bei 10- bis 14-Jährigen ausdrücklich ausgeschlossen.** Eigene Einwilligung erst ab 16 (Art. 8 DSGVO, Deutschland behält 16), darunter Elterneinwilligung. Für den Start Jugendmaterial am besten ganz raushalten.

---

## 9. Marktumfeld

Die Schleife "billige feste Weitwinkelkamera, Cloud-Analyse jedes Uploads, Modell wird auf eigenem Nutzermaterial besser" ist der erprobte Industriestandard.

- **Veo** ist der Referenzfall: feste erhöhte Tripod-Kamera, von zehntausenden auf über 4 Mio. aufgezeichnete Spiele, CEO wörtlich "the more matches our AI processes, the better our algorithms become".
- Ebenso Pixellot (5 Mio.+ Spiele), Trace, Spiideo, Once Sport.

Zwei Konsequenzen:
1. Deine Strategie ist bestätigt. Konsentiertes Amateurmaterial ist genau das, worauf die Großen trainiert haben.
2. Die Schleife ist ein Burggraben. Millionen Spiele holst du nicht auf. Der deutsche Markt ist besetzt: **zone14** (Österreich, feste 180-Grad-Doppelkamera) und **Staige / Soccerwatch** (Essen, feste Panoramakamera, streaming-lastig). Ein Newcomer braucht eine Nische. Mögliche Kante: tiefe Scouting-Statistik speziell für 4. bis 6. Liga, nicht Streaming und Highlights.

---

## 10. Empfehlung und nächste Schritte

**Für die WBS-Abgabe (jetzt), berichtigt per Update 2026-07-16:** Die ursprüngliche Empfehlung "DFL-Clip zum Testen" ist überholt. Die Kaggle-Regeln (Sec. 7A/7B, per Wayback-Snapshot verifiziert) untersagen jede Nutzung nach Wettbewerbsende inklusive Publikationen und verlangen die Löschung aller Kopien, der offizielle Download ist abgeschaltet. DFL fällt damit auch nicht-kommerziell aus, erst recht für ein versioniertes Referenzvideo im öffentlichen Repo. SoccerNet bleibt NDA-gebunden (keine Weitergabe, nie ins Repo). Referenzvideo der Wahl ist **SoccerTrack v2** (CC BY 4.0, feste Panorama-Vollfeldkamera, Track- und Event-Annotationen auf demselben Material), Details und verifizierter Bezugsweg in `studie/implementation-artifacts/beschaffung-referenzvideo-goalgebra-vision.md`.

**Für den kommerziellen Ausbau (in dieser Reihenfolge):**
1. Stack: RF-DETR plus ByteTrack (Apache/MIT) statt YOLO/AGPL. Homographie einmal pro Platz kalibrieren.
2. Trainingsdaten: SoccerSynth (Apache) vortrainieren, SoccerTrack v2 (CC BY 4.0) feinjustieren, eigenes annotiertes Tribünenmaterial draufsetzen.
3. Recht IP: Vertrag mit Verein oder Scout als Filmhersteller (§95 UrhG).
4. Recht DSGVO: zweckbezogene Einwilligung plus DPIA (Datenschutz-Folgenabschätzung), SaaS als eigener Verantwortlicher. Jugendmaterial vorerst raushalten.
5. Vor Launch: Fachanwalt für IP und Datenschutz.

---

## 11. Quellen

**Technik und Modelle**
- Ultralytics License (AGPL-3.0 / Enterprise): https://www.ultralytics.com/license
- RF-DETR (Apache-2.0): https://github.com/roboflow/rf-detr/blob/develop/LICENSE
- roboflow/sports (MIT): https://github.com/roboflow/sports
- ByteTrack (MIT): https://github.com/FoundationVision/ByteTrack/blob/main/LICENSE
- Kamera-Kalibrierung Sport-CV: https://blog.roboflow.com/camera-calibration-sports-computer-vision/

**Datensätze**
- SoccerTrack v2 (CC BY 4.0): https://atomscott.github.io/SoccerTrack-v2/
- SoccerSynth-Detection (Apache-2.0): https://arxiv.org/abs/2501.09281
- Google Research Football (Apache-2.0): https://github.com/google-research/football
- Roboflow football-players-detection: https://universe.roboflow.com/roboflow-jvuqo/football-players-detection-3zvbc
- SoccerNet FAQ (research-only, NDA): https://www.soccer-net.org/faq
- DFL Bundesliga Data Shootout: https://www.kaggle.com/competitions/dfl-bundesliga-data-shootout/rules

**Recht**
- §95 UrhG Laufbilder: https://dejure.org/gesetze/UrhG/95.html
- BGH Hartplatzhelden I ZR 60/09: https://www.lto.de/recht/hintergruende/h/online-nutzung-privater-aufnahmen-von-sportveranstaltungen-hartplatzhelden-siegen-vor-dem-bgh
- DFB-Positionspapier Videoaufnahmen: https://www.dfb.de/fileadmin/_dfbdam/225336-200410_DFB_Positionspapier_Videoaufnahmen_final.pdf
- FVM Bewegtbildaufnahmen im Amateurfußball: https://www.fvm.de/recht/bewegtbildaufnahmen-im-amateurfussball-hinweise-fuer-vereine/
- Zweckänderung Art. 6 Abs. 4 DSGVO und KI-Training (Fieldfisher): https://www.fieldfisher.com/de-de/insights/generative-ki-und-die-zweckaenderung-art-6-abs-4-dsgvo
- §44b UrhG Text und Data Mining: https://dejure.org/gesetze/UrhG/44b.html
- EDPB Opinion 28/2024 (KI-Modelle): https://www.edpb.europa.eu/system/files/2024-12/edpb_opinion_202428_ai-models_en.pdf
- Thomson Reuters v. Ross (kein Fair Use): https://www.jenner.com/en/news-insights/client-alerts/court-decides-that-use-of-copyrighted-works-in-ai-training-is-not-fair-use-thomson-reuters-enterprise-centre-gmbh-v-ross-intelligence-inc

**Markt**
- Veo: https://www.veo.com/about-us
- zone14 (DACH): https://zone14.ai/en/
- Stats Perform Opta Vision: https://www.statsperform.com/opta-vision/
