"""Waehlt aus den Kandidaten der Ball-Sonde den Ball, ueber Bewegung allein.

Phase B des Selektor-Versuchs. Die Sonde FINDET den Ball (Recall 0,932 bei
50 px, ``befund-ball-kandidaten-recall-2026-07-29.md``), sie liefert dabei aber
969 Kandidaten je Frame. Gesucht ist der Diskriminator, nicht der Detektor.

Verfahren: Viterbi ueber Paar-Zustaende. Ein Zustand ist ein Kandidatenpaar
(Frame t-1, Frame t) und traegt damit Ort UND Geschwindigkeit. Der Uebergang
(i,j) -> (j,k) kostet die Beschleunigung, also den Bruch in der Bewegung.

Drei Entscheidungen, die das Verfahren praegen:

1. **Die Beschleunigung wird gekappt, nicht begrenzt.** Die Ground-Truth sitzt
   auf Ballkontakten, also genau auf den Momenten groesster Beschleunigung. Ein
   harter Beschleunigungs-Deckel wuerde den Pfad ausgerechnet dort reissen, wo
   gemessen wird. Mit einer Kappung zahlt ein echter Schuss den Deckel einmal,
   ein zappelnder Fehlfund zahlt ihn in jedem Frame.

2. **Stillstand kostet.** Ohne diesen Term ist der billigste Pfad ein
   ortsfester Fehlfund: stillstehen hat Beschleunigung null. Genau so einen
   Fehlfund weist der Sonden-Bericht aus (staerkste Rasterzelle 12.129
   Kandidaten). Der Term ist der Unterschied zwischen "glatt" und "bewegt".

3. **Ein Ball, ein Pfad.** Reisst die Kandidatenkette, startet der Pfad neu und
   der Bruch wird gezaehlt, statt ihn zu ueberbruecken.

Bewertet wird gegen dieselben 370 Ballkontakte wie der Kandidaten-Recall, mit
denselben Radien. Die Obergrenze ist der dort gemessene Recall, nicht 1,0.

Aufruf:
    python ball_selektor.py <kandidaten.f32> <ground-truth.json> <ziel.json>
"""

from __future__ import annotations

import itertools
import json
import statistics
import sys
import time
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

SPALTEN = 6
RADIEN_PX = (24.0, 50.0, 100.0, 200.0)
# Nachbarn je Kandidat im naechsten Frame. Erwartet werden rund 6 bei 969
# Kandidaten auf 3840x1906 und 150 px Radius, 16 ist die Reserve nach oben.
NACHBARN = 16


def lade_kandidaten(pfad: Path) -> tuple[np.ndarray, dict[int, tuple[int, int]]]:
    """Der Dump als Array plus die Zeilenspanne je Frame.

    Der Dump ist nach Frame sortiert, weil er in Frame-Reihenfolge geschrieben
    wurde. Die Spannen entstehen deshalb ohne Sortierung.
    """
    roh = np.fromfile(pfad, dtype=np.float32)
    if roh.size % SPALTEN:
        raise SystemExit(f"{pfad}: {roh.size} Werte sind kein Vielfaches von {SPALTEN}")
    daten = roh.reshape(-1, SPALTEN)
    frames = daten[:, 0].astype(np.int64)
    grenzen = np.flatnonzero(np.diff(frames)) + 1
    starts = np.concatenate(([0], grenzen))
    enden = np.concatenate((grenzen, [len(frames)]))
    spannen = {int(frames[s]): (int(s), int(e)) for s, e in zip(starts, enden)}
    return daten, spannen


