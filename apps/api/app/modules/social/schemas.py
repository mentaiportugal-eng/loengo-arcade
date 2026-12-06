import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

Genre = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]


class FollowedStudioOut(BaseModel):
    name: str
    slug: str
    verified: bool


class PreferencesIn(BaseModel):
    favorite_genres: Annotated[list[Genre], Field(max_length=30)]


class PreferencesOut(BaseModel):
    favorite_genres: list[str]


class GenreOut(BaseModel):
    name: str
    game_count: int


class NotificationOut(BaseModel):
    id: uuid.UUID
    kind: Literal["new_game"]
    created_at: datetime
    read: bool
    game_slug: str
    game_title: str
    cover_url: str | None
    studio_name: str
    studio_slug: str
    reasons: list[Literal["studio", "genre"]]
    genres: list[str]


class NotificationsOut(BaseModel):
    items: list[NotificationOut]
    unread: int


class MarkReadIn(BaseModel):
    # Sem ids: marca todos como lidos.
    ids: Annotated[list[uuid.UUID], Field(max_length=100)] | None = None
