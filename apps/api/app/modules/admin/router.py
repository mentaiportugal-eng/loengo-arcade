"""Revisão de conteúdo (/v1/admin): jogos submetidos e builds analisadas pelo worker."""

import asyncio
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import AppSettings, CurrentUser, DbSession
from app.core.audit import record
from app.core.object_store import ObjectStore, get_object_store
from app.core.preview import split_storage_prefix
from app.db.enums import GameStatus, Platform, ReviewStatus, ScanStatus, UserRole
from app.db.models import AuditEvent, Game, GameBuild, PlatformRelease, Studio, User
from app.modules.builds.channels import activate
from app.modules.creator.schemas import (
    ReviewBuildItem,
    ReviewGameItem,
    ReviewIn,
    ReviewQueueOut,
    StudioOut,
)
from app.modules.creator.service import build_out, platforms_of


async def require_admin(user: CurrentUser) -> User:
    if user.role != UserRole.ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="admin_only")
    return user


Admin = Annotated[User, Depends(require_admin)]
router = APIRouter(prefix="/v1/admin", tags=["admin"])


@router.get("/review", operation_id="getReviewQueue")
async def review_queue(_admin: Admin, session: DbSession, settings: AppSettings) -> ReviewQueueOut:
    games = (
        await session.execute(
            select(Game, Studio, User)
            .join(Studio, Studio.id == Game.studio_id)
            .join(User, User.id == Studio.owner_id)
            .where(Game.status == GameStatus.IN_REVIEW)
            .options(selectinload(Game.releases))
            .order_by(Game.updated_at)
        )
    ).all()
    builds = (
        await session.execute(
            select(GameBuild, PlatformRelease, Game)
            .join(PlatformRelease, PlatformRelease.id == GameBuild.release_id)
            .join(Game, Game.id == PlatformRelease.game_id)
            .where(
                GameBuild.review_status == ReviewStatus.PENDING,
                GameBuild.scan_status != ScanStatus.INFECTED,
            )
            .order_by(GameBuild.created_at)
        )
    ).all()
    return ReviewQueueOut(
        games=[
            ReviewGameItem(
                id=g.id,
                slug=g.slug,
                title=g.title,
                studio=StudioOut.model_validate(s),
                owner_email=u.email,
                platforms=platforms_of(g),
                updated_at=g.updated_at,
            )
            for g, s, u in games
        ],
        builds=[
            ReviewBuildItem(
                game_id=g.id,
                game_slug=g.slug,
                game_title=g.title,
                platform=r.platform,
                os=r.os,
                build=build_out(settings, g, r, b),
            )
            for b, r, g in builds
        ],
    )


@router.post(
    "/games/{game_id}/review",
    operation_id="reviewGame",
    responses={404: {"description": "game_not_found"}, 409: {"description": "not_in_review"}},
)
async def review_game(
    game_id: uuid.UUID, body: ReviewIn, admin: Admin, session: DbSession, request: Request
) -> ReviewGameItem:
    row = (
        await session.execute(
            select(Game, Studio, User)
            .join(Studio, Studio.id == Game.studio_id)
            .join(User, User.id == Studio.owner_id)
            .where(Game.id == game_id)
            .options(selectinload(Game.releases))
            .with_for_update(of=Game)
        )
    ).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="game_not_found")
    game, studio, owner = row
    if game.status != GameStatus.IN_REVIEW:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="not_in_review")
    if body.decision == "approve":
        game.status = GameStatus.PUBLISHED
        game.published_at = game.published_at or datetime.now(UTC)
    else:
        game.status = GameStatus.DRAFT
    game.review_note = body.note
    record(
        session,
        f"game.{body.decision}",
        target_type="game",
        target_id=game.id,
        actor_id=admin.id,
        request=request,
        note=body.note,
    )
    await session.commit()
    await session.refresh(game)  # updated_at é gerado pela BD
    return ReviewGameItem(
        id=game.id,
        slug=game.slug,
        title=game.title,
        studio=StudioOut.model_validate(studio),
        owner_email=owner.email,
        platforms=platforms_of(game),
        updated_at=game.updated_at,
    )


@router.post(
    "/builds/{build_id}/review",
    operation_id="reviewBuild",
    responses={
        404: {"description": "build_not_found"},
        409: {"description": "not_pending_review | build_infected"},
    },
)
async def review_build(
    build_id: uuid.UUID,
    body: ReviewIn,
    admin: Admin,
    session: DbSession,
    settings: AppSettings,
    request: Request,
    store: Annotated[ObjectStore, Depends(get_object_store)],
) -> ReviewBuildItem:
    row = (
        await session.execute(
            select(GameBuild, PlatformRelease, Game)
            .join(PlatformRelease, PlatformRelease.id == GameBuild.release_id)
            .join(Game, Game.id == PlatformRelease.game_id)
            .where(GameBuild.id == build_id)
            .with_for_update(of=GameBuild)
        )
    ).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="build_not_found")
    build, release, game = row
    if build.review_status != ReviewStatus.PENDING:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="not_pending_review")
    if body.decision == "approve":
        if build.scan_status == ScanStatus.INFECTED:
            raise HTTPException(status.HTTP_409_CONFLICT, detail="build_infected")
        bucket, key_prefix = split_storage_prefix(build.storage_prefix)
        if release.platform == Platform.WEB and bucket != settings.s3_bucket_play:
            # Só agora a build web fica pública: cópia server-side para o bucket de jogos.
            files = [f["path"] for f in (build.manifest or {}).get("files", [])]
            for path in files:
                await asyncio.to_thread(
                    store.copy, bucket, f"{key_prefix}{path}", settings.s3_bucket_play
                )
            build.storage_prefix = f"s3://{settings.s3_bucket_play}/{key_prefix}"
        build.review_status = ReviewStatus.APPROVED
        build.published_at = datetime.now(UTC)
        if body.activate:
            activate(release, build)
    else:
        build.review_status = ReviewStatus.REJECTED
    build.review_note = body.note
    record(
        session,
        f"build.{body.decision}",
        target_type="build",
        target_id=build.id,
        actor_id=admin.id,
        request=request,
        note=body.note,
        activated=(body.decision == "approve" and body.activate) or None,
    )
    await session.commit()
    return ReviewBuildItem(
        game_id=game.id,
        game_slug=game.slug,
        game_title=game.title,
        platform=release.platform,
        os=release.os,
        build=build_out(settings, game, release, build),
    )


class AuditEventOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    actor_id: uuid.UUID | None
    actor_email: str | None
    action: str
    target_type: str
    target_id: uuid.UUID | None
    ip: str | None
    data: dict[str, object]


@router.get("/audit", operation_id="listAuditEvents")
async def list_audit(
    _admin: Admin,
    session: DbSession,
    target_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[AuditEventOut]:
    stmt = (
        select(AuditEvent, User.email)
        .outerjoin(User, User.id == AuditEvent.actor_id)
        .order_by(AuditEvent.created_at.desc())
        .limit(limit)
    )
    if target_id is not None:
        stmt = stmt.where(AuditEvent.target_id == target_id)
    rows = (await session.execute(stmt)).all()
    return [
        AuditEventOut(
            id=e.id,
            created_at=e.created_at,
            actor_id=e.actor_id,
            actor_email=email,
            action=e.action,
            target_type=e.target_type,
            target_id=e.target_id,
            ip=e.ip,
            data=e.data,
        )
        for e, email in rows
    ]
