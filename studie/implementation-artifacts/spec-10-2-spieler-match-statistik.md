---
title: 'Story 10.2: Spieler-Match-Statistik aus Sofascore-lineups mit deterministischer ID-Brücke'
type: 'feature'
created: '2026-07-15'
status: 'done'
baseline_revision: '4c763be5714d32d7fd40fd10143806f91acb7021'
review_loop_iteration: 0
final_revision: 'd6c70b02c63fa57b5e40f913697c402c1664c5b9'
followup_review_recommended: false
context:
  - '{project-root}/studie/implementation-artifacts/epic-10-context.md'
warnings: [oversized, multiple-goals]
---

<intent-contract>

## Intent

**Problem:** Der Snapshot hat keine einzige Spieler-Match-Statistik. Epic 4 (SV-Rating) und die Spielerfotos (10.4) setzen sie voraus, aber `stats.game_lineup` (aus Transfermarkt) trägt nur Position, Nummer und Koordinaten, keine Zähler, kein Rating, keine Sofascore-Spieler-ID. Der Sofascore-lineups-Endpunkt liefert all das in einem Payload je Spiel, wird aber nie abgerufen.

**Approach:** Eine neue Lineup-Statistik-Phase holt `event/{id}/lineups` über den in 10.1 gehärteten Client und den geteilten `EventResolver` (ein Request je Spiel, cache-first, Negativ-Cache, Sperre, Bilanz), schreibt `stats.player_match_stats` an die kanonische player_id gebrückt, trennt das Sofascore-Rating physisch nach `stats.player_match_rating_ref` und legt das 8er-Positionsgruppen-Enum, die Pool-Definitionen und den Zero-vs-NULL-Vertrag als einzige Quelle in `configs/domain.yaml` an. Die ID-Brücke läuft rein deterministisch über reep-`key_sofascore` und den Trikotnummern-Join, Konflikte gehen in die bestehende Prüf-Queue. Feature-Views entstehen als benannte Views mit einer Leakage-Sperre, die finale Feature-Auswahl je Position bleibt Epic 4.

## Boundaries & Constraints

