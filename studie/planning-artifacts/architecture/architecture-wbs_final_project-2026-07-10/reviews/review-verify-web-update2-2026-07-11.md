# Review: Verify/Web-Linse, Update-Gate Runde 2 (2026-07-11)

**Gegenstand:** ARCHITECTURE-SPINE.md, zwei PO-Änderungsbündel vom 2026-07-11: (1) FR-35-Neufassung als manuell kuratierte Kandidatenliste (keine dritte AD-5-Ausnahme), (2) Lizenz-Kippung Beispiel-Snapshot (privates Repo, Voll-Build ohne Lizenz-Filter, Quellen-Filter-Profil deferred).
**Linse:** Reality-Check. Sind die neuen Formulierungen gegen die realen Quell-Dokumente konsistent, behauptet der Spine nach der Lizenz-Kippung eine rechtliche Randbedingung falsch (Web-Stichprobe der Lizenztexte), kippt eine Stack-Zeile seit gestern.
**Verdict: PASS mit Fixes** (ein High-Befund außerhalb des Spine, ein Medium, drei Low).

## 1. Bündel 1: FR-35-Neufassung

### Abgleich gegen das PRD (Quelle der Neufassung)

Wortlaut-Abgleich prd.md §4.7, FR-35 (Zeile 316 ff.):

- PRD: "manuell kuratierte, lokal gespeicherte Kandidatenliste", "kein systemgeneriertes Ranking und keine Score-Sortierung, die Liste wird nach den Profil-Eingaben gefiltert (Positionsbedarf, Budget)", Entscheids-Vermerk "Entschieden 2026-07-11, ersetzt die frühere Fassung".
- Spine AD-5: "keine dritte Ausnahme und kein Modell: eine manuell kuratierte Nutzer-Store-Liste (AD-4), die die API als reguläre Query nach den Profil-Eingaben (Positionsbedarf, Budget) filtert, ohne Score-Sortierung und ohne systemgeneriertes Ranking."

Deckungsgleich, inklusive der Filter-Dimensionen. Die PRD-Konsequenz "Der Fit-Score je Kandidat (FR-33) darf angezeigt werden" bleibt über die unveränderte Ausnahme 1 (Fit-Score on demand) bedienbar, kein Widerspruch. Die Reduktion von Ausnahme 1 auf FR-33 plus FR-34 hält den Satz "Genau zwei On-Demand-Ausnahmen" wahr.

### Abgleich UJ-2/UJ-3

- UJ-3 Resolution (prd.md Zeile 37 f.): "Die Kandidatenliste bleibt im Vereins-Fit-Bereich gespeichert und ist beim nächsten Öffnen wieder da." Nutzer-Store-Persistenz (AD-4) deckt das, keine Ranking-Erwartung im Journey-Text.
- UJ-2 nutzt den Vergleichs-Tray (localStorage, Präsentation), nicht die Kandidatenliste. Kein Berührungspunkt.

### Spine-interne Konsistenz

- AD-4 bindet FR-35 und führt "Kandidatenlisten" in der Mutationsliste: passt.
- AD-5 binds "FR-33 bis FR-36" bleibt korrekt, weil AD-5 jetzt eine explizite Negativ-Aussage zu FR-35 trifft.
- AD-8 nennt die Hybrid-Ressource "Kandidatenliste": umbenannt wie angekündigt. Befund LOW-3 unten zur Key-Taxonomie.
- Capability-Map "Transfer-Fit (FR-32 bis 35) | api On-Demand + Nutzer-Store | AD-4, AD-5 (Ausnahme 1), AD-9": als Range-Zeile noch tragfähig, weil AD-4 mitgenannt ist. Nit, kein Befund: "AD-5 (Ausnahme 1)" gilt im Range nur noch für FR-33/34.
- ER-Diagramm "CLUB_PROFILE ||--o{ CANDIDATE_LIST": lesbar als Listen-Einträge je Profil, Attribute besitzt der Code. Nit, kein Befund.

### Befund HIGH-1: epics.md und EXPERIENCE.md tragen die alte FR-35-Fassung

Der Spine ist mit dem neu gefassten PRD konsistent, aber zwei Quell- bzw. Downstream-Dokumente widersprechen jetzt beiden:

