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

- source_spec: `{project-root}/studie/implementation-artifacts/spec-8-2-modellwahl-tracking-lauf.md`
  summary: Off-the-shelf-COCO-Detektion trägt auf den zwei harten Zielvenues (Nacht, extreme Fisheye) nicht ausreichend. Der echte Hebel ist Fine-Tuning der Detektion auf Zielmaterial (Amateur-Panorama, verschiedene Ligen und Kameras), nicht ein freier Modelltausch oder feinere Kachelung.
  evidence: Correct-Course 2026-07-22 (sprint-change-proposal-2026-07-22.md, Issue Summary Punkt 3 und 4). 10-Venue-Sichtprüfung: 8 von 10 gut bis exzellent, 2 schwach; empirisches A/B (D-FINE-3x2, RT-DETRv2-3x2, D-FINE-5x3) kreuzt auf den harten Venues nicht in brauchbar. Ursache ist ein Trainings-Verteilungs-Bruch. Fällig, wenn die Track-Qualität auf schwierigem Material über die "eingeschränkt belastbar"-Degradation hinaus gehoben werden soll; braucht annotiertes Zielmaterial (aktuell bewusst nicht beschafft).

- source_spec: `{project-root}/studie/implementation-artifacts/spec-8-2-modellwahl-tracking-lauf.md`
  summary: Für stark verzeichnete Kameras (Fisheye, extreme Weitwinkel) bricht die Detektion an den Bildrändern ein. Ein Entzerrungs-Schritt (De-Warping vor der Detektion) ist der vorgesehene Hebel, unabhängig vom Modell.
  evidence: Correct-Course 2026-07-22 (Issue Summary Punkt 4, Venue 132831 "dunstig, hohe Fisheye": 6 Boxen/Frame gegen ~22 Spieler, Urteil schwach). Entzerrung braucht ein Kameramodell je Venue oder eine generische Schätzung; hängt fachlich an der Feldkalibrierung von Story 8.3A und sollte mit ihr zusammen entschieden werden.

- source_spec: `{project-root}/studie/implementation-artifacts/spec-8-2-modellwahl-tracking-lauf.md`
  summary: Der modellfreie Preflight (Story 8.1) erkennt schwierige Aufnahmebedingungen (Nacht, starke Verzeichnung) heute nicht als detektions-relevantes Risiko. Eine optionale detektions-basierte Frühwarnung könnte vor dem teuren Voll-Lauf anzeigen, dass die Tracks voraussichtlich nur "eingeschränkt belastbar" werden.
  evidence: Correct-Course 2026-07-22 (Recommended Approach, Deferred-Verbesserung). Die Pro-Video-Ehrlichkeit sitzt heute nach dem Lauf (Track-Abdeckung, Kalibrierungsgüte, SM-V2/UX-DR20); eine Vorab-Schätzung wäre ein Komfort-Gewinn, kein MVP-Muss. Setzt eine leichte Detektions-Probe im Preflight voraus, die dort bewusst modellfrei gehalten ist (Story 8.1, E-1) — Abwägung Nutzen gegen die gebrochene Modellfreiheit gehört in die Story-Planung.

- source_spec: `{project-root}/studie/implementation-artifacts/spec-8-5-qualitaets-kennzeichnung-und-manuelle-team-korrektur-mit-re-aggregation.md`
  summary: Team-Korrekturen eines nicht mehr aktuellen Laufs sammeln sich bei wiederholtem Neu-Lauf derselben, nicht gelöschten Analyse in cv_korrektur an. Sie werden korrekt als veraltet gezählt und nie angewendet, lassen sich aber nicht mehr löschen (loesche_cv_korrektur zielt nur auf das aktuelle lauf_utc, POST verlangt einen Track des aktuellen Laufs).
  evidence: api/src/squadvector_api/main.py post_vision_analyse_korrektur bindet setze/loesche an das aktuelle manifest.lauf_utc; _ergebnis_data zählt Alt-Zeilen nur noch in veraltete_korrekturen. delete_cv_analyse räumt jetzt kaskadierend auf, das begrenzt das Wachstum auf den Fall wiederholter Neu-Läufe ohne Löschen. Fällig, sobald ein Nutzer dieselbe Analyse oft neu laufen lässt: dann Alt-Korrekturen beim ersten neuen lauf_utc prunen oder eine explizite Aufräum-Aktion anbieten. Geringe Konsequenz, anonyme Zeilen, kein MVP-Blocker.

