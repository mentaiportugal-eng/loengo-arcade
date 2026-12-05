"""Jogos pagos: preço, compra (fornecedor simulado), posse e acesso protegido à versão Web."""

import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.object_store import get_object_store
from app.core.payments import PaymentError, PaymentState, format_amount, get_payment_provider
from app.db.models import LibraryEntry, Order
from app.modules.commerce.service import callback_signature
from app.preview import app as preview_app
from tests.factories import auth_header, register, run_db
from tests.fakes import FakeObjectStore, FakeScanner
from tests.test_beta_channel import approve_build, approve_game, publish
from tests.test_creator_flow import (
    WEB_ZIP,
    add_release,
    make_admin,
    run_worker_once,
    setup_game,
    upload_build,
)

PRICE = 150_000  # 1 500 Kz


@dataclass
class FakeProvider:
    name: str = "simulated"
    states: dict[str, PaymentState] = field(default_factory=dict)
    created: list[dict[str, Any]] = field(default_factory=list)
    fail_with: str | None = None

    async def create_payment(
        self, *, idempotency_key: str, mobile: str, amount_minor: int, callback_url: str | None
    ) -> str:
        if self.fail_with:
            raise PaymentError(self.fail_with)
        tx = f"tx-{len(self.created) + 1}"
        self.created.append({"key": idempotency_key, "mobile": mobile, "amount": amount_minor})
        self.states[tx] = PaymentState("pending")
        return tx

    async def get_payment(self, tx_id: str) -> PaymentState:
        return self.states[tx_id]

    def accept(self, tx: str, amount_minor: int = PRICE) -> None:
        self.states[tx] = PaymentState("accepted", amount=Decimal(format_amount(amount_minor)))


@pytest.fixture
def provider(portal: TestClient) -> Iterator[FakeProvider]:
    fake = FakeProvider()
    portal.app.dependency_overrides[get_payment_provider] = lambda: fake  # type: ignore[attr-defined]
    yield fake


def skip_refresh_throttle(order_id: str) -> None:
    async def go(s: AsyncSession) -> None:
        await s.execute(
            update(Order)
            .where(Order.id == uuid.UUID(order_id))
            .values(updated_at=datetime.now(UTC) - timedelta(seconds=10))
        )

    run_db(go)


def paid_game(
    client: TestClient, store: FakeObjectStore, scanner: FakeScanner, slug: str = "jogo-pago"
) -> dict[str, Any]:
    dev = auth_header(register(client, f"dev-{slug}@example.ao")["access_token"])
    admin = auth_header(register(client, f"admin-{slug}@example.ao")["access_token"])
    make_admin(f"admin-{slug}@example.ao")
    game = setup_game(client, dev, slug)
    too_cheap = client.patch(f"/v1/dev/games/{game['id']}", json={"price_minor": 100}, headers=dev)
    assert too_cheap.status_code == 422
    priced = client.patch(f"/v1/dev/games/{game['id']}", json={"price_minor": PRICE}, headers=dev)
    assert priced.json()["price_minor"] == PRICE
    game = add_release(client, dev, game["id"], platform="desktop", os="linux")
    game = add_release(client, dev, game["id"], platform="web", os="any")
    releases = {r["platform"]: r["id"] for r in game["releases"]}
    desktop_build = publish(client, dev, store, scanner, releases["desktop"], "1.0.0", "stable")
    upload_build(client, dev, store, releases["web"], WEB_ZIP)
    run_worker_once(store, scanner)
    web_build = client.get(f"/v1/dev/games/{game['id']}", headers=dev).json()
    web_build_id = next(r for r in web_build["releases"] if r["platform"] == "web")["builds"][0][
        "id"
    ]
    client.post(f"/v1/dev/games/{game['id']}/submit", headers=dev)
    approve_game(client, admin, game["id"])
    approve_build(client, admin, desktop_build)
    approve_build(client, admin, web_build_id)
    return {
        "id": game["id"],
        "slug": slug,
        "dev": dev,
        "admin": admin,
        "desktop_release": releases["desktop"],
        "web_build": web_build_id,
    }


def test_price_in_catalog_and_paid_games_cannot_be_claimed(
    portal: TestClient, store: FakeObjectStore, scanner: FakeScanner
) -> None:
    g = paid_game(portal, store, scanner)
    (summary,) = portal.get("/v1/games").json()["items"]
    assert (summary["price_minor"], summary["currency"]) == (PRICE, "AOA")
    detail = portal.get(f"/v1/games/{g['slug']}").json()
    web = next(r for r in detail["releases"] if r["platform"] == "web")
    assert web["play_url"] is None  # pago: sem URL público

    # Build Web paga NÃO foi copiada para o bucket público.
    assert store.keys("loengo-play") == []

    player = auth_header(register(portal, "jogador@example.ao")["access_token"])
    claim = portal.put(f"/v1/library/{g['id']}", headers=player)
    assert (claim.status_code, claim.json()["detail"]) == (402, "payment_required")
    assert portal.get(f"/v1/games/{g['slug']}/play", headers=player).status_code == 402
    assert (
        portal.get(f"/v1/releases/{g['desktop_release']}/manifest", headers=player).status_code
        == 403
    )

    # O dono do estúdio tem o jogo sem pagar.
    assert portal.put(f"/v1/library/{g['id']}", headers=g["dev"]).status_code == 204
    (entry,) = portal.get("/v1/library", headers=g["dev"]).json()
    assert entry["source"] == "dev"


