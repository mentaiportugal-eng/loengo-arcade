"""Portal de criadores (/v1/dev): estúdios, jogos, releases e uploads de builds.

Fluxo de uma build:
  POST /releases/{id}/uploads   → cria upload multipart no storage privado
  POST /uploads/{id}/parts      → URLs pré-assinados para PUT direto das partes (browser → S3)
  POST /uploads/{id}/complete   → servidor conclui o multipart e põe o job na fila
  worker                        → valida, analisa (antivírus), publica a build "pendente"
  admin                         → aprova/rejeita; o criador (ou o admin) ativa a build
"""

import asyncio
import math
import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.api.deps import AppSettings, CurrentUser, DbSession
from app.core.object_store import ObjectStore, get_object_store
from app.db.enums import (
    GameStatus,
    Platform,
    ReleaseStatus,
    ReviewStatus,
    UploadStatus,
    UserRole,
)
from app.db.models import BuildUpload, Game, GameBuild, PlatformRelease, Studio
from app.modules.creator import service
from app.modules.creator.schemas import (
    DevGameOut,
    DevGameSummary,
    GameCreateIn,
    GameUpdateIn,
    PartsIn,
    PartsOut,
    ReleaseIn,
    ReleaseUpdateIn,
    StudioIn,
    StudioOut,
    UploadCreatedOut,
    UploadCreateIn,
    UploadOut,
)

router = APIRouter(prefix="/v1/dev", tags=["creator"])
Store = Annotated[ObjectStore, Depends(get_object_store)]

MAX_PARTS = 10_000
_ACTIVE_UPLOAD = (UploadStatus.PENDING_UPLOAD, UploadStatus.UPLOADED, UploadStatus.PROCESSING)


# --- Estúdios -----------------------------------------------------------------------


@router.get("/studios", operation_id="listMyStudios")
async def list_studios(user: CurrentUser, session: DbSession) -> list[StudioOut]:
    studios = await session.scalars(
        select(Studio).where(Studio.owner_id == user.id).order_by(Studio.name)
    )
    return [StudioOut.model_validate(s) for s in studios]


@router.post(
    "/studios",
    status_code=status.HTTP_201_CREATED,
    operation_id="createStudio",
    responses={409: {"description": "slug_taken"}},
)
async def create_studio(body: StudioIn, user: CurrentUser, session: DbSession) -> StudioOut:
    studio = Studio(name=body.name, slug=body.slug, owner_id=user.id)
    session.add(studio)
    if user.role == UserRole.PLAYER:
        user.role = UserRole.DEVELOPER
    try:
        await session.commit()
    except IntegrityError:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="slug_taken") from None
    return StudioOut.model_validate(studio)


# --- Jogos ----------------------------------------------------------------------------


@router.get("/games", operation_id="listMyGames")
async def list_games(user: CurrentUser, session: DbSession) -> list[DevGameSummary]:
    games = await session.scalars(
        select(Game)
        .join(Studio, Studio.id == Game.studio_id)
        .where(Studio.owner_id == user.id)
        .options(selectinload(Game.releases))
        .order_by(Game.updated_at.desc())
    )
    return [await service.game_summary(session, g) for g in games]


@router.post(
    "/games",
    status_code=status.HTTP_201_CREATED,
    operation_id="createGame",
    responses={404: {"description": "studio_not_found"}, 409: {"description": "slug_taken"}},
)
async def create_game(
    body: GameCreateIn, user: CurrentUser, session: DbSession, settings: AppSettings
) -> DevGameOut:
    studio = await session.get(Studio, body.studio_id)
    if studio is None or studio.owner_id != user.id:
        raise service.not_found("studio")
    game = Game(
        studio_id=studio.id,
        slug=body.slug,
        title=body.title,
        short_description=body.short_description,
        description=body.description,
        genres=body.genres,
        tags=body.tags,
        status=GameStatus.DRAFT,
    )
    session.add(game)
    try:
        await session.commit()
    except IntegrityError:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="slug_taken") from None
    return await service.game_detail(
        session, settings, await service.owned_game(session, user, game.id)
    )


@router.get("/games/{game_id}", operation_id="getMyGame")
async def get_game(
    game_id: uuid.UUID, user: CurrentUser, session: DbSession, settings: AppSettings
) -> DevGameOut:
    return await service.game_detail(
        session, settings, await service.owned_game(session, user, game_id)
    )


