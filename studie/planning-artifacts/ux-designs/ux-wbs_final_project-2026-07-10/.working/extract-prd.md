# UX-Extraktion aus PRD und Addendum: SquadVector

Quellen: `prd.md` (status: final, 2026-07-10) und `addendum.md` im Ordner
`/mnt/c/dev/wbs_final_project/studie/planning-artifacts/prds/prd-wbs_final_project-2026-07-10/`.
Bei Widerspruch gewinnt die PRD. Nichts erfunden: Was die Dokumente nicht beantworten, steht unten unter "Offene UX-Fragen".

---

## 1. Produkt

Wörtlich (PRD §1 Vision):

> "SquadVector ist eine webbasierte Fußball-Scouting-Plattform, die frei verfügbare Daten aus vielen Quellen zu einer Spieler- und Spiel-Datenbank zusammenführt und Data Science darüber legt. Der Einstieg ist die Spielübersicht des Tages, von dort führt der Weg in vollwertige Spieldetailseiten nach Sofascore-Vorbild und weiter in die Scouting-Welt: Spieler-Profile mit Leistungshistorie und Marktwert, positionsbewusste Ähnlichkeitssuche mit entdeckten Unterrollen, ein eigenes validiertes Rating, Radar- und Heatmap-Vergleiche, Vereins-Fit-Bewertung, Spielvorhersagen in Wahrscheinlichkeiten und eine experimentelle Videoanalyse per Computer Vision."

> "Das Projekt ist ein Portfolio-Showcase: Es soll potenziellen Arbeitgebern [...] in wenigen Minuten belegen, dass hier jemand die ganze Kette beherrscht, von unsauberer Multi-Quellen-Beschaffung über Entity Resolution und Feature Engineering bis zu klassischem ML, Deep Learning, Computer Vision und einem fertigen, modernen Produkt. Der Schwerpunkt liegt auf ML/DL und Computer Vision. Die Anwendung läuft zunächst rein lokal."

UX-Konsequenz aus §4.12 (Showcase-Verpackung): "Der Erstkontakt ist selbst eine Anforderung: Ein Gutachter muss ohne Vorwissen in Minuten zu einer laufenden, gefüllten App kommen und die Substanz finden."

## 2. Nutzer und Personas

### Jobs To Be Done (PRD §2.1, wörtlich)

- "Als Showcase-Gutachter (Hiring Manager, technischer Reviewer): in wenigen Minuten einschätzen, ob hinter dem Lebenslauf echte DS/AI-Substanz steckt."
- "Als Scout oder Analyst: Spieler positions- und rollengerecht vergleichen, Alternativen zu einem Zielspieler finden, Transferrisiko und Vereinspassung einschätzen, ohne eigene Datenabteilung."
- "Als Trainer oder Verein im Amateurbereich: aus einem einzelnen Kameravideo eigene Spielstatistiken gewinnen."
- "Als Robin (Builder): die eigene Lernkurve über die volle DS-Kette dokumentieren und vorzeigbar machen."

### Personas (aus den User Journeys §2.3)

- **Sandra** — "Head of Data bei einem Sportdaten-Unternehmen", Showcase-Gutachterin, bekommt den Repo-Link aus einer Bewerbung.
- **Jonas** — "Scout eines Regionalligisten", scoutet 2. Bundesliga / untere Ligen, arbeitet mit Filtern wie "unter 23 und unter 500k Marktwert".
- **Ben** — "datenaffiner Fan und Analyst", liest Vorhersagen und prüft Kalibrierung.
- **Mehmet** — "Trainer eines Oberligisten", filmt Spiele "mit erhöhter Kamera an der Mittellinie" und analysiert das Video.

### Nicht-Nutzer v1 (§2.2, wörtlich)

- "Wettende auf der Suche nach Tipps mit Geldeinsatz. Die Vorhersagen sind Analyse-Demonstration, kein Wettprodukt."
- "Externe Endnutzer über das Internet. v1 läuft lokal, es gibt keine Accounts."

## 3. Form-Factor und Plattform

