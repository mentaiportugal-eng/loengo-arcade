import uuid
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from app.db.enums import CpuArch, OperatingSystem, Platform

# Slugs são usados como subdomínio dos jogos web: têm de ser labels DNS válidos.
SLUG_PATTERN = r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$"
Slug = Annotated[str, Field(pattern=SLUG_PATTERN, max_length=63)]

StoreKind = Literal["google_play", "app_store", "external"]


class StudioRef(BaseModel):
    name: str
    slug: str


class GameSummary(BaseModel):
    id: uuid.UUID
    slug: str
    title: str
    short_description: str
    cover_url: str | None
    genres: list[str]
    platforms: list[Platform]


class GamePage(BaseModel):
    items: list[GameSummary]
    total: int
    limit: int
    offset: int


class WebReleaseOut(BaseModel):
    platform: Literal["web"] = "web"
    id: uuid.UUID
    version: str | None
    # null quando não existe build aprovada e ativa.
    play_url: str | None
    requires_cross_origin_isolation: bool


class DesktopReleaseOut(BaseModel):
    platform: Literal["desktop"] = "desktop"
    id: uuid.UUID
    os: OperatingSystem
    version: str | None
    arch: CpuArch | None
    # Bytes a descarregar na instalação completa (null sem build instalável).
    download_size: int | None
    # Versão do canal beta (para jogadores que a ativem na biblioteca), se houver.
    beta_version: str | None = None
    min_requirements: dict[str, Any] | None


class MobileReleaseOut(BaseModel):
    platform: Literal["mobile"] = "mobile"
    id: uuid.UUID
    os: OperatingSystem
    store: StoreKind
    # Passa sempre pela API (/r/{id}) para contar cliques; a API redireciona para a loja.
    redirect_url: str


ReleaseOut = Annotated[
    WebReleaseOut | DesktopReleaseOut | MobileReleaseOut, Field(discriminator="platform")
]


class GameDetail(BaseModel):
    id: uuid.UUID
    slug: str
    title: str
    short_description: str
    description: str
    cover_url: str | None
    genres: list[str]
    tags: list[str]
    age_rating: str | None
    screenshots: list[dict[str, Any]]
    studio: StudioRef
    releases: list[ReleaseOut]
