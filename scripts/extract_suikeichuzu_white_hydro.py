#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
『水経注図』本図ベクターPDF（全体図_2.pdf / 中原図_2.pdf）から、名前付き
レイヤー「河川レイヤー統合」「河川レイヤー」「河川」の白線ストロークだけを
抽出し、WGS84 経緯度付き GeoJSON と WebGIS 用 JS バンドルを生成する。

処理の概要:
  1. 合成PDF（水経注図_合成.pdf）のテキストスパン（漢字地名ラベル）を抽出
  2. DBの地名座標（verification/_cache/index_river.json、全体図43890x38875px）
     と同名ラベルで対応付け、RANSAC＋最小二乗で PDF(pt) -> DB(px) アフィン変換を推定
  3. DB -> WGS84 は scripts/yangtu_geo.py の制御点59点・2次多項式を再利用
  4. ソースPDFをレイヤー名で絞り込み（拡大図はりつけ等は除外）、
     merge_suikeichuzu_pdf.py と同じアフィン変換で合成PDF座標へ写像。
     中原図は合成時の3パッチ矩形の内側、全体図はその外側だけを可視領域として
     ジオメトリをクリップ（クリップ外の幽霊パス・3重複を除去）
  5. 部分パスごとに折れ線化 -> RDP 簡略化 -> 経緯度変換
  6. GeoJSON / JS バンドル / QAオーバーレイPNG / レポートを出力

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
ZENTAI_PDF = BASE_DIR / "全部入り" / "全体図_2.pdf"
CHUGEN_PDF = BASE_DIR / "全部入り" / "中原図_2.pdf"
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
# 抽出ではこの矩形の内側が中原図の可視領域、外側が全体図の可視領域になる。
CHUGEN_PATCHES = [
    (3162.84, 1661.54, 4442.60, 1829.67),
    (3162.84, 1829.67, 3773.86, 2281.17),
    (1827.42, 2112.26, 3162.84, 2281.17),
]

# 中原図 pt -> 全体図 pt のアフィン変換（merge_suikeichuzu_pdf.py と同一）
CHUGEN_SCALE_X = 334.650 / 623.41375
CHUGEN_SCALE_Y = 225.2866667 / 449.6933333
CHUGEN_ORIGIN_X = 1795.48 - 162.18 * CHUGEN_SCALE_X
CHUGEN_ORIGIN_Y = 1633.33 - 165.86 * CHUGEN_SCALE_Y

# 抽出対象のレイヤー名。拡大図はりつけ・海岸線・長城などは含めない。
HYDRO_LAYERS = {"河川レイヤー統合", "河川レイヤー", "河川"}
WALL_LAYER = "長城"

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
# 4) レイヤー限定ストローク抽出 -> 折れ線（可視領域クリップ付き）
# ---------------------------------------------------------------------------
def _px(p):
    return getattr(p, "x", getattr(p, "x0", 0.0))


def _py(p):
    return getattr(p, "y", getattr(p, "y0", 0.0))


def drawing_to_subpaths(d: dict) -> list[list[tuple[float, float]]]:
    """drawing の items を連続する部分パス（点列）に変換する。

    ベジェは始点・t=0.5 中点・終点で近似（従来と同じ）。
    """
    subpaths: list[list[tuple[float, float]]] = []
    cur: list[tuple[float, float]] = []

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
    for item in d.get("items", []):
        if item[0] == "l":
            p1, p2 = item[1], item[2]
            start, end = (_px(p1), _py(p1)), (_px(p2), _py(p2))
        elif item[0] == "c":
            p1, p2, p3, p4 = item[1], item[2], item[3], item[4]
            start = (_px(p1), _py(p1))
            end = (_px(p4), _py(p4))
            mid = ((start[0] + 3 * _px(p2) + 3 * _px(p3) + end[0]) / 8.0,
                   (start[1] + 3 * _py(p2) + 3 * _py(p3) + end[1]) / 8.0)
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
    return subpaths


def _merge_intervals(ivals):
    out = []
    for a, b in sorted(ivals):
        if b <= a + 1e-12:
            continue
        if out and a <= out[-1][1] + 1e-9:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def _segment_inside_intervals(p0, p1, rects):
    """線分 p0-p1 のうち rects の和集合の内側にある t 区間（0..1）。"""
    x0, y0 = p0
    x1, y1 = p1
    dx, dy = x1 - x0, y1 - y0
    res = []
    for rx0, ry0, rx1, ry1 in rects:
        t0, t1 = 0.0, 1.0
        ok = True
        for p, q in ((-dx, x0 - rx0), (dx, rx1 - x0), (-dy, y0 - ry0), (dy, ry1 - y0)):
            if abs(p) < 1e-12:
                if q < 0:
                    ok = False
                    break
            else:
                r = q / p
                if p < 0:
                    if r > t1:
                        ok = False
                        break
                    if r > t0:
                        t0 = r
                else:
                    if r < t0:
                        ok = False
                        break
                    if r < t1:
                        t1 = r
        if ok and t1 > t0 + 1e-12:
            res.append((max(0.0, t0), min(1.0, t1)))
    return _merge_intervals(res)


