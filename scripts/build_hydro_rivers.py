#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
HydroRIVERS v1.0 (WWF / HydroSHEDS, CC-BY-4.0) のオープン水系ベクターデータを使って、
『水經注』全125河川（126セグメント）の流路ポリラインを地形の谷筋に沿った自然な流路へ高精度化する。

北魏520年期の主要改道区間（黄河下流の漢魏北流故道・濟水消滅区間・西域伏流伝説区間）は
現代河道へ誤スナップせず、歴史流路（Catmull-Rom スプライン補間）として保護・接続する。

依存ライブラリ: 標準ライブラリ + numpy + scipy + networkx（追加インストール不要）
入力:
  - data/rivers_baseline_waypoints.json (scripts/03_build_geo_and_bundle.py が生成)
  - HydroRIVERS_v10_as_shp.zip (verification/_cache/ に自動取得・キャッシュ)
出力:
  - data/shuijingzhu_hydro_paths.json
  - verification/hydro_routing_report.md
"""
from __future__ import annotations

import json
import math
import pickle
import ssl
import statistics
import struct
import sys
import urllib.request
import zipfile
from collections import defaultdict
from pathlib import Path

import networkx as nx
import numpy as np
from scipy.spatial import cKDTree

sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
VERIF_DIR = BASE_DIR / "verification"
CACHE_DIR = VERIF_DIR / "_cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

HYDRORIVERS_URL = "https://data.hydrosheds.org/file/HydroRIVERS/HydroRIVERS_v10_as_shp.zip"
ZIP_PATH = CACHE_DIR / "HydroRIVERS_v10_as_shp.zip"
EXTRACT_DIR = CACHE_DIR / "hydrorivers"
PICKLE_PATH = CACHE_DIR / "hydrorivers_china_ord3.pkl"

BASELINE_PATH = DATA_DIR / "rivers_baseline_waypoints.json"
OUT_PATHS_JSON = DATA_DIR / "shuijingzhu_hydro_paths.json"
OUT_REPORT_MD = VERIF_DIR / "hydro_routing_report.md"
OUT_BG_JS = BASE_DIR / "js" / "hydro_bg_open.js"

# 測点が2〜3点しかなく1区間が長大な実河川向けの公開地理経由点（ノード始終点と整合する範囲のみ）
OPEN_VIA_WAYPOINTS: dict[str, list[list[float]]] = {
    "r_v40_01_main": [  # 漸江水（銭塘江・新安江）
        [117.92, 29.88], [118.43, 29.87], [119.04, 29.61], [119.69, 29.79], [119.85, 30.26],
    ],
    "r_v32_12_main": [  # 涪水（涪江）
        [104.25, 32.78], [104.53, 32.41], [104.74, 31.78], [105.16, 31.64],
    ],
    "jushui_v32_main": [  # 沮水（湖北沮河）
        [111.26, 31.80], [111.64, 31.06], [111.79, 30.82], [111.76, 30.42],
    ],
    "r_v09_05_main": [  # 洹水（安陽河）
        [113.85, 36.12], [114.35, 36.10], [114.42, 36.32], [114.92, 35.96],
    ],
    "r_v25_02_main": [  # 沂水
        [118.65, 36.15], [118.63, 35.79], [118.36, 35.06], [118.34, 34.62], [117.98, 34.18],
    ],
    "r_v26_06_main": [  # 膠水（膠萊河）
        [120.02, 36.28], [119.75, 36.38], [119.62, 36.80], [119.78, 37.16],
    ],
    "r_v14_07_main": [  # 浿水（大同江）
        [126.85, 39.65], [126.31, 39.77], [125.93, 39.42], [125.75, 39.03], [125.18, 38.68],
    ],
    "r_v14_04_main": [  # 濡水（灤河下流）
        [118.68, 39.86], [118.73, 39.74], [118.68, 39.48],
    ],
    "jushui_v16_main": [  # 沮水（陝西沮河）
        [109.18, 35.62], [109.28, 35.25], [109.00, 34.91], [109.35, 34.75],
    ],
    "r_v39_03_main": [  # 鍾水（舂陵水）
        [113.02, 25.78], [112.73, 25.75], [112.60, 26.15], [112.78, 26.52],
    ],
    "r_v39_06_main": [  # 漉水（渌水）
        [113.68, 27.22], [113.50, 27.65], [113.18, 27.72],
    ],
    "r_v39_02_main": [  # 深水（瀟水）
        [113.02, 25.78], [112.25, 25.75], [111.66, 25.96], [111.62, 26.42],
    ],
    "r_v36_02_main": [  # 桓水（既存ノード区間の中間点）
        [100.85, 30.45], [101.18, 29.85], [101.62, 29.12],
    ],
}

CHINA_BBOX = (70.0, 17.0, 136.0, 46.0)  # (lon_min, lat_min, lon_max, lat_max)
MIN_STRAHLER = 3
MIN_UPLAND_SKM = 80.0


def haversine_km(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp * 0.5) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl * 0.5) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def polyline_length_km(coords: list[list[float]]) -> float:
    total = 0.0
    for i in range(1, len(coords)):
        total += haversine_km(coords[i - 1][0], coords[i - 1][1], coords[i][0], coords[i][1])
    return total


def point_to_segment_km(pt: list[float], a: list[float], b: list[float]) -> float:
    """Equirectangular approximation good enough for local deviation checks."""
    cos_lat = math.cos(math.radians((a[1] + b[1]) * 0.5))
    kx = 111.32 * cos_lat
    ky = 110.57
    px, py = (pt[0] - a[0]) * kx, (pt[1] - a[1]) * ky
    bx, by = (b[0] - a[0]) * kx, (b[1] - a[1]) * ky
    b2 = bx * bx + by * by
    if b2 < 1e-9:
        return math.hypot(px, py)
    t = max(0.0, min(1.0, (px * bx + py * by) / b2))
    return math.hypot(px - t * bx, py - t * by)


def sinuosity(coords: list[list[float]]) -> float:
    if len(coords) < 2:
        return 1.0
    direct = haversine_km(coords[0][0], coords[0][1], coords[-1][0], coords[-1][1])
    if direct < 1e-3:
        return 1.0
    return polyline_length_km(coords) / direct


def dp_simplify(coords: list[list[float]], tol_deg: float) -> list[list[float]]:
    """Iterative Douglas-Peucker simplification."""
    n = len(coords)
    if n <= 2 or tol_deg <= 0:
        return coords
    keep = [False] * n
    keep[0] = True
    keep[-1] = True
    stack = [(0, n - 1)]
    tol2 = tol_deg * tol_deg
    while stack:
        i0, i1 = stack.pop()
        if i1 <= i0 + 1:
            continue
        ax, ay = coords[i0][0], coords[i0][1]
        bx, by = coords[i1][0], coords[i1][1]
        dx, dy = bx - ax, by - ay
        d2 = dx * dx + dy * dy
        max_d2 = -1.0
        max_idx = -1
        for i in range(i0 + 1, i1):
            px, py = coords[i][0] - ax, coords[i][1] - ay
            if d2 < 1e-18:
                dist2 = px * px + py * py
            else:
                t = max(0.0, min(1.0, (px * dx + py * dy) / d2))
                ex, ey = px - t * dx, py - t * dy
                dist2 = ex * ex + ey * ey
            if dist2 > max_d2:
                max_d2 = dist2
                max_idx = i
        if max_d2 > tol2 and max_idx > i0:
            keep[max_idx] = True
            stack.append((i0, max_idx))
            stack.append((max_idx, i1))
    return [coords[i] for i in range(n) if keep[i]]


def catmull_rom_smooth(pts: list[list[float]], samples_per_seg: int = 4) -> list[list[float]]:
    """Uniform centripetal-ish Catmull-Rom spline for historical courses."""
    clean = []
    for p in pts:
        if not clean or math.hypot(p[0] - clean[-1][0], p[1] - clean[-1][1]) > 1e-4:
            clean.append([float(p[0]), float(p[1])])
    if len(clean) <= 2:
        return clean
    out = [clean[0]]
    n = len(clean)
    for i in range(n - 1):
        p0 = clean[max(0, i - 1)]
        p1 = clean[i]
        p2 = clean[i + 1]
        p3 = clean[min(n - 1, i + 2)]
        for s in range(1, samples_per_seg + 1):
            t = s / samples_per_seg
            t2 = t * t
            t3 = t2 * t
            x = 0.5 * (
                (2 * p1[0])
                + (-p0[0] + p2[0]) * t
                + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2
                + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3
            )
            y = 0.5 * (
                (2 * p1[1])
                + (-p0[1] + p2[1]) * t
                + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2
                + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3
            )
            out.append([x, y])
    return out


def dedup_coords(coords: list[list[float]], eps: float = 1e-4) -> list[list[float]]:
    out: list[list[float]] = []
    for c in coords:
        p = [round(float(c[0]), 4), round(float(c[1]), 4)]
        if not out or math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) > eps:
            out.append(p)
    return out


def ensure_hydrorivers_extracted() -> tuple[Path, Path]:
    if not ZIP_PATH.is_file():
        print(f"Downloading HydroRIVERS Asia (~90.5 MB) from {HYDRORIVERS_URL} ...", flush=True)
        ctx = ssl._create_unverified_context()
        req = urllib.request.Request(
            HYDRORIVERS_URL, headers={"User-Agent": "ShuijingzhuGIS/1.0 (historical river routing)"}
        )
        tmp_zip = ZIP_PATH.with_suffix(".zip.part")
        with urllib.request.urlopen(req, timeout=180, context=ctx) as resp, open(tmp_zip, "wb") as f:
            total = int(resp.headers.get("Content-Length", 0))
            got = 0
            last_report = 0
            while True:
                chunk = resp.read(2 * 1024 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                got += len(chunk)
                if total and got - last_report >= 15 * 1024 * 1024:
                    print(f"  {got / 1048576:.1f} / {total / 1048576:.1f} MB", flush=True)
                    last_report = got
        tmp_zip.replace(ZIP_PATH)
        print(f"Downloaded: {ZIP_PATH} ({ZIP_PATH.stat().st_size / 1048576:.1f} MB)", flush=True)

    EXTRACT_DIR.mkdir(parents=True, exist_ok=True)
    shp_files = list(EXTRACT_DIR.glob("*.shp"))
    dbf_files = list(EXTRACT_DIR.glob("*.dbf"))
    if not shp_files or not dbf_files:
        print(f"Extracting .shp and .dbf from {ZIP_PATH.name} ...", flush=True)
        with zipfile.ZipFile(ZIP_PATH) as zf:
            for name in zf.namelist():
                low = name.lower()
                if low.endswith(".shp") or low.endswith(".dbf"):
                    out_p = EXTRACT_DIR / Path(name).name
                    with zf.open(name) as src, open(out_p, "wb") as dst:
                        while True:
                            buf = src.read(4 * 1024 * 1024)
                            if not buf:
                                break
                            dst.write(buf)
        shp_files = list(EXTRACT_DIR.glob("*.shp"))
        dbf_files = list(EXTRACT_DIR.glob("*.dbf"))
    return shp_files[0], dbf_files[0]


def parse_dbf_header(dbf_f) -> tuple[int, int, int, dict[str, tuple[int, int]]]:
    hdr = dbf_f.read(32)
    n_records, hdr_len, rec_len = struct.unpack("<IHH", hdr[4:12])
    fields: dict[str, tuple[int, int]] = {}
    offset = 1  # byte 0 is deletion flag
    while True:
        fdesc = dbf_f.read(32)
        if not fdesc or fdesc[0] == 0x0D:
            break
        name = fdesc[:11].split(b"\x00", 1)[0].decode("ascii", errors="ignore").strip()
        flen = fdesc[16]
        fields[name] = (offset, flen)
        offset += flen
    dbf_f.seek(hdr_len)
    return n_records, hdr_len, rec_len, fields


def load_china_reaches() -> list[dict]:
    if PICKLE_PATH.is_file():
        print(f"Loading cached reaches from {PICKLE_PATH.name} ...", flush=True)
        with open(PICKLE_PATH, "rb") as f:
            reaches = pickle.load(f)
        print(f"Loaded {len(reaches):,} reaches from cache.", flush=True)
        return reaches

    shp_path, dbf_path = ensure_hydrorivers_extracted()
    print(f"Parsing {shp_path.name} + {dbf_path.name} for China bbox {CHINA_BBOX} ...", flush=True)

    xmin_c, ymin_c, xmax_c, ymax_c = CHINA_BBOX
    reaches: list[dict] = []

    with open(shp_path, "rb") as sf, open(dbf_path, "rb") as df:
        sf.read(100)  # skip shapefile header
        n_records, _hdr_len, rec_len, fields = parse_dbf_header(df)

        wanted = ["HYRIV_ID", "NEXT_DOWN", "MAIN_RIV", "LENGTH_KM", "ORD_STRA", "DIS_AV_CMS", "UPLAND_SKM"]
        slices = {k: fields[k] for k in wanted}
        print(f"  DBF records: {n_records:,}, rec_len={rec_len}", flush=True)

        read_idx = 0
        while True:
            rhdr = sf.read(8)
            if len(rhdr) < 8:
                break
            _rec_num, content_len_words = struct.unpack(">II", rhdr)
            content_bytes = sf.read(content_len_words * 2)
            dbf_rec = df.read(rec_len)
            read_idx += 1
            if read_idx % 500000 == 0:
                print(f"  scanned {read_idx:,} / {n_records:,} reaches (kept {len(reaches):,})", flush=True)

            if len(dbf_rec) < rec_len or dbf_rec[0] == 0x2A:  # deleted
                continue
            if len(content_bytes) < 44:
                continue
            shape_type = struct.unpack("<I", content_bytes[:4])[0]
            if shape_type not in (3, 13, 23):  # PolyLine / PolyLineZ / PolyLineM
                continue
            bx0, by0, bx1, by1 = struct.unpack("<4d", content_bytes[4:36])
            if bx1 < xmin_c or bx0 > xmax_c or by1 < ymin_c or by0 > ymax_c:
                continue

            o, l = slices["ORD_STRA"]
            ord_stra = int(dbf_rec[o : o + l].strip() or b"0")
            o, l = slices["UPLAND_SKM"]
            upland = float(dbf_rec[o : o + l].strip() or b"0")
            if ord_stra < MIN_STRAHLER and upland < MIN_UPLAND_SKM:
                continue

            o, l = slices["HYRIV_ID"]
            hyriv_id = int(dbf_rec[o : o + l].strip() or b"0")
            o, l = slices["NEXT_DOWN"]
            next_down = int(dbf_rec[o : o + l].strip() or b"0")
            o, l = slices["MAIN_RIV"]
            main_riv = int(dbf_rec[o : o + l].strip() or b"0")
            o, l = slices["LENGTH_KM"]
            length_km = float(dbf_rec[o : o + l].strip() or b"0")
            o, l = slices["DIS_AV_CMS"]
            dis_cms = float(dbf_rec[o : o + l].strip() or b"0")

            num_parts, num_points = struct.unpack("<II", content_bytes[36:44])
            pts_off = 44 + 4 * num_parts
            if pts_off + 16 * num_points > len(content_bytes):
                continue
            pts_flat = struct.unpack_from(f"<{num_points * 2}d", content_bytes, pts_off)
            coords = [[pts_flat[2 * i], pts_flat[2 * i + 1]] for i in range(num_points)]
            if len(coords) < 2:
                continue

            reaches.append({
                "id": hyriv_id,
                "next": next_down,
                "main_riv": main_riv,
                "len_km": max(0.05, length_km),
                "ord": ord_stra,
                "dis": max(0.0, dis_cms),
                "coords": coords,
            })

    print(f"Kept {len(reaches):,} China reaches (ORD_STRA>={MIN_STRAHLER} or UPLAND>={MIN_UPLAND_SKM} skm).", flush=True)
    with open(PICKLE_PATH, "wb") as f:
        pickle.dump(reaches, f, protocol=pickle.HIGHEST_PROTOCOL)
    return reaches


def node_key(pt: list[float]) -> tuple[float, float]:
    return (round(pt[0], 4), round(pt[1], 4))


def build_graph(reaches: list[dict]):
    print("Building topological river graph & KD-trees ...", flush=True)
    G = nx.DiGraph()
    head_by_id: dict[int, tuple[float, float]] = {}
    node_meta: dict[tuple[float, float], list[float]] = {}  # key -> [max_ord, max_dis, main_riv]

    def touch(nk: tuple[float, float], ord_v: int, dis_v: float, mr: int):
        m = node_meta.get(nk)
        if m is None or dis_v > m[1]:
            node_meta[nk] = [ord_v, dis_v, mr]

    for r in reaches:
        u = node_key(r["coords"][0])
        v = node_key(r["coords"][-1])
        head_by_id[r["id"]] = u
        if u == v:
            continue
        touch(u, r["ord"], r["dis"], r["main_riv"])
        touch(v, r["ord"], r["dis"], r["main_riv"])

        existing = G.get_edge_data(u, v)
        if existing is None or r["dis"] > existing["dis"]:
            G.add_edge(u, v, dir=1, len_km=r["len_km"], dis=r["dis"], ord=r["ord"], main_riv=r["main_riv"], coords=r["coords"])
        existing_rev = G.get_edge_data(v, u)
        if existing_rev is None or r["dis"] > existing_rev["dis"]:
            G.add_edge(v, u, dir=-1, len_km=r["len_km"], dis=r["dis"], ord=r["ord"], main_riv=r["main_riv"], coords=r["coords"][::-1])

    # Add tiny connector edges for NEXT_DOWN snapping glitches (<= 0.02 deg)
    connectors = 0
    for r in reaches:
        nxt = r["next"]
        if nxt <= 0:
            continue
        v = node_key(r["coords"][-1])
        u2 = head_by_id.get(nxt)
        if u2 is None or u2 == v:
            continue
        if math.hypot(v[0] - u2[0], v[1] - u2[1]) <= 0.02 and not G.has_edge(v, u2):
            dkm = max(0.05, haversine_km(v[0], v[1], u2[0], u2[1]))
            G.add_edge(v, u2, dir=1, len_km=dkm, dis=r["dis"], ord=r["ord"], main_riv=r["main_riv"], coords=[[v[0], v[1]], [u2[0], u2[1]]])
            G.add_edge(u2, v, dir=-1, len_km=dkm, dis=r["dis"], ord=r["ord"], main_riv=r["main_riv"], coords=[[u2[0], u2[1]], [v[0], v[1]]])
            connectors += 1

    all_nodes = list(node_meta.keys())
    all_arr = np.array(all_nodes, dtype=np.float64)
    tree_all = cKDTree(all_arr)

    major_nodes = [nk for nk in all_nodes if node_meta[nk][0] >= 4]
    major_arr = np.array(major_nodes, dtype=np.float64)
    tree_major = cKDTree(major_arr)

    print(
        f"Graph ready: {G.number_of_nodes():,} nodes, {G.number_of_edges():,} dir-edges "
        f"({connectors:,} NEXT_DOWN connectors), major(ord>=4)={len(major_nodes):,}",
        flush=True,
    )
    return G, node_meta, all_nodes, tree_all, major_nodes, tree_major


def candidate_nodes(
    pt: list[float],
    rank: int,
    node_meta: dict,
    all_nodes: list,
    tree_all: cKDTree,
    major_nodes: list,
    tree_major: cKDTree,
    max_deg: float = 0.45,
    k: int = 12,
) -> list[tuple[tuple[float, float], float]]:
    """純粋最近傍候補と流量優先候補をバランス良く混合して返す（小河川の大河誤スナップを防止）。"""
    results: dict[tuple[float, float], float] = {}

    if rank <= 2:
        dists, idxs = tree_major.query(pt, k=min(k, len(major_nodes)), distance_upper_bound=max_deg)
        if np.ndim(dists) == 0:
            dists, idxs = [dists], [idxs]
        for d, idx in zip(dists, idxs):
            if np.isfinite(d) and idx < len(major_nodes):
                nk = major_nodes[idx]
                results[nk] = haversine_km(pt[0], pt[1], nk[0], nk[1])

    dists2, idxs2 = tree_all.query(pt, k=min(k * 2, len(all_nodes)), distance_upper_bound=max_deg)
    if np.ndim(dists2) == 0:
        dists2, idxs2 = [dists2], [idxs2]
    for d, idx in zip(dists2, idxs2):
        if np.isfinite(d) and idx < len(all_nodes):
            nk = all_nodes[idx]
            if nk not in results:
                results[nk] = haversine_km(pt[0], pt[1], nk[0], nk[1])

    items = list(results.items())
    # 半分は純粋距離順（小河川・支流保護）、半分は流量ボーナス込み（幹線優先）
    half = max(4, k // 2)
    by_dist = sorted(items, key=lambda it: it[1])[:half]

    def dis_score(item):
        nk, skm = item
        _ord_v, dis_v, _mr = node_meta[nk]
        bonus = (10.0 if rank == 1 else 6.0 if rank == 2 else 2.2) * math.log1p(dis_v)
        return skm - bonus

    by_dis = sorted(items, key=dis_score)[:half]
    merged: dict[tuple[float, float], float] = {}
    for nk, skm in by_dist + by_dis:
        if nk not in merged:
            merged[nk] = skm
    return list(merged.items())[:k]


def route_pair(
    G: nx.DiGraph,
    node_meta: dict,
    all_nodes: list,
    tree_all: cKDTree,
    major_nodes: list,
    tree_major: cKDTree,
    p_a: list[float],
    p_b: list[float],
    rank: int,
    prev_node: tuple[float, float] | None = None,
    allowed_main_riv: set[int] | None = None,
) -> tuple[list[list[float]] | None, tuple[float, float] | None, str]:
    d_direct = haversine_km(p_a[0], p_a[1], p_b[0], p_b[1])
    if d_direct < 1.5:
        return [p_a, p_b], prev_node, "short_skip"

    max_snap_km = max(38.0, 0.40 * d_direct)
    if rank <= 2:
        max_snap_km = min(max_snap_km, 55.0)
    else:
        max_snap_km = min(max_snap_km, 42.0)

    cands_a = [(nk, skm) for nk, skm in candidate_nodes(p_a, rank, node_meta, all_nodes, tree_all, major_nodes, tree_major, max_deg=0.45, k=10) if skm <= max_snap_km]
    cands_b = [(nk, skm) for nk, skm in candidate_nodes(p_b, rank, node_meta, all_nodes, tree_all, major_nodes, tree_major, max_deg=0.45, k=10) if skm <= max_snap_km]

    # Prefer chaining directly from prev_node if close
    if prev_node is not None:
        pd = haversine_km(p_a[0], p_a[1], prev_node[0], prev_node[1])
        if pd <= max_snap_km:
            cands_a = [(prev_node, pd)] + [(nk, s) for nk, s in cands_a if nk != prev_node]

    if not cands_a or not cands_b:
        return None, None, "no_candidates"

    alpha = 0.45 if rank == 1 else 0.28 if rank == 2 else 0.12
    up_penalty = 1.65 if rank == 1 else 1.45 if rank == 2 else 1.30
    max_path_km = max(2.5 * d_direct, d_direct + 65.0)
    max_dev_km = max(0.80 * d_direct, 65.0)
    min_h_factor = 1.0 / (1.0 + alpha * math.log1p(25000.0))

    # Build top candidate pairs: same MAIN_RIV first, then by combined snap distance
    pairs = []
    for na, sa in cands_a[:9]:
        ma = node_meta[na][2]
        for nb, sb in cands_b[:9]:
            if na == nb:
                continue
            mb = node_meta[nb][2]
            same_mr = 0 if (ma == mb) else 1
            if allowed_main_riv and (ma in allowed_main_riv and mb in allowed_main_riv):
                same_mr = -1
            chain_bonus = -12.0 if (prev_node is not None and na == prev_node) else 0.0
            pairs.append((same_mr, sa + sb + chain_bonus, na, nb, sa, sb))
    pairs.sort(key=lambda x: (x[0], x[1]))

    def edge_weight(_u, _v, d):
        base = d["len_km"] / (1.0 + alpha * math.log1p(d["dis"]))
        return base if d["dir"] == 1 else base * up_penalty

    best_coords = None
    best_end = None
    best_score = float("inf")
    tried = 0

    for _same_mr, _p_score, na, nb, sa, sb in pairs:
        if tried >= 16:
            break
        tried += 1

        def heur(u, v):
            return haversine_km(u[0], u[1], v[0], v[1]) * min_h_factor

        try:
            path = nx.astar_path(G, na, nb, heuristic=heur, weight=edge_weight)
        except nx.NetworkXNoPath:
            continue

        # Reconstruct polyline and check detour gates
        coords: list[list[float]] = []
        path_km = 0.0
        for i in range(len(path) - 1):
            edata = G.get_edge_data(path[i], path[i + 1])
            path_km += edata["len_km"]
            if path_km > max_path_km:
                coords = []
                break
            seg_c = edata["coords"]
            if not coords:
                coords.extend(seg_c)
            else:
                coords.extend(seg_c[1:])
        if not coords:
            continue

        # Perpendicular deviation gate (sample up to ~60 vertices for speed)
        step = max(1, len(coords) // 60)
        max_dev = 0.0
        for idx in range(0, len(coords), step):
            dv = point_to_segment_km(coords[idx], p_a, p_b)
            if dv > max_dev:
                max_dev = dv
                if max_dev > max_dev_km:
                    break
        if max_dev > max_dev_km:
            continue

        # Prefer paths with lower weighted cost and smaller end snaps
        score = path_km + 1.4 * (sa + sb) + (0.0 if node_meta[na][2] == node_meta[nb][2] else 25.0)
        if score < best_score:
            best_score = score
            best_coords = coords
            best_end = nb
            if _same_mr <= 0 and sa + sb < 22.0 and path_km < max(1.65 * d_direct, d_direct + 25.0):
                break

    if best_coords is None:
        return None, None, "gate_rejected"
    return best_coords, best_end, "ok"


def route_waypoint_chain(
    G: nx.DiGraph,
    node_meta: dict,
    all_nodes: list,
    tree_all: cKDTree,
    major_nodes: list,
    tree_major: cKDTree,
    waypoints: list[list[float]],
    rank: int,
    allowed_main_riv: set[int] | None = None,
) -> tuple[list[list[float]], int, int, list[str]]:
    if len(waypoints) < 2:
        return waypoints, 0, 0, []

    merged: list[list[float]] = []
    routed_ok = 0
    total_pairs = len(waypoints) - 1
    reasons: list[str] = []
    prev_end: tuple[float, float] | None = None

    for i in range(total_pairs):
        pa, pb = waypoints[i], waypoints[i + 1]
        seg_c, end_node, status = route_pair(
            G, node_meta, all_nodes, tree_all, major_nodes, tree_major,
            pa, pb, rank, prev_node=prev_end, allowed_main_riv=allowed_main_riv,
        )
        if seg_c is not None:
            if status == "ok":
                routed_ok += 1
            if not merged:
                merged.extend(seg_c)
            else:
                merged.extend(seg_c[1:])
            prev_end = end_node
        else:
            reasons.append(f"{i}->{i+1}:{status}")
            if not merged:
                merged.extend([pa, pb])
            else:
                merged.append(pa)
                merged.append(pb)
            prev_end = None

    return merged, routed_ok, total_pairs, reasons


def split_at_lon(coords: list[list[float]], lon_cut: float) -> tuple[list[list[float]], list[list[float]]]:
    """Split waypoint chain at first crossing of lon_cut, inserting interpolated boundary point."""
    left: list[list[float]] = []
    right: list[list[float]] = []
    crossed = False
    for i, p in enumerate(coords):
        if not crossed:
            if p[0] <= lon_cut:
                left.append(p)
            else:
                if left:
                    a = left[-1]
                    t = (lon_cut - a[0]) / max(1e-9, p[0] - a[0])
                    mid = [round(lon_cut, 4), round(a[1] + (p[1] - a[1]) * t, 4)]
                    left.append(mid)
                    right.append(mid)
                right.append(p)
                crossed = True
        else:
            right.append(p)
    return left, right


def main() -> int:
    if not BASELINE_PATH.is_file():
        print(f"Error: {BASELINE_PATH} not found. Run scripts/03_build_geo_and_bundle.py first.")
        return 1

    baseline = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
    segments = baseline["segments"]
    print(f"Loaded {len(segments)} baseline segments.", flush=True)

    reaches = load_china_reaches()
    G, node_meta, all_nodes, tree_all, major_nodes, tree_major = build_graph(reaches)

    out_segments: dict[str, dict] = {}
    stats_rows: list[dict] = []
    fallback_notes: list[str] = []

    for seg in segments:
        sid = seg["seg_id"]
        rid = seg["river_id"]
        rname = seg["river_name"]
        rank = int(seg["rank"])
        stype = seg["segment_type"]
        orig_coords = seg["coords"]
        tol = 0.012 if rank <= 2 else 0.010

        if stype == "myth_subterranean":
            final_coords = dedup_coords(orig_coords)
            source = "historical_myth"
            ok_cnt, tot_cnt = 0, 0
        elif sid == "heshui_real":
            # 滎陽付近 (113.65°E) 以西は実河道(HydroRIVERS)、以東は漢魏北流故道(古流路スプライン)
            west_wp, east_wp = split_at_lon(orig_coords, 113.65)
            west_c, ok_cnt, tot_cnt, reasons = route_waypoint_chain(
                G, node_meta, all_nodes, tree_all, major_nodes, tree_major, west_wp, rank=1
            )
            for rsn in reasons:
                fallback_notes.append(f"{sid}(west) {rsn}")
            east_c = catmull_rom_smooth(east_wp, samples_per_seg=4)
            merged = west_c + east_c[1:]
            final_coords = dedup_coords(dp_simplify(merged, tol_deg=tol))
            source = "hybrid_historical"
        elif sid == "jishui_north":
            # 東阿付近 (116.40°E) 以西は消滅古河道(古流路スプライン)、以東は現黄河が奪った濟水河道(HydroRIVERS)
            west_wp, east_wp = split_at_lon(orig_coords, 116.40)
            west_c = catmull_rom_smooth(west_wp, samples_per_seg=4)
            east_c, ok_cnt, tot_cnt, reasons = route_waypoint_chain(
                G, node_meta, all_nodes, tree_all, major_nodes, tree_major, east_wp, rank=2
            )
            for rsn in reasons:
                fallback_notes.append(f"{sid}(east) {rsn}")
            merged = west_c + east_c[1:]
            final_coords = dedup_coords(dp_simplify(merged, tol_deg=tol))
            source = "hybrid_historical"
        elif sid == "jishui_south":
            # 南支(菏水)は消滅古河道のため歴史流路スプラインを保持
            final_coords = dedup_coords(dp_simplify(catmull_rom_smooth(orig_coords, samples_per_seg=4), tol_deg=tol))
            source = "historical_course"
            ok_cnt, tot_cnt = 0, 0
        else:
            use_coords = OPEN_VIA_WAYPOINTS.get(sid, orig_coords)
            routed_c, ok_cnt, tot_cnt, reasons = route_waypoint_chain(
                G, node_meta, all_nodes, tree_all, major_nodes, tree_major, use_coords, rank=rank
            )
            if ok_cnt > 0:
                final_coords = dedup_coords(dp_simplify(routed_c, tol_deg=tol))
                source = "hydrorivers" if ok_cnt == tot_cnt else "hydrorivers_partial"
            else:
                final_coords = dedup_coords(dp_simplify(catmull_rom_smooth(use_coords, samples_per_seg=3), tol_deg=tol))
                source = "baseline_smoothed"
            for rsn in reasons:
                fallback_notes.append(f"{sid} ({rname}) {rsn}")

        # Safety: never leave < 2 points
        if len(final_coords) < 2:
            final_coords = dedup_coords(orig_coords)

        orig_sin = sinuosity(orig_coords)
        new_sin = sinuosity(final_coords)
        out_segments[sid] = {
            "geometry_source": source,
            "routed_pairs": ok_cnt,
            "total_pairs": tot_cnt,
            "coords": final_coords,
        }
        stats_rows.append({
            "seg_id": sid,
            "river_name": rname,
            "rank": rank,
            "source": source,
            "routed": f"{ok_cnt}/{tot_cnt}",
            "orig_pts": len(orig_coords),
            "new_pts": len(final_coords),
            "orig_sin": round(orig_sin, 2),
            "new_sin": round(new_sin, 2),
            "len_km": round(polyline_length_km(final_coords), 1),
        })

    OUT_PATHS_JSON.write_text(
        json.dumps(
            {
                "meta": {
                    "source": "HydroRIVERS v1.0 (WWF / HydroSHEDS) + Northern Wei historical course preservation",
                    "min_strahler": MIN_STRAHLER,
                    "min_upland_skm": MIN_UPLAND_SKM,
                    "segment_count": len(out_segments),
                },
                "segments": out_segments,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )

    real_rows = [r for r in stats_rows if r["source"] != "historical_myth"]
    total_pairs_all = sum(int(r["routed"].split("/")[1]) for r in real_rows)
    total_ok_all = sum(int(r["routed"].split("/")[0]) for r in real_rows)
    total_orig_pts = sum(r["orig_pts"] for r in stats_rows)
    total_new_pts = sum(r["new_pts"] for r in stats_rows)
    med_orig_sin = statistics.median(r["orig_sin"] for r in real_rows)
    med_new_sin = statistics.median(r["new_sin"] for r in real_rows)
    max_new_sin = max(r["new_sin"] for r in real_rows)
    src_counts: dict[str, int] = defaultdict(int)
    for r in stats_rows:
        src_counts[r["source"]] += 1

    lines = [
        "# HydroRIVERS v1.0 河川ルーティング検証レポート",
        "",
        f"- 対象セグメント数: **{len(stats_rows)}**（うち実河川 {len(real_rows)}、伝説伏流 {len(stats_rows) - len(real_rows)}）",
        f"- HydroRIVERS 区間採用率: **{total_ok_all} / {total_pairs_all} ({total_ok_all / max(1, total_pairs_all) * 100:.1f}%)**",
        f"- ソース内訳: " + ", ".join(f"`{k}`: {v}" for k, v in sorted(src_counts.items())),
        f"- 総頂点数: **{total_orig_pts:,} → {total_new_pts:,}**",
        f"- 蛇行係数（中央値）: **{med_orig_sin:.2f} → {med_new_sin:.2f}**（最大 {max_new_sin:.2f}）",
        "",
        "## 主要・全セグメント一覧",
        "",
        "| seg_id | 河川名 | rank | ソース | 採用区間 | 頂点数(前→後) | 蛇行係数(前→後) | 全長(km) |",
        "|---|---|---:|---|---:|---:|---:|---:|",
    ]
    for r in stats_rows:
        lines.append(
            f"| `{r['seg_id']}` | {r['river_name']} | {r['rank']} | `{r['source']}` | {r['routed']} | "
            f"{r['orig_pts']}→{r['new_pts']} | {r['orig_sin']:.2f}→{r['new_sin']:.2f} | {r['len_km']:.1f} |"
        )
    if fallback_notes:
        lines.extend(["", f"## フォールバック区間（計 {len(fallback_notes)} 件）", ""])
        for n in fallback_notes[:100]:
            lines.append(f"- {n}")

    OUT_REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("\n=== HydroRIVERS Routing Summary ===")
    print(f"Segments       : {len(stats_rows)} {dict(src_counts)}")
    print(f"Pairs routed   : {total_ok_all}/{total_pairs_all} ({total_ok_all/max(1,total_pairs_all)*100:.1f}%)")
    print(f"Vertices       : {total_orig_pts} -> {total_new_pts}")
    print(f"Sinuosity med  : {med_orig_sin:.2f} -> {med_new_sin:.2f} (max={max_new_sin:.2f})")
    print(f"Saved JSON     : {OUT_PATHS_JSON} ({OUT_PATHS_JSON.stat().st_size/1024:.1f} KB)")
    print(f"Saved Report   : {OUT_REPORT_MD}")

    build_open_bg_layer(reaches)
    return 0


def build_open_bg_layer(
    reaches: list[dict],
    min_ord: int = 5,
    min_dis: float = 25.0,
    tol_deg: float = 0.032,
    min_chain_km: float = 35.0,
) -> None:
    """HydroRIVERS v1.0 (CC-BY-4.0) の主要河網を連続チェーンへ結合・簡略化し js/hydro_bg_open.js に出力。"""
    sub = [r for r in reaches if r["ord"] >= min_ord and r["dis"] >= min_dis]
    by_id = {r["id"]: r for r in sub}
    in_deg: dict[int, int] = defaultdict(int)
    for r in sub:
        nxt = r["next"]
        if nxt in by_id:
            in_deg[nxt] += 1

    # 分岐点または最上流から下流へ連続チェーン化（ランクが同じか近い区間をまとめる）
    def dis_rank(dis: float) -> int:
        if dis >= 500.0:
            return 1
        if dis >= 100.0:
            return 2
        return 3

    visited: set[int] = set()
    chains: list[list] = []

    def trace_from(start_r: dict) -> None:
        cur = start_r
        cur_rk = dis_rank(cur["dis"])
        pts = list(cur["coords"])
        total_km = cur["len_km"]
        visited.add(cur["id"])
        while True:
            nxt_id = cur["next"]
            if nxt_id not in by_id or nxt_id in visited:
                break
            nxt_r = by_id[nxt_id]
            # 合流点（in_deg > 1）またはランク変化点ではチェーンを切って見やすくする
            if in_deg[nxt_id] > 1 or dis_rank(nxt_r["dis"]) != cur_rk:
                pts.append(nxt_r["coords"][0])
                break
            visited.add(nxt_id)
            pts.extend(nxt_r["coords"][1:])
            total_km += nxt_r["len_km"]
            cur = nxt_r
        if total_km < min_chain_km or len(pts) < 2:
            return
        simp = dp_simplify(pts, tol_deg=tol_deg)
        rounded = [[round(c[0], 3), round(c[1], 3)] for c in simp]
        if len(rounded) >= 2:
            chains.append([cur_rk, rounded])

    # 1) 源流・合流直後を優先してトレース
    for r in sub:
        if r["id"] not in visited and in_deg[r["id"]] != 1:
            trace_from(r)
    # 2) 取り残し（ループ等）があれば回収
    for r in sub:
        if r["id"] not in visited:
            trace_from(r)

    chains.sort(key=lambda x: x[0])
    payload = "window.HYDRO_OPEN_RIVERS=" + json.dumps(chains, ensure_ascii=False, separators=(",", ":")) + ";\n"
    OUT_BG_JS.write_text(payload, encoding="utf-8")
    raw_kb = len(payload.encode("utf-8")) / 1024.0
    import gzip
    gz_kb = len(gzip.compress(payload.encode("utf-8"), 9)) / 1024.0
    print(f"Saved Open BG  : {OUT_BG_JS} ({len(chains):,} chains, raw={raw_kb:.1f} KB, gz={gz_kb:.1f} KB)")


if __name__ == "__main__":
    raise SystemExit(main())
