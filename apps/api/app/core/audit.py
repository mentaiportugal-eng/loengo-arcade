"""Registo de eventos de auditoria (na mesma transação da ação auditada)."""

import uuid
from typing import Any

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import AuditEvent


def client_ip(request: Request | None) -> str | None:
    """IP do cliente: do cabeçalho da plataforma (client_ip_header) ou da ligação."""
    if request is None:
        return None
    header = get_settings().client_ip_header
    if header:
        # Só o primeiro valor: o que a plataforma (Vercel) acrescentou ao pedido.
        value = request.headers.get(header, "").split(",")[0].strip()
        if value:
            return value[:64]
    return request.client.host[:64] if request.client else None


def record(
    session: AsyncSession,
    action: str,
    *,
    target_type: str,
    target_id: uuid.UUID | None,
    actor_id: uuid.UUID | None = None,
    request: Request | None = None,
    **data: Any,
) -> None:
    """Adiciona o evento à sessão; fica gravado no commit da própria ação (ou em nenhum)."""
    session.add(
        AuditEvent(
            actor_id=actor_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            ip=client_ip(request),
            data={k: v for k, v in data.items() if v is not None},
        )
    )
