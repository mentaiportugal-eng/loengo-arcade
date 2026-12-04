import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, UUIDPkMixin, str_enum
from app.db.enums import LibrarySource, OperatingSystem, SessionClient, SessionEndReason


class LibraryEntry(UUIDPkMixin, Base):
    __tablename__ = "library_entries"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    game_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("games.id", ondelete="CASCADE"), index=True
    )
    source: Mapped[LibrarySource] = mapped_column(
        str_enum(LibrarySource, "library_source"),
        default=LibrarySource.FREE_CLAIM,
        server_default=LibrarySource.FREE_CLAIM,
    )
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_played_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    total_playtime_s: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    hidden: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    # Recebe builds do canal beta (quando mais recentes do que a estável).
    beta_opt_in: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))

    __table_args__ = (UniqueConstraint("user_id", "game_id"),)


class PlaySession(UUIDPkMixin, Base):
    """Sessão de jogo (web, webview do launcher ou processo nativo).

    Sessões sem heartbeat há mais de N minutos são fechadas por um job
    com end_reason='timeout' (índice parcial ix_play_sessions_open).
    """

    __tablename__ = "play_sessions"

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )  # NULL = jogador anónimo na web
    game_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("games.id", ondelete="CASCADE"), index=True
    )
    release_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("platform_releases.id", ondelete="CASCADE")
    )
    build_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("game_builds.id", ondelete="SET NULL")
    )
    client: Mapped[SessionClient] = mapped_column(str_enum(SessionClient, "session_client"))
    client_version: Mapped[str | None] = mapped_column(String(32))
    os: Mapped[OperatingSystem | None] = mapped_column(str_enum(OperatingSystem, "session_os"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_heartbeat_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_s: Mapped[int | None] = mapped_column(Integer)
    exit_code: Mapped[int | None] = mapped_column(Integer)
    end_reason: Mapped[SessionEndReason | None] = mapped_column(
        str_enum(SessionEndReason, "session_end_reason")
    )

    __table_args__ = (
        Index("ix_play_sessions_user_started", "user_id", "started_at"),
        Index(
            "ix_play_sessions_open",
            "last_heartbeat_at",
            postgresql_where=text("ended_at IS NULL"),
        ),
        CheckConstraint("duration_s IS NULL OR duration_s >= 0", name="non_negative_duration"),
        CheckConstraint("(ended_at IS NULL) = (end_reason IS NULL)", name="ended_has_reason"),
    )


class OutboundClick(UUIDPkMixin, CreatedAtMixin, Base):
    """Clique num link externo (lojas mobile) via GET /r/{release_id}."""

    __tablename__ = "outbound_clicks"

    release_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("platform_releases.id", ondelete="CASCADE")
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    user_agent: Mapped[str | None] = mapped_column(String(512))

    __table_args__ = (Index("ix_outbound_clicks_release_created", "release_id", "created_at"),)
