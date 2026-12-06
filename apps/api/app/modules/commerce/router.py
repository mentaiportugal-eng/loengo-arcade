"""Compra de jogos pagos (Multicaixa Express via ProxyPay).

Fluxo: o jogador indica o telemóvel → POST /v1/games/{id}/orders → a app Multicaixa Express
pede-lhe a confirmação → a UI faz polling de GET /v1/orders/{id} (e a ProxyPay chama o
callback) → quando aceite, o jogo entra na biblioteca (source=purchase).
"""

import hmac
import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from app.api.deps import AppSettings, CurrentUser, DbSession
from app.core.payments import (
    PaymentError,
    PaymentProvider,
    get_payment_provider,
    mask_mobile,
    normalize_mobile,
)
from app.core.ratelimit import limit
from app.db.enums import GameStatus, OrderStatus
from app.db.models import Game, Order
from app.db.store import UniqueViolation
from app.modules.commerce.service import (
    callback_signature,
    callback_url,
    owns_game,
    refresh_order,
)

router = APIRouter(tags=["commerce"])
Provider = Annotated[PaymentProvider | None, Depends(get_payment_provider)]


class OrderIn(BaseModel):
    # Número Multicaixa Express (9XXXXXXXX; aceita +244).
    mobile: Annotated[str, Field(min_length=9, max_length=20)]


class OrderOut(BaseModel):
    id: uuid.UUID
    game_id: uuid.UUID
    game_slug: str
    game_title: str
    amount_minor: int
    currency: str
    status: OrderStatus
    failure_reason: str | None
    mobile_masked: str
    created_at: datetime
    paid_at: datetime | None


def _out(order: Order, game: Game) -> OrderOut:
    return OrderOut(
        id=order.id,
        game_id=game.id,
        game_slug=game.slug,
        game_title=game.title,
        amount_minor=order.amount_minor,
        currency=order.currency,
        status=order.status,
        failure_reason=order.failure_reason,
        mobile_masked=order.mobile_masked,
        created_at=order.created_at,
        paid_at=order.paid_at,
    )


@router.post(
    "/v1/games/{game_id}/orders",
    status_code=status.HTTP_201_CREATED,
    operation_id="createOrder",
    responses={
        404: {"description": "game_not_found"},
        409: {"description": "already_owned | game_is_free | order_pending"},
        422: {"description": "invalid_mobile"},
        429: {"description": "rate_limited"},
        502: {"description": "payment_request_rejected | provider_auth_failed"},
        503: {"description": "payments_unavailable | provider_unavailable"},
    },
    dependencies=[Depends(limit("order_create_ip", 30, 3600))],
)
async def create_order(
    game_id: uuid.UUID,
    body: OrderIn,
    user: CurrentUser,
    session: DbSession,
    settings: AppSettings,
    provider: Provider,
    request: Request,
) -> OrderOut:
    """Idempotente por jogo: se já houver uma compra pendente, devolve-a."""
    game = await session.get(Game, game_id)
    if game is None or game.status != GameStatus.PUBLISHED:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="game_not_found")
    if not game.is_paid:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="game_is_free")
    if await owns_game(session, user, game):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="already_owned")
    mobile = normalize_mobile(body.mobile)
    if mobile is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="invalid_mobile")
    if provider is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail="payments_unavailable")

    pending_order = (
        await session.query(Order)
        .eq(user_id=user.id, game_id=game.id, status=OrderStatus.PENDING)
        .first()
    )
    if pending_order is not None:
        pending = await refresh_order(
            session, settings, provider, pending_order.id, request, force=True
        )
        if pending is not None and pending.status == OrderStatus.PENDING:
            return _out(pending, game)
        if await owns_game(session, user, game):
            raise HTTPException(status.HTTP_409_CONFLICT, detail="already_owned")

    order = Order(
        id=uuid.uuid4(),
        user_id=user.id,
        game_id=game.id,
        amount_minor=game.price_minor,  # preço no momento da compra
        currency=game.currency,
        provider=provider.name,
        mobile_masked=mask_mobile(mobile),
    )
    session.add(order)
    try:
        await session.commit()  # reserva a "compra pendente" (chave única) antes de cobrar
    except UniqueViolation:  # outro pedido simultâneo criou-a primeiro
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, detail="order_pending") from None

    try:
        order.provider_tx_id = await provider.create_payment(
            idempotency_key=str(order.id),
            mobile=mobile,
            amount_minor=order.amount_minor,
            callback_url=callback_url(settings, order.id),
        )
    except PaymentError as exc:
        order.status = OrderStatus.FAILED
        order.failure_reason = exc.code
        await session.commit()
        code = (
            status.HTTP_503_SERVICE_UNAVAILABLE
            if exc.code == "provider_unavailable"
            else status.HTTP_502_BAD_GATEWAY
        )
        raise HTTPException(code, detail=exc.code) from None
    await session.commit()
    await session.refresh(order)
    return _out(order, game)


@router.get("/v1/orders", operation_id="listMyOrders")
async def list_orders(user: CurrentUser, session: DbSession) -> list[OrderOut]:
    orders = (
        await session.query(Order)
        .eq(user_id=user.id)
        .order_by("created_at", desc=True)
        .limit(50)
        .all()
    )
    games = await session.get_many(Game, {o.game_id for o in orders})
    return [_out(order, games[order.game_id]) for order in orders if order.game_id in games]


@router.get(
    "/v1/orders/{order_id}",
    operation_id="getOrder",
    responses={404: {"description": "order_not_found"}},
)
async def get_order(
    order_id: uuid.UUID,
    user: CurrentUser,
    session: DbSession,
    settings: AppSettings,
    provider: Provider,
    request: Request,
) -> OrderOut:
    """Estado da compra; enquanto pendente, consulta o fornecedor (a UI faz polling)."""
    existing = await session.get(Order, order_id)
    if existing is None or existing.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="order_not_found")
    order = await refresh_order(session, settings, provider, order_id, request)
    assert order is not None
    game = await session.get(Game, order.game_id)
    assert game is not None
    return _out(order, game)


@router.post(
    "/v1/payments/proxypay/callback/{order_id}/{signature}",
    status_code=status.HTTP_204_NO_CONTENT,
    include_in_schema=False,
)
async def proxypay_callback(
    order_id: uuid.UUID,
    signature: str,
    session: DbSession,
    settings: AppSettings,
    provider: Provider,
    request: Request,
) -> Response:
    """O corpo do callback NÃO é autenticado pela ProxyPay: é ignorado. O estado vem sempre
    de um GET autenticado à API do fornecedor."""
    if not hmac.compare_digest(signature, callback_signature(settings, order_id)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="not_found")
    await refresh_order(session, settings, provider, order_id, request, force=True)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
