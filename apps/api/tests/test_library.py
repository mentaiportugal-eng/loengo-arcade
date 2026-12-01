import uuid

from fastapi.testclient import TestClient

from app.db.enums import GameStatus
from tests.factories import auth_header, create_game, register


def test_library_requires_auth(api: TestClient) -> None:
    assert api.get("/v1/library").status_code == 401
    assert api.put(f"/v1/library/{uuid.uuid4()}").status_code == 401


def test_add_list_remove(api: TestClient) -> None:
    ids = create_game("biblioteca", web=True)
    headers = auth_header(register(api)["access_token"])

    assert api.put(f"/v1/library/{ids['game']}", headers=headers).status_code == 204
    assert api.put(f"/v1/library/{ids['game']}", headers=headers).status_code == 204  # idempotente

    entries = api.get("/v1/library", headers=headers).json()
    assert len(entries) == 1
    assert entries[0]["game"]["slug"] == "biblioteca"
    assert entries[0]["total_playtime_s"] == 0
    assert entries[0]["source"] == "free_claim"

    assert api.delete(f"/v1/library/{ids['game']}", headers=headers).status_code == 204
    assert api.get("/v1/library", headers=headers).json() == []


def test_cannot_add_unpublished_or_unknown_game(api: TestClient) -> None:
    draft = create_game("rascunho", status=GameStatus.DRAFT)
    headers = auth_header(register(api)["access_token"])
    assert api.put(f"/v1/library/{draft['game']}", headers=headers).status_code == 404
    assert api.put(f"/v1/library/{uuid.uuid4()}", headers=headers).status_code == 404


def test_libraries_are_per_user(api: TestClient) -> None:
    ids = create_game("partilhado", web=True)
    alice = auth_header(register(api, "alice@example.ao")["access_token"])
    bob = auth_header(register(api, "bob@example.ao")["access_token"])
    api.put(f"/v1/library/{ids['game']}", headers=alice)
    assert len(api.get("/v1/library", headers=alice).json()) == 1
    assert api.get("/v1/library", headers=bob).json() == []
