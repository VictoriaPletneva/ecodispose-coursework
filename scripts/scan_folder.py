#!/usr/bin/env python3
"""Инвентаризация каталога: CSV с именем, типом, объёмом, владельцем, датами и SHA-256.

Пример:
    python scripts/scan_folder.py data/demo --out reports/scan_demo.csv
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.services.scan_service import scan_directory  # noqa: E402

FIELDS = ["name", "path", "type", "size_bytes", "size_mb", "owner",
          "created_at", "modified_at", "accessed_at", "sha256"]


def main() -> int:
    parser = argparse.ArgumentParser(description="Инвентаризация файлового источника")
    parser.add_argument("path", help="каталог для сканирования")
    parser.add_argument("--out", default="reports/scan.csv", help="куда сохранить CSV")
    parser.add_argument("--max-files", type=int, default=5000)
    args = parser.parse_args()

    result = scan_directory(args.path, max_files=args.max_files)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS, delimiter=";")
        writer.writeheader()
        writer.writerows(result["files"])
    print(f"Файлов: {result['total']}, объём: {result['total_mb']} МБ, "
          f"групп дубликатов: {result['duplicate_groups']}, "
          f"лишний объём: {result['duplicate_extra_mb']} МБ")
    print(f"CSV: {out}")
    if result["errors"]:
        print(f"Ошибок доступа: {len(result['errors'])}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
