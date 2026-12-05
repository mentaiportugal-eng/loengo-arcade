"""Página /download: lista de instaladores do launcher lida do downloads.json do release."""

import asyncio
from datetime import UTC, datetime

import httpx2
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.modules.launcher import downloads
from app.modules.launcher.downloads import _Feed, load_downloads

FEED = {
    "version": "0.2.0",
    "released_at": "2026-12-05T10:00:00Z",
    "files": [
        {
            "name": "Loengo-Setup-0.2.0.exe",
            "os": "windows",
            "format": "exe",
            "arch": "x64",
            "size": 90_000_000,
            "sha256": "a" * 64,
        },
        {
            "name": "Loengo-0.2.0.AppImage",
            "os": "linux",
            "format": "appimage",
            "arch": "x64",
            "size": 110_000_000,
            "sha256": "b" * 64,
        },
    ],
}


@pytest.fixture(autouse=True)
def _clear_cache() -> None:
    downloads._cache.clear()


def _settings(feed_url: str | None):  # type: ignore[no-untyped-def]
    return get_settings().model_copy(update={"launcher_feed_url": feed_url})


def test_without_feed_the_download_is_unavailable(client: TestClient) -> None:
    # Independente de um .env local com LOENGO_LAUNCHER_FEED_URL.
    client.app.dependency_overrides[get_settings] = lambda: _settings(None)  # type: ignore[attr-defined]
    response = client.get("/v1/launcher/downloads")
    assert response.status_code == 200
    assert response.json() == {
        "available": False,
        "version": None,
        "released_at": None,
        "files": [],
    }


def test_lists_installers_with_urls_in_the_feed(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    async def fake_fetch(base: str) -> _Feed:
        calls.append(base)
        return _Feed.model_validate(FEED)

    monkeypatch.setattr(downloads, "fetch_feed", fake_fetch)
    settings = _settings("https://github.com/org/repo/releases/latest/download")
    out = asyncio.run(load_downloads(settings))
    assert out.available and out.version == "0.2.0"
    assert out.released_at == datetime(2026, 12, 5, 10, tzinfo=UTC)
    assert [f.url for f in out.files] == [
        "https://github.com/org/repo/releases/latest/download/Loengo-Setup-0.2.0.exe",
        "https://github.com/org/repo/releases/latest/download/Loengo-0.2.0.AppImage",
    ]
    # Em cache: não volta a pedir.
    asyncio.run(load_downloads(settings))
    assert len(calls) == 1


def test_keeps_the_last_good_list_when_the_feed_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings("https://downloads.example.ao/")

    async def ok(base: str) -> _Feed:
        return _Feed.model_validate(FEED)

    async def broken(base: str) -> _Feed:
        raise httpx2.ConnectError("sem rede")

    monkeypatch.setattr(downloads, "fetch_feed", ok)
    asyncio.run(load_downloads(settings))
    # A cache expira; o pedido seguinte falha.
    for base, (_, value) in list(downloads._cache.items()):
        downloads._cache[base] = (0, value)
    monkeypatch.setattr(downloads, "fetch_feed", broken)
    assert asyncio.run(load_downloads(settings)).version == "0.2.0"


@pytest.mark.parametrize(
    "bad",
    [
        {"name": "../evil.exe"},
        {"name": "x.exe?y=1"},
        {"sha256": "nope"},
        {"os": "android"},
    ],
)
def test_rejects_malformed_feed_entries(
    monkeypatch: pytest.MonkeyPatch, bad: dict[str, str]
) -> None:
    feed = {**FEED, "files": [{**FEED["files"][0], **bad}]}  # type: ignore[dict-item]

    async def fake_fetch(base: str) -> _Feed:
        return _Feed.model_validate(feed)

    monkeypatch.setattr(downloads, "fetch_feed", fake_fetch)
    out = asyncio.run(load_downloads(_settings("https://downloads.example.ao/")))
    assert out.available is False


def test_feed_must_be_https() -> None:
    assert asyncio.run(load_downloads(_settings("http://downloads.example.ao/"))).available is False
