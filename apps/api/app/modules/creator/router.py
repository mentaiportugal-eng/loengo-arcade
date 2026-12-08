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
import re
import secrets
import unicodedata
import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.api.deps import AppSettings, CurrentUser, DbSession
from app.core.audit import record
from app.core.object_store import ObjectStore, get_object_store
from app.core.ratelimit import limit
from app.db.enums import (
    BuildChannel,
    GameStatus,
    MembershipStatus,
    Platform,
    ReleaseStatus,
    ReviewStatus,
    UploadStatus,
    UserRole,
)
from app.db.loaders import load_releases
from app.db.models import (
    BuildUpload,
    Game,
    GameBuild,
    PlatformRelease,
    Studio,
    StudioMember,
    User,
)
from app.db.store import UniqueViolation
from app.modules.builds.channels import activate
from app.modules.creator import service
from app.modules.creator.access import my_studios, studio_role
from app.modules.creator.schemas import (
    DevGameOut,
    DevGameSummary,
    GameCreateIn,
    GameUpdateIn,
    JoinStudioIn,
    LoginSettingsIn,
    MembershipOut,
    MyStudioOut,
    PartsIn,
    PartsOut,
    ReleaseIn,
    ReleaseUpdateIn,
    StudioIn,
    StudioMemberOut,
    StudioOut,
    UploadCreatedOut,
    UploadCreateIn,
    UploadedPart,
    UploadOut,
    UploadProgressOut,
)
from app.modules.creator.stats import GameStatsOut, game_stats

router = APIRouter(prefix="/v1/dev", tags=["creator"])
Store = Annotated[ObjectStore, Depends(get_object_store)]

MAX_PARTS = 10_000
_ACTIVE_UPLOAD = (UploadStatus.PENDING_UPLOAD, UploadStatus.UPLOADED, UploadStatus.PROCESSING)


# --- Estúdios -----------------------------------------------------------------------


@router.get("/studios", operation_id="listMyStudios")
async def list_studios(user: CurrentUser, session: DbSession) -> list[MyStudioOut]:
    """Estúdios de que é dono ou membro (o pessoal primeiro)."""
    result: list[MyStudioOut] = []
    for studio, role in await my_studios(session, user):
        pending = 0
        if role == "owner" and not studio.personal:
            pending = await (
                session.query(StudioMember)
                .eq(studio_id=studio.id, status=MembershipStatus.PENDING)
                .count()
            )
        out = StudioOut.model_validate(studio).model_dump()
        result.append(MyStudioOut(**out, role=role, pending_requests=pending))
    return result


@router.post(
    "/studios",
    status_code=status.HTTP_201_CREATED,
    operation_id="createStudio",
    responses={409: {"description": "slug_taken"}},
)
async def create_studio(
    body: StudioIn, user: CurrentUser, session: DbSession, request: Request
) -> StudioOut:
    studio = Studio(id=uuid.uuid4(), name=body.name, slug=body.slug, owner_id=user.id)
    session.add(studio)
    upgraded = user.role == UserRole.PLAYER
    if upgraded:
        user.role = UserRole.DEVELOPER
    record(
        session,
        "studio.create",
        target_type="studio",
        target_id=studio.id,
        actor_id=user.id,
        request=request,
        slug=body.slug,
        role_upgraded=upgraded or None,
    )
    try:
        await session.commit()
    except UniqueViolation:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="slug_taken") from None
    return StudioOut.model_validate(studio)


async def personal_studio(session: DbSession, user: User) -> Studio:
    """Estúdio pessoal (jogos em nome próprio), criado no primeiro jogo. Um por conta."""
    existing = await session.query(Studio).eq(owner_id=user.id, personal=True).first()
    if existing is not None:
        return existing
    base = slugify(user.display_name) or "criador"
    for attempt in range(20):
        suffix = "" if attempt == 0 else f"-{secrets.token_hex(2)}"
        slug = f"{base[: 63 - len(suffix)]}{suffix}".strip("-")
        if not await session.query(Studio).eq(slug=slug).exists():
            break
    studio = Studio(
        id=uuid.uuid4(), name=user.display_name, slug=slug, owner_id=user.id, personal=True
    )
    session.add(studio)
    if user.role == UserRole.PLAYER:
        user.role = UserRole.DEVELOPER
    return studio


