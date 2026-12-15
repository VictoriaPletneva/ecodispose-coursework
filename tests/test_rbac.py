"""Ролевая модель: запреты и разрешения."""
from __future__ import annotations

from tests.conftest import csrf_from


def test_owner_cannot_open_user_management(owner):
    assert owner.get("/users").status_code == 403


def test_owner_cannot_open_backups(owner):
    assert owner.get("/backups").status_code == 403


def test_owner_cannot_open_audit(owner):
    assert owner.get("/audit").status_code == 403


def test_owner_can_view_settings_but_not_save(owner):
    assert owner.get("/settings").status_code == 200
    token = csrf_from(owner.get("/settings"))
    response = owner.post("/settings", data={"csrf": token, "dark_days": "90"})
    assert response.status_code == 403


def test_auditor_can_read_audit_but_not_create_equipment(auditor):
    assert auditor.get("/audit").status_code == 200
    assert auditor.get("/equipment/new").status_code == 403


def test_steward_can_open_equipment_form_and_backups(steward):
    assert steward.get("/equipment/new").status_code == 200
    assert steward.get("/backups").status_code == 200


def test_storage_admin_can_open_backups_but_not_users(storage):
    assert storage.get("/backups").status_code == 200
    assert storage.get("/users").status_code == 403


def test_admin_can_open_everything(admin):
    for path in ("/", "/equipment", "/data", "/disposal", "/audit", "/backups",
                 "/users", "/settings", "/reports", "/import", "/about"):
        assert admin.get(path).status_code == 200, path
