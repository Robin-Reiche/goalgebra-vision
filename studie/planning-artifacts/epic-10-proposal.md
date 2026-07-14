# TEIL 1: Aenderungen an bestehenden Anforderungen

## FR-8

> FR-8: Momentum-Graph über die Spielzeit mit Tor-Markern. Primär eigene Event-Berechnung, Quell-Momentum als Fallback (Auflösung der PRD-ANNAHME durch die Architektur, AD-5: Wahl fällt im Build, Herkunft je Reihe ausgewiesen). Ohne Momentum-Datenbasis wird die Sektion ausgeblendet.

**NEU:**

FR-8: Momentum-Graph über die Spielzeit mit Tor-, Elfmeter- und Karten-Markern. Primärquelle ist das Quell-Momentum (Sofascore-graph) je gemapptem Spiel, unverändert übernommen und als Quelle ausgewiesen. Ein echtes eigenes Momentum bräuchte Ballbesitz und Ballposition je Sekunde, diese Daten exponiert keine erschlossene Quelle. Für Spiele ohne Quell-Graph rendert als gekennzeichneter Fallback ein eigenes Gefahren-Momentum auf Schuss-Basis (kausaler Impuls je Schuss mit exponentiellem Nachhall, xG-gewichtet wo die Saison xG trägt, sonst rein zeitpunktbasiert). Tore, Karten und Wechsel sind Marker auf der Zeitachse, nie Impulse in der Kurve. Die Wahl der Datenbasis fällt im Build (AD-5), die tatsächlich genutzte Quelle steht je Reihe und als Klartext am Graph ("Datenbasis: Quell-Momentum", "Datenbasis: Schüsse mit xG" oder "Datenbasis: Schusszeitpunkte, keine xG-Abdeckung in dieser Saison"). Ohne jede Momentum-Datenbasis wird die Sektion ausgeblendet, nie leer und nie mit Nullen gerendert. Die alte Event-Formel (Tor, Karte, Wechsel) entfällt ersatzlos.

Begründung: Sofascores Kurve entsteht aus Ballbesitz- und Druckdaten, die nur intern bei der Quelle existieren, die API liefert allein die fertige Kurve (verifiziert: alle 344 gecachten graph-Dateien tragen exakt {minute, value}). Die schussbasierte Näherung erklärt rund 30 Prozent von deren Varianz und taugt damit als Fallback, nicht als Ersatz. Die alte Event-Formel (r = +0,127 gegen Rauschboden +0,089) fliegt trotzdem raus, sie ist eine erfundene Kurve.

## FR-18

> FR-18: Profilkopf mit Bio und Soft-Facts (Name, Foto-Platzhalter, Verein, Positionsgruppe/Rolle, Geburtsdatum/Alter, Größe, Fuß, Nationalitäten, Vertragsende, Marktwert, abgeleitete Sprachen als gekennzeichnete Heuristik mit einsehbarer Herleitung über Nationalität und Karrierestationen). Fehlende Einzelwerte als "unbekannt", das Profil bricht nicht.

**NEU:**

FR-18: Profilkopf mit Bio und Soft-Facts (Name, Spielerfoto, Verein, Positionsgruppe/Rolle, Geburtsdatum/Alter, Größe, Fuß, Nationalitäten, Vertragsende, Marktwert, abgeleitete Sprachen als gekennzeichnete Heuristik mit einsehbarer Herleitung über Nationalität und Karrierestationen). Das Spielerfoto wird per Hotlink aus der Statistik-Quelle im Browser geladen und nie ins Repo, in den Snapshot oder unter `seed/` kopiert. Fehlt die Quell-ID, lädt das Bild nicht oder ist die App offline, greift der Initialen-Avatar als Fallback ohne Layout-Sprung. Fehlende Einzelwerte als "unbekannt", das Profil bricht nicht.

Begründung: Owner-Entscheid "Spielerfotos ja", die Bild-URL ist öffentlich lesbar mit CORS-Freigabe und wir geben kein Byte Bilddaten weiter.

## NFR-7

> NFR-7: Lizenz-Compliance: StatsBomb-Attribution, keine kommerzielle Nutzung, keine News-Volltexte, ToS-Graubereichs-Quellen (Sofascore, WhoScored) nur mit minimalem Volumen und dokumentiertem Request-Budget je Lauf.

**NEU:**

NFR-7: Lizenz-Compliance und Quellen-Disziplin: StatsBomb-Attribution, keine kommerzielle Nutzung, keine News-Volltexte. Zugriffe auf ToS-Graubereichs-Quellen (Sofascore, WhoScored) laufen ausnahmslos cache-first, strikt sequenziell je Quelle und mit mindestens 1 Sekunde Drossel je Request, ohne Parallelisierung. Das Tagesbudget je Quelle und Phase steht genau einmal in `configs/domain.yaml` (AR-13), der tatsächliche Verbrauch ist je Lauf im Job-Log und im Manifest protokolliert (AR-18). Erlaubt sind zusätzlich dokumentierte einmalige Backfill-Läufe je Quelle und Fenster-Stufe (jede Stufe genau einmal, Stufen in `configs/domain.yaml`) mit eigenem, ebenfalls dort hinterlegtem Backfill-Budget: resume-fähig aus dem Cache, mit sofortigem Stopp der betroffenen Quellen-Phase statt stillem Überspringen bei 403 oder 429 und mit einer Abbruch-Bilanz im Manifest. Nach dem Backfill gilt wieder das Tagesbudget. Historische Daten werden genau einmal geholt und dauerhaft gecacht, ein Re-Scrape derselben Zeile ist ein Fehler und kein Normalfall. Gesundheitsbezogene Felder aus Quell-Payloads (Ausfallgründe, Verletzungsklartexte) werden beim Cache-Write verworfen und nie persistiert (Art. 9 DSGVO).

Begründung: 7.236 Backfill-Requests sind kein "minimales Volumen", die eigene Regel wird präzisiert statt still gebrochen.

## UX-DR19

> UX-DR19: Elevation und Typografie: Hairlines statt Schatten (einzige Ausnahme Overlays auf surface-3 mit definiertem Ablöse-Schatten je Theme), Inter Variable via next/font/local gebündelt (kein CDN, offline-fähig), Mono-Zahlenkanal überall, Radius-Band 4 bis 10px ohne rounded-2xl, Avatar als Initialen-Platzhalter (keine Spielerfotos, rechtlich ungeklärt), Hairline-Stroke-Icons sparsam.

**NEU:**

UX-DR19: Elevation und Typografie: Hairlines statt Schatten (einzige Ausnahme Overlays auf surface-3 mit definiertem Ablöse-Schatten je Theme), Inter Variable via next/font/local gebündelt (kein CDN, offline-fähig), Mono-Zahlenkanal überall, Radius-Band 4 bis 10px ohne rounded-2xl, Avatar als Spielerfoto per Hotlink aus der Statistik-Quelle mit Initialen-Platzhalter als Fallback (kein Download, kein Proxy, der Fallback greift bei fehlender Quell-ID, bei Ladefehler und offline, das Layout springt dabei nicht), Hairline-Stroke-Icons sparsam.

Begründung: Zieht den Owner-Entscheid nach, der Fallback bleibt der dokumentierte Normalfall.

## UX-DR18

> UX-DR18: Responsive-Verhalten: ≥ ~1280px volle Sidebar plus rechte Seitenspalte (316px) und zweispaltige Panel-Duos, ~1024 bis 1279px Rail-Modus, < ~1024px einspaltig mit horizontalem Scroll in eigenen Containern (nie die Seite), Touch-Ziele ≥ 24px unter 1024px, Zoom 200 % gibt Sticky-Höhe frei. Lese-Flows mobil zumutbar, Desktop-Arbeit (Upload, Korrektur, Prüf-Queue) darf mobil nur nicht brechen.

**NEU:**

UX-DR18: Responsive-Verhalten: ≥ ~1280px volle Sidebar plus rechte Seitenspalte (316px) und zweispaltige Panel-Duos, ~1024 bis 1279px Rail-Modus, < ~1024px einspaltig mit horizontalem Scroll in eigenen Containern (nie die Seite), Touch-Ziele ≥ 24px unter 1024px, Zoom 200 % gibt Sticky-Höhe frei. Die Arbeitsbreite der Inhaltsspalte ist auf etwa 1280px gedeckelt und zentriert, breitenproportionale Grafiken (Spielfeld, Charts) wachsen nicht darüber hinaus, ihr Skeleton trägt denselben Deckel in derselben Ziel-Geometrie. Lese-Flows mobil zumutbar, Desktop-Arbeit (Upload, Korrektur, Prüf-Queue) darf mobil nur nicht brechen.

Begründung: Der 1280px-Deckel stand bisher nur in DESIGN.md:337 und hatte damit keine Anforderungs-Deckung, das Spielfeld wächst deshalb heute auf über 1000px Höhe.

## AR-12

> - AR-12 (AD-8): Frontend-Datenfluss: ausschließlich TanStack-Query-Hooks gegen generierte Typen, Server Components nur statische Shells, `/api/*`-Rewrite auf FastAPI (ein Origin, kein CORS). Query-Key-Taxonomie nach Snapshot-/Nutzer-Store-/Hybrid-Ressourcen, globale Invalidierung bei snapshot_id-Wechsel. Keine Laufzeit-Requests außer `/api/*`, alle Assets im Repo gebündelt (offline-fähig).

**NEU:**

- AR-12 (AD-8): Frontend-Datenfluss: ausschließlich TanStack-Query-Hooks gegen generierte Typen, Server Components nur statische Shells, `/api/*`-Rewrite auf FastAPI (ein Origin, kein CORS). Query-Key-Taxonomie nach Snapshot-/Nutzer-Store-/Hybrid-Ressourcen, globale Invalidierung bei snapshot_id-Wechsel. Keine Laufzeit-Requests außer `/api/*`, alle Assets im Repo gebündelt (offline-fähig). Einzige benannte Ausnahme sind Vereinswappen und Spielerfotos als Hotlink auf die Quell-CDN, ohne Proxy und ohne Download: sie sind rein dekorativ, tragen keine Information, die nicht auch als Text dasteht, und degradieren offline auf Wappen- bzw. Initialen-Platzhalter, ohne das Layout zu bewegen. Die URL-Templates stehen in `configs/domain.yaml` (AR-13), das Feature ist per Config abschaltbar.

Begründung: Das Wappen-Hotlinking ist bereits gebaut (`web/src/components/wappen.tsx`), die Regel ist faktisch schon gebrochen. Präzisieren schlägt still brechen.

## AR-17

> - AR-17 (Conventions): DB englisch snake_case, API-Pfade englisch kebab-case, Web-Routen deutsch, TS-Typen camelCase. UTC ISO-8601, Tages-Bucketing genau einmal in der API auf Europe/Berlin-Basis, Event-Minute als Tupel (Periode, Minute, Zusatzminute). HTTP-Fehler als RFC-9457 problem+json. Beim Ingest wird jeder Wert außerhalb der Quell-Coverage zu NULL, nie zu 0.

**NEU:**