def slugify(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")[:63].strip("-")


async def _owned_studio(session: DbSession, user: User, studio_id: uuid.UUID) -> Studio:
    studio = await session.get(Studio, studio_id)
    if studio is None or studio.owner_id != user.id or studio.personal:
        raise service.not_found("studio")
    return studio


async def _member_out(session: DbSession, member: StudioMember) -> StudioMemberOut:
    who = await session.get(User, member.user_id)
    return StudioMemberOut(
        user_id=member.user_id,
        display_name=who.display_name if who else "?",
        email=who.email if who else "",
        status=member.status,
        message=member.message,
        created_at=member.created_at,
        decided_at=member.decided_at,
    )


async def _find_member(session: DbSession, studio: Studio, user_id: uuid.UUID) -> StudioMember:
    member = await session.query(StudioMember).eq(studio_id=studio.id, user_id=user_id).first()
    if member is None:
        raise service.not_found("member")
    return member


@router.get("/memberships", operation_id="listMyMemberships")
async def list_memberships(user: CurrentUser, session: DbSession) -> list[MembershipOut]:
    """Pedidos para entrar em estúdios de outras contas (pendentes, aceites ou recusados)."""
    members = await session.query(StudioMember).eq(user_id=user.id).all()
    studios = await session.get_many(Studio, [m.studio_id for m in members])
    members.sort(key=lambda m: m.created_at, reverse=True)
    return [
        MembershipOut(
            studio=StudioOut.model_validate(studios[m.studio_id]),
            status=m.status,
            message=m.message,
            created_at=m.created_at,
            decided_at=m.decided_at,
        )
        for m in members
        if m.studio_id in studios
    ]


@router.post(
    "/memberships",
    status_code=status.HTTP_201_CREATED,
    operation_id="requestStudioMembership",
    responses={404: {"description": "studio_not_found"}, 409: {"description": "already_member"}},
    dependencies=[Depends(limit("studio_join_ip", 30, 3600))],
)
async def request_membership(
    body: JoinStudioIn, user: CurrentUser, session: DbSession, request: Request
) -> MembershipOut:
    """Pede para entrar num estúdio. O dono aceita ou recusa; depois de recusado, pode pedir
    outra vez (o pedido volta a ficar pendente)."""
    studio = await session.query(Studio).eq(slug=body.studio_slug).first()
    if studio is None or studio.personal:
        raise service.not_found("studio")
    if studio.owner_id == user.id:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="already_member")
    member = await session.query(StudioMember).eq(studio_id=studio.id, user_id=user.id).first()
    if member is not None and member.status == MembershipStatus.ACTIVE:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="already_member")
    if member is None:
        member = StudioMember(studio_id=studio.id, user_id=user.id)
        session.add(member)
    member.status = MembershipStatus.PENDING
    member.message = body.message
    member.decided_at = None
    member.decided_by = None
    record(
        session,
        "studio.join_request",
        target_type="studio",
        target_id=studio.id,
        actor_id=user.id,
        request=request,
    )
    try:
        await session.commit()
    except UniqueViolation:  # dois pedidos simultâneos: o outro já ficou registado
        raise HTTPException(status.HTTP_409_CONFLICT, detail="already_requested") from None
    return MembershipOut(
        studio=StudioOut.model_validate(studio),
        status=member.status,
        message=member.message,
        created_at=member.created_at,
        decided_at=None,
    )


@router.delete(
    "/memberships/{studio_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="leaveStudio",
)
async def leave_studio(
    studio_id: uuid.UUID, user: CurrentUser, session: DbSession, request: Request
) -> None:
    """Cancela o pedido ou sai do estúdio. Os jogos ficam no estúdio."""
    member = await session.query(StudioMember).eq(studio_id=studio_id, user_id=user.id).first()
    if member is None:
        raise service.not_found("membership")
    session.delete(member)
    record(
        session,
        "studio.leave",
        target_type="studio",
        target_id=studio_id,
        actor_id=user.id,
        request=request,
        status=member.status.value,
    )
    await session.commit()


@router.get("/studios/{studio_id}/members", operation_id="listStudioMembers")
async def list_members(
    studio_id: uuid.UUID, user: CurrentUser, session: DbSession
) -> list[StudioMemberOut]:
    """Só o dono: pedidos pendentes primeiro, depois membros e recusados."""
    studio = await _owned_studio(session, user, studio_id)
    members = await session.query(StudioMember).eq(studio_id=studio.id).all()
    order = {MembershipStatus.PENDING: 0, MembershipStatus.ACTIVE: 1, MembershipStatus.DENIED: 2}
    members.sort(key=lambda m: (order[m.status], m.created_at))
    return [await _member_out(session, m) for m in members]


