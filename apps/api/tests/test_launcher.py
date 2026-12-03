import base64
import json
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient

from app.core.signing import get_signer
from app.db.enums import GameStatus, OperatingSystem
from tests.factories import auth_header, create_game, register


def _owner(api: TestClient, game_id: object) -> dict[str, str]:
    headers = auth_header(register(api)["access_token"])
    assert api.put(f"/v1/library/{game_id}", headers=headers).status_code == 204
    return headers


def test_manifest_requires_auth_and_library(api: TestClient) -> None:
    ids = create_game("pc", desktop_os=OperatingSystem.LINUX, desktop_build=True)
    url = f"/v1/releases/{ids['desktop_release']}/manifest"
    assert api.get(url).status_code == 401
    stranger = auth_header(register(api, "stranger@example.ao")["access_token"])
    response = api.get(url, headers=stranger)
    assert response.status_code == 403
    assert response.json()["detail"] == "not_in_library"


def test_manifest_is_signed_and_matches_build(api: TestClient) -> None:
    ids = create_game("pc", desktop_os=OperatingSystem.LINUX, desktop_build=True)
    headers = _owner(api, ids["game"])
    body = api.get(f"/v1/releases/{ids['desktop_release']}/manifest", headers=headers).json()

    assert body["key_id"] == "test-1"
    payload = base64.b64decode(body["manifest"])
    # Verificação com a chave pública, exatamente como o launcher faz.
    get_signer().private_key.public_key().verify(base64.b64decode(body["sig"]), payload)

    manifest = json.loads(payload)
    assert manifest["build_id"] == str(ids["desktop_build"])
    assert manifest["game_id"] == str(ids["game"])
    assert manifest["os"] == "linux"
    assert manifest["entry"] == {
        "executable": "bin/game",
        "args": ["--launcher"],
        "working_dir": ".",
    }


def test_manifest_not_available_for_web_or_unbuilt_releases(api: TestClient) -> None:
    ids = create_game("misto", web=True, desktop_os=OperatingSystem.WINDOWS)
    headers = _owner(api, ids["game"])
    web = api.get(f"/v1/releases/{ids['web_release']}/manifest", headers=headers)
    unbuilt = api.get(f"/v1/releases/{ids['desktop_release']}/manifest", headers=headers)
    assert web.status_code == 404
    assert unbuilt.status_code == 404
    assert unbuilt.json()["detail"] == "no_installable_build"


def test_manifest_hidden_for_unpublished_games(api: TestClient) -> None:
    ids = create_game(
        "rascunho", status=GameStatus.DRAFT, desktop_os=OperatingSystem.LINUX, desktop_build=True
    )
    headers = auth_header(register(api)["access_token"])
    response = api.get(f"/v1/releases/{ids['desktop_release']}/manifest", headers=headers)
    assert response.status_code == 404


def test_download_urls_are_presigned_for_manifest_paths_only(api: TestClient) -> None:
    ids = create_game("pc", desktop_os=OperatingSystem.LINUX, desktop_build=True)
    headers = _owner(api, ids["game"])
    url = f"/v1/builds/{ids['desktop_build']}/download-urls"

    response = api.post(url, json={"paths": ["bin/game", "data/world.pak"]}, headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["expires_in"] == 3600
    signed = urlsplit(body["urls"]["bin/game"])
    assert signed.path == f"/anhara-builds/pc/{ids['desktop_build']}/bin/game"
    query = parse_qs(signed.query)
    assert "X-Amz-Signature" in query and query["X-Amz-Expires"] == ["3600"]

    unknown = api.post(url, json={"paths": ["../../other-game/secret"]}, headers=headers)
    assert unknown.status_code == 422
    assert unknown.json()["detail"] == "unknown_path"


def test_download_urls_require_library_and_limits(api: TestClient) -> None:
    ids = create_game("pc", desktop_os=OperatingSystem.LINUX, desktop_build=True)
    url = f"/v1/builds/{ids['desktop_build']}/download-urls"
    stranger = auth_header(register(api, "stranger@example.ao")["access_token"])
    assert api.post(url, json={"paths": ["bin/game"]}, headers=stranger).status_code == 403

    headers = _owner(api, ids["game"])
    assert api.post(url, json={"paths": []}, headers=headers).status_code == 422
    too_many = api.post(url, json={"paths": ["bin/game"] * 501}, headers=headers)
    assert too_many.status_code == 422


def test_catalog_exposes_desktop_download_info(api: TestClient) -> None:
    create_game("pc", desktop_os=OperatingSystem.LINUX, desktop_build=True)
    (release,) = api.get("/v1/games/pc").json()["releases"]
    assert release["platform"] == "desktop"
    assert release["version"] == "1.0.0"
    assert release["arch"] == "x86_64"
    assert release["download_size"] == 1000


def test_desktop_native_session(api: TestClient) -> None:
    ids = create_game("pc", desktop_os=OperatingSystem.LINUX, desktop_build=True)
    headers = _owner(api, ids["game"])
    start = api.post(
        "/v1/sessions",
        json={"release_id": str(ids["desktop_release"]), "client": "desktop_native"},
        headers=headers,
    )
    assert start.status_code == 201
    session_id = start.json()["id"]
    end = api.post(
        f"/v1/sessions/{session_id}/end", json={"reason": "crash", "exit_code": 3}, headers=headers
    )
    assert end.status_code == 204
