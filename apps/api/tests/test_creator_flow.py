"""Fluxo completo do portal de criadores: estúdio → jogo → release → upload → worker →
revisão → catálogo público. Storage e antivírus são duplos em memória."""

import asyncio
import base64
import json
import math
import uuid
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.signing import get_signer
from app.db.enums import UploadStatus, UserRole
from app.db.models import BuildUpload, User
from app.db.store import Store, get_client
from app.worker.jobs import WorkerDeps, claim_next, expire_stale_uploads, process_upload
from tests.factories import auth_header, register, run_db
from tests.fakes import EICAR, FakeObjectStore, FakeScanner, make_zip

WEB_ZIP = make_zip({"Jogo/index.html": b"<html>ola</html>", "Jogo/game.js": b"console.log(1)"})
DESKTOP_ZIP = make_zip(
    {"bin/game": b"#!/bin/sh\necho hi\n", "data/a.pak": b"x" * 100}, executable={"bin/game"}
)


def worker_deps(store: FakeObjectStore, scanner: FakeScanner | None) -> WorkerDeps:
    return WorkerDeps(get_settings(), lambda: Store(get_client()), store, scanner, get_signer())


def run_worker_once(store: FakeObjectStore, scanner: FakeScanner | None) -> UploadStatus | None:
    async def go() -> UploadStatus | None:
        deps = worker_deps(store, scanner)
        upload_id = await claim_next(deps)
        return await process_upload(deps, upload_id) if upload_id else None

    return asyncio.run(go())


def make_admin(email: str) -> None:
    async def go(s: Store) -> None:
        user = await s.query(User).eq(email=email).one()
        user.role = UserRole.ADMIN

    run_db(go)


def setup_game(
    client: TestClient, headers: dict[str, str], slug: str = "jogo-novo"
) -> dict[str, Any]:
    studio = client.post(
        "/v1/dev/studios", json={"name": "Estúdio X", "slug": f"st-{slug}"}, headers=headers
    )
    assert studio.status_code == 201, studio.text
    game = client.post(
        "/v1/dev/games",
        json={
            "studio_id": studio.json()["id"],
            "slug": slug,
            "title": "Jogo Novo",
            "genres": ["arcade"],
        },
        headers=headers,
    )
    assert game.status_code == 201, game.text
    body: dict[str, Any] = game.json()
    add_images(client, headers, body["id"])
    return body


# JPEG mínimo (só a assinatura importa à API; a web reduz as imagens antes de enviar).
TINY_JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64


def add_images(client: TestClient, headers: dict[str, str], game_id: str) -> None:
    """Capa e banner: obrigatórios para submeter o jogo para revisão."""
    for kind in ("cover", "banner"):
        response = client.put(
            f"/v1/dev/games/{game_id}/images/{kind}",
            content=TINY_JPEG,
            headers={**headers, "content-type": "image/jpeg"},
        )
        assert response.status_code == 200, response.text


