# Beschaffungs-Notiz: Referenzvideo Goalgebra Vision (Epic 8)

Datum: 2026-07-16
Status: entschieden, Datei-Level-Verifikation bestanden (Go)
Zweck: Quelle des versionierten Referenzvideos für Gate B und das Auswahl-Gate vor Story 8.2 festhalten, inklusive verifizierter Fakten, Bezugsweg und Caveats.

## Entscheid

**SoccerTrack v2** (Atom Scott et al., arXiv 2508.01802) ist die Quelle des versionierten Referenzvideos. Es ist der einzige gefundene offene Datensatz, der Kamera-Anforderung (feste, erhöhte Panorama-Kamera, Vollfeld durchgehend sichtbar), Lizenz (CC BY 4.0 für die Daten, MIT für den Code) und beide Annotations-Bedarfe (Boxen/Tracks für das Auswahl-Gate 8.2, Pass-/Schuss-Events für 8.3B) auf demselben Material erfüllt. Zwei unabhängige Recherche-Sweeps (Web plus wissenschaftliche Paper, insgesamt 30 Agents, adversariale Lizenzprüfung gegen Primärquellen) haben keine gleichwertige Alternative gefunden.

Ausgeschlossen wurden insbesondere: DFL Bundesliga Data Shootout (Kaggle-Regeln Sec. 7A/7B untersagen jede Nutzung nach Wettbewerbsende und verlangen Löschung, offizieller Download abgeschaltet), SoccerNet (NDA, keine Weitergabe), ISSIA-CNR/SoccerDB/SportsMOT (Lizenz oder Kamera), alle Roboflow-/Tutorial-Demo-Clips (DFL-Provenienz plus schwenkende Kamera) sowie sämtliche auf HuggingFace und Kaggle gefundenen Re-Uploads dieser Quellen (lizenzgewaschen).

## Verifizierte Fakten (Datei-Ebene, Stand 2026-07-16)

Geprüft durch echten Download bzw. HTTP-Range-Inspektion, nicht nur über Webseiten:

- Drive-Mirror (offiziell auf Projektseite und GitHub-Repo verlinkt): 155 Dateien, 10 Spiele (IDs 117092, 117093, 118575, 118576, 118577, 118578, 128057, 128058, 132831, 132877), Struktur `bas/ gsr/ mot/ raw/ videos/`. Anonym erreichbar, Range-Requests funktionieren, kein Quota-Wall in der Testsession.
- Spiel 117092, BAS komplett geladen: 3.142 Events bei 25 fps, darunter PASS 1.348, DRIVE 1.191, SHOT 37, GOAL 4. Der Bedarf von mindestens zehn annotierten Minuten für 8.3B ist um Größenordnungen übererfüllt.
- Alignment: GSR `seq_length` 67.375 Frames ist exakt gleich der Framezahl des Videos derselben Halbzeit (moov-Atom geparst). Annotationen und Video liegen frame-genau auf demselben Material.
- Video: `117092_panorama_1st_half.mp4`, 6.687.957.167 Bytes, H.264, 3840x1906, exakt 25 fps, 44,9 min.
- GSR enthält pro Entität und Frame: `track_id`, Rolle, Trikotnummer, Team, `player_id`, `bbox_image` (Pixel) und `bbox_pitch` (Meter). GSR allein deckt damit Boxen, Tracks und Pitch-Koordinaten ab.

Gepinnte IDs für das Download-Skript:

- Ordner: `1N2Qx2qkFgRtpbHitl2Vh6sLVYGgqkWwn`
- `bas/117092`: `1DFaffsd-eRShBDLutoC8vMKCsPd-aGd8` (579 KB)
- `gsr/117092_1st.json`: `1wQtwcO6hsn7iMrd07r8-E3y2L19H8HCA` (~2,7 GB)
- `videos/117092_panorama_1st_half.mp4`: `1QMqmairWx_U8TCCPZ4ke56p_vkmLa1Ea` (~6,7 GB)

Der HuggingFace-Endpoint `atomscott/soccertrack-v2` liefert anonym HTTP 401 und ist nicht nutzbar. Nur der Drive-Mirror zählt, bei HF-Go-Live auf Revision-Pinning umstellen.

## Bezug und Versionierung (Auszug-Strategie)

