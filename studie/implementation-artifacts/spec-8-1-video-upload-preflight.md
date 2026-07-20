---
baseline_commit: 6f71b3648ca6995f648b8a74e74ddb8fdbe0ad93
---

# Story 8.1: Video-Upload mit Aufnahme-Anforderungen und Pre-Flight-Eignungs-Check

Status: done

Epic: 8 — Goalgebra Vision (verpflichtender Praktikumsstrang, Gate B)
Story-Key: `8-1-video-upload-mit-aufnahme-anforderungen-und-pre-flight-eignungs-check`
Vorgänger im Sprint: Epic 10 abgeschlossen (10-4). Epic 8 ist die erste Story nach der Vision-first-Kurskorrektur vom 2026-07-19.

## Story

Als Scout
möchte ich ein Spielvideo mit klar dokumentierten Aufnahme-Anforderungen hochladen und vor der teuren Voll-Analyse einen schnellen Eignungs-Check erhalten,
damit ich keine Rechenzeit auf ungeeignetes Material verschwende und ungeeignete Aufnahmen sofort verständlich erklärt bekomme statt still zu scheitern.

## Kontext in einem Absatz

Das ist die erste Story des Vision-Moduls. Sie legt das komplette Fundament, auf dem 8.2 bis 8.5 aufsetzen: die Analyse-Entität im Nutzer-Store, das Verzeichnis-Layout unter `data/cv/<analyse-id>/`, die eigene Lock-Domäne `.vision.lock`, den ersten CV-Job-Typ und die erste Datei-Upload-Strecke der App überhaupt. Alles davon existiert heute nicht. Die Job-Infrastruktur (Story 1.7) dagegen existiert vollständig und wird wiederverwendet, nicht neu gebaut.

---

## Acceptance Criteria

Wörtlich aus `studie/planning-artifacts/epics.md` Zeilen 2124-2159 (Story-Überschrift ab 2116). AC-Nummern sind hier vergeben, im Epic stehen sie als Given/When/Then-Blöcke in derselben Reihenfolge.

**AC-1 — Erst-Lauf-Leerzustand mit Anforderungen und Grenzen**
Given der Video-Analyse-Bereich enthält noch keine Analysen
When der Scout den Bereich öffnet
Then erscheint der Erst-Lauf-Leerzustand mit primärer Upload-Aktion, den dokumentierten Aufnahme-Anforderungen (erhöhte, feste Kamera an der Mittellinie, Weitwinkel, Vollfeld) und den Grenzen für Format, Größe und Länge (FR-40, UX-DR14)
And die Grenzwerte kommen aus `configs/domain.yaml` und erscheinen als `meta.parameters` in der API, kein Hardcoding (AR-13)

**AC-2 — Grenzverletzung blockiert vor jedem Job-Start**
Given eine Videodatei verletzt eine der dokumentierten Grenzen (Format, Größe oder Länge)
When der Scout den Upload startet
Then blockiert die API den Upload vor jedem Job-Start mit einer verständlichen deutschen Meldung, die die verletzte Grenze und den gemessenen Wert der Datei nennt (FR-40)
And der Fehler kommt als RFC-9457 problem+json (AR-17)
And es entsteht weder ein Analyse-Eintrag noch ein Job, kein stiller Fehllauf

**AC-3 — Erfolgreicher Upload legt Zeile, Layout und Preflight-Job an**
Given eine Videodatei innerhalb aller Grenzen
When der Upload abgeschlossen ist
Then legt die API zuerst die Analyse-Metadaten-Zeile im Nutzer-Store an und speichert das Video unter `data/cv/<analyse-id>/input/`; weitere Artefakte folgen der Struktur `preflight/`, `tracks/`, `calibration/`, `metrics/`, `quality/`, `replay/` plus `manifest.json` (AR-7, AR-22)
And startet danach den Pre-Flight-Eignungs-Check als eigenen detachten Job mit atomar geschriebener `status.json` (Zustands-Enum, Phase, Fortschritt, PID, Heartbeat) und Klartext-Log (AR-10)
And der Check misst definierte Eignungs-Kriterien modellfrei über klassische Bildverarbeitung (Mindestanzahl detektierter Feldlinien in N Stichproben-Frames und eine erfolgreiche Probe-Homographie), ohne Abhängigkeit zur Detektionsmodell-Wahl aus Story 8.2, die Schwellen und die Frame-Anzahl liegen in `configs/domain.yaml` und erscheinen als `meta.parameters` (FR-40, AR-13)
And der Voll-Lauf startet nicht automatisch

**AC-4 — Unterschrittene Schwelle: Warnung mit Fortfahren-Option**
Given der Pre-Flight-Check unterschreitet mindestens eine Eignungs-Schwelle aus `configs/domain.yaml` (z. B. zu wenige detektierte Feldlinien für die Kalibrierung)
When das Check-Ergebnis in der App ankommt
Then zeigt die App eine Warnung, die die unterschrittene Schwelle und den gemessenen Wert auf Deutsch nennt, mit einer expliziten Fortfahren-Option (FR-40)
And die Bestätigung wird als Zustand der Analyse im Nutzer-Store persistiert und kein Job startet automatisch, das Gate-Verhalten des Voll-Laufs prüft Story 8.2 über ihr Given (AR-10)

**AC-5 — Bestandener Check zeigt Befund plus Start-Aktion**
Given der Pre-Flight-Check bestätigt die Eignung
When das Ergebnis vorliegt
Then zeigt die App den Eignungs-Befund und die Aktion zum Start des Voll-Laufs, ohne den Lauf automatisch zu beginnen (AR-10)

**AC-6 — Analyse-Liste mit ehrlichem Status und Neustart**
Given mindestens eine hochgeladene Analyse existiert
When der Scout die Analyse-Liste öffnet
Then zeigt jede Zeile einen ehrlichen Status (Eignungs-Check läuft, wartet auf Bestätigung, fehlgeschlagen mit Klartext-Grund) (UX-DR20)
And ein fehlgeschlagener Eignungs-Check ist neu startbar (UX-DR20)

**AC-7 — Löschen: Job abbrechen, Zeile zuerst, Dateien danach**
Given eine vorhandene Analyse in beliebigem Status
When der Scout sie löscht
Then bricht die API einen laufenden Job der Analyse kooperativ ab, löscht zuerst die Nutzer-Store-Zeile und danach die Dateien unter `data/cv/<analyse-id>/` (AR-7, AR-10)
And die Analyse verschwindet aus der Liste, ohne dass verwaiste Metadaten zurückbleiben

---

## Entscheidungen, die diese Story trifft

Diese Punkte sind **entschieden, nicht offen**. Der Dev-Agent setzt sie so um und diskutiert sie nicht neu.

### E-1: Vision liest `configs/domain.yaml` zur Laufzeit, nicht über `meta.parameters` des Snapshots

**Das ist eine bewusste, begründete Abweichung von AD-9.** AD-9 sagt: *"Zur Laufzeit gilt für alle Rechnungen und Kennzeichnungen ausschließlich `meta.parameters` des aktiven Snapshots, die Live-Config liest nur die Pipeline beim Build."*

Für Vision geht das nicht:
- AD-13 verbietet Vision, in den Forecast-Snapshot zu schreiben (*"Vision schreibt nie in den Forecast-Snapshot"*), und AR-22 verbietet Cross-Reads über Modulgrenzen.
- Epic 8 wird **vor** Epic 5 gebaut. Ein Nutzer kann Vision ohne aktiven Snapshot benutzen. Läge das Upload-Limit im Snapshot, hätte der Upload-Endpoint dann gar keine Grenzen — ein Sicherheitsloch an einer Trust-Boundary.
- AC-1 formuliert es wörtlich so: *"Die Grenzwerte kommen aus `configs/domain.yaml` und erscheinen als `meta.parameters` in der API"*. Der Weg über den Snapshot steht dort nicht.
- Präzedenzfall existiert bereits: `core.jobs.load_jobs_config()` (`core/src/squadvector_core/jobs.py:386`) liest die `jobs:`-Sektion zur Laufzeit direkt aus `configs/domain.yaml`.

**Umsetzung:** ein Loader `load_vision_config()` in `core/src/squadvector_core/vision.py`, analog gebaut zu `load_jobs_config()`, inklusive Validierung mit deutscher Fehlermeldung. Die API cached ihn per mtime, exakt wie `_jobs_config()` (`api/src/squadvector_api/main.py:2870`). Die `vision:`-Sektion wird **nicht** in `build.py` nach `meta.parameters` exportiert.

Der Kommentar in `configs/domain.yaml:525` (*"Validierungs- und meta.parameters-Export-Hook folgen mit den Epic-8-Stories"*) wird auf diesen Weg umgeschrieben, damit der nächste Leser die Abweichung sieht. **Nur Zeile 525**, nicht 524 — dort steht die Panorama-Notiz für Story 8.3A, die unangetastet bleibt.

Der Feldname bleibt `meta.parameters`, genau wie AC-1 und AC-3 es fordern. `ResponseMeta.parameters` (`api/src/squadvector_api/main.py:102`) wird dafür auf `CoverageParameters | VisionParameters | None` erweitert. Das ist eine additive Union: bestehende Endpunkte liefern weiterhin `CoverageParameters` oder `null`, ihr Verhalten ändert sich nicht. Kein zweites Meta-Modell, kein abweichender Feldname.

### E-2: Lock-Domänen werden in dieser Story getrennt

AR-10 und die Consistency-Convention "Lock-Domänen" fordern `data/jobs/.snapshot.lock` und `data/jobs/.vision.lock`, und die Spine sagt explizit *"Die frühere globale `.lock`-Konvention ist ersetzt"*. Der Code hat heute genau ein globales `.lock` (`core/src/squadvector_core/jobs.py:31`).

8.1 ist der erste Vision-Konsument und muss die Trennung deshalb hier vollziehen. Ohne sie würde ein Vision-Preflight einen Forecast-Refresh blockieren, was AR-10 wörtlich verbietet (*"Vision blockiert keinen Forecast-Refresh"*).

**Umsetzung minimal, ohne Call-Site-Umbau:** `pipeline_lock()` und `probe_lock_owner()` bekommen einen Keyword-Parameter `domain: str = "snapshot"`, der Dateinamen ableitet (`.snapshot.lock` / `.snapshot.lock.owner`, `.vision.lock` / `.vision.lock.owner`). Alle sechs bestehenden Aufrufer bleiben unverändert und wandern automatisch auf `.snapshot.lock`.

### E-3: Der Größen- und Längen-Check der API nutzt `ffprobe`, nicht OpenCV

AD-6 verbietet Pipeline-Importe im Serving-Prozess. OpenCV im API-Prozess wäre genau das, dazu ein mehrere hundert Millisekunden teurer Import.

- Größe: laufender Byte-Zähler **während** des Streamings (siehe E-4).
- Format: Dateiendung plus `ffprobe`-Containerformat, beide müssen zur Allowlist passen.
- Länge: `ffprobe -v error -show_entries format=duration,format_name -of json`, als Subprozess mit Timeout.

Die ffmpeg-Werkzeugkette ist bereits eine dokumentierte Abhängigkeit des Repos, `ffprobe` gehört zum selben Paket (`scripts/referenzvideo.py:121` guardet auf `shutil.which("ffmpeg")`). Der Vision-Endpoint guardet analog auf `shutil.which("ffprobe")` und antwortet bei Abwesenheit mit 500 problem+json und deutscher Meldung, nie mit einem Traceback.

OpenCV lebt ausschließlich im Pipeline-Paket und wird nur vom Preflight-Job importiert.

### E-4: Größen-Cap greift während des Streamings, nicht danach

Bei 8 GB Limit darf eine 40-GB-Datei nicht erst vollständig auf Platte landen. Der Kopier-Loop zählt geschriebene Bytes mit und bricht beim Überschreiten sofort ab, löscht die Teildatei und antwortet 413 problem+json. Das ist Validierung an der Trust-Boundary und nicht verhandelbar.

