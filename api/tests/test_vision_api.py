"""Tests fuer die Vision-API (Story 8.1, AC-1 bis AC-7).

Schwerpunkt ist die Trust-Boundary des Uploads: Grenzverletzungen blockieren
VOR jedem Job-Start (weder Zeile noch Verzeichnis entstehen), der
angreiferkontrollierte Dateiname wird nie zum Pfadbestandteil, und ein
fehlender Befund ist typisierte Absenz mit deutschem Text, nie 500.
``subprocess.Popen`` ist gemockt: die Tests starten nie einen echten Job.
"""

import io
import json
import os
import shutil
import types

import duckdb
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from squadvector_api import main
from squadvector_api.main import app
from squadvector_core import jobs as core_jobs
from squadvector_core import vision
from squadvector_core.userstore import (
    UserStoreError,
    connect_for_api,
    insert_cv_analyse,
    list_cv_analysen,
)

client = TestClient(app)

VIDEO = b"\x00\x01" * 512


class FakePopen:
    """Ersetzt den detachten Start: merkt sich nur die Kommandozeile."""

    aufrufe: list[list[str]] = []

    def __init__(self, command, **kwargs):
        FakePopen.aufrufe.append(list(command))
        self.args = command
        # Lebende PID: der synthetische Platzhalter-Status aus dem
        # Kaltstart-Fenster darf nicht sofort als verwaist gelten.
        self.pid = os.getpid()

    def poll(self):
        return None


@pytest.fixture(autouse=True)
def kein_echter_job(monkeypatch):
    FakePopen.aufrufe = []
    monkeypatch.setattr(main.subprocess, "Popen", FakePopen)
    # Der Fake schreibt nie ein status.json: ohne kurzes Fenster wartet jeder
    # Upload die vollen 20 Sekunden ab.
    monkeypatch.setattr(main, "_JOB_START_TIMEOUT_S", 0.3)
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


def test_413_nennt_die_dateigroesse_nicht_den_abbruch_zaehler(isolated_data_dir, monkeypatch):
    """Der Zaehlerstand im Abbruchmoment liegt hoechstens einen Chunk ueber
    der Grenze und ergaebe zweimal dieselbe Zahl. Damit Dateigroesse und
    Zaehler weit auseinanderliegen, kuendigt der Client hier keine
    Content-Length an (die Vorpruefung greift also nicht) und meldet 3 GB,
    waehrend nur wenige MB durch den Streaming-Cap laufen.

    Ueber den TestClient ist das nicht baubar: dort ist ``UploadFile.size``
    immer die real uebertragene Byte-Zahl. Deshalb der direkte Aufruf.
    """
    original = main._vision_config

    def _klein():
        from dataclasses import replace

        return replace(original(), max_groesse_gb=0.001)  # 1 MB Grenze

    monkeypatch.setattr(main, "_vision_config", _klein)
    luegender_upload = types.SimpleNamespace(
        filename="spiel.mp4",
        size=3_000_000_000,
        file=io.BytesIO(b"x" * 3_000_000),
    )
    ohne_content_length = types.SimpleNamespace(headers={})

    with pytest.raises(HTTPException) as fehler:
        main.post_vision_analyse(ohne_content_length, luegender_upload)

    assert fehler.value.status_code == 413
    # Die echte Dateigroesse, nicht der Zaehler (der stuende bei 0,0 GB).
    assert "3,0 GB" in fehler.value.detail
    assert _analysen(isolated_data_dir) == []
    assert _cv_verzeichnisse(isolated_data_dir) == []


def test_angekuendigte_ueberlaenge_ist_413_vor_dem_streamen(isolated_data_dir, monkeypatch):
    """Eine Content-Length jenseits der Grenze wird abgelehnt, bevor
    irgendetwas geschrieben oder auch nur der Plattenplatz geprueft wird:
    der Platz-Check wuerde hier sonst 507 liefern."""
    monkeypatch.setattr(main, "_freier_platz_bytes", lambda pfad: 0)
    request = types.SimpleNamespace(headers={"content-length": str(9 * 1_000_000_000)})
    datei = types.SimpleNamespace(filename="spiel.mp4", size=None, file=io.BytesIO(b""))

    with pytest.raises(HTTPException) as fehler:
        main.post_vision_analyse(request, datei)

    assert fehler.value.status_code == 413
    assert "9,0 GB" in fehler.value.detail
    assert _cv_verzeichnisse(isolated_data_dir) == []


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
    ("boeser_name", "uebertragen"),
    [
        ("../../../evil.mp4", "../../../evil.mp4"),
        ("/etc/passwd.mp4", "/etc/passwd.mp4"),
        # Steuerzeichen kodiert der HTTP-Client im multipart-Header.
        ("spiel\x00.mp4", "spiel%00.mp4"),
        ("-rf.mp4", "-rf.mp4"),
        ("..\\..\\evil.mp4", "..\\..\\evil.mp4"),
    ],
)
def test_dateiname_wird_nie_zum_pfadbestandteil(
    isolated_data_dir, kein_ffprobe_bedarf, boeser_name, uebertragen
):
    antwort = _upload(boeser_name)
    assert antwort.status_code == 200
    analyse_id = antwort.json()["data"]["analyse_id"]
    verzeichnis = vision.analyse_dir(isolated_data_dir, analyse_id)
    # Gespeichert wird immer unter original<Endung aus der Allowlist>
    assert [p.name for p in (verzeichnis / vision.INPUT_DIRNAME).iterdir()] == ["original.mp4"]
    # ausserhalb von data/cv/<id>/ ist nichts entstanden
    assert _cv_verzeichnisse(isolated_data_dir) == [verzeichnis]
    # E-6: Der Rohname wandert unveraendert und ausschliesslich als
    # Anzeigetext nach cv_analysen.dateiname.
    assert _analysen(isolated_data_dir)[0].dateiname == uebertragen
    # ... und kein Bestandteil davon hat je das Dateisystem erreicht.
    entstanden = {p.name for p in isolated_data_dir.rglob("*")}
    assert not {n for n in entstanden if "evil" in n or "passwd" in n or "rf.mp4" in n}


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


def test_kaltstart_hinterlegt_lesbaren_platzhalter_status(
    isolated_data_dir, kein_ffprobe_bedarf
):
    """Der Job schreibt sein status.json erst nach dem Start. Ohne den
    synthetischen queued-Status faende ein Loeschen im Kaltstart-Fenster
    nichts vor und raeumte die Dateien unter dem laufenden Job weg (AC-7)."""
    _upload()
    con = connect_for_api(isolated_data_dir)
    try:
        job_id = list_cv_analysen(con)[0].preflight_job_id
    finally:
        con.close()
    status = core_jobs.read_status(core_jobs.job_dir(isolated_data_dir, job_id))
    assert status.state == core_jobs.STATE_QUEUED
    assert status.job_type == "cv-preflight"
    assert status.pid == os.getpid()  # lebend, sonst gaelte er sofort als verwaist


# --- AD-6: Job-Domaenen sind getrennt --------------------------------------


def test_laufender_eignungs_check_blockiert_keinen_refresh(
    isolated_data_dir, kein_ffprobe_bedarf
):
    """Vision und Snapshot teilen sich das Job-Verzeichnis, aber nicht das
    Single-Flight-Gate. Und die Daten-Seite zeigt Vision-Laeufe nicht."""
    _upload()
    antwort = client.post("/api/jobs/refresh", json={})
    assert antwort.status_code == 200
    # Der Eignungs-Check hat ein Job-Verzeichnis mit lesbarem Status, taucht
    # auf der Daten-Seite aber nicht auf.
    assert len(core_jobs.list_job_ids(isolated_data_dir)) == 2
    assert client.get("/api/jobs").json()["data"]["jobs"] == []


def test_laufender_refresh_blockiert_keinen_eignungs_check(
    isolated_data_dir, kein_ffprobe_bedarf
):
    job_id = "20260712T080000Z_aaaaaa"
    core_jobs.write_status(
        core_jobs.job_dir(isolated_data_dir, job_id),
        core_jobs.JobStatus(
            job_id=job_id,
            job_type="refresh",
            state="running",
            phase="quellen",
            pid=os.getpid(),
            heartbeat_utc=core_jobs.utc_now_iso(),
            started_at_utc=core_jobs.utc_now_iso(),
            finished_at_utc=None,
            message=None,
            cancel_requested=False,
            sources=[],
        ),
    )
    assert _upload().status_code == 200


def test_zweiter_upload_im_kaltstart_fenster_ist_409(isolated_data_dir, kein_ffprobe_bedarf):
    """Der erste Eignungs-Check haelt das Vision-Lock im Kaltstart-Fenster noch
    nicht (das Lockfile entsteht erst im Job-Prozess). Ohne die Aktiv-Pruefung
    liefe der zweite Upload an und stuerbe erst am flock als fehlgeschlagener
    Job, statt hier sauber mit 409 zu antworten."""
    assert _upload().status_code == 200
    zweiter = _upload()
    assert zweiter.status_code == 409
    assert "Vision-Lauf" in zweiter.json()["detail"]
    assert len(FakePopen.aufrufe) == 1  # kein zweiter Job gestartet


def test_laufender_backfill_bleibt_sichtbar_und_blockiert_den_refresh(isolated_data_dir):
    """Gegenprobe zur Vision-Ausnahme: alles ausser Vision gehoert in die
    Snapshot-Domaene. Ein Backfill taucht auf der Daten-Seite auf und haelt
    das Single-Flight-Gate im Kaltstart-Fenster geschlossen."""
    job_id = "20260712T090000Z_bbbbbb"
    core_jobs.write_status(
        core_jobs.job_dir(isolated_data_dir, job_id),
        core_jobs.JobStatus(
            job_id=job_id,
            job_type="backfill",
            state="running",
            phase="saisons",
            pid=os.getpid(),
            heartbeat_utc=core_jobs.utc_now_iso(),
            started_at_utc=core_jobs.utc_now_iso(),
            finished_at_utc=None,
            message=None,
            cancel_requested=False,
            sources=[],
        ),
    )
    jobs = client.get("/api/jobs").json()["data"]["jobs"]
    assert [job["job_type"] for job in jobs] == ["backfill"]
    assert client.post("/api/jobs/refresh", json={}).status_code == 409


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


def test_nicht_lesbarer_nutzer_store_ist_409_statt_500(
    isolated_data_dir, kein_ffprobe_bedarf, monkeypatch
):
    """Eine gesperrte app.db beim Nachziehen ist ein Zustandskonflikt mit
    deutschem Text, kein Traceback-500."""
    analyse_id = _upload().json()["data"]["analyse_id"]

    def _boom(store, data_dir, config, analyse):
        raise UserStoreError("Die Datenbank ist gesperrt.")

    monkeypatch.setattr(main, "_ziehe_zustand_nach", _boom)
    antwort = client.get(f"/api/vision/analyses/{analyse_id}")
    assert antwort.status_code == 409
    assert "Nutzer-Store" in antwort.json()["detail"]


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


# --- Story 8.2, T-8.6: Voll-Lauf starten, abbrechen, nachziehen ------------


def _zeile(data_dir, analyse_id):
    con = connect_for_api(data_dir)
    try:
        for eintrag in list_cv_analysen(con):
            if eintrag.analyse_id == analyse_id:
                return eintrag
    finally:
        con.close()
    raise AssertionError(f"Analyse {analyse_id} steht nicht im Nutzer-Store.")


def _schreibe_jobstatus(
    data_dir,
    job_id,
    job_type,
    *,
    state,
    phase="abgeschlossen",
    message=None,
    fortschritt=None,
    pid=None,
    heartbeat=None,
):
    terminal = state in core_jobs.TERMINAL_STATES
    core_jobs.write_status(
        core_jobs.job_dir(data_dir, job_id),
        core_jobs.JobStatus(
            job_id=job_id,
            job_type=job_type,
            state=state,
            phase=phase,
            pid=pid,
            heartbeat_utc=heartbeat or core_jobs.utc_now_iso(),
            started_at_utc=core_jobs.utc_now_iso(),
            finished_at_utc=core_jobs.utc_now_iso() if terminal else None,
            message=message,
            cancel_requested=False,
            sources=[],
            fortschritt=fortschritt,
        ),
    )


def _bestandene_analyse(data_dir) -> str:
    """Upload plus bestandener Eignungs-Check: der Ausgangspunkt des Voll-Laufs."""
    analyse_id = _upload().json()["data"]["analyse_id"]
    _schreibe_jobstatus(
        data_dir,
        _zeile(data_dir, analyse_id).preflight_job_id,
        "cv-preflight",
        state="succeeded",
        message="fertig",
    )
    _schreibe_befund(data_dir, analyse_id, geeignet=True)
    zustand = client.get(f"/api/vision/analyses/{analyse_id}").json()["data"]["zustand"]
    assert zustand == "preflight_bestanden"
    return analyse_id


def _starte_lauf(analyse_id, **koerper):
    return client.post(f"/api/vision/analyses/{analyse_id}/tracking", json=koerper or {})


# Pflicht-Artefakte eines abgeschlossenen Voll-Laufs (Story 8.2 tracks/,
# Story 8.3 der Rest): (schluessel, unterordner, dateiname, inhalt-bytes).
_ERGEBNIS_ARTEFAKTE = (
    ("tracks", vision.TRACKS_DIRNAME, vision.TRACKS_FILENAME, b"PAR1"),
    ("positionen", vision.CALIBRATION_DIRNAME, vision.POSITIONEN_FILENAME, b"PAR1"),
    ("track_kennzahlen", vision.METRICS_DIRNAME, vision.TRACK_KENNZAHLEN_FILENAME, b"PAR1"),
    ("team_kennzahlen", vision.METRICS_DIRNAME, vision.TEAM_KENNZAHLEN_FILENAME, b"{}\n"),
    ("guete", vision.QUALITY_DIRNAME, vision.GUETE_FILENAME, b"{}\n"),
)


def _schreibe_ergebnis(data_dir, analyse_id, *, manifest=True, ohne=()):
    """Legt alle Pflicht-Artefakte eines Voll-Laufs an; ``ohne`` laesst welche weg."""
    verzeichnis = vision.analyse_dir(data_dir, analyse_id)
    for schluessel, unterordner, datei, inhalt in _ERGEBNIS_ARTEFAKTE:
        ordner = verzeichnis / unterordner
        ordner.mkdir(parents=True, exist_ok=True)
        if schluessel not in ohne:
            (ordner / datei).write_bytes(inhalt)
    if manifest:
        (verzeichnis / vision.MANIFEST_FILENAME).write_text(
            json.dumps({"schema_version": 1, "analyse_id": analyse_id}), encoding="utf-8"
        )


def _bis_fertig(data_dir, analyse_id) -> str:
    """Analyse ueber einen abgeschlossenen Voll-Lauf nach tracking_fertig bringen."""
    assert _starte_lauf(analyse_id, kandidat="a").status_code == 200
    job_id = _zeile(data_dir, analyse_id).tracking_job_id
    _schreibe_jobstatus(data_dir, job_id, "cv-tracking", state="succeeded", message="fertig")
    _schreibe_ergebnis(data_dir, analyse_id)
    zustand = client.get(f"/api/vision/analyses/{analyse_id}").json()["data"]["zustand"]
    assert zustand == "tracking_fertig"
    return job_id


def test_voll_lauf_start_aus_bestandenem_check(isolated_data_dir, kein_ffprobe_bedarf):
    analyse_id = _bestandene_analyse(isolated_data_dir)
    antwort = _starte_lauf(analyse_id, kandidat="a")
    assert antwort.status_code == 200
    daten = antwort.json()["data"]
    assert daten["zustand"] == "tracking_laeuft"
    assert daten["tracking_job_id"]

    kommando = FakePopen.aufrufe[-1]
    assert "cv-tracking" in kommando
    assert kommando[kommando.index("--kandidat") + 1] == "a"
    assert kommando[kommando.index("--analyse-id") + 1] == analyse_id
    assert kommando[kommando.index("--job-id") + 1] == daten["tracking_job_id"]


def test_voll_lauf_aus_warnung_ist_409_ohne_job(isolated_data_dir, kein_ffprobe_bedarf):
    """AD-6: erst bestaetigen, dann laufen lassen. preflight_warnung startet nicht."""
    analyse_id = _upload().json()["data"]["analyse_id"]
    _schreibe_jobstatus(
        isolated_data_dir,
        _zeile(isolated_data_dir, analyse_id).preflight_job_id,
        "cv-preflight",
        state="succeeded",
    )
    _schreibe_befund(isolated_data_dir, analyse_id, geeignet=False)
    assert (
        client.get(f"/api/vision/analyses/{analyse_id}").json()["data"]["zustand"]
        == "preflight_warnung"
    )
    vorher = len(FakePopen.aufrufe)

    antwort = _starte_lauf(analyse_id, kandidat="a")
    assert antwort.status_code == 409
    assert antwort.headers["content-type"].startswith("application/problem+json")
    assert "preflight_warnung" in antwort.json()["detail"]
    assert len(FakePopen.aufrufe) == vorher
    assert _zeile(isolated_data_dir, analyse_id).zustand == "preflight_warnung"

    # Nach dem Bestaetigen laeuft er.
    assert client.post(f"/api/vision/analyses/{analyse_id}/confirm").status_code == 200
    assert _starte_lauf(analyse_id, kandidat="a").status_code == 200


def test_belegtes_vision_lock_laesst_den_zustand_stehen(isolated_data_dir, kein_ffprobe_bedarf):
    analyse_id = _bestandene_analyse(isolated_data_dir)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(
            core_jobs, "probe_lock_owner", lambda data_dir, domain="snapshot": "job:anderer"
        )
        vorher = len(FakePopen.aufrufe)
        antwort = _starte_lauf(analyse_id, kandidat="a")
    assert antwort.status_code == 409
    assert "Vision-Lauf" in antwort.json()["detail"]
    assert len(FakePopen.aufrufe) == vorher
    # Kein 'tracking_laeuft' ohne Job: der Ausgangszustand bleibt.
    zeile = _zeile(isolated_data_dir, analyse_id)
    assert zeile.zustand == "preflight_bestanden"
    assert zeile.tracking_job_id is None


def test_belegtes_vision_lock_loescht_die_alten_tracks_nicht(
    isolated_data_dir, kein_ffprobe_bedarf
):
    """Regression: der 409 muss VOR dem Wegraeumen von tracks/ kommen.

    Ein Neu-Lauf raeumt die alten Artefakte weg, weil er neue anonyme
    Track-IDs vergibt. Kam der Lock-409 danach, waren die Artefakte des
    vorigen Laufs weg, die Zeile stand weiter auf 'fertig' und der
    Zustands-Abgleich fasst eine terminale Zeile nie wieder an: die
    Oberflaeche zeigte dauerhaft 'fertig' ohne Ergebnis.
    """
    analyse_id = _bestandene_analyse(isolated_data_dir)
    verzeichnis = vision.analyse_dir(isolated_data_dir, analyse_id)
    tracks = verzeichnis / vision.TRACKS_DIRNAME
    tracks.mkdir(parents=True, exist_ok=True)
    (tracks / "tracks.parquet").write_bytes(b"alter-lauf")
    manifest = verzeichnis / vision.MANIFEST_FILENAME
    manifest.write_text('{"schema_version": 1}', encoding="utf-8")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(
            core_jobs, "probe_lock_owner", lambda data_dir, domain="snapshot": "job:anderer"
        )
        antwort = _starte_lauf(analyse_id, kandidat="a")

    assert antwort.status_code == 409
    assert (tracks / "tracks.parquet").read_bytes() == b"alter-lauf"
    assert manifest.read_text(encoding="utf-8") == '{"schema_version": 1}'


