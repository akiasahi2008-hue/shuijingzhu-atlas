#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
『水経注図_合成.pdf』（東洋文庫『水経注図』データベース本図のベクター合成版）から
白線ストローク（河川・海岸線の描画線）を抽出し、WGS84 経緯度付き GeoJSON と
WebGIS 用 JS バンドルを生成する。

処理の概要:
  1. 合成PDFのテキストスパン（漢字地名ラベル）を抽出
  2. 東洋文庫DBの地名座標（verification/_cache/index_river.json、全体図43890x38875px）
     と同名ラベルで対応付け、RANSAC＋最小二乗で PDF(pt) -> DB(px) アフィン変換を推定
  3. DB -> WGS84 は scripts/yangtu_geo.py の制御点59点・2次多項式を再利用
  4. 白ストロークをパス単位で収集（同一ジオメトリの重複描画は除去）、
     部分パスごとに折れ線化 -> RDP 簡略化 -> 経緯度変換
  5. GeoJSON / JS バンドル / QAオーバーレイPNG / レポートを出力

出力:
  geojson/suikeichuzu_hydro_dense.geojson
  js/suikeichuzu_hydro_lines.js
  verification/suikeichuzu_hydro_report.md
  verification/_cache/suikeichuzu_white_hydro_overlay.png