- AR-17 (Conventions): DB englisch snake_case, API-Pfade englisch kebab-case, Web-Routen deutsch, TS-Typen camelCase. UTC ISO-8601, Tages-Bucketing genau einmal in der API auf Europe/Berlin-Basis, Event-Minute als Tupel (Periode, Minute, Zusatzminute). HTTP-Fehler als RFC-9457 problem+json. Beim Ingest wird jeder Wert außerhalb der Quell-Coverage zu NULL, nie zu 0. Ein im Quell-Payload fehlender Schlüssel ist nur dann NULL, wenn die Quelle das Feld nicht abdeckt. Sparse-Kodierung innerhalb einer abgedeckten Quelle, in der die Abwesenheit eines Schlüssels den Wert 0 bedeutet, ist eine gemessene 0 und keine Absenz. Die Klassenzuordnung je Spalte (Ereigniszähler, Messgröße, xG-Familie) steht genau einmal in `configs/domain.yaml` und fließt als `meta.parameters` aus (AR-13).

Begründung: Ohne diesen Satz liest sich der gemessene Zero-vs-NULL-Vertrag des lineups-Payloads als Bruch der eigenen Regel.

## AR-21

> - AR-21 (Deferred mit Wiedervorlage, planungsrelevant): Quellen-/Feldauswahl je Feature und xG-Quelle fallen erst nach der Inventur (FR-44). Transfermarkt-game_id-Verfügbarkeit für kommende Spieltage wird in der Inventur geprüft (sonst Surrogate-Key vor der Vorhersage-Baustufe). Rollen-Taxonomie braucht Clustering-Ergebnisse. CV-Modell-/Tracker-Wahl in der CV-Baustufe. Spielstil-Dimensionen in der Transfer-Fit-Baustufe. Web-E2E-Ansatz in Baustufe 1.

**NEU:**

- AR-21 (Deferred mit Wiedervorlage, planungsrelevant): Transfermarkt-game_id-Verfügbarkeit für kommende Spieltage wird in der Inventur geprüft (sonst Surrogate-Key vor der Vorhersage-Baustufe). Rollen-Taxonomie braucht Clustering-Ergebnisse. CV-Modell-/Tracker-Wahl in der CV-Baustufe. Spielstil-Dimensionen in der Transfer-Fit-Baustufe. Web-E2E-Ansatz in Baustufe 1. **Mit Epic 10 entschieden und aus der Deferred-Liste gefallen:** (1) Die xG-Quelle ist die Sofascore-Shotmap, ein Wert je Schuss, kein Quellenmix und kein StatsBomb-xG in denselben Features. Saisons ohne xG-Abdeckung tragen NULL statt 0 und werden am Panel als solche ausgewiesen (AR-15, AR-17). (2) Die Referenz-Rating-Quelle ist das Sofascore-Spielerrating, das im selben lineups-Payload liegt wie die Feature-Zähler und deshalb keinen einzigen zusätzlichen Request kostet. Es liegt physisch getrennt in `stats.player_match_rating_ref` und ist in keiner Feature-View referenzierbar, ein Test erzwingt das. (3) Die Quellen- und Feldauswahl je Feature ist mit dem Feld-Katalog aus Epic 10 geschlossen, die Inventur (FR-44) bleibt der Nachweis, nicht mehr der offene Entscheid.

Begründung: Beide offenen Punkte, die Story 3.5 und Story 4.2 blockiert haben, sind mit Epic 10 empirisch entschieden.

---

# TEIL 2: Epic-List-Eintrag

### Epic 10: Spieler-Statistik-Datenschicht, Gefahren-Momentum und Quellen-Beobachtbarkeit

Nutzer sehen je Spieler und Spiel echte Statistik statt Platzhalter: Zweikämpfe, Pässe, Torschüsse, xG und xA, dazu jeden Schuss sekundengenau mit Position und Qualität, das Quell-Momentum für jedes gemappte Spiel statt für eine Handvoll gecachter Spiele (mit gekennzeichnetem schussbasiertem Fallback, wo der Graph fehlt), und ein Spielerfoto im Profilkopf. Der Betreiber sieht zum ersten Mal, was ein Build wirklich geholt hat: Sofascore steht mit eigenen Zeilen im Coverage-Report, jeder Lauf zählt seine Requests ins Manifest und ein unvollständiger Ingest fällt beim DQ-Gate durch, statt still ein halbes Spielerfeld zu liefern.
**FRs covered:** FR-6 und FR-7 (Tor-Art, Elfmeter und Eigentor getrennt, volle Team-Kategorien), FR-8 (Neufassung, Quell-Momentum primär mit schussbasiertem Fallback), FR-18 (Spielerfoto und Soft-Facts-Datenbasis), FR-20 (Datenschicht `stats.player_match_stats`), FR-21 (Schuss-Datenschicht `stats.game_shot`), FR-30 (Referenz-Rating-Ingest), FR-44, FR-46, FR-47 und FR-48 (Sofascore-Coverage, ID-Brücke, Backfill-Modus, Vollständigkeits-DQ)
**Hinweise:** Baustufe 2b. Das Epic heißt 10, weil die Nummern 1 bis 9 vergeben sind, gebaut wird es aber direkt nach Epic 2 und **vor** Epic 3. Es ist die Datenschicht, die Epic 3, 4 und 7 heute nur voraussetzen: ohne sie hat Story 3.4 keine Spieler-Saisonstatistik, Story 3.5 keine Schüsse, Story 4.1 keine Feature-Views und Story 4.2 kein Referenz-Rating. Quelle ist der bestehende `_SofascoreClient` aus Epic 2, ohne Selenium und ohne neue Abhängigkeit, über die Endpunkte `event/{id}/lineups`, `event/{id}/shotmap` und `event/{id}/graph` plus das Nachparsen der bereits gecachten `event/{id}/statistics`. Der ID-Join läuft deterministisch über (game_id, Seite, Trikotnummer) mit `key_sofascore` aus der reep-Mapping-Ressource als Gegenprobe, der Fuzzy-Fallback aus FR-46 ist auf diesem Pfad bewusst nicht zugelassen (AR-5). Hier entstehen die Feature-Views, die Pool-Definitionen (Liga × Saison × Positionsgruppe), das kanonische 8er-Positionsgruppen-Enum und der Zero-vs-NULL-Vertrag, die Epic 4 unverändert wiederverwendet (AR-13, AR-15, AR-17). Es füllt die Beobachtbarkeits-Absenzen, die Epic 1 offen gelassen hat: die Sofascore-Zuordnung landet als weitere Quelle in der bestehenden `core.source_map_game`, die heute nur espn führt, `meta.coverage` bekommt Sofascore- und Transfermarkt-Zeilen (beide stehen heute mit `coverage_rows = 0` in `meta.sources`), das Manifest bekommt den von AR-18 geforderten Request-Zähler und der Fehlerpfad stoppt bei 403 oder 429 die Quellen-Phase, statt still zu überspringen. Es ändert **FR-8, FR-18, NFR-7, UX-DR18, UX-DR19, AR-12 und AR-17** (neue Wortlaute in Teil 1) und **schließt zwei AR-21-Punkte** (xG-Quelle, Referenz-Rating-Quelle). Der einmalige Backfill (Big-5, Saisons 2024/25 und 2025/26, rund 10.740 Requests inklusive graph) ist die eine dokumentierte Ausnahme des Tagesbudgets nach NFR-7 und läuft ungeprobt, deshalb sind Resume und harter Quellen-Stopp Abnahmekriterium und keine Kür.

---

# TEIL 3: Epic-Abschnitt mit den vier Stories

## Epic 10: Spieler-Statistik-Datenschicht, Gefahren-Momentum und Quellen-Beobachtbarkeit

Nutzer sehen je Spieler und Spiel echte Statistik statt Platzhalter: Zweikämpfe, Pässe, Torschüsse, xG und xA, dazu jeden Schuss sekundengenau mit Position und Qualität, das Quell-Momentum für jedes gemappte Spiel statt für eine Handvoll gecachter Spiele (mit gekennzeichnetem schussbasiertem Fallback, wo der Graph fehlt), und ein Spielerfoto im Profilkopf. Der Betreiber sieht zum ersten Mal, was ein Build wirklich geholt hat: Sofascore steht mit eigenen Zeilen im Coverage-Report, jeder Lauf zählt seine Requests ins Manifest und ein unvollständiger Ingest fällt beim DQ-Gate durch, statt still ein halbes Spielerfeld zu liefern.

### Story 10.1: Beobachtbarer und resumierbarer Quellen-Backfill

As a Betreiber (Robin),
I want einen Quellen-Backfill, der seine Zuordnung persistiert, seinen Verbrauch protokolliert, bei einer Sperre die Quellen-Phase stoppt und dessen Unterdeckung das DQ-Gate rot färbt,
So that ein halb gelaufener Backfill als Fehlschlag sichtbar wird, statt als vollständiger Snapshot mit grünem Gate durchzugehen.

**Hinweis:** Diese Story präzisiert NFR-7 (neuer Wortlaut in Teil 1): cache-first, strikt sequenziell, mindestens 1 Sekunde Drossel, genau ein dokumentierter einmaliger Backfill je Quelle mit eigenem Budget, danach wieder Tagesbudget 400 Requests je Phase. Sie bricht die Regel nicht, sie schreibt sie so auf, wie das Projekt sie tatsächlich braucht. Der `missingPlayers`-Strip gehört vollständig hierher, weil der erste Backfill-Request in dieser Story rausgeht.

**Acceptance Criteria:**

**Given** ein Build-Lauf, der ein Spiel des Registers einer Sofascore-event-id zuordnet
**When** die Zuordnung über Datum und Teamnamen gefunden ist
**Then** schreibt die Snapshot-Phase sie als weitere Quelle in die bestehende `core.source_map_game` mit deren Spalten (source, source_entity_id, canonical_id, status, method, score), die heute nur espn führt, statt die Zuordnung im Speicher zu halten und am Laufende zu verwerfen (AR-5, AR-3)
**And** legt die Mapping-Phase die Tabelle wie bisher genau einmal an, die Snapshot-Phase hängt ihre Zeilen über denselben Writer an und legt sie nie ein zweites Mal an (AR-3, AR-5)
**And** liest jeder Folge-Lauf die Zuordnung zuerst aus `core.source_map_game` und fuzzt nur noch die Spiele, die dort fehlen (AR-5, AR-18)
**And** bleibt die Zuordnung über Rebuilds stabil, weil die kanonische game_id die Transfermarkt-ID ist und die Quell-ID daneben steht, nie an ihrer Stelle (AR-5)
**And** belegt pytest, dass ein zweiter Build mit unverändertem Cache dieselbe Zuordnung ohne einen einzigen Fuzzy-Vergleich reproduziert (AR-18).

**Given** ein Build-Lauf, der Sofascore-Endpunkte abruft (events/round, statistics, incidents, graph, lineups, shotmap)
**When** der Lauf endet
**Then** melden die Sofascore-Phasen ihre Felder über den bestehenden Inventur-Pfad (`reader` ist der Endpunkt, `field` die Spalte), sodass `meta.coverage` je Quelle, Endpunkt, Liga und Saison Zeilen mit Zeilenzahl und Füllgrad trägt und Sofascore dort erstmals überhaupt erscheint (FR-44, AR-16)
**And** führt `meta.sources` sofascore mit echten coverage_rows statt mit 0, und dieselbe Meldepflicht gilt für die Transfermarkt-Reader, die heute ebenfalls mit `coverage_rows = 0` dastehen, sodass keine Massenquelle mehr unbeobachtet läuft (FR-44, AR-16)
**And** trägt jede geschriebene stats-Zeile ihre Herkunfts-Spalte, damit Endpunkt und Quelle je Zeile rückverfolgbar bleiben (AR-15)
**And** rendert die Coverage-Matrix im Daten-Bereich die neuen Zeilen ohne UI-Änderung dreistufig voll, teilweise oder fehlt (FR-44, AR-16, UX-DR20).

