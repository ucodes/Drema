"""Фотоальбом: одно фото на месяц, замена и удаление не оставляют лишних файлов. База фейковая, файлы настоящие."""
from __future__ import annotations

from types import SimpleNamespace

import httpx
import pytest

from app.api.deps import Access, child_access
from app.api.main import app
from app.api.routes import album
from app.config import settings
from app.models import AlbumPhoto, Child, Membership, User
from app.services.photos import album_dir, remove_album, save_album_photo

JPEG = b"\xff\xd8\xff" + b"0" * 50


@pytest.fixture
def env(monkeypatch, tmp_path):
    rows: dict[int, AlbumPhoto] = {}

    class FakeSession:
        fail = False

        async def execute(self, stmt):  # только upsert: чтение подменено ниже
            p = stmt.compile().params
            rows[p["month"]] = AlbumPhoto(child_id=p["child_id"], month=p["month"], file=p["file"])

        async def delete(self, row):
            del rows[row.month]

        async def commit(self):
            if self.fail:
                raise RuntimeError("db is down")

    async def find(acc, month):
        return rows.get(month)

    async def premium(self):
        return None

    session = FakeSession()
    acc = Access(User(id=1), Child(id=7), Membership(role="member"), session)
    monkeypatch.setattr(settings, "media_dir", tmp_path)
    monkeypatch.setattr(album, "_album_row", find)
    monkeypatch.setattr(Access, "require_premium", premium)
    monkeypatch.setitem(app.dependency_overrides, child_access, lambda: acc)

    async def call(method: str, month: int, photo: bytes = JPEG, query: str = ""):
        files = {"photo": ("p.jpg", photo), "small": ("s.jpg", JPEG)} if method == "PUT" else None
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.request(method, f"/api/children/7/album/{month}{query}", files=files)

    return SimpleNamespace(call=call, rows=rows, session=session,
                           files=lambda: sorted(f.name for f in album_dir(7).glob("*")) if album_dir(7).exists() else [])


async def test_add_read_replace_delete(env):
    first = (await env.call("PUT", 3)).json()["v"]
    assert env.files() == sorted([f"{first}.jpg", f"{first}_s.jpg"])
    assert (await env.call("GET", 3)).content == JPEG

    second = (await env.call("PUT", 3, photo=JPEG + b"new")).json()["v"]
    assert env.files() == sorted([f"{second}.jpg", f"{second}_s.jpg"])
    assert (await env.call("GET", 3)).content == JPEG + b"new"
    assert (await env.call("GET", 3, query="?small=true")).content == JPEG

    assert (await env.call("DELETE", 3)).status_code == 200
    assert env.files() == [] and (await env.call("GET", 3)).status_code == 404


@pytest.mark.parametrize("month,photo", [(-1, JPEG), (37, JPEG), (3, b"<html>"), (3, JPEG + b"0" * album.MAX_PHOTO)])
async def test_bad_month_or_file_is_refused(env, month, photo):
    assert (await env.call("PUT", month, photo=photo)).status_code == 400
    assert env.files() == [] and env.rows == {}


async def test_old_photo_survives_failed_replace(env):
    first = (await env.call("PUT", 3)).json()["v"]
    env.session.fail = True
    assert (await env.call("PUT", 3)).status_code == 500
    assert env.files() == sorted([f"{first}.jpg", f"{first}_s.jpg"])


def test_album_of_deleted_diary_is_removed(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "media_dir", tmp_path)
    save_album_photo(7, JPEG, JPEG)
    save_album_photo(8, JPEG, JPEG)
    remove_album(7)
    remove_album(7)  # альбома уже нет — не ошибка
    assert not album_dir(7).exists() and len(list(album_dir(8).iterdir())) == 2
