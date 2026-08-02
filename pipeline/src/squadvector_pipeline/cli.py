"""Pipeline-CLI-Entrypoint.

Subcommands: ``inventory`` (Daten-Inventur je Quelle plus die zwei
Pflicht-Verprobungen), ``inventory-report`` (tabellarische Ausgabe des
Coverage-Reports aus DuckDB), ``build`` (versionierter Snapshot mit
atomarer Aktivierung), ``mark-example`` (Beispiel-Version markieren),
``seed-import`` (Repo-Beispiel-Snapshot uebernehmen), ``refresh``
(inkrementeller Quell-Refresh als Job mit status.json, danach Build durch
das DQ-Gate), ``backfill`` (Sofascore-Backfill ueber das konfigurierte
Fenster, eigenes Budget, resumierbar), ``cache-sweep`` (Art.-9-Strip auf den
ganzen Rohbestand), ``cv-preflight`` (modellfreier Eignungs-Check eines
hochgeladenen Videos als Job), ``cv-modelle-holen`` (Modell-Gewichte der
Auswahl-Gate-Kandidaten einmalig nach data/models/ laden), ``cv-tracking``
(Voll-Lauf: Objekterkennung, Team-Zuordnung, Spieler- und Ball-Tracking als
Job), ``cv-auswahl-gate`` (beide Kandidaten ueber dasselbe annotierte
Referenz-Segment messen und den versionierten Entscheid schreiben),
``cv-messbasis`` (Fragmentlaengen, Reprojektionsfehler nach Entfernung und
Team-Trefferquote gegen dasselbe Segment messen), ``cv-nachtraining``
(Pseudo-Labels aus eigenem Material erzeugen und den Detektor lokal
nachtrainieren), ``cv-nachtraining-gate`` (das nachtrainierte Gewicht gegen
dieselbe Ground Truth messen und den Entscheid schreiben),
``cv-ball-sonde`` (bewegungsbasierte Ball-Kandidaten auf den bestehenden
Kacheln messen und den Befund schreiben) und
``jobs-cleanup`` (alte Job-Verzeichnisse raeumen).
Meldungen deutsch, Code englisch.
"""

from __future__ import annotations

import argparse
import logging
import sys

import polars as pl

