# Epic 8 Context: Goalgebra Vision — verpflichtender Praktikumsstrang

<!-- Generated from planning artifacts. Regenerate with compile-epic-context if planning docs change. -->

## Goal

Goalgebra Vision macht aus einem einzelnen Spielvideo einer festen, erhöhten Weitwinkel-Kamera belastbare Spielstatistiken: Nutzer laden hoch, bekommen vor der teuren Voll-Analyse einen schnellen Eignungs-Check, verfolgen den asynchronen CV-Lauf mit Phase, Fortschritt und Abbruch und erkunden danach Distanzen, Geschwindigkeiten, Sprints, Ballbesitz, erkannte Pässe und Schüsse, Heatmaps und ein 2D-Feld-Replay. Der Kern des Epics ist Datenehrlichkeit: jede Zahl trägt ihre Qualität sichtbar mit, falsche Team-Zuordnungen sind manuell korrigierbar und rechnen deterministisch neu. Das Epic ist Gate B, vollständiger Pflichtumfang des Praktikumsstrangs und das zuerst umzusetzende Epic. Es hängt an Epics 1 und 2 plus den gemeinsamen Visualisierungsprimitiven, nie an Scout.

## Stories

- Story 8.1: Video-Upload mit Aufnahme-Anforderungen und Pre-Flight-Eignungs-Check
- Story 8.2: Modell-Wahl und Tracking-Lauf als asynchroner Job mit Fortschritt und Abbruch
- Story 8.3: Feldkalibrierung, Kamerabewegungs-Kompensation und Kennzahlen-Aggregation
- Story 8.4: CV-Ergebnisansicht mit Kennzahlen, Heatmaps und 2D-Feld-Replay
- Story 8.5: Qualitäts-Kennzeichnung und manuelle Team-Korrektur mit Re-Aggregation

## Requirements & Constraints

- Aufnahme-Anforderungen (erhöhte, feste Kamera an der Mittellinie, Weitwinkel, Vollfeld) stehen direkt am Upload. Verstöße gegen Format, Größe oder Länge blockieren den Upload vor jedem Job-Start mit verständlicher deutscher Meldung, die die verletzte Grenze und den gemessenen Wert nennt. Es entsteht dabei weder Analyse-Eintrag noch Job.
- Der Pre-Flight-Eignungs-Check läuft modellfrei über klassische Bildverarbeitung und ist damit unabhängig von der Detektionsmodell-Wahl. Unterschrittene Eignungs-Schwellen erzeugen eine Warnung mit expliziter Fortfahren-Option, die als Zustand persistiert wird. Der Voll-Lauf startet nie automatisch.
- Kein stiller Fehllauf, nirgends. Jeder gescheiterte Lauf zeigt in der Liste einen deutschen Klartext-Grund aus dem Job-Log und ist neu startbar. Abgebrochene Läufe ebenso.
- Ergebnisse sind persistiert und nach Neustart von App und API wieder aufrufbar.
- Kennzahlen je anonymem Track: Distanz, Durchschnitts- und Spitzengeschwindigkeit, Sprint-Anzahl. Je Team: Ballbesitz plus heuristisch erkannte Pässe und Schüsse, beide sichtbar als Heuristik gekennzeichnet.
- Absenz-Regel: Zeiträume ohne erkannten Ball fließen nicht in den Ballbesitz ein, der abgedeckte Anteil der Spielzeit wird als eigenes Feld ausgewiesen und nichts wird mit 0 aufgefüllt. Im Replay wird der Ball in diesen Zeiträumen ausgeblendet statt eingefroren.
- Qualitäts-Kennzeichnung: Track-Abdeckung (Anteil Videozeit mit gehaltenem Track, je Track und gesamt) und Kalibrierungsgüte (mittlerer Reprojektionsfehler in Metern) stehen direkt an den Kennzahlen. Unterhalb der konfigurierten Schwellen werden betroffene Werte sichtbar als eingeschränkt belastbar degradiert statt scheinpräzise angezeigt.
- Team-Korrektur ist deterministisch: Ergebnis ist stets eine Neu-Aggregation aus unveränderten Roh-Artefakten plus aktuellem Korrektur-Stand, Roh-Tracks werden nie überschrieben. Spielerbezogene Werte (Distanz, Geschwindigkeiten, Sprints) bleiben unverändert, nur team-bezogene Aggregate ändern sich. Korrekturen sind an den Artefakt-Stand ihres Laufs gebunden und gelten nach einem Neu-Lauf mit neuen Track-IDs als nicht anwendbar.
- Pass- und Schuss-Heuristiken werden gegen mindestens zehn annotierte Videominuten ausgewiesen, Startschwellen Pass-Präzision ≥ 0,70 und Schuss-Präzision ≥ 0,60, Recall und Stichprobengröße immer berichtet.
- Lizenz-Compliance ist blockierend: jedes CV-Modell-Artefakt referenziert im Manifest Lizenz und Trainingsdaten-Herkunft aus einer dokumentierten Allowlist (kein AGPL-lizenziertes YOLO, keine rein nicht-kommerziellen Gewichte), ein Test bricht bei fehlender Lizenz-Referenz.
- Datenschutz: CV-Tracks bleiben anonym und tragen keinerlei Verknüpfung zu player_id oder anderen kanonischen Personen-IDs.
- Gate-B-Nachweis: das versionierte Referenzvideo muss den Vollpfad bestehen, einschließlich Track-Abdeckung, Reprojektionsgrenze, persistierter Metriken, Replay, Qualitätsdarstellung sowie deterministischer Korrektur, Zurücksetzen und Neustart.

