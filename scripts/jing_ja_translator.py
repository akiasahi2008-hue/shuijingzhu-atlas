#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
『水經』本文（經文）の定型構文を自然な現代日本語に翻訳する純Pythonトランスレータ。
既存の shuijingzhu_ja_guide.json に手作業訳がある条はそちらを最優先し、
未訳条（新規21巻・約478条）に本トランスレータを適用して全40巻100%和訳カバーを実現する。
"""
from __future__ import annotations

import re

DIR_JA = {
    "東北": "東北",
    "東南": "東南",
    "西北": "西北",
    "西南": "西南",
    "東": "東",
    "西": "西",
    "南": "南",
    "北": "北",
}

CLAUSE_PREFIX = [
    (r"^又屈從(.+?)([東南西北]{1,2})流", r"さらに\1で折れ曲がって\2へ流れ"),
    (r"^屈從(.+?)([東南西北]{1,2})流", r"\1で折れ曲がって\2へ流れ"),
    (r"^屈([東南西北]{1,2})過(.+)", r"折れ曲がって\1へ進み、\2を通過し"),
    (r"^又([東南西北]{1,2})過(.+)", r"さらに\1へ進んで\2を通過し"),
    (r"^([東南西北]{1,2})過(.+)", r"\1へ進んで\2を通過し"),
    (r"^又([東南西北]{1,2})至(.+)", r"さらに\1へ進んで\2に至り"),
    (r"^([東南西北]{1,2})至(.+)", r"\1へ進んで\2に至り"),
    (r"^又([東南西北]{1,2})出(.+)", r"さらに\1へ進んで\2に出て"),
    (r"^([東南西北]{1,2})出(.+)", r"\1へ進んで\2に出て"),
    (r"^又([東南西北]{1,2})入[于於](.+)", r"さらに\1へ流れて\2に入る"),
    (r"^([東南西北]{1,2})入[于於](.+)", r"\1へ流れて\2に入る"),
    (r"^又([東南西北]{1,2})流", r"さらに\1へ流れ"),
    (r"^([東南西北]{1,2})流", r"\1へ流れ"),
    (r"^入[于於](.+)", r"\1に入る"),
    (r"^注[于於](.+)", r"\1に注ぎ込む"),
    (r"^又([東南西北]{1,2})$", r"さらに\1へ進み"),
    (r"^過(.+)", r"\1を通過し"),
    (r"^至(.+)", r"\1に至り"),
]


def _translate_clause(cl: str, river_name: str, is_first: bool) -> str:
    s = cl.strip().rstrip("，,。；;：:")
    if not s:
        return ""

    # 巻40 禹貢「〇〇在〇〇郡〇〇縣〇〇」
    m_yg = re.match(r"^([^，。]+?)在([^，。]+?)(?:，|$)", s)
    if m_yg and not s.startswith(("又", "東", "西", "南", "北")):
        subj, loc = m_yg.group(1), m_yg.group(2)
        subj = subj.replace("爲中嶽", "は中岳であり").replace("爲東嶽", "は東岳であり").replace("爲南嶽", "は南岳であり").replace("爲西嶽", "は西岳であり").replace("爲北嶽", "は北岳であり")
        return f"{subj}は{loc}に位置する"

    # 「〇〇水出△△」
    m_src = re.match(r"^([\u3400-\u9fff]{1,6}?)出(?:于|自)?(.+)$", s)
    if m_src and is_first:
        w, loc = m_src.group(1), m_src.group(2)
        if w in (river_name, "大江", "河", "江", "淮", "濟"):
            return f"{w}は{loc}から湧き出し"
        return f"{w}は{loc}から湧き出し"

    # 「出〇〇」
    m_src2 = re.match(r"^出(?:于|自)?(.+)$", s)
    if m_src2:
        return f"（{river_name}は）{m_src2.group(1)}から湧き出し"

    # 「〇〇從△△來（流）注之」
    m_in = re.match(r"^(.+?)從(.+?)來(?:流)?注之$", s)
    if m_in:
        return f"ここで{m_in.group(1)}が{m_in.group(2)}から流れてきて合流する"

    m_in2 = re.match(r"^(.+?)從(.+?)([東南西北]{1,2})流?注之$", s)
    if m_in2:
        return f"ここで{m_in2.group(1)}が{m_in2.group(2)}から{m_in2.group(3)}に流れてきて合流する"

    m_in3 = re.match(r"^(.+?)(?:入|注)焉$", s)
    if m_in3:
        return f"ここで{m_in3.group(1)}が合流する"

    m_out = re.match(r"^(.+?)出焉$", s)
    if m_out:
        return f"ここで{m_out.group(1)}が分岐する"

    # 合流「與〇〇合」
    m_join = re.match(r"^([東南西北]{1,2})?與(.+?)合$", s)
    if m_join:
        d = f"{m_join.group(1)}で" if m_join.group(1) else ""
        return f"{d}{m_join.group(2)}と合流する"

    # 分流「分爲二」
    if s in ("分爲二", "分為二"):
        return "ここで二流に分かれる"
    if s.startswith("其一水"):
        return s.replace("其一水", "その一方の流れは").replace("東南流", "東南へ流れ").replace("東北流", "東北へ流れ").replace("西南流", "西南へ流れ").replace("西北流", "西北へ流れ").replace("東流", "東へ流れ").replace("西流", "西へ流れ").replace("南流", "南へ流れ").replace("北流", "北へ流れ")

    # 定番の方位＋通過パターン
    for pat, repl in CLAUSE_PREFIX:
        if re.match(pat, s):
            out = re.sub(pat, repl, s)
            # 細かい漢語表現の置き換え
            out = out.replace("縣故城", "県故城").replace("其縣", "同県")
            out = out.replace("之南", "の南").replace("之北", "の北").replace("之東", "の東").replace("之西", "の西")
            out = out.replace("入于", "に入る（").replace("入於", "に入る（")
            if "に入る（" in out and "）" not in out:
                out += "）"
            return out

    # 「〇〇入于△△」
    m_mouth = re.match(r"^(.+?)入[于於](.+)$", s)
    if m_mouth:
        return f"{m_mouth.group(1)}は{m_mouth.group(2)}に入る"

    # 「又東，〇〇」
    m_donly = re.match(r"^又?([東南西北]{1,2})$", s)
    if m_donly:
        return f"さらに{m_donly.group(1)}へ進み"

    return s.replace("其縣", "同県").replace("爲", "となり").replace("入于", "に入り").replace("入於", "に入り")


def translate_jing_auto(jing: str, river_name: str, is_point_collection: bool = False) -> str:
    """經文文字列を自然な現代日本語（読解ガイド調）に変換する。"""
    if not jing or not jing.strip():
        return ""
    text = jing.strip()
    if is_point_collection:
        if river_name == "日南":
            if "右二十水" in text:
                return "以上の二十水は、長江以南から日南郡に至る諸河川である。"
            name = text.rstrip("，,。")
            return f"{name}水（巻40『江以南至日南郡二十水』に列挙された独立河川の一つ）。"
        # 禹貢山水澤地所在の簡潔解説
        cleaned = (
            text.replace("爲中嶽，", "は中岳であり、")
            .replace("爲東嶽，", "は東岳であり、")
            .replace("爲南嶽，", "は南岳であり、")
            .replace("爲西嶽，", "は西岳であり、")
            .replace("爲北嶽，", "は北岳であり、")
            .replace("在", "は")
            .rstrip("，,。")
        )
        if "に位置する" not in cleaned and "は" in cleaned:
            cleaned += "に位置する。"
        return cleaned

    clauses = [c for c in re.split(r"[，。；]", text) if c.strip()]
    parts = [_translate_clause(c, river_name, i == 0) for i, c in enumerate(clauses)]
    joined = "、".join(p for p in parts if p)
    # 末尾の接続を自然に整える
    joined = re.sub(r"(?:通過し|至り|出て|湧き出し|進み|流れ)$", lambda m: {
        "通過し": "通過する",
        "至り": "至る",
        "出て": "出る",
        "湧き出し": "湧き出す",
        "進み": "進む",
        "流れ": "流れる",
    }.get(m.group(0), m.group(0)), joined)
    if not joined.endswith(("。", "）")):
        joined += "。"
    return joined
