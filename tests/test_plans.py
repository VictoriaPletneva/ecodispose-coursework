"""Планы утилизации: согласование, санитизация и исполнение."""
from __future__ import annotations

from datetime import date

from app.database import SessionLocal
from app.models import DataAsset, DisposalPlan, Equipment
from tests.conftest import csrf_from


def _new_equipment_with_personal_data() -> int:
    db = SessionLocal()
    try:
        eq = Equipment(inv_number="INV-PLAN-1", name="Сервер с ПДн", type="server",
                       manufacturer="Test", model="T", serial_number="SN-PLAN-1",
                       status="to_dispose", condition_score=5, criticality=4,
                       power_w=500, weight_kg=20, purchase_cost=300000,
                       residual_value=0, commissioned_at=date(2016, 1, 1))
        db.add(eq)
        db.flush()
        db.add(DataAsset(equipment_id=eq.id, name="ПДн клиентов", data_type="personal_data",
                         volume_gb=10, owner="Иванов", checksum="a" * 64))
        db.commit()
        return eq.id
    finally:
        db.close()


def test_plan_requires_sanitization_and_executes(steward):
    eq_id = _new_equipment_with_personal_data()
    token = csrf_from(steward.get("/disposal"))
    response = steward.post("/disposal/new", data={
        "csrf": token, "equipment_id": str(eq_id), "method": "secure_destruction",
        "planned_date": date.today().isoformat(), "contractor": "ООО Тест",
        "rationale": "Тестовый план",
    }, follow_redirects=False)
    assert response.status_code == 303

    db = SessionLocal()
    try:
        plan = db.query(DisposalPlan).filter(DisposalPlan.equipment_id == eq_id).first()
        assert plan and plan.status == "draft"
        assert plan.data_sanitization_required is True
        plan_id = plan.id
    finally:
        db.close()

    token = csrf_from(steward.get("/disposal"))
    assert steward.post(f"/disposal/{plan_id}/approve", data={"csrf": token},
                        follow_redirects=False).status_code == 303

    token = csrf_from(steward.get("/disposal"))
    blocked = steward.post(f"/disposal/{plan_id}/execute", data={"csrf": token},
                           follow_redirects=True)
    assert "Требуется подтвердить безопасное уничтожение" in blocked.text
    db = SessionLocal()
    try:
        assert db.get(DisposalPlan, plan_id).status == "approved"
    finally:
        db.close()

    token = csrf_from(steward.get("/disposal"))
    executed = steward.post(f"/disposal/{plan_id}/execute",
                            data={"csrf": token, "sanitized": "on"}, follow_redirects=False)
    assert executed.status_code == 303
    db = SessionLocal()
    try:
        plan = db.get(DisposalPlan, plan_id)
        assert plan.status == "executed"
        assert plan.equipment.status == "recycled"
    finally:
        db.close()


def test_owner_cannot_approve(owner):
    db = SessionLocal()
    try:
        plan = db.query(DisposalPlan).first()
        plan_id = plan.id if plan else 1
    finally:
        db.close()
    token = csrf_from(owner.get("/disposal"))
    response = owner.post(f"/disposal/{plan_id}/approve", data={"csrf": token})
    assert response.status_code == 403
