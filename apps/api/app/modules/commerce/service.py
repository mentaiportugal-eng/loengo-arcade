"""Encomendas de jogos pagos: criação, atualização a partir do fornecedor e posse do jogo."""

import base64
import hashlib
import hmac
import logging
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record
from app.core.config import Settings
from app.core.payments import PaymentError, PaymentProvider, format_amount
from app.db.enums import LibrarySource, OrderStatus
from app.db.models import Game, LibraryEntry, Order, Studio, User

log = logging.getLogger("loengo.commerce")

# O jogador está a fazer polling: não perguntar ao fornecedor mais do que isto.
MIN_REFRESH_INTERVAL = timedelta(seconds=2)


def callback_signature(settings: Settings, order_id: uuid.UUID) -> str:
    """Segredo no URL de callback: só a ProxyPay (que o recebeu de nós) o conhece. Não
    autentica o conteúdo (que é ignorado); evita que terceiros nos façam consultar o
    fornecedor à vontade."""
    key = hmac.new(settings.jwt_secret.encode(), b"loengo:payment-callback:v1", hashlib.sha256)
    mac = hmac.new(key.digest(), str(order_id).encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(mac).rstrip(b"=").decode()


def callback_url(settings: Settings, order_id: uuid.UUID) -> str | None:
    base = settings.public_api_url.rstrip("/")
    if not base.startswith("https://"):
        return None  # em dev a ProxyPay não chega a localhost: o polling resolve
    return (
        f"{base}/v1/payments/proxypay/callback/{order_id}/{callback_signature(settings, order_id)}"
    )


async def owns_game(session: AsyncSession, user: User, game: Game) -> bool:
    entry = await session.scalar(
        select(LibraryEntry.id).where(
            LibraryEntry.user_id == user.id, LibraryEntry.game_id == game.id
        )
    )
    return entry is not None


async def is_studio_owner(session: AsyncSession, user: User, game: Game) -> bool:
    owner = await session.scalar(select(Studio.owner_id).where(Studio.id == game.studio_id))
    return owner == user.id


async def grant(
    session: AsyncSession, user_id: uuid.UUID, game_id: uuid.UUID, source: LibrarySource
) -> None:
    await session.execute(
        insert(LibraryEntry)
        .values(id=uuid.uuid4(), user_id=user_id, game_id=game_id, source=source)
        .on_conflict_do_update(
            index_elements=[LibraryEntry.user_id, LibraryEntry.game_id],
            set_={"hidden": False, "source": source},
        )
    )


async def refresh_order(
    session: AsyncSession,
    settings: Settings,
    provider: PaymentProvider | None,
    order_id: uuid.UUID,
    request: Request | None = None,
    *,
    force: bool = False,
) -> Order | None:
    """Pergunta o estado ao fornecedor e aplica-o. Seguro com chamadas concorrentes
    (callback + polling): a linha fica bloqueada até ao commit."""
    order = await session.scalar(select(Order).where(Order.id == order_id).with_for_update())
    if order is None or order.status != OrderStatus.PENDING:
        return order
    now = datetime.now(UTC)
    if not force and now - order.updated_at < MIN_REFRESH_INTERVAL:
        return order
    if provider is None or provider.name != order.provider or not order.provider_tx_id:
        return order

    try:
        state = await provider.get_payment(order.provider_tx_id)
    except PaymentError as exc:
        log.warning("order %s: provider error %s", order.id, exc.code)
        state = None

    if state is not None and state.status == "accepted":
        expected = Decimal(format_amount(order.amount_minor))
        if state.amount is not None and state.amount != expected:
            # Nunca deve acontecer: o valor vem do nosso pedido. Não entregar o jogo.
            log.error("order %s: amount mismatch %s != %s", order.id, state.amount, expected)
            order.status = OrderStatus.FAILED
            order.failure_reason = "amount_mismatch"
        else:
            order.status = OrderStatus.PAID
            order.paid_at = now
            assert order.user_id is not None
            await grant(session, order.user_id, order.game_id, LibrarySource.PURCHASE)
            record(
                session,
                "order.paid",
                target_type="order",
                target_id=order.id,
                actor_id=order.user_id,
                request=request,
                game_id=str(order.game_id),
                amount_minor=order.amount_minor,
            )
    elif state is not None and state.status == "rejected":
        order.status = OrderStatus.FAILED
        order.failure_reason = state.reason or "payment_refused"
    elif now - order.created_at > timedelta(seconds=settings.order_expiry_s):
        order.status = OrderStatus.EXPIRED
        order.failure_reason = "payment_timeout"
    order.updated_at = now  # marca a última consulta (limita o polling ao fornecedor)
    await session.commit()
    return order
