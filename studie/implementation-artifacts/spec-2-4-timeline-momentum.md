---
title: 'Story 2.4: Event-Timeline und Momentum-Graph'
type: 'feature'
created: '2026-07-12'
status: 'done'
baseline_revision: '85afdceb8a15384a0cf5f476f07b31cb9d08e8b7'
final_revision: '309237146a94dd5cfafb8b158ef9529c801dd952'
review_loop_iteration: 0
followup_review_recommended: true
context:
  - '{project-root}/studie/implementation-artifacts/epic-2-context.md'
warnings: [oversized]
---

<intent-contract>

## Intent

**Problem:** Der Details-Tab hat weder Event-Timeline noch Momentum: es gibt keine Event-Tabellen im Snapshot, keine Momentum-Reihe, keine Spieler-Profil-Route, und Spielverläufe sind nicht nachvollziehbar.

**Approach:** TM-`game_events` (R2-Register, kanonische player_ids) als Event-Massenbasis, Sofascore-incidents als Anreicherung (echte Nachspielzeit-Tupel, Kartenfarbe) für gemappte Spiele, eigene Event-basierte Momentum-Berechnung (Parameter in domain.yaml) mit Sofascore-graph als Fallback; API liefert Timeline-Slot und Momentum-Reihe im Spieldetail, das Web rendert Timeline (zweikanalig, Spieler-Links) und Momentum-Graph über die Chart-Basisschicht plus Profil-Platzhalterroute.

## Boundaries & Constraints

**Always:**
- Event-Quellen: primär `game_events.csv.gz` von der bestehenden TM-R2-Route (Spalten laut Datenkatalog Z. 3726ff: game_id, minute, type Goals/Cards/Substitutions, club_id, player_id, description, player_in_id, player_assist_id), cache-first über `download_raw_file`, gefiltert auf game_ids in `core.game`. Sofascore `event/{id}/incidents` reichert gemappte Spiele an (time+addedTime → echtes Minuten-Tupel, incidentClass → Kartenfarbe), über den bestehenden `_SofascoreClient` (cache-first, 404-Negativ-Cache, Throttle), eigenes Request-Budget in domain.yaml. Bei Konflikt je Spiel gewinnt die reichere Quelle (Sofascore) komplett, nie zeilenweise gemischt; Herkunft je Zeile (AR-15).
- Minuten-Tupel (Periode, Minute, Zusatzminute): TM-flache Minuten werden ehrlich abgebildet (Periode abgeleitet, Zusatzminute NULL, nie geraten); Sofascore liefert echte Tupel. NULL heißt unbekannt, nie 0 (AR-17). Kartenfarbe aus TM-description nur bei eindeutigem Muster, sonst NULL.
- Tabelle `stats.game_event` (game_id, sort-stabile event_id, typ tor/karte/wechsel, periode, minute, minute_added, karten_typ, heim boolean bzw. club_id, player_id, assist_player_id, player_in_id, quelle). Spieler ohne core.player-Eintrag: minimaler Nachtrag (player_id, name) aus dem vollen TM-players-Register in `core.player` — kanonische IDs, unmappbare Akteure bleiben ohne Link statt falsch zugeordnet (AR-5); Epic 3 reichert nur an.
- Momentum: eigene Berechnung primär — Event-Druckwert je Minute (Gewichte je Ereignistyp, Zeitfenster, Glättung) über die gesamte Spielzeit inklusive Nachspielzeit, normalisiert auf -100..100 (positiv = Heim); Parameter justierbar in `configs/domain.yaml` (AR-13). Liefert die eigene Berechnung keine Reihe (Spiel ohne Events), Fallback Sofascore `event/{id}/graph` (gecacht/budgetiert). Wahl fällt im Build, Tabelle `stats.game_momentum` (game_id, minute, wert, quelle) mit Herkunft je Reihe. Plausibilität als Test: jeder Tor-Marker liegt innerhalb des Reihen-Zeitbereichs.
- API: `GameDetailData` bekommt `timeline` (Slot mit XOR-Validator: Events-Liste mit Typ, Tupel, Spieler-Referenzen {player_id, name}, Kartenfarbe, Heim/Auswärts — oder Absence not_covered/source_failed) und `momentum` (Reihe mit Punkten, Tor-Markern, quelle — oder null; null heißt Sektion ausblenden, keine Absence laut FR-8). Namen via core.player-Join, fehlender Name → Referenz ohne Link.
- Web: Timeline-Sektion im Details-Tab nur bei begonnenen/beendeten Spielen (anstehend: H2H/Form ohne leere Timeline, UX-DR9); Events in Minutenreihenfolge, Nachspielzeit "45+2" (num-Utility), Event-Typen zweikanalig (lucide-Symbol plus deutscher Text, Farbe nie alleiniger Träger), Spielernamen als Links auf `/spieler/{player_id}`. Momentum-Graph als neuer Wrapper `momentum-chart.tsx` in `web/src/components/charts/` (recharts nur dort): Akzent-Tint-Fläche um die Nullachse, Teamnamen-Labels, Tor-Marker, FokusTooltip, ChartRahmen mit Datenbasis-Zeile inklusive Herkunft; Sektion entfällt bei momentum null.
- Neue Route `/spieler/[playerId]/page.tsx` als typisierte-Absenz-Platzhalterseite ("Spieler-Profil folgt in einer späteren Ausbaustufe", EmptyState-Muster wie `/spieler`), damit kein Timeline-Link in einem nackten 404 endet; Epic 3 füllt die Route ohne Umbau.
- Bestehende Muster: Slot-XOR, Absence-Textkonstanten, CatalogException-Degradation je Tabelle, deutsche Texte, DQ-duplicates-Targets, codegen regenerieren.

