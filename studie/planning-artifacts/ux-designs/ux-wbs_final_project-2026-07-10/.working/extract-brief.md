# UX-Extraktion: brief.md + addendum.md (SquadVector)

Quelle: `/mnt/c/dev/wbs_final_project/studie/planning-artifacts/briefs/brief-wbs_final_project-2026-07-10/brief.md` und `addendum.md` (Status: final, erstellt 2026-07-10).

Regel dieser Extraktion: nur, was in den beiden Dokumenten steht. Wörtliche Zitate in Anführungszeichen. Alles, was fehlt, steht unten in den offenen UX-Fragen.

---

## 1. Produkt

**Name:** SquadVector

**Was es ist:** "eine webbasierte Scouting-Plattform, die frei verfügbare Fußballdaten aus mehreren Quellen zu einer Spieler-Datenbank zusammenführt und Data Science darüber legt: positionsbasierte Ähnlichkeitssuche mit entdeckten Unterrollen, ein eigenes Spieler-Rating, Heatmaps, Radar-Vergleiche, Marktwert und Biografie, dazu experimentelle Modelle für Transferpassung und Spielprognose."

**Doppelzweck (prägend für die UX-Ausrichtung):**
- Primär: "Portfolio-Showcase für Bewerbungen. Es soll potenziellen Arbeitgebern in wenigen Minuten belegen, dass Robin Data-Science- und AI-Expertise besitzt und ein modernes, datengetriebenes Produkt end-to-end bauen kann."
- Sekundär (die Produkt-Story): Scouting-Werkzeug für Vereine unterhalb der Topklubs.

**Positionierung / Anspruch:** "Der Kern ist Tiefe. Nicht 'hier sind Statistiken', sondern 'hier ist Analyse, die abbildet, wie eine moderne Scouting-Abteilung denkt'."

**Produkt-Qualitätsanspruch:** "präsentiert als Produkt, nicht als Notebook" und "Validierte Ergebnisse und Produkt-Politur. [...] interaktiv und responsiv, sieht aus wie etwas, das eine Firma ausliefern würde."

**Betriebsmodus:** "Die Anwendung läuft zunächst rein lokal." Daten: "eingefrorener, reproduzierbarer Snapshot statt Live-Abruf im Betrieb."

---

## 2. Nutzer / Personas

Zwei explizit getrennte Publikumsseiten:

**Showcase-Publikum ("der eigentliche Zweck"):**
> "Hiring Manager und technische Gutachter bei Sportdaten-Firmen und Vereinen sowie bei allgemeinen DS/AI-Arbeitgebern. Erfolg heißt, sie gehen überzeugt raus."
- Zeitbudget implizit: das Produkt soll "in wenigen Minuten belegen", was Robin kann. UX muss also schnell Substanz zeigen.
- "Genau diese Tiefe will ein Fachgutachter sehen."

**Produkt-Nutzer ("die Geschichte, die das Produkt erzählt"):**
> "Scouts und Analysten bei Vereinen, vor allem unterhalb der Topliga, die positionsgerechten Vergleich, Passungsbewertung und Transferrisiko-Signale brauchen und keine eigene Datenabteilung haben."
- Problemkontext: "Scouting unterhalb der Topklubs ist noch stark Bauchgefühl und Zettelwirtschaft." Spieler fair vergleichen, Passung einschätzen, Transferrisiko abwägen "passiert manuell oder gar nicht."
- Vision-Persona (geparkt): "Vereine der 4. bis 6. Liga, die sich keine Enterprise-Datenabteilung leisten können."

Keine ausgearbeiteten Personas mit Namen, Zielen oder Skill-Level im Dokument. Kein Hinweis, ob die Scouts datenaffin oder Laien sind (nur indirekt: "keine eigene Datenabteilung", spricht für zugängliche, erklärende UI).

---

## 3. Form-Factor / Plattform

- **Web:** "webbasierte Scouting-Plattform", "modernes React-Frontend, das sich wie ein echtes SaaS-Werkzeug anfühlt."
- **Responsiv:** "interaktiv und responsiv" (unter "Was es besonders macht"). Keine Aussage zu Mobile-First, Tablet oder Breakpoints.
- **Lokal:** läuft "zunächst rein lokal", kein Hosting, "Multi-Tenant-Accounts und Login-Infrastruktur" sind explizit ausgeschlossen (Vision). UX braucht also keinen Auth-Flow.

