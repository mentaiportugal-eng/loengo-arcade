from collections.abc import Sequence
from datetime import UTC, datetime
from urllib.parse import urlsplit

from app.core.config import Settings
from app.db.enums import GameStatus, Platform, ReleaseStatus, ReviewStatus
from app.db.loaders import load_game, load_releases, load_studios
from app.db.models import Game, GameBuild, PlatformRelease, Studio
from app.db.store import Store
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


def _active_releases(game: Game) -> list[PlatformRelease]:
    releases = [r for r in game.releases if r.status == ReleaseStatus.ACTIVE]
    return sorted(releases, key=lambda r: (_PLATFORM_ORDER[r.platform], r.os.value))


def _matches(game: Game, term: str) -> bool:
    term = term.casefold()
    return term in game.title.casefold() or term in game.short_description.casefold()


async def list_games(
    session: Store,
    *,
    q: str | None,
    platform: Platform | None,
    studio: str | None = None,
    limit: int,
    offset: int,
) -> tuple[Sequence[Game], int]:
    """Catálogo publicado. O Firestore não pesquisa texto nem faz joins: os jogos publicados
    são lidos de uma vez e filtrados aqui (o catálogo é pequeno; rever com milhares de jogos).
    """
    query = session.query(Game).eq(status=GameStatus.PUBLISHED)
    if studio:
        studio_doc = await session.query(Studio).eq(slug=studio).first()
        if studio_doc is None:
            return [], 0
        query = query.eq(studio_id=studio_doc.id)
    games = await query.all()
    if q and q.strip():
        games = [g for g in games if _matches(g, q.strip())]
    await load_releases(session, games)
    if platform is not None:
        games = [
            g
            for g in games
            if any(r.platform == platform and r.status == ReleaseStatus.ACTIVE for r in g.releases)
        ]
    oldest = datetime.min.replace(tzinfo=UTC)
    games.sort(key=lambda g: g.title)
    games.sort(key=lambda g: g.published_at or oldest, reverse=True)
    page = games[offset : offset + min(limit, MAX_PAGE_SIZE)]
    await load_studios(session, page)
    return page, len(games)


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
        banner_url=game.banner_url,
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


async def get_published_game(session: Store, slug: str) -> Game | None:
    game = await session.query(Game).eq(slug=slug, status=GameStatus.PUBLISHED).first()
    if game is None:
        return None
    return await load_game(session, game, with_builds=True)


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
                download_url=outbound_url(settings, release) if release.store_url else None,
                download_host=urlsplit(release.store_url).hostname if release.store_url else None,
            )
        case Platform.MOBILE:
            assert release.store_url is not None  # validado ao criar a release
            return MobileReleaseOut(
                id=release.id,
                os=release.os,
                store=store_kind(release.store_url),
                redirect_url=outbound_url(settings, release),
            )


async def to_detail(session: Store, settings: Settings, game: Game) -> GameDetail:
    studio = game.studio
    return GameDetail(
        id=game.id,
        slug=game.slug,
        title=game.title,
        short_description=game.short_description,
        description=game.description,
        cover_url=game.cover_url,
        banner_url=game.banner_url,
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
