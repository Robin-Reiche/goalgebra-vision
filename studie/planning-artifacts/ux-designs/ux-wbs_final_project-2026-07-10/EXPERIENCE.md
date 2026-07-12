---
name: SquadVector
status: final
updated: 2026-07-10
sources:
  - studie/planning-artifacts/briefs/brief-wbs_final_project-2026-07-10/brief.md
  - studie/planning-artifacts/briefs/brief-wbs_final_project-2026-07-10/addendum.md
  - studie/planning-artifacts/prds/prd-wbs_final_project-2026-07-10/prd.md
  - studie/planning-artifacts/prds/prd-wbs_final_project-2026-07-10/addendum.md
---

# SquadVector · Experience Spine

> Verhaltens-Vertrag der SquadVector-UX. Die visuelle Identität (Token, Themes, Kontraste, Komponenten-Optik) lebt in `DESIGN.md` und wird hier nur per `{path.to.token}` referenziert, nie dupliziert. Bei Widerspruch gewinnen die Spines (dieses Dokument und `DESIGN.md`) gegen jeden Mock oder Wireframe.

## Foundation

Webanwendung, Desktop-first, läuft in v1 rein lokal (WSL2) ohne Cloud, ohne Accounts und ohne Login. Die App startet und funktioniert vollständig offline aus dem versionierten Snapshot, nur der nutzergesteuerte Refresh braucht Internet. Stack: Next.js mit TypeScript, Tailwind CSS und shadcn/ui, alle Daten kommen über die FastAPI-Backend-API. Charts sind web-nativ und interaktiv (Radar über Recharts oder visx, Heatmaps über Canvas oder D3, das Oder ist eine offene Architektur-Entscheidung: über die Bibliothek entscheidet die Architektur), niemals statische Bilder.

`DESIGN.md` ist die visuelle Referenz: ein Komponenten-Set, zwei Themes über Token (Dark als Default, Light vollwertig, Umschalter siehe Information Architecture). shadcn/ui liefert Verhalten und ARIA-Grundlagen, die visuelle Schicht kommt ausschließlich aus den Design-Token.

Die UI-Sprache ist Deutsch. Das Produkt bedient zwei Publikumsseiten mit derselben Oberfläche: die Scouting-Story (Jonas, Mehmet, Ben) und das Showcase für Gutachter (Sandra), die in wenigen Minuten Substanz finden müssen. Deshalb ist das Datenfundament (Reports, Datenstand, Mapping-Qualität) sichtbarer Teil der Navigation, nicht versteckte Admin-Ecke.

## Information Architecture