**Block If:**
- `game_events.csv.gz` weicht strukturell vom Datenkatalog ab (Spalten fehlen).
- Die TM-player_ids der Events passen nicht zum players-Register (Join trägt nicht).

**Never:**
- Keine Aufstellungen/game_lineups (Story 2.5), kein Pitch. Kein zeilenweises Mischen der Event-Quellen je Spiel. Keine Momentum-Absence-UI (ausblenden ist der Vertrag). Kein Scraping im Request-Pfad, keine Budget-Überschreitung. Keine echten Profil-Inhalte (Epic 3). Kein Emoji als Event-Symbol (lucide-Icons plus Text).

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Spiel mit TM-Events | game_event-Zeilen quelle=transfermarkt | Timeline-data in Minutenreihenfolge, Zusatzminute NULL | Kein Fehler |
| Spiel mit Sofascore-Events | quelle=sofascore | Tupel mit Zusatzminute ("45+2"), Kartenfarbe gesetzt | Kein Fehler |
| Beendetes Spiel ohne Events | keine game_event-Zeilen | Timeline-Absence not_covered, Gapbox | Kein Fehler |
| Anstehendes Spiel | status anstehend | Kein Timeline-/Momentum-Abschnitt, H2H/Form normal | Kein Fehler |
| Spiel ohne Momentum-Basis | keine Events, kein Quell-Graph | momentum null, Sektion ausgeblendet | Kein Fehler |
| Nur Quell-Momentum | Events fehlen, graph gecacht | Reihe quelle=sofascore, Herkunft ausgewiesen | Kein Fehler |
| Event-Spieler ohne Registereintrag | player_id unbekannt | Nachtrag (id, name) in core.player bzw. Referenz ohne Link | Kein Fehler |
| Tor-Marker außerhalb Spielzeit | kaputter Bestand | Plausibilitäts-Test schlägt im Build/pytest an | Test rot |
| Alt-Snapshot | ohne Event-Tabellen | Timeline-Absence, momentum null, Seite intakt | Kein 500 |
| Unbekannte player_id-Route | /spieler/999999 | Platzhalterseite mit Absenz-Text, kein 404-Bruch | Kein Fehler |
| Unfug-Minute | minute NULL oder > 130 | Zeile verworfen mit Log-Zähler, nie 0 | Kein Abbruch |

</intent-contract>

## Code Map