def test_gewaehlter_stack_startet_ohne_ausdruecklichen_kandidaten(
    isolated_data_dir, kein_ffprobe_bedarf
):
    """Correct-Course 2026-07-22: mit vision.auswahl_gate.gewaehlt: b startet der
    Voll-Lauf ohne Kandidaten-Angabe und faehrt den gewaehlten Stack (AR-21,
    Modellwahl bleibt nachvollziehbar, weil sie in der Config steht)."""
    analyse_id = _bestandene_analyse(isolated_data_dir)
    gewaehlt = main._vision_config().auswahl_gate.gewaehlt
    assert gewaehlt == "b"
    antwort = client.post(f"/api/vision/analyses/{analyse_id}/tracking", json={})
    assert antwort.status_code == 200
    kommando = FakePopen.aufrufe[-1]
    assert "cv-tracking" in kommando
    assert kommando[kommando.index("--kandidat") + 1] == gewaehlt


def test_ohne_gate_entscheid_und_ohne_kandidat_ist_409():
    """Der Guard bleibt bestehen: ohne gewaehlt und ohne Angabe kein stiller
    Fallback auf den ersten Kandidaten (AR-21). Gegen einen Config-Stub geprueft,
    weil die versionierte Config seit dem Correct-Course gewaehlt: b traegt."""
    from types import SimpleNamespace

    config = SimpleNamespace(
        auswahl_gate=SimpleNamespace(
            gewaehlt=None,
            kandidaten=(SimpleNamespace(name="a"), SimpleNamespace(name="b")),
        )
    )
    with pytest.raises(main.HTTPException) as exc:
        main._kandidat_fuer_lauf(config, None)
    assert exc.value.status_code == 409
    assert "vision.auswahl_gate.gewaehlt" in exc.value.detail


def test_unbekannter_kandidat_ist_422(isolated_data_dir, kein_ffprobe_bedarf):
    analyse_id = _bestandene_analyse(isolated_data_dir)
    antwort = _starte_lauf(analyse_id, kandidat="z")
    assert antwort.status_code == 422
    assert "z" in antwort.json()["detail"]


def test_unbekannte_analyse_ist_404_vor_der_kandidaten_pruefung(isolated_data_dir):
    """T-6.4 Reihenfolge: erst die Analyse laden, dann den Kandidaten
    aufloesen. Sonst antwortete eine unbekannte Analyse ohne Kandidat mit 409
    (kein Gate-Entscheid) und mit unbekanntem Kandidaten mit 422."""
    ohne_kandidat = client.post("/api/vision/analyses/gibtsnicht/tracking", json={})
    assert ohne_kandidat.status_code == 404
    falscher_kandidat = client.post(
        "/api/vision/analyses/gibtsnicht/tracking", json={"kandidat": "z"}
    )
    assert falscher_kandidat.status_code == 404


def test_laufendes_tracking_blockiert_refresh_nicht_aber_den_zweiten_lauf(
    isolated_data_dir, kein_ffprobe_bedarf
):
    """AC-7, zweite Haelfte: das Vision-Lock haelt den Forecast-Refresh nicht
    auf, wohl aber einen zweiten Voll-Lauf. Und ein cv-tracking-Job taucht auf
    der Daten-Seite nicht auf (T-6.1)."""
    erste = _bestandene_analyse(isolated_data_dir)
    zweite = _bestandene_analyse(isolated_data_dir)
    assert _starte_lauf(erste, kandidat="a").status_code == 200

    assert client.post("/api/jobs/refresh", json={}).status_code == 200
    assert client.get("/api/jobs").json()["data"]["jobs"] == []

    zweiter = _starte_lauf(zweite, kandidat="a")
    assert zweiter.status_code == 409
    assert "Vision-Lauf" in zweiter.json()["detail"]
    assert _zeile(isolated_data_dir, zweite).zustand == "preflight_bestanden"


def test_phase_und_fortschritt_werden_durchgereicht(isolated_data_dir, kein_ffprobe_bedarf):
    analyse_id = _bestandene_analyse(isolated_data_dir)
    _starte_lauf(analyse_id, kandidat="a")
    job_id = _zeile(isolated_data_dir, analyse_id).tracking_job_id
    _schreibe_jobstatus(
        isolated_data_dir,
        job_id,
        "cv-tracking",
        state="running",
        phase="objekterkennung",
        fortschritt=0.25,
        pid=os.getpid(),
    )
    daten = client.get(f"/api/vision/analyses/{analyse_id}").json()["data"]
    assert daten["zustand"] == "tracking_laeuft"
    assert daten["phase"] == "objekterkennung"
    assert daten["fortschritt"] == 0.25


def test_succeeded_ohne_tracks_ist_fehlgeschlagen_statt_500(
    isolated_data_dir, kein_ffprobe_bedarf
):
    """AR-7: fehlende Dateien bei existierender Zeile sind typisierte Absenz."""
    analyse_id = _bestandene_analyse(isolated_data_dir)
    _starte_lauf(analyse_id, kandidat="a")
    job_id = _zeile(isolated_data_dir, analyse_id).tracking_job_id
    _schreibe_jobstatus(isolated_data_dir, job_id, "cv-tracking", state="succeeded")
    antwort = client.get("/api/vision/analyses")
    assert antwort.status_code == 200
    zeile = antwort.json()["data"]["analysen"][0]
    assert zeile["zustand"] == "tracking_fehlgeschlagen"
    assert "Tracks" in zeile["grund"]


def test_succeeded_mit_leerem_manifest_ist_fehlgeschlagen(
    isolated_data_dir, kein_ffprobe_bedarf
):
    """Story 8.1 legt manifest.json als leere Huelle '{}' an: eine reine
    Existenzpruefung wuerde einen Lauf durchwinken, der nichts geschrieben hat."""
    analyse_id = _bestandene_analyse(isolated_data_dir)
    _starte_lauf(analyse_id, kandidat="a")
    job_id = _zeile(isolated_data_dir, analyse_id).tracking_job_id
    _schreibe_jobstatus(isolated_data_dir, job_id, "cv-tracking", state="succeeded")
    _schreibe_ergebnis(isolated_data_dir, analyse_id, manifest=False)
    assert (
        json.loads(
            (vision.analyse_dir(isolated_data_dir, analyse_id) / vision.MANIFEST_FILENAME)
            .read_text(encoding="utf-8")
        )
        == {}
    )
    zeile = client.get("/api/vision/analyses").json()["data"]["analysen"][0]
    assert zeile["zustand"] == "tracking_fehlgeschlagen"
    assert "Manifest" in zeile["grund"]


@pytest.mark.parametrize(
    "fehlend, stichwort",
    [
        ("positionen", "Positionsdaten"),
        ("track_kennzahlen", "Track-Kennzahlen"),
        ("team_kennzahlen", "Team-Kennzahlen"),
        ("guete", "Qualitaets-Kennzeichnung"),
    ],
)
def test_succeeded_ohne_kennzahlen_artefakt_ist_fehlgeschlagen(
    isolated_data_dir, kein_ffprobe_bedarf, fehlend, stichwort
):
    """Story 8.3: der Voll-Lauf endet erst nach Kalibrierung und Kennzahlen.
    Fehlt eines der Pflicht-Artefakte, ist der Lauf fehlgeschlagen mit
    deutschem Grund, nie ein 500 (AR-7)."""
    analyse_id = _bestandene_analyse(isolated_data_dir)
    _starte_lauf(analyse_id, kandidat="a")
    job_id = _zeile(isolated_data_dir, analyse_id).tracking_job_id
    _schreibe_jobstatus(isolated_data_dir, job_id, "cv-tracking", state="succeeded")
    _schreibe_ergebnis(isolated_data_dir, analyse_id, ohne={fehlend})
    antwort = client.get("/api/vision/analyses")
    assert antwort.status_code == 200
    zeile = antwort.json()["data"]["analysen"][0]
    assert zeile["zustand"] == "tracking_fehlgeschlagen"
    assert stichwort in zeile["grund"]


def test_vollstaendige_kennzahlen_artefakte_gelten_als_fertig(
    isolated_data_dir, kein_ffprobe_bedarf
):
    """Alle sechs Pflicht-Artefakte plus gefuelltes Manifest: tracking_fertig."""
    analyse_id = _bestandene_analyse(isolated_data_dir)
    _starte_lauf(analyse_id, kandidat="a")
    job_id = _zeile(isolated_data_dir, analyse_id).tracking_job_id
    _schreibe_jobstatus(isolated_data_dir, job_id, "cv-tracking", state="succeeded")
    _schreibe_ergebnis(isolated_data_dir, analyse_id)
    zeile = client.get("/api/vision/analyses").json()["data"]["analysen"][0]
    assert zeile["zustand"] == "tracking_fertig"


def test_neu_lauf_stasht_und_stellt_alle_ergebnis_ordner_zurueck(
    isolated_data_dir, kein_ffprobe_bedarf
):
    """Ein 409 beim Neustart stellt tracks/, calibration/, metrics/ UND
    quality/ des Vorlaufs unveraendert zurueck (Story 8.3)."""
    analyse_id = _bestandene_analyse(isolated_data_dir)
    _bis_fertig(isolated_data_dir, analyse_id)
    verzeichnis = vision.analyse_dir(isolated_data_dir, analyse_id)
    # Marker-Inhalte je Ergebnis-Ordner, um das echte Zurueckstellen zu belegen.
    marker = {
        vision.CALIBRATION_DIRNAME + "/" + vision.POSITIONEN_FILENAME: b"POSI",
        vision.METRICS_DIRNAME + "/" + vision.TRACK_KENNZAHLEN_FILENAME: b"TRKZ",
        vision.QUALITY_DIRNAME + "/" + vision.GUETE_FILENAME: b"{\"x\":1}\n",
    }
    for rel, inhalt in marker.items():
        (verzeichnis / rel).write_bytes(inhalt)
    antworten = iter([None])  # erster Check frei, Re-Check belegt

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(
            core_jobs,
            "probe_lock_owner",
            lambda data_dir, domain="snapshot": next(antworten, "job:anderer"),
        )
        antwort = _starte_lauf(analyse_id, kandidat="b")

    assert antwort.status_code == 409
    for rel, inhalt in marker.items():
        assert (verzeichnis / rel).read_bytes() == inhalt
    assert not (verzeichnis / main._TRACKS_STASH_DIRNAME).exists()
    assert _zeile(isolated_data_dir, analyse_id).zustand == "tracking_fertig"


def test_abgebrochener_lauf_ist_abgebrochen_nicht_fehlgeschlagen(
    isolated_data_dir, kein_ffprobe_bedarf
):
    """AC-3: die Liste zeigt 'abgebrochen', und die Analyse ist neu startbar."""
    analyse_id = _bestandene_analyse(isolated_data_dir)
    _starte_lauf(analyse_id, kandidat="a")
    job_id = _zeile(isolated_data_dir, analyse_id).tracking_job_id
    _schreibe_jobstatus(
        isolated_data_dir,
        job_id,
        "cv-tracking",
        state="cancelled",
        message="Der Voll-Lauf wurde abgebrochen. Video und Eignungs-Befund bleiben erhalten.",
    )
    zeile = client.get("/api/vision/analyses").json()["data"]["analysen"][0]
    assert zeile["zustand"] == "tracking_abgebrochen"
    assert "abgebrochen" in zeile["grund"]
    assert _starte_lauf(analyse_id, kandidat="a").status_code == 200


def test_fehlgeschlagener_lauf_traegt_den_klartext_grund(isolated_data_dir, kein_ffprobe_bedarf):
    analyse_id = _bestandene_analyse(isolated_data_dir)
    _starte_lauf(analyse_id, kandidat="a")
    job_id = _zeile(isolated_data_dir, analyse_id).tracking_job_id
    _schreibe_jobstatus(
        isolated_data_dir,
        job_id,
        "cv-tracking",
        state="failed",
        message="Die Objekterkennung hat im ganzen Video keine Spieler gefunden.",
    )
    zeile = client.get("/api/vision/analyses").json()["data"]["analysen"][0]
    assert zeile["zustand"] == "tracking_fehlgeschlagen"
    assert "keine Spieler" in zeile["grund"]
    assert _starte_lauf(analyse_id, kandidat="a").status_code == 200


