# Naht-Review (Seams) — ARCHITECTURE-SPINE.md SquadVector

Reviewer-Linse: Übergabe-Nähte zwischen unabhängig bauenden Einheiten. Bewertet als Spine (Invarianten-Vertrag), nicht als Solution-Design. Maßstab pro Finding: Würden zwei Einheiten die Naht ohne diese Zeile unterschiedlich bauen?

Datum: 2026-07-10
Geprüfte Datei: `ARCHITECTURE-SPINE.md` (Stand draft, 2026-07-10)

Verdict: **pass_mit_fixes**

Der Spine ist an den Datenflüssen stark (AD-2, AD-4, AD-7 sind saubere Verträge). Die Lücken konzentrieren sich auf Lebenszyklen und Fehlerfälle an den Prozess-Nähten: Wer besitzt den Pointer-Wechsel, wie stirbt ein Job sauber, wie altern Artefakte. Vier Findings sind high, keins ist fatal genug für fail, weil alle mit je einem Satz im Spine schließbar sind.

---

## HIGH

### F1 — Ownership des Pointer-Wechsels ist widersprüchlich (Naht 4: API → Job → Pipeline)

**Befund:** AD-2 sagt "das DQ-Gate entscheidet die Freigabe, erst dann wird der Pointer umgesetzt" (Agent offen). AD-6 sagt "Nach Job-Ende übernimmt die API (Pointer-Wechsel)". Gleichzeitig sind die Pipeline-CLIs "auch manuell aufrufbar". Drei ungeklärte Fälle: (a) Manueller CLI-Build ohne laufende API, der Snapshot besteht das DQ-Gate, wird aber nie aktiv. (b) API stirbt oder wird neu gestartet, während ein Job endet. AD-6 regelt nur Re-Discovery "laufender" Jobs, ein fertiger, aber nicht aktivierter Snapshot fällt durchs Raster. (c) Zwei Einheiten bauen das plausibel gegensätzlich: Pipeline-Autor legt den Wechsel ans Ende des Builds (dort sitzt das DQ-Gate), API-Autor implementiert ihn im Job-Completion-Handler. Beide zusammen ergeben Doppel-Wechsel oder Race.

**Warum high:** Das ist die zentrale Naht des ganzen Paradigmas Pipeline → Snapshot → Serving. Der Spine spricht an genau dieser Stelle mit zwei Stimmen.

**Fix:** Eine Zeile in AD-2 oder AD-6: Der Pointer-Wechsel gehört der Pipeline als letzter Schritt des Builds nach bestandenem DQ-Gate, atomar via write-temp-then-rename von `active.json`. Die API setzt nie den Pointer, sie detektiert nur den Wechsel (Prüfung von `active.json` bei Job-Ende bzw. pro Request-Zyklus billig via mtime). Damit funktionieren manuelle CLI-Läufe und API-Downtime identisch. AD-6-Satz "Nach Job-Ende übernimmt die API (Pointer-Wechsel bzw. Nutzer-Store-Eintrag)" entsprechend korrigieren: Die API übernimmt nur Nutzer-Store-Einträge (CV-Metadaten), nie den Pointer.

### F2 — Toter Job ohne status.json-Update blockiert Single-Flight dauerhaft (Naht 4)

**Befund:** AD-6 definiert `status.json` als einzigen Statuskanal und Single-Flight als Invariante ("höchstens ein Pipeline-Job gleichzeitig"). Stirbt der detachte Prozess hart (SIGKILL, OOM, WSL2-Shutdown, Stromausfall), bleibt `status.json` für immer auf "running". Die API "re-discovert laufende Jobs nach Neustart", hat aber kein definiertes Mittel, einen toten von einem laufenden Job zu unterscheiden. Konsequenz: Ein einziger harter Crash macht Refresh und CV unbenutzbar, bis jemand von Hand Dateien löscht. Zusätzlich: Single-Flight wird von wem durchgesetzt? Die API kann nur ihre eigenen Starts serialisieren, ein manueller CLI-Lauf parallel zum API-getriggerten verletzt die Invariante unbemerkt.

**Fix:** Zwei Sätze in AD-6: (1) `status.json` trägt PID und Heartbeat-Timestamp, der Job aktualisiert den Heartbeat periodisch. Wer einen Job als "running" liest (API bei Discovery, CLI beim Start), prüft Prozess-Existenz der PID und markiert verwaiste Jobs als failed. (2) Single-Flight wird über ein OS-Lockfile (z. B. `data/jobs/.lock`, flock) durchgesetzt, das API-Trigger und manuelle CLI-Läufe gleichermaßen nehmen. Damit ist die Invariante prozessübergreifend statt nur API-intern.

