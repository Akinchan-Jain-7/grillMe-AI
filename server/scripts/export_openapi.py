"""Write the API's OpenAPI schema to client/openapi.json (source of the client's types).

Run from `server/` (PowerShell):  uv run python -m scripts.export_openapi
Then in `client/`:               npm run gen:api
CI regenerates both and fails if the committed files differ (API/client drift).
"""

import json
import sys
from pathlib import Path

from app.main import app

OUT = Path(__file__).resolve().parents[2] / "client" / "openapi.json"


def main() -> None:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else OUT
    schema = app.openapi()
    target.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {target}")


if __name__ == "__main__":
    main()