@router.patch(
    "/games/{game_id}",
    operation_id="updateMyGame",
    responses={409: {"description": "game_not_editable"}},
)
async def update_game(
    game_id: uuid.UUID,
    body: GameUpdateIn,
    user: CurrentUser,
    session: DbSession,
    settings: AppSettings,
) -> DevGameOut:
    game = await service.owned_game(session, user, game_id)
    service.require_draft(game)
    for field, value in body.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(game, field, value)
    await session.commit()
    return await service.game_detail(
        session, settings, await service.owned_game(session, user, game_id)
    )


@router.post(
    "/games/{game_id}/submit",
    operation_id="submitGameForReview",
    responses={409: {"description": "game_not_editable | no_releases"}},
)
async def submit_game(
    game_id: uuid.UUID, user: CurrentUser, session: DbSession, settings: AppSettings
) -> DevGameOut:
    game = await service.owned_game(session, user, game_id)
    service.require_draft(game)
    if not any(r.status == ReleaseStatus.ACTIVE for r in game.releases):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="no_releases")
    game.status = GameStatus.IN_REVIEW
    game.review_note = None
    await session.commit()
    return await service.game_detail(
        session, settings, await service.owned_game(session, user, game_id)
    )


# --- Releases -----------------------------------------------------------------------


@router.post(
    "/games/{game_id}/releases",
    status_code=status.HTTP_201_CREATED,
    operation_id="createRelease",
    responses={409: {"description": "game_not_editable | release_exists"}},
)
async def create_release(
    game_id: uuid.UUID,
    body: ReleaseIn,
    user: CurrentUser,
    session: DbSession,
    settings: AppSettings,
) -> DevGameOut:
    game = await service.owned_game(session, user, game_id)
    service.require_draft(game)
    session.add(
        PlatformRelease(
            game_id=game.id,
            platform=body.platform,
            os=body.os,
            store_url=body.store_url,
            package_id=body.package_id,
            app_store_id=body.app_store_id,
            min_requirements=body.min_requirements,
            status=ReleaseStatus.ACTIVE,
        )
    )
    try:
        await session.commit()
    except IntegrityError:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="release_exists") from None
    return await service.game_detail(
        session, settings, await service.owned_game(session, user, game_id)
    )


@router.patch(
    "/releases/{release_id}",
    operation_id="updateRelease",
    responses={409: {"description": "game_not_editable"}},
)
async def update_release(
    release_id: uuid.UUID,
    body: ReleaseUpdateIn,
    user: CurrentUser,
    session: DbSession,
    settings: AppSettings,
) -> DevGameOut:
    release, game = await service.owned_release(session, user, release_id)
    service.require_draft(game)
    if body.store_url is not None:
        if release.platform != Platform.MOBILE:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, detail="not_a_mobile_release"
            )
        release.store_url = body.store_url
    if body.min_requirements is not None:
        release.min_requirements = body.min_requirements
    if body.status is not None:
        release.status = body.status
    await session.commit()
    return await service.game_detail(
        session, settings, await service.owned_game(session, user, game.id)
    )


# --- Uploads de builds ----------------------------------------------------------------


@router.post(
    "/releases/{release_id}/uploads",
    status_code=status.HTTP_201_CREATED,
    operation_id="createUpload",
    responses={
        409: {"description": "version_exists"},
        413: {"description": "upload_too_large"},
        422: {"description": "no_builds_for_mobile | executable_required"},
    },
)
async def create_upload(
    release_id: uuid.UUID,
    body: UploadCreateIn,
    user: CurrentUser,
    session: DbSession,
    settings: AppSettings,
    store: Store,
) -> UploadCreatedOut:
    release, _game = await service.owned_release(session, user, release_id)
    if release.platform == Platform.MOBILE:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="no_builds_for_mobile")
    if body.size > settings.max_upload_bytes:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, detail="upload_too_large")

    params: dict[str, Any]
    if release.platform == Platform.DESKTOP:
        if not body.executable:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="executable_required")
        params = {
            "executable": body.executable,
            "args": body.args,
            "working_dir": body.working_dir,
            "arch": body.arch.value,
        }
    else:
        params = {
            "entry_path": body.entry_path,
            "requires_cross_origin_isolation": body.requires_cross_origin_isolation,
        }

    taken = await session.scalar(
        select(func.count())
        .select_from(GameBuild)
        .where(GameBuild.release_id == release.id, GameBuild.version == body.version)
    ) or await session.scalar(
        select(func.count())
        .select_from(BuildUpload)
        .where(
            BuildUpload.release_id == release.id,
            BuildUpload.version == body.version,
            BuildUpload.status.in_(_ACTIVE_UPLOAD),
        )
    )
    if taken:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="version_exists")

    part_size = max(settings.upload_part_size, math.ceil(body.size / MAX_PARTS))
    upload_id = uuid.uuid4()
    key = f"{release.id}/{upload_id}.zip"
    multipart_id = await asyncio.to_thread(store.create_multipart, settings.s3_bucket_uploads, key)
    upload = BuildUpload(
        id=upload_id,
        release_id=release.id,
        uploaded_by=user.id,
        version=body.version,
        params=params,
        object_key=key,
        declared_size=body.size,
        part_size=part_size,
        multipart_upload_id=multipart_id,
    )
    session.add(upload)
    await session.commit()
    await session.refresh(upload)
    return UploadCreatedOut(
        upload=UploadOut.model_validate(upload),
        part_size=part_size,
        part_count=math.ceil(body.size / part_size),
    )


