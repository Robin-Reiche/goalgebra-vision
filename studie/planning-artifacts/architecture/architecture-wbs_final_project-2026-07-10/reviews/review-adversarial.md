# Adversarial Review — ARCHITECTURE-SPINE.md (SquadVector)

**Geprüftes Artefakt:** `studie/planning-artifacts/architecture/architecture-wbs_final_project-2026-07-10/ARCHITECTURE-SPINE.md`
**Datum:** 2026-07-10
**Linse:** Adversarial. Für jedes Loch werden zwei Baueinheiten eine Ebene tiefer konstruiert, die jede AD buchstabengetreu einhalten und trotzdem inkompatibel bauen. Bewertet als Konsistenz-Vertrag, nicht als Solution-Design-Doku.
**Verdict:** pass_mit_fixes

Der Spine ist als Vertrag stark: das Drei-Stationen-Paradigma, die ID-Anker-Regel, die typisierte Absenz und die Single-Source-Taxonomien schließen die teuersten Klassen von Inkonsistenz. Die gefundenen Löcher liegen fast alle an den Nahtstellen, die der Spine benennt aber nicht scharf genug verriegelt: Pointer-Ownership, Schema-Evolution, das Zeitmodell der Prognosen und der Nutzer-Store als geteilte Datei zweier Prozesse. Fünf Löcher sind high, keins ist paradigmen-brechend. Alle sind mit je einer schärferen Regel schließbar, bevor die ersten Baustufen parallel starten.

---

## High

### F1 — `active.json` hat zwei Schreiber (oder im manuellen Pfad keinen)

**Loch:** AD-2 formuliert den Pointer-Flip passiv ("erst dann wird der Pointer umgesetzt") im Kontext des Pipeline-Builds und seines DQ-Gates. AD-6 sagt "Nach Job-Ende übernimmt die API (Pointer-Wechsel bzw. Nutzer-Store-Eintrag)". AD-6 erlaubt außerdem manuelle CLI-Läufe ohne API.

**Kollisionspaar:**
- *Pipeline-Baustufe (build-CLI):* implementiert den Flip am Ende des Builds. AD-2-treu, denn der Flip folgt dem DQ-Gate, das die Pipeline besitzt, und manuelle Läufe müssen ohne API aktivierbar sein.
- *API-Baustufe (Job-Trigger):* implementiert den Flip beim Erkennen des Job-Endes. AD-6-treu, wörtlich so beschrieben.

Beide bauen regelkonform. Ergebnis: doppelter Flip mit Race auf dieselbe Datei (der Spine sagt kein Wort zu Atomicity des Pointer-Schreibens), oder in der spiegelbildlichen Auslegung flippt im manuellen Pfad niemand, weil die Pipeline auf die API wartet, die von nichts weiß.

**Schließende Regel:** Genau ein Owner von `active.json`. Empfehlung: die Pipeline-CLI besitzt den Pointer vollständig über einen eigenen idempotenten Befehl (`activate <version>`, Schreiben via Temp-Datei plus rename), der DQ-Gate und Schema-Check (F2) kapselt. Die API schreibt den Pointer nie, sie liest ihn nach Job-Ende neu ein und re-opent die DuckDB. Damit ist der manuelle Pfad identisch zum API-getriggerten. AD-6 entsprechend korrigieren: "übernimmt die API" gilt nur noch für den Nutzer-Store-Eintrag nach CV-Jobs.

### F2 — Schema-Version im Manifest ohne Kompatibilitäts-Kontrakt

**Loch:** AD-2 verlangt eine Schema-Version im Manifest, aber keine Regel definiert, wer sie besitzt, wer sie prüft und was bei Mismatch passiert. Pipeline und API entwickeln sich in getrennten Baustufen weiter.

