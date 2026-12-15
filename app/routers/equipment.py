"""CRUD оборудования, поиск, сортировка и карточка с приоритетом списания."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.config import DATA_TYPE_LABELS, STATUS_LABELS, TYPE_LABELS
from app.database import get_db
from app.models import DataAsset, Department, Equipment, User
from app.security import require_roles, require_user, verify_csrf
from app.services.analytics import equipment_priority, plan_estimate
from app.services.audit import log_event
from app.services.import_service import checksum, parse_date
from app.services.settings_service import get_settings
from app.templating import flash, render

router = APIRouter()


def _departments(db: Session):
    return db.query(Department).order_by(Department.name).all()


def _owners(db: Session):
    return db.query(User).order_by(User.full_name).all()


def _personal_equipment(db: Session) -> set[int]:
    return {a.equipment_id for a in db.query(DataAsset).filter(
        DataAsset.data_type == "personal_data", DataAsset.status != "deleted").all()}


def _fill(eq: Equipment, form) -> None:
    eq.inv_number = str(form.get("inv_number", "")).strip()
    eq.name = str(form.get("name", "")).strip()
    eq.type = str(form.get("type", "other"))
    eq.manufacturer = str(form.get("manufacturer", "")).strip()
    eq.model = str(form.get("model", "")).strip()
    eq.serial_number = str(form.get("serial_number", "")).strip()
    eq.department_id = int(form["department_id"]) if form.get("department_id") else None
    eq.owner_id = int(form["owner_id"]) if form.get("owner_id") else None
    eq.commissioned_at = parse_date(form.get("commissioned_at"))
    eq.warranty_end = parse_date(form.get("warranty_end"))
    eq.status = str(form.get("status", "in_use"))
    eq.condition_score = max(1, min(5, int(form.get("condition_score") or 3)))
    eq.criticality = max(1, min(5, int(form.get("criticality") or 3)))
    eq.power_w = max(0.0, float(form.get("power_w") or 0))
    eq.weight_kg = max(0.0, float(form.get("weight_kg") or 0))
    eq.purchase_cost = max(0.0, float(form.get("purchase_cost") or 0))
    eq.residual_value = max(0.0, float(form.get("residual_value") or 0))
    eq.repair_cost_last_year = max(0.0, float(form.get("repair_cost_last_year") or 0))
    eq.location = str(form.get("location", "")).strip()
    eq.last_inventory_at = parse_date(form.get("last_inventory_at"))
    eq.notes = str(form.get("notes", "")).strip()
    eq.checksum = checksum(eq.inv_number, eq.serial_number, eq.model)


def _context(db: Session, user: User, **extra):
    ctx = {"user": user, "departments": _departments(db), "owners": _owners(db),
           "types": TYPE_LABELS, "statuses": STATUS_LABELS, **extra}
    return ctx


@router.get("/equipment")
def list_equipment(request: Request, q: str = "", status: str = "", sort: str = "priority",
                   user: User = Depends(require_user), db: Session = Depends(get_db)):
    items = db.query(Equipment).all()
    personal = _personal_equipment(db)
    rows = []
    for e in items:
        info = equipment_priority(e.id and e, e.id in personal)
        if q:
            needle = q.lower()
            if not any(needle in (str(v or "")).lower() for v in
                       (e.inv_number, e.name, e.manufacturer, e.model, e.serial_number,
                        e.department.name if e.department else "")):
                continue
        if status and e.status != status:
            continue
        rows.append({"e": e, "info": info})
    if sort == "name":
        rows.sort(key=lambda r: r["e"].name.lower())
    elif sort == "inv":
        rows.sort(key=lambda r: r["e"].inv_number)
    elif sort == "age":
        rows.sort(key=lambda r: r["info"]["age_years"], reverse=True)
    elif sort == "condition":
        rows.sort(key=lambda r: r["e"].condition_score, reverse=True)
    elif sort == "cost":
        rows.sort(key=lambda r: r["e"].purchase_cost, reverse=True)
    else:
        rows.sort(key=lambda r: r["info"]["priority"], reverse=True)
    return render(request, "equipment_list.html", _context(
        db, user, rows=rows, q=q, status=status, sort=sort,
    ))


@router.get("/equipment/new")
def new_equipment(request: Request, user: User = Depends(require_roles("owner", "steward")),
                  db: Session = Depends(get_db)):
    return render(request, "equipment_form.html", _context(db, user, eq=None, form={}))


@router.post("/equipment/new")
async def create_equipment(request: Request, user: User = Depends(require_roles("owner", "steward")),
                           db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form.get("csrf"))
    eq = Equipment()
    try:
        _fill(eq, form)
        if not eq.inv_number or not eq.name:
            raise ValueError("Заполните инвентарный номер и наименование")
        if db.query(Equipment).filter(Equipment.inv_number == eq.inv_number).first():
            raise ValueError("Такой инвентарный номер уже существует")
        db.add(eq)
        db.commit()
        log_event(user, "create", "equipment", eq.id, f"{eq.inv_number} {eq.name}")
        flash(request, "Оборудование добавлено.", "success")
        return RedirectResponse(f"/equipment/{eq.id}", status_code=303)
    except Exception as exc:
        db.rollback()
        flash(request, f"Ошибка: {exc}", "error")
        return render(request, "equipment_form.html", _context(db, user, eq=None, form=dict(form)))


@router.get("/equipment/{eq_id}")
def detail_equipment(eq_id: int, request: Request, user: User = Depends(require_user),
                     db: Session = Depends(get_db)):
    eq = db.get(Equipment, eq_id)
    if not eq:
        raise HTTPException(404, "Оборудование не найдено")
    personal = eq_id in _personal_equipment(db)
    info = equipment_priority(eq, personal)
    settings = get_settings(db)
    estimate = plan_estimate(eq, info["recommended_method"], settings)
    assets = sorted(eq.data_assets, key=lambda a: a.volume_gb or 0, reverse=True)
    return render(request, "equipment_detail.html", _context(
        db, user, eq=eq, info=info, estimate=estimate, assets=assets,
        data_type_labels=DATA_TYPE_LABELS, plans=sorted(eq.disposal_plans,
                                                        key=lambda p: p.created_at, reverse=True),
    ))


@router.get("/equipment/{eq_id}/edit")
def edit_equipment(eq_id: int, request: Request, user: User = Depends(require_roles("owner", "steward")),
                   db: Session = Depends(get_db)):
    eq = db.get(Equipment, eq_id)
    if not eq:
        raise HTTPException(404, "Оборудование не найдено")
    if user.role == "owner" and eq.owner_id not in (None, user.id):
        raise HTTPException(403, "Владелец может редактировать только своё оборудование")
    return render(request, "equipment_form.html", _context(db, user, eq=eq, form={}))


@router.post("/equipment/{eq_id}/edit")
async def update_equipment(eq_id: int, request: Request,
                           user: User = Depends(require_roles("owner", "steward")),
                           db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form.get("csrf"))
    eq = db.get(Equipment, eq_id)
    if not eq:
        raise HTTPException(404, "Оборудование не найдено")
    if user.role == "owner" and eq.owner_id not in (None, user.id):
        raise HTTPException(403, "Владелец может редактировать только своё оборудование")
    try:
        old_inv = eq.inv_number
        _fill(eq, form)
        if not eq.inv_number or not eq.name:
            raise ValueError("Заполните инвентарный номер и наименование")
        clash = db.query(Equipment).filter(Equipment.inv_number == eq.inv_number,
                                           Equipment.id != eq.id).first()
        if clash:
            raise ValueError("Инвентарный номер занят другим оборудованием")
        db.commit()
        log_event(user, "update", "equipment", eq.id, f"{old_inv} -> {eq.inv_number}")
        flash(request, "Изменения сохранены.", "success")
        return RedirectResponse(f"/equipment/{eq.id}", status_code=303)
    except Exception as exc:
        db.rollback()
        flash(request, f"Ошибка: {exc}", "error")
        return render(request, "equipment_form.html", _context(db, user, eq=eq, form=dict(form)))


@router.post("/equipment/{eq_id}/delete")
async def delete_equipment(eq_id: int, request: Request,
                           user: User = Depends(require_roles("steward", "storage_admin")),
                           db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form.get("csrf"))
    eq = db.get(Equipment, eq_id)
    if not eq:
        raise HTTPException(404, "Оборудование не найдено")
    inv = eq.inv_number
    db.delete(eq)
    db.commit()
    log_event(user, "delete", "equipment", eq_id, inv)
    flash(request, f"Оборудование {inv} удалено.", "success")
    return RedirectResponse("/equipment", status_code=303)
