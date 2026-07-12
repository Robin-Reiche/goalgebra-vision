---
title: 'Story 2.5: Pitch-Koordinatensystem, Spielfeld-Grafik und reale Aufstellungen'
type: 'feature'
created: '2026-07-12'
status: 'done'
baseline_revision: '7ba64d38c65f08cbca52f91cf3a36e382ad92bee'
final_revision: 'f8adc6ab4c97fde42104c9bd22a1126cb93521c1'
review_loop_iteration: 0
followup_review_recommended: true
context:
  - '{project-root}/studie/implementation-artifacts/epic-2-context.md'
warnings: [oversized]
---

<intent-contract>

## Intent

**Problem:** Der Aufstellungen-Tab ist eine dauerhafte Absence: keine Aufstellungsdaten im Snapshot, kein kanonisches Pitch-Koordinatensystem, keine Spielfeld-Grafik.

**Approach:** TM-`game_lineups` (R2) plus Formationen aus `games.csv` ingestieren, Formations-Slots beim Ingest in kanonische 105×68-Koordinaten konvertieren (`stats.game_lineup`), core.player um Akteure und Rückennummern ergänzen; API liefert den Aufstellungen-Slot (Formation, Startelf mit Koordinaten, Bank, Wechsel, Rating-Absence je Spieler); die Chart-Schicht bekommt eine wiederverwendbare Pitch-Grafik über D3-Scales.

## Boundaries & Constraints

**Always:**
- Quelle ist ausschließlich das TM-Register: `game_lineups.csv.gz` (R2, cache-first, Spalten laut Katalog Z. 3748ff: game_id, player_id, club_id, player_name, type starting_lineup/substitutes, position Freitext, number, team_captain) gefiltert auf game_ids in core.game, plus `home/away_club_formation` aus dem bereits gecachten `games.csv` (core.game um die zwei Formationsspalten erweitern). Wechselminuten kommen aus `stats.game_event` (Story 2.4), nie aus den Lineups.
- Kanonisches Pitch-System (AR-14/AD-10): 105 × 68 Meter, Ursprung unten links, match-absolut, Angriffsrichtung je Team als eigenes Feld (Heim greift nach rechts an, Auswärts nach links — Konvention dieser Grafik, im Feld ausgewiesen). Formations-Slot → Koordinate ist Design-Freiheit und passiert ausschließlich beim Ingest: Formation-String definiert Reihen (Torwart plus Formationszahlen), Startelf-Spieler werden über das Positions-Freitext-Vokabular Reihen zugeordnet (Torwart/Abwehr/Mittelfeld/Angriff, konservatives Mapping, Unzuordenbares füllt Reihen in stabiler Reihenfolge auf), innerhalb der Reihe gleichverteilt über die Breite mit Links/Mitte/Rechts-Hinweisen aus dem Positionstext soweit vorhanden. Serving und Frontend rechnen nichts um.
- Tabelle `stats.game_lineup` (game_id, player_id, club_id, heim, typ startelf/bank, position_label, nummer, kapitaen, x, y, angriffsrichtung, quelle); DQ-duplicates-Target (game_id, player_id). NULL nie 0; Startelf ohne ableitbare Koordinate bekommt x/y NULL und rendert in einer Restreihe, nie an erfundener Position.
- core.player: Akteure aus den Lineups nachgetragen (Muster Story 2.4), neue Spalte `rueckennummer` (jüngste bekannte Nummer je Spieler aus den Lineups); unmappbare Akteure bleiben unmatched (AR-5).
- Speicher: das entpackte CSV (~350 MB) wird direkt beim Parse auf die Ziel-game_ids gefiltert und nur mit den benötigten Spalten geladen.
- API: `AufstellungenSlot` (XOR wie StatistikenSlot): data mit formation je Team, Startelf (player_id, name, nummer, kapitaen, x, y, rating als Absence-Objekt mit deutschem Erklärtext "SV-Rating folgt", AR-11), Bank und Wechseln (Einwechselminute aus stats.game_event); anstehendes Spiel → Absence no_prediction (Text zur später folgenden Aufstellungs-Prognose); Liga/Spiel ohne Daten → not_covered mit "Verfügbar: …"-Zeile; kaputte Zeilen → source_failed; Alt-Snapshot degradiert nur den Slot.
- Web: Pitch-Grafik als neue wiederverwendbare Komponente in `web/src/components/charts/` (d3-scale als einzige neue Dependency, Import nur in diesem Ordner): Fläche in pitch-/pitch-line-Token (existieren in globals.css), Spielfeldlinien (Außenlinien, Mittellinie, Mittelkreis, Strafräume), Spieler-Marker als Kreise mit Rückennummer (einzige Kreis-Ausnahme, num-Utility), Heim gefüllt in accent / Auswärts offen mit Stroke, Teamnamen-Legende, nie Team-Farben; Marker sind Links auf `/spieler/{player_id}` mit fokussierbarem Tooltip (Name, Position); die Rating-Chip-Position am Marker ist als leerer Slot vorgesehen (Epic 4 füllt ohne UI-Umbau). ChartRahmen-Pflichten (aria-label, sr-only-Datentabelle, Datenbasis-Zeile) gelten.
- Aufstellungen-Tab nach dem statistiken-tab-Muster (next/dynamic, Skeleton in Ziel-Geometrie, Fehlergrenze): Spielfeld-Grafik, darunter Bank beider Teams und Wechsel mit Minute; Absencen als Gapbox.
- Bestehende Muster: Slot-XOR, Absence-Konstanten, CatalogException je Tabelle, deutsche Texte, codegen regenerieren.

