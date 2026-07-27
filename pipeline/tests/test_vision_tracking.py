"""Tracking-Voll-Lauf (Story 8.2, T-8.5).

Testmaterial ist synthetisch: mit cv2 gezeichnete Frames, Rasen plus
Rechtecke in zwei Trikotfarben. Das echte Referenzvideo ist 2,78 GB gross
und darf keine Test-Fixture werden.

Der Detektor wird per Monkeypatch ersetzt (``FakeDetektor``), nicht
geladen: ein 200-MB-Modell gehoert in keine Test-Suite. Geprueft wird die
Job-Mechanik (Phasen, Fortschritt, Abbruch, Fehlerpfade, Artefakt-Schema,
Lizenz-Gate, Determinismus), NICHT die Erkennungsguete. Die misst allein
das Auswahl-Gate gegen echtes Panorama-Material.
"""

import builtins
import hashlib
import json
import sys
from types import ModuleType

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")
pl = pytest.importorskip("polars")
sv = pytest.importorskip("supervision")

from squadvector_core import vision  # noqa: E402
from squadvector_core.jobs import (  # noqa: E402
    CANCEL_FILENAME,
    STATE_CANCELLED,
    STATE_FAILED,
    STATE_SUCCEEDED,
    JobsConfig,
    job_dir,
    read_status,
)
from squadvector_pipeline.vision import tracking  # noqa: E402

from test_vision_preflight import BREITE, HOEHE, RASEN, vision_config  # noqa: E402

JOBS_CONFIG = JobsConfig(heartbeat_seconds=0.5, orphan_after_seconds=30.0, keep_last=10)

# Zwei klar trennbare Trikotfarben (BGR) plus ein Ball.
TRIKOT_A = (200, 60, 60)  # blau
TRIKOT_B = (60, 60, 200)  # rot
BALL = (240, 240, 240)

# Boxen (x1, y1, x2, y2) je Akteur, konstant ueber alle Frames: der
# FakeDetektor liefert sie unveraendert zurueck. Der Fusspunkt (Boxmitte
# unten) liegt bei allen auf Rasen, der Zuschauer im Tribuenenband.
SPIELER_A = [(100, 300, 140, 400), (200, 320, 240, 420)]
SPIELER_B = [(400, 300, 440, 400), (500, 320, 540, 420)]
BALL_BOX = (600, 380, 616, 396)
# Fusspunkt in der schwarzen Randzone: der Feld-Akteur-Filter muss ihn
# verwerfen (E-7).
ZUSCHAUER = (700, 20, 740, 90)

# Das Feld ist frontal in den Rasen unterhalb des Tribuenenbandes gezeichnet
# (Ursprung unten links wie im kanonischen Pitch-Frame), damit die
# Feldkalibrierung aus Story 8.3 eine echte Homographie fittet. Gepruefte
# Geometrie: 14 Korrespondenzen, ~0,18 m Reprojektionsfehler.
_RAND_X = 60
_FELD_OBEN = 140  # ferne Seitenlinie, unter dem Tribuenenband (y < 130)
_FELD_UNTEN = HOEHE - 30


def _px(meter_x: float, meter_y: float):
    x0, x1 = _RAND_X, BREITE - _RAND_X
    y0, y1 = _FELD_OBEN, _FELD_UNTEN
    laenge, breite = x1 - x0, y1 - y0
    return (
        int(round(x0 + meter_x / vision.PITCH_LAENGE_M * laenge)),
        int(round(y1 - meter_y / vision.PITCH_BREITE_M * breite)),
    )


def _zeichne_feldlinien(frame):
    """Frontales Spielfeld (Aussenlinie, Mittellinie, Straf- und Torraeume)."""
    weiss = (245, 245, 245)
    cv2.rectangle(frame, _px(0, 0), _px(105, 68), weiss, 2)
    cv2.line(frame, _px(52.5, 0), _px(52.5, 68), weiss, 2)
    for nah, fern in ((0.0, 16.5), (105.0, 88.5)):  # Strafraeume
        cv2.line(frame, _px(nah, 13.84), _px(fern, 13.84), weiss, 2)
        cv2.line(frame, _px(fern, 13.84), _px(fern, 54.16), weiss, 2)
        cv2.line(frame, _px(fern, 54.16), _px(nah, 54.16), weiss, 2)
    for nah, fern in ((0.0, 5.5), (105.0, 99.5)):  # Torraeume
        cv2.line(frame, _px(nah, 24.84), _px(fern, 24.84), weiss, 2)
        cv2.line(frame, _px(fern, 24.84), _px(fern, 43.16), weiss, 2)
        cv2.line(frame, _px(fern, 43.16), _px(nah, 43.16), weiss, 2)


def _frame(mit_linien: bool = True):
    """Rasen mit vier Spielern in zwei Trikotfarben, Ball und Zuschauer.

    Optional plus frontal gezeichnete Feldlinien, damit der Voll-Lauf die
    Feldkalibrierung besteht (Story 8.3). ``mit_linien=False`` liefert
    dieselben Akteure ohne Linien: die Detektion gelingt, die Kalibrierung
    findet kein Feld.

    Die gezeichnete Flaeche endet ein paar Pixel ueber der Box-Unterkante:
    der Fusspunkt einer echten Detektion liegt auf dem Rasen, nicht auf
    dem Akteur selbst. Genau das prueft der Feld-Akteur-Filter (E-7).
    """
    frame = np.full((HOEHE, BREITE, 3), RASEN, dtype=np.uint8)
    frame[:130, :] = (20, 20, 20)  # Rand ohne Rasen (Tribuene)
    if mit_linien:
        _zeichne_feldlinien(frame)
    for box, farbe in (
        *[(b, TRIKOT_A) for b in SPIELER_A],
        *[(b, TRIKOT_B) for b in SPIELER_B],
        (BALL_BOX, BALL),
        (ZUSCHAUER, (180, 180, 30)),
    ):
        cv2.rectangle(frame, (box[0], box[1]), (box[2], box[3] - 8), farbe, -1)
    return frame


