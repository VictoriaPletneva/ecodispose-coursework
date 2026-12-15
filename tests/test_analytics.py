"""Расчёт токсичности, приоритета и смет утилизации."""
from __future__ import annotations

from datetime import date, timedelta

from app.database import SessionLocal
from app.models import Equipment
from app.services.analytics import (data_toxicity, dashboard, equipment_metrics,
                                   equipment_priority, plan_estimate)
from app.services.seed import seed_if_empty
from app.services.settings_service import get_settings


def test_seed_is_idempotent():
    db = SessionLocal()
    try:
        assert seed_if_empty(db) is False  # данные уже созданы при старте приложения
        assert db.query(Equipment).count() >= 60
    finally:
        db.close()


def test_toxicity_bounds_and_weights():
    db = SessionLocal()
    try:
        tox = data_toxicity(db)
        assert 0 <= tox["toxicity_index"] <= 1
        assert 0 <= tox["eco_index"] <= 1
        assert abs(sum(tox["weights"].values()) - 1.0) < 1e-6
        assert all(0 <= v <= 1 for v in tox["components"].values())
        assert tox["potential"]["freed_gb"] <= tox["volume_gb"]
        assert tox["potential"]["freed_gb"] > 0
        assert tox["counts"]["duplicate_groups"] > 0
        assert tox["counts"]["dark_assets"] > 0
        assert tox["recommendations"]
    finally:
        db.close()


def test_priority_grows_with_age_and_condition():
    db = SessionLocal()
    try:
        young = Equipment(inv_number="TMP-Y", name="Молодой", type="pc",
                          commissioned_at=date.today() - timedelta(days=365),
                          condition_score=1, criticality=4, power_w=150,
                          purchase_cost=80000, weight_kg=6)
        old = Equipment(inv_number="TMP-O", name="Старый", type="pc",
                        commissioned_at=date.today() - timedelta(days=365 * 7),
                        condition_score=5, criticality=2, power_w=300,
                        purchase_cost=80000, weight_kg=6)
        db.add_all([young, old])
        db.flush()
        young_info = equipment_priority(young, False)
        old_info = equipment_priority(old, False)
        assert 0 <= young_info["priority"] <= 1
        assert old_info["priority"] > young_info["priority"]
        assert equipment_priority(old, True)["recommended_method"] == "secure_destruction"
        db.rollback()
    finally:
        db.close()


def test_plan_estimate_for_all_methods():
    eq = Equipment(inv_number="TMP-E", name="Тест", type="server", weight_kg=20,
                   purchase_cost=300000, residual_value=30000)
    db = SessionLocal()
    try:
        settings = get_settings(db)
        for method in ("reuse", "refurbish", "resale", "recycle", "secure_destruction"):
            estimate = plan_estimate(eq, method, settings)
            assert estimate["cost_estimate"] >= 0
            assert estimate["revenue_estimate"] >= 0
            assert estimate["co2_avoided_kg"] >= 0
            assert "net_benefit" in estimate
    finally:
        db.close()


def test_dashboard_contains_both_domains():
    db = SessionLocal()
    try:
        data = dashboard(db)
        assert data["equipment"]["total"] >= 60
        assert "candidates" in data["equipment"]
        assert data["potential_freed_gb"] == data["toxicity"]["potential"]["freed_gb"]
        metrics = equipment_metrics(db)
        assert metrics["energy_kwh_year"] >= 0
        assert metrics["total_weight_kg"] >= 0
    finally:
        db.close()
