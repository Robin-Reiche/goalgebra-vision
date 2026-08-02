"""Formatspanne (Story 8.14): die reinen Auswertungen und der Klipp-Pfad.

Kein echtes Videomaterial und kein echtes Modell: die vier GT-freien Groessen
werden an handgerechneten Beispielen geprueft, der Klipp-Pfad an einem mit
``cv2.VideoWriter`` erzeugten Mini-Video plus einer Attrappe des Detektors.
Die 20 Panorama-Dateien sind zusammen rund 80 GB gross und keine Test-Fixture,
die Modellguete misst allein das Auswahl-Gate gegen echtes Material.
"""

import json

import cv2
import numpy as np
import pytest

from squadvector_pipeline.vision import formatspanne as fs
from squadvector_pipeline.vision.tracking import KLASSE_BALL, KLASSE_SPIELER

from test_vision_preflight import vision_config  # noqa: E402

BREITE, HOEHE = 320, 180
FPS = 25.0


# --- Venue und Auswahl -------------------------------------------------------


@pytest.mark.parametrize(
    ("dateiname", "erwartet"),
    [
        ("117092_panorama_1st_half-005.mp4", "117092"),
        ("117092_panorama_2nd_half-010.mp4", "117092"),
        ("/pfad/zu/128058_panorama_1st_half-002.mp4", "128058"),
        # Ohne Unterstrich ist der ganze Name das Venue: eine fremde Datei
        # faellt so nicht still mit einer anderen zusammen.
        ("spiel.mp4", "spiel.mp4"),
        # Ein fuehrender Unterstrich ergaebe einen leeren Stamm. Zwei solche
        # Dateien fielen dann zu einem Pseudo-Venue zusammen, und der Deckel
        # je Venue maesse nur die erste.
        ("_export_a.mp4", "_export_a.mp4"),
        ("_export_b.mp4", "_export_b.mp4"),
    ],
)
def test_venue_ist_der_stamm_bis_zum_ersten_unterstrich(dateiname, erwartet):
    assert fs.venue(dateiname) == erwartet


def _eintrag(datei, breite=4096, hoehe=1080, status="lesbar"):
    return {
        "datei": datei,
        "pfad": f"/material/{datei}",
        "venue": fs.venue(datei),
        "breite": breite,
        "hoehe": hoehe,
        "format": f"{breite}x{hoehe}",
        "fps": FPS,
        "frames": 67500,
        "dauer_s": 2700.0,
        "status": status,
        "grund": None,
    }


def _inventur_wie_im_repo():
    """Die reale Materiallage: 14x 4096x1080, 2x 4096x1084, 2x 3840x1504, 2x 3840x1906."""
    eintraege = []
    for venue in ("117093", "118575", "118576", "118577", "118578", "128057", "128058"):
        for halbzeit in ("1st", "2nd"):
            eintraege.append(_eintrag(f"{venue}_panorama_{halbzeit}_half.mp4"))
    for venue, masse in (("132877", (4096, 1084)), ("132831", (3840, 1504)), ("117092", (3840, 1906))):
        for halbzeit in ("1st", "2nd"):
            eintraege.append(
                _eintrag(f"{venue}_panorama_{halbzeit}_half.mp4", *masse)
            )
    return eintraege


def test_waehle_klippe_nimmt_hoechstens_einen_klipp_je_venue():
    """Zwei Halbzeiten desselben Spiels sind dieselbe Kamera und dasselbe Licht."""
    gewaehlt = fs.waehle_klippe(_inventur_wie_im_repo(), 7)
    venues = [k["venue"] for k in gewaehlt]
    assert len(venues) == len(set(venues))
    assert len(gewaehlt) == 10


def test_waehle_klippe_deckelt_je_format():
    """Der Deckel begrenzt die Gesamtlaufzeit, er wirkt je Format und nicht global."""
    gewaehlt = fs.waehle_klippe(_inventur_wie_im_repo(), 2)
    je_format = {}
    for klipp in gewaehlt:
        je_format[klipp["format"]] = je_format.get(klipp["format"], 0) + 1
    assert je_format == {"4096x1080": 2, "4096x1084": 1, "3840x1504": 1, "3840x1906": 1}


def test_waehle_klippe_ist_deterministisch_und_sortiert_nach_dateiname():
    """Dieselbe Inventur in anderer Reihenfolge liefert dieselbe Auswahl."""
    inventur = _inventur_wie_im_repo()
    vorwaerts = [k["datei"] for k in fs.waehle_klippe(inventur, 7)]
    rueckwaerts = [k["datei"] for k in fs.waehle_klippe(list(reversed(inventur)), 7)]
    assert vorwaerts == rueckwaerts
    # Je Venue faellt die Wahl auf die alphabetisch erste Datei, hier auf die
    # erste Halbzeit. Ohne feste Sortierung haengt die Auswahl an der
    # Reihenfolge, in der das Dateisystem liefert.
    assert all("1st" in name for name in vorwaerts)


def test_waehle_klippe_laesst_nicht_lesbare_dateien_raus():
    """Eine defekte Datei steht in der Inventur, gemessen wird an ihr nichts."""
    inventur = [
        _eintrag("117093_panorama_1st_half.mp4", status="nicht lesbar"),
        _eintrag("117093_panorama_2nd_half.mp4"),
    ]
    gewaehlt = fs.waehle_klippe(inventur, 7)
    assert [k["datei"] for k in gewaehlt] == ["117093_panorama_2nd_half.mp4"]


def test_waehle_klippe_liefert_fuer_ein_format_mit_einem_venue_genau_einen_klipp():
    """3840x1504 traegt zwei Dateien und ein Venue: ein Klipp, nicht zwei."""
    inventur = [e for e in _inventur_wie_im_repo() if e["format"] == "3840x1504"]
    assert len(inventur) == 2
    assert len(fs.waehle_klippe(inventur, 7)) == 1


# --- Die vier GT-freien Groessen ---------------------------------------------


