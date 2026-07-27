"""Reine Kennzahlen-Aggregation (Story 8.3B/8.5): Track- und Team-Werte.

Diese Funktionen sind pure numpy/polars-Rechnungen ohne Frame-Zugriff und ohne
cv2/torch. Sie liegen in ``core``, weil sowohl die Pipeline (beim Voll-Lauf)
als auch die API (bei der On-Demand-Re-Aggregation einer Team-Korrektur, Story
8.5) sie brauchen, und ``core`` als Runtime-Dependency beider Seiten
cv2/torch-frei bleibt. Der einzige cv2-Nutzer, ``positionen()``, bleibt in
``pipeline/.../vision/kennzahlen.py``, das die hier definierten Symbole
re-exportiert.

Zwei Regeln tragen dieses Modul:

* **null heisst unbekannt, nie 0 (AR-11).** Ein Track mit einer einzigen
  Position hat keine ableitbare Geschwindigkeit — beide Werte sind null,
  nicht 0. Zeitraeume ohne erkannten Ball fliessen nicht in den Ballbesitz
  ein, sie werden nicht mit 0 aufgefuellt.
* **Geschwindigkeit ist der Punkt, an dem Naivitaet teuer wird.** Rohe
  Positionsdifferenzen aus fragmentierten Tracks summieren sich zu einer
  Distanz um ein Vielfaches zu hoch. Deshalb: fragmentweises Rechnen, damit
  keine Frame-Luecke per Luftlinie ueberbrueckt wird, Savitzky-Golay-
  Glaettung VOR der Differenz, echte ``zeit_s``-Differenz statt angenommener
  Framerate (``frame_schritt`` kann > 1 sein), und ein Plausibilitaets-Gate
  aus Geschwindigkeits- UND Beschleunigungs-Grenze, das Spruenge VERWIRFT
  statt sie auf 0 zu setzen. Die Zahl der verworfenen Schritte wird
  mitgeschrieben.

``numpy`` und ``polars`` kommen als Parameter herein (AD-6).
"""

from __future__ import annotations

from squadvector_core.vision import PITCH_BREITE_M, PITCH_LAENGE_M, VisionConfig

# Klassen-Vokabular der Tracks. Bewusst hier eigen und nicht aus tracking.py
# importiert: tracking.py importiert dieses Modul, ein Modul-Import in die
# Gegenrichtung waere ein Zirkel. Ein Test in
# pipeline/tests/test_vision_kennzahlen.py haelt beide Seiten gleich.
KLASSE_SPIELER = "spieler"
KLASSE_BALL = "ball"

# Spalten von calibration/positionen.parquet. Wie TRACKS_SPALTEN ist diese
# Liste ein Vertrag: keine player_id, keine Trikotnummer, kein Name (AR-5).
POSITIONEN_SPALTEN = (
    "frame",
    "zeit_s",
    "track_id",
    "klasse",
    "team",
    "x_m",
    "y_m",
    "angriffsrichtung",
)

# Spalten von metrics/track_kennzahlen.parquet.
TRACK_KENNZAHLEN_SPALTEN = (
    "track_id",
    "klasse",
    "team",
    "positionen",
    "distanz_m",
    "geschwindigkeit_schnitt_m_s",
    "geschwindigkeit_spitze_m_s",
    "sprints",
    "verworfene_schritte",
    "abdeckung",
)

# Unterscheidbarkeitsschwelle der Angriffsrichtung, keine Justierschraube:
# liegen die mittleren x beider Teams naeher beieinander als ein Meter, ist
# die Seite nicht bestimmbar und wird nicht geraten (AR-11).
_RICHTUNG_MIN_ABSTAND_M = 1.0

_TOR_MITTE_Y = PITCH_BREITE_M / 2.0
_GRUNDLINIEN = (0.0, PITCH_LAENGE_M)

OHNE_BALL_HINWEIS = (
    "In keinem verarbeiteten Frame wurde ein Ball erkannt. Ballbesitz, Pässe "
    "und Schüsse sind damit nicht messbar und bleiben null — sie werden nicht "
    "mit 0 aufgefüllt."
)


