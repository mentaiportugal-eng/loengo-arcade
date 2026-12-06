import uuid
from typing import Literal

from pydantic import Field

from app.db.store import CreatedDoc


class StudioFollow(CreatedDoc):
    """Jogador que segue um estúdio: é avisado quando o estúdio publica um jogo novo."""

    collection = "studio_follows"

    user_id: uuid.UUID
    studio_id: uuid.UUID

    def unique_keys(self) -> dict[str, str]:
        return {"user_studio": f"{self.user_id}|{self.studio_id}"}


NotificationReason = Literal["studio", "genre"]


class Notification(CreatedDoc):
    """Aviso na app. Os dados do jogo e do estúdio ficam copiados (a lista não faz junções)."""

    collection = "notifications"

    user_id: uuid.UUID
    kind: Literal["new_game"] = "new_game"
    game_id: uuid.UUID
    game_slug: str
    game_title: str
    cover_url: str | None = None
    studio_name: str
    studio_slug: str
    # Porque foi avisado: segue o estúdio e/ou o jogo é de um género favorito.
    reasons: list[NotificationReason]
    genres: list[str] = Field(default_factory=list)
    read: bool = False