from .brand import PIPELINE_DESCRIPTION


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="squadvector-pipeline",
        description=PIPELINE_DESCRIPTION,
    )
    sub = parser.add_subparsers(dest="command")

    inv = sub.add_parser(
        "inventory",
        help="Daten-Inventur ausfuehren (je Quelle, strikt sequenziell, cache-first)",
    )
    inv.add_argument(
        "--source",
        help="Quelle(n), kommasepariert (z. B. clubelo oder clubelo,espn)",
    )
    inv.add_argument("--league", help='Liga-Filter, z. B. "GER-Bundesliga"')
    inv.add_argument("--season", type=int, help="Saison als Startjahr, z. B. 2024")
    inv.add_argument(
        "--probe",
        choices=["heatmap", "tm-game-ids"],
        help="Pflicht-Verprobung ausfuehren (Sofascore-Heatmap bzw. Transfermarkt-game_ids)",
    )

    sub.add_parser(
        "inventory-report",
        help="Coverage-Report anzeigen (aus data/raw/inventory/inventory.duckdb)",
    )

    build = sub.add_parser(
        "build",
        help="Snapshot aus dem inventarisierten Roh-Bestand bauen und atomar aktivieren",
    )
    build.add_argument(
        "--beispiel",
        action="store_true",
        help=(
            "Beispiel-Fixierung anwenden (configs/beispiel_fixierung.yaml): "
            "kuratierte Spiele werden auf live bzw. anstehend fixiert (Story 2.6)"
        ),
    )

    backfill = sub.add_parser(
        "backfill",
        help=(
            "Sofascore-Backfill ueber das konfigurierte Fenster "
            "(sofascore.backfill in configs/domain.yaml): eigenes Budget, "
            "Round-Robin ueber Liga mal Saison, resumierbar, waermt "
            "statistics, graph und incidents"
        ),
    )
    backfill.add_argument(
        "--job-id",
        help="Job-ID des Aufrufers (setzt die API beim detachten Start)",
    )

    sub.add_parser(
        "cache-sweep",
        help=(
            "Einmaliger Sweep ueber data/raw/sofascore/: cache.strip_fields "
            "auf ALLE vorhandenen Dateien anwenden (Art. 9 DSGVO)"
        ),
    )

    invalidieren = sub.add_parser(
        "zuordnung-invalidieren",
        help=(
            "Persistierte Sofascore-Zuordnung (event_map.json) verwerfen, "
            "damit ein Folge-Build neu fuzzt (Fehlmatch korrigieren). Ohne "
            "Filter ganz, mit --liga/--saison nur die betroffenen Spiele"
        ),
    )
    invalidieren.add_argument(
        "--liga",
        help="Nur Spiele dieses Wettbewerbs-Codes verwerfen, z. B. L1",
    )
    invalidieren.add_argument(
        "--saison",
        type=int,
        help="Nur Spiele dieses Startjahres verwerfen, z. B. 2024",
    )

    mark = sub.add_parser(
        "mark-example",
        help="Snapshot-Version als Beispiel markieren (example.json, atomar)",
    )
    mark.add_argument("version", help="Snapshot-Version, z. B. 0001_20260712")

    seed = sub.add_parser(
        "seed-import",
        help="Beispiel-Snapshot aus seed/ importieren (Schema- und Manifest-Check) und aktivieren",
    )
    seed.add_argument(
        "--seed-dir",
        help="Quellverzeichnis der Seed-Kopie (Default: seed/ im Repo)",
    )

    refresh = sub.add_parser(
        "refresh",
        help=(
            "Inkrementeller Refresh der registrierten Quellen als Job "
            "(status.json, Log, Cancel), danach Snapshot-Build durch das DQ-Gate"
        ),
    )
    refresh.add_argument(
        "--source",
        help="Nur diese Quelle aktualisieren (Einzel-Retry), z. B. espn",
    )
    refresh.add_argument(
        "--job-id",
        help="Job-ID des Aufrufers (setzt die API beim detachten Start)",
    )

    preflight = sub.add_parser(
        "cv-preflight",
        help=(
            "Pre-Flight-Eignungs-Check eines hochgeladenen Videos als Job "
            "(modellfrei, status.json, Log, Cancel)"
        ),
    )
    preflight.add_argument(
        "--job-id",
        required=True,
        help="Job-ID des Aufrufers (setzt die API beim detachten Start)",
    )
    preflight.add_argument(
        "--analyse-id",
        required=True,
        help="Analyse-ID: das Video liegt unter data/cv/<analyse-id>/input/",
    )

    modelle = sub.add_parser(
        "cv-modelle-holen",
        help=(
            "Modell-Gewichte der Auswahl-Gate-Kandidaten einmalig nach "
            "data/models/ laden (der Tracking-Job laedt nie still nach)"
        ),
    )
    modelle.add_argument(
        "--kandidat",
        default="alle",
        help=(
            "Nur diesen Kandidaten aus vision.auswahl_gate.kandidaten holen "
            "(Default: alle)"
        ),
    )

    tracking = sub.add_parser(
        "cv-tracking",
        help=(
            "Tracking-Voll-Lauf eines hochgeladenen Videos als Job "
            "(Objekterkennung, Team-Zuordnung, Spieler- und Ball-Tracking)"
        ),
    )
    tracking.add_argument(
        "--job-id",
        required=True,
        help="Job-ID des Aufrufers (setzt die API beim detachten Start)",
    )
    tracking.add_argument(
        "--analyse-id",
        required=True,
        help="Analyse-ID: das Video liegt unter data/cv/<analyse-id>/input/",
    )
    tracking.add_argument(
        "--kandidat",
        required=True,
        help="Kandidat aus vision.auswahl_gate.kandidaten, z. B. a",
    )

    gate = sub.add_parser(
        "cv-auswahl-gate",
        help=(
            "Auswahl-Gate: beide Kandidaten ueber dasselbe annotierte Segment "
            "des Referenzvideos messen (AR-21, kein Job, kein Server)"
        ),
    )
    gate.add_argument(
        "--video",
        required=True,
        help="Video-Auszug des Referenzvideos (scripts/referenzvideo.py excerpt)",
    )
    gate.add_argument(
        "--gsr",
        required=True,
        help="GSR-Slice desselben Auszugs (Ground-Truth, COCO-artig)",
    )
    gate.add_argument(
        "--minuten",
        type=float,
        default=10.0,
        help="Laenge des Segments in Minuten (Default 10, traegt die ID-Wechsel-Kennzahl)",
    )
    gate.add_argument(
        "--ausgabe",
        required=True,
        help="Ziel des Markdown-Berichts; die Rohzahlen gehen als .json daneben",
    )

    heuristik = sub.add_parser(
        "cv-heuristik-gate",
        help=(
            "Heuristik-Gate (Story 8.3B): Pass- und Schuss-Praezision gegen die "
            "annotierten BAS-Minuten des Referenzvideos messen (kein Job, kein Server)"
        ),
    )
    heuristik.add_argument(
        "--video",
        required=True,
        help="Video-Auszug des Referenzvideos (scripts/referenzvideo.py excerpt)",
    )
    heuristik.add_argument(
        "--bas",
        required=True,
        help="BAS-Slice desselben Auszugs (Ground-Truth der Ereignisse)",
    )
    heuristik.add_argument(
        "--minuten",
        type=float,
        default=10.0,
        help="Laenge des gemessenen Fensters in Minuten (Default 10)",
    )
    heuristik.add_argument(
        "--ausgabe",
        required=True,
        help="Ziel des Markdown-Berichts; die Rohzahlen gehen als .json daneben",
    )

    messbasis = sub.add_parser(
        "cv-messbasis",
        help=(
            "Messbasis (Story 8.6): Fragmentlaengen, Reprojektionsfehler nach "
            "Entfernung und Team-Trefferquote gegen das annotierte "
            "Referenz-Segment messen (kein Job, kein Server)"
        ),
    )
    messbasis.add_argument(
        "--video",
        required=True,
        help="Video-Auszug des Referenzvideos (scripts/referenzvideo.py excerpt)",
    )
    messbasis.add_argument(
        "--gsr",
        required=True,
        help="GSR-Ground-Truth desselben Auszugs (Boxen, Rolle und Team)",
    )
    messbasis.add_argument(
        "--minuten",
        type=float,
        default=10.0,
        help="Laenge des gemessenen Segments in Minuten (Default 10)",
    )
    messbasis.add_argument(
        "--ausgabe",
        required=True,
        help=(
            "Stamm der drei Befund-Artefakte; je Befund entstehen "
            "<stamm>-<befund>.md und .json"
        ),
    )

    nachtraining = sub.add_parser(
        "cv-nachtraining",
        help=(
            "Nachtraining (Story 8.8): Pseudo-Labels aus eigenem Material "
            "erzeugen und den Detektor lokal nachtrainieren. Braucht die GPU "
            "allein, nimmt aber bewusst keinen Lock (kein Job, kein Server)"
        ),
    )
    nachtraining.add_argument(
        "--video",
        action="append",
        required=True,
        help="Trainingsvideo; mehrfach angebbar (je Aufruf ein --video)",
    )
    nachtraining.add_argument(
        "--max-frames-je-video",
        type=int,
        default=None,
        help=(
            "Obergrenze der GELABELTEN Frames je Video (nicht der gelesenen), "
            "fuer einen kurzen Probelauf und den Determinismus-Beleg"
        ),
    )
    nachtraining.add_argument(
        "--arbeitsverzeichnis",
        required=True,
        help="Ablage der Kacheln, labels.jsonl und bilanz.json (Arbeitsstand, kein Artefakt)",
    )
    nachtraining.add_argument(
        "--ausgabe",
        required=True,
        help="Modell-Slug des Ergebnisses, z. B. goalgebra/dfine-medium-nachtrainiert",
    )

    nachtraining_gate = sub.add_parser(
        "cv-nachtraining-gate",
        help=(
            "Nachtrainings-Gate (Story 8.8): das nachtrainierte Gewicht mit "
            "unveraendertem Tracker gegen dieselbe Ground Truth wie das "
            "Auswahl-Gate messen und den Entscheid schreiben (AR-21)"
        ),
    )
    nachtraining_gate.add_argument(
        "--video",
        required=True,
        help="Video-Auszug des Referenzvideos (scripts/referenzvideo.py excerpt)",
    )
    nachtraining_gate.add_argument(
        "--gsr",
        required=True,
        help="GSR-Slice desselben Auszugs (Ground-Truth, COCO-artig)",
    )
    nachtraining_gate.add_argument(
        "--minuten",
        type=float,
        default=10.0,
        help="Laenge des gemessenen Segments in Minuten (Default 10)",
    )
    nachtraining_gate.add_argument(
        "--gewichte",
        required=True,
        help="Modell-Slug des nachtrainierten Gewichts unter data/models/",
    )
    nachtraining_gate.add_argument(
        "--ausgabe",
        required=True,
        help="Stamm des Entscheid-Artefakts; daraus entstehen <stamm>.md und <stamm>.json",
    )

    ball_sonde = sub.add_parser(
        "cv-ball-sonde",
        help=(
            "Ball-Sonde (Story 8.10): bewegungsbasierte Ball-Kandidaten auf den "
            "bestehenden Kacheln gegen das annotierte Referenz-Segment messen "
            "und den Befund schreiben (kein Job, kein Server, kein Gate)"
        ),
    )
    ball_sonde.add_argument(
        "--video",
        required=True,
        help="Video-Auszug des Referenzvideos (scripts/referenzvideo.py excerpt)",
    )
    ball_sonde.add_argument(
        "--gsr",
        required=True,
        help="GSR-Ground-Truth desselben Auszugs (Boxen und Rolle)",
    )
    ball_sonde.add_argument(
        "--minuten",
        type=float,
        default=10.0,
        help="Laenge des abgetasteten Segments in Minuten (Default 10)",
    )
    ball_sonde.add_argument(
        "--ausgabe",
        required=True,
        help="Stamm des Befund-Artefakts; daraus entstehen <stamm>.md und <stamm>.json",
    )

    formatspanne = sub.add_parser(
        "cv-formatspanne",
        help=(
            "Formatspanne des Detektors (Story 8.14): das vorhandene "
            "Videomaterial inventarisieren und je Videoformat auf kurzen "
            "Klippen vier GT-freie Groessen messen (kein Job, kein Server, "
            "kein Gate)"
        ),
    )
    formatspanne.add_argument(
        "--verzeichnis",
        required=True,
        help="Verzeichnis mit dem Videomaterial (z. B. files)",
    )
    formatspanne.add_argument(
        "--ausgabe",
        required=True,
        help="Stamm des Befund-Artefakts; daraus entstehen <stamm>.md und <stamm>.json",
    )
    formatspanne.add_argument(
        "--klipp-s",
        type=float,
        default=None,
        help=(
            "Klipp-Laenge in Sekunden; ohne Angabe gilt vision.formatspanne."
            "klipp_s. Ein Override macht den Lauf zum Messlauf, das Artefakt "
            "fuehrt dann Config-Wert und wirksamen Wert nebeneinander"
        ),
    )

    cleanup = sub.add_parser(
        "jobs-cleanup",
        help="Alte Job-Verzeichnisse raeumen (die letzten N bleiben, configs/domain.yaml)",
    )
    cleanup.add_argument(
        "--keep",
        type=int,
        help="Abweichende Anzahl zu behaltender Jobs (Default: jobs.jobs_keep_last)",
    )
    return parser


