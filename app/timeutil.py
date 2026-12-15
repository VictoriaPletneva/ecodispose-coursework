"""Единая функция UTC-времени для БД и журналов (naive UTC)."""
from __future__ import annotations

from datetime import datetime, timezone


def utcnow() -> datetime:
    """Naive UTC: SQLite не хранит часовой пояс, но значение всегда в UTC."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def utcnow_iso() -> str:
    return utcnow().isoformat(timespec="seconds")