def test_gt_freie_kennzahlen_an_einem_handgerechneten_beispiel():
    """Zwei Tracks, eine Luecke von einem Frame, alles von Hand nachgezaehlt.

    Track 1 ist in den Frames 0, 1, 2, 4, 5 sichtbar, Track 2 in 0 bis 4.
    Roh (ohne Ueberbrueckung) hat Track 1 die Abschnitte 3 und 2, Track 2 den
    Abschnitt 5. Der Median dieser drei Laengen ist 3 Frames. Boxen je Frame
    sind 2, 2, 2, 1, 2, 1, im Median also 2. Beim Uebergang 2 -> 3 faellt
    Track 1 weg, bei 3 -> 4 kommt er wieder, bei 4 -> 5 faellt Track 2 weg:
    3 Wechsel gegen 2+2+2+1+2 = 9 sichtbare Boxen in den ersten fuenf Frames.
    """
    paare = [(f, 1) for f in (0, 1, 2, 4, 5)] + [(f, 2) for f in (0, 1, 2, 3, 4)]
    werte = fs.gt_freie_kennzahlen(paare, 10.0, 22, 0, 0.5)
    assert werte["tracks"] == 2
    assert werte["abschnitte"] == 3
    assert werte["boxen_je_frame_median"] == 2.0
    assert werte["sichtbarkeit_median_frames"] == 3.0
    assert werte["sichtbarkeit_median_s"] == 0.3
    # Zwei der drei Abschnitte (3 und 2 Frames) liegen unter 0,5 s mal 10 fps,
    # also unter 5 Frames; der Abschnitt mit 5 Frames nicht.
    assert werte["anteil_abschnitte_unter_kurz"] == round(2 / 3, 4)
    assert werte["flackern_je_frame"] == round(3 / 9, 4)


def test_gt_freie_kennzahlen_ueberbrueckt_nur_innerhalb_eines_tracks():
    """Die Luecke von Track 1 schliesst sich, Track 2 bekommt nichts geschenkt.

    Eine gehaltene Box behauptet, dass derselbe Spieler noch da ist, nicht
    dass ein neuer erkannt wurde.
    """
    paare = [(f, 1) for f in (0, 1, 2, 4, 5)] + [(f, 2) for f in (0, 1, 2, 3, 4)]
    werte = fs.gt_freie_kennzahlen(paare, 10.0, 22, 1, 0.5)
    # Track 1 ist jetzt lueckenlos von 0 bis 5: ein Abschnitt statt zwei.
    assert werte["abschnitte"] == 2
    assert werte["sichtbarkeit_median_frames"] == 5.5
    assert werte["boxen_je_frame_median"] == 2.0
    # Uebrig bleibt der Wechsel beim Uebergang 4 -> 5, an dem Track 2 endet.
    assert werte["flackern_je_frame"] < 0.334


def test_gt_freie_kennzahlen_liefert_fuer_einen_track_ohne_luecke_genau_einen_abschnitt():
    paare = [(f, 7) for f in range(10)]
    werte = fs.gt_freie_kennzahlen(paare, 25.0, 22, 0, 0.5)
    assert werte["abschnitte"] == 1
    assert werte["sichtbarkeit_median_frames"] == 10.0
    assert werte["flackern_je_frame"] == 0.0


def test_gt_freie_kennzahlen_liefert_bei_leerer_eingabe_null_statt_null_komma_null():
    """Ohne einen einzigen Track ist ein Median nicht 0, er ist nicht definiert (AR-11)."""
    werte = fs.gt_freie_kennzahlen([], 25.0, 22, 0, 0.5)
    assert werte["tracks"] == 0
    assert werte["boxen_je_frame_median"] is None
    assert werte["sichtbarkeit_median_frames"] is None
    assert werte["sichtbarkeit_median_s"] is None
    assert werte["anteil_abschnitte_unter_kurz"] is None
    assert werte["flackern_je_frame"] is None


def test_kennzahlen_am_klipp_meldet_gemessene_null_boxen_ohne_detektion():
    """Gelesene Frames ohne Spieler-Box sind eine gemessene 0 bei den Boxen.

    Sichtbarkeitsdauer und Flackern bleiben null: sie sind ohne einen
    einzigen Track nicht definiert (I/O-Matrix, Zeile "Klipp ohne
    Spieler-Detektion").
    """
    werte = fs._kennzahlen_am_klipp(
        [],
        fps=25.0,
        config=vision_config(),
        halte_frames=0,
        frames_gelesen=100,
        detektionen=0,
    )
    assert werte["boxen_je_frame_median"] == 0.0
    assert werte["sichtbarkeit_median_s"] is None
    assert werte["flackern_je_frame"] is None


def test_kennzahlen_am_klipp_meldet_keine_null_boxen_bei_detektionen_ohne_track():
    """Boxen ja, kein bestaetigter Track: dann ist die 0 falsch.

    Eine 0 stuende neben ``spieler_detektionen: 50``, und zwei Zahlen
    desselben Berichts widerspraechen sich. Alle vier Groessen bleiben null,
    die Detektionszahl daneben beschreibt den Klipp.
    """
    werte = fs._kennzahlen_am_klipp(
        [],
        fps=25.0,
        config=vision_config(),
        halte_frames=0,
        frames_gelesen=100,
        detektionen=50,
    )
    assert werte["boxen_je_frame_median"] is None
    assert werte["sichtbarkeit_median_s"] is None
    assert werte["flackern_je_frame"] is None


def _overlay_flackern_rechnung(roh, fps, halten, kurz_s, erwartete):
    """Die Rechnung aus ``overlay_flackern.py`` Z. 48 bis 97, Zeile fuer Zeile.

    Die Gegenprobe der Story: dieselbe Eingabe durch die Rechnung, die den
    veroeffentlichten Overlay-Befund erzeugt hat. Weicht ``gt_freie_kennzahlen``
    je von ihr ab, ist die Formatspanne eine zweite Skala statt eines
    Vergleichs, und dieser Test faellt.

    Uebernommen sind die Schleifen und die Rundungen unveraendert. NICHT
    uebernommen sind zwei Schluesselnamen: das Original schreibt
    ``erwartete_spieler`` und ``anteil_abschnitte_unter_halbe_sekunde``, hier
    stehen die Namen des Berichts (``erwartete_personen`` und
    ``anteil_abschnitte_unter_kurz``, weil die Schwelle aus der Config kommt
    und nicht fest bei 0,5 s liegt). Verglichen werden Zahlen, nicht Namen.
    """
    je_frame: dict[int, set] = {}
    for tid, frames in roh.items():
        sichtbar = set(frames)
        for a, b in zip(frames, frames[1:]):
            if 1 < b - a <= halten + 1:
                sichtbar.update(range(a + 1, b))
        for f in sichtbar:
            je_frame.setdefault(f, set()).add(tid)

    folge = sorted(je_frame)
    neu = weg = sichtbar_gesamt = 0
    for a, b in zip(folge, folge[1:]):
        neu += len(je_frame[b] - je_frame[a])
        weg += len(je_frame[a] - je_frame[b])
        sichtbar_gesamt += len(je_frame[a])

    abschnitte = []
    for tid in roh:
        frames = sorted(f for f in je_frame if tid in je_frame[f])
        if not frames:
            continue
        laenge = 1
        for a, b in zip(frames, frames[1:]):
            if b == a + 1:
                laenge += 1
            else:
                abschnitte.append(laenge)
                laenge = 1
        abschnitte.append(laenge)

    a = np.array(abschnitte)
    boxen = np.array([len(v) for v in je_frame.values()])
    return {
        "halte_fenster_frames": halten,
        "halte_fenster_s": round(halten / fps, 2),
        "boxen_je_frame_median": float(np.median(boxen)),
        "erwartete_personen": erwartete,
        "sichtbarkeit_median_frames": float(np.median(a)),
        "sichtbarkeit_median_s": round(float(np.median(a)) / fps, 2),
        "anteil_abschnitte_unter_kurz": round(float((a < kurz_s * fps).mean()), 4),
        "flackern_je_frame": round((neu + weg) / max(sichtbar_gesamt, 1), 4),
    }


