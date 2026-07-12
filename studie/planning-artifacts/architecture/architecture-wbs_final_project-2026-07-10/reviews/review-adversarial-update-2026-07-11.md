# Adversarial Review — Update-Gate 2026-07-11 (AD-5-Amendments)

**Linse:** Adversar. Konstruktion von Unit-Paaren eine Ebene unter dem Spine, die jede AD buchstabengetreu befolgen und trotzdem inkompatibel bauen.
**Scope:** Die drei AD-5-Amendments vom 2026-07-11 (FR-34 in Ausnahme 1, Ledger-Namespace je Prognose-Typ, Spielstatus-Ableitung). Der unveränderte Rest nur auf Regressionen.
**Geprüfte Quellen:** ARCHITECTURE-SPINE.md (Stand 2026-07-11), implementation-readiness-report-2026-07-11.md (Warnings 7/8, Major 14, Empfehlung 3), epics.md (AR-8, AR-9, Stories 5.2, 6.3, 6.4, 7.1, 7.2), PRD (FR-1 bis FR-3, FR-34, FR-36), .memlog.md (Amendment-Einträge).

**Verdict: pass_mit_fixes** — die drei Amendments treffen die Report-Befunde und sind quellenkonsistent, reißen aber an zwei Stellen neue, buchstabengetreu ausnutzbare Löcher auf. Beide sind mit geschärftem AD-5-Wortlaut lokal schließbar, kein Strukturproblem.

---

## Befunde

### F1 — high — Spielstatus: Dreiteilung ist nicht total und "laut Datenstand begonnen" ist doppeldeutig

**Stelle:** AD-5, Amendment 3 ("anstehend: Anpfiff nach Stichtag, beendet: Endstand liegt vor, live: laut Datenstand begonnen ohne Endstand").

**Konstruiertes Paar:**
Spiel mit Anpfiff 15:30, globaler Snapshot-Stichtag 22:00, Quelle für In-Spiel-Daten beim Ingest ausgefallen (Datenstand je Quelle 14:00). Kein Endstand, keine Events.

- Unit A (Pipeline, Lesart 1): Der Spielplan ist ingestierte Daten. "Laut Datenstand begonnen" heißt: Anstoßzeit liegt vor dem Stichtag, also begonnen. Ohne Endstand → **live**. Das ist exakt der uhrzeitbasierte Schein-Live-Status, den FR-2 verbietet und den das Amendment laut eigenem Prevents-Eintrag verhindern soll, nur diesmal von der Pipeline gerechnet statt vom Frontend.
- Unit B (Pipeline, Lesart 2): "Begonnen" verlangt In-Spiel-Daten (Zwischenstand, Events). Die fehlen. Anpfiff ist nicht nach Stichtag, also nicht anstehend. Kein Endstand, also nicht beendet. Nicht begonnen laut Daten, also nicht live. Das Spiel fällt durch alle drei Definitionen → Unit B emittiert NULL oder eine typisierte Absenz (AD-7 legt das nahe).
- Unit C (Frontend/API, Status-Filter FR-2): erwartet ein totales Drei-Enum für den Filter alle/live/beendet/anstehend. Gegen Unit A zeigt der Filter Schein-live, gegen Unit B bricht der Filter an einem vierten Zustand, den kein Dokument kennt.

Das PRD legt für genau diesen Fall die Antwort fest, die keine der Lesarten liefert: FR-2 "Ohne aktuellen Refresh werden Spiele des laufenden Tages gemäß Datenstand als **anstehend** oder beendet gezeigt". Der Spine-Wortlaut "anstehend: Anpfiff nach Stichtag" widerspricht dem für Spiele mit Anpfiff vor Stichtag ohne Daten.

