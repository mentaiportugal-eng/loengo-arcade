"""Entrar no launcher pelo browser: código de uso único da web, trocado com PKCE (S256)."""

import base64
import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient

from app.db.models import LauncherAuthCode
from app.db.store import Store
from tests.factories import auth_header, register, run_db


def pkce() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode()).digest()
    return verifier, base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def web_code(api: TestClient, challenge: str, email: str = "ana@example.ao") -> str:
    token = register(api, email)["access_token"]
    response = api.post(
        "/v1/auth/launcher/code", json={"code_challenge": challenge}, headers=auth_header(token)
    )
    assert response.status_code == 200, response.text
    return str(response.json()["code"])


def test_start_redirects_to_the_web_page(api: TestClient) -> None:
    _, challenge = pkce()
    response = api.get(
        "/v1/auth/launcher/start",
        params={"code_challenge": challenge, "port": 43123, "state": "s" * 20},
        follow_redirects=False,
    )
    assert response.status_code == 302
    location = urlsplit(response.headers["location"])
    assert location.path == "/launcher-login"
    assert parse_qs(location.query) == {
        "code_challenge": [challenge],
        "port": ["43123"],
        "state": ["s" * 20],
    }
    bad = api.get(
        "/v1/auth/launcher/start",
        params={"code_challenge": challenge, "port": 80, "state": "s" * 20},
        follow_redirects=False,
    )
    assert bad.status_code == 422


def test_code_is_exchanged_once_with_the_verifier(api: TestClient) -> None:
    verifier, challenge = pkce()
    code = web_code(api, challenge)

    wrong = api.post("/v1/auth/launcher/token", json={"code": code, "code_verifier": pkce()[0]})
    assert wrong.status_code == 400
    assert wrong.json()["detail"] == "invalid_code"

    # Um verificador errado não queima o código (pode ser um atacante a tentar adivinhar).
    ok = api.post(
        "/v1/auth/launcher/token",
        json={"code": code, "code_verifier": verifier, "device_name": "Loengo @ pc"},
    )
    assert ok.status_code == 200, ok.text
    body = ok.json()
    assert body["user"]["email"] == "ana@example.ao"
    assert body["refresh_token"]  # o launcher guarda-o no keychain
    me = api.get("/v1/me", headers=auth_header(body["access_token"]))
    assert me.status_code == 200

    again = api.post("/v1/auth/launcher/token", json={"code": code, "code_verifier": verifier})
    assert again.status_code == 400


def test_expired_code_and_auth_required(api: TestClient) -> None:
    verifier, challenge = pkce()
    assert api.post("/v1/auth/launcher/code", json={"code_challenge": challenge}).status_code == 401
    code = web_code(api, challenge)

    async def expire(s: Store) -> None:
        grant = await s.query(LauncherAuthCode).first()
        assert grant is not None
        grant.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await s.commit()

    run_db(expire)
    expired = api.post("/v1/auth/launcher/token", json={"code": code, "code_verifier": verifier})
    assert expired.status_code == 400
