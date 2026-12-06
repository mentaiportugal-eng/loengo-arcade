"""Login com Google: ID tokens assinados por uma chave de teste no lugar das da Google."""

import time
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.modules.auth import google
from tests.factories import PASSWORD, auth_header, create_user

CLIENT_ID = "1234-test.apps.googleusercontent.com"
_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class _FakeJwks:
    def get_signing_key_from_jwt(self, token: str) -> Any:
        return SimpleNamespace(key=_KEY.public_key())


def id_token(**overrides: Any) -> str:
    now = int(time.time())
    claims: dict[str, Any] = {
        "iss": "https://accounts.google.com",
        "aud": CLIENT_ID,
        "sub": "google-sub-1",
        "email": "Ana@Gmail.com",
        "email_verified": True,
        "name": "Ana Silva",
        "iat": now,
        "exp": now + 3600,
    }
    claims.update(overrides)
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, _KEY, algorithm="RS256")


@pytest.fixture
def google_api(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    settings = get_settings().model_copy(update={"google_client_id": CLIENT_ID})
    api.app.dependency_overrides[get_settings] = lambda: settings  # type: ignore[attr-defined]
    monkeypatch.setattr(google, "_jwks", lambda: _FakeJwks())
    yield api
    api.app.dependency_overrides.pop(get_settings, None)  # type: ignore[attr-defined]


def login(api: TestClient, token: str, client: str = "web") -> Any:
    return api.post("/v1/auth/google", json={"credential": token, "client": client})


def test_first_google_login_creates_account_without_password(google_api: TestClient) -> None:
    response = login(google_api, id_token())
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["user"]["email"] == "ana@gmail.com"
    assert body["user"]["display_name"] == "Ana Silva"
    assert "loengo_rt" in response.cookies

    me = google_api.get("/v1/me", headers=auth_header(body["access_token"]))
    assert me.status_code == 200

    # Sem palavra-passe: o login por email/palavra-passe nunca entra nesta conta.
    pw = google_api.post("/v1/auth/login", json={"email": "ana@gmail.com", "password": PASSWORD})
    assert pw.status_code == 401

    again = login(google_api, id_token(email="ana.nova@gmail.com"))
    assert again.status_code == 200  # mesmo "sub", mesmo utilizador, email mudou na Google
    assert again.json()["user"]["id"] == body["user"]["id"]


def test_google_login_links_existing_account_by_verified_email(google_api: TestClient) -> None:
    user_id = create_user("ana@gmail.com")
    response = login(google_api, id_token())
    assert response.status_code == 200, response.text
    assert response.json()["user"]["id"] == str(user_id)
    # A palavra-passe continua a funcionar.
    pw = google_api.post("/v1/auth/login", json={"email": "ana@gmail.com", "password": PASSWORD})
    assert pw.status_code == 200


def test_unverified_google_email_does_not_link_or_create(google_api: TestClient) -> None:
    create_user("ana@gmail.com")
    response = login(google_api, id_token(email_verified=False))
    assert response.status_code == 401
    assert response.json()["detail"] == "google_email_unverified"


def test_email_linked_to_another_google_account_is_refused(google_api: TestClient) -> None:
    assert login(google_api, id_token()).status_code == 201
    response = login(google_api, id_token(sub="google-sub-2"))
    assert response.status_code == 409
    assert response.json()["detail"] == "google_account_mismatch"


@pytest.mark.parametrize(
    "overrides",
    [
        {"aud": "outro-cliente.apps.googleusercontent.com"},
        {"iss": "https://evil.example"},
        {"exp": int(time.time()) - 3600},
        {"email": None},
    ],
)
def test_invalid_google_tokens_are_rejected(
    google_api: TestClient, overrides: dict[str, Any]
) -> None:
    response = login(google_api, id_token(**overrides))
    assert response.status_code == 401
    assert response.json()["detail"] == "invalid_google_token"


def test_token_signed_by_another_key_is_rejected(google_api: TestClient) -> None:
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    forged = jwt.encode(
        jwt.decode(id_token(), options={"verify_signature": False}), other, algorithm="RS256"
    )
    assert login(google_api, forged).status_code == 401


def test_desktop_client_gets_refresh_token_in_body(google_api: TestClient) -> None:
    body = login(google_api, id_token(), client="desktop").json()
    assert body["refresh_token"]


def test_google_login_is_disabled_without_client_id(api: TestClient) -> None:
    response = login(api, id_token())
    assert response.status_code == 404
    assert response.json()["detail"] == "google_login_disabled"
