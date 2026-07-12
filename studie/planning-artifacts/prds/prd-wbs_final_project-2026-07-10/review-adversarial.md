# Adversarialer Review: PRD SquadVector

Reviewte Artefakte: `prd.md` und `addendum.md` (Stand 2026-07-10).
Modus: zynisch-adversarial. Ziel war, die PRD zu brechen: Widersprüche, Glossar-Verstöße, untestbare Konsequenzen, UJ-Behauptungen ohne tragendes FR, Datenlücken, Baureihenfolge-Löcher. Keine Stilkritik.

Kalibrierung: Portfolio-Showcase, solo, lokal, 4 Wochen. Findings zielen auf Substanz und Downstream-Tauglichkeit (UX, Architektur, Epics), nicht auf Enterprise-Vollständigkeit.

---

## Findings

### F-1 (HIGH) Baureihenfolge widerspricht FR-Abhängigkeiten: Schritt 3 braucht Artefakte aus Schritt 4, 5 und 9

**Ort:** §8.1 Baureihenfolge vs. FR-17, FR-18, FR-20, FR-23, FR-37.

**Zitat:** §8.1: "3. Spieler-Profil und Suche (4.4). 4. SV-Rating (4.6) [...] 5. Similar-Player, Rollen [...] 9. News-Signal (4.9)."
FR-17: "Suche nach Name mit Filtern: Positionsgruppe, **Rolle**, [...]" und "Spalten mindestens [...] **SV-Saisonrating**".
FR-18: "Positionsgruppe und **Rolle**". FR-20: "je Spiel [...] **SV-Match-Rating**". FR-23: "Zeitreihe des **SV-Ratings**". FR-37: "Das Spieler-Profil zeigt aktuelle Schlagzeilen".

**Problem:** Schritt 3 baut das Spieler-Profil samt Suche komplett, aber vier seiner FRs hängen von Ergebnissen späterer Schritte ab: Rolle (Schritt 5), SV-Rating in drei Ausprägungen (Schritt 4), News-Feed (Schritt 9). Schritt 2 hat einen expliziten Carve-out ("4.1, 4.2 ohne Vorhersage-Teile"), Schritt 3 hat keinen. Wer daraus Epics schneidet, definiert entweder Schritt 3 unerfüllbar oder erfindet den Carve-out selbst, und genau solche stillen Erfindungen soll eine PRD verhindern.

**Fix:** Schritt 3 analog zu Schritt 2 einschränken: "Spieler-Profil und Suche (4.4) ohne Rolle, SV-Rating-Anteile und News-Panel, diese Slots werden in Schritt 4, 5 und 9 nachgerüstet." Alternativ die betroffenen Teil-Konsequenzen explizit den späteren Schritten zuordnen.

---

### F-2 (HIGH) SV-Rating ist per Definition rollenspezifisch, wird aber vor den Rollen gebaut, und FR-28 zieht sich stillschweigend auf positionsspezifisch zurück

**Ort:** Glossar "SV-Rating", §4.6 Beschreibung, FR-28, §8.1 Schritte 4 und 5.

**Zitat:** Glossar: "SV-Rating — [...] **positions- und rollenspezifisch** berechnet". §4.6: "positions- und rollenspezifisch, per-90-normalisiert". FR-28 Konsequenz: "Ratings sind **je Positionsgruppe** berechnet". §8.1: "4. SV-Rating (4.6) [...] 5. Similar-Player, **Rollen**, Radar, Vergleich (4.5)."

**Problem:** Doppelter Bruch. Erstens Baureihenfolge: Ein rollenspezifisches Rating (Schritt 4) kann nicht vor dem Rollen-Clustering (Schritt 5) existieren. Zweitens interne Inkonsistenz: Die testbare Konsequenz von FR-28 prüft nur Positionsgruppen-Spezifik, während Glossar und Feature-Beschreibung Rollen-Spezifik behaupten. Ein Test nach FR-28 wird grün, obwohl die Glossar-Definition verletzt ist. Downstream wird die Architektur eine der beiden Definitionen wählen müssen und die PRD sagt nicht welche.

