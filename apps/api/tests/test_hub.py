import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.db.enums import GameStatus, SessionClient
from app.db.models import Game, PlaySession
from app.db.store import Store
from tests.factories import create_game, run_db


def _sessions(game_id: uuid.UUID, release_id: uuid.UUID, count: int, *, days_ago: int = 0) -> None:
    async def go(session: Store) -> None:
        started = datetime.now(UTC) - timedelta(days=days_ago)
        for _ in range(count):
            session.add(
                PlaySession(
                    game_id=game_id,
                    release_id=release_id,
                    client=SessionClient.WEB,
                    started_at=started,
                    last_heartbeat_at=started,
                )
            )
        await session.commit()

    run_db(go)


def test_hub_trending_counts_recent_sessions_of_published_games(api: TestClient) -> None:
    quente = create_game("quente", web=True)
    morno = create_game("morno", web=True)
    antigo = create_game("antigo", web=True)
    oculto = create_game("oculto", web=True, status=GameStatus.DRAFT)
    _sessions(quente["game"], quente["web_release"], 3)
    _sessions(morno["game"], morno["web_release"], 1)
    _sessions(antigo["game"], antigo["web_release"], 9, days_ago=30)  # fora da janela
    _sessions(oculto["game"], oculto["web_release"], 9)  # não publicado

    hub = api.get("/v1/hub").json()
    assert [t["game"]["slug"] for t in hub["trending"]] == ["quente", "morno"]
    assert hub["trending"][0]["sessions"] == 3
    assert hub["trending"][0]["players"] == 0  # anónimos não contam como jogadores
    assert hub["featured"]["slug"] == "quente"
    assert hub["featured"]["studio"]["slug"] == "studio-quente"
    assert hub["window_days"] == 7


def test_hub_without_activity_features_the_newest_game(api: TestClient) -> None:
    create_game("unico", web=True)
    hub = api.get("/v1/hub").json()
    assert hub["trending"] == []
    assert hub["featured"]["slug"] == "unico"
    kinds = {(a["kind"], a["game_slug"]) for a in hub["activity"]}
    assert ("game_published", "unico") in kinds
    # O feed é só de catálogo: nenhum campo identifica jogadores.
    assert all(
        set(a) <= {"kind", "at", "game_slug", "game_title", "studio", "platform", "version"}
        for a in hub["activity"]
    )


def test_empty_hub(api: TestClient) -> None:
    assert api.get("/v1/hub").json() == {
        "featured": None,
        "latest": [],
        "trending": [],
        "activity": [],
        "window_days": 7,
    }


def test_hub_latest_lists_newest_published_first(api: TestClient) -> None:
    slugs = [f"jogo-{i}" for i in range(7)]
    ids = [create_game(slug, web=True)["game"] for slug in slugs]
    create_game("rascunho", web=True, status=GameStatus.DRAFT)

    async def stagger(session: Store) -> None:
        base = datetime(2026, 1, 1, tzinfo=UTC)
        for i, game_id in enumerate(ids):
            game = await session.get(Game, game_id)
            assert game is not None
            game.published_at = base + timedelta(days=i)
        await session.commit()

    run_db(stagger)
    latest = api.get("/v1/hub").json()["latest"]
    assert [g["slug"] for g in latest] == ["jogo-6", "jogo-5", "jogo-4", "jogo-3", "jogo-2"]


def test_studios_and_filter_by_studio(api: TestClient) -> None:
    create_game("um", web=True)
    create_game("rascunho", web=True, status=GameStatus.DRAFT)
    studios = api.get("/v1/studios").json()
    assert [s["slug"] for s in studios] == ["studio-um"]
    assert studios[0]["game_count"] == 1
    items = api.get("/v1/games", params={"studio": "studio-um"}).json()["items"]
    assert [g["slug"] for g in items] == ["um"]
    assert items[0]["studio"] == {"name": "Studio um", "slug": "studio-um", "verified": False}
