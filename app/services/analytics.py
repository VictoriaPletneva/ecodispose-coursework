"""Метрики экологичности данных и приоритет утилизации оборудования."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from app.config import (DATA_TYPE_LABELS, METHOD_LABELS, STATUS_LABELS,
                        TYPE_LABELS, USEFUL_LIFE_YEARS)
from app.models import DataAsset, Equipment
from app.services.settings_service import get_settings


def _years_between(start: date | None, end: date) -> float:
    if not start:
        return 0.0
    return max(0.0, (end - start).days / 365.25)


def _safe_ratio(value: float, base: float) -> float:
    return 0.0 if base <= 0 else max(0.0, min(1.0, value / base))


def data_toxicity(db: Session, settings: dict[str, float] | None = None) -> dict[str, Any]:
    """Четыре группы метрик + интегральный индекс токсичности данных.

    toxicity = 0 — хорошо, 1 — предельно плохо.
    eco_index = 1 - toxicity.
    Веса по умолчанию: объём 0.20, избыточность 0.30,
    актуальность 0.25, качество 0.25 (обоснование — в ПЗ).
    """
    settings = settings or get_settings(db)
    today = date.today()
    assets: list[DataAsset] = db.query(DataAsset).filter(DataAsset.status != "deleted").all()
    total_gb = sum(max(0.0, a.volume_gb or 0.0) for a in assets)

    # --- избыточность: одинаковый checksum = полный дубликат ---
    by_checksum: dict[str, list[DataAsset]] = defaultdict(list)
    for a in assets:
        if a.checksum:
            by_checksum[a.checksum].append(a)
    duplicate_count = 0
    duplicate_gb = 0.0
    duplicate_groups = 0
    duplicate_extra_ids: set[int] = set()
    for group in by_checksum.values():
        if len(group) > 1:
            duplicate_groups += 1
            duplicate_count += len(group) - 1
            ordered = sorted(group, key=lambda x: x.volume_gb or 0.0, reverse=True)
            duplicate_extra_ids.update(x.id for x in ordered[1:])
            duplicate_gb += sum(max(0.0, x.volume_gb or 0.0) for x in ordered[1:])  # оставляем одну копию
    backup_gb = sum(max(0.0, a.volume_gb or 0.0) for a in assets if a.is_backup)
    derived_gb = sum(max(0.0, a.volume_gb or 0.0) for a in assets if a.is_derived)
    redundancy_gb = min(total_gb, duplicate_gb + backup_gb + derived_gb)

    # Оценка сжимаемости по типу данных: средние коэффициенты для учебной модели.
    compression_ratios = {"database": 2.2, "files": 1.6, "backup": 1.4,
                          "logs": 4.0, "personal_data": 1.5, "other": 1.8}
    compressible_gb = sum(
        max(0.0, a.volume_gb or 0.0) * (1 - 1 / compression_ratios.get(a.data_type, 1.8))
        for a in assets if not a.is_backup)
    compressibility = round(total_gb / (total_gb - compressible_gb), 3) if total_gb > compressible_gb else 1.0
    by_department: dict[str, float] = defaultdict(float)
    for a in assets:
        name = (a.equipment.department.name if a.equipment and a.equipment.department
                else "Без подразделения")
        by_department[name] += max(0.0, a.volume_gb or 0.0)

    # --- актуальность: «тёмные данные» и просроченное хранение ---
    dark_days = int(settings.get("dark_days", 180))
    dark_assets = [a for a in assets if not a.last_access_at
                   or (today - a.last_access_at).days > dark_days]
    dark_gb = sum(max(0.0, a.volume_gb or 0.0) for a in dark_assets)
    ages = [(today - a.created_at_date).days for a in assets
            if a.created_at_date and a.created_at_date <= today]
    avg_age_days = sum(ages) / len(ages) if ages else 0.0
    max_age_days = max(ages) if ages else 0
    overdue = [a for a in assets if a.retention_until and a.retention_until < today]
    overdue_gb = sum(max(0.0, a.volume_gb or 0.0) for a in overdue)

    # --- качество: пропуски, противоречия, аномалии ---
    bad_quality: list[DataAsset] = []
    missing_fields = 0
    contradictions = 0
    anomalies = 0
    for a in assets:
        missing = sum(1 for v in (a.name, a.data_type, a.volume_gb, a.owner, a.checksum)
                      if v in (None, "") or v == 0)
        missing_fields += missing
        contradiction = bool(
            (a.retention_until and a.created_at_date and a.retention_until < a.created_at_date) or
            (a.last_access_at and a.created_at_date and a.last_access_at < a.created_at_date) or
            (a.copies_count is not None and a.copies_count < 1)
        )
        contradictory = bool(contradiction)
        anomaly = bool((a.volume_gb or 0) < 0 or (a.quality_issues or 0) > 0)
        contradictions += int(contradictory)
        anomalies += int(anomaly)
        if missing or contradictory or anomaly:
            bad_quality.append(a)
    quality_bad = len(bad_quality)

    # --- нормализация 0..1 ---
    quota = max(1.0, settings.get("volume_quota_gb", 2500))
    volume_score = _safe_ratio(total_gb, quota)
    redundancy_score = _safe_ratio(redundancy_gb, total_gb) if total_gb else 0.0
    freshness_score = _safe_ratio(dark_gb + overdue_gb, total_gb) if total_gb else 0.0
    quality_score = _safe_ratio(quality_bad, len(assets)) if assets else 0.0

    raw_weights = {
        "volume": settings.get("weight_volume", 0.20),
        "redundancy": settings.get("weight_redundancy", 0.30),
        "freshness": settings.get("weight_freshness", 0.25),
        "quality": settings.get("weight_quality", 0.25),
    }
    total_w = sum(raw_weights.values()) or 1.0
    weights = {k: v / total_w for k, v in raw_weights.items()}
    toxicity = (volume_score * weights["volume"] + redundancy_score * weights["redundancy"]
                + freshness_score * weights["freshness"] + quality_score * weights["quality"])
    eco_index = 1.0 - toxicity

    storage_cost_year = (total_gb * settings.get("storage_cost_per_gb_month", 2.5) * 12)
    energy_kwh_year = total_gb * settings.get("kwh_per_gb_year", 0.0006)
    energy_cost_year = energy_kwh_year * settings.get("electricity_tariff_rub_kwh", 5.5)
    co2_kg_year = energy_kwh_year * settings.get("co2_kg_per_kwh", 0.45)

    # Уникальный эффект: один объект может быть одновременно дубликатом,
    # тёмным и просроченным — нельзя суммировать группы напрямую.
    removable_ids = duplicate_extra_ids | {a.id for a in dark_assets} | {a.id for a in overdue}
    removable_gb = sum(max(0.0, a.volume_gb or 0.0) for a in assets if a.id in removable_ids)
    potential_saving = removable_gb * settings.get("storage_cost_per_gb_month", 2.5) * 12

    recommendations = []
    if duplicate_count:
        freed = duplicate_gb
        recommendations.append({
            "type": "duplicates", "title": "Удалить полные дубликаты",
            "detail": f"Найдено {duplicate_count} копий в {duplicate_groups} группах с одинаковым checksum.",
            "count": duplicate_count, "freed_gb": round(freed, 2),
            "saving_rub_year": round(freed * settings.get("storage_cost_per_gb_month", 2.5) * 12, 2),
        })
    if dark_assets:
        recommendations.append({
            "type": "dark", "title": "Разобрать «тёмные данные»",
            "detail": f"{len(dark_assets)} объектов не открывались более {dark_days} дней.",
            "count": len(dark_assets), "freed_gb": round(dark_gb, 2),
            "saving_rub_year": round(dark_gb * settings.get("storage_cost_per_gb_month", 2.5) * 12, 2),
        })
    if overdue:
        recommendations.append({
            "type": "retention", "title": "Исполнить правила хранения",
            "detail": f"{len(overdue)} объектов превысили срок хранения.",
            "count": len(overdue), "freed_gb": round(overdue_gb, 2),
            "saving_rub_year": round(overdue_gb * settings.get("storage_cost_per_gb_month", 2.5) * 12, 2),
        })
    if compressible_gb > 0:
        recommendations.append({
            "type": "compression", "title": "Применить сжатие и дедупликацию",
            "detail": f"Оценка сжимаемости {compressibility}×; резерв — {round(compressible_gb, 1)} ГБ "
                      f"без учёта уже выявленных дубликатов.",
            "count": len(assets), "freed_gb": round(compressible_gb, 1),
            "saving_rub_year": round(compressible_gb * settings.get("storage_cost_per_gb_month", 2.5) * 12, 2),
        })
    if quality_bad:
        recommendations.append({
            "type": "quality", "title": "Заполнить и проверить метаданные",
            "detail": f"{quality_bad} записей имеют пропуски, противоречия или аномалии.",
            "count": quality_bad, "freed_gb": 0.0, "saving_rub_year": 0.0,
        })

    return {
        "assets_total": len(assets),
        "volume_gb": round(total_gb, 2),
        "by_type": {DATA_TYPE_LABELS.get(k, k): round(v, 2)
                    for k, v in _sum_by(assets, "data_type", "volume_gb").items()},
        "by_department": {k: round(v, 2) for k, v in sorted(
            by_department.items(), key=lambda x: x[1], reverse=True)},
        "compression": {
            "ratio": compressibility,
            "potential_gb": round(compressible_gb, 2),
            "saving_rub_year": round(compressible_gb * settings.get("storage_cost_per_gb_month", 2.5) * 12, 2),
        },
        "counts": {
            "duplicate_groups": duplicate_groups,
            "duplicate_copies": duplicate_count,
            "backup_assets": sum(1 for a in assets if a.is_backup),
            "derived_assets": sum(1 for a in assets if a.is_derived),
            "dark_assets": len(dark_assets),
            "overdue_assets": len(overdue),
            "quality_bad_assets": quality_bad,
            "missing_fields": missing_fields,
            "contradictions": contradictions,
            "anomalies": anomalies,
        },
        "gb": {
            "duplicate": round(duplicate_gb, 2),
            "backup": round(backup_gb, 2),
            "derived": round(derived_gb, 2),
            "redundancy": round(redundancy_gb, 2),
            "dark": round(dark_gb, 2),
            "overdue": round(overdue_gb, 2),
        },
        "freshness": {
            "avg_age_days": round(avg_age_days, 1),
            "max_age_days": max_age_days,
            "dark_days_threshold": dark_days,
            "dark_share": round(freshness_score, 4),
        },
        "components": {
            "volume": round(volume_score, 4),
            "redundancy": round(redundancy_score, 4),
            "freshness": round(freshness_score, 4),
            "quality": round(quality_score, 4),
        },
        "weights": {k: round(v, 4) for k, v in weights.items()},
        "toxicity_index": round(toxicity, 4),
        "eco_index": round(eco_index, 4),
        "eco_index_100": round(eco_index * 100, 1),
        "cost": {
            "storage_rub_year": round(storage_cost_year, 2),
            "energy_kwh_year": round(energy_kwh_year, 3),
            "energy_rub_year": round(energy_cost_year, 2),
            "co2_kg_year": round(co2_kg_year, 3),
            "redundancy_rub_year": round(redundancy_gb * settings.get("storage_cost_per_gb_month", 2.5) * 12, 2),
            "dark_rub_year": round(dark_gb * settings.get("storage_cost_per_gb_month", 2.5) * 12, 2),
            "overdue_rub_year": round(overdue_gb * settings.get("storage_cost_per_gb_month", 2.5) * 12, 2),
            "redundancy_kwh_year": round(redundancy_gb * settings.get("kwh_per_gb_year", 0.0006), 3),
            "dark_kwh_year": round(dark_gb * settings.get("kwh_per_gb_year", 0.0006), 3),
        },
        "recommendations": recommendations,
        "potential": {
            "removable_assets": len(removable_ids),
            "freed_gb": round(removable_gb, 2),
            "saving_rub_year": round(potential_saving, 2),
        },
    }


def _sum_by(items: list[Any], attr: str, value_attr: str) -> dict[str, float]:
    out: dict[str, float] = defaultdict(float)
    for item in items:
        out[getattr(item, attr, "other")] += max(0.0, getattr(item, value_attr, 0.0) or 0.0)
    return out


def equipment_priority(eq: Equipment, personal_data: bool = False) -> dict[str, Any]:
    """Приоритет списания 0..1: чем выше, тем раньше оборудование уходит в утилизацию."""
    today = date.today()
    useful = USEFUL_LIFE_YEARS.get(eq.type, 5)
    age = _years_between(eq.commissioned_at or (eq.created_at.date() if eq.created_at else None), today)
    age_ratio = min(1.0, age / useful)
    condition = min(1.0, max(0.0, (eq.condition_score or 3) / 5.0))
    repair_ratio = _safe_ratio(eq.repair_cost_last_year or 0.0, eq.purchase_cost or 1.0)
    energy_ratio = _safe_ratio(eq.power_w or 0.0, 800.0)
    criticality_ratio = min(1.0, max(0.0, (5 - (eq.criticality or 3)) / 4.0))
    priority = (0.35 * age_ratio + 0.20 * condition + 0.20 * repair_ratio
                + 0.15 * energy_ratio + 0.10 * criticality_ratio)
    priority = round(min(1.0, max(0.0, priority)), 4)

    if personal_data and (eq.condition_score or 3) >= 4:
        method = "secure_destruction"
    elif (eq.condition_score or 3) <= 2 and age_ratio < 0.7:
        method = "reuse"
    elif (eq.condition_score or 3) <= 3 and age_ratio < 0.9:
        method = "refurbish"
    elif (eq.residual_value or 0) > 0 and (eq.residual_value or 0) > 0.15 * (eq.purchase_cost or 1):
        method = "resale"
    else:
        method = "recycle"
    return {
        "priority": priority,
        "age_years": round(age, 1),
        "age_ratio": round(age_ratio, 4),
        "condition_ratio": round(condition, 4),
        "repair_ratio": round(repair_ratio, 4),
        "energy_ratio": round(energy_ratio, 4),
        "criticality_ratio": round(criticality_ratio, 4),
        "recommended_method": method,
        "recommended_method_label": METHOD_LABELS.get(method, method),
        "data_sanitization_required": personal_data,
    }


def plan_estimate(eq: Equipment, method: str, settings: dict[str, float] | None = None) -> dict[str, float]:
    s = settings or {}
    weight = max(0.0, eq.weight_kg or 0.0)
    residual = max(0.0, eq.residual_value or 0.0)
    transport = s.get("transport_cost_rub", 1500.0)
    recycle_rate = s.get("recycle_cost_rub_kg", 45.0)
    disposal_rate = s.get("disposal_cost_rub_kg", 30.0)
    material_rate = s.get("material_revenue_rub_kg", 120.0)
    co2_rate = s.get("co2_avoided_kg_kg", 4.0)
    if method == "reuse":
        cost, revenue, co2 = 0.0, max(residual, 0.1 * (eq.purchase_cost or 0)), weight * 20.0
    elif method == "refurbish":
        cost = transport + weight * recycle_rate * 1.2
        revenue, co2 = residual * 0.5, weight * 12.0
    elif method == "resale":
        cost, revenue, co2 = transport, residual, weight * 8.0
    elif method == "secure_destruction":
        cost, revenue, co2 = transport + weight * disposal_rate * 2.0, 0.0, weight * 2.0
    else:  # recycle
        cost = transport + weight * recycle_rate
        revenue, co2 = weight * material_rate * 0.4, weight * co2_rate
    return {
        "cost_estimate": round(cost, 2),
        "revenue_estimate": round(revenue, 2),
        "net_benefit": round(revenue - cost, 2),
        "co2_avoided_kg": round(co2, 2),
    }


def equipment_metrics(db: Session, settings: dict[str, float] | None = None) -> dict[str, Any]:
    settings = settings or get_settings(db)
    items = db.query(Equipment).all()
    today = date.today()
    by_status = Counter(e.status for e in items)
    by_type = Counter(e.type for e in items)
    active_status = {"in_use", "repair", "reserve", "to_dispose"}
    annual_energy_kwh = sum((e.power_w or 0) / 1000 * 8760 for e in items if e.status in active_status)
    energy_cost = annual_energy_kwh * settings.get("electricity_tariff_rub_kwh", 5.5)
    personal_data_equipment = {a.equipment_id for a in db.query(DataAsset).filter(
        DataAsset.data_type == "personal_data", DataAsset.status != "deleted").all()}

    candidates = []
    for e in items:
        if e.status in ("disposed", "recycled"):
            continue
        info = equipment_priority(e, e.id in personal_data_equipment)
        if info["priority"] >= 0.40 or e.status == "to_dispose":
            est = plan_estimate(e, info["recommended_method"], settings)
            candidates.append({
                "id": e.id, "inv_number": e.inv_number, "name": e.name,
                "type": TYPE_LABELS.get(e.type, e.type),
                "status": STATUS_LABELS.get(e.status, e.status),
                "department": e.department.name if e.department else "—",
                "priority": info["priority"], "age_years": info["age_years"],
                "method": info["recommended_method"],
                "method_label": info["recommended_method_label"],
                "sanitization": info["data_sanitization_required"],
                **est,
            })
    candidates.sort(key=lambda x: x["priority"], reverse=True)
    avg_age = sum(_years_between(e.commissioned_at or (e.created_at.date() if e.created_at else None), today)
                  for e in items) / len(items) if items else 0.0
    return {
        "total": len(items),
        "by_status": {STATUS_LABELS.get(k, k): v for k, v in by_status.items()},
        "by_type": {TYPE_LABELS.get(k, k): v for k, v in by_type.items()},
        "to_dispose": by_status.get("to_dispose", 0),
        "avg_age_years": round(avg_age, 2),
        "total_power_w": round(sum((e.power_w or 0) for e in items if e.status in active_status), 1),
        "energy_kwh_year": round(annual_energy_kwh, 1),
        "energy_cost_rub_year": round(energy_cost, 2),
        "total_weight_kg": round(sum((e.weight_kg or 0) for e in items if e.status not in ("disposed", "recycled")), 1),
        "candidates": candidates[:30],
    }


def dashboard(db: Session) -> dict[str, Any]:
    settings = get_settings(db)
    tox = data_toxicity(db, settings)
    eq = equipment_metrics(db, settings)
    freed = tox["potential"]["freed_gb"]
    return {
        "settings": settings,
        "toxicity": tox,
        "equipment": eq,
        "potential_freed_gb": freed,
        "potential_saving_rub_year": tox["potential"]["saving_rub_year"],
        "potential_co2_kg_year": round(freed * settings.get("kwh_per_gb_year", 0.0006)
                                      * settings.get("co2_kg_per_kwh", 0.45), 3),
    }
