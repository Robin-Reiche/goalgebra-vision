# Adversarial Review, Update-Gate Runde 2, 2026-07-11 (PO-Entscheide FR-35 und Lizenz-Kippung)

**Linse:** Adversar. Konstruktion von Unit-Paaren eine Ebene unter dem Spine, die jede AD buchstabengetreu befolgen und trotzdem inkompatibel bauen.
**Scope:** Die zwei heute eingearbeiteten PO-Entscheide: (a) FR-35-Neufassung (Kandidatenliste als kuratierte Nutzer-Store-Liste, AD-5-Ausnahmen geschrumpft, AD-8-Umbenennung), (b) Lizenz-Kippung (Beispiel-Snapshot als ungefilterter Voll-Build, Repo-Kopien von Beispiel-Snapshot und predictions/, Quellen-Filter-Profil deferred). Der doppelt gereviewte Rest nur auf Regressionen.
**Geprüfte Quellen:** ARCHITECTURE-SPINE.md (Stand 2026-07-11), PRD §4.7 (FR-32 bis FR-35, neu gefasst 2026-07-11), PRD FR-49/FR-50, UJ-1, PRD §7, epics.md (AR-4, AR-18, Epic-1- und Epic-9-Hinweise), review-adversarial-update-2026-07-11.md (Vorrunde, gegen Doppelmeldungen abgeglichen).

**Verdict: pass_mit_fixes.** Beide Änderungsbündel sind in sich stimmig und treffen die PO-Entscheide, reißen aber an vier Stellen buchstabengetreu ausnutzbare Löcher auf. Alle sind lokal schließbar (Wortlaut-Schärfungen plus zwei kleine Mechanik-Definitionen: Import-Befehl, Sync-Regel), kein Strukturproblem, das Paradigma trägt.

---

## Befunde

### F1 (high): Kandidatenlisten-Filter: Optionalität und NULL-Semantik unentschieden, kuratierte Einträge können stumm verschwinden

**Stelle:** AD-5 ("die die API als reguläre Query nach den Profil-Eingaben (Positionsbedarf, Budget) filtert") gegen PRD FR-35 ("Filter nach den Profil-Eingaben (Budget, Positionsbedarf) sind **anwendbar**") und Konvention Fehler & Lücken ("null heißt unbekannt, nie 0").

**Konstruiertes Paar:**
Profil mit Budget 5 Mio., kuratierte Liste mit drei Spielern: A (Marktwert 3 Mio.), B (Marktwert 8 Mio., nach Snapshot-Wechsel gestiegen), C (Marktwert NULL, Drittligist ohne Transfermarkt-Bewertung).

- Unit A (API-Dev): liest AD-5 wörtlich, der Listen-Endpoint filtert immer nach den Profil-Eingaben. `WHERE market_value <= budget` lässt B raus (über Budget) und C raus (SQL-NULL-Vergleich ist falsy). Die Antwort enthält nur A. B und C, beide manuell kuratiert, sind ohne jede Absenz-Meldung weg. Das umgeht per Buchstabe den AD-4-Geist (Nutzer-Store-Referenzen verschwinden nie stumm, fehlende Werte rendern als typisierte Absenz) und die NULL-nie-0-Konvention: der Filter behandelt unbekannt faktisch wie unendlich teuer.
- Unit B (Frontend-Dev): liest PRD "Filter sind anwendbar" als optionale Nutzer-Toggles über der vollen kuratierten Liste. Erwartet alle drei Zeilen, C mit Absenz-Badge am Marktwert. Baut gegen Unit A eine Ansicht, die die kuratierte Liste nie vollständig zeigen kann, oder baut den Filter clientseitig über die Payload nach (zweite Filter-Implementierung mit eigener NULL-Entscheidung), was AD-5s API-Verortung unterläuft.

Beide Lesarten sind buchstabengetreu. Die Divergenz sitzt genau an der neuen FR-35-Kante.

