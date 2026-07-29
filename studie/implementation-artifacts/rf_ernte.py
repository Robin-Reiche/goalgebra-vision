"""Universe-Ernte: viele Anfragen, blaettern, deduplizieren, als JSON ablegen.

Der Key kommt aus der Umgebung (RF_KEY) und wird nie in eine Datei geschrieben.

Zwei Lehren aus den Laeufen vom 2026-07-28, beide hier eingebaut:

1. Eine gesperrte Anfrage ist NICHT dasselbe wie eine Anfrage ohne neue
   Treffer. Der zweite Lauf hat 15 Anfragen ins 429 laufen lassen und sie
   danach als ``neu=0`` gebucht, wodurch eine Saettigung vorgetaeuscht wurde,
   die keine war. Ein Fehler wird jetzt als ``neu: null`` und
   ``status: "ungemessen"`` festgehalten (AR-11: null heisst unbekannt, nie 0).
2. Die Sperre dauert laenger als der alte Backoff (max 67 s). Er geht jetzt
   bis 10 Minuten je Seite.

Wiederaufnahme: liegt ZIEL schon vor, werden die dort als ``fertig``
gebuchten Anfragen uebersprungen und der Bestand weitergefuehrt.
"""

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

KEY = os.environ["RF_KEY"]
ZIEL = sys.argv[1]

# Nach Wert sortiert: ein Abbruch beim ersten 429 soll die wichtigen
# Anfragen nicht mehr treffen. Die Filter-Syntax (images>N, class:X) ist
# gemessen serverseitig wirksam, limit und project_type sind es NICHT
# (Sonde 2026-07-29: page_size bleibt 12, project_type wird ignoriert).
ANFRAGEN = [
    # 1. Kalibrierung, unsere groesste Luecke
    "class:pitch", "class:field", "pitch keypoints", "soccer field lines",
    "football pitch segmentation", "field keypoints",
    # 2. Weitwinkel und Vollfeld, die einzige offene Domaenen-Frage
    "tactical camera", "wide angle football", "panoramic soccer", "panorama football",
    "veo", "pixellot", "spiideo", "trace football", "hudl",
    "drone soccer", "aerial football", "top view soccer", "birds eye soccer",
    "full pitch", "whole field soccer", "long shot soccer", "stadium camera",
    "amateur football", "grassroots football", "youth soccer", "sunday league",
    # 3. Grosse Rollen-Datensaetze, gefiltert statt roh
    "class:goalkeeper images>1000", "class:referee images>1000",
    "soccer images>5000", "football images>5000",
    # 4. Ball
    "class:ball images>2000", "soccer ball", "football ball",
    # 5. Restliche Breite
    "soccertrack", "soccernet", "dfl bundesliga", "football tracking",
    "player tracking", "futsal", "sports field registration", "homography soccer",
]

MAX_SEITEN = 9
# Gemessen 2026-07-29: die Sperre der Universe-Suche haelt 230 Minuten. Ein
# zweites 429 kostet also einen halben Arbeitstag, und Aussitzen im Lauf ist
# sinnlos. Deshalb kein Backoff mehr, sondern sofortiger Abbruch, und ein
# Abstand unter dem strengsten dokumentierten Roboflow-Limit (5/min).
ABSTAND_S = 15.0


class Gesperrt(Exception):
    """429 der Universe-Suche. Weiterlaufen bringt nichts, der Lauf endet."""


def hole(q, seite):
    p = urllib.parse.urlencode({"q": q, "page": seite, "api_key": KEY})
    req = urllib.request.Request(
        f"https://api.roboflow.com/universe/search?{p}",
        headers={"User-Agent": "curl/8"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise Gesperrt("429, Sperre haelt gemessen rund 230 Minuten") from e
        raise


def schreibe(bilanz, gefunden):
    offen = [b["anfrage"] for b in bilanz if b["status"] != "fertig"]
    json.dump(
        {
            "bilanz": bilanz,
            "ungemessene_anfragen": offen,
            "projekte": list(gefunden.values()),
        },
        open(ZIEL, "w"),
        indent=1,
    )


gefunden, bilanz = {}, []
if os.path.exists(ZIEL):
    alt = json.load(open(ZIEL))
    for p in alt.get("projekte", []):
        gefunden[p["url"]] = p
    # Nur abgeschlossene Anfragen uebernehmen, alles andere wird neu gefahren.
    bilanz = [b for b in alt.get("bilanz", []) if b.get("status") == "fertig"]
    print(f"Wiederaufnahme: {len(gefunden)} Projekte, {len(bilanz)} Anfragen fertig")

erledigt = {b["anfrage"] for b in bilanz}

abgebrochen = False
for q in ANFRAGEN:
    if q in erledigt or abgebrochen:
        continue
    neu_gesamt, status, fehler = 0, "fertig", None
    for seite in range(1, MAX_SEITEN + 1):
        try:
            d = hole(q, seite)
        except Gesperrt as e:
            status, fehler, abgebrochen = "ungemessen", str(e), True
            break
        except Exception as e:
            status, fehler = "ungemessen", str(e)
            break
        treffer = d.get("results", [])
        if not treffer:
            break
        for r in treffer:
            if r["url"] not in gefunden:
                r["_gefunden_ueber"] = q
                gefunden[r["url"]] = r
                neu_gesamt += 1
        if len(treffer) < d.get("page_size", 12):
            break
        time.sleep(ABSTAND_S)

    bilanz.append({
        "anfrage": q,
        "status": status,
        # null statt 0: eine gesperrte Anfrage hat nichts gemessen, sie hat
        # nicht null Treffer gemessen.
        "neu": neu_gesamt if status == "fertig" else None,
        "bestand": len(gefunden),
        "fehler": fehler,
    })
    marke = f"neu={neu_gesamt:4d}" if status == "fertig" else "UNGEMESSEN (429)"
    print(f"{q:34s} {marke}  gesamt={len(gefunden)}", flush=True)
    schreibe(bilanz, gefunden)
    if abgebrochen:
        print("ABBRUCH: Suche gesperrt. Wiederaufnahme mit demselben Aufruf.",
              flush=True)
        break
    time.sleep(ABSTAND_S)

schreibe(bilanz, gefunden)
offen = [b["anfrage"] for b in bilanz if b["status"] != "fertig"]
print(f"\n{len(gefunden)} eindeutige Projekte -> {ZIEL}")
print(f"ungemessen geblieben: {len(offen)} Anfragen {offen}")
