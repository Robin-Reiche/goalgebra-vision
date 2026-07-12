---
title: "Brief-PRD-Abgleich: SquadVector"
status: final
created: 2026-07-10
---

# Brief-PRD-Abgleich: SquadVector

Abgleich der PRD (`prd.md` plus `addendum.md`) gegen den Product Brief (`briefs/brief-wbs_final_project-2026-07-10/brief.md` plus dessen `addendum.md`). Geprüft: fehlende oder geschrumpfte Zusagen, verschluckte qualitative Ideen, Widersprüche.

Ausgeklammert, weil bewusste Review-Entscheidungen nach dem Brief: Export-Funktionen (PDF, CSV, Druckansichten) und der historische FBref-Advanced-Dump. Beide sind in der PRD sauber als Nicht-Ziele mit Begründung dokumentiert.

## Gesamturteil

Die PRD übernimmt den Brief nahezu vollständig und präzisiert ihn stark: alle 11 Scope-Punkte des Briefs haben FR-Träger, die ehrliche Evaluations-Haltung (Baselines, Kalibrierung, Quoten-Benchmark, Unmatched statt Fehlmatch) ist durchgängig erhalten und teils geschärft (SM-Ziele, Gegen-Metriken). Zwei Dinge hat die FR-Struktur aber verschluckt: Der Showcase-Pfad des Gutachters ("in wenigen Minuten überzeugen") hat keinen Anforderungs-Träger und der Deep-Learning-Anspruch außerhalb der Computer Vision ist stillschweigend auf klassisches ML geschrumpft.

## 1. Fehlende oder geschrumpfte Zusagen

### F1 (hoch): Showcase-Pfad aus UJ-1 hat keinen Anforderungs-Träger

Der Brief-Zweck ist wörtlich "in wenigen Minuten belegen". UJ-1 (Sandra) hängt an drei Dingen, die kein FR und kein NFR abdeckt: README, Demo-Video und ein Start, der in Minuten gelingt. NFR-4 (Reproduzierbarkeit) und FR-45 (Snapshot) sichern nur, dass es überhaupt reproduzierbar läuft, nicht dass ein Gutachter ohne stundenlanges Scraping (FBref: ~36 Minuten pro Saison laut PRD-Addendum) zu einer lauffähigen App kommt. Ohne mitgelieferten Beispiel-Snapshot oder Demo-Video bricht die wichtigste Journey des Projekts an ihrer Eintrittsbedingung.

**Fix:** Eigenes FR bzw. NFR "Showcase-Onboarding": Quickstart-Ziel in Minuten, ausgelieferter Beispiel-Snapshot (oder Download-Artefakt), README-Pflichtinhalte und das Demo-Video als Deliverable in der Baureihenfolge verankern.

### F2 (mittel): Deep Learning außerhalb der CV ohne Träger

Der Brief verspricht "klassischem und Deep-Learning-basiertem Machine Learning" und "ML und Deep Learning in der Tiefe", konkret "Ähnlichkeits-Embeddings für die Spielersuche". Die PRD-Vision wiederholt den Anspruch ("Schwerpunkt ML/DL und Computer Vision"), aber kein FR trägt ihn: Die Modell-Ansätze im PRD-Addendum sind durchweg klassisch (k-means/GMM, z-Score-Komposit, Gradient Boosting, Poisson), aus "Embeddings" wurde "Cosine/kNN im PCA-Feature-Raum". DL bleibt allein am CV-Modul hängen. Ein technischer Gutachter, der den DL-Anspruch der Vision gegen die Modelle prüft, findet außerhalb der Videoanalyse nichts.

**Fix:** Entweder den DL-Anspruch in Vision und Vokabular ehrlich auf die CV eingrenzen oder einen DL-Träger benennen, z.B. gelernte Spieler-Embeddings als dokumentierte Similar-Player-Variante im Modell-Report.

### F3 (mittel): Liga-Scope nirgends als Anforderung fixiert

Der Brief setzt den Datenrahmen klar: "Top-5-Ligen Europas plus sinnvoll verwertbare deutsche Ligen". Die PRD benutzt durchgehend "abgedeckte Wettbewerbe" (Glossar, FR-1), definiert den Begriff aber nie. Big-5 taucht nur implizit in SM-1, SM-3 und SM-5 auf, die deutschen Ligen nur in der offenen Frage 1. Downstream (Architektur, Epics) fehlt damit die verbindliche Aussage, welche Wettbewerbe v1 mindestens abdeckt.

**Fix:** Scope als Anforderung festschreiben: Big-5 gesetzt, deutsche Ligen in der Tiefe nach Inventur-Entscheid (FR-44), Glossar-Eintrag "abgedeckte Wettbewerbe" mit dieser Definition.

