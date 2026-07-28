"""Ball-Sonde auf den bestehenden Kacheln (Story 8.10): eine Sonde, kein Feature.

Ein klassisches Hintergrundmodell je Kachel laeuft auf genau denselben acht
Kacheln, die der Detektionspfad ohnehin schneidet. Die Geometrie kommt
ausschliesslich ueber ``tracking.kachel_grenzen`` und wird hier kein zweites
Mal gerechnet (AC-1). Der Grund fuer die Kacheln ist bei einem
Hintergrundmodell nicht die Ballgroesse, sondern die Bindung an dieselbe
Geometrie plus die lokale Adaption: ein eigenes Modell je Kachel faengt die
Helligkeitsunterschiede des gestitchten Panoramas auf, statt eine globale
Varianzschwelle ueber zwei bis drei Teilkameras zu legen. Abgetastet wird mit
einer eigenen, reduzierten Bildrate aus ``vision.ball_sonde`` als
Laufzeitschutz.

Ein Mess-Werkzeug wie ``auswahl_gate.py``, ``heuristik_gate.py`` und
``messbasis.py``: kein ``JobRunner``, kein Server, kein Schreiben nach
``data/cv/``. Geschrieben wird ausschliesslich nach ``--ausgabe``, und zwar
genau ein Paar ``<stamm>.md`` und ``<stamm>.json``.

**Exit 0 heisst "Bericht geschrieben", nie "Sonde bestanden".** Die Sonde ist
kein Gate. Findet sie im Material keine Ball-Ground-Truth, ist ihre Guete
``ungemessen`` mit deutschem Grund, und das ist ein ehrliches Ergebnis und
kein Fehlschlag (AR-11). Eine 0,0 als Praezision entsteht hier nie.

Gefiltert wird ausschliesslich ueber Flaeche und Seitenverhaeltnis.
Feld-Polygon und Naehe zu grossen Vordergrund-Komponenten werden BERICHTET und
nie zum Verwerfen benutzt: der Ball im Flug ist ueber dem Boden abgebildet und
liegt dann ausserhalb des Feld-Polygons, am Fuss eines Spielers liegt er in
dessen Blob. Beide Filter entfernten genau die Ballphasen, die Ballbesitz,
Paesse und Schuesse tragen. Der Kommentar ueber dem Rasen-Filter in
``tracking._erkenne`` haelt dieselbe Lektion aus dem eigenen Repo fest.

**Datenschutz:** aus den GSR-Annotationen werden ausschliesslich ``track_id``,
``bbox_image`` und die Rolle gelesen. ``player_id`` und Trikotnummer bleiben
ungelesen und erscheinen in keinem Artefakt (AR-5, AD-3).

Die schweren Bibliotheken (cv2, numpy, ijson) werden erst im Aufruf importiert
(AD-6), nie beim Modul-Import.
"""

from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path

from squadvector_core.vision import VisionConfig, VisionConfigError

from .tracking import KLASSE_BALL, _nms_kacheln, kachel_grenzen

# Der Grund einer ungemessenen Guete, im Klartext und mit dem Material benannt.
# Er steht im JSON UND in der Markdown-Datei: der Leser sieht die Markdown-
# Datei, und dort darf keine leere Kennzahl ohne Erklaerung stehen.
GUETE_UNGEMESSEN = (
    "Die GSR-Ground-Truth dieses Segments traegt keine einzige Instanz mit "
    "einer Ball-Rolle. Ohne Ball-Ground-Truth gibt es nichts, wogegen die "
    "Kandidaten zu halten waeren: Praezision und Recall sind ungemessen und "
    "bleiben null. Sie werden ausdruecklich NICHT als 0 berichtet, 0 hiesse "
    "gemessen und immer falsch (AR-11)."
)

LAGE_UNGEMESSEN = (
    "Die GSR-Datei traegt im Segment keine Pitch-Annotation, aus der sich das "
    "Feld-Polygon bilden liesse. Die Lage der Kandidaten zum Feld bleibt damit "
    "ungemessen. Der Lauf geht trotzdem weiter: das Polygon wird nur berichtet "
    "und nie zum Verwerfen benutzt."
)

# Wortlaut bindend und bewusst ohne den Wortstamm "bestand": ein
# Verifikations-Grep prueft, dass das Wort im Bericht nicht vorkommt, und
# eine Fussnote mit "kein bestandenes Ergebnis" risse ihn.
KEIN_ERFOLG = "ungemessen ist kein Nachweis und kein Erfolg"


class BallSondeFehler(Exception):
    """Aufruf- oder Materialfehler der Sonde (deutsche Klartext-Meldung)."""


# --- Reine Auswertungen (ohne Video, direkt testbar) ------------------------


def abtast_schritt(video_fps: float, abtast_fps: float) -> int:
    """Frames zwischen zwei Abtastungen, mindestens 1.

    Das ``max(1, ...)`` ist Pflicht und kein Sicherheitsnetz: liegt die
    konfigurierte Abtastrate ueber der Bildrate des Videos, ergibt der Quotient
    einen Wert unter 1, und ``round`` liefert dann eine 0 (``round(0.5)`` ist
    in Python 0, es wird zur geraden Zahl gerundet). Ein Schritt von 0 liesse
    die Frame-Schleife stehen.

    ``isfinite`` gehoert in denselben Guard: ``nan`` passiert jeden
    Groessenvergleich (``nan <= 0`` ist False), und ``round(nan)`` wirft danach
    einen ValueError, also einen Traceback statt der deutschen Meldung.
    """
    if (
        not math.isfinite(video_fps)
        or not math.isfinite(abtast_fps)
        or video_fps <= 0
        or abtast_fps <= 0
    ):
        raise BallSondeFehler(
            "Bildrate und Abtastrate muessen endliche Zahlen groesser 0 sein, "
            f"gelesen wurden {video_fps:g} fps im Video und {abtast_fps:g} fps "
            "in der Config."
        )
    quotient = video_fps / abtast_fps
    # Der Quotient kann ueberlaufen, obwohl beide Seiten endlich sind: eine
    # denormale Abtastrate wie 5e-324 passiert jeden Guard oben und ergibt
    # ``inf``, und ``round(inf)`` wirft danach einen OverflowError an den
    # except-Klauseln des Laufs vorbei.
    if not math.isfinite(quotient):
        raise BallSondeFehler(
            "Aus Bildrate und Abtastrate laesst sich kein Abtastschritt "
            f"bilden: {video_fps:g} fps im Video geteilt durch "
            f"{abtast_fps:g} fps aus der Config laeuft ueber."
        )
    return max(1, round(quotient))