**Block If:**
- `game_lineups.csv.gz` weicht strukturell vom Katalog ab (Spalten fehlen).
- Die Formations-Strings in games.csv sind für die Kickoff-Spiele flächendeckend leer (dann gibt es keine sinnvolle Grafik-Basis).

**Never:**
- Kein Sofascore-lineups-Ingest (unverprobt, kein grid-Feld — Wiedervorlage wenn live verprobt). Keine echten Ratings (Epic 4), keine Aufstellungs-Prognose (Epic 7), keine Heatmaps/Tracking-Daten. Kein d3 jenseits d3-scale, kein d3/recharts-Import außerhalb von components/charts/. Keine Team-Farben, keine erfundenen Koordinaten.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Beendetes Spiel mit Lineups | game_lineup-Zeilen + Formationen | data mit Formation, Startelf (x/y), Bank, Wechseln mit Minute | Kein Fehler |
| Startelf-Spieler ohne Reihen-Zuordnung | position-Freitext unbekannt | x/y NULL, Restreihen-Platzierung im UI, nie erfunden | Kein Fehler |
| Formation fehlt | formation NULL in core.game | Reihen aus Positions-Vokabular abgeleitet, sonst Restreihe | Kein Fehler |
| Anstehendes Spiel | status anstehend | Absence no_prediction (Prognose-Text), keine leere Grafik | Kein Fehler |
| Liga/Spiel ohne Lineups | keine Zeilen | Absence not_covered mit "Verfügbar: …" | Kein Fehler |
| Kaputte Zeile | Unfug-Zelltyp | Slot degradiert zu source_failed, Seite intakt | Kein 500 |
| Alt-Snapshot | ohne game_lineup-Tabelle | Absence not_covered, Rest intakt | Kein 500 |
| Spieler ohne Registereintrag | player_id unbekannt | core.player-Nachtrag (id, name, nummer) bzw. Referenz ohne Link | Kein Fehler |
| Wechsel ohne Event-Daten | kein stats.game_event-Wechsel | Bank ohne Einwechselminute (NULL), nie 0' | Kein Fehler |
| Unfug-Koordinate | x > 105 oder y > 68 aus Rechnung | Clamp bzw. NULL beim Ingest, Test sichert Wertebereich | Kein Fehler |

