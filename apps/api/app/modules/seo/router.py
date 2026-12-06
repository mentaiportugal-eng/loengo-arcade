"""SEO: sitemap e pré-visualizações de links para redes sociais.

A web é uma SPA: o Google corre o JavaScript, mas os robôs de pré-visualização (WhatsApp,
Facebook, X, LinkedIn, Telegram, Discord, Slack) só leem o HTML. A Vercel encaminha esses robôs
(pelo User-Agent, `apps/web/vercel.json`) de /games/{slug} para aqui, e recebem uma página
mínima com as etiquetas Open Graph do jogo. O sitemap lista as páginas públicas e os jogos.
"""

from datetime import datetime
from html import escape
from typing import Annotated
from urllib.parse import urlsplit
from xml.sax.saxutils import escape as xml_escape

from fastapi import APIRouter, Path
from fastapi.responses import HTMLResponse, Response

from app.api.deps import AppSettings, DbSession
from app.db.enums import GameStatus
from app.db.models import Game
from app.modules.catalog.schemas import SLUG_PATTERN

router = APIRouter(prefix="/v1/seo", include_in_schema=False)

SITE_NAME = "Loengo"
DEFAULT_TITLE = "Loengo — Plataforma de jogos"
DEFAULT_DESCRIPTION = "Jogos feitos em Angola, num só lugar. No browser, no PC e no telemóvel."
# Páginas públicas fixas (as privadas e as de conta não entram).
STATIC_PAGES = (
    "/",
    "/studios",
    "/community",
    "/download",
    "/launcher",
    "/dev/docs/publicar",
    "/dev/docs/login",
)
CACHE = "public, max-age=600, s-maxage=3600"


def _safe_image(url: str | None) -> str | None:
    if not url:
        return None
    parts = urlsplit(url)
    return url if parts.scheme in ("http", "https") and parts.netloc else None


def _iso(moment: datetime | None) -> str | None:
    return moment.date().isoformat() if moment else None


@router.get("/sitemap.xml")
async def sitemap(session: DbSession, settings: AppSettings) -> Response:
    base = settings.public_web_url.rstrip("/")
    entries: list[tuple[str, str | None]] = [(f"{base}{path}", None) for path in STATIC_PAGES]
    games = await session.query(Game).eq(status=GameStatus.PUBLISHED).all()
    games.sort(key=lambda g: g.slug)
    entries += [(f"{base}/games/{g.slug}", _iso(g.updated_at)) for g in games]
    urls = "".join(
        f"<url><loc>{xml_escape(loc)}</loc>{f'<lastmod>{mod}</lastmod>' if mod else ''}</url>"
        for loc, mod in entries
    )
    body = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>'
    )
    return Response(body, media_type="application/xml", headers={"Cache-Control": CACHE})


def _preview_html(*, title: str, description: str, url: str, image: str, kind: str) -> str:
    t, d, u, i = (escape(v, quote=True) for v in (title, description, url, image))
    return f"""<!doctype html>
<html lang="pt"><head><meta charset="utf-8">
<title>{t}</title>
<meta name="description" content="{d}">
<link rel="canonical" href="{u}">
<meta property="og:type" content="{kind}">
<meta property="og:site_name" content="{SITE_NAME}">
<meta property="og:locale" content="pt_AO">
<meta property="og:title" content="{t}">
<meta property="og:description" content="{d}">
<meta property="og:url" content="{u}">
<meta property="og:image" content="{i}">
<meta name="twitter:card" content="summary_large_image">
</head><body><h1>{t}</h1><p>{d}</p><p><a href="{u}">Abrir no Loengo</a></p></body></html>"""


@router.get("/games/{slug}")
async def game_preview(
    slug: Annotated[str, Path(pattern=SLUG_PATTERN, max_length=80)],
    session: DbSession,
    settings: AppSettings,
) -> HTMLResponse:
    """Página só com metadados, para robôs de pré-visualização de links."""
    base = settings.public_web_url.rstrip("/")
    default_image = f"{base}/og-banner.jpg"
    game = await session.query(Game).eq(slug=slug, status=GameStatus.PUBLISHED).first()
    if game is None:
        html = _preview_html(
            title=DEFAULT_TITLE,
            description=DEFAULT_DESCRIPTION,
            url=f"{base}/",
            image=default_image,
            kind="website",
        )
        return HTMLResponse(html, status_code=404, headers={"Cache-Control": CACHE})
    html = _preview_html(
        title=f"{game.title} — {SITE_NAME}",
        description=game.short_description or DEFAULT_DESCRIPTION,
        url=f"{base}/games/{game.slug}",
        image=_safe_image(game.banner_url) or _safe_image(game.cover_url) or default_image,
        kind="website",
    )
    return HTMLResponse(html, headers={"Cache-Control": CACHE})