def _masszahl(roh) -> int:
    """Eine Ganzzahl aus einer ``CAP_PROP_*``-Angabe, ``0`` heisst unbekannt.

    ``capture.get`` liefert immer einen Gleitkommawert, bei einem kaputten
    Container auch ``nan`` oder ``inf``. Beide passieren jeden
    Groessenvergleich, und ``int(nan)`` wirft danach einen ValueError, also
    einen Traceback statt der zugesagten Exit-2-Meldung.
    """
    wert = float(roh or 0.0)
    return int(wert) if math.isfinite(wert) else 0


def pruefe_frame_masse(frame, breite: int, hoehe: int) -> None:
    """Der dekodierte Frame muss die Masse tragen, die der Container meldet.

    Die Kachelgrenzen stehen auf ``CAP_PROP_FRAME_WIDTH/HEIGHT``, geschnitten
    wird aber der dekodierte Frame. Weichen beide ab, ist der Schnitt im
    milden Fall still zu klein: die unteren Bildreihen der Kachel sieht nie
    jemand an,
    waehrend der Bericht weiter die volle Kachelflaeche ausweist. Im schweren
    Fall liegt eine Kachel ganz ausserhalb des Bildes und der Ausschnitt ist
    leer, und dann stirbt der Prozess: ``MOG2.apply`` liefert auf einer leeren
    Matrix ``None`` ohne jede Ausnahme, und
    ``connectedComponentsWithStats(None, ...)`` reisst ihn danach mit SIGSEGV
    ab (nachgemessen, Exit 139), also ohne Traceback, ohne Meldung und ohne
    Bericht nach womoeglich einer Stunde Laufzeit.
    """
    frame_hoehe, frame_breite = frame.shape[:2]
    if (frame_breite, frame_hoehe) != (breite, hoehe):
        raise BallSondeFehler(
            f"Das Video meldet {breite}x{hoehe}, dekodiert wurde aber ein Bild "
            f"mit {frame_breite}x{frame_hoehe}. Die Kachelgrenzen stehen auf "
            "den gemeldeten Massen, ein Schnitt daneben ist nicht messbar."
        )


def kandidaten_aus_maske(
    maske,
    cv2,
    *,
    min_flaeche_px: int,
    max_flaeche_px: int,
    max_seitenverhaeltnis: float,
    versatz: tuple[int, int] = (0, 0),
) -> tuple[list[tuple], dict, list[tuple]]:
    """Ball-Kandidaten aus der Vordergrund-Maske EINER Kachel.

    Rueckgabe ist ein Dreier: die Kandidaten als
    ``(x1, y1, x2, y2, flaeche, klasse)`` in Frame-Koordinaten (der Versatz der
    Kachel ist bereits aufaddiert), ein Zaehler-Dict mit genau ``zu_klein``,
    ``zu_gross`` und ``zu_laenglich``, und die Boxen der zu grossen
    Komponenten fuer die Naehe-Auswertung. ``zu_gross`` ist deren Anzahl, ein
    zweiter Zaehler daneben waere dieselbe Zahl aus zwei Quellen.

    Das fuenfte Tupel-Element ist die Blob-Flaeche. Sie ist das Rangkriterium
    fuer ``tracking._nms_kacheln`` und ausdruecklich KEINE Konfidenz: die Sonde
    misst keine, und sie erscheint nirgends als solche.
    """
    vx, vy = versatz
    # ``connectivity`` benannt: der zweite POSITIONALE Parameter ist ``labels``,
    # eine 8 an dieser Stelle setzt die Konnektivitaet nicht, sie trifft nur
    # zufaellig denselben Default.
    anzahl, _label_bild, stats, _zentren = cv2.connectedComponentsWithStats(
        maske, connectivity=8
    )
    kandidaten: list[tuple] = []
    verworfen = {"zu_klein": 0, "zu_gross": 0, "zu_laenglich": 0}
    grosse: list[tuple] = []
    # Label 0 IST der Hintergrund, seine Box ist die ganze Kachel. Ohne diesen
    # Ausschluss bekaeme zu_gross je Kachel und Frame einen Phantom-Treffer und
    # lage.in_grosser_komponente laege per Konstruktion bei 100 Prozent: genau
    # die Zahlen waeren wertlos, die die Sonde messen soll, und nichts im
    # Bericht zeigte es an.
    for index in range(1, int(anzahl)):
        links = int(stats[index, cv2.CC_STAT_LEFT])
        oben = int(stats[index, cv2.CC_STAT_TOP])
        breite = int(stats[index, cv2.CC_STAT_WIDTH])
        hoehe = int(stats[index, cv2.CC_STAT_HEIGHT])
        flaeche = int(stats[index, cv2.CC_STAT_AREA])
        box = (links + vx, oben + vy, links + breite + vx, oben + hoehe + vy)
        if flaeche < min_flaeche_px:
            verworfen["zu_klein"] += 1
            continue
        if flaeche > max_flaeche_px:
            verworfen["zu_gross"] += 1
            grosse.append(box)
            continue
        laenger, kuerzer = max(breite, hoehe), min(breite, hoehe)
        if laenger / kuerzer > max_seitenverhaeltnis:
            verworfen["zu_laenglich"] += 1
            continue
        kandidaten.append((*box, float(flaeche), KLASSE_BALL))
    return kandidaten, verworfen, grosse


def kandidaten_im_frame(
    masken,
    grenzen,
    cv2,
    *,
    min_flaeche_px: int,
    max_flaeche_px: int,
    max_seitenverhaeltnis: float,
) -> tuple[list[tuple], dict, list[tuple]]:
    """Alle Kacheln eines Frames, danach einmal die Entdopplung ueber den Frame.

    Der Versatz je Kachel ist ihre linke obere Ecke aus ``grenzen``, also aus
    ``tracking.kachel_grenzen``. Ein Blob in der Ueberlappung erscheint in zwei
    Kacheln; ``tracking._nms_kacheln`` fuehrt beide Sichten zusammen, und die
    Differenz vor und nach der Entdopplung steht als ``entdoppelt`` im Zaehler.
    """
    kandidaten: list[tuple] = []
    verworfen = {"zu_klein": 0, "zu_gross": 0, "zu_laenglich": 0, "entdoppelt": 0}
    grosse: list[tuple] = []
    for maske, grenze in zip(masken, grenzen, strict=True):
        teil, teil_verworfen, teil_grosse = kandidaten_aus_maske(
            maske,
            cv2,
            min_flaeche_px=min_flaeche_px,
            max_flaeche_px=max_flaeche_px,
            max_seitenverhaeltnis=max_seitenverhaeltnis,
            versatz=(grenze[0], grenze[1]),
        )
        kandidaten.extend(teil)
        grosse.extend(teil_grosse)
        for name, wert in teil_verworfen.items():
            verworfen[name] += wert
    behalten = _nms_kacheln(kandidaten)
    verworfen["entdoppelt"] = len(kandidaten) - len(behalten)
    return behalten, verworfen, grosse


