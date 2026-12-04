"""Builds Desktop: manifesto v1 (packages/core/src/manifest.ts), assinatura e registo.

Os ficheiros vão para o bucket PRIVADO (anhara-builds); o launcher descarrega-os por
URLs pré-assinados de curta duração, depois de verificar o manifesto assinado.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.paths import is_safe_relative_path
from app.core.signing import ManifestSigner
from app.db.enums import (
    BuildChannel,
    CpuArch,
    OperatingSystem,
    ReleaseStatus,
    ReviewStatus,
    ScanStatus,
)
from app.db.models import Game, GameBuild, PlatformRelease
from app.modules.builds.sources import BuildValidationError
from app.modules.builds.web_publish import PublishedFile

DESKTOP_OS = {OperatingSystem.WINDOWS, OperatingSystem.LINUX, OperatingSystem.MACOS}
MANIFEST_SCHEMA_VERSION = 1


def build_manifest(
    *,
    game_id: uuid.UUID,
    build_id: uuid.UUID,
    version: str,
    os: OperatingSystem,
    arch: CpuArch,
    executable: str,
    args: list[str],
    working_dir: str,
    files: list[PublishedFile],
    min_launcher_version: str,
    created_at: datetime | None = None,
) -> dict[str, Any]:
    if os not in DESKTOP_OS:
        raise BuildValidationError(f"not a desktop OS: {os}")
    if not is_safe_relative_path(executable):
        raise BuildValidationError(f"unsafe executable path: {executable!r}")
    if working_dir != "." and not is_safe_relative_path(working_dir):
        raise BuildValidationError(f"unsafe working dir: {working_dir!r}")
    if executable not in {f.path for f in files}:
        raise BuildValidationError(f"executable {executable!r} not found in build")

    manifest_files: list[dict[str, Any]] = []
    for f in sorted(files, key=lambda f: f.path):
        item: dict[str, Any] = {"path": f.path, "size": f.size, "sha256": f.sha256}
        if f.executable or f.path == executable:
            item["executable"] = True
        manifest_files.append(item)

    stamp = (created_at or datetime.now(UTC)).astimezone(UTC).replace(microsecond=0)
    return {
        "schema": MANIFEST_SCHEMA_VERSION,
        "game_id": str(game_id),
        "build_id": str(build_id),
        "version": version,
        "os": os.value,
        "arch": arch.value,
        "entry": {"executable": executable, "args": args, "working_dir": working_dir},
        "files": manifest_files,
        "total_size": sum(f.size for f in files),
        "min_launcher_version": min_launcher_version,
        "created_at": stamp.isoformat().replace("+00:00", "Z"),
    }


async def register_desktop_build(
    session: AsyncSession,
    settings: Settings,
    signer: ManifestSigner,
    *,
    release: PlatformRelease,
    game: Game,
    build_id: uuid.UUID,
    version: str,
    arch: CpuArch,
    manifest: dict[str, Any],
    activate: bool,
    uploaded_by: uuid.UUID | None = None,
    # CLI de admin: aprovada. Uploads de criadores: pendente de revisão.
    review_status: ReviewStatus = ReviewStatus.APPROVED,
    scan_status: ScanStatus = ScanStatus.PENDING,
    channel: BuildChannel = BuildChannel.STABLE,
) -> GameBuild:
    signed = signer.sign(manifest)
    build = GameBuild(
        id=build_id,
        release_id=release.id,
        version=version,
        channel=channel,
        arch=arch,
        storage_prefix=f"s3://{settings.s3_bucket_builds}/{game.slug}/{build_id}/",
        entry_path=manifest["entry"]["executable"],
        total_size=manifest["total_size"],
        file_count=len(manifest["files"]),
        manifest=manifest,
        manifest_sig=signed.sig,
        sig_key_id=signed.key_id,
        review_status=review_status,
        scan_status=scan_status,
        uploaded_by=uploaded_by,
        published_at=datetime.now(UTC) if review_status == ReviewStatus.APPROVED else None,
    )
    session.add(build)
    await session.flush()
    if activate:
        if channel == BuildChannel.BETA:
            release.beta_build_id = build.id
        else:
            release.current_build_id = build.id
        release.status = ReleaseStatus.ACTIVE
    return build
