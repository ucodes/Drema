"""Дата прорезывания: не из будущего и не раньше рождения. База фейковая."""
from __future__ import annotations

from datetime import date, timedelta

import httpx
import pytest

from app.api.deps import Access, child_access
from app.api.main import app
from app.core.timeutil import local_date, utcnow
from app.models import Child, Membership, User

TZ = "Europe/Moscow"
BORN = date(2026, 3, 1)


class FakeSession:
    def __init__(self) -> None:
        self.calls = 0

    async def execute(self, stmt):
        self.calls += 1


@pytest.fixture
def put(monkeypatch):
    session = FakeSession()

    async def premium(self):
        return None

    monkeypatch.setattr(Access, "require_premium", premium)
    acc = Access(User(id=1), Child(id=7, birth_date=BORN, timezone=TZ), Membership(role="creator"), session)
    monkeypatch.setitem(app.dependency_overrides, child_access, lambda: acc)

    async def call(code: str, when: date | None) -> tuple[int, int]:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            r = await client.put(f"/api/children/7/teeth/{code}", json={"erupted_on": when and when.isoformat()})
        return r.status_code, session.calls

    return call


async def test_past_date_today_and_removal_are_saved(put):
    today = local_date(utcnow(), TZ)
    assert await put("UR4", BORN) == (200, 1)
    assert await put("UR4", today) == (200, 2)
    assert await put("UR4", None) == (200, 3)


async def test_impossible_dates_are_refused(put):
    assert await put("UR4", local_date(utcnow(), TZ) + timedelta(days=1)) == (400, 0)
    assert await put("UR4", BORN - timedelta(days=1)) == (400, 0)
    assert await put("XX9", BORN) == (400, 0)
