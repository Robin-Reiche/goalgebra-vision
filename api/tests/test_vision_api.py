"""Tests fuer die Vision-API (Story 8.1, AC-1 bis AC-7).

Schwerpunkt ist die Trust-Boundary des Uploads: Grenzverletzungen blockieren
VOR jedem Job-Start (weder Zeile noch Verzeichnis entstehen), der
angreiferkontrollierte Dateiname wird nie zum Pfadbestandteil, und ein
fehlender Befund ist typisierte Absenz mit deutschem Text, nie 500.
``subprocess.Popen`` ist gemockt: die Tests starten nie einen echten Job.
"""

import json
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from squadvector_api import main
from squadvector_api.main import app
from squadvector_core import jobs as core_jobs
from squadvector_core import vision
from squadvector_core.userstore import connect_for_api, list_cv_analysen

client = TestClient(app)

VIDEO = b"\x00\x01" * 512


class FakePopen:
    """Ersetzt den detachten Start: merkt sich nur die Kommandozeile."""

    aufrufe: list[list[str]] = []

    def __init__(self, command, **kwargs):
        FakePopen.aufrufe.append(list(command))
        self.args = command

    def poll(self):
        return None


@pytest.fixture(autouse=True)
def kein_echter_job(monkeypatch):
    FakePopen.aufrufe = []
    monkeypatch.setattr(main.subprocess, "Popen", FakePopen)
    main._vision_config_cache = None
    yield
    with main._spawned_jobs_lock:
        main._spawned_jobs.clear()


@pytest.fixture
def kein_ffprobe_bedarf(monkeypatch):
    """ffprobe liefert ein gueltiges kurzes mp4 (kein echtes Werkzeug noetig)."""

    def _fake(pfad, config):
        return "mov,mp4,m4a,3gp,3g2,mj2", 120.0

    monkeypatch.setattr(main, "_ffprobe_format_und_dauer", _fake)


def _upload(dateiname="spiel.mp4", inhalt=VIDEO, content_type="video/mp4"):
    return client.post(
        "/api/vision/analyses",
        files={"datei": (dateiname, inhalt, content_type)},
    )


def _analysen(data_dir):
    con = connect_for_api(data_dir)
    try:
        return list_cv_analysen(con)
    finally:
        con.close()


def _cv_verzeichnisse(data_dir) -> list[Path]:
    wurzel = data_dir / vision.CV_DIRNAME
    return sorted(wurzel.iterdir()) if wurzel.is_dir() else []


# --- AC-1: Grenzen als meta.parameters, kein Hardcoding ---------------------


def test_leere_liste_traegt_grenzen_als_meta_parameters(isolated_data_dir):
    antwort = client.get("/api/vision/analyses")
    assert antwort.status_code == 200
    koerper = antwort.json()
    assert koerper["data"]["analysen"] == []
    parameter = koerper["meta"]["parameters"]
    assert parameter["upload"]["formate"] == ["mp4", "mov"]
    assert parameter["upload"]["max_groesse_gb"] == 8
    assert parameter["upload"]["max_laenge_minuten"] == 130
    assert parameter["preflight"]["stichproben_frames"] > 0
    assert "snapshot_id" in koerper["meta"]  # globale Snapshot-Invalidierung


# --- AC-2: Grenzverletzung blockiert vor jedem Job-Start --------------------


def test_falsche_endung_ist_422_ohne_zeile_und_ohne_verzeichnis(isolated_data_dir):
    antwort = _upload("spiel.avi")
    assert antwort.status_code == 422
    assert antwort.headers["content-type"].startswith("application/problem+json")
    detail = antwort.json()["detail"]
    assert ".avi" in detail and "mp4" in detail
    assert _analysen(isolated_data_dir) == []
    assert _cv_verzeichnisse(isolated_data_dir) == []
    assert FakePopen.aufrufe == []


