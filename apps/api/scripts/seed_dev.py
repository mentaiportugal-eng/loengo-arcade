"""Dados de desenvolvimento (idempotente): utilizador admin, estúdio e 3 jogos de exemplo.

- kianda-catch   → Web (build real publicada a partir de samples/web/kianda-catch)
- mulemba-run    → Mobile (links de exemplo para Play Store / App Store)
- kalunga-quest  → Desktop: build Linux real (manifesto assinado) + release Windows
                   só com requisitos

Uso: uv run python -m scripts.seed_dev
"""

import asyncio
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NotRequired, TypedDict

from sqlalchemy import select

from app.core.security import hash_password
from app.db.enums import CpuArch, GameStatus, OperatingSystem, Platform, ReleaseStatus, UserRole
from app.db.models import Game, PlatformRelease, Studio, User
from app.db.session import get_engine, get_sessionmaker
from scripts.gen_signing_key import ensure_dev_signing_key
from scripts.publish_desktop_build import publish_desktop_build
from scripts.publish_web_build import publish_web_build

DEV_EMAIL = "dev@anhara.local"
DEV_PASSWORD = "anhara-dev-password"  # noqa: S105 - apenas desenvolvimento local
SAMPLES = Path(__file__).resolve().parents[1] / "samples"
SAMPLE_WEB_GAME = SAMPLES / "web" / "kianda-catch"
SAMPLE_LINUX_GAME = SAMPLES / "desktop" / "kalunga-quest-linux"


class ReleaseSpec(TypedDict):
    platform: Platform
    os: OperatingSystem
    store_url: NotRequired[str]
    package_id: NotRequired[str]
    app_store_id: NotRequired[str]
    min_requirements: NotRequired[dict[str, Any]]


class GameSpec(TypedDict):
    slug: str
    title: str
    short_description: str
    description: str
    genres: list[str]
    tags: list[str]
    releases: list[ReleaseSpec]


GAMES: list[GameSpec] = [
    {
        "slug": "kianda-catch",
        "title": "Kianda Catch",
        "short_description": "Apanha as conchas da Kianda e foge das rochas.",
        "description": "Jogo arcade curto para o browser. Setas, rato ou toque para mover o barco.",
        "genres": ["arcade", "casual"],
        "tags": ["html5", "single-player"],
        "releases": [],  # a release web é criada ao publicar a build
    },
    {
        "slug": "mulemba-run",
        "title": "Mulemba Run",
        "short_description": "Corrida infinita à sombra da mulemba.",
        "description": "Jogo mobile de exemplo, disponível nas lojas Android e iOS.",
        "genres": ["runner"],
        "tags": ["mobile"],
        "releases": [
            {
                "platform": Platform.MOBILE,
                "os": OperatingSystem.ANDROID,
                "store_url": "https://play.google.com/store/apps/details?id=ao.example.mulembarun",
                "package_id": "ao.example.mulembarun",
            },
            {
                "platform": Platform.MOBILE,
                "os": OperatingSystem.IOS,
                "store_url": "https://apps.apple.com/app/id0000000000",
                "app_store_id": "0000000000",
            },
        ],
    },
    {
        "slug": "kalunga-quest",
        "title": "Kalunga Quest",
        "short_description": "Aventura 3D para PC.",
        "description": "Jogo desktop de exemplo. Instalação através do launcher AnharaArcade.",
        "genres": ["adventure"],
        "tags": ["3d", "pc"],
        "releases": [
            {
                "platform": Platform.DESKTOP,
                "os": OperatingSystem.WINDOWS,
                "min_requirements": {
                    "os_version": "Windows 10 64-bit",
                    "cpu": "Intel Core i3 / AMD Ryzen 3",
                    "ram_mb": 4096,
                    "gpu": "OpenGL 3.3",
                    "disk_mb": 2048,
                },
            }
        ],
    },
]


async def seed() -> None:
    async with get_sessionmaker()() as session:
        user = await session.scalar(select(User).where(User.email == DEV_EMAIL))
        if user is None:
            user = User(
                email=DEV_EMAIL,
                password_hash=hash_password(DEV_PASSWORD),
                display_name="Dev Anhara",
                role=UserRole.ADMIN,
            )
            session.add(user)
            await session.flush()

        studio = await session.scalar(select(Studio).where(Studio.slug == "estudio-demo"))
        if studio is None:
            studio = Studio(
                name="Estúdio Demo", slug="estudio-demo", owner_id=user.id, verified=True
            )
            session.add(studio)
            await session.flush()

        for spec in GAMES:
            if await session.scalar(select(Game.id).where(Game.slug == spec["slug"])) is not None:
                continue
            game = Game(
                studio_id=studio.id,
                slug=spec["slug"],
                title=spec["title"],
                short_description=spec["short_description"],
                description=spec["description"],
                genres=spec["genres"],
                tags=spec["tags"],
                status=GameStatus.PUBLISHED,
                published_at=datetime.now(UTC),
            )
            session.add(game)
            await session.flush()
            for rel in spec["releases"]:
                session.add(PlatformRelease(game_id=game.id, status=ReleaseStatus.ACTIVE, **rel))
        await session.commit()

        web_release = await session.scalar(
            select(PlatformRelease)
            .join(Game)
            .where(Game.slug == "kianda-catch", PlatformRelease.platform == Platform.WEB)
        )
        needs_build = web_release is None or web_release.current_build_id is None
        linux_release = await session.scalar(
            select(PlatformRelease)
            .join(Game)
            .where(
                Game.slug == "kalunga-quest",
                PlatformRelease.platform == Platform.DESKTOP,
                PlatformRelease.os == OperatingSystem.LINUX,
            )
        )
        needs_linux_build = linux_release is None or linux_release.current_build_id is None

    if needs_build:
        build = await publish_web_build(
            slug="kianda-catch", version="1.0.0", source_path=SAMPLE_WEB_GAME
        )
        print(f"published kianda-catch 1.0.0 ({build.file_count} files)")

    if needs_linux_build:
        ensure_dev_signing_key()  # chave de dev + chave pública no apps/desktop/.env.local
        desktop = await publish_desktop_build(
            slug="kalunga-quest",
            version="1.0.0",
            os=OperatingSystem.LINUX,
            arch=CpuArch.X86_64,
            executable="bin/kalunga-quest",
            args=["--launcher"],
            source_path=SAMPLE_LINUX_GAME,
        )
        print(f"published kalunga-quest 1.0.0 linux ({desktop.file_count} files, signed)")

    print(f"seed ok — login: {DEV_EMAIL} / {DEV_PASSWORD}")


def main() -> None:
    async def run() -> None:
        try:
            await seed()
        finally:
            await get_engine().dispose()

    asyncio.run(run())


if __name__ == "__main__":
    main()
