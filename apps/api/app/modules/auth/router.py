import base64
import hashlib
import hmac
from datetime import UTC, datetime, timedelta
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Cookie, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import JSONResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool

from app.api.deps import AppSettings, CurrentUser, DbSession
from app.core.audit import record
from app.core.config import Settings
from app.core.ratelimit import by_login_email, limit
from app.core.security import hash_refresh_token, new_refresh_token
from app.db.models import LauncherAuthCode, User
from app.db.store import UniqueViolation
from app.modules.auth import google, service
from app.modules.auth.schemas import (
    ClientKind,
    CodeChallenge,
    GoogleLoginIn,
    LauncherCodeIn,
    LauncherCodeOut,
    LauncherTokenIn,
    LoginIn,
    PasswordChangeIn,
    RefreshIn,
    RegisterIn,
    TokenOut,
    UserOut,
)

router = APIRouter(prefix="/v1", tags=["auth"])

REFRESH_COOKIE = "loengo_rt"
# O cookie só é enviado para os endpoints de auth, nunca para o resto da API.
COOKIE_PATH = "/v1/auth"

RefreshCookie = Annotated[str | None, Cookie(alias=REFRESH_COOKIE)]

# O código do launcher só tem de sobreviver ao redirect para 127.0.0.1 e à troca.
LAUNCHER_CODE_TTL_S = 120


def _set_refresh_cookie(response: Response, settings: Settings, token: str) -> None:
    response.set_cookie(
        REFRESH_COOKIE,
        token,
        max_age=settings.refresh_token_ttl_days * 24 * 3600,
        path=COOKIE_PATH,
        httponly=True,
        secure=settings.refresh_cookie_secure,
        samesite="strict",
    )


def _clear_refresh_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        REFRESH_COOKIE,
        path=COOKIE_PATH,
        httponly=True,
        secure=settings.refresh_cookie_secure,
        samesite="strict",
    )


def _token_response(
    response: Response, settings: Settings, issued: service.IssuedTokens, client: ClientKind
) -> TokenOut:
    out = TokenOut(
        access_token=issued.access_token,
        expires_in=settings.access_token_ttl_s,
        user=UserOut.model_validate(issued.user),
    )
    if client == "desktop":
        out.refresh_token = issued.refresh_token  # guardado no keychain pelo launcher
    else:
        _set_refresh_cookie(response, settings, issued.refresh_token)
    return out


@router.post(
    "/auth/register",
    status_code=status.HTTP_201_CREATED,
    operation_id="register",
    responses={409: {"description": "email_taken"}, 429: {"description": "rate_limited"}},
    dependencies=[Depends(limit("register_ip", 10, 3600))],
)
async def register(
    body: RegisterIn,
    response: Response,
    session: DbSession,
    settings: AppSettings,
    request: Request,
) -> TokenOut:
    try:
        user = await service.register_user(
            session, email=body.email, password=body.password, display_name=body.display_name
        )
    except service.EmailTakenError:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="email_taken") from None
    issued = await service.issue_tokens(session, settings, user, device_name=body.device_name)
    record(
        session,
        "user.register",
        target_type="user",
        target_id=user.id,
        actor_id=user.id,
        request=request,
    )
    try:
        await session.commit()
    except UniqueViolation:  # corrida entre dois registos com o mesmo email
        raise HTTPException(status.HTTP_409_CONFLICT, detail="email_taken") from None
    return _token_response(response, settings, issued, body.client)


@router.post(
    "/auth/login",
    operation_id="login",
    responses={401: {"description": "invalid_credentials"}, 429: {"description": "rate_limited"}},
    dependencies=[
        Depends(limit("login_ip", 20, 60)),
        # Por conta: trava tentativas distribuídas por muitos IPs.
        Depends(limit("login_email", 10, 900, by_login_email)),
    ],
)
async def login(
    body: LoginIn, response: Response, session: DbSession, settings: AppSettings
) -> TokenOut:
    user = await service.authenticate(session, email=body.email, password=body.password)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="invalid_credentials")
    issued = await service.issue_tokens(session, settings, user, device_name=body.device_name)
    await session.commit()
    return _token_response(response, settings, issued, body.client)


