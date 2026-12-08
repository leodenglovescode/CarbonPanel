"""Check managed-job security boundaries without touching host crontabs."""

import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import FastAPI

from app.api import cron
from app.core.dependencies import get_current_user
from app.database import get_db
from app.services import cron_service


@pytest.mark.asyncio
async def test_cron_writes_require_step_up(monkeypatch):
    app = FastAPI()
    app.include_router(cron.router)
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id="test-user")
    app.dependency_overrides[get_db] = lambda: None
    monkeypatch.setattr(
        cron, "verify_step_up", AsyncMock(side_effect=ValueError("Fresh code required"))
    )
    mutations = [AsyncMock() for _ in range(3)]
    for name, mock in zip(("create_job", "update_job", "delete_job"), mutations):
        monkeypatch.setattr(cron_service, name, mock)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app), base_url="https://panel"
    ) as client:
        for method, path in (
            ("POST", "/managed"),
            ("PUT", "/managed/id"),
            ("DELETE", "/managed/id"),
        ):
            body = {"label": "test", "schedule": "0 * * * *", "command": "date"}
            assert (await client.request(method, "/cron" + path, json=body)).status_code == 422
            body["current_password"] = "test-password"
            assert (await client.request(method, "/cron" + path, json=body)).status_code == 403
    for mock in mutations:
        mock.assert_not_awaited()


def test_migration_preserves_unmanaged_jobs_and_is_retryable(monkeypatch):
    path = Path(__file__).resolve().parents[2] / "scripts/migrate-cron.py"
    spec = importlib.util.spec_from_file_location("migrate_cron", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    managed = b"# carbonpanel-job id=a12345678901 label=test\n0 0 * * * date\n"
    local = b"0 1 * * * date\n"
    tables = {"carbonpanel": local + managed, migration.JOBS_USER: managed}

    def crontab(user, content=None):
        if content is not None:
            tables[user] = content
        return tables[user]

    monkeypatch.setattr(migration, "crontab", crontab)
    migration.migrate("carbonpanel")
    migration.migrate("carbonpanel")
    assert tables == {"carbonpanel": local, migration.JOBS_USER: managed}
