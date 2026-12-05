from fastapi.testclient import TestClient

from app.api.internal import play_domain_suffix
from app.db.enums import GameStatus
from tests.factories import create_game


def test_play_domain_suffix() -> None:
    assert play_domain_suffix("https://{slug}.play.loengo.ao") == "play.loengo.ao"
    assert play_domain_suffix("http://{slug}.play.localhost:8080") == "play.localhost"


def test_tls_allow_only_for_existing_game_subdomains(api: TestClient) -> None:
    create_game("kianda", web=True)
    create_game(
        "rascunho", status=GameStatus.DRAFT
    )  # previews de builds aprovadas antes de publicar

    def ok(domain: str) -> int:
        return api.get("/internal/tls/allow", params={"domain": domain}).status_code

    assert ok("kianda.play.localhost") == 200
    assert ok("rascunho.play.localhost") == 200
    assert ok("KIANDA.play.localhost.") == 200
    for bad in (
        "nao-existe.play.localhost",
        "kianda.evil.example",
        "a.kianda.play.localhost",
        "play.localhost",
        "localhost",
        "",
    ):
        assert ok(bad) == 404, bad
