---
title: 'Story 2.3: Chart-Basisschicht und Match-Statistiken mit Perioden-Filter'
type: 'feature'
created: '2026-07-12'
status: 'done'
baseline_revision: 'f2248a5a53686188d8031a1e47dfcc350886ea04'
final_revision: 'e03e58f99da4da57227efbdb020a0c143b936289'
review_loop_iteration: 0
followup_review_recommended: true
context:
  - '{project-root}/studie/implementation-artifacts/epic-2-context.md'
warnings: [oversized]
---

<intent-contract>

## Intent

**Problem:** Es gibt keine Chart-Infrastruktur im Web (kein recharts, keine Wrapper) und keine Match-Statistiken im Snapshot: der Statistiken-Tab rendert dauerhaft eine Absence, obwohl Story 2.6 reale Statistik-Belegfälle im Beispiel-Snapshot verlangt.

**Approach:** Sofascore-Statistik-Ingest (einzige laut Datenkatalog verprobte Perioden- und xG-Quelle) budget-gedeckelt und cache-first in `stats.match_stats`, API füllt den Statistiken-Slot (data oder Absence mit "Verfügbar: …"), Web bekommt die Chart-Basisschicht (Recharts-Wrapper) und den Statistiken-Tab mit Perioden-Filter.

## Boundaries & Constraints

**Always:**
- Statistik-Quelle ist Sofascore (Datenkatalog Z. 1185ff: `event/{id}/statistics` live verprobt, Perioden ALL/1ST/2ND, Kategorien inkl. ballPossession, shots, shotsOnGoal, cornerKicks, fouls, expectedGoals). Zugriff cache-first unter `DATA_DIR/raw/sofascore/`, strikt sequenziell, `Throttle`, Request-Budget je Build-Lauf aus `configs/domain.yaml` (Startwert 40, nur echte Netz-Requests zählen). Backfill inkrementell über Läufe: jüngste Spiele zuerst, Gecachtes ist gratis.
- Spiel-Zuordnung Sofascore → kanonische game_id über Datum plus Team-Namens-Match (rapidfuzz, bestehende Schwellen/`teamname_replacements.json`); Unzuordenbares bleibt ohne Statistik, nie falsch zugeordnet.
- Tabelle `stats.match_stats` je (game_id, periode): Perioden-Enum `gesamt`, `1hz`, `2hz`; Kategorien als heim/auswaerts-Spaltenpaare; Herkunfts-Spalte `quelle` je Zeile (AR-15); xG zusätzlich mit eigener Quellspalte, Quellen nie innerhalb einer Kennzahl gemischt. Fehlende Kategorien und Perioden sind NULL, nie 0 (AR-17). DQ-duplicates-Target auf (game_id, periode).
- Quell-Ausfall degradiert: HTTP-Fehler/Blockaden überspringen das Spiel mit Logzeile und brechen nie den Build. Kompletter Quell-Ausfall im Lauf wird im Build-Log ausgewiesen.
- API: `statistiken`-Slot liefert entweder `data` (Perioden mit Kategorien-Reihen heim/auswaerts plus Quelle) oder die bestehende Absence; das Absence-Modell bekommt ein optionales Feld `verfuegbar` (deutsche Zeile "Verfügbar: …", UX-DR3, wiederverwendbar für alle Panels). Perioden ohne Daten fehlen in der Response (keine toten Filter-Optionen), Kategorien ohne Werte fehlen.
- Chart-Basisschicht `web/src/components/charts/`: recharts als neue Dependency; Wrapper `BalkenVergleich` (Gegenüberstellung heim/auswaerts) und `LinienChart` (für 2.4 vorbereitet, AC-Pflicht); Feature-Code importiert nie recharts oder d3 direkt (Konventions-Kommentar im Modul). Zentral erzwungen: Token-Theming beider Themes (CSS-Variablen, SVG-Text in Mono, Gridlines hairline, Achsen text-muted), tastatur-erreichbare Tooltips (fokussierbare Elemente, nie hover-only, Tooltip auf surface-3), aria-label mit Kernaussage plus zugängliche Datentabelle (sr-only), Legende plus Datenbasis-/Quellenangabe je Chart, optionales StatsBomb-Attributions-Flag (AR-19), Datenlücken als Linien-Unterbrechung (connectNulls false).
- Team-Encoding laut DESIGN.md: Heim gefüllt in accent, Auswärts offen mit Stroke in text-primary, immer Teamnamen-Legende, nie Team-Farben. Zweikanal-Regel: nie Information nur über Farbe.
- Statistiken-Tab: Perioden-Filter-Chips nach dem `status-filter.tsx`-Muster (aria-pressed, rounded-full, sofort wirksam), nur vorhandene Perioden als Optionen, nur "Gesamt" wenn nur Gesamtwerte; Balken-Gegenüberstellung mit Ballbesitz, Schüssen, Schüssen aufs Tor, Ecken, Fouls, xG wo verfügbar; xG mit ausgewiesener Quelle; Absence rendert als Gapbox mit gestrichelter Border, zentrierter Erklärung und Zeile "Verfügbar: …".
- Bestehende Muster: Envelope, definierte Verweigerung, deutsche Texte, TanStack-Hooks gegen generierte Typen, codegen-Artefakte regenerieren.