---

## 4. Screens / Surfaces / Features

Aus Lösung, Umfang (Baureihenfolge) und Addendum abgeleitete UI-Oberflächen. Die Nummerierung folgt der Baureihenfolge im Brief:

### 4.1 Spieler-Sicht (zentraler Screen)
> "Der Nutzer wählt einen Spieler und sieht Leistungshistorie, ein rollenbewusstes Rating, Radar- und Heatmap-Vergleiche, Marktwert und Biografie, eine Liste wirklich ähnlicher Spieler, gefiltert nach Position und entdeckter Unterrolle, sowie experimentelle Panels für Transferpassung und Spielausblick."

Bausteine im Detail:
- **Spieler-Datenbank** (Baustufe 1): "Leistungsdaten, Marktwert und Soft-Facts". Impliziert Suche/Auswahl ("Der Nutzer wählt einen Spieler"), aber kein explizites Browse-/Such-UI beschrieben.
- **Similar-Player-Suche** (Baustufe 2): "Positionsbasierte Similar-Player-Suche mit entdeckten Unterrollen per Clustering". Unterrollen sollen "benennt [sein], die ein Scout wiedererkennt" ("nicht jeder Sechser ist ein Abräumer").
- **Eigenes Spieler-Rating** (Baustufe 3): "gegen Profi-Ratings validiert", "rollenbewusstes Rating".
- **Radar-Charts und Heatmaps mit Vergleich** (Baustufe 4). Addendum: "Radar über Recharts oder visx, Heatmaps über Canvas oder D3. Kein statisches mplsoccer im Frontend." Charts "web-nativ und interaktiv". "Radar-Perzentile" werden im Addendum erwähnt.
- **Transfer-Fit / Vereins-DNA-Score** (Baustufe 6): "Vereine können ein Profil hinterlegen, das Tool bewertet dann, wie gut ein Spieler zu ihnen passt. Das ist der Gedanke hinter Schalkes 'Stats Libuda' und dem DNA-Score." Impliziert ein UI zum Hinterlegen eines Vereinsprofils plus ein Panel/Score am Spieler.
- **Next-Match-Forecast auf Spielerebene** (Baustufe 8): "ehrlich als Verteilung mit Unsicherheit". UX-relevant: Unsicherheit muss visualisiert werden, kein Punktwert.
- **News-NLP-Signal** (Baustufe 9): "als separates Signal, bewusst nicht rating-tragend". UX muss diese Trennung sichtbar machen.
- Panels für Transferpassung und Spielausblick sind explizit als "experimentelle Panels" gelabelt, das legt eine sichtbare Experimentell-Kennzeichnung nahe.

### 4.2 Match-Center (eigener Screen je Spiel)
> "eine vollwertige Detailseite je Spiel nach Sofascore-Vorbild: Ergebnisse und Statistiken, die Event-Timeline mit Toren, Karten und Ein- und Auswechslungen, Spielmomentum, voraussichtliche und reale Aufstellungen, Spieler-Scores pro Spiel und Wetterdaten zum Anpfiff."

Für kommende Partien:
> "liefert das eigene ML-Modell eine Vorhersage im Stil von Forebet: Wahrscheinlichkeiten für Sieg, Unentschieden und Niederlage, ein vorhergesagtes Ergebnis und eine Empfehlung."
- Addendum präzisiert: "Wahrscheinlichkeiten für 1X2 (kalibrierte Klassifikation), vorhergesagtes Ergebnis (z.B. Poisson/Dixon-Coles auf Torraten), optional Over/Under. Benchmark gegen Buchmacherquoten aus MatchHistory."
- "Die Vorhersagen lassen sich gegen historische Buchmacherquoten benchmarken" — ein Benchmark-/Kalibrierungs-Aspekt, der irgendwo sichtbar sein soll ("was die Güte des Modells ehrlich messbar macht").
- Momentum: eigene Berechnung aus WhoScored-Events ("rollierende Angriffs-Intensität oder xT-Fenster").
- Predicted Lineups: eigener ML-Baustein, reale Aufstellungen als Ground Truth.
- Zwei Zustände desselben Screens implizit: vergangenes Spiel (Ergebnis, Timeline, reale Aufstellung) vs. kommendes Spiel (Vorhersage, voraussichtliche Aufstellung).

