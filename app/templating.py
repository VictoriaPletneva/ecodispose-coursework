"""Jinja2: общий контекст, flash-сообщения и форматирование."""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Any

from fastapi import Request
from fastapi.templating import Jinja2Templates

from app.config import (DATA_TYPE_LABELS, METHOD_LABELS, PLAN_STATUS_LABELS,
                        ROLE_TITLES, STATUS_LABELS, TYPE_LABELS, USEFUL_LIFE_YEARS)
from app.security import ensure_csrf

TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATE_DIR))


def _fmt_date(value: Any, fmt: str = "%d.%m.%Y") -> str:
    if isinstance(value, (date, datetime)):
        return value.strftime(fmt)
    return "—" if value in (None, "") else str(value)


def _fmt_money(value: Any) -> str:
    try:
        return f"{float(value):,.2f}".replace(",", " ") + " ₽"
    except (TypeError, ValueError):
        return "—"


def _fmt_num(value: Any, digits: int = 1) -> str:
    try:
        return f"{float(value):,.{digits}f}".replace(",", " ")
    except (TypeError, ValueError):
        return "—"


templates.env.filters["date"] = _fmt_date
templates.env.filters["money"] = _fmt_money
templates.env.filters["num"] = _fmt_num
templates.env.globals.update(
    TYPE_LABELS=TYPE_LABELS,
    STATUS_LABELS=STATUS_LABELS,
    METHOD_LABELS=METHOD_LABELS,
    DATA_TYPE_LABELS=DATA_TYPE_LABELS,
    PLAN_STATUS_LABELS=PLAN_STATUS_LABELS,
    ROLE_TITLES=ROLE_TITLES,
    USEFUL_LIFE_YEARS=USEFUL_LIFE_YEARS,
)


def flash(request: Request, message: str, category: str = "info") -> None:
    request.session.setdefault("_flashes", []).append({"message": message, "category": category})


def _pop_flashes(request: Request) -> list[dict[str, str]]:
    return request.session.pop("_flashes", [])


def render(request: Request, name: str, context: dict[str, Any] | None = None,
           status_code: int = 200):
    ctx = dict(context or {})
    ctx.setdefault("user", None)
    ctx["csrf"] = ensure_csrf(request)
    ctx["flashes"] = _pop_flashes(request)
    return templates.TemplateResponse(request=request, name=name, context=ctx,
                                      status_code=status_code)
