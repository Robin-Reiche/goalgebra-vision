---
name: Goalgebra
description: Forecast-first Football-Intelligence-Plattform als Analyse-Terminal. Ein Design-System, zwei Themes, Farbe ausschließlich für Daten.
status: final
updated: 2026-07-15
colors:
  # EIN Komponenten-Set, zwei Token-Sätze. Unsuffixierte Token = Dark (Default),
  # Suffix -light = Light-Theme. Werte exakt aus direction-fusion.html (bestätigt),
  # ausgenommen die Kontrast-Nachbesserungen der Validierungsrunde 2026-07-10
  # (text-muted, text-muted-light, heat-warm, heat-warm-light, heat-hot-light),
  # alle nachgerechnet, siehe Kontrast-Regeln.
  # Alpha-Werte als 8-stelliges Hex (RRGGBBAA), Herkunfts-Alpha im Kommentar.
  # Die Frontmatter-Zusatzkeys status und updated sind eine bewusste Erweiterung
  # der DESIGN.md-Spec (Draft-Tracking), strikte Parser dürfen sie ignorieren.
  #
  # shadcn-Mapping (dieses System ist eine Extension der shadcn-Defaults):
  #   floor → --background · text-primary → --foreground · surface-2 → --card
  #   surface-3 → --popover · recess → --muted · text-secondary → --muted-foreground
  #   hairline → --border · hairline-strong → --input · accent → --primary und --ring
  #   r-bad → --destructive · rounded.lg → --radius
  # Alle r-*, *-text, heat-*, pitch-* und Status-Token sind Goalgebra-Erweiterungen
  # ohne shadcn-Gegenstück. [ASSUMPTION: die Zuordnung selbst ist Ableitung, nirgends
  # explizit entschieden, plausibel aus Stack (Next.js + Tailwind + shadcn/ui).]

  # ── Flächen-Leiter Dark (kein reines Schwarz) ──
  floor: '#08090A'
  surface-1: '#0E0F12'
  surface-2: '#14161A'
  surface-3: '#1B1E24'
  recess: '#1B1E24'              # Vertieft (Tracks, aktive Nav), = surface-3
  hairline: '#FFFFFF12'          # weiß, α 0.07
  hairline-strong: '#FFFFFF1F'   # weiß, α 0.12
  # ── Text Dark ──
  text-primary: '#E4E5E9'        # nie reines Weiß
  text-secondary: '#8A8F98'
  text-muted: '#868B94'          # ≥ 4,5:1 auf allen Flächen inkl. recess (4,88:1, nachgerechnet)
  # ── Brand-Akzent Dark ──
  accent: '#5E6AD2'
  accent-text: '#A9B2F0'         # Akzent-Ziffern/-Labels auf Tint, kontrastfest
  # ── SV-Rating-Skala Dark (Sofascore-Original) mit -text-Token je Stufe ──
  r-none: '#A4A9B3'              # kein Rating
  r-bad: '#DC0C00'               # < 6,0
  r-bad-text: '#F4594E'
  r-low: '#ED7E07'               # 6,0+
  r-low-text: '#ED7E07'
  r-mid: '#D9AF00'               # 6,5+
  r-mid-text: '#D9AF00'
  r-good: '#00C424'              # 7,0+
  r-good-text: '#00C424'
  r-vgood: '#00ADC4'             # 8,0+
  r-vgood-text: '#00ADC4'
  r-top: '#374DF5'               # 9,0+
  r-top-text: '#8FA0FF'
  # ── Status-Rollen Dark (Aliase, fest an die Skala gekoppelt) ──
  live: '#DC0C00'                # = r-bad
  live-text: '#F4594E'
  hit: '#00C424'                 # = r-good (Vorhersage-Treffer)
  hit-text: '#00C424'
  exp: '#D9AF00'                 # = r-mid (Experimentell)
  exp-text: '#D9AF00'
  # ── Spielfeld und Heatmap-Thermik Dark ──
  pitch: '#0D1110'
  pitch-line: '#FFFFFF1A'        # weiß, α 0.10
  heat-cold: '#374DF533'         # α 0.20
  heat-cool: '#00ADC442'         # α 0.26
  heat-warm: '#D9AF0080'         # α 0.50, komponiert #736008 auf pitch = 3,08:1
  heat-hot: '#D9AF00AD'          # α 0.68, komponiert #987C05 auf pitch = 4,73:1

  # ══ Light-Theme: warme Stone-Neutrals, identische Systematik ══
  floor-light: '#ECEAE7'
  surface-1-light: '#F4F2EF'
  surface-2-light: '#FBFAF8'
  surface-3-light: '#FFFFFF'
  recess-light: '#E7E5E4'
  hairline-light: '#1C191714'          # Ink, α 0.08
  hairline-strong-light: '#1C191726'   # Ink, α 0.15
  text-primary-light: '#1C1917'
  text-secondary-light: '#57534E'
  text-muted-light: '#665F59'          # ≥ 4,5:1 auf allen Flächen inkl. recess-light (5,00:1, nachgerechnet)
  accent-light: '#4C59C9'              # gleiche Indigo-Hue, für Hell abgedunkelt
  accent-text-light: '#3B47AE'
  r-none-light: '#A4A9B3'
  r-bad-light: '#D92D20'
  r-bad-text-light: '#B42318'
  r-low-light: '#DD7A02'
  r-low-text-light: '#9A3412'
  r-mid-light: '#B78E00'
  r-mid-text-light: '#92600A'
  r-good-light: '#189A4A'
  r-good-text-light: '#166534'
  r-vgood-light: '#0894AC'
  r-vgood-text-light: '#155E75'
  r-top-light: '#374DF5'
  r-top-text-light: '#374DF5'
  live-light: '#D92D20'
  live-text-light: '#B42318'
  hit-light: '#189A4A'
  hit-text-light: '#166534'
  exp-light: '#B78E00'
  exp-text-light: '#92600A'
  pitch-light: '#F3F1EE'
  pitch-line-light: '#1C19171F'        # Ink, α 0.12
  heat-cold-light: '#374DF524'         # α 0.14
  heat-cool-light: '#0894AC33'         # α 0.20
  heat-warm-light: '#92600A8C'         # α 0.55, komponiert #BEA171 auf pitch-light = 2,18:1
  heat-hot-light: '#92600AE6'          # α 0.90, komponiert #9C6E21 auf pitch-light = 3,99:1
