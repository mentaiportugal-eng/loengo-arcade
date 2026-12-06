"""Membros de estúdio: pedir para entrar, o dono aceita/recusa, publicar em nome do estúdio
ou em nome próprio (estúdio pessoal)."""

from typing import Any

from fastapi.testclient import TestClient

from tests.factories import auth_header, register


def headers_for(api: TestClient, email: str) -> dict[str, str]:
    return auth_header(register(api, email)["access_token"])


def make_studio(api: TestClient, headers: dict[str, str], slug: str = "kianda-lab") -> str:
    response = api.post(
        "/v1/dev/studios", json={"name": "Kianda Lab", "slug": slug}, headers=headers
    )
    assert response.status_code == 201, response.text
    studio_id: str = response.json()["id"]
    return studio_id


def new_game(
    api: TestClient, headers: dict[str, str], slug: str, studio_id: str | None = None
) -> Any:
    body: dict[str, Any] = {"slug": slug, "title": "Jogo de Teste"}
    if studio_id is not None:
        body["studio_id"] = studio_id
    return api.post("/v1/dev/games", json=body, headers=headers)


def join(api: TestClient, headers: dict[str, str], slug: str = "kianda-lab") -> Any:
    return api.post(
        "/v1/dev/memberships", json={"studio_slug": slug, "message": "Sou artista"}, headers=headers
    )


def test_member_joins_after_owner_accepts_and_publishes_for_the_studio(api: TestClient) -> None:
    owner = headers_for(api, "dona@example.ao")
    studio_id = make_studio(api, owner)
    ana = headers_for(api, "ana@example.ao")
    ana_id = api.get("/v1/me", headers=ana).json()["id"]

    request = join(api, ana)
    assert request.status_code == 201, request.text
    assert request.json()["status"] == "pending"
    # Pendente: ainda não publica pelo estúdio.
    assert new_game(api, ana, "jogo-ana", studio_id).status_code == 404

    studios = api.get("/v1/dev/studios", headers=owner).json()
    assert studios[0]["role"] == "owner"
    assert studios[0]["pending_requests"] == 1
    members = api.get(f"/v1/dev/studios/{studio_id}/members", headers=owner).json()
    assert [(m["email"], m["status"], m["message"]) for m in members] == [
        ("ana@example.ao", "pending", "Sou artista")
    ]

    accepted = api.post(f"/v1/dev/studios/{studio_id}/members/{ana_id}/accept", headers=owner)
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["status"] == "active"
    assert api.get("/v1/me", headers=ana).json()["role"] == "developer"

    mine = api.get("/v1/dev/studios", headers=ana).json()
    assert [(s["slug"], s["role"]) for s in mine] == [("kianda-lab", "member")]

    game = new_game(api, ana, "jogo-ana", studio_id)
    assert game.status_code == 201, game.text
    assert game.json()["studio"]["slug"] == "kianda-lab"
    game_id = game.json()["id"]
    # O dono também vê e gere o jogo publicado pelo membro.
    assert api.get(f"/v1/dev/games/{game_id}", headers=owner).status_code == 200
    assert [g["slug"] for g in api.get("/v1/dev/games", headers=owner).json()] == ["jogo-ana"]

    # Membros não gerem membros.
    assert api.get(f"/v1/dev/studios/{studio_id}/members", headers=ana).status_code == 404

    # Removido: perde o acesso; o jogo fica no estúdio.
    removed = api.delete(f"/v1/dev/studios/{studio_id}/members/{ana_id}", headers=owner)
    assert removed.status_code == 204
    assert api.get(f"/v1/dev/games/{game_id}", headers=ana).status_code == 404
    assert api.get(f"/v1/dev/games/{game_id}", headers=owner).status_code == 200


def test_owner_denies_and_user_can_ask_again(api: TestClient) -> None:
    owner = headers_for(api, "dona@example.ao")
    studio_id = make_studio(api, owner)
    ana = headers_for(api, "ana@example.ao")
    ana_id = api.get("/v1/me", headers=ana).json()["id"]
    join(api, ana)

    denied = api.post(f"/v1/dev/studios/{studio_id}/members/{ana_id}/deny", headers=owner)
    assert denied.status_code == 200
    assert denied.json()["status"] == "denied"
    assert api.get("/v1/dev/memberships", headers=ana).json()[0]["status"] == "denied"
    assert new_game(api, ana, "jogo-ana", studio_id).status_code == 404

    again = join(api, ana)
    assert again.status_code == 201
    assert again.json()["status"] == "pending"

    # Aceite: pedir outra vez dá conflito; sair apaga a pertença.
    api.post(f"/v1/dev/studios/{studio_id}/members/{ana_id}/accept", headers=owner)
    assert join(api, ana).status_code == 409
    deny_active = api.post(f"/v1/dev/studios/{studio_id}/members/{ana_id}/deny", headers=owner)
    assert deny_active.status_code == 409
    assert api.delete(f"/v1/dev/memberships/{studio_id}", headers=ana).status_code == 204
    assert api.get("/v1/dev/memberships", headers=ana).json() == []
    assert api.get("/v1/dev/studios", headers=ana).json() == []


def test_only_the_owner_decides(api: TestClient) -> None:
    owner = headers_for(api, "dona@example.ao")
    studio_id = make_studio(api, owner)
    ana = headers_for(api, "ana@example.ao")
    ana_id = api.get("/v1/me", headers=ana).json()["id"]
    join(api, ana)
    intruder = headers_for(api, "intruso@example.ao")
    url = f"/v1/dev/studios/{studio_id}/members/{ana_id}/accept"
    assert api.post(url, headers=intruder).status_code == 404
    assert api.post(url, headers=ana).status_code == 404


def test_join_errors(api: TestClient) -> None:
    owner = headers_for(api, "dona@example.ao")
    make_studio(api, owner)
    assert join(api, owner).status_code == 409  # já é dono
    assert join(api, owner, "nao-existe").status_code == 404


def test_game_without_studio_goes_to_personal_studio(api: TestClient) -> None:
    ana = headers_for(api, "ana@example.ao")
    first = new_game(api, ana, "jogo-proprio")
    assert first.status_code == 201, first.text
    studio = first.json()["studio"]
    assert studio["personal"] is True
    assert studio["name"] == "Jogador"  # o nome da conta
    assert api.get("/v1/me", headers=ana).json()["role"] == "developer"

    # O segundo jogo reutiliza o mesmo estúdio pessoal.
    second = new_game(api, ana, "outro-jogo")
    assert second.json()["studio"]["id"] == studio["id"]
    mine = api.get("/v1/dev/studios", headers=ana).json()
    assert [(s["id"], s["role"], s["personal"]) for s in mine] == [(studio["id"], "owner", True)]

    # Ninguém pede para entrar num estúdio pessoal.
    bruno = headers_for(api, "bruno@example.ao")
    assert join(api, bruno, studio["slug"]).status_code == 404


def test_personal_studio_slug_avoids_taken_slugs(api: TestClient) -> None:
    owner = headers_for(api, "dona@example.ao")
    make_studio(api, owner, "jogador")  # o slug que "Jogador" daria
    ana = headers_for(api, "ana@example.ao")
    game = new_game(api, ana, "jogo-proprio")
    assert game.status_code == 201, game.text
    slug = game.json()["studio"]["slug"]
    assert slug.startswith("jogador-") and slug != "jogador"
