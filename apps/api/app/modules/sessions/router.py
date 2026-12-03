"""Endpoints de sessões de jogo.

heartbeat/end não exigem Authorization: o id da sessão (UUIDv4, não adivinhável) é a
capability. Isto permite fechar a sessão com `fetch(..., {keepalive: true})` sem corpo nem
headers no `pagehide`, que é um pedido CORS simples (sem preflight).
"""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Body, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import AppSettings, DbSession, OptionalUser
from app.core.ratelimit import limit
from app.db.enums import (
    GameStatus,
    OperatingSystem,
    Platform,
    ReleaseStatus,
    SessionClient,
    SessionEndReason,
)
from app.db.models import Game, PlatformRelease, PlaySession
from app.modules.sessions.service import finish_session, new_session_id

router = APIRouter(prefix="/v1/sessions", tags=["sessions"])

# Que tipo de release cada cliente pode abrir.
_CLIENT_PLATFORM = {
    SessionClient.WEB: Platform.WEB,
    SessionClient.DESKTOP_WEBVIEW: Platform.WEB,
    SessionClient.DESKTOP_NATIVE: Platform.DESKTOP,
}


class SessionStartIn(BaseModel):
    release_id: uuid.UUID
    client: SessionClient
    client_version: Annotated[str, Field(max_length=32)] | None = None
    os: OperatingSystem | None = None


class SessionStartOut(BaseModel):
    id: uuid.UUID
    heartbeat_interval_s: int


class SessionEndIn(BaseModel):
    reason: SessionEndReason = SessionEndReason.QUIT
    exit_code: int | None = None


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    operation_id="startSession",
    responses={404: {"description": "release_not_found"}, 422: {"description": "client_mismatch"}},
    dependencies=[Depends(limit("session_start_ip", 120, 60))],
)
async def start_session(
    body: SessionStartIn, session: DbSession, settings: AppSettings, user: OptionalUser
) -> SessionStartOut:
    release = await session.scalar(
        select(PlatformRelease)
        .join(Game, Game.id == PlatformRelease.game_id)
        .where(
            PlatformRelease.id == body.release_id,
            PlatformRelease.status == ReleaseStatus.ACTIVE,
            Game.status == GameStatus.PUBLISHED,
        )
    )
    if release is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="release_not_found")
    if _CLIENT_PLATFORM[body.client] != release.platform:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="client_mismatch")

    play = PlaySession(
        id=new_session_id(),
        user_id=user.id if user else None,
        game_id=release.game_id,
        release_id=release.id,
        build_id=release.current_build_id,
        client=body.client,
        client_version=body.client_version,
        os=body.os,
    )
    session.add(play)
    await session.commit()
    return SessionStartOut(id=play.id, heartbeat_interval_s=settings.session_heartbeat_interval_s)


async def _open_session(session: DbSession, session_id: uuid.UUID) -> PlaySession:
    play = await session.scalar(
        select(PlaySession).where(PlaySession.id == session_id).with_for_update()
    )
    if play is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="session_not_found")
    if play.ended_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="session_ended")
    return play


@router.post(
    "/{session_id}/heartbeat",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="heartbeatSession",
    responses={404: {"description": "session_not_found"}, 409: {"description": "session_ended"}},
)
async def heartbeat(session_id: uuid.UUID, session: DbSession) -> Response:
    play = await _open_session(session, session_id)
    play.last_heartbeat_at = datetime.now(UTC)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{session_id}/end",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="endSession",
    responses={404: {"description": "session_not_found"}, 409: {"description": "session_ended"}},
)
async def end_session(
    session_id: uuid.UUID,
    session: DbSession,
    body: Annotated[SessionEndIn | None, Body()] = None,
) -> Response:
    play = await _open_session(session, session_id)
    data = body or SessionEndIn()
    await finish_session(
        session, play, ended_at=datetime.now(UTC), reason=data.reason, exit_code=data.exit_code
    )
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
