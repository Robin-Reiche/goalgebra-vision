# Sprint Change Proposal: Gate-B-Neuverankerung Story 8.2 (2026-07-22)

Status: freigegeben durch Robin am 2026-07-22, entkoppelte Edits (Epic-Vertrag, sprint-status) umgesetzt, gekoppeltes Config/Code-Bündel an Developer
Auslöser: Story 8.2, T-9 Auswahl-Gate, kein Kandidat besteht die eingefrorenen Muss-Schwellen
Vorgänger: T-9.5-Befund (commit 796d008), Story blocked
Scope-Klassifikation: Moderate (Spec plus Config plus Code, dann Gate-Neulauf, kein Epic hinzu/weg/umsortiert)

## 1. Issue Summary

Story 8.2 T-9 Auswahl-Gate ist blockiert. Beide lizenzzulässigen Kombinationen verfehlen die vier eingefrorenen Muss-Schwellen (Precision ≥0,90, Recall ≥0,85, Track-Abdeckung ≥0,90, ID-Wechsel ≤1,5 je Spieler je 10 min):

- Kandidat a (RT-DETRv2 + ByteTrack): 0,682 / 0,596 / 0,085 / 261
- Kandidat b (D-FINE-M + OC-SORT): 0,689 / 0,609 / 0,080 / 213

Die Untersuchung (Recherche-Workflow plus empirische Sichtprüfung auf echtem Zielmaterial) zeigt: das ist kein Kandidaten-Versagen, sondern eine Fehl-Kalibrierung des Maßstabs.

1. Zwei der vier Schwellen sind auf diesem Material nicht erreichbar. Die Track-Abdeckung ist per Metrik-Definition durch den Recall gedeckelt (häufigste Vorhersage-ID geteilt durch alle GT-Frames, auswahl_gate.py:366-371), also strukturell Coverage ≤ Recall. Die ID-Wechsel-Schwelle 1,5 liegt jenseits publizierter SOTA auf vergleichbarem Fußball.
2. Das Gate hat mit dem SoccerTrack-Segment (117092) die härteste Aufnahme aus dem eigenen Bestand als Muss-Maßstab genommen: Nacht, dunkel, hohe Weitwinkel-Kamera.
3. Auf dem echten Zielmaterial (10 Amateur-Matches, verschiedene Ligen, Plätze, Kameras) trackt dieselbe Off-the-shelf-Pipeline auf 8 von 10 Venues gut bis exzellent, schwach nur auf 2 (Nacht, extreme Fisheye).
4. Modelltausch und feinere Kachelung retten die harten Fälle empirisch nicht. Echte Hebel wären Fine-Tuning oder Entzerrung, beides kein freier Modelltausch.

### Evidenz

Sichtprüfung, je eine Halbzeit, 24-s-Fenster ab Minute 10, kein GT, median Boxen je Frame bei ~22 Spielern und median Track-Länge in Frames:

| Match | Licht / Kamera | Boxen/Frame | Track-Länge | Urteil |
|---|---|---|---|---|
| 128058 | Tag, scharf | 24 | 248 | exzellent |
| 118576 | Tag | 22 | 110 | sehr gut |
| 118577 | Tag | 18 | 101 | sehr gut |
| 117093 | Tag | 21 | 64 | sehr gut |
| 132877 | Tag | 22 | 74 | gut |
| 118575 | Tag | 16 | 86 | gut |
| 128057 | Tag hell | 18 | 59 | gut |
| 118578 | Flutlicht klar | 18 | 95 | gut |
| 117092 | Nacht, dunkel (Gate-Material) | 14 | 52 | mäßig |
| 132831 | dunstig, hohe Fisheye | 6 | 30 | schwach |

Empirisches A/B auf den zwei harten Venues (median Boxen je Frame): 132831 D-FINE-3×2 6, RT-DETRv2-3×2 7, D-FINE-5×3 9. 117092 D-FINE-3×2 14, RT-DETRv2-3×2 16, D-FINE-5×3 15. Kein freier Hebel kreuzt in brauchbar. Ursache ist ein Trainings-Verteilungs-Bruch, kein Modell-Wahl-Problem.

## 2. Impact Analysis