**Fix (AD-5 eine Klausel):** Filter sind optionale Query-Parameter des Listen-Endpoints, Default ist die volle kuratierte Liste in Kurations-Reihenfolge. Filtern lebt ausschließlich in der API, das Frontend baut keinen zweiten Filter über die Payload. NULL (unbekannt) wird von keinem Filter stumm ausgeschlossen: unbekannte Werte bleiben in der Treffermenge und tragen ihre Absenz am Feld (oder werden als eigene, benannte Filter-Kategorie geführt, dann aber sichtbar entschieden, nicht per SQL-Vergleichs-Nebenwirkung).

### F2 (high): Quickstart-Bootstrap hat unter dem AD-2-Wortlaut keinen legalen Besitzer

**Stelle:** AD-2 ("`active.json` hat genau einen Schreiber: die Pipeline-CLI aktiviert selbst **als letzten Build-Schritt nach bestandenem DQ-Gate**"), Konvention Daten-Ownership ("`snapshots/` und `active.json` die Pipeline, Aktivierung nur im activate-Schritt"), Structural Seed / Betrieb ("Quickstart (FR-49): Checkout, Beispiel-Snapshot liegt bei, Start-Script, unter 15 Minuten").

**Konstruiertes Paar:**
Frischer Checkout auf neuer Maschine, `DATA_DIR` zeigt auf ein leeres Verzeichnis im WSL-Home. Die Repo-Kopie des Beispiel-Snapshots liegt bei.

- Unit A (Start-Script-Dev): muss die App gefüllt hochbringen. Kopiert die Repo-Kopie nach `DATA_DIR/snapshots/` und schreibt `active.json`. Das verletzt wörtlich beide Ownership-Sätze: das Script ist nicht die Pipeline, und selbst die Pipeline dürfte nur als letzten Build-Schritt nach DQ-Gate aktivieren. Ein Import eines fertigen Snapshots ist kein Build, es gibt keinen legalen Pfad zum Pointer.
- Unit B (API-Dev): buchstabengetreu schreibt die API den Pointer nie. Findet kein `active.json`, dieser Zustand ist nirgends definiert (AD-2 definiert nur Schema-Mismatch als Fehlerzustand). Die App startet leer oder mit undefiniertem Verhalten, der 15-Minuten-Quickstart (FR-49, gutachterkritisch laut Epics) scheitert an der eigenen Ownership-Regel.

Dazu das Ablageort-Loch: Der Seed annotiert die Repo-Kopien an die `data/`-Zeile, aber `data/` liegt per Definition via `DATA_DIR` außerhalb des Repos. Wo im Repo die Kopien liegen (eigenes `examples/`-Verzeichnis, Repo-Root, ein `data/`-Baum im Working-Tree?) ist unbenannt. Zwei Devs wählen zwei Orte, Start-Script und README divergieren. Liegt die Kopie als `data/`-Baum im Working-Tree und jemand setzt `DATA_DIR` dorthin, wird Git zum zweiten Schreiber des lebenden Bestands (`git clean` löscht den Ledger).

**Fix (AD-2 plus Seed):** Einen Pipeline-CLI-Befehl `import`/`activate` für existierende Snapshot-Verzeichnisse definieren: kopiert nach `DATA_DIR/snapshots/`, prüft Schema-Version und Manifest-Integrität als Gate (statt DQ-Lauf, der Snapshot hat sein Gate schon bestanden) und setzt den Pointer atomar. Die Pipeline bleibt damit einziger Pointer-Schreiber, das Start-Script ruft bei leerem `DATA_DIR` nur diesen Befehl. Repo-Ablageort der Kopien explizit benennen (nicht im `data/`-Layout des Working-Tree) und festhalten, dass `DATA_DIR` nie in den Working-Tree zeigt.

### F3 (high): predictions/-Repo-Kopie: zwei Schreiber-Welten ohne Sync-Besitzer, Zwei-Ledger-Fork und Clobber-Gefahr