def test_fehlender_dateiname_ist_422_ohne_crash(isolated_data_dir):
    antwort = client.post("/api/vision/analyses", files={"datei": ("", VIDEO, "video/mp4")})
    assert antwort.status_code == 422
    assert _cv_verzeichnisse(isolated_data_dir) == []


def test_zu_grosse_datei_ist_413_und_raeumt_die_teildatei(isolated_data_dir, monkeypatch):
    monkeypatch.setattr(main, "_VISION_CHUNK_BYTES", 64)
    original = main._vision_config

    def _klein():
        from dataclasses import replace

        return replace(original(), max_groesse_gb=0.000001)  # 1000 Bytes

    monkeypatch.setattr(main, "_vision_config", _klein)
    antwort = _upload(inhalt=b"x" * 5000)
    assert antwort.status_code == 413
    # AC-2 verlangt den gemessenen Wert der DATEI, nicht den Zaehlerstand im
    # Abbruchmoment: der laege hoechstens einen Chunk ueber der Grenze und
    # ergaebe zweimal dieselbe Zahl. 5000 Bytes sind 0,0 GB gerundet, die
    # Grenze ebenfalls — geprueft wird deshalb, dass NICHT die alte
    # "mehr als"-Formulierung mit identischen Zahlen erscheint.
    detail = antwort.json()["detail"]
    assert "GB" in detail
    assert "mehr als" not in detail, (
        f"Meldung nennt nicht die echte Dateigroesse: {detail}"
    )
    assert _analysen(isolated_data_dir) == []
    assert _cv_verzeichnisse(isolated_data_dir) == []
    assert FakePopen.aufrufe == []


def test_zu_langes_video_ist_422_und_raeumt_das_verzeichnis(isolated_data_dir, monkeypatch):
    monkeypatch.setattr(
        main,
        "_ffprobe_format_und_dauer",
        lambda pfad, config: ("mov,mp4,m4a,3gp,3g2,mj2", 148 * 60.0),
    )
    antwort = _upload()
    assert antwort.status_code == 422
    detail = antwort.json()["detail"]
    assert "148" in detail and "130" in detail
    assert _analysen(isolated_data_dir) == []
    assert _cv_verzeichnisse(isolated_data_dir) == []


def test_fremdes_containerformat_ist_422(isolated_data_dir, monkeypatch):
    monkeypatch.setattr(
        main, "_ffprobe_format_und_dauer", lambda pfad, config: ("matroska,webm", 60.0)
    )
    antwort = _upload()
    assert antwort.status_code == 422
    assert _cv_verzeichnisse(isolated_data_dir) == []


def test_unlesbares_video_ist_422_ohne_zeile(isolated_data_dir, monkeypatch):
    def _boom(pfad, config):
        raise main.FfprobeFehler("Das Video lässt sich nicht lesen.")

    monkeypatch.setattr(main, "_ffprobe_format_und_dauer", _boom)
    antwort = _upload()
    assert antwort.status_code == 422
    assert _analysen(isolated_data_dir) == []
    assert _cv_verzeichnisse(isolated_data_dir) == []


# --- AC-3: Erfolgreicher Upload: Layout, Zeile, Job -------------------------


def test_upload_legt_layout_zeile_und_job_an(isolated_data_dir, kein_ffprobe_bedarf):
    antwort = _upload()
    assert antwort.status_code == 200
    daten = antwort.json()["data"]
    analyse_id = daten["analyse_id"]
    assert daten["zustand"] == "preflight_laeuft"
    assert daten["dateiname"] == "spiel.mp4"

    verzeichnis = vision.analyse_dir(isolated_data_dir, analyse_id)
    for name in vision.SUBDIRS:
        assert (verzeichnis / name).is_dir()
    assert json.loads((verzeichnis / vision.MANIFEST_FILENAME).read_text(encoding="utf-8")) == {}
    assert (verzeichnis / vision.INPUT_DIRNAME / "original.mp4").read_bytes() == VIDEO

    zeilen = _analysen(isolated_data_dir)
    assert [z.analyse_id for z in zeilen] == [analyse_id]
    assert zeilen[0].groesse_bytes == len(VIDEO)

    assert len(FakePopen.aufrufe) == 1
    kommando = FakePopen.aufrufe[0]
    assert "cv-preflight" in kommando
    assert analyse_id in kommando


