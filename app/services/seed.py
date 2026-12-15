"""Демонстрационные данные: 60 единиц оборудования и ~160 объектов данных."""
from __future__ import annotations

import hashlib
import random
from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from app.models import (DataAsset, DataAssetVersion, Department, DisposalPlan, Equipment,
                        User)
from app.security import hash_password
from app.services.analytics import data_toxicity, equipment_priority, plan_estimate
from app.services.audit import log_event, save_metric_snapshot
from app.services.settings_service import ensure_defaults, get_settings

TODAY = date.today()
TYPES = ["server"] * 8 + ["pc"] * 18 + ["laptop"] * 14 + ["printer"] * 5 + ["network"] * 6 + ["storage"] * 5 + ["monitor"] * 4
NAMES = {
    "server": ["Сервер БД", "Сервер приложений", "Сервер виртуализации", "Файловый сервер"],
    "pc": ["Рабочая станция", "ПК отдела", "ПК бухгалтера", "ПК аналитика", "ПК менеджера"],
    "laptop": ["Ноутбук", "Ноутбук руководителя", "Ноутбук инженера", "Ноутбук аналитика"],
    "printer": ["МФУ", "Сетевой принтер", "Лазерный принтер"],
    "network": ["Коммутатор", "Маршрутизатор", "Патч-панель", "Точка доступа"],
    "storage": ["СХД", "Дисковая полка", "NAS-хранилище"],
    "monitor": ["Монитор", "Монитор рабочего места"],
}
VENDORS = {"server": ["Dell", "HPE", "Supermicro"], "pc": ["Lenovo", "HP", "Dell"],
           "laptop": ["Lenovo", "HP", "Apple"], "printer": ["Kyocera", "HP", "Canon"],
           "network": ["Cisco", "Huawei", "TP-Link"], "storage": ["NetApp", "Dell EMC", "Synology"],
           "monitor": ["Dell", "Samsung", "LG"]}
POWER = {"server": (350, 900), "pc": (120, 350), "laptop": (45, 120), "printer": (300, 800),
         "network": (20, 120), "storage": (200, 600), "monitor": (20, 70)}
WEIGHT = {"server": (12, 32), "pc": (5, 12), "laptop": (1.2, 3.0), "printer": (8, 25),
          "network": (1, 8), "storage": (15, 40), "monitor": (2, 8)}
COST = {"server": (250000, 1200000), "pc": (45000, 120000), "laptop": (60000, 180000),
        "printer": (30000, 150000), "network": (20000, 300000), "storage": (300000, 1500000),
        "monitor": (12000, 45000)}


def _checksum(*parts) -> str:
    return hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()


