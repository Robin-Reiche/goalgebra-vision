"""Geteilte, importierbare Test-Helfer fuer die Snapshot-Tests.

Eigenes Modul statt conftest: "conftest" ist im Gesamtlauf ueber mehrere
Packages kein eindeutiger Modulname (api/tests traegt ein eigenes).

``domain_yaml`` liefert den Inhalt einer vollstaendigen configs/domain.yaml
inklusive dq-Sektion (FR-48) und mapping-Sektion (FR-46): der Build
validiert beide vor den Checks, jede Build-Fixture braucht sie deshalb.
``seed_mapping_raw`` legt den synthetischen Roh-Bestand fuer den
Mapping-Ingest an (TM-CSVs, reep-Spiegel, ESPN-Cache) — netzfrei, der
cache-first-Ingest laedt dann nichts nach.
"""

import gzip
import json
MAPPING_SECTION_YAML = """\
mapping:
  fuzzy:
    auto: 0.92
    review: 0.80
    margin: 0.04
    weights:
      name: 0.70
      birthdate: 0.20
      club: 0.10
  audit_sample_size: 50
  register:
    competitions: [GB1, ES1, L1, IT1, FR1, L2, L3]
    min_season: 2021
"""

# Kuratierte Wettbewerbs-Sortierung (Story 2.1): der Build validiert die
# Sektion und schreibt sie nach meta.parameters.
COMPETITIONS_SECTION_YAML = """\
competitions:
  display_order: [L1, GB1]
"""

# Match-Statistiken (Story 2.3, Datenparitaet 2026-07-13): der Build
# validiert Budget, Join-Schwelle und das kuratierte Turnier-Mapping.
MATCH_STATS_SECTION_YAML = """\
match_stats:
  request_budget: 40
  fuzzy_threshold: 0.80
  tournaments:
    L1: 35
    GB1: 17
"""

# Event-Timeline (Story 2.4) und schussbasiertes Momentum (Story 10.3): der
# Build validiert Budget bzw. Halbwertszeit/Glaettung/Skala/Gewichte/Kalibrierung.
GAME_EVENTS_SECTION_YAML = """\
game_events:
  request_budget: 0
momentum:
  halbwertszeit_minuten: 8.0
  glaettung_minuten: 3
  skala: 3.0
  gewichte:
    schuss_basis: 0.3
    xg: 1.0
    tor: 0.0
    wechsel: 0.0
    rote_karte_shift: 0.8
    rote_karte_aktiv: false
  kalibrierung:
    seed: 20260715
    holdout_anteil: 0.30
"""

# Quellen-Disziplin und Roh-Cache (Story 10.1): Sperr-Codes, Fehler-Serie,
# Backfill-Budget und der Art.-9-Strip. Fenster leer (Repo-Default): kein
# Backfill-Ziel und damit auch kein Vollstaendigkeits-Befund.
SOFASCORE_SECTION_YAML = """\
sofascore:
  lineups:
    request_budget: 50
    throttle_seconds: 1.0
  shotmap:
    request_budget: 50
    throttle_seconds: 1.0
  backfill:
    request_budget: 50
    throttle_seconds: 1.0
    abort_on_status: [403, 429]
    max_fehler_serie: 10
    fenster: []
cache:
  strip_fields:
    lineups: [missingPlayers]
"""

