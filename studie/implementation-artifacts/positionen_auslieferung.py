"""Was kostet der ungefensterte Positionen-Slot, und wo muss seine Grenze sitzen?

Der Ergebnis-Endpunkt liefert `calibration/positionen.parquet` ohne Zeitfenster
aus, weil die Heatmaps den ganzen Lauf brauchen. Der einzige existierende
CV-Lauf ist 15 s lang und traegt 5.471 Zeilen; hochgerechnet auf eine Halbzeit
waeren es rund 985.000. Ob das noch eine Auslieferung ist, entscheidet keine
Schaetzung, sondern eine Messung.

Gemessen wird je Stufe an einer synthetischen `positionen.parquet` im Schema
`_POSITIONEN_SPALTEN`:

  - die Wanduhr-Zeit von `_lies_positionen`, also Parquet-Lesen, Ball-Filterung
    und der Bau der Pydantic-Modelle,
  - die Wanduhr-Zeit der JSON-Serialisierung desselben Slots,
  - die Groesse dieses JSON.

Beides zusammen ist die Server-Zeit eines Aufrufs ohne Netzwerk. Die Grenze in
`vision.auslieferung.positionen_max_zeilen` ist die groesste Stufe, die unter
beiden Schranken bleibt.

Jede Stufe laeuft `WIEDERHOLUNGEN` mal, und als tragfaehig gilt sie nur, wenn
ihr SCHLECHTESTER Lauf unter der Zeitschranke bleibt. Ein Einzellauf entscheidet
das nicht: 100.000 Zeilen lagen ueber drei Laeufe bei 0,73, 1,06 und 1,15 s,
je nach Lauf haette dieselbe Stufe bestanden oder nicht.

Die konfigurierte Grenze wird fuer die Messung ausgehebelt: gemessen wird, was
ein Abruf kosten WUERDE, und daraus faellt die Grenze. Liefe die Messung gegen
den eigenen Deckel, kaeme ab der ersten Stufe darueber nur noch die Absenz
zurueck.

Der zweite Modus `--zaehlung` misst eine andere Frage: was kostet die reine
Zeilenzaehlung gegen das Materialisieren derselben Datei? Davon haengt ab, ob
die Grenze VOR oder NACH dem Lesen greifen muss, und das ist eine Aussage ueber
die Kosten der Grenze selbst, nicht ueber die Kosten einer Stufe. Der Modus
laesst die Stufentabelle unangetastet und ergaenzt nur seinen eigenen Block im
Ziel-JSON.

Aufruf (der Positionen-Leser lebt in der API, deshalb deren Umgebung):
    uv run --package squadvector_api python \
        studie/implementation-artifacts/positionen_auslieferung.py <ziel.json>
    uv run --package squadvector_api python \
        studie/implementation-artifacts/positionen_auslieferung.py <ziel.json> --zaehlung
"""

from __future__ import annotations

import json
import platform
import sys
import tempfile
import time
from dataclasses import replace
from pathlib import Path

import duckdb

from squadvector_api import main
from squadvector_core import vision

# Stufen bis ueber die hochgerechnete Halbzeit hinaus, im Bereich der erwarteten
# Grenze eng genug, um sie nicht um eine Groessenordnung zu verfehlen.
STUFEN = (5_000, 25_000, 50_000, 100_000, 150_000, 200_000, 500_000, 1_000_000)
WIEDERHOLUNGEN = 5
# Beide Schranken sind GESETZT und nicht gemessen, sie sind der Arbeitspunkt
# dieser Auslieferung: eine Sekunde Server-Zeit ist die Grenze, ab der ein
# Panel-Abruf nicht mehr als Laden, sondern als Haenger gelesen wird, und 25 MB
# ist die Groessenordnung, ab der die Antwort im Browser (JSON-Parser plus
# Query-Cache, der sie behaelt) mehr Speicher bindet als das ganze uebrige
# Dashboard. Wer sie verschiebt, verschiebt sie hier und nicht im Code.
ZEIT_SCHRANKE_S = 1.0
GROESSE_SCHRANKE_MB = 25.0
# Zeilen je Frame des gemessenen Laufs (5.471 Zeilen ueber 374 Frames): die
# synthetischen Zeilen bekommen dieselbe Dichte, damit frame und zeit_s
# realistische Wertebereiche haben.
ZEILEN_JE_FRAME = 15


