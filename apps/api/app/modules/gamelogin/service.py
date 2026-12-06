"""Entrar com Loengo: autorizações, códigos de uso único e tokens de jogador.

O token de jogador é um JWT com audiência própria ("loengo-game"): não serve para chamar o
resto da API em nome do jogador (as rotas da API exigem a audiência "loengo-api"). O `sub` é o
id da autorização (jogador e jogo), por isso cada jogo vê um id diferente para a mesma pessoa,
e apagar a autorização invalida os tokens desse jogo.
"""

import base64
import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import jwt

from app.core.config import Settings
from app.db.enums import GameStatus
from app.db.models import Game, GameLoginGrant, OAuthCode, Studio, User
from app.db.store import Store, UniqueViolation, run_transaction

GAME_TOKEN_AUDIENCE = "loengo-game"  # noqa: S105 - audiência JWT, não um segredo
GAME_TOKEN_TTL_S = 3600
CODE_TTL_S = 300


def is_valid_redirect_uri(uri: str) -> bool:
    """https (ou http em localhost, para desenvolvimento), sem fragmento nem credenciais."""
    try:
        parts = urlsplit(uri)
    except ValueError:
        return False
    if parts.fragment or parts.username or parts.password or not parts.hostname:
        return False
    if parts.scheme == "https":
        return True
    return parts.scheme == "http" and parts.hostname in {"localhost", "127.0.0.1"}


async def login_game(session: Store, game_id: uuid.UUID, user: User | None) -> Game | None:
    """Jogo publicado (ou do próprio estúdio, para testar antes de publicar)."""
    game = await session.get(Game, game_id)
    if game is None:
        return None
    if game.status == GameStatus.PUBLISHED:
        return game
    if user is not None:
        studio = await session.get(Studio, game.studio_id)
        if studio is not None and studio.owner_id == user.id:
            return game
    return None


async def find_grant(session: Store, user: User, game: Game) -> GameLoginGrant | None:
    return await session.query(GameLoginGrant).eq(user_id=user.id, game_id=game.id).first()


async def ensure_grant(session: Store, user: User, game: Game) -> GameLoginGrant:
    """Autorização do jogador para este jogo, criada (e gravada) se ainda não existir."""
    grant = await find_grant(session, user, game)
    if grant is None:
        grant = GameLoginGrant(id=uuid.uuid4(), user_id=user.id, game_id=game.id)
        session.add(grant)
        try:
            await session.commit()
        except UniqueViolation:  # outro pedido simultâneo criou-a primeiro
            session.rollback()
            grant = await find_grant(session, user, game)
            assert grant is not None
    return grant


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def s256(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def with_query(uri: str, **params: str | None) -> str:
    parts = urlsplit(uri)
    query = parse_qsl(parts.query, keep_blank_values=True)
    query += [(k, v) for k, v in params.items() if v is not None]
    return urlunsplit(parts._replace(query=urlencode(query)))


async def create_code(
    session: Store, user: User, game: Game, redirect_uri: str, code_challenge: str
) -> str:
    code = secrets.token_urlsafe(32)
    session.add(
        OAuthCode(
            code_hash=_hash(code),
            game_id=game.id,
            user_id=user.id,
            redirect_uri=redirect_uri,
            code_challenge=code_challenge,
            expires_at=datetime.now(UTC) + timedelta(seconds=CODE_TTL_S),
        )
    )
    return code


async def redeem_code(
    session: Store, *, code: str, client_id: uuid.UUID, redirect_uri: str, verifier: str
) -> OAuthCode | Literal["suspended"] | None:
    """Código válido, por usar, do mesmo jogo e redirect, e com o verifier certo. Uso único:
    marcado como usado numa transação. Com o login do jogo suspenso, o código não é gasto."""
    code_hash = _hash(code)

    async def redeem(tx: Store) -> OAuthCode | Literal["suspended"] | None:
        row = await tx.query(OAuthCode).eq(code_hash=code_hash).first()
        if (
            row is None
            or row.used_at is not None
            or row.expires_at <= datetime.now(UTC)
            or row.game_id != client_id
            or row.redirect_uri != redirect_uri
            or not secrets.compare_digest(row.code_challenge, s256(verifier))
        ):
            return None
        game = await tx.get(Game, row.game_id)
        if game is not None and game.login_suspended_at is not None:
            return "suspended"
        row.used_at = datetime.now(UTC)
        return row

    return await run_transaction(session.client, redeem)


def issue_token(settings: Settings, grant: GameLoginGrant) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(grant.id),
        "gid": str(grant.game_id),
        "typ": "game",
        "iss": settings.jwt_issuer,
        "aud": GAME_TOKEN_AUDIENCE,
        "iat": now,
        "exp": now + timedelta(seconds=GAME_TOKEN_TTL_S),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


@dataclass(frozen=True, slots=True)
class GameTokenClaims:
    grant_id: uuid.UUID
    game_id: uuid.UUID


def decode_game_token(settings: Settings, token: str) -> GameTokenClaims | None:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=["HS256"],
            audience=GAME_TOKEN_AUDIENCE,
            issuer=settings.jwt_issuer,
            options={"require": ["exp", "iat", "sub", "iss", "aud"]},
        )
        if payload.get("typ") != "game":
            return None
        return GameTokenClaims(
            grant_id=uuid.UUID(payload["sub"]), game_id=uuid.UUID(payload["gid"])
        )
    except (jwt.PyJWTError, ValueError, KeyError):
        return None