**Given** ein abgeschlossener Lauf mit echten Netz-Requests
**When** das Manifest geschrieben wird
**Then** enthält es einen Request-Zähler je Quelle und Endpunkt (angefordert, aus Cache bedient, real übers Netz gegangen, durch Budget abgeschnitten) (AR-18, NFR-7)
**And** steht derselbe Verbrauch im Job-Log des Laufs, damit ein laufender Backfill vor dem Manifest beobachtbar ist (AR-18, AR-10)
**And** fließen die Budget-Werte als `meta.parameters` aus, weil sie ausschließlich in `configs/domain.yaml` stehen (AR-13)
**And** ist die Quelle mit ihren Endpunkten über den Registry-Vertrag aus Story 1.7 im Refresh-Framework angemeldet, der reguläre Refresh zieht sie inkrementell nach und die Refresh-Ansicht zeigt ihren Fortschritt, ihr Protokoll und den Einzel-Retry (FR-47, UX-DR20).

**Given** ein Backfill über das konfigurierte Fenster (Big-5, Saisons 2024/25 und 2025/26)
**When** der Backfill per Pipeline-CLI im Backfill-Modus startet
**Then** läuft er mit einem eigenen Backfill-Budget aus `configs/domain.yaml`, getrennt vom Tagesbudget des regulären Builds, das unverändert bei 400 Requests je Phase bleibt (NFR-7, AR-13)
**And** ruft er die Spiele in einer deterministischen, über Ligen und Saisons des Fensters verteilten Reihenfolge ab (Round-Robin über Liga × Saison, innerhalb stabil sortiert, kein `ORDER BY date DESC`), sodass eine Abbruch-Lücke sich gleichmäßig über das Fenster streut statt geschlossen an einem Ende zu liegen (AR-18)
**And** schreibt er alle N Spiele einen Fortschritts-Eintrag ins Job-Log mit verbrauchtem Budget, abgearbeiteten und offenen Spielen (AR-10, AR-18)
**And** läuft der Zugriff cache-first, strikt sequenziell je Quelle und mit mindestens 1 Sekunde Drossel, ohne jede Parallelisierung (NFR-2, AR-18)
**And** ist der Backfill mit Fenster, Endpunkten, erwarteter Request-Zahl und tatsächlichem Verbrauch im Repo dokumentiert (NFR-7, AR-18)
**And** ist ein zweiter Backfill über dasselbe Fenster ein reiner Cache-Lauf mit null Requests (NFR-2, AR-18).

**Given** eine lineups-Antwort, die einen `missingPlayers`-Block mit Ausfallgründen im Klartext und Spielernamen trägt (Gesundheitsdaten nach Art. 9 DSGVO)
**When** die Pipeline die Antwort in den Roh-Cache unter `data/raw/` schreibt
**Then** entfernt der Cache-Write den Block, bevor die Antwort auf Platte geht, das Feld erreicht den Rohbestand nie und kein Snapshot führt es (NFR-7, AR-4)
**And** belegt ein pytest gegen ein Fixture mit gefülltem `missingPlayers`, dass der geschriebene Cache-Eintrag das Feld nicht mehr trägt, und dieser Test läuft grün, bevor der erste Backfill-Request rausgeht (AR-18)
**And** wird ein bereits vorhandener Cache-Eintrag mit dem Feld beim nächsten Zugriff nachträglich bereinigt statt unangetastet gelassen (NFR-7, AR-4).

**Given** ein laufender Backfill, der auf einen Fehler der Quelle trifft
**When** die Quelle antwortet
**Then** unterscheidet der Fehlerpfad zwei Fälle: ein 404 auf ein einzelnes Spiel ist ein Einzelfall, geht in den Negativ-Cache und überspringt genau dieses Spiel. Ein 403 oder 429 ist eine Sperre und stoppt die Phase dieser Quelle sofort, ohne weiteren Request (NFR-7, AR-18)
**And** betrifft der Stopp nur diese Quelle, andere Quellen des Laufs laufen unabhängig weiter und es gibt keinen Gesamtabbruch, wie in Story 1.3 und Story 1.7 bereits festgelegt (FR-47, NFR-3)
**And** endet die gestoppte Phase mit klarem Status im Job-Log und im Manifest (Quelle, Endpunkt, Statuscode, Anzahl bis dahin erfolgreicher Requests, letztes vollständig geschriebenes Spiel), im deutschen Klartext (AR-10, AR-16)
**And** bleibt der Cache konsistent, weil eine abgebrochene Antwort nie halb geschrieben wird (AR-4).

**Given** ein zuvor bei 403 gestoppter Backfill
**When** derselbe Backfill-Befehl erneut startet
**Then** setzt er ohne Zusatzargument dort fort, wo er stand, weil die bereits abgerufenen Spiele über `core.source_map_game` und den Cache erkennbar sind und null Requests kosten (AR-5, NFR-2)
**And** verbraucht der Resume-Lauf sein Budget ausschließlich für die noch offenen Spiele (AR-18)
**And** belegt pytest gegen eine Fixture mit teilbefülltem Cache, dass ein Resume-Lauf für ein bereits abgerufenes Spiel keinen Request auslöst (AR-18).

**Given** ein Snapshot-Build, dessen Quell-Abdeckung je erwarteter Tabelle, Liga und Saison unter der Schwelle aus `configs/domain.yaml` liegt (etwa weil ein Backfill nach einer 403-Wand stoppte)
**When** die DQ-Checks laufen
**Then** meldet der Vollständigkeits-Check je Ziel-Tabelle (`stats.match_stats`, `stats.game_lineup`, `stats.player_match_stats`, `stats.game_shot`, `stats.game_momentum`), Liga und Saison einen kritischen Befund und das Gate ist rot, der Snapshot bleibt in Staging und der bisher aktive Snapshot unverändert nutzbar (FR-48, AR-3)
**And** nennt der Befundbericht die betroffene Tabelle, Liga, Saison, den Ist- und den Soll-Anteil in deutschem Klartext (FR-48, AR-16)
**And** liegen Schwelle, Ziel-Tabellen, Abdeckungsfenster und Schweregrad des Checks genau einmal in `configs/domain.yaml` und fließen als `meta.parameters` aus (AR-13)
**And** belegt pytest gegen eine Fixture mit künstlich halb gefüllter `stats.match_stats`, dass das Gate rot wird, wo es heute grün wäre (FR-48, AR-18).

**Given** eine Kombination aus Tabelle, Liga und Saison, die legitim nicht abgedeckt ist (Liga ohne Sofascore-Quelle wie L2 und L3, oder Saison außerhalb des konfigurierten Backfill-Fensters)
**When** der Vollständigkeits-Check darauf trifft
**Then** meldet er "nicht anwendbar" statt einen kritischen Befund, damit eine bekannte Absenz nie zum Fehlalarm wird und das Gate für 2021/22 bis 2023/24 nicht dauerhaft rot steht (FR-48, AR-11)
**And** erscheint dieselbe Absenz in der Coverage-Matrix als Gapbox mit Erklärung, nie als Fehler, leere Fläche oder Nullwert (UX-DR3, AR-11).

**Given** ein Alt-Snapshot, der vor dieser Story gebaut wurde und weder Request-Zähler im Manifest noch Sofascore-Zeilen in `meta.coverage` trägt
**When** API und Daten-Bereich ihn lesen
**Then** liefern sie die fehlenden Felder als typisiertes absence-Objekt mit Enum `not_covered` und deutschem Erklärtext, nie als 0 und nie als Fehler (AR-11)
**And** bleibt der Alt-Snapshot vollständig bedienbar, weil das Fehlen der neuen meta-Felder kein Schema-Bruch ist (AR-3, AR-11).

### Story 10.2: Spieler-Match-Statistik aus Sofascore-lineups mit deterministischer ID-Brücke

As an Analyst,
I want je Spiel und Spieler die vollständige Match-Statistik im Snapshot, sauber an die kanonische player_id gebrückt und strikt getrennt vom Sofascore-Referenz-Rating,
So that Epic 4 auf einer ehrlichen Feature-Basis rechnet und die Spielerfotos einen deterministischen Schlüssel haben.

**Hinweis:** Mit dieser Story ist die Referenz-Rating-Quelle für Story 4.2 ingestiert, der offene Punkt aus dem Readiness-Report vom 2026-07-11 ist geschlossen. Sie kostet null zusätzliche Requests, weil das Rating im selben Payload liegt wie die Feature-Zähler.

**Acceptance Criteria:**

**Given** die gehärtete Sofascore-Anbindung aus Story 10.1 (cache-first, Request-Budget, Resume, Quellen-Stopp bei 403 oder 429) und ein Spiel im abgedeckten Backfill-Fenster
**When** der Snapshot-Build die Lineup-Phase ausführt
**Then** holt sie `event/{id}/lineups` über den bestehenden endpunkt-agnostischen `_SofascoreClient`, ein Request je Spiel, strikt sequenziell, mit Drossel, Negativ-Cache für 404 und Verbrauchs-Protokollierung in Job-Log und Manifest (NFR-2, NFR-7, AR-18)
**And** entsteht die Tabelle `stats.player_match_stats` im stats-Namensraum, geschlüsselt über kanonische game_id und player_id (Transfermarkt-Anker), eine Zeile je Spieler und Spiel, mit allen gelieferten Ereigniszählern, Messgrößen und der xG-Familie (FR-20, AR-3, AR-5)
**And** trägt jede Zeile eine Herkunfts-Spalte mit Quelle, Endpunkt und Abrufzeitpunkt (AR-15)
**And** trägt jede Zeile ihre Positionsgruppe nach dem kanonischen 8er-Enum (TW, IV, AV, DM, ZM, OM, FL, ST), dessen Definition und Zuordnungsregel hier erstmals und genau einmal in `configs/domain.yaml` entsteht und als `meta.parameters` ausfließt (AR-13)
**And** greift der `missingPlayers`-Strip aus Story 10.1 bereits beim Cache-Write, kein Snapshot und kein Roh-Payload führt Ausfallgründe (NFR-7, AR-4)
**And** meldet die Phase ihre Coverage über den Inventur-Pfad nach `meta.coverage` je Liga und Saison, sodass der Bestand im Daten-Bereich sichtbar wird (FR-44, AR-16)
**And** prüft ein Duplikat-Check aus `configs/domain.yaml` das Ziel `stats.player_match_stats (game_id, player_id)`, sodass "eine Zeile je Spieler und Spiel" nicht nur behauptet, sondern belegt ist (FR-48, AR-13).

