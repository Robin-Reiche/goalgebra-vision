# Research: Visuelle Vorbilder fuer SquadVector

Stand: 2026-07-10. Quellen: Live-HTML/CSS von linear.app und peec.ai (per curl extrahiert, Hex-Werte verifiziert), Sofascore-Rating-Farben aus den offiziellen Rating-Guidelines (per Websuche verifiziert). Sofascore blockt direkte CSS-Extraktion, dort sind Layout-Aussagen aus WebFetch-Inhalt plus Produktwissen, entsprechend markiert.

---

## 1. Linear.app (Quelle: Live-HTML, verifiziert)

**Farbwelt (gemessen, haeufigste Werte der Homepage):**

| Rolle | Hex |
|---|---|
| Page-Floor (dominant, 316x) | `#08090a` |
| Surface-Lifts (Panel-Leiter) | `#191d20`, `#2e2e32`, `#3e3e44` |
| Primaertext (nie reines Weiss) | `#e4e5e9` / `#e2e4e7` |
| Sekundaertext | `#8a8f98`, `#9c9da1` |
| Tertiaertext / Muted | `#62666d` |
| Brand-Akzent (Lavendel-Indigo) | `#5e6ad2`, auf der aktuellen Homepage dunkler als `#4354b8` |
| Produkt-/Label-Farben (sparsam, nur semantisch) | Orange `#e5591d`, Pink `#f79ce0`, Cyan `#55cdff`, Gruen `#89d196`, Periwinkle `#8fa4ff` |

**Typografie:** Inter Variable, beruehmtes Custom-Weight 510 (zwischen Regular und Semibold, nur ueber Variable Font moeglich), OpenType-Features `cv01` (einstoeckiges a) und `ss03`. Headlines mit negativem Tracking (eigene letter-spacing-Tokens pro Titelgroesse). Monospace fuer Code und technische Werte.

**Dichte:** hohe Informationsdichte im Produkt, auf der Marketing-Seite viel Weissraum um dichte Screenshots. Klar definierte Typo-Stufen (micro, mini, small, regular, title-2 bis title-6).

**Karten/Borders/Schatten:** kaum Schatten. Stattdessen 1px-Hairline-Borders in low-alpha Weiss und die vierstufige Surface-Leiter (Erhoehung = hellere Flaeche, nicht Schatten). Dezente "Shine"-Gradients an Oberkanten (`#383b3f`). Radii moderat, keine rounded-2xl-Orgie.

**Dark/Light:** Dark-first. Der gesamte Look ist um das Fast-Schwarz herum gebaut.

**Akzent-Einsatz:** genau ein chromatischer Akzent (`#5e6ad2`), sparsam auf Brand-Mark, Focus-Rings und einem Primary-CTA pro Sektion. Alle anderen Farben nur als semantische Labels (Status, Prioritaet).

**Was den Look high-end macht:** Zurueckhaltung als System. Ein Akzent, eine Schriftfamilie mit negativem Tracking, vier Surface-Stufen, praezise 1px-Linien statt Schatten. Nichts Dekoratives, alles wirkt wie Software-Craft-Dokumentation.

---

## 2. Peec.ai (Quelle: Live-HTML, verifiziert. Framer-Site)

Produkt: Analytics-Dashboard fuer Brand-Sichtbarkeit in AI-Suchmaschinen. Als Referenz relevant, weil es ein datengetriebenes B2B-Dashboard mit sehr ruhigem Look ist.

**Farbwelt (gemessen):**

| Rolle | Hex |
|---|---|
| Canvas | `#ffffff`, `#fafafa`, `#f5f5f5`, `#f7f7f7` |
| Warme Stone-Toene (Tailwind-Stone-Skala) | `#fafaf9`, `#1c1917`, `#0c0a09` |
| Primaertext | `#171717`, `#262626` |
| Sekundaertext | `#404040`, `#525252` |
| Muted (meistgenutzter Grauwert) | `#737373` |
| Hairline-Borders | `#e5e5e5`, `#e9e9e9` |
| Datenfarben (einzige Buntheit) | Blau `#0099ff` (rgb 0,153,255), Gruen `#22c55e`, Delta-Rot `#f96b6b`, Delta-Gruen `#0b996e` |

**Typografie:** Geist und Geist Variable als UI-Schrift, Geist Mono und Fragment Mono fuer Zahlen, Labels und Tabellen. Negatives Tracking durchgehend (-0.01em bis -0.03em, auch -0.2px). Kleine Mono-Uppercase-Labels als Strukturanker.

**Dichte:** dichte Datentabellen und Chart-Widgets, aber mit grosszuegigem Weissraum drumherum. Editorial-minimal.

**Karten/Borders/Schatten:** praktisch keine Schatten. Hairline-Borders in hellem Grau, kleine Radii (5 bis 12px, 7px am haeufigsten). Karten unterscheiden sich vom Canvas nur um eine Graustufe.

