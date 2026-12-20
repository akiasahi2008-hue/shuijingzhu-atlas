#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Step 2: 『水經注』Wikisource 原文の經注分離・水系構造化・固有表現抽出（NER）スクリプト。
- 巻1〜5 のように ==水名== 見出しが無い巻は {{header|section=...}} をデフォルト水名にする。
- 巻15 のように ==洛水== 見出しがある巻は、見出し出現でカレント水名を切り替える。
- ネストしたテンプレート（例: :{{*|...{{YL|建武二年}}...}}）をブレース深さ解析で安全に展開する。
- 全40巻へ展開可能な汎用設計。
出力: data/parsed_volumes.json
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "原文"
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

# 河川名 → 安定IDマップ（全40巻展開時もフォールバック生成）
RIVER_ID_MAP = {
    "河水": "heshui",
    "洛水": "luoshui",
    "伊水": "yishui",
    "瀍水": "chanshui",
    "澗水": "jianshui",
    # 巻6: 汾水系
    "汾水": "fenshui",
    "澮水": "kuaishui",
    "涑水": "sushui",
    "文水": "wenshui",
    "原公水": "yuangongshui",
    "洞過水": "dongguoshui",
    "晉水": "jinshui",
    "湛水": "zhanshui",
    # 巻7〜8: 濟水
    "濟水": "jishui",
    # 巻17〜19: 渭水
    "渭水": "weishui",
    # 巻27〜29: 沔水／漢水系
    "沔水": "mianshui",
    "潛水": "qianshui",
    "湍水": "tuanshui",
    "均水": "junshui",
    "粉水": "funshui",  # 汾水(fenshui)と衝突防止
    "白水": "baishui",
    "比水": "bishui",
    # 巻30: 淮水
    "淮水": "huaishui",
    # 巻33〜35: 江水
    "江水": "jiangshui",
}

# 同名異河の巻別ID分離（全40巻完全版用）
RIVER_VOL_ID_MAP = {
    (16, "沮水"): "jushui_v16",   # 陝西沮水
    (32, "沮水"): "jushui_v32",   # 湖北沮水
    (24, "汶水"): "wenshui_v24",  # 山東・大汶河
    (26, "汶水"): "wenshui_v26",  # 山東・東汶水
    (40, "禹貢"): "yugong_v40",   # 禹貢山水澤地所在（地点群）
    (40, "日南"): "rinan_v40",    # 江以南至日南郡二十水
}

# 点群扱いセクション（折れ線を描かない）
POINT_COLLECTION_SECTIONS = {
    (40, "禹貢"),
    (40, "日南"),
}

RIVER_SHORT_ID = {
    "洛水": "luo",
    "伊水": "yi",
    "瀍水": "chan",
    "澗水": "jian",
    # 巻6
    "汾水": "fen",
    "澮水": "kuai",
    "涑水": "su",
    "文水": "wen",
    "原公水": "yg",
    "洞過水": "dg",
    "晉水": "jin",
    "湛水": "zhan",
    # 巻29
    "沔水": "mian",
    "潛水": "qian",
    "湍水": "tuan",
    "均水": "jun",
    "粉水": "fun",
    "白水": "bai",
    "比水": "bi",
}

# 典籍表記の正規化
BOOK_NORM = {
    "春秋左氏": "左傳",
    "春秋左氏傳": "左傳",
    "春秋左傳": "左傳",
    "左氏傳": "左傳",
    "左氏": "左傳",
    "漢書地理志": "地理志",
    "班固地理志": "地理志",
    "禹貢": "尚書・禹貢",
    "洛誥": "尚書・洛誥",
}

# 一般名詞・ノイズ除外ストップワード
STOP_TRIBUTARY = {
    "其水", "此水", "是水", "大水", "小水", "清水", "濁水", "洪水", "流水",
    "二水", "三水", "兩水", "一水", "諸水", "眾水", "衆水", "海水", "泉水",
    "雨水", "春水", "秋水", "夏水", "冬水", "北水", "南水", "東水", "西水",
    "上水", "下水", "中水", "左水", "右水", "分水", "入水", "出水", "行水",
    "兩川", "二川", "三川", "大川", "小川", "一川", "山川", "川谷", "川水",
    "百川", "千川", "名川", "平川", "故河", "大河", "小河", "黃河", "河北",
    "河南", "河東", "河西", "河內", "河外", "河上", "河側", "河間", "河曲",
    "河口", "河水", "北河", "南河", "西河", "東河", "一渠", "故渠", "名渠",
    "此溪", "彼溪", "北溪", "南溪", "東溪", "西溪", "大溪", "小溪",
    "一溝", "故溝", "北溝", "南溝", "石澗", "北澗", "南澗", "東澗", "西澗",
    "又合", "又東", "又北", "又南", "又西", "自北", "自南", "謂之", "之水",
}

