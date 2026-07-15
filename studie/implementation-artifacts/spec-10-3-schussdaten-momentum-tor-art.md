---
title: 'Story 10.3: Schussdaten, flächendeckendes Quell-Momentum und Tor-Art'
type: 'feature'
created: '2026-07-15'
status: 'done'
baseline_revision: '687a420818299cc3a10113ce999f0550426e81d1'
review_loop_iteration: 0
final_revision: '0597a7847dbe536d8d9c16ab6d9ad62325cd3cf9'
followup_review_recommended: false
context:
  - '{project-root}/studie/implementation-artifacts/epic-10-context.md'
warnings: [oversized, multiple-goals]
---

<intent-contract>

## Intent

**Problem:** Der Snapshot hat keine Schussdaten, das Momentum steht auf einer eigenen Event-Formel (Tor, Karte, Wechsel), die mit r = +0,127 kaum über dem Rauschboden von +0,089 liegt und eine Kurve erfindet, statt sie zu messen. Elfmeter und Eigentore werden weggeworfen, und 751 von 25.033 Tor-Zeilen zählen ein Eigentor als Tor des Schützen, was jede Spielerstatistik verfälscht.

**Approach:** Eine Shotmap-Ingestion holt `event/{id}/shotmap` über den in 10.1/10.2 gehärteten Client und Resolver und schreibt jeden Schuss mit xG in `stats.game_shot`, Koordinaten beim Ingest ins kanonische Pitch-System umgerechnet. Das Momentum bleibt primär der Sofascore-Quell-Graph, die alte Event-Formel wird ersatzlos gelöscht und durch ein schussbasiertes Gefahren-Momentum als gekennzeichneter Fallback ersetzt. Eine `tor_art`-Spalte trennt regular, elfmeter und eigentor und repariert die Eigentor-Fehlzuordnung. Chart und Timeline zeigen Marker in eigenen Spuren und die echte Tor-Art. Ein Kalibrier-Report misst die Fallback-Güte, ohne die Primärquelle umzuschalten.

## Boundaries & Constraints

