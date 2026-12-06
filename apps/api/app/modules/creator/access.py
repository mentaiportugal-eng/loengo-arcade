"""Quem pode gerir os jogos de um estúdio: o dono e os membros aceites.

Só o dono gere os membros (aceitar, recusar, remover). Usado também fora do portal de criadores
(biblioteca, avaliações, login nos jogos), por isso só depende dos modelos.
"""

import uuid
from typing import Literal

from app.db.enums import MembershipStatus
from app.db.models import Game, Studio, StudioMember, User
from app.db.store import Store

StudioRole = Literal["owner", "member"]


async def studio_role(session: Store, user: User, studio: Studio) -> StudioRole | None:
    if studio.owner_id == user.id:
        return "owner"
    member = (
        await session.query(StudioMember)
        .eq(studio_id=studio.id, user_id=user.id, status=MembershipStatus.ACTIVE)
        .first()
    )
    return "member" if member else None


async def my_studios(session: Store, user: User) -> list[tuple[Studio, StudioRole]]:
    """Estúdios de que é dono ou membro ativo, por nome (o pessoal primeiro)."""
    owned = await session.query(Studio).eq(owner_id=user.id).all()
    memberships = (
        await session.query(StudioMember).eq(user_id=user.id, status=MembershipStatus.ACTIVE).all()
    )
    joined = await session.get_many(Studio, [m.studio_id for m in memberships])
    result: list[tuple[Studio, StudioRole]] = [(s, "owner") for s in owned]
    result += [(s, "member") for s in joined.values() if s.owner_id != user.id]
    result.sort(key=lambda pair: (not pair[0].personal, pair[0].name.lower()))
    return result


async def can_manage_studio(session: Store, user: User, studio_id: uuid.UUID) -> bool:
    studio = await session.get(Studio, studio_id)
    return studio is not None and await studio_role(session, user, studio) is not None


async def is_game_team(session: Store, user: User, game: Game) -> bool:
    """Faz parte da equipa que publica o jogo (dono ou membro do estúdio)."""
    return await can_manage_studio(session, user, game.studio_id)