**Fix:** Entscheiden und konsistent machen. Empfehlung: SV-Rating v1 positionsspezifisch definieren (Glossar und §4.6 anpassen), Rollen-Verfeinerung als explizite zweite Ausbaustufe nach Schritt 5 benennen. Oder Schritte 4 und 5 tauschen bzw. zusammenlegen und FR-28 um eine Rollen-Konsequenz ergänzen.

---

### F-3 (HIGH) FR-38 verbietet News-Einfluss auf Vorhersagen, das Addendum füttert die Aufstellungs-Prognose mit News-Verletzungssignalen

**Ort:** FR-38 vs. Addendum "Modell-Ansätze" (voraussichtliche Aufstellung) vs. FR-9, plus §8.1 Schritte 8 und 9.

**Zitat:** FR-38 Konsequenz: "Tags [...] fließen nachweislich **nicht in SV-Rating, Fit-Score oder Vorhersagen** ein." Addendum: "Voraussichtliche Aufstellung: Klassifikation je Kaderspieler [...] aus historischen Aufstellungen, Minuten, Sperren, **News-Verletzungssignalen**". FR-9: "die voraussichtliche Aufstellung (als **Prognose** gekennzeichnet, mit Konfidenz)".

**Problem:** Die Aufstellungs-Prognose ist nach dem Sprachgebrauch der PRD eine Vorhersage (FR-9 nennt sie Prognose, §9 SM-5 misst sie wie ein Vorhersagemodell). Damit widersprechen sich PRD und Addendum direkt: Entweder News-Tags fließen nirgends in Vorhersagen ein, dann ist der Addendum-Modellansatz verboten, oder sie fließen ein, dann ist die FR-38-Konsequenz falsch formuliert. Obendrauf ein Baureihenfolge-Loch: Schritt 8 (Aufstellungs-Prognose) läge vor Schritt 9 (News-Signal), das Verletzungs-Feature existiert zum Bauzeitpunkt noch nicht.

**Fix:** FR-38 präzisieren, was gemeint ist: "fließen nicht in SV-Rating, Fit-Score oder die 1X2-Spielvorhersage ein, Ausnahme: Verletzungs-/Sperren-Tags dürfen die Aufstellungs-Prognose speisen." Und im Addendum bzw. §8.1 festhalten, dass das News-Feature der Aufstellungs-Prognose erst nach Schritt 9 nachgerüstet wird (v1 der Prognose ohne News-Signal).

---

### F-4 (HIGH) FR-21 Heatmap-Fallback verlangt "eigene Dichte-Berechnung aus Roh-Eventdaten", die es laut Addendum praktisch nicht gibt

**Ort:** FR-21 zweite Konsequenz vs. Addendum "Datenpfade je Feature" und "Betriebs-Realität".

**Zitat:** FR-21: "Fällt die primäre Heatmap-Quelle aus [...], greift ein zweiter Bezugsweg (**eigene Dichte-Berechnung aus Roh-Eventdaten**), bevor eine Lücke entsteht." Addendum: "Heatmaps: **ausschließlich Sofascore** [...]. Tiefste Events: WhoScored (**langsam, fragil**)" und "WhoScored: Erstrequest ~117s [...], danach 10 bis 15s pro Spiel. **Nur gezielt einsetzen**."

**Problem:** Der Fallback ist als bestätigte Anforderung im Annahmen-Index verankert ("Heatmap-Fallback als Anforderung"), aber die einzige Quelle für positionsbezogene Roh-Events ist WhoScored, das laut Addendum selbst die fragilste Quelle im Katalog ist und nur punktuell nutzbar. Ein Fallback, der fragiler ist als die Primärquelle, ist keiner. Sofascore-Incidents (Tore, Karten, Wechsel) tragen keine Felddaten, Understat liefert nur Schüsse. Für eine Saison-Heatmap eines beliebigen Spielers ist der versprochene zweite Bezugsweg mit dem dokumentierten Datenbestand nicht baubar.

