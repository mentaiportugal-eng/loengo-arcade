"""Capa e banner dos jogos: envio, validação, publicação do URL e cache permanente."""

from fastapi.testclient import TestClient

from tests.factories import auth_header, register
from tests.test_creator_flow import TINY_JPEG, add_release, setup_game

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def put_image(api: TestClient, headers: dict[str, str], game_id: str, kind: str, data: bytes):  # type: ignore[no-untyped-def]
    return api.put(
        f"/v1/dev/games/{game_id}/images/{kind}",
        content=data,
        headers={**headers, "content-type": "application/octet-stream"},
    )


def test_upload_serves_image_with_long_cache_and_replaces_old(api: TestClient) -> None:
    dev = auth_header(register(api, "dev@example.ao")["access_token"])
    game = setup_game(api, dev, "jogo-img")  # já envia capa e banner
    assert game["id"]
    detail = api.get(f"/v1/dev/games/{game['id']}", headers=dev).json()
    old_cover = detail["cover_url"]
    assert old_cover.endswith(".jpg") and detail["banner_url"]

    updated = put_image(api, dev, game["id"], "cover", PNG).json()
    new_cover = updated["cover_url"]
    assert new_cover != old_cover and new_cover.endswith(".png")

    path = new_cover.split("://", 1)[1].split("/", 1)[1]
    served = api.get(f"/{path}")
    assert served.status_code == 200
    assert served.headers["content-type"] == "image/png"
    assert "immutable" in served.headers["cache-control"]
    assert served.content == PNG
    # A antiga foi apagada.
    old_path = old_cover.split("://", 1)[1].split("/", 1)[1]
    assert api.get(f"/{old_path}").status_code == 404


def test_rejects_non_images_large_files_and_strangers(api: TestClient) -> None:
    dev = auth_header(register(api, "dev@example.ao")["access_token"])
    game = setup_game(api, dev, "jogo-img")
    bad = put_image(api, dev, game["id"], "banner", b"<svg onload=alert(1)>")
    assert bad.status_code == 415
    big = put_image(api, dev, game["id"], "banner", TINY_JPEG + b"\x00" * 1_000_000)
    assert big.status_code == 413
    assert put_image(api, dev, game["id"], "poster", TINY_JPEG).status_code == 422

    other = auth_header(register(api, "outro@example.ao")["access_token"])
    assert put_image(api, other, game["id"], "cover", TINY_JPEG).status_code == 404
    assert api.get("/v1/images/nao-e-um-id.jpg").status_code == 404


def test_submit_requires_both_images(api: TestClient) -> None:
    dev = auth_header(register(api, "dev@example.ao")["access_token"])
    game = setup_game(api, dev, "jogo-img")
    add_release(
        api, dev, game["id"], platform="mobile", os="android", store_url="https://play.google.com/x"
    )
    removed = api.delete(f"/v1/dev/games/{game['id']}/images/banner", headers=dev)
    assert removed.json()["banner_url"] is None
    submit = api.post(f"/v1/dev/games/{game['id']}/submit", headers=dev)
    assert submit.json()["detail"] == "images_required"
    put_image(api, dev, game["id"], "banner", TINY_JPEG)
    assert (
        api.post(f"/v1/dev/games/{game['id']}/submit", headers=dev).json()["status"] == "in_review"
    )
    # Em revisão: o criador já não muda as imagens.
    assert put_image(api, dev, game["id"], "cover", TINY_JPEG).status_code == 409
