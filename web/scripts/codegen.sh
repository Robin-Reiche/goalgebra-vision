#!/usr/bin/env bash
# Codegen-Kette (AD-7): genau ein Befehl regeneriert OpenAPI-Schema und
# TypeScript-Typen aus den Pydantic-Modellen. Aufruf: npm run codegen (in web/).
set -euo pipefail

WEB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ROOT_DIR="$(cd "$WEB_DIR/.." && pwd)"

(cd "$ROOT_DIR" && uv run --package squadvector_api python api/export_openapi.py)
(cd "$WEB_DIR" && npx --no-install openapi-typescript "$ROOT_DIR/api/openapi.json" -o src/lib/api/types.gen.ts)
