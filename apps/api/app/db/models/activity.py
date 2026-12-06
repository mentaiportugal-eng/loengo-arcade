import uuid
from datetime import datetime

from pydantic import Field

from app.db.enums import LibrarySource, OperatingSystem, SessionClient, SessionEndReason
from app.db.store import CreatedDoc, Doc, utcnow


class LibraryEntry(Doc):
    collection = "library_entries"

    user_id: uuid.UUID
    game_id: uuid.UUID
    source: LibrarySource = LibrarySource.FREE_CLAIM
    added_at: datetime = Field(default_factory=utcnow)
    hidden: bool = False
    # Recebe builds do canal beta (quando mais recentes do que a estável).
    beta_opt_in: bool = False

    def unique_keys(self) -> dict[str, str]:
        return {"user_game": f"{self.user_id}|{self.game_id}"}


class PlaySession(Doc):
    """Sessão de jogo (web, webview do launcher ou processo nativo).

    Sessões sem heartbeat há mais de N minutos são fechadas pelo cron das sessões
    com end_reason='timeout'.
    """

    collection = "play_sessions"

    user_id: uuid.UUID | None = None  # None = jogador anónimo na web
    game_id: uuid.UUID
    release_id: uuid.UUID
    build_id: uuid.UUID | None = None
    client: SessionClient
    client_version: str | None = None
    os: OperatingSystem | None = None
    started_at: datetime = Field(default_factory=utcnow)
    last_heartbeat_at: datetime = Field(default_factory=utcnow)
    ended_at: datetime | None = None
    duration_s: int | None = None
    exit_code: int | None = None
    end_reason: SessionEndReason | None = None


class OutboundClick(CreatedDoc):
    """Clique num link externo (lojas mobile) via GET /r/{release_id}."""

    collection = "outbound_clicks"

    release_id: uuid.UUID
    user_id: uuid.UUID | None = None
    user_agent: str | None = None


class GamePlayer(CreatedDoc):
    """Marca "este jogador já jogou este jogo" (um documento por par, criado na 1.ª vez).

    Contar estes documentos dá os jogadores distintos sem percorrer as sessões todas.
    """

    collection = "game_players"

    user_id: uuid.UUID
    game_id: uuid.UUID

    def unique_keys(self) -> dict[str, str]:
        return {"user_game": f"{self.user_id}|{self.game_id}"}
