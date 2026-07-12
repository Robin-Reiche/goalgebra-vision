# Review: Verify/Web-Linse — Update-Gate 2026-07-11

**Gegenstand:** ARCHITECTURE-SPINE.md, drei AD-5-Amendments vom 2026-07-11 (On-Demand-Ausnahme 1 mit FR-34, Prognose-Ledger-Namespace je Typ, Spielstatus-Ableitung als Pipeline-Precompute).
**Linse:** Web-Verifikation und Reality-Check. Sind die committeten Aussagen gegen reale Quellen geprüft statt aus Trainingsdaten behauptet, führen die Amendments versteckte neue technische Annahmen ein, kippt eine gepinnte Stack-Zeile seit dem 2026-07-10.
**Verdict: PASS** (zwei Low-Befunde, nicht blockierend).

## 1. Quell-Dokument-Abgleich der drei Amendments (Frage c)

### Amendment 1: FR-34 in On-Demand-Ausnahme 1

Verifiziert gegen alle drei Quellen, wortlautgetreu:

- Report Alignment-Warning 8 (implementation-readiness-report-2026-07-11.md, Zeile 293): "FR-34 ohne Serving-Ort ... Story 6.3 subsumiert sie still unter Ausnahme 1, der Spine-Wortlaut deckt das nicht." Das Amendment schließt exakt diese Lücke.
- epics.md AR-8 (Zeile 157): "(1) Fit-Score, Transfererfolgs-Prognose (FR-34) und Kandidaten-Ranking gegen Vereinsprofile (alles Rechnungen mit Nutzer-Profil-Input, Spine-Routing AD-5)". Der Spine-Wortlaut ist identisch. Kein freies Formulieren.
- PRD FR-34 (prd.md, Zeile 308): "Je Spieler-Vereins-Kombination eine Prognose des Transfererfolgs". Der Verein ist zur Serving-Zeit das Nutzer-Vereinsprofil (FR-32), die Einordnung als Nutzer-Profil-Input-Rechnung ist sachlich korrekt.
- Konsistenz mit unverändertem Spine-Rest: "Genau zwei On-Demand-Ausnahmen" bleibt wahr (FR-34 erweitert Ausnahme 1, zählt nicht als dritte). Capability-Map-Zeile "Transfer-Fit (FR-32 bis 35) | api On-Demand | AD-5 (Ausnahme 1)" passt. Der Satz "die API lädt ausschließlich serialisierte, im Manifest referenzierte Artefakte für die zwei Ausnahmen" deckt das Transfererfolgs-Modell mit ab, keine neue Lade-Mechanik nötig.

Befund: keiner.

### Amendment 2: Ledger-Namespace je Prognose-Typ

- Report Major 14 (Zeile ~334): Schlüsselkollision mehrerer Spieler je Spiel gegen den AR-9-Schlüssel, Fix "eigener Schlüssel/Namespace für Spieler-Forecasts". Getroffen.
- epics.md Story 7.2 (AC, Zeile ~1667): "Spieler-Namespace des Prognose-Ledgers (data/predictions/player/, Schlüssel game_id, player_id, model_version, snapshot_id) ... im Architecture Spine nachzuziehen". Pfad, Schlüssel-Tupel und Tupel-Reihenfolge im Spine exakt identisch.
- epics.md AR-9 (Zeile 158): Spiel-Schlüssel (game_id, model_version, snapshot_id) bleibt für Spiel-Prognosen unverändert, der Spine spiegelt das. Die Erweiterung der kanonischen Zeile auf "je Spiel bzw. je Spiel-Spieler-Paar" ist die konsistente Fortschreibung der AR-9-Semantik.
- PRD FR-36 (prd.md, Zeile 327): "Je Spieler mit anstehendem Spiel", also mehrere Zeilen je game_id, genau der Kollisionsfall, den der player_id-Schlüssel auflöst.

