"""Резервное копирование, контроль SHA-256 и восстановление."""
from __future__ import annotations

from pathlib import Path

from app.database import SessionLocal
from app.services.backup_service import (create_full_backup, create_incremental_backup,
                                         restore_full, verify_backup)


def test_full_backup_verify_and_restore():
    record = create_full_backup()
    path = Path(record["path"])
    assert path.exists()
    assert record["counts"]["equipment"] >= 60
    assert len(record["sha256"]) == 64

    verification = verify_backup(str(path))
    assert verification["ok"] is True
    assert verification["sha256"] == record["sha256"]

    restored = restore_full(str(path))
    assert restored["ok"] is True
    assert restored["counts"] == record["counts"]
    assert Path(restored["restored_path"]).exists()


def test_incremental_backup_contains_tables():
    db = SessionLocal()
    try:
        record = create_incremental_backup(db)
    finally:
        db.close()
    assert record["kind"] == "incremental"
    assert set(record["counts"]) == {"equipment", "data_assets", "disposal_plans", "users"}
    verification = verify_backup(record["path"])
    assert verification["ok"] is True


def test_backup_download_is_limited_to_directory(storage):
    record = create_full_backup()
    response = storage.get("/backups/download", params={"path": record["path"]})
    assert response.status_code == 200
    forbidden = storage.get("/backups/download", params={"path": "/etc/passwd"})
    assert forbidden.status_code == 404