@pytest.mark.parametrize("halten", [0, 5, 12, 25, 50])
def test_gegenprobe_gegen_die_rechnung_aus_overlay_flackern(halten):
    """Beide Rechnungen liefern auf derselben Eingabe dieselben vier Zahlen.

    Ohne diese Gleichheit waeren die Zahlen dieser Sonde nicht gegen den
    veroeffentlichten Overlay-Befund (configs/domain.yaml, Tabelle unter
    vision.overlay) zu halten, und die Formatspanne waere kein Vergleich.
    """
    rng = np.random.default_rng(20260801)
    roh = {}
    paare = []
    for tid in range(1, 15):
        frames = sorted(set(int(f) for f in rng.integers(0, 200, size=60)))
        roh[tid] = frames
        paare += [(f, tid) for f in frames]
    erwartet = _overlay_flackern_rechnung(roh, 25.0, halten, 0.5, 22)
    gemessen = fs.gt_freie_kennzahlen(paare, 25.0, 22, halten, 0.5)
    for schluessel, wert in erwartet.items():
        assert gemessen[schluessel] == pytest.approx(wert), schluessel


def test_flackern_ist_null_ohne_einen_einzigen_frameuebergang():
    """Die einzige bewusste Abweichung von ``overlay_flackern.py``.

    Liegt die ganze Sichtbarkeit in EINEM Frame, gibt es keinen Uebergang, an
    dem etwas ein- oder ausblenden koennte. Das Original rechnet
    ``(neu + weg) / max(sichtbar_gesamt, 1)`` und liefert eine 0, die sich wie
    vollkommene Stabilitaet liest. Hier ist der Wert null.
    """
    paare = [(7, 1), (7, 2)]
    gemessen = fs.gt_freie_kennzahlen(paare, 25.0, 22, 0, 0.5)
    assert gemessen["flackern_je_frame"] is None
    # Die uebrigen drei Groessen sind in diesem Fall messbar und bleiben es.
    assert gemessen["boxen_je_frame_median"] == 2.0
    assert gemessen["sichtbarkeit_median_frames"] == 1.0
    # Gegenprobe: das Original liefert hier die irrefuehrende 0.
    assert _overlay_flackern_rechnung({1: [7], 2: [7]}, 25.0, 0, 0.5, 22)[
        "flackern_je_frame"
    ] == 0.0


# --- Inventur und Klipp-Pfad ohne echtes Modell ------------------------------


def _schreibe_video(pfad, frames: int, breite: int = BREITE, hoehe: int = HOEHE):
    writer = cv2.VideoWriter(
        str(pfad), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (breite, hoehe)
    )
    if not writer.isOpened():
        pytest.skip("Kein mp4v-Encoder verfuegbar")
    try:
        # Rasen-Gruen, damit der Feld-Akteur-Filter die Attrappen-Boxen haelt.
        frame = np.full((hoehe, breite, 3), (60, 160, 60), dtype=np.uint8)
        for _ in range(frames):
            writer.write(frame)
    finally:
        writer.release()


class _AttrappenDetektor:
    """Liefert je Frame feste Boxen, ohne ein Modell zu laden.

    Ein 200-MB-Gewicht gehoert in keine Test-Suite. Geprueft wird hier die
    Mechanik des Klipps (Startframe, Framezahl, Rasen-Filter, Tracking,
    Kennzahlen), nicht die Erkennungsguete.
    """

    def __init__(self, boxen_je_frame: int, mit_ball: bool = False):
        self._anzahl = boxen_je_frame
        self._mit_ball = mit_ball

    def detektiere(self, frames):
        gefunden = []
        for _ in frames:
            boxen = [
                (10.0 + 30 * i, 20.0, 30.0 + 30 * i, 80.0, 0.9, KLASSE_SPIELER)
                for i in range(self._anzahl)
            ]
            if self._mit_ball:
                boxen.append((150.0, 90.0, 158.0, 98.0, 0.8, KLASSE_BALL))
            gefunden.append(boxen)
        return gefunden


def _lauf(tmp_path, monkeypatch, detektor, **kwargs):
    """Faehrt ``run_formatspanne`` mit einer Detektor-Attrappe."""
    from squadvector_pipeline.vision import tracking

    monkeypatch.setattr(
        tracking, "_lade_detektor", lambda *args, **kw: detektor
    )
    return fs.run_formatspanne(
        vision_config(),
        verzeichnis=tmp_path / "material",
        ausgabe=tmp_path / "bericht" / "formatspanne",
        data_dir=tmp_path / "data",
        **kwargs,
    )


def _lies(tmp_path):
    return json.loads(
        (tmp_path / "bericht" / "formatspanne.json").read_text(encoding="utf-8")
    )


def test_lauf_misst_einen_klipp_und_schreibt_beide_artefakte(tmp_path, monkeypatch):
    """Der Normalfall: ein lesbares Video, ein Klipp, ein Paar Artefakte, Exit 0.

    Das Ausgabe-Verzeichnis existiert vorher nicht: es wird angelegt.
    """
    material = tmp_path / "material"
    material.mkdir()
    _schreibe_video(material / "117093_panorama_1st_half.mp4", 40)
    code = _lauf(tmp_path, monkeypatch, _AttrappenDetektor(3, mit_ball=True), klipp_s=1.0)
    assert code == 0
    bericht = _lies(tmp_path)
    assert (tmp_path / "bericht" / "formatspanne.md").is_file()
    assert len(bericht["klippe"]) == 1
    klipp = bericht["klippe"][0]
    assert klipp["frames_gelesen"] == 25
    assert klipp["spieler_detektionen"] == 75
    # Der Ball taucht in keiner der vier Groessen auf: er wird nicht getrackt.
    assert klipp["roh"]["tracks"] == 3
    assert klipp["roh"]["boxen_je_frame_median"] == 3.0
    assert bericht["hinweis_kein_recall"].startswith("Keine Zahl dieses Berichts")
    assert bericht["messlauf"] is True
    assert bericht["klipp_s_config"] == 30.0
    assert bericht["klipp_s_wirksam"] == 1.0
    # Die Kennzeichnung steht auch im Markdown und nicht nur im JSON: der
    # Bericht ist die Abgabe, und ein Messlauf misst eine andere Klipp-Laenge.
    markdown = (tmp_path / "bericht" / "formatspanne.md").read_text(encoding="utf-8")
    assert "**Messlauf**" in markdown
    assert "1,0 s wirksam, 30,0 s in der Config" in markdown


