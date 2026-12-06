"""Encomendas de jogos pagos: criação, atualização a partir do fornecedor e posse do jogo."""

import base64
import hashlib
import hmac
import logging
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi import Request

from app.core.audit import record
from app.core.config import Settings
from app.core.payments import PaymentError, PaymentProvider, format_amount
from app.db.enums import LibrarySource, OrderStatus
from app.db.models import Game, LibraryEntry, Order, User
from app.db.store import Store, run_transaction
from app.modules.creator.access import is_game_team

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


async def owns_game(session: Store, user: User, game: Game) -> bool:
    return await session.query(LibraryEntry).eq(user_id=user.id, game_id=game.id).exists()


async def is_studio_owner(session: Store, user: User, game: Game) -> bool:
    """Dono ou membro do estúdio do jogo (a equipa recebe os próprios jogos sem pagar)."""
    return await is_game_team(session, user, game)


async def grant(
    session: Store, user_id: uuid.UUID, game_id: uuid.UUID, source: LibrarySource
) -> None:
    entry = await session.query(LibraryEntry).eq(user_id=user_id, game_id=game_id).first()
    if entry is None:
        session.add(LibraryEntry(user_id=user_id, game_id=game_id, source=source))
    else:
        entry.hidden = False
        entry.source = source


async def refresh_order(
    session: Store,
    settings: Settings,
    provider: PaymentProvider | None,
    order_id: uuid.UUID,
    request: Request | None = None,
    *,
    force: bool = False,
) -> Order | None:
    """Pergunta o estado ao fornecedor e aplica-o. Seguro com chamadas concorrentes
    (callback + polling): o resultado é aplicado numa transação, só se a encomenda ainda
    estiver pendente."""
    order = await session.get(Order, order_id)
    if order is None or order.status != OrderStatus.PENDING:
        return order
    if not force and datetime.now(UTC) - order.updated_at < MIN_REFRESH_INTERVAL:
        return order
    if provider is None or provider.name != order.provider or not order.provider_tx_id:
        return order

    try:
        state = await provider.get_payment(order.provider_tx_id)
    except PaymentError as exc:
        log.warning("order %s: provider error %s", order.id, exc.code)
        state = None

    async def apply(tx: Store) -> None:
        current = await tx.get(Order, order_id)
        if current is None or current.status != OrderStatus.PENDING:
            return
        now = datetime.now(UTC)
        if state is not None and state.status == "accepted":
            expected = Decimal(format_amount(current.amount_minor))
            if state.amount is not None and state.amount != expected:
                # Nunca deve acontecer: o valor vem do nosso pedido. Não entregar o jogo.
                log.error("order %s: amount mismatch %s != %s", current.id, state.amount, expected)
                current.status = OrderStatus.FAILED
                current.failure_reason = "amount_mismatch"
            else:
                current.status = OrderStatus.PAID
                current.paid_at = now
                assert current.user_id is not None
                await grant(tx, current.user_id, current.game_id, LibrarySource.PURCHASE)
                record(
                    tx,
                    "order.paid",
                    target_type="order",
                    target_id=current.id,
                    actor_id=current.user_id,
                    request=request,
                    game_id=str(current.game_id),
                    amount_minor=current.amount_minor,
                )
        elif state is not None and state.status == "rejected":
            current.status = OrderStatus.FAILED
            current.failure_reason = state.reason or "payment_refused"
        elif now - current.created_at > timedelta(seconds=settings.order_expiry_s):
            current.status = OrderStatus.EXPIRED
            current.failure_reason = "payment_timeout"
        current.updated_at = now  # marca a última consulta (limita o polling ao fornecedor)

    await run_transaction(session.client, apply)
    await session.refresh(order)
    return order