- `docs/daten-katalog.md:3726-3759,1238-1337,4138` -- game_events-/game_lineups-Spalten, Sofascore graph (verprobt) und incidents (Community-Doku), Shootout-Kaveat
- `pipeline/src/squadvector_pipeline/mapping/ingest.py:46,927` -- R2_BASE/`download_raw_file` (UA-Header nötig), core.player-Erzeugung (`load_tm_players`, Register-Scope)
- `pipeline/src/squadvector_pipeline/snapshot/match_stats.py:556ff` -- `_SofascoreClient.get` (cache-first, Budget, 404-Marker), `match_event()` (game→event-Zuordnung), Vorlage für Build-Step
- `pipeline/src/squadvector_pipeline/snapshot/build.py:629-641` -- Phasen-Einhängung nach match-stats, domain.yaml-Validierungs-Muster
- `configs/domain.yaml:89-121` -- DQ-Targets; neue Sektionen game_events (Budget) und momentum (Fenster, Gewichte, Glättung)
- `api/src/squadvector_api/main.py:294-321,389-402,435-456,1342-1560` -- Absence-Konstanten, Slot-XOR-Muster, GameDetailData, Detail-Endpoint mit CatalogException-Degradation
- `web/src/app/spiele/[gameId]/details-tab.tsx:104-142` -- Sections H2H/Form, Einfügepunkt Timeline/Momentum
- `web/src/components/charts/chart-basis.tsx:20,85,137,194,239` -- CHART_FARBEN, FokusTooltip, TeamLegende, SrOnlyDatentabelle, ChartRahmen; `linien-chart.tsx` als Wrapper-Vorlage (Momentum braucht eigenen AreaChart-Wrapper mit ReferenceDot)
- `web/src/app/spieler/page.tsx` -- Muster für die Platzhalterroute; `web/src/app/spiele/[gameId]/spieldetail.tsx:21-51` -- dynamic-Loading plus Fehlergrenze als Vorbild

## Tasks & Acceptance

**Execution:**
- [x] `pipeline/src/squadvector_pipeline/snapshot/game_events.py` -- Build-Step: TM-game_events-Download (cache-first) und -Parse (Typ, Kartenfarbe aus description nur bei eindeutigem Muster, Tupel-Abbildung, Unfug-Minuten verworfen), Sofascore-incidents-Anreicherung (Budget, Quelle gewinnt je Spiel komplett), `stats.game_event`; core.player-Nachtrag für Event-Spieler; eigene Momentum-Berechnung (domain.yaml-Parameter) mit graph-Fallback, `stats.game_momentum`; Degradation statt Abbruch
- [x] `pipeline/src/squadvector_pipeline/snapshot/build.py` -- Phase `events` einhängen, neue domain.yaml-Sektionen validieren
- [x] `configs/domain.yaml` -- Sektionen `game_events` (request_budget) und `momentum` (fenster_minuten, glaettung_minuten, gewichte je Ereignistyp) + DQ-Targets für beide Tabellen
- [x] `pipeline/tests/test_snapshot_game_events.py` -- Parsing/Tupel/Kartenfarbe/Quellen-Wahl/Momentum-Formel/Plausibilität (Tor-Marker im Zeitbereich)/Degradation, JSON+CSV-Fixtures ohne Netz
- [x] `api/src/squadvector_api/main.py` -- `TimelineSlot` (XOR) + Timeline-data (Events mit Spieler-Referenzen via core.player-Join), `momentum` (Reihe/Tor-Marker/quelle oder null), Absence-Texte; Alt-Snapshot degradiert je Tabelle
- [x] `api/tests/test_game_detail_api.py` -- Tests laut I/O-Matrix (Fixture um game_event/game_momentum/weitere core.player erweitern)
- [x] `web/src/components/charts/momentum-chart.tsx` -- AreaChart-Wrapper: Tint um Nullachse, Teamnamen-Labels, Tor-Marker (ReferenceDot), FokusTooltip, ChartRahmen mit Herkunft in der Datenbasis-Zeile
- [x] `web/src/app/spiele/[gameId]/details-tab.tsx` -- Timeline-Sektion (Minutenreihenfolge, "45+2", lucide-Symbol plus Text je Typ, Spieler-Links, Gapbox-Absence) und Momentum-Sektion (entfällt bei null), statusgerecht nur für begonnene/beendete Spiele; Skeleton-Erweiterung
- [x] `web/src/app/spieler/[playerId]/page.tsx` -- Platzhalterseite mit typisiertem Absenz-Text und Metadata
- [x] `web/` -- `npm run codegen`, Artefakte regenerieren

**Acceptance Criteria:**
- Given ein Build, when er durchläuft, then existieren `stats.game_event` (Herkunft je Zeile) und `stats.game_momentum` (Reihe -100..100, Herkunft), DQ-Gate grün, Momentum-Parameter stehen in meta.parameters
- Given ein beendetes Spiel mit Events, when der Details-Tab rendert, then zeigt die Timeline Tore (Schütze, Vorlage), Karten und Wechsel in Minutenreihenfolge, Nachspielzeit als "45+2" wo bekannt, Spielernamen verlinken auf `/spieler/{player_id}` und die Platzhalterseite antwortet mit Erklärtext
- Given eine Momentum-Reihe, when der Graph rendert, then Akzent-Tint um die Nullachse, Teamnamen-Labels, Tor-Marker, Tooltip per Tastatur, Datenbasis-Zeile mit Herkunft; ohne Reihe fehlt die Sektion komplett
- Given `npm run build` und alle pytest-Suiten, when sie laufen, then grün inkl. Drift-Check und Plausibilitäts-Test