def test_purchase_flow_grants_the_game(
    portal: TestClient, store: FakeObjectStore, scanner: FakeScanner, provider: FakeProvider
) -> None:
    g = paid_game(portal, store, scanner)
    player = auth_header(register(portal, "jogador@example.ao")["access_token"])

    bad = portal.post(f"/v1/games/{g['id']}/orders", json={"mobile": "12345"}, headers=player)
    assert bad.status_code == 422
    r = portal.post(
        f"/v1/games/{g['id']}/orders", json={"mobile": "+244 923 456 789"}, headers=player
    )
    assert r.status_code == 201, r.text
    order = r.json()
    assert (order["status"], order["amount_minor"], order["mobile_masked"]) == (
        "pending",
        PRICE,
        "9•••••789",
    )
    assert provider.created == [{"key": order["id"], "mobile": "923456789", "amount": PRICE}]

    # Segundo pedido enquanto o primeiro está pendente: devolve o mesmo, sem nova cobrança.
    again = portal.post(f"/v1/games/{g['id']}/orders", json={"mobile": "923456789"}, headers=player)
    assert again.json()["id"] == order["id"] and len(provider.created) == 1

    # O telemóvel completo nunca fica na base de dados.
    async def stored(s: AsyncSession) -> Order:
        return (await s.scalars(select(Order))).one()

    assert "923456789" not in str(vars(run_db(stored)))

    provider.accept("tx-1")
    skip_refresh_throttle(order["id"])
    paid = portal.get(f"/v1/orders/{order['id']}", headers=player).json()
    assert paid["status"] == "paid" and paid["paid_at"]

    (entry,) = portal.get("/v1/library", headers=player).json()
    assert entry["source"] == "purchase"
    assert (
        portal.get(f"/v1/releases/{g['desktop_release']}/manifest", headers=player).status_code
        == 200
    )
    assert portal.put(f"/v1/library/{g['id']}", headers=player).status_code == 204  # idempotente
    dup = portal.post(f"/v1/games/{g['id']}/orders", json={"mobile": "923456789"}, headers=player)
    assert dup.json()["detail"] == "already_owned"

    other = auth_header(register(portal, "outro@example.ao")["access_token"])
    assert portal.get(f"/v1/orders/{order['id']}", headers=other).status_code == 404
    assert [o["status"] for o in portal.get("/v1/orders", headers=player).json()] == ["paid"]

    audit = portal.get(f"/v1/admin/audit?target_id={order['id']}", headers=g["admin"]).json()
    assert audit[0]["action"] == "order.paid"


def test_refused_expired_and_mismatched_payments_do_not_grant(
    portal: TestClient, store: FakeObjectStore, scanner: FakeScanner, provider: FakeProvider
) -> None:
    g = paid_game(portal, store, scanner)
    player = auth_header(register(portal, "jogador@example.ao")["access_token"])

    def buy() -> str:
        r = portal.post(f"/v1/games/{g['id']}/orders", json={"mobile": "923456789"}, headers=player)
        assert r.status_code == 201, r.text
        order_id: str = r.json()["id"]
        skip_refresh_throttle(order_id)
        return order_id

    first = buy()
    provider.states["tx-1"] = PaymentState("rejected", "refused_by_client")
    refused = portal.get(f"/v1/orders/{first}", headers=player).json()
    assert (refused["status"], refused["failure_reason"]) == ("failed", "refused_by_client")

    second = buy()

    async def age(s: AsyncSession) -> None:
        await s.execute(
            update(Order)
            .where(Order.id == uuid.UUID(second))
            .values(
                created_at=datetime.now(UTC) - timedelta(hours=1),
                updated_at=datetime.now(UTC) - timedelta(hours=1),
            )
        )

    run_db(age)
    expired = portal.get(f"/v1/orders/{second}", headers=player).json()
    assert (expired["status"], expired["failure_reason"]) == ("expired", "payment_timeout")

    third = buy()
    provider.accept("tx-3", amount_minor=100)  # valor diferente do pedido
    mismatch = portal.get(f"/v1/orders/{third}", headers=player).json()
    assert (mismatch["status"], mismatch["failure_reason"]) == ("failed", "amount_mismatch")

    provider.fail_with = "provider_unavailable"
    down = portal.post(f"/v1/games/{g['id']}/orders", json={"mobile": "923456789"}, headers=player)
    assert (down.status_code, down.json()["detail"]) == (503, "provider_unavailable")

    async def library(s: AsyncSession) -> int:
        return len((await s.scalars(select(LibraryEntry))).all())

    assert run_db(library) == 0


