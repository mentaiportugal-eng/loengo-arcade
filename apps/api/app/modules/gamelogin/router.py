"""Entrar com Loengo (OAuth 2.0 authorization code + PKCE) para jogos de estúdios.

Fluxo para jogos com site próprio:
1. O jogo abre {web}/oauth/authorize?client_id=…&redirect_uri=…&code_challenge=…&state=…
2. O ecrã do Loengo pede GET /v1/oauth/clients/{id} e, com o jogador autenticado,
   POST /v1/oauth/authorize → volta ao jogo com ?code=…&state=…
3. O jogo troca o código em POST /v1/oauth/token (com o code_verifier) → token de jogador.
4. O servidor do jogo confirma quem é em GET /v1/oauth/me (Authorization: Bearer …).

Jogos na sandbox do Loengo pedem o token à página que os aloja (postMessage), que usa
POST /v1/oauth/game-token. /token e /me aceitam pedidos de qualquer origem (sem cookies).
"""

import json
import uuid
from datetime import UTC, datetime
from typing import Annotated, Any
from urllib.parse import parse_qsl, urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import ValidationError

from app.api.deps import AppSettings, CurrentUser, DbSession, OptionalUser
from app.core.config import Settings
from app.core.ratelimit import limit
from app.db.enums import SessionClient, SessionEndReason
from app.db.loaders import load_studios
from app.db.models import Game, GameLoginGrant, User
from app.modules.gamelogin import service
from app.modules.gamelogin.schemas import (
    AuthorizeIn,
    AuthorizeOut,
    GameTokenIn,
    GrantOut,
    LoginClientOut,
    PlayerOut,
    PlayerTokenOut,
    StudioSessionOut,
    TokenIn,
)
from app.modules.plays.service import mark_player
from app.modules.sessions import service as sessions_service

router = APIRouter(prefix="/v1/oauth", tags=["game-login"])

# Rotas chamadas diretamente pelos jogos (qualquer origem, sem credenciais de browser).
PUBLIC_CORS_PATHS = frozenset({"/v1/oauth/token", "/v1/oauth/me", "/v1/oauth/sessions"})
PUBLIC_CORS_PATTERN = r"^/v1/oauth/sessions/[0-9a-f-]{36}/(heartbeat|end)$"

_game_bearer = HTTPBearer(auto_error=False, description="Token de jogador (Entrar com Loengo)")


_CLIENT_ERRORS: dict[int | str, dict[str, Any]] = {
    400: {"description": "invalid_redirect_uri"},
    404: {"description": "client_not_found"},
}


def _bad(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_400_BAD_REQUEST, detail=detail)


def _suspended() -> HTTPException:
    return HTTPException(status.HTTP_403_FORBIDDEN, detail="login_suspended")


async def _client(
    session: DbSession, client_id: uuid.UUID, redirect_uri: str, user: User | None
) -> Game:
    game = await service.login_game(session, client_id, user)
    if game is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="client_not_found")
    if game.login_suspended_at is not None:
        raise _suspended()
    # O redirect tem de coincidir EXATAMENTE com um dos registados pelo estúdio.
    if redirect_uri not in game.login_redirect_uris:
        raise _bad("invalid_redirect_uri")
    return game


async def _token(
    session: DbSession, settings: AppSettings, grant: GameLoginGrant, user: User
) -> PlayerTokenOut:
    return PlayerTokenOut(
        access_token=service.issue_token(settings, grant),
        expires_in=service.GAME_TOKEN_TTL_S,
        player_id=grant.id,
        display_name=user.display_name,
    )


@router.get(
    "/clients/{client_id}",
    operation_id="getLoginClient",
    responses={
        400: {"description": "invalid_redirect_uri"},
        403: {"description": "login_suspended"},
        404: {"description": "client_not_found"},
    },
)
async def get_login_client(
    client_id: uuid.UUID,
    redirect_uri: Annotated[str, Query(max_length=2048)],
    session: DbSession,
    user: OptionalUser,
) -> LoginClientOut:
    """Dados para o ecrã "Entrar com Loengo" (valida o jogo e o redirect)."""
    game = await _client(session, client_id, redirect_uri, user)
    granted = user is not None and await service.find_grant(session, user, game) is not None
    await load_studios(session, [game])
    return LoginClientOut(
        client_id=game.id,
        game_title=game.title,
        game_slug=game.slug,
        studio_name=game.studio.name,
        redirect_host=urlsplit(redirect_uri).netloc,
        granted=granted,
    )


