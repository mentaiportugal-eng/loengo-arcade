import uuid
from datetime import date, datetime
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentUser, DbSession
from app.db.models import Game
from app.modules.catalog.schemas import GameSummary
from app.modules.catalog.service import to_summary
from app.modules.playtime import service

router = APIRouter(prefix="/v1/me/playtime", tags=["playtime"])


class GamePlaytime(BaseModel):
    game: GameSummary
    total_s: int
    sessions: int
    first_played_at: datetime
    last_played_at: datetime
    playing_now: bool


class DayPlaytime(BaseModel):
    date: date
    seconds: int


class PlaytimeOut(BaseModel):
    total_s: int
    # Soma dos últimos `days` dias (ex.: "esta semana").
    period_s: int
    days: int
    timezone: str
    daily: list[DayPlaytime]
    # Ordenado por tempo total, como o perfil de uma consola.
    games: list[GamePlaytime]


def _zone(tz: str) -> ZoneInfo:
    try:
        return ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, detail="invalid_timezone"
        ) from exc


@router.get("", operation_id="getMyPlaytime", responses={422: {"description": "invalid_timezone"}})
async def get_my_playtime(
    user: CurrentUser,
    session: DbSession,
    days: Annotated[int, Query(ge=1, le=90)] = 7,
    tz: Annotated[str, Query(max_length=64, pattern=r"^[A-Za-z_]+(?:/[A-Za-z0-9_+\-]+){0,2}$")] = (
        service.DEFAULT_TZ
    ),
    game_id: uuid.UUID | None = None,
) -> PlaytimeOut:
    """Tempo de jogo do utilizador autenticado: total, por dia e por jogo. Só o próprio o vê."""
    zone = _zone(tz)
    stats = await service.per_game(session, user.id, [game_id] if game_id else None)
    by_day = await service.daily(session, user.id, days=days, tz=zone, game_id=game_id)
    games: list[Game] = []
    if stats:
        result = await session.scalars(
            select(Game).where(Game.id.in_(list(stats))).options(selectinload(Game.releases))
        )
        games = list(result)
    items = [
        GamePlaytime(
            game=to_summary(g),
            total_s=stats[g.id].total_s,
            sessions=stats[g.id].sessions,
            first_played_at=stats[g.id].first_played_at,
            last_played_at=stats[g.id].last_played_at,
            playing_now=stats[g.id].playing_now,
        )
        for g in games
    ]
    items.sort(key=lambda i: (i.total_s, i.last_played_at), reverse=True)
    return PlaytimeOut(
        total_s=sum(i.total_s for i in items),
        period_s=sum(by_day.values()),
        days=days,
        timezone=tz,
        daily=[DayPlaytime(date=d, seconds=s) for d, s in sorted(by_day.items())],
        games=items,
    )
