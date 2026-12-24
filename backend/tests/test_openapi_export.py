"""docs/api/openapi.json describes the API as it is."""
from app.export_openapi import DEFAULT_PATH, openapi_text


def test_exported_openapi_is_up_to_date():
    assert DEFAULT_PATH.exists(), "Run `python -m app.export_openapi` from backend/ to create docs/api/openapi.json"
    assert DEFAULT_PATH.read_text(encoding="utf-8") == openapi_text(), (
        "docs/api/openapi.json is out of date: run `python -m app.export_openapi` from backend/"
    )