**Always:**
- Neue Lineup-Statistik-Phase über den bestehenden `_SofascoreClient` und den geteilten `EventResolver` aus 10.1 (`zugeordnet(game_id).event_id` liefert die aufgelöste event-id ohne Neu-Fuzzing). Ein Request je Spiel auf `event/{id}/lineups`, mit neuem Validator `_valid_lineups`, cache-first, 404 negativ cachen, Sperre bei 403/429, Request-Bilanz je Endpunkt ins Manifest, Coverage-Meldung über den Inventur-Pfad. `lineups` steht bereits in `SOFASCORE_ENDPUNKTE` und `cache.strip_fields`, der `missingPlayers`-Strip greift beim Cache-Write (10.1).
- Tabelle `stats.player_match_stats`, geschlüsselt über kanonische game_id und player_id (Transfermarkt-Anker, AR-5), eine Zeile je Spieler und Spiel, mit allen gelieferten Ereigniszählern, Messgrößen und der xG-Familie. Herkunfts-Spalte je Zeile (Quelle, Endpunkt, Abrufzeitpunkt, AR-15). Positionsgruppe je Zeile nach dem 8er-Enum. Eine Datenbasis-Spalte kennzeichnet mit-xG oder ohne-xG (2021/22 trägt kein xG). Ein Flag markiert Zeilen unter der Rating-Minuten-Schwelle. Duplikat-Check auf `(game_id, player_id)` in `configs/domain.yaml`.
- Das Sofascore-Rating landet ausschließlich in `stats.player_match_rating_ref`, physisch getrennt und in keiner Feature-View referenzierbar. Kostet null zusätzliche Requests (selbes Payload). Ein Test bricht den Build, sobald eine Feature-View eine Spalte daraus joint. Die Begründung steht in den Design Notes (Sofascores Verteidiger-Rating hängt am Gegentor).
- ID-Brücke rein deterministisch, zwei Wege: reep `key_sofascore` (Ingest-Select in `mapping/ingest.py:553` von 6 Spalten erweitern, `map_reep`-Brücke in `engine.py` analog zu `key_transfermarkt`) und der Join über `(game_id, heim, nummer)` gegen `stats.game_lineup`. Übereinstimmung oder genau ein Weg liefert einen Treffer, die Zeile vermerkt den Weg. Kein Fuzzy-Fallback auf diesem Pfad. Widersprechen sich die Wege oder ist eine Nummer in derselben Aufstellung doppelt, geht der Fall als unsicherer Kandidat in die Prüf-Queue (`meta.mapping_queue`, Nutzer-Store `mapping_decisions`, AR-6), die Statistik-Zeile bleibt bis zur Entscheidung unmatched. Ein Spieler ohne `key_sofascore` und ohne Trikotnummer bleibt unmatched, seine Zeile wird verworfen, der Mapping-Report weist den Anteil aus.
- Zero-vs-NULL-Vertrag als Spalten-Klassifikation genau einmal in `configs/domain.yaml`, ausgeflossen als `meta.parameters` (AR-13, AR-17 neue Fassung): R1 Ereigniszähler fehlt heißt 0, R2 Messgrößen fehlt heißt NULL, R3 xG-Familie ist 0 bei keinem Schuss in xG-Saison und NULL in xG-freier Saison. Keine R1-Spalte steht je als `target` in `dq.null_semantics`, ein pytest erzwingt die leere Schnittmenge. Ein zweiter pytest bricht, sobald eine Spalte ohne Klassen-Zuordnung auftaucht.
- Feature-Views je Positionsgruppe als benannte Views im ml-Namensraum, Herkunfts-Spalte je Zeile, News nicht referenzierbar, xG-Quellen nie gemischt (Filter über die Datenbasis-Spalte, ausgeschlossene Saisons im Feature-Report ausgewiesen). Ein Test bricht den Build, wenn eine View eine Spalte aus `stats.player_match_rating_ref` oder eine Ergebnisgröße von der Sperrliste (Gegentore, Tordifferenz, Endstand und Ableitungen) referenziert. Pool-Definitionen (Liga × Saison × Positionsgruppe) genau einmal in `configs/domain.yaml`.
- Geburtsdatum-Bug in `_ensure_date` (`mapping/ingest.py:275`) beheben: das per `try_parse_dates` erzeugte Datetime wird heute über `cast(Utf8)` zu `"1987-06-24 00:00:00.000000"` und `str.to_date(format="%Y-%m-%d")` zu NULL zerlegt. Danach ist `date_of_birth` für die Spieler gefüllt, für die die Quelle es trägt (heute 0 von 7.989). `height_in_cm` und `foot` zusätzlich in den TM-Select, als Soft-Facts im core-Namensraum, jeder Wert außerhalb der Coverage bleibt NULL. Der Mapping-Report weist die Match-Rate vor und nach dem Fix aus.
- `SNAPSHOT_SCHEMA_VERSION` (`core/schema.py:19`) bumpen. Ein Alt-Snapshot ohne die neuen Tabellen wird bei inkompatibler Version definiert verweigert (deutscher Klartext), bei kompatibler Version liefert die API eine typisierte Absenz `not_covered` statt 500 oder 0-Werten. Der Beispiel-Snapshot aus Story 2.6 bleibt Fixture, bis ein Build ihn neu erzeugt.
- Der Vollständigkeits-Check aus 10.1 nimmt `stats.player_match_stats` als weiteres Ziel auf (Abdeckung gegen die beendeten Spiele im Fenster, Schwelle aus `configs/domain.yaml`).

**Block If:**
- Der Feature-View-Mechanismus lässt sich nicht so bauen, dass die Leakage-Sperr-Tests die referenzierten Spalten statisch prüfen können (etwa weil DuckDB-Views die Spaltenherkunft nicht preisgeben).
- Der Schema-Versions-Bump bricht die Aktivierung oder den Seed-Import auf eine Weise, die nur durch Änderung des Kontrakts in `core` lösbar wäre.

