#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Step 1: Wikisource MediaWiki API から『水經注』の原文テキストを取得し、原文/ に保存する。
デフォルトはプロトタイプ対象（原序・卷01〜05・卷15）。
--vols 1,2,15 や --all（原序＋卷01〜40）にも対応。
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "原文"
RAW_DIR.mkdir(parents=True, exist_ok=True)

API_URL = "https://zh.wikisource.org/w/api.php"
PROTO_VOLS = [1, 2, 3, 4, 5, 6, 7, 8, 15, 17, 18, 19, 27, 28, 29, 30, 33, 34, 35]


def get_page_list(vols: list[int], include_preface: bool = True) -> list[tuple[str, str]]:
    pages: list[tuple[str, str]] = []
    if include_preface:
        pages.append(("水經注/原序", "原序.txt"))
    for v in sorted(set(vols)):
        if 1 <= v <= 40:
            pages.append((f"水經注/{v:02d}", f"卷{v:02d}.txt"))
    return pages


def fetch_batch(titles: list[str]) -> dict[str, str]:
    params = {
        "action": "query",
        "prop": "revisions",
        "rvprop": "content",
        "rvslots": "main",
        "format": "json",
        "titles": "|".join(titles),
    }
    data = urllib.parse.urlencode(params).encode("utf-8")
    req = urllib.request.Request(
        API_URL,
        data=data,
        headers={
            "User-Agent": "ShuijingzhuGIS/0.1 (Historical Atlas Research; Python urllib)"
        },
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        res = json.loads(resp.read().decode("utf-8"))

    out: dict[str, str] = {}
    pages = res.get("query", {}).get("pages", {})
    for pid, pdata in pages.items():
        if int(pid) < 0:
            continue
        title = pdata.get("title", "")
        revs = pdata.get("revisions", [])
        if not revs:
            continue
        slots = revs[0].get("slots", {})
        content = slots.get("main", {}).get("*", "")
        if not content and "*" in revs[0]:
            content = revs[0]["*"]
        out[title] = content
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch Shuijing Zhu texts from Chinese Wikisource")
    parser.add_argument("--vols", type=str, default="", help="Comma-separated volume numbers, e.g. 1,2,3,4,5,15")
    parser.add_argument("--all", action="store_true", help="Fetch all 40 volumes plus preface")
    parser.add_argument("--force", action="store_true", help="Overwrite existing files")
    args = parser.parse_args()

    if args.all:
        vols = list(range(1, 41))
    elif args.vols.strip():
        vols = [int(x.strip()) for x in args.vols.split(",") if x.strip()]
    else:
        vols = PROTO_VOLS

    pages = get_page_list(vols, include_preface=True)
    to_fetch: list[tuple[str, str]] = []
    for title, fname in pages:
        fpath = RAW_DIR / fname
        if fpath.exists() and fpath.stat().st_size > 100 and not args.force:
            print(f"[SKIP] {fname} ({fpath.stat().st_size:,} bytes)")
            continue
        to_fetch.append((title, fname))

    print(f"Target pages: {len(pages)}, to fetch: {len(to_fetch)}")
    batch_size = 20
    fetched = 0
    missing = 0

    for i in range(0, len(to_fetch), batch_size):
        batch = to_fetch[i : i + batch_size]
        titles = [t[0] for t in batch]
        print(f"Fetching batch {i // batch_size + 1} ({len(titles)} pages)...")
        results = fetch_batch(titles)
        for title, fname in batch:
            content = results.get(title, "")
            if content:
                (RAW_DIR / fname).write_text(content, encoding="utf-8")
                print(f"  [OK]   {fname} ({len(content):,} chars)")
                fetched += 1
            else:
                print(f"  [WARN] Missing or empty: {title}")
                missing += 1
        if i + batch_size < len(to_fetch):
            time.sleep(0.6)

    print(f"Done. Newly fetched: {fetched}, Missing: {missing}")
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