**Kollisionspaar:**
- *Pipeline-Baustufe Rollen-Clustering:* strukturiert `ml.role_assignment` um (neue Spalten, umbenannte alte), bumpt die Schema-Version im Manifest. AD-2-treu, die Version steht ja drin.
- *API-Baustufe Match-Center:* gebaut gegen Schema n, öffnet nach dem Pointer-Flip Schema n+1 read-only. AD-1/AD-2-treu.

Ergebnis: Queries brechen zur Laufzeit, oder schlimmer, treffen umbenannte Spalten still falsch. Spiegelfall Rollback: `active.json` zeigt zurück auf eine alte Version, neuer API-Code liest altes Schema. Der Spine erlaubt beide Katastrophen buchstabengetreu.

**Schließende Regel:** Die erwartete Schema-Version lebt genau einmal in `core`, Pipeline und API importieren sie. Der Pointer-Flip (F1-Owner) verweigert die Aktivierung eines Snapshots mit fremder Schema-Version. Die API verweigert das Öffnen eines nicht passenden Snapshots mit definiertem Fehlerzustand (problem+json, letzter passender Snapshot bleibt aktiv). Schema-Änderung heißt: Version in `core` bumpen, beide Seiten bauen gegen denselben Stand. Rollback ist nur innerhalb derselben Schema-Version erlaubt.

### F3 — Zeitmodell der Prognosen: "Stichtag je Quelle" gegen eine einzige Uhr, insert-only mit zwei Lesarten

**Loch:** AD-2 legt den Stichtag je Quelle ins Manifest (Plural). AD-5 definiert "Kommende Partie heißt Anpfiff nach Snapshot-Stichtag" (Singular) und macht Prognosen insert-only ("vor Anpfiff geschrieben, nach Anpfiff nie verändert"), ohne zu sagen, was bei mehreren Builds vor demselben Anpfiff gilt.

**Kollisionspaar 1 (welcher Stichtag):**
- *Vorhersage-Baustufe (pipeline):* nimmt den Stichtag der Spielplan-Quelle als die Uhr für kommend/vergangen.
- *Match-Center-Baustufe (web/api):* nimmt den maximalen Quell-Stichtag aus `meta`.

Ein Spiel mit Anpfiff zwischen den beiden Stichtagen ist für die eine Einheit kommend (Badge zeigt Prognose), für die andere vergangen (UI erwartet die Treffer-Auswertung, die es nicht gibt). Beide AD-5-treu, dieselben Daten, zwei Anzeigen.

**Kollisionspaar 2 (insert-only):**
- *Backtest-Baustufe:* liest insert-only als genau eine Zeile je Spiel, eingefroren beim ersten Build, der das Spiel als kommend sieht, und wertet diese aus.
- *Vorhersage-UI-Baustufe:* liest insert-only als "nie updaten, appenden erlaubt", die Pipeline schreibt je Build vor Anpfiff eine frischere Zeile, das UI zeigt die jüngste.

Beide verletzen keinen Buchstaben. Ergebnis: die ausgewiesene Trefferquote (FR-15) bewertet andere Zeilen als die, die Nutzer je gesehen haben. Das ist genau die Leakage-Klasse, die AD-5 unter Prevents listet. Dritte Teilkollision: Spielverlegung nach dem Einfrieren, der Spine sagt nichts dazu.

**Schließende Regel:** (a) Das Manifest trägt zusätzlich einen snapshot-globalen `cutoff` (UTC-Zeitpunkt), die einzige Uhr für kommend/vergangen in Pipeline, API und Frontend. Die Quell-Stichtage bleiben Metadaten für Coverage, entscheiden aber nichts. (b) `ml.predictions` ist append-only mit Schlüssel (game_id, model_version, snapshot_id). Die kanonische Zeile je Spiel ist die jüngste, deren Snapshot-cutoff vor dem realen Anpfiff lag. Diese Auswahl rechnet die Pipeline als vorberechnete Sicht, Badge, Panel, Tabelle und Backtest lesen dieselbe Sicht (verlängert AD-5 "dieselbe Zeile" konsistent). (c) Bei Verlegung gilt der reale Anpfiff für Einfrieren und Auswertung, eine Zeile mit cutoff nach dem realen Anpfiff wird nie bewertet und nie angezeigt.

