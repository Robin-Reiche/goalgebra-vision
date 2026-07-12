---
title: 'Story 2.2: Spieldetail-Grundgerüst: Spielkopf, statusabhängige Tabs, H2H und Form'
type: 'feature'
created: '2026-07-12'
status: 'done'
baseline_revision: 'c2ca2ab739f5bfef7cb4880bd9fe53b70489c592'
final_revision: 'cb66a26e5bc6852515a2c016d3c11ce97339ea16'
review_loop_iteration: 0
followup_review_recommended: true
context:
  - '{project-root}/studie/implementation-artifacts/epic-2-context.md'
warnings: [oversized]
---

<intent-contract>

## Intent

**Problem:** Die Tagesliste hat keine Zeilen-Links und es gibt kein Spieldetail: kein Endpoint je Spiel, keine Route, kein Spielkopf mit Wetter, kein H2H, keine Form.

**Approach:** Build-Schritt für Wetter je Spiel (Open-Meteo, kuratierte Stadion-Geocodes in configs/), Detail-Endpoint `GET /api/games/{game_id}` mit Spielkopf, H2H, Form und Absence-Slots je Tab, dynamische Route `/spiele/[gameId]` mit statusabhängigen Tabs, Zeilen-Links in der Tagesliste.

## Boundaries & Constraints

**Always:**
- Wetterquelle ist Open-Meteo (laut Datenkatalog beschlossen): Archive-API für Spiele älter ~5 Tage, Forecast-API mit `past_days` für jüngere/kommende. Nur die drei AC-Felder (Temperatur, Niederschlag, Wind) zur Kickoff-Stunde. Nur Spiele mit `kickoff_utc` UND Geocode bekommen Wetter; TM-historische Spiele ohne Uhrzeit nie.
- Stadion-Geocodes kuratiert und versioniert in `configs/` (Format: club_id → Stadion, lat, lon), Scope: die Heimvereine aller Spiele mit `kickoff_utc` im aktiven Bestand. Build validiert die Datei (lat/lon-Bereiche) analog zur competitions-Validierung.
- Wetter-Abruf im Build nach der mapping-Phase, vor dem DQ-Gate: cache-first unter `DATA_DIR/raw/` (atomares Download-Muster), sequenziell, `Throttle` wiederverwenden. Nichterreichbarkeit der Quelle degradiert nur das Wetter (Zeilen fehlen), bricht nie den Build.
- Wetterwerte NULL heißt unbekannt, nie 0. Wetterzeile im UI nur, wenn mindestens ein Wert vorliegt; fehlende Einzelwerte entfallen kommentarlos. Kein Geocode und Abruf-Fehler verhalten sich identisch (Zeile ausgeblendet, kein Platzhalter, kein Fehler).
- Detail-Endpoint: unbekannte game_id → 404 RFC-9457 problem+json (bestehendes Muster), registrierte ID mit fehlenden Panel-Daten → 200 mit typisierten Absence-Objekten je Panel (`Absence`-Modell aus Story 2.1 wiederverwenden). Statistiken/Aufstellungen → `not_covered` mit Hinweis auf spätere Befüllung, Vorhersage → `no_prediction`.
- H2H: die letzten 5 Duelle (beide Orientierungen, nur beendete Spiele) mit Datum und Ergebnis, weniger als 5 ohne Auffüllung. Form: je Team die letzten 5 beendeten Spiele als Ausgang S/U/N aus Team-Perspektive, von der API vorberechnet.
- Frontend: Tabs Details/Statistiken/Aufstellungen/Vorhersage, aktiver Tab mit 1px-Akzent-Unterkante (DESIGN.md), Pfeiltasten-Bedienung (Base-UI-Tabs nativ). Form-Chips S/U/N mit immer sichtbarem Buchstaben, Token laut DESIGN.md:372. Dokumenttitel "{Begegnung} · Spiele · SquadVector" via generateMetadata, Fokus auf die Seitenüberschrift nach Client-Navigation. Datenfluss nur über TanStack-Query-Hooks gegen generierte Typen, Status nie aus der Systemuhr.
- Bestehende Muster: Envelope + `_response_meta`, definierte Verweigerung bei Alt-Snapshot, deutsche Texte, Gapbox (`EmptyState`) für leeres H2H.

**Block If:**
- Die Kuratierung der Stadion-Koordinaten ist für einen Heimverein nicht mit hoher Sicherheit möglich (unbekanntes Stadion, mehrdeutiger Name): dann diesen Verein auslassen und im Spec-Ergebnis ausweisen; blockieren nur, wenn dadurch mehr als die Hälfte des Scopes entfällt.
- Open-Meteo liefert strukturell andere Responses als im Datenkatalog dokumentiert (Feldnamen passen nicht).