def _kennzahlen_schema(pl) -> dict:
    return {
        "track_id": pl.Int64,
        "klasse": pl.Utf8,
        "team": pl.Utf8,
        "positionen": pl.Int64,
        "distanz_m": pl.Float64,
        "geschwindigkeit_schnitt_m_s": pl.Float64,
        "geschwindigkeit_spitze_m_s": pl.Float64,
        "sprints": pl.Int64,
        "verworfene_schritte": pl.Int64,
        "abdeckung": pl.Float64,
    }


def angriffsrichtung(positionen, pl) -> dict:
    """Angriffsrichtung je Team aus den mittleren x-Positionen der Spieler.

    Das Team mit dem kleineren mittleren ``x_m`` steht links und greift
    damit nach rechts. Liegen beide Mittelwerte naeher als ein Meter
    beieinander, ist die Seite nicht unterscheidbar: beide Teams bekommen
    ``null`` statt einer geratenen Richtung (AR-11). Dasselbe gilt, wenn nur
    ein Team ueberhaupt Positionen hat.
    """
    spieler = positionen.filter(
        (pl.col("klasse") == KLASSE_SPIELER) & pl.col("team").is_not_null()
    )
    if spieler.height == 0:
        return {}
    mittel = (
        spieler.group_by("team").agg(pl.col("x_m").mean().alias("x_mittel")).sort("team")
    )
    namen = mittel["team"].to_list()
    werte = mittel["x_mittel"].to_list()
    if len(namen) != 2 or any(wert is None for wert in werte):
        return {name: None for name in namen}
    if abs(werte[0] - werte[1]) < _RICHTUNG_MIN_ABSTAND_M:
        return {name: None for name in namen}
    links = 0 if werte[0] < werte[1] else 1
    return {namen[links]: "rechts", namen[1 - links]: "links"}


# --- Track-Kennzahlen -------------------------------------------------------


def _savgol(werte, fenster: int, ordnung: int, np):
    """Savitzky-Golay-Glaettung in reinem numpy, Rand wie scipys ``mode="interp"``.

    Der gleitende Mittelwert ist Savitzky-Golay der Ordnung 0: er drueckt
    genau die lokalen Maxima weg, aus denen Spitzengeschwindigkeit und
    Sprint-Episoden entstehen. Ordnung 2 haelt sie und glaettet trotzdem das
    Positionsrauschen.

    Die Koeffizienten sind Zeilen der Pseudoinversen der Vandermonde-Matrix
    des Fensters: ``gewichte(t)`` wertet das ueber das Fenster gefittete
    Polynom an der Stelle ``t`` aus. Im Inneren liegt ``t`` in der
    Fenstermitte, an den Raendern wird dasselbe Rand-Polynom an der
    tatsaechlichen Stelle ausgewertet, und genau das ist scipys
    ``mode="interp"``.

    Das Fenster wird auf die groesste ungerade Laenge <= Reihenlaenge
    gekuerzt. Bleibt es unter 3 oder erreicht es die Ordnung nicht, gibt es
    nichts zu fitten und die Reihe kommt unveraendert zurueck.

    Kein scipy: dieses Modul liegt in ``core``, und ``core`` ist
    Runtime-Dependency der API (Story 8.5). Ein scipy-Import zoege den ganzen
    Stack ins Serving. Die Gleichheit mit
    ``scipy.signal.savgol_filter(..., mode="interp")`` haelt ein Test in
    pipeline/tests/test_vision_kennzahlen.py.
    """
    reihe = np.asarray(werte, dtype="float64")
    breite = min(int(fenster), reihe.size)
    if breite % 2 == 0:
        breite -= 1
    if breite < 3 or breite <= ordnung:
        return reihe
    halb = breite // 2
    basis = np.vander(np.arange(breite, dtype="float64"), ordnung + 1, increasing=True)
    inverse = np.linalg.pinv(basis)

    def gewichte(stellen):
        vander = np.vander(
            np.asarray(stellen, dtype="float64"), ordnung + 1, increasing=True
        )
        return vander @ inverse

    geglaettet = np.empty(reihe.size, dtype="float64")
    kern = gewichte([halb])[0]
    geglaettet[halb : reihe.size - halb] = np.convolve(reihe, kern[::-1], mode="valid")
    geglaettet[:halb] = gewichte(np.arange(halb)) @ reihe[:breite]
    geglaettet[reihe.size - halb :] = (
        gewichte(np.arange(breite - halb, breite)) @ reihe[reihe.size - breite :]
    )
    return geglaettet


