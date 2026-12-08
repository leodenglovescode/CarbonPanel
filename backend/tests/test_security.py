import asyncio
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pyotp
import pytest
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from starlette.requests import Request

from app.api.bookmarks import BookmarkIn
from app.config import Settings
from app.api.pairing import _is_https_endpoint
from app.core.dependencies import WebSocketSession, is_allowed_http_origin, run_websocket_stream
from app.core.security import (
    create_access_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.main import RequestBodyLimitMiddleware
from app.models.device import Device
from app.models.user import User
from app.schemas.auth import LoginRequest, TOTPRequiredResponse
from app.scripts import seed_admin
from app.services import auth_service
from app.services.auth_service import verify_step_up


@pytest.mark.asyncio
async def test_password_failures_do_not_ban_a_different_source(monkeypatch):
    from fastapi import HTTPException, Response
    from app.api import auth
    from app.core import brute_force

    credentials = LoginRequest(username="lockout-test", password="test-password")
    login = AsyncMock(side_effect=ValueError("Invalid username or password"))
    monkeypatch.setattr(auth.auth_service, "login", login)
    request = _request(None)
    failing_ip, operator_ip = "192.0.2.170", "192.0.2.171"
    try:
        request.scope["client"] = (failing_ip, 1234)
        for _ in range(brute_force.MAX_ATTEMPTS):
            with pytest.raises(HTTPException) as error:
                await auth.login(credentials, request, Response(), None)
            assert error.value.status_code == 401
        with pytest.raises(HTTPException) as error:
            await auth.login(credentials, request, Response(), None)
        assert error.value.status_code == 429

        request.scope["client"] = (operator_ip, 1234)
        login.side_effect = None
        login.return_value = "test-session"
        response = Response()
        assert (await auth.login(credentials, request, response, None)).success
        assert "set-cookie" in response.headers
    finally:
        brute_force.record_success(failing_ip, credentials.username)


@pytest.mark.asyncio
async def test_idle_websocket_closes_at_session_expiry():
    closed = AsyncMock()
    ws = SimpleNamespace(close=closed)
    session = WebSocketSession("user", "session", time.time() + 0.01)
    await asyncio.wait_for(
        run_websocket_stream(ws, session, asyncio.Event().wait()), timeout=1,
    )
    closed.assert_awaited_once_with(code=4001)


@pytest.mark.asyncio
async def test_bootstrap_skips_database_after_admin_rename(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(seed_admin, "engine", engine)
    monkeypatch.setattr(seed_admin, "AsyncSessionLocal", sessions)
    monkeypatch.setattr(seed_admin.settings, "admin_username", "admin")
    monkeypatch.setattr(seed_admin.settings, "admin_password", "changeme")
    try:
        with pytest.raises(ValueError, match="unique ADMIN_PASSWORD"):
            await seed_admin.seed()
        monkeypatch.setattr(seed_admin.settings, "admin_password", "test bootstrap password")
        await seed_admin.seed()
        async with sessions() as db:
            operator = (await db.scalars(select(User))).one()
            operator.username = "operator"
            await db.commit()
        await seed_admin.seed()
        async with sessions() as db:
            assert (await db.scalars(select(User.username))).all() == ["operator"]
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_totp_requires_a_fresh_challenge_and_time_step():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    secret = pyotp.random_base32()
    credentials = LoginRequest(username="operator", password="test operator password")
    try:
        async with engine.begin() as conn:
            await conn.run_sync(User.__table__.create)
            await conn.run_sync(Device.__table__.create)
        async with sessions() as db:
            db.add(User(
                username=credentials.username, password_hash=hash_password(credentials.password),
                totp_enabled=True, totp_secret=secret,
            ))
            await db.commit()
        async with sessions() as db:
            challenge = await auth_service.login(credentials, db)
            assert isinstance(challenge, TOTPRequiredResponse)
            code = pyotp.TOTP(secret).now()
            token = await auth_service.login_totp(challenge.session_token, code, db)
            assert decode_token(token)["scope"] == "full"
        async with sessions() as db:
            with pytest.raises(ValueError):
                await auth_service.login_totp(challenge.session_token, code, db)
        async with sessions() as db:
            fresh = await auth_service.login(credentials, db)
            assert isinstance(fresh, TOTPRequiredResponse)
            with pytest.raises(ValueError, match="Invalid TOTP code"):
                await auth_service.login_totp(fresh.session_token, code, db)
    finally:
        await engine.dispose()


def _request(origin: str | None, host: str = "panel.example") -> Request:
    headers = [(b"host", host.encode())]
    if origin:
        headers.append((b"origin", origin.encode()))
    return Request(
        {
            "type": "http",
            "method": "POST",
            "scheme": "https",
            "path": "/api/v1/settings/2fa/setup",
            "headers": headers,
            "server": (host, 443),
            "client": ("127.0.0.1", 1234),
        }
    )


def test_secure_configuration_rejects_weak_signing_secrets() -> None:
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(cookie_secure=True, secret_key="short")
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(
            tls_cert_file="/tmp/certificate.pem",
            secret_key="dev-secret-change-in-production",
        )
    Settings(cookie_secure=True, secret_key="x" * 32)


def test_pyjwt_round_trip_and_tamper_rejection() -> None:
    token = create_access_token("user-id", "admin")
    assert decode_token(token)["sub"] == "user-id"
    with pytest.raises(ValueError):
        decode_token(token + "tampered")


@pytest.mark.asyncio
async def test_step_up_requires_password_and_enabled_totp() -> None:
    secret = pyotp.random_base32()
    user = User(
        id="user-id",
        username="admin",
        password_hash=hash_password("correct horse battery staple"),
        totp_enabled=True,
        totp_secret=secret,
    )

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as conn:
            await conn.run_sync(User.__table__.create)
        async with async_sessionmaker(engine, expire_on_commit=False)() as db:
            db.add(user)
            await db.commit()
            password = "correct horse battery staple"
            code = pyotp.TOTP(secret).now()
            with pytest.raises(ValueError, match="password"):
                await verify_step_up(db, user, "wrong", code)
            with pytest.raises(ValueError, match="2FA"):
                await verify_step_up(db, user, password)
            await verify_step_up(db, user, password, code)
            with pytest.raises(ValueError, match="fresh"):
                await verify_step_up(db, user, password, code)
    finally:
        await engine.dispose()


@pytest.mark.parametrize(
    "url",
    [
        "javascript:alert(1)",
        "file:///etc/passwd",
        "https://u:p@host/",
        "https://:password@host/",
        "https://example.com/\nmalicious",
    ],
)
def test_bookmarks_reject_dangerous_urls(url: str) -> None:
    with pytest.raises(ValidationError):
        BookmarkIn(title="bad", url=url)


def test_bookmarks_allow_http_and_https() -> None:
    assert BookmarkIn(title="ok", url="https://example.com/path").url.startswith("https://")
    assert BookmarkIn(title="lan", url="http://192.168.1.2").url.startswith("http://")


def test_cookie_origin_guard_requires_same_or_trusted_origin() -> None:
    assert is_allowed_http_origin(_request("https://panel.example"))
    assert not is_allowed_http_origin(_request("https://evil.panel.example"))
    assert not is_allowed_http_origin(_request(None))
    spoofed = _request("https://evil.panel.example")
    spoofed.scope["headers"].append((b"x-forwarded-host", b"evil.panel.example"))
    assert not is_allowed_http_origin(spoofed)


def test_oversized_bcrypt_input_fails_without_raising() -> None:
    password_hash = hash_password("normal password")
    assert not verify_password("x" * 1000, password_hash)
    with pytest.raises(ValueError, match="72"):
        hash_password("é" * 40)


@pytest.mark.parametrize(
    ("url", "allowed"),
    [
        ("https://panel.example", True),
        ("HTTPS://panel.example", True),
        ("http://192.168.1.2", False),
        ("https://user@panel.example", False),
        ("https://:password@panel.example", False),
        ("https://panel.example/\nheader", False),
    ],
)
def test_pairing_accepts_only_clean_https_endpoints(url: str, allowed: bool) -> None:
    assert _is_https_endpoint(url) is allowed


@pytest.mark.asyncio
async def test_streaming_body_limit_rejects_chunked_overflow() -> None:
    messages = iter(
        [
            {"type": "http.request", "body": b"123", "more_body": True},
            {"type": "http.request", "body": b"456", "more_body": False},
        ]
    )
    sent: list[dict] = []

    async def receive() -> dict:
        return next(messages)

    async def send(message: dict) -> None:
        sent.append(message)

    async def consuming_app(scope: dict, receive, send) -> None:
        while True:
            message = await receive()
            if not message.get("more_body"):
                break
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    middleware = RequestBodyLimitMiddleware(consuming_app, max_bytes=5)
    await middleware(
        {"type": "http", "method": "POST", "headers": []},
        receive,
        send,
    )

    assert sent[0]["type"] == "http.response.start"
    assert sent[0]["status"] == 413