typography:
  # UI-Schrift Inter (Variable), jede Zahl in Mono mit Tabellensatz.
  # Basis 13px statt shadcn-üblicher 14px: bewusst dichteres Terminal-Register.
  # Rollen ohne fontFamily erben die Familie von body.
  body:
    fontFamily: '"Inter Variable", "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif'
    fontSize: 13px
    fontWeight: '400'
    lineHeight: '1.5'
  heading-page:            # Seitenkopf, z.B. "Spiele"
    fontSize: 17px
    fontWeight: '600'
    letterSpacing: -0.02em
  heading-entity:          # Entitätskopf, z.B. Spielername im Profil
    fontSize: 21px
    fontWeight: '600'
    lineHeight: '1.2'
    letterSpacing: -0.02em
  heading-panel:           # Panel-Titel
    fontSize: 12.5px
    fontWeight: '600'
    letterSpacing: -0.01em
  meta:                    # Panel-Subs, Untertitel, Fußnoten
    fontSize: 11px
    lineHeight: '1.45'
  label-micro:             # Mono-Uppercase-Strukturanker (Tabellen-Header, Keys, Kicker)
    fontFamily: 'ui-monospace, "SF Mono", "Cascadia Mono", "Segoe UI Mono", Menlo, Consolas, monospace'
    fontSize: 10px
    fontWeight: '500'
    letterSpacing: 0.07em
  num:                     # jede Zahl der UI, immer mit font-variant-numeric tabular-nums
    fontFamily: 'ui-monospace, "SF Mono", "Cascadia Mono", "Segoe UI Mono", Menlo, Consolas, monospace'
    letterSpacing: -0.01em
  num-hero:                # Held-Zahlen (Marktwert, großes Saisonrating)
    fontFamily: 'ui-monospace, "SF Mono", "Cascadia Mono", "Segoe UI Mono", Menlo, Consolas, monospace'
    fontSize: 22px
    fontWeight: '600'
    letterSpacing: -0.02em
rounded:
  # Radius-Band 4 bis 10px, bewusst enger als shadcn-Defaults. rounded.lg = shadcn --radius.
  xs: 4px        # Tags, 1X2-Badges, Marken-Mark
  sm: 5px        # Rating-Chips, Datenstand-Chip, kleine Buttons
  DEFAULT: 6px   # Nav-Items, Buttons, Suchfeld, Tages-Chips
  md: 6px
  lg: 8px        # Panels, Avatare
  xl: 10px       # App-Rahmen, große Container
  full: 9999px   # ausschließlich Filter-Chips
spacing:
  # [ASSUMPTION: Leiter formalisiert aus den in direction-fusion.html gemessenen
  # Werten (2/4/6/8/10/14/20), als verbindliche Skala nirgends explizit entschieden.]
  '1': 2px
  '2': 4px
  '3': 6px
  '4': 8px
  '5': 10px
  '6': 14px
  '7': 20px
  pad-panel: 14px      # Panel-Innenraum
  pad-page: 20px       # Seiten-Innenraum
  gap-grid: 14px       # Abstand zwischen Panels
  sidepanel-width: 316px   # rechte Seitenspalte der Detail-Ansichten, grid-tragend