## Technical Decisions

- Modulgrenze: Vision besitzt eigene API-, Artefakt- und Report-Namespaces und liest nie fremde Artefaktverzeichnisse. Vision schreibt nie in den Forecast-Snapshot, Forecast liest nie aus Vision. Ausfälle in Vision dürfen Forecast weder blockieren noch degradieren. Pitch-, Heatmap-, Canvas- und Chart-Primitiven liegen zentral, daraus entsteht keine Scout-Abhängigkeit.
- Artefakt-Layout je Lauf: `data/cv/<analyse-id>/{input,preflight,tracks,calibration,metrics,quality,replay,manifest.json}`, einziger Schreiber ist der jeweilige CV-Job. Metadaten liegen im Nutzer-Store `data/app.db`, dessen einziger Schreiber die API ist. Den Lebenszyklus besitzt die API: Zeile vor Job-Start, beim Löschen Zeile zuerst und Verzeichnis danach, fehlende Dateien bei existierender Zeile rendern als typisierte Absenz und nie als 500er.
- Job-Modell: detachter Subprozess der Pipeline-CLI mit atomar geschriebener `data/jobs/<id>/status.json` (Zustands-Enum, Phase, Fortschritt, PID, Heartbeat) plus Klartext-Log. Die API liest nur, re-discovert nach Neustart und markiert verwaiste Jobs als fehlgeschlagen. Fortschritt per Kurz-Polling auf `GET /jobs/{id}`, kein WebSocket, kein SSE, keine Queue. Abbruch kooperativ über die Cancel-Datei mit Haltepunkten auch innerhalb langer Phasen (Frame-Batch-Grenzen). Single-Flight über `data/jobs/.vision.lock`, das Vision-Lock blockiert keinen Snapshot- oder Forecast-Refresh.
- Manifest je Analyse trägt Input-Hash, Modell- und Tracker-Versionen, Parameter, Artefakt-Stand, Qualitäts-Schwellen des Laufs sowie Lizenz und Trainingsdaten-Herkunft je Modell-Artefakt.
- Koordinaten: kanonischer Pitch-Frame 105 × 68 Meter, Ursprung unten links, match-absolut, Angriffsrichtung als eigenes Feld. Die CV-Homographie liefert genau diesen Frame.
- Dokumentierte Abweichung für die Kalibrierung: das Referenzmaterial ist ein aus zwei bis drei Kameras gestitchtes Panorama, keine Einzel-Pinhole-Aufnahme. Die Feldkalibrierung muss auf Panorama-Homographie ausgelegt sein (stückweise Homographie oder direkte Panorama-Kalibrierung).
- Modell-Wahl fällt in einem versionierten Auswahl-Gate vor Story 8.2 und nie still in der Implementierung. Blockierend sind Lizenz-Sauberkeit plus ein Worst-Case-Detektions-Boden (Precision und Recall auf dem Nacht-Referenz-Segment) aus `configs/domain.yaml`. Track-Abdeckung und ID-Wechsel sind berichtete, nicht blockierende Kennzahlen und speisen die Degradation. Der Entscheid ist gefallen: D-FINE plus OC-SORT, in der Config als `gewaehlt` hinterlegt.
- Alle justierbaren Werte (Upload-Grenzen, Preflight-Schwellen und Stichproben-Frames, Sprint-Schwelle, Qualitäts-Schwellen) leben genau einmal in `configs/domain.yaml` und fließen als `meta.parameters` über die API ans Frontend. Kein Hardcoding in Pipeline oder UI.
- Die CV-Re-Aggregation nach Team-Korrektur ist eine der genau zwei erlaubten On-Demand-Ausnahmen vom Batch-Serving-Default.
- API-Vertrag: OpenAPI ist Vertragsquelle mit generierten TypeScript-Typen, Absenz zweistufig (Panel liefert `data` oder `absence` mit festem Enum plus deutschem Erklärtext, Feld-`null` heißt unbekannt und nie 0), HTTP-Fehler als RFC-9457 problem+json, jede Response mit `meta`. Fachliche Texte kommen deutsch aus dem Backend, Zahlen- und Datumsformatierung macht ausschließlich das Frontend.
- Frontend-Datenfluss ausschließlich über TanStack-Query-Hooks. Nutzer-Store-Ressourcen keyen ohne `snapshot_id` und invalidieren per Mutation, deshalb erscheinen korrigierte Werte ohne Neustart.
- Betrieb bleibt lokal auf WSL2 ohne Docker. `data/` liegt via `DATA_DIR` auf ext4 im WSL-Home und nie auf /mnt/c. Videos und Rohtracks kommen nie ins Repo. Für CV-Bausteine ist PyTorch gesetzt.