### 4.3 Vereinsprofil-Eingabe
"Vereine können ein Profil hinterlegen" — ein Eingabe-/Konfigurations-UI, im Dokument nicht weiter beschrieben. (Das kommerzielle "Vereins-Onboarding" ist Vision, aber das Profil-Hinterlegen selbst ist Baustufe 6 der lokalen Version.)

### 4.4 Computer-Vision-Modul (Baustufe 10)
> "Spielstatistiken aus einem einzelnen Kameravideo, mit Erkennung, Tracking und Feldkalibrierung." "Der technisch anspruchsvollste Teil des Projekts", "Computer Vision als eigenes Aushängeschild".
- Addendum: "eigene Pipeline für die Videoanalyse (Objekterkennung, Tracking, Feldkalibrierung per Homographie), getrennt vom Datenquellen-Teil."
- Kein UI beschrieben (Upload? Ergebnisdarstellung? Video-Overlay?). Offene Frage.

### 4.5 Weitere implizite Surfaces (nicht explizit beschrieben)
- Spielersuche/-auswahl (Einstieg in die Spieler-Sicht).
- Navigation zwischen Spieler-Sicht und Match-Center.
- Eine Übersicht/Liste von Spielen als Einstieg ins Match-Center ist nicht beschrieben.
- ID-Mapping-Grauzone: "Grauzone manuell prüfen" (Addendum, technisches Risiko). Ob dafür ein Review-UI entsteht oder das offline passiert, steht nicht im Dokument.

---

## 5. Visuelle / Brand-Hinweise

Direkte Vorbilder (namentlich):
- **Sofascore** als Vorbild für das Match-Center: "nach Sofascore-Vorbild", "vollwertige Detailseite je Spiel".
- **Forebet** als Vorbild für die Vorhersage-Darstellung: "im Stil von Forebet", "Forebet-artige Vorhersage".
- **Schalkes 'Stats Libuda' und der DNA-Score** als konzeptionelles Vorbild für den Transfer-Fit.

Look-and-Feel-Anforderungen:
- "modernes React-Frontend, das sich wie ein echtes SaaS-Werkzeug anfühlt."
- "Trägt den modernen SaaS-Eindruck, komponentenbasiert und dynamisch anpassbar." (Addendum zu Frontend)
- "interaktiv und responsiv, sieht aus wie etwas, das eine Firma ausliefern würde."
- "Modernes SaaS-Frontend über allem." (Baustufe 5)
- Charts: "web-nativ und interaktiv. [...] Kein statisches mplsoccer im Frontend." (Anti-Pattern: statische Matplotlib-Grafiken.)

Ton / Haltung, die in die UX einfließen sollte:
- Ehrlichkeit als wiederkehrendes Motiv: Vorhersagen "ehrlich als Verteilung mit Unsicherheit", "Ehrliche Einordnung: den Quotenmarkt zu schlagen ist unrealistisch. Gut kalibrierte Wahrscheinlichkeiten nahe am Markt sind das erreichbare und aussagekräftige Ziel." Die UI sollte Unsicherheit und Validierung zeigen statt falsche Präzision.
- Experimentelles ist als experimentell gelabelt ("experimentelle Panels", "experimentelle Modelle").
- Scout-Sprache: Unterrollen sollen Namen tragen, "die ein Scout wiedererkennt".

Keine Angaben zu: Farbwelt, Logo, Dark/Light Mode, Typografie, Tonalität der UI-Texte.

---

## 6. Tech-Stack (UI)

Aus dem Addendum (Arbeitsstand):
- **Frontend:** "React mit Next.js, TypeScript, Tailwind CSS, shadcn/ui."
- **Charts:** "Radar über Recharts oder visx, Heatmaps über Canvas oder D3." Web-nativ und interaktiv.
- **Backend (Kontext):** FastAPI (Python), "Stellt alles als API bereit." Frontend konsumiert also eine API, keine direkte Datenanbindung.
- Trennung ist bewusst: "Zwei Schichten, bewusst getrennt, damit die DS-Substanz für Gutachter sichtbar bleibt."

---

## 7. Journeys / Szenarien

