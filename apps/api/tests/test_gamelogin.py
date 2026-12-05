"""Entrar com Loengo: OAuth 2.0 authorization code + PKCE e tokens para jogos alojados."""

import base64
import hashlib
import secrets
import uuid
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.db.enums import GameStatus, SessionClient, SessionEndReason, UserRole
from app.db.models import Game, PlaySession, User
from tests.factories import PASSWORD, auth_header, create_game, register, run_db

REDIRECT = "https://jogo.example.ao/callback"


def _pkce() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
    return verifier, challenge.rstrip(b"=").decode()


def _game(slug: str, redirects: list[str] | None = None, **kwargs: object) -> uuid.UUID:
    game_id = create_game(slug, web=True, **kwargs)["game"]  # type: ignore[arg-type]

    async def set_redirects(s: AsyncSession) -> None:
        await s.execute(
            update(Game)
            .where(Game.id == game_id)
            .values(login_redirect_uris=redirects or [REDIRECT])
        )

    run_db(set_redirects)
    return game_id


def _player(api: TestClient, email: str = "kamba@example.ao") -> dict[str, str]:
    return auth_header(register(api, email)["access_token"])


def _code(api: TestClient, game_id: uuid.UUID, headers: dict[str, str]) -> tuple[str, str]:
    verifier, challenge = _pkce()
    response = api.post(
        "/v1/oauth/authorize",
        json={
            "client_id": str(game_id),
            "redirect_uri": REDIRECT,
            "code_challenge": challenge,
            "state": "xyz",
        },
        headers=headers,
    )
    assert response.status_code == 200, response.text
    back = urlsplit(response.json()["redirect_to"])
    assert f"{back.scheme}://{back.netloc}{back.path}" == REDIRECT
    query = parse_qs(back.query)
    assert query["state"] == ["xyz"]
    return query["code"][0], verifier


def _exchange(api: TestClient, game_id: uuid.UUID, code: str, verifier: str, **override: str):  # type: ignore[no-untyped-def]
    form = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIRECT,
        "client_id": str(game_id),
        "code_verifier": verifier,
        **override,
    }
    return api.post("/v1/oauth/token", data=form)


def test_full_login_flow(api: TestClient) -> None:
    game_id = _game("com-login")
    headers = _player(api)

    info = api.get(
        f"/v1/oauth/clients/{game_id}", params={"redirect_uri": REDIRECT}, headers=headers
    )
    assert info.status_code == 200, info.text
    assert info.json()["game_slug"] == "com-login"
    assert info.json()["redirect_host"] == "jogo.example.ao"
    assert info.json()["granted"] is False

    code, verifier = _code(api, game_id, headers)
    token = _exchange(api, game_id, code, verifier)
    assert token.status_code == 200, token.text
    body = token.json()
    assert body["token_type"] == "Bearer"
    assert body["display_name"] == "Jogador"

    me = api.get("/v1/oauth/me", headers=auth_header(body["access_token"]))
    assert me.status_code == 200, me.text
    assert me.json() == {
        "player_id": body["player_id"],
        "display_name": "Jogador",
        "game_id": str(game_id),
    }
    # Da segunda vez, o ecrã já sabe que o jogador autorizou este jogo.
    info = api.get(
        f"/v1/oauth/clients/{game_id}", params={"redirect_uri": REDIRECT}, headers=headers
    )
    assert info.json()["granted"] is True


def test_code_is_single_use_and_bound_to_verifier_and_redirect(api: TestClient) -> None:
    game_id = _game("uso-unico", [REDIRECT, "https://jogo.example.ao/outro"])
    headers = _player(api)

    code, verifier = _code(api, game_id, headers)
    assert _exchange(api, game_id, code, _pkce()[0]).json()["detail"] == "invalid_grant"
    # Uma tentativa falhada não gasta o código; o verifier certo continua a funcionar uma vez.
    assert _exchange(api, game_id, code, verifier).status_code == 200
    assert _exchange(api, game_id, code, verifier).json()["detail"] == "invalid_grant"

    code, verifier = _code(api, game_id, headers)
    wrong_redirect = _exchange(
        api, game_id, code, verifier, redirect_uri="https://jogo.example.ao/outro"
    )
    assert wrong_redirect.status_code == 400
    other_game = _game("outro-jogo")
    assert _exchange(api, other_game, code, verifier).status_code == 400


