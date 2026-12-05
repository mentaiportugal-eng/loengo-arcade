"""Dados de desenvolvimento (idempotente): utilizador admin, estúdios e jogos de exemplo.

- kianda-catch      → Web (build real publicada a partir de samples/web/kianda-catch)
- candongueiro-rush → Web, grátis (build real a partir de samples/web/candongueiro-rush)
- mulemba-run    → Mobile (links de exemplo para Play Store / App Store)
- kalunga-quest  → Desktop: build Linux real (manifesto assinado) + release Windows
                   só com requisitos
- vida-na-banda  → Web alojado no site do estúdio (o site recusa iframes: abre lá)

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

DEV_EMAIL = "dev@loengo.local"
DEV_PASSWORD = "loengo-dev-password"  # noqa: S105 - apenas desenvolvimento local
SAMPLES = Path(__file__).resolve().parents[1] / "samples"
SAMPLE_WEB_GAMES = ("kianda-catch", "candongueiro-rush")  # slug == pasta em samples/web
SAMPLE_LINUX_GAME = SAMPLES / "desktop" / "kalunga-quest-linux"
SAMPLE_LINUX_VERSION = (SAMPLE_LINUX_GAME / "data" / "version.txt").read_text().strip()


class ReleaseSpec(TypedDict):
    platform: Platform
    os: OperatingSystem
    store_url: NotRequired[str]
    package_id: NotRequired[str]
    app_store_id: NotRequired[str]
    min_requirements: NotRequired[dict[str, Any]]


class StudioSpec(TypedDict):
    name: str
    slug: str


class GameSpec(TypedDict):
    slug: str
    title: str
    short_description: str
    description: str
    genres: list[str]
    tags: list[str]
    releases: list[ReleaseSpec]
    studio: NotRequired[StudioSpec]  # por omissão, o Estúdio Demo
    cover_url: NotRequired[str]
    age_rating: NotRequired[str]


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
        "slug": "candongueiro-rush",
        "title": "Candongueiro Rush",
        "short_description": "Candongueiro por Luanda: apanha passageiros, foge do trânsito.",
        "description": (
            "Arcade de reflexos para o browser. Muda de faixa com as setas, A/D ou toque, "
            "apanha passageiros para ganhar kwanzas e evita carros e buracos. "
            "A velocidade aumenta a cada quarteirão. Grátis."
        ),
        "genres": ["arcade", "corrida"],
        "tags": ["html5", "single-player", "luanda"],
        "releases": [],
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
        "description": "Jogo desktop de exemplo. Instalação através do launcher Loengo.",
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
    {
        "slug": "vida-na-banda",
        "title": "Vida na Banda",
        "short_description": "Ninguém escolhe onde nasce. Vive a tua vida em Luanda.",
        "description": (
            "Ninguém escolhe onde nasce: podes nascer no musseque ou em Talatona. "
            "Arranja trabalho, arrenda e decora a tua casa, faz amigos, namora e casa, "
            "com gente real a jogar contigo. Grátis, no browser e no telemóvel; o kumbu "
            "é dinheiro de jogo e não vale dinheiro real. Tem namoro e romance (sem nada "
            "explícito); a conta é só para maiores de 18."
        ),
        "genres": ["simulação de vida", "multijogador"],
        "tags": ["luanda", "online", "social"],
        "studio": {"name": "Vida na Banda", "slug": "vida-na-banda"},
        "cover_url": "https://www.vidanabanda.com/img/partilha.jpg",
        "age_rating": "18+",
        "releases": [
            {
                "platform": Platform.WEB,
                "os": OperatingSystem.ANY,
                "store_url": "https://www.vidanabanda.com/",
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
                display_name="Dev Loengo",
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
            owner = studio
            if "studio" in spec:
                ref = spec["studio"]
                found = await session.scalar(select(Studio).where(Studio.slug == ref["slug"]))
                if found is None:
                    found = Studio(name=ref["name"], slug=ref["slug"], owner_id=user.id)
                    session.add(found)
                    await session.flush()
                owner = found
            game = Game(
                studio_id=owner.id,
                cover_url=spec.get("cover_url"),
                age_rating=spec.get("age_rating"),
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

        web_to_publish = []
        for slug in SAMPLE_WEB_GAMES:
            web_release = await session.scalar(
                select(PlatformRelease)
                .join(Game)
                .where(Game.slug == slug, PlatformRelease.platform == Platform.WEB)
            )
            if web_release is None or web_release.current_build_id is None:
                web_to_publish.append(slug)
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

    for slug in web_to_publish:
        build = await publish_web_build(
            slug=slug, version="1.0.0", source_path=SAMPLES / "web" / slug
        )
        print(f"published {slug} 1.0.0 ({build.file_count} files)")

    if needs_linux_build:
        ensure_dev_signing_key()  # chave de dev + chave pública no apps/desktop/.env.local
        desktop = await publish_desktop_build(
            slug="kalunga-quest",
            version=SAMPLE_LINUX_VERSION,
            os=OperatingSystem.LINUX,
            arch=CpuArch.X86_64,
            executable="bin/kalunga-quest",
            args=["--launcher"],
            source_path=SAMPLE_LINUX_GAME,
        )
        print(
            f"published kalunga-quest {SAMPLE_LINUX_VERSION} linux "
            f"({desktop.file_count} files, signed)"
        )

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