**Epics:** Kein Epic ändert Scope, kein Epic hinzu, weg oder umsortiert. Es ändert sich der Gate-Vertrag innerhalb von Story 8.2 (epics.md:2167). Epic 8 bleibt Gate B und Pflicht-Praktikumsstrang. Reihenfolge und Gate-B-Vorrang unverändert.

**Story-Impact:** Story 8.2 wird entblockt. Stories 8.3, 8.4, 8.5 hängen am gewählten Stack und den Tracks und laufen nach dem Entscheid weiter. `gewaehlt` wird gesetzt, die API verweigert Starts dann nicht mehr.

**PRD:** Kein Konflikt. SM-V2 spricht bewusst von konfigurierten Schwellen und sichtbar gekennzeichneten degradierten Metriken, die Zahlen stehen nicht in der PRD. Der Change stützt SM-V2, er verletzt ihn nicht. SM-V1 (Vollpfad Referenzvideo) und SM-V3 (deterministische Korrektur) bleiben unberührt.

**Architektur:** Kein Konflikt. AR-13 legt Schwellen bewusst in die Config. Das „eingeschränkt belastbar"-Degradationsmuster existiert bereits in 8.3B (epics.md:2211) und ist die wiederverwendete Vorlage. Die getrennte `qualitaet`-Sektion (track_abdeckung_min) trägt die Laufzeit-Degradation je Analyse.

**UX:** Kein Konflikt. Die Pro-Video-Ehrlichkeit sitzt schon im Design: der modellfreie Preflight (Story 8.1) zeigt beim Upload Eignung, Warnung mit Fortfahren-Option oder Fehlschlag, und nach dem Lauf zeigen Track-Abdeckung und Kalibrierungsgüte den Qualitätsstand (SM-V2, UX-DR20). Das Auswahl-Gate ist ein einmaliger interner Modell-Entscheid, kein nutzer-sichtbarer Check. Deshalb braucht es dort keine nahe-perfekten Schwellen.

**Technischer Impact:** configs/domain.yaml, epics.md, spec-8-2, core/vision.py (AuswahlGateConfig plus Loader), pipeline/.../auswahl_gate.py (pruefe_schwellen), sprint-status.yaml, deferred-work.md. Gate-Neulauf zur Regeneration des Berichts.

## 3. Recommended Approach

Hybrid aus Direct Adjustment und scoped MVP-Anpassung. Aufwand niedrig-mittel, Risiko niedrig.

1. Kandidat b wählen (D-FINE + OC-SORT), belegt durch die Gesamt-Evidenz statt durch ein Pass/Fail gegen unerreichbare Schwellen.
2. Track-Abdeckung und ID-Wechsel von blockierenden Muss-Schwellen zu berichteten Kennzahlen umwidmen, die die „eingeschränkt belastbar"-Degradation speisen.
3. Precision und Recall als Muss behalten, als Worst-Case-Detektions-Boden auf dem Nacht-Referenz-Segment (0,60 / 0,55, b besteht mit 0,689 / 0,609).
4. Fine-Tuning und Entzerrung als dokumentierte Deferred-Verbesserung, nicht MVP-kritisch.

Entscheidung Robin am 2026-07-22: keine neue Annotation. Die vorhandene Evidenz (numerisch auf 117092 plus qualitative 10-Venue-Sichtprüfung) trägt den Entscheid. Alternativen geprüft: Rollback nicht viabel (Pipeline-Mechanik gesund, nur der Entscheid steckt), reine MVP-Reduktion nicht nötig (Gate B bleibt Pflicht).

## 4. Detailed Change Proposals

### 4.1 epics.md:2167, Gate-Vertrag Story 8.2

ALT:
> Muss-Schwellen werden vor dem Lauf in configs/domain.yaml eingefroren. Nur eine Kombination, die alle Muss-Schwellen erfüllt, darf als gewählter Stack eingehen; erfüllt keine Kombination die Schwellen, wird die Story nicht still fortgesetzt.