- Webbasiert, lokal betrieben: "Die Anwendung läuft zunächst rein lokal." (§1), NFR-1: "Alle Funktionen laufen vollständig auf einem Entwickler-Rechner (WSL2) ohne Cloud-Abhängigkeiten."
- §7 Nicht-Ziele, wörtlich: "Keine native Mobile-App, Zielplattform ist der Desktop-Browser (responsive als Qualitätsanspruch, nicht als eigenes Produkt)."
- Kein Hosting, keine Accounts, kein Login in v1 (§7). "[NOTE FOR PM] Login und Hosting sind emotional vorgemerkt ('kommt später'): bei Zeitpuffer zuerst ein einfacher Read-only-Hostingpfad, nicht Multi-Tenant." (§8.2)
- Kein Sekunden-Live-Ticker: "Aktualität entsteht durch manuelle Refresh-Läufe." (§7). FR-2: "v1 arbeitet snapshot-basiert mit nutzergesteuertem Refresh, echtes Live-Polling ist keine Anforderung (bestätigt)."

## 4. Screens, Surfaces und Features

### 4.1 Top-Level-Navigation (PRD §5.1, "Match-first wie bei Sofascore")

1. **Spiele** (Start): Spielübersicht des Tages, Einstieg in Spieldetailseiten.
2. **Vorhersagen**: Vorhersage-Tabelle (FR-16) plus Modell-Report (FR-15).
3. **Spieler**: Suche und Spieler-Profile.
4. **Vergleich**: Spieler-Vergleichsansicht (FR-27), "auch direkt aus Profilen erreichbar".
5. **Vereins-Fit**: Vereinsprofile und Kandidaten-Ranking (4.7).
6. **Video-Analyse**: Upload und Ergebnisse der CV-Analyse (4.10).
7. **Daten**: "Datenstand, Coverage-, Mapping- und Modell-Reports (4.11), das sichtbare Fundament fürs Showcase."

Wörtlich: "Alle Entitäten sind kreuzverlinkt: Spieler in Timelines, Aufstellungen und Rankings führen ins Profil, Spiele im Match-Log führen ins Spieldetail."

### 4.2 Spielübersicht / Startscreen (§4.1, FR-1 bis FR-4)

- "Der erste Screen der App, UX-Vorbild Sofascore/Partnerfirma."
- FR-1 Tagesliste: alle Spiele des gewählten Datums, "gruppiert nach Wettbewerb mit Liga-Header, Top-Ligen zuerst". Je Spielzeile: "Anstoßzeit bzw. Spielminute/Status, beide Teams, Ergebnis (falls begonnen/beendet)". "Ein Datum ohne Spiele zeigt einen erklärenden Leerzustand, keinen Fehler."
- FR-2 Datums-Navigation (vor/zurück, Kalender) und Status-Filter "alle, live, beendet, anstehend". Default: heutiges Datum. "Der Status 'live' ergibt sich aus dem letzten Daten-Refresh. Ohne aktuellen Refresh werden Spiele des laufenden Tages gemäß Datenstand als anstehend oder beendet gezeigt, der Datenstand ist sichtbar."
- FR-3 Vorhersage-Badge: "kompakte Vorhersage (Tendenz oder Wahrscheinlichkeiten)" je anstehendem Spiel. "Spiele ohne Vorhersage (Datenlage unzureichend) zeigen kein Badge und keinen Fehler."
- FR-4: jede Spielzeile klickbar, führt zur Spieldetailseite.

### 4.3 Spieldetailseite (§4.2, FR-5 bis FR-12)

