# seed/ — Repo-Kopie des Beispiel-Snapshots

## Warum hier keine Datenbank liegt

`squadvector.duckdb` ist nicht versioniert. Der Beispiel-Snapshot ist ein
Voll-Build ohne Lizenz-Filter und trägt damit Bestände, die nicht
weitergegeben werden dürfen: Sofascore- und ESPN-Abrufe sowie rund 8.000 real
benannte Spieler mit Staatsangehörigkeit und Marktwert. Die Lizenz-Grenze
dafür steht in `ARCHITECTURE-SPINE.md` unter „Attribution & Redistribution",
das dort vorgesehene Quellen-Filter-Profil ist deferred und nie gebaut worden.

Wer das Repo klont, baut sich die Kopie deshalb selbst (Abschnitt
*Aktualisieren* unten) oder startet ohne Snapshot: `scripts/dev.sh` fängt die
fehlende Kopie ab, und `api/tests/test_seed_integration.py` überspringt sich
dann, statt rot zu laufen.

## Rolle im Projekt

Versionierte Kopie des per `example.json` markierten Beispiel-Snapshots
(AD-2, Konvention Daten-Ownership). Nie Build- oder Lese-Quelle zur
Laufzeit: bei leerem `DATA_DIR` importiert `scripts/dev.sh` die Kopie über
`squadvector-pipeline seed-import` (Gate: Schema- und Manifest-Check),
aktiviert wird atomar durch die Pipeline. Zusätzlich ist die Kopie die
kanonische Test-Fixture der Integrationstests
(`api/tests/test_seed_integration.py`, Story 2.6).

## Enthaltener Snapshot

- Version: `0028_20260712`
- Herkunft: regulärer Voll-Build ohne Lizenz-Filter mit Beispiel-Fixierung
  (`squadvector-pipeline build --beispiel`, Story 2.6) aus dem
  inventarisierten Roh-Bestand, markiert per `mark-example`. Trägt den
  DQ-Bericht des Gates (`meta.dq_findings`, `meta.dq_scope`, Manifest-Gate
  `bestanden`) und den Fixierungs-Ausweis (`beispiel_fixierung` im
  Manifest).
- Beispiel-Fixierung (Belegtag 2026-05-09, Europe/Berlin, vier
  Wettbewerbe): Spiel 4634535 (VfL Wolfsburg – Bayern München) live in
  Minute 63 der 2. Halbzeit mit Zwischenstand 0:1, Spiel 4646011
  (Atlético de Madrid – Celta de Vigo) anstehend; alle übrigen Spiele
  beendet. Kuratiert in `configs/beispiel_fixierung.yaml`.
- Globaler Stichtag (UTC): 2026-07-12T18:05:41+00:00
- Schema-Version: 1
- Erstellt am: 2026-07-12
- Gewollte Diskrepanz: `cutoff_utc` ist der reale Build-Stichtag, die
  Fixierung dagegen eine kuratierte Demo-Überlagerung vom 09.05. — der
  Belegtag ist bewusst kein Datenstand des Stichtags (Ausweis im Manifest
  unter `beispiel_fixierung.hinweis`).

Aktualisieren: neuen Voll-Build mit Fixierung fahren
(`squadvector-pipeline build --beispiel`), `squadvector-pipeline
mark-example <version>` ausführen und das Snapshot-Verzeichnis aus
`$DATA_DIR/snapshots/` hierher kopieren (alte Kopie ersetzen, nur
`manifest.json`, `squadvector.duckdb` und `models/`). Im leeren `models/`
liegt ein `.gitkeep`, damit der Ordner git-trackbar bleibt — beim Ersetzen
wieder anlegen. Die Kopie bleibt lokal: `manifest.json` und `models/` sind
versioniert, `squadvector.duckdb` deckt `.gitignore` ab.
