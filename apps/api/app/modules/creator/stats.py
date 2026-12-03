"""Métricas de um jogo para o seu criador (agregados; nunca dados pessoais dos jogadores)."""

import uuid
from datetime import UTC, date, datetime, timedelta

from pydantic import BaseModel
from sqlalchemy import Date, cast, distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.enums import OperatingSystem, SessionClient
from app.db.models import LibraryEntry, OutboundClick, PlatformRelease, PlaySession


class DailyStats(BaseModel):
    day: date
    sessions: int
    playtime_s: int


class GameStatsOut(BaseModel):
    days: int
    sessions: int
    players: int  # jogadores autenticados distintos
    anonymous_sessions: int
    playtime_s: int
    avg_session_s: int
    by_client: dict[SessionClient, int]
    library_adds: int
    library_total: int
    store_clicks: int
    store_clicks_by_os: dict[OperatingSystem, int]
    daily: list[DailyStats]


async def game_stats(session: AsyncSession, game_id: uuid.UUID, days: int) -> GameStatsOut:
    since = datetime.now(UTC) - timedelta(days=days)
    in_window = (PlaySession.game_id == game_id, PlaySession.started_at >= since)

    totals = (
        await session.execute(
            select(
                func.count(),
                func.count(distinct(PlaySession.user_id)),
                func.count().filter(PlaySession.user_id.is_(None)),
                func.coalesce(func.sum(PlaySession.duration_s), 0),
                func.coalesce(func.avg(PlaySession.duration_s), 0),
            ).where(*in_window)
        )
    ).one()
    # Nota: dict(Result) falharia (o Result tem .keys()); converte-se linha a linha.
    by_client = {
        client: n
        for client, n in await session.execute(
            select(PlaySession.client, func.count()).where(*in_window).group_by(PlaySession.client)
        )
    }
    day = cast(func.date_trunc("day", PlaySession.started_at), Date)
    daily = (
        await session.execute(
            select(day, func.count(), func.coalesce(func.sum(PlaySession.duration_s), 0))
            .where(*in_window)
            .group_by(day)
            .order_by(day)
        )
    ).all()
    clicks = await session.execute(
        select(PlatformRelease.os, func.count())
        .select_from(OutboundClick)
        .join(PlatformRelease, PlatformRelease.id == OutboundClick.release_id)
        .where(PlatformRelease.game_id == game_id, OutboundClick.created_at >= since)
        .group_by(PlatformRelease.os)
    )
    clicks_by_os = {os_: n for os_, n in clicks}
    library_total, library_adds = (
        await session.execute(
            select(func.count(), func.count().filter(LibraryEntry.added_at >= since)).where(
                LibraryEntry.game_id == game_id
            )
        )
    ).one()

    return GameStatsOut(
        days=days,
        sessions=totals[0],
        players=totals[1],
        anonymous_sessions=totals[2],
        playtime_s=int(totals[3]),
        avg_session_s=round(float(totals[4])),
        by_client=by_client,
        library_adds=library_adds,
        library_total=library_total,
        store_clicks=sum(clicks_by_os.values()),
        store_clicks_by_os=clicks_by_os,
        daily=[DailyStats(day=d, sessions=n, playtime_s=int(t or 0)) for d, n, t in daily],
    )
