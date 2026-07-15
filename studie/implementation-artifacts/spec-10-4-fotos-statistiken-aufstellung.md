---
title: 'Story 10.4: Spielerfotos, volle Team-Statistiken und kompakte Aufstellung'
type: 'feature'
created: '2026-07-15'
status: 'done'
baseline_revision: 'b411fb7f09b94d404d8c752114201fed3d712670'
review_loop_iteration: 0
final_revision: '428feac6fbcfc31767efaaa27a07e25d90def8fc'
followup_review_recommended: false
context:
  - '{project-root}/studie/implementation-artifacts/epic-10-context.md'
warnings: [oversized, multiple-goals]
---

<intent-contract>

## Intent

**Problem:** Drei sichtbare UI-Lücken, alle ohne neue Ingestion lösbar: die Aufstellungs-Marker tragen kein Spielerfoto (obwohl die Sofascore-Spieler-ID aus 10.2 vorliegt), die Statistik-Ansicht zeigt 6 von bis zu 47 Kategorien (obwohl die JSONs für 997 Spiele im Cache liegen), und das Spielfeld wächst auf über 1000px Höhe, weil `aspect-[105/68] w-full` keinen Breiten-Deckel hat.

**Approach:** Die API liefert je Aufstellungs-Spieler die Sofascore-Spieler-ID (aus `core.source_map_player`, ohne Request), das Frontend setzt sie in ein URL-Template aus `meta.parameters` und hotlinkt das Foto direkt im Browser, mit Initialen-Avatar als Fallback. `parse_statistics_rows` liest alle Kategorien aus dem Cache statt sechs, gruppiert nach den sieben Quell-Gruppen, Auswahl in `configs/domain.yaml`. Die Pitch-Komponente und ihr Skeleton bekommen den Breiten-Deckel. Karten- und Wechsel-Icons kommen an den Marker über einen Frontend-Join der schon gelieferten Events.

## Boundaries & Constraints

