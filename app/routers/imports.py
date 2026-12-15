"""Импорт инвентаря и объектов данных из CSV/JSON."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.security import require_roles, verify_csrf
from app.services.import_service import import_data_assets, import_equipment
from app.templating import flash, render

router = APIRouter()

MAX_SIZE = 5 * 1024 * 1024
ALLOWED = (".csv", ".json")

SAMPLE_EQUIPMENT = """inv_number;name;type;manufacturer;model;serial_number;department;owner;commissioned_at;warranty_end;status;condition_score;criticality;power_w;weight_kg;purchase_cost;residual_value;repair_cost_last_year;location;last_inventory_at;notes
INV-9001;Рабочая станция бухгалтера;pc;Lenovo;ThinkCentre M70q;SN-900001;Финансовый департамент;owner;2019-03-15;2022-03-15;in_use;4;3;180;6.5;72000;9000;14000;Каб. 214;2026-02-01;Плановая замена
INV-9002;Сервер резервного копирования;server;Dell;PowerEdge R450;SN-900002;ИТ-департамент;;2017-11-20;2020-11-20;to_dispose;5;4;520;24;410000;0;68000;Серверная;2025-12-10;Выведен из эксплуатации
"""

SAMPLE_DATA = """equipment_inv;name;data_type;volume_gb;owner;created_at_date;last_access_at;retention_until;copies_count;quality_issues;is_backup;is_derived;status;notes
INV-9001;Бухгалтерская база;database;48.5;Иванов И.И.;2021-01-10;2026-05-20;2027-01-10;2;0;false;false;active;Ежедневная выгрузка
INV-9001;Архив договоров;files;120.0;Иванов И.И.;2019-06-01;2024-01-15;2024-06-01;1;1;false;false;active;Требует проверки
INV-9002;Резервная копия почты;backup;860.0;Петрова М.А.;2024-02-01;2026-06-01;2029-02-01;1;0;true;false;active;
"""


def _page(request: Request, user: User, result_equipment=None, result_data=None,
          filename: str = ""):
    return render(request, "import.html", {
        "user": user, "result_equipment": result_equipment,
        "result_data": result_data, "filename": filename,
    })


async def _read_upload(upload: UploadFile) -> tuple[bytes, str]:
    filename = upload.filename or "upload.csv"
    if not filename.lower().endswith(ALLOWED):
        raise ValueError("Допустимы только файлы CSV и JSON")
    content = await upload.read()
    if not content:
        raise ValueError("Файл пуст")
    if len(content) > MAX_SIZE:
        raise ValueError("Файл больше 5 МБ")
    return content, filename


@router.get("/import")
def import_page(request: Request, user: User = Depends(require_roles("owner", "steward"))):
    return _page(request, user)


@router.post("/import/equipment")
async def import_equipment_file(request: Request,
                                upload: UploadFile = File(...),
                                user: User = Depends(require_roles("owner", "steward")),
                                db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form.get("csrf"))
    try:
        content, filename = await _read_upload(upload)
        result = import_equipment(db, content, filename, user)
        flash(request, f"Импорт оборудования: создано {result['created']} из {result['total']}.",
              "success" if not result["errors"] else "info")
        return _page(request, user, result_equipment=result, filename=filename)
    except Exception as exc:
        db.rollback()
        flash(request, f"Ошибка импорта: {exc}", "error")
        return _page(request, user)


@router.post("/import/data")
async def import_data_file(request: Request,
                           upload: UploadFile = File(...),
                           user: User = Depends(require_roles("owner", "steward")),
                           db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form.get("csrf"))
    try:
        content, filename = await _read_upload(upload)
        result = import_data_assets(db, content, filename, user)
        flash(request, f"Импорт объектов данных: создано {result['created']} из {result['total']}.",
              "success" if not result["errors"] else "info")
        return _page(request, user, result_data=result, filename=filename)
    except Exception as exc:
        db.rollback()
        flash(request, f"Ошибка импорта: {exc}", "error")
        return _page(request, user)


@router.get("/import/sample/{kind}")
def sample_file(kind: str):
    if kind not in ("equipment.csv", "data.csv"):
        return Response("Не найдено", status_code=404, media_type="text/plain")
    content = SAMPLE_EQUIPMENT if kind == "equipment.csv" else SAMPLE_DATA
    return Response(
        content="﻿" + content, media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{kind}"'},
    )
