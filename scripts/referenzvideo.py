# /// script
# requires-python = ">=3.11"
# dependencies = ["gdown>=5", "ijson>=3.2"]
# ///
"""Referenzvideo-Beschaffung fuer Goalgebra Vision (Epic 8).

Laedt SoccerTrack v2 (Spiel 117092, 1. Halbzeit) vom offiziellen Drive-Mirror,
verifiziert Groessen und SHA256 und baut den versionierbaren Auszug
(Video-Clip, BAS-Slice, GSR-Slice, ATTRIBUTION.md).

Quelle, Lizenz und Caveats: studie/implementation-artifacts/
beschaffung-referenzvideo-goalgebra-vision.md

Nutzung (uv loest die Script-Dependencies selbst auf):
    uv run scripts/referenzvideo.py download
    uv run scripts/referenzvideo.py excerpt --start 10:00 --minutes 18
    uv run scripts/referenzvideo.py selftest
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "downloaded_files" / "soccertrack_v2"

MATCH_ID = "117092"
FPS = 25  # exakt, per moov-Atom verifiziert (67375 Frames / 2695.0 s)

# Gepinnte Drive-IDs, Datei-Level verifiziert am 2026-07-16 (siehe Beschaffungs-Notiz)
FILES = {
    "117092_bas.json": ("1DFaffsd-eRShBDLutoC8vMKCsPd-aGd8", 579_483),
    "117092_gsr_1st.json": ("1wQtwcO6hsn7iMrd07r8-E3y2L19H8HCA", 2_695_285_313),
    "117092_panorama_1st_half.mp4": ("1QMqmairWx_U8TCCPZ4ke56p_vkmLa1Ea", 6_687_957_167),
}
LICENSE_URL = "https://raw.githubusercontent.com/AtomScott/SoccerTrack-v2/main/LICENSE-DATA"

ATTRIBUTION = """# Attribution Referenzvideo

Auszug aus **SoccerTrack v2** (Spiel {match_id}, 1. Halbzeit, Frames {f0} bis {f1}).

- Quelle: SoccerTrack v2, Atom Scott, Ikuma Uchida, Kento Kuroda, Yufi Kim, Keisuke Fujii
- Projekt: https://atomscott.github.io/SoccerTrack-v2/
- Paper: https://arxiv.org/abs/2508.01802
- Lizenz der Daten: CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/), Kopie in LICENSE-DATA
- Aenderungen: zeitlicher Auszug ab {start} ueber {minutes} min, Audio entfernt,
  BAS-Events auf das Fenster gefiltert und Positionen auf Clip-Start verschoben,
  GSR positionsbasiert auf den Frame-Bereich geschnitten (Original-IDs unveraendert),
  width/height der GSR-images auf die reale Videoaufloesung 3840x1906 korrigiert
  (der Quell-Wert 3840x1504 ist ein Konverter-Default, keine Messung; Beleg:
  Platzlinien-Fit, Story 8.2 T-9.5), Pitch-Linien-y auf dieselbe Hoehe
  umnormiert (Faktor 1504/1906), bbox_image unveraendert.