Befund LOW-1 (Wortlaut-Spannung im geänderten Satz): "mit einem Namespace je Prognose-Typ" verspricht einen Namespace pro Typ, der Satz bündelt dann aber zwei Typen (1X2, Aufstellungs-Prognose) als "Spiel-Prognosen" unter einem einzigen Schlüssel-Tupel ohne Typ-Diskriminator. Liest ein Dev das als einen gemeinsamen Namespace, kollidieren 1X2-Zeile und Aufstellungs-Zeile desselben Spiels auf (game_id, model_version, snapshot_id), sofern model_version nicht implizit je Modell-Typ disjunkt ist. Das ist exakt die Defekt-Klasse, die Major 14 schließen sollte, nur eine Ebene höher. Fix: einen Halbsatz präzisieren, entweder "Spiel-Prognosen in je eigenem Namespace (1X2, Aufstellung)" oder den Prognose-Typ explizit in den Schlüssel bzw. Pfad aufnehmen.

### Amendment 3: Spielstatus-Ableitung als Pipeline-Precompute

- Report Alignment-Warning 7 (Zeile 289): "kein AD legt fest, ob Pipeline oder API sie aus welchen Feldern liefert". Das Amendment verortet Pipeline-Precompute und benennt die Ableitungsregeln je Status. Getroffen.
- PRD FR-2 (prd.md, Zeile 86 ff.): "Der Status 'live' ergibt sich aus dem letzten Daten-Refresh. Ohne aktuellen Refresh werden Spiele des laufenden Tages gemäß Datenstand als anstehend oder beendet gezeigt." Die Spine-Paraphrase "(FR-2: ohne aktuellen Refresh nie fälschlich live)" ist eine zulässige Verdichtung: live kann unter der Amendment-Regel nur entstehen, wenn der ingestierte Datenstand ein begonnenes Spiel ohne Endstand enthält, also aus einem realen Refresh, nie aus der Systemuhr. Der Randfall "Snapshot wurde mitten im Spiel gebaut, Nutzer schaut Stunden später" rendert weiter live, das deckt PRD-Satz 1 ("ergibt sich aus dem letzten Daten-Refresh") plus sichtbarem Datenstand explizit, kein Widerspruch.
- Status-Werte anstehend/live/beendet decken sich mit dem FR-2-Filter (alle, live, beendet, anstehend) und FR-1 ("Anstoßzeit bzw. Spielminute/Status").
- Binds-Erweiterung um FR-1 bis FR-3 und die zwei neuen Prevents-Einträge ("Schlüsselkollisionen im Prognose-Ledger", "uhrzeitbasierte Schein-Live-Status") entsprechen genau den Amendments 2 und 3, keine Überdeckung.
- Konsistenz mit AD-2: der globale Snapshot-Stichtag als "einzige Uhr" war schon gestern committed, Amendment 3 nutzt ihn, definiert keine zweite Uhr.

Befund LOW-2 (Reality-Check-Lücke, siehe Abschnitt 2).

Report-Empfehlung 3 (Zeile 384) verlangt exakt die drei umgesetzten Punkte, die dort als optional markierten Punkte (status.json-Fehlergrund, Sub-Panel-Absenz, CV-Cancel-Granularität) sind erkennbar bewusst nicht Teil dieses Updates. Vollständig.

## 2. Versteckte neue technische Annahmen (Frage a)

- Amendment 1: keine. Modell-Lade-Mechanik, Stack (scikit-learn 1.9.x) und Latenz-Klasse sind dieselben wie beim schon gestern gereviewten Fit-Score.
- Amendment 2: keine. Reine Dateisystem-Konvention, player_id ist kanonische Transfermarkt-ID (AD-3), kein neues Werkzeug, kein neues Format committet (das Ledger-Dateiformat war schon vorher offen, keine Regression).
- Amendment 3: eine kleine, LOW-2. "Spielminute aus dem letzten ingestierten Stand" setzt voraus, dass der ingestierte Datenstand für ein laufendes Spiel eine aktuelle Spielminute als Feld hergibt. Der daten-katalog.md belegt live-verifiziert die Sofascore-Status-Codes (event.status: 0 angesetzt, 6/7 live 1./2. HZ, 100 beendet, Zeile 1412 ff.), womit die Dreiteilung selbst solide auf realen Quell-Feldern steht. Eine explizite Aktuelle-Minute-Spalte ist dort aber nicht dokumentiert, die Minute ist nur indirekt belegt (Momentum-Graph mit Minuten-Punkten inkl. Nachspielzeit als .5-Schritte, Event-Minuten). Die Ableitung "letzte ingestierte Minute" ist damit plausibel, aber nicht feld-genau verifiziert. Fix: bei der Inventur (FR-44) das konkrete Minute-Feld bzw. die Ableitungsvorschrift (letzte Event- oder Momentum-Minute, alternativ currentPeriodStartTimestamp zur Ingest-Zeit) je Quelle festnageln. Kein Blocker, die Invariante (Pipeline rechnet, nie Frontend-Systemuhr) hängt nicht daran.