def _configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%H:%M:%S",
    )


def _cmd_inventory(args: argparse.Namespace) -> int:
    import yaml

    from squadvector_core.config import get_data_dir

    from .inventory import probes
    from .inventory.adapters.base import InventoryError
    from .inventory.registry import build_registry, load_inventory_config
    from .inventory.report import ReportStore
    from .inventory.runner import run_sources

    try:
        data_dir = get_data_dir()
    except (ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 2

    try:
        config = load_inventory_config()
        registry = build_registry(config)
    except (OSError, yaml.YAMLError, KeyError, InventoryError) as exc:
        print(f"Inventur-Konfiguration fehlerhaft: {exc}", file=sys.stderr)
        return 2
    store = ReportStore(data_dir)

    if args.probe:
        if args.source:
            print("Bitte entweder --source oder --probe angeben, nicht beides.", file=sys.stderr)
            return 2
        if args.league or args.season is not None:
            print(
                "Die Verprobung (--probe) laeuft ohne --league/--season. "
                "Bitte die Filter weglassen.",
                file=sys.stderr,
            )
            return 2
        runner = probes.probe_heatmap if args.probe == "heatmap" else probes.probe_tm_game_ids
        try:
            outcome = runner(data_dir, store, config)
        except InventoryError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        print(f"Verprobung {outcome.probe} abgeschlossen ({outcome.requests} Requests, "
              f"{outcome.duration_s:.1f}s). Befund:")
        print(outcome.befund)
        return 0 if outcome.status == "ok" else 1

    if args.league is not None and not args.league.strip():
        print(
            'Liga-Filter ist leer. Bitte eine Liga angeben, z. B. "GER-Bundesliga".',
            file=sys.stderr,
        )
        return 2

    if args.season is not None and not 1990 <= args.season <= 2026:
        print(
            f"Saison {args.season} liegt ausserhalb des plausiblen Bereichs 1990-2026.",
            file=sys.stderr,
        )
        return 2

    if not args.source:
        print(
            "Keine Quelle angegeben. Registrierte Quellen: "
            + ", ".join(sorted(registry)),
            file=sys.stderr,
        )
        return 2

    parts = [s.strip() for s in args.source.split(",")]
    if any(not p for p in parts):
        print(
            "Leere Quellen-Namen in --source. Registrierte Quellen: "
            + ", ".join(sorted(registry)),
            file=sys.stderr,
        )
        return 2
    names = list(dict.fromkeys(parts))
    unknown = [n for n in names if n not in registry]
    if unknown:
        print(
            f"Unbekannte Quelle(n): {', '.join(unknown)}. "
            "Registrierte Quellen: " + ", ".join(sorted(registry)),
            file=sys.stderr,
        )
        return 2

    if args.league:
        missing = [n for n in names if args.league not in registry[n].leagues]
        if missing:
            for name in missing:
                print(
                    f"Quelle '{name}' deckt Liga '{args.league}' laut Katalog nicht ab. "
                    "Verfuegbare Ligen: " + (", ".join(registry[name].leagues) or "keine"),
                    file=sys.stderr,
                )
            return 2

    outcomes = run_sources(
        names,
        registry=registry,
        config=config,
        data_dir=data_dir,
        store=store,
        league=args.league,
        season=args.season,
    )
    for outcome in outcomes:
        line = (
            f"Quelle {outcome.source}: Status {outcome.status}, "
            f"{outcome.coverage_row_count} Coverage-Zeilen, {outcome.requests} direkte Requests, "
            f"{outcome.new_cache_files} neue, {outcome.overwritten_cache_files} ueberschriebene "
            f"Cache-Dateien, {outcome.duration_s:.1f}s"
        )
        if outcome.message:
            line += f" ({outcome.message})"
        print(line)
    print(f"Report: {store.db_path}")
    return 0 if all(o.status == "ok" for o in outcomes) else 1


def _format_fill(rate: float | None) -> str:
    if rate is None:
        return "-"
    return f"{rate * 100:.1f}".replace(".", ",") + " %"


def _print_frame(frame: pl.DataFrame, columns: list[tuple[str, str]]) -> None:
    """Fixed-width table output; columns = [(df_column, header), ...]."""
    rows = [
        [("-" if row[c] is None else str(row[c])) for c, _ in columns]
        for row in frame.iter_rows(named=True)
    ]
    headers = [h for _, h in columns]
    widths = [
        max(len(headers[i]), *(len(r[i]) for r in rows)) if rows else len(headers[i])
        for i in range(len(headers))
    ]
    print("  ".join(h.ljust(widths[i]) for i, h in enumerate(headers)))
    print("  ".join("-" * w for w in widths))
    for r in rows:
        print("  ".join(r[i].ljust(widths[i]) for i in range(len(headers))))


def _cmd_inventory_report() -> int:
    from squadvector_core.config import get_data_dir

    from .inventory.adapters.base import InventoryError
    from .inventory.report import ReportStore

    try:
        data_dir = get_data_dir()
    except (ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 2

    store = ReportStore(data_dir)
    if not store.exists():
        print(
            "Noch kein Coverage-Report vorhanden. Erst eine Inventur ausfuehren, z. B.: "
            "squadvector-pipeline inventory --source clubelo"
        )
        return 0

    try:
        return _print_inventory_report(store)
    except InventoryError as exc:
        print(str(exc), file=sys.stderr)
        return 2


def _print_inventory_report(store) -> int:
    coverage = store.latest_coverage()
    if coverage.height == 0:
        print(
            "Der Report ist noch leer (keine Coverage-Zeilen). Erst eine Inventur "
            "ausfuehren, z. B.: squadvector-pipeline inventory --source clubelo"
        )
    else:
        coverage = coverage.with_columns(
            pl.col("fill_rate")
            .map_elements(_format_fill, return_dtype=pl.Utf8)
            .alias("fill_rate")
        )
        print(f"Coverage (juengster Stand je Quelle/Liga/Saison/Reader/Feld, {coverage.height} Zeilen):\n")
        _print_frame(
            coverage,
            [
                ("source", "Quelle"),
                ("league", "Liga"),
                ("season", "Saison"),
                ("reader", "Reader"),
                ("field", "Feld"),
                ("row_count", "Zeilen"),
                ("non_null_count", "Non-NULL"),
                ("fill_rate", "Fuellgrad"),
                ("status", "Status"),
            ],
        )

    findings = store.latest_findings()
    if findings.height > 0:
        print(f"\nBefunde (juengster je Quelle/Verprobung, {findings.height}):")
        for row in findings.iter_rows(named=True):
            print(f"- [{row['created_at']}] {row['source']}/{row['probe']}: {row['befund']}")
        older = store.findings().height - findings.height
        if older > 0:
            print(f"  Hinweis: {older} aeltere(r) Befund(e) in der DB ({store.db_path}).")

    runs = store.runs()
    if runs.height > 0:
        runs = runs.with_columns(pl.col("duration_s").round(1))
        print(f"\nLauf-Protokoll ({runs.height} Laeufe):\n")
        _print_frame(
            runs,
            [
                ("started_at", "Start"),
                ("source", "Quelle"),
                ("status", "Status"),
                ("requests", "Requests"),
                ("new_cache_files", "Neue Cache-Dateien"),
                ("overwritten_cache_files", "Ueberschrieben"),
                ("duration_s", "Dauer (s)"),
                ("message", "Meldung"),
            ],
        )
    return 0


def _resolve_data_dir() -> "Path | None":
    from squadvector_core.config import get_data_dir

    try:
        return get_data_dir()
    except (ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return None


def _cmd_build(args: argparse.Namespace) -> int:
    import duckdb

    from squadvector_core.schema import ManifestError

    from .jobs import PipelineLockError
    from .snapshot import SnapshotError
    from .snapshot.build import build_snapshot

    data_dir = _resolve_data_dir()
    if data_dir is None:
        return 2
    try:
        result = build_snapshot(data_dir, beispiel=args.beispiel)
    except (PipelineLockError, SnapshotError, ManifestError, OSError, duckdb.Error) as exc:
        print(f"Snapshot-Build fehlgeschlagen: {exc}", file=sys.stderr)
        return 1
    manifest = result.manifest
    dq = manifest.dq or {}
    dq_findings = dq.get("findings", {})
    dq_scope = dq.get("scope", [])
    geprueft = sum(1 for s in dq_scope if s.get("status") == "geprueft")
    nicht_anwendbar = sum(1 for s in dq_scope if s.get("status") == "nicht_anwendbar")
    fehlgeschlagen = sum(1 for s in dq_scope if s.get("status") == "fehlgeschlagen")
    scope_text = f"{geprueft} geprueft, {nicht_anwendbar} nicht anwendbar"
    if fehlgeschlagen:
        scope_text += f", {fehlgeschlagen} fehlgeschlagen"
    mapping = manifest.mapping or {}
    register = mapping.get("register", {})
    queue = mapping.get("queue", {})
    print(
        f"Snapshot {result.snapshot_id} gebaut und aktiviert.\n"
        f"Globaler Stichtag (UTC): {manifest.cutoff_utc}\n"
        f"Quellen: {len(manifest.sources)}, Coverage-Zeilen: {manifest.coverage.get('rows', 0)}, "
        f"Kombinationen: {manifest.coverage.get('combinations', 0)} "
        f"(voll {manifest.coverage.get('voll', 0)}, teilweise {manifest.coverage.get('teilweise', 0)}, "
        f"fehlt {manifest.coverage.get('fehlt', 0)})\n"
        f"Mapping: Register {register.get('player', 0)} Spieler, "
        f"{register.get('club', 0)} Vereine, {register.get('game', 0)} Spiele; "
        f"Queue {queue.get('review', 0)} Prueffaelle, "
        f"{queue.get('audit_sample', 0)} Stichproben-Faelle\n"
        f"DQ-Gate: {dq.get('gate', 'unbekannt')} "
        f"(kritisch {dq_findings.get('kritisch', 0)}, unkritisch {dq_findings.get('unkritisch', 0)}; "
        f"Pruefumfang: {scope_text})\n"
        f"Pfad: {result.path}"
    )
    return 0


def _cmd_backfill(args: argparse.Namespace) -> int:
    from squadvector_core.jobs import JobStatusError, load_jobs_config

    from .snapshot.backfill import run_backfill

    data_dir = _resolve_data_dir()
    if data_dir is None:
        return 2
    try:
        jobs_config = load_jobs_config()
    except JobStatusError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return run_backfill(data_dir, jobs_config, job_id=args.job_id)


def _cmd_cache_sweep() -> int:
    from .jobs import PipelineLockError, pipeline_lock
    from .snapshot import SnapshotError
    from .snapshot.build import load_domain_config
    from .snapshot.cache_sweep import sweep_cache

    data_dir = _resolve_data_dir()
    if data_dir is None:
        return 2
    try:
        domain = load_domain_config()
    except SnapshotError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    # Read-Modify-Write auf Cache-Dateien: das Pipeline-Lock verhindert, dass
    # ein gleichzeitiger Build ins selbe Verzeichnis schreibt (der Backfill
    # nimmt das Lock ebenfalls).
    try:
        with pipeline_lock(data_dir, owner="cache-sweep"):
            bilanz = sweep_cache(
                data_dir,
                {
                    str(k): [str(f) for f in v]
                    for k, v in domain["cache"]["strip_fields"].items()
                },
            )
    except PipelineLockError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(
        f"Cache-Sweep: {bilanz['geprueft']} Datei(en) geprueft, "
        f"{bilanz['bereinigt']} bereinigt ({bilanz['felder']} Feld(er) entfernt), "
        f"{bilanz['unlesbar']} unlesbar."
    )
    return 0


def _cmd_zuordnung_invalidieren(args: argparse.Namespace) -> int:
    import duckdb

    from squadvector_core.schema import (
        ACTIVE_POINTER_FILENAME,
        SNAPSHOT_DB_FILENAME,
        read_pointer,
    )

    from .snapshot.activate import snapshots_dir
    from .snapshot.zuordnung import EventResolver

    data_dir = _resolve_data_dir()
    if data_dir is None:
        return 2
    resolver = EventResolver(data_dir)
    ligen = args.liga
    saison = args.saison
    if not ligen and saison is None:
        verworfen = resolver.invalidiere(None)
        resolver.save()
        print(
            f"Zuordnung ganz verworfen ({verworfen} Zuordnung(en), "
            "Kollisionen zurueckgesetzt). Der naechste Build fuzzt neu."
        )
        return 0
    # Teil-Invalidierung: die Zielspiele kommen aus core.game des aktiven
    # Snapshots (die Zuordnung selbst kennt nur game_ids, keine Liga/Saison).
    root = snapshots_dir(data_dir)
    version = read_pointer(root / ACTIVE_POINTER_FILENAME)
    if not version:
        print(
            "Kein aktiver Snapshot: --liga/--saison brauchen core.game, um die "
            "betroffenen Spiele aufzuloesen. Erst einen Snapshot bauen oder ohne "
            "Filter ganz invalidieren.",
            file=sys.stderr,
        )
        return 1
    db_path = root / version / SNAPSHOT_DB_FILENAME
    bedingungen = []
    params: list[object] = []
    if ligen:
        bedingungen.append("competition_id = ?")
        params.append(ligen)
    if saison is not None:
        bedingungen.append("season = ?")
        params.append(saison)
    try:
        con = duckdb.connect(str(db_path), read_only=True)
        try:
            game_ids = {
                int(row[0])
                for row in con.execute(
                    "SELECT game_id FROM core.game WHERE "
                    + " AND ".join(bedingungen),
                    params,
                ).fetchall()
            }
        finally:
            con.close()
    except duckdb.Error as exc:
        print(f"Snapshot-DB nicht lesbar: {exc}", file=sys.stderr)
        return 1
    verworfen = resolver.invalidiere(game_ids)
    resolver.save()
    filter_text = ", ".join(
        t for t in (f"Liga {ligen}" if ligen else "", f"Saison {saison}" if saison is not None else "") if t
    )
    print(
        f"Zuordnung fuer {filter_text} verworfen ({verworfen} Zuordnung(en) aus "
        f"{len(game_ids)} Spiel(en) im Scope). Der naechste Build fuzzt sie neu."
    )
    return 0


def _cmd_mark_example(args: argparse.Namespace) -> int:
    import os

    import duckdb

    from squadvector_core.schema import ManifestError

    from .jobs import PipelineLockError, pipeline_lock
    from .snapshot import SnapshotError
    from .snapshot.activate import mark_example

    data_dir = _resolve_data_dir()
    if data_dir is None:
        return 2
    try:
        with pipeline_lock(data_dir, owner=f"cli:mark-example:{os.getpid()}"):
            mark_example(data_dir, args.version)
    except (PipelineLockError, SnapshotError, ManifestError, OSError, duckdb.Error) as exc:
        print(f"Beispiel-Markierung fehlgeschlagen: {exc}", file=sys.stderr)
        return 1
    print(f"example.json zeigt jetzt auf {args.version}.")
    return 0


def _cmd_seed_import(args: argparse.Namespace) -> int:
    from pathlib import Path

    import duckdb

    from squadvector_core.schema import ManifestError

    from .jobs import PipelineLockError
    from .snapshot import SnapshotError
    from .snapshot.seed import default_seed_dir, seed_import

    data_dir = _resolve_data_dir()
    if data_dir is None:
        return 2
    seed_dir = Path(args.seed_dir).expanduser().resolve() if args.seed_dir else default_seed_dir()
    try:
        version = seed_import(data_dir, seed_dir)
    except (PipelineLockError, SnapshotError, ManifestError, OSError, duckdb.Error) as exc:
        print(f"Seed-Import fehlgeschlagen: {exc}", file=sys.stderr)
        return 1
    print(f"Beispiel-Snapshot {version} importiert und aktiviert (aus {seed_dir}).")
    return 0


def _cmd_refresh(args: argparse.Namespace) -> int:
    from squadvector_core.jobs import JobStatusError, load_jobs_config

    from .refresh import run_refresh

    data_dir = _resolve_data_dir()
    if data_dir is None:
        return 2
    try:
        jobs_config = load_jobs_config()
    except JobStatusError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return run_refresh(
        data_dir,
        jobs_config,
        job_id=args.job_id,
        source_filter=args.source,
    )


def _cmd_cv_preflight(args: argparse.Namespace) -> int:
    from squadvector_core.jobs import JobStatusError, load_jobs_config
    from squadvector_core.vision import VisionConfigError, load_vision_config

    from .vision.preflight import run_preflight

    data_dir = _resolve_data_dir()
    if data_dir is None:
        return 2
    try:
        jobs_config = load_jobs_config()
        vision_config = load_vision_config()
    except (JobStatusError, VisionConfigError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return run_preflight(
        data_dir,
        jobs_config,
        vision_config,
        job_id=args.job_id,
        analyse_id=args.analyse_id,
    )


def _cmd_cv_tracking(args: argparse.Namespace) -> int:
    from squadvector_core.jobs import JobStatusError, load_jobs_config
    from squadvector_core.vision import VisionConfigError, load_vision_config

    from .vision.tracking import run_tracking

    data_dir = _resolve_data_dir()
    if data_dir is None:
        return 2
    try:
        jobs_config = load_jobs_config()
        vision_config = load_vision_config()
    except (JobStatusError, VisionConfigError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return run_tracking(
        data_dir,
        jobs_config,
        vision_config,
        job_id=args.job_id,
        analyse_id=args.analyse_id,
        kandidat=args.kandidat,
    )


def _cmd_cv_auswahl_gate(args: argparse.Namespace) -> int:
    # Schwere Importe strikt lokal (Muster _cmd_cv_preflight): das Gate zieht
    # torch, transformers und trackers, das darf kein anderer CLI-Aufruf zahlen.
    from pathlib import Path

    from squadvector_core.vision import VisionConfigError, load_vision_config

    from .vision.auswahl_gate import run_auswahl_gate

    data_dir = _resolve_data_dir()
    if data_dir is None:
        return 2
    try:
        vision_config = load_vision_config()
    except VisionConfigError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return run_auswahl_gate(
        data_dir,
        vision_config,
        video=Path(args.video),
        gsr=Path(args.gsr),
        minuten=args.minuten,
        ausgabe=Path(args.ausgabe),
    )


def _cmd_cv_heuristik_gate(args: argparse.Namespace) -> int:
    # Schwere Importe strikt lokal (Muster _cmd_cv_auswahl_gate): das Gate
    # zieht torch, transformers und trackers.
    from pathlib import Path

    from squadvector_core.vision import VisionConfigError, load_vision_config

    from .vision.heuristik_gate import run_heuristik_gate

    data_dir = _resolve_data_dir()
    if data_dir is None:
        return 2
    try:
        vision_config = load_vision_config()
    except VisionConfigError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return run_heuristik_gate(
        data_dir,
        Path(args.video),
        Path(args.bas),
        Path(args.ausgabe),
        args.minuten,
        vision_config,
    )


def _cmd_cv_messbasis(args: argparse.Namespace) -> int:
    # Schwere Importe strikt lokal (Muster _cmd_cv_auswahl_gate): die
    # Messbasis zieht torch, transformers und trackers.
    import math
    from pathlib import Path

    from squadvector_core.vision import VisionConfigError, load_vision_config

    from .vision.messbasis import run_messbasis

    # isfinite mitgeprueft: nan und inf passieren jeden Groessenvergleich und
    # brechen erst spaeter in der Frame-Rechnung mit ValueError bzw.
    # OverflowError, also mit Traceback statt mit deutschem Grund.
    if not math.isfinite(args.minuten) or args.minuten <= 0:
        print(
            f"--minuten muss eine endliche Zahl groesser 0 sein, angegeben war "
            f"{args.minuten:g}. Ein Segment ohne Dauer misst einen Frame und "
            "der Bericht waere wertlos.",
            file=sys.stderr,
        )
        return 2
    data_dir = _resolve_data_dir()
    if data_dir is None:
        return 2
    try:
        vision_config = load_vision_config()
    except VisionConfigError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return run_messbasis(
        data_dir,
        vision_config,
        video=Path(args.video),
        gsr=Path(args.gsr),
        minuten=args.minuten,
        ausgabe=Path(args.ausgabe),
    )


def _cmd_cv_nachtraining(args: argparse.Namespace) -> int:
    # Schwere Importe strikt lokal (Muster _cmd_cv_messbasis): das Nachtraining
    # zieht torch, transformers und cv2. Der Seed-Block gehoert NICHT hierhin,
    # sondern in run_nachtraining: hier stuende er neben statt vor dem
    # torch-Import.
    from pathlib import Path

    from squadvector_core.vision import VisionConfigError, load_vision_config

    from .vision.nachtraining import run_nachtraining

    data_dir = _resolve_data_dir()
    if data_dir is None:
        return 2
    if args.max_frames_je_video is not None and args.max_frames_je_video < 1:
        # Sonst laeuft der Lauf bis zur leeren Labelmenge und nennt als Grund
        # den Filter statt das Argument, das ihn leer gemacht hat.
        print(
            "--max-frames-je-video muss mindestens 1 sein, angegeben war "
            f"{args.max_frames_je_video}.",
            file=sys.stderr,
        )
        return 2
    try:
        vision_config = load_vision_config()
    except VisionConfigError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return run_nachtraining(
        data_dir,
        vision_config,
        # Reihenfolge-treu entdoppelt, und zwar aufgeloest: dasselbe Video
        # zweimal (auch einmal relativ, einmal absolut) ergaebe doppelte
        # Label-Zeilen, doppeltes Gewicht im Training und einen Herkunfts-
        # Eintrag, der die Datei zweimal fuehrt.
        videos=list(dict.fromkeys(Path(v).resolve() for v in args.video)),
        max_frames_je_video=args.max_frames_je_video,
        arbeitsverzeichnis=Path(args.arbeitsverzeichnis),
        slug=args.ausgabe,
    )


def _cmd_cv_nachtraining_gate(args: argparse.Namespace) -> int:
    # Schwere Importe strikt lokal (Muster _cmd_cv_messbasis).
    import math
    from pathlib import Path

    from squadvector_core.vision import VisionConfigError, load_vision_config

    from .vision.nachtraining import run_nachtraining_gate

    # isfinite mitgeprueft: nan und inf passieren jeden Groessenvergleich und
    # brechen erst in der Frame-Rechnung mit Traceback statt mit Grund.
    if not math.isfinite(args.minuten) or args.minuten <= 0:
        print(
            f"--minuten muss eine endliche Zahl groesser 0 sein, angegeben war "
            f"{args.minuten:g}. Ein Segment ohne Dauer misst einen Frame und "
            "der Entscheid waere wertlos.",
            file=sys.stderr,
        )
        return 2
    data_dir = _resolve_data_dir()
    if data_dir is None:
        return 2
    try:
        vision_config = load_vision_config()
    except VisionConfigError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return run_nachtraining_gate(
        data_dir,
        vision_config,
        video=Path(args.video),
        gsr=Path(args.gsr),
        minuten=args.minuten,
        gewichte=args.gewichte,
        ausgabe=Path(args.ausgabe),
    )


def _cmd_cv_ball_sonde(args: argparse.Namespace) -> int:
    # Schwere Importe strikt lokal (Muster _cmd_cv_messbasis): die Sonde zieht
    # cv2, numpy und ijson. Kein _resolve_data_dir: sie liest keine Gewichte
    # und schreibt nie unter data/, ein data_dir waere ein ungenutzter
    # Parameter, der genau dazu einlaedt.
    import math
    from pathlib import Path

    from squadvector_core.vision import VisionConfigError, load_vision_config

    from .vision.ball_sonde import run_ball_sonde

    # isfinite mitgeprueft: nan und inf passieren jeden Groessenvergleich und
    # brechen erst spaeter in der Frame-Rechnung mit ValueError bzw.
    # OverflowError, also mit Traceback statt mit deutschem Grund.
    if not math.isfinite(args.minuten) or args.minuten <= 0:
        print(
            f"--minuten muss eine endliche Zahl groesser 0 sein, angegeben war "
            f"{args.minuten:g}. Ein Segment ohne Dauer misst einen Frame und "
            "der Befund waere wertlos.",
            file=sys.stderr,
        )
        return 2
    try:
        vision_config = load_vision_config()
    except VisionConfigError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return run_ball_sonde(
        vision_config,
        video=Path(args.video),
        gsr=Path(args.gsr),
        minuten=args.minuten,
        ausgabe=Path(args.ausgabe),
    )


def _cmd_cv_formatspanne(args: argparse.Namespace) -> int:
    # Schwere Importe strikt lokal (Muster _cmd_cv_ball_sonde): die Sonde zieht
    # cv2, torch, numpy, polars und supervision. Anders als die Ball-Sonde
    # braucht sie ein data_dir: sie laedt die Gewichte des gewaehlten
    # Kandidaten, sie schreibt aber nichts unter data/.
    import math
    from pathlib import Path

    from squadvector_core.vision import VisionConfigError, load_vision_config

    from .vision.formatspanne import run_formatspanne

    # isfinite mitgeprueft: nan und inf passieren jeden Groessenvergleich und
    # brechen erst spaeter in der Frame-Rechnung mit ValueError bzw.
    # OverflowError, also mit Traceback statt mit deutschem Grund.
    if args.klipp_s is not None and (
        not math.isfinite(args.klipp_s) or args.klipp_s <= 0
    ):
        print(
            f"--klipp-s muss eine endliche Zahl groesser 0 sein, angegeben war "
            f"{args.klipp_s:g}. Ein Klipp ohne Dauer liest keinen Frame und der "
            "Befund waere wertlos.",
            file=sys.stderr,
        )
        return 2
    data_dir = _resolve_data_dir()
    if data_dir is None:
        return 2
    try:
        vision_config = load_vision_config()
    except VisionConfigError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return run_formatspanne(
        vision_config,
        verzeichnis=Path(args.verzeichnis),
        ausgabe=Path(args.ausgabe),
        data_dir=data_dir,
        klipp_s=args.klipp_s,
    )


def _cmd_cv_modelle_holen(args: argparse.Namespace) -> int:
    # Schwere Importe strikt lokal: huggingface_hub zieht requests und
    # transformers-Nachbarn, das kostet jeden anderen CLI-Aufruf Zeit.
    import os

    from squadvector_core.vision import (
        VisionConfigError,
        load_vision_config,
        modell_pfad,
        models_dir,
    )

    data_dir = _resolve_data_dir()
    if data_dir is None:
        return 2
    try:
        vision_config = load_vision_config()
    except VisionConfigError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    kandidaten = vision_config.auswahl_gate.kandidaten
    if args.kandidat != "alle":
        try:
            kandidaten = (vision_config.auswahl_gate.kandidat(args.kandidat),)
        except VisionConfigError as exc:
            print(str(exc), file=sys.stderr)
            return 2

    wurzel = models_dir(data_dir)
    wurzel.mkdir(parents=True, exist_ok=True)
    # HF_HOME auf data/models: der Zwischen-Cache landet neben den Gewichten
    # und nicht im Home-Verzeichnis (NFR-1, lokal-first).
    os.environ["HF_HOME"] = str(wurzel)

    from huggingface_hub import snapshot_download
    from huggingface_hub.errors import HfHubHTTPError

    for kandidat in kandidaten:
        ziel = modell_pfad(data_dir, kandidat.detector)
        print(f"Kandidat {kandidat.name}: lade {kandidat.detector} ...")
        try:
            snapshot_download(kandidat.detector, local_dir=ziel)
        except (HfHubHTTPError, OSError) as exc:
            print(
                f"Download von {kandidat.detector} fehlgeschlagen: {exc}",
                file=sys.stderr,
            )
            return 1
        groesse = sum(f.stat().st_size for f in ziel.rglob("*") if f.is_file())
        print(f"  {ziel}  ({groesse / 1_048_576:.1f} MiB)")

    print(
        "Fertig. Der Tracking-Job liest ausschliesslich lokal "
        "(local_files_only=True)."
    )
    return 0


def _cmd_jobs_cleanup(args: argparse.Namespace) -> int:
    from squadvector_core.jobs import JobStatusError, load_jobs_config

    from .refresh import cleanup_jobs

    data_dir = _resolve_data_dir()
    if data_dir is None:
        return 2
    try:
        jobs_config = load_jobs_config()
    except JobStatusError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    keep = args.keep if args.keep is not None else jobs_config.keep_last
    if keep < 0:
        print("--keep darf nicht negativ sein.", file=sys.stderr)
        return 2
    try:
        removed, kept = cleanup_jobs(
            data_dir,
            keep_last=keep,
            orphan_after_seconds=jobs_config.orphan_after_seconds,
        )
    except JobStatusError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if removed:
        print(f"{len(removed)} Job-Verzeichnis(se) geraeumt: {', '.join(removed)}")
    else:
        print("Nichts zu raeumen.")
    print(f"{kept} Job-Verzeichnis(se) bleiben (keep = {keep}).")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    _configure_logging()
    if args.command == "inventory":
        return _cmd_inventory(args)
    if args.command == "inventory-report":
        return _cmd_inventory_report()
    if args.command == "build":
        return _cmd_build(args)
    if args.command == "backfill":
        return _cmd_backfill(args)
    if args.command == "cache-sweep":
        return _cmd_cache_sweep()
    if args.command == "zuordnung-invalidieren":
        return _cmd_zuordnung_invalidieren(args)
    if args.command == "mark-example":
        return _cmd_mark_example(args)
    if args.command == "seed-import":
        return _cmd_seed_import(args)
    if args.command == "refresh":
        return _cmd_refresh(args)
    if args.command == "cv-preflight":
        return _cmd_cv_preflight(args)
    if args.command == "cv-modelle-holen":
        return _cmd_cv_modelle_holen(args)
    if args.command == "cv-tracking":
        return _cmd_cv_tracking(args)
    if args.command == "cv-auswahl-gate":
        return _cmd_cv_auswahl_gate(args)
    if args.command == "cv-heuristik-gate":
        return _cmd_cv_heuristik_gate(args)
    if args.command == "cv-messbasis":
        return _cmd_cv_messbasis(args)
    if args.command == "cv-nachtraining":
        return _cmd_cv_nachtraining(args)
    if args.command == "cv-nachtraining-gate":
        return _cmd_cv_nachtraining_gate(args)
    if args.command == "cv-ball-sonde":
        return _cmd_cv_ball_sonde(args)
    if args.command == "cv-formatspanne":
        return _cmd_cv_formatspanne(args)
    if args.command == "jobs-cleanup":
        return _cmd_jobs_cleanup(args)
    return 0


if __name__ == "__main__":  # pragma: no cover — detachter Start via python -m
    sys.exit(main())
