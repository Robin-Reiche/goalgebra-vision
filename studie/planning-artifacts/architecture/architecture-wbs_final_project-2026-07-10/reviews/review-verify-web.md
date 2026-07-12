# Review: Verifikations-Prüfung (Web-Stand 2026-07-10)

Geprüftes Artefakt: `ARCHITECTURE-SPINE.md` (Abschnitt Stack plus versionsnahe Aussagen in Structural Seed und Deferred).
Linse: Ist jede committete Technologie-Entscheidung web-recherchiert oder realitäts-geprüft statt aus Trainingsdaten behauptet? Der Spine behauptet "Web-verifiziert am 2026-07-10". Diese Behauptung wurde Zeile für Zeile gegen PyPI, npm-Registry, sqlite.org, duckdb.org, GitHub und das lokale Projekt-venv nachgeprüft.

Verdict: **pass_mit_fixes**. 15 von 17 Stack-Zeilen sind korrekt und aktuell, zwei Zellen halten der Verifikation nicht stand (SQLite, PyTorch). Kein Finding stellt eine Architektur-Entscheidung in Frage.

---

## Verifikationstabelle

| Zeile im Spine | Behauptet | Verifiziert (2026-07-10) | Ergebnis |
| --- | --- | --- | --- |
| Python | 3.11 [ADOPTED] | venv existiert, Python 3.11.15. pandas 3.0 und scikit-learn 1.9 verlangen >= 3.11, kompatibel | bestätigt |
| uv | 0.11.x | 0.11.28 (PyPI, 2026-07-07) | bestätigt |
| FastAPI | 0.139.x | 0.139.0 (PyPI, 2026-07-01) | bestätigt |
| Pydantic | 2.13.x | 2.13.4 (PyPI, 2026-05-06) | bestätigt |
| Polars | 1.42.x | 1.42.1 (PyPI, 2026-06-30) | bestätigt |
| pandas | 3.0.x | 3.0.3 (PyPI, 2026-05-11) | bestätigt |
| DuckDB | 1.5.4, "2.0 erscheint Sept 2026" | 1.5.4 aktuell (2026-06-17). Aber: 1.5.5 geplant für 2026-07-20, 2.0.0 offiziell "Fall 2026" tentativ, kein September-Datum | teilweise, siehe F-3 |
| SQLite (via stdlib) | 3.51.x | Upstream aktuell 3.53.3 (2026-06-26). Projekt-venv linkt real 3.50.4. 3.51.x ist weder das eine noch das andere | falsch, siehe F-1 |
| scikit-learn | 1.9.x | 1.9.0 (PyPI, 2026-06-02) | bestätigt |
| PyTorch | 2.12.x | 2.13.0 (PyPI, 2026-07-08), zwei Tage vor dem behaupteten Verifikationsdatum | veraltet, siehe F-2 |
| soccerdata | 1.9.0 git, Commit b9143f3 (Fix #944) | 1.9.0 ist PyPI-Latest (2026-04-12). b9143f3 ist der Merge-Commit von PR #944 (2026-06-12), fixt Issue #940 (WhoScored JSONDecodeError) | bestätigt, Nuance siehe F-5 |
| Next.js | 16.2.x (Turbopack, App Router) | 16.2.10 (npm latest) | bestätigt |
| React | 19.2.x | 19.2.7 (npm latest) | bestätigt |
| TypeScript | 5.x, Next-16-Minimum 5.1 | Next.js 16 Upgrade-Guide bestätigt TypeScript >= 5.1.0 | bestätigt |
| Tailwind CSS | 4.3.x | 4.3.2 (npm latest) | bestätigt |
| shadcn/ui | CLI v4 | shadcn 4.13.0 (npm latest) | bestätigt |
| TanStack Query | 5.101.x | 5.101.2 (npm latest) | bestätigt |
| TanStack Table | 8.x | 8.21.3 (npm latest). v9 existiert nur als Beta (9.0.0-beta.31, 2026-07-03), kein stabileres Major | bestätigt, siehe F-4 |
| Recharts | 3.9.x | 3.9.2 (npm latest) | bestätigt |
| D3 | 7.9.0 | 7.9.0 (npm latest) | bestätigt |

---

## Findings

### F-1 [medium] SQLite 3.51.x ist doppelt falsch und als Pin gar nicht steuerbar

Zeile: Stack-Tabelle, "SQLite (Nutzer-Store via stdlib) 3.51.x".

Begründung: Upstream ist 3.53.3 (sqlite.org, 2026-06-26), das reale Projekt-venv (Python 3.11.15 auf WSL2) linkt 3.50.4. Die Zahl 3.51.x entspricht also weder dem Web-Stand noch der Realität der Maschine, sie riecht nach Trainingsdaten. Schwerer wiegt: via stdlib ist die SQLite-Version kein uv-verwaltbares Pin, sie hängt am Python-Build. Eine Versionsangabe in der Stack-Tabelle suggeriert eine Steuerbarkeit, die nicht existiert, und genau solche Scheingenauigkeit untergräbt den Satz "Web-verifiziert am 2026-07-10".

Fix: Zelle ersetzen durch "stdlib des venv (aktuell 3.50.4), nicht separat versionierbar". Falls Features mit Mindestversion geplant sind (STRICT-Tabellen ab 3.37, JSON-Funktionen ab 3.38), diese Mindestanforderung statt einer Zielversion notieren. 3.50.4 deckt beides ab.

### F-2 [medium] PyTorch 2.12.x ist am behaupteten Verifikationsdatum bereits veraltet

Zeile: Stack-Tabelle, "PyTorch 2.12.x".

Begründung: PyTorch 2.13.0 ist am 2026-07-08 auf PyPI erschienen, zwei Tage vor dem im Spine behaupteten Verifikationsdatum 2026-07-10. Entweder hat die Verifikation das Release übersehen oder 2.12.x ist eine bewusste Wahl (frisches Major-Minor, CV-Stack-Kompatibilität), dann fehlt der Vermerk. Die DuckDB-Zeile zeigt, dass der Spine solche bewussten Nicht-Mitnahmen sonst explizit macht.

Fix: Entweder auf 2.13.x heben oder die Zelle um den Grund ergänzen, z. B. "2.12.x (2.13.0 vom 2026-07-08 nicht mitnehmen, zu frisch für CV-Baustufe)". Da CV eine eigene deferred Baustufe ist, reicht der Vermerk, ein sofortiges Upgrade ist nicht nötig.

### F-3 [low] DuckDB: 2.0-Datum unbelegt, exakter Pin 1.5.4 läuft im Projektfenster aus

Zeile: Stack-Tabelle, "DuckDB 1.5.4 (2.0 erscheint Sept 2026, nicht mitnehmen)".

Begründung: Der offizielle Release-Kalender nennt für 2.0.0 nur "Fall 2026", ausdrücklich tentativ. "Sept 2026" ist präziser als die Quelle hergibt. Die Entscheidung selbst (2.0 nicht mitnehmen) ist richtig und gut begründet. Zusätzlich: 1.5.5 ist für den 2026-07-20 angekündigt, also mitten im 4-Wochen-Bauzeitraum. Der exakte Pin 1.5.4 bricht das x-Muster aller anderen Zeilen ohne erkennbaren Grund.

Fix: "1.5.x (2.0 laut Release-Kalender Herbst 2026, nicht mitnehmen)". Falls der exakte Pin gewollt ist (Snapshot-Format-Stabilität), den Grund in die Zelle schreiben.

### F-4 [low] TanStack Table 8.x: Wahl korrekt, aber die nachträglich ergänzte Zeile trägt keinen Beleg gegen v9

Zeile: Stack-Tabelle, "TanStack Table 8.x".

Begründung: Verifiziert: 8.21.3 ist npm-latest, ein aktuelleres stabiles Major existiert nicht. v9 ist seit Juni 2026 in Beta (9.0.0-beta.31 vom 2026-07-03) mit größeren Architektur-Umbauten. Für ein 4-Wochen-Projekt ist 8.x die richtige Wahl. Da die Zeile nachträglich ergänzt wurde und als einzige Frontend-Zeile ohne konkrete Minor-Version dasteht, fehlt der Nachweis, dass die v9-Frage geprüft wurde, analog zur DuckDB-Notiz.

Fix: Zelle ergänzen zu "8.x (v9 nur Beta, Stand 07/2026, nicht mitnehmen)". Optional 8.21.x notieren, um das Versionsmuster der Tabelle zu halten.

### F-5 [low] soccerdata-Commit verifiziert, aber der WhoScored-Fix ist laut Folgereport unvollständig

Zeile: Stack-Tabelle, "soccerdata 1.9.0 als git-Install, Commit b9143f3 (Fix #944)".

Begründung: Der Commit existiert und ist der Merge von PR #944 (2026-06-12), der den WhoScored-JSONDecodeError aus Issue #940 behebt (HTML-Wrapper um rohe JSON-Antworten bei Selenium). Zwei Punkte: Erstens ist #944 die PR, das gefixte Issue ist #940, die Klammer sollte das Issue nennen. Zweitens meldet ein Nutzer im Thread, dass der Fix nicht alle Wrapper-Varianten abdeckt (`<html><head></head><body>{...}</body></html>`). WhoScored ist Graubereichs-Quelle mit Request-Budget (Konvention Quell-Zugriff), ein stiller Parser-Fehler kostet Budget ohne Ertrag.

Fix: Klammer auf "(Fix für #940 via PR #944)" korrigieren und im Memlog oder in der Ingest-Baustufe eine Notiz hinterlegen: WhoScored-Reader beim ersten Lauf gegen die eigene Umgebung testen, bevor Budget verbraucht wird.

---

## Positiv verifiziert (keine Findings)

- Die Kernbehauptung "Web-verifiziert am 2026-07-10" hält für 15 von 17 Zeilen, inklusive der schnelllebigen (FastAPI 0.139.0 war beim Schreiben 9 Tage alt, uv 0.11.28 drei Tage). Das ist erkennbar echte Recherche, keine Trainingsdaten-Prosa.
- Python 3.11 [ADOPTED] ist realitäts-geprüft: das venv existiert mit 3.11.15 und erfüllt die Mindestanforderungen von pandas 3.0 und scikit-learn 1.9 (beide >= 3.11).
- Das Next-16-TypeScript-Minimum 5.1 stimmt mit dem offiziellen Upgrade-Guide überein.
- Die Technologie-Wahl passt zum Zweck: Recharts 3.x und TanStack Query 5.x sind React-19-kompatibel, Tailwind 4.3 mit CSS-first `@theme` deckt AD-8 ab, shadcn CLI 4.x unterstützt Tailwind 4 und OKLCH wie in der Tabelle behauptet. Kein Kandidat in der Liste ist abgekündigt oder für den Zweck fehlbesetzt.

## Quellen

- PyPI: fastapi, pydantic, polars, pandas, duckdb, scikit-learn, torch, uv, soccerdata (jeweils Projektseite, abgerufen 2026-07-10)
- npm-Registry latest: next, react, tailwindcss, @tanstack/react-query, @tanstack/react-table, recharts, d3, shadcn
- sqlite.org/chronology.html (3.53.3, 2026-06-26)
- duckdb.org/release_calendar (1.5.5 am 2026-07-20, 2.0.0 "Fall 2026" tentativ)
- github.com/probberechts/soccerdata PR #944 / Issue #940
- tanstack.com/blog/tanstack-table-v9-taking-form und GitHub-Releases (9.0.0-beta.31, 2026-07-03)
- nextjs.org/docs/app/guides/upgrading/version-16 (TypeScript >= 5.1)
- Lokal: `.venv/bin/python` = 3.11.15, `sqlite3.sqlite_version` = 3.50.4
