# Ledger-Triage, Stand 2026-07-29

Ersatz für einen `Ledger-Sweep`-Lauf, der hier nicht ausführbar ist (Gründe in
Abschnitt 1). Gegenstand ist `deferred-work.md` mit **62 offenen Einträgen**:
61 im Alt-Format `- source_spec:` und einer im DW-Format (`DW-1`).

Jeder Eintrag steht in genau einer Kategorie.

---

## 1. Warum der Sweep-Skill nicht gelaufen ist

Zwei unabhängige Blocker, beide gemessen:

1. **`LOOP_MODE` ist leer.** Schritt 0 des Skills verlangt den Wert `1` und
   beendet den Zug sonst. Ein Umsetzungs-Lauf-Orchestrator ist im Repo nicht
   installiert, unter `.werkzeug/skills/` liegen nur `Eskalations-Aufloesung`,
   `Werkzeug-Setup` und `Ledger-Sweep`, kein Runner.
2. **Das Ledger ist im Alt-Format.** Schritt 1 erkennt ausschließlich
   `### DW-<n>:`-Blöcke mit `status: open`. Davon gibt es genau einen. Ein
   regulärer Sweep hätte also 61 von 62 Einträgen nicht gesehen und ein leeres
   Ergebnis für sauber gehalten. Der Migrationsmodus (`--migrate`) braucht
   ebenfalls `LOOP_MODE=1` plus einen Manifest-Pfad aus einem Loop-Lauf.

Die Umgebungsvariable wurde nicht gesetzt. Der Guard ist genau für diesen Fall da.

---

## 2. Der Befund, der die halbe Triage erledigt

**Seit dem 2026-07-28 wurde kein Produktionscode mehr geändert.** Letzter Commit
mit Quelldateien ist `6546025` (Story 8.10). Die drei Commits danach (`88853fc`,
`5cab811`, `f380e99`) fassen ausschließlich `studie/` an, 18 Dateien und
11.055 Zeilen, alles Artefakte und eigenständige Messskripte.

Alle Einträge aus Code-Reviews vom 2026-07-26 bis 2026-07-28 sind damit **per
Konstruktion offen**. Stichprobenartig gegengeprüft und bestätigt:

| Eintrag | Prüfung | Ergebnis |
|---|---|---|
| `_zahl` lässt `nan`/`inf` durch | `core/src/squadvector_core/vision.py:326-332` | offen, kein `isfinite` |
| Fünf Nachtrainings-Schlüssel ohne Obergrenze | dieselbe Signatur, kein `maximum` | offen |
| `_track_degradiert` ohne `isfinite` | `api/src/squadvector_api/main.py:4587-4593` | offen |
| Kein Lint, kein Typecheck | kein `ruff`/`mypy` in den `pyproject.toml`, kein `lint`/`typecheck`/`test` in `web/package.json` | offen |
| Typografie-Rampe in px | 32 px-Vorkommen in `web/src/app/globals.css` | offen |

---

## 3. Partition

### 3.1 already_resolved (1)

- **Kandidaten-Recall der Ball-Sonde ist noch nicht gemessen**
  (`source_spec: ball-ground-truth-aus-bas.md`).
  Beleg der Auflösung: `befund-ball-kandidaten-recall-2026-07-29.md` und
  `ball-kandidaten-recall.json`, Commit `f380e99`. Recall 0,909 exakt und 0,932
  über alle 370 Kontakte bei 50 px, kein Ground-Truth-Frame ohne Kandidaten.
  Das Ledger trägt bereits einen Nachfolge-Eintrag mit dem Ergebnis, der offene
  Eintrag ist damit ein Duplikat und wird geschlossen.

### 3.2 decisions (5, alle für Robin)

Vier davon gehören in denselben Correct Course, der ohnehin ansteht.

1. **"erklärt ohne Rest"** in `befunde-kalibrierung-out-of-sample-2026-07-28.md:91`
   ist gemessen falsch. Die Kalibrierung erklärt rund ein Sechstel der Lücke.
2. **`befunde-cv-genauigkeit-2026-07-26.md:42`** nennt 16 Dateien mit 4096x1080.
   Gemessen sind es 14, dazu 2x 4096x1084, 2x 3840x1504 und 2x 3840x1906, also
   vier Formate statt zwei.
3. **`configs/domain.yaml:627-628`** schreibt der 4x2-Kachel das Seitenverhältnis
   1.01 zu. Das gehört zu 3840x1906. Auf 4096x1080 sind es 1,725 und 1,916.
4. **FR-42 und FR-43** (`prd.md:394` und `prd.md:399`). FR-42 sagt, Event-Metriken
   unterlägen "derselben Regel" wie die physischen, implementiert hängen sie an
   `heuristik_guete.ball_praezision` statt an der Track-Abdeckung. FR-43 verspricht
   eine sichtbare Ballbesitz-Änderung nach manueller Team-Korrektur, die die API
   bei unbelegter Ball-Genauigkeit gerade verweigert. Beide Ledger-Einträge sind
   ausdrücklich mit "fällig beim nächsten Correct Course zu Epic 8" markiert.
5. **Manuelle Ball-Ground-Truth über eine Frame-Stichprobe**
   (`source_spec: spec-8-10`). Der Eintrag ist überholt: eine Ground-Truth über
   370 Ballkontakte liegt seit dem 2026-07-29 vor. Offen bleibt nur noch, ob eine
   Annotation über Flugphasen nachgezogen wird. Der Eintrag gehört neu gefasst,
   nicht geschlossen.