## UX & Interaction Patterns

- Eigener vollständiger Pfad im Sidebar-Bereich „Vision", sichtbar als „Goalgebra Vision · Praktikumsstrang" ausgewiesen. Der Modul-Kopf trägt das Experimentell-Tag, die Unsicherheit tragen Konfidenz-Angaben und Heuristik-Kennzeichnung.
- Erst-Lauf-Leerzustand mit primärer Upload-Aktion und den Aufnahme-Anforderungen direkt daneben. Die Analyse-Liste zeigt je Zeile einen ehrlichen Status (Eignungs-Check läuft, wartet auf Bestätigung, läuft, abgebrochen, fehlgeschlagen mit Klartext-Grund), jeder Endzustand ist neu startbar.
- Job-Zustände und Phasenwechsel werden per aria-live angesagt, Accessibility-Floor ist WCAG AA mit voller Tastatur-Bedienbarkeit.
- Kennzahlen-Tabelle über TanStack Table headless: jede Zahl rechtsbündig in Mono mit tabular-nums, sortierbare Spaltenköpfe als Buttons mit `aria-sort`, Sortier-Wechsel angesagt. Die Sprint-Schwelle wird per Tooltip aus `meta.parameters` erklärt.
- 2D-Feld-Replay startet nie automatisch. Transportsteuerung mit Play/Pause, Scrubbing und Geschwindigkeitsstufen, tastaturbedienbar über Leertaste und Pfeiltasten. Spieler-Marker als Kreise mit zweikanaligem Team-Encoding (ein Team gefüllt accent, das andere offen mit Stroke) plus Legende, nie Team-Farben als alleiniger Träger.
- Heatmaps je Track und je Team laufen über die zentrale Chart-Schicht (D3-Scales plus Canvas), Feature-Code importiert nie d3 oder recharts direkt. Thermik helligkeitsmonoton mit Verlaufs-Legende und 1px-Konturlinie der hot-Zone, dazu aria-label und zugängliche Datentabelle.
- Fehlende Artefakte rendern als Gapbox (gestrichelte Border, zentrierte Erklärung), nie als Fehler, leere Fläche oder Nullwert. Cold-Load als Skeleton in Ziel-Geometrie ohne Layout-Sprung.
- Microcopy deutsch und nüchtern, ohne Ausrufezeichen und Emojis. Ein sichtbarer Vermerk kennzeichnet Werte, die eine manuelle Korrektur enthalten.
- Upload und Team-Korrektur sind Desktop-Arbeit und müssen mobil nur nicht brechen.

## Cross-Story Dependencies

- Reihenfolge im Epic: 8.1 legt Upload, Analyse-Lebenszyklus, Preflight und Löschpfad an. 8.2 startet den Voll-Lauf nur nach bestandenem oder bestätigtem Preflight und liefert Tracks plus Manifest. 8.3 hat zwei getrennte Abnahme-Gates, 8.3A Geometrie (Kalibrierung, Kamerakompensation, Pitch-Koordinaten, Reprojektionsgüte) und danach erst 8.3B Aggregation (physische Metriken, Ballbesitz, Pass- und Schuss-Heuristiken). 8.4 setzt auf den fertigen persistierten Kennzahlen auf und rechnet nichts nach. 8.5 liest die von 8.3 geschriebenen Qualitäts-Artefakte nur noch und vergleicht sie gegen die Config-Schwellen, ergänzt Korrektur plus Re-Aggregation und trägt das Gate-B-End-to-End-Szenario.
- Aus Epic 1 kommen Job-Infrastruktur mit Status-Dateien und Locks, Config-Loader, OpenAPI-Vertragskette, App-Shell und der Nutzer-Store samt Migrationskette.
- Aus Epic 2 kommen die Chart-Basisschicht und das kanonische Pitch-Koordinatensystem samt Spielfeld-Grafik.
- Keine Abhängigkeit zu Epic 3, Epic 4 oder Goalgebra Scout. Das Auswahl-Gate vor 8.2 ist Vorbedingung der Story und bereits entschieden.