def add_release(
    client: TestClient, headers: dict[str, str], game_id: str, **release: Any
) -> dict[str, Any]:
    response = client.post(f"/v1/dev/games/{game_id}/releases", json=release, headers=headers)
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def upload_build(
    client: TestClient,
    headers: dict[str, str],
    store: FakeObjectStore,
    release_id: str,
    data: bytes,
    **params: Any,
) -> dict[str, Any]:
    created = client.post(
        f"/v1/dev/releases/{release_id}/uploads",
        json={"version": params.pop("version", "1.0.0"), "size": len(data), **params},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    info = created.json()
    upload_id = info["upload"]["id"]
    urls = client.post(
        f"/v1/dev/uploads/{upload_id}/parts",
        json={"part_numbers": list(range(1, info["part_count"] + 1))},
        headers=headers,
    ).json()["urls"]
    mp_id = urls["1"].split("uploadId=")[1].split("&")[0]
    for n in range(1, info["part_count"] + 1):
        start = (n - 1) * info["part_size"]
        store.receive_part(mp_id, n, data[start : start + info["part_size"]])
    done = client.post(f"/v1/dev/uploads/{upload_id}/complete", headers=headers)
    assert done.status_code == 200, done.text
    body: dict[str, Any] = done.json()
    return body


def test_web_game_from_upload_to_public_catalog(
    portal: TestClient, store: FakeObjectStore, scanner: FakeScanner
) -> None:
    dev = auth_header(register(portal, "dev@example.ao")["access_token"])
    game = setup_game(portal, dev)
    assert game["status"] == "draft"
    game = add_release(portal, dev, game["id"], platform="web", os="any")
    release_id = game["releases"][0]["id"]

    upload = upload_build(portal, dev, store, release_id, WEB_ZIP)
    assert upload["status"] == "uploaded"
    assert store.keys("loengo-uploads") == [f"{release_id}/{upload['id']}.zip"]

    assert run_worker_once(store, scanner) == UploadStatus.READY
    assert scanner.scanned == 1
    assert store.keys("loengo-uploads") == []  # upload bruto apagado
    upload = portal.get(f"/v1/dev/uploads/{upload['id']}", headers=dev).json()
    assert upload["status"] == "ready"
    assert upload["build_id"]
    # Privada até à aprovação; a pasta de topo do zip ("Jogo/") foi removida.
    assert store.keys("loengo-play") == []
    assert store.keys("loengo-builds") == [
        f"jogo-novo/{upload['build_id']}/game.js",
        f"jogo-novo/{upload['build_id']}/index.html",
    ]

    (build,) = portal.get(f"/v1/dev/games/{game['id']}", headers=dev).json()["releases"][0][
        "builds"
    ]
    assert build["review_status"] == "pending"
    assert build["scan_status"] == "clean"
    assert build["is_current"] is False
    # Pré-visualização assinada, no serviço de preview (não no domínio público de jogos).
    assert build["preview_url"].startswith(f"http://preview.play.localhost:8081/{build['id']}.")
    assert build["preview_url"].endswith("/index.html")

    # Submeter → ainda não é público.
    assert (
        portal.post(f"/v1/dev/games/{game['id']}/submit", headers=dev).json()["status"]
        == "in_review"
    )
    assert portal.get("/v1/games/jogo-novo").status_code == 404
    # Jogo em revisão não é editável.
    assert (
        portal.patch(
            f"/v1/dev/games/{game['id']}", json={"title": "Outro título"}, headers=dev
        ).status_code
        == 409
    )

    # Admin: fila de revisão, aprova jogo e build.
    admin_tokens = register(portal, "admin@example.ao")
    make_admin("admin@example.ao")
    admin = auth_header(admin_tokens["access_token"])
    queue = portal.get("/v1/admin/review", headers=admin).json()
    assert [g["slug"] for g in queue["games"]] == ["jogo-novo"]
    assert queue["games"][0]["owner_email"] == "dev@example.ao"
    assert [b["build"]["id"] for b in queue["builds"]] == [build["id"]]

    assert (
        portal.post(
            f"/v1/admin/games/{game['id']}/review", json={"decision": "approve"}, headers=admin
        ).status_code
        == 200
    )
    reviewed = portal.post(
        f"/v1/admin/builds/{build['id']}/review", json={"decision": "approve"}, headers=admin
    )
    assert reviewed.json()["build"]["is_current"] is True

    # Aprovada → copiada para o bucket público.
    assert store.keys("loengo-play") == [
        f"jogo-novo/{build['id']}/game.js",
        f"jogo-novo/{build['id']}/index.html",
    ]
    public = portal.get("/v1/games/jogo-novo").json()
    (web,) = public["releases"]
    assert web["play_url"].endswith(f"/{build['id']}/index.html")
    assert portal.get("/v1/admin/review", headers=admin).json() == {"games": [], "builds": []}


def test_desktop_upload_produces_signed_manifest(
    portal: TestClient, store: FakeObjectStore, scanner: FakeScanner
) -> None:
    dev = auth_header(register(portal, "dev@example.ao")["access_token"])
    game = setup_game(portal, dev, "jogo-pc")
    game = add_release(
        portal, dev, game["id"], platform="desktop", os="linux", min_requirements={"ram_mb": 2048}
    )
    release_id = game["releases"][0]["id"]

    missing_exe = portal.post(
        f"/v1/dev/releases/{release_id}/uploads", json={"version": "1.0.0", "size": 10}, headers=dev
    )
    assert missing_exe.json()["detail"] == "executable_required"

    upload_build(
        portal, dev, store, release_id, DESKTOP_ZIP, executable="bin/game", args=["--fullscreen"]
    )
    assert run_worker_once(store, scanner) == UploadStatus.READY
    (build,) = portal.get(f"/v1/dev/games/{game['id']}", headers=dev).json()["releases"][0][
        "builds"
    ]
    assert build["preview_url"] is None
    assert len(store.keys("loengo-builds")) == 2

    # O dono pode ativar só depois de aprovada.
    assert portal.post(f"/v1/dev/builds/{build['id']}/activate", headers=dev).status_code == 409


def test_malware_is_rejected_and_deleted(
    portal: TestClient, store: FakeObjectStore, scanner: FakeScanner
) -> None:
    dev = auth_header(register(portal, "dev@example.ao")["access_token"])
    game = add_release(portal, dev, setup_game(portal, dev)["id"], platform="web", os="any")
    infected = make_zip({"index.html": b"<html>", "virus.txt": EICAR}, stored=True)
    upload = upload_build(portal, dev, store, game["releases"][0]["id"], infected)

    assert run_worker_once(store, scanner) == UploadStatus.REJECTED
    after = portal.get(f"/v1/dev/uploads/{upload['id']}", headers=dev).json()
    assert after["error"] == "malware_detected"
    assert after["detail"] == "Eicar-Test-Signature"
    assert store.keys("loengo-uploads") == []
    assert store.keys("loengo-play") == []  # nada publicado


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (b"not a zip at all", "invalid_build"),
        (make_zip({"../evil.html": b"x", "index.html": b"y"}), "invalid_build"),
        (make_zip({"main.html": b"sem index"}), "invalid_build"),
    ],
)
def test_invalid_builds_are_rejected(
    portal: TestClient, store: FakeObjectStore, scanner: FakeScanner, data: bytes, code: str
) -> None:
    dev = auth_header(register(portal, "dev@example.ao")["access_token"])
    game = add_release(portal, dev, setup_game(portal, dev)["id"], platform="web", os="any")
    upload = upload_build(portal, dev, store, game["releases"][0]["id"], data)
    assert run_worker_once(store, scanner) == UploadStatus.REJECTED
    assert portal.get(f"/v1/dev/uploads/{upload['id']}", headers=dev).json()["error"] == code


