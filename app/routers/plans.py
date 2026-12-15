"""Планы утилизации: кандидаты, согласование и исполнение."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.config import METHOD_LABELS, PLAN_STATUS_LABELS
from app.database import get_db
from app.models import DataAsset, DisposalPlan, Equipment, User
from app.security import require_roles, require_user, verify_csrf
from app.services.analytics import equipment_metrics, equipment_priority, plan_estimate
from app.services.audit import log_event
from app.services.import_service import parse_date
from app.services.settings_service import get_settings
from app.templating import flash, render
from app.timeutil import utcnow

router = APIRouter()


@router.get("/disposal")
def disposal_index(request: Request, status: str = "", user: User = Depends(require_user),
                   db: Session = Depends(get_db)):
    metrics = equipment_metrics(db)
    query = db.query(DisposalPlan)
    if status:
        query = query.filter(DisposalPlan.status == status)
    plans = query.order_by(DisposalPlan.created_at.desc()).all()
    active_plans = {p.equipment_id for p in plans if p.status in ("draft", "approved")}
    candidates = [c for c in metrics["candidates"] if c["id"] not in active_plans]
    totals = {
        "cost": round(sum(p.cost_estimate or 0 for p in plans if p.status != "cancelled"), 2),
        "revenue": round(sum(p.revenue_estimate or 0 for p in plans if p.status != "cancelled"), 2),
        "co2": round(sum(p.co2_avoided_kg or 0 for p in plans if p.status != "cancelled"), 2),
    }
    return render(request, "disposal.html", {
        "user": user, "plans": plans, "candidates": candidates,
        "status": status, "statuses": PLAN_STATUS_LABELS, "methods": METHOD_LABELS,
        "totals": totals, "today": date.today().isoformat(),
        "can_manage": user.role in ("admin", "steward"),
    })


@router.post("/disposal/new")
async def create_plan(request: Request, user: User = Depends(require_roles("owner", "steward")),
                      db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form.get("csrf"))
    try:
        eq = db.get(Equipment, int(form.get("equipment_id") or 0))
        if not eq:
            raise ValueError("Оборудование не найдено")
        method = str(form.get("method", ""))
        if method not in METHOD_LABELS:
            raise ValueError("Неизвестный способ утилизации")
        settings = get_settings(db)
        personal = db.query(DataAsset).filter(
            DataAsset.equipment_id == eq.id,
            DataAsset.data_type == "personal_data",
            DataAsset.status != "deleted").count() > 0
        estimate = plan_estimate(eq, method, settings)
        plan = DisposalPlan(
            equipment_id=eq.id, method=method,
            planned_date=parse_date(form.get("planned_date")) or date.today(),
            status="draft", rationale=str(form.get("rationale", "")).strip(),
            cost_estimate=estimate["cost_estimate"],
            revenue_estimate=estimate["revenue_estimate"],
            co2_avoided_kg=estimate["co2_avoided_kg"],
            data_sanitization_required=personal,
            contractor=str(form.get("contractor", "")).strip(),
            created_by=user.id,
        )
        db.add(plan)
        db.commit()
        log_event(user, "create", "disposal_plan", plan.id,
                  f"{eq.inv_number}; {METHOD_LABELS[method]}")
        flash(request, "План утилизации создан.", "success")
    except Exception as exc:
        db.rollback()
        flash(request, f"Ошибка: {exc}", "error")
    return RedirectResponse("/disposal", status_code=303)


@router.post("/disposal/{plan_id}/approve")
async def approve_plan(plan_id: int, request: Request,
                       user: User = Depends(require_roles("steward")),
                       db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form.get("csrf"))
    plan = db.get(DisposalPlan, plan_id)
    if not plan:
        raise HTTPException(404, "План не найден")
    if plan.status != "draft":
        flash(request, "Утвердить можно только черновик.", "error")
        return RedirectResponse("/disposal", status_code=303)
    plan.status = "approved"
    plan.approved_by = user.id
    plan.approved_at = utcnow()
    db.commit()
    log_event(user, "approve", "disposal_plan", plan.id,
              f"{plan.equipment.inv_number}; {METHOD_LABELS.get(plan.method, plan.method)}")
    flash(request, "План утверждён.", "success")
    return RedirectResponse("/disposal", status_code=303)


@router.post("/disposal/{plan_id}/execute")
async def execute_plan(plan_id: int, request: Request,
                       user: User = Depends(require_roles("steward")),
                       db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form.get("csrf"))
    plan = db.get(DisposalPlan, plan_id)
    if not plan:
        raise HTTPException(404, "План не найден")
    if plan.status != "approved":
        flash(request, "Сначала утвердите план.", "error")
        return RedirectResponse("/disposal", status_code=303)
    if plan.data_sanitization_required and form.get("sanitized") not in ("on", "1", "true"):
        flash(request, "Требуется подтвердить безопасное уничтожение персональных данных.", "error")
        return RedirectResponse("/disposal", status_code=303)
    eq = plan.equipment
    eq.status = "recycled" if plan.method in ("recycle", "secure_destruction") else "disposed"
    plan.status = "executed"
    plan.executed_at = utcnow()
    if not plan.approved_at:
        plan.approved_by = user.id
        plan.approved_at = utcnow()
    db.commit()
    log_event(user, "execute", "disposal_plan", plan.id,
              f"{eq.inv_number}; способ={plan.method}; новый статус={eq.status}")
    flash(request, f"План выполнен. Оборудование {eq.inv_number} переведено в статус "
                   f"«{eq.status}».", "success")
    return RedirectResponse("/disposal", status_code=303)


@router.post("/disposal/{plan_id}/cancel")
async def cancel_plan(plan_id: int, request: Request,
                      user: User = Depends(require_roles("steward")),
                      db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form.get("csrf"))
    plan = db.get(DisposalPlan, plan_id)
    if not plan:
        raise HTTPException(404, "План не найден")
    if plan.status == "executed":
        flash(request, "Выполненный план нельзя отменить.", "error")
        return RedirectResponse("/disposal", status_code=303)
    plan.status = "cancelled"
    db.commit()
    log_event(user, "cancel", "disposal_plan", plan.id, plan.equipment.inv_number)
    flash(request, "План отменён.", "info")
    return RedirectResponse("/disposal", status_code=303)


@router.post("/disposal/{plan_id}/delete")
async def delete_plan(plan_id: int, request: Request,
                      user: User = Depends(require_roles("steward")),
                      db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form.get("csrf"))
    plan = db.get(DisposalPlan, plan_id)
    if not plan:
        raise HTTPException(404, "План не найден")
    if plan.status == "executed":
        flash(request, "Выполненный план нельзя удалить — он является частью аудита.", "error")
        return RedirectResponse("/disposal", status_code=303)
    db.delete(plan)
    db.commit()
    log_event(user, "delete", "disposal_plan", plan_id, "черновик/отменённый план")
    flash(request, "План удалён.", "info")
    return RedirectResponse("/disposal", status_code=303)
