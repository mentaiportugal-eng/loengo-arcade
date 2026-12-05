import uuid

from sqlalchemy import exists, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.attributes import set_committed_value

from app.db.enums import GameStatus, Platform, ReleaseStatus
from app.db.models import Game, GameRating, LibraryEntry, PlaySession, User
from app.modules.commerce.service import is_studio_owner
from app.modules.ratings.schemas import CannotRateReason, MyRatingOut, summarize

_PLAYABLE = (Platform.WEB, Platform.DESKTOP)


async def published_game(session: AsyncSession, game_id: uuid.UUID) -> Game | None:
    return await session.scalar(
        select(Game)
        .where(Game.id == game_id, Game.status == GameStatus.PUBLISHED)
        .options(selectinload(Game.releases))
    )


async def cannot_rate_reason(
    session: AsyncSession, user: User, game: Game
) -> CannotRateReason | None:
    """Só avalia quem jogou; quem faz o jogo não o avalia.

    "Jogou" = tem pelo menos uma sessão. Jogos só de telemóvel ou alojados no site do
    estúdio não têm sessões (correm fora do Loengo): aí basta tê-lo na biblioteca.
    """
    if await is_studio_owner(session, user, game):
        return "own_game"
    played = await session.scalar(
        select(exists().where(PlaySession.user_id == user.id, PlaySession.game_id == game.id))
    )
    if played:
        return None
    # Web alojado fora (store_url) também não tem sessões: conta como as lojas.
    playable_here = any(
        r.platform in _PLAYABLE and r.status == ReleaseStatus.ACTIVE and r.store_url is None
        for r in game.releases
    )
    if not playable_here:
        in_library = await session.scalar(
            select(exists().where(LibraryEntry.user_id == user.id, LibraryEntry.game_id == game.id))
        )
        if in_library:
            return None
    return "not_played"


async def my_rating(session: AsyncSession, user: User, game: Game) -> MyRatingOut:
    score = await session.scalar(
        select(GameRating.score).where(GameRating.user_id == user.id, GameRating.game_id == game.id)
    )
    reason = await cannot_rate_reason(session, user, game)
    return MyRatingOut(
        summary=summarize(game.rating_count, game.rating_total),
        score=score,
        can_rate=reason is None,
        reason=reason,
    )


async def _apply(session: AsyncSession, game: Game, d_count: int, d_total: int) -> None:
    """Atualiza os totais na BD (atómico) e reflete-os no objeto já carregado."""
    result = await session.execute(
        update(Game)
        .where(Game.id == game.id)
        .values(rating_count=Game.rating_count + d_count, rating_total=Game.rating_total + d_total)
        .returning(Game.rating_count, Game.rating_total)
        .execution_options(synchronize_session=False)
    )
    count, total = result.one()
    set_committed_value(game, "rating_count", count)
    set_committed_value(game, "rating_total", total)


async def _lock(session: AsyncSession, game_id: uuid.UUID) -> None:
    """Serializa alterações às avaliações de um jogo (os totais nunca se dessincronizam)."""
    await session.execute(select(Game.id).where(Game.id == game_id).with_for_update())


async def rate(session: AsyncSession, user: User, game: Game, score: int) -> None:
    await _lock(session, game.id)
    existing = await session.scalar(
        select(GameRating).where(GameRating.user_id == user.id, GameRating.game_id == game.id)
    )
    if existing is None:
        session.add(GameRating(user_id=user.id, game_id=game.id, score=score))
        await _apply(session, game, 1, score)
    elif existing.score != score:
        delta = score - existing.score
        existing.score = score
        await _apply(session, game, 0, delta)


async def unrate(session: AsyncSession, user: User, game: Game) -> None:
    await _lock(session, game.id)
    existing = await session.scalar(
        select(GameRating).where(GameRating.user_id == user.id, GameRating.game_id == game.id)
    )
    if existing is not None:
        await session.delete(existing)
        await _apply(session, game, -1, -existing.score)
