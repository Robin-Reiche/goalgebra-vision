# Rubrik-Review: DESIGN.md + EXPERIENCE.md (SquadVector, 2026-07-10)

Geprüft als Contract für Downstream-Konsumenten (Architektur, Story-Dev, Mensch oder KI). Maßstab: design-md-spec.md plus die fünf Referenz-Beispiele. Quellen: PRD (prd-wbs_final_project-2026-07-10) und .memlog.md.

## Overall Verdict

Das Spine-Paar ist contract-fähig und deutlich über dem Beispiel-Niveau in Token-Disziplin und Assumption-Hygiene: alle 74 Farb-Token lösen mit Hex und Dark/Light-Paar auf, alle fünf User Journeys sind wortgetreu und mit Klimax plus Edge Case abgedeckt, jede ungesicherte Entscheidung ist ehrlich als [ASSUMPTION] markiert. Ein High-Finding bleibt: der Vergleichs-Tray ist als globales, persistentes UI-Element verhaltensseitig spezifiziert, hat aber weder Platzierung noch visuelle Spec. Dazu fünf Medium-Lücken (Tabs-Optik, 2D-Feld-Replay, Spieler-Marker-Form, Cold-Load, CV-Pipeline-Fehlschlag), die ein Story-Dev sonst selbst erfinden müsste.

## 1. Flow-Coverage (EXPERIENCE.md) — strong

Alle fünf UJs aus PRD §2.3 haben einen Key Flow mit benanntem Protagonisten, nummerierten Schritten, markiertem Klimax-Beat und mindestens einem Edge Case (UJ-5 sogar zwei). Namen und Beats sind wortgetreu, UX-Ergänzungen sind explizit als solche gekennzeichnet (UJ-3 Schritt 2). Die Spearman-Klarstellung in UJ-1 Schritt 6 löst eine echte PRD-Ambiguität (FR-15 vs. FR-30) sauber auf. Keine Misses.

## 2. Token-Vollständigkeit (DESIGN.md) — strong

37 Dark-Token und 37 Light-Token, jede Farbe mit Hex, jedes Dark/Light-Paar vollständig (r-none ohne -text ist in der Tabelle bewusst als "—" committet). Alle 100+ {path.to.token}-Referenzen in beiden Dateien lösen gegen das Frontmatter auf, per Grep verifiziert, null Waisen. Kontrastziele sind genannt: 4,5:1 für text-muted auf surface-2, WCAG AA als Systempflicht, -text-Token je Rating-Stufe als Kontrast-Mechanik.

- **[low]** `components.table.header` trägt Prosa als Tokenwert ("{typography.label-micro} in {colors.text-muted}, Uppercase") statt eines `note`-Felds (DESIGN.md Frontmatter, components.table). Ein Resolver, der Werte flach auflöst, stolpert hier. *Fix:* Wert in `note:` umbenennen oder in Einzel-Token (header-typography, header-color) aufspalten.

## 3. Komponenten-Coverage (beide) — adequate

Die Kern-Komponenten (Rating-Chip, Gapbox, Badges, Tags, Tabellen, Sidebar, Charts) sind beidseitig sauber gedeckt: visuelle Spec in DESIGN.md, Verhaltensregeln in EXPERIENCE.md, keine Ein-Wort-Beschreibungen. Lücken bestehen bei global sichtbaren und komplexen Elementen:

