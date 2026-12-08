import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.types import EncryptedString


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(
        String,
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    username: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String, nullable=False)
    totp_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    totp_secret: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    pending_totp_secret: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    totp_challenge: Mapped[str | None] = mapped_column(String, nullable=True)
    totp_failed_window: Mapped[int | None] = mapped_column(Integer, nullable=True)
    totp_failures: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    totp_last_step: Mapped[int | None] = mapped_column(Integer, nullable=True)
    onboarding_credentials_saved_at: Mapped[datetime | None] = mapped_column(DateTime)
    onboarding_completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now(),
        onupdate=func.now(),
    )
