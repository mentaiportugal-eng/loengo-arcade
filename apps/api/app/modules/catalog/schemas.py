import uuid
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from app.db.enums import CpuArch, OperatingSystem, Platform
from app.modules.ratings.schemas import RatingSummary

# Slugs são usados como subdomínio dos jogos web: têm de ser labels DNS válidos.
SLUG_PATTERN = r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$"
Slug = Annotated[str, Field(pattern=SLUG_PATTERN, max_length=63)]

StoreKind = Literal["google_play", "app_store", "external"]


class StudioRef(BaseModel):
    name: str
    slug: str
    verified: bool = False


class GameSummary(BaseModel):
    id: uuid.UUID
    slug: str
    title: str
    short_description: str
    cover_url: str | None
    banner_url: str | None = None
    studio: StudioRef
    genres: list[str]
    platforms: list[Platform]
    # Preço em unidades mínimas (cêntimos de Kwanza); 0 = grátis.
    price_minor: int
    currency: str
    rating: RatingSummary
    # A versão web abre no site do estúdio (sem botão "Jogar no browser" no cartão).
    external_web: bool = False


class GamePage(BaseModel):
    items: list[GameSummary]
    total: int
    limit: int
    offset: int


class WebReleaseOut(BaseModel):
    platform: Literal["web"] = "web"
    id: uuid.UUID
    version: str | None
    # null quando não existe build aprovada e ativa, ou se o jogo for pago (nesse caso,
    # quem o tem pede um URL assinado em GET /v1/games/{slug}/play).
    play_url: str | None
    requires_cross_origin_isolation: bool
    # Jogo web alojado no site do estúdio (o site não deixa ser embebido num iframe):
    # - external_url: link /r/{id} da API (conta o clique e redireciona), para o browser;
    # - site_url: o site em si, que o launcher abre numa janela própria (com sessão de jogo);
    # - external_host: o domínio, para dizer ao jogador para onde vai.
    external_url: str | None = None
    site_url: str | None = None
    external_host: str | None = None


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
    # Instalador fora do Loengo (o launcher não o instala): link /r/{id} da API, que conta
    # o clique e redireciona, e o domínio de destino.
    download_url: str | None = None
    download_host: str | None = None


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
    banner_url: str | None = None
    # Jogadores distintos (com conta) e partidas (vezes que foi aberto, com ou sem conta).
    players: int = 0
    plays: int = 0
    genres: list[str]
    tags: list[str]
    age_rating: str | None
    screenshots: list[dict[str, Any]]
    studio: StudioRef
    releases: list[ReleaseOut]
    price_minor: int
    currency: str
    rating: RatingSummary


class PlayAccessOut(BaseModel):
    play_url: str
    # Segundos até o URL expirar (null: URL público de um jogo grátis).
    expires_in: int | None
