#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Step 3 (全40巻完全版): 空間同定・流路生成・沿線線形補間・GeoJSON / WebGIS JSバンドル生成。
入力:
  - data/parsed_volumes.json
  - data/shuijingzhu_anchors.json (手作業確定アンカー242条＋主要注文スポット)
  - data/han_wei_gazetteer.json (全40巻 漢〜北魏郡県・山岳・澤地＋巻別bbox＋頭尾座標)
  - data/shuijingzhu_ja_guide.json (12大系統・242条手作業和訳・グロッサリー159語)
  - data/reference_geo.json (CHGISフォールバック・巻別bbox厳格フィルタ)
  - scripts/jing_ja_translator.py (未訳471条の定型構文ガイド和訳)
  - scripts/yangtu_matcher.py / yangtu_geo.py (『水経注図』本図の地名座標への割当。補間の前に試行)
出力:
  - geojson/rivers.geojson
  - geojson/jing_nodes.geojson
  - geojson/zhu_landmarks.geojson
  - geojson/confluences.geojson
  - js/shuijingzhu_atlas_data.js
  - js/shuijingzhu_atlas_texts.js
  - data/geo_accuracy_report.json
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent))

from jing_ja_translator import translate_jing_auto
from zhu_ja_summarizer import (
    CITATION_CATALOG_DEF,
    YUGONG_RELATED_MAP,
    build_zhu_ja_digest,
    filter_real_citations,
    get_system_id_for_vol,
)

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
GEOJSON_DIR = BASE_DIR / "geojson"
JS_DIR = BASE_DIR / "js"
GEOJSON_DIR.mkdir(parents=True, exist_ok=True)
JS_DIR.mkdir(parents=True, exist_ok=True)

CAT_MAP = {
    "tributaries": "支流",
    "cities": "故城",
    "mountains": "山岳",
    "passes": "関津",
    "shrines": "祠廟・陵墓",
}

RIVER_COLORS = {
    "heshui": "#c2590a",
    "fenshui": "#9a2f52",
    "kuaishui": "#a8385c",
    "sushui": "#8c2d5c",
    "wenshui": "#b04163",
    "yuangongshui": "#a64c6b",
    "dongguoshui": "#9e3d59",
    "jinshui": "#7f2344",
    "zhanshui": "#8a364d",
    "jishui": "#0b7a75",
    "luoshui": "#174fa0",
    "yishui": "#1f68b8",
    "chanshui": "#0e7a5a",
    "jianshui": "#3f539f",
    "weishui": "#174fa0",
    "mianshui": "#0d5b8c",
    "qianshui": "#1d73a3",
    "tuanshui": "#2a84ad",
    "junshui": "#1b6a94",
    "funshui": "#156d7f",
    "baishui": "#2480a6",
    "bishui": "#1e7499",
    "huaishui": "#4d3891",
    "jiangshui": "#0b3d7a",
    "yugong_v40": "#9e3d2b",
    "rinan_v40": "#1a685b",
}

# 巻別デフォルトカラー（12大系統・高コントラスト水系パレット）
def vol_color(vol: int) -> str:
    if 1 <= vol <= 5: return "#c2590a"
    if vol == 6: return "#9a2f52"
    if vol in (7, 8): return "#0b7a75"
    if 9 <= vol <= 12: return "#2f5d8a"
    if vol in (13, 14): return "#394d7a"
    if 15 <= vol <= 19: return "#174fa0"
    if vol == 20: return "#0d5b8c"
    if 21 <= vol <= 24: return "#5b3b8c"
    if vol in (25, 26): return "#0e7a5f"
    if 27 <= vol <= 32: return "#0d5b8c"
    if 33 <= vol <= 39: return "#0b3d7a"
    return "#1a685b"


RIVER_RANKS = {
    "heshui": 1, "jiangshui": 1,
    "mianshui": 2, "huaishui": 2, "jishui": 2, "weishui": 2,
    "fenshui": 2, "luoshui": 2,
}


def auto_rank(rid: str, rname: str, count: int) -> int:
    if rid in RIVER_RANKS:
        return RIVER_RANKS[rid]
    if rname in ("濁漳水", "㶟水", "汝水", "潁水", "泗水", "湘水", "贛水", "沅水", "漸江水", "大遼水", "滱水", "汶水", "淇水"):
        return 2
    if count >= 6:
        return 3
    return 4


