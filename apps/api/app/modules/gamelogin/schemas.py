"""Entrar com Loengo: contratos da API (OAuth 2.0 authorization code + PKCE, só S256)."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

# RFC 7636: code_verifier com 43 a 128 caracteres; o challenge S256 tem sempre 43.
CodeChallenge = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{43}$")]
CodeVerifier = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9._~-]{43,128}$")]
State = Annotated[str, Field(max_length=512)]


class LoginClientOut(BaseModel):
    """O que o ecrã de autorização mostra ao jogador (e confirma que o redirect é válido)."""

    client_id: uuid.UUID
    game_title: str
    game_slug: str
    studio_name: str
    redirect_host: str
    # O jogador já autorizou este jogo antes (o ecrã pode continuar sem perguntar).
    granted: bool


class AuthorizeIn(BaseModel):
    client_id: uuid.UUID
    redirect_uri: Annotated[str, Field(max_length=2048)]
    code_challenge: CodeChallenge
    code_challenge_method: Literal["S256"] = "S256"
    state: State | None = None


class AuthorizeOut(BaseModel):
    # URL de volta ao jogo, já com ?code=…&state=…
    redirect_to: str


class TokenIn(BaseModel):
    grant_type: Literal["authorization_code"]
    code: Annotated[str, Field(min_length=20, max_length=128)]
    redirect_uri: Annotated[str, Field(max_length=2048)]
    client_id: uuid.UUID
    code_verifier: CodeVerifier


class GameTokenIn(BaseModel):
    game_id: uuid.UUID
    # O jogador acabou de aceitar no ecrã do Loengo (cria a autorização se ainda não existir).
    consent: bool = False


class PlayerTokenOut(BaseModel):
    access_token: str
    token_type: Literal["Bearer"] = "Bearer"  # noqa: S105 - tipo de token, não um segredo
    expires_in: int
    # Identificador do jogador PARA ESTE JOGO: estável, mas diferente em cada jogo (os estúdios
    # não conseguem cruzar jogadores entre si). Não é o id da conta Loengo nem o email.
    player_id: uuid.UUID
    display_name: str


class PlayerOut(BaseModel):
    player_id: uuid.UUID
    display_name: str
    game_id: uuid.UUID


class GrantOut(BaseModel):
    """Um jogo a que o jogador deu acesso (para o poder retirar)."""

    game_id: uuid.UUID
    game_title: str
    game_slug: str
    granted_at: datetime


class StudioSessionOut(BaseModel):
    """Sessão de jogo aberta por um jogo fora do Loengo (o id é também a chave da sessão)."""

    session_id: uuid.UUID
    # Envia um sinal de vida a este intervalo enquanto o jogador está a jogar.
    heartbeat_interval_s: int
