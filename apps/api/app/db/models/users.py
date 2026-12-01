import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, TimestampMixin, UUIDPkMixin, str_enum
from app.db.enums import UserRole


class User(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(320))
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(64))
    role: Mapped[UserRole] = mapped_column(
        str_enum(UserRole, "user_role"), default=UserRole.PLAYER, server_default=UserRole.PLAYER
    )
    country: Mapped[str] = mapped_column(String(2), default="AO", server_default="AO")

    __table_args__ = (
        # Unicidade de email sem depender da extensão citext.
        Index("uq_users_email_lower", func.lower(text("email")), unique=True),
    )


class Studio(UUIDPkMixin, TimestampMixin, Base):
    """Estúdio/criador que publica jogos. Um utilizador pode ser dono de vários."""

    __tablename__ = "studios"

    name: Mapped[str] = mapped_column(String(120))
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))


class RefreshToken(UUIDPkMixin, CreatedAtMixin, Base):
    """Refresh tokens com rotação. Guarda-se apenas o hash SHA-256 do token."""

    __tablename__ = "refresh_tokens"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    device_name: Mapped[str | None] = mapped_column(String(120))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Permite detetar reutilização de um token já rodado (revoga a cadeia inteira).
    replaced_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("refresh_tokens.id", ondelete="SET NULL")
    )
