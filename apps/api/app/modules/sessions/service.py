"""Ciclo de vida das sessões de jogo: start → heartbeat* → end (ou timeout)."""

import asyncio
import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.enums import SessionEndReason
from app.db.models import LibraryEntry, PlaySession

log = logging.getLogger(__name__)


async def finish_session(
    session: AsyncSession,
    play: PlaySession,
    *,
    ended_at: datetime,
    reason: SessionEndReason,
    exit_code: int | None = None,
) -> None:
    """Fecha a sessão e acumula o tempo na biblioteca do utilizador (se o jogo lá estiver)."""
    duration = max(0, int((ended_at - play.started_at).total_seconds()))
    play.ended_at = ended_at
    play.end_reason = reason
    play.exit_code = exit_code
    play.duration_s = duration
    if play.user_id is not None:
        await session.execute(
            update(LibraryEntry)
            .where(LibraryEntry.user_id == play.user_id, LibraryEntry.game_id == play.game_id)
            .values(
                total_playtime_s=LibraryEntry.total_playtime_s + duration,
                last_played_at=ended_at,
            )
        )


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