**Fix:** Entweder den Fallback ehrlich herabstufen (dritte Konsequenz reicht: erklärende Lücken-Kennzeichnung, das deckt UJ-2 bereits ab) oder die Datengrundlage benennen, aus der die Dichte-Berechnung real gespeist wird (z.B. StatsBomb Open Data, dann aber nur für deren Wettbewerbe, was dazustehen hat). Aktuell verspricht die PRD eine Robustheit, die das Addendum dementiert.

---

### F-5 (MEDIUM) Wetter für anstehende Spiele hat keine Datenquelle: der Datenpfad nennt nur das Open-Meteo-Archiv

**Ort:** FR-5, FR-16, UJ-4 vs. Addendum "Datenpfade je Feature".

**Zitat:** UJ-4: "die Forebet-artige Tabelle des Wochenendes: 1X2-Wahrscheinlichkeiten, vorhergesagtes Ergebnis, Empfehlung, **Wetter**." FR-16: "Anstoß, Teams, 1X2-Prozente, Tipp, vorhergesagtes Ergebnis, **Wetter**." Addendum: "Wetter: **Open-Meteo Archive** plus Geocoding".

**Problem:** Das Archiv liefert historisches Wetter. UJ-4 und FR-16 zeigen Wetter für Spiele am kommenden Wochenende, das ist eine Forecast-Abfrage. Zusätzlich nutzt das 1X2-Modell laut Addendum Wetter als Feature, auch das braucht für anstehende Spiele Prognosewerte. Die Quelle dafür fehlt im dokumentierten Datenpfad. Open-Meteo hat eine Forecast-API, aber die steht nirgends, und "die Inventur entscheidet" (FR-44) greift hier nicht, weil eine nicht gelistete Quelle nicht inventarisiert wird.

**Fix:** Im Addendum-Datenpfad ergänzen: Open-Meteo Forecast-API für anstehende Spiele, Archive für historische. Ein Satz genügt.

---

### F-6 (MEDIUM) FR-27 widerspricht der eigenen Feature-Beschreibung: "Torwart wird nie mit Stürmer verglichen" vs. Cross-Positionsgruppen-Vergleich nach Bestätigung

**Ort:** §4.5 Beschreibung vs. FR-27 Konsequenz.

**Zitat:** §4.5: "**Torwart wird nie mit Stürmer verglichen**, Linksverteidiger nicht mit Rechtsaußen." FR-27 Konsequenz: "Vergleich über Positionsgruppen hinweg **erfordert eine explizite Bestätigung** mit Warnhinweis."

**Problem:** "Nie" und "nach Bestätigung möglich" schließen sich aus. Die FR-Konsequenz erlaubt genau das, was die Beschreibung kategorisch ausschließt. UX und Epics können daraus zwei verschiedene Produkte bauen: hartes Verbot oder Warn-Dialog.

**Fix:** Beschreibung präzisieren: "Similar-Player und Radar-Perzentile arbeiten strikt innerhalb der Positionsgruppe (FR-25, FR-26). Der manuelle Vergleich (FR-27) erlaubt Cross-Positionsgruppen-Vergleiche nur nach expliziter Bestätigung." Damit gilt "nie" für die automatischen Features und die Konsequenz von FR-27 bleibt.

---

### F-7 (MEDIUM) Empfehlung und vorhergesagtes Ergebnis stammen aus zwei Modellen, ihre Konsistenz zueinander ist nirgends gefordert, und FR-13 referenziert "Torraten", die die PRD nie einführt

**Ort:** FR-13, Glossar "Spielvorhersage"/"Empfehlung" vs. Addendum "Modell-Ansätze".

**Zitat:** FR-13 Konsequenz: "Das vorhergesagte Ergebnis ist konsistent mit den **Torraten des Modells**." Addendum: "1X2: kalibrierte Klassifikation [...] **plus Torraten-Modell (Poisson/Dixon-Coles)** fürs vorhergesagte Ergebnis".