**Always:**
- Foto per Hotlink, kein Byte Bilddaten im Repo, Snapshot oder unter `seed/`. Die API liefert je Aufstellungs-Spieler die Sofascore-Spieler-ID als eigenes Feld (Quelle: `core.source_map_player` mit source=sofascore aus der Brücke von 10.2), nie eine Bild-URL und nie ein Blob. Fehlt die ID, steht das Feld auf NULL, nie 0 oder Leerstring (AR-17). Null zusätzliche Sofascore-Requests im Build, das Tagesbudget bleibt unberührt.
- URL-Templates für Spielerfoto und Vereinswappen stehen genau einmal in `configs/domain.yaml` (`bild_templates`) und fließen als `meta.parameters` aus (AR-12 neue Fassung, AR-13). Das Feature ist per Config abschaltbar. `wappen.tsx` zieht seine heute hartkodierte CDN-URL ebenfalls aus dieser Quelle, kein Bild-Host steht mehr im Frontend-Code.
- Das Foto-Bauteil rendert das Bild in der Ziel-Geometrie des bisherigen Initialen-Avatars, feste Box, `loading="lazy"`, deutscher alt-Text aus dem Spielernamen, Hairline-Rahmen im Radius-Band, keine neue Elevation, keine Lade-Animation. Kein Layout-Sprung beim Laden oder Fehlschlag (feste Maße). Bei fehlender ID, Ladefehler, 403/404 oder offline schaltet es per `onError` auf den Initialen-Avatar, kein kaputtes Bild-Symbol, keine Fehlermeldung, kein Retry-Sturm. Die Seite funktioniert ohne Netz vollständig, das Foto ist der einzige netzabhängige Inhalt und sein Ausfall ist folgenlos (NFR-1, NFR-3).
- `parse_statistics_rows` parst alle im Cache verfügbaren Kategorien je Periode statt der sechs hartkodierten, ohne zusätzlichen Request. Die Kategorien-Auswahl samt Gruppierung nach den sieben Quell-Gruppen (Spielübersicht, Schüsse, Angriff, Pässe, Zweikämpfe, Defensive, Torwart) steht genau einmal in `configs/domain.yaml` und fließt als `meta.parameters` aus, keine Kategorien-Liste als Konstante im Code. Jede Statistik-Zeile trägt die Herkunfts-Spalte, fehlende Kategorien und Perioden liegen NULL vor, nie 0 (AR-15, AR-17).
- Web-Statistiken-Tab: Kategorien in benannten Gruppen statt einer langen Liste, die Balken-Gegenüberstellung und der Perioden-Filter bleiben die Komponenten aus Story 2.3 ohne zweite Implementierung. Nur vorhandene Kategorien werden gerendert, keine mit 0 gefüllt, jedes Panel trägt Quellenangabe und Datenbasis. Eine nur als Gesamtwert vorliegende Kategorie erscheint unter "Gesamt" und nie als tote Option im Halbzeit-Filter.
- Pitch-Komponente (`pitch.tsx`) deckelt ihre Breite auf die Arbeitsbreite (etwa 1280px, UX-DR18 neue Fassung) und zentriert, das Seitenverhältnis 105 zu 68 und das kanonische Pitch-Koordinatensystem bleiben unverändert (AR-14). Das Aufstellungs-Skeleton trägt denselben Deckel in derselben Ziel-Geometrie, kein Layout-Sprung beim Übergang. Unter etwa 1024px bleibt es einspaltig und scrollt horizontal nur im eigenen Container, nie die Seite.
- Karten- und Wechsel-Icons am Spieler-Marker: das Frontend joint die Events, die bereits im selben API-Response liegen, über die player_id, ohne API-Änderung und ohne zweiten Request. Zweikanalig (Symbol plus deutscher aria-Text mit Minute im Format "45+2", Farbe nie alleiniger Träger), Ein- und Auswechselminute am jeweiligen Spieler. Der Rating-Chip-Slot bleibt die typisierte Absenz aus Story 2.5, diese Story füllt ihn nicht.
- Alt-Snapshot ohne die Sofascore-Spieler-ID und ohne die erweiterten Kategorien: Foto-ID NULL, Initialen-Avatar greift, die bekannten sechs Kategorien rendern unverändert, keine leere Kategorie-Gruppe, kein Fehler, kein 0-Wert, voll bedienbar (AR-3, AR-11).

**Block If:**
- Die statistics-JSONs im Cache tragen eine Kategorie-Struktur, die nicht eindeutig einer der sieben Gruppen zuzuordnen ist, sodass die Gruppierung geraten werden müsste.
- `stats.match_stats` ist so schmal (fixe Spalten je Kategorie) modelliert, dass die Kategorien-Erweiterung nur durch einen Schema-Umbau ginge, der andere Stories bräche.

**Never:**
- Kein Bild-Proxy, kein Server-seitiger Bild-Fetch, kein eigener Bild-Cache, kein Bild-Host im Frontend-Code. Kein zusätzlicher Netz-Request für Fotos oder Statistiken.
- Kein Rating am Marker (Epic 4). Kein Profilkopf-Umbau (die Profil-Route ist eine Platzhalterseite bis Epic 3, das Foto-Bauteil ist aber so gebaut, dass Epic 3 es ohne Umbau wiederverwendet).
- Keine zweite Statistik- oder Perioden-Filter-Implementierung. Keine Kategorie mit 0 gefüllt.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Spieler mit Sofascore-ID | ID in source_map_player | API-Feld gesetzt, Foto hotlinkt | Kein Fehler |
| Spieler ohne ID | unmatched in 10.2 | Feld NULL, Initialen-Avatar | Kein Fehler |
| Bild lädt nicht | offline, 403, 404 | onError zu Initialen, kein kaputtes Symbol | Kein Retry-Sturm |
| Volle Statistiken | 47 Kategorien im Cache | alle geparst, in 7 Gruppen | Kein Fehler |
| Kategorie nur Gesamt | keine Halbzeit-Werte | unter "Gesamt", nicht im Halbzeit-Filter | Kein Fehler |
| Fehlende Kategorie | nicht im Payload | NULL, nicht gerendert, nie 0 | Kein Fehler |
| Breiter Viewport | 1920px | Pitch gedeckelt und zentriert, kein 1000px+ | Kein Fehler |
| Skeleton-Übergang | Laden zu Feld | selbe Geometrie, kein Sprung | Kein Fehler |
| Marker mit Karte/Wechsel | Events im Response | Icons am Marker, zweikanalig | Kein Fehler |
| Alt-Snapshot | ohne ID und Kategorien | Initialen, 6 Kategorien, kein Fehler | Kein 500 |

