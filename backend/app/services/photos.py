"""Файлы фотоальбома: media/album/<ребёнок>/<имя>.jpg и уменьшенная копия <имя>_s.jpg."""
from __future__ import annotations

import logging
import shutil
import uuid
from pathlib import Path

from app.config import settings

log = logging.getLogger(__name__)


def album_dir(child_id: int) -> Path:
    return settings.media_dir / "album" / str(child_id)


def album_file(child_id: int, name: str, small: bool = False) -> Path:
    return album_dir(child_id) / f"{name}{'_s' if small else ''}.jpg"


def save_album_photo(child_id: int, photo: bytes, small: bytes) -> str:
    name = uuid.uuid4().hex
    album_dir(child_id).mkdir(parents=True, exist_ok=True)
    album_file(child_id, name).write_bytes(photo)
    album_file(child_id, name, small=True).write_bytes(small)
    return name


def remove_album_photo(child_id: int, name: str) -> None:
    for small in (False, True):
        try:
            album_file(child_id, name, small).unlink(missing_ok=True)
        except OSError:
            log.warning("album photo %s was not removed", name, exc_info=True)


def remove_album(child_id: int) -> None:
    try:
        shutil.rmtree(album_dir(child_id))
    except FileNotFoundError:
        pass
    except OSError:
        log.warning("album of child %s was not removed", child_id, exc_info=True)