- epics.md Zeile 98 (FR-Liste): "Kandidaten-Ranking je Vereinsprofil und Positionsbedarf (Fit-Score mal Verfügbarkeits-Heuristik), sortiert".
- epics.md AR-8 (Zeile 157): zählt das "Kandidaten-Ranking" weiter zur On-Demand-Ausnahme 1. Direkter Widerspruch zum neuen AD-5-Satz "keine dritte Ausnahme".
- epics.md UX-DR20 (Zeile 216): "Kandidaten-Ranking (Default-Sortierung Rang-Score, degradierte Kandidaten...)".
- epics.md Zeile 256 (FR-Mapping), Epic-6-Beschreibung (Zeilen 307, 309, 1418): "lokal gespeichertes Kandidaten-Ranking ... mit sichtbaren Score-Bestandteilen", "Fit-Score, Transfererfolgs-Prognose und Kandidaten-Ranking sind die eine erlaubte On-Demand-Ausnahme".
- epics.md Story 6.5 (Zeilen 1558 bis 1598): komplette Story auf Rang-Score-Berechnung, Top-N-Vorfilter und Systemgenerierung gebaut. Zeile 1571 dokumentiert sogar einen gegenteiligen Entscheid vom selben Tag ("Entscheid vom 2026-07-11 zugunsten des PRD-Wortlauts: das Ranking bleibt systemgeneriert"). Das PRD trägt den Vermerk "Entschieden 2026-07-11, ersetzt die frühere Fassung" und der Gate-Auftrag bestätigt den PO-Entscheid, die PRD/Spine-Fassung ist die jüngere. Der stehengebliebene Alt-Entscheid in Story 6.5 ist trotzdem eine aktive Falschfährte.
- epics.md Zeile 1918 (Epic 8): "zweite erlaubte On-Demand-Ausnahme neben Fit-Score und Kandidaten-Ranking".
- EXPERIENCE.md Zeile 36 (IA Surface 7), Zeile 50 (Key-Screen), Zeile 85 (Surface-Definition "Rang-Score = Fit-Score × Verfügbarkeits-Heuristik (FR-35)"), Zeile 218 (UJ-3-Szenario "Ins Kandidaten-Ranking aufnehmen").

Stories 6.2 bis 6.4 selbst (Fit-Score, Transfererfolgs-Modell, Prognose im Fit-Tab) sind von der Neufassung nicht betroffen und bleiben mit AD-5-Ausnahme-1-Wortlaut konsistent.

Fix: kein Spine-Edit. Correct-Course auf epics.md (AR-8, FR-Liste, UX-DR20, Epic-6-Texte, Story 6.5 komplett neu schneiden, Zeile 1918) und EXPERIENCE.md Surface 7 nachziehen. Bis dahin würde eine Story-6.5-Umsetzung das explizit abgewählte Ranking bauen.

## 2. Bündel 2: Lizenz-Kippung

### Abgleich gegen PRD und Rechts-Doku

- FR-49 (prd.md Zeile 426 f.): "Das Repository enthält ... einen mitgelieferten Beispiel-Snapshot, aus dem die App ohne eigenes Scraping startet." Ein Voll-Build im privaten Repo erfüllt das.
- NFR-7 (Zeile 462): Attribution, keine kommerzielle Nutzung, keine News-Volltexte, Graubereichs-Budgets. Alles im Spine unverändert abgedeckt (Attribution-Konvention Satz 1, AD-2-News-Regel, Quell-Zugriffs-Konvention).
- PRD Zeile 474: "Keine kommerzielle Nutzung oder Datenweitergabe ohne vorherige Lizenz- und Rechtsklärung." Genau die Grenze, die der Spine jetzt an Public-Stellung oder Weitergabe knüpft. Konsistent.
- datengrundlage-und-rechtslage.md trennt akademisch/lokal von kommerziell, die Kippung bleibt vollständig im akademisch-privaten Szenario. Konsistent.

### Befund MEDIUM-1: Wiedervorlage-Trigger driftet und lässt den wahrscheinlichsten Weitergabe-Fall offen