## Design Notes

Momentum-Formel (Design-Freiraum laut Planung, Parameter justierbar): je Spielminute Summe der gewichteten Events beider Teams im rückblickenden Fenster (Tor stark, Karte gegen das belastete Team, Wechsel schwach), Differenz Heim minus Auswärts, gleitend geglättet, auf -100..100 skaliert. TM-Events tragen keine Zusatzminute — flache Minuten > 45 bzw. > 90 bleiben in der jeweiligen Periode mit added NULL; das "45+2"-Format erscheint nur bei Sofascore-angereicherten Spielen. Die description-Kartenfarbe (englischer Freitext) wird konservativ geparst (yellow/red/second yellow), sonst NULL. Der Sofascore-graph-Fallback greift praktisch selten (TM-Events decken fast alle Spiele), hält aber den AC-Vertrag.

## Spec Change Log

### 2026-07-12 — Quell-Momentum primär statt eigener Berechnung

Nutzer-Entscheidung (Owner, 2026-07-12): Die Priorität der Momentum-Quellen wird invertiert. Der Sofascore-Graph (`event/{id}/graph`) ist jetzt die Primärquelle je gemapptem Spiel, die eigene Event-Berechnung bleibt als Fallback für Spiele ohne Graph (nicht gemappt, Budget erschöpft, Abruf fehlgeschlagen). Begründung: die Event-Basis ist zu grob für einen brauchbaren Druckverlauf, PIT-nahe Momentum-Daten gibt es nur aus der Quelle. Folgeänderungen: Graph-Abrufe laufen cache-first gegen das bestehende game_events.request_budget (jüngste Spiele zuerst, 404-Negativ-Cache), die API liefert Tor-Marker jetzt auch für quelle=sofascore (flache Minute, in die Minuten-Domain der Reihe geklemmt, bewusste Näherung wegen der Dezimal-Achse der Quelle), das Web rendert Momentum als Minuten-Balken um die Nullachse statt als Fläche.

## Review Triage Log

### 2026-07-12 — Review pass

- intent_gap: 0
- bad_spec: 0
- patch: 21 (high 0, medium 4, low 17)
- defer: 0
- reject: 0
- addressed_findings:
  - `[medium]` `[patch]` graph-Duplikat-Minuten hätten das kritische DQ-Gate ausgelöst und die Snapshot-Aktivierung blockiert — Parser-Dedupe plus Test
  - `[medium]` `[patch]` Sofascore-Ersetzung konnte kanonische Spieler-Links verlieren (Register unlesbar bzw. Namens-Mismatch) — Guard: keine Anreicherung ohne Register, Ersetzung nur ohne Link-Verlust
  - `[medium]` `[patch]` Momentum-Normalisierung je Spiel-Maximum machte Spiele unvergleichbar (eine Einwechslung peakte wie ein 5:4) — feste Tor-Gewicht-Referenz, ein Tor im Fenster = 80
  - `[medium]` `[patch]` addedTime ohne Obergrenze konnte 900-Minuten-Reihen erzeugen — Kappung mit Zähler
  - `[low]` `[patch]` graph-Fallback hing an TM-Zeilen statt an der berechneten Reihe — Entscheid an der eigenen Reihe
  - `[low]` `[patch]` quelle-Leerstring/Mischung kollabierte still — Guard, gemischte Herkunft blendet Momentum aus
  - `[low]` `[patch]` Tor-Marker bei graph-Quelle säßen auf falscher Achse — Marker nur bei eigener Berechnung
  - `[low]` `[patch]` Marker mit heim null rendered wie Heim-Tor (Zweikanal-Verstoß) — neutrale dritte Kodierung
  - `[low]` `[patch]` Tor-Kollisionen in derselben Minute überschrieben sich (Map und React-Key) — Listen je Minute, Index im Key
  - `[low]` `[patch]` Absence-Titel widersprach source_failed-Erklärung — Titel je Code
  - `[low]` `[patch]` TM-Duplikatzeilen unsichtbar für das DQ-Gate (synthetische IDs) — exakte Duplikate verworfen
  - `[low]` `[patch]` int(event id) ungefangen brach den Build — Guard hier und in match_stats
  - `[low]` `[patch]` event_id %03d kippte Sortierung ab 1000 Events — %04d plus Kommentar
  - `[low]` `[patch]` Zeilen ohne game_id logen als falscher Zähler — eigener Zähler
  - `[low]` `[patch]` Gerade Glättung schrumpfte still, Gewichte durften alle 0 sein — Validierung (ungerade, mind. ein Gewicht > 0)
  - `[low]` `[patch]` graph-Minute 0 fiel aus der Chart-Domain — Parser verwirft, X-Untergrenze dynamisch
  - `[low]` `[patch]` hasNextPage ohne Sichtbarkeit — Warnung wie match_stats
  - `[low]` `[patch]` Fixture-Docstring behauptete Minimal-Zeile, Insert fehlte — Zeile eingefügt, Miss-Fall separat
  - `[low]` `[patch]` Test-Doku widersprach gewolltem Link-Fallback "Spieler {id}" — Doku angeglichen
  - `[low]` `[patch]` Live-Absence-Text ungetestet — Test ergänzt
  - `[low]` `[patch]` X-Domain-Fixstart konnte Punkte abschneiden — Untergrenze an Datenminimum gekoppelt