def test_verwaister_lauf_wird_fehlgeschlagen_mit_verwaist_grund(
    isolated_data_dir, kein_ffprobe_bedarf
):
    """AC-5: ausgebliebener Heartbeat nach einem Neustart von API und App."""
    analyse_id = _bestandene_analyse(isolated_data_dir)
    _starte_lauf(analyse_id, kandidat="a")
    job_id = _zeile(isolated_data_dir, analyse_id).tracking_job_id
    _schreibe_jobstatus(
        isolated_data_dir,
        job_id,
        "cv-tracking",
        state="running",
        phase="objekterkennung",
        heartbeat=(datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(),
    )
    zeile = client.get("/api/vision/analyses").json()["data"]["analysen"][0]
    assert zeile["zustand"] == "tracking_fehlgeschlagen"
    assert zeile["grund"]


def test_abbruch_setzt_die_marke_und_loescht_nichts(isolated_data_dir, kein_ffprobe_bedarf):
    """AC-3: der Abbruch-Endpunkt haelt den Job an, entfernt aber nichts —
    anders als das Loeschen aus Story 8.1."""
    analyse_id = _bestandene_analyse(isolated_data_dir)
    _starte_lauf(analyse_id, kandidat="a")
    job_id = _zeile(isolated_data_dir, analyse_id).tracking_job_id
    _schreibe_jobstatus(
        isolated_data_dir,
        job_id,
        "cv-tracking",
        state="running",
        phase="objekterkennung",
        pid=os.getpid(),
    )
    antwort = client.post(f"/api/vision/analyses/{analyse_id}/tracking/cancel")
    assert antwort.status_code == 200
    assert antwort.json()["data"]["zustand"] == "tracking_laeuft"
    assert (core_jobs.job_dir(isolated_data_dir, job_id) / core_jobs.CANCEL_FILENAME).exists()
    assert vision.analyse_dir(isolated_data_dir, analyse_id).is_dir()
    assert len(_analysen(isolated_data_dir)) == 1

    # Der Job meldet den Abbruch: die Zeile zieht nach.
    _schreibe_jobstatus(
        isolated_data_dir, job_id, "cv-tracking", state="cancelled", message="Abbruch."
    )
    assert (
        client.get(f"/api/vision/analyses/{analyse_id}").json()["data"]["zustand"]
        == "tracking_abgebrochen"
    )


def test_abbruch_ohne_laufenden_lauf_ist_409(isolated_data_dir, kein_ffprobe_bedarf):
    analyse_id = _bestandene_analyse(isolated_data_dir)
    antwort = client.post(f"/api/vision/analyses/{analyse_id}/tracking/cancel")
    assert antwort.status_code == 409
    assert "preflight_bestanden" in antwort.json()["detail"]


def test_loeschen_bricht_laufendes_tracking_ab(isolated_data_dir, kein_ffprobe_bedarf, monkeypatch):
    """T-6.7: ohne den Tracking-Zweig raeumte DELETE Zeile und Dateien unter
    dem laufenden Job weg."""
    monkeypatch.setattr(main, "_VISION_CANCEL_TIMEOUT_S", 0.3)
    monkeypatch.setattr(main, "_VISION_CANCEL_POLL_S", 0.05)
    analyse_id = _bestandene_analyse(isolated_data_dir)
    _starte_lauf(analyse_id, kandidat="a")
    job_id = _zeile(isolated_data_dir, analyse_id).tracking_job_id
    verzeichnis = core_jobs.job_dir(isolated_data_dir, job_id)
    _schreibe_jobstatus(
        isolated_data_dir,
        job_id,
        "cv-tracking",
        state="running",
        phase="objekterkennung",
        pid=os.getpid(),
    )
    # Der Job reagiert nicht: 409, nichts verschwindet.
    antwort = client.delete(f"/api/vision/analyses/{analyse_id}")
    assert antwort.status_code == 409
    assert "Voll-Lauf" in antwort.json()["detail"]
    assert (verzeichnis / core_jobs.CANCEL_FILENAME).exists()
    assert len(_analysen(isolated_data_dir)) == 1
    assert vision.analyse_dir(isolated_data_dir, analyse_id).exists()

    # Erst mit dem terminalen Zustand verschwinden Zeile und Verzeichnis.
    _schreibe_jobstatus(
        isolated_data_dir, job_id, "cv-tracking", state="cancelled", message="Abbruch."
    )
    assert client.delete(f"/api/vision/analyses/{analyse_id}").status_code == 204
    assert _analysen(isolated_data_dir) == []
    assert not vision.analyse_dir(isolated_data_dir, analyse_id).exists()


def test_neu_lauf_aus_fertig_raeumt_die_alten_tracks(isolated_data_dir, kein_ffprobe_bedarf):
    """Neue Tracks tragen neue anonyme IDs: alte Artefakte duerfen nicht
    daneben ueberleben (Story 8.5 setzt darauf auf)."""
    analyse_id = _bestandene_analyse(isolated_data_dir)
    _bis_fertig(isolated_data_dir, analyse_id)
    tracks = vision.analyse_dir(isolated_data_dir, analyse_id) / vision.TRACKS_DIRNAME
    (tracks / "lauf.json").write_text("{}", encoding="utf-8")

    assert _starte_lauf(analyse_id, kandidat="b").status_code == 200
    assert _zeile(isolated_data_dir, analyse_id).zustand == "tracking_laeuft"
    assert tracks.is_dir()
    assert list(tracks.iterdir()) == []
    assert FakePopen.aufrufe[-1][-1] == "b"


def test_popen_fehler_stellt_alte_artefakte_zurueck(
    isolated_data_dir, kein_ffprobe_bedarf, monkeypatch
):
    """Ein OSError aus Popen ist ein 500 — aber die Artefakte des vorigen
    Laufs und der Zeilen-Zustand bleiben unangetastet (Umbenennen statt
    Loeschen, Zuruecknehmen bei Fehlstart)."""
    analyse_id = _bestandene_analyse(isolated_data_dir)
    _bis_fertig(isolated_data_dir, analyse_id)
    verzeichnis = vision.analyse_dir(isolated_data_dir, analyse_id)
    altes_manifest = (verzeichnis / vision.MANIFEST_FILENAME).read_text(encoding="utf-8")

    def _kein_start(*args, **kwargs):
        raise OSError("Prozess-Limit erreicht")

    monkeypatch.setattr(main.subprocess, "Popen", _kein_start)
    antwort = _starte_lauf(analyse_id, kandidat="b")

    assert antwort.status_code == 500
    tracks = verzeichnis / vision.TRACKS_DIRNAME
    assert (tracks / vision.TRACKS_FILENAME).read_bytes() == b"PAR1"
    assert (verzeichnis / vision.MANIFEST_FILENAME).read_text(encoding="utf-8") == altes_manifest
    assert not (verzeichnis / main._TRACKS_STASH_DIRNAME).exists()
    assert _zeile(isolated_data_dir, analyse_id).zustand == "tracking_fertig"


def test_spaeter_lock_409_stellt_die_alten_artefakte_zurueck(
    isolated_data_dir, kein_ffprobe_bedarf
):
    """TOCTOU-Rest: belegt ein paralleler Request die Vision-Domaene zwischen
    dem ersten Check und dem Re-Check in _starte_vision_job, kommt der 409
    nach dem Beiseitestellen — alte Tracks und altes Manifest muessen dann
    unveraendert zurueckkommen."""
    analyse_id = _bestandene_analyse(isolated_data_dir)
    _bis_fertig(isolated_data_dir, analyse_id)
    verzeichnis = vision.analyse_dir(isolated_data_dir, analyse_id)
    altes_manifest = (verzeichnis / vision.MANIFEST_FILENAME).read_text(encoding="utf-8")
    antworten = iter([None])  # erster Check frei, Re-Check belegt

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(
            core_jobs,
            "probe_lock_owner",
            lambda data_dir, domain="snapshot": next(antworten, "job:anderer"),
        )
        vorher = len(FakePopen.aufrufe)
        antwort = _starte_lauf(analyse_id, kandidat="b")

    assert antwort.status_code == 409
    assert "Vision-Lauf" in antwort.json()["detail"]
    assert len(FakePopen.aufrufe) == vorher
    tracks = verzeichnis / vision.TRACKS_DIRNAME
    assert (tracks / vision.TRACKS_FILENAME).read_bytes() == b"PAR1"
    assert (verzeichnis / vision.MANIFEST_FILENAME).read_text(encoding="utf-8") == altes_manifest
    assert not (verzeichnis / main._TRACKS_STASH_DIRNAME).exists()
    assert _zeile(isolated_data_dir, analyse_id).zustand == "tracking_fertig"


def test_store_fehler_nach_start_bricht_den_gestarteten_lauf_ab(
    isolated_data_dir, kein_ffprobe_bedarf, monkeypatch
):
    """Wirft der Nutzer-Store NACH dem erfolgreichen Start, kennt keine Zeile
    den Job: ohne Cancel-Marke rechnete er unbeobachtet weiter und wuerde nie
    eingesammelt."""
    analyse_id = _bestandene_analyse(isolated_data_dir)

    def _nicht_beschreibbar(*args, **kwargs):
        raise UserStoreError("Datei gesperrt")

    monkeypatch.setattr(main, "set_cv_analyse_zustand", _nicht_beschreibbar)
    antwort = _starte_lauf(analyse_id, kandidat="a")

    assert antwort.status_code == 409
    assert "abgebrochen" in antwort.json()["detail"]
    kommando = FakePopen.aufrufe[-1]
    job_id = kommando[kommando.index("--job-id") + 1]
    assert (core_jobs.job_dir(isolated_data_dir, job_id) / core_jobs.CANCEL_FILENAME).exists()
    assert _zeile(isolated_data_dir, analyse_id).zustand == "preflight_bestanden"


def test_abbruch_auf_gerade_beendeten_lauf_ist_409(
    isolated_data_dir, kein_ffprobe_bedarf, monkeypatch
):
    """Das Fenster nach dem Nachziehen: wird der Job terminal, bevor die Marke
    faellt, waere ein 200 ein angesagter Abbruch, den es nie gab."""
    analyse_id = _bestandene_analyse(isolated_data_dir)
    _starte_lauf(analyse_id, kandidat="a")
    job_id = _zeile(isolated_data_dir, analyse_id).tracking_job_id
    _schreibe_jobstatus(isolated_data_dir, job_id, "cv-tracking", state="succeeded")
    # Den Abgleich einfrieren: er sah den Job noch laufend.
    monkeypatch.setattr(
        main,
        "_ziehe_zustand_nach",
        lambda store, data_dir, config, analyse: (analyse, None, None),
    )
    antwort = client.post(f"/api/vision/analyses/{analyse_id}/tracking/cancel")
    assert antwort.status_code == 409
    assert "beendet" in antwort.json()["detail"]
    assert not (core_jobs.job_dir(isolated_data_dir, job_id) / core_jobs.CANCEL_FILENAME).exists()


# --- Story 8.4: Ergebnisansicht (Kennzahlen, Team, Positionen) --------------
#
# Die Ergebnis-Artefakte muessen echtes Parquet sein: die Platzhalter-Bytes
# aus _schreibe_ergebnis reichen fuer den echten duckdb-Parser nicht.

# Typisierte Spalten der zwei gelesenen Parquet-Artefakte (8.3-Schema).
_TRACK_KENNZAHLEN_DDL = (
    "track_id BIGINT, klasse VARCHAR, team VARCHAR, positionen BIGINT, "
    "distanz_m DOUBLE, geschwindigkeit_schnitt_m_s DOUBLE, "
    "geschwindigkeit_spitze_m_s DOUBLE, sprints BIGINT, "
    "verworfene_schritte BIGINT, abdeckung DOUBLE"
)
_POSITIONEN_DDL = (
    "frame BIGINT, zeit_s DOUBLE, track_id BIGINT, klasse VARCHAR, "
    "team VARCHAR, x_m DOUBLE, y_m DOUBLE, angriffsrichtung VARCHAR"
)
# Story 8.12: tracks/tracks.parquet, Boxen in Quellpixeln (TRACKS_SPALTEN).
_TRACKS_DDL = (
    "frame BIGINT, zeit_s DOUBLE, track_id BIGINT, klasse VARCHAR, "
    "team VARCHAR, bbox_x DOUBLE, bbox_y DOUBLE, bbox_w DOUBLE, "
    "bbox_h DOUBLE, konfidenz DOUBLE"
)

# track_id 2 traegt null-Geschwindigkeiten (zu wenige Positionen, AR-11).
# Team-Spalte traegt die realen Cluster-Ids "a"/"b" wie die Pipeline sie schreibt
# (tracking.py), nicht Anzeige-Labels. Track 1 Schnittgeschwindigkeit 6.3 bewusst
# ungleich der Sprint-Schwelle 5.5, damit Schwelle und Messwert im Test nicht kollidieren.
_TRACK_ZEILEN = [
    (1, "spieler", "a", 520, 1234.5, 6.3, 9.1, 12, 3, 0.42),
    (2, "spieler", "b", 480, 1100.0, None, None, 0, 1, 0.40),
    (3, "ball", None, 90, None, None, None, None, 0, 0.08),
]
# Story 8.7: dieselben Zeilen ueber der Belastbarkeitsschwelle (0,85). Nur so
# kommen die vier Kennzahlen als Zahl durch, darunter verweigert die API sie.
# Track 2 behaelt seine null-Geschwindigkeiten: "unbekannt" bleibt neben
# "verweigert" sichtbar (AR-11).
_TRACK_ZEILEN_BELASTBAR = [
    (1, "spieler", "a", 520, 1234.5, 6.3, 9.1, 12, 3, 0.92),
    # Genau auf der Schwelle: die I/O-Matrix sagt "auf oder ueber der Schwelle"
    # liefert Zahlen. Pinnt < gegen <= in _track_degradiert.
    (2, "spieler", "b", 480, 1100.0, None, None, 0, 1, 0.85),
    (3, "ball", None, 90, None, None, None, None, 0, 0.08),
]
# Abdeckung null ist unbekannt, nicht schlecht: keine Verweigerung (AR-11).
_TRACK_ZEILEN_OHNE_ABDECKUNG = [
    (1, "spieler", "a", 520, 1234.5, 6.3, 9.1, 12, 3, None),
]
# Possession-tragend (Story 8.5): der Ball liegt in Frame 0 nur 0,4 m vor
# Spieler-Track 1 (Team a, ballbesitz_max_abstand_m=3,0), Track 2 (Team b) ist
# weit weg. Team a haelt damit den einzigen Besitz-Frame. Eine Korrektur von
# Track 1 nach Team b kippt den Ballbesitz vollstaendig auf Team b — der
# deterministische Beleg der In-Memory-Re-Aggregation. Frame 1 traegt keinen
# Ball (ball-loser Zeitraum, AR-11).
_POSITIONEN_ZEILEN = [
    (0, 0.0, 1, "spieler", "a", 20.0, 34.0, "rechts"),
    (0, 0.0, 2, "spieler", "b", 85.0, 34.0, "links"),
    (0, 0.0, 3, "ball", None, 20.4, 34.0, None),
    (1, 0.04, 1, "spieler", "a", 20.3, 34.0, "rechts"),
]
# Story 8.12: Boxen zweier Spieler-Tracks plus Ball. Track 1 hat eine Luecke von
# 9 Frames (0 und 10), Track 2 eine von 39 (0 und 40). Bei 25 fps und einem
# Halte-Fenster von 1,0 s (25 Frames) wird die erste ueberbrueckt und die zweite
# nicht, beide Seiten der Regel an einem Fixture.
_TRACKS_ZEILEN = [
    (0, 0.0, 1, "spieler", "a", 100.0, 200.0, 40.0, 80.0, 0.91),
    (10, 0.4, 1, "spieler", "a", 140.0, 200.0, 40.0, 80.0, 0.88),
    (0, 0.0, 2, "spieler", "b", 900.0, 300.0, 44.0, 78.0, 0.75),
    (40, 1.6, 2, "spieler", "b", 950.0, 300.0, 44.0, 78.0, 0.72),
    (0, 0.0, 3, "ball", None, 500.0, 400.0, 12.0, 12.0, 0.55),
]
# Story 8.13: calibration/kalibrierung.json. Von den Streifen liest der
# Positionen-Endpoint nur ``quelle``, die Matrizen nie. Default sind die drei
# global zurueckgefallenen Streifen des einzigen echten Laufs (nachgesehen).
_KALIBRIERUNG_QUELLEN = ("global", "global", "global")


def _kalibrierung_json(quellen, out_of_sample=None):
    """``out_of_sample`` setzt ``reprojektionsfehler_out_of_sample_meter``.

    Ohne den Wert traegt das Artefakt nur das In-Sample-Residuum, und genau
    dieser Fall ist der heutige Produktivstand: die Kalibrierung ist dann nicht
    unabhaengig belegt und gilt als eingeschraenkt belastbar.
    """
    roh = {
        "segmente": [
            {
                "x_von": index * 100.0,
                "x_bis": (index + 1) * 100.0,
                "korrespondenzen": 10,
                "quelle": quelle,
            }
            for index, quelle in enumerate(quellen)
        ],
        "ueberlappung_px": 15.0,
    }
    if out_of_sample is not None:
        roh["reprojektionsfehler_out_of_sample_meter"] = out_of_sample
    return roh


_TEAM_JSON = {
    "frames_verarbeitet": 1000,
    "frames_mit_ball": 400,
    "frames_mit_ballbesitz": 350,
    "ball_abdeckung_anteil": 0.4,
    "schuesse_ohne_team": 1,
    "teams": [
        {
            "team": "a",
            "ballbesitz_anteil": 0.55,
            "ballbesitz_frames": 193,
            "paesse": 8,
            "schuesse": 2,
        },
        {
            "team": "b",
            "ballbesitz_anteil": 0.45,
            "ballbesitz_frames": 157,
            "paesse": 6,
            "schuesse": 1,
        },
    ],
    "hinweis": None,
}


def _parquet_schreiben(pfad, ddl, zeilen):
    con = duckdb.connect()
    try:
        con.execute(f"CREATE TABLE t ({ddl})")
        spalten = ddl.count(",") + 1
        con.executemany(
            f"INSERT INTO t VALUES ({', '.join(['?'] * spalten)})", zeilen
        )
        con.execute("COPY t TO ? (FORMAT PARQUET)", [str(pfad)])
    finally:
        con.close()


# Standard-Guete: Track-Abdeckung unter der Schwelle (0,85), Reprojektionsfehler
# unter der Grenze (2,0). Einzelne Tests setzen eigene Werte via guete=.
_GUETE_JSON = {"track_abdeckung_gesamt": 0.3, "reprojektionsfehler_meter": 1.0}
# Lauf-Zeitstempel, an den eine Korrektur bindet (manifest.lauf_utc, Story 8.5).
_LAUF_UTC = "2026-07-24T12:00:00+00:00"


def _ball_praezision_belegt(monkeypatch, wert=0.7):
    """main._vision_config mit belegter Ball-Praezision (Story 8.7).

    Die Repo-Config traegt ``ball_praezision: null``, ohne diesen Beleg
    verweigert die API Ballbesitz, Paesse und Schuesse. Tests, die diese Zahlen
    pruefen, brauchen den Beleg."""
    from dataclasses import replace

    original = main._vision_config

    def _belegt():
        config = original()
        return replace(
            config,
            heuristik_guete=replace(config.heuristik_guete, ball_praezision=wert),
        )

    monkeypatch.setattr(main, "_vision_config", _belegt)


def _schreibe_echte_ergebnisse(
    data_dir,
    analyse_id,
    *,
    ohne=(),
    kaputt=(),
    team_json=None,
    guete=None,
    lauf_utc=_LAUF_UTC,
    track_zeilen=None,
    positionen_zeilen=None,
    tracks_zeilen=None,
    kalibrierung_quellen=None,
    kalibrierung_out_of_sample=None,
    fps=25.0,
):
    """Echte Ergebnis-Artefakte eines Voll-Laufs: reale Parquet mit den
    8.3-Spalten plus valide JSON. ``ohne`` entfernt ein Artefakt (Datei weg,
    Store-Zeile bleibt), ``kaputt`` schreibt ungueltige Bytes. ``guete`` setzt
    die Werte in quality/guete.json, ``lauf_utc`` den Lauf-Zeitstempel in
    Manifest und tracks/lauf.json (Bindung der Korrektur, Story 8.5),
    ``track_zeilen`` die Zeilen von metrics/track_kennzahlen.parquet,
    ``positionen_zeilen`` die von calibration/positionen.parquet.

    ``tracks_zeilen`` macht aus dem Platzhalter tracks/tracks.parquet ein echtes
    Parquet mit Boxen (Story 8.12); ohne den Wert bleibt es der Platzhalter, den
    nur die Existenzpruefung liest. ``fps`` landet in tracks/lauf.json, ohne den
    Wert kann der Overlay-Leser keine Videozeit auf einen Frame abbilden.

    ``kalibrierung_quellen`` setzt je Streifen die ``quelle`` in
    calibration/kalibrierung.json (Story 8.13); daran haengt der
    Stauchungs-Hinweis der 2D-Ansicht."""
    verzeichnis = vision.analyse_dir(data_dir, analyse_id)
    for unterordner in (
        vision.TRACKS_DIRNAME,
        vision.CALIBRATION_DIRNAME,
        vision.METRICS_DIRNAME,
        vision.QUALITY_DIRNAME,
    ):
        (verzeichnis / unterordner).mkdir(parents=True, exist_ok=True)
    team = _TEAM_JSON if team_json is None else team_json
    guete_werte = _GUETE_JSON if guete is None else guete
    plan = {
        # tracks/guete liest der Endpoint nie, nur die Existenz zaehlt fuer
        # tracking_fertig — Platzhalter genuegt.
        "tracks": (vision.TRACKS_DIRNAME, vision.TRACKS_FILENAME, "platzhalter"),
        "positionen": (vision.CALIBRATION_DIRNAME, vision.POSITIONEN_FILENAME, "positionen"),
        "kalibrierung": (
            vision.CALIBRATION_DIRNAME,
            vision.KALIBRIERUNG_FILENAME,
            "kalibrierung_json",
        ),
        "track_kennzahlen": (
            vision.METRICS_DIRNAME,
            vision.TRACK_KENNZAHLEN_FILENAME,
            "track_kennzahlen",
        ),
        "team_kennzahlen": (vision.METRICS_DIRNAME, vision.TEAM_KENNZAHLEN_FILENAME, "team"),
        "guete": (vision.QUALITY_DIRNAME, vision.GUETE_FILENAME, "guete_json"),
    }
    for schluessel, (unterordner, datei, art) in plan.items():
        pfad = verzeichnis / unterordner / datei
        if schluessel in kaputt:
            pfad.write_bytes(b"kaputt: kein gueltiges Artefakt\n")
            continue
        if schluessel in ohne:
            if pfad.exists():
                pfad.unlink()
            continue
        if art == "positionen":
            _parquet_schreiben(
                pfad,
                _POSITIONEN_DDL,
                _POSITIONEN_ZEILEN if positionen_zeilen is None else positionen_zeilen,
            )
        elif art == "track_kennzahlen":
            _parquet_schreiben(
                pfad,
                _TRACK_KENNZAHLEN_DDL,
                _TRACK_ZEILEN if track_zeilen is None else track_zeilen,
            )
        elif art == "team":
            pfad.write_text(json.dumps(team), encoding="utf-8")
        elif art == "guete_json":
            pfad.write_text(json.dumps(guete_werte), encoding="utf-8")
        elif art == "kalibrierung_json":
            pfad.write_text(
                json.dumps(
                    _kalibrierung_json(
                        _KALIBRIERUNG_QUELLEN
                        if kalibrierung_quellen is None
                        else kalibrierung_quellen,
                        kalibrierung_out_of_sample,
                    )
                ),
                encoding="utf-8",
            )
        elif schluessel == "tracks" and tracks_zeilen is not None:
            _parquet_schreiben(pfad, _TRACKS_DDL, tracks_zeilen)
        else:
            pfad.write_bytes(b"PAR1")
    # tracks/lauf.json traegt frames_verarbeitet (Basis der Re-Aggregation), die
    # fps des Laufs (Story 8.12) und das lauf_utc; das Manifest bindet die
    # Korrektur an denselben Zeitstempel.
    (verzeichnis / vision.TRACKS_DIRNAME / vision.LAUF_FILENAME).write_text(
        json.dumps({"lauf_utc": lauf_utc, "frames_verarbeitet": 4, "fps": fps}),
        encoding="utf-8",
    )
    (verzeichnis / vision.MANIFEST_FILENAME).write_text(
        json.dumps(
            {"schema_version": 1, "analyse_id": analyse_id, "lauf_utc": lauf_utc}
        ),
        encoding="utf-8",
    )


def _echt_fertig(
    data_dir,
    *,
    team_json=None,
    guete=None,
    lauf_utc=_LAUF_UTC,
    track_zeilen=None,
    positionen_zeilen=None,
    tracks_zeilen=None,
    kalibrierung_quellen=None,
    kalibrierung_out_of_sample=None,
    fps=25.0,
) -> str:
    """Analyse ueber einen Voll-Lauf mit echten Artefakten nach tracking_fertig."""
    analyse_id = _bestandene_analyse(data_dir)
    assert _starte_lauf(analyse_id, kandidat="a").status_code == 200
    job_id = _zeile(data_dir, analyse_id).tracking_job_id
    _schreibe_jobstatus(data_dir, job_id, "cv-tracking", state="succeeded", message="fertig")
    _schreibe_echte_ergebnisse(
        data_dir,
        analyse_id,
        team_json=team_json,
        guete=guete,
        lauf_utc=lauf_utc,
        track_zeilen=track_zeilen,
        positionen_zeilen=positionen_zeilen,
        tracks_zeilen=tracks_zeilen,
        kalibrierung_quellen=kalibrierung_quellen,
        kalibrierung_out_of_sample=kalibrierung_out_of_sample,
        fps=fps,
    )
    zustand = client.get(f"/api/vision/analyses/{analyse_id}").json()["data"]["zustand"]
    assert zustand == "tracking_fertig"
    return analyse_id


def test_ergebnis_fertige_analyse_liefert_drei_data_slots(
    isolated_data_dir, kein_ffprobe_bedarf, monkeypatch
):
    """Belastbare Zeilen und belegte Ball-Guete: dann traegt jeder Slot Zahlen.
    Unterhalb der Schwelle bzw. ohne Beleg verweigert die API sie (Story 8.7)."""
    _ball_praezision_belegt(monkeypatch)
    analyse_id = _echt_fertig(isolated_data_dir, track_zeilen=_TRACK_ZEILEN_BELASTBAR)
    antwort = client.get(f"/api/vision/analyses/{analyse_id}/ergebnis")
    assert antwort.status_code == 200
    daten = antwort.json()["data"]
    assert daten["zustand"] == "tracking_fertig"
    for panel in ("kennzahlen", "team", "positionen"):
        assert daten[panel]["data"] is not None, panel
        assert daten[panel]["absence"] is None, panel

    tracks = daten["kennzahlen"]["data"]["tracks"]
    assert len(tracks) == 3
    erster = next(t for t in tracks if t["track_id"] == 1)
    assert erster["distanz_m"] == 1234.5
    assert erster["geschwindigkeit_spitze_m_s"] == 9.1
    assert erster["sprints"] == 12

    team = daten["team"]["data"]
    assert team["ball_abdeckung_anteil"] == 0.4
    assert team["teams"][0]["team"] == "a"
    assert team["teams"][0]["paesse"] == 8

    assert len(daten["positionen"]["data"]["positionen"]) == 4


@pytest.mark.parametrize(
    "modus,schluessel,panel",
    [
        ("ohne", "track_kennzahlen", "kennzahlen"),
        ("kaputt", "track_kennzahlen", "kennzahlen"),
        ("ohne", "team_kennzahlen", "team"),
        ("kaputt", "team_kennzahlen", "team"),
        ("ohne", "positionen", "positionen"),
        ("kaputt", "positionen", "positionen"),
    ],
)
def test_ergebnis_einzelnes_artefakt_ist_absence_ohne_500(
    isolated_data_dir, kein_ffprobe_bedarf, modus, schluessel, panel
):
    """Fehlende/kaputte Einzeldatei bei fertigem Lauf: nur das betroffene Panel
    ist source_failed, die uebrigen bleiben data, nie ein 500er (AR-7)."""
    analyse_id = _echt_fertig(isolated_data_dir)
    # Datei nachtraeglich entfernen/zerstoeren: die Zeile bleibt tracking_fertig.
    _schreibe_echte_ergebnisse(isolated_data_dir, analyse_id, **{modus: (schluessel,)})
    antwort = client.get(f"/api/vision/analyses/{analyse_id}/ergebnis")
    assert antwort.status_code == 200
    daten = antwort.json()["data"]
    assert daten["zustand"] == "tracking_fertig"
    betroffen = daten[panel]
    assert betroffen["data"] is None
    assert betroffen["absence"]["code"] == "source_failed"
    assert betroffen["absence"]["erklaerung"].strip()
    for uebrig in {"kennzahlen", "team", "positionen"} - {panel}:
        assert daten[uebrig]["data"] is not None, uebrig
        assert daten[uebrig]["absence"] is None, uebrig


def test_ergebnis_nicht_fertiger_lauf_ist_not_covered(
    isolated_data_dir, kein_ffprobe_bedarf
):
    analyse_id = _bestandene_analyse(isolated_data_dir)  # zustand preflight_bestanden
    antwort = client.get(f"/api/vision/analyses/{analyse_id}/ergebnis")
    assert antwort.status_code == 200
    daten = antwort.json()["data"]
    assert daten["zustand"] == "preflight_bestanden"
    for panel in ("kennzahlen", "team", "positionen"):
        assert daten[panel]["data"] is None, panel
        assert daten[panel]["absence"]["code"] == "not_covered", panel
        assert daten[panel]["absence"]["erklaerung"].strip()


def test_ergebnis_unbekannte_analyse_ist_404_problem_json(isolated_data_dir):
    antwort = client.get("/api/vision/analyses/20260719T221530Z_ffffff/ergebnis")
    assert antwort.status_code == 404
    assert antwort.headers["content-type"].startswith("application/problem+json")
    assert antwort.json()["detail"]


def test_ergebnis_reicht_null_werte_durch_statt_null_zu_nullen(
    isolated_data_dir, kein_ffprobe_bedarf, monkeypatch
):
    """AR-11: null bleibt null, nie 0. Team ohne erkannten Ball plus Track ohne
    ableitbare Geschwindigkeit.

    Beides laeuft gegen belegte Ball-Guete und belastbare Abdeckung, damit hier
    "unbekannt" geprueft wird und nicht "verweigert" (Story 8.7). Der
    Unterschied bleibt sichtbar: beide Slots tragen keine Absenz."""
    _ball_praezision_belegt(monkeypatch)
    team_json = {
        "frames_verarbeitet": 1000,
        "frames_mit_ball": 0,
        "frames_mit_ballbesitz": 0,
        "ball_abdeckung_anteil": 0.0,
        "schuesse_ohne_team": 0,
        "teams": [
            {
                "team": "a",
                "ballbesitz_anteil": None,
                "ballbesitz_frames": 0,
                "paesse": None,
                "schuesse": None,
            }
        ],
        "hinweis": "In keinem verarbeiteten Frame wurde ein Ball erkannt.",
    }
    analyse_id = _echt_fertig(
        isolated_data_dir, team_json=team_json, track_zeilen=_TRACK_ZEILEN_BELASTBAR
    )
    daten = client.get(f"/api/vision/analyses/{analyse_id}/ergebnis").json()["data"]

    team = daten["team"]["data"]
    assert team["hinweis"]
    assert team["ball_absenz"] is None
    assert team["teams"][0]["ballbesitz_anteil"] is None
    assert team["teams"][0]["paesse"] is None

    tracks = {t["track_id"]: t for t in daten["kennzahlen"]["data"]["tracks"]}
    assert tracks[2]["kennzahlen_absenz"] is None
    assert tracks[2]["distanz_m"] == 1100.0
    assert tracks[2]["geschwindigkeit_schnitt_m_s"] is None
    assert tracks[2]["geschwindigkeit_spitze_m_s"] is None


def test_ergebnis_meta_traegt_die_sprint_schwelle(isolated_data_dir, kein_ffprobe_bedarf):
    analyse_id = _echt_fertig(isolated_data_dir)
    meta = client.get(f"/api/vision/analyses/{analyse_id}/ergebnis").json()["meta"]
    # 5.5 ist der eingefrorene Config-Default (vision.aggregation), hier nur als
    # Schwelle geprueft — kein Track-Messwert traegt denselben Wert (siehe _TRACK_ZEILEN).
    assert meta["parameters"]["aggregation"]["sprint_min_geschwindigkeit_m_s"] == 5.5


# --- Story 8.5: Qualitaets-Kennzeichnung und manuelle Team-Korrektur ---------


def test_guete_slot_data_mit_degradations_flags(isolated_data_dir, kein_ffprobe_bedarf):
    """Track-Abdeckung unter track_abdeckung_min (0,85) und Reprojektionsfehler
    ueber reprojektionsfehler_max_meter (2,0): beide Flags degradiert."""
    analyse_id = _echt_fertig(
        isolated_data_dir,
        guete={"track_abdeckung_gesamt": 0.3, "reprojektionsfehler_meter": 3.5},
    )
    daten = client.get(f"/api/vision/analyses/{analyse_id}/ergebnis").json()["data"]
    guete = daten["guete"]["data"]
    assert guete["track_abdeckung_gesamt"] == 0.3
    assert guete["reprojektionsfehler_meter"] == 3.5
    assert guete["track_abdeckung_degradiert"] is True
    assert guete["kalibrierung_degradiert"] is True


def test_guete_in_sample_gibt_kalibrierung_nicht_frei(
    isolated_data_dir, kein_ffprobe_bedarf
):
    """Ein kleiner Reprojektionsfehler allein gibt die Kalibrierung NICHT frei.

    Der Wert ist ueber genau die Korrespondenzen gerechnet, die den Fit erzeugt
    haben. Fuer denselben Fit-Typ sind out-of-sample 13,47 m gegen 11.880
    unabhaengige Punkte gemessen, waehrend das In-Sample-Residuum bei 0,82 m
    liegt (implementation-artifacts/befunde-kalibrierung-out-of-sample-
    2026-07-28.md Abschnitt 3 und 5). Die Track-Abdeckung ist davon unberuehrt,
    sie ist eine eigene Messung.
    """
    analyse_id = _echt_fertig(
        isolated_data_dir,
        guete={"track_abdeckung_gesamt": 0.95, "reprojektionsfehler_meter": 1.0},
    )
    guete = client.get(f"/api/vision/analyses/{analyse_id}/ergebnis").json()["data"]["guete"]["data"]
    assert guete["track_abdeckung_degradiert"] is False
    assert guete["kalibrierung_degradiert"] is True


def test_guete_unabhaengig_belegt_unter_schwelle_nicht_degradiert(
    isolated_data_dir, kein_ffprobe_bedarf
):
    """Erst ein Fehler gegen NICHT selbst gefittete Punkte gibt sie frei."""
    analyse_id = _echt_fertig(
        isolated_data_dir,
        guete={"track_abdeckung_gesamt": 0.95, "reprojektionsfehler_meter": 1.0},
        kalibrierung_out_of_sample=1.2,
    )
    guete = client.get(f"/api/vision/analyses/{analyse_id}/ergebnis").json()["data"]["guete"]["data"]
    assert guete["kalibrierung_degradiert"] is False


def test_guete_unabhaengig_belegt_ueber_schwelle_degradiert(
    isolated_data_dir, kein_ffprobe_bedarf
):
    """Auch ein unabhaengiger Beleg darf die Schwelle nicht reissen."""
    analyse_id = _echt_fertig(
        isolated_data_dir,
        guete={"track_abdeckung_gesamt": 0.95, "reprojektionsfehler_meter": 3.5},
        kalibrierung_out_of_sample=1.2,
    )
    guete = client.get(f"/api/vision/analyses/{analyse_id}/ergebnis").json()["data"]["guete"]["data"]
    assert guete["kalibrierung_degradiert"] is True


def test_guete_null_werte_sind_nie_degradiert(isolated_data_dir, kein_ffprobe_bedarf):
    """null heisst unbekannt, nie schlecht (AR-11): keine Degradation.

    Fuer die Kalibrierung gilt das ebenso, der null-Wert loest die Degradation
    also nicht aus. Sie steht hier trotzdem, und zwar aus dem anderen Grund:
    ohne unabhaengigen Beleg ist ueber die Genauigkeit der Projektion nichts
    belegt. Der Nachweis, dass es nicht am null-Wert liegt, ist der Test
    darunter, der bei identischem null-Wert plus Beleg nicht degradiert.
    """
    analyse_id = _echt_fertig(
        isolated_data_dir,
        guete={"track_abdeckung_gesamt": None, "reprojektionsfehler_meter": None},
    )
    guete = client.get(f"/api/vision/analyses/{analyse_id}/ergebnis").json()["data"]["guete"]["data"]
    assert guete["track_abdeckung_gesamt"] is None
    assert guete["track_abdeckung_degradiert"] is False
    assert guete["kalibrierung_degradiert"] is True


def test_guete_null_reprojektion_mit_beleg_nicht_degradiert(
    isolated_data_dir, kein_ffprobe_bedarf
):
    """Gegenprobe zu AR-11: derselbe null-Wert, aber mit unabhaengigem Beleg."""
    analyse_id = _echt_fertig(
        isolated_data_dir,
        guete={"track_abdeckung_gesamt": None, "reprojektionsfehler_meter": None},
        kalibrierung_out_of_sample=1.2,
    )
    guete = client.get(f"/api/vision/analyses/{analyse_id}/ergebnis").json()["data"]["guete"]["data"]
    assert guete["reprojektionsfehler_meter"] is None
    assert guete["kalibrierung_degradiert"] is False


def test_guete_nichtfinite_werte_sind_null_ohne_500(isolated_data_dir, kein_ffprobe_bedarf):
    """NaN/Infinity in guete.json (json.loads akzeptiert die Tokens) wird zu null,
    daraus folgt keine Degradation, und nie ein ungueltiges JSON-Token in der
    Response (kein 500).

    ``kalibrierung_degradiert`` steht hier trotzdem, und zwar aus dem von den
    Messwerten unabhaengigen Grund: dieser Lauf traegt keinen unabhaengigen
    Beleg. Dass das Infinity daran nichts aendert, zeigt der Beleg-Fall
    darunter."""
    analyse_id = _echt_fertig(
        isolated_data_dir,
        guete={
            "track_abdeckung_gesamt": float("nan"),
            "reprojektionsfehler_meter": float("inf"),
        },
    )
    antwort = client.get(f"/api/vision/analyses/{analyse_id}/ergebnis")
    assert antwort.status_code == 200
    guete = antwort.json()["data"]["guete"]["data"]
    assert guete["track_abdeckung_gesamt"] is None
    assert guete["reprojektionsfehler_meter"] is None
    assert guete["track_abdeckung_degradiert"] is False
    assert guete["kalibrierung_degradiert"] is True


def test_guete_nichtfinite_mit_beleg_nicht_degradiert(
    isolated_data_dir, kein_ffprobe_bedarf
):
    """Infinity wird zu null und reisst deshalb auch mit Beleg keine Schwelle."""
    analyse_id = _echt_fertig(
        isolated_data_dir,
        guete={
            "track_abdeckung_gesamt": float("nan"),
            "reprojektionsfehler_meter": float("inf"),
        },
        kalibrierung_out_of_sample=1.2,
    )
    guete = client.get(f"/api/vision/analyses/{analyse_id}/ergebnis").json()["data"]["guete"]["data"]
    assert guete["reprojektionsfehler_meter"] is None
    assert guete["kalibrierung_degradiert"] is False


def test_guete_fehlt_ist_source_failed_ohne_500(isolated_data_dir, kein_ffprobe_bedarf):
    analyse_id = _echt_fertig(isolated_data_dir)
    verzeichnis = vision.analyse_dir(isolated_data_dir, analyse_id)
    (verzeichnis / vision.QUALITY_DIRNAME / vision.GUETE_FILENAME).unlink()
    antwort = client.get(f"/api/vision/analyses/{analyse_id}/ergebnis")
    assert antwort.status_code == 200
    daten = antwort.json()["data"]
    assert daten["guete"]["data"] is None
    assert daten["guete"]["absence"]["code"] == "source_failed"
    # Uebrige Slots bleiben data (kein 500, keine Kettenreaktion).
    assert daten["kennzahlen"]["data"] is not None
    assert daten["positionen"]["data"] is not None


def test_track_abdeckung_degradiert_je_zeile(isolated_data_dir, kein_ffprobe_bedarf):
    """Track 1 (abdeckung 0,42) und Track 2 (0,40) liegen unter 0,85 -> degradiert."""
    analyse_id = _echt_fertig(isolated_data_dir)
    tracks = {
        t["track_id"]: t
        for t in client.get(f"/api/vision/analyses/{analyse_id}/ergebnis").json()["data"][
            "kennzahlen"
        ]["data"]["tracks"]
    }
    assert tracks[1]["abdeckung_degradiert"] is True
    assert tracks[2]["abdeckung_degradiert"] is True


def test_meta_parameters_qualitaet_gefuellt(isolated_data_dir, kein_ffprobe_bedarf):
    analyse_id = _echt_fertig(isolated_data_dir)
    q = client.get(f"/api/vision/analyses/{analyse_id}/ergebnis").json()["meta"]["parameters"][
        "qualitaet"
    ]
    assert q["track_abdeckung_min"] == 0.85
    assert q["reprojektionsfehler_max_meter"] == 2.0
    # Story 8.7: Bezugsgroesse der Fragmentzahl, 2 mal 11 Feldspieler.
    assert q["erwartete_personen"] == 22


def test_korrektur_kippt_ballbesitz_und_korrigiert_label(
    isolated_data_dir, kein_ffprobe_bedarf, monkeypatch
):
    """Laeuft gegen belegte Ball-Guete und belastbare Abdeckung: sonst prueft er
    eine Verweigerung statt eines Ballbesitz-Wechsels (Story 8.7)."""
    _ball_praezision_belegt(monkeypatch)
    analyse_id = _echt_fertig(isolated_data_dir, track_zeilen=_TRACK_ZEILEN_BELASTBAR)
    vor = client.get(f"/api/vision/analyses/{analyse_id}/ergebnis").json()["data"]
    assert vor["manuelle_korrektur"] is False
    track1_vor = next(t for t in vor["kennzahlen"]["data"]["tracks"] if t["track_id"] == 1)
    assert track1_vor["team"] == "a"

    antwort = client.post(
        f"/api/vision/analyses/{analyse_id}/korrektur", json={"track_id": 1, "team": "b"}
    )
    assert antwort.status_code == 200
    nach = antwort.json()["data"]
    assert nach["manuelle_korrektur"] is True
    assert nach["veraltete_korrekturen"] == 0

    # Ballbesitz kippt: der ballfuehrende Track gehoert jetzt zu Team b.
    teams = {z["team"]: z for z in nach["team"]["data"]["teams"]}
    assert teams["b"]["ballbesitz_anteil"] == 1.0

    # Team-Label des Tracks korrigiert, Spielermetriken unveraendert.
    track1_nach = next(t for t in nach["kennzahlen"]["data"]["tracks"] if t["track_id"] == 1)
    assert track1_nach["team"] == "b"
    assert track1_nach["manuell_korrigiert"] is True
    assert track1_vor["manuell_korrigiert"] is False
    assert track1_nach["distanz_m"] == track1_vor["distanz_m"] == 1234.5
    assert track1_nach["geschwindigkeit_spitze_m_s"] == 9.1

    # Positionen-Slot: Team-Spalte des Tracks ueberlagert.
    pos1 = [p for p in nach["positionen"]["data"]["positionen"] if p["track_id"] == 1]
    assert pos1 and all(p["team"] == "b" for p in pos1)


def test_korrektur_zuruecksetzen_revertiert(
    isolated_data_dir, kein_ffprobe_bedarf, monkeypatch
):
    _ball_praezision_belegt(monkeypatch)
    analyse_id = _echt_fertig(isolated_data_dir)
    client.post(
        f"/api/vision/analyses/{analyse_id}/korrektur", json={"track_id": 1, "team": "b"}
    )
    antwort = client.post(
        f"/api/vision/analyses/{analyse_id}/korrektur", json={"track_id": 1, "team": None}
    )
    assert antwort.status_code == 200
    daten = antwort.json()["data"]
    assert daten["manuelle_korrektur"] is False
    track1 = next(t for t in daten["kennzahlen"]["data"]["tracks"] if t["track_id"] == 1)
    assert track1["team"] == "a"
    # Roh-Team-Kennzahlen (aus team_kennzahlen.json), nicht neu gerechnet.
    teams = {z["team"]: z for z in daten["team"]["data"]["teams"]}
    assert teams["a"]["ballbesitz_anteil"] == 0.55


def test_korrektur_auf_nicht_fertigem_lauf_ist_409(isolated_data_dir, kein_ffprobe_bedarf):
    analyse_id = _bestandene_analyse(isolated_data_dir)  # preflight_bestanden
    antwort = client.post(
        f"/api/vision/analyses/{analyse_id}/korrektur", json={"track_id": 1, "team": "b"}
    )
    assert antwort.status_code == 409
    assert antwort.headers["content-type"].startswith("application/problem+json")


def test_korrektur_unbekannter_track_ist_422(isolated_data_dir, kein_ffprobe_bedarf):
    analyse_id = _echt_fertig(isolated_data_dir)
    antwort = client.post(
        f"/api/vision/analyses/{analyse_id}/korrektur", json={"track_id": 999, "team": "b"}
    )
    assert antwort.status_code == 422
    assert antwort.headers["content-type"].startswith("application/problem+json")


def test_veralteter_lauf_wendet_korrektur_nicht_an(isolated_data_dir, kein_ffprobe_bedarf):
    analyse_id = _echt_fertig(isolated_data_dir)
    client.post(
        f"/api/vision/analyses/{analyse_id}/korrektur", json={"track_id": 1, "team": "b"}
    )
    # Neu-Lauf simulieren: das Manifest traegt ein neues lauf_utc, die alte
    # Korrektur ist nicht mehr anwendbar (AR-11).
    verzeichnis = vision.analyse_dir(isolated_data_dir, analyse_id)
    manifest_pfad = verzeichnis / vision.MANIFEST_FILENAME
    manifest = json.loads(manifest_pfad.read_text(encoding="utf-8"))
    manifest["lauf_utc"] = "2099-01-01T00:00:00+00:00"
    manifest_pfad.write_text(json.dumps(manifest), encoding="utf-8")

    daten = client.get(f"/api/vision/analyses/{analyse_id}/ergebnis").json()["data"]
    assert daten["manuelle_korrektur"] is False
    assert daten["veraltete_korrekturen"] >= 1
    track1 = next(t for t in daten["kennzahlen"]["data"]["tracks"] if t["track_id"] == 1)
    assert track1["team"] == "a"  # Roh-Zuordnung, nicht angewandt


def test_korrektur_ueberlebt_neue_store_verbindung(isolated_data_dir, kein_ffprobe_bedarf):
    from squadvector_core.userstore import lies_cv_korrekturen

    analyse_id = _echt_fertig(isolated_data_dir)
    client.post(
        f"/api/vision/analyses/{analyse_id}/korrektur", json={"track_id": 1, "team": "b"}
    )
    con = connect_for_api(isolated_data_dir)
    try:
        rows = lies_cv_korrekturen(con, analyse_id)
    finally:
        con.close()
    assert len(rows) == 1
    assert rows[0].neues_team == "b"
    # Der Endpoint wendet sie ueber die frische Verbindung weiterhin an.
    daten = client.get(f"/api/vision/analyses/{analyse_id}/ergebnis").json()["data"]
    assert daten["manuelle_korrektur"] is True


def test_korrektur_laesst_roh_artefakte_unveraendert(isolated_data_dir, kein_ffprobe_bedarf):
    """AR-7/NFR-4: die Korrektur lebt nur in app.db, kein Roh-Artefakt aendert
    sich (SHA-256 vor und nach vergleichen)."""
    import hashlib

    analyse_id = _echt_fertig(isolated_data_dir)
    verzeichnis = vision.analyse_dir(isolated_data_dir, analyse_id)
    dateien = [
        verzeichnis / vision.CALIBRATION_DIRNAME / vision.POSITIONEN_FILENAME,
        verzeichnis / vision.METRICS_DIRNAME / vision.TRACK_KENNZAHLEN_FILENAME,
        verzeichnis / vision.METRICS_DIRNAME / vision.TEAM_KENNZAHLEN_FILENAME,
        verzeichnis / vision.QUALITY_DIRNAME / vision.GUETE_FILENAME,
    ]
    vorher = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in dateien}
    client.post(
        f"/api/vision/analyses/{analyse_id}/korrektur", json={"track_id": 1, "team": "b"}
    )
    client.get(f"/api/vision/analyses/{analyse_id}/ergebnis")
    nachher = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in dateien}
    assert vorher == nachher