def _schreibe_video(pfad, frames: int = 40, leer: bool = False, mit_linien: bool = True):
    writer = cv2.VideoWriter(str(pfad), cv2.VideoWriter_fourcc(*"mp4v"), 10.0, (BREITE, HOEHE))
    if not writer.isOpened():
        pytest.skip("Kein mp4v-Encoder verfuegbar")
    try:
        bild = np.full((HOEHE, BREITE, 3), RASEN, dtype=np.uint8) if leer else _frame(mit_linien)
        for _ in range(frames):
            writer.write(bild)
    finally:
        writer.release()


def _lege_analyse_an(
    data_dir, frames: int = 40, video: bool = True, leer: bool = False, mit_linien: bool = True
):
    analyse_id = vision.new_analyse_id()
    verzeichnis = vision.analyse_dir(data_dir, analyse_id)
    for name in vision.SUBDIRS:
        (verzeichnis / name).mkdir(parents=True, exist_ok=True)
    if video:
        _schreibe_video(
            verzeichnis / vision.INPUT_DIRNAME / "original.mp4", frames, leer, mit_linien
        )
    return analyse_id


def _lege_modell_an(data_dir, kandidat, lizenz: str | None = "apache-2.0", herkunft=None):
    """Minimaler lokaler Snapshot: Model-Card plus Revisions-Marke.

    Der Manifest-Schreiber liest die Lizenz aus der Model-Card statt sie im
    Code zu behaupten; genau das prueft der Lizenz-Test hier.

    ``herkunft`` legt zusaetzlich den Herkunfts-Eintrag eines selbst
    nachtrainierten Gewichts an (Story 8.8, AR-15). Ohne ihn (Default)
    entsteht die Datei nicht, und der Bestand verhaelt sich unveraendert.
    """
    pfad = vision.modell_pfad(data_dir, kandidat.detector)
    pfad.mkdir(parents=True, exist_ok=True)
    (pfad / "config.json").write_text("{}", encoding="utf-8")
    kopf = f"license: {lizenz}\n" if lizenz is not None else ""
    (pfad / "README.md").write_text(
        f"---\nlibrary_name: transformers\n{kopf}---\n", encoding="utf-8"
    )
    trees = pfad / ".cache" / "huggingface" / "trees"
    trees.mkdir(parents=True, exist_ok=True)
    (trees / f"{'a' * 40}.json").write_text("[]", encoding="utf-8")
    if herkunft is not None:
        (pfad / vision.HERKUNFT_FILENAME).write_text(
            json.dumps(herkunft, ensure_ascii=False), encoding="utf-8"
        )
    return pfad


def _herkunft(**abweichungen) -> dict:
    """Ein vollstaendiger Herkunfts-Eintrag nach AR-15."""
    eintrag = {
        "basismodell": {
            "repo_id": "ustc-community/dfine-medium-coco",
            "version": None,
            "lizenz": "apache-2.0",
            "detector_klasse": "DFineForObjectDetection",
        },
        "trainingsmaterial": [
            {
                "datei": "117092_panorama_2nd_half-010.mp4",
                "sha256": "a" * 64,
                "aufloesung": [3840, 1906],
                "frame_bereich": [0, 2700],
                "lizenz": "CC-BY-4.0",
                "attribution": "SoccerTrack v2, CC BY 4.0",
            }
        ],
        "label_verfahren": {
            "beschreibung": "Pseudo-Labels aus eigenem Material",
            "filterkriterien": {"label_min_konfidenz": 0.8},
            "parameterstand": {},
            "labels_sha256": "b" * 64,
            "labels_zeilen": 12,
            "labels_detektor": 10,
            "labels_blob": 2,
        },
        "keine_fremden_annotationen": True,
        "trainingsdaten": "Selbst etikettiertes Pseudo-Label-Nachtraining",
        "gewichte_sha256": "c" * 64,
        "lauf_utc": "2026-07-27T10:00:00Z",
    }
    eintrag.update(abweichungen)
    return eintrag


class FakeDetektor:
    """Liefert feste Boxen je Frame; ersetzt das echte 200-MB-Modell.

    ``cancel_nach`` setzt die Cancel-Marke mitten im Lauf: nur so laesst
    sich der Haltepunkt an der Batch-Grenze pruefen statt eines Abbruchs,
    der schon vor der ersten Schleife greift (AC-3, E-10).
    """

    def __init__(self, boxen=None, cancel_nach=None, cancel_marke=None):
        self.boxen = boxen
        self.aufrufe = 0
        self.cancel_nach = cancel_nach
        self.cancel_marke = cancel_marke

    def detektiere(self, frames):
        self.aufrufe += len(frames)
        if self.cancel_nach is not None and self.aufrufe >= self.cancel_nach:
            self.cancel_marke.parent.mkdir(parents=True, exist_ok=True)
            self.cancel_marke.write_text("", encoding="utf-8")
        if self.boxen is not None:
            return [list(self.boxen) for _ in frames]
        gefunden = [(*b, 0.9, tracking.KLASSE_SPIELER) for b in SPIELER_A + SPIELER_B]
        gefunden.append((*BALL_BOX, 0.8, tracking.KLASSE_BALL))
        gefunden.append((*ZUSCHAUER, 0.85, tracking.KLASSE_SPIELER))
        return [list(gefunden) for _ in frames]


@pytest.fixture
def fake_detektor(monkeypatch):
    detektor = FakeDetektor()
    monkeypatch.setattr(tracking, "_lade_detektor", lambda *a, **k: detektor)
    return detektor


def _status(data_dir, job_id):
    return read_status(job_dir(data_dir, job_id))


def _lauf(data_dir, analyse_id) -> dict:
    pfad = (
        vision.analyse_dir(data_dir, analyse_id)
        / vision.TRACKS_DIRNAME
        / vision.LAUF_FILENAME
    )
    return json.loads(pfad.read_text(encoding="utf-8"))