@router.post(
    "/authorize",
    operation_id="authorizeGameLogin",
    responses={
        400: {"description": "invalid_redirect_uri"},
        403: {"description": "login_suspended"},
        404: {"description": "client_not_found"},
    },
)
async def authorize(body: AuthorizeIn, session: DbSession, user: CurrentUser) -> AuthorizeOut:
    """O jogador autoriza o jogo: cria a autorização e um código de uso único (5 min)."""
    game = await _client(session, body.client_id, body.redirect_uri, user)
    await service.ensure_grant(session, user, game)
    code = await service.create_code(session, user, game, body.redirect_uri, body.code_challenge)
    await session.commit()
    return AuthorizeOut(
        redirect_to=service.with_query(body.redirect_uri, code=code, state=body.state)
    )


async def _token_body(request: Request) -> TokenIn:
    """Aceita application/x-www-form-urlencoded (o normal em OAuth) ou JSON."""
    raw = await request.body()
    if len(raw) > 8192:
        raise _bad("invalid_request")
    data: Any
    try:
        if request.headers.get("content-type", "").startswith("application/json"):
            data = json.loads(raw or b"{}")
        else:
            data = dict(parse_qsl(raw.decode("utf-8"), keep_blank_values=True))
        return TokenIn.model_validate(data)
    except (ValueError, ValidationError):
        raise _bad("invalid_request") from None


_TOKEN_FIELDS = {
    "grant_type": {"type": "string", "enum": ["authorization_code"]},
    "code": {"type": "string"},
    "redirect_uri": {"type": "string"},
    "client_id": {"type": "string", "format": "uuid"},
    "code_verifier": {"type": "string"},
}
_TOKEN_SCHEMA = {"type": "object", "required": list(_TOKEN_FIELDS), "properties": _TOKEN_FIELDS}


@router.post(
    "/token",
    operation_id="exchangeLoginCode",
    responses={
        400: {"description": "invalid_request | invalid_grant"},
        403: {"description": "login_suspended"},
    },
    dependencies=[Depends(limit("oauth_token_ip", 60, 60))],
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/x-www-form-urlencoded": {"schema": _TOKEN_SCHEMA},
                "application/json": {"schema": _TOKEN_SCHEMA},
            },
        }
    },
)
async def token(request: Request, session: DbSession, settings: AppSettings) -> PlayerTokenOut:
    """Troca o código (com o code_verifier do PKCE) por um token de jogador (1 h)."""
    body = await _token_body(request)
    row = await service.redeem_code(
        session,
        code=body.code,
        client_id=body.client_id,
        redirect_uri=body.redirect_uri,
        verifier=body.code_verifier,
    )
    if row is None:
        raise _bad("invalid_grant")
    if row == "suspended":
        raise _suspended()
    user = await session.get(User, row.user_id)
    game = await session.get(Game, row.game_id)
    assert user is not None and game is not None
    grant = await service.ensure_grant(session, user, game)
    return await _token(session, settings, grant, user)


@router.post(
    "/game-token",
    operation_id="issueGameToken",
    responses={
        403: {"description": "consent_required | login_suspended"},
        404: {"description": "client_not_found"},
    },
)
async def game_token(
    body: GameTokenIn, session: DbSession, settings: AppSettings, user: CurrentUser
) -> PlayerTokenOut:
    """Token para jogos alojados no Loengo (pedido pela página que aloja o jogo)."""
    game = await service.login_game(session, body.game_id, user)
    if game is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="client_not_found")
    if game.login_suspended_at is not None:
        raise _suspended()
    grant = await service.find_grant(session, user, game)
    if grant is None:
        if not body.consent:
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail="consent_required")
        grant = await service.ensure_grant(session, user, game)
        await session.commit()
    return await _token(session, settings, grant, user)


async def _player_grant(
    credentials: HTTPAuthorizationCredentials | None, session: DbSession, settings: Settings
) -> tuple[GameLoginGrant, User]:
    claims = service.decode_game_token(settings, credentials.credentials) if credentials else None
    grant = await session.get(GameLoginGrant, claims.grant_id) if claims else None
    user = await session.get(User, grant.user_id) if grant else None
    game = await session.get(Game, grant.game_id) if grant else None
    if (
        claims is None
        or grant is None
        or user is None
        or game is None
        or grant.game_id != claims.game_id
        # Login suspenso por um admin: os tokens já emitidos deixam de valer.
        or game.login_suspended_at is not None
    ):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            detail="invalid_token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return grant, user


