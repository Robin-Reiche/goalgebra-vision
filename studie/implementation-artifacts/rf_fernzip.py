"""Liest einen Universe-Export ueber HTTP-Range, ohne ihn herunterzuladen.

Anlass: der Export von tomcannon/field-keypoints-yzd2x ist 5,2 GB gross,
gebraucht werden daraus nur die drei _annotations.coco.json. Ein Zip traegt
sein Verzeichnis am Dateiende, also genuegen zwei Bereichs-Anfragen fuer das
Verzeichnis plus je eine je gebrauchter Datei.

Faellt der Server auf eine Voll-Auslieferung zurueck (kein Accept-Ranges),
bricht das Skript ab, statt still 5 GB zu ziehen.
"""

import collections
import io
import json
import os
import statistics
import sys
import time
import urllib.parse
import urllib.request
import zipfile

KEY = os.environ["RF_KEY"]


class FernDatei(io.RawIOBase):
    """Datei-artiges Objekt auf einer URL, das nur angefragte Bereiche holt."""

    def __init__(self, url):
        self.url = url
        self.pos = 0
        self.gelesen = 0
        req = urllib.request.Request(url, method="HEAD")
        with urllib.request.urlopen(req, timeout=60) as r:
            self.groesse = int(r.headers["Content-Length"])
            if r.headers.get("Accept-Ranges", "").lower() != "bytes":
                raise RuntimeError("Server unterstuetzt keine Range-Anfragen")

    def seek(self, offset, whence=0):
        basis = {0: 0, 1: self.pos, 2: self.groesse}[whence]
        self.pos = basis + offset
        return self.pos

    def tell(self):
        return self.pos

    def seekable(self):
        return True

    def readable(self):
        return True

    def read(self, n=-1):
        if n < 0:
            n = self.groesse - self.pos
        if n == 0 or self.pos >= self.groesse:
            return b""
        ende = min(self.pos + n, self.groesse) - 1
        req = urllib.request.Request(
            self.url, headers={"Range": f"bytes={self.pos}-{ende}"}
        )
        with urllib.request.urlopen(req, timeout=120) as r:
            daten = r.read()
        self.pos += len(daten)
        self.gelesen += len(daten)
        return daten


def export_link(kennung, format_="coco"):
    workspace, projekt, version = kennung.split("/")
    url = (
        f"https://api.roboflow.com/{workspace}/{projekt}/{version}/{format_}?"
        + urllib.parse.urlencode({"api_key": KEY})
    )
    # Roboflow generiert den Export beim ersten Aufruf. Grosse Datensaetze
    # brauchen dafuer Minuten, nicht Sekunden.
    for _ in range(40):
        with urllib.request.urlopen(url, timeout=90) as r:
            d = json.loads(r.read())
        ex = d.get("export") or {}
        if ex.get("link"):
            return ex["link"], ex.get("size")
        time.sleep(30)
    raise RuntimeError(f"kein Export-Link fuer {kennung}")


def analysiere(kennung):
    link, groesse_mb = export_link(kennung)
    fern = FernDatei(link)
    z = zipfile.ZipFile(fern)

    kat_namen, kp_namen = {}, None
    x_je_index = collections.defaultdict(list)
    x_je_klasse = collections.defaultdict(list)
    bildbreiten, bildhoehen, kp_pro_bild, boxhoehen_anteil = [], [], [], []

    for name in z.namelist():
        if not name.endswith("_annotations.coco.json"):
            continue
        c = json.loads(z.read(name))
        for k in c.get("categories", []):
            kat_namen[k["id"]] = k["name"]
            if k.get("keypoints"):
                kp_namen = k["keypoints"]
        bild = {b["id"]: (b["width"], b["height"]) for b in c.get("images", [])}
        bildbreiten += [w for w, _ in bild.values()]
        bildhoehen += [h for _, h in bild.values()]
        for a in c.get("annotations", []):
            bw, bh = bild.get(a["image_id"], (0, 0))
            if not bw:
                continue
            kp = a.get("keypoints")
            if kp:
                sichtbar = 0
                for i in range(0, len(kp), 3):
                    if kp[i + 2] > 0:
                        x_je_index[i // 3].append(kp[i] / bw)
                        sichtbar += 1
                kp_pro_bild.append(sichtbar)
            bb = a.get("bbox")
            if bb and bh:
                x_je_klasse[kat_namen.get(a["category_id"], "?")].append(
                    (bb[0] + bb[2] / 2) / bw
                )
                boxhoehen_anteil.append(bb[3] / bh)

    def mittleres_drittel(d):
        return sorted(
            k for k, v in d.items() if v and 0.333 <= statistics.median(v) <= 0.667
        )

    mitte_kp = mittleres_drittel(x_je_index)
    mitte_kl = mittleres_drittel(x_je_klasse)
    return {
        "projekt": kennung,
        "export_mb": groesse_mb,
        "gelesen_mb": round(fern.gelesen / 1048576, 2),
        "bildbreite_median": statistics.median(bildbreiten) if bildbreiten else None,
        "bildhoehe_median": statistics.median(bildhoehen) if bildhoehen else None,
        "kategorien": sorted(kat_namen.values())[:40],
        "keypoint_namen": kp_namen,
        "keypoints_je_bild_median": (
            statistics.median(kp_pro_bild) if kp_pro_bild else None
        ),
        "keypoint_indizes_gesamt": len(x_je_index),
        "keypoint_indizes_mittleres_drittel": len(mitte_kp),
        "klassen_gesamt": len(x_je_klasse),
        "klassen_mittleres_drittel": mitte_kl[:25],
        "boxhoehe_anteil_median": (
            round(statistics.median(boxhoehen_anteil), 5) if boxhoehen_anteil else None
        ),
    }


if __name__ == "__main__":
    for k in sys.argv[1:]:
        try:
            print(json.dumps(analysiere(k), ensure_ascii=False), flush=True)
        except Exception as e:
            print(json.dumps({"projekt": k, "fehler": str(e)}), flush=True)
