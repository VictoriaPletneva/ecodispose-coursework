"""Журнал событий и история метрик в TinyDB (документное NoSQL-хранилище).

TinyDB выбран как встраиваемый аналог MongoDB: отдельная нереляционная база
`data/audit.json` не требует сервера и хранит события в виде JSON-документов.
"""
from __future__ import annotations

from typing import Any

from tinydb import Query, TinyDB

from app.config import AUDIT_PATH
from app.models import User
from app.timeutil import utcnow

AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
_db = TinyDB(AUDIT_PATH)
events = _db.table("events")
backups = _db.table("backups")
metrics = _db.table("metrics")


def log_event(user: User | None, action: str, entity: str, entity_id: int | str | None = None,
              details: str = "") -> None:
    events.insert({
        "timestamp": utcnow().isoformat(timespec="seconds"),
        "user_id": user.id if user else None,
        "username": user.username if user else "system",
        "role": user.role if user else "system",
        "action": action,
        "entity": entity,
        "entity_id": entity_id,
        "details": details,
    })


def list_events(limit: int = 300, action: str | None = None) -> list[dict[str, Any]]:
    q = Query()
    rows = events.search(q.action == action) if action else events.all()
    return sorted(rows, key=lambda r: r.get("timestamp", ""), reverse=True)[:limit]


def save_metric_snapshot(snapshot: dict[str, Any], timestamp: str | None = None) -> None:
    payload = dict(snapshot)
    payload["timestamp"] = timestamp or utcnow().isoformat(timespec="seconds")
    metrics.insert(payload)


def metric_history(limit: int = 30) -> list[dict[str, Any]]:
    return sorted(metrics.all(), key=lambda r: r.get("timestamp", ""))[-limit:]


def register_backup(record: dict[str, Any]) -> None:
    backups.insert(record)


def list_backups() -> list[dict[str, Any]]:
    return sorted(backups.all(), key=lambda r: r.get("created_at", ""), reverse=True)