@router.get(
    "/me",
    operation_id="getLoginPlayer",
    responses={401: {"description": "invalid_token"}},
)
async def me(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_game_bearer)],
    session: DbSession,
    settings: AppSettings,
) -> PlayerOut:
    """Quem é o jogador deste token (para o servidor do jogo confirmar)."""
    grant, user = await _player_grant(credentials, session, settings)
    return PlayerOut(player_id=grant.id, display_name=user.display_name, game_id=grant.game_id)


@router.get("/grants", operation_id="listGameLogins")
async def list_grants(session: DbSession, user: CurrentUser) -> list[GrantOut]:
    """Jogos a que o jogador deu acesso com "Entrar com Loengo"."""
    grants = await session.query(GameLoginGrant).eq(user_id=user.id).all()
    games = await session.get_many(Game, {g.game_id for g in grants})
    grants.sort(key=lambda g: g.created_at, reverse=True)
    return [
        GrantOut(
            game_id=game.id, game_title=game.title, game_slug=game.slug, granted_at=grant.created_at
        )
        for grant in grants
        if (game := games.get(grant.game_id)) is not None
    ]


@router.delete(
    "/grants/{game_id}", status_code=status.HTTP_204_NO_CONTENT, operation_id="revokeGameLogin"
)
async def revoke(game_id: uuid.UUID, session: DbSession, user: CurrentUser) -> None:
    """O jogador retira o acesso de um jogo: os tokens desse jogo deixam de valer."""
    for grant in await session.query(GameLoginGrant).eq(user_id=user.id, game_id=game_id).all():
        session.delete(grant)
    await session.commit()


# --- Tempo de jogo de jogos fora do Loengo ------------------------------------------------------
#
# O jogo (no site do estúdio) abre uma sessão com o token de jogador e manda sinais de vida
# enquanto o jogador joga. O tempo é medido no servidor (do início ao último sinal), como nas
# sessões do Loengo; o jogo nunca declara durações. Sessões sem sinal há mais de 3 minutos são
# fechadas automaticamente. O id da sessão é a chave dos sinais (122 bits aleatórios), por isso
# a sessão sobrevive ao fim do token de 1 h.

_SESSION_ERRORS: dict[int | str, dict[str, Any]] = {
    404: {"description": "session_not_found"},
    409: {"description": "session_ended"},
}


@router.post(
    "/sessions",
    status_code=status.HTTP_201_CREATED,
    operation_id="startStudioSession",
    responses={401: {"description": "invalid_token"}, 409: {"description": "no_release"}},
    dependencies=[Depends(limit("studio_session_ip", 60, 60))],
)
async def start_studio_session(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_game_bearer)],
    session: DbSession,
    settings: AppSettings,
) -> StudioSessionOut:
    """Começa a contar o tempo de jogo deste jogador neste jogo."""
    grant, user = await _player_grant(credentials, session, settings)
    play = await sessions_service.start_studio_session(session, user, grant.game_id)
    if play is None:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="no_release")
    await session.commit()
    await mark_player(session, user.id, grant.game_id)
    return StudioSessionOut(
        session_id=play.id, heartbeat_interval_s=settings.session_heartbeat_interval_s
    )


@router.post(
    "/sessions/{session_id}/heartbeat",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="heartbeatStudioSession",
    responses=_SESSION_ERRORS,
)
async def heartbeat_studio_session(session_id: uuid.UUID, session: DbSession) -> Response:
    """O jogador continua a jogar."""
    play = await sessions_service.open_session(session, session_id, SessionClient.STUDIO)
    play.last_heartbeat_at = datetime.now(UTC)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/sessions/{session_id}/end",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="endStudioSession",
    responses=_SESSION_ERRORS,
)
async def end_studio_session(session_id: uuid.UUID, session: DbSession) -> Response:
    """O jogador saiu do jogo."""
    play = await sessions_service.open_session(session, session_id, SessionClient.STUDIO)
    await sessions_service.finish_session(
        session, play, ended_at=datetime.now(UTC), reason=SessionEndReason.QUIT
    )
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