- "Vollwertige Detailansicht je Spiel nach Sofascore-Vorbild, in Sektionen bzw. Tabs organisiert: Übersicht (Timeline, Momentum, Kern-Statistiken, beste Spieler), Statistiken, Aufstellungen, H2H."
- Statusabhängige UI: "Bei anstehenden Spielen zeigt die Detailseite statt der Ergebnis-Sektionen das Vorhersage-Panel, nach Abpfiff wird daraus der Vorhersage-Rückblick (Vorhersage gegen Ergebnis)."
- FR-5 Spielkopf: Teams, Ergebnis bzw. Anstoßzeit, Wettbewerb, Spieltag, Datum, Stadion, "Wetter zum Anpfiff" (Temperatur, Niederschlag, Wind, nur bei geocodiertem Stadion, "sonst wird das Feld ausgeblendet").
- FR-6 Event-Timeline: Tore (Torschütze, Vorlage), Karten, Wechsel, "je mit Minute und verlinkten Spielern". "Nachspielzeit-Minuten (45+2) korrekt einsortiert."
- FR-7 Match-Statistiken: "als Balken-Gegenüberstellung", Perioden-Filter (gesamt, 1. HZ, 2. HZ) wo Datenlage es hergibt. "Fehlende Kategorien werden weggelassen statt mit 0 gefüllt."
- FR-8 Momentum-Graph: "Verlaufskurve der Spielkontrolle über die Spielzeit, mit Tor-Markern", bei fehlender Datenbasis "wird die Sektion ausgeblendet".
- FR-9 Aufstellungen: "Formation beider Teams auf einer Spielfeld-Grafik, mit Bank und Wechseln." Voraussichtliche Aufstellungen "visuell klar als Prognose gekennzeichnet" mit Prognosegüte (historische Trefferquote je Team). Nach Spielende: Abgleich prognostiziert vs. real ("wie viele der elf prognostizierten Starter standen real in der Startelf").
- FR-10 Spieler-Scores: SV-Rating je Spieler dieser Partie, "hervorgehoben die besten Spieler des Spiels", Kurzeinsätze "als 'zu kurz für Rating' gekennzeichnet". Spieler verlinken auf ihr Profil.
- FR-11 H2H und Form: letzte 5 Duelle (oder verfügbare), Form der letzten 5 Spiele.
- FR-12 Vorhersage-Panel: vor Anpfiff 1X2-Wahrscheinlichkeiten, vorhergesagtes Ergebnis, Empfehlung. Nach Abpfiff "Vorhersage vs. tatsächliches Ergebnis mit Treffer-Kennzeichnung".

### 4.4 Spielvorhersage / Vorhersagen-Bereich (§4.3, FR-13 bis FR-16)

- "ML-Vorhersagen für anstehende Spiele im Forebet-Stil, als eigener Bereich (Vorhersage-Tabelle über alle anstehenden Spiele) und integriert in Spielübersicht und Spieldetail."
- FR-13: kalibrierte 1X2-Wahrscheinlichkeiten (Summe 100 %, Rundung ±1 Punkt), vorhergesagtes Ergebnis, Empfehlung. Pflicht-Hinweis: "Jede Empfehlung trägt den sichtbaren Hinweis, dass es sich um eine Analyse-Demonstration handelt, nicht um Wettberatung."
- FR-14 Begründungs-Ansicht: "Team-Form, Elo-Differenz, xG-Trends (wo verfügbar), H2H, Heimvorteil und die wichtigsten Modell-Faktoren", mindestens "die 3 einflussreichsten Faktoren der konkreten Vorhersage mit Richtung (für wen sie spricht)".
- FR-15 Backtest-/Kalibrierungs-Report: Trefferquote, Brier Score, Log Loss, Baselines-Vergleich, Quoten-Benchmark, Kalibrierungsdiagramm. "Nach jedem abgeschlossenen Spieltag mit Refresh aktualisiert sich die laufende Treffer-Statistik."
- FR-16 Vorhersage-Tabelle: "dichte, scanbare Tabelle (Forebet-Stil): Anstoß, Teams, 1X2-Prozente, Empfehlung, vorhergesagtes Ergebnis, Wetter. Nach Abpfiff Ergebnis mit Treffer-Farbcodierung." Gruppiert nach Wettbewerb, sortiert nach Anstoßzeit, Wettbewerbs-Filter. Spiele ohne Vorhersage: Kennzeichnung "keine Vorhersage".

### 4.5 Spieler-Profil und Suche (§4.4, FR-17 bis FR-23)