**Never:**
- Keine Inhalte für Statistiken/Aufstellungen/Vorhersage (Stories 2.3 bis 2.5 und Epic 5), nur Absence. Kein Wetter-Backfill für Spiele ohne Anstoßzeit, keine Stadt-Geocodierung aller 176 Clubs. Kein Live-Polling, kein Scraping im Request-Pfad, keine neuen Quellen jenseits Open-Meteo. Keine Team-Farben.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Bekanntes Spiel | GET /api/games/1001 | Spielkopf (Teams, Ergebnis bzw. Anstoßzeit, Wettbewerb, Spieltag, Datum, Stadion), H2H, Form, Absence-Slots je Tab | Kein Fehler |
| Unbekannte game_id | GET /api/games/999999 | 404 problem+json mit deutscher Meldung | RFC-9457 |
| Spiel mit Wetter | game_weather-Zeile mit Werten | `wetter` mit temperatur_c/niederschlag_mm/wind_kmh (NULL-Felder bleiben null) | Kein Fehler |
| Spiel ohne Geocode/Wetter | keine game_weather-Zeile | `wetter: null`, UI blendet Zeile aus, kein Platzhalter | Kein Fehler |
| Keine früheren Duelle | H2H-Query leer | `h2h: []`, UI rendert Gapbox mit Erklärung | Kein Fehler |
| Weniger als 5 Duelle | 3 Duelle vorhanden | Genau 3 Einträge, keine Auffüllung | Kein Fehler |
| Anstehendes Spiel | status anstehend | Spielkopf mit Anstoßzeit statt Ergebnis, Tabs mit Absencen | Kein Fehler |
| Kein aktiver Snapshot | Pointer fehlt | `data: null`, `meta` mit data_status | Kein 500 |
| Alt-Snapshot | ohne game_weather-Tabelle | Wetter fehlt, Rest der Seite funktioniert (Tabelle einzeln abfangen) | Kein 500 |
| Open-Meteo down im Build | Netzfehler | Build läuft durch, Wetter-Zeilen fehlen, Logzeile | Kein Abbruch |
| Ungültige game_id | GET /api/games/abc | 422 problem+json | RFC-9457 |

</intent-contract>

## Code Map

- `docs/daten-katalog.md:4478-4822` -- Open-Meteo-Vertrag: Archive/Forecast, Variablennamen, Rate Limits, Batch, Geocoding
- `pipeline/src/squadvector_pipeline/snapshot/build.py:561ff` -- Phasen-Hooks; Wetter-Schritt zwischen mapping (592) und dq-gate (607); Validierungs-Muster `_validate_competitions_config`
- `pipeline/src/squadvector_pipeline/mapping/ingest.py:98-181` -- cache-first Download-Muster (`_download`, `_meta_path`, `_cached_info`)
- `pipeline/src/squadvector_pipeline/inventory/throttle.py` -- `Throttle` wiederverwenden
- `configs/domain.yaml` -- DQ-Target für neue Tabelle; neues `configs/stadion_geocodes.yaml`
- `api/src/squadvector_api/main.py` -- `Absence`/`VorhersageSlot`/`GameRow` (Z. 218-261) wiederverwenden; 404-Muster `HTTPException` (Z. 1525); games-Endpoint als Vorlage
- `api/tests/test_games_api.py` -- `_make_games_snapshot`-Fixture erweitern (game_weather, H2H-Spiele)
- `web/src/app/spiele/tagesliste.tsx` -- Zeilen werden Links; `web/src/app/spiele/[gameId]/` neu (erste dynamische Route, `generateMetadata`)
- `web/src/components/ui/` -- `npx shadcn add tabs` (Base UI base-nova, Pfeiltasten nativ)
- `web/src/app/globals.css` + `DESIGN.md:366,372` -- Tab-Unterkante, Form-Chip-Token
- `web/src/lib/api/use-games.ts` -- Muster für `useGameDetail(gameId)`

## Tasks & Acceptance