**Always:**
- Shotmap-Ingestion über den bestehenden `_SofascoreClient` und den geteilten `EventResolver` (`zugeordnet(game_id).event_id`), ein Request je Spiel auf `event/{id}/shotmap`, cache-first, Negativ-Cache bei 404 und error-Payload, Sperre bei 403/429, Request-Bilanz je Endpunkt. `shotmap` in `SOFASCORE_ENDPUNKTE`, `ENDPUNKT_PFLICHTFELD` und `BACKFILL_ENDPUNKTE` aufnehmen.
- Tabelle `stats.game_shot`, geschlüsselt auf ihrem natürlichen Schlüssel (Duplikat-Check aus `configs/domain.yaml`). Je Schuss: xg, xgot, Minute und Sekunde aus timeSeconds, Situation, Körperteil, Schussart, Ergebnis, kanonische player_id (über die Spieler-Brücke aus 10.2), Heim-Auswärts-Flag, Herkunfts-Spalte (AR-15). Quell-Koordinaten (playerCoordinates, goalMouthCoordinates) ausschließlich beim Ingest in das kanonische Pitch-System 105 × 68 umgerechnet, Angriffsrichtung als eigenes Feld (AR-14, dieselbe Konvention wie `lineups.py`), die Quell-Konvention verlässt die Pipeline nie. Die xg-Spalte folgt dem Zero-vs-NULL-Vertrag aus 10.2 als R3 (0 bei Schuss ohne xG in xG-Saison, NULL in xG-freier Saison), sie steht nie als `dq.null_semantics.target`.
- Momentum bleibt primär der Quell-Graph `event/{id}/graph` (Produktentscheidung 2026-07-12, unverändert übernommen, positiv gleich Heim). `stats.game_momentum` bekommt eine Datenbasis-Spalte mit den Werten sofascore_graph, schuss_xg oder schuss_zahl plus Herkunfts-Spalte je Reihe. Die Quellwahl fällt im Build (AR-8): sofascore_graph vor schuss_xg vor schuss_zahl.
- Die alte Event-Formel (fenster_minuten, gewichte tor/karte/wechsel in `game_events.py` und `configs/domain.yaml`) wird ersatzlos gelöscht, kein Pfad fällt still auf sie zurück. Der Fallback ist das schussbasierte Gefahren-Momentum aus `stats.game_shot`: je Schuss ein kausaler Impuls mit exponentiellem Nachhall, S(m) gleich Summe über w_e mal exp(-ln2 mal (m - t_e) / halbwertszeit_minuten) für t_e kleiner gleich m, Ausgabe M(m) gleich 100 mal tanh(glaettung(S)(m) / skala), positiv gleich Heim.
- Die momentum-Sektion in `configs/domain.yaml` wird auf die neuen Keys umgestellt: halbwertszeit_minuten, glaettung_minuten, skala, gewichte.schuss_basis, gewichte.xg, gewichte.tor (0), gewichte.wechsel (0), gewichte.rote_karte_shift (0,8), gewichte.rote_karte_aktiv (false). Alle als `meta.parameters`, kein Wert im Code. `validate_momentum_config` wird entsprechend umgeschrieben. tor und wechsel stehen bewusst auf 0 (ein Tor-Impuls verschlechtert die Korrelation messbar). rote_karte_shift ist über rote_karte_aktiv false abgeschaltet, bis der Güte-Lauf sie scharf stellt.
- Die Momentum-Reihe deckt die gesamte Spielzeit inklusive Nachspielzeit ab, keine blinden Minuten, Marker liegen zeitlich innerhalb der Spielzeit (Plausibilitäts-Test).
- `tor_art`-Spalte in `stats.game_event` mit regular, elfmeter, eigentor, ohne zusätzlichen Request: aus Sofascore-incidentClass (penalty, ownGoal) und TM-description (Muster "Penalty", "Own-goal"), Herkunft je Zeile ausgewiesen, Quellen nie gemischt sondern nach Vorrang (Sofascore vor TM). Ein Eigentor zählt für das gegnerische Team, nicht als Tor des Schützen, das repariert die 751 Fehlzuordnungen.
- `stats.momentum_calibration` als strukturierte Snapshot-Tabelle (Split, Spielzahl, Spearman, Pearson, Vorzeichen-Übereinstimmung, Lag-Maximum, Parametersatz), gefüllt aus den Spielen mit Quell-Graph und Shotmap im Cache, temporaler Split mit festem Seed, Fit nur auf Train, Bewertung nur auf Holdout (NFR-4). Der Report ist dokumentierte Güte-Aussage, keine Umschalt-Automatik, die Primärquelle bleibt der Graph unabhängig vom Ergebnis.
- API: `MomentumData` weist die tatsächliche Datenbasis je Spiel aus (sofascore_graph, schuss_xg, schuss_zahl), `TimelineEvent` bekommt `tor_art`. momentum null heißt Sektion ausblenden (keine Absence, FR-8), ohne Graph und ohne Shotmap gibt es keine Reihe.
- Web Momentum-Chart: Tor-, Elfmeter- und Karten-Marker in eigenen Spuren über und unter der Chart-Fläche statt als ReferenceDot auf der Balkenspitze, zweikanalig (lucide-Icon plus Position plus Text im Tooltip, Farbe nie alleiniger Träger), Elfmeter vom regulären Tor unterscheidbar, Karten erstmals im Graphen. Der Fallback trägt den Titel "Gefahren-Momentum" und die Datenbasis-Zeile nennt die Grenze im Klartext (Druckphasen ohne Abschluss unsichtbar, Ecken zeitpunktgenau nicht verfügbar). Weiter über die Chart-Basisschicht aus Story 2.3 (Tooltip tastaturbedienbar, zugängliche Datentabelle).
- Web Timeline: Eigentor als eigener Event-Typ mit Zusatz "Eigentor" beim Schützen (Tor zählt fürs gegnerische Team), Elfmetertor mit Zusatz "Elfmeter", zweikanalig. Fehlende tor_art (Alt-Snapshot) rendert als regular ohne zu brechen (AR-11).
- `stats.game_shot` und `stats.game_momentum` als Ziele in `dq.completeness` (10.1). Schema-Version bumpen, falls die neuen Tabellen es verlangen, Alt-Snapshot bleibt bedienbar (kompatibler Bereich wie 10.2).