def dist_deg(a: list[float], b: list[float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def haversine_km(a: list[float], b: list[float]) -> float:
    r = 6371.0
    lon1, lat1, lon2, lat2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    dlon, dlat = lon2 - lon1, lat2 - lat1
    h = math.sin(dlat * 0.5) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon * 0.5) ** 2
    return 2.0 * r * math.asin(math.sqrt(min(1.0, h)))


def in_bbox(pt: list[float], bbox: list[float] | None) -> bool:
    if not bbox:
        return True
    return bbox[0] <= pt[0] <= bbox[2] and bbox[1] <= pt[1] <= bbox[3]


def det_hash_float(key: str, salt: str = "") -> float:
    h = hashlib.md5(f"{key}:{salt}".encode("utf-8")).hexdigest()
    return int(h[:8], 16) / 0xFFFFFFFF


def to_simp(s: str, t2s: dict[str, str]) -> str:
    return "".join(t2s.get(ch, ch) for ch in s)


def extract_clean_place_candidates(text: str) -> list[str]:
    """經文から郡県・山・澤・邑・関の名称候補を優先順で取り出す。"""
    cands: list[str] = []
    # 「〇〇縣」「〇〇山」「〇〇澤」「〇〇谷」「〇〇郡」等
    for m in re.finditer(r"([\u4e00-\u9fff]{1,5})(?:縣|山|澤|湖|池|谷|關|邑|城|津|水|郡)", text):
        full = m.group(0)
        stem = m.group(1)
        # 先頭の前置詞・動詞を軽く除去
        stem = re.sub(r"^(?:出|過|至|在|入|當|經|逕|又東|又西|又南|又北|東北|西北|東南|西南|東|西|南|北|從|自|屈|其|于|於|爲|為|與)+", "", stem)
        if stem and len(stem) >= 1 and stem not in cands:
            cands.append(stem)
        if len(full) >= 2 and full not in cands:
            cands.append(full)
    # 2〜3文字の純粋名詞候補（禹貢「嵩高」「太華」など）
    for m in re.finditer(r"[\u4e00-\u9fff]{2,4}", text):
        s = m.group(0)
        if s not in cands:
            cands.append(s)
    return cands


def match_gazetteer_for_passage(
    jing: str,
    vol: int,
    gaz_places: dict[str, list[float]],
    gaz_keys_sorted: list[str],
    vol_bbox: list[float] | None,
    ref_coords: dict[str, list[float]],
    t2s: dict[str, str],
) -> tuple[list[float] | None, str, str]:
    """(coord, precision, matched_label) を返す。"""
    # Priority 2: han_wei_gazetteer（長い語を優先し、vol_bbox 内をチェック）
    for key in gaz_keys_sorted:
        if len(key) < 2 and key not in ("冀", "鄠", "宛", "鄴", "薊", "魯", "鄒", "陳", "項", "蕭", "沛", "留", "葉", "析", "密", "共", "懷", "唐", "代", "易", "涿", "潞", "甘", "西", "商", "郟", "郾", "蓋", "劇", "膠", "巢", "酃", "郴", "贛", "黟", "歙", "鄞", "灊", "博", "剛", "卞", "郯", "沾", "涉"):
            continue
        if len(key) == 1:
            if not re.search(rf"{re.escape(key)}(?:縣|郡|城|邑|山|澤|之|，|。)", jing):
                continue
        if key in jing:
            pt = gaz_places[key]
            if in_bbox(pt, vol_bbox):
                return ([round(float(pt[0]), 4), round(float(pt[1]), 4)], "anchor", key)

    # Priority 3: reference_geo.json（CHGIS、vol_bbox 内に厳格限定）
    for cand in extract_clean_place_candidates(jing):
        if len(cand) < 2:
            continue
        for k in (cand, cand + "县", cand + "縣", cand + "州"):
            sk = to_simp(k, t2s)
            for kk in (k, sk):
                pt = ref_coords.get(kk)
                if pt and in_bbox(pt, vol_bbox):
                    return ([round(float(pt[0]), 4), round(float(pt[1]), 4)], "chgis", cand)

    return (None, "interpolated", "")


def find_in_ref_geo(
    name: str,
    anchor_coord: list[float],
    ref_coords: dict[str, list[float]],
    t2s: dict[str, str],
    max_deg: float = 1.6,
) -> list[float] | None:
    cleaned = re.sub(r"(?:縣故城|故城|城)$", "", name)
    candidates = [name, cleaned, f"{cleaned}县", f"{cleaned}縣", f"{cleaned}州"]
    for c in candidates:
        sc = to_simp(c, t2s)
        for key in (c, sc):
            pt = ref_coords.get(key)
            if pt and dist_deg(pt, anchor_coord) <= max_deg:
                return [round(float(pt[0]), 4), round(float(pt[1]), 4)]
    return None


def find_direction_hint_in_zhu(zhu: str, term: str) -> tuple[float, float]:
    idx = zhu.find(term)
    if idx < 0:
        return (0.0, 0.0)
    ctx = zhu[max(0, idx - 18) : idx]
    if "東北" in ctx: return (0.7, 0.7)
    if "西北" in ctx: return (-0.7, 0.7)
    if "東南" in ctx: return (0.7, -0.7)
    if "西南" in ctx: return (-0.7, -0.7)
    if "北" in ctx: return (0.0, 1.0)
    if "南" in ctx: return (0.0, -1.0)
    if "東" in ctx: return (1.0, 0.0)
    if "西" in ctx: return (-1.0, 0.0)
    return (0.0, 0.0)


def build_confluences(nodes: list[dict], node_by_id: dict[str, dict]) -> list[dict]:
    confs: list[dict] = []
    seen: set[tuple[str, str, str]] = set()

    for n in nodes:
        if n.get("is_point_collection"):
            continue
        for ev in n.get("tributary_events", []):
            key = (n["id"], ev["name"], ev["kind"])
            if key in seen:
                continue
            seen.add(key)
            d = ev.get("direction", "")
            vec_map = {
                "東": (1, 0), "西": (-1, 0), "南": (0, -1), "北": (0, 1),
                "東南": (0.7, -0.7), "東北": (0.7, 0.7), "西南": (-0.7, -0.7), "西北": (-0.7, 0.7),
            }
            vx, vy = vec_map.get(d, (0.0, 0.7 if ev["kind"] == "inflow" else -0.7))
            scale = 0.55 if n["river_id"] in ("heshui", "jiangshui", "mianshui", "huaishui") else 0.16
            lng, lat = n["coord"]
            tail = [round(lng + vx * scale, 4), round(lat + vy * scale, 4)]
            confs.append({
                "id": f"conf_{n['id']}_{ev['name']}",
                "passage_id": n["id"],
                "vol": n["vol"],
                "river_id": n["river_id"],
                "river_name": n["river_name"],
                "trib_name": ev["name"],
                "kind": ev["kind"],
                "direction": d,
                "coord": n["coord"],
                "tail_coord": tail,
                "label": f"{ev['name']}（{'合流' if ev['kind']=='inflow' else '分流'}）",
            })

    extra_links = [
        ("v15_yi_06", "yishui", "伊水", "luoshui", "inflow", "西南", [112.47, 34.55]),
        ("v15_chan_03", "chanshui", "瀍水", "luoshui", "inflow", "西北", [112.45, 34.71]),
        ("v15_jian_02", "jianshui", "澗水", "luoshui", "inflow", "西", [112.22, 34.66]),
        ("v06_fen_16", "fenshui", "汾水", "heshui", "inflow", "東", [110.72, 35.58]),
        ("v06_kuai_04", "kuaishui", "澮水", "fenshui", "inflow", "東", [111.58, 35.64]),
        ("v06_dg_03", "dongguoshui", "洞過水", "fenshui", "inflow", "東", [112.75, 37.67]),
        ("v06_jin_02", "jinshui", "晉水", "fenshui", "inflow", "西", [112.43, 37.71]),
        ("v06_yg_02", "yuangongshui", "原公水", "fenshui", "inflow", "西", [111.72, 37.28]),
        ("v06_zhan_04", "zhanshui", "湛水", "heshui", "inflow", "北", [112.58, 35.07]),
        ("v19_07", "weishui", "渭水", "heshui", "inflow", "西", [109.76, 34.53]),
        ("v28_16", "mianshui", "沔水（漢水）", "jiangshui", "inflow", "西北", [113.28, 30.68]),
        ("v29_qian_02", "qianshui", "潛水（嘉陵江）", "jiangshui", "inflow", "北", [107.02, 31.02]),
        ("v29_jun_02", "junshui", "均水", "mianshui", "inflow", "北", [111.42, 33.24]),
        ("v29_fun_02", "funshui", "粉水", "mianshui", "inflow", "西", [110.75, 32.06]),
        ("v08_24", "jishui", "菏水（泗水）", "huaishui", "inflow", "西北", [117.85, 33.92]),
    ]
    for pid, _, tname, target_rid, kind, d, tail in extra_links:
        n = node_by_id.get(pid)
        if not n:
            continue
        key = (pid, tname, kind)
        if key in seen:
            continue
        seen.add(key)
        confs.append({
            "id": f"conf_link_{pid}",
            "passage_id": pid,
            "vol": n["vol"],
            "river_id": target_rid,
            "river_name": n["river_name"],
            "trib_name": tname,
            "kind": kind,
            "direction": d,
            "coord": n["coord"],
            "tail_coord": tail,
            "label": f"{tname}（合流）",
        })

    return confs


def make_label_from_jing(jing: str, river_name: str, matched: str, is_pt: bool) -> str:
    if is_pt:
        m = re.match(r"^([^，。]{2,8}?)(?:爲|在|，)", jing)
        if m:
            return m.group(1)
    if matched:
        return f"{matched}"
    s = re.sub(r"^(?:又東北過|又西北過|又東南過|又西南過|又東過|又西過|又南過|又北過|東北過|西北過|東南過|西南過|東過|西過|南過|北過|又東至|又西至|又南至|又北至|又東|又西|又南|又北|出)", "", jing)
    s = re.split(r"[，。；]", s)[0].strip()
    return s[:10] if s else river_name


def main() -> int:
    parsed = json.loads((DATA_DIR / "parsed_volumes.json").read_text(encoding="utf-8"))
    anchors = json.loads((DATA_DIR / "shuijingzhu_anchors.json").read_text(encoding="utf-8"))
    gaz = json.loads((DATA_DIR / "han_wei_gazetteer.json").read_text(encoding="utf-8"))
    ja_guide = json.loads((DATA_DIR / "shuijingzhu_ja_guide.json").read_text(encoding="utf-8"))
    curated_zhu_raw = json.loads((DATA_DIR / "zhu_ja_curated.json").read_text(encoding="utf-8"))
    curated_zhu_entries = curated_zhu_raw.get("entries", {})
    zhu_trans_path = DATA_DIR / "zhu_translations_ja.json"
    zhu_trans = json.loads(zhu_trans_path.read_text(encoding="utf-8")) if zhu_trans_path.exists() else {"preface": "", "passages": {}}
    zhu_ja_full_map = zhu_trans.get("passages", {})
    preface_full_ja = (zhu_trans.get("preface") or "").strip()
    ref_geo = json.loads((DATA_DIR / "reference_geo.json").read_text(encoding="utf-8"))

    passage_anchors = anchors.get("passage_anchors", {})
    landmark_anchors = anchors.get("landmark_anchors", {})
    # 同名異所対策: 河川ID → {地名: [lon, lat]} の上書き（landmark_anchors は既定値）
    landmark_anchor_overrides = anchors.get("landmark_anchor_overrides", {})
    river_paths_extra = anchors.get("river_paths_extra", {})
    gaz_places = gaz.get("places", {})
    gaz_keys_sorted = sorted(gaz_places.keys(), key=len, reverse=True)
    vol_bboxes = gaz.get("vol_bbox", {})
    river_endpoints = gaz.get("river_endpoints", {})

    jing_ja_map = ja_guide.get("jing_translations", {})
    glossary = ja_guide.get("glossary", [])
    glossary_terms = sorted([g["term"] for g in glossary], key=len, reverse=True)

    ref_coords: dict[str, list[float]] = {}
    ref_coords.update(ref_geo.get("prefCoords", {}))
    ref_coords.update(ref_geo.get("settlementCoords", {}))
    t2s = ref_geo.get("charT2S", {})

    # 『水経注図』本図の地名座標マッチャー（補間フォールバックの前に試す）
    yt_matcher = None
    try:
        from yangtu_geo import load_main_toponyms
        from yangtu_matcher import YangtuMatcher
        yt_matcher = YangtuMatcher(load_main_toponyms(), t2s)
        print(f"Yangtu matcher ready: {len(yt_matcher.FIG)} main-map toponyms")
    except Exception as e:  # 図DBキャッシュが無い環境などでは従来の補間にフォールバック
        print(f"[warn] Yangtu matcher disabled: {e}")

    all_nodes: list[dict] = []
    texts_bundle: dict[str, dict] = {}
    prec_counts: Counter[str] = Counter()
    ja_manual_count = 0
    ja_auto_count = 0
    zhu_ja_counts: Counter[str] = Counter()
    zhu_ja_full_count = 0

    order_global = 0
    for vdata in parsed["volumes"]:
        vol = vdata["vol"]
        bbox = vol_bboxes.get(str(vol))
        for p in vdata["passages"]:
            pid = p["id"]
            order_global += 1
            is_pt = bool(p.get("is_point_collection", False))

            anc = passage_anchors.get(pid)
            if anc:
                coord = [round(float(anc["coord"][0]), 4), round(float(anc["coord"][1]), 4)]
                label = anc["label"]
                modern_loc = anc["modern_loc"]
                segment_type = anc.get("segment_type", "real")
                precision = anc.get("precision", "anchor")
            else:
                gcoord, gprec, gmatch = match_gazetteer_for_passage(
                    p["jing"], vol, gaz_places, gaz_keys_sorted, bbox, ref_coords, t2s
                )
                coord = gcoord
                precision = gprec
                segment_type = "real"
                label = make_label_from_jing(p["jing"], p["river_name"], gmatch, is_pt)
                if gprec == "anchor":
                    modern_loc = f"歴史地名ガゼッティア比定（{gmatch}）"
                elif gprec == "chgis":
                    modern_loc = f"CHGIS近傍突合（{gmatch}）"
                else:
                    modern_loc = f"流路線形補間（卷{vol}・{p['river_name']}）"

            prec_counts[precision] += 1

            ja_entry = jing_ja_map.get(pid)
            if ja_entry and ja_entry.get("ja"):
                jing_ja = ja_entry["ja"]
                point_note_ja = ja_entry.get("note", "")
                ja_manual_count += 1
            else:
                jing_ja = translate_jing_auto(p["jing"], p["river_name"], is_pt)
                if not is_pt:
                    point_note_ja = "※定型構文による現代語ガイド訳"
                elif p["river_id"] == "rinan_v40":
                    point_note_ja = "※巻40『江以南至日南郡二十水』の項目（20の独立河川一覧・流路非連結）"
                else:
                    point_note_ja = "※『尚書・禹貢』山水澤地所在の項目"
                ja_auto_count += 1

            zhu_text = p.get("zhu", "")
            gloss_hits = [t for t in glossary_terms if t in zhu_text or t in p.get("jing", "")]
            real_cits = filter_real_citations(p["ner"].get("citations", []))
            zhu_digest = build_zhu_ja_digest(p, curated_zhu_entries.get(pid))
            zhu_ja_full = (zhu_ja_full_map.get(pid) or "").strip() if zhu_text else ""
            if zhu_ja_full:
                zhu_ja_full_count += 1
            zhu_ja_counts[zhu_digest["zhu_ja_type"]] += 1

            node = {
                "id": pid,
                "order": order_global,
                "vol": vol,
                "sys_id": get_system_id_for_vol(vol),
                "river_id": p["river_id"],
                "river_name": p["river_name"],
                "is_point_collection": is_pt,
                "seq_in_vol_river": p["seq_in_vol_river"],
                "label": label,
                "coord": coord,
                "modern_loc": modern_loc,
                "segment_type": segment_type,
                "precision": precision,
                "direction": p["direction"],
                "actions": p["actions"],
                "jing": p["jing"],
                "jing_ja": jing_ja,
                "point_note_ja": point_note_ja,
                "zhu_len": len(zhu_text),
                "has_zhu": bool(zhu_text),
                "has_zhu_ja_full": bool(zhu_ja_full),
                "has_curated_zhu_ja": zhu_digest["zhu_ja_type"] == "curated",
                "real_citations": real_cits,
                "cit_count": len(real_cits),
                "tributary_events": p["tributary_events"],
                "ner": p["ner"],
                "glossary_hits": gloss_hits[:14],
            }
            all_nodes.append(node)
            texts_bundle[pid] = {
                "jing": p["jing"],
                "jing_ja": jing_ja,
                "zhu": zhu_text,
                "zhu_ja_full": zhu_ja_full,
                "glossary_hits": gloss_hits,
                **zhu_digest,
            }

    # Priority 4: 未同定ノードを同一河川内の前後アンカー（または river_endpoints）で線形補間
    nodes_by_river: dict[str, list[dict]] = {}
    for n in all_nodes:
        nodes_by_river.setdefault(n["river_id"], []).append(n)

    for rid, rnodes in nodes_by_river.items():
        rname = rnodes[0]["river_name"]
        ep = river_endpoints.get(rname)
        bbox = vol_bboxes.get(str(rnodes[0]["vol"]))
        cnt = len(rnodes)
        for i, n in enumerate(rnodes):
            if n["coord"] is not None:
                continue
            prev_idx = next((j for j in range(i - 1, -1, -1) if rnodes[j]["coord"]), None)
            next_idx = next((j for j in range(i + 1, cnt) if rnodes[j]["coord"]), None)
            if prev_idx is not None and next_idx is not None:
                p0, p1 = rnodes[prev_idx]["coord"], rnodes[next_idx]["coord"]
                t = (i - prev_idx) / max(1, (next_idx - prev_idx))
                n["coord"] = [round(p0[0] + (p1[0] - p0[0]) * t, 4), round(p0[1] + (p1[1] - p0[1]) * t, 4)]
            elif ep:
                t = i / max(1, cnt - 1) if cnt > 1 else 0.5
                p0, p1 = ep[0], ep[1]
                n["coord"] = [round(p0[0] + (p1[0] - p0[0]) * t, 4), round(p0[1] + (p1[1] - p0[1]) * t, 4)]
            elif prev_idx is not None:
                p0 = rnodes[prev_idx]["coord"]
                n["coord"] = [round(p0[0] + 0.14 * (i - prev_idx), 4), round(p0[1], 4)]
            elif next_idx is not None:
                p1 = rnodes[next_idx]["coord"]
                n["coord"] = [round(p1[0] - 0.14 * (next_idx - i), 4), round(p1[1], 4)]
            elif bbox:
                cx = (bbox[0] + bbox[2]) * 0.5
                cy = (bbox[1] + bbox[3]) * 0.5
                ang = det_hash_float(n["id"], "fb") * math.tau
                n["coord"] = [round(cx + math.cos(ang) * 0.4, 4), round(cy + math.sin(ang) * 0.4, 4)]
            else:
                n["coord"] = [112.5, 34.7]

            # 投影範囲内に安全クランプ
            n["coord"][0] = max(67.0, min(141.0, n["coord"][0]))
            n["coord"][1] = max(15.0, min(54.0, n["coord"][1]))

    node_by_id = {n["id"]: n for n in all_nodes}

    # 巻40『禹貢』等 → 本編の詳しい酈道元注への相互参照を付与
    related_link_count = 0
    for pid, target_ids in YUGONG_RELATED_MAP.items():
        src = node_by_id.get(pid)
        if not src:
            continue
        refs = []
        for tid in target_ids:
            tgt = node_by_id.get(tid)
            if tgt and tgt.get("zhu_len", 0) > 0:
                refs.append({
                    "id": tgt["id"],
                    "vol": tgt["vol"],
                    "river_name": tgt["river_name"],
                    "label": tgt["label"],
                    "zhu_len": tgt["zhu_len"],
                    "has_curated": bool(tgt.get("has_curated_zhu_ja", False)),
                })
        if refs:
            src["related_passages"] = refs
            texts_bundle[pid]["related_passages"] = refs
            related_link_count += len(refs)
    print(f"Cross-reference links attached: {related_link_count} (across {sum(1 for n in all_nodes if n.get('related_passages'))} passages)")

    # 2. 河川流路ライン（LineString）の構築
    rivers_meta: list[dict] = []
    river_features: list[dict] = []

    priority_order = [
        "heshui", "jiangshui", "mianshui", "huaishui", "jishui", "weishui",
        "fenshui", "luoshui", "yishui", "chanshui", "jianshui",
    ]
    river_order = [r for r in priority_order if r in nodes_by_river] + [
        r for r in nodes_by_river if r not in priority_order
    ]

    hydro_paths_file = DATA_DIR / "shuijingzhu_hydro_paths.json"
    hydro_paths_override: dict[str, dict] = {}
    if hydro_paths_file.is_file():
        try:
            hydro_raw = json.loads(hydro_paths_file.read_text(encoding="utf-8"))
            hydro_paths_override = hydro_raw.get("segments", {})
            print(f"Loaded HydroRIVERS routed paths: {len(hydro_paths_override)} segments")
        except Exception as e:
            print(f"[WARN] Failed to load {hydro_paths_file.name}: {e}")

    baseline_segments: list[dict] = []

    for rid in river_order:
        rnodes = nodes_by_river[rid]
        rname = rnodes[0]["river_name"]
        is_pt = bool(rnodes[0].get("is_point_collection", False))
        color = RIVER_COLORS.get(rid, vol_color(rnodes[0]["vol"]))
        rank = auto_rank(rid, rname, len(rnodes))

        segments: list[dict] = []
        if is_pt:
            segments = []  # 禹貢山水澤地所在は地点群のみ（折れ線を描かない）
        elif rid == "heshui":
            segments = [
                {"seg_id": "heshui_real", "segment_type": "real", "label": "河水（実河道・積石〜渤海）", "coords": river_paths_extra["heshui_real_smooth"]},
                {"seg_id": "heshui_myth", "segment_type": "myth_subterranean", "label": "河水（崑崙〜蒲昌海〜伏流伝説区間）", "coords": river_paths_extra["heshui_myth_smooth"]},
                {"seg_id": "heshui_congling", "segment_type": "myth_subterranean", "label": "蔥嶺北源（タリム河系・概念流路）", "coords": river_paths_extra["heshui_congling_branch"]},
            ]
        elif rid == "jishui":
            segments = [
                {"seg_id": "jishui_north", "segment_type": "real", "label": "濟水（北支本流・王屋〜渤海）", "coords": river_paths_extra["jishui_north_smooth"]},
                {"seg_id": "jishui_south", "segment_type": "real", "label": "濟水（南支・菏水〜彭城〜淮水）", "coords": river_paths_extra["jishui_south_he"]},
            ]
        elif rid == "mianshui":
            segments = [
                {"seg_id": "mianshui_upper", "segment_type": "real", "label": "沔水／漢水（沮県〜夏口）", "coords": river_paths_extra["mianshui_upper_smooth"]},
                {"seg_id": "mianshui_lower", "segment_type": "real", "label": "沔水下流（古水経の江漢合流〜東海）", "coords": river_paths_extra["mianshui_lower_jiang"]},
            ]
        elif f"{rid}_smooth" in river_paths_extra:
            segments = [{
                "seg_id": f"{rid}_main", "segment_type": "real", "label": f"{rname}（復元流路）", "coords": river_paths_extra[f"{rid}_smooth"]
            }]
        elif len(rnodes) >= 2:
            coords = [n["coord"] for n in rnodes]
            segments = [{
                "seg_id": f"{rid}_main", "segment_type": "real", "label": f"{rname}（復元流路）", "coords": coords
            }]
        elif rid not in ("yugong_v40", "rinan_v40") and rname in river_endpoints:
            # 1条のみの河川は頭尾座標で短い流路を描く
            segments = [{
                "seg_id": f"{rid}_main", "segment_type": "real", "label": f"{rname}（復元流路）", "coords": river_endpoints[rname]
            }]

        for seg in segments:
            baseline_segments.append({
                "seg_id": seg["seg_id"],
                "river_id": rid,
                "river_name": rname,
                "rank": rank,
                "segment_type": seg["segment_type"],
                "label": seg["label"],
                "coords": seg["coords"],
            })
            ov = hydro_paths_override.get(seg["seg_id"])
            if ov and isinstance(ov.get("coords"), list) and len(ov["coords"]) >= 2:
                seg["coords"] = ov["coords"]
                seg["geometry_source"] = ov.get("geometry_source", "hydrorivers")
            else:
                seg["geometry_source"] = "historical_myth" if seg["segment_type"] == "myth_subterranean" else "baseline"

        for seg in segments:
            river_features.append({
                "type": "Feature",
                "properties": {
                    "river_id": rid,
                    "river_name": rname,
                    "seg_id": seg["seg_id"],
                    "label": seg["label"],
                    "segment_type": seg["segment_type"],
                    "geometry_source": seg.get("geometry_source", "baseline"),
                    "rank": rank,
                    "color": color,
                    "node_count": len(rnodes),
                },
                "geometry": {
                    "type": "LineString",
                    "coordinates": seg["coords"],
                },
            })

        rivers_meta.append({
            "id": rid,
            "name": rname,
            "color": color,
            "rank": rank,
            "is_point_collection": is_pt,
            "vols": sorted(set(n["vol"] for n in rnodes)),
            "node_ids": [n["id"] for n in rnodes],
            "node_count": len(rnodes),
            "segments": segments,
        })

    (DATA_DIR / "rivers_baseline_waypoints.json").write_text(
        json.dumps({"segments": baseline_segments}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )

    # 3. 注文抽出スポット（zhu_landmarks）
    landmarks: list[dict] = []
    exact_lm_count = 0
    ref_geo_lm_count = 0
    yangtu_lm_count = 0
    interp_lm_count = 0
    yangtu_level_counts: Counter[int] = Counter()
    seen_lm_in_river: set[tuple[str, str]] = set()

    for rid, rnodes in nodes_by_river.items():
        if rid in ("heshui", "jiangshui", "mianshui", "huaishui", "jishui", "weishui"):
            base_spread = 0.22
        elif rid in ("fenshui", "luoshui", "yishui"):
            base_spread = 0.08
        else:
            base_spread = 0.06

        for idx, n in enumerate(rnodes):
            zhu_text = texts_bundle[n["id"]]["zhu"]
            if not zhu_text:
                continue
            p0 = n["coord"]
            p1 = rnodes[idx + 1]["coord"] if (idx + 1 < len(rnodes) and not n["is_point_collection"]) else p0
            use_p1 = p1 if dist_deg(p0, p1) < 2.8 else p0

            for ner_key, cat_ja in CAT_MAP.items():
                for lm_name in n["ner"].get(ner_key, []):
                    dedup_key = (rid, lm_name)
                    if dedup_key in seen_lm_in_river:
                        continue
                    seen_lm_in_river.add(dedup_key)

                    # まず河川別オーバーライド（同名異所の地名を当該河川の位置に固定）、
                    # 無ければ従来どおり地名のみの既定辞書を参照する。
                    river_lm_overrides = landmark_anchor_overrides.get(rid, {})
                    exact_pt = river_lm_overrides.get(lm_name)
                    if not exact_pt:
                        exact_pt = landmark_anchors.get(lm_name)
                    if not exact_pt:
                        stem = re.sub(r"(?:縣故城|故城|城)$", "", lm_name)
                        if stem in river_lm_overrides:
                            exact_pt = river_lm_overrides[stem]
                        elif stem in landmark_anchors and dist_deg(landmark_anchors[stem], p0) < 2.2:
                            exact_pt = landmark_anchors[stem]
                        elif stem in gaz_places and dist_deg(gaz_places[stem], p0) < 1.8:
                            exact_pt = gaz_places[stem]

                    yt_meta: dict = {}
                    if exact_pt:
                        coord = [round(float(exact_pt[0]), 4), round(float(exact_pt[1]), 4)]
                        coord_method = "exact"
                        exact_lm_count += 1
                    else:
                        ref_pt = find_in_ref_geo(lm_name, p0, ref_coords, t2s, max_deg=1.1)
                        if ref_pt:
                            coord = ref_pt
                            coord_method = "ref_geo"
                            ref_geo_lm_count += 1
                        elif yt_matcher is not None and (yt := yt_matcher.match(
                            {"name": lm_name, "cat": cat_ja, "vol": n["vol"], "river_name": n["river_name"]},
                            p0, use_p1, precision=n["precision"],
                        )):
                            # 数式補間の代わりに、『水経注図』本図の地名座標を採用
                            coord = yt["coord"]
                            coord_method = "yangtu"
                            yangtu_lm_count += 1
                            yangtu_level_counts[yt["mlvl"]] += 1
                            yt_meta = {
                                "yangtu_object_id": yt["object_id"],
                                "yangtu_label": yt["label"],
                                "yangtu_level": yt["mlvl"],
                                "yangtu_token": yt["tok"],
                                "yangtu_score": yt["score"],
                                "yangtu_d_km": yt["d_km"],
                                "yangtu_same_vol": yt["same_vol"],
                                "yangtu_water_match": yt["water_match"],
                            }
                        else:
                            t = 0.08 + 0.72 * det_hash_float(lm_name, n["id"] + "_t")
                            bx = p0[0] + (use_p1[0] - p0[0]) * t
                            by = p0[1] + (use_p1[1] - p0[1]) * t
                            dx_h, dy_h = find_direction_hint_in_zhu(zhu_text, lm_name)
                            ang = det_hash_float(lm_name, n["id"] + "_a") * math.tau
                            mag = base_spread * (0.35 + 0.65 * det_hash_float(lm_name, n["id"] + "_m"))
                            ox = dx_h * base_spread * 0.55 + math.cos(ang) * mag
                            oy = dy_h * base_spread * 0.55 + math.sin(ang) * mag
                            coord = [
                                round(max(67.0, min(141.0, bx + ox)), 4),
                                round(max(15.0, min(54.0, by + oy)), 4),
                            ]
                            coord_method = "interpolated"
                            interp_lm_count += 1

                    pos = zhu_text.find(lm_name)
                    if pos >= 0:
                        s_i = max(0, pos - 22)
                        e_i = min(len(zhu_text), pos + len(lm_name) + 34)
                        snippet = ("…" if s_i > 0 else "") + zhu_text[s_i:e_i] + ("…" if e_i < len(zhu_text) else "")
                    else:
                        snippet = ""

                    parent_dist_km = round(haversine_km(coord, p0), 1)
                    is_distant_ref = bool(coord_method in ("exact", "ref_geo") and parent_dist_km >= 200.0)

                    landmarks.append({
                        "id": f"lm_{len(landmarks)+1:05d}",
                        "name": lm_name,
                        "cat": cat_ja,
                        "vol": n["vol"],
                        "river_id": rid,
                        "river_name": n["river_name"],
                        "passage_id": n["id"],
                        "passage_label": n["label"],
                        "coord": coord,
                        "coord_method": coord_method,
                        "parent_dist_km": parent_dist_km,
                        "is_distant_ref": is_distant_ref,
                        "snippet": snippet,
                        **yt_meta,
                    })

    # 4. 合流・分流ベクトル
    confluences = build_confluences(all_nodes, node_by_id)

    # 5. 引用典籍ランキング＆主要22典籍カタログ（12大地域別集計）
    cit_counter: Counter[str] = Counter()
    cit_by_sys: dict[str, Counter[str]] = {}
    for n in all_nodes:
        for c in n["real_citations"]:
            cit_counter[c] += 1
            cit_by_sys.setdefault(c, Counter())[n["sys_id"]] += 1
    top_citations = [{"name": k, "count": v} for k, v in cit_counter.most_common(30)]

    sys_order = [s["id"] for s in ja_guide.get("systems", []) if s["id"] != "ALL"]
    citation_catalog = []
    for meta in CITATION_CATALOG_DEF:
        name = meta["name"]
        sc = cit_by_sys.get(name, Counter())
        by_sys = {sid: int(sc.get(sid, 0)) for sid in sys_order if sc.get(sid, 0) > 0}
        citation_catalog.append({
            **meta,
            "total_passages": int(cit_counter.get(name, 0)),
            "by_system": by_sys,
        })

    # 6. GeoJSON 書き出し
    def write_geojson(fname: str, features: list[dict]) -> None:
        fc = {"type": "FeatureCollection", "features": features}
        (GEOJSON_DIR / fname).write_text(json.dumps(fc, ensure_ascii=False), encoding="utf-8")

    write_geojson("rivers.geojson", river_features)
    write_geojson(
        "jing_nodes.geojson",
        [
            {
                "type": "Feature",
                "properties": {
                    "id": n["id"], "vol": n["vol"], "river_id": n["river_id"],
                    "river_name": n["river_name"], "label": n["label"],
                    "modern_loc": n["modern_loc"], "segment_type": n["segment_type"],
                    "precision": n["precision"], "is_point_collection": n["is_point_collection"],
                    "jing": n["jing"], "jing_ja": n["jing_ja"], "zhu_len": n["zhu_len"],
                },
                "geometry": {"type": "Point", "coordinates": n["coord"]},
            }
            for n in all_nodes
        ],
    )
    write_geojson(
        "zhu_landmarks.geojson",
        [
            {
                "type": "Feature",
                "properties": {
                    "id": lm["id"], "name": lm["name"], "cat": lm["cat"],
                    "vol": lm["vol"], "river_id": lm["river_id"],
                    "river_name": lm["river_name"], "passage_id": lm["passage_id"],
                    "coord_method": lm["coord_method"],
                    "parent_dist_km": lm["parent_dist_km"],
                    "is_distant_ref": lm["is_distant_ref"],
                    "snippet": lm["snippet"],
                    **{k: lm[k] for k in ("yangtu_object_id", "yangtu_label", "yangtu_level", "yangtu_token",
                                          "yangtu_score", "yangtu_d_km", "yangtu_same_vol", "yangtu_water_match") if k in lm},
                },
                "geometry": {"type": "Point", "coordinates": lm["coord"]},
            }
            for lm in landmarks
        ],
    )
    write_geojson(
        "confluences.geojson",
        [
            {
                "type": "Feature",
                "properties": {
                    "id": c["id"], "passage_id": c["passage_id"],
                    "river_id": c["river_id"], "trib_name": c["trib_name"],
                    "kind": c["kind"], "direction": c["direction"], "label": c["label"],
                },
                "geometry": {"type": "LineString", "coordinates": [c["tail_coord"], c["coord"]]},
            }
            for c in confluences
        ],
    )
    write_geojson(
        "citations.geojson",
        [
            {
                "type": "Feature",
                "properties": {
                    "id": n["id"], "vol": n["vol"], "sys_id": n["sys_id"],
                    "river_id": n["river_id"], "river_name": n["river_name"],
                    "label": n["label"], "cit_count": n["cit_count"],
                    "citations": n["real_citations"],
                    "has_curated_zhu_ja": n["has_curated_zhu_ja"],
                },
                "geometry": {"type": "Point", "coordinates": n["coord"]},
            }
            for n in all_nodes
            if n["cit_count"] > 0
        ],
    )

    # 7. 精度レポート
    lm_name_coord_counts = Counter((lm["name"], tuple(lm["coord"])) for lm in landmarks)
    dup_nc_groups = sum(1 for v in lm_name_coord_counts.values() if v > 1)
    dup_nc_extra = sum(v - 1 for v in lm_name_coord_counts.values() if v > 1)
    gt100_by_method: Counter[str] = Counter()
    gt200_by_method: Counter[str] = Counter()
    for lm in landmarks:
        if lm["parent_dist_km"] > 100.0:
            gt100_by_method[lm["coord_method"]] += 1
        if lm["parent_dist_km"] > 200.0:
            gt200_by_method[lm["coord_method"]] += 1
    distant_ref_count = sum(1 for lm in landmarks if lm["is_distant_ref"])

    anchored_total = prec_counts["anchor"] + prec_counts["mythic"] + prec_counts["region"] + prec_counts["chgis"]
    report = {
        "total_volumes": parsed["meta"]["volume_count"],
        "total_rivers": len(rivers_meta),
        "total_passages": len(all_nodes),
        "anchored_passages": anchored_total,
        "passage_anchor_breakdown": dict(prec_counts),
        "passage_anchor_rate_pct": round(anchored_total / max(1, len(all_nodes)) * 100, 1),
        "jing_ja_translated": ja_manual_count + ja_auto_count,
        "jing_ja_manual": ja_manual_count,
        "jing_ja_auto": ja_auto_count,
        "jing_ja_coverage_pct": round((ja_manual_count + ja_auto_count) / max(1, len(all_nodes)) * 100, 1),
        "curated_zhu_ja_count": int(zhu_ja_counts["curated"]),
        "auto_digest_zhu_ja_count": int(zhu_ja_counts["auto_digest"]),
        "zhu_ja_full_count": zhu_ja_full_count,
        "zhu_with_text_total": sum(1 for n in all_nodes if n["has_zhu"]),
        "zhu_ja_full_coverage_pct": round(zhu_ja_full_count / max(1, sum(1 for n in all_nodes if n["has_zhu"])) * 100, 1),
        "no_zhu_count": int(zhu_ja_counts["none"]),
        "citing_passages_total": sum(1 for n in all_nodes if n["cit_count"] > 0),
        "citation_catalog_count": len(citation_catalog),
        "zhu_landmarks_total": len(landmarks),
        "zhu_landmarks_unique_name_coord": len(lm_name_coord_counts),
        "zhu_landmarks_dup_name_coord_groups": dup_nc_groups,
        "zhu_landmarks_dup_name_coord_extra": dup_nc_extra,
        "zhu_landmarks_exact": exact_lm_count,
        "zhu_landmarks_ref_geo": ref_geo_lm_count,
        "zhu_landmarks_yangtu": yangtu_lm_count,
        "zhu_landmarks_yangtu_pct": round(yangtu_lm_count / max(1, len(landmarks)) * 100, 1),
        "zhu_landmarks_yangtu_levels": {str(k): v for k, v in sorted(yangtu_level_counts.items())},
        "zhu_landmarks_interpolated": interp_lm_count,
        "zhu_landmarks_gt100km": {
            "total": int(sum(gt100_by_method.values())),
            "by_method": dict(sorted(gt100_by_method.items())),
        },
        "zhu_landmarks_gt200km": {
            "total": int(sum(gt200_by_method.values())),
            "by_method": dict(sorted(gt200_by_method.items())),
        },
        "zhu_landmarks_distant_ref_count": distant_ref_count,
        "confluences_total": len(confluences),
        "glossary_terms": len(glossary),
        "top_citations": top_citations[:20],
        "cat_breakdown": dict(Counter(lm["cat"] for lm in landmarks)),
    }
    (DATA_DIR / "geo_accuracy_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # 8. JS バンドル書き出し（初期ロード軽量化のため landmarks / texts を分割）
    lm_counts = Counter(lm["passage_id"] for lm in landmarks)
    for n in all_nodes:
        n["lm_count"] = int(lm_counts.get(n["id"], 0))

    # 8a. 注文テキストを系統別チャンク js/texts/<sys_id>.js に分割
    texts_dir = JS_DIR / "texts"
    texts_dir.mkdir(parents=True, exist_ok=True)
    node_sys_map = {n["id"]: n["sys_id"] for n in all_nodes}
    texts_by_sys: dict[str, dict] = {}
    for pid, tobj in texts_bundle.items():
        sid = node_sys_map.get(pid) or "other"
        texts_by_sys.setdefault(sid, {})[pid] = tobj

    for old_f in texts_dir.glob("*.js"):
        if old_f.stem not in texts_by_sys:
            old_f.unlink()

    for sid, chunk in sorted(texts_by_sys.items()):
        payload = json.dumps(chunk, ensure_ascii=False, separators=(",", ":"))
        (texts_dir / f"{sid}.js").write_text(
            "window.__SJZ_TEXT_CHUNKS=window.__SJZ_TEXT_CHUNKS||{};"
            f"window.__SJZ_TEXT_CHUNKS[{json.dumps(sid)}]={payload};\n",
            encoding="utf-8",
        )

    # 8b. 注文抽出スポットをコンパクト配列形式で js/shuijingzhu_atlas_landmarks.js に分離
    lm_cats = ["支流", "故城", "山岳", "関津", "祠廟・陵墓"]
    lm_methods = ["interpolated", "yangtu", "exact", "ref_geo"]
    cat_to_idx = {c: i for i, c in enumerate(lm_cats)}
    method_to_idx = {m: i for i, m in enumerate(lm_methods)}
    compact_lms = []
    for lm in landmarks:
        coord = lm["coord"]
        row = [
            lm["id"],
            lm["name"],
            cat_to_idx.get(lm["cat"], lm["cat"]),
            lm["passage_id"],
            round(float(coord[0]), 4),
            round(float(coord[1]), 4),
            method_to_idx.get(lm["coord_method"], lm["coord_method"]),
            lm.get("snippet", ""),
        ]
        if lm["coord_method"] == "yangtu":
            row.extend([
                lm.get("yangtu_label", ""),
                lm.get("yangtu_level"),
                lm.get("yangtu_d_km"),
                1 if lm.get("yangtu_same_vol") else 0,
                lm.get("yangtu_water_match"),
            ])
        compact_lms.append(row)

    (JS_DIR / "shuijingzhu_atlas_landmarks.js").write_text(
        "window.__SJZ_LANDMARKS_CATS="
        + json.dumps(lm_cats, ensure_ascii=False, separators=(",", ":"))
        + ";window.__SJZ_LANDMARKS_METHODS="
        + json.dumps(lm_methods, ensure_ascii=False, separators=(",", ":"))
        + ";window.__SJZ_LANDMARKS="
        + json.dumps(compact_lms, ensure_ascii=False, separators=(",", ":"))
        + ";\n",
        encoding="utf-8",
    )

    # 8c. コアバンドル（初期表示に必要な最小限）
    # S1再発防止: 系統ラベルの条数・川数を実ノード集計から自動同期する
    sys_node_counts = Counter(n["sys_id"] for n in all_nodes)
    sys_river_sets: dict[str, set[str]] = {}
    for n in all_nodes:
        sys_river_sets.setdefault(n["sys_id"], set()).add(n["river_id"])
    synced_systems: list[dict] = []
    for raw_sys in ja_guide.get("systems", []):
        s = dict(raw_sys)
        sid = s["id"]
        nc = len(all_nodes) if sid == "ALL" else int(sys_node_counts.get(sid, 0))
        rc = len(rivers_meta) if sid == "ALL" else len(sys_river_sets.get(sid, set()))
        s["node_count"] = nc
        s["river_count"] = rc
        if "vols" in s and isinstance(s["vols"], str):
            s["vols"] = re.sub(r"\d+条", f"{nc}条", s["vols"])
            s["vols"] = re.sub(r"\d+川", f"{rc}川", s["vols"])
        if sid == "ALL":
            if "reading" in s and isinstance(s["reading"], str):
                s["reading"] = re.sub(r"\d+条", f"{nc}条", s["reading"])
                s["reading"] = re.sub(r"\d+水系", f"{rc}水系", s["reading"])
            if "summary_ja" in s and isinstance(s["summary_ja"], str):
                s["summary_ja"] = re.sub(r"\d+条", f"{nc}条", s["summary_ja"])
                s["summary_ja"] = re.sub(r"\d+水系", f"{rc}水系", s["summary_ja"])
        synced_systems.append(s)

    atlas_data = {
        "meta": {
            "title": "水經注・歴史水系輿図（全四十巻完全版）",
            "edition": "Wikisource『水經注』全40巻＋原序",
            "reference_year": 520,
            "li_to_km": 0.415,
            "stats": report,
        },
        "preface": {
            "title": parsed["preface"]["title"],
            "author": parsed["preface"]["author"],
            "text": parsed["preface"]["text"],
            "ja": {**ja_guide.get("preface_ja", {}), "full_ja": preface_full_ja},
        },
        "systems": synced_systems,
        "rivers": rivers_meta,
        "nodes": all_nodes,
        "landmarks": [],
        "landmarks_external": "js/shuijingzhu_atlas_landmarks.js",
        "texts_dir": "js/texts",
        "text_chunk_ids": sorted(texts_by_sys.keys()),
        "confluences": confluences,
        "glossary": glossary,
        "top_citations": top_citations,
        "citation_catalog": citation_catalog,
    }
    (JS_DIR / "shuijingzhu_atlas_data.js").write_text(
        "window.SHUIJINGZHU_DATA=" + json.dumps(atlas_data, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )
    legacy_texts_js = JS_DIR / "shuijingzhu_atlas_texts.js"
    if legacy_texts_js.exists():
        legacy_texts_js.unlink()

    print("=== Full 40-Volume Build & Accuracy Report ===")
    print(f"Volumes / Rivers     : {report['total_volumes']} / {report['total_rivers']}")
    print(f"Passages total       : {report['total_passages']}")
    print(f"Anchor breakdown     : {report['passage_anchor_breakdown']} (anchored+chgis={report['passage_anchor_rate_pct']}%)")
    print(f"Jing JA translations : {report['jing_ja_translated']} ({report['jing_ja_coverage_pct']}%) [manual={ja_manual_count}, auto={ja_auto_count}]")
    print(f"Zhu landmarks total  : {report['zhu_landmarks_total']} (exact={exact_lm_count}, ref_geo={ref_geo_lm_count}, yangtu={yangtu_lm_count}, interp={interp_lm_count})")
    print(f"Confluences/outflows : {report['confluences_total']}")
    print(f"Glossary terms       : {report['glossary_terms']}")
    print(f"River features       : {len(river_features)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
