"""Ciclo de vida das sessões de jogo: start → heartbeat* → end (ou timeout)."""

import asyncio
import logging
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.enums import Platform, ReleaseStatus, SessionClient, SessionEndReason
from app.db.models import PlatformRelease, PlaySession, User

log = logging.getLogger(__name__)


async def finish_session(
    session: AsyncSession,
    play: PlaySession,
    *,
    ended_at: datetime,
    reason: SessionEndReason,
    exit_code: int | None = None,
) -> None:
    """Fecha a sessão. O tempo de jogo é sempre calculado a partir das sessões (playtime)."""
    duration = max(0, int((ended_at - play.started_at).total_seconds()))
    play.ended_at = ended_at
    play.end_reason = reason
    play.exit_code = exit_code
    play.duration_s = duration


async def reap_stale_sessions(session: AsyncSession, *, timeout_s: int) -> int:
    """Fecha sessões sem heartbeat há mais de timeout_s (browser fechado, crash, rede)."""
    cutoff = datetime.now(UTC) - timedelta(seconds=timeout_s)
    stale = await session.scalars(
        select(PlaySession)
        .where(PlaySession.ended_at.is_(None), PlaySession.last_heartbeat_at < cutoff)
        .with_for_update(skip_locked=True)  # seguro com várias instâncias da API
        .limit(500)
    )
    count = 0
    for play in stale:
        await finish_session(
            session, play, ended_at=play.last_heartbeat_at, reason=SessionEndReason.TIMEOUT
        )
        count += 1
    await session.commit()
    return count


async def run_reaper(
    sessionmaker: async_sessionmaker[AsyncSession], *, timeout_s: int, every_s: int
) -> None:
    while True:
        try:
            async with sessionmaker() as session:
                closed = await reap_stale_sessions(session, timeout_s=timeout_s)
            if closed:
                log.info("closed %d stale play sessions", closed)
        except Exception:
            log.exception("session reaper failed")
        await asyncio.sleep(every_s)


def new_session_id() -> uuid.UUID:
    # O id funciona também como capability para heartbeat/end (122 bits aleatórios).
    return uuid.uuid4()


async def open_session(
    session: AsyncSession, session_id: uuid.UUID, client: SessionClient | None = None
) -> PlaySession:
    """Sessão ainda aberta (bloqueada para atualizar). Com `client`, só sessões desse tipo."""
    play = await session.scalar(
        select(PlaySession).where(PlaySession.id == session_id).with_for_update()
    )
    if play is None or (client is not None and play.client != client):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="session_not_found")
    if play.ended_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="session_ended")
    return play


async def start_studio_session(
    session: AsyncSession, user: User, game_id: uuid.UUID
) -> PlaySession | None:
    """Sessão reportada por um jogo fora do Loengo. Uma de cada vez por jogador e jogo:
    abrir outra fecha a anterior (no último sinal), para o tempo nunca contar a dobrar."""
    releases = (
        await session.scalars(
            select(PlatformRelease).where(
                PlatformRelease.game_id == game_id,
                PlatformRelease.status == ReleaseStatus.ACTIVE,
            )
        )
    ).all()
    if not releases:
        return None
    # A release web (o site do estúdio) se houver; senão, a primeira ativa.
    release = next((r for r in releases if r.platform == Platform.WEB), releases[0])
    previous = await session.scalars(
        select(PlaySession)
        .where(
            PlaySession.user_id == user.id,
            PlaySession.game_id == game_id,
            PlaySession.client == SessionClient.STUDIO,
            PlaySession.ended_at.is_(None),
        )
        .with_for_update()
    )
    for play in previous:
        await finish_session(
            session, play, ended_at=play.last_heartbeat_at, reason=SessionEndReason.QUIT
        )
    play = PlaySession(
        id=new_session_id(),
        user_id=user.id,
        game_id=game_id,
        release_id=release.id,
        build_id=release.current_build_id,
        client=SessionClient.STUDIO,
    )
    session.add(play)
    await session.flush()
    return play
