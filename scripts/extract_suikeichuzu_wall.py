#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
『水経注図』本図ベクターPDF（全体図_2.pdf / 中原図_2.pdf）の「長城」レイヤーを
抽出し、WGS84 経緯度付き GeoJSON と WebGIS 用 JS バンドルを生成する。

- 全体図_2.pdf の「長城」レイヤーは中原図パッチ矩形の外側だけ残す
- 中原図_2.pdf の「長城」レイヤーは全体図座標へ変換し、パッチ矩形の内側だけ残す
- 合成PDFのクリップ外コピーや重複は含めない
- 座標変換・ジオリファレンスは extract_suikeichuzu_white_hydro.py と共通

出力:
  geojson/suikeichuzu_wall.geojson
  js/suikeichuzu_wall_lines.js
  verification/suikeichuzu_wall_report.md
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

try:
    import pymupdf as fitz
except ImportError:
    import fitz

BASE_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))

import extract_suikeichuzu_white_hydro as hyd  # noqa: E402

OUT_GEOJSON = BASE_DIR / "geojson" / "suikeichuzu_wall.geojson"
OUT_JS = BASE_DIR / "js" / "suikeichuzu_wall_lines.js"
OUT_REPORT = BASE_DIR / "verification" / "suikeichuzu_wall_report.md"


def collect_wall_paths():
    stats = defaultdict(int)
    paths = []
    sources = [
        ("zentai", hyd.ZENTAI_PDF, False, None),
        ("chugen", hyd.CHUGEN_PDF, True,
         (hyd.CHUGEN_SCALE_X, hyd.CHUGEN_SCALE_Y, hyd.CHUGEN_ORIGIN_X, hyd.CHUGEN_ORIGIN_Y)),
    ]
    for src_name, pdf_path, keep_inside, xf in sources:
        doc = fitz.open(pdf_path)
        page = doc[0]
        drawings = page.get_drawings(extended=True)
        doc.close()
        for d in drawings:
            if d.get("layer") != hyd.WALL_LAYER:
                continue
            if d.get("type") != "s":
                continue
            r = d.get("rect")
            if r is None:
                continue
            cx, cy = hyd._visible_center(r, xf)
            if not (hyd.MAP_RECT[0] <= cx <= hyd.MAP_RECT[2] and hyd.MAP_RECT[1] <= cy <= hyd.MAP_RECT[3]):
                stats[f"{src_name}:margin_out"] += 1
                continue
            if hyd.in_rects(cx, cy, hyd.INSET_RECTS):
                stats[f"{src_name}:inset"] += 1
                continue
            subpaths = hyd.drawing_to_subpaths(d)
            if xf is not None:
                subpaths = hyd.transform_subpaths(subpaths, *xf)
            subpaths = hyd.clip_subpaths(subpaths, hyd.CHUGEN_PATCHES, keep_inside=keep_inside)
            subpaths = [sp for sp in subpaths if len(sp) >= 2]
            if not subpaths:
                stats[f"{src_name}:clipped_out"] += 1
                continue
            paths.append({
                "w": round(float(d.get("width") or 0.0), 3),
                "subpaths": subpaths,
                "src": src_name,
                "layer": hyd.WALL_LAYER,
            })
            stats[f"{src_name}:drawings"] += 1
    print(f"wall strokes: {len(paths)}")
    for k in sorted(stats):
        print(f"  {k}: {stats[k]}")
    return paths, dict(stats)