### F4 — Nutzer-Store-Schema: kein Owner, keine Migrationsregel, zwei Leser-Prozesse

**Loch:** AD-4 macht die API zum einzigen Schreiber der Daten in `app.db`, sagt aber nichts über das Schema der Datei und dessen Evolution. Die Pipeline liest sie read-only beim Build (Rückkanal). Zwei getrennt gebaute Prozesse teilen sich damit ein SQLite-Schema, das niemand besitzt.

**Kollisionspaar:**
- *API-Baustufe Transfer-Fit:* erweitert `app.db` beim Start (Migration: `mapping_decisions` normalisiert in zwei Tabellen, Statusspalte umbenannt). AD-4-treu, die API ist ja der Schreiber.
- *Pipeline-Baustufe Datenfundament:* liest die Mapping-Entscheidungen mit SQL vom Stand davor. AD-4-treu, sie liest ja nur.

Ergebnis: der Build bricht, oder schlimmer, das SQL matcht eine leere Alt-Tabelle und der Build läuft still ohne Mapping-Overrides durch. Das ist wörtlich der Verlust ("verlorene Mapping-Entscheidungen"), den AD-4 unter Prevents auflistet. Anschlussloch Quickstart (FR-49): frisches Checkout hat kein `app.db` (data/ ist gitignored), niemand ist benannt, der es anlegt, und undefiniert ist, was ein Build ohne die Datei tut.

**Schließende Regel:** Das app.db-Schema samt Migrationskette lebt in `core`. Nur die API führt Migrationen aus (beim Start), die Version steht im SQLite-`user_version`-Pragma. Die Pipeline liest ausschließlich über core-definierte Reader und bricht bei unbekannter Schema-Version mit klarem Befund ab statt still weiterzulaufen. Fehlende Datei ist definierter Zustand: leerer Rückkanal, kein Fehler.

### F5 — Konvention "Job-Prozesse schreiben nur `data/jobs/<id>/`" widerspricht AD-2, AD-4 und AD-6

**Loch:** Die State-Konvention verbietet Job-Prozessen buchstäblich jedes Schreiben außerhalb von `data/jobs/<id>/`. Derselbe Spine verlangt aber, dass der CV-Job `data/cv/<analyse-id>/` füllt (Video, Rohtracks, AD-4), dass Refresh-Läufe `data/raw/` schreiben (Quell-Caches, AD-6, Konvention Quell-Zugriff) und dass Builds Staging-Snapshots unter `data/snapshots/` anlegen (AD-2). Ein interner Widerspruch im Vertrag selbst.

**Kollisionspaar:**
- *CV-Baustufe:* folgt AD-4 und schreibt Rohtracks nach `data/cv/<analyse-id>/`.
- *Datenfundament- oder Tooling-Baustufe:* nimmt die Konvention wörtlich und baut Aufräum-Logik oder Verifikations-Checks, die jede Job-Schreibspur außerhalb von `data/jobs/` als Regelverstoß behandeln oder abräumen.

Ergebnis: gelöschte oder als Verstoß markierte Rohtracks und Quell-Caches, je nachdem, welche Einheit zuerst "gewinnt".

**Schließende Regel:** Konvention präzisieren: Job-Prozesse schreiben ihr `data/jobs/<id>/`, ihr Staging-Snapshot-Verzeichnis, `data/raw/` (nur Refresh/Ingest) und `data/cv/<analyse-id>/` (nur der CV-Job). Tabu bleiben `app.db` und, je nach F1-Entscheid, `active.json` (bei Pipeline-Ownership ist der `activate`-Schritt die einzige erlaubte Ausnahme).

---

## Medium

### F6 — 404 gegen typisierte Absenz an der Entitätsgrenze ungeregelt