def test_korrektur_und_response_ohne_personenbezug(isolated_data_dir, kein_ffprobe_bedarf):
    """AR-5: weder Store-Zeile noch Response tragen player_id, Trikotnummer oder Name."""
    from squadvector_core.userstore import lies_cv_korrekturen

    analyse_id = _echt_fertig(isolated_data_dir)
    antwort = client.post(
        f"/api/vision/analyses/{analyse_id}/korrektur", json={"track_id": 1, "team": "b"}
    )
    text = antwort.text.lower()
    for verboten in ("player_id", "trikot", "spielername", "nachname"):
        assert verboten not in text
    con = connect_for_api(isolated_data_dir)
    try:
        rows = lies_cv_korrekturen(con, analyse_id)
        spalten = {
            r[1]
            for r in con.execute("PRAGMA table_info(cv_korrektur)").fetchall()
        }
    finally:
        con.close()
    assert spalten == {
        "analyse_id",
        "lauf_utc",
        "track_id",
        "neues_team",
        "angelegt_utc",
        "geaendert_utc",
    }
    assert rows[0].neues_team in ("a", "b")


def test_korrektur_ball_track_ist_422(isolated_data_dir, kein_ffprobe_bedarf):
    """Der Ball-Track (klasse=ball, track_id 3) hat kein Team und ist nicht
    korrigierbar; eine Korrektur darauf wuerde nur eine Schein-Kennzeichnung
    erzeugen (Story 8.5)."""
    analyse_id = _echt_fertig(isolated_data_dir)
    antwort = client.post(
        f"/api/vision/analyses/{analyse_id}/korrektur", json={"track_id": 3, "team": "b"}
    )
    assert antwort.status_code == 422
    assert antwort.headers["content-type"].startswith("application/problem+json")


