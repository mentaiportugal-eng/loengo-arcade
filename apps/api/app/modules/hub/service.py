"""Hub público: destaque, "em alta" e atividade. Só dados públicos e agregados.

O feed mostra eventos de catálogo (jogo publicado, nova versão estável), nunca o que um
jogador fez: não há sistema de amigos/consentimento para expor atividade pessoal.
"""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from sqlalchemy import distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.enums import BuildChannel, GameStatus, ReviewStatus
from app.db.models import Game, GameBuild, PlatformRelease, PlaySession, Studio
from app.modules.catalog.schemas import StudioRef
from app.modules.catalog.service import to_summary
from app.modules.hub.schemas import ActivityItem, HubOut, StudioOut, TrendingGame

WINDOW_DAYS = 7
TRENDING_LIMIT = 6
ACTIVITY_LIMIT = 12


def _studio_ref(studio: Studio) -> StudioRef:
    return StudioRef(name=studio.name, slug=studio.slug, verified=studio.verified)


async def _published(session: AsyncSession, ids: Sequence[object]) -> dict[object, Game]:
    if not ids:
        return {}
    games = await session.scalars(
        select(Game)
        .where(Game.id.in_(ids), Game.status == GameStatus.PUBLISHED)
        .options(selectinload(Game.releases))
    )
    return {g.id: g for g in games}


async def build_hub(session: AsyncSession, now: datetime | None = None) -> HubOut:
    since = (now or datetime.now(UTC)) - timedelta(days=WINDOW_DAYS)

    rows = (
        await session.execute(
            select(
                PlaySession.game_id,
                func.count().label("sessions"),
                func.count(distinct(PlaySession.user_id)).label("players"),
            )
            .join(Game, Game.id == PlaySession.game_id)
            .where(PlaySession.started_at >= since, Game.status == GameStatus.PUBLISHED)
            .group_by(PlaySession.game_id)
            .order_by(func.count().desc())
            .limit(TRENDING_LIMIT)
        )
    ).all()
    games = await _published(session, [r.game_id for r in rows])
    trending = [
        TrendingGame(game=to_summary(games[r.game_id]), sessions=r.sessions, players=r.players)
        for r in rows
        if r.game_id in games
    ]

    # Destaque: o mais jogado da semana; sem atividade, o último publicado.
    featured = trending[0].game if trending else None
    if featured is None:
        newest = await session.scalar(
            select(Game)
            .where(Game.status == GameStatus.PUBLISHED)
            .options(selectinload(Game.releases))
            .order_by(Game.published_at.desc().nulls_last())
            .limit(1)
        )
        featured = to_summary(newest) if newest else None

    return HubOut(
        featured=featured,
        trending=trending,
        activity=await _activity(session),
        window_days=WINDOW_DAYS,
    )


async def _activity(session: AsyncSession) -> list[ActivityItem]:
    published = await session.scalars(
        select(Game)
        .where(Game.status == GameStatus.PUBLISHED, Game.published_at.is_not(None))
        .order_by(Game.published_at.desc())
        .limit(ACTIVITY_LIMIT)
    )
    items = [
        ActivityItem(
            kind="game_published",
            at=g.published_at,
            game_slug=g.slug,
            game_title=g.title,
            studio=_studio_ref(g.studio),
        )
        for g in published
        if g.published_at is not None
    ]
    releases = await session.execute(
        select(GameBuild, PlatformRelease, Game)
        .join(PlatformRelease, PlatformRelease.id == GameBuild.release_id)
        .join(Game, Game.id == PlatformRelease.game_id)
        .where(
            Game.status == GameStatus.PUBLISHED,
            GameBuild.review_status == ReviewStatus.APPROVED,
            GameBuild.channel == BuildChannel.STABLE,
            GameBuild.published_at.is_not(None),
        )
        .order_by(GameBuild.published_at.desc())
        .limit(ACTIVITY_LIMIT)
    )
    for build, release, game in releases:
        assert build.published_at is not None
        items.append(
            ActivityItem(
                kind="build_released",
                at=build.published_at,
                game_slug=game.slug,
                game_title=game.title,
                studio=_studio_ref(game.studio),
                platform=release.platform,
                version=build.version,
            )
        )
    items.sort(key=lambda i: i.at, reverse=True)
    return items[:ACTIVITY_LIMIT]


async def list_studios(session: AsyncSession) -> list[StudioOut]:
    rows = await session.execute(
        select(Studio, func.count(Game.id))
        .join(Game, Game.studio_id == Studio.id)
        .where(Game.status == GameStatus.PUBLISHED)
        .group_by(Studio.id)
        .order_by(Studio.verified.desc(), func.count(Game.id).desc(), Studio.name)
    )
    return [
        StudioOut(name=s.name, slug=s.slug, verified=s.verified, game_count=count)
        for s, count in rows
    ]
