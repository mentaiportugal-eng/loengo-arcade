import uuid
from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPkMixin, str_enum
from app.db.enums import OrderStatus


class Order(UUIDPkMixin, TimestampMixin, Base):
    """Compra de um jogo. O preço é copiado no momento da compra (o do jogo pode mudar).

    O número de telemóvel completo NUNCA é guardado: vai só para o fornecedor de pagamentos;
    aqui fica a versão mascarada (ex.: 9•••••456) para o histórico do jogador.
    """

    __tablename__ = "orders"

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    game_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("games.id", ondelete="RESTRICT"))
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3))
    status: Mapped[OrderStatus] = mapped_column(
        str_enum(OrderStatus, "order_status"),
        default=OrderStatus.PENDING,
        server_default=OrderStatus.PENDING,
    )
    provider: Mapped[str] = mapped_column(String(32))
    provider_tx_id: Mapped[str | None] = mapped_column(String(128))
    mobile_masked: Mapped[str] = mapped_column(String(16))
    # Código estável do motivo (ex.: "refused_by_client", "insufficient_funds").
    failure_reason: Mapped[str | None] = mapped_column(String(64))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint("amount_minor > 0", name="positive_amount"),
        # No máximo uma compra pendente por jogador e jogo.
        Index(
            "uq_orders_one_pending",
            "user_id",
            "game_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
        Index("uq_orders_provider_tx", "provider", "provider_tx_id", unique=True),
    )
