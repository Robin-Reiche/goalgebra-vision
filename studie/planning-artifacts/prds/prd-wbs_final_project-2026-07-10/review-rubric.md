# PRD Quality Review — SquadVector

## Overall verdict

Die PRD ist substanzhaltig, entscheidungsreif und downstream-tauglich: 48 FRs mit testbaren Konsequenzen, ein konsistentes Glossar, produktspezifische NFRs und ehrliche Gegen-Metriken tragen die Showcase-These sauber bis in Epics und Architektur. Zwei Risiken bleiben: Der Erstkontakt-Pfad des wichtigsten Nutzers (UJ-1: README, Demo-Video, Setup) ist durch keine FR gedeckt und die 4-Wochen-Timebox taucht nirgends auf, obwohl "voller Funktionsumfang ist gesetzt" (§8) ohne explizites Kürzungsprotokoll dasteht.

## Decision-readiness — strong

Entscheidungen stehen als Entscheidungen im Text, durchgängig mit "(bestätigt)" markiert (FR-2 Snapshot statt Live-Polling, FR-28 Skala 1 bis 10, FR-32 Umsetzungsform, §7 kein eigenes xG-Modell). Das Addendum listet abgelehnte Alternativen mit Begründung (Streamlit, GDELT, FBref-Advanced-Dump), also mit dem, was aufgegeben wurde, nicht nur mit dem Gewählten. Die Offenen Fragen in §10 sind echt offen: Liga-Tiefe hängt an der Inventur (FR-44), Vereinsprofil-Dimensionen sind explizit unentschieden mit benanntem Entscheidungsort. Der einzige `[NOTE FOR PM]` (§8.2) sitzt an einer realen Spannung (Login/Hosting "emotional vorgemerkt") und gibt eine Richtung vor (Read-only-Hostingpfad vor Multi-Tenant). Keine Findings.

## Substance over theater — strong

Die Personas sind knapp und arbeiten: Jonas' Edge Case in UJ-2 (Viertliga-Spieler ohne Heatmap/xG) wird in FR-20 und FR-21 explizit realisiert, Sandras Klimax ("echte Modelle mit ehrlicher Evaluation") treibt FR-15 und FR-30. Die NFRs sind das Gegenteil von Boilerplate: NFR-2 nennt "FBref max. 8,5 Requests/Minute via 7s-Delay", NFR-3 benennt die fragilen Quellen namentlich. Die Vision ist produktspezifisch (Sofascore-Einstieg, Unterrollen, Kalibrierung), nicht austauschbar. Einziger Furniture-Kandidat: das JTBD "Als Robin (Builder)" (§2.1) treibt keine Entscheidung, ist aber harmlos klein. Keine Findings.

## Strategic coherence — strong

Die These ist klar und wird durchgehalten: Ein Showcase, das die volle DS-Kette in Minuten belegt, mit Schwerpunkt ML/DL/CV (§1). Die Baureihenfolge (§8.1) folgt der These ("früh etwas Vorzeigbares"), nicht der Bequemlichkeit. Die Success Metrics messen Modellqualität statt Aktivität (Spearman, Brier vs. Baselines, Fehlmatch-Quote) und SM-C1/SM-C2 sind echte Gegen-Metriken mit klarer Haltung ("Unmatched ist besser als falsch gematcht").

### Findings
- **low** Spieler-Forecast und News-Signal hängen ohne Anker (§4.8, §4.9) — Beide Features haben als einzige weder ein "Realisiert UJ-x" noch eine SM, ihre Existenzbegründung bleibt implizit ("Showcase-Breite"). *Fix:* Einen Satz Begründung je Feature ergänzen (welchen Beleg der These liefern sie) oder sie einem UJ-Beat zuordnen, sonst sind sie die ersten Kandidaten für stille Deprioritisierung in den Epics.

## Done-ness clarity — strong

Für 48 FRs durchgehend "Konsequenzen (testbar)" mit überwiegend echten Prüfbedingungen: FR-13 ("summieren sich auf 100 Prozent, Rundung ±1 Punkt"), FR-34 ("transfer_fee NULL ist nicht 0"), FR-47 ("wiederholter Refresh ohne neue Spiele löst keine erneuten Quell-Requests aus"). Leerzustände und Degradation sind je FR benannt statt pauschal. Drei Unschärfen bleiben, die Story-Erstellung raten lassen würden.