- "Die Scouting-Kernansicht je Spieler [...]. Erreichbar über Suche und über alle Spieler-Links der App."
- FR-17 Suche: Name plus Filter "Positionsgruppe, Rolle, Liga, Alter, Marktwert-Spanne, Vertragsende". Diakritik-tolerant ("Suche 'Ozil' findet Özil"). Sortierbare Ergebnisliste, Spalten mindestens "Name, Alter, Position, Verein, Marktwert, SV-Saisonrating".
- FR-18 Profilkopf: "Name, Foto-Platzhalter, Verein, Positionsgruppe und Rolle, Geburtsdatum/Alter, Größe, starker Fuß, Nationalitäten, Vertragsende, aktueller Marktwert, abgeleitete Sprachen." Sprachen "als Heuristik gekennzeichnet". "Fehlende Einzelwerte werden als 'unbekannt' gezeigt, das Profil bricht nicht."
- FR-19 Marktwert-Historie: Karriere-Chart mit Transfer-Markern (mit Ablöse falls bekannt).
- FR-20 Leistungsdaten: Saison-Statistiken je Wettbewerb/Saison (wählbar) plus Match-Log (Minuten, Kernstatistiken, SV-Match-Rating, verlinkt aufs Spieldetail). "Statistik-Tiefe variiert je Liga-Datenlage, verfügbare Felder werden gezeigt, fehlende gekennzeichnet."
- FR-21 Heatmap und Shotmap: "beide auf Spielfeld-Grafik, Saison wählbar". Shotmap: "je Schuss Position, xG und Ergebnis (Tor/kein Tor)". "Unterhalb der Big-5 ist die erklärende Lücken-Kennzeichnung ('für diese Liga nicht verfügbar') der Normalfall, kein Fehler."
- FR-22 Transferhistorie: Datum, Vereine, Ablöse, Leihe-Kennzeichnung. "Ablöse unterscheidet sichtbar: Betrag, ablösefrei, unbekannt."
- FR-23 SV-Rating-Verlauf: "Zeitreihe des SV-Ratings (je Spiel und gleitender Schnitt) über die gewählte Saison bzw. Karriere."
- FR-37/FR-38 News-Panel im Profil: Schlagzeilen mit Quelle, Zeitstempel, Link ("nur Headline/Teaser"), Ereignis-Tags "(Verletzung, Sperre, Skandal, Wechselgerücht, Sonstiges) mit Konfidenz". "Bewusst getrennt vom SV-Rating und nie rating-tragend."

### 4.6 Similar-Player, Rollen, Vergleich (§4.5, FR-24 bis FR-27)

- "Das ML-Herzstück des Scoutings."
- FR-24 Rollen: "sprechenden deutschen Namen und eine Kurzbeschreibung der prägenden Merkmale", Zuordnungs-Konfidenz, "im Profil einsehbar inklusive der Merkmale, die sie treiben". Beispiel aus dem Glossar: "Abräumer vs. tiefer Spielmacher".
- FR-25 Similar-Player-Liste: Top-N innerhalb der Positionsgruppe (optional Rolle), "mit Ähnlichkeits-Score und den Merkmalen, die die Ähnlichkeit tragen" (mindestens 3 tragende Merkmale je Treffer). Filter: "Liga, Alter, Marktwert-Spanne, Vertragsende". "Kein Ergebnis stammt aus einer fremden Positionsgruppe."
- FR-26 Radar: "Radar/Pizza-Chart", Perzentile gegen den Positionspool, "Pool wählbar: Liga plus Saison". "Metrik-Auswahl ist positionsgruppen-spezifisch (Torwart-Radar zeigt andere Achsen als Stürmer-Radar)."
- FR-27 Vergleich: "Vergleichsansicht für 2 bis 3 Spieler: Radar-Overlay, Statistik-Gegenüberstellung, Heatmaps nebeneinander, Soft-Facts-Zeile." Guardrail: "Torwart gegen Stürmer passiert nie stillschweigend, sondern nur nach ausdrücklicher Bestätigung", "Vergleich über Positionsgruppen hinweg erfordert eine explizite Bestätigung mit Warnhinweis."

### 4.7 SV-Rating (§4.6, FR-28 bis FR-31)

- Skala "1 bis 10 (analog Sofascore, bestätigt)", positionsspezifisch, per-90-normalisiert.
- Minuten-Schwellen (ANNAHME, justierbar): Match-Rating ab 20 Einsatzminuten, Saison-Rating/Rollen ab 450 Saisonminuten. Darunter "Stichprobe zu klein" bzw. "zu kurz für Rating".
- FR-30 Validierungs-Report (Spearman gegen Referenz-Rating) und FR-31 Erklärbarkeit: "die größten positiven und negativen Beitragsfaktoren einsehbar", mindestens Top-3-Faktoren "mit Richtung und Größenordnung".

### 4.8 Transfer-Fit und Vereins-DNA (§4.7, FR-32 bis FR-35)