> **Nachtrag 2026-07-20: E-4 ist so NICHT erfüllt.** Starlette parst das Multipart vollständig, bevor der Handler läuft, und legt den Datei-Part in eine `SpooledTemporaryFile` mit `spool_max_size = 1 MiB` (`starlette/formparsers.py:147` und `:230`). Alles darüber rollt ins OS-Temp-Verzeichnis. Der 1-MiB-Loop in `main.py` liest also aus einer bereits vollständig geschriebenen Temp-Datei um, und der Byte-Zähler kann eine zu große Datei erst abweisen, nachdem sie einmal komplett auf Platte lag. Der Code-Kommentar an dieser Stelle behauptet das Gegenteil und ist falsch. Der 413-Pfad funktioniert (er verhindert das Ablegen im Analyse-Verzeichnis), aber er verhindert nicht das Schreiben ins Temp-Verzeichnis. Ein echter Früh-Abbruch bräuchte einen eigenen Multipart-Parser über `request.stream()`. Das ist Review-Material, kein Blocker: das Limit greift, nur später als beschrieben.

### E-5: Analyse-ID hat dasselbe Format wie Job-IDs, aber eine eigene Funktion

`<UTC-Timestamp>Z_<hex6>`, also `20260719T221530Z_a3f9c1`. Sortierbar, kollisionsarm, und das Regex-Pattern ist gleichzeitig der Path-Traversal-Guard — dieselbe Doppelfunktion wie `JOB_ID_PATTERN`. Eigene Funktion `new_analyse_id()` statt Wiederverwendung von `new_job_id()`, weil Analyse und Job unterschiedliche Lebensdauern haben (eine Analyse überlebt viele Jobs).

### E-6: Größen-Einheit, Dateiname und Kommandozeile

- **1 GB = 1.000.000.000 Bytes** (dezimal, nicht GiB). `max_groesse_gb: 8` sind also exakt `8_000_000_000` Bytes. Anzeige in Meldungen mit einer Nachkommastelle.
- **Der hochgeladene Dateiname wird nie zum Pfadbestandteil.** `UploadFile.filename` ist vollständig angreiferkontrolliert (`../`, absolute Pfade, `\x00`, `None`, führende Bindestriche). Gespeichert wird immer unter `input/original<endung>`, wobei `<endung>` aus der Allowlist stammt — nicht aus der Eingabe übernommen, sondern der gematchte Allowlist-Eintrag. Der Originalname wandert ausschliesslich als Anzeigetext in `cv_analysen.dateiname` und wird im Frontend als Text gerendert, nie als Pfad oder HTML.
- **`ffprobe` wird mit Listen-Argumenten und `--` vor dem Pfad aufgerufen.** Ohne `--` liest ffprobe einen Pfad, der mit `-` beginnt, als Option (Argument-Injection auch ohne Shell). Da der Pfad nach der Sanitisierung ohnehin `.../input/original.mp4` lautet, ist das Gürtel plus Hosenträger — trotzdem so bauen.
- **Disk-Exhaustion:** vor dem Schreiben `shutil.disk_usage(data_dir)` prüfen. Bleibt nach `max_groesse_gb` weniger als 5 GB frei, mit 507 problem+json ablehnen: *"Auf dem Datenträger ist zu wenig Platz für einen Upload dieser Größe."* Eine volle Platte trifft sonst auch `data/app.db` und die Snapshots. Eine Obergrenze für die **Anzahl** Analysen gibt es bewusst nicht: die App ist lokal und einbenutzerig, Löschen ist eine Aktion in der Liste (AC-7).

### E-7: "Zuerst die Zeile" aus AC-3 heisst "vor dem Job-Start"

AC-3 formuliert *"legt die API zuerst die Analyse-Metadaten-Zeile im Nutzer-Store an und speichert das Video unter `data/cv/<analyse-id>/input/`"*. Wörtlich gelesen müsste die Zeile vor der Datei entstehen. Das geht nicht: `dauer_s` und `container_format` sind Pflichtspalten und erst nach dem vollständigen Schreiben messbar, und AC-2 verlangt gleichzeitig, dass bei einer Längen-Verletzung **kein** Analyse-Eintrag entsteht.

Die beiden ACs zusammen ergeben genau eine widerspruchsfreie Lesart: **"zuerst" bezieht sich auf den Job-Start, nicht auf das Schreiben der Datei.** Die verbindliche Reihenfolge ist Datei → Messung → Zeile → Job. AR-7 (*"Zeile vor Job-Start, Löschen Zeile zuerst"*) ist damit erfüllt, AC-2 ebenfalls. Ein Review-Agent, der AC-3 prüft, prüft gegen diese Auslegung.

### E-8: Was 8.1 bewusst NICHT baut

- Kein Voll-Lauf, keine Detektion, kein Tracking (Story 8.2).
- Keine Feldkalibrierung im Produktions-Sinn. Der Preflight fittet nur eine Probe-Homographie als Eignungs-Signal und verwirft sie danach. Die echte Panorama-Kalibrierung ist 8.3A.
- Keine Ergebnisansicht, keine Heatmaps, kein Replay (Story 8.4).
- Keine Qualitäts-Kennzeichnung an Kennzahlen, keine Team-Korrektur (Story 8.5).
- Kein Sidebar-Umbau. Siehe Offene Punkte O-1.

---

## Tasks / Subtasks

### T-1: Config-Schwellen ergänzen und validieren (AC-1, AC-3)

- [x] **T-1.1** In `configs/domain.yaml` unter der bestehenden `vision:`-Sektion (Zeile 526 ff.) einen Block `preflight:` ergänzen. Vorgabe:
  ```yaml
    preflight:
      # Modellfreier Eignungs-Check (Story 8.1): klassische Bildverarbeitung,
      # keine Abhaengigkeit zur Detektormodell-Wahl aus Story 8.2.
      stichproben_frames: 12          # N gleichverteilte Frames ueber die Videolaenge
      min_feldlinien: 6               # erkannte Linien-Segmente je Stichproben-Frame
      min_frames_mit_feldlinien: 8    # wie viele der N Frames die Linien-Schwelle halten muessen
      homographie_min_treffer: 4      # Linien-Schnittpunkte, die auf Pitch-Landmarken passen
      homographie_reprojektionsfehler_max_meter: 5.0
      ffprobe_timeout_s: 60
  ```
  Der Reprojektions-Grenzwert ist hier bewusst lockerer als `qualitaet.reprojektionsfehler_max_meter: 2.0` — der Preflight prüft "grundsätzlich kalibrierbar", nicht "kalibriert gut".
- [x] **T-1.2** Den Kommentar in `configs/domain.yaml:525` auf E-1 umschreiben: Vision liest zur Laufzeit, kein Snapshot-Export. Zeile 524 (Panorama-Notiz für 8.3A) bleibt unangetastet.
- [x] **T-1.3** Neues Modul `core/src/squadvector_core/vision.py` mit `load_vision_config() -> VisionConfig` (frozen dataclass), gebaut nach dem Muster `core/src/squadvector_core/jobs.py:374-424`. Validierung mit deutschen Fehlermeldungen über eine `VisionConfigError`: fehlende Sektion, fehlende Schlüssel, Werte ausserhalb sinnvoller Bereiche (Größe > 0, Länge > 0, `min_frames_mit_feldlinien <= stichproben_frames`, Formate nicht leer). Anders als bei `jobs` gibt es **keine** stillschweigenden Defaults — eine fehlende `vision:`-Sektion ist ein harter Konfigurationsfehler.
- [x] **T-1.4** In demselben Modul: `new_analyse_id()`, `ANALYSE_ID_PATTERN`, `analyse_dir(data_dir, analyse_id) -> Path` (mit Pattern-Guard, wirft bei ungültiger ID), `CV_DIRNAME = "cv"` und die Namen der Unterordner als Konstanten (`input`, `preflight`, `tracks`, `calibration`, `metrics`, `quality`, `replay`) plus `MANIFEST_FILENAME = "manifest.json"`.
- [x] **Verify:** `uv run --package squadvector_core pytest core/tests/test_vision.py` — Loader liest die echte `configs/domain.yaml`, kaputte YAML-Varianten liefern deutsche Fehlermeldungen, `analyse_dir` weist `../` und andere Pattern-Verletzungen ab.

### T-2: Lock-Domänen trennen (AR-10, Vorgriff für Story 8.2 "Single-Flight über `data/jobs/.vision.lock`")

Diese Aufgabe hat kein eigenes AC in 8.1. Sie ist ein bewusster, begründeter Vorgriff: 8.1 ist der erste Vision-Job, und ohne die Trennung würde er den Forecast-Refresh blockieren, was AR-10 wörtlich verbietet. Ein Acceptance-Auditor darf sie deshalb nicht als Scope-Creep werten.

- [x] **T-2.1** In `core/src/squadvector_core/jobs.py`: statt der Konstanten `JOB_LOCK_FILENAME = ".lock"` / `LOCK_OWNER_FILENAME = ".lock.owner"` zwei Ableitungsfunktionen `lock_filename(domain)` / `lock_owner_filename(domain)` mit `LOCK_DOMAINS = ("snapshot", "vision")`. Unbekannte Domäne wirft `JobStatusError`. Die alten Konstanten entfallen; alle Importe mitziehen.
- [x] **T-2.2** `probe_lock_owner(data_dir, *, domain: str = "snapshot")` — Default hält alle bestehenden Aufrufer grün.
- [x] **T-2.3** `pipeline_lock(data_dir, owner, *, domain: str = "snapshot")` und `read_lock_owner(data_dir, *, domain=...)` / `lock_path(data_dir, *, domain=...)` in `pipeline/src/squadvector_pipeline/jobs/__init__.py`. Modul-Docstring dort (Zeile 1-8) auf die zwei Domänen aktualisieren.
- [x] **T-2.4** Der Preflight-Job nimmt `pipeline_lock(data_dir, owner=f"job:{job_id}", domain="vision")`.
- [x] **T-2.5** Diese sechs bestehenden Test-Stellen ziehen nach, sie brechen sonst hart:
  - `pipeline/tests/test_snapshot_build.py:279` — Literal `(data_dir / "jobs" / ".lock")` → `.snapshot.lock`
  - `core/tests/test_jobs.py:154` und `:170` — `jobs.LOCK_OWNER_FILENAME` → `jobs.lock_owner_filename("snapshot")`
  - `pipeline/tests/test_jobs_runner.py:169` und `:171` — `core_jobs.LOCK_OWNER_FILENAME` → dito
  - `api/tests/test_jobs_api.py:228` — `core_jobs.LOCK_OWNER_FILENAME` → dito
  Zusätzlich Grep nach `".lock"` und `LOCK_OWNER_FILENAME` über das ganze Repo, falls seit dieser Story-Erstellung Stellen dazugekommen sind.
- [x] **T-2.6** Migrationshinweis für den Laufzeit-Zustand: eine liegengebliebene alte `data/jobs/.lock`/`.lock.owner` aus einem früheren Lauf wird nach dem Rename von niemandem mehr gelesen. Beim ersten Nehmen eines Locks beide Alt-Dateien mit `unlink(missing_ok=True)` entfernen, damit keine toten Reste im Datenverzeichnis bleiben.
- [x] **Verify:** `uv run --package squadvector_pipeline pytest pipeline/` und `uv run --package squadvector_core pytest core/` und `uv run --package squadvector_api pytest api/` — ein neuer Test hält gleichzeitig `.snapshot.lock` und `.vision.lock` und zeigt, dass sich beide nicht gegenseitig verdrängen.

### T-3: Nutzer-Store-Migration für CV-Analysen (AC-3, AC-4, AC-7)