def viterbi(
    frames: list[int],
    punkte: dict[int, np.ndarray],
    *,
    gatter_px: float,
    kappung_px: float,
    min_schritt_px: float,
    stillstand_gewicht: float,
    log_flaechen: dict[int, np.ndarray] | None = None,
    ziel_log_flaeche: float = 0.0,
    groessen_gewicht: float = 0.0,
) -> tuple[dict[int, int], int, float]:
    """Der billigste Pfad durch die Kandidaten. Gibt Frame -> Kandidatenindex.

    Zustaende sind Paare (i, j): i ist der Kandidatenindex im vorigen Frame,
    j der im aktuellen. Damit traegt jeder Zustand eine Geschwindigkeit, und
    der Uebergang kann die Beschleunigung bepreisen.

    Dritter Rueckgabewert ist der Anteil der Kandidaten, bei denen der
    NACHBARN-Deckel gebunden hat. Wo er bindet, ist das Gatter nicht mehr der
    Radius, sondern die K naechsten, und das Ergebnis ist eine Untergrenze
    statt einer Messung des Radius. Deshalb wird er gezaehlt und berichtet.
    """
    wahl: dict[int, int] = {}
    brueche = 0
    gesaettigt = 0
    kandidaten_gesehen = 0

    def hole_nachbarn(a: int, b: int) -> np.ndarray:
        """Die K naechsten Kandidaten in Frame b zu jedem Kandidaten in Frame a.

        Bewusst je Schritt gerechnet und nicht vorgehalten: ueber 5.400 Frames
        mal 969 Kandidaten mal 16 Nachbarn waeren das mehrere hundert MB, und
        jeder Eintrag wird genau einmal gebraucht. Der Baumbau ist dagegen
        billig. query mit distance_upper_bound liefert fuer fehlende Nachbarn
        den Index n (ausserhalb) und Abstand inf, das ist die Maske.
        """
        pb = punkte[b]
        _abstand, index = cKDTree(pb).query(
            punkte[a], k=min(NACHBARN, len(pb)), distance_upper_bound=gatter_px
        )
        return index[:, None] if index.ndim == 1 else index

    # Zustaende des aktuellen Schritts.
    si = np.empty(0, dtype=np.int64)  # Index im Frame t-1
    sj = np.empty(0, dtype=np.int64)  # Index im Frame t
    sk = np.empty(0, dtype=np.float64)  # aufgelaufene Kosten
    rueckweg: list[tuple[np.ndarray, np.ndarray, np.ndarray]] = []
    schritt_frames: list[tuple[int, int]] = []
    # Zu jedem Neustart die Kosten des Schritts davor. Der Rueckweg braucht sie,
    # um das vorige Segment an seinem billigsten Ende aufzugreifen statt an
    # einem beliebigen.
    kosten_vor_neustart: dict[int, np.ndarray] = {}

    def starte(a: int, b: int, idx: np.ndarray) -> None:
        """Alle gegatterten Paare zwischen zwei Frames als Startzustaende."""
        nonlocal si, sj, sk
        gueltig = idx < len(punkte[b])
        zeilen, spalten = np.nonzero(gueltig)
        si = zeilen.astype(np.int64)
        sj = idx[zeilen, spalten].astype(np.int64)
        sk = np.zeros(len(si), dtype=np.float64)

    for schritt, (a, b) in enumerate(itertools.pairwise(frames)):
        idx = hole_nachbarn(a, b)
        # Der Deckel bindet, wenn ALLE K Plaetze belegt sind: dann lagen
        # moeglicherweise weitere Kandidaten innerhalb des Radius.
        kandidaten_gesehen += idx.shape[0]
        if idx.shape[1] >= min(NACHBARN, len(punkte[b])):
            gesaettigt += int((idx < len(punkte[b])).all(axis=1).sum())
        if schritt == 0 or len(si) == 0:
            if schritt and len(si) == 0:
                brueche += 1
                kosten_vor_neustart[schritt] = sk.copy()
            starte(a, b, idx)
            rueckweg.append(
                (
                    np.empty(0, dtype=np.int32),
                    si.astype(np.int32),
                    sj.astype(np.int32),
                )
            )
            schritt_frames.append((a, b))
            continue

        # sj indexiert Frame a, expandiert wird nach Frame b.
        n_b = len(punkte[b])
        gueltig = idx < n_b
        anzahl = gueltig.sum(axis=1)

        zahl = anzahl[sj]
        gesamt = int(zahl.sum())
        if gesamt == 0:
            brueche += 1
            kosten_vor_neustart[schritt] = sk.copy()
            starte(a, b, idx)
            rueckweg.append(
                (
                    np.empty(0, dtype=np.int32),
                    si.astype(np.int32),
                    sj.astype(np.int32),
                )
            )
            schritt_frames.append((a, b))
            continue

        zustand = np.repeat(np.arange(len(sj)), zahl)
        versatz = np.arange(gesamt) - np.repeat(np.cumsum(zahl) - zahl, zahl)
        # Die gueltigen Nachbarn je Zeile dicht gepackt, damit versatz zieht.
        dicht_start = np.concatenate(([0], np.cumsum(anzahl)))
        dicht = idx[gueltig]
        neu_k = dicht[dicht_start[sj][zustand] + versatz].astype(np.int64)
        neu_j = sj[zustand]

        p_i = punkte[frames[schritt - 1]][si[zustand]]
        p_j = punkte[a][neu_j]
        p_k = punkte[b][neu_k]

        schritt_vektor = p_k - p_j
        beschleunigung = schritt_vektor - (p_j - p_i)
        kosten = np.minimum(np.hypot(*beschleunigung.T), kappung_px)
        # Stillstand kostet, sonst gewinnt der ortsfeste Fehlfund mit Kosten 0.
        tempo = np.hypot(*schritt_vektor.T)
        kosten = kosten + stillstand_gewicht * np.maximum(0.0, min_schritt_px - tempo)
        if groessen_gewicht and log_flaechen is not None:
            # Groessen-Prior auf den Zielkandidaten. Log-Skala, weil die
            # gemessene Ball-Flaeche ueber zwei Groessenordnungen streut
            # (4 bis 242 px): am Kontakt verschmilzt der Ball mit dem Fuss-Blob.
            kosten = kosten + groessen_gewicht * np.abs(
                log_flaechen[b][neu_k] - ziel_log_flaeche
            )
        neu_kosten = sk[zustand] + kosten

        # Je Zielzustand (j,k) nur den billigsten Vorgaenger behalten.
        schluessel = neu_j * n_b + neu_k
        ordnung = np.lexsort((neu_kosten, schluessel))
        s_sortiert = schluessel[ordnung]
        erste = np.concatenate(([True], s_sortiert[1:] != s_sortiert[:-1]))
        gewaehlt = ordnung[erste]

        # int32 statt int64: ueber 5.400 Schritte mal rund 5.800 Zustaende ist
        # das der Unterschied zwischen rund 375 und rund 750 MB.
        rueckweg.append(
            (
                zustand[gewaehlt].astype(np.int32),
                neu_j[gewaehlt].astype(np.int32),
                neu_k[gewaehlt].astype(np.int32),
            )
        )
        schritt_frames.append((a, b))
        si, sj, sk = neu_j[gewaehlt], neu_k[gewaehlt], neu_kosten[gewaehlt]

    saettigung = round(gesaettigt / kandidaten_gesehen, 4) if kandidaten_gesehen else 0.0
    if len(sk) == 0:
        return wahl, brueche, saettigung

    # Rueckwaerts, Segment fuer Segment. Ein Segment beginnt an einem Neustart
    # (leerer Rueckweg). Sein Endzustand ist der billigste Zustand unmittelbar
    # davor, deshalb liegt zu jedem Neustart die Kosten-Momentaufnahme des
    # Vorgaengerschritts vor. Ohne sie waere der Zeiger dort geraten.
    zeiger = int(np.argmin(sk))
    for schritt in range(len(rueckweg) - 1, -1, -1):
        vorgaenger, j_arr, k_arr = rueckweg[schritt]
        a, b = schritt_frames[schritt]
        wahl[b] = int(k_arr[zeiger])
        wahl[a] = int(j_arr[zeiger])
        if len(vorgaenger) == 0:
            # Segmentanfang. Das vorige Segment endete beim Schritt davor.
            if schritt == 0:
                break
            vorige_kosten = kosten_vor_neustart.get(schritt)
            if vorige_kosten is None or len(vorige_kosten) == 0:
                # Das vorige Segment hat selbst keinen Zustand hinterlassen.
                # Alles davor bleibt ohne Wahl, statt eine zu erfinden.
                break
            zeiger = int(np.argmin(vorige_kosten))
            continue
        zeiger = int(vorgaenger[zeiger])
    return wahl, brueche, saettigung


