# Epic 10 Context: Spieler-Statistik-Datenschicht, Gefahren-Momentum und Quellen-Beobachtbarkeit

<!-- Generated from planning artifacts. Regenerate with compile-epic-context if planning docs change. -->

## Goal

Epic 10 ist die Datenschicht, die Epic 3, 4 und 7 heute nur voraussetzen. Es zieht je Spiel und Spieler die volle Match-Statistik aus der Statistik-Quelle (Zweikämpfe, Pässe, Torschüsse, xG und xA), jeden Schuss sekundengenau mit Position und Qualität, das Quell-Momentum für jedes gemappte Spiel statt für eine Handvoll gecachter, dazu Spielerfoto, volle Team-Kategorien und korrekt getrennte Tor-Arten. Gleichzeitig macht es den Bezug beobachtbar: die Quell-Zuordnung wird persistiert, jeder Lauf zählt seine Requests ins Manifest, die Quelle erscheint erstmals im Coverage-Report und ein unvollständiger Ingest fällt beim DQ-Gate durch, statt still ein halbes Spielerfeld zu liefern. Es entsteht hier auch, was Epic 4 unverändert wiederverwendet: Feature-Views, Pool-Definitionen, das kanonische 8er-Positionsgruppen-Enum und der Zero-vs-NULL-Vertrag. Gebaut wird das Epic direkt nach Epic 2 und vor Epic 3.

## Stories

- Story 10.1: Beobachtbarer und resumierbarer Quellen-Backfill
- Story 10.2: Spieler-Match-Statistik aus Sofascore-lineups mit deterministischer ID-Brücke
- Story 10.3: Schussdaten, flächendeckendes Quell-Momentum und Tor-Art
- Story 10.4: Spielerfotos, volle Team-Statistiken und kompakte Aufstellung

## Requirements & Constraints

- Quellen-Disziplin: cache-first, strikt sequenziell je Quelle, mindestens 1 Sekunde Drossel, keine Parallelisierung. Tagesbudget je Quelle und Phase bleibt bei 400 Requests. Der einmalige Backfill je Fenster-Stufe ist die einzige dokumentierte Ausnahme und hat ein eigenes Budget. Historische Daten werden genau einmal geholt, ein Re-Scrape derselben Zeile ist ein Fehler.
- Gesundheitsbezogene Felder aus Quell-Payloads (Ausfallgründe, Verletzungsklartexte) werden schon beim Cache-Write verworfen und erreichen den Rohbestand nie (Art. 9 DSGVO). Der Strip muss stehen, bevor der erste Backfill-Request rausgeht.
- Fehlerpfad zweistufig: 404 auf ein einzelnes Spiel geht in den Negativ-Cache und überspringt dieses Spiel, 403 oder 429 stoppt die Phase dieser Quelle sofort. Andere Quellen laufen weiter, es gibt keinen Gesamtabbruch. Resume aus dem Cache ohne Zusatzargument kostet null Requests für bereits geholte Spiele.
- Momentum: Primärquelle ist der unveränderte Quell-Graph je gemapptem Spiel. Fehlt er, rendert als gekennzeichneter Fallback ein schussbasiertes Gefahren-Momentum. Tore, Karten und Wechsel sind Marker auf der Zeitachse, nie Impulse in der Kurve. Ohne jede Datenbasis wird die Sektion ausgeblendet, nie leer und nie mit Nullen gerendert. Die alte Event-Formel entfällt ersatzlos.
- Spielerfoto per Hotlink aus der Statistik-Quelle direkt im Browser, kein Download, kein Proxy, kein Byte Bilddaten im Repo, im Snapshot oder unter `seed/`. Initialen-Avatar bleibt der dokumentierte Fallback bei fehlender Quell-ID, Ladefehler und offline, ohne Layout-Sprung.
- Vollständigkeit als DQ-Kriterium: Unterdeckung je Ziel-Tabelle, Liga und Saison unterhalb der konfigurierten Schwelle ist ein kritischer Befund, das Gate wird rot und der Snapshot bleibt in Staging. Legitim nicht abgedeckte Kombinationen (Liga ohne Quelle, Saison außerhalb des Fensters) melden "nicht anwendbar" statt Fehlalarm.
- Alt-Snapshots ohne die neuen Tabellen und meta-Felder bleiben vollständig bedienbar. Fehlende Felder liefern typisierte Absenzen, nie 0 und nie 500.

