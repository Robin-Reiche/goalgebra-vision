# SquadVector Datenquellen-Katalog

Stand: 2026-07-10. Zentraler Katalog aller geprueften Datenquellen fuer das WBS-Abschlussprojekt SquadVector (Fussball-Scouting, Top-5-Ligen plus deutsche Ligen). Zielgruppe: AI-Agenten, die daraus Scraper und Features bauen. Alle Angaben stammen aus den Befund-JSONs der Quellen-Recherche vom 2026-07-10, nichts ist erfunden. Wo eine Angabe nicht verifiziert werden konnte, steht das explizit dabei.

## Verifikationsgrad-Legende

| Grad | Bedeutung |
|---|---|
| live | Reader oder Endpoint wurde am Stichtag real ausgefuehrt, Spaltenlisten stammen aus echten DataFrames oder Responses |
| code | Aus installiertem Quellcode (soccerdata 1.9.0) oder gecachten Seiten abgeleitet, nicht per Live-Request ausgefuehrt |
| doku | Nur aus offizieller Dokumentation uebernommen, ungetestet |

Zusaetzlich traegt jeder einzelne Reader ein Probe-Feld (ok, nicht getestet oder fehler) mit Detailangabe.

## Setup

- venv: `/mnt/c/dev/wbs_final_project/.venv` (Python 3.11)
- soccerdata 1.9.0 ist von git main installiert und enthaelt den Fix fuer Issue #940 (PR #944, WhoScored read_schedule JSONDecodeError). Installations-Kommando:

```bash
source /mnt/c/dev/wbs_final_project/.venv/bin/activate
pip install "soccerdata @ git+https://github.com/Robin-Reiche/soccerdata@1e62271"  # eigener Fork: upstream b9143f3 plus body-Wrapper-Fallback (#940, PR #956) plus MatchHistory ueber plain requests (WAF blockt den tls_requests-Fingerprint)
```

- In den Proben ebenfalls genutzt und im venv vorhanden: `statsbombpy`, `kagglehub`, `curl_cffi`, `pandas`. Bei Bedarf: `pip install statsbombpy kagglehub curl_cffi`
- Chrome ist vorhanden unter `/usr/bin/google-chrome`. FBref, WhoScored und SoFIFA brauchen ihn zwingend (SeleniumBase im undetected-Chrome-Modus gegen Cloudflare bzw. Incapsula). Beim Instanziieren `path_to_browser='/usr/bin/google-chrome'` setzen.
- Caching: alle soccerdata-Reader cachen unter `~/soccerdata/data/<Quelle>/`, steuerbar ueber die Env-Variablen `SOCCERDATA_DIR` und `SOCCERDATA_MAXAGE` sowie die Konstruktor-Parameter `no_cache`, `no_store` und `data_dir`.

## Uebersicht aller Quellen

| Quelle | Zugriffsart | Auth | Verifikation | Stabilitaet | Kernnutzen im Projekt |
|---|---|---|---|---|---|
| FBref | soccerdata `sd.FBref`, Selenium/uc-Chrome (Cloudflare) | keine | live | mittel: 10 req/min Policy mit 24h-Sperre, Opta-Advanced-Stats seit 2026-01-20 entfernt | Spieler- und Team-Saisonstatistik, Matchlogs, Lineups, Events, tiefe Historie |
| Understat | soccerdata `sd.Understat`, HTTP via tls_requests | keine | live | gut von Residential-IPs, Cloud-IPs geblockt | xG auf Schuss-, Spieler- und Teamebene ab 2014/15 |
| Sofascore | soccerdata `sd.Sofascore` plus Raw-API via curl_cffi | keine | live | fragil: TLS-Fingerprinting, ToS-Graubereich | Spieler-Ratings, Match-Statistiken, Momentum, Heatmaps, Shotmaps |
| WhoScored | soccerdata `sd.WhoScored`, Selenium/uc-Chrome (Incapsula) | keine | live | fragil und langsam (5-10 s pro Request, IP-Blocks) | Opta-Eventdaten (matchCentreData), Aufstellungen, Ratings |
| ESPN | soccerdata `sd.ESPN`, inoffizielle JSON-API | keine | live | gut, aber inoffiziell (Issue #942 offen) | Lineups und Einsatzminuten ohne Browser, Spielplaene, Team-Boxscores |
| SoFIFA | soccerdata `sd.SoFIFA`, Selenium/uc-Chrome | keine | live | mittel: Cloudflare-Challenge beim Erstrequest, Lokalisierungs-Falle | EA-FC-Spieler-Ratings (36 Scores) als Faehigkeits-Proxy, 859 Versionen seit 2006 |
| ClubElo | soccerdata `sd.ClubElo`, freie CSV-API (nur HTTP) | keine | live | hoch | Team-Staerke als Elo-Zeitreihe ab 1939, Kontext-Feature fuer Klub- und Liganiveau |
| MatchHistory (football-data.co.uk) | soccerdata `sd.MatchHistory`, CSV-Downloads | keine | live | hoch: frueherer 503-Block traf nur den tls_requests-TLS-Fingerprint (kein Cloudflare, UA egal), im Fork-Pin 1e62271 gefixt | Ergebnisse, Match-Statistiken und Wettquoten ab 1993/94 |
| StatsBomb Open Data | statsbombpy bzw. `sd.StatsBomb`, GitHub Raw | keine (Open Data) | live | hoch, Abdeckung aber stark selektiv | Eventdaten inkl. 360-Frames fuer ausgewaehlte Wettbewerbe, nicht-kommerzielle Lizenz |
| Transfermarkt (Datasets + API) | Kaggle/kagglehub, R2-DuckDB, transfermarkt-api (REST) | keine | live | Dataset hoch (CC0), Scrape-Pipeline seit 2026-06-26/30 teilweise rot | Marktwerte, Transfers, Verletzungen, Stammdaten, Spiel- und Aufstellungsdaten |
| reep | CSV via GitHub Raw, optional REST via RapidAPI | CSV keine, REST RapidAPI-Key | live | hoch (CC0, Wikidata-basiert) | Zentrales ID-Mapping von Spielern und Teams ueber Provider hinweg |
| Ergaenzungsquellen (Open-Meteo, GDELT, Google News RSS, kicker RSS, Sportschau RSS) | einfache HTTP-GETs, JSON/RSS | keine | live (GDELT nur doku) | Open-Meteo hoch, GDELT fragil (429), RSS-Feeds fluechtig | Wetter-Features je Spiel, Medienecho und News-Kontext zu Spielern |

Hinweis zur Zaehlung: die Ergaenzungsquellen sind ein gemeinsamer Befund mit 7 Endpoints. Die Datei `tm_api_openapi.json` (OpenAPI-Spec der transfermarkt-api) ist vollstaendig im Transfermarkt-Abschnitt integriert, alle 13 Pfade der Spec sind dort als Endpoints dokumentiert.

## 1. FBref (fbref.com) via soccerdata.FBref

Verifikationsgrad: **live**

### Status und Zugriff

**Status**

Funktioniert (Stand 2026-07-10, soccerdata 1.9.0 == GitHub master). Live-Scraping via Chrome/SeleniumBase-UC-Mode noetig (Cloudflare). WICHTIG: FBref hat am 2026-01-20 alle Opta/StatsPerform-Advanced-Stats verloren; nur noch klassische Statistiken verfuegbar.

**Zugriff**

Python: soccerdata.FBref(leagues=..., seasons=..., path_to_browser='/usr/bin/google-chrome', headless=True). Seit soccerdata 1.9.0 (Release 2026-04-12) BROWSER-PFLICHT: SeleniumBase-Driver im undetected-Chrome-Modus (uc=True) umgeht Cloudflare (PR #928); reine HTTP-Requests werden von Cloudflare geblockt. Zusaetzlich sec-ch-ua-Header gesetzt (#913). Caching: HTML-Seiten unter ~/soccerdata/data/FBref/ (aenderbar via SOCCERDATA_DIR bzw. data_dir); Cache verfaellt nie ausser SOCCERDATA_MAXAGE gesetzt; laufende Saisons umgehen den Cache automatisch (force_cache=True erzwingt ihn). Proxy-Support inkl. Tor.

**Auth**

Keine. Oeffentliche Website ohne Login/API-Key. Cloudflare-Bot-Schutz erfordert aber echten Browser (Chrome).

### Rate Limits

Sports-Reference-Policy (sports-reference.com/bot-traffic.html): maximal 10 Requests/Minute fuer FBref, bei Ueberschreitung Sperre ('jail') bis zu 24 Stunden, Reset nach einem Tag. Historie: bis 2024 waren 20 req/min erlaubt. soccerdata haelt das ein: self.rate_limit = 7 Sekunden Sleep NACH JEDEM Request (seit v1.8.x, #850 erhoehte 6s auf 7s) => max ~8.5 req/min. NICHT parallelisieren, keine zwei Reader-Instanzen gleichzeitig laufen lassen. Mengengeruest: read_player_season_stats = 1 Request pro Liga+Saison; read_team_match_stats = 1 Request pro Team+Saison (18-20 Teams); read_player_match_stats/read_lineup/read_events ohne match_id = 1 Request pro Spiel (306 Bundesliga-Spiele ~ 36 Minuten). Einmal gescrapte Seiten kommen dauerhaft aus dem Cache.

### Ligen-Abdeckung

Out of the box:

- Big 5 European Leagues Combined (empfohlen fuer Top-5: 1 Seite statt 5)
- ENG-Premier League
- ESP-La Liga
- FRA-Ligue 1
- GER-Bundesliga
- ITA-Serie A
- INT-World Cup
- INT-European Championship
- INT-Women's World Cup

**Erweiterbarkeit**

Ja, ueber ~/soccerdata/config/league_dict.json (merged in LEAGUE_DICT). Schluessel = eigene Liga-ID, Wert = Dict mit 'FBref': <exakter Wettbewerbsname auf fbref.com/en/comps/> plus 'season_start'/'season_end' (Monatskuerzel) oder 'season_code' ('single-year'|'multi-year'). FBref listet 158 Wettbewerbe auf /en/comps/ (aus gecachter Seite gezaehlt). Fuer SquadVector relevant und verfuegbar (FBref-Name | erste Saison): '2. Fußball-Bundesliga' | 2003-04; '3. Fußball-Liga' | 2009-10; 'EFL Championship' | 2001-02; 'UEFA Champions League' | 1990-91; 'UEFA Europa League' | 1990-91; 'Eredivisie' | 2000-01; 'Primeira Liga' | 2000-01; 'Serie B (M)' | 2001-02; 'Spanish Segunda División' | 2001-02; 'Ligue 2' | 2009-10; 'Frauen-Bundesliga' | 2016-17. Beispiel league_dict.json: {"GER-Bundesliga 2": {"FBref": "2. Fußball-Bundesliga", "season_start": "Aug", "season_end": "May"}, "GER-3. Liga": {"FBref": "3. Fußball-Liga", "season_start": "Aug", "season_end": "May"}}. Achtung: eigene Eintraege ueberschreiben gleichnamige Defaults komplett; fuer Team-Namensangleichung teamname_replacements.json pflegen.

### Saisontiefe

Je Wettbewerb unterschiedlich, via read_leagues() (first_season/last_season) abfragbar. Aus gecachter Liga-Uebersicht (Stand 2026-07-08): ENG-Premier League ab 1888-89; ESP-La Liga, GER-Bundesliga, ITA-Serie A ab 1988-89; FRA-Ligue 1 und Big-5-Kombination ab 1995-96; INT-World Cup ab 1930; INT-European Championship ab 2000 (FBref-Abdeckung); INT-Women's World Cup ab 1991; 2. Bundesliga ab 2003-04, 3. Liga ab 2009-10. Tiefe variiert je Tabelle: Spielplaene/Ergebnisse reichen am weitesten zurueck, Schuss-/Torwart-Detailtabellen und Spieler-Matchdaten sind in fruehen Jahrzehnten teils unvollstaendig oder fehlen; aeltere Saisons haben oft weniger Spalten (soccerdata gleicht das in _concat auf die breiteste Spaltenmenge an und warnt). seasons=None laedt automatisch die letzten 5 Saisons.

### Reader, Tabellen und Endpoints

#### `read_leagues`

Signatur: `read_leagues(split_up_big5: bool = False) -> pd.DataFrame`

Liste der ausgewaehlten Ligen mit Metadaten von https://fbref.com/en/comps/. split_up_big5=True ersetzt 'Big 5 European Leagues Combined' durch die 5 Einzelligen. Index: league.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | Index | Kanonische Liga-ID (z.B. 'GER-Bundesliga'), Index-Level |
| `gender` | string | Geschlecht des Wettbewerbs: M oder F |
| `governing_body` | string | Verband (FIFA, UEFA, nationale Verbaende); leer bei nationalen Ligen |
| `first_season` | str | Erste auf FBref verfuegbare Saison (normalisierter Saison-Code) |
| `last_season` | str | Letzte auf FBref verfuegbare Saison (normalisierter Saison-Code) |
| `tier` | object | Liga-Ebene ('1st', '2nd', '3rd'); NaN bei Turnieren |
| `awards` | object | Verweis auf Auszeichnungen des Wettbewerbs (Spalte der comps-Tabelle) |
| `url` | str | FBref-URL-Pfad (relativ zu https://fbref.com) |
| `country` | string | Land des Wettbewerbs; leer bei internationalen Wettbewerben |

#### `read_seasons`

Signatur: `read_seasons(split_up_big5: bool = False) -> pd.DataFrame`

Verfuegbare Saisons je ausgewaehlter Liga (aus der Saison-Historie-Seite). Index: (league, season). Liefert Format (Liga vs. K.o.) und Saison-URL.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | Index | Kanonische Liga-ID (z.B. 'GER-Bundesliga'), Index-Level |
| `season` | Index | Saison-Code, Multi-Jahr-Format z.B. '2425', Index-Level |
| `format` | str | 'round-robin' (Liga) oder 'elimination' (K.o.-Turnier) |
| `url` | str | FBref-URL-Pfad (relativ zu https://fbref.com) |

#### `read_team_season_stats(stat_type='standard')`

Signatur: `read_team_season_stats(stat_type: str = 'standard', opponent_stats: bool = False) -> pd.DataFrame. Erlaubte stat_type: 'standard' | 'keeper' | 'shooting' | 'playing_time' | 'misc'. opponent_stats=True liefert die identische Spaltenstruktur mit gegnerischen Werten (Tabelle stats_squads_*_against). Index: (league, season, team).`

Aggregierte Team-Saisonstatistik: Spielzeit, Tore, Assists, Karten, Per-90-Werte. opponent_stats=True live verifiziert: identische Spalten.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | Index | Kanonische Liga-ID (z.B. 'GER-Bundesliga'), Index-Level |
| `season` | Index | Saison-Code, Multi-Jahr-Format z.B. '2425', Index-Level |
| `team` | Index | Standardisierter Teamname (via teamname_replacements.json), Index-Level |
| `players_used` | Int64 | Anzahl der in der Saison eingesetzten Spieler (FBref '# Pl') |
| `Age` | Float64 | Durchschnittsalter des Kaders, gewichtet nach Einsatzminuten |
| `Poss` | Float64 | Ballbesitz in Prozent |
| `Playing Time/MP` | Int64 | Spiele (Matches Played) |
| `Playing Time/Starts` | Int64 | Startelf-Einsaetze |
| `Playing Time/Min` | Int64 | Einsatzminuten gesamt |
| `Playing Time/90s` | Int64 | Einsatzminuten geteilt durch 90 (Anzahl volle Spiele) |
| `Performance/Gls` | Int64 | Tore |
| `Performance/Ast` | Int64 | Vorlagen (Assists) |
| `Performance/G+A` | Int64 | Tore plus Assists |
| `Performance/G-PK` | Int64 | Tore ohne Elfmetertore |
| `Performance/PK` | Int64 | Verwandelte Elfmeter |
| `Performance/PKatt` | Int64 | Elfmeterversuche |
| `Performance/CrdY` | Int64 | Gelbe Karten |
| `Performance/CrdR` | Int64 | Rote Karten |
| `Per 90 Minutes/Gls` | Float64 | Tore pro 90 Minuten |
| `Per 90 Minutes/Ast` | Float64 | Assists pro 90 Minuten |
| `Per 90 Minutes/G+A` | Float64 | Tore+Assists pro 90 Minuten |
| `Per 90 Minutes/G-PK` | Float64 | Tore ohne Elfmeter pro 90 Minuten |
| `Per 90 Minutes/G+A-PK` | Float64 | Tore+Assists ohne Elfmeter pro 90 Minuten |
| `url` | str | FBref-URL-Pfad (relativ zu https://fbref.com) |

#### `read_team_season_stats(stat_type='keeper')`

Signatur: `read_team_season_stats(stat_type: str = 'standard', opponent_stats: bool = False) -> pd.DataFrame. Erlaubte stat_type: 'standard' | 'keeper' | 'shooting' | 'playing_time' | 'misc'. opponent_stats=True liefert die identische Spaltenstruktur mit gegnerischen Werten (Tabelle stats_squads_*_against). Index: (league, season, team).`

Team-Torwartstatistik der Saison (Gegentore, Paraden, Clean Sheets, Elfmeter gegen). Spalten verifiziert durch direkten Parse der Tabellen stats_squads_keeper_for/_against aus der gecachten Liga-Seite (identische Tabellen-IDs, die der Reader von der /keepers/-Unterseite liest).

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert). Detail: Spalten aus gecachter HTML-Tabelle geparst, nicht ueber den Reader-Aufruf selbst (haette einen zusaetzlichen Request gekostet)

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | Index | Kanonische Liga-ID (z.B. 'GER-Bundesliga'), Index-Level |
| `season` | Index | Saison-Code, Multi-Jahr-Format z.B. '2425', Index-Level |
| `team` | Index | Standardisierter Teamname (via teamname_replacements.json), Index-Level |
| `players_used` | Int64 | Anzahl der in der Saison eingesetzten Spieler (FBref '# Pl') |
| `Playing Time/MP` | Int64 | Spiele (Matches Played) |
| `Playing Time/Starts` | Int64 | Startelf-Einsaetze |
| `Playing Time/Min` | Int64 | Einsatzminuten gesamt |
| `Playing Time/90s` | Int64 | Einsatzminuten geteilt durch 90 (Anzahl volle Spiele) |
| `Performance/GA` | Int64 | Gegentore |
| `Performance/GA90` | Float64 | Gegentore pro 90 Minuten |
| `Performance/SoTA` | Int64 | Gegnerische Schuesse aufs Tor |
| `Performance/Saves` | Int64 | Paraden |
| `Performance/Save%` | Float64 | Paradenquote in Prozent |
| `Performance/W` | Int64 | Siege |
| `Performance/D` | Int64 | Unentschieden |
| `Performance/L` | Int64 | Niederlagen |
| `Performance/CS` | Int64 | Spiele ohne Gegentor (Clean Sheets) |
| `Performance/CS%` | Float64 | Clean-Sheet-Quote in Prozent |
| `Penalty Kicks/PKatt` | Int64 | Elfmeter gegen (Versuche) |
| `Penalty Kicks/PKA` | Int64 | Elfmeter-Gegentore |
| `Penalty Kicks/PKsv` | Int64 | Gehaltene Elfmeter |
| `Penalty Kicks/PKm` | Int64 | Vom Gegner verschossene Elfmeter (kein Tor, keine Parade) |
| `Penalty Kicks/Save%` | Float64 | Elfmeter-Paradenquote in Prozent |
| `url` | str | FBref-URL-Pfad (relativ zu https://fbref.com) |

#### `read_team_season_stats(stat_type='shooting')`

Signatur: `read_team_season_stats(stat_type: str = 'standard', opponent_stats: bool = False) -> pd.DataFrame. Erlaubte stat_type: 'standard' | 'keeper' | 'shooting' | 'playing_time' | 'misc'. opponent_stats=True liefert die identische Spaltenstruktur mit gegnerischen Werten (Tabelle stats_squads_*_against). Index: (league, season, team).`

Team-Schussstatistik der Saison. Seit Opta-Entfernung ohne Dist, FK, xG, npxG.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | Index | Kanonische Liga-ID (z.B. 'GER-Bundesliga'), Index-Level |
| `season` | Index | Saison-Code, Multi-Jahr-Format z.B. '2425', Index-Level |
| `team` | Index | Standardisierter Teamname (via teamname_replacements.json), Index-Level |
| `players_used` | Int64 | Anzahl der in der Saison eingesetzten Spieler (FBref '# Pl') |
| `90s` | Int64 | Einsatzminuten geteilt durch 90 |
| `Standard/Gls` | Int64 | Tore |
| `Standard/Sh` | Int64 | Torschuesse gesamt (ohne Elfmeter) |
| `Standard/SoT` | Int64 | Schuesse aufs Tor (ohne Elfmeter) |
| `Standard/SoT%` | Float64 | Anteil Schuesse aufs Tor in Prozent |
| `Standard/Sh/90` | Float64 | Schuesse pro 90 Minuten |
| `Standard/SoT/90` | Float64 | Schuesse aufs Tor pro 90 Minuten |
| `Standard/G/Sh` | Float64 | Tore pro Schuss |
| `Standard/G/SoT` | Float64 | Tore pro Schuss aufs Tor |
| `Standard/PK` | Int64 | Verwandelte Elfmeter |
| `Standard/PKatt` | Int64 | Elfmeterversuche |
| `url` | str | FBref-URL-Pfad (relativ zu https://fbref.com) |

#### `read_team_season_stats(stat_type='playing_time')`

Signatur: `read_team_season_stats(stat_type: str = 'standard', opponent_stats: bool = False) -> pd.DataFrame. Erlaubte stat_type: 'standard' | 'keeper' | 'shooting' | 'playing_time' | 'misc'. opponent_stats=True liefert die identische Spaltenstruktur mit gegnerischen Werten (Tabelle stats_squads_*_against). Index: (league, season, team).`

Team-Einsatzzeitstatistik der Saison (Starts, Wechsel, Punkte pro Spiel, Tore bei Anwesenheit). Spalten verifiziert durch direkten Parse der Tabellen stats_squads_playing_time_for/_against aus der gecachten Liga-Seite.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert). Detail: Spalten aus gecachter HTML-Tabelle geparst, nicht ueber den Reader-Aufruf selbst

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | Index | Kanonische Liga-ID (z.B. 'GER-Bundesliga'), Index-Level |
| `season` | Index | Saison-Code, Multi-Jahr-Format z.B. '2425', Index-Level |
| `team` | Index | Standardisierter Teamname (via teamname_replacements.json), Index-Level |
| `players_used` | Int64 | Anzahl der in der Saison eingesetzten Spieler (FBref '# Pl') |
| `Age` | Float64 | Durchschnittsalter des Kaders, gewichtet nach Einsatzminuten |
| `Playing Time/MP` | Int64 | Spiele (Matches Played) |
| `Playing Time/Min` | Int64 | Einsatzminuten gesamt |
| `Playing Time/Mn/MP` | Int64 | Minuten pro ausgetragenem Spiel |
| `Playing Time/Min%` | Int64 | Anteil der moeglichen Team-Minuten in Prozent |
| `Playing Time/90s` | Int64 | Einsatzminuten geteilt durch 90 (Anzahl volle Spiele) |
| `Starts/Starts` | Int64 | Startelf-Einsaetze |
| `Starts/Mn/Start` | Int64 | Minuten pro Startelf-Einsatz |
| `Starts/Compl` | Int64 | Komplett durchgespielte Spiele |
| `Subs/Subs` | Int64 | Einwechslungen |
| `Subs/Mn/Sub` | Int64 | Minuten pro Einwechslung |
| `Subs/unSub` | Int64 | Spiele im Kader ohne Einwechslung |
| `Team Success/PPM` | Float64 | Punkte pro Spiel (bei Anwesenheit des Spielers auf dem Feld) |
| `Team Success/onG` | Int64 | Team-Tore waehrend der Spieler auf dem Feld stand |
| `Team Success/onGA` | Int64 | Team-Gegentore waehrend der Spieler auf dem Feld stand |
| `Team Success/+/-` | Int64 | Tordifferenz bei Anwesenheit (onG minus onGA) |
| `Team Success/+/-90` | Float64 | Tordifferenz bei Anwesenheit pro 90 Minuten |
| `url` | str | FBref-URL-Pfad (relativ zu https://fbref.com) |

#### `read_team_season_stats(stat_type='misc')`

Signatur: `read_team_season_stats(stat_type: str = 'standard', opponent_stats: bool = False) -> pd.DataFrame. Erlaubte stat_type: 'standard' | 'keeper' | 'shooting' | 'playing_time' | 'misc'. opponent_stats=True liefert die identische Spaltenstruktur mit gegnerischen Werten (Tabelle stats_squads_*_against). Index: (league, season, team).`

Team-Sonstiges der Saison: Karten, Fouls, Abseits, Flanken, Interceptions, Tacklings, Elfmeter herausgeholt/verursacht, Eigentore. Seit Opta-Entfernung ohne Recov und Aerial Duels (Won/Lost/Won%).

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | Index | Kanonische Liga-ID (z.B. 'GER-Bundesliga'), Index-Level |
| `season` | Index | Saison-Code, Multi-Jahr-Format z.B. '2425', Index-Level |
| `team` | Index | Standardisierter Teamname (via teamname_replacements.json), Index-Level |
| `players_used` | Int64 | Anzahl der in der Saison eingesetzten Spieler (FBref '# Pl') |
| `90s` | Int64 | Einsatzminuten geteilt durch 90 |
| `Performance/CrdY` | Int64 | Gelbe Karten |
| `Performance/CrdR` | Int64 | Rote Karten |
| `Performance/2CrdY` | Int64 | Gelb-Rote Karten |
| `Performance/Fls` | Int64 | Begangene Fouls |
| `Performance/Fld` | Int64 | Gefoult worden |
| `Performance/Off` | Int64 | Abseitsstellungen |
| `Performance/Crs` | Int64 | Flanken |
| `Performance/Int` | Int64 | Abgefangene Baelle (Interceptions) |
| `Performance/TklW` | Int64 | Gewonnene Tacklings (Ballgewinn) |
| `Performance/PKwon` | Int64 | Herausgeholte Elfmeter |
| `Performance/PKcon` | Int64 | Verursachte Elfmeter |
| `Performance/OG` | Int64 | Eigentore |
| `url` | str | FBref-URL-Pfad (relativ zu https://fbref.com) |

#### `read_team_match_stats(stat_type='schedule')`

Signatur: `read_team_match_stats(stat_type: str = 'schedule', opponent_stats: bool = False, team: str | list[str] | None = None, force_cache: bool = False) -> pd.DataFrame. Erlaubte stat_type: 'schedule' | 'shooting' | 'keeper' | 'misc'. opponent_stats=True nicht erlaubt fuer 'schedule' (ValueError). team filtert auf bestimmte Teams (standardisierte Namen). Index: (league, season, team, game). Achtung: laedt eine Matchlog-Seite PRO TEAM und Saison (18 Teams = 18 Requests); Matchlogs enthalten alle Wettbewerbe (all_comps), Nicht-Liga-Spiele werden am Ende weggefiltert.`

Spielprotokoll je Team: Ergebnis, Tore, Ballbesitz, Kapitaen, Formation beider Teams, Schiedsrichter, Zuschauer.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | Index | Kanonische Liga-ID (z.B. 'GER-Bundesliga'), Index-Level |
| `season` | Index | Saison-Code, Multi-Jahr-Format z.B. '2425', Index-Level |
| `team` | Index | Standardisierter Teamname (via teamname_replacements.json), Index-Level |
| `game` | Index | Match-ID 'YYYY-MM-DD Heim-Gast', Index-Level |
| `date` | datetime64[us] | Spieldatum |
| `time` | str | Anstosszeit (lokale Zeit des Austragungsorts) |
| `round` | string | Wettbewerbsrunde (z.B. 'Matchweek 5', 'Final') |
| `day` | string | Wochentag (Kuerzel) |
| `venue` | string | read_schedule: Stadion; Matchlogs: 'Home'/'Away'/'Neutral' |
| `result` | string | Ergebnis aus Teamsicht: W/D/L |
| `GF` | Int64 | Erzielte Tore (Goals For); bei Elfmeterschiessen Format '2 (4)' |
| `GA` | Int64 | Gegentore (Goals Against) |
| `opponent` | string | Gegner (standardisiert) |
| `Poss` | Int64 | Ballbesitz in Prozent |
| `Attendance` | Int64 | Zuschauerzahl |
| `Captain` | string | Kapitaen des Teams in diesem Spiel |
| `Formation` | string | Taktische Formation des Teams, z.B. '4-2-3-1' |
| `Opp Formation` | string | Formation des Gegners |
| `Referee` | string | Schiedsrichter |
| `match_report` | str | URL-Pfad zum Match-Report; None wenn noch kein Report existiert |
| `Notes` | string | Anmerkungen |

#### `read_team_match_stats(stat_type='shooting')`

Signatur: `read_team_match_stats(stat_type: str = 'schedule', opponent_stats: bool = False, team: str | list[str] | None = None, force_cache: bool = False) -> pd.DataFrame. Erlaubte stat_type: 'schedule' | 'shooting' | 'keeper' | 'misc'. opponent_stats=True nicht erlaubt fuer 'schedule' (ValueError). team filtert auf bestimmte Teams (standardisierte Namen). Index: (league, season, team, game). Achtung: laedt eine Matchlog-Seite PRO TEAM und Saison (18 Teams = 18 Requests); Matchlogs enthalten alle Wettbewerbe (all_comps), Nicht-Liga-Spiele werden am Ende weggefiltert.`

Schussstatistik je Team und Spiel. Seit Opta-Entfernung ohne Dist, FK, xG, npxG.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | Index | Kanonische Liga-ID (z.B. 'GER-Bundesliga'), Index-Level |
| `season` | Index | Saison-Code, Multi-Jahr-Format z.B. '2425', Index-Level |
| `team` | Index | Standardisierter Teamname (via teamname_replacements.json), Index-Level |
| `game` | Index | Match-ID 'YYYY-MM-DD Heim-Gast', Index-Level |
| `date` | datetime64[us] | Spieldatum |
| `round` | string | Wettbewerbsrunde (z.B. 'Matchweek 5', 'Final') |
| `day` | string | Wochentag (Kuerzel) |
| `venue` | string | read_schedule: Stadion; Matchlogs: 'Home'/'Away'/'Neutral' |
| `result` | string | Ergebnis aus Teamsicht: W/D/L |
| `GF` | Int64 | Erzielte Tore (Goals For); bei Elfmeterschiessen Format '2 (4)' |
| `GA` | Int64 | Gegentore (Goals Against) |
| `opponent` | string | Gegner (standardisiert) |
| `Standard/Gls` | Int64 | Tore |
| `Standard/Sh` | Int64 | Torschuesse gesamt (ohne Elfmeter) |
| `Standard/SoT` | Int64 | Schuesse aufs Tor (ohne Elfmeter) |
| `Standard/SoT%` | Float64 | Anteil Schuesse aufs Tor in Prozent |
| `Standard/G/Sh` | Float64 | Tore pro Schuss |
| `Standard/G/SoT` | Float64 | Tore pro Schuss aufs Tor |
| `Standard/PK` | Int64 | Verwandelte Elfmeter |
| `Standard/PKatt` | Int64 | Elfmeterversuche |
| `time` | str | Anstosszeit (lokale Zeit des Austragungsorts) |
| `match_report` | str | URL-Pfad zum Match-Report; None wenn noch kein Report existiert |

#### `read_team_match_stats(stat_type='keeper')`

Signatur: `read_team_match_stats(stat_type: str = 'schedule', opponent_stats: bool = False, team: str | list[str] | None = None, force_cache: bool = False) -> pd.DataFrame. Erlaubte stat_type: 'schedule' | 'shooting' | 'keeper' | 'misc'. opponent_stats=True nicht erlaubt fuer 'schedule' (ValueError). team filtert auf bestimmte Teams (standardisierte Namen). Index: (league, season, team, game). Achtung: laedt eine Matchlog-Seite PRO TEAM und Saison (18 Teams = 18 Requests); Matchlogs enthalten alle Wettbewerbe (all_comps), Nicht-Liga-Spiele werden am Ende weggefiltert.`

Torwartstatistik je Team und Spiel (Matchlog /matchlogs/all_comps/keeper). Spaltenliste abgeleitet aus der Saison-Keeper-Tabellenstruktur plus Matchlog-Rahmenspalten; seit Opta-Entfernung ohne PSxG-Gruppe.

Probe: nicht getestet. Detail: Kein Cache vorhanden, Request-Budget war ausgeschoepft. Struktur folgt dem verifizierten Muster der anderen Matchlogs.

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | Index | Kanonische Liga-ID (z.B. 'GER-Bundesliga'), Index-Level |
| `season` | Index | Saison-Code, Multi-Jahr-Format z.B. '2425', Index-Level |
| `team` | Index | Standardisierter Teamname (via teamname_replacements.json), Index-Level |
| `game` | Index | Match-ID 'YYYY-MM-DD Heim-Gast', Index-Level |
| `date` | datetime64[us] | Spieldatum |
| `time` | str | Anstosszeit (lokale Zeit des Austragungsorts) |
| `round` | string | Wettbewerbsrunde (z.B. 'Matchweek 5', 'Final') |
| `day` | string | Wochentag (Kuerzel) |
| `venue` | string | read_schedule: Stadion; Matchlogs: 'Home'/'Away'/'Neutral' |
| `result` | string | Ergebnis aus Teamsicht: W/D/L |
| `GF` | Int64 | Erzielte Tore (Goals For); bei Elfmeterschiessen Format '2 (4)' |
| `GA` | Int64 | Gegentore (Goals Against) |
| `opponent` | string | Gegner (standardisiert) |
| `Performance/SoTA` | Int64 | Gegnerische Schuesse aufs Tor |
| `Performance/GA` | Int64 | Gegentore |
| `Performance/Saves` | Int64 | Paraden |
| `Performance/Save%` | Float64 | Paradenquote in Prozent |
| `Performance/CS` | Int64 | Spiele ohne Gegentor (Clean Sheets) |
| `Penalty Kicks/PKatt` | Int64 | Elfmeter gegen (Versuche) |
| `Penalty Kicks/PKA` | Int64 | Elfmeter-Gegentore |
| `Penalty Kicks/PKsv` | Int64 | Gehaltene Elfmeter |
| `Penalty Kicks/PKm` | Int64 | Vom Gegner verschossene Elfmeter (kein Tor, keine Parade) |
| `match_report` | str | URL-Pfad zum Match-Report; None wenn noch kein Report existiert |

#### `read_team_match_stats(stat_type='misc')`

Signatur: `read_team_match_stats(stat_type: str = 'schedule', opponent_stats: bool = False, team: str | list[str] | None = None, force_cache: bool = False) -> pd.DataFrame. Erlaubte stat_type: 'schedule' | 'shooting' | 'keeper' | 'misc'. opponent_stats=True nicht erlaubt fuer 'schedule' (ValueError). team filtert auf bestimmte Teams (standardisierte Namen). Index: (league, season, team, game). Achtung: laedt eine Matchlog-Seite PRO TEAM und Saison (18 Teams = 18 Requests); Matchlogs enthalten alle Wettbewerbe (all_comps), Nicht-Liga-Spiele werden am Ende weggefiltert.`

Sonstige Statistik je Team und Spiel (Karten, Fouls, Abseits, Flanken, Interceptions, Tacklings, Elfmeter, Eigentore). Spaltenliste abgeleitet aus der verifizierten Saison-Misc-Tabelle plus Matchlog-Rahmenspalten; seit Opta-Entfernung ohne Recov und Aerial Duels.

Probe: nicht getestet. Detail: Kein Cache vorhanden, Request-Budget war ausgeschoepft. Struktur folgt dem verifizierten Muster der anderen Matchlogs.

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | Index | Kanonische Liga-ID (z.B. 'GER-Bundesliga'), Index-Level |
| `season` | Index | Saison-Code, Multi-Jahr-Format z.B. '2425', Index-Level |
| `team` | Index | Standardisierter Teamname (via teamname_replacements.json), Index-Level |
| `game` | Index | Match-ID 'YYYY-MM-DD Heim-Gast', Index-Level |
| `date` | datetime64[us] | Spieldatum |
| `time` | str | Anstosszeit (lokale Zeit des Austragungsorts) |
| `round` | string | Wettbewerbsrunde (z.B. 'Matchweek 5', 'Final') |
| `day` | string | Wochentag (Kuerzel) |
| `venue` | string | read_schedule: Stadion; Matchlogs: 'Home'/'Away'/'Neutral' |
| `result` | string | Ergebnis aus Teamsicht: W/D/L |
| `GF` | Int64 | Erzielte Tore (Goals For); bei Elfmeterschiessen Format '2 (4)' |
| `GA` | Int64 | Gegentore (Goals Against) |
| `opponent` | string | Gegner (standardisiert) |
| `Performance/CrdY` | Int64 | Gelbe Karten |
| `Performance/CrdR` | Int64 | Rote Karten |
| `Performance/2CrdY` | Int64 | Gelb-Rote Karten |
| `Performance/Fls` | Int64 | Begangene Fouls |
| `Performance/Fld` | Int64 | Gefoult worden |
| `Performance/Off` | Int64 | Abseitsstellungen |
| `Performance/Crs` | Int64 | Flanken |
| `Performance/Int` | Int64 | Abgefangene Baelle (Interceptions) |
| `Performance/TklW` | Int64 | Gewonnene Tacklings (Ballgewinn) |
| `Performance/PKwon` | Int64 | Herausgeholte Elfmeter |
| `Performance/PKcon` | Int64 | Verursachte Elfmeter |
| `Performance/OG` | Int64 | Eigentore |
| `match_report` | str | URL-Pfad zum Match-Report; None wenn noch kein Report existiert |

#### `read_player_season_stats(stat_type='standard')`

Signatur: `read_player_season_stats(stat_type: str = 'standard') -> pd.DataFrame. Erlaubte stat_type: 'standard' | 'keeper' | 'shooting' | 'playing_time' | 'misc'. Index: (league, season, team, player). Eine Seite pro Liga+Saison (bei 'Big 5 European Leagues Combined' eine Seite fuer alle 5 Ligen).`

Spieler-Saisonstatistik Standard: Spielzeit, Tore, Assists, Karten, Per-90-Werte. Seit Opta-Entfernung ohne Expected-Gruppe (xG, npxG, xAG) und Progression-Gruppe (PrgC, PrgP, PrgR).

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | Index | Kanonische Liga-ID (z.B. 'GER-Bundesliga'), Index-Level |
| `season` | Index | Saison-Code, Multi-Jahr-Format z.B. '2425', Index-Level |
| `team` | Index | Standardisierter Teamname (via teamname_replacements.json), Index-Level |
| `player` | Index | Spielername, Index-Level |
| `nation` | string | Nationalitaet als Laendercode (z.B. 'GER'); bei Nationalteam-Turnieren aus Teamname abgeleitet |
| `pos` | string | Position(en): GK, DF, MF, FW, kommasepariert bei Mehrfachpositionen |
| `age` | Int64 | Alter am Saisonstichtag (Season-Stats: Jahre als Int; Match-Stats: 'Jahre-Tage' als String) |
| `born` | Int64 | Geburtsjahr |
| `Playing Time/MP` | Int64 | Spiele (Matches Played) |
| `Playing Time/Starts` | Int64 | Startelf-Einsaetze |
| `Playing Time/Min` | Int64 | Einsatzminuten gesamt |
| `Playing Time/90s` | Float64 | Einsatzminuten geteilt durch 90 (Anzahl volle Spiele) |
| `Performance/Gls` | Int64 | Tore |
| `Performance/Ast` | Int64 | Vorlagen (Assists) |
| `Performance/G+A` | Int64 | Tore plus Assists |
| `Performance/G-PK` | Int64 | Tore ohne Elfmetertore |
| `Performance/PK` | Int64 | Verwandelte Elfmeter |
| `Performance/PKatt` | Int64 | Elfmeterversuche |
| `Performance/CrdY` | Int64 | Gelbe Karten |
| `Performance/CrdR` | Int64 | Rote Karten |
| `Per 90 Minutes/Gls` | Float64 | Tore pro 90 Minuten |
| `Per 90 Minutes/Ast` | Float64 | Assists pro 90 Minuten |
| `Per 90 Minutes/G+A` | Float64 | Tore+Assists pro 90 Minuten |
| `Per 90 Minutes/G-PK` | Float64 | Tore ohne Elfmeter pro 90 Minuten |
| `Per 90 Minutes/G+A-PK` | Float64 | Tore+Assists ohne Elfmeter pro 90 Minuten |

#### `read_player_season_stats(stat_type='keeper')`

Signatur: `read_player_season_stats(stat_type: str = 'standard') -> pd.DataFrame. Erlaubte stat_type: 'standard' | 'keeper' | 'shooting' | 'playing_time' | 'misc'. Index: (league, season, team, player). Eine Seite pro Liga+Saison (bei 'Big 5 European Leagues Combined' eine Seite fuer alle 5 Ligen).`

Spieler-Torwartstatistik der Saison (nur Torhueter). Live verifiziert am 2026-07-10.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | Index | Kanonische Liga-ID (z.B. 'GER-Bundesliga'), Index-Level |
| `season` | Index | Saison-Code, Multi-Jahr-Format z.B. '2425', Index-Level |
| `team` | Index | Standardisierter Teamname (via teamname_replacements.json), Index-Level |
| `player` | Index | Spielername, Index-Level |
| `nation` | string | Nationalitaet als Laendercode (z.B. 'GER'); bei Nationalteam-Turnieren aus Teamname abgeleitet |
| `pos` | string | Position(en): GK, DF, MF, FW, kommasepariert bei Mehrfachpositionen |
| `age` | Int64 | Alter am Saisonstichtag (Season-Stats: Jahre als Int; Match-Stats: 'Jahre-Tage' als String) |
| `born` | Int64 | Geburtsjahr |
| `Playing Time/MP` | Int64 | Spiele (Matches Played) |
| `Playing Time/Starts` | Int64 | Startelf-Einsaetze |
| `Playing Time/Min` | Int64 | Einsatzminuten gesamt |
| `Playing Time/90s` | Float64 | Einsatzminuten geteilt durch 90 (Anzahl volle Spiele) |
| `Performance/GA` | Int64 | Gegentore |
| `Performance/GA90` | Float64 | Gegentore pro 90 Minuten |
| `Performance/SoTA` | Int64 | Gegnerische Schuesse aufs Tor |
| `Performance/Saves` | Int64 | Paraden |
| `Performance/Save%` | Float64 | Paradenquote in Prozent |
| `Performance/W` | Int64 | Siege |
| `Performance/D` | Int64 | Unentschieden |
| `Performance/L` | Int64 | Niederlagen |
| `Performance/CS` | Int64 | Spiele ohne Gegentor (Clean Sheets) |
| `Performance/CS%` | Float64 | Clean-Sheet-Quote in Prozent |
| `Penalty Kicks/PKatt` | Int64 | Elfmeter gegen (Versuche) |
| `Penalty Kicks/PKA` | Int64 | Elfmeter-Gegentore |
| `Penalty Kicks/PKsv` | Int64 | Gehaltene Elfmeter |
| `Penalty Kicks/PKm` | Int64 | Vom Gegner verschossene Elfmeter (kein Tor, keine Parade) |
| `Penalty Kicks/Save%` | Float64 | Elfmeter-Paradenquote in Prozent |

#### `read_player_season_stats(stat_type='shooting')`

Signatur: `read_player_season_stats(stat_type: str = 'standard') -> pd.DataFrame. Erlaubte stat_type: 'standard' | 'keeper' | 'shooting' | 'playing_time' | 'misc'. Index: (league, season, team, player). Eine Seite pro Liga+Saison (bei 'Big 5 European Leagues Combined' eine Seite fuer alle 5 Ligen).`

Spieler-Schussstatistik der Saison. Live verifiziert am 2026-07-10. Seit Opta-Entfernung ohne Dist, FK, xG, npxG, npxG/Sh, G-xG, np:G-xG.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | Index | Kanonische Liga-ID (z.B. 'GER-Bundesliga'), Index-Level |
| `season` | Index | Saison-Code, Multi-Jahr-Format z.B. '2425', Index-Level |
| `team` | Index | Standardisierter Teamname (via teamname_replacements.json), Index-Level |
| `player` | Index | Spielername, Index-Level |
| `nation` | string | Nationalitaet als Laendercode (z.B. 'GER'); bei Nationalteam-Turnieren aus Teamname abgeleitet |
| `pos` | string | Position(en): GK, DF, MF, FW, kommasepariert bei Mehrfachpositionen |
| `age` | Int64 | Alter am Saisonstichtag (Season-Stats: Jahre als Int; Match-Stats: 'Jahre-Tage' als String) |
| `born` | Int64 | Geburtsjahr |
| `90s` | Float64 | Einsatzminuten geteilt durch 90 |
| `Standard/Gls` | Int64 | Tore |
| `Standard/Sh` | Int64 | Torschuesse gesamt (ohne Elfmeter) |
| `Standard/SoT` | Int64 | Schuesse aufs Tor (ohne Elfmeter) |
| `Standard/SoT%` | Float64 | Anteil Schuesse aufs Tor in Prozent |
| `Standard/Sh/90` | Float64 | Schuesse pro 90 Minuten |
| `Standard/SoT/90` | Float64 | Schuesse aufs Tor pro 90 Minuten |
| `Standard/G/Sh` | Float64 | Tore pro Schuss |
| `Standard/G/SoT` | Float64 | Tore pro Schuss aufs Tor |
| `Standard/PK` | Int64 | Verwandelte Elfmeter |
| `Standard/PKatt` | Int64 | Elfmeterversuche |

#### `read_player_season_stats(stat_type='playing_time')`

Signatur: `read_player_season_stats(stat_type: str = 'standard') -> pd.DataFrame. Erlaubte stat_type: 'standard' | 'keeper' | 'shooting' | 'playing_time' | 'misc'. Index: (league, season, team, player). Eine Seite pro Liga+Saison (bei 'Big 5 European Leagues Combined' eine Seite fuer alle 5 Ligen).`

Spieler-Einsatzzeitstatistik der Saison. Spaltenliste abgeleitet aus der verifizierten Squad-playing_time-Tabelle plus Spieler-Metadaten und On-Off; nicht direkt geprobt.

Probe: nicht getestet. Detail: Request-Budget war ausgeschoepft. Struktur folgt dem verifizierten Muster von standard/shooting/keeper (Squad-Spaltengruppen + nation/pos/age/born).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | Index | Kanonische Liga-ID (z.B. 'GER-Bundesliga'), Index-Level |
| `season` | Index | Saison-Code, Multi-Jahr-Format z.B. '2425', Index-Level |
| `team` | Index | Standardisierter Teamname (via teamname_replacements.json), Index-Level |
| `player` | Index | Spielername, Index-Level |
| `nation` | string | Nationalitaet als Laendercode (z.B. 'GER'); bei Nationalteam-Turnieren aus Teamname abgeleitet |
| `pos` | string | Position(en): GK, DF, MF, FW, kommasepariert bei Mehrfachpositionen |
| `age` | Int64 | Alter am Saisonstichtag (Season-Stats: Jahre als Int; Match-Stats: 'Jahre-Tage' als String) |
| `born` | Int64 | Geburtsjahr |
| `Playing Time/MP` | Int64 | Spiele (Matches Played) |
| `Playing Time/Min` | Int64 | Einsatzminuten gesamt |
| `Playing Time/Mn/MP` | Int64 | Minuten pro ausgetragenem Spiel |
| `Playing Time/Min%` | Float64 | Anteil der moeglichen Team-Minuten in Prozent |
| `Playing Time/90s` | Float64 | Einsatzminuten geteilt durch 90 (Anzahl volle Spiele) |
| `Starts/Starts` | Int64 | Startelf-Einsaetze |
| `Starts/Mn/Start` | Int64 | Minuten pro Startelf-Einsatz |
| `Starts/Compl` | Int64 | Komplett durchgespielte Spiele |
| `Subs/Subs` | Int64 | Einwechslungen |
| `Subs/Mn/Sub` | Int64 | Minuten pro Einwechslung |
| `Subs/unSub` | Int64 | Spiele im Kader ohne Einwechslung |
| `Team Success/PPM` | Float64 | Punkte pro Spiel (bei Anwesenheit des Spielers auf dem Feld) |
| `Team Success/onG` | Int64 | Team-Tore waehrend der Spieler auf dem Feld stand |
| `Team Success/onGA` | Int64 | Team-Gegentore waehrend der Spieler auf dem Feld stand |
| `Team Success/+/-` | Int64 | Tordifferenz bei Anwesenheit (onG minus onGA) |
| `Team Success/+/-90` | Float64 | Tordifferenz bei Anwesenheit pro 90 Minuten |
| `Team Success/On-Off` | Float64 | Differenz +/-90 bei Anwesenheit vs. Abwesenheit des Spielers |

#### `read_player_season_stats(stat_type='misc')`

Signatur: `read_player_season_stats(stat_type: str = 'standard') -> pd.DataFrame. Erlaubte stat_type: 'standard' | 'keeper' | 'shooting' | 'playing_time' | 'misc'. Index: (league, season, team, player). Eine Seite pro Liga+Saison (bei 'Big 5 European Leagues Combined' eine Seite fuer alle 5 Ligen).`

Spieler-Sonstiges der Saison (Karten, Fouls, Abseits, Flanken, Interceptions, Tacklings, Elfmeter, Eigentore). Spaltenliste abgeleitet aus der verifizierten Squad-misc-Tabelle plus Spieler-Metadaten; nicht direkt geprobt. Seit Opta-Entfernung ohne Recov und Aerial Duels.

Probe: nicht getestet. Detail: Request-Budget war ausgeschoepft. Struktur folgt dem verifizierten Muster der anderen Spieler-Saisontabellen.

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | Index | Kanonische Liga-ID (z.B. 'GER-Bundesliga'), Index-Level |
| `season` | Index | Saison-Code, Multi-Jahr-Format z.B. '2425', Index-Level |
| `team` | Index | Standardisierter Teamname (via teamname_replacements.json), Index-Level |
| `player` | Index | Spielername, Index-Level |
| `nation` | string | Nationalitaet als Laendercode (z.B. 'GER'); bei Nationalteam-Turnieren aus Teamname abgeleitet |
| `pos` | string | Position(en): GK, DF, MF, FW, kommasepariert bei Mehrfachpositionen |
| `age` | Int64 | Alter am Saisonstichtag (Season-Stats: Jahre als Int; Match-Stats: 'Jahre-Tage' als String) |
| `born` | Int64 | Geburtsjahr |
| `90s` | Float64 | Einsatzminuten geteilt durch 90 |
| `Performance/CrdY` | Int64 | Gelbe Karten |
| `Performance/CrdR` | Int64 | Rote Karten |
| `Performance/2CrdY` | Int64 | Gelb-Rote Karten |
| `Performance/Fls` | Int64 | Begangene Fouls |
| `Performance/Fld` | Int64 | Gefoult worden |
| `Performance/Off` | Int64 | Abseitsstellungen |
| `Performance/Crs` | Int64 | Flanken |
| `Performance/Int` | Int64 | Abgefangene Baelle (Interceptions) |
| `Performance/TklW` | Int64 | Gewonnene Tacklings (Ballgewinn) |
| `Performance/PKwon` | Int64 | Herausgeholte Elfmeter |
| `Performance/PKcon` | Int64 | Verursachte Elfmeter |
| `Performance/OG` | Int64 | Eigentore |

#### `read_schedule`

Signatur: `read_schedule(force_cache: bool = False) -> pd.DataFrame`

Spielplan inkl. Ergebnisse fuer die gewaehlten Ligen und Saisons ('Scores & Fixtures'-Seite). Liefert game_id (FBref-Match-Hash) als Schluessel fuer read_player_match_stats/read_lineup/read_events. Bei laufender Saison wird der Cache standardmaessig ignoriert (force_cache=True erzwingt Cache). Seit Opta-Entfernung ohne home_xg/away_xg. Index: (league, season, game).

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | Index | Kanonische Liga-ID (z.B. 'GER-Bundesliga'), Index-Level |
| `season` | Index | Saison-Code, Multi-Jahr-Format z.B. '2425', Index-Level |
| `game` | Index | Match-ID 'YYYY-MM-DD Heim-Gast', Index-Level |
| `round` | string | Wettbewerbsrunde (z.B. 'Matchweek 5', 'Final') |
| `week` | Int64 | Spieltag-Nummer |
| `day` | string | Wochentag (Kuerzel) |
| `date` | datetime64[us] | Spieldatum |
| `time` | string | Anstosszeit (lokale Zeit des Austragungsorts) |
| `home_team` | string | Heimteam (standardisiert) |
| `score` | string | Endstand als String, z.B. '2-1'; leer bei zukuenftigen Spielen |
| `away_team` | string | Auswaertsteam (standardisiert) |
| `attendance` | Int64 | Zuschauerzahl |
| `venue` | string | read_schedule: Stadion; Matchlogs: 'Home'/'Away'/'Neutral' |
| `referee` | string | Schiedsrichter |
| `match_report` | str | URL-Pfad zum Match-Report; None wenn noch kein Report existiert |
| `notes` | string | Anmerkungen (z.B. 'Match Suspended', Wertungen) |
| `game_id` | object | FBref-Match-Hash (8 Hex-Zeichen), Schluessel fuer match_id-Parameter |

#### `read_player_match_stats(stat_type='summary')`

Signatur: `read_player_match_stats(stat_type: str = 'summary', match_id: str | list[str] | None = None, force_cache: bool = False) -> pd.DataFrame. Erlaubte stat_type: 'summary' | 'keepers'. match_id = FBref-Match-Hash(es) aus read_schedule.game_id; None = ALLE Spiele der Auswahl (1 Request pro Spiel!). Index: (league, season, game, team, player).`

Spielerstatistik pro Spiel (Match-Report-Tabelle stats_{team_id}_summary): Tore, Schuesse, Karten, Fouls, Abseits, Flanken, Tacklings, Interceptions, Elfmeter. Seit Opta-Entfernung ohne Expected- (xG, npxG, xAG), SCA/GCA-, Passes- (Cmp, Att, Cmp%, PrgP), Carries- und Take-Ons-Gruppen sowie ohne Touches.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | Index | Kanonische Liga-ID (z.B. 'GER-Bundesliga'), Index-Level |
| `season` | Index | Saison-Code, Multi-Jahr-Format z.B. '2425', Index-Level |
| `game` | Index | Match-ID 'YYYY-MM-DD Heim-Gast', Index-Level |
| `team` | Index | Standardisierter Teamname (via teamname_replacements.json), Index-Level |
| `player` | Index | Spielername, Index-Level |
| `jersey_number` | Int64 | Rueckennummer |
| `nation` | string | Nationalitaet als Laendercode (z.B. 'GER'); bei Nationalteam-Turnieren aus Teamname abgeleitet |
| `pos` | string | Position(en): GK, DF, MF, FW, kommasepariert bei Mehrfachpositionen |
| `age` | string | Alter am Saisonstichtag (Season-Stats: Jahre als Int; Match-Stats: 'Jahre-Tage' als String) |
| `min` | Int64 | Einsatzminuten im Spiel |
| `Performance/Gls` | Int64 | Tore |
| `Performance/Ast` | Int64 | Vorlagen (Assists) |
| `Performance/PK` | Int64 | Verwandelte Elfmeter |
| `Performance/PKatt` | Int64 | Elfmeterversuche |
| `Performance/Sh` | Int64 | Torschuesse gesamt (ohne Elfmeter) |
| `Performance/SoT` | Int64 | Schuesse aufs Tor |
| `Performance/CrdY` | Int64 | Gelbe Karten |
| `Performance/CrdR` | Int64 | Rote Karten |
| `Performance/Fls` | Int64 | Begangene Fouls |
| `Performance/Fld` | Int64 | Gefoult worden |
| `Performance/Off` | Int64 | Abseitsstellungen |
| `Performance/Crs` | Int64 | Flanken |
| `Performance/TklW` | Int64 | Gewonnene Tacklings (Ballgewinn) |
| `Performance/Int` | Int64 | Abgefangene Baelle (Interceptions) |
| `Performance/OG` | Int64 | Eigentore |
| `Performance/PKwon` | Int64 | Herausgeholte Elfmeter |
| `Performance/PKcon` | Int64 | Verursachte Elfmeter |
| `game_id` | str | FBref-Match-Hash (8 Hex-Zeichen), Schluessel fuer match_id-Parameter |

#### `read_player_match_stats(stat_type='keepers')`

Signatur: `read_player_match_stats(stat_type: str = 'summary', match_id: str | list[str] | None = None, force_cache: bool = False) -> pd.DataFrame. Erlaubte stat_type: 'summary' | 'keepers'. match_id = FBref-Match-Hash(es) aus read_schedule.game_id; None = ALLE Spiele der Auswahl (1 Request pro Spiel!). Index: (league, season, game, team, player).`

Torwartstatistik pro Spiel (Tabelle keeper_stats_{team_id}). Seit Opta-Entfernung ohne PSxG, Launched-, Passes-, Goal Kicks-, Crosses- und Sweeper-Gruppen.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | Index | Kanonische Liga-ID (z.B. 'GER-Bundesliga'), Index-Level |
| `season` | Index | Saison-Code, Multi-Jahr-Format z.B. '2425', Index-Level |
| `game` | Index | Match-ID 'YYYY-MM-DD Heim-Gast', Index-Level |
| `team` | Index | Standardisierter Teamname (via teamname_replacements.json), Index-Level |
| `player` | Index | Spielername, Index-Level |
| `nation` | string | Nationalitaet als Laendercode (z.B. 'GER'); bei Nationalteam-Turnieren aus Teamname abgeleitet |
| `age` | string | Alter am Saisonstichtag (Season-Stats: Jahre als Int; Match-Stats: 'Jahre-Tage' als String) |
| `min` | Int64 | Einsatzminuten im Spiel |
| `Shot Stopping/SoTA` | Int64 | Gegnerische Schuesse aufs Tor |
| `Shot Stopping/GA` | Int64 | Gegentore |
| `Shot Stopping/Saves` | Int64 | Paraden |
| `Shot Stopping/Save%` | Float64 | Paradenquote in Prozent |
| `game_id` | str | FBref-Match-Hash (8 Hex-Zeichen), Schluessel fuer match_id-Parameter |

#### `read_lineup`

Signatur: `read_lineup(match_id: str | list[str] | None = None, force_cache: bool = False) -> pd.DataFrame`

Aufstellungen (Startelf + Bank) je Spiel, angereichert mit Position und Einsatzminuten aus der Summary-Tabelle. match_id=None laedt ALLE Spiele der Auswahl. Index: (league, season, game).

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | Index | Kanonische Liga-ID (z.B. 'GER-Bundesliga'), Index-Level |
| `season` | Index | Saison-Code, Multi-Jahr-Format z.B. '2425', Index-Level |
| `game` | Index | Match-ID 'YYYY-MM-DD Heim-Gast', Index-Level |
| `jersey_number` | Int64 | Rueckennummer |
| `player` | string | Spielername, Index-Level |
| `team` | str | Standardisierter Teamname (via teamname_replacements.json), Index-Level |
| `is_starter` | object | True = Startelf, False = Bank |
| `position` | string | Position im Spiel (aus Match-Summary-Tabelle) |
| `minutes_played` | Int64 | Einsatzminuten (0 fuer nicht eingewechselte Bankspieler) |

#### `read_events`

Signatur: `read_events(match_id: str | list[str] | None = None, force_cache: bool = False) -> pd.DataFrame`

Match-Events (Tore, Karten, Wechsel, verschossene Elfmeter) mit Minute, Spielstand und beteiligten Spielern aus dem Match-Report. match_id=None laedt ALLE Spiele der Auswahl. Index: (league, season, game).

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | Index | Kanonische Liga-ID (z.B. 'GER-Bundesliga'), Index-Level |
| `season` | Index | Saison-Code, Multi-Jahr-Format z.B. '2425', Index-Level |
| `game` | Index | Match-ID 'YYYY-MM-DD Heim-Gast', Index-Level |
| `team` | str | Standardisierter Teamname (via teamname_replacements.json), Index-Level |
| `minute` | str | Spielminute als String, inkl. Nachspielzeit-Format '45+2' |
| `score` | str | Endstand als String, z.B. '2-1'; leer bei zukuenftigen Spielen |
| `player1` | str | Hauptakteur des Events (Torschuetze, verwarnter Spieler, eingewechselter Spieler) |
| `player2` | str | Zweitakteur: Assistgeber bei Toren, ausgewechselter Spieler bei Wechseln, sonst None |
| `event_type` | str | Event-Typ (FBref-CSS-Klasse), live beobachtet: goal, penalty_miss, substitute_in, yellow_card; weitere bekannte Klassen: own_goal, penalty_goal, red_card, yellow_red_card |

### Bekannte Bugs und Fallstricke

- **Problem:** Cloudflare blockt alle Nicht-Browser-Zugriffe auf fbref.com (403/Challenge). Aeltere soccerdata-Versionen (<1.9.0) mit tls_requests scheitern komplett.
  - **Fix:** soccerdata >= 1.9.0 verwenden (Release 2026-04-12): BaseSeleniumReader mit SeleniumBase uc=True. Chrome muss installiert sein (hier: /usr/bin/google-chrome, via path_to_browser uebergeben). headless=True funktioniert; bei Blocks headless=False versuchen.
  - Issue: https://github.com/probberechts/soccerdata/pull/928
- **Problem:** FBref hat am 2026-01-20 saemtliche Opta/StatsPerform-Advanced-Stats entfernt (Vertragskuendigung durch Stats Perform). Entfallen sind ALLE xG/xA/npxG-Werte, Progression, SCA/GCA, Pass-, Passtypen-, Defense-, Possession-Tabellen, erweiterte Torwartstatistik (PSxG etc.), Shot-Events, Aerial Duels und Recoveries.
  - **Fix:** Kein Fix moeglich, Daten sind auf FBref dauerhaft weg (auch fuer historische Saisons). soccerdata master/1.9.0 hat entsprechend entfernt: read_shot_events() (Methode komplett geloescht); stat_types 'keeper_adv', 'passing', 'passing_types', 'goal_shot_creation', 'defense', 'possession' bei read_team_season_stats und read_player_season_stats; dieselben bei read_team_match_stats; 'passing', 'passing_types', 'defense', 'possession', 'misc' bei read_player_match_stats (dort bleiben nur 'summary' und 'keepers'). Am gecachten Match-Report verifiziert: Match-Seiten enthalten nur noch stats_{team}_summary und keeper_stats_{team}, keine shots_all-Tabelle mehr. Fuer xG/Advanced-Daten auf Understat (xG), Sofascore oder WhoScored (Events) ausweichen.
  - Issue: https://www.sports-reference.com/blog/2026/01/statsperform-data-removed-from-fbref/
- **Problem:** Sperre bei mehr als 10 Requests/Minute: HTTP 429, danach bis zu 24h IP-Jail.
  - **Fix:** Eingebautes 7s-Delay nicht verringern, Reader nicht parallel betreiben, Cache nutzen (kein no_cache=True fuer Massenabfragen). Bei Sperre: 24h warten, danach langsamer scrapen.
  - Issue: https://www.sports-reference.com/bot-traffic.html
- **Problem:** FBref prueft seit Anfang 2026 den Sec-CH-UA-Request-Header; Requests ohne ihn werden abgelehnt.
  - **Fix:** In 1.9.0 enthalten (FBREF_HEADERS mit sec-ch-ua fuer Chrome 138). Bei kuenftigen Blocks Header-Version an installierte Chrome-Version anpassen.
  - Issue: https://github.com/probberechts/soccerdata/pull/913
- **Problem:** Saison-Code '2021' ist mehrdeutig (2020/21 vs. 2021/22).
  - **Fix:** soccerdata warnt und interpretiert als 2020/21. Eindeutige Formate nutzen: '20-21' oder '2021-22'.
  - Issue: https://github.com/probberechts/soccerdata
- **Problem:** read_events sortiert nach 'minute' als String: lexikografische Ordnung, Nachspielzeit-Minuten ('45+2', '90+5') und Minuten >99 landen an falscher Position.
  - **Fix:** Nach dem Laden selbst sortieren: minute in (Basisminute, Zusatzminute) parsen, z.B. df.minute.str.split('+', expand=True).astype(float).
- **Problem:** Unterschiedliche Spaltensaetze zwischen Saisons/Ligen (aeltere Saisons haben weniger Spalten). _concat nimmt die Spalten des breitesten DataFrames, fehlende Werte werden None; dabei wird eine Warning ausgegeben.
  - **Fix:** Warnung beachten, None-Spalten in historischen Saisons einplanen; pro Saison validieren statt blind zu mergen.
- **Problem:** team-Parameter von read_team_match_stats matcht nur standardisierte bzw. FBref-Namen. Unbekannte Namen ergeben 'No data found for the given teams'.
  - **Fix:** Teamnamen aus read_team_season_stats()-Index verwenden oder Aliasse in ~/soccerdata/config/teamname_replacements.json pflegen.
- **Problem:** read_player_season_stats parst die Spielertabelle aus einem HTML-Kommentar (div_stats_{stat_type}); wenn FBref das Markup aendert oder der Browser den Kommentar materialisiert, bricht der XPath.
  - **Fix:** Aktuell (2026-07-10) funktionsfaehig, live verifiziert. Bei Fehlern soccerdata-Update pruefen.
- **Problem:** WSL-spezifisch in diesem Projekt: venv liegt auf /mnt/c (langsames 9p-Dateisystem); parallele pip/uv-Installationen anderer Prozesse machen Imports voruebergehend kaputt (ModuleNotFoundError numpy / pandas ohne __version__).
  - **Fix:** Nicht parallel in dieselbe venv installieren; bei Import-Fehlern kurz warten und erneut versuchen.

### Hinweise

- Verifikationsgrad: 14 Reader-Probes aus 2 Tage altem Cache (0 Requests) + 2 Live-Requests (player shooting/keeper, 7s Abstand, beide ok) + 4 direkte Tabellen-Parses. 4 stat_type-Varianten (team_match keeper/misc, player_season playing_time/misc) sind aus verifizierten Schwester-Tabellen abgeleitet und als 'nicht getestet' markiert.
- Spaltennamen: MultiIndex-Spalten sind hier als 'Gruppe/Spalte' notiert (z.B. 'Performance/Gls'); in pandas als Tupel ('Performance', 'Gls') adressieren. dtypes stammen aus convert_dtypes(): Int64/Float64 (nullable), string.
- Fuer die Top-5-Ligen leagues='Big 5 European Leagues Combined' nutzen: 1 Request pro Tabelle statt 5, plus 'league'-Spalte. Season-Codes sind dann immer Multi-Jahr ('2425').
- game_id-Workflow: erst read_schedule() -> Spalte game_id, dann gezielt read_player_match_stats/read_lineup/read_events(match_id=[...]) aufrufen, sonst wird JEDES Spiel der Auswahl geladen.
- GF/GA sind in Turnier-Matchlogs Strings mit Elfmeterschiessen-Notation '2 (4)'; in Liga-Matchlogs Int64.
- read_leagues()/read_seasons() eignen sich als billige Verfuegbarkeitspruefung (2 Requests) bevor grosse Scrapes gestartet werden.
- Erstinstanziierung startet immer einen Chrome-Prozess, auch wenn alles aus dem Cache kommt. fb._driver.quit() zum Aufraeumen.
- Aktuelle Saison: _is_complete() prueft season_end aus LEAGUE_DICT; unfertige Saisons werden bei read_schedule/read_team_match_stats immer neu geladen (Cache-Bypass).
- FBref bleibt nach dem Opta-Verlust die beste freie Quelle fuer klassische Stats, Spielplaene, Aufstellungen und Kaderdaten ueber 150+ Wettbewerbe; fuer xG/Advanced-Metriken Understat/Sofascore/WhoScored als Ergaenzung einplanen.

### Quellen

- https://github.com/probberechts/soccerdata
- https://raw.githubusercontent.com/probberechts/soccerdata/master/soccerdata/fbref.py
- https://soccerdata.readthedocs.io/en/latest/datasources/FBref.html
- https://github.com/probberechts/soccerdata/releases/tag/v1.9.0
- https://github.com/probberechts/soccerdata/pull/928
- https://github.com/probberechts/soccerdata/pull/913
- https://github.com/probberechts/soccerdata/pull/850
- https://www.sports-reference.com/bot-traffic.html
- https://www.sports-reference.com/429.html
- https://fbref.com/en/comps/
- https://ricardoheredia.substack.com/p/farewell-fbref-advanced-stats-when
- https://www.theixsports.com/the-ix-soccer/fbrefs-loss-advanced-stats-womens-soccer-data-accessibility/

## 2. Understat via soccerdata (sd.Understat)

Verifikationsgrad: **live**

### Status und Zugriff

**Status**

Funktioniert live (Probe am 2026-07-10 von dieser IP, soccerdata 1.9.0). Alle 7 Reader erfolgreich getestet mit GER-Bundesliga Saison 2023/24 und Match 23065 (Werder Bremen 0:4 Bayern). Requests-basiert ohne Browser, nutzt tls_requests (TLS-Fingerprint-Spoofing) gegen Cloudflare.

**Zugriff**

- **mechanik:** BaseRequestsReader mit tls_requests.Client (Go tls-client .so, spooft Browser-TLS-Fingerprint). Vor dem ersten API-Call holt _ensure_cookies() die Homepage https://understat.com für Session-Cookies. Alle Daten-Calls gehen an interne JSON-Endpoints mit Header 'X-Requested-With: XMLHttpRequest'.
- **endpoints:**
  - **/getStatData:** Liga/Saison/Monats-Aggregat aller Ligen, Basis fuer read_leagues und read_seasons
  - **/getLeagueData/{league_slug}/{season_id}:** dates (Spielplan), players (Spieler-Saisonstats), teams (Team-Match-Historie) einer Liga-Saison, Basis fuer read_schedule, read_team_match_stats, read_player_season_stats
  - **/getMatchData/{match_id}:** rosters (Spieler-Matchstats) und shots (Schuss-Events) eines Spiels, Basis fuer read_player_match_stats und read_shot_events
- **konstruktor:** Understat(leagues=None, seasons=None, proxy=None, no_cache=False, no_store=False, data_dir=~/soccerdata/data/Understat). leagues: str oder list soccerdata-Keys ('GER-Bundesliga', 'Big 5 European Leagues Combined' funktioniert nicht als Key, aber Liste der 5). seasons: '2023/2024', '23-24', 2324, int oder Liste. proxy: 'tor' | str | list[str] | callable.
- **caching:** Alle Responses werden als JSON unter data_dir gecacht (leagues.json, league_{id}_season_{id}.json, match_{id}.json). Abgeschlossene Saisons werden dauerhaft aus dem Cache bedient. Laufende Saison wird per Default immer frisch geholt, force_cache=True erzwingt Cache. Match-Daten (getMatchData) werden immer gecacht (fertige Spiele aendern sich nicht).

**Auth**

Keine. Kein Account, kein API-Key. Noetig sind nur Homepage-Cookies (macht die Library automatisch) und der XMLHttpRequest-Header.

### Rate Limits

Kein offizielles Limit dokumentiert. soccerdata setzt fuer Understat KEIN eingebautes Throttling (rate_limit=0, max_delay=0 in BaseReader). Cloudflare sitzt davor: Datacenter-/Cloud-IPs (Colab, AWS, GCP) werden geblockt (siehe bugs, Issue #905), Residential-IPs funktionieren. Request-Budget: read_schedule/read_team_match_stats/read_player_season_stats = 1 Request pro Liga+Saison (danach Cache). read_player_match_stats/read_shot_events OHNE match_id = 1 Request pro Spiel, d.h. ~306 (Bundesliga) bis ~380 (20er-Ligen) Requests pro Liga-Saison. Empfehlung: match_id-Filter nutzen, Voll-Saison-Shots nur einmal ziehen und Cache behalten, kleine Pausen selbst einbauen.

### Ligen-Abdeckung

Out of the box:

- ENG-Premier League (Understat-Slug: EPL)
- ESP-La Liga (Understat-Slug: La liga)
- ITA-Serie A (Understat-Slug: Serie A)
- GER-Bundesliga (Understat-Slug: Bundesliga)
- FRA-Ligue 1 (Understat-Slug: Ligue 1)

**Erweiterbarkeit**

Ja, aber nur um RFPL (Russische Premier Liga). understat.com fuehrt genau 6 Ligen: EPL, La liga, Bundesliga, Serie A, Ligue 1, RFPL. RFPL ist in soccerdatas Default-LEAGUE_DICT nicht enthalten, im Roh-Feed /getStatData aber vorhanden (live verifiziert, Saisons 2014-2025). Registrierung per ~/soccerdata/config/league_dict.json, z.B.: {"RUS-Premier League": {"Understat": "RFPL", "season_start": "Jul", "season_end": "May"}}. Weitere Ligen (2. Bundesliga, Eredivisie etc.) gibt es auf Understat NICHT.

### Saisontiefe

2014/15 bis 2025/26 (laufend), live verifiziert am 2026-07-10 fuer alle 6 Ligen inkl. RFPL. Keine Daten vor 2014/15. Saison-Index im DataFrame ist der MULTI_YEAR-Code, z.B. '2324' fuer 2023/24.

### Reader, Tabellen und Endpoints

#### `read_leagues`

Signatur: `read_leagues() -> pd.DataFrame`

Verfuegbare (und im Konstruktor ausgewaehlte) Ligen. Index: league. Gefiltert auf self.leagues, d.h. gibt nur die ausgewaehlten Ligen zurueck, nicht alle 6.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | str (Index) | soccerdata-Liga-Key, z.B. 'GER-Bundesliga' |
| `league_id` | string | Understat-interne Liga-ID (z.B. Bundesliga='3') |
| `url` | string | Liga-Seite, https://understat.com/league/{slug} |

#### `read_seasons`

Signatur: `read_seasons() -> pd.DataFrame`

Verfuegbare Liga-Saison-Kombinationen fuer die ausgewaehlten Ligen und Saisons. Index: (league, season).

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | str (Index) | soccerdata-Liga-Key |
| `season` | str (Index) | Saison-Code im Format 'YYzz', z.B. '2324' = 2023/24 |
| `league_id` | string | Understat-Liga-ID |
| `season_id` | Int64 | Startjahr der Saison als Zahl, z.B. 2023 |
| `url` | string | Liga-Saison-Seite, https://understat.com/league/{slug}/{jahr} |

#### `read_schedule`

Signatur: `read_schedule(include_matches_without_data: bool = True, force_cache: bool = False) -> pd.DataFrame`

Spielplan mit Ergebnis und Team-xG pro Spiel fuer alle ausgewaehlten Liga-Saisons. Index: (league, season, game). include_matches_without_data=False filtert Spiele ohne xG-Daten raus (noetig als Basis der Match-Reader). force_cache=True nutzt Cache auch fuer die laufende Saison. Live-Probe: 306 Zeilen fuer Bundesliga 2023/24.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | str (Index) | soccerdata-Liga-Key |
| `season` | str (Index) | Saison-Code, z.B. '2324' |
| `game` | str (Index) | Spiel-Key im Format 'YYYY-MM-DD Heim-Gast', z.B. '2023-08-18 Werder Bremen-Bayern Munich' |
| `league_id` | string | Understat-Liga-ID |
| `season_id` | Int64 | Startjahr der Saison |
| `game_id` | Int64 | Understat-Match-ID, Parameter fuer read_player_match_stats/read_shot_events und URL-Baustein |
| `date` | datetime64 | Anstoss (Datum + Uhrzeit) |
| `home_team_id` | Int64 | Understat-Team-ID Heim |
| `away_team_id` | Int64 | Understat-Team-ID Gast |
| `home_team` | string | Heimteam-Name (nach TEAMNAME_REPLACEMENTS normalisiert) |
| `away_team` | string | Gastteam-Name (normalisiert) |
| `home_team_code` | string | Kurzcode Heim, z.B. 'WER' |
| `away_team_code` | string | Kurzcode Gast, z.B. 'BAY' |
| `home_goals` | Int64 | Tore Heim |
| `away_goals` | Int64 | Tore Gast |
| `home_xg` | Float64 | Team-xG Heim (Understat-Modell, Summe aller Schuss-xG) |
| `away_xg` | Float64 | Team-xG Gast |
| `is_result` | boolean | True wenn Spiel beendet, False fuer zukuenftige Spiele |
| `has_data` | boolean | True wenn xG-Daten vorliegen (Basis fuer den include_matches_without_data-Filter) |
| `url` | string | https://understat.com/match/{game_id} |

#### `read_team_match_stats`

Signatur: `read_team_match_stats(force_cache: bool = False) -> pd.DataFrame`

Team-Statistiken pro Spiel (eine Zeile pro Spiel mit home_/away_-Spaltenpaaren) fuer alle ausgewaehlten Liga-Saisons. Kein zusaetzlicher Request gegenueber read_schedule (gleicher getLeagueData-Payload). Index: (league, season, game).

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | str (Index) | soccerdata-Liga-Key |
| `season` | str (Index) | Saison-Code |
| `game` | str (Index) | Spiel-Key 'YYYY-MM-DD Heim-Gast' |
| `league_id` | string | Understat-Liga-ID |
| `season_id` | Int64 | Startjahr der Saison |
| `game_id` | Int64 | Understat-Match-ID |
| `date` | datetime64 | Anstoss |
| `home_team_id` | Int64 | Team-ID Heim |
| `away_team_id` | Int64 | Team-ID Gast |
| `home_team` | string | Heimteam (normalisiert) |
| `away_team` | string | Gastteam (normalisiert) |
| `home_team_code` | string | Kurzcode Heim |
| `away_team_code` | string | Kurzcode Gast |
| `home_points` | Int64 | Punkte Heim aus diesem Spiel (0/1/3) |
| `home_expected_points` | Float64 | xPTS Heim: erwartete Punkte aus Simulation der Schuss-xG |
| `home_goals` | Int64 | Tore Heim |
| `home_xg` | Float64 | xG Heim |
| `home_np_xg` | Float64 | Non-Penalty-xG Heim (xG ohne Elfmeter, Elfmeter zaehlen fix ~0.76) |
| `home_np_xg_difference` | Float64 | npxGD Heim: npxG minus npxGA (eigene minus zugelassene Non-Penalty-xG) |
| `home_ppda` | Float64 | PPDA Heim: gegnerische Paesse pro eigener Defensivaktion im gegnerischen Feld-Drittelbereich, kleiner = intensiveres Pressing. Von soccerdata als ppda.att/ppda.def berechnet, NA wenn def=0 |
| `home_deep_completions` | Int64 | Deep Completions Heim: erfolgreiche Paesse (ohne Flanken) in die Zone ~20 Yards vor dem gegnerischen Tor |
| `away_points` | Int64 | Punkte Gast |
| `away_expected_points` | Float64 | xPTS Gast |
| `away_goals` | Int64 | Tore Gast |
| `away_xg` | Float64 | xG Gast |
| `away_np_xg` | Float64 | Non-Penalty-xG Gast |
| `away_np_xg_difference` | Float64 | npxGD Gast |
| `away_ppda` | Float64 | PPDA Gast |
| `away_deep_completions` | Int64 | Deep Completions Gast |

#### `read_player_season_stats`

Signatur: `read_player_season_stats(force_cache: bool = False) -> pd.DataFrame`

Spieler-Saisonstatistiken (alle Spieler mit Einsatzzeit) fuer die ausgewaehlten Liga-Saisons. Gleicher getLeagueData-Payload wie read_schedule, kein Extra-Request. Index: (league, season, team, player). Live-Probe: 494 Spieler fuer Bundesliga 2023/24. Achtung: bei Spielern mit mehreren Teams in einer Saison (Winterwechsel) wird nur das ERSTE gelistete Team uebernommen, die Stats bleiben aber die Saison-Gesamtwerte.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | str (Index) | soccerdata-Liga-Key |
| `season` | str (Index) | Saison-Code |
| `team` | str (Index) | Team (normalisiert). Bei Multi-Team-Saisons nur das erste Team |
| `player` | str (Index) | Spielername (HTML-unescaped) |
| `league_id` | string | Understat-Liga-ID |
| `season_id` | Int64 | Startjahr der Saison |
| `team_id` | Int64 | Understat-Team-ID |
| `player_id` | Int64 | Understat-Spieler-ID (stabil ueber Saisons/Ligen, Join-Key) |
| `position` | string | Aggregierter Positions-String der Saison, z.B. 'F M S' oder 'D M S' (F=Forward, M=Midfielder, D=Defender, GK=Goalkeeper, S=Substitute) |
| `matches` | Int64 | Anzahl Spiele mit Einsatz |
| `minutes` | Int64 | Einsatzminuten gesamt |
| `goals` | Int64 | Tore |
| `xg` | Float64 | Expected Goals gesamt (Understat-Modell) |
| `np_goals` | Int64 | Non-Penalty-Tore |
| `np_xg` | Float64 | Non-Penalty-xG (Elfmeter ausgenommen) |
| `assists` | Int64 | Assists |
| `xa` | Float64 | Expected Assists: Summe der xG aller Schuesse, die direkt aus Paessen des Spielers entstanden |
| `shots` | Int64 | Schuesse gesamt |
| `key_passes` | Int64 | Key Passes: Paesse, die direkt zu einem Schuss fuehrten |
| `yellow_cards` | Int64 | Gelbe Karten |
| `red_cards` | Int64 | Rote Karten |
| `xg_chain` | Float64 | xGChain: Summe der xG aller Ballbesitz-Sequenzen, an denen der Spieler beteiligt war (jede Beteiligung zaehlt die volle Sequenz-xG) |
| `xg_buildup` | Float64 | xGBuildup: wie xGChain, aber ohne Sequenzen, in denen der Spieler selbst den Schuss oder den Key Pass beisteuerte (misst reine Aufbau-Beteiligung) |

#### `read_player_match_stats`

Signatur: `read_player_match_stats(match_id: Optional[int | list[int]] = None) -> pd.DataFrame`

Spieler-Statistiken pro Spiel (Aufstellungen inkl. Einwechselspieler). Ohne match_id werden ALLE Spiele der ausgewaehlten Liga-Saisons geladen (1 Request pro Spiel!). Mit match_id nur die angegebenen Spiele. ValueError wenn match_id nicht im ausgewaehlten Zeitraum liegt. Index: (league, season, game, team, player). Live-Probe: 32 Zeilen fuer Match 23065.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | str (Index) | soccerdata-Liga-Key |
| `season` | str (Index) | Saison-Code |
| `game` | str (Index) | Spiel-Key |
| `team` | str (Index) | Team (normalisiert) |
| `player` | str (Index) | Spielername |
| `league_id` | string | Understat-Liga-ID |
| `season_id` | Int64 | Startjahr der Saison |
| `game_id` | Int64 | Understat-Match-ID |
| `team_id` | Int64 | Understat-Team-ID |
| `player_id` | Int64 | Understat-Spieler-ID |
| `position` | string | Position in diesem Spiel, z.B. 'GK', 'DC', 'AMC', 'Sub' |
| `position_id` | Int64 | positionOrder: numerische Sortierung der Position (Torwart klein, Sub gross) |
| `minutes` | Int64 | Einsatzminuten in diesem Spiel |
| `goals` | Int64 | Tore in diesem Spiel |
| `own_goals` | Int64 | Eigentore |
| `shots` | Int64 | Schuesse |
| `xg` | Float64 | xG des Spielers in diesem Spiel |
| `xg_chain` | Float64 | xGChain in diesem Spiel |
| `xg_buildup` | Float64 | xGBuildup in diesem Spiel |
| `assists` | Int64 | Assists |
| `xa` | Float64 | Expected Assists in diesem Spiel |
| `key_passes` | Int64 | Key Passes |
| `yellow_cards` | Int64 | Gelbe Karten (Feld heisst raw 'yellow_card') |
| `red_cards` | Int64 | Rote Karten (raw 'red_card') |

#### `read_shot_events`

Signatur: `read_shot_events(match_id: Optional[int | list[int]] = None) -> pd.DataFrame`

Alle Schuss-Events (jeder Schuss einzeln mit xG und Koordinaten). Ohne match_id ALLE Spiele der ausgewaehlten Liga-Saisons (1 Request pro Spiel!). Index: (league, season, game, team, player). Live-Probe: 31 Schuesse fuer Match 23065.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | str (Index) | soccerdata-Liga-Key |
| `season` | str (Index) | Saison-Code |
| `game` | str (Index) | Spiel-Key |
| `team` | str (Index) | Team des Schuetzen (normalisiert) |
| `player` | str (Index) | Schuetze |
| `league_id` | string | Understat-Liga-ID |
| `season_id` | Int64 | Startjahr der Saison |
| `game_id` | Int64 | Understat-Match-ID |
| `date` | datetime64 | Anstoss des Spiels |
| `shot_id` | Int64 | Understat-Schuss-ID (global eindeutig) |
| `team_id` | Int64 | Team-ID des Schuetzen |
| `player_id` | Int64 | Spieler-ID des Schuetzen |
| `assist_player_id` | Int64 | Spieler-ID des Vorlagengebers (NA wenn kein Assist oder Geber nicht im Roster-Mapping) |
| `assist_player` | string | Name des Vorlagengebers (NA wenn keiner) |
| `xg` | Float64 | xG dieses einzelnen Schusses (Understat-Modell, Elfmeter ~0.76) |
| `location_x` | Float64 | Schussposition X, normalisiert 0-1 als Anteil der Spielfeld-LAENGE. Angriffsrichtung vereinheitlicht: gegnerisches Tor liegt bei x=1, Mittellinie bei 0.5. Fuer Meter: x*105 (Standardpitch). Live beobachtete Range 0.68-0.945 |
| `location_y` | Float64 | Schussposition Y, normalisiert 0-1 als Anteil der Spielfeld-BREITE (0 und 1 = Seitenlinien, 0.5 = Tormitte). Fuer Meter: y*68. Live beobachtete Range 0.283-0.676 |
| `minute` | Int64 | Spielminute des Schusses |
| `body_part` | string | Koerperteil: 'Right Foot' \| 'Left Foot' \| 'Other'. BUG: raw 'Head' fehlt im Mapping und wird zu NA (siehe bugs) |
| `situation` | string | Spielsituation: 'Open Play' \| 'From Corner' \| 'Set Piece' \| 'Direct Freekick'. BUG: raw 'Penalty' fehlt im Mapping und wird zu NA (siehe bugs) |
| `result` | string | Ergebnis: 'Goal' \| 'Own Goal' \| 'Blocked Shot' \| 'Saved Shot' \| 'Missed Shot' \| 'Shot On Post' |

### Bekannte Bugs und Fallstricke

- **Problem:** Cloudflare blockt Datacenter-/Cloud-IPs (Google Colab, GCP, AWS): getStatData liefert Challenge-Seite statt JSON, soccerdata wirft KeyError 'statData' (bzw. frueher 403).
  - **Fix:** Issue closed (PR #907, Jan 2026): tls_requests-Umstellung und JSON-API-Endpoints mildern das Problem, Datacenter-IPs bleiben aber anfaellig. Workarounds: von Residential-IP scrapen (lokal, funktioniert hier live), proxy='tor' oder Residential-Proxy-Liste im Konstruktor, gecachte Daten mitnehmen (data_dir versionieren), no_cache nur wenn noetig.
  - Issue: https://github.com/probberechts/soccerdata/issues/905
- **Problem:** Team-Saisonstats waren mit aelteren soccerdata-Versionen nicht lesbar (Understat-Seitenumbau, Parsing der eingebetteten JS-Variablen brach).
  - **Fix:** Gefixt in soccerdata 1.9.0 (installiert): komplette Umstellung von HTML-Scraping auf die internen JSON-Endpoints /getStatData, /getLeagueData, /getMatchData. Bei Understat-Problemen zuerst soccerdata aktualisieren.
  - Issue: https://github.com/probberechts/soccerdata/issues/904
- **Problem:** Mapping-Luecke in read_shot_events (soccerdata 1.9.0, auch upstream master): SHOT_BODY_PARTS kennt 'Head' nicht, SHOT_SITUATIONS kennt 'Penalty' nicht. Kopfball-Schuesse bekommen body_part=NA, Elfmeter bekommen situation=NA. Live verifiziert: Raw-Daten von Match 23065 enthalten shotType 'Head', das im DataFrame als NA landet.
  - **Fix:** Workaround A: NA-Interpretation, body_part NA == Kopfball, situation NA mit xg ~0.76 == Elfmeter. Workaround B (sauber): Mapping vor Nutzung patchen: import soccerdata.understat as u; u.SHOT_BODY_PARTS['Head']='Head'; u.SHOT_SITUATIONS['Penalty']='Penalty'. Workaround C: Roh-JSON aus dem Cache (~/soccerdata/data/Understat/match_{id}.json, Key 'shots') direkt parsen.

### Hinweise

- Live-Probe 2026-07-10 mit insgesamt 4 HTTP-Requests (Homepage-Cookie, getStatData, getLeagueData Bundesliga 2023, getMatchData 23065). Alle weiteren Reader-Aufrufe liefen aus dem Cache.
- Spaltenzahl gesamt ueber alle 7 Reader (inkl. Index-Spalten): 125.
- player_id ist der stabile Join-Key ueber Saisons und Ligen hinweg. team_id ebenso. Teamnamen werden ueber TEAMNAME_REPLACEMENTS normalisiert und sind konfigurierbar (~/soccerdata/config/teamname_replacements.json), fuer Joins mit FBref & Co. dort harmonisieren.
- Understat-xG-Modell ist ein eigenes neuronales Netz, Werte weichen systematisch von Opta/StatsBomb-xG (FBref) ab. Nicht quellenuebergreifend mischen, xG-Quelle pro Feature festhalten.
- npxG: Elfmeter gehen mit fixem xG (~0.76) ins normale xG ein und werden fuer npxG komplett abgezogen.
- Der Roh-Feed enthaelt Felder, die soccerdata NICHT zurueckgibt: dates.forecast (Sieg/Remis/Niederlage-Wahrscheinlichkeiten pro Spiel), team-history xGA/npxGA/ppda_allowed/deep_allowed/wins/draws/loses/result (inhaltlich ueber die home_/away_-Pivotierung abgedeckt). Bei Bedarf direkt aus den Cache-JSONs parsen.
- Understat.com hat zusaetzlich Spieler-Detailseiten (Karriere, Schuss-Historie eines Spielers via /getPlayerData o.ae.) und Team-Detailseiten, die soccerdata nicht abdeckt. Fuer Karriere-Schussdaten eines Spielers alle Saisons per read_shot_events ziehen und auf player_id filtern.
- seasons-Parameter akzeptiert '2023/2024', '23-24', 2324 oder Jahr-Formate; intern wird der MULTI_YEAR-Code 'YYzz' verwendet.
- read_leagues/read_seasons geben nur die im Konstruktor ausgewaehlten Ligen zurueck. Alle verfuegbaren Keys: sd.Understat.available_leagues().
- Fuer SquadVector-Massendownload: pro Liga-Saison zuerst read_schedule/read_team_match_stats/read_player_season_stats (je 1 Request), Schuss-Events nur gezielt oder als einmaligen Saison-Batch mit persistiertem data_dir. Der Cache ist die wichtigste Hoeflichkeitsmassnahme.

### Quellen

- https://understat.com
- https://github.com/probberechts/soccerdata
- https://soccerdata.readthedocs.io/en/latest/datasources/Understat.html
- https://github.com/probberechts/soccerdata/issues/905
- https://github.com/probberechts/soccerdata/issues/904
- https://github.com/probberechts/soccerdata/pull/907

## 3. Sofascore (soccerdata sd.Sofascore + rohe api.sofascore.com/api/v1)

Verifikationsgrad: **live**

### Status und Zugriff

**Status**

Funktioniert Stand 2026-07-10 ohne Browser: sd.Sofascore (soccerdata 1.9.0, tls_requests/TLS-Fingerprint-Spoofing) alle 4 Reader live ok; Raw-API mit curl_cffi impersonate='chrome' HTTP 200 ohne Cloudflare-Challenge (2 Probes: event/statistics, event/graph). Fragil: Sofascore setzt TLS-Fingerprinting/Anti-Bot ein, plain requests -> 403; Durchlaessigkeit kann sich jederzeit aendern (ScraperFC ist deshalb bereits auf echten Browser/botasaurus umgestiegen).

**Zugriff**

Inoffizielle, undokumentierte JSON-API (kein offizielles API-Programm). Python: soccerdata==1.9.0 (installiert, nutzt tls_requests) fuer Ligen/Saisons/Tabelle/Schedule; fuer alles Weitere (Statistiken, Lineups, Momentum, Heatmaps, Shotmap, Incidents, Ratings) direkte Requests mit curl_cffi (installiert, impersonate='chrome'). Alternative Wrapper (nicht installiert): ScraperFC (browserbasiert via botasaurus, deckt statistics/lineups/graph/heatmap/shotmap/average-positions/player- und team-season-stats ab) und LanusStats. Cache von soccerdata: ~/soccerdata/data/Sofascore.

**Auth**

Keine. Kein API-Key, keine Cookies noetig (Stand heute). Aber: realistischer Browser-TLS-Fingerprint und User-Agent erforderlich, sonst 403. ToS von Sofascore untersagen automatisiertes Abgreifen formal; rein akademische Nutzung mit minimalem Volumen.

### Rate Limits

Keine offiziellen Limits publiziert. Community-Erfahrung: aggressive Frequenzen fuehren zu Cloudflare-Challenges/403/IP-Blocks. soccerdata setzt fuer Sofascore rate_limit=0 (kein Delay!), Attribut reader.rate_limit/max_delay manuell setzen (Empfehlung <=1 req/s mit Jitter). read_schedule kostet ~35 Requests pro Bundesliga-Saison (1 rounds + 34 Runden), read_league_table 1, read_seasons 1/Liga. Cache aggressiv nutzen (force_cache=True fuer abgeschlossene Saisons).

### Ligen-Abdeckung

Out of the box:

- ENG-Premier League
- ESP-La Liga
- ITA-Serie A
- GER-Bundesliga
- FRA-Ligue 1
- INT-European Championship

**Erweiterbarkeit**

soccerdata: ueber ~/soccerdata/config/league_dict.json ('Sofascore': '<Name>'), ABER nur Turniere aus config/default-unique-tournaments/EN/football aufloesbar. Diese Liste (live enumeriert, 20 Turniere mit uniqueTournament-IDs): UEFA Super Cup=465, Premier League=17, FIFA World Cup=16, UEFA Champions League=7, Serie A=23, LaLiga=8, Bundesliga=35, Ligue 1=34, EURO=1, FA Cup=19, UEFA Europa League=679, UEFA Conference League=17015, UEFA Nations League=10783, World Cup Qual. UEFA=11, EURO Qualification=27, Copa del Rey=329, EFL Cup=21, Championship=18, League Two=25, FIFA Club World Cup=357. 2. Bundesliga/3. Liga/Eredivisie etc. sind NICHT in der EN-Liste (offenes Issue #820; #679 dokumentiert das Scheitern des Custom-League-Beispiels). Raw-API dagegen: praktisch jede Liga weltweit ueber ihre uniqueTournament-ID; IDs findet man ueber GET config/default-unique-tournaments/{REGION}/football (z. B. DE fuer deutsche Ligen) oder GET search/all?q=<name> (2. Bundesliga wird gemeinhin als id=44 genannt, hier nicht live verifiziert).

### Saisontiefe

Sehr tief fuer Ergebnisse, flach fuer Detailstats. Live enumeriert (Bundesliga): 57 Saisons bis 1970/71 (inkl. 25/26 und 26/27 vorangelegt). Alte Saisons haben editorCoverageLevel=1 = nur Ergebnisse/Tabellen. Detaildaten sind juenger: Spieler-Ratings/Basis-Matchstats grob ab ~2015/16 in Top-5-Ligen, xG/Shotmaps ab ~2019-2021, Momentum-Graph und Heatmaps je nach Liga ab ~2017+ (Einschaetzung, nicht systematisch verifiziert; pro Event geben die Flags hasXg/hasEventPlayerStatistics/hasEventPlayerHeatMap in GET event/{id} verlaesslich Auskunft).

### Reader, Tabellen und Endpoints

#### `sd.Sofascore.read_leagues`

Signatur: `read_leagues() -> pd.DataFrame`

Liste der ausgewaehlten Ligen. Quelle: GET config/default-unique-tournaments/EN/football. Index: league. WICHTIG: nur Ligen, die in diesem EN-Region-Config (20 Turniere) vorkommen, sind aufloesbar.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league (Index)` | str | soccerdata-Liga-Key, z. B. 'GER-Bundesliga' |
| `league_id` | int64 | Sofascore uniqueTournament-ID (z. B. Bundesliga=35), Schluessel fuer alle Raw-API-Calls |
| `region` | str | Laender-/Regionspraefix aus dem Liga-Key (z. B. 'GER') |

#### `sd.Sofascore.read_seasons`

Signatur: `read_seasons() -> pd.DataFrame`

Verfuegbare Saisons je ausgewaehlter Liga. Quelle: GET unique-tournament/{league_id}/seasons. Index: (league, season).

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league (Index)` | str | soccerdata-Liga-Key |
| `season (Index)` | str | Saison-Code, z. B. '2425' |
| `league_id` | int64 | Sofascore uniqueTournament-ID |
| `season_id` | int64 | Sofascore Season-ID (z. B. Bundesliga 24/25 = 63516), Schluessel fuer Raw-API-Calls |

#### `sd.Sofascore.read_league_table`

Signatur: `read_league_table(force_cache: bool = False) -> pd.DataFrame`

Abschlusstabelle. Quelle: GET unique-tournament/{lid}/season/{sid}/standings/total. Index: (league, season). ACHTUNG: nimmt nur standings[0], bei Gruppen-Turnieren (EURO) also nur die erste Gruppe.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league (Index)` | str | Liga-Key |
| `season (Index)` | str | Saison-Code |
| `team` | str | Teamname (mit TEAMNAME_REPLACEMENTS normalisiert) |
| `MP` | int64 | Spiele (matches played) |
| `W` | int64 | Siege |
| `D` | int64 | Unentschieden |
| `L` | int64 | Niederlagen |
| `GF` | int64 | Erzielte Tore (scoresFor) |
| `GA` | int64 | Gegentore (scoresAgainst) |
| `GD` | int64 | Tordifferenz (berechnet GF-GA) |
| `Pts` | int64 | Punkte |

#### `sd.Sofascore.read_schedule`

Signatur: `read_schedule(force_cache: bool = False) -> pd.DataFrame`

Spielplan inkl. Ergebnisse. Quelle: GET .../rounds + .../events/round/{r} je Runde (Bundesliga: 35 Requests/Saison). Index: (league, season, game). Filtert auf status.code 100 (beendet) oder 0 (angesetzt); AET/AP/abgebrochen etc. fehlen. game_id == Sofascore event id -> direkte Bruecke zur Raw-API.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert). Detail: Bug: liefert Duplikate, wenn die rounds-Liste benannte Extra-Runden mit gleicher Rundennummer enthaelt (Bundesliga 24/25: Relegations-'Final' als round 29 -> 315 Zeilen statt 306, Runde 29 doppelt). Workaround: df.drop_duplicates(subset='game_id').

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league (Index)` | str | Liga-Key |
| `season (Index)` | str | Saison-Code |
| `game (Index)` | str | Game-ID-String 'YYYY-MM-DD Heim-Gast' |
| `round` | int64 | Rundennummer aus der rounds-Liste |
| `week` | int64 | Spieltag (roundInfo.round des Events) |
| `date` | datetime64[us, UTC] | Anstoss (aus startTimestamp, UTC) |
| `home_team` | str | Heimteam (normalisiert) |
| `away_team` | str | Auswaertsteam (normalisiert) |
| `home_score` | int64/NaN | Heimtore (NaN wenn noch nicht gespielt) |
| `away_score` | int64/NaN | Auswaertstore (NaN wenn noch nicht gespielt) |
| `game_id` | int64 | Sofascore event id (z. B. 12499375) -> Schluessel fuer event/{id}/*-Endpoints |

#### `API: GET event/{id}/statistics`

Signatur: `GET https://api.sofascore.com/api/v1/event/{event_id}/statistics`

Team-Match-Statistiken in Perioden ALL/1ST/2ND, gruppiert (Match overview, Shots, Attack, Passes, Duels, Defending, Goalkeeping). Jedes statisticsItem hat: key, name, home (Anzeige-String), away, statisticsType (positive/negative), valueType (event/team); zusaetzlich liefert die API pro Item i. d. R. homeValue/awayValue (numerisch), homeTotal/awayTotal (bei Bruch-Angaben), compareCode und renderType (nicht im Probe extrahiert, aus Doku/Community bekannt). Der Key-Satz variiert je Spiel-Coverage (z. B. redCards nur bei Platzverweis). Live-Probe: Bundesliga-Event 12499375, HTTP 200.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `ballPossession` | str % | Ballbesitz |
| `kilometersCovered` | str km | Laufdistanz Team (Bundesliga-Tracking) |
| `expectedGoals` | str float | xG des Teams |
| `bigChanceCreated` | int | Grosschancen |
| `totalShotsOnGoal` | int | Torschuesse gesamt |
| `shotsOnGoal` | int | Schuesse aufs Tor |
| `shotsOffGoal` | int | Schuesse neben das Tor |
| `blockedScoringAttempt` | int | Geblockte Schuesse |
| `hitWoodwork` | int | Pfosten/Latte |
| `totalShotsInsideBox` | int | Schuesse im Strafraum |
| `totalShotsOutsideBox` | int | Schuesse ausserhalb |
| `bigChanceScored` | int | Grosschancen verwertet |
| `bigChanceMissed` | int | Grosschancen vergeben |
| `accurateThroughBall` | int | Angekommene Steilpaesse |
| `touchesInOppBox` | int | Ballkontakte im gegnerischen Strafraum |
| `fouledFinalThird` | int | Gefoult im letzten Drittel |
| `offsides` | int | Abseits |
| `cornerKicks` | int | Ecken |
| `fouls` | int | Fouls |
| `freeKicks` | int | Freistoesse |
| `yellowCards` | int | Gelbe Karten |
| `passes` | int | Paesse gesamt |
| `accuratePasses` | int | Angekommene Paesse |
| `throwIns` | int | Einwuerfe |
| `finalThirdEntries` | int | Eintritte ins letzte Drittel |
| `finalThirdPhaseStatistic` | str 'x/y (z%)' | Erfolgsquote Angriffsphase letztes Drittel |
| `accurateLongBalls` | str 'x/y (z%)' | Lange Baelle angekommen/gesamt |
| `accurateCross` | str 'x/y (z%)' | Flanken angekommen/gesamt |
| `duelWonPercent` | str % | Gewonnene Zweikaempfe % |
| `dispossessed` | int | Ballverluste unter Druck |
| `groundDuelsPercentage` | str 'x/y (z%)' | Bodenzweikaempfe |
| `aerialDuelsPercentage` | str 'x/y (z%)' | Luftzweikaempfe |
| `dribblesPercentage` | str 'x/y (z%)' | Dribblings erfolgreich/versucht |
| `wonTacklePercent` | str % | Tackle-Erfolgsquote |
| `totalTackle` | int | Tacklings |
| `interceptionWon` | int | Abgefangene Baelle |
| `ballRecovery` | int | Balleroberungen |
| `totalClearance` | int | Klaerungen |
| `errorsLeadToShot` | int | Fehler vor gegnerischem Schuss |
| `goalkeeperSaves` | int | Paraden |
| `goalsPrevented` | float | Verhinderte Tore = xGOT gegen minus Gegentore |
| `highClaims` | int | Abgefangene hohe Baelle (Keeper) |
| `punches` | int | Faustabwehren |
| `goalKicks` | int | Abstoesse |
| `penaltySaves` | int | Gehaltene Elfmeter |
| `numberOfSprints` | int | Sprints Team (Bundesliga-Tracking) |

#### `API: GET event/{id}/graph (Momentum)`

Signatur: `GET https://api.sofascore.com/api/v1/event/{event_id}/graph`

Match-Momentum ('attack momentum'). Live-Probe Event 12499375: HTTP 200, 92 Punkte fuer 90+ Minuten (Nachspielzeit als .5-Schritte, z. B. minute=90.5). value von -100..100, positiv = Druck Heimteam, negativ = Auswaertsteam.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `graphPoints[].minute` | float | Spielminute (Nachspielzeit als Dezimalschritt) |
| `graphPoints[].value` | int | Momentum -100..100 (positiv=Heim) |
| `graphPointsV2` | list | Neuere Variante, im Probe-Event leer |
| `periodTime` | int | Laenge einer Halbzeit in Minuten (45) |
| `overtimeLength` | int | Laenge Verlaengerungs-Periode (15) |
| `periodCount` | int | Anzahl Perioden (2) |

#### `API: GET event/{id}/lineups`

Signatur: `GET https://api.sofascore.com/api/v1/event/{event_id}/lineups`

Aufstellungen beider Teams inkl. Spieler-Matchstatistiken und Sofascore-Rating. DIES ist auch der 'predicted lineups'-Endpoint: vor Anpfiff liefert er die voraussichtliche Elf mit confirmed=false, ab offizieller Aufstellung confirmed=true. Einen separaten Endpoint fuer predicted lineups gibt es nicht. Feldliste aus ScraperFC-Code + Community-Doku, nicht live geprobt.

Probe: nicht getestet. Detail: Fuer Spiele ohne Aufstellungs-Coverage kommt {'error': {code, message}} statt Daten (ScraperFC faengt das ab).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `confirmed` | bool | false = voraussichtliche Aufstellung (predicted), true = offiziell |
| `home/away.formation` | str | Formation, z. B. '4-2-3-1' |
| `home/away.playerColor / goalkeeperColor` | dict | Trikotfarben (primary, number, outline, fancyNumber) |
| `home/away.missingPlayers[]` | list | Ausfaelle: {player{}, type: 'missing'\|'doubtful', reason: int (1=Verletzung, 3=Sperre, ...)} |
| `players[].player` | dict | Stammdaten: id, name, slug, shortName, position, jerseyNumber, height, dateOfBirthTimestamp, country, marketValueCurrency, proposedMarketValueRaw |
| `players[].position` | str | G/D/M/F |
| `players[].shirtNumber` | int | Rueckennummer |
| `players[].substitute` | bool | true = Bankspieler |
| `players[].captain` | bool | Kapitaen (nur wenn true vorhanden) |
| `players[].statistics.minutesPlayed` | int | Einsatzminuten |
| `players[].statistics.rating` | float | Sofascore-Matchrating 3.0-10.0 |
| `players[].statistics.ratingVersions` | dict | {original, alternative} Rating-Varianten |
| `players[].statistics.totalPass / accuratePass` | int | Paesse gesamt / angekommen |
| `players[].statistics.totalLongBalls / accurateLongBalls` | int | Lange Baelle |
| `players[].statistics.totalCross / accurateCross` | int | Flanken |
| `players[].statistics.keyPass` | int | Schluesselpaesse |
| `players[].statistics.goalAssist` | int | Vorlagen |
| `players[].statistics.goals` | int | Tore |
| `players[].statistics.expectedGoals` | float | xG des Spielers |
| `players[].statistics.expectedAssists` | float | xA des Spielers |
| `players[].statistics.onTargetScoringAttempt` | int | Schuesse aufs Tor |
| `players[].statistics.shotOffTarget` | int | Schuesse daneben |
| `players[].statistics.blockedScoringAttempt` | int | Eigene geblockte Schuesse |
| `players[].statistics.hitWoodwork` | int | Aluminium |
| `players[].statistics.bigChanceCreated / bigChanceMissed` | int | Grosschancen kreiert / vergeben |
| `players[].statistics.touches` | int | Ballkontakte |
| `players[].statistics.possessionLostCtrl` | int | Ballverluste |
| `players[].statistics.dispossessed` | int | Ball abgenommen bekommen |
| `players[].statistics.totalContest / wonContest` | int | Dribblings versucht / gewonnen |
| `players[].statistics.duelWon / duelLost` | int | Zweikaempfe gewonnen / verloren |
| `players[].statistics.aerialWon / aerialLost` | int | Luftzweikaempfe |
| `players[].statistics.challengeLost` | int | Verlorene Tackles/Duelle beim Dribbling des Gegners |
| `players[].statistics.totalTackle` | int | Tacklings |
| `players[].statistics.interceptionWon` | int | Interceptions |
| `players[].statistics.totalClearance` | int | Klaerungen |
| `players[].statistics.outfielderBlock` | int | Geblockte gegnerische Schuesse (Feldspieler) |
| `players[].statistics.errorLeadToAGoal / errorLeadToAShot` | int | Fehler vor Gegentor / -schuss |
| `players[].statistics.fouls / wasFouled` | int | Begangene / erlittene Fouls |
| `players[].statistics.totalOffside` | int | Abseits |
| `players[].statistics.penaltyWon / penaltyConceded / penaltyMiss` | int | Elfmeter herausgeholt / verursacht / verschossen |
| `players[].statistics.saves` | int | Paraden (Keeper) |
| `players[].statistics.savedShotsFromInsideTheBox / savedShotsFromOutsideTheBox` | int | Paraden nach Schuss aus/ausserhalb Strafraum |
| `players[].statistics.goodHighClaim` | int | Sicher abgefangene hohe Baelle |
| `players[].statistics.punches` | int | Faustabwehren |
| `players[].statistics.totalKeeperSweeper / accurateKeeperSweeper` | int | Keeper-Ausfluege |
| `players[].statistics.goalsPrevented` | float | Verhinderte Tore (Keeper-Metrik) |

#### `API: GET event/{id}/incidents (Timeline)`

Signatur: `GET https://api.sofascore.com/api/v1/event/{event_id}/incidents`

Match-Timeline: Tore, Karten, Wechsel, Periodenmarker, Nachspielzeit, VAR, Elfmeterschiessen. Feldliste aus Community-Doku/eigener Kenntnis der API, nicht live geprobt. Felder sind je incidentType unterschiedlich besetzt.

Probe: nicht getestet.

| Spalte | Typ | Bedeutung |
|---|---|---|
| `incidents[].incidentType` | str | 'goal'\|'card'\|'substitution'\|'period'\|'injuryTime'\|'varDecision'\|'penaltyShootout' |
| `incidents[].incidentClass` | str | Subtyp: bei card 'yellow'\|'red'\|'yellowRed'; bei goal 'regular'\|'penalty'\|'ownGoal' |
| `incidents[].time` | int | Spielminute |
| `incidents[].addedTime` | int | Nachspielzeit-Minute (falls zutreffend) |
| `incidents[].timeSeconds / reversedPeriodTime` | int | Sekundenstempel / Restzeit-Darstellung |
| `incidents[].isHome` | bool | Ereignis gehoert zum Heimteam |
| `incidents[].player` | dict | Betroffener Spieler (bei goal: Torschuetze; bei card: Verwarnter) |
| `incidents[].assist1 / assist2` | dict | Vorlagengeber (bei Toren) |
| `incidents[].playerIn / playerOut` | dict | Wechsel: kommt / geht |
| `incidents[].injury` | bool | Verletzungsbedingter Wechsel |
| `incidents[].homeScore / awayScore` | int | Spielstand nach dem Ereignis |
| `incidents[].reason` | str | Kartengrund (z. B. 'Foul') |
| `incidents[].rescinded / confirmed` | bool | VAR-Ruecknahme / Bestaetigung |
| `incidents[].text` | str | Periodenlabel ('HT', 'FT') bei incidentType=period |
| `incidents[].length` | int | Minuten Nachspielzeit bei incidentType=injuryTime |
| `incidents[].id` | int | Incident-ID |

#### `API: GET event/{id}/player/{playerId}/heatmap`

Signatur: `GET https://api.sofascore.com/api/v1/event/{event_id}/player/{player_id}/heatmap`

Match-Heatmap eines Spielers: rohe Beruehrungs-Koordinaten auf 100x100-Spielfeldraster. Struktur aus ScraperFC-Code verifiziert (response['heatmap'], je Punkt x und y). Spieler ohne Einsatz -> error-Objekt.

Probe: nicht getestet. Detail: {'error': ...} fuer Spieler ohne Einsatzzeit.

| Spalte | Typ | Bedeutung |
|---|---|---|
| `heatmap[].x` | float | X-Koordinate 0-100 (Spielrichtung normalisiert) |
| `heatmap[].y` | float | Y-Koordinate 0-100 |

#### `API: GET player/{id}/unique-tournament/{utid}/season/{sid}/heatmap/overall (Season-Heatmap)`

Signatur: `GET https://api.sofascore.com/api/v1/player/{player_id}/unique-tournament/{tournament_id}/season/{season_id}/heatmap/overall`

Aggregierte Saison-Heatmap eines Spielers in einem Wettbewerb: gerasterte Punkte mit Zaehler statt Rohkoordinaten. Aus Community-Doku (u. a. LanusStats nutzt diesen Endpoint), nicht live geprobt.

Probe: nicht getestet.

| Spalte | Typ | Bedeutung |
|---|---|---|
| `points[].x` | int | Raster-X (Spielfeldraster) |
| `points[].y` | int | Raster-Y |
| `points[].count` | int | Anzahl Aktionen/Beruehrungen in der Zelle ueber die Saison |

#### `API: GET event/{id}/shotmap`

Signatur: `GET https://api.sofascore.com/api/v1/event/{event_id}/shotmap`

Alle Schuesse des Spiels mit xG/xGOT und Koordinaten. Endpoint aus ScraperFC-Code verifiziert (response['shotmap']), Feldliste aus Community-Doku, nicht live geprobt.

Probe: nicht getestet.

| Spalte | Typ | Bedeutung |
|---|---|---|
| `shotmap[].player` | dict | Schuetze (id, name, position, ...) |
| `shotmap[].isHome` | bool | Heimteam-Schuss |
| `shotmap[].shotType` | str | 'goal'\|'save'\|'miss'\|'block'\|'post' |
| `shotmap[].situation` | str | 'regular'\|'assisted'\|'corner'\|'set-piece'\|'free-kick'\|'fast-break'\|'penalty'\|'throw-in-set-piece' |
| `shotmap[].bodyPart` | str | 'right-foot'\|'left-foot'\|'head'\|'other' |
| `shotmap[].xg` | float | Expected Goals des Schusses |
| `shotmap[].xgot` | float | xG on Target (nur Schuesse aufs Tor) |
| `shotmap[].playerCoordinates` | dict {x,y,z} | Abschussposition |
| `shotmap[].goalMouthLocation` | str | Zielzone im Tor (z. B. 'low-centre') |
| `shotmap[].goalMouthCoordinates` | dict {x,y,z} | Zielkoordinaten im Tor |
| `shotmap[].blockCoordinates` | dict {x,y,z} | Blockposition (bei geblockten Schuessen) |
| `shotmap[].draw` | dict | Vorberechnete Zeichnungs-Koordinaten (start, block, end, goal) |
| `shotmap[].time / addedTime / timeSeconds` | int | Zeitpunkt des Schusses |
| `shotmap[].reversedPeriodTime / reversedPeriodTimeSeconds` | int | Restzeit-Darstellung |
| `shotmap[].incidentType` | str | immer 'shot' |
| `shotmap[].id` | int | Shot-ID |

#### `API: GET event/{id}/average-positions`

Signatur: `GET https://api.sofascore.com/api/v1/event/{event_id}/average-positions`

Durchschnittspositionen aller Spieler beider Teams. Struktur aus ScraperFC-Code verifiziert (home/away-Listen, Felder player, averageX, averageY).

Probe: nicht getestet.

| Spalte | Typ | Bedeutung |
|---|---|---|
| `home/away[].player` | dict | Spieler-Stammdaten |
| `home/away[].averageX` | float | Mittlere X-Position 0-100 |
| `home/away[].averageY` | float | Mittlere Y-Position 0-100 |
| `home/away[].pointsCount` | int | Anzahl zugrundeliegender Ballaktionen |

#### `API: GET event/{id}`

Signatur: `GET https://api.sofascore.com/api/v1/event/{event_id}`

Match-Detailobjekt (response['event']). Feldauswahl aus ScraperFC-Code verifiziert. Status-Codes: 0 angesetzt, 6/7 live 1./2. HZ, 100 beendet, 110 n. V., 120 n. E., 60 verschoben, 70 abgesagt, 90 abgebrochen, 93 entfernt.

Probe: nicht getestet.

| Spalte | Typ | Bedeutung |
|---|---|---|
| `event.id` | int | Event-ID |
| `event.customId` | str | Custom-ID fuer die Match-URL |
| `event.slug` | str | URL-Slug |
| `event.homeTeam / awayTeam` | dict | id, name, slug, shortName, nameCode, teamColors, country u. a. |
| `event.homeScore / awayScore` | dict | current, period1, period2, normaltime, display (leer bei ungespielten Spielen) |
| `event.status` | dict | {code, description, type} (siehe Status-Codes) |
| `event.startTimestamp` | int | Anstoss als Unix-Timestamp |
| `event.tournament` | dict | Turnier inkl. uniqueTournament.id |
| `event.season` | dict | Season-ID, Name, Jahr |
| `event.roundInfo` | dict | {round} Spieltag |
| `event.venue` | dict | Stadion (falls Coverage) |
| `event.referee` | dict | Schiedsrichter (falls Coverage) |
| `event.hasXg / hasEventPlayerStatistics / hasEventPlayerHeatMap` | bool | Coverage-Flags: welche Detail-Endpoints Daten haben |
| `event.attendance` | int | Zuschauer (falls Coverage) |

#### `API: GET player/{id}`

Signatur: `GET https://api.sofascore.com/api/v1/player/{player_id}`

Spielerprofil (response['player']). Feldauswahl aus ScraperFC-Code (scrape_player_details) verifiziert. Enthaelt Marktwert-Schaetzung von Sofascore.

Probe: nicht getestet.

| Spalte | Typ | Bedeutung |
|---|---|---|
| `player.id / name / slug / shortName` | int/str | Identitaet |
| `player.team` | dict | AKTUELLES Team (nicht das Team der abgefragten Saison!) |
| `player.position` | str | G/D/M/F |
| `player.positionsDetailed` | list | Detailpositionen (nicht immer vorhanden) |
| `player.height` | int cm | Groesse |
| `player.weight` | int kg | Gewicht (oft fehlend) |
| `player.dateOfBirthTimestamp` | int | Geburtsdatum als Unix-Timestamp |
| `player.preferredFoot` | str | 'Left'\|'Right'\|'Both' |
| `player.country` | dict | Nationalitaet |
| `player.jerseyNumber` | str | Rueckennummer |
| `player.contractUntilTimestamp` | int | Vertragsende als Unix-Timestamp |
| `player.proposedMarketValueRaw` | dict | {value, currency} Sofascore-Marktwertschaetzung |

#### `API: GET player/{id}/unique-tournament/{utid}/season/{sid}/statistics/overall (Player Season Stats / Ratings)`

Signatur: `GET https://api.sofascore.com/api/v1/player/{player_id}/unique-tournament/{tournament_id}/season/{season_id}/statistics/overall`

Saisonstatistik eines Spielers in einem Wettbewerb, inkl. Sofascore-Saisonrating. Der vollstaendige Key-Katalog (110 Stats) stammt aus ScraperFC (dort per Live-Sampling von Feldspielern UND Keepern erhoben); Teilmenge je nach Position/Coverage. Antwort: {statistics: {...}, team: {...}}.

Probe: nicht getestet.

| Spalte | Typ | Bedeutung |
|---|---|---|
| `statistics.rating` | float | Sofascore-Saisonrating (Mittel der Matchratings, 6.0-8.5 typisch) |
| `statistics.totalRating / countRating` | float/int | Ratingsumme / Anzahl bewerteter Spiele |
| `statistics.appearances / matchesStarted / minutesPlayed` | int | Einsaetze / Startelf / Minuten |
| `statistics.goals / assists / goalsAssistsSum` | int | Tore / Vorlagen / Summe |
| `statistics.expectedGoals / expectedAssists` | float | Saison-xG / -xA |
| `statistics.scoringFrequency` | float | Minuten pro Tor |
| `statistics.goalConversionPercentage` | float | Chancenverwertung % |
| `statistics.totalShots / shotsOnTarget / shotsOffTarget / blockedShots` | int | Schussbilanz |
| `statistics.shotsFromInsideTheBox / shotsFromOutsideTheBox` | int | Schuesse nach Zone |
| `statistics.goalsFromInsideTheBox / goalsFromOutsideTheBox` | int | Tore nach Zone |
| `statistics.headedGoals / leftFootGoals / rightFootGoals / freeKickGoal / shotFromSetPiece / setPieceConversion` | int/float | Tore/Schuesse nach Art |
| `statistics.penaltiesTaken / penaltyGoals / penaltyConversion / attemptPenaltyMiss / attemptPenaltyPost / attemptPenaltyTarget / penaltyWon` | int/float | Elfmeterbilanz |
| `statistics.bigChancesCreated / bigChancesMissed` | int | Grosschancen kreiert / vergeben |
| `statistics.keyPasses / totalAttemptAssist / passToAssist` | int | Schluesselpaesse / Schussvorlagen |
| `statistics.totalPasses / accuratePasses / accuratePassesPercentage / inaccuratePasses` | int/float | Passbilanz |
| `statistics.accurateFinalThirdPasses / totalOppositionHalfPasses / accurateOppositionHalfPasses / totalOwnHalfPasses / accurateOwnHalfPasses` | int | Paesse nach Zone |
| `statistics.totalLongBalls / accurateLongBalls / accurateLongBallsPercentage / totalChippedPasses / accurateChippedPasses` | int/float | Lange/gechippte Baelle |
| `statistics.totalCross / accurateCrosses / accurateCrossesPercentage` | int/float | Flankenbilanz |
| `statistics.successfulDribbles / successfulDribblesPercentage / totalContest` | int/float | Dribblings |
| `statistics.totalDuelsWon / totalDuelsWonPercentage / duelLost` | int/float | Zweikampfbilanz |
| `statistics.groundDuelsWon / groundDuelsWonPercentage / aerialDuelsWon / aerialDuelsWonPercentage / aerialLost` | int/float | Boden-/Luftzweikaempfe |
| `statistics.tackles / tacklesWon / tacklesWonPercentage / dribbledPast` | int/float | Tackling-Bilanz / ausgedribbelt |
| `statistics.interceptions / ballRecovery / possessionWonAttThird / clearances / outfielderBlocks` | int | Defensivaktionen |
| `statistics.errorLeadToGoal / errorLeadToShot / ownGoals` | int | Fehler / Eigentore |
| `statistics.dispossessed / possessionLost` | int | Ballverluste |
| `statistics.fouls / wasFouled / offsides` | int | Fouls / gefoult / Abseits |
| `statistics.yellowCards / yellowRedCards / redCards / directRedCards` | int | Karten |
| `statistics.touches` | int | Ballkontakte |
| `statistics.penaltyConceded / penaltyFaced / penaltySave` | int | Verursachte Elfer / Keeper-Elferbilanz |
| `statistics.saves / savesCaught / savesParried / savedShotsFromInsideTheBox / savedShotsFromOutsideTheBox` | int | Paraden-Detail (Keeper) |
| `statistics.goalsConceded / goalsConcededInsideTheBox / goalsConcededOutsideTheBox / cleanSheet` | int | Gegentore / zu Null (Keeper) |
| `statistics.goalsPrevented` | float | Verhinderte Tore (Keeper) |
| `statistics.highClaims / crossesNotClaimed / punches / runsOut / successfulRunsOut / goalKicks` | int | Keeper-Strafraumbeherrschung |
| `statistics.totwAppearances` | int | Team-of-the-Week-Nominierungen |

#### `API: GET unique-tournament/{utid}/season/{sid}/statistics (Liga-Leaderboard Spielerstats)`

Signatur: `GET .../unique-tournament/{tid}/season/{sid}/statistics?limit=100&offset={o}&accumulation={total|per90|perMatch}&fields={csv}&filters=position.in.G~D~M~F`

Paginierte Spieler-Saisonstats fuer ALLE Spieler einer Liga in einem Request-Loop (ScraperFC scrape_player_league_stats). fields = kommaseparierte Liste aus dem 110er-Stat-Katalog (siehe player statistics/overall). Antwort: {results: [], page, pages}.

Probe: nicht getestet.

| Spalte | Typ | Bedeutung |
|---|---|---|
| `results[].player` | dict | {id, name, slug, position, ...} |
| `results[].team` | dict | {id, name, ...} Team in dieser Saison |
| `results[].<field>` | int/float | je ein Feld pro angefordertem Stat aus dem fields-Parameter (Katalog: 110 Keys, s. o.) |

#### `API: GET team/{tid}/unique-tournament/{utid}/season/{sid}/statistics/overall (Team Season Stats)`

Signatur: `GET https://api.sofascore.com/api/v1/team/{team_id}/unique-tournament/{tournament_id}/season/{season_id}/statistics/overall`

Team-Saisonaggregat (ScraperFC scrape_team_league_stats). Antwort {statistics: {...}} mit ca. 80-100 Keys je nach Coverage. Repraesentative Keys aus Community-Doku, nicht live geprobt.

Probe: nicht getestet.

| Spalte | Typ | Bedeutung |
|---|---|---|
| `statistics.matches / awardedMatches` | int | Spiele |
| `statistics.goalsScored / goalsConceded / ownGoals / assists` | int | Torbilanz |
| `statistics.shots / shotsOnTarget / shotsOffTarget / blockedScoringAttempt / hitWoodwork` | int | Schussbilanz |
| `statistics.shotsFromInsideTheBox / shotsFromOutsideTheBox / goalsFromInsideTheBox / goalsFromOutsideTheBox / headedGoals / leftFootGoals / rightFootGoals` | int | Schuesse/Tore nach Zone und Art |
| `statistics.bigChances / bigChancesCreated / bigChancesMissed` | int | Grosschancen |
| `statistics.penaltyGoals / penaltiesTaken / penaltiesCommited / penaltyGoalsConceded` | int | Elfmeter |
| `statistics.freeKickGoals / freeKickShots / corners` | int | Standards |
| `statistics.fastBreaks / fastBreakGoals / fastBreakShots` | int | Konter |
| `statistics.averageBallPossession` | float | Ballbesitz % |
| `statistics.totalPasses / accuratePasses / accuratePassesPercentage` | int/float | Passbilanz |
| `statistics.totalOwnHalfPasses / accurateOwnHalfPasses / totalOppositionHalfPasses / accurateOppositionHalfPasses` | int | Paesse nach Haelfte |
| `statistics.totalLongBalls / accurateLongBalls / totalCrosses / accurateCrosses` | int | Lange Baelle / Flanken |
| `statistics.successfulDribbles / dribbleAttempts` | int | Dribblings |
| `statistics.cleanSheets` | int | Zu-Null-Spiele |
| `statistics.tackles / interceptions / clearances / clearancesOffLine / lastManTackles / saves` | int | Defensivaktionen |
| `statistics.errorsLeadingToGoal / errorsLeadingToShot` | int | Fehler |
| `statistics.totalDuels / duelsWon / totalGroundDuels / groundDuelsWon / totalAerialDuels / aerialDuelsWon` | int | Zweikaempfe |
| `statistics.possessionLost / offsides / fouls` | int | Ballverluste / Abseits / Fouls |
| `statistics.yellowCards / yellowRedCards / redCards` | int | Karten |
| `statistics.avgRating` | float | Team-Durchschnittsrating |

#### `API: GET unique-tournament/{utid}/season/{sid}/events/last/{page} (Saison-Spielliste, paginiert)`

Signatur: `GET https://api.sofascore.com/api/v1/unique-tournament/{tid}/season/{sid}/events/last/{page}  (page=0,1,2,... bis 'events' fehlt)`

Alternative zum runden-basierten Schedule: alle Events einer Saison paginiert (ScraperFC get_match_dicts). Event-Objekte wie bei GET event/{id}. Es gibt auch .../events/next/{page} fuer kommende Spiele.

Probe: nicht getestet.

| Spalte | Typ | Bedeutung |
|---|---|---|
| `events[]` | list[dict] | Event-Objekte (Felder siehe 'API: GET event/{id}') |

#### `API: GET unique-tournament/{utid}/season/{sid}/teams bzw. /players`

Signatur: `GET .../unique-tournament/{tid}/season/{sid}/teams  |  GET .../unique-tournament/{tid}/season/{sid}/players`

Team-Liste bzw. Spieler-Liste (playerId-Verzeichnis) einer Liga-Saison (ScraperFC get_league_player_ids / scrape_team_league_stats).

Probe: nicht getestet.

| Spalte | Typ | Bedeutung |
|---|---|---|
| `teams[].id / name / slug` | int/str | Teams der Saison |
| `players[].playerId` | int | Alle Spieler-IDs der Liga-Saison |

#### `API: GET event/{id}/pregame-form`

Signatur: `GET https://api.sofascore.com/api/v1/event/{event_id}/pregame-form`

Form beider Teams vor dem Spiel: letzte Ergebnisse, Tabellenposition, Punktzahl, Team-Durchschnittsrating. Aus Community-Doku, nicht live geprobt.

Probe: nicht getestet.

| Spalte | Typ | Bedeutung |
|---|---|---|
| `homeTeam/awayTeam.form` | list[str] | Letzte 5 Ergebnisse als 'W'/'D'/'L' |
| `homeTeam/awayTeam.avgRating` | str/float | Durchschnittliches Team-Rating |
| `homeTeam/awayTeam.position` | int | Aktuelle Tabellenposition |
| `homeTeam/awayTeam.value` | str | Punkte |
| `label` | str | Anzeige-Label |

### Bekannte Bugs und Fallstricke

- **Problem:** read_schedule liefert Duplikate, wenn die rounds-Liste eine benannte Extra-Runde mit gleicher Rundennummer enthaelt (Bundesliga 24/25: Relegations-'Final' = round 29 -> Runde 29 doppelt gefetcht, 315 statt 306 Zeilen). Live reproduziert.
  - **Fix:** df = df.drop_duplicates(subset='game_id') nach read_schedule (bzw. df[~df['game_id'].duplicated()]).
- **Problem:** read_leagues kann nur Ligen aufloesen, die im EN-Region-Config (20 Turniere) stehen; Custom-League-Eintraege fuer z. B. Eredivisie oder 2. Bundesliga schlagen fehl (KeyError beim .loc).
  - **Fix:** Fuer Nicht-EN-Ligen die Raw-API direkt nutzen (uniqueTournament-ID via config/default-unique-tournaments/{REGION}/football oder search) oder die URL in sofascore.py auf die passende Region patchen. Siehe auch https://github.com/probberechts/soccerdata/issues/679.
  - Issue: https://github.com/probberechts/soccerdata/issues/820
- **Problem:** Sofascore blockt Clients mit nicht-Browser-TLS-Fingerprint (403 via Cloudflare). Plain requests/urllib scheitern.
  - **Fix:** soccerdata >=1.8 nutzt tls_requests (in 1.9.0 enthalten, live ok). Fuer eigene Raw-API-Calls curl_cffi mit impersonate='chrome' (live ok, HTTP 200, kein Challenge am 2026-07-10). Falls das kippt: echter Browser (ScraperFC nutzt botasaurus, vgl. https://github.com/oseymour/ScraperFC/pull/94 und https://github.com/oseymour/ScraperFC/issues/93).
  - Issue: https://github.com/probberechts/soccerdata/pull/835
- **Problem:** read_seasons scheiterte an alten Season-Codes wie ' 72/73' (ValueError: Unrecognized season code).
  - **Fix:** Geschlossen/gefixt; in 1.9.0 mit Standard-Codes ('2425') live ok. Bei sehr alten Saisons trotzdem Season-Codes vorab testen.
  - Issue: https://github.com/probberechts/soccerdata/issues/939
- **Problem:** read_league_table nimmt nur standings[0]; bei Turnieren mit Gruppenphase (EURO) fehlt alles ausser der ersten Gruppe.
  - **Fix:** Fuer Turniere die Raw-API .../standings/total selbst parsen (alle Elemente der standings-Liste).
- **Problem:** Die Turnier-Config-URL wurde von Sofascore schon einmal geaendert (alte soccerdata-Versionen brachen).
  - **Fix:** soccerdata aktuell halten; bei ploetzlichen 404 auf config/default-unique-tournaments den Endpoint-Pfad pruefen.
  - Issue: https://github.com/probberechts/soccerdata/pull/914

### Hinweise

- Bruecke soccerdata -> Raw-API: read_schedule liefert game_id = Sofascore event id; damit direkt event/{id}/statistics, /lineups, /graph, /shotmap, /incidents, /average-positions, /player/{pid}/heatmap abrufbar.
- Momentum-Graph (event/{id}/graph) ist ein Alleinstellungsmerkmal von Sofascore: minute-genaue Druckphasen (-100..100, positiv=Heim), live verifiziert mit 92 Punkten fuer ein 90-Minuten-Spiel.
- Predicted Lineups: kein eigener Endpoint; event/{id}/lineups vor Anpfiff mit confirmed=false ist die voraussichtliche Elf, missingPlayers[] enthaelt Ausfaelle/Fraglich (type missing/doubtful).
- Player-Ratings gibt es dreifach: pro Spiel in lineups.players[].statistics.rating, als Saisonwert in player/{id}/.../statistics/overall (rating, countRating) und im Liga-Leaderboard-Endpoint (fields=rating).
- Coverage-Flags pro Spiel vorab pruefen (GET event/{id}: hasXg, hasEventPlayerStatistics, hasEventPlayerHeatMap), erspart 404/error-Handling bei Detail-Endpoints.
- Statistik-Keys in event/{id}/statistics variieren je Spiel und Liga (Bundesliga hat z. B. Tracking-Stats kilometersCovered/numberOfSprints); Parser tolerant gegenueber fehlenden Keys bauen.
- sd.Sofascore setzt rate_limit=0; vor groesseren Pulls reader.rate_limit=1 und reader.max_delay=1 setzen. Retry-Logik: 5 Versuche, bei Fehlern wird die Session neu initialisiert.
- Alle Requests der soccerdata-Reader werden unter ~/soccerdata/data/Sofascore gecacht (leagues.json, leagues/, seasons/, matches/); force_cache=True erzwingt Cache auch fuer laufende Saisons.
- Alternative Wrapper: ScraperFC (Sofascore-Modul mit get_match_dicts, scrape_team_match_stats, scrape_player_match_stats, scrape_match_momentum, scrape_match_shots, scrape_heatmaps, scrape_player_average_positions, scrape_player_league_stats, scrape_team_league_stats, scrape_player_details; benoetigt aber botasaurus-Browser) und LanusStats (aehnliche Abdeckung). Beide NICHT in der venv installiert.
- Heatmaps: Match-Heatmap = Rohkoordinaten {x,y} pro Spieler pro Spiel (1 Request pro Spieler!), Saison-Heatmap = gerastert {x,y,count} in einem Request. Fuer Scouting-Profile ist die Saison-Heatmap deutlich billiger.
- Statuscodes der Events: 0 angesetzt, 6/7 live, 100 beendet, 110 n.V., 120 n.E., 60 verschoben, 70 abgesagt, 90 abgebrochen, 93 entfernt. read_schedule behaelt nur 0 und 100.
- Verifikationsgrade in diesem Katalog: sd.Sofascore-Reader + event/statistics + event/graph = live (2026-07-10); lineups/heatmap/average-positions/shotmap/event/player/season-stats-Endpoints = code (ScraperFC-Quelltext); incidents/pregame-form/season-heatmap-Feldlisten = doku/Community-Wissen.

### Quellen

- https://api.sofascore.com/api/v1/  (Basis-URL, inoffiziell)
- https://github.com/probberechts/soccerdata (soccerdata 1.9.0, sofascore.py lokal inspiziert)
- https://soccerdata.readthedocs.io/en/latest/datasources/Sofascore.html
- https://github.com/oseymour/ScraperFC (src/ScraperFC/sofascore.py, main branch, heruntergeladen und ausgewertet)
- https://github.com/federicorabanos/LanusStats (alternativer Wrapper)
- https://github.com/probberechts/soccerdata/issues/820
- https://github.com/probberechts/soccerdata/issues/939
- https://github.com/probberechts/soccerdata/pull/835
- https://github.com/probberechts/soccerdata/pull/914
- https://github.com/oseymour/ScraperFC/issues/93
- https://github.com/oseymour/ScraperFC/pull/94

## 4. WhoScored.com via soccerdata (sd.WhoScored)

Verifikationsgrad: **live**

### Status und Zugriff

**Status**

funktionsfaehig. Installiert ist soccerdata 1.9.0 als git-Install vom eigenen Fork Robin-Reiche/soccerdata (Commit 1da16a467a48e9461291d36759e8c6c4825350c9 = upstream b9143f3 mit PR-#944-Fix PLUS eigenem body-Wrapper-Fallback, denn Chrome 141 liefert die Fixtures-Feeds als <body>{JSON}</body> ohne <pre> und der reine #944-Fix bricht dort weiterhin, live bestaetigt am 2026-07-10; Fallback upstream eingereicht als PR #956). Live-Probe am 2026-07-10: 2 Browser-Requests erfolgreich, kein Incapsula-Block. Kern-Reader gegen 9.3 MB lokalen Cache (~/soccerdata/data/WhoScored, GER-Bundesliga 2324+2425 komplett) verifiziert. spadl/atomic-spadl im Projekt-venv derzeit kaputt (socceraction-Inkompatibilitaet, siehe bugs), in isoliertem venv gegen echte Daten verifiziert.

**Zugriff**

Selenium/Chrome zwingend (BaseSeleniumReader, seleniumbase Driver mit uc=True = undetected-chromedriver). Kein reines HTTP moeglich, da Incapsula/Imperva-Bot-Schutz. Chrome unter /usr/bin/google-chrome vorhanden, uc_driver 141.0.7390.122 wird von seleniumbase automatisch nachgeladen. Konstruktor: WhoScored(leagues, seasons, proxy, no_cache, no_store, data_dir=~/soccerdata/data/WhoScored, path_to_browser, headless=False). Daten werden als JS-Variablen aus der Seite gelesen (z.B. require.config.params['args'].matchCentreData) und lokal gecacht (Unterordner seasons/, matches/, previews/, events/). Cache-Dateien sind einfache JSON/HTML-Dateien, offline wiederverwendbar.

**Auth**

keine. Kein Login, kein API-Key. Aber Incapsula-Bot-Schutz: bei Block wirft _validate_page WebDriverException 'Your IP is blocked. Use tor or a proxy to continue scraping.' Proxy-Support eingebaut (proxy='tor' | str | list[str] | callable).

### Rate Limits

keine offiziellen. Hardcoded im Reader: rate_limit=5s + random()*max_delay(5s) Sleep NACH JEDEM Request, also 5-10s pro Request, nicht konfigurierbar ohne Attribut-Patch (ws.rate_limit=...). Bei Fehlern bis zu 5 Retries mit 0/10/20/30/40s Backoff und Driver-Neustart. Live gemessen: Driver-Init 2.1s, erster Request 117.1s (Incapsula-Challenge/uc-Warmup beim Kaltstart), zweiter Request (ein Match-Event-JSON) 13.6s inkl. Sleep. Realistisch ~10-15s pro Match nach Warmup; eine Bundesliga-Saison (306 Spiele) grob 60-90 min Events-Scraping plus ~15 Schedule-Requests. Zu aggressives Scraping fuehrt zu IP-Block durch Incapsula.

### Ligen-Abdeckung

Out of the box:

- ENG-Premier League
- ESP-La Liga
- FRA-Ligue 1
- GER-Bundesliga
- INT-European Championship
- INT-Women's World Cup
- INT-World Cup
- ITA-Serie A

**Erweiterbarkeit**

ja, ueber ~/soccerdata/config/league_dict.json (merged in LEAGUE_DICT). Pro Liga ein Eintrag mit Key 'WhoScored': '<Region> - <Turniername>' exakt wie auf whoscored.com (z.B. 'Germany - 2. Bundesliga', 'Netherlands - Eredivisie') plus season_start/season_end (Monatskuerzel engl.). Live verifiziert am 2026-07-10: whoscored.com listet in der allRegions-Variable 114 Regionen mit insgesamt 433 Turnieren, darunter 2. Bundesliga, 3. Liga, DFB-Pokal, Champions/Europa League, Championship, Eredivisie, Liga Portugal, Sueper Lig, MLS, Brasileirao u.v.m. Deutsche Ligen unterhalb der 3. Liga sind nicht auf WhoScored. Achtung: Event-Daten-Tiefe variiert pro Turnier (kleinere Ligen teils ohne matchCentreData/Detail-Events).

### Saisontiefe

Season-Dropdown fuer GER-Bundesliga (aus Live-Cache verifiziert): 28 Saisons, 1999/2000 bis 2026/2027. read_seasons liefert alle davon. ABER: detaillierte Opta-Event-Daten (matchCentreData) existieren fuer Top-5-Ligen faktisch erst ab ca. 2009/10 (Doku-/Community-Wissen, nicht einzeln verifiziert); aeltere Saisons haben nur Ergebnisse/Aufstellungen. seasons-Default: ohne Angabe die letzten 5 Saisons.

Saisonformate: NUR eindeutige Zweiteiler-Codes als String verwenden ('2122', '2324'). Der Integer 2021 wird vom MULTI_YEAR-Parser mehrdeutig als "20-21" = Saison 2020/21 gelesen (mit UserWarning), waehrend 2022 korrekt zu '2223' wird. Beim Voll-Warm-up am 2026-07-17 hat das die Saison 2021/22 uebersprungen und stattdessen 2020/21 geholt.

Abdeckungs-Ist (Cache-Warm-up 2026-07-17/18, Top-5 Saisons 2021/22 bis 2025/26): 8884 von 8909 Spielen mit Eventdaten, 99.72 Prozent. Die 25 Luecken sind KEIN Scraping-Fehler, sondern eine Quelle-Lucke: die Live-Seite laedt normal (kein 502), `matchCentreData` ist dort aber `null`. Alle 25 tragen `matchIsOpta: False`, an drei Spielen aus drei Ligen direkt verifiziert. Retries sind zwecklos, im Ingest als typisierte Absenz behandeln. Zusaetzlich liegt die unbeabsichtigt geholte Saison 2020/21 vollstaendig im Cache (1826 Spiele), sie hat keine Entsprechung in core.game.

### Reader, Tabellen und Endpoints

#### `read_leagues`

Signatur: `read_leagues() -> pd.DataFrame`

Liste der ausgewaehlten Ligen mit WhoScored-internen Region- und Liga-IDs. Quelle: JS-Variable allRegions der Startseite. Index: league.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | str (Index) | kanonische soccerdata-Liga-ID, z.B. 'GER-Bundesliga' |
| `region_id` | int64 | WhoScored-Region-ID (Land), z.B. 81 = Germany |
| `region` | str | Regionsname, z.B. 'Germany' |
| `league_id` | int64 | WhoScored-Turnier-ID, z.B. 3 = Bundesliga |

#### `read_seasons`

Signatur: `read_seasons() -> pd.DataFrame`

Verfuegbare Saisons je ausgewaehlter Liga (aus dem Season-Dropdown der Liga-Seite). Index: (league, season). 1 Request pro Liga (gecacht).

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | str (Index) | kanonische Liga-ID |
| `season` | str (Index) | Saison-Code, z.B. '2425' |
| `region_id` | int64 | WhoScored-Region-ID |
| `league_id` | int64 | WhoScored-Turnier-ID |
| `season_id` | str | WhoScored-Saison-ID, z.B. '10365' fuer Bundesliga 2024/25 |

#### `read_season_stages`

Signatur: `read_season_stages(force_cache: bool = False) -> pd.DataFrame`

Stages (Phasen) einer Saison, z.B. Gruppenphase/K.o.-Runde bei Turnieren; bei Ligen genau eine Default-Stage mit stage=None. Index: (league, season). Wird intern von read_schedule genutzt.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | str (Index) | kanonische Liga-ID |
| `season` | str (Index) | Saison-Code |
| `region_id` | int64 | WhoScored-Region-ID |
| `league_id` | int64 | WhoScored-Turnier-ID |
| `season_id` | str | WhoScored-Saison-ID |
| `stage_id` | str | WhoScored-Stage-ID, z.B. '23471' (Bundesliga 24/25) |
| `stage` | object/str\|None | Stage-Name (None = Default-Stage der Liga) |

#### `read_schedule`

Signatur: `read_schedule(force_cache: bool = False) -> pd.DataFrame`

Kompletter Spielplan der gewaehlten Ligen/Saisons inkl. Ergebnissen, Karten, Torschuetzen-Incidents und Timing. Quelle: monatsweise Fixture-JSONs (/tournaments/{stage_id}/data/?d=YYYYMM), ~10-12 Requests pro Saison. Index: (league, season, game). Probe: 612 Zeilen (GER-Bundesliga 2324+2425) aus Cache. Enthaelt game_id als Schluessel fuer read_events/read_missing_players.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | str (Index) | kanonische Liga-ID |
| `season` | str (Index) | Saison-Code |
| `game` | str (Index) | Spiel-ID 'YYYY-MM-DD Heim-Gast', soccerdata-Konvention |
| `stage_id` | int64 | WhoScored-Stage-ID |
| `game_id` | int64 | WhoScored-Match-ID (Schluessel fuer read_events/read_missing_players) |
| `status` | int64 | Match-Status-Code (6 = beendet) |
| `start_time` | str | Anstoss lokale Zeit, ISO 'YYYY-MM-DDTHH:MM:SS' |
| `home_team_id` | int64 | WhoScored-Team-ID Heim |
| `home_team` | str | Heimteam (via teamname_replacements.json standardisierbar) |
| `home_yellow_cards` | int64 | gelbe Karten Heim |
| `home_red_cards` | int64 | rote Karten Heim |
| `away_team_id` | int64 | WhoScored-Team-ID Gast |
| `away_team` | str | Gastteam |
| `away_yellow_cards` | int64 | gelbe Karten Gast |
| `away_red_cards` | int64 | rote Karten Gast |
| `has_incidents_summary` | bool | Incidents (Tore/Karten) verfuegbar |
| `has_preview` | bool | Preview-Seite (fuer read_missing_players) verfuegbar |
| `score_changed_at` | str | Zeitstempel letzte Score-Aenderung |
| `elapsed` | str | Spielstand-Status, z.B. 'FT' |
| `last_scorer` | float64 | Seite des letzten Torschuetzen (1=Heim, 2=Gast, NaN) |
| `is_top_match` | bool | von WhoScored als Top-Spiel markiert |
| `home_team_country_code` | str | ISO-Laendercode Heim, z.B. 'de' |
| `away_team_country_code` | str | ISO-Laendercode Gast |
| `comment_count` | int64 | Anzahl User-Kommentare auf WhoScored |
| `is_lineup_confirmed` | bool | Aufstellungen bestaetigt |
| `is_stream_available` | bool | Stream-Flag |
| `match_is_opta` | bool | Flag fuer Opta-Detaildaten-Modus (auch bei Bundesliga False beobachtet, Events existieren trotzdem) |
| `home_team_country_name` | str | Land Heim, z.B. 'Germany' |
| `away_team_country_name` | str | Land Gast |
| `date` | datetime64[us, UTC] | Anstoss UTC (aus startTimeUtc geparst) |
| `home_score` | int64 | Endstand Heim |
| `away_score` | int64 | Endstand Gast |
| `incidents` | object (list[dict]) | Tor-/Karten-Ereignisse: minute, type, subType, playerName, playerId, participatingPlayerName, ... |
| `bets` | object | Wettquoten (meist None) |
| `aggregate_winner_field` | object | Gesamtsieger bei Hin-/Rueckspiel (None bei Liga) |
| `winner_field` | float64 | Sieger (1=Heim, 2=Gast, NaN=Remis) |
| `period` | int64 | Perioden-Code des Spielstatus (7 = Full Time) |
| `extra_result_field` | object | Zusatzergebnis (Verlaengerung etc., None bei Liga) |
| `home_extratime_score` | object | Stand n.V. Heim (None bei Liga) |
| `away_extratime_score` | object | Stand n.V. Gast |
| `home_penalty_score` | object | Elfmeterschiessen Heim |
| `away_penalty_score` | object | Elfmeterschiessen Gast |
| `started_at_utc` | str | tatsaechlicher Anstoss UTC |
| `first_half_ended_at_utc` | str | Halbzeitpfiff UTC |
| `second_half_started_at_utc` | str | Wiederanpfiff UTC |
| `stage` | object/str\|None | Stage-Name (None bei Liga-Default-Stage) |

#### `read_missing_players`

Signatur: `read_missing_players(match_id: int|list[int]|None = None, force_cache: bool = False) -> pd.DataFrame`

Verletzte/gesperrte/fragliche Spieler aus der Match-Preview-Seite (/Matches/{id}/Preview), VOR dem Spiel. Ohne match_id werden ALLE Spiele der gewaehlten Saisons gescrapt (1 Request pro Spiel!). ValueError wenn match_id nicht im gewaehlten Spielplan. Index: (league, season, game, team, player). Probe: 12 Zeilen fuer 2 gecachte Spiele.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | str (Index) | kanonische Liga-ID |
| `season` | str (Index) | Saison-Code |
| `game` | str (Index) | Spiel-ID |
| `team` | str (Index) | Teamname |
| `player` | str (Index) | Spielername |
| `game_id` | int64 | WhoScored-Match-ID |
| `player_id` | int64 | WhoScored-Spieler-ID |
| `reason` | str | Grund, z.B. 'injured', 'injured doubtful', 'suspended' |
| `status` | str | 'Out' oder 'Doubtful' |

#### `read_events (output_fmt='events', Default)`

Signatur: `read_events(match_id: int|list[int]|None = None, force_cache: bool = False, live: bool = False, output_fmt: str|None = 'events', retry_missing: bool = True, on_error: 'raise'|'skip' = 'raise') -> pd.DataFrame`

Opta-Eventstream pro Spiel aus JS-Variable require.config.params['args'].matchCentreData der Seite /Matches/{id}/Live. Ohne match_id ALLE Spiele der gewaehlten Saisons (zufaellige Reihenfolge, 1 Request/Spiel, ~10-15s). live=True umgeht den Cache (Live-Scraping). retry_missing=True versucht leere/null-Caches erneut. on_error='skip' ueberspringt Fehler statt ConnectionError zu werfen. output_fmt=None cached nur, gibt nichts zurueck. Index: (league, season, game). Probe: 1644 Events fuer Match 1834247. Koordinaten x/y/end_x/end_y im Opta-System 0-100 (Angriffsrichtung immer nach rechts fuer das agierende Team). ACHTUNG Issue #941: die eigene Event-ID (id/eventId) fehlt im formatierten Output, related_event_id ist daher nicht joinbar; Workaround: output_fmt='raw'.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | str (Index) | kanonische Liga-ID |
| `season` | str (Index) | Saison-Code |
| `game` | str (Index) | Spiel-ID 'YYYY-MM-DD Heim-Gast' |
| `game_id` | int64 | WhoScored-Match-ID |
| `period` | str | 'PreMatch', 'FirstHalf', 'SecondHalf', 'PostGame' (bei K.o.: auch ExtraTime/PenaltyShootout) |
| `minute` | int64 | Spielminute OHNE Nachspielzeit (45+2 -> 45) |
| `second` | float64 | Sekunde innerhalb der Minute |
| `expanded_minute` | int64 | fortlaufende Minute INKLUSIVE Nachspielzeit |
| `type` | str | Opta-Eventtyp (displayName). Beobachtet: Aerial, BallRecovery, BallTouch, BlockedPass, Card, Challenge, Claim, Clearance, CornerAwarded, Dispossessed, End, Error, FormationChange, FormationSet, Foul, Goal, Interception, KeeperPickup, MissedShots, OffsideGiven, OffsidePass, OffsideProvoked, Pass, PenaltyFaced, Punch, Save, SavedShot, ShieldBallOpp, ShotOnPost, Start, SubstitutionOff, SubstitutionOn, Tackle, TakeOn. Vollstaendiger Opta-Katalog: 84 Typen (siehe hinweise) |
| `outcome_type` | str | 'Successful' oder 'Unsuccessful' |
| `team_id` | int64 | WhoScored-Team-ID des agierenden Teams |
| `team` | str | Teamname (standardisiert) |
| `player_id` | float64 | WhoScored-Spieler-ID (NaN bei Team-Events) |
| `player` | str | Spielername (aus playerIdNameDictionary) |
| `x` | float64 | Start-X der Aktion, 0-100 (Opta-Koordinaten, 100 = gegnerisches Tor) |
| `y` | float64 | Start-Y der Aktion, 0-100 (0 = rechte Seitenlinie aus Angriffssicht) |
| `end_x` | float64 | End-X (Paesse/Clearances etc.), 0-100 |
| `end_y` | float64 | End-Y, 0-100 |
| `goal_mouth_y` | float64 | Y-Position des Schusses auf der Torlinie (nur Schuesse) |
| `goal_mouth_z` | float64 | Hoehe des Schusses am Tor (nur Schuesse) |
| `blocked_x` | float64 | X-Position, an der ein Schuss geblockt wurde |
| `blocked_y` | float64 | Y-Position des Blocks |
| `qualifiers` | object (list[dict]) | Opta-Qualifier: [{'type': {'displayName': str, 'value': int}, 'value': str?}]. 87 Namen in einem Spiel beobachtet, siehe hinweise fuer die Liste |
| `is_touch` | bool | Event ist eine Ballberuehrung |
| `is_shot` | object (bool/NaN) | Event ist ein Torschuss |
| `is_goal` | object (bool/NaN) | Event ist ein Tor |
| `card_type` | str | 'Yellow', 'Red', 'SecondYellow' (NaN sonst) |
| `related_event_id` | float64 | eventId eines verknuepften Events (z.B. Assist->Tor). Issue #941: im events-Format nicht aufloesbar, da eigene eventId fehlt |
| `related_player_id` | float64 | zweiter beteiligter Spieler (z.B. Assistgeber, gefoulter Spieler) |

#### `read_events (output_fmt='raw')`

Signatur: `read_events(..., output_fmt='raw') -> dict[int, list[dict]]`

Unveraenderte WhoScored-Event-Dicts pro game_id (dict: game_id -> Liste von Events). Enthaelt ALLE Felder inkl. id/eventId (Workaround fuer Issue #941) und satisfiedEventsTypes. Die zugrunde liegende Cache-Datei events/{league}_{season}/{game_id}.json enthaelt das komplette matchCentreData mit Top-Level-Keys: attendance, away, commonEvents, elapsed, etScore, events, expandedMaxMinute, expandedMinutes, ftScore, home, htScore, maxMinute, maxPeriod, minuteExpanded, periodCode, periodEndMinutes, periodMinuteLimits, pkScore, playerIdNameDictionary, referee, score, startDate, startTime, statusCode, timeStamp, timeoutInSeconds, venueName, weatherCode. home/away enthalten Lineups, Formationen und Spieler-Ratings. Probe: 1644 Events, Feldliste live gezaehlt.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `id` | int | global eindeutige Opta-Event-ID (in allen 1644 Events) |
| `eventId` | int | spielinterne Event-ID, Ziel von relatedEventId (in allen Events) |
| `minute` | int | Spielminute ohne Nachspielzeit |
| `second` | int | Sekunde (fehlt bei 2/1644 Events) |
| `expandedMinute` | int | Minute inkl. Nachspielzeit |
| `period` | dict {displayName, value} | Spielabschnitt (value: 1=FirstHalf, 2=SecondHalf, 14=PostGame, 16=PreMatch) |
| `type` | dict {displayName, value} | Opta-Eventtyp mit numerischem Code (z.B. 1=Pass, 16=Goal) |
| `outcomeType` | dict {displayName, value} | 1=Successful, 0=Unsuccessful |
| `teamId` | int | WhoScored-Team-ID |
| `playerId` | int | WhoScored-Spieler-ID (fehlt bei Team-Events) |
| `x` | float | Start-X 0-100 |
| `y` | float | Start-Y 0-100 |
| `endX` | float | End-X (nur bei Events mit Ballbewegung, 1179/1644) |
| `endY` | float | End-Y |
| `goalMouthY` | float | Torlinien-Y bei Schuessen (39/1644) |
| `goalMouthZ` | float | Hoehe am Tor bei Schuessen |
| `blockedX` | float | Block-Position X (26/1644) |
| `blockedY` | float | Block-Position Y |
| `qualifiers` | list[dict] | Opta-Qualifier, Struktur {'type': {'displayName', 'value'}, 'value': optional str} |
| `satisfiedEventsTypes` | list[int] | WhoScored-interne Event-Kategorien-IDs (fuer deren Statistik-Aggregation), nur im raw-Format |
| `isTouch` | bool | Ballberuehrung |
| `isShot` | bool | Torschuss (nur wenn true vorhanden, 39/1644) |
| `isGoal` | bool | Tor (5/1644) |
| `cardType` | dict {displayName, value} | Kartentyp (nur bei Card-Events) |
| `relatedEventId` | int | verknuepfte eventId (43/1644) |
| `relatedPlayerId` | int | zweiter beteiligter Spieler (43/1644) |
| `field` | str | nur bei Kommentar-Events (Start/End etc., 20/1644) |
| `minuteInfo` | str | Anzeige-Minute fuer Kommentar-Events |
| `satisfiers` | list | Zusatzinfo zu satisfiedEventsTypes (selten) |
| `text` | str | Kommentartext (nur Kommentar-Events) |
| `$idx / $len` | int | interne JS-Artefakte, ignorierbar (18/1644) |

#### `read_events (output_fmt='spadl')`

Signatur: `read_events(..., output_fmt='spadl') -> dict[int, pd.DataFrame]`

SPADL-Repraesentation (socceraction convert_to_actions): eine Zeile pro On-Ball-Aktion, Koordinaten in METERN auf 105x68-Feld, immer in Spielrichtung links->rechts des agierenden Teams. Rueckgabe dict game_id -> DataFrame. Nur IDs; Klartext via socceraction.spadl.add_names() (ergaenzt type_name, result_name, bodypart_name). Vokabulare: 23 actiontypes = pass, cross, throw_in, freekick_crossed, freekick_short, corner_crossed, corner_short, take_on, foul, tackle, interception, shot, shot_penalty, shot_freekick, keeper_save, keeper_claim, keeper_punch, keeper_pick_up, clearance, bad_touch, non_action, dribble, goalkick; 6 results = fail, success, offside, owngoal, yellow_card, red_card; 6 bodyparts = foot, head, other, head/other, foot_left, foot_right. Probe: 1718 Aktionen aus Match 1834247 (im isolierten venv, siehe bugs: im Projekt-venv aktuell ImportError).

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert). Detail: im Projekt-venv ImportError durch socceraction/pandera-Inkompatibilitaet mit numpy>=2 (siehe bugs); verifiziert in isoliertem venv mit numpy 1.26.4, pandas 2.3.3, pandera 0.17.2, multimethod<2

| Spalte | Typ | Bedeutung |
|---|---|---|
| `game_id` | int64 | WhoScored-Match-ID |
| `original_event_id` | object | Opta-Event-ID der Quell-Events |
| `period_id` | int64 | 1=1. HZ, 2=2. HZ, 3/4=Verlaengerung, 5=Elfmeterschiessen |
| `time_seconds` | float64 | Sekunden seit Beginn des Spielabschnitts |
| `team_id` | int64 | Team-ID |
| `player_id` | float64 | Spieler-ID |
| `start_x` | float64 | Start-X in Metern (0-105, Angriffsrichtung rechts) |
| `start_y` | float64 | Start-Y in Metern (0-68) |
| `end_x` | float64 | End-X in Metern |
| `end_y` | float64 | End-Y in Metern |
| `type_id` | int64 | SPADL-Aktionstyp-ID (0-22, siehe Vokabular in beschreibung) |
| `result_id` | int64 | Ergebnis-ID (0=fail, 1=success, 2=offside, 3=owngoal, 4=yellow_card, 5=red_card) |
| `bodypart_id` | int64 | Koerperteil-ID (0=foot, 1=head, 2=other, 3=head/other, 4=foot_left, 5=foot_right) |
| `action_id` | int64 | laufende Aktionsnummer im Spiel |

#### `read_events (output_fmt='atomic-spadl')`

Signatur: `read_events(..., output_fmt='atomic-spadl') -> dict[int, pd.DataFrame]`

Atomic-SPADL (socceraction convert_to_atomic): Aktionen atomarisiert (Pass und Ballannahme getrennt, Tore/Out/Offside als eigene Events), keine result-Spalte mehr, Bewegung als dx/dy. Zusaetzliche Typen gegenueber SPADL: receival, out, offside, goal, owngoal, yellow_card, red_card, corner, freekick (33 Typen gesamt). Klartext via socceraction.atomic.spadl.add_names(). Probe: 2902 atomare Aktionen aus Match 1834247 (isoliertes venv).

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert). Detail: gleiche Umgebungs-Einschraenkung wie spadl

| Spalte | Typ | Bedeutung |
|---|---|---|
| `game_id` | int64 | WhoScored-Match-ID |
| `original_event_id` | object | Opta-Event-ID |
| `action_id` | int64 | laufende Aktionsnummer |
| `period_id` | int64 | Spielabschnitt |
| `time_seconds` | float64 | Sekunden seit Abschnittsbeginn |
| `team_id` | int64 | Team-ID |
| `player_id` | float64 | Spieler-ID |
| `x` | float64 | Position X in Metern (105x68-Feld) |
| `y` | float64 | Position Y in Metern |
| `dx` | float64 | Ballbewegung Delta-X in Metern |
| `dy` | float64 | Ballbewegung Delta-Y in Metern |
| `type_id` | int64 | Atomic-SPADL-Typ-ID (33 Typen) |
| `bodypart_id` | int64 | Koerperteil-ID (wie SPADL) |

#### `read_events (output_fmt='loader')`

Signatur: `read_events(..., output_fmt='loader') -> socceraction.data.opta.OptaLoader`

Gibt einen OptaLoader (parser='whoscored') auf dem lokalen Event-Cache zurueck (benoetigt socceraction>=1.2.3, no_store nicht erlaubt). Der Loader/WhoScoredParser liefert aus derselben JSON-Datei 5 weitere Tabellen. Spaltenliste unten mit Tabellen-Praefix, hands-on aus Match 1834247 extrahiert (isoliertes venv). games(): 15 Spalten, teams(): 2, players(): 8, Substitutions: 6, playergamestats: 19 (inkl. WhoScored-Spieler-RATINGS pro Spiel!).

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert). Detail: gleiche Umgebungs-Einschraenkung wie spadl; Tabellen via WhoScoredParser direkt verifiziert

| Spalte | Typ | Bedeutung |
|---|---|---|
| `games.game_id` | int | Match-ID |
| `games.season_id` | str | Saison |
| `games.competition_id` | str | Liga |
| `games.game_day` | int | Spieltag |
| `games.game_date` | datetime | Anstoss |
| `games.home_team_id` | int | Heimteam-ID |
| `games.away_team_id` | int | Gastteam-ID |
| `games.home_score` | int | Tore Heim |
| `games.away_score` | int | Tore Gast |
| `games.duration` | int | Spieldauer in Minuten |
| `games.referee` | str | Schiedsrichter |
| `games.venue` | str | Stadion |
| `games.attendance` | int | Zuschauer |
| `games.home_manager` | str | Trainer Heim |
| `games.away_manager` | str | Trainer Gast |
| `teams.team_id` | int | Team-ID |
| `teams.team_name` | str | Teamname |
| `players.game_id` | int | Match-ID |
| `players.team_id` | int | Team-ID |
| `players.player_id` | int | Spieler-ID |
| `players.player_name` | str | Name |
| `players.is_starter` | bool | Startelf |
| `players.minutes_played` | int | Einsatzminuten |
| `players.jersey_number` | int | Rueckennummer |
| `players.starting_position` | str | Position in Startformation (z.B. 'DC', 'Sub') |
| `substitutions.game_id` | int | Match-ID |
| `substitutions.team_id` | int | Team-ID |
| `substitutions.period_id` | int | Spielabschnitt |
| `substitutions.period_milliseconds` | int | Zeitpunkt im Abschnitt (ms) |
| `substitutions.player_in_id` | int | eingewechselter Spieler |
| `substitutions.player_out_id` | int | ausgewechselter Spieler |
| `playergamestats.game_id` | int | Match-ID |
| `playergamestats.team_id` | int | Team-ID |
| `playergamestats.player_id` | int | Spieler-ID |
| `playergamestats.is_starter` | bool | Startelf |
| `playergamestats.minute_start` | int | Einsatzbeginn (Minute) |
| `playergamestats.minute_end` | int | Einsatzende (Minute) |
| `playergamestats.minutes_played` | int | Einsatzminuten |
| `playergamestats.jersey_number` | int | Rueckennummer |
| `playergamestats.position_code` | str | Positionscode |
| `playergamestats.ratings` | float | WhoScored-Matchrating des Spielers (finaler Wert) |
| `playergamestats.mvp` | bool | Man of the Match |
| `playergamestats.touches` | int | Ballkontakte |
| `playergamestats.possession` | float | Ballbesitzanteil |
| `playergamestats.passes_total` | int | Paesse gesamt |
| `playergamestats.passes_accurate` | int | angekommene Paesse |
| `playergamestats.clearances` | int | Klaerungen |
| `playergamestats.total_saves` | int | Paraden (Torhueter) |
| `playergamestats.collected` | int | abgefangene Baelle (Torhueter) |
| `playergamestats.parried_danger` | int | abgewehrte Gefahrensituationen (Torhueter) |

### Bekannte Bugs und Fallstricke

- **Problem:** read_schedule() wirft JSONDecodeError in soccerdata 1.9.0 (PyPI-Release): der Browser rendert die Fixture-JSON-Antwort als HTML mit <pre>-Tag, json.load scheitert.
  - **Fix:** BEHOBEN durch PR #944 (gemerged 2026-06-12): WhoScored._validate_page unwrappt JSON aus <pre>. Im installierten git-Stand (Commit b9143f3) ENTHALTEN und Probe erfolgreich. Wer PyPI 1.9.0 nutzt: pip install 'git+https://github.com/probberechts/soccerdata' bzw. auf naechstes Release warten.
  - Issue: https://github.com/probberechts/soccerdata/issues/940
- **Problem:** read_events(output_fmt='events') liefert related_event_id, aber NICHT die eigene Event-ID (id/eventId). related_event_id ist damit im formatierten Output nicht aufloesbar (Assist->Tor-Verknuepfung unmoeglich).
  - **Fix:** offen (Stand 2026-07-10). Workaround: output_fmt='raw' nutzen (enthaelt id UND eventId) und selbst formatieren, oder COLS_EVENTS/read_events lokal patchen (event_id-Spalte ergaenzen).
  - Issue: https://github.com/probberechts/soccerdata/issues/941
- **Problem:** ValueError "time data 'Aug' does not match format '%b'" in read_schedule/read_missing_players u.a., wenn die System-Locale nicht Englisch ist (strptime('%b') in SeasonCode/_is_complete parst englische Monatskuerzel aus LEAGUE_DICT locale-abhaengig).
  - **Fix:** offen. Workaround: englische Zeit-Locale erzwingen, z.B. import locale; locale.setlocale(locale.LC_TIME, 'C') vor dem Import, oder Prozess mit LC_ALL=C.UTF-8 starten. Auf dieser WSL-Maschine nicht reproduziert (Locale ist C/en).
  - Issue: https://github.com/probberechts/soccerdata/issues/909
- **Problem:** output_fmt 'spadl'/'atomic-spadl'/'loader' crasht im Projekt-venv: socceraction 1.5.3 pinnt pandera<0.18, und pandera 0.17.2 nutzt np.string_/np.float_ (in numpy>=2 entfernt) sowie multimethod.overload (in multimethod>=2 entfernt). Projekt-venv hat numpy 2.4.6, pandas 3.0.3, multimethod>=2. soccerdata faengt den ImportError und meldet irrefuehrend 'Please install socceraction'.
  - **Fix:** Hands-on verifizierter Workaround: separates venv fuer die SPADL-Konvertierung mit 'numpy<2' 'pandas<3' 'multimethod<2' socceraction (ergibt numpy 1.26.4, pandas 2.3.3, pandera 0.17.2). Ablauf: im Projekt-venv read_events(output_fmt=None) zum Cachen, dann im Zweit-venv socceraction.data.opta.parsers.WhoScoredParser + convert_to_actions/convert_to_atomic direkt auf events/{league}_{season}/{game_id}.json laufen lassen (exakt das macht soccerdata intern). Alternativ auf socceraction>1.5.3 mit numpy-2-Support warten.
  - Issue: https://pypi.org/project/socceraction/
- **Problem:** Incapsula/Imperva-Bot-Schutz: bei IP-Block wirft _validate_page WebDriverException 'Your IP is blocked'. Selenium-Stack generell fragil: uc_driver muss zur Chrome-Version passen (wird von seleniumbase automatisch nachgeladen), Erstaufruf nach Driver-Start dauert wegen Challenge lange (live gemessen 117s).
  - **Fix:** kein Fix noetig solange hoeflich gescrapt wird. Bei Block: proxy='tor' (Tor auf Port 9050) oder Proxy-Liste/Callable fuer Rotation. headless=False (Default) hilft gegen Detection. Cache konsequent nutzen (force_cache=True fuer abgeschlossene Saisons), Sleeps nicht reduzieren.

### Hinweise

- Performance live gemessen (2026-07-10, WSL2, Chrome 141): Driver-Init 2.1s, erster Request 117.1s (Incapsula-Warmup, einmalig pro Session), danach 13.6s pro Match-Event-Abruf (davon 5-10s eingebauter Sleep). Bundesliga-Saison (306 Spiele) Events: grob 60-90 min. Planung: Events einmal komplett cachen, danach ist alles offline.
- Koordinatensysteme: events/raw = Opta 0-100 (x,y,end_x,end_y, Angriffsrichtung des agierenden Teams immer nach rechts); spadl/atomic-spadl = Meter auf 105x68. Die vom Auftrag genannten start_x/start_y existieren nur im SPADL-Format, im events-Format heissen sie x/y.
- Vollstaendiger Opta-Eventtyp-Katalog (84 Typen, aus socceraction _eventtypesdf, type.value im raw-Format): 1 pass, 2 offside pass, 3 take on, 4 foul, 5 out, 6 corner awarded, 7 tackle, 8 interception, 9 turnover, 10 save, 11 claim, 12 clearance, 13 miss, 14 post, 15 attempt saved, 16 goal, 17 card, 18 player off, 19 player on, 20 player retired, 21 player returns, 22 player becomes goalkeeper, 23 goalkeeper becomes player, 24 condition change, 25 official change, 27 start delay, 28 end delay, 30 end, 32 start, 34 team set up, 35 player changed position, 36 player changed jersey number, 37 collection end, 38 temp_goal, 39 temp_attempt, 40 formation change, 41 punch, 42 good skill, 43 deleted event, 44 aerial, 45 challenge, 47 rescinded card, 49 ball recovery, 50 dispossessed, 51 error, 52 keeper pick-up, 53 cross not claimed, 54 smother, 55 offside provoked, 56 shield ball opp, 57 foul throw in, 58 penalty faced, 59 keeper sweeper, 60 chance missed, 61 ball touch, 63 temp_save, 64 resume, 65 contentious referee decision, 66 possession data, 67 50/50, 68 referee drop ball, 69 failed to block, 70 injury time announcement, 71 coach setup, 72 caught offside, 73 other ball contact, 74 blocked pass, 75 delayed start, 76 early end, 77 player off pitch, 78 temp card, 79 coverage interruption, 80 drop of ball, 81 obstacle, 83 attempted tackle, 84 deleted after review, 10000 offside given (soccerdata-Alias).
- Beobachtete Qualifier-Typen (87 in EINEM Bundesliga-Spiel, der volle Opta-Katalog hat >200): Angle, Assisted, BigChance, BigChanceCreated, Blocked, BlockedCross, BlockedX, BlockedY, BoxCentre, BoxLeft, BoxRight, CaptainPlayerId, Chipped, Collected, CornerTaken, Cross, Defensive, DirectFreekick, DivingSave, FastBreak, Feet, FirstTouch, FormationSlot, Foul, FreekickTaken, FromCorner, GoalKick, GoalMouthY, GoalMouthZ, Hands, Head, HeadPass, HighClaim, HighLeft, HighRight, IndirectFreekickTaken, IndividualPlay, IntentionalAssist, IntentionalGoalAssist, InvolvedPlayers, JerseyNumber, KeeperSaveInSixYard, KeeperSaveInTheBox, KeeperSaveObox, KeeperSaved, KeeperThrow, KeyPass, LayOff, LeadingToAttempt, LeftFoot, Length, Longball, LowCentre, LowLeft, LowRight, MissHigh, MissLeft, MissRight, Offensive, OppositeRelatedEvent, OtherBodyPart, OutOfBoxCentre, OutfielderBlock, OverRun, ParriedDanger, ParriedSafe, PassEndX, PassEndY, Penalty, PlayerCaughtOffside, PlayerPosition, RegularPlay, RelatedEventId, RightFoot, SetPiece, ShotAssist, SixYardBlock, SmallBoxCentre, SmallBoxRight, StandingSave, TeamFormation, TeamPlayerFormation, Throughball, ThrowIn, Volley, Yellow, Zone. Wichtig fuer Scouting: KeyPass, BigChance(Created), IntentionalGoalAssist, Throughball, Cross, Length/Angle (Passgeometrie), Zone.
- read_missing_players ohne match_id und read_events ohne match_id scrapen ALLE Spiele der gewaehlten Saisons in zufaelliger Reihenfolge. Fuer gezielte Abrufe immer match_id (aus read_schedule.game_id) uebergeben.
- Cache-Verhalten: force_cache=True erzwingt Cache auch fuer laufende Saisons; live=True (read_events) erzwingt Neu-Download. Abgeschlossene Saisons werden immer aus dem Cache bedient. SOCCERDATA_NOCACHE/NOSTORE/MAXAGE als Umgebungsvariablen. Vorhandener Cache dieser Maschine: GER-Bundesliga 2324+2425 Schedules komplett, 1 Event-Datei (1834247), 5 Previews.
- Chrome/WSL2: funktioniert headless-los (Default headless=False) ohne sichtbares Display via seleniumbase uc-Mode. path_to_browser='/usr/bin/google-chrome' explizit setzen.
- Team-/Spieler-Ratings: das WhoScored-Aushaengeschild (Ratings) steckt NICHT in read_events(events), sondern in matchCentreData home/away bzw. via OptaLoader/WhoScoredParser extract_playergamestats (Spalte ratings) aus derselben gecachten Datei.
- soccerdata-Instanz teilt sich Selenium-Driver: eine WhoScored-Instanz = ein Chrome-Prozess. Am Ende ws._driver.quit() aufrufen, sonst bleiben Chrome-Prozesse haengen.
- Achtung beim Nachinstallieren in dieses Projekt-venv: die socceraction-Installation hat numpy/pandas kurzzeitig zerlegt (uv-Resolver-Konflikt auf /mnt/c). Aktueller Stand repariert: numpy 2.4.6, pandas 3.0.3, soccerdata laeuft. socceraction 1.5.3 ist installiert, aber wegen pandera-Inkompatibilitaet nur ueber das Zweit-venv nutzbar (siehe bugs).

### Quellen

- https://github.com/probberechts/soccerdata
- https://soccerdata.readthedocs.io/en/latest/datasources/WhoScored.html
- https://github.com/probberechts/soccerdata/issues/940
- https://github.com/probberechts/soccerdata/pull/944
- https://github.com/probberechts/soccerdata/issues/941
- https://github.com/probberechts/soccerdata/issues/909
- https://socceraction.readthedocs.io/en/latest/documentation/spadl/SPADL.html
- https://www.whoscored.com

## 5. ESPN (site.api.espn.com) via soccerdata sd.ESPN

Verifikationsgrad: **live**

Live-Probe am 2026-07-10 mit soccerdata 1.9.0 (installierte Version = PyPI-latest): read_schedule, read_matchsheet und read_lineup real gegen die ESPN-API ausgefuehrt (ENG-Premier League, Saison 25-26, Spiel Liverpool vs. Bournemouth, game_id 740596). Alle Spaltenlisten stammen aus echten DataFrames. Zusaetzliche Raw-Probes: historische Tiefe (eng.1 2001/1997/1993, ger.1 2001/2003), Slug-Erweiterbarkeit (ger.2, uefa.champions), Summary eines 2001er-Spiels (Rosters + 28 Teamstats vorhanden).

### Status und Zugriff

**Status**

funktioniert (Live-Probe heute fehlerfrei). Ein offenes GitHub-Issue (#942, April 2026) meldet intermittierende HTTP-Fehler bei der laufenden Saison, in unserer Probe nicht reproduzierbar.

**Zugriff**

Inoffizielle, oeffentliche JSON-API: http://site.api.espn.com/apis/site/v2/sports/soccer/{liga_slug}/scoreboard?dates=YYYYMMDD und .../summary?event={id}. soccerdata nutzt tls_requests (TLS-Fingerprint-Client), kein Browser/Selenium noetig. Caching lokal in ~/soccerdata/data/ESPN (max_age via env SOCCERDATA_MAXAGE, Default: Cache verfaellt nie; laufende Saison wird immer frisch geladen, ausser force_cache=True).

**Auth**

Keine. Kein API-Key, kein Login, keine Cookies.

### Rate Limits

Kein offiziell dokumentiertes Limit (inoffizielle API). soccerdata drosselt ESPN NICHT (rate_limit=0, max_delay=0) und macht bei Fehlern bis zu 5 Retries ohne Backoff. Achtung Volumen: read_schedule = 1 Kalender-Request + 1 Request pro Spieltag (ca. 35-105 pro Liga-Saison); read_matchsheet/read_lineup ohne match_id = 1 Summary-Request pro Spiel (380 pro PL-Saison). Eigene Pausen einbauen und Cache nutzen. Issue #942 deutet auf gelegentliche serverseitige Blocks hin; proxy-Parameter (tor/Liste/Callable) als Ausweich vorhanden.

### Ligen-Abdeckung

Out of the box:

- ENG-Premier League (eng.1)
- ESP-La Liga (esp.1)
- FRA-Ligue 1 (fra.1)
- GER-Bundesliga (ger.1)
- ITA-Serie A (ita.1)

**Erweiterbarkeit**

Ja, ueber ~/soccerdata/config/league_dict.json mit ESPN-Slug (Schema {land}.{ebene}). Live verifiziert: ger.2 (2. Bundesliga) liefert Scoreboard mit flachem Datums-Kalender und funktioniert daher mit read_schedule. Weitere bekannte ESPN-Slugs (Doku/API-Konvention, nicht alle einzeln geprobt): eng.2, eng.3, eng.4, esp.2, ita.2, fra.2, ned.1, por.1, sco.1, tur.1, usa.1, mex.1, bra.1, arg.1 sowie Pokale wie uefa.champions, uefa.europa, eng.fa, ger.dfb_pokal. WICHTIG: Pokal-/Turnier-Wettbewerbe (live verifiziert an uefa.champions) liefern den Kalender als verschachtelte Objekte statt Datums-Strings, read_schedule crasht dann beim strptime. Kalenderjahr-Ligen (MLS, Brasilien) sind ebenfalls inkompatibel, weil read_schedule den Saisonstart auf den 1. Juli hardcodet und skey[:2] als Jahr interpretiert. Praktisch erweiterbar sind also nur nationale Aug-Mai-Ligen. Fuer die deutsche 2. Bundesliga ein Beispiel-Eintrag: {"GER-2. Bundesliga": {"ESPN": "ger.2", "season_start": "Aug", "season_end": "May"}}.

### Saisontiefe

Live verifiziert: Premier League ab Saison 2001/02 (Scoreboard 2001-08-25: 7 Events) und Bundesliga ab 2001/02 (2001-07-28: 7 Events). 1997/98 und 1993/94 liefern 0 Events. Auch alte Spiele haben volle Daten: Summary eines PL-Spiels von 2001 enthielt beide Rosters und 28 Team-Statistiken. Faustwert fuer Big-5: ca. 2001/02 bis heute, Detailtiefe (Lineups/Stats) kann in fruehen Saisons lueckenhaft sein.

### Reader, Tabellen und Endpoints

#### `available_leagues`

Signatur: `ESPN.available_leagues() -> list[str] (classmethod)`

Liste der kanonischen Liga-IDs, die fuer ESPN konfiguriert sind (Basis-Dict plus league_dict.json). Kein HTTP-Request.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

Keine Spaltentabelle: liefert keinen DataFrame mit Datenspalten (siehe Beschreibung).

#### `read_schedule`

Signatur: `read_schedule(force_cache: bool = False) -> pd.DataFrame`

Spielplan fuer alle gewaehlten Ligen und Saisons. Laedt zuerst den Saisonkalender (Scoreboard vom 1. Juli), dann pro Spieltag ein Scoreboard. Fuer die laufende Saison wird der Cache ignoriert, ausser force_cache=True. ACHTUNG: enthaelt KEINE Ergebnisse/Tore, nur Paarungen, Termin und IDs. Requests: 1 + Anzahl Spieltage pro Liga-Saison.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | index (str) | Kanonische Liga-ID, z.B. ENG-Premier League |
| `season` | index (str) | Saison-Code 4-stellig, z.B. 2526 fuer 2025/26 |
| `game` | index (str) | Kanonische Spiel-ID 'YYYY-MM-DD Heim-Gast', z.B. '2025-08-15 Liverpool-AFC Bournemouth'. Join-Schluessel zu anderen soccerdata-Quellen |
| `date` | datetime64[us, UTC] | Anstosszeitpunkt in UTC |
| `home_team` | str | Heimteam (durch teamname_replacements.json normalisierbar) |
| `away_team` | str | Gastteam (normalisierbar) |
| `game_id` | int64 | ESPN Event-ID, Parameter fuer read_matchsheet/read_lineup und die summary-API |
| `league_id` | str | ESPN-Liga-Slug, z.B. eng.1 |

#### `read_matchsheet`

Signatur: `read_matchsheet(match_id: Optional[int | list[int]] = None) -> pd.DataFrame`

Team-Boxscore pro Spiel: 2 Zeilen pro Spiel (Heim/Gast) mit Venue-Infos und den ESPN-Team-Statistiken. Ruft intern read_schedule() auf und laedt dann pro Spiel die Summary (1 Request, gecacht, wird von read_lineup wiederverwendet). Ohne match_id werden ALLE Spiele der gewaehlten Ligen/Saisons geladen. ValueError, wenn match_id nicht im Schedule liegt. Die Statistik-Spalten sind dynamisch (Union der von ESPN je Spiel gelieferten stats); die 28 unten sind der Standard-Satz, live verifiziert (identischer Satz auch bei einem 2001er-Spiel). Alle Stat-Werte kommen als String (displayValue), fuer Analysen selbst casten.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | index (str) | Kanonische Liga-ID |
| `season` | index (str) | Saison-Code |
| `game` | index (str) | Kanonische Spiel-ID |
| `team` | index (str) | Teamname (displayName, normalisierbar) |
| `is_home` | bool | True fuer die Heimmannschaft |
| `venue` | str | Stadionname (fullName), None falls fehlend |
| `attendance` | int64 | Zuschauerzahl |
| `capacity` | object | Stadionkapazitaet, bei ESPN meist None |
| `roster` | object (list[dict]) | Roher ESPN-Roster als JSON-Liste (athlete mit id/displayName, jersey, position, starter, subbedIn/Out, stats). Nuetzlich, wenn man mehr braucht als read_lineup aufbereitet, z.B. Rueckennummern oder ESPN-Spieler-IDs |
| `fouls_committed` | str | Begangene Fouls des Teams |
| `yellow_cards` | str | Gelbe Karten |
| `red_cards` | str | Rote Karten |
| `offsides` | str | Abseitsstellungen |
| `won_corners` | str | Herausgeholte Ecken |
| `saves` | str | Paraden des Teams (Torwart) |
| `possession_pct` | str | Ballbesitz in Prozent (z.B. '61.2') |
| `total_shots` | str | Torschuesse gesamt |
| `shots_on_target` | str | Schuesse aufs Tor |
| `shot_pct` | str | Anteil Schuesse aufs Tor (0-1, z.B. '0.5') |
| `penalty_kick_goals` | str | Elfmetertore |
| `penalty_kick_shots` | str | Elfmeterversuche |
| `accurate_passes` | str | Angekommene Paesse |
| `total_passes` | str | Paesse gesamt |
| `pass_pct` | str | Passquote (0-1) |
| `accurate_crosses` | str | Angekommene Flanken |
| `total_crosses` | str | Flanken gesamt |
| `cross_pct` | str | Flankenquote (0-1) |
| `total_long_balls` | str | Lange Baelle gesamt |
| `accurate_long_balls` | str | Angekommene lange Baelle |
| `longball_pct` | str | Quote langer Baelle (0-1) |
| `blocked_shots` | str | Geblockte Schuesse |
| `effective_tackles` | str | Erfolgreiche Tacklings |
| `total_tackles` | str | Tacklings gesamt |
| `tackle_pct` | str | Tackling-Quote (0-1) |
| `interceptions` | str | Abgefangene Baelle |
| `effective_clearance` | str | Erfolgreiche Klaerungen |
| `total_clearance` | str | Klaerungen gesamt |

#### `read_lineup`

Signatur: `read_lineup(match_id: Optional[int | list[int]] = None) -> pd.DataFrame`

Aufstellungen pro Spiel: 1 Zeile pro Spieler (Startelf UND eingewechselte/nicht eingesetzte Bankspieler, ca. 40 Zeilen pro Spiel). Gleiche Summary-Requests wie read_matchsheet (Cache wird geteilt). Einsatzminuten sind aus sub_in/sub_out ableitbar. Spieler ohne Lineup-Daten (z.B. abgesagte Spiele) werden mit Log-Hinweis uebersprungen. Die Stat-Spalten sind dynamisch (Union von p['stats']); unten der live verifizierte Standard-Satz, GK-Spalten sind bei Feldspielern NaN. Werte kommen als float (numerischer value, nicht displayValue).

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | index (str) | Kanonische Liga-ID |
| `season` | index (str) | Saison-Code |
| `game` | index (str) | Kanonische Spiel-ID |
| `team` | index (str) | Teamname |
| `player` | index (str) | Spielername (athlete.displayName). Achtung: keine ESPN-Spieler-ID in den Spalten, fuer IDs matchsheet.roster nutzen |
| `is_home` | bool | True fuer Spieler der Heimmannschaft |
| `position` | str | Positionsname, z.B. 'Right Back', 'Center Right Midfielder', None falls unbekannt |
| `formation_place` | str | Slot-Nummer in der Formation (z.B. '1' Torwart, '2' RV), '0' fuer Bankspieler |
| `sub_in` | object | 'start' = Startelf, int = Einwechselminute (Nachspielzeit wird addiert, 45+3 -> 48), None = nicht eingesetzt |
| `sub_out` | object | 'end' = durchgespielt bzw. bis Ende, int = Auswechselminute, None = nicht eingesetzt |
| `appearances` | float64 | Einsatz in diesem Spiel (1.0/0.0) |
| `fouls_committed` | float64 | Begangene Fouls |
| `fouls_suffered` | float64 | Erlittene Fouls |
| `own_goals` | float64 | Eigentore |
| `red_cards` | float64 | Rote Karten |
| `sub_ins` | float64 | Einwechslungen (0/1) |
| `yellow_cards` | float64 | Gelbe Karten |
| `goal_assists` | float64 | Torvorlagen |
| `shots_on_target` | float64 | Schuesse aufs Tor |
| `total_goals` | float64 | Tore |
| `total_shots` | float64 | Torschuesse gesamt |
| `offsides` | float64 | Abseitsstellungen |
| `goals_conceded` | float64 | Gegentore (nur Torhueter, sonst NaN) |
| `saves` | float64 | Paraden (nur Torhueter, sonst NaN) |
| `shots_faced` | float64 | Schuesse aufs eigene Tor (nur Torhueter, sonst NaN) |

### Bekannte Bugs und Fallstricke

- **Problem:** Kein read_leagues/read_seasons: anders als FBref hat sd.ESPN diese Methoden nicht (nur read_schedule, read_matchsheet, read_lineup, available_leagues). Live per dir(sd.ESPN) verifiziert.
  - **Fix:** available_leagues() fuer Ligen nutzen; Saisonlisten selbst fuehren (Tiefe ca. 2001/02+).
- **Problem:** Offen: intermittierende ConnectionError/HTTPError beim Scoreboard der laufenden Saison ('ESPN can't read current season data', gemeldet 2026-04-28). In unserer Live-Probe am 2026-07-10 fuer Saison 25-26 NICHT reproduzierbar.
  - **Fix:** Kein offizieller Fix. Workarounds: spaeter erneut versuchen, proxy-Parameter (tor/Proxy-Liste) nutzen, abgeschlossene Saisons mit force_cache=True aus dem Cache lesen.
  - Issue: https://github.com/probberechts/soccerdata/issues/942
- **Problem:** Pokal-/Turnier-Wettbewerbe (z.B. uefa.champions) per league_dict.json crashen read_schedule: ESPN liefert dort den Kalender als verschachtelte Objekte (label/entries/startDate) statt flacher Datums-Strings, strptime wirft TypeError/ValueError. Live am uefa.champions-Scoreboard verifiziert.
  - **Fix:** Nur nationale Aug-Mai-Ligen ergaenzen (ger.2 live verifiziert: flacher Kalender). Fuer Pokale die Scoreboard-API direkt mit eigenen Datumslisten abfragen.
- **Problem:** Kalenderjahr-Ligen (MLS usa.1, bra.1) sind mit read_schedule inkompatibel: der Code hardcodet den Kalenderabruf auf den 1. Juli und interpretiert skey[:2] als Jahrhundert-Jahr, single-year Saison-Codes ('2024') ergeben falsche Start-Daten (Code-Analyse espn.py Zeilen 92-98).
  - **Fix:** Nicht per Konfiguration loesbar, direkte API-Abfrage noetig.
- **Problem:** Historisch (in 1.9.0 gefixt): KeyError 'attendance' in read_matchsheet (#143), KeyError 'roster' bei abgesagten/verschobenen Spielen (#140), neues Roster-Format (#482, PR #490).
  - **Fix:** Installierte Version 1.9.0 enthaelt alle Fixes (data['gameInfo'].get('attendance'), rosters[i].get('roster'), bool/dict-Handling fuer subbedIn/subbedOut).
  - Issue: https://github.com/probberechts/soccerdata/issues/143
- **Problem:** Kein Throttling und Retry ohne Backoff: 5 sofortige Wiederholungen bei Fehlern koennen serverseitige Blocks verschaerfen.
  - **Fix:** Selbst drosseln: nach Instanziierung espn.rate_limit und espn.max_delay setzen (Attribute existieren am Reader, Default 0), oder Abrufe batchen und den Cache maximal nutzen.

### Hinweise

- Nutzen fuer SquadVector: 1) Lineups/Einsatzzeiten: read_lineup ist die guenstigste Quelle fuer Startelf, Ein-/Auswechselminuten und Formations-Slots ohne Browser, ideal um Einsatzminuten pro Spieler zu berechnen. 2) Spielplaene als Fallback zu FBref (game_id + kanonische 'game'-ID als Join-Schluessel). 3) Team-Boxscores (28 Stats) als Ergaenzung/Validierung.
- Grenzen: read_schedule enthaelt KEINE Ergebnisse/Tore (Endstand muss aus anderer Quelle oder ueber lineup total_goals aggregiert werden). Keine xG, keine Event-Daten, Spieler-Stats pro Spiel sind duenn (keine Paesse/Zweikaempfe auf Spielerebene). Keine deutsche 2. Liga out-of-the-box (aber per Config ergaenzbar, Slug ger.2 live verifiziert).
- Der 'game'-Index (YYYY-MM-DD Heim-Gast) ist soccerdata-weit einheitlich und mit teamname_replacements.json normalisierbar, dadurch gut mit FBref/Understat-Readern joinbar.
- seasons akzeptiert '16-17', 2016, '2016-17', '1617', [14, 15, 16]; ohne Angabe werden die letzten 5 Saisons gewaehlt. Interner Code ist 4-stellig ('2526').
- Volumen-Rechnung Big 5, eine Saison: Schedule ca. 40-105 Requests je Liga (1x, danach Cache), Matchsheets+Lineups ca. 380 Summary-Requests je Liga (geteilt zwischen beiden Readern). Komplette Big-5-Saison also ca. 2100 Requests einmalig.
- API laeuft ueber http:// (kein TLS) im Library-Code; die Endpunkte sind auch per https erreichbar. Kein Auth, aber inoffiziell: Struktur kann sich jederzeit aendern.
- matchsheet.roster enthaelt die rohen ESPN-Athlete-Objekte inkl. ESPN-Spieler-IDs und Rueckennummern, falls stabile IDs fuer Entity-Matching gebraucht werden.

### Quellen

- https://soccerdata.readthedocs.io/en/latest/datasources/ESPN.html
- https://github.com/probberechts/soccerdata/blob/master/soccerdata/espn.py
- https://github.com/probberechts/soccerdata/issues/942
- https://github.com/probberechts/soccerdata/issues/143
- https://github.com/probberechts/soccerdata/issues/140
- https://github.com/probberechts/soccerdata/issues/482
- http://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/scoreboard?dates=20250815
- http://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/summary?event=740596

## 6. SoFIFA (sofifa.com) via soccerdata sd.SoFIFA

Verifikationsgrad: **live**

Stand der Probe: 2026-07-10, soccerdata 1.9.0, Python 3.11, Chrome /usr/bin/google-chrome (WSL2)

### Status und Zugriff

**Status**

funktionsfaehig. Live-Probe (1 Request, uc-Chrome headless) kam ohne Cloudflare-Block durch und lieferte alle 36 Player-Scores. Alle 6 Reader per Cache-Probes verifiziert. Zwei praxisrelevante Fallstricke: Sprach-Lokalisierung der Seiten (bricht read_player_ratings) und Cloudflare-Challenge beim allerersten Request (Issue #947, korrumpiert den Cache).

**Zugriff**

Selenium-Scraping (seleniumbase uc-Mode, undetected Chrome) ueber sd.SoFIFA. HTML-Seiten + 1 JSON-Endpoint (https://sofifa.com/api/league). Cache in ~/soccerdata/data/SoFIFA (HTML-Dateien, werden ohne max_age unbegrenzt wiederverwendet). Kein plain-requests moeglich (Cloudflare).

**Auth**

Keine Registrierung/API-Keys. Aber Cloudflare-Bot-Schutz: Browser (uc-Mode) zwingend, plain HTTP-Clients bekommen 403/Challenge (Historie: Issues #890, #894).

### Rate Limits

Keine offiziellen Limits dokumentiert. soccerdata hardcodet self.rate_limit=1 (1s Sleep nach jedem Request, max_delay=0, nicht per Konstruktor konfigurierbar; nur per Attribut-Override nach Init). Download-Retry-Loop: 5 Versuche mit 0/10/20/30/40s Backoff, bei Fehler wird der Chrome-Driver neu gestartet. Empfehlung: rate_limit nachtraeglich auf >=3-7s setzen und Cache konsequent nutzen, sonst Cloudflare-Block-Risiko.

### Ligen-Abdeckung

Out of the box:

- ENG-Premier League (SoFIFA lg=13)
- ESP-La Liga (SoFIFA lg=53)
- FRA-Ligue 1 (SoFIFA lg=16)
- GER-Bundesliga (SoFIFA lg=19)
- ITA-Serie A (SoFIFA lg=31)

**Erweiterbarkeit**

Ja, per ~/soccerdata/config/league_dict.json (Key 'SoFIFA' mit Wert im Format '[Nation] Liganame', muss exakt dem /api/league-Namen entsprechen). Der /api/league-Endpoint (FC 26, live gecacht 2026-07-08) listet 52 Ligen: England (Premier League, Championship, League One, League Two), Deutschland (Bundesliga, 2. Bundesliga, 3. Liga), Spanien (La Liga, La Liga 2), Italien (Serie A, Serie B), Frankreich (Ligue 1, Ligue 2), Portugal Primeira Liga, Niederlande Eredivisie, Belgien Pro League, Tuerkei Sueper Lig, Schottland Premiership, Oesterreich Bundesliga, Schweiz Super League, Daenemark Superliga, Schweden Allsvenskan, Norwegen Eliteserien, Finnland Veikkausliiga, Polen Ekstraklasa, Tschechien Prvni liga, Kroatien HNL, Ungarn NB I, Rumaenien Liga I, Griechenland Super League, Ukraine Premier League, Zypern 1. Division, Aserbaidschan Premyer Liqa, Irland Premier Division, USA MLS, Argentinien Liga Profesional, Brasilien Serie A, Chile, Kolumbien, Ecuador, Bolivien, Paraguay, Peru, Uruguay, Venezuela, Mexiko fehlt in FC 26 (Liga MX nicht lizenziert), Saudi Pro League, UAE Pro League, China Super League, Japan fehlt, Korea K League 1, Indien Super League, Thailand League 1, Australien A-League. Wichtig fuer SquadVector: 2. Bundesliga und 3. Liga sind verfuegbar, aber nicht vorkonfiguriert. Aeltere FIFA-Editionen haben teils andere Ligasets. Frauen-Ligen werden von soccerdata nicht unterstuetzt (Issue #702, offen).

**deutsche_ligen_ids**

- **Bundesliga:** 19
- **2. Bundesliga:** 20
- **3. Liga:** 2076
- **hinweis:** IDs direkt aus dem gecachten /api/league-Response verifiziert; Scraping-Durchlauf in dieser Session nur fuer lg=19

### Saisontiefe

Sehr tief: 859 Versionen von FIFA 07 (version_id 70001, Update 30.08.2006) bis FC 26 (version_id 260043, Update 08.07.2026). Eine Edition = eine Saison. Updates pro Edition: FIFA 07-12 nur je 2 Snapshots, ab FIFA 13 dichte Roster-Updates (FIFA 13: 34, FIFA 17: 99, FIFA 18: 84, FC 24: 51, FC 25: 44, FC 26 bisher: 43). Update-Zyklus aktuell ca. woechentlich bis zweiwoechentlich. Historische Ratings jeder Version per versions-Parameter abrufbar (int oder Liste von version_ids, 'all', 'latest').

### Reader, Tabellen und Endpoints

#### `read_leagues`

Signatur: `read_leagues() -> pd.DataFrame`

Ausgewaehlte Ligen mit SoFIFA-Liga-IDs, Quelle ist der JSON-Endpoint /api/league. Index: league.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | str (Index) | soccerdata-Ligacode, z. B. 'GER-Bundesliga' |
| `league_id` | int | SoFIFA-interne Liga-ID (13=Premier League, 19=Bundesliga, 31=Serie A, 53=La Liga, 16=Ligue 1), wird in /teams?lg={id} verwendet |

#### `read_versions`

Signatur: `read_versions(max_age: int | timedelta = 1) -> pd.DataFrame`

Alle FIFA-Editionen und deren Roster-Updates (Versionen). Wird auch im Konstruktor aufgerufen (versions-Parameter: 'latest' Default, 'all', int, list[int]). max_age steuert, wie alt die gecachte Startseite/Update-Liste sein darf, bevor neu geladen wird (nur fuer die neueste Edition; aeltere Editionen werden unbegrenzt gecacht). Index: version_id.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `version_id` | int (Index) | SoFIFA-Versions-ID, Schema {edition}{laufnummer}, z. B. 260043 = FC 26 Update 43. Wird als r={id} in allen URLs verwendet |
| `fifa_edition` | str | Editionsname: 'FIFA 07' bis 'FIFA 23', dann 'FC 24', 'FC 25', 'FC 26' |
| `update` | str | Datum des Roster-Updates als String. ACHTUNG lokalisiert: mit deutscher Browser-Locale '08.07.2026', auf Englisch 'Jul 8, 2026'. Kein ISO-Format, selbst parsen |

#### `read_teams`

Signatur: `read_teams() -> pd.DataFrame`

Alle Teams der ausgewaehlten Ligen je Version (URL /teams?lg={id}&r={version}&set=true). Index: team_id. Probe: 18 Bundesliga-Teams FC 26.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `team_id` | int (Index) | SoFIFA/EA-Team-ID (z. B. 21 = FC Bayern Muenchen), stabil ueber Editionen |
| `team` | str | Teamname, per TEAMNAME_REPLACEMENTS standardisierbar (~/soccerdata/config/teamname_replacements.json) |
| `league` | str | soccerdata-Ligacode |
| `fifa_edition` | str | Edition der Version (aus read_versions gemergt) |
| `update` | str | Update-Datum der Version (lokalisierter String) |

#### `read_players`

Signatur: `read_players(team: str | list[str] | None = None) -> pd.DataFrame`

Spielerliste (IDs + Namen) aller Teams der ausgewaehlten Ligen, 1 Request pro Team und Version (URL /team/{team_id}/?r={version}&set=true). team-Filter matcht auf standardisierte Teamnamen; falscher Name wirft ValueError 'No data found for the given teams in the selected seasons' (Probe: 'Bayern Muenchen' schlug fehl, 'FC Bayern Muenchen' lieferte 33 Spieler). Index: player_id.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert). Detail: Erster Versuch mit team='Bayern München' -> ValueError (Name muss exakt dem standardisierten SoFIFA-Teamnamen entsprechen)

| Spalte | Typ | Bedeutung |
|---|---|---|
| `player_id` | int (Index) | SoFIFA/EA-Spieler-ID (z. B. 167495 = Manuel Neuer), stabil ueber Editionen, Schluessel fuer read_player_ratings |
| `player` | str | Voller Spielername (aus data-tippy-content, z. B. 'Manuel Neuer') |
| `team` | str | Teamname |
| `league` | str | soccerdata-Ligacode |
| `fifa_edition` | str | Edition der Version |
| `update` | str | Update-Datum der Version (lokalisierter String) |

#### `read_team_ratings`

Signatur: `read_team_ratings() -> pd.DataFrame`

Team-Ratings aller Teams der ausgewaehlten Ligen, 1 Request pro Liga und Version (URL /teams?lg={id}&r={version}&set=true&showCol[]=...). Index: (league, team). ACHTUNG: Spaltenverfuegbarkeit haengt an der Edition. FC 24/25/26 liefern nur noch overall, attack, midfield, defence, transfer_budget, club_worth, players, starting_xi_average_age; alle Taktik-/Prestige-Spalten und whole_team_average_age sind dort None (EA hat Team-Taktikattribute entfernt). Bis FIFA 23 (verifiziert am Cache von version 230012) sind alle 23 Rating-Spalten gefuellt.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert). Detail: In FC 26: 15 von 23 Rating-Spalten None (edition-bedingt, kein Scraper-Fehler)

| Spalte | Typ | Bedeutung |
|---|---|---|
| `league` | str (Index) | soccerdata-Ligacode |
| `team` | str (Index) | Teamname (standardisiert) |
| `overall` | str (Zahl 0-99) | Team-Gesamtstaerke im Spiel |
| `attack` | str (Zahl 0-99) | Angriffs-Rating |
| `midfield` | str (Zahl 0-99) | Mittelfeld-Rating |
| `defence` | str (Zahl 0-99) | Abwehr-Rating |
| `transfer_budget` | str (z. B. '€8.5M') | Transferbudget im Karrieremodus (Spielwert, kein realer Etat) |
| `club_worth` | str (z. B. '€48.2M') | Vereinswert im Spiel |
| `build_up_speed` | str \| None | Spielaufbau-Tempo (Taktikwert; nur bis FIFA 23, ab FC 24 None) |
| `build_up_dribbling` | str \| None | Spielaufbau-Dribbling (nur bis FIFA 23) |
| `build_up_passing` | str \| None | Spielaufbau-Passspiel (nur bis FIFA 23) |
| `build_up_positioning` | str \| None | Spielaufbau-Positionierung (nur bis FIFA 23) |
| `chance_creation_crossing` | str \| None | Chancenkreation Flanken (nur bis FIFA 23) |
| `chance_creation_passing` | str \| None | Chancenkreation Passspiel (nur bis FIFA 23) |
| `chance_creation_shooting` | str \| None | Chancenkreation Abschluss (nur bis FIFA 23) |
| `chance_creation_positioning` | str \| None | Chancenkreation Positionierung (nur bis FIFA 23) |
| `defence_aggression` | str \| None | Defensive Aggressivitaet (nur bis FIFA 23) |
| `defence_pressure` | str \| None | Defensives Pressing (nur bis FIFA 23) |
| `defence_team_width` | str \| None | Defensive Breite (nur bis FIFA 23) |
| `defence_defender_line` | str \| None | Abwehrlinie Cover/Offside (nur bis FIFA 23) |
| `defence_domestic_prestige` | str \| None | Nationales Prestige 1-10 (nur bis FIFA 23) |
| `international_prestige` | str \| None | Internationales Prestige 1-10 (nur bis FIFA 23) |
| `players` | str (Zahl) | Kadergroesse |
| `starting_xi_average_age` | str (z. B. '25.00') | Durchschnittsalter der Start-Elf |
| `whole_team_average_age` | str \| None | Durchschnittsalter Gesamtkader (nur bis FIFA 23, ab FC 24 None) |
| `fifa_edition` | str | Edition der Version |
| `update` | str | Update-Datum der Version (lokalisierter String) |

#### `read_player_ratings`

Signatur: `read_player_ratings(team: str | list[str] | None = None, player: int | list[int] | None = None) -> pd.DataFrame`

Detail-Ratings pro Spieler, 1 Request pro Spieler und Version (URL /player/{player_id}/?r={version}&set=true). Ohne player-Argument werden erst alle Spieler via read_players ermittelt (teuer: Big-5 komplett = ca. 3000 Seiten pro Version). Index: player (NAME, nicht ID; Namenskollisionen moeglich, besser mit player=IDs arbeiten und selbst mergen). Live verifiziert mit hl=en-US: alle 36 Scores extrahiert (Neuer FC 26: Overall 82, Potential 82, GK Reflexes 79). Alle Score-Werte sind Strings 0-99.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert). Detail: Cache-Probe mit deutsch lokalisierter Seite: 33 von 36 Scores None, weil die XPath-Extraktion englische Labels matcht (nur 'Volleys', 'Dribbling', 'Balance' sind auf Deutsch identisch). Live-Probe mit &hl=en-US: 36/36 ok. Siehe bugs[1]

| Spalte | Typ | Bedeutung |
|---|---|---|
| `player` | str (Index) | Voller Spielername von der Profilseite (z. B. 'Manuel Peter Neuer'), NICHT die player_id |
| `fifa_edition` | str | Edition der Version |
| `update` | str | Update-Datum der Version (lokalisierter String) |
| `overallrating` | str (0-99) | FIFA-Gesamtstaerke (OVR) im jeweiligen Update |
| `potential` | str (0-99) | Maximal erreichbares Overall laut EA (Talent-Indikator) |
| `crossing` | str (0-99) | Flanken |
| `finishing` | str (0-99) | Abschluss im Strafraum |
| `headingaccuracy` | str (0-99) | Kopfballpraezision |
| `shortpassing` | str (0-99) | Kurzpassspiel |
| `volleys` | str (0-99) | Volley-Abnahmen |
| `dribbling` | str (0-99) | Dribbling |
| `curve` | str (0-99) | Effet-/Schnittbaelle |
| `fk_accuracy` | str (0-99) | Freistosspraezision |
| `longpassing` | str (0-99) | Langes Passspiel |
| `ballcontrol` | str (0-99) | Ballkontrolle/-annahme |
| `acceleration` | str (0-99) | Antritt/Beschleunigung |
| `sprintspeed` | str (0-99) | Endgeschwindigkeit |
| `agility` | str (0-99) | Wendigkeit |
| `reactions` | str (0-99) | Reaktionsschnelligkeit |
| `balance` | str (0-99) | Koerperbalance |
| `shotpower` | str (0-99) | Schusskraft |
| `jumping` | str (0-99) | Sprungkraft |
| `stamina` | str (0-99) | Ausdauer |
| `strength` | str (0-99) | Koerperliche Staerke/Zweikampf |
| `longshots` | str (0-99) | Distanzschuesse |
| `aggression` | str (0-99) | Aggressivitaet/Einsatzwille |
| `interceptions` | str (0-99) | Abfangen von Paessen |
| `positioning` | str (0-99) | Offensives Stellungsspiel |
| `vision` | str (0-99) | Uebersicht/Spielintelligenz |
| `penalties` | str (0-99) | Elfmeter |
| `composure` | str (0-99) | Nervenstaerke unter Druck |
| `defensiveawareness` | str (0-99) | Defensives Stellungsspiel (frueher 'Marking') |
| `standingtackle` | str (0-99) | Tackling im Stand |
| `slidingtackle` | str (0-99) | Graetsche |
| `gk_diving` | str (0-99) | Torwart: Hechten |
| `gk_handling` | str (0-99) | Torwart: Fangsicherheit |
| `gk_kicking` | str (0-99) | Torwart: Abstoss/Abschlag |
| `gk_positioning` | str (0-99) | Torwart: Stellungsspiel |
| `gk_reflexes` | str (0-99) | Torwart: Reflexe |

### Bekannte Bugs und Fallstricke

- **Problem:** Cloudflare-Challenge beim ersten Request: die Challenge-Seite ('Performing security verification') wird als gueltige Antwort gecacht und vergiftet den Cache dauerhaft (im lokalen Cache real vorhanden: player_167495_230012.html, 5 KB Challenge-HTML statt Spielerseite). Folge-Requests derselben Session gehen durch.
  - **Fix:** OFFEN (Stand 2026-07-10, erstellt 2026-05-25, kein Fix-PR). Workarounds: (1) nach dem ersten Lauf kleine HTML-Dateien (<50 KB) im Cache loeschen und neu laden, (2) headless=False hilft laut Issue, (3) in dieser Live-Probe kam uc-Chrome headless ohne Challenge durch, das Problem ist also intermittierend. Cache-Dateien vor Nutzung auf 'security verification' pruefen.
  - Issue: https://github.com/probberechts/soccerdata/issues/947
- **Problem:** Sprach-Lokalisierung bricht read_player_ratings: SoFIFA liefert Seiten in der Browser-Locale aus (hier de-DE, Labels wie 'Gesamtbewertung', 'Potenzial'). Die Extraktion matcht hart englische Labels, Ergebnis sind fast komplett None-Spalten (nur 'Volleys', 'Dribbling', 'Balance' matchen zufaellig, weil das deutsche Label identisch ist). Kein GitHub-Issue dazu gefunden.
  - **Fix:** URL-Parameter hl=en-US anhaengen (live verifiziert: 36/36 Scores) oder Chrome mit englischer Locale starten (seleniumbase Driver(locale_code='en')). In soccerdata 1.9.0 nicht konfigurierbar, also Subclass mit angepasster urlmask ('/player/{}/?r={}&set=true&hl=en-US') oder Locale-Override in _init_webdriver. Bereits gecachte lokalisierte Seiten loeschen.
- **Problem:** Cache-Kollision read_teams vs. read_team_ratings: beide schreiben auf dieselbe Datei teams_{league_id}_{version_id}.html, rufen aber unterschiedliche URLs auf (mit/ohne showCol[]-Parameter). Wer zuerst laeuft, bestimmt den Cache-Inhalt fuer beide.
  - **Fix:** Kein Upstream-Fix. Praktisch unkritisch, solange man read_team_ratings zuerst laufen laesst (dessen Seite enthaelt die Superset-Spalten); andernfalls Cache-Datei loeschen und mit read_team_ratings neu laden.
- **Problem:** read_team_ratings liefert in FC 24/25/26 fuer 15 von 23 Spalten None (build_up_*, chance_creation_*, defence_*-Taktik, beide Prestige-Werte, whole_team_average_age): EA hat diese Team-Attribute ab FC 24 entfernt, SoFIFA rendert die Spalten nicht mehr. safe_xpath_text loggt nur Warnings.
  - **Fix:** Kein Bug im engeren Sinn, sondern Datenlage. Fuer diese Felder aeltere Versionen nutzen (verifiziert: FIFA-23-Seite version 230012 enthaelt alle 23 data-col-Spalten).
- **Problem:** path_to_browser laut Signatur ein Path, aber seleniumbase erwartet str: Path-Objekt crasht mit AttributeError 'PosixPath' object has no attribute 'lower'.
  - **Fix:** Pfad als String uebergeben: path_to_browser='/usr/bin/google-chrome'.
- **Problem:** Frauen-Ligen werden nicht heruntergeladen (SoFIFA fuehrt sie, soccerdata-Leagues-Parsing ignoriert sie).
  - **Fix:** OFFEN. Fuer Frauen-Daten eigenes Scraping noetig.
  - Issue: https://github.com/probberechts/soccerdata/issues/702
- **Problem:** Historisch: read_player_ratings gab nur 1 Datensatz zurueck (#889, geschlossen 2026-04-12) und 403-Blocks mit requests-Backend (#890/#894, geschlossen). In 1.9.0 behoben (Selenium-uc-Umstieg, XPath-Fallback-Kaskade).
  - **Fix:** Auf soccerdata >= 1.9.0 bleiben.
  - Issue: https://github.com/probberechts/soccerdata/issues/889

### Hinweise

- WICHTIG: Alle SoFIFA-Werte sind FIFA-/EA-FC-SPIELWERTE (Videospiel-Ratings), KEIN realer Transfermarkt-Marktwert. 'Value' ist der In-Game-Marktwert des EA-Karrieremodus (Neuer FC 26: €3.4M), 'Wage' das In-Game-Gehalt (€23K/Woche), 'transfer_budget'/'club_worth' ebenso Spielwerte. Fuer reale Marktwerte Transfermarkt verwenden.
- Value, Wage und Release clause stehen auf der Spielerseite, werden von soccerdata 1.9.0 aber NICHT extrahiert (score_labels ist methodenlokal hardcodet). Sie sind mit denselben XPath-Mustern extrahierbar (//div[contains(.,'Value')]/em usw.), live verifiziert. Fuer SquadVector: read_player_ratings subclassen und die Labels 'Value', 'Wage' ergaenzen.
- Weitere Profilfelder auf der Seite, die soccerdata nicht extrahiert: Preferred foot, Weak foot (1-5), Skill moves (1-5), International reputation (1-5), Body type, Real face, Best position, Best overall, Kit number, Joined, Contract valid until, Release clause, Groesse/Gewicht (im Fliesstext), Positionen, Alter/Geburtsdatum, Nationalitaet, Traits/Specialities.
- Der Konstruktor ruft sofort read_versions() auf (Netzwerk beim Init, falls index.html aelter als 1 Tag) und startet einen Chrome-Prozess. versions-Parameter: 'latest' (Default), 'all' (alle 859 Versionen!), int oder list[int] mit version_ids.
- Alle Werte kommen als Strings (auch Zahlen), Geldwerte als '€8.5M'/'€23K'-Strings, Datumsangaben lokalisiert. Kompletter eigener Typ-/Einheiten-Parser noetig.
- Request-Volumen kalkulieren: read_teams/read_team_ratings = 1 Request pro Liga+Version (billig). read_players = 1 Request pro Team+Version (Big 5 ca. 96-98). read_player_ratings = 1 Request pro Spieler+Version (Big 5 ca. 3000 pro Version, bei 1s Rate-Limit knapp 1h reine Wartezeit, real deutlich mehr).
- Index von read_player_ratings ist der Spielername, nicht die ID. Fuer saubere Joins player-Parameter mit IDs aus read_players nutzen und Ergebnis ueber die Reihenfolge/eigene Extraktion mit IDs anreichern.
- Update-Zyklus fuer SquadVector: FC 26 bekommt ca. woechentliche Roster-Updates (43 seit Release bis 08.07.2026); read_versions(max_age=...) steuert, wie oft die Update-Liste neu geladen wird.
- team-Filter in read_players/read_player_ratings verlangt den exakten (ggf. via teamname_replacements.json standardisierten) Namen, z. B. 'FC Bayern München', nicht 'Bayern München'.
- player_id/team_id sind EA-IDs und ueber Editionen stabil, gut als Join-Keys fuer FIFA-Daten ueber mehrere Saisons.
- Geteiltes venv-Caveat dieser Session: waehrend der Probes wurde numpy/pandas parallel neu installiert; Import-Fehler ('module pandas has no attribute DataFrame') waren Umgebungs-, keine soccerdata-Probleme.

### Quellen

- https://sofifa.com
- https://sofifa.com/api/league
- https://soccerdata.readthedocs.io/en/latest/datasources/SoFIFA.html
- https://github.com/probberechts/soccerdata/blob/master/soccerdata/sofifa.py
- https://github.com/probberechts/soccerdata/issues/947
- https://github.com/probberechts/soccerdata/issues/702
- https://github.com/probberechts/soccerdata/issues/889
- https://github.com/probberechts/soccerdata/issues/890

## 7. ClubElo (api.clubelo.com) via soccerdata.ClubElo

Verifikationsgrad: **live**

### Status und Zugriff

**Status**

funktioniert, beide Reader live geprobt am 2026-07-10 (soccerdata 1.9.0, Python 3.11)

**Zugriff**

Freie CSV-API unter http://api.clubelo.com (nur HTTP, Port 443 verweigert Verbindung). soccerdata-Klasse: sd.ClubElo(proxy=None, no_cache=False, no_store=False, data_dir=Path('~/soccerdata/data/ClubElo')). Kein leagues-Parameter: der Reader filtert nie nach Liga, er liefert immer ALLE Klubs. Antworten werden lokal als CSV gecacht (pro Datum bzw. pro Team eine Datei).

**Auth**

keine. Kein API-Key, keine Registrierung, kein Login.

### Rate Limits

keine offiziell dokumentiert. soccerdata setzt fuer ClubElo rate_limit=0 und max_delay=0 (kein Throttling). Hoeflichkeit trotzdem angebracht: pro Datum/Team genau 1 Request noetig, danach greift der Datei-Cache. read_by_date cached ein Datum dauerhaft (kein max_age-Parameter), read_team_history hat max_age (Default 1 Tag) fuer den Re-Download.

### Ligen-Abdeckung

Out of the box:

- ENG-Premier League (ClubElo-ID ENG_1)
- ESP-La Liga (ESP_1)
- ITA-Serie A (ITA_1)
- GER-Bundesliga (GER_1)
- FRA-Ligue 1 (FRA_1)

**Erweiterbarkeit**

Ja, aber nur als Label-Mapping, nicht als Filter: die Daten enthalten IMMER alle europaeischen Klubs. Die league-Spalte in read_by_date entsteht aus country + '_' + level und wird gegen soccerdata LEAGUE_DICT uebersetzt. Nicht gemappte Kombinationen ergeben league=NaN. Eigene Mappings via ~/soccerdata/config/league_dict.json mit Eintrag {'XYZ-Liganame': {'ClubElo': '<COUNTRY>_<LEVEL>'}}, z.B. 'GER_2' fuer die 2. Bundesliga oder 'NED_1' fuer die Eredivisie. Live beobachtete Abdeckung (Stichtag 2026-07-09, 592 Klubs): 55 Laender-Kuerzel (alle UEFA-Verbaende: ALB AND ARM AUT AZE BEL BHZ BLR BUL CRO CYP CZE DEN ENG ESP EST FAR FIN FRA GEO GER GIB GRE HUN IRL ISL ISR ITA KAZ KOS LAT LIE LIT LUX MAC MLT MNT MOL NED NIR NOR POL POR ROM RUS SCO SLK SMR SRB SUI SVN SWE TUR UKR WAL). Level 1 fuer alle 55 Laender, Level 2 am Stichtag nur fuer ENG ESP FRA GER ITA (97 Klubs). Level 0 = 101 Klubs, die aktuell in keiner getrackten Liga spielen (z.B. Klubs kleiner Verbaende, die nur ueber Europapokal-Teilnahmen gefuehrt werden). Nur Europa/UEFA, nur Maenner-Klubfussball, keine Nationalteams, keine Spielerdaten.

### Saisontiefe

Kein Saisonkonzept, rein datumsbasiert. Taegliche Rankings verfuegbar ab 1939 (Docstring und clubelo.com), Werte vor 1960 gelten als provisorisch. Team-Historie reicht klubabhaengig zurueck: Bayern-Probe beginnt 1951-07-01 und umfasst 5073 Zeilen bis 2026-05-21. Historische Laendercodes wechseln (Bayern: FRG bis zur Wiedervereinigung, danach GER). Elo-Werte sind stueckweise konstant zwischen Spielen, jede Zeile ist ein Gueltigkeitsintervall [from, to].

### Reader, Tabellen und Endpoints

#### `read_by_date`

Signatur: `ClubElo.read_by_date(date: Optional[Union[str, datetime]] = None) -> pd.DataFrame`

Elo-Ranking ALLER europaeischen Klubs zu einem Stichtag (Endpoint http://api.clubelo.com/YYYY-MM-DD). Ohne Argument: heute (UTC). date als 'YYYY-MM-DD'-String oder datetime. Wirft TypeError bei falschem Typ, ValueError bei ungueltigem Datumsstring. Index: team. Probe 2026-07-09: shape (592, 7).

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `team` | str (Index) | Klubname, ueber TEAMNAME_REPLACEMENTS auf soccerdata-Standardnamen normalisiert (z.B. 'Man City', 'Paris SG', 'Bayern'). |
| `rank` | float64 | Globaler Elo-Rang des Klubs am Stichtag. Nur fuer die aktuell gerankten Klubs gesetzt (Probe: 100 von 592, Laender ENG FRA ESP ITA POR GER NED BEL NOR DEN TUR GRE RUS CZE), sonst NaN (API liefert String 'None', soccerdata ersetzt zu NaN und castet float). |
| `country` | str | ClubElo-Laenderkuerzel (3 Buchstaben, eigene Notation: ENG, GER, SUI, SLK, ROM...). Historisch abweichende Codes moeglich (FRG, GDR). |
| `level` | int64 | Ligaebene des Klubs: 1 = 1. Liga, 2 = 2. Liga (am Stichtag nur fuer ENG ESP FRA GER ITA getrackt), 0 = Klub aktuell in keiner getrackten Liga (kleine Verbaende, Off-Season-/Europapokal-Sonderfaelle wie Paphos, Karabakh Agdam, Dynamo Kyiv). |
| `elo` | float64 | Elo-Staerkewert des Klubs am Stichtag. Klassisches Elo mit Heimvorteil- und Tordifferenz-Gewichtung (Methodik: clubelo.com/System). Beobachtete Spanne der Probe: 716.2 bis 2063.8 (Arsenal Rang 1). |
| `from` | datetime64[us] | Erster Tag, an dem dieser Elo-Wert gilt (Beginn des Gueltigkeitsintervalls, d.h. Tag nach dem letzten Spiel). |
| `to` | datetime64[us] | Letzter Tag, an dem dieser Elo-Wert gilt (Ende des Gueltigkeitsintervalls, d.h. Tag des naechsten Spiels bzw. Prognose-Horizont). |
| `league` | str | Kanonische soccerdata-Liga-ID, konstruiert aus country + '_' + level und via LEAGUE_DICT uebersetzt (z.B. GER_1 -> 'GER-Bundesliga'). NaN fuer alle nicht gemappten Ligen. Out of the box nur Big-5 gemappt, erweiterbar per league_dict.json. |

#### `read_team_history`

Signatur: `ClubElo.read_team_history(team: str, max_age: Optional[Union[int, timedelta]] = 1) -> pd.DataFrame`

Komplette Elo-Historie EINES Klubs (Endpoint http://api.clubelo.com/<Teamname>, Name ohne Leerzeichen/Apostrophe/Diakritika, Ziffern und Bindestriche bleiben erhalten). team: exakte Schreibweise wie im read_by_date-Index oder clubelo.com/Ranking, Aliase aus teamname_replacements.json funktionieren ebenfalls (seit PR #755). max_age: Cache-Alter in Tagen oder timedelta, None = nie neu laden. Wirft ValueError, wenn kein Klub gefunden (API liefert dann Header-only-CSV), TypeError bei falschem max_age. Index: from (sortiert). Probe 'Bayern': shape (5073, 6), 1951-07-01 bis 2026-05-21.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `from` | datetime64[us] (Index) | Beginn des Gueltigkeitsintervalls des Elo-Werts. Eine Zeile pro Rating-Periode (zwischen zwei Spielen), dadurch mehrere tausend Zeilen pro Klub. |
| `rank` | float64 | Globaler Elo-Rang in dieser Periode, NaN wenn der Klub damals nicht gerankt war (Bayern-Probe: 8.6 Prozent NaN, v.a. fruehe Jahre). |
| `team` | str | Klubname (normalisiert via TEAMNAME_REPLACEMENTS), konstant ueber die Historie. |
| `country` | str | ClubElo-Laenderkuerzel zur jeweiligen Zeit, kann historisch wechseln (Bayern: FRG -> GER). |
| `level` | int64 | Ligaebene in dieser Periode (Bayern: 1 und 2), dokumentiert Auf-/Abstiege. |
| `elo` | float64 | Elo-Wert des Klubs in dieser Periode. |
| `to` | datetime64[us] | Ende des Gueltigkeitsintervalls. |

### Bekannte Bugs und Fallstricke

- **Problem:** Aliase aus teamname_replacements.json wurden in read_team_history in falscher Richtung angewandt: Abfrage mit Alias (z.B. 'Spurs') warf ValueError 'No data found for team'.
  - **Fix:** Gefixt via PR #755 (add_alt_team_names), in installierter Version 1.9.0 enthalten. Workaround fuer aeltere Versionen: Standardnamen statt Alias verwenden.
  - Issue: https://github.com/probberechts/soccerdata/issues/703
- **Problem:** Aeltere Versionen entfernten Bindestriche und Ziffern aus der Team-URL, dadurch schlugen Klubs wie Saint-Etienne oder Metalist 1925 fehl.
  - **Fix:** In 1.9.0 gefixt: clubelo.py Zeile 149 behaelt [a-zA-Z0-9-] (Kommentar im Code nennt Saint-Etienne und Metalist 1925 explizit).
- **Problem:** Nicht existierender oder falsch geschriebener Klubname: die API liefert ein CSV nur mit Header, soccerdata wirft ValueError('No data found for team X').
  - **Fix:** Exakte Schreibweise vorab ueber den Index von read_by_date() oder clubelo.com/Ranking pruefen. Achtung: der Header-only-Response wird trotzdem gecacht.
- **Problem:** read_by_date fuer das heutige Datum wird dauerhaft gecacht (kein max_age-Parameter). Ein zweiter Aufruf am selben Tag nach dem taeglichen ClubElo-Update liefert die alte Datei.
  - **Fix:** ClubElo(no_cache=True) verwenden oder die Datei ~/soccerdata/data/ClubElo/YYYY-MM-DD.csv loeschen.
- **Problem:** rank kommt von der API als String 'None' fuer ungerankte Klubs.
  - **Fix:** Kein Handlungsbedarf: soccerdata ersetzt 'None' durch NaN und castet die Spalte zu float64. Bei Direktnutzung der API (pandas.read_csv) selbst behandeln.

### Hinweise

- Drittes API-Endpoint http://api.clubelo.com/Fixtures wird von soccerdata NICHT gewrappt: kommende Spiele mit Elo beider Teams und Wahrscheinlichkeiten fuer jede Tordifferenz von -5 bis +5 (plus Aggregat ausserhalb) sowie fuer jedes exakte Ergebnis mit maximal 6 Toren. Direkt nutzbar via pandas.read_csv('http://api.clubelo.com/Fixtures').
- Der Reader hat KEINEN leagues-Parameter und filtert nie: read_by_date liefert immer alle ~590 Klubs Europas. Liga-Filterung selbst ueber die Spalten country/level/league machen.
- Nur HTTP, kein HTTPS: Port 443 von api.clubelo.com verweigert die Verbindung (live beobachtet).
- Cache-Verzeichnis: ~/soccerdata/data/ClubElo (eine CSV pro Datum bzw. Team).
- Fuer SquadVector: ClubElo liefert Team-Staerke als Zeitreihe (Feature fuer Kontext eines Spielers: Liganiveau und Klubstaerke), keine Spielerdaten. Join auf andere Quellen ueber den normalisierten team-Namen von soccerdata.
- Elo-Methodik: Ergebnis-basiertes Elo mit Heimvorteil und Tordifferenz-Gewichtung, Erklaerung auf clubelo.com/System. Werte vor 1960 provisorisch.
- Laenderkuerzel sind ClubElo-eigene Notation (SUI, SLK, ROM, FAR, BHZ...), nicht ISO 3166. Historische Codes wie FRG in alten Zeilen beachten.
- Nationale Ligazugehoerigkeit steht nicht direkt in der API, soccerdata konstruiert sie aus country+level. Level 0 heisst 'keine getrackte Liga', nicht 'kein Klub'.

### Quellen

- http://api.clubelo.com
- http://clubelo.com/API
- http://clubelo.com/System
- http://clubelo.com/Ranking
- https://soccerdata.readthedocs.io/en/latest/datasources/ClubElo.html
- https://soccerdata.readthedocs.io/en/latest/reference/clubelo.html
- https://github.com/probberechts/soccerdata/issues/703
- https://github.com/probberechts/soccerdata (installierter Quellcode 1.9.0: soccerdata/clubelo.py)

## 8. football-data.co.uk via soccerdata.MatchHistory

Verifikationsgrad: **live**

Stand der Probe: 2026-07-10

### Status und Zugriff

**Status**

Funktioniert direkt. Der fruehere 503-Block lag nicht an Cloudflare und nicht am User-Agent: eine WAF vor dem Apache (x-ws-*-Header, generische nginx-Fehlerseite) blockt den Go-TLS-Fingerprint von tls_requests, waehrend curl, Browser und plain requests mit jedem UA durchkommen (Live-Probe 2026-07-16, 6 Varianten). Seit Fork-Pin 1e62271 nutzt MatchHistory eine plain-requests-Session, der fruehere Cache-Seeding-Workaround ist obsolet (er funktionierte wegen curls normalem TLS-Fingerprint, nicht wegen des -A-Headers). Live-Probe nach Fix: D1 2024/25, 306 Spiele inkl. Closing Odds (PSCH/PSCD/PSCA), fehlerfrei geparst.

**Zugriff**

- **python:** import soccerdata as sd; mh = sd.MatchHistory(leagues='ENG-Premier League', seasons='24-25'); df = mh.read_games()
- **url_muster_hauptligen:** https://www.football-data.co.uk/mmz4281/{SAISON}/{DIV}.csv (SAISON 4-stellig, z.B. 2425; DIV z.B. E0)
- **url_muster_extra_ligen:** https://www.football-data.co.uk/new/{LAND}.csv (eine Datei pro Land, alle Saisons, NICHT von soccerdata unterstuetzt)
- **cache:** ~/soccerdata/data/MatchHistory/{DIV}_{SAISON}.csv; abgeschlossene Saisons werden dauerhaft gecacht, die laufende Saison wird bei jedem Aufruf neu geladen (no_cache), Steuerung via _is_complete() ueber season_start/season_end im League-Dict
- **encoding:** ab Saison 2024/25 UTF-8-SIG, davor latin-1 (von soccerdata 1.9.0 automatisch behandelt)

**Auth**

Keine. Frei zugaengliche CSV-Downloads ohne Registrierung oder API-Key.

**Versionen der Probe**

- **soccerdata:** 1.9.0
- **python_venv:** /mnt/c/dev/wbs_final_project/.venv (Python 3.11)

### Rate Limits

Keine offiziellen Limits dokumentiert. soccerdata setzt rate_limit=0 und max_delay=0 (kein Delay zwischen Requests). CSVs sind klein (ca. 100-200 KB pro Liga-Saison). Cloudflare blockt Nicht-Browser-Clients mit 503 (siehe bugs). Empfehlung: Caching anlassen, historische Saisons nur einmal laden.

### Ligen-Abdeckung

Out of the box:

- soccerdata_id: ENG-Premier League, matchhistory_code: E0
- soccerdata_id: ESP-La Liga, matchhistory_code: SP1
- soccerdata_id: ITA-Serie A, matchhistory_code: I1
- soccerdata_id: GER-Bundesliga, matchhistory_code: D1
- soccerdata_id: FRA-Ligue 1, matchhistory_code: F1

**Erweiterbarkeit**

- **wie:** ~/soccerdata/config/league_dict.json anlegen und pro Liga einen Eintrag mit Schluessel 'MatchHistory': '<DIV-Code>' plus 'season_start'/'season_end' ergaenzen. Beispiel: {"GER-Bundesliga2": {"MatchHistory": "D2", "season_start": "Aug", "season_end": "May"}}. Erweiterbar auf alle 22 Hauptliga-Divisionen (mmz4281-URL-Schema). Die 16 Extra-Ligen unter /new/{LAND}.csv haben ein anderes URL-Schema und Spaltenformat (Country,League,Season,Date,Time,Home,Away,HG,AG,Res + Closing-Quoten PSC/MaxC/AvgC/BFEC/B365C) und sind mit sd.MatchHistory NICHT abrufbar, nur per direktem CSV-Download.
- **hauptliga_divisionen:**
  - code: E0, liga: England Premier League, seit: 1993/94
  - code: E1, liga: England Championship (fruher Division 1), seit: 1993/94
  - code: E2, liga: England League One, seit: 1993/94
  - code: E3, liga: England League Two, seit: 1993/94
  - code: EC, liga: England National League (Conference), seit: 2005/06
  - code: SC0, liga: Schottland Premiership, seit: 1994/95
  - code: SC1, liga: Schottland Championship, seit: 1994/95
  - code: SC2, liga: Schottland League One, seit: 1997/98
  - code: SC3, liga: Schottland League Two, seit: 1997/98
  - code: D1, liga: Deutschland Bundesliga, seit: 1993/94
  - code: D2, liga: Deutschland 2. Bundesliga, seit: 1993/94
  - code: I1, liga: Italien Serie A, seit: 1993/94
  - code: I2, liga: Italien Serie B, seit: 1997/98
  - code: SP1, liga: Spanien La Liga, seit: 1993/94
  - code: SP2, liga: Spanien Segunda Division, seit: 1996/97
  - code: F1, liga: Frankreich Ligue 1, seit: 1993/94
  - code: F2, liga: Frankreich Ligue 2, seit: 1996/97
  - code: N1, liga: Niederlande Eredivisie, seit: 1993/94
  - code: B1, liga: Belgien Pro League (Jupiler), seit: 1995/96
  - code: P1, liga: Portugal Primeira Liga, seit: 1994/95
  - code: T1, liga: Tuerkei Sueper Lig, seit: 1994/95
  - code: G1, liga: Griechenland Super League, seit: 1994/95
- **extra_ligen_nur_direkt:**
  - code: ARG, liga: Argentinien Primera Division, seit: 2012
  - code: AUT, liga: Oesterreich Bundesliga, seit: 2012/13
  - code: BRA, liga: Brasilien Serie A, seit: 2012
  - code: CHN, liga: China Super League, seit: 2012
  - code: DNK, liga: Daenemark Superliga, seit: 2012/13
  - code: FIN, liga: Finnland Veikkausliiga, seit: 2012
  - code: IRL, liga: Irland Premier Division, seit: 2012
  - code: JPN, liga: Japan J-League, seit: 2012
  - code: MEX, liga: Mexiko Liga MX, seit: 2012/13
  - code: NOR, liga: Norwegen Eliteserien, seit: 2012
  - code: POL, liga: Polen Ekstraklasa, seit: 2012/13
  - code: ROU, liga: Rumaenien Liga 1, seit: 2012/13
  - code: RUS, liga: Russland Premier League, seit: 2012/13
  - code: SWE, liga: Schweden Allsvenskan, seit: 2012
  - code: SWZ, liga: Schweiz Super League, seit: 2012/13
  - code: USA, liga: USA MLS, seit: 2012

### Saisontiefe

- **gesamt:** Hauptligen ab 1993/94 (England, Deutschland, Italien Serie A, Spanien La Liga, Frankreich Ligue 1, Niederlande) bis zur laufenden Saison; juengere Divisionen siehe 'seit' je Division. Extra-Ligen ab 2012 bzw. 2012/13. Live bestaetigt: mmz4281/9394/E0.csv, mmz4281/9495/SC0.csv und mmz4281/2526/E0.csv existieren (HTTP 200).
- **einschraenkungen:**
  - Match-Statistiken (Schuesse, Ecken, Karten, Fouls, Schiedsrichter) erst ab ca. 2000/01 und nur fuer die groesseren Ligen (England, Schottland, Deutschland, Italien, Spanien, Frankreich); N1/B1/P1/T1/G1 und untere Divisionen haben ueberwiegend nur Ergebnisse plus Quoten.
  - Quoten-Abdeckung waechst ueber die Jahre: fruehe Saisons wenige Buchmacher, Over/Under und Asian Handicap breit ab ca. 2000er, Closing Odds (C-Spalten) ab Saison 2019/20, Max/Avg ersetzen ab 2019/20 die BetBrain-Spalten (Bb*).
  - Das Buchmacher-Set rotiert je Saison: 2024/25 z.B. B365/BW/BF/PS/WH/1XB, 2025/26 B365/BFD/BMGM/BV/BW/CL/LB/PS (live verglichen).

### Reader, Tabellen und Endpoints

#### `read_games`

Signatur: `MatchHistory.read_games() -> pd.DataFrame`

Einzige Reader-Methode der Klasse. Laedt pro (Liga, Saison) das CSV, konkateniert alles, benennt Div/Date/Time/HomeTeam/AwayTeam/Referee in league/date/home_team/away_team/referee um (alle uebrigen CSV-Spalten behalten ihre Original-Kuerzel), kombiniert Date+Time zu date, standardisiert Teamnamen, entfernt Unnamed-Spalten und setzt den MultiIndex (league, season, game). Spaltenmenge = Union aller Spalten der gewaehlten Ligen/Saisons, nicht ueberall vorhandene Werte sind NaN. Konstruktor: MatchHistory(leagues=None, seasons=None, proxy=None, no_cache=False, no_store=False, data_dir=~/soccerdata/data/MatchHistory). seasons akzeptiert '16-17', 2016, '2016-17' oder Listen; intern 4-stellig ('93-94' -> '9394', 2016 -> '1617', live geprueft).

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert). Detail: Direkter Download durch soccerdata scheiterte mit HTTP 503 (Cloudflare blockt tls_requests, 5 Retries erfolglos). Nach manuellem Cache-Seeding per curl lief read_games fehlerfrei: E0 2024/25, shape (380, 118), MultiIndex ['league', 'season', 'game'].

| Spalte | Typ | Bedeutung | In Probe |
|---|---|---|---|
| `league` | str (MultiIndex-Level 0) | soccerdata-Liga-ID (z.B. ENG-Premier League), aus CSV-Spalte Div uebersetzt | ja |
| `season` | str (MultiIndex-Level 1) | Saison als 4-stelliger Code, z.B. 2425 = Saison 2024/25 (von read_games gesetzt, nicht aus dem CSV) | ja |
| `game` | str (MultiIndex-Level 2) | Spiel-ID im Format 'YYYY-MM-DD Heimteam-Auswaertsteam' (von soccerdata generiert, gemeinsamer Join-Key ueber alle soccerdata-Reader) | ja |
| `date` | datetime64[us] | Anstoss als datetime (aus CSV-Spalten Date dd/mm/yy und Time kombiniert, fehlende Zeit wird 12:00) | ja |
| `home_team` | str | Heimteam (Name standardisiert ueber teamname_replacements.json) | ja |
| `away_team` | str | Auswaertsteam (Name standardisiert ueber teamname_replacements.json) | ja |
| `FTHG` | int64 | Full Time Home Goals: Tore Heimteam Endstand | ja |
| `FTAG` | int64 | Full Time Away Goals: Tore Auswaertsteam Endstand | ja |
| `FTR` | str | Full Time Result: H=Heimsieg, D=Unentschieden, A=Auswaertssieg | ja |
| `HTHG` | int64 | Half Time Home Goals: Tore Heimteam zur Halbzeit | ja |
| `HTAG` | int64 | Half Time Away Goals: Tore Auswaertsteam zur Halbzeit | ja |
| `HTR` | str | Half Time Result: H/D/A zur Halbzeit | ja |
| `referee` | str | Schiedsrichter des Spiels | ja |
| `HS` | int64 | Home Shots: Torschuesse Heimteam | ja |
| `AS` | int64 | Away Shots: Torschuesse Auswaertsteam | ja |
| `HST` | int64 | Home Shots on Target: Schuesse aufs Tor Heimteam | ja |
| `AST` | int64 | Away Shots on Target: Schuesse aufs Tor Auswaertsteam | ja |
| `HF` | int64 | Home Fouls: Fouls Heimteam | ja |
| `AF` | int64 | Away Fouls: Fouls Auswaertsteam | ja |
| `HC` | int64 | Home Corners: Ecken Heimteam | ja |
| `AC` | int64 | Away Corners: Ecken Auswaertsteam | ja |
| `HY` | int64 | Home Yellow Cards: Gelbe Karten Heimteam (England/Schottland: Gelb-Rot zaehlt nicht als Gelb, Kontinentaleuropa schon) | ja |
| `AY` | int64 | Away Yellow Cards: Gelbe Karten Auswaertsteam (gleiche Zaehlregel wie HY) | ja |
| `HR` | int64 | Home Red Cards: Rote Karten Heimteam | ja |
| `AR` | int64 | Away Red Cards: Rote Karten Auswaertsteam | ja |
| `B365H` | float64 | Bet365: 1X2-Quote auf Heimsieg (pre-closing, Fr/Di erhoben) | ja |
| `B365D` | float64 | Bet365: 1X2-Quote auf Unentschieden (pre-closing, Fr/Di erhoben) | ja |
| `B365A` | float64 | Bet365: 1X2-Quote auf Auswaertssieg (pre-closing, Fr/Di erhoben) | ja |
| `BWH` | float64 | Bet&Win (bwin): 1X2-Quote auf Heimsieg (pre-closing, Fr/Di erhoben) | ja |
| `BWD` | float64 | Bet&Win (bwin): 1X2-Quote auf Unentschieden (pre-closing, Fr/Di erhoben) | ja |
| `BWA` | float64 | Bet&Win (bwin): 1X2-Quote auf Auswaertssieg (pre-closing, Fr/Di erhoben) | ja |
| `BFH` | float64 | Betfair: 1X2-Quote auf Heimsieg (pre-closing, Fr/Di erhoben) | ja |
| `BFD` | float64 | Betfair: 1X2-Quote auf Unentschieden (pre-closing, Fr/Di erhoben) | ja |
| `BFA` | float64 | Betfair: 1X2-Quote auf Auswaertssieg (pre-closing, Fr/Di erhoben) | ja |
| `PSH` | float64 | Pinnacle: 1X2-Quote auf Heimsieg (pre-closing, Fr/Di erhoben) | ja |
| `PSD` | float64 | Pinnacle: 1X2-Quote auf Unentschieden (pre-closing, Fr/Di erhoben) | ja |
| `PSA` | float64 | Pinnacle: 1X2-Quote auf Auswaertssieg (pre-closing, Fr/Di erhoben) | ja |
| `WHH` | float64 | William Hill: 1X2-Quote auf Heimsieg (pre-closing, Fr/Di erhoben) | ja |
| `WHD` | float64 | William Hill: 1X2-Quote auf Unentschieden (pre-closing, Fr/Di erhoben) | ja |
| `WHA` | float64 | William Hill: 1X2-Quote auf Auswaertssieg (pre-closing, Fr/Di erhoben) | ja |
| `1XBH` | float64 | 1XBet: 1X2-Quote auf Heimsieg (pre-closing, Fr/Di erhoben) | ja |
| `1XBD` | float64 | 1XBet: 1X2-Quote auf Unentschieden (pre-closing, Fr/Di erhoben) | ja |
| `1XBA` | float64 | 1XBet: 1X2-Quote auf Auswaertssieg (pre-closing, Fr/Di erhoben) | ja |
| `MaxH` | float64 | Marktmaximum (hoechste Quote aller erfassten Buchmacher, Quelle Oddsportal): 1X2-Quote auf Heimsieg (pre-closing, Fr/Di erhoben) | ja |
| `MaxD` | float64 | Marktmaximum (hoechste Quote aller erfassten Buchmacher, Quelle Oddsportal): 1X2-Quote auf Unentschieden (pre-closing, Fr/Di erhoben) | ja |
| `MaxA` | float64 | Marktmaximum (hoechste Quote aller erfassten Buchmacher, Quelle Oddsportal): 1X2-Quote auf Auswaertssieg (pre-closing, Fr/Di erhoben) | ja |
| `AvgH` | float64 | Marktdurchschnitt (Mittel aller erfassten Buchmacher, Quelle Oddsportal): 1X2-Quote auf Heimsieg (pre-closing, Fr/Di erhoben) | ja |
| `AvgD` | float64 | Marktdurchschnitt (Mittel aller erfassten Buchmacher, Quelle Oddsportal): 1X2-Quote auf Unentschieden (pre-closing, Fr/Di erhoben) | ja |
| `AvgA` | float64 | Marktdurchschnitt (Mittel aller erfassten Buchmacher, Quelle Oddsportal): 1X2-Quote auf Auswaertssieg (pre-closing, Fr/Di erhoben) | ja |
| `BFEH` | float64 | Betfair Exchange (Boersen-Quote): 1X2-Quote auf Heimsieg (pre-closing, Fr/Di erhoben) | ja |
| `BFED` | float64 | Betfair Exchange (Boersen-Quote): 1X2-Quote auf Unentschieden (pre-closing, Fr/Di erhoben) | ja |
| `BFEA` | float64 | Betfair Exchange (Boersen-Quote): 1X2-Quote auf Auswaertssieg (pre-closing, Fr/Di erhoben) | ja |
| `B365>2.5` | float64 | Bet365: Over-2.5-Tore-Quote (pre-closing) | ja |
| `B365<2.5` | float64 | Bet365: Under-2.5-Tore-Quote (pre-closing) | ja |
| `P>2.5` | float64 | Pinnacle: Over-2.5-Tore-Quote (pre-closing) | ja |
| `P<2.5` | float64 | Pinnacle: Under-2.5-Tore-Quote (pre-closing) | ja |
| `Max>2.5` | float64 | Marktmaximum (hoechste Quote aller erfassten Buchmacher, Quelle Oddsportal): Over-2.5-Tore-Quote (pre-closing) | ja |
| `Max<2.5` | float64 | Marktmaximum (hoechste Quote aller erfassten Buchmacher, Quelle Oddsportal): Under-2.5-Tore-Quote (pre-closing) | ja |
| `Avg>2.5` | float64 | Marktdurchschnitt (Mittel aller erfassten Buchmacher, Quelle Oddsportal): Over-2.5-Tore-Quote (pre-closing) | ja |
| `Avg<2.5` | float64 | Marktdurchschnitt (Mittel aller erfassten Buchmacher, Quelle Oddsportal): Under-2.5-Tore-Quote (pre-closing) | ja |
| `BFE>2.5` | float64 | Betfair Exchange (Boersen-Quote): Over-2.5-Tore-Quote (pre-closing) | ja |
| `BFE<2.5` | float64 | Betfair Exchange (Boersen-Quote): Under-2.5-Tore-Quote (pre-closing) | ja |
| `AHh` | float64 | Markt-Handicap-Groesse Asian Handicap fuer das Heimteam (pre-closing, seit 2019/20) | ja |
| `B365AHH` | float64 | Bet365: Asian-Handicap-Quote Heimteam (pre-closing) | ja |
| `B365AHA` | float64 | Bet365: Asian-Handicap-Quote Auswaertsteam (pre-closing) | ja |
| `PAHH` | float64 | Pinnacle: Asian-Handicap-Quote Heimteam (pre-closing) | ja |
| `PAHA` | float64 | Pinnacle: Asian-Handicap-Quote Auswaertsteam (pre-closing) | ja |
| `MaxAHH` | float64 | Marktmaximum (hoechste Quote aller erfassten Buchmacher, Quelle Oddsportal): Asian-Handicap-Quote Heimteam (pre-closing) | ja |
| `MaxAHA` | float64 | Marktmaximum (hoechste Quote aller erfassten Buchmacher, Quelle Oddsportal): Asian-Handicap-Quote Auswaertsteam (pre-closing) | ja |
| `AvgAHH` | float64 | Marktdurchschnitt (Mittel aller erfassten Buchmacher, Quelle Oddsportal): Asian-Handicap-Quote Heimteam (pre-closing) | ja |
| `AvgAHA` | float64 | Marktdurchschnitt (Mittel aller erfassten Buchmacher, Quelle Oddsportal): Asian-Handicap-Quote Auswaertsteam (pre-closing) | ja |
| `BFEAHH` | float64 | Betfair Exchange (Boersen-Quote): Asian-Handicap-Quote Heimteam (pre-closing) | ja |
| `BFEAHA` | float64 | Betfair Exchange (Boersen-Quote): Asian-Handicap-Quote Auswaertsteam (pre-closing) | ja |
| `B365CH` | float64 | Bet365: 1X2-Quote auf Heimsieg (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `B365CD` | float64 | Bet365: 1X2-Quote auf Unentschieden (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `B365CA` | float64 | Bet365: 1X2-Quote auf Auswaertssieg (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `BWCH` | float64 | Bet&Win (bwin): 1X2-Quote auf Heimsieg (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `BWCD` | float64 | Bet&Win (bwin): 1X2-Quote auf Unentschieden (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `BWCA` | float64 | Bet&Win (bwin): 1X2-Quote auf Auswaertssieg (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `BFCH` | float64 | Betfair: 1X2-Quote auf Heimsieg (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `BFCD` | float64 | Betfair: 1X2-Quote auf Unentschieden (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `BFCA` | float64 | Betfair: 1X2-Quote auf Auswaertssieg (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `PSCH` | float64 | Pinnacle: 1X2-Quote auf Heimsieg (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `PSCD` | float64 | Pinnacle: 1X2-Quote auf Unentschieden (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `PSCA` | float64 | Pinnacle: 1X2-Quote auf Auswaertssieg (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `WHCH` | float64 | William Hill: 1X2-Quote auf Heimsieg (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `WHCD` | float64 | William Hill: 1X2-Quote auf Unentschieden (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `WHCA` | float64 | William Hill: 1X2-Quote auf Auswaertssieg (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `1XBCH` | float64 | 1XBet: 1X2-Quote auf Heimsieg (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `1XBCD` | float64 | 1XBet: 1X2-Quote auf Unentschieden (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `1XBCA` | float64 | 1XBet: 1X2-Quote auf Auswaertssieg (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `MaxCH` | float64 | Marktmaximum (hoechste Quote aller erfassten Buchmacher, Quelle Oddsportal): 1X2-Quote auf Heimsieg (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `MaxCD` | float64 | Marktmaximum (hoechste Quote aller erfassten Buchmacher, Quelle Oddsportal): 1X2-Quote auf Unentschieden (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `MaxCA` | float64 | Marktmaximum (hoechste Quote aller erfassten Buchmacher, Quelle Oddsportal): 1X2-Quote auf Auswaertssieg (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `AvgCH` | float64 | Marktdurchschnitt (Mittel aller erfassten Buchmacher, Quelle Oddsportal): 1X2-Quote auf Heimsieg (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `AvgCD` | float64 | Marktdurchschnitt (Mittel aller erfassten Buchmacher, Quelle Oddsportal): 1X2-Quote auf Unentschieden (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `AvgCA` | float64 | Marktdurchschnitt (Mittel aller erfassten Buchmacher, Quelle Oddsportal): 1X2-Quote auf Auswaertssieg (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `BFECH` | float64 | Betfair Exchange (Boersen-Quote): 1X2-Quote auf Heimsieg (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `BFECD` | float64 | Betfair Exchange (Boersen-Quote): 1X2-Quote auf Unentschieden (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `BFECA` | float64 | Betfair Exchange (Boersen-Quote): 1X2-Quote auf Auswaertssieg (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `B365C>2.5` | float64 | Bet365: Over-2.5-Tore-Quote (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `B365C<2.5` | float64 | Bet365: Under-2.5-Tore-Quote (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `PC>2.5` | float64 | Pinnacle: Over-2.5-Tore-Quote (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `PC<2.5` | float64 | Pinnacle: Under-2.5-Tore-Quote (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `MaxC>2.5` | float64 | Marktmaximum (hoechste Quote aller erfassten Buchmacher, Quelle Oddsportal): Over-2.5-Tore-Quote (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `MaxC<2.5` | float64 | Marktmaximum (hoechste Quote aller erfassten Buchmacher, Quelle Oddsportal): Under-2.5-Tore-Quote (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `AvgC>2.5` | float64 | Marktdurchschnitt (Mittel aller erfassten Buchmacher, Quelle Oddsportal): Over-2.5-Tore-Quote (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `AvgC<2.5` | float64 | Marktdurchschnitt (Mittel aller erfassten Buchmacher, Quelle Oddsportal): Under-2.5-Tore-Quote (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `BFEC>2.5` | float64 | Betfair Exchange (Boersen-Quote): Over-2.5-Tore-Quote (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `BFEC<2.5` | float64 | Betfair Exchange (Boersen-Quote): Under-2.5-Tore-Quote (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `AHCh` | float64 | Markt-Handicap-Groesse Asian Handicap fuer das Heimteam (closing) | ja |
| `B365CAHH` | float64 | Bet365: Asian-Handicap-Quote Heimteam (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `B365CAHA` | float64 | Bet365: Asian-Handicap-Quote Auswaertsteam (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `PCAHH` | float64 | Pinnacle: Asian-Handicap-Quote Heimteam (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `PCAHA` | float64 | Pinnacle: Asian-Handicap-Quote Auswaertsteam (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `MaxCAHH` | float64 | Marktmaximum (hoechste Quote aller erfassten Buchmacher, Quelle Oddsportal): Asian-Handicap-Quote Heimteam (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `MaxCAHA` | float64 | Marktmaximum (hoechste Quote aller erfassten Buchmacher, Quelle Oddsportal): Asian-Handicap-Quote Auswaertsteam (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `AvgCAHH` | float64 | Marktdurchschnitt (Mittel aller erfassten Buchmacher, Quelle Oddsportal): Asian-Handicap-Quote Heimteam (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `AvgCAHA` | float64 | Marktdurchschnitt (Mittel aller erfassten Buchmacher, Quelle Oddsportal): Asian-Handicap-Quote Auswaertsteam (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `BFECAHH` | float64 | Betfair Exchange (Boersen-Quote): Asian-Handicap-Quote Heimteam (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `BFECAHA` | float64 | Betfair Exchange (Boersen-Quote): Asian-Handicap-Quote Auswaertsteam (Closing-Quote, letzter Stand vor Anpfiff) | ja |
| `Attendance` | int | Zuschauerzahl (nur wenige alte Saisons, v.a. 2000/01-2001/02 England/Schottland/Deutschland) | nein |
| `HHW` | int | Home Hit Woodwork: Pfosten/Latte-Treffer Heimteam (nur alte Saisons) | nein |
| `AHW` | int | Away Hit Woodwork: Pfosten/Latte-Treffer Auswaertsteam (nur alte Saisons) | nein |
| `HFKC` | int | Home Free Kicks Conceded: verursachte Freistoesse Heimteam inkl. Fouls und Abseits, Ersatz wo Foul-Daten fehlen (Frankreich 2., Belgien 1., Griechenland 1. Liga) | nein |
| `AFKC` | int | Away Free Kicks Conceded: verursachte Freistoesse Auswaertsteam (siehe HFKC) | nein |
| `HO` | int | Home Offsides: Abseits Heimteam (nur alte Saisons) | nein |
| `AO` | int | Away Offsides: Abseits Auswaertsteam (nur alte Saisons) | nein |
| `HBP` | int | Home Booking Points: Karten-Punkte Heimteam (10 = Gelb, 25 = Rot, nur alte Saisons) | nein |
| `ABP` | int | Away Booking Points: Karten-Punkte Auswaertsteam (10 = Gelb, 25 = Rot, nur alte Saisons) | nein |
| `B365AH` | float | Bet365: Handicap-Groesse Asian Handicap (Heimteam, aeltere Saisons) | nein |
| `BFDH` | float | Betfred: 1X2-Quote auf Heimsieg (Saison 2025/26 aktiv; Closing-Variante BFDCH) | nein |
| `BFDD` | float | Betfred: 1X2-Quote auf Unentschieden (Saison 2025/26 aktiv; Closing-Variante BFDCD) | nein |
| `BFDA` | float | Betfred: 1X2-Quote auf Auswaertssieg (Saison 2025/26 aktiv; Closing-Variante BFDCA) | nein |
| `BMGMH` | float | BetMGM: 1X2-Quote auf Heimsieg (Saison 2025/26 aktiv; Closing-Variante BMGMCH) | nein |
| `BMGMD` | float | BetMGM: 1X2-Quote auf Unentschieden (Saison 2025/26 aktiv; Closing-Variante BMGMCD) | nein |
| `BMGMA` | float | BetMGM: 1X2-Quote auf Auswaertssieg (Saison 2025/26 aktiv; Closing-Variante BMGMCA) | nein |
| `BVH` | float | BetVictor: 1X2-Quote auf Heimsieg (Saison 2025/26 aktiv; Closing-Variante BVCH) | nein |
| `BVD` | float | BetVictor: 1X2-Quote auf Unentschieden (Saison 2025/26 aktiv; Closing-Variante BVCD) | nein |
| `BVA` | float | BetVictor: 1X2-Quote auf Auswaertssieg (Saison 2025/26 aktiv; Closing-Variante BVCA) | nein |
| `CLH` | float | Coral: 1X2-Quote auf Heimsieg (historisch, seit 2025/26 wieder aktiv; Closing-Variante CLCH) | nein |
| `CLD` | float | Coral: 1X2-Quote auf Unentschieden (historisch, seit 2025/26 wieder aktiv; Closing-Variante CLCD) | nein |
| `CLA` | float | Coral: 1X2-Quote auf Auswaertssieg (historisch, seit 2025/26 wieder aktiv; Closing-Variante CLCA) | nein |
| `LBH` | float | Ladbrokes: 1X2-Quote auf Heimsieg (historisch, seit 2025/26 wieder aktiv; Closing-Variante LBCH) | nein |
| `LBD` | float | Ladbrokes: 1X2-Quote auf Unentschieden (historisch, seit 2025/26 wieder aktiv; Closing-Variante LBCD) | nein |
| `LBA` | float | Ladbrokes: 1X2-Quote auf Auswaertssieg (historisch, seit 2025/26 wieder aktiv; Closing-Variante LBCA) | nein |
| `BSH` | float | Blue Square: 1X2-Quote auf Heimsieg (historisch; Closing-Variante BSCH) | nein |
| `BSD` | float | Blue Square: 1X2-Quote auf Unentschieden (historisch; Closing-Variante BSCD) | nein |
| `BSA` | float | Blue Square: 1X2-Quote auf Auswaertssieg (historisch; Closing-Variante BSCA) | nein |
| `GBH` | float | Gamebookers: 1X2-Quote auf Heimsieg (historisch; Closing-Variante GBCH) | nein |
| `GBD` | float | Gamebookers: 1X2-Quote auf Unentschieden (historisch; Closing-Variante GBCD) | nein |
| `GBA` | float | Gamebookers: 1X2-Quote auf Auswaertssieg (historisch; Closing-Variante GBCA) | nein |
| `IWH` | float | Interwetten: 1X2-Quote auf Heimsieg (historisch; Closing-Variante IWCH) | nein |
| `IWD` | float | Interwetten: 1X2-Quote auf Unentschieden (historisch; Closing-Variante IWCD) | nein |
| `IWA` | float | Interwetten: 1X2-Quote auf Auswaertssieg (historisch; Closing-Variante IWCA) | nein |
| `SOH` | float | Sporting Odds: 1X2-Quote auf Heimsieg (historisch; Closing-Variante SOCH) | nein |
| `SOD` | float | Sporting Odds: 1X2-Quote auf Unentschieden (historisch; Closing-Variante SOCD) | nein |
| `SOA` | float | Sporting Odds: 1X2-Quote auf Auswaertssieg (historisch; Closing-Variante SOCA) | nein |
| `SBH` | float | Sportingbet: 1X2-Quote auf Heimsieg (historisch; Closing-Variante SBCH) | nein |
| `SBD` | float | Sportingbet: 1X2-Quote auf Unentschieden (historisch; Closing-Variante SBCD) | nein |
| `SBA` | float | Sportingbet: 1X2-Quote auf Auswaertssieg (historisch; Closing-Variante SBCA) | nein |
| `SJH` | float | Stan James: 1X2-Quote auf Heimsieg (historisch; Closing-Variante SJCH) | nein |
| `SJD` | float | Stan James: 1X2-Quote auf Unentschieden (historisch; Closing-Variante SJCD) | nein |
| `SJA` | float | Stan James: 1X2-Quote auf Auswaertssieg (historisch; Closing-Variante SJCA) | nein |
| `SYH` | float | Stanleybet: 1X2-Quote auf Heimsieg (historisch; Closing-Variante SYCH) | nein |
| `SYD` | float | Stanleybet: 1X2-Quote auf Unentschieden (historisch; Closing-Variante SYCD) | nein |
| `SYA` | float | Stanleybet: 1X2-Quote auf Auswaertssieg (historisch; Closing-Variante SYCA) | nein |
| `VCH` | float | VC Bet (heute BetVictor): 1X2-Quote auf Heimsieg (historisch; Closing-Variante VCCH) | nein |
| `VCD` | float | VC Bet (heute BetVictor): 1X2-Quote auf Unentschieden (historisch; Closing-Variante VCCD) | nein |
| `VCA` | float | VC Bet (heute BetVictor): 1X2-Quote auf Auswaertssieg (historisch; Closing-Variante VCCA) | nein |
| `PH` | float | Pinnacle 1X2-Quote Heimsieg (alternatives Kuerzel zu PSH in manchen Dateien) | nein |
| `PD` | float | Pinnacle 1X2-Quote Unentschieden (alternatives Kuerzel zu PSD) | nein |
| `PA` | float | Pinnacle 1X2-Quote Auswaertssieg (alternatives Kuerzel zu PSA) | nein |
| `GB>2.5` | float | Gamebookers Over-2.5-Tore-Quote (historisch) | nein |
| `GB<2.5` | float | Gamebookers Under-2.5-Tore-Quote (historisch) | nein |
| `GBAHH` | float | Gamebookers Asian-Handicap-Quote Heimteam (historisch) | nein |
| `GBAHA` | float | Gamebookers Asian-Handicap-Quote Auswaertsteam (historisch) | nein |
| `GBAH` | float | Gamebookers Handicap-Groesse (historisch) | nein |
| `LBAHH` | float | Ladbrokes Asian-Handicap-Quote Heimteam (historisch) | nein |
| `LBAHA` | float | Ladbrokes Asian-Handicap-Quote Auswaertsteam (historisch) | nein |
| `LBAH` | float | Ladbrokes Handicap-Groesse (historisch) | nein |
| `Bb1X2` | int | Anzahl BetBrain-Buchmacher fuer 1X2-Max/Avg (Saisons bis ca. 2018/19) | nein |
| `BbMxH` | float | BetBrain Maximum 1X2-Quote Heimsieg (bis ca. 2018/19, Vorgaenger von MaxH) | nein |
| `BbAvH` | float | BetBrain Durchschnitt 1X2-Quote Heimsieg (bis ca. 2018/19, Vorgaenger von AvgH) | nein |
| `BbMxD` | float | BetBrain Maximum 1X2-Quote Unentschieden (bis ca. 2018/19) | nein |
| `BbAvD` | float | BetBrain Durchschnitt 1X2-Quote Unentschieden (bis ca. 2018/19) | nein |
| `BbMxA` | float | BetBrain Maximum 1X2-Quote Auswaertssieg (bis ca. 2018/19) | nein |
| `BbAvA` | float | BetBrain Durchschnitt 1X2-Quote Auswaertssieg (bis ca. 2018/19) | nein |
| `BbOU` | int | Anzahl BetBrain-Buchmacher fuer Over/Under-2.5-Max/Avg (bis ca. 2018/19) | nein |
| `BbMx>2.5` | float | BetBrain Maximum Over-2.5-Quote (bis ca. 2018/19) | nein |
| `BbAv>2.5` | float | BetBrain Durchschnitt Over-2.5-Quote (bis ca. 2018/19) | nein |
| `BbMx<2.5` | float | BetBrain Maximum Under-2.5-Quote (bis ca. 2018/19) | nein |
| `BbAv<2.5` | float | BetBrain Durchschnitt Under-2.5-Quote (bis ca. 2018/19) | nein |
| `BbAH` | int | Anzahl BetBrain-Buchmacher fuer Asian-Handicap-Max/Avg (bis ca. 2018/19) | nein |
| `BbAHh` | float | BetBrain Handicap-Groesse Heimteam (bis ca. 2018/19, Vorgaenger von AHh) | nein |
| `BbMxAHH` | float | BetBrain Maximum Asian-Handicap-Quote Heimteam (bis ca. 2018/19) | nein |
| `BbAvAHH` | float | BetBrain Durchschnitt Asian-Handicap-Quote Heimteam (bis ca. 2018/19) | nein |
| `BbMxAHA` | float | BetBrain Maximum Asian-Handicap-Quote Auswaertsteam (bis ca. 2018/19) | nein |
| `BbAvAHA` | float | BetBrain Durchschnitt Asian-Handicap-Quote Auswaertsteam (bis ca. 2018/19) | nein |

### Bekannte Bugs und Fallstricke

- **Problem:** HTTP 503 beim Download: eine WAF von football-data.co.uk blockt den Go-TLS-Fingerprint des tls_requests-Clients von soccerdata 1.9.0 (kein Cloudflare, User-Agent irrelevant, der Client sendet ohnehin einen Chrome-UA). read_games wirft nach 5 Retries ConnectionError (live reproduziert am 2026-07-10, Ursache verifiziert am 2026-07-16: curl, Browser und plain requests kommen mit jedem UA durch, nur tls_requests bekommt 503).
  - **Fix:** Im Fork gefixt (Pin 1e62271): MatchHistory._init_session nutzt eine plain-requests-Session. Live verifiziert (D1 2024/25: 306 Spiele inkl. Closing Odds). Damit geht auch die laufende Saison (no_cache) direkt. Der fruehere Cache-Seeding-Workaround mit curl -A funktionierte wegen curls normalem TLS-Fingerprint, nicht wegen des Headers, und ist obsolet.
  - Issue: https://github.com/probberechts/soccerdata/issues/927
- **Problem:** Encoding-Wechsel: CSVs ab Saison 2024/25 sind UTF-8-SIG statt latin-1, aeltere soccerdata-Versionen parsen Umlaute/BOM falsch.
  - **Fix:** In soccerdata >= 1.8.5 gefixt (_parse_csv waehlt Encoding nach Saison). Installierte 1.9.0 ist ok.
  - Issue: https://github.com/probberechts/soccerdata/pull/788
- **Problem:** BOM-Zeichen in Spaltennamen der neuen CSVs fuehrte zu kaputten Spaltennamen (z.B. '\ufeffDiv').
  - **Fix:** Gefixt (UTF-8-SIG-Encoding schluckt den BOM). In 1.9.0 enthalten.
  - Issue: https://github.com/probberechts/soccerdata/pull/751
- **Problem:** Datum-Parsing: alte Saisons nutzen 2-stellige Jahre (dd/mm/yy), was frueher zu falschen Daten fuehrte.
  - **Fix:** Gefixt via pd.to_datetime(format='mixed', dayfirst=True). In 1.9.0 enthalten.
  - Issue: https://github.com/probberechts/soccerdata/pull/722
- **Problem:** Fehlende Kickoff-Zeit: Saisons vor ca. 2019/20 haben keine Time-Spalte, ausserdem vereinzelt leere Time-Werte.
  - **Fix:** soccerdata setzt dann 12:00 als Platzhalter-Anstosszeit. Kein Fehler, aber bei zeitbasierten Joins beachten.
  - Issue: https://github.com/probberechts/soccerdata/issues/706
- **Problem:** PerformanceWarning 'DataFrame is highly fragmented' bei read_games (pandas 3.x).
  - **Fix:** Nur kosmetisch, Ergebnis korrekt. Bei Bedarf df = df.copy() nach dem Einlesen.

### Hinweise

- Quoten sind Dezimalquoten (europaeisch). Pre-closing-Quoten werden freitags (Wochenendspiele) bzw. dienstags (Wochenspiele) erhoben, Closing-Quoten (C-Spalten) sind der letzte Stand vor Anpfiff.
- Implizite Buchmacher-Marge: 1/H + 1/D + 1/A > 1. Fuer faire Wahrscheinlichkeiten normalisieren, Pinnacle (PS*/P*) und Betfair Exchange (BFE*) gelten als schaerfste Preise.
- Die Spaltenmenge variiert je Division und Saison. Ein Multi-Liga/Multi-Saison-DataFrame enthaelt die Union, fehlende Kombinationen sind NaN. Robust selektieren, nie feste Spaltenpositionen nutzen.
- game-Index ist der gemeinsame Join-Key zu anderen soccerdata-Readern (FBref, Understat etc.), Teamnamen dafuer ggf. ueber teamname_replacements.json angleichen.
- Div (CSV) wird zu league uebersetzt; nur in soccerdata konfigurierte Ligen werden zurueckuebersetzt, daher muss jede gewuenschte Division im league_dict stehen.
- Extra-Ligen (/new/{LAND}.csv): ein CSV pro Land mit allen Saisons ab 2012, Schema Country,League,Season,Date,Time,Home,Away,HG,AG,Res plus Closing-1X2 (PSC,MaxC,AvgC,BFEC,B365C, live geprueft an BRA.csv). Keine Match-Statistiken. Fuer SquadVector nur per eigenem Download nutzbar.
- Fixtures: football-data.co.uk bietet zusaetzlich fixtures.csv (anstehende Spiele mit Quoten) unter https://www.football-data.co.uk/fixtures.csv, nicht von soccerdata abgedeckt.
- Saisontiefe je Division stammt aus der Website-Doku, live nur stichprobenartig bestaetigt (9394/E0, 9495/SC0, 2526/E0, new/BRA, new/JPN, alle HTTP 200).
- Lizenz/Nutzung: Daten sind frei fuer den persoenlichen Gebrauch, football-data.co.uk bittet um Quellenangabe. Fuer ein akademisches Projekt unkritisch.

### Quellen

- https://www.football-data.co.uk/notes.txt
- https://www.football-data.co.uk/data.php
- https://www.football-data.co.uk/downloadm.php
- https://soccerdata.readthedocs.io/en/latest/datasources/MatchHistory.html
- https://github.com/probberechts/soccerdata
- https://github.com/probberechts/soccerdata/issues/927
- /mnt/c/dev/wbs_final_project/.venv/lib/python3.11/site-packages/soccerdata/match_history.py

## 9. StatsBomb Open Data (via statsbombpy 1.21.0)

Verifikationsgrad: **live**

Stand der Probe: 2026-07-10

### Status und Zugriff

**Status**

ok. Alle Open-Data-Reader live getestet (competitions, matches, events, lineups, frames). Aggregat-Reader (player/team stats) sind API-only und werfen ohne Credentials definierte Exceptions.

**Zugriff**

Kein API-Key noetig fuer Open Data. statsbombpy laedt JSON direkt von raw.githubusercontent.com (Repo statsbomb/open-data, Branch master). Mit SB_USERNAME/SB_PASSWORD (zahlende Kunden) geht derselbe Code gegen https://data.statsbombservices.com (API-Versionen: competitions v4, matches v6, lineups v5, events v10, 360-frames v2, player-match-stats v7, player-season-stats v6, team-season-stats v3, team-match-stats v3).

**Auth**

Open Data: keine. API: HTTP Basic Auth via creds={'user':..., 'passwd':...} oder Env-Vars SB_USERNAME/SB_PASSWORD. Ohne Credentials wird bei jedem Call eine NoAuthWarning ausgegeben (harmlos).

**Lizenz**

Frei fuer Forschung/Lehre und nicht-kommerzielle Nutzung. Bedingungen (LICENSE in github.com/statsbomb/open-data): StatsBomb/Hudl StatsBomb als Datenquelle nennen, bei Visualisierungen StatsBomb-Logo verwenden, keine kommerzielle Weiterverwertung, kein Re-Hosting als eigenes Datenprodukt. Fuer SquadVector (akademisch, lokal) passend, Attribution einplanen.

**Koordinatensystem**

- **pitch:** 120 x 80 Yards. x: 0 (eigenes Tor) bis 120 (gegnerisches Tor), y: 0 (linke Seitenlinie aus Sicht der Angriffsrichtung, im Standard-Plot oben) bis 80. Ursprung oben links.
- **orientierung:** Alle Locations sind pro Event so normalisiert, dass das ausfuehrende Team immer von links (x=0) nach rechts (x=120) angreift. Kein Umrechnen pro Halbzeit noetig.
- **z_achse:** shot_end_location und goalkeeper_end_location koennen 3D sein [x, y, z], z = Hoehe in Yards.
- **fidelity:** Schuesse und deren Freeze-Frames auf 0.1 Yard genau, uebrige Events auf 1 Yard (Zellenmitte, daher .5-Werte). Versionen pro Match in matches(): shot_fidelity_version, xy_fidelity_version, data_version.
- **tore:** Torpfosten bei y=36 und y=44, Tor bei x=0 bzw. x=120.

### Rate Limits

Keine offiziellen Limits fuer Open Data (GitHub raw). GitHub drosselt unauthentifizierte Raw-Zugriffe bei aggressivem Parallelzugriff (HTTP 429). statsbombpy installiert beim Import von api_client global requests_cache (SQLite in tempdir, TTL 600s), wiederholte Calls innerhalb 10 min treffen den Cache. Empfehlung: sequentiell laden, fuer Bulk-Downloads eigenes persistentes Caching (z.B. Repo einmalig klonen: git clone https://github.com/statsbomb/open-data, ~5 GB) statt competition_events ueber HTTP.

### Ligen-Abdeckung

Out of the box:

- competition: 1. Bundesliga, country: Germany, competition_id: 9, gender: male
  - **seasons:**
    - season: 2015/2016, season_id: 27, matches: 34, abdeckung: nur Bayer Leverkusen, 360: False
    - season: 2023/2024, season_id: 281, matches: 34, abdeckung: nur Bayer Leverkusen (ungeschlagene Meistersaison), 360: True
- competition: African Cup of Nations, country: Africa, competition_id: 1267, gender: male
  - **seasons:**
    - season: 2023, season_id: 107, matches: 52, abdeckung: komplett, 360: True
- competition: Champions League, country: Europe, competition_id: 16, gender: male
  - **seasons:**
    - season: 1970/1971 bis 2018/2019, matches: 1 pro Saison, abdeckung: NUR das Finale jeder Saison (17 Saisons), 360: False
      - **season_ids:**
        - 276
        - 71
        - 277
        - 76
        - 44
        - 37
        - 39
        - 41
        - 21
        - 22
        - 23
        - 24
        - 25
        - 26
        - 27
        - 2
        - 1
        - 4
- competition: Copa America, country: South America, competition_id: 223, gender: male
  - **seasons:**
    - season: 2024, season_id: 282, abdeckung: Turnier, 360: False
- competition: Copa del Rey, country: Spain, competition_id: 87, gender: male, abdeckung: historische Einzelspiele, 360: False
  - **seasons:**
    - season: 1977/1978, season_id: 279
    - season: 1982/1983, season_id: 268
    - season: 1983/1984, season_id: 84
- competition: FA Women's Super League, country: England, competition_id: 37, gender: female, 360: False
  - **seasons:**
    - season: 2018/2019, season_id: 4
    - season: 2019/2020, season_id: 42
    - season: 2020/2021, season_id: 90, matches: 131, abdeckung: komplette Liga
    - season: 2023/2024, season_id: 281
- competition: FIFA U20 World Cup, country: International, competition_id: 1470, gender: male, 360: False
  - **seasons:**
    - season: 1979, season_id: 274
- competition: FIFA World Cup, country: International, competition_id: 43, gender: male
  - **seasons:**
    - season: 1958, season_id: 269
    - season: 1962, season_id: 270
    - season: 1970, season_id: 272
    - season: 1974, season_id: 51
    - season: 1986, season_id: 54
    - season: 1990, season_id: 55
    - season: 2018, season_id: 3, abdeckung: komplett
    - season: 2022, season_id: 106, matches: 64, abdeckung: komplett, 360: True
- competition: Frauen Bundesliga, country: Germany, competition_id: 135, gender: female, 360: False
  - **seasons:**
    - season: 2023/2024, season_id: 281
- competition: Indian Super League, country: India, competition_id: 1238, gender: male, 360: False
  - **seasons:**
    - season: 2021/2022, season_id: 108
- competition: La Liga, country: Spain, competition_id: 11, gender: male
  - **seasons:**
    - season: 1973/1974, season_id: 278
    - season: 2004/2005 bis 2020/2021 (17 Saisons, season_ids 37,38,39,40,41,21,22,23,24,25,26,27,2,1,4,42,90), abdeckung: nur FC Barcelona (Messi Data Biography), AUSSER 2015/2016 (season_id 27): komplette Liga mit 380 Spielen. 2020/2021 (season_id 90, 35 Spiele) hat 360-Daten, 360: nur 2020/2021
- competition: Liga F, country: Spain, competition_id: 182, gender: female, 360: False
  - **seasons:**
    - season: 2023/2024, season_id: 281
- competition: Liga Profesional, country: Argentina, competition_id: 81, gender: male, 360: False
  - **seasons:**
    - season: 1981, season_id: 275
    - season: 1997/1998, season_id: 48
- competition: Ligue 1, country: France, competition_id: 7, gender: male
  - **seasons:**
    - season: 2015/2016, season_id: 27, matches: 377, abdeckung: komplette Liga (3 Spiele fehlen), 360: False
    - season: 2021/2022, season_id: 108, matches: 26, abdeckung: Teilmenge, 360: True
    - season: 2022/2023, season_id: 235, matches: 32, abdeckung: Teilmenge, 360: True
- competition: Major League Soccer, country: United States of America, competition_id: 44, gender: male
  - **seasons:**
    - season: 2023, season_id: 107, matches: 6, abdeckung: nur 6 Spiele (Messi-Debuet bei Inter Miami), 360: True
- competition: NWSL, country: United States of America, competition_id: 49, gender: female, 360: False
  - **seasons:**
    - season: 2018, season_id: 3
    - season: 2023, season_id: 107
- competition: North American League, country: North and Central America, competition_id: 116, gender: male, 360: False
  - **seasons:**
    - season: 1977, season_id: 68
- competition: Premier League, country: England, competition_id: 2, gender: male
  - **seasons:**
    - season: 2003/2004, season_id: 44, matches: 38, abdeckung: nur Arsenal (Invincibles), 360: False
    - season: 2015/2016, season_id: 27, matches: 380, abdeckung: komplette Liga, 360: False
- competition: Serie A, country: Italy, competition_id: 12, gender: male
  - **seasons:**
    - season: 1986/1987, season_id: 86
    - season: 2015/2016, season_id: 27, matches: 380, abdeckung: komplette Liga, 360: False
- competition: Serie A Women, country: Italy, competition_id: 131, gender: female, 360: False
  - **seasons:**
    - season: 2023/2024, season_id: 281
- competition: UEFA Euro, country: Europe, competition_id: 55, gender: male
  - **seasons:**
    - season: 2020, season_id: 43, abdeckung: komplett, 360: True
    - season: 2024, season_id: 282, matches: 51, abdeckung: komplett, 360: True
- competition: UEFA Europa League, country: Europe, competition_id: 35, gender: male, 360: False
  - **seasons:**
    - season: 1988/1989, season_id: 75
- competition: UEFA Women's Euro, country: Europe, competition_id: 53, gender: female
  - **seasons:**
    - season: 2022, season_id: 106, abdeckung: komplett, 360: True
    - season: 2025, season_id: 315, matches: 31, abdeckung: komplett, 360: True
- competition: Women's World Cup, country: International, competition_id: 72, gender: female
  - **seasons:**
    - season: 2019, season_id: 30, abdeckung: komplett
    - season: 2023, season_id: 107, abdeckung: komplett, 360: True

**Erweiterbarkeit**

Nein. Open Data ist ein fixer, von StatsBomb kuratierter Datensatz (Stand 2026-07-10: 80 Wettbewerb/Saison-Kombinationen, live gezaehlt). Keine Konfiguration erweitert die Abdeckung. Mehr Ligen/Saisons nur ueber kommerziellen StatsBomb-API-Zugang (gleiche statsbombpy-Aufrufe mit creds). StatsBomb ergaenzt das Open-Data-Repo unregelmaessig (zuletzt u.a. Women's Euro 2025).

### Saisontiefe

1958 (WM) bis 2025 (UEFA Women's Euro 2025). Klub-Fussball: 1970/71 (CL-Finale) bis 2023/24. Durchgehende Tiefe nur fuer Barcelona in La Liga (2004/05 bis 2020/21). Komplette Liga-Saisons: Big-5 2015/16 (PL, La Liga, Serie A je 380, Ligue 1 377, Bundesliga NUR Leverkusen mit 34) sowie FAWSL 18/19-20/21. 360-Daten erst ab 2020 (Euro 2020 und neuere Releases).

### Reader, Tabellen und Endpoints

#### `competitions`

Signatur: `sb.competitions(fmt='dataframe', creds=DEFAULT_CREDS) -> pd.DataFrame | dict`

Alle verfuegbaren Wettbewerb/Saison-Kombinationen (Open Data: 80 Zeilen, live 2026-07-10). fmt='dict' liefert Dict mit Key (country_name, competition_name, season_name, competition_gender). Eine Zeile pro Wettbewerb+Saison.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `competition_id` | int | Wettbewerbs-ID (z.B. 9 = 1. Bundesliga, 11 = La Liga, 43 = FIFA World Cup) |
| `season_id` | int | Saison-ID (z.B. 27 = 2015/2016, 281 = 2023/2024). Zusammen mit competition_id Schluessel fuer matches() |
| `country_name` | str | Land bzw. Region des Wettbewerbs (auch 'Europe', 'International', 'Africa') |
| `competition_name` | str | Wettbewerbsname |
| `competition_gender` | str | 'male' oder 'female' |
| `competition_youth` | bool | Jugendwettbewerb ja/nein |
| `competition_international` | bool | Nationalmannschafts-Wettbewerb ja/nein |
| `season_name` | str | Saison als Text ('2015/2016' oder Jahr '2022') |
| `match_updated` | str (ISO-Timestamp) | Letzte Aktualisierung der Event-Daten dieser Saison |
| `match_updated_360` | str\|null | Letzte Aktualisierung der 360-Daten (null wenn keine) |
| `match_available` | str (ISO-Timestamp) | Verfuegbarkeit der Event-Daten |
| `match_available_360` | str\|null | Verfuegbarkeit von 360-Daten. null = keine 360-Frames fuer diese Saison |

#### `matches`

Signatur: `sb.matches(competition_id: int, season_id: int, fmt='dataframe', creds=DEFAULT_CREDS) -> pd.DataFrame | dict`

Spielliste einer Saison mit Ergebnis, Teams, Trainern, Stadion, Schiedsrichter. Live-Probe: Bundesliga 2023/24 (9, 281) = 34 Spiele. 54 Spalten (statsbombpy >= 1.21 flacht Manager/Teams/Stadion/Referee weit auf).

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `match_id` | int | Eindeutige Spiel-ID, Schluessel fuer events(), lineups(), frames() |
| `match_date` | str (YYYY-MM-DD) | Spieldatum |
| `kick_off` | str (HH:MM:SS.mmm) | Anstosszeit (lokal) |
| `home_score` | int | Tore Heimteam |
| `away_score` | int | Tore Auswaertsteam |
| `match_status` | str | Status der Event-Daten ('available') |
| `match_status_360` | str | Status der 360-Daten ('available'/'unscheduled') |
| `last_updated` | str (ISO) | Letztes Update Event-Daten |
| `last_updated_360` | str\|null | Letztes Update 360-Daten |
| `match_week` | int | Spieltag |
| `competition_id` | int | Wettbewerbs-ID |
| `competition_country_name` | str | Land des Wettbewerbs |
| `competition_name` | str | Wettbewerbsname |
| `competition` | str | Kombi-String 'Land - Wettbewerb' (z.B. 'Germany - 1. Bundesliga') |
| `season_id` | int | Saison-ID |
| `season` | str | Saisonname (z.B. '2023/2024') |
| `home_team_id` | int | Team-ID Heim |
| `home_team` | str | Teamname Heim |
| `home_team_gender` | str | Geschlecht Heimteam |
| `home_team_group` | str\|null | Turniergruppe Heim (null bei Liga) |
| `home_team_country_id` | int | Land-ID Heimteam |
| `home_team_country_name` | str | Land Heimteam |
| `away_team_id` | int | Team-ID Auswaerts |
| `away_team` | str | Teamname Auswaerts |
| `away_team_gender` | str | Geschlecht Auswaertsteam |
| `away_team_group` | str\|null | Turniergruppe Auswaerts |
| `away_team_country_id` | int | Land-ID Auswaertsteam |
| `away_team_country_name` | str | Land Auswaertsteam |
| `competition_stage_id` | int | Phase-ID (1=Regular Season, 10=Group Stage, 15=Semi-finals, 26=Final ...) |
| `competition_stage` | str | Phasenname |
| `stadium_id` | int | Stadion-ID |
| `stadium` | str | Stadionname |
| `stadium_country_id` | int | Land-ID Stadion |
| `stadium_country_name` | str | Land Stadion |
| `referee_id` | int | Schiedsrichter-ID |
| `referee` | str | Schiedsrichtername |
| `referee_country_id` | int | Land-ID Schiedsrichter |
| `referee_country_name` | str | Land Schiedsrichter |
| `home_managers` | str | Trainername(n) Heim, kommagetrennt |
| `away_managers` | str | Trainername(n) Auswaerts, kommagetrennt |
| `home_manager_id` | int | Trainer-ID Heim |
| `home_manager_name` | str | Trainer voller Name Heim |
| `home_manager_nickname` | str\|null | Trainer-Kurzname Heim |
| `home_manager_dob` | str (YYYY-MM-DD) | Geburtsdatum Trainer Heim |
| `home_manager_country_id` | int | Land-ID Trainer Heim |
| `home_manager_country_name` | str | Land Trainer Heim |
| `away_manager_id` | int | Trainer-ID Auswaerts |
| `away_manager_name` | str | Trainer voller Name Auswaerts |
| `away_manager_nickname` | str\|null | Trainer-Kurzname Auswaerts |
| `away_manager_dob` | str (YYYY-MM-DD) | Geburtsdatum Trainer Auswaerts |
| `away_manager_country_id` | int | Land-ID Trainer Auswaerts |
| `away_manager_country_name` | str | Land Trainer Auswaerts |
| `data_version` | str | Event-Datenversion des Spiels (z.B. '1.1.0') |
| `shot_fidelity_version` | str\|null | Genauigkeitsversion Schuss-Koordinaten ('2' = 0.1-Yard-Fidelity) |
| `xy_fidelity_version` | str\|null | Genauigkeitsversion uebrige Koordinaten ('2' = hohe Fidelity) |

#### `events`

Signatur: `sb.events(match_id: int, split=False, filters={}, fmt='dataframe', flatten_attrs=True, creds=DEFAULT_CREDS, include_360_metrics=False) -> pd.DataFrame | dict`

Alle Events eines Spiels (~3300-3900 Zeilen pro Spiel). split=True liefert Dict {event_typ_plural: DataFrame} mit Keys wie 'passes', 'shots', 'carrys', 'ball_receipts', '50/50s'. flatten_attrs=True (Default) flacht typspezifische Attribute zu praefixierten Spalten (pass_*, shot_*, goalkeeper_* ...). Die 33 Event-Typen: Starting XI, Half Start, Half End, Pass, Ball Receipt*, Carry, Pressure, Foul Committed, Foul Won, Duel, Interception, Block, Ball Recovery, Dispossessed, Clearance, Dribble, Dribbled Past, Miscontrol, Shot, Goal Keeper, Injury Stoppage, Substitution, Shield, Tactical Shift, Own Goal Against, Own Goal For, Bad Behaviour, Player Off, Player On, 50/50, Error, Offside, Referee Ball-Drop (Pressure, Dispossessed, Dribbled Past, Shield, Own Goal For/Against, Error, Offside, Starting XI, Tactical Shift, Player On haben KEINE eigenen Attribut-Spalten). Kategorische Attribute (dicts mit id/name) werden zu Namens-Strings, IDs bleiben nur fuer possession_team, player, team, pass_recipient, substitution_outcome, substitution_replacement erhalten. Die Spaltenmenge ist die Union der im Spiel vorkommenden Felder, seltene Flags fehlen also je nach Spiel. include_360_metrics=True nur mit API-Credentials (wirft sonst Exception), ergaenzt dann visible_teammates/visible_opponents. Live-Probe: match 3895292 (Union Berlin - Leverkusen) = 3843 Events, 91 Spalten; Union mit WM-Finale 2022 (3869685) roh verifiziert.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `id` | str (UUID) | Eindeutige Event-ID, Join-Key zu frames() und related_events |
| `index` | int | Laufende Nummer des Events im Spiel (chronologisch) |
| `period` | int | Spielabschnitt: 1=1.HZ, 2=2.HZ, 3/4=Verlaengerung, 5=Elfmeterschiessen |
| `timestamp` | str (HH:MM:SS.mmm) | Zeit seit Beginn des Spielabschnitts |
| `minute` | int | Spielminute (laeuft ueber Abschnitte weiter) |
| `second` | int | Sekunde innerhalb der Minute |
| `type` | str | Event-Typ-Name (einer der 33 Typen, z.B. 'Pass', 'Shot', 'Pressure', 'Ball Receipt*') |
| `possession` | int | Laufende Nummer der Ballbesitzphase |
| `possession_team` | str | Team in Ballbesitz waehrend dieser Phase |
| `possession_team_id` | int | Team-ID des Ballbesitz-Teams |
| `play_pattern` | str | Entstehung der Phase: Regular Play, From Corner, From Free Kick, From Throw In, From Kick Off, From Counter, From Goal Kick, From Keeper, Other |
| `team` | str | Ausfuehrendes Team |
| `team_id` | int | ID des ausfuehrenden Teams |
| `player` | str | Ausfuehrender Spieler (NaN bei Team-Events wie Half Start) |
| `player_id` | float | Spieler-ID (stabil ueber Spiele/Saisons, zentraler Join-Key fuer Scouting) |
| `position` | str | Position des Spielers zum Eventzeitpunkt (25 Positionen, z.B. 'Center Forward', 'Right Center Back') |
| `location` | list[float] [x, y] | Ort des Events, Pitch 120x80, Angriffsrichtung immer nach x=120 |
| `duration` | float | Dauer des Events in Sekunden (v.a. Pass, Carry, Pressure) |
| `under_pressure` | bool (True/NaN) | Event unter gegnerischem Druck ausgefuehrt |
| `counterpress` | bool (True/NaN) | Defensivaktion innerhalb 5s nach eigenem Ballverlust (Gegenpressing), bei Pressure/Duel/Foul/Interception u.a. |
| `off_camera` | bool (True/NaN) | Event ausserhalb des Kamerabilds (Location weniger verlaesslich) |
| `out` | bool (True/NaN) | Ball ging ins Aus |
| `related_events` | list[str UUID] | IDs zusammenhaengender Events (Pass<->Ball Receipt, Shot<->GK-Aktion, Duel<->Dribble) |
| `tactics` | dict | Nur bei Starting XI / Tactical Shift: {formation: int (z.B. 442), lineup: [{player, position, jersey_number}]} |
| `match_id` | int | Spiel-ID (von statsbombpy ergaenzt) |
| `pass_recipient` | str | Passempfaenger (intendiert, auch bei Fehlpass) |
| `pass_recipient_id` | float | Spieler-ID des Empfaengers |
| `pass_length` | float | Passlaenge in Yards |
| `pass_angle` | float | Passwinkel in Radiant (0 = Richtung gegnerisches Tor, pi/-pi = rueckwaerts, positiv = im Uhrzeigersinn) |
| `pass_height` | str | Ground Pass, Low Pass (unter Schulterhoehe), High Pass (ueber Schulterhoehe) |
| `pass_end_location` | list[float] [x, y] | Zielkoordinate des Passes |
| `pass_body_part` | str | Right Foot, Left Foot, Head, Keeper Arm, Drop Kick, Other, No Touch |
| `pass_type` | str | Standardsituation/Kontext: Corner, Free Kick, Goal Kick, Throw-in, Kick Off, Recovery, Interception (NaN = normaler Pass aus dem Spiel) |
| `pass_outcome` | str | NaN = angekommen! Sonst: Incomplete, Out, Pass Offside, Injury Clearance, Unknown |
| `pass_technique` | str | Through Ball, Inswinging, Outswinging, Straight (v.a. bei Flanken/Standards) |
| `pass_cross` | bool (True/NaN) | Flanke |
| `pass_switch` | bool (True/NaN) | Seitenverlagerung |
| `pass_through_ball` | bool (True/NaN) | Steilpass hinter die Abwehrkette |
| `pass_cut_back` | bool (True/NaN) | Rueckpass von der Grundlinie in den Ruecken der Abwehr |
| `pass_shot_assist` | bool (True/NaN) | Pass fuehrte zu einem Schuss (Key Pass) |
| `pass_goal_assist` | bool (True/NaN) | Pass fuehrte zu einem Tor (Assist) |
| `pass_assisted_shot_id` | str (UUID) | ID des Schusses, den dieser Pass vorbereitet hat |
| `pass_aerial_won` | bool (True/NaN) | Kopfballpass nach gewonnenem Luftduell |
| `pass_deflected` | bool (True/NaN) | Pass abgefaelscht |
| `pass_inswinging` | bool (True/NaN) | Zum Tor gedrehte Hereingabe |
| `pass_outswinging` | bool (True/NaN) | Vom Tor weg gedrehte Hereingabe |
| `pass_straight` | bool (True/NaN) | Gerade Hereingabe (Spec v4.0.0, nicht in Probe-Matches aufgetreten) |
| `pass_miscommunication` | bool (True/NaN) | Fehlkommunikation zwischen Passgeber und Empfaenger (Spec v4.0.0, nicht in Probe-Matches) |
| `pass_no_touch` | bool (True/NaN) | Spieler laesst Ball absichtlich durch (Dummy) (Spec v4.0.0, nicht in Probe-Matches) |
| `shot_statsbomb_xg` | float | StatsBomb Expected-Goals-Wert des Schusses (0-1) |
| `shot_end_location` | list[float] [x, y] oder [x, y, z] | Endpunkt des Schusses, 3D mit z=Hoehe in Yards wenn on target |
| `shot_outcome` | str | Goal, Saved, Off T, Post, Blocked, Wayward, Saved Off Target, Saved to Post |
| `shot_type` | str | Open Play, Free Kick, Penalty, Corner, Kick Off |
| `shot_body_part` | str | Right Foot, Left Foot, Head, Other |
| `shot_technique` | str | Normal, Volley, Half Volley, Lob, Overhead Kick, Backheel, Diving Header |
| `shot_freeze_frame` | list[dict] | Positionen ALLER erfassten Spieler beim Schuss: [{location: [x,y], player: {id,name}, position: {id,name}, teammate: bool}]. In jedem Event-Spiel enthalten (nicht nur 360) |
| `shot_key_pass_id` | str (UUID) | ID des vorbereitenden Passes |
| `shot_first_time` | bool (True/NaN) | Direktabnahme |
| `shot_one_on_one` | bool (True/NaN) | Eins-gegen-eins mit dem Torwart |
| `shot_aerial_won` | bool (True/NaN) | Kopfball nach gewonnenem Luftduell |
| `shot_open_goal` | bool (True/NaN) | Schuss aufs leere Tor (Spec v4.0.0, nicht in Probe-Matches) |
| `shot_deflected` | bool (True/NaN) | Abgefaelschter Schuss (Spec v4.0.0, nicht in Probe-Matches) |
| `shot_follows_dribble` | bool (True/NaN) | Schuss direkt nach Dribbling (Spec v4.0.0, nicht in Probe-Matches) |
| `shot_redirect` | bool (True/NaN) | Umgelenkter Schuss (Spec v4.0.0, nicht in Probe-Matches) |
| `shot_saved_off_target` | bool (True/NaN) | Gehaltener Schuss, der das Tor verfehlt haette (Spec v4.0.0) |
| `shot_saved_to_post` | bool (True/NaN) | Gehaltener Schuss an den Pfosten (Spec v4.0.0) |
| `goalkeeper_type` | str | TW-Aktion: Shot Saved, Goal Conceded, Collected, Punch, Smother, Keeper Sweeper, Penalty Saved, Penalty Conceded, Shot Faced, Save u.a. |
| `goalkeeper_outcome` | str | Ergebnis: Success, Claim, Clear, Collected Twice, In Play Safe, In Play Danger, Saved Twice, Touched In, Touched Out, No Touch, Punched Out, Lost In Play, Success In Play u.a. |
| `goalkeeper_position` | str | TW-Positionierung: Set, Moving, Prone |
| `goalkeeper_technique` | str | Standing oder Diving |
| `goalkeeper_body_part` | str | Both Hands, Right Hand, Left Hand, Chest, Head, Right Foot, Left Foot |
| `goalkeeper_end_location` | list[float] | Endposition des Balls nach der TW-Aktion |
| `carry_end_location` | list[float] [x, y] | Endpunkt des Ballvortrags (Carry = Spieler bewegt Ball am Fuss) |
| `ball_receipt_outcome` | str | NaN = Annahme geglueckt, 'Incomplete' = Ball kam nicht an |
| `ball_recovery_offensive` | bool (True/NaN) | Balleroberung in offensiver Absicht |
| `ball_recovery_recovery_failure` | bool (True/NaN) | Versuchte Balleroberung misslungen |
| `block_deflection` | bool (True/NaN) | Block hat den Ball nur abgefaelscht |
| `block_offensive` | bool (True/NaN) | Block durch Angreifer (eigener Mitspieler blockt Schuss) |
| `block_save_block` | bool (True/NaN) | Block verhinderte ein Tor (Spec v4.0.0, nicht in Probe-Matches) |
| `clearance_body_part` | str | Koerperteil der Klaerung: Right Foot, Left Foot, Head, Other |
| `clearance_aerial_won` | bool (True/NaN) | Klaerung nach gewonnenem Luftduell |
| `clearance_head` | bool (True/NaN) | Klaerung per Kopf (redundant zu body_part) |
| `clearance_left_foot` | bool (True/NaN) | Klaerung linker Fuss |
| `clearance_right_foot` | bool (True/NaN) | Klaerung rechter Fuss |
| `clearance_other` | bool (True/NaN) | Klaerung mit anderem Koerperteil |
| `dribble_outcome` | str | Complete oder Incomplete |
| `dribble_nutmeg` | bool (True/NaN) | Tunnel |
| `dribble_overrun` | bool (True/NaN) | Ball beim Dribbling zu weit vorgelegt |
| `dribble_no_touch` | bool (True/NaN) | Gegner ohne Ballberuehrung ausgespielt (Koerpertaeuschung) (Spec v4.0.0) |
| `duel_type` | str | Aerial Lost (verlorenes Luftduell; gewonnene stehen als aerial_won am Folgeevent) oder Tackle |
| `duel_outcome` | str | Bei Tackle: Won, Lost In Play, Lost Out, Success, Success In Play, Success Out |
| `50_50` | dict | 50/50-Zweikampf um freien Ball, bleibt dict: {outcome: {name: Won \| Lost \| Success To Team \| Success To Opposition}}. Wird NICHT geflacht (Key-Mismatch 50_50 vs 50/50) |
| `foul_committed_type` | str | Foulart: Handball, Dangerous Play, Dive, Foul Out, Backpass Pick, 6 Seconds |
| `foul_committed_card` | str | Yellow Card, Second Yellow, Red Card |
| `foul_committed_advantage` | bool (True/NaN) | Vorteil wurde gespielt |
| `foul_committed_penalty` | bool (True/NaN) | Foul fuehrte zu Elfmeter |
| `foul_committed_offensive` | bool (True/NaN) | Offensivfoul |
| `foul_won_advantage` | bool (True/NaN) | Vorteil nach gewonnenem Foul |
| `foul_won_defensive` | bool (True/NaN) | Foul in Defensivaktion gewonnen |
| `foul_won_penalty` | bool (True/NaN) | Elfmeter herausgeholt |
| `interception_outcome` | str | Won, Lost In Play, Lost Out, Success, Success In Play, Success Out |
| `miscontrol_aerial_won` | bool (True/NaN) | Ballannahme-Fehler nach gewonnenem Luftduell |
| `injury_stoppage_in_chain` | bool (True/NaN) | Verletzungsunterbrechung waehrend laufender Ballbesitzphase |
| `bad_behaviour_card` | str | Karte ohne Spielsituation (Meckern etc.): Yellow Card, Second Yellow, Red Card |
| `substitution_outcome` | str | Grund: Tactical, Injury |
| `substitution_outcome_id` | float | ID des Grunds |
| `substitution_replacement` | str | Eingewechselter Spieler |
| `substitution_replacement_id` | float | Spieler-ID des Eingewechselten |
| `half_start_late_video_start` | bool (True/NaN) | Video begann nach Anpfiff (Spec v4.0.0, nicht in Probe-Matches) |
| `half_end_early_video_end` | bool (True/NaN) | Video endete vor Abpfiff (Spec v4.0.0) |
| `half_end_match_suspended` | bool (True/NaN) | Spiel wurde unterbrochen/abgebrochen (Spec v4.0.0) |
| `player_off_permanent` | bool (True/NaN) | Spieler verliess das Feld dauerhaft ohne Wechsel (Spec v4.0.0) |

#### `lineups`

Signatur: `sb.lineups(match_id: int, fmt='dataframe', creds=DEFAULT_CREDS) -> dict[team_name, pd.DataFrame]`

Kader beider Teams. Rueckgabe ist ein Dict mit Teamnamen als Keys und je einem DataFrame (alle eingesetzten und Bank-Spieler). Live-Probe match 3895292.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `player_id` | int | Spieler-ID (Join-Key zu events.player_id) |
| `player_name` | str | Voller Name |
| `player_nickname` | str\|null | Gebraeuchlicher Name/Spitzname |
| `jersey_number` | int | Rueckennummer |
| `country` | str | Nationalitaet (aus dict geflacht, 'Unknown' als Fallback) |
| `cards` | list[dict] | Karten des Spielers: [{card_type: Yellow/Second Yellow/Red Card, period: int, reason: str, time: 'MM:SS'}] |
| `positions` | list[dict] | Positions-Historie im Spiel: [{position, position_id, from: 'MM:SS', to: 'MM:SS'\|null, from_period, to_period, start_reason: z.B. 'Starting XI'/'Substitution - On (Tactical)', end_reason: z.B. 'Final Whistle'/'Substitution - Off (Injury)'}]. Leere Liste = nicht eingesetzt |
| `formations` | str | NUR mit API-Credentials: Formations-Historie des Teams (nicht in Open Data) |
| `events` | str | NUR mit API-Credentials: Lineup-bezogene Events (nicht in Open Data) |

#### `frames`

Signatur: `sb.frames(match_id: int, fmt='dataframe', creds=DEFAULT_CREDS) -> pd.DataFrame`

StatsBomb-360-Freeze-Frames: fuer ~85-90% der Events eines 360-Spiels die Positionen aller im Kamerabild sichtbaren Spieler zum Event-Zeitpunkt. Eine Zeile pro Spieler pro Frame (DataFrame ist explodiert). Nur fuer Spiele mit match_available_360. Live-Probe match 3895292: 3195 Frames (roh), Struktur verifiziert.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert). Detail: Rohstruktur live via statsbombpy.public verifiziert. Der pandas-Pfad konnte wegen paralleler venv-Aenderung eines anderen Prozesses nicht erneut laufen, die DataFrame-Spalten ergeben sich deterministisch aus sb.frames (Code gelesen).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `id` | str (UUID) | Event-ID (umbenannt aus event_uuid), Join-Key zu events.id |
| `match_id` | int | Spiel-ID |
| `visible_area` | list[float] | Polygon des Kamera-Sichtbereichs als flache Koordinatenliste [x1, y1, x2, y2, ...] auf dem 120x80-Pitch |
| `teammate` | bool | Spieler gehoert zum Team des Event-Ausfuehrers |
| `actor` | bool | Spieler ist der Event-Ausfuehrer selbst |
| `keeper` | bool | Spieler ist Torwart |
| `location` | list[float] [x, y] | Position des Spielers, gleiche Orientierung wie das Event (Angriff nach x=120). Keine Spieler-Identitaet enthalten (anonyme Punkte, ausser actor) |
| `distance_from_edge_of_visible_area` | float | NUR mit API-Credentials: Abstand des Spielers zum Rand des sichtbaren Bereichs (nicht in Open Data) |

#### `competition_events`

Signatur: `sb.competition_events(country: str, division: str, season: str, gender='male', split=False, filters={}, fmt='dataframe', creds=DEFAULT_CREDS, include_360_metrics=False) -> pd.DataFrame | dict`

Bulk-Loader: Events ALLER Spiele einer Saison, parallel via multiprocessing.Pool (MAX_CONCURRENCY = max(CPU-2, 4), Override mit Env SB_CORES). Identifikation ueber Namen statt IDs, z.B. country='Germany', division='1. Bundesliga', season='2023/2024'. Spalten identisch zu events(). Achtung: viele parallele GitHub-Requests, unter Windows/Jupyter __main__-Guard noetig.

Probe: nicht getestet. Detail: Bewusst nicht ausgefuehrt: wuerde 34+ parallele Requests gegen GitHub raw feuern. Logik ist duenner Wrapper um events() (Code gelesen).

Keine Spaltentabelle: liefert keinen DataFrame mit Datenspalten (siehe Beschreibung).

#### `competition_frames`

Signatur: `sb.competition_frames(country: str, division: str, season: str, gender='male', fmt='dataframe', creds=DEFAULT_CREDS) -> pd.DataFrame | dict`

Bulk-Loader fuer 360-Frames einer ganzen Saison, analog competition_events. Spalten wie frames(), aber event_uuid statt id (keine Umbenennung im Bulk-Pfad).

Probe: nicht getestet. Detail: Bewusst nicht ausgefuehrt (Request-Volumen). Duenner Wrapper um frames() (Code gelesen).

Keine Spaltentabelle: liefert keinen DataFrame mit Datenspalten (siehe Beschreibung).

#### `player_match_stats`

Signatur: `sb.player_match_stats(match_id: int, fmt='dataframe', creds=DEFAULT_CREDS) -> pd.DataFrame | dict`

Aggregierte Spielerstatistiken pro Spiel. NUR mit API-Credentials (API v7), fuer Open Data nicht verfuegbar.

Probe: fehler. Detail: Wirft ohne Credentials definierte Exception: 'There is currently no open data for aggregated stats, please provide credentials'

Keine Spaltentabelle: liefert keinen DataFrame mit Datenspalten (siehe Beschreibung).

#### `player_season_stats`

Signatur: `sb.player_season_stats(competition_id: int, season_id: int, fmt='dataframe', creds=DEFAULT_CREDS) -> pd.DataFrame | dict`

Aggregierte Spielerstatistiken pro Saison. NUR mit API-Credentials (API v6).

Probe: fehler. Detail: Wirft ohne Credentials Exception (kein Open-Data-Angebot)

Keine Spaltentabelle: liefert keinen DataFrame mit Datenspalten (siehe Beschreibung).

#### `team_match_stats`

Signatur: `sb.team_match_stats(match_id: int, fmt='dataframe', creds=DEFAULT_CREDS) -> pd.DataFrame | dict`

Aggregierte Teamstatistiken pro Spiel. NUR mit API-Credentials (API v3).

Probe: fehler. Detail: Wirft ohne Credentials Exception (kein Open-Data-Angebot)

Keine Spaltentabelle: liefert keinen DataFrame mit Datenspalten (siehe Beschreibung).

#### `team_season_stats`

Signatur: `sb.team_season_stats(competition_id: int, season_id: int, fmt='dataframe', creds=DEFAULT_CREDS) -> pd.DataFrame | dict`

Aggregierte Teamstatistiken pro Saison. NUR mit API-Credentials (API v3).

Probe: fehler. Detail: Wirft ohne Credentials Exception (kein Open-Data-Angebot)

Keine Spaltentabelle: liefert keinen DataFrame mit Datenspalten (siehe Beschreibung).

### Bekannte Bugs und Fallstricke

- **Problem:** filters-Parameter von events()/competition_events() ist fehlerhaft implementiert: helpers.is_relevant vergleicht JEDEN Filterwert gegen event.type.name und ignoriert den Filter-Key (all(event.get('type', {}).get('name') == v for k, v in filters.items())). Nur filters={'type': 'Shot'} funktioniert wie erwartet, jeder andere Key (z.B. {'player': ...}) filtert alles weg.
  - **Fix:** filters nur mit {'type': '<EventTypName>'} nutzen oder komplettes DataFrame laden und mit pandas filtern (df[df.type == 'Shot']).
  - Issue: https://github.com/statsbomb/statsbombpy (helpers.py Zeile 80-81, Code-verifiziert)
- **Problem:** competition_events()/competition_frames() nutzen multiprocessing.Pool: unter Windows und in Jupyter-Notebooks ohne if __name__ == '__main__'-Guard Haenger oder Spawn-Fehler. Zusaetzlich bis zu MAX_CONCURRENCY parallele GitHub-Requests, Gefahr von HTTP 429.
  - **Fix:** Env SB_CORES=2 setzen oder selbst sequentiell ueber sb.matches() iterieren und pro Match sb.events() aufrufen. Fuer Voll-Downloads besser das Repo klonen (git clone https://github.com/statsbomb/open-data) und JSONs lokal lesen.
- **Problem:** NoAuthWarning bei jedem Aufruf ohne Credentials ('credentials were not supplied. open data access only'). Kein Fehler, aber stoert in Logs/Notebooks.
  - **Fix:** import warnings; from statsbombpy.api_client import NoAuthWarning; warnings.simplefilter('ignore', NoAuthWarning)
- **Problem:** statsbombpy installiert beim Import global requests_cache (install_cache, SQLite in tempdir, TTL 600s). Das patcht requests prozessweit und kann anderes HTTP-Verhalten im selben Prozess veraendern (z.B. gecachte Antworten anderer Libraries).
  - **Fix:** Bewusst sein, dass alle requests-Calls im Prozess 10 min gecacht werden. Bei Konflikten requests_cache.uninstall_cache() nach dem statsbombpy-Import.
- **Problem:** Uneinheitliche/fehleranfaellige Split-Keys bei events(split=True): 'carrys' (nicht 'carries'), 'ball_recoverys', '50/50s' (enthaelt Slash), 'dispossesseds'. Event-Typ 'Ball Receipt*' enthaelt einen Asterisk im Namen.
  - **Fix:** Keys exakt aus statsbombpy.helpers.PLURALS uebernehmen, nicht selbst pluralisieren.
- **Problem:** Spaltenmenge von events() ist datenabhaengig: Union der im konkreten Spiel vorkommenden Felder. Seltene Spalten (z.B. bad_behaviour_card, pass_goal_assist in torlosen Spielen) fehlen je nach Spiel. Beim Konkatentieren mehrerer Spiele entstehen NaN-Spalten unterschiedlicher Breite.
  - **Fix:** Nach dem Laden auf ein festes Spaltenschema reindexen (df.reindex(columns=SCHEMA)) statt Spaltenexistenz vorauszusetzen.
- **Problem:** pass_outcome/ball_receipt_outcome sind NaN bei ERFOLG (nur Misserfolge werden kodiert). Klassische Falle: dropna() wirft alle angekommenen Paesse weg.
  - **Fix:** Erfolgreiche Paesse als df[df.pass_outcome.isna()] selektieren.

### Hinweise

- Live-Zaehlung 2026-07-10: 80 Wettbewerb/Saison-Kombinationen in 24 Wettbewerben. Vollstaendige Rohliste unter /tmp/werkzeug-1000/-mnt-c-dev-wbs-final-project/c8d9e63e-c738-4133-8b05-e8678aa90f18/scratchpad/sb_probe/competitions.json
- 12 Saisons haben 360-Daten: Bundesliga 23/24, AFCON 2023, WM 2022, La Liga 20/21, Ligue 1 21/22 und 22/23, MLS 2023, Euro 2020, Euro 2024, Women's Euro 2022, Women's Euro 2025, Frauen-WM 2023.
- Abdeckungs-Falle fuer SquadVector: beide Bundesliga-Saisons enthalten NUR Bayer-Leverkusen-Spiele (je 34). Fuer eine komplette deutsche Liga-Saison gibt es KEINE Open Data. Komplette Herrenliga-Saisons: PL 15/16 (380), La Liga 15/16 (380), Serie A 15/16 (380), Ligue 1 15/16 (377), PL only-Arsenal 03/04 ausgenommen. Champions League = nur Finals.
- Event-Datenmenge: ~3300-3900 Events pro Spiel, JSON ~5-8 MB pro Spiel unkomprimiert. Ganzes Open-Data-Repo ~5 GB. Fuer Bulk-Arbeit Repo klonen statt HTTP.
- shot_freeze_frame (Spielerpositionen bei JEDEM Schuss) ist in allen Event-Daten enthalten, unabhaengig von 360. Die 360-frames() decken zusaetzlich ~85-90% aller Events ab, aber ohne Spieleridentitaet (nur teammate/actor/keeper-Flags).
- IDs sind stabil und joinbar: player_id, team_id, match_id, competition_id/season_id ueber alle Reader hinweg. events.id <-> frames.id verknuepft Events mit 360-Frames.
- xG-Werte (shot_statsbomb_xg) stammen aus dem StatsBomb-Modell inkl. Freeze-Frame-Features, nicht vergleichbar mit Understat/FBref-xG.
- Eigenttore erscheinen als Paar: 'Own Goal For' (begünstigtes Team) und 'Own Goal Against' (verursachendes Team), ohne eigene Attribut-Spalten.
- Elfmeterschiessen ist period=5, xG dort als Penalty-xG (~0.78).
- Positionsliste (25 Positionen) und alle kategorialen ID/Name-Paare sind in der offiziellen Spec dokumentiert (Open Data Events Spec v4.0.0 PDF im Repo /doc).
- statsbombpy-Alternativen fuers Parsen: mplsoccer.Sbopen und kloppy lesen dieselben Open-Data-JSONs mit anderem Flattening.
- Spaltenlisten Verifikationsgrad: competitions/matches/events/lineups live geprobt (Bundesliga 23/24 Match 3895292 + WM-Finale 2022 Match 3869685 roh). Als '(Spec v4.0.0...)' markierte Event-Spalten sind aus der offiziellen Doku ergaenzt, da situationsabhaengig selten. frames-Spalten: Rohdaten live, DataFrame-Form aus Code abgeleitet.
- Waehrend der Probes wurde die Projekt-venv parallel von einem anderen Prozess veraendert (numpy/pandas zeitweise nicht importierbar). Die pandas-freien Probes liefen ueber statsbombpy.public weiter. Bei Reproduktion venv-Stabilitaet pruefen.

### Quellen

- https://github.com/statsbomb/open-data
- https://github.com/statsbomb/statsbombpy
- https://raw.githubusercontent.com/statsbomb/open-data/master/data/competitions.json
- https://github.com/statsbomb/open-data/tree/master/doc
- https://statsbomb.com/what-we-do/hub/free-data/
- lokal: /mnt/c/dev/wbs_final_project/.venv/lib/python3.11/site-packages/statsbombpy/ (sb.py, public.py, api_client.py, helpers.py, config.py, entities.py)
- Probe-Artefakte: /tmp/werkzeug-1000/-mnt-c-dev-wbs-final-project/c8d9e63e-c738-4133-8b05-e8678aa90f18/scratchpad/sb_probe/

## 10. transfermarkt-datasets (dcaribou) + transfermarkt-api (felipeall)

Verifikationsgrad: **live**

### Status und Zugriff

**Status**

Daten live verifiziert (Kaggle-Download Version 671 via kagglehub anonym, 12 CSVs, Header und Zeilenzahlen direkt gelesen). Datenstand 2026-06-28. Pipeline-Status live geprueft am 2026-07-10: acquire-transfermarkt-scraper schlaegt seit 2026-06-30 fehl (Jobs acquire-clubs und acquire-game-lineups), acquire-national-teams schlaegt seit 2026-06-26 fehl, acquire-transfermarkt-api wird uebersprungen. Letzter erfolgreicher build+sync-kaggle+sync-dataworld: 2026-06-28T16:23Z. Daten sind daher aktuell 12 Tage alt und veralten weiter, bis der Maintainer die Scraper fixt. transfermarkt-api.fly.dev als Live-Alternative funktioniert (Probe ok).

**Zugriff**

- **kaggle:** kagglehub.dataset_download('davidcariboo/player-scores'): anonym ohne API-Key moeglich (live verifiziert), ~218 MB Archiv, ~756 MB entpackt, Version 671 am 2026-07-10
- **r2_direkt:** https://pub-e682421888d945d684bcae8890b0ec20.r2.dev/data/transfermarkt-datasets.duckdb (eine DuckDB-Datei mit allen 12 Tabellen, ~209 MB, HTTP 200 verifiziert) oder .../data/<tabelle>.csv.gz einzeln (auch remote via DuckDB httpfs lesbar), .../data/transfermarkt-datasets.zip als Komplett-Zip. Last-Modified 2026-06-28
- **dataworld:** https://data.world/dcereijo/player-scores (Account noetig)
- **github_repo:** https://github.com/dcaribou/transfermarkt-datasets (Pipeline-Code, dbt-Modelle, Schemas; Rohdaten via DVC auf S3)
- **lokal_bereits_vorhanden:** /home/robinreiche/.cache/kagglehub/datasets/davidcariboo/player-scores/versions/671/ (12 CSVs, entpackt)

**Auth**

Keine. Kaggle-Download via kagglehub funktioniert anonym (verifiziert), R2-Direktlinks komplett offen. Nur data.world braucht einen Account. transfermarkt-api.fly.dev ohne Auth.

**Lizenz**

CC0: Public Domain (live aus Kaggle-Metadaten-API bestaetigt: licenseNameNullable='CC0: Public Domain'). Achtung: CC0 gilt fuer das Dataset, die zugrundeliegenden Transfermarkt-ToS bleiben ein Graubereich, fuer akademisch/nicht-kommerziell unkritisch.

### Rate Limits

Keine fuer die Datasets (statische Dateien auf Kaggle/R2). transfermarkt-api.fly.dev: Rate Limiting aktiviert (slowapi, Default 2 Requests pro 3 Sekunden, Instanz ist offiziell nur zum Testen gedacht), beim Self-Hosting per RATE_LIMITING_ENABLE=false abschaltbar.

### Ligen-Abdeckung

Out of the box:

- Domestic Leagues (1. Ligen): GB1 Premier League, ES1 LaLiga, L1 Bundesliga, IT1 Serie A, FR1 Ligue 1, NL1 Eredivisie, PO1 Liga Portugal, BE1 Jupiler Pro League (+Play-offs EJPL/POBE/BPO4), TR1 Super Lig, GR1 Super League 1, SC1 Scottish Premiership, RU1 Premier Liga, UKR1 Premier Liga (UA), DK1 Superliga, A1 Bundesliga (AT), C1 Super League (CH), PL1 Ekstraklasa, SE1 Allsvenskan, NO1 Eliteserien, TS1 Chance Liga (CZ), KR1 SuperSport HNL (HR), SER1 Super Liga (RS), RO1 Superliga, BRA1 Serie A (BR), ARG1 Torneo Apertura, MLS1 MLS, MEX1 Liga MX, SA1 Saudi Pro League, JAP1 J1 League, RSK1 K League 1, AUS1 A-League
- Domestic Cups: DFB, CDR, FAC, CIT, NLP, RUP, UKRP, SFA, GRP, DKP
- Super Cups: DFL, SUC, GBCS, SCI, NLSC, POSU, FRCH, BESC, RUSS
- Europapokal: CL, CLQ, EL, ELQ, UCOL, ECLQ, USC
- Nationalteam-Turniere: FIWC World Cup (inkl. WM 2026 live!), EURO, COPA, AFCN AFC/Africa Cup, AFAC Asian Cup
- Live gezaehlt: 65 competitions in competitions.csv. In config.yml zusaetzlich allowlisted, aber noch nicht (vollstaendig) in den Daten: COL1 Kolumbien, CGB EFL Cup, POCP Allianz Cup, UKRS Ukrainian Super Cup, KLUB FIFA Club World Cup

**Erweiterbarkeit**

Nicht durch den Nutzer der fertigen Daten. Der Umfang ist durch config.yml im Repo fixiert (Allowlist competition_ids + seasons 2012-2025). Erweiterung nur per Fork des Repos, config.yml editieren und die komplette Acquire+dbt-Pipeline selbst laufen lassen (Scraper: dcaribou/transfermarkt-scraper, scrapy-basiert). Wettbewerbe ausserhalb der Transfermarkt-Konfoederations-Hierarchie (z.B. Play-offs) muessen in data/supplemental_competitions.json ergaenzt werden. Deutsche 2. Liga oder 3. Liga sind NICHT enthalten.

### Saisontiefe

Scrape-Konfiguration: Saisons 2012-2025 (config.yml). Live gemessen: games 2005-2025 (vor 2012 nur Restbestaende: 2005: 64 Spiele; ab 2012 flaechig, 2024: 10036, 2025: 9583), games-Datumsbereich 2006-06-09 bis 2026-06-28. appearances ab 2012-07-03 bis 2026-06-28. player_valuations reichen zurueck bis 2000-01-20 (Marktwert-Historie unabhaengig vom Spiel-Scraping). transfers ab 1993-07-01, transfer_date bis 2030-06-30 (bereits vereinbarte Zukunfts-Transfers enthalten!). WM-2026-Daten (FIWC) sind live enthalten.

### Reader, Tabellen und Endpoints

#### `players`

Signatur: `players.csv (Kaggle) / players.csv.gz (R2) / Tabelle players (DuckDB)`

Ein Datensatz pro Spieler. Alle Spieler, die aktuell oder frueher bei einem Club in clubs sind. PK: player_id. 48.380 Zeilen (live).

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `player_id` | integer | Transfermarkt-Spieler-ID, Primaerschluessel, Join-Key zu appearances/valuations/transfers/game_events/game_lineups |
| `first_name` | string | Vorname |
| `last_name` | string | Nachname |
| `name` | string | Vollstaendiger Anzeigename |
| `last_season` | integer | Letzte Saison (Startjahr), in der der Spieler in den Daten auftaucht |
| `current_club_id` | integer | FK auf clubs.club_id, aktueller Verein |
| `player_code` | string | URL-Slug des Spielers (z.B. lionel-messi) |
| `country_of_birth` | string | Geburtsland |
| `city_of_birth` | string | Geburtsstadt |
| `country_of_citizenship` | string | Staatsangehoerigkeit (erste) |
| `date_of_birth` | date | Geburtsdatum |
| `sub_position` | string | Feinposition (z.B. Centre-Forward, Right Winger, Centre-Back) |
| `position` | string | Hauptposition: Goalkeeper, Defender, Midfield, Attack, Missing |
| `foot` | string | Starker Fuss: left, right, both |
| `height_in_cm` | integer | Koerpergroesse in cm |
| `contract_expiration_date` | date | Vertragsende (65,6% gefuellt, live gemessen) |
| `agent_name` | string | Spielerberater/Agentur (53,5% gefuellt) |
| `image_url` | string(uri) | Portrait-Bild-URL |
| `international_caps` | integer | Anzahl Laenderspiele (NEU seit 2026, 37,9% gefuellt) |
| `international_goals` | integer | Laenderspiel-Tore (NEU seit 2026, 37,9% gefuellt) |
| `current_national_team_id` | integer | FK auf national_teams.national_team_id (NEU seit 2026, 11,6% gefuellt = nur aktuelle Kadermitglieder) |
| `url` | string(uri) | Transfermarkt-Profil-URL |
| `current_club_domestic_competition_id` | string | Liga-ID des aktuellen Vereins (FK competitions), praktisch fuer Liga-Filter |
| `current_club_name` | string | Name des aktuellen Vereins (denormalisiert) |
| `market_value_in_eur` | number | Aktueller Marktwert in EUR (85,8% gefuellt) |
| `highest_market_value_in_eur` | number | Historisch hoechster Marktwert in EUR |

#### `player_valuations`

Signatur: `player_valuations.csv / Tabelle player_valuations`

Marktwert-Historie: eine Zeile pro Marktwert-Aenderung pro Spieler. PK: (player_id, date). 656.301 Zeilen, Zeitraum 2000-01-20 bis 2026-06-12 (live).

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `player_id` | integer | FK players.player_id |
| `date` | date | Datum der Marktwert-Feststellung |
| `market_value_in_eur` | number | Marktwert in EUR zu diesem Datum |
| `current_club_name` | string | Vereinsname zum Bewertungszeitpunkt (denormalisiert) |
| `current_club_id` | integer | FK clubs.club_id, Verein zum Bewertungszeitpunkt |
| `player_club_domestic_competition_id` | string | Liga-ID des Vereins (FK competitions) |

#### `transfers`

Signatur: `transfers.csv / Tabelle transfers`

Ein Datensatz pro Transfer (inkl. Leihen und vereinbarter Zukunfts-Transfers). PK: (player_id, transfer_date). 175.043 Zeilen, 1993-07-01 bis 2030-06-30 (live).

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `player_id` | integer | FK players.player_id |
| `transfer_date` | date | Transferdatum (Zukunftsdaten bis 2030 = angekuendigte Transfers) |
| `transfer_season` | string | Transfersaison im Format 23/24 |
| `from_club_id` | integer | Abgebender Verein (FK clubs, kann Club ausserhalb des Datasets sein) |
| `to_club_id` | integer | Aufnehmender Verein (FK clubs) |
| `from_club_name` | string | Name abgebender Verein |
| `to_club_name` | string | Name aufnehmender Verein |
| `transfer_fee` | number | Abloese in EUR. NULL = unbekannt, 0 = abloesefrei |
| `market_value_in_eur` | number | Marktwert des Spielers zum Transferzeitpunkt in EUR |
| `player_name` | string | Spielername (denormalisiert, vereinzelt NULL, Issue #314) |

#### `appearances`

Signatur: `appearances.csv / Tabelle appearances`

Ein Datensatz pro Spieler pro absolviertem Spiel. PK: appearance_id (Kombination game_id_player_id). 1.889.406 Zeilen, 2012-07-03 bis 2026-06-28 (live).

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `appearance_id` | integer/string | Surrogat-PK aus game_id und player_id |
| `game_id` | integer | FK games.game_id |
| `player_id` | integer | FK players.player_id |
| `player_club_id` | integer | Verein des Spielers ZUM ZEITPUNKT des Spiels |
| `player_current_club_id` | integer | AKTUELLER Verein des Spielers (denormalisiert, Vorsicht bei historischen Analysen) |
| `date` | date | Spieldatum |
| `player_name` | string | Spielername (denormalisiert) |
| `competition_id` | string | FK competitions.competition_id |
| `yellow_cards` | integer | Gelbe Karten in diesem Spiel (0/1/2) |
| `red_cards` | integer | Rote Karten in diesem Spiel (0/1) |
| `goals` | integer | Tore in diesem Spiel |
| `assists` | integer | Vorlagen in diesem Spiel |
| `minutes_played` | integer | Gespielte Minuten |

#### `games`

Signatur: `games.csv / Tabelle games`

Ein Datensatz pro Spiel. PK: game_id. 88.943 Zeilen, Saisons 2005-2025, flaechig ab 2012 (live).

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `game_id` | integer | Transfermarkt-Spiel-ID, PK |
| `competition_id` | string | FK competitions.competition_id |
| `season` | integer | Saison als Startjahr (2025 = Saison 2025/26) |
| `round` | string | Spieltag/Runde (z.B. '1. Matchday', 'Final') |
| `date` | date | Spieldatum |
| `home_club_id` | integer | FK clubs, Heimverein (bei Nationalteam-Spielen die Nationalteam-ID) |
| `away_club_id` | integer | FK clubs, Auswaertsverein |
| `home_club_goals` | integer | Tore Heimteam (inkl. Verlaengerung/Elfmeterschiessen nicht getrennt, Issue #362) |
| `away_club_goals` | integer | Tore Auswaertsteam |
| `home_club_position` | integer | Tabellenplatz Heimteam (nur Ligaspiele) |
| `away_club_position` | integer | Tabellenplatz Auswaertsteam |
| `home_club_manager_name` | string | Trainer Heimteam |
| `away_club_manager_name` | string | Trainer Auswaertsteam |
| `stadium` | string | Stadionname |
| `attendance` | integer | Zuschauerzahl |
| `referee` | string | Schiedsrichter |
| `url` | string(uri) | Transfermarkt-Spielbericht-URL |
| `home_club_formation` | string | Formation Heimteam (z.B. 4-2-3-1) |
| `away_club_formation` | string | Formation Auswaertsteam |
| `home_club_name` | string | Name Heimteam (denormalisiert) |
| `away_club_name` | string | Name Auswaertsteam |
| `aggregate` | string | Gesamtergebnis (z.B. '1:2', bei K.o.-Spielen Hin+Rueck) |
| `competition_type` | string | Wettbewerbstyp: domestic_league, domestic_cup, international_cup, national_team_competition, other |

#### `clubs`

Signatur: `clubs.csv / Tabelle clubs`

Ein Datensatz pro Verein, jeweils an eine domestic_competition gebunden. PK: club_id. 796 Zeilen (live).

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `club_id` | integer | Transfermarkt-Vereins-ID, PK |
| `club_code` | string | URL-Slug des Vereins (z.B. fc-bayern-munchen) |
| `name` | string | Vereinsname |
| `domestic_competition_id` | string | FK competitions, heimische Liga |
| `total_market_value` | number | Aggregierter Kader-Marktwert. ACHTUNG: seit laengerem leer/NULL (Issue #317), stattdessen ueber players.market_value_in_eur aggregieren |
| `squad_size` | integer | Kadergroesse |
| `average_age` | number | Durchschnittsalter des Kaders |
| `foreigners_number` | integer | Anzahl Legionaere |
| `foreigners_percentage` | number | Legionaersanteil in Prozent |
| `national_team_players` | integer | Anzahl aktueller Nationalspieler im Kader |
| `stadium_name` | string | Stadionname |
| `stadium_seats` | integer | Stadionkapazitaet |
| `net_transfer_record` | string | Netto-Transferbilanz als String (z.B. '€-46.05m', muss geparst werden, bn-Notation buggt, Issue #354) |
| `coach_name` | string | Cheftrainer (oft leer) |
| `last_season` | integer | Letzte Saison, in der der Verein in den Daten vorkommt |
| `filename` | string | Name der Roh-Quelldatei (Provenance) |
| `url` | string(uri) | Transfermarkt-Vereins-URL |

#### `competitions`

Signatur: `competitions.csv / Tabelle competitions`

Ein Datensatz pro Wettbewerb (Ligen, Pokale, Europapokal, Nationalteam-Turniere). PK: competition_id. 65 Zeilen (live, vollstaendige Liste unter ligen.out_of_the_box).

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `competition_id` | string | Transfermarkt-Wettbewerbs-Code (GB1, L1, ES1, CL, FIWC, ...), PK |
| `competition_code` | string | URL-Slug (z.B. premier-league) |
| `name` | string | Wettbewerbsname als Slug (bei Nationalteam-Turnieren ebenfalls Slug statt Klarname, Issue #355) |
| `sub_type` | string | Feintyp: first_tier, domestic_cup, domestic_super_cup, play_off, uefa_champions_league, world_cup, ... |
| `type` | string | Haupttyp: domestic_league, domestic_cup, international_cup, national_team_competition, other |
| `country_id` | integer | FK countries, -1 bei internationalen Wettbewerben |
| `country_name` | string | Landesname, leer bei internationalen Wettbewerben |
| `domestic_league_code` | string | Zugehoerige Liga desselben Landes (z.B. GB1 fuer FAC) |
| `confederation` | string | Konfoederation als deutscher URL-Slug ('europa' statt UEFA, Issue #357) |
| `total_clubs` | integer | Anzahl teilnehmender Vereine |
| `url` | string(uri) | Transfermarkt-Wettbewerbs-URL |

#### `club_games`

Signatur: `club_games.csv / Tabelle club_games`

Spiele aus Vereinssicht: pro Spiel in games zwei Zeilen (Heim + Auswaerts). PK: (club_id, game_id). 177.886 Zeilen = 2x games (live).

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `game_id` | integer | FK games.game_id |
| `club_id` | integer | FK clubs, der betrachtete Verein |
| `own_goals` | integer | Eigene Tore in diesem Spiel (nicht Eigentore!) |
| `own_position` | integer | Eigener Tabellenplatz (nur Liga) |
| `own_manager_name` | string | Eigener Trainer |
| `opponent_id` | integer | FK clubs, Gegner |
| `opponent_goals` | integer | Gegnerische Tore |
| `opponent_position` | integer | Tabellenplatz des Gegners |
| `opponent_manager_name` | string | Trainer des Gegners |
| `hosting` | string | 'Home' oder 'Away' |
| `is_win` | integer | 1 = Sieg, 0 = kein Sieg (Remis oder Niederlage) |

#### `game_events`

Signatur: `game_events.csv / Tabelle game_events`

Ein Datensatz pro Spiel-Ereignis aus dem Transfermarkt-Spielbericht: Tore, Karten, Auswechslungen (+ Shootout). 1.274.242 Zeilen (live).

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `game_event_id` | string | Surrogat-PK (Hash) |
| `date` | date | Spieldatum |
| `game_id` | integer | FK games.game_id |
| `minute` | integer | Spielminute des Ereignisses |
| `type` | string | Ereignistyp: Goals, Cards, Substitutions (Shootout-Tore werden nicht von regulaeren Toren unterschieden, Issue #362) |
| `club_id` | integer | FK clubs, Verein des ausfuehrenden Spielers |
| `club_name` | string | Vereinsname (denormalisiert) |
| `player_id` | integer | FK players, ausfuehrender Spieler (Torschuetze / Verwarnter / Ausgewechselter) |
| `description` | string | Freitext-Detail (z.B. 'Header, 1:0', Kartengrund) |
| `player_in_id` | integer/string | Bei Substitutions: ID des eingewechselten Spielers, sonst NULL |
| `player_assist_id` | integer/string | Bei Goals: ID des Vorlagengebers, sonst NULL |

#### `game_lineups`

Signatur: `game_lineups.csv / Tabelle game_lineups`

Ein Datensatz pro Spieler pro Spiel-Aufstellung (Startelf + Bank). 3.153.622 Zeilen, groesste Tabelle, 350 MB CSV (live).

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `game_lineups_id` | string | Surrogat-PK (Hash) |
| `date` | date | Spieldatum |
| `game_id` | integer | FK games.game_id |
| `player_id` | integer | FK players.player_id |
| `club_id` | integer | FK clubs.club_id |
| `player_name` | string | Spielername (denormalisiert) |
| `type` | string | 'starting_lineup' oder 'substitutes' |
| `position` | string | Position in dieser Aufstellung (keine Seiten-Logik links/rechts, Issue #371) |
| `number` | string | Rueckennummer |
| `team_captain` | integer/string | 1 = Kapitaen, 0 = nicht |

#### `countries`

Signatur: `countries.csv / Tabelle countries`

Ein Datensatz pro Land mit Aggregatstatistiken. NEU seit 2026 (national-teams-Pipeline). PK: country_id. 124 Zeilen (live).

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `country_id` | integer | Transfermarkt-Land-ID, PK, Join zu competitions.country_id und national_teams.country_id |
| `country_name` | string | Landesname |
| `country_code` | string | Transfermarkt-Landescode (z.B. ARM1, kein ISO-Code!) |
| `confederation` | string | Konfoederation als deutscher URL-Slug: europa, asien, amerika, afrika (Issue #357, kein UEFA/AFC/...) |
| `total_clubs` | integer | Anzahl Vereine des Landes auf Transfermarkt |
| `total_players` | integer | Anzahl Spieler des Landes |
| `average_age` | number | Durchschnittsalter (Spalte fehlt im Repo-Asset-Schema, ist aber live im CSV) |
| `url` | string(uri) | Transfermarkt-URL der Landesuebersicht |

#### `national_teams`

Signatur: `national_teams.csv / Tabelle national_teams`

Ein Datensatz pro Nationalteam mit Kader-Details und FIFA-Ranking. NEU seit 2026. PK: national_team_id. 124 Zeilen (live). Live-CSV hat mehr Spalten als das Repo-Asset-Schema.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `national_team_id` | integer | Transfermarkt-Team-ID (verein-Namespace), PK, Ziel von players.current_national_team_id |
| `name` | string | Teamname (als Slug, z.B. san-marino) |
| `team_code` | string | URL-Slug des Teams |
| `country_id` | integer | FK countries.country_id |
| `country_name` | string | Landesname |
| `country_code` | string | Transfermarkt-Landescode (z.B. SMR1) |
| `confederation` | string | Konfoederation hier als Klarname (UEFA, ...), NULL bei Laos (Issue #360) |
| `team_image_url` | string(uri) | Wappen-Bild-URL |
| `squad_size` | integer | Kadergroesse |
| `average_age` | number | Durchschnittsalter des Kaders |
| `foreigners_number` | integer | Anzahl im Ausland spielender Kadermitglieder (Legionaere) |
| `foreigners_percentage` | number | Legionaersanteil in Prozent |
| `total_market_value` | number | Aggregierter Kader-Marktwert in EUR |
| `coach_name` | string | Nationaltrainer. BUG: live 0/124 gefuellt, immer NULL (Issue #358) |
| `fifa_ranking` | integer | Aktuelle FIFA-Weltranglisten-Position |
| `last_season` | integer | Letzte Saison mit Daten |
| `url` | string(uri) | Transfermarkt-Team-URL |

#### `transfermarkt-api: GET /competitions/search/{competition_name}`

Signatur: `GET https://transfermarkt-api.fly.dev/competitions/search/{competition_name}?page_number=1`

Live-Alternative (felipeall/transfermarkt-api, FastAPI-Scraper): Wettbewerbssuche. Kein API-Key.

Probe: nicht getestet. Detail: Service als Ganzes live verifiziert (Player-Profile-Probe ok), dieser Endpoint nur aus OpenAPI-Spec (live abgerufen).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `updatedAt` | string(datetime) | Scrape-Zeitstempel (Cache-Indikator) |
| `query` | string | Suchbegriff |
| `pageNumber` | integer | Aktuelle Seite |
| `lastPageNumber` | integer | Letzte Seite |
| `results[].id` | string | Wettbewerbs-ID (z.B. GB1) |
| `results[].name` | string | Wettbewerbsname |
| `results[].country` | string | Land |
| `results[].clubs` | integer | Anzahl Vereine |
| `results[].players` | integer | Anzahl Spieler |
| `results[].totalMarketValue` | integer\|null | Gesamt-Marktwert EUR |
| `results[].meanMarketValue` | integer\|null | Durchschnitts-Marktwert EUR |
| `results[].continent` | string\|null | Kontinent |

#### `transfermarkt-api: GET /competitions/{competition_id}/clubs`

Signatur: `GET /competitions/{competition_id}/clubs?season_id=2025`

Vereine eines Wettbewerbs pro Saison. Jede Transfermarkt-Liga abfragbar (auch 2. Bundesliga L2, 3. Liga L3 usw., nicht auf das Dataset-Allowlist beschraenkt).

Probe: nicht getestet. Detail: Aus live abgerufener OpenAPI-Spec.

| Spalte | Typ | Bedeutung |
|---|---|---|
| `updatedAt` | string(datetime) | Scrape-Zeitstempel |
| `id` | string | Wettbewerbs-ID |
| `name` | string | Wettbewerbsname |
| `seasonId` | string | Abgefragte Saison |
| `clubs[].id` | string | Vereins-ID |
| `clubs[].name` | string | Vereinsname |

#### `transfermarkt-api: GET /clubs/search/{club_name}`

Signatur: `GET /clubs/search/{club_name}?page_number=1`

Vereinssuche.

Probe: nicht getestet. Detail: Aus live abgerufener OpenAPI-Spec.

| Spalte | Typ | Bedeutung |
|---|---|---|
| `updatedAt` | string(datetime) | Scrape-Zeitstempel |
| `query` | string | Suchbegriff |
| `pageNumber` | integer | Aktuelle Seite |
| `lastPageNumber` | integer | Letzte Seite |
| `results[].id` | string | Vereins-ID |
| `results[].url` | string | Transfermarkt-URL |
| `results[].name` | string | Vereinsname |
| `results[].country` | string | Land |
| `results[].squad` | integer | Kadergroesse |
| `results[].marketValue` | integer\|null | Kader-Marktwert EUR |

#### `transfermarkt-api: GET /clubs/{club_id}/profile`

Signatur: `GET /clubs/{club_id}/profile`

Vollstaendiges Vereinsprofil inkl. Stadion, Liga, Kader-Aggregaten.

Probe: nicht getestet. Detail: Aus live abgerufener OpenAPI-Spec.

| Spalte | Typ | Bedeutung |
|---|---|---|
| `id` | string | Vereins-ID |
| `url` | string | Transfermarkt-URL |
| `name` | string | Vereinsname |
| `officialName` | string\|null | Offizieller Name |
| `image` | string | Wappen-URL |
| `legalForm` | string\|null | Rechtsform |
| `addressLine1` | string\|null | Adresse Zeile 1 |
| `addressLine2` | string\|null | Adresse Zeile 2 |
| `addressLine3` | string\|null | Adresse Zeile 3 |
| `tel` | string\|null | Telefon |
| `fax` | string\|null | Fax |
| `website` | string\|null | Website |
| `foundedOn` | string\|null | Gruendungsdatum |
| `members` | integer\|null | Mitgliederzahl |
| `membersDate` | string\|null | Stichtag Mitgliederzahl |
| `otherSports` | array\|null | Weitere Sportarten |
| `colors` | array\|null | Vereinsfarben |
| `stadiumName` | string | Stadionname |
| `stadiumSeats` | integer | Stadionkapazitaet |
| `currentTransferRecord` | integer | Aktuelle Transferbilanz EUR |
| `currentMarketValue` | integer\|null | Kader-Marktwert EUR (hier gefuellt, anders als clubs.total_market_value im Dataset) |
| `confederation` | string\|null | Konfoederation (Nationalteams) |
| `fifaWorldRanking` | string\|null | FIFA-Ranking (Nationalteams) |
| `squad.size` | integer | Kadergroesse |
| `squad.averageAge` | number | Durchschnittsalter |
| `squad.foreigners` | integer | Legionaere |
| `squad.nationalTeamPlayers` | integer | Nationalspieler |
| `league.id` | string\|null | Liga-ID |
| `league.name` | string\|null | Liganame |
| `league.countryId` | string\|null | Land-ID der Liga |
| `league.countryName` | string\|null | Landesname der Liga |
| `league.tier` | string\|null | Ligastufe (First Tier, ...) |
| `historicalCrests` | array\|null | Historische Wappen-URLs |

#### `transfermarkt-api: GET /clubs/{club_id}/players`

Signatur: `GET /clubs/{club_id}/players?season_id=2025`

Kaderliste eines Vereins pro Saison mit Vertrags- und Marktwertdaten.

Probe: nicht getestet. Detail: Aus live abgerufener OpenAPI-Spec.

| Spalte | Typ | Bedeutung |
|---|---|---|
| `updatedAt` | string(datetime) | Scrape-Zeitstempel |
| `id` | string | Vereins-ID |
| `players[].id` | string | Spieler-ID |
| `players[].name` | string | Spielername |
| `players[].position` | string | Position |
| `players[].dateOfBirth` | string\|null | Geburtsdatum |
| `players[].age` | integer\|null | Alter |
| `players[].nationality` | array | Nationalitaeten |
| `players[].currentClub` | string\|null | Aktueller Verein (bei Leihen) |
| `players[].height` | integer\|null | Groesse cm |
| `players[].foot` | string\|null | Starker Fuss |
| `players[].joinedOn` | string\|null | Beitrittsdatum |
| `players[].joined` | string\|null | Beitritts-Detail (z.B. Leihe) |
| `players[].signedFrom` | string\|null | Vorheriger Verein |
| `players[].contract` | string\|null | Vertragsende |
| `players[].marketValue` | integer\|null | Marktwert EUR |
| `players[].status` | string\|null | Status (verletzt, gesperrt, ...) |

#### `transfermarkt-api: GET /players/search/{player_name}`

Signatur: `GET /players/search/{player_name}?page_number=1`

Spielersuche nach Name.

Probe: nicht getestet. Detail: Aus live abgerufener OpenAPI-Spec.

| Spalte | Typ | Bedeutung |
|---|---|---|
| `updatedAt` | string(datetime) | Scrape-Zeitstempel |
| `query` | string | Suchbegriff |
| `pageNumber` | integer | Aktuelle Seite |
| `lastPageNumber` | integer | Letzte Seite |
| `results[].id` | string | Spieler-ID |
| `results[].name` | string | Spielername |
| `results[].position` | string | Position |
| `results[].club` | object | Aktueller Verein {id, name} |
| `results[].age` | integer\|null | Alter |
| `results[].nationalities` | array | Nationalitaeten |
| `results[].marketValue` | integer\|null | Marktwert EUR |

#### `transfermarkt-api: GET /players/{player_id}/profile`

Signatur: `GET /players/{player_id}/profile`

Vollstaendiges Spielerprofil. LIVE GETESTET mit player_id=28003 (Messi): HTTP 200, aktuelle Daten (updatedAt 2026-07-10).

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `updatedAt` | string(datetime) | Scrape-Zeitstempel |
| `id` | string | Spieler-ID |
| `url` | string | Profil-URL |
| `name` | string | Spielername |
| `description` | string | Kurzbeschreibung (Alter, Verein, Position, Marktwert) |
| `fullName` | string\|null | Vollstaendiger Name |
| `nameInHomeCountry` | string\|null | Name im Heimatland |
| `imageUrl` | string\|null | Portrait-URL |
| `dateOfBirth` | string\|null | Geburtsdatum |
| `placeOfBirth` | object | {city, country} |
| `age` | integer\|null | Alter |
| `height` | integer\|null | Groesse cm |
| `citizenship` | array | Staatsangehoerigkeiten |
| `isRetired` | boolean | Karriereende ja/nein |
| `retiredSince` | string\|null | Karriereende-Datum |
| `position` | object | {main, other} Haupt- und Nebenpositionen |
| `foot` | string\|null | Starker Fuss |
| `shirtNumber` | string\|null | Rueckennummer |
| `club` | object | Aktueller Verein {id, name, joined, contractExpires, ...} |
| `marketValue` | integer\|null | Aktueller Marktwert EUR |
| `agent` | object\|null | Berater {name, url} |
| `outfitter` | string\|null | Ausruester |
| `socialMedia` | array\|null | Social-Media-Links |
| `trainerProfile` | object\|null | Trainer-Profil falls vorhanden |
| `relatives` | array\|null | Verwandte Spieler/Trainer |

#### `transfermarkt-api: GET /players/{player_id}/market_value`

Signatur: `GET /players/{player_id}/market_value`

Komplette Marktwert-Historie eines Spielers plus Ranking.

Probe: nicht getestet. Detail: Aus live abgerufener OpenAPI-Spec.

| Spalte | Typ | Bedeutung |
|---|---|---|
| `updatedAt` | string(datetime) | Scrape-Zeitstempel |
| `id` | string | Spieler-ID |
| `marketValue` | integer\|null | Aktueller Marktwert EUR |
| `marketValueHistory[].age` | integer | Alter zum Zeitpunkt |
| `marketValueHistory[].date` | string | Datum |
| `marketValueHistory[].clubId` | string | Verein zum Zeitpunkt |
| `marketValueHistory[].clubName` | string | Vereinsname |
| `marketValueHistory[].marketValue` | integer\|null | Marktwert EUR |
| `ranking` | object | Marktwert-Ranking (Welt/Liga/Verein/Altersklasse) |

#### `transfermarkt-api: GET /players/{player_id}/transfers`

Signatur: `GET /players/{player_id}/transfers`

Transferhistorie eines Spielers inkl. Jugendvereine.

Probe: nicht getestet. Detail: Aus live abgerufener OpenAPI-Spec.

| Spalte | Typ | Bedeutung |
|---|---|---|
| `updatedAt` | string(datetime) | Scrape-Zeitstempel |
| `id` | string | Spieler-ID |
| `transfers[].id` | string | Transfer-ID |
| `transfers[].clubFrom` | object | Abgebender Verein {id, name} |
| `transfers[].clubTo` | object | Aufnehmender Verein {id, name} |
| `transfers[].date` | string | Transferdatum |
| `transfers[].upcoming` | boolean | Zukuenftiger Transfer ja/nein |
| `transfers[].season` | string | Saison (z.B. 23/24) |
| `transfers[].marketValue` | integer\|null | Marktwert zum Transferzeitpunkt EUR |
| `transfers[].fee` | integer\|null | Abloese EUR |
| `youthClubs` | array\|null | Jugendvereine (Namen) |

#### `transfermarkt-api: GET /players/{player_id}/jersey_numbers`

Signatur: `GET /players/{player_id}/jersey_numbers`

Rueckennummern-Historie pro Saison und Verein.

Probe: nicht getestet. Detail: Aus live abgerufener OpenAPI-Spec.

| Spalte | Typ | Bedeutung |
|---|---|---|
| `updatedAt` | string(datetime) | Scrape-Zeitstempel |
| `id` | string | Spieler-ID |
| `jerseyNumbers[].season` | string | Saison |
| `jerseyNumbers[].club` | string | Verein |
| `jerseyNumbers[].jerseyNumber` | integer | Rueckennummer |

#### `transfermarkt-api: GET /players/{player_id}/stats`

Signatur: `GET /players/{player_id}/stats`

Leistungsdaten pro Wettbewerb und Saison (Karriere-Statistik).

Probe: nicht getestet. Detail: Aus live abgerufener OpenAPI-Spec.

| Spalte | Typ | Bedeutung |
|---|---|---|
| `updatedAt` | string(datetime) | Scrape-Zeitstempel |
| `id` | string | Spieler-ID |
| `stats[].competitionId` | string | Wettbewerbs-ID |
| `stats[].competitionName` | string | Wettbewerbsname |
| `stats[].seasonId` | string | Saison |
| `stats[].clubId` | string | Verein |
| `stats[].appearances` | integer\|null | Einsaetze |
| `stats[].goals` | integer\|null | Tore |
| `stats[].assists` | integer\|null | Vorlagen |
| `stats[].yellowCards` | integer\|null | Gelbe Karten |
| `stats[].redCards` | integer\|null | Rote Karten |
| `stats[].minutesPlayed` | integer\|null | Spielminuten |

#### `transfermarkt-api: GET /players/{player_id}/injuries`

Signatur: `GET /players/{player_id}/injuries?page_number=1`

Verletzungshistorie. WICHTIG: Verletzungsdaten gibt es im dcaribou-Dataset NICHT, nur hier.

Probe: nicht getestet. Detail: Aus live abgerufener OpenAPI-Spec.

| Spalte | Typ | Bedeutung |
|---|---|---|
| `updatedAt` | string(datetime) | Scrape-Zeitstempel |
| `id` | string | Spieler-ID |
| `pageNumber` | integer | Aktuelle Seite |
| `lastPageNumber` | integer | Letzte Seite |
| `injuries[].season` | string | Saison |
| `injuries[].injury` | string | Verletzungsart |
| `injuries[].fromDate` | string | Beginn |
| `injuries[].untilDate` | string\|null | Ende (NULL = andauernd) |
| `injuries[].days` | integer | Ausfalltage |
| `injuries[].gamesMissed` | integer\|null | Verpasste Spiele |
| `injuries[].gamesMissedClubs` | array | Vereine der verpassten Spiele |

#### `transfermarkt-api: GET /players/{player_id}/achievements`

Signatur: `GET /players/{player_id}/achievements`

Titel und Erfolge eines Spielers.

Probe: nicht getestet. Detail: Aus live abgerufener OpenAPI-Spec.

| Spalte | Typ | Bedeutung |
|---|---|---|
| `updatedAt` | string(datetime) | Scrape-Zeitstempel |
| `id` | string | Spieler-ID |
| `achievements[].title` | string | Titel (z.B. Weltmeister) |
| `achievements[].count` | integer | Anzahl |
| `achievements[].details` | array | Details pro Titel (Saison, Verein) |

### Bekannte Bugs und Fallstricke

- **Problem:** Pipeline defekt: acquire-transfermarkt-scraper schlaegt seit 2026-06-30 fehl (Jobs acquire-clubs und acquire-game-lineups, Step 'run acquire'), dadurch dvc-push skipped. acquire-national-teams schlaegt seit 2026-06-26 fehl. acquire-transfermarkt-api wird uebersprungen. Letzter erfolgreicher Daten-Sync: 2026-06-28. Live am 2026-07-10 verifiziert (GitHub Actions API).
  - **Fix:** Abwarten (Maintainer ist aktiv) oder Repo forken und Acquire selbst laufen lassen. Fuer SquadVector: Datenstand 2026-06-28 ist fuer historische Analysen voellig ausreichend, nur tagesaktuelle Werte fehlen.
  - Issue: https://github.com/dcaribou/transfermarkt-datasets/actions
- **Problem:** clubs.total_market_value ist leer/NULL
  - **Fix:** Kader-Marktwert selbst aggregieren: SUM(players.market_value_in_eur) GROUP BY current_club_id. Alternativ transfermarkt-api /clubs/{id}/profile -> currentMarketValue.
  - Issue: https://github.com/dcaribou/transfermarkt-datasets/issues/317
- **Problem:** national_teams.coach_name ist immer NULL (live verifiziert: 0/124 gefuellt)
  - **Fix:** Kein Workaround im Dataset. Bei Bedarf transfermarkt-api oder eigenen Scrape nutzen.
  - Issue: https://github.com/dcaribou/transfermarkt-datasets/issues/358
- **Problem:** countries.confederation und competitions.confederation nutzen deutsche URL-Slugs ('europa', 'asien', 'amerika', 'afrika') statt UEFA/AFC/CONMEBOL/CAF. national_teams.confederation dagegen Klarnamen (UEFA...). Inkonsistent.
  - **Fix:** Eigenes Mapping-Dict anlegen (europa->UEFA, asien->AFC, amerika->CONMEBOL/CONCACAF nicht unterscheidbar!, afrika->CAF).
  - Issue: https://github.com/dcaribou/transfermarkt-datasets/issues/357
- **Problem:** OFC/Ozeanien-Laender fehlen komplett in countries
  - **Fix:** Kein Workaround, Luecke einplanen (Neuseeland etc. fehlen).
  - Issue: https://github.com/dcaribou/transfermarkt-datasets/issues/359
- **Problem:** Laos hat NULL-confederation in national_teams
  - **Fix:** Einzelfall, manuell auf AFC setzen.
  - Issue: https://github.com/dcaribou/transfermarkt-datasets/issues/360
- **Problem:** Keine Unterscheidung zwischen regulaeren Toren, Verlaengerungs-Toren und Elfmeterschiessen-Toren in game_events/games
  - **Fix:** Fuer K.o.-Spiele das aggregate-Feld und minute>120 heuristisch nutzen, Shootout-Ergebnisse bleiben unsauber.
  - Issue: https://github.com/dcaribou/transfermarkt-datasets/issues/362
- **Problem:** Nationalteam-Wettbewerbsnamen und national_teams.name sind URL-Slugs statt Klarnamen (z.B. 'afc-asian-cup', 'san-marino')
  - **Fix:** Slug per .replace('-',' ').title() aufbereiten oder ueber country_name joinen.
  - Issue: https://github.com/dcaribou/transfermarkt-datasets/issues/355
- **Problem:** parse_market_value-Makro kann Milliarden-Notation ('bn') nicht parsen, betrifft net_transfer_record grosser Clubs
  - **Fix:** net_transfer_record-Strings selbst parsen und bn-Suffix behandeln (x1e9).
  - Issue: https://github.com/dcaribou/transfermarkt-datasets/issues/354
- **Problem:** game_lineups.position hat keine Seiten-Logik (links/rechts Verteidiger nicht unterscheidbar)
  - **Fix:** players.sub_position als Naeherung nutzen.
  - Issue: https://github.com/dcaribou/transfermarkt-datasets/issues/371
- **Problem:** Vereinzelt fehlende Spieler/Clubs (Luecken im Scrape) und transfers.player_name teils NULL
  - **Fix:** Anti-Joins beim Laden pruefen, fehlende IDs tolerieren (FKs nicht hart erzwingen).
  - Issue: https://github.com/dcaribou/transfermarkt-datasets/issues/323
- **Problem:** appearances vor 2012 fehlen komplett, games vor 2012 nur Restbestaende
  - **Fix:** Saison-Filter >= 2012 setzen. Fuer aeltere Marktwerte player_valuations nutzen (ab 2000).
- **Problem:** transfers enthaelt Zukunfts-Transfers bis 2030-06-30 (angekuendigte Wechsel)
  - **Fix:** Bei historischen Analysen transfer_date <= heute filtern.
- **Problem:** pandas ist im Projekt-venv defekt (leeres Namespace-Package, kein read_csv). Betrifft nur die lokale Umgebung, nicht die Datenquelle.
  - **Fix:** uv pip install --python /mnt/c/dev/wbs_final_project/.venv/bin/python --reinstall pandas

### Hinweise

- 12 Tabellen, 163 Spalten gesamt im Dataset, alle Header live aus den CSVs gelesen (Kaggle Version 671 vom 2026-06-28). Dazu 13 REST-Endpoints der transfermarkt-api mit ~180 Feldern.
- Zeilenzahlen live: appearances 1.889.406, game_lineups 3.153.622, game_events 1.274.242, player_valuations 656.301, transfers 175.043, club_games 177.886, games 88.943, players 48.380, clubs 796, competitions 65, countries 124, national_teams 124.
- Groessen: Kaggle-Archiv ~218 MB, entpackt ~756 MB, DuckDB-Datei ~209 MB. Groesste Einzeldatei game_lineups.csv mit ~350 MB.
- Die Daten liegen bereits lokal entpackt unter /home/robinreiche/.cache/kagglehub/datasets/davidcariboo/player-scores/versions/671/.
- Live-CSV-Header weichen vom Repo-Asset-Schema ab: players hat 3 Zusatzspalten (international_caps, international_goals, current_national_team_id), countries hat average_age, national_teams hat 7 Zusatzspalten (team_code, country_code, team_image_url, average_age, foreigners_number, foreigners_percentage, last_season). Die CSVs sind die Wahrheit, nicht die Python-Asset-Klassen.
- Update-Rhythmus normalerweise woechentlich (3x pro Woche Acquire, Build+Sync danach). Aktuell wegen Scraper-Bruch pausiert, Datenstand eingefroren auf 2026-06-28.
- WM 2026 ist live im Dataset (competition_id FIWC), inkl. Gruppenphase. Nationalteams erscheinen als 'clubs' in games (home/away_club_id = national_team_id).
- Empfohlener Zugriff fuer SquadVector: DuckDB-Direktdownload von R2 (eine Datei, alle Tabellen, SQL-ready) oder kagglehub fuer versionierte CSVs. dtype-Empfehlung: IDs als Int64 (nullable) laden, nicht int64, wegen NULL-FKs.
- transfermarkt-api (felipeall, MIT, 426 Stars, letzter Push 2026-04-12) ist die Live-Ergaenzung fuer alles Tagesaktuelle und fuer Daten ausserhalb des Dataset-Scopes: Verletzungen, Rueckennummern, Achievements, Jugendvereine, Berater-Details, beliebige Ligen (auch 2./3. Bundesliga via competition_id L2/L3). Gehostete Instanz nur zum Testen (Rate Limit 2 req/3s), fuer SquadVector besser per Docker selbst hosten (docker run -d -p 8000:8000 nach Build aus Repo).
- Namenskonvention: season ist immer das Startjahr (2025 = 2025/26). competition_id-Codes sind Transfermarkt-intern und stabil, ideal als Join-Keys.
- Das Repo arbeitet an Multi-Source-Erweiterung (OpenFootball, 'Phase 0'-Issues seit 2026-02), kuenftig koennten Provenance-Spalten dazukommen.

### Quellen

- https://github.com/dcaribou/transfermarkt-datasets
- https://www.kaggle.com/datasets/davidcariboo/player-scores
- https://data.world/dcereijo/player-scores
- https://pub-e682421888d945d684bcae8890b0ec20.r2.dev/data/transfermarkt-datasets.duckdb
- https://github.com/dcaribou/transfermarkt-datasets/blob/master/config.yml
- https://github.com/dcaribou/transfermarkt-datasets/tree/master/transfermarkt_datasets/assets
- https://github.com/dcaribou/transfermarkt-datasets/tree/master/dbt/models/curated
- https://github.com/dcaribou/transfermarkt-datasets/actions
- https://github.com/dcaribou/transfermarkt-scraper
- https://github.com/felipeall/transfermarkt-api
- https://transfermarkt-api.fly.dev/openapi.json

## 11. reep (withqwerty/reep): The football entity register, Spieler-/Team-/Coach-/Wettbewerbs-ID-Mapping ueber 30+ Provider

Verifikationsgrad: **live**

### Status und Zugriff

**Status**

aktiv, funktioniert. Daten live heruntergeladen (data_version 2026.17, generiert 2026-04-20) und mit pandas vollstaendig profiliert. Kein Release-Asset: die CSVs liegen direkt im Repo unter data/ (Releases v2.0.0-v2.5.0 haben leere Asset-Listen), Download via raw.githubusercontent.com

**Zugriff**

CSV-Flatfiles im GitHub-Repo (https://raw.githubusercontent.com/withqwerty/reep/main/data/<file>). people.csv 66 MB, teams.csv 4,1 MB, names.csv 1,6 MB, competitions.csv 14 KB, seasons.csv 61 KB, meta.json. Alternativ REST-API auf RapidAPI (the-reep-register) und Python-CLI withqwerty/reep-cli (pip install git+..., Befehle: search, resolve, translate, download, local)

**Auth**

CSV-Download: keine. REST-API: RapidAPI-Key erforderlich (Plaene auf rapidapi.com). CLI nutzt fuer 'download'/'local' die freien CSVs

### Rate Limits

CSV via raw.githubusercontent.com: praktisch keine (normale GitHub-Raw-Limits). GitHub-REST-API unauthentifiziert 60 Requests/h. Reep-REST-API: Limits je nach RapidAPI-Plan

### Ligen-Abdeckung

Out of the box:

- Entitaeten-Register, nicht ligagebunden: 444.707 Personen (401.061 Spieler, 43.646 Coaches) weltweit, Maenner- und Frauenfussball, historisch bis aktuell
- competitions.csv (212 Wettbewerbe) enthaelt u.a.: Premier League (GB1), La Liga (ES1), Serie A (IT1), Bundesliga (L1), Ligue 1 (FR1), 2. Bundesliga, 3. Liga, EFL Championship, Eredivisie (NL1), oesterr. Bundesliga (A1), UEFA Champions League (CL), EM/EURO, Frauen-Bundesliga, U17-/U19-Bundesliga, Premier League 2
- Provider-Abdeckung Spieler (people.csv, gemessen): transfermarkt 46,7%, footballdatabase_eu 48,9%, soccerway 30,4%, fbref 26,2%, worldfootball 20,9%, kicker 20,1%, sofascore 18,9%, impect 12,8%, national_football_teams 12,7%, soccerdonna 12,3%, opta 11,4%, wyscout 10,8%, skillcorner 10,3%, heimspiel 10,0%, thesportsdb 8,7%, api_football 8,1%, capology 7,0%, eu_football_info 6,2%, sofifa 5,4%, soccerbase 5,2%, espn 5,1%, uefa 4,8%, hugman 4,7%, transfermarkt_manager 4,2% (Coaches), german_fa 1,8%, lequipe 1,5%, 11v11 1,1%, premier_league 1,1%, statmuse_pl 1,1%, fotmob 1,0%, flashscore 0,9%, fbref_verified 0,9%, opta_numeric 0,8%, whoscored 0,6%, understat 0,5%, fff_fr 0,5%, besoccer 0,4%, dongqiudi 0,2%, serie_a 0,1%, sportmonks 0,1%

**Erweiterbarkeit**

Nicht konfigurierbar im Scraper-Sinn. Erweiterung ueber (a) Wikidata direkt editieren (naechster Refresh uebernimmt es), (b) eigene Mapping-CSV per GitHub-Issue oder Mail an getintouch@withqwerty.com einreichen (Spalten: provider, external_id, name, date_of_birth, transfermarkt_id, type, nationality). Matching-/Ingestion-Code ist privat, nicht im Repo

### Saisontiefe

Personenregister ist zeitlos (historische bis aktuelle Spieler, date_of_birth zu 93,4% gefuellt). seasons.csv: 1.200 Saison-Editionen von 212 Wettbewerben (Wikidata-basiert). Refresh-Zyklus: woechentliche/periodische Wikidata-Refreshes plus monatliche Reconciliation gegen den vollen Wikidata-Dump. Stand main-Branch: data_version 2026.17 vom 2026-04-20, ein 2026.18-Refresh (2026-05-03) wurde am 2026-05-04 revertet, seither kein neuer Daten-Commit (Stand 2026-07-10, Daten also ~11 Wochen alt)

### Reader, Tabellen und Endpoints

#### `data/people.csv`

Signatur: `pd.read_csv('https://raw.githubusercontent.com/withqwerty/reep/main/data/people.csv', dtype=str, keep_default_na=False)`

Kern-Mapping: 444.707 Personen (401.061 Spieler, 43.646 Coaches) mit Bio-Feldern und bis zu 40 Provider-IDs. Unique Key reep_id (0 Duplikate). Dual-Rollen-Personen haben je einen player- und einen coach-Record (12.116 fbref-IDs erscheinen deshalb doppelt, je 1x als player und 1x als coach). 27 echte Transfermarkt-ID-Duplikate (Datenrauschen). Gemessene Kombi-Coverage key_fbref UND key_transfermarkt: 89.194 Zeilen = 20,06% gesamt bzw. 22,24% der Spieler

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung | Nicht leer | Coverage % |
|---|---|---|---|---|
| `reep_id` | str | Reep ID, kanonischer stabiler Primaerschluessel, Format reep_p<8hex> (Player) bzw. reep_c<8hex> (Coach) | 444707 | 100.0 |
| `key_wikidata` | str | Wikidata QID (z.B. Q99760796). ACHTUNG: bei Entitaeten ohne Wikidata-Eintrag steht hier die reep_id selbst statt leer (14.922 Zeilen), README-Doku ('empty if not in Wikidata') stimmt nicht | 444707 | 100.0 |
| `type` | str | 'player' oder 'coach'. Dual-Rollen (z.B. Guardiola) haben zwei getrennte Records mit eigenen reep_ids | 444707 | 100.0 |
| `name` | str | Primaerer englischer Anzeigename | 444707 | 100.0 |
| `full_name` | str | Geburts-/buergerlicher Name | 3907 | 0.88 |
| `date_of_birth` | str | Geburtsdatum ISO (YYYY-MM-DD) | 415337 | 93.4 |
| `nationality` | str | Land (Langform, z.B. 'United Kingdom') | 380426 | 85.55 |
| `position` | str | Spielposition (Wikidata-Vokabular, z.B. 'attacking midfielder') | 288743 | 64.93 |
| `position_detail` | str | Granulare Position aus Transfermarkt (z.B. 'Attacking Midfield') | 42525 | 9.56 |
| `height_cm` | str | Koerpergroesse in cm | 78022 | 17.54 |
| `key_transfermarkt` | str | Transfermarkt Spieler-ID (numerisch, z.B. 568177). Quelle Wikidata P2446, hoechste Abdeckung | 207873 | 46.74 |
| `key_transfermarkt_manager` | str | Transfermarkt Trainer-ID (nur Coaches), Wikidata P2447 | 18535 | 4.17 |
| `key_fbref` | str | FBref Spieler-ID (8-hex, z.B. dc7f8a28), Wikidata P5750 | 116365 | 26.17 |
| `key_soccerway` | str | Soccerway Personen-ID (altes numerisches Format, Wikidata P2369; Soccerway hat 09/2025 auf Slug-IDs umgestellt, alte URLs redirecten) | 135372 | 30.44 |
| `key_sofascore` | str | Sofascore Spieler-ID (numerisch), Wikidata P12302 | 83820 | 18.85 |
| `key_flashscore` | str | Flashscore Spieler-ID (Slug-Format 'palmer-cole/h8agbDt7'), Wikidata P8259 | 4028 | 0.91 |
| `key_opta` | str | Opta/Stats-Perform SDAPI Spieler-UUID (25 Zeichen alphanumerisch), kanonische Opta-ID, ~50K Spieler aus F1-Datenbank | 50498 | 11.36 |
| `key_premier_league` | str | premierleague.com Spieler-ID, Wikidata P12539, nur PL-Spieler | 4927 | 1.11 |
| `key_11v11` | str | 11v11.com Spieler-ID, Wikidata P12551 | 4975 | 1.12 |
| `key_espn` | str | ESPN FC Spieler-ID, Wikidata P3681 plus TheSportsDB-Crossref (v2.5.0: +9.948, DOB-verifiziert) | 22581 | 5.08 |
| `key_national_football_teams` | str | National-Football-Teams.com ID, Wikidata P2574 | 56279 | 12.66 |
| `key_worldfootball` | str | WorldFootball.net ID (alter Slug, z.B. 'cole-palmer'), Wikidata P2020. Seit 11/2025 numerische IDs (siehe key_heimspiel), alte Slugs redirecten | 93014 | 20.92 |
| `key_soccerbase` | str | Soccerbase Spieler-ID, Wikidata P2193 | 23242 | 5.23 |
| `key_kicker` | str | Kicker.de Spieler-ID (Slug) | 89176 | 20.05 |
| `key_uefa` | str | UEFA.com Spieler-ID, Wikidata P2276 | 21310 | 4.79 |
| `key_lequipe` | str | L'Equipe Spieler-ID, Wikidata P3665 | 6550 | 1.47 |
| `key_fff_fr` | str | FFF.fr (franz. Verband) Spieler-ID, Wikidata P9264 | 2403 | 0.54 |
| `key_serie_a` | str | Lega Serie A Spieler-ID, Wikidata P13064 | 629 | 0.14 |
| `key_besoccer` | str | BeSoccer Spieler-ID, Wikidata P12577 | 1818 | 0.41 |
| `key_footballdatabase_eu` | str | FootballDatabase.eu Personen-ID, Wikidata P3537, zweithoechste Abdeckung | 217509 | 48.91 |
| `key_eu_football_info` | str | EU-Football.info Spieler-ID (Nationalspieler), Wikidata P3726 | 27410 | 6.16 |
| `key_hugman` | str | Barry Hugman's Footballers ID (engl. Profifussball historisch), Wikidata P12606 | 20784 | 4.67 |
| `key_german_fa` | str | DFB-Personen-ID, Wikidata P4023 | 7866 | 1.77 |
| `key_statmuse_pl` | str | StatMuse PL Spieler-ID, Wikidata P12567 | 4821 | 1.08 |
| `key_sofifa` | str | SoFIFA/EA-FC Spieler-ID, Wikidata P1469. ACHTUNG Issue #14: ist eigentlich die FIFA-Verbands-Player-ID, nicht die sofifa.com-ID | 24212 | 5.44 |
| `key_soccerdonna` | str | Soccerdonna Spieler-ID (Frauenfussball), Wikidata P4381/P8134 | 54467 | 12.25 |
| `key_dongqiudi` | str | Dongqiudi (China) Spieler-ID, Wikidata P11379 | 909 | 0.2 |
| `key_understat` | str | Understat Spieler-ID (numerisch), verifizierte Crossref-Zuordnung, sehr geringe Abdeckung | 2412 | 0.54 |
| `key_whoscored` | str | WhoScored Spieler-ID (numerisch), verifizierte Crossref-Zuordnung, sehr geringe Abdeckung | 2494 | 0.56 |
| `key_fbref_verified` | str | FBref-ID zusaetzlich cross-verifiziert via worldfootballR (Teilmenge von key_fbref) | 3975 | 0.89 |
| `key_sportmonks` | str | SportMonks Spieler-ID, verifizierte Crossref-Zuordnung | 573 | 0.13 |
| `key_api_football` | str | API-Football (api-sports.io) Spieler-ID, via TheSportsDB + DOB-Match (v2.5.0: +14.054, global) | 36177 | 8.14 |
| `key_fotmob` | str | FotMob Spieler-ID (numerisch), DOB+Name-Match | 4515 | 1.02 |
| `key_opta_numeric` | str | Opta Legacy-Numeric-ID, identisch mit FPL 'code' und The-Analyst 'sc-'-IDs, Wikidata P8735ff | 3459 | 0.78 |
| `key_thesportsdb` | str | TheSportsDB Spieler-ID, direkter Wikidata-Link + DOB/Name-Match | 38706 | 8.7 |
| `key_skillcorner` | str | SkillCorner Spieler-ID (Tracking-Daten), via Impect-Mappings | 45916 | 10.33 |
| `key_wyscout` | str | Wyscout Spieler-ID, via Impect-Mappings | 47902 | 10.77 |
| `key_impect` | str | Impect Spieler-ID, DOB+Name-Match via Impect-Export | 56950 | 12.81 |
| `key_heimspiel` | str | heim:spiel Spieler-ID, identisch mit neuer numerischer WorldFootball.net-ID (URL /pe<id>) | 44628 | 10.04 |
| `key_capology` | str | Capology Spieler-Slug (Gehaltsdaten, z.B. 'cole-palmer-36271'). ACHTUNG Issue #11: fehlerhafte Mappings in v2.5.0 | 30899 | 6.95 |

#### `data/teams.csv`

Signatur: `pd.read_csv('https://raw.githubusercontent.com/withqwerty/reep/main/data/teams.csv', dtype=str, keep_default_na=False)`

45.337 Vereine mit Metadaten und bis zu 22 Provider-IDs, inkl. key_clubelo fuer Club-Elo-Joins

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung | Nicht leer | Coverage % |
|---|---|---|---|---|
| `reep_id` | str | Reep ID, Format reep_t<8hex> | 45337 | 100.0 |
| `key_wikidata` | str | Wikidata QID (bzw. reep_id bei Nicht-Wikidata-Entitaeten) | 45337 | 100.0 |
| `name` | str | Primaerer englischer Vereinsname | 45337 | 100.0 |
| `country` | str | Land | 41659 | 91.89 |
| `founded` | str | Gruendungsdatum | 27015 | 59.59 |
| `stadium` | str | Heimstadion | 10846 | 23.92 |
| `key_transfermarkt` | str | Transfermarkt Team-ID (numerisch), Wikidata P7223 | 5502 | 12.14 |
| `key_fbref` | str | FBref Squad-ID (8-hex), Wikidata P8642 | 1909 | 4.21 |
| `key_soccerway` | str | Soccerway Team-ID, Wikidata P6131 | 3890 | 8.58 |
| `key_opta` | str | Opta SDAPI Team-UUID | 34 | 0.07 |
| `key_kicker` | str | Kicker Team-ID, Wikidata P12312 | 18 | 0.04 |
| `key_flashscore` | str | Flashscore Team-ID, Wikidata P7876 | 241 | 0.53 |
| `key_sofascore` | str | Sofascore Team-ID, Wikidata P13897 | 25 | 0.06 |
| `key_soccerbase` | str | Soccerbase Team-ID, Wikidata P7454 | 472 | 1.04 |
| `key_uefa` | str | UEFA Team-ID, Wikidata P7361 | 1068 | 2.36 |
| `key_footballdatabase_eu` | str | FootballDatabase.eu Team-ID, Wikidata P7351 | 2530 | 5.58 |
| `key_worldfootball` | str | WorldFootball.net Team-ID (alter Slug), Wikidata P7287 | 1843 | 4.07 |
| `key_espn` | str | ESPN Team-ID | 22 | 0.05 |
| `key_playmakerstats` | str | PlaymakerStats Team-ID, Wikidata P7280 | 2656 | 5.86 |
| `key_clubelo` | str | Club-Elo Team-ID (Name-Slug, z.B. 'Arsenal'), manuelles Mapping | 20 | 0.04 |
| `key_sportmonks` | str | SportMonks Team-ID | 1284 | 2.83 |
| `key_api_football` | str | API-Football Team-ID | 10 | 0.02 |
| `key_sofifa` | str | SoFIFA/EA-FC Team-ID | 21 | 0.05 |
| `key_fotmob` | str | FotMob Team-ID | 113 | 0.25 |
| `key_thesportsdb` | str | TheSportsDB Team-ID | 2225 | 4.91 |
| `key_understat` | str | Understat Team-ID | 100 | 0.22 |
| `key_opta_numeric` | str | Opta Legacy-Numeric Team-ID | 255 | 0.56 |
| `key_capology` | str | Capology Team-Slug | 1039 | 2.29 |

#### `data/competitions.csv`

Signatur: `pd.read_csv('https://raw.githubusercontent.com/withqwerty/reep/main/data/competitions.csv', dtype=str, keep_default_na=False)`

212 Wettbewerbe (Ligen, Pokale, Turniere) mit Transfermarkt-Code, FBref-ID und drei Opta-ID-Systemen (opta UUID, opta_numeric, optacore)

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung | Nicht leer | Coverage % |
|---|---|---|---|---|
| `reep_id` | str | Reep ID, Format reep_l<8hex> | 212 | 100.0 |
| `key_wikidata` | str | Wikidata QID | 212 | 100.0 |
| `name` | str | Wettbewerbsname | 212 | 100.0 |
| `country` | str | Land (bei den meisten Zeilen leer) | 16 | 7.55 |
| `key_transfermarkt` | str | Transfermarkt Wettbewerbs-Code (z.B. GB1, L1, ES1), Wikidata P12758 | 77 | 36.32 |
| `key_fbref` | str | FBref Competition-ID (numerisch, z.B. 9 = Premier League, 20 = Bundesliga), Wikidata P13664 | 148 | 69.81 |
| `key_opta` | str | Opta SDAPI Competition-UUID, Wikidata P8735 | 92 | 43.4 |
| `key_opta_numeric` | str | Opta Legacy-Numeric Competition-ID (z.B. 8 = PL) | 73 | 34.43 |
| `key_optacore` | str | Opta-Core numerisches Competition-ID-System (separat von opta_numeric, nur 47 Wettbewerbe) | 27 | 12.74 |
| `key_fotmob` | str | FotMob Competition-ID | 98 | 46.23 |
| `key_whoscored` | str | WhoScored Competition-ID | 77 | 36.32 |

#### `data/seasons.csv`

Signatur: `pd.read_csv('https://raw.githubusercontent.com/withqwerty/reep/main/data/seasons.csv', dtype=str, keep_default_na=False)`

1.200 Saison-Editionen, verlinkt per competition_reep_id auf competitions.csv

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung | Nicht leer | Coverage % |
|---|---|---|---|---|
| `reep_id` | str | Reep ID, Format reep_s<8hex> | 1200 | 100.0 |
| `key_wikidata` | str | Wikidata QID der Saison-Edition | 1200 | 100.0 |
| `name` | str | Saisonname (z.B. '2024-25 Premier League') | 1200 | 100.0 |
| `competition_reep_id` | str | Reep ID des uebergeordneten Wettbewerbs (Join auf competitions.csv) | 0 | 0.0 |

#### `data/names.csv`

Signatur: `pd.read_csv('https://raw.githubusercontent.com/withqwerty/reep/main/data/names.csv', dtype=str, keep_default_na=False)`

27.591 Alias-Zeilen (Alternativnamen) fuer Personen, Join ueber reep_id. Hinweis: Datei hat eine reep_id-Spalte, die im README-Schema fehlt

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung | Nicht leer | Coverage % |
|---|---|---|---|---|
| `reep_id` | str | Reep ID der Person (Join auf people.csv) | 27591 | 100.0 |
| `key_wikidata` | str | Wikidata QID | 24758 | 89.73 |
| `name` | str | Primaername | 24773 | 89.79 |
| `alias` | str | Alternativname/Alias (mehrere Zeilen pro Person moeglich) | 27591 | 100.0 |

#### `data/meta.json`

Signatur: `GET https://raw.githubusercontent.com/withqwerty/reep/main/data/meta.json`

Generierungs-Metadaten. Gelesener Stand: data_version 2026.17, api_version 2.5.0, generated_at 2026-04-20T02:13:18Z, source 'Wikidata SPARQL + custom verified mappings', counts {people 444707, teams 45337, competitions 212, seasons 1200, aliases 27591, custom_ids 398181}

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `data_version` | str | Datenversion (Jahr.Woche, z.B. 2026.17) |
| `api_version` | str | SemVer der API/des Release (2.5.0) |
| `generated_at` | str | ISO-Zeitstempel der CSV-Generierung |
| `source` | str | Datenherkunft |
| `counts` | object | Zeilenzahlen je Datei plus custom_ids (398.181 verifizierte Nicht-Wikidata-Mappings) |

#### `REST GET /search`

Signatur: `GET /search?name=<prefix>&type=player|team|coach|competition|season (RapidAPI the-reep-register)`

Namenssuche mit Prefix-Matching, liefert Entitaeten mit allen Provider-IDs. Default schliesst seasons aus

Probe: nicht getestet. Detail: RapidAPI-Key noetig, fuer SquadVector unnoetig da CSVs frei sind

Keine Spaltentabelle: liefert keinen DataFrame mit Datenspalten (siehe Beschreibung).

#### `REST GET /resolve`

Signatur: `GET /resolve?provider=<provider>&id=<external_id>`

Uebersetzt eine Provider-ID in den vollen Entitaets-Record mit allen anderen IDs

Probe: nicht getestet. Detail: RapidAPI-Key noetig

Keine Spaltentabelle: liefert keinen DataFrame mit Datenspalten (siehe Beschreibung).

#### `REST GET /lookup`

Signatur: `GET /lookup?id=<reep_id|QID>&type=...`

Lookup per Reep-ID oder Wikidata-QID (autodetect, reep_-Prefix vs. Q-Prefix). Ohne type liefert es bei Dual-Rollen alle Records

Probe: nicht getestet. Detail: RapidAPI-Key noetig

Keine Spaltentabelle: liefert keinen DataFrame mit Datenspalten (siehe Beschreibung).

#### `REST GET /stats`

Signatur: `GET /stats`

Live-Zaehlstatistiken der Datenbank (Coverage je Provider)

Probe: nicht getestet. Detail: RapidAPI-Key noetig

Keine Spaltentabelle: liefert keinen DataFrame mit Datenspalten (siehe Beschreibung).

### Bekannte Bugs und Fallstricke

- **Problem:** Incorrect Capology player mappings in v2.5.0: falsche Slug-Zuordnungen (z.B. Bernardo Silva -> benny-silva-37042 statt bernardo-silva-34556, Pape Sarr dem falschen Spieler von 1977 zugeordnet), prominente Spieler wie Salah fehlen. Betrifft key_capology (30.899 Zeilen)
  - **Fix:** offen. Workaround: key_capology nicht blind verwenden, bei Nutzung ueber DOB/Name gegenvalidieren oder Spalte ignorieren
  - Issue: https://github.com/withqwerty/reep/issues/11
- **Problem:** key_sofifa ist nicht die sofifa.com-ID, sondern die FIFA-Verbands-Player-ID (Wikidata P1469). Wer sofifa.com/EA-FC-Daten joinen will, matcht auf die falsche ID
  - **Fix:** offen (Umbenennung vorgeschlagen). Workaround: key_sofifa als FIFA-ID behandeln, fuer sofifa.com-Joins separat ueber Name+DOB matchen
  - Issue: https://github.com/withqwerty/reep/issues/14
- **Problem:** Zwei korrupte name-Felder in people.csv 2026.17: reep_p9aa62ce3 'Yamil yamil' (korrekt: Lamine Yamal) und reep_paac04035 'Zidane Iqball' (korrekt: Zidane Iqbal). In der heruntergeladenen Datei live verifiziert. Korrekte Namen stehen in names.csv als Alias
  - **Fix:** offen. Workaround: beim Laden diese zwei reep_ids patchen oder Namen aus names.csv aufloesen. IDs/DOB der Records sind korrekt
  - Issue: https://github.com/withqwerty/reep/issues/15
- **Problem:** Weekly-Refresh 2026.18 (2026-05-03) wurde am 2026-05-04 revertet, seither kein Daten-Update auf main. Daten sind Stand 2026-04-20 (~11 Wochen alt am 2026-07-10). Der beworbene woechentliche Refresh-Zyklus laeuft aktuell nicht durch
  - **Fix:** kein Fix noetig fuer statisches Mapping, aber vor Nutzung meta.json/generated_at pruefen und Commits beobachten
  - Issue: https://github.com/withqwerty/reep/commits/main/data/people.csv
- **Problem:** README-Zahlen sind veraltet: behauptet ~488K people, ~336 competitions, ~3.8K seasons; tatsaechlich (meta.json und gemessen) 444.707 / 212 / 1.200
  - **Fix:** meta.json statt README als Referenz nehmen
- **Problem:** key_wikidata ist entgegen README nie leer: bei 14.922 Nicht-Wikidata-Entitaeten steht dort die reep_id selbst. Ein naives 'startswith Q'-Filter noetig, wenn man echte QIDs will
  - **Fix:** Workaround: df[df.key_wikidata.str.startswith('Q')] fuer echte Wikidata-Joins

### Hinweise

- Lizenz: CC0 1.0 (Public Domain), da von Wikidata abgeleitet. Fuer akademische Nutzung unkritisch
- Wikidata-Abhaengigkeit: Kern-Mappings kommen per SPARQL aus Wikidata (Property-Liste im README, z.B. P2446 Transfermarkt, P5750 FBref). Qualitaet und Coverage haengen an der Wikidata-Community. Dazu 398.181 'custom verified' IDs (Opta, Impect, Wyscout, SkillCorner, TheSportsDB, API-Football, ESPN, FotMob, Understat, WhoScored, Capology u.a.), DOB-gegatet
- GitHub Releases (v2.0.0 2026-04-05, v2.1.0, v2.2.0, v2.5.0 2026-04-20) haben KEINE Assets. Der einzige CSV-Bezugsweg ist der main-Branch (raw.githubusercontent.com) bzw. 'reep download' aus der CLI
- Fuer SquadVector zentral: fbref+transfermarkt-Kombi-Coverage 89.194 Spieler (22,24% aller Spieler-Records). Das Register enthaelt viele historische/Amateur-Spieler, fuer aktive Top-5-Liga-Spieler ist die effektive Coverage deutlich hoeher
- understat- (0,54%) und whoscored-Coverage (0,56%) sind winzig (je ~2.4K Spieler). Wer Understat-Daten joinen will, sollte reep nur als Teilbruecke nutzen und Rest ueber Name+DOB matchen
- Dual-Rollen-Design beachten: bei Joins ueber key_fbref/key_transfermarkt vorher auf type=='player' filtern, sonst doppelte Matches durch Coach-Records (12.116 fbref-Paare)
- Empfohlener Lade-Code: pd.read_csv(..., dtype=str, keep_default_na=False), da IDs fuehrende Nullen/Slug-Formate haben und leere Strings statt NaN gewollt sind
- Vorbild ist das Chadwick Baseball Bureau Register: self-minted stabile IDs als Backbone, Wikidata-QID nur als eine Provider-Referenz
- Analyse-Rohdaten: /tmp/werkzeug-1000/-mnt-c-dev-wbs-final-project/c8d9e63e-c738-4133-8b05-e8678aa90f18/scratchpad/datenkatalog/reep-download/ (alle CSVs + analysis.json mit Coverage je Spalte)

### Quellen

- https://github.com/withqwerty/reep
- https://github.com/withqwerty/reep/releases/tag/v2.5.0
- https://raw.githubusercontent.com/withqwerty/reep/main/data/meta.json
- https://github.com/withqwerty/reep-cli
- https://rapidapi.com/withqwerty-withqwerty-default/api/the-reep-register
- https://github.com/withqwerty/reep/issues/11
- https://github.com/withqwerty/reep/issues/14
- https://github.com/withqwerty/reep/issues/15

## 12. Ergaenzungsquellen: Open-Meteo (Historical Weather + Geocoding), GDELT DOC 2.0, Google News RSS, kicker RSS, Sportschau RSS

Verifikationsgrad: **live**

### Status und Zugriff

**Status**

5 von 7 Readern live verifiziert am 2026-07-10 (Open-Meteo Geocoding + Archive, Google News RSS, kicker RSS, Sportschau RSS). GDELT DOC 2.0 antwortete durchgehend mit HTTP 429 trotz Backoffs bis 120 s, dort Verifikationsgrad doku (offizielle API-Dokumentation).

**Zugriff**

Alle Quellen: einfache HTTP-GETs ohne Browser, ohne Cookies, ohne Scraping-Framework. Antwortformate: JSON (Open-Meteo, GDELT), RSS/XML (Google News, kicker, Sportschau).

**Auth**

Keine Quelle benoetigt einen API-Key oder Login. Open-Meteo bietet optional kommerzielle Keys (apikey-Parameter, hier irrelevant: nicht-kommerziell/akademisch).

### Rate Limits

Open-Meteo: Fair-Use ohne Key, <10.000 Calls/Tag, <5.000/Stunde, <600/Minute; lange Zeitraeume werden gewichtet (ein Call ueber viele Wochen zaehlt als mehrere Calls). GDELT: max. 1 Request pro 5 s laut Drossel-Text, praktisch aggressive IP-Sperren (429 auch nach 120 s beobachtet), grosszuegig cachen. Google News RSS: undokumentiert, bei hoher Frequenz IP-Throttling/Captcha, max. ~100 Items pro Feed, ToS: nur persoenliche nicht-kommerzielle Nutzung. kicker: kein bekanntes Limit, ttl=5 min als Poll-Untergrenze. Sportschau: kein bekanntes Limit, ttl=90 min als Poll-Untergrenze.

### Ligen-Abdeckung

Out of the box:

- Open-Meteo: global, jede Koordinate, damit alle Ligen/Stadien abgedeckt (Top-5 + deutsche Ligen problemlos)
- GDELT: global, 65 Sprachen, Filter sourcelang:german / sourcecountry:germany fuer deutschen Fokus
- Google News RSS: pro Land/Sprache via hl/gl/ceid (DE:de, GB:en, ES:es, IT:it, FR:fr fuer Top-5-Maerkte)
- kicker RSS: deutscher Fussball komplett (Bundesliga, 2. Bundesliga, 3. Liga, DFB-Pokal) plus Champions/Europa League und Nationalmannschaft
- Sportschau RSS: deutscher Fussball (Bundesliga-Sektion verifiziert), weitere Sektionen nach URL-Muster

**Erweiterbarkeit**

Ligen-Konzept greift nur bei kicker/Sportschau (Feed-Slugs je Wettbewerb, weitere Slugs nach kicker.de-/sportschau.de-Sitestruktur testen). Open-Meteo/GDELT/Google News sind koordinaten- bzw. query-basiert und brauchen keine Liga-Konfiguration.

### Saisontiefe

Open-Meteo Archive: 1940-01-01 bis heute minus ~5 Tage (ERA5), ERA5-Land ab 1950; deckt jede denkbare Saison ab. Fuer die letzten 5 Tage Forecast-API (api.open-meteo.com/v1/forecast) mit past_days=1..92 nutzen. GDELT DOC: Volltextsuche ohne Datumsparameter = rollierende letzte 3 Monate, mit startdatetime/enddatetime zurueck bis 2017-01-01. Google News RSS: praktisch ~30 Tage Tiefe ueber when:/after:-Operatoren, kein echtes Archiv. kicker/Sportschau RSS: nur aktuelle Items (kein Archiv), fuer Historie kontinuierlich pollen und lokal persistieren.

### Reader, Tabellen und Endpoints

#### `open_meteo_geocoding_search`

Signatur: `GET https://geocoding-api.open-meteo.com/v1/search?name=<str>&count=<1-100,def 10>&language=<iso2,def en>&format=<json|protobuf>`

Ortssuche auf GeoNames-Basis. name: min. 1 Zeichen exakt, ab 3 Zeichen fuzzy. Liefert Koordinaten fuer die Historical-Weather-Abfrage (Stadion-Stadt -> lat/lon). Kein Key noetig. Fuer SquadVector: einmalige Geokodierung aller Stadion-Staedte, Ergebnis lokal cachen.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `results[].id` | int | GeoNames-ID des Ortes (stabil, als Cache-Key geeignet) |
| `results[].name` | str | Ortsname in angeforderter Sprache (language=de liefert deutsche Exonyme) |
| `results[].latitude` | float | Breitengrad WGS84 |
| `results[].longitude` | float | Laengengrad WGS84 |
| `results[].elevation` | float | Hoehe ue. NN in Metern |
| `results[].feature_code` | str | GeoNames-Feature-Code, z.B. PPLA3 (Verwaltungssitz), PPLX (Stadtteil); zum Filtern echter Staedte vs. Ortsteile |
| `results[].country_code` | str | ISO-3166-1 alpha-2, z.B. DE |
| `results[].country` | str | Landesname in angeforderter Sprache |
| `results[].country_id` | int | GeoNames-ID des Landes |
| `results[].population` | int | Einwohnerzahl (zum Ranking mehrdeutiger Treffer, groessten nehmen) |
| `results[].postcodes` | list[str] | Postleitzahlen (nur bei manchen Treffern vorhanden) |
| `results[].timezone` | str | IANA-Zeitzone, z.B. Europe/Berlin (direkt fuer Archive-API-Parameter timezone nutzbar) |
| `results[].admin1` | str | 1. Verwaltungsebene, z.B. Bundesland Nordrhein-Westfalen |
| `results[].admin2` | str | 2. Verwaltungsebene, z.B. Regierungsbezirk Arnsberg |
| `results[].admin3` | str | 3. Verwaltungsebene, z.B. Kreisfreie Stadt Dortmund |
| `results[].admin4` | str | 4. Verwaltungsebene, z.B. Gemeinde Dortmund |
| `results[].admin1_id` | int | GeoNames-ID admin1 |
| `results[].admin2_id` | int | GeoNames-ID admin2 |
| `results[].admin3_id` | int | GeoNames-ID admin3 |
| `results[].admin4_id` | int | GeoNames-ID admin4 |
| `generationtime_ms` | float | Serverseitige Verarbeitungszeit |

#### `open_meteo_historical_archive`

Signatur: `GET https://archive-api.open-meteo.com/v1/archive?latitude=<f>&longitude=<f>&start_date=<YYYY-MM-DD>&end_date=<YYYY-MM-DD>&hourly=<csv-var-liste>&daily=<csv-var-liste>&timezone=<IANA|auto>[&temperature_unit=celsius|fahrenheit][&wind_speed_unit=kmh|ms|mph|kn][&precipitation_unit=mm|inch][&models=best_match|era5_seamless|era5|era5_land|ecmwf_ifs|cerra][&cell_selection=land|sea|nearest][&elevation=<f>][&format=json|csv|xlsx|flatbuffers]`

Historisches Reanalyse-Wetter (ERA5 0.25 Grad, ERA5-Land 0.1 Grad, best_match kombiniert). Stunden- und Tageswerte fuer beliebige Koordinaten. latitude/longitude akzeptieren auch Komma-Listen fuer Mehrfach-Orte in einem Call (Antwort wird JSON-Array). Fuer SquadVector: Wetter zum Anstoss-Zeitpunkt je Spiel im Match-Center, Join ueber Stadion-Koordinaten + Kickoff-Stunde. Nur angeforderte Variablen werden geliefert, hourly/daily sind Kommalisten aus dem Spaltenkatalog unten.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `latitude` | float | Tatsaechlich verwendeter Gitterpunkt-Breitengrad (weicht vom Request ab, Gitter ~9-25 km) |
| `longitude` | float | Tatsaechlich verwendeter Gitterpunkt-Laengengrad |
| `elevation` | float | Hoehe des Gitterpunkts in m (fuer Downscaling-Korrektur der Temperatur genutzt) |
| `generationtime_ms` | float | Serverseitige Verarbeitungszeit |
| `utc_offset_seconds` | int | UTC-Offset der angeforderten Zeitzone in Sekunden |
| `timezone` | str | Aufgeloeste IANA-Zeitzone |
| `timezone_abbreviation` | str | Zeitzonen-Kuerzel, z.B. GMT+2 |
| `hourly_units / daily_units` | dict | Einheit je angeforderter Variable, z.B. temperature_2m: Grad C |
| `hourly.time` | list[iso8601] | Stundenstempel in lokaler Zeit (bei timezone-Parameter) oder UTC |
| `daily.time` | list[iso8601] | Tagesstempel |
| `hourly.temperature_2m` | float, Grad C | Lufttemperatur 2 m ueber Grund (Kernvariable Match-Center) |
| `hourly.relative_humidity_2m` | int, % | Relative Luftfeuchte 2 m |
| `hourly.dew_point_2m` | float, Grad C | Taupunkt 2 m |
| `hourly.apparent_temperature` | float, Grad C | Gefuehlte Temperatur (Wind, Feuchte, Strahlung beruecksichtigt) |
| `hourly.pressure_msl` | float, hPa | Luftdruck auf Meereshoehe reduziert |
| `hourly.surface_pressure` | float, hPa | Luftdruck am Boden |
| `hourly.precipitation` | float, mm | Gesamtniederschlag der Stunde: Regen + Schauer + Schnee (Kernvariable Match-Center) |
| `hourly.rain` | float, mm | Nur Regenanteil |
| `hourly.snowfall` | float, cm | Schneefall in cm (mm Wasseraequivalent x ~0.7) |
| `hourly.snow_depth` | float, m | Schneehoehe am Boden |
| `hourly.weather_code` | int, WMO-Code | Wettersymbol-Code: 0 klar, 1-3 Bewoelkung, 45/48 Nebel, 51-57 Niesel, 61-67 Regen, 71-77 Schnee, 80-82 Schauer, 85-86 Schneeschauer, 95-99 Gewitter |
| `hourly.cloud_cover` | int, % | Gesamtbedeckungsgrad |
| `hourly.cloud_cover_low` | int, % | Bedeckung tiefe Wolken bis 3 km |
| `hourly.cloud_cover_mid` | int, % | Bedeckung mittlere Wolken 3-8 km |
| `hourly.cloud_cover_high` | int, % | Bedeckung hohe Wolken ab 8 km |
| `hourly.et0_fao_evapotranspiration` | float, mm | Referenz-Verdunstung FAO-56 (Rasenzustand-Proxy) |
| `hourly.vapour_pressure_deficit` | float, kPa | Dampfdruckdefizit |
| `hourly.wind_speed_10m` | float, km/h | Windgeschwindigkeit 10 m (Kernvariable Match-Center) |
| `hourly.wind_speed_100m` | float, km/h | Windgeschwindigkeit 100 m |
| `hourly.wind_direction_10m` | int, Grad | Windrichtung 10 m (0-360) |
| `hourly.wind_direction_100m` | int, Grad | Windrichtung 100 m |
| `hourly.wind_gusts_10m` | float, km/h | Windboeen 10 m, Maximum der Stunde (Kernvariable: Boeen stoeren lange Baelle/Flanken) |
| `hourly.soil_temperature_0_to_7cm` | float, Grad C | Bodentemperatur 0-7 cm (gefrorener Platz) |
| `hourly.soil_temperature_7_to_28cm` | float, Grad C | Bodentemperatur 7-28 cm |
| `hourly.soil_temperature_28_to_100cm` | float, Grad C | Bodentemperatur 28-100 cm |
| `hourly.soil_temperature_100_to_255cm` | float, Grad C | Bodentemperatur 100-255 cm |
| `hourly.soil_moisture_0_to_7cm` | float, m3/m3 | Bodenfeuchte 0-7 cm (tiefer/nasser Platz) |
| `hourly.soil_moisture_7_to_28cm` | float, m3/m3 | Bodenfeuchte 7-28 cm |
| `hourly.soil_moisture_28_to_100cm` | float, m3/m3 | Bodenfeuchte 28-100 cm |
| `hourly.soil_moisture_100_to_255cm` | float, m3/m3 | Bodenfeuchte 100-255 cm |
| `hourly.is_day` | int 0/1 | Tag/Nacht-Flag am Gitterpunkt |
| `hourly.sunshine_duration` | float, s | Sonnenscheindauer der Stunde |
| `hourly.wet_bulb_temperature_2m` | float, Grad C | Feuchtkugeltemperatur (Hitzebelastungs-Mass) |
| `hourly.cape` | float, J/kg | Konvektive Energie (Gewitterpotenzial) |
| `hourly.lifted_index` | float | Stabilitaetsindex der Atmosphaere |
| `hourly.convective_inhibition` | float, J/kg | Konvektionshemmung |
| `hourly.freezing_level_height` | float, m | Nullgradgrenze |
| `hourly.boundary_layer_height` | float, m | Hoehe der atmosphaerischen Grenzschicht |
| `hourly.total_column_integrated_water_vapour` | float, kg/m2 | Gesamtwasserdampf der Saeule |
| `hourly.shortwave_radiation` | float, W/m2 | Globalstrahlung (Mittel der Vorstunde) |
| `hourly.direct_radiation` | float, W/m2 | Direktstrahlung horizontal |
| `hourly.diffuse_radiation` | float, W/m2 | Diffusstrahlung |
| `hourly.direct_normal_irradiance` | float, W/m2 | Direktstrahlung senkrecht zur Sonne (DNI) |
| `hourly.global_tilted_irradiance` | float, W/m2 | Strahlung auf geneigte Flaeche (Parameter tilt/azimuth) |
| `hourly.terrestrial_radiation` | float, W/m2 | Extraterrestrische Strahlung (theoretisches Maximum) |
| `daily.weather_code` | int, WMO-Code | Schwerster Wettercode des Tages |
| `daily.temperature_2m_max` | float, Grad C | Tagesmaximum Lufttemperatur |
| `daily.temperature_2m_min` | float, Grad C | Tagesminimum Lufttemperatur |
| `daily.temperature_2m_mean` | float, Grad C | Tagesmittel Lufttemperatur |
| `daily.apparent_temperature_max` | float, Grad C | Max. gefuehlte Temperatur |
| `daily.apparent_temperature_min` | float, Grad C | Min. gefuehlte Temperatur |
| `daily.apparent_temperature_mean` | float, Grad C | Mittlere gefuehlte Temperatur |
| `daily.sunrise` | iso8601 | Sonnenaufgang lokal |
| `daily.sunset` | iso8601 | Sonnenuntergang lokal |
| `daily.daylight_duration` | float, s | Tageslichtdauer |
| `daily.sunshine_duration` | float, s | Sonnenscheindauer des Tages |
| `daily.precipitation_sum` | float, mm | Niederschlagssumme des Tages |
| `daily.rain_sum` | float, mm | Regensumme |
| `daily.snowfall_sum` | float, cm | Schneefallsumme |
| `daily.precipitation_hours` | float, h | Anzahl Stunden mit Niederschlag |
| `daily.wind_speed_10m_max` | float, km/h | Max. Windgeschwindigkeit des Tages |
| `daily.wind_gusts_10m_max` | float, km/h | Max. Windboee des Tages |
| `daily.wind_direction_10m_dominant` | int, Grad | Dominante Windrichtung |
| `daily.shortwave_radiation_sum` | float, MJ/m2 | Strahlungssumme |
| `daily.et0_fao_evapotranspiration` | float, mm | Referenz-Verdunstung des Tages |

#### `gdelt_doc_artlist`

Signatur: `GET https://api.gdeltproject.org/api/v2/doc/doc?query=<q>&mode=artlist&format=json[&maxrecords=<1-250,def 75>][&timespan=<Nmin|Nh|Nd|Nw|Nm>][&startdatetime=<YYYYMMDDHHMMSS>][&enddatetime=<YYYYMMDDHHMMSS>][&sort=datedesc|dateasc|tonedesc|toneasc|hybridrel]`

Volltextsuche ueber weltweite Online-Nachrichten (65 Sprachen, maschinell uebersetzt indexiert). query-Operatoren: "exakte Phrase", (a OR b) in Klammern mit grossem OR, -ausschluss, domain:spiegel.de, domainis: (exakte Domain), sourcelang:german (Sprachname oder 3-Buchstaben-Code), sourcecountry:germany (FIPS-Name/Code), theme:<GKG-Theme>, tone:<n / tone:>n (Sentiment-Filter, Skala ca. -100..+100, praktisch -10..+10), toneabs:>n, near:N "wort1 wort2", repeat:N "wort". Ohne Datumsparameter werden die letzten 3 Monate durchsucht (Default-Fenster), timespan verschiebt/verkuerzt dieses rollierende Fenster, startdatetime/enddatetime erlauben historische Abfragen zurueck bis 2017-01-01. Fuer SquadVector: Medienecho-Signal je Spieler (Artikelvolumen, Quellenland, Sprache) als NLP-Rohmaterial.

Probe: fehler. Detail: HTTP 429 bei 4 Versuchen ueber ~4 Minuten (Backoffs 8 s, 40 s, 120 s), Drossel-Text verlangt max. 1 Request pro 5 s. Vermutlich IP-weite Sperre der (WSL-/Cloud-)Absender-IP mit deutlich laengerem Fenster. Feldliste daher aus offizieller Doku (Verifikationsgrad doku). Workaround: Requests auf 1 pro >=5 s drosseln, bei 429 exponentiell >=5 min backoff, Ergebnisse lokal cachen.

| Spalte | Typ | Bedeutung |
|---|---|---|
| `articles[].url` | str | Artikel-URL (Desktop) |
| `articles[].url_mobile` | str | Mobile URL, oft leer |
| `articles[].title` | str | Artikel-Titel in Originalsprache |
| `articles[].seendate` | str YYYYMMDDTHHMMSSZ | Zeitpunkt, zu dem GDELT den Artikel erstmals gesehen hat (UTC, 15-min-Aufloesung) |
| `articles[].socialimage` | str | Social-Sharing-Bild-URL, oft leer |
| `articles[].domain` | str | Quell-Domain, z.B. kicker.de |
| `articles[].language` | str | Quellsprache, z.B. German |
| `articles[].sourcecountry` | str | Quellenland, z.B. Germany |

#### `gdelt_doc_timeline_tonechart`

Signatur: `GET https://api.gdeltproject.org/api/v2/doc/doc?query=<q>&mode=<timelinevol|timelinevolraw|timelinevolinfo|timelinetone|timelinelang|timelinesourcecountry|tonechart>&format=json[&timelinesmooth=<1-30>][&timespan=...][&startdatetime=...&enddatetime=...][&timezoom=yes]`

Aggregierte Modi derselben Suche: timelinevol = Anteil der Berichterstattung ueber die Zeit (Volume Intensity in %), timelinevolraw = absolute Artikelzahlen plus Norm-Gesamtmenge, timelinetone = mittlerer Sentiment-Ton ueber die Zeit, timelinelang/timelinesourcecountry = Volumen aufgeschluesselt nach Sprache bzw. Land (mehrere Serien), tonechart = Histogramm der Artikel nach Ton-Bins mit Beispielartikeln. Weitere Modi (artgallery, imagecollage*, wordcloudimagetags, wordcloudimagewebtags) sind bild-/HTML-orientiert und fuer SquadVector irrelevant. format=csv fuer alle Modi verfuegbar, format=rss nur fuer artlist. Fuer SquadVector: Hype-Kurve je Spieler (Volumen + Ton) als Zeitreihen-Feature ohne eigenes Artikel-Scraping.

Probe: nicht getestet. Detail: Gleiche 429-Drossel wie artlist, siehe dort.

| Spalte | Typ | Bedeutung |
|---|---|---|
| `timeline[].series` | str | Serienname (bei timelinelang/timelinesourcecountry je Sprache/Land eine Serie, sonst eine Serie) |
| `timeline[].data[].date` | str YYYYMMDDTHHMMSSZ | Zeitstempel des Datenpunkts (Aufloesung je nach Fensterbreite, min. 15 min) |
| `timeline[].data[].value` | float | Volume Intensity in % (timelinevol), Artikelanzahl (timelinevolraw) oder Durchschnittston (timelinetone) |
| `timeline[].data[].norm` | int | Nur timelinevolraw: Gesamtzahl aller von GDELT gesehenen Artikel im Intervall (Nenner) |
| `tonechart[].bin` | int | Ton-Bin (gerundeter Sentiment-Wert, negativ = negativ) |
| `tonechart[].count` | int | Artikelanzahl im Bin |
| `tonechart[].toparts[]` | list[{title,url}] | Beispielartikel des Bins |

#### `google_news_rss_search`

Signatur: `GET https://news.google.com/rss/search?q=<urlencodierte Suche>&hl=de&gl=DE&ceid=DE:de  |  Top-News: /rss?hl=de&gl=DE&ceid=DE:de  |  Themen-Feed: /rss/headlines/section/topic/SPORTS?hl=de&gl=DE&ceid=DE:de`

Undokumentierter, aber stabiler RSS-Endpoint der Google-News-Suche. Spielername-Suche: q=%22Jamal+Musiala%22 (Phrase in Anfuehrungszeichen). Query-Operatoren: "phrase", OR, -ausschluss, intitle:, allintitle:, site:kicker.de, source:, when:1h|1d|7d|1y (Zeitfenster), after:YYYY-MM-DD, before:YYYY-MM-DD. hl (Sprache), gl (Land) und ceid (Land:Sprache) muessen konsistent sein, sonst englische Ergebnisse. Max. ~100 Items pro Feed, kein Key. Fuer SquadVector: aktuelles News-Signal je Spieler (Headline + Quelle + Zeit) fuers NLP-Sentiment, Abfrage je beobachtetem Spieler 1-2x taeglich reicht.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `channel.generator` | str | NFE/5.0 (Google-Backend) |
| `channel.title` | str | Suchbegriff + ' - Google News' |
| `channel.link` | str | Aequivalente Web-Such-URL |
| `channel.language` | str | Feed-Sprache aus hl, z.B. de |
| `channel.webMaster` | str | news-webmaster@google.com |
| `channel.copyright` | str | Nutzungsbedingung: nur persoenliche, nicht-kommerzielle Feed-Reader-Nutzung (live bestaetigt) |
| `channel.lastBuildDate` | str RFC822 | Feed-Erstellungszeit |
| `channel.image` | obj | Google-News-Logo (title, url, link, height, width) |
| `item.title` | str | Headline mit angehaengtem ' - Quellenname' (Suffix vor NLP abschneiden) |
| `item.link` | str | Google-Redirect-URL news.google.com/rss/articles/<base64-token>?oc=5, NICHT die Publisher-URL |
| `item.guid` | str, isPermaLink=false | Base64-Token als eindeutige ID (Dedupe-Key) |
| `item.pubDate` | str RFC822 GMT | Publikationszeitpunkt laut Google |
| `item.description` | str HTML | HTML-Snippet: Anker auf Redirect-URL + Quellenname in font-Tag, kein echter Teaser-Text |
| `item.source` | str | Publisher-Name, z.B. SPOX, kicker |
| `item.source@url` | str attr | Publisher-Basis-URL, z.B. https://www.spox.com (einzige direkte Publisher-Info im Feed) |

#### `kicker_rss`

Signatur: `GET https://newsfeed.kicker.de/news/<slug>  (slugs live verifiziert: aktuell, bundesliga, 2-bundesliga, 3-liga, dfb-pokal, champions-league, europa-league, nationalmannschaft)`

Offizielle kicker-RSS-Feeds je Rubrik, Slug entspricht dem kicker.de-Sektions-Slug (weitere Rubriken wie regionalliga oder frauen-bundesliga nach demselben Muster testen). Alte Slugs leiten per 301 auf neue um (2bundesliga -> 2-bundesliga, nationalelf -> nationalmannschaft), Redirects folgen. ttl=5 Minuten, sehr aktuell. Kein Key, kein sichtbares Rate Limit, trotzdem hoeflich pollen (>=5 min Abstand passend zum ttl). Fuer SquadVector die wertvollste deutsche NLP-Quelle: die category-Tags enthalten Vereins- UND Spielernamen, damit ist Entity-Matching ohne eigene NER moeglich.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `channel.ttl` | int | Cache-Empfehlung in Minuten (5) |
| `channel.copyright` | str | Olympia Verlag GmbH |
| `channel.author` | str | kicker |
| `channel.lastBuildDate` | str RFC822 GMT | Feed-Erstellung |
| `channel.pubDate` | str RFC822 GMT | Juengster Artikel |
| `channel.title` | str | z.B. 'kicker Bundesliga News' |
| `channel.description` | str | Feed-Beschreibung |
| `channel.link` | str | Rubrik-Startseite auf kicker.de |
| `channel.language` | str | de-de |
| `channel.image` | obj | kicker-Logo (url, title, link, width, height) |
| `channel.category` | str | Rubrikname, z.B. 'Alle News' |
| `item.title` | str | Headline |
| `item.link` | str | Direkte Artikel-URL auf kicker.de mit #omrss-Tracking-Anker (Anker fuer Dedupe strippen) |
| `item.description` | str | Teaser-Text (echter Inhalt, fuer Sentiment nutzbar) |
| `item.content:encoded` | str CDATA | Identisch mit description (kein Volltext) |
| `item.category` | list[str] | Mehrfach: Wettbewerb, Sportart, Vereine und Spielernamen als Tags, z.B. 'Bundesliga','Werder Bremen','Gruell' (Entity-Matching!) |
| `item.guid` | str, isPermaLink=true | Artikel-URL als eindeutige ID |
| `item.pubDate` | str RFC822 GMT | Publikationszeitpunkt |

#### `sportschau_rss`

Signatur: `GET https://www.sportschau.de/<sektion>/index~rss2.xml  (live verifiziert: index~rss2.xml (alles), fussball/index~rss2.xml, fussball/bundesliga/index~rss2.xml)`

ARD-Standard-Muster: an praktisch jede Sektions-URL laesst sich index~rss2.xml anhaengen (z.B. auch fussball/zweite-bundesliga/, fussball/championsleague/ nach Site-Struktur). ttl=90 Minuten, oeffentlich-rechtlich, keine Auth, kein bekanntes Limit. Fuer SquadVector: zweite deutsche News-Quelle zur Absicherung des NLP-Signals (neutralerer Ton als Boulevard), aber ohne Entity-Tags: Spieler-Zuordnung muss ueber Titel/Description-Matching laufen.

Probe: ok (live ausgefuehrt bzw. gegen echte Daten verifiziert).

| Spalte | Typ | Bedeutung |
|---|---|---|
| `channel.title` | str | Sektionstitel |
| `channel.link` | str | Sektions-URL |
| `channel.description` | str | Feed-Beschreibung |
| `channel.language` | str | de |
| `channel.copyright` | str | WDR \| sportschau.de |
| `channel.lastBuildDate` | str RFC822 +0200 | Feed-Erstellung (lokale Zeit mit Offset) |
| `channel.pubDate` | str RFC822 +0200 | Juengster Artikel |
| `channel.docs` | str | RSS-Spec-Link |
| `channel.ttl` | int | Cache-Empfehlung in Minuten (90) |
| `channel.dc:publisher` | str | sportschau.de |
| `channel.dc:language` | str | de |
| `channel.dc:rights` | str | WDR \| sportschau.de |
| `channel.dc:date` | str ISO8601 UTC | Dublin-Core-Datum |
| `channel.dc:source` | str | sportschau.de |
| `item.title` | str | Headline |
| `item.link` | str | Direkte Artikel-URL auf sportschau.de |
| `item.description` | str | Teaser-Text (echter Inhalt, fuer Sentiment nutzbar) |
| `item.pubDate` | str RFC822 +0200 | Publikationszeitpunkt |
| `item.guid` | str UUID | Eindeutige ID, kein Permalink |

### Bekannte Bugs und Fallstricke

- **Problem:** GDELT liefert HTTP 429 weit ueber das dokumentierte 5-Sekunden-Fenster hinaus, besonders von Cloud-/Shared-IPs.
  - **Fix:** Max. 1 Request pro >=5 s, bei 429 exponentieller Backoff ab 5 min, Ergebnisse aggressiv lokal cachen (Antworten sind ohnehin 15-min-granular). Fuer Massenabfragen ngrams-Dataset statt DOC-API.
  - Issue: https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/
- **Problem:** Google-News-RSS item.link ist eine Redirect-URL (news.google.com/rss/articles/<token>), die direkte Base64-Dekodierung zur Publisher-URL brach Mitte 2023 (neues Token-Format).
  - **Fix:** Paket googlenewsdecoder nutzen (dekodiert via internem batchexecute-Call) oder auf die Publisher-URL verzichten: source@url + title reichen fuer das NLP-Signal.
  - Issue: https://github.com/SSujitX/google-news-url-decoder
- **Problem:** Google-News-RSS item.title endet auf ' - Quellenname', verfaelscht Sentiment/NER.
  - **Fix:** Suffix am letzten ' - ' abschneiden bzw. gegen item.source matchen.
- **Problem:** Google News liefert englische/leere Ergebnisse, wenn hl, gl und ceid nicht konsistent sind.
  - **Fix:** Immer als Tripel setzen: hl=de&gl=DE&ceid=DE:de (bzw. en-GB/GB/GB:en usw.).
- **Problem:** Open-Meteo snappt Koordinaten auf den Gitterpunkt (ERA5 ~25 km, ERA5-Land ~10 km); zurueckgegebene lat/lon weichen vom Stadion ab.
  - **Fix:** Fuer Stadtwetter irrelevant, zurueckgegebene latitude/longitude/elevation mitloggen. cell_selection=land verhindert Meereszellen bei Kuestenstaedten.
  - Issue: https://open-meteo.com/en/docs/historical-weather-api
- **Problem:** Open-Meteo Archive hat ~5 Tage Verzoegerung, sehr frische Spiele fehlen.
  - **Fix:** Fuer Spiele der letzten Tage Forecast-API mit past_days nutzen (gleiche Variablennamen), spaeter durch Archive-Werte ersetzen.
- **Problem:** kicker-Feed-Slugs aendern sich mit der Site-Struktur (301 beobachtet: 2bundesliga -> 2-bundesliga, nationalelf -> nationalmannschaft).
  - **Fix:** HTTP-Client mit follow_redirects betreiben und finale URL persistieren.
- **Problem:** kicker content:encoded ist nur der Teaser, kein Volltext; Sportschau ebenso nur description.
  - **Fix:** Fuer Volltext-NLP muesste der Artikel selbst geladen werden (rechtlich heikel); Teaser + Headline + kicker-category-Tags reichen fuer das geplante Sentiment-Signal.

### Hinweise

- Rollenverteilung im Projekt: Open-Meteo = Wetter-Kontext im Match-Center (Join Stadionkoordinaten x Kickoff-Stunde auf hourly-Werte); GDELT = Volumen-/Ton-Zeitreihen je Spieler (Hype-Kurve); Google News RSS = aktuelle Headlines je Spieler fuers Sentiment; kicker/Sportschau RSS = deutschsprachiges Grundrauschen mit (kicker) fertigen Entity-Tags.
- Empfohlener Kern-Variablensatz Match-Center: temperature_2m, apparent_temperature, precipitation, rain, snowfall, weather_code, wind_speed_10m, wind_gusts_10m, wind_direction_10m, relative_humidity_2m, cloud_cover, surface_pressure (alle live verifiziert).
- Open-Meteo: timezone=auto oder IANA-Zone setzen, damit hourly.time in Stadion-Lokalzeit kommt und der Kickoff-Join ohne Offset-Rechnung klappt.
- Open-Meteo Solar-Variablen haben zusaetzlich *_instant-Varianten (Momentanwert statt Stundenmittel), fuer das Projekt unnoetig.
- Open-Meteo Batch: latitude=51.49,48.22&longitude=7.45,11.62 holt mehrere Stadien in einem Call (zaehlt entsprechend mehrfach ins Kontingent).
- GDELT sort=hybridrel kombiniert Relevanz und Aktualitaet, Default ist Relevanz; fuer Zeitreihen-Konsistenz datedesc verwenden.
- GDELT-Antworten sind 15-Minuten-granular (Update-Zyklus), haeufigeres Pollen bringt nichts.
- Google News: als Dedupe-Key item.guid verwenden, pubDate ist GMT.
- Alle RSS-Quellen mit feedparser (falls im venv) oder xml.etree parsen, ETag/Last-Modified-Header respektieren wo vorhanden.
- Rechtlicher Rahmen: rein akademisch/nicht-kommerziell und lokal; Google-News-ToS (personal use) und kicker-Copyright damit vertretbar, keine Volltexte speichern, nur Headlines/Teaser/Metadaten.

### Quellen

- https://open-meteo.com/en/docs/historical-weather-api
- https://open-meteo.com/en/docs/geocoding-api
- https://open-meteo.com/en/terms
- https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/
- https://api.gdeltproject.org/api/v2/doc/doc
- https://news.google.com/rss/search?q=%22Jamal+Musiala%22&hl=de&gl=DE&ceid=DE:de
- https://github.com/SSujitX/google-news-url-decoder
- https://newsfeed.kicker.de/news/aktuell
- https://www.sportschau.de/index~rss2.xml

## Quellenuebergreifende Hinweise

### ID-Mapping via reep

- reep ist das zentrale Entitaeten-Register: `reep_id` als stabiler Primaerschluessel, daneben Provider-IDs als Spalten (`key_transfermarkt` 46,74 %, `key_fbref` 26,17 %, `key_sofascore` 18,85 %, `key_opta` 11,36 %, `key_espn` 5,08 %). Die Kombi-Coverage fbref+transfermarkt liegt bei 89.194 Spielern (22,24 % aller Spieler-Records). Das Register enthaelt viele historische und Amateur-Spieler, fuer aktive Top-5-Liga-Spieler ist die effektive Coverage deutlich hoeher.
- Vor Joins ueber `key_fbref` oder `key_transfermarkt` auf `type == 'player'` filtern, sonst entstehen doppelte Matches durch Coach-Records (12.116 fbref-Paare).
- Laden immer mit `pd.read_csv(..., dtype=str, keep_default_na=False)`: IDs haben fuehrende Nullen und Slug-Formate, leere Strings statt NaN sind gewollt.
- Understat- (0,54 %) und WhoScored-Coverage (0,56 %) sind winzig. Fuer diese Quellen reep nur als Teilbruecke nutzen und den Rest ueber Name plus Geburtsdatum matchen.

### Join-Strategien

- Spiele: der soccerdata-`game`-Index (`YYYY-MM-DD Heim-Gast`) ist quer ueber FBref, ESPN, Understat, WhoScored, Sofascore und MatchHistory einheitlich und damit der primaere Join-Schluessel auf Spielebene.
- Teams: Teamnamen aller soccerdata-Reader werden ueber `~/soccerdata/config/teamname_replacements.json` normalisiert. Diese Datei aktiv pflegen, besonders wenn Ligen per `league_dict.json` ergaenzt werden.
- Ligen: eigene Liga-IDs quellenuebergreifend einheitlich in `~/soccerdata/config/league_dict.json` definieren (pro Quelle der jeweilige Slug bzw. Wettbewerbsname, Details je Quelle oben).
- Spieler: erst reep (`key_fbref` gegen FBref, `key_transfermarkt` gegen die Transfermarkt-`player_id`, `key_sofascore` gegen Sofascore), Rest ueber Name plus Geburtsdatum. Transfermarkt-`player_id` und transfermarkt-api verwenden dieselben numerischen IDs.
- Wetter: Open-Meteo ueber Stadion-Koordinaten (Geocoding-Endpoint) plus Anstosszeit aus dem Spielplan joinen. ESPN und FBref liefern UTC- bzw. Lokalzeiten, Zeitzonen beim Join beachten.
- ClubElo joint nur ueber den normalisierten Teamnamen und das Datum (Gueltigkeitsintervall from/to), es gibt dort keine Spiel- oder Spieler-IDs.

### Caching

- soccerdata cached alle Quellen unter `~/soccerdata/data/<Quelle>/` (ClubElo, ESPN, FBref, MatchHistory, SoFIFA, Sofascore, Understat, WhoScored). Steuerung: Env-Variablen `SOCCERDATA_DIR` und `SOCCERDATA_MAXAGE`, Konstruktor-Parameter `no_cache`, `no_store`, `data_dir`, Methoden-Parameter `force_cache`. Ohne `SOCCERDATA_MAXAGE` verfaellt der Cache nie, laufende Saisons umgehen ihn automatisch.
- Der Cache ist die wichtigste Hoeflichkeitsmassnahme gegenueber allen gescrapten Quellen. Historische Saisons genau einmal laden und dauerhaft behalten.
- statsbombpy installiert beim Import global requests_cache (SQLite im tempdir, TTL 600 s). Fuer Bulk-Downloads Open Data besser einmal lokal spiegeln.
- Eigene Downloads (Kaggle-Dataset, R2-DuckDB, reep-CSVs) versioniert im Projekt ablegen, sie sind die Reproduzierbarkeits-Basis.

### Was NICHT geht

- FBref hat seit dem 2026-01-20 alle Opta/StatsPerform-Advanced-Stats verloren: kein xG, npxG, xAG, keine Progression-, Pass- oder Duell-Detailtabellen mehr. xG kommt stattdessen aus Understat, Sofascore oder StatsBomb Open Data.
- ESPN `read_schedule` enthaelt keine Ergebnisse und Tore, nur Paarungen, Termine und IDs. Pokal-Wettbewerbe und Kalenderjahr-Ligen (MLS, Brasilien) crashen `read_schedule`.
- StatsBomb Open Data enthaelt keine komplette Bundesliga-Saison: beide Bundesliga-Saisons decken nur Bayer Leverkusen ab (je 34 Spiele). Komplette Herrenliga-Saisons gibt es nur fuer PL, La Liga, Serie A (je 380) und Ligue 1 (377) in 2015/16.
- Keine deutsche 2. Bundesliga oder 3. Liga out of the box bei den soccerdata-Readern. Erweiterung per `league_dict.json` ist je Quelle unterschiedlich moeglich (FBref und ESPN verifiziert, Understat gar nicht: dort existieren nur 6 Ligen). Transfermarkt deckt 2./3. Bundesliga ueber die Datasets bzw. competition_id L2/L3 ab.
- Understat: nur 6 Ligen (Big 5 plus RFPL), nichts vor 2014/15, Datacenter-IPs werden von Cloudflare geblockt.
- ClubElo liefert keine Spielerdaten und laeuft nur ueber HTTP (Port 443 verweigert die Verbindung).
- MatchHistory: der fruehere 503-Block traf nur den tls_requests-TLS-Fingerprint (kein Cloudflare, UA egal). Seit Fork-Pin 1e62271 laedt der Reader direkt ueber plain requests.
- GDELT DOC 2.0 antwortete von dieser IP durchgehend mit HTTP 429, dort ist nur der Doku-Stand dokumentiert.
- transfermarkt-datasets: die Scrape-Pipeline ist seit 2026-06-26/30 teilweise rot, der Datenstand 2026-06-28 kann veralten. Die gehostete transfermarkt-api-Instanz ist nur zum Testen gedacht (2 Requests pro 3 Sekunden), fuer Volumen selbst hosten.
- FBref niemals parallelisieren (eine Reader-Instanz, 7 s Sleep pro Request), sonst droht die 24-Stunden-Sperre. Sofascore und WhoScored haben ToS-Graubereiche und Blocking-Risiko, Volumen minimal halten.
- StatsBomb Open Data ist nicht-kommerziell lizenziert (Attribution noetig), kein Re-Hosting als eigenes Datenprodukt.
