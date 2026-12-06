"""Métricas de um jogo para o seu criador (agregados; nunca dados pessoais dos jogadores)."""

import uuid
from collections import Counter
from datetime import UTC, date, datetime, timedelta

from pydantic import BaseModel

from app.db.enums import OperatingSystem, SessionClient
from app.db.models import Game, LibraryEntry, OutboundClick, PlatformRelease, PlaySession
from app.db.store import Store
from app.modules.plays.service import play_counts


class DailyStats(BaseModel):
    day: date
    sessions: int
    playtime_s: int


class GameStatsOut(BaseModel):
    # Desde sempre: jogadores distintos com conta e partidas (com ou sem conta).
    total_players: int = 0
    total_plays: int = 0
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


async def game_stats(session: Store, game_id: uuid.UUID, days: int) -> GameStatsOut:
    since = datetime.now(UTC) - timedelta(days=days)
    plays = (
        await session.query(PlaySession).eq(game_id=game_id).where("started_at", ">=", since).all()
    )
    durations = [p.duration_s for p in plays if p.duration_s is not None]
    by_client = dict(Counter(p.client for p in plays))
    daily: dict[date, list[int]] = {}
    for play in plays:
        day = daily.setdefault(play.started_at.astimezone(UTC).date(), [0, 0])
        day[0] += 1
        day[1] += play.duration_s or 0

    releases = await session.query(PlatformRelease).eq(game_id=game_id).all()
    os_of = {r.id: r.os for r in releases}
    clicks = (
        await session.query(OutboundClick)
        .where("release_id", "in", list(os_of))
        .where("created_at", ">=", since)
        .all()
        if os_of
        else []
    )
    clicks_by_os = dict(Counter(os_of[c.release_id] for c in clicks))
    library = session.query(LibraryEntry).eq(game_id=game_id)
    library_total = await library.count()
    library_adds = await library.where("added_at", ">=", since).count()

    game = await session.get(Game, game_id)
    totals = await play_counts(session, game) if game else None
    return GameStatsOut(
        total_players=totals.players if totals else 0,
        total_plays=totals.plays if totals else 0,
        days=days,
        sessions=len(plays),
        players=len({p.user_id for p in plays if p.user_id is not None}),
        anonymous_sessions=sum(1 for p in plays if p.user_id is None),
        playtime_s=sum(durations),
        avg_session_s=round(sum(durations) / len(durations)) if durations else 0,
        by_client=by_client,
        library_adds=library_adds,
        library_total=library_total,
        store_clicks=sum(clicks_by_os.values()),
        store_clicks_by_os=clicks_by_os,
        daily=[DailyStats(day=d, sessions=n, playtime_s=t) for d, (n, t) in sorted(daily.items())],
    )
