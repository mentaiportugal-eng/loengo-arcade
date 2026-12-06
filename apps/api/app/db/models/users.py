import uuid
from datetime import datetime

from pydantic import Field

from app.db.enums import MembershipStatus, UserRole
from app.db.store import CreatedDoc, TimestampedDoc


class User(TimestampedDoc):
    collection = "users"

    email: str
    # None = conta só com login Google (sem palavra-passe).
    password_hash: str | None = None
    # "sub" da conta Google ligada (estável; o email da conta Google pode mudar).
    google_sub: str | None = None
    display_name: str
    role: UserRole = UserRole.PLAYER
    country: str = "AO"
    # Géneros (em minúsculas) de que gosta: é avisado quando sai um jogo novo de um deles.
    favorite_genres: list[str] = Field(default_factory=list)

    @property
    def has_password(self) -> bool:
        return self.password_hash is not None

    def unique_keys(self) -> dict[str, str]:
        keys = {"email": self.email.lower()}
        if self.google_sub:
            keys["google_sub"] = self.google_sub
        return keys


class Studio(TimestampedDoc):
    """Estúdio/criador que publica jogos. Um utilizador pode ser dono de vários.

    Outros criadores entram como membros (StudioMember) e publicam em nome do estúdio.
    `personal` = o "estúdio" de quem publica em nome próprio: um por conta, sem membros.
    """

    collection = "studios"

    name: str
    slug: str
    owner_id: uuid.UUID
    verified: bool = False
    personal: bool = False

    def unique_keys(self) -> dict[str, str]:
        keys = {"slug": self.slug}
        if self.personal:
            keys["personal_owner"] = str(self.owner_id)
        return keys


class StudioMember(TimestampedDoc):
    """Pedido de entrada / pertença de um criador a um estúdio (o dono não tem documento)."""

    collection = "studio_members"

    studio_id: uuid.UUID
    user_id: uuid.UUID
    status: MembershipStatus = MembershipStatus.PENDING
    message: str = ""
    decided_at: datetime | None = None
    decided_by: uuid.UUID | None = None

    def unique_keys(self) -> dict[str, str]:
        return {"studio_user": f"{self.studio_id}|{self.user_id}"}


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