"""


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def parse_mmss(s: str) -> int:
    m, sec = s.split(":")
    return int(m) * 60 + int(sec)


def cmd_download(_: argparse.Namespace) -> None:
    import gdown

    BASE.mkdir(parents=True, exist_ok=True)
    lic = BASE / "LICENSE-DATA"
    if not lic.exists():
        urllib.request.urlretrieve(LICENSE_URL, lic)
        print(f"LICENSE-DATA geladen -> {lic}")

    checksums = {}
    for name, (file_id, expected_size) in FILES.items():
        out = BASE / name
        if out.exists() and out.stat().st_size == expected_size:
            print(f"{name}: schon vollstaendig da, ueberspringe Download")
        else:
            print(f"{name}: lade ~{expected_size / 1e9:.1f} GB ...")
            gdown.download(id=file_id, output=str(out), resume=True)
        got = out.stat().st_size
        if got != expected_size:
            sys.exit(f"FEHLER {name}: Groesse {got} != erwartet {expected_size}")
        checksums[name] = sha256(out)
        print(f"{name}: OK, sha256={checksums[name]}")

    (BASE / "SHA256SUMS").write_text(
        "".join(f"{v}  {k}\n" for k, v in sorted(checksums.items()))
    )
    print(f"\nFertig. Checksums in {BASE / 'SHA256SUMS'}")


def slice_bas(actions: list[dict], start_ms: int, end_ms: int) -> list[dict]:
    """Nur Halbzeit-1-Events im Fenster, Position auf Clip-Start verschoben.

    Filtert damit automatisch die bekannten Anomalien raus: Events ohne
    Halbzeit-Praefix (gameTime "90:01" ff.) und Halbzeit-1-Events nach 45:00,
    solange das Fenster innerhalb der Halbzeit liegt (Beschaffungs-Notiz, Caveat 2).
    """
    out = []
    for a in actions:
        if not a.get("gameTime", "").startswith("1 - "):
            continue
        pos = int(a["position"])
        if start_ms <= pos < end_ms:
            out.append({**a, "position": str(pos - start_ms), "source_position": a["position"]})
    return out


def cmd_excerpt(args: argparse.Namespace) -> None:
    import ijson

    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg fehlt. Installation: sudo apt install ffmpeg")

    start_s = parse_mmss(args.start)
    dur_s = args.minutes * 60
    if start_s + dur_s > 45 * 60:
        sys.exit("Fenster ragt ueber die 1. Halbzeit hinaus, nur die ist lokal vorhanden.")
    f0, n_frames = start_s * FPS, dur_s * FPS

    out_dir = BASE / f"excerpt_{args.start.replace(':', 'm')}s_{args.minutes}min"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1) Video-Clip, frame-genau bei exakt 25 fps, ohne Audio
    video_out = out_dir / f"{MATCH_ID}_excerpt.mp4"
    if not video_out.exists():
        print(f"Schneide Video ({args.minutes} min, Re-Encode, dauert je nach CPU) ...")
        subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "warning",
             "-ss", str(start_s), "-i", str(BASE / "117092_panorama_1st_half.mp4"),
             "-t", str(dur_s), "-an", "-c:v", "libx264", "-crf", "18",
             "-preset", "medium", "-pix_fmt", "yuv420p", str(video_out)],
            check=True,
        )

    # 2) BAS-Slice
    bas = json.loads((BASE / "117092_bas.json").read_text())
    events = slice_bas(bas["actions"], start_s * 1000, (start_s + dur_s) * 1000)
    n_pass = sum(1 for e in events if e["label"] == "PASS")
    n_shot = sum(1 for e in events if e["label"] == "SHOT")
    (out_dir / f"{MATCH_ID}_bas_excerpt.json").write_text(json.dumps(
        {"match_id": bas["match_id"], "fps": bas["fps"], "frame_offset": f0,
         "n_frames": n_frames, "actions": events}, indent=1))
    print(f"BAS: {len(events)} Events im Fenster, davon PASS={n_pass}, SHOT={n_shot}")
    if n_pass == 0 or n_shot == 0:
        print("WARNUNG: Fenster enthaelt keine Paesse oder keine Schuesse, anderes Fenster waehlen.")

    # 3) GSR-Slice: Frames positionsbasiert waehlen (Bild-Reihenfolge = Frame-Reihenfolge,
    #    seq_length == Videoframes verifiziert), Original-IDs bleiben unveraendert.
    gsr_path = BASE / "117092_gsr_1st.json"
    print("GSR: streame images ...")
    keep_images, keep_ids = [], set()
    with gsr_path.open("rb") as f:
        for i, img in enumerate(ijson.items(f, "images.item")):
            if i >= f0 + n_frames:
                break
            if i >= f0:
                keep_images.append(img)
                keep_ids.add(img.get("image_id") or img.get("id"))
    if not keep_images:
        sys.exit("FEHLER: keine GSR-Images im Frame-Bereich, Schema pruefen.")
    # Korrektur (Story 8.2, T-9.5): width/height in images[] sind im
    # GSR-Konverter des Datensatzes hartkodierte CLI-Defaults (3840x1504),
    # keine gemessene Groesse (SoccerTrack-v2, Branch for_soccernet,
    # src/bepro_data_converter/convert_csv_to_gsr_json.py:326-327). Die
    # bbox_image-Koordinaten liegen nachweislich im rohen Videoraum
    # 3840x1906: Chamfer-Fit der annotierten Platzlinien auf die sichtbaren
    # Linien dreier Frames ergibt Identity (sx/sy 0.999/0.995, tx=ty=0,
    # Restabstand ~6.5 px). Ohne Korrektur bricht das Auswahl-Gate am
    # Achsen-Faktor-Check ab (auswahl_gate.angleichung, Story 8.2 T-9.5).
    for img in keep_images:
        img["width"], img["height"] = 3840, 1906
    print(f"GSR: {len(keep_images)} Frames, streame annotations ...")
    # Die Pitch-Linien wurden vom Konverter mit der (falschen) Hoehe 1504
    # normiert. Damit die Auszugsdatei durchgehend im korrigierten
    # 3840x1906-Raum konsistent ist, werden ihre y-Werte auf die reale
    # Hoehe umnormiert (y * 1504/1906); x war mit 3840 korrekt normiert.
    # `lines` liegt in der Quelle als str-Repr eines Dicts vor.
    import ast

    def _renormiere_pitch(ann: dict) -> dict:
        roh = ann.get("lines")
        linien = ast.literal_eval(roh) if isinstance(roh, str) else roh
        ann["lines"] = {
            name: [{"x": float(p["x"]), "y": float(p["y"]) * 1504.0 / 1906.0} for p in pl]
            for name, pl in linien.items()
        }
        return ann

    keep_ann = []
    with gsr_path.open("rb") as f:
        for ann in ijson.items(f, "annotations.item"):
            if ann.get("image_id") in keep_ids:
                if ann.get("supercategory") == "pitch":
                    ann = _renormiere_pitch(dict(ann))
                keep_ann.append(ann)
    with gsr_path.open("rb") as f:
        info = next(ijson.items(f, "info"), {})
    info = dict(info) | {"frame_offset": f0, "seq_length_excerpt": len(keep_images)}
    gsr_out = out_dir / f"{MATCH_ID}_gsr_excerpt.json"
    with gsr_out.open("w") as f:
        json.dump({"info": info, "images": keep_images, "annotations": keep_ann},
                  f, default=str)
    print(f"GSR: {len(keep_ann)} Annotationen -> {gsr_out}")

    # 4) Attribution, Lizenzkopie, Checksums
    (out_dir / "ATTRIBUTION.md").write_text(ATTRIBUTION.format(
        match_id=MATCH_ID, f0=f0, f1=f0 + n_frames - 1, start=args.start, minutes=args.minutes))
    shutil.copy(BASE / "LICENSE-DATA", out_dir / "LICENSE-DATA")
    (out_dir / "SHA256SUMS").write_text("".join(
        f"{sha256(p)}  {p.name}\n" for p in sorted(out_dir.iterdir()) if p.name != "SHA256SUMS"))
    print(f"\nAuszug fertig in {out_dir}")


def cmd_selftest(_: argparse.Namespace) -> None:
    actions = [
        {"gameTime": "1 - 0:01", "label": "PASS", "position": "1233", "team": "right", "player_id": "1"},
        {"gameTime": "1 - 10:00", "label": "SHOT", "position": "600000", "team": "left", "player_id": "2"},
        {"gameTime": "2 - 46:00", "label": "PASS", "position": "2760000", "team": "left", "player_id": "3"},
        {"gameTime": "90:01", "label": "PASS", "position": "5401000", "team": "left", "player_id": "4"},
    ]
    got = slice_bas(actions, 600_000, 1_200_000)
    assert len(got) == 1 and got[0]["label"] == "SHOT", got
    assert got[0]["position"] == "0" and got[0]["source_position"] == "600000", got
    assert parse_mmss("10:30") == 630
    print("selftest ok")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("download", help="Volldaten vom Drive-Mirror laden und verifizieren")
    ex = sub.add_parser("excerpt", help="versionierbaren Auszug bauen")
    ex.add_argument("--start", required=True, help="Startzeit in der 1. Halbzeit, mm:ss")
    ex.add_argument("--minutes", type=int, default=18, help="Fensterlaenge in Minuten (Default 18)")
    sub.add_parser("selftest", help="Slice-Logik pruefen")
    args = p.parse_args()
    {"download": cmd_download, "excerpt": cmd_excerpt, "selftest": cmd_selftest}[args.cmd](args)


if __name__ == "__main__":
    main()