def test_redirect_must_be_registered(api: TestClient) -> None:
    game_id = _game("redirect-exato")
    headers = _player(api)
    for uri in ("https://evil.example/callback", REDIRECT + "/", REDIRECT + "?x=1"):
        response = api.get(f"/v1/oauth/clients/{game_id}", params={"redirect_uri": uri})
        assert response.status_code == 400, uri
        _, challenge = _pkce()
        response = api.post(
            "/v1/oauth/authorize",
            json={"client_id": str(game_id), "redirect_uri": uri, "code_challenge": challenge},
            headers=headers,
        )
        assert response.json()["detail"] == "invalid_redirect_uri"


def test_drafts_are_hidden_from_players(api: TestClient) -> None:
    game_id = _game("rascunho-login", status=GameStatus.DRAFT)
    response = api.get(
        f"/v1/oauth/clients/{game_id}", params={"redirect_uri": REDIRECT}, headers=_player(api)
    )
    assert response.status_code == 404


def test_player_id_is_per_game_and_stable(api: TestClient) -> None:
    game_a, game_b = _game("jogo-a"), _game("jogo-b")
    headers = _player(api)

    def player_id(game_id: uuid.UUID) -> str:
        code, verifier = _code(api, game_id, headers)
        return str(_exchange(api, game_id, code, verifier).json()["player_id"])

    first = player_id(game_a)
    assert player_id(game_a) == first
    assert player_id(game_b) != first
    # O mesmo id chega pelo caminho dos jogos alojados no Loengo.
    hosted = api.post("/v1/oauth/game-token", json={"game_id": str(game_a)}, headers=headers)
    assert hosted.json()["player_id"] == first


def test_hosted_games_need_consent_once(api: TestClient) -> None:
    game_id = _game("alojado")
    headers = _player(api)
    url = "/v1/oauth/game-token"
    first = api.post(url, json={"game_id": str(game_id)}, headers=headers)
    assert first.status_code == 403
    assert first.json()["detail"] == "consent_required"
    assert (
        api.post(url, json={"game_id": str(game_id), "consent": True}, headers=headers).status_code
        == 200
    )
    again = api.post(url, json={"game_id": str(game_id)}, headers=headers)
    assert again.status_code == 200
    assert (
        api.get("/v1/oauth/me", headers=auth_header(again.json()["access_token"])).status_code
        == 200
    )


def test_tokens_do_not_cross_over(api: TestClient) -> None:
    game_id = _game("separado")
    player = register(api, "separado@example.ao")
    headers = auth_header(player["access_token"])
    game_token = api.post(
        "/v1/oauth/game-token", json={"game_id": str(game_id), "consent": True}, headers=headers
    ).json()["access_token"]
    # O token de jogador não serve para a API da plataforma, e vice-versa.
    assert api.get("/v1/me", headers=auth_header(game_token)).status_code == 401
    assert api.get("/v1/oauth/me", headers=headers).status_code == 401
    assert api.get("/v1/oauth/me").status_code == 401


def test_revoking_invalidates_tokens(api: TestClient) -> None:
    game_id = _game("revogar")
    headers = _player(api)
    token = api.post(
        "/v1/oauth/game-token", json={"game_id": str(game_id), "consent": True}, headers=headers
    ).json()["access_token"]
    (grant,) = api.get("/v1/oauth/grants", headers=headers).json()
    assert grant["game_slug"] == "revogar"
    assert api.delete(f"/v1/oauth/grants/{game_id}", headers=headers).status_code == 204
    assert api.get("/v1/oauth/grants", headers=headers).json() == []
    assert api.get("/v1/oauth/me", headers=auth_header(token)).status_code == 401


