"""Fixtures de teste.

Testes que precisam de dados usam o fixture `api` (ou `db`) e só correm com o emulador do
Firestore (LOENGO_TEST_FIRESTORE_EMULATOR_HOST, ex.: localhost:8085; `pnpm infra:up` ou CI).
Cada teste começa com a base de dados vazia.
"""

import os
import tempfile
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest

EMULATOR = os.environ.get("LOENGO_TEST_FIRESTORE_EMULATOR_HOST")
TEST_PROJECT = "loengo-test"
# Chave de assinatura descartável, por execução de testes.
TEST_SIGNING_KEY = Path(tempfile.mkdtemp(prefix="loengo-test-keys-")) / "signing.pem"

# Tem de acontecer antes de importar a app (get_settings é cached).
os.environ["LOENGO_ENV"] = "test"
os.environ["LOENGO_MANIFEST_SIGNING_KEY_PATH"] = str(TEST_SIGNING_KEY)
os.environ["LOENGO_MANIFEST_SIGNING_KEY_ID"] = "test-1"
os.environ["LOENGO_REFRESH_COOKIE_SECURE"] = "false"  # TestClient usa http://testserver
os.environ["LOENGO_SESSION_REAPER_ENABLED"] = "false"
os.environ["LOENGO_RATE_LIMIT_BACKEND"] = "memory"
os.environ["LOENGO_FIREBASE_PROJECT_ID"] = TEST_PROJECT
os.environ.pop("FIREBASE_SERVICE_ACCOUNT", None)
if EMULATOR:
    os.environ["LOENGO_FIRESTORE_EMULATOR_HOST"] = EMULATOR

from fastapi.testclient import TestClient  # noqa: E402

from app.core.object_store import get_object_store  # noqa: E402
from app.core.ratelimit import MemoryLimiter, get_limiter  # noqa: E402
from app.core.signing import generate_private_key_pem  # noqa: E402
from app.main import create_app  # noqa: E402
from tests.fakes import FakeObjectStore, FakeScanner  # noqa: E402

generate_private_key_pem(TEST_SIGNING_KEY)


def clear_firestore() -> None:
    """Apaga todos os documentos do emulador (API própria do emulador)."""
    url = f"http://{EMULATOR}/emulator/v1/projects/{TEST_PROJECT}/databases/(default)/documents"
    request = urllib.request.Request(url, method="DELETE")
    with urllib.request.urlopen(request, timeout=10):  # noqa: S310
        pass


@pytest.fixture
def client() -> Iterator[TestClient]:
    """Cliente sem base de dados (health, CORS)."""
    with TestClient(create_app()) as c:
        yield c


@pytest.fixture(autouse=True)
def _reset_rate_limits() -> None:
    limiter = get_limiter()
    if isinstance(limiter, MemoryLimiter):
        limiter.reset()


@pytest.fixture
def db() -> Iterator[None]:
    if not EMULATOR:
        pytest.skip("LOENGO_TEST_FIRESTORE_EMULATOR_HOST não definido")
    clear_firestore()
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