def _manifest(data_dir, analyse_id) -> dict:
    pfad = vision.analyse_dir(data_dir, analyse_id) / vision.MANIFEST_FILENAME
    return json.loads(pfad.read_text(encoding="utf-8"))


def _tracks(data_dir, analyse_id):
    pfad = (
        vision.analyse_dir(data_dir, analyse_id)
        / vision.TRACKS_DIRNAME
        / vision.TRACKS_FILENAME
    )
    return pl.read_parquet(pfad)


def _artefakt_pfad(data_dir, analyse_id, unterordner, datei):
    return vision.analyse_dir(data_dir, analyse_id) / unterordner / datei


def _lauf_starten(data_dir, analyse_id, job_id, config=None, kandidat="a"):
    config = config or vision_config()
    _lege_modell_an(data_dir, config.auswahl_gate.kandidat(kandidat))
    return tracking.run_tracking(
        data_dir,
        JOBS_CONFIG,
        config,
        job_id=job_id,
        analyse_id=analyse_id,
        kandidat=kandidat,
    )


def test_vollstaendiger_lauf_schreibt_alle_artefakte(tmp_path, fake_detektor):
    data_dir = tmp_path / "data"
    analyse_id = _lege_analyse_an(data_dir)
    job_id = "20260720T101500Z_a1b2c3"

    assert _lauf_starten(data_dir, analyse_id, job_id) == 0
    status = _status(data_dir, job_id)
    assert status.state == STATE_SUCCEEDED
    assert status.phase == "abgeschlossen"

    tracks = _tracks(data_dir, analyse_id)
    assert tracks.height > 0
    lauf = _lauf(data_dir, analyse_id)
    assert lauf["spieler_tracks"] >= 1
    # Der Ball laeuft ungefiltert durch die Detektion und wird als Track
    # gefuehrt: die Story-8.3-Wurzelkorrektur des Rasen-Filters.
    assert lauf["ball_tracks"] >= 1
    assert lauf["ball_detektionen_verworfen_ausserhalb_pitch"] == 0
    assert lauf["frames_verarbeitet"] == 40
    # Der Zuschauer steht ausserhalb des Rasens und faellt raus (E-7). Der
    # Ball ist NICHT mehr rasen-gefiltert, deshalb bleibt es bei 40 (nur der
    # Zuschauer je Frame).
    assert lauf["detektionen_verworfen_ausserhalb_rasen"] == 40
    assert set(lauf["dauer_je_phase_s"]) == set(tracking.PHASEN)

    manifest = _manifest(data_dir, analyse_id)
    assert manifest["schema_version"] == 1
    assert len(manifest["modelle"]) == 2
    assert {m["rolle"] for m in manifest["modelle"]} == {"detector", "tracker"}
    for eintrag in manifest["modelle"]:
        assert eintrag["lizenz"] == "Apache-2.0"
        assert eintrag["trainingsdaten"].strip()  # nie leer (AC-1)
        assert eintrag["quelle"].startswith("https://")
    assert len(manifest["input"]["sha256"]) == 64
    assert manifest["parameter"]["seed"] == 20260720
    # Die Sprint-Schwelle und die Kalibrierungs-Parameter stehen im Manifest,
    # kein Hardcoding (AR-13).
    assert manifest["parameter"]["aggregation"]["sprint_min_geschwindigkeit_m_s"] == 5.5
    assert manifest["parameter"]["kalibrierung"]["segmente"] == 3
    # Alle sechs Story-8.3-Artefakte plus die drei aus 8.2 stehen im Manifest.
    assert {a["pfad"] for a in manifest["artefakte"]} == {
        "tracks/detektionen.parquet",
        "tracks/tracks.parquet",
        "tracks/lauf.json",
        "calibration/kalibrierung.json",
        "calibration/kamerabewegung.parquet",
        "calibration/positionen.parquet",
        "metrics/track_kennzahlen.parquet",
        "metrics/team_kennzahlen.json",
        "quality/guete.json",
    }
    # Die sechs neuen Artefakt-Dateien liegen wirklich auf der Platte.
    for unterordner, datei in (
        (vision.CALIBRATION_DIRNAME, vision.KALIBRIERUNG_FILENAME),
        (vision.CALIBRATION_DIRNAME, vision.KAMERABEWEGUNG_FILENAME),
        (vision.CALIBRATION_DIRNAME, vision.POSITIONEN_FILENAME),
        (vision.METRICS_DIRNAME, vision.TRACK_KENNZAHLEN_FILENAME),
        (vision.METRICS_DIRNAME, vision.TEAM_KENNZAHLEN_FILENAME),
        (vision.QUALITY_DIRNAME, vision.GUETE_FILENAME),
    ):
        assert _artefakt_pfad(data_dir, analyse_id, unterordner, datei).is_file()

    # Positionsdaten liegen im kanonischen Pitch-Frame, tragen die
    # Angriffsrichtung und keinerlei Personen-ID-Spalte (AR-14, AR-5).
    positionen = pl.read_parquet(
        _artefakt_pfad(
            data_dir, analyse_id, vision.CALIBRATION_DIRNAME, vision.POSITIONEN_FILENAME
        )
    )
    assert {"x_m", "y_m", "angriffsrichtung"} <= set(positionen.columns)
    verboten = ("player", "club", "spieler_id", "trikot", "name")
    assert not [s for s in positionen.columns if any(v in s.lower() for v in verboten)]
    assert positionen["x_m"].min() >= 0.0
    assert positionen["x_m"].max() <= vision.PITCH_LAENGE_M
    assert positionen["y_m"].min() >= 0.0
    assert positionen["y_m"].max() <= vision.PITCH_BREITE_M

    # Die Guete-Datei traegt die Rohwerte, keinen Vergleich gegen die Schwellen.
    guete = json.loads(
        _artefakt_pfad(
            data_dir, analyse_id, vision.QUALITY_DIRNAME, vision.GUETE_FILENAME
        ).read_text(encoding="utf-8")
    )
    assert "reprojektionsfehler_meter" in guete
    assert "track_abdeckung_gesamt" in guete
    assert "ball_abdeckung_anteil" in guete
    assert guete["definition"].strip()

    # Das finale detektionen.parquet traegt die gefuellte team-Spalte: die
    # Team-Phase schreibt die gestreamte Datei mit unveraendertem Schema neu.
    detektionen = pl.read_parquet(
        vision.analyse_dir(data_dir, analyse_id)
        / vision.TRACKS_DIRNAME
        / vision.DETEKTIONEN_FILENAME
    )
    assert set(detektionen["team"].drop_nulls().unique()) == {"a", "b"}
    assert detektionen.columns[:4] == ["frame", "zeit_s", "klasse", "team"]


