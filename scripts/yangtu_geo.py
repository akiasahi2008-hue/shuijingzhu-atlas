#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
東洋文庫水経注図DB（楊守敬・熊会貞『水経注図』1905）「本図」のジオリファレンスと読み込み。

全体図（43890x38875px）上の地名矩形中心を、制御点59点による2次多項式で WGS84 経緯度へ変換する。
さらに次の2地域の系統的な偏移を補正するため、清代の府県城ラベルを追加制御点とした残差場
（thin-plate spline）を推定し、それぞれの余弦窓内にのみ局所補正として加算する
（窓外は従来の2次多項式のまま。2つの窓は重ならない）。
  - 山東半島東部: 追加24点（base2 の東偏移を補正）
  - 中原〜淮北（開封・曲阜・陳周辺）: 追加59点（base2 の +20〜29km 東偏移を補正）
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
    ("保定(保定府)", 27509.5, 7866.5, 115.48, 38.87, "Baoding (Qing Baoding Fu)"),
    ("大同", 24715, 6096, 113.30, 40.09, "Datong"),
    ("太原(陽曲)", 23718.5, 9524.5, 112.55, 37.87, "Taiyuan (Qing Taiyuan Fu / Yangqu)"),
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
    ("桂陽(汝城)", 24012.5, 28561.0, 113.685, 25.552, "Rucheng (Qing Guiyang Xian)"),
    ("成都", 12256, 20678, 104.07, 30.66, "Chengdu"),
    ("梓潼", 13950, 19241, 105.17, 31.64, "Zitong"),
    ("重慶", 15342, 22205, 106.55, 29.56, "Chongqing"),
    ("漢中(南鄭)", 16544, 17192, 107.02, 33.07, "Hanzhong"),
    ("犍為", 11871.0, 23203.0, 103.95, 29.21, "Qianwei (Qing Qianwei Xian)"),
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