STOP_CITY = {
    "故城", "古城", "新城", "大城", "小城", "北城", "南城", "東城", "西城",
    "内城", "內城", "外城", "縣城", "郡城", "州城", "都城", "宮城", "京城",
    "方城", "土城", "石城", "木城", "空城", "孤城", "荒城", "名城", "連城",
    "故縣", "此城", "其城", "是城", "一城", "二城", "三城", "築城", "城南",
    "城北", "城東", "城西", "縣故城", "之故城", "舊城", "重城", "高城",
    "其邑", "此邑", "大邑", "小邑", "都邑", "封邑", "下邑", "縣邑",
    "故亭", "北亭", "南亭", "東亭", "西亭", "亭聚", "一亭", "孤亭",
    "一塢", "故塢", "土塢", "石塢", "山塢", "此塢", "聚邑", "村聚",
    "舊聚", "大聚", "縣之", "郡之", "國都",
}

STOP_MOUNTAIN = {
    "南山", "北山", "東山", "西山", "大山", "小山", "高山", "深山", "名山",
    "群山", "羣山", "諸山", "眾山", "衆山", "一山", "二山", "三山", "兩山",
    "此山", "是山", "其山", "彼山", "別山", "中山", "上山", "下山", "仙山",
    "神山", "荒山", "空山", "孤山", "連山", "重山", "開山", "山南", "山北",
    "山東", "山西", "山上", "山下", "北原", "南原", "東原", "西原", "高原",
    "平原", "荒原", "大原", "原上", "原下", "原阜", "一阜", "石阜", "山阜",
    "大谷", "小谷", "北谷", "南谷", "東谷", "西谷", "深谷", "山谷", "幽谷",
    "一谷", "峽谷", "山嶺", "東嶺", "西嶺", "北嶺", "南嶺", "高嶺", "一峰",
    "二峰", "雙峰", "孤峰", "高峰", "石丘", "一丘", "大丘", "一坂", "高坂",
}

STOP_PASS = {
    "一津", "大津", "小津", "故津", "此津", "渡口", "水口", "溪口", "澗口",
    "谷口", "峽口", "河口", "入口", "出口", "石關", "故關", "關城", "關防",
    "大關", "一泉", "三泉", "五泉", "溫泉", "清泉", "寒泉", "湧泉", "石泉",
    "源泉", "甘泉", "名泉", "其泉", "此泉", "北泉", "南泉", "一澤", "大澤",
    "此澤", "其澤", "一海", "大海", "北海", "南海", "東海", "西海", "海外",
    "海中", "一池", "大池", "小池", "深淵", "一淵", "大淵", "石橋", "一橋",
    "浮橋", "津渡", "一渡", "大渡", "此渚", "一渚", "沙渚", "一潭", "深潭",
}

STOP_SHRINE = {
    "其碑", "此碑", "一碑", "石碑", "古碑", "大碑", "無碑", "有碑", "碑闕",
    "其墓", "此墓", "一墓", "古墓", "大墓", "冢墓", "墓塋", "陵墓", "一陵",
    "大陵", "古陵", "其祠", "此祠", "一祠", "古祠", "廟祠", "祠廟", "一廟",
    "此廟", "大廟", "神廟", "古廟", "一臺", "高臺", "石臺", "土臺", "一壇",
    "祭壇", "一觀", "此觀", "闕下", "一闕",
}

# 漢語方位の正規化
DIR_ORDER = ["東北", "東南", "西北", "西南", "東", "西", "南", "北"]


