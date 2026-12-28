#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
『水經注』歴史水系GIS 受け入れ・整合性検証スクリプト
検査項目:
  1. 件数・形式整合（parsed_volumes / geo_accuracy_report / GeoJSON / JS バンドル / texts チャンク）
  2. 確定件数チェック（40巻欠巻なし・125水系・713条・8,855スポット・77合流分流・159用語・22典籍・53名文・638注文）
  3. S1 系統ラベル実データ一致（systems 全12件の条数・川数）
  4. 和訳カバー・テキスト型チェック（jing_ja 全713条、zhu_ja_full 全638注文、空/原文同一/配列混入0）
  5. ID重複・参照整合・S4重複集計（name+passage_id+cat重複0、name+coord重複件数同期）
  6. S3 距離外れ値チェック（修正5件が<50km、100/200km超・distant_ref件数一致、レポート存在）
  7. S5 流路セグメントチェック（非点集合河川でセグメント0が0件）
  8. S7 同名河川分離チェック（沮水・汶水が別river_idかつ巻数非重複）
  9. HTML / guide / README / LICENSE / ASSET_VER / JS構文 / FTP公開範囲チェック
"""
from __future__ import annotations

import ast
import json
import math
import re
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "data"
GJ = BASE / "geojson"
JS = BASE / "js"
VERIF = BASE / "verification"

EXPECTED_VOLS = 40
EXPECTED_RIVERS = 125
EXPECTED_PASSAGES = 713
EXPECTED_LANDMARKS = 8855
EXPECTED_CONFS = 77
EXPECTED_GLOSSARY = 159
EXPECTED_CIT_CATALOG = 22
EXPECTED_CURATED = 53
EXPECTED_ZHU_WITH_TEXT = 638
EXPECTED_ASSET_VER = "20261228b"


def haversine_km(a: list[float], b: list[float]) -> float:
    r = 6371.0
    lon1, lat1, lon2, lat2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    dlon, dlat = lon2 - lon1, lat2 - lat1
    h = math.sin(dlat * 0.5) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon * 0.5) ** 2
    return 2.0 * r * math.asin(math.sqrt(min(1.0, h)))


def load_js_json(path: Path, prefix: str):
    raw = path.read_text(encoding="utf-8")
    idx = raw.index(prefix) + len(prefix)
    end = raw.rindex(";")
    return json.loads(raw[idx:end])


def load_text_chunks() -> dict[str, dict]:
    merged: dict[str, dict] = {}
    texts_dir = JS / "texts"
    for f in sorted(texts_dir.glob("*.js")):
        raw = f.read_text(encoding="utf-8")
        m = re.search(r"window\.__SJZ_TEXT_CHUNKS\[(\"[^\"]+\")\]=", raw)
        if not m:
            raise ValueError(f"Invalid text chunk format: {f}")
        start = m.end()
        end = raw.rindex(";")
        chunk = json.loads(raw[start:end])
        merged.update(chunk)
    return merged


def load_landmarks_js() -> list:
    raw = (JS / "shuijingzhu_atlas_landmarks.js").read_text(encoding="utf-8")
    m = re.search(r"window\.__SJZ_LANDMARKS=", raw)
    if not m:
        raise ValueError("Invalid landmarks JS format")
    start = m.end()
    end = raw.rindex(";")
    return json.loads(raw[start:end])


def check_balanced_js(js_text: str) -> bool:
    """括弧バランス検査（コメント・文字列・正規表現・ネストしたテンプレートリテラル対応）"""
    stack: list[str] = []
    pairs = {")": "(", "}": "{", "]": "["}
    i = 0
    n = len(js_text)
    # mode stack: "code" | "tmpl" | "expr" (inside ${...} of a template literal)
    in_str: str | None = None
    in_line_comment = False
    in_block_comment = False
    in_regex = False
    in_regex_class = False
    tmpl_brace_stack: list[int] = []  # stack depth when entering ${
    prev_sig = ""
    while i < n:
        ch = js_text[i]
        nxt = js_text[i + 1] if i + 1 < n else ""
        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
        elif in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 1
        elif in_regex:
            if ch == "\\":
                i += 1
            elif ch == "[":
                in_regex_class = True
            elif ch == "]":
                in_regex_class = False
            elif ch == "/" and not in_regex_class:
                in_regex = False
                prev_sig = "/"
        elif in_str == "`":
            if ch == "\\":
                i += 1
            elif ch == "$" and nxt == "{":
                tmpl_brace_stack.append(len(stack))
                stack.append("${")
                in_str = None
                prev_sig = "{"
                i += 1
            elif ch == "`":
                in_str = None
                prev_sig = "s"
        elif in_str:
            if ch == "\\":
                i += 1
            elif ch == in_str:
                in_str = None
                prev_sig = "s"
        else:
            if ch == "/" and nxt == "/":
                in_line_comment = True
                i += 1
            elif ch == "/" and nxt == "*":
                in_block_comment = True
                i += 1
            elif ch == "/" and prev_sig in ("", "(", "[", "{", ",", ";", "=", ":", "!", "&", "|", "?", "+", "-", "*", "%", "<", ">", "~", "^"):
                in_regex = True
                in_regex_class = False
            elif ch in ("'", '"', "`"):
                in_str = ch
            elif ch in "({[":
                stack.append(ch)
                prev_sig = ch
            elif ch == "}" and stack and stack[-1] == "${":
                stack.pop()
                tmpl_brace_stack.pop()
                in_str = "`"
            elif ch in ")}]":
                if not stack or stack[-1] != pairs[ch]:
                    return False
                stack.pop()
                prev_sig = ch
            elif not ch.isspace():
                prev_sig = ch
        i += 1
    return len(stack) == 0 and in_str is None and not in_regex and not tmpl_brace_stack


def main() -> int:
    errors: list[str] = []

    parsed = json.loads((DATA / "parsed_volumes.json").read_text(encoding="utf-8"))
    report = json.loads((DATA / "geo_accuracy_report.json").read_text(encoding="utf-8"))
    data_bundle = load_js_json(JS / "shuijingzhu_atlas_data.js", "window.SHUIJINGZHU_DATA=")
    lm_rows = load_landmarks_js()
    texts = load_text_chunks()

    gj_rivers = json.loads((GJ / "rivers.geojson").read_text(encoding="utf-8"))["features"]
    gj_nodes = json.loads((GJ / "jing_nodes.geojson").read_text(encoding="utf-8"))["features"]
    gj_lms = json.loads((GJ / "zhu_landmarks.geojson").read_text(encoding="utf-8"))["features"]
    gj_confs = json.loads((GJ / "confluences.geojson").read_text(encoding="utf-8"))["features"]
    gj_cits = json.loads((GJ / "citations.geojson").read_text(encoding="utf-8"))["features"]

    nodes = data_bundle["nodes"]
    rivers = data_bundle["rivers"]
    confs = data_bundle["confluences"]
    systems = data_bundle["systems"]
    node_map = {n["id"]: n for n in nodes}
    river_map = {r["id"]: r for r in rivers}

    # 1. Volumes & confirmed counts
    vols = sorted(v["vol"] for v in parsed["volumes"])
    if vols != list(range(1, EXPECTED_VOLS + 1)):
        errors.append(f"Missing/extra volumes: {vols}")

    checks = [
        ("volumes", len(vols), report["total_volumes"], EXPECTED_VOLS),
        ("rivers", len(rivers), report["total_rivers"], EXPECTED_RIVERS),
        ("passages", len(nodes), len(gj_nodes), len(texts), report["total_passages"], EXPECTED_PASSAGES),
        ("landmarks", len(gj_lms), len(lm_rows), report["zhu_landmarks_total"], EXPECTED_LANDMARKS),
        ("confluences", len(confs), len(gj_confs), report["confluences_total"], EXPECTED_CONFS),
        ("glossary", len(data_bundle["glossary"]), report["glossary_terms"], EXPECTED_GLOSSARY),
        ("citation_catalog", len(data_bundle["citation_catalog"]), report["citation_catalog_count"], EXPECTED_CIT_CATALOG),
        ("curated_zhu_ja", sum(1 for n in nodes if n.get("has_curated_zhu_ja")), report["curated_zhu_ja_count"], EXPECTED_CURATED),
        ("zhu_with_text", sum(1 for n in nodes if n.get("has_zhu")), report["zhu_with_text_total"], EXPECTED_ZHU_WITH_TEXT),
        ("citing_passages", sum(1 for n in nodes if n.get("cit_count", 0) > 0), len(gj_cits), report["citing_passages_total"]),
    ]
    for row in checks:
        if len(set(row[1:])) != 1:
            errors.append(f"Count mismatch for {row[0]}: {row[1:]}")

    # 2. S1: System label counts == actual node/river counts
    sys_nodes = Counter(n["sys_id"] for n in nodes)
    sys_rivers: dict[str, set[str]] = defaultdict(set)
    for n in nodes:
        sys_rivers[n["sys_id"]].add(n["river_id"])
    sys_sum = 0
    for s in systems:
        sid = s["id"]
        actual_n = len(nodes) if sid == "ALL" else sys_nodes[sid]
        actual_r = len(rivers) if sid == "ALL" else len(sys_rivers[sid])
        if sid != "ALL":
            sys_sum += actual_n
        if s.get("node_count") != actual_n:
            errors.append(f"System {sid} node_count={s.get('node_count')} != actual {actual_n}")
        if s.get("river_count") != actual_r:
            errors.append(f"System {sid} river_count={s.get('river_count')} != actual {actual_r}")
        m_t = re.search(r"(\d+)条", s.get("vols", ""))
        if not m_t or int(m_t.group(1)) != actual_n:
            errors.append(f"System {sid} vols label条数 mismatch: {s.get('vols')} vs actual {actual_n}")
        m_r = re.search(r"(\d+)川", s.get("vols", ""))
        if m_r and int(m_r.group(1)) != actual_r:
            errors.append(f"System {sid} vols label川数 mismatch: {s.get('vols')} vs actual {actual_r}")
        if sid == "ALL":
            for fld in ("reading", "summary_ja"):
                m_all = re.search(r"(\d+)条", s.get(fld, ""))
                if not m_all or int(m_all.group(1)) != actual_n:
                    errors.append(f"System ALL {fld} 条数 mismatch: {s.get(fld)} vs actual {actual_n}")
    if sys_sum != len(nodes):
        errors.append(f"Sum of non-ALL system nodes ({sys_sum}) != total ({len(nodes)})")

    # 3. Translation coverage & text types
    jing_empty = 0
    jing_same = 0
    zhu_missing_full = 0
    non_str_count = 0
    for n in nodes:
        pid = n["id"]
        t = texts.get(pid)
        if t is None:
            errors.append(f"Missing text entry for {pid}")
            continue
        for k in ("jing", "jing_ja", "zhu", "zhu_ja_full"):
            if not isinstance(t.get(k, ""), str):
                non_str_count += 1
                errors.append(f"Non-str {k} in texts[{pid}]")
        if not (n.get("jing_ja") or "").strip():
            jing_empty += 1
        if (n.get("jing_ja") or "").strip() == (n.get("jing") or "").strip():
            jing_same += 1
        if n.get("has_zhu") and not (t.get("zhu_ja_full") or "").strip():
            zhu_missing_full += 1
    if jing_empty or jing_same or zhu_missing_full or non_str_count:
        errors.append(
            f"Translation issues: jing_empty={jing_empty}, jing_same={jing_same}, "
            f"zhu_missing_full={zhu_missing_full}, non_str={non_str_count}"
        )

    # 4. ID uniqueness, referential integrity, S4 duplicate check
    if len(node_map) != len(nodes):
        errors.append("Duplicate node IDs")
    if len(river_map) != len(rivers):
        errors.append("Duplicate river IDs")
    if len({f["properties"]["id"] for f in gj_lms}) != len(gj_lms):
        errors.append("Duplicate landmark IDs")
    if len({c["id"] for c in confs}) != len(confs):
        errors.append("Duplicate confluence IDs")

    for r in rivers:
        for nid in r["node_ids"]:
            if nid not in node_map:
                errors.append(f"River {r['id']} references missing node {nid}")
    for n in nodes:
        if n["river_id"] not in river_map:
            errors.append(f"Node {n['id']} references missing river {n['river_id']}")
        for rp in n.get("related_passages", []):
            if rp["id"] not in node_map:
                errors.append(f"Node {n['id']} related_passages missing {rp['id']}")
    for c in confs:
        if c["passage_id"] not in node_map:
            errors.append(f"Confluence {c['id']} missing passage {c['passage_id']}")

    seen_npc = set()
    dup_npc = 0
    nc_counter = Counter()
    gt100 = Counter()
    gt200 = Counter()
    distant_ref = 0
    for f in gj_lms:
        p = f["properties"]
        c = f["geometry"]["coordinates"]
        pid = p["passage_id"]
        if pid not in node_map:
            errors.append(f"Landmark {p['id']} missing passage {pid}")
            continue
        npc_key = (p["name"], pid, p["cat"])
        if npc_key in seen_npc:
            dup_npc += 1
        seen_npc.add(npc_key)
        nc_counter[(p["name"], tuple(c))] += 1
        d = haversine_km(c, node_map[pid]["coord"])
        pd = p.get("parent_dist_km", round(d, 1))
        if abs(d - pd) > 0.2:
            errors.append(f"Landmark {p['id']} parent_dist_km mismatch: calc={d:.1f} vs prop={pd}")
        if pd > 100.0:
            gt100[p["coord_method"]] += 1
        if pd > 200.0:
            gt200[p["coord_method"]] += 1
        if p.get("is_distant_ref"):
            distant_ref += 1

    if dup_npc:
        errors.append(f"Duplicate (name, passage_id, cat) landmarks: {dup_npc}")
    unique_nc = len(nc_counter)
    dup_nc_groups = sum(1 for v in nc_counter.values() if v > 1)
    dup_nc_extra = sum(v - 1 for v in nc_counter.values() if v > 1)
    if (
        unique_nc != report.get("zhu_landmarks_unique_name_coord")
        or dup_nc_groups != report.get("zhu_landmarks_dup_name_coord_groups")
        or dup_nc_extra != report.get("zhu_landmarks_dup_name_coord_extra")
    ):
        errors.append("S4 duplicate stats mismatch with geo_accuracy_report.json")

    # 5. S3: 5 fixed misassignments < 50km & stats match & report exists
    fixed_targets = [
        ("r_v37_02", "涇水"),
        ("jiangshui", "彭城"),
        ("jinshui", "汾水"),
        ("wenshui", "汾水"),
        ("r_v21_01", "丹水"),
    ]
    for rid, name in fixed_targets:
        hits = [f for f in gj_lms if f["properties"]["river_id"] == rid and f["properties"]["name"] == name]
        if not hits:
            errors.append(f"Fixed S3 target not found: {rid}/{name}")
        for f in hits:
            d = f["properties"]["parent_dist_km"]
            if d > 50.0:
                errors.append(f"Fixed S3 target still >50km: {rid}/{name} = {d} km")
    if sum(gt100.values()) != report.get("zhu_landmarks_gt100km", {}).get("total"):
        errors.append("S3 >100km count mismatch with report")
    if sum(gt200.values()) != report.get("zhu_landmarks_gt200km", {}).get("total"):
        errors.append("S3 >200km count mismatch with report")
    if distant_ref != report.get("zhu_landmarks_distant_ref_count"):
        errors.append("S3 is_distant_ref count mismatch with report")
    if not (VERIF / "landmark_distance_outliers.md").is_file():
        errors.append("verification/landmark_distance_outliers.md missing")

    # 6. S5: Non-point-collection rivers must have >= 1 segment
    no_seg_non_pt = [r["id"] for r in rivers if not r.get("is_point_collection") and len(r.get("segments", [])) == 0]
    if no_seg_non_pt:
        errors.append(f"S5 non-point-collection rivers without segments: {no_seg_non_pt}")

    # 7. S7: Same-name rivers separated with non-overlapping vols
    by_rname: dict[str, list[dict]] = defaultdict(list)
    for r in rivers:
        by_rname[r["name"]].append(r)
    dup_rnames = {}
    for rn, lst in by_rname.items():
        if len(lst) > 1:
            dup_rnames[rn] = [(x["id"], x["vols"]) for x in lst]
            vol_seen: set[int] = set()
            for x in lst:
                for v in x["vols"]:
                    if v in vol_seen:
                        errors.append(f"S7 same-name river {rn} shares volume {v}")
                    vol_seen.add(v)

    # 8. LICENSE / HTML / guide / README / ASSET_VER / JS syntax / FTP scope
    lic_path = BASE / "LICENSE"
    if not lic_path.is_file():
        errors.append("LICENSE missing")
    else:
        lic_txt = lic_path.read_text(encoding="utf-8")
        for tok in ("MIT License", "CC-BY-4.0", "東洋文庫", "HydroRIVERS", "Natural Earth"):
            if tok not in lic_txt:
                errors.append(f"LICENSE missing required token: {tok}")

    index_html = (BASE / "index.html").read_text(encoding="utf-8")
    for stale in ("プロトタイプ", "卷1〜5・卷15", "全収録水系"):
        if stale in index_html:
            errors.append(f"index.html contains stale text: {stale}")
    for tok in (
        'property="og:title"',
        'property="og:description"',
        'property="og:url"',
        'name="twitter:card"',
        "<noscript>",
        'id="chk-wall-yangtu"',
        'id="grp-wall-yangtu"',
        "0.415km",
        "125水系",
        "713条",
        "8,855",
        f"?v={EXPECTED_ASSET_VER}",
    ):
        if tok not in index_html:
            errors.append(f"index.html missing required token: {tok}")

    guide_html = (BASE / "guide.html").read_text(encoding="utf-8")
    for tok in (
        'property="og:title"',
        'name="twitter:card"',
        "125",
        "713",
        "8,855",
        "長城レイヤー",
        f"?v={EXPECTED_ASSET_VER}",
    ):
        if tok not in guide_html:
            errors.append(f"guide.html missing required token: {tok}")

    readme_txt = (BASE / "README.md").read_text(encoding="utf-8")
    for tok in ("125水系", "713条", "8,855", "8,692", "0.415", "CC-BY-4.0", "東洋文庫", "LICENSE"):
        if tok not in readme_txt:
            errors.append(f"README.md missing required token: {tok}")

    app_js = (JS / "app.js").read_text(encoding="utf-8")
    if f"ASSET_VER = '{EXPECTED_ASSET_VER}'" not in app_js:
        errors.append(f"js/app.js ASSET_VER != {EXPECTED_ASSET_VER}")
    js_balanced = check_balanced_js(app_js)
    if not js_balanced:
        errors.append("Unbalanced parens/braces/brackets in js/app.js")
    node_bin = shutil.which("node")
    node_check = "skipped (node not found)"
    if node_bin:
        proc = subprocess.run([node_bin, "--check", str(JS / "app.js")], capture_output=True, text=True)
        if proc.returncode != 0:
            errors.append(f"node --check js/app.js failed: {proc.stderr.strip()}")
            node_check = "FAILED"
        else:
            node_check = "PASSED"

    ftp_src = (BASE / "scripts" / "ftp_upload_shuijingzhu.py").read_text(encoding="utf-8")
    ftp_tree = ast.parse(ftp_src)
    target_subdirs = None
    publish_data_files = None
    for stmt in ftp_tree.body:
        if isinstance(stmt, ast.Assign):
            for t in stmt.targets:
                if isinstance(t, ast.Name) and t.id == "TARGET_SUBDIRS":
                    target_subdirs = ast.literal_eval(stmt.value)
                elif isinstance(t, ast.Name) and t.id == "PUBLISH_DATA_FILES":
                    publish_data_files = ast.literal_eval(stmt.value)
    if target_subdirs is None or "scripts" in target_subdirs:
        errors.append(f"FTP TARGET_SUBDIRS must exclude 'scripts': {target_subdirs}")
    if not publish_data_files or publish_data_files != {"geo_accuracy_report.json"}:
        errors.append(f"FTP PUBLISH_DATA_FILES unexpected: {publish_data_files}")

    # Output summary
    print("=== SHUIJINGZHU ATLAS INTEGRITY REPORT ===")
    print(f"Volumes/Rivers/Passages: {len(vols)} / {len(rivers)} / {len(nodes)} (missing vols: 0)")
    print(f"Translations: jing_ja={len(nodes)-jing_empty}/{len(nodes)} (same={jing_same}), zhu_ja_full={EXPECTED_ZHU_WITH_TEXT-zhu_missing_full}/{EXPECTED_ZHU_WITH_TEXT}")
    print(f"Confluences/Glossary/Citations/Curated: {len(confs)} / {len(data_bundle['glossary'])} / {len(data_bundle['citation_catalog'])} / {EXPECTED_CURATED}")
    print(f"Landmarks: total={len(gj_lms)}, unique(name,coord)={unique_nc}, dup_groups={dup_nc_groups}, dup_extra={dup_nc_extra}, dup(name,passage,cat)={dup_npc}")
    print(f"Landmark distances: >100km={sum(gt100.values())} {dict(gt100)}, >200km={sum(gt200.values())} {dict(gt200)}, distant_ref={distant_ref}")
    print(f"Systems ({len(systems)}): " + ", ".join(f"{s['id']}={s['node_count']}" for s in systems))
    print(f"S5 no-segment non-point rivers: {no_seg_non_pt}")
    print(f"S7 same-name rivers: {dup_rnames}")
    print(f"JS syntax: balanced={js_balanced}, node --check={node_check}")
    print(f"FTP scope: TARGET_SUBDIRS={target_subdirs}, PUBLISH_DATA_FILES={sorted(publish_data_files or [])}")

    if errors:
        print(f"\nFAILED ({len(errors)} issues):")
        for e in errors:
            print("  -", e)
        return 1
    print("\nALL ACCEPTANCE CHECKS PASSED (0 errors)!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