def test_lauf_ohne_override_ist_kein_messlauf(tmp_path, monkeypatch):
    """Ohne --klipp-s ist der Config-Wert wirksam und der Lauf kein Messlauf."""
    material = tmp_path / "material"
    material.mkdir()
    _schreibe_video(material / "117093_panorama_1st_half.mp4", 12)
    assert _lauf(tmp_path, monkeypatch, _AttrappenDetektor(2)) == 0
    bericht = _lies(tmp_path)
    assert bericht["messlauf"] is False
    assert bericht["klipp_s_wirksam"] == bericht["klipp_s_config"] == 30.0


def test_kurzes_video_nennt_angeforderte_und_gelesene_framezahl(tmp_path, monkeypatch):
    """Video kuerzer als Startzeit plus Klipplaenge: kein Fehler, beide Zahlen im Artefakt."""
    material = tmp_path / "material"
    material.mkdir()
    _schreibe_video(material / "117093_panorama_1st_half.mp4", 12)
    assert _lauf(tmp_path, monkeypatch, _AttrappenDetektor(2), klipp_s=2.0) == 0
    klipp = _lies(tmp_path)["klippe"][0]
    # start_s ist 600 s, das Video traegt 12 Frames: der Klipp beginnt vorn.
    assert klipp["start_frame_angefordert"] == 15000
    assert klipp["start_frame_gemeldet"] == 0
    assert klipp["frames_angefordert"] == 50
    assert klipp["frames_gelesen"] == 12
    assert "kuerzer als die Startzeit" in klipp["hinweis"]


def test_nicht_lesbare_datei_steht_mit_grund_in_der_inventur(tmp_path, monkeypatch):
    """Eine defekte mp4 bricht den Lauf nicht ab, die uebrigen werden gemessen."""
    material = tmp_path / "material"
    material.mkdir()
    _schreibe_video(material / "117093_panorama_1st_half.mp4", 12)
    (material / "118575_panorama_1st_half.mp4").write_bytes(b"kein video")
    assert _lauf(tmp_path, monkeypatch, _AttrappenDetektor(2), klipp_s=0.4) == 0
    bericht = _lies(tmp_path)
    kaputt = [e for e in bericht["inventur"] if e["datei"].startswith("118575")][0]
    assert kaputt["status"] == "nicht lesbar"
    assert "nicht als Video oeffnen" in kaputt["grund"]
    assert bericht["dateien_gesamt"] == 2
    assert bericht["dateien_lesbar"] == 1
    assert bericht["dateien_nicht_lesbar"] == 1
    assert len(bericht["klippe"]) == 1
    # Ihr Format ist unbekannt: sie darf keinen Pseudo-Eimer in der
    # Abdeckungstabelle bilden und nicht in die Zahl der Formate laufen.
    assert [e["format"] for e in bericht["formate"]] == ["320x180"]
    markdown = (tmp_path / "bericht" / "formatspanne.md").read_text(encoding="utf-8")
    assert "unbekannt" not in markdown.split("## Inventur")[0]
    assert "1 nicht lesbar" in markdown


def test_ohne_lesbares_material_endet_der_lauf_mit_exit_2(tmp_path, monkeypatch, capsys):
    """Kein einziger Klipp messbar: kein Artefakt, deutscher Grund auf stderr."""
    material = tmp_path / "material"
    material.mkdir()
    (material / "117093_panorama_1st_half.mp4").write_bytes(b"kein video")
    assert _lauf(tmp_path, monkeypatch, _AttrappenDetektor(2)) == 2
    assert "keine lesbare Videodatei" in capsys.readouterr().err
    assert not (tmp_path / "bericht" / "formatspanne.json").exists()


def test_klipp_ohne_spieler_detektion_traegt_null_und_einen_grund(tmp_path, monkeypatch):
    """Der Detektor findet nichts: Boxen 0, Sichtbarkeit und Flackern null, Exit 0."""
    material = tmp_path / "material"
    material.mkdir()
    _schreibe_video(material / "117093_panorama_1st_half.mp4", 12)
    assert _lauf(tmp_path, monkeypatch, _AttrappenDetektor(0), klipp_s=0.4) == 0
    klipp = _lies(tmp_path)["klippe"][0]
    assert klipp["spieler_detektionen"] == 0
    assert klipp["frames_ohne_spieler"] == klipp["frames_gelesen"]
    assert klipp["roh"]["boxen_je_frame_median"] == 0
    assert klipp["roh"]["sichtbarkeit_median_s"] is None
    assert klipp["roh"]["flackern_je_frame"] is None
    assert "keine einzige Spieler-Box" in klipp["grund"]


def test_bericht_nennt_je_format_dateien_venues_und_gemessene_klippe(tmp_path, monkeypatch):
    """Der Abdeckungsgrad muss sichtbar sein und nicht behauptet werden."""
    material = tmp_path / "material"
    material.mkdir()
    _schreibe_video(material / "117093_panorama_1st_half.mp4", 8)
    _schreibe_video(material / "117093_panorama_2nd_half.mp4", 8)
    _schreibe_video(material / "132831_panorama_1st_half.mp4", 8, breite=160, hoehe=90)
    assert _lauf(tmp_path, monkeypatch, _AttrappenDetektor(2), klipp_s=0.2) == 0
    bericht = _lies(tmp_path)
    formate = {e["format"]: e for e in bericht["formate"]}
    assert formate["320x180"]["dateien"] == 2
    assert formate["320x180"]["venues"] == 1
    assert formate["320x180"]["klippe_gemessen"] == 1
    assert formate["160x90"]["klippe_gemessen"] == 1
    markdown = (tmp_path / "bericht" / "formatspanne.md").read_text(encoding="utf-8")
    assert "## Abdeckung je Format" in markdown
    assert "## Was diese Zahlen nicht sind" in markdown
    # Der Hinweis steht in der Markdown-Datei und nicht nur im JSON: der
    # Leser sieht die Markdown-Datei, und dort darf keine Kennzahl ohne
    # ihre Grenze stehen.
    assert "ist ein Recall und keine eine Praezision" in markdown