**Fix (AD-5 schärfen):**
1. "Begonnen" definieren: begonnen heißt, In-Spiel-Daten liegen ingestiert vor (Zwischenstand, Events oder Spielminute), nie die geplante Anstoßzeit allein.
2. Totalität herstellen: ohne In-Spiel-Daten und ohne Endstand ist ein Spiel anstehend, auch wenn der Anpfiff vor dem Stichtag liegt (deckt den FR-2-Wortlaut). Damit explizit machen, dass Status-anstehend (Datenstand-basiert) und Ledger-"kommende Partie" (Stichtag-basiert, AD-2) an dieser Kante bewusst auseinanderfallen dürfen.

### F2 — high — Prognose-Ledger: zwei Prognose-Typen teilen Namespace und Schlüssel, die kanonische-Zeile-Regel kollabiert über Typen

**Stelle:** AD-5, Amendment 2 ("Namespace je Prognose-Typ: Spiel-Prognosen (1X2, Aufstellungs-Prognose) geschlüsselt (game_id, model_version, snapshot_id)" plus "Die kanonische Zeile je Schlüssel (je Spiel bzw. je Spiel-Spieler-Paar) ist die jüngste mit Stichtag vor realem Anpfiff").

Der Satz verspricht "Namespace **je Prognose-Typ**", legt dann aber zwei Typen (1X2 und Aufstellungs-Prognose) in denselben Namespace `data/predictions/` mit identischem Schlüssel ohne Typ-Feld. Die kanonische-Zeile-Regel sagt "je Spiel die jüngste vor Anpfiff", kollabiert also über model_version und snapshot_id und damit auch über die zwei Typen im selben Namespace.

**Konstruiertes Paar:**
Für game_id 4711 schreibt der Freeze-Schritt eine 1X2-Zeile (Freitag) und eine Aufstellungs-Zeile (Samstag, jünger, weil News-Anreicherung später lief).

- Unit A (Projektion 1X2 für Badge/Panel/Tabelle/Backtest): liest buchstabengetreu "die kanonische Zeile je Spiel = die jüngste mit Stichtag vor realem Anpfiff" im Namespace `data/predictions/` und erwischt die Aufstellungs-Zeile. Der 1X2-Backtest rechnet auf falschen Zeilen oder crasht am Shape.
- Unit B (Projektion Aufstellungs-Abgleich, Story 7.1): dieselbe Regel, kann die 1X2-Zeile erwischen. Beide Units befolgen den Wortlaut, bauen inkompatibel.
- Verschärfung: Nichts verlangt, dass model_version-Strings über Modellfamilien hinweg disjunkt sind. Kollidieren sie (beide Modelle "v3"), ist sogar der volle Schlüssel (game_id, model_version, snapshot_id) doppelt belegt, in einem append-only Primärbestand, den kein Rebuild je heilen darf.
- Zusatzloch Layout: `data/predictions/player/` ist ein Unterverzeichnis des Spiel-Namespace-Roots. Ein Spiel-Namespace-Leser, der `data/predictions/` rekursiv scannt (naheliegende Implementierung), mischt Spieler-Forecast-Zeilen in die Spiel-Sicht.

Die Kollision liegt latent auch in den epics (Story 5.2 und Story 7.1 schreiben beide nach `data/predictions/` mit identischem Schlüssel), der Spine ist der Ort, sie zu schließen.

**Fix (AD-5 schärfen):**
1. Namespace-Prinzip konsequent machen: entweder drei disjunkte Namespaces (`data/predictions/game-1x2/`, `data/predictions/game-lineup/`, `data/predictions/player/`) oder den Prognose-Typ als Schlüsselbestandteil festschreiben.
2. Kanonische Zeile je (Prognose-Typ, Schlüssel) definieren, nicht je Spiel.
3. Festhalten, dass Spiel-Namespace-Leser nie rekursiv über Unter-Namespaces lesen, oder die Namespaces symmetrisch als Geschwister anlegen.

### F3 — medium — Spielstatus: Sonderausgänge unentscheidbar, Spielabbruch bleibt per Definition ewig live