# ---------------------------------------------------------------------------
# 中原〜淮北（開封・曲阜・陳周辺）の局所補正: 追加制御点59点（全体図px, py, 経度, 緯度）
# 図の「朱」＝清代の府県城ラベルを現代の市街地・旧県城座標に対応付けたもの。
# base2 はこの帯域（概ね 113.4–116.5E）を +20〜29km 東にずらすため、残差場を TPS で補間する。
# 独立検証（33点で推定→残り26点で評価）: base2 中央値13.9km/最大24.0km →
# 補正後 中央値6.2km/最大12.6km（59点全体の訓練残差は中央値3.6km/最大8.7km、LOOは中央値5.9km/最大13.1km）。
# 座標の不確実な県城（項城・沈丘・永城・虞城）は除外。
# ---------------------------------------------------------------------------
LOCAL_CONTROL_POINTS_ZY = [
    ("懷慶", 24294.5, 13833.5, 112.9317, 35.0907),
    ("武陟", 24720.5, 13813.0, 113.4063, 35.0971),
    ("鞏", 24217.0, 14201.0, 112.9854, 34.7513),
    ("鄭", 25249.0, 14251.5, 113.6605, 34.7492),
    ("新鄭", 25204.0, 14910.5, 113.7249, 34.3962),
    ("許", 25431.0, 15462.0, 113.8201, 34.0244),
    ("長葛", 25335.5, 15166.5, 113.7693, 34.2189),
    ("林", 25353.0, 12349.0, 113.8153, 36.0656),
    ("輝", 25432.0, 13163.5, 113.7975, 35.4599),
    ("新郷", 25439.5, 13512.5, 113.8851, 35.2992),
    ("彰徳", 26037.0, 12259.5, 114.3500, 36.1000),
    ("臨漳", 26362.5, 11907.5, 114.6084, 36.3352),
    ("淇", 25872.0, 13039.0, 114.1958, 35.6055),
    ("濬", 26389.0, 12923.5, 114.5440, 35.6716),
    ("延津", 26022.5, 13566.5, 114.1966, 35.1471),
    ("封邱", 26180.0, 13840.5, 114.4189, 35.0367),
    ("定陶", 27605.5, 13696.0, 115.5911, 35.1425),
    ("中牟", 25649.0, 14349.0, 114.0107, 34.7263),
    ("通許", 26143.5, 14660.0, 114.4614, 34.4766),
    ("鄢陵", 25847.0, 15257.0, 114.1763, 34.1008),
    ("柘城", 27297.0, 15277.5, 115.3015, 34.0757),
    ("歸徳", 27742.5, 14680.0, 115.6467, 34.4259),
    ("西華", 26107.0, 15740.0, 114.5251, 33.7892),
    ("上蔡", 25788.5, 16597.0, 114.2642, 33.2596),
    ("太和", 27519.5, 16795.0, 115.6203, 33.1625),
    ("蒙城", 28694.0, 16612.5, 116.5515, 33.2628),
    ("夏邑", 28291.5, 15027.0, 116.1345, 34.2400),
    ("豐", 28903.5, 14261.5, 116.5908, 34.6941),
    ("蕭", 29389.0, 15113.0, 116.9409, 34.1860),
    ("濟甯", 28957.0, 13095.0, 116.5667, 35.4000),
    ("鄆城", 28068.5, 12877.5, 115.9500, 35.6000),
    ("嘉祥", 28446.0, 13191.5, 116.3011, 35.4458),
    ("巨野", 28156.5, 13339.0, 116.0833, 35.3833),
    ("孟", 23973.0, 14061.0, 112.7852, 34.9136),
    ("獲嘉", 25138.5, 13490.0, 113.6528, 35.2606),
    ("滎陽", 24799.5, 14109.5, 113.3839, 34.7875),
    ("密", 24671.5, 14666.5, 113.3796, 34.5380),
    ("臨潁", 25352.0, 15775.5, 113.9380, 33.8096),
    ("西平", 25468.5, 16478.0, 114.0215, 33.3825),
    ("蕩陰", 26074.0, 12577.5, 114.3579, 35.9199),
    ("汲", 25694.0, 13368.5, 114.0593, 35.4043),
    ("滑", 26384.0, 13043.0, 114.5189, 35.5780),
    ("長垣", 26627.5, 13577.0, 114.7350, 35.2125),
    ("尉氏", 25839.5, 14826.0, 114.1869, 34.4137),
    ("扶溝", 26031.5, 15215.0, 114.3861, 34.0534),
    ("太康", 26721.0, 15285.5, 114.8544, 34.0645),
    ("甯陵", 27240.0, 14610.0, 115.3165, 34.4477),
    ("鹿邑", 27315.0, 15614.5, 115.4809, 33.8604),
    ("商水", 26183.5, 16038.0, 114.6073, 33.5445),
    ("單", 28116.0, 14043.0, 116.0793, 34.7902),
    ("沛", 29281.5, 14261.0, 116.9326, 34.7279),
    ("汶上", 28844.0, 12627.5, 116.4890, 35.7330),
    ("金郷", 28442.5, 13749.5, 116.2753, 35.0922),
    ("魚臺", 28911.5, 13851.5, 116.6500, 35.0000),
    ("潁州", 27784.5, 17254.5, 115.8045, 32.8986),
    ("潁上", 28211.0, 17662.0, 116.2562, 32.6358),
    ("偃師", 23859.5, 14335.0, 112.7796, 34.7230),
    ("登封", 24119.5, 14679.5, 113.0280, 34.4603),
    ("汝州", 23916.5, 15190.5, 112.8390, 34.1736),
]

# 独立検証（33点推定→26点評価）で使った検証側26点（検証値の再現用）
ZY_HOLDOUT_VAL_NAMES = {
    "孟", "獲嘉", "滎陽", "密", "臨潁", "西平", "蕩陰", "汲", "滑", "長垣",
    "尉氏", "扶溝", "太康", "甯陵", "鹿邑", "商水", "單", "沛", "汶上", "金郷",
    "魚臺", "潁州", "潁上", "偃師", "登封", "汝州",
}

LOCAL_SMOOTHING_ZY = 0.05
_LOCAL_NORM_ZY = (115.0, 34.5, 3.0)
LOCAL_WINDOW_ZY = {
    "center": (114.9, 34.5),
    "inner_halfwidth": (2.3, 1.9),        # 窓の内側（重み1）: 112.6–117.2E, 32.6–36.4N
    "outer_halfwidth": (2.7, 2.4),        # 窓の外側（重み0へ余弦テーパ）: 112.2–117.6E, 32.1–36.9N
}
# 東外縁 117.6E は山東窓の西外縁 117.6E と一致し、2窓は重ならない。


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