# Spieler-Match-Statistik (Story 10.2): Positionsgruppen, Pools, Zero-vs-NULL-
# Vertrag, Rating-Schwelle und Feature-Sperrliste. Die spalten_klassen-Listen
# decken exakt die Statistik-Spalten von stats.player_match_stats ab (der
# Build validiert Vollstaendigkeit und Disjunktheit).
PLAYER_STATS_SECTION_YAML = """\
positionsgruppen:
  enum: [TW, IV, AV, DM, ZM, OM, FL, ST]
  zuordnung:
    G:
      default: TW
    D:
      default: IV
      stichworte:
        AV: [left-back, right-back, wing-back]
    M:
      default: ZM
      stichworte:
        DM: [defensive, holding]
        OM: [attacking, playmaker]
    F:
      default: ST
      stichworte:
        FL: [winger, wing]
pools:
  dimensionen: [competition_id, season, positionsgruppe]
  min_pool_size: 20
spalten_klassen:
  r1_ereigniszaehler:
    - tore
    - vorlagen
    - schuesse_aufs_tor
    - schuesse_daneben
    - schuesse_geblockt
    - paesse_gesamt
    - paesse_angekommen
    - schluesselpaesse
    - flanken_gesamt
    - flanken_angekommen
    - lange_baelle_gesamt
    - lange_baelle_angekommen
    - zweikaempfe_gewonnen
    - zweikaempfe_verloren
    - luftzweikaempfe_gewonnen
    - luftzweikaempfe_verloren
    - dribblings_versucht
    - dribblings_gewonnen
    - tacklings
    - interceptions
    - klaerungen
    - geblockte_schuesse
    - ballkontakte
    - ballverluste
    - fouls_begangen
    - gefoult
    - grosschancen_kreiert
    - grosschancen_vergeben
    - paraden
  r2_messgroessen:
    - minuten_gespielt
    - verhinderte_tore
  r3_xg_familie:
    - xg
    - xa
  ohne_xg_saisons: [2021]
rating:
  min_minutes: 20
feature_views:
  sperrliste:
    - rating
    - home_goals
    - away_goals
    - gegentore
    - tordifferenz
    - endstand
"""

# Team-Statistik-Kategorien und Bild-Hotlink-Vorlagen (Story 10.4): der Build
# validiert den Kategorie-Katalog mit Gruppen und die Foto-/Wappen-Vorlagen.
STATISTIK_KATEGORIEN_SECTION_YAML = """\
statistik_kategorien:
  gruppen: [Spielübersicht, Schüsse]
  kategorien:
    - {key: ballPossession, name: Ballbesitz, gruppe: Spielübersicht, ganzzahl: true, einheit: "%"}
    - {key: expectedGoals, name: Expected Goals (xG), gruppe: Spielübersicht, ganzzahl: false}
    - {key: totalShotsOnGoal, name: Torschüsse, gruppe: Spielübersicht, ganzzahl: true}
    - {key: shotsOnGoal, name: Schüsse aufs Tor, gruppe: Schüsse, ganzzahl: true}
    - {key: cornerKicks, name: Ecken, gruppe: Spielübersicht, ganzzahl: true}
    - {key: fouls, name: Fouls, gruppe: Spielübersicht, ganzzahl: true}
bild_templates:
  aktiv: true
  spielerfoto: "https://api.sofascore.com/api/v1/player/{id}/image"
  wappen: "https://tmssl.akamaized.net/images/wappen/{groesse}/{id}.png"
"""

# Validierte match_stats-Sektion als dict (fuer direkte Step-Tests).
MATCH_STATS_CONFIG = {
    "request_budget": 40,
    "fuzzy_threshold": 0.80,
    "tournaments": {"L1": 35, "GB1": 17},
}

# Validierter Kategorie-Katalog als Liste (fuer direkte run_match_stats-Tests).
STATISTIK_KATEGORIEN_CONFIG = [
    {"key": "ballPossession", "name": "Ballbesitz", "gruppe": "Spielübersicht",
     "gruppe_reihenfolge": 0, "einheit": "%", "ganzzahl": True, "reihenfolge": 0},
    {"key": "expectedGoals", "name": "Expected Goals (xG)", "gruppe": "Spielübersicht",
     "gruppe_reihenfolge": 0, "einheit": None, "ganzzahl": False, "reihenfolge": 1},
    {"key": "totalShotsOnGoal", "name": "Torschüsse", "gruppe": "Spielübersicht",
     "gruppe_reihenfolge": 0, "einheit": None, "ganzzahl": True, "reihenfolge": 2},
    {"key": "shotsOnGoal", "name": "Schüsse aufs Tor", "gruppe": "Schüsse",
     "gruppe_reihenfolge": 1, "einheit": None, "ganzzahl": True, "reihenfolge": 3},
    {"key": "cornerKicks", "name": "Ecken", "gruppe": "Spielübersicht",
     "gruppe_reihenfolge": 0, "einheit": None, "ganzzahl": True, "reihenfolge": 4},
    {"key": "fouls", "name": "Fouls", "gruppe": "Spielübersicht",
     "gruppe_reihenfolge": 0, "einheit": None, "ganzzahl": True, "reihenfolge": 5},
]

