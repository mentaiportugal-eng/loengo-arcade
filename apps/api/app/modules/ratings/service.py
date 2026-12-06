import uuid

from app.db.enums import GameStatus, Platform, ReleaseStatus
from app.db.loaders import load_releases
from app.db.models import Game, GameRating, LibraryEntry, PlaySession, User
from app.db.store import Store, run_transaction
from app.modules.commerce.service import is_studio_owner
from app.modules.ratings.schemas import CannotRateReason, MyRatingOut, summarize

_PLAYABLE = (Platform.WEB, Platform.DESKTOP)


async def published_game(session: Store, game_id: uuid.UUID) -> Game | None:
    game = await session.get(Game, game_id)
    if game is None or game.status != GameStatus.PUBLISHED:
        return None
    await load_releases(session, [game])
    return game


async def cannot_rate_reason(session: Store, user: User, game: Game) -> CannotRateReason | None:
    """Só avalia quem jogou; quem faz o jogo não o avalia.

    "Jogou" = tem pelo menos uma sessão. Jogos só de telemóvel ou alojados no site do
    estúdio não têm sessões (correm fora do Loengo): aí basta tê-lo na biblioteca.
    """
    if await is_studio_owner(session, user, game):
        return "own_game"
    played = await session.query(PlaySession).eq(user_id=user.id, game_id=game.id).exists()
    if played:
        return None
    # Web alojado fora (store_url) também não tem sessões: conta como as lojas.
    playable_here = any(
        r.platform in _PLAYABLE and r.status == ReleaseStatus.ACTIVE and r.store_url is None
        for r in game.releases
    )
    if not playable_here:
        in_library = await session.query(LibraryEntry).eq(user_id=user.id, game_id=game.id).exists()
        if in_library:
            return None
    return "not_played"


async def my_rating(session: Store, user: User, game: Game) -> MyRatingOut:
    rating = await session.query(GameRating).eq(user_id=user.id, game_id=game.id).first()
    score = rating.score if rating else None
    reason = await cannot_rate_reason(session, user, game)
    return MyRatingOut(
        summary=summarize(game.rating_count, game.rating_total),
        score=score,
        can_rate=reason is None,
        reason=reason,
    )


async def _change(session: Store, user: User, game: Game, score: int | None) -> None:
    """Grava (ou apaga, com score=None) a avaliação e atualiza os totais do jogo na mesma
    transação: os totais nunca se dessincronizam, mesmo com avaliações simultâneas."""

    async def apply(tx: Store) -> None:
        current = await tx.get(Game, game.id)
        assert current is not None
        existing = await tx.query(GameRating).eq(user_id=user.id, game_id=game.id).first()
        if score is None:
            if existing is not None:
                tx.delete(existing)
                current.rating_count -= 1
                current.rating_total -= existing.score
        elif existing is None:
            tx.add(GameRating(user_id=user.id, game_id=game.id, score=score))
            current.rating_count += 1
            current.rating_total += score
        elif existing.score != score:
            current.rating_total += score - existing.score
            existing.score = score

    await run_transaction(session.client, apply)
    await session.refresh(game)


async def rate(session: Store, user: User, game: Game, score: int) -> None:
    await _change(session, user, game, score)


async def unrate(session: Store, user: User, game: Game) -> None:
    await _change(session, user, game, None)