def main() -> int:
    print("== 1. georeference (shared parameters) ==")
    pdf_labels = hyd.extract_pdf_labels()
    db_records = hyd.load_db_records()
    params, georef_stats, _ = hyd.georeference(pdf_labels, db_records)
    to_wgs84 = hyd.make_pdf_to_wgs84(params)
    print("params:", [round(float(v), 6) for v in params])

    print("== 2. wall strokes ==")
    paths, extract_stats = collect_wall_paths()

    feats = []
    js_lines = []
    n_out = 0
    n_pts = 0
    n_collapsed = 0
    for p in paths:
        w = p["w"]
        for sp in p["subpaths"]:
            arr = np.array(sp, dtype=float)
            lon, lat = to_wgs84(arr)
            ok = np.isfinite(lon) & np.isfinite(lat)
            if ok.sum() < 2:
                continue
            lon, lat = lon[ok], lat[ok]
            if lon.min() < 60 or lon.max() > 150 or lat.min() < 10 or lat.max() > 60:
                n_out += 1
                continue
            coords = [[round(float(lo), 4), round(float(la), 4)] for lo, la in zip(lon, lat)]
            if len(coords) < 2:
                continue
            feats.append({
                "type": "Feature",
                "properties": {"cls": 0, "w": w, "n": len(coords)},
                "geometry": {"type": "LineString", "coordinates": coords},
            })
            js_lines.append((coords, w))
            n_pts += len(coords)
    print(f"wall lines georeferenced: {len(feats)} (dropped out-of-range: {n_out}) / points {n_pts}")

    OUT_GEOJSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_GEOJSON.write_text(
        json.dumps({"type": "FeatureCollection", "features": feats}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    print(f"saved {OUT_GEOJSON.name} ({OUT_GEOJSON.stat().st_size/1024:.0f} KB)")

    parts = []
    for coords, _w in js_lines:
        flat = ",".join(f"{round(lo, 4)} {round(la, 4)}" for lo, la in coords)
        if len(set(flat.split(","))) == 1:
            n_collapsed += 1
        parts.append(f"[0,'{flat}']")
    js = (
        "// 『水経注図』本図 長城レイヤー（本図ベクター抽出・ジオリファレンス済み）\n"
        "// 形式: window.SUIKEICHUZU_WALL_LINES = [[cls, 'lon lat,lon lat,...'], ...]\n"
        "// cls: 0=長城（単一線幅） / 座標は WGS84 (lon lat) 小数4桁\n"
        "window.SUIKEICHUZU_WALL_LINES=[\n" + ",\n".join(parts) + "\n];\n"
    )
    OUT_JS.write_text(js, encoding="utf-8")
    print(f"saved {OUT_JS.name} ({OUT_JS.stat().st_size/1024:.0f} KB) / collapsed in JS: {n_collapsed}")

    a, b, c, d = params
    report = f"""# 『水経注図』長城レイヤー 抽出・ジオリファレンスレポート

## 概要

- ソース: `全部入り/全体図_2.pdf`・`全部入り/中原図_2.pdf` の名前付きレイヤー `長城`
- 抽出: `長城` レイヤーのストローク（線幅 {sorted({round(p['w'], 3) for p in paths})} pt）をすべて収集。
  長城の名称ラベルはテキストのため含まない
- 可視領域: 合成PDFと同じアフィン変換で全体図座標へ写像し、中原図は合成時の3パッチ矩形の内側、
  全体図はその外側だけにジオメトリをクリップ（クリップ外コピー・重複を除去）
- 抽出内訳（クリップ後）: 全体図 {extract_stats.get('zentai:drawings', 0):,} / 中原図 {extract_stats.get('chugen:drawings', 0):,} ストローク
  （クリップ外除外: 全体図 {extract_stats.get('zentai:clipped_out', 0):,} / 中原図 {extract_stats.get('chugen:clipped_out', 0):,}）
- ジオリファレンス: 白線水系と同じ PDF(pt)->DB(px) アフィン・`scripts/yangtu_geo.py` の WGS84 変換
  （2次多項式＋山東・中原〜淮北の局所残差TPS補正）を再利用
- ソースPDFの `長城` レイヤーは識別しやすいよう朱赤（CMYK 0/0.85/0.85/0.1）で描画されている
  （本抽出は色ではなくレイヤー名で判定）

## アフィン変換（PDF pt -> DB px）

```
db_x = {a:.6f} * pdf_x + {b:.3f}
db_y = {c:.6f} * pdf_y + {d:.3f}
```

- ラベル照合ペア: {georef_stats['pairs']:,}（白線水系と同一）

## 抽出結果

- 線分（LineString）数: {len(feats):,} / 頂点総数: {n_pts:,}
- 簡略化: なし（長城の連続ストロークは1本あたり中央値約1.2ptと短いため、形状をそのまま保持）
- 長城は細かい連続ストローク（雉堞・墙体）の集合として記録している

## 出力

- `geojson/suikeichuzu_wall.geojson`（WGS84・属性 cls/w/n）
- `js/suikeichuzu_wall_lines.js`（WebGIS用バンドル・座標4桁）
- `js/suikeichuzu_wall_lines.js` は将来のWebGISレイヤー表示用（現状は未表示）

## 既知の限界

- ジオリファレンス精度は白線水系と同等（局的に数十kmのズレがあり得る）
- 山東・中原〜淮北には局所残差TPS補正を適用しているが、琅邪付近などでは現代海岸線ポリゴンとの形状差により
  海側に落ちる頂点が残る
- 長城は短いストロークの集合で、連続した一本の折れ線には統合していない
"""
    OUT_REPORT.write_text(report, encoding="utf-8")
    print(f"saved {OUT_REPORT.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