components:
  panel:
    background: '{colors.surface-2}'
    border: '1px solid {colors.hairline}'
    radius: '{rounded.lg}'
    header-padding: '11px 14px 9px'
    body-padding: '{spacing.pad-panel}'
  rating-chip:
    radius: '{rounded.sm}'
    padding: '1px 7px'
    fontSize: 12px
    fontWeight: '600'
    note: 'Parametrisch je Rating-Stufe: color = r-*-text der Stufe, Background = color-mix(in srgb, Stufenfarbe 10 %, transparent), Border = 1px solid color-mix(in srgb, Stufenfarbe 35 %, transparent). r-top abweichend mit 14 % Fläche und 45 % Border'
  rating-chip-big:
    fontSize: 20px
    padding: '4px 12px'
    radius: 7px
  badge-1x2:
    fontSize: 10px
    padding: '2px 6px'
    radius: '{rounded.xs}'
    color: '{colors.text-secondary}'
    tip-color: '{colors.accent-text}'
    tip-marker: '"▸" als Mono-Präfix vor dem getippten Ausgang'   # zweiter Kanal neben dem Tint
    hit-color: '{colors.hit-text}'
  tag:
    fontSize: 10px
    padding: '2px 7px'
    radius: '{rounded.xs}'
    letterSpacing: 0.08em
    note: 'Mono, Uppercase. Varianten: exp (Experimentell), heur (Heuristik), basis (Datentiefe)'
  role-badge:
    color: '{colors.accent-text}'
    background: 'color-mix(in srgb, {colors.accent} 14 %, transparent)'
    border: '1px solid color-mix(in srgb, {colors.accent} 45 %, transparent)'
    radius: '{rounded.sm}'
    padding: '3px 9px'
  sidebar:
    width: 216px
    rail-width: 52px
    background: '{colors.surface-1}'
    border-right: '1px solid {colors.hairline}'
    item-padding: '6px 10px'
    item-radius: '{rounded.md}'
    item-active-background: '{colors.recess}'
    item-active-icon: '{colors.accent-text}'
  topbar:
    height: 46px
    border-bottom: '1px solid {colors.hairline}'
  table:
    row-padding: '6px 8px'
    row-divider: '1px solid {colors.hairline}'
    row-hover: '{colors.recess}'
    note: 'Header: {typography.label-micro} in {colors.text-muted}, Uppercase'
  avatar:
    size: 64px
    radius: '{rounded.lg}'
    background: '{colors.surface-3}'
    color: '{colors.text-muted}'
  filter-chip:
    radius: '{rounded.full}'
    color: '{colors.text-secondary}'
    border: '1px solid {colors.hairline-strong}'
    background: 'transparent'
    active-color: '{colors.accent-text}'
    active-border: 'color-mix(in srgb, {colors.accent} 50 %, transparent)'
    active-background: 'color-mix(in srgb, {colors.accent} 14 %, transparent)'
  tabs:
    active-color: '{colors.text-primary}'
    active-indicator: '1px solid {colors.accent}'   # Unterkante
    inactive-color: '{colors.text-secondary}'
    note: 'Gilt auch für den aktiven Anker im Sticky-Subnav des Profils'
  compare-tray:
    background: '{colors.surface-1}'
    border-top: '1px solid {colors.hairline-strong}'
    height: 44px
    counter: '{typography.label-micro} in {colors.accent-text}'   # Mono-Zähler „2/3"
    slot-chip: 'Spielername plus Entfernen-X, {rounded.sm}, {colors.surface-2} mit {colors.hairline}'
    collapsed: 'kompakter Mono-Chip mit Zähler, {rounded.md}'     # kein Pill, rounded.full bleibt Filter-Chips vorbehalten
---

> Referenz-Artefakte (Mockups unter `mockups/`, Wireframes unter `wireframes/`) illustrieren dieses System. Bei Widerspruch gewinnen die Spines (dieses Dokument und `EXPERIENCE.md`) gegen jeden Mock oder Wireframe.

## Brand & Style

Goalgebra ist ein Forecast-first Analyse-Terminal für Football Intelligence, kein Consumer- oder Wett-Dashboard. Die Produktfamilie verwendet dieselbe visuelle Grammatik, kennzeichnet aber den Bereich und Reifegrad auf jeder Oberfläche eindeutig: **Goalgebra Forecast · MVP**, **Goalgebra Vision · verpflichtender Praktikumsstrang** und **Goalgebra Scout · Post-MVP**. Die bestätigte Fusion trägt eine Persönlichkeit über zwei Themes: das Grundgerüst von Precision Dark (Flächen-Leiter statt Schatten, 1px-Hairlines, Mono-Ziffern mit Tabellensatz, ein disziplinierter Indigo-Akzent) und die warme Stone-Neutralwelt von Clean Light als vollwertiges zweites Theme. Dark ist Default. Kein Selektor unterscheidet die Themes, nur die Token wechseln.

→ Visuelle Referenz: [mockups/direction-fusion.html](mockups/direction-fusion.html) — die bestätigte Fusion als Mock: Token-Legende und Komponenten-Streifen in beiden Themes.

Die Kurzformel aus den Vorbildern: **Linears Zurückhaltung** (genau ein chromatischer UI-Akzent, vier Surface-Stufen, präzise Hairlines, negatives Tracking, nichts Dekoratives), **peec.ais Datenfokus** (monochromes Chrome, Farbe fast nur in den Daten, Mono-Zahlen, warme Neutrals statt Default-Slate) und **Sofascores semantische Farbskala plus gemeisterte Dichte** (jeder Fußballfan liest die Rating-Farben ohne Legende, nichts ist Deko). Dazu der Nutzer-Anspruch: Apple-Minimalismus, aber mit Farbe dort, wo Farbe Bedeutung trägt.

Drei Anti-Patterns sind harte Grenzen:

