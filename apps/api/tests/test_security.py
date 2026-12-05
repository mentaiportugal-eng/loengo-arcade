import base64
import json
import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.config import Settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)

SETTINGS = Settings(env="test", jwt_secret="x" * 48)


def test_password_hash_roundtrip() -> None:
    hashed = hash_password("palavra-passe-longa")
    assert hashed.startswith("$argon2id$")
    assert verify_password(hashed, "palavra-passe-longa")
    assert not verify_password(hashed, "errada-errada")
    assert not verify_password(None, "palavra-passe-longa")
    assert not verify_password("not-a-hash", "x")


def test_access_token_roundtrip() -> None:
    user_id = uuid.uuid4()
    claims = decode_access_token(SETTINGS, create_access_token(SETTINGS, user_id, "player"))
    assert claims is not None
    assert claims.user_id == user_id
    assert claims.role == "player"


def _forge(payload: dict[str, object], key: str = "x" * 48, alg: str = "HS256") -> str:
    return jwt.encode(payload, key, algorithm=alg)


def _base_payload(**overrides: object) -> dict[str, object]:
    now = datetime.now(UTC)
    payload: dict[str, object] = {
        "sub": str(uuid.uuid4()),
        "role": "admin",
        "typ": "access",
        "iss": SETTINGS.jwt_issuer,
        "aud": SETTINGS.jwt_audience,
        "iat": now,
        "exp": now + timedelta(minutes=5),
    }
    payload.update(overrides)
    return payload


@pytest.mark.parametrize(
    "token",
    [
        _forge(_base_payload(), key="y" * 48),  # chave errada
        _forge(_base_payload(exp=datetime.now(UTC) - timedelta(seconds=1))),  # expirado
        _forge(_base_payload(aud="other")),
        _forge(_base_payload(iss="other")),
        _forge(_base_payload(typ="refresh")),
        _forge({k: v for k, v in _base_payload().items() if k != "exp"}),  # sem exp
    ],
)
def test_rejects_invalid_tokens(token: str) -> None:
    assert decode_access_token(SETTINGS, token) is None


def test_rejects_alg_none() -> None:
    def b64(data: dict[str, object]) -> str:
        raw = json.dumps(data, default=lambda d: int(d.timestamp())).encode()
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()

    token = f"{b64({'alg': 'none', 'typ': 'JWT'})}.{b64(_base_payload())}."
    assert decode_access_token(SETTINGS, token) is None


def test_prod_requires_strong_secret_and_secure_cookie() -> None:
    with pytest.raises(ValueError, match="JWT_SECRET"):
        Settings(env="prod", refresh_cookie_secure=True)
    with pytest.raises(ValueError, match="COOKIE_SECURE"):
        Settings(env="prod", jwt_secret="z" * 48, refresh_cookie_secure=False)
    Settings(env="prod", jwt_secret="z" * 48, refresh_cookie_secure=True)


def test_payments_default_to_simulated_in_dev_and_disabled_in_prod() -> None:
    assert Settings(env="dev").payments_provider == "simulated"
    prod = Settings(env="prod", jwt_secret="z" * 48, refresh_cookie_secure=True)
    assert prod.payments_provider == "disabled"
    with pytest.raises(ValueError, match="simulated"):
        Settings(
            env="prod",
            jwt_secret="z" * 48,
            refresh_cookie_secure=True,
            payments_provider="simulated",
        )
    with pytest.raises(ValueError, match="PROXYPAY"):
        Settings(
            env="prod",
            jwt_secret="z" * 48,
            refresh_cookie_secure=True,
            payments_provider="proxypay",
        )


def test_empty_payment_env_vars_count_as_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    # O compose de produção passa "${VAR:-}" vazio quando os pagamentos não estão configurados.
    monkeypatch.setenv("LOENGO_PAYMENTS_PROVIDER", "")
    monkeypatch.setenv("LOENGO_PROXYPAY_API_KEY", "")
    monkeypatch.setenv("LOENGO_PROXYPAY_POS_ID", "")
    prod = Settings(env="prod", jwt_secret="z" * 48, refresh_cookie_secure=True)
    assert prod.payments_provider == "disabled"
    assert prod.proxypay_pos_id is None
