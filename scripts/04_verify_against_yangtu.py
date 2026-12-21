#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Step 4: 水経注図データベース（楊守敬・熊会貞『水経注図』1905）との照合・検証。

やること:
  1. 水経注図DBの検索インデックス index_river.json（全23,099件、うち「本図」21,245件）を取得し、
     scripts/yangtu_geo.py の共通ジオリファレンス（制御点59点・2次多項式。山東24点・中原〜淮北59点の局所残差TPS補正）で
     本図全地名を WGS84 経緯度へ変換。
  2. 経文ノード（jing_nodes）のラベルを図の同名地名と突き合わせ、距離を算出。
  3. 注文スポット（zhu_landmarks）を coord_method 別に検証:
     - exact / ref_geo / interpolated: 図の同名地名との最近傍照合（旧来の検証。interpolated は残件のみ）。
     - yangtu: scripts/03 が『水経注図』本図の地名座標を割り当てたもの。同名最近傍照合は循環的になるため、
       割当時の監査値（一致レベル・同巻/同水系・経文線分からの距離）を集計する。
  4. 精度検証: アンカー済みスポット（exact/ref_geo）に yangtu_matcher を適用し、アンカー座標との乖離を測る
     ベンチマークを実行（マッチャー自体の精度指標。図とアンカーの解釈差は乖離側に出る）。
  5. 監査結果を verification/ 以下に出力。

出力:
  - verification/summary.json
  - verification/REPORT.md（日本語サマリ）
  - verification/yangtu_toponyms.csv / .geojson
  - verification/node_matches.csv / node_mismatches.csv
  - verification/landmark_matches.csv / landmark_mismatches.csv / landmark_audit.geojson
  - verification/yangtu_assignments.csv（『水経注図』地名座標を割り当てた注文スポット一覧）
  - verification/yangtu_benchmark.csv（アンカー済みスポットに対するマッチャー検証）

注意:
  - ジオリファレンス誤差は中央値十数km・裾野で数十km。数十km程度の差は「誤り」と断定しない。
  - 図の地名は同名異所が多く、同一巻でも候補が複数ある場合は最も近い候補を採る（最近傍バイアス）。
  - 図そのものにも誤描・誤刻がある（復旦大学チームも指摘）。
