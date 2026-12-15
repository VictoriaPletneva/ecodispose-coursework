"""Общая конфигурация тестов: отдельная временная база и документное хранилище."""
from __future__ import annotations

import os
import re
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Переменные окружения должны быть выставлены до импорта app.config.
_TMP = Path(tempfile.mkdtemp(prefix="ecodispose_tests_"))
os.environ["ECODISPOSE_DATA_DIR"] = str(_TMP)
os.environ["ECODISPOSE_DB"] = str(_TMP / "test.db")
os.environ["ECODISPOSE_AUDIT"] = str(_TMP / "audit.json")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

CSRF_RE = re.compile(r'name="csrf" value="([^"]+)"')


def csrf_from(response) -> str:
    match = CSRF_RE.search(response.text)
    assert match, "CSRF-токен не найден на странице"
    return match.group(1)


@pytest.fixture(scope="session", autouse=True)
def initialized_database():
    from app.database import SessionLocal, init_db
    from app.services.seed import seed_if_empty

    init_db()
    db = SessionLocal()
    try:
        seed_if_empty(db)
    finally:
        db.close()


@pytest.fixture()
def client():
    with TestClient(app) as test_client:
        yield test_client


def login(client: TestClient, username: str, password: str) -> None:
    token = csrf_from(client.get("/login"))
    response = client.post("/login", data={"username": username, "password": password,
                                           "csrf": token}, follow_redirects=False)
    assert response.status_code == 303


@pytest.fixture()
def admin(client):
    login(client, "admin", "admin123")
    return client


@pytest.fixture()
def steward(client):
    login(client, "steward", "steward123")
    return client


@pytest.fixture()
def owner(client):
    login(client, "owner", "owner123")
    return client


@pytest.fixture()
def auditor(client):
    login(client, "auditor", "auditor123")
    return client


@pytest.fixture()
def storage(client):
    login(client, "storage", "storage123")
    return client
