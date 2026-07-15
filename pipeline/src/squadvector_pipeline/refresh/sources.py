"""Refresh-Quellen (FR-47): Registry-Vertrag plus espn und transfermarkt-register.

Der Vertrag ist die Andockstelle spaeterer Epics: eine Quelle hat einen
Namen und eine ``refresh(ctx)``-Faehigkeit, die Registry
(``build_refresh_registry``) meldet sie an. Neue Quellen erweitern die
Registry, ohne das Job-Framework (jobs/runner.py) anzufassen.

Inkrementell (NFR-2): espn zieht nur die aktuelle Saison ueber die
soccerdata-current-season-Semantik (abgeschlossene Saisons kommen aus dem
Cache, historische Cache-Dateien bleiben byte-identisch), strikt
sequenziell mit derselben Drossel-/Budget-Mechanik wie die Inventur.
transfermarkt-register vergleicht den Remote-Stand (Last-Modified) der
R2-Dateien per HEAD gegen die Meta-Datei und laedt nur bei neuerem Stand.
"""

from __future__ import annotations

import logging
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from ..brand import PIPELINE_USER_AGENT
from ..inventory.throttle import Throttle

log = logging.getLogger("squadvector.refresh")


@dataclass(frozen=True)
class RefreshContext:
    """Kontext eines Quell-Laufs; bewusst schmal (Andockstelle, AR-18)."""

    data_dir: Path


@dataclass(frozen=True)
class RefreshOutcome:
    """Ergebnis eines Quell-Laufs fuer status.json und Log."""

    status: str  # ok | fehler | budget_stopp (core.jobs-Quellen-Status)
    message: str
    requests: int
    duration_s: float


class RefreshSource:
    """Registry-Vertrag: Name plus refresh(ctx)-Faehigkeit.

    ``coverage_sources`` nennt die Quellen-Namen, unter denen diese
    Refresh-Quelle in der Coverage (meta.coverage_levels) erscheint —
    der Refresh-Name muss nicht dem Coverage-Namen entsprechen
    (transfermarkt-register schreibt Coverage unter 'transfermarkt').
    Leer heisst: der Refresh-Name ist zugleich der Coverage-Name.
    """

    name: str
    coverage_sources: list[str] = []

    def refresh(self, ctx: RefreshContext) -> RefreshOutcome:
        raise NotImplementedError


class EspnRefreshSource(RefreshSource):
    """ESPN-Spielplan/Ergebnis-Refresh: nur aktuelle Saison, nur Ligen mit Bestand.

    Laeuft ueber die Inventur-Maschinerie (run_single_source): dieselbe
    Drossel, dieselbe Budget-Mechanik, Coverage und Lauf-Protokoll landen
    im Inventur-Report — der anschliessende Build uebernimmt den neuen
    Stichtag. Kein Re-Scrape: soccerdata bedient abgeschlossene Saisons aus
    dem Cache, nur fehlende oder aktuelle Spieltage kosten Requests.
    """

    name = "espn"
    coverage_sources = ["espn"]

    def refresh(self, ctx: RefreshContext) -> RefreshOutcome:
        from ..inventory.adapters.base import prepare_soccerdata
        from ..inventory.registry import build_registry, load_inventory_config
        from ..inventory.report import ReportStore
        from ..inventory.runner import run_single_source

        store = ReportStore(ctx.data_dir)
        if not store.exists():
            return RefreshOutcome(
                status="ok",
                message=(
                    "Kein espn-Bestand inventarisiert: nichts zu aktualisieren "
                    "(erst eine Inventur ausfuehren)."
                ),
                requests=0,
                duration_s=0.0,
            )

        config = load_inventory_config()
        registry = build_registry(config)
        if "espn" not in registry:
            return RefreshOutcome(
                status="fehler",
                message="Quelle 'espn' ist in configs/inventory.yaml nicht konfiguriert.",
                requests=0,
                duration_s=0.0,
            )
        adapter = registry["espn"]
        default_seasons = list(config.get("seasons", {}).get("default", []))
        if not default_seasons:
            return RefreshOutcome(
                status="fehler",
                message="configs/inventory.yaml traegt keine Default-Saisons (seasons.default).",
                requests=0,
                duration_s=0.0,
            )
        current_season = max(int(s) for s in default_seasons)

        leagues = self._leagues_with_bestand(store, adapter.leagues)
        if not leagues:
            return RefreshOutcome(
                status="ok",
                message=(
                    "Kein espn-Bestand inventarisiert: nichts zu aktualisieren "
                    "(erst eine Inventur ausfuehren)."
                ),
                requests=0,
                duration_s=0.0,
            )

        # Transparenz ins Quell-Protokoll: die "aktuelle Saison" ist das
        # Maximum aus configs/inventory.yaml (seasons.default), kein Kalender.
        log.info(
            "Refresh espn: aktuelle Saison %d (Maximum aus configs/inventory.yaml "
            "seasons.default), Ligen mit Bestand: %s",
            current_season,
            ", ".join(leagues),
        )
        # SOCCERDATA_DIR auf data/raw zeigen lassen (muss vor dem ersten
        # soccerdata-Import laufen) — run_sources macht das fuer die
        # Inventur, hier laeuft run_single_source direkt.
        prepare_soccerdata(ctx.data_dir)
        outcome = run_single_source(
            adapter,
            leagues=leagues,
            seasons=[current_season],
            budgets=config.get("budgets", {}) or {},
            data_dir=ctx.data_dir,
            store=store,
        )
        message = outcome.message or (
            f"Saison {current_season}: {outcome.coverage_row_count} Coverage-Zeilen, "
            f"{outcome.new_cache_files} neue, {outcome.overwritten_cache_files} "
            "ueberschriebene Cache-Dateien."
        )
        # Ehrliche HTTP-Zaehlung: soccerdata-Requests sind nicht direkt
        # zaehlbar, das Cache-Datei-Delta ist der belastbare Naeherungswert
        # (Muster der Inventur); ohne Delta bleibt die Reader-Aufruf-Zahl.
        file_based = outcome.new_cache_files + outcome.overwritten_cache_files
        return RefreshOutcome(
            status=outcome.status,
            message=message,
            requests=file_based or outcome.requests,
            duration_s=outcome.duration_s,
        )

    @staticmethod
    def _leagues_with_bestand(store, configured: list[str]) -> list[str]:
        """Nur Ligen aktualisieren, die schon inventarisiert sind (inkrementell):
        ein Refresh ueber unbekannte Ligen waere ein Erst-Scrape, kein Delta."""
        if not store.exists():
            return []
        coverage = store.latest_coverage()
        if coverage.height == 0:
            return []
        seen = set(
            coverage.filter(coverage["source"] == "espn")["league"].drop_nulls().to_list()
        )
        return [league for league in configured if league in seen]


