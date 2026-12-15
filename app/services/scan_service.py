"""Инвентаризация файлового источника: имя, тип, объём, владелец, даты, SHA-256."""
from __future__ import annotations

import hashlib
import os
import pwd
from datetime import datetime
from pathlib import Path
from typing import Any


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _owner(stat: os.stat_result) -> str:
    try:
        return pwd.getpwuid(stat.st_uid).pw_name
    except (KeyError, AttributeError):
        return str(stat.st_uid)


def scan_directory(root: str | Path, max_files: int = 5000) -> dict[str, Any]:
    """Обходит каталог и возвращает инвентарь файлов.

    Симлинки не раскрываются, служебные каталоги пропускаются.
    """
    base = Path(root).expanduser().resolve()
    if not base.is_dir():
        raise ValueError(f"Каталог не найден: {base}")
    skip = {".git", "__pycache__", ".venv", "node_modules", ".idea"}
    rows: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if d not in skip and not d.startswith(".cache")]
        for name in filenames:
            if len(rows) >= max_files:
                break
            path = Path(dirpath) / name
            try:
                st = path.stat()
                if not path.is_file() or path.is_symlink():
                    continue
                rows.append({
                    "name": path.name,
                    "path": str(path.relative_to(base)),
                    "type": path.suffix.lower().lstrip(".") or "none",
                    "size_bytes": st.st_size,
                    "size_mb": round(st.st_size / (1024 * 1024), 3),
                    "owner": _owner(st),
                    "created_at": datetime.fromtimestamp(st.st_ctime).isoformat(timespec="seconds"),
                    "modified_at": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
                    "accessed_at": datetime.fromtimestamp(st.st_atime).isoformat(timespec="seconds"),
                    "sha256": _sha256(path),
                })
            except (OSError, PermissionError) as exc:
                errors.append({"path": str(path), "error": str(exc)})
    duplicates: dict[str, list[str]] = {}
    for row in rows:
        duplicates.setdefault(row["sha256"], []).append(row["path"])
    duplicate_groups = {k: v for k, v in duplicates.items() if len(v) > 1}
    sizes = {r["path"]: r["size_mb"] for r in rows}
    extra_mb = sum(sum(sizes[p] for p in paths[1:]) for paths in duplicate_groups.values())
    return {
        "root": str(base),
        "files": rows,
        "total": len(rows),
        "total_mb": round(sum(r["size_mb"] for r in rows), 3),
        "duplicate_groups": len(duplicate_groups),
        "duplicate_extra_mb": round(extra_mb, 3),
        "errors": errors,
    }
