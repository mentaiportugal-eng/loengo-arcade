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

from app.db.models import PlaySession
from app.db.store import Store

DEFAULT_TZ = "Africa/Luanda"
# Uma sessão aberta há mais do que isto já foi fechada pelo reaper (sem heartbeat): no gráfico
# diário basta ler as sessões que começaram até este tempo antes da janela.
MAX_SESSION = timedelta(days=1)


def seconds(play: PlaySession) -> int:
    """Duração de uma sessão: a registada no fecho, ou até ao último heartbeat se ainda aberta."""
    if play.duration_s is not None:
        return max(play.duration_s, 0)
    return max(int((play.last_heartbeat_at - play.started_at).total_seconds()), 0)


def last_seen(play: PlaySession) -> datetime:
    return play.ended_at or play.last_heartbeat_at


@dataclass(frozen=True)
class GameStat:
    total_s: int
    sessions: int
    first_played_at: datetime
    last_played_at: datetime
    playing_now: bool


async def per_game(
    session: Store, user_id: uuid.UUID, game_ids: Iterable[uuid.UUID] | None = None
) -> dict[uuid.UUID, GameStat]:
    query = session.query(PlaySession).eq(user_id=user_id)
    if game_ids is not None:
        query = query.where("game_id", "in", list(game_ids))
    by_game: dict[uuid.UUID, list[PlaySession]] = {}
    for play in await query.all():
        by_game.setdefault(play.game_id, []).append(play)
    return {
        game_id: GameStat(
            total_s=sum(seconds(p) for p in plays),
            sessions=len(plays),
            first_played_at=min(p.started_at for p in plays),
            last_played_at=max(last_seen(p) for p in plays),
            playing_now=any(p.ended_at is None for p in plays),
        )
        for game_id, plays in by_game.items()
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
    session: Store,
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
    query = (
        session.query(PlaySession)
        .eq(user_id=user_id)
        .where("started_at", ">=", window_start - MAX_SESSION)
    )
    if game_id is not None:
        query = query.eq(game_id=game_id)
    plays = [p for p in await query.all() if last_seen(p) >= window_start]
    return split_by_day(((p.started_at, last_seen(p)) for p in plays), tz, first_day, last_day)
