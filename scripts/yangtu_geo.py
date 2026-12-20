#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
東洋文庫水経注図DB（楊守敬・熊会貞『水経注図』1905）「本図」のジオリファレンスと読み込み。

全体図（43890x38875px）上の地名矩形中心を、制御点59点による2次多項式で WGS84 経緯度へ変換する。
scripts/03_build_geo_and_bundle.py（注文スポットの図座標割当）と
scripts/04_verify_against_yangtu.py（照合・検証）で共用する。
"""
from __future__ import annotations

import json
import math
import ssl
import urllib.request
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
    c_lon, c_lat = fit_georef()
    lons, lats = apply_georef(c_lon, c_lat, [d["_px"] for d in main], [d["_py"] for d in main])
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