def clean_inline_wiki(text: str) -> str:
    """インラインの Wiki リンクと {{YL|...}} 等のテンプレートを安全に展開する。"""
    s = text
    # MediaWiki 字形変換保護 -{咸}- -> 咸、-{zh:巘;zh-hant:巘;zh-hans:𪩘}- -> 巘
    def _unwrap_mw_variant(m: re.Match) -> str:
        inner = m.group(1)
        if ";" in inner and ":" in inner:
            pairs = {}
            for part in inner.split(";"):
                if ":" in part:
                    k, v = part.split(":", 1)
                    pairs[k.strip().lower()] = v.strip()
            for pref in ("zh-hant", "zh-tw", "zh-hk", "zh"):
                if pref in pairs and pairs[pref]:
                    return pairs[pref]
            return next(iter(pairs.values()), inner)
        return inner

    while "-{" in s and "}-" in s:
        ns = re.sub(r"-\{([^{}]+)\}-", _unwrap_mw_variant, s)
        if ns == s:
            break
        s = ns
    # {{CJK-New-Char|...}} を除去
    s = re.sub(r"\{\{CJK-New-Char\|[^}]+\}\}", "", s)
    # {{另|闕}} -> 闕
    s = re.sub(r"\{\{另\|([^}]+)\}\}", r"\1", s)
    # {{!|𪨱|⿱山兆}} -> 𪨱（第1引数の漢字を採用）
    s = re.sub(r"\{\{!\|([^|}]+)(?:\|[^}]*)?\}\}", r"\1", s)
    # {{專名號|鴈門|陰館縣}} -> 鴈門陰館縣
    s = re.sub(
        r"\{\{專名號\|([^}]+)\}\}",
        lambda m: "".join(part.strip() for part in m.group(1).split("|")),
        s,
    )
    # {{YL|建武二年}} -> 建武二年
    s = re.sub(r"\{\{YL\|([^}]+)\}\}", r"\1", s)
    # {{*|...}} がインラインにある場合（例: 渠{{*|沙水}}）
    s = re.sub(r"\{\{\*\|([^{}]*)\}\}", r"\1", s)
    # [[link|display]] -> display, [[link]] -> link
    s = re.sub(r"\[\[[^\]|]+\|([^\]]+)\]\]", r"\1", s)
    s = re.sub(r"\[\[([^\]]+)\]\]", r"\1", s)
    # 念のため残った ''' / '' を整理
    s = s.replace("'''", "").replace("''", "")
    return s.strip()


def extract_header_info(text: str) -> tuple[dict[str, str], str]:
    """先頭の {{header ...}} / {{Header ...}} を解析して辞書と本文残りを返す。"""
    # 巻34のように {{header}} の前に {{CJK-New-Char|...}} 行がある場合を先に除去
    pre = re.sub(r"^\s*(?:\{\{CJK-New-Char\|[^}]+\}\}\s*)+", "", text)
    m = re.match(r"^\s*\{\{[Hh]eader\b", pre)
    if not m:
        return {}, pre
    depth = 0
    i = m.start()
    end_idx = -1
    while i < len(pre) - 1:
        if pre[i : i + 2] == "{{":
            depth += 1
            i += 2
            continue
        if pre[i : i + 2] == "}}":
            depth -= 1
            i += 2
            if depth == 0:
                end_idx = i
                break
            continue
        i += 1
    if end_idx == -1:
        return {}, pre
    header_block = pre[m.start() : end_idx]
    rest = pre[end_idx:]
    info: dict[str, str] = {}
    for line in header_block.split("|"):
        if "=" in line:
            k, v = line.split("=", 1)
            k = k.strip().strip("{}")
            v = clean_inline_wiki(v.strip().rstrip("}"))
            if k:
                info[k] = v
    return info, rest


def unwrap_note_line(line: str) -> str:
    """`:{{*|...}}` 行から注文本文をブレース深さ解析で安全に取り出す。"""
    s = line.strip()
    if s.startswith(":{{*|"):
        inner_start = s.index("{{*|") + 4
        # 対応する末尾 }} を探す
        depth = 1
        i = inner_start
        inner_end = len(s)
        while i < len(s) - 1:
            if s[i : i + 2] == "{{":
                depth += 1
                i += 2
                continue
            if s[i : i + 2] == "}}":
                depth -= 1
                if depth == 0:
                    inner_end = i
                    break
                i += 2
                continue
            i += 1
        raw_inner = s[inner_start:inner_end]
        return clean_inline_wiki(raw_inner)
    return clean_inline_wiki(s)


def detect_direction(text: str) -> str:
    """文章先頭付近または本文から主な流下方位を抽出する。"""
    head = text[:16]
    for d in DIR_ORDER:
        if d in head:
            return d
    for d in DIR_ORDER:
        if d in text:
            return d
    return ""