def _complement_intervals(ivals):
    out = []
    cur = 0.0
    for a, b in ivals:
        if a > cur + 1e-9:
            out.append((cur, a))
        cur = max(cur, b)
    if cur < 1.0 - 1e-9:
        out.append((cur, 1.0))
    return out


def _clip_polyline(poly, rects, keep_inside: bool):
    if len(poly) < 2:
        return []
    out: list[list[tuple[float, float]]] = []
    cur: list[tuple[float, float]] = []

    def flush():
        nonlocal cur
        if len(cur) >= 2:
            clean = [cur[0]]
            for p in cur[1:]:
                if abs(p[0] - clean[-1][0]) > 1e-9 or abs(p[1] - clean[-1][1]) > 1e-9:
                    clean.append(p)
            if len(clean) >= 2:
                out.append(clean)
        cur = []

    for i in range(len(poly) - 1):
        p0 = poly[i]
        p1 = poly[i + 1]
        dx = p1[0] - p0[0]
        dy = p1[1] - p0[1]
        ivals = _segment_inside_intervals(p0, p1, rects)
        if not keep_inside:
            ivals = _complement_intervals(ivals)
        if not ivals:
            flush()
            continue
        for j, (ta, tb) in enumerate(ivals):
            pa = (p0[0] + dx * ta, p0[1] + dy * ta)
            pb = (p0[0] + dx * tb, p0[1] + dy * tb)
            if j == 0 and ta <= 1e-9 and cur:
                if abs(cur[-1][0] - p0[0]) > 1e-6 or abs(cur[-1][1] - p0[1]) > 1e-6:
                    flush()
            else:
                flush()
            if not cur:
                cur.append(pa)
            elif abs(cur[-1][0] - pa[0]) > 1e-9 or abs(cur[-1][1] - pa[1]) > 1e-9:
                cur.append(pa)
            if abs(cur[-1][0] - pb[0]) > 1e-9 or abs(cur[-1][1] - pb[1]) > 1e-9:
                cur.append(pb)
        if ivals[-1][1] < 1.0 - 1e-9:
            flush()
    flush()
    return out


def clip_subpaths(subpaths, rects, keep_inside: bool):
    out = []
    for sp in subpaths:
        out.extend(_clip_polyline(sp, rects, keep_inside))
    return out


def transform_subpaths(subpaths, sx: float, sy: float, ox: float, oy: float):
    return [[(ox + x * sx, oy + y * sy) for x, y in sp] for sp in subpaths]


def subpaths_signature(subpaths) -> tuple | None:
    pts = [p for sp in subpaths for p in sp]
    if not pts:
        return None
    return (
        round(pts[0][0], 1), round(pts[0][1], 1),
        round(pts[-1][0], 1), round(pts[-1][1], 1),
        len(pts), round(sum(p[0] for p in pts), 1), round(sum(p[1] for p in pts), 1),
    )


def _visible_center(r, transform):
    if transform is None:
        return (r.x0 + r.x1) / 2.0, (r.y0 + r.y1) / 2.0
    sx, sy, ox, oy = transform
    return ox + (r.x0 + r.x1) / 2.0 * sx, oy + (r.y0 + r.y1) / 2.0 * sy