def _fragmente(frames, frame_schritt: int) -> list[tuple[int, int]]:
    """Indexgrenzen der maximalen Laeufe mit genau ``frame_schritt`` Abstand.

    Eine Frame-Luecke bricht das Fragment. Ueber die Grenze hinweg wird
    nichts geglaettet, differenziert oder summiert: die Luftlinie einer
    Luecke entsteht damit gar nicht erst, statt sie hinterher zu verwerfen.
    Ein 18-Meter-Sprung ueber zwei Sekunden Luecke passiert jeden
    physikalisch sinnvollen Geschwindigkeits-Deckel, nur die Fragmentgrenze
    faengt ihn zuverlaessig.

    Die Grenzen sind halboffen: ``(von, bis)`` meint ``[von, bis)``.
    """
    grenzen: list[tuple[int, int]] = []
    start = 0
    for stelle in range(1, len(frames)):
        if frames[stelle] - frames[stelle - 1] != frame_schritt:
            grenzen.append((start, stelle))
            start = stelle
    if start < len(frames):
        grenzen.append((start, len(frames)))
    return grenzen


def _sprints(tempo, dt, gehalten, config: VisionConfig) -> int:
    """Zahl der Episoden ueber der Sprint-Schwelle mit Mindestdauer.

    Gezaehlt wird je Episode einmal, nicht je Schritt. Ein verworfener oder
    nicht messbarer Schritt bricht die Episode: was dazwischen passiert ist,
    ist unbekannt und wird nicht ueberbrueckt.
    """
    aggregation = config.aggregation
    schnell = gehalten & (tempo >= aggregation.sprint_min_geschwindigkeit_m_s)
    anzahl = 0
    dauer = 0.0
    gezaehlt = False
    for stelle in range(len(schnell)):
        if not schnell[stelle]:
            dauer, gezaehlt = 0.0, False
            continue
        dauer += float(dt[stelle])
        if not gezaehlt and dauer >= aggregation.sprint_min_dauer_s:
            anzahl += 1
            gezaehlt = True
    return anzahl