def test_tracks_tragen_nur_anonyme_spalten(tmp_path, fake_detektor):
    """AC-6: Schema-Vergleich gegen die erlaubte Spaltenliste, nicht Stichprobe.

    Keine player_id, keine club_id, keine Trikotnummer, kein Name.
    """
    data_dir = tmp_path / "data"
    analyse_id = _lege_analyse_an(data_dir)
    assert _lauf_starten(data_dir, analyse_id, "20260720T101501Z_a1b2c3") == 0

    tracks = _tracks(data_dir, analyse_id)
    assert tuple(tracks.columns) == tracking.TRACKS_SPALTEN
    verboten = ("player", "club", "spieler_id", "trikot", "name")
    assert not [s for s in tracks.columns if any(v in s.lower() for v in verboten)]
    assert tracks["track_id"].dtype == pl.Int64
    assert tracks["team"].drop_nulls().is_in(["a", "b"]).all()
    # Zwei Trikotfarben im Bild muessen als zwei Teams ankommen, sonst
    # bricht E-6 still und alles landet in einem Cluster.
    spieler = tracks.filter(pl.col("klasse") == tracking.KLASSE_SPIELER)
    assert set(spieler["team"].drop_nulls().unique()) == {"a", "b"}
    # Der Ball traegt nie ein Team: er hat keine Trikotfarbe (AR-11).
    assert tracks.filter(pl.col("klasse") == tracking.KLASSE_BALL)["team"].null_count() == (
        tracks.filter(pl.col("klasse") == tracking.KLASSE_BALL).height
    )
    # Track-IDs sind ueber beide Klassen hinweg eindeutig.
    je_klasse = tracks.group_by("track_id").agg(pl.col("klasse").n_unique().alias("n"))
    assert je_klasse["n"].max() == 1


def test_manifest_eintrag_ohne_lizenz_bricht_den_lauf(tmp_path, fake_detektor):
    data_dir = tmp_path / "data"
    analyse_id = _lege_analyse_an(data_dir)
    config = vision_config()
    _lege_modell_an(data_dir, config.auswahl_gate.kandidat("a"), lizenz=None)
    job_id = "20260720T101502Z_a1b2c3"

    assert (
        tracking.run_tracking(
            data_dir, JOBS_CONFIG, config, job_id=job_id, analyse_id=analyse_id, kandidat="a"
        )
        == 1
    )
    status = _status(data_dir, job_id)
    assert status.state == STATE_FAILED
    assert "ohne Lizenz-Referenz" in status.message
    analyse = vision.analyse_dir(data_dir, analyse_id)
    assert not (analyse / vision.MANIFEST_FILENAME).exists()
    # Der Fehlschlag kam NACH den geschriebenen Parquets: auch failed darf
    # keine vollstaendig aussehenden Teil-Artefakte liegen lassen (E-10).
    assert list((analyse / vision.TRACKS_DIRNAME).iterdir()) == []


def test_verbotene_lizenz_bricht_mit_grund(tmp_path, fake_detektor):
    data_dir = tmp_path / "data"
    analyse_id = _lege_analyse_an(data_dir)
    config = vision_config()
    _lege_modell_an(data_dir, config.auswahl_gate.kandidat("a"), lizenz="AGPL-3.0-only")
    job_id = "20260720T101503Z_a1b2c3"

    assert (
        tracking.run_tracking(
            data_dir, JOBS_CONFIG, config, job_id=job_id, analyse_id=analyse_id, kandidat="a"
        )
        == 1
    )
    status = _status(data_dir, job_id)
    assert status.state == STATE_FAILED
    assert "AGPL-3.0-only" in status.message
    assert "Netzwerk-Copyleft" in status.message  # der hinterlegte Grund
    assert not (vision.analyse_dir(data_dir, analyse_id) / vision.MANIFEST_FILENAME).exists()


def test_herkunft_landet_im_manifest(tmp_path, fake_detektor):
    """Story 8.8: ein nachtrainiertes Gewicht weist seine Herkunft aus (AR-15)."""
    data_dir = tmp_path / "data"
    analyse_id = _lege_analyse_an(data_dir)
    config = vision_config()
    _lege_modell_an(
        data_dir, config.auswahl_gate.kandidat("a"), herkunft=_herkunft()
    )
    job_id = "20260727T101500Z_a1b2c3"

    assert (
        tracking.run_tracking(
            data_dir, JOBS_CONFIG, config, job_id=job_id, analyse_id=analyse_id, kandidat="a"
        )
        == 0
    )
    detektor = next(
        m for m in _manifest(data_dir, analyse_id)["modelle"] if m["rolle"] == "detector"
    )
    assert set(detektor["herkunft"]) >= set(tracking.HERKUNFT_PFLICHTFELDER)
    # Die drei Felder, die sonst dieselbe Unwahrheit traegen: COCO als
    # Trainingsdaten, eine nie existierende URL als Quelle, null als Version.
    assert detektor["trainingsdaten"] != tracking.DETEKTOR_TRAININGSDATEN
    assert not detektor["quelle"].startswith("https://huggingface.co/")
    assert detektor["version"] == "c" * 12


