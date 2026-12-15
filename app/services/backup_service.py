"""Полное и инкрементальное резервное копирование, проверка и восстановление."""
from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.config import BACKUP_DIR, DB_PATH
from app.models import DataAsset, DisposalPlan, Equipment, User
from app.services.audit import list_backups, register_backup
from app.timeutil import utcnow

TABLES = ["users", "departments", "equipment", "data_assets", "disposal_plans", "settings"]


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _counts(db_path: Path) -> dict[str, int]:
    con = sqlite3.connect(db_path)
    try:
        out = {}
        for table in TABLES:
            try:
                out[table] = con.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            except sqlite3.Error:
                out[table] = 0
        return out
    finally:
        con.close()


def create_full_backup() -> dict[str, Any]:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = utcnow().strftime("%Y%m%d_%H%M%S")
    dest = BACKUP_DIR / f"full_{stamp}.db"
    src = sqlite3.connect(DB_PATH)
    dst = sqlite3.connect(dest)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    record = {
        "kind": "full", "path": str(dest), "created_at": utcnow().isoformat(timespec="seconds"),
        "size_bytes": dest.stat().st_size, "sha256": _sha256(dest), "counts": _counts(dest),
    }
    (BACKUP_DIR / f"full_{stamp}.json").write_text(json.dumps(record, ensure_ascii=False, indent=2),
                                                   encoding="utf-8")
    register_backup(record)
    return record


def create_incremental_backup(db: Session) -> dict[str, Any]:
    """Инкремент: строки, изменённые после предыдущей копии, в JSON-документе."""
    previous = list_backups()
    since = previous[0]["created_at"] if previous else "1970-01-01T00:00:00"
    payload: dict[str, Any] = {"since": since, "tables": {}}
    for model, name in ((Equipment, "equipment"), (DataAsset, "data_assets")):
        rows = db.query(model).filter(model.updated_at >= datetime.fromisoformat(since)).all()
        payload["tables"][name] = [_row_dict(r) for r in rows]
    for model, name in ((DisposalPlan, "disposal_plans"), (User, "users")):
        rows = db.query(model).filter(model.created_at >= datetime.fromisoformat(since)).all()
        payload["tables"][name] = [_row_dict(r) for r in rows]
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = utcnow().strftime("%Y%m%d_%H%M%S")
    dest = BACKUP_DIR / f"incremental_{stamp}.json"
    dest.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    record = {
        "kind": "incremental", "path": str(dest), "created_at": utcnow().isoformat(timespec="seconds"),
        "size_bytes": dest.stat().st_size, "sha256": _sha256(dest),
        "counts": {k: len(v) for k, v in payload["tables"].items()}, "since": since,
    }
    register_backup(record)
    return record


def _row_dict(row: Any) -> dict[str, Any]:
    return {c.name: getattr(row, c.name) for c in row.__table__.columns}


def verify_backup(path: str) -> dict[str, Any]:
    p = Path(path)
    if not p.exists():
        return {"ok": False, "error": "файл не найден"}
    checksum = _sha256(p)
    manifest_path = p.with_suffix(".json")
    expected = None
    if manifest_path.exists():
        try:
            expected = json.loads(manifest_path.read_text(encoding="utf-8")).get("sha256")
        except json.JSONDecodeError:
            expected = None
    result: dict[str, Any] = {"ok": checksum == expected if expected else True,
                              "sha256": checksum, "expected_sha256": expected}
    if p.suffix == ".db":
        result["counts"] = _counts(p)
    else:
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            result["counts"] = {k: len(v) for k, v in data.get("tables", {}).items()}
        except json.JSONDecodeError:
            result["ok"] = False
            result["error"] = "некорректный JSON"
    return result


def restore_full(path: str) -> dict[str, Any]:
    """Восстановление в отдельный файл, чтобы не ломать рабочую БД.

    Проверяем, что восстановленная копия открывается и совпадает по числу строк
    с манифестом. Это и есть демонстрация успешного восстановления.
    """
    source = Path(path)
    if not source.exists() or source.suffix != ".db":
        return {"ok": False, "error": "нужна полная копия .db"}
    stamp = utcnow().strftime("%Y%m%d_%H%M%S")
    target = BACKUP_DIR / f"restored_{stamp}.db"
    shutil.copy2(source, target)
    counts = _counts(target)
    manifest_path = source.with_suffix(".json")
    expected = None
    if manifest_path.exists():
        expected = json.loads(manifest_path.read_text(encoding="utf-8")).get("counts")
    return {
        "ok": expected is None or counts == expected,
        "restored_path": str(target),
        "counts": counts,
        "expected": expected,
    }