**Problem:** Zwei Löcher. Erstens: Der Begriff "Torraten" existiert in der PRD nur in dieser einen Konsequenz, ohne Glossar-Eintrag und ohne FR, das ein Torraten-Modell fordert. Die Konsequenz testet ein Konstrukt, das die PRD nicht definiert, das ist ohne Addendum-Lektüre nicht testbar. Zweitens: Klassifikator (Empfehlung) und Poisson-Modell (Ergebnis) können divergieren, etwa Empfehlung "Unentschieden" bei vorhergesagtem Ergebnis 2:1. Die Tabelle aus FR-16 zeigt beide nebeneinander, ein sichtbarer Selbstwiderspruch wäre für ein Showcase, das mit "ehrlicher Evaluation" wirbt, peinlich. Keine Konsequenz fordert Konsistenz zwischen Empfehlung und vorhergesagtem Ergebnis.

**Fix:** In FR-13 eine Konsistenz-Konsequenz ergänzen ("Das vorhergesagte Ergebnis widerspricht der Empfehlung nicht: der Ausgang des vorhergesagten Ergebnisses entspricht dem empfohlenen Ausgang, andernfalls wird die Divergenz gekennzeichnet") und "Torraten" entweder im Glossar definieren oder die Konsequenz modellneutral formulieren ("konsistent mit den 1X2-Wahrscheinlichkeiten").

---

### F-8 (MEDIUM) Snapshot ist laut Glossar "eingefroren", laut FR-47 wird er per Refresh aktualisiert, und FR-48 hängt blockierende Freigabe-Checks an jede Snapshot-Erstellung

**Ort:** Glossar "Snapshot" vs. FR-45, FR-47, FR-48.

**Zitat:** Glossar: "Snapshot — **eingefrorener**, versionierter lokaler Datenbestand". FR-47: "Ein nutzergesteuerter Refresh **aktualisiert** aktuelle Spieltage, Vorhersagen und News". FR-48: "Checks laufen je Snapshot-Erstellung [...], kritische Befunde **blockieren die Snapshot-Freigabe**."

**Problem:** Die Beziehung zwischen Refresh und Snapshot-Version ist ungeklärt. Schreibt der Refresh in den bestehenden Snapshot, ist der nicht mehr eingefroren und die Reproduzierbarkeit (NFR-4) wackelt. Erzeugt jeder Refresh eine neue Snapshot-Version, dann läuft nach FR-48 jedes Mal die Qualitäts-Suite mit Blockade-Recht, und ein Samstagabend-Refresh (UJ-2) kann an einem unbeteiligten kritischen Befund scheitern, was FR-47 ("Ausfall [...] bricht den Lauf nicht ab") konterkariert. Die Epics für 4.11 brauchen hier eine Entscheidung, die die PRD schuldig bleibt.

**Fix:** Semantik festlegen, ein Absatz in 4.11 reicht. Vorschlag: Refresh schreibt in eine inkrementelle Refresh-Schicht über dem eingefrorenen Basis-Snapshot, FR-48-Freigabe-Checks gelten nur für Basis-Snapshot-Erstellung, Refresh-Läufe bekommen leichte Plausibilitäts-Checks ohne Blockade.

---

### F-9 (MEDIUM) Fit-Score "stilistisch" und Vereinsprofil-Autovorschlag haben nach dem FBref-Opta-Verlust keine belegte Datenbasis, UJ-3 verschärft das mit einem Regionalligisten

**Ort:** FR-32, FR-33, UJ-3 vs. Addendum "Datenpfade" und offene Frage 2.

**Zitat:** FR-33: "stilistisch: **Spielstil-Abgleich**". FR-32: "Teile des Profils können aus den **Daten des Vereins** vorbefüllt werden." UJ-3: "Jonas hat das Vereinsprofil **seines Klubs** [Regionalligist] hinterlegt (Spielstil, ...)." Addendum: "FBref klassische Stats (**seit 01/2026 ohne Opta-Advanced**)". §7: "Kein Einbinden historischer FBref-Advanced-Dumps."

