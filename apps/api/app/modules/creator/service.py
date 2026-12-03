import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import Settings
from app.db.enums import GameStatus, Platform, ReleaseStatus
from app.db.models import BuildUpload, Game, GameBuild, PlatformRelease, Studio, User
from app.modules.catalog.service import play_url
from app.modules.creator.schemas import (
    BuildOut,
    DevGameOut,
    DevGameSummary,
    DevReleaseOut,
    StudioOut,
    UploadOut,
)

RECENT_UPLOADS = 10


def not_found(what: str) -> HTTPException:
    # 404 também para recursos de outros criadores: não revela que existem.
    return HTTPException(status.HTTP_404_NOT_FOUND, detail=f"{what}_not_found")


async def owned_game(session: AsyncSession, user: User, game_id: uuid.UUID) -> Game:
    game = await session.scalar(
        select(Game)
        .join(Studio, Studio.id == Game.studio_id)
        .where(Game.id == game_id, Studio.owner_id == user.id)
        .options(selectinload(Game.releases))
        # Recarrega o jogo e as releases mesmo que já estejam na sessão (após alterações).
        .execution_options(populate_existing=True)
    )
    if game is None:
        raise not_found("game")
    return game


async def owned_release(
    session: AsyncSession, user: User, release_id: uuid.UUID
) -> tuple[PlatformRelease, Game]:
    row = (
        await session.execute(
            select(PlatformRelease, Game)
            .join(Game, Game.id == PlatformRelease.game_id)
            .join(Studio, Studio.id == Game.studio_id)
            .where(PlatformRelease.id == release_id, Studio.owner_id == user.id)
        )
    ).first()
    if row is None:
        raise not_found("release")
    return row[0], row[1]


async def owned_upload(
    session: AsyncSession, user: User, upload_id: uuid.UUID, *, lock: bool = True
) -> BuildUpload:
    stmt = (
        select(BuildUpload)
        .join(PlatformRelease, PlatformRelease.id == BuildUpload.release_id)
        .join(Game, Game.id == PlatformRelease.game_id)
        .join(Studio, Studio.id == Game.studio_id)
        .where(BuildUpload.id == upload_id, Studio.owner_id == user.id)
    )
    upload = await session.scalar(stmt.with_for_update(of=BuildUpload) if lock else stmt)
    if upload is None:
        raise not_found("upload")
    return upload


def require_draft(game: Game) -> None:
    if game.status != GameStatus.DRAFT:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="game_not_editable")


def build_out(
    settings: Settings, game: Game, release: PlatformRelease, build: GameBuild
) -> BuildOut:
    preview = play_url(settings, game, build) if release.platform == Platform.WEB else None
    return BuildOut(
        id=build.id,
        version=build.version,
        arch=build.arch,
        review_status=build.review_status,
        scan_status=build.scan_status,
        review_note=build.review_note,
        total_size=build.total_size,
        file_count=build.file_count,
        created_at=build.created_at,
        published_at=build.published_at,
        is_current=release.current_build_id == build.id,
        preview_url=preview,
    )


def platforms_of(game: Game) -> list[Platform]:
    order = [Platform.WEB, Platform.DESKTOP, Platform.MOBILE]
    present = {r.platform for r in game.releases if r.status != ReleaseStatus.DISABLED}
    return [p for p in order if p in present]


async def game_summary(session: AsyncSession, game: Game) -> DevGameSummary:
    studio = await session.get(Studio, game.studio_id)
    assert studio is not None
    return DevGameSummary(
        id=game.id,
        slug=game.slug,
        title=game.title,
        status=game.status,
        studio=StudioOut.model_validate(studio),
        platforms=platforms_of(game),
    )


async def game_detail(session: AsyncSession, settings: Settings, game: Game) -> DevGameOut:
    studio = await session.get(Studio, game.studio_id)
    assert studio is not None
    releases: list[DevReleaseOut] = []
    for release in sorted(game.releases, key=lambda r: (r.platform.value, r.os.value)):
        builds = (
            await session.scalars(
                select(GameBuild)
                .where(GameBuild.release_id == release.id)
                .order_by(GameBuild.created_at.desc())
            )
        ).all()
        uploads = (
            await session.scalars(
                select(BuildUpload)
                .where(BuildUpload.release_id == release.id)
                .order_by(BuildUpload.created_at.desc())
                .limit(RECENT_UPLOADS)
            )
        ).all()
        releases.append(
            DevReleaseOut(
                id=release.id,
                platform=release.platform,
                os=release.os,
                status=release.status,
                store_url=release.store_url,
                package_id=release.package_id,
                app_store_id=release.app_store_id,
                min_requirements=release.min_requirements,
                builds=[build_out(settings, game, release, b) for b in builds],
                uploads=[UploadOut.model_validate(u) for u in uploads],
            )
        )
    return DevGameOut(
        id=game.id,
        slug=game.slug,
        title=game.title,
        short_description=game.short_description,
        description=game.description,
        genres=game.genres,
        tags=game.tags,
        status=game.status,
        review_note=game.review_note,
        published_at=game.published_at,
        studio=StudioOut.model_validate(studio),
        releases=releases,
    )
