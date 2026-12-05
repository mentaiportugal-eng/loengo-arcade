"""Fornecedores de pagamento para compras de jogos.

ProxyPay OPG (https://developer.proxypay.co.ao/opg/v1/): pedido de pagamento Multicaixa
Express para um número de telemóvel; o cliente aprova na app. O callback da ProxyPay NÃO é
autenticado, por isso o seu conteúdo nunca é usado: serve só de "toque" para irmos buscar o
estado da transação à API (pedido autenticado, servidor a servidor).

O fornecedor simulado imita os números de teste do sandbox (só fora de produção).
"""

import re
import time
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from typing import Literal, Protocol

import httpx2

from app.core.config import Settings, get_settings

PaymentStatus = Literal["pending", "accepted", "rejected"]

# Telemóveis angolanos: 9 dígitos a começar por 9 (aceita +244 / 00244 e espaços).
_MOBILE = re.compile(r"^(?:\+?244|00244)?(9\d{8})$")

# status_reason da ProxyPay → códigos estáveis para a UI.
_REASONS = {
    "1001": "payment_timeout",
    "2001": "insufficient_funds",
    "2002": "refused_by_issuer",
    "2003": "daily_limit_exceeded",
    "2004": "payment_timeout",
    "3000": "refused_by_client",
}


def normalize_mobile(raw: str) -> str | None:
    match = _MOBILE.match(re.sub(r"[\s-]", "", raw))
    return match.group(1) if match else None


def mask_mobile(mobile: str) -> str:
    return f"{mobile[0]}•••••{mobile[-3:]}"


def format_amount(amount_minor: int) -> str:
    """1500 Kz = 150000 (cêntimos) → "1500.00" (formato da ProxyPay)."""
    return f"{amount_minor // 100}.{amount_minor % 100:02d}"


@dataclass(frozen=True)
class PaymentState:
    status: PaymentStatus
    reason: str | None = None
    amount: Decimal | None = None


class PaymentError(Exception):
    """Falha ao falar com o fornecedor. `code` é estável (vai para a UI)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class PaymentProvider(Protocol):
    name: str

    async def create_payment(
        self, *, idempotency_key: str, mobile: str, amount_minor: int, callback_url: str | None
    ) -> str: ...

    async def get_payment(self, tx_id: str) -> PaymentState: ...


class ProxyPayProvider:
    name = "proxypay"

    def __init__(
        self,
        base_url: str,
        api_key: str,
        pos_id: int,
        timeout_s: float = 15.0,
        transport: httpx2.AsyncBaseTransport | None = None,  # testes
    ) -> None:
        self._transport = transport
        self._base = base_url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._pos_id = pos_id
        self._timeout = timeout_s

    async def _request(self, method: str, path: str, **kwargs: object) -> httpx2.Response:
        try:
            async with httpx2.AsyncClient(
                timeout=self._timeout, transport=self._transport
            ) as client:
                response = await client.request(
                    method,
                    f"{self._base}{path}",
                    headers={**self._headers, **kwargs.pop("headers", {})},  # type: ignore[dict-item]
                    **kwargs,  # type: ignore[arg-type]
                )
        except httpx2.HTTPError:
            raise PaymentError("provider_unavailable") from None
        if response.status_code == 401:
            raise PaymentError("provider_auth_failed")
        if response.status_code >= 500 or response.status_code == 429:
            raise PaymentError("provider_unavailable")
        return response

    async def create_payment(
        self, *, idempotency_key: str, mobile: str, amount_minor: int, callback_url: str | None
    ) -> str:
        body: dict[str, object] = {
            "type": "payment",
            "pos_id": self._pos_id,
            "mobile": mobile,
            "amount": format_amount(amount_minor),
        }
        if callback_url:
            body["callback_url"] = callback_url
        response = await self._request(
            "POST",
            "/opg/v1/transactions",
            json=body,
            # Retentativas com a mesma chave não criam um segundo pedido (janela de 5 min).
            headers={"Idempotency-Key": idempotency_key},
        )
        if response.status_code != 201:
            raise PaymentError("payment_request_rejected")
        tx_id = response.json().get("id")
        if not tx_id:
            raise PaymentError("provider_unavailable")
        return str(tx_id)

    async def get_payment(self, tx_id: str) -> PaymentState:
        response = await self._request("GET", f"/opg/v1/transactions/{tx_id}")
        if response.status_code == 404:
            return PaymentState("pending")
        if response.status_code != 200:
            raise PaymentError("provider_unavailable")
        data = response.json()
        amount = Decimal(str(data["amount"])) if data.get("amount") is not None else None
        match data.get("status"):
            case "accepted":
                return PaymentState("accepted", amount=amount)
            case "rejected":
                code = str(data.get("status_reason") or "")
                return PaymentState("rejected", _REASONS.get(code, "payment_refused"), amount)
            case _:
                return PaymentState("pending", amount=amount)


class SimulatedProvider:
    """Imita o sandbox da ProxyPay, sem estado (funciona com vários workers):
    - 900000000 → aceite ao fim de ~3 s
    - 900003000 → recusado pelo cliente ao fim de ~3 s
    - 900002004 → expira (timeout) ao fim de ~8 s
    - outros    → recusado de imediato
    """

    name = "simulated"

    async def create_payment(
        self, *, idempotency_key: str, mobile: str, amount_minor: int, callback_url: str | None
    ) -> str:
        return f"sim-{mobile}-{amount_minor}-{int(time.time() * 1000)}-{idempotency_key[:8]}"

    async def get_payment(self, tx_id: str) -> PaymentState:
        _, mobile, amount_minor, created_ms, _key = tx_id.split("-")
        elapsed = time.time() - int(created_ms) / 1000
        amount = Decimal(format_amount(int(amount_minor)))
        match mobile:
            case "900000000":
                return (
                    PaymentState("accepted", amount=amount)
                    if elapsed >= 3
                    else PaymentState("pending")
                )
            case "900003000":
                return (
                    PaymentState("rejected", "refused_by_client", amount)
                    if elapsed >= 3
                    else PaymentState("pending")
                )
            case "900002004":
                return (
                    PaymentState("rejected", "payment_timeout", amount)
                    if elapsed >= 8
                    else PaymentState("pending")
                )
            case _:
                return PaymentState("rejected", "payment_refused", amount)


def provider_from_settings(settings: Settings) -> PaymentProvider | None:
    match settings.payments_provider:
        case "proxypay":
            assert settings.proxypay_api_key and settings.proxypay_pos_id
            return ProxyPayProvider(
                settings.proxypay_api_url, settings.proxypay_api_key, settings.proxypay_pos_id
            )
        case "simulated":
            return SimulatedProvider()
        case _:
            return None


@lru_cache
def get_payment_provider() -> PaymentProvider | None:
    """Dependência FastAPI (substituível nos testes)."""
    return provider_from_settings(get_settings())
