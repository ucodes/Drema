"""Пропущенное кормление: запись задним числом. База фейковая."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import httpx
import pytest

from app.api.deps import Access, child_access
from app.api.main import app
from app.api.routes import care
from app.core.feeding import count_feeds
from app.models import Child, Membership, User

NOW = datetime(2027, 1, 1, 12, 0, tzinfo=timezone.utc)  # 15:00 в Москве


@pytest.fixture
def env(monkeypatch):
    rows, messages = [], []

    class FakeSession:
        def add_all(self, new):
            rows.extend(new)

        async def flush(self):
            for i, r in enumerate(rows, 1):
                r.id = i

    async def premium(self):
        return None

    async def after(session, child, user, text=None):
        messages.append(text)

    acc = Access(User(id=1), Child(id=7, timezone="Europe/Moscow"), Membership(role="member"), FakeSession())
    monkeypatch.setattr(Access, "require_premium", premium)
    monkeypatch.setattr(care, "after_change", after)
    monkeypatch.setattr(care, "utcnow", lambda: NOW)
    monkeypatch.setitem(app.dependency_overrides, child_access, lambda: acc)

    async def post(**body):
        body["start"] = (NOW - timedelta(minutes=body.pop("ago"))).isoformat()
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            return await client.post("/api/children/7/care/past-feeding", json=body)

    return SimpleNamespace(post=post, rows=rows, messages=messages)


@pytest.mark.parametrize("last,order", [("left", ["breast_right", "breast_left"]), ("right", ["breast_left", "breast_right"])])
async def test_both_sides_are_one_feeding(env, last, order):
    assert (await env.post(kind="breast", ago=60, left_min=10, right_min=15, last=last)).status_code == 200
    first, second = env.rows
    assert [first.type, second.type] == order
    assert first.end_at == second.start_at
    assert second.end_at - first.start_at == timedelta(minutes=25)
    assert count_feeds(env.rows) == 1


async def test_one_side(env):
    assert (await env.post(kind="breast", ago=60, left_min=0, right_min=7)).status_code == 200
    assert [r.type for r in env.rows] == ["breast_right"]
    assert env.messages[0].endswith("покормили (правая 7 мин) в 14:00")


async def test_bottle_and_pump(env):
    await env.post(kind="bottle", ago=24 * 60, amount_ml=120)
    await env.post(kind="pump", ago=30, amount_ml=60)
    assert [(r.type, r.amount_ml) for r in env.rows] == [("bottle", 120), ("pump", 60)]
    assert env.messages == ["бутылочка 120 мл вчера в 15:00", "сцеживание 60 мл в 14:30"]
    assert count_feeds(env.rows) == 1  # сцеживание — не кормление


@pytest.mark.parametrize("body", [
    {"kind": "breast", "ago": 60},  # ни одной минуты
    {"kind": "breast", "ago": 5, "left_min": 20},  # закончилось бы в будущем
    {"kind": "bottle", "ago": -10, "amount_ml": 100},  # ещё не наступило
])
async def test_wrong_time_is_refused(env, body):
    r = await env.post(**body)
    assert r.status_code == 400 and isinstance(r.json()["detail"], str)
    assert env.rows == []
