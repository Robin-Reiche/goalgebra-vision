# Review: Accessibility (adversarial)

Geprüftes Paar: `DESIGN.md` + `EXPERIENCE.md` (Spine-Stand 2026-07-10), Artefakt `.working/direction-fusion.html`.
Methode: Alle Kontrast-Behauptungen wurden mit der WCAG-2.1-Formel nachgerechnet. color-mix-Tints (`color-mix(in srgb, FARBE X %, transparent)`) wurden über die jeweilige Trägerfläche komponiert (Chips auf surface-2, große Chips auf surface-1, Heatmap auf pitch). Prüfraster: Kontraste beider Themes, Zweikanal-Regel je Farbcodierung, Tastatur-Vollständigkeit, Screenreader, Motion/Zoom/Touch, komplett fehlende WCAG-2.1-AA-Anforderungen.

## Overall Verdict

**Bedingt tragfähig, noch nicht AA-reif.** Das Text-Kontrast-System hält der Nachrechnung ungewöhnlich gut stand: alle 24 geprüften Text-auf-Tint-Paare bestehen in beiden Themes, der Fokus-Ring und die Akzent-Grafiken bestehen 3:1, die Zweikanal-Regel ist als Systemregel verankert und bei Rating-Chips, Treffer-Label, Live-Minute und Heatmap-Legende sauber durchgezogen. Aber: Zwei dokumentierte Kontrast-Claims brechen auf der recess-Fläche, das Light-Theme reißt Nicht-Text-Kontraste flächig (Heatmap-Thermik maximal 1,74:1, zwei Datenpunkt-Farben unter 3:1), der Modell-Tipp im 1X2-Badge verletzt die eigene Zweikanal-Regel und vier AA-Basics fehlen in beiden Spines komplett (Skip-Link, Seitentitel/Routen-Ansage, prefers-reduced-motion, Sortier-ARIA). Der gesamte Screenreader-Floor ist nur als [ASSUMPTION] markiert, also unverbindlich. Mit den 2 High- und 8 Medium-Fixes ist AA erreichbar, das Fundament trägt.

Befunde: 0 Critical · 2 High · 8 Medium · 3 Low

---

## Findings

### HIGH

#### A11Y-1 · Modell-Tipp im 1X2-Badge ist rein farbcodiert

- **Severity:** High
- **Fundstelle:** `DESIGN.md` Frontmatter `components.badge-1x2` (Z. 179 bis 185) und Abschnitt "Status-Rollen" (Z. 281: "nur der Tipp trägt Akzent-Tint"), `EXPERIENCE.md` Component Patterns "Spielzeile" (Z. 67), Beleg im Artefakt `direction-fusion.html` Z. 900 und 912.
- **Befund:** Der eingetretene Treffer bekommt das Wortlabel "Treffer" als zweiten Kanal, der Modell-Tipp bekommt nur den Akzent-Tint. Das Artefakt beweist, dass der Tipp nicht aus den Zahlen ableitbar ist: In der Live-Zeile ist "X · 31" der Tipp, obwohl "1 · 42" die höhere Wahrscheinlichkeit trägt. Ein farbfehlsichtiger oder sehschwacher Nutzer kann in der Spielübersicht und im Vorhersage-Kontext nicht erkennen, was das Modell tippt. Das ist ein Kernfeature (UJ-4) und ein direkter Bruch der eigenen Systemregel "Die Skalenfarbe ist nie alleiniger Bedeutungsträger" (`DESIGN.md` Z. 273), die laut Spine der "Farbfehlsichtigkeits-Floor aus dem Accessibility-Beschluss" ist. WCAG 1.4.1.
- **Fix:** Wortmarker analog zum Treffer: "Tipp" als Mono-Präfix oder Glyph im Badge (z. B. "▸ X · 31"), plus aria-label "Modell-Tipp". Eine Zeile in `DESIGN.md` (badge-1x2) und eine in `EXPERIENCE.md` (Spielzeile).

#### A11Y-2 · Heatmap-Thermik im Light-Theme unter jeder Wahrnehmbarkeits-Schwelle