def test_artefakt_traegt_laufzeit_hardware_und_parameterstand(tmp_path, monkeypatch):
    """AC-3: Laufzeit gesamt und je Klipp, Hardware-Block, voller Parameterstand."""
    material = tmp_path / "material"
    material.mkdir()
    _schreibe_video(material / "117093_panorama_1st_half.mp4", 8)
    assert _lauf(tmp_path, monkeypatch, _AttrappenDetektor(2), klipp_s=0.2) == 0
    bericht = _lies(tmp_path)
    assert bericht["laufzeit_s"] > 0
    assert bericht["klippe"][0]["laufzeit_s"] > 0
    assert set(bericht["hardware"]) == {"cpu", "kerne", "gpu", "geraet"}
    parameter = bericht["parameter"]
    assert set(parameter["formatspanne"]) == {
        "start_s",
        "klipp_s",
        "kurz_abschnitt_s",
        "klippe_je_format",
    }
    assert parameter["tracking"]["kachelung"]["spalten"] == 3
    # Beide Schluessel tragen ihre Config-Namen, damit sich der Parameterstand
    # Schluessel fuer Schluessel gegen configs/domain.yaml halten laesst.
    assert parameter["tracking"]["praezision"] == "fp16"
    assert parameter["tracking"]["frame_schritt"] == 1
    assert parameter["qualitaet"]["erwartete_personen"] == 22
    assert parameter["overlay"]["halte_fenster_s"] == 1.0
    # Die Test-Config setzt kein ``gewaehlt``: dann gilt der erste
    # Kandidat, und das Artefakt nennt genau den, mit dem gemessen wurde.
    assert parameter["detektor"]["kandidat"] == "a"
    assert parameter["detektor"]["tracker"] == "bytetrack"


def test_artefakt_traegt_keine_recall_oder_praezisions_zahl(tmp_path, monkeypatch):
    """Im Artefakt steht keine Guete-Zahl, nur der Hinweis und ein Parameter.

    Zwei Treffer sind zugelassen und beide sind keine Kennzahl: der
    Hinweis-Schluessel selbst und ``tracking.praezision``, die Rechen-
    Genauigkeit der Gewichte aus configs/domain.yaml. Der Parameterstand
    traegt die Config-Namen, damit er sich Schluessel fuer Schluessel gegen die
    Config halten laesst; eine Umbenennung, nur damit ein Grep glatt durchgeht,
    biegt die Pruefregel um den Bericht herum.
    """
    material = tmp_path / "material"
    material.mkdir()
    _schreibe_video(material / "117093_panorama_1st_half.mp4", 8)
    assert _lauf(tmp_path, monkeypatch, _AttrappenDetektor(2), klipp_s=0.2) == 0
    roh = (tmp_path / "bericht" / "formatspanne.json").read_text(encoding="utf-8")
    treffer = [
        zeile.strip()
        for zeile in roh.splitlines()
        if any(wort in zeile for wort in ("recall", "praezision", "precision"))
    ]
    assert any(zeile.startswith('"hinweis_kein_recall"') for zeile in treffer)
    assert all(
        zeile.startswith('"hinweis_kein_recall"') or zeile.startswith('"praezision"')
        for zeile in treffer
    ), treffer


class _LeererContainer:
    """Laesst sich oeffnen, meldet eine Position und liefert kein Bild.

    Mit einer echten Datei ist der Fall hier nicht herstellbar: OpenCV
    begrenzt ein Positionieren hinter das Dateiende und liest danach vom
    Anfang (nachgemessen an einem 12-Frame-Video mit angeforderten Frame
    15.000). Genau deshalb ist ``start_frame_gemeldet`` gemeldet und nicht
    bestaetigt. Der Zweig muss trotzdem tragen: ein Container, dessen
    Framezahl zu hoch steht, ist bei fremdem Material zu erwarten.
    """

    def isOpened(self):
        return True

    def set(self, *args):
        return True

    def get(self, *args):
        return 250.0

    def read(self):
        return False, None

    def release(self):
        return None


class _Cv2AttrappeOhneBild:
    CAP_PROP_POS_FRAMES = 1

    def VideoCapture(self, pfad):
        return _LeererContainer()


def _eintrag_fuer_klipp(pfad, frames=10000):
    return {
        "datei": pfad.name,
        "pfad": str(pfad),
        "venue": fs.venue(pfad.name),
        "breite": BREITE,
        "hoehe": HOEHE,
        "format": f"{BREITE}x{HOEHE}",
        "fps": FPS,
        "frames": frames,
        "dauer_s": frames / FPS,
        "status": "lesbar",
        "grund": None,
    }


def test_klipp_ohne_lesbaren_frame_traegt_einen_grund(tmp_path):
    """Kein einziges Bild gelesen: eigener Klartext-Grund statt lauter null (A2)."""
    import numpy as np
    import polars as pl
    import supervision as sv

    pfad = tmp_path / "117093_panorama_1st_half.mp4"
    klipp = fs._klipp_messen(
        _eintrag_fuer_klipp(pfad),
        config=vision_config(),
        detektor=_AttrappenDetektor(2),
        tracker_name="bytetrack",
        klipp_s=1.0,
        cv2=_Cv2AttrappeOhneBild(),
        np=np,
        pl=pl,
        sv=sv,
    )
    assert klipp["frames_gelesen"] == 0
    assert "kein einziges Bild lesen" in klipp["grund"]
    assert klipp["roh"]["boxen_je_frame_median"] is None
    assert klipp["start_frame_gemeldet"] == 250
    # Und er zaehlt NICHT als Abdeckung: als "gemessen" gefuehrt liefe er in
    # die Spalte "gemessene Klippe" und in die Kurzfassung ein, also genau in
    # die Zahlen, die den Abdeckungsgrad sichtbar machen sollen (AC-2).
    assert klipp["status"] == "ohne Bild"
    uebersicht = fs._formate_uebersicht(
        [
            {
                "status": "lesbar",
                "format": klipp["format"],
                "breite": klipp["breite"],
                "hoehe": klipp["hoehe"],
                "venue": klipp["venue"],
            }
        ],
        [klipp],
    )
    assert uebersicht[0]["dateien"] == 1
    assert uebersicht[0]["klippe_gemessen"] == 0


def test_klipp_weist_eine_ueberlaufende_klipp_laenge_ab(tmp_path):
    """Endlich, aber riesig: das Produkt mit der Bildrate laeuft ueber (A9).

    ``round(inf)`` wuerde einen OverflowError werfen, und der liefe an den
    except-Klauseln des Laufs vorbei.
    """
    import cv2
    import numpy as np
    import polars as pl
    import supervision as sv

    material = tmp_path / "material"
    material.mkdir()
    pfad = material / "117093_panorama_1st_half.mp4"
    _schreibe_video(pfad, 4)
    with pytest.raises(fs.FormatspanneFehler, match="laeuft ueber"):
        fs._klipp_messen(
            _eintrag_fuer_klipp(pfad, frames=4),
            config=vision_config(),
            detektor=_AttrappenDetektor(2),
            tracker_name="bytetrack",
            klipp_s=1e308,
            cv2=cv2,
            np=np,
            pl=pl,
            sv=sv,
        )


