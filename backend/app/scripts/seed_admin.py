"""Seed the admin user. Run with: python -m app.scripts.seed_admin"""

import argparse
import asyncio
import uuid

from sqlalchemy import select, text, update

from app.config import settings
from app.core.security import hash_password
from app.database import AsyncSessionLocal, Base, engine
from app.models.device import Device
from app.models.user import User


def bootstrap_password_hash() -> str:
    password = settings.admin_password
    if len(password) < 8 or password.strip().lower() in {"", "changeme"}:
        raise ValueError("Set a unique ADMIN_PASSWORD of at least eight characters")
    return hash_password(password)


async def seed(reset_password: bool = False) -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as db:
        if db.get_bind().dialect.name == "sqlite":
            await db.execute(text("BEGIN IMMEDIATE"))
        result = await db.execute(
            select(User).where(User.username == settings.admin_username)
        )
        existing = result.scalar_one_or_none()
        if existing:
            if reset_password:
                existing.password_hash = bootstrap_password_hash()
                existing.totp_challenge = None
                await db.execute(
                    update(Device).where(Device.user_id == existing.id).values(revoked=True)
                )
                await db.commit()
                print(f"Reset password for '{settings.admin_username}'.")
            else:
                print(
                    f"Admin user '{settings.admin_username}' already exists; "
                    "password left unchanged."
                )
            return

        if reset_password:
            raise ValueError("No user matches ADMIN_USERNAME")
        if await db.scalar(select(User.id).limit(1)):
            print("Database already has a user. Skipping administrator bootstrap.")
            return

        user = User(
            id=str(uuid.uuid4()),
            username=settings.admin_username,
            password_hash=bootstrap_password_hash(),
        )
        db.add(user)
        await db.commit()
        print(f"Created admin user '{settings.admin_username}'.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Create the initial CarbonPanel admin user.")
    parser.add_argument(
        "--reset-password",
        action="store_true",
        help="Replace the configured user’s password and revoke their device sessions.",
    )
    args = parser.parse_args()
    asyncio.run(seed(reset_password=args.reset_password))
