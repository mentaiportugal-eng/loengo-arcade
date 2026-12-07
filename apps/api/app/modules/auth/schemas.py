import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints

from app.db.enums import UserRole

ClientKind = Literal["web", "desktop"]
Password = Annotated[str, Field(min_length=10, max_length=128)]
DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=64)]
DeviceName = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    display_name: str
    role: UserRole
    country: str
    # False em contas só com Google: podem definir uma palavra-passe sem indicar a atual.
    has_password: bool = False


class RegisterIn(BaseModel):
    email: EmailStr
    password: Password
    display_name: DisplayName
    client: ClientKind = "web"
    device_name: DeviceName | None = None


class LoginIn(BaseModel):
    # Sem validação de formato: o login só compara com contas existentes (e contas criadas
    # por admin/seed podem usar domínios que o EmailStr rejeita, ex.: .local).
    email: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=320)]
    password: Annotated[str, Field(min_length=1, max_length=128)]
    client: ClientKind = "web"
    device_name: DeviceName | None = None


class GoogleLoginIn(BaseModel):
    # ID token (JWT) devolvido pelo botão "Sign in with Google".
    credential: Annotated[str, Field(min_length=20, max_length=4096)]
    client: ClientKind = "web"
    device_name: DeviceName | None = None


class PasswordChangeIn(BaseModel):
    # Obrigatória se a conta já tiver palavra-passe.
    current_password: Annotated[str, Field(max_length=128)] | None = None
    new_password: Password
    client: ClientKind = "web"
    device_name: DeviceName | None = None


class RefreshIn(BaseModel):
    """Desktop envia o refresh token no corpo; a web usa o cookie httpOnly (corpo vazio)."""

    refresh_token: Annotated[str, Field(max_length=128)] | None = None


class TokenOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105 - tipo OAuth2, não um segredo
    expires_in: int
    # Só preenchido para clientes desktop (a web recebe-o em cookie httpOnly).
    refresh_token: str | None = None
    user: UserOut


# --- Entrar no launcher pelo browser (RFC 8252 + PKCE S256) -----------------------------

CodeChallenge = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{43}$")]


class LauncherCodeIn(BaseModel):
    code_challenge: CodeChallenge


class LauncherCodeOut(BaseModel):
    code: str
    expires_in: int


class LauncherTokenIn(BaseModel):
    code: Annotated[str, StringConstraints(min_length=20, max_length=128)]
    # RFC 7636: 43 a 128 caracteres "unreserved".
    code_verifier: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9._~-]{43,128}$")]
    device_name: DeviceName | None = None
