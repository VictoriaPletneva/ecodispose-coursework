"""Аутентификация, сессии и хеширование паролей."""
from __future__ import annotations

from app.security import hash_password, verify_password
from tests.conftest import csrf_from


def test_anonymous_redirected_to_login(client):
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/login"


def test_password_hash_is_salted_and_verifiable():
    first = hash_password("secret123")
    second = hash_password("secret123")
    assert first != second, "одинаковые пароли должны иметь разные соли"
    assert first.startswith("scrypt$")
    assert verify_password("secret123", first)
    assert not verify_password("wrong", first)


def test_wrong_password_does_not_log_in(client):
    token = csrf_from(client.get("/login"))
    response = client.post("/login", data={"username": "admin", "password": "bad",
                                           "csrf": token}, follow_redirects=True)
    assert response.status_code == 200
    assert "Неверный логин или пароль" in response.text
    protected = client.get("/", follow_redirects=False)
    assert protected.status_code == 303


def test_successful_login_and_logout(client):
    token = csrf_from(client.get("/login"))
    response = client.post("/login", data={"username": "admin", "password": "admin123",
                                           "csrf": token}, follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/"
    dashboard = client.get("/")
    assert dashboard.status_code == 200
    assert "Экологический профиль" in dashboard.text
    client.get("/logout", follow_redirects=False)
    assert client.get("/", follow_redirects=False).status_code == 303


def test_login_requires_csrf(client):
    response = client.post("/login", data={"username": "admin", "password": "admin123",
                                           "csrf": "wrong"}, follow_redirects=False)
    assert response.status_code == 400