### 3.3 bundles, buildable now (2)

- **`numerische-guards-an-der-config-grenze`** (3 Einträge).
  `math.isfinite` in `core.vision._zahl`, `maximum`-Parameter für die fünf
  wahrscheinlichkeitswertigen `vision.nachtraining`-Schlüssel und `math.isfinite`
  in `_track_degradiert`. Alle drei sind dieselbe Klasse (Zahl-Validierung an
  einer Vertrauensgrenze), liegen in zwei Dateien und haben in
  `core/tests/test_vision.py` ein fertiges Ablehnungs-Test-Muster. Zusätzlich
  gehört `augment_spiegeln_anteil: 0.0` konfigurierbar gemacht, heute prüft
  derselbe `_zahl`-Aufruf exklusiv gegen 0.
- **`auswahl-gate-config-strenge`** (1 Eintrag).
  Unbekannte Schlüssel in `vision.auswahl_gate.muss_schwellen` ablehnen, statt
  sie still fallen zu lassen.

### 3.4 blocked (46)

Kein Eintrag dieser Gruppe ist heute sinnvoll baubar, jeder nennt seinen Blocker
selbst:

| Blocker | Einträge | Anmerkung |
|---|---|---|
| Nächster Nachtrainings-Versuch | 9 | Story 8.9 ist gestrichen, 8.8 hat das Gate gerissen. Ohne Detektor-Recall über 0,80 ist die ganze Gruppe gegenstandslos. |
| Nächster Sonden-Lauf | 8 | Genau diese Gruppe entsperrt der Selektor-Lauf. Siehe Abschnitt 4. |
| Nächster Voll-Lauf unter `data/cv/` | 7 | Vorher-Nachher-Messung der 8.6-Änderung, Ball-Fehlfund-Vergleich. |
| Kalibrier-Arbeit (Entzerrung, Streifenzahl, Korrespondenzen) | 7 | Eigenständiger Strang, gemessen nicht der Hauptengpass. |
| Story, die das Spalten-Schema ohnehin anfasst | 5 | Intent-Contract von 8.6 verbietet neue Spalten in `TRACK_KENNZAHLEN_SPALTEN`. |
| Echtes, breiteres Zielmaterial | 4 | Annotation bewusst nicht beschafft. |
| Web-Test-Infrastruktur, Epic-3/4-Datenschicht, Sonstiges | 6 | |

### 3.5 skip (9)

Superseded oder an ein Szenario gebunden, das das Projekt ausschließt:

- **Roboflow Universe als Trainingssatz** (1). Vollständig gesichtet, 3.431
  Projekte, kein brauchbarer Satz, dazu belegte Lizenz-Wäsche. Erledigt als Frage.
- **Story 8.9 Wiedervorlage** (1). Dokumentierte Streichung mit benannter
  Bedingung, kein offener Arbeitsposten.
- **Precision/Recall-Böden 0.60/0.55** (1). PO-freigegebene Correct-Course-
  Entscheidung, `keep-open` ohne Aktion.
- **`DW-1`** (1). Follow-up-Review-Empfehlung für eine Story, die `done` ist und
  deren Befunde vollständig als Ledger-Einträge vorliegen. Ohne Code-Änderung an
  8.10 trägt ein zweites Review nichts bei.
- **Transfermarkt-Voll-Scans, Upload-Früh-Abbruch, CC-BY-Verwendungszweck,
  Preflight-Frühwarnung, Alt-Korrektur-Aufräumung** (5). Jeweils an einen
  Auslöser gebunden, der in dieser Timebox nicht eintritt (Volllauf, nicht
  vertrauenswürdiges Netz, fremdlizenziertes Gewicht, wiederholte Neu-Läufe).

---

## 4. Was die Triage für die Reihenfolge heißt

Zwei Dinge, die aus der Partition selbst folgen:

**Erstens.** Von 62 Einträgen sind genau 4 heute baubar, und sie summieren sich
auf zwei kleine Bündel in zwei Dateien. Das Ledger ist kein Arbeitsvorrat, es ist
eine Risiko-Dokumentation. Es rechtfertigt keinen eigenen Sprint.

**Zweitens.** Die größte blockierte Gruppe nach dem Nachtraining hängt am
nächsten Sonden-Lauf. Wer den Selektor baut, fasst ohnehin `run_ball_sonde` an
und kann dabei vier dieser acht Einträge miterledigen, ohne einen zweiten
70-Minuten-Lauf zu bezahlen: den Speicher-Fix (`kandidaten_frames` nur im
belegten Fall füllen), den fehlenden Lauf-Test über einen `cv2.VideoCapture`-Fake,
die drei irreführenden Beschriftungen und die sechs hergeleiteten Schwellen.

Das ist ein Argument für die Zeitbox, nicht gegen sie: derselbe Lauf zahlt auf
zwei Konten ein.

---

## 5. Formatschuld

Das Ledger sollte auf das DW-Format migriert werden, sonst sieht jeder künftige
Sweep weiter nur `DW-1`. Das ist eine mechanische Umformung von 61 Einträgen und
gehört **nicht** in diese Timebox. Als Eintrag festhalten, nach der Abgabe
erledigen.
