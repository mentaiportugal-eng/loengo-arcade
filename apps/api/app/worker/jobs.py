"""Processamento de uploads de builds (corre no worker, fora da API).

Fila = tabela build_uploads. Um worker reclama um upload com
SELECT … FOR UPDATE SKIP LOCKED (vários workers em paralelo sem duplicar trabalho);
jobs "processing" de um worker que morreu são reclamados de novo após o timeout.

Pipeline: download do zip → tamanho → antivírus → validação do zip → publicação da
build (web: bucket público; desktop: bucket privado + manifesto assinado) como
"pendente de revisão" → apaga o upload bruto.
"""

import asyncio
import logging
import os
import tempfile
import uuid
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.audit import record
from app.core.config import Settings
from app.core.object_store import ObjectStore, StoreUploader
from app.core.scanner import Scanner
from app.core.signing import ManifestSigner
from app.db.enums import BuildChannel, CpuArch, Platform, ReviewStatus, ScanStatus, UploadStatus
from app.db.models import BuildUpload, Game, PlatformRelease
from app.modules.builds.desktop_publish import build_manifest, register_desktop_build
from app.modules.builds.sources import BuildValidationError, ZipBuildSource
from app.modules.builds.web_publish import (
    BuildExistsError,
    ensure_version_available,
    register_web_build,
    require_entry,
    upload_files,
)

log = logging.getLogger("anhara.worker")


