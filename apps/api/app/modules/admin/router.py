"""Revisão de conteúdo (/v1/admin): jogos submetidos e builds analisadas pelo worker."""

import asyncio
import uuid
from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from app.api.deps import AppSettings, CurrentUser, DbSession
from app.core.audit import record
from app.core.object_store import ObjectStore, get_object_store
from app.core.preview import split_storage_prefix
from app.db.enums import (
    GameStatus,
    Platform,
    ReviewStatus,
    ScanStatus,
    SessionClient,
    SessionEndReason,
    UserRole,
)
from app.db.loaders import load_releases
from app.db.models import (
    AuditEvent,
    Game,
    GameBuild,
    GameLoginGrant,
    PlatformRelease,
    PlaySession,
    Studio,
    User,
)
from app.modules.builds.channels import activate
from app.modules.creator.schemas import (
    ReviewBuildItem,
    ReviewGameItem,
    ReviewIn,
    ReviewQueueOut,
    StudioOut,
)
from app.modules.creator.service import build_out, platforms_of
from app.modules.sessions.service import finish_session
from app.modules.social.service import safe_notify_new_game


async def require_admin(user: CurrentUser) -> User:
    if user.role != UserRole.ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="admin_only")
    return user


Admin = Annotated[User, Depends(require_admin)]


async def _studio_and_owner(session: DbSession, game: Game) -> tuple[Studio, User]:
    studio = await session.get(Studio, game.studio_id)
    owner = await session.get(User, studio.owner_id) if studio else None
    assert studio is not None and owner is not None
    return studio, owner


router = APIRouter(prefix="/v1/admin", tags=["admin"])


@router.get("/review", operation_id="getReviewQueue")
async def review_queue(_admin: Admin, session: DbSession, settings: AppSettings) -> ReviewQueueOut:
    in_review = await session.query(Game).eq(status=GameStatus.IN_REVIEW).all()
    in_review.sort(key=lambda g: g.updated_at)
    await load_releases(session, in_review)
    games = [(g, *await _studio_and_owner(session, g)) for g in in_review]
    pending = await session.query(GameBuild).eq(review_status=ReviewStatus.PENDING).all()
    pending = sorted(
        (b for b in pending if b.scan_status != ScanStatus.INFECTED), key=lambda b: b.created_at
    )
    releases = await session.get_many(PlatformRelease, {b.release_id for b in pending})
    owners = await session.get_many(Game, {r.game_id for r in releases.values()})
    builds = [
        (b, releases[b.release_id], owners[releases[b.release_id].game_id])
        for b in pending
        if b.release_id in releases and releases[b.release_id].game_id in owners
    ]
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
    game = await session.get(Game, game_id)
    if game is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="game_not_found")
    await load_releases(session, [game])
    studio, owner = await _studio_and_owner(session, game)
    if game.status != GameStatus.IN_REVIEW:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="not_in_review")
    first_publish = False
    if body.decision == "approve":
        game.status = GameStatus.PUBLISHED
        first_publish = game.published_at is None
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
    if first_publish:
        # Antes de responder (na Vercel nada corre depois da resposta). Erros só ficam no log.
        await safe_notify_new_game(game.id)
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
    build = await session.get(GameBuild, build_id)
    release = await session.get(PlatformRelease, build.release_id) if build else None
    game = await session.get(Game, release.game_id) if release else None
    if build is None or release is None or game is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="build_not_found")
    if build.review_status != ReviewStatus.PENDING:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="not_pending_review")
    if body.decision == "approve":
        if build.scan_status == ScanStatus.INFECTED:
            raise HTTPException(status.HTTP_409_CONFLICT, detail="build_infected")
        bucket, key_prefix = split_storage_prefix(build.storage_prefix)
        # Jogos pagos: a build fica privada (servida só com URL assinado a quem a comprou).
        if (
            release.platform == Platform.WEB
            and bucket != settings.s3_bucket_play
            and not game.is_paid
        ):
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
    query = session.query(AuditEvent)
    if target_id is not None:
        query = query.eq(target_id=target_id)
    events = await query.order_by("created_at", desc=True).limit(limit).all()
    actors = await session.get_many(User, {e.actor_id for e in events})
    rows = [(e, actors[e.actor_id].email if e.actor_id in actors else None) for e in events]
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


# --- Entrar com Loengo ---------------------------------------------------------------------------
#
# O client_id é o id do jogo e não há segredos (PKCE), por isso não há credenciais a gerir. O que
# o admin precisa é de ver quem usa o login e de o cortar a um jogo que abuse (ex.: tempo de jogo
# inflacionado, redirects suspeitos).

STUDIO_STATS_DAYS = 30