</intent-contract>

## Code Map

- `docs/daten-katalog.md:3639-3640,3744-3759,4147-4149` -- games-Formationen, game_lineups-Spalten (3,15 Mio. Zeilen, position ohne Seiten-Logik), sub_position-Näherung
- `pipeline/src/squadvector_pipeline/snapshot/game_events.py:51-65,142-159,613-657` -- wiederverwendbare Importe (R2_BASE, download_raw_file, read_csv_gz), Config-Validierungs-Muster, TM-Download-Muster
- `pipeline/src/squadvector_pipeline/mapping/ingest.py:312-368,412ff` -- load_tm_players (rueckennummer-Erweiterung), load_tm_games (Formationsspalten mitziehen)
- `pipeline/src/squadvector_pipeline/snapshot/build.py:612-694` -- Phasen (lineups zwischen events und dq-gate), Manifest/parameters
- `configs/domain.yaml:120-153` -- DQ-Targets
- `api/src/squadvector_api/main.py:218-228,314-321,409-422,529-553,1343,1411,1609-1684,1768-1813` -- Absence/verfuegbar, LINEUPS-Texte, Slot-XOR-Muster, GameDetailData, Query-Guards, Slot-Bau
- `web/src/app/spiele/[gameId]/spieldetail.tsx:21-51,140-149` -- dynamic/Skeleton/Fehlergrenze-Muster, Aufstellungen-Einhängung
- `web/src/components/charts/chart-basis.tsx` -- ChartRahmen/TeamLegende/FokusTooltip/Konventions-Kommentar; globals.css:70-71,178-179 pitch-Token
- `api/tests/test_games_api.py:36ff` -- Fixture `_make_games_snapshot` (game_lineup-Erweiterung analog with_weather)

## Tasks & Acceptance

**Execution:**
- [x] `pipeline/src/squadvector_pipeline/mapping/ingest.py` -- core.game um home/away_formation erweitern (aus gecachtem games.csv), core.player um rueckennummer (NULL bis Lineups-Phase sie füllt)
- [x] `pipeline/src/squadvector_pipeline/snapshot/lineups.py` -- Build-Phase: game_lineups cache-first laden (Spalten-Check, game_id-Filter, Speicher-schonend), Positions-Vokabular → Reihen, Formation → Slot-Koordinaten (105×68, Ursprung unten links, Angriffsrichtung als Feld, Clamp/NULL), `stats.game_lineup` schreiben, core.player-Nachtrag inkl. Rückennummern; Degradation statt Abbruch
- [x] `pipeline/src/squadvector_pipeline/snapshot/build.py` -- Phase `lineups` einhängen, Manifest/parameters
- [x] `configs/domain.yaml` -- DQ-duplicates-Target `stats.game_lineup` (game_id, player_id)
- [x] `pipeline/tests/test_snapshot_lineups.py` -- Slot-Mapping (Formationen, Vokabular, Restreihe, Wertebereich 0..105/0..68), NULL-Semantik, Nachtrag, Degradation; Fixtures ohne Netz
- [x] `api/src/squadvector_api/main.py` -- `AufstellungenSlot` (XOR) mit Formation/Startelf(x,y,nummer,kapitaen,rating-Absence)/Bank/Wechseln (Minute aus stats.game_event), statusabhängige Absencen, Degradation
- [x] `api/tests/test_game_detail_api.py` -- Tests laut I/O-Matrix (Fixture um game_lineup und Formationen erweitern)
- [x] `web/` -- `npm i d3-scale` (+types); `npm run codegen`
- [x] `web/src/components/charts/pitch.tsx` -- wiederverwendbare Spielfeld-Grafik (d3-scale, pitch-Token, Linien, Marker-Kreise mit Nummer, Heim gefüllt/Auswärts offen, Marker-Links mit Fokus-Tooltip, leerer Rating-Chip-Slot, ChartRahmen-Pflichten)
- [x] `web/src/app/spiele/[gameId]/aufstellungen-tab.tsx` + Skeleton -- Grafik, Bank, Wechsel-Liste mit Minute, Gapbox-Absencen; Einhängung in spieldetail.tsx nach dem statistiken-Muster