**Never:**
- Kein echter Netz-Backfill gegen lineups in dieser Story, nur die Ingest-Fähigkeit plus die netzfreien Tests. Kein neuer Sofascore-Endpunkt außer `lineups`.
- Kein Fuzzy-Fallback für die Spieler-ID-Brücke. Keine stille Auflösung eines Weg-Konflikts.
- Keine finale Rating-Feature-Auswahl je Position (das ist Epic 4). Keine Rating-Berechnung. Kein Spieler-API-Endpunkt (Epic 3).
- Keine Ergebnisinformation und keine rating_ref-Spalte in irgendeiner Feature-View. Keine Gesundheitsdaten im Rohbestand.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Spiel mit Lineup | event zugeordnet, Payload da | Eine Zeile je Spieler in `stats.player_match_stats`, Rating in `rating_ref` | Kein Fehler |
| Beide Brücken einig | key_sofascore und Nummern-Join gleich | Zeile auto-gemappt, Weg vermerkt | Kein Fehler |
| Nur ein Weg | nur key_sofascore ODER nur Nummer | Treffer, Weg vermerkt | Kein Fehler |
| Wege uneinig | verschiedene player_ids | Prüf-Queue, Zeile bleibt unmatched | Kein Fehler |
| Nummer doppelt | zwei Spieler, gleiche Nummer | Prüf-Queue, beide unmatched | Kein Fehler |
| Kein Schlüssel | ohne key_sofascore und ohne Nummer | Zeile verworfen, Anteil im Report | Kein Fehler |
| xG-freie Saison | 2021/22 | xG-Familie NULL, Datenbasis ohne-xG | Kein Fehler |
| R1 fehlt | totalPass fehlt im Payload | Wert 0 | Kein Fehler |
| R2 fehlt | kilometersCovered fehlt | Wert NULL | Kein Fehler |
| Kurzeinsatz | minutesPlayed unter Schwelle | Zeile vollständig, Flag gesetzt | Kein Fehler |
| Kein Payload | 404 der Quelle | Zeile fehlt, Vollständigkeits-Check misst Lücke | Kein Fehler |
| Feature-View mit rating_ref | View joint rating_ref | Build bricht mit Testfehler | Test rot |
| Geburtsdatum | reep und TM tragen Datum | `date_of_birth` gefüllt statt NULL | Kein Fehler |
| Alt-Snapshot | ohne die neuen Tabellen | Schema-Version verweigert oder Absenz not_covered | Kein 500 |

</intent-contract>

## Code Map

- `pipeline/src/squadvector_pipeline/snapshot/match_stats.py:171,188,601,715,880,932,1371` -- `SOFASCORE_ENDPUNKTE` (lineups gelistet), `endpunkt_name`, `_valid_statistics` als Validator-Vorlage, `resolve_event`, `BILANZ_KEYS`, `client.endpunkte`, `client.get`-Aufrufmuster
- `pipeline/src/squadvector_pipeline/snapshot/zuordnung.py:227` -- `zugeordnet(game_id)` liefert die aufgelöste event-id ohne Fuzzing, das ist der Zugriff der Lineup-Phase
- `pipeline/src/squadvector_pipeline/snapshot/lineups.py:70,606,623` -- `stats.game_lineup` (Spalten heim, typ startelf/bank, nummer, position_label, player_id ist TM-ID), `run_lineups_step`, CREATE. Vorbild für den neuen Phasen-Aufbau, Join-Partner für die Trikotnummer
- `pipeline/src/squadvector_pipeline/snapshot/build.py:339,808,925,933,950,952,685` -- Schema-Anlage (core/stats/ml/meta, ml ist leer), Orchestrierung der `run_*_step`, ein Resolver für alle Phasen, `_phasen_bilanz` ins Manifest. Hier hängt die neue Phase plus der Feature-View-Schritt ein
- `pipeline/src/squadvector_pipeline/mapping/ingest.py:275,339,548,553` -- `_ensure_date` (Geburtsdatum-Bug), TM-date-Cast, `load_reep_players`, der 6-Spalten-Select von people.csv (key_sofascore fehlt)
- `pipeline/src/squadvector_pipeline/mapping/engine.py:290,402,415,422` -- `apply_decisions` (Prüf-Queue überstimmt), `map_reep_players` (key_transfermarkt-Brücke, Vorlage für key_sofascore), `core.source_map_player`-Zeilen
- `pipeline/src/squadvector_pipeline/mapping/report.py:410,434,455` -- `meta.mapping_report`, `meta.mapping_sample`, `meta.mapping_queue` (12 Spalten). Der neue Spieler-Brücken-Anteil meldet hier
- `pipeline/src/squadvector_pipeline/mapping/run.py:45` -- `read_latest_decisions` liest die Prüf-Queue read-only zurück (AR-6)
- `core/src/squadvector_core/userstore.py:67,181` -- `mapping_decisions` (append-only, sqlite), `insert_decision`. Die API ist einziger Schreiber
- `core/src/squadvector_core/schema.py:19,193` -- `SNAPSHOT_SCHEMA_VERSION` gleich 1 (bumpen), Verweigerung älterer Versionen
- `api/src/squadvector_api/main.py:135,146,218,226,307` -- `Absence` (Enum not_covered/source_failed), source_failed vs. fehlender Bestand. Kein Spieler-Endpunkt, bleibt so
- `configs/domain.yaml:35,173,229,244` -- `mapping.fuzzy.review` (0.80), dq-Sektion, `dq.null_semantics` (Zero-vs-NULL-Präzedenz), `dq.completeness` aus 10.1. Neue Sektionen positionsgruppen, pools, spalten_klassen
- `docs/daten-katalog.md:1255-1294` -- lineups-Feldstruktur (player.id, position G/D/M/F, shirtNumber, substitute, statistics-Keys, rating), code-verifiziert
- `pipeline/tests/snapshot_fixtures.py` -- netzfreie Fixtures, `domain_yaml`, Roh-Bestand. Braucht lineups-Fixture plus reep-key_sofascore