def test_upload_size_must_match_declaration(portal: TestClient, store: FakeObjectStore) -> None:
    dev = auth_header(register(portal, "dev@example.ao")["access_token"])
    game = add_release(portal, dev, setup_game(portal, dev)["id"], platform="web", os="any")
    created = portal.post(
        f"/v1/dev/releases/{game['releases'][0]['id']}/uploads",
        json={"version": "1.0.0", "size": 100},
        headers=dev,
    ).json()
    url = portal.post(
        f"/v1/dev/uploads/{created['upload']['id']}/parts", json={"part_numbers": [1]}, headers=dev
    ).json()["urls"]["1"]
    store.receive_part(
        url.split("uploadId=")[1].split("&")[0], 1, b"a" * 5000
    )  # mais do que o declarado
    done = portal.post(f"/v1/dev/uploads/{created['upload']['id']}/complete", headers=dev).json()
    assert done["status"] == "rejected"
    assert done["error"] == "size_mismatch"
    assert store.keys("loengo-uploads") == []


def test_versions_are_unique_per_release(
    portal: TestClient, store: FakeObjectStore, scanner: FakeScanner
) -> None:
    dev = auth_header(register(portal, "dev@example.ao")["access_token"])
    game = add_release(portal, dev, setup_game(portal, dev)["id"], platform="web", os="any")
    release_id = game["releases"][0]["id"]
    upload_build(portal, dev, store, release_id, WEB_ZIP)
    again = portal.post(
        f"/v1/dev/releases/{release_id}/uploads", json={"version": "1.0.0", "size": 10}, headers=dev
    )
    assert again.status_code == 409


