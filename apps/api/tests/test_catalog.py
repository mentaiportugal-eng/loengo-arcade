from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.enums import GameStatus, OperatingSystem
from app.db.models import OutboundClick
from tests.factories import create_game, run_db

ANDROID = "https://play.google.com/store/apps/details?id=ao.test.game"
IOS = "https://apps.apple.com/app/id123456"


def test_list_only_published_games(api: TestClient) -> None:
    create_game("visivel", web=True)
    create_game("rascunho", status=GameStatus.DRAFT, web=True)
    body = api.get("/v1/games").json()
    assert [g["slug"] for g in body["items"]] == ["visivel"]
    assert body["total"] == 1
    assert body["items"][0]["platforms"] == ["web"]


def test_search_is_case_insensitive_and_escapes_wildcards(api: TestClient) -> None:
    create_game("kianda", title="Kianda Catch")
    create_game("outro", title="Outro Jogo", short_description="corrida 100% angolana")
    assert [g["slug"] for g in api.get("/v1/games", params={"q": "KIANDA"}).json()["items"]] == [
        "kianda"
    ]
    # "%" é tratado literalmente, não como wildcard.
    assert [g["slug"] for g in api.get("/v1/games", params={"q": "100%"}).json()["items"]] == [
        "outro"
    ]
    assert api.get("/v1/games", params={"q": "_"}).json()["total"] == 0


def test_filter_by_platform(api: TestClient) -> None:
    create_game("so-web", web=True)
    create_game("so-mobile", android_url=ANDROID)
    create_game("so-desktop", desktop_os=OperatingSystem.WINDOWS)

    def slugs(platform: str) -> list[str]:
        items = api.get("/v1/games", params={"platform": platform}).json()["items"]
        return [g["slug"] for g in items]

    assert slugs("web") == ["so-web"]
    assert slugs("mobile") == ["so-mobile"]
    assert slugs("desktop") == ["so-desktop"]


def test_pagination_bounds(api: TestClient) -> None:
    assert api.get("/v1/games", params={"limit": 0}).status_code == 422
    assert api.get("/v1/games", params={"limit": 51}).status_code == 422
    assert api.get("/v1/games", params={"offset": -1}).status_code == 422


def test_game_detail_releases_by_platform(api: TestClient) -> None:
    ids = create_game(
        "completo",
        web=True,
        android_url=ANDROID,
        ios_url=IOS,
        desktop_os=OperatingSystem.WINDOWS,
        min_requirements={"ram_mb": 4096},
    )
    detail = api.get("/v1/games/completo").json()
    releases = {(r["platform"], r.get("os")): r for r in detail["releases"]}

    web = releases[("web", None)]
    assert web["play_url"] == f"http://completo.play.localhost:8080/{ids['web_build']}/index.html"
    assert web["version"] == "1.0.0"

    android = releases[("mobile", "android")]
    assert android["store"] == "google_play"
    assert android["redirect_url"] == f"http://localhost:8000/r/{ids['android_release']}"
    assert releases[("mobile", "ios")]["store"] == "app_store"

    desktop = releases[("desktop", "windows")]
    assert desktop["min_requirements"] == {"ram_mb": 4096}
    # Ordem estável: web, desktop, mobile.
    assert [r["platform"] for r in detail["releases"]] == ["web", "desktop", "mobile", "mobile"]
    assert detail["studio"]["slug"] == "studio-completo"


def test_unapproved_web_build_is_not_playable(api: TestClient) -> None:
    create_game("pendente", web=True, web_approved=False)
    (web,) = api.get("/v1/games/pendente").json()["releases"]
    assert web["play_url"] is None
    assert web["version"] is None


def test_game_detail_not_found_for_drafts_and_invalid_slugs(api: TestClient) -> None:
    create_game("escondido", status=GameStatus.DRAFT)
    assert api.get("/v1/games/escondido").status_code == 404
    assert api.get("/v1/games/nao-existe").status_code == 404
    assert api.get("/v1/games/Invalid_Slug").status_code == 422


def test_store_redirect_records_click(api: TestClient) -> None:
    ids = create_game("movel", android_url=ANDROID)
    response = api.get(
        f"/r/{ids['android_release']}",
        headers={"User-Agent": "Mozilla/5.0 (Linux; Android 14)"},
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert response.headers["location"] == ANDROID
    assert response.headers["cache-control"] == "no-store"

    async def clicks(s: AsyncSession) -> int:
        return int(await s.scalar(select(func.count()).select_from(OutboundClick)) or 0)

    assert run_db(clicks) == 1


def test_store_redirect_only_for_published_mobile_releases(api: TestClient) -> None:
    web = create_game("jogo-web", web=True)
    draft = create_game("movel-rascunho", status=GameStatus.DRAFT, android_url=ANDROID)
    for release_id in (web["web_release"], draft["android_release"]):
        response = api.get(f"/r/{release_id}", follow_redirects=False)
        assert response.status_code == 404


def test_external_web_game_opens_on_studio_site(api: TestClient) -> None:
    site = "https://www.exemplo.ao/"
    ids = create_game("externo", web_external_url=site)
    (summary,) = api.get("/v1/games").json()["items"]
    assert summary["platforms"] == ["web"]
    assert summary["external_web"] is True

    (web,) = api.get("/v1/games/externo").json()["releases"]
    assert web["play_url"] is None
    assert web["external_url"] == f"http://localhost:8000/r/{ids['web_release']}"
    assert web["external_host"] == "www.exemplo.ao"
    assert web["site_url"] == site

    response = api.get(f"/r/{ids['web_release']}", follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["location"] == site