Explizit beschriebene Nutzungsszenarien (keine benannten Journeys im Dokument):

**Journey A, Spieler-Analyse (Kern):** "Der Nutzer wählt einen Spieler und sieht Leistungshistorie, ein rollenbewusstes Rating, Radar- und Heatmap-Vergleiche, Marktwert und Biografie, eine Liste wirklich ähnlicher Spieler, gefiltert nach Position und entdeckter Unterrolle, sowie experimentelle Panels für Transferpassung und Spielausblick."

**Journey B, Transfer-Fit:** "Vereine können ein Profil hinterlegen, das Tool bewertet dann, wie gut ein Spieler zu ihnen passt." Zwei Schritte: Profil hinterlegen, dann Passungsbewertung am Spieler sehen.

**Journey C, Match-Analyse (vergangenes Spiel):** Match-Center öffnen, Ergebnisse, Statistiken, Event-Timeline, Momentum, Aufstellungen, Spieler-Scores und Wetter einsehen.

**Journey D, Spielvorhersage (kommendes Spiel):** Vorhersage mit 1X2-Wahrscheinlichkeiten, vorhergesagtem Ergebnis und Empfehlung ansehen, optional Benchmark gegen Buchmacherquoten.

**Journey E, Gutachter-Rundgang (Showcase, implizit):** Ein Hiring Manager soll "in wenigen Minuten" überzeugt werden. Kein geführter Demo-Pfad im Dokument beschrieben, aber der Zweck verlangt, dass die Tiefe schnell auffindbar ist.

**Journey F, Videoanalyse (CV-Modul):** aus einem einzelnen Kameravideo Spielstatistiken ziehen. Ablauf im UI nicht beschrieben.

---

## 8. Constraints

**Deadline:** Keine Deadline in brief.md oder addendum.md genannt. (Memory-Kontext nennt WBS-Abschlussprojekt, aber die Dokumente selbst enthalten kein Datum.)

**Bewertung / Erfolgskriterium:**
- "Erfolg heißt, sie [Hiring Manager und Gutachter] gehen überzeugt raus."
- Beleg "in wenigen Minuten".
- "Genau diese Tiefe will ein Fachgutachter sehen. Mit reinen Lebenslauf-Stichpunkten ist sie nicht belegbar."
- Rating "gegen Profi-Ratings validiert", Ähnlichkeit "gegen [...] bekannte Vergleichsspieler geprüft", Vorhersage gegen Buchmacherquoten benchmarkt ("Brier Score oder Log Loss").

**Scope-Haltung:** "Robin will den vollen Funktionsumfang, der Aufwand ist bewusst kein Kürzungskriterium. 'Umfang' heißt hier Baureihenfolge und Grenzen der lokalen Version, nicht Feature-Streichung." Reihenfolge: "früh etwas Vorzeigbares [...] und die Tiefe darauf gestapelt."

**Datenumfang und Datenrealität (UX-relevant, weil Coverage ungleich ist):**
- Ligen: "Top-5-Ligen Europas plus sinnvoll verwertbare deutsche Ligen."
- "Die reichen Analytics leben von den Big-5, der deutsche Unterbau ist datenärmer (kein Understat, dünneres ID-Mapping, manuelles Liga-Mapping je Quelle)."
- "Der volle Feature-Reichtum (Rollen-Clustering, Radar-Perzentile, validiertes Rating) trägt auf Big-5-Basis am stärksten, die deutschen Ligen kommen als zusätzliche, dünnere Anwendungsschicht dazu." UX-Konsequenz: die UI muss mit teilweise fehlenden Daten je Spieler/Liga umgehen können (Empty/Partial States).
- "Welche Quellen und Felder am Ende tragen, entscheidet die Daten-Inventur anhand echter Coverage, nicht eine Vorfestlegung." Feldliste ist also noch offen.
- "FBrefs Advanced-Statistiken sind seit Januar 2026 entfernt."
- Eingefrorener Snapshot: Daten sind statisch, keine Live-Aktualisierung.
- Unmatched-Strategie: "unsichere Fälle als unmatched führen statt raten." Es wird Spieler mit Lücken geben.

**Sprache:** Nicht definiert. Beide Dokumente sind deutsch, Vorbilder (Sofascore, Forebet) sind international, Zielpublikum umfasst auch allgemeine DS/AI-Arbeitgeber. Keine Festlegung der UI-Sprache im Dokument.

