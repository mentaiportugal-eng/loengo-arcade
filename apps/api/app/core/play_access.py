"""Acesso assinado aos ficheiros de jogos Web PAGOS.

As builds de jogos pagos não são copiadas para o bucket público. Quem comprou recebe um URL
com um token no caminho, servido pelo serviço app.preview na origem do próprio jogo:

    https://<slug>.<PLAY_DOMAIN>/~p/<token>/<entry_path>

Os recursos relativos (game.js, sprites…) herdam o token pelo caminho, sem cookies (que em
iframes de outro site são bloqueados por vários browsers).

Token: <user_id>.<build_id>.<expira>.<hmac>, com uma chave derivada do segredo JWT e um
contexto próprio (um token de preview não serve aqui, nem o contrário). Quem tiver o URL
joga até o token expirar (LOENGO_PLAY_TOKEN_TTL_S); é o mesmo compromisso de qualquer CDN
com URLs assinados.
"""

import base64
import hashlib
import hmac
import time
import uuid
from dataclasses import dataclass

from app.core.config import Settings

PREFIX = "~p"


def _sign(settings: Settings, payload: str) -> str:
    key = hmac.new(settings.jwt_secret.encode(), b"loengo:play:v1", hashlib.sha256).digest()
    mac = hmac.new(key, payload.encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(mac).rstrip(b"=").decode()


@dataclass(frozen=True)
class PlayGrant:
    user_id: uuid.UUID
    build_id: uuid.UUID


def make_play_token(
    settings: Settings, user_id: uuid.UUID, build_id: uuid.UUID, now: float | None = None
) -> str:
    expires = int((now or time.time()) + settings.play_token_ttl_s)
    payload = f"{user_id}.{build_id}.{expires}"
    return f"{payload}.{_sign(settings, payload)}"


def verify_play_token(settings: Settings, token: str, now: float | None = None) -> PlayGrant | None:
    try:
        user_part, build_part, expires_part, signature = token.split(".")
        grant = PlayGrant(uuid.UUID(user_part), uuid.UUID(build_part))
        expires = int(expires_part)
    except ValueError:
        return None
    if not hmac.compare_digest(
        _sign(settings, f"{user_part}.{build_part}.{expires_part}"), signature
    ):
        return None
    if expires < (now or time.time()):
        return None
    return grant


def paid_play_url(
    settings: Settings, slug: str, user_id: uuid.UUID, build_id: uuid.UUID, entry_path: str
) -> str:
    base = settings.play_base_url_template.format(slug=slug).rstrip("/")
    return f"{base}/{PREFIX}/{make_play_token(settings, user_id, build_id)}/{entry_path}"