- source_spec: `{project-root}/studie/implementation-artifacts/spec-8-5-qualitaets-kennzeichnung-und-manuelle-team-korrektur-mit-re-aggregation.md`
  summary: Der Team-ändern-Dialog lässt das bereits zugeordnete Team erneut anklicken. Das schreibt eine No-Op-Korrektur-Zeile und kippt manuelle_korrektur auf true, sodass „Manuell korrigiert" über unveränderten Zahlen erscheint.
  evidence: web/src/app/video-analyse/[analyseId]/ergebnisansicht.tsx markiert das aktuelle Team nur visuell (variant="default"), deaktiviert den Button aber nicht; _wende_team_korrektur_an setzt manuelle allein am Recompute fest, der bei einer Selbst-Korrektur echt läuft. Selbst ausgelöst und harmlos, aber genau die „Vermerk über Roh-Zahlen"-Klasse, die das Design vermeiden will. Fix: den Button des aktuellen Teams deaktivieren oder den Write bei team == aktuelles Team überspringen. Niedrige Konsequenz.

- source_spec: `{project-root}/studie/implementation-artifacts/spec-8-5-qualitaets-kennzeichnung-und-manuelle-team-korrektur-mit-re-aggregation.md`
  summary: Zwei Verzweigungen der Re-Aggregation sind ungetestet: der Pfad, in dem eine Korrektur und eine veraltete Korrektur gleichzeitig gerendert werden (manuelle_korrektur=true und veraltete_korrekturen>0), und die Feld-Vollständigkeit der Determinismus-Identität.
  evidence: api/tests/test_vision_api.py vergleicht die Selbst-Korrektur-Identität nur auf ballbesitz/paesse/schuesse, nicht auf ball_abdeckung_anteil/schuesse_ohne_team/frames-abgeleitete Felder; kein Test seedet gleichzeitig eine aktuelle und eine Alt-lauf_utc-Korrektur. Beide Zweige existieren im Code (_ergebnis_data partitioniert nach lauf_utc). Geringe Konsequenz bei gepinnten polars/numpy-Versionen in core und pipeline, aber ein Test würde eine spätere Version-Drift zwischen Serving-Recompute und Pipeline-Artefakt früh fangen.

- source_spec: `{project-root}/studie/implementation-artifacts/spec-8-2-modellwahl-tracking-lauf.md`
  summary: Der Auswahl-Gate-Config-Loader akzeptiert unbekannte oder zurückgebliebene Keys in vision.auswahl_gate.muss_schwellen still. Ein nach der Correct-Course-Neuverankerung in muss_schwellen verbliebenes track_abdeckung oder id_wechsel_pro_spieler_10min täuscht eine weiter blockierende Schwelle vor, wird vom Loader aber nie gelesen.
  evidence: core/src/squadvector_core/vision.py:341-353 (_load_auswahl_gate) liest aus muss_schwellen nur detection_precision und detection_recall per _zahl, ohne Strict-Key-Prüfung; überzählige Keys fallen still weg. Vorbestehendes Loader-Muster, nicht durch das Delta e2d79e0 verursacht, aber durch die Umschichtung Muss->berichtet erstmals riskant. Fix: unbekannte Keys in muss_schwellen ablehnen oder die Umschichtung als Config-Kommentar direkt an muss_schwellen notieren. Code-Review 2026-07-24.

- source_spec: `{project-root}/studie/implementation-artifacts/spec-8-2-modellwahl-tracking-lauf.md`
  summary: Die neu verankerten Precision/Recall-Böden (0.60/0.55) liegen knapp unter den einzigen gemessenen Werten von Kandidat b (0.689/0.609). Das Gate ist damit ein Boden, kein vergleichender Selektor mehr, und kann praktisch nur noch failen, wenn b unter seine eigenen Messwerte regrediert.
  evidence: configs/domain.yaml:571-572, begründet nur durch Inline-Kommentar plus externes sprint-change-proposal-2026-07-22.md; kein Test belegt, dass b diese Böden auf echten Daten hält. Bewusste, PO-freigegebene Correct-Course-Entscheidung. Fällig, sobald echtes, breiteres Zielmaterial vorliegt (hängt an der bewusst nicht beschafften Annotation, siehe Fine-Tuning-Deferred): dann die Böden gegen mehrere Venues neu bewerten und das Beleg-Artefakt im Repo referenzieren. Code-Review 2026-07-24.
