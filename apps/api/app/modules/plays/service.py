"""Quantas pessoas jogaram um jogo (jogadores distintos) e quantas vezes foi aberto (partidas).

- Jogadores: contas com sessão de jogo, ou que abriram um jogo alojado fora do Loengo.
- Partidas: sessões de jogo (com ou sem conta) e cliques em "Jogar" de jogos web externos.
Contagens por agregação do Firestore (sem contador num só documento, que não aguenta muitas
escritas por segundo).
"""

import contextlib
import uuid

from pydantic import BaseModel

from app.db.enums import Platform
from app.db.models import Game, GamePlayer, OutboundClick, PlatformRelease, PlaySession
from app.db.store import Store, UniqueViolation


class PlayCounts(BaseModel):
    players: int
    plays: int


async def mark_player(session: Store, user_id: uuid.UUID | None, game_id: uuid.UUID) -> None:
    """Regista o jogador na 1.ª vez. Chamar depois do commit principal (escrita própria)."""
    if user_id is None:
        return
    if await session.query(GamePlayer).eq(user_id=user_id, game_id=game_id).exists():
        return
    session.add(GamePlayer(user_id=user_id, game_id=game_id))
    with contextlib.suppress(UniqueViolation):  # outro pedido registou-o primeiro
        await session.commit()


async def play_counts(session: Store, game: Game) -> PlayCounts:
    players = await session.query(GamePlayer).eq(game_id=game.id).count()
    sessions = await session.query(PlaySession).eq(game_id=game.id).count()
    web = await session.query(PlatformRelease).eq(game_id=game.id, platform=Platform.WEB).all()
    external = [r.id for r in web if r.store_url]
    clicks = (
        await session.query(OutboundClick).where("release_id", "in", external).count()
        if external
        else 0
    )
    return PlayCounts(players=players, plays=sessions + clicks)
