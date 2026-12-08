import httpx
import pyotp
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api import auth
from app.config import settings
from app.core.dependencies import COOKIE_NAME
from app.core.security import hash_password
from app.database import get_db
from app.models.device import Device
from app.models.user import User


@pytest.mark.asyncio
@pytest.mark.parametrize("previously_changed", [False, True])
async def test_initial_setup_keeps_browser_session_and_persists_progress(
    monkeypatch, previously_changed
):
    monkeypatch.setattr(settings, "admin_username", "admin")
    monkeypatch.setattr(settings, "admin_password", "initial test password")
    changes = {"new_username": "operator", "new_password": "replacement test password"}
    credentials = (
        {"username": "operator", "password": changes["new_password"]}
        if previously_changed
        else {"username": "admin", "password": "initial test password"}
    )
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def database():
        async with sessions() as db:
            yield db

    app = FastAPI()
    app.include_router(auth.router)
    app.dependency_overrides[get_db] = database
    try:
        async with engine.begin() as conn:
            await conn.run_sync(User.__table__.create)
            await conn.run_sync(Device.__table__.create)
        async with sessions() as db:
            db.add(
                User(
                    username=credentials["username"],
                    password_hash=hash_password(credentials["password"]),
                )
            )
            await db.commit()

        transport = httpx.ASGITransport(app=app)
        async with (
            httpx.AsyncClient(transport=transport, base_url="https://panel.test") as browser,
            httpx.AsyncClient(transport=transport, base_url="https://panel.test") as other_browser,
        ):
            assert (await browser.put("/auth/onboarding/profile", json={})).status_code == 401
            assert (await browser.post("/auth/login", json=credentials)).is_success
            assert (await other_browser.post("/auth/login", json=credentials)).is_success
            info = (await browser.get("/auth/me")).json()
            assert info["onboarding_credentials_saved"] is previously_changed
            if not previously_changed:
                session = browser.cookies.get(COOKIE_NAME)
                saved = await browser.put("/auth/onboarding/profile", json=changes)
                assert saved.status_code == 200, saved.text
                assert saved.json()["onboarding_credentials_saved"] is True
                assert browser.cookies.get(COOKIE_NAME) == session
                assert (await browser.get("/auth/me")).is_success
                assert (await other_browser.get("/auth/me")).status_code == 401
            assert (await browser.put("/auth/onboarding/profile", json=changes)).status_code == 403

            browser.cookies.clear()
            signed_in = await browser.post(
                "/auth/login",
                json={"username": "operator", "password": changes["new_password"]},
            )
            assert signed_in.status_code == 200
            me = (await browser.get("/auth/me")).json()
            assert me["onboarding_credentials_saved"] is True
            assert me["onboarding_completed"] is False

            setup = await browser.post("/auth/onboarding/2fa/setup")
            assert setup.status_code == 200, setup.text
            assert setup.headers["cache-control"] == "no-store"
            resumed_setup = await browser.post("/auth/onboarding/2fa/setup")
            assert resumed_setup.status_code == 200, resumed_setup.text
            assert resumed_setup.json()["secret"] == setup.json()["secret"]
            code = pyotp.TOTP(setup.json()["secret"]).now()
            enabled = await browser.post("/auth/onboarding/2fa/enable", json={"totp_code": code})
            assert enabled.status_code == 200, enabled.text
            assert enabled.json()["totp_enabled"] is True
            assert (await browser.post("/auth/onboarding/complete")).json()["onboarding_completed"]
            assert (await browser.get("/auth/me")).json()["onboarding_completed"]
            assert (await browser.post("/auth/onboarding/2fa/setup")).status_code == 403
    finally:
        await engine.dispose()
