import uuid
from datetime import datetime

from app.db.enums import OrderStatus
from app.db.store import TimestampedDoc


class Order(TimestampedDoc):
    """Compra de um jogo. O preço é copiado no momento da compra (o do jogo pode mudar).

    O número de telemóvel completo NUNCA é guardado: vai só para o fornecedor de pagamentos;
    aqui fica a versão mascarada (ex.: 9•••••456) para o histórico do jogador.
    """

    collection = "orders"

    user_id: uuid.UUID | None = None
    game_id: uuid.UUID
    amount_minor: int
    currency: str
    status: OrderStatus = OrderStatus.PENDING
    provider: str
    provider_tx_id: str | None = None
    mobile_masked: str
    # Código estável do motivo (ex.: "refused_by_client", "insufficient_funds").
    failure_reason: str | None = None
    paid_at: datetime | None = None

    def unique_keys(self) -> dict[str, str]:
        keys: dict[str, str] = {}
        # No máximo uma compra pendente por jogador e jogo.
        if self.status == OrderStatus.PENDING and self.user_id is not None:
            keys["pending"] = f"{self.user_id}|{self.game_id}"
        if self.provider_tx_id is not None:
            keys["provider_tx"] = f"{self.provider}|{self.provider_tx_id}"
        return keys
