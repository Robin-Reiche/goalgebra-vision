# Datenquellen-Recherche: Fussball-Scouting-Projekt

Stand der Recherche: Juli 2026. Kontext: lokales, nicht-kommerzielles WBS-Abschlussprojekt, 4 Wochen, Solo. Alle Aussagen sind gegen die Verifikations-Verdicts abgeglichen. Widerlegte Annahmen stehen in Abschnitt 5 und fliessen korrigiert in die Matrix ein.

## 1. Kernaussagen

- FBref-Advanced-Stats sind seit dem 20.01.2026 dauerhaft weg. Stats Perform (Opta) hat den Vertrag gekündigt und die sofortige Löschung verlangt, entfernt sind xG, xA, npxG, progressive Pässe, SCA/GCA, das komplette Passing-, Defense-, Possession-Detail und die Scouting-Perzentile. Damit fällt die ursprünglich geplante Kernquelle für Similar-Player, Radar und ein rich-stats-Rating weg. Geblieben sind nur Basis-Boxscore-Daten.
- transfermarkt-datasets (CC0, 12 relationale Tabellen) ist der ergiebigste und risikoärmste Baustein und bedient Marktwert, Attribute, Transfers und Einsatzminuten direkt. Wichtig: die Live-Pipeline ist seit Ende Juni 2026 teilweise defekt, letzter erfolgreicher build+sync war 2026-06-28T16:23Z. Snapshot früh herunterladen und einfrieren.
- Das quellenübergreifende Spieler-ID-Mapping ist das grösste technische Einzelrisiko. Es gibt keinen universellen Schlüssel. reep (CC0) plus Fuzzy-Matching ist der Weg, früh im Projekt starten, weil alle nachgelagerten Features auf korrekten Identitäten aufsetzen.
- Heatmaps sind machbar, aber jede Quelle hat einen Haken. Sofascore breit und fertig aber hinter Cloudflare, WhoScored liefert Rohkoordinaten aber ist langsam und anti-bot-fragil, das PyPI-Release 1.9.0 bleibt defekt, im Projekt-venv liegt aber ein git-Install mit dem Fix aus PR #944 und lief am 2026-07-10 fehlerfrei, StatsBomb ist Gold aber ohne aktuelle Top-5-Saison, Understat nur Schuss-Maps.
- Ein Rating aus öffentlichen Metriken ist besser als ursprünglich angenommen. Öffentliche Pro-Spiel-Metriken erklären rund 61 bis 67 Prozent der Varianz professioneller Ratings, nicht nur ein Viertel. Der Haken: ohne FBref-Advanced fehlt jetzt genau die Feature-Basis, die diese Güte trägt.
- Next-Match-Forecast und Transfererfolg sind als Liga-Level-Erwartung mit breiten Intervallen lernbar, nicht als Punktprognose. Einsatzminuten sind der stärkste Prädiktor und öffentlich kaum verfügbar, das ist der grösste systematische Fehlerhebel.
- FBref sitzt hinter Cloudflare, erzwingt maximal 10 Requests pro Minute mit Tagessperre und ist seit soccerdata 1.9.0 browserpflichtig. Die Selenium-Scraper (FBref, SoFIFA, WhoScored) brauchen eine Chrome-Binary in WSL. Kernquellen einmalig vor-scrapen und lokal cachen, nie auf Live-Abruf im Betrieb bauen.
- News-NLP trägt nur als klar gelabeltes experimentelles Nice-to-have. Das Retrieval ist einfach, solange es nicht auf GDELT baut (Live-Probe 2026-07-10 durchgehend HTTP 429), ein evaluierter, rating-tragender Skandal-Score ist faktisch ein eigenes NLP-Projekt und darf nicht in Rating oder Transferbewertung einfliessen.

## 2. Feature-Daten-Matrix

