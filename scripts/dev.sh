#!/usr/bin/env bash
# SquadVector Dev-Start: FastAPI (:8000) und Next.js (:3000) über genau ein Script.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# Werkzeuge prüfen
if ! command -v uv >/dev/null 2>&1; then
  echo "Fehler: uv ist nicht installiert. Installation: https://docs.astral.sh/uv/" >&2
  exit 1
fi
if ! command -v node >/dev/null 2>&1; then
  echo "Fehler: Node.js ist nicht installiert (benötigt wird 20.9 oder neuer)." >&2
  exit 1
fi
NODE_MAJOR="$(node -p 'process.versions.node.split(".")[0]')"
NODE_MINOR="$(node -p 'process.versions.node.split(".")[1]')"
case "${NODE_MAJOR}${NODE_MINOR}" in
  "" | *[!0-9]*)
    echo "Fehler: Node.js-Version konnte nicht ermittelt werden (gelesen: '$NODE_MAJOR.$NODE_MINOR')." >&2
    exit 1
    ;;
esac
if [ "$NODE_MAJOR" -lt 20 ] || { [ "$NODE_MAJOR" -eq 20 ] && [ "$NODE_MINOR" -lt 9 ]; }; then
  echo "Fehler: Node.js $(node --version) ist zu alt, benötigt wird 20.9 oder neuer." >&2
  exit 1
fi

# .env laden (optional, .env.example dokumentiert die Variablen)
if [ -f "$ROOT/.env" ]; then
  set -a
  # shellcheck disable=SC1091
  . "$ROOT/.env"
  set +a
fi

# .env aus Windows-Editoren kann CRLF enthalten: trailing \r entfernen
DATA_DIR="${DATA_DIR-}"
DATA_DIR="${DATA_DIR%$'\r'}"

# DATA_DIR validieren: muss auf ext4 im WSL-Home liegen, nie unter /mnt/*
DATA_DIR="${DATA_DIR:-$HOME/squadvector-data}"
# Traversal und Symlinks vor der Pruefung aufloesen
DATA_DIR="$(realpath -m "$DATA_DIR")"
case "$DATA_DIR" in
  /mnt/*)
    echo "Fehler: DATA_DIR ($DATA_DIR) liegt unter /mnt/*." >&2
    echo "Das Datenverzeichnis muss auf ext4 im WSL-Home liegen, zum Beispiel \$HOME/squadvector-data." >&2
    echo "Grund: das 9p-Dateisystem unter /mnt/* bricht SQLite-Locking." >&2
    exit 1
    ;;
esac
mkdir -p "$DATA_DIR"
export DATA_DIR
echo "DATA_DIR: $DATA_DIR"

# Seed-Import (FR-45, AD-2): fehlt active.json oder ist der Pointer kein
# JSON mit version-Feld, ruft der Hook immer seed-import — die Pipeline-CLI
# entscheidet selbst, ob unter seed/ ein gueltiger Kandidat liegt (Schema-
# und Manifest-Check, atomare Aktivierung).
ACTIVE_POINTER="$DATA_DIR/snapshots/active.json"
POINTER_OK=0
if [ -f "$ACTIVE_POINTER" ] && node -e '
  const fs = require("fs");
  const data = JSON.parse(fs.readFileSync(process.argv[1], "utf8"));
  if (typeof data.version !== "string" || !data.version.trim()) process.exit(1);
' "$ACTIVE_POINTER" 2>/dev/null; then
  POINTER_OK=1
fi
if [ "$POINTER_OK" -eq 0 ]; then
  echo "Kein aktiver Snapshot in $DATA_DIR: importiere Beispiel-Snapshot aus seed/ ..."
  if ! (cd "$ROOT" && uv run squadvector-pipeline seed-import); then
    echo "Hinweis: Seed-Import fehlgeschlagen, die App startet ohne aktiven Snapshot." >&2
    echo "Alternative: Snapshot selbst bauen mit 'uv run squadvector-pipeline build'." >&2
  fi
fi

# Nach Strg-C gibt der uvicorn-Reloader Port 8000 manchmal erst 1-2 Sekunden
# spaeter frei: bei sofortigem Neustart kurz warten statt mit "Address
# already in use" abzubrechen. Haelt nach 10 Sekunden ein fremder Prozess
# den Port, bricht der Start mit klarer Meldung ab.
if command -v ss >/dev/null 2>&1; then
  for _ in $(seq 1 20); do
    ss -ltn 2>/dev/null | grep -q ':8000 ' || break
    sleep 0.5
  done
  if ss -ltn 2>/dev/null | grep -q ':8000 '; then
    echo "Fehler: Port 8000 ist weiterhin belegt (alter Dev-Prozess?)." >&2
    echo "Belegenden Prozess finden: ss -ltnp | grep :8000" >&2
    exit 1
  fi
fi

# Beide Dev-Prozesse starten, sauberes Beenden über trap.
# kill_tree beendet den ganzen Prozessbaum (npm spawnt sh spawnt next).
API_PID=""
WEB_PID=""
kill_tree() {
  local pid="$1"
  local child
  for child in $(pgrep -P "$pid" 2>/dev/null || true); do
    kill_tree "$child"
  done
  kill -TERM "$pid" 2>/dev/null || true
}
cleanup() {
  trap - INT TERM EXIT
  if [ -n "$WEB_PID" ]; then kill_tree "$WEB_PID"; fi
  if [ -n "$API_PID" ]; then kill_tree "$API_PID"; fi
  wait 2>/dev/null || true
}
trap cleanup INT TERM EXIT

(cd "$ROOT" && exec uv run --package squadvector_api uvicorn squadvector_api.main:app --reload --host 127.0.0.1 --port 8000) &
API_PID=$!
(cd "$ROOT/web" && exec npm run dev) &
WEB_PID=$!

echo "FastAPI: http://localhost:8000  Next.js: http://localhost:3000  (Beenden mit Strg C)"

# Fail-fast: stirbt ein Prozess, wird der andere beendet und der Exit-Code
# des zuerst gestorbenen Prozesses weitergereicht.
STATUS=0
wait -n "$API_PID" "$WEB_PID" || STATUS=$?
if ! kill -0 "$API_PID" 2>/dev/null; then
  DEAD="FastAPI (Port 8000)"
else
  DEAD="Next.js (Port 3000)"
fi
echo "Fehler: der Prozess $DEAD ist beendet (Exit $STATUS), der andere Prozess wird gestoppt." >&2
cleanup
exit "$STATUS"