def collect_white_paths():
    """河川レイヤーの白ストロークをソースPDFから抽出する。

    - 全体図_2.pdf: `河川レイヤー統合` / `河川` レイヤー。中原図パッチ矩形の外側だけ残す。
    - 中原図_2.pdf: `河川レイヤー` / `河川` レイヤー。全体図座標へ変換し、パッチ矩形の
      内側だけ残す（合成PDFのクリップ外コピー3重複を避けるため）。
    - `拡大図はりつけ` など他のレイヤーは抽出しない。
    """
    stats = defaultdict(int)
    seen = set()
    paths = []
    items_type = defaultdict(int)
    sources = [
        ("zentai", ZENTAI_PDF, {"河川レイヤー統合", "河川"}, False, None),
        ("chugen", CHUGEN_PDF, {"河川レイヤー", "河川"}, True,
         (CHUGEN_SCALE_X, CHUGEN_SCALE_Y, CHUGEN_ORIGIN_X, CHUGEN_ORIGIN_Y)),
    ]
    for src_name, pdf_path, allowed_layers, keep_inside, xf in sources:
        doc = fitz.open(pdf_path)
        page = doc[0]
        drawings = page.get_drawings(extended=True)
        doc.close()
        for d in drawings:
            layer = d.get("layer")
            if layer not in allowed_layers:
                continue
            if d.get("type") != "s":
                continue
            if d.get("fill") is not None:
                continue
            col = d.get("color")
            if col is None or not all(c > 0.97 for c in col):
                continue
            r = d.get("rect")
            if r is None:
                continue
            cx, cy = _visible_center(r, xf)
            if not (MAP_RECT[0] <= cx <= MAP_RECT[2] and MAP_RECT[1] <= cy <= MAP_RECT[3]):
                stats[f"{src_name}:margin_out"] += 1
                continue
            if in_rects(cx, cy, INSET_RECTS):
                stats[f"{src_name}:inset"] += 1
                continue
            subpaths = drawing_to_subpaths(d)
            for item in d.get("items", []):
                items_type[item[0]] += 1
            if xf is not None:
                subpaths = transform_subpaths(subpaths, *xf)
            subpaths = clip_subpaths(subpaths, CHUGEN_PATCHES, keep_inside=keep_inside)
            subpaths = [sp for sp in subpaths if len(sp) >= 2]
            if not subpaths:
                stats[f"{src_name}:clipped_out"] += 1
                continue
            sig = subpaths_signature(subpaths)
            if sig in seen:
                stats[f"{src_name}:dup"] += 1
                continue
            seen.add(sig)
            paths.append({
                "w": round(float(d.get("width") or 0.0), 3),
                "subpaths": subpaths,
                "src": src_name,
                "layer": layer,
            })
            stats[f"{src_name}:{layer}:drawings"] += 1
    print(f"white strokes from river layers: {len(paths)}")
    for k in sorted(stats):
        print(f"  {k}: {stats[k]}")
    print(f"item types: {dict(items_type)}")
    return paths, dict(stats)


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
def write_outputs(lines, to_wgs84, params, georef_stats, extract_stats=None):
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
        "// 『水経注図』本図 白線水系（本図ベクター抽出・ジオリファレンス済み）\n"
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
    extract_stats = extract_stats or {}
    kept_layers = " / ".join(
        f"{k.rsplit(':', 2)[0]} {k.rsplit(':', 2)[1]}: {v:,}"
        for k, v in sorted(extract_stats.items())
        if k.endswith(":drawings")
    )
    report = f"""# 『水経注図』白線水系 抽出・ジオリファレンスレポート

## 概要

- ソース: `全部入り/全体図_2.pdf`・`全部入り/中原図_2.pdf`（ベクターPDF、名前付きレイヤー付き）
  ※ラベル抽出・QA描画には `全部入り/水経注図_合成.pdf` を使用
- 抽出: 白ストローク（RGB≈1,1,1）のうち、河川レイヤー（`河川レイヤー統合` / `河川レイヤー` / `河川`）だけを収集。
  `拡大図はりつけ`・`長城`・`海岸線`など他レイヤーは除外
- 可視領域: 合成PDFと同じアフィン変換で全体図座標へ写像し、中原図は合成時の3パッチ矩形の内側、
  全体図はその外側だけにジオメトリをクリップ（クリップ外の幽霊パス・重複コピーを除去）
- 抽出内訳（クリップ後・重複除去後）: {kept_layers}
- 可視領域外除外: 全体図パッチ矩形内 {extract_stats.get('zentai:clipped_out', 0):,} / 中原図パッチ矩形外 {extract_stats.get('chugen:clipped_out', 0):,} / 全体図インセット内 {extract_stats.get('zentai:inset', 0):,}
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
- 抽出対象は河川レイヤーの白ストロークで、河川のほか一部の湖岸・水部の辺を含む（名称は付与していない）
- 長城レイヤーは白線水系に含めない（別レイヤー `geojson/suikeichuzu_wall.geojson` として抽出）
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
    paths, extract_stats = collect_white_paths()
    lines = build_lines(paths)
    total_pts = sum(len(l["pts"]) for l in lines)
    print(f"subpath lines after simplify: {len(lines)} / points {total_pts}")
    print("== 5. outputs ==")
    to_wgs84 = make_pdf_to_wgs84(params)
    write_outputs(lines, to_wgs84, params, georef_stats, extract_stats)
    write_overlay(lines)
    print("done.")


if __name__ == "__main__":
    main()