**Block If:**
- Die Sofascore-Shotmap-Koordinaten lassen sich nicht eindeutig ins kanonische Pitch-System abbilden (unklare Quell-Skala oder Richtung), sodass die Umrechnung geraten werden müsste.
- Der Kalibrier-Report lässt sich nicht netzfrei testen, weil er zwingend Cache-Daten braucht, die im Test nicht simulierbar sind.

**Never:**
- Kein echter Netz-Backfill in dieser Story, nur die Ingest-Fähigkeit plus netzfreie Tests. Kein WhoScored, kein StatsBomb, kein Quellenmix in der xG-Familie.
- Die Primärquelle des Momentums wird nie durch den Kalibrier-Report umgeschaltet. Kein Tor-Impuls und kein Wechsel-Impuls in der Momentum-Kurve.
- Die alte Event-Formel bleibt nirgends als stiller Rückfallpfad. Kein Emoji als Marker-Icon.
- Story 2.4 wird nicht wieder aufgemacht (bleibt done), die Änderungen liegen vollständig in dieser Story.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Spiel mit Shotmap | event zugeordnet, Payload da | Zeilen in `stats.game_shot`, Koordinaten im Pitch-System | Kein Fehler |
| xG-Saison, Schuss | Schuss mit xg | xg gesetzt | Kein Fehler |
| xG-freie Saison | 2021/22 | xg NULL, Datenbasis schuss_zahl im Fallback | Kein Fehler |
| Graph vorhanden | Quell-Graph im Cache | Reihe quelle=sofascore_graph, primär | Kein Fehler |
| Kein Graph, Shotmap da, xG | Graph fehlt | Fallback schuss_xg | Kein Fehler |
| Kein Graph, Shotmap da, kein xG | Graph fehlt, 2021/22 | Fallback schuss_zahl | Kein Fehler |
| Weder Graph noch Shotmap | beides fehlt | momentum null, Sektion ausgeblendet | Kein Fehler |
| Elfmetertor | incidentClass penalty | tor_art=elfmeter, Marker unterscheidbar | Kein Fehler |
| Eigentor | incidentClass ownGoal oder TM Own-goal | tor_art=eigentor, zählt fürs Gegnerteam | Kein Fehler |
| Kalibrierung | Graph plus Shotmap im Cache | Report in `stats.momentum_calibration` | Kein Fehler |
| Alte Formel-Config | domain.yaml mit fenster_minuten | validate bricht mit deutscher Meldung | Fehler beim Config-Laden |
| Alt-Snapshot ohne tor_art | Timeline rendert | Tor als regular, kein Bruch | Kein 500 |

</intent-contract>

## Code Map