## Tasks & Acceptance

**Execution:**
- [x] `configs/domain.yaml` -- Neue Sektionen: `positionsgruppen` (8er-Enum TW/IV/AV/DM/ZM/OM/FL/ST plus Zuordnungsregel aus Sofascore-Position und position_label), `pools` (Liga × Saison × Positionsgruppe), `spalten_klassen` (R1 Ereigniszähler, R2 Messgrößen, R3 xG-Familie, je Spalte genau eine Klasse). `rating.min_minutes: 20`. Duplikat-Check-Ziel `stats.player_match_stats (game_id, player_id)`, Completeness-Ziel `stats.player_match_stats`. Feature-Sperrliste (Gegentore, Tordifferenz, Endstand und Ableitungen).
- [x] `pipeline/src/squadvector_pipeline/snapshot/player_stats.py` (neu) -- Lineup-Statistik-Phase: `event/{id}/lineups` über Client und Resolver, `_valid_lineups`, Parsen je Spieler (Zähler, Messgrößen, xG-Familie, Rating separat, Position, Nummer, Startelf/Bank, minutesPlayed), Zero-vs-NULL nach Klassifikation, Datenbasis-Spalte, Kurzeinsatz-Flag, Herkunfts-Spalte. Schreibt `stats.player_match_stats` und `stats.player_match_rating_ref`. Request-Bilanz und Coverage-Meldung wie die anderen Sofascore-Phasen.
- [x] `pipeline/src/squadvector_pipeline/snapshot/spieler_bruecke.py` (neu) -- Deterministische Spieler-ID-Brücke: reep `key_sofascore` und `(game_id, heim, nummer)`-Join gegen `stats.game_lineup`. Übereinstimmung oder ein Weg trifft, Konflikt und Doppelnummer in die Prüf-Queue, kein Schlüssel verwirft die Zeile. Weg-Vermerk je Zeile. Anteil in den Mapping-Report.
- [x] `pipeline/src/squadvector_pipeline/mapping/ingest.py` -- `_ensure_date`-Bug beheben (Datetime nicht mehr über Utf8-Cast zerlegen), `key_sofascore`, `height_in_cm`, `foot` in die Selects, reep-date_of_birth korrekt als Datum
- [x] `pipeline/src/squadvector_pipeline/mapping/engine.py` -- `map_reep`-Brücke über `key_sofascore` für ein Sofascore-Spieler-Mapping analog zu key_transfermarkt
- [x] `pipeline/src/squadvector_pipeline/snapshot/feature_views.py` (neu) -- Feature-View-Schritt: benannte Views je Positionsgruppe im ml-Namensraum mit Herkunfts-Spalte, Filter über die Datenbasis-Spalte, Pool-Bezug. Minimaler View-Rumpf (Zähler und Quoten je Gruppe), die finale Rating-Feature-Auswahl bleibt Epic 4. Statische Leakage-Prüfung der referenzierten Spalten.
- [x] `pipeline/src/squadvector_pipeline/snapshot/build.py` -- Neue Phasen `spieler-statistik` und `feature-views` einhängen (Resolver und Client teilen, Bilanz ins Manifest), `stats.player_match_stats` in den Vollständigkeits-Check aus 10.1, `meta.parameters` um positionsgruppen, pools, spalten_klassen erweitern
- [x] `core/src/squadvector_core/schema.py` -- `SNAPSHOT_SCHEMA_VERSION` bumpen, Verweigerungspfad für Alt-Snapshots prüfen
- [x] `pipeline/tests/snapshot_fixtures.py` -- lineups-Fixture (mit Rating, fehlenden Keys aus allen drei Klassen, Kurzeinsatz, xG-freier Saison, missingPlayers zum Strip-Nachweis), reep mit key_sofascore, TM mit Datetime-Geburtsdatum
- [x] `pipeline/tests/test_snapshot_player_stats.py` (neu) -- Ingest, Zero-vs-NULL je Klasse, xG-frei gleich NULL, Datenbasis-Spalte, Kurzeinsatz-Flag, rating_ref getrennt, Duplikat-Check
- [x] `pipeline/tests/test_spieler_bruecke.py` (neu) -- beide Wege einig, ein Weg, Konflikt in Queue, Doppelnummer, kein Schlüssel verwirft
- [x] `pipeline/tests/test_feature_views.py` (neu) -- Leakage-Sperre bricht bei rating_ref-Referenz und bei Sperrlisten-Spalte, xG-Filter greift
- [x] `pipeline/tests/test_mapping_ingest.py` -- Geburtsdatum-Fix (Datetime-Pfad und String-Pfad, bricht bei NULL), key_sofascore/height/foot im Select
- [x] `pipeline/tests/test_snapshot_dq.py` -- Schnittmenge `dq.null_semantics.targets` und R1-Spalten leer, Spalte ohne Klasse bricht
- [x] `api/tests/` -- Alt-Snapshot ohne die neuen Tabellen: Schema-Version verweigert oder Absenz not_covered, kein 500 (gegen den realen Seed)

