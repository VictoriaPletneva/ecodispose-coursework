#!/usr/bin/env python3
"""Схемы для пояснительной записки: архитектура, ER-модель, алгоритм, жизненный цикл."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

GREEN = "#1f5c45"
GREEN2 = "#2f7d5e"
LIME = "#a9c96f"
AMBER = "#c98a24"
RED = "#ad443c"
BLUE = "#3d6c88"
PURPLE = "#8b6fa8"
INK = "#17241f"
MUTED = "#68756d"
LINE = "#ded8c8"
PAPER = "#fffdf7"
BG = "#f6f3e9"

DEFS = f"""
<defs>
  <filter id="shadow" x="-20%" y="-20%" width="140%" height="140%">
    <feDropShadow dx="0" dy="3" stdDeviation="4" flood-color="#17241f" flood-opacity="0.10"/>
  </filter>
  <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
    <path d="M 0 0 L 10 5 L 0 10 z" fill="{MUTED}"/>
  </marker>
  <style>
    text {{ font-family: 'DejaVu Sans', sans-serif; fill: {INK}; }}
    .title {{ font-size: 17px; font-weight: bold; }}
    .small {{ font-size: 12.5px; fill: #46544c; }}
    .tiny {{ font-size: 11px; fill: {MUTED}; }}
    .layer {{ font-size: 12px; font-weight: bold; fill: {MUTED}; letter-spacing: 1.4px; }}
  </style>
</defs>"""


def box(x, y, w, h, title, lines, color=GREEN2, fill=PAPER, title_size=17):
    out = [f'<g filter="url(#shadow)">',
           f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="{fill}" stroke="{LINE}"/>',
           f'<rect x="{x}" y="{y}" width="{w}" height="6" rx="3" fill="{color}"/>',
           f'<text x="{x + 18}" y="{y + 34}" class="title" style="font-size:{title_size}px">{title}</text>']
    yy = y + 58
    for line in lines:
        out.append(f'<text x="{x + 18}" y="{yy}" class="small">{line}</text>')
        yy += 21
    out.append("</g>")
    return "".join(out)


def arrow(x1, y1, x2, y2, label="", dashed=False):
    dash = ' stroke-dasharray="7 5"' if dashed else ""
    out = [f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{MUTED}" stroke-width="2"{dash} marker-end="url(#arrow)"/>']
    if label:
        out.append(f'<text x="{(x1 + x2) / 2 + 8}" y="{(y1 + y2) / 2 - 7}" class="tiny">{label}</text>')
    return "".join(out)


def svg(width, height, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}">{DEFS}'
            f'<rect width="{width}" height="{height}" fill="{BG}"/>' + body + "</svg>")


def architecture() -> str:
    parts = []
    parts.append(f'<text x="50" y="48" style="font-size:25px;font-weight:bold">Архитектура EcoDispose</text>')
    parts.append(f'<text x="50" y="74" class="small">Потоки запросов, бизнес-логики и хранения данных</text>')

    parts.append(f'<text x="50" y="122" class="layer">ПОЛЬЗОВАТЕЛИ</text>')
    roles = [("Владелец данных", GREEN2), ("Дата-стюард", AMBER), ("Администратор хранилища", BLUE),
             ("Аудитор", PURPLE), ("Администратор", RED)]
    x = 50
    for name, color in roles:
        parts.append(box(x, 138, 270, 78, name, ["роль и набор прав"], color, title_size=14))
        x += 288

    parts.append(arrow(800, 220, 800, 258, "HTTP · HTML"))
    parts.append(f'<text x="50" y="296" class="layer">ВЕБ-СЛОЙ</text>')
    parts.append(box(50, 312, 420, 150, "FastAPI + Uvicorn", [
        "маршрутизация и зависимости",
        "Jinja2-шаблоны · формы и таблицы",
        "обработчики 400 / 403 / 404 / 500",
    ], GREEN))
    parts.append(box(492, 312, 420, 150, "Сессии и защита", [
        "подписанная cookie (itsdangerous)",
        "CSRF-токен в сессии и формах",
        "RBAC: require_roles(...)",
    ], RED))
    parts.append(box(934, 312, 616, 150, "Представление", [
        "адаптивная вёрстка и печатные стили",
        "canvas-графики без внешних CDN",
        "CSV-выгрузки для Excel",
    ], BLUE))

    parts.append(arrow(260, 466, 260, 506, "вызов сервисов"))
    parts.append(arrow(700, 466, 700, 506))
    parts.append(arrow(1240, 466, 1240, 506))
    parts.append(f'<text x="50" y="546" class="layer">БИЗНЕС-ЛОГИКА</text>')
    services = [
        ("Аналитика", ["токсичность T и E", "приоритет списания", "сметы и CO₂"], PURPLE),
        ("Инвентаризация", ["CSV / JSON импорт", "скан каталога", "SHA-256"], GREEN2),
        ("Утилизация", ["кандидаты", "согласование", "исполнение"], AMBER),
        ("Аудит", ["TinyDB events", "история метрик", "манифесты копий"], BLUE),
        ("Резервирование", ["полная копия", "инкремент", "восстановление"], RED),
        ("Отчёты", ["сводка метрик", "CSV-экспорт", "графики"], GREEN),
    ]
    x = 50
    for title, lines, color in services:
        parts.append(box(x, 562, 242, 150, title, lines, color, title_size=15))
        x += 258

    parts.append(arrow(460, 716, 460, 756, "SQLAlchemy ORM"))
    parts.append(arrow(1060, 716, 1060, 756, "JSON / файлы"))
    parts.append(f'<text x="50" y="796" class="layer">ХРАНЕНИЕ</text>')
    parts.append(box(50, 812, 560, 155, "SQLite · data/app.db", [
        "users · departments · equipment",
        "data_assets · disposal_plans · settings",
        "транзакции, внешние ключи, каскады",
    ], BLUE))
    parts.append(box(640, 812, 420, 155, "TinyDB · data/audit.json", [
        "events — журнал действий",
        "backups — реестр копий",
        "metrics — снимки индексов",
    ], PURPLE))
    parts.append(box(1090, 812, 460, 155, "Файловая система", [
        "data/backups — full / restored",
        "data/uploads — источники",
        "reports — CSV и метрики",
    ], AMBER))
    return svg(1600, 1000, "".join(parts))


def er() -> str:
    parts = [f'<text x="50" y="48" style="font-size:25px;font-weight:bold">Логическая модель данных</text>',
             f'<text x="50" y="74" class="small">Сущности, ключи и связи (1 : N)</text>']
    parts.append(box(50, 120, 360, 238, "User", [
        "PK id", "username · unique", "full_name", "password_hash (scrypt)",
        "role · is_active", "created_at",
    ], GREEN))
    parts.append(box(50, 410, 360, 210, "Department", [
        "PK id", "name · unique", "location", "1 : N → Equipment",
    ], BLUE))
    parts.append(box(560, 120, 440, 320, "Equipment", [
        "PK id", "inv_number · unique", "name · type · manufacturer · model",
        "FK department_id → Department", "FK owner_id → User",
        "commissioned_at · warranty_end", "status · condition_score · criticality",
        "power_w · weight_kg · purchase_cost", "residual_value · repair_cost_last_year",
        "checksum SHA-256",
    ], AMBER))
    parts.append(box(1140, 120, 410, 320, "DataAsset", [
        "PK id", "FK equipment_id → Equipment", "name · data_type · volume_gb",
        "owner · created_at_date", "last_access_at · retention_until",
        "checksum · copies_count · version", "quality_issues · is_backup · is_derived",
        "status",
    ], PURPLE))
    parts.append(box(560, 500, 440, 300, "DisposalPlan", [
        "PK id", "FK equipment_id → Equipment", "method · planned_date · status",
        "rationale · contractor", "cost_estimate · revenue_estimate",
        "co2_avoided_kg", "data_sanitization_required", "FK created_by / approved_by → User",
        "approved_at · executed_at",
    ], RED))
    parts.append(box(1140, 500, 410, 220, "Setting", [
        "PK key", "value", "description",
        "пороги, тарифы, веса", "энергия, CO₂, утилизация",
    ], GREEN2))

    parts.append(arrow(410, 240, 560, 240, "1 : N"))
    parts.append(arrow(410, 500, 560, 430, "1 : N"))
    parts.append(arrow(1000, 280, 1140, 280, "1 : N"))
    parts.append(arrow(1000, 440, 1000, 500, "1 : N"))
    parts.append(arrow(410, 190, 560, 190, "owner", dashed=True))
    parts.append(f'<text x="50" y="930" class="tiny">Пунктиром показаны необязательные связи; каскадное удаление настроено для DataAsset и DisposalPlan.</text>')
    return svg(1600, 960, "".join(parts))


def algorithm() -> str:
    parts = [f'<text x="50" y="48" style="font-size:25px;font-weight:bold">Алгоритм оценки и планирования</text>',
             f'<text x="50" y="74" class="small">Две ветви: токсичность данных и приоритет оборудования</text>']

    parts.append(f'<text x="50" y="120" class="layer">ВЕТВЬ A · ТОКСИЧНОСТЬ ДАННЫХ</text>')
    steps = [
        ("1. Сбор метаданных", ["объём, checksum, даты", "владелец, качество"], GREEN2),
        ("2. Нормализация", ["V = объём / квота", "R, F, Q → 0…1"], BLUE),
        ("3. Взвешивание", ["T = Σ wᵢ·xᵢ", "веса настраиваются"], PURPLE),
        ("4. Индекс", ["E = 1 − T", "EcoScore = 100·E"], AMBER),
        ("5. Рекомендации", ["дубликаты, тёмные", "сроки, качество"], GREEN),
        ("6. Эффект", ["уникальные ГБ", "₽/год · кВт·ч · CO₂"], RED),
    ]
    x = 50
    for title, lines, color in steps:
        parts.append(box(x, 136, 242, 128, title, lines, color, title_size=14))
        if x < 1250:
            parts.append(arrow(x + 242, 200, x + 258, 200))
        x += 258

    parts.append(f'<text x="50" y="330" class="layer">ВЕТВЬ B · ПРИОРИТЕТ ОБОРУДОВАНИЯ</text>')
    bsteps = [
        ("1. Паспорт актива", ["возраст, состояние", "ремонты, мощность"], GREEN2),
        ("2. Нормирование", ["возраст / срок службы", "обратная критичность"], BLUE),
        ("3. Приоритет", ["P = 0,35·A + 0,20·C", "+ 0,20·R + 0,15·E + 0,10·K"], PURPLE),
        ("4. Способ", ["reuse / refurbish / resale", "recycle / destruction"], AMBER),
        ("5. Смета", ["затраты, доход", "CO₂, санитизация"], GREEN),
        ("6. План", ["черновик → утверждён", "→ выполнен"], RED),
    ]
    x = 50
    for title, lines, color in bsteps:
        parts.append(box(x, 346, 242, 128, title, lines, color, title_size=14))
        if x < 1250:
            parts.append(arrow(x + 242, 410, x + 258, 410))
        x += 258

    parts.append(f'<rect x="50" y="530" width="1500" height="120" rx="16" fill="#eef4e8" stroke="#cfe0c6"/>')
    parts.append(f'<text x="76" y="568" style="font-size:16px;font-weight:bold">Правило уникального эффекта</text>')
    parts.append(f'<text x="76" y="596" class="small">Один объект может быть одновременно дубликатом, тёмным и просроченным. Итоговый потенциал считается по объединению множеств, а не суммой групп.</text>')
    parts.append(f'<text x="76" y="620" class="small">Freed = Σ V(a), a ∈ DupExtra ∪ Dark ∪ Overdue.  Saving = Freed × тариф хранения × 12.</text>')

    parts.append(f'<text x="50" y="710" class="layer">ПОРОГИ И УСЛОВИЯ</text>')
    conditions = [
        ("Персональные данные", "приоритет → безопасное уничтожение;\nисполнение требует подтверждения"),
        ("Состояние 1–2 и возраст < 70%", "рекомендуется повторное использование\nили восстановление"),
        ("Остаточная стоимость > 15%", "рекомендуется продажа"),
        ("Просроченное хранение", "кандидат на архив или удаление\nс фиксацией в аудите"),
    ]
    x = 50
    for title, text in conditions:
        parts.append(f'<g><rect x="{x}" y="728" width="360" height="110" rx="12" fill="{PAPER}" stroke="{LINE}"/>')
        parts.append(f'<text x="{x + 16}" y="756" style="font-size:14px;font-weight:bold">{title}</text>')
        for i, line in enumerate(text.split("\n")):
            parts.append(f'<text x="{x + 16}" y="{780 + i * 20}" class="small">{line}</text>')
        parts.append("</g>")
        x += 380
    return svg(1600, 880, "".join(parts))


def lifecycle() -> str:
    parts = [f'<text x="50" y="48" style="font-size:25px;font-weight:bold">Жизненный цикл актива и данных</text>',
             f'<text x="50" y="74" class="small">Контрольные точки, метрики и решения</text>']
    stages = [
        ("Ввод", ["паспорт", "SHA-256", "владелец"], GREEN2),
        ("Эксплуатация", ["обращения", "ремонты", "энергия"], BLUE),
        ("Старение", ["возраст", "состояние", "приоритет"], AMBER),
        ("Архив", ["правила хранения", "тёмные данные", "дубликаты"], PURPLE),
        ("Санитизация", ["ПДн", "перезапись", "подтверждение"], RED),
        ("Утилизация", ["способ", "смета", "CO₂"], GREEN),
    ]
    x = 50
    for i, (name, lines, color) in enumerate(stages):
        parts.append(box(x, 130, 230, 190, name, lines, color, title_size=16))
        if i < len(stages) - 1:
            parts.append(arrow(x + 230, 225, x + 252, 225))
        x += 252
    parts.append(f'<rect x="50" y="370" width="1500" height="90" rx="14" fill="#eef4e8" stroke="#cfe0c6"/>')
    parts.append(f'<text x="74" y="402" style="font-size:15px;font-weight:bold">Обратная связь</text>')
    parts.append(f'<text x="74" y="428" class="small">Аудит и метрики возвращаются в контур планирования: индексы, история, рекомендации и корректировка весов.</text>')
    parts.append(f'<path d="M 1400 320 C 1400 350, 1490 350, 1490 320" fill="none" stroke="{MUTED}" stroke-width="2" marker-end="url(#arrow)"/>')
    return svg(1600, 500, "".join(parts))


def rasterize(name: str, svg_text: str) -> None:
    try:
        import pymupdf
        from weasyprint import HTML
    except ImportError:
        print("Нужны weasyprint и pymupdf", file=sys.stderr)
        return
    import re
    match = re.search(r'width="(\d+)" height="(\d+)"', svg_text)
    width, height = (match.group(1), match.group(2)) if match else ("1600", "1000")
    html = (f"<html><head><style>@page {{ size: {width}px {height}px; margin: 0; }} "
            f"body{{margin:0}}</style></head><body>{svg_text}</body></html>")
    pdf = OUT / f"{name}.pdf"
    HTML(string=html).write_pdf(str(pdf))
    doc = pymupdf.open(pdf)
    pix = doc[0].get_pixmap(matrix=pymupdf.Matrix(2.0, 2.0), alpha=False)
    pix.save(OUT / f"{name}.png")
    doc.close()
    pdf.unlink(missing_ok=True)
    print("diagram:", name)


def main() -> int:
    rasterize("architecture", architecture())
    rasterize("er", er())
    rasterize("algorithm", algorithm())
    rasterize("lifecycle", lifecycle())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