"""
from __future__ import annotations

import json
import math
import re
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

import yangtu_geo  # noqa: E402  (DB px -> WGS84 の2次多項式)

PDF_PATH = BASE_DIR / "全部入り" / "水経注図_合成.pdf"
DB_INDEX_CACHE = BASE_DIR / "verification" / "_cache" / "index_river.json"
CACHE_DIR = BASE_DIR / "verification" / "_cache"
OUT_GEOJSON = BASE_DIR / "geojson" / "suikeichuzu_hydro_dense.geojson"
OUT_JS = BASE_DIR / "js" / "suikeichuzu_hydro_lines.js"
OUT_REPORT = BASE_DIR / "verification" / "suikeichuzu_hydro_report.md"
OUT_OVERLAY = CACHE_DIR / "suikeichuzu_white_hydro_overlay.png"

# 地図本体（方格）の概略範囲: 西11左=122.23, 北4上=56.32, 東6右=6145.93, 南20下=5463.21
MAP_RECT = (122.2, 56.3, 6145.9, 5463.2)

# 中原図オーバーレイの3矩形（merge_suikeichuzu_pdf.py の PATCHES）。ここ内の
# ラベルは全体図座標系ではないためジオリファレンス照合から除外する。
CHUGEN_PATCHES = [
    (3162.84, 1661.54, 4442.60, 1829.67),
    (3162.84, 1829.67, 3773.86, 2281.17),
    (1827.42, 2112.26, 3162.84, 2281.17),
]

# 図の中の小図（インセット）・凡例ボックス。主図以外の描画はWebGISでは
# 地理的に誤った位置に浮くため除外する。
#   名勝地大図（右縦帯） / 長江流域（下段） / 凡例（右下）
INSET_RECTS = [
    (5455.0, 1440.0, 6120.0, 4320.0),
    (2650.0, 5240.0, 5010.0, 5463.2),
    (4950.0, 4415.0, 6120.0, 5463.2),
]

CJK2 = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]{2,}$")
RDP_EPS_PT = 1.1          # 簡略化許容差（PDF pt。1pt ≈ 0.55km）
MIN_SUBPATH_PT = 2.5      # これより短い部分パスは破棄
MATCH_TOL_PDF = 9.0       # （参考）ラベル照合の許容距離。最終照合は反復精緻化で60px(DB)に収束させる
RANSAC_TOL_DB = 260.0     # RANSAC の初期許容距離（DB px。図の歪みを吸収）


# ---------------------------------------------------------------------------
# ユーティリティ
# ---------------------------------------------------------------------------
def normalize_label(s: str) -> str:
    return re.sub(r"[\s\u3000]+", "", s).strip()


def rdp(points: np.ndarray, eps: float) -> np.ndarray:
    """Ramer-Douglas-Peucker 簡略化（points: (N,2)）。"""
    n = len(points)
    if n < 3:
        return points
    keep = np.zeros(n, dtype=bool)
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        i0, i1 = stack.pop()
        if i1 <= i0 + 1:
            continue
        seg = points[i1] - points[i0]
        L = math.hypot(seg[0], seg[1])
        sub = points[i0 + 1:i1]
        if L < 1e-12:
            d = np.hypot(sub[:, 0] - points[i0, 0], sub[:, 1] - points[i0, 1])
        else:
            d = np.abs((sub[:, 0] - points[i0, 0]) * seg[1] - (sub[:, 1] - points[i0, 1]) * seg[0]) / L
        k = int(np.argmax(d))
        if d[k] > eps:
            idx = i0 + 1 + k
            keep[idx] = True
            stack.append((i0, idx))
            stack.append((idx, i1))
    return points[keep]


def in_rects(x: float, y: float, rects, pad: float = 0.0) -> bool:
    return any(r[0] - pad <= x <= r[2] + pad and r[1] - pad <= y <= r[3] + pad for r in rects)


def path_signature(d: dict) -> tuple:
    """同一ジオメトリ検出用シグネチャ（始点・終点・頂点数・座標総和）。"""
    it = d["items"]

    def px(p):
        return getattr(p, "x", getattr(p, "x0", 0.0))

    def py(p):
        return getattr(p, "y", getattr(p, "y0", 0.0))

    p1 = it[0][1]
    last = it[-1]
    p2 = last[2] if last[0] in ("l", "c") else last[1]
    tot_x = tot_y = 0.0
    for item in it:
        for p in item[1:]:
            tot_x += px(p)
            tot_y += py(p)
    return (
        round(px(p1), 1), round(py(p1), 1),
        round(px(p2), 1), round(py(p2), 1),
        len(it), round(tot_x, 1), round(tot_y, 1),
    )


# ---------------------------------------------------------------------------
# 1) PDFラベル抽出
# ---------------------------------------------------------------------------
def extract_pdf_labels() -> list[dict]:
    cache = CACHE_DIR / "suikeichuzu_pdf_labels.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    doc = fitz.open(PDF_PATH)
    page = doc[0]
    d = page.get_text("dict")
    labels = []
    for b in d["blocks"]:
        if b["type"] != 0:
            continue
        for l in b["lines"]:
            for s in l["spans"]:
                t = normalize_label(s["text"])
                if not CJK2.match(t):
                    continue
                x0, y0, x1, y1 = s["bbox"]
                cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
                # 中原図オーバーレイ領域のラベルは全体図座標でないため除外
                if in_rects(cx, cy, CHUGEN_PATCHES, pad=2.0):
                    continue
                labels.append({"t": t, "x": round(cx, 2), "y": round(cy, 2)})
    doc.close()
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(labels, ensure_ascii=False), encoding="utf-8")
    return labels


# ---------------------------------------------------------------------------
# 2) DB地名の読み込み
# ---------------------------------------------------------------------------
def load_db_records() -> list[dict]:
    data = json.loads(DB_INDEX_CACHE.read_text(encoding="utf-8"))
    out = []
    for rec in data:
        if not rec["manifest"].endswith("/main/manifest.json"):
            continue
        x, y, w, h = [int(v) for v in rec["member"].split("xywh=")[1].split(",")]
        name = normalize_label(rec.get("label", ""))
        if not CJK2.match(name):
            continue
        out.append({"t": name, "x": x + w / 2.0, "y": y + h / 2.0})
    return out


# ---------------------------------------------------------------------------
# 3) アフィン推定: db = (a*pdf_x + b, c*pdf_y + d)
# ---------------------------------------------------------------------------
def fit_affine(pairs_x, pairs_y, pdf, db):
    """最小二乗で4パラメータ推定。pdf/db: (N,2)"""
    A = np.column_stack([pdf[:, 0], np.ones(len(pdf))])
    a, b = np.linalg.lstsq(A, db[:, 0], rcond=None)[0]
    C = np.column_stack([pdf[:, 1], np.ones(len(pdf))])
    c, d = np.linalg.lstsq(C, db[:, 1], rcond=None)[0]
    return a, b, c, d


def apply_affine(params, pts):
    a, b, c, d = params
    out = np.empty_like(pts)
    out[:, 0] = a * pts[:, 0] + b
    out[:, 1] = c * pts[:, 1] + d
    return out


def match_labels(pdf_labels, db_records, params, tol_px):
    """同一名かつ予測位置が近いペアを作る（最近傍・1対1は保証しない）。

    params: db = (a*pdf_x + b, c*pdf_y + d)。距離は DB px で判定する。
    """
    a, b, c, d = params
    pdf_by_name = defaultdict(list)
    for r in pdf_labels:
        pdf_by_name[r["t"]].append((r["x"], r["y"]))
    pairs = []
    for rec in db_records:
        cands = pdf_by_name.get(rec["t"])
        if not cands:
            continue
        arr = np.array(cands)
        pred = np.column_stack([a * arr[:, 0] + b, c * arr[:, 1] + d])
        dist = np.hypot(pred[:, 0] - rec["x"], pred[:, 1] - rec["y"])
        i = int(np.argmin(dist))
        if dist[i] <= tol_px:
            pairs.append((arr[i][0], arr[i][1], rec["x"], rec["y"]))
    return pairs


def georeference(pdf_labels, db_records):
    # ブートストラップ: 両者に一意に現れる長い名前で初期対応を作る
    pdf_cnt = defaultdict(list)
    for r in pdf_labels:
        pdf_cnt[r["t"]].append((r["x"], r["y"]))
    db_cnt = defaultdict(list)
    for r in db_records:
        db_cnt[r["t"]].append((r["x"], r["y"]))
    boot = []
    for name, pv in pdf_cnt.items():
        dv = db_cnt.get(name)
        if dv and len(pv) == 1 and len(dv) == 1 and len(name) >= 3:
            boot.append((pv[0][0], pv[0][1], dv[0][0], dv[0][1]))
    boot = np.array(boot, dtype=float)
    print(f"bootstrap unique-label pairs: {len(boot)}")

    # 許容差は図自体の歪み（計里画方格子と経緯度の差、最大~200px）を吸収できるよう広めに取る
    rng = np.random.default_rng(42)
    best_inliers = -1
    best_params = None
    n = len(boot)
    bx, by, bu, bv = boot[:, 0], boot[:, 1], boot[:, 2], boot[:, 3]
    for _ in range(40000):
        i = int(rng.integers(n))
        j = int(rng.integers(n))
        k = int(rng.integers(n))
        du = bu[j] - bu[i]
        dv = bv[k] - bv[i]
        if abs(du) < 6000 or abs(dv) < 5000:
            continue
        a = du / (bx[j] - bx[i]) if abs(bx[j] - bx[i]) > 1e-9 else 0.0
        c = dv / (by[k] - by[i]) if abs(by[k] - by[i]) > 1e-9 else 0.0
        if not (5.0 < a < 10.0 and 5.0 < c < 10.0):
            continue
        b = bu[i] - a * bx[i]
        d = bv[i] - c * by[i]
        pred_x = a * bx + b
        pred_y = c * by + d
        dist = np.hypot(pred_x - bu, pred_y - bv)
        n_in = int((dist < RANSAC_TOL_DB).sum())
        if n_in > best_inliers:
            best_inliers = n_in
            best_params = (a, b, c, d)
    print(f"RANSAC inliers: {best_inliers}/{n}")
    if best_params is None:
        raise RuntimeError("RANSAC failed to find an affine model")

    # RANSAC 内点で最小二乗精緻化（2回）
    params = best_params
    for _ in range(2):
        pred = apply_affine(params, boot[:, :2])
        dist = np.hypot(pred[:, 0] - boot[:, 2], pred[:, 1] - boot[:, 3])
        inl = boot[dist < RANSAC_TOL_DB]
        params = fit_affine(inl[:, 0], inl[:, 1], inl[:, :2], inl[:, 2:])

    # 反復精緻化（許容差を段階的に狭める）
    for tol in (150.0, 90.0, 60.0, 60.0):
        pairs = match_labels(pdf_labels, db_records, params, tol)
        arr = np.array(pairs, dtype=float)
        params = fit_affine(arr[:, 0], arr[:, 1], arr[:, :2], arr[:, 2:])
        pred = apply_affine(params, arr[:, :2])
        res = np.hypot(pred[:, 0] - arr[:, 2], pred[:, 1] - arr[:, 3])
        print(f"tol={tol:.0f}px: pairs={len(arr)}, residual median={np.median(res):.1f}px, "
              f"p90={np.percentile(res, 90):.1f}px")
    # 最終: 外れ値を除いて再推定
    pairs = match_labels(pdf_labels, db_records, params, 60.0)
    arr = np.array(pairs, dtype=float)
    pred = apply_affine(params, arr[:, :2])
    res = np.hypot(pred[:, 0] - arr[:, 2], pred[:, 1] - arr[:, 3])
    keep = res < 60.0
    arr2 = arr[keep]
    params = fit_affine(arr2[:, 0], arr2[:, 1], arr2[:, :2], arr2[:, 2:])
    pred = apply_affine(params, arr2[:, :2])
    res2 = np.hypot(pred[:, 0] - arr2[:, 2], pred[:, 1] - arr2[:, 3])
    stats = {
        "pairs": int(len(arr2)),
        "residual_db_px": {
            "median": float(np.median(res2)),
            "mean": float(res2.mean()),
            "p90": float(np.percentile(res2, 90)),
            "max": float(res2.max()),
        },
    }
    return params, stats, None


# ---------------------------------------------------------------------------
# 4) 白ストローク抽出 -> 折れ線
# ---------------------------------------------------------------------------
def collect_white_paths():
    doc = fitz.open(PDF_PATH)
    page = doc[0]
    drawings = page.get_drawings()
    doc.close()

    seen = set()
    n_dup = n_margin = 0
    paths = []
    n_items_type = defaultdict(int)
    for d in drawings:
        col = d.get("color")
        if col is None or not all(c > 0.97 for c in col):
            continue
        if d.get("fill") is not None:
            continue
        r = d["rect"]
        cx, cy = (r.x0 + r.x1) / 2.0, (r.y0 + r.y1) / 2.0
        if not (MAP_RECT[0] <= cx <= MAP_RECT[2] and MAP_RECT[1] <= cy <= MAP_RECT[3]):
            n_margin += 1
            continue
        if in_rects(cx, cy, INSET_RECTS):
            n_margin += 1
            continue
        sig = path_signature(d)
        if sig in seen:
            n_dup += 1
            continue
        seen.add(sig)
        # 折れ線化（アイテム間の接続は「前アイテム終点との連続性」で判定）
        subpaths = []
        cur = []

        def px(p):
            return getattr(p, "x", getattr(p, "x0", 0.0))

        def py(p):
            return getattr(p, "y", getattr(p, "y0", 0.0))

        def flush():
            nonlocal cur
            if len(cur) >= 2:
                subpaths.append(cur)
            cur = []

        def add_pt(x, y):
            if cur and abs(x - cur[-1][0]) < 1e-9 and abs(y - cur[-1][1]) < 1e-9:
                return
            cur.append((x, y))

        last = None
        for item in d["items"]:
            n_items_type[item[0]] += 1
            if item[0] == "l":
                p1, p2 = item[1], item[2]
                start, end = (px(p1), py(p1)), (px(p2), py(p2))
            elif item[0] == "c":
                # 3次ベジェ: 始点で接続し、中点＋終点で近似
                p1, p2, p3, p4 = item[1], item[2], item[3], item[4]
                start = (px(p1), py(p1))
                end = (px(p4), py(p4))
                mid = ((start[0] + 3 * px(p2) + 3 * px(p3) + end[0]) / 8.0,
                       (start[1] + 3 * py(p2) + 3 * py(p3) + end[1]) / 8.0)
                if last is None or math.hypot(start[0] - last[0], start[1] - last[1]) > 0.05:
                    flush()
                add_pt(*start)
                add_pt(*mid)
                add_pt(*end)
                last = end
                continue
            elif item[0] == "re":
                flush()
                last = None
                continue
            else:
                continue
            if last is None or math.hypot(start[0] - last[0], start[1] - last[1]) > 0.05:
                flush()
            add_pt(*start)
            add_pt(*end)
            last = end
        flush()

        width = float(d.get("width") or 0.0)
        paths.append({
            "w": round(width, 3),
            "subpaths": subpaths,
        })
    print(f"white strokes in map: {len(paths)} (dup removed: {n_dup}, margin: {n_margin})")
    print(f"item types: {dict(n_items_type)}")
    return paths


def build_lines(paths):
    """部分パス -> RDP簡略化 -> (cls, pts) リスト。"""
    lines = []
    for p in paths:
        w = p["w"]
        cls = 0 if w >= 1.5 else 1 if w >= 0.9 else 2 if w >= 0.45 else 3
        for sp in p["subpaths"]:
            arr = np.array(sp, dtype=float)
            # 長さフィルタ
            seglen = np.hypot(np.diff(arr[:, 0]), np.diff(arr[:, 1]))
            if seglen.sum() < MIN_SUBPATH_PT:
                continue
            simp = rdp(arr, RDP_EPS_PT)
            lines.append({"cls": cls, "w": p["w"], "pts": simp})
    return lines


# ---------------------------------------------------------------------------
# 5) 経緯度変換
# ---------------------------------------------------------------------------
def make_pdf_to_wgs84(params):
    c_lon, c_lat = yangtu_geo.fit_georef()

    def to_wgs84(pts_pdf):
        db = apply_affine(params, pts_pdf)
        u = db[:, 0] / yangtu_geo.MAP_W - 0.5
        v = db[:, 1] / yangtu_geo.MAP_H - 0.5
        # yangtu_geo._design と同じ項目順: [1, v, v^2, u, u*v, u^2]
        cols = np.column_stack([
            np.ones_like(u), v, v * v, u, u * v, u * u,
        ])
        lon = cols @ c_lon
        lat = cols @ c_lat
        return lon, lat

    return to_wgs84


# ---------------------------------------------------------------------------
# 6) 出力
# ---------------------------------------------------------------------------
def write_outputs(lines, to_wgs84, params, georef_stats):
    feats = []
    js_lines = []
    n_out = 0
    for ln in lines:
        pts = ln["pts"]
        lon, lat = to_wgs84(pts)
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
            "properties": {"cls": ln["cls"], "w": ln["w"], "n": len(coords)},
            "geometry": {"type": "LineString", "coordinates": coords},
        })
        js_lines.append([ln["cls"], coords])
    print(f"lines georeferenced: {len(feats)} (dropped out-of-range: {n_out})")

    OUT_GEOJSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_GEOJSON.write_text(
        json.dumps({"type": "FeatureCollection", "features": feats}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    print(f"saved {OUT_GEOJSON.name} ({OUT_GEOJSON.stat().st_size/1024:.0f} KB)")

    # JSバンドル（座標は3桁に丸めて圧縮）
    parts = []
    for cls, coords in js_lines:
        flat = ",".join(f"{round(lo,3)} {round(la,3)}" for lo, la in coords)
        parts.append(f"[{cls},'{flat}']")
    js = (
        "// 『水経注図』本図 白線水系（東洋文庫水経注図データベース本図のベクター抽出・ジオリファレンス済み）\n"
        "// 形式: window.SUIKEICHUZU_HYDRO_LINES = [[cls, 'lon lat,lon lat,...'], ...]\n"
        "// cls: 0=太(幅>=1.5pt) 1=中(>=0.9) 2=細(>=0.45) 3=極細 / 座標は WGS84 (lon lat) 小数3桁\n"
        "window.SUIKEICHUZU_HYDRO_LINES=[\n" + ",\n".join(parts) + "\n];\n"
    )
    OUT_JS.write_text(js, encoding="utf-8")
    print(f"saved {OUT_JS.name} ({OUT_JS.stat().st_size/1024:.0f} KB)")

    # レポート
    cls_counts = defaultdict(int)
    for cls, _ in js_lines:
        cls_counts[cls] += 1
    n_pts = sum(len(c) for _, c in js_lines)
    a, b, c, d = params
    report = f"""# 『水経注図』白線水系 抽出・ジオリファレンスレポート

