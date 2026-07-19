# Sprint Change Proposal: Vision-first (2026-07-19)

Status: freigegeben durch Robin am 2026-07-19, Edits umgesetzt
Ausloeser: Prioritaets-Entscheidung des Product Owners (Robin), 2026-07-19
Vorgaenger: sprint-change-proposal-2026-07-15.md (Forecast-first), wird in der Baureihenfolge revidiert, nicht in den Inhalten

## 1. Issue Summary

Robin priorisiert um: Goalgebra Vision (Epic 8) wird zuerst gebaut, Goalgebra Forecast (Epic 5) folgt nachrangig, wenn Zeit bleibt. Kein Story-Trigger, sondern ein strategischer Pivot. Beguenstigende Faktenlage: die komplette Epic-8-Beschaffung ist seit 2026-07-16 abgeschlossen und verifiziert (Referenzvideo SoccerTrack v2 mit Ground-Truth-Annotationen, versionierbarer Auszug, Machbarkeits-Smoke-Test mit vortrainiertem Detector gruen, GPU vorhanden), waehrend Epic 5 noch vier offene Vorentscheidungen hat (geparkt in entscheidungsvorlage-epic5-2026-07-19.md).

## 2. Impact Analysis

**Epics:** Kein Epic aendert Scope oder Acceptance Criteria. Es aendert sich ausschliesslich die Ausfuehrungsreihenfolge und der Pflicht-Status:
- Epic 8 wird erstes umzusetzendes Epic. Gate B bleibt unveraendert Pflicht (Praktikumsstrang).
- Epic 5 verliert den Status "naechstes umzusetzendes Epic". Gate A bleibt inhaltlich unveraendert definiert, wird aber nachrangig.
- Story 9.1 (Forecast Review Package) haengt inhaltlich an Epic 5 und wandert mit.
- Epics 3, 4, 6, 7 und Stories 9.2/9.3 behalten ihre relative Reihenfolge hinter dem Forecast-Block.
- Abhaengigkeits-Check: Epic 8 haengt laut Epics-Doku nur an Epics 1/2 (beide done) und gemeinsamen Visualisierungsprimitiven, nutzt .vision.lock, schreibt nur unter data/cv/ und darf Forecast weder blockieren noch degradieren (AD-13). Das Vorziehen verletzt keine Abhaengigkeit.

**Architektur-Spine:** Keine Aenderung noetig. Die Forecast-first Serving-Praezisierung (Z.101, /vorhersagen als Standardroute) ist an Gate A gebunden und bleibt korrekt: vor Gate A bleibt die heutige Standardroute bestehen. AD-13-Isolation deckt Vision-first bereits ab.

**UX-Artefakte:** Keine Aenderung noetig, Startrouten-Wechsel ist Gate-A-gebunden.

**PRD:** Abschnitt 8 (Umfangs- und Baureihenfolge) muss umgestellt werden, Abschnitt 9 (Qualitaetsgates) bleibt unveraendert.

**Sonstige Artefakte:** sprint-status.yaml (Reihenfolge-Kommentar), epics.md (Frontmatter executionOrder, Reihenfolge-Absatz, Hinweise Epic 5/8).

**Folge-Punkt ohne sofortige Aenderung:** Stories 9.2/9.3 (finales README, Demo-Video) referenzieren Forecast-Inhalte (FR-50). Solange Epic 5 nur nachrangig und nicht gestrichen ist, bleiben ihre ACs unveraendert. Faellt Epic 5 am Ende tatsaechlich weg, braucht es dann eine kleine Folge-Korrektur an 9.2/9.3.

## 3. Recommended Approach

**Direct Adjustment** (Aufwand niedrig, Risiko niedrig): reine Umsortierung plus Status-Saetze, keine Story-Inhalte, kein Rollback, keine MVP-Neudefinition. Empfohlene neue Reihenfolge:

Epics 1 → 2 → 10 (done) → **Epic 8 (Gate B, Pflicht)** → Epic 5 → Story 9.1 → Epic 3 → Epic 4 → Stufe [Epic 6, Story 7.1, Story 7.2] → Stories 7.3/7.4 → Stories 9.2/9.3

Epic 5 bleibt direkt hinter Epic 8 als naechst-priorisierter Block. Verbindlich ist der Abschluss von Epic 8, alles Nachfolgende ist nachrangiger Ausbau. Die geparkte Entscheidungsvorlage (D1 bis D4) wird erst bei Wiederaufnahme von Epic 5 abgenommen.

**Neue Vor-Loop-Blocker (vor create-story fuer Epic 8 einzufrieren):**
1. Auswahl-Gate vor Story 8.2: mindestens zwei lizenzzulaessige Detector/Tracker-Kandidaten benennen und die Muss-Schwellen vorab in configs/domain.yaml einfrieren (Kandidatenliste und Lizenztabelle liegen in beschaffung-referenzvideo-goalgebra-vision.md).
2. Story 8.1: Entscheidung zur Versionierung des Referenzvideo-Auszugs (Annotationen gzipped plus reproduzierbarer Schnitt aus gepinnten Quellen versus kleiner re-encodetes Video in Git LFS) sowie Upload-Grenzen (Format, Groesse, Laenge) in configs/domain.yaml.
3. Story 8.3: die dokumentierte Abweichung Panorama-Homographie (gestitchtes 2-3-Kamera-Panorama statt Einzel-Pinhole) in den Story-Kontext aufnehmen.

## 4. Detailed Change Proposals

### 4.1 epics.md, Frontmatter executionOrder

