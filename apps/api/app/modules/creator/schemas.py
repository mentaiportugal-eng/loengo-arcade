import uuid
from datetime import datetime
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.core.paths import is_safe_relative_path
from app.db.enums import (
    BuildChannel,
    CpuArch,
    GameStatus,
    MembershipStatus,
    OperatingSystem,
    Platform,
    ReleaseStatus,
    ReviewStatus,
    ScanStatus,
    UploadStatus,
)
from app.modules.catalog.schemas import SLUG_PATTERN
from app.modules.gamelogin.service import is_valid_redirect_uri

Slug = Annotated[str, StringConstraints(pattern=SLUG_PATTERN, max_length=63)]
Text = Annotated[str, StringConstraints(strip_whitespace=True)]
ShortTag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]
HttpsUrl = Annotated[str, StringConstraints(pattern=r"^https://[^\s]+$", max_length=2048)]
Version = Annotated[str, StringConstraints(pattern=r"^[0-9A-Za-z][0-9A-Za-z.+-]{0,63}$")]
RelPath = Annotated[str, Field(max_length=512)]

_PLATFORM_OS = {
    Platform.WEB: {OperatingSystem.ANY},
    Platform.DESKTOP: {OperatingSystem.WINDOWS, OperatingSystem.LINUX, OperatingSystem.MACOS},
    Platform.MOBILE: {OperatingSystem.ANDROID, OperatingSystem.IOS, OperatingSystem.ANY},
}


# --- Estúdios e jogos -----------------------------------------------------------


class StudioIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
    slug: Slug


class StudioOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    verified: bool
    # Estúdio pessoal: jogos publicados em nome próprio.
    personal: bool = False


class MyStudioOut(StudioOut):
    """Estúdio do criador, com o papel dele e (para o dono) os pedidos por decidir."""

    role: Literal["owner", "member"]
    pending_requests: int = 0


class JoinStudioIn(BaseModel):
    studio_slug: Slug
    message: Annotated[Text, Field(max_length=500)] = ""


class MembershipOut(BaseModel):
    """Pedido/pertença do próprio criador a um estúdio de outra conta."""

    studio: StudioOut
    status: MembershipStatus
    message: str
    created_at: datetime
    decided_at: datetime | None


class StudioMemberOut(BaseModel):
    """Para o dono: quem pediu para entrar ou já é membro."""

    user_id: uuid.UUID
    display_name: str
    email: str
    status: MembershipStatus
    message: str
    created_at: datetime
    decided_at: datetime | None


# Subdomínios do domínio de jogos usados pela própria plataforma.
RESERVED_SLUGS = frozenset({"preview", "www", "api", "admin", "cdn", "static", "assets", "play"})


class GameCreateIn(BaseModel):
    # Sem estúdio: o jogo é publicado em nome próprio (estúdio pessoal, criado se faltar).
    studio_id: uuid.UUID | None = None
    slug: Slug
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
    short_description: Annotated[Text, Field(max_length=280)] = ""
    description: Annotated[Text, Field(max_length=10_000)] = ""
    genres: Annotated[list[ShortTag], Field(max_length=10)] = []
    tags: Annotated[list[ShortTag], Field(max_length=20)] = []

    @model_validator(mode="after")
    def _not_reserved(self) -> Self:
        if self.slug in RESERVED_SLUGS:
            raise ValueError(f"slug '{self.slug}' is reserved")
        return self


class GameUpdateIn(BaseModel):
    title: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
        | None
    ) = None
    short_description: Annotated[Text, Field(max_length=280)] | None = None
    description: Annotated[Text, Field(max_length=10_000)] | None = None
    genres: Annotated[list[ShortTag], Field(max_length=10)] | None = None
    tags: Annotated[list[ShortTag], Field(max_length=20)] | None = None
    # Cêntimos de Kwanza: 0 = grátis; pago = entre 50 Kz e 1 000 000 Kz.
    price_minor: Annotated[int, Field(ge=0, le=100_000_000)] | None = None

    @model_validator(mode="after")
    def _price(self) -> Self:
        if self.price_minor is not None and 0 < self.price_minor < MIN_PRICE_MINOR:
            raise ValueError("a paid game must cost at least 50 Kz")
        return self


MIN_PRICE_MINOR = 5_000


# --- Releases -------------------------------------------------------------------


class ReleaseIn(BaseModel):
    platform: Platform
    os: OperatingSystem
    store_url: HttpsUrl | None = None
    package_id: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9._]{1,255}$")] | None = None
    app_store_id: Annotated[str, StringConstraints(pattern=r"^\d{1,32}$")] | None = None
    min_requirements: Annotated[dict[str, str | int], Field(max_length=20)] | None = None

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.os not in _PLATFORM_OS[self.platform]:
            raise ValueError(f"os '{self.os}' is not valid for platform '{self.platform}'")
        if self.platform == Platform.MOBILE and not self.store_url:
            raise ValueError("mobile releases require store_url")
        # Desktop: store_url = link de download do instalador (site do estúdio, GitHub…);
        # sem ele, a release recebe builds para o Loengo Launcher.
        if self.platform == Platform.WEB and self.store_url:
            raise ValueError("store_url is not valid for web releases")
        if self.platform != Platform.MOBILE and (self.package_id or self.app_store_id):
            raise ValueError("store fields are only valid for mobile releases")
        return self


