"""Export the deterministic FastAPI OpenAPI v3 schema to `docs/openapi.json`."""

from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import create_app  # noqa: E402


def export_openapi(output_path: Path | None = None) -> Path:
    target = output_path or (REPO_ROOT / "docs" / "openapi.json")
    target.parent.mkdir(parents=True, exist_ok=True)

    app = create_app()
    schema = app.openapi()
    formatted = json.dumps(schema, indent=2, sort_keys=True) + "\n"
    target.write_text(formatted, encoding="utf-8", newline="\n")
    return target


if __name__ == "__main__":
    written = export_openapi()
    print(f"Wrote OpenAPI schema to {written}")
