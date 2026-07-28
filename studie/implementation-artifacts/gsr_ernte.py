"""Ein Streaming-Durchlauf ueber die GSR des Referenz-Auszugs, drei Ergebnisse.

1. Zensus: wie viele Personen stehen je Frame wirklich in der Ground Truth,
   wann tauchen Track-IDs auf und wann verschwinden sie (Wechsel, Platzverweis,
   Verlassen des Bildausschnitts).
2. Ball-Ground-Truth: BAS-Ereignis (Zeit, player_id) verbunden mit der GSR-Box
   desselben Spielers im selben Frame. Ergebnis ist die Ballposition zum
   Kontaktzeitpunkt, in Bildpixeln und in GSR-Platzmetern.
3. Kalibrier-Paare: Stichprobe aus Fusspunkt in Pixeln und bbox_pitch in Metern,
   fuer die Out-of-Sample-Pruefung der eigenen Homographie.

player_id und Trikotnummer werden ausschliesslich fuer den Join gelesen und in
keine Ausgabe geschrieben (AR-5: es entstehen keine Personen-IDs).
"""

import collections
import json
import sys
from pathlib import Path

import ijson

BASIS = Path("/mnt/c/Users/robin/wbs_referenzmaterial/soccertrack_v2/excerpt_20m00s_18min")
GSR = BASIS / "117092_gsr_excerpt.json"
BAS = BASIS / "117092_bas_excerpt.json"
ZIEL = Path(sys.argv[1])

KALIB_FRAME_SCHRITT = 50  # jeder 50. Frame in die Kalibrier-Stichprobe


def frame_aus_image_id(image_id: str) -> int:
    return int(image_id[1:])


def main() -> int:
    bas = json.loads(BAS.read_text(encoding="utf-8"))
    offset = int(bas["frame_offset"])
    fps = float(bas["fps"])

    # Ereignis -> Zielframe. Der Toleranzkorridor +-1 faengt die Rundung des
    # Millisekunden-Stempels auf die Framerate.
    ereignisse = []
    for nr, a in enumerate(bas["actions"]):
        pid = a.get("player_id")
        if pid is None:
            continue
        ms = int(a["position"])
        clipframe = max(1, round(ms / 1000.0 * fps))
        ereignisse.append(
            {
                "nr": nr,
                "ms": ms,
                "label": a["label"],
                "team_bas": a["team"],
                "_pid": str(pid),
                "frame": offset + clipframe,
            }
        )
    gesucht = collections.defaultdict(list)
    for e in ereignisse:
        for d in (-1, 0, 1):
            gesucht[e["frame"] + d].append(e)

    je_frame = collections.Counter()
    je_frame_rolle = collections.defaultdict(collections.Counter)
    track_erst, track_letzt, track_anzahl = {}, {}, collections.Counter()
    treffer = collections.defaultdict(dict)
    kalib = []
    gesamt = 0

    with GSR.open("rb") as fh:
        for a in ijson.items(fh, "annotations.item"):
            if a.get("supercategory") != "object":
                continue
            gesamt += 1
            frame = frame_aus_image_id(a["image_id"])
            attr = a.get("attributes") or {}
            rolle = attr.get("role")
            tid = str(a.get("track_id"))

            je_frame[frame] += 1
            je_frame_rolle[rolle][frame] += 1
            track_anzahl[tid] += 1
            if tid not in track_erst or frame < track_erst[tid]:
                track_erst[tid] = frame
            if tid not in track_letzt or frame > track_letzt[tid]:
                track_letzt[tid] = frame

            box = a["bbox_image"]
            fx = float(box["x"]) + float(box["w"]) / 2.0
            fy = float(box["y"]) + float(box["h"])
            pitch = a.get("bbox_pitch") or {}
            px = pitch.get("x_bottom_middle")
            py = pitch.get("y_bottom_middle")

            if frame % KALIB_FRAME_SCHRITT == 0 and px is not None:
                kalib.append([fx, fy, float(px), float(py), rolle])

            if frame in gesucht:
                for e in gesucht[frame]:
                    if e["_pid"] == str(attr.get("player_id")):
                        treffer[e["nr"]][frame] = {
                            "fuss_px": [fx, fy],
                            "pitch_gsr_m": [float(px), float(py)] if px is not None else None,
                            "box": [float(box["x"]), float(box["y"]), float(box["w"]), float(box["h"])],
                            "team_gsr": attr.get("team"),
                            "rolle": rolle,
                        }

    # Ball-Ground-Truth zusammenstellen, immer der mittlere der bis zu drei Frames
    ball_gt = []
    for e in ereignisse:
        t = treffer.get(e["nr"])
        if not t:
            continue
        frame = sorted(t)[len(t) // 2]
        d = t[frame]
        ball_gt.append(
            {
                "frame_absolut": frame,
                "frame_clip": frame - offset,
                "ms": e["ms"],
                "label": e["label"],
                "team_bas": e["team_bas"],
                "team_gsr": d["team_gsr"],
                "rolle": d["rolle"],
                "ball_px": d["fuss_px"],
                "ball_pitch_gsr_m": d["pitch_gsr_m"],
                "spieler_box": d["box"],
            }
        )

    zaehlung = collections.Counter(je_frame.values())
    frames = sorted(je_frame)
    ergebnis = {
        "quelle": {"gsr": str(GSR), "bas": str(BAS), "frame_offset": offset, "fps": fps},
        "zensus": {
            "objekt_instanzen_gesamt": gesamt,
            "frames_mit_annotation": len(je_frame),
            "personen_je_frame_mittel": gesamt / len(je_frame),
            "verteilung_personen_je_frame": dict(sorted(zaehlung.items())),
            "rollen_gesamt": {r: sum(c.values()) for r, c in je_frame_rolle.items()},
            "erster_frame": frames[0],
            "letzter_frame": frames[-1],
            "tracks": {
                tid: {
                    "erster_frame": track_erst[tid],
                    "letzter_frame": track_letzt[tid],
                    "frames": track_anzahl[tid],
                    "abdeckung": track_anzahl[tid] / len(je_frame),
                }
                for tid in sorted(track_anzahl, key=lambda x: int(x))
            },
        },
        "ball_gt": {
            "ereignisse_mit_spieler_bezug": len(ereignisse),
            "aufgeloest": len(ball_gt),
            "punkte": ball_gt,
        },
        "kalibrier_paare": {
            "frame_schritt": KALIB_FRAME_SCHRITT,
            "anzahl": len(kalib),
            "paare": kalib,
        },
    }
    ZIEL.write_text(json.dumps(ergebnis, ensure_ascii=False), encoding="utf-8")
    z = ergebnis["zensus"]
    print("Objekt-Instanzen:", z["objekt_instanzen_gesamt"])
    print("Frames:", z["frames_mit_annotation"])
    print("Personen je Frame im Mittel:", round(z["personen_je_frame_mittel"], 4))
    print("Verteilung Personen je Frame:", z["verteilung_personen_je_frame"])
    print("Rollen:", z["rollen_gesamt"])
    print("Tracks:", len(z["tracks"]))
    print("Ball-GT aufgeloest:", len(ball_gt), "von", len(ereignisse))
    print("Kalibrier-Paare:", len(kalib))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