### F3 — Schema-Version steht im Manifest, aber niemand ist als Prüfer benannt (Naht 1: Pipeline → Snapshot → API)

**Befund:** AD-2 legt die Schema-Version ins Manifest, sagt aber nicht, wer sie gegen was prüft und was bei Mismatch passiert. Der Fall ist nicht theoretisch: Der Beispiel-Snapshot (FR-49) liegt im Repo und altert über die 4 Wochen gegen den API-Code. Checkout plus Quickstart mit einem Snapshot von Woche 1 gegen die API von Woche 4 endet ohne Vertrag entweder in einem DuckDB-Query-Fehler mitten im Request (kryptischer 500er) oder in stillen Falsch-Daten. Pipeline-Autor und API-Autor haben ohne Regel keine gemeinsame Antwort: schreibt die Pipeline nur, ignoriert die API, validiert die API beim Öffnen?

**Fix:** Eine Zeile in AD-2: `core` besitzt die Konstante der unterstützten Schema-Version, die Pipeline schreibt sie ins Manifest, die API prüft sie beim Öffnen jeder Snapshot-Version und verweigert das Servieren eines inkompatiblen Snapshots mit klarem Startup- bzw. problem+json-Fehler (kein stilles Weiterlaufen). Konsequenz für FR-49 explizit machen: Ein Schema-Bump erzwingt einen neuen Beispiel-Snapshot.

### F4 — Schlüssel der Mapping-Entscheidung ist undefiniert, der Rückkanal kann beim Rebuild brechen (Naht 5: Nutzer-Store → Pipeline)

**Befund:** AD-4 sagt, Mapping-Entscheidungen aus `app.db` überstimmen reep/Fuzzy beim Build. Der Spine schweigt aber darüber, worauf eine Entscheidung referenziert. Die naheliegende API-Implementierung speichert, was die Prüf-Queue anzeigt, und das kann eine snapshot-interne Zeilen- oder Fall-ID sein. Die ist über Rebuilds nicht stabil, damit wären alle Entscheidungen nach dem nächsten Build unzuordenbar, genau das, was AD-4 unter "Prevents: verlorene Mapping-Entscheidungen" ausschließen will. Die Pipeline-Seite braucht einen rebuild-stabilen, quellenbezogenen Schlüssel, die API-Seite weiß das ohne Vertrag nicht.

**Fix:** Ein Satz in AD-4: Eine Mapping-Entscheidung ist gekeyt auf `(quelle, quell_entitäts_id) → kanonische ID | rejected`, also auf stabile Quell-Identität, nie auf snapshot-interne Zeilen- oder Queue-IDs. Der Typ lebt in `core` (passt zum Structural Seed: "geteilte Schemas").

---

## MEDIUM

### F5 — Verbindungs-Lebenszyklus beim Pointer-Wechsel: Request-Pinning und Drain fehlen (Naht 2: Snapshot → API)

**Befund:** AD-2 regelt den atomaren Pointer, aber nicht das Verhalten der lebenden Verbindungen. Ein Request, der mehrere Queries plus Nutzer-Store-Overlay zusammensetzt, kann bei naiver Implementierung (Connection je Query, Pointer wird dazwischen gelesen) Daten aus zwei Snapshot-Versionen mischen, obwohl `meta.snapshot_id` nur eine ausweist. Ebenso ungeregelt: Dürfen alte Snapshot-Verzeichnisse gelöscht werden, während noch Leser darauf offen sind, und wer löscht sie überhaupt (Disk wächst sonst unbegrenzt, DuckDB-Dateien sind groß).

**Fix:** Zwei Sätze in AD-2: (1) Ein Request wird vollständig aus genau einer Snapshot-Version bedient, die Verbindung bzw. der Snapshot-Handle wird beim Request-Start gebunden. Der Pointer-Wechsel wirkt nur auf neue Requests, alte Verbindungen laufen aus. (2) Aufräumregel: Behalte die letzten N Snapshot-Versionen (N in `configs/`), die aktive und der Beispiel-Snapshot sind nie löschbar, Löschung nur durch die Pipeline beim Build-Start.

### F6 — Wie das Web vom Snapshot-Wechsel erfährt, ist offen (Naht 2/3)

