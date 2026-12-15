"""Главный дашборд: индекс экологичности, графики и рекомендации."""
from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.security import require_user
from app.services.analytics import dashboard
from app.services.audit import metric_history, save_metric_snapshot
from app.templating import render

router = APIRouter()


@router.get("/")
def index(request: Request, user: User = Depends(require_user), db: Session = Depends(get_db)):
    data = dashboard(db)
    history = metric_history(30)
    # Один снимок в сутки — для графика динамики.
    if not history or history[-1].get("timestamp", "")[:10] != date.today().isoformat():
        save_metric_snapshot({
            "toxicity_index": data["toxicity"]["toxicity_index"],
            "eco_index": data["toxicity"]["eco_index"],
            "volume_gb": data["toxicity"]["volume_gb"],
            "dark_gb": data["toxicity"]["gb"]["dark"],
            "duplicate_gb": data["toxicity"]["gb"]["duplicate"],
        })
        history = metric_history(30)
    return render(request, "dashboard.html", {
        "user": user,
        "d": data,
        "tox": data["toxicity"],
        "eq": data["equipment"],
        "history": history,
        "history_json": [{"t": h.get("timestamp", "")[:10], "eco": h.get("eco_index", 0),
                          "tox": h.get("toxicity_index", 0)} for h in history],
        "components_json": data["toxicity"]["components"],
        "weights_json": data["toxicity"]["weights"],
        "status_json": data["equipment"]["by_status"],
        "type_json": data["equipment"]["by_type"],
        "candidates_json": data["equipment"]["candidates"][:10],
        "users_count": db.query(User).count(),
        "now": datetime.now(),
    })