- [x] **T-3.1** In `core/src/squadvector_core/userstore.py`: `USERSTORE_VERSION = 3`, `_migrate_to_3` an `_MIGRATIONS` **anhängen** (Zeile 110-115). Bestehende Migrationsstufen nie ändern.
- [x] **T-3.2** Tabelle `cv_analysen`:
  ```sql
  CREATE TABLE cv_analysen (
      analyse_id        TEXT PRIMARY KEY,
      dateiname         TEXT NOT NULL,
      groesse_bytes     INTEGER NOT NULL,
      dauer_s           REAL NOT NULL,
      container_format  TEXT NOT NULL,
      zustand           TEXT NOT NULL CHECK (zustand IN (
                            'preflight_laeuft','preflight_bestanden',
                            'preflight_warnung','preflight_bestaetigt',
                            'preflight_fehlgeschlagen')),
      preflight_job_id  TEXT,
      befund_json       TEXT,
      grund             TEXT,
      angelegt_utc      TEXT NOT NULL,
      geaendert_utc     TEXT NOT NULL
  );
  CREATE INDEX idx_cv_analysen_angelegt ON cv_analysen (angelegt_utc DESC);
  ```
  Anders als `mapping_decisions` ist diese Tabelle **nicht** append-only: der Zustand einer Analyse ändert sich über ihren Lebenszyklus, und AC-7 verlangt echtes Löschen. Keine `no_update`/`no_delete`-Trigger.
- [x] **T-3.3** Zustands-Konstanten und die erlaubten Übergänge als Modul-Konstanten. Erlaubt: `preflight_laeuft` → `{bestanden, warnung, fehlgeschlagen}`; `preflight_warnung` → `preflight_bestaetigt`; `preflight_fehlgeschlagen` → `preflight_laeuft` (Neustart aus AC-6). Ein unerlaubter Übergang wirft `UserStoreError`.
- [x] **T-3.4** Zugriffsfunktionen: `insert_cv_analyse(con, ...)`, `list_cv_analysen(con)` (neueste zuerst), `get_cv_analyse(con, analyse_id)`, `set_cv_analyse_zustand(con, analyse_id, zustand, *, befund_json=None, grund=None, preflight_job_id=None)`, `delete_cv_analyse(con, analyse_id) -> bool`. Alle mit `@dataclass(frozen=True) class CvAnalyse` als Rückgabetyp, Muster wie `MappingDecision`.
- [x] **Verify:** `uv run --package squadvector_core pytest core/tests/test_userstore.py` — Migration von einer frischen Datei und von einer bestehenden v2-Datei, unerlaubter Zustandsübergang wirft, `delete` entfernt genau eine Zeile.

### T-4: Preflight-Job in der Pipeline (AC-3, AC-4, AC-5)

- [x] **T-4.1** Dependency `opencv-python-headless` (Apache-2.0) und `numpy` in `pipeline/pyproject.toml` aufnehmen. **Nicht** in `api/` und nicht in `core/`. `uv lock` laufen lassen.
- [x] **T-4.2** Neues Modul `pipeline/src/squadvector_pipeline/vision/preflight.py` mit
  `run_preflight(data_dir, jobs_config, vision_config, *, job_id, analyse_id) -> int`.
  Das Video liest der Job aus `analyse_dir(data_dir, analyse_id) / "input"`, wo genau eine Datei liegt (`original<endung>`, siehe E-6). Fehlt sie, endet der Job als `failed` mit deutschem Grund.
  Struktur exakt nach dem Vorbild `pipeline/src/squadvector_pipeline/refresh/__init__.py:105-251`:
  Schwere Importe (`cv2`, `numpy`) **innerhalb** der Funktion, `JobRunner` als Fortschritts-Kanal, `pipeline_lock(..., domain="vision")`, dieselbe Except-Kaskade, dieselben Exit-Codes (0 succeeded, 1 failed/cancelled, 2 Aufruf-Fehler).
- [x] **T-4.3** Phasen über `runner.set_phase(...)`, damit die bestehende Job-UI sie zeigt: `"video oeffnen"` → `"stichproben"` → `"linien"` → `"homographie"` → `"befund"`. `runner.check_cancel(phase)` zwischen den Stichproben-Frames, damit ein Abbruch nicht erst am Phasenende wirkt (AR-10).
- [x] **T-4.4** Der Algorithmus, modellfrei:
  1. `cv2.VideoCapture` öffnen. Nicht lesbar → `finish_failed` mit deutschem Grund, keine Exception nach aussen.
  2. `stichproben_frames` gleichverteilte Frame-Positionen über die Gesamtlänge greifen.
  3. Je Frame: Rasen-Maske über HSV-Grünbereich, darauf Canny plus `cv2.HoughLinesP`. Gezählt wird die Zahl der Linien-Segmente nach Zusammenfassung nahezu kollinearer Segmente.
  4. Ein Frame gilt als linienreich, wenn er `min_feldlinien` erreicht. Erreichen weniger als `min_frames_mit_feldlinien` Frames das, ist das Kriterium "Feldlinien" unterschritten.
  5. Probe-Homographie: auf dem linienreichsten Frame Schnittpunkte der erkannten Linien bilden und gegen kanonische Pitch-Landmarken (105 × 68 m, AR-14) fitten. Erfolgreich, wenn mindestens `homographie_min_treffer` Korrespondenzen halten **und** der mittlere Reprojektionsfehler unter `homographie_reprojektionsfehler_max_meter` liegt.
  6. Befund als `data/cv/<analyse-id>/preflight/befund.json` schreiben, atomar (Muster `core.jobs.write_status`, `core/src/squadvector_core/jobs.py:213`).
- [x] **T-4.5** Befund-Schema. Jede Regel trägt gemessenen Wert **und** Schwelle, damit die App AC-4 wörtlich erfüllen kann, ohne selbst zu rechnen:
  ```json
  {
    "geeignet": false,
    "geprueft_utc": "2026-07-19T22:15:30+00:00",
    "kriterien": [
      {"name": "feldlinien",
       "erfuellt": false,
       "gemessen": 5,
       "schwelle": 8,
       "einheit": "Frames mit ausreichend Feldlinien",
       "erklaerung": "Nur 5 von 12 Stichproben-Frames zeigen mindestens 6 Feldlinien, nötig sind 8. Für die Feldkalibrierung reicht das voraussichtlich nicht."},
      {"name": "homographie",
       "erfuellt": true,
       "gemessen": 3.1,
       "schwelle": 5.0,
       "einheit": "Meter mittlerer Reprojektionsfehler",
       "erklaerung": "Eine Probe-Homographie ließ sich fitten."}
    ]
  }
  ```
  `geeignet` ist genau dann `true`, wenn alle Kriterien `erfuellt` sind. Die `erklaerung` ist deutscher Klartext aus dem Backend (AD-7, UX-DR15) — das Frontend formatiert nur.
- [x] **T-4.6** Der Job schreibt den Endzustand **nicht** in den Nutzer-Store: `data/app.db` gehört ausschließlich der API (AR-6). Der Job schreibt `befund.json` plus seinen Job-Status, die API liest beides und pflegt die Zeile. Siehe T-5.5.
- [x] **T-4.7** CLI-Subkommando `cv-preflight` in `pipeline/src/squadvector_pipeline/cli.py`, flacher Stil wie `seed-import` und `jobs-cleanup`. Argumente `--job-id` (required) und `--analyse-id` (required). Dispatch in `main()` ergänzen, `_cmd_cv_preflight` mit lokalem Import.
- [x] **Verify:** `uv run --package squadvector_pipeline pytest pipeline/tests/test_vision_preflight.py` — siehe T-8.

### T-5: API-Endpunkte (AC-1 bis AC-7)

Alle Endpunkte als `@app.post`/`@app.get`/`@app.delete` direkt in `api/src/squadvector_api/main.py`, sync `def`, mit `responses=_PROBLEM_RESPONSES` und deutschem `summary`. Es gibt in diesem Projekt keinen `APIRouter` — nicht einen einführen.

- [x] **T-5.1** Dependency `python-multipart` in `api/pyproject.toml` (Voraussetzung für `UploadFile`). `uv lock`.
- [x] **T-5.2** `POST /api/vision/analyses` — Multipart-Upload, Feld `datei: UploadFile`.
  Reihenfolge ist bindend (Auslegung von AC-3 siehe E-7), weil AC-2 "vor jedem Job-Start" verlangt:
  1. `vision_config` laden (mtime-Cache wie `_jobs_config()`).
  2. Dateiendung gegen `upload.formate` prüfen → 422 problem+json bei Verstoß, **bevor** ein Byte geschrieben wird. `upload.filename` ist `None`-fähig, das ist ebenfalls ein 422.
  3. Freien Plattenplatz prüfen (E-6) → 507 bei zu wenig Platz, bevor geschrieben wird.
  4. Analyse-ID vergeben, `data/cv/<analyse-id>/` samt aller Unterordner aus T-1.4 anlegen, `manifest.json` mit `{}` schreiben (AC-3 fordert die Struktur wörtlich, den Inhalt füllt 8.2), Datei chunk-weise (1 MiB) nach `input/original<endung>` schreiben — Dateiname sanitisiert nach E-6 — mit laufendem Byte-Zähler. Überschreitet der Zähler `max_groesse_gb`, sofort abbrechen, Verzeichnis rekursiv löschen → 413 problem+json mit gemessenem Wert.
  5. `ffprobe` auf die fertige Datei (Listen-Argumente, `--` vor dem Pfad, Timeout aus `preflight.ffprobe_timeout_s`): Containerformat und Dauer. Verstoß gegen `formate` oder `max_laenge_minuten` → Verzeichnis löschen → 422 problem+json mit gemessenem Wert. Nicht lesbar oder `ffprobe` fehlt → Verzeichnis löschen → 422 bzw. 500 mit deutscher Meldung.
  6. **Erst jetzt** Zeile in `cv_analysen` anlegen (Zustand `preflight_laeuft`), dann Preflight-Job detacht starten.
  Vor Schritt 6 existiert keine Zeile und kein Job — genau das fordert AC-2. Die Zeile entsteht vor dem Job-Start, das ist AR-7.
- [x] **T-5.3** Meldungstexte für AC-2, deutsch, mit gemessenem Wert und Grenze:
  - Format: `"Format .avi wird nicht unterstützt. Erlaubt sind: mp4, mov."`
  - Größe: `"Die Datei ist 11,4 GB groß, erlaubt sind höchstens 8 GB."`
  - Länge: `"Das Video ist 148 Minuten lang, erlaubt sind höchstens 130 Minuten."`
  Zahlformatierung der Grenzwerte darf hier ausnahmsweise im Backend passieren, weil der Satz aus dem Backend kommt (AD-7: fachliche Texte deutsch aus dem Backend).
- [x] **T-5.4** Detachter Start nach dem Muster `post_jobs_refresh` (`api/src/squadvector_api/main.py:3030-3136`), inklusive `_reap_spawned_jobs()`, `probe_lock_owner(data_dir, domain="vision")` → 409, dem Kaltstart-Fenster über einen nicht-terminalen Job und dem `_JOB_START_TIMEOUT_S`-Poll auf das erste `status.json` mit synthetischem `queued`-Fallback. Kommando:
  `[sys.executable, "-m", "squadvector_pipeline.cli", "cv-preflight", "--job-id", job_id, "--analyse-id", analyse_id]`.
  Schlägt der Prozess-Start selbst fehl (`OSError` bei `Popen`), wird die eben angelegte Zeile wieder entfernt und das Verzeichnis gelöscht — kein Analyse-Eintrag ohne Job.
  **Ist `.vision.lock` belegt (409-Pfad):** Zeile und Datei bleiben erhalten, die Zeile geht auf `preflight_fehlgeschlagen` mit dem Grund *"Ein anderer Vision-Lauf ist aktiv. Der Eignungs-Check lässt sich über 'Neu starten' erneut anstoßen."* Der Nutzer muss die Datei nicht erneut hochladen, der Neustart läuft über T-5.8. Die Antwort ist trotzdem 409 problem+json mit derselben Meldung.
