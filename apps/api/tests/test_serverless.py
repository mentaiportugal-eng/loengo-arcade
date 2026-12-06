"""API na Vercel: configuração do Firebase, cron das sessões abandonadas e IP do cliente."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.core.audit import client_ip
from app.core.config import Settings, get_settings
from app.db.store import make_client
from tests.factories import create_game
from tests.test_sessions import _get, _rewind_start, _start


def test_firebase_settings_from_vercel_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FIREBASE_PROJECT_ID", "loengo-prod")
    monkeypatch.setenv("FIREBASE_SERVICE_ACCOUNT", '{"private_key": "segredo-123"}')
    monkeypatch.delenv("LOENGO_FIREBASE_PROJECT_ID", raising=False)
    monkeypatch.delenv("LOENGO_FIRESTORE_EMULATOR_HOST", raising=False)
    settings = Settings(_env_file=None, env="dev")
    assert settings.firebase_project_id == "loengo-prod"
    assert settings.firebase_service_account is not None
    assert "segredo-123" not in repr(settings)  # o JSON da conta de serviço é secreto


def test_emulator_is_refused_in_prod() -> None:
    settings = get_settings().model_copy(
        update={"env": "prod", "firestore_emulator_host": "localhost:8085"}
    )
    with pytest.raises(RuntimeError, match="FIRESTORE_EMULATOR_HOST"):
        make_client(settings)


@pytest.fixture
def with_cron_secret(api: TestClient) -> Iterator[TestClient]:
    settings = get_settings().model_copy(update={"cron_secret": "s" * 40})
    api.app.dependency_overrides[get_settings] = lambda: settings  # type: ignore[attr-defined]
    yield api
    api.app.dependency_overrides.pop(get_settings, None)  # type: ignore[attr-defined]


def test_cron_closes_stale_sessions(with_cron_secret: TestClient) -> None:
    api = with_cron_secret
    ids = create_game("cron-sessoes", web=True)
    stale = _start(api, ids["web_release"])
    fresh = _start(api, ids["web_release"])
    _rewind_start(stale, 600)

    path = "/internal/cron/reap-sessions"
    assert api.get(path).status_code == 404
    assert api.get(path, headers={"Authorization": "Bearer errado"}).status_code == 404
    response = api.get(path, headers={"Authorization": f"Bearer {'s' * 40}"})
    assert response.status_code == 200
    assert response.json() == {"closed": 1}
    assert _get(stale).end_reason == "timeout"
    assert _get(fresh).ended_at is None


def test_cron_does_not_exist_without_secret(api: TestClient) -> None:
    response = api.get("/internal/cron/reap-sessions", headers={"Authorization": "Bearer "})
    assert response.status_code == 404


def _request(headers: dict[str, str]) -> Request:
    return Request(
        {
            "type": "http",
            "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
            "client": ("10.0.0.1", 1234),
        }
    )


def test_client_ip_from_platform_header(monkeypatch: pytest.MonkeyPatch) -> None:
    request = _request({"X-Real-IP": "203.0.113.7, 10.0.0.9"})
    assert client_ip(request) == "10.0.0.1"  # sem client_ip_header: o IP da ligação
    settings = get_settings().model_copy(update={"client_ip_header": "x-real-ip"})
    monkeypatch.setattr("app.core.audit.get_settings", lambda: settings)
    assert client_ip(request) == "203.0.113.7"
    assert client_ip(_request({})) == "10.0.0.1"  # sem o cabeçalho: o IP da ligação


def test_vercel_oidc_token_feeds_workload_identity_credentials() -> None:
    from fastapi import FastAPI

    from app.core import gcp_oidc

    app = FastAPI()

    @app.get("/x")
    async def x() -> dict[str, str | None]:
        return {"token": gcp_oidc.current_token()}

    app.add_middleware(gcp_oidc.VercelOidcMiddleware)
    with TestClient(app) as client:
        body = client.get("/x", headers={"x-vercel-oidc-token": "jwt-da-vercel"}).json()
    assert body == {"token": "jwt-da-vercel"}

    provider = "projects/123/locations/global/workloadIdentityPools/vercel/providers/vercel"
    sa = "firebase-adminsdk@loengo-prod.iam.gserviceaccount.com"
    creds = gcp_oidc.workload_identity_credentials(provider, sa)
    assert creds._audience == f"//iam.googleapis.com/{provider}"
    assert creds.service_account_email == sa
    assert creds._subject_token_supplier.get_subject_token(None, None) == "jwt-da-vercel"
