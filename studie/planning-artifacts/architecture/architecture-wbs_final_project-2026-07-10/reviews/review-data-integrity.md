# Review: Daten-Integrität — ARCHITECTURE-SPINE.md

- Datum: 2026-07-10
- Linse: Datenmodell-Rückgrat, Löcher mit echtem Divergenz- oder Korruptions-Risiko
- Bewertet als: terser Konsistenz-Vertrag (Spine), nicht als Solution-Design-Doku
- Verdict: **pass_mit_fixes**

Das Rückgrat ist tragfähig: kanonische IDs, Schema-Namensräume, State-Grenze, typisierte Absenz und das Koordinatensystem sind als Invarianten sauber gesetzt. Vier Löcher haben aber echtes Divergenz- oder Korruptions-Risiko, eines davon kritisch. Alle Fixes sind Ein- bis Drei-Satz-Ergänzungen am Spine, kein Umbau des Paradigmas.

---

## Findings

### F1 [critical] Physischer Ort der eingefrorenen Prognose-Historie ist undefiniert

**Wo:** AD-2 + AD-5.

**Problem:** AD-5 verlangt insert-only für alle Pre-Match-Prognosen ("nach Anpfiff nie verändert, spätere Builds werten eingefrorene Zeilen gegen reale Ergebnisse aus"). AD-2 sagt aber: jede Snapshot-Version ist eine eigene, frisch gebaute DuckDB-Datei, und Builds konsumieren den Bestand aus `data/raw/`. `ml.predictions` ist ein Pipeline-Rechenergebnis, kein Rohdatum, es liegt also nicht in `data/raw/`. Damit hat die kumulative Prognose-Historie keinen definierten physischen Ort, der einen Rebuild überlebt. Zwei unabhängig bauende Einheiten lösen das zwangsläufig verschieden: Einheit A rechnet Prognosen je Build neu (ein umtrainiertes Modell überschreibt still die Historie, Hindsight-Bias, der Backtest FR-13 bis FR-16 wird wertlos), Einheit B erfindet einen Carry-Forward aus dem Vorgänger-Snapshot. Genau dieses Problem hat der Spine für News erkannt und gelöst (kumulativer append-only Bestand in `data/raw/`), für Prognosen fehlt das Pendant. Das ist die eine Stelle, an der die Invariante wie formuliert physisch nicht durchsetzbar ist.

**Fix:** Analog zum News-Bestand einen kumulativen Prognose-Ledger als Invariante festschreiben: append-only Bestand außerhalb der Snapshot-Verzeichnisse (z. B. `data/raw/predictions/` oder eigener Ledger), kein Aufräum- oder Rebuild-Schritt darf ihn löschen. Der Snapshot-Build kopiert ihn unverändert nach `ml.predictions` und ergänzt neue Zeilen nur für Partien mit Anpfiff nach Stichtag. Gilt gleichlautend für Aufstellungs-Prognose und Spieler-Forecast (AD-5 nennt alle drei als insert-only).

### F2 [high] Widerruf-Semantik im Match-Status-Lebenszyklus fehlt

**Wo:** AD-3 + AD-4.

**Problem:** Der Lebenszyklus auto/review/manual/unmatched kennt nur den Hinweg. Ob eine bestätigte Entscheidung (manual oder bestätigtes auto) später widerrufen werden kann, was ein Widerruf im Audit-Trail bedeutet und was beim nächsten Build gilt, ist undefiniert. Da der Nutzer-Store der einzige Rückkanal ist und die Pipeline Entscheidungen als Override konsumiert, divergieren API und Pipeline sofort, wenn eine Seite "Entscheidung ist final" und die andere "letzte Entscheidung gewinnt" implementiert. Folgeschaden: Eine falsche manuelle Zuordnung (Statistiken von Spieler A hängen an Spieler B) wäre ohne Widerrufsregel dauerhaft einzementiert. Abgeleitete `ml`-Artefakte heilen zwar beim Rebuild von selbst, die eingefrorenen Prognose-Zeilen aus F1 aber per Definition nicht, ihr Umgang muss ausgesprochen sein.

**Fix:** Drei Sätze in AD-4: Mapping-Entscheidungen im Nutzer-Store sind append-only, je (Quelle, Quell-ID) gewinnt die jüngste Entscheidung, ein Widerruf ist eine neue Entscheidung (zurück auf review oder unmatched, alte Zeilen bleiben als Audit-Trail stehen). Abgeleitete `ml`-Artefakte korrigieren sich beim nächsten Build. Eingefrorene Prognose-Zeilen bleiben unverändert, ihre Datenlage ist über `model_version` plus Feature-Set-Referenz (AD-11) und `snapshot_id` rekonstruierbar.

