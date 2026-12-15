"""Импорт инвентаря из CSV/JSON — подключение источника данных."""
from __future__ import annotations

import csv
import hashlib
import io
import json
from datetime import date, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.models import DataAsset, Department, Equipment, User
from app.services.audit import log_event

DATE_FORMATS = ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%Y/%m/%d")


def parse_date(value: Any) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    text = str(value).strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def checksum(*parts: Any) -> str:
    raw = "|".join("" if p is None else str(p) for p in parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _read_rows(content: bytes, filename: str) -> list[dict[str, Any]]:
    text = content.decode("utf-8-sig", errors="replace")
    if filename.lower().endswith(".json") or text.lstrip().startswith("["):
        data = json.loads(text)
        if not isinstance(data, list):
            raise ValueError("JSON должен содержать массив объектов")
        return [dict(x) for x in data]
    sample = text[:2048]
    delimiter = ";" if sample.count(";") > sample.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    return [dict(row) for row in reader]


def _get_or_create_department(db: Session, name: str) -> Department | None:
    name = (name or "").strip()
    if not name:
        return None
    dep = db.query(Department).filter(Department.name == name).first()
    if not dep:
        dep = Department(name=name)
        db.add(dep)
        db.flush()
    return dep


def import_equipment(db: Session, content: bytes, filename: str, user: User) -> dict[str, Any]:
    rows = _read_rows(content, filename)
    created, skipped, errors = 0, 0, []
    for idx, row in enumerate(rows, start=2):
        try:
            inv = str(row.get("inv_number") or row.get("инвентарный_номер") or "").strip()
            name = str(row.get("name") or row.get("наименование") or "").strip()
            typ = str(row.get("type") or row.get("тип") or "other").strip()
            if not inv or not name:
                raise ValueError("нужны inv_number и name")
            if db.query(Equipment).filter(Equipment.inv_number == inv).first():
                skipped += 1
                errors.append({"row": idx, "error": f"{inv}: уже существует"})
                continue
            dep = _get_or_create_department(db, str(row.get("department") or row.get("подразделение") or ""))
            owner_name = str(row.get("owner") or row.get("владелец") or "").strip()
            owner = db.query(User).filter(User.username == owner_name).first() if owner_name else None
            eq = Equipment(
                inv_number=inv, name=name, type=typ,
                manufacturer=str(row.get("manufacturer") or row.get("производитель") or ""),
                model=str(row.get("model") or row.get("модель") or ""),
                serial_number=str(row.get("serial_number") or row.get("серийный_номер") or ""),
                department_id=dep.id if dep else None,
                owner_id=owner.id if owner else None,
                commissioned_at=parse_date(row.get("commissioned_at") or row.get("дата_ввода")),
                warranty_end=parse_date(row.get("warranty_end") or row.get("гарантия_до")),
                status=str(row.get("status") or "in_use"),
                condition_score=int(float(row.get("condition_score") or 3)),
                criticality=int(float(row.get("criticality") or 3)),
                power_w=float(row.get("power_w") or 0),
                weight_kg=float(row.get("weight_kg") or 0),
                purchase_cost=float(row.get("purchase_cost") or 0),
                residual_value=float(row.get("residual_value") or 0),
                repair_cost_last_year=float(row.get("repair_cost_last_year") or 0),
                location=str(row.get("location") or ""),
                last_inventory_at=parse_date(row.get("last_inventory_at") or row.get("последняя_инвентаризация")),
                notes=str(row.get("notes") or ""),
            )
            eq.checksum = checksum(inv, eq.serial_number, eq.model)
            db.add(eq)
            created += 1
        except Exception as exc:  # одна плохая строка не должна ломать весь импорт
            errors.append({"row": idx, "error": str(exc)})
    db.commit()
    log_event(user, "import", "equipment", None,
              f"файл={filename}; создано={created}; пропущено={skipped}; ошибок={len(errors)}")
    return {"created": created, "skipped": skipped, "errors": errors, "total": len(rows)}


def import_data_assets(db: Session, content: bytes, filename: str, user: User) -> dict[str, Any]:
    rows = _read_rows(content, filename)
    created, skipped, errors = 0, 0, []
    for idx, row in enumerate(rows, start=2):
        try:
            inv = str(row.get("equipment_inv") or row.get("инвентарный_номер") or "").strip()
            name = str(row.get("name") or row.get("наименование") or "").strip()
            if not inv or not name:
                raise ValueError("нужны equipment_inv и name")
            eq = db.query(Equipment).filter(Equipment.inv_number == inv).first()
            if not eq:
                raise ValueError(f"оборудование {inv} не найдено")
            asset = DataAsset(
                equipment_id=eq.id, name=name,
                data_type=str(row.get("data_type") or "files"),
                volume_gb=float(row.get("volume_gb") or 0),
                owner=str(row.get("owner") or ""),
                created_at_date=parse_date(row.get("created_at_date") or row.get("создано")),
                last_access_at=parse_date(row.get("last_access_at") or row.get("последнее_обращение")),
                retention_until=parse_date(row.get("retention_until") or row.get("хранить_до")),
                copies_count=int(float(row.get("copies_count") or 1)),
                quality_issues=int(float(row.get("quality_issues") or 0)),
                is_backup=str(row.get("is_backup") or "").lower() in ("1", "true", "да"),
                is_derived=str(row.get("is_derived") or "").lower() in ("1", "true", "да"),
                status=str(row.get("status") or "active"),
                notes=str(row.get("notes") or ""),
            )
            asset.checksum = (str(row.get("checksum") or "").strip()
                              or checksum(asset.name, asset.volume_gb, asset.created_at_date,
                                          asset.last_access_at))
            db.add(asset)
            created += 1
        except Exception as exc:
            errors.append({"row": idx, "error": str(exc)})
    db.commit()
    log_event(user, "import", "data_asset", None,
              f"файл={filename}; создано={created}; ошибок={len(errors)}")
    return {"created": created, "skipped": skipped, "errors": errors, "total": len(rows)}
