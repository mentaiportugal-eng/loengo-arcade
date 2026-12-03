"""Fixtures de teste.

Testes que precisam de base de dados usam o fixture `api` (ou `db`) e só correm com
ANHARA_TEST_DATABASE_URL definido (CI, ou localmente com `pnpm infra:up`).
Cada teste começa com as tabelas vazias.
"""

import asyncio
import os
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest

TEST_DB_URL = os.environ.get("ANHARA_TEST_DATABASE_URL")
# Chave de assinatura descartável, por execução de testes.
TEST_SIGNING_KEY = Path(tempfile.mkdtemp(prefix="anhara-test-keys-")) / "signing.pem"

# Tem de acontecer antes de importar a app (get_settings é cached).
os.environ["ANHARA_ENV"] = "test"
os.environ["ANHARA_MANIFEST_SIGNING_KEY_PATH"] = str(TEST_SIGNING_KEY)
os.environ["ANHARA_MANIFEST_SIGNING_KEY_ID"] = "test-1"
os.environ["ANHARA_REFRESH_COOKIE_SECURE"] = "false"  # TestClient usa http://testserver
os.environ["ANHARA_SESSION_REAPER_ENABLED"] = "false"
os.environ["ANHARA_RATE_LIMIT_BACKEND"] = "memory"
if TEST_DB_URL:
    os.environ["ANHARA_DATABASE_URL"] = TEST_DB_URL

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.object_store import get_object_store  # noqa: E402
from app.core.ratelimit import MemoryLimiter, get_limiter  # noqa: E402
from app.core.signing import generate_private_key_pem  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_sessionmaker  # noqa: E402
from app.main import create_app  # noqa: E402
from tests.fakes import FakeObjectStore, FakeScanner  # noqa: E402

API_DIR = Path(__file__).resolve().parents[1]
generate_private_key_pem(TEST_SIGNING_KEY)


def alembic_config(database_url: str) -> Config:
    cfg = Config(str(API_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_DIR / "alembic"))
    cfg.attributes["database_url"] = database_url
    cfg.attributes["configure_logger"] = False
    return cfg


@pytest.fixture
def client() -> Iterator[TestClient]:
    """Cliente sem base de dados (health, CORS)."""
    with TestClient(create_app()) as c:
        yield c


@pytest.fixture(scope="session")
def migrated_db() -> None:
    if not TEST_DB_URL:
        pytest.skip("ANHARA_TEST_DATABASE_URL não definido")
    command.upgrade(alembic_config(TEST_DB_URL), "head")


async def _truncate_all() -> None:
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    async with get_sessionmaker()() as session:
        await session.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
        await session.commit()


@pytest.fixture(autouse=True)
def _reset_rate_limits() -> None:
    limiter = get_limiter()
    if isinstance(limiter, MemoryLimiter):
        limiter.reset()


@pytest.fixture
def db(migrated_db: None) -> Iterator[None]:
    asyncio.run(_truncate_all())
    yield


@pytest.fixture
def api(db: None) -> Iterator[TestClient]:
    with TestClient(create_app()) as c:
        yield c


# --- Portal de criadores: storage e antivírus em memória ------------------------------


@pytest.fixture
def store() -> FakeObjectStore:
    return FakeObjectStore()


@pytest.fixture
def scanner() -> FakeScanner:
    return FakeScanner()


@pytest.fixture
def portal(db: None, store: FakeObjectStore) -> Iterator[TestClient]:
    app = create_app()
    app.dependency_overrides[get_object_store] = lambda: store
    with TestClient(app) as client:
        yield client