- FR-32 Vereinsprofil: "Spielstil-Dimensionen, Liga/Niveau, Budgetrahmen, Positionsbedarf. [...] Umsetzung als Formular mit Auto-Vorschlag aus Teamdaten, ohne Login lokal gespeichert, mehrere Profile möglich (bestätigt)." Anleg-, editier- und löschbar, übersteht App-Neustart. "Der Auto-Vorschlag ist als solcher gekennzeichnet und editierbar."
- FR-33 Fit-Score mit Teilscores "(sportlich: Rolle und Leistungsniveau, stilistisch: Spielstil-Abgleich, Umfeld: Liga-Sprung, Ausland/Sprachraum)" und Erklärung, "die stärksten Passungs- und Risiko-Faktoren in Klartext".
- FR-34 Transfererfolgs-Prognose: "Ausgabe ist eine Spanne bzw. Verteilung, nie ein einzelner Punktwert ohne Unsicherheit."
- FR-35 Kandidaten-Ranking: "sortierte, lokal gespeicherte Kandidatenliste (Fit-Score mal Verfügbarkeits-Heuristik)", "nennt je Kandidat die Score-Bestandteile". Persistenz laut UJ-3: "Die Kandidatenliste bleibt im Vereins-Fit-Bereich gespeichert und ist beim nächsten Öffnen wieder da."

### 4.9 Spieler-Forecast (§4.8, FR-36, experimentell)

- "klar als experimentell gelabelt", "als Verteilung, nicht als Versprechen". "Ausgabe enthält immer ein Unsicherheitsintervall und das Label 'experimentell'." Inhalt: erwartetes SV-Rating als Intervall, Torbeteiligungs-Wahrscheinlichkeit, Kontext (Gegnerstärke, Heim/Auswärts, Form), Baseline-Vergleich.

### 4.10 CV-Videoanalyse (§4.10, FR-40 bis FR-43)

- FR-40 Upload: Aufnahme-Anforderungen "(erhöhte, feste Kamera an der Mittellinie, Weitwinkel, Vollfeld)" sind "am Upload dokumentiert". Format-/Größen-/Längen-Verstöße "blockieren den Upload mit verständlicher Meldung". Ungeeigneter Winkel: "Warnung mit Fortfahren-Option, nie einen stillen Fehllauf".
- FR-41 Pipeline: "asynchron mit Fortschrittsanzeige [...]. Der Nutzer sieht Phase und Fortschritt, ein Abbruch ist möglich. Ergebnisse sind persistiert und nach App-Neustart wieder aufrufbar."
- FR-42 Ergebnisse: "Distanz, Durchschnitts- und Spitzengeschwindigkeit, Sprints je Spieler, Ballbesitz je Team, erkannte Pässe und Schüsse (heuristisch), 2D-Feld-Replay und Heatmaps je Spieler/Team."
- FR-43 Korrektur: Konfidenz-Angaben (Track-Abdeckung, Kalibrierungsgüte), manuelle Team-Zuordnungs-Korrektur mit Neuberechnung der betroffenen Statistiken.

### 4.11 Daten-Bereich (§4.11, FR-44 bis FR-48)

- "Für das Showcase ist dieses Feature sichtbar (Datenstand, Coverage-Reports, Mapping-Qualität), nicht versteckt."
- Sichtbarer Datenstand ("Stichtag je Quelle") in der App (FR-45). Coverage-Report als "einsehbares Artefakt" (FR-44). Mapping-Report plus bedienbare Prüf-Queue: "bestätigen, ablehnen, manuell zuordnen" (FR-46). Nutzergesteuerter Refresh mit Protokoll je Quelle (FR-47). Datenqualitäts-Befundbericht (FR-48).

### 4.12 Showcase-Verpackung (§4.12, FR-49/FR-50)

- README plus Beispiel-Snapshot: "lauffähige, gefüllte App in unter 15 Minuten" (ANNAHME Richtwert).
- Demo-Video über die Kern-Flows "(Spielübersicht, Spieldetail, Profil, Similar-Player, Vorhersage, CV-Analyse)", "Länge wenige Minuten" (ANNAHME).

## 5. Visuelle und Brand-Hinweise

PRD §5.2 Erscheinungsbild, wörtlich:

> "Hochmodern und dynamisch anpassbar, im Auftritt einer aktuellen SaaS-Lösung. Referenzen: Sofascore (Informationsdichte), Partnerfirma (Scouting-Layer), moderne SaaS-Dashboards (Klarheit, Komponenten-Disziplin). Anti-Referenz: Daten-Notebook-Ästhetik und überladene Wett-Portale. Charts sind interaktiv (Hover-Details, Filter), nicht statische Bilder. Die UI-Sprache ist Deutsch (bestätigt). `[ANNAHME: dunkles Theme als Default mit hellem Theme als Option, entscheidet der UX-Schritt]` Die visuelle Detailarbeit gehört in den UX-Workflow, nicht in diese PRD."