class _KaputterDetektor:
    """Liefert einmal Boxen und faellt danach, wie ein CUDA-OOM im achten Klipp."""

    def __init__(self):
        self._aufrufe = 0

    def detektiere(self, frames):
        self._aufrufe += 1
        if self._aufrufe > 1:
            raise RuntimeError("CUDA out of memory (Attrappe)")
        return [
            [(10.0, 20.0, 30.0, 80.0, 0.9, KLASSE_SPIELER)] for _ in frames
        ]


class _MehrzeiligKaputterDetektor(_AttrappenDetektor):
    """Wie ``_KaputterDetektor``, aber mit einer mehrzeiligen Meldung.

    ``cv2.error`` und CUDA-Meldungen sind regelmaessig mehrzeilig.
    """

    def __init__(self):
        super().__init__(2)
        self._aufrufe = 0

    def detektiere(self, frames):
        self._aufrufe += 1
        if self._aufrufe > 1:
            raise RuntimeError(
                "OpenCV(4.10.0) /io/opencv/modules/core/src/alloc.cpp:73:\n"
                "error: (-4:Insufficient memory)\n"
                "| Failed to allocate 1234 bytes"
            )
        return [[(10.0, 20.0, 30.0, 80.0, 0.9, KLASSE_SPIELER)] for _ in frames]


def test_mehrzeilige_fehlermeldung_bleibt_im_blockquote(tmp_path, monkeypatch):
    """Sonst verlaesst die zweite Zeile das Blockquote der Abgabe.

    Mit einem fuehrenden ``|`` oder ``#`` wird sie dort zur Tabellenzeile oder
    zur Ueberschrift.
    """
    material = tmp_path / "material"
    material.mkdir()
    _schreibe_video(material / "117093_panorama_1st_half.mp4", 8)
    _schreibe_video(material / "118575_panorama_1st_half.mp4", 8)
    assert _lauf(tmp_path, monkeypatch, _MehrzeiligKaputterDetektor(), klipp_s=0.2) == 0
    kaputt = [
        k for k in _lies(tmp_path)["klippe"] if k["status"] == "fehlgeschlagen"
    ][0]
    assert "\n" not in kaputt["grund"]
    assert "Failed to allocate 1234 bytes" in kaputt["grund"]
    markdown = (tmp_path / "bericht" / "formatspanne.md").read_text(encoding="utf-8")
    zeile = next(z for z in markdown.splitlines() if "Failed to allocate" in z)
    assert zeile.startswith("> ")


def test_ein_fehlgeschlagener_klipp_beendet_den_lauf_nicht(tmp_path, monkeypatch):
    """Ein Fehlschlag kostet seinen Klipp, nicht die uebrigen und nicht den Bericht."""
    material = tmp_path / "material"
    material.mkdir()
    _schreibe_video(material / "117093_panorama_1st_half.mp4", 8)
    _schreibe_video(material / "118575_panorama_1st_half.mp4", 8)
    assert _lauf(tmp_path, monkeypatch, _KaputterDetektor(), klipp_s=0.2) == 0
    bericht = _lies(tmp_path)
    zustaende = {k["venue"]: k["status"] for k in bericht["klippe"]}
    assert zustaende == {"117093": "gemessen", "118575": "fehlgeschlagen"}
    kaputt = [k for k in bericht["klippe"] if k["status"] == "fehlgeschlagen"][0]
    assert "nicht zu Ende gemessen" in kaputt["grund"]
    assert "CUDA out of memory" in kaputt["grund"]
    assert kaputt["roh"]["boxen_je_frame_median"] is None
    markdown = (tmp_path / "bericht" / "formatspanne.md").read_text(encoding="utf-8")
    assert "nicht zu Ende gemessen" in markdown
    # Die Abdeckungstabelle zaehlt nur, was wirklich gemessen wurde: sie ist
    # genau die Spalte, die den Abdeckungsgrad sichtbar machen soll.
    eimer = {e["format"]: e for e in bericht["formate"]}
    assert eimer[f"{BREITE}x{HOEHE}"]["dateien"] == 2
    assert eimer[f"{BREITE}x{HOEHE}"]["venues"] == 2
    assert eimer[f"{BREITE}x{HOEHE}"]["klippe_gemessen"] == 1


def _klipp_stub(venue, format_, boxen, *, flackern=0.1, verwurf=0.2, status="gemessen"):
    """Ein Klipp-Eintrag mit den Feldern, die Kurzfassung und Anker lesen."""
    return {
        "venue": venue,
        "format": format_,
        "status": status,
        "frames_gelesen": 750,
        "verworfen_anteil": verwurf,
        "roh": {
            "boxen_je_frame_median": boxen,
            "sichtbarkeit_median_s": 0.28,
            "anteil_abschnitte_unter_kurz": 0.646,
            "flackern_je_frame": flackern,
        },
    }


def test_kurzfassung_nennt_gleichstand_statt_eines_willkuerlichen_siegers():
    """Drei Klippe auf demselben Wert sind kein staerkster Klipp."""
    bericht = {
        "klippe": [
            _klipp_stub("117093", "4096x1080", 24.0),
            _klipp_stub("128058", "4096x1080", 24.0),
            _klipp_stub("132831", "3840x1504", 8.0),
        ],
        "formate": [
            {"format": "4096x1080", "venues": 2},
            {"format": "3840x1504", "venues": 1},
        ],
    }
    text = "\n".join(fs._kurzfassung(bericht))
    assert "117093 (4096x1080), 128058 (4096x1080)" in text
    assert "Gleichstand." in text
    assert "einer je Venue" in text


def test_kurzfassung_verspricht_keine_venue_abdeckung_die_der_lauf_nicht_hat():
    """Schneidet der Deckel je Format Venues ab, nennt die Zeile die echte Zahl."""
    bericht = {
        "klippe": [_klipp_stub("117093", "4096x1080", 24.0)],
        "formate": [{"format": "4096x1080", "venues": 7}],
    }
    text = "\n".join(fs._kurzfassung(bericht))
    assert "einer je Venue" not in text
    assert "aus 1 der 7 vorhandenen Venues" in text
    # Ein einzelner Klipp ist keine Spanne.
    assert "Einziger Klipp mit messbaren Boxen" in text
    assert "Wenigste rohe Boxen je Frame" not in text


def test_kurzfassung_verschweigt_abbrueche_auch_ohne_jede_messbare_groesse():
    """Sind alle Klippe gefallen, steht das da und nicht nur 'nichts messbar'."""
    bericht = {
        "klippe": [
            _klipp_stub("117093", "4096x1080", None, status="fehlgeschlagen"),
            _klipp_stub("118575", "4096x1080", None, status="fehlgeschlagen"),
        ],
        "formate": [{"format": "4096x1080", "venues": 2}],
    }
    text = "\n".join(fs._kurzfassung(bericht))
    assert "Kein Klipp lieferte eine messbare Größe." in text
    assert "2 Klipp(e) wurden nicht zu Ende gemessen" in text