### F3 [high] "Anpfiff nach Snapshot-Stichtag": kein kanonischer Stichtag definiert

**Wo:** AD-2 (Stichtag je Quelle) vs. AD-5 (ein "Snapshot-Stichtag", Singular).

**Problem:** Das Manifest führt Stichtage je Quelle, und die refresh-CLI ist je Quelle einzeln retry-bar (AD-6). Auseinanderlaufende Quell-Stichtage sind also der Normalfall, nicht der Sonderfall. Welcher Stichtag definiert dann "kommende Partie" und die Insert-only-Grenze "vor Anpfiff geschrieben"? Eine Partie kann nach dem Sofascore-Stichtag, aber vor dem FBref-Stichtag liegen. Wenn Pipeline (Freeze-Entscheid) und API (Kommend-Klassifikation) hier verschiedene Uhren nutzen, wird dieselbe Partie in einem Teil des Systems als kommend prognostiziert und im anderen als vergangen ausgewertet.

**Fix:** Einen globalen Snapshot-Stichtag als Pflichtfeld im Manifest festschreiben (Vorschlag: der Stichtag der Spielplan-Quelle, alternativ das Minimum über die Pflichtquellen) und ihn zur einzigen Referenz für "kommende Partie" und die Insert-only-Grenze erklären. Die Quell-Stichtage bleiben reiner Datenstands-Ausweis (AD-7 `meta`).

### F4 [high] Koordinaten-Orientierung mehrdeutig: Team-Perspektive vs. ein gemeinsamer Frame

**Wo:** AD-10.

**Problem:** "Spielrichtung normalisiert links → rechts" ist für eine einzelne Partie nicht eindeutig: zwei Teams greifen in entgegengesetzte Richtungen an und wechseln zur Halbzeit die Seiten. In einem gemeinsamen Frame können nicht beide Teams links → rechts spielen. Heatmaps brauchen team-perspektivische Normalisierung (Angriffsrichtung immer gleich), das 2D-Replay und die CV-Homographie brauchen einen absoluten gemeinsamen Frame. Beide Konsumenten sind in AD-10 gebunden, die Speicher-Konvention entscheidet aber niemand. Ergebnis ohne Festlegung: gespiegelte zweite Halbzeiten oder Heatmaps aus CV- und Event-Daten, die spiegelverkehrt zueinander liegen. Das ist exakt das Risiko, das AD-10 laut eigenem Prevents-Feld verhindern soll.

**Fix:** Eine Speicher-Konvention fixieren plus Ableitungsregel für die andere Sicht. Vorschlag: Speicherung match-absolut in einem Frame (Seitenwechsel beim Ingest aufgelöst, Angriffsrichtung je Team und Periode als Feld), team-perspektivische Normalisierung ist reine Ableitung im Precompute bzw. in der Chart-Schicht. CV-Homographie liefert denselben absoluten Frame.

### F5 [medium] Referenz-Integrität Nutzer-Store → Snapshot bei Entitäts-Verlust undefiniert

**Wo:** AD-4 + AD-8.

Ein Kandidat referenziert per `player_id` einen Spieler, den der neue aktive Snapshot nicht mehr enthält (Coverage-Änderung, DQ-Filter, Quelle weggefallen). Der Spine sagt nicht, ob die API dann fehlerhaft joint, die Zeile still verschwindet oder Absenz liefert. Fix, ein Satz in AD-4: Nutzer-Store-Referenzen werden bei Snapshot-Wechseln nie gelöscht oder kaskadiert, eine im aktiven Snapshot fehlende Entität rendert als typisierte Absenz `not_covered` (AD-7), die Nutzer-Zeile bleibt sichtbar und überlebt den nächsten Wechsel.

### F6 [medium] Modell-Artefakt-Ablage widerspricht "genau eine DuckDB-Datei plus manifest.json"

**Wo:** AD-2 + AD-5.