**Given** dasselbe lineups-Payload, das neben den Zählern auch das Sofascore-Spieler-Rating trägt
**When** der Build die Zeilen schreibt
**Then** landet das Sofascore-Rating ausschließlich in der eigenen Tabelle `stats.player_match_rating_ref`, physisch getrennt von `stats.player_match_stats` und von jeder Feature-View, und kostet null zusätzliche Requests, weil es im selben Payload liegt (FR-30, AR-15)
**And** verbietet ein Test, dass eine Spalte aus `stats.player_match_rating_ref` in einer Feature-View referenziert wird, und schlägt fehl, sobald eine Feature-View sie joint (AR-15, AR-18)
**And** steht die Begründung in der Spec: Sofascores Verteidiger-Rating hängt am Gegentor des Teams (Spearman rho gegen Gegentore: -0,60 bei IV, -0,57 bei AV, -0,54 bei TW, aber nur -0,06 bei ST), ein darauf trainiertes Modell lernt bei fast der Hälfte aller Feldspieler primär das Spielergebnis zu lesen, deshalb ist die Referenz ausschließlich Vergleichsmaßstab für den Validierungs-Report aus Story 4.2 und nie Trainingssignal (FR-30).

**Given** ein Spiel mit Sofascore-Lineup und der zugehörigen Transfermarkt-Aufstellung in `stats.game_lineup`
**When** die ID-Brücke läuft
**Then** greifen zwei deterministische Wege: die Mapping-Ressource `raw/reep/people.csv` mit der Spalte `key_sofascore` (der Ingest-Select wird von 6 Spalten auf die dafür nötigen erweitert) und der Join über (game_id, Seite, Trikotnummer) gegen `stats.game_lineup` (FR-46, AR-5)
**And** ist der Fall automatisch gemappt, wenn beide Wege übereinstimmen, ohne Nutzer-Interaktion (FR-46)
**And** gilt der Treffer, wenn nur einer der Wege einen liefert, weil beide deterministisch sind, und die Zeile vermerkt, über welchen Weg sie gebrückt wurde (AR-5, AR-15)
**And** ist der Fuzzy-Fallback aus FR-46 auf diesem Pfad bewusst nicht zugelassen, weil zwei deterministische Wege existieren, unmappbare Spieler bleiben unmatched (FR-46, AR-5).

**Given** ein Spieler, bei dem `key_sofascore` und der Trikotnummern-Join auf verschiedene kanonische player_ids zeigen, oder eine Trikotnummer, die in derselben Aufstellung doppelt vorkommt
**When** die ID-Brücke den Fall auflöst
**Then** gewinnt kein Weg still, der Fall geht als unsicherer Kandidat in die Prüf-Queue aus Story 1.6 und die betroffene Statistik-Zeile bleibt bis zur Entscheidung unmatched statt falsch zugeordnet (FR-46, AR-5, AR-6)
**And** zeigt die Prüf-Queue die Quellenwerte beider Wege nebeneinander. Die Entscheidung liegt append-only im Nutzer-Store, den der nächste Build read-only liest und der beide Wege überstimmt (AR-6, UX-DR20)
**And** bleibt ein Spieler ohne `key_sofascore` und ohne Trikotnummer im Quell-Payload unmatched, seine Statistik-Zeile wird verworfen statt geraten. Der Mapping-Report weist den Anteil aus (FR-46, AR-5, AR-16).

**Given** den gemessenen Zero-vs-NULL-Vertrag der Quelle (das statistics-Dict ist sparse)
**When** der Ingest eine Zeile schreibt
**Then** gilt die in `configs/domain.yaml` als einzige Quelle hinterlegte Spalten-Klassifikation, die als `meta.parameters` ausfließt (AR-13, AR-17 in der neuen Fassung): R1 Ereigniszähler (totalPass, totalShots, duelWon, totalTackle und die übrigen Zähler) fehlen im Payload genau dann, wenn ihr wahrer Wert 0 ist, also wird fehlend zu 0. R2 Messgrößen (kilometersCovered, topSpeed) sind bei Fehlen unbekannt, also NULL. R3 die xG-Familie ist 0, wenn der Spieler in einer xG-tragenden Saison keinen Schuss hatte, und NULL, wenn die Saison kein xG trägt
**And** steht keine R1-Spalte je als `target` in `dq.null_semantics`, weil deren hoher Null-Anteil der wahre Wert ist, und ein pytest erzwingt, dass die Schnittmenge aus `dq.null_semantics.targets` und den R1-Spalten leer bleibt (FR-48, AR-13, AR-18)
**And** belegt ein pytest gegen ein Fixture mit fehlenden Keys aus allen drei Klassen die Regel je Klasse, und ein zweiter Test schlägt fehl, sobald eine neue Spalte ohne Klassen-Zuordnung in `configs/domain.yaml` auftaucht (AR-17, AR-18).

**Given** ein Spiel aus einer Saison, die bei der Quelle kein xG trägt (verifiziert für 2021/22)
**When** der Build die Zeilen dieser Saison schreibt
**Then** sind alle Spalten der xG-Familie NULL statt 0, denn NULL heißt unbekannt (AR-17)
**And** trägt jede Zeile eine Spalte, die ihre Datenbasis kennzeichnet (mit xG oder ohne xG), sodass kein Downstream-Feature xG-tragende und xG-freie Saisons still vermischt (AR-15)
**And** filtert eine Feature-View, die xG braucht, über diese Spalte und weist die ausgeschlossenen Saisons im Feature-Report aus, statt sie unsichtbar zu verlieren (AR-15, AR-16).

**Given** die geschriebene `stats.player_match_stats` und das Positionsgruppen-Enum
**When** der Build die Feature-Schicht anlegt
**Then** entstehen die Feature-Views je Positionsgruppe als benannte Snapshot-Views mit Herkunfts-Spalte je Zeile, News-Daten sind dort nicht referenzierbar und xG-Quellen werden innerhalb eines Features nie gemischt (AR-15)
**And** liegen die Pool-Definitionen (Liga × Saison × Positionsgruppe) genau einmal in `configs/domain.yaml` und fließen als `meta.parameters` aus, Rating, Rollen, Similar und Radar lesen sie unverändert und definieren sie nie ein zweites Mal (AR-13)
**And** bricht ein Test den Build, wenn eine Feature-View eine Spalte aus `stats.player_match_rating_ref` oder eine Ergebnisgröße von der Sperrliste (Gegentore, Tordifferenz, Endstand und Ableitungen) referenziert (AR-15, AR-18).

**Given** ein Spiel im Snapshot, für das kein Lineup-Payload vorliegt, etwa weil die Quelle das Spiel nicht kennt (404) oder der Backfill es noch nicht erreicht hat
**When** die API die Spieler-Statistik dieses Spiels liefert
**Then** antwortet sie mit 200 und einem absence-Objekt (Enum `not_covered` bei 404 der Quelle, `source_failed` bei gestoppter Phase) mit deutschem Erklärtext, nie mit Fehler und nie mit 0-Werten (AR-11, AR-17)
**And** rendert das Frontend die betroffene Stelle als Gapbox mit zentrierter Erklärung und "Verfügbar: …"-Zeile, die übrigen Panels des Spieldetails bleiben unberührt (NFR-3, UX-DR3)
**And** prüft der Vollständigkeits-Check aus Story 10.1 `stats.player_match_stats` gegen die Menge der beendeten Spiele im Abdeckungsfenster und meldet eine Lücke oberhalb der Schwelle aus `configs/domain.yaml` als Befund, sodass ein halb gefüllter Bestand nicht mit grünem Gate durchrutscht (FR-48, AR-13).

**Given** ein Einwechselspieler mit weniger Einsatzminuten als die Rating-Minuten-Schwelle aus `configs/domain.yaml` (20 Minuten laut FR-28)
**When** der Build seine Zeile schreibt
**Then** wird die Zeile vollständig geschrieben, denn die Roh-Statistik ist unabhängig von der Rating-Eignung, und trägt ein Flag, das sie unterhalb der Schwelle markiert (FR-20, AR-13)
**And** filtern die Feature-Views für Epic 4 über dieses Flag, statt die Schwelle erneut zu hardcoden, die Schwelle steht genau einmal in `configs/domain.yaml` und fließt als `meta.parameters` aus (AR-13)
**And** zählt die Aggregation auf Saison-Ebene die Zeile bei den Einsatzminuten mit und lässt sie bei p90-Kennzahlen unterhalb der Schwelle heraus, die Regel steht in `configs/domain.yaml` (AR-13).

**Given** `raw/reep/players.csv.gz` mit gefülltem Geburtsdatum und der heutige Ingest, der bei 0 von 7.989 Spielern ein `date_of_birth` schreibt
**When** der Ingest läuft
**Then** ist der Bug in `_ensure_date` behoben (das per `try_parse_dates` erzeugte Datetime wird nicht mehr über `cast(Utf8)` und `str.to_date(format="%Y-%m-%d")` zu NULL zerlegt) und das Geburtsdatum ist für die Spieler gefüllt, für die die Quelle es trägt (FR-46, AR-17)
**And** belegt ein pytest gegen ein Fixture mit einer Datetime-Spalte und einer String-Spalte beide Pfade und schlägt fehl, sobald wieder NULL herauskommt (AR-18)
**And** sind `height_in_cm` und `foot` zusätzlich im Select und stehen als Soft-Facts im core-Namensraum bereit, jeder Wert außerhalb der Quell-Coverage bleibt NULL (FR-18, AR-17)
**And** weist der Mapping-Report die Match-Rate vor und nach dem Fix aus, weil das Geburtsdatum im Fuzzy-Fallback das Gewicht 0,20 trägt und der Fix die Mapping-Qualität hebt (FR-46, AR-16).

**Given** ein aktiver Snapshot aus der Zeit vor dieser Story, der `stats.player_match_stats` und `stats.player_match_rating_ref` nicht führt
**When** die API ihn lädt und eine Spieler-Statistik angefragt wird
**Then** entscheidet der Schema-Versions-Kontrakt in `core`: bei inkompatibler Version verweigert die API definiert mit deutscher Klartext-Meldung, bei kompatibler Version antwortet sie mit einem absence-Objekt (Enum `not_covered`) statt mit 500 oder 0-Werten (AR-3, AR-11)
**And** bleibt der Beispiel-Snapshot aus Story 2.6 als Fixture gültig, bis ein Build ihn mit den neuen Tabellen neu erzeugt (AR-4).

### Story 10.3: Schussdaten, flächendeckendes Quell-Momentum und Tor-Art

As a Trainer,
I want das Momentum für jedes gemappte Spiel, jeden Schuss mit xG im Snapshot und korrekt ausgewiesene Tor-Arten,
So that ich Spielverläufe und Chancenqualität ablesen kann, ohne dass eine Formel ohne Datenbasis sie erfindet.

**Hinweis:** Die Produktentscheidung vom 2026-07-12 (Sofascore-graph primär) bleibt bestehen und Story 2.4 bleibt done. Ein echtes eigenes Momentum bräuchte Ballbesitz und Ballposition je Sekunde. Sofascore erhebt diese Daten intern und exponiert nur die fertige Kurve, öffentlich gibt es sie allein bei WhoScored als Opta-Event-Feed (Selenium, rund 52 Stunden Backfill, bewusst nicht Teil dieses Epics). Die schussbasierte Kurve erklärt rund 30 Prozent der Varianz des Quell-Graphen (gemessen an 10 Spielen, in-sample) und ist deshalb Fallback, nie Ersatz. Die alte Event-Formel (r = +0,127 gegen Rauschboden +0,089) wird ersatzlos gelöscht.