Addendum, "UX-Vorbilder-Digest (für den UX-Workflow)", wörtlich:

- "Sofascore Startseite: Datum-Navigation mit Wochentabs, Status-Filter (All/Live/Finished/Upcoming), Liga-Gruppierung mit Headern, Zeile: Zeit/Minute, Teams, Score, Favoriten-Stern."
- "Sofascore Match-Detail: Tabs Overview/Statistics/Lineups/H2H/Standings, Header mit Score und Venue, Overview mit Timeline, Attack-Momentum, Kern-Stats, besten Spielern, Team-Form. Tabs variieren mit Match-Status."
- "Sofascore Spieler-Profil: Info-Block (Nationalität, Alter, Position, Größe, Fuß, Marktwert), Tabs Overview/Season/Matches, Pentagon-Attribut-Grafik, Rating-Verlauf monatlich, Saison-Heatmap, Transferhistorie."
- "Partnerfirma: Livescore-Layout plus Scouting-Layer (Compare, Scout-Panel, Watchlists, Leaderboards). Watchlists sind ein naheliegendes v2-Feature, bewusst nicht in v1."
- "Forebet: dichte Vorhersage-Tabelle (1X2-Prozente, markierter Tipp, Correct Score, Ø Tore, Wetter-Icon, Quote), nach Abpfiff Treffer-Farbcodierung, Detailseite als Begründung (Form gewichtet, H2H, Tabellenstand)."

Abgelehnte Alternative (Addendum): "Streamlit als Frontend: abgelehnt, SaaS-Anspruch nicht erfüllbar."

Weitere gestalterische Leitplanken aus PRD-NFRs:

- NFR-5 Transparenz: "Jedes ML-Ergebnis trägt Unsicherheit und Erklärung, jeder Screen zeigt bei Bedarf den zugrunde liegenden Datenstand. Modell-Reports sind Teil des Produkts."
- NFR-3 Degradation: Quell-Ausfall "degradiert einzelne Panels mit erklärender Kennzeichnung, niemals ganze Seiten oder Läufe." Durchgehendes Muster: Lücken kennzeichnen statt leer brechen (FR-1, FR-3, FR-5, FR-7, FR-8, FR-18, FR-20, FR-21, FR-16).
- Wiederkehrende UI-Bausteine: Prognose-/Heuristik-/Experimentell-Labels, Konfidenz-Angaben, Unsicherheitsbänder, Treffer-Farbcodierung, "keine Wettberatung"-Disclaimer.

## 6. Tech-Stack (UI)

Addendum, "Technologie-Arbeitsstand", wörtlich:

- "Frontend: React mit Next.js, TypeScript, Tailwind CSS, shadcn/ui. Interaktive Charts (Radar über Recharts oder visx, Heatmaps über Canvas oder D3), kein statisches mplsoccer im Frontend."
- "Backend: FastAPI (Python). Scraper, Datenbereinigung, ID-Mapping, Feature Engineering, ML-Modelle, alles als API."
- Umgebung: WSL2, Python 3.11 venv, "/mnt/c ist ein langsames 9p-Dateisystem".

## 7. Journeys und Szenarien (PRD §2.3)

