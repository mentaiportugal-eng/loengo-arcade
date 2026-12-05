import uuid

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import CurrentUser, DbSession
from app.core.ratelimit import limit
from app.db.models import Game
from app.modules.ratings import service
from app.modules.ratings.schemas import MyRatingOut, RatingIn

router = APIRouter(prefix="/v1/games/{game_id}/rating", tags=["ratings"])


async def _game_or_404(session: DbSession, game_id: uuid.UUID) -> Game:
    game = await service.published_game(session, game_id)
    if game is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="game_not_found")
    return game


@router.get("", operation_id="getMyRating", responses={404: {"description": "game_not_found"}})
async def get_my_rating(game_id: uuid.UUID, user: CurrentUser, session: DbSession) -> MyRatingOut:
    """Resumo das avaliações, a minha nota e se posso avaliar (e porquê, se não)."""
    return await service.my_rating(session, user, await _game_or_404(session, game_id))


@router.put(
    "",
    operation_id="rateGame",
    dependencies=[Depends(limit("rating_ip", 120, 3600))],
    responses={
        403: {"description": "cannot_rate (not_played | own_game)"},
        404: {"description": "game_not_found"},
    },
)
async def rate_game(
    game_id: uuid.UUID, body: RatingIn, user: CurrentUser, session: DbSession
) -> MyRatingOut:
    """Cria ou altera a minha avaliação (1 a 5). Idempotente."""
    game = await _game_or_404(session, game_id)
    reason = await service.cannot_rate_reason(session, user, game)
    if reason is not None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=reason)
    await service.rate(session, user, game, body.score)
    await session.commit()
    return await service.my_rating(session, user, game)


@router.delete(
    "",
    operation_id="removeRating",
    dependencies=[Depends(limit("rating_ip", 120, 3600))],
    responses={404: {"description": "game_not_found"}},
)
async def remove_rating(game_id: uuid.UUID, user: CurrentUser, session: DbSession) -> MyRatingOut:
    """Apaga a minha avaliação (se existir)."""
    game = await _game_or_404(session, game_id)
    await service.unrate(session, user, game)
    await session.commit()
    return await service.my_rating(session, user, game)