| Feature | Datenquelle(n) | Granularität/Abdeckung | Machbarkeit | Aufwand (PT) | Anmerkung |
|---|---|---|---|---|---|
| 1 Leistungsdaten | transfermarkt appearances, FBref Basis, Understat xG | Boxscore je Spiel breit, xG nur Big-5 plus RPL ab 2014/15 | gelb | 5 bis 8 | FBref-Advanced tot seit 20.01.2026, nur noch Tore, Assists, Minuten, Karten, Schüsse. Tiefe Metriken nur über Understat plus Boxscore. |
| 2 Similar-Player (Unterrollen) | FBref (Basis), Understat, optional StatsBomb | Rollen-Cluster brauchen viele per-90-Features, jetzt stark reduziert | gelb | 8 bis 12 | Stack (per-90, PCA, kNN/Cosine, k-means) ist Prior Art und lauffähig, aber der Feature-Reichtum fehlt ohne Advanced. Räumliche Unterrollen (inverser AV) nur mit Eventdaten, nicht mit FBref. |
| 3 Heatmaps | Sofascore, WhoScored, StatsBomb, Understat | Sofascore alle aktuellen Ligen, StatsBomb keine aktuelle Top-5, Understat nur Schüsse | gelb | 4 bis 8 | Empfohlen: StatsBomb plus Understat als stabile Basis, Sofascore-Saison-Heatmap als flächendeckendes Headline-Feature. Achtung Implementierungspfad: ScraperFC deckt nur die Match-Heatmap ab, der Saison-Endpoint heatmap/overall ist NICHT Teil von ScraperFC und laeuft nur ueber den rohen Sofascore-API-Endpoint oder LanusStats, entsprechend hoeher liegen Aufwand und Cloudflare-Fragilitaet des Kern-Visuals. WhoScored optional, im PyPI-Release defekt (#940), im Projekt-venv als git-Install mit Fix funktionsfähig. |
| 4 Radar-Charts | mplsoccer (PyPizza), FBref-Perzentile | Perzentil gegen Positionspool | gelb | 1 bis 2 | Bibliothek deckt Radar und Vergleichs-Pizza fertig ab. Aber Perzentile basieren auf Advanced-Metriken, die bei FBref weg sind. Nur mit Understat/Boxscore-Ersatzmetriken. |
| 5 Marktwert und Sprachen | transfermarkt players, valuations, transfers | volle Marktwerthistorie, 31 bis 32 erste Ligen | gruen (Marktwert), gelb (Sprachen) | 1 bis 2 | Marktwert direkt bedienbar (gruen). Sprachen sind nicht direkt gedeckt: transfermarkt fuehrt nur ein einziges Citizenship-Feld, keine Doppelstaatsbuergerschaft, die Sprachen muessen heuristisch ueber Karrierestationen (transfers zu Laendern) hergeleitet werden. Dafuer gibt es keine direkte Quelle, also gelb mit realer Unschaerfe. SoFIFA-Marktwert ist ein FIFA-Spielwert, nicht Transfermarkt. |
| 6 Eigenes Rating | FBref-Matchlogs (Basis), transfermarkt appearances | Boxscore je Spiel, xG-Layer nur Understat-Ligen | gelb | 2 bis 3 | Positions-/rollenspezifischer z-Score-Komposit je 90 Minuten. Ohne FBref-Advanced dünnere Feature-Basis. VAEP/xT ausgeschlossen (brauchen Eventdaten). Validierung per Spearman gegen mehrere Profi-Ratings, aber FotMob faellt als Anker weg (in soccerdata 1.9.0 auf FotMobs Wunsch entfernt), verfuegbar bleiben Sofascore plus WhoScored. |
| 7 Next-Match-Forecast | FBref-Matchlogs, ClubElo | rollierende Form plus Gegnerstärke, ClubElo nur Europa | gelb | 3 bis 5 | Vorlage OpenFPL (positions-spezifische Gradient-Boosting-Ensembles). Als Verteilung mit Intervallen ausgeben, gegen naive Baselines benchmarken. Einsatzminuten sind der grösste ungedeckte Prädiktor. |
| 8 Transferbewertung | transfermarkt valuations, transfers | Marktwert-Zeitreihe, Ablöse in EUR ab ca. 2012/13 | gelb | 2 bis 3 | Marktwert ist crowd-sourced, endogen und altersdominiert. Nur als sekundäres Signal, innerhalb Positions- und Altersgruppen vergleichen. |
| 9 Transfererfolgs-Modell | transfermarkt (transfers, appearances, valuations), ClubElo | Vorher/Nachher-Gerüst, Einsatzminuten-Anteil als robustestes Ziel | gelb | 8 bis 14 | Kein Leihe/Kauf-Flag, aber transfer_fee unterscheidet NULL (unbekannt) von 0 (ablösefrei), NULL darf beim Labeln nicht als Freitransfer gezählt werden. Selektionsbias, temporaler Split Pflicht. ClubElo-Join ist Fuzzy-Matching. Integrationslastig. |
| 10 News-NLP Skandal-Faktor | Google News RSS, GDELT DOC 2.0, kicker/Sportschau RSS | Deutsch nativ, RSS nur aktuell, GDELT nur 3 Monate, prominenz-abhängig | gelb | 3 bis 5 | Nur als experimentelles Nice-to-have, nicht rating-tragend. Sentiment misst Tonalität, nicht Ereignistyp. Gazetteer-Match gegen den Transfermarkt-Kader statt reiner NER. |

### Aufwand gesamt und Machbarkeit

Die Aufwandsuntergrenzen der zehn Matrix-Features summieren sich auf rund 37 PT, plus 5 bis 7 PT fuer das ID-Mapping aus Abschnitt 4, also rund 42 bis 49 PT. Dem stehen realistisch etwa 20 PT Solo-Kapazitaet in 4 Wochen gegenueber. Der volle Feature-Satz ist damit solo in 4 Wochen nicht baubar. Die Matrix ist ein Menue, aus dem hart gestrichen werden muss, keine gemeinsam machbare To-do-Liste. Schon Feature 2 (8 bis 12 PT) und Feature 9 (8 bis 14 PT) fressen zusammen das ganze Budget. Konsequenz: auf wenige tragende Features fokussieren, den Rest bewusst als Ausbaustufe kennzeichnen oder streichen. Das ID-Mapping (Abschnitt 4) ist dabei Pflichtsockel, weil alle datengetriebenen Features darauf aufsetzen.

Hinweis zur Feature-Zählung: In den Rohdaten überschneiden sich Feature 8 (Transferbewertung) und Feature 9 (Transfererfolgs-Modell) teilweise. Falls das Projekt beide als ein Feature führt, reduziert sich die Liste entsprechend. Diese Zuordnung ist eine Rekonstruktion aus dem Projektkontext, keine belegte Nummerierung.

## 3. Die Datenquellen im Detail

### transfermarkt-datasets (dcaribou)
Liefert 12 relationale Tabellen (players, transfers, player_valuations, appearances, games, clubs, game_events, game_lineups, club_games, competitions, countries, national_teams). Alle gebrauchten Attribute sind da: date_of_birth, foot, height_in_cm, country_of_citizenship, position und sub_position (echte Unterrollen), volle Marktwerthistorie, Ablöse numerisch in EUR. Grössenordnung live gemessen (Kaggle Version 671): games 88.943, players 48.380, appearances 1.889.406, player_valuations 656.301, transfers 175.043. Die README-Zahlen sind veraltet und liegen durchweg darunter, bei transfers um die Hälfte. Achtung: transfers enthält Leihen und bereits vereinbarte Zukunfts-Transfers bis 2030-06-30, für historische Analysen transfer_date <= heute filtern. appearances trägt nur Boxscore (Minuten, Tore, Vorlagen, Karten), keine tiefen Metriken. Keine Positionskoordinaten, Heatmaps sind daraus nicht ableitbar.

Zugriff: fertige CSV und DuckDB über Kaggle (davidcariboo/player-scores) und data.world, kein Eigen-Scraping nötig. Lizenz CC0-1.0, keine Rate Limits, keine Attribution.

Limits und Zustand: Die wöchentliche Pipeline ist teilweise defekt (GitHub-Actions-API live geprüft 2026-07-10), acquire-transfermarkt-scraper schlägt seit 2026-06-30 fehl (Jobs acquire-clubs und acquire-game-lineups), acquire-national-teams bereits seit 2026-06-26. Letzter erfolgreicher build+sync war 2026-06-28T16:23Z, die Daten sind per 2026-07-10 zwölf Tage alt und veralten weiter. Als Live-Alternative funktioniert transfermarkt-api.fly.dev (Probe ok, updatedAt 2026-07-10). Kein Leihe/Kauf-Flag. Der historische 2024/25-Datenverlust (Issue #349) ist behoben, zeigt aber, dass Minutensummen je Saison vor dem Labeln validiert werden sollten.

### FBref (via soccerdata oder worldfootballR)
War das inhaltliche Herzstück für Spielerstatistik. Seit 20.01.2026 sind alle Opta-Advanced-Metriken entfernt (Vertragskündigung durch Stats Perform, sofortige Löschung inklusive Historie). Bis Juli 2026 kein neuer Datenpartner, ein Comeback käme laut Sports Reference nur in dramatisch kleinerem Umfang. Geblieben sind Basis-Boxscore-Daten für 100+ Wettbewerbe mit tiefer Historie.

Zugriff: soccerdata 1.9.0 (browserpflichtig seit 1.9.0, Selenium plus undetected Chrome), Default-Rate-Limit 7 Sekunden pro Request. worldfootballR (R) als Alternative. Direkte HTTP-Requests liefern 403 (Cloudflare).

Limits und Zustand: Hartes offizielles Limit von maximal 10 Requests pro Minute, bei Verstoss Session bis zu einen Tag gesperrt. Single-threaded, keine Parallelisierung. Ein Voll-Scrape 5 Ligen mal 5 Saisons dauert auf Match-Ebene rund 17 bis 35 Stunden. soccerdata exponiert für FBref ohnehin nur eine Teilmenge (Saison: standard, keeper, shooting, playing_time, misc, Match: summary, keepers).

Liga-Abdeckung als Scope-Treiber: Out-of-the-box sind in soccerdata nur die Big-5 plus drei Turniere (World Cup, Euro, Women's World Cup) im mitgelieferten LEAGUE_DICT konfiguriert. Jede Liga unterhalb der Big-5 erzwingt fuer FBref und WhoScored eine manuell gepflegte, quellen-spezifische league_dict.json mit recherchierten Liga-Codes. Fuer Understat fuehrt keine league_dict weiter: understat.com hat genau 6 Ligen (Big-5 plus RFPL), unterhalb der Big-5 existieren dort schlicht keine Daten. Fuer Sofascore loest soccerdata nur die 20 Turniere des EN-Region-Configs auf, 2. Bundesliga und 3. Liga sind darueber NICHT erreichbar (Issues #820, #679), untere Ligen gehen nur ueber die Raw-API per uniqueTournament-ID. Der Zusatzaufwand unterhalb der Big-5 ist also je Quelle strukturell verschieden, nicht einheitlich league_dict-Pflege.

### Understat (via soccerdata)
Liefert Schuss-Level-xG mit x/y-Koordinaten (X, Y normalisiert 0 bis 1) plus xG, xA, npxG, xGChain, xGBuildup. Abdeckung EPL, La Liga, Bundesliga, Serie A, Ligue 1 plus RFPL, Saisons ab 2014/15 bis laufend. Nur Schüsse tragen Koordinaten, also Shot-Maps statt Bewegungs-Heatmaps, keine Pässe, Zweikämpfe oder Positionsdichte.

Zugriff: seit 1.9.0 JSON-API, requests-basiert, kein Browser. Lokal auf Heim-IP meist stabil, auf Datacenter-/Cloud-IPs blockieranfällig (Issue #905). Der beste freie xG-Ersatz nach dem FBref-Wegfall.

### ClubElo (via soccerdata)
Freie CSV-HTTP-API (api.clubelo.com), kein Key, keine künstliche Drossel. Liefert Vereins-Elo mit Rank, Country, Level, Elo, From, To je Klub und Tag. Live verifiziert: read_by_date lief sauber durch, frische Probe zum Stichtag 2026-07-09 mit shape (592, 7). Die Zeilenzahl ist stichtagsabhängig und schwankt, als fixe Zahl nicht belastbar. Fallstrick: read_by_date für den heutigen Tag wird dauerhaft gecacht, ein zweiter Abruf am selben Tag liefert die alte Datei (no_cache=True nötig). Nutzbar für Team-Stärke-Features und Gegnerstärke im Forecast. Limit: nur europäische Klubs, kein gemeinsamer Schlüssel zu Transfermarkt-Klub-IDs, der Join ist Fuzzy-Name-Matching.

### Sofascore (für Heatmaps)
Liefert über einen offenen JSON-Endpoint fertige, vorab aggregierte Heatmaps pro Spieler bis auf Saisonebene (heatmap/overall), praktisch alle aktuellen Ligen. Wichtig: der soccerdata-Sofascore-Reader kann keine Heatmaps (nur read_leagues, read_seasons, read_league_table, read_schedule). Die Match-Heatmap deckt ScraperFC (scrape_heatmaps) ab, der Saison-Endpoint heatmap/overall ist aber NICHT Teil von ScraperFC und laeuft nur ueber LanusStats oder direkt am rohen Sofascore-API-Endpoint. Genau dieser Saison-Endpoint traegt das empfohlene flaechendeckende Headline-Visual, was Aufwand und Cloudflare-Fragilitaet des Kern-Features erhoeht. Limit: hinter Cloudflare, ein blosser User-Agent reicht nicht, TLS-Fingerprint-Spoofing genuegt aber Stand 2026-07-10: sd.Sofascore (soccerdata 1.9.0 mit eingebautem tls_requests) lief live fuer alle 4 Reader, die Raw-API lieferte mit curl_cffi impersonate='chrome' HTTP 200 ohne Challenge, Residential-Proxies sind aktuell nicht noetig. Warnsignal fuer die Fragilitaet: ScraperFC selbst ist bereits auf einen echten Browser (botasaurus) umgestiegen, die Durchlaessigkeit kann sich jederzeit aendern. Kein garantierter Dauerbetrieb, Single Point of Failure wenn Heatmap das Headline-Feature ist.

### WhoScored (via soccerdata)
Liefert echte Koordinaten pro Aktion, im events-Format heissen sie x/y, start_x/start_y/end_x/end_y gibt es nur im SPADL-Format. Die einzige Quelle für selbst gebaute Bewegungs-Heatmaps aus Rohkontakten. Limit: Selenium, 5 bis 10 Sekunden pro Request, ein Match pro Aufruf, Incapsula/IP-Block-gefährdet. read_schedule (und damit read_events) ist im PyPI-Release 1.9.0 defekt (JSONDecodeError, Issue #940), auf PyPI gibt es weiterhin kein neues Release (latest 1.9.0 vom 12.04.2026). Im Projekt-venv ist soccerdata 1.9.0 aber als git-Install (Commit b9143f3) installiert, der den Fix aus PR #944 enthält: read_schedule lief am 2026-07-10 live fehlerfrei, kein Incapsula-Block, für dieses Projekt ist WhoScored damit funktionsfähig. Neuer Haken: output_fmt spadl und atomic-spadl crasht im Projekt-venv, weil socceraction 1.5.3 pandera<0.18 pinnt (inkompatibel mit numpy>=2). Der fragilste Scraper.

### StatsBomb Open Data (via statsbombpy)
Höchste Qualität: volle Event-Daten mit x/y, xG, Freeze Frames und teils 360-Daten, JSON ohne Key, ausdrückliche Free-for-research-Lizenz. Limit: fixer historischer Teil-Datensatz ohne laufende Top-5-Saison, insgesamt 80 Wettbewerb/Saison-Kombinationen. Die scheinbar aktuellen Herren-Liga-Einträge sind keine Voll-Ligen: Bundesliga 2023/24 enthält nur Bayer Leverkusen (34 Spiele, Meistersaison), Ligue 1 2022/23 nur 32 Spiele (2021/22 nur 26), MLS 2023 nur 6 Spiele (Messi-Debüt bei Inter Miami), La Liga 2004/05 bis 2020/21 nur den FC Barcelona (Messi Data Biography). Komplette Herren-Liga-Saisons gibt es ausschliesslich 2015/16 (PL, La Liga und Serie A je 380 Spiele, Ligue 1 377, Bundesliga auch da nur Leverkusen). Turniere: WM 2022, Euro 2024, Copa America 2024, neu dazu UEFA Women's Euro 2025 (31 Spiele, mit 360). Gut für Methodik und historische Stars, nicht für flächendeckend aktuelle Ligen.

### reep (withqwerty/reep) für ID-Mapping
Live gemessen 444.707 Personen (401.061 Spieler, 43.646 Coaches) mit dedizierten Spalten key_fbref, key_transfermarkt, key_understat, key_sofascore, key_whoscored plus date_of_birth und Nationalität, stabile reep_id als Brücke. Die README-Zahlen (488K Personen, 336 competitions, 3.8K seasons) sind veraltet und durchweg zu hoch, meta.json ist die verlässliche Referenz. CC0. Neuestes Release ist v2.5.0 (20.04.2026, api_version 2.5.0, data_version 2026.17), ein v2.7.0 existiert nicht. Die Releases v2.0.0 bis v2.5.0 haben keine Assets, einziger CSV-Bezugsweg ist der main-Branch via raw.githubusercontent.com. Der Refresh-Zyklus steht still: der Weekly-Refresh 2026.18 (03.05.2026) wurde am 04.05.2026 revertet, seither kein Daten-Commit auf main. Datenstand ist 2026-04-20, per 2026-07-10 also rund 11 Wochen alt. Die Snapshot-Strategie bleibt richtig, Aktualität ist aber nicht einzuplanen. Limit: Wikidata-abhängig, Coverage je Quelle extrem ungleich (key_transfermarkt 46,7 Prozent, key_fbref 26,2 Prozent, key_sofascore 18,9 Prozent, key_understat 0,54 Prozent, key_whoscored 0,56 Prozent), stark bei Top-5, dünn bei unteren Ligen. Effektiv Single-Maintainer. CSV-Snapshot lokal einfrieren, nicht live auf die RapidAPI bauen.

### worldfootballR-Mapping (JaseZiv, archiviert)
Klassisches FBref-zu-Transfermarkt-Mapping, Big-5 seit 2017/18, dokumentiert rund 6.100 Spieler (nicht direkt verifizierbar, Repo archiviert). CSV bleibt als statischer Snapshot nutzbar, bekommt aber keine neuen Spieler oder Saisons mehr (Repo seit 18.09.2025 read-only archiviert).

### News und NLP
Google News RSS ist ein kostenloser Kanal mit echter Suche pro Spielername (kein Key, aber inoffiziell, nur Teaser, drosselbar). GDELT DOC 2.0 bietet Volltext-Suche mit Sprachfilter Deutsch über ein rollierendes 3-Monats-Fenster (kein Key, dokumentierte Drossel von maximal 1 Request pro 5 Sekunden). Praktisch gravierender: in der Live-Probe am 2026-07-10 antwortete GDELT durchgehend mit HTTP 429, trotz Backoff bis 120 Sekunden, und war als einzige der Zusatzquellen nicht live verifizierbar. GDELT als unzuverlässig einplanen: Backoff ab 5 Minuten, aggressiv cachen, nicht als tragenden Retrieval-Kanal setzen. kicker und Sportschau liefern nur themenbasierte Teaser-Feeds ohne Spielerbezug. NewsAPI.org Free-Tier: 100 Requests pro Tag, 24h Delay, nur localhost, nicht-kommerziell. NLP: deutsche NER (spaCy, Flair mit F1 92.31) und Sentiment (german-sentiment-bert) sind fertig verfügbar, für die Ereignis-Labels (Skandal, Verletzung, Sperre) gibt es kein fertiges deutsches Modell, nur Zero-Shot-NLI, lokales LLM oder Regel-Heuristik.

## 4. Das ID-Mapping-Problem

Das ist das zentrale technische Risiko des Projekts. Es gibt keinen universellen gemeinsamen Schlüssel über FBref, Transfermarkt, Understat, Sofascore und WhoScored. soccerdata vereinheitlicht nur Spaltennamen innerhalb jeder Quelle und löst die Identitätsverknüpfung nicht. transfermarkt-datasets hat nur interne Transfermarkt-IDs ohne Fremdschlüssel.

Bester Weg: reep als Brücke (CC0), aber realistisch nur für Transfermarkt, FBref und eingeschränkt Sofascore. key_understat (0,54 Prozent, 2.412 Spieler) und key_whoscored (0,56 Prozent, 2.494) sind so dünn besetzt, dass reep dort praktisch keine Brücke ist, für Understat und WhoScored dominiert von Anfang an Fuzzy-Matching auf Name plus Team plus Saison. Die Kombination key_fbref plus key_transfermarkt deckt 89.194 Spieler (22,2 Prozent). Dual-Rollen-Falle: 12.116 fbref-IDs existieren doppelt (Player- und Coach-Record), vor Joins auf type=='player' filtern. Ergänzt um den archivierten worldfootballR-Snapshot als zweite Big-5-Quervalidierung. Für alle Lücken bleibt Fuzzy-Matching auf normalisiertem Namen plus Geburtsdatum plus Verein plus Saison mit RapidFuzz, klaren Schwellen und manueller Kontrolle der Grauzone (etwa 0,80 bis 0,92).

Die harten Stolpersteine:
- Understat liefert kein Geburtsdatum. Damit fällt dort der stärkste Disambiguierungs-Anker weg, das Matching läuft nur auf Name plus Team plus Liga plus Saison und ist fehleranfälliger. Namensvettern (viele Rodrigo, Luiz) sind die Hauptquelle für Falsch-Positive.
- Transliteration und Umlaute (Özil, Gündoğan, kyrillisch, arabisch) brechen naives String-Matching. Ohne Normalisierung (unidecode, Unicode-Fold) sinkt die Trefferquote deutlich.
- Stille Fehlmatches sind gefährlicher als Nicht-Matches. Ein falsch verknüpfter Spieler verfälscht Marktwert, Radar, Rating und ML-Features unbemerkt. Auto-Akzeptanz-Schwelle konservativ setzen und unsichere Fälle als unmatched führen statt zu raten.
- reep ist bei unteren Ligen dünn. Falls das Tool unter die Big-5 geht, dominiert dort der Fuzzy-Fallback.

Aufwand: robuste Join-Schicht rund 5 bis 7 PT, Minimalvariante nur Big-5-Erstligen fast ausschliesslich auf reep gestützt rund 2 bis 3 PT. Grosszügig budgetieren und früh starten, weil alle nachgelagerten Features darauf aufsetzen. Die Fehlerquote liegt in sauberen Domänen unter 1 Prozent, im Fussball durch die genannten Faktoren höher.

## 5. Widerlegte oder unklare Annahmen

- Widerlegt: Ein Rating aus öffentlichen Metriken erklärt nur rund ein Viertel der Varianz (R² ca. 0,26). Tatsächlich berichtet die Studie marginale R² von 0,665 (WhoScored), 0,620 (Sofascore) und 0,607 (FotMob). Öffentliche Metriken erklären also rund 61 bis 67 Prozent, nicht 26. Die ursprüngliche Zahl war praktisch invertiert. Die Güte-Decke für ein reproduziertes Rating liegt deutlich höher als zunächst angenommen. Praktischer Vorbehalt fuer die Validierung: FotMob ist seit soccerdata 1.9.0 als Scrape-Quelle weg (auf FotMobs Wunsch entfernt, FiveThirtyEight wegen Dienstende), eine ueber soccerdata geplante FotMob-Validierung laeuft ins Leere. Als Anker bleiben Sofascore und WhoScored, die verfuegbaren Anker sind also enger als die drei Studienwerte suggerieren.
- Widerlegt: Google News RSS ist der einzige kostenlose Kanal mit Suche pro Spielername. GDELT DOC 2.0 bietet ebenfalls kostenlose Volltext-Suche pro Name ohne Key. Google News RSS ist ein Kanal, nicht der einzige.
- Teilweise widerlegt: soccerdata hat 45 Releases und war lokal installiert. PyPI listet 38 Versionen, nicht 45 (live gezählt). Inzwischen ist soccerdata 1.9.0 im Projekt-venv installiert (/mnt/c/dev/wbs_final_project/.venv, Python 3.11), als git-Install mit dem Fix aus PR #944, alle Reader-Proben der Sonden liefen gegen diese lokale Installation. Version 1.9.0 und Releasedatum 12.04.2026 stimmen.
- Teilweise widerlegt: StatsBomb Open Data hat keine 360-Daten. Falsch. 360-Frames existieren für Turniere (WM 2022, Euro 2024, Frauen-WM 2023, AFCON 2023, UEFA Women's Euro 2025) und auch für Herren-Liga-Anteile: Bundesliga 2023/24 (nur Leverkusen), La Liga 2020/21 (nur Barcelona, 35 Spiele), Ligue 1 2021/22 und 2022/23 sowie MLS 2023. Copa America 2024 hat dagegen KEINE 360-Daten (Flag false). Richtig bleibt: 360 gibt es erst ab den Releases zu 2020 (Euro 2020) und nie für komplette Liga-Saisons.
- Teilweise widerlegt: FBref fasst DM, CM und AM zu Midfielders zusammen. FBref fasst Defensive, Central und Wide Midfielders zusammen, legt Attacking Midfielders aber mit Wingers in ein separates Positionsset. AM gehört nicht zu Midfielders. Die inhaltliche Warnung vor zu granularen Unterrollen bleibt korrekt.
- Unklar/unbelegt: Transfererfolgs-Prior-Art mit RF/AdaBoost-Genauigkeiten um 0,82. Diese Zahl ist durch keine Primärquelle belegt. Die Zieldefinitionen variieren stark und sind nicht vergleichbar.
- Unklar: Die als Beleg für Selektionsbias genannte DiVA-Thesis (diva2:1765304) behandelt laut Abstract Ablöse-Prognose und nennt Selektionsbias nicht explizit. Der Sachpunkt bleibt korrekt (primär durch thecomeonman belegt), die Belegstelle ist wackelig.
- Minor korrigiert: ClubElo-Testabruf lieferte 630 Zeilen, Real Madrid 1983. Spätere Proben lieferten 632 Zeilen, eine frische Probe zum Stichtag 2026-07-09 shape (592, 7). Die Zeilenzahl ist stichtagsabhängig und als fixe Zahl nicht belastbar. Kernaussage (API frei, beide Reader funktionieren) bleibt.
- Ungeprüft: worldfootballR-Mapping mit rund 6.100 Spielern seit 2017/18. Aus dem archivierten Repo nicht direkt gegenprüfbar, mit der bekannten Funktionsdoku konsistent.

## 6. Offene Fragen fürs Brainstorming

1. Wird der FBref-Wegfall akzeptiert und der Advanced-Layer bewusst auf Understat plus StatsBomb umgebaut, oder werden Kaggle-Dumps der FBref-Advanced-Daten aus der Zeit vor Januar 2026 als eingefrorene historische Basis gesucht?
2. Welche Ligen und Saisons deckt das Projekt konkret ab? Nur Big-5-Erstligen macht reep plus worldfootballR-Snapshot ausreichend, untere oder aussereuropäische Ligen erzwingen viel Fuzzy-Arbeit und begrenzen ClubElo, Understat und News-Coverage. Sie erzwingen ausserdem quellenspezifischen Zusatzaufwand, weil soccerdata out-of-the-box nur die Big-5 plus drei Turniere konfiguriert: fuer FBref und WhoScored eine manuell gepflegte league_dict.json mit recherchierten Liga-Codes, fuer Sofascore den Weg ueber die Raw-API per uniqueTournament-ID (soccerdata loest nur die 20 Turniere des EN-Region-Configs auf, Issues #820, #679), und Understat hat unterhalb der Big-5 plus RFPL schlicht keine Daten.
3. Was bedeutet Heatmap konkret, Bewegungs-/Kontaktdichte oder Schuss-Dichte? Reicht eine Sofascore-Saison-Heatmap pro Spieler, oder werden Roh-Events (WhoScored/StatsBomb) für Filterung und eigenes Rating gebraucht?
4. Wird auf Cloudflare-Umgehung (curl_cffi, Proxy für Sofascore) gesetzt, oder strikt auf blockade-freie Quellen (StatsBomb, Understat) beschränkt?
5. Ist im WSL-Zielsystem eine Chrome/Chromium-Binary vorhanden? Ohne sie laufen FBref, SoFIFA und WhoScored nicht.
6. Wird ein fester Snapshot genommen (reproduzierbar, empfohlen) oder live nachaktualisiert? Bei Live hängt das Projekt an der aktuell defekten transfermarkt-Pipeline.
7. Wie wird der Transfererfolg definiert, Regression auf Einsatzminuten-Anteil (empfohlenes Primärziel), Marktwert-Delta oder binäres Label? Und werden Leihen herausgefiltert oder über eine Zusatzquelle nachgekennzeichnet?
8. Wird der Forecast als Punkt-Erwartungswert, als Verteilung mit Intervall oder als Kategorie ausgegeben? Das entscheidet Modellwahl und Bewertungsmetrik.
9. Fliesst der News-Score in Rating oder Transferbewertung ein, oder wird er separat als Info-Panel gezeigt? Empfehlung: separat, nicht rating-tragend.
10. Wie viel manuelle Review-Kapazität steht für die Grauzone des ID-Mappings zur Verfügung? Ohne menschliche Kontrolle bleibt eine Fehlerquote, die alle ML-Features kontaminiert.

## 7. Quellen

- soccerdata (probberechts): https://github.com/probberechts/soccerdata
- soccerdata PyPI: https://pypi.org/pypi/soccerdata/json
- soccerdata Doku: https://soccerdata.readthedocs.io/en/latest/
- soccerdata Issue #940 (WhoScored read_schedule): https://github.com/probberechts/soccerdata/issues/940
- soccerdata Issue #916 (FBref Schedule/403): https://github.com/probberechts/soccerdata/issues/916
- soccerdata Issue #947 (SoFIFA Cloudflare): https://github.com/probberechts/soccerdata/issues/947
- FBref Datenverlust (Sports Reference Blog): https://www.sports-reference.com/blog/2026/01/fbref-stathead-data-update/
- FBref Datenverlust (awfulannouncing): https://awfulannouncing.com/soccer/sports-reference-pulls-advanced-data-agreement-violation-dispute.html
- Sports Reference Bot-Policy: https://www.sports-reference.com/bot-traffic.html
- worldfootballR FBref-Doku: https://jaseziv.github.io/worldfootballR/articles/extract-fbref-data.html
- worldfootballR Match-Logs: https://jaseziv.github.io/worldfootballR/reference/fb_player_match_logs.html
- transfermarkt-datasets: https://github.com/dcaribou/transfermarkt-datasets
- transfermarkt-datasets Kaggle: https://www.kaggle.com/datasets/davidcariboo/player-scores
- transfermarkt-datasets Issue #349: https://github.com/dcaribou/transfermarkt-datasets/issues/349
- felipeall/transfermarkt-api: https://github.com/felipeall/transfermarkt-api
- StatsBomb Open Data: https://github.com/statsbomb/open-data
- StatsBomb competitions.json: https://github.com/statsbomb/open-data/blob/master/data/competitions.json
- ScraperFC Sofascore: https://scraperfc.readthedocs.io/en/latest/sofascore.html
- Cloudflare-Scraping 2026: https://nslsolver.com/blog/web-scraping-cloudflare-2026
- Understat via worldfootballR: https://jaseziv.github.io/worldfootballR/articles/extract-understat-data.html
- reep (ID-Mapping): https://github.com/withqwerty/reep
- worldfootballR_data (archiviert): https://github.com/JaseZiv/worldfootballR_data
- RapidFuzz: https://github.com/rapidfuzz/RapidFuzz
- Record-Linkage-Paper (Ansolabehere & Hersh 2017): https://www.tandfonline.com/doi/full/10.1080/2330443X.2017.1389620
- player-recommender (Prior Art): https://github.com/alexgasconn/player-recommender
- FBref Scouting-Reports-Methodik: https://fbref.com/en/about/scouting-reports-explained
- Player-Roles-Clustering (steveaq): https://steveaq.github.io/Player-Roles-Clustering/
- IJ-AI Recommendation-System: https://ijai.iaescore.com/index.php/IJAI/article/view/26822
- mplsoccer Pizza/Radar: https://mplsoccer.readthedocs.io/en/latest/gallery/pizza_plots/plot_pizza_comparison.html
- Decroos Player Vectors: https://tomdecroos.github.io/reports/playing-style-wide-v2.pdf
- socceraction (VAEP/xT): https://github.com/ML-KULeuven/socceraction
- Rating-Studie JSS 2025: https://www.tandfonline.com/doi/full/10.1080/02640414.2025.2471208
- Sofascore-Rating-Methodik: https://corporate.sofascore.com/about/rating
- OpenFPL: https://arxiv.org/html/2508.09992v1
- Kaggle Football Match Probability: https://www.kaggle.com/competitions/football-match-probability-prediction/discussion/314744
- ClubElo API: http://clubelo.com/API
- Transfer Portal (arXiv 2201.11533): https://arxiv.org/abs/2201.11533
- thecomeonman Transfer Success: https://thecomeonman.github.io/PredictingTransferSuccesses/
- Forecasting Quality and Value (arXiv 2502.07528): https://arxiv.org/html/2502.07528v3
- kicker RSS OPML: https://newsfeed.kicker.de/opml
- Sportschau RSS: https://www.sportschau.de/service/rssfeeds-sp-102.html
- GDELT DOC 2.0: https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/
- Flair German NER: https://huggingface.co/flair/ner-german-large
- german-sentiment-bert: https://huggingface.co/oliverguhr/german-sentiment-bert
- German Zeroshot (NLI): https://huggingface.co/Sahajtomar/German_Zeroshot

## 8. Verifikations-Update (2026-07-10)

Diese Datei wurde am 2026-07-10 empirisch gegengeprueft, mit hands-on-Sonden gegen die Live-Quellen (Projekt-venv, Raw-APIs, GitHub-Actions-API) plus Web-Recherche. 38 Aussagen wurden bestaetigt, die folgenden Punkte wurden korrigiert oder praezisiert und sind oben eingearbeitet. Der vollstaendige und aktuellere Katalog steht in docs/daten-katalog.md.

Vorgenommene Korrekturen:
- reep: Ein Release v2.7.0 existiert nicht, neuestes Release ist v2.5.0 (20.04.2026, data_version 2026.17), die Releases tragen keine Assets und der einzige CSV-Bezugsweg ist der main-Branch.
- reep: Live gemessen 444.707 Personen statt der veralteten README-Zahl 488K, meta.json ist die Referenz.
- reep: Der woechentliche Refresh steht still, der Weekly-Refresh 2026.18 wurde am 04.05.2026 revertet, Datenstand 2026-04-20 und damit rund 11 Wochen alt.
- reep als Bruecke: Coverage je Quelle extrem ungleich (Transfermarkt 46,7 Prozent bis WhoScored 0,56 Prozent), fuer Understat und WhoScored praktisch keine Bruecke, dazu die Dual-Rollen-Falle mit 12.116 doppelten fbref-IDs.
- StatsBomb: Die vermeintlichen Herren-Voll-Ligen sind Teilmengen (Leverkusen, Barcelona, Messi-Debuet), komplette Liga-Saisons gibt es nur 2015/16, neu dazu UEFA Women's Euro 2025 und insgesamt 80 Wettbewerb/Saison-Kombinationen.
- StatsBomb 360: Copa America 2024 hat keine 360-Daten, dafuer existieren 360-Frames sehr wohl fuer Herren-Liga-Anteile (Bundesliga 2023/24, La Liga 2020/21, Ligue 1 2021/22 und 2022/23, MLS 2023, AFCON 2023).
- WhoScored: Das PyPI-Release 1.9.0 bleibt defekt, im Projekt-venv liegt aber ein git-Install mit dem Fix aus PR #944 und lief live fehlerfrei, neue Haken sind der spadl-Crash (pandera-Pin) und die Koordinatennamen x/y im events-Format.
- soccerdata: Inzwischen im Projekt-venv installiert (git-Install mit #944-Fix), alle Reader-Proben liefen gegen diese lokale Installation.
- ClubElo: Die Zeilenzahl von read_by_date ist stichtagsabhaengig (frische Probe 592 statt 632), dazu der Cache-Fallstrick beim Abruf fuer den heutigen Tag.
- transfermarkt-datasets: Die Pipeline faellt seit Ende Juni aus (Scraper seit 2026-06-30, national-teams seit 2026-06-26), letzter build+sync 2026-06-28T16:23Z, die Live-Alternative transfermarkt-api.fly.dev funktioniert.
- transfermarkt-datasets: Live gemessene Zeilenzahlen (Kaggle Version 671) liegen durchweg ueber den README-Angaben, transfers enthaelt zudem Zukunfts-Transfers bis 2030-06-30.
- Feature 9: transfer_fee unterscheidet NULL (unbekannt) von 0 (abloesefrei), Leihen und Freitransfers fallen nicht pauschal auf 0 zusammen.
- GDELT: Die Drossel ist dokumentiert (1 Request pro 5 Sekunden), in der Live-Probe antwortete GDELT aber durchgehend mit HTTP 429 und ist als unzuverlaessig einzuplanen.
- Ligen unterhalb der Big-5: Der Zusatzaufwand ist je Quelle strukturell verschieden, league_dict.json hilft nur bei FBref und WhoScored, Understat hat dort keine Daten und Sofascore braucht die Raw-API.
- Sofascore: TLS-Fingerprint-Spoofing genuegt Stand 2026-07-10, Residential-Proxies sind nicht noetig, die Durchlaessigkeit bleibt aber fragil (ScraperFC ist auf einen echten Browser umgestiegen).