- **UJ-1 "Sandra bewertet das Showcase"**: README → App lokal oder Demo-Video → Spielübersicht des Tages → Spieldetail (Timeline, Momentum, Spieler-Scores) → Spieler-Profil → Similar-Player-Liste mit benannten Rollen → Modell-Report mit Validierungs- und Kalibrierungszahlen. Klimax: "Sie erkennt, dass hier echte Modelle mit ehrlicher Evaluation laufen, nicht nur Charts."
- **UJ-2 "Jonas scoutet vom Spiel aus"**: Spielübersicht heute → Filter beendete Spiele → 2.-Bundesliga-Spiel → Spieler-Scores → Sechser mit Topwert → Profil (Rating-Verlauf, Rolle "tiefer Spielmacher", Marktwert, Vertragsende) → Similar-Player mit Filter "unter 23 und unter 500k Marktwert" → zwei Kandidaten in den Vergleich (Radar-Overlay, Heatmaps nebeneinander). Klimax: "eine begründete Shortlist von Alternativen in unter zehn Minuten." Edge Case: "Für einen Viertliga-Spieler fehlen Heatmap und xG, das Profil zeigt die verfügbaren Basisdaten und kennzeichnet die Lücken, statt leer zu brechen."
- **UJ-3 "Jonas prüft die Vereinspassung"**: hinterlegtes Vereinsprofil → Zielspieler → "Fit-Tab": Gesamt-Fit-Score mit Teilscores (sportlich, stilistisch, Umfeld) plus Transfererfolgs-Prognose mit Unsicherheitsband. Resolution: gespeicherte Kandidatenliste, "beim nächsten Öffnen wieder da".
- **UJ-4 "Ben liest die Vorhersagen"**: Vorhersagen-Bereich am Freitag → "Forebet-artige Tabelle des Wochenendes: 1X2-Wahrscheinlichkeiten, vorhergesagtes Ergebnis, Empfehlung, Wetter" → Spiel-Begründung (Form, Elo-Differenz, xG-Trends, H2H) → nach dem Spieltag "Treffer-Ansicht mit Farbcodierung" und Kalibrierungs-Report. Klimax: "Das Modell erklärt sich selbst und misst sich ehrlich gegen Baselines und Quoten."
- **UJ-5 "Mehmet analysiert sein Handyvideo"**: Upload (Aufnahme-Anforderungen daneben) → asynchrone Analyse mit Fortschrittsanzeige → Ergebnis (Distanz, Geschwindigkeiten, Sprints, Ballbesitz, Pass-/Schussereignisse, 2D-Feld-Replay, Team-Heatmaps). Edge Case: falsche Team-Zuordnung zweier Spieler → manuelle Korrektur → Statistik rechnet neu.

## 8. Constraints

- **Timebox:** "Der Rahmen ist die 4-Wochen-Timebox des Abschlussprojekts. Voller Funktionsumfang ist gesetzt, der Aufwand ist kein Kürzungskriterium." (§8). Prioritätsleiter: "was bei Projektende offen ist, wird dokumentierte Ausbaustufe, nicht stillschweigend gestrichen." Baureihenfolge match-first, 11 Stufen (§8.1): Datenfundament → Spielübersicht/Spieldetail → Profil/Suche → SV-Rating → Similar-Player/Rollen/Radar/Vergleich → Spielvorhersage → Transfer-Fit → Aufstellungs-Prognose/Forecast → News → CV → Showcase-Finalisierung.
- **Bewertung:** "Showcase-Projekt ohne Benotung" (§9). Qualitätsziele SM-1 bis SM-5 sind Modell-Standards, keine UI-Kriterien. Der eigentliche Erfolgsmaßstab ist UJ-1: Gutachter überzeugt sich in Minuten.
- **Datenumfang:** Abgedeckte Wettbewerbe: "die Big-5-Erstligen sind gesetzt, deutsche Ligen (2. Bundesliga, 3. Liga, tiefer nach Datenlage) folgen dem Inventur-Entscheid (FR-44)." Statistik-Tiefe variiert je Liga, unterhalb Big-5 ist die Lücken-Kennzeichnung der Normalfall. Sofascore-Daten "ab ~2015/16 Big-5", Understat xG "Big-5 ab 2014/15", Quoten ab 1993/94 (Addendum).
- **Sprache:** "Die UI-Sprache ist Deutsch (bestätigt)." (§5.2). Rollen tragen "sprechenden deutschen Namen" (FR-24).
- **Performance:** NFR-6: "Kernansichten (Spielübersicht, Spieldetail, Profil) laden aus dem lokalen Snapshot in unter 2 Sekunden. [ANNAHME: Richtwert] Die CV-Analyse ist ausdrücklich ausgenommen (Batch-Charakter)."
- **Offline:** "Die App startet und funktioniert ohne Internetverbindung vollständig aus dem Snapshot (alle Ansichten außer Live-Refresh)." (FR-45)
- **Compliance-Sichtbarkeit in der UI:** "keine News-Volltexte" (NFR-7), "StatsBomb-Attribution wird erfüllt", "keine Wettberatung"-Hinweis an jeder Empfehlung (FR-13), News-Tags fließen "nachweislich nicht" in Ratings/Scores ein (FR-38, Ausnahme Aufstellungs-Prognose mit Quellen-Ausweis).
- **Keine Exporte:** "Keine Export-Funktionen (PDF, CSV, Druckansichten) in v1. Ergebnisse leben in der App (bestätigt)." (§7)
- **Accessibility:** In PRD und Addendum nicht spezifiziert (siehe offene Fragen). Einzig verwandt: "responsive als Qualitätsanspruch" (§7).