"""
from __future__ import annotations

import csv
import json
import math
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from yangtu_geo import (  # noqa: E402
    CONTROL_POINTS, INDEX_MAIN_SUFFIX, INDEX_URL, MAP_H, MAP_W, POLY_DEG,
    georef_validation, haversine_km, load_index, local_correction_validation, parse_main_records,
)

BASE_DIR = Path(__file__).resolve().parent.parent
GEOJSON_DIR = BASE_DIR / "geojson"
OUT_DIR = BASE_DIR / "verification"
CACHE_DIR = OUT_DIR / "_cache"
OUT_DIR.mkdir(parents=True, exist_ok=True)
CACHE_DIR.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# 地名照合
# ---------------------------------------------------------------------------
def name_variants(name: str) -> list[str]:
    out = [name]
    if name.endswith("故城") and len(name) > 2:
        out.append(name[:-2])
    if name.endswith("城") and len(name) > 1:
        out.append(name[:-1])
    if name.endswith("縣") and len(name) > 1:
        out.append(name[:-1])
    if name.startswith("故") and len(name) > 1:
        out.append(name[1:])
    seen, uniq = set(), []
    for v in out:
        if v and v not in seen:
            seen.add(v)
            uniq.append(v)
    return uniq


def build_label_index(main: list[dict]) -> dict[str, list[dict]]:
    idx = defaultdict(list)
    for d in main:
        idx[d["label"]].append(d)
    return idx


def match_landmark(props: dict, coord: list[float], by_label: dict[str, list[dict]]):
    """Returns best match dict or None. Tiers: same_vol exact > same_vol stem > any exact > any stem."""
    name, vol = props["name"], props["vol"]
    vol_tag = f"巻{vol}"
    best_key = None
    best = None
    cand_n_samevol = 0
    for vi, vn in enumerate(name_variants(name)):
        cands = by_label.get(vn, [])
        if not cands:
            continue
        stem = vi > 0
        sv = [d for d in cands if vol_tag in d["vols"]]
        cand_n_samevol = max(cand_n_samevol, len(sv))
        pool = sv if sv else cands
        tier_rank = (0 if sv else 2) + (1 if stem else 0)
        for d in pool:
            key = (tier_rank, haversine_km(coord[0], coord[1], d["lon"], d["lat"]))
            if best_key is None or key < best_key:
                best_key = key
                best = d
    if best is None:
        return None
    tier_names = {0: "same_vol", 1: "same_vol_stem", 2: "name_only", 3: "name_only_stem"}
    dist = best_key[1]
    tier = tier_names[best_key[0]]
    same_vol = best_key[0] < 2
    if dist <= 50:
        status = "ok"
    elif dist <= 100:
        status = "warn"
    else:
        status = "mismatch"
        if same_vol and cand_n_samevol > 1:
            status = "mismatch_ambiguous"
    return {
        "tier": tier,
        "distance_km": round(dist, 1),
        "yangtu_label": best["label"],
        "yangtu_lon": best["lon"],
        "yangtu_lat": best["lat"],
        "yangtu_ink": best["ink"],
        "yangtu_cat": best["cat"],
        "yangtu_px": round(best["_px"], 1),
        "yangtu_py": round(best["_py"], 1),
        "yangtu_object_id": best["objectID"],
        "yangtu_manifest": best["manifest"],
        "yangtu_vols": "/".join(sorted(best["vols"])),
        "yangtu_waters": best["waters"],
        "cand_same_vol": cand_n_samevol,
        "status": status,
    }


def match_node(props: dict, coord: list[float], by_label: dict[str, list[dict]]):
    vol_tag = f"巻{props['vol']}"
    label = re.sub(r"（.*?）|\(.*?\)", "", props["label"])
    tokens = [t for t in re.split(r"[・/、，,　 ]+", label) if t]
    best = None
    for tok in tokens:
        for vn in name_variants(tok):
            for d in by_label.get(vn, []):
                if vol_tag not in d["vols"]:
                    continue
                dist = haversine_km(coord[0], coord[1], d["lon"], d["lat"])
                if best is None or dist < best[0]:
                    best = (dist, tok, d, len(tokens))
    if best is None:
        return None
    dist, tok, d, ntok = best
    status = "ok" if dist <= 50 else ("warn" if dist <= 100 else "mismatch")
    return {
        "token": tok,
        "distance_km": round(dist, 1),
        "yangtu_label": d["label"],
        "yangtu_lon": d["lon"],
        "yangtu_lat": d["lat"],
        "yangtu_ink": d["ink"],
        "yangtu_object_id": d["objectID"],
        "status": status,
    }


# ---------------------------------------------------------------------------
# 出力
# ---------------------------------------------------------------------------
def write_csv(path: Path, rows: list[dict], fields: list[str]):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def pct(n, d):
    return round(100.0 * n / d, 1) if d else 0.0


def dist_summary(vals: list[float]) -> dict:
    if not vals:
        return {"n": 0}
    a = np.array(vals)
    return {
        "n": int(len(a)),
        "median_km": round(float(np.median(a)), 1),
        "mean_km": round(float(a.mean()), 1),
        "p90_km": round(float(np.percentile(a, 90)), 1),
        "max_km": round(float(a.max()), 1),
        "le_50km_pct": pct(int((a <= 50).sum()), len(a)),
        "le_100km_pct": pct(int((a <= 100).sum()), len(a)),
        "gt_100km": int((a > 100).sum()),
        "gt_300km": int((a > 300).sum()),
    }


def river_quality() -> dict:
    """rivers.geojson の形状品質（直線性・測点数）を集計。"""
    rj = json.loads((GEOJSON_DIR / "rivers.geojson").read_text(encoding="utf-8"))["features"]
    by_river = defaultdict(list)
    for f in rj:
        by_river[f["properties"]["river_name"]].append(f)
    rows = []
    for rn, fs in by_river.items():
        pts = []
        for f in fs:
            if f["properties"].get("segment_type", "real") != "real":
                continue
            pts += [tuple(c) for c in f["geometry"]["coordinates"]]
        if len(pts) < 2:
            continue
        segs = [haversine_km(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]) for i in range(len(pts) - 1)]
        length = sum(segs)
        endpoint = haversine_km(pts[0][0], pts[0][1], pts[-1][0], pts[-1][1])
        rows.append({
            "river_name": rn, "n_points": len(pts), "length_km": length, "endpoint_km": endpoint,
            "sinuosity": (length / endpoint) if endpoint > 1 else None,
            "max_segment_km": max(segs),
        })
    sin = sorted(r["sinuosity"] for r in rows if r["sinuosity"] is not None)
    return {
        "n_features": len(rj),
        "n_rivers": len(rows),
        "median_sinuosity": round(statistics.median(sin), 2),
        "p90_sinuosity": round(sin[int(len(sin) * 0.9)], 2),
        "rivers_sinuosity_lt_1_05": sum(1 for x in sin if x < 1.05),
        "rivers_le_3_points": sum(1 for r in rows if r["n_points"] <= 3),
        "rivers_max_segment_gt_300km": sum(1 for r in rows if r["max_segment_km"] > 300),
        "largest_jumps": [
            {k: (round(v, 1) if isinstance(v, float) else v) for k, v in r.items()}
            for r in sorted(rows, key=lambda r: -r["max_segment_km"])[:8]
        ],
        "note": "rivers.geojson は scripts/03 の L562-571 で経文ノードのアンカー座標を直線で結んだもの。"
                "蛇行係数（全長÷両端直線距離）の中央値が自然河川より小さく、測点2〜3点の河川が多い。"
                "ただし短い支流では本来1に近づくため、係数のみで誤りとは断定できない。",
    }


def quantiles(vals: list[float], qs=(25, 50, 75, 90, 95, 99)) -> dict:
    if not vals:
        return {}
    a = np.array(vals, dtype=float)
    out = {f"p{q}": round(float(np.percentile(a, q)), 1) for q in qs}
    out["max"] = round(float(a.max()), 1)
    out["mean"] = round(float(a.mean()), 1)
    return out


def _segments_from_nodes() -> dict:
    """jing_nodes.geojson から経文ノードごとの (p0, p1, precision) を復元（03 の補間区間と同じ規則）。"""
    nodes = json.loads((GEOJSON_DIR / "jing_nodes.geojson").read_text(encoding="utf-8"))["features"]
    by_river = defaultdict(list)
    for f in nodes:
        by_river[f["properties"]["river_id"]].append(f)
    for rid in by_river:
        by_river[rid].sort(key=lambda f: f["properties"].get("order", 0))
    seg = {}
    for rid, rn in by_river.items():
        ids = [x["properties"]["id"] for x in rn]
        for i, f in enumerate(rn):
            p = f["properties"]
            p0 = f["geometry"]["coordinates"]
            p1 = p0
            if not p.get("is_point_collection") and i + 1 < len(rn):
                q = rn[i + 1]["geometry"]["coordinates"]
                if math.hypot(p0[0] - q[0], p0[1] - q[1]) < 2.8:
                    p1 = q
            seg[p["id"]] = (p0, p1, p.get("precision", "anchor"))
    return seg


def run_matcher_checks(lms: list[dict]) -> dict:
    """yangtu_matcher を再実行して検証する。

    (1) アンカー済みスポット（exact/ref_geo）に適用したときのアンカー座標との乖離（マッチャー精度の代理指標）
    (2) 残補間スポット（interpolated）の棄却理由内訳
    """
    try:
        from yangtu_geo import load_main_toponyms
        from yangtu_matcher import YangtuMatcher
    except Exception as e:
        return {"error": str(e)}
    ref_geo = json.loads((BASE_DIR / "data" / "reference_geo.json").read_text(encoding="utf-8"))
    M = YangtuMatcher(load_main_toponyms(), ref_geo.get("charT2S", {}))
    seg = _segments_from_nodes()
    bench, reasons, reject_names = [], Counter(), Counter()
    n_total = 0
    for f in lms:
        p = f["properties"]
        cm = p["coord_method"]
        if cm not in ("exact", "ref_geo", "interpolated"):
            continue
        s = seg.get(p["passage_id"])
        if not s:
            continue
        p0, p1, prec = s
        q = {"name": p["name"], "cat": p["cat"], "vol": p["vol"], "river_name": p["river_name"]}
        if cm == "interpolated":
            r, reason = M.match(q, p0, p1, precision=prec, debug=True)
            reasons[reason] += 1
            if reason == "no_candidate":
                reject_names[p["name"]] += 1
            continue
        n_total += 1
        r = M.match(q, p0, p1, precision=prec)
        if not r:
            continue
        lo = f["geometry"]["coordinates"]
        bench.append({
            "id": p["id"], "name": p["name"], "cat": p["cat"], "vol": p["vol"], "river_name": p["river_name"],
            "coord_method": cm, "yangtu_label": r["label"], "level": r["mlvl"], "d_seg_km": r["d_km"],
            "anchor_dist_km": round(haversine_km(lo[0], lo[1], r["coord"][0], r["coord"][1]), 1),
            "same_vol": r["same_vol"], "water_match": r["water_match"],
            "yangtu_lon": r["coord"][0], "yangtu_lat": r["coord"][1], "local_lon": lo[0], "local_lat": lo[1],
        })
    dists = [b["anchor_dist_km"] for b in bench]
    a = np.array(dists, dtype=float) if dists else np.array([])
    stats = {
        "n_anchored_total": n_total,
        "n_assigned": len(bench),
        "anchor_dist_km": quantiles(dists, (25, 50, 75, 90, 95, 99)),
        "le_25km_pct": pct(int((a <= 25).sum()), len(a)) if len(a) else 0.0,
        "le_50km_pct": pct(int((a <= 50).sum()), len(a)) if len(a) else 0.0,
        "le_80km_pct": pct(int((a <= 80).sum()), len(a)) if len(a) else 0.0,
        "gt_50km": int((a > 50).sum()) if len(a) else 0,
        "gt_80km": int((a > 80).sum()) if len(a) else 0,
        "gt_100km": int((a > 100).sum()) if len(a) else 0,
        "by_level": {str(k): v for k, v in sorted(Counter(b["level"] for b in bench).items())},
        "note": "exact/ref_geo スポットのアンカー座標と、マッチャーが選んだ図ラベル座標との距離。"
                "図とアンカーが同じ場所を指していれば小さく、解釈差・誤アンカーがあれば大きくなる。",
    }
    far = sorted([b for b in bench if b["anchor_dist_km"] > 40], key=lambda x: -x["anchor_dist_km"])
    residual = {
        "total": int(sum(reasons.values())),
        "reasons": dict(reasons.most_common()),
        "no_candidate_examples": dict(reject_names.most_common(25)),
    }
    return {"benchmark": stats, "benchmark_far": far, "benchmark_rows": bench, "residual": residual}


def build_report(summary: dict) -> str:
    g = summary["georeference"]; n = summary["nodes"]; l = summary["landmarks"]; r = summary["rivers"]
    sv = l["same_vol_matches"]; anc = l["anchored_exact_refgeo_matches"]; ip = l["interpolated_matches"]
    yt = l["yangtu"]; bm = summary.get("matcher_benchmark", {}); rs = summary.get("residual_interpolated", {})
    by_cm = l["by_coord_method"]
    ex, rg, it, yc = by_cm["exact"], by_cm["ref_geo"], by_cm["interpolated"], by_cm["yangtu"]
    allm = l["all_matched"]
    lines = []
    lines.append("# 本地図 × 『水経注図』照合・検証レポート\n")
    lines.append(f"- 照合元: {summary['source']['yangtu_db']}")
    lines.append(f"- 図データ: 本図 {summary['source']['main_map_records']:,} 点（墨 {summary['source']['ink_breakdown'].get('墨', 0):,} / 朱 {summary['source']['ink_breakdown'].get('朱', 0):,}）、全体図 {summary['source']['main_map_size_px'][0]}×{summary['source']['main_map_size_px'][1]}px")
    lines.append(f"- ジオリファレンス: 制御点 {g['n_controls']} 点・{g['polynomial_degree']}次多項式、訓練残差 中央値 {g['train_km']['median']}km / 平均 {g['train_km']['mean']}km、LOO 中央値 {g['loo_km']['median']}km / 平均 {g['loo_km']['mean']}km（最大 {g['loo_km']['max']}km）。`scripts/yangtu_geo.py` を 03・04 で共用。")
    lc = g.get("local_correction")
    if lc:
        lcs = lc["main_records_shift_vs_base_km"]
        lines.append(f"- 局所補正（{lc.get('date', '')}）: base2 に、互いに重ならない2つの余弦窓で局所残差場（thin-plate spline）を加算。本図全地名の変位（base2比）は中央値 {lcs['median']}km / p90 {lcs['p90']}km / 最大 {lcs['max']}km、5km超 {lcs['gt_5km_pct']}%・10km超 {lcs['gt_10km_pct']}%（窓外は不変）。")
        for layer in lc.get("layers", []):
            win = layer["window"]; lct = layer["extra_controls_train_km"]; lcl = layer["extra_controls_loo_km"]
            lsh = layer.get("main_records_shift_vs_base_km", {})
            extra = ""
            hv = layer.get("holdout_validation_km")
            if hv:
                b = hv["base2_val"]; c = hv["corrected_val"]
                extra = (f" 独立検証（{hv['n_train']}点で推定→別の{hv['n_val']}点で評価）: base2 中央値 {b['median']}km / 最大 {b['max']}km"
                         f" → 補正後 中央値 {c['median']}km / 最大 {c['max']}km。")
            lines.append(f"  - {layer['label']}: 追加制御点 {layer['extra_controls']} 点、smoothing={layer['smoothing']}、窓 中心 {win['center']}・内側半幅 {win['inner_halfwidth_deg']}・外側半幅 {win['outer_halfwidth_deg']}度。追加点の訓練残差 中央値 {lct['median']}km / LOO 中央値 {lcl['median']}km（最大 {lcl['max']}km）。層単独の本図変位（base2比）は中央値 {lsh.get('median')}km / 最大 {lsh.get('max')}km。{extra}")
    lines.append("- 判定目安: 50km以内=概ね一致、50〜100km=注意、100km超=要確認。ただし地図自体の歪みで数十kmのズレは生じる。\n")
    lines.append("## 結論（要約）\n")
    lines.append(f"1. **補間スポットを『水経注図』本図の地名座標へ割り当て直した（{summary['fix_date']}）**: 注文スポット {l['total']:,} 件の内訳は exact {ex['total']} / ref_geo {rg['total']} / **yangtu {yc['total']:,}** / interpolated {it['total']:,}。従来、数式で座標を創作していた補間 {l['interpolated_before']:,} 件のうち **{yc['total']:,} 件（{yt['pct_of_interpolated']}%）** を図の地名座標で置換し、残る補間は {it['total']:,} 件。")
    lines.append(f"   - 一致レベル: Lv0（正規化後の完全一致）{yt['by_level'].get('0', 0):,} / Lv1（図側の注記接頭辞 即・故・一名 や汎用接尾辞の除去）{yt['by_level'].get('1', 0):,} / Lv2 以上 {sum(v for k, v in yt['by_level'].items() if k not in ('0', '1')):,}。")
    lines.append(f"   - 地域整合: 同巻（図シートの水経注：巻メタデータ）{yt['same_vol']:,} 件（{yt['same_vol_pct']}%）、同水系（図の水名メタデータ）{yt['water_le1']:,} 件（{yt['water_le1_pct']}%）。")
    lines.append(f"   - 経文位置との整合: 割当座標から当該経文ノードの線分区間（ノード〜次ノード）までの距離は 中央値 {yt['d_seg_km'].get('p50', '-')}km、90%点 {yt['d_seg_km'].get('p90', '-')}km、100km超 {yt['d_gt_100km']} 件（大多数が補間ノードの区間で、ノード自体の位置精度が低い）。\n")
    if bm and "anchor_dist_km" in bm:
        ad = bm["anchor_dist_km"]
        lines.append(f"2. **マッチャー精度の検証（アンカー済みスポット基準）**: exact/ref_geo {bm['n_anchored_total']} 件のうち {bm['n_assigned']} 件が割当され、アンカー座標との距離は 中央値 {ad.get('p50')}km、25km以内 {bm['le_25km_pct']}%、50km以内 {bm['le_50km_pct']}%、80km以内 {bm['le_80km_pct']}%。50km超 {bm['gt_50km']} 件・100km超 {bm['gt_100km']} 件の大半は、アンカー側と図側の解釈差（例: 巻35江水「彭城」のアンカーは徐州の彭城、図の「彭城口」は長江沿岸）で、マッチャーは経文ノードの直近にある図ラベルを拾っている（後述の一覧参照）。")
    else:
        lines.append("2. **マッチャー精度の検証**: 実行できなかった（yangtu_matcher 未利用）。")
    lines.append(f"3. **図座標を使っていない exact/ref_geo の照合**: 従来どおり同名最近傍で照合すると exact は {ex['n']}/{ex['total']} 件一致（中央値 {ex['median_km']}km・50km以内 {ex['le_50km_pct']}%・100km超 {ex['gt_100km']} 件）、ref_geo は {rg['n']}/{rg['total']} 件一致（中央値 {rg['median_km']}km）。")
    lines.append(f"4. **残る補間 {it['total']:,} 件の性質**: うち {rs.get('reasons', {}).get('no_candidate', 0):,} 件は図に同名の地名が無いもの（「陂水」「枝津」「立祠」「斯水」など固有名詞でない語や図に無い地名）。残り {it['total'] - rs.get('reasons', {}).get('no_candidate', 0):,} 件は候補はあるが、遠すぎる・地域不一致・曖昧・地物種別の矛盾などのゲートで精度優先のため採用しなかったもの（理由内訳は後述）。")
    lines.append(f"5. **経文ノード**: 図の地名と同巻で照合できたのは {n['matched_same_vol']}/{n['total']} 件（ラベルが説明的な句のため）。照合分は中央値 {n['median_km']}km、50km以内 {n['le_50km_pct']}%、100km超 {n['mismatch_gt_100km']} 件。2026-12に誤アンカー（祝阿・梁鄒・陽都・餘杭・高要・含洭・安豐・徐県・赤城・油水・沂水/洙水の泰山など）を修正済み。")
    lines.append(f"6. **河川ポリラインは概形のみ**: {r['n_rivers']} 河川のうち {r['rivers_le_3_points']} 河川が測点3点以下、蛇行係数中央値 {r['median_sinuosity']}（1.0=直線）。最大1区間が300km超の河川が {r['rivers_max_segment_gt_300km']} 本。図の蛇行を写したものではなく、アンカー間を直線で結んだ模式線。")
    lines.append(f"7. **図そのものの癖**: 武威・敦煌など河西回廊で図の歪みが大きく（制御点残差 最大 {g['train_km']['max']}km）、その地域の照合結果は過大評価になる。図側にも同名異所・誤刻があるため、100km超の不一致は目視確認が必要。\n")

    lines.append("## 『水経注図』地名座標の割当（coord_method = yangtu）\n")
    lines.append("`scripts/03_build_geo_and_bundle.py` が、exact（手作業アンカー）・ref_geo（CHGIS）にも一致しない注文スポットについて、従来の数式補間の前に `scripts/yangtu_matcher.py` で図の本図地名（21,245 件）へ割り当てる。")
    lines.append("- 名前の正規化: 簡体字→繁体字（`reference_geo.json` の charT2S）・異体字（爲/為 など）、注記接頭辞（一名・即・故・謂之・王莽之 等）と汎用接尾辞（最大2回）・「之」・郡縣接頭辞・大小接頭辞の除去を一致レベル（Lv）として加算。固有名詞でない語（陂水・枝津・斯水 等）は対象外。")
    lines.append("- スコア: 一致レベル＋経文線分距離（アンカー済みノードは55km、補間ノードは90kmスケール）＋同巻/同水系ボーナス＋朱に対する軽いペナルティ＋カテゴリ（故城/山岳/支流/関津/祠廟・陵墓 × 図の分類）の整合。")
    lines.append("- ゲート（精度優先）: 候補が複数地点ある場合は同巻または同水系の地域一致を必須とし、僅差なら棄却。地物種別の矛盾（例: 「新野郡山」→「新野郡」）は棄却、名の幹が同じで接尾辞だけ違う場合（例: 「焦陵」→「焦陵陂」）は近接時のみ許容。\n")
    lines.append("| 一致レベル | 件数 | 内容 |")
    lines.append("|---|---:|---|")
    lines.append(f"| Lv0 | {yt['by_level'].get('0', 0):,} | 正規化（簡体字・異体字・空白）後の完全一致 |")
    lines.append(f"| Lv1 | {yt['by_level'].get('1', 0):,} | 図側の注記接頭辞（即・故・一名 等）や汎用接尾辞・之・郡縣接頭辞の除去で一致 |")
    lines.append(f"| Lv2 | {yt['by_level'].get('2', 0):,} | 上記を2段階適用して一致（例: 「鄭之長葛邑」→「長葛」） |")
    lines.append(f"| Lv3 | {yt['by_level'].get('3', 0):,} | 上記を3段階適用して一致（例: 「滄浪之水」→「滄浪洲」） |")
    lines.append("")
    ds = yt["d_seg_km"]
    lines.append(f"- 経文線分距離: 中央値 {ds.get('p50')}km・75%点 {ds.get('p75')}km・90%点 {ds.get('p90')}km・95%点 {ds.get('p95')}km・最大 {ds.get('max')}km、50km以内 {yt['d_le_50km_pct']}%、100km超 {yt['d_gt_100km']} 件（うちアンカー済みノード区間 {yt['d_gt_100km_anchor']} 件）。")
    lines.append(f"- 同巻 {yt['same_vol']:,} 件（{yt['same_vol_pct']}%）、同水系完全一致 {yt['water_exact']:,} 件・部分一致 {yt['water_partial']:,} 件・不一致 {yt['water_none']:,} 件、同巻かつ同水系 {yt['both_region']:,} 件。")
    lines.append("- 同巻・同水系は図DBのシート単位メタデータ（地域の手掛かり）であり、座標が正しいことを直接保証するものではない。名前の一致レベルと経文線分距離、および下記ベンチマークで精度を確認している。\n")
    if yt.get("far_examples"):
        lines.append("経文線分から遠い割当（上位10件・例）:\n")
        lines.append("| 地名 | 巻・河川 | 図ラベル | Lv | 線分距離 |")
        lines.append("|---|---|---|---:|---:|")
        for x in yt["far_examples"]:
            lines.append(f"| {x['name']} | 巻{x['vol']} {x['river_name']} | {x['yangtu_label']} | {x['level']} | {x['d_km']} km |")
        lines.append("\n遠距離の多くは補間ノード区間（ノードの位置自体が数十〜100km以上ずれ得る）で、同巻・同水系・完全一致のものが多い。\n")

    lines.append("## マッチャー検証（アンカー済みスポットへの適用）\n")
    if bm and "anchor_dist_km" in bm:
        ad = bm["anchor_dist_km"]
        lines.append(f"exact/ref_geo の注文スポット {bm['n_anchored_total']} 件に同じマッチャーを適用すると {bm['n_assigned']} 件が割当された（Lv内訳: " + ", ".join(f"Lv{k}:{v}" for k, v in bm["by_level"].items()) + "）。")
        lines.append(f"- アンカー座標との距離: 中央値 {ad.get('p50')}km・平均 {ad.get('mean')}km・75%点 {ad.get('p75')}km・90%点 {ad.get('p90')}km・95%点 {ad.get('p95')}km・最大 {ad.get('max')}km。")
        lines.append(f"- 25km以内 {bm['le_25km_pct']}% / 50km以内 {bm['le_50km_pct']}% / 80km以内 {bm['le_80km_pct']}% / 50km超 {bm['gt_50km']} 件 / 80km超 {bm['gt_80km']} 件 / 100km超 {bm['gt_100km']} 件。")
        lines.append(f"- 50km超の例（上位{min(12, len(summary.get('matcher_benchmark_far', [])))}件）:\n")
        lines.append("| 地名 | 巻・河川 | 一致Lv | 線分距離 | アンカーとの距離 | 割当た図ラベル |")
        lines.append("|---|---|---:|---:|---:|---|")
        for x in summary.get("matcher_benchmark_far", [])[:12]:
            lines.append(f"| {x['name']} | 巻{x['vol']} {x['river_name']} | {x['level']} | {x['d_seg_km']} km | {x['anchor_dist_km']} km | {x['yangtu_label']} |")
        lines.append("\n50km超は、アンカー側が現代の比定地（例: 汾水＝太原付近、恒山＝現代の北岳）や別の同名地を指している一方、図は経文の記述どおりの位置に描いているため生じたものが目立つ。マッチャーが経文ノードから極端に離れた図ラベルを選んでいないことが確認できる。\n")
    else:
        lines.append("（マッチャー検証は実行されなかった）\n")

    if rs:
        lines.append("## 残る補間スポットの棄却理由\n")
        labels = {
            "no_candidate": "図に照合できる地名なし（固有名詞でない語・図に無い地名）",
            "no_candidate2": "〃",
            "far": "候補はあるが競合あり・距離超過",
            "far2": "Lv2 で距離超過",
            "far3": "Lv3 で距離超過",
            "far4": "Lv4 で距離超過",
            "unique_far_noregion": "候補は一意だが遠く、同巻・同水系の裏付けなし",
            "unique_too_far": "候補は一意だが遠すぎる",
            "no_region": "複数候補が拮抗し、同巻・同水系の裏付けなし",
            "no_region2": "Lv2 で地域一致なし",
            "no_both3": "Lv3 で同巻・同水系の裏付けなし",
            "ambiguous": "複数候補が僅差で曖昧",
            "ambiguous2": "Lv2 で競合が僅差",
            "type_conflict": "地物種別が矛盾（例: 「新野郡山」→「新野郡」）",
            "cat2": "Lv2 でカテゴリ不整合",
            "lowtier": "一致レベルが低すぎる",
        }
        lines.append("| 理由 | 件数 | 内容 |")
        lines.append("|---|---:|---|")
        for k, v in rs.get("reasons", {}).items():
            lines.append(f"| {k} | {v:,} | {labels.get(k, '')} |")
        lines.append(f"| 合計 | {rs.get('total', 0):,} | |")
        if rs.get("no_candidate_examples"):
            lines.append("\n候補なしの上位語: " + "、".join(f"{k}({v})" for k, v in rs["no_candidate_examples"].items()))
        lines.append("")

    lines.append("## 照合統計（最近傍照合・yangtu 以外）\n")
    lines.append("| 対象 | 照合できた件数 | 中央値 | 平均 | 90%点 | 50km以内 | 100km超 |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|")
    lines.append(f"| 経文ノード（全精度） | {n['n']} / {n['total']} | {n['median_km']} km | {n['mean_km']} km | {n['p90_km']} km | {n['le_50km_pct']}% | {n['gt_100km']} |")
    for prec, d in n["by_precision"].items():
        lines.append(f"| 経文ノード precision={prec} | {d['n']} | {d['median_km']} km | {d['mean_km']} km | {d['p90_km']} km | {d['le_50km_pct']}% | {d['gt_100km']} |")
    lines.append(f"| 注文スポット: 全照合（同巻＋名前のみ） | {l['matched_total']} / {l['nearest_total']} | {allm['median_km']} km | {allm['mean_km']} km | {allm['p90_km']} km | {allm['le_50km_pct']}% | {allm['gt_100km']} |")
    lines.append(f"| 注文スポット: 同一巻のみ | {sv['n']} | {sv['median_km']} km | {sv['mean_km']} km | {sv['p90_km']} km | {sv['le_50km_pct']}% | {sv['gt_100km']} |")
    lines.append(f"| 注文スポット: exact のみ | {ex['n']} / {ex['total']} | {ex['median_km']} km | {ex['mean_km']} km | {ex['p90_km']} km | {ex['le_50km_pct']}% | {ex['gt_100km']} |")
    lines.append(f"| 注文スポット: ref_geo のみ | {rg['n']} / {rg['total']} | {rg['median_km']} km | {rg['mean_km']} km | {rg['p90_km']} km | {rg['le_50km_pct']}% | {rg['gt_100km']} |")
    lines.append(f"| 注文スポット: exact/ref_geo | {anc['n']} | {anc['median_km']} km | {anc['mean_km']} km | {anc['p90_km']} km | {anc['le_50km_pct']}% | {anc['gt_100km']} |")
    lines.append(f"| 注文スポット: 残る interpolated | {ip['n']} / {it['total']} | {ip['median_km']} km | {ip['mean_km']} km | {ip['p90_km']} km | {ip['le_50km_pct']}% | {ip['gt_100km']} |")
    lines.append(f"\n- 注文スポット {l['total']:,} 件の内訳: exact {ex['total']} / ref_geo {rg['total']} / yangtu {yc['total']:,} / interpolated {it['total']:,}。")
    lines.append(f"- yangtu 以外（{l['nearest_total']:,} 件）の最近傍照合: exact {ex['n']} / ref_geo {rg['n']} / interpolated {ip['n']:,} が一致。照合できなかった {l['unmatched_total']:,} 件は「斯水」「山水」「立祠」など固有名詞でない語や図に無い地名。")
    lines.append("- 残る interpolated の距離は、補間ノード（数式で創作された位置）から同名図ラベルへの距離であり、値が小さいほど補間位置が図と偶然合っていたことを意味する。")
    lines.append("- 「照合」は同名ラベルを候補とするため、候補が複数ある場合は最も近いものを選んでいる（最近傍バイアスあり）。\n")

    hom = summary.get("anchored_homonym_suspects", {})
    lines.append(f"## 同名異所アンカーの修正状況（2026-12 修正済み・残フラグ {hom.get('n_names', 0)} 語 {hom.get('n_records', 0)} 件）\n")
    lines.append("`data/shuijingzhu_anchors.json` に河川ID→地名の上書き辞書 `landmark_anchor_overrides` を追加し、`scripts/03_build_geo_and_bundle.py` が `landmark_anchors`（既定値）より優先して参照する。既定値は本来の出現（例: 淮水・夏水の塗山・荊山、河水の湟水）用に残している。\n")
    lines.append("- 修正前: 同一巻照合で100km超だった同名異所の疑い **25語・44件**（陽山・洮水・塗山・華山・涇水・龍門山・丹水・巫山・豐水・荊山・梁山・白石山・平陽故城・濟水・鄧城・首陽山・岷山・安陽城・徐城・汶水・泰山・代城・雲夢城・湖城・郢城）")
    lines.append(f"- 修正後: 下記 **{hom.get('n_names', 0)}語・{hom.get('n_records', 0)}件** のみ。いずれも座標は正しく、図側の表記差による照合の残フラグ。\n")
    lines.append("| 地名 | ローカル座標 | 図の対応 | 乖離表示 | 出現（巻:河川） | 備考 |")
    lines.append("|---|---|---|---:|---|---|")
    rem_notes = {
        "陽山": ("図は「陽山故城」112.96,27.14（約24km）", "図に同名「陽山」ラベルが洭水（112.58,24.49）にしかないため最近傍がそちらになる"),
        "鄧城": ("図は「鄧」112.23,32.19（一致）", "図に「鄧城」ラベルがない（「鄧城」114.29,33.49は汝水方面の別地点）"),
        "丹水": ("獲水＝丹水の別称", "図に獲水流域の「丹水」ラベルがない"),
        "安陽城": ("図は「安陽」114.51,36.01（約15km）", "図に「安陽城」ラベルがない"),
    }
    for c in hom.get("collisions", []):
        occ = ", ".join(f"巻{x['vol']}:{x['river_name']}" for x in c["occurrences"])
        fig_note, note = rem_notes.get(c["name"], ("", ""))
        lines.append(f"| {c['name']} | {c['local'][0]:.2f}, {c['local'][1]:.2f} | {fig_note} | {c['max_distance_km']:.0f} km | {occ} | {note} |")
    ovd = json.loads((BASE_DIR / "data" / "shuijingzhu_anchors.json").read_text(encoding="utf-8")).get("landmark_anchor_overrides", {})
    lines.append(f"\n追加で、照合では一致扱いになっていたが既定値の流用が明らかな 荊山（沮水・漳水・江水→南漳 111.58,31.51）・陽山（汶水→穀陽山 116.40,36.15、潕水→潕陰 113.11,33.00）・盧山（濰水→一名盧山 119.87,35.74）・丹水（湘水→衡山 112.50,27.28）・湟水（溱水・洭水→即湟水 112.89,24.09）・青衣水（汝水→朗陵付近 114.45,32.95）・湛水（汝水→113.41,33.85）・汾水（㶏水→汾陂 114.52,33.63）・汶水（洧水→汶倉城 114.28,34.17）・陶丘（潁水→汝陰 116.18,32.77）・郢城（沔水→紀南城 112.20,30.43）も同じ辞書で修正した（`landmark_anchor_overrides` 計 {len(ovd)} 河川・{sum(len(v) for v in ovd.values())} 地名）。\n")
    lines.append("## 経文ノードの主な不一致（50km超）\n")
    if summary.get("node_mismatches"):
        lines.append("| id | 巻 | 河川 | precision | ラベル | ローカル | 図 | 乖離 | コメント |")
        lines.append("|---|---:|---|---|---|---|---|---:|---|")
        notes = {
            "泰山": "図は沂水・洙水源の泰山（沂山一帯）に配置。ローカルは現代の泰山（泰安）で解釈の違い",
        }
        for r_ in summary.get("node_mismatches", []):
            lines.append(f"| {r_['id']} | {r_['vol']} | {r_['river_name']} | {r_['precision']} | {r_['label']} | {r_['local_lon']:.2f}, {r_['local_lat']:.2f} | {r_['yangtu_lon']:.2f}, {r_['yangtu_lat']:.2f} | {r_['distance_km']:.0f} km | {notes.get(r_['token'], '')} |")
        lines.append("")
    else:
        lines.append("50km超の不一致は **0 件**。\n")
    lines.append("- 巻25 沂水・洙水の経文ノード「泰山」は、図に合わせて沂山一帯（118.65,36.15）へ変更した（巻24 汶水の泰山は図も 117.06〜117.26 に配置しており既定値のまま）。")
    lines.append("- **臨湘（v38_r03_07）**: ローカル [112.94,28.20] は漢の臨湘県（長沙郡治）で正しい。図DBの「臨湘」(113.15,29.57) は清の県名レコード（岳州府治）で、図には別に「臨湘故城」(112.93,28.17)・「長沙」(112.93,28.19) がある。修正前の照合は清県名を最近傍に拾っていた誤一致で、現在はノードに「臨湘故城（長沙）」ラベルを付けて識別している。\n")
    lines.append("## 修正前後の比較（2026-12）\n")
    lines.append("| 指標 | 修正前 | 修正後 |")
    lines.append("|---|---:|---:|")
    lines.append(f"| 経文ノード 50km以内 | 93.8% | {n['le_50km_pct']}% |")
    lines.append(f"| 経文ノード 50km超の不一致 | 10 件 | {n['mismatch_gt_50km']} 件 |")
    lines.append(f"| 経文ノード 100km超の不一致 | 6 件 | {n['mismatch_gt_100km']} 件 |")
    lines.append(f"| 注文スポット exact 照合 50km以内 | 77.2% | {ex['le_50km_pct']}% |")
    lines.append(f"| exact/ref_geo 同一巻 中央値 | 20.7 km | {anc['median_km']} km |")
    lines.append(f"| exact/ref_geo 同一巻 100km超 | 48 件 | {anc['gt_100km']} 件 |")
    lines.append(f"| 注文スポット 補間（数式創作） | {l['interpolated_before']:,} 件 | {yc['total']:,} 件を図座標化 → 残 {it['total']:,} 件 |")
    lines.append(f"| 同名異所の疑い（100km超・同一巻） | 25 語 44 件 | {hom.get('n_names', 0)} 語 {hom.get('n_records', 0)} 件（図側の表記差） |\n")
    lines.append("## 河川形状（rivers.geojson）\n")
    lines.append(f"- 河川数 {r['n_rivers']}、測点3点以下 {r['rivers_le_3_points']} 本、最大区間300km超 {r['rivers_max_segment_gt_300km']} 本、蛇行係数中央値 {r['median_sinuosity']}・90%点 {r['p90_sinuosity']}。")
    lines.append("- 例（最大区間順）: " + " / ".join(f"{x['river_name']}（{x['n_points']}点・最大区間{x['max_segment_km']}km・全長{x['length_km']}km）" for x in r["largest_jumps"]))
    lines.append("- 長い直線が山脈や他水系を横切る箇所が目視でも確認できる（例: 洛陽〜汝潁方面の直線、沅水の466km単一区間）。\n")
    lines.append("## 出力ファイル\n")
    lines.append("- `verification/yangtu_toponyms.csv` / `.geojson`: 図の本図全地名（ジオリファレンス後の緯度経度付き）")
    lines.append("- `verification/yangtu_assignments.csv`: 『水経注図』地名座標を割り当てた注文スポット（割当先 objectID・ラベル・一致Lv・線分距離・同巻/同水系）")
    lines.append("- `verification/yangtu_benchmark.csv`: アンカー済みスポットへのマッチャー適用結果（アンカー座標との距離）")
    lines.append("- `verification/node_matches.csv` / `node_mismatches.csv`: 経文ノード照合結果・50km超一覧")
    lines.append("- `verification/landmark_matches.csv` / `landmark_mismatches.csv`: 注文スポット照合結果・不一致一覧（yangtu は割当監査値）")
    lines.append("- `verification/landmark_audit.geojson`: ローカル注文スポットに照合結果を付与した GeoJSON（QGIS等で図と重ねて目視確認可能）")
    lines.append("- `verification/summary.json`: 本レポートの数値元データ")
    return "\n".join(lines) + "\n"


def main() -> int:
    print("Loading Toyo Bunko index ...")
    data = load_index()
    main_pts = parse_main_records(data)
    by_label = build_label_index(main_pts)
    print(f"Toyo Bunko main-map records: {len(main_pts)} (unique labels {len(by_label)})")

    # --- 図の全地名を書き出し ---
    topo_rows = [{
        "object_id": d["objectID"], "label": d["label"], "ink": d["ink"], "cat": d["cat"],
        "vols": "/".join(sorted(d["vols"])), "waters": d["waters"],
        "px": round(d["_px"], 1), "py": round(d["_py"], 1), "lon": d["lon"], "lat": d["lat"],
    } for d in main_pts]
    write_csv(OUT_DIR / "yangtu_toponyms.csv", topo_rows,
              ["object_id", "label", "ink", "cat", "vols", "waters", "px", "py", "lon", "lat"])
    gj = {
        "type": "FeatureCollection",
        "name": "toyobunko_suikeichuzu_main_toponyms_georef",
        "features": [{
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [r["lon"], r["lat"]]},
            "properties": {k: r[k] for k in ("object_id", "label", "ink", "cat", "vols", "waters", "px", "py")},
        } for r in topo_rows],
    }
    (OUT_DIR / "yangtu_toponyms.geojson").write_text(json.dumps(gj, ensure_ascii=False), encoding="utf-8")

    # --- 経文ノード ---
    nodes = json.loads((GEOJSON_DIR / "jing_nodes.geojson").read_text(encoding="utf-8"))["features"]
    node_rows, node_audit = [], []
    for f in nodes:
        p = f["properties"]
        m = match_node(p, f["geometry"]["coordinates"], by_label)
        if not m:
            continue
        row = {
            "id": p["id"], "vol": p["vol"], "river_name": p["river_name"], "precision": p["precision"],
            "label": p["label"], "local_lon": f["geometry"]["coordinates"][0], "local_lat": f["geometry"]["coordinates"][1],
            **m,
        }
        node_rows.append(row)
        node_audit.append({**row})
    node_fields = ["id", "vol", "river_name", "precision", "label", "token", "status", "distance_km",
                   "local_lon", "local_lat", "yangtu_lon", "yangtu_lat", "yangtu_label", "yangtu_ink", "yangtu_object_id"]
    write_csv(OUT_DIR / "node_matches.csv", node_rows, node_fields)
    write_csv(OUT_DIR / "node_mismatches.csv",
              sorted([r for r in node_rows if r["distance_km"] > 50], key=lambda r: -r["distance_km"]), node_fields)

    # --- 注文スポット ---
    lms = json.loads((GEOJSON_DIR / "zhu_landmarks.geojson").read_text(encoding="utf-8"))["features"]
    lm_rows, lm_audit, unmatched_cm = [], [], Counter()
    for f in lms:
        p = f["properties"]
        coord = f["geometry"]["coordinates"]
        if p["coord_method"] == "yangtu":
            # 図の地名座標を割り当てたもの: 同名最近傍照合は循環的になるため、割当時の監査値をそのまま使う
            row = {
                "id": p["id"], "name": p["name"], "cat": p["cat"], "vol": p["vol"],
                "river_name": p["river_name"], "passage_id": p["passage_id"], "coord_method": "yangtu",
                "tier": "yangtu_assigned", "status": "assigned", "distance_km": 0.0, "cand_same_vol": "",
                "local_lon": coord[0], "local_lat": coord[1],
                "yangtu_lon": coord[0], "yangtu_lat": coord[1],
                "yangtu_label": p.get("yangtu_label", ""), "yangtu_ink": "", "yangtu_cat": "",
                "yangtu_px": "", "yangtu_py": "", "yangtu_object_id": p.get("yangtu_object_id", ""),
                "yangtu_vols": "", "yangtu_waters": "",
                "match_level": p.get("yangtu_level", ""), "match_token": p.get("yangtu_token", ""),
                "match_d_km": p.get("yangtu_d_km", ""), "match_same_vol": p.get("yangtu_same_vol", ""),
                "match_water_match": p.get("yangtu_water_match", ""),
            }
            lm_rows.append(row)
            lm_audit.append({"type": "Feature", "geometry": f["geometry"],
                             "properties": {k: v for k, v in row.items() if k not in ("local_lon", "local_lat")}})
            continue
        m = match_landmark(p, coord, by_label)
        if not m:
            unmatched_cm[p["coord_method"]] += 1
            continue
        row = {
            "id": p["id"], "name": p["name"], "cat": p["cat"], "vol": p["vol"],
            "river_name": p["river_name"], "passage_id": p["passage_id"], "coord_method": p["coord_method"],
            "local_lon": coord[0], "local_lat": coord[1], **m,
        }
        lm_rows.append(row)
        lm_audit.append({"type": "Feature", "geometry": f["geometry"],
                         "properties": {k: v for k, v in row.items() if k not in ("local_lon", "local_lat")}})
    lm_fields = ["id", "name", "cat", "vol", "river_name", "passage_id", "coord_method", "tier", "status",
                 "distance_km", "cand_same_vol", "local_lon", "local_lat", "yangtu_lon", "yangtu_lat",
                 "yangtu_label", "yangtu_ink", "yangtu_cat", "yangtu_px", "yangtu_py", "yangtu_object_id",
                 "yangtu_vols", "yangtu_waters", "match_level", "match_token", "match_d_km",
                 "match_same_vol", "match_water_match"]
    write_csv(OUT_DIR / "landmark_matches.csv", lm_rows, lm_fields)
    mismatch = [r for r in lm_rows
                if r["tier"] != "yangtu_assigned"
                and (r["distance_km"] > 100 or (r["coord_method"] in ("exact", "ref_geo") and r["distance_km"] > 50))]
    write_csv(OUT_DIR / "landmark_mismatches.csv", sorted(mismatch, key=lambda r: -r["distance_km"]), lm_fields)
    (OUT_DIR / "landmark_audit.geojson").write_text(json.dumps({
        "type": "FeatureCollection",
        "name": "local_landmarks_audited_against_toyobunko_yangtu",
        "features": lm_audit,
    }, ensure_ascii=False), encoding="utf-8")

    # --- 集計 ---
    yt_rows = [r for r in lm_rows if r["tier"] == "yangtu_assigned"]
    nonyt = [r for r in lm_rows if r["tier"] != "yangtu_assigned"]
    nearest_total = sum(1 for f in lms if f["properties"]["coord_method"] != "yangtu")
    same_vol_all = [r for r in nonyt if r["tier"].startswith("same_vol")]
    anchored = [r for r in nonyt if r["coord_method"] in ("exact", "ref_geo")]
    interp = [r for r in nonyt if r["coord_method"] == "interpolated"]

    # yangtu 割当の集計
    yt_d = [float(r["match_d_km"]) for r in yt_rows if r["match_d_km"] != ""]
    yt_lvls = Counter(int(r["match_level"]) for r in yt_rows if r["match_level"] != "")
    yt_seg = _segments_from_nodes()
    yt_far = sorted(yt_rows, key=lambda r: -float(r["match_d_km"]))[:10]
    yt_stats = {
        "total": len(yt_rows),
        "by_level": {str(k): int(yt_lvls[k]) for k in sorted(yt_lvls)},
        "d_seg_km": quantiles(yt_d, (25, 50, 75, 90, 95, 99)),
        "d_le_50km_pct": pct(sum(1 for d in yt_d if d <= 50), len(yt_d)),
        "d_le_100km_pct": pct(sum(1 for d in yt_d if d <= 100), len(yt_d)),
        "d_gt_100km": sum(1 for d in yt_d if d > 100),
        "d_gt_150km": sum(1 for d in yt_d if d > 150),
        "d_gt_100km_anchor": sum(1 for r in yt_rows if r["match_d_km"] != "" and float(r["match_d_km"]) > 100
                                 and yt_seg.get(r["passage_id"], (None, None, "interpolated"))[2] in ("anchor", "chgis")),
        "same_vol": sum(1 for r in yt_rows if r["match_same_vol"] is True),
        "water_exact": sum(1 for r in yt_rows if r["match_water_match"] == 0),
        "water_partial": sum(1 for r in yt_rows if r["match_water_match"] == 1),
        "water_none": sum(1 for r in yt_rows if r["match_water_match"] == 2),
        "far_examples": [{"id": r["id"], "name": r["name"], "vol": r["vol"], "river_name": r["river_name"],
                          "yangtu_label": r["yangtu_label"], "level": r["match_level"],
                          "d_km": r["match_d_km"], "same_vol": r["match_same_vol"],
                          "water_match": r["match_water_match"]} for r in yt_far],
    }
    yt_stats["same_vol_pct"] = pct(yt_stats["same_vol"], len(yt_rows))
    yt_stats["water_le1"] = yt_stats["water_exact"] + yt_stats["water_partial"]
    yt_stats["water_le1_pct"] = pct(yt_stats["water_le1"], len(yt_rows))
    yt_stats["both_region"] = sum(1 for r in yt_rows if r["match_same_vol"] is True and r["match_water_match"] in (0, 1))
    yt_stats["pct_of_interpolated"] = pct(len(yt_rows), len(yt_rows) + sum(1 for f in lms if f["properties"]["coord_method"] == "interpolated"))
    yt_fields = ["id", "name", "cat", "vol", "river_name", "passage_id", "yangtu_object_id", "yangtu_label",
                 "match_level", "match_token", "match_d_km", "match_same_vol", "match_water_match",
                 "local_lon", "local_lat", "yangtu_lon", "yangtu_lat"]
    write_csv(OUT_DIR / "yangtu_assignments.csv", yt_rows, yt_fields)

    # マッチャー再実行による検証
    checks = run_matcher_checks(lms)
    bench_fields = ["id", "name", "cat", "vol", "river_name", "coord_method", "yangtu_label", "level",
                    "d_seg_km", "anchor_dist_km", "same_vol", "water_match", "local_lon", "local_lat",
                    "yangtu_lon", "yangtu_lat"]
    write_csv(OUT_DIR / "yangtu_benchmark.csv",
              sorted(checks.get("benchmark_rows", []), key=lambda r: -r["anchor_dist_km"]), bench_fields)

    # 同名異所の疑い: exact/ref_geo かつ同一巻照合で 100km 超のものを地名ごとに集約
    coll: dict[str, list[dict]] = defaultdict(list)
    for r in anchored:
        if r["tier"].startswith("same_vol") and r["distance_km"] > 100:
            coll[r["name"]].append(r)
    collisions = [{
        "name": nm,
        "n_records": len(rs_),
        "max_distance_km": max(r["distance_km"] for r in rs_),
        "local": [rs_[0]["local_lon"], rs_[0]["local_lat"]],
        "occurrences": [{"vol": r["vol"], "river_name": r["river_name"], "distance_km": r["distance_km"]} for r in rs_],
    } for nm, rs_ in sorted(coll.items(), key=lambda kv: -max(r["distance_km"] for r in kv[1]))]

    cm_total = Counter(f["properties"]["coord_method"] for f in lms)
    by_cm = {}
    for cm in ("exact", "ref_geo", "yangtu", "interpolated"):
        rows_cm = [r for r in lm_rows if r["coord_method"] == cm]
        entry = {"total": int(cm_total.get(cm, 0))}
        if cm == "yangtu":
            entry["assigned"] = len(rows_cm)
        else:
            entry["matched"] = len(rows_cm)
            entry["unmatched"] = entry["total"] - len(rows_cm)
            entry.update(dist_summary([r["distance_km"] for r in rows_cm]))
        by_cm[cm] = entry

    interpolated_before = sum(1 for f in lms if f["properties"]["coord_method"] in ("yangtu", "interpolated"))
    summary = {
        "fix_date": "2026-12-20",
        "source": {
            "yangtu_db": "水経注図データベース https://static.toyobunko-lab.jp/suikeichuzu/",
            "index_url": INDEX_URL,
            "index_records_total": len(data),
            "main_map_records": len(main_pts),
            "main_map_size_px": [MAP_W, MAP_H],
            "ink_breakdown": dict(Counter(d["ink"] for d in main_pts)),
        },
        "georeference": {
            **georef_validation(),
            "local_correction": local_correction_validation(main_pts),
            "note": "全体図をWGS84へ2次多項式で近似し、山東（24点）・中原〜淮北（59点）の局所残差TPS補正を互いに重ならない2窓で加算（scripts/yangtu_geo.py）。残差は図の歪み・接合・制御点の年代差を含む。",
        },
        "nodes": {
            "total": len(nodes),
            "matched_same_vol": len(node_rows),
            **dist_summary([r["distance_km"] for r in node_rows]),
            "mismatch_gt_50km": sum(1 for r in node_rows if r["distance_km"] > 50),
            "mismatch_gt_100km": sum(1 for r in node_rows if r["distance_km"] > 100),
            "by_precision": {
                prec: dist_summary([r["distance_km"] for r in node_rows if r["precision"] == prec])
                for prec in sorted(set(r["precision"] for r in node_rows))
            },
        },
        "landmarks": {
            "total": len(lms),
            "interpolated_before": interpolated_before,
            "nearest_total": nearest_total,
            "matched_total": len(nonyt),
            "unmatched_total": nearest_total - len(nonyt),
            "unmatched_by_coord_method": dict(unmatched_cm),
            "by_coord_method": by_cm,
            "yangtu": yt_stats,
            "all_matched": dist_summary([r["distance_km"] for r in nonyt]),
            "same_vol_matches": {**dist_summary([r["distance_km"] for r in same_vol_all]),
                                 "note": "yangtu 以外の同一巻に同名地名があるもの。最も保守的な比較。"},
            "anchored_exact_refgeo_matches": {**dist_summary([r["distance_km"] for r in anchored]),
                                               "gt_50km": sum(1 for r in anchored if r["distance_km"] > 50),
                                               "gt_100km": sum(1 for r in anchored if r["distance_km"] > 100)},
            "interpolated_matches": dist_summary([r["distance_km"] for r in interp]),
            "by_status_same_vol": dict(Counter(r["status"] for r in same_vol_all)),
        },
        "matcher_benchmark": checks.get("benchmark", {}),
        "matcher_benchmark_far": checks.get("benchmark_far", []),
        "residual_interpolated": checks.get("residual", {}),
        "anchored_homonym_suspects": {
            "criterion": "coord_method が exact/ref_geo、同一巻照合、距離 100km 超",
            "n_names": len(collisions),
            "n_records": sum(c["n_records"] for c in collisions),
            "collisions": collisions,
        },
        "node_mismatches": [
            {k: r[k] for k in ("id", "vol", "river_name", "precision", "label", "token", "status",
                               "distance_km", "local_lon", "local_lat", "yangtu_lon", "yangtu_lat",
                               "yangtu_label", "yangtu_ink")}
            for r in sorted(node_rows, key=lambda r: -r["distance_km"]) if r["distance_km"] > 50
        ],
        "rivers": river_quality(),
    }
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT_DIR / "REPORT.md").write_text(build_report(summary), encoding="utf-8")
    print(f"wrote {OUT_DIR / 'summary.json'}")
    print(f"wrote {OUT_DIR / 'REPORT.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