**Stelle:** AD-5, Amendment 3 ("beendet: Endstand liegt vor").

Ein im März abgebrochenes Spiel: laut Datenstand begonnen (Events bis Minute 60 liegen vor), ein Endstand liegt nie vor. Buchstabengetreu ist das Spiel in jedem künftigen Snapshot **live**, für immer. Der Status-Filter "live" auf einem drei Monate alten Datum zeigt es an, das verletzt den Geist von FR-2 ("nie fälschlich live") bei voller Buchstaben-Treue.

Weitere unentscheidbare Fälle, die Quell-Statusmodelle real führen: Wertung am grünen Tisch (Endstand liegt formal vor, aber ohne Spieldaten), Annullierung, Verlegung ohne neuen Termin (Anpfiff vergangen, keine Daten, fällt zusätzlich in F1). Zwei Pipeline-Units mappen dieselben Quell-Status verschieden (beendet vs. Absenz vs. live), die API kann es nicht unterscheiden.

**Fix:** Das Status-Feld als core-eigenes Enum festschreiben (analog Job-Status-Enum in AD-6) mit definierter Mapping-Regel für Sonderausgänge, mindestens: abgebrochen/annulliert/verlegt sind nie live, und ein benannter Zielzustand (vierte Ausprägung oder typisierte Absenz). Verlängerung und Elfmeterschießen sind unkritisch (Endstand liegt nach Ingest vor), eine klarstellende Halbzeile ("Endstand = finales Resultat inklusive Verlängerung/Elfmeterschießen laut Quelle") kostet nichts.

### F4 — medium — "Forecasts" im Batch-Katalog erlaubt den Doppelbau der Transfererfolgs-Prognose

**Stelle:** AD-5, Batch-Default-Katalog ("... 1X2, Aufstellungs-Prognosen, **Forecasts**, Momentum") gegen Amendment 1 (Ausnahme 1 nennt FR-34).

**Konstruiertes Paar:**
- Unit A (Pipeline-Dev): liest "Forecasts" im Batch-Katalog, die Transfererfolgs-Prognose ist ein Forecast, und gegen echte Vereine (club_id, Snapshot-Entität) hängt sie nur von Snapshot-Daten ab. Der Batch-Default greift wörtlich: "Alles, was nur von Snapshot-Daten abhängt, rechnet die Pipeline vor." Unit A baut eine ml-Tabelle Spieler × Verein.
- Unit B (API-Dev): liest Ausnahme 1, baut den On-Demand-Endpoint gegen Vereinsprofile (Story 6.4). Beide Lesarten genügen AD-5, es entstehen zwei FR-34-Implementierungen mit verschiedenen Bezugsobjekten (echter Verein vs. Nutzer-Profil) und divergierenden Ergebnissen.

Abgemildert wird das durch drei Anker: Ausnahme 1 qualifiziert "gegen Vereinsprofile (alles Rechnungen mit Nutzer-Profil-Input)", die Capability Map routet FR-32 bis 35 auf "api On-Demand + Nutzer-Store" und Story 6.4 ist eindeutig. Das Loch ist der unqualifizierte Katalog-Begriff, und LLM-Dev-Agenten nehmen Kataloge wörtlich.

**Fix:** Im Batch-Katalog "Forecasts" durch "Spieler-Forecasts (FR-36)" ersetzen. Optional eine Halbzeile: die FR-34-Prognose existiert nur on demand gegen Vereinsprofile, der Güte-Report (AD-12, Story 6.3) auf Held-out-Jahrgängen bleibt davon unberührt Batch.

### F5 — low — Spielminute ohne Bindung an die Minuten-Tupel-Konvention

**Stelle:** AD-5, Amendment 3 ("Spielminute aus dem letzten ingestierten Stand") gegen Konvention Zeit & Zahlen ("Event-Minute als Tupel (Periode, Minute, Zusatzminute), nie Integer-Minute allein").

