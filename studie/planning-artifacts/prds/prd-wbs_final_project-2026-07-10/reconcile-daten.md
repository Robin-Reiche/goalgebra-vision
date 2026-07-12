# Input-Abgleich Datenrealität: PRD vs. Datenkatalog

Stand: 2026-07-10. Geprüft: `prd.md` und `addendum.md` gegen `docs/daten-katalog.md` (live-verifiziert 2026-07-10) und `docs/datenquellen-recherche.md`. Fokus: FRs ohne belastbaren Datenpfad, verschwiegene NFR-Risiken, falsche Coverage-Behauptungen, ungenutzte Datenchancen.

**Gesamturteil:** Die PRD ist datenseitig überwiegend ehrlich (Snapshot-Betrieb, Degradation, kein FBref-Advanced-Dump, Sprachen als Heuristik). Drei Stellen behaupten aber mehr, als die Datenlage hergibt: der Heatmap-Fallback (FR-21), der Transfermarkt-Datenpfad für die deutschen Ligen (Addendum) und die Leihen-Trennung (FR-34). Dazu kommen unbenannte Coverage-Grenzen unterhalb der Big-5 (xG, Quoten, Rollen-Features) und verschwiegene Frische-Risiken (transfermarkt-Pipeline rot, reep eingefroren).

---

## 1. Befunde

### B1 [HIGH] FR-21: Der Heatmap-Fallback ist eine Scheinabsicherung, der Primärpfad ist unverifiziert und das Volumen kollidiert mit NFR-7

**Ort:** PRD §4.4 FR-21, §6 NFR-3/NFR-7, Addendum "Datenpfade" (Heatmaps).

**Datenlage laut Katalog:**
- Der Primärpfad (Sofascore `player/{id}/.../heatmap/overall`) ist im Katalog nur **doku/Community-verifiziert, nicht live geprobt** (Katalog §3, Season-Heatmap-Endpoint). Er ist weder Teil von soccerdata noch von ScraperFC, nur Raw-API oder LanusStats. Die uniqueTournament-ID der 2. Bundesliga (44) ist ebenfalls nicht live verifiziert.
- Die PRD-Konsequenz "greift ein zweiter Bezugsweg (eigene Dichte-Berechnung aus Roh-Eventdaten), **bevor eine Lücke entsteht**" suggeriert Redundanz. Roh-Eventdaten heißt WhoScored: laut Katalog der fragilste Scraper (Incapsula, Erstrequest 117 s, danach ~13,6 s pro Spiel, 60-90 min pro Liga-Saison, PyPI-Release defekt, nur git-Install funktionsfähig). reep-Coverage für WhoScored: 0,56 Prozent, der Spieler-Join läuft also fast komplett über Fuzzy-Matching. Unterhalb der 3. Liga existiert WhoScored gar nicht. Der "Fallback" ist fragiler und teurer als der Primärpfad.
- Volumen: Saison-Heatmap = 1 Request pro Spieler, eine Big-5-Saison hat ~3000 Spieler (Addendum Betriebs-Realität). NFR-7 verlangt gleichzeitig "ToS-Graubereichs-Quellen nur mit minimalem Volumen". Ein flächendeckendes Heatmap-Feature über alle Profile ist kein minimales Volumen. Dieser Widerspruch steht unadressiert in der PRD.

**Fix:** FR-21 ehrlich formulieren: (a) Saison-Heatmap-Endpoint in der Daten-Inventur (FR-44) als Erstes live verproben, (b) den WhoScored-Weg nicht als automatischen Fallback "bevor eine Lücke entsteht" versprechen, sondern als manuell aktivierbaren Tiefen-Pfad für ausgewählte Fokus-Spieler, (c) die Lücken-Kennzeichnung ("für diese Liga nicht verfügbar") als Normalfall unterhalb der Big-5 einstufen, (d) in NFR-2 ein Request-Budget je Graubereichs-Quelle festschreiben, damit NFR-7 und FR-21 nicht kollidieren.

### B2 [HIGH] Deutsche Ligen: transfermarkt-datasets enthält keine 2. Bundesliga und keine 3. Liga, das Addendum nennt es trotzdem als Marktwert/Bio/Transfers-Pfad

**Ort:** Addendum "Datenpfade" (Marktwert/Bio/Transfers), PRD UJ-2/UJ-3, FR-17, FR-18, FR-19, FR-22, §10 Offene Frage 1.