## 3. Stack-Stichproben gegen das Web (Frage b)

Das Update fügt keine Technologie hinzu. Stichproben, ob eine gepinnte Zeile seit dem 2026-07-10 gekippt wäre:

| Zeile | Spine-Pin | Web-Stand 2026-07-11 | Ergebnis |
| --- | --- | --- | --- |
| FastAPI | 0.139.x | GitHub Releases: 0.139.0 ist Latest | hält |
| DuckDB | 1.5.x, "2.0 Herbst 2026, nicht mitnehmen" | GitHub Releases: v1.5.4 (Bugfix, 17.06.2026) Latest, kein 2.0 sichtbar | hält |
| PyTorch | 2.12.x, "2.13.0 vom 08.07.2026 bewusst zu frisch" | GitHub Releases: 2.13.0 vom 08.07. ist Latest, 2.12.x die Vorgänger-Stable-Linie | hält, Datums-Behauptung exakt bestätigt |
| Next.js | 16.2.x | 16.2.10 ist Latest Stable (01.07.), 16.3 nur als @preview-Dist-Tag | hält |
| soccerdata-Fork | Robin-Reiche/soccerdata, Commit 1da16a4, body-Wrapper-Fallback für #940 | Fork existiert (Fork von probberechts/soccerdata), Commit 1da16a4 real: whoscored.py +7, tests +16, Commit-Message referenziert #940 und beschreibt exakt den body-Fallback | hält, Ressource real |

Kein eindeutiger Kipper. Die Behauptung "Web-verifiziert am 2026-07-10" ist für die Stichproben konsistent mit dem heutigen Web-Stand, inklusive des taggenauen PyTorch-Datums, was für eine echte Verifikation statt Trainingsdaten-Behauptung spricht.

Quellen: [FastAPI Releases](https://github.com/fastapi/fastapi/releases), [DuckDB Releases](https://github.com/duckdb/duckdb/releases), [PyTorch Releases](https://github.com/pytorch/pytorch/releases), [Next.js EOL/Version-Übersicht](https://eosl.date/eol/product/nextjs/), [Next.js Releases](https://github.com/vercel/next.js/releases), [Fork-Commit 1da16a4](https://github.com/Robin-Reiche/soccerdata/commit/1da16a4).

## 4. Regressionen im unveränderten Rest

Keine gefunden. Die Amendments ändern keine Stack-Zeile, keinen Pfad außer dem neuen `data/predictions/player/` (Structural-Seed-Kommentar "kumulativer append-only Prognose-Ledger" deckt den Unterordner ab), und die Daten-Ownership-Konvention ("predictions/ nur der Build-Freeze-Schritt") greift unverändert für den neuen Namespace.

## Ergebnis

PASS. Alle drei Amendments sind nachweislich aus den realen Quell-Dokumenten übernommen (AR-8 und Story 7.2 wortlautidentisch, Warnings 7/8 und Major 14 exakt adressiert), keine neue Technologie, keine gekippte Stack-Zeile. Zwei Low-Punkte zur Nachschärfung: der Namespace-Halbsatz für die zwei Spiel-Prognose-Typen und die feld-genaue Verifikation der Live-Spielminute in der Inventur.
