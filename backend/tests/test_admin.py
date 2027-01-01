"""ADMIN_IDS и FREE_IDS: бессрочный доступ без подписки; страница статистики — только для ADMIN_IDS."""
from __future__ import annotations

from datetime import date

import httpx
import pytest
from pydantic import ValidationError

from app.api.auth import current_user
from app.api.main import app
from app.config import Settings, settings
from app.db import get_session
from app.models import Child, User
from app.services import admin as admin_svc
from app.services import subscription as sub

ADMIN, OTHER, FRIEND = 1001, 2002, 3003


@pytest.fixture(autouse=True)
def admin_ids(monkeypatch):
    monkeypatch.setitem(settings.__dict__, "admins", frozenset({ADMIN}))
    monkeypatch.setitem(settings.__dict__, "free_users", frozenset({FRIEND}))


def test_admin_ids_are_parsed():
    assert Settings(admin_ids=" 1, 22 ,").admins == {1, 22}
    assert Settings(admin_ids="").admins == frozenset()
    assert Settings(free_ids="3,4").free_users == {3, 4}


def test_username_instead_of_id_is_reported():
    with pytest.raises(ValidationError, match="ADMIN_IDS"):
        Settings(admin_ids="1,@someone")
    with pytest.raises(ValidationError, match="FREE_IDS"):
        Settings(free_ids="@friend")


@pytest.mark.parametrize("user_id", [ADMIN, FRIEND])
async def test_unlimited_access_without_subscription(monkeypatch, user_id):
    async def no_subscription(session, user_id):
        return None

    monkeypatch.setattr(sub, "active_until", no_subscription)
    assert await sub.is_premium_child(None, Child(created_by_id=user_id))
    assert await sub.days_left(None, user_id) is None
    assert not await sub.is_premium_child(None, Child(created_by_id=OTHER))
    assert await sub.days_left(None, OTHER) == 0


@pytest.mark.parametrize("path", ["/api/admin/stats", "/api/admin/users"])
@pytest.mark.parametrize("user_id,status", [(OTHER, 403), (FRIEND, 403), (ADMIN, 200)])
async def test_admin_pages_are_only_for_admins(monkeypatch, path, user_id, status):
    async def fake(*args):
        return {"ok": True}

    monkeypatch.setattr(admin_svc, "overview", fake)
    monkeypatch.setattr(admin_svc, "list_users", fake)
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: User(id=user_id))
    monkeypatch.setitem(app.dependency_overrides, get_session, lambda: None)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.get(path)).status_code == status


def test_days_without_events_are_zeros():
    rows = admin_svc.fill_days({date(2026, 3, 1): 4}, last=date(2026, 3, 2), days=3)
    assert rows == [{"date": "2026-02-28", "value": 0}, {"date": "2026-03-01", "value": 4},
                    {"date": "2026-03-02", "value": 0}]