def test_unvollstaendige_herkunft_bricht_den_lauf(tmp_path, fake_detektor):
    """Ein fehlendes Pflichtfeld laesst den Voll-Lauf failed enden (NFR-7)."""
    data_dir = tmp_path / "data"
    analyse_id = _lege_analyse_an(data_dir)
    config = vision_config()
    _lege_modell_an(
        data_dir,
        config.auswahl_gate.kandidat("a"),
        herkunft=_herkunft(trainingsmaterial=[]),
    )
    job_id = "20260727T101501Z_a1b2c3"

    assert (
        tracking.run_tracking(
            data_dir, JOBS_CONFIG, config, job_id=job_id, analyse_id=analyse_id, kandidat="a"
        )
        == 1
    )
    status = _status(data_dir, job_id)
    assert status.state == STATE_FAILED
    assert "trainingsmaterial" in status.message
    analyse = vision.analyse_dir(data_dir, analyse_id)
    assert not (analyse / vision.MANIFEST_FILENAME).exists()
    # Wie beim Lizenz-Gate: der Fehlschlag kam NACH den geschriebenen
    # Parquets, es darf trotzdem kein Teil-Artefakt liegen bleiben (E-10).
    assert list((analyse / vision.TRACKS_DIRNAME).iterdir()) == []


def test_ohne_herkunft_bleibt_alles_wie_bisher(tmp_path, fake_detektor):
    """Bestandsschutz der zero-shot-Gewichte: ohne die Datei aendert sich nichts."""
    data_dir = tmp_path / "data"
    analyse_id = _lege_analyse_an(data_dir)
    job_id = "20260727T101502Z_a1b2c3"

    assert _lauf_starten(data_dir, analyse_id, job_id) == 0
    detektor = next(
        m for m in _manifest(data_dir, analyse_id)["modelle"] if m["rolle"] == "detector"
    )
    assert "herkunft" not in detektor
    assert detektor["trainingsdaten"] == tracking.DETEKTOR_TRAININGSDATEN
    assert detektor["quelle"] == (
        f"https://huggingface.co/{vision_config().auswahl_gate.kandidat('a').detector}"
    )
    assert detektor["version"] == "a" * 40


def test_abbruch_verwirft_teil_artefakte(tmp_path, monkeypatch):
    """AC-3, E-10: Haltepunkt an der Batch-Grenze, nicht erst am Phasenende."""
    data_dir = tmp_path / "data"
    analyse_id = _lege_analyse_an(data_dir, frames=120)
    job_id = "20260720T101504Z_a1b2c3"
    # Die Marke faellt erst waehrend der Objekterkennung. Ein Abbruch, der
    # schon vor der Schleife greift, wuerde nichts ueber die Haltepunkte
    # INNERHALB der Phase beweisen.
    detektor = FakeDetektor(cancel_nach=32, cancel_marke=job_dir(data_dir, job_id) / CANCEL_FILENAME)
    monkeypatch.setattr(tracking, "_lade_detektor", lambda *a, **k: detektor)

    assert _lauf_starten(data_dir, analyse_id, job_id) == 1
    status = _status(data_dir, job_id)
    assert status.state == STATE_CANCELLED
    assert "erhalten" in status.message
    # Abgebrochen weit vor dem Ende der 120 Frames, nicht erst am Phasenende.
    assert detektor.aufrufe < 120

    analyse = vision.analyse_dir(data_dir, analyse_id)
    assert list((analyse / vision.TRACKS_DIRNAME).iterdir()) == []
    assert (analyse / vision.INPUT_DIRNAME / "original.mp4").is_file()
    assert (analyse / vision.PREFLIGHT_DIRNAME).is_dir()
    assert not (analyse / vision.MANIFEST_FILENAME).exists()


def test_abbruch_greift_schon_im_input_hash(tmp_path, fake_detektor):
    """AC-3: auch die Hash-Phase hat Haltepunkte, nicht erst die Objekterkennung.

    Die Cancel-Marke liegt schon vor dem Start: der erste Haltepunkt
    ueberhaupt ist der Block-Loop von ``_input_hash``. Greift er nicht,
    liefe der Lauf bis zur Objekterkennung weiter und der Phasenname in
    der Meldung waere ein anderer.
    """
    data_dir = tmp_path / "data"
    analyse_id = _lege_analyse_an(data_dir)
    job_id = "20260720T101509Z_a1b2c3"
    marke = job_dir(data_dir, job_id) / CANCEL_FILENAME
    marke.parent.mkdir(parents=True, exist_ok=True)
    marke.write_text("", encoding="utf-8")

    assert _lauf_starten(data_dir, analyse_id, job_id) == 1
    status = _status(data_dir, job_id)
    assert status.state == STATE_CANCELLED
    assert "input-hash" in status.message
    # Der Detektor wurde nie gerufen: der Abbruch kam vor der Objekterkennung.
    assert fake_detektor.aufrufe == 0


def test_lauf_ohne_ball_detektionen_gelingt(tmp_path, monkeypatch):
    """Leere Tracker-Updates mit dem ECHTEN Tracker: der Ball fehlt in
    jedem Frame, die Ball-Phase updatet trotzdem jeden verarbeiteten Frame
    (Zeitbasis = frame_rate) und der Lauf endet succeeded."""
    data_dir = tmp_path / "data"
    analyse_id = _lege_analyse_an(data_dir)
    boxen = [(*b, 0.9, tracking.KLASSE_SPIELER) for b in SPIELER_A + SPIELER_B]
    monkeypatch.setattr(
        tracking, "_lade_detektor", lambda *a, **k: FakeDetektor(boxen=boxen)
    )
    job_id = "20260720T101510Z_a1b2c3"

    assert _lauf_starten(data_dir, analyse_id, job_id) == 0
    lauf = _lauf(data_dir, analyse_id)
    assert lauf["ball_tracks"] == 0
    assert lauf["spieler_tracks"] >= 1


