import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import PlaySession
from app.modules.sessions.service import reap_stale_sessions
from tests.factories import auth_header, create_game, register, run_db

ANDROID = "https://play.google.com/store/apps/details?id=ao.test.game"


def _start(api: TestClient, release_id: uuid.UUID, headers: dict[str, str] | None = None) -> str:
    response = api.post(
        "/v1/sessions",
        json={"release_id": str(release_id), "client": "web", "os": "linux"},
        headers=headers or {},
    )
    assert response.status_code == 201, response.text
    assert response.json()["heartbeat_interval_s"] == 60
    session_id: str = response.json()["id"]
    return session_id


def _rewind_start(session_id: str, seconds: int) -> None:
    async def go(s: AsyncSession) -> None:
        past = datetime.now(UTC) - timedelta(seconds=seconds)
        await s.execute(
            update(PlaySession)
            .where(PlaySession.id == uuid.UUID(session_id))
            .values(started_at=past, last_heartbeat_at=past)
        )

    run_db(go)


def _get(session_id: str) -> PlaySession:
    async def go(s: AsyncSession) -> PlaySession:
        play = await s.get(PlaySession, uuid.UUID(session_id))
        assert play is not None
        return play

    return run_db(go)


def test_anonymous_web_session_lifecycle(api: TestClient) -> None:
    ids = create_game("sessao", web=True)
    session_id = _start(api, ids["web_release"])
    assert api.post(f"/v1/sessions/{session_id}/heartbeat").status_code == 204

    _rewind_start(session_id, 120)
    # Sem corpo nem headers: é assim que o browser fecha a sessão no pagehide.
    assert api.post(f"/v1/sessions/{session_id}/end").status_code == 204

    play = _get(session_id)
    assert play.user_id is None
    assert play.build_id == ids["web_build"]
    assert play.end_reason == "quit"
    assert play.duration_s is not None and 119 <= play.duration_s <= 125

    assert api.post(f"/v1/sessions/{session_id}/end").status_code == 409
    assert api.post(f"/v1/sessions/{session_id}/heartbeat").status_code == 409


def test_session_end_accumulates_library_playtime(api: TestClient) -> None:
    ids = create_game("tempo", web=True)
    headers = auth_header(register(api)["access_token"])
    api.put(f"/v1/library/{ids['game']}", headers=headers)

    session_id = _start(api, ids["web_release"], headers)
    _rewind_start(session_id, 300)
    api.post(f"/v1/sessions/{session_id}/end")

    (entry,) = api.get("/v1/library", headers=headers).json()
    assert 299 <= entry["total_playtime_s"] <= 305
    assert entry["last_played_at"] is not None


def test_client_must_match_release_platform(api: TestClient) -> None:
    ids = create_game("misto", web=True, android_url=ANDROID)
    for release_id, client in (
        (ids["android_release"], "web"),
        (ids["web_release"], "desktop_native"),
    ):
        response = api.post("/v1/sessions", json={"release_id": str(release_id), "client": client})
        assert response.status_code in (404, 422)
    assert (
        api.post(
            "/v1/sessions",
            json={"release_id": str(ids["web_release"]), "client": "desktop_webview"},
        ).status_code
        == 201
    )


def test_unknown_session_and_release(api: TestClient) -> None:
    assert api.post(f"/v1/sessions/{uuid.uuid4()}/heartbeat").status_code == 404
    response = api.post("/v1/sessions", json={"release_id": str(uuid.uuid4()), "client": "web"})
    assert response.status_code == 404


def test_reaper_closes_stale_sessions(api: TestClient) -> None:
    ids = create_game("abandonado", web=True)
    stale = _start(api, ids["web_release"])
    fresh = _start(api, ids["web_release"])
    _rewind_start(stale, 600)

    async def reap(s: AsyncSession) -> int:
        return await reap_stale_sessions(s, timeout_s=180)

    assert run_db(reap) == 1
    closed = _get(stale)
    assert closed.end_reason == "timeout"
    assert closed.duration_s == 0  # termina no último heartbeat (== início, neste teste)
    assert _get(fresh).ended_at is None
