from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import brute_force
from app.core.dependencies import (
    COOKIE_NAME,
    clear_auth_cookie,
    current_token_jti,
    get_current_user,
    set_auth_cookie,
)
from app.database import get_db
from app.models.device import Device
from app.models.user import User
from app.schemas.auth import (
    LoginRequest,
    OnboardingTOTPRequest,
    ProfileChanges,
    SuccessResponse,
    TOTPLoginRequest,
    TOTPRequiredResponse,
    TOTPSetupResponse,
    UserInfo,
)
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


def _get_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _check_banned(ip: str | None, username: str | None = None) -> None:
    if brute_force.is_banned(ip, username):
        secs = brute_force.retry_after(ip, username)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed attempts. Try again in {secs} seconds.",
            headers={"Retry-After": str(secs)},
        )


@router.post("/login", response_model=SuccessResponse | TOTPRequiredResponse)
async def login(
    request_data: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    ip = _get_ip(request)
    _check_banned(ip)
    if not brute_force.admit("password", ip, per_ip=20, total=240):
        raise HTTPException(
            status_code=429, detail="Too many login requests", headers={"Retry-After": "60"},
        )
    ua = request.headers.get("user-agent")
    device_id = request.headers.get("x-device-id")
    try:
        result = await auth_service.login(
            request_data, db, ip_address=ip, user_agent=ua, device_id=device_id
        )
        if isinstance(result, TOTPRequiredResponse):
            return result
        brute_force.record_success(ip)
        set_auth_cookie(response, result)
        return SuccessResponse()
    except ValueError as exc:
        brute_force.record_failure(ip)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        )


@router.post("/login/totp", response_model=SuccessResponse)
async def login_totp(
    request_data: TOTPLoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    ip = _get_ip(request)
    _check_banned(ip)
    if not brute_force.admit("totp", ip, per_ip=20, total=240):
        raise HTTPException(
            status_code=429, detail="Too many verification requests", headers={"Retry-After": "60"},
        )
    ua = request.headers.get("user-agent")
    device_id = request.headers.get("x-device-id")
    try:
        token = await auth_service.login_totp(
            request_data.session_token,
            request_data.totp_code,
            db,
            ip_address=ip,
            user_agent=ua,
            device_id=device_id,
        )
        brute_force.record_success(ip)
        set_auth_cookie(response, token)
        return SuccessResponse()
    except ValueError as exc:
        brute_force.record_failure(ip)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        )


def user_info(user: User) -> UserInfo:
    return UserInfo(
        id=user.id,
        username=user.username,
        totp_enabled=user.totp_enabled,
        onboarding_completed=user.onboarding_completed_at is not None,
        onboarding_credentials_saved=user.onboarding_credentials_saved_at is not None,
    )


@router.get("/me", response_model=UserInfo)
async def me(current_user: User = Depends(get_current_user)):
    return user_info(current_user)


async def lock_onboarding_account(
    request: Request, user: User, db: AsyncSession, *, credentials: bool = False,
) -> str:
    jti = current_token_jti(request) if request.cookies.get(COOKIE_NAME) else None
    if not jti:
        raise HTTPException(status_code=403, detail="Initial setup requires a browser session")
    # Check the wizard state and browser session under the same write lock used
    # for the change, so another request cannot complete or repeat this step.
    conditions = [
        User.id == user.id,
        User.onboarding_completed_at.is_(None),
        User.totp_enabled.is_(False),
        select(Device.id).where(
            Device.user_id == user.id, Device.jti == jti,
            Device.kind == "browser", Device.revoked.is_(False),
        ).exists(),
    ]
    if credentials:
        conditions.append(User.onboarding_credentials_saved_at.is_(None))
    result = await db.execute(update(User).where(*conditions).values(updated_at=User.updated_at))
    if result.rowcount != 1:
        raise HTTPException(status_code=403, detail="This initial setup step is unavailable")
    await db.refresh(user)
    return jti


@router.put("/onboarding/profile", response_model=UserInfo)
async def onboarding_profile(
    body: ProfileChanges,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not (body.new_username or body.new_password):
        raise HTTPException(status_code=400, detail="Enter a new username or password")
    jti = await lock_onboarding_account(request, current_user, db, credentials=True)
    try:
        await auth_service.apply_profile_changes(current_user, body, db)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    current_user.onboarding_credentials_saved_at = datetime.now(timezone.utc)
    current_user.totp_challenge = None
    current_user.pending_totp_secret = None
    # Keep the browser that is completing initial setup signed in.
    await auth_service.revoke_other_sessions(current_user.id, jti, db)
    await db.commit()
    return user_info(current_user)


@router.post("/onboarding/2fa/setup", response_model=TOTPSetupResponse)
async def onboarding_setup_2fa(
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await lock_onboarding_account(request, current_user, db)
    response.headers["Cache-Control"] = "no-store"
    return await auth_service.setup_2fa(current_user, db, resume_pending=True)


@router.post("/onboarding/2fa/enable", response_model=UserInfo)
async def onboarding_enable_2fa(
    body: OnboardingTOTPRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ip = _get_ip(request)
    key = f"onboarding-2fa:{current_user.id}"
    _check_banned(ip, key)
    jti = await lock_onboarding_account(request, current_user, db)
    try:
        await auth_service.confirm_2fa_setup(current_user, body.totp_code, jti, db)
    except ValueError as exc:
        brute_force.record_failure(ip, key)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    brute_force.record_success(ip, key)
    return user_info(current_user)


@router.post("/onboarding/complete", response_model=UserInfo)
async def complete_onboarding(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.onboarding_completed_at is None:
        current_user.onboarding_completed_at = datetime.now(timezone.utc)
        current_user.pending_totp_secret = None
        await db.commit()
    return user_info(current_user)


@router.post("/logout", response_model=SuccessResponse)
async def logout(
    request: Request,
    response: Response,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Revoke this session's device/jti so a stolen token can't be replayed
    # after the legitimate user logs out — not just a client-side discard.
    jti = current_token_jti(request)
    if jti:
        result = await db.execute(select(Device).where(Device.jti == jti))
        device = result.scalar_one_or_none()
        if device:
            device.revoked = True
            await db.commit()
    clear_auth_cookie(response)
    return SuccessResponse()
