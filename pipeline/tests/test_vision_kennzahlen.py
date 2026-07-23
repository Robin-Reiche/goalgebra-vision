"""Kennzahlen-Aggregation (Story 8.3B).

Gerechnet wird auf konstruierten Positions-Frames statt auf einem Video:
die I/O-Matrix der Spec beschreibt Zahlen, keine Bilder. Bekannte Strecke,
bekannte Zeit, bekanntes Ergebnis.
"""

import dataclasses

import pytest

np = pytest.importorskip("numpy")
pl = pytest.importorskip("polars")

from squadvector_core import vision  # noqa: E402
from squadvector_pipeline.vision import kennzahlen as kz  # noqa: E402
from squadvector_pipeline.vision import tracking  # noqa: E402

from test_vision_preflight import vision_config  # noqa: E402


def _config(**aggregation):
    basis = vision_config()
    if not aggregation:
        return basis
    return vision_config(
        aggregation=dataclasses.replace(basis.aggregation, **aggregation)
    )


def _zeile(frame, zeit_s, track_id, klasse, team, x_m, y_m):
    return {
        "frame": frame,
        "zeit_s": zeit_s,
        "track_id": track_id,
        "klasse": klasse,
        "team": team,
        "x_m": x_m,
        "y_m": y_m,
        "angriffsrichtung": None,
    }


def _positionen(zeilen):
    return pl.DataFrame(zeilen, schema=kz._positions_schema(pl))


def _team(positionen):
    """team_kennzahlen mit frames_verarbeitet = Zahl der eindeutigen Frames."""
    fv = positionen["frame"].n_unique() if positionen.height else 0
    return kz.team_kennzahlen(positionen, _config(), fv, np, pl)


def _bahn(track_id, xs, *, dt=0.5, y=34.0, team="a", klasse=kz.KLASSE_SPIELER, start=0):
    return [
        _zeile(start + i, (start + i) * dt, track_id, klasse, team, x, y)
        for i, x in enumerate(xs)
    ]


def test_klassen_vokabular_stimmt_mit_tracking_ueberein():
    """kennzahlen fuehrt die Klassen-Strings eigen (Zirkel-Vermeidung).

    Ohne diesen Guard koennte tracking.py sie umbenennen und die Aggregation
    filterte still ins Leere.
    """
    assert kz.KLASSE_SPIELER == tracking.KLASSE_SPIELER
    assert kz.KLASSE_BALL == tracking.KLASSE_BALL


# --- Track-Kennzahlen -------------------------------------------------------


def test_bekannte_strecke_ergibt_erwartete_distanz_und_spitze():
    """Konstante 5,5 m/s auf zehn Positionen im Abstand 0,5 s.

    Die Glaettung staucht die beiden Randschritte auf das verfuegbare
    Fenster; die gehaltene Distanz ist deshalb die geglaettete Strecke, nicht
    die rohe. Genau das ist der Zweck: Rohdifferenzen fragmentierter Tracks
    summieren sich zu viel zu hoher Distanz.
    """
    positionen = _positionen(_bahn(1, [10.0 + i * 2.75 for i in range(10)]))
    ergebnis = kz.track_kennzahlen(positionen, _config(), 10, np, pl)
    assert ergebnis.height == 1
    zeile = ergebnis.row(0, named=True)
    assert zeile["distanz_m"] == pytest.approx(19.25)
    assert zeile["geschwindigkeit_spitze_m_s"] == pytest.approx(5.5)
    assert zeile["geschwindigkeit_schnitt_m_s"] == pytest.approx(19.25 / 4.5)
    assert zeile["verworfene_schritte"] == 0
    assert zeile["abdeckung"] == pytest.approx(1.0)
    assert zeile["positionen"] == 10
    assert zeile["team"] == "a"


def test_sprint_zaehlt_an_der_schwelle_und_knapp_darunter_nicht():
    an_der_schwelle = _positionen(_bahn(1, [10.0 + i * 2.75 for i in range(10)]))
    darunter = _positionen(_bahn(1, [10.0 + i * 2.70 for i in range(10)]))
    config = _config()
    assert config.aggregation.sprint_min_geschwindigkeit_m_s == 5.5
    assert kz.track_kennzahlen(an_der_schwelle, config, 10, np, pl).row(0, named=True)[
        "sprints"
    ] == 1
    knapp = kz.track_kennzahlen(darunter, config, 10, np, pl).row(0, named=True)
    assert knapp["geschwindigkeit_spitze_m_s"] == pytest.approx(5.4)
    assert knapp["sprints"] == 0