def test_ohne_feldlinien_scheitert_die_kalibrierung(tmp_path, fake_detektor):
    """AC 8.3: findet die Kalibrierung kein Feld, endet der Lauf failed mit
    deutschem Grund und ohne vollstaendig aussehende Teil-Artefakte."""
    data_dir = tmp_path / "data"
    analyse_id = _lege_analyse_an(data_dir, mit_linien=False)
    job_id = "20260720T101520Z_a1b2c3"

    assert _lauf_starten(data_dir, analyse_id, job_id) == 1
    status = _status(data_dir, job_id)
    assert status.state == STATE_FAILED
    assert "Feldkalibrierung" in status.message
    assert "Homographie" in status.message
    analyse = vision.analyse_dir(data_dir, analyse_id)
    assert not (analyse / vision.MANIFEST_FILENAME).exists()
    for name in (
        vision.TRACKS_DIRNAME,
        vision.CALIBRATION_DIRNAME,
        vision.METRICS_DIRNAME,
        vision.QUALITY_DIRNAME,
    ):
        assert list((analyse / name).iterdir()) == []


def test_abbruch_in_kennzahlen_raeumt_alle_ergebnis_ordner(tmp_path, monkeypatch):
    """AC-3 / E-10 fuer Story 8.3: bricht der Lauf nach geschriebener
    Kalibrierung ab, verwirft ``_leere_artefakte`` auch ``calibration/``,
    ``metrics/`` und ``quality/``, nicht nur ``tracks/``."""
    data_dir = tmp_path / "data"
    analyse_id = _lege_analyse_an(data_dir)
    job_id = "20260720T101521Z_a1b2c3"
    monkeypatch.setattr(tracking, "_lade_detektor", lambda *a, **k: FakeDetektor())
    marke = job_dir(data_dir, job_id) / CANCEL_FILENAME

    # Die Cancel-Marke faellt erst NACH der Drift-Schaetzung: die
    # Kamerakompensation hat dann calibration/ schon gefuellt (kalibrierung.json,
    # kamerabewegung.parquet, positionen.parquet), der naechste Haltepunkt am
    # Anfang der Kennzahlen-Phase greift.
    echte_drift = tracking.schaetze_drift

    def drift_dann_abbrechen(*args, **kwargs):
        ergebnis = echte_drift(*args, **kwargs)
        marke.parent.mkdir(parents=True, exist_ok=True)
        marke.write_text("", encoding="utf-8")
        return ergebnis

    monkeypatch.setattr(tracking, "schaetze_drift", drift_dann_abbrechen)

    assert _lauf_starten(data_dir, analyse_id, job_id) == 1
    status = _status(data_dir, job_id)
    assert status.state == STATE_CANCELLED
    analyse = vision.analyse_dir(data_dir, analyse_id)
    assert not (analyse / vision.MANIFEST_FILENAME).exists()
    for name in (
        vision.TRACKS_DIRNAME,
        vision.CALIBRATION_DIRNAME,
        vision.METRICS_DIRNAME,
        vision.QUALITY_DIRNAME,
    ):
        assert list((analyse / name).iterdir()) == []
    # Video und Eignungs-Befund bleiben, der Lauf ist neu startbar.
    assert (analyse / vision.INPUT_DIRNAME / "original.mp4").is_file()


def test_ohne_spieler_detektion_faellt_der_lauf_durch(tmp_path, monkeypatch):
    """AC-4 nennt genau diesen Fall woertlich als Beispiel."""
    data_dir = tmp_path / "data"
    analyse_id = _lege_analyse_an(data_dir)
    monkeypatch.setattr(
        tracking, "_lade_detektor", lambda *a, **k: FakeDetektor(boxen=[])
    )
    job_id = "20260720T101505Z_a1b2c3"

    assert _lauf_starten(data_dir, analyse_id, job_id) == 1
    status = _status(data_dir, job_id)
    assert status.state == STATE_FAILED
    assert "keine einzige Spieler-Detektion" in status.message
    assert not (vision.analyse_dir(data_dir, analyse_id) / vision.MANIFEST_FILENAME).exists()


def test_unlesbares_video_faellt_mit_deutschem_grund_durch(tmp_path, fake_detektor):
    data_dir = tmp_path / "data"
    analyse_id = _lege_analyse_an(data_dir, video=False)
    pfad = vision.analyse_dir(data_dir, analyse_id) / vision.INPUT_DIRNAME / "original.mp4"
    pfad.write_bytes(b"kein video")
    job_id = "20260720T101506Z_a1b2c3"

    assert _lauf_starten(data_dir, analyse_id, job_id) == 1
    status = _status(data_dir, job_id)
    assert status.state == STATE_FAILED
    assert "lässt sich nicht öffnen" in status.message


def test_fehlende_gewichte_nennen_das_holen_kommando(tmp_path):
    """E-5: der Job laedt nie still nach, er sagt was zu tun ist."""
    data_dir = tmp_path / "data"
    analyse_id = _lege_analyse_an(data_dir)
    job_id = "20260720T101507Z_a1b2c3"

    assert (
        tracking.run_tracking(
            data_dir,
            JOBS_CONFIG,
            vision_config(),
            job_id=job_id,
            analyse_id=analyse_id,
            kandidat="a",
        )
        == 1
    )
    status = _status(data_dir, job_id)
    assert status.state == STATE_FAILED
    assert "cv-modelle-holen" in status.message
    assert "data/models/" in status.message


def test_unbekannter_kandidat_ist_ein_aufruf_fehler(tmp_path, fake_detektor):
    data_dir = tmp_path / "data"
    analyse_id = _lege_analyse_an(data_dir)
    assert (
        tracking.run_tracking(
            data_dir,
            JOBS_CONFIG,
            vision_config(),
            job_id="20260720T101508Z_a1b2c3",
            analyse_id=analyse_id,
            kandidat="z",
        )
        == 2
    )


