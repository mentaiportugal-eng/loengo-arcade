"""Seguir estúdios, géneros favoritos e avisos na app (/v1/me/notifications)."""

import contextlib
from collections import Counter
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from app.api.deps import CurrentUser, DbSession
from app.db.enums import GameStatus
from app.db.models import Game, Notification, Studio, StudioFollow
from app.db.store import UniqueViolation
from app.modules.social.schemas import (
    FollowedStudioOut,
    GenreOut,
    MarkReadIn,
    NotificationOut,
    NotificationsOut,
    PreferencesIn,
    PreferencesOut,
)
from app.modules.social.service import BATCH, normalize_genre

router = APIRouter(prefix="/v1", tags=["social"])


# --- Seguir estúdios ------------------------------------------------------------------


@router.get("/me/following", operation_id="listFollowedStudios")
async def list_following(user: CurrentUser, session: DbSession) -> list[FollowedStudioOut]:
    follows = await session.query(StudioFollow).eq(user_id=user.id).all()
    studios = await session.get_many(Studio, [f.studio_id for f in follows])
    return sorted(
        (
            FollowedStudioOut(name=s.name, slug=s.slug, verified=s.verified)
            for s in studios.values()
        ),
        key=lambda s: s.name.lower(),
    )


async def _public_studio(session: DbSession, slug: str) -> Studio:
    studio = await session.query(Studio).eq(slug=slug).first()
    if studio is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="studio_not_found")
    return studio


@router.put(
    "/studios/{slug}/follow",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="followStudio",
    responses={404: {"description": "studio_not_found"}},
)
async def follow_studio(slug: str, user: CurrentUser, session: DbSession) -> None:
    """Idempotente: seguir um estúdio que já segue não faz nada."""
    studio = await _public_studio(session, slug)
    if await session.query(StudioFollow).eq(user_id=user.id, studio_id=studio.id).exists():
        return
    session.add(StudioFollow(user_id=user.id, studio_id=studio.id))
    with contextlib.suppress(UniqueViolation):  # pedido simultâneo: o resultado é o mesmo
        await session.commit()


@router.delete(
    "/studios/{slug}/follow",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="unfollowStudio",
    responses={404: {"description": "studio_not_found"}},
)
async def unfollow_studio(slug: str, user: CurrentUser, session: DbSession) -> None:
    studio = await _public_studio(session, slug)
    follow = await session.query(StudioFollow).eq(user_id=user.id, studio_id=studio.id).first()
    if follow is not None:
        session.delete(follow)
        await session.commit()


# --- Géneros ------------------------------------------------------------------------


@router.get("/genres", operation_id="listGenres")
async def list_genres(session: DbSession) -> list[GenreOut]:
    """Géneros dos jogos publicados, dos mais comuns para os menos."""
    games = await session.query(Game).eq(status=GameStatus.PUBLISHED).all()
    counts = Counter(normalize_genre(g) for game in games for g in set(game.genres) if g.strip())
    return [
        GenreOut(name=name, game_count=n)
        for name, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    ]


@router.get("/me/preferences", operation_id="getPreferences")
async def get_preferences(user: CurrentUser) -> PreferencesOut:
    return PreferencesOut(favorite_genres=user.favorite_genres)


@router.put("/me/preferences", operation_id="updatePreferences")
async def update_preferences(
    body: PreferencesIn, user: CurrentUser, session: DbSession
) -> PreferencesOut:
    user.favorite_genres = sorted({normalize_genre(g) for g in body.favorite_genres})
    await session.commit()
    return PreferencesOut(favorite_genres=user.favorite_genres)


# --- Avisos -------------------------------------------------------------------------


@router.get("/me/notifications", operation_id="listNotifications")
async def list_notifications(
    user: CurrentUser,
    session: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> NotificationsOut:
    items = await (
        session.query(Notification)
        .eq(user_id=user.id)
        .order_by("created_at", desc=True)
        .limit(limit)
        .all()
    )
    unread = await session.query(Notification).eq(user_id=user.id, read=False).count()
    return NotificationsOut(
        items=[NotificationOut.model_validate(n, from_attributes=True) for n in items],
        unread=unread,
    )


@router.post(
    "/me/notifications/read",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="markNotificationsRead",
)
async def mark_read(body: MarkReadIn, user: CurrentUser, session: DbSession) -> None:
    if body.ids is not None:
        found = await session.get_many(Notification, body.ids)
        targets = [n for n in found.values() if n.user_id == user.id and not n.read]
    else:
        targets = await session.query(Notification).eq(user_id=user.id, read=False).all()
    for start in range(0, len(targets), BATCH):
        for notification in targets[start : start + BATCH]:
            notification.read = True
        await session.commit()