@pytest.mark.parametrize(
    "boeser_name",
    ["../../../evil.mp4", "/etc/passwd.mp4", "spiel\x00.mp4", "-rf.mp4", "..\\..\\evil.mp4"],
)
def test_dateiname_wird_nie_zum_pfadbestandteil(
    isolated_data_dir, kein_ffprobe_bedarf, boeser_name
):
    antwort = _upload(boeser_name)
    assert antwort.status_code == 200
    analyse_id = antwort.json()["data"]["analyse_id"]
    verzeichnis = vision.analyse_dir(isolated_data_dir, analyse_id)
    # Gespeichert wird immer unter original<Endung aus der Allowlist>
    assert [p.name for p in (verzeichnis / vision.INPUT_DIRNAME).iterdir()] == ["original.mp4"]
    # ausserhalb von data/cv/<id>/ ist nichts entstanden
    assert _cv_verzeichnisse(isolated_data_dir) == [verzeichnis]
    # Der Rohname ueberlebt nur als Anzeigetext (der HTTP-Client kodiert
    # Steuerzeichen im multipart-Header, deshalb kein Vergleich auf Gleichheit).
    gespeichert = _analysen(isolated_data_dir)[0].dateiname
    assert gespeichert
    assert not Path(gespeichert).is_absolute() or gespeichert == boeser_name


def test_zu_wenig_plattenplatz_ist_507(isolated_data_dir, monkeypatch):
    monkeypatch.setattr(main, "_freier_platz_bytes", lambda pfad: 1024)
    antwort = _upload()
    assert antwort.status_code == 507
    assert "Platz" in antwort.json()["detail"]
    assert _cv_verzeichnisse(isolated_data_dir) == []


def test_belegtes_vision_lock_ist_409_und_zeile_bleibt_neustartbar(
    isolated_data_dir, kein_ffprobe_bedarf, monkeypatch
):
    monkeypatch.setattr(
        core_jobs, "probe_lock_owner", lambda data_dir, domain="snapshot": "job:anderer"
    )
    antwort = _upload()
    assert antwort.status_code == 409
    zeilen = _analysen(isolated_data_dir)
    assert len(zeilen) == 1
    assert zeilen[0].zustand == "preflight_fehlgeschlagen"
    assert "Neu starten" in (zeilen[0].grund or "")
    assert FakePopen.aufrufe == []


# --- AC-4 bis AC-6: Nachziehen des Zustands, Bestaetigen, Neustart ---------


def _fertiger_job(data_dir, analyse_id, *, state="succeeded", message="fertig"):
    """Setzt den Job der Analyse auf einen terminalen Zustand."""
    con = connect_for_api(data_dir)
    try:
        job_id = list_cv_analysen(con)[0].preflight_job_id
    finally:
        con.close()
    core_jobs.write_status(
        core_jobs.job_dir(data_dir, job_id),
        core_jobs.JobStatus(
            job_id=job_id,
            job_type="cv-preflight",
            state=state,
            phase="abgeschlossen",
            pid=None,
            heartbeat_utc=core_jobs.utc_now_iso(),
            started_at_utc=core_jobs.utc_now_iso(),
            finished_at_utc=core_jobs.utc_now_iso(),
            message=message,
            cancel_requested=False,
            sources=[],
        ),
    )
    return job_id