class ReleaseUpdateIn(BaseModel):
    store_url: HttpsUrl | None = None
    min_requirements: Annotated[dict[str, str | int], Field(max_length=20)] | None = None
    status: Literal[ReleaseStatus.ACTIVE, ReleaseStatus.DISABLED] | None = None


class BuildOut(BaseModel):
    id: uuid.UUID
    version: str
    arch: CpuArch | None
    review_status: ReviewStatus
    scan_status: ScanStatus
    review_note: str | None
    total_size: int
    file_count: int
    created_at: datetime
    published_at: datetime | None
    channel: BuildChannel
    # Build ativa do seu canal (estável: current_build_id; beta: beta_build_id).
    is_current: bool
    # Jogos web: URL para testar a build antes/depois da aprovação.
    preview_url: str | None


class UploadOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    release_id: uuid.UUID
    version: str
    status: UploadStatus
    declared_size: int
    error: str | None
    detail: str | None
    build_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class DevReleaseOut(BaseModel):
    id: uuid.UUID
    platform: Platform
    os: OperatingSystem
    status: ReleaseStatus
    store_url: str | None
    package_id: str | None
    app_store_id: str | None
    min_requirements: dict[str, Any] | None
    builds: list[BuildOut]
    uploads: list[UploadOut]


class DevGameSummary(BaseModel):
    id: uuid.UUID
    slug: str
    title: str
    status: GameStatus
    studio: StudioOut
    platforms: list[Platform]
    cover_url: str | None = None


class DevGameOut(BaseModel):
    id: uuid.UUID
    slug: str
    title: str
    short_description: str
    description: str
    cover_url: str | None = None
    banner_url: str | None = None
    genres: list[str]
    tags: list[str]
    status: GameStatus
    review_note: str | None
    published_at: datetime | None
    price_minor: int
    currency: str
    studio: StudioOut
    releases: list[DevReleaseOut]
    # Entrar com Loengo: o client_id é o id do jogo; estes são os redirects autorizados.
    login_redirect_uris: list[str]
    # Suspenso pela equipa Loengo (com o motivo, para o estúdio saber o que corrigir).
    login_suspended: bool = False
    login_suspended_reason: str | None = None


class LoginSettingsIn(BaseModel):
    """Entrar com Loengo: para onde o jogo pode receber o código (correspondência exata)."""

    redirect_uris: Annotated[list[Annotated[str, Field(max_length=2048)]], Field(max_length=10)]

    @model_validator(mode="after")
    def _uris(self) -> Self:
        for uri in self.redirect_uris:
            if not is_valid_redirect_uri(uri):
                raise ValueError(f"redirect_uri must be https (or http on localhost): {uri!r}")
        self.redirect_uris = list(dict.fromkeys(self.redirect_uris))
        return self


# --- Uploads --------------------------------------------------------------------


class UploadCreateIn(BaseModel):
    version: Version
    size: Annotated[int, Field(ge=1)]
    # Web
    entry_path: RelPath = "index.html"
    requires_cross_origin_isolation: bool = False
    # Desktop
    executable: RelPath | None = None
    args: Annotated[list[Annotated[str, Field(max_length=1024)]], Field(max_length=64)] = []
    working_dir: RelPath = "."
    arch: CpuArch = CpuArch.X86_64
    # Só Desktop: "beta" publica para quem ativou as betas do jogo.
    channel: BuildChannel = BuildChannel.STABLE

    @model_validator(mode="after")
    def _paths(self) -> Self:
        for value in (self.entry_path, self.executable):
            if value is not None and not is_safe_relative_path(value):
                raise ValueError(f"unsafe path: {value!r}")
        if self.working_dir != "." and not is_safe_relative_path(self.working_dir):
            raise ValueError(f"unsafe working_dir: {self.working_dir!r}")
        return self


class UploadCreatedOut(BaseModel):
    upload: UploadOut
    part_size: int
    part_count: int


class PartsIn(BaseModel):
    part_numbers: Annotated[
        list[Annotated[int, Field(ge=1, le=10_000)]], Field(min_length=1, max_length=100)
    ]


class UploadedPart(BaseModel):
    part_number: int
    size: int


class UploadProgressOut(BaseModel):
    """Estado para retomar um upload: que partes o storage já tem."""

    upload: UploadOut
    part_size: int
    part_count: int
    uploaded_parts: list[UploadedPart]


class PartsOut(BaseModel):
    urls: dict[str, str]
    expires_in: int


# --- Revisão (admin) --------------------------------------------------------------


class ReviewIn(BaseModel):
    decision: Literal["approve", "reject"]
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None = None
    # Builds: tornar ativa ao aprovar.
    activate: bool = True

    @model_validator(mode="after")
    def _note_on_reject(self) -> Self:
        if self.decision == "reject" and not self.note:
            raise ValueError("a note is required when rejecting")
        return self


class ReviewBuildItem(BaseModel):
    game_id: uuid.UUID
    game_slug: str
    game_title: str
    platform: Platform
    os: OperatingSystem
    build: BuildOut


class ReviewGameItem(BaseModel):
    id: uuid.UUID
    slug: str
    title: str
    studio: StudioOut
    owner_email: str
    platforms: list[Platform]
    updated_at: datetime


class ReviewQueueOut(BaseModel):
    games: list[ReviewGameItem]
    builds: list[ReviewBuildItem]