AD-2 sagt "deferred bis zu einer Public- oder Weitergabe-Entscheidung", die Deferred-Zeile sagt "Wiedervorlage: Public- oder Hosting-Entscheidung". Weitergabe fehlt in der Wiedervorlage, Hosting steht nicht in AD-2. Das ist mehr als ein Wording-Drift: FR-49 adressiert per Definition Dritte (Checkout, Quickstart unter 15 Minuten), und für ein WBS-Abschlussprojekt ist die Abgabe bzw. der Repo-Zugang zur Bewertung der wahrscheinlichste reale Weitergabe-Moment mit festem Termin. Hängt die Lizenz-Grenze an "Weitergabe", muss vor diesem Termin entschieden sein, ob der abgegebene Stand ohne Datenbestand oder mit Quellen-Filter-Build läuft. Fix: Deferred-Zeile auf "Public-, Hosting- oder Weitergabe-Entscheidung (inklusive Projektabgabe)" schärfen, damit AD-2 und Deferred denselben Trigger nennen und der Termin-Fall sichtbar ist. Ob Repo-Zugang für Bewerter als Weitergabe zählt, ist PO-Entscheid, nicht Teil dieser Linse.

### Befund LOW-1: "Voll-Build" ist doppeldeutig gegen die Kurations-Zeile

AD-2 definiert Voll-Build als "ohne Lizenz-Filter ... alle genutzten Quellen". Die Deferred-Zeile hält gleichzeitig "Beispiel-Snapshot-Kuration (Teilmengen-Kriterien, Zielgröße)" offen. Ein Leser kann "ungefilterter Voll-Build" als "voller Datenumfang, alle Ligen und Saisons im Repo" lesen, dann wäre die Kurations-Zeile gegenstandslos und das Repo trüge potenziell einen Multi-GB-Snapshot als Test-Fixture (allein transfermarkt-datasets sind ~209 MB DuckDB, daten-katalog.md Zeile 3475). Fix: ein Halbsatz in AD-2 oder der Deferred-Zeile, dass "voll" sich auf die Quellen bezieht (kein Lizenz-Filter) und die Umfangs-Kuration (Teilmenge, Zielgröße) davon unberührt offen bleibt.

### Befund LOW-2: StatsBomb-Halbsatz im Filter-Profil gegen die eigene Rechts-Doku

Die Attribution-Konvention listet für den Weitergabe-Fall "weitergabefähige Quellen (CC0: transfermarkt-datasets, reep. StatsBomb nur im Rahmen der Open-Data-Lizenz mit Attribution)". Die eigene Rechts-Doku (daten-katalog.md Zeile 2964) nennt als Lizenzbedingung zusätzlich "kein Re-Hosting als eigenes Datenprodukt". Ein weitergegebener Snapshot mit StatsBomb-Rohevents ist genau die Grenzfrage. Der Halbsatz "nur im Rahmen der Open-Data-Lizenz" deckt das formal, liest sich aber als "StatsBomb darf in den Filter-Build". Fix: beim Bau des Filter-Profils die Re-Hosting-Frage explizit klären (Verweis auf daten-katalog.md genügt als Spine-Halbsatz). Kein Blocker, der Profil-Einsatz ist deferred.

### Übrige geänderte Stellen

- Daten-Ownership: "Kopien von Beispiel-Snapshot (Voll-Build, AD-2) und predictions/, raw/ und cv/ nie (Größe, ständiges Wachstum)". In sich konsistent, der Backup-Satz für das nicht wiederbeschaffbare News-Archiv in raw/ bleibt stehen. Kein Befund.
- Structural-Seed-Kommentar data/ ("im Repo Kopien von Beispiel-Snapshot (Voll-Build) und predictions/"): deckungsgleich mit der Konvention. Kein Befund.
- Neue Deferred-Zeile Quellen-Filter-Profil: als Build-Fähigkeit definiert, Einsatz deferred, deckungsgleich mit AD-2 ("erzeugt dann ebenfalls einen regulären Build, keine nachträglich gefilterte Kopie"). Kein Befund außer MEDIUM-1 (Trigger-Wortlaut).

## 3. Web-Verifikation der Lizenz-Behauptungen (Frage b)

