from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.db.enums import Platform
from app.modules.catalog.schemas import GameSummary, StudioRef


class TrendingGame(BaseModel):
    game: GameSummary
    # Agregados dos últimos N dias: nunca quem jogou.
    sessions: int
    players: int


class ActivityItem(BaseModel):
    kind: Literal["game_published", "build_released"]
    at: datetime
    game_slug: str
    game_title: str
    studio: StudioRef
    platform: Platform | None = None
    version: str | None = None


class HubOut(BaseModel):
    featured: GameSummary | None
    # Últimos jogos publicados (mais recente primeiro): o carrossel do topo do hub.
    latest: list[GameSummary]
    trending: list[TrendingGame]
    activity: list[ActivityItem]
    window_days: int


class StudioOut(BaseModel):
    name: str
    slug: str
    verified: bool
    game_count: int