**Problem:** Spielstil-Dimensionen (Pressing-Intensität, Linienhöhe etc., §10 Frage 2) brauchen Advanced-Team-Metriken. FBref liefert die nicht mehr, der historische Dump ist per Nicht-Ziel verboten, Understat (PPDA) deckt nur Big-5. Für den Regionalliga-Klub aus UJ-3 existiert im gesamten Datenkatalog keine Spielstil-Quelle, der Auto-Vorschlag aus FR-32 kann dort nichts vorbefüllen und der stilistische Teilscore vergleicht Spieler-Stil gegen ein manuell gesetztes Bauchgefühl-Profil. Das ist okay, wenn es so gemeint ist, aber die offene Frage 2 fragt nur nach den Dimensionen, nicht nach deren Datenverfügbarkeit je Liga.

**Fix:** Offene Frage 2 erweitern: "welche Spielstil-Achsen und aus welchen Quellen sind sie je Liga befüllbar, unterhalb welcher Liga ist das Profil rein manuell". FR-32-Konsequenz ergänzen: "Für Vereine ohne Datenbasis ist der Auto-Vorschlag deaktiviert und als solcher gekennzeichnet."

---

### F-10 (LOW) Glossar-Verstoß: FR-16 sagt "Tipp", das Glossar definiert "Empfehlung"

**Ort:** FR-16 vs. Glossar "Empfehlung".

**Zitat:** FR-16: "Anstoß, Teams, 1X2-Prozente, **Tipp**, vorhergesagtes Ergebnis, Wetter."

**Problem:** "Tipp" ist nirgends definiert. Ist es die Empfehlung (wahrscheinlichster Ausgang) oder etwas Drittes neben Empfehlung und vorhergesagtem Ergebnis? In einer Tabelle, die ohnehin schon zwei Vorhersage-Artefakte zeigt, erzeugt ein dritter undefinierter Begriff Downstream-Rätselraten. Gleiche Klasse, kleiner: "Match-Log" (FR-20, FR-23) und "Verfügbarkeits-Heuristik" (FR-35) sind nirgends definiert.

**Fix:** In FR-16 "Tipp" durch "Empfehlung" ersetzen. "Match-Log" ins Glossar aufnehmen (ein Satz), "Verfügbarkeits-Heuristik" in FR-35 in einem Halbsatz definieren (z.B. Vertragsende-Nähe plus Marktwert vs. Budget).

---

### F-11 (LOW) FR-3 und FR-16 behandeln Spiele ohne Vorhersage unterschiedlich

**Ort:** FR-3 vs. FR-16.

**Zitat:** FR-3: "Spiele ohne Vorhersage (Datenlage unzureichend) zeigen **kein Badge** und keinen Fehler." FR-16: "Ein Bereich mit **allen anstehenden Spielen** als dichte, scanbare Tabelle".

**Problem:** FR-3 räumt ein, dass manche anstehenden Spiele keine Vorhersage haben. FR-16 verspricht alle anstehenden Spiele in einer Tabelle, deren Spalten (1X2-Prozente, Tipp, Ergebnis) genau diese Vorhersage voraussetzen. Was in der Zeile eines vorhersagelosen Spiels steht, ist unspezifiziert.

**Fix:** FR-16-Konsequenz ergänzen: "Spiele ohne Vorhersage erscheinen in der Tabelle mit gekennzeichneten Leerspalten (analog FR-3), nicht gar nicht."

---

### F-12 (LOW) FR-12-Konsequenz spezifiziert Nach-Abpfiff-Verhalten, das der FR-Text und die 4.2-Beschreibung ausschließen

**Ort:** FR-12 vs. §4.2 Beschreibung.

**Zitat:** FR-12: "**Bei anstehenden Spielen** zeigt die Detailseite das volle Vorhersage-Panel". Konsequenz: "**Nach Abpfiff**: Panel zeigt Vorhersage vs. tatsächliches Ergebnis". §4.2: "Bei anstehenden Spielen **tritt an die Stelle der Ergebnis-Sektionen** das Vorhersage-Panel."

**Problem:** Laut Beschreibung ersetzt das Panel die Ergebnis-Sektionen nur vor Anpfiff. Nach Abpfiff kommen die Ergebnis-Sektionen zurück, und wo dann das "Vorhersage vs. Ergebnis"-Panel lebt, sagt niemand. Der FR-Titel verspricht weniger als seine Konsequenz testet.

