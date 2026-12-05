from fastapi import APIRouter

from app.api.deps import DbSession
from app.modules.hub import service
from app.modules.hub.schemas import HubOut, StudioOut

router = APIRouter(tags=["hub"])


@router.get("/v1/hub", operation_id="getHub")
async def get_hub(session: DbSession) -> HubOut:
    """Página inicial: destaque, jogos em alta (agregados) e atividade pública do catálogo."""
    return await service.build_hub(session)


@router.get("/v1/studios", operation_id="listStudios")
async def list_studios(session: DbSession) -> list[StudioOut]:
    """Estúdios com pelo menos um jogo publicado."""
    return await service.list_studios(session)