ALT:
```yaml
executionOrder:
  - [epic-1]
  - [epic-2]
  - [epic-10]
  - [epic-5]
  - [story-9.1]
  - [epic-8]
  - [epic-3]
```
NEU:
```yaml
executionOrder:
  - [epic-1]
  - [epic-2]
  - [epic-10]
  - [epic-8]
  - [epic-5]
  - [story-9.1]
  - [epic-3]
```
(Rest unveraendert.)

### 4.2 epics.md, Overview-Absatz

ALT: "Die Kurskorrektur vom 2026-07-15 ist bindend: Goalgebra Forecast bildet das MVP, Goalgebra Vision bleibt ein vollständiger und verpflichtender Praktikumsstrang, Goalgebra Scout folgt Post-MVP."
NEU: "Die Kurskorrekturen vom 2026-07-15 und 2026-07-19 sind bindend: Goalgebra Vision ist der zuerst umzusetzende, vollständige und verpflichtende Praktikumsstrang, Goalgebra Forecast folgt nachrangig, Goalgebra Scout danach."

### 4.3 epics.md, Verbindliche Ausfuehrungsreihenfolge (Z.41)

ALT: "Epics 1 → 2 → 10 (**done**) → Epic 5 → Story 9.1 → Epic 8 → Epic 3 → ..."
NEU: "Epics 1 → 2 → 10 (**done**) → Epic 8 → Epic 5 → Story 9.1 → Epic 3 → ... Verbindlich ist der Abschluss von Epic 8 (Gate B); alle nachfolgenden Einträge sind nachrangiger Ausbau."

### 4.4 epics.md, Epic-5-Hinweise

ALT: "Nächstes umzusetzendes Epic und Gate A."
NEU: "Gate A; nachrangig nach Epic 8 (Kurskorrektur 2026-07-19). Vor Story-Start ist die Entscheidungsvorlage entscheidungsvorlage-epic5-2026-07-19.md abzunehmen und einzufrieren."

### 4.5 epics.md, Epic-8-Hinweise

ALT: "Gate B direkt nach Story 9.1; vollständiger Pflichtumfang."
NEU: "Gate B; erstes umzusetzendes Epic (Kurskorrektur 2026-07-19), vollständiger Pflichtumfang. Referenzvideo-Beschaffung abgeschlossen, siehe implementation-artifacts/beschaffung-referenzvideo-goalgebra-vision.md."

### 4.6 epics.md, Epic-9-Hinweise

ALT: "**Gate 9A – Forecast Review Package** ist Story 9.1 direkt nach Epic 5."
NEU: "**Gate 9A – Forecast Review Package** ist Story 9.1 direkt nach Epic 5 (nachrangig gemäß Kurskorrektur 2026-07-19)."

### 4.7 PRD Abschnitt 8, Einleitung

ALT: "Goalgebra Forecast liefert den ersten Produktwert; Goalgebra Vision bleibt als vollständiger Praktikumsstrang verpflichtend."
NEU: "Goalgebra Vision wird als vollständiger, verpflichtender Praktikumsstrang zuerst gebaut; Goalgebra Forecast folgt nachrangig, wenn die Timebox es zulässt."

### 4.8 PRD Abschnitt 8.1, Baureihenfolge

ALT (Punkte 2 bis 4):
2. Gate A – Goalgebra Forecast MVP (Epic 5)
3. Frühes Forecast-Showcase (Story 9.1)
4. Gate B – Goalgebra Vision (Epic 8)

NEU (Punkte 2 bis 4):
2. **Gate B – Goalgebra Vision:** vollständiger verpflichtender Praktikumsstrang (Epic 8).
3. **Gate A – Goalgebra Forecast MVP:** Modell, Feature-Cutoffs, Ledger, Evaluation, Forecast-Startseite und Match-Integration (Epic 5), nachrangig.
4. Frühes Forecast-Showcase mit reproduzierbarem Quickstart und Review-Paket (Story 9.1), direkt nach Epic 5.

### 4.9 sprint-status.yaml, Reihenfolge-Kommentar

ALT:
```
  # Verbindliche Ausführungsreihenfolge ab 2026-07-15:
  # done 1 -> done 2 -> done 10 -> 5 -> 9.1 -> 8 -> 3 -> 4 -> 7.1 -> 7.2 -> 6 -> 7.3/7.4 -> 9.2/9.3
  # Gate A = Epic 5 Goalgebra Forecast MVP; Gate B = Epic 8 Goalgebra Vision (verpflichtender Praktikumsstrang)
```
NEU:
```
  # Verbindliche Ausführungsreihenfolge ab 2026-07-19 (Vision-first):
  # done 1 -> done 2 -> done 10 -> 8 -> 5 -> 9.1 -> 3 -> 4 -> 7.1 -> 7.2 -> 6 -> 7.3/7.4 -> 9.2/9.3
  # Gate B = Epic 8 Goalgebra Vision (verpflichtender Praktikumsstrang, zuerst); Gate A = Epic 5 Goalgebra Forecast MVP (nachrangig)
```
Plus last_updated auf "2026-07-19 (Vision-first Kurskorrektur freigegeben)".

## 5. Implementation Handoff

Scope-Klassifikation: **Moderate** (Backlog-Reorganisation, keine Neuplanung). Ausfuehrung der Edits direkt nach Freigabe in dieser Session. Danach:
1. Vor-Loop-Blocker Epic 8 mit Robin einfrieren (Auswahl-Gate-Kandidaten und Schwellen, Auszug-Versionierung, Upload-Grenzen).
2. create-story fuer Story 8.1 in frischem Kontext, dann Umsetzungs-Lauf.

Erfolgskriterien: executionOrder, Reihenfolge-Absatz, PRD 8.1 und sprint-status.yaml sind konsistent Vision-first, kein Epic-Inhalt veraendert, Entscheidungsvorlage Epic 5 bleibt geparkt referenziert.
