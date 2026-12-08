import asyncio
import time
from collections.abc import Coroutine
from dataclasses import dataclass
from urllib.parse import urlsplit

from fastapi import Depends, HTTPException, Request, Response, WebSocket, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.security import decode_token
from app.database import AsyncSessionLocal, get_db
from app.models.device import Device
from app.models.user import User

COOKIE_NAME = settings.cookie_name


def is_allowed_ws_origin(ws: WebSocket) -> bool:
    """Reject cross-site WebSocket handshakes (CSWSH).

    Unlike normal HTTP requests, the browser does not apply CORS to
    WebSocket handshakes and cookie SameSite enforcement on them is
    inconsistent across browsers — so with auth now living in a cookie,
    any other origin's page can do `new WebSocket(".../ws")` and have the
    browser attach it automatically unless the server checks Origin itself.
    """
    origin = ws.headers.get("origin")
    if not origin:
        return False
    if origin in settings.cors_origins:
        return True
    try:
        parsed = urlsplit(origin)
    except ValueError:
        return False
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return False
    scheme = "https" if ws.url.scheme == "wss" else "http"
    host = ws.headers.get("host", "")
    return f"{parsed.scheme}://{parsed.netloc}" == f"{scheme}://{host}"


def set_auth_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=settings.access_token_expire_minutes * 60,
        httponly=True,
        secure=bool(settings.cookie_secure or settings.tls_cert_file),
        samesite="lax",
        path="/",
    )


def clear_auth_cookie(response: Response) -> None:
    response.delete_cookie(key=COOKIE_NAME, path="/")


def _extract_token(request: Request) -> str | None:
    """Session cookie first, then `Authorization: Bearer`.

    Browsers keep using the httpOnly cookie exactly as before — the cookie is
    checked first so nothing about that path changes. The bearer fallback
    exists for paired native clients (Android), which have no cookie jar worth
    the name. Accepting bearer does not reopen CSRF: browsers never attach an
    Authorization header automatically, which is precisely why the cookie is
    the one that needs SameSite and the Origin checks on the WS handshake.
    """
    token = request.cookies.get(COOKIE_NAME)
    if token:
        return token
    scheme, _, param = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() == "bearer" and param:
        return param.strip()
    return None


def current_token_claims(request: Request) -> dict:
    token = _extract_token(request)
    if not token:
        return {}
    try:
        return decode_token(token)
    except ValueError:
        return {}


def current_token_jti(request: Request) -> str | None:
    return current_token_claims(request).get("jti")


def is_allowed_http_origin(request: Request) -> bool:
    """Validate browser origins for cookie-authenticated state changes."""
    origin = request.headers.get("origin")
    if origin in settings.cors_origins:
        return True
    if not origin:
        return request.headers.get("sec-fetch-site") == "same-origin"

    try:
        parsed = urlsplit(origin)
    except ValueError:
        return False
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return False
    scheme = request.scope.get("scheme", "http")
    host = request.headers.get("host", "")
    return f"{parsed.scheme}://{parsed.netloc}" == f"{scheme}://{host}"


async def device_is_active(db: AsyncSession, user_id: str, jti: str) -> bool:
    return await db.scalar(
        select(Device.id).join(User, User.id == Device.user_id).where(
            Device.user_id == user_id, Device.jti == jti, Device.revoked.is_(False)
        )
    ) is not None


CREDENTIALS_ERROR = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Could not validate credentials",
)


async def _authenticate(request: Request, db: AsyncSession) -> str:
    """Validate the caller's token and return their user_id.

    Does no User lookup — callers that need the ORM object do that themselves.
    """
    token = _extract_token(request)
    if not token:
        raise CREDENTIALS_ERROR
    try:
        payload = decode_token(token)
    except ValueError:
        raise CREDENTIALS_ERROR

    if payload.get("scope") != "full":
        raise CREDENTIALS_ERROR

    user_id: str | None = payload.get("sub")
    if not user_id:
        raise CREDENTIALS_ERROR

    # Every full token issued by supported releases has a JTI. Accepting old
    # JTI-less tokens would make password/2FA session revocation impossible.
    jti: str | None = payload.get("jti")
    if not jti:
        raise CREDENTIALS_ERROR
    if not await device_is_active(db, user_id, jti):
        raise CREDENTIALS_ERROR

    return user_id


async def get_current_user(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> User:
    user_id = await _authenticate(request, db)
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise CREDENTIALS_ERROR
    return user


@dataclass(frozen=True)
class WebSocketSession:
    user_id: str
    jti: str
    expires_at: float | None

    async def active(self) -> bool:
        if self.expires_at is not None and time.time() >= self.expires_at:
            return False
        async with AsyncSessionLocal() as db:
            return await device_is_active(db, self.user_id, self.jti)


async def authenticate_ws(ws: WebSocket) -> WebSocketSession | None:
    try:
        payload = decode_token(ws.cookies.get(COOKIE_NAME, ""))
    except ValueError:
        return None
    user_id, jti = payload.get("sub"), payload.get("jti")
    if payload.get("scope") != "full" or not user_id or not jti:
        return None
    expiry = payload.get("exp")
    session = WebSocketSession(user_id, jti, float(expiry) if expiry is not None else None)
    return session if await session.active() else None


async def run_websocket_stream(
    ws: WebSocket, session: WebSocketSession, stream: Coroutine,
) -> None:
    async def watch_session() -> None:
        while True:
            delay = 5.0
            if session.expires_at is not None:
                delay = min(delay, max(0, session.expires_at - time.time()))
            await asyncio.sleep(delay)
            if not await session.active():
                return

    worker = asyncio.create_task(stream)
    watcher = asyncio.create_task(watch_session())
    try:
        done, _ = await asyncio.wait((worker, watcher), return_when=asyncio.FIRST_COMPLETED)
        if worker in done:
            await worker
        else:
            # Stop writes before closing the connection and running stream cleanup.
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)
            try:
                await ws.close(code=4001)
            except (RuntimeError, OSError):
                pass
            await watcher
    finally:
        worker.cancel()
        watcher.cancel()
        await asyncio.gather(worker, watcher, return_exceptions=True)


async def require_auth(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> str:
    """Auth check for hot polling endpoints, returning only the user_id.

    Skips the User row fetch entirely. Uses a single database query for the shared
    session check. Use it only
    where the endpoint genuinely doesn't need the User object — everything
    else should keep using get_current_user.
    """
    return await _authenticate(request, db)
