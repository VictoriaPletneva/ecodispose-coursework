"""Учёт информационных объектов на носителях, дубликаты и «тёмные данные»."""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.config import DATA_TYPE_LABELS
from app.database import get_db
from app.models import DataAsset, DataAssetVersion, Equipment, User
from app.security import require_roles, require_user, verify_csrf
from app.services.audit import log_event
from app.services.import_service import checksum, parse_date
from app.services.settings_service import get_settings
from app.templating import flash, render

router = APIRouter()


def _equipment_choices(db: Session):
    return db.query(Equipment).order_by(Equipment.inv_number).all()


def _duplicate_map(assets: list[DataAsset]) -> dict[str, list[DataAsset]]:
    groups: dict[str, list[DataAsset]] = defaultdict(list)
    for a in assets:
        if a.checksum and a.status != "deleted":
            groups[a.checksum].append(a)
    return {k: v for k, v in groups.items() if len(v) > 1}


def _fill(asset: DataAsset, form) -> None:
    equipment_id = form.get("equipment_id")
    if not equipment_id:
        raise ValueError("Выберите оборудование-носитель")
    asset.equipment_id = int(equipment_id)
    asset.name = str(form.get("name", "")).strip()
    asset.data_type = str(form.get("data_type", "files"))
    asset.volume_gb = max(0.0, float(form.get("volume_gb") or 0))
    asset.owner = str(form.get("owner", "")).strip()
    asset.created_at_date = parse_date(form.get("created_at_date"))
    asset.last_access_at = parse_date(form.get("last_access_at"))
    asset.retention_until = parse_date(form.get("retention_until"))
    asset.copies_count = max(1, int(form.get("copies_count") or 1))
    asset.quality_issues = max(0, int(form.get("quality_issues") or 0))
    asset.is_backup = form.get("is_backup") in ("on", "1", "true", "да")
    asset.is_derived = form.get("is_derived") in ("on", "1", "true", "да")
    asset.status = str(form.get("status", "active"))
    asset.notes = str(form.get("notes", "")).strip()
    asset.checksum = str(form.get("checksum", "")).strip() or checksum(
        asset.name, asset.data_type, asset.volume_gb, asset.created_at_date, asset.owner)


def _context(db: Session, user: User, **extra):
    return {"user": user, "equipment": _equipment_choices(db),
            "data_types": DATA_TYPE_LABELS, **extra}


@router.get("/data")
def list_data(request: Request, q: str = "", data_type: str = "", status: str = "",
              duplicates: str = "", user: User = Depends(require_user),
              db: Session = Depends(get_db)):
    assets = db.query(DataAsset).all()
    groups = _duplicate_map(assets)
    duplicate_ids = {a.id for group in groups.values() for a in group}
    settings = get_settings(db)
    dark_days = int(settings.get("dark_days", 180))
    today = date.today()
    rows = []
    for a in assets:
        if q:
            needle = q.lower()
            haystack = (a.name, a.owner, a.equipment.inv_number if a.equipment else "",
                        a.equipment.name if a.equipment else "")
            if not any(needle in str(v or "").lower() for v in haystack):
                continue
        if data_type and a.data_type != data_type:
            continue
        if status and a.status != status:
            continue
        if duplicates and a.id not in duplicate_ids:
            continue
        dark = not a.last_access_at or (today - a.last_access_at).days > dark_days
        overdue = bool(a.retention_until and a.retention_until < today)
        rows.append({"a": a, "dark": dark, "overdue": overdue,
                     "duplicate": a.id in duplicate_ids})
    rows.sort(key=lambda r: (r["a"].status == "deleted", -(r["a"].volume_gb or 0)))
    total_gb = sum(a.volume_gb or 0 for a in assets if a.status != "deleted")
    return render(request, "data_list.html", _context(
        db, user, rows=rows, q=q, data_type=data_type, status=status,
        duplicates=duplicates, total_gb=round(total_gb, 2), dark_days=dark_days,
        duplicate_groups=len(groups),
    ))


@router.get("/data/new")
def new_data(request: Request, equipment_id: int | None = None,
             user: User = Depends(require_roles("owner", "steward")),
             db: Session = Depends(get_db)):
    form = {"equipment_id": equipment_id} if equipment_id else {}
    return render(request, "data_form.html", _context(db, user, asset=None, form=form))


@router.post("/data/new")
async def create_data(request: Request, user: User = Depends(require_roles("owner", "steward")),
                      db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form.get("csrf"))
    asset = DataAsset()
    try:
        _fill(asset, form)
        if not asset.name:
            raise ValueError("Укажите наименование объекта данных")
        if not db.get(Equipment, asset.equipment_id):
            raise ValueError("Оборудование не найдено")
        if not asset.retention_until and asset.created_at_date:
            days = int(get_settings(db).get("retention_days", 1095))
            asset.retention_until = asset.created_at_date + timedelta(days=days)
        if not asset.last_access_at:
            asset.last_access_at = date.today()
        asset.version = int(asset.version or 1)
        db.add(asset)
        db.flush()
        db.add(DataAssetVersion(asset_id=asset.id, version=asset.version, name=asset.name,
                                volume_gb=asset.volume_gb, owner=asset.owner,
                                checksum=asset.checksum, status=asset.status))
        db.commit()
        log_event(user, "create", "data_asset", asset.id,
                  f"{asset.name}; {asset.volume_gb} ГБ; {asset.data_type}")
        flash(request, "Объект данных добавлен.", "success")
        return RedirectResponse("/data", status_code=303)
    except Exception as exc:
        db.rollback()
        flash(request, f"Ошибка: {exc}", "error")
        return render(request, "data_form.html", _context(db, user, asset=None, form=dict(form)))


