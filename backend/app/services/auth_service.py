import base64
import io
import uuid
from datetime import datetime, timezone

import pyotp
import qrcode
from anyio import CapacityLimiter, to_thread
from sqlalchemy import case, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.brute_force import MAX_ATTEMPTS, WINDOW_SECONDS
from app.core.security import (
    create_access_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models.device import Device
from app.models.user import User
from app.schemas.auth import (
    ChangeProfileRequest,
    LoginRequest,
    ProfileChanges,
    TOTPRequiredResponse,
    TOTPSetupResponse,
)


# Use the same default cost as hash_password, even for unknown usernames.
_DUMMY_HASH = hash_password(str(uuid.uuid4()))
_PASSWORD_WORKERS = CapacityLimiter(4)


def _device_name(user_agent: str | None) -> str:
    if not user_agent:
        return "Unknown device"
    ua = user_agent.lower()
    if "iphone" in ua:
        os_name = "iPhone"
    elif "ipad" in ua:
        os_name = "iPad"
    elif "android" in ua:
        os_name = "Android"
    elif "windows" in ua:
        os_name = "Windows"
    elif "mac os" in ua or "macintosh" in ua:
        os_name = "macOS"
    elif "linux" in ua:
        os_name = "Linux"
    else:
        os_name = "Unknown"
    if "edg/" in ua or "edghtml" in ua:
        browser = "Edge"
    elif "firefox" in ua:
        browser = "Firefox"
    elif "chrome" in ua:
        browser = "Chrome"
    elif "safari" in ua:
        browser = "Safari"
    else:
        browser = "Browser"
    return f"{browser} on {os_name}"


async def _record_device(
    user_id: str,
    jti: str,
    ip_address: str | None,
    user_agent: str | None,
    db: AsyncSession,
    name_prefix: str = "",
    device_id: str | None = None,
) -> None:
    name = ((name_prefix + " " if name_prefix else "") + _device_name(user_agent)).strip()

    # Same browser fingerprint re-authenticating (session expired, logged out and
    # back in, etc.) — update its existing row instead of piling up duplicates.
    if device_id:
        result = await db.execute(
            select(Device).where(
                Device.user_id == user_id,
                Device.device_id == device_id,
                Device.revoked == False,  # noqa: E712
            )
        )
        existing = result.scalar_one_or_none()
        if existing:
            existing.jti = jti
            existing.name = name
            existing.ip_address = ip_address
            existing.user_agent = user_agent
            existing.last_seen = datetime.utcnow()
            db.add(existing)
            return

    device = Device(
        user_id=user_id,
        jti=jti,
        name=name,
        ip_address=ip_address,
        user_agent=user_agent,
        device_id=device_id,
    )
    db.add(device)


async def login(
    request: LoginRequest,
    db: AsyncSession,
    ip_address: str | None = None,
    user_agent: str | None = None,
    device_id: str | None = None,
) -> str | TOTPRequiredResponse:
    result = await db.execute(select(User).where(User.username == request.username))
    user = result.scalar_one_or_none()

    valid = await to_thread.run_sync(
        verify_password, request.password, user.password_hash if user else _DUMMY_HASH,
        limiter=_PASSWORD_WORKERS,
    )
    if (not user or not valid or (
        (settings.cookie_secure or settings.tls_cert_file) and request.password == "changeme"
    )):
        raise ValueError("Invalid username or password")

    # Serialize session issuance with credential updates, and reject password
    # checks that completed against an older copy of the account.
    challenge = str(uuid.uuid4()) if user.totp_enabled else None
    result = await db.execute(
        update(User).where(
            User.id == user.id,
            User.username == user.username,
            User.password_hash == user.password_hash,
            User.totp_enabled == user.totp_enabled,
        ).values(totp_challenge=challenge)
    )
    if result.rowcount != 1:
        raise ValueError("Invalid username or password")
    # Older versions could save new credentials and lose the browser session
    # before recording wizard progress. Resume after that step on sign-in.
    if (
        user.onboarding_completed_at is None
        and user.onboarding_credentials_saved_at is None
        and settings.admin_password != "changeme"
        and (
            request.username != settings.admin_username
            or request.password != settings.admin_password
        )
    ):
        user.onboarding_credentials_saved_at = datetime.now(timezone.utc)
    if challenge:
        session_token = create_access_token(
            user_id=user.id,
            username=user.username,
            scope="totp_only",
            expires_minutes=settings.totp_session_expire_minutes,
            jti=challenge,
        )
        await db.commit()
        return TOTPRequiredResponse(session_token=session_token)

    jti = str(uuid.uuid4())
    token = create_access_token(user_id=user.id, username=user.username, jti=jti)
    await _record_device(user.id, jti, ip_address, user_agent, db, device_id=device_id)
    await db.commit()
    return token


async def login_totp(
    session_token: str,
    totp_code: str,
    db: AsyncSession,
    ip_address: str | None = None,
    user_agent: str | None = None,
    device_id: str | None = None,
) -> str:
    try:
        payload = decode_token(session_token)
    except ValueError:
        raise ValueError("Invalid or expired session token")

    if payload.get("scope") != "totp_only":
        raise ValueError("Invalid session token scope")

    challenge = payload.get("jti")
    if not challenge or not payload.get("exp"):
        raise ValueError("Invalid or expired session token")

    now = datetime.now(timezone.utc)
    cutoff = int(now.timestamp()) - WINDOW_SECONDS
    # Reserve an attempt in SQLite before reading the secret. Reissuing a
    # challenge, changing IP, or hitting another worker cannot reset this budget.
    current_window = User.totp_failed_window > cutoff
    result = await db.execute(
        update(User).where(
            User.id == payload.get("sub"),
            User.totp_enabled.is_(True),
            User.totp_challenge == challenge,
            or_(
                User.totp_failed_window.is_(None),
                ~current_window,
                User.totp_failures < MAX_ATTEMPTS,
            ),
        ).values(
            totp_failures=case((current_window, User.totp_failures + 1), else_=1),
            totp_failed_window=case(
                (current_window, User.totp_failed_window), else_=int(now.timestamp()),
            ),
        )
    )
    if result.rowcount != 1:
        raise ValueError("Invalid, expired, or rate-limited verification attempt")
    result = await db.execute(select(User).where(User.id == payload.get("sub")))
    user = result.scalar_one_or_none()

    if not user or not user.totp_secret:
        await db.commit()
        raise ValueError("User not found or TOTP not configured")

    matched = matching_totp_step(user.totp_secret, totp_code, now, user.totp_last_step)
    if matched is None:
        await db.commit()
        raise ValueError("Invalid TOTP code")

    user.totp_last_step = matched
    user.totp_challenge = None
    user.totp_failures = 0
    user.totp_failed_window = None

    jti = str(uuid.uuid4())
    token = create_access_token(user_id=user.id, username=user.username, jti=jti)
    await _record_device(user.id, jti, ip_address, user_agent, db, device_id=device_id)
    await db.commit()
    return token


async def setup_2fa(
    user: User, db: AsyncSession, *, resume_pending: bool = False,
) -> TOTPSetupResponse:
    if user.totp_enabled:
        raise ValueError("Disable existing 2FA before configuring a new authenticator")
    secret = user.pending_totp_secret if resume_pending else None
    if secret is None:
        secret = pyotp.random_base32()
    totp = pyotp.TOTP(secret)
    uri = totp.provisioning_uri(name=user.username, issuer_name="CarbonPanel")

    img = qrcode.make(uri)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    qr_b64 = base64.b64encode(buf.getvalue()).decode()

    if user.pending_totp_secret != secret:
        user.pending_totp_secret = secret
    await db.commit()

    return TOTPSetupResponse(secret=secret, otpauth_uri=uri, qr_png_b64=qr_b64)


def matching_totp_step(secret: str, code: str, now: datetime, last: int | None) -> int | None:
    totp = pyotp.TOTP(secret)
    step = int(now.timestamp()) // totp.interval
    return next(
        (candidate for candidate in (step + 1, step, step - 1)
         if (last is None or candidate > last)
         and pyotp.utils.strings_equal(totp.generate_otp(candidate), code)),
        None,
    )


async def verify_step_up(
    db: AsyncSession, user: User, current_password: str, current_totp_code: str | None = None,
) -> None:
    valid = await to_thread.run_sync(
        verify_password, current_password, user.password_hash, limiter=_PASSWORD_WORKERS,
    )
    if not valid:
        raise ValueError("Current password is incorrect")
    if not user.totp_enabled:
        current = await db.scalar(select(User.id).where(
            User.id == user.id, User.password_hash == user.password_hash,
            User.totp_enabled.is_(False),
        ))
        if current is None:
            raise ValueError("Account credentials changed. Sign in again.")
        return
    if not user.totp_secret or not current_totp_code:
        raise ValueError("Current 2FA code is required")
    matched = matching_totp_step(
        user.totp_secret, current_totp_code, datetime.now(timezone.utc), user.totp_last_step,
    )
    if matched is not None:
        result = await db.execute(update(User).where(
            User.id == user.id, User.password_hash == user.password_hash,
            User.totp_enabled.is_(True),
            or_(User.totp_last_step.is_(None), User.totp_last_step < matched),
        ).values(totp_last_step=matched))
        if result.rowcount == 1:
            await db.commit()
            return
    raise ValueError("Enter a fresh 2FA code from your authenticator")


async def revoke_other_sessions(
    user_id: str,
    keep_jti: str | None,
    db: AsyncSession,
) -> None:
    """Revoke every browser/device token except the caller's current session."""
    result = await db.execute(
        select(Device).where(
            Device.user_id == user_id,
            Device.revoked == False,  # noqa: E712
        )
    )
    for device in result.scalars():
        if keep_jti and device.jti == keep_jti:
            continue
        device.revoked = True
        db.add(device)


async def enable_2fa(
    user: User,
    current_password: str,
    totp_code: str,
    keep_jti: str | None,
    db: AsyncSession,
) -> None:
    await verify_step_up(db, user, current_password)
    await confirm_2fa_setup(user, totp_code, keep_jti, db)


async def confirm_2fa_setup(
    user: User, totp_code: str, keep_jti: str | None, db: AsyncSession,
) -> None:
    if user.totp_enabled:
        raise ValueError("2FA is already enabled")
    if not user.pending_totp_secret:
        raise ValueError("No pending TOTP setup. Call setup first.")

    step = matching_totp_step(user.pending_totp_secret, totp_code, datetime.now(timezone.utc), None)
    if step is None:
        raise ValueError("Invalid TOTP code")

    user.totp_secret = user.pending_totp_secret
    user.pending_totp_secret = None
    user.totp_enabled = True
    user.totp_challenge = None
    user.totp_last_step = step
    db.add(user)
    await revoke_other_sessions(user.id, keep_jti, db)
    await db.commit()


async def change_profile(
    user: User,
    request: ChangeProfileRequest,
    db: AsyncSession,
    *,
    ip_address: str | None,
    user_agent: str | None,
    device_id: str | None,
) -> str | None:
    await verify_step_up(db, user, request.current_password, request.current_totp_code)

    await apply_profile_changes(user, request, db)

    if not (request.new_username or request.new_password):
        return None

    user.totp_challenge = None
    await revoke_other_sessions(user.id, None, db)
    jti = str(uuid.uuid4())
    await _record_device(user.id, jti, ip_address, user_agent, db, device_id=device_id)
    await db.commit()
    return create_access_token(user.id, user.username, jti=jti)


async def apply_profile_changes(user: User, request: ProfileChanges, db: AsyncSession) -> None:
    if request.new_username and request.new_username != user.username:
        result = await db.execute(select(User).where(User.username == request.new_username))
        if result.scalar_one_or_none():
            raise ValueError("Username already taken")
        user.username = request.new_username

    if request.new_password:
        if request.new_password == "changeme":
            raise ValueError("Choose a password other than the default")
        user.password_hash = await to_thread.run_sync(
            hash_password, request.new_password, limiter=_PASSWORD_WORKERS,
        )


async def disable_2fa(
    user: User,
    current_password: str,
    totp_code: str,
    keep_jti: str | None,
    db: AsyncSession,
) -> None:
    await verify_step_up(db, user, current_password, totp_code)
    if not user.totp_enabled or not user.totp_secret:
        raise ValueError("2FA is not enabled")

    user.totp_enabled = False
    user.totp_challenge = None
    user.totp_last_step = None
    user.totp_secret = None
    user.pending_totp_secret = None
    db.add(user)
    await revoke_other_sessions(user.id, keep_jti, db)
    await db.commit()
