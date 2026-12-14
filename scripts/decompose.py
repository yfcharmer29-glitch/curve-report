"""업종 계층 지도 · 등락 분해 (scripts/decompose.py · 2026-12-14 · 지시서 peer_basket_20261214 v2)

두 축으로 본다.
  축 A 계층(무엇을 파는가): L0 시장(SPY) → L1 큰 묶음 → L2 업계 → L3 제품군 → 종목  (data/taxonomy.json)
  축 B 꼬리표(어떻게 버는가 · 무엇에 민감한가): 과금 방식 · 주 고객 · AI와의 관계 (분기마다 최대 4개 축으로 고정)
Python은 '어디서 갈라졌는지'만 가리킨다. '왜 갈라졌는지'는 판정관이 1차 출처로 확인해야 쓴다.

계산(모두 Python):
  - 층별 몫: 시장(L0) · L1−L0 · L2−L1 · L3−L2 · 종목−L3. 묶음 값은 비교 대상 수익률의 중앙값.
  - 비교 대상: 자기 자신 · 인수 진행 · 상장 폐지 종목을 뺀다. 베팅 바구니 종목끼리는 서로 뺀다.
  - L3 세부 동종이 3종 미만이면 L2와 비교하고 그 사실을 표시한다(l3_fallback).
  - 갈라진 층 = |몫|이 가장 큰 층. 단, 그 층의 '보통 하루 차이'(지난 3년 |몫|의 상위 20% 경계)를 넘을 때만.
  - 꼬리표 갈림: 같은 L1 안 꼬리표 그룹(3종 이상)별 중앙값의 최대 차이가 그 축의 '보통 하루 차이'를 넘을 때만.
  - 바구니 동반 하락: 베팅 바구니 종목이 같은 날 모두 동종보다 '보통 하루 차이'를 넘게 더 빠짐 → 판정관이 계약 다리 점검.
결과: facts.split_today (n=1) · drivers 눌림 판독용 5거래일 분해(peer_ref).
"""
import json
import os
import statistics

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
TAX_PATH = os.path.join(DATA_DIR, "taxonomy.json")

# 임시값과 근거(reason_kind)
TYPICAL_OBS = 756      # consistency: 동인 지도 '보통 움직임'과 같은 3년 창
TYPICAL_Q = 0.8        # consistency: 상위 20% 경계(index int(0.8×(n−1)) · drivers와 같음)
MIN_OBS = 60           # structure: 표본 60개 미만이면 '보통 차이'를 내지 않음
MIN_FINE = 3           # structure: 지시서 1장 'L3 3종 미만이면 L2와 비교'
MIN_TAG_GROUP = 3      # structure: 꼬리표 그룹은 3종 이상만(우연한 1~2종 차이 배제)
MAX_TAG_AXES = 4       # structure: 지시서 1장 '분기마다 최대 4개 축'
LAYERS = ("L1", "L2", "L3", "company")
LAYER_KR = {"L0": "시장", "L1": "큰 묶음", "L2": "업계", "L3": "제품군", "company": "회사"}


def load_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def load_taxonomy(path=TAX_PATH):
    return load_json(path, None)


def _f(v):
    try:
        x = float(v)
        return x if x == x else None
    except (TypeError, ValueError):
        return None