def _fit_local_rbf(extra_controls=LOCAL_CONTROL_POINTS, smooth=LOCAL_SMOOTHING, norm=_LOCAL_NORM):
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
    l0, a0, sc = norm
    x = np.column_stack([(plo - l0) / sc, (pla - a0) / sc])
    return RBFInterpolator(x, res, kernel="thin_plate_spline", smoothing=smooth)


@lru_cache(maxsize=1)
def _cached_local_rbfs():
    """山東・中原〜淮北の局所残差TPS（この順）。"""
    return (
        _fit_local_rbf(LOCAL_CONTROL_POINTS, LOCAL_SMOOTHING, _LOCAL_NORM),
        _fit_local_rbf(LOCAL_CONTROL_POINTS_ZY, LOCAL_SMOOTHING_ZY, _LOCAL_NORM_ZY),
    )


def _window_weight(lon, lat, window):
    lon = np.atleast_1d(np.asarray(lon, dtype=float))
    lat = np.atleast_1d(np.asarray(lat, dtype=float))
    cx, cy = window["center"]
    ix, iy = window["inner_halfwidth"]
    ox, oy = window["outer_halfwidth"]
    wx = np.clip((ox - np.abs(lon - cx)) / (ox - ix), 0.0, 1.0)
    wy = np.clip((oy - np.abs(lat - cy)) / (oy - iy), 0.0, 1.0)
    w = np.minimum(wx, wy)
    return 0.5 - 0.5 * np.cos(np.pi * w)


def _local_delta_rbf(rbf, lon, lat, norm=_LOCAL_NORM, window=LOCAL_WINDOW):
    lon = np.atleast_1d(np.asarray(lon, dtype=float))
    lat = np.atleast_1d(np.asarray(lat, dtype=float))
    l0, a0, sc = norm
    x = np.column_stack([(lon - l0) / sc, (lat - a0) / sc])
    d = rbf(x)
    w = _window_weight(lon, lat, window)
    return d[:, 0] * w, d[:, 1] * w


def local_correction_delta(lon, lat):
    """base2 の WGS84 座標に対し、山東・中原〜淮北の各窓内の局所補正量 (dlon, dlat) を返す。"""
    rbf_sd, rbf_zy = _cached_local_rbfs()
    dlon1, dlat1 = _local_delta_rbf(rbf_sd, lon, lat, _LOCAL_NORM, LOCAL_WINDOW)
    dlon2, dlat2 = _local_delta_rbf(rbf_zy, lon, lat, _LOCAL_NORM_ZY, LOCAL_WINDOW_ZY)
    return dlon1 + dlon2, dlat1 + dlat2


def db_to_wgs84(px, py):
    """DB px を base2（59点・2次）→ 局所補正（山東・中原〜淮北の2窓）の順で WGS84 へ変換する。"""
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


def _shift_summary(sh):
    return {
        **_km_summary(sh),
        "p99": round(float(np.percentile(sh, 99)), 1),
        "gt_5km_pct": round(float((sh > 5).mean() * 100), 1),
        "gt_10km_pct": round(float((sh > 10).mean() * 100), 1),
    }


