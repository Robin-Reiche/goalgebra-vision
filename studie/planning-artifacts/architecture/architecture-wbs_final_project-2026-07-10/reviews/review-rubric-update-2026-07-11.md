---
review: rubric-walker (update-gate)
target: ARCHITECTURE-SPINE.md (Stand 2026-07-11, drei AD-5-Amendments)
date: 2026-07-11
verdict: pass_mit_fixes
findings: 5 (1 high, 1 medium, 3 low)
scope: nur die drei Amendments aus dem Implementation-Readiness-Report 2026-07-11 (Empfehlung 3) plus Regressionen im unveränderten Rest
---

# Rubric-Review (Update-Gate): AD-5-Amendments vom 2026-07-11

Linse: Good-Spine-Checkliste, angewandt auf die drei nachgezogenen Stellen. Geprüft gegen den Report (Alignment-Warnings 7 und 8, Major 14), Story 6.3/6.4 und 7.1/7.2/7.4 in epics.md, PRD FR-1 bis FR-3, FR-34, FR-36 und die unveränderten Spine-Teile (AD-2, AD-4, AD-7, Zeit-Konvention, Daten-Ownership, Capability-Map, ER-Diagramm, Deferred).

## 1. Amendment-Durchgang

### Amendment 1: FR-34 in On-Demand-Ausnahme 1 — korrekt

Der neue Wortlaut ("Fit-Score, Transfererfolgs-Prognose (FR-34) und Kandidaten-Ranking gegen Vereinsprofile, alles Rechnungen mit Nutzer-Profil-Input") trifft Report-Warning 8 exakt und deckt beide Storys:

- Story 6.3 (Training) bleibt Pipeline-Sache über den unveränderten Schlusssatz von AD-5 ("Training lebt nur in der Pipeline, die API lädt ausschließlich serialisierte, im Manifest referenzierte Artefakte für die zwei Ausnahmen"). Genau das ist die Trennlinie, die Story 6.3 (Artefakt im Manifest mit model_version und Feature-Set-Referenz) und Story 6.4 ("ohne Training und ohne Pipeline-Import im Request-Pfad") voraussetzen.
- Die Genau-zwei-Invariante bleibt durchsetzbar, weil Ausnahme 1 prinzipiell begründet ist (Vereinsprofil-Input in der Rechnung) statt als Aufzählung zu wachsen. FR-33, FR-34 und FR-35 nehmen alle ein Vereinsprofil als Input, nichts anderes passt in die Klasse. Kein Aufweichen erkennbar.
- Konsistenz-Check bestanden: AD-7-Binds führen FR-34 bereits, die Capability-Map-Zeile Transfer-Fit (FR-32 bis 35) verweist unverändert auf AD-5 Ausnahme 1, das AR-8-Restatement in epics.md trägt den neuen Wortlaut schon wörtlich.

Kein Finding.

### Amendment 2: Ledger-Namespace je Prognose-Typ — richtig geschnitten, ein Wortlaut-Loch

Der Spieler-Namespace stimmt Zeichen für Zeichen mit Story 7.2 (epics.md Zeile 1661) überein: `data/predictions/player/`, Schlüssel (game_id, player_id, model_version, snapshot_id). Die Schnitt-Vollständigkeit ist gegeben: die drei Pre-Match-Prognose-Typen (1X2, Aufstellungs-Prognose, Spieler-Forecast) sind vollständig einsortiert. Die Aufstellungs-Prognose als Team-Artefakt passt in den Spiel-Namespace, weil Story 7.1 die beiden Team-Prognosen explizit in genau eine kanonische Ledger-Zeile je Spiel legt (Team ohne Datenbasis als Absenz in der Zeile vermerkt), der game_id-Schlüssel trägt das. Kein weiterer Prognose-Typ fällt durchs Raster: Transfererfolgs-Prognose und Fit-Score sind On-Demand und nie eingefroren, Momentum und Treffer-Ableitung sind keine Pre-Match-Prognosen, sondern reguläre ml-Artefakte. Daten-Ownership ("predictions/ nur der Build-Freeze-Schritt") und Backup-Konvention decken den neuen Teilbaum mit ab.

Aber: siehe F2, der Spiel-Namespace selbst ist intern unterbestimmt.

### Amendment 3: Spielstatus als Pipeline-Precompute — richtig verortet, Dreiteilung nicht total

