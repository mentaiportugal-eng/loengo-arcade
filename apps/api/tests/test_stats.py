from fastapi.testclient import TestClient

from app.db.enums import GameStatus, UserRole
from tests.factories import auth_header, create_game, register
from tests.test_creator_flow import make_admin

ANDROID = "https://play.google.com/store/apps/details?id=ao.test.stats"


def _owner_headers(api: TestClient, game_id: str) -> dict[str, str]:
    """Transfere o estúdio do jogo de teste para um utilizador com login."""
    import asyncio  # noqa: F401

    from sqlalchemy import select, update
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.db.models import Game, Studio, User
    from tests.factories import run_db

    tokens = register(api, "owner-stats@example.ao")

    async def go(s: AsyncSession) -> None:
        user_id = await s.scalar(select(User.id).where(User.email == "owner-stats@example.ao"))
        studio_id = await s.scalar(select(Game.studio_id).where(Game.id == game_id))
        await s.execute(update(Studio).where(Studio.id == studio_id).values(owner_id=user_id))
        await s.execute(update(User).where(User.id == user_id).values(role=UserRole.DEVELOPER))

    run_db(go)
    return auth_header(tokens["access_token"])


def test_game_stats_aggregate_sessions_library_and_clicks(api: TestClient) -> None:
    ids = create_game("metricas", web=True, android_url=ANDROID, status=GameStatus.PUBLISHED)
    owner = _owner_headers(api, str(ids["game"]))

    players = [auth_header(register(api, f"p{i}@example.ao")["access_token"]) for i in range(2)]
    for headers in [*players, players[0], {}]:  # 2 jogadores (um com 2 sessões) + 1 anónimo
        sid = api.post(
            "/v1/sessions",
            json={"release_id": str(ids["web_release"]), "client": "web"},
            headers=headers,
        ).json()["id"]
        api.post(f"/v1/sessions/{sid}/end")
    api.put(f"/v1/library/{ids['game']}", headers=players[0])
    for _ in range(3):
        api.get(f"/r/{ids['android_release']}", follow_redirects=False)

    stats = api.get(f"/v1/dev/games/{ids['game']}/stats", headers=owner).json()
    assert stats["sessions"] == 4
    assert stats["players"] == 2
    assert stats["anonymous_sessions"] == 1
    assert stats["by_client"] == {"web": 4}
    assert stats["library_adds"] == 1 and stats["library_total"] == 1
    assert stats["store_clicks"] == 3
    assert stats["store_clicks_by_os"] == {"android": 3}
    assert len(stats["daily"]) == 1 and stats["daily"][0]["sessions"] == 4

    # Só o dono vê as métricas.
    stranger = auth_header(register(api, "curioso@example.ao")["access_token"])
    assert api.get(f"/v1/dev/games/{ids['game']}/stats", headers=stranger).status_code == 404
    assert api.get(f"/v1/dev/games/{ids['game']}/stats?days=0", headers=owner).status_code == 422
    _ = make_admin  # (importado para garantir que o módulo de fixtures carrega)
