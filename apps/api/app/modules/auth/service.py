import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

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

# Dois pedidos de refresh simultâneos com o mesmo token (ex.: dois separadores) não devem
# ser tratados como roubo. Dentro desta janela, a reutilização só é recusada.
REUSE_GRACE = timedelta(seconds=10)


class EmailTakenError(Exception):
    pass


class InvalidRefreshTokenError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class IssuedTokens:
    user: User
    access_token: str
    refresh_token: str


def normalize_email(email: str) -> str:
    return email.strip().lower()


async def register_user(
    session: AsyncSession, *, email: str, password: str, display_name: str
) -> User:
    email = normalize_email(email)
    exists = await session.scalar(select(User.id).where(func.lower(User.email) == email))
    if exists is not None:
        raise EmailTakenError
    user = User(email=email, password_hash=hash_password(password), display_name=display_name)
    session.add(user)
    try:
        await session.flush()
    except IntegrityError as exc:  # corrida entre dois registos com o mesmo email
        await session.rollback()
        raise EmailTakenError from exc
    return user


async def authenticate(session: AsyncSession, *, email: str, password: str) -> User | None:
    user = await session.scalar(
        select(User).where(func.lower(User.email) == normalize_email(email))
    )
    if not verify_password(user.password_hash if user else None, password):
        return None
    assert user is not None
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    return user


async def _create_refresh_token(
    session: AsyncSession, settings: Settings, user: User, device_name: str | None
) -> tuple[RefreshToken, str]:
    plain = new_refresh_token()
    row = RefreshToken(
        user_id=user.id,
        token_hash=hash_refresh_token(plain),
        device_name=device_name,
        expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_ttl_days),
    )
    session.add(row)
    await session.flush()
    return row, plain


async def issue_tokens(
    session: AsyncSession, settings: Settings, user: User, *, device_name: str | None = None
) -> IssuedTokens:
    _, plain = await _create_refresh_token(session, settings, user, device_name)
    return IssuedTokens(
        user=user,
        access_token=create_access_token(settings, user.id, user.role.value),
        refresh_token=plain,
    )


async def rotate_refresh_token(
    session: AsyncSession, settings: Settings, plain: str
) -> IssuedTokens:
    """Troca um refresh token válido por um novo par. O antigo fica revogado.

    Reutilização de um token já rodado (fora da janela de tolerância) indica roubo:
    revogam-se TODOS os refresh tokens do utilizador.
    """
    now = datetime.now(UTC)
    token = await session.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == hash_refresh_token(plain))
        .with_for_update()
    )
    if token is None:
        raise InvalidRefreshTokenError

    if token.revoked_at is not None:
        if token.replaced_by_id is not None and now - token.revoked_at > REUSE_GRACE:
            await revoke_all_for_user(session, token.user_id)
            await session.commit()
        raise InvalidRefreshTokenError

    if token.expires_at <= now:
        raise InvalidRefreshTokenError

    user = await session.get(User, token.user_id)
    if user is None:
        raise InvalidRefreshTokenError

    new_row, plain_new = await _create_refresh_token(session, settings, user, token.device_name)
    token.revoked_at = now
    token.replaced_by_id = new_row.id
    return IssuedTokens(
        user=user,
        access_token=create_access_token(settings, user.id, user.role.value),
        refresh_token=plain_new,
    )


async def revoke_refresh_token(session: AsyncSession, plain: str) -> None:
    await session.execute(
        update(RefreshToken)
        .where(
            RefreshToken.token_hash == hash_refresh_token(plain),
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=func.now())
    )


async def revoke_all_for_user(session: AsyncSession, user_id: uuid.UUID) -> None:
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=func.now())
    )
