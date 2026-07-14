"""Persistente Sofascore-Zuordnung (Story 10.1): Speicher plus EventResolver.

Die Zuordnung Spiel -> Sofascore-event-id lebte bisher nur im Speicher und
wurde jeden Build neu gefuzzt. Sie liegt jetzt als JSON im Rohbestand
(``data/raw/sofascore/event_map.json``) und wird je Build als zusaetzliche
Quelle nach ``core.source_map_game`` projiziert. Der Rohbestand ist der
richtige Ort: die Staging-DB entsteht je Build neu, der Backfill laeuft ganz
ohne Build. Kanonisch bleibt die Transfermarkt-game_id, die Quell-ID steht
daneben, nie an ihrer Stelle (AR-5).

Eindeutigkeits-Vertrag: eine event-id gehoert hoechstens einem Spiel, ein
Spiel hoechstens einer event-id. Kollidieren zwei Spiele auf dieselbe
event-id, wird KEINE der beiden Zuordnungen persistiert, beide gelten als
unmatched und die Kollision wird geloggt. Grund: Persistenz friert Fehler
ein. Ein Fuzzy-Fehlmatch war frueher lauf-lokal und nach dem naechsten Build
weg, persistiert bekaeme ein Spiel dauerhaft die Statistik eines anderen. Der
bestehende DQ-Duplikat-Check greift dafuer nicht, er schluesselt auf
``[source, source_entity_id]`` und nicht auf ``canonical_id``.

Der Resolver zaehlt seine Fuzzy-Vergleiche: ein Folge-Lauf mit vollstaendiger
Zuordnung fuehrt null davon aus (Akzeptanzkriterium).
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

log = logging.getLogger("squadvector.snapshot")

QUELLE = "sofascore"
EVENT_MAP_FILENAME = "event_map.json"

# Formatversion des Speichers: ein unbekanntes Format gilt als leer (plus
# Logzeile), nie als Fehler und nie als stillschweigend passend.
FORMAT_VERSION = 1

# Zeilentyp von core.source_map_game (mapping/engine.py): status, method.
STATUS_AUTO = "auto"
STATUS_UNMATCHED = "unmatched"
METHOD_FUZZY = "fuzzy"


@dataclass(frozen=True)
class Zuordnung:
    """Eine persistierte Zuordnung Spiel -> Sofascore-Event."""

    event_id: int
    score: float | None
    method: str


def _event_map_path(data_dir: Path) -> Path:
    return data_dir / "raw" / QUELLE / EVENT_MAP_FILENAME


class EventResolver:
    """Geteilte Zuordnung fuer Match-Stats-, Events- und Backfill-Phase.

    Cache-first: eine persistierte Zuordnung wird gelesen, nie neu gefuzzt.
    Nur was fehlt, geht durch rapidfuzz (``merke_zuordnung``, aufgerufen aus
    ``match_stats.resolve_event``). Die Fuzzy-Schwelle und der Algorithmus
    selbst bleiben unangetastet.
    """

    def __init__(self, data_dir: Path) -> None:
        self.path = _event_map_path(data_dir)
        self.zuordnungen: dict[int, Zuordnung] = {}
        # event_id -> game_id: der Eindeutigkeits-Guard beider Richtungen.
        self._besitzer: dict[int, int] = {}
        self.kollidierte_spiele: set[int] = set()
        self.kollidierte_events: set[int] = set()
        # Events, die in geladenen Runden-Antworten dieses Laufs auftauchten:
        # Basis der unmatched-Zeilen in core.source_map_game.
        self.gesehene_events: set[int] = set()
        self.fuzzy_vergleiche = 0
        self.neu = 0
        self._dirty = False
        self._geladen = self._load()

    # -- Speicher ----------------------------------------------------------

    def _load(self) -> int:
        try:
            raw = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return 0
        except OSError as exc:
            log.warning(
                "Zuordnung: %s ist nicht lesbar (%s) — der Lauf startet ohne "
                "persistierte Zuordnung und fuzzt neu.",
                self.path,
                exc,
            )
            return 0
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            log.warning(
                "Zuordnung: %s ist kein gueltiges JSON (%s) — gilt als leer, "
                "der Lauf fuzzt neu.",
                self.path,
                exc,
            )
            return 0
        if not isinstance(data, dict) or data.get("format") != FORMAT_VERSION:
            log.warning(
                "Zuordnung: %s traegt die Formatversion %r, dieser Code "
                "erwartet %d — die Datei gilt als leer, der Lauf fuzzt neu "
                "(nichts wird stillschweigend fehlinterpretiert).",
                self.path,
                data.get("format") if isinstance(data, dict) else None,
                FORMAT_VERSION,
            )
            return 0
        # Persistierte Kollisionen zuerst laden: ein Spielpaar, das schon
        # einmal auf dieselbe event-id kollidiert ist, bleibt dauerhaft
        # unmatched. Sonst fuzzt jeder Folge-Build es erneut, schreibt die
        # strittige Statistik erneut und das AC "zweiter Build fuzzt nicht
        # mehr" ist fuer dieses Paar dauerhaft verletzt (Korrektur ueber das
        # CLI-Flag --zuordnung-invalidieren).
        kollisionen = data.get("kollisionen")
        if isinstance(kollisionen, dict):
            for ev in kollisionen.get("events") or []:
                event_id = _as_int(ev)
                if event_id is not None:
                    self.kollidierte_events.add(event_id)
            for sp in kollisionen.get("spiele") or []:
                game_id = _as_int(sp)
                if game_id is not None:
                    self.kollidierte_spiele.add(game_id)
        eintraege = data.get("zuordnungen")
        if not isinstance(eintraege, dict):
            log.warning(
                "Zuordnung: %s hat keinen zuordnungen-Block — gilt als leer.",
                self.path,
            )
            return 0
        doppelte: set[int] = set()
        for key, value in eintraege.items():
            game_id = _as_int(key)
            if game_id is None or not isinstance(value, dict):
                continue
            event_id = _as_int(value.get("event_id"))
            if event_id is None:
                continue
            if game_id in self.kollidierte_spiele or event_id in self.kollidierte_events:
                # Ein als kollidiert persistiertes Spiel/Event bekommt nie eine
                # gueltige Zuordnung zurueck, auch wenn die Datei eine listet.
                continue
            score = value.get("score")
            score = float(score) if isinstance(score, (int, float)) and not isinstance(
                score, bool
            ) else None
            method = value.get("method")
            besitzer = self._besitzer.get(event_id)
            if besitzer is not None and besitzer != game_id:
                # Kaputter Speicher (zwei Spiele auf eine event-id): beide
                # Zuordnungen fallen weg, keine gewinnt still.
                doppelte.add(event_id)
                continue
            self.zuordnungen[game_id] = Zuordnung(
                event_id=event_id,
                score=score,
                method=str(method) if isinstance(method, str) else METHOD_FUZZY,
            )
            self._besitzer[event_id] = game_id
        for event_id in sorted(doppelte):
            besitzer = self._besitzer.pop(event_id, None)
            if besitzer is not None:
                self.zuordnungen.pop(besitzer, None)
            self.kollidierte_events.add(event_id)
            self._dirty = True
            log.warning(
                "Zuordnung: Sofascore-Event %d war im Speicher mehreren Spielen "
                "zugeordnet — alle betroffenen Zuordnungen wurden verworfen.",
                event_id,
            )
        return len(self.zuordnungen)

    def save(self) -> None:
        """Atomarer Speicher-Write (.part -> rename), Muster des Roh-Caches.

        Ein Schreibfehler degradiert nur die Persistenz: der Lauf bleibt
        gueltig, der naechste fuzzt neu.
        """
        if not self._dirty:
            return
        data = {
            "format": FORMAT_VERSION,
            "quelle": QUELLE,
            "zuordnungen": {
                str(game_id): {
                    "event_id": z.event_id,
                    "score": z.score,
                    "method": z.method,
                }
                for game_id, z in sorted(self.zuordnungen.items())
            },
            # Kollisionen dauerhaft: kein Folge-Build fuzzt das Paar erneut und
            # schreibt die strittige Statistik erneut (Dauer-Flackern).
            "kollisionen": {
                "events": sorted(self.kollidierte_events),
                "spiele": sorted(self.kollidierte_spiele),
            },
        }
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            part = self.path.with_suffix(self.path.suffix + ".part")
            part.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            part.rename(self.path)
        except OSError as exc:
            log.warning(
                "Zuordnung: %s liess sich nicht schreiben (%s) — der Lauf bleibt "
                "gueltig, der naechste fuzzt neu.",
                self.path,
                exc,
            )
            return
        self._dirty = False

    # -- Auflaesung --------------------------------------------------------

    def zugeordnet(self, game_id: int) -> Zuordnung | None:
        """Persistierte Zuordnung des Spiels, sonst None (dann wird gefuzzt)."""
        return self.zuordnungen.get(game_id)

    def kollidiert(self, game_id: int) -> bool:
        return game_id in self.kollidierte_spiele

    def merke_events(self, events: Any) -> None:
        """Event-ids einer Runden-Antwort vormerken (unmatched-Basis)."""
        if not isinstance(events, list):
            return
        for event in events:
            if isinstance(event, dict):
                event_id = _as_int(event.get("id"))
                if event_id is not None:
                    self.gesehene_events.add(event_id)

    def zaehle_fuzzy(self) -> None:
        self.fuzzy_vergleiche += 1

    def merke_zuordnung(self, game_id: int, event_id: int, score: float | None) -> bool:
        """Neue Zuordnung eintragen; False heisst Kollision (beide unmatched).

        Der rapidfuzz-Score wird durchgereicht und nicht auf NULL gesetzt:
        sonst waere eine Grenzwert-Zuordnung im Bericht nicht mehr von einem
        exakten Treffer zu unterscheiden.
        """
        if event_id in self.kollidierte_events:
            if game_id not in self.kollidierte_spiele:
                self.kollidierte_spiele.add(game_id)
                # Auch ein neu auf ein bekannt-kollidiertes Event gefuzztes
                # Spiel muss persistiert werden, sonst fuzzt es der naechste
                # Build erneut.
                self._dirty = True
            return False
        besitzer = self._besitzer.get(event_id)
        if besitzer is not None and besitzer != game_id:
            self._kollision(event_id, besitzer, game_id)
            return False
        self.zuordnungen[game_id] = Zuordnung(
            event_id=event_id, score=score, method=METHOD_FUZZY
        )
        self._besitzer[event_id] = game_id
        self.neu += 1
        self._dirty = True
        return True

    def _kollision(self, event_id: int, alt_game: int, neu_game: int) -> None:
        self.kollidierte_events.add(event_id)
        self.kollidierte_spiele.update({alt_game, neu_game})
        self.zuordnungen.pop(alt_game, None)
        self.zuordnungen.pop(neu_game, None)
        self._besitzer.pop(event_id, None)
        self._dirty = True
        log.warning(
            "Zuordnung: Spiel %d und Spiel %d zeigen beide auf Sofascore-Event "
            "%d — KEINE der beiden Zuordnungen wird persistiert, beide bleiben "
            "unmatched. Eine persistierte Fehlzuordnung wuerde einem Spiel "
            "dauerhaft die Statistik des anderen geben.",
            alt_game,
            neu_game,
            event_id,
        )

    # -- Projektion und Bilanz ---------------------------------------------

    def source_map_rows(self, bekannte_game_ids: set[int]) -> list[list[Any]]:
        """Zeilen fuer core.source_map_game (Anhang-Vertrag, INSERT ohne CREATE).

        Zeilentyp wie mapping/engine.py: (source, source_entity_id,
        canonical_id, status, method, score). Der Schluessel des
        DQ-Duplikat-Checks ist (source, source_entity_id) — jede Sofascore-
        event-id erscheint deshalb genau einmal. Zuordnungen auf eine
        canonical_id, die core.game nicht (mehr) kennt, werden gefiltert.
        """
        rows: list[list[Any]] = []
        vergeben: set[int] = set()
        for game_id, z in sorted(self.zuordnungen.items()):
            if game_id not in bekannte_game_ids:
                continue
            rows.append(
                [QUELLE, str(z.event_id), game_id, STATUS_AUTO, z.method, z.score]
            )
            vergeben.add(z.event_id)
        # Gesehene, aber keinem kanonischen Spiel zugeordnete Events (auch die
        # kollidierten): unmatched, canonical_id NULL — nie falsch zugeordnet.
        offen = (self.gesehene_events | self.kollidierte_events) - vergeben
        for event_id in sorted(offen):
            rows.append([QUELLE, str(event_id), None, STATUS_UNMATCHED, None, None])
        return rows

    def invalidiere(self, game_ids: set[int] | None = None) -> int:
        """Verwirft persistierte Zuordnungen, damit sie neu gefuzzt werden.

        ``game_ids=None`` setzt die ganze Zuordnung zurueck (inklusive der
        persistierten Kollisionen): ein Folge-Build fuzzt alles neu. Mit einer
        Menge werden nur diese Spiele aus der Zuordnung genommen — der Weg, um
        einen Fehlmatch je Liga oder Saison zu korrigieren, ohne den ganzen
        Bestand neu zu fuzzen. Liefert die Zahl der verworfenen Zuordnungen.
        """
        if game_ids is None:
            verworfen = len(self.zuordnungen)
            self.zuordnungen.clear()
            self._besitzer.clear()
            self.kollidierte_events.clear()
            self.kollidierte_spiele.clear()
            self._dirty = True
            return verworfen
        verworfen = 0
        for game_id in game_ids:
            z = self.zuordnungen.pop(game_id, None)
            if z is not None:
                self._besitzer.pop(z.event_id, None)
                verworfen += 1
            if game_id in self.kollidierte_spiele:
                self.kollidierte_spiele.discard(game_id)
                verworfen += 1
        if verworfen:
            self._dirty = True
        return verworfen

    def statistik(self) -> dict[str, Any]:
        """Zuordnungs-Bilanz fuers Manifest (neben der Request-Bilanz)."""
        return {
            "quelle": QUELLE,
            "aus_speicher": self._geladen,
            "neu_gefuzzt": self.neu,
            "fuzzy_vergleiche": self.fuzzy_vergleiche,
            "persistiert": len(self.zuordnungen),
            "gesehene_events": len(self.gesehene_events),
            "kollisionen": len(self.kollidierte_events),
        }


def _as_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            return None
    return None
