from pathlib import Path

from scripts.export_openapi import render_openapi

CLIENT_SCHEMA = Path(__file__).resolve().parents[3] / "packages" / "api-client" / "openapi.json"


def test_committed_openapi_is_up_to_date() -> None:
    """O cliente TS é gerado a partir de packages/api-client/openapi.json.

    Se este teste falhar: `pnpm gen:api` na raiz do monorepo.
    """
    assert CLIENT_SCHEMA.read_text(encoding="utf-8") == render_openapi()
