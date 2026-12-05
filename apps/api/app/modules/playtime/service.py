"""Tempo de jogo por jogador, calculado a partir das sessões (única fonte de verdade).

Como numa consola: conta o tempo com o jogo aberto, em qualquer cliente (browser, janela do
launcher, jogo nativo). Sessões abertas contam até ao último heartbeat; sessões que o reaper
fecha por timeout terminam no último heartbeat, por isso um crash não infla o tempo.
"""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, Integer, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import PlaySession

DEFAULT_TZ = "Africa/Luanda"


def _seconds() -> ColumnElement[int]:
    """Duração de uma sessão: a registada no fecho, ou até ao último heartbeat se ainda aberta."""
    open_s = func.extract("epoch", PlaySession.last_heartbeat_at - PlaySession.started_at)
    return func.greatest(func.coalesce(PlaySession.duration_s, cast(open_s, Integer)), 0)


def _last_seen() -> ColumnElement[datetime]:
    return func.coalesce(PlaySession.ended_at, PlaySession.last_heartbeat_at)


@dataclass(frozen=True)
class GameStat:
    total_s: int
    sessions: int
    first_played_at: datetime
    last_played_at: datetime
    playing_now: bool


async def per_game(
    session: AsyncSession, user_id: uuid.UUID, game_ids: Iterable[uuid.UUID] | None = None
) -> dict[uuid.UUID, GameStat]:
    stmt = (
        select(
            PlaySession.game_id,
            func.sum(_seconds()).label("total"),
            func.count().label("sessions"),
            func.min(PlaySession.started_at).label("first"),
            func.max(_last_seen()).label("last"),
            func.bool_or(PlaySession.ended_at.is_(None)).label("open"),
        )
        .where(PlaySession.user_id == user_id)
        .group_by(PlaySession.game_id)
    )
    if game_ids is not None:
        stmt = stmt.where(PlaySession.game_id.in_(list(game_ids)))
    rows = await session.execute(stmt)
    return {
        r.game_id: GameStat(
            total_s=int(r.total or 0),
            sessions=r.sessions,
            first_played_at=r.first,
            last_played_at=r.last,
            playing_now=bool(r.open),
        )
        for r in rows
    }


def split_by_day(
    intervals: Iterable[tuple[datetime, datetime]], tz: ZoneInfo, first_day: date, last_day: date
) -> dict[date, int]:
    """Reparte intervalos pelos dias locais (uma sessão que passa a meia-noite conta nos dois)."""
    totals = {first_day + timedelta(days=i): 0 for i in range((last_day - first_day).days + 1)}
    for start, end in intervals:
        cursor = start.astimezone(tz)
        end_local = end.astimezone(tz)
        while cursor < end_local:
            day = cursor.date()
            next_midnight = datetime.combine(day + timedelta(days=1), time(), tzinfo=tz)
            chunk_end = min(end_local, next_midnight)
            if day in totals:
                totals[day] += int((chunk_end - cursor).total_seconds())
            cursor = chunk_end
    return totals


async def daily(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    days: int,
    tz: ZoneInfo,
    game_id: uuid.UUID | None = None,
    now: datetime | None = None,
) -> dict[date, int]:
    now = now or datetime.now(UTC)
    last_day = now.astimezone(tz).date()
    first_day = last_day - timedelta(days=days - 1)
    window_start = datetime.combine(first_day, time(), tzinfo=tz)
    stmt = select(PlaySession.started_at, _last_seen().label("end")).where(
        PlaySession.user_id == user_id, _last_seen() >= window_start
    )
    if game_id is not None:
        stmt = stmt.where(PlaySession.game_id == game_id)
    rows = await session.execute(stmt)
    return split_by_day(((r.started_at, r.end) for r in rows), tz, first_day, last_day)