def local_correction_validation(main_pts=None):
    """局所補正（山東24点＋中原〜淮北59点の2窓付きTPS）の検証値。base2 の georef_validation とは別に返す。"""
    c_lon, c_lat = fit_georef()
    rbfs = _cached_local_rbfs()
    layers = [
        {
            "key": "shandong", "label": "山東", "controls": LOCAL_CONTROL_POINTS,
            "smooth": LOCAL_SMOOTHING, "norm": _LOCAL_NORM, "window": LOCAL_WINDOW,
            "note": "追加制御点24点（清代山東主要府県城ラベル↔現代市街地）での訓練残差・LOO。窓外は base2 のまま。",
        },
        {
            "key": "zhongyuan", "label": "中原〜淮北", "controls": LOCAL_CONTROL_POINTS_ZY,
            "smooth": LOCAL_SMOOTHING_ZY, "norm": _LOCAL_NORM_ZY, "window": LOCAL_WINDOW_ZY,
            "note": "追加制御点59点（清代中原〜淮北の府県城ラベル↔現代市街地・旧県城）での訓練残差・LOO。窓外は base2 のまま。",
        },
    ]

    def layers_delta(blo, bla, rbf_list):
        dlo = np.zeros(np.asarray(blo, dtype=float).shape, dtype=float)
        dla = np.zeros(np.asarray(bla, dtype=float).shape, dtype=float)
        for rbf, layer in zip(rbf_list, layers):
            a, b = _local_delta_rbf(rbf, blo, bla, layer["norm"], layer["window"])
            dlo = dlo + a
            dla = dla + b
        return dlo, dla

    def corrected(px, py, rbf_list=rbfs):
        blo, bla = apply_georef(c_lon, c_lat, px, py)
        dlo, dla = layers_delta(blo, bla, rbf_list)
        return blo + dlo, bla + dla

    out_layers = []
    for idx, layer in enumerate(layers):
        controls = layer["controls"]
        px = [c[1] for c in controls]
        py = [c[2] for c in controls]
        plo, pla = corrected(px, py)
        train = [haversine_km(c[3], c[4], float(plo[i]), float(pla[i])) for i, c in enumerate(controls)]
        # LOO（当該層の追加点を1点ずつ除いて残差場を再推定。他方の層は固定）
        loo = []
        for k, c in enumerate(controls):
            sub = [x for i, x in enumerate(controls) if i != k]
            sub_rbfs = list(rbfs)
            sub_rbfs[idx] = _fit_local_rbf(sub, layer["smooth"], layer["norm"])
            a, b = corrected([c[1]], [c[2]], sub_rbfs)
            loo.append(haversine_km(c[3], c[4], float(a[0]), float(b[0])))
        info = {
            "key": layer["key"],
            "label": layer["label"],
            "extra_controls": len(controls),
            "smoothing": layer["smooth"],
            "window": {
                "center": list(layer["window"]["center"]),
                "inner_halfwidth_deg": list(layer["window"]["inner_halfwidth"]),
                "outer_halfwidth_deg": list(layer["window"]["outer_halfwidth"]),
                "taper": "cosine",
            },
            "extra_controls_train_km": _km_summary(train),
            "extra_controls_loo_km": _km_summary(loo),
            "note": layer["note"],
        }
        if layer["key"] == "zhongyuan":
            tr = [c for c in controls if c[0] not in ZY_HOLDOUT_VAL_NAMES]
            va = [c for c in controls if c[0] in ZY_HOLDOUT_VAL_NAMES]
            hold_rbfs = list(rbfs)
            hold_rbfs[idx] = _fit_local_rbf(tr, layer["smooth"], layer["norm"])
            vpx = [c[1] for c in va]
            vpy = [c[2] for c in va]
            blo_b, bla_b = apply_georef(c_lon, c_lat, vpx, vpy)
            base_err = [haversine_km(c[3], c[4], float(blo_b[i]), float(bla_b[i])) for i, c in enumerate(va)]
            a, b = corrected(vpx, vpy, hold_rbfs)
            corr_err = [haversine_km(c[3], c[4], float(a[i]), float(b[i])) for i, c in enumerate(va)]
            info["holdout_validation_km"] = {
                "n_train": len(tr),
                "n_val": len(va),
                "base2_val": _km_summary(base_err),
                "corrected_val": _km_summary(corr_err),
                "note": "33点でTPSを推定し、独立な残り26点で評価。base2_val は補正前、corrected_val は補正後。",
            }
        out_layers.append(info)

    out = {
        "method": "base2 + 山東・中原〜淮北の局所残差補正（thin-plate spline, 余弦窓, 2窓）",
        "date": "2026-12-21",
        "extra_controls": sum(len(l["controls"]) for l in layers),
        "layers": out_layers,
        "note": "山東（24点）と中原〜淮北（59点）の残差場を、互いに重ならない2つの余弦窓でbase2に加算。窓外はbase2のまま。",
    }
    if main_pts is not None and len(main_pts):
        mpx = [d["_px"] for d in main_pts]
        mpy = [d["_py"] for d in main_pts]
        blo, bla = apply_georef(c_lon, c_lat, mpx, mpy)
        nlo, nla = corrected(mpx, mpy)
        shift = np.asarray([haversine_km(blo[i], bla[i], float(nlo[i]), float(nla[i])) for i in range(len(mpx))])
        out["main_records_shift_vs_base_km"] = _shift_summary(shift)
        for idx, info in enumerate(out_layers):
            dlo, dla = _local_delta_rbf(rbfs[idx], blo, bla, layers[idx]["norm"], layers[idx]["window"])
            sh = np.asarray([
                haversine_km(blo[i], bla[i], float(blo[i] + dlo[i]), float(bla[i] + dla[i]))
                for i in range(len(mpx))
            ])
            info["main_records_shift_vs_base_km"] = _shift_summary(sh)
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