**Kollisionspaar:** Die API-Baustufe Profil liefert 404 problem+json für eine `player_id`, die der aktive Snapshot nicht kennt (Konvention: HTTP-Fehler als problem+json). Die Web-Baustufe Kandidatenlisten erwartet AD-7-Absenz (`not_covered`), denn Datenlücken sind nie Fehler. Ein gespeicherter Kandidat aus einer nach der Inventur gestrichenen Liga rendert in der einen Welt eine harte Fehlerseite, in der anderen ein erklärtes Absenz-Panel. Nutzer-Store-Referenzen (AD-4) zeigen auf kanonische IDs, deren Auflösbarkeit kein Snapshot garantiert.

**Fix:** Register-Regel: `core` führt jede jemals ingestierte Entität dauerhaft im Register, auch unterhalb der Coverage-Schwelle (der kumulative `data/raw/`-Bestand macht das möglich). ID im Register liefert 200 mit Absenz je Panel, ID nicht im Register liefert 404. Nutzer-Store-Einträge werden nie automatisch gelöscht und lösen immer über das Register auf.

### F7 — `status.json` ohne Schema-Owner und ohne Liveness-Regel

**Kollisionspaar:** Die Pipeline-Baustufe schreibt Phase und Zustand frei (`"zustand": "fertig"`, deutsche Phasennamen), die API-Baustufe parst ein anderes implizites Modell (`state: "succeeded"`). Beide AD-6-treu, denn AD-6 nennt nur Feldthemen, kein Schema. Zweite Kollision im selben Loch: der Job-Prozess stirbt hart (OOM im CV-Lauf), `status.json` bleibt auf running, Single-Flight blockiert für immer jeden neuen Job und die API re-discovert den Zombie nach Neustart als laufend.

**Fix:** `status.json` ist ein core-Pydantic-Modell mit festem Zustands-Enum (`queued`, `running`, `succeeded`, `failed`, `cancelled`), geschrieben atomar via Temp-Datei plus rename. Dazu `pid` plus Heartbeat (mtime-Regel): die API markiert Jobs mit totem Prozess oder abgelaufenem Heartbeat als failed und gibt den Single-Flight frei.

### F8 — Query-Key-Regel deckt Nutzer-Store- und Hybrid-Ressourcen nicht

**Kollisionspaar:** Die Transfer-Fit-Baustufe cached Fit-Scores unter der `snapshot_id` (AD-8-treu: "Query-Keys führen die snapshot_id") und serviert nach einem Profil-Edit stale Scores aus dem Cache. Die Kandidatenlisten-Baustufe cached ohne `snapshot_id`, weil Nutzer-Store-Daten vom Snapshot unabhängig sind, ebenfalls vertretbar AD-8-treu. Zwei inkompatible Invalidierungs-Welten. Dazu der Misch-Render: flippt der Pointer mitten in der Session, zeigen Panels derselben Seite Daten aus zwei Snapshots, bis die Invalidierung greift, und nichts definiert, ob das toleriert oder verhindert wird.

**Fix:** Key-Taxonomie als Regel in AD-8: Snapshot-Ressourcen keyen (snapshot_id, ...), Nutzer-Store-Ressourcen keyen ohne snapshot_id und invalidieren per Mutation, Hybrid-Ressourcen (Fit-Score, Kandidaten-Ranking) keyen (snapshot_id, profile_updated_at). Die snapshot_id kommt gepinnt aus einem leichten `/meta`-Endpoint, dessen Wertwechsel die globale Invalidierung auslöst. Misch-Render bis zur Invalidierung ist toleriert, jede Response trägt ohnehin ihre snapshot_id (AD-7).

### F9 — Tagesgrenzen: UTC-Speicherung gegen deutsche Produktsicht

**Kollisionspaar:** Die Spielübersicht-Baustufe (FR-1) filtert per API-Query in UTC-Kalendertagen, die Frontend-Baustufe rechnet Kalendertage in Europe/Berlin (deutsche Formatierung ist laut Konvention Frontend-Sache). Ein Anpfiff um 00:30 Berlin liegt in UTC am Vortag: das Spiel erscheint am falschen Tag, doppelt oder gar nicht, je nachdem welche Einheit die Tagesgrenze zieht.

