#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Step 0: taiping-huanyuji-atlas から共通フロントエンド資産・基礎地理データを取得するスクリプト。
既存ファイルがある場合はスキップ（--force で上書き）。
"""
from __future__ import annotations

import argparse
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
REPO_RAW = "https://raw.githubusercontent.com/akiasahi2008-hue/taiping-huanyuji-atlas/main"

ASSETS = [
    ("css/style.css", "css/style.css"),
    ("js/china_geo_data.js", "js/china_geo_data.js"),
    ("assets/terrain_relief.webp", "assets/terrain_relief.webp"),
    ("assets/favicon.svg", "assets/favicon.svg"),
    ("data/reference_geo.json", "data/reference_geo.json"),
]


def download_file(url: str, dest: Path) -> int:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "ShuijingzhuGIS/0.1 (Historical Atlas Research; Python urllib)"
        },
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = resp.read()
    dest.write_bytes(data)
    return len(data)


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch base assets from taiping-huanyuji-atlas")
    parser.add_argument("--force", action="store_true", help="Overwrite existing files")
    args = parser.parse_args()

    failed = 0
    for src_rel, dst_rel in ASSETS:
        dest = BASE_DIR / dst_rel
        if dest.exists() and dest.stat().st_size > 0 and not args.force:
            print(f"[SKIP] {dst_rel} ({dest.stat().st_size:,} bytes)")
            continue
        url = f"{REPO_RAW}/{src_rel}"
        try:
            size = download_file(url, dest)
            print(f"[OK]   {dst_rel} ({size:,} bytes)")
        except urllib.error.URLError as e:
            print(f"[ERR]  {dst_rel}: {e}")
            failed += 1
        except Exception as e:
            print(f"[ERR]  {dst_rel}: {e}")
            failed += 1

    if failed:
        print(f"Finished with {failed} error(s).")
        return 1
    print("All base assets are ready.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
