import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, status
from fastapi.responses import RedirectResponse

from app.api.deps import AppSettings, CurrentUser, DbSession, OptionalUser
from app.core.play_access import paid_play_url
from app.core.ratelimit import limit
from app.db.enums import GameStatus, Platform, ReleaseStatus
from app.db.models import Game, OutboundClick, PlatformRelease
from app.modules.catalog import service
from app.modules.catalog.schemas import SLUG_PATTERN, GameDetail, GamePage, PlayAccessOut
from app.modules.commerce.service import is_studio_owner, owns_game
from app.modules.plays.service import mark_player, play_counts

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
    detail = await service.to_detail(session, settings, game)
    counts = await play_counts(session, game)
    detail.players, detail.plays = counts.players, counts.plays
    return detail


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
    """Regista o clique e redireciona para a loja (Play Store / App Store / URL externo),
    para o site do estúdio (jogos web alojados fora) ou para o instalador (Desktop)."""
    release = await session.get(PlatformRelease, release_id)
    game = await session.get(Game, release.game_id) if release else None
    if (
        release is None
        or game is None
        or release.platform not in (Platform.MOBILE, Platform.WEB, Platform.DESKTOP)
        or release.status != ReleaseStatus.ACTIVE
        or game.status != GameStatus.PUBLISHED
        or release.store_url is None
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="release_not_found")

    session.add(
        OutboundClick(
            release_id=release.id,
            user_id=user.id if user else None,
            user_agent=(request.headers.get("user-agent") or "")[:512] or None,
        )
    )
    await session.commit()
    if release.platform == Platform.WEB:  # jogo web alojado fora: abrir conta como jogar
        await mark_player(session, user.id if user else None, game.id)
    return RedirectResponse(
        release.store_url,
        status_code=status.HTTP_302_FOUND,
        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
    )


@router.post(
    "/v1/games/{game_id}/played",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="markGamePlayed",
    responses={404: {"description": "game_not_found"}},
    dependencies=[Depends(limit("played_ip", 60, 60))],
)
async def mark_played(game_id: uuid.UUID, user: CurrentUser, session: DbSession) -> None:
    """Jogos web alojados fora: a web avisa (com a sessão do jogador) quando ele carrega em
    "Jogar". O redirecionamento /r/ é uma navegação sem token, por isso conta como anónimo."""
    game = await session.get(Game, game_id)
    if game is None or game.status != GameStatus.PUBLISHED:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="game_not_found")
    web = await session.query(PlatformRelease).eq(game_id=game.id, platform=Platform.WEB).all()
    if not any(r.store_url and r.status == ReleaseStatus.ACTIVE for r in web):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="game_not_found")
    await mark_player(session, user.id, game.id)