@router.post(
    "/studios/{studio_id}/members/{user_id}/accept",
    operation_id="acceptStudioMember",
    responses={404: {"description": "member_not_found"}},
)
async def accept_member(
    studio_id: uuid.UUID,
    user_id: uuid.UUID,
    user: CurrentUser,
    session: DbSession,
    request: Request,
) -> StudioMemberOut:
    studio = await _owned_studio(session, user, studio_id)
    member = await _find_member(session, studio, user_id)
    if member.status != MembershipStatus.ACTIVE:
        member.status = MembershipStatus.ACTIVE
        member.decided_at = datetime.now(UTC)
        member.decided_by = user.id
        newcomer = await session.get(User, member.user_id)
        if newcomer is not None and newcomer.role == UserRole.PLAYER:
            newcomer.role = UserRole.DEVELOPER
        record(
            session,
            "studio.member_accept",
            target_type="studio",
            target_id=studio.id,
            actor_id=user.id,
            request=request,
            member_id=str(member.user_id),
        )
        await session.commit()
    return await _member_out(session, member)


@router.post(
    "/studios/{studio_id}/members/{user_id}/deny",
    operation_id="denyStudioMember",
    responses={404: {"description": "member_not_found"}, 409: {"description": "not_pending"}},
)
async def deny_member(
    studio_id: uuid.UUID,
    user_id: uuid.UUID,
    user: CurrentUser,
    session: DbSession,
    request: Request,
) -> StudioMemberOut:
    """Recusa um pedido pendente (para tirar um membro aceite, usa-se DELETE)."""
    studio = await _owned_studio(session, user, studio_id)
    member = await _find_member(session, studio, user_id)
    if member.status == MembershipStatus.ACTIVE:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="not_pending")
    if member.status == MembershipStatus.PENDING:
        member.status = MembershipStatus.DENIED
        member.decided_at = datetime.now(UTC)
        member.decided_by = user.id
        record(
            session,
            "studio.member_deny",
            target_type="studio",
            target_id=studio.id,
            actor_id=user.id,
            request=request,
            member_id=str(member.user_id),
        )
        await session.commit()
    return await _member_out(session, member)


@router.delete(
    "/studios/{studio_id}/members/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="removeStudioMember",
)
async def remove_member(
    studio_id: uuid.UUID,
    user_id: uuid.UUID,
    user: CurrentUser,
    session: DbSession,
    request: Request,
) -> None:
    """Tira um membro (ou apaga um pedido). Os jogos que publicou ficam no estúdio."""
    studio = await _owned_studio(session, user, studio_id)
    member = await _find_member(session, studio, user_id)
    session.delete(member)
    record(
        session,
        "studio.member_remove",
        target_type="studio",
        target_id=studio.id,
        actor_id=user.id,
        request=request,
        member_id=str(member.user_id),
    )
    await session.commit()


# --- Jogos ----------------------------------------------------------------------------


@router.get("/games", operation_id="listMyGames")
async def list_games(user: CurrentUser, session: DbSession) -> list[DevGameSummary]:
    studios = [studio for studio, _ in await my_studios(session, user)]
    games = await session.query(Game).where("studio_id", "in", [s.id for s in studios]).all()
    games.sort(key=lambda g: g.updated_at, reverse=True)
    await load_releases(session, games)
    return [await service.game_summary(session, g) for g in games]


@router.post(
    "/games",
    status_code=status.HTTP_201_CREATED,
    operation_id="createGame",
    responses={404: {"description": "studio_not_found"}, 409: {"description": "slug_taken"}},
)
async def create_game(
    body: GameCreateIn,
    user: CurrentUser,
    session: DbSession,
    settings: AppSettings,
    request: Request,
) -> DevGameOut:
    if body.studio_id is None:
        studio = await personal_studio(session, user)
    else:
        found = await session.get(Studio, body.studio_id)
        if found is None or await studio_role(session, user, found) is None:
            raise service.not_found("studio")
        studio = found
    game = Game(
        id=uuid.uuid4(),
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
    record(
        session,
        "game.create",
        target_type="game",
        target_id=game.id,
        actor_id=user.id,
        request=request,
        slug=body.slug,
    )
    try:
        await session.commit()
    except UniqueViolation:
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
    store: Store,
    request: Request,
) -> DevGameOut:
    game = await service.owned_game(session, user, game_id)
    service.require_draft(game)
    previous_price = game.price_minor
    for field, value in body.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(game, field, value)
    if game.price_minor != previous_price:
        await service.sync_web_visibility(session, settings, store, game)
        record(
            session,
            "game.price",
            target_type="game",
            target_id=game.id,
            actor_id=user.id,
            request=request,
            previous_price_minor=previous_price,
            price_minor=game.price_minor,
        )
    await session.commit()
    return await service.game_detail(
        session, settings, await service.owned_game(session, user, game_id)
    )