def abgetastete_ground_truth(
    gt_frames: dict[int, list[dict]], schritt: int, *, letzter: int | None = None
) -> dict:
    """Die Ground-Truth der TATSAECHLICH ausgewerteten Frames, sonst nichts.

    Kandidaten entstehen nur auf jedem ``schritt``-ten Frame. Gegen die
    Ground-Truth aller Frames gehalten zaehlte ``bewerte_detektion`` jeden
    Ball der uebersprungenen Frames als verpasst: der Recall waere per
    Konstruktion auf ``1/schritt`` gedeckelt und die Stichprobe um denselben
    Faktor zu gross. Das waere eine Zahl ueber die Abtastung und nicht ueber
    die Erkennung.

    ``letzter`` ist die Nummer des letzten ausgewerteten Frames. Bricht die
    Dekodierung vorzeitig ab, endet das gemessene Segment dort, und ohne diese
    Grenze zaehlte jeder Ball dahinter als verpasst: derselbe Fehler eine Ebene
    tiefer, diesmal ueber einen Dekodier-Abbruch statt ueber die Abtastung.
    """
    return {
        nummer: eintraege
        for nummer, eintraege in gt_frames.items()
        if nummer % schritt == 0 and (letzter is None or nummer <= letzter)
    }


def bewerte_kandidaten(
    kandidaten_frames: dict[int, list[dict]],
    gt_frames: dict[int, list[dict]],
    *,
    radius: float,
) -> dict:
    """Guete der Kandidaten gegen die Ball-Ground-Truth, oder ``ungemessen``.

    Geprueft wird ZUERST, ob in ``gt_frames`` ueberhaupt eine Ball-Instanz
    steht. Ist keine da, liefert ``auswahl_gate.bewerte_detektion`` per
    Konstruktion ``precision: 0.0``: ``tp + fp`` ist groesser 0 und ``tp + fn``
    ist 0. Diese 0,0 waere keine Messung, sondern genau die Scheinpraezision,
    gegen die Epic 8 umgebaut wird. Deshalb wird die Funktion nur im belegten
    Fall ueberhaupt gerufen.

    Die Argument-Reihenfolge hier ist bewusst die umgekehrte: die Kandidaten
    stehen zuerst, weil sie das Ergebnis dieser Story sind. In
    ``bewerte_detektion`` steht die Ground-Truth zuerst, und ein vertauschter
    Aufruf tauschte Praezision und Recall lautlos.

    Beide Zweige liefern dieselben acht Schluessel. Das Feld ``precision`` wird
    dabei zu ``praezision`` UMBENANNT statt durchgereicht: sonst truege das
    Artefakt je nach Material einen anderen Feldnamen fuer dieselbe Groesse.
    """
    from .auswahl_gate import bewerte_detektion

    stichprobe = sum(
        1
        for eintraege in gt_frames.values()
        for eintrag in eintraege
        if eintrag.get("klasse") == KLASSE_BALL
    )
    if stichprobe == 0:
        return {
            "status": "ungemessen",
            "praezision": None,
            "recall": None,
            "stichprobe": 0,
            "treffer": None,
            "falsch_positiv": None,
            "verpasst": None,
            "grund": GUETE_UNGEMESSEN,
        }
    roh = bewerte_detektion(
        gt_frames, kandidaten_frames, klasse=KLASSE_BALL, radius=radius
    )
    return {
        "status": "gemessen",
        "praezision": roh["precision"],
        "recall": roh["recall"],
        "stichprobe": stichprobe,
        "treffer": roh["treffer"],
        "falsch_positiv": roh["falsch_positiv"],
        "verpasst": roh["verpasst"],
        "grund": None,
    }


