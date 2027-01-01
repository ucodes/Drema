"""Удаление дневника: только создатель, участники узнают об этом, чат очищается. База и Telegram — фейковые."""
from __future__ import annotations

from types import SimpleNamespace

import httpx
import pytest
from aiogram.types import ReplyKeyboardRemove

from app.api.deps import Access, child_access
from app.api.main import app
from app.models import Child, Membership, User
from app.services import family, notify


class FakeBot:
    def __init__(self, blocked: tuple[int, ...] = ()) -> None:
        self.sent: dict[int, tuple[str, object]] = {}
        self.unpinned: list[tuple[int, int]] = []
        self.blocked = blocked

    async def send_message(self, chat_id, text, reply_markup=None, **kw):
        if chat_id in self.blocked:
            raise RuntimeError("bot was blocked by the user")
        self.sent[chat_id] = (text, reply_markup)

    async def unpin_chat_message(self, chat_id, message_id):
        self.unpinned.append((chat_id, message_id))


class FakeSession:
    """Помнит удалённое; дневник один."""

    def __init__(self, child: Child) -> None:
        self.child, self.deleted, self.commits = child, [], 0

    async def get(self, model, key):
        return self.child

    async def delete(self, obj):
        self.deleted.append(obj)

    async def commit(self):
        self.commits += 1

    async def flush(self):
        pass


@pytest.fixture
def diary(monkeypatch, tmp_path):
    """Дневник пользователя 1 (создатель) и 2 (участник) с фото на диске."""
    child = Child(id=7, name="Аня", photo_path="child_7.jpg", created_by_id=1)
    people = [(User(id=i, first_name=n, active_child_id=7), Membership(child_id=7, user_id=i, role=r))
              for i, n, r in ((1, "Света", "creator"), (2, "Петя", "member"))]

    async def members(session, child_id):
        return people

    async def membership(session, child_id, user_id):
        return next((m for u, m in people if u.id == user_id), None)

    monkeypatch.setattr(family, "child_members", members)
    monkeypatch.setattr(family, "get_membership", membership)
    monkeypatch.setattr(family.settings, "media_dir", tmp_path)
    photo = tmp_path / "child_7.jpg"
    photo.write_bytes(b"jpg")
    album = tmp_path / "album" / "7"
    album.mkdir(parents=True)
    (album / "x.jpg").write_bytes(b"jpg")
    return SimpleNamespace(child=child, people=people, photo=photo, album=album, session=FakeSession(child))


async def test_creator_deletes_diary_with_photo(diary):
    creator = diary.people[0][0]
    members = await family.delete_diary(diary.session, 7, creator)
    assert [(u.id, was_open) for u, was_open in members] == [(1, True), (2, True)]
    assert diary.session.deleted == [diary.child] and diary.session.commits == 1
    assert not diary.photo.exists()
    assert not diary.album.exists()
    assert all(u.active_child_id is None for u, _m in diary.people)


async def test_member_and_stranger_cannot_delete(diary):
    for user in (diary.people[1][0], User(id=3)):
        assert await family.delete_diary(diary.session, 7, user) is None
    assert diary.session.deleted == [] and diary.photo.exists()


async def test_photo_stays_if_database_fails(diary):
    async def broken():
        raise RuntimeError("db is down")

    diary.session.commit = broken
    with pytest.raises(RuntimeError):
        await family.delete_diary(diary.session, 7, diary.people[0][0])
    assert diary.photo.exists()


async def test_leaving_alone_does_not_delete(diary):
    del diary.people[1]
    assert "Удалить дневник" in await family.leave(diary.session, 7, diary.people[0][0])
    assert diary.session.deleted == []


async def test_members_are_told_and_chat_is_cleaned(monkeypatch):
    async def no_child(session, user):
        return None

    bot = FakeBot(blocked=(2,))
    monkeypatch.setattr(notify, "get_bot", lambda: bot)
    monkeypatch.setattr(notify, "get_active_child", no_child)
    creator = User(id=1, first_name="<Света>", pinned_message_id=50, pinned_text="спит")
    blocked, other = User(id=2), User(id=3, pinned_message_id=60, pinned_text="другой малыш")
    await notify.after_diary_deleted(None, "Аня <3", creator, [(creator, True), (blocked, True), (other, False)])

    text, markup = bot.sent[1]
    assert "Аня &lt;3 удалён" in text and "/start" in text and isinstance(markup, ReplyKeyboardRemove)
    assert bot.unpinned == [(1, 50)] and creator.pinned_message_id is None
    # У третьего открыт другой дневник: только сообщение, его кнопки и закреп не трогаем
    assert "&lt;Света&gt;" in bot.sent[3][0] and bot.sent[3][1] is None and other.pinned_message_id == 60


@pytest.mark.parametrize("role,status", [("creator", 200), ("member", 403)])
async def test_api_allows_only_creator(monkeypatch, diary, role, status):
    async def quiet(*args):
        return None

    user = diary.people[0 if role == "creator" else 1][0]
    monkeypatch.setattr("app.api.routes.children.after_diary_deleted", quiet)
    monkeypatch.setitem(app.dependency_overrides, child_access,
                        lambda: Access(user, diary.child, Membership(role=role), diary.session))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.delete("/api/children/7")).status_code == status
    assert bool(diary.session.deleted) == (status == 200)
