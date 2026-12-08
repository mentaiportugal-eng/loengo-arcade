"""Jogos Desktop com link de download: o instalador está fora do Loengo (site do estúdio,
GitHub Releases…), por sistema operativo; o Loengo conta os cliques e redireciona."""

from fastapi.testclient import TestClient

from app.db.enums import OperatingSystem
from app.db.models import OutboundClick
from app.db.store import Store
from tests.factories import auth_header, create_game, register, run_db
from tests.test_creator_flow import add_release, setup_game

WINDOWS_URL = "https://github.com/estudio/jogo/releases/download/v1/Jogo-Setup.exe"


def test_portal_creates_desktop_release_with_download_link(portal: TestClient) -> None:
    dev = auth_header(register(portal, "dev@example.ao")["access_token"])
    game = setup_game(portal, dev)
    body = add_release(
        portal, dev, game["id"], platform="desktop", os="windows", store_url=WINDOWS_URL
    )
    (release,) = body["releases"]
    assert release["platform"] == "desktop"
    assert release["os"] == "windows"
    assert release["store_url"] == WINDOWS_URL

    # Sem builds para o launcher: o envio de .zip é recusado.
    upload = portal.post(
        f"/v1/dev/releases/{release['id']}/uploads",
        json={"version": "1.0.0", "size": 10, "executable": "jogo.exe"},
        headers=dev,
    )
    assert upload.status_code == 422
    assert upload.json()["detail"] == "external_download"

    # O link pode ser corrigido enquanto o jogo está em rascunho.
    new_url = "https://estudio.ao/downloads/jogo.exe"
    updated = portal.patch(
        f"/v1/dev/releases/{release['id']}", json={"store_url": new_url}, headers=dev
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["releases"][0]["store_url"] == new_url

    assert portal.post(f"/v1/dev/games/{game['id']}/submit", headers=dev).status_code == 200


def test_hosted_desktop_release_cannot_switch_to_a_link(portal: TestClient) -> None:
    dev = auth_header(register(portal, "dev@example.ao")["access_token"])
    game = setup_game(portal, dev)
    body = add_release(portal, dev, game["id"], platform="desktop", os="linux")
    response = portal.patch(
        f"/v1/dev/releases/{body['releases'][0]['id']}",
        json={"store_url": WINDOWS_URL},
        headers=dev,
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "not_a_link_release"


def test_catalog_exposes_download_link_and_counts_clicks(api: TestClient) -> None:
    ids = create_game(
        "jogo-pc", desktop_os=OperatingSystem.WINDOWS, desktop_download_url=WINDOWS_URL
    )
    (summary,) = api.get("/v1/games").json()["items"]
    assert summary["platforms"] == ["desktop"]

    (desktop,) = api.get("/v1/games/jogo-pc").json()["releases"]
    assert desktop["os"] == "windows"
    assert desktop["version"] is None
    assert desktop["download_url"] == f"http://localhost:8000/r/{ids['desktop_release']}"
    assert desktop["download_host"] == "github.com"

    response = api.get(f"/r/{ids['desktop_release']}", follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["location"] == WINDOWS_URL

    async def clicks(s: Store) -> int:
        return await s.query(OutboundClick).count()

    assert run_db(clicks) == 1


def test_hosted_desktop_release_has_no_download_link(api: TestClient) -> None:
    ids = create_game("jogo-launcher", desktop_os=OperatingSystem.LINUX)
    (desktop,) = api.get("/v1/games/jogo-launcher").json()["releases"]
    assert desktop["download_url"] is None
    assert api.get(f"/r/{ids['desktop_release']}", follow_redirects=False).status_code == 404


def test_portal_creates_external_web_release(portal: TestClient, api: TestClient) -> None:
    dev = auth_header(register(portal, "dev@example.ao")["access_token"])
    game = setup_game(portal, dev)
    site = "https://estudio.ao/jogo/"
    body = add_release(portal, dev, game["id"], platform="web", os="any", store_url=site)
    (release,) = body["releases"]
    assert release["store_url"] == site
    upload = portal.post(
        f"/v1/dev/releases/{release['id']}/uploads",
        json={"version": "1.0.0", "size": 10},
        headers=dev,
    )
    assert upload.json()["detail"] == "external_download"
    updated = portal.patch(
        f"/v1/dev/releases/{release['id']}",
        json={"store_url": "https://estudio.ao/novo/"},
        headers=dev,
    )
    assert updated.status_code == 200, updated.text