**Execution:**
- [x] `configs/stadion_geocodes.yaml` -- kuratierte Geocodes (club_id, stadion, lat, lon) für Heimvereine der Spiele mit kickoff_utc; Herkunft je Eintrag als Kommentar
- [x] `pipeline/src/squadvector_pipeline/snapshot/weather.py` -- Build-Schritt: Geocode-Join, Open-Meteo cache-first (Archive/Forecast je Spielalter), Tabelle `stats.game_weather` (game_id, temperatur_c, niederschlag_mm, wind_kmh, quelle) in Staging; Degradation statt Abbruch
- [x] `pipeline/src/squadvector_pipeline/snapshot/build.py` -- Wetter-Phase einhängen, Geocode-Datei validieren
- [x] `configs/domain.yaml` -- DQ-Target duplicates für `stats.game_weather`
- [x] `pipeline/tests/test_snapshot_weather.py` -- Parsing/Join/Degradation mit JSON-Fixtures, ohne Netz
- [x] `api/src/squadvector_api/main.py` -- `GET /api/games/{game_id}`: Spielkopf, wetter, h2h (letzte 5), form (S/U/N je Team), Absence-Slots (statistiken, aufstellungen not_covered; vorhersage no_prediction); 404/422 problem+json
- [x] `api/tests/test_game_detail_api.py` -- Tests laut I/O-Matrix
- [x] `web/` -- `npx shadcn add tabs`; `npm run codegen`, Artefakte committen
- [x] `web/src/lib/api/use-games.ts` -- `useGameDetail(gameId)`-Hook ergänzen
- [x] `web/src/app/spiele/[gameId]/page.tsx` + colocated `spieldetail.tsx`, `spielkopf.tsx`, `details-tab.tsx` -- Route, generateMetadata-Titel, Fokus nach Navigation, Tabs mit Absencen, H2H-Liste bzw. Gapbox, Form-Chips, Skeletons in Ziel-Geometrie
- [x] `web/src/app/spiele/tagesliste.tsx` -- Spielzeilen als Links auf `/spiele/{game_id}` (Enter öffnet fokussierte Zeile nativ)

**Acceptance Criteria:**
- Given ein Build mit Geocodes und erreichbarem Open-Meteo, when er durchläuft, then trägt `stats.game_weather` Werte für Spiele mit kickoff_utc und Geocode, DQ-Gate grün
- Given die Tagesliste, when eine Zeile per Klick oder Enter geöffnet wird, then lädt `/spiele/{game_id}` mit Titel "{Begegnung} · Spiele · SquadVector" und Fokus-Handling
- Given ein beendetes Spiel mit H2H-Historie, when der Details-Tab rendert, then erscheinen bis zu 5 Duelle mit Datum und Ergebnis und die Form beider Teams als S/U/N-Chips mit sichtbarem Buchstaben
- Given die Tabs, when per Pfeiltasten navigiert wird, then wechselt der aktive Tab (1px-Akzent-Unterkante) ohne Maus
- Given `npm run build` und alle pytest-Suiten, when sie laufen, then grün inkl. Drift-Check

## Design Notes

Wetter-Cache je Stadion×Datumsbereich unter `DATA_DIR/raw/wetter/` als JSON (Archive nie neu abrufen, Forecast-Cache darf beim Refresh veralten und wird nur bei fehlender Datei geholt). Der Forecast-Anteil ist im aktuellen Bestand klein (Saison vorbei, 266 Kickoff-Spiele alle historisch), Archive dominiert. Form-Ausgang: S/U/N aus home/away_goals relativ zum Team. Statusabhängige Tab-Inhalte über den Status aus der Detail-Response (anstehend vs. beendet), in dieser Story betrifft das nur Texte der Absencen und Spielkopf (Ergebnis vs. Anstoßzeit).

## Spec Change Log

## Review Triage Log

### 2026-07-12 — Review pass

- intent_gap: 0
- bad_spec: 0
- patch: 15 (high 0, medium 5, low 10)
- defer: 0
- reject: 2
- addressed_findings:
  - `[medium]` `[patch]` Forecast-Cache wurde nie invalidiert (kommende Spiele dauerhaft ohne Wetter) — Treffer nur noch am selben Berlin-Tag wie der Stichtag, plus Tests
  - `[medium]` `[patch]` Cache-Poisoning: Antworten ohne response-Key bzw. komplett leere Archive-Antworten (ERA5-Lag) galten als Treffer — Miss-Behandlung und `_archive_cacheable`, plus Tests
  - `[medium]` `[patch]` `http.client.HTTPException` (IncompleteRead) und OSError beim Cache-Schreiben brachen den Build — beide degradieren jetzt mit deutscher Warnung
  - `[medium]` `[patch]` Kaputte Wetter-Zeile verweigerte die ganze Detailseite — try/except degradiert nur die Wetterzeile, Test ergänzt
  - `[medium]` `[patch]` Spiele jenseits des 16-Tage-Forecast-Fensters wurden geplant und schrieben maskierende Cache-Einträge — Skip mit Logzeile, Test ergänzt
  - `[low]` `[patch]` H2H ohne NOT-NULL-Score-Filter (beendet ohne Endstand belegte Slot) — Filter analog `_team_form`, Test ergänzt
  - `[low]` `[patch]` Gleichtägige Spiele im Form-/H2H-Fenster (date <=) — als bewusste Näherung dokumentiert
  - `[low]` `[patch]` `_team_form` nie None, aber nullable Schema und tote UI-Zweige — Typ verengt, Codegen regeneriert, UI bereinigt
  - `[low]` `[patch]` Wetter-SELECT LIMIT 1 ohne ORDER BY — deterministische Ordnung plus DQ-Gate-Kommentar
  - `[low]` `[patch]` Live-Spiele bekamen beendet-Absence-Texte — expliziter live-Text für Statistiken
  - `[low]` `[patch]` Forecast-Werte erschienen als Messwerte — "(Prognose)"-Suffix bei quelle open-meteo-forecast
  - `[low]` `[patch]` formatDatum doppelt implementiert — gemeinsames format.ts
  - `[low]` `[patch]` API_BASE hart codiert in generateMetadata — `SQUADVECTOR_API_BASE`-Env mit Dev-Default
  - `[low]` `[patch]` Fehlende Geocodes versandeten still — Build-Warnung listet Kickoff-Heimvereine ohne Geocode
  - `[low]` `[patch]` Form-Sektion konnte Header-only rendern — leerer Fall zeigt gedämpften Hinweis

