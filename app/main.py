"""Точка входа FastAPI-приложения «EcoDispose».

Запуск:  python -m uvicorn app.main:app --reload
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.config import SECRET_KEY, SESSION_COOKIE
from app.database import SessionLocal, init_db
from app.routers import (admin, auth, backups, dashboard, data_assets, equipment,
                         imports, plans, reports)
from app.security import get_current_user
from app.services.seed import seed_if_empty
from app.templating import render

BASE_DIR = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    db = SessionLocal()
    try:
        seed_if_empty(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="EcoDispose — планирование утилизации вычислительного оборудования",
    description="Учебный проект по дисциплине «Экология данных»",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    SessionMiddleware,
    secret_key=SECRET_KEY,
    session_cookie=SESSION_COOKIE,
    max_age=60 * 60 * 8,
    same_site="lax",
    https_only=False,
)

app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

for module in (auth, dashboard, equipment, data_assets, plans, imports,
               reports, admin, backups):
    app.include_router(module.router)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    # require_user поднимает 303 с заголовком Location — превращаем в редирект.
    if exc.status_code in (301, 302, 303, 307, 308) and exc.headers:
        location = exc.headers.get("Location") or exc.headers.get("location")
        if location:
            return RedirectResponse(location, status_code=exc.status_code)
    db = SessionLocal()
    try:
        user = get_current_user(request, db)
    finally:
        db.close()
    title = {400: "Некорректный запрос", 403: "Доступ запрещён",
             404: "Страница не найдена"}.get(exc.status_code, "Ошибка")
    return render(request, "error.html", {
        "user": user, "code": exc.status_code, "title": title,
        "message": exc.detail if isinstance(exc.detail, str) else title,
    }, status_code=exc.status_code)


@app.exception_handler(500)
async def server_error_handler(request: Request, exc: Exception):
    db = SessionLocal()
    try:
        user = get_current_user(request, db)
    finally:
        db.close()
    return render(request, "error.html", {
        "user": user, "code": 500, "title": "Внутренняя ошибка",
        "message": "Непредвиденная ошибка. Попробуйте повторить действие позже.",
    }, status_code=500)