Die Verortung ist sauber: Pipeline rechnet, API serviert unverändert, Frontend leitet nie ab. Das schließt Report-Warning 7 und ergänzt AD-4 (dessen Prevents "Frontend-eigene Statusableitungen" bekam damit erstmals eine positive Regel). Die Widerspruchsfreiheit zu AD-2 ist gegeben: der globale Snapshot-Stichtag bleibt die einzige Uhr, denn nur die anstehend-Klausel nutzt ihn, live und beendet leiten sich aus Datenpräsenz ab, was keine Uhr ist. AD-2s Formulierung "einzige Uhr für kommende Partie" deckt anstehend mit ab, weil beide Begriffe im Spine identisch definiert sind (Anpfiff nach Stichtag). AD-7 verträgt sich ebenfalls: fehlt die Spielminute im ingestierten Stand, greift Feld-Ebene null heißt unbekannt.

Aber: siehe F1, die drei Klauseln decken nicht jeden Spielzustand ab, und zwar ausgerechnet im Standardfall des Spieltags-Refreshs.

## 2. Findings

### F1 (HIGH, Amendment 3): Die Status-Dreiteilung ist nicht total, im Quell-Lag-Fenster fällt der normale Spieltags-Fall durch alle drei Klauseln

Die drei Definitionen (anstehend: Anpfiff nach Stichtag, beendet: Endstand liegt vor, live: laut Datenstand begonnen ohne Endstand) sind je positiv formuliert, ohne Fallback. Ein Spiel mit Anpfiff vor dem globalen Stichtag, das laut ingestiertem Datenstand nicht begonnen hat und keinen Endstand trägt, erfüllt keine der drei. Das ist kein exotischer Randfall, sondern der Standardfall eines Refreshs am Spieltag: Quelle um 15:00 gezogen, Spiele mit Anpfiff 15:30, Build endet 16:00 und setzt den globalen Stichtag. Alle 15:30-Spiele sind dann weder anstehend (Anpfiff vor Stichtag) noch live (Datenstand zeigt nicht begonnen) noch beendet. Dasselbe Loch trifft verlegte und abgesagte Spiele mit verstrichener Anstoßzeit ohne Daten. FR-1 verlangt je Spielzeile einen Status, der FR-2-Filter braucht jedes Spiel in genau einem der drei Töpfe, und die FR-2-Konsequenz ("gemäß Datenstand als anstehend oder beendet gezeigt", "nie fälschlich live") sagt für diesen Fall klar anstehend, was die aktuelle anstehend-Klausel aber ausschließt. Ein wörtlich implementierender Dev hat hier keinen gültigen Status, ein pragmatischer rät, und "live als Rest" wäre genau der Schein-Live-Status, den das Prevents-Feld verhindern will.

**Fix:** Statusableitung datenstand-first mit Fallback formulieren: beendet wenn Endstand vorliegt, live wenn laut Datenstand begonnen ohne Endstand, sonst anstehend (ausdrücklich auch dann, wenn der Anpfiff vor dem Stichtag liegt, der sichtbare Datenstand erklärt die Abweichung gemäß FR-2). Die Definition "kommende Partie" (Anpfiff nach globalem Stichtag) bleibt davon unberührt als Freeze- und Prognose-Scope-Grenze, die beiden Begriffe sind dann bewusst nicht mehr deckungsgleich: ein Lag-Fenster-Spiel ist anstehend in der Anzeige, bekommt aber im laufenden Build korrekt keine neue Prognose-Zeile mehr (Freeze vor Anpfiff bleibt gewahrt). AD-2 bleibt unangetastet.

### F2 (MEDIUM, Amendment 2): "Namespace je Prognose-Typ" ist angekündigt, aber für den Spiel-Namespace nicht eingelöst, die kanonische Zeile "je Spiel" ist über zwei Typen mehrdeutig

Der Satz verspricht einen Namespace je Prognose-Typ, liefert aber nur zwei für drei Typen: 1X2 und Aufstellungs-Prognose teilen sich "Spiel-Prognosen" mit identischem Schlüssel (game_id, model_version, snapshot_id) und ohne benannten Pfad, nur der Spieler-Namespace hat einen (`data/predictions/player/`). Zwei Lesarten sind möglich: ein gemeinsamer Spiel-Bestand, dann garantiert der Schlüssel Eindeutigkeit nur, solange model_version-Strings zufällig nie über Modelle hinweg kollidieren (implizit, genau die Kollisionsklasse, die das neue Prevents-Feld verhindern will), oder je Typ ein eigener Bestand, dann fehlen die Pfade. Zusätzlich ist die kanonische-Zeile-Regel "je Schlüssel (je Spiel bzw. je Spiel-Spieler-Paar)" für den geteilten Spiel-Namespace unterbestimmt: je Spiel existieren zwei kanonische Zeilen (eine 1X2, eine Aufstellung), die Badge und Aufstellungen-Tab getrennt lesen. Story 5.x ("je Spiel genau eine kanonische Zeile") und Story 7.1/7.4 meinen erkennbar je Typ, der Spine-Wortlaut sagt es nicht.

