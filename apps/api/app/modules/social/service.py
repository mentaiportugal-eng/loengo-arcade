"""Seguir estúdios, géneros favoritos e avisos de jogos novos."""

import logging
import uuid

from app.db.enums import GameStatus, MembershipStatus
from app.db.models import Game, Notification, Studio, StudioFollow, StudioMember, User
from app.db.models.social import NotificationReason
from app.db.store import Store, get_client

log = logging.getLogger("loengo.social")

# Escritas por lote (o Firestore aceita até 500 por commit).
BATCH = 400


def normalize_genre(genre: str) -> str:
    return " ".join(genre.split()).lower()


async def recipients(session: Store, game: Game) -> dict[uuid.UUID, list[NotificationReason]]:
    """Quem segue o estúdio e quem tem um dos géneros do jogo nos favoritos, sem a equipa."""
    found: dict[uuid.UUID, list[NotificationReason]] = {}
    for follow in await session.query(StudioFollow).eq(studio_id=game.studio_id).all():
        found.setdefault(follow.user_id, []).append("studio")
    genres = sorted({normalize_genre(g) for g in game.genres if g.strip()})
    if genres:
        fans = (
            await session.query(User).where("favorite_genres", "array_contains_any", genres).all()
        )
        for user in fans:
            found.setdefault(user.id, []).append("genre")

    studio = await session.get(Studio, game.studio_id)
    team = {studio.owner_id} if studio else set()
    members = await (
        session.query(StudioMember)
        .eq(studio_id=game.studio_id, status=MembershipStatus.ACTIVE)
        .all()
    )
    team |= {m.user_id for m in members}
    return {uid: reasons for uid, reasons in found.items() if uid not in team}


async def notify_new_game(game_id: uuid.UUID, session: Store | None = None) -> int:
    """Cria um aviso por destinatário. Chamado depois de o jogo ser publicado pela 1.ª vez.

    Falhas aqui não podem desfazer a publicação: quem chama regista o erro e segue.
    """
    session = session or Store(get_client())
    game = await session.get(Game, game_id)
    if game is None or game.status != GameStatus.PUBLISHED:
        return 0
    studio = await session.get(Studio, game.studio_id)
    if studio is None:
        return 0
    # Idempotente: quem já foi avisado deste jogo não volta a ser.
    already = {n.user_id for n in await session.query(Notification).eq(game_id=game.id).all()}
    targets = [
        (uid, r) for uid, r in (await recipients(session, game)).items() if uid not in already
    ]
    genres = sorted({normalize_genre(g) for g in game.genres})
    for start in range(0, len(targets), BATCH):
        for user_id, reasons in targets[start : start + BATCH]:
            session.add(
                Notification(
                    user_id=user_id,
                    game_id=game.id,
                    game_slug=game.slug,
                    game_title=game.title,
                    cover_url=game.cover_url,
                    studio_name=studio.name,
                    studio_slug=studio.slug,
                    reasons=reasons,
                    genres=genres,
                )
            )
        await session.commit()
    log.info("new_game notifications", extra={"game": game.slug, "count": len(targets)})
    return len(targets)


async def safe_notify_new_game(game_id: uuid.UUID) -> None:
    try:
        await notify_new_game(game_id)
    except Exception:  # o jogo já está publicado; os avisos não podem falhar o pedido
        log.exception("new_game notifications failed", extra={"game_id": str(game_id)})