**Block If:**
- Die Sofascore-Responses weichen strukturell vom Datenkatalog ab (Feldnamen passen nicht) UND auch der dokumentierte Fallback-Pfad im Katalog trägt nicht.
- Kein einziges Sofascore-Event lässt sich einem kanonischen Spiel zuordnen (Join-Ansatz trägt nicht).

**Never:**
- Kein Momentum, keine Event-Timeline (Story 2.4), keine Aufstellungen (2.5). Kein fbref-/whoscored-/understat-Scraping. Keine Budget-Überschreitung, kein paralleles Scraping, kein Scraping im Request-Pfad. Kein Mischen von xG-Quellen. Keine shadcn-chart-Variablen, Token bleiben die einzige Farbquelle. Kein Refresh-Framework-Umbau (der Statistik-Backfill läuft im Build-Schritt, ein eigener Refresh-Source-Eintrag ist nicht Teil dieser Story).

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Spiel mit Perioden-Stats | match_stats mit gesamt/1hz/2hz | `statistiken.data` mit 3 Perioden, Kategorien heim/auswaerts, quelle | Kein Fehler |
| Nur Gesamtwerte | match_stats nur periode=gesamt | Nur "Gesamt" im Filter, keine toten Optionen | Kein Fehler |
| Kategorie fehlt | ecken NULL beidseitig in Periode | Kategorie fehlt in der Response, nie 0 | Kein Fehler |
| Spiel ohne Stats | keine match_stats-Zeilen | Absence not_covered mit erklaerung und verfuegbar-Zeile | Kein Fehler |
| Alt-Snapshot | ohne match_stats-Tabelle | Absence not_covered, Rest der Seite intakt | Kein 500 |
| Sofascore blockt im Build | HTTP 403/5xx je Request | Spiel übersprungen, Logzeile, Build läuft durch | Kein Abbruch |
| Budget erschöpft | 40 Netz-Requests erreicht | Restliche Spiele bleiben für den nächsten Lauf, Log mit Restzahl | Kein Abbruch |
| Unzuordenbares Event | Namens-Match unter Schwelle | Keine Zeile, Log-Zähler, nie falsche game_id | Kein Fehler |
| Kaputte Stats-Zeile | Unfug-Zelltyp | Nur der Statistiken-Slot degradiert zur Absence, Seite intakt | Kein 500 |
| xG nur von einer Quelle | expectedGoals vorhanden | xG-Reihe mit quelle "sofascore", nie gemischt | Kein Fehler |

</intent-contract>

## Code Map