Der Spine behauptet: transfermarkt-datasets und reep sind CC0, StatsBomb Open Data verlangt Attribution. Stichprobe gegen die öffentlichen Quelltexte am 2026-07-11:

| Behauptung | Web-Stand | Ergebnis |
| --- | --- | --- |
| transfermarkt-datasets CC0 | github.com/dcaribou/transfermarkt-datasets, Sidebar-License CC0-1.0 | bestätigt |
| reep CC0 | raw.githubusercontent.com/withqwerty/reep/main/LICENSE, Kopfzeile "CC0 1.0 Universal" | bestätigt |
| StatsBomb Open Data Attribution | github.com/statsbomb/open-data README: "please state the data source as StatsBomb and use our logo" | bestätigt |

Die daten-katalog.md-Nuancen bleiben gültig und werden vom Spine nicht falsch wiedergegeben: CC0 gilt jeweils für das Dataset (Transfermarkt-ToS bleiben Graubereich, daten-katalog.md Zeile 3486), StatsBomb-Volltext steht in LICENSE.pdf, das README bestätigt die Attributions-Pflicht. Einzige Reibung ist der Re-Hosting-Punkt (LOW-2).

## 4. Stack-Stichprobe (Frage c)

Die Änderungen bringen keine neue Technologie. Stichprobe, ob eine gepinnte Zeile seit dem 2026-07-10 gekippt ist:

| Zeile | Spine-Pin | Web-Stand 2026-07-11 | Ergebnis |
| --- | --- | --- | --- |
| FastAPI | 0.139.x | PyPI latest 0.139.0 | hält |
| DuckDB | 1.5.x | PyPI latest 1.5.4 | hält |
| Next.js | 16.2.x | npm latest 16.2.10 | hält |
| TanStack Query | 5.101.x | npm latest 5.101.2 | hält |

Kein eindeutiger Kipper. Quellen: pypi.org/pypi/fastapi/json, pypi.org/pypi/duckdb/json, registry.npmjs.org/next/latest, registry.npmjs.org/@tanstack/react-query/latest.

## 5. Regressionen im unveränderten Rest

- Der LOW-1 aus dem Vormittags-Gate (Namespace-Wortlaut für Spiel-Prognosen) ist behoben: AD-5 nennt jetzt `data/predictions/1x2/` und `data/predictions/lineup/` als getrennte Pfade. Keine neue Kollisionslesart.
- Befund LOW-3 (neu, Folge der Umbenennung): AD-8 keyed die Kandidatenliste als Hybrid-Ressource (snapshot_id, Profil-Änderungsstand). Nach der Neufassung ändert sich der Listeninhalt aber auch durch direkte Mutation (Kandidat aufnehmen oder entfernen), wofür der Key keine Komponente trägt, und der Taxonomie-Satz spricht Mutation-Invalidierung nur Nutzer-Store-Ressourcen zu. Fix: Halbsatz "Kandidatenlisten-Mutationen invalidieren zusätzlich per Mutation" oder Listen-Änderungsstand in den Key aufnehmen. Ein Zeilen-Fix, kein Blocker.
- Sonst keine Regressionen gefunden, die geänderten Stellen fassen keine weiteren Invarianten an.

## Ergebnis

PASS mit Fixes. Beide Änderungsbündel sind reality-gecheckt: die FR-35-Neufassung ist wortlautgetreu aus dem neu gefassten PRD übernommen und spine-intern konsistent, die Lizenz-Behauptungen (CC0 transfermarkt-datasets, CC0 reep, StatsBomb-Attribution) halten der Web-Stichprobe stand, keine Stack-Zeile ist seit gestern gekippt. Der eine High-Befund liegt außerhalb des Spine: epics.md (inklusive Story 6.5 mit stehengebliebenem Gegen-Entscheid vom selben Tag) und EXPERIENCE.md tragen noch das abgewählte Kandidaten-Ranking und müssen per Correct-Course nachgezogen werden, bevor Epic 6 gebaut wird. Dazu ein Medium (Weitergabe-Trigger in der Deferred-Zeile) und drei Low-Wortlaut-Schärfungen.