class TransfermarktRegisterRefreshSource(RefreshSource):
    """Register-Dateien (players/clubs/games.csv.gz) von der R2-Route neu laden,
    wenn der Remote-Stand neuer ist: 1 HEAD je Datei, 1 GET nur bei Aenderung.

    Loest den 1.6-Defer "Register-Refresh". reep bleibt statisch (CC0-Register,
    Refresh bei Bedarf manuell).
    """

    name = "transfermarkt-register"
    # Coverage-Zeilen dieser Dateien laufen unter dem Quellen-Namen
    # 'transfermarkt' (Inventur/Mapping), nicht unter dem Refresh-Namen.
    coverage_sources = ["transfermarkt"]

    def refresh(self, ctx: RefreshContext) -> RefreshOutcome:
        # Bestehendes Download-Muster aus dem Mapping-Ingest wiederverwenden
        # (atomar .part -> rename, Meta-Datei mit Last-Modified).
        from ..mapping.ingest import R2_BASE, TM_FILES, download_raw_file, raw_meta_path

        throttle = Throttle(1.0)
        base = ctx.data_dir / "raw" / "transfermarkt"
        t0 = time.monotonic()
        requests = 0
        errors = 0
        parts: list[str] = []
        for name in TM_FILES:
            filename = f"{name}.csv.gz"
            target = base / filename
            url = f"{R2_BASE}/{filename}"
            # Fehler-Isolation je Datei: ein Timeout bei players darf clubs
            # und games nicht abbrechen; das Teil-Protokoll bleibt sichtbar.
            try:
                if not target.exists():
                    throttle.wait()
                    requests += 1
                    download_raw_file(url, target, "transfermarkt")
                    parts.append(f"{filename} fehlte lokal und wurde geladen")
                    continue

                throttle.wait()
                requests += 1
                remote_stand = self._head_last_modified(url)
                local_stand = self._local_stand(raw_meta_path(target))
                if remote_stand is None:
                    parts.append(
                        f"{filename} ohne Remote-Stand (kein Last-Modified), Bestand bleibt"
                    )
                    log.info("Refresh transfermarkt-register: %s ohne Last-Modified.", filename)
                elif local_stand == remote_stand:
                    parts.append(f"{filename} unveraendert")
                    log.info(
                        "Refresh transfermarkt-register: %s unveraendert (Stand %s).",
                        filename,
                        remote_stand,
                    )
                else:
                    log.info(
                        "Refresh transfermarkt-register: %s neuer Stand %s (lokal %s), lade neu.",
                        filename,
                        remote_stand,
                        local_stand or "unbekannt",
                    )
                    throttle.wait()
                    requests += 1
                    download_raw_file(url, target, "transfermarkt")
                    parts.append(f"{filename} neu geladen (Stand {remote_stand})")
            except Exception as exc:  # noqa: BLE001 - Fehler-Isolation je Datei
                errors += 1
                parts.append(f"{filename} fehlgeschlagen: {type(exc).__name__}: {exc}")
                log.warning(
                    "Refresh transfermarkt-register: %s fehlgeschlagen: %s", filename, exc
                )
        return RefreshOutcome(
            status="fehler" if errors else "ok",
            message="; ".join(parts) + ".",
            requests=requests,
            duration_s=time.monotonic() - t0,
        )

    @staticmethod
    def _head_last_modified(url: str) -> str | None:
        request = urllib.request.Request(
            url, method="HEAD", headers={"User-Agent": PIPELINE_USER_AGENT}
        )
        log.info("Refresh transfermarkt-register: HEAD %s", url)
        with urllib.request.urlopen(request, timeout=60) as resp:
            return resp.headers.get("Last-Modified")

    @staticmethod
    def _local_stand(meta_path: Path) -> str | None:
        import json

        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        stand = meta.get("last_modified")
        return stand if isinstance(stand, str) else None


def build_refresh_registry() -> dict[str, RefreshSource]:
    """Registrierte Refresh-Quellen dieser Baustufe (Erweiterung nach hinten)."""
    sources: list[RefreshSource] = [
        EspnRefreshSource(),
        TransfermarktRegisterRefreshSource(),
    ]
    return {source.name: source for source in sources}