@router.get("/data/{asset_id}/edit")
def edit_data(asset_id: int, request: Request,
              user: User = Depends(require_roles("owner", "steward")),
              db: Session = Depends(get_db)):
    asset = db.get(DataAsset, asset_id)
    if not asset:
        raise HTTPException(404, "Объект данных не найден")
    return render(request, "data_form.html", _context(db, user, asset=asset, form={}))


@router.post("/data/{asset_id}/edit")
async def update_data(asset_id: int, request: Request,
                      user: User = Depends(require_roles("owner", "steward")),
                      db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form.get("csrf"))
    asset = db.get(DataAsset, asset_id)
    if not asset:
        raise HTTPException(404, "Объект данных не найден")
    try:
        old_version = int(asset.version or 1)
        old_snapshot = DataAssetVersion(
            asset_id=asset.id, version=old_version, name=asset.name,
            volume_gb=asset.volume_gb, owner=asset.owner,
            checksum=asset.checksum, status=asset.status)
        _fill(asset, form)
        if not asset.name:
            raise ValueError("Укажите наименование объекта данных")
        db.add(old_snapshot)
        asset.version = old_version + 1
        db.commit()
        log_event(user, "update", "data_asset", asset.id,
                  f"{asset.name}; версия {asset.version}")
        flash(request, "Изменения сохранены.", "success")
        return RedirectResponse("/data", status_code=303)
    except Exception as exc:
        db.rollback()
        flash(request, f"Ошибка: {exc}", "error")
        return render(request, "data_form.html", _context(db, user, asset=asset, form=dict(form)))


@router.post("/data/{asset_id}/status")
async def change_status(asset_id: int, request: Request,
                        user: User = Depends(require_roles("owner", "steward", "storage_admin")),
                        db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form.get("csrf"))
    asset = db.get(DataAsset, asset_id)
    if not asset:
        raise HTTPException(404, "Объект данных не найден")
    action = str(form.get("action", ""))
    if action == "delete":
        asset.status = "deleted"
        message = f"Объект «{asset.name}» помечен удалённым (освобождено {asset.volume_gb} ГБ)."
        event = "delete"
    elif action == "archive":
        asset.status = "archived"
        message = f"Объект «{asset.name}» перенесён в архив."
        event = "archive"
    else:
        asset.status = "active"
        message = f"Объект «{asset.name}» возвращён в работу."
        event = "restore"
    db.commit()
    log_event(user, event, "data_asset", asset.id, asset.name)
    flash(request, message, "success")
    return RedirectResponse("/data", status_code=303)


@router.post("/data/{asset_id}/purge")
async def purge_data(asset_id: int, request: Request,
                     user: User = Depends(require_roles("steward", "storage_admin")),
                     db: Session = Depends(get_db)):
    """Безопасное уничтожение: перезапись чувствительных полей и удаление записи.

    Событие аудита сохраняет факт уничтожения, но не содержимое метаданных.
    """
    form = await request.form()
    verify_csrf(request, form.get("csrf"))
    asset = db.get(DataAsset, asset_id)
    if not asset:
        raise HTTPException(404, "Объект данных не найден")
    if form.get("confirm") not in ("on", "1", "true", "yes"):
        flash(request, "Подтвердите безопасное уничтожение.", "error")
        return RedirectResponse("/data", status_code=303)
    volume = asset.volume_gb or 0
    asset.owner = "УНИЧТОЖЕНО"
    asset.checksum = "0" * 64
    asset.notes = "Запись уничтожена"
    asset.volume_gb = 0.0
    asset.status = "deleted"
    db.delete(asset)
    db.commit()
    log_event(user, "purge", "data_asset", asset_id,
              f"безопасное уничтожение; освобождено {volume} ГБ; персональные данные перезаписаны")
    flash(request, f"Объект уничтожен, освобождено {volume} ГБ. Событие сохранено в журнале аудита.",
          "success")
    return RedirectResponse("/data", status_code=303)


@router.get("/data/duplicates")
def duplicates(request: Request, user: User = Depends(require_user),
               db: Session = Depends(get_db)):
    assets = db.query(DataAsset).all()
    groups = []
    for csum, group in _duplicate_map(assets).items():
        group = sorted(group, key=lambda a: a.volume_gb or 0, reverse=True)
        extra_gb = sum(a.volume_gb or 0 for a in group[1:])
        groups.append({"checksum": csum, "assets": group, "extra_gb": round(extra_gb, 2)})
    groups.sort(key=lambda g: g["extra_gb"], reverse=True)
    by_name: dict[str, list[DataAsset]] = defaultdict(list)
    for a in assets:
        if a.status != "deleted":
            by_name[a.name.strip().lower()].append(a)
    version_groups = []
    for name, group in by_name.items():
        checksums = {a.checksum for a in group if a.checksum}
        if len(group) > 1 and len(checksums) > 1:
            version_groups.append({"name": group[0].name,
                                   "assets": sorted(group, key=lambda a: a.version, reverse=True)})
    version_groups.sort(key=lambda g: len(g["assets"]), reverse=True)
    return render(request, "duplicates.html", {"user": user, "groups": groups,
                                               "version_groups": version_groups,
                                               "total_extra_gb":
                                                   round(sum(g["extra_gb"] for g in groups), 2)})