**Accessibility:** Nicht erwähnt. Nur "responsiv" ist gefordert.

**Ausgeschlossen (lokale Version):** "echtes Hosting, Multi-Tenant-Accounts und Login-Infrastruktur, Live-Produktiv-Datenpipelines sowie die Lizenz- und Datenschutzklärung für kommerzielle Nutzung."

---

## 9. Offene UX-Fragen

Nicht im Brief oder Addendum beantwortet:

1. **UI-Sprache:** Deutsch, Englisch oder beides? Dokumente sind deutsch, Showcase-Publikum umfasst internationale bzw. allgemeine DS/AI-Arbeitgeber.
2. **Einstieg und Navigation:** Was ist die Startseite? Wie findet der Nutzer einen Spieler (Suche, Browse, Filter nach Liga/Position)? Wie ist die Informationsarchitektur zwischen Spieler-Sicht, Match-Center, Vereinsprofil und CV-Modul?
3. **Match-Center-Einstieg:** Gibt es eine Spieltags-/Ligenübersicht oder Spielliste als Einstieg, oder nur den Direktzugriff auf eine Detailseite?
4. **Gutachter-Journey:** Soll es einen geführten Showcase-Pfad geben (Demo-Tour, "About this project"-Ebene, Methodik-Erklärungen in der UI), damit die "wenigen Minuten" gelenkt sind? Soll die DS-Substanz (Validierung, Kalibrierung, Modell-Metriken) in der UI sichtbar sein oder nur in Docs?
5. **CV-Modul-UI:** Video-Upload? Fortschrittsanzeige für die Pipeline? Darstellung der Ergebnisse (Overlay auf Video, Statistik-Tabellen, generierte Heatmaps)?
6. **Vereinsprofil-UI:** Welche Felder umfasst das Profil, wie wird es angelegt und bearbeitet, gibt es mehrere Profile?
7. **Umgang mit Datenlücken:** Wie zeigt die UI dünnere Coverage (deutsche Ligen, unmatched Spieler, fehlende Felder)? Degradierte Ansichten, Hinweis-Badges, ausgeblendete Panels?
8. **Kennzeichnung "experimentell":** Wie werden die experimentellen Panels (Transferpassung, Spielausblick, News-NLP) visuell von den validierten Kernfeatures abgegrenzt?
9. **Unsicherheits-Darstellung:** Wie wird "Verteilung mit Unsicherheit" (Spieler-Forecast) und Kalibrierung (Match-Vorhersage vs. Quoten) konkret visualisiert?
10. **Vergleichs-Interaktion:** Radar- und Heatmap-"Vergleich": wie viele Spieler gleichzeitig, wie wird der Vergleichsspieler gewählt, Overlay oder Side-by-Side?
11. **Responsive-Ziel:** "responsiv" ist gefordert, aber ohne Zielgeräte. Desktop-first (Scout am Arbeitsplatz, Gutachter am Laptop) oder echtes Mobile-Szenario?
12. **Accessibility-Anspruch:** Kein Kriterium genannt. Zielniveau (z.B. WCAG AA, Farbkontraste in Charts, Tastaturbedienung) ist offen.
13. **Dark/Light Mode, Farbwelt, Branding:** Nichts definiert, kein Logo, keine Markenfarben. Sofascore/Forebet sind funktionale Vorbilder, keine Stil-Vorgaben.
14. **News-NLP-Darstellung:** "separates Signal, bewusst nicht rating-tragend": wo und wie erscheint es (eigener Tab, Seitenpanel, Feed am Spieler)?
15. **ID-Mapping-Grauzone:** Braucht das manuelle Prüfen der Grauzone ein eigenes (internes) UI oder passiert das offline außerhalb des Produkts?
16. **Deadline und Bewertungskriterien der WBS-Abgabe:** In den beiden Dokumenten nicht enthalten.
17. **Wetter-Darstellung:** "Wetterdaten zum Anpfiff" genannt, aber Umfang und Platzierung offen.
18. **Empfehlung bei der Vorhersage:** Forebet-artig gibt es "eine Empfehlung". Wording und verantwortungsvolle Darstellung (kein Wett-Tipp-Charakter?) sind offen.