def test_zu_kurze_episode_ist_kein_sprint():
    """Ein einzelner schneller Schritt à 0,5 s reisst die Mindestdauer von 1,0 s.

    Erst die zweite zusammenhaengende Episode erreicht sie: die Zaehlung
    haengt an der Dauer, nicht am Spitzenwert.
    """
    config = _config(glaettung_fenster_frames=1)
    kurz = _positionen(_bahn(1, [10.0, 10.5, 11.0, 14.0, 14.5, 15.0], dt=0.5))
    lang = _positionen(_bahn(1, [10.0, 10.5, 11.0, 14.0, 17.0, 17.5], dt=0.5))
    zeile = kz.track_kennzahlen(kurz, config, 6, np, pl).row(0, named=True)
    assert zeile["geschwindigkeit_spitze_m_s"] == pytest.approx(6.0)
    assert zeile["sprints"] == 0
    assert kz.track_kennzahlen(lang, config, 6, np, pl).row(0, named=True)["sprints"] == 1


def test_positionssprung_wird_verworfen_und_gezaehlt():
    """Der Deckel verwirft den Schritt, er setzt ihn nicht auf 0.

    Ohne Glaettung, damit der Sprung als EIN Schritt sichtbar bleibt: der
    gleitende Mittelwert verteilte ihn sonst ueber das ganze Fenster.
    """
    positionen = _positionen(_bahn(1, [10.0, 11.0, 12.0, 60.0, 61.0], dt=0.5))
    zeile = kz.track_kennzahlen(
        positionen, _config(glaettung_fenster_frames=1), 5, np, pl
    ).row(0, named=True)
    assert zeile["verworfene_schritte"] == 1
    assert zeile["distanz_m"] == pytest.approx(3.0)
    assert zeile["geschwindigkeit_schnitt_m_s"] == pytest.approx(2.0)
    assert zeile["geschwindigkeit_spitze_m_s"] == pytest.approx(2.0)


def test_track_mit_einer_position_hat_null_geschwindigkeiten():
    positionen = _positionen(_bahn(1, [10.0]))
    zeile = kz.track_kennzahlen(positionen, _config(), 20, np, pl).row(0, named=True)
    assert zeile["distanz_m"] == 0.0
    assert zeile["geschwindigkeit_schnitt_m_s"] is None
    assert zeile["geschwindigkeit_spitze_m_s"] is None
    assert zeile["sprints"] == 0
    assert zeile["abdeckung"] == pytest.approx(0.05)


def test_abdeckung_ist_null_ohne_verarbeitete_frames():
    """null heisst unbekannt, nie 0 (AR-11)."""
    positionen = _positionen(_bahn(1, [10.0, 11.0]))
    zeile = kz.track_kennzahlen(positionen, _config(), 0, np, pl).row(0, named=True)
    assert zeile["abdeckung"] is None


def test_leere_positionen_liefern_das_leere_schema():
    leer = kz.track_kennzahlen(_positionen([]), _config(), 10, np, pl)
    assert leer.height == 0
    assert tuple(leer.columns) == kz.TRACK_KENNZAHLEN_SPALTEN


# --- Angriffsrichtung -------------------------------------------------------


def test_angriffsrichtung_folgt_dem_kleineren_mittleren_x():
    positionen = _positionen(
        _bahn(1, [10.0, 12.0], team="a") + _bahn(2, [90.0, 92.0], team="b")
    )
    assert kz.angriffsrichtung(positionen, pl) == {"a": "rechts", "b": "links"}


def test_angriffsrichtung_ist_null_bei_zu_nahen_mittelwerten():
    positionen = _positionen(
        _bahn(1, [50.0, 50.0], team="a") + _bahn(2, [50.5, 50.5], team="b")
    )
    assert kz.angriffsrichtung(positionen, pl) == {"a": None, "b": None}


def test_angriffsrichtung_ist_null_bei_nur_einem_team():
    positionen = _positionen(_bahn(1, [10.0, 12.0], team="a"))
    assert kz.angriffsrichtung(positionen, pl) == {"a": None}


# --- Positionen -------------------------------------------------------------