- [x] **T-5.5** `GET /api/vision/analyses` — Liste. Beim Lesen jeder Zeile mit Zustand `preflight_laeuft` den zugehörigen Job über `_read_job_checked` prüfen und den Nutzer-Store-Zustand nachziehen:
  - Job `succeeded` → `befund.json` lesen → `geeignet` true ergibt `preflight_bestanden`, false ergibt `preflight_warnung`.
  - Job `failed`/`cancelled` → `preflight_fehlgeschlagen`, `grund` aus `status.message`.
  - Job verwaist (`orphan_reason`) → `preflight_fehlgeschlagen` mit dem Verwaist-Grund. Das ist dieselbe Semantik wie bei Refresh-Jobs und AR-10 fordert sie ausdrücklich auch für CV-Jobs.
  - `befund.json` fehlt trotz `succeeded` → `preflight_fehlgeschlagen` mit deutschem Grund, **nie** 500 (AR-7).
  Die Antwort trägt je Zeile den Zustand, den Befund (oder `null`), den Grund, `preflight_job_id` und die Datei-Metadaten.
- [x] **T-5.6** `GET /api/vision/analyses/{analyse_id}` — Einzelabruf, gleiche Nachzieh-Logik. Unbekannte ID → 404 problem+json.
- [x] **T-5.7** `POST /api/vision/analyses/{analyse_id}/confirm` — AC-4. Erlaubt nur aus Zustand `preflight_warnung`, sonst 409 problem+json mit deutschem Grund. Setzt `preflight_bestaetigt`. Startet **keinen** Job.
- [x] **T-5.8** `POST /api/vision/analyses/{analyse_id}/preflight` — AC-6, Neustart. Erlaubt nur aus `preflight_fehlgeschlagen`, sonst 409. Räumt `preflight/` leer, setzt `preflight_laeuft` und startet einen neuen Job wie in T-5.4.
- [x] **T-5.9** `DELETE /api/vision/analyses/{analyse_id}` — AC-7. Reihenfolge bindend:
  1. Läuft ein Job der Analyse (nicht-terminal), Cancel-Datei anlegen und bis zu `_VISION_CANCEL_TIMEOUT_S = 15.0` im Abstand von `0.2` Sekunden auf einen terminalen Zustand pollen. Wird er nicht terminal, 409 problem+json: *"Der Eignungs-Check läuft noch und reagiert nicht auf den Abbruch. Bitte in ein paar Sekunden erneut löschen."* Nichts wird gelöscht.
  2. Nutzer-Store-Zeile löschen.
  3. `data/cv/<analyse-id>/` rekursiv löschen. Schlägt das fehl, trotzdem 204 antworten und eine Warnung loggen — die Zeile ist weg, das Verzeichnis ist ein verwaister Rest, den ein Aufräumschritt entfernen darf (AD-4). Der umgekehrte Fall, Dateien weg und Zeile da, wäre der schlimmere.
- [x] **T-5.10** Alle Vision-Responses tragen `meta` mit `snapshot_id` aus `_response_meta(state)` — sonst fällt die Query aus der globalen Snapshot-Invalidierung in `web/src/app/providers.tsx:16-46`.
  `ResponseMeta.parameters` (`api/src/squadvector_api/main.py:102`) wird additiv auf `CoverageParameters | VisionParameters | None` erweitert (E-1). `VisionParameters` trägt **beide** Blöcke vollständig, weil AC-1 die Upload-Grenzen und AC-3 die Preflight-Schwellen samt Frame-Anzahl als `meta.parameters` fordert:
  ```python
  class VisionUploadParameters(BaseModel):
      formate: list[str]; max_groesse_gb: float; max_laenge_minuten: float

  class VisionPreflightParameters(BaseModel):
      stichproben_frames: int; min_feldlinien: int; min_frames_mit_feldlinien: int
      homographie_min_treffer: int; homographie_reprojektionsfehler_max_meter: float

  class VisionParameters(BaseModel):
      upload: VisionUploadParameters
      preflight: VisionPreflightParameters
  ```
  Gebaut über einen eigenen Helper `_vision_response_meta(state, vision_config) -> ResponseMeta`, der `_response_meta(state)` aufruft und `parameters` setzt. Kein zweites Meta-Modell und kein abweichender Feldname — bestehende Endpunkte bleiben unverändert, sie liefern weiterhin `CoverageParameters` oder `null`.
- [x] **Verify:** `uv run --package squadvector_api pytest api/tests/test_vision_api.py` — siehe T-8.

### T-6: OpenAPI und TypeScript-Typen regenerieren

- [x] **T-6.1** `cd web && npm run codegen` — exportiert das OpenAPI-Schema und `types.gen.ts` neu. Beides committen.
- [x] **Verify:** `cd web && npm run build` — `scripts/check-drift.sh` bricht bei Schema-Drift ab. Grün heißt Vertrag und Typen stimmen überein.

### T-7: Frontend `/video-analyse` (AC-1, AC-4, AC-5, AC-6, AC-7)

Der heutige Stub `web/src/app/video-analyse/page.tsx` (21 Zeilen) wird ersetzt.

- [x] **T-7.1** Hooks in `web/src/lib/api/use-vision.ts` (neue Datei, Muster `use-data.ts`):
  `useVisionAnalysen()` mit Query-Key `["vision","analysen"]` und `refetchInterval`, das genau wie `useJob` (`web/src/lib/api/use-data.ts:113-131`) nur läuft, solange mindestens eine Zeile `preflight_laeuft` trägt — sonst `false`. Mutations `uploadVideo(file)`, `confirmAnalyse(id)`, `restartPreflight(id)`, `deleteAnalyse(id)`, jeweils mit `queryClient.invalidateQueries({queryKey:["vision"]})`.
  Der Upload nutzt `FormData` und darf **nicht** durch `postApi` laufen (das setzt `Content-Type: application/json`). Eigene Funktion, aber dieselbe Fehler-Konvention wie `fetchApi` (`use-data.ts:31-47`): `problem?.detail ?? problem?.title ?? Fallback`.
- [x] **T-7.2** Aufteilung Server/Client, verbindlich: `web/src/app/video-analyse/page.tsx` bleibt **Server-Komponente** mit `export const metadata` (ein `"use client"` in derselben Datei ist ein Build-Fehler, und keine andere `page.tsx` im Repo ist Client-Komponente). Die gesamte interaktive Fläche liegt in `web/src/app/video-analyse/analysen.tsx` mit `"use client"`, die `page.tsx` rendert nur Überschrift und diese Komponente. Vorbild ist `web/src/app/daten/` mit `refresh.tsx`.
  Zwei Spalten analog `mockups/key-video-analyse.html`:
  - Links Panel "Bisherige Analysen". Leer → `EmptyState` (`web/src/components/empty-state.tsx`, laut Doc-Kommentar die einzige Quelle für Leerzustände) mit Titel `"Noch keine Analysen"`, Beschreibung nach dem Muster "Datum ohne Spiele" (erklärend, kein Fehler) und der primären Aktion "Video hochladen" als `hint`.
  - Rechts Panel "Video hochladen": Dropzone (1px dashed `border-hairline-strong`, `bg-surface-1`, `rounded-[7px]`), Mono-Zeile mit den Grenzen **aus `meta.vision_parameters`**, nie hartkodiert (AC-1), Button "Datei auswählen", darunter die drei Aufnahme-Anforderungen als Punkt-Liste und die Fussnote zum Blockier- und Warn-Verhalten.
- [x] **T-7.3** Analyse-Zeile: Name, Meta-Zeile (Dateiname, Datum, Länge, Größe), Status-Tag und Aktions-Button. Status-Tag folgt UX-DR6 (Mono, Uppercase, 10px, `rounded-xs`) und der Farblogik aus dem Mock: laufend = Akzent-Tint, fehlgeschlagen = `r-bad`-Tint, wartend/fertig = neutral. **Das Wort ist der Kanal, die Farbe nur der zweite** (UX-DR16 Zweikanal-Regel).
  - `preflight_laeuft` → Tag "Eignungs-Check läuft" plus Phase aus dem Job, Button "Abbrechen und löschen" — er bricht den Job ab **und** entfernt die Analyse samt Video (AC-7), der Bestätigungsdialog sagt das ausdrücklich. Ein Abbruch, der die Analyse behält, existiert in 8.1 nicht.
  - `preflight_warnung` → Tag "Wartet auf Bestätigung", Warn-Text mit unterschrittener Schwelle und gemessenem Wert aus `befund.kriterien`, Button "Trotzdem fortfahren".
  - `preflight_bestanden` / `preflight_bestaetigt` → Tag "Geeignet" bzw. "Bestätigt", Befund sichtbar, Button "Voll-Lauf starten" **disabled mit Titel "Kommt mit Story 8.2"**. AC-5 verlangt die sichtbare Aktion, der Lauf selbst gehört 8.2.
  - `preflight_fehlgeschlagen` → Tag "Fehlgeschlagen", Klartext-Grund in `text-r-bad-text`, Button "Neu starten".
  - Jede Zeile zusätzlich Löschen (AC-7) mit Bestätigungs-Dialog über `web/src/components/ui/dialog.tsx`.
- [x] **T-7.4** Accessibility (UX-DR16, verbindlich):
  - `aria-live="polite"`-Region, die Zustandswechsel der Analysen ansagt. Der aria-live-Katalog nennt Pipeline-Phasen und Fehlschlag an erster Stelle. Muster: `web/src/app/daten/refresh.tsx:261-274`.
  - Fortschritts-/Statuszeile nie nur farbig.
  - Datei-Auswahl über ein echtes `<input type="file">` mit sichtbarem Label, tastaturbedienbar. Drag-and-drop ist optionale Zugabe, nie der einzige Weg.
  - Dokumenttitel bleibt `"Video-Analyse"`. `web/src/app/layout.tsx:22` hängt über `template: "%s · Goalgebra"` bereits den Bereichs-Suffix an, das Zwei-Segment-Schema aus UX-DR16 gilt für Entitätsseiten, nicht für Bereichs-Übersichten.
- [x] **T-7.5** Panel-Kopf trägt das Tag "Experimentell" (`text-exp-text`), wie EXPERIENCE.md es für beide Vision-Surfaces fordert.
- [x] **Verify:** `cd web && npm run build` grün. Das ist der vollständige automatische Check für das Frontend — Vitest und Playwright gibt es in diesem Repo bewusst nicht, eine Browser-Sichtprüfung ist kein Task des unattended Laufs.

### T-8: Tests

Genau die Checks, die brechen, wenn die Logik bricht. Keine Framework-Erweiterung, kein Vitest, kein Playwright — beides gibt es hier bewusst nicht.

- [x] **T-8.1** `core/tests/test_vision.py`: Config-Loader gegen die echte `configs/domain.yaml` plus kaputte Varianten (deutsche Fehlermeldung), `analyse_dir` weist Path-Traversal ab, `new_analyse_id` matcht das Pattern.
- [x] **T-8.2** `core/tests/test_userstore.py` erweitern: Migration v2 → v3 auf einer bestehenden Datei, unerlaubter Zustandsübergang wirft, `delete_cv_analyse` entfernt genau eine Zeile.
- [x] **T-8.3** `pipeline/tests/test_vision_preflight.py`: **synthetische Frames statt Referenzvideo**. Mit `cv2` ein kurzes MP4 aus generierten Bildern schreiben — eine Variante mit gezeichneten weissen Linien auf grüner Fläche (muss `geeignet: true` liefern), eine ohne Linien (muss `geeignet: false` mit gefülltem `gemessen`/`schwelle` liefern), eine unlesbare Datei (muss `failed` mit deutschem Grund liefern, nicht crashen). Zusätzlich: Cancel-Datei mitten im Lauf führt zu `cancelled`. Das Referenzvideo ist 2,78 GB gross und darf keine Test-Fixture werden.
- [x] **T-8.4** `api/tests/test_vision_api.py` mit dem bestehenden `isolated_data_dir`-Fixture (`api/tests/conftest.py`) und gemocktem `subprocess.Popen`:
  - falsche Endung → 422 problem+json, **kein** Verzeichnis und **keine** Zeile angelegt (AC-2 wörtlich).
  - Dateiname `../../../evil.mp4` und ein Name mit `\x00` → die Datei landet trotzdem unter `input/original.mp4`, nichts ausserhalb von `data/cv/<analyse-id>/` wird angefasst, und `cv_analysen.dateiname` trägt den Rohnamen nur als Text (E-6).
  - `upload.filename` ist `None` → 422, kein Crash.
  - zu grosse Datei → 413, Teildatei gelöscht.
  - `ffprobe` meldet zu lange Dauer → 422, Verzeichnis gelöscht, keine Zeile.
  - gültige Datei → 200, Zeile existiert, `input/`-Datei existiert, Popen wurde mit `cv-preflight` aufgerufen.
  - `confirm` aus falschem Zustand → 409.
  - `DELETE` bei laufendem Job → Cancel-Datei existiert; bei terminalem Job → Zeile weg **und** Verzeichnis weg.
  - fehlende `befund.json` bei `succeeded` → 200 mit `preflight_fehlgeschlagen`, nie 500.
