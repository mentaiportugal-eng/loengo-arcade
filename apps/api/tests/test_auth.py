from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import RefreshToken
from tests.factories import PASSWORD, auth_header, register, run_db


def _cookie(api: TestClient) -> str | None:
    return api.cookies.get("loengo_rt", domain="testserver.local") or api.cookies.get("loengo_rt")


def test_register_returns_access_token_and_httponly_cookie(api: TestClient) -> None:
    response = api.post(
        "/v1/auth/register",
        json={"email": "Ana@Example.AO", "password": PASSWORD, "display_name": "  Ana  "},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["refresh_token"] is None  # web: só em cookie
    assert body["user"]["email"] == "ana@example.ao"
    assert body["user"]["display_name"] == "Ana"
    assert body["user"]["role"] == "player"

    set_cookie = response.headers["set-cookie"].lower()
    assert "loengo_rt=" in set_cookie
    assert "httponly" in set_cookie
    assert "path=/v1/auth" in set_cookie
    assert "samesite=strict" in set_cookie

    me = api.get("/v1/me", headers=auth_header(body["access_token"]))
    assert me.status_code == 200
    assert me.json()["email"] == "ana@example.ao"


def test_register_duplicate_email_is_case_insensitive(api: TestClient) -> None:
    register(api, "dup@example.ao")
    response = api.post(
        "/v1/auth/register",
        json={"email": "DUP@example.ao", "password": PASSWORD, "display_name": "Outro"},
    )
    assert response.status_code == 409
    assert response.json()["detail"] == "email_taken"


def test_register_validates_input(api: TestClient) -> None:
    short = api.post(
        "/v1/auth/register",
        json={"email": "a@example.ao", "password": "short", "display_name": "Ana"},
    )
    bad_email = api.post(
        "/v1/auth/register",
        json={"email": "not-an-email", "password": PASSWORD, "display_name": "Ana"},
    )
    assert short.status_code == 422
    assert bad_email.status_code == 422


def test_login_rejects_wrong_password_and_unknown_email_identically(api: TestClient) -> None:
    register(api, "login@example.ao")
    wrong = api.post("/v1/auth/login", json={"email": "login@example.ao", "password": "nope-nope"})
    unknown = api.post("/v1/auth/login", json={"email": "ghost@example.ao", "password": PASSWORD})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json() == {"detail": "invalid_credentials"}


def test_desktop_login_returns_refresh_token_in_body_without_cookie(api: TestClient) -> None:
    register(api, "desk@example.ao")
    api.cookies.clear()
    response = api.post(
        "/v1/auth/login",
        json={"email": "desk@example.ao", "password": PASSWORD, "client": "desktop"},
    )
    assert response.status_code == 200
    assert response.json()["refresh_token"]
    assert "set-cookie" not in response.headers


def test_web_refresh_rotates_cookie(api: TestClient) -> None:
    register(api, "rot@example.ao")
    first = _cookie(api)
    response = api.post("/v1/auth/refresh")
    assert response.status_code == 200, response.text
    assert response.json()["access_token"]
    second = _cookie(api)
    assert first and second and first != second


def test_refresh_reuse_within_grace_is_rejected_without_logging_out(api: TestClient) -> None:
    tokens = register(api, "grace@example.ao", client="desktop")
    old = tokens["refresh_token"]
    new = api.post("/v1/auth/refresh", json={"refresh_token": old}).json()["refresh_token"]

    reuse = api.post("/v1/auth/refresh", json={"refresh_token": old})
    assert reuse.status_code == 401

    # O token novo continua válido (pedido concorrente, não roubo).
    assert api.post("/v1/auth/refresh", json={"refresh_token": new}).status_code == 200


def test_refresh_reuse_after_grace_revokes_all_tokens(api: TestClient) -> None:
    tokens = register(api, "theft@example.ao", client="desktop")
    old = tokens["refresh_token"]
    new = api.post("/v1/auth/refresh", json={"refresh_token": old}).json()["refresh_token"]

    async def age_revocation(s: AsyncSession) -> None:
        await s.execute(
            update(RefreshToken)
            .where(RefreshToken.revoked_at.is_not(None))
            .values(revoked_at=datetime.now(UTC) - timedelta(minutes=5))
        )

    run_db(age_revocation)

    assert api.post("/v1/auth/refresh", json={"refresh_token": old}).status_code == 401
    # Roubo detetado: o token legítimo mais recente também deixou de funcionar.
    assert api.post("/v1/auth/refresh", json={"refresh_token": new}).status_code == 401


def test_expired_refresh_token_is_rejected(api: TestClient) -> None:
    tokens = register(api, "exp@example.ao", client="desktop")

    async def expire(s: AsyncSession) -> None:
        await s.execute(
            update(RefreshToken).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )

    run_db(expire)
    response = api.post("/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert response.status_code == 401


def test_refresh_without_token_fails_and_clears_cookie(api: TestClient) -> None:
    api.cookies.set("loengo_rt", "garbage", path="/v1/auth")
    response = api.post("/v1/auth/refresh")
    assert response.status_code == 401
    assert response.json() == {"detail": "invalid_refresh_token"}
    assert 'loengo_rt=""' in response.headers.get("set-cookie", "")


def test_logout_revokes_refresh_token(api: TestClient) -> None:
    tokens = register(api, "out@example.ao", client="desktop")
    out = api.post("/v1/auth/logout", json={"refresh_token": tokens["refresh_token"]})
    assert out.status_code == 204
    again = api.post("/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert again.status_code == 401

    async def all_revoked(s: AsyncSession) -> bool:
        rows = await s.scalars(select(RefreshToken.revoked_at))
        return all(r is not None for r in rows)

    assert run_db(all_revoked)


def test_me_requires_valid_bearer(api: TestClient) -> None:
    assert api.get("/v1/me").status_code == 401
    assert api.get("/v1/me", headers=auth_header("not.a.jwt")).status_code == 401


def test_login_accepts_accounts_with_special_use_domains(api: TestClient) -> None:
    """Contas criadas por seed/admin (ex.: dev@loengo.local) têm de conseguir entrar."""
    from tests.factories import create_user

    create_user("dev@loengo.local")
    response = api.post("/v1/auth/login", json={"email": "Dev@Loengo.local", "password": PASSWORD})
    assert response.status_code == 200, response.text
    # O registo continua a validar o formato.
    bad = api.post(
        "/v1/auth/register",
        json={"email": "x@loengo.local", "password": PASSWORD, "display_name": "X"},
    )
    assert bad.status_code == 422