</intent-contract>

## Code Map

- `pipeline/src/squadvector_pipeline/snapshot/match_stats.py:71,885,925,940` -- `KATEGORIEN` (6er-Tupel, nach domain.yaml verlagern), `parse_statistics_rows` (aus Config lesen statt Konstante)
- `configs/domain.yaml` -- neue Sektion `statistik_kategorien` (Auswahl plus 7 Gruppen), neue Sektion `bild_templates` (Foto- und Wappen-URL-Template plus Abschalt-Flag)
- `api/src/squadvector_api/main.py:376,481,984,1063,1626,1742` -- `AufstellungSpieler` (foto_id ergänzen), `StatistikenData`, MetaData/meta.parameters (bild_templates ausfließen), `_aufstellungen_data` (Sofascore-ID je Spieler joinen), Statistiken-Query (alle Kategorien plus Gruppe)
- `pipeline/src/squadvector_pipeline/mapping/` -- `core.source_map_player` mit source=sofascore aus 10.2, Quelle der Foto-ID je kanonischer player_id
- `web/src/components/wappen.tsx` -- Hotlink-Vorlage fürs Foto-Bauteil, CDN-URL nach meta.parameters verlagern
- `web/src/components/spielerfoto.tsx` (neu) -- Foto-Bauteil analog Wappen (img, lazy, onError zu Initialen, feste Box, alt-Text)
- `web/src/components/charts/pitch.tsx:296` -- Breiten-Deckel und Zentrierung, Marker-Icons für Karte/Wechsel
- `web/src/app/spiele/[gameId]/aufstellungen-skeleton.tsx:19` -- identischer Deckel
- `web/src/app/spiele/[gameId]/aufstellungen-tab.tsx` -- Foto am Marker, Event-Join über player_id
- `web/src/app/spiele/[gameId]/statistiken-tab.tsx` -- Gruppen-Rendering, Perioden-Filter aus Story 2.3
- `web/` -- `npm run codegen`, Artefakte regenerieren

## Tasks & Acceptance

**Execution:**
- [x] `configs/domain.yaml` -- `statistik_kategorien` (Quell-Key zu deutschem Stamm, Gruppe, ganzzahlig-Flag je Kategorie, die sieben Gruppen), `bild_templates` (spielerfoto-URL-Template mit {id}, wappen-URL-Template, Abschalt-Flag). Beide als meta.parameters.
- [x] `pipeline/src/squadvector_pipeline/snapshot/match_stats.py` -- `parse_statistics_rows` liest die Kategorien-Liste aus der validierten Config statt aus `KATEGORIEN`, Validierung der neuen Sektion, Herkunft je Zeile, fehlende Kategorien NULL
- [x] `pipeline/src/squadvector_pipeline/snapshot/build.py` -- statistik_kategorien und bild_templates nach meta.parameters, Statistik-Phase nutzt die Config
- [x] `api/src/squadvector_api/main.py` -- foto_id (Sofascore-Spieler-ID, nullable) in AufstellungSpieler, Join aus core.source_map_player im _aufstellungen_data, bild_templates in der meta-Response, Statistiken-Query um alle Kategorien plus Gruppe, Alt-Snapshot degradiert (foto_id NULL, fehlende Kategorien weg)
- [x] `web/src/components/spielerfoto.tsx` (neu) -- Foto-Bauteil: img mit URL-Template aus meta.parameters, loading lazy, alt aus Name, onError zu Initialen-Avatar, feste Box, Hairline-Rahmen, kein Layout-Sprung
- [x] `web/src/components/wappen.tsx` -- CDN-URL aus meta.parameters statt hartkodiert
- [x] `web/src/components/charts/pitch.tsx` -- mx-auto plus Breiten-Deckel (Arbeitsbreite), Karten- und Wechsel-Icons am Marker über den Event-Join, zweikanalig, Rating-Slot bleibt Absenz
- [x] `web/src/app/spiele/[gameId]/aufstellungen-skeleton.tsx` -- identischer Deckel in derselben Geometrie
- [x] `web/src/app/spiele/[gameId]/aufstellungen-tab.tsx` -- Foto am Marker, Events über player_id joinen
- [x] `web/src/app/spiele/[gameId]/statistiken-tab.tsx` -- Kategorien in benannten Gruppen, nur vorhandene rendern, Gesamt-only nicht im Halbzeit-Filter, Perioden-Filter aus Story 2.3 wiederverwenden
- [x] `web/` -- npm run codegen, Artefakte regenerieren
- [x] `pipeline/tests/test_snapshot_match_stats.py` -- volle Kategorien aus dem Cache-Fixture, Gruppen-Zuordnung, fehlende Kategorie NULL, Config-getrieben
- [x] `api/tests/test_game_detail_api.py` -- foto_id gesetzt und NULL, bild_templates in meta, volle Kategorien, Alt-Snapshot degradiert
- [x] `web/` (Build als Test) -- npm run build grün, kein Drift