**Acceptance Criteria:**

**Given** die Sofascore-event-id je Spiel aus `core.source_map_game` (Story 10.1) und den bestehenden endpunkt-agnostischen Client
**When** ein Snapshot-Build läuft
**Then** lädt die Pipeline `event/{id}/shotmap` cache-first mit genau einem Request je Spiel und legt die Schüsse in der neuen Tabelle `stats.game_shot` ab (FR-21, AR-3, NFR-7)
**And** stehen je Schuss xg, xgot, Minute und Sekunde aus timeSeconds, Situation, Körperteil, Schussart, Ergebnis, kanonische player_id, Heim-Auswärts-Flag und die Herkunfts-Spalte (FR-21, AR-15)
**And** werden die Quell-Koordinaten (playerCoordinates, goalMouthCoordinates) ausschließlich beim Ingest in das kanonische Pitch-System 105 × 68 Meter mit Angriffsrichtung als eigenem Feld umgerechnet, die Quell-Konvention verlässt die Pipeline nie (AR-14)
**And** prüft ein Duplikat-Check aus `configs/domain.yaml` das Ziel `stats.game_shot` auf seinem Schlüssel (FR-48, AR-13)
**And** ist damit der offene AR-21-Punkt zur xG-Quelle entschieden: xG kommt aus der Sofascore-shotmap, kein StatsBomb, kein Quellenmix innerhalb eines Features, und Story 3.5 baut ihre Shotmap auf `stats.game_shot` statt auf einer offenen Quellenfrage auf (AR-15, AR-21).

**Given** die Sofascore-event-id je Spiel aus `core.source_map_game` und das Backfill-Fenster
**When** der Backfill oder ein regulärer Build läuft
**Then** lädt die Pipeline `event/{id}/graph` cache-first mit genau einem Request je Spiel und `stats.game_momentum` trägt das Quell-Momentum als Primärquelle je gemapptem Spiel, unverändert übernommen, positiv gleich Heim (FR-8, AR-15, NFR-7)
**And** zählt der graph-Endpunkt im Request-Zähler und im Backfill-Budget aus Story 10.1 mit (AR-18)
**And** ist die Momentum-Abdeckung Teil des Vollständigkeits-Checks je Liga und Saison innerhalb des Backfill-Fensters (FR-48, AR-13).

**Given** ein gemapptes Spiel ohne Quell-Graph (Abruf fehlgeschlagen, Budget erschöpft oder von der Quelle nicht abgedeckt)
**When** die Pipeline die Momentum-Reihe berechnet
**Then** rechnet sie als Fallback das Gefahren-Momentum aus `stats.game_shot`: je Schuss ein kausaler Impuls mit exponentiellem Nachhall, S(m) gleich Summe über w_e mal exp(-ln2 mal (m - t_e) / halbwertszeit_minuten) für t_e kleiner gleich m, Ausgabe M(m) gleich 100 mal tanh(glaettung(S)(m) / skala), positiv gleich Heim (FR-8)
**And** liegen alle Parameter genau einmal in `configs/domain.yaml` unter der bestehenden `momentum`-Sektion mit deutschen Keys (`halbwertszeit_minuten`, `glaettung_minuten`, `skala`, `gewichte.schuss_basis`, `gewichte.xg`, `gewichte.tor`, `gewichte.wechsel`, `gewichte.rote_karte_shift`, `gewichte.rote_karte_aktiv`) und fließen als `meta.parameters` aus, kein Wert steht im Code (AR-13)
**And** stehen `gewichte.tor` und `gewichte.wechsel` bewusst auf 0: der Torschuss trägt über sein hohes xG ohnehin maximal, ein zusätzlicher Tor-Impuls verschlechtert die Korrelation gegen den Referenzgraphen messbar (0,517 mit gegenüber 0,537 ohne), Tore gehören in die Marker und nicht in die Kurve (FR-8)
**And** liegt `gewichte.rote_karte_shift` als Level-Shift zum Gegner mit dem Startwert 0,8 vor, ist aber über `gewichte.rote_karte_aktiv: false` abgeschaltet, weil die Probe zu wenige rote Karten enthielt. Der Schalter wird erst nach dem Güte-Lauf dieser Story scharf gestellt (AR-13)
**And** deckt die Reihe die gesamte Spielzeit inklusive Nachspielzeit ab, es gibt keine blinden Minuten und die Marker liegen zeitlich innerhalb der Spielzeit (Plausibilitäts-Test)
**And** wird die alte Event-Formel (Tor, Karte, Wechsel) ersatzlos entfernt, kein Pfad fällt still auf sie zurück (FR-8).

**Given** `stats.game_momentum` als vorberechnetes Snapshot-Artefakt (AR-8)
**When** der Build die Quelle je Spiel wählt
**Then** trägt jede Reihe eine Datenbasis-Spalte mit den Werten sofascore_graph, schuss_xg oder schuss_zahl, dazu die Herkunfts-Spalte je Reihe (AR-15)
**And** fällt die Reihenfolge der Quellwahl im Build und nicht zur Laufzeit (AR-8): sofascore_graph vor schuss_xg vor schuss_zahl.

**Given** ein Spiel im Fallback-Pfad, dessen Saison bei der Quelle kein xG trägt (verifiziert für 2021/22, betrifft 1.826 von 8.908 Spielen)
**When** die Pipeline das Fallback-Momentum berechnet
**Then** fällt sie auf die reinen Schusszeitpunkte zurück, jeder Schuss trägt `gewichte.schuss_basis`, und die Datenbasis-Spalte steht auf schuss_zahl (FR-8, AR-15)
**And** ist die xg-Spalte in `stats.game_shot` für diese Spiele NULL und nie 0, weil unbekannt nicht null bedeutet (AR-17)
**And** zeigt der Null-Anteils-Check nie auf die xG-Spalte einer Saison ohne xG, sondern respektiert den Zero-vs-NULL-Vertrag aus Story 10.2 (FR-48, AR-13).

**Given** ein Spiel ohne Quell-Graph und ohne Shotmap
**When** der Build läuft und der Details-Tab rendert
**Then** wird die Momentum-Sektion ausgeblendet, wie FR-8 und der bestehende API-Vertrag es festlegen (momentum null heißt Sektion ausblenden, keine Absence), es entsteht weder eine leere Fläche noch ein Fehler (FR-8, AR-11, NFR-3)
**And** führt das nie zu einer stillen Rückkehr zur alten Event-Formel (FR-8).

**Given** die 343 Spiele, für die der Quell-Graph bereits im Cache liegt und deren Shotmaps der Backfill ohnehin holt (null zusätzliche Requests)
**When** der Fallback-Güte-Lauf startet
**Then** misst er die schussbasierte Kurve gegen den Quell-Graphen mit temporalem Split und festem Seed, Parameter werden ausschließlich auf dem Trainingsteil gefittet und ausschließlich auf dem Holdout bewertet (NFR-4)
**And** landet das Ergebnis als strukturierte Snapshot-Tabelle `stats.momentum_calibration` (Split, Spielzahl, Spearman, Pearson, Vorzeichen-Übereinstimmung, Lag-Maximum, Parametersatz), nicht als Notebook und nicht als Markdown-Notiz (AR-16, AR-18)
**And** ist der Report die dokumentierte Güte-Aussage für die Datenbasis-Zeile des Fallbacks und keine Umschalt-Automatik: die Primärquelle bleibt der Quell-Graph unabhängig vom Ergebnis (FR-8).

**Given** eine Momentum-Reihe
**When** der Details-Tab rendert
**Then** weist die Datenbasis-Zeile die tatsächlich genutzte Quelle je Spiel aus (Quell-Momentum, Schüsse mit xG oder Schusszeitpunkte) (FR-8, AR-19, UX-DR11)
**And** trägt der Fallback den ehrlichen Titel "Gefahren-Momentum" und nennt die Grenze im Klartext: Druckphasen ohne Abschluss bleiben unsichtbar, und Ecken sind zeitpunktgenau gar nicht verfügbar, weil die Quelle sie nur als Halbzeit-Aggregat führt (UX-DR11, NFR-3)
**And** nutzt der Graph weiter die Chart-Basisschicht aus Story 2.3 mit tastatur-erreichbarem Tooltip und zugänglicher Datentabelle (UX-DR11).

**Given** Tore, Elfmeter und Karten zu einem Spiel mit Momentum-Reihe
**When** der Momentum-Graph rendert
**Then** liegen die Marker in eigenen Spuren über und unter der Chart-Fläche statt als Punkt auf der Balkenspitze, sie verschwinden nie im Balken (FR-8, UX-DR12)
**And** ist jeder Marker zweikanalig kodiert (Icon plus Position in der Team-Spur plus Text im Tooltip, Farbe nie alleiniger Träger), die Icons kommen aus lucide, kein Emoji (UX-DR16)
**And** erscheinen Karten überhaupt erstmals im Graphen, Elfmeter sind vom regulären Tor unterscheidbar (FR-6, FR-8).

**Given** die vorhandenen Roh-Events (Sofascore-incidentClass mit penalty und ownGoal, Transfermarkt-description mit den Mustern "Penalty" und "Own-goal")
**When** ein Snapshot-Build läuft
**Then** trägt `stats.game_event` die neue Spalte `tor_art` mit den Werten regular, elfmeter und eigentor, gefüllt ohne einen einzigen zusätzlichen Request (FR-6, AR-15)
**And** wird ein Eigentor nicht länger als Tor des Schützen gezählt, das repariert die 751 Tor-Zeilen von 25.033, in denen der Torschütze heute im Lineup des Gegners steht und damit jede Spielerstatistik verfälscht (FR-6)
**And** ist die Herkunft der Tor-Art je Zeile ausgewiesen (Sofascore-incidentClass oder TM-description), die Quellen werden innerhalb der Spalte nie gemischt, sondern nach Vorrang gewählt (AR-15)
**And** prüft ein Regressionstest an einem bekannten Eigentor-Spiel aus dem Beispiel-Snapshot, dass das Tor dem profitierenden Team und nicht dem Schützen als Torerfolg zugerechnet wird (FR-6, AR-18).

**Given** ein Spiel mit Eigentor im Snapshot
**When** die Event-Timeline rendert
**Then** erscheint das Eigentor als eigener Event-Typ mit Zusatz "Eigentor" beim Schützen, das Tor zählt für das gegnerische Team im Spielstand (FR-6, UX-DR16)
**And** trägt ein Elfmetertor den Zusatz "Elfmeter", zweikanalig über Icon und Text (FR-6, UX-DR16)
**And** bleibt die Timeline bei fehlender `tor_art` (Alt-Snapshot ohne die neue Spalte) funktionsfähig und rendert das Tor als regular, ohne zu brechen (AR-11).

### Story 10.4: Spielerfotos, volle Team-Statistiken und kompakte Aufstellung

As a Scout,
I want Spielerfotos an den Aufstellungs-Markern, den vollen Satz Team-Statistiken und ein Spielfeld in lesbarer Größe,
So that ich Spieler auf einen Blick wiedererkenne, das Kräfteverhältnis eines Spiels vollständig statt in sechs Kategorien lese und die Aufstellung ohne Scrollen erfasse.

