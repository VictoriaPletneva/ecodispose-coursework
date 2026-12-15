#!/usr/bin/env python3
"""Генерация диаграмм и графиков для пояснительной записки."""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

from app.database import SessionLocal  # noqa: E402
from app.services.analytics import dashboard  # noqa: E402
from app.services.audit import metric_history  # noqa: E402

OUT = ROOT / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

GREEN = "#1f5c45"
GREEN2 = "#2f7d5e"
LIME = "#a9c96f"
AMBER = "#c98a24"
RED = "#ad443c"
BLUE = "#3d6c88"
PURPLE = "#8b6fa8"
MUTED = "#68756d"
GRID = "#e6e0d2"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 10,
    "axes.edgecolor": "#c9c3b4",
    "axes.labelcolor": "#33423a",
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "axes.titleweight": "bold",
    "figure.dpi": 160,
})


def save(fig, name: str) -> None:
    fig.tight_layout()
    fig.savefig(OUT / name, dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("figure:", name)


def components_chart(tox: dict) -> None:
    names = ["Объём", "Избыточность", "Актуальность", "Качество"]
    keys = ["volume", "redundancy", "freshness", "quality"]
    colors = [BLUE, AMBER, PURPLE, RED]
    values = [tox["components"][k] * 100 for k in keys]
    weights = [tox["weights"][k] * 100 for k in keys]
    fig, ax = plt.subplots(figsize=(8.2, 3.6))
    bars = ax.barh(names[::-1], values[::-1], color=colors[::-1], height=.58)
    for bar, value, weight in zip(bars, values[::-1], weights[::-1]):
        ax.text(value + 1.5, bar.get_y() + bar.get_height() / 2,
                f"{value:.1f}%  (вес {weight:.0f}%)", va="center", fontsize=9, color="#33423a")
    ax.set_xlim(0, 118)
    ax.set_xlabel("Нормализованное значение группы, %")
    ax.set_title("Структура токсичности данных")
    ax.grid(axis="x", color=GRID, linewidth=.8)
    ax.set_axisbelow(True)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    save(fig, "chart_components.png")


def history_chart() -> None:
    rows = metric_history(30)
    if not rows:
        return
    labels = [r.get("timestamp", "")[5:10] for r in rows]
    eco = [r.get("eco_index", 0) * 100 for r in rows]
    tox = [r.get("toxicity_index", 0) * 100 for r in rows]
    fig, ax = plt.subplots(figsize=(8.2, 3.4))
    ax.plot(labels, eco, marker="o", ms=3, color=GREEN2, linewidth=2, label="Индекс экологичности")
    ax.plot(labels, tox, marker="o", ms=3, color=RED, linewidth=2, label="Индекс токсичности")
    ax.set_ylim(0, 100)
    ax.set_ylabel("Значение, %")
    ax.set_title("Динамика интегральных индексов")
    ax.grid(color=GRID, linewidth=.8)
    ax.legend(frameon=False, loc="best")
    ax.tick_params(axis="x", rotation=35)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    save(fig, "chart_history.png")


def types_chart(tox: dict) -> None:
    data = tox["by_type"]
    labels = list(data)
    values = [data[k] for k in labels]
    colors = [BLUE, GREEN2, MUTED, AMBER, PURPLE, RED][:len(labels)]
    fig, ax = plt.subplots(figsize=(8.2, 3.4))
    bars = ax.bar(labels, values, color=colors, width=.6)
    for bar, v in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, v + max(values) * .02,
                f"{v:.0f}", ha="center", fontsize=9, color="#33423a")
    ax.set_ylabel("Объём, ГБ")
    ax.set_title("Объём данных по типам")
    ax.grid(axis="y", color=GRID, linewidth=.8)
    ax.set_axisbelow(True)
    ax.tick_params(axis="x", rotation=15)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    save(fig, "chart_types.png")


