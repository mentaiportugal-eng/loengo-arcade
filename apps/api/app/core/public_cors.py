"""CORS aberto (qualquer origem, sem credenciais) para rotas chamadas diretamente por jogos.

Fica por fora do CORSMiddleware da plataforma (que só aceita as origens da própria Loengo):
nestas rotas responde ao preflight e acrescenta Access-Control-Allow-Origin: *. Sem cookies
(Allow-Credentials nunca é enviado), por isso uma página qualquer não age em nome do jogador:
só quem já tem um código/token o pode usar.
"""

import re
from collections.abc import Iterable

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_ALLOW_HEADERS = "Authorization, Content-Type"
_ALLOW_METHODS = "GET, POST, OPTIONS"


class PublicCorsMiddleware:
    def __init__(self, app: ASGIApp, paths: Iterable[str], pattern: str | None = None) -> None:
        self.app = app
        self.paths = frozenset(paths)
        self.pattern = re.compile(pattern) if pattern else None

    def _public(self, path: str) -> bool:
        return path in self.paths or bool(self.pattern and self.pattern.match(path))

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not self._public(scope["path"]):
            await self.app(scope, receive, send)
            return
        if scope["method"] == "OPTIONS":
            headers = {
                "access-control-allow-origin": "*",
                "access-control-allow-methods": _ALLOW_METHODS,
                "access-control-allow-headers": _ALLOW_HEADERS,
                "access-control-max-age": "600",
            }
            await send(
                {
                    "type": "http.response.start",
                    "status": 204,
                    "headers": [(k.encode(), v.encode()) for k, v in headers.items()],
                }
            )
            await send({"type": "http.response.body", "body": b""})
            return

        async def send_with_cors(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["access-control-allow-origin"] = "*"
                headers["access-control-expose-headers"] = "X-Request-ID, Retry-After"
            await send(message)

        # Por baixo, o CORSMiddleware da plataforma não deve ver a origem do jogo.
        stripped = [(k, v) for k, v in scope["headers"] if k != b"origin"]
        await self.app({**scope, "headers": stripped}, receive, send_with_cors)