@router.post(
    "/uploads/{upload_id}/parts",
    operation_id="getUploadPartUrls",
    responses={409: {"description": "upload_not_pending"}, 422: {"description": "invalid_part"}},
)
async def get_part_urls(
    upload_id: uuid.UUID,
    body: PartsIn,
    user: CurrentUser,
    session: DbSession,
    settings: AppSettings,
    store: Store,
) -> PartsOut:
    upload = await service.owned_upload(session, user, upload_id)
    if upload.status != UploadStatus.PENDING_UPLOAD or not upload.multipart_upload_id:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="upload_not_pending")
    part_count = math.ceil(upload.declared_size / upload.part_size)
    if any(n > part_count for n in body.part_numbers):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="invalid_part")
    urls = {
        str(n): store.presign_part(
            settings.s3_bucket_uploads,
            upload.object_key,
            upload.multipart_upload_id,
            n,
            settings.upload_url_ttl_s,
        )
        for n in sorted(set(body.part_numbers))
    }
    return PartsOut(urls=urls, expires_in=settings.upload_url_ttl_s)


@router.post(
    "/uploads/{upload_id}/complete",
    operation_id="completeUpload",
    responses={409: {"description": "upload_not_pending"}},
)
async def complete_upload(
    upload_id: uuid.UUID,
    user: CurrentUser,
    session: DbSession,
    settings: AppSettings,
    store: Store,
) -> UploadOut:
    upload = await service.owned_upload(session, user, upload_id)
    if upload.status != UploadStatus.PENDING_UPLOAD or not upload.multipart_upload_id:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="upload_not_pending")

    expected_parts = math.ceil(upload.declared_size / upload.part_size)
    parts, size = await asyncio.to_thread(
        store.complete_multipart,
        settings.s3_bucket_uploads,
        upload.object_key,
        upload.multipart_upload_id,
    )
    if parts != expected_parts or size != upload.declared_size:
        # O cliente enviou algo diferente do que declarou: rejeita e apaga.
        upload.status = UploadStatus.REJECTED
        upload.error = "size_mismatch"
        upload.detail = (
            f"expected {upload.declared_size} bytes in {expected_parts} parts, "
            f"got {size} in {parts}"
        )
        if parts:
            await asyncio.to_thread(store.delete, settings.s3_bucket_uploads, upload.object_key)
        else:
            await asyncio.to_thread(
                store.abort_multipart,
                settings.s3_bucket_uploads,
                upload.object_key,
                upload.multipart_upload_id,
            )
    else:
        upload.status = UploadStatus.UPLOADED  # entra na fila do worker
    upload.multipart_upload_id = None
    upload.updated_at = datetime.now(UTC)
    await session.commit()
    return UploadOut.model_validate(upload)


@router.get("/uploads/{upload_id}", operation_id="getUpload")
async def get_upload(upload_id: uuid.UUID, user: CurrentUser, session: DbSession) -> UploadOut:
    return UploadOut.model_validate(
        await service.owned_upload(session, user, upload_id, lock=False)
    )


@router.post(
    "/builds/{build_id}/activate",
    operation_id="activateBuild",
    responses={409: {"description": "build_not_approved"}},
)
async def activate_build(
    build_id: uuid.UUID, user: CurrentUser, session: DbSession, settings: AppSettings
) -> DevGameOut:
    build = await session.get(GameBuild, build_id)
    if build is None:
        raise service.not_found("build")
    release, game = await service.owned_release(session, user, build.release_id)
    if build.review_status != ReviewStatus.APPROVED:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="build_not_approved")
    release.current_build_id = build.id
    await session.commit()
    return await service.game_detail(
        session, settings, await service.owned_game(session, user, game.id)
    )
