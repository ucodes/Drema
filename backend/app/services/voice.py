"""Точка расширения: голосовой ввод.

План: скачать голосовое по file_id → распознать (Whisper / облачный STT) → передать текст в
app.core.parser.parse_message — тот же парсер, что и для текстовых отметок.
"""
from __future__ import annotations


class VoiceNotAvailable(Exception):
    pass


async def transcribe(file_id: str) -> str:
    raise VoiceNotAvailable("Распознавание речи пока не подключено")