- `docs/daten-katalog.md:1048,1185ff` -- Sofascore-Statistics-Vertrag (Perioden, Kategorien, Budget 40, verprobtes Beispiel-Event), xG-Misch-Verbot
- `pipeline/src/squadvector_pipeline/snapshot/weather.py` -- Vorlage: Build-Schritt mit cache-first Fetch, Throttle, Degradation, Staging-Write (Story 2.2)
- `pipeline/src/squadvector_pipeline/snapshot/build.py` -- Phasen-Hooks (Stats-Phase nach wetter, vor dq-gate), domain.yaml-Validierungs-Muster
- `pipeline/src/squadvector_pipeline/mapping/engine.py` -- rapidfuzz-Namens-Match-Muster, `configs/teamname_replacements.json`
- `configs/domain.yaml` -- neues Budget (z. B. `match_stats.request_budget: 40`) + DQ-Target
- `api/src/squadvector_api/main.py:218-226,327-332,384,1335` -- `Absence` (Feld `verfuegbar` ergänzen), `PanelSlot`/`GameDetailData.statistiken`, bisherige not_covered-Befüllung
- `web/src/app/spiele/status-filter.tsx` -- Chip-Muster für den Perioden-Filter
- `web/src/app/spiele/[gameId]/spieldetail.tsx:100-105` -- Statistiken-Tab-Einhängung (ersetzt AbsencePanel)
- `web/src/app/globals.css` -- Token (accent, hairline, text-muted, surface-3, num); DESIGN.md:319,347,368-372 Chart-/Tooltip-/Encoding-Spezifika
- `web/src/lib/api/use-games.ts`, `web/scripts/codegen.sh` -- Hook- und Codegen-Kette

## Tasks & Acceptance

**Execution:**
- [x] `pipeline/src/squadvector_pipeline/snapshot/match_stats.py` -- Build-Schritt: Sofascore-Event-Discovery und Statistics-Fetch (cache-first, Throttle, Budget aus domain.yaml, jüngste Spiele zuerst), Datum+Namens-Join auf core.game, Tabelle `stats.match_stats` (game_id, periode, heim/auswaerts-Kategorien, xg_quelle, quelle) in Staging, Degradation statt Abbruch
- [x] `pipeline/src/squadvector_pipeline/snapshot/build.py` -- Stats-Phase einhängen, domain.yaml-Sektion validieren
- [x] `configs/domain.yaml` -- `match_stats`-Sektion (request_budget, Fuzzy-Schwelle) + DQ-duplicates-Target (game_id, periode)
- [x] `pipeline/tests/test_snapshot_match_stats.py` -- Parsing/Join/Budget/Cache/NULL-Semantik/Degradation mit JSON-Fixtures, ohne Netz
- [x] `api/src/squadvector_api/main.py` -- `Absence.verfuegbar` (optional), Statistiken-Slot mit data (Perioden/Kategorien) oder Absence inkl. verfuegbar-Zeile; kaputte Zeilen degradieren nur den Slot
- [x] `api/tests/test_game_detail_api.py` -- Tests laut I/O-Matrix (Fixture um match_stats erweitern)
- [x] `web/` -- recharts installieren; `npm run codegen`, Artefakte committen
- [x] `web/src/components/charts/` -- Basisschicht: `balken-vergleich.tsx`, `linien-chart.tsx`, gemeinsames Theming/Tooltip/Datentabelle/Legende/Attribution-Modul; kein recharts-Import außerhalb dieses Ordners
- [x] `web/src/app/spiele/[gameId]/statistiken-tab.tsx` -- Perioden-Filter-Chips, Balken-Gegenüberstellung je Kategorie, xG-Quellen-Label, Gapbox mit "Verfügbar: …"; Einhängung in spieldetail.tsx
- [x] `web/src/app/spiele/[gameId]/details-tab.tsx` bzw. Skeletons -- Statistiken-Tab-Skeleton in Ziel-Geometrie

