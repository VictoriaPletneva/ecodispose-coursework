"""CRUD оборудования и объектов данных, поиск, сортировка, каскадное удаление."""
from __future__ import annotations

import uuid

from app.database import SessionLocal
from app.models import DataAsset, Equipment
from app.services.analytics import equipment_priority
from tests.conftest import csrf_from


def _equipment_payload(inv: str, name: str = "Тестовая станция") -> dict:
    return {
        "inv_number": inv, "name": name, "type": "pc", "manufacturer": "Test",
        "model": "Model-T", "serial_number": "SN-" + inv, "department_id": "",
        "owner_id": "", "commissioned_at": "2020-01-15", "warranty_end": "2023-01-15",
        "status": "in_use", "condition_score": "4", "criticality": "3",
        "power_w": "220", "weight_kg": "8.5", "purchase_cost": "90000",
        "residual_value": "12000", "repair_cost_last_year": "15000",
        "location": "Каб. 101", "last_inventory_at": "2026-01-10", "notes": "тест",
    }


def test_create_update_search_and_delete_equipment(steward):
    inv = "INV-T-" + uuid.uuid4().hex[:8].upper()
    token = csrf_from(steward.get("/equipment/new"))
    payload = _equipment_payload(inv)
    payload["csrf"] = token
    response = steward.post("/equipment/new", data=payload, follow_redirects=False)
    assert response.status_code == 303

    db = SessionLocal()
    try:
        eq = db.query(Equipment).filter(Equipment.inv_number == inv).first()
        assert eq is not None
        eq_id = eq.id
        assert eq.checksum and len(eq.checksum) == 64
    finally:
        db.close()

    detail = steward.get(f"/equipment/{eq_id}")
    assert detail.status_code == 200
    assert "Тестовая станция" in detail.text

    search = steward.get("/equipment", params={"q": inv, "sort": "age"})
    assert search.status_code == 200
    assert inv in search.text

    token = csrf_from(steward.get(f"/equipment/{eq_id}/edit"))
    payload["csrf"] = token
    payload["name"] = "Тестовая станция (обновлена)"
    payload["condition_score"] = "5"
    edited = steward.post(f"/equipment/{eq_id}/edit", data=payload, follow_redirects=False)
    assert edited.status_code == 303

    db = SessionLocal()
    try:
        eq = db.get(Equipment, eq_id)
        assert eq.name.endswith("(обновлена)")
        assert eq.condition_score == 5
        info = equipment_priority(eq, personal_data=True)
        assert info["recommended_method"] == "secure_destruction"
        assert info["data_sanitization_required"] is True
    finally:
        db.close()

    token = csrf_from(steward.get(f"/equipment/{eq_id}"))
    deleted = steward.post(f"/equipment/{eq_id}/delete", data={"csrf": token},
                           follow_redirects=False)
    assert deleted.status_code == 303
    db = SessionLocal()
    try:
        assert db.get(Equipment, eq_id) is None
    finally:
        db.close()


def test_duplicate_inventory_number_rejected(steward):
    inv = "INV-D-" + uuid.uuid4().hex[:8].upper()
    payload = _equipment_payload(inv)
    payload["csrf"] = csrf_from(steward.get("/equipment/new"))
    assert steward.post("/equipment/new", data=payload, follow_redirects=False).status_code == 303

    payload["csrf"] = csrf_from(steward.get("/equipment/new"))
    duplicate = steward.post("/equipment/new", data=payload, follow_redirects=True)
    assert duplicate.status_code == 200
    assert "уже существует" in duplicate.text


def test_data_asset_lifecycle_and_volume_flags(steward):
    inv = "INV-A-" + uuid.uuid4().hex[:8].upper()
    payload = _equipment_payload(inv, "Носитель для данных")
    payload["csrf"] = csrf_from(steward.get("/equipment/new"))
    assert steward.post("/equipment/new", data=payload, follow_redirects=False).status_code == 303

    db = SessionLocal()
    try:
        eq = db.query(Equipment).filter(Equipment.inv_number == inv).first()
        eq_id = eq.id
    finally:
        db.close()

    token = csrf_from(steward.get("/data/new"))
    asset_payload = {
        "csrf": token, "equipment_id": str(eq_id), "name": "Персональные данные клиентов",
        "data_type": "personal_data", "volume_gb": "42.5", "owner": "Иванов И.И.",
        "copies_count": "2", "created_at_date": "2020-05-01",
        "last_access_at": "2024-01-01", "retention_until": "2023-01-01",
        "quality_issues": "1", "status": "active", "checksum": "", "notes": "тест",
    }
    created = steward.post("/data/new", data=asset_payload, follow_redirects=False)
    assert created.status_code == 303

    db = SessionLocal()
    try:
        asset = db.query(DataAsset).filter(DataAsset.name == "Персональные данные клиентов").first()
        assert asset is not None
        asset_id = asset.id
        assert asset.checksum
    finally:
        db.close()

    listing = steward.get("/data", params={"q": "Персональные", "duplicates": "1"})
    assert listing.status_code == 200

    token = csrf_from(steward.get("/data"))
    archived = steward.post(f"/data/{asset_id}/status",
                            data={"csrf": token, "action": "archive"}, follow_redirects=False)
    assert archived.status_code == 303
    db = SessionLocal()
    try:
        assert db.get(DataAsset, asset_id).status == "archived"
    finally:
        db.close()

    token = csrf_from(steward.get("/data"))
    deleted = steward.post(f"/data/{asset_id}/status",
                           data={"csrf": token, "action": "delete"}, follow_redirects=False)
    assert deleted.status_code == 303
    db = SessionLocal()
    try:
        assert db.get(DataAsset, asset_id).status == "deleted"
    finally:
        db.close()

    token = csrf_from(steward.get("/data"))
    purged = steward.post(f"/data/{asset_id}/purge",
                          data={"csrf": token, "confirm": "yes"}, follow_redirects=False)
    assert purged.status_code == 303
    db = SessionLocal()
    try:
        assert db.get(DataAsset, asset_id) is None
    finally:
        db.close()
