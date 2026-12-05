"""Cliente ProxyPay OPG (Multicaixa Express) contra um transporte HTTP simulado."""

import asyncio
import json
from decimal import Decimal

import httpx2
import pytest

from app.core.payments import (
    PaymentError,
    ProxyPayProvider,
    format_amount,
    mask_mobile,
    normalize_mobile,
)


def test_mobile_and_amount_helpers() -> None:
    assert normalize_mobile("923 456 789") == "923456789"
    assert normalize_mobile("+244923456789") == "923456789"
    assert normalize_mobile("00244-923-456-789") == "923456789"
    assert normalize_mobile("823456789") is None
    assert normalize_mobile("92345678") is None
    assert mask_mobile("923456789") == "9•••••789"
    assert format_amount(150_000) == "1500.00"
    assert format_amount(5_050) == "50.50"


def provider(handler: object) -> ProxyPayProvider:
    return ProxyPayProvider(
        "https://api.sandbox.proxypay.co.ao/",
        "chave-secreta",
        42,
        transport=httpx2.MockTransport(handler),  # type: ignore[arg-type]
    )


def test_create_payment_sends_the_documented_request() -> None:
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(201, json={"id": "tx-1", "type": "payment"})

    tx = asyncio.run(
        provider(handler).create_payment(
            idempotency_key="ordem-1",
            mobile="900000000",
            amount_minor=150_000,
            callback_url="https://api.loengo.ao/cb",
        )
    )
    assert tx == "tx-1"
    (req,) = seen
    assert (req.method, str(req.url)) == (
        "POST",
        "https://api.sandbox.proxypay.co.ao/opg/v1/transactions",
    )
    assert req.headers["Authorization"] == "Bearer chave-secreta"
    assert req.headers["Idempotency-Key"] == "ordem-1"
    assert json.loads(req.content) == {
        "type": "payment",
        "pos_id": 42,
        "mobile": "900000000",
        "amount": "1500.00",
        "callback_url": "https://api.loengo.ao/cb",
    }


@pytest.mark.parametrize(
    ("body", "status", "reason"),
    [
        ({"status": "accepted", "amount": "1500.00"}, "accepted", None),
        (
            {"status": "rejected", "status_reason": 3000, "amount": "1500.00"},
            "rejected",
            "refused_by_client",
        ),
        (
            {"status": "rejected", "status_reason": 2001, "amount": "1500.00"},
            "rejected",
            "insufficient_funds",
        ),
        (
            {"status": "rejected", "status_reason": 2999, "amount": "1500.00"},
            "rejected",
            "payment_refused",
        ),
        ({"amount": "1500.00"}, "pending", None),
    ],
)
def test_get_payment_maps_statuses(
    body: dict[str, object], status: str, reason: str | None
) -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        assert request.url.path == "/opg/v1/transactions/tx-1"
        return httpx2.Response(200, json={"id": "tx-1", **body})

    state = asyncio.run(provider(handler).get_payment("tx-1"))
    assert (state.status, state.reason) == (status, reason)
    assert state.amount == Decimal("1500.00")


@pytest.mark.parametrize(
    ("http_status", "code"),
    [
        (401, "provider_auth_failed"),
        (503, "provider_unavailable"),
        (400, "payment_request_rejected"),
    ],
)
def test_errors_become_stable_codes(http_status: int, code: str) -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(http_status, json={})

    with pytest.raises(PaymentError) as exc:
        asyncio.run(
            provider(handler).create_payment(
                idempotency_key="k", mobile="900000000", amount_minor=100, callback_url=None
            )
        )
    assert exc.value.code == code


def test_network_failure_is_provider_unavailable() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("sem rede")

    with pytest.raises(PaymentError) as exc:
        asyncio.run(provider(handler).get_payment("tx-1"))
    assert exc.value.code == "provider_unavailable"
