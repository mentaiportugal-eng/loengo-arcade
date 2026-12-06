"""Hub público: destaque, "em alta" e atividade. Só dados públicos e agregados.

O feed mostra eventos de catálogo (jogo publicado, nova versão estável), nunca o que um
jogador fez: não há sistema de amigos/consentimento para expor atividade pessoal.
"""

import uuid
from collections import Counter
from datetime import UTC, datetime, timedelta

from app.db.enums import BuildChannel, GameStatus, ReviewStatus
from app.db.loaders import load_releases, load_studios
from app.db.models import Game, GameBuild, PlatformRelease, PlaySession, Studio
from app.db.store import Store
from app.modules.catalog.schemas import StudioRef
from app.modules.catalog.service import to_summary
from app.modules.hub.schemas import ActivityItem, HubOut, StudioOut, TrendingGame

WINDOW_DAYS = 7
TRENDING_LIMIT = 6
ACTIVITY_LIMIT = 12
LATEST_LIMIT = 5


def _studio_ref(studio: Studio) -> StudioRef:
    return StudioRef(name=studio.name, slug=studio.slug, verified=studio.verified)


async def _published_games(session: Store) -> dict[uuid.UUID, Game]:
    """Todos os jogos publicados, com releases e estúdio (o catálogo é pequeno)."""
    games = await session.query(Game).eq(status=GameStatus.PUBLISHED).all()
    await load_releases(session, games)
    await load_studios(session, games)
    return {g.id: g for g in games}


async def build_hub(session: Store, now: datetime | None = None) -> HubOut:
    since = (now or datetime.now(UTC)) - timedelta(days=WINDOW_DAYS)
    games = await _published_games(session)

    recent = await session.query(PlaySession).where("started_at", ">=", since).all()
    sessions = Counter(p.game_id for p in recent if p.game_id in games)
    players: dict[uuid.UUID, set[uuid.UUID]] = {}
    for play in recent:
        if play.user_id is not None:
            players.setdefault(play.game_id, set()).add(play.user_id)
    trending = [
        TrendingGame(
            game=to_summary(games[game_id]), sessions=count, players=len(players.get(game_id, ()))
        )
        for game_id, count in sessions.most_common(TRENDING_LIMIT)
    ]

    # Palco: os últimos publicados, do mais recente para o mais antigo.
    oldest = datetime.min.replace(tzinfo=UTC)
    newest = sorted(games.values(), key=lambda g: g.published_at or oldest, reverse=True)
    latest = [to_summary(g) for g in newest[:LATEST_LIMIT]]

    # Destaque: o mais jogado da semana; sem atividade, o último publicado.
    featured = trending[0].game if trending else (latest[0] if latest else None)

    return HubOut(
        featured=featured,
        latest=latest,
        trending=trending,
        activity=await _activity(session, games),
        window_days=WINDOW_DAYS,
    )


async def _activity(session: Store, games: dict[uuid.UUID, Game]) -> list[ActivityItem]:
    items = [
        ActivityItem(
            kind="game_published",
            at=g.published_at,
            game_slug=g.slug,
            game_title=g.title,
            studio=_studio_ref(g.studio),
        )
        for g in games.values()
        if g.published_at is not None
    ]
    releases = {r.id: r for g in games.values() for r in g.releases}
    builds = (
        await session.query(GameBuild)
        .eq(review_status=ReviewStatus.APPROVED, channel=BuildChannel.STABLE)
        .order_by("published_at", desc=True)
        .limit(ACTIVITY_LIMIT * 4)
        .all()
    )
    for build in builds:
        release: PlatformRelease | None = releases.get(build.release_id)
        if release is None or build.published_at is None:
            continue
        game = games[release.game_id]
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


async def list_studios(session: Store) -> list[StudioOut]:
    games = await session.query(Game).eq(status=GameStatus.PUBLISHED).all()
    counts = Counter(g.studio_id for g in games)
    studios = await session.get_many(Studio, counts)
    ordered = sorted(studios.values(), key=lambda s: (not s.verified, -counts[s.id], s.name))
    return [
        StudioOut(name=s.name, slug=s.slug, verified=s.verified, game_count=counts[s.id])
        for s in ordered
    ]
