#!/usr/bin/env python3
"""Выгрузить фактические метрики для пояснительной записки (JSON + CSV)."""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.database import SessionLocal  # noqa: E402
from app.services.analytics import dashboard  # noqa: E402


def main() -> int:
    out_dir = ROOT / "reports"
    out_dir.mkdir(exist_ok=True)
    db = SessionLocal()
    try:
        data = dashboard(db)
    finally:
        db.close()
    (out_dir / "metrics.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    tox = data["toxicity"]
    rows = [
        ["Показатель", "Значение"],
        ["Единиц оборудования", data["equipment"]["total"]],
        ["К списанию", data["equipment"]["to_dispose"]],
        ["Средний возраст, лет", data["equipment"]["avg_age_years"]],
        ["Объём данных, ГБ", tox["volume_gb"]],
        ["Индекс токсичности", tox["toxicity_index"]],
        ["Индекс экологичности", tox["eco_index"]],
        ["Индекс экологичности, балл", tox["eco_index_100"]],
        ["Дубликаты, ГБ", tox["gb"]["duplicate"]],
        ["Тёмные данные, ГБ", tox["gb"]["dark"]],
        ["Просроченное хранение, ГБ", tox["gb"]["overdue"]],
        ["Потенциал освобождения, ГБ", data["potential_freed_gb"]],
        ["Экономия, ₽/год", data["potential_saving_rub_year"]],
        ["Стоимость хранения, ₽/год", tox["cost"]["storage_rub_year"]],
        ["Энергия, кВт·ч/год", tox["cost"]["energy_kwh_year"]],
        ["CO₂, кг/год", tox["cost"]["co2_kg_year"]],
    ]
    with (out_dir / "metrics.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        csv.writer(fh, delimiter=";").writerows(rows)
    print(f"Метрики: {out_dir / 'metrics.json'} и {out_dir / 'metrics.csv'}")
    print(f"Эко-индекс: {tox['eco_index_100']} / 100; объём: {tox['volume_gb']} ГБ; "
          f"потенциал: {data['potential_freed_gb']} ГБ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