**Acceptance Criteria:**
- Given ein Build mit erreichbarem Sofascore, when er durchläuft, then trägt `stats.match_stats` Perioden-Zeilen für budget-viele jüngste Kickoff-Spiele, DQ-Gate grün, zweiter Lauf nutzt den Cache (0 Requests für Gecachtes)
- Given ein Spiel mit Statistiken, when der Statistiken-Tab öffnet, then rendert die Balken-Gegenüberstellung über die Chart-Basisschicht mit Legende, Datenbasis-Angabe, tastatur-erreichbaren Tooltips und sr-only-Datentabelle
- Given Perioden-Daten, when ein Perioden-Chip gewählt wird, then aktualisiert die Gegenüberstellung sofort, der aktive Chip ist markiert, ohne Daten erscheint die Option nicht
- Given ein Spiel ohne Statistiken, when der Tab öffnet, then Gapbox mit Erklärung und "Verfügbar: …"-Zeile statt Fehler oder Nullwerten
- Given `npm run build` und alle pytest-Suiten, when sie laufen, then grün inkl. Drift-Check

## Design Notes

Quellen-Entscheid: Der Inventur-Report weist heute keiner Statistik-Quelle Coverage zu; der Datenkatalog hat Sofascore als einzige Perioden- und xG-fähige Quelle live verprobt (ToS-Graubereich dort dokumentiert und akzeptiert, Repo privat). Budget-Deckel und Cache machen den Backfill über mehrere Läufe inkrementell — nach dem ersten Lauf existieren reale Belegfälle für Story 2.6, alles Weitere füllt sich lauf-für-lauf. MatchHistory (nur Totale, aktuell Cloudflare-blockiert) und understat (nur xG-Totale) bleiben bewusst außen vor. Discovery-Reihenfolge: jüngste beendete Kickoff-Spiele zuerst (höchster Scout-Nutzwert). Die LinienChart-Komponente wird mit einem minimalen Demo-Datensatz getestet, ihr erster Feature-Einsatz ist Story 2.4 (Momentum).

## Spec Change Log

## Review Triage Log

### 2026-07-12 — Review pass

- intent_gap: 0
- bad_spec: 0
- patch: 19 (high 0, medium 6, low 13)
- defer: 0
- reject: 2
- addressed_findings:
  - `[medium]` `[patch]` Events-Pagination (hasNextPage) unbehandelt, Folgeseiten still unzuordenbar — Katalog kennt keinen Seiten-Parameter für den Runden-Endpoint, deutsche Warnung bei hasNextPage
  - `[medium]` `[patch]` 404-Negativ-Cache nur für Statistik-Abrufe gelesen, seasons/events-404 verbrannten jedes Mal Budget — genereller Marker-Check, Logzeile, Zähler
  - `[medium]` `[patch]` Unplausible startTimestamps (NaN, 1e30) brachen den Build — Epochen-Range-Guard 1990..2100, Event-Skip mit Zähler
  - `[medium]` `[patch]` Perioden-Duplikate in einer Antwort erzeugten DQ-kritische Doppelzeilen und blockierten die Aktivierung — Payload-Dedupe, erster Block gewinnt
  - `[medium]` `[patch]` FokusTooltip nicht per Escape schließbar (WCAG 1.4.13) und konnte aus dem Viewport laufen — Escape-Handler, max-w mit Umbruch statt nowrap/left-1/2
  - `[medium]` `[patch]` Ballbesitz skalierte aufs Zeilen-Maximum (55 % las sich wie 100 %) — Prozent-Kategorien gegen festes Maximum 100
  - `[low]` `[patch]` Kaputter Bestand hieß fälschlich not_covered ("noch keine Statistiken") — source_failed mit ehrlichem Text
  - `[low]` `[patch]` Verfügbar-Query lief bei jedem Request — nur noch im Absence-Zweig
  - `[low]` `[patch]` Verfügbar-Zeile an der Absence anstehender Spiele — entfernt, Anpfiff-Text steht allein
  - `[low]` `[patch]` StatistikenSlot ohne XOR-Erzwingung — model_validator, plus Test
  - `[low]` `[patch]` Frontend erfand Absence-Fallback-Text (AD-7-Verstoß) — entfernt
  - `[low]` `[patch]` Wertebereichs-Grenzen fehlten — Prozent 0..100, Counts >= 0, xG 0..20, außerhalb NULL
  - `[low]` `[patch]` Float-Gleichheit bei Mehrdeutigkeit — Epsilon 1e-6
  - `[low]` `[patch]` _round_number griff erste Zahl beliebiger Labels (Budget auf falsche Runden) — Matchday-Muster erzwungen
  - `[low]` `[patch]` seasons/events-Fehler ohne Summary-Zähler — quell_fehler ergänzt
  - `[low]` `[patch]` Toter ?? 0-Zweig im BalkenVergleich — entfernt
  - `[low]` `[patch]` KATEGORIE_FORMAT als Record<string> plus Gedankenstrich in der xG-Fußnote — Union-Typ und Umformulierung
  - `[low]` `[patch]` Test-Fixture "Laliga" wich vom kuratierten Realbestand ab — "LaLiga"
  - `[low]` `[patch]` next/dynamic ohne Fehlerpfad riss die Seite mit — kolokalisierte Fehlergrenze um den Tab

