"""Импорт CSV: успешные строки, ошибки и шаблоны."""
from __future__ import annotations

import uuid

from app.database import SessionLocal
from app.models import Equipment
from tests.conftest import csrf_from


def test_equipment_csv_import(steward):
    inv = "INV-IMP-" + uuid.uuid4().hex[:6].upper()
    content = (
        "inv_number;name;type;manufacturer;model;serial_number;department;owner;"
        "commissioned_at;status;condition_score;criticality;power_w;weight_kg;"
        "purchase_cost;residual_value\n"
        f"{inv};Импортированный ПК;pc;HP;ProDesk;SN-IMP;ИТ-департамент;;"
        "2021-02-01;in_use;3;3;180;7.2;65000;9000\n"
        ";Плохая строка;pc;;;;;;;;;;;;\n"
    ).encode("utf-8")
    token = csrf_from(steward.get("/import"))
    response = steward.post("/import/equipment",
                            data={"csrf": token},
                            files={"upload": ("inventory.csv", content, "text/csv")})
    assert response.status_code == 200
    assert "создано 1" in response.text
    assert "ошибок 1" in response.text
    db = SessionLocal()
    try:
        eq = db.query(Equipment).filter(Equipment.inv_number == inv).first()
        assert eq is not None
        assert eq.name == "Импортированный ПК"
        assert eq.department and eq.department.name == "ИТ-департамент"
    finally:
        db.close()


def test_import_rejects_unknown_extension(steward):
    token = csrf_from(steward.get("/import"))
    response = steward.post("/import/equipment", data={"csrf": token},
                            files={"upload": ("bad.txt", b"hello", "text/plain")})
    assert response.status_code == 200
    assert "Допустимы только файлы CSV и JSON" in response.text


def test_sample_templates_available(admin):
    for kind, marker in (("equipment.csv", "inv_number"), ("data.csv", "equipment_inv")):
        response = admin.get(f"/import/sample/{kind}")
        assert response.status_code == 200
        assert marker in response.text
        assert "attachment" in response.headers["content-disposition"]