@router.put("/games/{game_id}/login", operation_id="updateGameLogin")
async def update_game_login(
    game_id: uuid.UUID,
    body: LoginSettingsIn,
    user: CurrentUser,
    session: DbSession,
    settings: AppSettings,
    request: Request,
) -> DevGameOut:
    """Entrar com Loengo: redirects autorizados (pode mudar-se a qualquer momento)."""
    game = await service.owned_game(session, user, game_id)
    game.login_redirect_uris = body.redirect_uris
    record(
        session,
        "game.login_redirects",
        target_type="game",
        target_id=game.id,
        actor_id=user.id,
        request=request,
        redirect_uris=body.redirect_uris,
    )
    await session.commit()
    return await service.game_detail(
        session, settings, await service.owned_game(session, user, game_id)
    )


@router.post(
    "/games/{game_id}/submit",
    operation_id="submitGameForReview",
    responses={409: {"description": "game_not_editable | no_releases | images_required"}},
)
async def submit_game(
    game_id: uuid.UUID,
    user: CurrentUser,
    session: DbSession,
    settings: AppSettings,
    request: Request,
) -> DevGameOut:
    game = await service.owned_game(session, user, game_id)
    service.require_draft(game)
    if not any(r.status == ReleaseStatus.ACTIVE for r in game.releases):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="no_releases")
    if not game.cover_url or not game.banner_url:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="images_required")
    game.status = GameStatus.IN_REVIEW
    game.review_note = None
    record(
        session,
        "game.submit",
        target_type="game",
        target_id=game.id,
        actor_id=user.id,
        request=request,
    )
    await session.commit()
    return await service.game_detail(
        session, settings, await service.owned_game(session, user, game_id)
    )


@router.get("/games/{game_id}/stats", operation_id="getMyGameStats")
async def get_game_stats(
    game_id: uuid.UUID,
    user: CurrentUser,
    session: DbSession,
    days: Annotated[int, Query(ge=1, le=365)] = 30,
) -> GameStatsOut:
    game = await service.owned_game(session, user, game_id)
    return await game_stats(session, game.id, days)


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
    except UniqueViolation:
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
        # Mobile: link da loja. Desktop: link de download (releases sem builds no Loengo).
        if release.platform == Platform.WEB or (
            release.platform == Platform.DESKTOP and release.store_url is None
        ):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="not_a_link_release")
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
        422: {
            "description": "no_builds_for_mobile | external_download | executable_required"
            " | beta_desktop_only"
        },
        429: {"description": "rate_limited"},
    },
    dependencies=[Depends(limit("upload_create_ip", 60, 3600))],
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
    if release.store_url is not None:
        # Desktop com link de download: o instalador está fora do Loengo.
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="external_download")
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
            "channel": body.channel.value,
        }
    else:
        if body.channel != BuildChannel.STABLE:
            # Os jogos web têm uma única versão pública (o subdomínio do jogo).
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="beta_desktop_only")
        params = {
            "entry_path": body.entry_path,
            "requires_cross_origin_isolation": body.requires_cross_origin_isolation,
        }

    taken = (
        await session.query(GameBuild).eq(release_id=release.id, version=body.version).exists()
        or await session.query(BuildUpload)
        .eq(release_id=release.id, version=body.version)
        .where("status", "in", list(_ACTIVE_UPLOAD))
        .exists()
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


@router.get(
    "/uploads/{upload_id}/parts",
    operation_id="getUploadProgress",
    responses={409: {"description": "upload_not_pending"}},
)
async def get_upload_progress(
    upload_id: uuid.UUID,
    user: CurrentUser,
    session: DbSession,
    settings: AppSettings,
    store: Store,
) -> UploadProgressOut:
    """Permite retomar um upload interrompido (página recarregada, rede em baixo)."""
    upload = await service.owned_upload(session, user, upload_id)
    if upload.status != UploadStatus.PENDING_UPLOAD or not upload.multipart_upload_id:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="upload_not_pending")
    parts = await asyncio.to_thread(
        store.list_parts, settings.s3_bucket_uploads, upload.object_key, upload.multipart_upload_id
    )
    return UploadProgressOut(
        upload=UploadOut.model_validate(upload),
        part_size=upload.part_size,
        part_count=math.ceil(upload.declared_size / upload.part_size),
        uploaded_parts=[UploadedPart(part_number=n, size=size) for n, size in parts],
    )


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
    request: Request,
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
    record(
        session,
        "upload.complete",
        target_type="upload",
        target_id=upload.id,
        actor_id=user.id,
        request=request,
        status=upload.status.value,
        version=upload.version,
        size=upload.declared_size,
        error=upload.error,
    )
    await session.commit()
    return UploadOut.model_validate(upload)