@router.post(
    "/auth/google",
    operation_id="loginWithGoogle",
    responses={
        201: {"model": TokenOut, "description": "Conta criada"},
        401: {"description": "invalid_google_token · google_email_unverified"},
        404: {"description": "google_login_disabled"},
        409: {"description": "google_account_mismatch · account_conflict"},
        429: {"description": "rate_limited"},
    },
    dependencies=[Depends(limit("login_ip", 20, 60))],
)
async def login_google(
    body: GoogleLoginIn,
    response: Response,
    session: DbSession,
    settings: AppSettings,
    request: Request,
) -> TokenOut:
    """Entrar (ou criar conta) com Google. Uma conta com o mesmo email fica ligada."""
    if not settings.google_client_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="google_login_disabled")
    try:
        identity = await run_in_threadpool(
            google.verify_id_token, body.credential, settings.google_client_id
        )
    except google.InvalidGoogleTokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="invalid_google_token") from None
    try:
        user, created = await service.login_with_google(session, identity)
    except service.GoogleEmailUnverifiedError:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, detail="google_email_unverified"
        ) from None
    except service.GoogleAccountMismatchError:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="google_account_mismatch") from None
    issued = await service.issue_tokens(session, settings, user, device_name=body.device_name)
    if created:
        record(
            session,
            "user.register",
            target_type="user",
            target_id=user.id,
            actor_id=user.id,
            request=request,
            method="google",
        )
        response.status_code = status.HTTP_201_CREATED
    try:
        await session.commit()
    except UniqueViolation:  # dois primeiros logins em simultâneo
        raise HTTPException(status.HTTP_409_CONFLICT, detail="account_conflict") from None
    return _token_response(response, settings, issued, body.client)


@router.post(
    "/auth/refresh",
    operation_id="refreshToken",
    response_model=TokenOut,
    responses={401: {"description": "invalid_refresh_token"}, 429: {"description": "rate_limited"}},
    dependencies=[Depends(limit("refresh_ip", 60, 60))],
)
async def refresh(
    response: Response,
    session: DbSession,
    settings: AppSettings,
    cookie_token: RefreshCookie = None,
    body: RefreshIn | None = None,
) -> TokenOut | JSONResponse:
    from_body = body.refresh_token if body else None
    plain = from_body or cookie_token
    client: ClientKind = "desktop" if from_body else "web"

    issued: service.IssuedTokens | None = None
    if plain:
        try:
            issued = await service.rotate_refresh_token(session, settings, plain)
        except service.InvalidRefreshTokenError:
            issued = None

    if issued is None:
        failure = JSONResponse(
            {"detail": "invalid_refresh_token"}, status_code=status.HTTP_401_UNAUTHORIZED
        )
        if client == "web":
            _clear_refresh_cookie(failure, settings)
        return failure

    await session.commit()
    return _token_response(response, settings, issued, client)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT, operation_id="logout")
async def logout(
    response: Response,
    session: DbSession,
    settings: AppSettings,
    cookie_token: RefreshCookie = None,
    body: RefreshIn | None = None,
) -> None:
    plain = (body.refresh_token if body else None) or cookie_token
    if plain:
        await service.revoke_refresh_token(session, plain)
        await session.commit()
    _clear_refresh_cookie(response, settings)


@router.post(
    "/auth/password",
    operation_id="changePassword",
    responses={
        # 403 (não 401): a web trata 401 como sessão expirada e terminava-a.
        403: {"description": "wrong_password"},
        429: {"description": "rate_limited"},
    },
    dependencies=[Depends(limit("password_ip", 10, 900))],
)
async def change_password(
    body: PasswordChangeIn,
    user: CurrentUser,
    response: Response,
    session: DbSession,
    settings: AppSettings,
    request: Request,
) -> TokenOut:
    """Muda (ou, em contas só com Google, define) a palavra-passe.

    Termina todas as sessões (outros dispositivos incluídos) e devolve uma sessão nova para
    quem fez o pedido continuar com a conta aberta.
    """
    had_password = user.password_hash is not None
    try:
        service.change_password(user, body.current_password, body.new_password)
    except service.WrongPasswordError:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="wrong_password") from None
    await service.revoke_all_for_user(session, user.id)
    issued = await service.issue_tokens(session, settings, user, device_name=body.device_name)
    record(
        session,
        "user.password_change" if had_password else "user.password_set",
        target_type="user",
        target_id=user.id,
        actor_id=user.id,
        request=request,
    )
    await session.commit()
    return _token_response(response, settings, issued, body.client)


