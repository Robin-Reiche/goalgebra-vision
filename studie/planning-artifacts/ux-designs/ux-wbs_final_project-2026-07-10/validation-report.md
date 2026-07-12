# SquadVector — UX Design Validation Report

- **Spine (visuell):** `studie/planning-artifacts/ux-designs/ux-wbs_final_project-2026-07-10/DESIGN.md`
- **Spine (Verhalten):** `studie/planning-artifacts/ux-designs/ux-wbs_final_project-2026-07-10/EXPERIENCE.md`
- **Run at:** 2026-07-10T18:27:14+02:00

## Overall Verdict

Das Spine-Paar ist contract-fähig und deutlich über dem Beispiel-Niveau in Token-Disziplin und Assumption-Hygiene: alle 74 Farb-Token lösen mit Hex und Dark/Light-Paar auf, alle fünf User Journeys sind wortgetreu und mit Klimax plus Edge Case abgedeckt, jede ungesicherte Entscheidung ist ehrlich als [ASSUMPTION] markiert. Ein High-Finding bleibt: der Vergleichs-Tray ist als globales, persistentes UI-Element verhaltensseitig spezifiziert, hat aber weder Platzierung noch visuelle Spec. Dazu fünf Medium-Lücken (Tabs-Optik, 2D-Feld-Replay, Spieler-Marker-Form, Cold-Load, CV-Pipeline-Fehlschlag), die ein Story-Dev sonst selbst erfinden müsste.

Die Accessibility-Linse verschiebt das Bild: bedingt tragfähig, noch nicht AA-reif. Das Text-Kontrast-System hält der Nachrechnung stand (alle 24 geprüften Text-auf-Tint-Paare bestehen in beiden Themes), aber zwei dokumentierte Kontrast-Claims brechen auf der recess-Fläche, das Light-Theme reißt Nicht-Text-Kontraste flächig (Heatmap-Thermik maximal 1,74:1), der Modell-Tipp im 1X2-Badge verletzt die eigene Zweikanal-Regel und vier AA-Basics (Skip-Link, Seitentitel, prefers-reduced-motion, Sortier-ARIA) fehlen komplett. Mit den 2 High- und 8 Medium-Fixes ist AA erreichbar, das Fundament trägt.

**Befunde über beide Linsen: 0 Critical · 3 High · 13 Medium · 11 Low**

## Category Verdicts

| # | Kategorie | Verdict |
|---|---|---|
| 1 | Flow-Coverage (EXPERIENCE.md) | strong |
| 2 | Token-Vollständigkeit (DESIGN.md) | strong |
| 3 | Komponenten-Coverage (beide) | adequate |
| 4 | State-Coverage (EXPERIENCE.md) | adequate |
| 5 | Visual-Reference-Coverage | adequate |
| 6 | Bloat & Überspezifikation | strong |
| 7 | Inheritance-Disziplin | strong |
| 8 | Shape-Fit | strong |

## Findings by Severity

### Critical (0)

Keine.

### High (3)

#### [Komponenten-Coverage] Vergleichs-Tray ohne Platzierung und ohne visuelle Spec

- **Fundstelle:** EXPERIENCE.md Component Patterns "Vergleichs-Tray", DESIGN.md fehlend
- **Note:** EXPERIENCE.md definiert Slots, Ersetzungs-Policy und Persistenz-Annahme, aber nirgends steht, wo der "persistente Tray" im App-Shell rendert (Bottom-Bar, Sidebar-Sockel, Floating?) und DESIGN.md hat weder Frontmatter-Eintrag noch Components-Zeile. Ein globales Layout-Element ohne Ort trifft App-Shell-Architektur und jede Story, die "Zum Vergleich" anbietet.
- **Fix:** Platzierung committen (oder als [ASSUMPTION] mit Kanon-Vorschlag setzen) und einen `components.compare-tray`-Eintrag plus Components-Zeile in DESIGN.md ergänzen.

#### [Accessibility · A11Y-1] Modell-Tipp im 1X2-Badge ist rein farbcodiert

