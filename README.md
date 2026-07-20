# SquadVector

Fußball-Scouting-Plattform als lokales Analyse-Terminal. Drei-Stationen-Architektur: Pipeline baut versionierte Snapshots, FastAPI serviert sie, Next.js rendert. Alles läuft lokal auf WSL2, die App funktioniert offline aus dem Snapshot.

## Voraussetzungen

- WSL2 (Ubuntu) auf Windows
- uv 0.11.x (managed die Python-Version selbst, `uv python install 3.11` falls noch kein 3.11 vorhanden ist)
- Node.js 20.9 oder neuer plus npm
- ffmpeg für den Video-Upload, die API misst Format und Länge mit `ffprobe`: `sudo apt install ffmpeg`

## Setup

```bash
# 1. Python-Workspace auflösen (core, pipeline, api)
uv sync

# 2. Frontend-Abhängigkeiten
cd web && npm install && cd ..

# 3. Optional: Umgebung anpassen
cp .env.example .env
```

`DATA_DIR` ist das Datenverzeichnis der App (Snapshots, Jobs, Nutzer-Store). Es muss auf ext4 im WSL-Home liegen, nie unter `/mnt/*`, weil das 9p-Dateisystem SQLite-Locking bricht. Ohne `.env` gilt der Default `$HOME/squadvector-data`, das Start-Script legt ihn an.

## Start

```bash
scripts/dev.sh
```

Startet beide Dev-Prozesse: FastAPI auf `http://localhost:8000` und Next.js auf `http://localhost:3000`. Das Frontend spricht die API ausschließlich über den `/api/*`-Rewrite (ein Origin). Beenden mit Strg C stoppt beide Prozesse.

Ist Port 8000 lokal schon belegt, etwa durch die `transfermarkt-api` im Docker-Container, setzt `SQUADVECTOR_API_PORT` in der `.env` einen anderen Port. Rewrite und Server-seitiger Titel-Fetch ziehen automatisch nach, es gibt nur diesen einen Knopf.

## Tests

```bash
uv run --package squadvector_core pytest core/
uv run --package squadvector_pipeline pytest pipeline/
uv run --package squadvector_api pytest api/
```

## API-Vertragskette

OpenAPI ist die Vertragsquelle. Ein Befehl regeneriert Schema und TypeScript-Typen aus den Pydantic-Modellen:

```bash
cd web && npm run codegen
```

Der Web-Build (`npm run build`) prüft auf Schema-Drift und bricht ab, wenn `api/openapi.json` oder die generierten Typen nicht zum Code passen.