- **[high]** Der Vergleichs-Tray hat weder eine Platzierung noch eine visuelle Spec: EXPERIENCE.md.Component Patterns definiert Slots, Ersetzungs-Policy und Persistenz-Annahme, aber nirgends steht, wo der "persistente Tray" im App-Shell rendert (Bottom-Bar, Sidebar-Sockel, Floating?) und DESIGN.md hat weder Frontmatter-Eintrag noch Components-Zeile (EXPERIENCE.md Component Patterns "Vergleichs-Tray", DESIGN.md fehlend). Ein globales Layout-Element ohne Ort trifft App-Shell-Architektur und jede Story, die "Zum Vergleich" anbietet. *Fix:* Platzierung committen (oder als [ASSUMPTION] mit Kanon-Vorschlag setzen) und einen `components.compare-tray`-Eintrag plus Components-Zeile in DESIGN.md ergänzen.
- **[medium]** Tabs haben keine visuelle Spec: Spieldetail-Tabs und der Vorhersagen-Reiter sind verhaltensseitig definiert, aber DESIGN.md sagt nirgends, wie ein aktiver Tab aussieht, während die shadcn-Default-Optik zugleich als Don't verboten ist (DESIGN.md Do's and Don'ts, letzte Zeile). Der Dev kann weder ableiten noch erben. *Fix:* Tab-Zeile in DESIGN.md.Components (z. B. aktiv = text-primary plus 1px-Unterkante in accent, inaktiv = text-secondary) oder Token `components.tabs`.
- **[medium]** Das 2D-Feld-Replay (Surface 9, FR-42) hat weder eine Component-Patterns-Zeile noch eine DESIGN-Spec: Playback-Verhalten (Play/Pause, Scrubbing, Geschwindigkeit?) und Optik jenseits der pitch-Token sind komplett offen (EXPERIENCE.md IA Surface 9, Key Flow UJ-5 Schritt 4). *Fix:* Component-Patterns-Zeile mit minimalen Verhaltensregeln, Rest als [ASSUMPTION].
- **[medium]** Spieler-Marker der Aufstellungs-Grafik kollidieren mit der Shapes-Regel: die Form der Marker ist unspezifiziert und DESIGN.md.Shapes verbietet "Kreise als Flächen", obwohl Formations-Marker konventionell Kreise sind (EXPERIENCE.md "Aufstellungs-Grafik", DESIGN.md Shapes). *Fix:* Ausnahme für Spielfeld-Marker in Shapes committen oder Marker-Form festlegen (z. B. rounded.lg-Quadrate analog Avatar).
- **[low]** Kleinere visuelle Restlücken, jeweils ableitbar aber nicht committet: inaktiver Zustand des Filter-Chips (nur active-* Token definiert), aktiver Anker im Sticky-Subnav, Füllfarbe der Fortschrittsbalken (Track = recess ist belegt, Füllung nicht), Wochentabs/Kalender-Popover nur indirekt über Kommentare und die Popover-Analogie in Elevation. *Fix:* je ein Satz in DESIGN.md.Components bzw. Token-Ergänzung.

## 4. State-Coverage (EXPERIENCE.md) — adequate

Die State-Patterns-Tabelle ist überdurchschnittlich (14 Zustände) und deckt die produktkritischen Fälle: Datenlücken, Quell-Ausfall, Live-Semantik ohne Polling, Schwellen-Zustände, CV-Lebenszyklus, Offline über Foundation plus UJ-1-Edge. Zwei systematische Lücken:

- **[medium]** Cold-Load fehlt für jede Surface: kein Skeleton- oder Lade-Muster definiert, obwohl beide Referenz-Beispiele es als Default führen und Profil/Spieldetail chartlastig laden (EXPERIENCE.md State Patterns, gesamte Tabelle). NFR-6 (<2s) macht das Muster nicht überflüssig, es entscheidet nur über seine Dauer. *Fix:* eine Zeile "Cold-Load / überall": Skeleton in Panel-Geometrie, keine Spinner-Seiten.
- **[medium]** CV-Pipeline-Fehlschlag fehlt: abgedeckt sind Nutzer-Abbruch und die Vorab-Winkel-Warnung, nicht aber der technische Fehllauf mitten in der Pipeline (Kalibrierung scheitert, keine Spieler erkannt, Video unlesbar) (EXPERIENCE.md State Patterns "CV-Abbruch"/"CV-Pipeline läuft"). FR-40 verspricht "nie einen stillen Fehllauf", der laute Fehllauf ist aber nicht spezifiziert. *Fix:* State-Zeile "CV-Fehlschlag": Lauf endet mit Status "fehlgeschlagen" plus Phasen-Angabe und Klartext-Grund in der Analyse-Liste, neu startbar.
- **[low]** Erst-Lauf-Leerzustände fehlen für Vereins-Fit (noch kein Profil), Video-Analyse-Liste (noch keine Analysen), Vergleich mit leerem Tray und die abgearbeitete Prüf-Queue. *Fix:* Sammelzeile oder je ein Satz, Muster analog "Datum ohne Spiele".

