# Sprint Change Proposal, 2026-07-29

**Auslöser:** drei Messungen vom 2026-07-29 (Kalibrier-Modellklasse, Pass-Decke,
Ball-Kandidaten-Recall) haben eine berichtete Kennzahl und vier begründende
Aussagen in eingefrorenen Artefakten widerlegt.
**Umfang:** Minor. Keine Story, kein Epic, kein Architektur-Entscheid ändert sich.
**Betroffen:** zwei Befund-Artefakte, ein Config-Kommentar, zwei FR-Konsequenzen
im PRD.

---

## 1. Issue Summary

Epic 8 ist abgeschlossen (alle Stories `done`, 8.9 am 2026-07-28 gestrichen). Die
Messungen danach waren reine Sonden ohne Produktionscode-Änderung, letzter
Quellcode-Commit ist `6546025`. Sie haben aber fünf Aussagen widerlegt, die
heute in Artefakten stehen, auf die spätere Arbeit sich stützen würde.

**Kategorie:** Misunderstanding of original requirements plus Technical
limitation discovered during implementation. Keine strategische Wende.

Die fünf Aussagen zerfallen in zwei Klassen:

- **Klasse A, gemessen falsch** (K1, K2, K3): eine Kennzahl und zwei
  begründende Zahlen, die durch spätere Messung widerlegt sind.
- **Klasse B, Zusage ohne Deckung** (K4, K5): zwei PRD-Konsequenzen, die der
  Auslieferungszustand von Story 8.7 bewusst nicht erfüllt. Beide sind seit dem
  Code-Review vom 2026-07-27 im Ledger und ausdrücklich mit "fällig beim
  nächsten Correct Course zu Epic 8" markiert.

Belege gesammelt in `implementation-artifacts/ledger-triage-2026-07-29.md`.

---

## 2. Impact Analysis

**Epic Impact:** keiner. Epic 8 bleibt abgeschlossen, kein Epic wird neu
geschnitten, resequenziert oder gestrichen. Epic 9 und der Scout-Scope bleiben
unberührt.

**Story Impact:** keiner. Keine Story wird wieder geöffnet. K4 und K5 hätte
Story 8.7 nur brechen können, indem sie ihren eigenen Intent-Contract bricht,
der die wörtliche Übernahme aus dem Correct Course vom 2026-07-26 verlangt.

**Artifact Conflicts:** fünf, alle unten einzeln.

**Technical Impact:** eine Kommentarzeile in `configs/domain.yaml`. Kein
ausführbarer Code, kein Schema, kein API-Vertrag. Die drei Test-Suiten sind
davon nicht berührt.

**MVP Impact:** keiner. Die Prioritätsleiter des PRD bleibt gültig.

---

## 3. Recommended Approach

**Gewählt: Direct Adjustment.** Aufwand niedrig, Risiko niedrig.

Rollback ist nicht anwendbar, es gibt nichts zurückzurollen. Ein MVP-Review ist
unangemessen, weil keine der fünf Korrekturen den Umfang berührt.

**Eine Konvention, die den Vorschlag prägt:** die beiden Befund-Artefakte (K1,
K2) tragen ein Messdatum und dokumentieren, was an diesem Tag gemessen wurde.
Sie werden deshalb **nicht stillschweigend umgeschrieben**, sondern bekommen
einen datierten Nachtrag, der die widerlegte Stelle benennt und auf die neue
Messung zeigt. Der Audit-Pfad bleibt damit lesbar: man sieht, was geglaubt
wurde, wann es fiel und warum. Config-Kommentar (K3) und PRD (K4, K5) sind
dagegen Aussagen über den Ist-Zustand und werden direkt korrigiert.

---

## 4. Detailed Change Proposals

### K1 — `implementation-artifacts/befunde-kalibrierung-out-of-sample-2026-07-28.md:91`

**ALT**

> Das erklärt zwei bisher dem Ball zugeschriebene Befunde ohne Rest:

**NEU**

> Das erklärt einen Teil zweier bisher dem Ball zugeschriebener Befunde:

**Zusätzlich**, unmittelbar nach den beiden Spiegelstrichen:

> **Nachtrag 2026-07-29:** Das "ohne Rest" ist gemessen falsch und ist oben
> gestrichen. Bei wahren GSR-Platzmetern feuert die Pass-Regel auf 140 von 186
> pass-artigen BAS-Labels (Decke 0,753), durch die gemessene Stauchung
> geschoben auf 110 (0,591), der Produktivwert ist 0,03. Die Stauchung drückt
> 31 zusätzliche Pässe unter `pass_min_distanz_m: 5.0`, nicht 97. Die
> Kalibrierung erklärt damit rund ein Sechstel der Lücke, der Rest ist die
> Ballauswahl. Beleg:
> `befunde-kalibrier-modellklasse-und-pass-decke-2026-07-29.md` und
> `befund-ball-kandidaten-recall-2026-07-29.md`.

**Begründung:** Der Satz setzt die Prioritäten für jede Folgearbeit. Solange er
steht, führt er die Kalibrierung als alleinige Ursache und die Ballauswahl gar
nicht.

---

### K2 — `implementation-artifacts/befunde-cv-genauigkeit-2026-07-26.md:42`

**ALT**

> Von 20 Videos in `files/` haben 16 die Auflösung 4096x1080, gemessen wurde
> ausschließlich auf 3840x1906. Auf den 16 Dateien ergibt die aktive
> 4x2-Kachelung Kacheln im Seitenverhältnis 1,72 [...]

**NEU**

> Von 20 Videos in `files/` haben 14 die Auflösung 4096x1080, gemessen wurde
> ausschließlich auf 3840x1906. Das Material trägt vier Formate, nicht zwei:
> 14x 4096x1080, 2x 4096x1084, 2x 3840x1504, 2x 3840x1906 (ffprobe über alle
> 20 Dateien, 2026-07-29). Auf den 14 Dateien ergibt die aktive 4x2-Kachelung
> Kacheln im Seitenverhältnis 1,725 bis 1,916 [...]

**Begründung:** Die Zahl 16 stützt die Aussage über die Reichweite der
Messbasis. Die Kernaussage des Punktes bleibt richtig und wird durch die
Korrektur sogar schärfer, weil vier Formate die Messbasis schmaler machen als
zwei. Das genannte Seitenverhältnis 1,72 war bereits korrekt und wird nur auf
die gemessene Spanne präzisiert.

---

### K3 — `configs/domain.yaml:627-628`

**ALT**

> ```
> # Der Grund ist die Verzerrung: eine 3x2-Kachel des 4096x1080-Materials
> # hat Seitenverhaeltnis 2.23 und wird auf den quadratischen 640er-Eingang
> # gequetscht, eine 4x2-Kachel liegt bei 1.01. Mehr Kacheln sind nicht
> ```

**NEU**

> ```
> # Der Grund ist die Verzerrung: eine 3x2-Kachel des 4096x1080-Materials
> # hat Seitenverhaeltnis 2.23 und wird auf den quadratischen 640er-Eingang
> # gequetscht, eine 4x2-Kachel liegt dort bei 1.73 bis 1.92. Die 1.01 gilt
> # fuer 3840x1906, also fuer das Referenzvideo, auf dem alle Kennzahlen
> # gemessen wurden. Fuer die 14 Dateien mit 4096x1080 ist 4x2 damit nicht
> # die nahezu quadratische Kachelung, als die dieser Kommentar sie fuehrte
> # (nachgerechnet ueber kachel_grenzen, 2026-07-29). Mehr Kacheln sind nicht
> ```

**Begründung:** Der Kommentar mischt zwei Materialien in einem Satz. Die 2.23
stammt gemessen von 4096x1080, die 1.01 von 3840x1906. Wer die aktive
Kachelung anhand dieser Begründung bewertet, hält 4x2 für die passende Wahl auf
dem Hauptmaterial, und gemessen ist sie es nicht.

**Nachgerechnet über `tracking.kachel_grenzen` am 2026-07-29:**

| Material | 3x2 | 4x2 | 8x2 |
|---|---|---|---|
| 4096x1080 (14 Dateien) | 2,235 bis 2,427 | **1,725 bis 1,916** | 0,958 bis 1,150 |
| 4096x1084 (2) | 2,228 bis 2,419 | 1,719 bis 1,910 | 0,955 bis 1,146 |
| 3840x1504 (2) | 1,600 bis 1,745 | 1,236 bis 1,382 | 0,691 bis 0,836 |
| 3840x1906 (Referenz, 2) | 1,302 bis 1,421 | **1,006 bis 1,125** | 0,562 bis 0,681 |