def test_korrektur_leeres_manifest_ist_409(isolated_data_dir, kein_ffprobe_bedarf):
    """Ein leeres Manifest ({}) traegt kein lauf_utc: die Korrektur laesst sich
    nicht an den Lauf binden -> 409, nie ein 500er."""
    analyse_id = _echt_fertig(isolated_data_dir)
    verzeichnis = vision.analyse_dir(isolated_data_dir, analyse_id)
    (verzeichnis / vision.MANIFEST_FILENAME).write_text("{}", encoding="utf-8")
    antwort = client.post(
        f"/api/vision/analyses/{analyse_id}/korrektur", json={"track_id": 1, "team": "b"}
    )
    assert antwort.status_code == 409
    assert antwort.headers["content-type"].startswith("application/problem+json")


def test_korrektur_recompute_deckt_sich_mit_kern_aggregation(
    isolated_data_dir, kein_ffprobe_bedarf, monkeypatch
):
    """Determinismus (AR-7): die On-Demand-Re-Aggregation im Endpoint liefert
    dieselben Team-Kennzahlen wie ein direkter Aufruf der puren Kern-Aggregation
    auf denselben Positionen. Track 1 wird auf sein eigenes Team 'a' korrigiert
    (Label-No-op), sodass der Vergleich die Plumbing-Kette prueft (Parquet-Lesen,
    Override, team_kennzahlen) statt eine Vertauschung zu maskieren. Verglichen
    werden die frames-unabhaengigen Team-Felder (Ballbesitz, Paesse, Schuesse)."""
    import numpy as np
    import polars as pl

    _ball_praezision_belegt(monkeypatch)
    from squadvector_api.main import _vision_config
    from squadvector_core import vision_aggregation

    analyse_id = _echt_fertig(isolated_data_dir)
    antwort = client.post(
        f"/api/vision/analyses/{analyse_id}/korrektur", json={"track_id": 1, "team": "a"}
    )
    assert antwort.status_code == 200
    endpoint_teams = {
        z["team"]: z for z in antwort.json()["data"]["team"]["data"]["teams"]
    }

    verzeichnis = vision.analyse_dir(isolated_data_dir, analyse_id)
    df = pl.read_parquet(
        verzeichnis / vision.CALIBRATION_DIRNAME / vision.POSITIONEN_FILENAME
    )
    # frames_verarbeitet beeinflusst nur ball_abdeckung, nicht die verglichenen
    # Felder; 1000 spiegelt team_kennzahlen.json (die Endpoint-Quelle).
    ref = vision_aggregation.team_kennzahlen(df, _vision_config(), 1000, np, pl)
    ref_teams = {z["team"]: z for z in ref["teams"]}

    assert set(endpoint_teams) == set(ref_teams)
    for team, z in ref_teams.items():
        assert endpoint_teams[team]["ballbesitz_anteil"] == z["ballbesitz_anteil"]
        assert endpoint_teams[team]["paesse"] == z["paesse"]
        assert endpoint_teams[team]["schuesse"] == z["schuesse"]


# --- Story 8.7: Verweigerung statt Scheinpraezision --------------------------


_KENNZAHL_FELDER = (
    "distanz_m",
    "geschwindigkeit_schnitt_m_s",
    "geschwindigkeit_spitze_m_s",
    "sprints",
)


def _tracks(analyse_id) -> dict:
    daten = client.get(f"/api/vision/analyses/{analyse_id}/ergebnis").json()["data"]
    return {t["track_id"]: t for t in daten["kennzahlen"]["data"]["tracks"]}


def test_track_unter_der_schwelle_verweigert_die_vier_kennzahlen(
    isolated_data_dir, kein_ffprobe_bedarf
):
    """Abdeckung 0,42 unter track_abdeckung_min: keine der vier Kennzahlen kommt
    als Zahl durch, jede Zeile traegt ihre Absenz mit deutschem Erklaertext."""
    analyse_id = _echt_fertig(isolated_data_dir)
    track = _tracks(analyse_id)[1]
    for feld in _KENNZAHL_FELDER:
        assert track[feld] is None, feld
    absenz = track["kennzahlen_absenz"]
    assert absenz["code"] == "below_threshold"
    # Deutscher Klartext mit gemessener Abdeckung und Schwelle, nie ein Code.
    assert "42" in absenz["erklaerung"] and "85" in absenz["erklaerung"]
    assert "Distanz" in absenz["erklaerung"]
    # Der Beleg der Verweigerung bleibt stehen.
    assert track["abdeckung"] == 0.42
    assert track["abdeckung_degradiert"] is True


def test_track_ueber_der_schwelle_liefert_die_zahlen_ohne_absenz(
    isolated_data_dir, kein_ffprobe_bedarf
):
    analyse_id = _echt_fertig(isolated_data_dir, track_zeilen=_TRACK_ZEILEN_BELASTBAR)
    tracks = _tracks(analyse_id)
    track = tracks[1]
    assert track["kennzahlen_absenz"] is None
    assert track["distanz_m"] == 1234.5
    assert track["geschwindigkeit_schnitt_m_s"] == 6.3
    assert track["geschwindigkeit_spitze_m_s"] == 9.1
    assert track["sprints"] == 12
    # Genau auf der Schwelle verweigert nicht (< statt <=).
    auf_der_schwelle = tracks[2]
    assert auf_der_schwelle["abdeckung"] == 0.85
    assert auf_der_schwelle["kennzahlen_absenz"] is None
    assert auf_der_schwelle["distanz_m"] == 1100.0


def test_track_ohne_gemessene_abdeckung_verweigert_nicht(
    isolated_data_dir, kein_ffprobe_bedarf
):
    """abdeckung null heisst unbekannt, nicht schlecht (AR-11, Regel aus 8.5)."""
    analyse_id = _echt_fertig(
        isolated_data_dir, track_zeilen=_TRACK_ZEILEN_OHNE_ABDECKUNG
    )
    track = _tracks(analyse_id)[1]
    assert track["abdeckung"] is None
    assert track["kennzahlen_absenz"] is None
    assert track["distanz_m"] == 1234.5
    assert track["sprints"] == 12


def test_unbelegte_ball_praezision_verweigert_team_zahlen(
    isolated_data_dir, kein_ffprobe_bedarf
):
    """Ohne belegte Ball-Genauigkeit: Ballbesitz, Paesse und Schuesse je Team
    null plus schuesse_ohne_team, nichts mit 0 aufgefuellt, ball_absenz gesetzt."""
    analyse_id = _echt_fertig(isolated_data_dir)
    team = client.get(f"/api/vision/analyses/{analyse_id}/ergebnis").json()["data"][
        "team"
    ]["data"]
    assert team["ball_absenz"]["code"] == "below_threshold"
    assert team["ball_absenz"]["erklaerung"].strip()
    assert team["schuesse_ohne_team"] is None
    for zeile in team["teams"]:
        for feld in ("ballbesitz_anteil", "ballbesitz_frames", "paesse", "schuesse"):
            assert zeile[feld] is None, (zeile["team"], feld)
    # Der Beleg bleibt: die Messung ueber die Messung ist nicht verweigert.
    assert team["frames_verarbeitet"] == 1000
    assert team["frames_mit_ball"] == 400
    assert team["ball_abdeckung_anteil"] == 0.4


def test_belegte_ball_praezision_liefert_team_zahlen(
    isolated_data_dir, kein_ffprobe_bedarf, monkeypatch
):
    _ball_praezision_belegt(monkeypatch)
    analyse_id = _echt_fertig(isolated_data_dir)
    daten = client.get(f"/api/vision/analyses/{analyse_id}/ergebnis").json()["data"]
    team = daten["team"]["data"]
    assert team["ball_absenz"] is None
    assert team["schuesse_ohne_team"] == 1
    assert team["teams"][0]["ballbesitz_anteil"] == 0.55
    assert team["teams"][0]["paesse"] == 8
    # Ball-Positionen bleiben im Slot, das Replay darf den Ball zeigen.
    positionen = daten["positionen"]["data"]
    assert positionen["ball_absenz"] is None
    assert any(p["klasse"] == "ball" for p in positionen["positionen"])


def test_unbelegte_ball_praezision_entfernt_die_ball_positionen(
    isolated_data_dir, kein_ffprobe_bedarf
):
    """UX-DR13: fehlt die Zeile, kann das Replay strukturell keinen Ball-Marker
    bauen. Die Spieler-Zeilen bleiben unangetastet."""
    analyse_id = _echt_fertig(isolated_data_dir)
    positionen = client.get(f"/api/vision/analyses/{analyse_id}/ergebnis").json()[
        "data"
    ]["positionen"]["data"]
    assert positionen["ball_absenz"]["code"] == "below_threshold"
    assert not any(p["klasse"] == "ball" for p in positionen["positionen"])
    assert len(positionen["positionen"]) == 3


def test_verweigerung_ueberlebt_die_team_korrektur(
    isolated_data_dir, kein_ffprobe_bedarf
):
    """Beide Wege in den Team-Slot laufen durch _team_slot_aus_roh: nach einer
    Korrektur gilt dieselbe Verweigerung, und der Positionen-Slot behaelt sein
    ball_absenz samt fehlender Ball-Zeile."""
    analyse_id = _echt_fertig(isolated_data_dir)
    antwort = client.post(
        f"/api/vision/analyses/{analyse_id}/korrektur", json={"track_id": 1, "team": "b"}
    )
    assert antwort.status_code == 200
    daten = antwort.json()["data"]
    assert daten["manuelle_korrektur"] is True

    team = daten["team"]["data"]
    assert team["ball_absenz"]["code"] == "below_threshold"
    for zeile in team["teams"]:
        assert zeile["ballbesitz_anteil"] is None
        assert zeile["paesse"] is None

    positionen = daten["positionen"]["data"]
    assert positionen["ball_absenz"]["code"] == "below_threshold"
    assert not any(p["klasse"] == "ball" for p in positionen["positionen"])

    # Die Track-Verweigerung bleibt neben dem korrigierten Label bestehen.
    track1 = next(t for t in daten["kennzahlen"]["data"]["tracks"] if t["track_id"] == 1)
    assert track1["team"] == "b"
    assert track1["kennzahlen_absenz"]["code"] == "below_threshold"
    assert track1["distanz_m"] is None


def test_verweigerungstext_rundet_die_abdeckung_ab(
    isolated_data_dir, kein_ffprobe_bedarf
):
    """Kaufmaennisch gerundet ergaebe 0,8451 die Schwelle selbst und der Satz
    widerlegte seine eigene Verweigerung ("nur in 85 %, belastbar ab 85 %")."""
    analyse_id = _echt_fertig(
        isolated_data_dir,
        track_zeilen=[(1, "spieler", "a", 520, 1234.5, 6.3, 9.1, 12, 3, 0.8451)],
    )
    absenz = _tracks(analyse_id)[1]["kennzahlen_absenz"]
    assert "84 %" in absenz["erklaerung"]
    assert "85 %" in absenz["erklaerung"]


def test_positionen_ohne_ball_zeile_tragen_keine_ball_absenz(
    isolated_data_dir, kein_ffprobe_bedarf
):
    """``ball_absenz`` erklaert entfernte Ball-Zeilen. Hat der Lauf keine
    erzeugt, ist nichts verweigert, und die Ansicht darf einen leeren Slot nicht
    mit der Ball-Verweigerung begruenden."""
    analyse_id = _echt_fertig(
        isolated_data_dir,
        positionen_zeilen=[(0, 0.0, 1, "spieler", "a", 20.0, 34.0, "rechts")],
    )
    positionen = client.get(f"/api/vision/analyses/{analyse_id}/ergebnis").json()[
        "data"
    ]["positionen"]["data"]
    assert positionen["ball_absenz"] is None
    assert len(positionen["positionen"]) == 1


# --- Story 8.11: Video ausliefern -------------------------------------------
#
# Der Range-Vertrag kommt aus Starlettes FileResponse und wird hier nur
# nachgewiesen, nicht nachgebaut. Eigener Anteil der Story sind die 404er und
# die MIME-Abbildung. Kein raise_for_status() auf 416: httpx wirft dort.


