"""Assinatura Ed25519 de manifestos de builds Desktop.

Formato transportado (packages/core/src/manifest.ts → SignedManifestSchema):
    {"manifest": base64(bytes), "sig": base64(ed25519(bytes)), "key_id": "..."}
onde `bytes` é o JSON canónico do manifesto (chaves ordenadas, sem espaços, UTF-8).
O launcher verifica a assinatura sobre esses bytes EXATOS antes de fazer parse.
"""

import base64
import json
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from app.core.config import Settings, get_settings


class SigningKeyMissingError(RuntimeError):
    pass


def canonical_json(data: Any) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


@dataclass(frozen=True, slots=True)
class SignedManifest:
    manifest: str  # base64 do JSON canónico
    sig: str  # base64 da assinatura
    key_id: str


@dataclass(frozen=True, slots=True)
class ManifestSigner:
    key_id: str
    private_key: Ed25519PrivateKey

    def sign(self, manifest: dict[str, Any]) -> SignedManifest:
        payload = canonical_json(manifest)
        return SignedManifest(
            manifest=base64.b64encode(payload).decode(),
            sig=base64.b64encode(self.private_key.sign(payload)).decode(),
            key_id=self.key_id,
        )


def envelope(manifest: dict[str, Any], sig: str, key_id: str) -> SignedManifest:
    """Reconstrói o envelope a partir do manifesto guardado (JSONB) e da assinatura."""
    return SignedManifest(
        manifest=base64.b64encode(canonical_json(manifest)).decode(),
        sig=sig,
        key_id=key_id,
    )


def public_key_b64(key: Ed25519PrivateKey | Ed25519PublicKey) -> str:
    """Chave pública Ed25519 crua (32 bytes) em base64 — o formato que o launcher embute."""
    public = key.public_key() if isinstance(key, Ed25519PrivateKey) else key
    raw = public.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64encode(raw).decode()


def generate_private_key_pem(path: Path) -> Ed25519PrivateKey:
    key = Ed25519PrivateKey.generate()
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(pem)
    return key


def load_private_key_pem(
    pem: bytes, source: str = "LOENGO_MANIFEST_SIGNING_KEY"
) -> Ed25519PrivateKey:
    key = serialization.load_pem_private_key(pem, password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise SigningKeyMissingError(f"{source} is not an Ed25519 private key")
    return key


def load_private_key(path: Path) -> Ed25519PrivateKey:
    if not path.is_file():
        raise SigningKeyMissingError(
            f"manifest signing key not found at {path}. "
            "Run: uv run python -m scripts.gen_signing_key"
        )
    key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise SigningKeyMissingError(f"{path} is not an Ed25519 private key")
    return key


def signer_from_settings(settings: Settings) -> ManifestSigner:
    return ManifestSigner(
        key_id=settings.manifest_signing_key_id,
        private_key=(
            load_private_key_pem(settings.manifest_signing_key.get_secret_value().encode())
            if settings.manifest_signing_key
            else load_private_key(settings.manifest_signing_key_path)
        ),
    )


@lru_cache
def get_signer() -> ManifestSigner:
    return signer_from_settings(get_settings())
