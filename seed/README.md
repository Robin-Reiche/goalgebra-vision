# seed/ — Repo-Kopie des Beispiel-Snapshots

Versionierte Kopie des per `example.json` markierten Beispiel-Snapshots
(AD-2, Konvention Daten-Ownership). Nie Build- oder Lese-Quelle zur
Laufzeit: bei leerem `DATA_DIR` importiert `scripts/dev.sh` die Kopie über
`squadvector-pipeline seed-import` (Gate: Schema- und Manifest-Check),
aktiviert wird atomar durch die Pipeline.

## Enthaltener Snapshot

- Version: `0004_20260712`
- Herkunft: regulärer Voll-Build ohne Lizenz-Filter aus dem inventarisierten
  Roh-Bestand (ClubElo- und ESPN-Inventur, Befunde der Sofascore- und
  Transfermarkt-Verprobungen), markiert per `mark-example`. Trägt den
  DQ-Bericht des Gates (`meta.dq_findings`, `meta.dq_scope`, Manifest-Gate
  `bestanden`).
- Globaler Stichtag (UTC): 2026-07-12T01:12:12+00:00
- Schema-Version: 1
- Erstellt am: 2026-07-12

Aktualisieren: neuen Voll-Build fahren, `squadvector-pipeline mark-example
<version>` ausführen und das Snapshot-Verzeichnis aus
`$DATA_DIR/snapshots/` hierher kopieren (alte Kopie ersetzen). Im leeren
`models/` liegt ein `.gitkeep`, damit der Ordner git-trackbar bleibt — beim
Ersetzen wieder anlegen.