def test_gleicher_seed_liefert_byte_identische_tracks(tmp_path, monkeypatch):
    """NFR-4: derselbe Lauf zweimal ergibt dieselbe Datei."""
    hashes = []
    for lauf in range(2):
        data_dir = tmp_path / f"data{lauf}"
        analyse_id = _lege_analyse_an(data_dir)
        monkeypatch.setattr(tracking, "_lade_detektor", lambda *a, **k: FakeDetektor())
        job_id = f"20260720T10150{lauf}Z_bbbbbb"
        assert _lauf_starten(data_dir, analyse_id, job_id) == 0
        pfad = (
            vision.analyse_dir(data_dir, analyse_id)
            / vision.TRACKS_DIRNAME
            / vision.TRACKS_FILENAME
        )
        hashes.append(hashlib.sha256(pfad.read_bytes()).hexdigest())
    assert hashes[0] == hashes[1]


class ZweiPhasenDetektor(FakeDetektor):
    """FakeDetektor mit der Zweiteilung, die der echte Detektor anbietet.

    Der Job legt ``vorbereiten`` in den Vorlauf-Thread und ruft
    ``detektiere_vorbereitet`` im rechnenden Thread. Ohne einen Fake, der
    beides kann, liefe die Test-Suite ausschliesslich ueber den einphasigen
    Rueckfall und der schnelle Pfad bliebe ungeprueft.
    """

    def vorbereiten(self, frames):
        return list(frames)

    def detektiere_vorbereitet(self, vorbereitet):
        return self.detektiere(vorbereitet)


def test_vorlauf_thread_aendert_die_detektionen_nicht(tmp_path, monkeypatch):
    """Der zweiphasige Pfad muss dieselbe Datei erzeugen wie der einphasige.

    Der Vorlauf-Thread (Messung 2026-07-25, 1.36x) verschiebt Dekodieren,
    Rasen-Maske, Lab und die CPU-Vorbereitung des Detektors aus dem
    rechnenden Thread heraus. Am Ergebnis darf das nichts aendern, sonst
    haengt die Erkennungsguete daran, ob der Detektor die Zweiteilung
    anbietet.
    """
    hashes = []
    for lauf, bauart in enumerate((FakeDetektor, ZweiPhasenDetektor)):
        data_dir = tmp_path / f"data{lauf}"
        analyse_id = _lege_analyse_an(data_dir)
        monkeypatch.setattr(
            tracking, "_lade_detektor", lambda *a, _b=bauart, **k: _b()
        )
        job_id = f"20260725T08000{lauf}Z_cccccc"
        assert _lauf_starten(data_dir, analyse_id, job_id) == 0
        pfad = (
            vision.analyse_dir(data_dir, analyse_id)
            / vision.TRACKS_DIRNAME
            / vision.DETEKTIONEN_FILENAME
        )
        hashes.append(hashlib.sha256(pfad.read_bytes()).hexdigest())
    assert hashes[0] == hashes[1]


def test_heartbeat_steht_vor_den_schweren_importen(tmp_path, monkeypatch):
    """Regression: ``runner.start()`` muss VOR ``import cv2/torch`` stehen.

    Die Importe kosten vom Repo unter /mnt/c bis zu 100 Sekunden. Steht der
    Heartbeat dahinter, sieht die API bis dahin nur ihren eigenen Platzhalter
    mit eingefrorenem Heartbeat, ueberlagert ihn nach orphan_after_seconds
    (30 s) als verwaist und schreibt die Analyse-Zeile terminal auf
    tracking_fehlgeschlagen, waehrend der Job in Ruhe weiterrechnet.
    """
    data_dir = tmp_path / "data"
    analyse_id = _lege_analyse_an(data_dir)
    job_id = "20260720T101500Z_bbccdd"
    config = vision_config()
    _lege_modell_an(data_dir, config.auswahl_gate.kandidat("a"))

    echtes_import = builtins.__import__
    beobachtet = {}

    def kaputtes_import(name, *args, **kwargs):
        if name == "supervision":
            beobachtet["status_da"] = (job_dir(data_dir, job_id) / "status.json").exists()
            raise ImportError("supervision fehlt (Testprobe)")
        return echtes_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", kaputtes_import)
    code = tracking.run_tracking(
        data_dir, JOBS_CONFIG, config, job_id=job_id, analyse_id=analyse_id, kandidat="a"
    )
    monkeypatch.undo()

    # Der Kern: die status.json stand schon, als der Import lief.
    assert beobachtet["status_da"] is True
    # Und ein Import-Fehler hinterlaesst kein eingefrorenes queued.
    assert code == 1
    status = _status(data_dir, job_id)
    assert status.state == STATE_FAILED
    assert "uv sync" in status.message


def test_leeres_torch_endet_als_fehlschlag_statt_verwaist(tmp_path, monkeypatch):
    """Regression: ein importierbares, aber leeres torch schreibt einen Endzustand.

    Eine abgebrochene Installation hinterlaesst ``site-packages/torch/`` ohne
    ``__init__.py``. Python macht daraus ein leeres Namespace-Paket: der Import
    gelingt, erst ``torch.manual_seed`` wirft, und zwar AttributeError statt
    ImportError. Stand das Seeding vor dem Try, starb der Prozess ohne
    Endzustand und die API konnte nur "verwaist" melden (AD-6, real gesehen am
    2026-07-25).
    """
    data_dir = tmp_path / "data"
    analyse_id = _lege_analyse_an(data_dir)
    job_id = "20260725T080000Z_bbccdd"
    monkeypatch.setitem(sys.modules, "torch", ModuleType("torch"))

    assert _lauf_starten(data_dir, analyse_id, job_id) == 1
    status = _status(data_dir, job_id)
    assert status.state == STATE_FAILED
    # Der Grund steht in der Zeile, nicht nur im job.log.
    assert "AttributeError" in status.message
    assert "manual_seed" in status.message