# Frontale Probe-Homographie: 10 px = 1 m, Bild-y gespiegelt.
_KALIBRIERUNG = {
    "segmente": [
        {
            "x_von": 0.0,
            "x_bis": 1050.0,
            "matrix": [[0.1, 0.0, 0.0], [0.0, -0.1, vision.PITCH_BREITE_M], [0.0, 0.0, 1.0]],
        }
    ],
    "ueberlappung_px": 0.0,
}


def _tracks(zeilen):
    return pl.DataFrame(
        zeilen,
        schema={
            "frame": pl.Int64,
            "zeit_s": pl.Float64,
            "track_id": pl.Int64,
            "klasse": pl.Utf8,
            "team": pl.Utf8,
            "bbox_x": pl.Float64,
            "bbox_y": pl.Float64,
            "bbox_w": pl.Float64,
            "bbox_h": pl.Float64,
        },
    )


def _track_zeile(frame, track_id, team, bbox_x, bbox_y):
    return {
        "frame": frame,
        "zeit_s": frame * 0.5,
        "track_id": track_id,
        "klasse": kz.KLASSE_SPIELER,
        "team": team,
        "bbox_x": bbox_x,
        "bbox_y": bbox_y,
        "bbox_w": 20.0,
        "bbox_h": 50.0,
    }


def test_positionen_projizieren_den_fusspunkt_und_tragen_die_angriffsrichtung():
    tracks = _tracks(
        [
            _track_zeile(0, 1, "a", 100.0, 200.0),
            _track_zeile(1, 1, "a", 100.0, 200.0),
            _track_zeile(0, 2, "b", 900.0, 200.0),
            _track_zeile(1, 2, "b", 900.0, 200.0),
        ]
    )
    ergebnis = kz.positionen(tracks, _KALIBRIERUNG, [], _config(), np, pl)
    assert tuple(ergebnis.columns) == kz.POSITIONEN_SPALTEN
    erste = ergebnis.row(0, named=True)
    # Fusspunkt = (100 + 20/2, 200 + 50) = (110, 250) px -> (11 m, 43 m)
    assert erste["x_m"] == pytest.approx(11.0)
    assert erste["y_m"] == pytest.approx(43.0)
    assert erste["angriffsrichtung"] == "rechts"
    assert ergebnis.filter(pl.col("team") == "b")["angriffsrichtung"][0] == "links"
    assert "player_id" not in ergebnis.columns


def test_leere_tracks_liefern_das_leere_positions_schema():
    leer = kz.positionen(_tracks([]), _KALIBRIERUNG, [], _config(), np, pl)
    assert leer.height == 0
    assert tuple(leer.columns) == kz.POSITIONEN_SPALTEN


# --- Team-Kennzahlen --------------------------------------------------------


def _ball(frame, zeit_s, x_m, y_m, track_id=99):
    return _zeile(frame, zeit_s, track_id, kz.KLASSE_BALL, None, x_m, y_m)


def test_ballbesitz_ignoriert_frames_ohne_ball():
    """Zeitraeume ohne Ball fliessen nicht ein und werden nicht mit 0 gefuellt."""
    zeilen = []
    for frame in range(10):
        zeilen.append(_zeile(frame, frame * 0.2, 1, kz.KLASSE_SPIELER, "a", 10.5, 34.0))
        zeilen.append(_zeile(frame, frame * 0.2, 2, kz.KLASSE_SPIELER, "b", 50.5, 34.0))
    zeilen += [_ball(0, 0.0, 10.0, 34.0), _ball(1, 0.2, 10.0, 34.0)]
    zeilen += [_ball(2, 0.4, 50.0, 34.0), _ball(3, 0.6, 50.0, 34.0)]
    ergebnis = _team(_positionen(zeilen))
    assert ergebnis["ball_abdeckung_anteil"] == pytest.approx(0.4)
    assert ergebnis["frames_verarbeitet"] == 10
    assert ergebnis["frames_mit_ballbesitz"] == 4
    anteile = {t["team"]: t["ballbesitz_anteil"] for t in ergebnis["teams"]}
    assert anteile == {"a": pytest.approx(0.5), "b": pytest.approx(0.5)}
    assert ergebnis["hinweis"] is None


def test_ohne_ballzeilen_sind_alle_teamwerte_null_mit_hinweis():
    zeilen = []
    for frame in range(4):
        zeilen.append(_zeile(frame, frame * 0.2, 1, kz.KLASSE_SPIELER, "a", 10.0, 34.0))
        zeilen.append(_zeile(frame, frame * 0.2, 2, kz.KLASSE_SPIELER, "b", 90.0, 34.0))
    ergebnis = _team(_positionen(zeilen))
    assert ergebnis["ball_abdeckung_anteil"] == 0.0
    for eintrag in ergebnis["teams"]:
        assert eintrag["ballbesitz_anteil"] is None
        assert eintrag["paesse"] is None
        assert eintrag["schuesse"] is None
    assert "null" in ergebnis["hinweis"]


