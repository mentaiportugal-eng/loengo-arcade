import uuid

from sqlalchemy import CheckConstraint, ForeignKey, SmallInteger, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPkMixin


class GameRating(UUIDPkMixin, TimestampMixin, Base):
    """Avaliação de 1 a 5 de um jogador a um jogo (uma por jogador e jogo, alterável).

    Os totais ficam desnormalizados em games.rating_count/rating_total, atualizados na mesma
    transação (com o jogo bloqueado), para o catálogo não ter de agregar a cada listagem.
    """

    __tablename__ = "game_ratings"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    game_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("games.id", ondelete="CASCADE"), index=True
    )
    score: Mapped[int] = mapped_column(SmallInteger)

    __table_args__ = (
        UniqueConstraint("user_id", "game_id"),
        CheckConstraint("score BETWEEN 1 AND 5", name="score_range"),
    )