@router.get("/me", operation_id="getMe")
async def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)


# --- Entrar no launcher pelo browser ------------------------------------------------------
# 1. O launcher abre no browser do sistema /v1/auth/launcher/start (com o code_challenge, a porta
#    local onde espera e um state), que redireciona para a página /launcher-login da web.
# 2. Na web, com sessão (email, Google, …), o jogador confirma: a web pede um código de uso único
#    (POST /code) e redireciona para http://127.0.0.1:{porta}/callback?code&state.
# 3. O launcher troca o código pelos seus tokens (POST /token) com o code_verifier, que nunca
#    saiu dele: quem intercetar o código não o consegue usar.


@router.get(
    "/auth/launcher/start",
    operation_id="startLauncherLogin",
    status_code=status.HTTP_302_FOUND,
    response_class=RedirectResponse,
)
async def start_launcher_login(
    settings: AppSettings,
    code_challenge: CodeChallenge,
    port: Annotated[int, Query(ge=1024, le=65535)],
    state: Annotated[str, Query(pattern=r"^[A-Za-z0-9_-]{16,64}$")],
) -> RedirectResponse:
    query = urlencode({"code_challenge": code_challenge, "port": port, "state": state})
    return RedirectResponse(
        f"{settings.public_web_url.rstrip('/')}/launcher-login?{query}",
        status_code=status.HTTP_302_FOUND,
    )


@router.post(
    "/auth/launcher/code",
    operation_id="createLauncherCode",
    responses={429: {"description": "rate_limited"}},
    dependencies=[Depends(limit("launcher_code_ip", 20, 60))],
)
async def create_launcher_code(
    body: LauncherCodeIn, user: CurrentUser, session: DbSession, settings: AppSettings
) -> LauncherCodeOut:
    code = new_refresh_token()
    session.add(
        LauncherAuthCode(
            code_hash=hash_refresh_token(code),
            user_id=user.id,
            code_challenge=body.code_challenge,
            expires_at=datetime.now(UTC) + timedelta(seconds=LAUNCHER_CODE_TTL_S),
        )
    )
    await session.commit()
    return LauncherCodeOut(code=code, expires_in=LAUNCHER_CODE_TTL_S)


@router.post(
    "/auth/launcher/token",
    operation_id="exchangeLauncherCode",
    responses={400: {"description": "invalid_code"}, 429: {"description": "rate_limited"}},
    dependencies=[Depends(limit("login_ip", 20, 60))],
)
async def exchange_launcher_code(
    body: LauncherTokenIn,
    response: Response,
    session: DbSession,
    settings: AppSettings,
    request: Request,
) -> TokenOut:
    invalid = HTTPException(status.HTTP_400_BAD_REQUEST, detail="invalid_code")
    grant = (
        await session.query(LauncherAuthCode).eq(code_hash=hash_refresh_token(body.code)).first()
    )
    if grant is None or grant.used_at is not None or grant.expires_at <= datetime.now(UTC):
        raise invalid
    digest = hashlib.sha256(body.code_verifier.encode()).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    if not hmac.compare_digest(challenge, grant.code_challenge):
        raise invalid
    grant.used_at = datetime.now(UTC)  # uso único, mesmo que algo falhe a seguir
    user = await session.get(User, grant.user_id)
    if user is None:
        await session.commit()
        raise invalid
    issued = await service.issue_tokens(session, settings, user, device_name=body.device_name)
    record(
        session,
        "user.launcher_login",
        target_type="user",
        target_id=user.id,
        actor_id=user.id,
        request=request,
    )
    await session.commit()
    return _token_response(response, settings, issued, "desktop")