def seed_if_empty(db: Session) -> bool:
    if db.query(User).count() > 0:
        return False
    ensure_defaults(db)
    rnd = random.Random(2026)
    users = [
        User(username="admin", full_name="Администратор системы", role="admin",
             password_hash=hash_password("admin123")),
        User(username="owner", full_name="Иванов Иван (владелец данных)", role="owner",
             password_hash=hash_password("owner123")),
        User(username="steward", full_name="Петрова Мария (дата-стюард)", role="steward",
             password_hash=hash_password("steward123")),
        User(username="storage", full_name="Сидоров Павел (хранилище)", role="storage_admin",
             password_hash=hash_password("storage123")),
        User(username="auditor", full_name="Аудиторова Анна (аудитор)", role="auditor",
             password_hash=hash_password("auditor123")),
    ]
    db.add_all(users)
    departments = [
        Department(name="ИТ-департамент", location="Москва, корп. А"),
        Department(name="Финансовый департамент", location="Москва, корп. Б"),
        Department(name="Аналитика", location="Москва, корп. А"),
        Department(name="HR", location="Москва, корп. В"),
        Department(name="Операционный блок", location="Санкт-Петербург"),
        Department(name="Маркетинг", location="Москва, корп. Б"),
        Department(name="R&D", location="Москва, корп. Г"),
    ]
    db.add_all(departments)
    db.flush()

    equipment: list[Equipment] = []
    for idx in range(60):
        typ = TYPES[idx % len(TYPES)]
        name = rnd.choice(NAMES[typ]) + f" №{idx + 1:02d}"
        years = round(rnd.uniform(0.4, 9.0), 1)
        commissioned = TODAY - timedelta(days=int(years * 365.25))
        status = ("in_use" if idx < 38 else "repair" if idx < 46 else
                  "reserve" if idx < 50 else "to_dispose" if idx < 58 else "disposed")
        condition = rnd.choices([1, 2, 3, 4, 5], weights=[15, 25, 30, 20, 10])[0]
        criticality = rnd.choices([1, 2, 3, 4, 5], weights=[10, 20, 35, 25, 10])[0]
        power = rnd.uniform(*POWER[typ])
        weight = rnd.uniform(*WEIGHT[typ])
        cost = rnd.uniform(*COST[typ])
        residual = max(0.0, cost * max(0.0, 1 - years / 7) * rnd.uniform(0.15, 0.65))
        eq = Equipment(
            inv_number=f"INV-{1000 + idx}", name=name, type=typ,
            manufacturer=rnd.choice(VENDORS[typ]),
            model=f"Model-{rnd.randint(100, 999)}",
            serial_number=f"SN-{rnd.randint(100000, 999999)}",
            department_id=rnd.choice(departments).id,
            owner_id=users[1].id if idx % 3 == 0 else None,
            commissioned_at=commissioned,
            warranty_end=commissioned + timedelta(days=int(3 * 365.25)),
            status=status, condition_score=condition, criticality=criticality,
            power_w=round(power, 1), weight_kg=round(weight, 1),
            purchase_cost=round(cost, 2), residual_value=round(residual, 2),
            repair_cost_last_year=round(cost * rnd.uniform(0, 0.18), 2),
            location=f"Каб. {rnd.randint(100, 599)}",
            last_inventory_at=TODAY - timedelta(days=rnd.randint(5, 300)),
            notes="Демонстрационная запись",
        )
        eq.checksum = _checksum(eq.inv_number, eq.serial_number, eq.model)
        db.add(eq)
        equipment.append(eq)
    db.flush()

    assets: list[DataAsset] = []
    previous_checksums: list[str] = []
    for eq in equipment:
        if eq.type in ("printer", "network", "monitor"):
            count = rnd.randint(0, 1)
        elif eq.type in ("server", "storage"):
            count = rnd.randint(3, 6)
        else:
            count = rnd.randint(1, 3)
        for j in range(count):
            dtype = rnd.choices(["database", "files", "backup", "logs", "personal_data", "other"],
                                weights=[18, 30, 18, 14, 12, 8])[0]
            volume = round(({"database": 120, "files": 55, "backup": 90, "logs": 15,
                             "personal_data": 35, "other": 25}[dtype]) * rnd.uniform(0.3, 1.8), 1)
            created = TODAY - timedelta(days=rnd.randint(60, 2200))
            last_access = TODAY - timedelta(days=rnd.choices(
                [rnd.randint(0, 30), rnd.randint(31, 180), rnd.randint(181, 700)],
                weights=[45, 30, 25])[0])
            retention = created + timedelta(days=int(365.25 * rnd.choice([1, 2, 3, 5])))
            csum = _checksum(eq.inv_number, dtype, j, volume)
            # 12% объектов — полные дубликаты по checksum
            if previous_checksums and rnd.random() < 0.12:
                csum = rnd.choice(previous_checksums)
            previous_checksums.append(csum)
            missing_owner = rnd.random() < 0.08
            empty_checksum = rnd.random() < 0.04
            bad_quality = rnd.random() < 0.10
            asset = DataAsset(
                equipment_id=eq.id, name=f"{dtype.upper()} {eq.inv_number}-{j + 1}",
                data_type=dtype, volume_gb=volume,
                owner="" if missing_owner else rnd.choice(["Иванов И.И.", "Петрова М.А.", "Сидоров П.П."]),
                created_at_date=created, last_access_at=last_access,
                retention_until=retention,
                checksum="" if empty_checksum else csum,
                copies_count=rnd.choice([1, 1, 1, 2, 3]),
                version=rnd.choice([1, 1, 1, 2, 3]),
                quality_issues=1 if bad_quality else 0,
                is_backup=dtype == "backup", is_derived=rnd.random() < 0.10,
                status="active" if rnd.random() > 0.08 else "archived",
                notes="Демонстрационный объект данных",
            )
            if bad_quality and rnd.random() < 0.3:
                asset.retention_until = created - timedelta(days=30)  # противоречие
            db.add(asset)
            assets.append(asset)
    db.flush()
    # История версий для объектов, у которых версия больше первой.
    for asset in assets:
        for v in range(1, int(asset.version or 1)):
            db.add(DataAssetVersion(
                asset_id=asset.id, version=v, name=asset.name,
                volume_gb=round((asset.volume_gb or 0) * (0.92 + 0.03 * v), 2),
                owner=asset.owner, checksum=(asset.checksum or "")[:32] + f"{v:032d}"[:32],
                status="archived" if v < 2 else asset.status,
            ))
    db.flush()

    settings = get_settings(db)
    for eq in equipment:
        if eq.status != "to_dispose":
            continue
        personal = any(a.equipment_id == eq.id and a.data_type == "personal_data" for a in assets)
        info = equipment_priority(eq, personal)
        est = plan_estimate(eq, info["recommended_method"], settings)
        plan = DisposalPlan(
            equipment_id=eq.id, method=info["recommended_method"],
            planned_date=TODAY + timedelta(days=rnd.randint(10, 60)),
            status="draft", rationale="Демонстрационный план по приоритету списания",
            data_sanitization_required=personal, created_by=users[2].id,
            cost_estimate=est["cost_estimate"],
            revenue_estimate=est["revenue_estimate"],
            co2_avoided_kg=est["co2_avoided_kg"],
        )
        db.add(plan)
    db.commit()

    tox = data_toxicity(db, settings)
    save_metric_snapshot({"toxicity_index": tox["toxicity_index"], "eco_index": tox["eco_index"],
                          "volume_gb": tox["volume_gb"], "dark_gb": tox["gb"]["dark"],
                          "duplicate_gb": tox["gb"]["duplicate"]})
    # Демонстрационная история для графика динамики: 26 недельных снимков.
    for days_ago in range(182, 0, -7):
        factor = 0.88 + 0.12 * (1 - days_ago / 182)
        eco = round(tox["eco_index"] * factor, 4)
        stamp = datetime.combine(TODAY - timedelta(days=days_ago),
                                 datetime.min.time().replace(hour=12)).isoformat(timespec="seconds")
        save_metric_snapshot({
            "toxicity_index": round(1 - eco, 4),
            "eco_index": eco,
            "volume_gb": round(tox["volume_gb"] * factor, 2),
            "dark_gb": round(tox["gb"]["dark"] * (1.06 - 0.06 * factor), 2),
            "duplicate_gb": round(tox["gb"]["duplicate"] * factor, 2),
            "demo": True,
        }, timestamp=stamp)
    log_event(users[0], "seed", "database", None,
              f"создано: {len(equipment)} оборудования, {len(assets)} объектов данных")
    return True