NEU:
> Der Entscheid stützt sich auf die dokumentierten Kennzahlen plus eine qualitative Sichtprüfung über repräsentatives Zielmaterial. Muss-Schwellen (blockierend): Lizenz-Sauberkeit sowie ein Worst-Case-Detektions-Boden (Precision/Recall auf dem Nacht-Referenz-Segment) in configs/domain.yaml. Berichtete Kennzahlen (nicht blockierend): Track-Abdeckung und ID-Wechsel sind auf diesem Material strukturell durch Recall gedeckelt bzw. jenseits publizierter SOTA, sie werden dokumentiert und speisen die „eingeschränkt belastbar"-Degradation (8.3B, SM-V2), statt den Modell-Entscheid zu blockieren. Gewählt wird der bestbelegte Kandidat. Beleg der Neuverankerung: Correct-Course 2026-07-22.

### 4.2 configs/domain.yaml:560, Schwellen und Wahl

ALT:
```yaml
    muss_schwellen:
      detection_precision: 0.90
      detection_recall: 0.85
      track_abdeckung: 0.90
      id_wechsel_pro_spieler_10min: 1.5
```

NEU:
```yaml
    # Neuverankerung Correct-Course 2026-07-22: Track-Abdeckung (recall-
    # gedeckelt) und ID-Wechsel (nahe-perfekt, jenseits SOTA) sind auf dem
    # Nacht-Referenz-Segment keine erreichbaren Muss-Schwellen. Sie werden
    # berichtet und speisen die "eingeschraenkt belastbar"-Degradation
    # (8.3B, SM-V2). Muss bleibt Lizenz plus Worst-Case-Detektions-Boden.
    muss_schwellen:
      detection_precision: 0.60   # Worst-Case-Boden Nacht-Referenz (b: 0.689)
      detection_recall: 0.55      # Worst-Case-Boden Nacht-Referenz (b: 0.609)
    berichtete_kennzahlen:
      track_abdeckung: 0.90
      id_wechsel_pro_spieler_10min: 1.5
    gewaehlt: b                   # D-FINE + OC-SORT
```

### 4.3 spec-8-2-modellwahl-tracking-lauf.md, Story-Spec

Im Abschnitt „Auto Run Result" den Neuverankerungs-Entscheid ergänzen (Gate-Vertrag geändert, Kandidat b gewählt, Coverage/ID-Wechsel berichtet statt blockierend), Status von blocked auf fortsetzbar.

### 4.4 Implementierung (folgt aus 4.1 und 4.2)

- core/vision.py: `AuswahlGateConfig` trennt Muss (detection_precision, detection_recall) von einem neuen `berichtete_kennzahlen`-Block (track_abdeckung, id_wechsel_pro_spieler_10min). Loader `_load_auswahl_gate` liest die neue Struktur plus `gewaehlt`. Bestehende Tests des Loaders anpassen.
- pipeline/.../auswahl_gate.py: `pruefe_schwellen` blockiert nur noch auf Precision/Recall plus Lizenz, Coverage und ID-Wechsel werden ohne Blockade berichtet. Bericht (md und json) weist sie als berichtete Kennzahlen aus.
- Gate neu laufen lassen (Background, Smoke vor teurem Lauf), Bericht regeneriert mit b als bestanden.
- sprint-status.yaml: Story 8.2 entblockt, Reihenfolge-Kommentar aktualisiert.
- deferred-work.md: drei Einträge, Fine-Tuning-Strang auf Zielmaterial, Entzerrungs-Test für Fisheye-Kameras, optionale detektions-basierte Preflight-Frühwarnung.

## 5. Implementation Handoff

Scope: Moderate. Route an Developer (Umsetzungs-Schritt) für die Umsetzung von 4.1 bis 4.4, danach Gate-Neulauf.

Verantwortlichkeiten:
- Developer: Config- und Code-Änderungen, Loader- und Gate-Tests, Story-Spec-Update, Gate-Neulauf, sprint-status und deferred-work pflegen.
- Robin (PO): Freigabe dieser Proposal, Abnahme des regenerierten Gate-Berichts.

Erfolgskriterien:
- Gate-Neulauf endet mit Kandidat b bestanden (Precision/Recall über Boden, Lizenz sauber), Coverage und ID-Wechsel als berichtete Kennzahlen im Bericht.
- `gewaehlt: b` in der Config, API startet den Voll-Lauf ohne Kandidaten-Fehler.
- Story 8.2 nicht mehr blocked, Epic 8 kann mit 8.3 weiterlaufen.
- Drei Deferred-Einträge dokumentiert.