# Validierte sofascore-Sektion als dict (fuer direkte Step-/Backfill-Tests).
SOFASCORE_CONFIG = {
    "lineups": {"request_budget": 50, "throttle_seconds": 1.0},
    "shotmap": {"request_budget": 50, "throttle_seconds": 1.0},
    "backfill": {
        "request_budget": 50,
        "throttle_seconds": 1.0,
        "abort_on_status": [403, 429],
        "max_fehler_serie": 10,
        "fenster": [],
    }
}

STRIP_FIELDS = {"lineups": ["missingPlayers"]}

# Validierte mapping-Sektion als dict (fuer direkte run_ingest/Engine-Tests).
MAPPING_CONFIG = {
    "fuzzy": {
        "auto": 0.92,
        "review": 0.80,
        "margin": 0.04,
        "weights": {"name": 0.70, "birthdate": 0.20, "club": 0.10},
    },
    "audit_sample_size": 50,
    "register": {
        "competitions": ["GB1", "ES1", "L1", "IT1", "FR1", "L2", "L3"],
        "min_season": 2021,
    },
}


DQ_SECTION_YAML = """\
dq:
  duplicates:
    severity: kritisch
    max_duplicates: 0
    targets:
      - table: meta.coverage
        key_columns: [source, league, season, reader, field]
  minutes_sum:
    severity: unkritisch
    targets:
      - table: stats.player_season_stats
        player_column: player_id
        season_column: season
        minutes_column: minutes
        min_minutes: 0
        max_minutes: 6000
  null_semantics:
    severity: unkritisch
    targets:
      - table: stats.player_season_stats
        column: minutes
        max_zero_share: 0.25
  outliers:
    severity: unkritisch
    targets:
      - table: meta.coverage
        column: fill_rate
        min: 0.0
        max: 1.0
        severity: kritisch
  completeness:
    severity: kritisch
    targets:
      - table: stats.match_stats
        game_column: game_id
        min_coverage: 0.90
"""


def domain_yaml(
    keep_last: int = 3,
    dq_section: str = DQ_SECTION_YAML,
    mapping_section: str = MAPPING_SECTION_YAML,
    competitions_section: str = COMPETITIONS_SECTION_YAML,
    match_stats_section: str = MATCH_STATS_SECTION_YAML,
    statistik_kategorien_section: str = STATISTIK_KATEGORIEN_SECTION_YAML,
    game_events_section: str = GAME_EVENTS_SECTION_YAML,
    sofascore_section: str = SOFASCORE_SECTION_YAML,
    player_stats_section: str = PLAYER_STATS_SECTION_YAML,
) -> str:
    """domain.yaml-Inhalt fuer Test-Fixtures (Coverage-Grenzen wie im Repo).

    ``game_events_section`` traegt Budget 0: die Build-Fixtures halten den
    Events-Schritt netzfrei (kein Sofascore-Abruf), der TM-Download laeuft
    ohnehin nur bei fehlender Cache-Datei. ``sofascore_section`` traegt ein
    leeres Backfill-Fenster (Repo-Default): der Vollstaendigkeits-Check meldet
    damit "nicht anwendbar" statt eines Befunds.
    """
    return (
        "coverage:\n  voll: 0.90\n  teilweise: 0.30\n"
        f"snapshot_keep_last: {keep_last}\n"
        + dq_section
        + mapping_section
        + competitions_section
        + match_stats_section
        + statistik_kategorien_section
        + game_events_section
        + sofascore_section
        + player_stats_section
    )


