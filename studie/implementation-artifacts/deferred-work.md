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