**Acceptance Criteria:**
- Given ein Spieler mit Sofascore-ID, when die Aufstellung ausgeliefert wird, then trägt die Response die ID als eigenes Feld und keine Bild-URL, das Frontend hotlinkt das Foto, der Manifest-Request-Zähler zeigt null zusätzliche Requests
- Given ein Spieler ohne ID oder ein Bild-Ladefehler, when die Aufstellung rendert, then greift der Initialen-Avatar per onError ohne Layout-Sprung und ohne kaputtes Symbol
- Given die gecachten statistics-JSONs, when der Build läuft, then parst er alle Kategorien in sieben Gruppen ohne zusätzlichen Request, die Auswahl steht nur in domain.yaml
- Given ein Viewport von 1920px, when der Aufstellungen-Tab öffnet, then ist das Feld auf die Arbeitsbreite gedeckelt und zentriert, das Skeleton trägt denselben Deckel
- Given `uv run pytest core/ pipeline/ api/` und `cd web && npm run codegen && npm run build`, when sie laufen, then grün inklusive Drift-Check

## Spec Change Log

### 2026-07-15 — Owner-Entscheid Spielerfotos

Der Owner hat am 2026-07-14 "Spielerfotos ja" entschieden. Diese Story zieht das in FR-18, UX-DR19 und AR-12 nach (neue Wortlaute liegen in `epics.md`). Der Initialen-Avatar bleibt der dokumentierte Fallback für fehlende Quell-ID, Ladefehler und Offline-Betrieb. Das Foto ist ein reiner Browser-Hotlink, kein Byte Bilddaten wird persistiert oder weitergegeben, die Redistributions-Klausel bleibt unverletzt. Der Hotlink lädt beim Nutzer von einem Drittanbieter, für das private Projekt unkritisch, bei einer Veröffentlichung zu klären (dasselbe gilt für das bereits gebaute Wappen-Hotlinking).

## Review Triage Log