## Verification

**Commands:**
- `uv run pytest core/ pipeline/ api/` -- expected: alle grün inkl. Plausibilitäts-Test
- `uv run squadvector-pipeline build` -- expected: events-Phase loggt TM-Zeilen/Sofascore-Anreicherungen/Momentum-Reihen, DQ-Gate grün
- `cd web && npm run codegen && npm run build` -- expected: kein Drift, Build grün
- `curl -s http://localhost:8000/api/games/<id>` -- expected: timeline.data mit Events und momentum-Reihe; Spiel ohne Events: timeline.absence

**Manual checks (if no CLI):**
- http://localhost:3001/spiele/<id>: Timeline mit Symbolen+Text und Spieler-Links, Momentum-Graph mit Tor-Markern, /spieler/<id> zeigt Platzhaltertext

## Auto Run Result

**Status:** done (Review-Pass mit 21 Patches, kein Loopback)

**Umgesetzte Änderung:** Event-Ingest als Build-Phase (TM game_events.csv.gz von R2 als Massenbasis mit kanonischen player_ids, Sofascore-incidents-Anreicherung mit echten Nachspielzeit-Tupeln und Kartenfarbe, Ersetzung nur ohne Link-Verlust), Tabellen `stats.game_event` und `stats.game_momentum` (eigene Berechnung mit fester Tor-Gewicht-Referenz, graph-Fallback, Herkunft je Zeile), core.player-Nachtrag (+1.322 Zeilen), API TimelineSlot (XOR) und momentum-Reihe mit Tor-Markern, Web-Timeline im Details-Tab (zweikanalig, Spieler-Links, "45+2"), momentum-chart.tsx (Tint um Nullachse, ReferenceDot-Marker) und `/spieler/[playerId]`-Platzhalterroute.

**Review-Befunde:** 21 Patches (4 medium, 17 low), 0 deferred, 0 rejected. Details im Review Triage Log.

**Verifikation:** 527 pytest grün (inkl. Plausibilitäts-Test Tor-Marker im Reihen-Zeitbereich); realer Build Snapshot 0023: 8.907 Timelines (140.583 Zeilen), 45 Spiele Sofascore-angereichert (Budget 40, 187 Cache-Treffer, 106 offen für Folge-Läufe), 8.907 eigene Momentum-Reihen, 0 graph-Fallback, DQ-Gate grün; npm codegen/build grün; Live-API- und Screenshot-Check (Timeline mit Schütze/Vorlage/Karten/Wechseln, Momentum-Graph mit Markern und Herkunft).

**Restrisiken:** Sofascore-incidents-Backfill inkrementell (106 Spiele offen). graph-Fallback real ungenutzt (TM deckt alle beendeten Spiele), nur testgesichert. Kartenfarbe aus TM-description konservativ geparst, unbekannte Muster bleiben NULL. 3 Event-Spieler-IDs fehlen im vollen TM-Register (Referenz ohne Link, Upstream-Thema).
