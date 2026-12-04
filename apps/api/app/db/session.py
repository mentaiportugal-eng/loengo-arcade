from collections.abc import AsyncIterator
from functools import lru_cache

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.observability import instrument_engine


@lru_cache
def get_engine() -> AsyncEngine:
    settings = get_settings()
    if settings.env == "test":
        # Os testes abrem vários event loops; ligações em pool ficariam presas ao loop antigo.
        engine = create_async_engine(settings.database_url, poolclass=NullPool)
    else:
        engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    instrument_engine(engine)
    return engine


@lru_cache
def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(get_engine(), expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    """Dependência FastAPI: uma sessão por pedido."""
    async with get_sessionmaker()() as session:
        yield session
