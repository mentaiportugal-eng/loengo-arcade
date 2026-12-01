from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app import __version__
from app.db.session import get_session

router = APIRouter(tags=["health"])


class HealthOut(BaseModel):
    status: Literal["ok"]
    version: str


class ReadinessOut(BaseModel):
    status: Literal["ok", "degraded"]
    database: Literal["ok", "error"]


@router.get("/health", operation_id="getHealth")
async def health() -> HealthOut:
    """Liveness: o processo está vivo. Não toca em dependências externas."""
    return HealthOut(status="ok", version=__version__)


@router.get(
    "/health/ready",
    operation_id="getReadiness",
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadinessOut}},
)
async def readiness(
    response: Response, session: Annotated[AsyncSession, Depends(get_session)]
) -> ReadinessOut:
    """Readiness: dependências críticas (base de dados) respondem."""
    try:
        await session.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError):
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return ReadinessOut(status="degraded", database="error")
    return ReadinessOut(status="ok", database="ok")
