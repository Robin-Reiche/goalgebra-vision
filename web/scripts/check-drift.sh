#!/usr/bin/env bash
# Drift-Check (AD-7): der Web-Build bricht ab, wenn api/openapi.json oder die
# generierten TypeScript-Typen nicht mehr zu den Pydantic-Modellen passen.
# Exportiert das Schema frisch in ein Temp-Verzeichnis und vergleicht.
set -euo pipefail

WEB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ROOT_DIR="$(cd "$WEB_DIR/.." && pwd)"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

(cd "$ROOT_DIR" && uv run --package squadvector_api python api/export_openapi.py "$TMP_DIR/openapi.json" >/dev/null)

if [ ! -f "$ROOT_DIR/api/openapi.json" ]; then
  echo "api/openapi.json fehlt, npm run codegen ausführen" >&2
  exit 1
fi

if ! diff -u "$ROOT_DIR/api/openapi.json" "$TMP_DIR/openapi.json" >"$TMP_DIR/schema.diff" 2>&1; then
  echo "Schema-Drift: api/openapi.json passt nicht mehr zu den Pydantic-Modellen." >&2
  echo "Regenerieren mit: npm run codegen (in web/), dann erneut bauen." >&2
  cat "$TMP_DIR/schema.diff" >&2
  exit 1
fi

if ! TYPEGEN_OUT="$(cd "$WEB_DIR" && npx --no-install openapi-typescript "$TMP_DIR/openapi.json" -o "$TMP_DIR/types.gen.ts" 2>&1)"; then
  echo "openapi-typescript ist fehlgeschlagen:" >&2
  echo "$TYPEGEN_OUT" >&2
  exit 1
fi

if ! diff -u "$WEB_DIR/src/lib/api/types.gen.ts" "$TMP_DIR/types.gen.ts" >"$TMP_DIR/types.diff" 2>&1; then
  echo "Typ-Drift: src/lib/api/types.gen.ts ist nicht mehr aktuell." >&2
  echo "Regenerieren mit: npm run codegen (in web/), dann erneut bauen." >&2
  cat "$TMP_DIR/types.diff" >&2
  exit 1
fi

echo "Drift-Check ok: OpenAPI-Schema und generierte Typen sind aktuell."