**Acceptance Criteria:**
- Given ein Build, when er durchläuft, then trägt `stats.game_lineup` Startelf/Bank mit kanonischen Koordinaten in [0,105]×[0,68] bzw. NULL, core.player kennt Rückennummern, DQ-Gate grün
- Given ein beendetes Spiel mit Lineups, when der Aufstellungen-Tab öffnet, then zeigt die Spielfeld-Grafik Formation und Startelf beider Teams positioniert, Marker mit Rückennummer und Profil-Link, Bank und Wechsel mit Einwechselminute darunter
- Given das Rating-Feld je Spieler, when die API antwortet, then ist es ein typisiertes Absence-Objekt und der Marker rendert ohne Chip mit vorgesehener Chip-Position
- Given ein anstehendes Spiel bzw. eine Liga ohne Daten, when der Tab öffnet, then Absence no_prediction bzw. not_covered mit "Verfügbar: …", nie eine leere Grafik
- Given `npm run build` und alle pytest-Suiten, when sie laufen, then grün inkl. Drift-Check

## Design Notes

Slot-Koordinaten: Reihen von Torwart (x klein) bis Angriff, x je Reihe äquidistant über die Feldhälfte des Teams (match-absolut: Heim x aufsteigend Richtung 105, Auswärts gespiegelt), y gleichverteilt über [0,68] mit Positions-Hinweisen (Left → kleines y bei Heim, gespiegelt bei Auswärts — im Feld angriffsrichtung dokumentiert). Beide Startelfen stehen in der Grafik einander gegenüber (Heim links, Auswärts rechts), das ist reine Darstellungskonvention der Ingest-Koordinaten. TM-Lineups existieren laut Katalog breit für die Register-Ligen; die "Verfügbar"-Zeile listet Ligen mit Lineup-Zeilen. Sofascore-lineups bleibt bewusst draußen (nicht live verprobt, kein grid), Wiedervorlage bei Bedarf in Epic 7 (Aufstellungs-Prognose).

## Spec Change Log

## Review Triage Log

### 2026-07-12 — Review pass

- intent_gap: 0
- bad_spec: 0
- patch: 18 (high 0, medium 3, low 15)
- defer: 0
- reject: 0
- addressed_findings:
  - `[medium]` `[patch]` Kaputte Cache-Datei blieb bei Polars-Parse-Fehler liegen (dauerhafte stille Degradation) — Invalidierung wie im Ingest-Muster, Test ergänzt
  - `[medium]` `[patch]` Bank-only-Bestand nahm den data-Zweig und renderte ein leeres Spielfeld — data nur bei Startelf-Zeilen, Test ergänzt
  - `[medium]` `[patch]` MemoryError beim 350-MB-Decompress brach den Build — degradiert jetzt die Phase
  - `[low]` `[patch]` Verfügbar-Zeile fehlte, wenn Zeilen existieren aber der Slot leer endet — nachgeladen, Test ergänzt
  - `[low]` `[patch]` Verfügbar-DISTINCT-Scan über Millionen Zeilen je Request — Memo je snapshot_id
  - `[low]` `[patch]` Duplikat-Zeilen erzeugten doppelte Marker/React-Keys — Dedupe beim Zusammensetzen
  - `[low]` `[patch]` sr-only-Lesereihenfolge fürs Auswärtsteam falsch — gespiegelt sortiert, Kommentar angeglichen
  - `[low]` `[patch]` Pitch-Scales ohne Clamp — .clamp(true) beidseitig
  - `[low]` `[patch]` Marker ohne player_id ohne Rolle — role="img"
  - `[low]` `[patch]` Restreihen-Label sachlich falsch — "Ohne Position auf der Grafik"
  - `[low]` `[patch]` Mehrquellen-Herkunft brach das Label-Mapping — Komma-Split
  - `[low]` `[patch]` counters-KeyError in modulöffentlicher Funktion — get-Zugriffe
  - `[low]` `[patch]` NULL-gecastete game_ids verschwanden ohne Zähler — ohne_schluessel-Zähler, Test
  - `[low]` `[patch]` Rückennummern-Rezenz über Roh-Strings — ISO-Datums-Guard, Test
  - `[low]` `[patch]` CREATE TABLE nicht idempotent — CREATE OR REPLACE, Test
  - `[low]` `[patch]` "Speicher-schonend"-Anspruch unehrlich — Docstring präzisiert
  - `[low]` `[patch]` @types/d3-scale in dependencies — devDependencies
  - `[low]` `[patch]` Testlücken Bank-only/leere-data-Verfügbar — beide ergänzt

