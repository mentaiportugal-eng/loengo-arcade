"""Publicação de builds Web: upload para o bucket público e registo na BD.

Fase 1: executado por um admin via CLI (scripts/publish_web_build.py).
Fase 3: o mesmo código corre num worker a partir de uploads do portal de criadores,
com scan antivírus antes de review_status=approved.
"""

from __future__ import annotations

import mimetypes
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import IO, TYPE_CHECKING, Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.paths import is_safe_relative_path
from app.db.enums import (
    BuildChannel,
    OperatingSystem,
    Platform,
    ReleaseStatus,
    ReviewStatus,
    ScanStatus,
)
from app.db.models import Game, GameBuild, PlatformRelease
from app.modules.builds.sources import BuildSource, BuildValidationError

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

# Tipos que o mimetypes do sistema nem sempre conhece (motores de jogo web).
_EXTRA_TYPES = {
    ".wasm": "application/wasm",
    ".pck": "application/octet-stream",
    ".data": "application/octet-stream",
    ".mjs": "text/javascript",
    ".js": "text/javascript",
    ".json": "application/json",
    ".webmanifest": "application/manifest+json",
}
# Os caminhos incluem o build_id, por isso o conteúdo nunca muda: cache agressiva.
IMMUTABLE_CACHE = "public, max-age=31536000, immutable"


def content_type_for(path: str) -> str:
    ext = "." + path.rsplit(".", 1)[-1].lower() if "." in path else ""
    return _EXTRA_TYPES.get(ext) or mimetypes.guess_type(path)[0] or "application/octet-stream"


@dataclass(frozen=True, slots=True)
class PublishedFile:
    path: str
    size: int
    sha256: str
    executable: bool = False


class Uploader(Protocol):
    def upload(self, key: str, fileobj: IO[bytes], content_type: str) -> None: ...


class S3Uploader:
    def __init__(self, client: S3Client, bucket: str) -> None:
        self._client = client
        self.bucket = bucket

    def upload(self, key: str, fileobj: IO[bytes], content_type: str) -> None:
        self._client.upload_fileobj(
            fileobj,
            self.bucket,
            key,
            ExtraArgs={"ContentType": content_type, "CacheControl": IMMUTABLE_CACHE},
        )


def require_entry(source: BuildSource, entry_path: str) -> None:
    if not is_safe_relative_path(entry_path):
        raise BuildValidationError(f"unsafe entry path: {entry_path!r}")
    if entry_path not in {e.path for e in source.entries}:
        raise BuildValidationError(f"entry {entry_path!r} not found in build")


def upload_files(
    source: BuildSource, *, uploader: Uploader, slug: str, build_id: uuid.UUID
) -> list[PublishedFile]:
    """Envia todos os ficheiros para <slug>/<build_id>/<path>, calculando SHA-256."""
    published: list[PublishedFile] = []
    for entry in source.entries:
        with source.materialize(entry) as f:
            uploader.upload(f"{slug}/{build_id}/{f.path}", f.fileobj, content_type_for(f.path))
            published.append(PublishedFile(f.path, f.size, f.sha256, f.executable))
    return published


def upload_web_build(
    source: BuildSource, *, uploader: Uploader, slug: str, build_id: uuid.UUID, entry_path: str
) -> list[PublishedFile]:
    require_entry(source, entry_path)
    return upload_files(source, uploader=uploader, slug=slug, build_id=build_id)


class BuildExistsError(Exception):
    pass


async def get_or_create_release(
    session: AsyncSession, game: Game, platform: Platform, os: OperatingSystem
) -> PlatformRelease:
    release = await session.scalar(
        select(PlatformRelease).where(
            PlatformRelease.game_id == game.id,
            PlatformRelease.platform == platform,
            PlatformRelease.os == os,
        )
    )
    if release is None:
        release = PlatformRelease(
            game_id=game.id, platform=platform, os=os, status=ReleaseStatus.ACTIVE
        )
        session.add(release)
        await session.flush()
    return release


async def get_or_create_web_release(session: AsyncSession, game: Game) -> PlatformRelease:
    return await get_or_create_release(session, game, Platform.WEB, OperatingSystem.ANY)


async def ensure_version_available(
    session: AsyncSession, release: PlatformRelease, version: str
) -> None:
    exists = await session.scalar(
        select(GameBuild.id).where(
            GameBuild.release_id == release.id,
            GameBuild.version == version,
            GameBuild.channel == BuildChannel.STABLE,
        )
    )
    if exists is not None:
        raise BuildExistsError(version)


async def register_web_build(
    session: AsyncSession,
    settings: Settings,
    *,
    release: PlatformRelease,
    game: Game,
    build_id: uuid.UUID,
    version: str,
    entry_path: str,
    files: list[PublishedFile],
    activate: bool,
    requires_cross_origin_isolation: bool = False,
    uploaded_by: uuid.UUID | None = None,
    # CLI de admin: aprovada. Uploads de criadores: pendente de revisão.
    review_status: ReviewStatus = ReviewStatus.APPROVED,
    scan_status: ScanStatus = ScanStatus.PENDING,
    # Onde os ficheiros estão: bucket público (aprovada) ou privado (aguarda revisão).
    bucket: str | None = None,
) -> GameBuild:
    now = datetime.now(UTC)
    build = GameBuild(
        id=build_id,
        release_id=release.id,
        version=version,
        channel=BuildChannel.STABLE,
        storage_prefix=f"s3://{bucket or settings.s3_bucket_play}/{game.slug}/{build_id}/",
        entry_path=entry_path,
        total_size=sum(f.size for f in files),
        file_count=len(files),
        # Builds web não são assinadas (correm no browser); guarda-se o inventário para auditoria.
        manifest={"files": [{"path": f.path, "size": f.size, "sha256": f.sha256} for f in files]},
        requires_cross_origin_isolation=requires_cross_origin_isolation,
        review_status=review_status,
        scan_status=scan_status,
        uploaded_by=uploaded_by,
        published_at=now if review_status == ReviewStatus.APPROVED else None,
    )
    session.add(build)
    await session.flush()
    if activate:
        release.current_build_id = build.id
        release.status = ReleaseStatus.ACTIVE
    return build
