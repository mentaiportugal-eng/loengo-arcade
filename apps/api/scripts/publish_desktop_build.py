"""Publica uma build Desktop (zip ou diretório): upload privado + manifesto assinado.

Uso:
  uv run python -m scripts.publish_desktop_build --game kalunga-quest --version 1.0.0 \\
      --os linux --arch x86_64 --exe bin/kalunga-quest [--arg=--fullscreen] ./build
"""

import argparse
import asyncio
import sys
import uuid
from pathlib import Path

from sqlalchemy import select

from app.core.config import get_settings
from app.core.signing import SigningKeyMissingError, get_signer
from app.core.storage import ensure_bucket, get_s3_client
from app.db.enums import CpuArch, OperatingSystem, Platform
from app.db.models import Game, GameBuild
from app.db.session import get_engine, get_sessionmaker
from app.modules.builds.desktop_publish import build_manifest, register_desktop_build
from app.modules.builds.sources import BuildValidationError, open_build_source
from app.modules.builds.web_publish import (
    BuildExistsError,
    S3Uploader,
    ensure_version_available,
    get_or_create_release,
    require_entry,
    upload_files,
)


async def publish_desktop_build(
    *,
    slug: str,
    version: str,
    os: OperatingSystem,
    arch: CpuArch,
    executable: str,
    source_path: Path,
    args: list[str] | None = None,
    working_dir: str = ".",
    activate: bool = True,
) -> GameBuild:
    settings = get_settings()
    signer = get_signer()  # falha cedo se não houver chave
    async with get_sessionmaker()() as session:
        game = await session.scalar(select(Game).where(Game.slug == slug))
        if game is None:
            raise SystemExit(f"game not found: {slug}")
        release = await get_or_create_release(session, game, Platform.DESKTOP, os)
        await ensure_version_available(session, release, version)

        client = get_s3_client()
        ensure_bucket(client, settings.s3_bucket_builds)
        build_id = uuid.uuid4()
        with open_build_source(source_path) as source:
            require_entry(source, executable)
            files = upload_files(
                source,
                uploader=S3Uploader(client, settings.s3_bucket_builds),
                slug=game.slug,
                build_id=build_id,
            )
        manifest = build_manifest(
            game_id=game.id,
            build_id=build_id,
            version=version,
            os=os,
            arch=arch,
            executable=executable,
            args=args or [],
            working_dir=working_dir,
            files=files,
            min_launcher_version=settings.min_launcher_version,
        )
        build = await register_desktop_build(
            session,
            settings,
            signer,
            release=release,
            game=game,
            build_id=build_id,
            version=version,
            arch=arch,
            manifest=manifest,
            activate=activate,
        )
        await session.commit()
        return build


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("source", type=Path, help="zip ou diretório da build")
    parser.add_argument("--game", required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--os", required=True, choices=["windows", "linux", "macos"])
    parser.add_argument("--arch", default="x86_64", choices=[a.value for a in CpuArch])
    parser.add_argument("--exe", required=True, help="caminho relativo do executável")
    parser.add_argument(
        "--arg",
        action="append",
        default=[],
        help="argumento do jogo, repetível (usar --arg=--valor)",
    )
    parser.add_argument("--workdir", default=".")
    parser.add_argument("--no-activate", action="store_true")
    args = parser.parse_args()

    async def run() -> None:
        try:
            build = await publish_desktop_build(
                slug=args.game,
                version=args.version,
                os=OperatingSystem(args.os),
                arch=CpuArch(args.arch),
                executable=args.exe,
                source_path=args.source,
                args=args.arg,
                working_dir=args.workdir,
                activate=not args.no_activate,
            )
        except (BuildValidationError, SigningKeyMissingError) as exc:
            sys.exit(f"error: {exc}")
        except BuildExistsError:
            sys.exit(f"version {args.version} already exists for {args.game} ({args.os})")
        finally:
            await get_engine().dispose()
        print(f"published {args.game} {build.version} {args.os}/{args.arch} id={build.id}")

    asyncio.run(run())


if __name__ == "__main__":
    main()