## 5. Visual-Reference-Coverage — adequate

`mockups/` und `wireframes/` existieren nicht, `imports/` ist leer. Das ist kein Fehler: die Arbeitsstände liegen in `.working/` und sind noch nicht promotet. Die Spine verlinkt drei davon inline (ia-2026-07-10.excalidraw, direction-fusion.html, nav-sidebar.html), alle drei existieren, und "Spine gewinnt bei Konflikt" ist zweifach genannt (Header-Blockquote und IA-Fußzeile). Nicht verlinkte .working-Dateien (vier verworfene Richtungen, nav-topnav.html, zwei Extracts, research-vorbilder.md) sind reguläre Arbeitsstände, keine Orphans im Sinne der Rubrik.

- **[low]** Die Inline-Referenzen zeigen auf `.working/`-Pfade, ebenso der Frontmatter-Kommentar "Werte exakt aus direction-fusion.html" (EXPERIENCE.md IA-Fußzeile, DESIGN.md Frontmatter-Kommentar). Bei Promotion nach `mockups/` brechen drei Links plus ein Kommentar still. *Fix:* beim Promoten die vier Fundstellen mit umziehen, direction-fusion.html als bestätigte Identität gehört ohnehin promotet.

## 6. Bloat und Überspezifikation — strong

Beide Dateien sind dicht ohne Nacherzählung: Tabellen wo Tabellen reichen (Voice, Components, States, Rating-Skala, Responsive), keine PRD-Prosa-Dopplung, die Flows zitieren Beats statt Features nachzuerzählen. Die 74 Farb-Token sind durch zwei Themes plus semantische Skala gerechtfertigt, nicht aufgebläht. Gapbox und Wettberatungs-Hinweis erscheinen in beiden Dateien, aber sauber arbeitsgeteilt (Optik vs. Verhalten/Wortlaut).

- **[low]** Vereinzelte layouttragende Magic Numbers stehen als Prosa statt als Token: 316px Seitenspalte, 44px Perzentil-Mini-Balken, 32px Rail-Icon-Buttons, 8px Match-Zeilen (DESIGN.md Layout & Spacing, Components). Die Seitenspalte ist grid-tragend und wird downstream mehrfach gebraucht. *Fix:* mindestens `spacing.sidepanel-width: 316px` als Token heben, Rest kann Prosa bleiben.

## 7. Inheritance-Disziplin — strong

Alle vier sources im EXPERIENCE-Frontmatter lösen auf (brief.md, brief-addendum, prd.md, prd-addendum, alle vorhanden). UJ-Namen wortgetreu, Glossar-Begriffe (Positionsgruppe, Rolle, SV-Rating, Similar-Player-Liste, Snapshot, Gapbox-Wortlaute) konsistent verwendet. Die 22 Assumptions (8 DESIGN, 14 EXPERIENCE) sind durchgehend markiert, benennen die Quelle der Ableitung und sind mit dem Memlog deckungsgleich, das ist vorbildliche Contract-Hygiene. Die bewusste Abweichung Fit-Tab zu Anker-Sektion ist explizit als UX-Ergänzung deklariert. Das shadcn-Mapping ist ehrlich als [ASSUMPTION] gekennzeichnet.

