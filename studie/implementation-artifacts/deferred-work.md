# Deferred Work

- source_spec: `{project-root}/studie/implementation-artifacts/spec-1-1-projekt-fundament.md`
  summary: Das Projekt-Fundament hat außer Drift-Check und pytest kein Qualitäts-Gate — kein Lint (ruff/ESLint), kein Typecheck-Script (mypy/tsc standalone) auf beiden Sprachseiten.
  evidence: create-next-app-Scaffold ohne ESLint übernommen, web/package.json hat weder lint- noch typecheck-Script, kein ruff/mypy in den pyproject.toml — jede Folge-Story baut ungeprüft darauf auf.

- source_spec: `{project-root}/studie/implementation-artifacts/spec-1-1-projekt-fundament.md`
  summary: Die komplette Typografie-Rampe ist in px definiert und ignoriert damit die Browser-Schriftgrößen-Präferenz (rem-Skalierung), was als Token-Fundament einzementiert wird.
  evidence: web/src/app/globals.css Typo-Rollen in px, 1:1 aus DESIGN.md übernommen — Entscheidung liegt in DESIGN.md (UX-Artefakt), nicht in dieser Story, gehört aber vor Story 1.2 (Accessibility-Floor) geprüft.

- source_spec: `{project-root}/studie/implementation-artifacts/spec-1-2-app-shell.md`
  summary: Die Shell-Logik (Strg-K-Toggle, Chip-Zustände, Theme-Toggle) ist trivial testbar, aber es existiert keine Web-Test-Infrastruktur, sämtliche A11y- und Responsive-ACs sind nur manuell verifizierbar.
  evidence: web/package.json hat kein test-Script, kein Test-Runner installiert, Web-E2E-Ansatz laut Architecture Spine deferred ("Wiedervorlage: Baustufe 1" ist jetzt), nichts bricht wenn jemand Fokus-Ring oder Skip-Link entfernt.

- source_spec: `{project-root}/studie/implementation-artifacts/spec-1-3-daten-inventur.md`
  summary: Der Transfermarkt-Adapter scannt die spielbezogenen Millionen-Zeilen-CSVs (appearances, game_lineups, game_events) je Liga×Saison komplett neu, beim späteren Volllauf sind das 75 Voll-Scans statt einem Join-Durchgang.
  evidence: pipeline/src/squadvector_pipeline/inventory/adapters/transfermarkt.py filtert je Unit über den vollen Frame; in dieser Iteration ohne Wirkung (kein Volllauf), vor dem ersten Transfermarkt-Gesamtlauf optimieren.

- source_spec: `{project-root}/studie/implementation-artifacts/spec-8-1-video-upload-preflight.md`
  summary: Der Größen-Cap des Video-Uploads hat keinen echten Früh-Abbruch (E-4). Ein Client ohne oder mit gelogenem Content-Length spoolt die Datei weiterhin vollständig ins OS-Temp-Verzeichnis, bevor der Handler überhaupt läuft.
  evidence: Starlette parst das Multipart komplett in eine SpooledTemporaryFile, bevor FastAPI post_vision_analyse aufruft (starlette/formparsers.py, spool_max_size 1 MiB, danach auf Platte). Die Content-Length-Vorprüfung in api/src/squadvector_api/main.py fängt nur ehrliche Clients, der Byte-Zähler verhindert nur das zweite Schreiben ins Analyse-Verzeichnis. Der Code-Kommentar an der Stelle benennt die Grenze. Echter Fix ist ein eigener Multipart-Parser auf request.stream(), fällig sobald der Upload aus einem nicht vertrauenswürdigen Netz erreichbar ist.

- source_spec: `{project-root}/studie/implementation-artifacts/spec-8-1-video-upload-preflight.md`
  summary: R-4 aus dem AC-Audit bleibt offen: beim Kriterium homographie entscheiden gemessen und schwelle nicht über erfuellt, das Paar ist für die App also nicht selbsterklärend (T-4.5 verlangt genau das für AC-4).
  evidence: pipeline/src/squadvector_pipeline/vision/preflight.py meldet im fitbaren Pfad den Reprojektionsfehler gegen die Fehler-Toleranz, entschieden wird aber über die Trefferzahl. Da nur Punkte innerhalb der Toleranz als Treffer zählen, liegt gemessen per Konstruktion immer unter schwelle, auch wenn das Kriterium reißt. Hängt an O-4 (Trennschärfe des Kriteriums, offen seit der Referenzvideo-Messung) und sollte mit ihm zusammen entschieden werden, bevor Story 8.4 auf dem Befund-Schema aufbaut.

- source_spec: `{project-root}/studie/implementation-artifacts/spec-8-2-modellwahl-tracking-lauf.md`
  summary: Die Detektor-`version` im Manifest wird aus dem HF-Cache-Layout `.cache/huggingface/trees/*.json` gelesen und fällt still auf `null`, wenn dort nicht genau eine Datei liegt. Das Layout belegt nur die Test-Fixture, `snapshot_download(local_dir=...)` schreibt seine Metadaten real unter `.cache/huggingface/download/`.
  evidence: pipeline/src/squadvector_pipeline/vision/tracking.py:553-559 (Code-Review 2026-07-21). AC-1 verlangt Modell-Versionen im Manifest, ohne echten Snapshot ist nicht belegbar, dass das Feld je gefüllt wird. Am echten Material (T-10.1 bzw. T-9-Wiederaufnahme) gegen den tatsächlichen Cache prüfen, sonst trägt jedes echte Manifest `version: null`.

- source_spec: `{project-root}/studie/implementation-artifacts/spec-8-2-modellwahl-tracking-lauf.md`
  summary: Konkurrierende Reconciliation desselben terminalen Vision-Jobs (zwei parallele GETs im Threadpool) versucht den Übergang zweimal, der zweite wirft `UserStoreError` und ein reiner Lese-Request antwortet 409 statt 200.
  evidence: api/src/squadvector_api/main.py:3719 (Tracking-Zweig, Code-Review 2026-07-21). Dasselbe Muster besteht seit Story 8.1 beim Preflight-Nachzug, es ist selbstheilend beim nächsten Poll. Gehört als Ganzes gelöst (idempotenter Nachzug oder Fang des Übergangsfehlers auf Lese-Pfaden), nicht nur für den Tracking-Zweig.

- source_spec: `{project-root}/studie/implementation-artifacts/spec-8-2-modellwahl-tracking-lauf.md`
  summary: Der Allowlist-Hinweis "CC-BY-4.0 nur für Trainingsdaten-Herkunft, nicht für Code" wird nirgends durchgesetzt, `LizenzAllowlist.pruefe` kennt keinen Verwendungszweck, ein CC-BY-4.0-lizenziertes Code- oder Gewichts-Artefakt passiert die Prüfung für jeden Zweck.
  evidence: core/src/squadvector_core/lizenzen.py:33-53 und configs/modell-lizenzen.yaml:9 (Code-Review 2026-07-21). Ein Zweck-Parameter an `pruefe` wird erst nötig, wenn ein CC-BY-4.0-Artefakt außerhalb der Trainingsdaten-Herkunft real auftaucht, beide aktuellen Kandidaten sind Apache-2.0.