def test_kurzfassung_faellt_kein_urteil_ueber_die_groesste_streuquelle():
    """Der Abschnitt beziffert die Spanne, er ordnet sie nicht ein (Docstring)."""
    bericht = {
        "klippe": [
            _klipp_stub("117093", "4096x1080", 24.0, verwurf=0.014),
            _klipp_stub("132831", "3840x1504", 8.0, verwurf=0.667),
        ],
        "formate": [
            {"format": "4096x1080", "venues": 1},
            {"format": "3840x1504", "venues": 1},
        ],
    }
    text = "\n".join(fs._kurzfassung(bericht))
    assert "größte einzelne Streuquelle" not in text
    assert "65,3 Prozentpunkte Unterschied" in text


def test_anker_absatz_rechnet_seine_zahlen_aus_dem_klipp():
    """Ein fest geschriebener Beispielsatz widerspraeche der Tabelle darueber."""
    bericht = {
        "start_s": 600.0,
        "klipp_s_wirksam": 30.0,
        "parameter": {"formatspanne": {"kurz_abschnitt_s": 0.5}},
        "klippe": [_klipp_stub(fs.ANKER_VENUE, fs.ANKER_FORMAT, 15.0)],
    }
    text = "\n".join(fs._anker(bericht))
    # 0,28 gegen 0,24 s sind rund 17 Prozent.
    assert "0,28 gegen 0,24 s, rund 17 Prozent" in text
    # Auch das Laengen-Verhaeltnis wird gerechnet: 30 s gegen die 15 s des
    # Ankers. Fest eingetragen widerspraeche es jedem Messlauf.
    assert "2,0-fache Klipp-Länge (30,0 gegen 15,0 s)" in text
    bericht["klippe"][0]["roh"]["sichtbarkeit_median_s"] = 1.75
    text = "\n".join(fs._anker(bericht))
    assert "1,75 gegen 0,24 s, rund 629 Prozent" in text
    assert "0,28" not in text


def test_anker_gilt_nur_fuer_das_format_der_veroeffentlichten_werte():
    """Die Anker-Werte sind auf 3840x1906 gemessen, nicht auf dem Venue-Namen.

    Eine gleichnamige Datei in anderer Aufloesung ist ein anderes Messziel.
    Ohne diese Pruefung stellte die Tabelle zwei Formate unter einen Namen.
    """
    bericht = {
        "start_s": 600.0,
        "klipp_s_wirksam": 30.0,
        "parameter": {"formatspanne": {"kurz_abschnitt_s": 0.5}},
        "klippe": [_klipp_stub(fs.ANKER_VENUE, "1920x1080", 15.0)],
    }
    assert fs._anker(bericht) == []


def test_anker_laesst_die_kurz_zeile_bei_abweichender_schwelle_weg():
    """Zwei Schwellen unter einer Beschriftung waeren eine erfundene Abweichung."""
    bericht = {
        "start_s": 600.0,
        "klipp_s_wirksam": 30.0,
        "parameter": {"formatspanne": {"kurz_abschnitt_s": 0.8}},
        "klippe": [_klipp_stub(fs.ANKER_VENUE, fs.ANKER_FORMAT, 15.0)],
    }
    text = "\n".join(fs._anker(bericht))
    assert "Abschnitte unter" not in text
    # Die uebrigen drei Zeilen haengen nicht an der Schwelle und bleiben.
    assert "Boxen je Frame (Median)" in text
    assert "Flackern je Frameübergang" in text


def test_frame_schritt_ungleich_eins_wird_abgewiesen(tmp_path, monkeypatch, capsys):
    """Die Sonde liest jeden Frame; ein ausduennender Voll-Lauf ist eine andere Zeitbasis."""
    import dataclasses

    material = tmp_path / "material"
    material.mkdir()
    _schreibe_video(material / "117093_panorama_1st_half.mp4", 8)
    config = vision_config()
    config = dataclasses.replace(
        config, tracking=dataclasses.replace(config.tracking, frame_schritt=2)
    )
    code = fs.run_formatspanne(
        config,
        verzeichnis=material,
        ausgabe=tmp_path / "bericht" / "formatspanne",
        data_dir=tmp_path / "data",
    )
    assert code == 2
    assert "frame_schritt = 2" in capsys.readouterr().err


def test_absurde_klipp_laenge_ist_ein_aufruffehler_und_kein_leerer_bericht(
    tmp_path, monkeypatch, capsys
):
    """1e308 ist endlich und passiert den Parser, laeuft aber mit der Bildrate ueber."""
    material = tmp_path / "material"
    material.mkdir()
    _schreibe_video(material / "117093_panorama_1st_half.mp4", 8)
    assert _lauf(tmp_path, monkeypatch, _AttrappenDetektor(2), klipp_s=1e308) == 2
    assert "laeuft" in capsys.readouterr().err
    assert not (tmp_path / "bericht" / "formatspanne.md").exists()


def test_leerer_ausgabe_stamm_wird_abgewiesen(tmp_path, capsys):
    """``--ausgabe .`` schriebe eine versteckte ``.md``, das ist kein Pfad (A9)."""
    from pathlib import Path

    code = fs.run_formatspanne(
        vision_config(),
        verzeichnis=tmp_path / "material",
        ausgabe=Path("."),
        data_dir=tmp_path / "data",
    )
    assert code == 2
    assert "kein Dateistamm" in capsys.readouterr().err


def test_nicht_schreibbares_ziel_faellt_vor_dem_modell_laden_auf(tmp_path, monkeypatch, capsys):
    """Die Schreibprobe steht VOR dem Modell-Laden (A10).

    Ohne sie faellt ein nicht schreibbares Ziel erst nach der letzten Messung
    auf, also nach rund 22 Minuten.
    """
    from squadvector_pipeline.vision import tracking

    material = tmp_path / "material"
    material.mkdir()
    _schreibe_video(material / "117093_panorama_1st_half.mp4", 8)
    (tmp_path / "sperre").write_text("keine Datei ist ein Verzeichnis", encoding="utf-8")

    geladen = []

    def fake_laden(*args, **kwargs):
        geladen.append(True)
        return _AttrappenDetektor(2)

    monkeypatch.setattr(tracking, "_lade_detektor", fake_laden)
    code = fs.run_formatspanne(
        vision_config(),
        verzeichnis=material,
        ausgabe=tmp_path / "sperre" / "formatspanne",
        data_dir=tmp_path / "data",
    )
    assert code == 2
    assert "laesst sich nicht schreiben" in capsys.readouterr().err
    assert geladen == [], "das Modell darf vor der Schreibprobe nicht geladen werden"