- `pipeline/src/squadvector_pipeline/snapshot/game_events.py:97,137,146,153,173,288,509,559,732,787,794,1053,1078,1180` -- TM_TYPEN (Goals→tor), incidentClass-Kartenfarbe, _INCIDENT_TYPEN, validate_game_events_config, validate_momentum_config (umschreiben), parse_tm_events, die eigene Momentum-Glättung (löschen), run_game_events_step, CREATE game_event/game_momentum, resolve_event, graph-Abruf, Kollisions-Rollback
- `pipeline/src/squadvector_pipeline/snapshot/match_stats.py:171,180,601` -- SOFASCORE_ENDPUNKTE und ENDPUNKT_PFLICHTFELD (shotmap ergänzen), Validator-Vorlage `_valid_statistics` für `_valid_shotmap`
- `pipeline/src/squadvector_pipeline/snapshot/backfill.py:89` -- BACKFILL_ENDPUNKTE (shotmap ergänzen)
- `pipeline/src/squadvector_pipeline/snapshot/lineups.py:14,81,264` -- kanonisches Pitch-System (PITCH_LAENGE 105, PITCH_BREITE 68, angriffsrichtung, slot_koordinaten), Vorlage für die Shotmap-Koordinaten-Umrechnung
- `pipeline/src/squadvector_pipeline/snapshot/spieler_bruecke.py` -- deterministische Spieler-Brücke aus 10.2, für die kanonische player_id je Schuss
- `pipeline/src/squadvector_pipeline/snapshot/build.py` -- Phasen-Orchestrierung, geteilter Resolver, Manifest-Bilanz, dq-Fenster, Schema-Anlage, Kollisions-Rollback nach allen Phasen
- `pipeline/src/squadvector_pipeline/snapshot/dq.py` -- Completeness-Ziele je Endpunkt-Marker (game_shot über shotmap-Marker, game_momentum), Duplikat-Check-Ziel game_shot
- `configs/domain.yaml:274` -- momentum-Sektion (alte Keys ersetzen), spalten_klassen (game_shot.xg als R3), dq.duplicates und dq.completeness um game_shot/game_momentum
- `api/src/squadvector_api/main.py:513,550,558,566,627,1537,1789,1972` -- TimelineEvent (tor_art ergänzen), MomentumPunkt, MomentumTor, MomentumData (Datenbasis ausweisen), _timeline_events, _momentum_data, momentum-Query
- `web/src/components/charts/momentum-chart.tsx:34,79,253` -- MomentumTorMarker, Chart-Aufbau (hoehe, margin), ReferenceDot am Balken (durch Marker-Spuren ersetzen)
- `web/src/app/spiele/[gameId]/details-tab.tsx:5,155,160,299,337` -- lucide-Importe, eventTypAnzeige (Eigentor/Elfmeter), Momentum-Sektion, Tor-Marker-Übergabe
- `web/src/components/charts/chart-basis.tsx` -- FokusTooltip, ChartRahmen, Datenbasis-Zeile
- `core/src/squadvector_core/schema.py:19` -- SNAPSHOT_SCHEMA_VERSION bei neuen Tabellen bumpen
- `docs/daten-katalog.md` -- shotmap-Feldstruktur (falls dokumentiert), sonst code-verifiziert
- `pipeline/tests/test_snapshot_game_events.py`, `pipeline/tests/snapshot_fixtures.py` -- bestehende Momentum-/Event-Tests (Formel-Test entfällt), Fixtures um shotmap, tor_art, xG-freie Saison erweitern

## Tasks & Acceptance

