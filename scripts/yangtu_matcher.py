#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ローカル注文スポット（zhu_landmarks）を東洋文庫『水経注図』本図の地名座標へ割り当てるマッチャー。

方針:
  - 名前の一致度を段階化（完全一致 → 図側の注記・接尾辞の除去 → 之/縣接頭の正規化）。
  - 候補の曖昧性は「同一巻」「同一水系（図の水名）」の地域一致と、経文ノード位置への近さで解消。
  - 精度優先: 地域一致・距離・曖昧性のゲートを満たさない候補は採用せず、従来の補間に残す。
"""
from __future__ import annotations

import collections
import math
import re

from yangtu_geo import haversine_km


def seg_dist_km(lon: float, lat: float, a, b) -> float:
    """点(lon,lat)から線分a-b（経緯度）までの概算km距離。"""
    kx = math.cos(math.radians((lat + a[1]) / 2)) * 111.32
    ky = 110.57
    x = (lon - a[0]) * kx
    y = (lat - a[1]) * ky
    dx = (b[0] - a[0]) * kx
    dy = (b[1] - a[1]) * ky
    l2 = dx * dx + dy * dy
    t = 0.0 if l2 == 0 else max(0.0, min(1.0, (x * dx + y * dy) / l2))
    return math.hypot(x - t * dx, y - t * dy)


# 異体字・旧字のゆれ（簡体字変換は charT2S で別途行う）
VARIANTS = {"爲": "為", "戸": "戶", "户": "戶", "峯": "峰", "谿": "溪", "眞": "真", "德": "徳", "卽": "即", "敍": "叙", "歲": "歳",
            "寍": "寧", "壄": "野", "黙": "默", "攷": "考", "枼": "葉"}

# 固有名詞でない語（これらは地名照合の対象外）
GEN = {
    "陂水", "枝津", "枝水", "枝渠", "枝瀆", "枝溝", "枝湖", "枝陂", "枝浦", "枝洲", "枝流", "湖水", "山水",
    "斯水", "斯城", "斯阜", "立祠", "立廟", "立碑", "側城", "側水", "溝水", "池水", "溪澗", "澤渚", "淵潭",
    "春夏水", "引水", "以水", "言水", "所渠", "故城", "所築城", "水口", "別水", "別瀆", "別津", "別流",
    "故瀆", "故渠", "故道", "故溝", "故津", "故湖", "故陂", "故山", "古山", "舊山", "故水", "故邑", "故縣",
    "南山", "北山", "東山", "西山", "中山", "大山", "小山", "北水", "東水", "西水", "南水", "中水",
    "山南", "山北", "山東", "山西", "水南", "水北", "水東", "水西", "城南", "城北", "城東", "城西",
    "南口", "北口", "東口", "西口", "石室", "石橋", "平地", "大冢", "水側", "水際", "水次", "水曲", "水陽", "水陰",
    "南岸", "北岸", "東岸", "西岸", "津口", "河口", "湖口", "岸", "邑", "縣", "郡", "故縣", "舊城", "古城", "城壁",
    "山陽", "山陰", "洞口", "谷口", "溪口", "浦口", "洲上", "洲下", "岸上", "山下", "水上", "水中", "水濱", "水涯",
    "南岡", "北岡", "東岡", "西岡", "南嶺", "北嶺", "東嶺", "西嶺", "南原", "北原", "東原", "西原", "石山", "土山",
    "沙洲", "小洲", "大洲", "山", "水", "城", "江", "河", "湖", "海", "口", "津", "亭", "臺", "台", "祠", "廟", "陵",
    "墓", "關", "泉", "池", "澤", "陂", "溝", "渠", "瀆", "橋", "門", "鄉", "里", "聚", "墟", "塢", "壘", "碑", "壇",
    "冢", "丘", "洲", "渚", "浦", "溪", "谷", "嶺", "峰", "原", "岡", "巖", "石", "沙", "道", "路", "源", "洞", "宮",
    "寺", "觀", "社", "井", "市", "戍", "鎮", "壁", "坂", "坡", "嶼", "島", "磯", "灘", "濱", "涯", "北渚", "南渚",
    "東渚", "西渚", "北津", "南津", "東津", "西津", "水口", "浦口", "洲頭", "洲尾", "江口", "河口", "湖口", "淮口",
    "濟口", "泗口", "汴口", "洛口", "渭口", "汭口", "谷水", "溪水", "川水", "泉水", "山水",
}
# 方角＋汎用地形語の複合語（例: 南山・北渚・東陂）も固有地名とみなさない
_DIR = "東西南北中上下大小"
_GEN_TAIL = ("山", "水", "城", "口", "津", "亭", "臺", "台", "祠", "廟", "陵", "墓", "關", "泉", "池", "湖", "陂", "澤", "潭",
             "淵", "溝", "渠", "瀆", "橋", "門", "鄉", "里", "聚", "墟", "塢", "壘", "碑", "壇", "冢", "丘", "洲", "渚",
             "浦", "溪", "谷", "嶺", "峰", "原", "岡", "巖", "洞", "宮", "寺", "觀", "社", "井", "市", "戍", "鎮", "壁",
             "坂", "坡", "嶼", "島", "岸", "側", "際", "次", "涯", "濱", "陰", "陽", "曲", "隅")

LOCAL_PREFIXES = ["一名曰", "一名", "本名", "又名", "亦名", "亦曰", "或曰", "所謂", "世謂之", "俗謂之", "謂之", "王莽之",
                  "莽之", "莽曰", "即", "故", "古", "治", "築", "立", "置", "據", "造", "作", "爲", "為", "謂", "曰", "名",
                  "號", "稱", "又", "復", "亦", "其", "此", "斯", "是", "漢", "晉", "魏", "今", "昔"]
LOCAL_PREFIXES.sort(key=len, reverse=True)
FIG_PREFIXES = ["一名曰", "一名", "本名", "又名", "亦名", "亦曰", "或曰", "所謂", "世謂之", "俗謂之", "謂之", "王莽之",
                "莽之", "莽曰", "即", "故", "古", "今", "漢", "晉", "魏", "又", "亦", "曰", "名"]
FIG_PREFIXES.sort(key=len, reverse=True)

SUFFIXES = [
    "縣故城", "郡故城", "邑故城", "故城", "古城", "舊城", "故邑", "故關", "故津", "故亭", "故臺", "故祠", "故廟", "故陵",
    "故墓", "故冢", "故塚", "故聚", "故塢", "故壘", "故戍", "故鎮", "故碑", "故縣", "舊縣", "古縣", "水口", "津口", "湖口",
    "河口", "浦口", "谷口", "洞口", "溪口", "山口", "江口", "州治", "郡治", "縣治", "故治", "舊治",
    "城", "縣", "郡", "邑", "亭", "臺", "台", "祠", "廟", "陵", "墓", "關", "津", "口", "浦", "洲", "渚", "水", "川", "溪",
    "谷", "山", "嶺", "峰", "泉", "池", "湖", "陂", "澤", "潭", "淵", "溝", "渠", "瀆", "橋", "門", "鄉", "里", "聚", "市",
    "戍", "鎮", "丘", "墟", "塢", "壁", "壘", "碑", "壇", "井", "洞", "宮", "寺", "觀", "社", "冢", "原", "岡", "巖", "坡",
    "坂", "道", "源", "州", "軍", "衛", "所", "驛", "鋪", "障", "塞", "圍", "寨", "堡", "屯", "庄", "村", "店", "樑", "堰",
    "埭", "堤", "隄", "塘", "塘", "磯", "灘", "汀", "嶼", "島", "麓", "頂", "崖", "崕", "峽", "窟", "穴", "林", "園", "苑",
    "圃", "場", "榭", "閣", "樓", "館", "堂", "廬", "庵", "院", "塔", "坊", "闕", "柱", "碣",
]
SUFFIXES.sort(key=len, reverse=True)


def strip_paren(s: str) -> str:
    return re.sub(r"[（(].*?[）)]", "", s)


class YangtuMatcher:
    # チューニング用パラメータ
    P = dict(
        seg_scale_anchor=55.0,      # 距離ペナルティのkmスケール（アンカー済みノード）
        seg_scale_interp=90.0,      # 同上（補間ノード・位置精度が低い）
        vol_pen=0.9,                # 同一巻でない場合のペナルティ
        water_pen=(0.0, 0.2, 0.95), # 水系一致: 0=完全一致, 1=部分一致, 2=不一致
        ink_pen=0.4,                # 朱（後世の追加）へのペナルティ
        tier_pen=(0.0, 0.25, 0.55, 1.0, 1.6, 2.3, 3.0),
        dup_km=25.0,                # これ以内の候補は同一地点の重複とみなす
    )

    def __init__(self, records: list[dict], t2s: dict[str, str]):
        self.t2s = t2s
        self.FIG: list[dict] = []
        self.bylabel: dict[str, list[int]] = collections.defaultdict(list)
        self.by_token: dict[str, list[tuple[int, int]]] = collections.defaultdict(list)
        for rec in records:
            label_vols = rec.get("vols") or set()
            waters = rec.get("waters") or []
            if isinstance(rec.get("waters"), str):
                waters = [w for w in rec["waters"].split("/") if w]
            f = {
                "id": rec.get("id") or rec.get("objectID", ""),
                "label": rec["label"],
                "ink": rec.get("ink", ""),
                "cat": rec.get("cat", ""),
                "vols": set(label_vols),
                "waters": [re.sub(r"\d+$", "", w) for w in waters if w],
                "lon": float(rec["lon"]),
                "lat": float(rec["lat"]),
            }
            self.FIG.append(f)
            self.bylabel[f["label"]].append(len(self.FIG) - 1)
            for tok, lvl in self._tokens(rec["label"], "figure").items():
                self.by_token[tok].append((len(self.FIG) - 1, lvl))

    # ---------- 正規化 ----------
    def _n(self, s: str) -> str:
        s = re.sub(r"\s+", "", s)
        s = "".join(VARIANTS.get(c, c) for c in s)
        return "".join(self.t2s.get(c, c) for c in s)

    @staticmethod
    def _generic(tok: str) -> bool:
        if len(tok) < 2 or tok in GEN:
            return True
        if len(tok) == 2 and tok[0] in _DIR and tok[1] in _GEN_TAIL:
            return True
        for p in ("故", "古", "舊", "其", "此", "斯", "彼", "是", "又", "亦"):
            if tok.startswith(p) and len(tok) - len(p) >= 1 and (tok[len(p):] in GEN or (len(tok) - len(p) == 1 and tok[len(p):] in _GEN_TAIL)):
                return True
        return False

    def _tokens(self, name: str, side: str) -> dict[str, int]:
        """名前から照合用トークンと編集レベル（0=無編集）を返す。"""
        res: dict[str, int] = {}
        t0 = self._n(strip_paren(name))
        if not t0 or len(t0) > 16 or self._generic(t0):
            return res
        prefixes = LOCAL_PREFIXES if side == "local" else FIG_PREFIXES
        queue = [(t0, 0, 0, 0)]  # token, level, n_prefix, n_suffix
        seen = set()
        while queue:
            t, lvl, np, ns = queue.pop(0)
            if (t, lvl) in seen or lvl > 3:
                continue
            seen.add((t, lvl))
            if not self._generic(t) and len(t) >= 2:
                if t not in res or lvl < res[t]:
                    res[t] = lvl
            if lvl >= 3:
                continue
            # 注記・動詞などの接頭辞を除去（最大2回）
            if np < 2:
                for p in prefixes:
                    if t.startswith(p) and len(t) - len(p) >= 2:
                        queue.append((t[len(p):], lvl + 1, np + 1, ns))
                        break
                # 郡・縣などの行政接頭（例: 南郡江陵 → 江陵）
                m = re.match(r"^[\u4e00-\u9fff]{1,3}[郡縣]", t)
                if m and len(t) - m.end() >= 2:
                    queue.append((t[m.end():], lvl + 1, np + 1, ns))
                # 大小の接頭（例: 小泰山 → 泰山）
                if len(t) >= 3 and t[0] in "大小":
                    queue.append((t[1:], lvl + 1, np + 1, ns))
            # 施設・地形の接尾辞を除去（最大2回）
            if ns < 2:
                for s in SUFFIXES:
                    if t.endswith(s) and len(t) - len(s) >= 2:
                        queue.append((t[:-len(s)], lvl + 1, np, ns + 1))
                        break
            # 「之」の除去（A之B → AB / B）
            if "之" in t:
                parts = t.split("之")
                joined = "".join(parts)
                if joined != t and len(joined) >= 2:
                    queue.append((joined, lvl + 1, np, ns))
                tail = parts[-1]
                if len(tail) >= 2 and tail != t:
                    queue.append((tail, lvl + 1, np, ns))
        return res

    @staticmethod
    def _water_match(rname: str, fwaters: list[str]) -> int:
        r = re.sub(r"\d+$", "", strip_paren(rname).replace(" ", ""))
        if not r or not fwaters:
            return 2
        for w in fwaters:
            if w == r:
                return 0
        for w in fwaters:
            if len(w) >= 2 and len(r) >= 2 and (w in r or r in w):
                return 1
        return 2

    # 地物種別クラス: T=地形, W=水系, A=行政区画, S=施設・集落
    _FCLASS = {}
    for _c in "山嶺峰谷原岡巖坡坂崖崕峽洞窟麓頂石":
        _FCLASS[_c] = "T"
    for _c in "水川溪瀆渠溝河江津浦源池湖陂澤潭淵泉口灣汀渚洲堰塘堤隄埭":
        _FCLASS[_c] = "W"
    for _c in "州郡縣城邑亭鄉里聚市戍鎮村莊寨堡屯驛軍衛所":
        _FCLASS[_c] = "A"
    for _c in "關宮寺觀社祠廟陵墓冢臺台樓閣堂館門碑壇井園苑場坊闕橋壁壘墟塢丘":
        _FCLASS[_c] = "S"
    _FTYPE = {c: "山" for c, k in _FCLASS.items() if k == "T"}
    _FTYPE.update({c: "水" for c, k in _FCLASS.items() if k == "W"})
    _FTYPE.update({c: "聚" for c, k in _FCLASS.items() if k in ("A", "S")})
    _GEN_SUFFIX = {c for c in _FCLASS} | {
        "之水", "水口", "川水", "溪水", "泉水", "津口", "湖口", "河口", "谷口", "溪口", "山口", "洞口", "江口", "浦口",
        "亭城", "故城", "古城", "舊城", "故邑", "故關", "故亭", "故臺", "故祠", "故廟", "故陵", "故墓", "故冢", "故聚",
        "故塢", "故壘", "故戍", "故鎮", "故碑", "故縣", "舊縣", "古縣", "州治", "郡治", "縣治", "故治", "舊治",
        "場", "坊", "驛", "鎮", "村", "莊", "寨", "屯", "軍", "衛", "州", "壩", "庫", "倉", "亭城",
    }
    _ANNOT = re.compile(r"^(?:一名曰?|本名|又名|亦名|亦曰|或曰|所謂|世謂之|俗謂之|謂之|王莽之|莽之|莽曰|即|故|古|今|名|曰)+")
    _CAT_CLASS = {"山岳": "T", "支流": "W", "故城": "A", "祠廟・陵墓": "S"}
    _FIGCAT_CLASS = {"行政": "A"}

    def _feature(self, name: str, cat: str = "", is_fig: bool = False) -> tuple[str, str, str]:
        """(注記を除いた正規化名, 末尾の種別クラス, 実効クラス) を返す。図側の cat は行政のみ手掛かりにする。"""
        t = self._ANNOT.sub("", self._n(strip_paren(name)))
        tail = self._FCLASS.get(t[-1], "") if t else ""
        if tail:
            eff = tail
        elif is_fig:
            eff = self._FIGCAT_CLASS.get(cat, "")
        else:
            eff = self._CAT_CLASS.get(cat, "")
        return t, tail, eff

    def _type_conflict(self, local_name: str, local_cat: str, fig_label: str, fig_cat: str) -> str:
        """地物種別の矛盾を判定する。""=矛盾なし, "soft"=名の幹は同じだが地物種別が異なる, "hard"=不一致。"""
        lb, lt, le = self._feature(local_name, local_cat)
        fb, ft, fe = self._feature(fig_label, fig_cat, is_fig=True)
        if not le or not fe or le == fe:
            return ""
        # 短い名が長い名の接頭辞で、長い側が「（之）＋汎用地物語」を足しただけなら同一地名の異表記とみなす。
        if len(lb) <= len(fb) and fb.startswith(lb):
            extra, short_eff = fb[len(lb):], le
        elif len(fb) <= len(lb) and lb.startswith(fb):
            extra, short_eff = lb[len(fb):], fe
        else:
            extra, short_eff = "", ""
        extra = re.sub(r"^之", "", extra)
        if not extra or extra not in self._GEN_SUFFIX:
            return "hard"
        ec = self._FCLASS.get(extra[-1], "")
        if not ec:
            return "hard"
        if ec in ("A", "S"):
            return ""
        if ec == short_eff or {ec, short_eff} <= {"T", "W"}:
            return ""
        if ec == "W" and short_eff == "A":
            # 湘州潭→湘州、鬱林郡潭→鬱林郡 のような行政区名＋水語は同一地点とみなす
            return ""
        # 例: 緱氏山→緱氏(山の麓の県治)、焦陵→焦陵陂(陵のそばの池)。近接していれば同一地点とみなす
        return "soft"

    @staticmethod
    def _cat_penalty(lcat: str, fcat: str) -> float:
        if lcat == "故城":
            return {"行政": 0.0, "地点": 0.15, "なし": 0.35, "地形": 0.8}.get(fcat, 0.5)
        if lcat == "山岳":
            return {"地形": 0.0, "なし": 0.25, "地点": 0.4, "行政": 0.8}.get(fcat, 0.6)
        if lcat == "支流":
            return {"地形": 0.0, "地点": 0.4, "行政": 0.45, "なし": 0.45}.get(fcat, 0.45)
        if lcat == "関津":
            return {"地点": 0.0, "地形": 0.15, "なし": 0.3, "行政": 0.4}.get(fcat, 0.4)
        if lcat == "祠廟・陵墓":
            return {"地点": 0.0, "なし": 0.2, "行政": 0.3, "地形": 0.3}.get(fcat, 0.4)
        return 0.3

    # ---------- 候補生成・採点 ----------
    def _candidates(self, name: str):
        ltoks = self._tokens(name, "local")
        if not ltoks:
            return []
        found: dict[int, tuple[int, str]] = {}
        for tok, llvl in ltoks.items():
            for fi, flvl in self.by_token.get(tok, ()):
                mlvl = llvl + flvl
                if mlvl > 5:
                    continue
                prev = found.get(fi)
                if prev is None or mlvl < prev[0]:
                    found[fi] = (mlvl, tok)
        return [(fi, v[0], v[1]) for fi, v in found.items()]

    def match(self, lm: dict, p0, p1, precision: str = "anchor", debug: bool = False):
        """lm: {name, cat, vol, river_name}。採用なら結果dict、不採用なら None（debug時は理由付き）。"""
        P = self.P
        cands = self._candidates(lm["name"])
        if not cands:
            return (None, "no_candidate") if debug else None
        anchorish = precision in ("anchor", "chgis")
        scale = P["seg_scale_anchor"] if anchorish else P["seg_scale_interp"]
        vt = f"巻{lm['vol']}"
        raw_name = re.sub(r"\s+", "", lm["name"])
        generic_local = self._generic(self._n(raw_name))
        scored = []
        for fi, mlvl, tok in cands:
            f = self.FIG[fi]
            d = seg_dist_km(f["lon"], f["lat"], p0, p1)
            d0 = haversine_km(f["lon"], f["lat"], p0[0], p0[1])
            sv = vt in f["vols"]
            wm = self._water_match(lm["river_name"], f["waters"])
            score = (P["tier_pen"][min(mlvl, len(P["tier_pen"]) - 1)] + d / scale
                     + (0.0 if sv else P["vol_pen"])
                     + P["water_pen"][wm]
                     + (P["ink_pen"] if f["ink"] != "墨" else 0.0)
                     + self._cat_penalty(lm["cat"], f["cat"]))
            scored.append(dict(fi=fi, score=score, d=d, d0=d0, sv=sv, wm=wm, mlvl=mlvl, tok=tok, prec=precision))
        scored.sort(key=lambda x: x["score"])
        best = scored[0]
        fb = self.FIG[best["fi"]]
        others = []
        for s in scored[1:]:
            fo = self.FIG[s["fi"]]
            if haversine_km(fb["lon"], fb["lat"], fo["lon"], fo["lat"]) <= P["dup_km"]:
                continue
            others.append(s)
        second = others[0] if others else None
        margin = (second["score"] - best["score"]) if second else 99.0
        d, sv, wm, mlvl = best["d"], best["sv"], best["wm"], best["mlvl"]
        fig_generic = self._generic(self._n(fb["label"]))
        strong_region = sv or wm <= 1
        both_region = sv and wm <= 1
        ok, reason = True, "ok"
        if generic_local:
            ok, reason = False, "generic_name"
        elif fig_generic and not (both_region and d <= 50):
            ok, reason = False, "generic_fig"
        elif mlvl >= 1 and (lambda tc: tc == "hard" or (tc == "soft" and d > (45 if anchorish else 55)))(
                self._type_conflict(lm["name"], lm.get("cat", ""), fb["label"], fb.get("cat", ""))):
            ok, reason = False, "type_conflict"
        elif mlvl <= 1:
            if second is None:
                gate = 150 if anchorish else 220
                if not (strong_region or d <= 80):
                    ok, reason = False, "unique_far_noregion"
                elif d > gate:
                    ok, reason = False, "unique_too_far"
            else:
                gate = 95 if anchorish else 140
                if d > gate:
                    ok, reason = False, "far"
                elif not strong_region:
                    ok, reason = False, "no_region"
                elif margin < 0.35 and not both_region:
                    ok, reason = False, "ambiguous"
        elif mlvl == 2:
            gate = 70 if anchorish else 105
            if d > gate:
                ok, reason = False, "far2"
            elif not strong_region:
                ok, reason = False, "no_region2"
            elif second is not None and margin < 0.4 and not both_region:
                ok, reason = False, "ambiguous2"
            elif lm["cat"] == "山岳" and fb["cat"] == "行政":
                ok, reason = False, "cat2"
        elif mlvl == 3:
            gate = 55 if anchorish else 85
            if d > gate:
                ok, reason = False, "far3"
            elif not both_region:
                ok, reason = False, "no_both3"
            elif second is not None and margin < 0.3:
                ok, reason = False, "ambiguous3"
        elif mlvl == 4:
            gate = 40 if anchorish else 60
            if d > gate:
                ok, reason = False, "far4"
            elif not both_region:
                ok, reason = False, "no_both4"
            elif second is not None and margin < 0.3:
                ok, reason = False, "ambiguous4"
        else:
            ok, reason = False, "lowtier"
        if debug:
            return dict(ok=ok, reason=reason, best=best, second=second, margin=margin,
                        n_cands=len(scored), n_clusters=1 + len(others)), reason
        if not ok:
            return None
        return {
            "coord": [round(fb["lon"], 4), round(fb["lat"], 4)],
            "object_id": fb["id"],
            "label": fb["label"],
            "mlvl": mlvl,
            "tok": best["tok"],
            "score": round(best["score"], 3),
            "d_km": round(d, 1),
            "same_vol": bool(sv),
            "water_match": int(wm),
            "n_cands": len(scored),
        }