def _video(analyse_id: str, headers: dict[str, str] | None = None):
    return client.get(f"/api/vision/analyses/{analyse_id}/video", headers=headers)


def test_video_vollabruf_ist_200_ohne_content_disposition(
    isolated_data_dir, kein_ffprobe_bedarf
):
    analyse_id = _upload().json()["data"]["analyse_id"]
    antwort = _video(analyse_id)
    assert antwort.status_code == 200
    assert antwort.headers["accept-ranges"] == "bytes"
    assert antwort.headers["content-type"] == "video/mp4"
    assert antwort.headers["content-length"] == str(len(VIDEO))
    assert antwort.content == VIDEO
    # Kein filename= an der FileResponse, also kein Download-Header (AC).
    assert "content-disposition" not in antwort.headers


def test_video_bereichsabruf_ist_206_mit_content_range(
    isolated_data_dir, kein_ffprobe_bedarf
):
    analyse_id = _upload().json()["data"]["analyse_id"]
    antwort = _video(analyse_id, {"Range": "bytes=0-3"})
    assert antwort.status_code == 206
    assert antwort.headers["content-range"] == f"bytes 0-3/{len(VIDEO)}"
    assert antwort.headers["content-length"] == "4"
    assert antwort.content == VIDEO[:4]


def test_video_offener_bereich_laeuft_bis_zum_dateiende(
    isolated_data_dir, kein_ffprobe_bedarf
):
    analyse_id = _upload().json()["data"]["analyse_id"]
    antwort = _video(analyse_id, {"Range": "bytes=512-"})
    assert antwort.status_code == 206
    assert antwort.headers["content-range"] == f"bytes 512-{len(VIDEO) - 1}/{len(VIDEO)}"
    assert antwort.content == VIDEO[512:]


def test_video_bereich_jenseits_der_datei_ist_416(isolated_data_dir, kein_ffprobe_bedarf):
    analyse_id = _upload().json()["data"]["analyse_id"]
    antwort = _video(analyse_id, {"Range": "bytes=4096-5000"})
    assert antwort.status_code == 416
    assert antwort.headers["content-range"] == f"bytes */{len(VIDEO)}"


def test_video_unbekannte_analyse_ist_404_problem_json(isolated_data_dir):
    antwort = _video("20260719T221530Z_ffffff")
    assert antwort.status_code == 404
    assert antwort.headers["content-type"].startswith("application/problem+json")
    assert antwort.json()["detail"]


@pytest.mark.parametrize("boese", ["..%2F..%2Fetc", "%2Fetc%2Fpasswd", "quatsch"])
def test_video_analyse_id_mit_pfadanteil_ist_404(isolated_data_dir, boese):
    """Ohne Zeile im Nutzer-Store endet der Aufruf vor jedem Dateisystem-Zugriff."""
    antwort = _video(boese)
    assert antwort.status_code == 404
    assert antwort.headers["content-type"].startswith("application/problem+json")
    assert _cv_verzeichnisse(isolated_data_dir) == []


def test_video_id_guard_greift_auch_mit_zeile(isolated_data_dir):
    """Der Nutzer-Store prueft das ID-Muster nicht. Traegt eine Zeile eine
    unbrauchbare ID, haelt der Pfad-Guard von analyse_dir dahinter: 404, kein
    500 und kein Pfad ausserhalb von data/cv/."""
    con = connect_for_api(isolated_data_dir)
    try:
        insert_cv_analyse(
            con,
            analyse_id="20260719T221530Z_..",
            dateiname="spiel.mp4",
            groesse_bytes=len(VIDEO),
            dauer_s=120.0,
            container_format="mov,mp4,m4a,3gp,3g2,mj2",
        )
    finally:
        con.close()
    antwort = _video("20260719T221530Z_..")
    assert antwort.status_code == 404
    assert antwort.headers["content-type"].startswith("application/problem+json")
    assert "Analyse-ID" in antwort.json()["detail"]


def test_video_ohne_datei_ist_404_mit_eigenem_grund(
    isolated_data_dir, kein_ffprobe_bedarf
):
    """Zeile ohne Datei ist ein realer Zustand (abgebrochenes Aufraeumen,
    Eingriff in DATA_DIR): 404 mit eigenem Grund, nie 500 (AR-7)."""
    analyse_id = _upload().json()["data"]["analyse_id"]
    eingang = vision.analyse_dir(isolated_data_dir, analyse_id) / vision.INPUT_DIRNAME
    (eingang / "original.mp4").unlink()
    antwort = _video(analyse_id)
    assert antwort.status_code == 404
    assert antwort.headers["content-type"].startswith("application/problem+json")
    assert antwort.json()["detail"] == main._VIDEO_FEHLT_DETAIL


@pytest.mark.skipif(os.geteuid() == 0, reason="root umgeht Dateirechte")
def test_video_ohne_leserecht_ist_404_und_kein_halber_200er(
    isolated_data_dir, kein_ffprobe_bedarf
):
    """os.stat gelingt ohne Leserecht, das Oeffnen nicht. Ohne eigene Pruefung
    haette FileResponse die 200-Header samt content-length schon gesendet und
    danach einen leeren Body geliefert: ein stiller Fehler statt 404 (AR-7)."""
    analyse_id = _upload().json()["data"]["analyse_id"]
    ziel = (
        vision.analyse_dir(isolated_data_dir, analyse_id) / vision.INPUT_DIRNAME
    ) / "original.mp4"
    os.chmod(ziel, 0o000)
    try:
        antwort = _video(analyse_id)
    finally:
        os.chmod(ziel, 0o644)
    assert antwort.status_code == 404
    assert antwort.json()["detail"] == main._VIDEO_FEHLT_DETAIL


@pytest.mark.skipif(os.geteuid() == 0, reason="root umgeht Dateirechte")
def test_video_bei_nicht_lesbarem_eingang_ist_404_und_kein_500er(
    isolated_data_dir, kein_ffprobe_bedarf
):
    """Ein nicht lesbares input/ laesst iterdir werfen. AR-7 verlangt 404."""
    analyse_id = _upload().json()["data"]["analyse_id"]
    eingang = vision.analyse_dir(isolated_data_dir, analyse_id) / vision.INPUT_DIRNAME
    os.chmod(eingang, 0o111)
    try:
        antwort = _video(analyse_id)
    finally:
        os.chmod(eingang, 0o755)
    assert antwort.status_code == 404
    assert antwort.json()["detail"] == main._VIDEO_FEHLT_DETAIL


def test_video_mov_traegt_video_quicktime(isolated_data_dir, kein_ffprobe_bedarf):
    """Der zweite Zweig der MIME-Abbildung. Ob der Browser den Container
    abspielt, ist seine Sache und kein Serverfehler."""
    analyse_id = _upload("spiel.mov", content_type="video/quicktime").json()["data"][
        "analyse_id"
    ]
    antwort = _video(analyse_id)
    assert antwort.status_code == 200
    assert antwort.headers["content-type"] == "video/quicktime"


def test_video_fremde_endung_traegt_octet_stream(isolated_data_dir, kein_ffprobe_bedarf):
    """Die Allowlist kann sich in configs/domain.yaml aendern; der Serving-Pfad
    raet dann nicht, sondern liefert den neutralen Typ."""
    analyse_id = _upload().json()["data"]["analyse_id"]
    eingang = vision.analyse_dir(isolated_data_dir, analyse_id) / vision.INPUT_DIRNAME
    (eingang / "original.mp4").rename(eingang / "original.mkv")
    antwort = _video(analyse_id)
    assert antwort.status_code == 200
    assert antwort.headers["content-type"] == "application/octet-stream"


# --- Story 8.12: Overlay ueber dem Video -------------------------------------
#
# Die Quellgeometrie kommt aus einem ffprobe-Aufruf und wird hier fest gesetzt:
# das Test-"Video" ist ein Byte-Muster ohne Bild. Gemessen wird die Regel, nicht
# ffprobe. Der Lauf faehrt mit 25 fps, das Halte-Fenster von 1,0 s sind damit
# 25 Frames und das Abruf-Fenster von 30,0 s sind 750 Frames.

_QUELLE_BREITE = 3840
_QUELLE_HOEHE = 1906
# Der gemessene Versatz einer leeren Edit-List (14 der 20 Quelldateien tragen
# einen): er darf nie stillschweigend 0 werden.
_QUELLE_START_TIME_S = 0.979
_FENSTER_FRAMES = 750
_HALTE_FRAMES = 25


@pytest.fixture
def feste_video_geometrie(monkeypatch):
    """ffprobe liefert feste Bildmasse und einen Versatz (kein Werkzeug noetig)."""

    def _fake(pfad, config):
        return _QUELLE_BREITE, _QUELLE_HOEHE, _QUELLE_START_TIME_S

    monkeypatch.setattr(main, "_ffprobe_video_geometrie", _fake)


def _overlay(analyse_id: str, **params):
    return client.get(f"/api/vision/analyses/{analyse_id}/overlay", params=params)


def _box(frame, track_id, *, team="a", konfidenz=0.9):
    """Eine Spieler-Zeile fuer tracks/tracks.parquet; nur Frame und Track zaehlen."""
    return (frame, frame / 25.0, track_id, "spieler", team, 100.0, 200.0, 40.0, 80.0, konfidenz)


def _frames(daten, track_id=None):
    return [
        b["frame"]
        for b in daten["boxen"]
        if track_id is None or b["track_id"] == track_id
    ]