- **KI-Slop:** kaltes Slate-Grau mit `rounded-lg border bg-card` auf jeder Fläche, Lila-Gradients, Glow-Blobs, Emoji als Icons, gleichförmige Card-Grids mit dekorativen Sparklines, Badge-Pill-Inflation, Glassmorphism.
- **Wett-Portale:** überladene, blinkende Quoten-Flächen, Alarm-Farben als Aufmerksamkeitstrick, Clickbait-Dringlichkeit. Goalgebra zeigt Wahrscheinlichkeiten ruhig, mit sichtbarem "keine Wettberatung"-Hinweis.
- **Daten-Notebook:** statische Matplotlib-Optik, Streamlit-Ästhetik. Alle Charts sind web-nativ, interaktiv und folgen den Token dieses Systems.

Technisch setzt das System auf shadcn/ui auf: Verhalten und Struktur der Komponenten kommen von shadcn, die visuelle Schicht kommt vollständig aus den Token dieses Dokuments (Mapping im Frontmatter). Was das Mapping nicht abdeckt, ist Goalgebra-Erweiterung, nicht shadcn-Anpassung im Einzelfall.

## Colors

Die zentrale Regel: **Farbe kommt ausschließlich aus den Daten, das Chrome bleibt neutral.** Es gibt genau drei chromatische Farbsysteme (Rating-Skala, Heatmap-Thermik, Brand-Akzent), alles andere ist Neutral-Leiter.

### Flächen-Leiter (beide Themes)

Erhöhung wird über hellere Flächen ausgedrückt, nie über Schatten. Dark steigt von {colors.floor} (Page-Floor, kein reines Schwarz) über {colors.surface-1} (Region) und {colors.surface-2} (Panel) zu {colors.surface-3} (Hover). Light übersetzt exakt dieselbe Leiter in warme Stone-Neutrals, Erhöhung heißt heller Richtung Weiß: {colors.floor-light} bis {colors.surface-3-light}. {colors.recess} bzw. {colors.recess-light} markiert Vertieftes (Progress-Tracks, aktive Nav-Items, Eingabefelder-Grund). Trennung leisten Hairlines: {colors.hairline} für Standard, {colors.hairline-strong} für Container-Ränder und betonte Kanten.

Text hat drei Stufen: {colors.text-primary} (Dark nie reines Weiß, Light tiefes Ink), {colors.text-secondary} für Sekundäres, {colors.text-muted} für Labels und Fußnoten, in beiden Themes mit mindestens 4,5:1 auf den Panel-Flächen abgesichert.

### Brand-Akzent

Ein Indigo, sparsam und ausschließlich funktional: {colors.accent} (Light: {colors.accent-light}, gleiche Hue, abgedunkelt). Einsatzorte sind Interaktion (aktive Filter-Chips, aktive Tages-Chips, Fokus), der Ähnlichkeits-Score samt Balken, der gleitende Schnitt in Verlaufs-Charts, das Rollen-Badge, der Tipp im 1X2-Badge und das Forecast-Band. Auf Akzent-Tints steht nie die Akzentfarbe selbst, sondern {colors.accent-text} bzw. {colors.accent-text-light}. Der Akzent ist niemals Dekoration und niemals Bedeutungsträger für Ratings.

[ASSUMPTION] Fokus-Ring: 2px {colors.accent} mit 2px Offset auf allen interaktiven Elementen. Nirgends spezifiziert, plausibler Default im Linear-Register und deckungsgleich mit dem shadcn-`--ring`-Mapping.

### SV-Rating-Skala (semantische Datenfarbe Nr. 1)

Die Sofascore-Originalskala im Dark-Theme, für Light kontrastfest abgedunkelt. Jede Stufe hat einen Flächen-/Tint-Token und einen eigenen **-text-Token** für Ziffern und Labels auf dem Tint:

| Stufe | Dark Fläche | Dark Text | Light Fläche | Light Text |
|---|---|---|---|---|
| kein Rating | {colors.r-none} | — | {colors.r-none-light} | — |
| < 6,0 | {colors.r-bad} | {colors.r-bad-text} | {colors.r-bad-light} | {colors.r-bad-text-light} |
| 6,0+ | {colors.r-low} | {colors.r-low-text} | {colors.r-low-light} | {colors.r-low-text-light} |
| 6,5+ | {colors.r-mid} | {colors.r-mid-text} | {colors.r-mid-light} | {colors.r-mid-text-light} |
| 7,0+ | {colors.r-good} | {colors.r-good-text} | {colors.r-good-light} | {colors.r-good-text-light} |
| 8,0+ | {colors.r-vgood} | {colors.r-vgood-text} | {colors.r-vgood-light} | {colors.r-vgood-text-light} |
| 9,0+ | {colors.r-top} | {colors.r-top-text} | {colors.r-top-light} | {colors.r-top-text-light} |

Tints entstehen systematisch per `color-mix(in srgb, STUFENFARBE X %, transparent)`: rund 8 bis 14 % für Flächen (Kanon: 10 %), 35 bis 55 % für Borders (Kanon: 35 %), in beiden Themes gleich. Akzent-Tints nutzen 14 % Fläche und 45 bis 55 % Border.

{colors.r-none} ist reine Flächen- und Border-Tint-Farbe für „kein Rating"-Kennzeichnungen (z. B. gestricheltes Tag), nie Text- oder Markerfarbe (Light nur 2,26:1). Verlaufspunkte ohne Rating entfallen als Lücke in der Linie, statt in r-none zu rendern.