- [x] **T-8.5** `pipeline/tests/` — Lock-Domänen-Test aus T-2.
- [x] **Verify (Gesamt, alles muss grün sein):**
  ```
  uv run --package squadvector_core pytest core/
  uv run --package squadvector_pipeline pytest pipeline/
  uv run --package squadvector_api pytest api/
  cd web && npm run build
  ```

### T-9: Verifikation gegen das Referenzvideo, ohne UI

Vollständig skriptbar, kein Browser, kein laufender Server.

> **Ausgeführt am 2026-07-20** gegen `117092_panorama_1st_half.mp4` (Vollvideo
> 1. Halbzeit, 6.687.957.167 Bytes, 2695 s = 44,9 Min, MP4, 3840×1906). Nicht gegen
> den 18-Minuten-Auszug: `downloaded_files/` war zur Ausführungszeit nicht mehr auf
> dem System, das Vollvideo lag in Windows-Downloads. Beide passen laut Dev Notes
> in die Grenzen. Ergebnis und der dabei aufgedeckte Konstruktionsmangel des
> Homographie-Kriteriums stehen in den Completion Notes.

- [x] **T-9.1** Den Preflight direkt über die CLI auf den Referenz-Auszug laufen lassen:
  ```
  uv run --package squadvector_pipeline squadvector-pipeline cv-preflight \
    --job-id <neue-id> --analyse-id <neue-id>
  ```
  Datei: `downloaded_files/soccertrack_v2/excerpt_20m00s_18min/117092_excerpt.mp4` (2.918.900.012 Bytes, MP4, 18 min, 3840×1906). Sie muss vorher nach `$DATA_DIR/cv/<analyse-id>/input/original.mp4` kopiert oder gehardlinkt werden, weil die CLI von dort liest. **Nicht** verschieben, das Original bleibt liegen.
- [x] **T-9.2** Die Grenzen müssen passieren: 2,92 GB < 8 GB, 18 min < 130 min, Container mp4. Tut es das nicht, ist die Grenzprüfung falsch implementiert, nicht die Config.
- [x] **T-9.3** Den vollständigen Inhalt von `preflight/befund.json` in die Completion Notes kopieren: `geeignet` plus alle gemessenen Werte und Schwellen je Kriterium.
- [x] **T-9.4** Fällt der Befund `geeignet: false` aus, ist die Story trotzdem **fertig**, sofern alle Tests grün sind — die Story baut den Check, sie garantiert kein bestimmtes Ergebnis. In diesem Fall **nicht** still die Schwellen absenken, bis es passt. Stattdessen die gemessenen Werte in den Completion Notes dokumentieren und O-4 als offenen Punkt stehen lassen. Das Referenzvideo ist ein gestitchtes 2-3-Kamera-Panorama, seine Linien-Geometrie weicht von einer Einzelkamera ab (`beschaffung-referenzvideo-goalgebra-vision.md`, Caveat 4). Eine Schwellen-Anpassung ist eine begründete Config-Änderung mit Notiz, keine stille Kalibrierung auf den Testfall.

### T-11: Upload-Transport (aufgedeckt bei der UI-Abnahme am 2026-07-20)

Die erste echte Abnahme über die Oberfläche schlug mit Status 500 fehl. Ursache war kein Fehler in der API, sondern der Transportweg.

- [x] **T-11.1** Befund: Next 16.2.10 klont den Request-Body im externen Rewrite-Pfad und kappt ihn per Default bei **10 MiB** — still, nur ein `console.warn`, ohne Fehler an den Client (`body-streams.js`, `DEFAULT_BODY_CLONE_SIZE_LIMIT`, aufgerufen aus `router-server.js:377`). Die FastAPI bekam einen abgeschnittenen Multipart-Body. Konfiguriert waren 8 GB, effektiv möglich 10 MiB, Faktor 800. Die Doku behauptet, das gelte nur mit `proxy.ts` ("This setting only applies when proxy is used"); der Quellcode und der Praxistest widerlegen sie, das Repo hat keine `proxy.ts`.
- [x] **T-11.2** Drei Wege gegen dieselbe 6,69-GB-Datei gemessen, RSS-Zuwachs des `next-server`:

  | Weg | RSS-Zuwachs | Dauer | Ergebnis |
  |---|---|---|---|
  | Rewrite mit `experimental.proxyClientMaxBodySize: "9gb"` | ~6300 MB | 131 s | läuft, aber 3 GB Swap |
  | Route Handler mit `fetch` und `duplex: "half"` | ~6765 MB | 168 s | undici puffert trotzdem |
  | **Route Handler mit `node:http` und `pipe()`** | **6 MB** | 144 s | gewählt |

- [x] **T-11.3** Umsetzung: `web/src/app/api/vision/upload/route.ts` reicht den Body per `Readable.fromWeb(...).pipe()` an `POST /api/vision/analyses` weiter. `web/src/lib/api/use-vision.ts` schickt den Upload dorthin. `experimental.proxyClientMaxBodySize` bleibt bewusst ungesetzt, alle übrigen Requests liegen weit unter 10 MiB.
- [x] **T-11.4** Eigener Pfad `/api/vision/upload` statt `/api/vision/analyses`, weil ein Route Handler den ganzen Pfad übernimmt und die GET-Liste sonst mit 405 beantwortet würde. Verifiziert: `GET /api/vision/analyses` läuft weiter über den Rewrite (200).
- [x] **T-11.5** AD-8-Bewertung: der Browser spricht weiterhin **einen** Origin, es gibt kein CORS und keine zweite Basis-URL im Client-Bundle. Abweichend ist nur der Transportmechanismus für genau einen Pfad, nicht das Origin-Modell. Ein zweiter Origin wäre eine Spine-Änderung per Sprint Change Proposal gewesen (Präzedenz ARCH-1 im Readiness-Dokument) und scheiterte ohnehin daran, dass `SQUADVECTOR_API_BASE` kein `NEXT_PUBLIC_`-Präfix trägt und im Browser nicht existiert.
- [x] **Verify:** `cd web && npm run build` grün, Route erscheint als `ƒ /api/vision/upload`. Upload der 6,69-GB-Datei über den Handler: HTTP 200, Analyse angelegt, Preflight-Job gestartet.

### Review Follow-ups (AI) — AC-Audit vom 2026-07-20

Sieben parallele Prüfer, einer je AC, jeder Befund anschließend von einem eigenen Gegenprüfer zu widerlegen versucht. Neun Lücken haben die Gegenprüfung überstanden, keine davon hoch. AC-1 und AC-5 sind ohne Befund.

**Stand 2026-07-20:** R-1, R-2, R-3, R-6, R-8 und R-9 sind behoben, alle Suiten grün (119 core, 190 api, 518 pipeline) und `npm run build` sauber. Offen bleiben R-4, R-5 und R-7: die ersten beiden hängen inhaltlich an O-4 und sollten mit ihm zusammen entschieden werden, R-7 braucht eine Entscheidung, ob `_starte_preflight` wie in T-5.4 beschrieben auf das erste `status.json` warten soll.

**Barrierefreiheit (nicht verhandelbar, T-7.4 fordert es wörtlich)**

- [x] **R-1 [AC-4, AC-5, mittel]** Die `aria-live`-Region sagt Zustandswechsel nicht an. `announce()` wird nur aus den Mutations-Callbacks gerufen, der Befund kommt aber über den Polling-Refetch herein. Für Screenreader bleibt der Moment, in dem der Check fertig wird, still — die letzte Ansage bleibt "der Eignungs-Check läuft". Genau diesen Moment beschreibt AC-4 ("wenn das Check-Ergebnis in der App ankommt"). Das in T-7.4 benannte Vorbild `web/src/app/daten/refresh.tsx:183-206` löst es mit einem `useEffect`; in `analysen.tsx` ist `useEffect` nicht einmal importiert. Fix: Effekt, der die Zustände der Analysen beobachtet und Übergänge ansagt. `web/src/app/video-analyse/analysen.tsx:290-293`

**Meldungstexte (AC-2 fordert den gemessenen Wert der Datei)**

- [x] **R-2 [AC-2, mittel]** Die 413-Meldung nennt nicht die Dateigröße, sondern den Zählerstand im Abbruchmoment. Bei 8-GB-Grenze lautet der Satz "Die Datei ist mehr als 8,0 GB groß, erlaubt sind höchstens 8,0 GB" — zweimal dieselbe Zahl. T-5.3 gibt als Vorgabe "Die Datei ist 11,4 GB groß, erlaubt sind höchstens 8 GB". Der Scout kann so nicht abschätzen, ob ein Zuschnitt reicht. `datei.size` liegt vor, weil Starlette den Part ohnehin vollständig spoolt. Fix: `datei.size` verwenden, Rückfall auf den Zähler wenn `None`. `api/src/squadvector_api/main.py:3699-3707`
- [x] **R-3 [AC-2, niedrig]** Die Längen-Meldung rundet auf ganze Minuten. Bei 130,4 Minuten gegen Grenze 130 entsteht "Das Video ist 130 Minuten lang, erlaubt sind höchstens 130 Minuten" — der genannte Messwert hält die genannte Grenze ein. Fenster rund 30 Sekunden. Bei der Größe federt das Wort "mehr als" denselben Effekt ab, hier fehlt es. `api/src/squadvector_api/main.py:3732-3735`

**Befund-Schema und Zustände**

- [ ] **R-4 [AC-3, mittel]** Beim Kriterium `homographie` entscheiden `gemessen` und `schwelle` nicht über `erfuellt`. Entschieden wird über die Trefferzahl, berichtet werden Reprojektionsfehler gegen Fehler-Toleranz. Da nur Punkte innerhalb der Toleranz als Treffer zählen, liegt `gemessen` **per Konstruktion immer** unter `schwelle`, auch wenn das Kriterium reißt: 2 Treffer bei 1,2 m ergibt `erfuellt: false` neben "gemessen 1.2 · Schwelle 5.0". T-4.5 verlangt das Paar ausdrücklich, damit die App AC-4 erfüllen kann, "ohne selbst zu rechnen" — das leistet es hier nicht. Hängt inhaltlich an O-4 und sollte mit ihm zusammen entschieden werden. `pipeline/src/squadvector_pipeline/vision/preflight.py:326, :346-347`
- [x] **R-5 [AC-4, niedrig]** Lässt sich gar keine Probe-Homographie fitten, ist `gemessen` korrekt `null` (AR-11), aber der Erklärtext nennt dann weder Wert noch Schwelle, und das Frontend blendet die Werte-Zeile aus. Auf diesem Pfad zeigt die App eine Warnung ohne jede Zahl, obwohl AC-4 beides fordert. Nennbar wäre mindestens die Zahl gefundener Schnittpunkte gegen `homographie_min_treffer`. `pipeline/src/squadvector_pipeline/vision/preflight.py:381-386`
- [x] **R-6 [AC-6, mittel]** Eine Analyse bleibt dauerhaft auf `preflight_laeuft`, wenn der Job nie eine lesbare `status.json` geschrieben hat oder sein Verzeichnis geräumt wurde: `_ziehe_zustand_nach` schluckt den `JobStatusError` und gibt die Zeile unverändert zurück, die Verwaist-Logik in `_read_job_checked` wird nie erreicht. Die Liste zeigt dann einen unehrlichen Status für einen toten Job, und weil der Neustart `preflight_fehlgeschlagen` verlangt, ist die Zeile auch nicht neu startbar. Beide Hälften von AC-6 fallen aus. Fix: Zeit-Fallback über `orphan_after_seconds`. `api/src/squadvector_api/main.py:3550-3559`