def test_worker_retries_then_fails_on_internal_errors(
    portal: TestClient, store: FakeObjectStore
) -> None:
    class BrokenScanner:
        def scan(self, fileobj: Any) -> Any:
            raise RuntimeError("clamd down")

    dev = auth_header(register(portal, "dev@example.ao")["access_token"])
    game = add_release(portal, dev, setup_game(portal, dev)["id"], platform="web", os="any")
    upload = upload_build(portal, dev, store, game["releases"][0]["id"], WEB_ZIP)
    for expected in (UploadStatus.UPLOADED, UploadStatus.UPLOADED, UploadStatus.FAILED):
        assert run_worker_once(store, BrokenScanner()) == expected  # type: ignore[arg-type]
    assert run_worker_once(store, None) is None  # nada mais na fila
    final = portal.get(f"/v1/dev/uploads/{upload['id']}", headers=dev).json()
    assert final["error"] == "internal_error"


def test_without_scanner_builds_stay_unscanned(portal: TestClient, store: FakeObjectStore) -> None:
    dev = auth_header(register(portal, "dev@example.ao")["access_token"])
    game = add_release(portal, dev, setup_game(portal, dev)["id"], platform="web", os="any")
    upload_build(portal, dev, store, game["releases"][0]["id"], WEB_ZIP)
    assert run_worker_once(store, None) == UploadStatus.READY
    (build,) = portal.get(f"/v1/dev/games/{game['id']}", headers=dev).json()["releases"][0][
        "builds"
    ]
    assert build["scan_status"] == "pending"


def test_abandoned_uploads_expire(portal: TestClient, store: FakeObjectStore) -> None:
    dev = auth_header(register(portal, "dev@example.ao")["access_token"])
    game = add_release(portal, dev, setup_game(portal, dev)["id"], platform="web", os="any")
    created = portal.post(
        f"/v1/dev/releases/{game['releases'][0]['id']}/uploads",
        json={"version": "1.0.0", "size": 10},
        headers=dev,
    ).json()

    async def age(s: Store) -> None:
        for upload in await s.query(BuildUpload).all():
            upload.created_at -= timedelta(days=3)

    run_db(age)
    assert asyncio.run(expire_stale_uploads(worker_deps(store, None))) == 1
    assert (
        portal.get(f"/v1/dev/uploads/{created['upload']['id']}", headers=dev).json()["status"]
        == "expired"
    )
    assert store.multipart == {}


def test_creators_only_see_their_own_resources(portal: TestClient, store: FakeObjectStore) -> None:
    alice = auth_header(register(portal, "alice@example.ao")["access_token"])
    bob = auth_header(register(portal, "bob@example.ao")["access_token"])
    game = add_release(portal, alice, setup_game(portal, alice)["id"], platform="web", os="any")
    release_id = game["releases"][0]["id"]

    assert portal.get(f"/v1/dev/games/{game['id']}", headers=bob).status_code == 404
    assert (
        portal.patch(
            f"/v1/dev/games/{game['id']}", json={"title": "Roubado"}, headers=bob
        ).status_code
        == 404
    )
    assert (
        portal.post(
            f"/v1/dev/releases/{release_id}/uploads", json={"version": "1", "size": 1}, headers=bob
        ).status_code
        == 404
    )
    assert portal.get("/v1/dev/games", headers=bob).json() == []
    # Bob não pode criar jogos no estúdio da Alice.
    studio_id = game["studio"]["id"]
    stolen = portal.post(
        "/v1/dev/games", json={"studio_id": studio_id, "slug": "x-y", "title": "Xy"}, headers=bob
    )
    assert stolen.status_code == 404


def test_admin_endpoints_require_admin(portal: TestClient) -> None:
    dev = auth_header(register(portal, "dev@example.ao")["access_token"])
    assert portal.get("/v1/admin/review", headers=dev).status_code == 403
    assert (
        portal.post(
            f"/v1/admin/games/{uuid.uuid4()}/review", json={"decision": "approve"}, headers=dev
        ).status_code
        == 403
    )