def test_schreibprobe_prueft_die_beiden_zieldateien_und_nicht_nur_das_verzeichnis(
    tmp_path, monkeypatch, capsys
):
    """Ein schreibgeschuetztes ``<stamm>.md`` faellt sonst erst nach der Messung auf.

    Die Probe im Elternverzeichnis geht daran vorbei: das Verzeichnis ist
    schreibbar, die Zieldatei nicht.
    """
    from squadvector_pipeline.vision import tracking

    material = tmp_path / "material"
    material.mkdir()
    _schreibe_video(material / "117093_panorama_1st_half.mp4", 8)
    ziel = tmp_path / "bericht"
    ziel.mkdir()
    # Ein Verzeichnis an der Stelle der Datei: derselbe Fall wie ein
    # schreibgeschuetztes Ziel und ohne Abhaengigkeit von den Rechten des
    # Testlaufs (als root traegt chmod nicht).
    (ziel / "formatspanne.md").mkdir()

    geladen = []
    monkeypatch.setattr(
        tracking,
        "_lade_detektor",
        lambda *a, **k: geladen.append(True) or _AttrappenDetektor(2),
    )
    code = fs.run_formatspanne(
        vision_config(),
        verzeichnis=material,
        ausgabe=ziel / "formatspanne",
        data_dir=tmp_path / "data",
    )
    assert code == 2
    assert "laesst sich nicht schreiben" in capsys.readouterr().err
    assert geladen == []


def test_nicht_endliche_kurz_schwelle_ist_ein_aufruffehler(
    tmp_path, monkeypatch, capsys
):
    """``.nan`` passiert den gemeinsamen Zahlen-Guard des Loaders (A9).

    Ungeprueft faellt der Anteil kurzer Abschnitte still auf 0 Prozent, und
    danach wirft ``_schreibe`` mit ``allow_nan=False`` nach der letzten
    Messung: Traceback statt Exit 2, und der ganze Lauf ohne Bericht.
    """
    import dataclasses

    material = tmp_path / "material"
    material.mkdir()
    _schreibe_video(material / "117093_panorama_1st_half.mp4", 8)
    config = vision_config()
    config = dataclasses.replace(
        config,
        formatspanne=dataclasses.replace(
            config.formatspanne, kurz_abschnitt_s=float("nan")
        ),
    )
    code = fs.run_formatspanne(
        config,
        verzeichnis=material,
        ausgabe=tmp_path / "bericht" / "formatspanne",
        data_dir=tmp_path / "data",
    )
    assert code == 2
    assert "kurz_abschnitt_s" in capsys.readouterr().err
    assert not (tmp_path / "bericht" / "formatspanne.md").exists()


def test_bericht_traegt_kurzfassung_anker_und_beide_laufzeiten(tmp_path, monkeypatch):
    """Der Bericht ist die Abgabe: er sagt, was er zeigt, und wogegen er steht."""
    material = tmp_path / "material"
    material.mkdir()
    _schreibe_video(material / "117092_panorama_1st_half.mp4", 8)
    _schreibe_video(material / "132831_panorama_1st_half.mp4", 8, breite=160, hoehe=90)
    # Der Anker haengt am Venue UND am Format der veroeffentlichten Werte. Ein
    # echtes 3840x1906-Video im Test kostete Minuten, also traegt die Attrappe
    # hier das Anker-Format.
    monkeypatch.setattr(fs, "ANKER_FORMAT", "320x180")
    assert _lauf(tmp_path, monkeypatch, _AttrappenDetektor(3), klipp_s=0.2) == 0
    markdown = (tmp_path / "bericht" / "formatspanne.md").read_text(encoding="utf-8")
    bericht = _lies(tmp_path)
    # B1: die Kurzfassung steht vor der Messbasis und nennt die Extremwerte.
    assert markdown.index("## Kurzfassung") < markdown.index("## Messbasis")
    # Die Extremwerte tragen den Namen der gemessenen Groesse und keine
    # Rangfolge: "staerkster Klipp" waere das Urteil, das der Bericht
    # ausschliesst.
    assert "Meiste rohe Boxen je Frame" in markdown
    assert "Wenigste rohe Boxen je Frame" in markdown
    assert "Stärkster" not in markdown and "Schwächster" not in markdown
    assert "Der Rasen-Filter verwirft je nach Venue" in markdown
    # B3: der Anker gegen den veroeffentlichten Befund, mit Fundstelle.
    assert fs.ANKER_QUELLE in markdown
    assert "## Anker: 117092" in markdown
    assert "veröffentlicht" in markdown
    # B2: die Bezugsgroesse ist keine Obergrenze, und die Zahl darin kommt aus
    # der Config statt fest im Text zu stehen.
    assert "Bezugsgröße und keine Obergrenze" in markdown
    erwartete = bericht["parameter"]["qualitaet"]["erwartete_personen"]
    assert f"Die {erwartete} sind 2 mal {erwartete // 2} Feldspieler" in markdown
    # Der zweite Bezugspunkt: die Sichtpruefung vom 2026-07-22 hat auf diesen
    # Venues bereits Boxen je Frame genannt. Ohne diesen Abschnitt behauptet
    # der Bericht, dort sei nichts gemessen.
    assert "## Zweiter Bezugspunkt" in markdown
    assert fs.SICHTPRUEFUNG_QUELLE in markdown
    assert "Kein Anker, sondern eine Einordnung" in markdown
    # Verglichen wird nur, was dieselbe Groesse meint.
    assert "Verglichen wird allein **Boxen je Frame**" in markdown
    # B7: beide Laufzeiten samt Differenz. Die Drift-Erklaerung steht nur da,
    # wo es etwas zu erklaeren gibt: in diesem Lauf liegen beide Uhren
    # zusammen, und dann behauptete sie eine Ursache fuer nichts.
    assert "wanduhr_s" in bericht and bericht["wanduhr_s"] > 0
    assert "monotonen Uhr des Prozesses" in markdown
    differenz = bericht["wanduhr_s"] - bericht["laufzeit_s"]
    # Und wo sie steht, behauptet sie keine Ursache: gemessen ist die
    # Differenz nicht, WSL2-Nachfuehrung und Host-Unterbrechung erklaeren sie
    # gleichermassen.
    assert ("zwei plausible Ursachen" in markdown) == (abs(differenz) >= 1.0)
    assert "Uhren-Drift" not in markdown
    # Das Schreiben der Artefakte steckt in keiner der beiden Zahlen.
    assert "bevor der Bericht entsteht" in markdown
    # B6: die Inventur-Zahlen sind Container-Angaben.
    assert "ANGABEN DES CONTAINERS" in markdown