## 概要

- ソース: `全部入り/水経注図_合成.pdf`（東洋文庫『水経注図』DB本図のベクター合成版）
- 抽出: 白ストローク（RGB≈1,1,1）のパスを収集し、同一ジオメトリの重複描画を除去
- ジオリファレンス: PDFラベル ↔ DB地名ラベル（`index_river.json` 本図21,245点）の同名対応から
  PDF(pt)->DB(px) アフィンを推定し、`scripts/yangtu_geo.py` の制御点59点・2次多項式で WGS84 へ

## アフィン変換（PDF pt -> DB px）

```
db_x = {a:.6f} * pdf_x + {b:.3f}
db_y = {c:.6f} * pdf_y + {d:.3f}
```

- ラベル照合ペア: {georef_stats['pairs']:,}（ブートストラップ一意名1,135組＋RANSAC/反復精緻化、最終許容60px・残差60px以上を除外）
- 照合残差（DB px）: median {georef_stats['residual_db_px']['median']:.1f} / mean {georef_stats['residual_db_px']['mean']:.1f} / p90 {georef_stats['residual_db_px']['p90']:.1f} / max {georef_stats['residual_db_px']['max']:.1f}
- 参考: 1 DB px ≈ 0.078 km（DB→WGS84多項式自体の残差は LOO 中央値 15.1km、`verification/REPORT.md`）

