"""Аудит, пользователи и роли, настройки расчётов, сведения о программе."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.config import (DEFAULT_SETTINGS, ROLES, ROLE_TITLES)
from app.database import get_db
from app.models import User
from app.security import (hash_password, require_roles, require_user, verify_csrf)
from app.services.audit import list_events, log_event
from app.services.settings_service import ensure_defaults, get_settings, update_settings
from app.templating import flash, render

router = APIRouter()


@router.get("/audit")
def audit_page(request: Request, action: str = "",
               user: User = Depends(require_roles("auditor", "steward")),
               db: Session = Depends(get_db)):
    events = list_events(limit=500, action=action or None)
    actions = sorted({e.get("action", "") for e in list_events(limit=100000)})
    return render(request, "audit.html", {
        "user": user, "events": events, "actions": actions, "action": action,
    })


@router.get("/users")
def users_page(request: Request, user: User = Depends(require_roles("admin", "storage_admin")),
               db: Session = Depends(get_db)):
    users = db.query(User).order_by(User.username).all()
    return render(request, "users.html", {
        "user": user, "users": users, "roles": ROLES, "role_titles": ROLE_TITLES,
        "can_manage_roles": user.role == "admin",
    })


@router.post("/users/new")
async def create_user(request: Request,
                      user: User = Depends(require_roles("admin", "storage_admin")),
                      db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form.get("csrf"))
    username = str(form.get("username", "")).strip()
    full_name = str(form.get("full_name", "")).strip()
    role = str(form.get("role", ""))
    password = str(form.get("password", ""))
    try:
        if not username or not full_name:
            raise ValueError("Заполните логин и ФИО")
        if role not in ROLES:
            raise ValueError("Неизвестная роль")
        if user.role == "storage_admin" and role == "admin":
            raise ValueError("Только администратор может создавать администраторов")
        if db.query(User).filter(User.username == username).first():
            raise ValueError("Такой логин уже существует")
        db.add(User(username=username, full_name=full_name, role=role,
                    password_hash=hash_password(password)))
        db.commit()
        log_event(user, "create", "user", username, f"роль={role}")
        flash(request, f"Пользователь {username} создан.", "success")
    except Exception as exc:
        db.rollback()
        flash(request, f"Ошибка: {exc}", "error")
    return RedirectResponse("/users", status_code=303)


@router.post("/users/{user_id}/edit")
async def edit_user(user_id: int, request: Request,
                    user: User = Depends(require_roles("admin", "storage_admin")),
                    db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form.get("csrf"))
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(404, "Пользователь не найден")
    role = str(form.get("role", target.role))
    is_active = form.get("is_active") in ("on", "1", "true")
    try:
        if role not in ROLES:
            raise ValueError("Неизвестная роль")
        if user.role == "storage_admin":
            if target.role == "admin":
                raise ValueError("Администратор хранилища не может изменять администратора")
            role = target.role  # смена ролей — только у администратора
        if target.id == user.id and (role != "admin" or not is_active):
            raise ValueError("Нельзя лишить себя прав администратора или заблокировать себя")
        if target.role == "admin" and (role != "admin" or not is_active):
            admins = db.query(User).filter(User.role == "admin", User.is_active.is_(True)).count()
            if admins <= 1:
                raise ValueError("В системе должен остаться хотя бы один активный администратор")
        target.full_name = str(form.get("full_name", target.full_name)).strip() or target.full_name
        target.role = role
        target.is_active = is_active
        db.commit()
        log_event(user, "update", "user", target.username,
                  f"роль={role}; активен={is_active}")
        flash(request, "Пользователь обновлён.", "success")
    except Exception as exc:
        db.rollback()
        flash(request, f"Ошибка: {exc}", "error")
    return RedirectResponse("/users", status_code=303)


@router.post("/users/{user_id}/password")
async def reset_password(user_id: int, request: Request,
                         user: User = Depends(require_roles("admin", "storage_admin")),
                         db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form.get("csrf"))
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(404, "Пользователь не найден")
    if user.role == "storage_admin" and target.role == "admin":
        raise HTTPException(403, "Администратор хранилища не может менять пароль администратора")
    try:
        target.password_hash = hash_password(str(form.get("password", "")))
        db.commit()
        log_event(user, "reset_password", "user", target.username, "пароль изменён")
        flash(request, f"Пароль пользователя {target.username} изменён.", "success")
    except Exception as exc:
        db.rollback()
        flash(request, f"Ошибка: {exc}", "error")
    return RedirectResponse("/users", status_code=303)


@router.get("/settings")
def settings_page(request: Request, user: User = Depends(require_user),
                  db: Session = Depends(get_db)):
    ensure_defaults(db)
    return render(request, "settings.html", {
        "user": user, "settings": get_settings(db), "defaults": DEFAULT_SETTINGS,
        "can_edit": user.role in ("admin", "steward"),
        "labels": {
            "dark_days": "Порог «тёмных данных», дней",
            "retention_days": "Срок хранения по умолчанию, дней",
            "storage_cost_per_gb_month": "Хранение, ₽ за ГБ·месяц",
            "kwh_per_gb_year": "Энергия на ГБ·год, кВт·ч",
            "electricity_tariff_rub_kwh": "Тариф электроэнергии, ₽/кВт·ч",
            "co2_kg_per_kwh": "Выбросы CO₂, кг/кВт·ч",
            "volume_quota_gb": "Квота объёма, ГБ",
            "weight_volume": "Вес группы «Объём»",
            "weight_redundancy": "Вес группы «Избыточность»",
            "weight_freshness": "Вес группы «Актуальность»",
            "weight_quality": "Вес группы «Качество»",
            "transport_cost_rub": "Транспорт, ₽ на единицу",
            "recycle_cost_rub_kg": "Переработка, ₽/кг",
            "disposal_cost_rub_kg": "Уничтожение, ₽/кг",
            "material_revenue_rub_kg": "Доход от материалов, ₽/кг",
            "co2_avoided_kg_kg": "Предотвращённый CO₂, кг/кг",
        },
    })


@router.post("/settings")
async def save_settings(request: Request, user: User = Depends(require_roles("steward")),
                        db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form.get("csrf"))
    try:
        values = {}
        for key in DEFAULT_SETTINGS:
            raw = str(form.get(key, "")).replace(",", ".").strip()
            if not raw:
                continue
            number = float(raw)
            if number < 0:
                raise ValueError(f"Параметр {key} не может быть отрицательным")
            values[key] = raw
        update_settings(db, values)
        log_event(user, "update", "settings", None, f"изменено параметров: {len(values)}")
        flash(request, "Настройки сохранены. Метрики пересчитаны.", "success")
    except Exception as exc:
        db.rollback()
        flash(request, f"Ошибка: {exc}", "error")
    return RedirectResponse("/settings", status_code=303)


@router.post("/settings/reset")
async def reset_settings(request: Request, user: User = Depends(require_roles("steward")),
                         db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form.get("csrf"))
    update_settings(db, DEFAULT_SETTINGS)
    log_event(user, "update", "settings", None, "сброс к значениям по умолчанию")
    flash(request, "Параметры сброшены к значениям по умолчанию.", "info")
    return RedirectResponse("/settings", status_code=303)


@router.get("/about")
def about_page(request: Request, user: User = Depends(require_user)):
    return render(request, "about.html", {"user": user})