def test_reject_requires_note_and_returns_game_to_draft(portal: TestClient) -> None:
    dev = auth_header(register(portal, "dev@example.ao")["access_token"])
    game = add_release(
        portal,
        dev,
        setup_game(portal, dev)["id"],
        platform="mobile",
        os="android",
        store_url="https://play.google.com/store/apps/details?id=ao.x",
    )
    portal.post(f"/v1/dev/games/{game['id']}/submit", headers=dev)
    admin_tokens = register(portal, "admin@example.ao")
    make_admin("admin@example.ao")
    admin = auth_header(admin_tokens["access_token"])

    no_note = portal.post(
        f"/v1/admin/games/{game['id']}/review", json={"decision": "reject"}, headers=admin
    )
    assert no_note.status_code == 422
    portal.post(
        f"/v1/admin/games/{game['id']}/review",
        json={"decision": "reject", "note": "Falta descrição"},
        headers=admin,
    )
    after = portal.get(f"/v1/dev/games/{game['id']}", headers=dev).json()
    assert after["status"] == "draft"
    assert after["review_note"] == "Falta descrição"


def test_release_validation(portal: TestClient) -> None:
    dev = auth_header(register(portal, "dev@example.ao")["access_token"])
    game_id = setup_game(portal, dev)["id"]
    bad = [
        {"platform": "web", "os": "windows"},
        {"platform": "mobile", "os": "android"},  # sem store_url
        {"platform": "mobile", "os": "android", "store_url": "http://insecure.example"},
        {"platform": "web", "os": "any", "store_url": "http://insecure.example"},
        {"platform": "desktop", "os": "linux", "store_url": "http://insecure.example"},
        {"platform": "desktop", "os": "linux", "package_id": "ao.x"},
    ]
    for release in bad:
        assert (
            portal.post(f"/v1/dev/games/{game_id}/releases", json=release, headers=dev).status_code
            == 422
        )
    assert (
        portal.post(f"/v1/dev/games/{game_id}/submit", headers=dev).json()["detail"]
        == "no_releases"
    )


def test_studio_creation_upgrades_player_and_slugs_are_unique(portal: TestClient) -> None:
    tokens = register(portal, "novo@example.ao")
    headers = auth_header(tokens["access_token"])
    assert tokens["user"]["role"] == "player"
    assert (
        portal.post(
            "/v1/dev/studios", json={"name": "Um", "slug": "um"}, headers=headers
        ).status_code
        == 201
    )
    assert portal.get("/v1/me", headers=headers).json()["role"] == "developer"
    assert (
        portal.post(
            "/v1/dev/studios", json={"name": "Dois", "slug": "um"}, headers=headers
        ).status_code
        == 409
    )


def test_manifest_of_creator_desktop_build_is_signed(
    portal: TestClient, store: FakeObjectStore, scanner: FakeScanner
) -> None:
    """A build desktop que vem de um upload tem manifesto assinado e verificável."""
    dev = auth_header(register(portal, "dev@example.ao")["access_token"])
    game = add_release(
        portal, dev, setup_game(portal, dev, "pc-assinado")["id"], platform="desktop", os="linux"
    )
    upload_build(portal, dev, store, game["releases"][0]["id"], DESKTOP_ZIP, executable="bin/game")
    run_worker_once(store, scanner)

    async def manifest(s: Store) -> tuple[dict[str, Any], str]:
        from app.db.models import GameBuild

        build = await s.query(GameBuild).one()
        assert build.manifest and build.manifest_sig
        return build.manifest, build.manifest_sig

    data, sig = run_db(manifest)
    from app.core.signing import canonical_json

    get_signer().private_key.public_key().verify(base64.b64decode(sig), canonical_json(data))
    files = {f["path"]: f for f in data["files"]}
    assert files["bin/game"]["executable"] is True
    assert "executable" not in files["data/a.pak"]
    assert json.loads(json.dumps(data))["os"] == "linux"
    assert math.isclose(data["total_size"], len(b"#!/bin/sh\necho hi\n") + 100)