**Systemregel Zweikanal:** Die Skalenfarbe ist nie alleiniger Bedeutungsträger. Jede Verwendung führt Zahl, Position oder Textlabel als zweiten Kanal (Chip-Ziffer, y-Achsen-Position, Badge-Text). Das ist der Farbfehlsichtigkeits-Floor aus dem Accessibility-Beschluss.

### Heatmap-Thermik (semantische Datenfarbe Nr. 2)

Helligkeitsmonoton und rotgrün-tauglich: Blau über Cyan nach Gold. Dark: {colors.heat-cold} → {colors.heat-cool} → {colors.heat-warm} → {colors.heat-hot}, Light entsprechend mit den -light-Token. Intensität wird zusätzlich über Alpha codiert, nie nur über Hue. Heatmaps liegen immer auf der Spielfeld-Fläche {colors.pitch} mit Linien in {colors.pitch-line}. Jede Heatmap trägt eine Verlaufs-Legende (gering → hoch).

**Systemregel Thermik-Kontrast:** Die heißeste Stufe hält mindestens 3:1 gegen pitch (nachgerechnet: Dark 4,73:1, Light 3,99:1 nach der Nachbesserung von heat-hot-light auf Basis #92600A). Als zweiter Formkanal trägt die hot-Zone eine 1px-Konturlinie in der Voll-Ton-Basisfarbe ihrer Stufe (Dark #D9AF00, Light #92600A), damit die Kernzone auch bei Blur und Sehschwäche lesbar bleibt.

### Status-Rollen: Live, Treffer, Experimentell

Eigene Rollen-Token, fest an die Skala gekoppelt, damit keine vierte Farbwelt entsteht: **Live** = {colors.live} (Rot der Skala), **Treffer** (Vorhersage korrekt) = {colors.hit} (Grün der Skala), **Experimentell** = {colors.exp} (Gold der Skala). Jede Rolle hat ihren -text-Token für Text auf Tint. Die Anwendung im 1X2-Badge (neutral, Tipp mit ▸-Marker, Treffer mit Wortlabel) spezifiziert der Components-Eintrag zu {components.badge-1x2}.

### Metrik-Kategorien

Aufbau, Defensive und Offensive gruppieren Statistik-Blöcke rein typografisch: neutraler Punkt-Marker ({colors.text-muted}) plus Uppercase-Textlabel, **keine eigene Farbachse**. Farbe bleibt exklusiv bei Rating-Skala, Thermik und Akzent.

### Kontrast-Regeln

WCAG AA ist verifiziert eingebaut und Systempflicht: Text auf Tints nutzt immer den -text-Token seiner Stufe (nie die Flächenfarbe als Textfarbe im Light-Theme), {colors.text-muted} hält 4,5:1 auf allen Flächen inklusive {colors.recess} (nachgerechnet: Dark 4,88:1 auf recess und 5,29:1 auf surface-2, Light 5,00:1 auf recess-light), Rating-, Treffer- und Heatmap-Codierung sind farbfehlsichtigkeits-sicher über den Zweikanal-Grundsatz und die helligkeitsmonotone Thermik. Bedeutungstragende Chart-Grafik hält 3:1: Datenpunkte tragen dafür einen 1px-Stroke im -text-Token ihrer Stufe (alle -text-Token nachgerechnet ≥ 5:1 auf surface-2 in beiden Themes).

## Typography

Inter (Variable) ist die einzige UI-Schrift, ui-monospace der Zahlen- und Strukturkanal. Basis ist {typography.body.fontSize} bei Zeilenhöhe 1,5, bewusst eine Stufe dichter als der shadcn-Default: das Produkt ist ein dichtes Daten-Terminal, kein Marketing-Screen.

- **Headings** tragen negatives Tracking ({typography.heading-page}, {typography.heading-entity}, {typography.heading-panel}), Gewicht 600, keine Display-Größen darüber. Die größte Schrift der App ist der Entitätskopf mit 21px.
- **Jede Zahl** läuft in {typography.num}: Monospace mit `font-variant-numeric: tabular-nums`, damit Kolonnen in Tabellen, Scores und Prozente exakt fluchten. Held-Zahlen (Marktwert, großes Saisonrating) in {typography.num-hero}.
- **{typography.label-micro}** ist der Strukturanker: Mono, Uppercase, gesperrt (0.06 bis 0.08em, Kicker bis 0.14em). Einsatz in Tabellen-Headern, Bio-Keys, Liga-Headern und Sektions-Labels.
- **{typography.meta}** für Panel-Untertitel, Legenden und Fußnoten in {colors.text-muted}.

Keine zweite Schriftfamilie, keine Serifen-Momente, kein Fettdruck als Farbersatz.

## Layout & Spacing

Die Dichte ist Sofascore, die Ruhe ist Linear: strikte Zeilenhöhen, klare Trennlinien, konsequent rechtsbündige Zahlen. Weißraum entsteht über die Leiter {spacing.gap-grid} zwischen Panels und {spacing.pad-panel} im Panel, nicht über großzügige Einzelabstände.

- **App-Shell:** persistente linke Sidebar mit {components.sidebar.width} (Rail-Modus {components.sidebar.rail-width}, nur Icons mit Tooltips), daneben die Content-Spalte. Topbar {components.topbar.height} mit globaler Suche. Datenstand-Chip und Theme-Toggle: siehe Sidebar unter Components.
- **Content-Grid:** Arbeitsbreite bis etwa 1280px, seit Epic 10 in UX-DR18 verankert: breitenproportionale Grafiken (Spielfeld, Charts) wachsen nicht über die Arbeitsbreite hinaus und ihr Skeleton trägt denselben Deckel in derselben Ziel-Geometrie. Detail-Ansichten nutzen eine Hauptspalte plus rechte Seitenspalte von {spacing.sidepanel-width} (Rolle, Ähnliche Spieler), Panel-Paare als Zwei-Spalten-Duo mit {spacing.gap-grid}.
- **Zeilenrhythmus:** Tabellenzeilen {components.table.row-padding}, Match-Zeilen 8px vertikal, Panel-Header {components.panel.header-padding}. Dicht heißt geordnet, nicht gequetscht.
- **Desktop-first:** Zielplattform ist der Desktop-Browser, responsive als Qualitätsanspruch. [ASSUMPTION] Unter etwa 1024px klappt die Sidebar automatisch in den Rail-Modus, konkrete Breakpoints sind nirgends entschieden.

→ Shell-Referenz: [mockups/nav-sidebar.html](mockups/nav-sidebar.html) — App-Shell mit expandierter 216px-Sidebar (Datenstand-Chip, Theme-Toggle) und Rail-Zustand mit Tooltips.

## Elevation & Depth

**Hairlines statt Schatten.** Hierarchie entsteht ausschließlich über die Flächen-Leiter (höher = heller) und 1px-Linien in {colors.hairline} bzw. {colors.hairline-strong}. Panels, Karten und Chips tragen keine Box-Shadows, keine Glows, keine Gradients als Tiefenersatz.

Die einzige Ausnahme sind echte Overlay-Ebenen: Tooltips (und sinngemäß Popover/Dropdowns) liegen auf {colors.surface-3} mit Hairline-Border und dürfen einen dezenten Ablöse-Schatten tragen (Dark: `0 2px 8px rgba(0,0,0,0.4)`, belegt am Rail-Tooltip). [ASSUMPTION] Im Light-Theme derselbe Schatten mit Ink-Basis und geringerer Deckung (etwa `0 2px 8px rgba(28,25,23,0.15)`), der Light-Wert ist nirgends belegt.

## Shapes

Radius-Band 4 bis 10px, nüchtern und werkzeughaft: {rounded.xs} für Tags und 1X2-Badges, {rounded.sm} für Rating-Chips und kleine Buttons, {rounded.md} als Default für Nav-Items, Buttons und Eingaben, {rounded.lg} für Panels und Avatare, {rounded.xl} für den App-Rahmen. Der große Rating-Chip nutzt 7px als Zwischenwert. {rounded.full} ist exklusiv für Filter-Chips reserviert, sonst gibt es keine Pills und keine Kreise als Flächen. Kein `rounded-2xl`, nirgends. Grafiken und Spielfeld-Flächen folgen den Container-Ecken.

Einzige Ausnahme vom Kreis-Verbot: Spieler-Marker auf Spielfeld-Grafiken (Aufstellung, 2D-Feld-Replay) sind Kreise. Dort ist der Kreis Fachkonvention und Daten-Grafik, kein UI-Chrome. [ASSUMPTION] Nirgends entschieden, löst die Kollision zwischen Formations-Konvention und Kreis-Verbot auf.

## Components

Alle Komponenten existieren einmal, Themes wechseln nur die Token. shadcn-Komponenten liefern Verhalten (Dialog, Popover, Tabs, Command), die visuelle Schicht kommt aus diesem System.

→ Komponenten im Einsatz zeigen die sechs Key-Screen-Mocks unter `mockups/`, je Surface verlinkt und beschriftet in `EXPERIENCE.md` (Information Architecture).

- **Rating-Chip** ({components.rating-chip}): getönt statt gefüllt, das ist die bewusste Abweichung vom Sofascore-Vorbild (Terminal-Ruhe statt Vollflächen-Chip). Mono-Ziffer 600 in der -text-Farbe der Stufe auf 10 %-Tint mit 35 %-Border, {rounded.sm}. Große Variante ({components.rating-chip-big}) mit 20px-Ziffer für den Profilkopf. Die Ziffer ist immer sichtbar (Zweikanal-Regel), Kurzeinsätze zeigen statt Chip das Label "zu kurz für Rating" in {colors.text-muted}.
- **1X2-/Vorhersage-Badges** ({components.badge-1x2}): Mono 10px, neutral mit Hairline-Border. Der Modell-Tipp trägt Akzent-Tint plus den ▸-Marker als Mono-Präfix („▸ X · 31"), der eingetretene Treffer den hit-Tint samt Wortlabel "Treffer". Farbe ist nie der einzige Tipp-Kanal. Kein Badge bei fehlender Vorhersage, stattdessen "keine Vorhersage · Datenlage" als Mono-Text in {colors.text-muted}. Der Hinweis "Analyse-Demonstration, keine Wettberatung" steht als Mono-Fußzeile im Panel-Footer.
- **Tags** ({components.tag}): Mono, Uppercase, gesperrt, {rounded.xs}. Varianten: **Experimentell** ({colors.exp-text} auf 9 %-exp-Tint mit 45 %-Border), **Heuristik** (neutral in {colors.text-muted}), **Datentiefe: Basis** (r-low-Tint) für dünn abgedeckte Ligen. Fehlende Einzelwerte erscheinen als gestricheltes Mono-Tag. Prognose-Kennzeichnungen (voraussichtliche Aufstellung, Konfidenz-Prozente) folgen demselben Muster. [ASSUMPTION] Abweichende Quellenwerte in der Prüf-Queue: gestrichelte Unterstreichung plus Wortlabel „weicht ab" (Zweikanal), nicht abgedeckte Quellen als gestricheltes Tag. Aus dem Key-Screen-Mock des Daten-Bereichs übernommen, nirgends explizit entschieden.
- **Rollen-Badge** ({components.role-badge}): Akzent-Tint mit sprechendem deutschen Rollennamen plus Konfidenz als Mono-Zusatz.
- **Tabellen** ({components.table}): Header in {typography.label-micro} und {colors.text-muted}, Zahlen rechtsbündig in {typography.num}, Zeilentrennung nur per Hairline, Hover auf {colors.recess}. Gruppenzeilen (Aufbau/Defensive/Offensive) mit neutralem Punkt-Marker. Perzentil-Zellen kombinieren Mono-Zahl und 44px-Mini-Balken in {colors.accent} auf {colors.recess}-Track.
- **Tabs** ({components.tabs}): aktiv = {colors.text-primary} mit 1px-Unterkante in {colors.accent}, inaktiv = {colors.text-secondary}, Hover hebt auf {colors.text-primary} ohne Unterkante. Dieselbe Optik trägt der aktive Anker im Sticky-Subnav. Keine shadcn-Default-Tab-Optik. [ASSUMPTION] Nirgends entschieden, abgeleitet aus dem Linear-Register.
- **Vergleichs-Tray** ({components.compare-tray}): andockende Leiste am unteren Rand des Inhaltsbereichs (überdeckt die Sidebar nicht) auf {colors.surface-1} mit {colors.hairline-strong}-Oberkante, Spieler-Slots als Chips mit Entfernen-X, Mono-Zähler „2/3" in {colors.accent-text}, daneben die Aktionen „Vergleichen" und „Leeren". Kollabiert zu einem kompakten Mono-Chip mit Zähler ({rounded.md}, kein Pill). Verhalten in `EXPERIENCE.md`. [ASSUMPTION] Platzierung und Optik nirgends entschieden, plausibler Default im Register.
- **Spielfeld-Marker** (Aufstellung, 2D-Feld-Replay): Kreise (Shapes-Ausnahme) mit Rückennummer in {typography.num}. Team-Unterscheidung zweikanalig: Heimteam gefüllt in {colors.accent}, Auswärtsteam offen mit 1.6px-Stroke in {colors.text-primary}, Ball als kleiner gefüllter Punkt in {colors.text-primary}, immer mit Teamnamen-Legende, nie Team-Farben. In der Aufstellungs-Grafik trägt der Marker zusätzlich den Rating-Chip. [ASSUMPTION] Encoding nirgends entschieden, abgeleitet aus der Zweikanal-Regel.
- **Panels** ({components.panel}): {colors.surface-2} mit Hairline und {rounded.lg}, Kopf aus Titel, Meta-Sub und optionalem Tag. Datenlücken rendern als **Gapbox**: gestrichelte Border, zentrierte Erklärung, Zeile "Verfügbar: …" in {typography.label-micro}. Lücken werden erklärt, nie als Fehler oder leere Fläche gezeigt.
- **Sidebar** ({components.sidebar}): {colors.surface-1} mit Hairline rechts, 7 Bereiche als Icon-plus-Label-Items, aktiv = {colors.recess}-Fläche mit Icon in {colors.accent-text}. Unten Datenstand-Snapshot (Mono-Chip, verlinkt in den Daten-Bereich) und Theme-Toggle. Rail-Modus: 32px-Icon-Buttons, Labels als Tooltip. Icons sind Hairline-Stroke-SVGs (Stroke 1.6), sparsam, nie in Panel-Headern.
- **Charts:** SVG-Text in Mono, Gridlines in {colors.hairline}, Achsen in {colors.text-muted}. Verlaufslinien (gleitender Schnitt) in {colors.accent}, Datenpunkte in der Rating-Skalenfarbe ihres Werts mit 1px-Stroke im -text-Token der Stufe (Kontrast-Regel, sichert 3:1 in beiden Themes). Heatmaps per Thermik auf {colors.pitch}. Forecast-Bänder: Akzent-Tint-Range mit Akzent-Median-Marke und Baseline-Marke in {colors.text-secondary}, immer mit Unsicherheits-Fußnote. Jeder Chart trägt eine Legende und die Datenbasis-Angabe. [ASSUMPTION] Serienfarben im 2-bis-3-Spieler-Vergleich (Radar-Overlay): Spieler A {colors.accent}, Spieler B {colors.r-vgood}, Spieler C {colors.r-mid}, als semantikfreie Leihfarben immer mit Namens-Label. Nirgends entschieden.
- **Chart-Encodings** (zweikanalig, keine Anzeige nur über Farbe): **Form** (S/U/N) als Buchstaben-Chips, S auf hit-Tint mit {colors.hit-text}, N auf r-bad-Tint mit {colors.r-bad-text}, U neutral in {colors.text-secondary}, der Buchstabe ist immer sichtbar. **Shotmap:** Ergebnis über Form (Tor = gefüllter Marker in {colors.hit}, kein Tor = offener Marker mit Stroke in {colors.text-secondary}, geblockt = Kreuz), xG über Markergröße, mit Legende. **Momentum-Graph:** eine Fläche in Akzent-Tint um die Nullachse, oben Heim, unten Auswärts, Teamnamen als Label an den Flanken, keine Team-Farben. [ASSUMPTION] Encodings nirgends entschieden, abgeleitet aus der Zweikanal-Regel.
- **Skeleton (Cold-Load):** {colors.recess}-Flächen in der Geometrie der Ziel-Panels, dezenter Opacity-Puls, entfällt bei prefers-reduced-motion. Keine Spinner-Seiten. [ASSUMPTION] Optik nirgends entschieden, abgeleitet aus Flächen-Leiter und Motion-Register.
- **Fortschrittsbalken** (Refresh, CV-Pipeline): Füllung in {colors.accent} auf {colors.recess}-Track, Wert als Mono-Zahl daneben. Tages-Chips der Wochentabs folgen der Filter-Chip-Farblogik auf {rounded.DEFAULT}, der Kalender-Popover liegt wie alle Popover auf {colors.surface-3} (siehe Elevation).
- **Avatar** ({components.avatar}): 64px, {rounded.lg}, Spielerfoto per Hotlink aus der Statistik-Quelle, kein Download und kein Proxy. Der Initialen-Platzhalter (Initialen in {colors.text-muted} auf {colors.surface-3}) bleibt der dokumentierte Fallback: er greift bei fehlender Quell-ID, bei Ladefehler und offline, das Layout springt dabei nicht (feste Box in der Ziel-Geometrie). Owner-Entscheid 2026-07-14 (UX-DR19 in der neuen Fassung), ersetzt die frühere Annahme "keine Spielerfotos, rechtlich ungeklärt".
- **Buttons und Eingaben:** Werkzeug-Buttons (Refresh) als Mono-Buttons auf {colors.recess} mit {colors.hairline-strong}, Hover hebt die Border auf {colors.text-muted}. Globale Suche als {colors.recess}-Feld mit Tastenkürzel-Chip. [ASSUMPTION] Motion: nur Hover- und Fokus-Transitions von 120 bis 160ms, keine Einzugs- oder Dekorationsanimationen. Nirgends entschieden, abgeleitet aus dem ruhigen Register. Verbindlich unabhängig davon: bei `prefers-reduced-motion` entfallen alle Transitions und Animationen, der Live-Punkt steht statisch, der Skeleton-Puls entfällt, das 2D-Feld-Replay bewegt sich nur auf Nutzer-Steuerung.

## Do's and Don'ts

| Do | Don't |
|---|---|
| Farbe ausschließlich für Daten: Rating-Skala, Heatmap-Thermik, ein Akzent | Farbige Dekoration, Lila-Gradients, Glow-Blobs, Team-Farben im Chrome |
| Rating-Chips getönt (Tint plus -text-Token, Ziffer immer sichtbar) | Vollflächige Farb-Chips mit weißer Ziffer (Sofascore-Original) oder Farbe ohne zweiten Kanal |
| Hierarchie über Flächen-Leiter und 1px-Hairlines | Box-Shadows, Elevation-Stufen, Glassmorphism |
| Jede Zahl in Mono mit Tabellensatz, rechtsbündig in Tabellen | Proportionalziffern, zentrierte Zahlenkolonnen |
| Status-Farben an die Skala koppeln (Live = Rot, Treffer = Grün, Experimentell = Gold) | Eigene vierte Farbwelt für Status erfinden |
| Datenlücken als Gapbox erklären ("für diese Liga nicht verfügbar") | Leere Panels, Nullwerte als Ersatz, Fehlermeldungen für normale Lücken |
| Unsicherheit zeigen: Intervalle, Konfidenz, Experimentell-Tag, Baseline-Marke | Punktwerte ohne Unsicherheit, überkonfidente Empfehlungs-Optik |
| Radius-Band 4 bis 10px, Pills nur für Filter-Chips | rounded-2xl, Badge-Pill-Inflation, Kreise als Flächen (einzige Ausnahme: Spielfeld-Marker) |
| Metrik-Kategorien typografisch gruppieren (Punkt plus Uppercase-Label) | Eigene Farbachse für Aufbau/Defensive/Offensive |
| Hairline-Stroke-Icons sparsam, Typo trägt die Hierarchie | Emoji als Icons, Icon in jedem Panel-Header |
| shadcn-Verhalten erben, visuelle Schicht nur über diese Token | shadcn-Default-Optik (Slate, bg-card-Grids) durchscheinen lassen |
| Beide Themes über Token bedienen, Dark als Default | Theme-spezifische Komponenten-Selektoren oder nur im Dark-Theme prüfen |