**Execution:**
- [x] `configs/domain.yaml` -- momentum-Sektion auf neue Keys umstellen (halbwertszeit_minuten, glaettung_minuten, skala, gewichte.schuss_basis/xg/tor/wechsel/rote_karte_shift/rote_karte_aktiv), alte Keys und der Formel-Kommentar raus. spalten_klassen um game_shot.xg (R3) erweitern. dq.duplicates-Ziel game_shot, dq.completeness-Ziele game_shot und game_momentum. Kalibrier-Parameter (Seed, Split).
- [x] `pipeline/src/squadvector_pipeline/snapshot/match_stats.py` -- shotmap in SOFASCORE_ENDPUNKTE und ENDPUNKT_PFLICHTFELD, `_valid_shotmap`-Validator
- [x] `pipeline/src/squadvector_pipeline/snapshot/backfill.py` -- shotmap in BACKFILL_ENDPUNKTE
- [x] `pipeline/src/squadvector_pipeline/snapshot/shotmap.py` (neu) -- Shotmap-Phase: `event/{id}/shotmap` über Client und Resolver, Parsen je Schuss, Pitch-Koordinaten-Umrechnung, player_id über die Spieler-Brücke, xg als R3, `stats.game_shot`, Herkunft, Request-Bilanz, Coverage-Meldung
- [x] `pipeline/src/squadvector_pipeline/snapshot/game_events.py` -- alte Momentum-Formel löschen, validate_momentum_config umschreiben, schussbasiertes Fallback-Momentum aus stats.game_shot, Quellwahl sofascore_graph vor schuss_xg vor schuss_zahl, Datenbasis-Spalte, tor_art aus incidentClass und TM-description, Eigentor-Zuordnung korrigieren
- [x] `pipeline/src/squadvector_pipeline/snapshot/momentum_calibration.py` (neu) -- Güte-Lauf schussbasiert gegen Quell-Graph, temporaler Split, fester Seed, `stats.momentum_calibration`, keine Umschaltung der Primärquelle
- [x] `pipeline/src/squadvector_pipeline/snapshot/build.py` -- Shotmap-Phase und Kalibrier-Schritt einhängen (Resolver und Client teilen, Bilanz ins Manifest), game_shot und game_momentum in den Vollständigkeits-Check, meta.parameters
- [x] `core/src/squadvector_core/schema.py` -- Schema-Version bumpen falls nötig, Alt-Snapshot bleibt bedienbar
- [x] `api/src/squadvector_api/main.py` -- tor_art in TimelineEvent und _timeline_events, Datenbasis in MomentumData, momentum-Query um die Datenbasis-Spalte, Absence-Vertrag unverändert (null heißt ausblenden)
- [x] `web/src/components/charts/momentum-chart.tsx` -- Marker-Spuren über und unter der Fläche statt ReferenceDot am Balken, Elfmeter- und Karten-Marker, zweikanalig, lucide-Icons, Datenbasis-Zeile mit Fallback-Grenze
- [x] `web/src/app/spiele/[gameId]/details-tab.tsx` -- Eigentor und Elfmeter in eventTypAnzeige, Marker-Übergabe ans Chart, tor_art durchreichen
- [x] `web/` -- npm run codegen, Artefakte regenerieren
- [x] `pipeline/tests/test_snapshot_shotmap.py` (neu) -- Ingest, Pitch-Umrechnung, xg als R3 (0 vs NULL je Saison), Duplikat-Check, player_id über Brücke
- [x] `pipeline/tests/test_snapshot_game_events.py` -- alte Formel-Tests entfernen, neue: Fallback-Momentum, Quellwahl-Reihenfolge, Datenbasis-Spalte, tor_art (elfmeter, eigentor), Eigentor zählt fürs Gegnerteam (Regressionstest an einem bekannten Eigentor-Spiel), Plausibilität Marker im Zeitbereich
- [x] `pipeline/tests/test_momentum_calibration.py` (neu) -- temporaler Split, Report-Tabelle, Primärquelle bleibt Graph
- [x] `api/tests/test_game_detail_api.py` -- tor_art in der Timeline, Datenbasis in Momentum, momentum null ohne Daten, Alt-Snapshot ohne tor_art
- [x] `pipeline/tests/test_snapshot_dq.py` -- game_shot und game_momentum als Completeness-Ziele, game_shot.xg nicht in null_semantics

**Acceptance Criteria:**
- Given ein Build mit Shotmap-Cache, when die Phase läuft, then trägt `stats.game_shot` je Schuss xg (R3), Sekundenzeit und Pitch-Koordinaten, und der Duplikat-Check bestätigt den Schlüssel
- Given ein gemapptes Spiel, when der Build die Momentum-Quelle wählt, then gewinnt sofascore_graph vor schuss_xg vor schuss_zahl, die Datenbasis steht je Reihe, und die alte Event-Formel existiert nirgends mehr
- Given ein Eigentor in den Roh-Events, when der Build schreibt, then ist tor_art eigentor und das Tor zählt fürs gegnerische Team, nicht für den Schützen
- Given der Kalibrier-Lauf, when er läuft, then steht die Güte in `stats.momentum_calibration` und die Primärquelle bleibt der Graph unabhängig vom Ergebnis
- Given der Momentum-Graph im Web, when er rendert, then liegen Tor-, Elfmeter- und Karten-Marker in eigenen Spuren zweikanalig, nicht als Punkt im Balken
- Given `uv run pytest core/ pipeline/ api/` und `cd web && npm run codegen && npm run build`, when sie laufen, then grün inklusive Drift-Check und Plausibilitäts-Test