**Acceptance Criteria:**
- Given ein Spiel im Fenster mit aufgelöster event-id, when die Lineup-Phase läuft, then trägt `stats.player_match_stats` eine Zeile je gebrücktem Spieler mit Zählern, Messgrößen und xG-Familie, das Rating liegt getrennt in `stats.player_match_rating_ref`
- Given zwei Brücken-Wege, when sie übereinstimmen oder nur einer trifft, then ist die Zeile auto-gemappt mit Weg-Vermerk, when sie sich widersprechen oder eine Nummer doppelt ist, then geht der Fall in die Prüf-Queue und die Zeile bleibt unmatched
- Given eine xG-freie Saison, when der Build schreibt, then ist die xG-Familie NULL und die Datenbasis-Spalte steht auf ohne-xG
- Given eine Feature-View, when sie eine rating_ref-Spalte oder eine Ergebnisgröße referenziert, then bricht der Build mit einem Testfehler
- Given der heutige Ingest mit 0 von 7.989 gefüllten Geburtsdaten, when der Fix läuft, then ist `date_of_birth` für die Spieler mit Quell-Datum gefüllt und der Mapping-Report weist die gehobene Match-Rate aus
- Given `uv run pytest core/ pipeline/ api/` und `cd web && npm run codegen && npm run build`, when sie laufen, then grün inklusive Drift-Check

## Review Triage Log