- **[low]** "Radar über Recharts oder visx, Heatmaps über Canvas oder D3" übernimmt das unentschiedene Oder wörtlich aus dem PRD-Addendum, ohne es als offene Architektur-Entscheidung zu markieren (EXPERIENCE.md Foundation). Ein Story-Dev könnte es als freie Wahl lesen statt als zu committende Entscheidung. *Fix:* Zusatz "(Bibliothek entscheidet die Architektur)".
- **[low]** Surface 2 heißt "Spieldetail", das PRD-Glossar führt "Spieldetailseite" (EXPERIENCE.md IA-Tabelle vs. PRD §3). Minimale Drift, für Trace-Tools relevant. *Fix:* einmal "Spieldetail (PRD: Spieldetailseite)" verankern oder durchgängig den Glossar-Begriff nutzen.

## 8. Shape-Fit — strong

DESIGN.md führt alle acht Body-Sektionen in exakt kanonischer Reihenfolge, Frontmatter-Struktur folgt der Spec (flat colors, nested typography, rounded-Skala mit DEFAULT und full, components mit Referenzen und note-Feldern). EXPERIENCE.md hat alle Pflicht-Defaults der Beispiele plus die getriggerte Responsive-&-Platform-Sektion. Die erfundene Sektion "Datenehrlichkeit und Unsicherheit" verdient ihren Platz eindeutig: sie bündelt das Kern-Wertversprechen (NFR-5, FR-13 bis FR-15, FR-30/31, FR-34, FR-36) in acht surface-übergreifende Regeln, die sonst über alle Sektionen verschmiert wären.

- **[low]** DESIGN.md-Frontmatter trägt die Zusatzkeys `status` und `updated`, die die Spec für DESIGN.md nicht kennt (nur die EXPERIENCE-Beispiele führen sie) (DESIGN.md Frontmatter Zeilen 4 bis 5). Resolver ignorieren Unbekanntes meist, ein strikter Parser nicht. *Fix:* Keys entfernen oder als bewusste Erweiterung so lassen und im Kopf-Kommentar nennen.

## Mechanical Notes

- Token-Resolution: 100 % der {path.to.token}-Referenzen beider Dateien lösen gegen das DESIGN-Frontmatter auf (Grep-verifiziert). Cross-File-Konvention ist im EXPERIENCE-Header deklariert.
- Farb-Paare: 37 Dark plus 37 Light, deckungsgleich mit der Memlog-Angabe "74 Farb-Token beide Themes". 8-stellige Hex-Werte (Alpha) sind Spec-konform als Hex-Strings, Herkunfts-Alpha je Kommentar dokumentiert.
- `rating-chip-big.radius: 7px` liegt außerhalb der rounded-Skala, ist aber in Shapes explizit als Zwischenwert committet, kein Finding.
- Typografie-Prosa nennt für label-micro eine Sperrungs-Spanne "0.06 bis 0.08em, Kicker bis 0.14em", der Token committet 0.07em. Die Kicker-Variante hat keinen eigenen Token. Bei Bedarf `label-kicker` ergänzen.
- Tint-Systematik arbeitet mit Spannen plus Kanon ("8 bis 14 %, Kanon: 10 %"), das ist ein sauberes Commitment-Muster, kein offener Wert.
- EXPERIENCE-Sektionsreihenfolge weicht minimal vom Drift-Beispiel ab (Inspiration & Anti-patterns vor Responsive & Platform statt danach). Die Spec lockt nur die DESIGN-Reihenfolge, kein Finding.
- Sidebar-Konsistenz geprüft: 7 Sidebar-Bereiche der IA-Tabelle decken sich mit "7 Bereiche" in DESIGN.md.Components und PRD §5.1, die 10 Surfaces sind 7 Bereiche plus 3 Detail-Surfaces.
- Beide Dateien stehen auf `status: draft`, konsistent zum Memlog (Reviewer-Gate angeboten, User-Bestätigung ausstehend).

Zählung: 0 critical, 1 high, 5 medium, 8 low.
