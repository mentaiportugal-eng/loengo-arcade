import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from pydantic import Field, PrivateAttr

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
from app.db.store import CreatedDoc, NotLoadedError, TimestampedDoc

if TYPE_CHECKING:
    from app.db.models.users import Studio


class Game(TimestampedDoc):
    """Jogo lógico, independente de plataforma. Agrega N PlatformRelease."""

    collection = "games"

    studio_id: uuid.UUID
    slug: str
    title: str
    short_description: str = ""
    description: str = ""
    genres: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    # Entrar com Loengo: URLs para onde o jogo pode receber o código de autorização.
    login_redirect_uris: list[str] = Field(default_factory=list)
    # Suspenso por um admin (abuso): sem login novo e os tokens já emitidos deixam de valer.
    login_suspended_at: datetime | None = None
    login_suspended_reason: str | None = None
    age_rating: str | None = None
    # Capa vertical (3:4) dos cartões; banner largo (5:2) do destaque e da página do jogo.
    cover_url: str | None = None
    banner_url: str | None = None
    screenshots: list[dict[str, Any]] = Field(default_factory=list)
    status: GameStatus = GameStatus.DRAFT
    published_at: datetime | None = None
    # Nota da última revisão (ex.: motivo de rejeição), visível ao criador.
    review_note: str | None = None
    # Preço em unidades mínimas da moeda (cêntimos de Kwanza). 0 = grátis.
    price_minor: int = 0
    currency: str = "AOA"
    # Avaliações (1 a 5): contagem e soma, mantidas pelo módulo ratings (média = total/contagem).
    rating_count: int = 0
    rating_total: int = 0

    # Relações, carregadas em lote por app.db.loaders (load_releases, load_studios).
    _releases: list["PlatformRelease"] | None = PrivateAttr(default=None)
    _studio: "Studio | None" = PrivateAttr(default=None)

    @property
    def is_paid(self) -> bool:
        return self.price_minor > 0

    @property
    def releases(self) -> list["PlatformRelease"]:
        if self._releases is None:
            raise NotLoadedError("Game.releases")
        return self._releases

    @property
    def studio(self) -> "Studio":
        if self._studio is None:
            raise NotLoadedError("Game.studio")
        return self._studio

    def unique_keys(self) -> dict[str, str]:
        return {"slug": self.slug}


class PlatformRelease(TimestampedDoc):
    """Presença de um jogo numa plataforma/SO.

    - web:     os='any', aponta para a build ativa (current_build_id).
    - desktop: um registo por SO (windows/linux/macos), com builds e requisitos.
    - mobile:  sem builds; apenas links de loja (store_url obrigatório).
    """

    collection = "platform_releases"

    game_id: uuid.UUID
    platform: Platform
    os: OperatingSystem
    current_build_id: uuid.UUID | None = None
    # Desktop: build do canal beta (opt-in por jogador). None = sem beta em curso.
    beta_build_id: uuid.UUID | None = None
    store_url: str | None = None
    package_id: str | None = None  # Android applicationId
    app_store_id: str | None = None  # iOS numeric id
    min_requirements: dict[str, Any] | None = None
    status: ReleaseStatus = ReleaseStatus.DRAFT

    # Relações, carregadas em lote por app.db.loaders.load_builds.
    _builds_loaded: bool = PrivateAttr(default=False)
    _current_build: "GameBuild | None" = PrivateAttr(default=None)
    _beta_build: "GameBuild | None" = PrivateAttr(default=None)

    @property
    def current_build(self) -> "GameBuild | None":
        if not self._builds_loaded:
            raise NotLoadedError("PlatformRelease.current_build")
        return self._current_build

    @property
    def beta_build(self) -> "GameBuild | None":
        if not self._builds_loaded:
            raise NotLoadedError("PlatformRelease.beta_build")
        return self._beta_build

    def set_builds(self, current: "GameBuild | None", beta: "GameBuild | None") -> None:
        self._current_build, self._beta_build, self._builds_loaded = current, beta, True

    def unique_keys(self) -> dict[str, str]:
        return {"platform_os": f"{self.game_id}|{self.platform}|{self.os}"}


class GameBuild(CreatedDoc):
    """Versão concreta de uma release web ou desktop."""

    collection = "game_builds"

    release_id: uuid.UUID
    version: str
    channel: BuildChannel = BuildChannel.STABLE
    arch: CpuArch | None = None
    storage_prefix: str
    entry_path: str
    total_size: int = 0
    file_count: int = 0
    manifest: dict[str, Any] | None = None
    manifest_sig: str | None = None
    sig_key_id: str | None = None
    requires_cross_origin_isolation: bool = False
    scan_status: ScanStatus = ScanStatus.PENDING
    review_status: ReviewStatus = ReviewStatus.PENDING
    changelog: str | None = None
    uploaded_by: uuid.UUID | None = None
    published_at: datetime | None = None
    review_note: str | None = None

    def unique_keys(self) -> dict[str, str]:
        # arch é None em builds web e conta como valor (NULLS NOT DISTINCT).
        return {"version": f"{self.release_id}|{self.version}|{self.channel}|{self.arch}"}
