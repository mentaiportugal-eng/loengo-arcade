"""Canal beta de builds Desktop: upload, aprovação, opt-in do jogador e promoção."""

import base64
import json
from typing import Any

from fastapi.testclient import TestClient

from app.db.enums import UploadStatus
from tests.factories import auth_header, register
from tests.fakes import FakeObjectStore, FakeScanner
from tests.test_creator_flow import (
    DESKTOP_ZIP,
    WEB_ZIP,
    add_release,
    make_admin,
    run_worker_once,
    setup_game,
    upload_build,
)


def approve_game(client: TestClient, admin: dict[str, str], game_id: str) -> None:
    r = client.post(
        f"/v1/admin/games/{game_id}/review", json={"decision": "approve"}, headers=admin
    )
    assert r.status_code == 200, r.text


def approve_build(client: TestClient, admin: dict[str, str], build_id: str) -> dict[str, Any]:
    r = client.post(
        f"/v1/admin/builds/{build_id}/review", json={"decision": "approve"}, headers=admin
    )
    assert r.status_code == 200, r.text
    body: dict[str, Any] = r.json()
    return body


def publish(
    client: TestClient,
    dev: dict[str, str],
    store: FakeObjectStore,
    scanner: FakeScanner,
    release_id: str,
    version: str,
    channel: str,
) -> str:
    upload = upload_build(
        client,
        dev,
        store,
        release_id,
        DESKTOP_ZIP,
        version=version,
        executable="bin/game",
        channel=channel,
    )
    assert run_worker_once(store, scanner) == UploadStatus.READY
    build_id: str = client.get(f"/v1/dev/uploads/{upload['id']}", headers=dev).json()["build_id"]
    return build_id


def manifest_version(
    client: TestClient, player: dict[str, str], release_id: str
) -> tuple[str, str]:
    r = client.get(f"/v1/releases/{release_id}/manifest", headers=player)
    assert r.status_code == 200, r.text
    # Envelope sem campos extra (compatível com launchers antigos, que o validam em modo estrito).
    assert set(r.json()) == {"manifest", "sig", "key_id"}
    manifest = json.loads(base64.b64decode(r.json()["manifest"]))
    target = client.get(f"/v1/releases/{release_id}/target", headers=player).json()
    assert target["build_id"] == manifest["build_id"]
    return manifest["version"], target["channel"]


def test_beta_builds_reach_only_players_who_opt_in(
    portal: TestClient, store: FakeObjectStore, scanner: FakeScanner
) -> None:
    dev = auth_header(register(portal, "dev@example.ao")["access_token"])
    admin = auth_header(register(portal, "admin@example.ao")["access_token"])
    make_admin("admin@example.ao")
    game = setup_game(portal, dev, "jogo-beta")
    game = add_release(portal, dev, game["id"], platform="desktop", os="linux")
    release_id = game["releases"][0]["id"]

    stable = publish(portal, dev, store, scanner, release_id, "1.0.0", "stable")
    assert portal.post(f"/v1/dev/games/{game['id']}/submit", headers=dev).status_code == 200
    approve_game(portal, admin, game["id"])
    approve_build(portal, admin, stable)

    beta = publish(portal, dev, store, scanner, release_id, "1.1.0-beta.1", "beta")
    reviewed = approve_build(portal, admin, beta)
    assert reviewed["build"]["channel"] == "beta" and reviewed["build"]["is_current"] is True

    # Catálogo: a estável continua a ser a versão pública; a beta é anunciada à parte.
    (desktop,) = portal.get("/v1/games/jogo-beta").json()["releases"]
    assert (desktop["version"], desktop["beta_version"]) == ("1.0.0", "1.1.0-beta.1")

    player = auth_header(register(portal, "jogador@example.ao")["access_token"])
    assert (
        portal.put(
            f"/v1/library/{game['id']}/beta", json={"enabled": True}, headers=player
        ).status_code
        == 404
    )
    assert portal.put(f"/v1/library/{game['id']}", headers=player).status_code == 204
    assert manifest_version(portal, player, release_id) == ("1.0.0", "stable")

    assert (
        portal.put(
            f"/v1/library/{game['id']}/beta", json={"enabled": True}, headers=player
        ).status_code
        == 204
    )
    assert manifest_version(portal, player, release_id) == ("1.1.0-beta.1", "beta")
    target = portal.get(f"/v1/releases/{release_id}/target", headers=player).json()
    assert (target["version"], target["channel"], target["build_id"]) == (
        "1.1.0-beta.1",
        "beta",
        beta,
    )
    (entry,) = portal.get("/v1/library", headers=player).json()
    assert entry["beta_opt_in"] is True

    # Uma estável mais recente do que a beta passa à frente, mesmo com a beta ativa.
    newer = publish(portal, dev, store, scanner, release_id, "1.2.0", "stable")
    approve_build(portal, admin, newer)
    assert manifest_version(portal, player, release_id) == ("1.2.0", "stable")

    portal.put(f"/v1/library/{game['id']}/beta", json={"enabled": False}, headers=player)
    assert manifest_version(portal, player, release_id) == ("1.2.0", "stable")