def track_kennzahlen(positionen, config: VisionConfig, frames_verarbeitet: int, np, pl):
    """Physische Kennzahlen je anonymem Track.

    ``abdeckung`` ist der Anteil der verarbeiteten Frames, in denen dieser
    Track existiert. Das ist NICHT die Track-Abdeckung des Auswahl-Gates
    (die misst gegen Ground Truth, die es zur Laufzeit nicht gibt) — der
    Unterschied steht als ``definition`` in ``quality/guete.json``.

    Schritte ohne messbare Zeitdifferenz (``zeit_s`` null, weil die
    Framerate unbekannt ist) zaehlen NICHT als verworfen: sie sind nicht
    unplausibel, sondern nicht bewertbar.

    Gerechnet wird FRAGMENTWEISE (Story 8.6): eine Frame-Luecke bricht das
    Fragment, ueber die Grenze hinweg wird weder geglaettet noch
    differenziert noch summiert. Innerhalb eines Fragments verwirft das
    Plausibilitaets-Gate jeden Schritt ueber der Geschwindigkeits- ODER der
    Beschleunigungs-Grenze, ohne ihn zu ersetzen.
    """
    aggregation = config.aggregation
    frame_schritt = config.tracking.frame_schritt
    schema = _kennzahlen_schema(pl)
    if positionen.height == 0:
        return pl.DataFrame(schema=schema)
    zeilen = []
    for (track_id,), gruppe in positionen.group_by(["track_id"], maintain_order=True):
        gruppe = gruppe.sort("frame")
        team = gruppe["team"].drop_nulls()
        kopf = {
            "track_id": int(track_id),
            "klasse": gruppe["klasse"][0],
            "team": team[0] if team.len() else None,
            "positionen": gruppe.height,
            "abdeckung": (
                gruppe.height / frames_verarbeitet if frames_verarbeitet > 0 else None
            ),
        }
        x_roh = gruppe["x_m"].to_numpy()
        y_roh = gruppe["y_m"].to_numpy()
        zeit = gruppe["zeit_s"].to_numpy().astype("float64")
        if gruppe.height < 2:
            # Eine einzige Position: keine Bewegung ableitbar. Die Distanz ist
            # gemessene 0.0, die Geschwindigkeiten sind unbekannt (AR-11).
            zeilen.append(
                {
                    **kopf,
                    "distanz_m": 0.0,
                    "geschwindigkeit_schnitt_m_s": None,
                    "geschwindigkeit_spitze_m_s": None,
                    "sprints": 0,
                    "verworfene_schritte": 0,
                }
            )
            continue
        distanz = 0.0
        gehaltene_zeit = 0.0
        spitze = None
        sprints = 0
        verworfen = 0
        for von, bis in _fragmente(gruppe["frame"].to_list(), frame_schritt):
            if bis - von < 2:
                continue
            x = _savgol(
                x_roh[von:bis],
                aggregation.glaettung_fenster_frames,
                aggregation.glaettung_ordnung,
                np,
            )
            y = _savgol(
                y_roh[von:bis],
                aggregation.glaettung_fenster_frames,
                aggregation.glaettung_ordnung,
                np,
            )
            strecke = np.hypot(np.diff(x), np.diff(y))
            dt = np.diff(zeit[von:bis])
            messbar = np.isfinite(dt) & (dt > 0) & np.isfinite(strecke)
            tempo = np.zeros_like(strecke)
            np.divide(strecke, dt, out=tempo, where=messbar)
            tempo_ok = messbar & (tempo <= aggregation.max_geschwindigkeit_m_s)
            # Die Beschleunigung wird nur zwischen zwei Nachbarschritten
            # bewertet, die BEIDE den Geschwindigkeits-Deckel halten. Hinter
            # einem tempo-verworfenen Schritt gibt es keine brauchbare
            # Referenz, dort greift nur der Deckel.
            #
            # Zwei blinde Stellen, bewusst und nicht als Deckung zu lesen:
            # Der ERSTE Schritt eines Fragments hat keinen Vorgaenger, seine
            # Beschleunigung ist nicht bewertbar (``paar[0]`` bleibt False) —
            # bei einem Median von vier Frames je Fragment ist das ein
            # erheblicher Anteil aller Schritte. Und hinter einem
            # beschleunigungs-verworfenen Schritt wird weiter gemessen: der
            # Rueckweg auf normales Tempo reisst die Grenze genauso und faellt
            # mit. Beides folgt der I/O-Matrix der Spec, die jeden Schritt
            # ueber der Grenze verwirft, ohne Ausnahme fuer den Nachbarn.
            #
            # Geteilt wird durch ``dt`` des Schritts, nicht durch den Abstand
            # der Intervall-Mittelpunkte. Innerhalb eines Fragments liegen die
            # Frames konstant ``frame_schritt`` auseinander, damit ist ``dt``
            # konstant und beide Nenner fallen zusammen.
            paar = np.zeros(len(tempo), dtype=bool)
            paar[1:] = tempo_ok[1:] & tempo_ok[:-1]
            aenderung = np.zeros(len(tempo), dtype="float64")
            np.divide(
                np.abs(np.diff(tempo, prepend=0.0)), dt, out=aenderung, where=paar
            )
            gehalten = tempo_ok & ~(
                paar & (aenderung > aggregation.max_beschleunigung_m_s2)
            )
            distanz += float(strecke[gehalten].sum())
            gehaltene_zeit += float(dt[gehalten].sum())
            if gehalten.any():
                schnellster = float(tempo[gehalten].max())
                spitze = schnellster if spitze is None else max(spitze, schnellster)
            sprints += _sprints(tempo, dt, gehalten, config)
            verworfen += int((messbar & ~gehalten).sum())
        zeilen.append(
            {
                **kopf,
                "distanz_m": distanz,
                "geschwindigkeit_schnitt_m_s": (
                    distanz / gehaltene_zeit if gehaltene_zeit > 0 else None
                ),
                "geschwindigkeit_spitze_m_s": spitze,
                "sprints": sprints,
                "verworfene_schritte": verworfen,
            }
        )
    return pl.DataFrame(zeilen, schema=schema).sort("track_id")


# --- Team-Kennzahlen --------------------------------------------------------


