# Addendum: SquadVector

Dieses Addendum bündelt die Details, die für den Brief zu tief gehen, aber für PRD und Architektur gebraucht werden.

## Architektur (Arbeitsstand)

Zwei Schichten, bewusst getrennt, damit die DS-Substanz für Gutachter sichtbar bleibt.

- Backend: FastAPI (Python). Beherbergt Scraper, Datenbereinigung, ID-Mapping, Feature Engineering und die ML-Modelle. Stellt alles als API bereit.
- Frontend: React mit Next.js, TypeScript, Tailwind CSS, shadcn/ui. Trägt den modernen SaaS-Eindruck, komponentenbasiert und dynamisch anpassbar.
- Charts: web-nativ und interaktiv. Radar über Recharts oder visx, Heatmaps über Canvas oder D3. Kein statisches mplsoccer im Frontend.
- Daten: eingefrorener, reproduzierbarer Snapshot statt Live-Abruf im Betrieb. Scraper laufen einmalig vorab und cachen lokal.
- Computer-Vision-Modul: eigene Pipeline für die Videoanalyse (Objekterkennung, Tracking, Feldkalibrierung per Homographie), getrennt vom Datenquellen-Teil. Zentraler Baustein des CV-Schwerpunkts, Details in docs/datengrundlage-und-rechtslage.md.

## Datenquellen (Kurzfassung, voll in docs/datenquellen-recherche.md)

Grundsatz: aus vielen Quellen ziehen und je Datenpunkt die mit der besten Abdeckung nehmen. Welche Quellen und Felder am Ende tragen, entscheidet die Daten-Inventur anhand echter Coverage. Die folgende Liste ist der Kandidatenpool, keine finale Auswahl.

- transfermarkt-datasets (dcaribou, CC0): Marktwert, Soft-Facts, Transfers, Einsatzminuten. Risikoärmster Baustein.
- soccerdata (probberechts): FBref, Understat (xG mit Koordinaten), ClubElo (Vereinsstärke) und weitere Scraper. FBref-Advanced ist seit 20.01.2026 gelöscht. Ein eingefrorener historischer Dump bleibt eine Option, keine Vorfestlegung.
- StatsBomb Open Data: hochwertige Event-Daten für ausgewählte Wettbewerbe, gut für Methodik und Heatmaps.
- MatchHistory (football-data.co.uk via soccerdata): Spielergebnisse, Match-Statistiken und historische Buchmacherquoten. Liefert den Benchmark für die Spielvorhersage (Kalibrierung gegen den Quotenmarkt, z.B. Brier Score oder Log Loss). Ehrliche Einordnung: den Quotenmarkt zu schlagen ist unrealistisch. Gut kalibrierte Wahrscheinlichkeiten nahe am Markt sind das erreichbare und aussagekräftige Ziel.
- Weitere Kandidaten je nach Coverage: Sofascore, WhoScored, SoFIFA, GDELT und News-Feeds für die NLP-Signale.
- reep (CC0): Brücke fürs quellenübergreifende Spieler-ID-Mapping, ergänzt um Fuzzy-Matching auf Name plus Geburtsdatum plus Verein.

## Match-Center: Datenpfade

Das Match-Center ist eine vollwertige Match-Detailseite (Vorbild Sofascore) plus Forebet-artige Vorhersage. Die Bausteine haben unterschiedlich stabile Datenpfade:

- Event-Timeline und Aufstellungen: transfermarkt-datasets liefert game_events (Tore, Karten, Wechsel) und game_lineups fertig als CSV. Stabilster Pfad für die Basis-Timeline und reale Aufstellungen.
- Volle Event-Tiefe und Momentum: WhoScored-Events (alle Aktionen mit Koordinaten und Minute) erlauben eine eigene Momentum-Berechnung (rollierende Angriffs-Intensität oder xT-Fenster). Sofascore hätte Momentum und Spieler-Scores fertig über die API, ist aber die Cloudflare-fragilste Quelle. Die eigene Berechnung aus Events ist robuster und als Showcase stärker.
- Spieler-Scores pro Spiel: aus dem eigenen Match-Rating (Feature "Eigenes Rating") gespeist, optional gegen Sofascore/WhoScored-Ratings validiert.
- Wetter: historische Wetter-APIs (z.B. Open-Meteo, frei) über Stadionkoordinaten und Anstoßzeit gejoint. Stadien müssen einmalig geocodiert werden.
- Predicted Lineups: nirgends frei archiviert. Stattdessen eigener ML-Baustein: die voraussichtliche Aufstellung aus historischen Aufstellungsdaten, Einsatzminuten, Sperren und Verletzungssignalen vorhersagen. Reale Aufstellungen aus game_lineups dienen als Ground Truth zur Validierung.
- Vorhersage-Ausgabe im Forebet-Stil: Wahrscheinlichkeiten für 1X2 (kalibrierte Klassifikation), vorhergesagtes Ergebnis (z.B. Poisson/Dixon-Coles auf Torraten), optional Over/Under. Benchmark gegen Buchmacherquoten aus MatchHistory.

## Zentrales technisches Risiko

Das quellenübergreifende ID-Mapping. Kein gemeinsamer Schlüssel, dazu Namensvettern, Umlaute und Transliteration, Understat ohne Geburtsdatum. Stille Fehlmatches kontaminieren alle nachgelagerten ML-Features. Gegenstrategie: konservative Auto-Akzeptanz, Grauzone manuell prüfen, unsichere Fälle als unmatched führen statt raten. Dieser Baustein kommt als Sockel zuerst.

## Datenrealität als Scope-Leitplanke

Reichhaltige Analytics-Daten gibt es vor allem für die Big-5. Der deutsche Unterbau ist datenärmer: kein Understat, dünneres reep-Mapping, je Quelle manuell gepflegtes Liga-Mapping. Der volle Feature-Reichtum (Rollen-Clustering, Radar-Perzentile, validiertes Rating) trägt auf Big-5-Basis am stärksten, die deutschen Ligen kommen als zusätzliche, dünnere Anwendungsschicht dazu.

## Geparkte kommerzielle Roadmap (Vision, nicht in der lokalen Version)

- Echtes Hosting, Multi-Tenant-Accounts, Login.
- Live-Produktiv-Datenpipelines statt eingefrorenem Snapshot.
- Vereins-Onboarding: Profil hinterlegen, DNA-Fit-Score gegen den eigenen Kaderbedarf.
- Ausbau der News-NLP-Signale und der Computer-Vision-Videoauswertung.
- Lizenz- und Datenschutzklärung, siehe docs/datengrundlage-und-rechtslage.md. Vor kommerziellem Launch gehört ein Fachanwalt für IP und Datenschutz über das Konzept.