def test_token_and_me_accept_any_origin_without_credentials(api: TestClient) -> None:
    origin = {"Origin": "https://jogo.example.ao"}
    preflight = api.options(
        "/v1/oauth/me",
        headers={
            **origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )
    assert preflight.status_code == 204
    assert preflight.headers["access-control-allow-origin"] == "*"
    assert "access-control-allow-credentials" not in preflight.headers

    response = api.post(
        "/v1/oauth/token", data={"grant_type": "authorization_code"}, headers=origin
    )
    assert response.status_code == 400
    assert response.headers["access-control-allow-origin"] == "*"
    # As outras rotas continuam só para as origens da plataforma.
    other = api.get("/v1/games", headers=origin)
    assert "access-control-allow-origin" not in other.headers


def test_studio_sets_redirects(api: TestClient) -> None:
    game_id = create_game("estudio-login")["game"]
    owner_email = "estudio-login-owner@example.ao"

    async def set_password(s: AsyncSession) -> None:
        await s.execute(
            update(User)
            .where(User.email == owner_email)
            .values(password_hash=hash_password(PASSWORD))
        )

    run_db(set_password)
    login = api.post("/v1/auth/login", json={"email": owner_email, "password": PASSWORD})
    headers = auth_header(login.json()["access_token"])
    url = f"/v1/dev/games/{game_id}/login"

    ok = api.put(
        url,
        json={"redirect_uris": [REDIRECT, "http://localhost:3000/cb", REDIRECT]},
        headers=headers,
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["login_redirect_uris"] == [REDIRECT, "http://localhost:3000/cb"]
    for bad in ("http://jogo.example.ao/cb", "https://jogo.example.ao/cb#x", "javascript:alert(1)"):
        assert api.put(url, json={"redirect_uris": [bad]}, headers=headers).status_code == 422, bad
    # Só o dono do estúdio.
    assert api.put(url, json={"redirect_uris": [REDIRECT]}, headers=_player(api)).status_code == 404


# --- Tempo de jogo de jogos fora do Loengo ------------------------------------------------------


def _player_token(api: TestClient, game_id: uuid.UUID, email: str) -> tuple[str, dict[str, str]]:
    headers = _player(api, email)
    token = api.post(
        "/v1/oauth/game-token", json={"game_id": str(game_id), "consent": True}, headers=headers
    ).json()["access_token"]
    return token, headers


def test_studio_reports_play_session(api: TestClient) -> None:
    ids = create_game("externo-tempo", web_external_url="https://jogo.example.ao/")
    token, headers = _player_token(api, ids["game"], "tempo@example.ao")

    started = api.post("/v1/oauth/sessions", headers=auth_header(token))
    assert started.status_code == 201, started.text
    session_id = started.json()["session_id"]
    assert started.json()["heartbeat_interval_s"] > 0
    # Os sinais e o fim só precisam do id da sessão (sobrevivem ao fim do token).
    assert api.post(f"/v1/oauth/sessions/{session_id}/heartbeat").status_code == 204
    assert api.post(f"/v1/oauth/sessions/{session_id}/end").status_code == 204
    assert api.post(f"/v1/oauth/sessions/{session_id}/heartbeat").status_code == 409

    async def row(s: AsyncSession) -> PlaySession | None:
        return await s.get(PlaySession, uuid.UUID(session_id))

    play = run_db(row)
    assert play is not None
    assert play.client == SessionClient.STUDIO
    assert play.release_id == ids["web_release"]
    assert play.duration_s is not None
    # Jogou: já pode avaliar.
    assert api.get(f"/v1/games/{ids['game']}/rating", headers=headers).json()["can_rate"] is True


def test_new_studio_session_closes_the_previous_one(api: TestClient) -> None:
    game_id = _game("sessao-unica")
    token, _ = _player_token(api, game_id, "unica@example.ao")
    first = api.post("/v1/oauth/sessions", headers=auth_header(token)).json()["session_id"]
    api.post("/v1/oauth/sessions", headers=auth_header(token))
    assert api.post(f"/v1/oauth/sessions/{first}/heartbeat").status_code == 409


def test_studio_sessions_need_a_player_token(api: TestClient) -> None:
    ids = create_game("sem-token", web=True)
    headers = _player(api, "sem-token@example.ao")
    assert api.post("/v1/oauth/sessions").status_code == 401
    # O access token da plataforma não serve aqui.
    assert api.post("/v1/oauth/sessions", headers=headers).status_code == 401
    # E pelas rotas da plataforma não se abrem sessões "studio".
    response = api.post(
        "/v1/sessions", json={"release_id": str(ids["web_release"]), "client": "studio"}
    )
    assert response.status_code == 422
    # Sessões da plataforma não se tocam pelas rotas de estúdio.
    platform = api.post(
        "/v1/sessions", json={"release_id": str(ids["web_release"]), "client": "web"}
    ).json()["id"]
    assert api.post(f"/v1/oauth/sessions/{platform}/heartbeat").status_code == 404


def test_studio_session_routes_accept_any_origin(api: TestClient) -> None:
    origin = {"Origin": "https://jogo.example.ao"}
    path = f"/v1/oauth/sessions/{uuid.uuid4()}/heartbeat"
    preflight = api.options(path, headers={**origin, "Access-Control-Request-Method": "POST"})
    assert preflight.headers["access-control-allow-origin"] == "*"
    response = api.post(path, headers=origin)
    assert response.status_code == 404
    assert response.headers["access-control-allow-origin"] == "*"


def _admin(api: TestClient, email: str = "admin-login@example.ao") -> dict[str, str]:
    headers = _player(api, email)

    async def promote(s: AsyncSession) -> None:
        await s.execute(update(User).where(User.email == email).values(role=UserRole.ADMIN))

    run_db(promote)
    return headers


def test_admin_lists_games_that_use_login(api: TestClient) -> None:
    game_id = _game("lista-login")
    create_game("sem-login", web=True)
    _player_token(api, game_id, "lista@example.ao")
    player = _player(api, "curioso@example.ao")
    assert api.get("/v1/admin/game-login", headers=player).status_code == 403

    rows = api.get("/v1/admin/game-login", headers=_admin(api)).json()
    assert [r["game_slug"] for r in rows] == ["lista-login"]
    assert rows[0]["redirect_uris"] == [REDIRECT]
    assert rows[0]["players"] == 1
    assert rows[0]["suspended_at"] is None


def test_admin_suspends_and_restores_login(api: TestClient) -> None:
    game_id = _game("suspenso")
    token, headers = _player_token(api, game_id, "suspenso@example.ao")
    session_id = api.post("/v1/oauth/sessions", headers=auth_header(token)).json()["session_id"]
    code, verifier = _code(api, game_id, headers)
    admin = _admin(api)

    response = api.post(
        f"/v1/admin/games/{game_id}/login/suspend",
        json={"reason": "Tempo de jogo inflacionado"},
        headers=admin,
    )
    assert response.status_code == 200, response.text
    assert response.json()["suspended_reason"] == "Tempo de jogo inflacionado"

    # Tokens emitidos deixam de valer, a sessão aberta fecha e não há login novo.
    assert api.get("/v1/oauth/me", headers=auth_header(token)).status_code == 401
    assert api.post(f"/v1/oauth/sessions/{session_id}/heartbeat").status_code == 409
    assert api.post("/v1/oauth/sessions", headers=auth_header(token)).status_code == 401
    assert _exchange(api, game_id, code, verifier).json()["detail"] == "login_suspended"
    clients = api.get(
        f"/v1/oauth/clients/{game_id}", params={"redirect_uri": REDIRECT}, headers=headers
    )
    assert clients.json()["detail"] == "login_suspended"
    hosted = api.post(
        "/v1/oauth/game-token", json={"game_id": str(game_id), "consent": True}, headers=headers
    )
    assert hosted.json()["detail"] == "login_suspended"

    async def closed(s: AsyncSession) -> PlaySession | None:
        return await s.get(PlaySession, uuid.UUID(session_id))

    play = run_db(closed)
    assert play is not None and play.end_reason == SessionEndReason.KILLED

    # Reposto: quem já tinha autorizado entra sem perguntar outra vez.
    assert api.post(f"/v1/admin/games/{game_id}/login/restore", headers=admin).status_code == 200
    assert api.get("/v1/oauth/me", headers=auth_header(token)).status_code == 200
    again = api.post("/v1/oauth/game-token", json={"game_id": str(game_id)}, headers=headers)
    assert again.status_code == 200
    actions = [
        e["action"]
        for e in api.get(
            "/v1/admin/audit", params={"target_id": str(game_id)}, headers=admin
        ).json()
    ]
    assert actions[:2] == ["game.login_restored", "game.login_suspended"]