def _besitz(positionen, config: VisionConfig, baelle, pl):
    """Je Ball-Frame der naechste Spieler innerhalb ``ballbesitz_max_abstand_m``.

    Ist kein Spieler nah genug, bleibt der Frame ohne Besitzer: der Ball
    liegt frei oder ist in der Luft, und geraten wird nicht.
    """
    spieler = positionen.filter(pl.col("klasse") == KLASSE_SPIELER)
    if spieler.height == 0:
        return pl.DataFrame(
            schema={
                "frame": pl.Int64,
                "zeit_s": pl.Float64,
                "track_id": pl.Int64,
                "team": pl.Utf8,
                "ball_x": pl.Float64,
                "ball_y": pl.Float64,
            }
        )
    ball_spalten = baelle.select(
        "frame",
        pl.col("x_m").alias("ball_x"),
        pl.col("y_m").alias("ball_y"),
    )
    return (
        spieler.join(ball_spalten, on="frame", how="inner")
        .with_columns(
            (
                (pl.col("x_m") - pl.col("ball_x")) ** 2
                + (pl.col("y_m") - pl.col("ball_y")) ** 2
            )
            .sqrt()
            .alias("abstand")
        )
        .filter(pl.col("abstand") <= config.aggregation.ballbesitz_max_abstand_m)
        .sort(["frame", "abstand"])
        .group_by("frame", maintain_order=True)
        .agg(
            pl.col("zeit_s").first(),
            pl.col("track_id").first(),
            pl.col("team").first(),
            pl.col("ball_x").first(),
            pl.col("ball_y").first(),
        )
        .sort("frame")
    )


def _episoden(zuordnung) -> list[dict]:
    """Zusammenhaengende Besitz-Abschnitte desselben Tracks."""
    episoden: list[dict] = []
    for zeile in zuordnung.iter_rows(named=True):
        if episoden and episoden[-1]["track_id"] == zeile["track_id"]:
            episoden[-1].update(
                zeit_ende=zeile["zeit_s"],
                x_ende=zeile["ball_x"],
                y_ende=zeile["ball_y"],
                frames=episoden[-1]["frames"] + 1,
            )
            continue
        episoden.append(
            {
                "track_id": zeile["track_id"],
                "team": zeile["team"],
                "zeit_start": zeile["zeit_s"],
                "zeit_ende": zeile["zeit_s"],
                "x_start": zeile["ball_x"],
                "y_start": zeile["ball_y"],
                "x_ende": zeile["ball_x"],
                "y_ende": zeile["ball_y"],
                "frames": 1,
            }
        )
    return episoden


def _zaehle_pro_team(ereignisse) -> dict:
    """Ereignisse je Team zaehlen; Ereignisse ohne Team (``None``) fliessen nicht ein."""
    gezaehlt: dict = {}
    for ereignis in ereignisse:
        team = ereignis["team"]
        if team is not None:
            gezaehlt[team] = gezaehlt.get(team, 0) + 1
    return gezaehlt


def _pass_ereignisse(episoden, config: VisionConfig, np) -> list[dict]:
    """Besitzerwechsel innerhalb desselben Teams als Pass-Ereignis.

    Zeitstempel ist der Abspiel-Moment (Ende der abgebenden Episode). Das Gate
    (Story 8.3B) matcht diese Ereignisse gegen die annotierten BAS-Zeiten.
    """
    aggregation = config.aggregation
    ereignisse: list[dict] = []
    for vorher, nachher in zip(episoden, episoden[1:]):
        if vorher["team"] is None or vorher["team"] != nachher["team"]:
            continue
        if vorher["zeit_ende"] is None or nachher["zeit_start"] is None:
            continue
        dauer = nachher["zeit_start"] - vorher["zeit_ende"]
        if dauer < 0 or dauer > aggregation.pass_max_dauer_s:
            continue
        weg = float(
            np.hypot(
                nachher["x_start"] - vorher["x_ende"],
                nachher["y_start"] - vorher["y_ende"],
            )
        )
        if weg < aggregation.pass_min_distanz_m:
            continue
        ereignisse.append(
            {"typ": "pass", "zeit_s": vorher["zeit_ende"], "team": vorher["team"]}
        )
    return ereignisse


