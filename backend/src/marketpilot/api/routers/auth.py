"""Authentication endpoints: register, login, refresh, logout, and me."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from marketpilot.api.deps import (
    get_app_settings,
    get_current_user,
    get_db_session,
    get_rate_limiter,
    require_csrf_origin,
)
from marketpilot.api.schemas.auth import (
    AuthResponse,
    LoginRequest,
    MeResponse,
    OrganizationMembershipSummary,
    RegisterRequest,
    TokenResponse,
    UserSummary,
)
from marketpilot.auth.cookies import (
    REFRESH_COOKIE_NAME,
    clear_refresh_cookie,
    set_refresh_cookie,
)
from marketpilot.auth.rate_limit import SlidingWindowRateLimiter
from marketpilot.core.config import Settings
from marketpilot.core.errors import AuthenticationError
from marketpilot.db.models.identity import User
from marketpilot.services.auth_service import (
    list_user_memberships,
    login_user,
    logout_session,
    refresh_session,
    register_user,
)

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def _client_key(request: Request, email: str) -> str:
    host = request.client.host if request.client else "unknown"
    return f"{host}:{email.strip().lower()}"


def _to_user_summary(user: User) -> UserSummary:
    return UserSummary(
        id=str(user.id),
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
    )


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register(
    body: RegisterRequest,
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_app_settings)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limiter: Annotated[SlidingWindowRateLimiter, Depends(get_rate_limiter)],
) -> AuthResponse:
    limiter.check_and_record(f"register:{request.client.host if request.client else 'unknown'}")
    user, org, workspace, access_token, expires_in, raw_refresh = await register_user(
        session,
        email=str(body.email),
        password=body.password,
        full_name=body.full_name,
        organization_name=body.organization_name,
        workspace_name=body.workspace_name,
        settings=settings,
    )
    set_refresh_cookie(response, raw_token=raw_refresh, settings=settings)
    return AuthResponse(
        user=_to_user_summary(user),
        token=TokenResponse(access_token=access_token, expires_in=expires_in),
        organization_id=str(org.id),
        workspace_id=str(workspace.id),
    )


@router.post("/login", response_model=AuthResponse)
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_app_settings)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limiter: Annotated[SlidingWindowRateLimiter, Depends(get_rate_limiter)],
) -> AuthResponse:
    limiter.check_and_record(_client_key(request, str(body.email)))
    user, access_token, expires_in, raw_refresh = await login_user(
        session,
        email=str(body.email),
        password=body.password,
        settings=settings,
    )
    set_refresh_cookie(response, raw_token=raw_refresh, settings=settings)
    return AuthResponse(
        user=_to_user_summary(user),
        token=TokenResponse(access_token=access_token, expires_in=expires_in),
    )


@router.post(
    "/refresh",
    response_model=TokenResponse,
    dependencies=[Depends(require_csrf_origin)],
)
async def refresh(
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_app_settings)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> TokenResponse:
    raw_cookie = request.cookies.get(REFRESH_COOKIE_NAME)
    try:
        access_token, expires_in, new_raw_refresh = await refresh_session(
            session,
            raw_refresh_token=raw_cookie,
            settings=settings,
        )
    except AuthenticationError:
        clear_refresh_cookie(response, settings=settings)
        raise
    set_refresh_cookie(response, raw_token=new_raw_refresh, settings=settings)
    return TokenResponse(access_token=access_token, expires_in=expires_in)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf_origin)],
)
async def logout(
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_app_settings)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> Response:
    await logout_session(session, raw_refresh_token=request.cookies.get(REFRESH_COOKIE_NAME))
    clear_refresh_cookie(response, settings=settings)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=MeResponse)
async def me(
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> MeResponse:
    raw_memberships = await list_user_memberships(session, user.id)
    memberships = [OrganizationMembershipSummary.model_validate(item) for item in raw_memberships]
    return MeResponse(user=_to_user_summary(user), memberships=memberships)
