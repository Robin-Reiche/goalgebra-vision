# Rubric-Review — Update-Gate Runde 2 (2026-07-11)

**Reviewer:** Rubric-Walker (Good-Spine-Checkliste)
**Gegenstand:** ARCHITECTURE-SPINE.md nach Einarbeitung zweier PO-Entscheide vom 2026-07-11: FR-35-Neufassung (manuell kuratierte Kandidatenliste) und Lizenz-Kippung (privates Repo, Beispiel-Snapshot als ungefilterter Voll-Build).
**Scope:** Nur die zwei Änderungsbündel und ihre Konsistenz mit dem Rest des Spine und den Quell-Dokumenten (PRD §4.7, FR-49, NFR-7, Nicht-Ziele). Der unveränderte Rest ist doppelt gereviewt, dort nur Regressions-Prüfung.

**Verdict: pass mit Fixes.** Beide Bündel sind sauber eingearbeitet, keine harten Widersprüche. Vier mittlere Befunde betreffen Durchsetzbarkeits-Lücken, die die Änderungen neu aufgerissen haben, zwei kleine sind Nacharbeiten.

---

## Prüfung (a): Kandidatenliste über AD-4, AD-5, AD-8, Capability-Map

**AD-4 (Nutzer-Store):** konsistent. Kandidatenlisten sind explizit als Nutzer-Store-Zeilen genannt, Referenzen laufen über kanonische IDs (AD-3), Persistenz über Neustarts ist abgedeckt. Das PRD-Wort "lokal gespeichert" (FR-32, FR-35) meint die lokale Maschine, nicht localStorage. Der Spine stellt das mit "Frontend-localStorage nur für reine Präsentation" korrekt klar.

**AD-5 (keine dritte Ausnahme):** konsistent und explizit. Ausnahme 1 ist sauber auf Fit-Score (FR-33) und Transfererfolgs-Prognose (FR-34) geschrumpft, die Kandidatenliste ist ausdrücklich "keine dritte Ausnahme und kein Modell", die API-Query nach Profil-Eingaben (Positionsbedarf, Budget) ohne Score-Sortierung und ohne Ranking deckt sich wörtlich mit der PRD-Neufassung (§4.7 FR-35, entschieden 2026-07-11). Dass FR-35 in den AD-5-Binds bleibt, ist richtig: die Rule trifft eine explizite Aussage über FR-35. Die PRD-Konsequenz "Der Fit-Score je Kandidat darf angezeigt werden" bleibt über Ausnahme 1 gedeckt.

**Keine Altlasten:** Der Spine enthält keinen Rest-Verweis auf "sortierte Kandidatenliste", "Ranking" oder eine Verfügbarkeits-Heuristik.

**AD-8 (Hybrid-Query-Key): Befund M1.** Die explizite Prüffrage, ob der Key (snapshot_id, Profil-Änderungsstand) noch passt, wenn die Liste kuratiert statt gerechnet ist: teilweise. Beide Key-Komponenten bleiben richtig (Snapshot liefert Spieler-Anzeige-Daten, Fit-Score-Anzeige und die Werte für den Budget-Filter, das Profil liefert die Filter-Eingaben). Neu ist aber eine dritte Änderungsquelle, die es bei der gerechneten Liste nicht gab: die Listen-Mitgliedschaft selbst. "Zur Kandidatenliste hinzufügen" (und Entfernen) ändert weder snapshot_id noch Profil-Änderungsstand. Die Mutation-Invalidation ist in der Taxonomie nur für reine Nutzer-Store-Ressourcen ausgesprochen, für Hybrid-Ressourcen nicht. Wie geschrieben kann ein Frontend regelkonform eine stale Liste zeigen, nachdem der Scout einen Spieler aufgenommen hat.
**Fix:** Hybrid-Regel um einen Halbsatz ergänzen, etwa "Hybrid-Ressourcen invalidieren zusätzlich per Mutation ihrer Nutzer-Store-Anteile", oder den Key für die Kandidatenliste um einen Listen-Änderungsstand erweitern.

**Capability-Map (Zeile Transfer-Fit FR-32 bis 35):** konsistent. "api On-Demand + Nutzer-Store" deckt beide Hälften (FR-33/34 on demand, FR-32/35 Nutzer-Store), "AD-5 (Ausnahme 1)" liest sich nach der Neufassung korrekt als FR-33/34, AD-4 ist für FR-32/35 gelistet.

**ER-Diagramm: Befund L2.** CANDIDATE_LIST hängt nur an CLUB_PROFILE. Nach der Neufassung ist die manuelle Spieler-Referenz der Kern der Liste, die Beziehung PLAYER zu CANDIDATE_LIST fehlt im Diagramm.
**Fix:** `PLAYER ||--o{ CANDIDATE_LIST : "manuell aufgenommen"` ergänzen.

## Prüfung (b): Lizenz-Kippung