**Fix:** Produkt-Zeitzone Europe/Berlin als Invariante deklarieren. Tages-Bucketing passiert genau einmal, in der API, auf Basis dieser Zeitzone. Das Frontend übergibt nur den Berlin-Kalendertag als Parameter und formatiert Uhrzeiten, zieht aber nie selbst Tagesgrenzen.

### F10 — Beispiel-Snapshot: "kopierte Snapshot-Version" kollidiert mit dem Lizenzfilter

**Kollisionspaar:** Die Showcase-Baustufe nimmt AD-2 wörtlich (kopierte Version), löscht anschließend nicht weitergabefähige Tabellen und Zeilen (stats.news, FBref-, Sofascore-Bestände) und lässt Manifest, DQ- und Coverage-Tabellen vom Original stehen. Die Datenfundament-Baustufe rendert daraus regelkonform (AD-12) den Daten-Bereich: der Quickstart-Nutzer sieht Coverage und DQ-Ergebnisse von Quellen, die im Artefakt nicht existieren, und die Absenz-Codes passen nicht (`source_failed`? `not_covered`?).

**Fix:** Der Beispiel-Snapshot ist kein kopiertes und gefiltertes Artefakt, sondern ein regulärer Build mit Quellen-Filter-Profil. Manifest, DQ, Coverage und Absenz entstehen aus dem tatsächlich enthaltenen Bestand. Der Lizenz-Filter bleibt Invariante, nur der Erzeugungsweg wird präzisiert.

### F11 — Suchindex-Lebenszyklus ungeregelt

**Kollisionspaar:** Die API-Baustufe baut den Suchindex beim Prozessstart aus dem aktiven Snapshot (Structural Seed nennt ihn nur als api-Bestandteil). Die Datenfundament-Baustufe designt den Pointer-Flip ohne API-Neustart (AD-2/AD-6 sehen keinen vor). Nach dem Flip liefert die Suche Treffer aus dem alten Snapshot, während Detailseiten schon aus dem neuen antworten, inklusive widersprüchlicher `meta.snapshot_id` auf einer Seite.

**Fix:** Der Suchindex ist eine deterministische Funktion des aktiven Snapshots, wird beim Pointer-Wechsel neu aufgebaut, bevor der neue Snapshot als aktiv beantwortet wird, und trägt die snapshot_id in seinem meta.

---

## Low

### F12 — Momentum-Fallback: Entscheidungsort offen

AD-5 sagt "primär eigene Berechnung, Quell-Momentum nur Fallback mit Herkunfts-Ausweis", aber nicht, wo die Entscheidung fällt. Eine Pipeline-Einheit entscheidet beim Build (Herkunfts-Spalte, AD-11), eine Frontend-Einheit könnte AD-treu bei fehlender eigener Reihe zur Renderzeit auf die Quell-Reihe ausweichen und damit die Treffer-Ableitungs-Regel ("rechnet die Pipeline, nie das Frontend") sinngemäß unterlaufen. **Fix:** Die Wahl fällt ausschließlich im Build, die `ml`-Zeile trägt die Herkunft, das Frontend zeigt nur an.

### F13 — Codegen-Zeitpunkt und -Quelle unbestimmt

AD-7 sagt "im Build daraus generiert", nicht woraus: laufende API oder eingechecktes `openapi.json`. Zwei Einheiten generieren aus verschiedenen Ständen und der Vertrag driftet unbemerkt. **Fix:** `openapi.json` ist eingechecktes Artefakt, ein Befehl regeneriert Schema und TS-Typen zusammen, der Web-Build bricht bei Drift.

### F14 — Retention alter Snapshot-Versionen ungeregelt

