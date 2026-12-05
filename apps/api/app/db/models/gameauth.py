"""Entrar com Loengo: os jogos identificam o jogador através da conta Loengo (OAuth 2.0 + PKCE).

- OAuthCode: código de autorização de uso único (só o hash é guardado), válido minutos.
- GameLoginGrant: o jogador já autorizou este jogo; da próxima vez não se pergunta outra vez.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, UUIDPkMixin


class OAuthCode(UUIDPkMixin, CreatedAtMixin, Base):
    __tablename__ = "oauth_codes"

    code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    game_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    redirect_uri: Mapped[str] = mapped_column(String(2048))
    code_challenge: Mapped[str] = mapped_column(String(128))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class GameLoginGrant(UUIDPkMixin, CreatedAtMixin, Base):
    __tablename__ = "game_login_grants"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    game_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"))

    __table_args__ = (UniqueConstraint("user_id", "game_id"),)