## Verification

**Commands:**
- `uv run pytest core/ pipeline/ api/` -- expected: alle grün
- `uv run squadvector-pipeline build` -- expected: Stats-Phase loggt Requests/Cache-Treffer/Zuordnungen, DQ-Gate grün
- `cd web && npm run codegen && npm run build` -- expected: kein Drift, Build grün
- `curl -s http://localhost:8000/api/games/<id mit Stats>` -- expected: statistiken.data mit Perioden; `<id ohne Stats>` -- expected: Absence mit verfuegbar

**Manual checks (if no CLI):**
- http://localhost:3001/spiele/<id mit Stats>: Statistiken-Tab mit Balken-Gegenüberstellung, Perioden-Chips wirken sofort, Tooltip per Tastatur erreichbar, Gapbox bei Spiel ohne Stats

## Auto Run Result

**Status:** done (Review-Pass mit 19 Patches, kein Loopback)

**Umgesetzte Änderung:** Sofascore-Match-Statistik-Ingest als Build-Schritt (Discovery über Saison/Runden-Endpoints, Statistik je Event, cache-first mit 404-Negativ-Cache, Budget 40 Requests/Lauf, Fuzzy-Join Datum+Teamnamen, Tabelle `stats.match_stats` je game_id×Periode mit Herkunfts- und xG-Quellspalte), API-Statistiken-Slot (Perioden/Kategorien-data oder Absence mit neuem wiederverwendbarem `verfuegbar`-Feld, XOR-validiert), Chart-Basisschicht `web/src/components/charts/` (BalkenVergleich, LinienChart, Token-Theming, Fokus-Tooltips mit Escape, sr-only-Datentabellen, Legende, Datenbasis-Zeile, StatsBomb-Flag) und Statistiken-Tab mit Perioden-Filter-Chips.

**Review-Befunde:** 19 Patches (6 medium, 13 low), 0 deferred, 2 rejected (LinienChart/StatsBomb-Flag sind Spec-Pflicht für 2.4/AR-19, Web-Test-Infra ist bekannte Ledger-Lücke). Details im Review Triage Log.

**Verifikation:** 478 pytest grün; reale Builds: Lauf A 57/266 Spiele (40 Requests), Lauf B 91/266 (80 Cache-Treffer, 0 Requests für Gecachtes), DQ-Gate grün; npm codegen/build grün mit Drift-Check; Live-API-Check (Perioden gesamt/1hz/2hz mit echten Sofascore-Werten) und Browser-Klick-Test des Tabs (Chips, Legende, xG-Quelle, zweiseitige Balken) per Screenshot.

**Restrisiken:** Sofascore-Backfill läuft inkrementell (~175 Spiele offen, füllen sich lauf-für-lauf über das 40er-Budget). ToS-Graubereich der Quelle ist im Datenkatalog dokumentiert und akzeptiert (Repo privat). Chart-Schicht ohne Web-Unit-Tests (bekannte Infra-Lücke). LinienChart hat den ersten Feature-Einsatz erst in Story 2.4.