**Abbruch und Tests**

- [x] **R-7 [AC-7, mittel]** Im Kaltstart-Fenster wird ein laufender Job nicht abgebrochen: `_brich_preflight_ab` kehrt still zurück, solange der frisch gespawnte Prozess noch keine `status.json` geschrieben hat. `_starte_preflight` wartet anders als in T-5.4 beschrieben nicht auf das erste `status.json` und hat keinen synthetischen `queued`-Fallback. Löscht der Scout in diesem Fenster, läuft der Job weiter, während Zeile und Dateien verschwinden. Unter `/mnt/c` sind das laut Dev Notes zweistellige Sekunden, mit OpenCV eher mehr. `api/src/squadvector_api/main.py:3956-3961`
- [x] **R-8 [AC-7, mittel]** Der Hauptpfad von AC-7 ist ungetestet: laufender Job reagiert auf den Abbruch, wird terminal, danach Zeile und Dateien weg. `test_loeschen_entfernt_zeile_und_verzeichnis` startet mit einem bereits terminalen Job, die Poll-Schleife läuft dort nie. `test_loeschen_bricht_laufenden_job_ab` prüft nur den Gegenpfad. Eine Regression in der Poll-Schleife, die fälschlich immer im 409 endet, bemerkt kein Test. `api/tests/test_vision_api.py:361-400`
- [x] **R-9 [AC-2, niedrig]** Der Test zur Größen-Verletzung prüft nur `"GB" in detail` und fixiert den genannten Wert nicht. Ohne diese Zusicherung ist R-2 jederzeit wieder einbaubar. `api/tests/test_vision_api.py:117-133`

### T-10: Menschliche Abnahme nach dem Loop (kein Task des unattended Laufs)

- [x] **T-10.1** `scripts/dev.sh` starten und den Referenz-Auszug über die UI hochladen: Leerzustand, Upload, laufender Check, Befund, Löschen. Der Loop kann das nicht leisten und markiert es nicht als erledigt.

  **Durchgeführt von Robin am 2026-07-20** mit `117092_panorama_1st_half.mp4` (6,7 GB, 44,9 Min), nachdem T-11 den Upload-Transport repariert hatte. Bestätigt: Leerzustand, Upload, laufender Check, Befund mit beiden Kriterien, Status-Tag "Geeignet", ausgegrauter Button "Voll-Lauf starten" (AC-5), Löschen mit Bestätigungsdialog und tatsächlicher Entfernung (AC-7).

  Zwei Punkte, die die Abnahme nicht abdeckt: das Löschen **während** ein Check läuft (Abbruch-Pfad, automatisiert geprüft in `api/tests/test_vision_api.py::test_loeschen_bricht_laufenden_job_ab`) und der Warn-Pfad AC-4, weil das Referenzvideo geeignet ist und keine Warnung auslöst. AC-4 ist ausschließlich durch Tests belegt, nicht durch Sicht.

  Dabei aufgefallen und behoben: Erklärtext und Messwerte klebten inline zusammen und ergaben Lesefallen wie "nötig sind 8.12 / 8". Beide stehen jetzt in eigenen Zeilen, die Messwerte richtungsneutral als "gemessen X · Schwelle Y", weil die Schwelle bei den Feldlinien ein Minimum und beim Reprojektionsfehler ein Maximum ist.

---

## Dev Notes

### Was es schon gibt und was wiederverwendet werden MUSS

Diese Story darf nichts davon neu bauen.

| Bedarf | Bestehendes | Pfad |
|---|---|---|
| Job-Zustand, Phase, Heartbeat, Cancel, atomare `status.json` | `JobStatus`, `write_status`, `read_status`, `orphan_reason`, `pid_alive`, `new_job_id`, `job_dir` | `core/src/squadvector_core/jobs.py` |
| Job-Rahmen im Subprozess | `JobRunner` mit `start/set_phase/check_cancel/finish_*`, `JobCancelled` | `pipeline/src/squadvector_pipeline/jobs/runner.py` |
| Vorbild für einen kompletten Job-Lauf | `run_refresh` inkl. Except-Kaskade und Exit-Codes | `pipeline/src/squadvector_pipeline/refresh/__init__.py:105-251` |
| Single-Flight-Lock | `pipeline_lock`, `PipelineLockError`, `probe_lock_owner` | `pipeline/src/.../jobs/__init__.py`, `core/.../jobs.py:262` |
| Detachter Start aus der API | `post_jobs_refresh` komplett als Vorlage | `api/src/squadvector_api/main.py:3030-3136` |
| problem+json | `HTTPException(status, "deutscher Text")` werfen, die registrierten Handler übersetzen | `api/src/squadvector_api/main.py:910-936` |
| Nutzer-Store, Migrationskette | `connect_for_api`, `_MIGRATIONS`, `PRAGMA user_version` | `core/src/squadvector_core/userstore.py` |
| Config-Loader-Muster | `load_jobs_config` plus mtime-Cache `_jobs_config` | `core/.../jobs.py:386`, `api/.../main.py:2870` |
| Job-Polling im Frontend | `useJob` mit zustandsabhängigem `refetchInterval` | `web/src/lib/api/use-data.ts:113-131` |
| Job-UI komplett | Status-Label-Maps, `fehlerText`, aria-live-Region, Retry | `web/src/app/daten/refresh.tsx` |
| Leerzustand und Gapbox | `EmptyState` (`title`, `description`, `hint`) | `web/src/components/empty-state.tsx` |
| Bestätigungs-Dialog | `Dialog` (Base-UI, erbt ARIA) | `web/src/components/ui/dialog.tsx` |
| Buttons, Tooltip, Skeleton | vorhanden | `web/src/components/ui/`, `web/src/components/skeleton.tsx` |
| Sidebar-Eintrag `/video-analyse` | existiert bereits, Zeile 34 | `web/src/components/shell/sidebar.tsx` |

### Was neu ist

`core/src/squadvector_core/vision.py`, `pipeline/src/squadvector_pipeline/vision/preflight.py`, das CLI-Subkommando `cv-preflight`, die `cv_analysen`-Tabelle, fünf API-Endpunkte, `web/src/lib/api/use-vision.ts`, die Seite `/video-analyse`, und Datei-Upload als solcher. Grep über `api/src`, `core/src`, `pipeline/src`, `web/src` nach `UploadFile|multipart|FileResponse|StaticFiles` liefert heute **null Treffer** — das ist grüne Wiese und die erste Trust-Boundary dieser Art in der App.

### Invarianten, die diese Story bricht, wenn sie unaufmerksam umgesetzt wird

- **AR-6:** `data/app.db` schreibt **nur** die API. Der Preflight-Job schreibt nach `befund.json` und in seinen Job-Status, niemals in die Datenbank. Ein `sqlite3.connect` im Pipeline-Code mit Schreibrechten ist ein Fehler.
- **AR-5 / AD-3:** CV-Artefakte tragen keine `player_id` und keine andere kanonische Personen-ID. Der Preflight erzeugt gar keine Personen-Daten, aber das Verzeichnis-Layout wird hier festgelegt und muss die Regel schon tragen.
- **AR-7:** Fehlende Dateien bei existierender Zeile sind **typisierte Absenz mit deutschem Erklärtext**, nie 500. Das betrifft konkret T-5.5 (fehlende `befund.json`) und die spätere Ergebnisansicht.
- **AR-10:** Abbruch ist kooperativ mit Haltepunkten **innerhalb** langer Phasen. Der Preflight prüft zwischen den Stichproben-Frames, nicht nur am Phasenende.
- **AR-11 / AD-7:** `null` heisst unbekannt, nie 0. Ein nicht gemessenes Kriterium liefert `null`, keine 0.
- **AR-17:** API-Pfade englisch kebab-case (`/api/vision/analyses`), Web-Routen deutsch (`/video-analyse`), DB-Spalten snake_case, Zeiten UTC ISO-8601.
- **AR-22:** Vision liest nichts aus dem Forecast-Snapshot und schreibt nichts hinein. `.vision.lock` blockiert keinen Refresh — das ist der Grund für T-2.
- **AD-6:** Kein Pipeline-Import im Serving-Prozess. OpenCV gehört nach `pipeline/`, nicht nach `api/`.

### Fallen aus der bestehenden Codebasis

- **Handler sind sync `def`, nicht `async def`.** FastAPI führt sie im Threadpool aus, weil blockierendes I/O sonst den Event-Loop hält (Kommentar `main.py:991`). Der Upload-Endpoint bleibt sync und liest `upload.file` direkt.
- **`_JOB_START_TIMEOUT_S = 20.0` ist absichtlich grosszügig**: die Python-Importe des Job-Prozesses kommen vom Repo unter `/mnt/c` (9p-Dateisystem) und brauchen im Kaltstart zweistellige Sekunden. Mit OpenCV wird es eher langsamer. Nicht senken.
- **`data/` liegt via `DATA_DIR` auf ext4 im WSL-Home, nie auf `/mnt/c`** (`core/src/squadvector_core/config.py:12` wirft bei `/mnt/*`). Ein 8-GB-Upload über 9p wäre sonst quälend langsam.
- **`data/` liegt ausserhalb des Repos**, deshalb braucht `data/cv/` keinen `.gitignore`-Eintrag. Nicht "vorsorglich" einen hinzufügen.
- **Die globale Snapshot-Invalidierung** in `web/src/app/providers.tsx:16-46` vergleicht `meta.snapshot_id` jeder Response. Vision-Responses müssen ihn mitliefern.
- **`web/AGENTS.md` warnt ausdrücklich:** *"This is NOT the Next.js you know … Read `node_modules/next/dist/docs/` before writing any code."* Next.js 16.2 mit App Router und Turbopack. Vor der ersten Zeile Frontend-Code lesen.
- **Es gibt keinen Lint- und keinen Typecheck-Befehl** im Repo. Kein ruff, kein mypy, kein eslint. Der einzige automatische Gate ist `next build` (implizit `tsc`) plus `check-drift.sh`. Nicht eigenmächtig Tooling einführen.
- **`sources` im `JobStatus` ist ein generischer Fortschritts-Kanal**, nicht auf Scraping-Quellen beschränkt. Der Preflight kann ihn nutzen, muss aber nicht — die Phasen reichen.

### Referenzvideo: was der Preflight aushalten muss

Aus `studie/implementation-artifacts/beschaffung-referenzvideo-goalgebra-vision.md`:
- SoccerTrack v2, Spiel 117092, 1. Halbzeit. Auszug 20:00-38:00, 27.000 Frames, **3840×1906, 25 fps, 2,78 GB, MP4/H.264**.
- **Gestitchtes 2-3-Kamera-Panorama (BePro), kein Einzel-Pinhole.** Seitenverhältnis ~2:1.
- Universitätsspiele in Japan, Tag- und Nachtbedingungen, keine Profi-Broadcast-Optik.

Daraus folgt für die Umsetzung: **keine Prüfung auf Seitenverhältnis, Auflösung oder Einzelkamera-Geometrie.** Ein Preflight, der auf 16:9 oder auf Pinhole-Annahmen prüft, würde das eigene Referenzvideo ablehnen und damit SM-V1 aus der PRD brechen (*"Ein versioniertes Referenzvideo durchläuft Upload, Preflight, ... vollständig"*). Geprüft werden ausschliesslich die beiden in AC-3 genannten Kriterien: Feldlinien-Dichte und Probe-Homographie.