class GameLoginAdminOut(BaseModel):
    game_id: uuid.UUID
    game_slug: str
    game_title: str
    game_status: GameStatus
    studio_name: str
    redirect_uris: list[str]
    players: int = Field(description="Jogadores que autorizaram o jogo")
    studio_sessions_30d: int = Field(description="Sessões reportadas pelo estúdio (30 dias)")
    studio_playtime_s_30d: int = Field(description="Tempo dessas sessões, em segundos")
    suspended_at: datetime | None
    suspended_reason: str | None


class SuspendLoginIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


async def _login_rows(
    session: DbSession, game_id: uuid.UUID | None = None
) -> list[GameLoginAdminOut]:
    since = datetime.now(UTC) - timedelta(days=STUDIO_STATS_DAYS)
    if game_id is not None:
        one = await session.get(Game, game_id)
        games = [one] if one else []
    else:
        # Só os jogos que usam o login (ou que foram suspensos).
        granted = {g.game_id for g in await session.query(GameLoginGrant).all()}
        games = [
            g
            for g in await session.query(Game).all()
            if g.login_redirect_uris or g.id in granted or g.login_suspended_at is not None
        ]
    ids = [g.id for g in games]
    grants = await session.query(GameLoginGrant).where("game_id", "in", ids).all()
    players = Counter(g.game_id for g in grants)
    plays = (
        await session.query(PlaySession)
        .eq(client=SessionClient.STUDIO)
        .where("started_at", ">=", since)
        .all()
    )
    plays = [p for p in plays if p.game_id in set(ids)]
    sessions = Counter(p.game_id for p in plays)
    seconds: Counter[uuid.UUID] = Counter()
    for play in plays:
        seconds[play.game_id] += play.duration_s or 0
    studios = await session.get_many(Studio, {g.studio_id for g in games})
    oldest = datetime.min.replace(tzinfo=UTC)
    games.sort(key=lambda g: g.title)
    games.sort(key=lambda g: g.login_suspended_at or oldest, reverse=True)
    return [
        GameLoginAdminOut(
            game_id=game.id,
            game_slug=game.slug,
            game_title=game.title,
            game_status=game.status,
            studio_name=studios[game.studio_id].name if game.studio_id in studios else "",
            redirect_uris=game.login_redirect_uris,
            players=players[game.id],
            studio_sessions_30d=sessions[game.id],
            studio_playtime_s_30d=seconds[game.id],
            suspended_at=game.login_suspended_at,
            suspended_reason=game.login_suspended_reason,
        )
        for game in games
    ]


@router.get("/game-login", operation_id="listGameLoginClients")
async def list_game_login(_admin: Admin, session: DbSession) -> list[GameLoginAdminOut]:
    """Jogos que usam "Entrar com Loengo": redirects, jogadores e tempo reportado."""
    return await _login_rows(session)


async def _locked_game(session: DbSession, game_id: uuid.UUID) -> Game:
    game = await session.get(Game, game_id)
    if game is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="game_not_found")
    return game


@router.post(
    "/games/{game_id}/login/suspend",
    operation_id="suspendGameLogin",
    responses={404: {"description": "game_not_found"}},
)
async def suspend_game_login(
    game_id: uuid.UUID, body: SuspendLoginIn, admin: Admin, session: DbSession, request: Request
) -> GameLoginAdminOut:
    """Corta o login do jogo: sem login novo, tokens emitidos inválidos, sessões fechadas."""
    game = await _locked_game(session, game_id)
    now = datetime.now(UTC)
    game.login_suspended_at = now
    game.login_suspended_reason = body.reason
    # As sessões reportadas pelo estúdio que estão abertas fecham já (no último sinal).
    open_sessions = (
        await session.query(PlaySession)
        .eq(game_id=game.id, client=SessionClient.STUDIO, ended_at=None)
        .all()
    )
    for play in open_sessions:
        await finish_session(
            session, play, ended_at=play.last_heartbeat_at, reason=SessionEndReason.KILLED
        )
    record(
        session,
        "game.login_suspended",
        target_type="game",
        target_id=game.id,
        actor_id=admin.id,
        request=request,
        reason=body.reason,
    )
    await session.commit()
    return (await _login_rows(session, game.id))[0]


@router.post(
    "/games/{game_id}/login/restore",
    operation_id="restoreGameLogin",
    responses={404: {"description": "game_not_found"}},
)
async def restore_game_login(
    game_id: uuid.UUID, admin: Admin, session: DbSession, request: Request
) -> GameLoginAdminOut:
    """Volta a permitir o login. Os jogadores que já tinham autorizado não têm de o repetir."""
    game = await _locked_game(session, game_id)
    game.login_suspended_at = None
    game.login_suspended_reason = None
    record(
        session,
        "game.login_restored",
        target_type="game",
        target_id=game.id,
        actor_id=admin.id,
        request=request,
    )
    await session.commit()
    return (await _login_rows(session, game.id))[0]