Sieben Top-Level-Bereiche, match-first wie bei Sofascore, in einer persistenten linken Sidebar mit Rail-Modus ({components.sidebar}, Rail nur Icons mit Tooltips). Unten in der Sidebar: der Datenstand-Chip (Mono-Chip, z. B. „Snapshot 10.07.2026 · 06:12", verlinkt in den Daten-Bereich) und der Theme-Toggle. Die Topbar trägt die globale Suche über Spieler, Vereine und Spiele (Strg K).

| Surface | Erreicht über | Zweck |
|---|---|---|
| 1 · Spielübersicht | App-Start, Sidebar „Spiele" | Tagesliste aller Spiele, gruppiert nach Wettbewerb, Top-Ligen zuerst. Der erste Screen der App |
| 2 · Spieldetail (PRD-Glossar: Spieldetailseite) | Spielzeile, Match-Log im Profil, Zeile der Vorhersage-Tabelle | Vollwertige Detailseite je Spiel in Tabs (Details, Statistiken, Aufstellungen, Vorhersage) |
| 3 · Vorhersagen | Sidebar | Forebet-artige Vorhersage-Tabelle plus Modell-Report. [ASSUMPTION] Der Modell-Report ist zweiter Reiter innerhalb des Bereichs („Tabelle" / „Modell-Report"), kein eigener Sidebar-Punkt. PRD verortet beide im Bereich, die Aufteilung ist nirgends entschieden |
| 4 · Spieler-Suche | Sidebar „Spieler", globale Suche | Namenssuche plus Filter, sortierbare Ergebnisliste |
| 5 · Spieler-Profil | Suche und jeder Spieler-Link der App (Timeline, Aufstellungen, Spieler-Scores, Similar-Karten, Kandidatenlisten) | Scouting-Kernansicht: durchscrollbare Sektionen mit Sticky-Anker-Subnav |
| 6 · Vergleich | Sidebar, Vergleichs-Tray, direkt aus Profilen | 2 bis 3 Spieler: Radar-Overlay, Statistik-Gegenüberstellung, Heatmaps nebeneinander, Soft-Facts-Zeile |
| 7 · Vereins-Fit | Sidebar | Vereinsprofile (anlegen, editieren, löschen) und manuell kuratierte Kandidatenliste je Vereinsprofil |
| 8 · Video-Analyse: Liste und Upload | Sidebar | Liste bisheriger Analysen plus Upload mit dokumentierten Aufnahme-Anforderungen |
| 9 · Video-Analyse: Ergebnis | Analyse-Liste, nach Pipeline-Abschluss | CV-Ergebnisansicht: Metriken, 2D-Feld-Replay, Heatmaps, Konfidenz, Team-Korrektur |
| 10 · Daten | Sidebar, Datenstand-Chip | Datenstand je Quelle, Coverage-, Mapping- und Qualitäts-Reports, Prüf-Queue, Refresh-Auslöser |

**Querverlinkungs-Kette (der Substanz-Pfad):** Alle Entitäten sind kreuzverlinkt. Die tragende Kette, die auch UJ-1 in Minuten abläuft: Spielübersicht → Spieldetail → Spieler-Profil → Similar-Player → Vergleich, parallel dazu Profil → Vereins-Fit und Vorhersage-Badge → Vorhersage-Tab → Modell-Report. Rückwärts führt jedes Match-Log ins Spieldetail und der Datenstand-Chip von überall in den Daten-Bereich. Kein Bereich ist Sackgasse.

→ IA-Referenz: [wireframes/ia-2026-07-10.excalidraw](wireframes/ia-2026-07-10.excalidraw) — IA-Karte mit den 10 Surfaces, der Querverlinkungs-Kette und den UJ-Einstiegen. Kompositions-Referenzen: [mockups/direction-fusion.html](mockups/direction-fusion.html) — bestätigte visuelle Identität als Fusion-Mock in beiden Themes — und [mockups/nav-sidebar.html](mockups/nav-sidebar.html) — App-Shell mit expandierter Sidebar samt Datenstand-Chip und Theme-Toggle sowie dem Rail-Zustand mit Tooltips.

Key-Screen-Mocks je Surface, je mit tragendem Alternate-State:

- Surface 2 · [mockups/key-spieldetail.html](mockups/key-spieldetail.html): Spieldetail in drei Zuständen: beendetes Spiel im Details-Tab (Event-Timeline, Momentum, beste Spieler, H2H/Form), Aufstellungen als Spielfeld-Grafik mit Prognose-Abgleich und Bank, dazu das kommende Spiel im Vorhersage-Tab mit ▸-Tipp, Begründung und Wettberatungs-Fußzeile.
- Surface 3 · [mockups/key-vorhersagen.html](mockups/key-vorhersagen.html): Vorhersagen-Bereich mit Forebet-artiger Tabelle der kommenden Spiele (1X2-Badges mit ▸-Tipp, Konfidenz, Kein-Vorhersage-Zustand); Alternate: Rückblick des Spieltags mit Treffer-Codierung, neutralen Fehltipps und Kalibrierungs-Hinweis.
- Surface 6 · [mockups/key-vergleich.html](mockups/key-vergleich.html): Vergleich zweier Spieler mit Identitäts-Karten, Radar-Overlay in Serienfarben, Statistik-Gegenüberstellung, Heatmaps nebeneinander, Soft-Facts-Zeile und angedocktem Tray; Alternate: Warn-Dialog des positionsübergreifenden Vergleichs über dem Erst-Lauf-Leerzustand.
- Surface 7 · [mockups/key-vereins-fit.html](mockups/key-vereins-fit.html): Vereins-Fit-Bereich: Vereinsprofil-Formular mit gekennzeichnetem Auto-Vorschlag neben der Fit-Bewertung (Gesamt-Fit 76/100 mit Teilscores und Klartext-Faktoren, Transfererfolgs-Prognose als Experimentell-Band mit Baseline) und persistenter, manuell kuratierter Kandidatenliste inklusive Degradierungs-Edge-Case; Alternate: leeres Erst-Lauf-Formular vor dem ersten Profil mit Leerzuständen für Bewertung und Kandidatenliste.
- Surfaces 8/9 · [mockups/key-video-analyse.html](mockups/key-video-analyse.html): Analyse-Liste mit ehrlichen Status (fertig, laufend, fehlgeschlagen mit Klartext-Grund, abgebrochen) plus Upload mit Aufnahme-Anforderungen; Alternates: laufende Pipeline mit Phasen-Fortschritt und Abbruch sowie die Ergebnisansicht mit Kennzahlen, 2D-Feld-Replay und Team-Korrektur.
- Surface 10 · [mockups/key-daten.html](mockups/key-daten.html): Daten-Bereich mit Datenstand je Quelle, Coverage-Matrix (Big-5 voll, deutsche Ligen mit erklärten Lücken), bedienbarer Mapping-Prüf-Queue mit Quellenwerten nebeneinander, Refresh-Protokoll und Report-Einstiegskarten; als Alternate der laufende Refresh, in dem Open-Meteo fehlschlägt ohne den Lauf abzubrechen.

## Voice and Tone

Microcopy, deutsch, nüchtern-präzise Scout-Sprache: kurze vollständige Sätze, Fachbegriffe, die ein Scout kennt, keine Ausrufezeichen, keine Emojis, kein Marketing. Lücken werden erklärt, statt leer zu brechen. Markenstimme und Ästhetik leben in `DESIGN.md`.

| Do | Don't |
|---|---|
| „Für diese Liga nicht verfügbar" plus „Verfügbar: Basisdaten · SV-Rating · Marktwert · Transfers" | Leeres Panel, Fehlermeldung oder Nullwerte für normale Datenlücken |
| „keine Vorhersage · Datenlage" | „Fehler beim Laden der Vorhersage" |
| „Analyse-Demonstration, keine Wettberatung" als Fußzeile an jeder Empfehlung | Wett-Jargon („sicherer Tipp", „Value Bet"), Dringlichkeits-Sprache |
| „zu kurz für Rating" (Kurzeinsatz), „Stichprobe zu klein" (Saison unter Minuten-Schwelle) | „N/A", leere Zelle oder ein Rating aus zu wenig Minuten |
| „unbekannt" für fehlende Einzelwerte, Ablöse dreiwertig: Betrag, „ablösefrei", „unbekannt" | Fehlendes still weglassen oder mit 0 füllen |
| Rollen-Namen, die ein Scout wiedererkennt: „tiefer Spielmacher", „Abräumer", je mit Kurzbeschreibung der prägenden Merkmale | „Cluster 3", ML-interne Bezeichner, englische Rollen-Labels |
| „Experimentell" als Tag plus Unsicherheitsintervall, „Heuristik" an abgeleiteten Sprints und erkannten Pass-/Schussereignissen | Experimentelles wie Validiertes präsentieren |
| „Prognose · Konfidenz 87 %" an voraussichtlichen Aufstellungen | Prognosen optisch wie Fakten zeigen |

## Component Patterns

Verhaltensseitig. Visuelle Specs leben in `DESIGN.md.Components`.

| Komponente | Einsatz | Verhaltensregeln |
|---|---|---|
| Wochentabs + Kalender-Popover | Spielübersicht | Datums-Navigation wie Sofascore: Tages-Chips der laufenden Woche, vor/zurück, Kalender-Popover für Sprünge. Default ist heute. Daneben Status-Filter-Chips: alle, live, beendet, anstehend |
| Spielzeile | Spielübersicht, Vorhersage-Tabelle | Ganze Zeile klickbar → Spieldetail. Zeigt Anstoßzeit bzw. Spielminute/Status, beide Teams, Ergebnis, falls begonnen. 1X2-Badge ({components.badge-1x2}) nur bei vorhandener Vorhersage. Der Modell-Tipp trägt den ▸-Marker als zweiten Kanal neben dem Tint (Optik: `DESIGN.md`), Screenreader lesen den Tipp als aria-label „Modell-Tipp: X" |
| Spieldetail-Tabs | Spieldetail | Tabs: Details, Statistiken, Aufstellungen, Vorhersage. Inhalte statusabhängig: vor Anpfiff zeigt Vorhersage das Panel samt Begründung und Aufstellungen die Prognose mit Güte, nach Abpfiff wird Vorhersage zum Rückblick (Vorhersage vs. Ergebnis mit Treffer-Kennzeichnung) und Aufstellungen zeigt real plus Abgleich. Der Spielkopf über den Tabs trägt Wettbewerb, Spieltag, Datum, Stadion, Ergebnis bzw. Anstoßzeit sowie Wetter zum Anpfiff und den Datenstand als Chips, das Wetter-Feld wird ohne geocodiertes Stadion ausgeblendet (FR-5). [ASSUMPTION] H2H und Form wohnen im Details-Tab unter Timeline, Momentum und besten Spielern, die Tab-Namen sind entschieden, die H2H-Verortung nicht |
| Sticky-Anker-Subnav | Spieler-Profil | Profil ist eine durchscrollbare Seite, das Subnav bleibt sticky unter dem Profilkopf, Scrollspy markiert die aktive Sektion, Anker-Klick scrollt zur Sektion. [ASSUMPTION] Sektionsreihenfolge: Leistungsdaten, SV-Rating-Verlauf, Heatmap & Shotmap, Radar, Rolle & Ähnliche Spieler, Marktwert & Transfers, Vereins-Fit, Forecast, News. Nirgends entschieden, folgt der Scouting-Logik von Leistung zu Kontext |
| Vergleichs-Tray | global (Profil, Similar-Liste, Suche) | Persistenter Tray mit 2 bis 3 Slots, befüllt über „Zum Vergleich"-Buttons. Voller Tray ersetzt den ältesten Slot nicht still, sondern verlangt eine Auswahl. Vergleich über Positionsgruppen hinweg startet nie stillschweigend, sondern nur nach expliziter Bestätigung mit Warnhinweis. Jede Tray-Änderung wird per aria-live angesagt („Spieler hinzugefügt, 2 von 3"). [ASSUMPTION] Platzierung: andockende Leiste am unteren Rand des Inhaltsbereichs, kollabiert bei Nichtgebrauch zu einem kompakten Zähler-Indikator (Optik: `DESIGN.md`, {components.compare-tray}). Platzierung nirgends entschieden, plausibler Default. [ASSUMPTION] Der Tray übersteht Navigation und Reload (lokal gespeichert) und hat einen Leeren-Button, Persistenzumfang ist nirgends entschieden |
| Similar-Player-Karten | Profil-Seitenspalte, Similar-Liste | Je Karte: Ähnlichkeits-Score, mindestens 3 tragende Merkmale, „Zum Vergleich"-Button. Klick auf die Karte öffnet das Profil. Filter: Liga, Alter, Marktwert-Spanne, Vertragsende. Kein Treffer stammt aus einer fremden Positionsgruppe |
| Aufstellungs-Grafik | Spieldetail | Formation beider Teams auf Spielfeld-Grafik ({colors.pitch}) mit Bank und Wechseln. Prognosen sind klar gekennzeichnet und nennen die historische Trefferquote je Team. Spieler-Marker verlinken ins Profil und tragen das Match-Rating als Chip ({components.rating-chip}), Marker-Form und Team-Encoding in `DESIGN.md` (Spielfeld-Marker) |
| Prüf-Queue | Daten | Unsichere ID-Mappings als bedienbare Fälle: bestätigen, ablehnen, manuell zuordnen. Jede Aktion wirkt sofort und ist im Mapping-Report nachvollziehbar. [ASSUMPTION] Je Fall stehen die Quellenwerte (Name, Geburtsdatum, Verein je Quelle) nebeneinander, Abweichungen tragen neben der Markierung das Wortlabel „weicht ab", nicht abgedeckte Quellen ein gestricheltes Tag („Liga nicht abgedeckt"). Default aus dem Key-Screen-Mock, nirgends entschieden |
| Refresh je Quelle | Daten | Nutzergesteuerter Auslöser im Daten-Bereich. Lauf zeigt Fortschritt je Quelle, protokolliert Erfolg/Fehlschlag je Quelle und aktualisiert den Datenstand-Chip. Ausfall einer Quelle bricht den Lauf nicht ab, sondern degradiert nur die betroffenen Panels. [ASSUMPTION] Eine fehlgeschlagene Quelle lässt sich einzeln neu anstoßen („Quelle erneut versuchen"), ohne den Gesamtlauf zu wiederholen. Default aus dem Key-Screen-Mock, nirgends entschieden |
| Vereinsprofil-Formular | Vereins-Fit | Mehrere Profile, anleg-, editier- und löschbar, lokal persistiert über App-Neustarts. Auto-Vorschlag aus Teamdaten ist als Vorschlag gekennzeichnet und editierbar, existiert nur bei ausreichender Teamdaten-Abdeckung, sonst rein manuelle Pflege. [ASSUMPTION] Jede Spielstil-Dimension zeigt ihren Zustand einzeln (Vorschlag bzw. manuell angepasst), „Auf Vorschlag zurücksetzen" stellt die Teamdaten-Werte wieder her, Speichern wird erst mit Vereinsname und Liga aktiv. Defaults aus dem Key-Screen-Mock, nirgends entschieden |
| Kandidatenliste | Vereins-Fit | Manuell kuratierte, lokal gespeicherte Kandidatenliste je Vereinsprofil (FR-35): kein systemgeneriertes Ranking, keine Score-Sortierung, keine Verfügbarkeits-Heuristik, Default-Reihenfolge ist der Aufnahme-Zeitpunkt. Aufnahme über „In die Kandidatenliste aufnehmen" in der Vereins-Fit-Sektion des Profils. Optionale Filter nach Profil-Eingaben (Positionsbedarf, Budget), Default ist die volle Liste, ein fehlendes Feld fällt nie stumm aus der Treffermenge. Der Fit-Score je Kandidat (FR-33) darf angezeigt werden, sofern das Profil die Angaben hat, Kandidaten ohne ausreichende Datenbasis erscheinen degradiert statt mit scheinpräzisem Gesamtwert (UJ-3-Edge-Case). [ASSUMPTION] Zeilen-Klick wählt den Kandidaten für die Fit-Bewertung. Default aus dem Key-Screen-Mock, nirgends entschieden |
| Coverage-Matrix | Daten | Ligen × Statistik-Tiefe, dreistufig gekennzeichnet: „voll" (alle Felder), „teilweise" (reduzierter Feldumfang, im Profil gekennzeichnet), „fehlt" (für diese Liga nicht verfügbar, im Profil als Gapbox erklärt). Dünn abgedeckte Ligen tragen das Tag „Datentiefe: Basis". [ASSUMPTION] Dreistufigkeit aus dem Key-Screen-Mock, nirgends entschieden |
| Video-Upload | Video-Analyse | Aufnahme-Anforderungen (erhöhte, feste Kamera an der Mittellinie, Weitwinkel, Vollfeld) stehen direkt am Upload. Format-, Größen- und Längen-Verstöße blockieren mit verständlicher Meldung. Erkennbar ungeeigneter Winkel erzeugt eine Warnung mit Fortfahren-Option, nie einen stillen Fehllauf |
| 2D-Feld-Replay | Video-Ergebnis | Startet nie automatisch. Transportsteuerung: Play/Pause und Scrubbing über die Spielzeit, tastaturbedienbar (Leertaste Play/Pause, Pfeiltasten Scrub). Marker-Encoding und Optik in `DESIGN.md` (Spielfeld-Marker). [ASSUMPTION] Geschwindigkeitsstufen 1x/2x/4x, nirgends entschieden |
| News-Panel | Spieler-Profil | Nur Headline/Teaser mit Quelle, Zeitstempel und Link zur Originalquelle. Ereignis-Tags (Verletzung, Sperre, Skandal, Wechselgerücht, Sonstiges) mit sichtbarer Konfidenz. Sichtbar getrennt vom SV-Rating, nie rating-tragend |

## State Patterns

| Zustand | Surface | Behandlung |
|---|---|---|
| Cold-Load | überall | Skeletons in der Geometrie der Ziel-Panels (Optik: `DESIGN.md`), nie ganzseitige Spinner, kein Layout-Sprung beim Eintreffen der Daten |
| Datum ohne Spiele | Spielübersicht | Erklärender Leerzustand, kein Fehler. [ASSUMPTION] Wortlaut: „Keine Spiele an diesem Datum in den abgedeckten Wettbewerben." |
| Erst-Lauf leer | Vereins-Fit, Video-Analyse, Vergleich, Prüf-Queue | Erklärender Leerzustand mit primärer Aktion (Vereinsprofil anlegen, Video hochladen, Spieler in den Tray legen), die abgearbeitete Prüf-Queue meldet „keine offenen Fälle". Muster analog „Datum ohne Spiele" |
| Fehlender Einzelwert | Profilkopf, Tabellen | „unbekannt" als Wert, das Profil bricht nicht. Fehlende Statistik-Kategorien werden weggelassen statt mit 0 gefüllt |
| Fehlendes Panel (Datenlage) | Profil, Spieldetail | Gapbox ({components.panel}): erklärt die Lücke („Für diese Liga nicht verfügbar") und nennt, was verfügbar ist. Unterhalb der Big-5 ist das der Normalfall |
| Quell-Ausfall | überall | Panel-Degradation statt Seitenausfall: nur die betroffenen Panels degradieren mit erklärender Kennzeichnung, Seite und Lauf bleiben intakt |
| Live | Spielübersicht, Spieldetail | Live-Status ergibt sich aus dem letzten Refresh ({colors.live} mit Spielminute als zweitem Kanal). Ohne aktuellen Refresh erscheinen Spiele des Tages gemäß Datenstand als anstehend oder beendet, der Datenstand ist sichtbar. Kein Auto-Polling |
| Treffer / kein Treffer | Vorhersage-Tabelle, Vorhersage-Rückblick | Eingetretene Vorhersage: hit-Tint plus Wortlabel „Treffer" ({colors.hit-text}). [ASSUMPTION] Nicht eingetretene Vorhersagen bleiben neutral ohne eigenes Fehlfarben-Tint, das Ergebnis daneben genügt als Beleg. Nirgends entschieden, folgt dem ruhigen Register |
| Keine Vorhersage | Spielübersicht, Vorhersage-Tabelle | Kein Badge und kein Fehler, in der Tabelle die Kennzeichnung „keine Vorhersage · Datenlage" |
| Leere Suche | Spieler-Suche, globale Suche | [ASSUMPTION] „Kein Spieler gefunden. Suche diakritik-tolerant, Filter prüfen." plus Button zum Zurücksetzen der Filter. Wortlaut nirgends entschieden |
| Kurzeinsatz | Spieler-Scores, Match-Log | Label „zu kurz für Rating" in {colors.text-muted} statt Chip |
| Saison unter Minuten-Schwelle | Profil, Suche | Saison-Rating als „Stichprobe zu klein" gekennzeichnet, Rolle entfällt, nur die Positionsgruppe bleibt |
| Experimentell | Forecast-Panel, Transfererfolgs-Prognose, Video-Analyse | Tag „Experimentell" ({colors.exp-text}) plus Unsicherheitsintervall plus Baseline-Vergleich, immer alle drei zusammen. Das CV-Modul trägt das Tag am Modul-Kopf beider Video-Surfaces, dort tragen Konfidenz-Angaben und Heuristik-Kennzeichnung die Unsicherheit |
| CV-Pipeline läuft | Video-Analyse | Asynchron mit sichtbarer Phase und Fortschritt: Objekterkennung, Team-Zuordnung, Spieler-Tracking, Ball-Tracking, Feldkalibrierung, Kamerabewegungs-Kompensation. Abbruch jederzeit möglich |
| CV-Abbruch | Video-Analyse | [ASSUMPTION] Abgebrochene Läufe bleiben mit Status „abgebrochen" in der Analyse-Liste und lassen sich neu starten, Teilergebnisse werden verworfen. Nirgends entschieden |
| CV-Fehlschlag | Video-Analyse | Technischer Fehllauf (Kalibrierung scheitert, keine Spieler erkannt, Video unlesbar) endet mit Status „fehlgeschlagen" plus fehlgeschlagener Phase und Klartext-Grund in der Analyse-Liste, neu startbar. Nie ein stiller Fehllauf (FR-40) |
| CV-Ergebnis | Video-Ergebnis | Persistiert, nach App-Neustart wieder aufrufbar. Trägt Konfidenz-Angaben (Track-Abdeckung, Kalibrierungsgüte), Event-Metriken als „Heuristik" gekennzeichnet |
| CV-Team-Korrektur | Video-Ergebnis | Manuelle Team-Zuordnungs-Korrektur je Spieler, betroffene Statistiken (Ballbesitz, Team-Aggregate) rechnen sichtbar neu |

## Interaction Primitives

- **Hover-Details auf allen Charts:** Tooltip mit exakten Werten (Marktwert-Punkt mit Stichtag, Radar-Achse mit Perzentil, Shotmap-Schuss mit xG und Ergebnis, Momentum-Punkt mit Minute). Dieselbe Information ist per Tastatur-Fokus erreichbar, nie hover-only.
- **Filter:** als Chips ({components.filter-chip}), sofort wirksam, kombinierbar, aktiver Zustand sichtbar. Perioden-Filter an Match-Statistiken, Pool-Auswahl (Liga plus Saison) am Radar, Saison/Wettbewerb-Auswahl an Leistungsdaten und Heatmap.
- **Sortierung:** Klick auf Spaltenkopf sortiert, zweiter Klick dreht die Richtung, aktive Spalte und Richtung sind sichtbar. [ASSUMPTION] Default-Sortierung der Suchergebnisse: SV-Saisonrating absteigend. Nirgends entschieden.
- **Tastatur:** Strg K öffnet die globale Suche (belegt in der bestätigten Navigation). [ASSUMPTION] Darüber hinaus: Esc schließt Popover, Dialoge und den Kalender, Pfeiltasten wechseln Tabs und Wochentabs, Enter öffnet die fokussierte Zeile. Plausible shadcn-Konventionen, nirgends entschieden.
- **Banned:** Sekunden-Live-Ticker und Auto-Polling (Aktualität nur per Refresh), Drag-and-drop als einziger Weg in den Vergleichs-Tray, bedeutungstragende Information nur bei Hover, blinkende oder pulsierende Flächen (einzige Bewegung im Live-Kontext ist der Live-Punkt), Wett-Portal-Dringlichkeit.

## Accessibility Floor

Verhaltensseitig. Kontrastwerte und Farbfestlegungen leben in `DESIGN.md` (WCAG AA in der Fusion verifiziert eingebaut).

- **Farbcodierung ist nie alleiniger Träger:** Rating-Chips führen immer die Ziffer, Treffer das Wort „Treffer", der Modell-Tipp den ▸-Marker, die Heatmap eine Verlaufs-Legende plus Konturlinie der hot-Zone, der Live-Status die Spielminute. Zweikanal-Regel aus `DESIGN.md` gilt auf jeder Surface, auch für Form-, Shotmap-, Momentum- und Replay-Encodings (siehe `DESIGN.md.Components`).
- **Bypass Blocks und Landmarks:** „Zum Inhalt springen"-Link als erstes fokussierbares Element jeder Surface, Landmark-Struktur mit nav (Sidebar), main (Inhalt) und komplementärer Seitenspalte.
- **Sprache und Namen:** das Dokument trägt `lang="de"`, alle Icon-only-Controls (Rail, Theme-Toggle, Entfernen-X) tragen deutsche aria-labels, Tooltips ersetzen keinen accessible name, der Theme-Toggle sagt seinen Zustand an.
- **Seitentitel und Routenwechsel:** jeder SPA-Routenwechsel setzt den Dokumenttitel und setzt den Fokus auf die H1 oder löst ein Route-Announcement aus. [ASSUMPTION] Titel-Schema „{Entität} · {Bereich} · SquadVector" (z. B. „Timo Weidmann · Spieler · SquadVector"), nirgends entschieden.
- **Vollständige Tastatur-Bedienbarkeit:** jede Aktion (Tray befüllen, Tabs, Filter, Prüf-Queue-Entscheidungen, Upload, Abbruch, Replay-Transport) ist ohne Maus erreichbar. Rail-Tooltips erscheinen auch bei Tastatur-Fokus, nicht nur bei Hover.
- **Fokus-Reihenfolge folgt der Lesereihenfolge** auf jeder Surface. Das Sticky-Subnav erzeugt keine Fokus-Falle, Esc schließt immer die oberste Ebene, der Fokus kehrt zum Auslöser zurück. Fokus-Ring per {colors.accent} (siehe `DESIGN.md`). Anker-Sektionen tragen `scroll-margin-top` in Höhe des Sticky-Stapels, damit Sprungziele und Tastatur-Fokus nie unter Topbar oder Subnav landen.
- **Tabellen-Sortierung:** sortierbare Spaltenköpfe sind Buttons mit `aria-sort`, der Sortier-Wechsel wird über aria-live oder den Fokus-Kontext angesagt (kein shadcn-Erbe, TanStack-Table-Eigenbau).
- **Screenreader-Labels für Charts (verbindlich):** jedes Chart trägt ein aria-label mit der Kernaussage (z. B. „Marktwertverlauf, aktuell 400.000 Euro, Höchststand 1,2 Millionen 2023") und bietet die zugrunde liegenden Werte als zugängliche Datentabelle an.
- **aria-live-Katalog:** Pipeline-Phasen und -Fehlschlag, Refresh-Fortschritt, „Saved"-Momente der Prüf-Queue, Vergleichs-Tray-Änderungen („Spieler hinzugefügt, 2 von 3"), Ergebniszahl nach Filter-Änderung, Sortier-Wechsel.
- **Motion und Autoplay:** `prefers-reduced-motion` wird respektiert (Regeln in `DESIGN.md.Components`), nichts bewegt sich länger als 5 Sekunden ohne Pause-Möglichkeit, das 2D-Feld-Replay startet nie automatisch und trägt eine Transportsteuerung (siehe Component Patterns).
- **Touch-Ziele:** unter 1024px halten Chips und Badges (Filter-Chips, Tages-Chips, 1X2-Badges) eine Hit-Area von mindestens 24px über Padding oder Pseudo-Element, die Optik bleibt unverändert.
- **Zoom 200 %:** der Sticky-Stapel (Topbar, Subnav, Tray) gibt bei kleinem effektiven Viewport Höhe frei (Subnav löst sich, Tray kollabiert), Mikro-Typografie ({typography.label-micro}) ist nie einziger Träger einer Information.
- **shadcn-Primitives (Dialog, Popover, Tabs, Command) erben ihre ARIA-Verhalten,** die visuelle Schicht darf diese Semantik nicht brechen.

## Datenehrlichkeit und Unsicherheit

Produktspezifische Sektion: SquadVector verkauft ehrliche Analyse, die UX muss Unsicherheit tragen, statt sie zu verstecken. Regeln, die auf jeder Surface gelten:

1. **Kein ML-Punktwert ohne Unsicherheit.** Transfererfolgs-Prognose und Forecast sind Spannen bzw. Verteilungen mit Band, nie einzelne Zahlen. Jede Empfehlung trägt eine Konfidenz-Einordnung.
2. **Konfidenz steht dort, wo die Aussage steht:** an der Rollen-Zuordnung, an jedem News-Tag, an der Aufstellungs-Prognose (historische Trefferquote je Team), an CV-Ergebnissen (Track-Abdeckung, Kalibrierungsgüte).
3. **Erklärbarkeit ist einen Klick entfernt:** Vorhersage-Begründung mit mindestens 3 Faktoren samt Richtung, Rating-Beitragsfaktoren (Top-3 mit Richtung und Größenordnung), Fit-Erklärung mit Passungs- und Risiko-Faktoren in Klartext, Similar-Treffer mit tragenden Merkmalen.
4. **Baselines und Validierung sind Produkt, nicht Anhang:** der Modell-Report mit Trefferquote, Brier Score, Log Loss, Baselines-Vergleich, Quoten-Benchmark und Kalibrierungsdiagramm ist aus dem Vorhersagen-Bereich erreichbar, der Rating-Validierungs-Report aus dem Daten-Bereich.
5. **Trennung sichtbar machen:** News-Tags fließen nachweislich nicht in Ratings und Scores ein, das News-Panel sagt das explizit. Einzige Ausnahme ist die Aufstellungs-Prognose, die Verletzungs- und Sperren-Tags als Quelle ausweist.
6. **Minuten-Schwellen werden erklärt, nicht nur behauptet:** [ASSUMPTION] Tooltip an „zu kurz für Rating" und „Stichprobe zu klein" nennt die Schwelle („Match-Rating ab 20 Einsatzminuten", „Saison-Rating und Rolle ab 450 Saisonminuten"). Die Schwellen sind PRD-Annahmen, der Tooltip-Wortlaut ist nirgends entschieden.
7. **Der Datenstand ist immer greifbar:** global über den Datenstand-Chip in der Sidebar, je Screen bei Bedarf als Datenbasis-Angabe an Panels und Charts (jeder Chart trägt Legende und Datenbasis, siehe `DESIGN.md`).
8. **Lücken erklären statt füllen:** nie 0 als Ersatz für fehlend, nie ein stilles Weglassen ohne Kennzeichnung, Gapbox als Standardmuster.

## Inspiration & Anti-patterns

- **Übernommen von Sofascore:** die Match-first-IA, Wochentabs als Datums-Navigation, Liga-Gruppierung mit Headern, statusabhängige Spieldetail-Tabs, die semantische Rating-Farbskala (Chips aber getönt statt vollflächig, siehe `DESIGN.md`).
- **Übernommen von Forebet:** die dichte, scanbare Vorhersage-Tabelle mit Treffer-Kennzeichnung nach Abpfiff und die Begründungs-Ansicht je Spiel.
- **Übernommen von der Partnerfirma:** der Scouting-Layer über der Match-Ansicht (PRD §5.2): Spieler-Scores und Profil-Links direkt im Spielkontext als Brücke vom Spiel ins Scouting, sichtbar im Substanz-Pfad Spieldetail → Spieler-Profil.
- **Übernommen von Linear:** ruhiges Chrome, Sidebar mit Rail-Modus, Tastatur-Suche als zentraler Einstieg.
- **Übernommen von peec.ai:** Farbe fast nur in den Daten, Mono-Zahlen, Charts als Held.
- **Abgelehnt: Favoriten-Stern und Watchlists.** Sofascore hat sie, SquadVector v1 bewusst nicht (Watchlists sind explizit v2). Kein reduziertes Favorisieren durch die Hintertür.
- **Abgelehnt: Wett-Portal-Muster.** Keine blinkenden Quoten, keine Alarm-Farben als Aufmerksamkeitstrick, keine Einsatz-Empfehlungen. Wahrscheinlichkeiten stehen ruhig da, mit sichtbarem Hinweis „Analyse-Demonstration, keine Wettberatung".
- **Abgelehnt: Notebook- und Streamlit-Ästhetik.** Keine statischen Matplotlib-Grafiken, jedes Chart ist interaktiv und folgt den Token.
- **Abgelehnt: Live-Ticker-Illusion.** Kein Auto-Refresh, der Aktualität vortäuscht. Der Datenstand ist ehrlich sichtbar, Aktualisierung ist eine bewusste Nutzer-Handlung im Daten-Bereich.
- **Abgelehnt: Export-Funktionen.** Kein PDF, kein CSV, keine Druckansicht in v1. Ergebnisse leben in der App.

## Responsive & Platform

Desktop-first: Zielplattform ist der Desktop-Browser (Scout am Arbeitsplatz, Gutachterin am Laptop), responsive als Qualitätsanspruch, nicht als eigenes Produkt. Arbeitsbreite bis etwa 1280px, Detail-Ansichten mit Hauptspalte plus rechter Seitenspalte (siehe `DESIGN.md.Layout & Spacing`).

| Viewport | Verhalten |
|---|---|
| ≥ ~1280px | Volle Sidebar ({components.sidebar.width}), Hauptspalte plus Seitenspalte, Panel-Duos zweispaltig |
| ~1024 bis 1279px | Sidebar klappt in den Rail-Modus ({components.sidebar.rail-width}), Seitenspalte bleibt (Breakpoint ist eine `DESIGN.md`-Annahme) |
| < ~1024px | Einspaltig: Seitenspalte und Panel-Duos stapeln, Tabellen und Spielfeld-Grafiken scrollen horizontal im eigenen Container, nie die Seite |

[ASSUMPTION] Mobil zumutbar bleiben die Lese-Flows: Spielübersicht, Spieldetail, Profil lesen, Vorhersage-Tabelle scannen. Vergleich stapelt die Spieler untereinander statt nebeneinander. Video-Upload, CV-Team-Korrektur und Prüf-Queue sind Desktop-Arbeit und müssen mobil nur nicht brechen, nicht glänzen. Nirgends entschieden, folgt aus „responsive als Qualitätsanspruch, nicht als eigenes Produkt".

## Key Flows

Die fünf User Journeys aus der PRD (§2.3), Namen und Beats wortgetreu übernommen.

### UJ-1 · Sandra bewertet das Showcase

Sandra, Head of Data bei einem Sportdaten-Unternehmen, bekommt den Repo-Link aus einer Bewerbung.

1. Sie liest das README, startet die App lokal aus dem Beispiel-Snapshot oder sieht das Demo-Video.
2. Sie landet auf der Spielübersicht des Tages: gefüllte Liga-Gruppen, Datenstand-Chip in der Sidebar zeigt den Snapshot-Stichtag.
3. Sie klickt in ein Spiel und sieht Timeline, Momentum und Spieler-Scores im Details-Tab.
4. Über einen Spieler-Score springt sie ins Spieler-Profil.
5. Von dort öffnet sie die Similar-Player-Liste mit benannten Rollen samt Konfidenz.
6. Sie öffnet den Modell-Report mit Validierungs- und Kalibrierungszahlen (Trefferquote, Brier Score, Baselines, Kalibrierungsdiagramm). Die Spearman-Korrelation des SV-Ratings gehört nicht hierher, sondern in den Rating-Validierungs-Report im Daten-Bereich (siehe „Datenehrlichkeit und Unsicherheit", Punkt 4).
7. **Klimax:** Sie erkennt, dass hier echte Modelle mit ehrlicher Evaluation laufen, nicht nur Charts. Sie lädt Robin zum Gespräch ein.

Edge Case: Sandra ist offline unterwegs. Die App läuft vollständig aus dem Snapshot, nur der Refresh ist deaktiviert, nichts bricht.

### UJ-2 · Jonas scoutet vom Spiel aus

Jonas, Scout eines Regionalligisten, öffnet SquadVector am Samstagabend.

1. Einstieg: Spielübersicht, heutiges Datum.
2. Er filtert per Status-Chip auf beendete Spiele.
3. Er öffnet ein 2.-Bundesliga-Spiel und sieht die Spieler-Scores.
4. Ein Sechser mit Topwert fällt auf ({colors.r-top-text}-Chip), Klick ins Profil.
5. Im Profil: Rating-Verlauf, Rollen-Badge „tiefer Spielmacher", Marktwert, Vertragsende. Das Sticky-Subnav hält die Orientierung.
6. Er öffnet die Similar-Player-Liste und filtert auf unter 23 und unter 500k Marktwert.
7. Er legt zwei Kandidaten per „Zum Vergleich" in den Tray und öffnet den Vergleich: Radar-Overlay, Heatmaps nebeneinander.
8. **Klimax:** eine begründete Shortlist von Alternativen in unter zehn Minuten.

Edge Case: Für einen Viertliga-Spieler fehlen Heatmap und xG. Das Profil zeigt die verfügbaren Basisdaten und kennzeichnet die Lücken per Gapbox („Für diese Liga nicht verfügbar", darunter „Verfügbar: …"), statt leer zu brechen.

### UJ-3 · Jonas prüft die Vereinspassung

1. Jonas hat im Vereins-Fit-Bereich das Vereinsprofil seines Klubs hinterlegt (Spielstil, Liga, Budgetrahmen, Positionsbedarf). Für seinen Regionalligisten gibt es keinen Auto-Vorschlag, er pflegt das Formular von Hand.
2. Er öffnet den Zielspieler aus UJ-2 über die Spieler-Suche (Sidebar „Spieler" oder Strg K) und springt per Subnav in die Vereins-Fit-Sektion des Profils (der „Fit-Tab" aus der PRD, hier als Anker-Sektion umgesetzt). *UX-Ergänzung: Die PRD lässt den Weg zum Spieler offen, der Suche-Beat deckt Surface 4 ab.*
3. Er sieht den Gesamt-Fit-Score mit Teilscores (sportlich, stilistisch, Umfeld) und der Klartext-Erklärung der stärksten Passungs- und Risiko-Faktoren.
4. Darunter die Transfererfolgs-Prognose mit Unsicherheitsband, gespeist aus historischen Wechseln.
5. **Klimax:** eine nachvollziehbare, erklärte Empfehlung statt Bauchgefühl.
6. Resolution: Er nimmt den Spieler aus dem Profil heraus in die Kandidatenliste auf. Die Kandidatenliste bleibt im Vereins-Fit-Bereich gespeichert und ist beim nächsten Öffnen wieder da, neue Einträge stehen am Ende (Default-Reihenfolge ist der Aufnahme-Zeitpunkt).

Edge Case: Ein Kandidat ohne ausreichende Datenbasis zeigt degradierte Teilscores mit Kennzeichnung statt eines scheinpräzisen Gesamtwerts.

### UJ-4 · Ben liest die Vorhersagen

Ben, datenaffiner Fan und Analyst, öffnet den Vorhersagen-Bereich am Freitag.

1. Er sieht die Forebet-artige Tabelle des Wochenendes: 1X2-Wahrscheinlichkeiten, vorhergesagtes Ergebnis, Empfehlung, Wetter, gruppiert nach Wettbewerb, sortiert nach Anstoßzeit. Die Fußzeile trägt den Hinweis „Analyse-Demonstration, keine Wettberatung".
2. Er klickt in ein Spiel und sieht im Vorhersage-Tab die Begründung: Form, Elo-Differenz, xG-Trends, H2H, mindestens die 3 einflussreichsten Faktoren mit Richtung.
3. Nach dem Spieltag stößt er im Daten-Bereich einen Refresh an (Fortschritt je Quelle) und prüft die Treffer-Ansicht mit Farbcodierung: Treffer tragen Tint plus Wortlabel.
4. Er öffnet den Kalibrierungs-Report: laufende Treffer-Statistik, Brier Score, Baselines, Quoten-Benchmark, Kalibrierungsdiagramm.
5. **Klimax:** Das Modell erklärt sich selbst und misst sich ehrlich gegen Baselines und Quoten.

Edge Case: Ein Spiel ohne ausreichende Datenlage steht mit „keine Vorhersage · Datenlage" in der Tabelle, konsistent zum fehlenden Badge in der Spielübersicht, kein Fehler.

### UJ-5 · Mehmet analysiert sein Handyvideo

Mehmet, Trainer eines Oberligisten, hat das Sonntagsspiel mit erhöhter Kamera an der Mittellinie gefilmt.

1. Er öffnet den Video-Analyse-Bereich: Liste bisheriger Analysen plus Upload.
2. Er lädt die Datei hoch, die Anforderungen an den Aufnahmewinkel stehen daneben. Format und Größe passen, der Upload startet.
3. Die Analyse läuft asynchron, er sieht Phase und Fortschritt (Objekterkennung, Team-Zuordnung, Tracking, Feldkalibrierung) und könnte jederzeit abbrechen. Er kann die App schließen, das Ergebnis wird persistiert.
4. Ergebnisansicht: gelaufene Distanz, Durchschnitts- und Spitzengeschwindigkeit, Sprints je Spieler, Ballbesitz, Pass- und Schussereignisse (als Heuristik gekennzeichnet), ein 2D-Feld-Replay und Team-Heatmaps, dazu Konfidenz-Angaben (Track-Abdeckung, Kalibrierungsgüte).
5. **Klimax:** eigene Spielstatistiken aus einem einzelnen Kameravideo, ohne Datenabteilung.

Edge Case 1: Die Team-Zuordnung zweier Spieler ist falsch. Mehmet korrigiert sie manuell im Ergebnis, die betroffenen Statistiken (Ballbesitz, Team-Aggregate) rechnen sichtbar neu.

Edge Case 2: Ein Kollege lädt eine Bodenkamera-Aufnahme hoch. Der ungeeignete Winkel erzeugt eine Warnung mit Fortfahren-Option, nie einen stillen Fehllauf.
