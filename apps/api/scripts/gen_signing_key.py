"""Gera a chave Ed25519 de DESENVOLVIMENTO que assina manifestos de builds Desktop.

- Chave privada → infra/keys/manifest-signing-dev.pem (0600, ignorada pelo git)
- Chave pública → apps/desktop/.env.local (MAIN_VITE_TRUSTED_MANIFEST_KEYS), lida pelo
  electron-vite no build do launcher. Sem chave confiável, o launcher recusa instalar.

Uso: uv run python -m scripts.gen_signing_key [--force]
"""

import argparse
import json
import sys

from app.core.config import REPO_ROOT, get_settings
from app.core.signing import generate_private_key_pem, load_private_key, public_key_b64

DESKTOP_ENV = REPO_ROOT / "apps" / "desktop" / ".env.local"
ENV_VAR = "MAIN_VITE_TRUSTED_MANIFEST_KEYS"


def write_desktop_env(key_id: str, public_b64: str) -> None:
    lines = DESKTOP_ENV.read_text().splitlines() if DESKTOP_ENV.exists() else []
    lines = [line for line in lines if not line.startswith(f"{ENV_VAR}=")]
    lines.append(f"{ENV_VAR}={json.dumps({key_id: public_b64}, separators=(',', ':'))}")
    DESKTOP_ENV.write_text("\n".join(lines) + "\n")


def ensure_dev_signing_key(*, force: bool = False) -> str:
    """Cria a chave se não existir e sincroniza a pública no launcher. Devolve a pública."""
    settings = get_settings()
    path = settings.manifest_signing_key_path
    if force and path.exists():
        path.unlink()
    key = load_private_key(path) if path.exists() else generate_private_key_pem(path)
    public = public_key_b64(key)
    write_desktop_env(settings.manifest_signing_key_id, public)
    return public


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="substituir a chave existente")
    args = parser.parse_args()
    if get_settings().env == "prod":
        sys.exit("refusing to generate keys with ANHARA_ENV=prod (use a KMS/secret manager)")
    public = ensure_dev_signing_key(force=args.force)
    print(f"key_id={get_settings().manifest_signing_key_id} public={public}")
    print(f"launcher config written to {DESKTOP_ENV}")


if __name__ == "__main__":
    main()