def detect_actions(jing: str) -> list[str]:
    """經文の動作種別リストを返す。"""
    actions: list[str] = []
    if re.search(r"出(?:于|自|[^，。]{1,12}(?:山|谷|澤|嶺))", jing):
        actions.append("source")
    if re.search(r"(?:從|自).{1,8}來注之|與.{1,6}合", jing):
        actions.append("confluence")
    if re.search(r"(?:渠|河|水|溝)出焉", jing):
        actions.append("distributary")
    if re.search(r"入(?:于|於)(?:河|洛|海|濟|江|淮|渭)|注(?:于|於)?(?:蒲昌海|渤海|海)", jing):
        actions.append("mouth")
    if re.search(r"(?:過|至|出散關)", jing):
        actions.append("pass")
    if not actions:
        actions.append("desc")
    return actions


def extract_tributary_events(jing: str) -> list[dict[str, str]]:
    """經文から支流の合流（inflow）・分流（outflow）イベントを抽出する。"""
    events: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()

    # 合流: ○○水從△△來注之 / ○○水注之
    for m in re.finditer(r"([\u4e00-\u9fff]{1,3}(?:水|渠|河))從([\u4e00-\u9fff]{1,4}?)來(?:流)?注之", jing):
        name, d = m.group(1), m.group(2)
        key = (name, "inflow")
        if key not in seen:
            seen.add(key)
            events.append({"name": name, "kind": "inflow", "direction": d})

    for m in re.finditer(r"與([\u4e00-\u9fff]{1,4}(?:水|渠|河))合", jing):
        name = m.group(1)
        key = (name, "inflow")
        if key not in seen:
            seen.add(key)
            events.append({"name": name, "kind": "inflow", "direction": ""})

    # 分流: ○○渠出焉 / ○○河出焉
    for m in re.finditer(r"([\u4e00-\u9fff]{1,4}(?:渠|河|水|溝))出焉", jing):
        name = m.group(1)
        key = (name, "outflow")
        if key not in seen:
            seen.add(key)
            events.append({"name": name, "kind": "outflow", "direction": ""})

    return events


def extract_jing_places(jing: str) -> list[str]:
    """經文から通過郡・縣・山・關・邑を抽出する。"""
    places: list[str] = []
    patterns = [
        r"(?:過|至|出)([\u4e00-\u9fff]{1,8}?(?:縣|郡|邑|山|關|間|界|口|墟))",
        r"([\u4e00-\u9fff]{2,6}?(?:縣|郡|山|海|嶺|邑))",
    ]
    noise = {"其東北", "其東南", "海外", "南山", "北山", "北界", "東北", "西北"}
    for pat in patterns:
        for m in re.finditer(pat, jing):
            cand = m.group(1).lstrip("于於在從自及與至過又")
            if len(cand) >= 2 and cand not in noise and cand not in places:
                places.append(cand)
    return places[:6]


def clean_entity_prefix(name: str) -> str:
    """正規表現で拾った候補名の先頭ノイズ動詞・接続詞・方位語を削る。"""
    s = name
    # 文中の動作・介詞・接続詞で切れた場合、その後ろだけを取る
    parts = re.split(
        r"(?:謂之|名之為|名之爲|更名曰|更名為|更名爲|名曰|所謂|世謂|俗謂|"
        r"東北逕|西北逕|東南逕|西南逕|東北流|西北流|東南流|西南流|"
        r"東北過|西北過|東南過|西南過|東北入|西北入|東南入|西南入|"
        r"東北至|西北至|東南至|西南至|東北出|西北出|東南出|西南出|"
        r"東北去|西北去|東南去|西南去|左合|右合|左逕|右逕|左會|右會|"
        r"東逕|西逕|南逕|北逕|東流|西流|南流|北流|東合|西合|南合|北合|"
        r"東過|西過|南過|北過|東至|西至|南至|北至|東入|西入|南入|北入|"
        r"東出|西出|南出|北出|東對|西對|南對|北對|東有|西有|南有|北有|"
        r"上有|下有|前有|後有|中有|側有|竝有|並有|又有|復有|別有|"
        r"出|入|注|逕|歷|過|合|會|得|對|臨|登|至|去|達|取|封|破|擊|追|投|渡|涉|導|通|決|疏|遏|壅|"
        r"于|於|在|自|從|與|及|並|竝|亦|即|疑|可|曰|為|爲|有|無|是|此|其|彼|又|而|則|蓋|乃|遂|因)",
        s,
    )
    if parts:
        s = parts[-1]
    # 残る先頭の助詞・方位1文字（ただし「東阿」「北海」「西河」「南陽」等は保護）
    s = re.sub(r"^(?:之|其|故|舊|古|今|凡|亦|皆|或|猶|獨|各|乃|若|則|漢|魏|晉|秦|齊|楚|燕|趙|韓|周)", "", s)
    return s.strip()