**Befund:** AD-8 sagt "ein Snapshot-Wechsel invalidiert global", nennt aber keinen Detektionsmechanismus. Kandidaten, die zwei Frontend-Bauer unterschiedlich wählen: Vergleich von `meta.snapshot_id` in jeder Response gegen den Query-Key-Stand, oder Invalidierung beim Job-Completion-Poll. Beides zusammen ohne Absprache erzeugt doppelte oder lückenhafte Invalidierung (Snapshot-Wechsel durch manuellen CLI-Lauf sieht kein Job-Poll).

**Fix:** Ein Satz in AD-8: Der Query-Client vergleicht `meta.snapshot_id` jeder Response mit der zuletzt gesehenen und invalidiert global bei Abweichung. Das deckt auch CLI-getriggerte Wechsel ab, Job-Polling ist nur Beschleuniger, nicht Mechanismus.

### F7 — OpenAPI-Codegen: Zeitpunkt, Artefakt-Status und Drift-Check fehlen (Naht 3: API → Web)

**Befund:** AD-7 sagt "werden im Build daraus generiert", lässt aber offen: aus der laufenden API (`/openapi.json`) oder aus statischem Export, generiertes Artefakt committed oder flüchtig, und wie Version-Skew zwischen generierten Typen und laufender API auffällt. Wenn der Web-Build eine laufende API braucht, bricht der Quickstart (FR-49, unter 15 Minuten) an einer Bootstrapping-Zirkularität. Ohne Drift-Check kompiliert das Frontend wochenlang gegen veraltete Typen.

**Fix:** Ein Satz in AD-7 oder den Konventionen: Ein Skript exportiert das OpenAPI-Dokument statisch aus dem FastAPI-App-Objekt (ohne laufenden Server) nach `web/`, die generierten Typen sind committed, das Start-Script bzw. der Web-Build vergleicht den Export-Hash und bricht bei Drift mit klarer Meldung ab.

### F8 — Staging-Verzeichnisse: Ort, Sichtbarkeit und Aufräumen nach Crash ungeregelt (Naht 4)

**Befund:** AD-2 sagt "Builds laufen in Staging", ohne zu sagen wo. Liegt Staging als normales `<laufnr>_<datum>/` unter `data/snapshots/`, sehen Snapshot-Listing und Beispiel-Snapshot-Kuration halbfertige Builds als vollwertige Versionen. Nach einem Crash (F2) bleibt das Staging-Verzeichnis liegen, niemand ist zum Aufräumen benannt.

**Fix:** Ein Satz in AD-2: Staging läuft unter erkennbarem Namen (z. B. Suffix `.staging` oder `data/snapshots/.staging/`), alles außerhalb von `active.json` und finalisierten Verzeichnissen ist für die API unsichtbar, der nächste Build-Start räumt verwaiste Staging-Verzeichnisse weg.

### F9 — Cancel-Race: Ort der Cancel-Marke und Point of no Return undefiniert (Naht 4)

**Befund:** AD-6 sagt "Abbruch kooperativ per Cancel-Marke", ohne Ort/Format der Marke und ohne Verhalten im Grenzfall: Cancel kommt an, nachdem der Job die letzte Prüfung passiert hat, aber bevor der Pointer umgesetzt ist. Zählt der Lauf als success oder cancelled, wird der Snapshot aktiv oder verworfen? API-Autor und Pipeline-Autor entscheiden das ohne Regel gegensätzlich.

**Fix:** Zwei Festlegungen in AD-6: Cancel-Marke ist eine Datei `data/jobs/<id>/cancel` (die API schreibt sie, der Job pollt sie an Phasengrenzen). Nach bestandenem DQ-Gate ist Cancel wirkungslos, das Gate ist der definierte Point of no Return, der Endzustand ist dann succeeded.

### F10 — app.db fehlt oder ist leer: Verhalten beider Seiten undefiniert (Naht 5)

**Befund:** Beim Quickstart (frisches Checkout, Beispiel-Snapshot liegt bei) existiert `data/app.db` nicht. Der Spine sagt nicht, wer die Datei mit Schema anlegt (API beim Start?) und wie die Pipeline die Absenz behandelt (Fehler oder "keine Overrides"?). Dazu der Zugriffsmodus: Die API schreibt SQLite (vermutlich WAL), die Pipeline liest parallel read-only. Ohne festgelegten Öffnungsmodus baut die Pipeline womöglich einen normalen Open, der Locks zieht oder an WAL-Sidecars scheitert.