**Datenlage laut Katalog:**
- Katalog §10, Erweiterbarkeit: "Deutsche 2. Liga oder 3. Liga sind NICHT enthalten." Der Dataset-Umfang ist per config.yml-Allowlist fixiert (nur 1. Ligen plus Pokale/Europapokal), Erweiterung nur per Fork plus eigener Scrapy-Pipeline.
- UJ-2, die zentrale Scouting-Journey, spielt in der 2. Bundesliga und filtert auf Marktwert unter 500k und Vertragsende. Genau diese Felder (Marktwert-Historie, Vertragsende, Transferhistorie, Bio) kommen für 2. BL/3. Liga **nicht** aus dem CC0-Dump, sondern nur über die self-hosted transfermarkt-api (L2/L3 via `competitions/{id}/clubs` → `clubs/{id}/players` → `players/{id}/profile|market_value|transfers`), also ein eigener Scrape-Job je Kader und Saison statt eines CSV-Loads. Die gehostete Instanz ist mit 2 Requests pro 3 Sekunden nur zum Testen gedacht.
- Für Regionalliga-Spieler (UJ-2-Edge-Case "Viertliga-Spieler") wird auch dieser Pfad dünn, und reep ist unterhalb der Big-5 so dünn, dass das ID-Mapping dort Fuzzy-dominiert ist (SM-3 gilt korrekt nur für Big-5, aber der FR-46-Aufwand für deutsche Ligen ist nirgends benannt).

**Fix:** Addendum-Datenpfad korrigieren: transfermarkt-datasets = Big-5 plus 1. Ligen, deutsche Ligen unterhalb = eigener Beschaffungspfad über self-hosted transfermarkt-api mit eigenem Volumen- und Zeitbudget. Offene Frage 1 (§10) um genau diese Kostendimension ergänzen, damit die Inventur-Entscheidung sie einpreist.

### B3 [HIGH] FR-34: "Leihen korrekt getrennt behandelt" ist als testbare Pflicht formuliert, aber keine Quelle liefert ein Leihe-Flag

**Ort:** PRD §4.7 FR-34 (Konsequenz 3), im Kontrast zu FR-22 ("soweit ableitbar", korrekt gehedgt).

**Datenlage laut Katalog:**
- `transfers.csv` (Spaltenliste live verifiziert): player_id, transfer_date, transfer_season, from/to_club, transfer_fee, market_value, player_name. **Kein Leihe-Flag.** Die NULL-vs-0-Semantik (unbekannt vs. ablösefrei) ist korrekt in der PRD, trennt aber Leihen nicht.
- transfermarkt-api `GET /players/{id}/transfers`: id, clubFrom/To, date, upcoming, season, marketValue, fee. Ebenfalls kein Leihe-Flag. Recherche §3: "Kein Leihe/Kauf-Flag."
- Einziger indirekter Hinweis: `clubs/{id}/players` liefert `joined`-Beitritts-Details ("z.B. Leihe") auf Kader-Ebene, nicht auf Transfer-Ebene.

**Fix:** FR-34 umformulieren: Leihe-Erkennung ist eine dokumentierte **Heuristik** (Hin- und Rücktransfer-Muster im selben Zeitfenster, fee-Muster, `joined`-Signal), deren Präzision stichprobenhaft gemessen und im Modell-Report ausgewiesen wird. Alternativ Leihen als bekannte Label-Unschärfe mit Sensitivitätsanalyse behandeln. "Korrekt getrennt" ist mit dieser Datenlage nicht testbar erfüllbar.

### B4 [MEDIUM] xG und Quoten unterhalb der Big-5: FR-14 verspricht xG-Trends als festen Begründungsbestandteil, FR-15/SM-2 einen Quoten-Benchmark, beides existiert für die deutschen Unterligen nicht oder nur wackelig

**Ort:** PRD FR-14, FR-15, SM-2, UJ-4, FR-21 (Shotmap).

**Datenlage laut Katalog:**
- Understat hat exakt 6 Ligen (Big-5 plus RFPL), unterhalb der Big-5 existieren dort schlicht keine Daten. FBref-xG ist seit 2026-01-20 tot. Sofascore-xG erst ab ~2019-2021 und je Spiel per hasXg-Flag, für 2. BL/3. Liga nicht verifiziert. Für ein 2.-BL- oder 3.-Liga-Spiel gibt es damit keinen belastbaren xG-Pfad, weder für die Vorhersage-Begründung (FR-14 nennt "xG-Trends" ohne Einschränkung) noch für die Shotmap (FR-21).
- football-data.co.uk deckt für Deutschland D1 und D2 ab (seit 1993/94). Für die 3. Liga gibt es **keine Quoten**, der Quoten-Benchmark (FR-15, SM-2) ist dort nicht durchführbar.

**Fix:** FR-14: "xG-Trends wo verfügbar, sonst Schuss- und Form-Proxies" (analog zur sauberen Formulierung in FR-7). FR-15/SM-2: Quoten-Benchmark explizit auf Ligen mit Quoten-Coverage begrenzen (Big-5 plus 2. BL), 3. Liga nur gegen naive Baselines.