**Fix:** FR-12-Text erweitern: "Bei anstehenden Spielen das volle Vorhersage-Panel, bei beendeten Spielen mit vorliegender Vorhersage eine kompakte Vorhersage-vs.-Ergebnis-Sektion." Platzierung dem UX-Schritt überlassen.

---

### F-13 (LOW) UJ-2-Edge-Case setzt Viertliga-Spielerprofile voraus, deren Datenabdeckung die PRD selbst als offen deklariert

**Ort:** UJ-2 vs. §10 Frage 1.

**Zitat:** UJ-2: "Für einen **Viertliga-Spieler** fehlen Heatmap und xG, das Profil zeigt die verfügbaren Basisdaten". §10: "Datenlage fällt **unterhalb der 3. Liga stark ab**, die Inventur (FR-44) liefert die Entscheidungsgrundlage."

**Problem:** Die Journey behauptet, dass für Regionalliga-Spieler überhaupt Profile mit Basisdaten existieren (Bio, Marktwert, Einsätze). Ob die Regionalliga in den Abdeckungsumfang kommt, entscheidet laut offener Frage 1 erst die Inventur. Fällt die Entscheidung gegen die Regionalliga, ist der Edge Case der Journey gegenstandslos, und mit ihm ein Stück der Jonas-Persona (Scout eines Regionalligisten, der Viertliga-Spieler sichtet).

**Fix:** Den Edge Case konditional formulieren ("für einen Spieler einer schwach abgedeckten Liga") oder in Frage 1 festhalten, dass mindestens transfermarkt-Basisdaten (Bio, Marktwert, Transfers) für Regionalliga-Spieler gesetzt sind und nur die Leistungsdaten-Tiefe offen ist. Letzteres ist mit transfermarkt-datasets (CC0) vermutlich sogar haltbar, dann bitte so hinschreiben.

---

## Nicht beanstandet (geprüft und für tragfähig befunden)

- FR-2 Live-Status vs. Snapshot-Betrieb: sauber aufgelöst (Datenstand sichtbar, kein Live-Polling, bestätigt).
- Nicht-Ziel "keine Exporte" vs. Reports (FR-15, FR-30, FR-44): Reports leben in der App (§5.1 Bereich "Daten"), kein Widerspruch.
- SM-3 (95 Prozent Auto-Match) gegen reep-Coverage von 26 bis 47 Prozent: ambitioniert, aber mit RapidFuzz-Fallback (Geburtsdatum 93,4 Prozent gefüllt) und SM-C2 als Gegen-Metrik konsistent konstruiert.
- FR-34 NULL-Semantik (Ablöse unbekannt vs. 0) korrespondiert sauber mit FR-22 und FR-48.
- NFR-2-Zahlen (8,5 Requests/Minute via 7s-Delay) rechnen sich korrekt.
- Baureihenfolge-Carve-out in Schritt 2 ("ohne Vorhersage-Teile") und Schritt 8 (FR-9 Prognose-Teil) zeigt, dass das Muster bekannt ist. Es fehlt nur in Schritt 3 (siehe F-1).

## Gesamturteil

Die PRD ist für ein Solo-Showcase ungewöhnlich diszipliniert (Glossar, testbare Konsequenzen, Annahmen-Index, Gegen-Metriken), aber sie hat vier harte Löcher: die Baureihenfolge von Schritt 3 ist ohne stille Nacharbeit unbaubar (F-1), die SV-Rating-Definition widerspricht sich selbst und der Reihenfolge (F-2), FR-38 und der Addendum-Modellansatz zur Aufstellungs-Prognose schließen sich aus (F-3) und der bestätigte Heatmap-Fallback verspricht Daten, die das eigene Addendum dementiert (F-4). Alle vier sind mit gezielten Ein-Absatz-Fixes heilbar, sollten aber vor dem UX- und Architektur-Schritt gefixt werden, weil sie genau die Stellen sind, an denen Downstream-Workflows sonst eigene Entscheidungen erfinden.
