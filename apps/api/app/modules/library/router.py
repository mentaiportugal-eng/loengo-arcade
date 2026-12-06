import contextlib
import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel

from app.api.deps import CurrentUser, DbSession
from app.db.enums import GameStatus, LibrarySource
from app.db.loaders import load_releases, load_studios
from app.db.models import Game, LibraryEntry
from app.db.store import UniqueViolation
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
    entries = await session.query(LibraryEntry).eq(user_id=user.id, hidden=False).all()
    games = await session.get_many(Game, {e.game_id for e in entries})
    pairs = [
        (entry, games[entry.game_id])
        for entry in sorted(entries, key=lambda e: e.added_at, reverse=True)
        if entry.game_id in games and games[entry.game_id].status == GameStatus.PUBLISHED
    ]
    await load_releases(session, [game for _, game in pairs])
    await load_studios(session, [game for _, game in pairs])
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
    game = await session.get(Game, game_id)
    if game is None or game.status != GameStatus.PUBLISHED:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="game_not_found")
    if game.is_paid and not await owns_game(session, user, game):
        if not await is_studio_owner(session, user, game):
            raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, detail="payment_required")
        await grant(session, user.id, game.id, LibrarySource.DEV)
        await session.commit()
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    entry = await session.query(LibraryEntry).eq(user_id=user.id, game_id=game_id).first()
    if entry is None:
        session.add(LibraryEntry(user_id=user.id, game_id=game_id))
    else:
        entry.hidden = False
    # Outro pedido simultâneo pode tê-lo adicionado primeiro: o resultado é o mesmo.
    with contextlib.suppress(UniqueViolation):
        await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/{game_id}", status_code=status.HTTP_204_NO_CONTENT, operation_id="removeFromLibrary"
)
async def remove_from_library(
    game_id: uuid.UUID, user: CurrentUser, session: DbSession
) -> Response:
    entry = await session.query(LibraryEntry).eq(user_id=user.id, game_id=game_id).first()
    if entry is not None:
        session.delete(entry)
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
    entry = await session.query(LibraryEntry).eq(user_id=user.id, game_id=game_id).first()
    if entry is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="not_in_library")
    entry.beta_opt_in = body.enabled
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
