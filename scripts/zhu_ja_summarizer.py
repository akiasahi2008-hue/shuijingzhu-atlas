#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
『水經注』引用典籍カタログ（主要22書・メタ表記除外）および
酈道元注（注文）の日本語構造化ダイジェスト生成モジュール（純Python）。
"""
from __future__ import annotations

import re

# メタ参照（実在の単独典籍ではないもの）
EXCLUDED_META_BOOKS = {"經", "注", "碑文", "記", "傳", "書", "志", "詩注", "漢書注"}

# 主要22引用典籍カタログ（出現頻度順ベース）
CITATION_CATALOG_DEF = [
    {"name": "地理志", "reading": "ちりし", "cat": "地理書", "color": "#1f5f8b", "desc": "『漢書』地理志（班固撰）。漢代の郡県・河川の起点と流向の最重要基準。"},
    {"name": "春秋", "reading": "しゅんじゅう", "cat": "史書・春秋", "color": "#8b3a2b", "desc": "魯の年代記。春秋時代の城邑・会盟・戦役の地名比定に多用。"},
    {"name": "左傳", "reading": "さでん", "cat": "史書・春秋", "color": "#a84c32", "desc": "『春秋左氏傳』。春秋史の詳細な記事と古地名の宝庫。"},
    {"name": "山海經", "reading": "せんがいきょう", "cat": "神話・緯書", "color": "#6b4f8c", "desc": "戦国〜漢代の古代神話・地理書。水源や奇山怪水の記述に最頻出。"},
    {"name": "竹書紀年", "reading": "ちくしょきねん", "cat": "史書・春秋", "color": "#9c5a2c", "desc": "西晋期に汲郡魏墓から出土した編年史。戦国期の古城・河道変遷を記録。"},
    {"name": "史記", "reading": "しき", "cat": "史書・春秋", "color": "#7a4424", "desc": "司馬遷撰。河渠書・本紀・列伝など歴史地理と人物逸話の骨格。"},
    {"name": "郡國志", "reading": "ぐんこくし", "cat": "地理書", "color": "#2f7f9e", "desc": "『後漢書』郡国志（司馬彪撰）。後漢代の郡県所属と古跡の典拠。"},
    {"name": "漢書", "reading": "かんじょ", "cat": "史書・春秋", "color": "#b06a24", "desc": "班固撰。溝洫志・西域伝・列伝など漢代の実地理・治水史を引く。"},
    {"name": "地理風俗記", "reading": "ちりふうぞくき", "cat": "北魏・同時代地誌", "color": "#3d8267", "desc": "後漢・應劭撰（『風俗通義』系・地名語源書）。華北の地名由来に頻出。"},
    {"name": "十三州志", "reading": "じゅうさんしゅうし", "cat": "北魏・同時代地誌", "color": "#2a7568", "desc": "北涼・北魏の闞駰撰。河西・河套・西北諸州の正確な里程・沿革を引く。"},
    {"name": "尚書", "reading": "しょうしょ", "cat": "経書・子書", "color": "#5d554c", "desc": "儒家経典。周初の都城造営（洛誥）や古代王朝の地理記事の典拠。"},
    {"name": "詩", "reading": "しきょう", "cat": "経書・子書", "color": "#8c6d3f", "desc": "『詩經』。衛風・鄭風・秦風など河川を詠む古歌を風景描写に援用。"},
    {"name": "魏土地記", "reading": "ぎとちき", "cat": "北魏・同時代地誌", "color": "#1d7a74", "desc": "北魏初期の地誌。都城・郡県からの精密な方位・里程（去〇〇里）を記載。"},
    {"name": "爾雅", "reading": "じが", "cat": "経書・子書", "color": "#6c7ca8", "desc": "中国最古の訓詁辞典。「釈水」「釈地」の水系・地形定義に引用。"},
    {"name": "晉書", "reading": "しんじょ", "cat": "史書・春秋", "color": "#87486d", "desc": "王隱らの旧『晉書』地道記など。西晋・東晋期の郡県改置の典拠。"},
    {"name": "尚書・禹貢", "reading": "うこう", "cat": "地理書", "color": "#164b78", "desc": "『尚書』禹貢篇。大禹の治水と九州山川の古典的総括。"},
    {"name": "述征記", "reading": "じゅつせいき", "cat": "北魏・同時代地誌", "color": "#4f8d68", "desc": "東晋・郭縁生撰（劉裕北伐記）。黄河の渡津・城砦の実見記録。"},
    {"name": "國語", "reading": "こくご", "cat": "史書・春秋", "color": "#94503d", "desc": "周・魯・晋など諸国の言行録。河川治水や春秋地名の由来に引用。"},
    {"name": "淮南子", "reading": "えなんじ", "cat": "経書・子書", "color": "#7b6540", "desc": "前漢・劉安編。宇宙論・水源の異説・山岳の高さ比較に引用。"},
    {"name": "開山圖", "reading": "かいさんず", "cat": "神話・緯書", "color": "#86549c", "desc": "緯書（『遁甲開山圖』等）。山脈の霊異・避災伝説の引用元。"},
    {"name": "呂氏春秋", "reading": "りょししゅんじゅう", "cat": "経書・子書", "color": "#6e655c", "desc": "秦・呂不韋編。九州・九塞・九川の分類や先秦の故事を引用。"},
    {"name": "穆天子傳", "reading": "ぼくてんしでん", "cat": "神話・緯書", "color": "#7c528f", "desc": "汲冢出土の周穆王西征譚。九阿（九曲）・崑崙・西王母説話の典拠。"},
]

CATALOG_NAMES = {c["name"] for c in CITATION_CATALOG_DEF}

# 巻40『禹貢山水澤地所在』等 → 本編の詳しい酈道元注への相互参照マップ
YUGONG_RELATED_MAP: dict[str, list[str]] = {
    "v40_r04_01": ["v01_02", "v22_r01_01"],     # 嵩高
    "v40_r04_02": ["v25_r03_01", "v26_r02_01"], # 泰山
    "v40_r04_03": ["v32_r04_01"],               # 霍山
    "v40_r04_04": ["v19_06", "v04_06"],         # 華山
    "v40_r04_05": ["v04_05"],                   # 雷首山
    "v40_r04_06": ["v04_10"],                   # 砥柱山
    "v40_r04_07": ["v07_01"],                   # 王屋山
    "v40_r04_08": ["v09_r02_05"],               # 太行山
    "v40_r04_09": ["v11_r02_04", "v13_01"],     # 恒山
    "v40_r04_10": ["v14_r04_02", "v05_14"],     # 碣石山
    "v40_r04_11": ["v09_r02_01"],               # 析城山
    "v40_r04_12": ["v06_fen_07"],               # 太嶽山
    "v40_r04_13": ["v04_01"],                   # 壺口山
    "v40_r04_14": ["v04_03"],                   # 龍門山
    "v40_r04_15": ["v04_03"],                   # 梁山
    "v40_r04_16": ["v32_r08_01", "v32_r09_01"], # 荊山（南）
    "v40_r04_17": ["v18_01", "v16_r03_01"],     # 岐山
    "v40_r04_18": ["v17_06"],                   # 汧山
    "v40_r04_19": ["v19_01", "v17_05"],         # 隴山・終南山
    "v40_r04_21": ["v20_r01_01"],               # 嶓冢山
    "v40_r04_22": ["v17_01"],                   # 鳥鼠同穴山
    "v40_r04_23": ["v01_07", "v02_04"],         # 積石
    "v40_r04_27": ["v33_04"],                   # 三危山
    "v40_r04_28": ["v17_04"],                   # 朱圉山
    "v40_r04_29": ["v33_01"],                   # 岷山
    "v40_r04_30": ["v15_luo_02", "v15_luo_05"], # 熊耳山
    "v40_r04_31": ["v32_r08_01", "v32_r09_01"], # 荊山
    "v40_r04_34": ["v28_16", "v35_06"],         # 大別山
    "v40_r04_36": ["v30_01"],                   # 桐柏山
    "v40_r04_38": ["v38_r03_05"],               # 衡山
    "v40_r04_39": ["v35_05"],                   # 九江地
    "v40_r04_40": ["v35_01", "v28_15"],         # 雲夢澤
    "v40_r04_43": ["v29_mian_01", "v39_r10_01"],# 彭蠡澤
    "v40_r04_44": ["v33_01"],                   # 中江
    "v40_r04_45": ["v29_mian_04"],              # 震澤
    "v40_r04_46": ["v29_mian_04"],              # 北江
    "v40_r04_48": ["v30_14"],                   # 羽山
    "v40_r04_49": ["v07_09", "v07_10"],         # 陶丘
    "v40_r04_50": ["v08_14"],                   # 菏澤
    "v40_r04_51": ["v24_r02_03"],               # 雷澤
    "v40_r04_52": ["v08_18"],                   # 菏水
    "v40_r04_54": ["v08_02"],                   # 大野澤
    "v40_r04_55": ["v05_07"],                   # 大邳地
    "v40_r04_57": ["v33_01"],                   # 益州沱水
    "v40_r04_59": ["v34_06", "v34_07"],         # 荊州沱水
}


def get_system_id_for_vol(vol: int) -> str:
    if 1 <= vol <= 5: return "he_all"
    if vol == 6: return "fen_all"
    if vol in (7, 8): return "ji_all"
    if 9 <= vol <= 12: return "haihe_all"
    if vol in (13, 14): return "yanliao_all"
    if 15 <= vol <= 19: return "luowei_all"
    if 21 <= vol <= 24: return "huanghuai_all"
    if vol in (25, 26): return "shandong_all"
    if vol == 20 or (27 <= vol <= 32): return "hanhuai_all"
    if 33 <= vol <= 39: return "jiang_all"
    return "dongnan_all"


def filter_real_citations(raw_cits: list[str]) -> list[str]:
    return [c for c in raw_cits if c not in EXCLUDED_META_BOOKS]


def build_zhu_ja_digest(passage: dict, curated_entry: dict | None) -> dict:
    """注文の現代日本語ガイド情報を構築する（curated / auto_digest / none）。"""
    zhu = passage.get("zhu", "") or ""
    if curated_entry:
        return {
            "zhu_ja_type": "curated",
            "zhu_ja_title": curated_entry.get("title_ja", ""),
            "zhu_ja_summary": curated_entry.get("summary_ja", ""),
            "zhu_ja_highlights": curated_entry.get("highlights", []),
            "zhu_ja_quote_zh": curated_entry.get("quote_zh", ""),
            "zhu_ja_quote_ja": curated_entry.get("quote_ja", ""),
        }

    if not zhu.strip():
        is_v40_list = passage.get("river_id") in ("yugong_v40", "rinan_v40")
        summary = (
            "※本条は『水經』本文（經文）のみで、もともと酈道元注は付されていません（巻40の『禹貢山水澤地所在』や日南諸水では、本編で既述の項目や簡略一覧のため注が省かれています）。"
            if is_v40_list
            else "※本条は『水經』本文（經文）のみで、現存諸本（四庫全書本等）でも酈道元注は付されていません（末尾の結び句や前条注への統合等による省略）。"
        )
        return {
            "zhu_ja_type": "none",
            "zhu_ja_title": "",
            "zhu_ja_summary": summary,
            "zhu_ja_highlights": [],
            "zhu_ja_quote_zh": "",
            "zhu_ja_quote_ja": "",
        }

    ner = passage.get("ner", {})
    real_cits = filter_real_citations(ner.get("citations", []))
    highlights: list[str] = []

    # 1. 王莽の改称
    mang_hits = re.findall(r"王莽(?:之|更名曰?|改曰)([\u4e00-\u9fff]{2,5}?)(?:也|縣|郡|亭|，|。)", zhu)
    if mang_hits:
        uniq = list(dict.fromkeys(mang_hits))[:3]
        highlights.append(f"新・王莽期の改称記録：{'・'.join(uniq)}")

    # 2. 漢・晋・北魏などの年号・帝王記載
    era_hits = re.findall(
        r"(?:漢武帝|漢高帝|漢宣帝|漢光武|漢文帝|漢成帝|漢明帝|漢昭帝|漢獻帝|魏武|魏文帝|晉太康|孝文帝|皇魏|太和|建武|元鼎|元朔|元狩|始元|永初|延康|太始|義熙|永嘉|咸熙|建寧|正始)[\u4e00-\u9fff]{0,4}?(?:元年|二年|三年|四年|五年|六年|七年|八年|九年|十年|十一年|中)?",
        zhu,
    )
    era_clean = [e for e in dict.fromkeys(era_hits) if len(e) >= 2][:4]
    if era_clean:
        highlights.append(f"言及される時代・年号：{'、'.join(era_clean)}")

    # 3. 支流・故城・山岳・関津・祠廟碑刻
    if ner.get("tributaries"):
        highlights.append(f"周辺の支流・水路：{'・'.join(ner['tributaries'][:5])}")
    if ner.get("cities"):
        highlights.append(f"沿線の故城・塢亭：{'・'.join(ner['cities'][:5])}")
    if ner.get("mountains"):
        highlights.append(f"関連する山岳・渓谷：{'・'.join(ner['mountains'][:4])}")
    if ner.get("passes"):
        highlights.append(f"関津・渡河・泉澤：{'・'.join(ner['passes'][:4])}")
    if ner.get("shrines"):
        highlights.append(f"祠廟・陵墓・碑刻：{'・'.join(ner['shrines'][:4])}")
    if ner.get("distances"):
        highlights.append(f"方位・里程の手がかり：{'、'.join(ner['distances'][:4])}")
    if real_cits:
        highlights.append(f"引用典籍：{'・'.join(f'《{c}》' for c in real_cits[:6])}")

    # 自動要約文（自然な1〜2文）
    parts: list[str] = []
    if len(zhu) >= 1500:
        parts.append(f"約{len(zhu):,}字に及ぶ長文注です。")
    elif len(zhu) >= 500:
        parts.append(f"約{len(zhu):,}字の中篇注です。")
    else:
        parts.append(f"{len(zhu):,}字の簡潔な注文です。")

    elems = []
    if ner.get("tributaries"):
        elems.append(f"支流（{'・'.join(ner['tributaries'][:3])}等）")
    if ner.get("cities"):
        elems.append(f"故城（{'・'.join(ner['cities'][:3])}等）")
    if ner.get("mountains"):
        elems.append(f"山谷（{'・'.join(ner['mountains'][:2])}等）")
    if ner.get("shrines"):
        elems.append(f"祠廟・陵墓・碑（{'・'.join(ner['shrines'][:2])}等）")
    if elems:
        parts.append("、".join(elems) + "を辿り、")
    if real_cits:
        parts.append(f"{'・'.join(f'《{c}》' for c in real_cits[:3])}などの文献を引用して沿線の歴史地理を考証しています。")
    else:
        parts.append("沿線の流向と地勢・故跡を補っています。")

    return {
        "zhu_ja_type": "auto_digest",
        "zhu_ja_title": f"{passage['river_name']}・注文要点ガイド（自動整理）",
        "zhu_ja_summary": "".join(parts),
        "zhu_ja_highlights": highlights,
        "zhu_ja_quote_zh": "",
        "zhu_ja_quote_ja": "",
    }