**Kein Rest-Verweis auf den Lizenz-Filter als Invariante.** Vollständig geprüft: AD-2 (Voll-Build ohne Lizenz-Filter, Quellen-Filter-Profil als Build-Fähigkeit mit deferred Einsatz), Konvention Attribution & Redistribution (Lizenz-Grenze erst bei Public-Stellung oder Weitergabe), Daten-Ownership, Structural-Seed-Kommentar und die zwei Deferred-Zeilen erzählen dieselbe Geschichte. Der verbleibende Lizenz-Verweis in AD-11 (Trainingsdaten-Lineage im Manifest) ist Herkunfts-Dokumentation, keine Distributions-Invariante, und bleibt korrekt.

**NFR-7-Kollision:** keine. NFR-7 regelt Scraping-Volumen, Request-Budgets, Attribution und News-Volltexte, nicht die Speicherung im privaten Repo. Die Spine-Stellen zu NFR-7 (Konvention Quell-Zugriff, Attribution) bleiben unberührt gültig. Das PRD-Nicht-Ziel "keine Datenweitergabe ohne Rechtsklärung" ist über die Weitergabe-Klausel abgebildet, siehe aber M2.

**Befund M2: Weitergabe-Begriff vs. FR-49-Zweck.** Die Lizenz-Grenze greift laut Spine "erst bei Public-Stellung oder Weitergabe". Der Zweck des Beispiel-Snapshots ist aber FR-49: ein Gutachter kommt per Checkout zu einer laufenden App. Gutachter-Zugriff auf das private Repo samt Voll-Build mit gescrapten Sofascore-, WhoScored- und FBref-Beständen ist plausibel eine Weitergabe, der Spine entscheidet das nicht. Die Deferred-Wiedervorlage "Public- oder Hosting-Entscheidung" feuert für die Projektabgabe nicht, obwohl die Abgabe ein terminiertes Ereignis innerhalb der 4-Wochen-Timebox ist. Zwei Units können divergieren: die Showcase-Unit baut auf den beiliegenden Voll-Build, die Build-Unit versteht das Repo als strikt privat.
**Fix:** PO-Entscheid einholen, ob Abgabe- und Gutachter-Zugriff als Weitergabe gilt. Ergebnis in die Attribution-Konvention schreiben und die Wiedervorlage der Quellen-Filter-Zeile auf "vor Abgabe oder Gutachter-Zugriff" vorziehen.

**Befund M3: Beispiel-Snapshot-Identifikation.** Als regulärer Voll-Build entsteht der Beispiel-Snapshot jetzt in der normalen Snapshot-Sequenz (`<laufnr>_<datum>/`). AD-2 verlangt "aktive und Beispiel-Snapshot sind nie löschbar" und Daten-Ownership eine Repo-Kopie genau dieses Snapshots, aber kein Mechanismus zeichnet eine Version als Beispiel-Snapshot aus. Ohne Kennzeichnung ist die Lösch-Schutz-Rule nicht durchsetzbar und die Repo-Kopie nicht eindeutig bestimmt.
**Fix:** Kennzeichnung festlegen, etwa Manifest-Flag oder eine Pointer-Datei analog `active.json`, Schreiber ist die Pipeline-CLI.

**Befund M4: predictions/-Repo-Kopie ohne Besitzer und Trigger.** Daten-Ownership erklärt den Prognose-Ledger als "über die Repo-Kopie gesichert", nennt aber weder wer noch wann DATA_DIR nach Repo synct. Die Ein-Schreiber-Tabelle regelt nur den lebenden Bestand, die Repo-Kopie hat keinen benannten Schreiber, und Commits passieren im Projekt nur auf explizite Anweisung. Für einen nicht wiederbeschaffbaren, mit jedem Build-Freeze wachsenden Bestand ist eine Backup-Garantie ohne definierten Sync-Schritt nicht durchsetzbar. Der News-Bestand hat ehrlicherweise "braucht einen eigenen Backup-Pfad", predictions/ behauptet Sicherung.
**Fix:** Sync-Schritt benennen (etwa ein Pipeline-CLI-Befehl nach Build-Freeze, der Commit selbst bleibt manuell) oder die Formulierung auf denselben ehrlichen Stand wie beim News-Archiv bringen.

**Ein-Schreiber-Regel und DATA_DIR-Split:** ansonsten vereinbar. Der lebende Ledger bleibt exklusiv beim Build-Freeze-Schritt in DATA_DIR (ext4), das Repo liegt auf /mnt/c und hält nur Kopien, die Trennung ist explizit. Die API liest Prognosen weiterhin nur als ml-Projektionen aus dem Snapshot, kein zweiter Leser oder Schreiber am Ledger-Root entsteht durch die Repo-Kopie.