**Stelle:** Konvention Daten-Ownership ("`predictions/` nur der Build-Freeze-Schritt", "Im Repo liegen versionierte Kopien ... des Prognose-Ledgers `predictions/`, der lebende Bestand bleibt in `DATA_DIR`", "`predictions/` ist über die Repo-Kopie gesichert") gegen AD-5 (append-only, "kein Rebuild je löscht", nicht wiederbeschaffbar).

**Konstruiertes Paar:**

- Unit A (Pipeline-Dev): Der Freeze-Schritt ist laut Ownership der einzige Schreiber von `predictions/`, gemeint ist der lebende Bestand in `DATA_DIR`. Die Repo-Kopie fasst er nie an, für sie benennt kein Satz einen Schreiber, einen Zeitpunkt oder eine Richtung. "Gesichert über die Repo-Kopie" ist damit eine Behauptung ohne Mechanik: jede zwischen zwei manuellen Kopiervorgängen gefreezte Zeile ist ungesichert, obwohl der Spine den Ledger als nicht wiederbeschaffbaren Primärbestand führt.
- Unit B (Dev auf frischer Maschine): leeres `DATA_DIR`, der nächste Freeze-Schritt beginnt buchstabengetreu einen neuen Ledger bei null. Es existieren jetzt zwei divergente Ledger (Repo-Kopie mit Historie, `DATA_DIR` mit neuen Zeilen). Ein späterer naiver Rück-Sync `DATA_DIR` → Repo überschreibt den längeren Repo-Bestand mit dem kürzeren, das Backup selbst verletzt append-only und vernichtet genau die Zeilen, die "kein Rebuild je löscht" schützen sollte. Alternativ missversteht ein Backtest-Leser die Repo-Kopie als Quelle und rechnet auf dem veralteten Stand, während die ml-Projektionen aus `DATA_DIR` entstehen.

**Fix (Konvention Daten-Ownership, zwei Sätze):** Sync-Regel festschreiben: Bootstrap-Richtung Repo-Kopie → leeres `DATA_DIR` als Seed (Teil des Import-Befehls aus F2 oder eigener CLI-Schritt), Sicherungs-Richtung `DATA_DIR` → Repo-Kopie nach jedem Freeze-Schritt als append-only Merge (Union je Namespace und Schlüssel, nie Überschreiben, Konflikt je identischem Schlüssel ist ein Befund). Besitzer benennen (Freeze-Schritt selbst oder explizites CLI-Kommando). Leser der App und der Pipeline lesen ausschließlich `DATA_DIR`, die Repo-Kopie ist nie Quelle eines Builds.

### F4 (high): Lizenz-Grenze übersieht die Git-Historie, und die Weitergabe ist kein deferred Ereignis, sondern der geplante Abnahme-Pfad (UJ-1)

**Stelle:** Konvention Attribution & Redistribution ("Erst bei Public-Stellung oder Weitergabe greift die Lizenz-Grenze: dann ohne Datenbestand oder über das Quellen-Filter-Profil"), Deferred ("Wiedervorlage: Public- oder Hosting-Entscheidung"), AD-2 ("ein Schema-Bump erzwingt einen neuen Beispiel-Snapshot") gegen PRD UJ-1 ("Sandra ... bekommt den **Repo-Link** aus einer Bewerbung", Head of Data eines Sportdaten-Unternehmens) und FR-49/FR-50 (realisieren UJ-1, Epic 9, Schlusswoche).

**Konstruiertes Paar:**

- Unit A (Repo-Betrieb, buchstabengetreu): committet den Voll-Build inklusive gescrapter Sofascore-, WhoScored- und FBref-Bestände, und bei jedem Schema-Bump einen weiteren (jeder Bump erzwingt laut AD-2 einen neuen Beispiel-Snapshot, jede Fassung bleibt für immer in der Historie, das Repo wächst monoton um Voll-Builds).
- Unit B (Weitergabe-Vollzug): erfüllt "dann ohne Datenbestand" wörtlich per Lösch-Commit vor dem Versand des Repo-Links. Die Historie behält jeden je committeten gescrapten Bestand, die Empfängerin (ausgerechnet Head of Data eines Sportdaten-Unternehmens) hat per `git log` vollen Zugriff. Die Lizenz-Grenze ist dem Buchstaben nach eingehalten und dem Zweck nach vollständig verfehlt.