def _schreibe_positionen(pfad: Path, zeilen: int) -> None:
    """Synthetische positionen.parquet mit genau ``zeilen`` Zeilen.

    Die Werte kommen aus einer duckdb-Reihe statt aus Python: gemessen wird der
    Leser, nicht der Schreiber. Spalten und Typen sind die des echten Artefakts
    (8.3-Schema).

    Alle Zeilen tragen ``klasse = 'spieler'``: ohne belegte Ball-Genauigkeit
    wirft ``_filtere_ball`` die Ball-Zeilen weg (Story 8.7), und eine Grenze,
    die auf einer Messung mit weggeworfenen Zeilen steht, waere zu hoch, sobald
    die Ball-Guete belegt ist. Gemessen wird der Fall, in dem jede Zeile des
    Artefakts auch ausgeliefert wird.
    """
    con = duckdb.connect()
    try:
        con.execute(
            f"""
            COPY (
              SELECT
                (i // {ZEILEN_JE_FRAME})::BIGINT           AS frame,
                ((i // {ZEILEN_JE_FRAME}) / 25.0)::DOUBLE  AS zeit_s,
                (i % {ZEILEN_JE_FRAME})::BIGINT            AS track_id,
                'spieler'                                  AS klasse,
                CASE WHEN i % 2 = 0 THEN 'a' ELSE 'b' END  AS team,
                (i % 105) + 0.123456                       AS x_m,
                (i % 68) + 0.654321                        AS y_m,
                CASE WHEN i % 2 = 0 THEN 'rechts' ELSE 'links' END AS angriffsrichtung
              FROM range(0, {zeilen}) t(i)
            ) TO ? (FORMAT PARQUET)
            """,
            [str(pfad)],
        )
    finally:
        con.close()


def _hardware() -> dict:
    """Was die Zahlen tragen: ohne Maschine ist eine Zeitmessung wertlos."""
    modell = None
    try:
        for zeile in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
            if zeile.startswith("model name"):
                modell = zeile.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    speicher_gb = None
    try:
        for zeile in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            if zeile.startswith("MemTotal"):
                speicher_gb = round(int(zeile.split()[1]) / 1024 / 1024, 1)
                break
    except (OSError, ValueError, IndexError):
        pass
    return {
        "cpu": modell,
        "arbeitsspeicher_gb": speicher_gb,
        "plattform": platform.platform(),
        "python": platform.python_version(),
        "duckdb": duckdb.__version__,
    }


def _miss_zaehlung_gegen_lesen() -> dict:
    """Zeilen zaehlen gegen Zeilen materialisieren, an der groessten Stufe.

    Beleg dafuer, dass die Auslieferungsgrenze VOR ``_lies_parquet`` greifen
    muss: greift sie erst am materialisierten Ergebnis, bezahlt sie genau die
    Server-Zeit, die sie deckeln soll. Gemessen wird nur der Parquet-Zugriff,
    ohne Ball-Filterung, ohne Pydantic und ohne Serialisierung — die beiden
    Pfade sollen gegeneinander stehen und nicht gegen den Rest des Slots.
    """
    lesen: list[float] = []
    zaehlen: list[float] = []
    with tempfile.TemporaryDirectory() as tmp:
        pfad = Path(tmp) / vision.POSITIONEN_FILENAME
        _schreibe_positionen(pfad, max(STUFEN))
        for _ in range(WIEDERHOLUNGEN):
            start = time.perf_counter()
            zeilen = main._lies_parquet(pfad, main._POSITIONEN_SPALTEN)
            lesen.append(time.perf_counter() - start)
            assert zeilen is not None and len(zeilen) == max(STUFEN)

            start = time.perf_counter()
            anzahl = main._zaehle_parquet(pfad, main._POSITIONEN_SPALTEN)
            zaehlen.append(time.perf_counter() - start)
            assert anzahl == max(STUFEN)
    print(
        f"{max(STUFEN):>9,} Zeilen: lesen max {max(lesen):.3f} s, "
        f"zaehlen max {max(zaehlen):.4f} s"
    )
    return {
        "beschreibung": (
            "Kosten der Zeilenzaehlung gegen das Materialisieren derselben "
            "Datei. Beleg fuer die Reihenfolge in _lies_positionen: die "
            "Auslieferungsgrenze greift vor _lies_parquet."
        ),
        "zeilen": max(STUFEN),
        "lesen_s": [round(s, 4) for s in lesen],
        "lesen_s_max": round(max(lesen), 3),
        "zaehlen_s": [round(s, 4) for s in zaehlen],
        "zaehlen_s_max": round(max(zaehlen), 4),
        "hardware": _hardware(),
    }


