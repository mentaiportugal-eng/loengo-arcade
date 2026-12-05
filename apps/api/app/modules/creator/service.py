import asyncio
import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import Settings
from app.core.object_store import ObjectStore
from app.core.preview import preview_url, split_storage_prefix
from app.db.enums import GameStatus, Platform, ReleaseStatus, ReviewStatus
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
    preview: str | None = None
    if release.platform == Platform.WEB and build.review_status != ReviewStatus.REJECTED:
        public = split_storage_prefix(build.storage_prefix)[0] == settings.s3_bucket_play
        if build.review_status == ReviewStatus.APPROVED and public:
            preview = play_url(settings, game, build)
        else:
            # Ainda privada: link assinado e temporário no serviço de pré-visualização.
            preview = preview_url(settings, build.id, build.entry_path)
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
        channel=build.channel,
        is_current=build.id in (release.current_build_id, release.beta_build_id),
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
        price_minor=game.price_minor,
        currency=game.currency,
        studio=StudioOut.model_validate(studio),
        releases=releases,
        login_redirect_uris=game.login_redirect_uris,
        login_suspended=game.login_suspended_at is not None,
        login_suspended_reason=game.login_suspended_reason,
    )


async def sync_web_visibility(
    session: AsyncSession, settings: Settings, store: ObjectStore, game: Game
) -> None:
    """Builds Web aprovadas: públicas (bucket de jogos) se o jogo for grátis; privadas
    (servidas só com URL assinado) se for pago. Chamado quando o preço muda."""
    bucket_play, bucket_private = settings.s3_bucket_play, settings.s3_bucket_builds
    for release in game.releases:
        if release.platform != Platform.WEB:
            continue
        builds = await session.scalars(
            select(GameBuild).where(
                GameBuild.release_id == release.id,
                GameBuild.review_status == ReviewStatus.APPROVED,
            )
        )
        for build in builds:
            bucket, key_prefix = split_storage_prefix(build.storage_prefix)
            files = [f["path"] for f in (build.manifest or {}).get("files", [])]
            if game.is_paid and bucket == bucket_play:
                # Copiar SEMPRE antes de apagar: builds publicadas pela CLI de admin só existem
                # no bucket público. Tudo copiado primeiro; só depois se apagam as cópias públicas.
                for path in files:
                    await asyncio.to_thread(
                        store.copy, bucket_play, f"{key_prefix}{path}", bucket_private
                    )
                for path in files:
                    await asyncio.to_thread(store.delete, bucket_play, f"{key_prefix}{path}")
                build.storage_prefix = f"s3://{bucket_private}/{key_prefix}"
            elif not game.is_paid and bucket == bucket_private:
                for path in files:
                    await asyncio.to_thread(
                        store.copy, bucket_private, f"{key_prefix}{path}", bucket_play
                    )
                build.storage_prefix = f"s3://{bucket_play}/{key_prefix}"
