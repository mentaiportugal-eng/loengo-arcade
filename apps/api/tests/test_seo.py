"""Sitemap e pré-visualizações de links (robôs das redes sociais)."""

from fastapi.testclient import TestClient

from app.db.enums import GameStatus
from tests.factories import create_game


def test_sitemap_lists_public_pages_and_published_games_only(api: TestClient) -> None:
    create_game("kianda", status=GameStatus.PUBLISHED)
    create_game("rascunho", status=GameStatus.DRAFT)
    response = api.get("/v1/seo/sitemap.xml")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/xml")
    body = response.text
    assert "<loc>http://localhost:5173/</loc>" in body
    assert "<loc>http://localhost:5173/games/kianda</loc>" in body
    assert "<lastmod>" in body
    assert "rascunho" not in body
    for private in ("/library", "/playtime", "/play/", "/admin", "/oauth"):
        assert private not in body


def test_game_preview_has_open_graph_tags_escaped(api: TestClient) -> None:
    create_game("kianda", title='Kianda "& <b>"', short_description="Ondas de Luanda.")
    response = api.get("/v1/seo/games/kianda")
    assert response.status_code == 200
    html = response.text
    title = "Kianda &quot;&amp; &lt;b&gt;&quot; — Loengo"
    assert f'<meta property="og:title" content="{title}">' in html
    assert '<meta property="og:description" content="Ondas de Luanda.">' in html
    assert '<meta property="og:url" content="http://localhost:5173/games/kianda">' in html
    # Sem capa enviada: o banner do site.
    assert '<meta property="og:image" content="http://localhost:5173/og-banner.png">' in html
    assert "<b>" not in html


def test_preview_of_unknown_or_draft_game_is_404_with_site_defaults(api: TestClient) -> None:
    create_game("rascunho", status=GameStatus.DRAFT)
    for slug in ("rascunho", "nao-existe"):
        response = api.get(f"/v1/seo/games/{slug}")
        assert response.status_code == 404
        assert "Plataforma de jogos" in response.text