def test_feld_akteur_filter_verwirft_fusspunkte_ausserhalb_des_rasens():
    """E-7: der Fusspunkt muss in einer Rasen-Umgebung liegen."""
    frame = _frame()
    maske = tracking.rasen_maske(frame, cv2)
    assert tracking._auf_rasen(maske, 120.0, 400.0, 12, np) is True
    assert tracking._auf_rasen(maske, 720.0, 90.0, 12, np) is False
    # Ausserhalb des Bildes ist kein Rasen, statt eines IndexErrors.
    assert tracking._auf_rasen(maske, -50.0, -50.0, 12, np) is False


def test_torso_ohne_messbare_farbe_ist_none_statt_null():
    """AR-11: nur Rasen im Torso heisst unbekannt, nicht Lab (0, 0)."""
    frame = np.full((HOEHE, BREITE, 3), RASEN, dtype=np.uint8)
    maske = tracking.rasen_maske(frame, cv2)
    lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
    assert tracking._torso_farbe(lab, maske, (100, 300, 140, 400), np) == (None, None)


def _tracke_detektionen(frames: list[int], klasse: str, x_werte: list[float]):
    """Minimaler Detektions-DataFrame fuer die _tracke-Unit-Tests."""
    return pl.DataFrame(
        {
            "frame": frames,
            "klasse": [klasse] * len(frames),
            "bbox_x": x_werte,
            "bbox_y": [0.0] * len(frames),
            "bbox_w": [10.0] * len(frames),
            "bbox_h": [10.0] * len(frames),
            "konfidenz": [0.9] * len(frames),
        }
    )


def test_tracke_vergibt_jede_detektion_nur_einmal():
    """Die Rueck-Zuordnung Tracker-Box zu Detektion ist eins-zu-eins.

    Beide Tracker-Ausgaben liegen naeher an der ZWEITEN Detektion: eine
    Nearest-Zuordnung ohne 1:1-Garantie traefe zweimal dieselbe, die
    spaetere ueberschriebe die fruehere still und die erste Detektion
    bliebe ohne track_id.
    """
    detektionen = _tracke_detektionen([0, 0], tracking.KLASSE_SPIELER, [0.0, 6.0])

    class EinFrameTracker:
        def update(self, eingabe):
            return sv.Detections(
                xyxy=np.array([[5.0, 0.0, 15.0, 10.0], [6.5, 0.0, 16.5, 10.0]]),
                tracker_id=np.array([7, 8]),
            )

    track_ids = [None, None]
    naechste = tracking._tracke(
        detektionen, track_ids, tracking.KLASSE_SPIELER, EinFrameTracker(), [0], np, sv, 0
    )
    # Greedy nach Distanz: ID 8 (0.5 Pixel) zur zweiten, ID 7 dann zur ersten.
    assert track_ids == [7, 8]
    assert naechste == 9


def test_tracke_updatet_jeden_verarbeiteten_frame():
    """Frames ohne Detektionen der Klasse loesen ein LEERES Update aus.

    Der Tracker ist mit ``frame_rate`` instanziert; sein lost-Buffer altert
    nur mit der echten Zeitbasis, wenn auch detektionsfreie Frames ein
    Update bekommen.
    """
    detektionen = _tracke_detektionen([0, 2], tracking.KLASSE_BALL, [0.0, 0.0])

    class ZaehlTracker:
        def __init__(self):
            self.laengen = []

        def update(self, eingabe):
            self.laengen.append(len(eingabe))
            return sv.Detections.empty()

    zaehler = ZaehlTracker()
    tracking._tracke(
        detektionen, [None, None], tracking.KLASSE_BALL, zaehler, [0, 1, 2], np, sv, 0
    )
    assert zaehler.laengen == [1, 0, 1]


# --- Kachelung (P-1) ----------------------------------------------------------


def test_kachel_detektor_versetzt_boxen_in_frame_koordinaten():
    """Boxen der Kacheln kommen in Frame-Koordinaten zurueck."""
    from types import SimpleNamespace

    class EinPunktDetektor:
        def detektiere(self, kacheln):
            return [
                [(10.0, 10.0, 20.0, 20.0, 0.9, tracking.KLASSE_SPIELER)]
                for _ in kacheln
            ]

    cfg = SimpleNamespace(spalten=2, zeilen=1, ueberlappung_px=0)
    detektor = tracking._KachelDetektor(EinPunktDetektor(), cfg, np)
    frame = np.zeros((100, 200, 3), dtype=np.uint8)
    [boxen] = detektor.detektiere([frame])
    assert sorted(b[0] for b in boxen) == [10.0, 110.0]


def test_kachel_detektor_entfernt_ueberlappungs_duplikate():
    """Dieselbe Detektion aus zwei Kacheln ueberlebt nur einmal (hoehere Konfidenz)."""
    from types import SimpleNamespace

    class ZweiKachelDetektor:
        def detektiere(self, kacheln):
            out = []
            for i, _ in enumerate(kacheln):
                if i == 0:
                    out.append([(90.0, 10.0, 100.0, 20.0, 0.9, tracking.KLASSE_SPIELER)])
                else:
                    out.append([(10.0, 10.0, 20.0, 20.0, 0.8, tracking.KLASSE_SPIELER)])
            return out

    cfg = SimpleNamespace(spalten=2, zeilen=1, ueberlappung_px=20)
    detektor = tracking._KachelDetektor(ZweiKachelDetektor(), cfg, np)
    frame = np.zeros((100, 200, 3), dtype=np.uint8)
    [boxen] = detektor.detektiere([frame])
    assert len(boxen) == 1
    assert boxen[0][4] == 0.9
    assert boxen[0][:4] == (90.0, 10.0, 100.0, 20.0)
