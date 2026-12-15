"""Экспорт отчётов в CSV для дальнейшей обработки в Excel."""
from __future__ import annotations

import csv
import io
from datetime import date

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.config import DATA_TYPE_LABELS, METHOD_LABELS, STATUS_LABELS, TYPE_LABELS
from app.database import get_db
from app.models import DataAsset, DisposalPlan, Equipment, User
from app.security import require_user
from app.services.analytics import dashboard
from app.templating import render

router = APIRouter()


def _csv_response(rows: list[list], filename: str) -> Response:
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    writer.writerows(rows)
    return Response(
        content="﻿" + buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _iso(value) -> str:
    return value.isoformat() if value else ""


@router.get("/reports")
def reports_page(request: Request, user: User = Depends(require_user),
                 db: Session = Depends(get_db)):
    return render(request, "reports.html", {
        "user": user, "today": date.today().isoformat(),
        "data": dashboard(db),
    })


@router.get("/reports/equipment.csv")
def equipment_csv(user: User = Depends(require_user), db: Session = Depends(get_db)):
    rows = [["Инвентарный номер", "Наименование", "Тип", "Производитель", "Модель",
             "Серийный номер", "Подразделение", "Владелец", "Дата ввода", "Гарантия до",
             "Статус", "Состояние (1-5)", "Критичность (1-5)", "Мощность, Вт",
             "Вес, кг", "Стоимость, ₽", "Остаточная стоимость, ₽", "Ремонты за год, ₽",
             "Местоположение", "Инвентаризация", "SHA-256"]]
    for e in db.query(Equipment).order_by(Equipment.inv_number).all():
        rows.append([
            e.inv_number, e.name, TYPE_LABELS.get(e.type, e.type), e.manufacturer, e.model,
            e.serial_number, e.department.name if e.department else "",
            e.owner.full_name if e.owner else "", _iso(e.commissioned_at), _iso(e.warranty_end),
            STATUS_LABELS.get(e.status, e.status), e.condition_score, e.criticality,
            e.power_w, e.weight_kg, e.purchase_cost, e.residual_value,
            e.repair_cost_last_year, e.location, _iso(e.last_inventory_at), e.checksum,
        ])
    return _csv_response(rows, "equipment_inventory.csv")


@router.get("/reports/data.csv")
def data_csv(user: User = Depends(require_user), db: Session = Depends(get_db)):
    rows = [["ID", "Оборудование", "Наименование", "Тип данных", "Объём, ГБ", "Владелец",
             "Создан", "Последнее обращение", "Хранить до", "Копий", "Проблемы качества",
             "Резервная копия", "Производный", "Статус", "SHA-256"]]
    for a in db.query(DataAsset).order_by(DataAsset.id).all():
        rows.append([
            a.id, a.equipment.inv_number if a.equipment else "", a.name,
            DATA_TYPE_LABELS.get(a.data_type, a.data_type), a.volume_gb, a.owner,
            _iso(a.created_at_date), _iso(a.last_access_at), _iso(a.retention_until),
            a.copies_count, a.quality_issues, "да" if a.is_backup else "нет",
            "да" if a.is_derived else "нет", a.status, a.checksum,
        ])
    return _csv_response(rows, "data_assets.csv")


@router.get("/reports/disposal.csv")
def disposal_csv(user: User = Depends(require_user), db: Session = Depends(get_db)):
    rows = [["ID", "Оборудование", "Способ", "Плановая дата", "Статус", "Обоснование",
             "Затраты, ₽", "Доход, ₽", "CO₂, кг", "Санитизация", "Подрядчик",
             "Создан", "Утверждён", "Выполнен"]]
    for p in db.query(DisposalPlan).order_by(DisposalPlan.id).all():
        rows.append([
            p.id, p.equipment.inv_number if p.equipment else "", METHOD_LABELS.get(p.method, p.method),
            _iso(p.planned_date), p.status, p.rationale, p.cost_estimate, p.revenue_estimate,
            p.co2_avoided_kg, "да" if p.data_sanitization_required else "нет", p.contractor,
            _iso(p.created_at), _iso(p.approved_at), _iso(p.executed_at),
        ])
    return _csv_response(rows, "disposal_plans.csv")


@router.get("/reports/summary.csv")
def summary_csv(user: User = Depends(require_user), db: Session = Depends(get_db)):
    d = dashboard(db)
    tox, eq = d["toxicity"], d["equipment"]
    rows = [
        ["Показатель", "Значение", "Единица"],
        ["Единиц оборудования", eq["total"], "шт."],
        ["К списанию", eq["to_dispose"], "шт."],
        ["Средний возраст", eq["avg_age_years"], "лет"],
        ["Объём данных", tox["volume_gb"], "ГБ"],
        ["Индекс токсичности", tox["toxicity_index"], "0..1"],
        ["Индекс экологичности", tox["eco_index"], "0..1"],
        ["Индекс экологичности (100)", tox["eco_index_100"], "балл"],
        ["Дубликаты", tox["gb"]["duplicate"], "ГБ"],
        ["Тёмные данные", tox["gb"]["dark"], "ГБ"],
        ["Просроченное хранение", tox["gb"]["overdue"], "ГБ"],
        ["Потенциал освобождения", d["potential_freed_gb"], "ГБ"],
        ["Экономия на хранении", d["potential_saving_rub_year"], "₽/год"],
        ["Энергопотребление данных", tox["cost"]["energy_kwh_year"], "кВт·ч/год"],
        ["Выбросы CO₂", tox["cost"]["co2_kg_year"], "кг/год"],
    ]
    return _csv_response(rows, "eco_summary.csv")
