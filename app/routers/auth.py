"""Вход и выход. Пароли проверяются по scrypt-хешу с солью."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.security import get_current_user, login_session, logout_session, verify_password, verify_csrf
from app.services.audit import log_event
from app.templating import flash, render

router = APIRouter()


@router.get("/login")
def login_page(request: Request, db: Session = Depends(get_db)):
    if get_current_user(request, db):
        return RedirectResponse("/", status_code=303)
    return render(request, "login.html", {"user": None})


@router.post("/login")
def login(request: Request, username: str = Form(...), password: str = Form(...),
          csrf: str = Form(""), db: Session = Depends(get_db)):
    verify_csrf(request, csrf)
    user = db.query(User).filter(User.username == username.strip()).first()
    if not user or not user.is_active or not verify_password(password, user.password_hash):
        flash(request, "Неверный логин или пароль.", "error")
        return RedirectResponse("/login", status_code=303)
    login_session(request, user)
    log_event(user, "login", "user", user.id, "успешный вход")
    return RedirectResponse("/", status_code=303)


@router.get("/logout")
def logout(request: Request):
    logout_session(request)
    return RedirectResponse("/login", status_code=303)