**Hinweis:** Diese Story zieht den Owner-Entscheid "Spielerfotos ja" in FR-18, UX-DR19 und AR-12 nach (neue Wortlaute in Teil 1). Der Initialen-Avatar bleibt der dokumentierte Fallback für fehlende Quell-ID, Ladefehler und Offline-Betrieb. Der Entscheid steht datiert und begründet im Spec Change Log, er wird nicht still gemacht.

**Acceptance Criteria:**

**Given** die Sofascore-Spieler-ID liegt aus dem lineups-Ingest von Story 10.2 je Aufstellungs-Zeile im Snapshot (sie fällt dort ohne eigenen Request an)
**When** die Pipeline den Snapshot baut und die API die Aufstellung ausliefert
**Then** enthält die Response je Spieler die Sofascore-Spieler-ID als eigenes Feld, mehr nicht (keine Bild-URL, kein Bild-Blob), das Frontend setzt sie in das URL-Template aus `meta.parameters` ein und lädt das Bild direkt im Browser des Nutzers (verifiziert: 200, image/webp, ca. 4,2 KB, `access-control-allow-origin: *`, `cache-control: max-age=86400`) (FR-18, AR-11, AR-13)
**And** gibt es keinen Bild-Proxy, keinen Server-seitigen Bild-Fetch und keinen eigenen Bild-Cache, kein einziges Byte Bilddaten liegt im Repo, im Snapshot oder unter `seed/`, weitergegebene Artefakte bleiben bildfrei (AR-12 in der neuen Fassung, AR-19)
**And** weist der Request-Zähler im Manifest für dieses Feature null zusätzliche Sofascore-Requests im Build aus, das Tagesbudget aus Story 10.1 bleibt unberührt (AR-18, NFR-7)
**And** steht das Feld auf NULL, wenn die Sofascore-ID fehlt, nie auf 0 oder Leerstring (AR-17).

**Given** ein Spieler mit Sofascore-ID in der Aufstellung oder im Profilkopf
**When** die Ansicht rendert
**Then** zeigt der Avatar das Spielerfoto in der Ziel-Geometrie des bisherigen Initialen-Avatars, mit fester Box, `loading="lazy"` und deutschem alt-Text aus dem Spielernamen (FR-18, UX-DR16)
**And** ersetzt das Foto den Platzhalter maßgleich, es entsteht weder beim Laden noch beim Fehlschlag ein Layout-Sprung (UX-DR14)
**And** bleibt der Avatar Hairline-gerahmt im Radius-Band, keine neue Elevation, keine Deko-Animation beim Laden (UX-DR17, UX-DR19).

**Given** ein Spieler ohne Sofascore-ID, weil sein Spiel keinen Lineup-Payload hat oder er in der ID-Brücke aus Story 10.2 unmatched blieb
**When** die Aufstellung oder der Profilkopf rendert
**Then** rendert der bestehende Initialen-Avatar als Fallback, ohne Bild-Request, ohne Absenz-Panel und ohne Lücke im Marker (FR-18, UX-DR19)
**And** bleibt die Aufstellung vollständig, ein fehlendes Foto degradiert nie den Spieler-Marker, den Namen oder die Rückennummer (NFR-3).

**Given** das Bild lädt nicht (App offline gemäß NFR-1, Netzfehler, 403 oder 404 von der Bild-URL)
**When** der Browser den Fehler meldet
**Then** schaltet der Avatar per `onError` auf den Initialen-Avatar um, es erscheint kein kaputtes Bild-Symbol, keine Fehlermeldung und kein Retry-Sturm (NFR-3, UX-DR14)
**And** funktionieren Aufstellung, Profilkopf und der gesamte Rest der Seite ohne Internetverbindung vollständig aus dem lokalen Snapshot, das Foto ist bewusst der einzige Inhalt, der Netz braucht, und sein Ausfall ist folgenlos (NFR-1, AR-12).

**Given** die statistics-JSONs liegen für 997 Spiele bereits im Quell-Cache (bis zu 47 Kategorien in der Periode gesamt, rund 37 je Halbzeit), `parse_statistics_rows` liest davon heute 6
**When** der Snapshot-Build läuft
**Then** parst die Pipeline alle verfügbaren Kategorien je Periode aus dem Cache, ohne einen einzigen zusätzlichen Netz-Request (FR-7, AR-18)
**And** steht die Auswahl der ausgelieferten Kategorien samt ihrer Gruppierung nach den sieben Quell-Gruppen (Spielübersicht, Schüsse, Angriff, Pässe, Zweikämpfe, Defensive, Torwart) genau einmal in `configs/domain.yaml` und fließt als `meta.parameters` aus, keine Kategorien-Liste als Konstante im Code (AR-13)
**And** trägt jede Statistik-Zeile die Herkunfts-Spalte, fehlende Kategorien und Perioden liegen als NULL vor, nie als 0 (AR-15, AR-17).

**Given** ein beendetes Spiel mit vollem Statistik-Bestand im Snapshot
**When** der Scout den Statistiken-Tab öffnet und die Perioden-Filter-Chips aus Story 2.3 nutzt
**Then** erscheinen die Kategorien in benannten Gruppen statt als eine lange Liste, die Balken-Gegenüberstellung und der Perioden-Filter bleiben die Komponenten aus Story 2.3 ohne zweite Implementierung (FR-7, UX-DR8, UX-DR11)
**And** werden nur tatsächlich vorhandene Kategorien gerendert, keine wird mit 0 gefüllt, und jedes Panel trägt Quellenangabe und Datenbasis (FR-7, AR-19)
**And** erscheint eine Kategorie, die nur als Gesamtwert vorliegt, unter "Gesamt" und nicht als tote Option in den Halbzeit-Filtern (FR-7, UX-DR8).

**Given** ein Viewport von 1920px, das Spielfeld trägt heute `aspect-[105/68] w-full` ohne Deckel und wird über 1000px hoch
**When** der Scout den Aufstellungen-Tab öffnet
**Then** deckelt die Pitch-Komponente ihre Breite auf die Arbeitsbreite von etwa 1280px und zentriert das Feld, das Seitenverhältnis 105 zu 68 und das kanonische Pitch-Koordinatensystem bleiben unverändert (AR-14, UX-DR13, UX-DR18 in der neuen Fassung)
**And** trägt das Aufstellungs-Skeleton denselben Deckel in derselben Ziel-Geometrie, sodass beim Übergang von Skeleton zu Feld kein Layout-Sprung entsteht (UX-DR14, UX-DR18)
**And** bleibt die Darstellung unter etwa 1024px einspaltig und scrollt horizontal ausschließlich im eigenen Container, nie die Seite (UX-DR18).

**Given** ein beendetes Spiel mit Karten und Wechseln, deren Events bereits im selben API-Response liegen wie die Aufstellung
**When** die Spielfeld-Grafik rendert
**Then** trägt der Spieler-Marker seine Karten- und Wechsel-Icons, das Frontend joint die Events über die player_id ohne API-Änderung und ohne zweiten Request (FR-6, FR-9, AR-5)
**And** sind die Marker-Icons zweikanalig kodiert (Symbol plus deutscher aria-Text mit Minute im Format "45+2", Farbe nie alleiniger Träger), Ein- und Auswechselminute stehen am jeweiligen Spieler (UX-DR13, UX-DR16, AR-17)
**And** bleibt der Rating-Chip-Slot am Marker die typisierte Absenz aus Story 2.5 mit deutschem Erklärtext, diese Story füllt ihn nicht, Epic 4 füllt ihn ohne UI-Umbau (AR-11, UX-DR13).

**Given** ein aktiver Snapshot aus der Zeit vor dieser Story, der weder die Sofascore-Spieler-ID an der Aufstellung noch die erweiterten Statistik-Kategorien führt
**When** Aufstellungen-Tab und Statistiken-Tab rendern
**Then** liefert die API die Foto-ID als NULL und die fehlenden Kategorien gar nicht, der Initialen-Avatar greift und die bekannten sechs Kategorien rendern unverändert (AR-11, AR-17)
**And** entsteht kein Fehler, kein 0-Wert und keine leere Kategorie-Gruppe, der Alt-Snapshot bleibt vollständig bedienbar (AR-3, UX-DR3).

---

# TEIL 4: Eingriffe in bestehende Epics

**1. `epics.md`, Requirements Inventory: FR-8, FR-18, NFR-7, UX-DR18, UX-DR19, AR-12, AR-17, AR-21 durch die Wortlaute aus Teil 1 ersetzen.** Ohne AR-17 liest sich der Zero-vs-NULL-Vertrag als Bruch der eigenen Regel, ohne AR-12 kollidiert das Foto frontal mit "keine Laufzeit-Requests außer /api/*", ohne UX-DR18 steht der 1280px-Deckel auf keiner Anforderung.

**2. `epics.md`, FR Coverage Map (Z. 224 bis 273): zehn Zeilen nachziehen.**

```
FR-6: Epic 2 — Event-Timeline (Tor-Art und Eigentor-Korrektur in Epic 10)
FR-7: Epic 2 — Match-Statistiken (volle Kategorien-Tiefe in Epic 10)
FR-8: Epic 2 — Momentum-Graph (Quell-Momentum flächendeckend, Fallback und Marker-Spuren in Epic 10)
FR-18: Epic 3 — Profilkopf mit Bio und Soft-Facts (Spielerfoto und Soft-Facts-Datenbasis in Epic 10)
FR-20: Epic 3 — Leistungsdaten Saison und Spiel (Datenschicht stats.player_match_stats in Epic 10)
FR-21: Epic 3 — Heatmap und Shotmap (Schuss-Datenschicht stats.game_shot in Epic 10)
FR-30: Epic 4 — Rating-Validierungs-Report (Referenz-Rating-Ingest in Epic 10)
FR-44: Epic 1 — Daten-Inventur (Sofascore-Coverage in Epic 10)
FR-46: Epic 1 — ID-Mapping (deterministische Sofascore-Brücke in Epic 10)
FR-47: Epic 1 — Refresh-Lauf (Backfill-Modus und Quellen-Registrierung in Epic 10)
FR-48: Epic 1 — Datenqualitäts-Checks (Vollständigkeits-Checks in Epic 10)
```

**3. `epics.md`, Epic-Abschnitt Epic 10 einfügen zwischen dem Ende von Story 2.6 und `## Epic 3`.** Der Bestand führt die Epic-Abschnitte in Bau-Reihenfolge, Epic 10 wird vor Epic 3 gebaut.

**4. Story 2.4 und spec-2-4: kein Statusrücksetzer.** Die Produktentscheidung vom 2026-07-12 (Sofascore-graph primär) bleibt bestätigt, Story 2.4 bleibt done und `spec-2-4-timeline-momentum.md` bleibt unangetastet. Was sich ändert (alte Fallback-Formel raus, schussbasierter Fallback rein, Marker-Spuren statt ReferenceDot auf der Balkenspitze, Tor-Art), liegt vollständig in Story 10.3, die `game_events.py`, `momentum-chart.tsx` und `configs/domain.yaml` dort anfasst, ohne 2.4 wieder zu öffnen. Wichtig fürs Verständnis: die alte Formel liefert heute 771.884 von 802.416 Momentum-Zeilen im aktiven Snapshot, mit dem graph-Backfill dreht sich das Verhältnis um.