def test_callback_only_triggers_a_provider_check(
    portal: TestClient, store: FakeObjectStore, scanner: FakeScanner, provider: FakeProvider
) -> None:
    g = paid_game(portal, store, scanner)
    player = auth_header(register(portal, "jogador@example.ao")["access_token"])
    order = portal.post(
        f"/v1/games/{g['id']}/orders", json={"mobile": "923456789"}, headers=player
    ).json()
    url = f"/v1/payments/proxypay/callback/{order['id']}"

    assert portal.post(f"{url}/assinatura-falsa", json={"status": "accepted"}).status_code == 404
    # Assinatura certa, mas o corpo diz "accepted" e o fornecedor ainda não: não conta.
    sig = callback_signature(get_settings(), uuid.UUID(order["id"]))
    assert portal.post(f"{url}/{sig}", json={"status": "accepted"}).status_code == 204
    assert portal.get(f"/v1/orders/{order['id']}", headers=player).json()["status"] == "pending"

    provider.accept("tx-1")
    assert portal.post(f"{url}/{sig}", json={}).status_code == 204
    assert portal.get(f"/v1/orders/{order['id']}", headers=player).json()["status"] == "paid"


@pytest.fixture
def gateway(store: FakeObjectStore) -> Iterator[TestClient]:
    preview_app.dependency_overrides[get_object_store] = lambda: store
    with TestClient(preview_app) as client:
        yield client
    preview_app.dependency_overrides.clear()


def test_paid_web_game_is_served_only_with_a_signed_url(
    portal: TestClient,
    gateway: TestClient,
    store: FakeObjectStore,
    scanner: FakeScanner,
    provider: FakeProvider,
) -> None:
    g = paid_game(portal, store, scanner)
    player = auth_header(register(portal, "jogador@example.ao")["access_token"])
    order = portal.post(
        f"/v1/games/{g['id']}/orders", json={"mobile": "923456789"}, headers=player
    ).json()
    provider.accept("tx-1")
    skip_refresh_throttle(order["id"])
    portal.get(f"/v1/orders/{order['id']}", headers=player)

    access = portal.get(f"/v1/games/{g['slug']}/play", headers=player).json()
    prefix = f"http://{g['slug']}.play.localhost:8080/~p/"
    assert access["play_url"].startswith(prefix) and access["play_url"].endswith("/index.html")
    assert access["expires_in"] == get_settings().play_token_ttl_s
    path = access["play_url"].removeprefix(f"http://{g['slug']}.play.localhost:8080")
    host = {"Host": f"{g['slug']}.play.localhost:8080"}

    ok = gateway.get(path, headers=host)
    assert ok.status_code == 200 and b"ola" in ok.content
    assert "content-security-policy" not in ok.headers  # a CSP vem do proxy de borda
    js = gateway.get(path.replace("index.html", "game.js"), headers=host)
    assert js.status_code == 200  # recursos relativos herdam o token pelo caminho

    # Noutra origem (outro jogo), com token adulterado ou fora do inventário: 404.
    assert gateway.get(path, headers={"Host": "outro.play.localhost:8080"}).status_code == 404
    token = path.split("/")[2]
    assert gateway.get(path.replace(token, token[:-2] + "xx"), headers=host).status_code == 404
    assert gateway.get(path.replace("index.html", "../../x"), headers=host).status_code == 404


def test_price_change_moves_web_builds_between_public_and_private(
    portal: TestClient, store: FakeObjectStore, scanner: FakeScanner
) -> None:
    dev = auth_header(register(portal, "dev@example.ao")["access_token"])
    admin = auth_header(register(portal, "admin@example.ao")["access_token"])
    make_admin("admin@example.ao")
    game = setup_game(portal, dev, "muda-preco")
    game = add_release(portal, dev, game["id"], platform="web", os="any")
    upload_build(portal, dev, store, game["releases"][0]["id"], WEB_ZIP)
    run_worker_once(store, scanner)
    build_id = portal.get(f"/v1/dev/games/{game['id']}", headers=dev).json()["releases"][0][
        "builds"
    ][0]["id"]
    portal.post(f"/v1/dev/games/{game['id']}/submit", headers=dev)
    approve_build(portal, admin, build_id)
    assert len(store.keys("loengo-play")) == 2  # grátis: público

    # Volta a rascunho (rejeição) para poder mudar o preço.
    portal.post(
        f"/v1/admin/games/{game['id']}/review",
        json={"decision": "reject", "note": "preço"},
        headers=admin,
    )
    # Builds publicadas pela CLI de admin só existem no bucket público: simula-se apagando
    # os originais privados. Tornar o jogo pago tem de os copiar antes de apagar os públicos.
    public = store.keys("loengo-play")
    for key in public:
        store.objects.pop(("loengo-builds", key), None)
    portal.patch(f"/v1/dev/games/{game['id']}", json={"price_minor": PRICE}, headers=dev)
    assert store.keys("loengo-play") == []  # pago: removido do bucket público
    assert set(public) <= set(store.keys("loengo-builds"))  # e preservado no privado
    portal.patch(f"/v1/dev/games/{game['id']}", json={"price_minor": 0}, headers=dev)
    assert len(store.keys("loengo-play")) == 2  # grátis outra vez