Nichts verbietet einer Aufräum-Einheit das Löschen der Vorversion, während das Pointer-Modell einen Rollback-Pfad impliziert (und F2 ihn referenziert). Nebenbefund Umgebung: das Projekt liegt auf `/mnt/c` (DrvFs), rename-Atomicity und File-Locking sind dort wackliger als auf ext4. **Fix:** Regel: die aktive Version wird nie gelöscht, die letzten n Versionen bleiben, Löschen nur über einen expliziten CLI-Befehl. Empfehlung: `data/` auf das ext4-Dateisystem der WSL2-Distro legen.

### F15 — game_id-Anker für zukünftige Spiele: Escape-Hatch-Wiedervorlage kommt zu spät

AD-3 setzt die Transfermarkt-`game_id` als kanonischen Anker, AD-5 braucht sie vor Anpfiff für insert-only-Prognosen. Legt Transfermarkt Spielseiten für kommende Spieltage spät oder lückenhaft an, hängt die Prognose-Zeile an nichts. Der Deferred-Eintrag triggert erst beim "ersten unmappbaren App-relevanten Fall", der hier planbar früh eintritt. **Fix:** Wiedervorlage vorziehen: in der Inventur (FR-44) prüfen, ob TM-game_ids für den kompletten kommenden Spieltag verfügbar sind, sonst vor der Vorhersage-Baustufe einen Surrogate-game_key mit späterem TM-Merge definieren.

---

## Zusammenfassung

| # | Severity | Loch | Schließende Regel (Kurzform) |
| --- | --- | --- | --- |
| F1 | high | Zwei Owner von `active.json` | Ein Owner (Pipeline-CLI `activate`), atomares Schreiben, API liest nur |
| F2 | high | Schema-Version ohne Mismatch-Verhalten | Version in `core`, Flip und Open verweigern Mismatch |
| F3 | high | Prognose-Zeitmodell mehrdeutig | Snapshot-globaler `cutoff`, kanonische Zeile als vorberechnete Sicht, Verlegungs-Regel |
| F4 | high | app.db-Schema ohne Owner und Migration | Schema plus Migration in `core`, nur API migriert, Pipeline liest über core-Reader mit Versions-Check |
| F5 | high | Jobs-Schreibregel widerspricht AD-2/4/6 | Erlaubte Schreibpfade je Job-Typ explizit aufzählen |
| F6 | medium | 404 vs. Absenz an der Entitätsgrenze | Register-Regel: im Register 200 plus Absenz, sonst 404 |
| F7 | medium | status.json ohne Schema und Liveness | core-Modell, Zustands-Enum, pid plus Heartbeat, Stale-Regel |
| F8 | medium | Query-Keys für Nutzer-Store/Hybrid offen | Key-Taxonomie, gepinnte snapshot_id via /meta |
| F9 | medium | Tagesgrenzen UTC vs. Berlin | Produkt-Zeitzone deklarieren, Bucketing einmal in der API |
| F10 | medium | Beispiel-Snapshot als Kopie mit Lizenzfilter | Eigenes Build-Profil statt Kopie, Metadaten aus gefiltertem Bestand |
| F11 | medium | Suchindex-Lebenszyklus | Index folgt Pointer-Flip vor Sichtbarkeit, snapshot-keyed |
| F12 | low | Momentum-Fallback-Ort | Entscheidung nur im Build |
| F13 | low | Codegen-Quelle | Eingechecktes openapi.json, ein Befehl, Drift bricht Build |
| F14 | low | Snapshot-Retention | Aktive nie löschen, n behalten, Löschen nur per CLI |
| F15 | low | game_id für kommende Spiele | Wiedervorlage in die Inventur vorziehen |

**Gesamturteil:** pass_mit_fixes. Die fünf High-Findings sind Nahtstellen-Löcher, die genau dann teuer werden, wenn Baustufen parallel und unabhängig laufen, also exakt das Szenario, für das ein Spine existiert. Jede schließende Regel passt in eine oder zwei Zeilen einer bestehenden AD. Nach Einarbeitung von F1 bis F5 trägt der Spine.