def _gz_csv(path, header: str, rows: list[str]) -> None:
    payload = "\n".join([header, *rows]) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(payload.encode("utf-8")))


def _csv(path, header: str, rows: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join([header, *rows]) + "\n", encoding="utf-8")


def _espn_event(
    event_id,
    date,
    home_id,
    home_name,
    away_id,
    away_name,
    status=None,
    home_score=None,
    away_score=None,
) -> dict:
    """ESPN-Schedule-Event; ``status``/Scores sind optional (Story 2.1)."""
    home = {"homeAway": "home", "team": {"id": str(home_id), "name": home_name}}
    away = {"homeAway": "away", "team": {"id": str(away_id), "name": away_name}}
    if home_score is not None:
        home["score"] = str(home_score)
    if away_score is not None:
        away["score"] = str(away_score)
    event = {
        "id": str(event_id),
        "date": date,
        "competitions": [{"competitors": [home, away]}],
    }
    if status is not None:
        event["status"] = status
    return event


def espn_status(name, state, completed, display_clock=None, period=None) -> dict:
    """ESPN-status-Objekt fuer Test-Events (Struktur der Schedule-JSONs)."""
    status: dict = {"type": {"name": name, "state": state, "completed": completed}}
    if display_clock is not None:
        status["displayClock"] = display_clock
    if period is not None:
        status["period"] = period
    return status


