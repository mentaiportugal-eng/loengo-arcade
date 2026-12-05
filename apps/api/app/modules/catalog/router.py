import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select

from app.api.deps import AppSettings, CurrentUser, DbSession, OptionalUser
from app.core.play_access import paid_play_url
from app.db.enums import GameStatus, Platform, ReleaseStatus
from app.db.models import Game, OutboundClick, PlatformRelease
from app.modules.catalog import service
from app.modules.catalog.schemas import SLUG_PATTERN, GameDetail, GamePage, PlayAccessOut
from app.modules.commerce.service import is_studio_owner, owns_game

router = APIRouter(tags=["catalog"])


@router.get("/v1/games", operation_id="listGames")
async def list_games(
    session: DbSession,
    q: Annotated[str | None, Query(max_length=100)] = None,
    platform: Platform | None = None,
    studio: Annotated[str | None, Query(pattern=SLUG_PATTERN, max_length=80)] = None,
    limit: Annotated[int, Query(ge=1, le=service.MAX_PAGE_SIZE)] = 24,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> GamePage:
    games, total = await service.list_games(
        session, q=q, platform=platform, studio=studio, limit=limit, offset=offset
    )
    return GamePage(
        items=[service.to_summary(g) for g in games], total=total, limit=limit, offset=offset
    )


@router.get(
    "/v1/games/{slug}",
    operation_id="getGame",
    responses={404: {"description": "game_not_found"}},
)
async def get_game(
    slug: Annotated[str, Path(pattern=SLUG_PATTERN, max_length=63)],
    session: DbSession,
    settings: AppSettings,
) -> GameDetail:
    game = await service.get_published_game(session, slug)
    if game is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="game_not_found")
    return await service.to_detail(session, settings, game)


@router.get(
    "/v1/games/{slug}/play",
    operation_id="getPlayAccess",
    responses={
        402: {"description": "payment_required"},
        404: {"description": "game_not_found | not_playable"},
    },
)
async def get_play_access(
    slug: Annotated[str, Path(pattern=SLUG_PATTERN, max_length=63)],
    user: CurrentUser,
    session: DbSession,
    settings: AppSettings,
) -> PlayAccessOut:
    """URL para jogar a versão Web. Jogos pagos: só para quem os tem (URL assinado e
    temporário, na origem do jogo); jogos grátis: o URL público do CDN."""
    game = await service.get_published_game(session, slug)
    if game is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="game_not_found")
    web = next(
        (
            r
            for r in game.releases
            if r.platform == Platform.WEB and r.status == ReleaseStatus.ACTIVE
        ),
        None,
    )
    build = service.playable_build(web) if web else None
    if build is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="not_playable")
    if not game.is_paid:
        return PlayAccessOut(play_url=service.play_url(settings, game, build), expires_in=None)
    if not (await owns_game(session, user, game) or await is_studio_owner(session, user, game)):
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, detail="payment_required")
    return PlayAccessOut(
        play_url=paid_play_url(settings, game.slug, user.id, build.id, build.entry_path),
        expires_in=settings.play_token_ttl_s,
    )


@router.get(
    "/r/{release_id}",
    operation_id="redirectToStore",
    status_code=status.HTTP_302_FOUND,
    response_class=RedirectResponse,
    responses={404: {"description": "release_not_found"}},
)
async def redirect_to_store(
    release_id: uuid.UUID, request: Request, session: DbSession, user: OptionalUser
) -> RedirectResponse:
    """Regista o clique e redireciona para a loja (Play Store / App Store / URL externo)
    ou para o site do estúdio (jogos web alojados fora)."""
    release = await session.scalar(
        select(PlatformRelease)
        .join(Game, Game.id == PlatformRelease.game_id)
        .where(
            PlatformRelease.id == release_id,
            PlatformRelease.platform.in_((Platform.MOBILE, Platform.WEB)),
            PlatformRelease.status == ReleaseStatus.ACTIVE,
            Game.status == GameStatus.PUBLISHED,
        )
    )
    if release is None or release.store_url is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="release_not_found")

    session.add(
        OutboundClick(
            release_id=release.id,
            user_id=user.id if user else None,
            user_agent=(request.headers.get("user-agent") or "")[:512] or None,
        )
    )
    await session.commit()
    return RedirectResponse(
        release.store_url,
        status_code=status.HTTP_302_FOUND,
        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
    )