Das Manifest referenziert Modell-Artefakte und die API lädt sie für die zwei On-Demand-Ausnahmen. AD-2 erlaubt im Snapshot-Verzeichnis aber wörtlich nur DuckDB plus Manifest. Wo die serialisierten Artefakte physisch liegen, ist offen. Liegen sie in einem geteilten Ort und Training überschreibt sie, zeigt das Manifest des aktiven Snapshots auf veränderte oder verschwundene Gewichte, das Serving der Ausnahmen wird still inkonsistent. Fix: AD-2-Wortlaut anpassen, Artefakte versioniert ins Snapshot-Verzeichnis (z. B. `models/`) oder in einen versionierten Store, nie überschreiben solange ein Manifest sie referenziert.

### F7 [medium] Mehrere insert-only-Zeilen je Partie: Auswahlregel fehlt

**Wo:** AD-5 + ER-Seed (`GAME ||--o{ PREDICTION`).

Insert-only plus mehrere Builds vor Anpfiff ergibt zwangsläufig mehrere Prognose-Zeilen je Partie. Welche zählt für Anzeige und Treffer-Ableitung? Ohne Regel bewertet der Backtest womöglich alle Zeilen, während das UI die jüngste zeigt, die Accuracy-Zahlen divergieren. Fix, ein Satz in AD-5: die jüngste vor Anpfiff geschriebene Zeile ist kanonisch für Anzeige und Auswertung, ältere bleiben als Historie stehen.

### F8 [medium] 0-vs-NULL an der Ingest-Grenze nicht abgesichert

**Wo:** AD-7 + Konvention "Fehler & Lücken".

"`null` heißt unbekannt, nie 0" ist auf API-Ebene sauber, greift aber nur, wenn die `stats`-Tabellen die Unterscheidung noch besitzen. Quellen liefern 0 auch für Metriken, die sie in einer Liga gar nicht erfassen. Rutscht so eine Schein-0 in `stats`, vergiftet sie Perzentil-Pools und Ratings, und keine API-Regel kann das reparieren. Fix, ein Satz bei AD-7 oder in der Konvention: beim Ingest wird jeder Metrik-Wert außerhalb der ausgewiesenen Quell-Coverage (`meta`) zu NULL, nie zu 0. Die Coverage-Matrix existiert bereits im Manifest, sie muss nur als Ingest-Pflicht gebunden werden.

### F9 [low] ER-Seed: MATCH_RATING ohne GAME-Beziehung

Der Seed besitzt laut eigenem Anspruch Namen und Beziehungen. `MATCH_RATING` hängt nur an `PLAYER`, ein Match-Rating ohne Spiel-Bezug ist aber sinnlos. Fix: `GAME ||--o{ MATCH_RATING` ergänzen.

### F10 [low] News-Ledger: nicht wiederbeschaffbar, aber ohne Sicherungs-Invariante

AD-2 erklärt den News-Bestand für nicht wiederbeschaffbar und verbietet das Löschen, `data/` ist aber gitignored und liegt als Einzelkopie auf einer WSL2-Maschine. Ein Plattendefekt löscht ihn regelkonform. Für ein 4-Wochen-Portfolio-Projekt reicht ein Satz: der News-Ledger ist Teil jedes Export- oder Backup-Pfads (lizenzkonform, er enthält ohnehin nur Metadaten).

---

## Nicht bemängelt (geprüft, trägt)

- NULL-Semantik API → Frontend: zweistufige Absenz plus Feld-NULL ist als Vertrag vollständig (nur die Ingest-Seite fehlt, F8).
- Prüf-Queue-Overlay (entschieden sofort sichtbar, wirksam ab nächstem Build): sauber als Overlay-Semantik definiert, kein Loch.
- Zeit-Konvention (UTC, Perioden-Tupel statt Integer-Minute): deckt 45+2 und Zeitzonen ab.
- Snapshot-Wechsel-Atomarität (Staging, DQ-Gate, Pointer nach Job-Ende, Query-Invalidierung über `snapshot_id`): konsistent über AD-2, AD-6 und AD-8.
- Wettbewerbs-Codes und Saison-Integer als kuratierte Ausnahmen vom Transfermarkt-Anker: explizit und versioniert, kein Divergenz-Risiko.

## Verdict-Begründung

pass_mit_fixes. Das Paradigma und die State-Grenzen halten. F1 ist als einziger Befund kritisch, weil die Insert-only-Invariante ohne physischen Ledger nicht durchsetzbar ist und der Backtest darauf steht, der Fix ist aber eine lokale Ergänzung nach dem bereits vorhandenen News-Muster. F2 bis F4 sind Ein-Satz-Festlegungen, die vor Baustufe 2 (erster Snapshot-Build) bzw. vor den Koordinaten-Konsumenten in den Spine gehören.