## 抽出結果

- 線分（LineString）数: {len(feats):,} / 頂点総数: {n_pts:,}
- 線幅クラス: 0（太） {cls_counts[0]:,} / 1（中） {cls_counts[1]:,} / 2（細） {cls_counts[2]:,} / 3（極細） {cls_counts[3]:,}
- 簡略化: RDP {RDP_EPS_PT}pt（≈0.6km）

## 出力

- `geojson/suikeichuzu_hydro_dense.geojson`（WGS84・属性 cls/w/n）
- `js/suikeichuzu_hydro_lines.js`（WebGIS用バンドル・座標3桁）
- `verification/_cache/suikeichuzu_white_hydro_overlay.png`（抽出QAオーバーレイ）

## 既知の限界

- 『水経注図』自体の歪み（計里画方格子と経緯度の非線形差）により、局的に数十kmのズレがある
- 中原図オーバーレイ領域は本図より高精細な線が入るが、座標系は同一パラメータで接合済み
- 白線には河川のほか海岸線・湖岸・一部の記号線を含む（名称は付与していない）
"""
    OUT_REPORT.write_text(report, encoding="utf-8")
    print(f"saved {OUT_REPORT.name}")


def write_overlay(lines):
    """抽出QA: PDF描画に抽出線を赤で重畳。"""
    import pymupdf as fitz

    doc = fitz.open(PDF_PATH)
    page = doc[0]
    scale = 0.16
    mat = fitz.Matrix(scale, scale)
    pix = page.get_pixmap(matrix=mat, alpha=False)
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n).copy()
    doc.close()

    def draw(img, pts, color):
        h, w = img.shape[:2]
        for i in range(len(pts) - 1):
            x0, y0 = pts[i]
            x1, y1 = pts[i + 1]
            n = max(2, int(math.hypot(x1 - x0, y1 - y0) * scale * 1.5))
            for t in np.linspace(0, 1, n):
                xx = int(round((x0 + (x1 - x0) * t) * scale))
                yy = int(round((y0 + (y1 - y0) * t) * scale))
                if 0 <= yy < h and 0 <= xx < w:
                    img[yy, xx] = color

    for ln in lines:
        col = (230, 40, 40) if ln["cls"] <= 1 else (60, 110, 235)
        for sp in [ln["pts"]]:
            draw(img, sp, col)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    try:
        from PIL import Image

        Image.fromarray(img).save(OUT_OVERLAY)
        print(f"saved {OUT_OVERLAY.name}")
    except ImportError:
        import pymupdf as f2

        pw = f2.Pixmap(fitz.csRGB, fitz.IRect(0, 0, img.shape[1], img.shape[0]))
        pw.set_rect(pw.irect, (255, 255, 255))
        # fall back: save via bytes
        bytes_ = img.tobytes()
        pw2 = f2.Pixmap(f2.csRGB, img.shape[1], img.shape[0], bytes_, False)
        pw2.save(str(OUT_OVERLAY))
        print(f"saved {OUT_OVERLAY.name} (pymupdf)")


# ---------------------------------------------------------------------------
def main():
    print("== 1. PDF labels ==")
    pdf_labels = extract_pdf_labels()
    print(f"pdf labels: {len(pdf_labels)}")
    print("== 2. DB records ==")
    db_records = load_db_records()
    print(f"db records: {len(db_records)}")
    print("== 3. georeference ==")
    params, georef_stats, _ = georeference(pdf_labels, db_records)
    print("params:", [round(v, 6) for v in params])
    print("== 4. white strokes ==")
    paths = collect_white_paths()
    lines = build_lines(paths)
    total_pts = sum(len(l["pts"]) for l in lines)
    print(f"subpath lines after simplify: {len(lines)} / points {total_pts}")
    print("== 5. outputs ==")
    to_wgs84 = make_pdf_to_wgs84(params)
    write_outputs(lines, to_wgs84, params, georef_stats)
    write_overlay(lines)
    print("done.")


if __name__ == "__main__":
    main()
