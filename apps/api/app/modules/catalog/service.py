from collections.abc import Sequence
from urllib.parse import urlsplit

from sqlalchemy import Select, and_, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import Settings
from app.db.enums import GameStatus, Platform, ReleaseStatus, ReviewStatus
from app.db.models import Game, GameBuild, PlatformRelease, Studio
from app.modules.catalog.schemas import (
    DesktopReleaseOut,
    GameDetail,
    GameSummary,
    MobileReleaseOut,
    ReleaseOut,
    StoreKind,
    StudioRef,
    WebReleaseOut,
)
from app.modules.ratings.schemas import summarize

MAX_PAGE_SIZE = 50
# Ordem estável de apresentação das plataformas.
_PLATFORM_ORDER = {Platform.WEB: 0, Platform.DESKTOP: 1, Platform.MOBILE: 2}


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _active_releases(game: Game) -> list[PlatformRelease]:
    releases = [r for r in game.releases if r.status == ReleaseStatus.ACTIVE]
    return sorted(releases, key=lambda r: (_PLATFORM_ORDER[r.platform], r.os.value))


def _published_games() -> Select[Game]:
    return select(Game).where(Game.status == GameStatus.PUBLISHED)


async def list_games(
    session: AsyncSession,
    *,
    q: str | None,
    platform: Platform | None,
    studio: str | None = None,
    limit: int,
    offset: int,
) -> tuple[Sequence[Game], int]:
    stmt = _published_games()
    if q:
        pattern = f"%{_escape_like(q.strip())}%"
        stmt = stmt.where(
            or_(
                Game.title.ilike(pattern, escape="\\"),
                Game.short_description.ilike(pattern, escape="\\"),
            )
        )
    if studio:
        stmt = stmt.where(Game.studio.has(Studio.slug == studio))
    if platform is not None:
        stmt = stmt.where(
            exists().where(
                and_(
                    PlatformRelease.game_id == Game.id,
                    PlatformRelease.platform == platform,
                    PlatformRelease.status == ReleaseStatus.ACTIVE,
                )
            )
        )

    total = await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    games = await session.scalars(
        stmt.options(selectinload(Game.releases))
        .order_by(Game.published_at.desc().nulls_last(), Game.title)
        .limit(min(limit, MAX_PAGE_SIZE))
        .offset(offset)
    )
    return games.all(), total


def to_summary(game: Game) -> GameSummary:
    platforms = sorted(
        {r.platform for r in _active_releases(game)}, key=lambda p: _PLATFORM_ORDER[p]
    )
    return GameSummary(
        id=game.id,
        slug=game.slug,
        title=game.title,
        short_description=game.short_description,
        cover_url=game.cover_url,
        studio=StudioRef(
            name=game.studio.name, slug=game.studio.slug, verified=game.studio.verified
        ),
        genres=game.genres,
        platforms=platforms,
        price_minor=game.price_minor,
        currency=game.currency,
        rating=summarize(game.rating_count, game.rating_total),
        external_web=any(
            r.platform == Platform.WEB and r.store_url is not None for r in _active_releases(game)
        ),
    )


async def get_published_game(session: AsyncSession, slug: str) -> Game | None:
    return await session.scalar(
        _published_games()
        .where(Game.slug == slug)
        .options(
            selectinload(Game.releases).selectinload(PlatformRelease.current_build),
            selectinload(Game.releases).selectinload(PlatformRelease.beta_build),
        )
    )


def store_kind(url: str) -> StoreKind:
    host = (urlsplit(url).hostname or "").lower()
    if host == "play.google.com":
        return "google_play"
    if host == "apps.apple.com":
        return "app_store"
    return "external"


def outbound_url(settings: Settings, release: PlatformRelease) -> str:
    """Link para fora (loja ou site do estúdio) através da API, que conta o clique."""
    return f"{settings.public_api_url.rstrip('/')}/r/{release.id}"


def play_url(settings: Settings, game: Game, build: GameBuild) -> str:
    base = settings.play_base_url_template.format(slug=game.slug).rstrip("/")
    return f"{base}/{build.id}/{build.entry_path}"


def playable_build(release: PlatformRelease) -> GameBuild | None:
    build = release.current_build
    if build is None or build.review_status != ReviewStatus.APPROVED:
        return None
    return build


def to_release_out(settings: Settings, game: Game, release: PlatformRelease) -> ReleaseOut:
    build = playable_build(release)
    match release.platform:
        case Platform.WEB if release.store_url is not None:
            # Alojado fora (ex.: o site recusa iframes): abre no site do estúdio.
            return WebReleaseOut(
                id=release.id,
                version=None,
                play_url=None,
                requires_cross_origin_isolation=False,
                external_url=outbound_url(settings, release),
                site_url=release.store_url,
                external_host=urlsplit(release.store_url).hostname,
            )
        case Platform.WEB:
            return WebReleaseOut(
                id=release.id,
                version=build.version if build else None,
                play_url=play_url(settings, game, build) if build and not game.is_paid else None,
                requires_cross_origin_isolation=bool(
                    build and build.requires_cross_origin_isolation
                ),
            )
        case Platform.DESKTOP:
            return DesktopReleaseOut(
                id=release.id,
                os=release.os,
                version=build.version if build else None,
                arch=build.arch if build else None,
                download_size=build.total_size if build else None,
                beta_version=(
                    release.beta_build.version
                    if release.beta_build is not None
                    and release.beta_build.review_status == ReviewStatus.APPROVED
                    else None
                ),
                min_requirements=release.min_requirements,
            )
        case Platform.MOBILE:
            assert release.store_url is not None  # garantido por CHECK na BD
            return MobileReleaseOut(
                id=release.id,
                os=release.os,
                store=store_kind(release.store_url),
                redirect_url=outbound_url(settings, release),
            )


async def to_detail(session: AsyncSession, settings: Settings, game: Game) -> GameDetail:
    studio = await session.get(Studio, game.studio_id)
    assert studio is not None
    return GameDetail(
        id=game.id,
        slug=game.slug,
        title=game.title,
        short_description=game.short_description,
        description=game.description,
        cover_url=game.cover_url,
        genres=game.genres,
        tags=game.tags,
        age_rating=game.age_rating,
        screenshots=game.screenshots,
        studio=StudioRef(name=studio.name, slug=studio.slug, verified=studio.verified),
        releases=[to_release_out(settings, game, r) for r in _active_releases(game)],
        price_minor=game.price_minor,
        currency=game.currency,
        rating=summarize(game.rating_count, game.rating_total),
    )