def _schreibe_befund(data_dir, analyse_id, geeignet: bool):
    pfad = vision.befund_path(data_dir, analyse_id)
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(
        json.dumps(
            {
                "geeignet": geeignet,
                "geprueft_utc": core_jobs.utc_now_iso(),
                "kriterien": [
                    {
                        "name": "feldlinien",
                        "erfuellt": geeignet,
                        "gemessen": 5,
                        "schwelle": 8,
                        "einheit": "Frames mit ausreichend Feldlinien",
                        "erklaerung": "Nur 5 von 12 Frames zeigen genug Feldlinien.",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )


def test_bestandener_check_wird_beim_lesen_nachgezogen(isolated_data_dir, kein_ffprobe_bedarf):
    analyse_id = _upload().json()["data"]["analyse_id"]
    _fertiger_job(isolated_data_dir, analyse_id)
    _schreibe_befund(isolated_data_dir, analyse_id, geeignet=True)
    zeile = client.get("/api/vision/analyses").json()["data"]["analysen"][0]
    assert zeile["zustand"] == "preflight_bestanden"
    assert zeile["befund"]["geeignet"] is True


def test_unterschrittene_schwelle_wird_warnung_und_ist_bestaetigbar(
    isolated_data_dir, kein_ffprobe_bedarf
):
    analyse_id = _upload().json()["data"]["analyse_id"]
    _fertiger_job(isolated_data_dir, analyse_id)
    _schreibe_befund(isolated_data_dir, analyse_id, geeignet=False)
    zeile = client.get(f"/api/vision/analyses/{analyse_id}").json()["data"]
    assert zeile["zustand"] == "preflight_warnung"
    assert zeile["befund"]["kriterien"][0]["gemessen"] == 5

    bestaetigt = client.post(f"/api/vision/analyses/{analyse_id}/confirm")
    assert bestaetigt.status_code == 200
    assert bestaetigt.json()["data"]["zustand"] == "preflight_bestaetigt"
    assert FakePopen.aufrufe == [FakePopen.aufrufe[0]]  # kein zweiter Job


def test_confirm_aus_falschem_zustand_ist_409(isolated_data_dir, kein_ffprobe_bedarf):
    analyse_id = _upload().json()["data"]["analyse_id"]
    antwort = client.post(f"/api/vision/analyses/{analyse_id}/confirm")
    assert antwort.status_code == 409
    assert antwort.headers["content-type"].startswith("application/problem+json")


def test_fehlender_befund_trotz_succeeded_ist_kein_500(isolated_data_dir, kein_ffprobe_bedarf):
    analyse_id = _upload().json()["data"]["analyse_id"]
    _fertiger_job(isolated_data_dir, analyse_id)
    antwort = client.get("/api/vision/analyses")
    assert antwort.status_code == 200
    zeile = antwort.json()["data"]["analysen"][0]
    assert zeile["zustand"] == "preflight_fehlgeschlagen"
    assert zeile["grund"]


def test_fehlgeschlagener_job_ist_neu_startbar(isolated_data_dir, kein_ffprobe_bedarf):
    analyse_id = _upload().json()["data"]["analyse_id"]
    _fertiger_job(isolated_data_dir, analyse_id, state="failed", message="Video unlesbar")
    zeile = client.get("/api/vision/analyses").json()["data"]["analysen"][0]
    assert zeile["zustand"] == "preflight_fehlgeschlagen"
    assert "unlesbar" in zeile["grund"]

    neu = client.post(f"/api/vision/analyses/{analyse_id}/preflight")
    assert neu.status_code == 200
    assert neu.json()["data"]["zustand"] == "preflight_laeuft"
    assert len(FakePopen.aufrufe) == 2


def test_neustart_aus_laufendem_zustand_ist_409(isolated_data_dir, kein_ffprobe_bedarf):
    analyse_id = _upload().json()["data"]["analyse_id"]
    assert client.post(f"/api/vision/analyses/{analyse_id}/preflight").status_code == 409


def test_unbekannte_analyse_ist_404(isolated_data_dir):
    assert client.get("/api/vision/analyses/20260719T221530Z_ffffff").status_code == 404
    assert client.get("/api/vision/analyses/quatsch").status_code == 404


# --- AC-7: Loeschen ---------------------------------------------------------


def test_loeschen_entfernt_zeile_und_verzeichnis(isolated_data_dir, kein_ffprobe_bedarf):
    analyse_id = _upload().json()["data"]["analyse_id"]
    _fertiger_job(isolated_data_dir, analyse_id, state="cancelled", message="abgebrochen")
    antwort = client.delete(f"/api/vision/analyses/{analyse_id}")
    assert antwort.status_code == 204
    assert _analysen(isolated_data_dir) == []
    assert not vision.analyse_dir(isolated_data_dir, analyse_id).exists()


def test_loeschen_bricht_laufenden_job_ab(isolated_data_dir, kein_ffprobe_bedarf, monkeypatch):
    monkeypatch.setattr(main, "_VISION_CANCEL_TIMEOUT_S", 0.3)
    analyse_id = _upload().json()["data"]["analyse_id"]
    con = connect_for_api(isolated_data_dir)
    try:
        job_id = list_cv_analysen(con)[0].preflight_job_id
    finally:
        con.close()
    verzeichnis = core_jobs.job_dir(isolated_data_dir, job_id)
    core_jobs.write_status(
        verzeichnis,
        core_jobs.JobStatus(
            job_id=job_id,
            job_type="cv-preflight",
            state="running",
            phase="stichproben",
            pid=None,
            heartbeat_utc=core_jobs.utc_now_iso(),
            started_at_utc=core_jobs.utc_now_iso(),
            finished_at_utc=None,
            message=None,
            cancel_requested=False,
            sources=[],
        ),
    )
    antwort = client.delete(f"/api/vision/analyses/{analyse_id}")
    # Der Job reagiert nicht (kein echter Prozess): 409, nichts wird geloescht.
    assert antwort.status_code == 409
    assert (verzeichnis / core_jobs.CANCEL_FILENAME).exists()
    assert len(_analysen(isolated_data_dir)) == 1
    assert vision.analyse_dir(isolated_data_dir, analyse_id).exists()


def test_loeschen_unbekannter_analyse_ist_404(isolated_data_dir):
    assert client.delete("/api/vision/analyses/20260719T221530Z_ffffff").status_code == 404


# --- Meldungstexte (AC-2: verletzte Grenze UND gemessener Wert) ------------


def test_groessen_meldung_nennt_die_echte_dateigroesse():
    """Nicht den Zaehlerstand im Abbruchmoment: der laege hoechstens einen
    Chunk ueber der Grenze und ergaebe zweimal dieselbe Zahl."""
    assert main._gb_text(11_400_000_000) == "11,4"
    assert main._gb_text(8_000_000_000) == "8,0"


def test_laengen_meldung_widerspricht_sich_nicht_bei_knapper_ueberschreitung():
    """130,4 Minuten gegen Grenze 130 darf nicht als '130 gegen 130' erscheinen."""
    assert main._minuten_text(130.0) == "130"
    assert main._minuten_text(130.4) == "130,4"
    assert main._minuten_text(130.4) != main._minuten_text(130.0)


def test_groessen_abbruch_kennzeichnet_unsichere_werte():
    """Ist die echte Dateigroesse nicht ermittelbar, faellt der Endpoint auf
    den Zaehlerstand zurueck und markiert ihn als Untergrenze — die Meldung
    sagt dann 'mehr als', statt einen Naeherungswert als exakt auszugeben.
    Ueber den TestClient ist der Zweig nicht erreichbar (dort traegt
    UploadFile immer eine Groesse), deshalb hier die Semantik direkt."""
    exakt = main._VideoZuGross(11_400_000_000)
    assert exakt.ungefaehr is False
    unsicher = main._VideoZuGross(8_000_001_024, True)
    assert unsicher.ungefaehr is True


# --- AC-7 Hauptpfad: Job reagiert auf den Abbruch --------------------------


def test_loeschen_wartet_auf_reagierenden_job_und_raeumt_dann_auf(
    isolated_data_dir, kein_ffprobe_bedarf, monkeypatch
):
    """Der eigentliche AC-7-Ablauf: laufender Job wird terminal, DANACH
    verschwinden Zeile und Dateien. Ohne diesen Test wuerde eine Regression
    in der Poll-Schleife (immer 409) von nichts bemerkt."""
    monkeypatch.setattr(main, "_VISION_CANCEL_TIMEOUT_S", 5.0)
    monkeypatch.setattr(main, "_VISION_CANCEL_POLL_S", 0.05)
    analyse_id = _upload().json()["data"]["analyse_id"]
    con = connect_for_api(isolated_data_dir)
    try:
        job_id = list_cv_analysen(con)[0].preflight_job_id
    finally:
        con.close()
    verzeichnis = core_jobs.job_dir(isolated_data_dir, job_id)

    def _status(state):
        return core_jobs.JobStatus(
            job_id=job_id,
            job_type="cv-preflight",
            state=state,
            phase="stichproben" if state == "running" else "abgeschlossen",
            pid=None,
            heartbeat_utc=core_jobs.utc_now_iso(),
            started_at_utc=core_jobs.utc_now_iso(),
            finished_at_utc=None if state == "running" else core_jobs.utc_now_iso(),
            message=None if state == "running" else "Abbruch angefordert.",
            cancel_requested=state != "running",
            sources=[],
        )

    core_jobs.write_status(verzeichnis, _status("running"))

    # Der Job reagiert auf die Cancel-Marke: sobald sie liegt, schreibt er
    # beim naechsten Lesen seinen Endzustand — genau wie ein echter Runner.
    echtes_lesen = main._read_job_checked

    def _reagierender_job(directory, config):
        if (directory / core_jobs.CANCEL_FILENAME).exists():
            core_jobs.write_status(directory, _status("cancelled"))
        return echtes_lesen(directory, config)

    monkeypatch.setattr(main, "_read_job_checked", _reagierender_job)

    antwort = client.delete(f"/api/vision/analyses/{analyse_id}")
    assert antwort.status_code == 204
    assert (verzeichnis / core_jobs.CANCEL_FILENAME).exists()
    assert _analysen(isolated_data_dir) == []
    assert not vision.analyse_dir(isolated_data_dir, analyse_id).exists()


# --- AC-6: verwaiste Zeile wird ehrlich und neu startbar -------------------


def test_analyse_ohne_lesbaren_jobstatus_wird_nach_ablauf_fehlgeschlagen(
    isolated_data_dir, kein_ffprobe_bedarf
):
    """Ohne Zeit-Fallback bliebe die Zeile ewig auf 'laeuft' und waere wegen
    des Neustart-Gates auch nicht mehr anstossbar: beide Haelften von AC-6."""
    analyse_id = _upload().json()["data"]["analyse_id"]
    con = connect_for_api(isolated_data_dir)
    try:
        job_id = list_cv_analysen(con)[0].preflight_job_id
    finally:
        con.close()
    # Job-Verzeichnis raeumen: es gibt keinen lesbaren Status mehr.
    shutil.rmtree(core_jobs.job_dir(isolated_data_dir, job_id), ignore_errors=True)

    # Frisch: die Zeile bleibt im Kaltstart-Fenster unangetastet.
    zeile = client.get("/api/vision/analyses").json()["data"]["analysen"][0]
    assert zeile["zustand"] == "preflight_laeuft"

    # Zeitstempel vordatieren, als waere der Kaltstart laengst vorbei.
    alt = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    con = connect_for_api(isolated_data_dir)
    try:
        with con:
            con.execute(
                "UPDATE cv_analysen SET geaendert_utc = ? WHERE analyse_id = ?",
                (alt, analyse_id),
            )
    finally:
        con.close()

    zeile = client.get("/api/vision/analyses").json()["data"]["analysen"][0]
    assert zeile["zustand"] == "preflight_fehlgeschlagen"
    assert zeile["grund"]
    # Und jetzt ist sie neu startbar (AC-6 zweite Haelfte).
    assert client.post(f"/api/vision/analyses/{analyse_id}/preflight").status_code == 200