**5. `studie/implementation-artifacts/sprint-status.yaml`: Epic 10 mit seinen vier Stories aufnehmen.** Ohne diesen Eintrag steht Epic 10 nirgends im Tracking.

**6. `epics.md`, Story 3.5 (Heatmap und Shotmap): die AR-21-Verweise im ersten und letzten Given-Block konkret machen.** Schuss-Quelle und xG-Quelle sind die Sofascore-Shotmap aus Epic 10 (`stats.game_shot`), ohne Mix. Der Roh-Event-Tiefenpfad für die Heatmap bleibt unverändert offen. Kein Story-Umbau, die ACs treffen bereits das Richtige.

**7. `epics.md`, Story 4.1 (SV-Match-Rating): fünf neue AC-Zeilen im ersten Given-Block.** Handgewichte je Positionsgruppe als Rückgrat mit Werten genau einmal in `configs/domain.yaml`, Offensivgruppen (ST, FL, OM, ZM) ergebnisverankert nachgeschärft auf (expectedGoals + expectedAssists) p90, Defensivgruppen (IV, DM, AV, TW) handgewichtet bis es Ballbesitz-Sequenzen gibt. Das Sofascore-Rating ist niemals Trainingsziel, es liegt nur in `stats.player_match_rating_ref` und dient allein dem Validierungs-Report aus Story 4.2, ein Test verbietet seine Referenz in jeder Feature-View (AR-15). Ergebnisinformation ist als Feature verboten (Sperrliste in `configs/domain.yaml`, Test bricht den Build). `goalsPrevented` wird selbst aus der Shotmap gerechnet (xGOT der Schüsse aufs Tor minus kassierte Tore), nie als Quell-Spalte übernommen. Seltene Katastrophen (verschossener Elfmeter, verursachter Elfmeter, Eigentor, Fehler vor Gegentor, Platzverweis) tragen ein festes Handgewicht und werden von keinem Prävalenzfilter aussortiert.

**8. `epics.md`, Story 4.2 (Rating-Transparenz): den Given-Block "die per Inventur-Report gewählte Referenz-Rating-Quelle (AR-21)" konkret machen.** Die Referenz kommt aus demselben lineups-Payload wie die Feature-Zähler, kostet null zusätzliche Requests und ist keine eigene Quelle im Refresh-Framework, sondern ein Nebenprodukt des Ingests aus Story 10.2. Zwei ACs ergänzen: Referenz liegt in `stats.player_match_rating_ref`, physisch getrennt von jeder Feature-View, ein Test verbietet ihre Referenzierung (FR-30, AR-15).

**9. `epics.md`, Story 4.4 und 4.5: Herkunft der Pools ergänzen.** Pool-Definitionen (Liga × Saison × Positionsgruppe) und das kanonische 8er-Positionsgruppen-Enum entstehen in Story 10.2 und werden von Rating, Rollen, Similar und Radar unverändert wiederverwendet, keine Story definiert sie ein zweites Mal (AR-13). Ohne den Vermerk legt Story 4.1 sie erneut an.

**10. `epics.md`, Epic-List: Hinweise-Zeilen von Epic 3, Epic 4 und Epic 7 nachziehen.** Epic 3 und Epic 7 tragen ein, dass Epic 10 (Baustufe 2b) vorausgeht und die Spieler-Statistik-Datenschicht liefert (Epic 3: Saisonstatistik, Match-Log, Shotmap, Spielerfoto. Epic 7: Spieler-Forecast braucht die Feature-Views und das SV-Rating). Epic 4 ergänzt: "Feature-Views, Pool-Definitionen, Positionsgruppen-Enum und der Zero-vs-NULL-Vertrag kommen aus Epic 10 (Baustufe 2b) und werden hier nur genutzt, nicht neu definiert. Das Rating-Design (Handgewichte als Rückgrat, Offensivgruppen ergebnisverankert, Sofascore-Rating ausschließlich als Referenz) ist mit Epic 10 entschieden."

**11. `epics.md`, Rollen-Sweep: die Rolle "Gutachter" fällt projektweit weg.** Sechs Fundstellen: Story 4.2, Story 5.4, die beiden Epic-9-Stories, der Epic-9-Absatz in der Epic List ("Gutachter kommen per README") und Story 2.6 (drei Stellen). Ersatz je Kontext: "Scout" für Nutzersicht, "Analyst" für Modellgüte und Reports, "Betreiber (Robin)" für Betrieb und Quickstart. Das Projekt ist privat, es gibt keinen Gutachter.

**12. `configs/domain.yaml`: neue und geänderte Sektionen.**
- `request_budget` additiv, kein Move: `match_stats.request_budget: 400` und `game_events.request_budget: 400` bleiben, wo sie sind und gelesen werden. Neu je Quelle: `backfill_budget`, `throttle_seconds` (mindestens 1,0), `abort_on_status: [403, 429]`, `backfill_fenster` als Stufenliste (Stufe 1: Big-5 2024/25 und 2025/26. Stufe 2: 2022/23 und 2023/24, xG vorhanden. Stufe 3: 2021/22, ohne xG. Stufe 4: 2015/16 bis 2020/21, voll ohne xG. Stufe 5: 2012/13 bis 2014/15, nur Skelett aus events/round für Kickoff und Wetter). Die Stufen 4 und 5 sind per Coverage-Probe vom 2026-07-14 belegt (45 Requests, 0 Sperren): ab 2015/16 volle lineups mit Rating 22 von 22 und Sofascore-Player-IDs, graph mit 92 Punkten und shotmap ohne xG, davor nur startTimestamp, Ergebnisse und 6 rudimentäre Statistik-Keys je Spieler, weder shotmap noch graph noch rating. Die aktive Stufenmenge ist die Grundlage der Nicht-anwendbar-Regel des DQ-Checks.
- `mapping.register.min_season`: 2021 wird zu 2012 (Owner-Entscheid 2026-07-14: maximale Historie). Der R2-Spiegel trägt für unsere Ligen durchgängig Saisons ab 2012 (25.241 Spiele statt 8.906, game_events ab 2006, game_lineups ab 2013). Kostet null Requests, nur Build-Zeit und Snapshot-Größe. Wetter für die Altsaisons hängt an kickoff_utc und damit an ESPN- oder Sofascore-Discovery, Open-Meteo selbst reicht beliebig weit zurück und ist keine Graubereichs-Quelle.
- `momentum`, bestehende Sektion, deutsche Keys und bestehende Verschachtelung erhalten: `glaettung_minuten: 3`, `halbwertszeit_minuten: 3`, `skala: 2.0`, `gewichte.schuss_basis: 0.35`, `gewichte.xg: 2.5`, `gewichte.tor: 0`, `gewichte.wechsel: 0`, `gewichte.rote_karte_shift: 0.8`, `gewichte.rote_karte_aktiv: false`. `fenster_minuten` und die alten Tor-, Karten- und Wechsel-Gewichte fallen weg. Dazu die Parameter des Fallback-Güte-Laufs (Split, Seed), keine Umschalt-Schwellen, denn die Primärquelle bleibt der Quell-Graph.
- `positionsgruppen` neu: das kanonische 8er-Enum (TW, IV, AV, DM, ZM, OM, FL, ST) samt Zuordnungsregel, das AR-13 seit jeher fordert und das dort heute fehlt.
- `pools` neu: Pool-Definitionen Liga × Saison × Positionsgruppe, eine Quelle für Rating, Rollen, Similar und Radar.
- `rating` neu: `min_minutes: 20` (aus FR-28), Handgewichte je Positionsgruppe, feste Katastrophen-Gewichte, `forbidden_features` als Sperrliste (Gegentore, Tordifferenz, Endstand und Ableitungen), Mindest-Stichprobe je Positionsgruppe für den Validierungs-Report.
- `spalten_klassen` neu: der Zero-vs-NULL-Vertrag in drei Regeln. R1 Ereigniszähler (totalShots, totalPass, duelWon, totalTackle und rund 45 weitere): fehlt heißt 0. R2 Messgrößen (kilometersCovered, topSpeed): fehlt heißt NULL. `rating` fällt nicht unter R2, es liegt ausschließlich in `stats.player_match_rating_ref`. `goalsPrevented` fällt nicht unter R2, es wird aus der Shotmap gerechnet. R3 xG-Familie: 0 wenn kein Schuss und die Saison trägt xG, NULL wenn die Saison kein xG trägt.
- `statistik_kategorien` neu: Auswahl und Gruppierung der Team-Kategorien nach den sieben Quell-Gruppen.
- `bild_templates` neu: URL-Templates für Spielerfoto und Vereinswappen plus Abschalt-Flag, damit keine URL im Frontend hartkodiert steht (AR-12, AR-13).
- `dq.null_semantics`: bleibt eine Opt-in-Zielliste, es gibt keine Ausschlussliste. Keine R1-Spalte wird je als `target` eingetragen, ein pytest erzwingt die leere Schnittmenge.
- `dq.duplicates.targets`: ergänzen um `stats.player_match_stats (game_id, player_id)` und `stats.game_shot` auf seinem Schlüssel.
- `dq.completeness` neu: Mindest-Abdeckung je Liga und Saison für `stats.match_stats`, `stats.game_lineup`, `stats.player_match_stats`, `stats.game_shot` und `stats.game_momentum`. Heute prüft kein DQ-Check die Vollständigkeit dieser Tabellen.

**13. Änderungsorte außerhalb von `epics.md`.** FR-8 steht in `prds/prd-wbs_final_project-2026-07-10/prd.md:125-129` (inklusive der `[ANNAHME: ...]`-Zeile) und noch einmal auf `prd.md:526`. FR-18 steht auf `prd.md:196-201` ("Foto-Platzhalter"). NFR-7 steht auf `prd.md:462`. Der Avatar steht in `ux-designs/.../DESIGN.md:375` ("64px, Initialen in text-muted auf surface-3"), die Arbeitsbreite auf `DESIGN.md:337`. Der Architektur-Spine führt die xG-Quelle in seiner eigenen Deferred-Tabelle (`ARCHITECTURE-SPINE.md:226-231`) und den Quell-Zugriff als Rules-Zeile (`ARCHITECTURE-SPINE.md:137`). Alle diese Stellen ziehen mit, sonst widerspricht der Spine dem Epic am Tag der Umsetzung.

---

# TEIL 5: Offene Risiken

**Der Backfill ist ungeprobt.** Das Höchste, was dieses Projekt je gegen Sofascore gefahren hat, sind rund 2.047 Requests über alle Builds zusammen. Der Backfill braucht rund 10.740 an einem Stück, davon je 3.504 lineups, shotmaps und graphs plus 228 Discovery, bei 1,3 s Drossel etwa 3,9 Stunden ohne Pause. Ob die Quelle das durchlässt, weiß niemand. Deshalb sind Resume aus dem Cache und der harte Stopp der Quellen-Phase bei 403 oder 429 Abnahmekriterium und nicht Kür. Deshalb läuft der Backfill in einer über Ligen und Saisons verteilten Reihenfolge (Round-Robin über Liga × Saison, innerhalb stabil sortiert) statt wie heute `ORDER BY date DESC`. Sonst liegt eine Abbruch-Lücke geschlossen an einem Ende des Fensters und fällt keinem auf. Fällt die Wand trotzdem, ist das Fenster kleiner zu schneiden (eine Saison statt zwei), nicht die Drossel zu senken.

