import uuid
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import PlaySession
from app.modules.playtime.service import split_by_day
from tests.factories import auth_header, create_game, register, run_db

LUANDA = ZoneInfo("Africa/Luanda")


def _play(
    api: TestClient,
    release_id: uuid.UUID,
    headers: dict[str, str] | None,
    *,
    minutes: int,
    ago_min: int = 0,
    end: bool = True,
) -> str:
    """Sessão de `minutes` minutos que terminou há `ago_min` minutos (ou ainda aberta)."""
    response = api.post(
        "/v1/sessions", json={"release_id": str(release_id), "client": "web"}, headers=headers or {}
    )
    assert response.status_code == 201, response.text
    session_id: str = response.json()["id"]
    finish = datetime.now(UTC) - timedelta(minutes=ago_min)
    start = finish - timedelta(minutes=minutes)

    async def go(s: AsyncSession) -> None:
        await s.execute(
            update(PlaySession)
            .where(PlaySession.id == uuid.UUID(session_id))
            .values(started_at=start, last_heartbeat_at=finish)
        )
        if end:
            await s.execute(
                update(PlaySession)
                .where(PlaySession.id == uuid.UUID(session_id))
                .values(ended_at=finish, end_reason="quit", duration_s=minutes * 60)
            )
        await s.commit()

    run_db(go)
    return session_id


def test_split_by_day_crosses_local_midnight() -> None:
    # 23:30 → 01:15 em Luanda (UTC+1): 30 min num dia, 75 no seguinte.
    start = datetime(2026, 12, 1, 22, 30, tzinfo=UTC)
    end = datetime(2026, 12, 2, 0, 15, tzinfo=UTC)
    totals = split_by_day([(start, end)], LUANDA, date(2026, 12, 1), date(2026, 12, 3))
    assert totals == {date(2026, 12, 1): 1800, date(2026, 12, 2): 4500, date(2026, 12, 3): 0}


def test_playtime_counts_every_game_played_like_a_console(api: TestClient) -> None:
    a = create_game("aventura", web=True)
    b = create_game("corrida", web=True)
    me = auth_header(register(api, "eu@example.ao")["access_token"])
    other = auth_header(register(api, "outro@example.ao")["access_token"])

    _play(api, a["web_release"], me, minutes=90, ago_min=60)
    _play(api, a["web_release"], me, minutes=30, ago_min=10)
    _play(api, b["web_release"], me, minutes=5, end=False)  # a jogar agora
    _play(api, a["web_release"], other, minutes=600)  # de outro jogador
    _play(api, a["web_release"], None, minutes=600)  # anónimo

    body = api.get("/v1/me/playtime", headers=me).json()
    games = {g["game"]["slug"]: g for g in body["games"]}
    # Conta mesmo sem os jogos estarem na biblioteca.
    assert [g["game"]["slug"] for g in body["games"]] == ["aventura", "corrida"]
    assert games["aventura"]["total_s"] == 120 * 60
    assert games["aventura"]["sessions"] == 2
    assert games["aventura"]["playing_now"] is False
    assert 295 <= games["corrida"]["total_s"] <= 305
    assert games["corrida"]["playing_now"] is True
    assert body["total_s"] == games["aventura"]["total_s"] + games["corrida"]["total_s"]
    assert body["days"] == 7 and len(body["daily"]) == 7
    assert body["timezone"] == "Africa/Luanda"
    assert sum(d["seconds"] for d in body["daily"]) == body["period_s"]
    assert body["period_s"] == body["total_s"]

    only_a = api.get("/v1/me/playtime", params={"game_id": str(a["game"])}, headers=me).json()
    assert [g["game"]["slug"] for g in only_a["games"]] == ["aventura"]
    assert only_a["period_s"] == 120 * 60


def test_library_playtime_survives_remove_and_readd(api: TestClient) -> None:
    ids = create_game("volta", web=True)
    me = auth_header(register(api)["access_token"])
    _play(api, ids["web_release"], me, minutes=45)  # jogado antes de estar na biblioteca
    api.put(f"/v1/library/{ids['game']}", headers=me)
    (entry,) = api.get("/v1/library", headers=me).json()
    assert entry["total_playtime_s"] == 45 * 60
    assert entry["last_played_at"] is not None

    api.delete(f"/v1/library/{ids['game']}", headers=me)
    api.put(f"/v1/library/{ids['game']}", headers=me)
    (entry,) = api.get("/v1/library", headers=me).json()
    assert entry["total_playtime_s"] == 45 * 60


def test_playtime_is_private_and_validates_timezone(api: TestClient) -> None:
    assert api.get("/v1/me/playtime").status_code == 401
    me = auth_header(register(api)["access_token"])
    assert api.get("/v1/me/playtime", params={"tz": "Marte/Base"}, headers=me).status_code == 422
    assert api.get("/v1/me/playtime", params={"tz": "../etc"}, headers=me).status_code == 422
    assert api.get("/v1/me/playtime", params={"days": 91}, headers=me).status_code == 422
    empty = api.get(
        "/v1/me/playtime", params={"tz": "Europe/Lisbon", "days": 14}, headers=me
    ).json()
    assert empty["total_s"] == 0 and empty["games"] == [] and len(empty["daily"]) == 14