## Technical Decisions

- Zugriff über den bestehenden endpunkt-agnostischen Sofascore-Client aus Epic 2, ohne Selenium und ohne neue Abhängigkeit. Genutzt werden `event/{id}/lineups`, `event/{id}/shotmap` und `event/{id}/graph` plus das Nachparsen bereits gecachter `event/{id}/statistics`.
- Die Quell-Zuordnung je Spiel wird als weitere Quelle in die bestehende `core.source_map_game` geschrieben, angelegt weiterhin genau einmal von der Mapping-Phase. Folge-Läufe lesen sie zuerst und fuzzen nur noch, was dort fehlt. Kanonisch bleibt die Transfermarkt-ID, die Quell-ID steht daneben.
- ID-Brücke Spieler: zwei deterministische Wege, der Schlüssel aus der reep-Mapping-Ressource und der Join über (game_id, Seite, Trikotnummer) gegen die Aufstellungs-Tabelle. Widersprüche und doppelte Trikotnummern gehen in die Prüf-Queue, nichts gewinnt still. Der Fuzzy-Fallback ist auf diesem Pfad bewusst nicht zugelassen, Unmappbares bleibt unmatched.
- Neue stats-Tabellen: `stats.player_match_stats` (eine Zeile je Spieler und Spiel), `stats.game_shot`, `stats.player_match_rating_ref` und `stats.game_momentum`. Jede Zeile trägt ihre Herkunfts-Spalte mit Quelle, Endpunkt und Abrufzeitpunkt.
- Das Referenz-Rating der Quelle liegt physisch getrennt in `stats.player_match_rating_ref`, ist in keiner Feature-View referenzierbar und dient allein dem Validierungs-Report aus Epic 4. Grund: es korreliert bei Verteidigern stark mit dem Gegentor des Teams, ein darauf trainiertes Modell lernt bei fast der Hälfte der Feldspieler das Spielergebnis zu lesen. Ein Test bricht den Build, sobald eine Feature-View es oder eine Ergebnisgröße von der Sperrliste joint.
- Zero-vs-NULL-Vertrag in drei Spalten-Klassen, hinterlegt genau einmal in `configs/domain.yaml`: Ereigniszähler fehlen genau dann, wenn ihr wahrer Wert 0 ist, fehlend heißt also 0. Messgrößen sind bei Fehlen NULL. Die xG-Familie ist 0 ohne Schuss in einer xG-tragenden Saison und NULL in einer Saison ohne xG-Abdeckung. Keine Zähler-Spalte steht je als Ziel im Null-Anteils-Check.
- Alle justierbaren Werte stehen genau einmal in `configs/domain.yaml` und fließen als `meta.parameters` aus: Tages- und Backfill-Budget, Drossel, Abbruch-Statuscodes, Backfill-Fensterstufen, Momentum-Parameter mit deutschen Keys, Positionsgruppen-Enum, Pool-Definitionen, Spalten-Klassen, Statistik-Kategorien und ihre Gruppierung, Bild-URL-Templates samt Abschalt-Flag, Vollständigkeits- und Duplikat-Ziele. Kein Wert im Code.
- Momentum ist ein vorberechnetes Snapshot-Artefakt, die Quellwahl fällt im Build und nicht zur Laufzeit, in der Reihenfolge Quell-Graph, Schuss mit xG, Schusszeitpunkt. Jede Reihe trägt ihre Datenbasis-Spalte. Der Güte-Lauf des Fallbacks läuft mit temporalem Split und festem Seed, landet als strukturierte Snapshot-Tabelle und entscheidet nichts um, die Primärquelle bleibt der Quell-Graph.
- Quell-Koordinaten werden ausschließlich beim Ingest in das kanonische Pitch-System 105 × 68 Meter mit Angriffsrichtung als eigenem Feld umgerechnet, die Quell-Konvention verlässt die Pipeline nie.
- Die Quelle meldet ihre Felder über den bestehenden Inventur-Pfad und ist mit ihren Endpunkten über den Registry-Vertrag im Refresh-Framework angemeldet. Auch die Transfermarkt-Reader ziehen ihre Coverage-Meldung nach.