- **Fundstelle:** DESIGN.md components.badge-1x2 (Z. 179–185) und "Status-Rollen" (Z. 281), EXPERIENCE.md Spielzeile (Z. 67), direction-fusion.html Z. 900/912
- **Note:** Der Treffer bekommt das Wortlabel "Treffer" als zweiten Kanal, der Modell-Tipp nur den Akzent-Tint. Das Artefakt beweist, dass der Tipp nicht aus den Zahlen ableitbar ist: In der Live-Zeile ist "X · 31" der Tipp, obwohl "1 · 42" die höhere Wahrscheinlichkeit trägt. Farbfehlsichtige Nutzer können nicht erkennen, was das Modell tippt. Kernfeature (UJ-4) und direkter Bruch der eigenen Systemregel "Die Skalenfarbe ist nie alleiniger Bedeutungsträger". WCAG 1.4.1.
- **Fix:** Wortmarker analog zum Treffer: "Tipp" als Mono-Präfix oder Glyph im Badge (z. B. "▸ X · 31"), plus aria-label "Modell-Tipp". Eine Zeile in DESIGN.md (badge-1x2) und eine in EXPERIENCE.md (Spielzeile).

#### [Accessibility · A11Y-2] Heatmap-Thermik im Light-Theme unter jeder Wahrnehmbarkeits-Schwelle

- **Fundstelle:** DESIGN.md heat-*-light (Z. 98–101) und "Heatmap-Thermik" (Z. 275–277), direction-fusion.html Z. 158–161
- **Note:** Nachgerechnet gegen pitch-light #F3F1EE: heat-hot-light 1,74:1, heat-warm-light 1,32:1, heat-cool-light 1,25:1, heat-cold-light 1,22:1. Selbst die heißeste Stufe liegt weit unter den 3:1 für bedeutungstragende Grafik (WCAG 1.4.11). Im Dark-Theme besteht nur heat-hot (4,73:1). Betroffen: Profil-Heatmap, Vergleichs-Heatmaps, Team-Heatmaps im Video-Ergebnis. Für sehschwache Nutzer im Light-Theme existiert das Feature faktisch nicht.
- **Fix:** Systemregel: die heißeste Stufe hält mindestens 3:1 gegen pitch. Light: heat-hot-light auf Basis #92600A bei etwa 90 % Alpha (ergibt #9C6E21, 3,99:1) statt #B78E00 bei 58 %. Dark: heat-warm anheben (etwa Alpha 0,50). Optional Konturlinie um die hot-Zone als zweiten Formkanal.

### Medium (13)

#### [Komponenten-Coverage] Tabs haben keine visuelle Spec

- **Fundstelle:** DESIGN.md Do's and Don'ts (letzte Zeile), EXPERIENCE.md Spieldetail-Tabs
- **Note:** Tabs sind verhaltensseitig definiert, aber DESIGN.md sagt nirgends, wie ein aktiver Tab aussieht, während die shadcn-Default-Optik zugleich als Don't verboten ist. Der Dev kann weder ableiten noch erben.
- **Fix:** Tab-Zeile in DESIGN.md.Components (z. B. aktiv = text-primary plus 1px-Unterkante in accent, inaktiv = text-secondary) oder Token `components.tabs`.

#### [Komponenten-Coverage] 2D-Feld-Replay ohne Component-Patterns-Zeile und ohne DESIGN-Spec

- **Fundstelle:** EXPERIENCE.md IA Surface 9, Key Flow UJ-5 Schritt 4
- **Note:** Playback-Verhalten (Play/Pause, Scrubbing, Geschwindigkeit?) und Optik jenseits der pitch-Token sind komplett offen (Surface 9, FR-42).
- **Fix:** Component-Patterns-Zeile mit minimalen Verhaltensregeln, Rest als [ASSUMPTION].

#### [Komponenten-Coverage] Spieler-Marker der Aufstellungs-Grafik kollidieren mit der Shapes-Regel

- **Fundstelle:** EXPERIENCE.md "Aufstellungs-Grafik", DESIGN.md Shapes
- **Note:** Die Marker-Form ist unspezifiziert und DESIGN.md.Shapes verbietet "Kreise als Flächen", obwohl Formations-Marker konventionell Kreise sind.
- **Fix:** Ausnahme für Spielfeld-Marker in Shapes committen oder Marker-Form festlegen (z. B. rounded.lg-Quadrate analog Avatar).

#### [State-Coverage] Cold-Load fehlt für jede Surface

- **Fundstelle:** EXPERIENCE.md State Patterns, gesamte Tabelle
- **Note:** Kein Skeleton- oder Lade-Muster definiert, obwohl beide Referenz-Beispiele es als Default führen und Profil/Spieldetail chartlastig laden. NFR-6 (<2s) macht das Muster nicht überflüssig.
- **Fix:** eine Zeile "Cold-Load / überall": Skeleton in Panel-Geometrie, keine Spinner-Seiten.

#### [State-Coverage] CV-Pipeline-Fehlschlag fehlt

