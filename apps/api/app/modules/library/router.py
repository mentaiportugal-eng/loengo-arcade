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
        .order_by(LibraryEntry.last_played_at.desc().nulls_last(), LibraryEntry.added_at.desc())
    )
    return [
        LibraryEntryOut(
            game=to_summary(game),
            source=entry.source,
            added_at=entry.added_at,
            last_played_at=entry.last_played_at,
            total_playtime_s=entry.total_playtime_s,
            beta_opt_in=entry.beta_opt_in,
        )
        for entry, game in rows
    ]


@router.put(
    "/{game_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="addToLibrary",
    responses={404: {"description": "game_not_found"}},
)
async def add_to_library(game_id: uuid.UUID, user: CurrentUser, session: DbSession) -> Response:
    """Idempotente: adicionar um jogo que já está na biblioteca não faz nada."""
    published = await session.scalar(
        select(Game.id).where(Game.id == game_id, Game.status == GameStatus.PUBLISHED)
    )
    if published is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="game_not_found")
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