## 9. Offene UX-Fragen

Aus den Dokumenten explizit offen gelassen:

1. **Theme:** "[ANNAHME: dunkles Theme als Default mit hellem Theme als Option, entscheidet der UX-Schritt]" (§5.2, §11). Der UX-Workflow muss die Entscheidung treffen.
2. **Vereinsprofil-Dimensionen:** "welche Spielstil-Achsen genau (z.B. Pressing-Intensität, Ballbesitz-Neigung, Umschaltgeschwindigkeit, Linienhöhe)? Robin ist sich noch nicht sicher, Vorschlag folgt in der Architektur-/Modellphase." (§10) Betrifft das Formular-Design von FR-32 direkt.
3. **Deutsche Ligen konkret:** Tiefe (2. Bundesliga, 3. Liga, Regionalligen) hängt am Inventur-Entscheid (§10, FR-44). Betrifft, wie oft Lücken-Zustände in der UI sichtbar werden.

Vom Dokument nicht beantwortet (nichts erfunden, UX-Workflow muss klären):

4. **Accessibility:** Keine Anforderungen zu WCAG, Kontrast, Tastaturbedienung, Screenreadern oder Farbfehlsichtigkeit (relevant bei Treffer-Farbcodierung, Heatmaps, Radar-Overlays).
5. **Layout-Struktur:** Keine Festlegung zu Navigation-Placement (Sidebar vs. Top-Nav) für die 7 Top-Level-Bereiche, Breakpoints oder Ziel-Viewports über "Desktop-Browser, responsive als Qualitätsanspruch" hinaus.
6. **Branding:** Kein Logo, keine Farbwelt, keine Typografie definiert. Nur Referenzen (Sofascore, Partnerfirma, Forebet, SaaS-Dashboards) und Anti-Referenzen (Notebook-Ästhetik, Wett-Portale).
7. **Tabs vs. Sektionen:** Spieldetailseite "in Sektionen bzw. Tabs organisiert" (§4.2), die Wahl ist offen. Ebenso, ob das Spieler-Profil Tabs nutzt (Sofascore-Digest nennt Tabs, die PRD legt es nicht fest). Der "Fit-Tab" aus UJ-3 deutet einen Tab im Profil an, FR-33 verortet ihn nicht explizit.
8. **Vergleichs-Einstieg:** Wie Spieler in den Vergleich gelangen (aus Similar-Player-Liste "legt zwei Kandidaten in den Vergleich", UJ-2) ist als Interaktion nicht spezifiziert (Merkliste? Direktauswahl? Warenkorb-Muster?).
9. **Refresh-UX:** FR-47 definiert den nutzergesteuerten Refresh funktional, aber nicht, wo der Auslöser sitzt und wie Fortschritt/Fehler je Quelle in der UI dargestellt werden.
10. **Prüf-Queue-UX (FR-46):** "bestätigen, ablehnen, manuell zuordnen" ist gefordert, Ort und Gestalt (im Daten-Bereich?) sind offen.
11. **Leerzustände im Detail:** Erklärende Leerzustände sind mehrfach gefordert (FR-1, FR-21, NFR-3), Wortlaut und Gestaltung sind offen.
12. **Foto-Platzhalter:** FR-18 nennt "Foto-Platzhalter" im Profilkopf, ob echte Spielerfotos je Quelle/Rechtslage möglich sind, sagen die Dokumente nicht.
13. **Datums-Navigation konkret:** Sofascore-Digest nennt "Wochentabs", die PRD nur "vor/zurück, Kalender" (FR-2). Ob Wochentabs übernommen werden, ist offen.
14. **Favoriten-Stern:** Der Sofascore-Digest nennt einen Favoriten-Stern je Zeile, die PRD fordert keine Favoriten. Watchlists sind explizit v2 ("bewusst nicht in v1"). Ob ein reduziertes Favorisieren in v1 gehört, ist offen (vermutlich nein, aber unbelegt).
15. **Minuten-Schwellen-Kommunikation:** Schwellen (20/450 Minuten) sind justierbare Annahmen, wie sie dem Nutzer erklärt werden ("zu kurz für Rating", "Stichprobe zu klein" sind als Label gesetzt), Tooltip-/Hilfetexte sind offen.