def extract_zhu_ner(zhu: str, current_river: str) -> dict[str, list[str]]:
    """酈道元注テキストから支流・故城・山岳・関津・祠廟陵墓・引用典籍・距離を抽出。"""
    if not zhu:
        return {
            "tributaries": [],
            "cities": [],
            "mountains": [],
            "passes": [],
            "shrines": [],
            "citations": [],
            "distances": [],
        }

    # 引用典籍 《...》 を先に抽出
    citations_raw = re.findall(r"《([^》]{1,22})》", zhu)
    citations: list[str] = []
    for c in citations_raw:
        base_book = re.split(r"[‧・·\s]", c.strip())[0]
        base_book = BOOK_NORM.get(base_book, base_book)
        if base_book and base_book not in citations:
            citations.append(base_book)

    # 距離表現
    distances = [
        f"{m.group(1)}{m.group(2)}"
        for m in re.finditer(r"(東北|東南|西北|西南|東|西|南|北)(?:去|至|逕|行)?([一二三四五六七八九十百千萬餘]+里)", zhu)
    ][:8]

    # 典籍名やノイズを除去した本文を NER 対象とする
    ner_text = re.sub(r"《[^》]{1,22}》", "。", zhu)
    # 漢語の文末助詞・接続語等で文節分割してからマッチさせる
    clauses = re.split(r"[，。；：！？、\n]", ner_text)

    bad_sub = ("水之", "山之", "城之", "縣之", "國之", "山海", "避水", "疑即", "謂之", "二碑", "一碑", "石碑", "石門", "海經", "開山", "河圖")
    bad_exact_extra = {
        "于河", "於河", "入河", "注河", "渡河", "過河", "臨河", "負河", "夾河", "據河", "背河",
        "北有山", "南有山", "東有山", "西有山", "中有山", "上山", "下山", "縣北", "縣南",
        "王莽之", "之封邑", "封邑", "故邑", "別邑", "下邑", "故郡", "故關", "故城", "舊縣",
        "門東", "東去", "西去", "南去", "北去", "縣東", "縣西", "岸上", "山上", "山下",
        "孟津河", "漢水", "洛水枝津", "河水枝津", "渠水", "溪水", "澗水", "谷水", "川水",
        "之水", "之山", "之城", "之津", "之關", "之亭", "之塢", "之廟", "之祠", "之墓", "之碑",
    }

    def _collect(pattern: str, stop: set[str], max_items: int, min_len: int = 2, max_len: int = 6) -> list[str]:
        found: list[str] = []
        seen: set[str] = set()
        for clause in clauses:
            if not clause:
                continue
            for m in re.finditer(pattern, clause):
                raw_cand = m.group(1) if m.lastindex else m.group(0)
                name = clean_entity_prefix(raw_cand)
                if not name or len(name) < min_len or len(name) > max_len:
                    continue
                if name == current_river or name in stop or name in bad_exact_extra:
                    continue
                if any(b in name for b in bad_sub):
                    continue
                if re.match(r"^[一二三四五六七八九十百千萬兩雙眾衆諸]|^[東南西北上下左右中]有|^(?:此|其|是|彼|非|無|不|可|難|易|多|少|長|短|高|低|深|淺|遠|近)", name):
                    continue
                if name.endswith(("不", "無", "也", "矣", "焉", "乎", "者", "所", "之")):
                    continue
                # 方位語だけの「北山」「南原」等を再度弾く
                if name in stop:
                    continue
                # 「洛水枝津」などの「枝津」は津として拾わない
                if name not in seen:
                    seen.add(name)
                    found.append(name)
                    if len(found) >= max_items:
                        return found
        return found

    # 明確な固有名パターンを優先（動詞の前や「出/逕/合/會/入/注/謂之」直後）
    tributaries = _collect(
        r"([\u4e00-\u9fff]{1,4}(?:溪水|澗水|川水|谷水|水|渠|溝|溪|澗))",
        STOP_TRIBUTARY | {current_river},
        max_items=10,
        min_len=2,
        max_len=5,
    )
    cities = _collect(
        r"([\u4e00-\u9fff]{1,4}(?:縣故城|故城|木城|關城|城|塢|亭|聚|邑))",
        STOP_CITY,
        max_items=10,
        min_len=2,
        max_len=6,
    )
    mountains = _collect(
        r"([\u4e00-\u9fff]{1,4}(?:山|嶺|峰|阜|峽|谷|坂|丘))",
        STOP_MOUNTAIN,
        max_items=8,
        min_len=2,
        max_len=5,
    )
    passes = _collect(
        r"([\u4e00-\u9fff]{1,4}(?:關|津|渡|口|橋|渚|潭|泉|澤|海|池|淵))",
        STOP_PASS,
        max_items=8,
        min_len=2,
        max_len=5,
    )
    shrines = _collect(
        r"([\u4e00-\u9fff]{1,5}(?:祠|廟|墓|陵|冢|碑|闕|臺|壇|觀))",
        STOP_SHRINE,
        max_items=6,
        min_len=2,
        max_len=6,
    )

    return {
        "tributaries": tributaries,
        "cities": cities,
        "mountains": mountains,
        "passes": passes,
        "shrines": shrines,
        "citations": citations,
        "distances": distances,
    }