**Dark/Light:** Light-first, warm-neutral (Stone statt kaltem Slate).

**Akzent-Einsatz:** die UI selbst ist monochrom. Farbe existiert fast nur in den Datenlinien und Delta-Indikatoren. Genau das macht die Charts zum Held.

**Was den Look high-end macht:** Farbe ist fuer Daten reserviert, Chrome ist grau. Monospace-Zahlen, praezise Hairlines, warme Neutrals statt Default-Slate. Wirkt wie ein Finanzterminal mit Ruhe.

---

## 3. Sofascore.com (Rating-Farben verifiziert, Layout aus WebFetch plus Produktwissen)

**Farbwelt:**

Rating-Skala (offiziell, verifiziert via Rating-Guidelines):

| Rating | Bedeutung | Hex |
|---|---|---|
| kein Rating | grau | `#A4A9B3` |
| 3.0 bis 5.9 | schwach | `#DC0C00` |
| 6.0 bis 6.4 | unterdurchschnittlich | `#ED7E07` |
| 6.5 bis 6.9 | durchschnittlich | `#D9AF00` |
| 7.0 bis 7.9 | gut | `#00C424` |
| 8.0 bis 8.9 | sehr gut | `#00ADC4` |
| 9.0 bis 10.0 | herausragend | `#374DF5` |

Brand-Primaerblau: `#374DF5` (identisch mit der hoechsten Rating-Stufe). Aus Produktwissen, nicht live gemessen: Web-Default ist ein helles Theme mit neutralgrauem Canvas und weissen Karten, dunkle App-Themes liegen um `#1a1c1e` bis `#22262a`. Diese Werte als Richtwert behandeln, nicht als Quelle zitieren.

**Typografie:** eigene kompakte Sans (Sofascore Sans), fette tabellarische Ziffern. Zahlen sind der Star: Rating-Chips als abgerundete Rechtecke mit weisser Bold-Ziffer auf Skalenfarbe.

**Dichte:** extrem hoch, das dichteste der drei Vorbilder. Live-Score-Listen, Statistik-Tabellen, Heatmaps, Radar-Charts, Formkurven, alles gestapelt. Funktioniert nur durch strikte Zeilenhoehen, klare Trennlinien und konsequente Rechtsbuendigkeit von Zahlen.

**Karten/Borders/Schatten:** flache weisse Karten mit mittleren Radii, kaum Schatten, Trennung eher durch Separatoren und Canvas-Kontrast als durch Borders.

**Akzent-Einsatz:** Farbe ist fast ausschliesslich semantisch. Rating-Skala, Live-Indikator (rot), Team-Farben, Sieg/Niederlage. Das UI-Chrome selbst bleibt neutral plus Brand-Blau.

**Was den Look high-end macht:** gemeisterte Dichte. Farbcodierung traegt Bedeutung (jeder Fussballfan liest die Rating-Farben ohne Legende), nichts ist Deko.

---

## 4. Anti-Referenz: AI-Slop vermeiden

Merkmale generischer KI-generierter Dashboards, die SquadVector nicht haben darf:

1. **Default-shadcn-Look:** kaltes Slate-Grau, `rounded-lg border bg-card` auf jeder Flaeche, Lucide-Icons in jedem Header, identische Card-Grids in 3er-Reihen. Gegenmittel: warme oder tief-dunkle Neutrals, Karten nur wo semantisch noetig, Hierarchie ueber Flaechen-Leiter statt ueberall gleiche Cards.
2. **Lila/Violett-Gradients:** der Hero-Gradient von Blau nach Violett, Gradient-Text auf Headlines, Glow-Blobs im Hintergrund. Gegenmittel: ein Akzent, flaechig, kein Verlauf als Ersatz fuer eine Idee.
3. **Emoji als Icons:** Raketen, Feuer und Pokale als UI-Elemente. Gegenmittel: ein konsistentes Icon-Set oder gar keine Icons, Zahlen und Typo tragen die Hierarchie.
4. **Gleichfoermige Cards:** jede Metrik in derselben Karte mit demselben Padding, demselben Schatten und einem dekorativen Sparkline. Gegenmittel: Dichte-Kontrast wie bei Sofascore (Tabellen duerfen Tabellen sein), unterschiedliche Gewichtung nach Wichtigkeit.
5. **Weitere Marker:** Schatten auf allem, `rounded-2xl` ueberall, Badge-Pill-Inflation, Glassmorphism ohne Grund, Platzhalter-Superlative im Copy ("Powerful insights at your fingertips").

Kurzformel fuer SquadVector: Linears Zurueckhaltung (ein Akzent, Surface-Leiter, Hairlines statt Schatten), Peecs Datenfokus (monochromes Chrome, Farbe nur fuer Daten, Mono-Ziffern) und Sofascores semantische Farbskala plus Dichte fuer die Fussball-Domaene.