**Umsetzungsstand 2026-07-16:** Beschaffung abgeschlossen. Volldaten liegen verifiziert unter `downloaded_files/soccertrack_v2/` (SHA256SUMS geschrieben), der Auszug ist gebaut: Fenster 20:00 bis 38:00 der 1. Halbzeit (Frames 30000 bis 56999, exakt 27.000 Frames verifiziert), mit 376 BAS-Events (152 PASS, 9 SHOT, 1 GOAL bei 28:16), 620.968 GSR-Annotationen und ATTRIBUTION.md unter `downloaded_files/soccertrack_v2/excerpt_20m00s_18min/`. Werkzeug: `scripts/referenzvideo.py` (download, excerpt, selftest).

Gemessene Auszug-Größen: Video 2,78 GB (CRF 18, 4K), GSR-Slice 554 MB roh bzw. **17 MB gzipped**, BAS-Slice unter 1 MB. Damit passt das Video nicht in kostenloses GitHub-LFS (1 GB). Offene Entscheidung für Story 8.x: Annotationen (gzipped) plus Skript plus Quell-Checksums versionieren und das Video reproduzierbar aus den gepinnten Quellen schneiden lassen, oder Video kleiner re-encoden (höheres CRF oder 2560px) bis es in LFS passt. Die Quell-SHA256 sind der stabile Anker, der Schnitt ist frame-genau parametrisiert.

Volldaten sind zu groß fürs Repo (~9,4 GB pro Halbzeit). Stattdessen:

1. Download-Skript mit gepinnten Drive-IDs für die Volldaten (gdown), SHA256 selbst berechnen und im Repo dokumentieren (der Datensatz publiziert keine Checksums).
2. Versionierter Auszug ins Repo (Git LFS): 15 bis 20 min Clip aus Spiel 117092, der ein Benchmark-Segment für 8.2 plus mindestens zehn Minuten Pass-/Schuss-Events für 8.3B enthält. Annotationen (GSR-Slice, BAS-Slice) auf den Frame-Bereich des Auszugs umindizieren.
3. `ATTRIBUTION.md` daneben: Titel, Autoren, Quelle, Lizenz CC BY 4.0, Änderungshinweis (Auszug, Umindizierung), Papierzitat arXiv 2508.01802. CC BY 4.0 erlaubt Kopie und Weitergabe mit Namensnennung ausdrücklich.
4. Kopie der Lizenz beilegen: `LICENSE-DATA` aus dem GitHub-Repo AtomScott/SoccerTrack-v2 mit einchecken, denn im Drive-Ordner selbst liegt keine Lizenzdatei.

## Caveats für die Story-Umsetzung

1. **`mot/` ist leer.** Der dokumentierte MOT-Ordner enthält im Mirror null Dateien. Kein Blocker: `bbox_image` plus `track_id` aus GSR decken das Detector-/Tracker-Benchmarking ab. `raw/<id>/tracker_box_data.xml` könnte Quellboxen enthalten, wurde nicht inspiziert.
2. **BAS-Format weicht von den Repo-Docs ab.** Top-Level ist `{match_id, fps, actions}` statt des dokumentierten Schemas, Labels in Großbuchstaben ("PASS" statt "Pass"), `position` läuft auf durchgehender Spieluhr (Halbzeit 2 startet bei 45:00), kein `visibility`-Feld. Zusätzlich: 1.007 Events mit `gameTime` 90 bis 135 min ohne Halbzeit-Präfix (Zuordnung unklar, filtern oder beim Maintainer klären) und 48 Halbzeit-1-Events mit Position nach 45:00. Loader gegen die echten Dateien bauen, nicht gegen die Doku.
3. **Kalibrierungs-Crop:** GSR referenziert 3840x1504, das Rohvideo ist 3840x1906. `raw/<id>/` liefert `camera_intrinsics.npz`, `homography.npy`, `mapx.npy`, `mapy.npy` und `padding_info.csv`. Nur Spiel 117093 hat fertige `calibrated_panorama`-Videos. Früh entscheiden: Rohvideo plus Maps oder 117093 mit kalibriertem Video als Referenzspiel.
4. **Gestitchtes Panorama statt Einzel-Pinhole:** Die Aufnahme stammt aus BePro-Rigs mit 2 bis 3 gestitchten Kameras. Die Feldkalibrierung in 8.3A muss auf Panorama-Homographie ausgelegt werden (stückweise Homographie oder direkte Panorama-Kalibrierung). Das ist eine dokumentierte Abweichung von der impliziten Einzel-Kamera-Annahme der Spec und gehört in den Story-Kontext von 8.3.
5. **Domänen-Hinweis:** Universitätsspiele (Japan), Tag- und Nachtbedingungen, keine Profi-Broadcast-Optik. Für Detector-Vortraining ist SoccerSynth-Detection (Apache-2.0, 54k synthetische Bilder) die lizenzsaubere Ergänzung.