def make_passage_id(vol: int, river_name: str, seq_in_river_vol: int, has_headings: bool, river_idx: int = 1) -> str:
    if has_headings and vol in (6, 15, 29) and river_name in RIVER_SHORT_ID:
        return f"v{vol:02d}_{RIVER_SHORT_ID[river_name]}_{seq_in_river_vol:02d}"
    if has_headings:
        return f"v{vol:02d}_r{river_idx:02d}_{seq_in_river_vol:02d}"
    return f"v{vol:02d}_{seq_in_river_vol:02d}"


def resolve_river_id(vol: int, river_name: str, river_idx: int) -> str:
    if (vol, river_name) in RIVER_VOL_ID_MAP:
        return RIVER_VOL_ID_MAP[(vol, river_name)]
    if river_name in RIVER_ID_MAP:
        return RIVER_ID_MAP[river_name]
    return f"r_v{vol:02d}_{river_idx:02d}"


def parse_volume(vol_num: int, path: Path) -> dict:
    raw = path.read_text(encoding="utf-8")
    header, body = extract_header_info(raw)
    default_section = header.get("section", "").strip()
    section_rivers = [s.strip() for s in re.split(r"[\s　]+", default_section) if s.strip()]
    current_river = section_rivers[0] if section_rivers else f"卷{vol_num}未知水"

    has_headings = bool(re.search(r"(?m)^==\s*[^=\n]+\s*==\s*$", body))
    passages: list[dict] = []
    river_seq: dict[str, int] = {}
    river_order_idx: dict[str, int] = {}

    def _get_ridx(rname: str) -> int:
        if rname not in river_order_idx:
            river_order_idx[rname] = len(river_order_idx) + 1
        return river_order_idx[rname]

    lines = body.splitlines()
    current_passage: dict | None = None

    for raw_ln in lines:
        ln = raw_ln.strip()
        if not ln:
            continue
        if ln.startswith("{{footer") or ln.startswith("{{PD-") or ln.startswith("{{pd-"):
            continue
        if re.match(r"^__[A-Z]+__$", ln):
            continue
        mh = re.match(r"^==+\s*([^=]+?)\s*==+$", ln)
        if mh:
            heading_name = clean_inline_wiki(mh.group(1)).strip()
            if heading_name:
                current_river = heading_name
                _get_ridx(current_river)
                current_passage = None
            continue
        if ln.startswith(":{{*|"):
            note_text = unwrap_note_line(ln)
            if current_passage is None:
                ridx = _get_ridx(current_river)
                river_seq[current_river] = river_seq.get(current_river, 0) + 1
                pid = make_passage_id(vol_num, current_river, river_seq[current_river], has_headings, ridx)
                current_passage = {
                    "id": pid,
                    "vol": vol_num,
                    "river_name": current_river,
                    "river_id": resolve_river_id(vol_num, current_river, ridx),
                    "is_point_collection": (vol_num, current_river) in POINT_COLLECTION_SECTIONS,
                    "seq_in_vol_river": river_seq[current_river],
                    "jing": "",
                    "zhu": note_text,
                }
                passages.append(current_passage)
            else:
                if current_passage["zhu"]:
                    current_passage["zhu"] += "\n" + note_text
                else:
                    current_passage["zhu"] = note_text
            continue
        jing_text = clean_inline_wiki(ln)
        if not jing_text:
            continue
        ridx = _get_ridx(current_river)
        river_seq[current_river] = river_seq.get(current_river, 0) + 1
        pid = make_passage_id(vol_num, current_river, river_seq[current_river], has_headings, ridx)
        current_passage = {
            "id": pid,
            "vol": vol_num,
            "river_name": current_river,
            "river_id": resolve_river_id(vol_num, current_river, ridx),
            "is_point_collection": (vol_num, current_river) in POINT_COLLECTION_SECTIONS,
            "seq_in_vol_river": river_seq[current_river],
            "jing": jing_text,
            "zhu": "",
        }
        passages.append(current_passage)

    # NER & 構造解析を各 passage に付与
    vol_citations: Counter[str] = Counter()
    for p in passages:
        p["direction"] = detect_direction(p["jing"])
        p["actions"] = detect_actions(p["jing"])
        p["jing_places"] = extract_jing_places(p["jing"])
        p["tributary_events"] = extract_tributary_events(p["jing"])
        p["ner"] = extract_zhu_ner(p["zhu"], p["river_name"])
        for cit in p["ner"]["citations"]:
            vol_citations[cit] += 1

    return {
        "vol": vol_num,
        "title": header.get("title", f"水經注卷{vol_num}"),
        "section": default_section,
        "times": header.get("times", "北魏"),
        "has_headings": has_headings,
        "passage_count": len(passages),
        "rivers": list(dict.fromkeys(p["river_name"] for p in passages)),
        "top_citations": [{"name": k, "count": v} for k, v in vol_citations.most_common(15)],
        "passages": passages,
    }


