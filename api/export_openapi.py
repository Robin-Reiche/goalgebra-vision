"""Statischer OpenAPI-Export aus dem FastAPI-App-Objekt, ohne laufenden Server (AD-7).

Aufruf aus dem Repo-Root:
    uv run --package squadvector_api python api/export_openapi.py [ZIELDATEI]

Default-Ziel ist api/openapi.json neben diesem Script.
"""

import json
import sys
from pathlib import Path

from squadvector_api.main import app


def main() -> None:
    if len(sys.argv) > 1:
        target = Path(sys.argv[1])
    else:
        target = Path(__file__).resolve().parent / "openapi.json"
    schema = app.openapi()
    target.write_text(
        json.dumps(schema, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"OpenAPI-Schema geschrieben: {target}")


if __name__ == "__main__":
    main()