## Sekundär- und Validierungsdaten (kein Referenzvideo)

- **Alfheim/Simula:** feste Kameras plus ZXY-Sensor-Ground-Truth (Spielerpositionen 20 Hz, Speed). Ideal zur unabhängigen Validierung von Homographie und physischen Metriken. Nur "non-commercial research", Re-Identifikation untersagt, keine Weitergabe: ausschließlich per Download-Skript (curl -k, TLS-Kette der Seite ist kaputt), nie committen.
- **SkillCorner opendata:** MIT (LICENSE verifiziert), 10 A-League-Spiele Tracking bei 10 Hz plus Events und Physis-Aggregate. Darf als einzige Validierungsquelle vendored werden. `is_detected`-Flag beachten (extrapolierte Positionen filtern).
- **StatsBomb open-data:** nur nicht-kommerziell mit Attribution, Weitergabe untersagt. Zur Laufzeit laden, nie vendoren. Gut als Plausibilitäts-Referenz für Pass-/Schuss-Verteilungen.

## Fallbacks (falls SoccerTrack v2 wider Erwarten ausfällt)

1. YouTube-CC-BY-Veo-Aufnahmen club-eigener Kanäle (AFC Yorkies, FootballInItaly, verifiziert CC BY): lizenzsauber, aber Veo-Virtual-Camera schwenkt und null Annotationen, hieße Selbst-Annotation von grob 15 bis 25 h.
2. Koreanische Turnier-Panoramen ("AI Sports TV", echtes 3840x800-Fest-Panorama, 100+ min): CC-Flag auf YouTube widerspricht dem Rechtevorbehalt in der Beschreibung, nur mit schriftlicher Erlaubnis (aisportstv@ystcorp.co.kr) nutzbar.

## Modell-Lizenzen für das Auswahl-Gate (Story 8.2)

| Baustein | Lizenz | Einordnung |
|---|---|---|
| Ultralytics YOLOv8/v11/v12 | AGPL-3.0 | zulässig nur mit Dokumentation, Projekt-Repo ist ohnehin öffentlich, aber Abhängigkeit bewusst ausweisen |
| RF-DETR, RT-DETR, YOLOX, RTMDet, D-FINE | Apache-2.0 | lizenzseitig unkritische Detector-Kandidaten |
| ByteTrack, OC-SORT | MIT | unkritisch |
| BoT-SORT via boxmot | AGPL-3.0 | wie Ultralytics ausweisen |
| Roboflow supervision | MIT | unkritisch |
| SportsLabKit / SoccerTrack-v2-Toolkit | GPL-3.0 bzw. MIT mit ultralytics-Dependency | Loader selbst schreiben statt importieren, die CC-BY-4.0-Daten erzwingen keine Code-Lizenz |

Mindestens ein Apache-2.0-Kandidat (z. B. RT-DETR oder YOLOX) soll im Zwei-Kandidaten-Vergleich des Auswahl-Gates antreten, damit der gewählte Stack nicht zwangsläufig AGPL zieht.

## Evidenz

- https://atomscott.github.io/SoccerTrack-v2/ (Datensatz, Lizenzangabe, Mirror-Link)
- https://raw.githubusercontent.com/AtomScott/SoccerTrack-v2/main/LICENSE-DATA (CC BY 4.0)
- https://arxiv.org/abs/2508.01802 (Paper)
- https://drive.google.com/drive/folders/1N2Qx2qkFgRtpbHitl2Vh6sLVYGgqkWwn (Mirror, verifiziert 2026-07-16)
- Kaggle-DFL-Regeln Sec. 7A/7B via Wayback-Snapshot 2022-08-08 (Ausschluss-Begründung)
- Recherche-Detailergebnisse: Workflow-Läufe vom 2026-07-16 (30 Agents, adversariale Lizenz-Verifikation)
