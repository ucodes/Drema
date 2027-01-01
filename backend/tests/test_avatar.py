"""Смена фото малыша: приложение должно сразу узнать о новом снимке."""
import pkgutil
from datetime import date
from importlib import import_module
from types import SimpleNamespace

from app.api import routes
from app.api.routes import children
from app.api.serial import child_dict
from app.db import get_session
from app.models import Child


class Upload:
    content_type = "image/jpeg"

    async def read(self) -> bytes:
        return b"\xff\xd8\xffphoto"


async def test_photo_version_changes_with_every_upload(tmp_path, monkeypatch):
    monkeypatch.setattr(children.settings, "media_dir", tmp_path)
    child = Child(id=1, birth_date=date(2026, 9, 20), timezone="Europe/Moscow")
    acc = SimpleNamespace(child=child, is_creator=True)
    seen = [child_dict(child)["photo_v"]]
    for _ in range(3):
        await children.upload_photo(Upload(), acc)
        seen.append(child_dict(child)["photo_v"])
    assert seen[0] is None and len(set(seen)) == 4
    assert [f.name for f in tmp_path.iterdir()] == [seen[-1]]  # прежние файлы удалены


def test_changes_are_saved_before_the_response():
    """Иначе приложение, сразу перечитав данные, может получить старые."""
    def sessions(dep):
        for d in dep.dependencies:
            if d.call is get_session:
                yield d
            yield from sessions(d)

    modules = [import_module(f"app.api.routes.{m.name}") for m in pkgutil.iter_modules(routes.__path__)]
    found = [d for m in modules for r in m.router.routes for d in sessions(r.dependant)]
    assert len(found) > 40 and all(d.scope == "function" for d in found)
