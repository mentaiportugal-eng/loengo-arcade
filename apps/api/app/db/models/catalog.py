from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

if TYPE_CHECKING:
    from app.db.models.users import Studio

from app.db.base import Base, CreatedAtMixin, TimestampMixin, UUIDPkMixin, str_enum
from app.db.enums import (
    BuildChannel,
    CpuArch,
    GameStatus,
    OperatingSystem,
    Platform,
    ReleaseStatus,
    ReviewStatus,
    ScanStatus,
)


class Game(UUIDPkMixin, TimestampMixin, Base):
    """Jogo lógico, independente de plataforma. Agrega N PlatformRelease."""

    __tablename__ = "games"

    studio_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("studios.id", ondelete="RESTRICT"), index=True
    )
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    title: Mapped[str] = mapped_column(String(120))
    short_description: Mapped[str] = mapped_column(String(280), default="", server_default="")
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    genres: Mapped[list[str]] = mapped_column(
        ARRAY(String(32)), default=list, server_default=text("'{}'")
    )
    tags: Mapped[list[str]] = mapped_column(
        ARRAY(String(32)), default=list, server_default=text("'{}'")
    )
    # Entrar com Loengo: URLs para onde o jogo pode receber o código de autorização.
    login_redirect_uris: Mapped[list[str]] = mapped_column(
        ARRAY(String(2048)), default=list, server_default=text("'{}'")
    )
    # Suspenso por um admin (abuso): sem login novo e os tokens já emitidos deixam de valer.
    login_suspended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    login_suspended_reason: Mapped[str | None] = mapped_column(String(500))
    age_rating: Mapped[str | None] = mapped_column(String(16))
    cover_url: Mapped[str | None] = mapped_column(String(2048))
    screenshots: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )
    status: Mapped[GameStatus] = mapped_column(
        str_enum(GameStatus, "game_status"),
        default=GameStatus.DRAFT,
        server_default=GameStatus.DRAFT,
        index=True,
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Nota da última revisão (ex.: motivo de rejeição), visível ao criador.
    review_note: Mapped[str | None] = mapped_column(Text)
    # Preço em unidades mínimas da moeda (cêntimos de Kwanza). 0 = grátis.
    price_minor: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    currency: Mapped[str] = mapped_column(String(3), default="AOA", server_default="AOA")
    # Avaliações (1 a 5): contagem e soma, mantidas pelo módulo ratings (média = total/contagem).
    rating_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    rating_total: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    releases: Mapped[list[PlatformRelease]] = relationship(
        back_populates="game", cascade="all, delete-orphan", passive_deletes=True
    )
    # Muitos-para-um, sempre necessário nos cartões do catálogo: carregado com JOIN.
    studio: Mapped[Studio] = relationship(lazy="joined", innerjoin=True)

    __table_args__ = (
        CheckConstraint("price_minor >= 0", name="non_negative_price"),
        CheckConstraint("currency = 'AOA'", name="currency_aoa"),
        CheckConstraint(
            "rating_count >= 0 AND rating_total BETWEEN rating_count AND 5 * rating_count",
            name="rating_totals",
        ),
    )

    @property
    def is_paid(self) -> bool:
        return self.price_minor > 0


class PlatformRelease(UUIDPkMixin, TimestampMixin, Base):
    """Presença de um jogo numa plataforma/SO.

    - web:     os='any', aponta para a build ativa (current_build_id).
    - desktop: um registo por SO (windows/linux/macos), com builds e requisitos.
    - mobile:  sem builds; apenas links de loja (store_url obrigatório).
    """

    __tablename__ = "platform_releases"

    game_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"))
    platform: Mapped[Platform] = mapped_column(str_enum(Platform, "platform"))
    os: Mapped[OperatingSystem] = mapped_column(str_enum(OperatingSystem, "operating_system"))
    # FK circular com game_builds: criada com ALTER depois das duas tabelas existirem.
    current_build_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("game_builds.id", ondelete="SET NULL", use_alter=True)
    )
    # Desktop: build do canal beta (opt-in por jogador). NULL = sem beta em curso.
    beta_build_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("game_builds.id", ondelete="SET NULL", use_alter=True)
    )
    store_url: Mapped[str | None] = mapped_column(String(2048))
    package_id: Mapped[str | None] = mapped_column(String(255))  # Android applicationId
    app_store_id: Mapped[str | None] = mapped_column(String(32))  # iOS numeric id
    min_requirements: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    status: Mapped[ReleaseStatus] = mapped_column(
        str_enum(ReleaseStatus, "release_status"),
        default=ReleaseStatus.DRAFT,
        server_default=ReleaseStatus.DRAFT,
    )

    game: Mapped[Game] = relationship(back_populates="releases")
    builds: Mapped[list[GameBuild]] = relationship(
        back_populates="release",
        foreign_keys="GameBuild.release_id",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    current_build: Mapped[GameBuild | None] = relationship(
        foreign_keys=[current_build_id], post_update=True
    )
    beta_build: Mapped[GameBuild | None] = relationship(
        foreign_keys=[beta_build_id], post_update=True
    )

    __table_args__ = (
        UniqueConstraint("game_id", "platform", "os"),
        CheckConstraint(
            "(platform = 'web' AND os = 'any')"
            " OR (platform = 'desktop' AND os IN ('windows', 'linux', 'macos'))"
            " OR (platform = 'mobile' AND os IN ('android', 'ios', 'any'))",
            name="platform_os",
        ),
        CheckConstraint("platform <> 'mobile' OR store_url IS NOT NULL", name="mobile_store_url"),
        CheckConstraint("platform <> 'mobile' OR current_build_id IS NULL", name="mobile_no_build"),
        CheckConstraint("platform = 'desktop' OR beta_build_id IS NULL", name="beta_desktop_only"),
        CheckConstraint("store_url IS NULL OR store_url LIKE 'https://%'", name="store_url_https"),
    )


class GameBuild(UUIDPkMixin, CreatedAtMixin, Base):
    """Versão concreta de uma release web ou desktop."""

    __tablename__ = "game_builds"

    release_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("platform_releases.id", ondelete="CASCADE"), index=True
    )
    version: Mapped[str] = mapped_column(String(64))
    channel: Mapped[BuildChannel] = mapped_column(
        str_enum(BuildChannel, "build_channel"),
        default=BuildChannel.STABLE,
        server_default=BuildChannel.STABLE,
    )
    arch: Mapped[CpuArch | None] = mapped_column(str_enum(CpuArch, "cpu_arch"))
    storage_prefix: Mapped[str] = mapped_column(String(512))
    entry_path: Mapped[str] = mapped_column(String(512))
    total_size: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    file_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    manifest: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    manifest_sig: Mapped[str | None] = mapped_column(Text)
    sig_key_id: Mapped[str | None] = mapped_column(String(64))
    requires_cross_origin_isolation: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false")
    )
    scan_status: Mapped[ScanStatus] = mapped_column(
        str_enum(ScanStatus, "scan_status"),
        default=ScanStatus.PENDING,
        server_default=ScanStatus.PENDING,
    )
    review_status: Mapped[ReviewStatus] = mapped_column(
        str_enum(ReviewStatus, "review_status"),
        default=ReviewStatus.PENDING,
        server_default=ReviewStatus.PENDING,
    )
    changelog: Mapped[str | None] = mapped_column(Text)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str | None] = mapped_column(Text)

    release: Mapped[PlatformRelease] = relationship(
        back_populates="builds", foreign_keys=[release_id]
    )

    __table_args__ = (
        # arch é NULL em builds web: NULLS NOT DISTINCT (PG15+) mantém a unicidade.
        UniqueConstraint(
            "release_id", "version", "channel", "arch", postgresql_nulls_not_distinct=True
        ),
        CheckConstraint(
            "manifest_sig IS NULL OR (manifest IS NOT NULL AND sig_key_id IS NOT NULL)",
            name="signed_manifest",
        ),
        CheckConstraint("total_size >= 0 AND file_count >= 0", name="non_negative_sizes"),
    )