Verschärfend: die Deferred-Zeile behandelt die Weitergabe als optionale Zukunftsentscheidung ("Wiedervorlage: Public- oder Hosting-Entscheidung"), aber UJ-1 ist die zentrale Showcase-Journey des PRD und Epic 9 ihr fest eingeplanter, timebox-geschützter Abschluss. Der Trigger feuert also planmäßig am Projektende, und die dann nötige Sanierung (History-Rewrite oder frisches Repo) fällt in die Schlusswoche, den laut Epics schlechtesten Zeitpunkt.

**Fix (eine Entscheidung, zwei Formulierungsorte):** Entweder den Voll-Build aus der Git-Historie heraushalten (Repo-Kopie als Release-Asset, LFS-extern oder dokumentierter Download-Schritt im Quickstart, dann bleibt "Checkout plus Start-Script" fast unverändert), oder in der Konvention festhalten, dass Weitergabe die Historie einschließt (Weitergabe heißt frisches Repo oder History-Purge) und die Deferred-Wiedervorlage von "Public- oder Hosting-Entscheidung" auf "Epic 9 / vor Versand des Repo-Links" vorziehen. Der PO-Entscheid (privates Repo, Voll-Build jetzt) bleibt in beiden Varianten unangetastet, nur der Kipp-Zeitpunkt wird ehrlich.

### F5 (medium): Query-Key-Taxonomie ist für die umbenannte Kandidatenliste nicht mehr korrekt

**Stelle:** AD-8 ("Hybrid-Ressourcen (Fit-Score, Kandidatenliste) keyen (snapshot_id, Profil-Änderungsstand)") gegen AD-5 ("eine manuell kuratierte **Nutzer-Store-Liste**").

Als die Ressource noch ein systemgeneriertes Ranking war, war der Key exakt richtig: reine Funktion aus Snapshot und Profil. Die Neufassung gibt der Ressource einen dritten Input, den Listeninhalt selbst, und der steht nicht im Key.

**Konstruiertes Paar:**

- Unit A (Frontend-Dev, AD-8 wörtlich): keyt (snapshot_id, Profil-Änderungsstand). Die Mutation "Zur Kandidatenliste hinzufügen" (aus dem Spielerprofil heraus, UX-Lesart in FR-35) ändert weder Snapshot noch Profil, kein Key-Bestandteil kippt. Die Invalidierungs-Klausel "invalidieren per Mutation" hängt im AD-8-Wortlaut nur an den reinen Nutzer-Store-Ressourcen. Buchstabengetreu bleibt der Cache stehen, der hinzugefügte Kandidat erscheint erst beim nächsten Snapshot- oder Profil-Wechsel.
- Unit B (zweiter Frontend-Dev, AD-5 wörtlich): liest "Nutzer-Store-Liste", klassifiziert die Ressource als Nutzer-Store-Ressource, keyt ohne snapshot_id und invalidiert per Mutation. Zwei legale Klassifikationen derselben Ressource mit verschiedenen Key- und Invalidierungs-Regimen.

**Fix (AD-8 ein Halbsatz):** Hybrid-Ressourcen keyen (snapshot_id, Profil-Änderungsstand) und invalidieren zusätzlich per Mutation ihrer Nutzer-Store-Anteile (Profil-Edit, Kandidat hinzufügen oder entfernen). Damit ist die Hybrid-Klassifikation der Kandidatenliste wieder eindeutig und vollständig.

### F6 (medium): Capability Map routet FR-35 weiter über "api On-Demand" und "AD-5 (Ausnahme 1)"

