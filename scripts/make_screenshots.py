#!/usr/bin/env python3
"""Снимки интерфейса для пояснительной записки.

HTML отрисовывается WeasyPrint в PDF (страница фиксированной ширины), затем
PyMuPDF переводит первую страницу в PNG. Используется копия демонстрационной БД.
"""
from __future__ import annotations

import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Отдельная копия данных: действия при съёмке не меняют рабочую базу.
SHOT_DATA = Path(tempfile.mkdtemp(prefix="ecodispose_shots_"))
for name in ("app.db", "audit.json"):
    src = ROOT / "data" / name
    if src.exists():
        shutil.copy2(src, SHOT_DATA / name)
os.environ["ECODISPOSE_DATA_DIR"] = str(SHOT_DATA)
os.environ["ECODISPOSE_DB"] = str(SHOT_DATA / "app.db")
os.environ["ECODISPOSE_AUDIT"] = str(SHOT_DATA / "audit.json")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

OUT = ROOT / "docs" / "screens"
OUT.mkdir(parents=True, exist_ok=True)
FIG = ROOT / "docs" / "figures"
CSS = (ROOT / "app" / "static" / "css" / "app.css").read_text(encoding="utf-8")
CSRF_RE = re.compile(r'name="csrf" value="([^"]+)"')

PAGES = [
    ("/", "screen_dashboard"),
    ("/equipment", "screen_equipment"),
    ("/equipment/1", "screen_equipment_card"),
    ("/data", "screen_data"),
    ("/disposal", "screen_disposal"),
    ("/settings", "screen_settings"),
    ("/reports", "screen_reports"),
    ("/data/duplicates", "screen_duplicates"),
]
POST_PAGES = [
    ("/audit", "screen_audit"),
    ("/backups", "screen_backups"),
]

CHART_MAP = {
    "historyChart": FIG / "chart_history.png",
    "statusChart": FIG / "chart_status.png",
    "typeChart": FIG / "chart_types.png",
}


def inline(html: str) -> str:
    html = html.replace('<link rel="stylesheet" href="/static/css/app.css">',
                        f"<style>{CSS}</style>")
    html = html.replace('<script src="/static/js/charts.js"></script>', "")
    for chart_id, path in CHART_MAP.items():
        pattern = re.compile(rf'<canvas id="{chart_id}".*?</canvas>', re.S)
        html = pattern.sub(
            f'<img class="shot-chart" src="file://{path}" alt="график">', html)
    html = html.replace("</head>", """
<style>
  @page { size: 1500px 1900px; margin: 0; }
  html, body { width: 1500px; background: #f2efe5; }
  @media print {
    .sidebar { display: flex !important; position: fixed; left: 0; top: 0;
               width: 252px !important; height: 1900px !important; }
    .layout { display: block !important; }
    .main { margin-left: 252px; width: 1200px; padding: 28px 36px 20px !important; }
    .kpi-grid, .kpi-grid-4, .kpi-grid-2 { display: flex !important; flex-wrap: wrap; gap: 14px; }
    .kpi-grid > .card { flex: 1 1 0 !important; min-width: 0; margin: 0 !important; }
    .kpi-grid > .kpi-hero { flex: 2 1 0 !important; }
    .kpi h2 { font-size: 24px !important; }
    input[type="hidden"] { display: none !important; }
    .page-equipment .table th:nth-child(4), .page-equipment .table td:nth-child(4),
    .page-equipment .table th:nth-child(6), .page-equipment .table td:nth-child(6) { display: none !important; }

    .grid-2 { display: flex !important; gap: 14px; align-items: stretch; }
    .grid-2 > .card { flex: 1 1 48%; margin: 0 !important; }
    .grid-3 { display: flex !important; gap: 12px; }
    .grid-3 > * { flex: 1; }
    .card { break-inside: auto !important; box-shadow: none !important; }
    .table-wrap { overflow: visible !important; }
    .table { font-size: 10.5px !important; }
    .table th { font-size: 9px !important; padding: 7px 6px !important; }
    .table td { padding: 7px 6px !important; }
    .cell-sub { font-size: 9.5px !important; }
    .badge { font-size: 9px !important; padding: 1px 6px !important; }
    .logout { display: none !important; }
    .topbar { display: flex !important; }
    .topbar-actions { display: flex !important; }
    .footer { display: block !important; }
    .flashes { display: block !important; }
    .sidebar-foot, .nav { display: flex !important; }
    .nav { flex-direction: column; }
    .nav-link { border-left: 2px solid transparent !important; border-bottom: 0 !important; }
  }
  .shot-chart { width: 100%; border: 1px solid #ded8c8; border-radius: 9px; }
</style></head>""")
    return html


def login(client: TestClient) -> None:
    page = client.get("/login")
    match = CSRF_RE.search(page.text)
    assert match
    response = client.post("/login", data={
        "username": "admin", "password": "admin123", "csrf": match.group(1),
    }, follow_redirects=False)
    assert response.status_code == 303


def main() -> int:
    try:
        import pymupdf
        from weasyprint import HTML
    except ImportError:
        print("Нужны weasyprint и pymupdf: PYTHONPATH=/home/vpletnevaa/labs_pylibs2", file=sys.stderr)
        return 2

    def capture(client: TestClient, path: str, name: str) -> None:
        response = client.get(path)
        if response.status_code != 200:
            print("skip", path, response.status_code)
            return
        html = inline(response.text)
        pdf = SHOT_DATA / f"{name}.pdf"
        HTML(string=html, base_url=str(ROOT)).write_pdf(str(pdf))
        doc = pymupdf.open(pdf)
        pix = doc[0].get_pixmap(matrix=pymupdf.Matrix(1.55, 1.55))
        png = OUT / f"{name}.png"
        pix.save(png)
        doc.close()
        print("screenshot:", png.relative_to(ROOT), pix.width, "x", pix.height)

    with TestClient(app) as client:
        login(client)
        for path, name in PAGES:
            capture(client, path, name)
        # Копии создаются после основных страниц, чтобы flash не попадал в кадр.
        page = client.get("/backups")
        token = CSRF_RE.search(page.text).group(1)
        client.post("/backups/full", data={"csrf": token}, follow_redirects=False)
        token = CSRF_RE.search(client.get("/backups").text).group(1)
        client.post("/backups/incremental", data={"csrf": token}, follow_redirects=False)
        client.get("/backups")  # погасить flash
        for path, name in POST_PAGES:
            capture(client, path, name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
