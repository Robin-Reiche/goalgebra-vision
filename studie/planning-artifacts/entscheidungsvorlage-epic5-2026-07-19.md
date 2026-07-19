# Entscheidungsvorlage Epic 5 (geparkt, Stand 2026-07-19)

Status: ausgearbeitet, nicht abgenommen. Geparkt wegen Kurswechsel auf Vision-first (2026-07-19).
Zweck: die vier vor Epic-5-Story-Loops einzufrierenden Entscheidungen, ausgearbeitet aus Coverage-Report (Voll-Backfill, Stand 2026-07-16), ARCHITECTURE-SPINE.md, epics.md und configs/domain.yaml. Bei Wiederaufnahme von Epic 5: abnicken oder korrigieren, dann in epics.md und configs/domain.yaml eintragen, erst danach create-story 5.1.

## D1: Surrogate-game_key als Enabler-Story 5.0

Neue Story 5.0 vor 5.1: kommende Partien als Spine-Zeilen aus ESPN read_schedule. game_key ist die Transfermarkt-game_id wenn vorhanden, sonst deterministischer Surrogate-String `SG-{wettbewerb}-{datum}-{home_club_id}-{away_club_id}` (Club-IDs sind kanonische TM-Integer). Merge-Regel: taucht die TM-game_id spaeter auf, entsteht eine append-only Mapping-Entscheidung Surrogate -> game_id (AD-4-Muster). Eingefrorene Ledger-Zeilen behalten den Surrogate, die kanonische Lesesicht loest beim Read auf, ml-Artefakte heilen beim Rebuild. Bei Spielverlegung entscheidet der reale Anpfiff, der alte Surrogate wird per Mapping-Entscheidung verworfen.

Begruendung: Inventur-Befund 2026-07-11: 0 kommende TM-game_ids, games-Tabelle endet 2026-07-06, Upstream-Scraper teilweise rot. Spine-Defer Z.254 schreibt den Surrogate vor der Vorhersage-Baustufe vor. Deterministischer String ist rebuild-stabil ohne Zusatztabelle (AD-3) und kollidiert nie mit TM-Integern.

Zusatz-AC: ESPN-Inventur auf die vier fehlenden Liga-Slugs ausweiten (auf Platte liegt nur ger.1, Saisons 2024/2025).

## D2: Feature-Set v1 und Split-Grenzen

Splits (ganze Saisons, vier getrennt manifestierte Zeitraeume gemaess AD-5):
- Train: 2021 + 2022
- Validierung: 2023
- Kalibrierung: 2024
- Holdout-Test: 2025
- Laufende Live-Evaluation ab Snapshot-Stichtag (Saison 2026/27)

Alle fuenf Saisons laut Coverage komplett (8.908 Spiele im TM-Spine, Sofascore-Fuellgrade 91,5 bis 100 %).

Feature-Set v1 (alles mit Cutoff, nur aus Feature-Views): Pre-Match-Elo beider Teams plus Differenz, Form letzte 5 Spiele (Punkte, Tordifferenz aus TM-Spine), Tabellenposition (TM), Heim-Flag, Rolling-xG-Differenz letzte 5 (Sofascore-Shotmap, Saison 2021 typisierte NULL via ohne_xg_saisons), Rolling-Schuesse-aufs-Tor (Sofascore-Statistics), Ruhetage seit letztem Spiel. Target FTR aus dem TM-Spine lebt AUSSERHALB der Feature-Views als Label-Join im Training, feature_views.sperrliste bleibt unangetastet bindend.

Als ACs in 5.1 aufzunehmen (Luecken aus der Verifikation):
1. ClubElo liegt roh nur als 5 Jahres-Stichtage vor: read_by_date-Backfill je Spieltag noetig fuer spieltagsgenaue Elo-Features und die Elo-only-Baseline.
2. Shotmap und Lineups (je 8.906 Cache-Dateien) haben keine verprobte Coverage-Zeile: Fuellgrad vor dem Training nachverproben.
3. MatchHistory-Quoten-Backfill (25 CSVs) ist nicht gelaufen, deckt Story 5.4 laut ihren ACs selbst ab (Fork-Fix 1e62271 verifiziert).

## D3: domain.yaml-Startwerte, neue Sektion vorhersage

```yaml
vorhersage:
  wettbewerbe: [L1, GB1, ES1, IT1, FR1]   # definiert "abgedeckte Wettbewerbe" (D4)
  mindestspiele: 5          # je Team im Feature-Fenster, darunter no_prediction
  rundung_prozentpunkte: 1  # FR-13: Summe 100 % +/- 1 Punkt
  konfidenz_stufen:         # auf max. Tendenz-Wahrscheinlichkeit
    hoch: 0.60
    mittel: 0.45            # darunter: niedrig
  kalibrierung: isotonic    # nur auf dem Kalibrierungs-Split
  splits:
    train: [2021, 2022]
    validierung: [2023]
    kalibrierung: [2024]
    test: [2025]
  baseline:
    heimvorteil: basisraten_train         # konstante 1X2-Raten des Trainingszeitraums
    elo_only: multinomial_logit_elo_diff  # nur Elo-Differenz, Fit auf Train
```

Mindestspiele 5 folgt dem Spine-Praezedenzfall (Fokus-Spieler-Mindestbasis fuenf Spiele) und dem Form-Fenster. Konfidenz-Stufen bewusst grob, Feinjustierung nach Backtest. Festlegung: Partien unter der Schwelle bekommen den Absenz-Typ no_prediction (AC epics.md:1658), below_threshold bleibt ungenutzt. Einbau braucht drei Anbauten in build.py: validate-Aufruf in load_domain_config, json.dumps-Zeile, meta.parameters-INSERT.

## D4: L2/L3 als Post-MVP typisierte Absenz

L2/L3 bleiben im Register (mapping.register.competitions) und in der Anzeige-Reihenfolge, kommen aber nicht in vorhersage.wettbewerbe, nicht in match_stats.tournaments und nicht ins Backfill-Fenster. Forecast-Oberflaechen liefern not_covered mit deutschem Erklaertext ("Wettbewerb ohne Spiel-Spine, Prognosen geplant nach Anbindung der Transfermarkt-API"). Sofascore-IDs 44/491 (live verifiziert 2026-07-16) nur als Kommentar in domain.yaml dokumentieren. Post-MVP-Pfad: self-hosted transfermarkt-api (Spine Z.210, deferred).

Begruendung: Blocker ist nicht Sofascore, sondern der fehlende Spiel-Spine (TM-Dataset traegt fuer L2/L3 weder Spiele noch Vereine). Der neue wettbewerbe-Key macht den bisher undefinierten Begriff "abgedeckte Wettbewerbe" aus den Epic-5-ACs erstmals kanonisch.