class RejectUpload(Exception):
    """A build é inválida: rejeitar sem novas tentativas."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"{code}: {detail}")
        self.code, self.detail = code, detail


@dataclass(frozen=True, slots=True)
class WorkerDeps:
    settings: Settings
    sessionmaker: async_sessionmaker[AsyncSession]
    store: ObjectStore
    scanner: Scanner | None
    signer: ManifestSigner | None


async def claim_next(deps: WorkerDeps) -> uuid.UUID | None:
    stale = datetime.now(UTC) - timedelta(seconds=deps.settings.worker_job_timeout_s)
    async with deps.sessionmaker() as session:
        row = (
            await session.execute(
                text(
                    """
                    UPDATE build_uploads
                       SET status = 'processing', locked_at = now(),
                           attempts = attempts + 1, updated_at = now()
                     WHERE id = (
                           SELECT id FROM build_uploads
                            WHERE status = 'uploaded'
                               OR (status = 'processing' AND locked_at < :stale)
                            ORDER BY created_at
                            FOR UPDATE SKIP LOCKED
                            LIMIT 1)
                 RETURNING id
                    """
                ),
                {"stale": stale},
            )
        ).first()
        await session.commit()
        return row[0] if row else None


async def process_upload(deps: WorkerDeps, upload_id: uuid.UUID) -> UploadStatus:
    settings = deps.settings
    async with deps.sessionmaker() as session:
        upload = await session.get(BuildUpload, upload_id, with_for_update=True)
        if upload is None or upload.status != UploadStatus.PROCESSING:
            return upload.status if upload else UploadStatus.FAILED
        release = await session.get(PlatformRelease, upload.release_id)
        game = await session.get(Game, release.game_id) if release else None
        if release is None or game is None:
            upload.status, upload.error = UploadStatus.FAILED, "release_missing"
            await session.commit()
            return upload.status

        try:
            build_id = await _publish(deps, session, upload, release, game)
        except RejectUpload as rejected:
            log.info("upload %s rejected: %s", upload.id, rejected)
            upload.status = UploadStatus.REJECTED
            upload.error, upload.detail = rejected.code, rejected.detail[:2000]
            record(
                session,
                "upload.rejected",
                target_type="upload",
                target_id=upload.id,
                code=rejected.code,
                detail=rejected.detail[:500],
            )
            await session.commit()
            await _delete_raw(deps, upload)
            return upload.status
        except Exception as exc:
            log.exception("upload %s failed (attempt %d)", upload.id, upload.attempts)
            await session.rollback()
            upload = await session.get(BuildUpload, upload_id, with_for_update=True)
            assert upload is not None
            final = upload.attempts >= settings.worker_max_attempts
            upload.status = UploadStatus.FAILED if final else UploadStatus.UPLOADED
            upload.error, upload.detail = "internal_error", str(exc)[:2000]
            upload.locked_at = None
            await session.commit()
            return upload.status

        upload.status = UploadStatus.READY
        upload.build_id = build_id
        upload.error = upload.detail = None
        upload.locked_at = None
        record(
            session,
            "upload.ready",
            target_type="upload",
            target_id=upload.id,
            build_id=str(build_id),
        )
        await session.commit()
        log.info("upload %s ready as build %s", upload.id, build_id)
    await _delete_raw(deps, upload)
    return UploadStatus.READY


async def _publish(
    deps: WorkerDeps,
    session: AsyncSession,
    upload: BuildUpload,
    release: PlatformRelease,
    game: Game,
) -> uuid.UUID:
    settings, store = deps.settings, deps.store
    with tempfile.TemporaryFile() as raw:
        await asyncio.to_thread(store.download, settings.s3_bucket_uploads, upload.object_key, raw)
        # Não usar tell() logo após o download: o boto3 escreve ficheiros grandes em partes
        # paralelas (seek + write), e a posição final é a da última parte escrita.
        size = raw.seek(0, os.SEEK_END)
        if size != upload.declared_size:
            raise RejectUpload("size_mismatch", f"expected {upload.declared_size}, got {size}")

        scan_status = ScanStatus.PENDING
        if deps.scanner is not None:
            raw.seek(0)
            result = await asyncio.to_thread(deps.scanner.scan, raw)
            if not result.clean:
                raise RejectUpload("malware_detected", result.signature or "unknown")
            scan_status = ScanStatus.CLEAN

        raw.seek(0)
        if not zipfile.is_zipfile(raw):
            raise RejectUpload("invalid_build", "the upload is not a zip file")
        raw.seek(0)
        try:
            with zipfile.ZipFile(raw) as zf:
                source = ZipBuildSource(zf)
                try:
                    await ensure_version_available(session, release, upload.version)
                except BuildExistsError:
                    raise RejectUpload("version_exists", upload.version) from None

                build_id = uuid.uuid4()
                params = upload.params
                if release.platform == Platform.WEB:
                    entry = str(params.get("entry_path", "index.html"))
                    require_entry(source, entry)
                    files = await asyncio.to_thread(
                        upload_files,
                        source,
                        # Privado até à aprovação: só a revisão torna a build pública.
                        uploader=StoreUploader(store, settings.s3_bucket_builds),
                        slug=game.slug,
                        build_id=build_id,
                    )
                    build = await register_web_build(
                        session,
                        settings,
                        release=release,
                        game=game,
                        build_id=build_id,
                        version=upload.version,
                        entry_path=entry,
                        files=files,
                        activate=False,
                        requires_cross_origin_isolation=bool(
                            params.get("requires_cross_origin_isolation", False)
                        ),
                        uploaded_by=upload.uploaded_by,
                        review_status=ReviewStatus.PENDING,
                        scan_status=scan_status,
                        bucket=settings.s3_bucket_builds,
                    )
                elif release.platform == Platform.DESKTOP:
                    if deps.signer is None:
                        raise RuntimeError("manifest signing key is not configured")
                    executable = str(params["executable"])
                    require_entry(source, executable)
                    files = await asyncio.to_thread(
                        upload_files,
                        source,
                        uploader=StoreUploader(store, settings.s3_bucket_builds),
                        slug=game.slug,
                        build_id=build_id,
                    )
                    arch = CpuArch(params.get("arch", CpuArch.X86_64))
                    manifest = build_manifest(
                        game_id=game.id,
                        build_id=build_id,
                        version=upload.version,
                        os=release.os,
                        arch=arch,
                        executable=executable,
                        args=[str(a) for a in params.get("args", [])],
                        working_dir=str(params.get("working_dir", ".")),
                        files=files,
                        min_launcher_version=settings.min_launcher_version,
                    )
                    build = await register_desktop_build(
                        session,
                        settings,
                        deps.signer,
                        release=release,
                        game=game,
                        build_id=build_id,
                        version=upload.version,
                        arch=arch,
                        manifest=manifest,
                        activate=False,
                        uploaded_by=upload.uploaded_by,
                        review_status=ReviewStatus.PENDING,
                        scan_status=scan_status,
                        channel=BuildChannel(params.get("channel", BuildChannel.STABLE)),
                    )
                else:
                    raise RejectUpload("invalid_release", "mobile releases have no builds")
        except BuildValidationError as exc:
            raise RejectUpload("invalid_build", str(exc)) from None
        except zipfile.BadZipFile as exc:
            raise RejectUpload("invalid_build", f"corrupted zip: {exc}") from None
        return build.id


async def _delete_raw(deps: WorkerDeps, upload: BuildUpload) -> None:
    try:
        await asyncio.to_thread(
            deps.store.delete, deps.settings.s3_bucket_uploads, upload.object_key
        )
    except Exception:
        log.warning("could not delete raw upload %s", upload.object_key, exc_info=True)


async def expire_stale_uploads(deps: WorkerDeps) -> int:
    """Uploads nunca concluídos: aborta o multipart (liberta espaço) e marca expirados."""
    cutoff = datetime.now(UTC) - timedelta(hours=deps.settings.upload_expiry_hours)
    async with deps.sessionmaker() as session:
        stale = (
            await session.scalars(
                select(BuildUpload)
                .where(
                    BuildUpload.status == UploadStatus.PENDING_UPLOAD,
                    BuildUpload.created_at < cutoff,
                )
                .with_for_update(skip_locked=True)
                .limit(100)
            )
        ).all()
        for upload in stale:
            if upload.multipart_upload_id:
                await asyncio.to_thread(
                    deps.store.abort_multipart,
                    deps.settings.s3_bucket_uploads,
                    upload.object_key,
                    upload.multipart_upload_id,
                )
            upload.status = UploadStatus.EXPIRED
            upload.multipart_upload_id = None
        await session.commit()
        return len(stale)