**Nebenbefund, nicht Teil dieses Vorschlags:** die Tabelle zeigt, dass eine
Umstellung auf 8x2 material-abhängig ist. Auf den 14 Dateien mit 4096x1080
führt sie nahe an quadratisch (0,958 bis 1,150), auf dem Referenzvideo
3840x1906 dagegen von 1,006 weg auf 0,562 bis 0,681, also in die Verzerrung
hinein. Eine feste globale Kachelung kann beide Formate nicht bedienen. Gehört
als Ledger-Eintrag festgehalten, nicht in diesen Correct Course.

---

### K4 — `prd.md:394`, FR-42, zweiter Halbsatz der Konsequenz

**ALT**

> Event-Metriken (Pässe, Schüsse) sind als heuristisch gekennzeichnet und
> unterliegen derselben Regel.

**NEU**

> Event-Metriken (Pässe, Schüsse) sind als heuristisch gekennzeichnet und
> unterliegen einer eigenen Regel: sie erscheinen als typisierte Absenz,
> solange die Ball-Genauigkeit (`vision.heuristik_guete.ball_praezision`)
> unbelegt ist, unabhängig von der Track-Abdeckung.

**Begründung:** "Derselben Regel" benennt die Track-Abdeckungs-Schwelle.
Implementiert prüft `api/src/squadvector_api/main.py` zwei verschiedene
Kriterien: `_track_degradiert` die Abdeckung, `_ball_unbelegt` dagegen
`ball_praezision is None`. Der Wortlaut stammt aus dem Correct Course vom
2026-07-26 und wurde von Story 8.7 wörtlich übernommen, die Abweichung sitzt
also im Planungsartefakt und nicht im Code. Ohne die Korrektur ist FR-42 als
Testkriterium nicht erfüllbar.

---

### K5 — `prd.md:399`, FR-43, Konsequenz

**ALT**

> - Nach einer manuellen Team-Korrektur ändern sich Ballbesitz und
>   Team-Aggregate nachvollziehbar.

**NEU**

> - Nach einer manuellen Team-Korrektur ändern sich Ballbesitz und
>   Team-Aggregate nachvollziehbar, sofern die Ball-Genauigkeit belegt ist.
>   Ist sie unbelegt, verweigert die API den Ballbesitz nach FR-42, und die
>   Korrektur wirkt sichtbar nur auf die Team-Aggregate, die nicht an der
>   Ballspur hängen.

**Begründung:** Im Auslieferungszustand ist `ball_praezision` gemessen `null`.
Der Spiegelstrich verspricht damit eine sichtbare Änderung an einer Zahl, die
die API im selben Atemzug verweigert. Beide Aussagen sind für sich richtig und
widersprechen sich nur, weil die Bedingung fehlt.

---

## 5. Implementation Handoff

**Scope-Klassifikation: Minor.** Direkt vom Developer-Agent umsetzbar.

**Reihenfolge:** beliebig, die fünf Edits sind voneinander unabhängig.

**Erfolgskriterien:**

1. Die Zeichenkette "ohne Rest" kommt in
   `befunde-kalibrierung-out-of-sample-2026-07-28.md` nicht mehr in der
   ursprünglichen Bedeutung vor, und der Nachtrag nennt die 0,753/0,591/0,03.
2. `befunde-cv-genauigkeit-2026-07-26.md` nennt vier Formate und 14 Dateien.
3. `configs/domain.yaml` schreibt der 4x2-Kachel auf 4096x1080 kein fremdes
   Seitenverhältnis mehr zu.
4. FR-42 und FR-43 nennen die Ball-Genauigkeit als eigenes Kriterium.
5. Die drei Test-Suiten laufen unverändert grün. K3 fasst nur einen Kommentar
   an, es gibt keinen Grund für eine Änderung, und genau das ist zu belegen.

**Nicht Teil dieses Vorschlags, als Ledger-Eintrag festzuhalten:**

- Material-abhängige Kachelung (Nebenbefund zu K3).
- Migration des Ledgers auf das DW-Format, 61 Einträge, mechanisch, nach der
  Abgabe.

**`sprint-status.yaml`:** keine Änderung nötig. Es werden keine Epics oder
Stories hinzugefügt, entfernt oder umnummeriert. Ein Kommentar-Eintrag mit dem
Verweis auf dieses Dokument genügt.