**Stelle:** Capability Map, Zeile "Transfer-Fit (FR-32 bis 35) | api On-Demand + Nutzer-Store | AD-4, AD-5 (Ausnahme 1), AD-9".

AD-5 sagt seit heute explizit, dass FR-35 keine Ausnahme und kein Modell ist. Die Map sagt für dieselbe FR weiter "On-Demand" und "Ausnahme 1". Ein Dev-Agent, der (wie üblich) über die Map einsteigt, baut die Kandidatenliste als On-Demand-Rechnung, ein Dev-Agent auf AD-5 baut die reguläre Nutzer-Store-Query. **Fix:** Zeile präzisieren, etwa "api On-Demand (FR-33/34) + Nutzer-Store-Query (FR-35) | AD-4, AD-5 (Ausnahme 1 nur FR-33/34), AD-9".

### F7 (medium): "Beispiel-Snapshot nie löschbar" hat kein Erkennungsmerkmal mehr

**Stelle:** AD-2 Aufräumregel ("die letzten N Versionen bleiben liegen, aktive und Beispiel-Snapshot sind nie löschbar") gegen AD-2 neu ("Der Beispiel-Snapshot ist ein **regulärer Voll-Build**").

Vor der Kippung war der Beispiel-Snapshot ein unterscheidbares Artefakt (Filter-Profil-Build). Als regulärer Voll-Build ist er von jedem anderen Build in `data/snapshots/` ununterscheidbar: nichts im Verzeichnisnamen, Manifest oder Pointer markiert ihn. Unit A (Aufräum-Schritt, buchstabengetreu "letzte N plus aktiv") löscht ihn nach N weiteren Builds, weil kein Prädikat "ist Beispiel-Snapshot" existiert. Unit B (Test-Suite, Konvention Tests) verliert ihre kanonische Fixture. **Fix:** Marker definieren, am saubersten ein `example.json`-Pointer analog `active.json` (Schreiber: Pipeline, gesetzt beim Export der Repo-Kopie) oder ein Manifest-Flag. Damit bekommt auch F2s Import-Befehl ein eindeutiges Ziel.

### F8 (medium): epics.md-Restatements führen noch die alte Beispiel-Snapshot-Fassung

**Stelle:** epics.md AR-4 ("Beispiel-Snapshot ist ein regulärer Build **mit Quellen-Filter-Profil (nur weitergabefähige Lizenzen)**") und Epic-1-Hinweis ("Beispiel-Snapshot-Mechanik (Quellen-Filter-Profil, AR-4) gehört zu FR-45").

Beides widerspricht dem geänderten AD-2 (Voll-Build ohne Lizenz-Filter, Filter-Profil deferred). Ein Dev-Agent auf Story 2.6 (Fixture-Erzeugung) liest AR-4 und baut die gefilterte Variante, die Test-Erwartungen gegen den Spine (volle Coverage aller Quellen im Manifest) divergieren. Außerhalb des Spine, aber von den Änderungsbündeln direkt verursacht und derselbe Drift-Typ, den die Vorrunde bei AR-9 fand. **Fix:** AR-4 und den Epic-1-Hinweis auf den neuen AD-2-Stand nachziehen.

### F9 (low): Reihenfolge der Kandidatenliste nur negativ definiert

AD-5 sagt, was nicht gilt (keine Score-Sortierung, kein Ranking), aber nicht, was gilt. Unit A liefert DB-Order (instabil über Snapshots und Rebuilds), Unit B erwartet stabile Kurations-Reihenfolge (PRD-Resolution UJ-3: "beim nächsten Öffnen wieder da"). **Fix:** Aufnahme-Zeitpunkt als Default-Reihenfolge festschreiben, ein Halbsatz in AD-5 oder AD-4.

### F10 (low): Test-Fixture-Pfad doppeldeutig

