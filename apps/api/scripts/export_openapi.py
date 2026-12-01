"""Exporta o schema OpenAPI para gerar o cliente TypeScript (packages/api-client).

Uso: uv run python -m scripts.export_openapi <ficheiro-de-saída>
"""

import json
import sys
from pathlib import Path
from typing import Any

from app.main import create_app


def render_openapi() -> str:
    schema: dict[str, Any] = create_app().openapi()
    return json.dumps(schema, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("usage: python -m scripts.export_openapi <output.json>")
    out = Path(sys.argv[1])
    out.write_text(render_openapi(), encoding="utf-8")
    print(f"OpenAPI escrito em {out}")


if __name__ == "__main__":
    main()
