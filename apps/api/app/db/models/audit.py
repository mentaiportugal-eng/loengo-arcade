import uuid
from typing import Any

from pydantic import Field

from app.db.store import CreatedDoc


class AuditEvent(CreatedDoc):
    """Registo imutável de ações relevantes (revisões, publicações, ativações, uploads).

    actor_id None = sistema (worker, CLI). `data` guarda o contexto (ex.: nota da revisão).
    """

    collection = "audit_events"

    actor_id: uuid.UUID | None = None
    action: str
    target_type: str
    target_id: uuid.UUID | None = None
    ip: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)
