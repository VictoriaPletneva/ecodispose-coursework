"""Настройки приложения «EcoDispose»."""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
# Каталог данных можно переопределить для тестов и развёртывания.
DATA_DIR = Path(os.getenv("ECODISPOSE_DATA_DIR", BASE_DIR / "data"))
BACKUP_DIR = DATA_DIR / "backups"
UPLOAD_DIR = DATA_DIR / "uploads"
REPORTS_DIR = BASE_DIR / "reports"
DB_PATH = Path(os.getenv("ECODISPOSE_DB", DATA_DIR / "app.db"))
AUDIT_PATH = Path(os.getenv("ECODISPOSE_AUDIT", DATA_DIR / "audit.json"))
DB_URL = f"sqlite:///{DB_PATH}"

SECRET_KEY = os.getenv(
    "ECODISPOSE_SECRET",
    "dev-only-change-me-please-set-ECODISPOSE_SECRET-in-production",
)
SESSION_COOKIE = "ecodispose_session"

ROLES = ["admin", "owner", "steward", "storage_admin", "auditor"]
ROLE_TITLES = {
    "admin": "Администратор",
    "owner": "Владелец данных",
    "steward": "Дата-стюард",
    "storage_admin": "Администратор хранилища",
    "auditor": "Аудитор",
}

# Параметры по умолчанию. Их можно менять на странице «Настройки».
DEFAULT_SETTINGS = {
    "dark_days": "180",
    "retention_days": "1095",
    "storage_cost_per_gb_month": "2.50",
    "kwh_per_gb_year": "0.012",
    "electricity_tariff_rub_kwh": "5.50",
    "co2_kg_per_kwh": "0.45",
    "volume_quota_gb": "6000",
    "weight_volume": "0.20",
    "weight_redundancy": "0.30",
    "weight_freshness": "0.25",
    "weight_quality": "0.25",
    "transport_cost_rub": "1500",
    "recycle_cost_rub_kg": "45",
    "disposal_cost_rub_kg": "30",
    "material_revenue_rub_kg": "120",
    "co2_avoided_kg_kg": "4.0",
}

TYPE_LABELS = {
    "server": "Сервер",
    "pc": "ПК",
    "laptop": "Ноутбук",
    "printer": "Принтер/МФУ",
    "network": "Сетевое оборудование",
    "storage": "Система хранения",
    "monitor": "Монитор",
    "other": "Прочее",
}

STATUS_LABELS = {
    "in_use": "В работе",
    "repair": "В ремонте",
    "reserve": "В резерве",
    "to_dispose": "К списанию",
    "disposed": "Утилизировано",
    "recycled": "Переработано",
}

METHOD_LABELS = {
    "reuse": "Повторное использование",
    "refurbish": "Восстановление",
    "resale": "Продажа",
    "recycle": "Переработка",
    "secure_destruction": "Безопасное уничтожение",
}

PLAN_STATUS_LABELS = {
    "draft": "Черновик",
    "approved": "Утверждён",
    "executed": "Выполнен",
    "cancelled": "Отменён",
}

DATA_TYPE_LABELS = {
    "database": "База данных",
    "files": "Файлы",
    "backup": "Резервная копия",
    "logs": "Журналы",
    "personal_data": "Персональные данные",
    "other": "Прочее",
}

USEFUL_LIFE_YEARS = {
    "server": 5,
    "pc": 5,
    "laptop": 4,
    "printer": 6,
    "network": 7,
    "storage": 5,
    "monitor": 7,
    "other": 5,
}
