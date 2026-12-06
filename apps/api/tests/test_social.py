"""Seguir estúdios, géneros favoritos e avisos quando sai um jogo novo."""

import uuid
from typing import Any

from fastapi.testclient import TestClient

from app.db.enums import GameStatus, UserRole
from app.db.models import Game, Notification, Studio, StudioFollow, User
from app.db.store import Store
from tests.factories import PASSWORD, auth_header, create_game, create_user, register, run_db


def player(api: TestClient, email: str) -> dict[str, str]:
    return auth_header(register(api, email)["access_token"])


def admin_headers(api: TestClient) -> dict[str, str]:
    create_user("admin@example.ao", role=UserRole.ADMIN)
    body = api.post("/v1/auth/login", json={"email": "admin@example.ao", "password": PASSWORD})
    return auth_header(body.json()["access_token"])


def game_in_review(slug: str, genres: list[str]) -> uuid.UUID:
    game_id = create_game(slug, status=GameStatus.IN_REVIEW)["game"]

    async def go(s: Store) -> None:
        game = await s.get(Game, game_id)
        assert game is not None
        game.genres = genres

    run_db(go)
    return game_id


def approve(api: TestClient, admin: dict[str, str], game_id: uuid.UUID) -> None:
    response = api.post(
        f"/v1/admin/games/{game_id}/review", json={"decision": "approve"}, headers=admin
    )
    assert response.status_code == 200, response.text


def notifications(api: TestClient, headers: dict[str, str]) -> Any:
    response = api.get("/v1/me/notifications", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def test_followers_and_genre_fans_are_notified_once(api: TestClient) -> None:
    admin = admin_headers(api)
    game_id = game_in_review("kianda-run", ["Futebol", "Arcade"])

    fan = player(api, "fa@example.ao")  # segue o estúdio
    assert api.put("/v1/studios/studio-kianda-run/follow", headers=fan).status_code == 204
    assert api.put("/v1/studios/studio-kianda-run/follow", headers=fan).status_code == 204
    following = api.get("/v1/me/following", headers=fan).json()
    assert [s["slug"] for s in following] == ["studio-kianda-run"]

    genre_fan = player(api, "bola@example.ao")  # gosta de futebol (e segue o estúdio)
    prefs = api.put(
        "/v1/me/preferences", json={"favorite_genres": [" futebol ", "Puzzle"]}, headers=genre_fan
    )
    assert prefs.json() == {"favorite_genres": ["futebol", "puzzle"]}
    api.put("/v1/studios/studio-kianda-run/follow", headers=genre_fan)

    other = player(api, "outro@example.ao")  # nem segue nem gosta do género
    api.put("/v1/me/preferences", json={"favorite_genres": ["corridas"]}, headers=other)

    approve(api, admin, game_id)

    mine = notifications(api, fan)
    assert mine["unread"] == 1
    (item,) = mine["items"]
    assert item["game_slug"] == "kianda-run"
    assert item["studio_slug"] == "studio-kianda-run"
    assert item["reasons"] == ["studio"]
    assert item["read"] is False

    both = notifications(api, genre_fan)["items"]
    assert sorted(both[0]["reasons"]) == ["genre", "studio"]  # um só aviso, duas razões
    assert notifications(api, other) == {"items": [], "unread": 0}


def test_mark_read_and_unfollow(api: TestClient) -> None:
    admin = admin_headers(api)
    first = game_in_review("jogo-um", ["puzzle"])
    second = game_in_review("jogo-dois", ["puzzle"])
    fan = player(api, "fa@example.ao")
    api.put("/v1/me/preferences", json={"favorite_genres": ["puzzle"]}, headers=fan)
    approve(api, admin, first)
    approve(api, admin, second)

    items = notifications(api, fan)["items"]
    assert [i["game_slug"] for i in items] == ["jogo-dois", "jogo-um"]  # mais recente primeiro

    one = api.post("/v1/me/notifications/read", json={"ids": [items[0]["id"]]}, headers=fan)
    assert one.status_code == 204
    assert notifications(api, fan)["unread"] == 1
    api.post("/v1/me/notifications/read", json={}, headers=fan)
    assert notifications(api, fan)["unread"] == 0

    # Outro utilizador não marca avisos alheios.
    intruder = player(api, "intruso@example.ao")
    assert (
        api.post(
            "/v1/me/notifications/read", json={"ids": [items[0]["id"]]}, headers=intruder
        ).status_code
        == 204
    )

    assert api.delete("/v1/studios/studio-jogo-um/follow", headers=fan).status_code == 204
    assert api.put("/v1/studios/nao-existe/follow", headers=fan).status_code == 404


def test_studio_team_is_not_notified_and_republish_does_not_repeat(api: TestClient) -> None:
    admin = admin_headers(api)
    game_id = game_in_review("jogo-equipa", ["arcade"])
    fan = player(api, "fa@example.ao")
    api.put("/v1/me/preferences", json={"favorite_genres": ["arcade"]}, headers=fan)

    # O dono do estúdio segue o próprio estúdio e gosta de arcade: mesmo assim não é avisado.
    async def owner_follows(s: Store) -> None:
        game = await s.get(Game, game_id)
        assert game is not None
        studio = await s.get(Studio, game.studio_id)
        assert studio is not None
        s.add(StudioFollow(user_id=studio.owner_id, studio_id=studio.id))
        owner = await s.get(User, studio.owner_id)
        assert owner is not None
        owner.favorite_genres = ["arcade"]

    run_db(owner_follows)

    approve(api, admin, game_id)
    assert notifications(api, fan)["unread"] == 1

    async def owner_notifications(s: Store) -> int:
        return await s.query(Notification).eq(game_id=game_id).count()

    assert run_db(owner_notifications) == 1  # só o fã

    # Volta a revisão e é aprovado outra vez: já tinha data de publicação, sem novo aviso.
    async def back_to_review(s: Store) -> None:
        game = await s.get(Game, game_id)
        assert game is not None
        game.status = GameStatus.IN_REVIEW

    run_db(back_to_review)
    approve(api, admin, game_id)
    assert notifications(api, fan)["unread"] == 1


def test_genres_list_and_auth(api: TestClient) -> None:
    create_game("g-um")
    response = api.get("/v1/genres")
    assert response.status_code == 200
    assert api.get("/v1/me/notifications").status_code == 401
    assert api.put("/v1/studios/studio-g-um/follow").status_code == 401