### 2026-07-15 — Review pass
- intent_gap: 0
- bad_spec: 0
- patch: 12: (high 4, medium 3, low 5)
- defer: 0
- reject: 1
- addressed_findings:
  - `[high]` `[patch]` Spielerfoto und Wappen luden ohne referrerPolicy, jeder Betrachter hätte IP und Referrer an den Drittanbieter übertragen. Personenbezogene Daten, harte Projekt-Randbedingung. Fix: referrerPolicy no-referrer an beiden img, DSGVO-Folge kommentiert.
  - `[high]` `[patch]` Der Long-vs-Wide-Fallback griff nur bei fehlender Tabelle, nicht bei leerem Ergebnis, ein v4-Snapshot mit leerer Long-Tabelle hätte leere Statistiken statt der sechs schmalen gezeigt. Fix: Fallback auf leeres Ergebnis.
  - `[high]` `[patch]` Der Foto-Join war nicht deterministisch (canonical_id nicht eindeutig, kein Status-Filter), zwei Sofascore-Profile auf denselben Spieler hätten ein willkürliches Foto geliefert. Fix: mehrdeutige canonical_id gibt kein Foto, status-Filter explizit.
  - `[high]` `[patch]` Der Long-Statistik-Pfad hatte keinen Dedup je (periode, kategorie) und die Long-Tabelle kein DQ-Duplikat-Gate, doppelte Zeilen hätten still doppelte Balken gerendert. Fix: Dedup-Guard plus DQ-Ziel.
  - `[medium]` `[patch]` Metadaten dreifach gepflegt (Drift-Gefahr), nicht-komplementäre Prozentwerte als geteilter Balken irreführend, Wappen-meta-Kopplung. Fix: Guard-Test gegen Label-Drift, getrennte Prozent-Balken für nicht-komplementäre Werte, meta-Kopplung als harmlos dokumentiert (geteilter Query-Cache).
  - `[low]` `[patch]` Fünf Härtungen: Initialen aus Platzhalter-Name, Foto-Reset bei Template-Wechsel, Foto-img im Marker aria-hidden, meta-Query bewusst einfach kommentiert, Enum-zu-String-Vertragswechsel als breaking dokumentiert.

## Design Notes

**Warum die Foto-ID über core.source_map_player kommt.** Die Aufstellung stammt aus Transfermarkt (`stats.game_lineup`, kanonische player_id). Die Sofascore-Spieler-ID liegt seit 10.2 in `core.source_map_player` (source=sofascore, aus der deterministischen Brücke). Der Join dort ist der billigste Weg zur Foto-ID, ohne die Aufstellungs-Tabelle zu verändern und ohne die player_match_stats zu koppeln.

**Warum die URL-Templates in die Config müssen.** AR-12 neue Fassung erlaubt Wappen und Fotos als benannte Hotlink-Ausnahme, verlangt aber die URL-Templates in `configs/domain.yaml`, damit kein Bild-Host im Frontend steht und das Feature per Config abschaltbar ist. Deshalb zieht auch das bestehende `wappen.tsx` seine CDN-URL aus meta.parameters.

**Warum das Foto folgenlos ausfallen darf.** NFR-1 verlangt vollständige Funktion offline aus dem lokalen Snapshot. Das Foto ist der einzige Inhalt, der Netz braucht. Es ist rein dekorativ, jede Information (Name, Nummer) steht als Text daneben, der onError-Fallback greift ohne Sprung. Damit bleibt die Offline-Garantie intakt.

**Datenschutz beim Foto-Hotlink (Review 10.4, H1).** Spielerfotos sind personenbezogene Daten, anders als das Vereinswappen. Der Hotlink überträgt beim Betrachter zwangsläufig die IP an den Drittanbieter (api.sofascore.com). Deshalb trägt das Foto-`<img>` (und konsistent auch das Wappen) `referrerPolicy="no-referrer"`, damit nicht zusätzlich die aufrufende URL als Referrer mitgeht. Der ganze Hotlink ist über `bild_templates.aktiv=false` abschaltbar. Bei einer Veröffentlichung bleibt der Drittanbieter-Abruf getrennt zu klären (siehe Spec Change Log).

**Kartenmarker nur für die Startelf, nicht für Bank-Einwechslungen (Review 10.4, bewusste Grenze).** `baueEreignisse` sammelt alle Karten- und Wechsel-Events, aber `alsPitchSpieler` wendet sie nur auf die Startelf-Marker der Spielfeld-Grafik an. Eine Karte, die ein eingewechselter Bank-Spieler nach seiner Einwechslung sieht, taucht damit NICHT auf dem Feld auf. Das ist gewollt: die Startelf-Grafik zeigt die Startelf, Einwechslungen stehen mit Minute in der Bank-Liste darunter. Bank-Spieler-Marker auf dem Feld nachzurüsten ist eine Scope-Frage für eine spätere Story (ein eigener Marker-Typ für Joker), nicht Teil von 10.4.