- **Severity:** High
- **Fundstelle:** `DESIGN.md` Token `heat-*-light` (Z. 98 bis 101) und Abschnitt "Heatmap-Thermik" (Z. 275 bis 277), `direction-fusion.html` Z. 158 bis 161.
- **Befund:** Nachgerechnet gegen `pitch-light` #F3F1EE: heat-hot-light (58 % Gold) erreicht **1,74:1**, heat-warm-light 1,32:1, heat-cool-light 1,25:1, heat-cold-light 1,22:1. Selbst die heißeste Stufe liegt weit unter den 3:1 für bedeutungstragende Grafik (WCAG 1.4.11), der Gaussian-Blur im Artefakt weicht das zusätzlich auf. Im Dark-Theme besteht nur heat-hot (4,73:1), warm 2,15:1 und cool 1,53:1 liegen darunter. Betroffen sind Kernfeatures: Profil-Heatmap, Vergleichs-Heatmaps nebeneinander, Team-Heatmaps im Video-Ergebnis. Für sehschwache Nutzer im Light-Theme existiert das Feature faktisch nicht. Die helligkeitsmonotone Skala und die Legende sind richtig gedacht, die Alphas sind schlicht zu niedrig.
- **Fix:** Systemregel ergänzen: die heißeste Stufe hält mindestens 3:1 gegen pitch. Light konkret: heat-hot-light auf Basis des dunkleren Golds `#92600A` bei etwa 90 % Alpha (ergibt #9C6E21, 3,99:1 gegen pitch-light) statt `#B78E00` bei 58 %. Dark: heat-warm anheben (etwa Alpha 0,50). Optional Konturlinie um die hot-Zone als zweiten Formkanal.

### MEDIUM

#### A11Y-3 · Kontrast-Claim für text-muted bricht auf der recess-Fläche, Light-Claim ist falsch formuliert

- **Severity:** Medium
- **Fundstelle:** `DESIGN.md` Z. 31 ("text-muted ≥ 4,5:1 auf surface-2"), Z. 74 ("text-muted-light ≥ 4,5:1 auf allen Flächen"), Z. 214 (`table.row-hover: recess`), Kontrast-Regeln Z. 289.
- **Befund:** Nachgerechnet: Dark #7D828B auf surface-2 = 4,69:1, Claim bestätigt. Aber auf recess #1B1E24 = **4,32:1**, und genau recess ist die Row-Hover-Fläche der Tabellen, in denen muted-Text sitzt (Tabellen-Header, `td .mut`, "keine Vorhersage"-Zeilen). Der muted-Text fällt also exakt dann unter AA, wenn der Nutzer die Zeile ansteuert. Light: #6E6862 auf recess-light #E7E5E4 = **4,38:1**. Der Claim "auf allen Flächen" ist damit sachlich falsch, denn recess-light ist eine der dokumentierten Flächen. Auf floor-light sind es 4,58:1, ohne jede Reserve.
- **Fix:** Entweder Werte anheben (Dark muted auf #868B94, ergibt 4,88:1 auf recess und 5,29:1 auf surface-2. Light muted auf #665F59, ergibt 5,00:1 auf recess-light) oder die Claims präzisieren und muted-Text auf recess-Flächen per Regel verbieten. Die Hover-Kombination muss so oder so aufgelöst werden.

#### A11Y-4 · Chart-Datenpunkte im Light-Theme unter 3:1, r-none ungeregelt

- **Severity:** Medium
- **Fundstelle:** `DESIGN.md` Token r-low-light/r-mid-light/r-none (Z. 77, 80, 82), Charts-Bullet (Z. 332: "Datenpunkte in der Rating-Skalenfarbe ihres Werts"), `direction-fusion.html` `.pt-*` (Z. 370 bis 373).
- **Befund:** Nachgerechnet auf surface-2-light #FBFAF8: r-low-light #DD7A02 = **2,94:1**, r-mid-light #B78E00 = **2,92:1**. Die 3px-Punkte im Rating-Verlauf sind bedeutungstragende Grafik (sie tragen die Einzelspiel-Ratings, die Akzent-Linie trägt nur den Schnitt), WCAG 1.4.11 verlangt 3:1. Im Dark-Theme besteht r-top mit 3,06:1 ohne jede Reserve (Anti-Aliasing frisst das auf). Zusätzlich: r-none #A4A9B3 hat weder einen -text-Token noch eine Verwendungsregel und stünde im Light-Theme bei 2,26:1, sobald jemand ihn als Marker oder Text einsetzt.
- **Fix:** Systematisch lösbar mit einer Regel: Datenpunkte tragen einen 1px-Stroke im -text-Token ihrer Stufe (löst beide Themes und alle künftigen Charts). Alternativ Flächen-Token abdunkeln (r-low-light #B96A02 = 3,93:1, r-mid-light #9C7A00 = 3,87:1). Für r-none Verwendung definieren oder den Token streichen.

#### A11Y-5 · Momentum, Form, Shotmap-Ergebnis und 2D-Replay haben gar keine Codierungs-Spezifikation

- **Severity:** Medium
- **Fundstelle:** `EXPERIENCE.md` Spieldetail-Tabs (Z. 68: Momentum, Form), Interaction Primitives (Z. 101: "Shotmap-Schuss mit xG und Ergebnis"), Surface 9 und CV-Team-Korrektur (Z. 38, 97). `DESIGN.md` Charts (Z. 332) deckt keine dieser Anzeigen ab.
- **Befund:** Die Zweikanal-Regel läuft bei diesen vier Anzeigen ins Leere, weil nicht einmal der erste Kanal entschieden ist. Momentum-Graph: Wie werden die beiden Teams unterschieden, wenn Team-Farben im Chrome verboten sind und die drei Farbwelten (Rating, Thermik, Akzent) exklusiv vergeben sind? Form (S/U/N): Sofascore-Vorbild nutzt grüne/gelbe/rote Punkte, farbeinkanalig. Shotmap: Tor vs. kein Tor vs. geblockt ist klassisch rein farbcodiert. 2D-Feld-Replay und CV-Team-Korrektur: zwei Teams müssen unterscheidbar sein, auch für Farbfehlsichtige. Das sind keine Theoriefälle, alle vier stehen als Features in der Spine.
- **Fix:** Encoding je Anzeige nachziehen: Form als Buchstaben-Chips (S/U/N) mit Tint, Shotmap über Form (gefüllt = Tor, offen = kein Tor, Kreuz = geblockt), Momentum über Position (über/unter Achse) plus Team-Label an den Flanken, Replay-Marker über Form oder Füllung plus Legende.

#### A11Y-6 · Bypass Blocks (WCAG 2.4.1) fehlt komplett

- **Severity:** Medium
- **Fundstelle:** `EXPERIENCE.md` Accessibility Floor (Z. 107 bis 115), IA (Z. 26).
- **Befund:** Persistente Sidebar mit 7 Bereichen plus Topbar mit Suche stehen auf jeder Surface vor dem Inhalt. Kein Skip-Link, keine Landmark-Vorgabe in keiner der beiden Spines. Ein Tastatur-Nutzer tabbt auf jeder einzelnen Seite durch die komplette Navigation, ein Screenreader-Nutzer bekommt keine Regionen. Das ist eine harte Level-A-Anforderung und sie fehlt ersatzlos.
- **Fix:** "Zum Inhalt springen"-Link als erstes fokussierbares Element plus Landmark-Struktur (nav, main, komplementäre Seitenspalte) als Zeile im Accessibility Floor.

#### A11Y-7 · Kein prefers-reduced-motion, 2D-Replay ohne Pause-Anforderung

- **Severity:** Medium
- **Fundstelle:** `DESIGN.md` Motion-Assumption (Z. 334), `EXPERIENCE.md` Banned-Liste (Z. 105: "einzige Bewegung im Live-Kontext ist der Live-Punkt"), Surface 9 (Z. 38, 2D-Feld-Replay).
- **Befund:** Die Motion-Disziplin ist gut (nur 120 bis 160ms Transitions), aber `prefers-reduced-motion` kommt in keiner Spine vor. Der Live-Punkt ist explizit als bewegtes Element erlaubt und hat keinen Reduktionspfad. Vor allem: das 2D-Feld-Replay ist eine laufende Animation über Minuten, WCAG 2.2.2 verlangt Pause/Stopp für alles, was länger als 5 Sekunden automatisch läuft, und eine Transportsteuerung (Play, Pause, Scrub) ist nirgends spezifiziert, auch nicht als Assumption.
- **Fix:** In `DESIGN.md` Motion: bei prefers-reduced-motion entfallen Transitions und der Live-Punkt steht statisch. In `EXPERIENCE.md` CV-Ergebnis: Replay startet nicht automatisch und trägt Play/Pause/Scrub, tastaturbedienbar.

#### A11Y-8 · Tabellen-Sortierung ohne ARIA-Anforderung, shadcn-Erbschaft greift hier nicht

- **Severity:** Medium
- **Fundstelle:** `EXPERIENCE.md` Interaction Primitives Sortierung (Z. 103), Accessibility Floor (Z. 115: shadcn-Primitives "Dialog, Popover, Tabs, Command").
- **Befund:** "Aktive Spalte und Richtung sind sichtbar" ist rein visuell. Die shadcn-Erbschafts-Klausel nennt Dialog, Popover, Tabs und Command, Tabellen-Sortierung ist kein shadcn-Primitive (das ist TanStack-Table-Eigenbau ohne mitgelieferte ARIA-Semantik). Nirgends gefordert: Spaltenköpfe als fokussierbare Buttons, `aria-sort`, Ansage des Sortier-Wechsels. Sortierbare Tabellen sind das Rückgrat von Spieler-Suche, Vorhersage-Tabelle und Statistik-Ansichten.
- **Fix:** Eine Zeile im Accessibility Floor: sortierbare Spaltenköpfe sind Buttons mit aria-sort, der Wechsel wird über aria-live oder Fokus-Kontext angesagt.

#### A11Y-9 · SPA-Routenwechsel: Seitentitel und Ansage nirgends spezifiziert

- **Severity:** Medium
- **Fundstelle:** `EXPERIENCE.md` Foundation (Z. 18, Next.js), IA-Tabelle (Z. 28 bis 39), Accessibility Floor (Z. 107 bis 115).
- **Befund:** Zehn Surfaces, Client-seitige Navigation, aber kein Wort zu Dokumenttiteln je Surface (WCAG 2.4.2) oder zum Fokus-/Ansage-Verhalten bei Routenwechseln. Ein Screenreader-Nutzer, der von der Spielübersicht ins Spieldetail klickt, bekommt ohne Route-Announcement und Titel-Update schlicht nicht mit, dass sich die Seite geändert hat.
- **Fix:** Titel-Schema festlegen (z. B. "Timo Weidmann · Spieler · SquadVector") und Routenwechsel-Verhalten (Fokus auf H1 oder Announcement) in den Accessibility Floor.

#### A11Y-10 · Der komplette Screenreader-Floor ist nur eine ASSUMPTION

- **Severity:** Medium
- **Fundstelle:** `EXPERIENCE.md` Accessibility Floor, Bullet "Screenreader-Labels für Charts" (Z. 114: "[ASSUMPTION] ... Nirgends spezifiziert").
- **Befund:** Chart-aria-labels, zugängliche Datentabellen als Chart-Alternative und aria-live für Pipeline, Refresh und Queue sind für ein chartlastiges Produkt der wichtigste Screenreader-Baustein, und genau dieser Block ist als unentschiedene Annahme markiert. Downstream darf eine Assumption wegpriorisiert werden, dann ist jedes Chart für Screenreader-Nutzer stumm. Zusätzlich fehlen im aria-live-Katalog: Vergleichs-Tray-Änderungen ("Spieler hinzugefügt, 2 von 3"), Filter-Ergebniszahlen der sofort wirksamen Chips und der Sortier-Wechsel.
- **Fix:** Den Block von [ASSUMPTION] in eine verbindliche Anforderung heben (das ist ein Beschluss, keine Recherche) und die drei fehlenden aria-live-Fälle ergänzen.

### LOW

#### A11Y-11 · Deutsche accessible names und Dokumentsprache nicht festgeschrieben

- **Severity:** Low
- **Fundstelle:** `DESIGN.md` Sidebar (Z. 331, Rail: "Labels als Tooltip"), `EXPERIENCE.md` Accessibility Floor (Z. 112).
- **Befund:** Rail-Tooltips bei Tastatur-Fokus sind gefordert, aber Tooltips sind keine accessible names: die Icon-Buttons brauchen explizit deutsche aria-labels. `lang="de"` steht nur im Mockup, in keiner Spine (WCAG 3.1.1, wichtig für korrekte Screenreader-Aussprache der deutschen UI). Theme-Toggle-Zustandsansage ebenfalls offen.
- **Fix:** Ein Satz im Accessibility Floor: alle Icon-only-Controls tragen deutsche aria-labels, das Dokument trägt lang="de".

#### A11Y-12 · Zoom 200 %: Sticky-Stapel und Anker-Sprünge ungeregelt, Mikro-Typo als Risiko

- **Severity:** Low
- **Fundstelle:** `EXPERIENCE.md` Responsive-Tabelle (Z. 147 bis 151), Sticky-Anker-Subnav (Z. 69), `DESIGN.md` Typography label-micro (Z. 127 bis 131).
- **Befund:** 200 %-Zoom ist implizit über die Responsive-Bänder abgedeckt (unter 1024px einspaltig, Tabellen scrollen im eigenen Container, das ist das richtige Muster). Offen bleibt: Topbar plus Sticky-Subnav plus persistenter Vergleichs-Tray können bei Zoom einen erheblichen Teil des Viewports dauerhaft belegen, und Anker-Sprünge des Scrollspy landen ohne scroll-margin-top unter dem Sticky-Subnav (trifft auch den Tastatur-Fokus hinter Sticky-Elementen). Die 9 bis 10,5px-Mono-Uppercase-Ebene trägt teils allein stehende Information (Achsen, fc-ticks, Verfügbar-Zeilen), das ist per Zoom kompensierbar, aber ohne Reserve.
- **Fix:** scroll-margin-top an Profil-Sektionen, Regel für Sticky-Verhalten bei kleinem effektiven Viewport (Subnav kollabiert oder löst sich), Mikro-Typo nicht als einziger Träger einer Information.

#### A11Y-13 · Touch-Ziele im Responsive-Fall unter 24px

- **Severity:** Low
- **Fundstelle:** `DESIGN.md` filter-chip, badge-1x2, rating-chip (Padding-Werte Frontmatter), `EXPERIENCE.md` Responsive (Z. 153, mobile Lese-Flows), Wochentabs (Z. 66).
- **Befund:** Filter-Chips (2px 9px Padding, etwa 20px Höhe), Tages-Chips und Badges liegen unter 24px Zielgröße. WCAG 2.1 AA fordert das nicht (2.5.5 ist AAA), WCAG 2.2 AA (2.5.8, 24px) würde brechen. Die mobilen Lese-Flows (Spielübersicht filtern, Wochentabs) nutzen genau diese Chips. Spielzeilen als ganze klickbare Zeilen sind dagegen vorbildlich.
- **Fix:** Mindest-Hit-Area 24px über Padding oder Pseudo-Element für Chips im Unter-1024-Fall, Optik bleibt unverändert.

---

## Anhang: Nachgerechnete Kontraste (Auszug)

Bestätigte Claims (Text auf Tint, jeweils über surface-2 komponiert, Soll 4,5:1):

| Paar | Dark | Light |
|---|---|---|
| r-bad-text auf 10 %-Tint | 5,28 | 5,45 |
| r-low-text auf 10 %-Tint | 5,76 | 6,32 |
| r-mid-text auf 10 %-Tint | 7,37 | 4,68 |
| r-good-text auf 10 %-Tint | 6,70 | 6,08 |
| r-vgood-text auf 10 %-Tint | 5,87 | 6,22 |
| r-top-text auf 14 %-Tint | 6,72 | 4,63 |
| accent-text auf 14 %-Tint | 7,73 | 6,11 |
| hit-text auf 8 %-Tint (Badge) | 6,90 | 6,23 |
| exp-text auf 9 %-Tint (Tag) | 7,48 | 4,73 |
| live-text auf surface-2 | 5,51 | 6,30 |
| text-muted auf surface-2 | 4,69 | 5,27 |
| Fokus-Ring accent auf floor (Soll 3,0) | 4,24 | 4,89 |

Gefundene Brüche:

| Paar | Wert | Soll |
|---|---|---|
| text-muted auf recess (Dark, Row-Hover) | 4,32 | 4,5 |
| text-muted-light auf recess-light | 4,38 | 4,5 (Claim: "alle Flächen") |
| Datenpunkt r-low-light auf surface-2-light | 2,94 | 3,0 |
| Datenpunkt r-mid-light auf surface-2-light | 2,92 | 3,0 |
| r-none auf surface-2-light | 2,26 | 3,0 |
| heat-hot-light vs pitch-light | 1,74 | 3,0 |
| heat-warm-light / cool / cold vs pitch-light | 1,32 / 1,25 / 1,22 | 3,0 |
| heat-warm / heat-cool vs pitch (Dark) | 2,15 / 1,53 | 3,0 |
| Datenpunkt r-top auf surface-2 (Dark) | 3,06 (ohne Reserve) | 3,0 |