- **Fundstelle:** EXPERIENCE.md State Patterns "CV-Abbruch" / "CV-Pipeline läuft"
- **Note:** Abgedeckt sind Nutzer-Abbruch und Vorab-Winkel-Warnung, nicht der technische Fehllauf mitten in der Pipeline. FR-40 verspricht "nie einen stillen Fehllauf", der laute Fehllauf ist aber nicht spezifiziert.
- **Fix:** State-Zeile "CV-Fehlschlag": Lauf endet mit Status "fehlgeschlagen" plus Phasen-Angabe und Klartext-Grund in der Analyse-Liste, neu startbar.

#### [Accessibility · A11Y-3] Kontrast-Claim für text-muted bricht auf der recess-Fläche, Light-Claim ist falsch formuliert

- **Fundstelle:** DESIGN.md Z. 31, Z. 74, Z. 214 (table.row-hover: recess), Kontrast-Regeln Z. 289
- **Note:** Dark #7D828B auf recess #1B1E24 = 4,32:1, und recess ist die Row-Hover-Fläche der Tabellen mit muted-Text. Der Text fällt exakt beim Ansteuern der Zeile unter AA. Light: #6E6862 auf recess-light = 4,38:1, der Claim "auf allen Flächen" ist sachlich falsch.
- **Fix:** Werte anheben (Dark #868B94, Light #665F59) oder Claims präzisieren und muted-Text auf recess per Regel verbieten. Die Hover-Kombination muss so oder so aufgelöst werden.

#### [Accessibility · A11Y-4] Chart-Datenpunkte im Light-Theme unter 3:1, r-none ungeregelt

- **Fundstelle:** DESIGN.md r-low-light/r-mid-light/r-none (Z. 77, 80, 82), Charts (Z. 332), direction-fusion.html .pt-* (Z. 370–373)
- **Note:** r-low-light 2,94:1, r-mid-light 2,92:1 auf surface-2-light, bedeutungstragende Grafik verlangt 3:1 (WCAG 1.4.11). Dark: r-top 3,06:1 ohne Reserve. r-none hat weder -text-Token noch Verwendungsregel und stünde light bei 2,26:1.
- **Fix:** Regel: Datenpunkte tragen 1px-Stroke im -text-Token ihrer Stufe. Alternativ Flächen-Token abdunkeln (r-low-light #B96A02, r-mid-light #9C7A00). Für r-none Verwendung definieren oder Token streichen.

#### [Accessibility · A11Y-5] Momentum, Form, Shotmap-Ergebnis und 2D-Replay haben gar keine Codierungs-Spezifikation

- **Fundstelle:** EXPERIENCE.md Z. 68, 101, 38, 97; DESIGN.md Charts (Z. 332)
- **Note:** Die Zweikanal-Regel läuft ins Leere, weil nicht einmal der erste Kanal entschieden ist: Team-Unterscheidung im Momentum-Graph, Form (S/U/N, Vorbild farbeinkanalig), Shotmap-Ergebnis (klassisch rein farbcodiert), Team-Unterscheidung in Replay und CV-Korrektur. Alle vier stehen als Features in der Spine.
- **Fix:** Encoding je Anzeige nachziehen: Form als Buchstaben-Chips mit Tint, Shotmap über Form (gefüllt/offen/Kreuz), Momentum über Position plus Team-Label, Replay-Marker über Form oder Füllung plus Legende.

#### [Accessibility · A11Y-6] Bypass Blocks (WCAG 2.4.1) fehlt komplett

- **Fundstelle:** EXPERIENCE.md Accessibility Floor (Z. 107–115), IA (Z. 26)
- **Note:** Persistente Sidebar plus Topbar stehen auf jeder Surface vor dem Inhalt, kein Skip-Link, keine Landmark-Vorgabe. Harte Level-A-Anforderung, fehlt ersatzlos.
- **Fix:** "Zum Inhalt springen"-Link als erstes fokussierbares Element plus Landmark-Struktur (nav, main, komplementäre Seitenspalte) als Zeile im Accessibility Floor.

#### [Accessibility · A11Y-7] Kein prefers-reduced-motion, 2D-Replay ohne Pause-Anforderung

- **Fundstelle:** DESIGN.md Motion-Assumption (Z. 334), EXPERIENCE.md Banned-Liste (Z. 105), Surface 9 (Z. 38)
- **Note:** prefers-reduced-motion kommt in keiner Spine vor, der Live-Punkt hat keinen Reduktionspfad. Das 2D-Feld-Replay ist eine Animation über Minuten, WCAG 2.2.2 verlangt Pause/Stopp, eine Transportsteuerung ist nirgends spezifiziert.
- **Fix:** DESIGN.md Motion: bei prefers-reduced-motion entfallen Transitions, Live-Punkt statisch. EXPERIENCE.md CV-Ergebnis: Replay startet nicht automatisch, trägt Play/Pause/Scrub, tastaturbedienbar.

#### [Accessibility · A11Y-8] Tabellen-Sortierung ohne ARIA-Anforderung, shadcn-Erbschaft greift hier nicht

- **Fundstelle:** EXPERIENCE.md Interaction Primitives Sortierung (Z. 103), Accessibility Floor (Z. 115)
- **Note:** "Aktive Spalte und Richtung sind sichtbar" ist rein visuell. Tabellen-Sortierung ist kein shadcn-Primitive (TanStack-Table-Eigenbau ohne ARIA-Semantik). Nirgends gefordert: Spaltenköpfe als Buttons, aria-sort, Ansage des Wechsels. Sortierbare Tabellen sind das Rückgrat von Spieler-Suche, Vorhersage-Tabelle und Statistik-Ansichten.
- **Fix:** Eine Zeile im Accessibility Floor: sortierbare Spaltenköpfe sind Buttons mit aria-sort, der Wechsel wird über aria-live oder Fokus-Kontext angesagt.

#### [Accessibility · A11Y-9] SPA-Routenwechsel: Seitentitel und Ansage nirgends spezifiziert

- **Fundstelle:** EXPERIENCE.md Foundation (Z. 18), IA-Tabelle (Z. 28–39), Accessibility Floor (Z. 107–115)
- **Note:** Zehn Surfaces, Client-seitige Navigation, aber kein Wort zu Dokumenttiteln je Surface (WCAG 2.4.2) oder Fokus-/Ansage-Verhalten bei Routenwechseln.
- **Fix:** Titel-Schema festlegen (z. B. "Timo Weidmann · Spieler · SquadVector") und Routenwechsel-Verhalten (Fokus auf H1 oder Announcement) in den Accessibility Floor.

#### [Accessibility · A11Y-10] Der komplette Screenreader-Floor ist nur eine ASSUMPTION

- **Fundstelle:** EXPERIENCE.md Accessibility Floor, Bullet "Screenreader-Labels für Charts" (Z. 114)
- **Note:** Chart-aria-labels, Datentabellen als Chart-Alternative und aria-live für Pipeline, Refresh und Queue sind für ein chartlastiges Produkt der wichtigste Screenreader-Baustein, und genau dieser Block ist als unentschiedene Annahme markiert. Zusätzlich fehlen aria-live-Fälle: Vergleichs-Tray-Änderungen, Filter-Ergebniszahlen, Sortier-Wechsel.
- **Fix:** Block von [ASSUMPTION] in eine verbindliche Anforderung heben und die drei fehlenden aria-live-Fälle ergänzen.

### Low (11)

#### [Token-Vollständigkeit] components.table.header trägt Prosa als Tokenwert

- **Fundstelle:** DESIGN.md Frontmatter, components.table
- **Note:** Ein Resolver, der Werte flach auflöst, stolpert hier.
- **Fix:** Wert in `note:` umbenennen oder in Einzel-Token (header-typography, header-color) aufspalten.

#### [Komponenten-Coverage] Kleinere visuelle Restlücken, jeweils ableitbar aber nicht committet

- **Fundstelle:** DESIGN.md Components / Token
- **Note:** Inaktiver Filter-Chip, aktiver Anker im Sticky-Subnav, Füllfarbe der Fortschrittsbalken, Wochentabs/Kalender-Popover nur indirekt gedeckt.
- **Fix:** je ein Satz in DESIGN.md.Components bzw. Token-Ergänzung.

#### [State-Coverage] Erst-Lauf-Leerzustände fehlen

- **Fundstelle:** EXPERIENCE.md State Patterns
- **Note:** Fehlen für Vereins-Fit, Video-Analyse-Liste, Vergleich mit leerem Tray und die abgearbeitete Prüf-Queue.
- **Fix:** Sammelzeile oder je ein Satz, Muster analog "Datum ohne Spiele".

#### [Visual-Reference-Coverage] Inline-Referenzen zeigen auf .working/-Pfade

- **Fundstelle:** EXPERIENCE.md IA-Fußzeile, DESIGN.md Frontmatter-Kommentar
- **Note:** Bei Promotion nach `mockups/` brechen drei Links plus ein Kommentar still.
- **Fix:** beim Promoten die vier Fundstellen mit umziehen, direction-fusion.html als bestätigte Identität gehört ohnehin promotet.

#### [Bloat & Überspezifikation] Layouttragende Magic Numbers als Prosa statt Token

- **Fundstelle:** DESIGN.md Layout & Spacing, Components
- **Note:** 316px Seitenspalte, 44px Perzentil-Mini-Balken, 32px Rail-Icon-Buttons, 8px Match-Zeilen. Die Seitenspalte ist grid-tragend.
- **Fix:** mindestens `spacing.sidepanel-width: 316px` als Token heben, Rest kann Prosa bleiben.

#### [Inheritance-Disziplin] Unentschiedenes Chart-Bibliotheks-Oder nicht als offene Entscheidung markiert

- **Fundstelle:** EXPERIENCE.md Foundation
- **Note:** "Radar über Recharts oder visx, Heatmaps über Canvas oder D3" könnte ein Story-Dev als freie Wahl lesen statt als zu committende Entscheidung.
- **Fix:** Zusatz "(Bibliothek entscheidet die Architektur)".

#### [Inheritance-Disziplin] Begriffs-Drift "Spieldetail" vs. PRD-Glossar "Spieldetailseite"

- **Fundstelle:** EXPERIENCE.md IA-Tabelle vs. PRD §3
- **Note:** Minimale Drift, für Trace-Tools relevant.
- **Fix:** einmal "Spieldetail (PRD: Spieldetailseite)" verankern oder durchgängig den Glossar-Begriff nutzen.

#### [Shape-Fit] Zusatzkeys status und updated im DESIGN-Frontmatter

- **Fundstelle:** DESIGN.md Frontmatter Zeilen 4 bis 5
- **Note:** Die Spec kennt die Keys für DESIGN.md nicht. Ein strikter Parser stolpert.
- **Fix:** Keys entfernen oder als bewusste Erweiterung so lassen und im Kopf-Kommentar nennen.

#### [Accessibility · A11Y-11] Deutsche accessible names und Dokumentsprache nicht festgeschrieben

- **Fundstelle:** DESIGN.md Sidebar (Z. 331), EXPERIENCE.md Accessibility Floor (Z. 112)
- **Note:** Tooltips sind keine accessible names, Icon-Buttons brauchen deutsche aria-labels. lang="de" steht nur im Mockup (WCAG 3.1.1). Theme-Toggle-Zustandsansage offen.
- **Fix:** Ein Satz im Accessibility Floor: alle Icon-only-Controls tragen deutsche aria-labels, das Dokument trägt lang="de".

#### [Accessibility · A11Y-12] Zoom 200 %: Sticky-Stapel und Anker-Sprünge ungeregelt, Mikro-Typo als Risiko

- **Fundstelle:** EXPERIENCE.md Responsive (Z. 147–151), Sticky-Anker-Subnav (Z. 69), DESIGN.md label-micro (Z. 127–131)
- **Note:** Topbar plus Sticky-Subnav plus Vergleichs-Tray können bei Zoom viel Viewport dauerhaft belegen, Anker-Sprünge landen ohne scroll-margin-top unter dem Subnav. Die 9 bis 10,5px-Mono-Ebene trägt teils allein stehende Information, ohne Reserve.
- **Fix:** scroll-margin-top an Profil-Sektionen, Regel für Sticky-Verhalten bei kleinem effektiven Viewport, Mikro-Typo nicht als einziger Träger einer Information.

#### [Accessibility · A11Y-13] Touch-Ziele im Responsive-Fall unter 24px

- **Fundstelle:** DESIGN.md filter-chip/badge-1x2/rating-chip (Frontmatter), EXPERIENCE.md Responsive (Z. 153), Wochentabs (Z. 66)
- **Note:** Filter-Chips (etwa 20px Höhe), Tages-Chips und Badges liegen unter 24px. WCAG 2.2 AA (2.5.8) würde brechen, die mobilen Lese-Flows nutzen genau diese Chips.
- **Fix:** Mindest-Hit-Area 24px über Padding oder Pseudo-Element für Chips im Unter-1024-Fall, Optik bleibt unverändert.

## Reviewer Files

- `studie/planning-artifacts/ux-designs/ux-wbs_final_project-2026-07-10/review-rubric.md` (Rubrik-Walker, 8 Kategorien)
- `studie/planning-artifacts/ux-designs/ux-wbs_final_project-2026-07-10/review-accessibility.md` (Accessibility-Linse, adversarial)
