# ПРИЛОЖЕНИЕ А. КЛЮЧЕВЫЕ ФРАГМЕНТЫ ИСХОДНОГО КОДА

В приложении приведены сокращённые фрагменты исходного кода, иллюстрирующие ключевые алгоритмы и механизмы безопасности. Полный исходный код размещён в Git-репозитории проекта и в каталоге `app`; история коммитов отражает этапы разработки.

## А.1. Параметры расчёта и роли

```python
ROLES = ["admin", "owner", "steward", "storage_admin", "auditor"]
ROLE_TITLES = {
    "admin": "Администратор",
    "owner": "Владелец данных",
    "steward": "Дата-стюард",
    "storage_admin": "Администратор хранилища",
    "auditor": "Аудитор",
}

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
}
```

## А.2. Хеширование паролей, сессия и CSRF

```python
def hash_password(password: str) -> str:
    if not password or len(password) < 6:
        raise ValueError("Пароль должен быть не короче 6 символов")
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt,
                            n=2**14, r=8, p=1, dklen=32)
    return "scrypt${}${}${}${}${}".format(
        2**14, 8, 1,
        base64.b64encode(salt).decode(),
        base64.b64encode(digest).decode(),
    )

def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt_b64, hash_b64 = stored.split("$")
        if algo != "scrypt":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(hash_b64)
        actual = hashlib.scrypt(password.encode("utf-8"), salt=salt,
                                n=int(n), r=int(r), p=int(p),
                                dklen=len(expected))
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False

def verify_csrf(request: Request, token: str | None) -> None:
    expected = request.session.get("csrf")
    if not expected or not token or not hmac.compare_digest(expected, token):
        raise HTTPException(400, "CSRF-токен неверен. Обновите страницу.")
```

## А.3. Расчёт токсичности и приоритета списания

```python
def data_toxicity(db: Session, settings: dict[str, float] | None = None) -> dict:
    settings = settings or get_settings(db)
    today = date.today()
    assets = db.query(DataAsset).filter(DataAsset.status != "deleted").all()
    total_gb = sum(max(0.0, a.volume_gb or 0.0) for a in assets)

    by_checksum = defaultdict(list)
    for a in assets:
        if a.checksum:
            by_checksum[a.checksum].append(a)
    duplicate_gb, duplicate_extra_ids = 0.0, set()
    for group in by_checksum.values():
        if len(group) > 1:
            ordered = sorted(group, key=lambda x: x.volume_gb or 0.0, reverse=True)
            duplicate_extra_ids.update(x.id for x in ordered[1:])
            duplicate_gb += sum(x.volume_gb or 0.0 for x in ordered[1:])

    backup_gb = sum(a.volume_gb or 0.0 for a in assets if a.is_backup)
    derived_gb = sum(a.volume_gb or 0.0 for a in assets if a.is_derived)
    redundancy_gb = min(total_gb, duplicate_gb + backup_gb + derived_gb)

    dark_days = int(settings.get("dark_days", 180))
    dark = [a for a in assets if not a.last_access_at
            or (today - a.last_access_at).days > dark_days]
    overdue = [a for a in assets if a.retention_until and a.retention_until < today]

    quota = max(1.0, settings.get("volume_quota_gb", 6000))
    volume_score = min(1.0, total_gb / quota)
    redundancy_score = redundancy_gb / total_gb if total_gb else 0.0
    freshness_score = (sum(a.volume_gb or 0.0 for a in dark)
                       + sum(a.volume_gb or 0.0 for a in overdue)) / total_gb
    quality_score = len([a for a in assets if a.quality_issues]) / len(assets)

    weights = normalize({
        "volume": settings["weight_volume"],
        "redundancy": settings["weight_redundancy"],
        "freshness": settings["weight_freshness"],
        "quality": settings["weight_quality"],
    })
    toxicity = sum(w * score for w, score in zip(weights.values(), (
        volume_score, redundancy_score, freshness_score, quality_score)))
    return {"toxicity_index": round(toxicity, 4),
            "eco_index": round(1 - toxicity, 4), ...}


def equipment_priority(eq: Equipment, personal_data: bool = False) -> dict:
    useful = USEFUL_LIFE_YEARS.get(eq.type, 5)
    age = (date.today() - eq.commissioned_at).days / 365.25
    age_ratio = min(1.0, age / useful)
    condition = min(1.0, max(0.0, (eq.condition_score or 3) / 5.0))
    repair_ratio = min(1.0, (eq.repair_cost_last_year or 0) / (eq.purchase_cost or 1))
    energy_ratio = min(1.0, (eq.power_w or 0) / 800.0)
    criticality = min(1.0, max(0.0, (5 - (eq.criticality or 3)) / 4.0))
    priority = (0.35 * age_ratio + 0.20 * condition + 0.20 * repair_ratio
                + 0.15 * energy_ratio + 0.10 * criticality)
    if personal_data and (eq.condition_score or 3) >= 4:
        method = "secure_destruction"
    elif (eq.condition_score or 3) <= 2 and age_ratio < 0.7:
        method = "reuse"
    elif (eq.condition_score or 3) <= 3 and age_ratio < 0.9:
        method = "refurbish"
    elif (eq.residual_value or 0) > 0.15 * (eq.purchase_cost or 1):
        method = "resale"
    else:
        method = "recycle"
    return {"priority": round(priority, 4), "recommended_method": method, ...}
```
