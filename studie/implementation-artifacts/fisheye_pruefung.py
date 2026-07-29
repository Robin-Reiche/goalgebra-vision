"""Vergleicht Kalibrier-Modellklassen out-of-sample gegen die GSR-Platzkoordinaten.

Anlass: SoccerTrack v2, der Datensatz aus dem unser Referenzmaterial stammt
(ATTRIBUTION.md, Spiel 117092), kalibriert dasselbe Panorama ZWEISTUFIG:
erst cv2.fisheye entzerren, dann EINE Homographie
(src/calibration/generate_calibration_mappings.py, MIT). Unsere Pipeline hat
keinen Entzerrungsschritt und faengt die Verzeichnung stattdessen mit
stueckweisen x-Streifen auf.

Die Frage dieser Messung: schlaegt "entzerren plus eine Homographie" das
Streifen-Modell? Falls ja, ist das Streifen-Modell eine Kruecke fuer ein
fehlendes Kameramodell und kann weg.

Gemessen wird ausschliesslich OUT-OF-SAMPLE: gefittet auf der einen Haelfte
der 11.880 GSR-Paare, bewertet auf der anderen.
"""

import json
import statistics
import sys

import cv2
import numpy as np
from scipy.optimize import minimize_scalar

PITCH_LAENGE_M, PITCH_BREITE_M = 105.0, 68.0
SEED = 20260729


def spanne(werte):
    s = sorted(float(w) for w in werte if np.isfinite(w))
    if not s:
        return {"median": None, "p90": None, "p99": None, "anzahl": 0}
    return {
        "median": round(statistics.median(s), 4),
        "p90": round(s[min(len(s) - 1, int(0.90 * len(s)))], 4),
        "p99": round(s[min(len(s) - 1, int(0.99 * len(s)))], 4),
        "anzahl": len(s),
    }


def anwenden(H, punkte):
    hom = np.column_stack((punkte, np.ones(len(punkte))))
    roh = hom @ np.asarray(H, dtype="float64").T
    w = np.where(np.abs(roh[:, 2]) < 1e-12, np.nan, roh[:, 2])
    return roh[:, :2] / w[:, None]


def fitte_bild_nach_pitch(px, meter, toleranz_px=8.0):
    """Wie im Repo: Pitch -> Bild fitten (Toleranz in Pixeln), dann invertieren."""
    if len(px) < 4:
        return None
    H, _ = cv2.findHomography(
        meter.astype("float64"), px.astype("float64"), cv2.RANSAC, toleranz_px
    )
    if H is None or not np.all(np.isfinite(H)):
        return None
    try:
        Hi = np.linalg.inv(H)
    except np.linalg.LinAlgError:
        return None
    return Hi if np.all(np.isfinite(Hi)) else None


def fehler(H, px, soll):
    ist = anwenden(H, px)
    return np.hypot(ist[:, 0] - soll[:, 0], ist[:, 1] - soll[:, 1])


# --- Modellklassen ----------------------------------------------------------


def modell_global(px_tr, m_tr, px_te):
    H = fitte_bild_nach_pitch(px_tr, m_tr)
    return (lambda p: anwenden(H, p)) if H is not None else None


def modell_streifen(anzahl):
    """Stueckweise Homographie ueber x-Streifen im BILD, harte Zuordnung.

    Bewusst ohne die Rand-Mischung des Repos: gemessen wird die Modellklasse,
    nicht die Glaettung. Die Mischung kann den Fehler nur verkleinern, der
    Vergleich ist damit konservativ zugunsten der Streifen.
    """

    def bauen(px_tr, m_tr, px_te):
        lo, hi = px_tr[:, 0].min(), px_tr[:, 0].max()
        grenzen = np.linspace(lo, hi, anzahl + 1)
        grenzen[0], grenzen[-1] = -np.inf, np.inf
        global_H = fitte_bild_nach_pitch(px_tr, m_tr)
        teile = []
        for i in range(anzahl):
            maske = (px_tr[:, 0] >= grenzen[i]) & (px_tr[:, 0] < grenzen[i + 1])
            H = fitte_bild_nach_pitch(px_tr[maske], m_tr[maske]) if maske.sum() >= 6 else None
            teile.append(H if H is not None else global_H)
        if global_H is None:
            return None

        def projiziere(p):
            aus = np.full((len(p), 2), np.nan)
            for i in range(anzahl):
                maske = (p[:, 0] >= grenzen[i]) & (p[:, 0] < grenzen[i + 1])
                if maske.any():
                    aus[maske] = anwenden(teile[i], p[maske])
            return aus

        return projiziere

    return bauen


def entzerre_division(p, lam, zentrum):
    """Divisionsmodell (Fitzgibbon 2001): x_u = x_d / (1 + lam * r^2).

    Ein Parameter, in Bildkoordinaten normiert. Robuster als
    cv2.fisheye.calibrate auf einer einzigen planaren Ansicht, wo das
    Kameramodell schlecht gestellt ist.
    """
    d = p - zentrum
    r2 = (d ** 2).sum(axis=1) / (zentrum ** 2).sum()
    return zentrum + d / (1.0 + lam * r2)[:, None]


def modell_division(px_tr, m_tr, px_te, zentrum):
    """Radiale Entzerrung plus EINE Homographie, lam auf dem Trainingsteil gesucht."""

    def kosten(lam):
        H = fitte_bild_nach_pitch(entzerre_division(px_tr, lam, zentrum), m_tr)
        if H is None:
            return 1e9
        f = fehler(H, entzerre_division(px_tr, lam, zentrum), m_tr)
        f = f[np.isfinite(f)]
        return float(np.median(f)) if len(f) else 1e9

    opt = minimize_scalar(kosten, bounds=(-0.9, 3.0), method="bounded",
                          options={"xatol": 1e-4})
    lam = float(opt.x)
    H = fitte_bild_nach_pitch(entzerre_division(px_tr, lam, zentrum), m_tr)
    if H is None:
        return None, None
    return (lambda p: anwenden(H, entzerre_division(p, lam, zentrum))), lam