## UX & Interaction Patterns

- Momentum-Marker (Tore, Elfmeter, Karten) liegen in eigenen Spuren über und unter der Chart-Fläche, nie als Punkt auf der Balkenspitze, zweikanalig über Icon, Spur-Position und Tooltip-Text.
- Die Datenbasis-Zeile am Graph nennt die tatsächlich genutzte Quelle je Spiel im Klartext. Der Fallback heißt ehrlich "Gefahren-Momentum" und nennt seine Grenze: Druckphasen ohne Abschluss bleiben unsichtbar.
- Team-Statistiken erscheinen in benannten Gruppen statt als lange Liste, auf der bestehenden Balken- und Perioden-Filter-Komponente aus Epic 2, ohne zweite Implementierung. Nur vorhandene Kategorien werden gerendert, tote Filter-Optionen entfallen.
- Das Spielfeld deckelt seine Breite auf die Arbeitsbreite von etwa 1280px und zentriert, das Skeleton trägt denselben Deckel in derselben Ziel-Geometrie.
- Spieler-Marker tragen Karten- und Wechsel-Icons mit deutschem aria-Text und Minute im Tupel-Format. Der Rating-Chip-Slot bleibt die typisierte Absenz aus Epic 2 und wird hier nicht gefüllt.
- Fehlende Statistik rendert als Gapbox mit Erklärung und "Verfügbar: …"-Zeile, die übrigen Panels bleiben unberührt.

## Cross-Story Dependencies

- Story 10.1 zuerst, ohne Ausnahme. Sie enthält den Strip der Gesundheitsdaten, der stehen muss, bevor der erste Request rausgeht, dazu Resume, Quellen-Stopp, Request-Zähler und die persistente Zuordnung. Sie blockiert 10.2, 10.3 und 10.4 vollständig.
- Story 10.2 liefert die Spieler-Quell-ID, ohne die 10.4 kein Foto zeigen kann, dazu Positionsgruppen-Enum, Pools, Feature-Views und den Zero-vs-NULL-Vertrag.
- Story 10.3 braucht Budget und Resume aus 10.1 sowie die Schüsse für den Momentum-Fallback. Ihre Tor-Art kostet null Requests und ist parallel zur Backfill-Wartezeit baubar.
- Story 10.4 kostet keinen einzigen zusätzlichen Request und ist der sichere Puffer, falls der Backfill gegen eine Wand läuft.
- Aus Epic 1: Snapshot-Build mit DQ-Gate, Inventur-Pfad und Coverage-Report, Prüf-Queue und Nutzer-Store als Rückkanal, Refresh-Framework mit Quellen-Registry, Job-Log und Manifest.
- Aus Epic 2: Sofascore-Client, `stats.game_lineup` als Join-Partner der ID-Brücke, Chart-Basisschicht, Perioden-Filter, Pitch-Frame und der Beispiel-Snapshot als Fixture, der bis zum Neu-Build ohne die neuen Tabellen gültig bleibt.
- Nach vorn: Story 3.4 liest die Spieler-Statistik, Story 3.5 baut ihre Shotmap auf `stats.game_shot`, Epic 4 nutzt Feature-Views, Pools, Enum und Referenz-Rating unverändert und Epic 7 hängt über das SV-Rating daran.