def median(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def typical(hist):
    h = sorted(abs(x) for x in hist if x is not None)
    if len(h) < MIN_OBS:
        return None
    return round(h[int(TYPICAL_Q * (len(h) - 1))], 4)


# ---------------------------------------------------------------- 지도 읽기
class Index:
    def __init__(self, tax: dict):
        self.tax = tax or {}
        self.nodes = {n["id"]: n for n in (self.tax.get("nodes") or [])}
        self.tickers = {t: v for t, v in (self.tax.get("tickers") or {}).items()}
        self.path = {}
        for t, v in self.tickers.items():
            p, nid = {}, v.get("node")
            while nid and nid in self.nodes:
                lv = self.nodes[nid].get("level")
                p[f"L{lv}"] = nid
                nid = self.nodes[nid].get("parent")
            self.path[t] = p
        self.excluded = {t for t, v in self.tickers.items() if v.get("excluded_reason")}
        self.excluded |= set((self.tax.get("excluded") or {}).keys())

    def members(self, node_id):
        return sorted(t for t, p in self.path.items() if node_id in p.values())

    def name(self, node_id):
        return (self.nodes.get(node_id) or {}).get("name", node_id)

    def comparison(self, target, node_id, baskets=()):
        drop = {target} | self.excluded | set((self.tickers.get(target) or {}).get("excluded") or [])
        if target in baskets:
            drop |= set(baskets)
        return [t for t in self.members(node_id) if t not in drop]

    def tag_axes(self):
        return list(self.tax.get("tag_axes") or [])[:MAX_TAG_AXES]


# ---------------------------------------------------------------- 수익률 표
def ret_table(bars: list, n: int):
    """{날짜: n거래일 수익률(%)}"""
    out = {}
    cl = [(b["time"][:10], _f(b.get("close"))) for b in (bars or []) if b.get("time") and _f(b.get("close"))]
    for i in range(n, len(cl)):
        a, b = cl[i - n][1], cl[i][1]
        if a:
            out[cl[i][0]] = (b / a - 1) * 100.0
    return out


class Returns:
    def __init__(self, bars_map: dict, n: int):
        self.n = n
        self.bars_map = bars_map or {}
        self._c = {}

    def of(self, t):
        if t not in self._c:
            self._c[t] = ret_table(self.bars_map.get(t), self.n)
        return self._c[t]

    def med(self, tickers, d):
        return median([self.of(t).get(d) for t in tickers])

    def count(self, tickers, d):
        return sum(1 for t in tickers if self.of(t).get(d) is not None)


def node_return(tax: dict, node_id: str, bars_map: dict, n: int, market_date: str, baskets=()):
    """주간 넘김 check.series용: 지도 마디의 n거래일 중앙값 수익률(인수 진행·상장 폐지 제외)."""
    idx = Index(tax)
    if node_id not in idx.nodes:
        return None
    mem = [t for t in idx.members(node_id) if t not in idx.excluded]
    R = Returns(bars_map, n)
    dates = [d for d in R.of("SPY") if d <= market_date] or sorted({d for t in mem for d in R.of(t) if d <= market_date})
    if not dates:
        return None
    v = R.med(mem, max(dates))
    return None if v is None else round(v, 2)


# ---------------------------------------------------------------- 층별 몫
def _shares(idx, R, target, d, sets):
    spy = R.of("SPY").get(d)
    s = R.of(target).get(d)
    if spy is None or s is None:
        return None
    l1 = R.med(sets["L1"], d)
    l2 = R.med(sets["L2"], d)
    l3 = R.med(sets["L3"], d) if sets.get("L3") else l2
    if None in (l1, l2, l3):
        return None
    return {"L0": spy, "L1": l1 - spy, "L2": l2 - l1, "L3": l3 - l2, "company": s - l3,
            "_v": {"L0": spy, "L1": l1, "L2": l2, "L3": l3, "stock": s}}


def split_text(layer, sign, idx, path, target, fallback):
    if layer is None:
        return "특별히 갈라진 곳은 없어요."
    mv = "빠졌어요" if sign < 0 else "올랐어요"
    if layer == "L1":
        return f"{idx.name(path.get('L1'))}이 다 같이 {mv}. 회사가 아니라 큰 묶음의 움직임이에요."
    if layer == "L2":
        return f"{idx.name(path.get('L1'))} 안에서 {idx.name(path.get('L2'))}만 따로 {mv}."
    if layer == "L3":
        return f"{idx.name(path.get('L2'))} 안에서도 {idx.name(path.get('L3'))}만 따로 {mv}."
    return f"{target}만 따로 {mv}" + (f" (세부 동종이 3종 미만이라 {fallback}와 비교했어요)" if fallback else "") + ". 이유는 판정관이 1차 출처로 확인해요."


def decompose_ticker(idx: Index, R: Returns, target: str, market_date: str, baskets=()):
    path = idx.path.get(target) or {}
    if not path.get("L1") or not path.get("L2"):
        return {"ticker": target, "error": "계층 지도에 위치가 없어요"}
    sets = {"L1": idx.comparison(target, path["L1"], baskets), "L2": idx.comparison(target, path["L2"], baskets)}
    fine = idx.comparison(target, path["L3"], baskets) if path.get("L3") else []
    pf = (idx.tickers.get(target) or {}).get("peers_fine")
    if pf is not None:  # 세부 동종 = 같은 제품군 + 10-K에서 서로를 경쟁사로 적은 종목만(지시서 1장)
        fine = [t for t in fine if t in set(pf)]
    fallback = len(fine) < MIN_FINE
    sets["L3"] = [] if fallback else fine
    l2_fallback = len(sets["L2"]) < MIN_FINE  # 업계 비교 대상도 3종 미만이면 큰 묶음과 비교(L2 몫 없음)
    if l2_fallback:
        sets["L2"] = sets["L1"]
    today = _shares(idx, R, target, market_date, sets)
    if today is None:
        return {"ticker": target, "asof": market_date, "error": "그날 시세가 모자라요", "fine_peers": sets["L3"] or sets["L2"]}
    dates = sorted(d for d in R.of(target) if d < market_date)[-TYPICAL_OBS:]
    hist = {k: [] for k in LAYERS}
    for d in dates:
        sh = _shares(idx, R, target, d, sets)
        if sh:
            for k in LAYERS:
                hist[k].append(sh[k])
    layers = []
    for k in LAYERS:
        if (k == "L3" and fallback) or (k == "L2" and l2_fallback):
            continue
        tp = typical(hist[k])
        layers.append({"layer": k, "layer_kr": LAYER_KR[k], "share_pct": round(today[k], 2), "typical_pct": tp,
                       "exceeded": bool(tp is not None and abs(today[k]) > tp), "obs": len(hist[k])})
    top = max(layers, key=lambda x: abs(x["share_pct"])) if layers else None
    split = top["layer"] if (top and top["exceeded"]) else None
    return {
        "ticker": target, "asof": market_date, "window": R.n,
        "path": {k: {"id": v, "name": idx.name(v)} for k, v in path.items()},
        "mixed": bool((idx.tickers.get(target) or {}).get("mixed")),
        "market_pct": round(today["L0"], 2), "stock_pct": round(today["_v"]["stock"], 2),
        "node_values_pct": {k: round(v, 2) for k, v in today["_v"].items()},
        "layers": layers, "split_layer": split, "split_kr": LAYER_KR.get(split) if split else "없음",
        "split_text": split_text(split, (top or {}).get("share_pct") or 0, idx, path, target,
                                 ("큰 묶음" if l2_fallback else "업계") if fallback else None),
        "l3_fallback": fallback, "l2_fallback": l2_fallback,
        "fine_peers": sets["L3"] if not fallback else (sets["L1"] if l2_fallback else sets["L2"]),
        "fine_level": "L1" if (fallback and l2_fallback) else ("L2" if fallback else "L3"),
        "fine_median_pct": round(today["_v"]["L3"], 2),
        "rule": "Python은 어디서 갈라졌는지만 가리켜요. 왜는 판정관이 1차 출처로 확인해야 쓰고, 못 찾으면 '어디서 갈라졌는지는 보이지만 이유는 찾지 못했어요'.",
    }


# ---------------------------------------------------------------- 꼬리표 갈림
def tag_split(idx: Index, R: Returns, l1_id: str, market_date: str):
    mem = [t for t in idx.members(l1_id) if t not in idx.excluded]
    out = []
    for axis in idx.tag_axes():
        groups = {}
        for t in mem:
            v = ((idx.tickers.get(t) or {}).get("tags") or {}).get(axis)
            if v:
                groups.setdefault(v, []).append(t)

        def diff_on(d):
            meds = {g: R.med(ts, d) for g, ts in groups.items() if R.count(ts, d) >= MIN_TAG_GROUP}
            meds = {g: v for g, v in meds.items() if v is not None}
            if len(meds) < 2:
                return None, meds
            hi, lo = max(meds, key=meds.get), min(meds, key=meds.get)
            return meds[hi] - meds[lo], meds

        dtoday, meds = diff_on(market_date)
        dates = sorted({d for t in mem for d in R.of(t) if d < market_date})[-TYPICAL_OBS:]
        hist = [diff_on(d)[0] for d in dates]
        tp = typical(hist)
        row = {"axis": axis, "groups": {g: {"median_pct": round(v, 2), "members": sorted(groups[g])} for g, v in meds.items()},
               "skipped_small_groups": sorted(g for g in groups if g not in meds),
               "diff_pct": None if dtoday is None else round(dtoday, 2), "typical_pct": tp, "obs": len([h for h in hist if h is not None])}
        row["flagged"] = bool(dtoday is not None and tp is not None and dtoday > tp)
        if meds:
            row["top"], row["bottom"] = max(meds, key=meds.get), min(meds, key=meds.get)
        out.append(row)
    return out


# ---------------------------------------------------------------- 하루 묶음
def split_today(tax: dict, bars_map: dict, market_date: str, targets=None, baskets=(), n: int = 1):
    idx = Index(tax)
    R = Returns(bars_map, n)
    tg = [t for t in (targets or idx.tickers.keys()) if t in idx.tickers and t not in idx.excluded]
    rows = {t: decompose_ticker(idx, R, t, market_date, baskets) for t in sorted(tg)}
    l1s = sorted({p.get("L1") for p in idx.path.values() if p.get("L1")})
    tags = {l1: tag_split(idx, R, l1, market_date) for l1 in l1s} if n == 1 else {}
    bk = [t for t in baskets if t in rows and not rows[t].get("error")]
    joint = None
    if len(bk) >= 2:
        cos = {t: next((x for x in rows[t]["layers"] if x["layer"] == "company"), {}) for t in bk}
        drop = all((c.get("share_pct") or 0) < 0 and c.get("exceeded") for c in cos.values())
        joint = {"tickers": bk, "company_share_pct": {t: c.get("share_pct") for t, c in cos.items()},
                 "joint_drop": drop,
                 "text": ("베팅 바구니 종목이 같은 날 모두 동종보다 더 빠졌어요(바구니 동반 하락). 업종 하락이 아니라 계약 다리 신호일 수 있어 판정관이 계약 다리를 점검해요."
                          if drop else None)}
    return {"asof": market_date, "window": n, "quarter": (tax or {}).get("quarter"), "targets": rows,
            "tag_splits": tags, "basket": joint, "source": "scripts/decompose.py · data/taxonomy.json",
            "rule": "어디서 갈라졌는지만 Python이 가리켜요. 왜는 판정관이 1차 출처로 확인해야 써요."}


def peer_ref_for_pullbacks(tax: dict, bars_map: dict, market_date: str, tickers, baskets=(), n: int = 5):
    """drivers 눌림 판독용: 종목마다 L3(모자라면 L2) 동종 중앙값의 n거래일 수익률과 n거래일 분해."""
    idx = Index(tax)
    R = Returns(bars_map, n)
    out = {}
    for t in tickers:
        if t not in idx.tickers or t in idx.excluded:
            continue
        r = decompose_ticker(idx, R, t, market_date, baskets)
        if r.get("error"):
            continue
        lvl = r["fine_level"]
        kind = {"L3": "동종", "L2": "업계", "L1": "큰 묶음"}.get(lvl, "동종")
        out[t] = {"label": f"{r['path'].get(lvl, {}).get('name', lvl)} {kind} 중앙값({len(r['fine_peers'])}종)",
                  "r": r["fine_median_pct"], "fine_level": lvl, "fine_peers": r["fine_peers"],
                  "split_layer": r["split_layer"], "split_text": r["split_text"], "layers": r["layers"]}
    return out


def needed_tickers(tax: dict):
    idx = Index(tax)
    return sorted(set(idx.tickers) | {"SPY"})


# ---------------------------------------------------------------- 1월 검토(사각지대 검토 5장)
def review_tables(tax: dict, blindspot_doc: dict, flow_doc: dict):
    """마디별 놓친 승자 수(사각지대 first_seen_index) · 수급 기록 종목의 갈라진 층 분포."""
    idx = Index(tax)
    fs = (blindspot_doc or {}).get("first_seen_index") or {}
    by_node, outside = {}, []
    for t, meta in sorted(fs.items()):
        p = idx.path.get(t)
        if not p:
            outside.append(t)
            continue
        for lv in ("L2", "L3"):
            nid = p.get(lv)
            if not nid:
                continue
            row = by_node.setdefault(nid, {"node": nid, "name": idx.name(nid), "level": lv, "missed": [], "after_20d_ex_spy": []})
            row["missed"].append(t)
            if (meta or {}).get("after_20d_ex_spy") is not None:
                row["after_20d_ex_spy"].append(meta["after_20d_ex_spy"])
    nodes = []
    for r in sorted(by_node.values(), key=lambda x: (x["level"], -len(x["missed"]), x["node"])):
        a = r.pop("after_20d_ex_spy")
        r["n_missed"] = len(r["missed"])
        r["after_20d_ex_spy_median"] = round(median(a), 2) if a else None
        r["after_20d_n"] = len(a)
        nodes.append(r)
    layers = {}
    for day in (flow_doc or {}).get("daily") or []:
        for pk in day.get("picks") or []:
            sp = pk.get("split")
            key = "지도 밖" if not sp else (sp.get("layer") or "갈라진 곳 없음")
            layers[key] = layers.get(key, 0) + 1
    return {"by_node": nodes, "outside_map": len(outside), "flow_split_layers": layers,
            "rule": "표본이 한 마디에 5개 미만이면 참고용이에요. 지도는 분기마다 판정관이 다시 정해요."}


if __name__ == "__main__":
    import argparse
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="업종 계층 지도 · 등락 분해")
    ap.add_argument("--review", action="store_true", help="1월 사각지대 검토 5장 표(마디별 놓친 승자 · 수급 기록 갈라진 층)")
    a = ap.parse_args()
    if a.review:
        out = review_tables(load_taxonomy(), load_json(os.path.join(DATA_DIR, "blindspot.json"), {}),
                            load_json(os.path.join(DATA_DIR, "flow_log.json"), {}))
        print(json.dumps(out, ensure_ascii=False, indent=1))
