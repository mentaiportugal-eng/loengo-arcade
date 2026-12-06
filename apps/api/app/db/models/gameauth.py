"""Entrar com Loengo: os jogos identificam o jogador através da conta Loengo (OAuth 2.0 + PKCE).

- OAuthCode: código de autorização de uso único (só o hash é guardado), válido minutos.
- GameLoginGrant: o jogador já autorizou este jogo; da próxima vez não se pergunta outra vez.
"""

import uuid
from datetime import datetime

from app.db.store import CreatedDoc


class OAuthCode(CreatedDoc):
    collection = "oauth_codes"

    code_hash: str
    game_id: uuid.UUID
    user_id: uuid.UUID
    redirect_uri: str
    code_challenge: str
    expires_at: datetime
    used_at: datetime | None = None

    def unique_keys(self) -> dict[str, str]:
        return {"code_hash": self.code_hash}


class GameLoginGrant(CreatedDoc):
    collection = "game_login_grants"

    user_id: uuid.UUID
    game_id: uuid.UUID

    def unique_keys(self) -> dict[str, str]:
        return {"user_game": f"{self.user_id}|{self.game_id}"}