**Fix:** Zwei Sätze in AD-4: Die API besitzt Schema und Migration von `app.db` und legt sie beim Start an. Die Pipeline öffnet strikt read-only, behandelt fehlende oder leere `app.db` als "keine Overrides, keine Profile" und bricht deshalb nie ab.

### F11 — data/cv/-Lebenszyklus: Anlage, Löschung, Referenz-Integrität ungeregelt (Naht 6: CV-Dateien → API)

**Befund:** AD-4 legt fest: Großartefakte als Dateien, Metadaten in `app.db`. Offen bleibt: Wer vergibt `analyse-id` und legt das Verzeichnis an (API beim Upload oder Job beim Start)? Wer löscht in welcher Reihenfolge, wenn der Nutzer eine Analyse entfernt (Crash zwischen Row-Delete und Dir-Delete erzeugt Waisen in beide Richtungen)? Was liefert die API, wenn die Row existiert, aber Dateien fehlen (manuell gelöscht, Disk voll beim Schreiben): 500 oder typisierte Absenz? Videos sind die größten Artefakte im System, ohne Aufräum-Ownership wächst `data/cv/` unbegrenzt.

**Fix:** Drei Festlegungen in AD-4: Die API besitzt den CV-Lebenszyklus, vergibt die `analyse-id` und schreibt die Metadaten-Row vor dem Job-Start (mit Status). Löschung ist Row-zuerst, Verzeichnis danach best-effort, verwaiste Verzeichnisse ohne Row darf ein Aufräum-Schritt entfernen. Fehlende Dateien bei existierender Row sind typisierte Absenz (`source_failed`), nie ein 500er.

### F12 — Parameter-Quelle für On-Demand-Rechnungen kann vom Snapshot divergieren (AD-5 × AD-9)

**Befund:** AD-9 leitet Schwellen aus `configs/domain.yaml` über `meta.parameters` in den Snapshot. Die zwei On-Demand-Ausnahmen (Fit-Score, CV-Re-Aggregation) rechnen aber zur Request-Zeit in der API. Liest die API dafür die Live-`domain.yaml`, während die vorgerechneten `ml`-Tabellen mit den eingefrorenen `meta.parameters` des Snapshots gebaut wurden, zeigen Fit-Ranking und Rating-Kennzeichnung nach einer Config-Änderung unterschiedliche Schwellenwelten, genau das "Prevents" von AD-9.

**Fix:** Ein Satz in AD-9: Zur Laufzeit gilt für alle Rechnungen und Anzeigen ausschließlich `meta.parameters` des aktiven Snapshots, die Live-Config liest nur die Pipeline beim Build.

---

## LOW

### F13 — Retention von data/jobs/ ungeregelt (Naht 4)

**Befund:** Jeder Refresh- und CV-Lauf hinterlässt `data/jobs/<id>/` mit Log. Niemand ist zum Aufräumen benannt, über 4 Wochen unkritisch, aber dieselbe Lücke wie F5/F11 in klein.

**Fix:** In die Aufräumregel von F5 aufnehmen (behalte letzte N Job-Verzeichnisse) oder bewusst als "wächst, egal" ins Deferred.

---

## Nicht beanstandet (geprüft, Naht hält)

- Naht Pipeline → Snapshot, Layout: AD-2 ist präzise (ein Verzeichnis, eine DuckDB, Manifest, Namensräume). Zwei Einheiten bauen das identisch.
- Naht API → Web, Absenz-Vertrag: AD-7 zweistufig mit festem Enum ist als Vertrag vollständig.
- Rückkanal-Richtung: "einziger Datenfluss App → Pipeline" ist sauber eingegrenzt, Overlay-Semantik ("greift ab nächstem Build") ist klar.
- Pre-Flight-CV als eigener Job (AD-6) vermeidet den Wartezustand im Job sauber, keine zweite Kanal-Mechanik nötig.
- Koordinaten-Naht (AD-10) und Taxonomie-Naht (AD-9, bis auf F12) sind geschlossen.

## Gesamtbild

12 Nähte geprüft, 4 high, 8 medium/low. Alle Fixes sind Spine-taugliche Ein- bis Drei-Satz-Ergänzungen, keine erzwingt eine Architekturänderung. Nach Einarbeitung von F1 bis F4 ist der Spine als Konsistenz-Vertrag tragfähig.