def status_chart(eq: dict) -> None:
    data = eq["by_status"]
    labels = list(data)
    values = [data[k] for k in labels]
    colors = [GREEN2, AMBER, BLUE, RED, MUTED, LIME]
    fig, ax = plt.subplots(figsize=(6.6, 3.4))
    wedges, _ = ax.pie(values, colors=colors[:len(values)], startangle=90,
                       wedgeprops={"width": .42, "edgecolor": "white"})
    ax.text(0, 0, str(sum(values)), ha="center", va="center", fontsize=18, fontweight="bold")
    ax.text(0, -.14, "единиц", ha="center", va="center", fontsize=8, color=MUTED)
    ax.legend(wedges, [f"{l} — {v}" for l, v in zip(labels, values)],
              loc="center left", bbox_to_anchor=(1.02, .5), frameon=False, fontsize=9)
    ax.set_title("Статусы парка оборудования")
    save(fig, "chart_status.png")


def candidates_chart(eq: dict) -> None:
    rows = eq["candidates"][:12]
    if not rows:
        return
    labels = [r["inv_number"] for r in rows][::-1]
    values = [r["priority"] * 100 for r in rows][::-1]
    color_map = {"reuse": GREEN2, "refurbish": LIME, "resale": BLUE,
                 "recycle": AMBER, "secure_destruction": RED}
    colors = [color_map.get(r["method"], MUTED) for r in rows][::-1]
    fig, ax = plt.subplots(figsize=(8.2, 4.0))
    bars = ax.barh(labels, values, color=colors, height=.62)
    for bar, v in zip(bars, values):
        ax.text(v + 1, bar.get_y() + bar.get_height() / 2, f"{v:.0f}", va="center", fontsize=8)
    ax.set_xlim(0, 100)
    ax.set_xlabel("Приоритет списания, баллов")
    ax.set_title("Кандидаты на утилизацию и рекомендуемые способы")
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in color_map.values()]
    ax.legend(handles, ["повторное использование", "восстановление", "продажа",
                        "переработка", "безопасное уничтожение"],
              frameon=False, fontsize=8, loc="lower right")
    ax.grid(axis="x", color=GRID, linewidth=.8)
    ax.set_axisbelow(True)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    save(fig, "chart_candidates.png")


def methods_chart(eq: dict) -> None:
    counts = Counter(r["method_label"] for r in eq["candidates"])
    if not counts:
        return
    fig, ax = plt.subplots(figsize=(6.8, 3.2))
    bars = ax.bar(list(counts), list(counts.values()), color=[GREEN2, LIME, BLUE, AMBER, RED][:len(counts)], width=.55)
    for bar, v in zip(bars, counts.values()):
        ax.text(bar.get_x() + bar.get_width() / 2, v + .1, str(v), ha="center", fontsize=9)
    ax.set_ylabel("Количество единиц")
    ax.set_title("Распределение рекомендуемых способов")
    ax.grid(axis="y", color=GRID, linewidth=.8)
    ax.set_axisbelow(True)
    ax.tick_params(axis="x", rotation=15)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    save(fig, "chart_methods.png")


def effect_chart(d: dict) -> None:
    tox = d["toxicity"]
    labels = ["Дубликаты", "Тёмные данные", "Просроченное\nхранение", "Уникальный\nпотенциал"]
    values = [tox["gb"]["duplicate"], tox["gb"]["dark"], tox["gb"]["overdue"],
              tox["potential"]["freed_gb"]]
    colors = [AMBER, PURPLE, RED, GREEN]
    fig, ax = plt.subplots(figsize=(7.4, 3.4))
    bars = ax.bar(labels, values, color=colors, width=.58)
    for bar, v in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, v + max(values) * .025,
                f"{v:.0f} ГБ", ha="center", fontsize=9)
    ax.set_ylabel("ГБ")
    ax.set_title("Потенциал освобождения хранилища")
    ax.grid(axis="y", color=GRID, linewidth=.8)
    ax.set_axisbelow(True)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    save(fig, "chart_effect.png")


def main() -> int:
    db = SessionLocal()
    try:
        data = dashboard(db)
    finally:
        db.close()
    tox, eq = data["toxicity"], data["equipment"]
    components_chart(tox)
    history_chart()
    types_chart(tox)
    status_chart(eq)
    candidates_chart(eq)
    methods_chart(eq)
    effect_chart(data)
    (OUT / "metrics_snapshot.json").write_text(
        json.dumps({"toxicity": tox, "equipment": {k: v for k, v in eq.items() if k != "candidates"},
                    "potential": {"freed_gb": data["potential_freed_gb"],
                                  "saving_rub_year": data["potential_saving_rub_year"]}},
                   ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
