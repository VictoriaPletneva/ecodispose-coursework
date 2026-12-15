#!/usr/bin/env python3
"""Создать демонстрационную базу с 60 единицами оборудования и объектами данных."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.database import SessionLocal, init_db  # noqa: E402
from app.services.seed import seed_if_empty  # noqa: E402


def main() -> int:
    init_db()
    db = SessionLocal()
    try:
        created = seed_if_empty(db)
    finally:
        db.close()
    print("Демонстрационные данные созданы." if created else "База уже заполнена — пропуск.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