def bewerte(
    wahl: dict[int, int],
    punkte: dict[int, np.ndarray],
    gt: dict[int, list[tuple[float, float]]],
    name: str,
) -> dict:
    treffer = {r: 0 for r in RADIEN_PX}
    abstaende: list[float] = []
    gesamt = ohne_wahl = 0
    for frame, positionen in gt.items():
        index = wahl.get(frame)
        for bx, by in positionen:
            gesamt += 1
            if index is None or frame not in punkte:
                ohne_wahl += 1
                continue
            kx, ky = punkte[frame][index]
            d = float(np.hypot(kx - bx, ky - by))
            abstaende.append(d)
            for r in RADIEN_PX:
                if d <= r:
                    treffer[r] += 1
    return {
        "name": name,
        "ground_truth_punkte": gesamt,
        "frames_ohne_wahl": ohne_wahl,
        "recall_je_radius": {
            str(r): (round(treffer[r] / gesamt, 4) if gesamt else None)
            for r in RADIEN_PX
        },
        "abstand_px": {
            "median": round(statistics.median(abstaende), 1) if abstaende else None,
            "p90": round(sorted(abstaende)[int(len(abstaende) * 0.9)], 1) if abstaende else None,
            "min": round(min(abstaende), 1) if abstaende else None,
            "anzahl": len(abstaende),
        },
    }