Konvention Tests: "der Beispiel-Snapshot ist die kanonische Test-Fixture". Seit es zwei physische Exemplare gibt (Repo-Kopie, typischerweise auf /mnt/c und damit 9p, und der `DATA_DIR`-Bestand), ist offen, gegen welches pytest läuft. Unit A testet gegen die Repo-Kopie (läuft ab Checkout, aber auf 9p), Unit B verlangt den Import nach `DATA_DIR` als Test-Vorbedingung. **Fix:** Fixture-Exemplar und Zugriffsweg benennen (naheliegend: Repo-Kopie read-only, DuckDB-Reads auf 9p sind unkritisch, das /mnt/c-Verbot zielt auf SQLite-Locking des lebenden Bestands).

---

## Explizit geprüfte Angriffe ohne Befund

- **Filter-Ort API vs. Frontend:** AD-5 verortet das Filtern eindeutig in der API ("als reguläre Query"), kein Widerspruch zu AD-8. Das Loch ist allein Optionalität und NULL-Semantik (F1), nicht der Ort.
- **Fit-Score-Anzeige je Kandidat (PRD FR-35):** N On-Demand-Rechnungen je Listen-Render sind über Ausnahme 1 gedeckt, beide Bauweisen (Scores im Listen-Endpoint eingebettet vs. Einzel-Requests je Kandidat) bleiben kontraktkompatibel. Perf-Frage für die Baustufe, kein Inkompatibilitäts-Paar.
- **"Lokal gespeichert" (PRD FR-32/FR-35) vs. Nutzer-Store:** AD-4 nennt Kandidatenlisten explizit als app.db-Zeilen und bindet FR-35, der Spine entscheidet die PRD-Formulierung eindeutig gegen localStorage. Kein Loch.
- **AD-5-Ausnahmen-Schrumpfung:** Wortlaut ("Genau zwei", FR-35-Negativsatz) ist mit PRD FR-35 neu, AD-4 und dem ER-Diagramm (CLUB_PROFILE → CANDIDATE_LIST als Nutzer-Store) konsistent. Binds (FR-33 bis FR-36) bleiben korrekt, die Negativ-Aussage gehört zum Bind.
- **Positionsbedarf-Filter:** läuft über das kanonische Positionsgruppen-Enum (AD-9, eine Quelle für Profilformular und Query). Kein zweites Taxonomie-Paar konstruierbar.
- **Einziger Schreiber am lebenden Ledger:** unverändert der Build-Freeze-Schritt, die Namespace-Regeln der Vorrunde (F2 alt) sind eingearbeitet und tragen. Das neue Loch betrifft nur die Repo-Kopie (F3).
- **News-Archiv-Backup:** die Aussage (raw/ nie im Repo, eigener Backup-Pfad nötig) ist in sich konsistent und ehrlich als offene Betriebsaufgabe markiert, kein Unit-Paar konstruierbar.
- **Regressionen im doppelt gereviewten Rest:** keine weiteren gefunden. Geprüft: AD-2-Staging- und Aufräumregeln (nur F7 kippt durch die Voll-Build-Gleichstellung), AD-4-Absenz-Regeln, AD-7-Absenz-Enum, Deferred-Tabelle (Kurations-Zeile und neue Filter-Profil-Zeile in sich stimmig, nur der Wiedervorlage-Zeitpunkt kollidiert mit UJ-1, F4), Vorrunden-Fixes (Spielstatus, Ledger-Namespaces, Minuten-Tupel) unversehrt.

---

## Empfehlung

pass_mit_fixes. F1 und F5 vor Baustufe Transfer-Fit (Epic 6) im AD-5/AD-8-Wortlaut schließen. F2, F3 und F7 gehören zusammen in einen AD-2/Ownership-Edit (Import-Befehl, Sync-Regel, Beispiel-Marker) und sollten vor dem ersten Snapshot-Build (Epic 1/2) stehen, weil Start-Script und Fixture darauf bauen. F4 ist eine PO-Rückfrage mit zwei sauberen Auswegen und sollte vor dem ersten Voll-Build-Commit entschieden sein, danach ist die Historie nicht mehr billig zu heilen. F6, F8, F9 und F10 sind Einzeiler im selben Edit.