## Verification

**Commands:**
- `uv run pytest core/ pipeline/ api/` -- expected: alle grün
- `uv run squadvector-pipeline build` -- expected: Wetter-Phase läuft (Logzeile mit Trefferzahl), DQ-Gate grün, Snapshot aktiviert
- `cd web && npm run codegen && npm run build` -- expected: kein Drift, Build grün
- `curl -s http://localhost:8000/api/games/<id mit Wetter>` -- expected: wetter gefüllt, h2h/form plausibel; `<unbekannte id>` -- expected: 404 problem+json

**Manual checks (if no CLI):**
- http://localhost:3001/spiele: Zeile öffnen, Spielkopf mit Stadion (und Wetter wo vorhanden), Tabs per Pfeiltasten, H2H und Form-Chips sichtbar, Vorhersage-Tab zeigt Absenz-Text

## Auto Run Result

**Status:** done (Review-Pass mit 15 Patches, kein Loopback)

**Umgesetzte Änderung:** Wetter-Build-Schritt (Open-Meteo Archive/Forecast, cache-first mit TTL- und Poisoning-Guards, 13 kuratierte Stadion-Geocodes in `configs/stadion_geocodes.yaml`, Tabelle `stats.game_weather`), Detail-Endpoint `GET /api/games/{game_id}` (Spielkopf, Wetter, H2H letzte 5, Form S/U/N, Absence-Slots je Tab, 404/422 problem+json), erste dynamische Route `/spiele/[gameId]` (generateMetadata-Titel, Fokus-Handling, Base-UI-Tabs mit Pfeiltasten und 1px-Akzent-Unterkante, Gapbox für leeres H2H), Tagesliste-Zeilen als Links.

**Geänderte Dateien (Kern):** `pipeline/.../snapshot/weather.py` (neu) + Einhängung in `build.py`, `configs/stadion_geocodes.yaml` (neu, alle 13 Heimvereine der Kickoff-Spiele, Koordinaten stichprobengeprüft), `configs/domain.yaml` (DQ-Target), `api/.../main.py` (Detail-Endpoint), `web/src/app/spiele/[gameId]/` (neu: page, spieldetail, spielkopf, details-tab, format), `tagesliste.tsx` (Zeilen-Links), `use-games.ts` (useGameDetail), shadcn tabs. Tests: `test_snapshot_weather.py` (22), `test_game_detail_api.py` (19).

**Review-Befunde:** 15 Patches (5 medium, 10 low), 0 deferred, 2 rejected (String-Match-Muster stammt aus Story 2.1, date-NULL per Register-Schema unerreichbar). Details im Review Triage Log.

**Verifikation:** `uv run pytest core/ pipeline/ api/` 445 passed; `uv run squadvector-pipeline build` Snapshot 0016_20260712, Wetter 266/266 aus Cache (0 Requests), DQ-Gate grün; `npm run codegen`/`npm run build` grün mit Drift-Check; Live-Checks: Detail-Endpoint (Wetter, 5 Duelle, Absencen, 404/422), Screenshot der Detailseite (Spielkopf mit Wetterzeile, Tabs, H2H, Form-Chips).

**Restrisiken:** Forecast-Pfad implementiert und getestet, im Realbestand ungenutzt (keine kommenden Fixtures im Snapshot) — Realverprobung beim ersten Refresh mit neuer Saison. Geocode-Scope ist datengetrieben (13 Vereine); neue Heimvereine ohne Geocode erscheinen jetzt als Build-Warnung. Web-Logik weiter ohne Unit-Tests (Test-Infra-Lücke im Deferred-Work-Ledger aus Story 1.2).
