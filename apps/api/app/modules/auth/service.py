import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.core.config import Settings
from app.core.security import (
    create_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    password_needs_rehash,
    verify_password,
)
from app.db.models import RefreshToken, User
from app.db.store import Store, run_transaction
from app.modules.auth.google import GoogleIdentity

# Dois pedidos de refresh simultâneos com o mesmo token (ex.: dois separadores) não devem
# ser tratados como roubo. Dentro desta janela, a reutilização só é recusada.
REUSE_GRACE = timedelta(seconds=10)


class EmailTakenError(Exception):
    pass


class InvalidRefreshTokenError(Exception):
    pass


class GoogleEmailUnverifiedError(Exception):
    pass


class GoogleAccountMismatchError(Exception):
    """O email já pertence a uma conta ligada a OUTRA conta Google."""


@dataclass(frozen=True, slots=True)
class IssuedTokens:
    user: User
    access_token: str
    refresh_token: str


def normalize_email(email: str) -> str:
    return email.strip().lower()


async def register_user(session: Store, *, email: str, password: str, display_name: str) -> User:
    email = normalize_email(email)
    # O email é guardado normalizado. Uma corrida entre dois registos com o mesmo email é
    # apanhada pela chave única no commit (UniqueViolation → 409 no router).
    if await session.query(User).eq(email=email).exists():
        raise EmailTakenError
    user = User(email=email, password_hash=hash_password(password), display_name=display_name)
    session.add(user)
    return user


async def authenticate(session: Store, *, email: str, password: str) -> User | None:
    user = await session.query(User).eq(email=normalize_email(email)).first()
    if not verify_password(user.password_hash if user else None, password):
        return None
    assert user is not None
    assert user.password_hash is not None
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    return user


def _display_name_from(identity: GoogleIdentity) -> str:
    name = (identity.name or identity.email.split("@", 1)[0]).strip()[:64]
    return name if len(name) >= 2 else "Jogador"


async def login_with_google(session: Store, identity: GoogleIdentity) -> tuple[User, bool]:
    """Conta ligada à identidade Google: existente, ligada agora pelo email, ou nova.

    Devolve (utilizador, criado). Ligar a uma conta existente pelo email só acontece com o
    email verificado pela Google; a partir daí a ligação é pelo "sub", que não muda.
    """
    user = await session.query(User).eq(google_sub=identity.sub).first()
    if user is not None:
        return user, False
    if not identity.email_verified:
        raise GoogleEmailUnverifiedError
    email = normalize_email(identity.email)
    user = await session.query(User).eq(email=email).first()
    if user is not None:
        if user.google_sub is not None:
            raise GoogleAccountMismatchError
        user.google_sub = identity.sub
        return user, False
    user = User(email=email, google_sub=identity.sub, display_name=_display_name_from(identity))
    session.add(user)
    return user, True


async def _create_refresh_token(
    session: Store, settings: Settings, user: User, device_name: str | None
) -> tuple[RefreshToken, str]:
    plain = new_refresh_token()
    row = RefreshToken(
        user_id=user.id,
        token_hash=hash_refresh_token(plain),
        device_name=device_name,
        expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_ttl_days),
    )
    session.add(row)
    return row, plain


async def issue_tokens(
    session: Store, settings: Settings, user: User, *, device_name: str | None = None
) -> IssuedTokens:
    _, plain = await _create_refresh_token(session, settings, user, device_name)
    return IssuedTokens(
        user=user,
        access_token=create_access_token(settings, user.id, user.role.value),
        refresh_token=plain,
    )


async def rotate_refresh_token(session: Store, settings: Settings, plain: str) -> IssuedTokens:
    """Troca um refresh token válido por um novo par. O antigo fica revogado.

    Reutilização de um token já rodado (fora da janela de tolerância) indica roubo:
    revogam-se TODOS os refresh tokens do utilizador. A troca corre numa transação: dois
    pedidos com o mesmo token nunca recebem os dois um token novo.
    """
    token_hash = hash_refresh_token(plain)

    async def rotate(tx: Store) -> IssuedTokens | uuid.UUID | None:
        now = datetime.now(UTC)
        token = await tx.query(RefreshToken).eq(token_hash=token_hash).first()
        if token is None:
            return None
        if token.revoked_at is not None:
            if token.replaced_by_id is not None and now - token.revoked_at > REUSE_GRACE:
                return token.user_id  # reutilização: revogar tudo, fora da transação
            return None
        if token.expires_at <= now:
            return None
        user = await tx.get(User, token.user_id)
        if user is None:
            return None
        new_row, plain_new = await _create_refresh_token(tx, settings, user, token.device_name)
        token.revoked_at = now
        token.replaced_by_id = new_row.id
        return IssuedTokens(
            user=user,
            access_token=create_access_token(settings, user.id, user.role.value),
            refresh_token=plain_new,
        )

    result = await run_transaction(session.client, rotate)
    if isinstance(result, uuid.UUID):
        await revoke_all_for_user(session, result)
        await session.commit()
        raise InvalidRefreshTokenError
    if result is None:
        raise InvalidRefreshTokenError
    return result


async def revoke_refresh_token(session: Store, plain: str) -> None:
    token = await session.query(RefreshToken).eq(token_hash=hash_refresh_token(plain)).first()
    if token is not None and token.revoked_at is None:
        token.revoked_at = datetime.now(UTC)


class WrongPasswordError(Exception):
    pass


def change_password(user: User, current: str | None, new: str) -> None:
    """Contas com palavra-passe têm de indicar a atual; contas só com Google definem uma."""
    if user.password_hash is not None and not verify_password(user.password_hash, current or ""):
        raise WrongPasswordError
    user.password_hash = hash_password(new)


async def revoke_all_for_user(session: Store, user_id: uuid.UUID) -> None:
    now = datetime.now(UTC)
    for token in await session.query(RefreshToken).eq(user_id=user_id, revoked_at=None).all():
        token.revoked_at = now