Die Konvention bindet wörtlich nur die Event-Minute. Eine Pipeline-Unit darf die Status-Spielminute buchstabengetreu als Integer 93 schreiben, das Frontend zeigt "93'" statt "90+3" und kollidiert mit jeder Event-Anzeige daneben. **Fix:** Status-Spielminute explizit an dasselbe Tupel binden.

### F6 — low — Doku-Drift durch die Amendments

- Structural Seed: `predictions/`-Zeile nennt den `player/`-Unter-Namespace nicht.
- ER-Diagramm: PREDICTION hängt nur an GAME, der Spieler-Forecast-Schlüssel enthält jetzt player_id.
- AD-2 nennt den globalen Stichtag "die einzige Uhr für 'kommende Partie' und die Freeze-Grenze", der Spielstatus ist seit Amendment 3 dritter Konsument und fehlt in der Aufzählung.
- Außerhalb des Spine: das AR-9-Restatement in epics.md (Zeile ~158) führt weiter nur den Spiel-Schlüssel, Story 7.2 verweist auf den Spine als nachzuziehen, was jetzt erledigt ist. Das Restatement sollte auf der epics-Seite nachgezogen werden, sonst liest ein Dev-Agent dort den alten Schlüssel.

---

## Explizit geprüfte Angriffe ohne Befund

- **Aufstellungs-Prognose enthält Spieler-Listen, Spiel- oder Spieler-Namespace?** Eindeutig geregelt: der Spine nennt die Aufstellungs-Prognose namentlich als Spiel-Prognose, Story 7.1 verlangt genau eine kanonische Ledger-Zeile je Spiel mit beiden Teams darin und Team-Absenz als Vermerk. Kein Interpretationsspielraum zwischen Freeze-Schritt und Projektion (das reale Loch ist die Typ-Kollision, F2).
- **Backtest (je Spiel) gegen Forecast-Güte-Report (je Spiel-Spieler-Paar):** getrennte Namespaces mit getrennten Schlüsseln, die kanonische-Zeile-Regel benennt beide Granularitäten. Kein Kollisionspaar konstruierbar.
- **Tages-Bucketing (Europe/Berlin, API) gegen Status (Pipeline, UTC-Stichtag):** orthogonal. Bucketing sortiert nach Anstoßzeit, Status ist ein serviertes Snapshot-Feld je Spiel, keine der Units kann die andere unterlaufen. Der Default "heute" im Frontend nutzt die Systemuhr nur zur Datumswahl, nicht zur Statusableitung, das ist konform.
- **Zwei Schreiber am Ledger:** Daten-Ownership-Konvention deckt `predictions/` als Teilbaum inklusive `player/` ab, weiter genau ein Schreiber (Build-Freeze-Schritt).
- **Amendment-Wortlaute gegen Quellen:** Ausnahme-1-Wortlaut identisch mit epics AR-8, Ledger-Schlüssel identisch mit Story 7.2, Spielstatus-Verortung deckt Report-Warning 7, Binds-Erweiterung um FR-1 bis FR-3 und die zwei Prevents-Einträge sind konsistent. "Kommende Partie heißt Anpfiff nach Stichtag" (AD-5) und Status-anstehend fallen nur an der F1-Kante auseinander, sonst deckungsgleich.
- **Regressionen im unveränderten Rest:** keine gefunden. Die Amendments berühren AD-2 (Stichtag-Konsumenten, siehe F6), AD-7 (Absenz-Enum unverändert tragfähig für no_prediction) und die Capability Map (Routing unverändert korrekt) ohne Widerspruch.

---

## Empfehlung

pass_mit_fixes. F1 und F2 vor dem nächsten Freeze-relevanten Bauschritt (Epic 5 bzw. Story 2.x Spielübersicht) im AD-5-Wortlaut schließen, beide sind Wortlaut-Schärfungen ohne Strukturänderung. F3 und F4 im selben Edit miterledigen, F5 und F6 sind Einzeiler.