### B5 [MEDIUM] FR-24/FR-25 Rollen-Clustering: die Feature-Basis für Unterrollen hängt nach dem FBref-Advanced-Verlust am fragilen Sofascore-Leaderboard, die PRD benennt diese Abhängigkeit nicht

**Ort:** PRD §4.5 FR-24/FR-25, Glossar "Rolle" ("Abräumer vs. tiefer Spielmacher"), Addendum Modell-Ansätze.

**Datenlage laut Katalog:**
- FBref liefert nur noch: standard, keeper, shooting, playing_time, misc (Saison) bzw. summary/keepers (Match). Passing-, Progression-, Possession- und Duell-Detail sind komplett weg. Im summary/misc überleben Tacklings, Interceptions, Fouls, Flanken, aber keine Passvolumina oder Progression. Einen "tiefen Spielmacher" von einem "Abräumer" zu trennen braucht genau die fehlenden Pass-/Progressionsmetriken.
- Die einzige flächige Ersatzquelle ist das Sofascore-Liga-Leaderboard (110 Stat-Keys, paginiert), also wieder ToS-Graubereich plus TLS-Fragilität, ergänzt um Understat xGChain/xGBuildup (nur Big-5) und SoFIFA-EA-Scores (Videospiel-Proxy). Die Recherche stuft Similar-Player deshalb gelb mit 8-12 PT, dem höchsten Einzelaufwand neben dem Transfermodell.
- Die FR-24-Konsequenzen behandeln nur die Minuten-Schwelle als Hürde, nicht die Feature-Verfügbarkeit je Liga. Unterhalb der Big-5 (kein Understat, Sofascore-Detailtiefe unklar) ist unklar, ob überhaupt genug Trennschärfe für mehr als 2 grobe Rollen existiert.

**Fix:** In FR-24 die Feature-Basis je Positionsgruppe und Liga als explizites Inventur-Gate (FR-44) verankern: die Rollen-Granularität (Anzahl und Schnitt der Rollen) ist ein Ergebnis der Coverage, kein Versprechen. Degradationspfad benennen: unterhalb der Big-5 ggf. nur Positionsgruppe plus gröbere Rollen.

### B6 [MEDIUM] Frische-Realität der Fundament-Quellen fehlt: transfermarkt-Pipeline seit Ende Juni rot, reep seit April eingefroren

**Ort:** PRD FR-45, FR-46, FR-47, §6 NFRs.

**Datenlage laut Katalog:**
- Die dcaribou-Pipeline ist seit 2026-06-26/30 teilweise rot, letzter erfolgreicher build+sync 2026-06-28. Der FR-47-Refresh kann Spieltage und News aktualisieren, aber der Kern-Datenstamm (Marktwerte, Kader, Transfers) veraltet, solange die Pipeline rot ist. Die Live-Alternative erfordert Self-Hosting der transfermarkt-api.
- reep: Refresh-Zyklus steht still, Datenstand 2026-04-20 (rund 11 Wochen alt). Sommer-Transferfenster 2026 und Neuzugänge fehlen in reep und landen komplett im Fuzzy-Pfad, was die FR-46-Prüf-Queue und die SM-3-Rechnung belastet.

**Fix:** In FR-45/FR-47 die Erwartung festhalten: Marktwert-/Kader-Frische hängt an transfermarkt-api-Self-Hosting, Mapping-Frische ab Snapshot-Datum an Fuzzy plus Prüf-Queue. Kein neues Feature nötig, nur ehrliches Erwartungsmanagement im Daten-Bereich (§5.1 Punkt 7).

### B7 [LOW] FR-9 voraussichtliche Aufstellungen: Ground Truth und Prognose-Rohsignal sind dünner als die FR suggeriert

- `game_lineups` (Ground Truth laut Addendum) gehört zu transfermarkt-datasets: keine 2. BL/3. Liga (siehe B2), und ausgerechnet `acquire-game-lineups` ist einer der seit 2026-06-30 defekten Pipeline-Jobs.
- Sofascore predicted lineups (`confirmed=false`) sind flüchtig: nach Anpfiff überschrieben, nicht archivierbar. Die in FR-9 geforderte "historische Trefferquote je Team" ist nur für das **eigene** Modell per Backtest auf realen Aufstellungen berechenbar, nie für die Quell-Prognose. Der Lineups-Endpoint ist zudem nur code-verifiziert, nicht live geprobt.
- Fix: Ground Truth für deutsche Ligen auf FBref/ESPN/Sofascore-Lineups stützen, FR-9-Konsequenz präzisieren, dass die Trefferquote aus dem eigenen Backtest stammt.

### B8 [LOW] FR-17/FR-18: Vertragsende zu 65,6 Prozent gefüllt, "Nationalitäten" im Plural hat im Dataset kein Feld

