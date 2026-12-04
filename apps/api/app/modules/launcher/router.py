"""Endpoints usados pelo launcher Desktop para instalar/atualizar jogos.

Acesso: utilizador autenticado E com o jogo na biblioteca (base para jogos pagos).
O manifesto é servido assinado; os ficheiros só por URLs pré-assinados de curta duração
e apenas para caminhos que constam do manifesto.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import AppSettings, CurrentUser, DbSession
from app.core.signing import envelope
from app.core.storage import get_presign_client
from app.db.enums import BuildChannel, GameStatus, Platform, ReleaseStatus
from app.db.models import Game, GameBuild, LibraryEntry, PlatformRelease, User
from app.modules.builds.channels import ChannelPick, installable, pick_build

router = APIRouter(prefix="/v1", tags=["launcher"])

MAX_URLS_PER_REQUEST = 500


class SignedManifestOut(BaseModel):
    """Ver packages/core/src/manifest.ts (SignedManifestSchema)."""

    manifest: str
    sig: str
    key_id: str
    # Sem campos extra: launchers já instalados validam este envelope em modo estrito.
    # O canal da build obtém-se em GET /releases/{id}/target.


class ReleaseTargetOut(BaseModel):
    """Build que ESTE jogador deve ter instalada (considera o opt-in beta)."""

    build_id: uuid.UUID
    version: str
    channel: BuildChannel
    download_size: int


class DownloadUrlsIn(BaseModel):
    paths: Annotated[list[Annotated[str, Field(max_length=512)]], Field(min_length=1)]


class DownloadUrlsOut(BaseModel):
    urls: dict[str, str]
    expires_in: int


async def _require_library(session: DbSession, user: User, game_id: uuid.UUID) -> LibraryEntry:
    entry = await session.scalar(
        select(LibraryEntry).where(LibraryEntry.user_id == user.id, LibraryEntry.game_id == game_id)
    )
    if entry is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="not_in_library")
    return entry


async def _target(session: DbSession, user: User, release_id: uuid.UUID) -> ChannelPick:
    row = (
        await session.execute(
            select(PlatformRelease, Game)
            .join(Game, Game.id == PlatformRelease.game_id)
            .where(
                PlatformRelease.id == release_id,
                PlatformRelease.platform == Platform.DESKTOP,
                PlatformRelease.status == ReleaseStatus.ACTIVE,
                Game.status == GameStatus.PUBLISHED,
            )
        )
    ).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="release_not_found")
    release, game = row
    entry = await _require_library(session, user, game.id)

    async def load(build_id: uuid.UUID | None) -> GameBuild | None:
        return await session.get(GameBuild, build_id) if build_id else None

    pick = pick_build(
        await load(release.current_build_id),
        await load(release.beta_build_id),
        beta_opt_in=entry.beta_opt_in,
    )
    if pick is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="no_installable_build")
    return pick


@router.get(
    "/releases/{release_id}/target",
    operation_id="getReleaseTarget",
    responses={
        403: {"description": "not_in_library"},
        404: {"description": "release_not_found | no_installable_build"},
    },
)
async def get_release_target(
    release_id: uuid.UUID, user: CurrentUser, session: DbSession
) -> ReleaseTargetOut:
    pick = await _target(session, user, release_id)
    return ReleaseTargetOut(
        build_id=pick.build.id,
        version=pick.build.version,
        channel=pick.channel,
        download_size=pick.build.total_size,
    )


@router.get(
    "/releases/{release_id}/manifest",
    operation_id="getReleaseManifest",
    responses={
        403: {"description": "not_in_library"},
        404: {"description": "release_not_found | no_installable_build"},
    },
)
async def get_release_manifest(
    release_id: uuid.UUID, user: CurrentUser, session: DbSession
) -> SignedManifestOut:
    pick = await _target(session, user, release_id)
    build = pick.build
    assert build.manifest is not None and build.manifest_sig and build.sig_key_id
    signed = envelope(build.manifest, build.manifest_sig, build.sig_key_id)
    return SignedManifestOut(manifest=signed.manifest, sig=signed.sig, key_id=signed.key_id)


@router.post(
    "/builds/{build_id}/download-urls",
    operation_id="getBuildDownloadUrls",
    responses={
        403: {"description": "not_in_library"},
        404: {"description": "build_not_found"},
        422: {"description": "unknown_path | too_many_paths"},
    },
)
async def get_download_urls(
    build_id: uuid.UUID,
    body: DownloadUrlsIn,
    user: CurrentUser,
    session: DbSession,
    settings: AppSettings,
) -> DownloadUrlsOut:
    if len(body.paths) > MAX_URLS_PER_REQUEST:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="too_many_paths")

    row = (
        await session.execute(
            select(GameBuild, Game)
            .join(PlatformRelease, PlatformRelease.id == GameBuild.release_id)
            .join(Game, Game.id == PlatformRelease.game_id)
            .where(
                GameBuild.id == build_id,
                PlatformRelease.platform == Platform.DESKTOP,
                Game.status == GameStatus.PUBLISHED,
            )
        )
    ).first()
    if row is None or not installable(row[0]):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="build_not_found")
    build, game = row
    await _require_library(session, user, game.id)

    assert build.manifest is not None
    known = {f["path"] for f in build.manifest["files"]}
    unknown = [p for p in body.paths if p not in known]
    if unknown:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="unknown_path")

    client = get_presign_client()
    urls = {
        path: client.generate_presigned_url(
            "get_object",
            Params={"Bucket": settings.s3_bucket_builds, "Key": f"{game.slug}/{build.id}/{path}"},
            ExpiresIn=settings.download_url_ttl_s,
        )
        for path in dict.fromkeys(body.paths)
    }
    return DownloadUrlsOut(urls=urls, expires_in=settings.download_url_ttl_s)
