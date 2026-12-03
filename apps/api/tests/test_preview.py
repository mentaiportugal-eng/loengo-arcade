import time
import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.object_store import get_object_store
from app.core.preview import make_preview_token, verify_preview_token
from app.preview import app as preview_app
from tests.factories import auth_header, register
from tests.fakes import FakeObjectStore
from tests.test_creator_flow import (
    WEB_ZIP,
    add_release,
    make_admin,
    run_worker_once,
    setup_game,
    upload_build,
)


def test_token_roundtrip_expiry_and_tampering() -> None:
    settings = get_settings()
    build_id = uuid.uuid4()
    token = make_preview_token(settings, build_id)
    assert verify_preview_token(settings, token) == build_id

    expired = make_preview_token(
        settings, build_id, now=time.time() - 2 * settings.preview_token_ttl_s
    )
    assert verify_preview_token(settings, expired) is None

    bid, exp, sig = token.split(".")
    other = str(uuid.uuid4())
    assert verify_preview_token(settings, f"{other}.{exp}.{sig}") is None  # outra build
    assert verify_preview_token(settings, f"{bid}.{int(exp) + 9999}.{sig}") is None  # validade
    assert verify_preview_token(settings, "garbage") is None


@pytest.fixture
def preview(store: FakeObjectStore) -> Iterator[TestClient]:
    preview_app.dependency_overrides[get_object_store] = lambda: store
    with TestClient(preview_app) as client:
        yield client
    preview_app.dependency_overrides.clear()


def _pending_web_build(
    portal: TestClient, store: FakeObjectStore, scanner: object
) -> dict[str, str]:
    dev = auth_header(register(portal, "dev@example.ao")["access_token"])
    game = add_release(portal, dev, setup_game(portal, dev)["id"], platform="web", os="any")
    upload_build(portal, dev, store, game["releases"][0]["id"], WEB_ZIP)
    run_worker_once(store, scanner)  # type: ignore[arg-type]
    (build,) = portal.get(f"/v1/dev/games/{game['id']}", headers=dev).json()["releases"][0][
        "builds"
    ]
    return {"game_id": game["id"], "build_id": build["id"], "preview_url": build["preview_url"]}


def test_preview_serves_only_manifest_files_with_valid_token(
    portal: TestClient, preview: TestClient, store: FakeObjectStore, scanner: object
) -> None:
    info = _pending_web_build(portal, store, scanner)
    path = info["preview_url"].removeprefix("http://preview.play.localhost:8081")
    token = path.split("/")[1]

    ok = preview.get(path)
    assert ok.status_code == 200
    assert ok.text == "<html>ola</html>"
    assert ok.headers["content-type"].startswith("text/html")
    assert ok.headers["cache-control"] == "private, no-store"
    assert "frame-ancestors 'none'" in ok.headers["content-security-policy"]
    assert preview.get(f"/{token}/game.js").headers["content-type"].startswith("text/javascript")

    for bad in (f"/{token}/nao-existe.js", f"/{token}/../game.js", "/x.1.y/index.html"):
        assert preview.get(bad).status_code == 404


def test_rejected_builds_are_not_previewable(
    portal: TestClient, preview: TestClient, store: FakeObjectStore, scanner: object
) -> None:
    info = _pending_web_build(portal, store, scanner)
    admin_tokens = register(portal, "admin@example.ao")
    make_admin("admin@example.ao")
    portal.post(
        f"/v1/admin/builds/{info['build_id']}/review",
        json={"decision": "reject", "note": "conteúdo impróprio"},
        headers=auth_header(admin_tokens["access_token"]),
    )
    path = info["preview_url"].removeprefix("http://preview.play.localhost:8081")
    assert preview.get(path).status_code == 404
    assert store.keys("anhara-play") == []  # nunca chegou a ser pública


def test_reserved_slugs(portal: TestClient) -> None:
    dev = auth_header(register(portal, "dev@example.ao")["access_token"])
    studio = portal.post("/v1/dev/studios", json={"name": "S1", "slug": "s1"}, headers=dev).json()
    response = portal.post(
        "/v1/dev/games",
        json={"studio_id": studio["id"], "slug": "preview", "title": "Xx"},
        headers=dev,
    )
    assert response.status_code == 422