def test_audit_trail_records_the_publication_flow(
    portal: TestClient, store: FakeObjectStore, scanner: FakeScanner
) -> None:
    dev_tokens = register(portal, "dev@example.ao")
    dev = auth_header(dev_tokens["access_token"])
    game = add_release(portal, dev, setup_game(portal, dev)["id"], platform="web", os="any")
    upload_build(portal, dev, store, game["releases"][0]["id"], WEB_ZIP)
    run_worker_once(store, scanner)
    portal.post(f"/v1/dev/games/{game['id']}/submit", headers=dev)
    admin_tokens = register(portal, "admin@example.ao")
    make_admin("admin@example.ao")
    admin = auth_header(admin_tokens["access_token"])
    (build,) = portal.get(f"/v1/dev/games/{game['id']}", headers=dev).json()["releases"][0][
        "builds"
    ]
    portal.post(
        f"/v1/admin/games/{game['id']}/review",
        json={"decision": "reject", "note": "Capa em falta"},
        headers=admin,
    )
    portal.post(
        f"/v1/admin/builds/{build['id']}/review", json={"decision": "approve"}, headers=admin
    )

    events = portal.get("/v1/admin/audit", headers=admin).json()
    actions = [e["action"] for e in reversed(events)]
    assert actions == [
        "user.register",
        "studio.create",
        "game.create",
        "game.image",
        "game.image",
        "upload.complete",
        "upload.ready",
        "game.submit",
        "user.register",
        "game.reject",
        "build.approve",
    ]
    reject = next(e for e in events if e["action"] == "game.reject")
    assert reject["actor_email"] == "admin@example.ao"
    assert reject["data"] == {"note": "Capa em falta"}
    assert reject["ip"] == "testclient"
    worker_event = next(e for e in events if e["action"] == "upload.ready")
    assert worker_event["actor_id"] is None  # sistema
    studio_event = next(e for e in events if e["action"] == "studio.create")
    assert studio_event["data"]["role_upgraded"] is True

    by_target = portal.get(
        "/v1/admin/audit", params={"target_id": game["id"]}, headers=admin
    ).json()
    assert [e["action"] for e in reversed(by_target)] == [
        "game.create",
        "game.image",
        "game.image",
        "game.submit",
        "game.reject",
    ]
    assert portal.get("/v1/admin/audit", headers=dev).status_code == 403


def test_upload_can_be_resumed_from_the_parts_already_received(
    portal: TestClient, store: FakeObjectStore, scanner: FakeScanner
) -> None:
    dev = auth_header(register(portal, "dev@example.ao")["access_token"])
    game = add_release(portal, dev, setup_game(portal, dev)["id"], platform="web", os="any")
    data = make_zip({"index.html": b"<html>" + b"x" * 40_000})
    created = portal.post(
        f"/v1/dev/releases/{game['releases'][0]['id']}/uploads",
        json={"version": "1.0.0", "size": len(data)},
        headers=dev,
    ).json()
    upload_id = created["upload"]["id"]
    url = portal.post(
        f"/v1/dev/uploads/{upload_id}/parts", json={"part_numbers": [1]}, headers=dev
    ).json()["urls"]["1"]
    mp_id = url.split("uploadId=")[1].split("&")[0]

    progress = portal.get(f"/v1/dev/uploads/{upload_id}/parts", headers=dev).json()
    assert progress["uploaded_parts"] == []
    store.receive_part(mp_id, 1, data)  # o browser enviou e depois a página recarregou
    progress = portal.get(f"/v1/dev/uploads/{upload_id}/parts", headers=dev).json()
    assert progress["uploaded_parts"] == [{"part_number": 1, "size": len(data)}]
    assert progress["part_count"] == 1

    done = portal.post(f"/v1/dev/uploads/{upload_id}/complete", headers=dev).json()
    assert done["status"] == "uploaded"
    assert portal.get(f"/v1/dev/uploads/{upload_id}/parts", headers=dev).status_code == 409


def test_cancelled_upload_frees_the_version(portal: TestClient, store: FakeObjectStore) -> None:
    dev = auth_header(register(portal, "dev@example.ao")["access_token"])
    game = add_release(portal, dev, setup_game(portal, dev)["id"], platform="web", os="any")
    url = f"/v1/dev/releases/{game['releases'][0]['id']}/uploads"
    first = portal.post(url, json={"version": "1.0.0", "size": 10}, headers=dev).json()
    assert portal.post(url, json={"version": "1.0.0", "size": 10}, headers=dev).status_code == 409

    cancelled = portal.delete(f"/v1/dev/uploads/{first['upload']['id']}", headers=dev).json()
    assert cancelled["status"] == "expired"
    assert cancelled["error"] == "cancelled"
    assert store.multipart == {}
    assert portal.post(url, json={"version": "1.0.0", "size": 10}, headers=dev).status_code == 201
    again = portal.delete(f"/v1/dev/uploads/{first['upload']['id']}", headers=dev)
    assert again.status_code == 409