@router.delete(
    "/uploads/{upload_id}",
    operation_id="cancelUpload",
    responses={409: {"description": "upload_not_pending"}},
)
async def cancel_upload(
    upload_id: uuid.UUID,
    user: CurrentUser,
    session: DbSession,
    settings: AppSettings,
    store: Store,
    request: Request,
) -> UploadOut:
    """Desiste de um upload não concluído (liberta a versão e o espaço no storage)."""
    upload = await service.owned_upload(session, user, upload_id)
    if upload.status != UploadStatus.PENDING_UPLOAD:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="upload_not_pending")
    if upload.multipart_upload_id:
        await asyncio.to_thread(
            store.abort_multipart,
            settings.s3_bucket_uploads,
            upload.object_key,
            upload.multipart_upload_id,
        )
    upload.status = UploadStatus.EXPIRED
    upload.error = "cancelled"
    upload.multipart_upload_id = None
    upload.updated_at = datetime.now(UTC)
    record(
        session,
        "upload.cancel",
        target_type="upload",
        target_id=upload.id,
        actor_id=user.id,
        request=request,
    )
    await session.commit()
    return UploadOut.model_validate(upload)


@router.get("/uploads/{upload_id}", operation_id="getUpload")
async def get_upload(upload_id: uuid.UUID, user: CurrentUser, session: DbSession) -> UploadOut:
    return UploadOut.model_validate(await service.owned_upload(session, user, upload_id))


@router.post(
    "/builds/{build_id}/activate",
    operation_id="activateBuild",
    responses={409: {"description": "build_not_approved"}},
)
async def activate_build(
    build_id: uuid.UUID,
    user: CurrentUser,
    session: DbSession,
    settings: AppSettings,
    request: Request,
) -> DevGameOut:
    build = await session.get(GameBuild, build_id)
    if build is None:
        raise service.not_found("build")
    release, game = await service.owned_release(session, user, build.release_id)
    if build.review_status != ReviewStatus.APPROVED:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="build_not_approved")
    previous = (
        release.beta_build_id if build.channel == BuildChannel.BETA else release.current_build_id
    )
    activate(release, build)
    record(
        session,
        "build.activate",
        target_type="build",
        target_id=build.id,
        actor_id=user.id,
        request=request,
        channel=build.channel.value,
        previous_build_id=str(previous) if previous else None,
    )
    await session.commit()
    return await service.game_detail(
        session, settings, await service.owned_game(session, user, game.id)
    )


@router.post(
    "/builds/{build_id}/promote",
    operation_id="promoteBuild",
    responses={409: {"description": "build_not_approved | not_beta"}},
)
async def promote_build(
    build_id: uuid.UUID,
    user: CurrentUser,
    session: DbSession,
    settings: AppSettings,
    request: Request,
) -> DevGameOut:
    """Promove uma beta aprovada a estável. Sem nova revisão: os ficheiros já foram revistos."""
    build = await session.get(GameBuild, build_id)
    if build is None:
        raise service.not_found("build")
    release, game = await service.owned_release(session, user, build.release_id)
    if build.review_status != ReviewStatus.APPROVED:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="build_not_approved")
    if build.channel != BuildChannel.BETA:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="not_beta")
    previous = release.current_build_id
    build.channel = BuildChannel.STABLE
    activate(release, build)
    record(
        session,
        "build.promote",
        target_type="build",
        target_id=build.id,
        actor_id=user.id,
        request=request,
        previous_build_id=str(previous) if previous else None,
    )
    await session.commit()
    return await service.game_detail(
        session, settings, await service.owned_game(session, user, game.id)
    )
