#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
地形ベースマップ assets/terrain_relief_color.webp を生成する。

Natural Earth 1:10m「Cross-blended Hypsometric Tints with Shaded Relief,
Oceans, and Drainages」(HYP_HR_SR_OB_DR, パブリックドメイン) を素材に、
本アトラス（js/app.js の MercatorProjector: west=66,east=142,south=14,north=55,
viewBox=1000x700）の <image id="terrain-relief-img"> 矩形 x=-80..1080, y=-40..740 に
正確に一致するよう Mercator 投影へ再投影し、和紙調の落ち着いた配色に整えて WebP 保存する。

再現手順:
  python -X utf8 scripts/build_terrain_relief.py
（初回は Natural Earth の zip 約404MB を一時フォルダへダウンロード・展開する。TIF は遅延読み込みで
  必要な範囲のみをデコードするため、処理自体は数秒で終わる。）
"""
from __future__ import annotations

import math
import ssl
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance

Image.MAX_IMAGE_PIXELS = None

BASE_DIR = Path(__file__).resolve().parent.parent
OUT_PATH = BASE_DIR / "assets" / "terrain_relief_color.webp"

NE_URL = "https://naciscdn.org/naturalearth/10m/raster/HYP_HR_SR_OB_DR.zip"
NE_ZIP_NAME = "HYP_HR_SR_OB_DR.zip"
NE_TIF_NAME = "HYP_HR_SR_OB_DR.tif"
PX_PER_DEG = 60.0  # 21600x10800 = 60px/deg

# js/app.js の MercatorProjector と同一の投影定義
W_VIEW, H_VIEW = 1000.0, 700.0
WEST, EAST, SOUTH, NORTH = 66.0, 142.0, 14.0, 55.0
RAD_TO_DEG = 180.0 / math.pi

# index.html の <image id="terrain-relief-img"> の矩形（SVG座標）
IMG_X, IMG_Y, IMG_W, IMG_H = -80.0, -40.0, 1160.0, 780.0
OUT_W, OUT_H = 4640, 3120

# 配色（プレビューで選定: 低地=くすんだ緑、高原=ベージュ、山地=茶、海=水色グレー）
STYLE = dict(
    saturation=0.70,
    contrast=1.07,
    brightness=1.035,
    paper_mix=0.04,
    land_tint=(1.035, 1.0, 0.94),
    paper=(243, 238, 228),
    ocean_deep=(148, 178, 190),
    ocean_shallow=(219, 230, 228),
)


def lat_to_merc(lat: float) -> float:
    lat = max(-80.0, min(80.0, lat))
    return math.log(math.tan(math.pi * 0.25 + math.radians(lat) * 0.5))


def projection() -> tuple[float, float, float, float]:
    span_lng = EAST - WEST
    span_lat = (lat_to_merc(NORTH) - lat_to_merc(SOUTH)) * RAD_TO_DEG
    scale = min(W_VIEW / span_lng, H_VIEW / span_lat)
    pad_y = (H_VIEW - span_lat * scale) * 0.5
    return scale, pad_y, lat_to_merc(NORTH), (W_VIEW - span_lng * scale) * 0.5


def inv_project(x: float, y: float, scale: float, pad_x: float, pad_y: float, north_merc: float) -> tuple[float, float]:
    lng = (x - pad_x) / scale + WEST
    lm = north_merc - (y - pad_y) / (RAD_TO_DEG * scale)
    lat = math.degrees(2.0 * math.atan(math.exp(lm)) - math.pi / 2.0)
    return lng, lat


def download(url: str, dst: Path) -> None:
    ctx = ssl._create_unverified_context()
    req = urllib.request.Request(url, headers={"User-Agent": "ShuijingzhuGIS/1.0 (terrain base build)"})
    print(f"downloading {url} -> {dst}")
    with urllib.request.urlopen(req, timeout=120, context=ctx) as r, open(dst, "wb") as f:
        total = int(r.headers.get("Content-Length", 0))
        n = 0
        while True:
            chunk = r.read(4 * 1024 * 1024)
            if not chunk:
                break
            f.write(chunk)
            n += len(chunk)
            if total and n % (64 * 1024 * 1024) < 4 * 1024 * 1024:
                print(f"  {n / 1048576:.0f}/{total / 1048576:.0f} MB", flush=True)


def ensure_tif(tmp: Path, refresh: bool = False) -> Path:
    tif = tmp / NE_TIF_NAME
    zpath = tmp / NE_ZIP_NAME
    if tif.exists() and not refresh:
        return tif
    if refresh or not zpath.exists():
        download(NE_URL, zpath)
    print("extracting TIF ...", flush=True)
    with zipfile.ZipFile(zpath) as z, z.open(NE_TIF_NAME) as src, open(tif, "wb") as dst:
        while True:
            b = src.read(4 * 1024 * 1024)
            if not b:
                break
            dst.write(b)
    return tif


def warp_to_svg_rect(tif_path: Path) -> np.ndarray:
    scale, pad_y, north_merc, pad_x = projection()
    lon_w, lat_n = inv_project(IMG_X, IMG_Y, scale, pad_x, pad_y, north_merc)
    lon_e, lat_s = inv_project(IMG_X + IMG_W, IMG_Y + IMG_H, scale, pad_x, pad_y, north_merc)
    im = Image.open(tif_path)
    x0 = int(math.floor((lon_w + 180.0) * PX_PER_DEG)) - 2
    x1 = int(math.ceil((lon_e + 180.0) * PX_PER_DEG)) + 2
    y0 = int(math.floor((90.0 - lat_n) * PX_PER_DEG)) - 2
    y1 = int(math.ceil((90.0 - lat_s) * PX_PER_DEG)) + 2
    crop = im.crop((x0, y0, x1, y1))
    crop.load()

    src_x_left = (lon_w + 180.0) * PX_PER_DEG - x0
    src_x_right = (lon_e + 180.0) * PX_PER_DEG - x0
    crop_exact = crop.crop((int(round(src_x_left)), 0, int(round(src_x_right)), crop.size[1]))
    hres = np.asarray(crop_exact.resize((OUT_W, crop_exact.size[1]), Image.Resampling.LANCZOS), dtype=np.float32)

    ys = IMG_Y + (np.arange(OUT_H, dtype=np.float64) + 0.5) / OUT_H * IMG_H
    lm = north_merc - (ys - pad_y) / (RAD_TO_DEG * scale)
    lats = np.degrees(2.0 * np.arctan(np.exp(lm)) - np.pi / 2.0)
    src_y = (90.0 - lats) * PX_PER_DEG - y0 - 0.5
    src_y = np.clip(src_y, 0, hres.shape[0] - 1.001)
    yf = np.floor(src_y).astype(np.int32)
    frac = (src_y - yf).astype(np.float32)[:, None, None]
    out = hres[yf] * (1.0 - frac) + hres[yf + 1] * frac
    print(f"warped: lon {lon_w:.3f}..{lon_e:.3f}, lat {lat_s:.3f}..{lat_n:.3f} -> {OUT_W}x{OUT_H}")
    return np.clip(out, 0, 255).astype(np.uint8)


def style_image(arr: np.ndarray) -> Image.Image:
    st = STYLE
    im = ImageEnhance.Color(Image.fromarray(arr, "RGB")).enhance(st["saturation"])
    im = ImageEnhance.Contrast(im).enhance(st["contrast"])
    im = ImageEnhance.Brightness(im).enhance(st["brightness"])
    land = np.asarray(im, dtype=np.float32) * np.array(st["land_tint"], dtype=np.float32)
    paper = np.array(st["paper"], dtype=np.float32)
    land = land * (1 - st["paper_mix"]) + paper * st["paper_mix"]

    a = arr.astype(np.float32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
    water = ((b - r) > 10) & ((b - g) > -2) & (b > 120)
    t = np.clip((lum - 0.52) / (0.94 - 0.52), 0, 1)[..., None]
    deep = np.array(st["ocean_deep"], dtype=np.float32)
    shal = np.array(st["ocean_shallow"], dtype=np.float32)
    out = np.where(water[..., None], deep * (1 - t) + shal * t, land)
    return Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8), "RGB")


def main() -> int:
    refresh = "--refresh" in sys.argv
    tmp = Path(tempfile.gettempdir()) / "suijingzhu_terrain"
    tmp.mkdir(parents=True, exist_ok=True)
    tif = ensure_tif(tmp, refresh)
    arr = warp_to_svg_rect(tif)
    out = style_image(arr)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    out.save(OUT_PATH, "WEBP", quality=86, method=6)
    print(f"wrote {OUT_PATH} ({OUT_PATH.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
