"""Criação de dados de teste diretamente na BD (síncrono, via asyncio.run)."""

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import hash_password
from app.core.signing import get_signer
from app.db.enums import (
    CpuArch,
    GameStatus,
    OperatingSystem,
    Platform,
    ReleaseStatus,
    ReviewStatus,
    UserRole,
)
from app.db.models import Game, GameBuild, PlatformRelease, Studio, User
from app.db.session import get_sessionmaker
from app.modules.builds.desktop_publish import build_manifest, register_desktop_build
from app.modules.builds.web_publish import PublishedFile

PASSWORD = "correct-horse-battery"
DESKTOP_FILES = [
    PublishedFile("bin/game", 100, "a" * 64, executable=True),
    PublishedFile("data/world.pak", 900, "b" * 64),
]


def run_db[T](fn: Callable[[AsyncSession], Awaitable[T]]) -> T:
    async def runner() -> T:
        async with get_sessionmaker()() as session:
            result = await fn(session)
            await session.commit()
            return result

    return asyncio.run(runner())


def create_user(email: str = "owner@example.ao", role: UserRole = UserRole.DEVELOPER) -> uuid.UUID:
    async def go(s: AsyncSession) -> uuid.UUID:
        user = User(
            email=email, password_hash=hash_password(PASSWORD), display_name="Owner", role=role
        )
        s.add(user)
        await s.flush()
        return user.id

    return run_db(go)


def create_game(
    slug: str,
    *,
    title: str | None = None,
    status: GameStatus = GameStatus.PUBLISHED,
    short_description: str = "",
    web: bool = False,
    web_approved: bool = True,
    android_url: str | None = None,
    ios_url: str | None = None,
    web_external_url: str | None = None,
    desktop_os: OperatingSystem | None = None,
    min_requirements: dict[str, Any] | None = None,
    desktop_build: bool = False,
) -> dict[str, uuid.UUID]:
    """Cria estúdio (se preciso), jogo e releases. Devolve ids úteis."""

    async def go(s: AsyncSession) -> dict[str, uuid.UUID]:
        owner = User(
            email=f"{slug}-owner@example.ao",
            password_hash="x",
            display_name="Owner",
            role=UserRole.DEVELOPER,
        )
        s.add(owner)
        await s.flush()
        studio = Studio(name=f"Studio {slug}", slug=f"studio-{slug}", owner_id=owner.id)
        s.add(studio)
        await s.flush()
        game = Game(
            studio_id=studio.id,
            slug=slug,
            title=title or slug.replace("-", " ").title(),
            short_description=short_description,
            status=status,
            published_at=datetime.now(UTC) if status == GameStatus.PUBLISHED else None,
        )
        s.add(game)
        await s.flush()
        ids: dict[str, uuid.UUID] = {"game": game.id}

        if web:
            release = PlatformRelease(
                game_id=game.id,
                platform=Platform.WEB,
                os=OperatingSystem.ANY,
                status=ReleaseStatus.ACTIVE,
            )
            s.add(release)
            await s.flush()
            build = GameBuild(
                release_id=release.id,
                version="1.0.0",
                storage_prefix=f"s3://loengo-play/{slug}/x/",
                entry_path="index.html",
                review_status=ReviewStatus.APPROVED if web_approved else ReviewStatus.PENDING,
            )
            s.add(build)
            await s.flush()
            release.current_build_id = build.id
            ids["web_release"] = release.id
            ids["web_build"] = build.id

        if web_external_url:
            release = PlatformRelease(
                game_id=game.id,
                platform=Platform.WEB,
                os=OperatingSystem.ANY,
                store_url=web_external_url,
                status=ReleaseStatus.ACTIVE,
            )
            s.add(release)
            await s.flush()
            ids["web_release"] = release.id

        for os_, url in ((OperatingSystem.ANDROID, android_url), (OperatingSystem.IOS, ios_url)):
            if url:
                release = PlatformRelease(
                    game_id=game.id,
                    platform=Platform.MOBILE,
                    os=os_,
                    store_url=url,
                    status=ReleaseStatus.ACTIVE,
                )
                s.add(release)
                await s.flush()
                ids[f"{os_.value}_release"] = release.id

        if desktop_os:
            release = PlatformRelease(
                game_id=game.id,
                platform=Platform.DESKTOP,
                os=desktop_os,
                min_requirements=min_requirements,
                status=ReleaseStatus.ACTIVE,
            )
            s.add(release)
            await s.flush()
            ids["desktop_release"] = release.id
            if desktop_build:
                build_id = uuid.uuid4()
                manifest = build_manifest(
                    game_id=game.id,
                    build_id=build_id,
                    version="1.0.0",
                    os=desktop_os,
                    arch=CpuArch.X86_64,
                    executable="bin/game",
                    args=["--launcher"],
                    working_dir=".",
                    files=DESKTOP_FILES,
                    min_launcher_version="0.1.0",
                )
                await register_desktop_build(
                    s,
                    get_settings(),
                    get_signer(),
                    release=release,
                    game=game,
                    build_id=build_id,
                    version="1.0.0",
                    arch=CpuArch.X86_64,
                    manifest=manifest,
                    activate=True,
                )
                ids["desktop_build"] = build_id
        return ids

    return run_db(go)


def register(
    api: TestClient, email: str = "player@example.ao", client: str = "web"
) -> dict[str, Any]:
    response = api.post(
        "/v1/auth/register",
        json={"email": email, "password": PASSWORD, "display_name": "Jogador", "client": client},
    )
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