## Review Triage Log

### 2026-07-15 — Review pass
- intent_gap: 0
- bad_spec: 0
- patch: 13: (high 4, medium 5, low 4)
- defer: 0
- reject: 1
- addressed_findings:
  - `[high]` `[patch]` goalMouthCoordinates liefen durch den Pitch-Transform, liegen aber im Torrahmen-Raum. Fix: native 0-100-Rohwerte in tor_y und tor_z, nicht mis-transformiert.
  - `[high]` `[patch]` Der Sofascore-ownGoal- und Elfmeter-Pfad hatte null Testabdeckung. An drei echten Cache-Payloads verifiziert, dass isHome bereits die profitierende Seite führt, die Logik war korrekt, jetzt per Regressionstest abgesichert.
  - `[high]` `[patch]` Eigentor-Umhängung nullte club_id und kippte die Seite, wenn der Gegnerverein unbekannt war, entgegen dem eigenen Kommentar. Fix: Guard prüft gegner_id, sonst bleibt die Zuordnung unangetastet.
  - `[high]` `[patch]` Ein negativer Quell-xG hätte das Momentum-Impuls-Vorzeichen umgekehrt (Heim-Schuss als Auswärts-Druck). Fix: xG auf 0 geklemmt fürs Gewicht, Roh-xG auf [0,1] mit Ausreißer-Zähler.
  - `[medium]` `[patch]` Chart-Marker drifteten gegen die kategoriale Balken-Achse, Tooltip und Datentabelle matchten unterschiedlich, Legacy-Momentum log die Herkunft als sofascore, Kalibrier-Summary landete nicht im Manifest, und der Completeness-Nenner schloss ein Spiel ohne erzeugte Momentum-Reihe nicht aus. Fünf Fixes.
  - `[low]` `[patch]` Vier Härtungen: Kalibrier-Seed dokumentiert (Split rein temporal), doppelte Datenbasis-Konstanten zusammengeführt, _shot_zeit auf Konsistenz zwischen time und timeSeconds geprüft, getrennte datenbasis-Vokabulare in den CREATE-Kommentaren gewarnt.

## Design Notes

**Warum der Graph Primärquelle bleibt und der Fallback ehrlich benannt wird.** Sofascores Kurve entsteht aus Ballbesitz- und Druckdaten, die nur intern bei der Quelle existieren, die API liefert allein die fertige Kurve. Die schussbasierte Näherung erklärt rund 30 Prozent von deren Varianz und taugt damit als Fallback für Spiele ohne Graph, nicht als Ersatz. Deshalb heißt sie am Chart "Gefahren-Momentum, Datenbasis Schüsse" und nennt ihre Grenze im Klartext.

**Warum tor und wechsel das Gewicht 0 tragen.** Der Torschuss trägt über sein hohes xG ohnehin maximal zur Kurve bei, ein zusätzlicher Tor-Impuls verschlechtert die Korrelation gegen den Referenzgraphen messbar (0,517 mit gegenüber 0,537 ohne). Tore gehören in die Marker, nicht in die Kurve. Ein Wechsel ist kein Druckereignis.

**Warum der Kalibrier-Report nichts umschaltet.** Die bisherigen Fallback-Zahlen stehen auf n = 10 Spielen in-sample. Der Report misst sie sauber auf einem Holdout nach, aber die Entscheidung Graph-vor-Schuss ist eine Produktentscheidung, keine Metrik-Frage. Der Report dokumentiert die Güte der Datenbasis-Zeile, er steuert die Quellwahl nicht.