Die Grenzen in `configs/domain.yaml` sind bereits so gesetzt, dass der Auszug passt (8 GB > 2,78 GB, 130 min > 18 min). Das Vollvideo mit 6,7 GB / 44,9 min passt ebenfalls.

### Erkenntnisse aus Epic 10 (letzte abgeschlossene Arbeit)

Aus `spec-10-1-beobachtbarer-backfill.md` und den Commits `bbfa492`, `68df4f2`, `1a9d556`:
- Die Kombination `JobRunner` plus `pipeline_lock` plus `phase_callback` hat sich als tragfähig erwiesen und wurde in 10.1 für den Backfill unverändert wiederverwendet. Der Preflight ist der dritte Konsument desselben Musters. Kein neuer Mechanismus.
- Resume-Fähigkeit und Zwischenstands-Persistenz waren in 10.1 der aufwendigste Teil. Der Preflight braucht das **nicht**: er ist kurz und wird bei Abbruch einfach neu gestartet. Nicht spekulativ Resume einbauen.
- Deutsche Klartext-Gründe im Job-Log und in `status.message` haben sich als das Nutzererlebnis-tragende Detail erwiesen. Gleiche Sorgfalt hier.

---

## Project Structure Notes

Neue Dateien und ihre Orte, alle konform zum Structural Seed der Architektur:

```
core/src/squadvector_core/vision.py                    NEU  Config-Loader, IDs, Pfade
core/src/squadvector_core/userstore.py                 UPDATE  Migration 3, cv_analysen
core/src/squadvector_core/jobs.py                      UPDATE  Lock-Domänen
core/tests/test_vision.py                              NEU
core/tests/test_userstore.py                           UPDATE

pipeline/src/squadvector_pipeline/vision/__init__.py   NEU
pipeline/src/squadvector_pipeline/vision/preflight.py  NEU  Preflight-Job
pipeline/src/squadvector_pipeline/jobs/__init__.py     UPDATE  domain-Parameter
pipeline/src/squadvector_pipeline/cli.py               UPDATE  cv-preflight
pipeline/pyproject.toml                                UPDATE  opencv-python-headless, numpy
pipeline/tests/test_vision_preflight.py                NEU

api/src/squadvector_api/main.py                        UPDATE  5 Endpunkte, Vision-Modelle
api/pyproject.toml                                     UPDATE  python-multipart
api/tests/test_vision_api.py                           NEU

web/src/lib/api/use-vision.ts                          NEU
web/src/app/video-analyse/page.tsx                     UPDATE  ersetzt den Stub
web/src/lib/api/types.gen.ts                           GENERIERT  npm run codegen

configs/domain.yaml                                    UPDATE  vision.preflight
```

Laufzeit-Layout, das diese Story anlegt:

```
data/cv/<analyse-id>/
  input/original<endung>     Story 8.1, Name sanitisiert (E-6)
  preflight/befund.json      Story 8.1
  tracks/                    Story 8.2, hier nur als leeres Gerüst angelegt
  calibration/               Story 8.3
  metrics/                   Story 8.3
  quality/                   Story 8.3
  replay/                    Story 8.4
  manifest.json              Story 8.1 legt {} an, Story 8.2 füllt den Inhalt
data/jobs/.vision.lock
data/jobs/.snapshot.lock     umbenannt aus .lock
```

Die leeren Unterordner werden beim Upload mit angelegt, weil AC-3 die Struktur wörtlich fordert. `manifest.json` entsteht ebenfalls beim Upload mit dem Inhalt `{}`; Modelle, Lizenzen, Parameter und Input-Hash trägt Story 8.2 nach (AD-13).

---

## Offene Punkte (nach Umsetzung zu entscheiden, kein Blocker für diese Story)

- **O-1 Sidebar-Drift.** UX-DR2 und EXPERIENCE.md (beide final, 2026-07-15) fordern Label "Vision" an Position 3 von 7, in der Reihenfolge Vorhersagen · Spiele · Vision · Spieler · Vergleich · Vereins-Fit · Daten. Der Code hat "Video-Analyse" an Position 6 und Spiele vor Vorhersagen. Die Forecast-first-Reihenfolge gehört zu Story 5.3 ("Forecast-first Übersicht und Standardroute"), deshalb wird die Sidebar hier **nicht** angefasst. Route `/video-analyse` bleibt. Nach Epic 5 in einem Zug korrigieren.
- **O-2 Referenzvideo-Versionierung.** 2,78 GB passen nicht in kostenloses GitHub-LFS. Die Beschaffungsnotiz nennt zwei Optionen (Annotationen plus Skript plus Checksums versionieren, oder kleiner re-encoden). Gate B (Story 8.5) braucht eine Entscheidung, 8.1 nicht.
- **O-3 Addendum-Widerspruch.** `prds/.../addendum.md:21` nennt als CV-Datenpfad noch "YOLO-Klasse Detektion". `docs/datengrundlage-und-rechtslage.md:223` und die Beschaffungsnotiz sind neuer und favorisieren RT-DETR plus ByteTrack (Apache/MIT statt AGPL). Der Widerspruch gehört vor Story 8.2 aufgelöst, nicht hier — 8.1 ist per AC ausdrücklich modellfrei.
- **O-4 Homographie-Kriterium neu konstruieren (verschärft nach T-9 am 2026-07-20).** Ursprünglich als "Schwellen einmal nachziehen" gedacht. Die erste echte Messung zeigt einen härteren Befund: die Trefferquote des Referenzvideos (13 %) liegt **unter** der Zufallserwartung (14 %), das Kriterium trennt nichts. Eine reine Schwellen-Anpassung reicht deshalb nicht. Drei Ansätze, kombinierbar:
  1. **Toleranz senken.** 5,0 m → etwa 2,0 m drückt die Zufallsquote auf rund 2,4 %. Billigster Eingriff, aber allein löst er das Dichteproblem nicht: bei 1601 Schnittpunkten bleiben auch 2,4 % noch 38 Zufallstreffer.
  2. **Landmarken eindeutig zuordnen.** Jede der ~30 Landmarken zählt höchstens einmal (bipartites Matching statt Nächster-Nachbar). Deckelt die Trefferzahl bei 30 und macht die Schwelle wieder interpretierbar.
  3. **Gegen den Zufall normieren.** Nicht die absolute Trefferzahl bewerten, sondern den Überschuss über die für dieses Bild erwartete Zufallsquote. Robust gegen Auflösung und Punktdichte, aber der teuerste Umbau und erklärungsbedürftig im Befund-Text.
  Empfehlung: 2 plus 1, dann gegen beide vorhandenen Läufe (Panorama und synthetische Fixture) nachmessen. Fällt das Kriterium danach immer noch nicht trennscharf aus, ist die ehrlichere Konsequenz, es zu streichen und den Preflight auf das Feldlinien-Kriterium zu stützen, statt eine Scheinmessung im Befund stehen zu lassen. Die Entscheidung gehört vor Story 8.3A, weil dort die echte Kalibrierung aufsetzt.

---

## References

- Story-Text und Acceptance Criteria: `studie/planning-artifacts/epics.md#Epic 8 · Story 8.1` (Zeilen 2112-2159)
- Architecture Requirements AR-5, AR-6, AR-7, AR-10, AR-11, AR-13, AR-14, AR-15, AR-17, AR-22: `studie/planning-artifacts/epics.md#Architecture Requirements` (Zeilen 171-188)
- Design-Rules UX-DR3, UX-DR6, UX-DR14, UX-DR15, UX-DR16, UX-DR20, UX-DR21: `studie/planning-artifacts/epics.md#Design-Rules` (Zeilen 200-240)
- AD-3, AD-4, AD-6, AD-7, AD-9, AD-10, AD-11, AD-13, Consistency Conventions, Structural Seed: `studie/planning-artifacts/architecture/architecture-wbs_final_project-2026-07-10/ARCHITECTURE-SPINE.md`
- FR-40 bis FR-43, NFR-1, NFR-3, NFR-4, NFR-6, NFR-7, SM-V1 bis SM-V3: `studie/planning-artifacts/prds/prd-wbs_final_project-2026-07-10/prd.md#4.10 CV-Videoanalyse`, `#6 Übergreifende NFRs`, `#9 Qualitätsziele`
- IA, State Patterns, Component Patterns, Accessibility Floor, UJ-3: `studie/planning-artifacts/ux-designs/ux-wbs_final_project-2026-07-10/EXPERIENCE.md`
- Token, Panel, Gapbox, Kontrast-Regeln: `studie/planning-artifacts/ux-designs/ux-wbs_final_project-2026-07-10/DESIGN.md`
- Visuelle Vorlage: `studie/planning-artifacts/ux-designs/ux-wbs_final_project-2026-07-10/mockups/key-video-analyse.html` (Stage 1)
- Referenzvideo, Lizenzen, Panorama-Abweichung: `studie/implementation-artifacts/beschaffung-referenzvideo-goalgebra-vision.md`
- Eingefrorene Vision-Schwellen: `configs/domain.yaml` (Zeilen 518-550)

---

## Dev Agent Record

### Agent Model Used

modell-4-8[1m] (Umsetzungs-Schritt, 2026-07-19)

### Debug Log References

- `uv run --package squadvector_core pytest core/` — 119 passed
- `uv run --package squadvector_pipeline pytest pipeline/` — 518 passed
- `uv run --package squadvector_api pytest api/` — 185 passed
- `cd web && npm run build` — Drift-Check und TypeScript grün, 11 Routen gebaut

### Completion Notes List

**Umgesetzt:** T-1 bis T-8 vollständig, T-9 blockiert (siehe unten), T-10 ist
per Definition kein Task des unattended Laufs.

**Korrektur am Homographie-Kriterium während T-9.** Der erste CLI-Lauf gegen ein
perfekt gezeichnetes Feld lieferte 4,67 m mittleren Reprojektionsfehler bei
Schwelle 5,0 — verdächtig knapp. Ursache: die erste Fassung mittelte über *alle*
projizierten Schnittpunkte. Schnittpunkte verlängerter Linien liegen aber oft weit
außerhalb des Feldes und ziehen den Mittelwert auch bei einwandfreier Geometrie
nach oben, ein leicht schlechteres Video wäre grundlos durchgefallen. Die Story
formuliert es genauer: *"Erfolgreich, wenn mindestens `homographie_min_treffer`
Korrespondenzen halten"*. Jetzt zählen nur Punkte innerhalb der Toleranz als
Treffer, und der gemeldete Fehler ist deren Mittelwert. Derselbe Lauf danach:
0,2 m bei 14 Treffern. Das Kriterium ist damit die Trefferzahl, der Fehlerwert
liegt per Konstruktion unter der Toleranz.

**T-9 ausgeführt (2026-07-20): Referenzvideo besteht den Check, aber das
Homographie-Kriterium ist wertlos.**

Gelaufen gegen das Vollvideo der 1. Halbzeit (`117092_panorama_1st_half.mp4`,
6.687.957.167 Bytes, 2695 s, MP4, 3840×1906), kopiert nach
`$DATA_DIR/cv/<analyse-id>/input/original.mp4`. Die Grenzprüfung passiert wie
erwartet: 6,7 GB < 8 GB, 44,9 Min < 130 Min, Container `mov,mp4,m4a,...`. Kopie
über 9p 2:10 Min, Preflight selbst 3 s.

```
→ status.json: succeeded, phase "abgeschlossen"
→ preflight/befund.json:
{
  "geeignet": true,
  "geprueft_utc": "2026-07-20T08:04:53.761037+00:00",
  "kriterien": [
    {"name": "feldlinien",  "erfuellt": true, "gemessen": 12,  "schwelle": 8,
     "einheit": "Frames mit ausreichend Feldlinien",
     "erklaerung": "12 von 12 Stichproben-Frames zeigen mindestens 6 Feldlinien, nötig sind 8."},
    {"name": "homographie", "erfuellt": true, "gemessen": 3.1, "schwelle": 5.0,
     "einheit": "Meter mittlerer Reprojektionsfehler",
     "erklaerung": "Eine Probe-Homographie ließ sich fitten: 202 Schnittpunkte passen
                    im Mittel auf 3.1 m genau auf Feld-Landmarken."}
  ]
}
```