def seed_mapping_raw(data_dir) -> None:
    """Synthetischer Mapping-Roh-Bestand: 2 Spieler, 2 Vereine, 1 Spiel.

    Der ESPN-Cache traegt dasselbe Spiel (Datum + Teams), reep brueckt einen
    Spieler und einen Verein per key_transfermarkt; das zweite ESPN-Team hat
    keine Bruecke und landet ueber Fuzzy zwischen den Schwellen (review),
    das Spiel bleibt dadurch unmatched.
    """
    tm = data_dir / "raw" / "transfermarkt"
    _gz_csv(
        tm / "players.csv.gz",
        "player_id,name,first_name,last_name,date_of_birth,position,sub_position,"
        "current_club_id,current_club_name,current_club_domestic_competition_id,"
        "country_of_citizenship,market_value_in_eur,last_season,player_code",
        [
            "10,Jamal Musiala,Jamal,Musiala,2003-02-26,Midfield,Attacking Midfield,"
            "27,FC Bayern München,L1,Germany,140000000,2024,jamal-musiala",
            "11,Florian Wirtz,Florian,Wirtz,2003-05-03,Midfield,Attacking Midfield,"
            "15,Bayer 04 Leverkusen,L1,Germany,140000000,2024,florian-wirtz",
            # Ausserhalb des Scopes: falsche Liga bzw. zu alte last_season.
            "12,Alt Spieler,Alt,Spieler,1980-01-01,Attack,,99,Alt FC,L1,Germany,0,2019,alt",
            "13,Andere Liga,Andere,Liga,2000-01-01,Attack,,88,US Club,MLS1,USA,0,2024,andere",
        ],
    )
    _gz_csv(
        tm / "clubs.csv.gz",
        "club_id,club_code,name,domestic_competition_id,stadium_name,last_season",
        [
            "27,fc-bayern-munchen,FC Bayern München,L1,Allianz Arena,2024",
            "15,bayer-04-leverkusen,Bayer 04 Leverkusen,L1,BayArena,2024",
            "77,us-club,US Club,MLS1,Somewhere Field,2024",
        ],
    )
    _gz_csv(
        tm / "games.csv.gz",
        "game_id,competition_id,season,round,date,home_club_id,away_club_id,"
        "home_club_name,away_club_name,competition_type",
        [
            "500,L1,2024,1. Matchday,2024-08-24,27,15,"
            "FC Bayern München,Bayer 04 Leverkusen,domestic_league",
            "501,MLS1,2024,1. Matchday,2024-08-25,77,77,US Club,US Club,domestic_league",
            "502,L1,2019,1. Matchday,2019-08-24,27,15,"
            "FC Bayern München,Bayer 04 Leverkusen,domestic_league",
        ],
    )
    _gz_csv(
        tm / "game_events.csv.gz",
        "game_event_id,date,game_id,minute,type,club_id,club_name,player_id,"
        "description,player_in_id,player_assist_id",
        [
            # Ein Tor im Register-Spiel 500 (Story 2.4): der Events-Schritt
            # findet die Datei im Cache und laedt nichts nach (netzfrei).
            'e1,2024-08-24,500,23,Goals,27,FC Bayern München,10,'
            '", Right-footed shot, 1:0",,11',
        ],
    )
    _gz_csv(
        tm / "game_lineups.csv.gz",
        "game_lineups_id,date,game_id,player_id,club_id,player_name,type,"
        "position,number,team_captain",
        [
            # Aufstellungs-Zeilen im Register-Spiel 500 (Story 2.5): die
            # Lineups-Phase findet die Datei im Cache und laedt nichts nach
            # (netzfrei). Spieler 10 existiert im Register, 20 wird
            # nachgetragen.
            "l1,2024-08-24,500,10,27,Jamal Musiala,starting_lineup,"
            "Attacking Midfield,42,0",
            "l2,2024-08-24,500,20,27,Manuel Neuer,starting_lineup,Goalkeeper,1,1",
            "l3,2024-08-24,500,21,15,Ersatz Mann,substitutes,Centre-Forward,9,0",
        ],
    )
    _gz_csv(
        tm / "competitions.csv.gz",
        "competition_id,competition_code,name,sub_type,type,country_id,"
        "country_name,domestic_league_code,confederation",
        [
            "L1,bundesliga,bundesliga,first_tier,domestic_league,40,Germany,L1,europa",
            "GB1,premier-league,premier-league,first_tier,domestic_league,189,"
            "England,GB1,europa",
            # Ausserhalb des Register-Scopes: faellt aus core.competition raus.
            "MLS1,major-league-soccer,major-league-soccer,first_tier,"
            "domestic_league,184,United States,MLS1,europa",
        ],
    )
    reep = data_dir / "raw" / "reep"
    _csv(
        reep / "people.csv",
        "reep_id,key_wikidata,type,name,date_of_birth,key_transfermarkt,key_espn,"
        "key_sofascore",
        [
            # key_sofascore (Story 10.2) brueckt die Sofascore-Spieler-ID auf das
            # kanonische Register (Weg 1 der Spieler-Bruecke): 934099 -> TM 10.
            "reep_p1,Q1,player,Jamal Musiala,2003-02-26,10,,934099",
            "reep_p2,Q2,coach,Trainer Zehn,1970-01-01,10,,",  # Coach-Zeile: gefiltert
            "reep_p3,Q3,player,Unbekannt Anders,1999-09-09,999999,,",  # nicht im Register
        ],
    )
    _csv(
        reep / "teams.csv",
        "reep_id,key_wikidata,name,country,stadium,key_transfermarkt,key_espn",
        [
            "reep_t1,Q10,Bayern Munich,Germany,Allianz Arena,27,132",
            "reep_t2,Q11,Some Other FC,England,,54321,",
        ],
    )
    espn_dir = data_dir / "raw" / "data" / "ESPN"
    espn_dir.mkdir(parents=True, exist_ok=True)
    (espn_dir / "Schedule_ger.1_20240824.json").write_text(
        json.dumps(
            {
                "events": [
                    _espn_event(
                        "900", "2024-08-24T16:30Z", "132", "Bayern Munich",
                        "131", "Bayer Leverkusen",
                    )
                ]
            }
        ),
        encoding="utf-8",
    )