### 2026-07-15 — Review pass
- intent_gap: 0
- bad_spec: 0
- patch: 12: (high 3, medium 3, low 6)
- defer: 0
- reject: 1
- addressed_findings:
  - `[high]` `[patch]` Die In-Build-Phase zog das 2000er-Backfill-Budget und hätte bei jedem echten Build bis zu 2000 lineups gescrapt (Verstoß gegen NFR-7 und die Spec-Grenze). Fix: eigener Tages-Budget-Key `sofascore.lineups.request_budget` (400), Bulk-Abruf über den Backfill (lineups in BACKFILL_ENDPUNKTE).
  - `[high]` `[patch]` No-Coverage-lineups (HTTP 200 mit error-Payload) wurden nicht negativ gecacht und zählten Richtung Fehler-Serie, ein echter Backfill hätte falsche Sperren und ein Budget-Leck erzeugt. Fix: generischer Quell-Leer-Zweig im 10.1-Client, behandelt error-Payload wie 404.
  - `[high]` `[patch]` Der Completeness-Nenner für player_match_stats schloss lineups-No-Coverage nicht aus, das Gate wäre bei gesetztem Fenster falsch rot geworden. Fix: endpunkt-spezifischer Nenner-Ausschluss je Ziel-Tabelle.
  - `[medium]` `[patch]` Ein ungültiger R1-Ereigniszähler wurde NULL statt 0 und brach den Zero-vs-NULL-Vertrag still. Fix: R1 und R3-in-xG-Saison ergeben bei fehlend oder unbrauchbar die gemessene 0.
  - `[medium]` `[patch]` Die Feature-View-Leakage-Sperre sah nur direktes ml-View-SQL, Indirektion über ein anderes Schema wäre durchgerutscht. Fix: struktureller Beweis, ml-Views dürfen nur feature_base referenzieren, feature_base nur player_match_stats. Trägt jetzt die "strukturell unmöglich"-Behauptung.
  - `[medium]` `[patch]` meta.data.schema_version meldete fest die App-Version 2, auch für einen v1-Snapshot. Fix: meldet die Version des aktiven Manifests.
  - `[low]` `[patch]` Sechs Härtungen: throttle_seconds durchgereicht, Positionsgruppen-Label über kanonische player_id statt Sofascore-Nummer, toter unzuordenbar-Zähler bedient, überversprechender pools-Kommentar korrigiert, tautologische Test-Assertion ersetzt, SQL-Literal escaped.

## Design Notes

**Warum die Referenz strikt getrennt liegt.** Sofascores Verteidiger-Rating korreliert mit den Gegentoren des Teams (Spearman rho gegen Gegentore: -0,60 bei IV, -0,57 bei AV, -0,54 bei TW, aber nur -0,06 bei ST). Ein Modell, das darauf trainiert, lernt bei fast der Hälfte aller Feldspieler primär das Spielergebnis zu lesen. Deshalb ist die Referenz ausschließlich Vergleichsmaßstab für den Validierungs-Report aus Story 4.2, nie Trainingssignal. Die physische Trennung plus der Guard-Test macht das strukturell unmöglich, nicht nur diszipliniert.

**Warum die Brücke deterministisch bleibt.** Anders als die Spiel-Zuordnung aus 10.1 (die fuzzy sein muss, weil es keine gemeinsame ID gibt) hat der Spieler zwei harte Schlüssel: reep `key_sofascore` und die Trikotnummer, die Transfermarkt spieltagsgenau liefert. Beide sind deterministisch, ein Fuzzy-Fallback würde nur Fehler einschleusen. Widersprechen sich die Wege, ist das ein echter Konflikt und gehört vor einen Menschen, nicht vor einen Schwellenwert.

**Warum Feature-Views hier nur als Rumpf entstehen.** Die finale Feature-Auswahl je Position hängt am Rating-Modell aus Epic 4 und lässt sich ohne ingestierte Daten nicht validieren. Was 10.2 liefert, ist der Mechanismus plus die Leakage-Sperre, damit Epic 4 die Views nur füllt, nicht erfindet, und die Anti-Leakage-Invariante von Anfang an erzwungen ist. Die per-Position-Spalten bleiben minimal (gemeinsame Zähler und Quoten), Epic 4 schärft sie.

## Verification

**Commands:**
- `uv run pytest core/ pipeline/ api/` -- expected: grün, inklusive der neuen Tests zu Ingest, Brücke, Feature-Views und Geburtsdatum
- `uv run squadvector-pipeline build` -- expected: läuft durch, DQ-Gate grün (kein Fenster heißt kein Completeness-Befund), neue Tabellen leer aber vorhanden
- `cd web && npm run codegen && npm run build` -- expected: grün, kein Schema-Drift

