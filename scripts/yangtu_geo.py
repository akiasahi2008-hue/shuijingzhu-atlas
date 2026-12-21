#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
東洋文庫水経注図DB（楊守敬・熊会貞『水経注図』1905）「本図」のジオリファレンスと読み込み。

全体図（43890x38875px）上の地名矩形中心を、制御点59点による2次多項式で WGS84 経緯度へ変換する。
さらに山東半島東部の系統的な東偏移（2次多項式のみでは中央値十数km・最大30km超）を補正するため、
山東の主要24地点を追加制御点とした残差場（thin-plate spline）を推定し、山東周辺の余弦窓内にのみ
局所補正として加算する（窓外は従来の2次多項式のまま）。
scripts/03_build_geo_and_bundle.py（注文スポットの図座標割当）・
scripts/04_verify_against_yangtu.py（照合・検証）・
白線水系／長城抽出スクリプト（DB px -> WGS84）で共用する。
"""
from __future__ import annotations

import json
import math
import ssl
import urllib.request
from functools import lru_cache
from pathlib import Path

import numpy as np

BASE_DIR = Path(__file__).resolve().parent.parent
CACHE_PATH = BASE_DIR / "verification" / "_cache" / "index_river.json"

INDEX_URL = "https://toyobunko-lab.jp/app/suikeichuzu/data/index_river.json"
INDEX_MAIN_SUFFIX = "/main/manifest.json"   # 「本図（全体図）」
MAP_W, MAP_H = 43890, 38875                   # 全体図 canvas のピクセル寸法
POLY_DEG = 2

# ---------------------------------------------------------------------------
# ジオリファレンス制御点: (名前, 全体図px, 全体図py, 経度, 緯度, 備考)
# 図の「朱」＝清代（現代）の府県城を主に使用。座標は現在の市街地・旧城内。
# ---------------------------------------------------------------------------
CONTROL_POINTS = [
    ("京師(順天)", 28500, 6311, 116.40, 39.90, "Beijing"),
    ("天津", 29396, 7522, 117.20, 39.13, "Tianjin"),
    ("保定", 28455, 7726, 115.48, 38.87, "Baoding"),
    ("大同", 24715, 6096, 113.30, 40.09, "Datong"),
    ("太原(晉陽)", 23580, 9673, 112.55, 37.87, "Taiyuan"),
    ("濟南", 29454, 11320, 117.12, 36.65, "Jinan"),
    ("青州", 31236, 11357, 118.48, 36.70, "Qingzhou"),
    ("臨淄", 31060, 11002, 118.31, 36.83, "Linzi"),
    ("洛陽", 23373, 14394, 112.45, 34.62, "Luoyang (modern, Zhu)"),
    ("長安", 18940, 15106, 108.95, 34.27, "Xi'an (modern, Zhu)"),
    ("咸陽", 18561, 14998, 108.71, 34.33, "Xianyang"),
    ("華陰", 20299, 14611, 110.09, 34.57, "Huayin"),
    ("扶風", 17570, 14980, 107.87, 34.36, "Fufeng"),
    ("平陽", 22385, 12279, 111.52, 36.08, "Linfen"),
    ("長子", 23902, 12335, 112.88, 36.12, "Changzi"),
    ("鉅鹿", 26909, 10542, 115.03, 37.22, "Julu"),
    ("信都", 27508, 9909, 115.58, 37.55, "Jizhou"),
    ("盧奴", 26836, 8525, 114.99, 38.52, "Dingzhou"),
    ("涿", 27986, 7041, 115.97, 39.49, "Zhuozhou"),
    ("開封", 26126, 14149, 114.31, 34.80, "Kaifeng (Zhu)"),
    ("徐州(彭城)", 29681, 15081, 117.19, 34.26, "Xuzhou"),
    ("曲阜", 29530, 12870, 116.99, 35.58, "Qufu"),
    ("郯", 31240, 14377, 118.35, 34.60, "Tancheng"),
    ("陳", 26684, 15754, 114.87, 33.73, "Huaiyang"),
    ("譙", 27767, 15647, 115.78, 33.87, "Bozhou"),
    ("安慶", 29376, 20617, 117.05, 30.53, "Anqing"),
    ("合肥", 29530, 18872, 117.28, 31.86, "Hefei"),
    ("揚州(廣陵)", 32073, 17973, 119.42, 32.39, "Yangzhou"),
    ("壽春", 28816, 17778, 116.78, 32.58, "Shouxian"),
    ("杭州", 33459, 21288, 120.16, 30.27, "Hangzhou"),
    ("上海", 34728, 19892, 121.47, 31.23, "Shanghai"),
    ("蘇州", 33727, 19494, 120.62, 31.30, "Suzhou"),
    ("會稽(山陰)", 33943, 21559, 120.58, 30.00, "Shaoxing"),
    ("武昌", 25493, 20758, 114.30, 30.55, "Wuchang"),
    ("江陵", 22674, 21135, 112.19, 30.35, "Jingzhou"),
    ("長沙", 23523, 24496, 112.94, 28.23, "Changsha"),
    ("南昌", 27675, 23846, 115.86, 28.68, "Nanchang"),
    ("廬陵", 26287, 26169, 114.99, 27.11, "Ji'an"),
    ("武陵(臨沅)", 21707, 23278, 111.69, 29.03, "Changde"),
    ("零陵", 21669, 27735, 111.61, 26.22, "Yongzhou"),
    ("桂陽", 24012, 28561, 113.01, 25.77, "Chenzhou"),
    ("成都", 12256, 20678, 104.07, 30.66, "Chengdu"),
    ("梓潼", 13950, 19241, 105.17, 31.64, "Zitong"),
    ("重慶", 15342, 22205, 106.55, 29.56, "Chongqing"),
    ("漢中(南鄭)", 16544, 17192, 107.02, 33.07, "Hanzhong"),
    ("犍為", 11871, 23203, 103.77, 29.55, "Leshan"),
    ("貴陽", 14815, 27060, 106.63, 26.65, "Guiyang"),
    ("昆明", 9469, 29344, 102.71, 25.04, "Kunming"),
    ("桂林", 19797, 29215, 110.29, 25.27, "Guilin"),
    ("廣州", 23381, 32281, 113.26, 23.13, "Guangzhou"),
    ("蒼梧", 20462, 31771, 111.28, 23.48, "Wuzhou"),
    ("合浦", 17841, 34610, 109.20, 21.66, "Hepu"),
    ("蘭州", 12877, 12231, 103.83, 36.06, "Lanzhou"),
    ("金城(古)", 12599, 12269, 103.83, 36.06, "Lanzhou (ancient)"),
    ("西寧", 10321, 11452, 101.78, 36.62, "Xining"),
    ("敦煌", 3921, 7013, 94.66, 40.14, "Dunhuang"),
    ("張掖", 9559, 7734, 100.45, 38.93, "Zhangye"),
    ("武威", 10969, 8573, 102.63, 37.93, "Wuwei"),
    ("平壤", 40064, 7723, 125.75, 39.03, "Pyongyang"),
]

# ---------------------------------------------------------------------------
# 山東の局所補正（方針B2）: 追加制御点24点（全体図px, py, 経度, 緯度）
# 図の「朱」＝清代の府県城ラベルを現代の市街地・旧城座標に対応付けたもの。
# base2 の予測との残差を thin-plate spline で補間し、山東周辺の窓内だけに加える。
# 追加制御点の座標自体は精度優先で据え置き、検証値は local_correction_validation() を参照。
# ---------------------------------------------------------------------------
LOCAL_CONTROL_POINTS = [
    ("登州", 34093.5, 9640.0, 120.76, 37.81),
    ("萊州", 33177.5, 10596.5, 119.94, 37.18),
    ("煙臺", 34845.0, 9879.5, 121.39, 37.54),
    ("棲霞", 34360.5, 10506.0, 120.83, 37.30),
    ("萊陽", 34219.5, 10856.0, 120.71, 36.98),
    ("平度", 33283.0, 11306.5, 119.96, 36.79),
    ("即墨", 33917.5, 11830.5, 120.45, 36.39),
    ("膠", 33326.5, 11978.0, 120.03, 36.26),
    ("高密", 33036.0, 11888.5, 119.75, 36.38),
    ("諸城", 32813.0, 12393.5, 119.41, 36.00),
    ("日照", 32765.5, 13278.5, 119.53, 35.42),
    ("文登", 35898.5, 10596.5, 122.06, 37.20),
    ("壽光", 31602.0, 10989.0, 118.79, 36.86),
    ("昌樂", 31782.0, 11230.0, 118.83, 36.69),
    ("昌邑", 32424.0, 11122.0, 119.40, 36.86),
    ("安邱", 32494.0, 11879.0, 119.20, 36.44),
    ("莒州(図ラベル莒)", 32057.0, 13120.0, 118.84, 35.58),
    ("沂州", 31157.0, 13802.0, 118.35, 35.05),
    ("泰安(2ラベルの中間)", 29511.5, 12007.5, 117.09, 36.19),
    ("兗州", 29221.0, 12869.0, 116.83, 35.55),
    ("曹州", 27351.0, 13432.0, 115.48, 35.24),
    ("東昌", 28000.0, 11520.0, 115.99, 36.45),
    ("武定", 29962.0, 9973.0, 117.51, 37.49),
    ("臨清", 27813.0, 11004.0, 115.73, 36.84),
]

# 局所補正の設定（B2検証時の値）
LOCAL_SMOOTHING = 0.01        # TPS のスムージング（残差場は滑らかに保つ）
_LOCAL_NORM = (120.0, 36.0, 3.0)          # TPS 入力の正規化 (lon0, lat0, scale)
LOCAL_WINDOW = {
    "center": (120.4, 36.4),
    "inner_halfwidth": (1.8, 1.5),        # 窓の内側（重み1）
    "outer_halfwidth": (2.8, 2.4),        # 窓の外側（重み0へ余弦テーパ）
}


def haversine_km(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def _design(px, py, deg=POLY_DEG):
    x = np.asarray(px, dtype=float) / MAP_W - 0.5
    y = np.asarray(py, dtype=float) / MAP_H - 0.5
    cols = []
    for i in range(deg + 1):
        for j in range(deg + 1 - i):
            cols.append(x ** i * y ** j)
    return np.array(cols).T


def fit_georef(controls=CONTROL_POINTS, deg=POLY_DEG):
    px = [c[1] for c in controls]
    py = [c[2] for c in controls]
    lon = np.array([c[3] for c in controls], dtype=float)
    lat = np.array([c[4] for c in controls], dtype=float)
    a = _design(px, py, deg)
    c_lon, *_ = np.linalg.lstsq(a, lon, rcond=None)
    c_lat, *_ = np.linalg.lstsq(a, lat, rcond=None)
    return c_lon, c_lat


def apply_georef(c_lon, c_lat, px, py, deg=POLY_DEG):
    a = _design(px, py, deg)
    return a @ c_lon, a @ c_lat


def _fit_local_rbf(extra_controls=LOCAL_CONTROL_POINTS, smooth=LOCAL_SMOOTHING):
    """base2 の予測残差 (extra_controls) を TPS で補間する残差場を返す。"""
    from scipy.interpolate import RBFInterpolator

    c_lon, c_lat = fit_georef()
    train = list(CONTROL_POINTS) + list(extra_controls)
    px = np.array([c[1] for c in train], dtype=float)
    py = np.array([c[2] for c in train], dtype=float)
    lon = np.array([c[3] for c in train], dtype=float)
    lat = np.array([c[4] for c in train], dtype=float)
    plo, pla = apply_georef(c_lon, c_lat, px, py)
    res = np.column_stack([lon - plo, lat - pla])
    l0, a0, sc = _LOCAL_NORM
    x = np.column_stack([(plo - l0) / sc, (pla - a0) / sc])
    return RBFInterpolator(x, res, kernel="thin_plate_spline", smoothing=smooth)


@lru_cache(maxsize=1)
def _cached_local_rbf():
    return _fit_local_rbf()


def _local_delta_rbf(rbf, lon, lat):
    lon = np.atleast_1d(np.asarray(lon, dtype=float))
    lat = np.atleast_1d(np.asarray(lat, dtype=float))
    l0, a0, sc = _LOCAL_NORM
    x = np.column_stack([(lon - l0) / sc, (lat - a0) / sc])
    d = rbf(x)
    cx, cy = LOCAL_WINDOW["center"]
    ix, iy = LOCAL_WINDOW["inner_halfwidth"]
    ox, oy = LOCAL_WINDOW["outer_halfwidth"]
    wx = np.clip((ox - np.abs(lon - cx)) / (ox - ix), 0.0, 1.0)
    wy = np.clip((oy - np.abs(lat - cy)) / (oy - iy), 0.0, 1.0)
    w = np.minimum(wx, wy)
    w = 0.5 - 0.5 * np.cos(np.pi * w)
    return d[:, 0] * w, d[:, 1] * w


def local_correction_delta(lon, lat):
    """base2 の WGS84 座標に対し、山東周辺の窓内だけ局所補正量 (dlon, dlat) を返す。"""
    return _local_delta_rbf(_cached_local_rbf(), lon, lat)


def db_to_wgs84(px, py):
    """DB px を base2（59点・2次）→ 山東局所補正（B2）の順で WGS84 へ変換する。"""
    c_lon, c_lat = fit_georef()
    lon, lat = apply_georef(c_lon, c_lat, px, py)
    dlon, dlat = local_correction_delta(lon, lat)
    return lon + dlon, lat + dlat


def _km_summary(vals):
    v = np.asarray(vals, dtype=float)
    return {
        "median": round(float(np.median(v)), 1),
        "mean": round(float(v.mean()), 1),
        "p90": round(float(np.percentile(v, 90)), 1),
        "max": round(float(v.max()), 1),
    }


def local_correction_validation(main_pts=None, extra_controls=LOCAL_CONTROL_POINTS, smooth=LOCAL_SMOOTHING):
    """山東局所補正（追加24点＋窓付きTPS）の検証値。base2 の georef_validation とは別に返す。"""
    c_lon, c_lat = fit_georef()
    rbf = _fit_local_rbf(extra_controls, smooth)

    def corrected(px, py, rbf_obj=rbf):
        blo, bla = apply_georef(c_lon, c_lat, px, py)
        dlo, dla = _local_delta_rbf(rbf_obj, blo, bla)
        return blo + dlo, bla + dla

    # 追加制御点の訓練残差と LOO（1点ずつ除いて残差場を再推定）
    px = [c[1] for c in extra_controls]
    py = [c[2] for c in extra_controls]
    tr_lon = [c[3] for c in extra_controls]
    tr_lat = [c[4] for c in extra_controls]
    plo, pla = corrected(px, py)
    train = [haversine_km(tr_lon[i], tr_lat[i], float(plo[i]), float(pla[i])) for i in range(len(extra_controls))]
    loo = []
    for k, c in enumerate(extra_controls):
        sub = [x for i, x in enumerate(extra_controls) if i != k]
        r2 = _fit_local_rbf(sub, smooth)
        a, b = corrected([c[1]], [c[2]], r2)
        loo.append(haversine_km(c[3], c[4], float(a[0]), float(b[0])))

    out = {
        "method": "base2 + 山東局所残差補正（thin-plate spline, 余弦窓）",
        "date": "2026-12-21",
        "extra_controls": len(extra_controls),
        "smoothing": smooth,
        "window": {
            "center": list(LOCAL_WINDOW["center"]),
            "inner_halfwidth_deg": list(LOCAL_WINDOW["inner_halfwidth"]),
            "outer_halfwidth_deg": list(LOCAL_WINDOW["outer_halfwidth"]),
            "taper": "cosine",
        },
        "extra_controls_train_km": _km_summary(train),
        "extra_controls_loo_km": _km_summary(loo),
        "note": "追加制御点24点（清代山東主要府県城ラベル↔現代市街地）での訓練残差・LOO。窓外は base2 のまま。",
    }
    if main_pts is not None and len(main_pts):
        mpx = [d["_px"] for d in main_pts]
        mpy = [d["_py"] for d in main_pts]
        blo, bla = apply_georef(c_lon, c_lat, mpx, mpy)
        nlo, nla = corrected(mpx, mpy)
        shift = [haversine_km(blo[i], bla[i], float(nlo[i]), float(nla[i])) for i in range(len(mpx))]
        sh = np.asarray(shift)
        out["main_records_shift_vs_base_km"] = {
            **_km_summary(sh),
            "p99": round(float(np.percentile(sh, 99)), 1),
            "gt_5km_pct": round(float((sh > 5).mean() * 100), 1),
            "gt_10km_pct": round(float((sh > 10).mean() * 100), 1),
        }
    return out


def georef_validation(controls=CONTROL_POINTS, deg=POLY_DEG):
    px = [c[1] for c in controls]
    py = [c[2] for c in controls]
    lon = [c[3] for c in controls]
    lat = [c[4] for c in controls]
    c_lon, c_lat = fit_georef(controls, deg)
    pl, pt = apply_georef(c_lon, c_lat, px, py, deg)
    res = np.array([haversine_km(lon[i], lat[i], pl[i], pt[i]) for i in range(len(controls))])
    loo = []
    for k in range(len(controls)):
        sub = [c for i, c in enumerate(controls) if i != k]
        cl2, ct2 = fit_georef(sub, deg)
        a, b = apply_georef(cl2, ct2, [px[k]], [py[k]], deg)
        loo.append(haversine_km(lon[k], lat[k], float(a[0]), float(b[0])))
    loo = np.array(loo)
    return {
        "n_controls": len(controls),
        "polynomial_degree": deg,
        "train_km": {"median": round(float(np.median(res)), 1), "mean": round(float(res.mean()), 1), "max": round(float(res.max()), 1)},
        "loo_km": {"median": round(float(np.median(loo)), 1), "mean": round(float(loo.mean()), 1), "max": round(float(loo.max()), 1)},
    }


def load_index() -> list[dict]:
    cache = CACHE_PATH
    if not cache.exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        ctx = ssl._create_unverified_context()
        req = urllib.request.Request(INDEX_URL, headers={"User-Agent": "Mozilla/5.0"})
        print(f"Downloading {INDEX_URL} ...")
        with urllib.request.urlopen(req, timeout=180, context=ctx) as r:
            cache.write_bytes(r.read())
    return json.loads(cache.read_text(encoding="utf-8"))


def parse_main_records(data: list[dict]) -> list[dict]:
    main = []
    for d in data:
        if not d["manifest"].endswith(INDEX_MAIN_SUFFIX):
            continue
        x, y, w, h = [int(v) for v in d["member"].split("xywh=")[1].split(",")]
        d["_px"] = x + w / 2.0
        d["_py"] = y + h / 2.0
        main.append(d)
    lons, lats = db_to_wgs84([d["_px"] for d in main], [d["_py"] for d in main])
    for d, lo, la in zip(main, lons, lats):
        d["lon"] = round(float(lo), 4)
        d["lat"] = round(float(la), 4)
        d["ink"] = "/".join(d.get("墨朱", []))
        d["vols"] = set("/".join(d.get("水経注：巻", [])).split("/"))
        d["waters"] = "/".join(d.get("水名", []))
        d["cat"] = "/".join(d.get("分類", []))
    return main


def load_main_toponyms() -> list[dict]:
    """本図の全地名レコード（ジオリファレンス済み）を返す。"""
    return parse_main_records(load_index())