def _trifft_tor(x: float, y: float, richtung, reichweite: float, config: VisionConfig, np) -> bool:
    """Kreuzt die geradlinige Verlaengerung eine Grundlinie im Tor?"""
    laenge = float(np.hypot(richtung[0], richtung[1]))
    if laenge <= 0.0:
        return False
    ex, ey = richtung[0] / laenge, richtung[1] / laenge
    if abs(ex) < 1e-9:
        return False
    for linie in _GRUNDLINIEN:
        strecke = (linie - x) / ex
        if strecke <= 0.0 or strecke > reichweite:
            continue
        if abs(y + ey * strecke - _TOR_MITTE_Y) <= config.aggregation.tor_halbbreite_m:
            return True
    return False


def _schuss_ereignisse(baelle, episoden, config: VisionConfig, np) -> tuple[list[dict], int]:
    """Schnelle Ballwege, deren Verlaengerung ins Tor zeigt.

    Ein Schuss ist ein zusammenhaengender Lauf qualifizierender Schritte,
    nicht jeder einzelne Schritt: sonst zaehlte ein Schuss so oft, wie der
    Ball auf dem Weg zum Tor detektiert wurde. Rueckgabe: die Schuss-Ereignisse
    mit Zeitstempel plus die Zahl der Schuesse ohne zuordenbaren Besitzer
    (``team`` = ``None``), damit ein Schuss ohne letzten Besitzer nicht still
    verloren geht.
    """
    aggregation = config.aggregation
    zeit = baelle["zeit_s"].to_numpy().astype("float64")
    x = baelle["x_m"].to_numpy()
    y = baelle["y_m"].to_numpy()
    if len(zeit) < 2:
        return [], 0
    dt = np.diff(zeit)
    dx, dy = np.diff(x), np.diff(y)
    messbar = np.isfinite(dt) & (dt > 0)
    tempo = np.zeros_like(dt)
    np.divide(np.hypot(dx, dy), dt, out=tempo, where=messbar)
    ereignisse: list[dict] = []
    ohne_team = 0
    im_lauf = False
    for stelle in range(len(dt)):
        treffer = bool(
            messbar[stelle]
            and tempo[stelle] >= aggregation.schuss_min_geschwindigkeit_m_s
            and _trifft_tor(
                float(x[stelle + 1]),
                float(y[stelle + 1]),
                (float(dx[stelle]), float(dy[stelle])),
                float(tempo[stelle]) * aggregation.schuss_max_dauer_s,
                config,
                np,
            )
        )
        if not treffer:
            im_lauf = False
            continue
        if im_lauf:
            continue
        im_lauf = True
        team = _team_zum_zeitpunkt(episoden, zeit[stelle])
        if team is None:
            ohne_team += 1
        ereignisse.append(
            {"typ": "schuss", "zeit_s": float(zeit[stelle]), "team": team}
        )
    return ereignisse, ohne_team


def _team_zum_zeitpunkt(episoden, zeitpunkt) -> str | None:
    """Team des letzten Besitzers bis einschliesslich ``zeitpunkt``."""
    treffer = None
    for episode in episoden:
        if episode["zeit_start"] is None or episode["zeit_start"] > zeitpunkt:
            break
        treffer = episode["team"]
    return treffer


def _baelle_je_frame(positionen, pl):
    """Ein Ball-Eintrag je Frame (der erste Ball-Track), zeitlich sortiert."""
    return (
        positionen.filter(pl.col("klasse") == KLASSE_BALL)
        .sort(["frame", "track_id"])
        .group_by("frame", maintain_order=True)
        .agg(pl.col("zeit_s").first(), pl.col("x_m").first(), pl.col("y_m").first())
        .sort("frame")
    )


def erkenne_ereignisse(positionen, config: VisionConfig, np, pl) -> list[dict]:
    """Erkannte Pass- und Schuss-Ereignisse mit Zeitstempel, zeitlich sortiert.

    Die einzige Quelle der Heuristik: ``team_kennzahlen`` zaehlt daraus, das
    8.3B-Gate matcht dieselben Ereignisse gegen die annotierten BAS-Zeiten.
    Jedes Ereignis: ``{"typ": "pass"|"schuss", "zeit_s": float, "team": str|None}``.
    """
    baelle = _baelle_je_frame(positionen, pl)
    if baelle.height == 0:
        return []
    episoden = _episoden(_besitz(positionen, config, baelle, pl))
    schuesse, _ = _schuss_ereignisse(baelle, episoden, config, np)
    ereignisse = _pass_ereignisse(episoden, config, np) + schuesse
    return sorted(ereignisse, key=lambda e: e["zeit_s"])