**Das Momentum ist eine fremde Modellausgabe, 1:1 übernommen, und das ist eine bewusste Entscheidung.** Ein echtes eigenes Momentum bräuchte Ballbesitz und Ballposition je Sekunde. Sofascore erhebt diese Daten intern und exponiert nur die fertige Kurve, öffentlich liefert sie allein WhoScored als Opta-Event-Feed (Selenium, rund 52 Stunden Backfill, Blockrisiko ungeprobt, bewusst nicht Teil dieses Epics). Für den Zielmarkt 4. bis 6. Liga liefert später die CV-Pipeline aus Epic 8 genau diese Daten aus dem eigenen Video, dort gibt es Sofascore ohnehin nicht, und die Fallback-Formel aus 10.3 ist dann der Startpunkt für ein echtes eigenes Momentum. Offen bleibt außerdem, ob der graph-Endpunkt die älteren Saisons vollständig abdeckt, geprobt ist er nur für die gecachten Spiele ab 2024. Die Fallback-Güte (r = +0,537 gegen den Quell-Graphen) steht auf n = 10 Spielen in-sample, der Güte-Lauf der Story misst sie sauber nach, entscheidet aber nichts mehr um.

**Die Rating-Entscheidung steht auf einem Mechanismus-Argument, nicht auf Signifikanz.** Der Grund gegen das Sofascore-Rating als Trainingsziel ist hart: es korreliert bei Verteidigern mit dem Gegentor des Teams (rho -0,60 IV, -0,57 AV, -0,54 TW) und bei Stürmern praktisch nicht (-0,06). Wer darauf trainiert, lernt bei fast der Hälfte aller Feldspieler das Spielergebnis zu lesen. Der Grund für die Handgewichte gegen das gelernte Modell ist dagegen schwach: auf der einzigen nicht-zirkulären Metrik (Marktwert, kontrolliert für Alter, Liga, Position und Teamstärke) liegen Handgewichte bei 0,191 und das supervised Modell bei 0,167, und diese Differenz schließt die Null ein. Die Stichprobe (300 Spiele, 3.889 Spielerzeilen, Median 2 Spiele je Spieler in der Testsaison) trägt die Entscheidung nicht statistisch. Sie ist eine begründete Meinung, keine Messung, und gehört so in die Spec.

**Das Defensiv-Rating bleibt vorerst handgewichtet, weil die ergebnisverankerte Zielgröße kaputt ist.** Das getestete Defensiv-Ziel (Gegner-xG im On-Pitch-Fenster) hat 72,8 Prozent seiner Varianz zwischen Team-Spielen statt zwischen Spielern und korreliert stärker mit der Tabellenstärke (0,228) als Sofascore selbst (0,143). Es misst das Team, nicht den Spieler. Eine tragfähige Alternative bräuchte Ballbesitz-Sequenzen, und die einzige greifbare Quelle dafür ist WhoScored über Selenium mit rund 52 Stunden Backfill. Das ist bewusst nicht Teil von Epic 10.

**`goalsPrevented` selbst zu rechnen kostet Torwart-Qualität, und das ist gewollt.** Übernommen aus der Quelle liegt der TW-rho bei 0,81, selbst gerechnet aus der Shotmap bei etwa 0,44. Die Quell-Spalte wäre Sofascores Modell durch die Hintertür, und dann wäre die Kritik an Sofascore geheuchelt. Der Abfall ist der Preis für die Ehrlichkeit.

**Der Fallback ist nicht Sofascores Kurve, und das muss am Chart stehen.** Sofascore misst Ballbesitz und Druck und ist in 92 von 92 Minuten ungleich null. Die schussbasierte Kurve erklärt rund 30 Prozent ihrer Varianz. Zehn Minuten Belagerung ohne Abschluss sehen dort aus wie Leerlauf. Ecken sind zeitpunktgenau überhaupt nicht verfügbar (incidents kennen keine Ecke, `statistics.cornerKicks` gibt es nur als Halbzeit-Aggregat). Der Fallback heißt deshalb "Gefahren-Momentum, Datenbasis Schüsse" und nicht "Momentum", und er tritt nur an, wo der Quell-Graph fehlt.

**Rote Karte als Level-Shift ist ungeprobt.** Das Gewicht 0,8 steht in der Config, aber die Probe hatte zu wenige rote Karten, um es zu belegen. Es liegt hinter dem Schalter `rote_karte_aktiv: false` und wird erst nach dem Güte-Lauf scharf geschaltet.

**Spielerfotos laden beim Nutzer von einem Drittanbieter.** Der Hotlink umgeht keinen Schutz (`access-control-allow-origin: *`, `cache-control: max-age=86400`) und für ein privates Projekt auf einem Entwickler-Rechner ist das unkritisch. Bei einer Veröffentlichung ist es zu klären, und dasselbe gilt für das bereits gebaute Wappen-Hotlinking. Die technische Vorsorge ist getroffen: das Foto ist rein dekorativ, jede Information steht auch als Text da, der Initialen-Fallback greift bei Ladefehler und offline ohne Layout-Sprung, und das Feature lässt sich mit einer Config-Zeile abschalten.

**Gesundheitsdaten müssen vor dem ersten Backfill gestrippt sein.** Der lineups-Payload enthält `missingPlayers` mit Ausfallgründen im Klartext ("MCL Knee Injury") und Namen. Das sind Gesundheitsdaten nach Art. 9 DSGVO. Der Strip gehört in den Cache-Write und muss stehen, bevor der erste Backfill-Request rausgeht, nicht in den Ingest danach. Läuft der Backfill vorher, liegen 3.504 Payloads mit Verletzungsdiagnosen auf der Platte.

**Der Vollständigkeits-Check kann das Gate dauerhaft rot färben.** Der Backfill deckt 3.504 von 8.908 Spielen ab. Ohne die Nicht-anwendbar-Bedingung "Saison außerhalb des Backfill-Fensters" schlägt der neue DQ-Check für 2021/22 bis 2023/24 dauerhaft an. Das Fenster steht deshalb in `configs/domain.yaml` und der Check liest es, statt es zu raten.

---

**Der Historien-Ausbau ist gestuft, nicht pauschal (Owner-Entscheid 2026-07-14: so weit zurück wie möglich).** Die Transfermarkt-Massendaten reichen gratis bis 2012 zurück, dazu liegen `transfers.csv.gz` und `player_valuations.csv.gz` auf demselben R2-Spiegel (live verifiziert, heute nicht ingestiert, kommen mit Story 3.3). Sofascore je Spiel ist der teure Teil: die volle Historie bis 2012 wären rund 78.000 Requests und etwa 28 Stunden Drosselzeit, die Payload-Tiefe sinkt rückwärts (61 bis 62 Statistik-Keys in 24/25, 46 bis 49 in 21/22, rund 24 bis 37 zwischen 15/16 und 20/21, nur 6 in 12/13) und xG existiert erst ab 2022/23. Die Coverage-Probe vom 2026-07-14 hat die Grenzen gezogen: volle Daten ohne xG reichen bis 2015/16 zurück, davor gibt es nur Skelett (Kickoff, Ergebnisse, Minimal-Aufstellungen). Sofascore listet die Ligen zwar bis in die 60er, brauchbare Detail-Daten enden real um 2015. Deshalb Fensterstufen: jede Stufe ein eigener dokumentierter Nachtlauf. Für das Modellieren trägt die tiefe Historie am meisten bei Ergebnissen, Transfers und Marktwerten, am wenigsten bei Spieler-Match-Stats, die so weit zurück womöglich gar nicht existieren.

---

# TEIL 6: Empfohlene Reihenfolge

**Story 10.1 zuerst, ohne Ausnahme.** Sie enthält den `missingPlayers`-Strip, und der muss stehen, bevor der erste lineups-Request rausgeht. Sie enthält außerdem Resume, Quellen-Stopp, Request-Zähler und die persistente Zuordnung in `core.source_map_game`. Ohne diese vier läuft der Backfill blind, und ein Abbruch nach 2.000 Requests kostet die 2.000 Requests noch einmal. 10.1 blockiert 10.2, 10.3 und 10.4 vollständig.

**Dann Story 10.2.** Sie zieht die 3.504 lineups, baut die ID-Brücke, das Positionsgruppen-Enum, den Zero-vs-NULL-Vertrag, die Feature-Views und die Pools. Sie liefert nebenbei die Sofascore-Spieler-ID, ohne die Story 10.4 kein Foto zeigen kann, und das Referenz-Rating, ohne das Story 4.2 nicht abnehmbar ist. Der `date_of_birth`-Fix gehört hier hinein, weil er die Mapping-Qualität hebt, auf der die Brücke steht. 10.2 blockiert 10.4 (Foto) und Epic 4 komplett.

**Dann Story 10.3.** Sie zieht die 3.504 shotmaps und die 3.504 graphs und braucht dafür das Budget und den Resume aus 10.1. Der Fallback-Güte-Lauf (temporaler Split, fester Seed, null zusätzliche Requests) läuft, sobald die Shotmaps der 343 Cache-Spiele da sind, und dokumentiert die Güte des Fallbacks, umentscheiden muss er nichts mehr. Die Tor-Art (Elfmeter, Eigentor) kostet null Requests und kann parallel zur Wartezeit gebaut werden, sie repariert die 751 falsch zugeordneten Tore, auf denen jede Spielerstatistik steht. 10.3 blockiert Story 3.5 (Shotmap).

**Story 10.4 zuletzt.** Sie kostet keinen einzigen zusätzlichen Request: das Foto ist ein Frontend-Hotlink auf eine ID aus 10.2, die vollen Team-Kategorien werden aus 997 bereits gecachten statistics-JSONs nachgeparst und der Spielfeld-Deckel ist eine CSS-Zeile plus dieselbe Zeile im Skeleton. Sie ist die einzige Story des Epics, die ohne Netz auskommt, und deshalb der sichere Puffer, falls der Backfill gegen eine Wand läuft.

**Parallel möglich, weil ohne Netz:** Tor-Art aus den Roh-Events (Teil von 10.3), Spielfeld-Deckel und Statistik-Kategorien (Teil von 10.4), der `date_of_birth`-Fix (Teil von 10.2). Wer die 2,5 Stunden Backfill wartet, baut diese drei.

**Historien-Ausbau nach den vier Stories:** erst `min_season` auf 2012 mit einem vollen Verifikations-Build (TM-Massendaten, null Requests), dann Kickoff- und Wetter-Backfill für die Altsaisons, dann die Sofascore-Fensterstufen 2 bis 5 als je ein weiterer dokumentierter Nachtlauf. Kein Schritt davon blockiert Epic 3.

**Nach Epic 10 geht Epic 3 an den Start.** Story 3.4 hat dann ihre Saisonstatistik, Story 3.5 ihre Schüsse, Story 4.1 ihre Feature-Views und Story 4.2 ihr Referenz-Rating, und Story 3.3 findet `transfers.csv.gz` und `player_valuations.csv.gz` bereits als bekannte, verifizierte Quellen vor.