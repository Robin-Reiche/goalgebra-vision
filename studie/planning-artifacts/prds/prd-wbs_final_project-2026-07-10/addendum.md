# PRD-Addendum: Goalgebra

Technische Tiefe und Entscheidungskontext, die nicht in die PRD gehören, aber für Architektur und UX-Design gebraucht werden.

## Technologie-Arbeitsstand (aus dem Brief, für die Architektur)

- Backend: FastAPI (Python). Scraper, Datenbereinigung, ID-Mapping, Feature Engineering, ML-Modelle, alles als API.
- Frontend: React mit Next.js, TypeScript, Tailwind CSS, shadcn/ui. Interaktive Charts: Radar, Linien und Balken über Recharts; Heatmaps und Pitch über D3-Scales plus Canvas; kein statisches mplsoccer im Frontend.
- Umgebung: WSL2, venv unter `/mnt/c/dev/wbs_final_project/.venv` (Python 3.11), soccerdata als git-Install (Fix #944), Chrome unter `/usr/bin/google-chrome`. Achtung: /mnt/c ist ein langsames 9p-Dateisystem, parallele Paket-Installationen brechen Imports.
- SPADL-Konvertierung (socceraction) ist inkompatibel mit numpy 2/pandas 3 und braucht ein Zweit-venv, falls genutzt.

## Datenpfade je Feature (Kurzreferenz, kanonisch: docs/daten-katalog.md)

- Spielübersicht/Spieldetail: Sofascore Raw-API (incidents, statistics, lineups inkl. predicted, graph für Momentum, ab ~2015/16 Big-5), Fallbacks ESPN (Lineups ohne Browser) und FBref (Events, Lineups). Wetter: Open-Meteo Archive (historische Spiele) und Open-Meteo Forecast-API (anstehende Spiele) plus Geocoding, sehr stabil.
- Ergebnisse und Quoten: football-data.co.uk ab 1993/94, 22 Divisionen inkl. 2. Bundesliga, Quoten als Vorhersage-Benchmark. ClubElo als Stärkemaß ab 1939.
- Spieler-Leistung: FBref klassische Stats (seit 01/2026 ohne Opta-Advanced), Understat xG-Familie (Big-5 ab 2014/15), Sofascore Saison-Leaderboards (110 Stat-Keys, fragil), SoFIFA 36 EA-Scores als Fähigkeits-Proxy.
- Marktwert/Bio/Transfers: transfermarkt-datasets (CC0, 48.380 Spieler, 175.043 Transfers, Marktwert 85,8 Prozent gefüllt), tagesaktuell via transfermarkt-api (self-hosted). Achtung: transfermarkt-datasets deckt nur erste Ligen ab. Für 2. Bundesliga und 3. Liga (UJ-2!) läuft Marktwert/Bio daher über die transfermarkt-api (L2/L3, Kader-Scrape je Saison), ein eigener Beschaffungspfad mit eigenem Aufwand.
- Heatmaps: Primärpfad Sofascore (Saison: 1 Request pro Spieler, Endpoint zuerst in der Inventur verproben, er ist bislang nur doku-verifiziert). Fallback (FR-21): eigener Dichte-Render aus Roh-Eventdaten als Tiefen-Pfad für ausgewählte Fokus-Spieler, Quellen WhoScored (fragil, 10 bis 15s pro Spiel) oder StatsBomb (nur abgedeckte Wettbewerbe). Nicht flächendeckend, unterhalb Big-5 ist die Lücke der Normalfall. Shotmaps: Understat (stabil, Mapping-Bug Head/Penalty beachten) und Sofascore.
- ID-Mapping: reep (444.707 Personen, Coverage transfermarkt 46,7 / fbref 26,2 / understat 0,54 Prozent), dazu RapidFuzz-Fallback auf Name und Geburtsdatum (93,4 Prozent gefüllt). Teams praktisch nur über Namens-Normalisierung und Spiel-Index-Join.
- News: kicker RSS (category-Tags mit Spielernamen, wertvollste Quelle), Google News RSS, Sportschau RSS.
- CV-Videoanalyse: eigene Pipeline (YOLO-Klasse Detektion, Team-Zuordnung über Trikotfarbe, Tracking, Homographie), Referenz-Repos und Rechtslage in docs/datengrundlage-und-rechtslage.md.

## Modell-Ansätze (Arbeitsstand für die Architektur, keine Festlegung)

- Rollen-Clustering: per-90-Features je Positionsgruppe, Standardisierung, PCA, k-means/GMM, Rollennamen manuell kuratiert. Similar-Player: Cosine/kNN im selben Feature-Raum als Basis. Dazu eine Deep-Learning-Variante jenseits der CV, weil der Brief ML/DL verspricht: gelernte Spieler-Embeddings (z.B. Autoencoder auf per-90-Profilen), im Modell-Report gegen die PCA/kNN-Basis verglichen.
- SV-Rating: positionsspezifischer gewichteter z-Score-Komposit je 90 Minuten (v1, Rollen-Verfeinerung als Ausbaustufe nach dem Rollen-Clustering), Validierung per Spearman gegen Sofascore/WhoScored-Ratings.
- 1X2: kalibrierte Klassifikation (z.B. Gradient Boosting) plus Torraten-Modell (Poisson/Dixon-Coles) für das vorhergesagte Ergebnis, Features: Form, Elo, xG-Trends, Heimvorteil, Wetter. Benchmarks: Heimvorteil-Baseline, Elo-only, Buchmacherquoten.
- Voraussichtliche Aufstellung: Die Basis-Klassifikation je Kaderspieler (startet ja/nein) nutzt historische Aufstellungen und Minuten, Ground Truth `game_lineups`, und bleibt kontextfrei. Nur ein grober, separat bestätigter Verfügbarkeitsstatus darf eine eigene, versionierte Modellfassung anreichern. Verletzungsgründe und gesundheitliche Klartexte werden weder persistiert noch als Feature verwendet.
- Transfererfolg: Regression auf Einsatzminuten-Anteil der Folgesaison, Kovariaten Alter, Position, Liga-Differenz (Elo), Ausland/Sprachraum, Marktwert-Dynamik. Temporaler Split, Leihen getrennt.
- Spieler-Forecast: Vorhersage als Verteilung (z.B. Quantil-Regression oder NGBoost-artig) gegen die Baseline Saisonmittel.

## Abgelehnte Alternativen und Begründungen

- Streamlit als Frontend: abgelehnt, SaaS-Anspruch nicht erfüllbar.
- Login/Accounts in v1: verschoben, der lokale Einzelnutzer braucht sie nicht.
- GDELT als News-Rückgrat: verworfen wegen 429-Blocks, stattdessen RSS-Polling.
- Festlegung auf FBref-historisch plus Understat als alleinige Analytics-Basis: verworfen zugunsten eines Multi-Source-Ansatzes mit Coverage-Entscheid in der Inventur.
- Historischer FBref-Advanced-Dump (Kaggle, Stand vor 01/2026): im Review vom 2026-07-10 endgültig abgelehnt, xG und Advanced-Metriken kommen aus den lebenden Quellen.
- Export-Funktionen (PDF, CSV, Druckansichten): im Review vom 2026-07-10 gestrichen, nicht geplant.
- Eigene Event-Momentum-Berechnung als Primärquelle: verworfen. Verbindliche Kaskade ist unverändertes Sofascore-Quell-Momentum, danach Gefahren-Momentum aus Schüssen mit xG, danach aus Schusszeitpunkten ohne xG und schließlich keine Anzeige ohne Datenbasis. Tore, Karten und Wechsel sind Marker, keine Impulse; die alte Event-Formel bleibt entfernt.

## UX-Vorbilder-Digest (für den UX-Workflow)

- Sofascore Startseite: Datum-Navigation mit Wochentabs, Status-Filter (All/Live/Finished/Upcoming), Liga-Gruppierung mit Headern, Zeile: Zeit/Minute, Teams, Score, Favoriten-Stern.
- Sofascore Match-Detail: Tabs Overview/Statistics/Lineups/H2H/Standings, Header mit Score und Venue, Overview mit Timeline, Attack-Momentum, Kern-Stats, besten Spielern, Team-Form. Tabs variieren mit Match-Status.
- Sofascore Spieler-Profil: Info-Block (Nationalität, Alter, Position, Größe, Fuß, Marktwert), Tabs Overview/Season/Matches, Pentagon-Attribut-Grafik, Rating-Verlauf monatlich, Saison-Heatmap, Transferhistorie.
- Partnerfirma: Livescore-Layout plus Scouting-Layer (Compare, Scout-Panel, Watchlists, Leaderboards). Watchlists sind ein naheliegendes v2-Feature, bewusst nicht in v1.
- Forebet: dichte Vorhersage-Tabelle (1X2-Prozente, markierter Tipp, Correct Score, Ø Tore, Wetter-Icon, Quote), nach Abpfiff Treffer-Farbcodierung, Detailseite als Begründung (Form gewichtet, H2H, Tabellenstand).

## Betriebs-Realität (für Architektur-NFRs)

- FBref: 1 Bundesliga-Saison Match-Details ~36 Minuten Scrape-Zeit. Volumen-Planung nötig, der historische Scrape läuft genau einmal.
- Sofascore: Saison-Heatmap 1 Request pro Spieler (Big-5-Saison ~3000 Spieler), Liga-Leaderboards paginiert. Coverage-Flags je Spiel vorab prüfen (hasXg, hasEventPlayerHeatMap).
- WhoScored: Erstrequest ~117s (Incapsula-Warmup), danach 10 bis 15s pro Spiel. Nur gezielt einsetzen.
- StatsBomb bulk: Repo-Clone (~5 GB) statt HTTP-Einzelabrufe.
- Snapshot-Speicher: transfermarkt ~218 MB, StatsBomb ~5 GB, soccerdata-Cache wächst mit Scrape-Umfang. Lokalen Plattenplatz einplanen.
