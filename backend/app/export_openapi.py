"""Write the API description (OpenAPI 3) to docs/api/openapi.json.

Run from the backend folder after changing an endpoint:  python -m app.export_openapi
A test (tests/test_openapi_export.py) fails while the file is out of date.
Open the file in https://editor.swagger.io, or see the same thing live at http://localhost:8000/docs.
"""
import json
import sys
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "docs" / "api" / "openapi.json"


def openapi_text() -> str:
    from .main import create_app

    return json.dumps(create_app().openapi(), indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(openapi_text(), encoding="utf-8")
    print(f"Wrote {path}")