- `contract_expiration_date` ist live gemessen nur 65,6 Prozent gefüllt: ein Vertragsende-Filter (FR-17) schließt still ein Drittel der Spieler aus. In der Ergebnisliste als "unbekannt" mitführen statt herausfiltern.
- `players.country_of_citizenship` ist ein Einzelfeld (erste Staatsangehörigkeit). Das Plural-Versprechen "Nationalitäten" (Glossar, FR-18) ist nur über die transfermarkt-api (`citizenship`-Array, per Spieler) einlösbar, also nur für gescrapte Kader.

### B9 [LOW] Wetter für anstehende Spiele ist ein unverprobter Pfad

- Der Katalog dokumentiert Open-Meteo Archive (bis heute minus ~5 Tage) und die Forecast-API nur in der past_days-Nutzung. FR-16 (Wetter in der Vorhersage-Tabelle) und das Vorhersage-Panel brauchen die Forecast-API vorwärts. Dieselbe API kann das, im Katalog ist es aber nicht verprobt. In der Inventur kurz mitprüfen, Risiko gering (Open-Meteo ist die stabilste Quelle im Katalog).

---

## 2. Ungenutzte Datenchancen

1. **Verletzungs- und Sperren-Signale für FR-9 liegen fertig in drei Quellen**, das Addendum nennt nur "News-Verletzungssignale" (die schwächste Variante): transfermarkt-api `GET /players/{id}/injuries` (strukturierte Historie), Sofascore `lineups.missingPlayers[]` (type missing/doubtful, reason 1=Verletzung, 3=Sperre), WhoScored `read_missing_players` (Preview-Seite, injured/suspended). Das würde die FR-9-Prognose deutlich robuster machen als News-NLP.
2. **transfermarkt `game_events` und `game_lineups` als stabile CC0-Quelle für FR-6 (Timeline) und FR-9 (reale Aufstellungen) der Big-5**: das Addendum hängt das Spieldetail komplett an Sofascore/ESPN/FBref. Der CC0-Dump liefert Tore, Karten, Wechsel und Aufstellungen ohne jedes Scraping-Risiko und entlastet die Graubereichs-Budgets (siehe B1).
3. **Understat-Roh-Feed `dates.forecast`** (Sieg/Remis/Niederlage-Wahrscheinlichkeiten je Spiel, im Cache-JSON vorhanden, von soccerdata nur nicht exponiert): dritter Vergleichspunkt im FR-15-Report neben Baselines und Quoten, praktisch gratis.
4. **reep `key_kicker` (20,1 Prozent Personen-Coverage)** für die FR-39-Gazetteer-Zuordnung: kicker-RSS-Items tragen Spieler-Entity-Tags, die sich direkt gegen reep statt nur gegen Namens-Matching auflösen lassen.
5. **Sofascore Coverage-Flags (`hasXg`, `hasEventPlayerStatistics`, `hasEventPlayerHeatMap`) als billiger Inventur-Baustein für FR-44**: ein Request pro Spiel beantwortet die Coverage-Frage je Liga systematisch, bevor teure Detail-Scrapes laufen. Das Addendum erwähnt die Flags, die PRD-Inventur (FR-44) verankert sie nicht.

---

## 3. Was sauber passt (Stichprobe der bestätigten Pfade)

- Snapshot-first-Betrieb (FR-45/FR-47) deckt sich exakt mit der Cache-Doktrin des Katalogs, inklusive inkrementellem Refresh.
- Kein FBref-Advanced-Dump, kein eigenes xG, News nur RSS ohne GDELT: alle drei Entscheidungen entsprechen der verifizierten Datenlage.
- Momentum (FR-8): Sofascore `event/{id}/graph` ist live verifiziert, die eigene Berechnung als Primärweg mit Quell-Fallback ist datenseitig gedeckt.
- Perioden-Filter (FR-7): Sofascore statistics liefert ALL/1ST/2ND, live geprobt.
- H2H/Form (FR-11): football-data.co.uk ab 1993/94 inkl. 2. BL, plus FBref-Spielpläne. Solide.
- Rating-Validierung (FR-30): Sofascore-Ratings dreifach verfügbar (Match, Saison, Leaderboard), WhoScored als zweiter Anker, FotMob korrekt nicht genannt.
- ClubElo für Forecast-Features: GER_2 als Level vorhanden, Fuzzy-Join korrekt als solcher behandelt (Addendum).
- NULL-vs-0-Semantik der Ablöse (FR-22/FR-34/FR-48) korrekt aus dem Katalog übernommen.
- Sprachen als gekennzeichnete Heuristik (FR-18), Understat-Shotmap-Bug (Head/Penalty) im Addendum benannt.
