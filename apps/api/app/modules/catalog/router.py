import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select

from app.api.deps import AppSettings, DbSession, OptionalUser
from app.db.enums import GameStatus, Platform, ReleaseStatus
from app.db.models import Game, OutboundClick, PlatformRelease
from app.modules.catalog import service
from app.modules.catalog.schemas import SLUG_PATTERN, GameDetail, GamePage

router = APIRouter(tags=["catalog"])


@router.get("/v1/games", operation_id="listGames")
async def list_games(
    session: DbSession,
    q: Annotated[str | None, Query(max_length=100)] = None,
    platform: Platform | None = None,
    limit: Annotated[int, Query(ge=1, le=service.MAX_PAGE_SIZE)] = 24,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> GamePage:
    games, total = await service.list_games(
        session, q=q, platform=platform, limit=limit, offset=offset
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
    "/r/{release_id}",
    operation_id="redirectToStore",
    status_code=status.HTTP_302_FOUND,
    response_class=RedirectResponse,
    responses={404: {"description": "release_not_found"}},
)
async def redirect_to_store(
    release_id: uuid.UUID, request: Request, session: DbSession, user: OptionalUser
) -> RedirectResponse:
    """Regista o clique e redireciona para a loja (Play Store / App Store / URL externo)."""
    release = await session.scalar(
        select(PlatformRelease)
        .join(Game, Game.id == PlatformRelease.game_id)
        .where(
            PlatformRelease.id == release_id,
            PlatformRelease.platform == Platform.MOBILE,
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