def main() -> int:
    dump = Path(sys.argv[1])
    gt_pfad = Path(sys.argv[2])
    ziel = Path(sys.argv[3])

    meta = json.loads(
        (dump.with_suffix(dump.suffix + ".meta.json")).read_text(encoding="utf-8")
    )
    schritt = int(meta["abtast_schritt"])

    daten, spannen = lade_kandidaten(dump)
    frames = sorted(spannen)
    punkte = {f: daten[s:e, 1:3].astype(np.float64) for f, (s, e) in spannen.items()}
    log_flaechen = {
        f: np.log(np.maximum(daten[s:e, 3].astype(np.float64), 1.0))
        for f, (s, e) in spannen.items()
    }
    kandidaten_gesamt = len(daten)
    kandidaten_median = int(np.median([e - s for s, e in spannen.values()]))
    del daten  # die Kopien in punkte reichen, das Rohband nicht mehr halten
    print(
        f"Dump: {len(frames)} Frames, {kandidaten_gesamt} Kandidaten, "
        f"Median {kandidaten_median} je Frame",
        flush=True,
    )

    roh_gt = json.loads(gt_pfad.read_text(encoding="utf-8"))["punkte"]
    gt_exakt: dict[int, list[tuple[float, float]]] = {}
    gt_naechster: dict[int, list[tuple[float, float]]] = {}
    for p in roh_gt:
        # frame_clip ist 1-basiert, die Frame-Schleife des Dumps zaehlt ab 0.
        f = int(p["frame_clip"]) - 1
        pos = (float(p["ball_px"][0]), float(p["ball_px"][1]))
        if f % schritt == 0:
            gt_exakt.setdefault(f, []).append(pos)
        gt_naechster.setdefault(int(round(f / schritt)) * schritt, []).append(pos)
    print(
        f"Ground-Truth: {len(roh_gt)} Kontakte, "
        f"{sum(len(v) for v in gt_exakt.values())} exakt auf dem Raster",
        flush=True,
    )

    # Ein kleiner, bewusst grober Raster-Durchlauf. Der Zweck dieser Zeitbox ist
    # eine Ja-Nein-Antwort, keine ausgereizte Parametrierung.
    varianten = [
        {"gatter_px": 150.0, "kappung_px": 60.0, "min_schritt_px": 0.0, "stillstand_gewicht": 0.0},
        {"gatter_px": 150.0, "kappung_px": 60.0, "min_schritt_px": 20.0, "stillstand_gewicht": 1.0},
        {"gatter_px": 150.0, "kappung_px": 60.0, "min_schritt_px": 40.0, "stillstand_gewicht": 1.0},
        {"gatter_px": 100.0, "kappung_px": 40.0, "min_schritt_px": 30.0, "stillstand_gewicht": 1.0},
        {"gatter_px": 200.0, "kappung_px": 80.0, "min_schritt_px": 30.0, "stillstand_gewicht": 2.0},
        # Mit Groessen-Prior. Die Zielflaeche ist gemessen, nicht hergeleitet:
        # Median der 70 Ball-Kandidaten auf dem Abtastraster ist 24 px, gegen
        # 6 px ueber alle 8.484.062 Kandidaten.
        {"gatter_px": 150.0, "kappung_px": 60.0, "min_schritt_px": 20.0,
         "stillstand_gewicht": 1.0, "groessen_gewicht": 10.0, "ziel_flaeche_px": 24.0},
        {"gatter_px": 150.0, "kappung_px": 60.0, "min_schritt_px": 20.0,
         "stillstand_gewicht": 1.0, "groessen_gewicht": 40.0, "ziel_flaeche_px": 24.0},
        {"gatter_px": 150.0, "kappung_px": 60.0, "min_schritt_px": 20.0,
         "stillstand_gewicht": 1.0, "groessen_gewicht": 150.0, "ziel_flaeche_px": 24.0},
    ]

    laeufe = []
    for nummer, parameter in enumerate(varianten, 1):
        argumente = dict(parameter)
        ziel_flaeche = argumente.pop("ziel_flaeche_px", None)
        if argumente.get("groessen_gewicht"):
            argumente["log_flaechen"] = log_flaechen
            argumente["ziel_log_flaeche"] = float(np.log(ziel_flaeche))
        beginn = time.monotonic()
        wahl, brueche, saettigung = viterbi(frames, punkte, **argumente)
        dauer = time.monotonic() - beginn
        lauf = {
            "parameter": parameter,
            "brueche": brueche,
            "nachbar_deckel": NACHBARN,
            "anteil_am_deckel": saettigung,
            "frames_mit_wahl": len(wahl),
            "laufzeit_s": round(dauer, 1),
            "messungen": [
                bewerte(wahl, punkte, gt_exakt, "exakt auf dem Abtastraster"),
                bewerte(wahl, punkte, gt_naechster, "naechster ausgewerteter Frame"),
            ],
        }
        laeufe.append(lauf)
        exakt = lauf["messungen"][0]["recall_je_radius"]["50.0"]
        naechster = lauf["messungen"][1]["recall_je_radius"]["50.0"]
        print(
            f"Variante {nummer} {parameter}: Recall@50px exakt {exakt}, "
            f"naechster {naechster}, {brueche} Brueche, "
            f"{saettigung:.1%} am Nachbar-Deckel, {dauer:.1f} s",
            flush=True,
        )

    ergebnis = {
        "beschreibung": (
            "Ball-Selektor: Viterbi ueber Paar-Zustaende auf den Kandidaten der "
            "Sonde. Obergrenze ist der Kandidaten-Recall (0,909 exakt und 0,932 "
            "naechster, bei 50 px), nicht 1,0."
        ),
        "dump": dump.name,
        "dump_meta": meta,
        "obergrenze_recall_50px": {"exakt": 0.909, "naechster": 0.932},
        "zufalls_erwartung": round(1.0 / float(meta["kandidaten_je_frame_median"]), 5),
        "laeufe": laeufe,
    }
    ziel.write_text(json.dumps(ergebnis, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n-> {ziel}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
