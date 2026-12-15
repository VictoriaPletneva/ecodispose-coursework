"""Параметры расчётов: тарифы, веса, пороги."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.config import DEFAULT_SETTINGS
from app.models import Setting


def ensure_defaults(db: Session) -> None:
    existing = {s.key for s in db.query(Setting).all()}
    for key, value in DEFAULT_SETTINGS.items():
        if key not in existing:
            db.add(Setting(key=key, value=value, description="Параметр по умолчанию"))
    db.commit()


def get_settings(db: Session) -> dict[str, float]:
    ensure_defaults(db)
    out: dict[str, float] = {}
    for row in db.query(Setting).all():
        try:
            out[row.key] = float(row.value)
        except (TypeError, ValueError):
            out[row.key] = 0.0
    return out


def update_settings(db: Session, values: dict[str, str]) -> None:
    ensure_defaults(db)
    for key, value in values.items():
        if key not in DEFAULT_SETTINGS:
            continue
        row = db.get(Setting, key)
        if row:
            row.value = str(value)
    db.commit()