**Fix:** Entweder die Spiel-Namespaces benennen (etwa `data/predictions/1x2/` und `data/predictions/lineup/` neben `data/predictions/player/`) oder den Prognose-Typ in den Spiel-Schlüssel aufnehmen. Kanonische Zeile explizit je (Prognose-Typ, Spiel) bzw. je (Spiel, Spieler) formulieren. Eine Zeile Text, schließt die Kollision per Konstruktion statt per Konvention.

### F3 (LOW, Amendment 3): Die vorberechnete Spielminute ist nicht an die Minuten-Tupel-Konvention gebunden

Die Zeit-Konvention bindet nur die "Event-Minute" als Tupel (Periode, Minute, Zusatzminute). Die neue Spielminute im Status-Feld hat dieselbe 45+2-Ambiguität (live in der Nachspielzeit der ersten Halbzeit), ist aber formal nicht erfasst. Da Formatierung laut AD-7 ausschließlich Frontend-Sache ist, darf die API hier keinen fertigen String liefern, ein nackter Integer verliert die Periode. Divergenz-Risiko ist klein (der OpenAPI-Vertrag erzwingt genau eine Entscheidung), aber die Konvention sollte sie treffen statt der Pydantic-Modellierung im Vorbeigehen.

**Fix:** Halbsatz in der Zeit-Konvention oder in AD-5: die vorberechnete Spielminute folgt derselben Tupel-Konvention.

### F4 (LOW, Quell-Dokument): Das AR-9-Restatement in epics.md hinkt dem amendierten AD-5 jetzt hinterher

epics.md Zeile 158 (AR-9) führt weiter den alten Einheits-Schlüssel (game_id, model_version, snapshot_id) ohne Spieler-Namespace und "kanonische Zeile je Spiel". Story 7.2 selbst ist korrekt und ihr Vermerk "im Architecture Spine nachzuziehen" ist durch das Amendment erledigt, aber ein Dev, der nur die AR-Liste liest, bekommt den überholten Schlüssel. Kein Spine-Fehler, ein epics.md-Nachzieher.

**Fix:** AR-9 in epics.md um den Namespace-Satz ergänzen und den erledigten Nachzieh-Vermerk in Story 7.2 streichen oder als erledigt markieren.

### F5 (LOW, Kosmetik): ER-Diagramm kennt PREDICTION nur an GAME

Mit dem Spieler-Namespace ist PLAYER zu PREDICTION eine reale Beziehung (Schlüssel enthält player_id). Das Kern-Entitäten-Diagramm zeigt nur GAME ||--o{ PREDICTION. Bewusst grob gehaltene Sektion ("Attribute besitzt der Code"), daher nur Kosmetik.

**Fix:** Eine Kante PLAYER ||--o{ PREDICTION ergänzen oder bewusst weglassen.

## 3. Regressionen im unveränderten Rest

Keine gefunden. Die Amendments fassen ausschließlich AD-5 (Rule, Binds, Prevents) und das Frontmatter-Datum an. Gegengeprüft ohne Befund:

- AD-2 (einzige Uhr, Freeze-Grenze): referenziert AD-5 unverändert korrekt, keine Anpassung nötig.
- AD-4 (Prevents Frontend-Statusableitungen): komplementär zur neuen Verortung, kein Widerspruch.
- Capability-Map: Spielübersicht (FR-1 bis 4) verwies schon vor dem Update auf AD-5, die Binds-Erweiterung um FR-1 bis FR-3 macht das Rückwärts-Tracing jetzt symmetrisch. Transfer-Fit-Zeile unverändert stimmig.
- Daten-Ownership und Backup-Konvention decken `data/predictions/player/` als Teilbaum von `predictions/` ab.
- Deferred: kein Eintrag durch die Amendments divergenzfähig geworden. Der Escape-Hatch-Eintrag (Transfermarkt-game_ids vor Anpfiff) gilt für den Spieler-Namespace unverändert mit, player_ids sind für abgedeckte Spieler ohnehin vorhanden.
- Keine neue stumme Dimension: die Amendments entscheiden, statt Fragen aufzumachen (mit Ausnahme der zwei benannten Löcher F1 und F2).

## 4. Verdict

**pass_mit_fixes.** Alle drei Amendments treffen die Report-Befunde und sind mit Spine, PRD und epics.md konsistent verdrahtet. F1 muss vor dem Bau der Spielübersichts- und Status-Strecke geschlossen werden, weil die Dreiteilung wie geschrieben den Standard-Spieltags-Refresh nicht abdeckt und FR-1/FR-2 dort direkt dranhängen. F2 ist ein Ein-Zeilen-Fix mit Kollisionsschutz per Konstruktion. F3 bis F5 sind kleine Nachzieher ohne Blockier-Wirkung.
