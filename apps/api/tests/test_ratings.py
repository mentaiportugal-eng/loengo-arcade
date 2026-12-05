import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.db.models import User
from tests.factories import PASSWORD, auth_header, create_game, register, run_db


def _played(api: TestClient, release_id: uuid.UUID, headers: dict[str, str]) -> None:
    response = api.post(
        "/v1/sessions", json={"release_id": str(release_id), "client": "web"}, headers=headers
    )
    assert response.status_code == 201, response.text


def _player(api: TestClient, email: str) -> dict[str, str]:
    return auth_header(register(api, email)["access_token"])


def test_requires_auth(api: TestClient) -> None:
    ids = create_game("anonimo", web=True)
    assert api.get(f"/v1/games/{ids['game']}/rating").status_code == 401
    assert api.put(f"/v1/games/{ids['game']}/rating", json={"score": 5}).status_code == 401


def test_only_players_who_played_can_rate(api: TestClient) -> None:
    ids = create_game("so-quem-jogou", web=True)
    headers = _player(api, "kamba@example.ao")
    url = f"/v1/games/{ids['game']}/rating"

    mine = api.get(url, headers=headers).json()
    assert mine == {
        "summary": {"count": 0, "average": None},
        "score": None,
        "can_rate": False,
        "reason": "not_played",
    }
    response = api.put(url, json={"score": 4}, headers=headers)
    assert response.status_code == 403
    assert response.json()["detail"] == "not_played"

    _played(api, ids["web_release"], headers)
    assert api.get(url, headers=headers).json()["can_rate"] is True
    body = api.put(url, json={"score": 4}, headers=headers).json()
    assert body["score"] == 4
    assert body["summary"] == {"count": 1, "average": None}  # poucas avaliações: sem média


def test_change_and_remove_keep_totals_in_sync(api: TestClient) -> None:
    ids = create_game("totais", web=True)
    url = f"/v1/games/{ids['game']}/rating"
    players = [_player(api, f"p{i}@example.ao") for i in range(3)]
    for headers, score in zip(players, (5, 4, 2), strict=True):
        _played(api, ids["web_release"], headers)
        api.put(url, json={"score": score}, headers=headers)

    assert api.get(url, headers=players[0]).json()["summary"] == {"count": 3, "average": 3.7}

    # Alterar a nota não conta duas vezes; repetir é idempotente.
    api.put(url, json={"score": 3}, headers=players[2])
    api.put(url, json={"score": 3}, headers=players[2])
    assert api.get(url, headers=players[0]).json()["summary"] == {"count": 3, "average": 4.0}

    # O catálogo e a página do jogo mostram o mesmo resumo.
    detail = api.get("/v1/games/totais").json()
    assert detail["rating"] == {"count": 3, "average": 4.0}
    summary = next(g for g in api.get("/v1/games").json()["items"] if g["slug"] == "totais")
    assert summary["rating"] == {"count": 3, "average": 4.0}

    body = api.delete(url, headers=players[0]).json()
    assert body["score"] is None
    assert body["summary"] == {"count": 2, "average": None}
    # Apagar o que não existe não mexe nos totais.
    assert api.delete(url, headers=players[0]).json()["summary"]["count"] == 2


def test_score_must_be_between_1_and_5(api: TestClient) -> None:
    ids = create_game("limites", web=True)
    headers = _player(api, "limites@example.ao")
    _played(api, ids["web_release"], headers)
    url = f"/v1/games/{ids['game']}/rating"
    for score in (0, 6, 3.5, "5"):
        assert api.put(url, json={"score": score}, headers=headers).status_code == 422


def test_studio_cannot_rate_own_game(api: TestClient) -> None:
    ids = create_game("meu-jogo", web=True)
    owner_email = "meu-jogo-owner@example.ao"

    async def set_password(s: AsyncSession) -> None:
        await s.execute(
            update(User)
            .where(User.email == owner_email)
            .values(password_hash=hash_password(PASSWORD))
        )

    run_db(set_password)
    login = api.post("/v1/auth/login", json={"email": owner_email, "password": PASSWORD})
    assert login.status_code == 200, login.text
    headers = auth_header(login.json()["access_token"])
    _played(api, ids["web_release"], headers)
    url = f"/v1/games/{ids['game']}/rating"
    assert api.get(url, headers=headers).json()["reason"] == "own_game"
    response = api.put(url, json={"score": 5}, headers=headers)
    assert response.status_code == 403
    assert response.json()["detail"] == "own_game"


@pytest.mark.parametrize(
    "where",
    [
        {"android_url": "https://play.google.com/store/apps/details?id=x"},
        {"web_external_url": "https://www.exemplo.ao/"},  # web no site do estúdio
    ],
)
def test_games_played_outside_need_library_instead_of_a_session(
    api: TestClient, where: dict[str, str]
) -> None:
    ids = create_game("so-loja", **where)  # type: ignore[arg-type]
    headers = _player(api, "loja@example.ao")
    url = f"/v1/games/{ids['game']}/rating"
    assert api.get(url, headers=headers).json()["reason"] == "not_played"
    assert api.put(f"/v1/library/{ids['game']}", headers=headers).status_code == 204
    assert api.put(url, json={"score": 5}, headers=headers).status_code == 200


def test_unknown_or_unpublished_game(api: TestClient) -> None:
    headers = _player(api, "x@example.ao")
    assert api.get(f"/v1/games/{uuid.uuid4()}/rating", headers=headers).status_code == 404