def team_kennzahlen(positionen, config: VisionConfig, frames_verarbeitet: int, np, pl) -> dict:
    """Ballbesitz, Paesse und Schuesse je Team plus die Ball-Abdeckung.

    Der Ballbesitz-Anteil rechnet AUSSCHLIESSLICH ueber die Frames mit
    team-zugeordnetem Besitzer. Frames ohne erkannten Ball fliessen nicht ein
    und werden nicht mit 0 aufgefuellt; ihr Anteil steht als
    ``ball_abdeckung_anteil`` daneben (AR-11). ``ball_abdeckung_anteil`` teilt
    durch ``frames_verarbeitet`` (nicht durch die Zahl der Frames mit einem
    ueberlebenden Track): auf duennem Material tragen viele verarbeitete Frames
    keine Detektion, und dieselbe Basis wie ``track_kennzahlen.abdeckung`` haelt
    die zwei Abdeckungszahlen in ``guete.json`` vergleichbar.

    Ohne jede Ball-Zeile sind Ballbesitz, Paesse und Schuesse ``null`` und
    der Rueckgabewert traegt einen deutschen ``hinweis``.
    """
    teams = sorted(
        team
        for team in positionen.filter(pl.col("klasse") == KLASSE_SPIELER)["team"]
        .unique()
        .to_list()
        if team is not None
    )
    baelle = _baelle_je_frame(positionen, pl)
    if baelle.height == 0:
        return {
            "frames_verarbeitet": frames_verarbeitet,
            "frames_mit_ball": 0,
            "frames_mit_ballbesitz": 0,
            "ball_abdeckung_anteil": (0.0 if frames_verarbeitet > 0 else None),
            "schuesse_ohne_team": 0,
            "teams": [
                {
                    "team": team,
                    "ballbesitz_anteil": None,
                    "ballbesitz_frames": 0,
                    "paesse": None,
                    "schuesse": None,
                }
                for team in teams
            ],
            "hinweis": OHNE_BALL_HINWEIS,
        }

    zuordnung = _besitz(positionen, config, baelle, pl)
    episoden = _episoden(zuordnung)
    pass_ereignisse = _pass_ereignisse(episoden, config, np)
    schuss_ereignisse, ohne_team = _schuss_ereignisse(baelle, episoden, config, np)
    paesse = _zaehle_pro_team(pass_ereignisse)
    schuesse = _zaehle_pro_team(schuss_ereignisse)
    # Nenner des Ballbesitz-Anteils sind NUR team-zugeordnete Besitz-Frames:
    # ein Besitzer ohne Team (detektionen_ohne_team) laesst die Anteile sonst
    # mit einem unerklaerten Rest unter 1 summieren. Ein Frame mit team-losem
    # naechsten Spieler zaehlt nicht als zugeordneter Besitz (AR-11).
    mit_team = zuordnung.filter(pl.col("team").is_not_null())
    besitz_frames = mit_team.height
    gezaehlt = mit_team.group_by("team").len()
    je_team = dict(zip(gezaehlt["team"].to_list(), gezaehlt["len"].to_list()))
    return {
        "frames_verarbeitet": frames_verarbeitet,
        "frames_mit_ball": baelle.height,
        "frames_mit_ballbesitz": besitz_frames,
        "ball_abdeckung_anteil": (
            baelle.height / frames_verarbeitet if frames_verarbeitet > 0 else None
        ),
        "schuesse_ohne_team": ohne_team,
        "teams": [
            {
                "team": team,
                # Kein team-zugeordneter Besitz-Frame: 0/0 ist nicht bewertbar
                # und damit null. Ein Team MIT Nenner, das nie am Ball war, hat
                # dagegen gemessene 0.0.
                "ballbesitz_anteil": (
                    je_team.get(team, 0) / besitz_frames if besitz_frames else None
                ),
                "ballbesitz_frames": je_team.get(team, 0),
                "paesse": paesse.get(team, 0),
                "schuesse": schuesse.get(team, 0),
            }
            for team in teams
        ],
        "hinweis": None,
    }
