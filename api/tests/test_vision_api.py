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
from squadvector_core.userstore import UserStoreError, connect_for_api, list_cv_analysen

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

# track_id 2 traegt null-Geschwindigkeiten (zu wenige Positionen, AR-11).
# Team-Spalte traegt die realen Cluster-Ids "a"/"b" wie die Pipeline sie schreibt
# (tracking.py), nicht Anzeige-Labels. Track 1 Schnittgeschwindigkeit 6.3 bewusst
# ungleich der Sprint-Schwelle 5.5, damit Schwelle und Messwert im Test nicht kollidieren.
_TRACK_ZEILEN = [
    (1, "spieler", "a", 520, 1234.5, 6.3, 9.1, 12, 3, 0.42),
    (2, "spieler", "b", 480, 1100.0, None, None, 0, 1, 0.40),
    (3, "ball", None, 90, None, None, None, None, 0, 0.08),
]
# Frame 1 traegt keinen Ball (ball-loser Zeitraum, AR-11).
_POSITIONEN_ZEILEN = [
    (0, 0.0, 1, "spieler", "a", 10.0, 30.0, "rechts"),
    (0, 0.0, 2, "spieler", "b", 90.0, 40.0, "links"),
    (0, 0.0, 3, "ball", None, 52.0, 34.0, None),
    (1, 0.04, 1, "spieler", "a", 12.0, 31.0, "rechts"),
]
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


def _schreibe_echte_ergebnisse(data_dir, analyse_id, *, ohne=(), kaputt=(), team_json=None):
    """Echte Ergebnis-Artefakte eines Voll-Laufs: reale Parquet mit den
    8.3-Spalten plus valide JSON. ``ohne`` entfernt ein Artefakt (Datei weg,
    Store-Zeile bleibt), ``kaputt`` schreibt ungueltige Bytes."""
    verzeichnis = vision.analyse_dir(data_dir, analyse_id)
    for unterordner in (
        vision.TRACKS_DIRNAME,
        vision.CALIBRATION_DIRNAME,
        vision.METRICS_DIRNAME,
        vision.QUALITY_DIRNAME,
    ):
        (verzeichnis / unterordner).mkdir(parents=True, exist_ok=True)
    team = _TEAM_JSON if team_json is None else team_json
    plan = {
        # tracks/guete liest der Endpoint nie, nur die Existenz zaehlt fuer
        # tracking_fertig — Platzhalter genuegt.
        "tracks": (vision.TRACKS_DIRNAME, vision.TRACKS_FILENAME, "platzhalter"),
        "positionen": (vision.CALIBRATION_DIRNAME, vision.POSITIONEN_FILENAME, "positionen"),
        "track_kennzahlen": (
            vision.METRICS_DIRNAME,
            vision.TRACK_KENNZAHLEN_FILENAME,
            "track_kennzahlen",
        ),
        "team_kennzahlen": (vision.METRICS_DIRNAME, vision.TEAM_KENNZAHLEN_FILENAME, "team"),
        "guete": (vision.QUALITY_DIRNAME, vision.GUETE_FILENAME, "platzhalter_json"),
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
            _parquet_schreiben(pfad, _POSITIONEN_DDL, _POSITIONEN_ZEILEN)
        elif art == "track_kennzahlen":
            _parquet_schreiben(pfad, _TRACK_KENNZAHLEN_DDL, _TRACK_ZEILEN)
        elif art == "team":
            pfad.write_text(json.dumps(team), encoding="utf-8")
        elif art == "platzhalter_json":
            pfad.write_text(json.dumps({"track_abdeckung_gesamt": 0.3}), encoding="utf-8")
        else:
            pfad.write_bytes(b"PAR1")
    (verzeichnis / vision.MANIFEST_FILENAME).write_text(
        json.dumps({"schema_version": 1, "analyse_id": analyse_id}), encoding="utf-8"
    )


def _echt_fertig(data_dir, *, team_json=None) -> str:
    """Analyse ueber einen Voll-Lauf mit echten Artefakten nach tracking_fertig."""
    analyse_id = _bestandene_analyse(data_dir)
    assert _starte_lauf(analyse_id, kandidat="a").status_code == 200
    job_id = _zeile(data_dir, analyse_id).tracking_job_id
    _schreibe_jobstatus(data_dir, job_id, "cv-tracking", state="succeeded", message="fertig")
    _schreibe_echte_ergebnisse(data_dir, analyse_id, team_json=team_json)
    zustand = client.get(f"/api/vision/analyses/{analyse_id}").json()["data"]["zustand"]
    assert zustand == "tracking_fertig"
    return analyse_id


def test_ergebnis_fertige_analyse_liefert_drei_data_slots(
    isolated_data_dir, kein_ffprobe_bedarf
):
    analyse_id = _echt_fertig(isolated_data_dir)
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
    isolated_data_dir, kein_ffprobe_bedarf
):
    """AR-11: null bleibt null, nie 0. Team ohne erkannten Ball plus Track ohne
    ableitbare Geschwindigkeit."""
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
    analyse_id = _echt_fertig(isolated_data_dir, team_json=team_json)
    daten = client.get(f"/api/vision/analyses/{analyse_id}/ergebnis").json()["data"]

    team = daten["team"]["data"]
    assert team["hinweis"]
    assert team["teams"][0]["ballbesitz_anteil"] is None
    assert team["teams"][0]["paesse"] is None

    tracks = {t["track_id"]: t for t in daten["kennzahlen"]["data"]["tracks"]}
    assert tracks[2]["geschwindigkeit_schnitt_m_s"] is None
    assert tracks[2]["geschwindigkeit_spitze_m_s"] is None


def test_ergebnis_meta_traegt_die_sprint_schwelle(isolated_data_dir, kein_ffprobe_bedarf):
    analyse_id = _echt_fertig(isolated_data_dir)
    meta = client.get(f"/api/vision/analyses/{analyse_id}/ergebnis").json()["meta"]
    # 5.5 ist der eingefrorene Config-Default (vision.aggregation), hier nur als
    # Schwelle geprueft — kein Track-Messwert traegt denselben Wert (siehe _TRACK_ZEILEN).
    assert meta["parameters"]["aggregation"]["sprint_min_geschwindigkeit_m_s"] == 5.5
