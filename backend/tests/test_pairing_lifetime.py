from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from starlette.requests import Request

from app.api import devices, pairing
from app.config import Settings
from app.core.dependencies import _authenticate
from app.core.security import create_access_token, decode_token
from app.models.device import Device
from app.models.user import User


def request(token=None):
    return Request({
        "type": "http",
        "headers": [(b"authorization", f"Bearer {token}".encode())] if token else [],
        "client": ("192.0.2.1", 1234),
    })


def test_pairing_default_and_invalid_lifetime():
    assert Settings(_env_file=None).device_token_expire_days == 90
    with pytest.raises(ValidationError):
        Settings(_env_file=None, device_token_expire_days=-1)


def test_browser_and_temporary_tokens_still_expire():
    for scope in ("full", "totp"):
        payload = decode_token(create_access_token("user", "admin", scope=scope))
        assert payload["exp"] > payload["iat"]
    with pytest.raises(ValueError):
        decode_token(create_access_token("user", "admin", expires_minutes=-1))


@pytest.mark.asyncio
@pytest.mark.parametrize("days", [0, 90])
async def test_pairing_lifetime_and_immediate_revocation(monkeypatch, days):
    monkeypatch.setattr(pairing.settings, "device_token_expire_days", days)
    monkeypatch.setattr(pairing.brute_force, "is_banned", lambda _: False)
    monkeypatch.setattr(pairing.brute_force, "record_success", lambda _: None)
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as connection:
            await connection.run_sync(User.__table__.create)
            await connection.run_sync(Device.__table__.create)
        async with async_sessionmaker(engine, expire_on_commit=False)() as db:
            user = User(id="user", username="admin", password_hash="unused")
            db.add(user)
            await db.commit()
            issuer = Device(user_id=user.id, jti="issuer", name="Browser")
            db.add(issuer)
            await db.commit()
            code, status_id, _ = pairing.pairing.generate(user.id, issuer.jti)
            assert code != status_id
            assert pairing.pairing.peek(code, user.id, issuer.jti) == ("expired", None)
            response = await pairing.claim_pairing(
                pairing.ClaimRequest(code=code, device_name="Test phone"), request(), db,
            )
            payload = decode_token(response.token)
            device = (await db.execute(select(Device).where(Device.kind == "android"))).scalar_one()
            assert payload["jti"] == device.jti
            assert device.kind == "android"
            assert isinstance(response.model_dump(mode="json")["expires_at"], str)
            if days:
                expected = datetime.now(timezone.utc) + timedelta(days=days)
                assert abs(payload["exp"] - expected.timestamp()) < 5
                assert abs((device.expires_at - expected.replace(tzinfo=None)).total_seconds()) < 5
            else:
                assert "exp" not in payload
                assert device.expires_at is None
            # The code cannot be replayed after a successful claim.
            assert pairing.pairing.claim(code) is None
            authenticated = request(response.token)
            assert await _authenticate(authenticated, db) == user.id
            # Revoke after warming the authentication cache: denial must be immediate.
            await devices.revoke_device(device.id, user, db)
            with pytest.raises(HTTPException) as error:
                await _authenticate(authenticated, db)
            assert error.value.status_code == 401

            # Even a correctly signed permanent token needs a registered device.
            unregistered = create_access_token(user.id, user.username, non_expiring=True)
            with pytest.raises(HTTPException) as error:
                await _authenticate(request(unregistered), db)
            assert error.value.status_code == 401
            with pytest.raises(ValueError):
                decode_token(response.token + "tampered")

            pending_code, _, _ = pairing.pairing.generate(user.id, issuer.jti)
            await devices.revoke_device(issuer.id, user, db)
            with pytest.raises(HTTPException) as denied:
                await pairing.claim_pairing(
                    pairing.ClaimRequest(code=pending_code), request(), db,
                )
            assert denied.value.status_code == 400
    finally:
        await engine.dispose()