## Verification

**Commands:**
- `uv run pytest core/ pipeline/ api/` -- expected: alle grün
- `uv run squadvector-pipeline build` -- expected: lineups-Phase loggt Zeilen/Spiele/Nachträge, DQ-Gate grün
- `cd web && npm run codegen && npm run build` -- expected: kein Drift, Build grün
- `curl -s http://localhost:8000/api/games/<id>` -- expected: aufstellungen.data mit Formation, Startelf-Koordinaten, Bank, Wechseln

**Manual checks (if no CLI):**
- http://localhost:3001/spiele/<id> Aufstellungen-Tab: Spielfeld mit Markern und Nummern, Bank und Wechsel mit Minuten, anstehendes Spiel zeigt Prognose-Absence

## Auto Run Result

**Status:** done (Review-Pass mit 18 Patches, kein Loopback)

**Umgesetzte Änderung:** TM-game_lineups-Ingest als Build-Phase (375.257 Zeilen in 8.903 Spielen, cache-first, Spalten-Check), Formations-Slot-zu-Koordinaten-Mapping ins kanonische Pitch-System (105×68, Ursprung unten links, Angriffsrichtung als Feld, Clamp/NULL statt erfundener Positionen), `stats.game_lineup`, core.game-Formationsspalten, core.player-Nachtrag (+253) mit Rückennummern (7.418); API `AufstellungenSlot` (Formation, Startelf mit x/y und Rating-Absence, Bank mit Einwechselminute aus den Event-Daten, statusabhängige Absencen); Web `pitch.tsx` (d3-scale nur in charts/, pitch-Token, Marker-Kreise mit Nummer als Profil-Links, leerer Rating-Chip-Slot für Epic 4) plus Aufstellungen-Tab mit Bank und Wechseln.

**Review-Befunde:** 18 Patches (3 medium, 15 low), 0 deferred, 0 rejected. Details im Review Triage Log.

**Verifikation:** 558 pytest grün; realer Build Snapshot 0025: Lineups-Phase 375.257 Zeilen (0 Startelf ohne Koordinate), DQ-Gate grün; npm codegen/build grün; Live-API-Check (Koordinaten in [0,105]×[0,68], Bank mit Minuten, Rating-Absencen) und Browser-Klick-Test (40 Marker-Links, 22 Chip-Slots, Spielfeld mit Formationen, Screenshot geprüft).

**Restrisiken:** Slot-Koordinaten sind Formations-Näherungen (keine Tracking-Daten), Seiten-Zuordnung folgt dem Positions-Freitext (Katalog-Issue #371 dokumentiert). Sofascore-lineups bewusst draußen (nicht live verprobt), Wiedervorlage Epic 7. no_prediction-Pfad für anstehende Spiele nur testgesichert (keine anstehenden Spiele im Datenstand).