def main_() -> int:
    argumente = [a for a in sys.argv[1:] if not a.startswith("--")]
    ziel = Path(argumente[0]) if argumente else None

    if "--zaehlung" in sys.argv:
        # Ergaenzt nur den eigenen Block: die Stufentabelle daneben bleibt die
        # Messung, die sie war, und wird nicht von einem zweiten Lauf ueber-
        # schrieben, dessen Zahlen die Grenze verschieben koennten.
        block = _miss_zaehlung_gegen_lesen()
        if ziel is not None:
            ergebnis = json.loads(ziel.read_text(encoding="utf-8")) if ziel.exists() else {}
            ergebnis["zaehlung_gegen_lesen"] = block
            ziel.write_text(
                json.dumps(ergebnis, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            print(f"-> {ziel}")
        return 0

    config = main._vision_config()
    # Die Messung darf nicht an ihrem eigenen Ergebnis haengen.
    config = replace(
        config,
        auslieferung=replace(
            config.auslieferung, positionen_max_zeilen=max(STUFEN) + 1
        ),
    )

    messungen = []
    with tempfile.TemporaryDirectory() as tmp:
        verzeichnis = Path(tmp)
        (verzeichnis / vision.CALIBRATION_DIRNAME).mkdir()
        pfad = verzeichnis / vision.CALIBRATION_DIRNAME / vision.POSITIONEN_FILENAME
        for stufe in STUFEN:
            _schreibe_positionen(pfad, stufe)
            server_zeiten = []
            # Auch die Groesse je Wiederholung sammeln und nicht nur die des
            # letzten Laufs: sonst entschiede die Groessen-Schranke ueber einen
            # einzelnen Lauf, waehrend die Zeit-Schranke den schlechtesten nimmt.
            # Serialisiert wird zwar dieselbe Zeilenmenge, die Laenge ist also
            # konstant, aber die Regel darf nicht davon abhaengen.
            groessen_mb = []
            for _ in range(WIEDERHOLUNGEN):
                start = time.perf_counter()
                slot = main._lies_positionen(verzeichnis, config)
                lesen_s = time.perf_counter() - start
                assert slot.data is not None, "Die Grenze haette hier nicht greifen duerfen."
                assert len(slot.data.positionen) == stufe

                start = time.perf_counter()
                roh = slot.model_dump_json()
                serialisieren_s = time.perf_counter() - start
                groessen_mb.append(len(roh.encode("utf-8")) / 1_000_000)
                server_zeiten.append(lesen_s + serialisieren_s)

            mb = max(groessen_mb)
            messungen.append(
                {
                    "zeilen": stufe,
                    "server_s": [round(s, 3) for s in server_zeiten],
                    "server_s_max": round(max(server_zeiten), 3),
                    "json_mb": round(mb, 1),
                    # Der schlechteste Lauf entscheidet: eine Grenze, die nur im
                    # guten Lauf haelt, haelt nicht.
                    "unter_schranken": (
                        max(server_zeiten) <= ZEIT_SCHRANKE_S
                        and mb <= GROESSE_SCHRANKE_MB
                    ),
                }
            )
            print(
                f"{stufe:>9,} Zeilen: Server-Zeit "
                + " / ".join(f"{s:5.3f}" for s in server_zeiten)
                + f" s, {mb:6.1f} MB JSON"
            )

    tragfaehig = [m["zeilen"] for m in messungen if m["unter_schranken"]]
    ergebnis = {
        "beschreibung": (
            "Kosten des ungefensterten Positionen-Slots je Zeilenzahl. Grundlage "
            "der Grenze vision.auslieferung.positionen_max_zeilen (Story 8.13)."
        ),
        "schranken": {
            "server_s": ZEIT_SCHRANKE_S,
            "json_mb": GROESSE_SCHRANKE_MB,
        },
        "hardware": _hardware(),
        "messungen": messungen,
        "groesste_tragfaehige_stufe": max(tragfaehig) if tragfaehig else None,
        "hinweis": (
            "Ohne Netzwerk und ohne Serialisierungs-Overhead von FastAPI "
            "gemessen; die echte Antwortzeit liegt darueber, nie darunter."
        ),
    }
    print(f"\nGroesste Stufe unter beiden Schranken: {ergebnis['groesste_tragfaehige_stufe']}")
    if ziel is not None:
        ziel.write_text(json.dumps(ergebnis, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"-> {ziel}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main_())