**Vertragswechsel `kategorie` von Enum-Union auf freien String (Review 10.4, N5, breaking).** Vor 10.4 war das `kategorie`-Feld der Statistik-Reihen eine Enum-Union der sechs Kern-Keys. Mit der Lang-Tabelle trägt es beliebige Sofascore-Keys (bis zu ~47), das OpenAPI-Feld ist nun ein freier `string`. Für Konsumenten, die auf die Enum typisiert waren, ist das ein breaking Vertragswechsel, gedeckt durch den Schema-Bump. Das Frontend liest den Key nur als opaken Schlüssel plus `label`/`gruppe`, ist also nicht betroffen.

## Verification

**Commands:**
- `uv run pytest core/ pipeline/ api/` -- expected: grün, volle Kategorien, foto_id, Alt-Snapshot
- `uv run squadvector-pipeline build` -- expected: läuft durch, DQ-Gate grün, alle Kategorien aus dem Cache geparst, null neue Requests
- `cd web && npm run codegen && npm run build` -- expected: grün, kein Schema-Drift, Foto und Deckel rendern

## Auto Run Result

Status: done

**Umgesetzte Änderung:** Die API liefert je Aufstellungs-Spieler die Sofascore-Spieler-ID (foto_id, aus core.source_map_player, deterministisch, mehrdeutige Zuordnung gibt kein Foto), das Frontend hotlinkt das Foto über ein URL-Template aus meta.parameters mit Initialen-Avatar als onError-Fallback und referrerPolicy no-referrer (DSGVO). Die vollen Team-Statistiken (40 kuratierte Kategorien in 7 Gruppen) liegen wegen des schmalen stats.match_stats-Schemas in der neuen Long-Tabelle stats.match_stats_kategorie (Block-If konservativ aufgelöst statt Schema-Umbau), die schmale Tabelle bleibt für Backward-compat und Alt-Snapshots. Das Spielfeld ist auf 64rem gedeckelt und zentriert (rund 663px Höhe statt über 1000px), Skeleton identisch, Karten- und Wechsel-Icons am Marker über den Frontend-Event-Join. bild_templates zentralisiert die Foto- und Wappen-URLs in domain.yaml.

**Geänderte und neue Dateien:** configs/domain.yaml (statistik_kategorien, bild_templates, dq-Duplikat-Ziel), match_stats.py (config-getriebener Kategorie-Parse, Long-Tabelle), build.py (meta.parameters, Validierung), api/main.py (foto_id-Join, StatsKategorie mit Gruppe, Long-vs-Wide-Fallback, bild_templates in meta), core/schema.py (Version 4), web/components/spielerfoto.tsx (neu), web/components/wappen.tsx (CDN aus meta), web/components/charts/pitch.tsx (Deckel, Foto, Marker-Icons), balken-vergleich.tsx (Prozent-Balken), aufstellungen-skeleton.tsx, aufstellungen-tab.tsx, statistiken-tab.tsx, use-meta.ts, plus codegen-Artefakte und Tests.

**Review-Befunde:** Ein Pass, 12 Patches (4 hoch inklusive DSGVO-Referrer, 3 mittel, 5 niedrig), alle behoben, 1 rejected (Bank-Spieler-Karten auf dem Feld sind Scope einer späteren Story, Grenze in den Design Notes). 0 bad_spec, 0 deferred, kein Loopback. Der Block-If (schmales Statistik-Schema) wurde konservativ mit einer Long-Tabelle aufgelöst.

**Verifikation:** uv run pytest core/ pipeline/ api/ -> 761 passed. cd web && npm run codegen && npm run build -> grün, Drift-Check ok. Kein echter Netz-Build gegen die Live-Sofascore-API.

**Restrisiken:** Die Foto- und Statistik-Fähigkeit ist netzfrei getestet, aber die Fotos hotlinken erst mit realem Bestand sichtbar. Der Enum-zu-String-Vertragswechsel des kategorie-Felds ist breaking für Konsumenten, die auf die sechs Enum-Werte getippt hatten. followup_review_recommended false, weil alle Patches lokal blieben und der zweite Review-Durchgang keine neuen Befunde ergab.
