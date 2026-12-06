"""Jogadores distintos e partidas por jogo (página pública e estatísticas do criador)."""

from fastapi.testclient import TestClient

from tests.factories import auth_header, create_game, register


def start(api: TestClient, release_id: object, headers: dict[str, str] | None = None) -> None:
    response = api.post(
        "/v1/sessions", json={"release_id": str(release_id), "client": "web"}, headers=headers or {}
    )
    assert response.status_code == 201, response.text


def counts(api: TestClient, slug: str) -> tuple[int, int]:
    game = api.get(f"/v1/games/{slug}").json()
    return game["players"], game["plays"]


def test_sessions_count_distinct_players_and_all_plays(api: TestClient) -> None:
    ids = create_game("kianda", web=True)
    assert counts(api, "kianda") == (0, 0)
    ana = auth_header(register(api, "ana@example.ao")["access_token"])
    bruno = auth_header(register(api, "bruno@example.ao")["access_token"])
    start(api, ids["web_release"], ana)
    start(api, ids["web_release"], ana)  # a mesma pessoa outra vez
    start(api, ids["web_release"], bruno)
    start(api, ids["web_release"])  # sem conta
    assert counts(api, "kianda") == (2, 4)


def test_external_web_game_counts_clicks_and_logged_in_players(api: TestClient) -> None:
    ids = create_game("girabola", web_external_url="https://estudio.example/jogo/")
    release = ids["web_release"]
    # Clique em "Jogar": navegação sem token (anónima) e aviso da web com a sessão.
    assert api.get(f"/r/{release}", follow_redirects=False).status_code == 302
    assert api.get(f"/r/{release}", follow_redirects=False).status_code == 302
    ana = auth_header(register(api, "ana@example.ao")["access_token"])
    game_id = api.get("/v1/games/girabola").json()["id"]
    assert api.post(f"/v1/games/{game_id}/played", headers=ana).status_code == 204
    assert api.post(f"/v1/games/{game_id}/played", headers=ana).status_code == 204
    assert counts(api, "girabola") == (1, 2)

    assert api.post(f"/v1/games/{game_id}/played").status_code == 401


def test_played_is_only_for_external_web_games(api: TestClient) -> None:
    ids = create_game("so-loengo", web=True)
    assert ids
    ana = auth_header(register(api, "ana@example.ao")["access_token"])
    game_id = api.get("/v1/games/so-loengo").json()["id"]
    assert api.post(f"/v1/games/{game_id}/played", headers=ana).status_code == 404