def parse_preface(path: Path) -> dict:
    if not path.exists():
        return {"title": "水經注原序", "author": "酈道元", "text": ""}
    raw = path.read_text(encoding="utf-8")
    header, body = extract_header_info(raw)
    clean_lines = []
    for ln in body.splitlines():
        s = ln.strip()
        if not s or s.startswith("{{PD-") or s.startswith("{{footer"):
            continue
        clean_lines.append(clean_inline_wiki(s))
    return {
        "title": header.get("title", "水經注原序"),
        "author": header.get("author", "酈道元"),
        "text": "\n".join(clean_lines),
    }


def main() -> int:
    preface = parse_preface(RAW_DIR / "原序.txt")
    vol_files = sorted(RAW_DIR.glob("卷*.txt"))
    if not vol_files:
        print("[ERR] No volume files found in 原文/. Run 01_fetch_texts.py first.")
        return 1

    volumes: list[dict] = []
    all_passages_count = 0
    river_counts: Counter[str] = Counter()
    total_ner = Counter()

    for vf in vol_files:
        m = re.search(r"卷(\d+)\.txt$", vf.name)
        if not m:
            continue
        vol_num = int(m.group(1))
        vdata = parse_volume(vol_num, vf)
        volumes.append(vdata)
        all_passages_count += vdata["passage_count"]
        for p in vdata["passages"]:
            river_counts[p["river_name"]] += 1
            for cat in ("tributaries", "cities", "mountains", "passes", "shrines", "citations"):
                total_ner[cat] += len(p["ner"][cat])
        print(
            f"  卷{vol_num:02d} ({vdata['section']}): "
            f"{vdata['passage_count']} passages | rivers={vdata['rivers']}"
        )

    out = {
        "meta": {
            "source": "Chinese Wikisource (水經注)",
            "volume_count": len(volumes),
            "passage_count": all_passages_count,
            "rivers": dict(river_counts),
            "ner_totals": dict(total_ner),
        },
        "preface": preface,
        "volumes": volumes,
    }
    out_path = DATA_DIR / "parsed_volumes.json"
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\nSaved: {out_path}")
    print(f"Total passages: {all_passages_count}")
    print(f"Rivers: {dict(river_counts)}")
    print(f"NER totals: {dict(total_ner)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
