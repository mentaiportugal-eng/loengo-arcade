"""Mudar a palavra-passe (ou defini-la numa conta só com Google)."""

from typing import Any

from fastapi.testclient import TestClient

from tests.factories import PASSWORD, auth_header, register
from tests.test_google_login import google_api, id_token, login  # noqa: F401

NEW = "uma-frase-nova-e-longa"


def change(
    api: TestClient, token: str, new: str = NEW, current: str | None = PASSWORD, **extra: str
) -> Any:
    body: dict[str, str | None] = {"current_password": current, "new_password": new, **extra}
    return api.post("/v1/auth/password", json=body, headers=auth_header(token))


def test_change_password_logs_out_other_sessions(api: TestClient) -> None:
    web = register(api, "ana@example.ao")
    desktop = api.post(
        "/v1/auth/login",
        json={"email": "ana@example.ao", "password": PASSWORD, "client": "desktop"},
    ).json()
    assert api.get("/v1/me", headers=auth_header(web["access_token"])).json()["has_password"]

    response = change(api, web["access_token"])
    assert response.status_code == 200, response.text
    assert "loengo_rt" in response.cookies  # a sessão de quem mudou continua

    old = api.post("/v1/auth/login", json={"email": "ana@example.ao", "password": PASSWORD})
    assert old.status_code == 401
    new = api.post("/v1/auth/login", json={"email": "ana@example.ao", "password": NEW})
    assert new.status_code == 200

    # O launcher (outro dispositivo) perdeu a sessão.
    refreshed = api.post("/v1/auth/refresh", json={"refresh_token": desktop["refresh_token"]})
    assert refreshed.status_code == 401


def test_wrong_or_missing_current_password_is_refused(api: TestClient) -> None:
    token = register(api, "ana@example.ao")["access_token"]
    assert change(api, token, current="errada-errada").json()["detail"] == "wrong_password"
    assert change(api, token, current=None).status_code == 403
    assert change(api, token, new="curta").status_code == 422
    still = api.post("/v1/auth/login", json={"email": "ana@example.ao", "password": PASSWORD})
    assert still.status_code == 200


def test_requires_login(api: TestClient) -> None:
    response = api.post("/v1/auth/password", json={"new_password": NEW})
    assert response.status_code == 401


def test_google_only_account_sets_a_password(google_api: TestClient) -> None:  # noqa: F811
    token = login(google_api, id_token()).json()["access_token"]
    assert google_api.get("/v1/me", headers=auth_header(token)).json()["has_password"] is False
    response = change(google_api, token, current=None)
    assert response.status_code == 200, response.text
    assert response.json()["user"]["has_password"] is True
    pw = google_api.post("/v1/auth/login", json={"email": "ana@gmail.com", "password": NEW})
    assert pw.status_code == 200
