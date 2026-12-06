import uuid
from datetime import datetime

from app.db.enums import UserRole
from app.db.store import CreatedDoc, TimestampedDoc


class User(TimestampedDoc):
    collection = "users"

    email: str
    password_hash: str
    display_name: str
    role: UserRole = UserRole.PLAYER
    country: str = "AO"

    def unique_keys(self) -> dict[str, str]:
        return {"email": self.email.lower()}


class Studio(TimestampedDoc):
    """Estúdio/criador que publica jogos. Um utilizador pode ser dono de vários."""

    collection = "studios"

    name: str
    slug: str
    owner_id: uuid.UUID
    verified: bool = False

    def unique_keys(self) -> dict[str, str]:
        return {"slug": self.slug}


class RefreshToken(CreatedDoc):
    """Refresh tokens com rotação. Guarda-se apenas o hash SHA-256 do token."""

    collection = "refresh_tokens"

    user_id: uuid.UUID
    token_hash: str
    device_name: str | None = None
    expires_at: datetime
    revoked_at: datetime | None = None
    # Permite detetar reutilização de um token já rodado (revoga a cadeia inteira).
    replaced_by_id: uuid.UUID | None = None

    def unique_keys(self) -> dict[str, str]:
        return {"token_hash": self.token_hash}