def ortsfestigkeit(
    punkte: list[tuple[float, float]], zellkante_px: int, ausgewertete_frames: int
) -> dict:
    """Verteilung der Kandidaten ueber ein Raster der Kantenlaenge ``zellkante_px``.

    Die Rasterkante ist bewusst der Matching-Radius aus ``vision.ball_sonde``
    und kein eigener Schluessel: "am selben Ort" ist damit genau einmal
    definiert, und wer den Radius nachzieht, verschiebt diese Kennzahl mit.

    Kein Top-N-Deckel und keine Top-10-Auswahl: die Zahl 10 waere aus nichts
    hergeleitet, als Literal im Modul und als berichtete Kennzahl im Artefakt.
    Die Verteilung ist die ehrliche Fassung derselben Aussage, dazu die
    staerkste Zelle mit ihren Kandidaten je ausgewertetem Frame.

    Ohne Kandidaten bleiben die gezaehlten Nullen Nullen und die abgeleiteten
    Kennzahlen ``null`` (AR-11), nie 0,0.
    """
    from .messbasis import _spanne

    zellen: dict[tuple[int, int], int] = {}
    for x, y in punkte:
        schluessel = (int(x // zellkante_px), int(y // zellkante_px))
        zellen[schluessel] = zellen.get(schluessel, 0) + 1
    top = max(zellen.items(), key=lambda eintrag: eintrag[1]) if zellen else None
    return {
        "zellkante_px": zellkante_px,
        "zellen_belegt": len(zellen),
        "belegung_je_zelle": _spanne([float(wert) for wert in zellen.values()]),
        "top_zelle": (
            None
            if top is None
            else {
                "zelle_x": top[0][0],
                "zelle_y": top[0][1],
                "kandidaten": top[1],
                # Kandidaten GETEILT DURCH Frames, also eine Rate und kein
                # Anteil: liegt der Ball-Kandidat in derselben Zelle mehrfach je
                # Frame, steht hier ein Wert ueber 1. "Anteil" waere fuer diese
                # Groesse der falsche Name.
                "kandidaten_je_ausgewertetem_frame": (
                    top[1] / ausgewertete_frames if ausgewertete_frames else None
                ),
            }
        ),
    }


# --- Bericht ----------------------------------------------------------------


def _zahl(wert, stellen: int = 3) -> str:
    return "—" if wert is None else f"{wert:.{stellen}f}"


def _kopf(bericht: dict) -> list[str]:
    """Der gemeinsame Kopf des Artefakts (AR-22), Muster ``messbasis._kopf``."""
    segment = bericht["segment"]
    hardware = bericht["hardware"]
    abtastung = bericht["abtastung"]
    return [
        f"Lauf gestartet: {bericht['lauf_utc']}, fertig: "
        f"{bericht.get('fertig_utc') or 'unbekannt'} · "
        "`squadvector-pipeline cv-ball-sonde`",
        "",
        "## Messbasis",
        "",
        f"- Video: `{segment['video']}`",
        f"- GSR-Ground-Truth: `{segment['gsr']}`",
        # Angefordert und gemessen nebeneinander: ``frames`` wird an der
        # Videolänge und an der GSR-Länge gekürzt, ``minuten`` bleibt das
        # Argument. Allein gedruckt widerspräche der Kopf sich bei jedem
        # Segment, das kürzer ist als angefordert.
        f"- Segment: {segment['minuten']} min angefordert, gemessen "
        f"{segment['frames']} Frames bei {segment['fps']} fps "
        f"({segment['dauer_s']:.1f} s)",
        f"- Video-Auflösung: {segment['video_aufloesung']}, GSR-Auflösung: "
        f"{segment['gsr_aufloesung']}",
        f"- Angleichung der Auflösung: {segment['angleichung']}",
        f"- Abtastung: {abtastung['abtast_fps']} fps, jeder "
        f"{abtastung['frame_schritt']}. Frame, "
        f"{abtastung['ausgewertete_frames']} ausgewertet von "
        f"{abtastung['dekodierte_frames']} dekodierten",
        # Der Hinweis trägt im Abbruch-Fall den Satz, dass der Lauf VORZEITIG
        # endete und die Güte nur bis zum letzten gemessenen Frame reicht.
        # Stünde er nur im JSON, läse der Mensch einen abgebrochenen Lauf wie
        # einen vollen: dieselbe Regel wie beim Grund einer ungemessenen Güte.
        f"- Hinweis zur Abtastung: {abtastung['hinweis']}",
        f"- Hardware: {hardware['cpu'] or 'unbekannt'} "
        f"({hardware['kerne']} Kerne), GPU {hardware['gpu'] or 'keine'}, "
        f"Geraet {hardware['geraet']}",
        f"- Laufzeit: {bericht['laufzeit_s']:.1f} s",
        "",
        "<details><summary>Parameterstand der beteiligten Config-Abschnitte</summary>",
        "",
        "```json",
        json.dumps(bericht["parameter"], ensure_ascii=False, indent=2),
        "```",
        "",
        "</details>",
        "",
    ]


def _markdown(bericht: dict) -> str:
    """Der Bericht, den ein Mensch liest. Muster ``messbasis._markdown_team``."""
    kacheln = bericht["kacheln"]
    kandidaten = bericht["kandidaten"]
    verworfen = kandidaten["verworfen"]
    lage = bericht["lage"]
    ort = bericht["ortsfestigkeit"]
    guete = bericht["guete"]
    herkunft = bericht["herkunft"]
    # ``null`` heisst hier unbekannt (der Default wurde im Detektionspfad
    # nicht gefunden). Roh gedruckt stuende ein englisches "None" im deutschen
    # Bericht.
    iou_text = (
        "unbekannt" if kacheln["nms_iou_max"] is None else kacheln["nms_iou_max"]
    )
    text = [
        "# Ball-Sonde auf den bestehenden Kacheln (Story 8.10)",
        "",
        *_kopf(bericht),
        "## Kacheln",
        "",
        f"- Raster: {kacheln['spalten']} mal {kacheln['zeilen']}, Überlappung "
        f"{kacheln['ueberlappung_px']} px, also {len(kacheln['grenzen'])} Kacheln",
        f"- Gerechnete Fläche je Frame: {kacheln['flaeche_px_je_frame']} px, das "
        f"{_zahl(kacheln['anteil_frame_flaeche'], 2)}-fache des Panoramas "
        "(die Kacheln überlappen sich)",
        f"- Entdopplung über die Überlappung: IoU-Grenze {iou_text} aus dem "
        "Detektionspfad",
        "",
        "Die Geometrie kommt aus derselben Funktion wie im Detektionspfad "
        "(`tracking.kachel_grenzen`). Die Sonde rechnet nie auf dem vollen "
        "Panorama und baut die Schnitt-Rechnung nicht nach.",
        "",
        "## Kandidaten",
        "",
        f"- Kandidaten gesamt: {kandidaten['gesamt']}",
        f"- Je ausgewertetem Frame: Median "
        f"{_zahl(kandidaten['je_frame']['median'], 2)}, p90 "
        f"{_zahl(kandidaten['je_frame']['p90'], 2)}, Maximum "
        f"{_zahl(kandidaten['je_frame']['max'], 2)}",
        f"- In der Überlappung entdoppelt: {kandidaten['entdoppelt']}",
        "",
        "| Verworfen | Anzahl |",
        "|---|---|",
        f"| zu klein | {verworfen['zu_klein']} |",
        f"| zu groß | {verworfen['zu_gross']} |",
        f"| zu länglich | {verworfen['zu_laenglich']} |",
        "",
        "> Die drei Verwurfs-Zähler zählen je Kachel, die Kandidaten oben sind "
        "dagegen über den ganzen Frame entdoppelt. Ein Blob im "
        "Überlappungsstreifen zweier Kacheln steht damit zweimal in dieser "
        "Tabelle und nur einmal in der Kandidatenzahl. Beide Spalten stehen "
        "auf verschiedenen Grundlagen und ergeben zusammen nicht die Zahl der "
        "Vordergrund-Komponenten.",
        "",
        "## Lage der Kandidaten (berichtet, nie gefiltert)",
        "",
        f"- Status Feld-Polygon: {lage['status']}",
    ]
    if lage["im_feld"] is not None:
        text += [
            f"- Im Feld-Polygon: {lage['im_feld']['anzahl']} "
            f"({_zahl(lage['im_feld']['anteil'], 3)})",
            f"- Außerhalb: {lage['ausserhalb_feld']['anzahl']} "
            f"({_zahl(lage['ausserhalb_feld']['anteil'], 3)})",
        ]
    if lage["grund"]:
        # Die Leerzeile NACH dem Zitat ist Pflicht: ohne sie zieht Markdown die
        # folgende Aufzaehlung per lazy continuation mit ins Blockquote.
        text += ["", f"> {lage['grund']}", ""]
    text += [
        f"- In einer großen Vordergrund-Komponente: "
        f"{lage['in_grosser_komponente']['anzahl']} "
        f"({_zahl(lage['in_grosser_komponente']['anteil'], 3)})",
        "",
        "> Weder das Feld-Polygon noch die Nähe zu einer großen "
        "Vordergrund-Komponente verwirft einen Kandidaten. Der Ball im Flug ist "
        "über dem Boden abgebildet und liegt dann außerhalb des Polygons, am Fuß "
        "eines Spielers liegt er in dessen Blob. Beide Filter entfernten genau "
        "die Ballphasen, die Ballbesitz, Pässe und Schüsse tragen.",
        "",
        "## Ortsfestigkeit",
        "",
        f"- Rasterkante: {ort['zellkante_px']} px (derselbe Wert wie der "
        "Matching-Radius, siehe Parameterstand)",
        f"- Belegte Zellen: {ort['zellen_belegt']}",
        f"- Kandidaten je belegter Zelle: Median "
        f"{_zahl(ort['belegung_je_zelle']['median'], 2)}, p90 "
        f"{_zahl(ort['belegung_je_zelle']['p90'], 2)}, Maximum "
        f"{_zahl(ort['belegung_je_zelle']['max'], 2)}",
    ]
    if ort["top_zelle"]:
        text.append(
            f"- Stärkste Zelle: {ort['top_zelle']['kandidaten']} Kandidaten, "
            f"also {_zahl(ort['top_zelle']['kandidaten_je_ausgewertetem_frame'], 3)} "
            f"je ausgewertetem Frame"
        )
    else:
        text.append(
            "- Stärkste Zelle: keine, es gibt keinen Kandidaten. Die Kennzahl "
            "ist null und nicht 0,0."
        )
    text += [
        "",
        "> Kandidaten an Feldlinien sind zu erwarten: die Sonde misst die "
        "Rest-Kamerabewegung mit, und ein Hintergrundmodell meldet an "
        "kontrastreichen Kanten genau die Drift, die "
        "`vision.kalibrierung.drift_toleranz_px` als tolerabel führt. Sie werden "
        "nicht gefiltert, sondern hier sichtbar gemacht.",
        "",
        "## Güte",
        "",
        f"- Status: {guete['status']}",
    ]
    if guete["status"] == "ungemessen":
        text += [
            "",
            f"> {guete['grund']}",
            "",
            f"Für diese Sonde gilt damit: {KEIN_ERFOLG}. Sie kann ihre eigene "
            "Leitfrage auf diesem Material nicht beantworten, sie kann sie nur "
            "belegbar offen lassen.",
            "",
        ]
    else:
        text += [
            f"- Präzision: {_zahl(guete['praezision'])}, Recall: "
            f"{_zahl(guete['recall'])}",
            f"- Stichprobe (Ball-Instanzen der Ground-Truth): {guete['stichprobe']}",
            f"- Treffer {guete['treffer']}, falsch positiv "
            f"{guete['falsch_positiv']}, verpasst {guete['verpasst']}",
            "",
            "> Gemessen wird ausschließlich auf den abgetasteten Frames, und "
            "die Stichprobe zählt nur die Ball-Instanzen dieser Frames. Gegen "
            "die Ground-Truth aller Frames gehalten wäre der Recall per "
            "Konstruktion auf den Kehrwert des Abtastschritts gedeckelt, also "
            "eine Zahl über die Abtastung und nicht über die Erkennung.",
            "",
            "> Das Matching läuft über `auswahl_gate._zuordnen_fusspunkt`, also "
            "über die Boxmitte unten auf beiden Seiten. Ein Ball hat keinen Fuß, "
            "bei einer Box von wenigen Pixeln liegt der Unterschied zum "
            "Schwerpunkt aber weit unter dem Matching-Radius. Eine zweite "
            "Matching-Funktion für dieselbe Frage wäre eine zweite Quelle "
            "derselben Konvention.",
            "",
        ]
    text += [
        "## Herkunft",
        "",
        f"- Basismodell: {herkunft['basismodell_hinweis']}",
        f"- Trainingsmaterial: {herkunft['trainingsmaterial_hinweis']}",
        f"- Label-Verfahren: {herkunft['label_verfahren_hinweis']}",
        f"- Fremde Annotationen: {herkunft['fremde_annotationen']}",
        f"- Auswertungsmaterial: `{herkunft['auswertungsmaterial']['video']}` und "
        f"`{herkunft['auswertungsmaterial']['gsr']}`, Lizenz-Datei "
        f"`{herkunft['auswertungsmaterial']['lizenz_datei']}`, Namensnennung "
        f"`{herkunft['auswertungsmaterial']['attribution_datei']}`",
        f"- Allowlist geprüft: {herkunft['allowlist_geprueft']}",
        f"- Auslieferung: {herkunft['auslieferung']} — {herkunft['auslieferung_grund']}",
        "",
        "## Fußnoten",
        "",
        "> Ein Ball direkt am Fuß eines Spielers verschmilzt mit dessen "
        "Vordergrund-Blob und ist dann kein eigener Kandidat mehr. Die Sonde ist "
        "damit ausgerechnet in den Phasen am schwächsten, die für Ballbesitz "
        "zählen. Kein Filter kann das heilen, es ist eine Grenze des Verfahrens.",
        "",
        "> Sechs der sieben Schwellen unter `vision.ball_sonde` sind hergeleitet "
        "und nicht an diesem Material gemessen. Belegt ist allein die "
        "Abtastrate, und die Varianzschwelle ist ein unveränderter "
        "Bibliotheks-Default. Trifft die Größenannahme daneben, findet die Sonde "
        "per Konstruktion nichts oder alles. Die Kandidaten-Rate oben ist die "
        "Zahl, an der man das erkennt und die Grenzen nachzieht.",
        "",
        f"> Exit 0 dieses Laufs heißt: der Bericht ist geschrieben. Die Sonde ist "
        f"kein Gate, und {KEIN_ERFOLG}.",
        "",
    ]
    return "\n".join(text) + "\n"


def _schreibe(stamm: Path, bericht: dict, markdown: str) -> tuple[Path, Path]:
    """Genau ein Paar ``<stamm>.md`` und ``<stamm>.json`` im Elternverzeichnis.

    Die Endung wird ANGEHAENGT statt ueber ``Path.with_suffix`` gesetzt: das
    ersetzte alles hinter dem letzten Punkt, und ein Ausgabe-Stamm wie
    ``ball-sonde_10.0min`` liefe damit auf ``ball-sonde_10.md``. Der
    ``-<schluessel>``-Infix aus ``messbasis._schreibe`` wird bewusst NICHT
    uebernommen: dort liegen drei Befunde nebeneinander, hier ist es einer.
    """
    md_pfad = stamm.parent / f"{stamm.name}.md"
    json_pfad = stamm.parent / f"{stamm.name}.json"
    md_pfad.parent.mkdir(parents=True, exist_ok=True)
    # ``allow_nan=False``: der Default schriebe ``NaN`` als Literal, und das ist
    # kein gueltiges JSON. Lieber laut brechen als ein Artefakt hinterlassen,
    # das kein strikter Parser mehr liest.
    json_pfad.write_text(
        json.dumps(bericht, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    md_pfad.write_text(markdown, encoding="utf-8")
    return md_pfad, json_pfad


def _parameterstand(config: VisionConfig) -> dict:
    """Der volle Parameterstand der beteiligten Config-Abschnitte (AR-22)."""
    import dataclasses

    return {
        "ball_sonde": dataclasses.asdict(config.ball_sonde),
        "tracking": {
            "kachelung": dataclasses.asdict(config.tracking.kachelung),
            "seed": config.tracking.seed,
            "frame_schritt": config.tracking.frame_schritt,
        },
    }


def _herkunft(video: Path, gsr: Path) -> dict:
    """AC-3 im Artefakt statt in der Prosa.

    Die ersten vier Schluessel tragen dieselben Namen wie im
    ``herkunft.json``-Schema aus Story 8.8, damit dieselbe Groesse im Repo
    nicht unter zwei Namen liegt. Sie sind hier ``null``, weil es weder ein
    Modell noch ein Training noch ein Label-Verfahren gibt; der Klartext dazu
    steht im jeweiligen ``*_hinweis``.

    Lizenz und Namensnennung werden GEPRUEFT und nicht behauptet: ein Pfad, den
    niemand angesehen hat, ist keine Belegstelle, und ein Artefakt, das eine
    fehlende Lizenz-Datei als vorhanden fuehrt, ist gegen AC-3 schlimmer als
    eins, das die Luecke benennt.
    """
    lizenz = gsr.parent / "LICENSE-DATA"
    attribution = gsr.parent / "ATTRIBUTION.md"
    vollstaendig = lizenz.is_file() and attribution.is_file()
    return {
        "basismodell": None,
        "basismodell_hinweis": (
            "kein Modell, klassisches Hintergrundmodell aus cv2 "
            "(createBackgroundSubtractorMOG2 plus connectedComponentsWithStats)"
        ),
        "trainingsmaterial": None,
        "trainingsmaterial_hinweis": "kein Training",
        "label_verfahren": None,
        "label_verfahren_hinweis": "kein Label-Verfahren, es entstehen keine Labels",
        # Angabe, keine Zusicherung (AR-15 in der Fassung vom 2026-07-27).
        "fremde_annotationen": (
            "keine, kein fremder Datensatz im Verfahren, die "
            "Ground-Truth-Quelle steht unter auswertungsmaterial"
        ),
        "auswertungsmaterial": {
            "video": str(video),
            "gsr": str(gsr),
            # Lizenz und Namensnennung des Referenzmaterials stehen in genau
            # diesen zwei Dateien neben dem Material. Der Bericht zeigt darauf,
            # statt sie abzuschreiben: eine Kopie waere eine zweite Quelle
            # derselben Aussage und liefe beim naechsten Materialwechsel
            # auseinander.
            "lizenz_datei": (
                str(lizenz)
                if lizenz.is_file()
                else f"fehlt neben dem Material, erwartet unter {lizenz}"
            ),
            "attribution_datei": (
                str(attribution)
                if attribution.is_file()
                else f"fehlt neben dem Material, erwartet unter {attribution}"
            ),
            "hinweis": (
                "Ground-Truth-Quelle der Guete-Auswertung. Lizenz und "
                "Namensnennung stehen unveraendert in lizenz_datei und "
                "attribution_datei neben dem Material."
                if vollstaendig
                else "Ground-Truth-Quelle der Guete-Auswertung. Lizenz oder "
                "Namensnennung liegen NICHT neben dem Material, siehe "
                "lizenz_datei und attribution_datei."
            ),
        },
        "allowlist_geprueft": "entfaellt, kein Gewichts-Artefakt",
        "auslieferung": "nein",
        "auslieferung_grund": (
            "Diese Sonde ist ein Messwerkzeug. Sie erzeugt kein Gewicht, keinen "
            "Manifest-Eintrag und keine Ergebniszeile, und sie laeuft nie im "
            "Job-Pfad. Die Verweigerung von Ballbesitz, Paessen und Schuessen "
            "aus Story 8.7 bleibt unberuehrt."
        ),
    }


# --- Lauf -------------------------------------------------------------------


def run_ball_sonde(
    config: VisionConfig,
    *,
    video: Path,
    gsr: Path,
    minuten: float,
    ausgabe: Path,
) -> int:
    """Faehrt die Sonde ueber das Segment und schreibt Bericht plus Rohzahlen.

    Kein ``data_dir``: die Sonde laedt keine Gewichte und schreibt nie unter
    ``data/``, ein ungenutzter Parameter luede genau dazu ein.

    Exit-Codes: 0 der Bericht ist geschrieben (auch bei ungemessener Guete, die
    Sonde ist kein Gate), 2 Aufruf- oder Materialfehler mit deutschem Grund.
    """
    import inspect
    import random

    import cv2
    import ijson
    import numpy as np

    from squadvector_core.jobs import utc_now_iso

    from .auswahl_gate import (
        AuswahlGateFehler,
        _gsr_annotationen,
        _gsr_bilder,
        _hardware,
        _im_polygon,
        _pitch_polygon,
        angleichung,
    )
    from .messbasis import _spanne

    seed = config.tracking.seed
    random.seed(seed)
    np.random.seed(seed)
    # cv2 gehoert dazu, obwohl diese Sonde selbst kein RANSAC faehrt: die
    # geteilten Loader tun es, und ohne den Seed waere der Lauf nicht
    # reproduzierbar (NFR-4, wie in tracking.py und messbasis.py).
    cv2.setRNGSeed(seed)

    sonde = config.ball_sonde
    stamm = ausgabe.parent / ausgabe.name.removesuffix(".md").removesuffix(".json")
    beginn = time.monotonic()
    lauf_utc = utc_now_iso()
    try:
        # Der Guard steht hier UND in der CLI: die Funktion ist die
        # Vertrauensgrenze, der Parser nur ein Aufrufer. Ohne ihn liefe ``inf``
        # in ``int(round(...))`` und riesse einen OverflowError, ``nan`` einen
        # ValueError, beides an den except-Klauseln unten vorbei.
        if not math.isfinite(minuten) or minuten <= 0:
            raise BallSondeFehler(
                "Die Segmentdauer muss eine endliche Zahl groesser 0 Minuten "
                f"sein, angegeben war {minuten:g}."
            )
        if not video.is_file():
            raise BallSondeFehler(f"Das Video {video} existiert nicht.")
        if not gsr.is_file():
            raise BallSondeFehler(f"Die GSR-Datei {gsr} existiert nicht.")

        capture = cv2.VideoCapture(str(video))
        if not capture.isOpened():
            raise BallSondeFehler(f"Das Video {video} laesst sich nicht oeffnen.")
        try:
            video_breite = _masszahl(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
            video_hoehe = _masszahl(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
            fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
            gesamt = _masszahl(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        finally:
            capture.release()
        # ``not isfinite`` gehoert dazu: ein Container, der ``nan`` als Bildrate
        # meldet, kaeme durch ``fps <= 0`` durch und riesse zwei Zeilen weiter
        # einen ValueError aus ``int(round(...))``, also einen Traceback statt
        # Exit 2 mit deutschem Grund.
        if not math.isfinite(fps) or fps <= 0:
            raise BallSondeFehler(
                f"Das Video {video.name} nennt keine Bildrate. Ohne sie laesst "
                "sich weder das Segment abgrenzen noch der Abtastschritt "
                "bestimmen."
            )
        # Ohne brauchbare Aufloesung gibt es keine Kachelgrenzen. Der Guard
        # steht hier und nicht erst beim Schneiden: ``angleichung`` teilte
        # sonst durch 0, und ``kachel_grenzen`` lieferte acht leere Rechtecke.
        if video_breite <= 0 or video_hoehe <= 0:
            raise BallSondeFehler(
                f"Das Video {video.name} nennt keine brauchbare Aufloesung "
                f"(gelesen wurden {video_breite}x{video_hoehe}). Ohne sie "
                "lassen sich die Kacheln nicht schneiden."
            )
        frames = int(round(minuten * 60.0 * fps))
        if gesamt > 0:
            frames = min(frames, gesamt)
        if frames <= 0:
            raise BallSondeFehler("Das Segment umfasst null Frames.")
        schritt = abtast_schritt(fps, sonde.abtast_fps)

        id_zu_frame, gsr_breite, gsr_hoehe = _gsr_bilder(gsr, frames)
        frames = min(frames, len(id_zu_frame))
        sx, sy, angleichung_text = angleichung(
            gsr_breite, gsr_hoehe, video_breite, video_hoehe
        )
        gt_frames = _gsr_annotationen(gsr, id_zu_frame, (sx, sy))

        # Das Polygon wird nur BERICHTET. Faellt es aus, endet die
        # Lage-Auswertung als ungemessen und der Lauf laeuft weiter: ein
        # Abbruch waere ein Gate, und die Sonde ist keins.
        polygon = None
        lage_grund = None
        try:
            ring = _pitch_polygon(gsr, id_zu_frame, (sx, sy), gsr_breite, gsr_hoehe)
            polygon = np.array(ring, dtype=np.float32)
        # Vier Fremd-Ausnahmen gehoeren dazu, alle aus dem ``lines``-Feld der
        # GSR: ``_pitch_polygon`` faehrt ``ast.literal_eval`` darueber
        # (ValueError, SyntaxError bei kaputter Zeichenkette) und liest danach
        # ``p["x"]`` durch ``float`` (KeyError ohne den Schluessel, TypeError
        # bei ``null`` oder bei einer Liste statt eines Punkt-Mappings, beide
        # nachgemessen). Jede davon risse sonst den ganzen Lauf mit Traceback,
        # obwohl das Polygon nur berichtet und nie gefiltert wird.
        except (
            AuswahlGateFehler,
            ValueError,
            SyntaxError,
            TypeError,
            KeyError,
        ) as exc:
            lage_grund = f"{LAGE_UNGEMESSEN} Grund im Material: {exc}"

        grenzen = kachel_grenzen(video_breite, video_hoehe, config.tracking.kachelung)
        modelle = [
            cv2.createBackgroundSubtractorMOG2(
                history=sonde.hintergrund_historie_frames,
                varThreshold=sonde.hintergrund_varianz_schwelle,
                detectShadows=False,
            )
            for _ in grenzen
        ]

        capture = cv2.VideoCapture(str(video))
        if not capture.isOpened():
            raise BallSondeFehler(f"Das Video {video} laesst sich nicht oeffnen.")
        kandidaten_frames: dict[int, list[dict]] = {}
        punkte: list[tuple[float, float]] = []
        je_frame: list[float] = []
        summen = {"zu_klein": 0, "zu_gross": 0, "zu_laenglich": 0, "entdoppelt": 0}
        im_feld = ausserhalb = in_komponente = 0
        gesamt_kandidaten = 0
        dekodiert = ausgewertet = 0
        # Die Nummer des letzten ausgewerteten Frames, nicht die geplante
        # Segmentgrenze: bricht die Dekodierung vorzeitig ab, endet das
        # gemessene Segment hier, und die Guete darf nur bis hierher zaehlen.
        letzter_ausgewertet = -1
        try:
            for nummer in range(frames):
                # grab() dekodiert ohne zu konvertieren, retrieve() nur auf den
                # abgetasteten Frames: das ist der Unterschied zwischen einem
                # vollen und einem reduzierten Durchlauf.
                if not capture.grab():
                    break
                dekodiert += 1
                if nummer % schritt:
                    continue
                gelesen, frame = capture.retrieve()
                if not gelesen or frame is None:
                    break
                pruefe_frame_masse(frame, video_breite, video_hoehe)
                ausgewertet += 1
                letzter_ausgewertet = nummer
                masken = []
                for (x1, y1, x2, y2), modell in zip(grenzen, modelle):
                    ausschnitt = np.ascontiguousarray(frame[y1:y2, x1:x2])
                    masken.append(modell.apply(ausschnitt))
                gefunden, verworfen, grosse = kandidaten_im_frame(
                    masken,
                    grenzen,
                    cv2,
                    min_flaeche_px=sonde.min_flaeche_px,
                    max_flaeche_px=sonde.max_flaeche_px,
                    max_seitenverhaeltnis=sonde.max_seitenverhaeltnis,
                )
                for name, wert in verworfen.items():
                    summen[name] += wert
                je_frame.append(float(len(gefunden)))
                gesamt_kandidaten += len(gefunden)
                if gefunden:
                    kandidaten_frames[nummer] = [
                        {"klasse": eintrag[5], "box": tuple(eintrag[:4])}
                        for eintrag in gefunden
                    ]
                for eintrag in gefunden:
                    # EIN Punkt je Kandidat fuer beide berichteten Groessen:
                    # die Boxmitte. Zwei Punktdefinitionen im selben Bericht
                    # waeren zwei Quellen fuer dieselbe Frage.
                    mitte_x = (eintrag[0] + eintrag[2]) / 2.0
                    mitte_y = (eintrag[1] + eintrag[3]) / 2.0
                    punkte.append((mitte_x, mitte_y))
                    if polygon is not None:
                        if _im_polygon(polygon, mitte_x, mitte_y, cv2):
                            im_feld += 1
                        else:
                            ausserhalb += 1
                    if any(
                        box[0] <= mitte_x <= box[2] and box[1] <= mitte_y <= box[3]
                        for box in grosse
                    ):
                        in_komponente += 1
        finally:
            capture.release()
        if ausgewertet == 0:
            raise BallSondeFehler(
                f"Aus dem Video {video.name} liess sich kein einziges Bild "
                "lesen. Ohne Frames gibt es nichts zu messen."
            )

        # Auf diesem Material ohne Ball-Ground-Truth faellt der Unterschied
        # nicht auf. Er faellt genau dann auf, wenn spaeter eine Ball-Annotation
        # vorliegt und niemand mehr hinsieht.
        gt_abgetastet = abgetastete_ground_truth(
            gt_frames, schritt, letzter=letzter_ausgewertet
        )
        guete = bewerte_kandidaten(
            kandidaten_frames, gt_abgetastet, radius=float(sonde.treffer_radius_px)
        )

        hinweis = (
            # Kein Satz ueber das Verhaeltnis der beiden Raten: der Schritt
            # rundet, und ab zwei Dritteln der Bildrate ist er bereits 1. Ein
            # "liegt auf oder ueber der Bildrate" waere fuer jede Abtastrate
            # zwischen zwei Dritteln und der vollen Bildrate schlicht falsch.
            f"Der Abtastschritt ist 1 ({sonde.abtast_fps:g} fps aus der Config "
            f"gegen {fps:g} fps im Video): es wurde JEDER dekodierte Frame "
            "ausgewertet, die Abtastung hat nichts reduziert."
            if schritt == 1
            else (
                f"Jeder {schritt}. Frame wurde ausgewertet, die uebrigen nur "
                "dekodiert und verworfen."
            )
        )
        if dekodiert < frames:
            # Ein stiller Abbruch saehe im Bericht aus wie ein voller Lauf.
            # Beide Zahlen nebeneinander, und dazu der Satz, dass die Guete nur
            # den dekodierten Bereich abdeckt.
            hinweis += (
                f" Der Lauf endete VORZEITIG: das Segment umfasst {frames} "
                f"Frames, dekodiert wurden {dekodiert}. Gemessen ist damit nur "
                f"der Bereich bis Frame {letzter_ausgewertet}, und die Guete "
                "haelt die Ground-Truth genau dieses Bereichs dagegen."
            )

        # Gelesen statt abgeschrieben, aber defensiv: verschwindet der Default
        # beim naechsten Wechsel im Detektionspfad, ist der Wert unbekannt
        # (null, AR-11) und der Bericht wird trotzdem geschrieben. Ein
        # KeyError hier risse den ganzen Lauf in seiner letzten Zeile.
        iou_parameter = inspect.signature(_nms_kacheln).parameters.get("iou_max")
        nms_iou_max = (
            None
            if iou_parameter is None or iou_parameter.default is inspect.Parameter.empty
            else iou_parameter.default
        )

        def _anteil(anzahl: int) -> dict:
            return {
                "anzahl": anzahl,
                "anteil": (anzahl / gesamt_kandidaten) if gesamt_kandidaten else None,
            }

        flaeche_kacheln = sum((x2 - x1) * (y2 - y1) for x1, y1, x2, y2 in grenzen)
        bericht = {
            "lauf_utc": lauf_utc,
            "fertig_utc": utc_now_iso(),
            "laufzeit_s": time.monotonic() - beginn,
            "segment": {
                "video": str(video),
                "gsr": str(gsr),
                "minuten": minuten,
                "frames": frames,
                "fps": fps,
                "dauer_s": frames / fps,
                "video_aufloesung": f"{video_breite}x{video_hoehe}",
                "gsr_aufloesung": f"{gsr_breite}x{gsr_hoehe}",
                "angleichung": angleichung_text,
                "skalierung": {"x": sx, "y": sy},
            },
            # Ohne den schweren Deep-Learning-Stack: die Sonde rechnet
            # ausschliesslich auf der CPU, und ein Geraet zu melden, an dem nie
            # gerechnet wurde, waere ein falsches Feld im Artefakt.
            "hardware": _hardware(None),
            "parameter": _parameterstand(config),
            "kacheln": {
                "spalten": config.tracking.kachelung.spalten,
                "zeilen": config.tracking.kachelung.zeilen,
                "ueberlappung_px": config.tracking.kachelung.ueberlappung_px,
                "grenzen": [list(grenze) for grenze in grenzen],
                "flaeche_px_je_frame": flaeche_kacheln,
                "anteil_frame_flaeche": (
                    flaeche_kacheln / (video_breite * video_hoehe)
                    if video_breite and video_hoehe
                    else None
                ),
                # Gelesen statt abgeschrieben: der Wert ist ein Literal im
                # Detektionspfad, und eine Kopie liefe beim naechsten Wechsel
                # dort still auseinander.
                "nms_iou_max": nms_iou_max,
            },
            "abtastung": {
                "video_fps": fps,
                "abtast_fps": sonde.abtast_fps,
                "frame_schritt": schritt,
                "dekodierte_frames": dekodiert,
                "ausgewertete_frames": ausgewertet,
                "hinweis": hinweis,
            },
            "kandidaten": {
                "gesamt": gesamt_kandidaten,
                "je_frame": _spanne(je_frame),
                "entdoppelt": summen["entdoppelt"],
                "verworfen": {
                    "zu_klein": summen["zu_klein"],
                    "zu_gross": summen["zu_gross"],
                    "zu_laenglich": summen["zu_laenglich"],
                },
            },
            "lage": {
                "status": "ungemessen" if polygon is None else "gemessen",
                "grund": lage_grund,
                "im_feld": None if polygon is None else _anteil(im_feld),
                "ausserhalb_feld": None if polygon is None else _anteil(ausserhalb),
                "in_grosser_komponente": _anteil(in_komponente),
            },
            "ortsfestigkeit": ortsfestigkeit(
                punkte, sonde.treffer_radius_px, ausgewertet
            ),
            "guete": guete,
            "herkunft": _herkunft(video, gsr),
        }
        md_pfad, json_pfad = _schreibe(stamm, bericht, _markdown(bericht))
    except (BallSondeFehler, AuswahlGateFehler, VisionConfigError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except ijson.JSONError as exc:
        print(
            f"Die GSR-Datei {gsr.name} laesst sich nicht bis zum Ende lesen: {exc}",
            file=sys.stderr,
        )
        return 2
    except (OSError, cv2.error) as exc:
        print(f"Ball-Sonde fehlgeschlagen: {exc}", file=sys.stderr)
        return 2
    print(f"Bericht: {md_pfad}")
    print(f"Rohzahlen: {json_pfad}")
    print(f"Guete: {guete['status']}")
    return 0
