"""Credenciais da Google Cloud sem chaves: Workload Identity Federation com o OIDC da Vercel.

Em cada pedido, a Vercel entrega à função um token OIDC de curta duração (cabeçalho
`x-vercel-oidc-token`) que prova "sou o projeto loengo-api, ambiente production". A Google
troca-o (STS) por um token de acesso da conta de serviço do Firebase. Não há segredos
guardados: a organização Google Cloud proíbe chaves de contas de serviço, e ainda bem.

O token é lido do pedido mais recente (o google-auth pode renovar as credenciais noutra
thread, onde as variáveis de contexto do pedido não chegam). Fora da Vercel (testes,
`vercel env pull`), vale VERCEL_OIDC_TOKEN.
"""

import os
import threading
from typing import Any

from google.auth import identity_pool
from starlette.types import ASGIApp, Receive, Scope, Send

OIDC_HEADER = b"x-vercel-oidc-token"
SCOPES = ["https://www.googleapis.com/auth/cloud-platform"]

_lock = threading.Lock()
_latest: str | None = None


def remember_token(token: str) -> None:
    global _latest
    with _lock:
        _latest = token


def current_token() -> str | None:
    with _lock:
        return _latest or os.environ.get("VERCEL_OIDC_TOKEN") or None


class VercelOidcMiddleware:
    """Guarda o token OIDC que a Vercel envia em cada pedido (ASGI puro, sem custo)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            for name, value in scope["headers"]:
                if name == OIDC_HEADER:
                    remember_token(value.decode("latin-1"))
                    break
        await self.app(scope, receive, send)


class _VercelTokenSupplier(identity_pool.SubjectTokenSupplier):
    def get_subject_token(self, context: Any, request: Any) -> str:
        token = current_token()
        if not token:
            raise RuntimeError("sem token OIDC da Vercel (x-vercel-oidc-token)")
        return token


def workload_identity_credentials(provider: str, service_account: str) -> Any:
    """provider: projects/<número>/locations/global/workloadIdentityPools/<pool>/providers/<id>."""
    return identity_pool.Credentials(  # type: ignore[no-untyped-call]
        audience=f"//iam.googleapis.com/{provider.strip('/')}",
        subject_token_type="urn:ietf:params:oauth:token-type:jwt",  # noqa: S106 - tipo, não segredo
        token_url="https://sts.googleapis.com/v1/token",  # noqa: S106 - URL, não segredo
        subject_token_supplier=_VercelTokenSupplier(),
        service_account_impersonation_url=(
            "https://iamcredentials.googleapis.com/v1/projects/-/serviceAccounts/"
            f"{service_account}:generateAccessToken"
        ),
        scopes=SCOPES,
    )
