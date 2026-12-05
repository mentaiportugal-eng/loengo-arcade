import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentUser, DbSession
from app.db.enums import GameStatus, LibrarySource
from app.db.models import Game, LibraryEntry
from app.modules.catalog.schemas import GameSummary
from app.modules.catalog.service import to_summary
from app.modules.commerce.service import grant, is_studio_owner, owns_game
from app.modules.playtime import service as playtime

router = APIRouter(prefix="/v1/library", tags=["library"])


class LibraryEntryOut(BaseModel):
    game: GameSummary
    source: LibrarySource
    added_at: datetime
    last_played_at: datetime | None
    total_playtime_s: int
    beta_opt_in: bool


class BetaOptInIn(BaseModel):
    enabled: bool


@router.get("", operation_id="listLibrary")
async def list_library(user: CurrentUser, session: DbSession) -> list[LibraryEntryOut]:
    rows = await session.execute(
        select(LibraryEntry, Game)
        .join(Game, Game.id == LibraryEntry.game_id)
        .where(
            LibraryEntry.user_id == user.id,
            LibraryEntry.hidden.is_(False),
            Game.status == GameStatus.PUBLISHED,
        )
        .options(selectinload(Game.releases))
        .order_by(LibraryEntry.added_at.desc())
    )
    pairs = rows.all()
    stats = await playtime.per_game(session, user.id, [game.id for _, game in pairs])
    out = []
    for entry, game in pairs:
        stat = stats.get(game.id)
        out.append(
            LibraryEntryOut(
                game=to_summary(game),
                source=entry.source,
                added_at=entry.added_at,
                last_played_at=stat.last_played_at if stat else None,
                total_playtime_s=stat.total_s if stat else 0,
                beta_opt_in=entry.beta_opt_in,
            )
        )
    # Jogados mais recentemente primeiro (como na consola); nunca jogados no fim.
    out.sort(
        key=lambda e: (e.last_played_at is not None, e.last_played_at or e.added_at), reverse=True
    )
    return out


@router.put(
    "/{game_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="addToLibrary",
    responses={
        402: {"description": "payment_required"},
        404: {"description": "game_not_found"},
    },
)
async def add_to_library(game_id: uuid.UUID, user: CurrentUser, session: DbSession) -> Response:
    """Idempotente: adicionar um jogo que já está na biblioteca não faz nada.

    Jogos pagos só entram pela compra (POST /v1/games/{id}/orders); o dono do estúdio
    recebe-os sem pagar (source=dev).
    """
    game = await session.scalar(
        select(Game).where(Game.id == game_id, Game.status == GameStatus.PUBLISHED)
    )
    if game is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="game_not_found")
    if game.is_paid and not await owns_game(session, user, game):
        if not await is_studio_owner(session, user, game):
            raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, detail="payment_required")
        await grant(session, user.id, game.id, LibrarySource.DEV)
        await session.commit()
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    await session.execute(
        insert(LibraryEntry)
        .values(id=uuid.uuid4(), user_id=user.id, game_id=game_id)
        .on_conflict_do_update(
            index_elements=[LibraryEntry.user_id, LibraryEntry.game_id],
            set_={"hidden": False},
        )
    )
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/{game_id}", status_code=status.HTTP_204_NO_CONTENT, operation_id="removeFromLibrary"
)
async def remove_from_library(
    game_id: uuid.UUID, user: CurrentUser, session: DbSession
) -> Response:
    await session.execute(
        delete(LibraryEntry).where(LibraryEntry.user_id == user.id, LibraryEntry.game_id == game_id)
    )
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put(
    "/{game_id}/beta",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="setBetaOptIn",
    responses={404: {"description": "not_in_library"}},
)
async def set_beta_opt_in(
    game_id: uuid.UUID, body: BetaOptInIn, user: CurrentUser, session: DbSession
) -> Response:
    """Ativa/desativa as builds beta deste jogo (Desktop). Aplica-se na próxima atualização."""
    result = await session.execute(
        update(LibraryEntry)
        .where(LibraryEntry.user_id == user.id, LibraryEntry.game_id == game_id)
        .values(beta_opt_in=body.enabled)
        .returning(LibraryEntry.id)
    )
    if result.scalar_one_or_none() is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="not_in_library")
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
