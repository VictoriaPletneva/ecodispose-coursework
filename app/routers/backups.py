"""Резервное копирование: полные и инкрементальные копии, проверка, восстановление."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.config import BACKUP_DIR
from app.database import get_db
from app.models import User
from app.security import require_roles, verify_csrf
from app.services.audit import list_backups, log_event
from app.services.backup_service import (create_full_backup, create_incremental_backup,
                                         restore_full, verify_backup)
from app.templating import flash, render

router = APIRouter()


def _safe_path(raw: str) -> Path:
    path = Path(raw).resolve()
    base = BACKUP_DIR.resolve()
    if not path.is_relative_to(base):
        raise ValueError("Недопустимый путь к файлу копии")
    if not path.exists():
        raise ValueError("Файл копии не найден")
    return path


@router.get("/backups")
def backups_page(request: Request,
                 user: User = Depends(require_roles("storage_admin", "steward")),
                 db: Session = Depends(get_db)):
    records = list_backups()
    files = sorted(BACKUP_DIR.glob("*")) if BACKUP_DIR.exists() else []
    return render(request, "backups.html", {
        "user": user, "records": records,
        "files": [{"name": f.name, "size": f.stat().st_size,
                   "path": str(f)} for f in files if f.is_file()],
        "backup_dir": str(BACKUP_DIR),
    })


@router.post("/backups/full")
async def make_full(request: Request,
                    user: User = Depends(require_roles("storage_admin", "steward")),
                    db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form.get("csrf"))
    try:
        record = create_full_backup()
        log_event(user, "backup", "database", None,
                  f"полная копия {Path(record['path']).name}; {record['sha256'][:16]}…")
        flash(request, f"Полная копия создана: {Path(record['path']).name} "
                       f"({record['size_bytes']} байт).", "success")
    except Exception as exc:
        flash(request, f"Ошибка резервного копирования: {exc}", "error")
    return RedirectResponse("/backups", status_code=303)


@router.post("/backups/incremental")
async def make_incremental(request: Request,
                           user: User = Depends(require_roles("storage_admin", "steward")),
                           db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form.get("csrf"))
    try:
        record = create_incremental_backup(db)
        total = sum(record["counts"].values())
        log_event(user, "backup", "database", None,
                  f"инкрементальная копия {Path(record['path']).name}; строк={total}")
        flash(request, f"Инкрементальная копия создана: {total} изменённых строк.", "success")
    except Exception as exc:
        flash(request, f"Ошибка резервного копирования: {exc}", "error")
    return RedirectResponse("/backups", status_code=303)


@router.post("/backups/verify")
async def verify(request: Request,
                 user: User = Depends(require_roles("storage_admin", "steward")),
                 db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form.get("csrf"))
    try:
        path = _safe_path(str(form.get("path", "")))
        result = verify_backup(str(path))
        if result["ok"]:
            flash(request, f"Контрольная сумма {path.name} совпадает. "
                           f"Строк: {result.get('counts', {})}.", "success")
            log_event(user, "verify", "backup", path.name, "SHA-256 совпал")
        else:
            flash(request, f"Проверка {path.name} не пройдена: "
                           f"{result.get('error', 'несовпадение SHA-256')}.", "error")
            log_event(user, "verify", "backup", path.name, "ошибка проверки")
    except Exception as exc:
        flash(request, f"Ошибка проверки: {exc}", "error")
    return RedirectResponse("/backups", status_code=303)


@router.post("/backups/restore")
async def restore(request: Request,
                  user: User = Depends(require_roles("storage_admin", "steward")),
                  db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form.get("csrf"))
    try:
        path = _safe_path(str(form.get("path", "")))
        result = restore_full(str(path))
        if result["ok"]:
            flash(request, f"Копия восстановлена в {Path(result['restored_path']).name}; "
                           f"число строк совпадает с манифестом: {result['counts']}.", "success")
            log_event(user, "restore", "backup", path.name,
                      f"восстановлено в {Path(result['restored_path']).name}")
        else:
            flash(request, f"Восстановление выполнено, но число строк отличается: "
                           f"{result['counts']} ≠ {result['expected']}.", "error")
    except Exception as exc:
        flash(request, f"Ошибка восстановления: {exc}", "error")
    return RedirectResponse("/backups", status_code=303)


@router.get("/backups/download")
def download(path: str,
             user: User = Depends(require_roles("storage_admin", "steward"))):
    try:
        safe = _safe_path(path)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    return FileResponse(safe, filename=safe.name, media_type="application/octet-stream")