## Auto Run Result

Status: done

**Umgesetzte Änderung:** Eine neue Lineup-Statistik-Phase holt event/{id}/lineups über den in 10.1 gehärteten Client und den geteilten EventResolver und schreibt stats.player_match_stats an die kanonische player_id gebrückt, eine Zeile je Spieler und Spiel, mit Zählern, Messgrößen und xG-Familie nach dem Zero-vs-NULL-Vertrag. Das Sofascore-Rating liegt physisch getrennt in stats.player_match_rating_ref und ist in keiner Feature-View referenzierbar (struktureller Guard). Die ID-Brücke läuft rein deterministisch über reep key_sofascore und den Trikotnummern-Join, Konflikte gehen in die Prüf-Queue. Feature-Views entstehen als benannte ml-Views mit Leakage-Sperre. Dazu das 8er-Positionsgruppen-Enum, Pools und Spalten-Klassen in domain.yaml, der Geburtsdatum-Bugfix plus height/foot, und der Schema-Versions-Bump auf 2 als kompatibler Bereich.

**Geänderte und neue Dateien:**
- configs/domain.yaml -- positionsgruppen, pools, spalten_klassen, rating.min_minutes, sofascore.lineups (Tagesbudget), feature_views.sperrliste, dq-Targets
- pipeline/src/squadvector_pipeline/snapshot/player_stats.py (neu) -- Lineup-Statistik-Phase, Zero-vs-NULL, rating_ref getrennt
- pipeline/src/squadvector_pipeline/snapshot/spieler_bruecke.py (neu) -- deterministische Zwei-Wege-Brücke mit Queue-Eskalation
- pipeline/src/squadvector_pipeline/snapshot/feature_views.py (neu) -- ml-Feature-Views mit strukturellem Leakage-Beweis
- pipeline/src/squadvector_pipeline/snapshot/match_stats.py -- _valid_lineups, generischer Quell-Leer-Zweig im Client
- pipeline/src/squadvector_pipeline/snapshot/backfill.py -- lineups in BACKFILL_ENDPUNKTE
- pipeline/src/squadvector_pipeline/snapshot/build.py -- Phasen spieler-statistik und feature-views, endpunkt-spezifischer Completeness-Nenner
- pipeline/src/squadvector_pipeline/snapshot/dq.py -- Completeness-Nenner je Ziel-Tabelle
- pipeline/src/squadvector_pipeline/mapping/ingest.py -- _ensure_date-Fix, key_sofascore, height_in_cm, foot
- pipeline/src/squadvector_pipeline/mapping/engine.py, run.py -- map_reep_sofascore_players
- core/src/squadvector_core/schema.py -- SNAPSHOT_SCHEMA_VERSION 2 mit MIN_SUPPORTED 1
- api/src/squadvector_api/main.py -- meta.schema_version aus dem aktiven Manifest
- 7 Testdateien neu oder erweitert

**Review-Befunde:** Ein Review-Pass, 12 Patches (3 hoch, 3 mittel, 6 niedrig), alle behoben, 1 rejected (fehlender Spieler-Endpunkt ist Epic-3-Scope). 0 bad_spec, 0 deferred, kein Loopback nötig.

**Verifikation:** uv run pytest core/ pipeline/ api/ -> 712 passed. Netzfreier build_snapshot -> Snapshot mit Schema-Version 2, DQ-Gate bestanden, stats.player_match_stats und stats.player_match_rating_ref plus zehn ml-Feature-Views vorhanden, ohne Netz und ohne Fenster leer (kein ungewollter Abruf). cd web && npm run codegen && npm run build -> grün, kein Schema-Drift.

**Restrisiken:** Kein echter lineups-Backfill gegen die Quelle gelaufen (Story baut die Fähigkeit, kein Lauf). Die Feature-Views sind Rumpf, die finale Feature-Auswahl je Position kommt in Epic 4. Kein Spieler-API-Endpunkt (Epic 3), die not_covered-Absenz ist am Datenkontrakt bereit, aber nicht über einen Endpunkt demonstriert. followup_review_recommended false, weil die Patches lokal und ohne Datenintegritäts-Folge blieben und der zweite Review-Durchgang keine neuen Befunde ergab.
