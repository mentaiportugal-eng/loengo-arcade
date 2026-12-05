"""Publica uma build Web (zip ou diretório) para um jogo existente.

Uso:
  uv run python -m scripts.publish_web_build --game kianda-catch --version 1.0.0 ./build.zip
"""

import argparse
import asyncio
import sys
import uuid
from pathlib import Path

from sqlalchemy import select

from app.core.config import get_settings
from app.core.storage import ensure_bucket, get_s3_client
from app.db.models import Game, GameBuild
from app.db.session import get_engine, get_sessionmaker
from app.modules.builds.sources import BuildValidationError, open_build_source
from app.modules.builds.web_publish import (
    BuildExistsError,
    S3Uploader,
    ensure_version_available,
    get_or_create_web_release,
    register_web_build,
    upload_web_build,
)


async def publish_web_build(
    *,
    slug: str,
    version: str,
    source_path: Path,
    entry_path: str = "index.html",
    activate: bool = True,
    requires_cross_origin_isolation: bool = False,
) -> GameBuild:
    settings = get_settings()
    async with get_sessionmaker()() as session:
        game = await session.scalar(select(Game).where(Game.slug == slug))
        if game is None:
            raise SystemExit(f"game not found: {slug}")
        release = await get_or_create_web_release(session, game)
        await ensure_version_available(session, release, version)

        client = get_s3_client()
        # Jogos pagos: a build fica no bucket privado (servida só com URL assinado).
        bucket = settings.s3_bucket_builds if game.is_paid else settings.s3_bucket_play
        ensure_bucket(client, bucket)
        build_id = uuid.uuid4()
        # Upload primeiro, registo depois: a BD nunca aponta para ficheiros inexistentes.
        with open_build_source(source_path) as source:
            files = upload_web_build(
                source,
                uploader=S3Uploader(client, bucket),
                slug=game.slug,
                build_id=build_id,
                entry_path=entry_path,
            )
        build = await register_web_build(
            session,
            settings,
            release=release,
            game=game,
            build_id=build_id,
            version=version,
            entry_path=entry_path,
            files=files,
            activate=activate,
            requires_cross_origin_isolation=requires_cross_origin_isolation,
            bucket=bucket,
        )
        await session.commit()
        return build


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("source", type=Path, help="zip ou diretório da build")
    parser.add_argument("--game", required=True, help="slug do jogo")
    parser.add_argument("--version", required=True)
    parser.add_argument("--entry", default="index.html")
    parser.add_argument("--no-activate", action="store_true", help="não tornar a build ativa")
    parser.add_argument("--coi", action="store_true", help="requer cross-origin isolation")
    args = parser.parse_args()

    async def run() -> None:
        try:
            build = await publish_web_build(
                slug=args.game,
                version=args.version,
                source_path=args.source,
                entry_path=args.entry,
                activate=not args.no_activate,
                requires_cross_origin_isolation=args.coi,
            )
        except BuildValidationError as exc:
            sys.exit(f"invalid build: {exc}")
        except BuildExistsError:
            sys.exit(f"version {args.version} already exists for {args.game}")
        finally:
            await get_engine().dispose()
        print(f"published {args.game} {build.version} ({build.file_count} files) id={build.id}")

    asyncio.run(run())


if __name__ == "__main__":
    main()