### Findings
- **medium** Minuten-Schwelle mehrfach verwendet, nie beziffert (§4.2 FR-10, §4.5 FR-24, §4.6 FR-28/FR-29) — "ausreichende Einsatzminuten", "Minuten-Schwelle", "Mindest-Einsatzzeit" tragen vier FRs, ohne Wert und ohne `[ANNAHME]`-Tag, obwohl sonst jede Setzung getaggt ist. *Fix:* Eine zentrale Schwellen-Annahme setzen (z.B. Match-Rating ab 20 Minuten, Rolle/Saison-Rating ab 450 Minuten) und in den Annahmen-Index aufnehmen, justierbar im Modell-Review.
- **low** "Ausreichende Datenlage" für das Vorhersage-Badge undefiniert (§4.1 FR-3) — Wann ein anstehendes Spiel kein Badge bekommt, bleibt offen und ist nicht testbar. *Fix:* Kriterium benennen (z.B. Wettbewerb vom 1X2-Modell abgedeckt und Feature-Vollständigkeit über Schwelle).
- **low** Ablehnung vs. Warnung beim Video-Upload unentschieden (§4.10 FR-40) — "verständliche Ablehnung bzw. Warnung" lässt offen, welche Verstöße blockieren und welche nur warnen. *Fix:* Die Grenze ziehen (z.B. Format/Größe blockiert, erkannter falscher Aufnahmewinkel warnt mit Fortfahren-Option).

## Scope honesty — adequate

Die Nicht-Ziele (§7) arbeiten wirklich (kein Wettprodukt, kein Live-Ticker, kein eigenes xG, keine Exporte, je mit Begründung oder Bestätigungs-Marker). `[ANNAHME]`-Tags sind sparsam und sitzen an echten Setzungen, der Index in §11 trennt sauber Bestätigtes von Offenem. Zwei Omissionen muss der Leser aber erschließen, und beide betreffen den Kern des Projekts.

### Findings
- **high** Der Erstkontakt-Pfad von UJ-1 hat keine FR-Abdeckung (§2.3 UJ-1) — Sandra "liest das README, startet die App lokal oder sieht das Demo-Video", aber keine FR fordert README, Setup-in-X-Minuten oder Demo-Video. NFR-4 ("dokumentierte Umgebung") streift nur das Setup. Für ein Portfolio-Showcase ist genau diese Verpackung das thesis-tragende Erlebnis: Epics, die aus dieser PRD entstehen, planen die komplette App, aber nie den Moment, der die Einladung zum Gespräch auslöst. *Fix:* Ein kleines Feature "Showcase-Verpackung" mit 2 bis 3 FRs (README mit Architektur- und Modell-Überblick, dokumentierter Setup-Pfad mit Zielzeit, Demo-Video) oder ein explizites Statement, dass dies außerhalb der PRD separat geplant wird.
- **medium** Timebox fehlt, Vollumfang ohne Kürzungsprotokoll (§8) — "Voller Funktionsumfang ist gesetzt, der Aufwand ist kein Kürzungskriterium" steht ohne die 4-Wochen-Realität daneben, die Baureihenfolge impliziert eine Kürzungsleiter, deklariert sie aber nicht. Downstream weiß niemand, was "v1 fertig" heißt, wenn die Zeit vor Stufe 10 endet. *Fix:* Timebox nennen und §8.1 explizit als Kürzungsleiter deklarieren ("v1 endet an der Stufe, die die Zeit erreicht, jede abgeschlossene Stufe ist vorzeigbar").

## Downstream usability — strong

Das Glossar deckt jedes tragende Domänen-Nomen und wird diszipliniert verwendet (Similar-Player-Liste, SV-Rating, Positionsgruppe vs. Rolle konsistent über FRs, UJs und SMs). FR-1 bis FR-48, SM-1 bis SM-5 plus SM-C1/C2, UJ-1 bis UJ-5: lückenlos, eindeutig, und die Querverweise lösen auf ("Realisiert UJ-x" je Feature, "Validiert FR-x" je SM, FR-12 → 4.3). Jeder UJ hat einen benannten Protagonisten mit Kontext inline. Das Addendum liefert Architektur und UX genau das, was die PRD bewusst auslagert (Datenpfade, Modell-Ansätze, Betriebs-Realität). Für eine Chain-top-PRD ist das die richtige Investitionstiefe. Keine Findings.

## Shape fit — strong

Konsumentenartiges Produkt mit echter UX-Fläche, Chain-top vor UX/Architektur/Epics: UJs mit Protagonisten sind hier load-bearing und vorhanden. Die Solo-Portfolio-Kalibrierung ist explizit gemacht statt still unterlaufen: §9 "bewusst schlank gehalten (Showcase-Projekt ohne Benotung) ... keine Erfolgskriterien-Bürokratie", §0 grenzt Technologie ins Addendum ab. Weder über- noch unterformalisiert. Keine Findings.

## Mechanical notes

- Annahmen-Index-Roundtrip vollständig: alle vier inline `[ANNAHME]`-Tags (FR-8, §5.2, NFR-6, §9) erscheinen in §11 "Noch offen", keine Index-Waisen.
- FR-IDs 1 bis 48 lückenlos, keine Duplikate. FR-9 ist bewusst über zwei Baustufen gesplittet und in §8.1 explizit so benannt ("FR-9 Prognose-Teil").
- Kleiner Glossar-Streuner: UJ-3 nennt einen "Fit-Tab", das Glossar kennt nur Fit-Score und Vereinsprofil. Unkritisch, der UX-Schritt löst das auf.
- Addendum nennt Watchlists als "bewusst nicht in v1", §7 der PRD listet sie nicht. Konsistent gemeint, aber wer nur die PRD liest, sieht diese Abgrenzung nicht.