def test_overlay_erster_abruf_traegt_quelle_und_fenster(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    """Ohne von_frame beginnt das Fenster bei 0 und ist fenster_s lang; die
    Boxen stehen in Quellpixeln und sind nach (frame, track_id) sortiert."""
    analyse_id = _echt_fertig(isolated_data_dir, tracks_zeilen=_TRACKS_ZEILEN)
    antwort = _overlay(analyse_id)
    assert antwort.status_code == 200
    slot = antwort.json()["data"]
    assert slot["absence"] is None
    daten = slot["data"]
    assert daten["quelle"] == {
        "breite": _QUELLE_BREITE,
        "hoehe": _QUELLE_HOEHE,
        "fps": 25.0,
        "start_time_s": _QUELLE_START_TIME_S,
    }
    assert daten["von_frame"] == 0
    assert daten["bis_frame"] == _FENSTER_FRAMES - 1
    assert daten["halte_fenster_frames"] == _HALTE_FRAMES
    schluessel = [(b["frame"], b["track_id"]) for b in daten["boxen"]]
    assert schluessel == sorted(schluessel)
    erste = daten["boxen"][0]
    assert erste["bbox_x"] == 100.0
    assert erste["bbox_h"] == 80.0
    assert erste["konfidenz"] == 0.91
    assert erste["ueberbrueckt"] is False


def test_overlay_fenster_mitten_im_video_nennt_seine_grenzen(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    analyse_id = _echt_fertig(
        isolated_data_dir, tracks_zeilen=[_box(750, 1), _box(1600, 1)]
    )
    daten = _overlay(analyse_id, von_frame=750).json()["data"]["data"]
    assert daten["von_frame"] == 750
    assert daten["bis_frame"] == 1499
    # Frame 1600 liegt im naechsten Fenster und faellt weg.
    assert _frames(daten) == [750]


def test_overlay_fenster_hinter_dem_ende_ist_leer_ohne_absenz(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    """Ein Fenster ohne Boxen ist kein Fehler: die Quelle bleibt gefuellt."""
    analyse_id = _echt_fertig(isolated_data_dir, tracks_zeilen=_TRACKS_ZEILEN)
    slot = _overlay(analyse_id, von_frame=1500).json()["data"]
    assert slot["absence"] is None
    assert slot["data"]["boxen"] == []
    assert slot["data"]["quelle"]["breite"] == _QUELLE_BREITE


def test_overlay_ueberbrueckt_luecke_innerhalb_des_halte_fensters(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    """Frames 11 bis 19 halten die Box von Frame 10, ohne Konfidenz (AR-11)."""
    analyse_id = _echt_fertig(
        isolated_data_dir, tracks_zeilen=[_box(10, 1), _box(20, 1)]
    )
    daten = _overlay(analyse_id).json()["data"]["data"]
    assert _frames(daten) == list(range(10, 21))
    gehalten = [b for b in daten["boxen"] if b["ueberbrueckt"]]
    assert [b["frame"] for b in gehalten] == list(range(11, 20))
    for b in gehalten:
        assert b["konfidenz"] is None
        assert b["bbox_x"] == 100.0
        assert b["team"] == "a"
    gemessen = [b for b in daten["boxen"] if not b["ueberbrueckt"]]
    assert [b["frame"] for b in gemessen] == [10, 20]
    assert all(b["konfidenz"] == 0.9 for b in gemessen)


def test_overlay_luecke_groesser_als_das_halte_fenster_bleibt_leer(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    """26 Frames Luecke bei 25 Frames Halte-Fenster: nichts wird gehalten."""
    analyse_id = _echt_fertig(
        isolated_data_dir, tracks_zeilen=[_box(10, 1), _box(37, 1)]
    )
    daten = _overlay(analyse_id).json()["data"]["data"]
    assert _frames(daten) == [10, 37]


def test_overlay_ueberbrueckt_ueber_die_fenstergrenze(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    """Die Stuetzstelle liegt vor dem Fenster, die Luecke reicht hinein: das
    Fenster wird trotzdem korrekt gefuellt (Vorlauf beim Lesen)."""
    analyse_id = _echt_fertig(
        isolated_data_dir, tracks_zeilen=[_box(745, 1), _box(755, 1)]
    )
    daten = _overlay(analyse_id, von_frame=750).json()["data"]["data"]
    assert _frames(daten) == list(range(750, 756))
    assert [b["ueberbrueckt"] for b in daten["boxen"]] == [True] * 5 + [False]


def test_overlay_ueberbrueckt_ueber_die_obere_fenstergrenze(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    """Die Stuetzstelle liegt HINTER dem Fenster, die Luecke reicht hinein: ohne
    den oberen Vorlauf beim Lesen fiele der Schwanz des Fensters leer aus."""
    analyse_id = _echt_fertig(
        isolated_data_dir, tracks_zeilen=[_box(1495, 1), _box(1505, 1)]
    )
    daten = _overlay(analyse_id, von_frame=750).json()["data"]["data"]
    assert _frames(daten) == list(range(1495, 1500))
    assert [b["ueberbrueckt"] for b in daten["boxen"]] == [False] + [True] * 4


def test_overlay_ball_wird_nicht_ueberbrueckt(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie, monkeypatch
):
    """Die Tabelle, die das Halte-Fenster begruendet, ist ohne Ball gemessen
    (overlay_flackern.py Z. 42). Eine gehaltene Ball-Box behauptete eine
    Ballposition, fuer die es weder Detektion noch Messung gibt."""
    _ball_praezision_belegt(monkeypatch)
    ball = [
        (10, 0.4, 3, "ball", None, 500.0, 400.0, 12.0, 12.0, 0.55),
        (20, 0.8, 3, "ball", None, 520.0, 400.0, 12.0, 12.0, 0.51),
    ]
    analyse_id = _echt_fertig(
        isolated_data_dir, tracks_zeilen=[_box(10, 1), _box(20, 1), *ball]
    )
    daten = _overlay(analyse_id).json()["data"]["data"]
    assert _frames(daten, track_id=3) == [10, 20]
    # Der Spieler-Track derselben Luecke wird sehr wohl ueberbrueckt.
    assert _frames(daten, track_id=1) == list(range(10, 21))


def test_overlay_box_traegt_die_klasse(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie, monkeypatch
):
    """Ohne klasse waere die teamlose Ball-Box von einem Spieler ohne Team nicht
    zu unterscheiden, und die Statusleiste zaehlte sie mit."""
    _ball_praezision_belegt(monkeypatch)
    analyse_id = _echt_fertig(isolated_data_dir, tracks_zeilen=_TRACKS_ZEILEN)
    daten = _overlay(analyse_id).json()["data"]["data"]
    klassen = {b["track_id"]: b["klasse"] for b in daten["boxen"]}
    assert klassen[1] == "spieler"
    assert klassen[3] == "ball"


def test_overlay_ohne_belegte_ball_guete_fehlt_die_ball_box(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    """Story 8.7: ohne Beleg keine Ball-Box, dafuer der Grund im Slot."""
    analyse_id = _echt_fertig(isolated_data_dir, tracks_zeilen=_TRACKS_ZEILEN)
    daten = _overlay(analyse_id).json()["data"]["data"]
    assert 3 not in {b["track_id"] for b in daten["boxen"]}
    assert daten["ball_absenz"]["code"] == "below_threshold"
    assert daten["ball_absenz"]["erklaerung"].strip()


def test_overlay_mit_belegter_ball_guete_traegt_die_ball_box(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie, monkeypatch
):
    _ball_praezision_belegt(monkeypatch)
    analyse_id = _echt_fertig(isolated_data_dir, tracks_zeilen=_TRACKS_ZEILEN)
    daten = _overlay(analyse_id).json()["data"]["data"]
    ball = [b for b in daten["boxen"] if b["track_id"] == 3]
    assert [b["frame"] for b in ball] == [0]
    assert ball[0]["team"] is None
    assert daten["ball_absenz"] is None


def test_overlay_korrektur_des_aktuellen_laufs_taggt_alle_boxen_um(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    """Auch die gehaltenen Boxen tragen das korrigierte Team: sie sind Kopien
    ihrer Stuetzstelle, und die Korrektur wirkt vor der Ueberbrueckung."""
    # Track 4 traegt kein Team: nur an ihm faellt auf, wenn die Ueberlagerung
    # auf alle Tracks statt auf den korrigierten wirkt. Track 2 taugt dafuer
    # nicht, er ist ohnehin schon "b".
    analyse_id = _echt_fertig(
        isolated_data_dir,
        tracks_zeilen=[
            *_TRACKS_ZEILEN,
            (0, 0.0, 4, "spieler", None, 300.0, 250.0, 38.0, 76.0, 0.61),
        ],
    )
    assert (
        client.post(
            f"/api/vision/analyses/{analyse_id}/korrektur",
            json={"track_id": 1, "team": "b"},
        ).status_code
        == 200
    )
    daten = _overlay(analyse_id).json()["data"]["data"]
    track1 = [b for b in daten["boxen"] if b["track_id"] == 1]
    assert len(track1) == 11
    assert {b["team"] for b in track1} == {"b"}
    assert any(b["ueberbrueckt"] for b in track1)
    # Track 2 und Track 4 bleiben unberuehrt.
    assert {b["team"] for b in daten["boxen"] if b["track_id"] == 2} == {"b"}
    assert {b["team"] for b in daten["boxen"] if b["track_id"] == 4} == {None}


def test_overlay_korrektur_aus_fremdem_lauf_wird_nicht_angewendet(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    analyse_id = _echt_fertig(isolated_data_dir, tracks_zeilen=_TRACKS_ZEILEN)
    client.post(
        f"/api/vision/analyses/{analyse_id}/korrektur", json={"track_id": 1, "team": "b"}
    )
    # Neu-Lauf simulieren: neues lauf_utc im Manifest (AR-11).
    verzeichnis = vision.analyse_dir(isolated_data_dir, analyse_id)
    manifest_pfad = verzeichnis / vision.MANIFEST_FILENAME
    manifest = json.loads(manifest_pfad.read_text(encoding="utf-8"))
    manifest["lauf_utc"] = "2099-01-01T00:00:00+00:00"
    manifest_pfad.write_text(json.dumps(manifest), encoding="utf-8")

    daten = _overlay(analyse_id).json()["data"]["data"]
    assert {b["team"] for b in daten["boxen"] if b["track_id"] == 1} == {"a"}


@pytest.mark.parametrize(
    "frames,halten,erwartet",
    [
        # Luecke innerhalb des Fensters: sie wird gefuellt.
        ([10, 20], 25, list(range(10, 21))),
        # Luecke genau so gross wie das Fenster: noch gefuellt (<=).
        ([10, 20], 9, list(range(10, 21))),
        # Einen Frame zu gross: nichts wird gehalten.
        ([10, 20], 8, [10, 20]),
        # Luecke am Track-Ende: hinter der letzten Detektion wird nie verlaengert.
        ([10], 25, [10]),
    ],
)
def test_ueberbruecke_luecken_haelt_nur_innerhalb_des_fensters(frames, halten, erwartet):
    """Die reine Funktion, unabhaengig vom Endpoint: identische Semantik zu
    overlay_flackern.py (Z. 52 bis 57), gegen die die Tabelle gemessen wurde."""
    zeilen = [
        {"frame": f, "track_id": 1, "konfidenz": 0.9, "team": "a", "bbox_x": 1.0}
        for f in frames
    ]
    ergebnis = main._ueberbruecke_luecken(zeilen, halten)
    assert [z["frame"] for z in ergebnis] == erwartet
    for z in ergebnis:
        assert z["ueberbrueckt"] is (z["frame"] not in frames)
        assert z["konfidenz"] == (None if z["ueberbrueckt"] else 0.9)


def test_ueberbruecke_luecken_sortiert_nach_frame_und_track():
    """Zwei Tracks in einem Frame kommen in stabiler Reihenfolge zurueck."""
    zeilen = [
        {"frame": 2, "track_id": 7, "konfidenz": 0.5},
        {"frame": 0, "track_id": 7, "konfidenz": 0.5},
        {"frame": 1, "track_id": 3, "konfidenz": 0.5},
    ]
    ergebnis = main._ueberbruecke_luecken(zeilen, 25)
    assert [(z["frame"], z["track_id"]) for z in ergebnis] == [
        (0, 7),
        (1, 3),
        (1, 7),
        (2, 7),
    ]


def test_overlay_vor_tracking_fertig_ist_not_covered(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    analyse_id = _bestandene_analyse(isolated_data_dir)  # zustand preflight_bestanden
    antwort = _overlay(analyse_id)
    assert antwort.status_code == 200
    slot = antwort.json()["data"]
    assert slot["data"] is None
    assert slot["absence"]["code"] == "not_covered"
    assert slot["absence"]["erklaerung"] == main._ERGEBNIS_NICHT_FERTIG_TEXT


@pytest.mark.parametrize("modus", ["ohne", "kaputt"])
def test_overlay_tracks_artefakt_fehlt_oder_kaputt_ist_source_failed(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie, modus
):
    """Fehlendes oder schema-fremdes Artefakt: Absenz mit Grund, nie 500 (AR-7)."""
    analyse_id = _echt_fertig(isolated_data_dir, tracks_zeilen=_TRACKS_ZEILEN)
    _schreibe_echte_ergebnisse(isolated_data_dir, analyse_id, **{modus: ("tracks",)})
    antwort = _overlay(analyse_id)
    assert antwort.status_code == 200
    slot = antwort.json()["data"]
    assert slot["data"] is None
    assert slot["absence"]["code"] == "source_failed"
    assert slot["absence"]["erklaerung"].strip()


def test_overlay_ohne_fps_ist_source_failed(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    """Ohne Bildrate laesst sich keine Videozeit auf einen Frame abbilden."""
    analyse_id = _echt_fertig(
        isolated_data_dir, tracks_zeilen=_TRACKS_ZEILEN, fps=None
    )
    slot = _overlay(analyse_id).json()["data"]
    assert slot["data"] is None
    assert slot["absence"]["code"] == "source_failed"
    assert slot["absence"]["erklaerung"] == main._OVERLAY_FPS_FEHLT


def test_overlay_mit_unplausibler_fps_ist_source_failed(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    """cv2.CAP_PROP_FPS gibt bei kaputten Containern die Zeitbasis zurueck
    (90000). Ungebremst entstuende daraus ein Fenster von Millionen Frames,
    also genau der Vollabruf, den das Fenster verhindert."""
    analyse_id = _echt_fertig(
        isolated_data_dir, tracks_zeilen=_TRACKS_ZEILEN, fps=90000.0
    )
    slot = _overlay(analyse_id).json()["data"]
    assert slot["data"] is None
    assert slot["absence"]["erklaerung"] == main._OVERLAY_FPS_FEHLT


def test_overlay_mit_zu_kleiner_fps_ist_source_failed(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    """Derselbe kaputte Container in der Gegenrichtung: unter einem Bild je
    Sekunde rundet das Halte-Fenster auf null Frames, und die Ueberbrueckung
    faende still nicht mehr statt."""
    analyse_id = _echt_fertig(isolated_data_dir, tracks_zeilen=_TRACKS_ZEILEN, fps=0.4)
    slot = _overlay(analyse_id).json()["data"]
    assert slot["data"] is None
    assert slot["absence"]["erklaerung"] == main._OVERLAY_FPS_FEHLT


def test_overlay_ohne_lauf_json_ist_source_failed(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    analyse_id = _echt_fertig(isolated_data_dir, tracks_zeilen=_TRACKS_ZEILEN)
    verzeichnis = vision.analyse_dir(isolated_data_dir, analyse_id)
    (verzeichnis / vision.TRACKS_DIRNAME / vision.LAUF_FILENAME).unlink()
    slot = _overlay(analyse_id).json()["data"]
    assert slot["absence"]["code"] == "source_failed"


def test_overlay_ohne_videodatei_ist_source_failed(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    """Zeile da, Datei weg: ohne Geometrie ist keine Box platzierbar."""
    analyse_id = _echt_fertig(isolated_data_dir, tracks_zeilen=_TRACKS_ZEILEN)
    eingang = vision.analyse_dir(isolated_data_dir, analyse_id) / vision.INPUT_DIRNAME
    (eingang / "original.mp4").unlink()
    slot = _overlay(analyse_id).json()["data"]
    assert slot["data"] is None
    assert slot["absence"]["erklaerung"] == main._OVERLAY_GEOMETRIE_FEHLT


def test_overlay_ohne_lesbare_geometrie_ist_source_failed(
    isolated_data_dir, kein_ffprobe_bedarf, monkeypatch
):
    """ffprobe fehlt, laeuft in einen Timeout oder liefert Unsinn: Absenz statt
    geratener Bildmasse, die jede Box verschieben wuerde."""
    monkeypatch.setattr(main, "_ffprobe_video_geometrie", lambda pfad, config: None)
    analyse_id = _echt_fertig(isolated_data_dir, tracks_zeilen=_TRACKS_ZEILEN)
    slot = _overlay(analyse_id).json()["data"]
    assert slot["data"] is None
    assert slot["absence"]["erklaerung"] == main._OVERLAY_GEOMETRIE_FEHLT


def test_overlay_unbekannte_analyse_ist_404_problem_json(isolated_data_dir):
    antwort = _overlay("20260719T221530Z_ffffff")
    assert antwort.status_code == 404
    assert antwort.headers["content-type"].startswith("application/problem+json")
    assert antwort.json()["detail"]


@pytest.mark.parametrize("boese", ["..%2F..%2Fetc", "%2Fetc%2Fpasswd", "quatsch"])
def test_overlay_analyse_id_mit_pfadanteil_ist_404(isolated_data_dir, boese):
    """Ohne Zeile im Nutzer-Store endet der Aufruf vor jedem Dateisystem-Zugriff."""
    antwort = _overlay(boese)
    assert antwort.status_code == 404
    assert _cv_verzeichnisse(isolated_data_dir) == []


def test_overlay_negatives_von_frame_ist_422(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    analyse_id = _echt_fertig(isolated_data_dir, tracks_zeilen=_TRACKS_ZEILEN)
    antwort = _overlay(analyse_id, von_frame=-1)
    assert antwort.status_code == 422
    assert antwort.headers["content-type"].startswith("application/problem+json")


def test_overlay_meta_parameters_traegt_die_overlay_fenster(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    """AR-13: das Frontend rechnet den Fensteranfang aus derselben Zahl wie der
    Server und traegt kein Zahlenliteral."""
    analyse_id = _echt_fertig(isolated_data_dir, tracks_zeilen=_TRACKS_ZEILEN)
    parameter = _overlay(analyse_id).json()["meta"]["parameters"]["overlay"]
    config = main._vision_config()
    assert parameter["halte_fenster_s"] == config.overlay.halte_fenster_s
    assert parameter["fenster_s"] == config.overlay.fenster_s


# --- Story 8.13: 2D-Matchansicht in Videozeit --------------------------------
#
# Derselbe Aufbau wie der 8.12-Abschnitt: feste Quellgeometrie, 25 fps, also ein
# Halte-Fenster von 25 Frames und ein Abruf-Fenster von 750 Frames. Gemessen
# wird die Regel des Positionen-Fensters, nicht ffprobe und nicht duckdb.


def _positionen(analyse_id: str, **params):
    return client.get(f"/api/vision/analyses/{analyse_id}/positionen", params=params)


def _pos(frame, track_id, *, team="a", x_m=20.0):
    """Eine Spieler-Zeile fuer calibration/positionen.parquet."""
    return (frame, frame / 25.0, track_id, "spieler", team, x_m, 34.0, "rechts")


def _ball_pos(frame, track_id=9, *, x_m=50.0):
    """Eine Ball-Zeile: ohne Team und ohne Angriffsrichtung, wie die Pipeline sie schreibt."""
    return (frame, frame / 25.0, track_id, "ball", None, x_m, 34.0, None)


def _pframes(daten, track_id=None):
    return [
        p["frame"]
        for p in daten["positionen"]
        if track_id is None or p["track_id"] == track_id
    ]


def _auslieferungsgrenze(monkeypatch, max_zeilen):
    """main._vision_config mit einer kleinen Auslieferungsgrenze (Story 8.13).

    Die echte Grenze sind 50.000 Zeilen. Ein Fixture in dieser Groesse maesse
    die Parquet-Bibliothek und nicht die Regel, deshalb wird die Grenze
    heruntergesetzt statt das Artefakt aufgeblasen."""
    from dataclasses import replace

    original = main._vision_config

    def _klein():
        config = original()
        return replace(
            config,
            auslieferung=replace(config.auslieferung, positionen_max_zeilen=max_zeilen),
        )

    monkeypatch.setattr(main, "_vision_config", _klein)


def test_positionen_erster_abruf_traegt_quelle_und_fenster(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    """Ohne von_frame beginnt das Fenster bei 0 und ist fenster_s lang; die
    Positionen stehen im Pitch-Frame und sind nach (frame, track_id) sortiert."""
    analyse_id = _echt_fertig(isolated_data_dir)
    antwort = _positionen(analyse_id)
    assert antwort.status_code == 200
    slot = antwort.json()["data"]
    assert slot["absence"] is None
    daten = slot["data"]
    assert daten["quelle"]["fps"] == 25.0
    assert daten["quelle"]["start_time_s"] == _QUELLE_START_TIME_S
    assert daten["von_frame"] == 0
    assert daten["bis_frame"] == _FENSTER_FRAMES - 1
    schluessel = [(p["frame"], p["track_id"]) for p in daten["positionen"]]
    assert schluessel == sorted(schluessel)
    erste = daten["positionen"][0]
    assert erste["x_m"] == 20.0
    assert erste["y_m"] == 34.0
    assert erste["ueberbrueckt"] is False


def test_positionen_fenster_mitten_im_lauf_nennt_seine_grenzen(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    analyse_id = _echt_fertig(
        isolated_data_dir, positionen_zeilen=[_pos(750, 1), _pos(1600, 1)]
    )
    daten = _positionen(analyse_id, von_frame=750).json()["data"]["data"]
    assert daten["von_frame"] == 750
    assert daten["bis_frame"] == 1499
    # Frame 1600 liegt im naechsten Fenster und faellt weg.
    assert _pframes(daten) == [750]


def test_positionen_fenster_hinter_dem_ende_ist_leer_ohne_absenz(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    """Ein Fenster ohne Positionen ist kein Fehler: die Quelle bleibt gefuellt."""
    analyse_id = _echt_fertig(isolated_data_dir)
    slot = _positionen(analyse_id, von_frame=1500).json()["data"]
    assert slot["absence"] is None
    assert slot["data"]["positionen"] == []
    assert slot["data"]["quelle"]["fps"] == 25.0


def test_positionen_ueberbrueckt_luecke_innerhalb_des_halte_fensters(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    """Frames 11 bis 19 halten die Position von Frame 10 und sind als gehalten
    ausgewiesen; eine Positions-Zeile traegt keine Konfidenz, die geleert wuerde."""
    analyse_id = _echt_fertig(
        isolated_data_dir, positionen_zeilen=[_pos(10, 1), _pos(20, 1, x_m=30.0)]
    )
    daten = _positionen(analyse_id).json()["data"]["data"]
    assert _pframes(daten) == list(range(10, 21))
    gehalten = [p for p in daten["positionen"] if p["ueberbrueckt"]]
    assert [p["frame"] for p in gehalten] == list(range(11, 20))
    for p in gehalten:
        assert p["x_m"] == 20.0
        assert p["team"] == "a"
        assert "konfidenz" not in p
        # Die Videozeit der Stuetzstelle gehoert zu deren Frame. Mitkopiert
        # benannte die gehaltene Zeile einen Moment, den sie nicht zeigt, und
        # die Statuszeile der 2D-Ansicht liest genau dieses Feld (AR-11). Sie
        # traegt stattdessen die Zeit IHRES Frames: leer gelassen meldete die
        # Statuszeile "Spielzeit -", sobald ein Frame nur gehaltene Zeilen hat.
        assert p["zeit_s"] == p["frame"] / 25.0
        assert p["zeit_s"] != 10 / 25.0
    gemessen = [p for p in daten["positionen"] if not p["ueberbrueckt"]]
    assert [p["frame"] for p in gemessen] == [10, 20]
    assert [p["zeit_s"] for p in gemessen] == [10 / 25.0, 20 / 25.0]


def test_positionen_luecke_groesser_als_das_halte_fenster_bleibt_leer(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    """29 Frames Luecke bei 25 Frames Halte-Fenster: nichts wird gehalten."""
    analyse_id = _echt_fertig(
        isolated_data_dir, positionen_zeilen=[_pos(10, 1), _pos(40, 1)]
    )
    daten = _positionen(analyse_id).json()["data"]["data"]
    assert _pframes(daten) == [10, 40]


def test_positionen_ueberbrueckt_ueber_die_fenstergrenze(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    """Die Stuetzstelle liegt vor dem Fenster, die Luecke reicht hinein: der
    Vorlauf beim Lesen fuellt das Fenster trotzdem korrekt."""
    analyse_id = _echt_fertig(
        isolated_data_dir, positionen_zeilen=[_pos(745, 1), _pos(755, 1)]
    )
    daten = _positionen(analyse_id, von_frame=750).json()["data"]["data"]
    assert _pframes(daten) == list(range(750, 756))
    assert [p["ueberbrueckt"] for p in daten["positionen"]] == [True] * 5 + [False]


def test_positionen_ball_wird_nicht_ueberbrueckt(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie, monkeypatch
):
    """Dieselbe Ausnahme wie im Overlay: die Tabelle, die das Halte-Fenster
    begruendet, ist ohne Ball gemessen. Ein gehaltener Ball-Marker behauptete
    eine Ballposition, fuer die es weder Detektion noch Messung gibt."""
    _ball_praezision_belegt(monkeypatch)
    analyse_id = _echt_fertig(
        isolated_data_dir,
        positionen_zeilen=[_pos(5, 1), _pos(12, 1), _ball_pos(5), _ball_pos(12)],
    )
    daten = _positionen(analyse_id).json()["data"]["data"]
    ball = [p for p in daten["positionen"] if p["klasse"] == "ball"]
    assert [p["frame"] for p in ball] == [5, 12]
    assert all(p["ueberbrueckt"] is False for p in ball)
    # Der Spieler-Track derselben Luecke wird sehr wohl ueberbrueckt.
    assert _pframes(daten, track_id=1) == list(range(5, 13))


def test_positionen_ohne_belegte_ball_guete_fehlt_die_ball_zeile(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    """Story 8.7: ohne Beleg keine Ball-Zeile, dafuer der Grund im Slot."""
    analyse_id = _echt_fertig(
        isolated_data_dir, positionen_zeilen=[_pos(5, 1), _ball_pos(5)]
    )
    daten = _positionen(analyse_id).json()["data"]["data"]
    assert all(p["klasse"] != "ball" for p in daten["positionen"])
    assert daten["ball_absenz"]["code"] == "below_threshold"
    assert daten["ball_absenz"]["erklaerung"].strip()


def test_positionen_korrektur_des_aktuellen_laufs_taggt_alle_zeilen_um(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    """Auch die gehaltenen Zeilen tragen das korrigierte Team: sie sind Kopien
    ihrer Stuetzstelle, und die Korrektur wirkt vor der Ueberbrueckung."""
    analyse_id = _echt_fertig(
        isolated_data_dir,
        positionen_zeilen=[
            _pos(0, 1),
            _pos(10, 1),
            _pos(0, 2, team="b", x_m=85.0),
            _pos(0, 4, team=None, x_m=60.0),
        ],
    )
    assert (
        client.post(
            f"/api/vision/analyses/{analyse_id}/korrektur",
            json={"track_id": 1, "team": "b"},
        ).status_code
        == 200
    )
    daten = _positionen(analyse_id).json()["data"]["data"]
    track1 = [p for p in daten["positionen"] if p["track_id"] == 1]
    assert len(track1) == 11
    assert {p["team"] for p in track1} == {"b"}
    assert any(p["ueberbrueckt"] for p in track1)
    # Track 4 traegt kein Team und bleibt unberuehrt: nur an ihm faellt auf,
    # wenn die Ueberlagerung auf alle Tracks statt auf den korrigierten wirkt.
    assert {p["team"] for p in daten["positionen"] if p["track_id"] == 4} == {None}


def test_positionen_korrektur_aus_fremdem_lauf_wird_nicht_angewendet(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    analyse_id = _echt_fertig(isolated_data_dir, positionen_zeilen=[_pos(0, 1)])
    client.post(
        f"/api/vision/analyses/{analyse_id}/korrektur", json={"track_id": 1, "team": "b"}
    )
    # Neu-Lauf simulieren: neues lauf_utc im Manifest (AR-11).
    verzeichnis = vision.analyse_dir(isolated_data_dir, analyse_id)
    manifest_pfad = verzeichnis / vision.MANIFEST_FILENAME
    manifest = json.loads(manifest_pfad.read_text(encoding="utf-8"))
    manifest["lauf_utc"] = "2099-01-01T00:00:00+00:00"
    manifest_pfad.write_text(json.dumps(manifest), encoding="utf-8")

    daten = _positionen(analyse_id).json()["data"]["data"]
    assert {p["team"] for p in daten["positionen"]} == {"a"}


def test_positionen_alle_streifen_global_tragen_den_stauchungs_hinweis(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    """Der Hinweis nennt Faktoren, Median, Stichprobe und Fundstelle, und er
    weist aus, dass diese Zahlen am Referenzvideo gemessen sind (AR-11)."""
    analyse_id = _echt_fertig(isolated_data_dir)
    projektion = _positionen(analyse_id).json()["data"]["data"]["projektion"]
    assert projektion["segmente_gesamt"] == 3
    assert projektion["segmente_global"] == 3
    hinweis = projektion["hinweis"]
    stauchung = main._vision_config().kalibrierung.gemessene_stauchung
    assert "1,531" in hinweis
    assert "2,879" in hinweis
    assert "13,47" in hinweis
    assert "11.880" in hinweis
    assert stauchung.quelle in hinweis
    assert "nicht aus dem vorliegenden Lauf" in hinweis
    assert "!" not in hinweis


def test_positionen_ohne_globalen_streifen_schweigt_der_hinweis(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    """Die gemessenen Faktoren gelten fuer einen echten Streifen-Fit nicht."""
    analyse_id = _echt_fertig(
        isolated_data_dir, kalibrierung_quellen=("segment", "segment", "segment")
    )
    assert _positionen(analyse_id).json()["data"]["data"]["projektion"] is None


def test_positionen_ein_globaler_streifen_reicht_fuer_den_hinweis(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    """Ein Rueckfall reicht: der gestauchte Streifen ist Teil derselben Ansicht."""
    analyse_id = _echt_fertig(
        isolated_data_dir, kalibrierung_quellen=("segment", "global", "segment")
    )
    projektion = _positionen(analyse_id).json()["data"]["data"]["projektion"]
    assert projektion["segmente_gesamt"] == 3
    assert projektion["segmente_global"] == 1
    assert "1 von 3 Streifen dieser Kalibrierung ist" in projektion["hinweis"]


@pytest.mark.parametrize("modus", ["ohne", "kaputt"])
def test_positionen_ohne_kalibrier_artefakt_ist_die_herkunft_unbelegbar(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie, modus
):
    """Fehlt die Datei, ist die Herkunft nicht belegbar — eine andere Aussage
    als "kein Rueckfall", und keine Absenz des Slots."""
    analyse_id = _echt_fertig(isolated_data_dir)
    _schreibe_echte_ergebnisse(isolated_data_dir, analyse_id, **{modus: ("kalibrierung",)})
    slot = _positionen(analyse_id).json()["data"]
    assert slot["absence"] is None
    projektion = slot["data"]["projektion"]
    assert projektion["segmente_gesamt"] is None
    assert projektion["segmente_global"] is None
    assert projektion["hinweis"] == main._PROJEKTION_UNBELEGBAR


def test_positionen_kalibrierung_ohne_segmente_liste_ist_unbelegbar(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    """Valides JSON ohne ``segmente``: dasselbe wie eine fehlende Datei."""
    analyse_id = _echt_fertig(isolated_data_dir)
    verzeichnis = vision.analyse_dir(isolated_data_dir, analyse_id)
    (verzeichnis / vision.CALIBRATION_DIRNAME / vision.KALIBRIERUNG_FILENAME).write_text(
        json.dumps({"global": [[1, 0, 0], [0, 1, 0], [0, 0, 1]]}), encoding="utf-8"
    )
    projektion = _positionen(analyse_id).json()["data"]["data"]["projektion"]
    assert projektion["segmente_gesamt"] is None
    assert projektion["hinweis"] == main._PROJEKTION_UNBELEGBAR


@pytest.mark.parametrize(
    "segmente",
    [
        pytest.param([{"x_von": 0.0, "x_bis": 100.0}], id="quelle-fehlt"),
        pytest.param([{"x_von": 0.0, "x_bis": 100.0, "quelle": "Global"}], id="fremder-wert"),
        pytest.param(["segment", "segment"], id="kein-mapping"),
        pytest.param(
            [{"x_von": 0.0, "x_bis": 100.0, "quelle": "segment"}, {"x_von": 100.0}],
            id="ein-streifen-unlesbar",
        ),
        pytest.param(
            # Auch neben einem globalen Streifen: ein unlesbarer Nachbar wuerde
            # sonst still als "nicht zurueckgefallen" mitgezaehlt, und
            # segmente_global naennte eine Zahl, die das Artefakt nicht traegt.
            [{"x_von": 0.0, "x_bis": 100.0, "quelle": "global"}, {"x_von": 100.0}],
            id="unlesbar-neben-global",
        ),
    ],
)
def test_positionen_segmente_ohne_lesbare_quelle_sind_unbelegbar(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie, segmente
):
    """Schweigen darf der Hinweis nur, wenn JEDER Streifen belegt, dass er nicht
    zurueckgefallen ist. Ein Eintrag ohne lesbares ``quelle`` belegt gar nichts,
    und "kein Rueckfall" waere daraus geraten (Block-If der Story)."""
    analyse_id = _echt_fertig(isolated_data_dir)
    verzeichnis = vision.analyse_dir(isolated_data_dir, analyse_id)
    (verzeichnis / vision.CALIBRATION_DIRNAME / vision.KALIBRIERUNG_FILENAME).write_text(
        json.dumps({"segmente": segmente}), encoding="utf-8"
    )
    projektion = _positionen(analyse_id).json()["data"]["data"]["projektion"]
    assert projektion is not None
    assert projektion["segmente_gesamt"] is None
    assert projektion["segmente_global"] is None
    assert projektion["hinweis"] == main._PROJEKTION_UNBELEGBAR


def test_positionen_vor_tracking_fertig_ist_not_covered(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    analyse_id = _bestandene_analyse(isolated_data_dir)  # zustand preflight_bestanden
    antwort = _positionen(analyse_id)
    assert antwort.status_code == 200
    slot = antwort.json()["data"]
    assert slot["data"] is None
    assert slot["absence"]["code"] == "not_covered"
    assert slot["absence"]["erklaerung"] == main._ERGEBNIS_NICHT_FERTIG_TEXT


@pytest.mark.parametrize("modus", ["ohne", "kaputt"])
def test_positionen_artefakt_fehlt_oder_kaputt_ist_source_failed(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie, modus
):
    """Fehlendes oder schema-fremdes Artefakt: Absenz mit Grund, nie 500 (AR-7)."""
    analyse_id = _echt_fertig(isolated_data_dir)
    _schreibe_echte_ergebnisse(isolated_data_dir, analyse_id, **{modus: ("positionen",)})
    antwort = _positionen(analyse_id)
    assert antwort.status_code == 200
    slot = antwort.json()["data"]
    assert slot["data"] is None
    assert slot["absence"]["code"] == "source_failed"
    assert slot["absence"]["erklaerung"] == main._POSITIONEN_QUELLE_KAPUTT


@pytest.mark.parametrize("fps", [None, 90000.0, 0.4])
def test_positionen_ohne_brauchbare_fps_ist_source_failed(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie, fps
):
    """Ohne Bildrate laesst sich keine Videozeit auf einen Frame abbilden; die
    Zeitbasis eines kaputten Containers (90000) und eine Rate unter einem Bild
    je Sekunde sind beide keine Bildrate."""
    analyse_id = _echt_fertig(isolated_data_dir, fps=fps)
    slot = _positionen(analyse_id).json()["data"]
    assert slot["data"] is None
    assert slot["absence"]["code"] == "source_failed"
    assert slot["absence"]["erklaerung"] == main._POSITIONEN_FENSTER_FPS_FEHLT


def test_positionen_ohne_videodatei_ist_source_failed(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    """Zeile da, Datei weg: ohne Zeitanker gibt es keine Videozeit."""
    analyse_id = _echt_fertig(isolated_data_dir)
    eingang = vision.analyse_dir(isolated_data_dir, analyse_id) / vision.INPUT_DIRNAME
    (eingang / "original.mp4").unlink()
    slot = _positionen(analyse_id).json()["data"]
    assert slot["data"] is None
    assert slot["absence"]["erklaerung"] == main._POSITIONEN_FENSTER_ZEITANKER_FEHLT


def test_positionen_ohne_lesbaren_zeitanker_ist_source_failed(
    isolated_data_dir, kein_ffprobe_bedarf, monkeypatch
):
    """ffprobe fehlt, laeuft in einen Timeout oder liefert Unsinn: Absenz statt
    eines geratenen Versatzes, der jeden Frame verschoebe."""
    monkeypatch.setattr(main, "_ffprobe_video_geometrie", lambda pfad, config: None)
    analyse_id = _echt_fertig(isolated_data_dir)
    slot = _positionen(analyse_id).json()["data"]
    assert slot["data"] is None
    assert slot["absence"]["erklaerung"] == main._POSITIONEN_FENSTER_ZEITANKER_FEHLT


def test_positionen_unbekannte_analyse_ist_404_problem_json(isolated_data_dir):
    antwort = _positionen("20260719T221530Z_ffffff")
    assert antwort.status_code == 404
    assert antwort.headers["content-type"].startswith("application/problem+json")
    assert antwort.json()["detail"]


@pytest.mark.parametrize("boese", ["..%2F..%2Fetc", "%2Fetc%2Fpasswd", "quatsch"])
def test_positionen_analyse_id_mit_pfadanteil_ist_404(isolated_data_dir, boese):
    """Ohne Zeile im Nutzer-Store endet der Aufruf vor jedem Dateisystem-Zugriff."""
    antwort = _positionen(boese)
    assert antwort.status_code == 404
    assert _cv_verzeichnisse(isolated_data_dir) == []


def test_positionen_negatives_von_frame_ist_422(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    analyse_id = _echt_fertig(isolated_data_dir)
    antwort = _positionen(analyse_id, von_frame=-1)
    assert antwort.status_code == 422
    assert antwort.headers["content-type"].startswith("application/problem+json")


def test_positionen_fenster_rastet_wie_das_overlay_ein(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie
):
    """AC: gleicher von_frame, gleiches bis_frame, gleiche Quelle, gleiche
    Ueberbrueckung. Beide Ansichten zeigen denselben Moment, also muessen sie
    auf denselben Fenstergrenzen einrasten (AR-13)."""
    analyse_id = _echt_fertig(
        isolated_data_dir,
        positionen_zeilen=[_pos(745, 1), _pos(755, 1)],
        tracks_zeilen=[_box(745, 1), _box(755, 1)],
    )
    fenster = _positionen(analyse_id, von_frame=750).json()["data"]["data"]
    overlay = _overlay(analyse_id, von_frame=750).json()["data"]["data"]
    assert fenster["von_frame"] == overlay["von_frame"]
    assert fenster["bis_frame"] == overlay["bis_frame"]
    assert fenster["quelle"] == overlay["quelle"]
    assert _pframes(fenster) == _frames(overlay)
    assert [p["ueberbrueckt"] for p in fenster["positionen"]] == [
        b["ueberbrueckt"] for b in overlay["boxen"]
    ]


def test_ergebnis_positionen_unter_der_grenze_bleiben_voll(
    isolated_data_dir, kein_ffprobe_bedarf, monkeypatch
):
    """Genau auf der Grenze wird noch ausgeliefert: verweigert wird erst
    darueber. Pinnt > gegen >= in _lies_positionen."""
    _auslieferungsgrenze(monkeypatch, 4)
    analyse_id = _echt_fertig(isolated_data_dir)  # _POSITIONEN_ZEILEN sind 4 Zeilen
    slot = client.get(f"/api/vision/analyses/{analyse_id}/ergebnis").json()["data"][
        "positionen"
    ]
    assert slot["absence"] is None
    # Vier gelesene Zeilen liegen genau auf der Grenze und kommen durch. Von
    # ihnen faellt die Ball-Zeile erst danach ueber die Ball-Verweigerung weg
    # (Story 8.7): gezaehlt wird das Artefakt und nicht das Ergebnis.
    assert len(slot["data"]["positionen"]) == 3


def test_ergebnis_positionen_ueber_der_grenze_verweigern_mit_grund(
    isolated_data_dir, kein_ffprobe_bedarf, monkeypatch
):
    """Vollstaendige Verweigerung mit gemessener Zeilenzahl und Grenze im Text,
    kein stilles Ausduennen. Die uebrigen Slots bleiben unberuehrt."""
    _auslieferungsgrenze(monkeypatch, 4)
    analyse_id = _echt_fertig(
        isolated_data_dir, positionen_zeilen=[*_POSITIONEN_ZEILEN, _pos(2, 1)]
    )
    daten = client.get(f"/api/vision/analyses/{analyse_id}/ergebnis").json()["data"]
    positionen = daten["positionen"]
    assert positionen["data"] is None
    assert positionen["absence"]["code"] == "below_threshold"
    erklaerung = positionen["absence"]["erklaerung"]
    # Gemessene Zahl und Grenze woertlich: eine Ziffernsuche haelt auch bei
    # einer falschen Zeilenzahl, weil dieselben Ziffern anderswo im Satz stehen.
    assert "5 Positions-Zeilen" in erklaerung
    assert "höchstens 4" in erklaerung
    assert "2D" in erklaerung
    assert "!" not in erklaerung
    # Die uebrigen Slots bleiben data: die Grenze betrifft genau einen Slot.
    assert daten["kennzahlen"]["data"] is not None
    assert daten["team"]["data"] is not None
    assert daten["guete"]["data"] is not None


def test_ergebnis_positionen_grenze_greift_vor_dem_materialisieren(
    isolated_data_dir, kein_ffprobe_bedarf, monkeypatch
):
    """Die Verweigerung darf das Artefakt nicht erst lesen.

    Eine Grenze, die am materialisierten Ergebnis greift, bezahlt genau die
    Server-Zeit, die sie deckeln soll (gemessen 3,03 s je Million Zeilen gegen
    0,003 s fuer die Zaehlung). Belegt ueber ein ``_lies_parquet``, das fuer die
    Positionen wirft: wird es auf diesem Pfad noch aufgerufen, faellt der Test.
    Die Geschwister-Slots lesen weiter, sonst pruefte der Test nur, dass der
    Endpunkt ueberhaupt etwas liest."""
    _auslieferungsgrenze(monkeypatch, 2)
    analyse_id = _echt_fertig(isolated_data_dir)
    original = main._lies_parquet

    def _verboten(pfad, spalten, **kwargs):
        if pfad.name == vision.POSITIONEN_FILENAME:
            raise AssertionError("_lies_parquet darf hinter der Grenze nicht laufen")
        return original(pfad, spalten, **kwargs)

    monkeypatch.setattr(main, "_lies_parquet", _verboten)
    positionen = client.get(f"/api/vision/analyses/{analyse_id}/ergebnis").json()["data"][
        "positionen"
    ]
    assert positionen["absence"]["code"] == "below_threshold"


def test_ergebnis_positionen_schema_fremdes_artefakt_bleibt_source_failed(
    isolated_data_dir, kein_ffprobe_bedarf, monkeypatch
):
    """Die Zaehlung vor dem Lesen darf die Reihenfolge nicht drehen: eine Datei
    ohne die erwarteten Spalten ist unlesbar, nicht ueber der Grenze."""
    _auslieferungsgrenze(monkeypatch, 1)
    analyse_id = _echt_fertig(isolated_data_dir)
    verzeichnis = vision.analyse_dir(isolated_data_dir, analyse_id)
    pfad = verzeichnis / vision.CALIBRATION_DIRNAME / vision.POSITIONEN_FILENAME
    _parquet_schreiben(pfad, "fremd INTEGER", [(1,)])
    positionen = client.get(f"/api/vision/analyses/{analyse_id}/ergebnis").json()["data"][
        "positionen"
    ]
    assert positionen["absence"]["code"] == "source_failed"


def test_ergebnis_positionen_grenze_nennt_tausenderpunkte(
    isolated_data_dir, kein_ffprobe_bedarf, monkeypatch
):
    """Die Zahlen im Text kommen aus dem Config-Stand, nicht aus dem Code
    (Muster _track_kennzahlen_absenz)."""
    _auslieferungsgrenze(monkeypatch, 2)
    analyse_id = _echt_fertig(isolated_data_dir)
    erklaerung = client.get(f"/api/vision/analyses/{analyse_id}/ergebnis").json()["data"][
        "positionen"
    ]["absence"]["erklaerung"]
    assert "4 Positions-Zeilen" in erklaerung
    assert "höchstens 2" in erklaerung


def test_ergebnis_positionen_grenze_gilt_nicht_fuer_das_fenster(
    isolated_data_dir, kein_ffprobe_bedarf, feste_video_geometrie, monkeypatch
):
    """Der gefensterte Endpunkt liefert weiter: die 2D-Ansicht bleibt bedienbar,
    waehrend der ungefensterte Slot verweigert."""
    _auslieferungsgrenze(monkeypatch, 1)
    analyse_id = _echt_fertig(isolated_data_dir)
    assert (
        client.get(f"/api/vision/analyses/{analyse_id}/ergebnis").json()["data"][
            "positionen"
        ]["absence"]["code"]
        == "below_threshold"
    )
    slot = _positionen(analyse_id).json()["data"]
    assert slot["absence"] is None
    assert slot["data"]["positionen"]


def test_ueberbruecke_luecken_ohne_leere_felder_erfindet_keine_spalte():
    """``leere_felder=()``: eine Zeile ohne Konfidenz-Spalte bekommt auch keine.
    Sonst schriebe die gemeinsame Funktion ein Feld in ein fremdes Schema."""
    zeilen = [
        {"frame": f, "track_id": 1, "x_m": 20.0, "team": "a"} for f in (10, 12)
    ]
    ergebnis = main._ueberbruecke_luecken(zeilen, 25, leere_felder=())
    assert [z["frame"] for z in ergebnis] == [10, 11, 12]
    gehalten = [z for z in ergebnis if z["ueberbrueckt"]]
    assert [z["frame"] for z in gehalten] == [11]
    assert "konfidenz" not in gehalten[0]
    assert gehalten[0]["x_m"] == 20.0


def test_ueberbruecke_luecken_default_leert_die_konfidenz():
    """Der Default haelt Story 8.12 unveraendert: die gehaltene Box traegt keine
    Konfidenz, weil in diesem Frame nichts gemessen wurde (AR-11)."""
    zeilen = [{"frame": f, "track_id": 1, "konfidenz": 0.9} for f in (10, 12)]
    gehalten = [z for z in main._ueberbruecke_luecken(zeilen, 25) if z["ueberbrueckt"]]
    assert [z["konfidenz"] for z in gehalten] == [None]