def modell_fisheye(px_tr, m_tr, bildgroesse):
    """Genau die Kette der Datensatz-Autoren: fisheye.calibrate, dann Homographie."""
    obj = np.zeros((1, len(m_tr), 3), dtype="float64")
    obj[0, :, :2] = m_tr
    img = px_tr.reshape(1, -1, 2).astype("float64")
    K = np.zeros((3, 3))
    D = np.zeros((4, 1))
    flags = (
        cv2.fisheye.CALIB_RECOMPUTE_EXTRINSIC
        + cv2.fisheye.CALIB_FIX_SKEW
        + cv2.fisheye.CALIB_FIX_K3
        + cv2.fisheye.CALIB_FIX_K4
    )
    kriterien = (cv2.TermCriteria_COUNT + cv2.TermCriteria_EPS, 100, 1e-6)
    try:
        _rms, K, D, _r, _t = cv2.fisheye.calibrate(
            [obj], [img], bildgroesse, K, D, None, None, flags=flags, criteria=kriterien
        )
    except cv2.error as e:
        return None, str(e)
    neu = cv2.fisheye.estimateNewCameraMatrixForUndistortRectify(
        K, D, bildgroesse, np.eye(3), balance=1
    )

    def entzerre(p):
        return cv2.fisheye.undistortPoints(
            p.reshape(-1, 1, 2).astype("float64"), K, D, P=neu
        ).reshape(-1, 2)

    H = fitte_bild_nach_pitch(entzerre(px_tr), m_tr)
    if H is None:
        return None, "Homographie nach Entzerrung fehlgeschlagen"
    return (lambda p: anwenden(H, entzerre(p))), None


# --- Lauf -------------------------------------------------------------------


def main() -> int:
    ernte = json.loads(open(sys.argv[1], encoding="utf-8").read())
    paare = ernte["kalibrier_paare"]["paare"]
    px = np.asarray([[p[0], p[1]] for p in paare], dtype="float64")
    gsr = np.asarray([[p[2], p[3]] for p in paare], dtype="float64")
    # Belegte Konvention aus befunde-kalibrierung-out-of-sample-2026-07-28.md
    meter = np.stack([gsr[:, 0] + PITCH_LAENGE_M / 2, PITCH_BREITE_M / 2 - gsr[:, 1]], axis=1)

    bildgroesse = (3840, 1906)  # ATTRIBUTION.md: korrigierte reale Aufloesung
    zentrum = np.asarray([bildgroesse[0] / 2.0, bildgroesse[1] / 2.0])

    rng = np.random.default_rng(SEED)
    misch = rng.permutation(len(px))
    schnitt = len(px) // 2
    tr, te = misch[:schnitt], misch[schnitt:]
    px_tr, m_tr, px_te, m_te = px[tr], meter[tr], px[te], meter[te]
    print(f"{len(px)} Paare, {len(tr)} gefittet, {len(te)} bewertet\n")

    ergebnis = {"paare": len(px), "fit": len(tr), "test": len(te), "modelle": {}}

    def buche(name, proj, zusatz=None):
        if proj is None:
            ergebnis["modelle"][name] = {"fehler": zusatz or "Fit fehlgeschlagen"}
            print(f"  {name:34s} FEHLGESCHLAGEN  {zusatz or ''}")
            return
        ist = proj(px_te)
        f = np.hypot(ist[:, 0] - m_te[:, 0], ist[:, 1] - m_te[:, 1])
        s = spanne(f)
        if zusatz:
            s["parameter"] = zusatz
        ergebnis["modelle"][name] = s
        print(f"  {name:34s} Median {s['median']:7.3f} m   p90 {s['p90']:7.3f}   "
              f"p99 {s['p99']:8.3f}   n={s['anzahl']}")

    print("Modellklassen, alle out-of-sample bewertet:")
    buche("global (1 Homographie)", modell_global(px_tr, m_tr, px_te))
    for k in (3, 6, 8):
        buche(f"streifen x{k}", modell_streifen(k)(px_tr, m_tr, px_te))

    proj, lam = modell_division(px_tr, m_tr, px_te, zentrum)
    buche("radial (Division) + 1 Homographie", proj, {"lambda": round(lam, 5)} if lam else None)

    proj, fehlermeldung = modell_fisheye(px_tr, m_tr, bildgroesse)
    buche("fisheye (wie SoccerTrack) + 1 Homogr.", proj, fehlermeldung)

    # Kombination: entzerren UND Streifen. Zeigt, ob nach der Entzerrung noch
    # ein stueckweiser Rest uebrig bleibt (also ein echter Stitch-Sprung).
    if lam is not None:
        entzerrt_tr = entzerre_division(px_tr, lam, zentrum)
        for k in (3, 6):
            bauer = modell_streifen(k)(entzerrt_tr, m_tr, None)
            if bauer is not None:
                buche(f"radial + streifen x{k}",
                      lambda p, b=bauer, l=lam: b(entzerre_division(p, l, zentrum)))

    open(sys.argv[2], "w", encoding="utf-8").write(
        json.dumps(ergebnis, ensure_ascii=False, indent=2)
    )
    print(f"\n-> {sys.argv[2]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