def test_creator_promotes_an_approved_beta_to_stable(
    portal: TestClient, store: FakeObjectStore, scanner: FakeScanner
) -> None:
    dev = auth_header(register(portal, "dev@example.ao")["access_token"])
    admin = auth_header(register(portal, "admin@example.ao")["access_token"])
    make_admin("admin@example.ao")
    game = add_release(
        portal, dev, setup_game(portal, dev, "promo")["id"], platform="desktop", os="linux"
    )
    release_id = game["releases"][0]["id"]
    stable = publish(portal, dev, store, scanner, release_id, "1.0.0", "stable")
    beta = publish(portal, dev, store, scanner, release_id, "2.0.0-rc.1", "beta")

    assert (
        portal.post(f"/v1/dev/builds/{beta}/promote", headers=dev).json()["detail"]
        == "build_not_approved"
    )
    portal.post(f"/v1/dev/games/{game['id']}/submit", headers=dev)
    approve_game(portal, admin, game["id"])
    approve_build(portal, admin, stable)
    approve_build(portal, admin, beta)
    assert (
        portal.post(f"/v1/dev/builds/{stable}/promote", headers=dev).json()["detail"] == "not_beta"
    )

    other = auth_header(register(portal, "outro@example.ao")["access_token"])
    assert portal.post(f"/v1/dev/builds/{beta}/promote", headers=other).status_code == 404

    promoted = portal.post(f"/v1/dev/builds/{beta}/promote", headers=dev)
    assert promoted.status_code == 200, promoted.text
    builds = {b["id"]: b for b in promoted.json()["releases"][0]["builds"]}
    assert builds[beta]["channel"] == "stable" and builds[beta]["is_current"] is True
    assert builds[stable]["is_current"] is False
    (desktop,) = portal.get("/v1/games/promo").json()["releases"]
    assert (desktop["version"], desktop["beta_version"]) == ("2.0.0-rc.1", None)

    audit = portal.get(f"/v1/admin/audit?target_id={beta}", headers=admin).json()
    assert audit[0]["action"] == "build.promote"


def test_beta_is_desktop_only(portal: TestClient, store: FakeObjectStore) -> None:
    dev = auth_header(register(portal, "dev@example.ao")["access_token"])
    game = add_release(
        portal, dev, setup_game(portal, dev, "web-beta")["id"], platform="web", os="any"
    )
    r = portal.post(
        f"/v1/dev/releases/{game['releases'][0]['id']}/uploads",
        json={"version": "1.0.0", "size": len(WEB_ZIP), "channel": "beta"},
        headers=dev,
    )
    assert (r.status_code, r.json()["detail"]) == (422, "beta_desktop_only")