**Befund L5: Deferred-Kurations-Zeile vs. AD-2-Voll-Build.** Die Zeile hält "Teilmengen-Kriterien, Zielgröße" offen, während AD-2 den Repo-Snapshot als Voll-Build fixiert und die Tests-Konvention ihn als kanonische pytest-Fixture setzt. Bis zum ersten Build ist unklar, ob eine spätere Größen-Kuration den Voll-Build-Satz in AD-2 und die Fixture-Größe kippen würde. Zwei Units könnten divergieren: eine committet den Voll-Build, eine plant die Teilmenge als Fixture.
**Fix:** In der Deferred-Zeile klarstellen: Voll-Build ist der Default, eine Kuration wäre reine Größen-Entscheidung ohne Lizenz-Semantik und würde AD-2 und die Fixture-Konvention per Amendment ändern.

## Prüfung (c): Quickstart-Pfad (FR-49)

Konsistent beschrieben. Structural Seed: "Checkout, Beispiel-Snapshot liegt bei, Start-Script, unter 15 Minuten" passt zu AD-2 (Voll-Build liegt als Repo-Kopie bei) und zur PRD-Konsequenz (frischer Checkout plus dokumentierte Schritte, unter 15 Minuten). Der Quickstart braucht die predictions/-Repo-Kopie nicht, weil die Prognose-Tabellen als read-only-Projektionen im Snapshot-ml liegen (AD-5). Dass der Seed-Schritt Repo-Kopie nach DATA_DIR nicht ausbuchstabiert ist, bestand schon vor dieser Runde (Beispiel-Snapshot-Kopie war bereits Mechanismus), keine Regression, das Start-Script ist der natürliche Ort. Einzige echte Quickstart-Wirkung der Kippung ist die Snapshot-Größe, die über die Deferred-Kurations-Zeile (Zielgröße, Wiedervorlage erster Snapshot-Build) abgedeckt ist.

## Good-Spine-Checkliste

- **Echte Divergenzpunkte fixiert:** ja. Die zwei neuralgischen Punkte dieser Runde (ist FR-35 ein Modell, was liegt im Repo) sind eindeutig entschieden und an allen Stellen gleichlautend.
- **Jede AD-Rule durchsetzbar:** mit den Fixes M1, M3 und M4. AD-8 lässt für die kuratierte Liste eine Invalidation-Lücke, AD-2-Löschschutz und die Backup-Aussage der Daten-Ownership brauchen benannte Mechanismen.
- **Deferred lässt keine zwei Units divergieren:** bis auf M2 (Weitergabe-Begriff vor Abgabe ungeklärt) und L5 (Voll-Build vs. Teilmengen-Option). Die neue Quellen-Filter-Profil-Zeile selbst ist sauber: Fähigkeit definiert, Einsatz deferred, bis zum Trigger benutzt sie niemand.
- **Jede Dimension entschieden, deferred oder offene Frage:** ja, keine unadressierte Dimension gefunden.

## Regressions-Prüfung unveränderter Teile

Keine Regressionen gefunden. Paradigma, AD-1, AD-3, AD-6, AD-7, AD-9 bis AD-12, Stack und die nicht angefassten Konventionen sind von beiden Bündeln unberührt und intern weiter stimmig. Die AD-5-Umformung (Ausnahmen-Nummerierung 1 und 2) hat die CV-Re-Aggregation und die Capability-Map-Verweise "AD-5 (Ausnahme 2)" nicht verschoben.

## Befund-Liste

| Nr. | Schwere | Befund |
| --- | --- | --- |
| M1 | medium | AD-8: Hybrid-Key (snapshot_id, Profil-Änderungsstand) deckt Listen-Mutationen der kuratierten Kandidatenliste nicht ab, Mutation-Invalidation für Hybrid-Ressourcen fehlt. |
| M2 | medium | Lizenz-Grenze "erst bei Weitergabe" kollidiert latent mit dem FR-49-Zweck (Gutachter-Zugriff aufs Repo samt Voll-Build), Wiedervorlage-Anker feuert vor der Abgabe nicht. |
| M3 | medium | Kein Mechanismus zeichnet eine Snapshot-Version als Beispiel-Snapshot aus, AD-2-Löschschutz und Repo-Kopie-Auswahl sind so nicht durchsetzbar. |
| M4 | medium | predictions/-Repo-Kopie hat keinen benannten Schreiber und keinen Sync-Trigger, die Backup-Behauptung ist nicht durchsetzbar. |
| L5 | low | Deferred-Kurations-Zeile (Teilmenge) steht in Spannung zu AD-2 (Voll-Build) und zur Fixture-Konvention, Default und Amendment-Pfad klarstellen. |
| L6 | low | ER-Diagramm: Beziehung PLAYER zu CANDIDATE_LIST fehlt nach der Neufassung. |

**Gesamtergebnis: pass mit Fixes.** Kein Befund stellt die zwei PO-Entscheide in Frage, alle sechs sind Nachschärfungen der Einarbeitung.