def test_ball_ohne_spieler_in_reichweite_laesst_den_ballbesitz_null():
    """Der Ball liegt frei: 0 von 0 zugeordneten Frames ist nicht bewertbar."""
    zeilen = [
        _zeile(0, 0.0, 1, kz.KLASSE_SPIELER, "a", 10.0, 34.0),
        _zeile(1, 0.2, 1, kz.KLASSE_SPIELER, "a", 10.0, 34.0),
        _ball(0, 0.0, 90.0, 10.0),
        _ball(1, 0.2, 90.0, 10.0),
    ]
    ergebnis = _team(_positionen(zeilen))
    assert ergebnis["frames_mit_ballbesitz"] == 0
    assert ergebnis["teams"][0]["ballbesitz_anteil"] is None
    # Der Ball IST erkannt: 0 Paesse und 0 Schuesse sind eine Messung, kein Rateschritt.
    assert ergebnis["teams"][0]["paesse"] == 0


def _pass_zeilen(ziel_x: float):
    """Ball wandert von Spieler 1 zu Spieler 2 desselben Teams."""
    zeilen = []
    for frame, zeit in ((0, 0.0), (1, 0.2), (2, 0.4)):
        zeilen.append(_zeile(frame, zeit, 1, kz.KLASSE_SPIELER, "a", 20.5, 34.0))
        zeilen.append(_zeile(frame, zeit, 2, kz.KLASSE_SPIELER, "a", ziel_x + 0.5, 34.0))
    zeilen.append(_ball(0, 0.0, 20.0, 34.0))
    zeilen.append(_ball(1, 0.2, (20.0 + ziel_x) / 2.0, 34.0))
    zeilen.append(_ball(2, 0.4, ziel_x, 34.0))
    return zeilen


def test_pass_wird_erkannt_und_zu_kurzer_ballweg_nicht():
    weit = _team(_positionen(_pass_zeilen(30.0)))
    assert weit["teams"][0]["paesse"] == 1
    # 24 m minus 20 m = 4 m < pass_min_distanz_m (5 m): Dribbling, kein Pass.
    kurz = _team(_positionen(_pass_zeilen(24.0)))
    assert kurz["teams"][0]["paesse"] == 0


def test_besitzerwechsel_zwischen_teams_ist_kein_pass():
    zeilen = _pass_zeilen(30.0)
    for zeile in zeilen:
        if zeile["track_id"] == 2:
            zeile["team"] = "b"
    ergebnis = _team(_positionen(zeilen))
    assert {t["team"]: t["paesse"] for t in ergebnis["teams"]} == {"a": 0, "b": 0}


def _schuss_zeilen(richtung_y: float):
    """Ball verlaesst den Fuss von Spieler 1 mit 15 m/s Richtung Grundlinie."""
    return [
        _zeile(0, 0.0, 1, kz.KLASSE_SPIELER, "a", 89.9, 34.0),
        _zeile(1, 0.2, 1, kz.KLASSE_SPIELER, "a", 89.9, 34.0),
        _ball(0, 0.0, 90.0, 34.0),
        _ball(1, 0.2, 93.0, 34.0 + richtung_y),
    ]


def test_schuss_wird_erkannt_und_am_tor_vorbei_nicht():
    aufs_tor = _team(_positionen(_schuss_zeilen(0.0)))
    assert aufs_tor["teams"][0]["schuesse"] == 1
    assert aufs_tor["schuesse_ohne_team"] == 0
    # Dieselbe Geschwindigkeit, aber die Verlaengerung kreuzt bei y = 46 m.
    daneben = _team(_positionen(_schuss_zeilen(3.0)))
    assert daneben["teams"][0]["schuesse"] == 0


def test_langsamer_ball_richtung_tor_ist_kein_schuss():
    zeilen = _schuss_zeilen(0.0)
    zeilen[-1]["x_m"] = 91.0  # 1 m in 0,2 s = 5 m/s, unter der Schuss-Schwelle
    ergebnis = _team(_positionen(zeilen))
    assert ergebnis["teams"][0]["schuesse"] == 0