### F4 (mittel): Baureihenfolge stillschweigend umgebaut, Match-first statt Spieler-zuerst

Der Brief erzählt spieler-zentriert ("Der Nutzer wählt einen Spieler...", Match-Center "neben der Spieler-Sicht") und baut entsprechend: Spieler-Datenbank (1), Similar-Player (2), Rating (3), Match-Center erst auf Position 7. Die PRD dreht das: Spielübersicht/Spieldetail auf Position 2, Similar-Player auf 5, dazu der Match-first-Einstieg in der Vision. Die Umstellung ist vertretbar (früh Vorzeigbares, Sofascore-Vorbild), aber sie ist nirgends als Entscheidung dokumentiert. Der Annahmen-Index listet die bestätigten Review-Entscheidungen, diese fehlt. Epics erben §8.1 ungeprüft.

**Fix:** Match-first-Einstieg und Reihenfolge-Tausch (inkl. Rating vor Similar-Player) als bestätigte Entscheidung in den Annahmen-Index aufnehmen, mit einem Satz Begründung.

### F5 (mittel): StatsBomb-Heatmap-Pfad verschwunden, FR-21-Fallback ohne Datenpfad

Das Brief-Addendum führt StatsBomb Open Data ausdrücklich als "gut für Methodik und Heatmaps". FR-21 fordert einen zweiten Bezugsweg für Heatmaps ("eigene Dichte-Berechnung aus Roh-Eventdaten"), aber das PRD-Addendum sagt "Heatmaps: ausschließlich Sofascore" und nennt StatsBomb in den Datenpfaden gar nicht mehr (nur noch in der Betriebs-Realität als 5-GB-Clone). Der geforderte Fallback hat damit keinen benannten Datenpfad: WhoScored ist als "langsam, fragil" eingestuft, StatsBomb ist gestrichen ohne Entscheid.

**Fix:** Den FR-21-Fallback mit einem Datenpfad hinterlegen (StatsBomb für ausgewählte Wettbewerbe und/oder WhoScored-Events) oder den Fallback-Anspruch bewusst streichen und im Annahmen-Index dokumentieren.

## 2. Weitere Befunde (jenseits der Top 5)

→ **Over/Under entfallen (niedrig):** Das Brief-Addendum nennt "optional Over/Under" in der Forebet-Ausgabe, ebenso "Correct Score, Ø Tore" im UX-Digest. FR-13/FR-16 kennen nur 1X2, Ergebnis und Empfehlung. War optional, sollte aber als bewusst weggelassen kurz notiert werden statt still zu verschwinden.
→ **"Live"-Filter vs. Snapshot (niedrig, PRD-intern):** FR-2 bietet den Status-Filter "live", der Betrieb ist aber snapshot-basiert ohne Polling. Der Filter wird praktisch nie Treffer liefern. Kein Brief-Widerspruch, aber der UX-Schritt sollte entscheiden, ob der Filterzustand in v1 überhaupt existiert.

## 3. Widersprüche Brief vs. PRD

Keine harten inhaltlichen Widersprüche gefunden. Die einzige echte Abweichung ist die undokumentierte Umpriorisierung aus F4. Die im Brief noch offene FBref-Dump-Option ("eine Option unter mehreren") ist in der PRD endgültig abgelehnt, das ist die bekannte, bewusste Review-Entscheidung.

## 4. Sauber übernommen (Stichprobe)

→ Alle 11 Brief-Scope-Punkte haben FR-Träger (Inventur FR-44, Spieler-DB 4.4, Similar-Player 4.5, Rating 4.6, Radar/Heatmaps FR-21/26/27, Frontend §5, Transfer-Fit 4.7, Match-Center 4.2, Vorhersage 4.3, Spieler-Forecast 4.8, News 4.9, CV 4.10).
→ Ehrliche Evaluations-Haltung durchgängig erhalten und geschärft: Quoten-Benchmark (FR-15, SM-2), "nahe am Markt statt Markt schlagen" konsistent, Gegen-Metriken SM-C1/C2 sind ein echter Zugewinn gegenüber dem Brief.
→ ID-Mapping-Strategie (konservativ, Prüf-Queue, unmatched statt raten) wortgetreu in FR-46 plus SM-3/SM-C2.
→ News nie rating-tragend (FR-38), Predicted Lineups als eigener ML-Baustein mit Ground-Truth-Validierung (FR-9, SM-5), Wetter über Geocoding (FR-5), Momentum bevorzugt eigenberechnet (FR-8-Annahme).
→ Showcase-Doppelpublikum, SaaS-Anspruch, Nicht-Wettprodukt und die geparkte kommerzielle Roadmap sind vollständig übernommen.
