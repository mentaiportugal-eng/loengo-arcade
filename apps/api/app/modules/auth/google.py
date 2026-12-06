"""Login com Google: verificação do ID token entregue pelo botão "Sign in with Google".

O browser recebe da Google um ID token (JWT RS256) emitido para o nosso cliente OAuth. Aqui
confirma-se a assinatura com as chaves públicas da Google (em cache), o emissor, a audiência
(o nosso client id) e a validade. Não há segredos: o client id é público.
"""

from dataclasses import dataclass
from functools import lru_cache

import jwt

GOOGLE_CERTS_URL = "https://www.googleapis.com/oauth2/v3/certs"
GOOGLE_ISSUERS = ("https://accounts.google.com", "accounts.google.com")


class InvalidGoogleTokenError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class GoogleIdentity:
    sub: str
    email: str
    email_verified: bool
    name: str | None


@lru_cache
def _jwks() -> jwt.PyJWKClient:
    # Chaves em cache (a Google roda-as de dias a dias); um "kid" novo força nova leitura.
    return jwt.PyJWKClient(GOOGLE_CERTS_URL, cache_keys=True, lifespan=3600, timeout=10)


def verify_id_token(token: str, client_id: str) -> GoogleIdentity:
    """Valida o ID token (síncrono: faz I/O na primeira chamada; correr numa thread)."""
    try:
        key = _jwks().get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            key.key,
            algorithms=["RS256"],
            audience=client_id,
            issuer=GOOGLE_ISSUERS,
            options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            leeway=30,
        )
    except jwt.PyJWTError as exc:
        raise InvalidGoogleTokenError(str(exc)) from exc
    email = claims.get("email")
    if not isinstance(email, str) or not email:
        raise InvalidGoogleTokenError("token sem email")
    name = claims.get("name")
    return GoogleIdentity(
        sub=str(claims["sub"]),
        email=email,
        email_verified=claims.get("email_verified") is True,
        name=name if isinstance(name, str) else None,
    )