**202 Treffer gegen eine Schwelle von 4 sind kein gutes Zeichen, sondern ein
Alarmsignal.** Nachgemessen mit denselben Preflight-Funktionen auf demselben
besten Frame:

| Größe | Wert |
|---|---|
| Linien-Segmente im besten Frame | 112 |
| Schnittpunkte gesamt | 1601 |
| davon Treffer (≤ 5,0 m) | 202 = **13 %** |
| Trefferquote gleichverteilter Zufallspunkte im Feld, gleiche Toleranz | **14 %** |

Die gemessene Trefferquote liegt **unter** der Zufallserwartung. Das Kriterium
trennt bei diesem Video also nichts: 5 m Toleranz um ~30 Landmarken decken rund
ein Siebtel der Feldfläche ab, und bei 1601 Schnittpunkten reißt allein die
Punktdichte jede absolute Schwelle. Gemessen wird faktisch "es gibt viele
Linien-Schnittpunkte" — und genau das misst bereits das Feldlinien-Kriterium.

Der Code tut damit exakt, was AC-3 und T-4.4 beschreiben; der Mangel steckt in der
Konstruktion des Kriteriums, nicht in seiner Umsetzung. Sichtbar wird er erst an
echtem hochaufgelöstem Material — bei der synthetischen Fixture (960×640, 14
Schnittpunkte) fällt er nicht auf. Genau dafür war T-9 da.

Bewusst **nicht** eigenmächtig repariert: die Story steht auf `review`, und eine
Neukonstruktion des Kriteriums ist Design-Arbeit, keine Nachjustierung. Siehe das
verschärfte O-4 mit den drei Ansätzen.

**Was T-9 trotzdem belegt:** CLI, Job-Rahmen, Vision-Lock, atomarer Befund-Schreiber
und die Grenzprüfung laufen Ende-zu-Ende gegen ein 6,7-GB-Panorama. Das
Feldlinien-Kriterium ist mit 12/12 sauber erfüllt und trägt die Eignungs-Aussage
allein.

**Liegengebliebenes Artefakt:** `$DATA_DIR/cv/20260720T080222Z_8c5f29/` (6,7 GB)
existiert ohne Zeile in `app.db` — es entstand über die CLI, nicht über den Upload.
Für die UI-Abnahme (T-10) wird es nicht gebraucht, dort lädt der Browser die Datei
aus Windows. Kann gelöscht werden.

**Ersatz-Verifikation vom 2026-07-19** (vor Verfügbarkeit des Referenzvideos, gegen
ein selbst erzeugtes 60-s-Video mit perspektivisch gezeichnetem Feld): `geeignet:
true`, Feldlinien 12/12, Homographie 0,2 m bei 14 Treffern. Der Kontrast der beiden
Läufe (14 vs. 202 Treffer bei 0,2 vs. 3,1 m) ist genau der Hinweis auf die
Dichteabhängigkeit.

**Entschieden wie spezifiziert, ohne Neudiskussion:** E-1 (Laufzeit-Config statt
Snapshot-Export, `vision:` wird nicht nach `meta.parameters` gebaut), E-2 (Lock-
Domänen getrennt, alle sechs Alt-Aufrufer laufen per Default auf `.snapshot.lock`),
E-3 (ffprobe statt OpenCV in der API), E-4 (Größen-Cap während des Streamings),
E-6 (Dateiname nie Pfadbestandteil, `--` vor dem ffprobe-Pfad, 507 bei Platzmangel),
E-7 (Reihenfolge Datei → Messung → Zeile → Job).

**Ein zusätzlicher Fundort außerhalb der Task-Liste:** `web/src/app/daten/daten-uebersicht.tsx`
las `meta.parameters.voll` direkt. Durch die additive Union in `ResponseMeta` (E-1)
brach dort der Typecheck. Behoben mit einem `"voll" in metaParameters`-Guard, drei
Zeilen, keine Verhaltensänderung. Ohne das wäre `npm run build` rot geblieben.

**Nicht gebaut (E-8, unverändert gültig):** kein Voll-Lauf, keine Detektion, keine
Produktions-Kalibrierung, keine Ergebnisansicht, kein Sidebar-Umbau (O-1).

### File List

**Neu**

- `core/src/squadvector_core/vision.py`
- `core/tests/test_vision.py`
- `pipeline/src/squadvector_pipeline/vision/__init__.py`
- `pipeline/src/squadvector_pipeline/vision/preflight.py`
- `pipeline/tests/test_vision_preflight.py`
- `api/tests/test_vision_api.py`
- `web/src/lib/api/use-vision.ts`
- `web/src/app/video-analyse/analysen.tsx`
- `web/src/app/api/vision/upload/route.ts` (Streaming-Weiterleitung, T-11)
- `.env.example` — `SQUADVECTOR_API_PORT` dokumentiert

**Geändert**

- `configs/domain.yaml` — `vision.preflight`-Block, Kommentar auf E-1 umgeschrieben
- `core/src/squadvector_core/jobs.py` — Lock-Domänen (`lock_filename`, `lock_owner_filename`, `probe_lock_owner(domain=)`)
- `core/src/squadvector_core/userstore.py` — Migration 3, `cv_analysen`, Zustands-Übergänge, Zugriffsfunktionen
- `core/tests/test_jobs.py` — Lock-Owner-Dateiname
- `core/tests/test_userstore.py` — CV-Analysen-Tests (Migration v2→v3, Übergänge, Löschen)
- `pipeline/src/squadvector_pipeline/jobs/__init__.py` — `domain`-Parameter, Alt-Lock-Aufräumen
- `pipeline/src/squadvector_pipeline/cli.py` — Subkommando `cv-preflight`
- `pipeline/pyproject.toml` — `opencv-python-headless`, `numpy`
- `pipeline/tests/test_jobs_runner.py` — Domänen-Test, Legacy-Aufräumen, unbekannte Domäne
- `pipeline/tests/test_snapshot_build.py` — `.snapshot.lock`
- `api/src/squadvector_api/main.py` — fünf Vision-Endpunkte, `VisionParameters`, `ResponseMeta`-Union
- `api/pyproject.toml` — `python-multipart`
- `api/tests/test_jobs_api.py` — Lock-Owner-Dateiname
- `api/openapi.json` — regeneriert
- `web/src/lib/api/types.gen.ts` — regeneriert
- `web/src/app/video-analyse/page.tsx` — Stub ersetzt
- `web/src/app/daten/daten-uebersicht.tsx` — Union-Guard für `meta.parameters`
- `web/next.config.ts` — Rewrite-Ziel aus `SQUADVECTOR_API_BASE`, Notiz zum Body-Limit
- `scripts/dev.sh` — `SQUADVECTOR_API_PORT`, Docker-Hinweis in der Port-Fehlermeldung
- `README.md` — Port-Konflikt dokumentiert
- `uv.lock` — neue Abhängigkeiten

### Change Log

- 2026-07-19 — Story 8.1 umgesetzt: Video-Upload mit Grenzprüfung an der
  Trust-Boundary, modellfreier Preflight-Job, fünf API-Endpunkte, Frontend
  `/video-analyse`. Lock-Domänen `.snapshot.lock` / `.vision.lock` getrennt,
  Nutzer-Store auf Schema-Version 3 migriert.
- 2026-07-20 — AC-Audit (7 Prüfer, jeder Befund gegengeprüft): 9 bestätigte
  Lücken, keine hoch. Behoben: aria-live sagt Zustandswechsel aus dem Polling
  an (R-1, Barrierefreiheit), 413-Meldung nennt die echte Dateigröße statt des
  Zählerstands (R-2), Längen-Meldung widerspricht sich nicht mehr bei knapper
  Überschreitung (R-3), Zeit-Fallback für Analysen ohne lesbaren Job-Status
  (R-6), plus die fehlenden Tests für den AC-7-Hauptpfad und die
  Größen-Meldung (R-8, R-9). Offen: R-4, R-5, R-7.
- 2026-07-20 — UI-Abnahme deckt den Upload-Transport auf: der `/api/*`-Rewrite
  kappte den Body still bei 10 MiB. Neuer Route Handler
  `web/src/app/api/vision/upload/route.ts` streamt ihn per `node:http` weiter
  (6 MB RSS-Zuwachs statt 6,3 GB). Dabei ebenfalls festgestellt: E-4 ist nicht
  erfüllt, Starlette spoolt die Datei vollständig ins Temp-Verzeichnis, bevor
  der Byte-Zähler greift. Siehe T-11.
- 2026-07-20 — Dev-Start: API-Port über `SQUADVECTOR_API_PORT` wählbar
  (Default 8000), weil der Docker-Container `transfermarkt-api` denselben Port
  belegt. `next.config.ts` und der Server-seitige Titel-Fetch leiten die
  Basis-URL aus derselben Variable ab.
- 2026-07-20 — T-9 gegen das Panorama-Referenzvideo ausgeführt (6,7 GB, 44,9 Min):
  `geeignet: true`, Feldlinien 12/12. Die Nachmessung deckt auf, dass das
  Homographie-Kriterium bei dieser Punktdichte nicht trennscharf ist (13 % Treffer
  gegen 14 % Zufallserwartung). Kein Code geändert, O-4 entsprechend verschärft.
- 2026-07-20 — Zwei-Achsen-Review gegen `6f71b36` (Standards und Spec, jeder
  Befund adversarial gegengeprüft): 25 bestätigte Befunde, alle behoben, dazu
  10 Nachbesserungen aus der Abnahme der Fixes.

  Schwerster Befund: das Homographie-Kriterium konnte per Konstruktion nie
  fehlschlagen. Die vier Ankerpunkte bilden exakt auf die Feldecken ab und
  zählten selbst als Treffer, `homographie_min_treffer: 4` war damit immer
  erfüllt. Die Anker sind jetzt von der Trefferzählung ausgeschlossen, das
  Kriterium kann ein Video tatsächlich ablehnen. Ebenfalls behoben: der
  Frame-Sampler lieferte bei kurzen Videos Duplikate, ein einziger guter Frame
  konnte das Feldlinien-Quorum allein tragen.

  R-7 geschlossen: `_starte_preflight` pollt jetzt wie `post_jobs_refresh` auf
  das erste `status.json` und schreibt bei Timeout einen synthetischen
  `queued`-Status mit echter PID, dazu die Kaltstart-Prüfung über
  `_active_job_id`. R-5 geschlossen, allerdings anders als dort vorgeschlagen:
  wo wirklich gezählt wurde, nennt der Befund Treffer gegen
  `homographie_min_treffer`, wo gar nichts gemessen werden konnte, bleibt
  `gemessen` null und der Text sagt "nicht bewertbar" statt eine Zahl zu
  erfinden (AR-11).

  Lock-Domänen: `_active_job_id` und `GET /api/jobs` filtern jetzt nach
  Job-Typ, ein laufender Eignungs-Check blockiert keinen Forecast-Refresh mehr
  und erscheint auch nicht länger als Daten-Aktualisierung auf der Daten-Seite
  (AD-6, UX-DR20, AR-22).

  Frontend: der Upload nutzt `stream.pipeline` mit Abort-Teardown statt `pipe`,
  ein fehlgeschlagener Poll löscht die Liste nicht mehr, Skeleton statt
  Ladezeile, de-DE-Formatierung der Messwerte und die DESIGN.md-Token statt
  kopierter Arbitrary Values.

  Sechs neue Tests, darunter ein mutationsgeprüfter Test für die 413-Meldung:
  die Rückmutation auf den Abbruch-Zähler färbt ihn rot. Stand danach: 840
  Tests grün, `tsc` und Drift-Check sauber.

  Offen bleibt R-4 und der Rest von E-4, siehe `deferred-work.md`.
