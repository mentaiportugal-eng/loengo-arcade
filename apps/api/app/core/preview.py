"""Tokens de pré-visualização de builds web (HMAC, curta duração).

Formato: <build_id>.<expira_epoch>.<hmac_b64url>. A chave deriva do segredo JWT com um
contexto próprio, para que um token de preview nunca sirva noutro sítio.
"""

import base64
import hashlib
import hmac
import time
import uuid

from app.core.config import Settings


def _key(settings: Settings) -> bytes:
    return hmac.new(settings.jwt_secret.encode(), b"loengo:preview:v1", hashlib.sha256).digest()


def _sign(settings: Settings, payload: str) -> str:
    mac = hmac.new(_key(settings), payload.encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(mac).rstrip(b"=").decode()


def make_preview_token(settings: Settings, build_id: uuid.UUID, now: float | None = None) -> str:
    expires = int((now or time.time()) + settings.preview_token_ttl_s)
    payload = f"{build_id}.{expires}"
    return f"{payload}.{_sign(settings, payload)}"


def verify_preview_token(
    settings: Settings, token: str, now: float | None = None
) -> uuid.UUID | None:
    try:
        build_part, expires_part, signature = token.split(".")
        build_id = uuid.UUID(build_part)
        expires = int(expires_part)
    except ValueError:
        return None
    expected = _sign(settings, f"{build_part}.{expires_part}")
    if not hmac.compare_digest(expected, signature):
        return None
    if expires < (now or time.time()):
        return None
    return build_id


def preview_url(settings: Settings, build_id: uuid.UUID, entry_path: str) -> str:
    token = make_preview_token(settings, build_id)
    return f"{settings.preview_base_url.rstrip('/')}/{token}/{entry_path}"


def split_storage_prefix(prefix: str) -> tuple[str, str]:
    """'s3://bucket/slug/build/' → ('bucket', 'slug/build/')."""
    without = prefix.removeprefix("s3://")
    bucket, _, key_prefix = without.partition("/")
    return bucket, key_prefix