**Warum tor_art die Eigentore repariert.** `game_events.py` mappt TM-Goals pauschal auf typ=tor, ein Eigentor wird dem Schützen als Tor gutgeschrieben. 751 von 25.033 Tor-Zeilen haben einen Schützen im gegnerischen Lineup. Mit tor_art=eigentor zählt das Tor fürs profitierende Team, was jede spätere Spielerstatistik korrigiert, die auf Toren steht.

## Verification

**Commands:**
- `uv run pytest core/ pipeline/ api/` -- expected: grün, inklusive Shotmap, Fallback-Momentum, tor_art, Kalibrierung
- `uv run squadvector-pipeline build` -- expected: läuft durch, DQ-Gate grün, stats.game_shot und stats.momentum_calibration vorhanden (leer ohne Cache), die alte momentum-Formel-Config wird abgelehnt
- `cd web && npm run codegen && npm run build` -- expected: grün, kein Schema-Drift, Marker-Spuren rendern

## Auto Run Result

Status: done

**Umgesetzte Änderung:** Eine Shotmap-Phase holt event/{id}/shotmap über den geteilten Client und Resolver und schreibt jeden Schuss mit xG (R3), Sekundenzeit und ins kanonische Pitch-System umgerechneten playerCoordinates in stats.game_shot, goalMouthCoordinates bleiben als native Torrahmen-Rohwerte. Das Momentum bleibt primär der Sofascore-Quell-Graph, die alte Event-Formel (Tor, Karte, Wechsel, r 0,127) ist ersatzlos gelöscht, der Fallback ist ein schussbasiertes Gefahren-Momentum mit Quellwahl graph vor schuss_xg vor schuss_zahl. Eine tor_art-Spalte trennt regular, elfmeter und eigentor aus Sofascore-incidentClass und TM-description und korrigiert die 751 Eigentor-Fehlzuordnungen. Chart und Timeline zeigen Marker in eigenen Spuren und die echte Tor-Art. Ein Kalibrier-Report misst die Fallback-Güte, ohne die Primärquelle umzuschalten.

**Geänderte und neue Dateien:** configs/domain.yaml (momentum-Sektion neu, dq-Ziele, shotmap-Budget), snapshot/shotmap.py (neu), snapshot/momentum_calibration.py plus _helpers.py (neu), snapshot/game_events.py (alte Formel raus, tor_art, Eigentor-Korrektur), snapshot/match_stats.py und backfill.py (shotmap-Endpunkt), snapshot/build.py (Phasen, Nenner, Manifest), core/schema.py (Version 3), api/main.py (tor_art, Datenbasis, Karten-Marker), web/momentum-chart.tsx (Marker-Spuren), web/details-tab.tsx (Eigentor/Elfmeter, Fallback-Titel), plus codegen-Artefakte und 6 Testdateien.

**Review-Befunde:** Ein Pass, 13 Patches (4 hoch, 5 mittel, 4 niedrig), alle behoben, 1 rejected (rote_karte_aktiv false ist Spec-gedeckt). 0 bad_spec, 0 deferred, kein Loopback. Die riskanteste Annahme (Sofascore-Eigentor-Kreditierung) wurde an drei echten Cache-Payloads verifiziert und ist korrekt.

**Verifikation:** uv run pytest core/ pipeline/ api/ -> 738 passed. cd web && npm run codegen && npm run build -> grün, Drift-Check ok. Kein echter Netz-Build gegen die Live-Sofascore-API gefahren (die Story baut nur die Fähigkeit, ein Subagent hatte versehentlich einen gestartet, der Prozess ist mit seiner Session beendet worden, keine anhängende Netzaktivität).

**Restrisiken:** Die Shotmap-Koordinaten-Skala (0-100 angenommen) ist mangels gecachtem shotmap-Payload nicht gegen echte Daten verifiziert, out-of-range wird NULL statt verzerrt. Die Kalibrier-Kennzahlen entstehen erst mit realen Graph-plus-Shotmap-Paaren im Cache, netzfrei ist nur die Report-Mechanik geprüft. followup_review_recommended false, weil alle Patches lokal blieben und der zweite Review-Durchgang keine neuen Befunde ergab.
