"""
Curve Report v2.2 — 분기 전망 잠금 · 매일 규칙 판정 · 합리화 경보 엔진 (scripts/quarterly_engine.py)

v2 업그레이드 (2026-12-12 · 사용자 확정):
  1. 승격 조건 결합(activation_trigger.combine): "all"(AND, 기본값) | "any"(OR)
  2. 동률 타이브레이커: 확률 동률 시 방어 우선 STRESS → BASE → PIVOT
  3. 바구니(axis_id) 값: 종가 중앙값이 아니라 발행일 종가 대비 수익률 중앙값 − SPY 수익률(%p)
  4. 검증 숫자(milestones.auto) 채점: claims_grader.py 규칙(hold_until_expiry / touch_by_expiry / close_at_expiry),
     만기 전 '진행 중' 유지, 확정 결과 덮어쓰기 금지
  5. 근접 경보 = 변동성 기준(σ20 × √days) + 돌파 1일차(streak ≥ 1) 무조건 포함 + days 절반 경과
  6. FRED 대상(BAMLH0A0HYM2·US02Y 등)은 FRED 날짜로 연속 일수 집계, asof에 FRED 날짜 기록
"""
import copy
import datetime as dt
import hashlib
import json
import math
import os
import re
import statistics

HAWKISH_RATES = {"HIGHER_FOR_LONGER", "REFLATION", "HAWKISH_TIGHTENING", "INFLATION_REACCEL"}
DOVISH_RATES = {"DISINFLATION_CUTS", "RECESSION_EASING", "DOVISH_PIVOT", "RATE_PLUNGE"}

# 동률 타이브레이커: 방어 우선 (STRESS > SLOWDOWN > BASE > PIVOT) — v2.3 4갈래 지원
TIE_PRIORITY = {"STRESS": 4, "SLOWDOWN": 3, "BASE": 2, "PIVOT": 1}
VALID_PLAYBOOK_IDS = ("BASE", "PIVOT", "SLOWDOWN", "STRESS")

# FRED 금리·가산금리 대상 (단위 %, 변동성 계산 시 bp 일간 변화 표준편차 사용)
FRED_RATE_TARGETS = {"BAMLH0A0HYM2", "DGS2", "DGS10", "DGS3MO", "T10Y2Y", "T10YIE", "DFII10", "US02Y", "US10Y", "US30Y", "US03MY"}
# FRED 관측 날짜를 그대로 써야 하는 시리즈
FRED_DATE_TARGETS = {"BAMLH0A0HYM2", "DGS2", "DGS10", "DGS3MO", "T10Y2Y", "T10YIE", "DFII10", "WALCL", "WTREGEN", "RRPONTSYD", "ICSA"}
ATLAS_TO_FRED = {
    "hy_oas": ("BAMLH0A0HYM2",),
    "us02y": ("DGS2", "US02Y"),
    "us10y": ("DGS10", "US10Y"),
    "yc_10_2": ("T10Y2Y",),
    "be10y": ("T10YIE",),
    "icsa": ("ICSA",),
    "net_liq": ("NET_LIQ",),
}

# 사용자 12/12 확정 상수 (10장 임시값 확정)
RATIONALIZATION_MIN_DAYS = 10       # 사용자 12/12 확정: 발행 뒤 10거래일
RATIONALIZATION_EX_SPY_PP = -5.0    # 사용자 12/12 확정: SPY 대비 -5%p
RATIONALIZATION_CONSEC_DAYS = 5     # 사용자 12/12 확정: 5거래일 연속
WEEKLY_PROB_MOVE_LIMIT = 10.0       # 사용자 12/12 확정: 주간 확률 이동 상한 ±10%p (킬·승격 주 예외)
REDTEAM_GAP_EXPLAIN_PP = 15.0       # 사용자 12/12 확정: 레드팀과 최종 확률 차 설명 문턱 15%p
STRESS_AUTO_SWITCH_DEFAULT = False  # 사용자 12/12 확정: STRESS 단독 승격 시 주간판 판정(BASE 킬 동시 발동이면 즉시 전환, 동률 시 STRESS)
VOL_LOOKBACK_DIFFS = 20             # 사용자 12/12 확정: 근접 경보 변동성 기준 최근 20거래일 일간 변화

GRADE_HIT = "적중"
GRADE_WRONG = "틀림·철회"
GRADE_OPEN = "진행 중"
FINAL_GRADES = (GRADE_HIT, GRADE_WRONG)


def compute_lock_sha256(q_doc: dict) -> str:
    """세 플레이북의 activation_trigger · kill_switch · milestones를 키 순 정규화 JSON으로 묶어 SHA-256 계산."""
    pbs = sorted(
        [p for p in (q_doc.get("playbooks") or []) if isinstance(p, dict)],
        key=lambda x: str(x.get("id") or ""),
    )
    payload = [
        {
            "id": p.get("id"),
            "activation_trigger": p.get("activation_trigger") or {},
            "kill_switch": p.get("kill_switch") or {},
            "milestones": p.get("milestones") or {},
        }
        for p in pbs
    ]
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def verify_lock_integrity(q_doc: dict, active_state: dict = None):
    """잠긴 분기 전망의 조건 무결성 검증. 돌려주는 값: (ok: bool, message: str)."""
    meta = q_doc.get("meta") or {}
    meta_lock = meta.get("lock_sha256")
    state_lock = None
    if isinstance(active_state, dict) and active_state.get("quarter") == meta.get("quarter") and active_state.get("revision", "v1") == meta.get("revision", "v1"):
        state_lock = active_state.get("lock_sha256")

    expected = meta_lock or state_lock
    if not expected:
        return True, "미잠금 상태(초안)"
    actual = compute_lock_sha256(q_doc)
    if meta_lock and actual != meta_lock:
        return False, f"잠금 해시 불일치(meta.lock_sha256={meta_lock[:12]} ≠ 계산값={actual[:12]}). 조건을 바꾸려면 v2 개정 승인 절차가 필요해요."
    if state_lock and actual != state_lock:
        return False, f"잠금 해시 불일치(active_playbook.lock_sha256={state_lock[:12]} ≠ 계산값={actual[:12]}). 조건 변조 감지."
    return True, f"잠금 무결성 통과({actual[:12]})"


def load_fred_map(facts_doc: dict = None, bundle_path: str = None) -> dict:
    """facts.macro_atlas 및 sample_bundle.js의 macro_atlas history에서 BAMLH0A0HYM2·DGS2·US02Y 등 FRED 시계열을 추출해요."""
    out = {}

    def _ingest_atlas(atlas):
        by_id = {}
        for it in (atlas or {}).get("items") or []:
            iid = it.get("id")
            hist = it.get("history") or []
            if not iid or not hist:
                continue
            pts = [
                {"t": str(p["t"])[:10], "v": float(p["v"])}
                for p in hist
                if isinstance(p, dict) and p.get("t") and p.get("v") is not None
            ]
            pts.sort(key=lambda x: x["t"])
            by_id[iid] = pts
            for fk in ATLAS_TO_FRED.get(iid, ()):
                if len(pts) >= len(out.get(fk) or []):
                    out[fk] = pts
        # US03M (FRED DGS3MO): us02y - fed_gap 로 정확히 복원
        if by_id.get("us02y") and by_id.get("fed_gap"):
            fg_map = {p["t"]: p["v"] for p in by_id["fed_gap"]}
            us03m_pts = [
                {"t": p["t"], "v": round(p["v"] - fg_map[p["t"]], 4)}
                for p in by_id["us02y"]
                if p["t"] in fg_map
            ]
            if len(us03m_pts) >= len(out.get("US03M") or []):
                out["US03M"] = us03m_pts
                out["DGS3MO"] = us03m_pts

    if bundle_path and os.path.exists(bundle_path):
        try:
            raw = open(bundle_path, "r", encoding="utf-8").read()
            m = re.search(r"window\.CR_SAMPLE\s*=\s*(\{.*\})\s*;?\s*$", raw, re.S)
            if m:
                b = json.loads(m.group(1))
                _ingest_atlas((b.get("FACTS_STATIC") or {}).get("macro_atlas"))
        except Exception:
            pass
    if isinstance(facts_doc, dict):
        _ingest_atlas(facts_doc.get("macro_atlas"))
    return out


def init_active_playbook(q_doc: dict, enabled: bool = False) -> dict:
    """분기 JSON으로부터 초기 active_playbook.json 상태를 만들어요."""
    meta = q_doc.get("meta") or {}
    pbs = q_doc.get("playbooks") or []
    states = {p["id"]: p.get("state", "STANDBY") for p in pbs if p.get("id")}
    probs = {p["id"]: p.get("probability", 0) for p in pbs if p.get("id")}
    active_id = next((pid for pid, st in states.items() if st == "ACTIVE"), None)
    if active_id is None and probs:
        cands = [pid for pid, st in states.items() if st != "SUSPENDED"]
        if cands:
            active_id = max(cands, key=lambda x: (probs.get(x, 0), TIE_PRIORITY.get(x, 0)))
            states[active_id] = "ACTIVE"
    pub = meta.get("published_at")
    init_date = str(pub)[:10] if pub else (meta.get("draft_asof") or dt.date.today().isoformat())
    return {
        "enabled": bool(enabled),
        "quarter": meta.get("quarter"),
        "revision": meta.get("revision", "v1"),
        "status": meta.get("status", "draft"),
        "published_at": pub,
        "active_id": active_id,
        "lock_sha256": meta.get("lock_sha256"),
        "playbooks_state": states,
        "initial_probabilities": dict(probs),
        "current_probabilities": dict(probs),
        "probability_history": [{"date": init_date, **probs, "note": "발행 초기 확률" if pub else "초안 초기 확률(잠금 전)"}],
        "events": [],
        "activation_alerts": [],
        "near_trigger_alerts": [],
        "milestone_results": {},
        "rationalization_alert": {
            "triggered": False,
            "trading_days_since": 0,
            "consecutive_underperf_days": 0,
            "latest_ex_spy_pp": None,
            "reason": "",
        },
        "last_evaluated": None,
    }


def _get_active_basket_tickers(q_doc: dict, active_id: str) -> list:
    """ACTIVE 플레이북의 바구니 종목 목록을 가져와요 (v2.3 long_axes 우선, v2.4 header.bet_basket 폴백)."""
    pbs = q_doc.get("playbooks") or []
    active_pb = next((p for p in pbs if p.get("id") == active_id), None)
    basket_tks = []
    for ax in ((active_pb or {}).get("long_axes") or []):
        for tk in (ax.get("basket") or []):
            if tk not in basket_tks:
                basket_tks.append(tk)
    if not basket_tks:
        hdr = q_doc.get("header") or {}
        hdr_active = hdr.get("active_playbook") or "BASE"
        if (not active_id) or (active_id == hdr_active):
            for tk in (hdr.get("bet_basket") or []):
                if tk not in basket_tks:
                    basket_tks.append(tk)
    return basket_tks


def _build_axis_baskets(q_doc: dict) -> dict:
    baskets = {}
    for p in (q_doc.get("playbooks") or []):
        for ax in (p.get("long_axes") or []):
            aid = ax.get("axis_id")
            if aid and ax.get("basket"):
                baskets[aid] = list(ax["basket"])
    # 2026-12-14 분기 개정 v2.1 결정 C: 측정 전용 축(measure_axes, 예: {"SEMI_LEAD": ["SMH"]}).
    # 조건 판정용 '발행 뒤 누적 SPY 대비 초과수익' 시계열로만 읽어요. 베팅 바구니가 아니라서
    # long_axes(Q1 바구니 검사·합리화 경보·화면 바구니 표시)에는 들어가지 않아요.
    for aid, tks in ((q_doc.get("measure_axes") or {}) if isinstance(q_doc.get("measure_axes"), dict) else {}).items():
        if aid and aid not in baskets and isinstance(tks, list) and tks:
            baskets[aid] = [str(t) for t in tks if t]
    return baskets


def ensure_spy_in_price_map(price_map: dict, facts_doc: dict = None, bundle_path: str = None) -> dict:
    """price_map에 SPY 일봉이 없으면 macro_atlas의 smh_rs(SMH÷SPY×100)와 SMH 일봉으로 역산해 보충해요(check_report.py 동일 방식)."""
    if price_map is None:
        return {}
    if price_map.get("SPY"):
        return price_map
    atlas = (facts_doc or {}).get("macro_atlas")
    if not atlas and bundle_path and os.path.exists(bundle_path):
        try:
            raw = open(bundle_path, "r", encoding="utf-8").read()
            m = re.search(r"window\.CR_SAMPLE\s*=\s*(\{.*\})\s*;?\s*$", raw, re.S)
            if m:
                atlas = (json.loads(m.group(1)).get("FACTS_STATIC") or {}).get("macro_atlas")
        except Exception:
            atlas = None
    rs = next((it for it in (atlas or {}).get("items") or [] if it.get("id") == "smh_rs"), None)
    smh = {b["time"][:10]: float(b["close"]) for b in (price_map.get("SMH") or []) if b.get("time") and b.get("close")}
    if rs and smh:
        spy_bars = [
            {"time": str(p["t"])[:10], "close": round(smh[str(p["t"])[:10]] * 100.0 / float(p["v"]), 4)}
            for p in (rs.get("history") or [])
            if str(p.get("t", ""))[:10] in smh and p.get("v")
        ]
        if spy_bars:
            price_map["SPY"] = sorted(spy_bars, key=lambda x: x["time"])
    return price_map


def _spy_map(price_map: dict, market_date: str) -> dict:
    bars = (price_map or {}).get("SPY") or (price_map or {}).get("ES=F") or []
    return {
        b["time"][:10]: float(b["close"])
        for b in bars
        if b.get("time") and b["time"][:10] <= market_date and b.get("close") is not None and float(b["close"]) > 0
    }


def _basket_excess_series(tks: list, price_map: dict, market_date: str, published_at: str):
    """바구니 값(1-3): 발행일 종가 대비 수익률의 중앙값 − SPY 수익률(%p) 시계열 [(date, ex_spy_pp), ...]."""
    spy = _spy_map(price_map, market_date)
    if not spy or not published_at:
        return []
    pub = str(published_at)[:10]
    spy_dates = sorted(spy.keys())
    pub_cands = [d for d in spy_dates if d <= pub]
    if not pub_cands:
        return []
    base_d = pub_cands[-1]
    spy_base = spy[base_d]

    tk_maps, tk_base = {}, {}
    for tk in tks:
        m = {
            b["time"][:10]: float(b["close"])
            for b in ((price_map or {}).get(tk) or [])
            if b.get("time") and b["time"][:10] <= market_date and b.get("close") is not None and float(b["close"]) > 0
        }
        bds = [d for d in sorted(m.keys()) if d <= pub]
        if bds and m[bds[-1]] > 0:
            tk_maps[tk] = m
            tk_base[tk] = m[bds[-1]]
    if not tk_maps:
        return []

    out = []
    for d in [x for x in spy_dates if x >= base_d and x <= market_date]:
        spy_ret = (spy[d] / spy_base - 1.0) * 100.0
        rets = [(m[d] / tk_base[tk] - 1.0) * 100.0 for tk, m in tk_maps.items() if d in m]
        if rets:
            out.append((d, round(statistics.median(rets) - spy_ret, 2)))
    return out


def _basket_daily_excess_changes(tks: list, price_map: dict, market_date: str) -> list:
    """바구니 최근 20거래일 일간 초과수익(바구니 일간 수익률 중앙값 − SPY 일간 수익률, %p) — 발행일과 무관하게 BARS 전체에서 계산."""
    spy = _spy_map(price_map, market_date)
    spy_dates = sorted(spy.keys())
    if len(spy_dates) < 3:
        return []
    tk_maps = {}
    for tk in tks:
        m = {
            b["time"][:10]: float(b["close"])
            for b in ((price_map or {}).get(tk) or [])
            if b.get("time") and b["time"][:10] <= market_date and b.get("close") is not None and float(b["close"]) > 0
        }
        if len(m) >= 3:
            tk_maps[tk] = m
    if not tk_maps:
        return []

    diffs = []
    for i in range(1, len(spy_dates)):
        d_prev, d_cur = spy_dates[i - 1], spy_dates[i]
        spy_r = (spy[d_cur] / spy[d_prev] - 1.0) * 100.0
        rets = []
        for m in tk_maps.values():
            if d_cur in m and d_prev in m and m[d_prev] > 0:
                rets.append((m[d_cur] / m[d_prev] - 1.0) * 100.0)
        if rets:
            diffs.append(statistics.median(rets) - spy_r)
    return diffs[-VOL_LOOKBACK_DIFFS:]


def _resolve_series(target: str, price_map: dict, fred_map: dict, axis_baskets: dict, market_date: str, published_at: str = None):
    """target(바구니 axis_id, FRED 시리즈, 종목/ETF, HYG/IEF)의 (date, value) 정렬 시계열을 돌려줘요."""
    # 1) 바구니: 발행일 대비 SPY 초과수익 중앙값(%p)
    if target in axis_baskets:
        return _basket_excess_series(axis_baskets[target], price_map, market_date, published_at)

    # 2) FRED 날짜 기준 시리즈 (BAMLH0A0HYM2 등 우선)
    if target in FRED_DATE_TARGETS and fred_map and fred_map.get(target):
        return [
            (str(pt["t"])[:10], float(pt["v"]))
            for pt in fred_map[target]
            if pt.get("t") and str(pt["t"])[:10] <= market_date and pt.get("v") is not None
        ]

    # 3) 가격 맵 직접 조회 (종목, ETF, US02Y 등)
    if target in (price_map or {}) and price_map[target]:
        return [
            (b["time"][:10], float(b["close"]))
            for b in price_map[target]
            if b.get("time") and b["time"][:10] <= market_date and b.get("close") is not None
        ]

    # 4) HYG/IEF 비율 합성
    if target == "HYG/IEF" and price_map and price_map.get("HYG") and price_map.get("IEF"):
        hyg = {b["time"][:10]: float(b["close"]) for b in price_map["HYG"] if b.get("time") and b["time"][:10] <= market_date and b.get("close")}
        ief = {b["time"][:10]: float(b["close"]) for b in price_map["IEF"] if b.get("time") and b["time"][:10] <= market_date and b.get("close")}
        return [(d, round(hyg[d] / ief[d], 5)) for d in sorted(set(hyg) & set(ief))]

    # 5) 기타 FRED 시계열 폴백
    if fred_map and target in fred_map:
        return [
            (str(pt["t"])[:10], float(pt["v"]))
            for pt in fred_map[target]
            if pt.get("t") and str(pt["t"])[:10] <= market_date and pt.get("v") is not None
        ]
    return []


def _sample_std(vals: list):
    if len(vals) < 2:
        return None
    mu = sum(vals) / len(vals)
    var = sum((x - mu) ** 2 for x in vals) / (len(vals) - 1)
    return math.sqrt(var)


# ==================== v2.3 추가: visual_snapshot · rule_line · earnings_track(BMO/AMC) ====================
def _calc_rel_from_bars(bars_map: dict, asof: str) -> dict:
    """종목·ETF별 asof 기준 1m/3m/6m/1y SPY 대비 초과수익(%p) + close/ma200/vs200_pct/low52/high52 계산."""
    steps = {"1m": 21, "3m": 63, "6m": 126, "1y": 252}

    def _clean(sym):
        return [b for b in (bars_map.get(sym) or []) if (b.get("time") or "")[:10] <= asof and b.get("close") is not None]

    spy_b = _clean("SPY")
    spy_rets = {}
    if len(spy_b) >= 2:
        c0 = float(spy_b[-1]["close"])
        for k, st in steps.items():
            if len(spy_b) > st and float(spy_b[-1 - st]["close"]) > 0:
                spy_rets[k] = round((c0 / float(spy_b[-1 - st]["close"]) - 1.0) * 100.0, 2)

    out = {}
    for sym in bars_map.keys():
        if sym in ("NQ=F", "ES=F", "RTY=F", "YM=F"):
            continue
        sb = _clean(sym)
        if len(sb) < 2:
            continue
        closes = [float(b["close"]) for b in sb]
        c_now = closes[-1]
        ma200 = sum(closes[-200:]) / min(200, len(closes))
        w52 = sb[-252:]
        low52 = min(float(b.get("low") if b.get("low") is not None else b["close"]) for b in w52)
        high52 = max(float(b.get("high") if b.get("high") is not None else b["close"]) for b in w52)
        rec = {
            "asof": sb[-1]["time"][:10],
            "close": round(c_now, 4),
            "ma200": round(ma200, 4),
            "low52": round(low52, 4),
            "high52": round(high52, 4),
            "vs200_pct": round((c_now / ma200 - 1.0) * 100.0, 2) if ma200 > 0 else None,
        }
        for k, st in steps.items():
            if len(closes) > st and closes[-1 - st] > 0:
                r = round((c_now / closes[-1 - st] - 1.0) * 100.0, 2)
                rec[f"ret_{k}"] = r
                rec[k] = round(r - spy_rets[k], 2) if k in spy_rets else None
            else:
                rec[f"ret_{k}"] = None
                rec[k] = None
        out[sym] = rec
    return out


def compute_four_quarters_summary(bars_map: dict, fred_map: dict, asof: str) -> list:
    """발행일이 속한 분기(기준일까지)와 그 앞 세 분기(총 4분기)의 시장 숫자를 계산해요."""
    d_asof = dt.date.fromisoformat(asof[:10])
    cur_q = (d_asof.month - 1) // 3 + 1
    cur_y = d_asof.year
    q_list = []
    y, q = cur_y, cur_q
    for _ in range(4):
        m_start = (q - 1) * 3 + 1
        m_end = m_start + 2
        start_d = dt.date(y, m_start, 1)
        if m_end == 12:
            end_d = dt.date(y, 12, 31)
        else:
            end_d = dt.date(y, m_end + 1, 1) - dt.timedelta(days=1)
        eff_end = min(end_d, d_asof)
        q_list.append((f"{y}-Q{q}", start_d.isoformat(), eff_end.isoformat()))
        q -= 1
        if q == 0:
            q = 4
            y -= 1
    q_list.reverse()

    etf_list = ["XLK", "XLF", "XLV", "XLE", "XLI", "XLU", "XLP", "XLY", "XLB", "XLRE", "XLC"]
    idx_list = ["SPY", "QQQ", "SMH", "IGV", "RSP", "IWM"]

    def _q_ret(sym, s_d, e_d):
        sb = [b for b in (bars_map.get(sym) or []) if b.get("time") and b.get("close") is not None]
        if not sb:
            return None
        pre = [b for b in sb if b["time"][:10] < s_d]
        in_q = [b for b in sb if s_d <= b["time"][:10] <= e_d]
        if not in_q:
            return None
        c0 = float(pre[-1]["close"]) if pre else float(in_q[0]["close"])
        c1 = float(in_q[-1]["close"])
        return round((c1 / c0 - 1.0) * 100.0, 2) if c0 > 0 else None

    def _q_diff(series_pts, s_d, e_d):
        pts = [p for p in (series_pts or []) if p.get("t") and p.get("v") is not None]
        if not pts:
            return None
        pre = [p for p in pts if p["t"][:10] < s_d]
        in_q = [p for p in pts if s_d <= p["t"][:10] <= e_d]
        if not in_q:
            return None
        v0 = float(pre[-1]["v"]) if pre else float(in_q[0]["v"])
        v1 = float(in_q[-1]["v"])
        return {"start": round(v0, 3), "end": round(v1, 3), "chg": round(v1 - v0, 3)}

    rows = []
    for q_id, s_d, e_d in q_list:
        spy_r = _q_ret("SPY", s_d, e_d)
        indices = {}
        for sym in idx_list:
            r = _q_ret(sym, s_d, e_d)
            indices[sym] = {
                "ret": r,
                "ex_spy": round(r - spy_r, 2) if (r is not None and spy_r is not None and sym != "SPY") else (0.0 if sym == "SPY" and spy_r is not None else None),
            }
        sectors = {}
        for sym in etf_list:
            r = _q_ret(sym, s_d, e_d)
            sectors[sym] = {
                "ret": r,
                "ex_spy": round(r - spy_r, 2) if (r is not None and spy_r is not None) else None,
            }
        ranked = sorted([(k, v["ex_spy"]) for k, v in sectors.items() if v["ex_spy"] is not None], key=lambda x: x[1], reverse=True)
        dxy_pts = [{"t": b["time"][:10], "v": float(b["close"])} for b in (bars_map.get("DXY") or []) if b.get("time") and b.get("close") is not None]
        rows.append({
            "quarter": q_id,
            "start": s_d,
            "end": e_d,
            "indices": indices,
            "sectors": sectors,
            "top3_sectors": [{"symbol": k, "ex_spy": v} for k, v in ranked[:3]],
            "bottom3_sectors": [{"symbol": k, "ex_spy": v} for k, v in ranked[-3:]],
            "macro": {
                "us02y": _q_diff((fred_map or {}).get("US02Y") or (fred_map or {}).get("DGS2"), s_d, e_d),
                "us10y": _q_diff((fred_map or {}).get("US10Y") or (fred_map or {}).get("DGS10"), s_d, e_d),
                "hy_oas": _q_diff((fred_map or {}).get("BAMLH0A0HYM2"), s_d, e_d),
                "dxy": _q_diff(dxy_pts, s_d, e_d),
            },
        })
    return rows


def build_visual_snapshot(
    q_doc: dict,
    q_facts: dict,
    bars_map: dict,
    fundamentals_map: dict,
    ratesens_doc: dict = None,
    fred_map: dict = None,
    estimates_map: dict = None,
    asof: str = None,
) -> dict:
    """분기 보고서 발행 시점 그림 자료를 영구 동결하는 visual_snapshot을 생성해요 (v2.3 · 2-1)."""
    meta = q_doc.get("meta") or {}
    snap_asof = str(asof or meta.get("draft_asof") or meta.get("published_at") or (q_facts or {}).get("market_date") or dt.date.today().isoformat())[:10]
    ensure_spy_in_price_map(bars_map, q_facts)

    # 보고서 본문·플레이북에서 참조하는 모든 종목 수집
    ref_syms = {"SPY", "QQQ", "SMH", "IGV", "RSP", "IWM", "US02Y", "US03M", "US10Y", "VIX", "DXY", "HYG/IEF"}
    for pb in (q_doc.get("playbooks") or []):
        for ax in (pb.get("long_axes") or []):
            ref_syms.update(ax.get("basket") or [])
        for th in (pb.get("thermometers") or []):
            if th.get("ticker"):
                ref_syms.add(th["ticker"])
        for sec, subs in (("kill_switch", ("price", "auto")), ("activation_trigger", ("auto",)), ("milestones", ("auto",))):
            for sub in subs:
                for c in ((pb.get(sec) or {}).get(sub) or []):
                    if c.get("target"):
                        ref_syms.add(c["target"])
    for blk in (q_doc.get("story_blocks") or []):
        if not isinstance(blk, dict):
            continue
        for k in ("symbol", "ticker"):
            if blk.get(k):
                ref_syms.add(blk[k])
        for k in ("symbols", "tickers", "peers", "items", "highlight", "series"):
            if isinstance(blk.get(k), list):
                for x in blk[k]:
                    if isinstance(x, str):
                        ref_syms.add(x)
                    elif isinstance(x, dict):
                        for dk in ("key", "symbol", "ticker"):
                            if isinstance(x.get(dk), str) and x.get(dk):
                                ref_syms.add(x[dk])

    rel_map = _calc_rel_from_bars(bars_map, snap_asof)
    # q_facts.top_layer_etf_rel / ticker_rel_perf 보강 (BARS에 없는 심볼용)
    for row in ((q_facts or {}).get("top_layer_etf_rel") or {}).get("rows") or []:
        sym = row.get("symbol")
        if sym and sym not in rel_map:
            rel_map[sym] = {
                "asof": row.get("as_of_date") or snap_asof,
                "close": row.get("close"),
                "1m": row.get("ex_spy_1m"),
                "3m": row.get("ex_spy_3m"),
                "6m": row.get("ex_spy_6m"),
                "1y": row.get("ex_spy_1y"),
            }
    for sym, row in ((q_facts or {}).get("ticker_rel_perf") or {}).items():
        if sym and sym not in rel_map:
            rel_map[sym] = {
                "asof": row.get("as_of_date") or snap_asof,
                "close": row.get("close"),
                "1m": row.get("ex_spy_1m"),
                "3m": row.get("ex_spy_3m"),
                "6m": row.get("ex_spy_6m"),
                "1y": row.get("ex_spy_1y"),
            }

    # 바구니(axis_id) 1m/3m/6m/1y 중앙값 추가
    for pb in (q_doc.get("playbooks") or []):
        for ax in (pb.get("long_axes") or []):
            aid = ax.get("axis_id")
            bsk = ax.get("basket") or []
            if aid and bsk:
                b_rec = {"asof": snap_asof, "members": list(bsk)}
                for k in ("1m", "3m", "6m", "1y"):
                    vals = [rel_map[t][k] for t in bsk if t in rel_map and rel_map[t].get(k) is not None]
                    b_rec[k] = round(statistics.median(vals), 2) if vals else None
                rel_map[aid] = b_rec

    # 본문·플레이북 종목만 fundamentals 동결
    frozen_fund = {}
    for sym in sorted(ref_syms):
        fd = (fundamentals_map or {}).get(sym)
        if isinstance(fd, dict) and fd.get("periods"):
            frozen_fund[sym] = copy.deepcopy(fd)

    # 그림용 시계열: asof까지 최대 300거래일 동결 (OHLC 있으면 5원소, FRED 등 종가 단일이면 2원소)
    frozen_series = {}
    for sym in sorted(ref_syms):
        sb = [b for b in (bars_map.get(sym) or []) if (b.get("time") or "")[:10] <= snap_asof and b.get("close") is not None]
        if sb:
            rows_s = []
            for b in sb[-300:]:
                t = b["time"][:10]
                c = round(float(b["close"]), 4)
                if b.get("open") is not None and b.get("high") is not None and b.get("low") is not None:
                    rows_s.append([t, round(float(b["open"]), 4), round(float(b["high"]), 4), round(float(b["low"]), 4), c])
                else:
                    rows_s.append([t, c])
            frozen_series[sym] = rows_s
    for fk in ("BAMLH0A0HYM2", "US02Y", "US03M", "US10Y"):
        pts = [p for p in ((fred_map or {}).get(fk) or []) if p.get("t", "")[:10] <= snap_asof and p.get("v") is not None]
        if pts and (fk not in frozen_series or fk in ("BAMLH0A0HYM2", "US03M")):
            frozen_series[fk] = [[p["t"][:10], round(float(p["v"]), 4)] for p in pts[-300:]]
    # US03M 폴백: macro_atlas(us02y - fed_gap)에서 복원
    if "US03M" not in frozen_series:
        ma_items = {it.get("id"): it for it in (((q_facts or {}).get("macro_atlas") or {}).get("items") or []) if isinstance(it, dict)}
        u2_hist = (ma_items.get("us02y") or {}).get("history") or []
        fg_hist = (ma_items.get("fed_gap") or {}).get("history") or []
        if u2_hist and fg_hist:
            fg_map = {str(p["t"])[:10]: float(p["v"]) for p in fg_hist if p.get("t") and p.get("v") is not None}
            u3_rows = [
                [str(p["t"])[:10], round(float(p["v"]) - fg_map[str(p["t"])[:10]], 4)]
                for p in u2_hist
                if p.get("t") and p.get("v") is not None and str(p["t"])[:10] <= snap_asof and str(p["t"])[:10] in fg_map
            ]
            u3_rows.sort(key=lambda r: r[0])
            if u3_rows:
                frozen_series["US03M"] = u3_rows[-300:]

    quarters = (q_facts or {}).get("quarters") or compute_four_quarters_summary(bars_map, fred_map or {}, snap_asof)
    macro_atlas_snap = copy.deepcopy((q_facts or {}).get("macro_atlas")) if isinstance((q_facts or {}).get("macro_atlas"), dict) else None

    return {
        "asof": snap_asof,
        "rel": rel_map,
        "ratesens": copy.deepcopy(ratesens_doc) if isinstance(ratesens_doc, dict) else {"items": {}},
        "fundamentals": frozen_fund,
        "series": frozen_series,
        "estimates": copy.deepcopy(estimates_map) if isinstance(estimates_map, dict) else {},
        "quarters": quarters,
        "macro_atlas": macro_atlas_snap,
    }


def compute_earnings_reaction(ticker: str, report_date: str, timing: str, price_map: dict) -> dict:
    """실적 발표 직후 주가 반응(SPY 대비 %p)을 장 전(BMO)·장 후(AMC) 구분해 Python이 계산해요 (Q14).
    - BMO(장 전): 발표 당일 종가 ÷ 직전 거래일 종가
    - AMC(장 후, 기본값): 익거래일 종가 ÷ 발표 당일 종가"""
    t_mode = str(timing or "AMC").upper()
    if t_mode not in ("BMO", "AMC"):
        t_mode = "AMC"

    def _ret_pair(sym):
        sb = [b for b in (price_map.get(sym) or []) if b.get("time") and b.get("close") is not None]
        sb.sort(key=lambda x: x["time"][:10])
        dates = [b["time"][:10] for b in sb]
        if not dates:
            return None, None
        # 발표일 이상 첫 거래일 인덱스
        idx = next((i for i, d in enumerate(dates) if d >= report_date[:10]), None)
        if idx is None:
            return None, None
        if t_mode == "BMO":
            if idx == 0:
                return None, None
            c0, c1 = float(sb[idx - 1]["close"]), float(sb[idx]["close"])
            r_date = dates[idx]
        else:
            if idx + 1 >= len(sb):
                return None, None
            c0, c1 = float(sb[idx]["close"]), float(sb[idx + 1]["close"])
            r_date = dates[idx + 1]
        if c0 <= 0:
            return None, None
        return round((c1 / c0 - 1.0) * 100.0, 2), r_date

    s_ret, r_date = _ret_pair(ticker)
    spy_ret, _ = _ret_pair("SPY")
    ex = round(s_ret - spy_ret, 2) if (s_ret is not None and spy_ret is not None) else None
    return {
        "ticker": ticker,
        "report_date": report_date[:10],
        "timing": t_mode,
        "reaction_date": r_date,
        "stock_ret_pct": s_ret,
        "spy_ret_pct": spy_ret,
        "ex_spy_pp": ex,
    }


PATH_KR_NAME = {
    "BASE": "가장 유력한 길",
    "PIVOT": "금리가 꺾이는 길",
    "SLOWDOWN": "경기가 식는 길",
    "STRESS": "신용이 흔들리는 길",
}

TARGET_KR_NAME = {
    "BAMLH0A0HYM2": "하이일드 가산금리",
    "US02Y": "미국 2년물 금리",
    "US10Y": "미국 10년물 금리",
    "VIX": "변동성 지수(VIX)",
    "SMH": "반도체 지수(SMH)",
    "ICSA": "신규 실업수당 청구",
    "UNRATE": "실업률",
    "DXY": "달러 지수(DXY)",
    "HYG/IEF": "하이일드/국채 비율(HYG/IEF)",
    "SEMI_LEAD": "반도체(SMH)의 발행 뒤 SPY 대비 초과수익",
}


def format_rule_line(q_doc: dict, playbook_id: str, kind: str = "kill") -> str:
    """기계 조건에서 사람이 읽는 전환·종료 문장을 Python이 생성해요 (Q12 · rule_line 블록용)."""
    pb = next((p for p in (q_doc.get("playbooks") or []) if p.get("id") == playbook_id), None)
    if not pb:
        return ""
    pname = PATH_KR_NAME.get(playbook_id, playbook_id)

    def _fmt_c(c):
        raw_t = str(c.get("target") or "")
        tgt = TARGET_KR_NAME.get(raw_t, raw_t)
        lv = c.get("level")
        if raw_t in ((q_doc.get("measure_axes") or {}) if isinstance(q_doc.get("measure_axes"), dict) else {}):
            lv_txt = f"+{lv}%p"
        elif raw_t in FRED_RATE_TARGETS or raw_t in ("UNRATE",):
            lv_txt = f"{lv}%"
        elif raw_t == "ICSA":
            lv_txt = f"{lv}K"
        elif raw_t in ("VIX", "DXY", "HYG/IEF") or "/" in raw_t:
            lv_txt = f"{lv}"
        elif raw_t.isalpha():
            lv_txt = f"${lv}"
        else:
            lv_txt = f"{lv}"
        dir_txt = "위" if c.get("direction") == "above" else "아래"
        days = int(c.get("days") or 1)
        if raw_t == "ICSA":
            return f"{tgt}가 {lv_txt} {dir_txt}에서 주간 발표 {days}회 연속 기록"
        if raw_t == "UNRATE":
            return f"{tgt}가 {lv_txt} {dir_txt}에서 월간 발표 {days}회 연속 기록"
        # 받침 유무에 따른 주격 조사(이/가) 보정 (예: 비율(HYG/IEF)이, 금리가)
        base_lbl = re.sub(r"\([^)]*\)$", "", tgt).strip()
        last_ch = base_lbl[-1] if base_lbl else ""
        has_jong = ("가" <= last_ch <= "힣") and (((ord(last_ch) - 0xAC00) % 28) != 0)
        subj = "이" if has_jong else "가"
        return f"{tgt}{subj} {lv_txt} {dir_txt}에서 {days}거래일 연속 마감"

    def _fmt_ev_clause(raw_what: str) -> str:
        s = str(raw_what or "").strip().strip("'\"“”").rstrip(".")
        if not s:
            return ""
        # 구어체 종결어미를 명사·조건절로 자연스럽게 변환
        repls = (
            (r"발표해요$", "발표함"),
            (r"확인돼요$", "확인됨"),
            (r"나와요$", "나옴"),
            (r"전환해요$", "전환함"),
            (r"삭제해요$", "삭제함"),
            (r"나타나요$", "나타남"),
            (r"발생해요$", "발생함"),
            (r"기록해요$", "기록함"),
            (r"상회해요$", "상회함"),
            (r"하회해요$", "하회함"),
            (r"높여요$", "높임"),
            (r"낮춰요$", "낮춤"),
            (r"줄어요$", "줄어듦"),
            (r"늘어요$", "늘어남"),
            (r"보여요$", "보임"),
            (r"해요$", "함"),
            (r"돼요$", "됨"),
            (r"예요$", "임"),
            (r"이에요$", "임"),
        )
        for pat, rep in repls:
            if re.search(pat, s):
                s = re.sub(pat, rep, s)
                break
        return s

    if kind in ("kill", "switch"):
        ks = pb.get("kill_switch") or {}
        parts = [_fmt_c(c) for c in list(ks.get("price") or []) + list(ks.get("auto") or [])]
        ev_parts = [
            _fmt_ev_clause(e.get("what") if isinstance(e, dict) else str(e))
            for e in (ks.get("event") or [])
            if (e.get("what") if isinstance(e, dict) else str(e).strip())
        ]
        ev_parts = [x for x in ev_parts if x]
        if not parts and not ev_parts:
            return f"{pname}의 종료 기준이 아직 등록되지 않았어요."
        cond_txt = ("하거나, ".join(parts) + "하면") if parts else ""
        if ev_parts:
            ev_join = " · ".join(ev_parts)
            ev_txt = f"{' 또는 ' if cond_txt else ''}공시·발표 조건({ev_join})이 확인되면"
        else:
            ev_txt = ""
        return f"{cond_txt}{ev_txt} {pname}은 미련 없이 접고 다음 길로 넘어가요."

    if kind == "activate":
        at = pb.get("activation_trigger") or {}
        comb = str(at.get("combine") or "all").lower()
        parts = [_fmt_c(c) for c in (at.get("auto") or [])]
        ev_parts = [
            _fmt_ev_clause(e.get("what") if isinstance(e, dict) else str(e))
            for e in (at.get("event") or [])
            if (e.get("what") if isinstance(e, dict) else str(e).strip())
        ]
        ev_parts = [x for x in ev_parts if x]
        if not parts and not ev_parts:
            return f"{pname}으로 넘어가는 시장 조건이 없어요."
        joiner = "하고 동시에 " if comb == "all" else "하거나, "
        tail = "하면(모두 충족)" if comb == "all" else "하면(하나 이상 충족)"
        auto_txt = (joiner.join(parts) + tail) if parts else ""
        if ev_parts:
            ev_join = " · ".join(ev_parts)
            if auto_txt:
                ev_link = " 여기에 " if comb == "all" else " 또는 "
                ev_txt = f"{ev_link}공시·발표 조건({ev_join})이 함께 확인되면" if comb == "all" else f"{ev_link}공시·발표 조건({ev_join})이 확인되면"
            else:
                ev_txt = f"공시·발표 조건({ev_join})이 확인되면"
        else:
            ev_txt = ""
        return f"{auto_txt}{ev_txt} {pname}의 문이 열려요."

    return ""


def compute_volatility_threshold(target: str, days_req: int, series: list, price_map: dict, axis_baskets: dict, market_date: str):
    """근접 경보 변동성 기준(1-5 · 사용자 12/12 확정):
      - FRED 금리·가산금리(단위 %): σ20_bp × √days (bp)
      - 바구니(%p): 최근 20거래일 BARS 일간 초과수익 σ20_pp × √days (%p)
      - 주가·비율(종목·SMH·VIX 등): 최근 20거래일 일간 로그수익률 σ20_log × √days
    돌려주는 값: dict(kind, sigma20, threshold, unit)."""
    root_d = math.sqrt(max(1, int(days_req)))

    if target in axis_baskets:
        diffs = _basket_daily_excess_changes(axis_baskets[target], price_map, market_date)
        sig = _sample_std(diffs)
        if sig is None:
            return {"kind": "basket", "sigma20": None, "threshold": None, "unit": "%p"}
        return {"kind": "basket", "sigma20": round(sig, 3), "threshold": round(sig * root_d, 3), "unit": "%p"}

    vals = [v for _, v in (series or [])]
    if target in FRED_RATE_TARGETS:
        if len(vals) < 3:
            return {"kind": "rate_bp", "sigma20": None, "threshold": None, "unit": "bp"}
        tail = vals[-(VOL_LOOKBACK_DIFFS + 1):]
        diffs_bp = [(tail[i] - tail[i - 1]) * 100.0 for i in range(1, len(tail))]
        sig = _sample_std(diffs_bp)
        if sig is None:
            return {"kind": "rate_bp", "sigma20": None, "threshold": None, "unit": "bp"}
        return {"kind": "rate_bp", "sigma20": round(sig, 2), "threshold": round(sig * root_d, 2), "unit": "bp"}

    # 주가·비율 (일간 로그수익률)
    pos_vals = [v for v in vals if v > 0]
    if len(pos_vals) < 3:
        return {"kind": "price_log", "sigma20": None, "threshold": None, "unit": "%"}
    tail = pos_vals[-(VOL_LOOKBACK_DIFFS + 1):]
    log_rets = [math.log(tail[i] / tail[i - 1]) for i in range(1, len(tail))]
    sig = _sample_std(log_rets)
    if sig is None:
        return {"kind": "price_log", "sigma20": None, "threshold": None, "unit": "%"}
    th_log = sig * root_d
    return {
        "kind": "price_log",
        "sigma20": round(sig * 100.0, 2),       # % 표기용
        "threshold": round(th_log, 6),          # 로그 거리 비교용
        "threshold_pct": round((math.exp(th_log) - 1.0) * 100.0, 2),
        "unit": "%",
    }


def _cond_hit(val: float, level: float, direction: str) -> bool:
    return (val >= level) if direction == "above" else (val <= level)


def evaluate_condition(cond: dict, price_map: dict, fred_map: dict, axis_baskets: dict, market_date: str, published_at: str = None):
    """킬·승격 기계 조건 1건을 평가해요.
    - FRED 대상은 FRED 관측 날짜 기준으로 연속 일수를 세고 asof에 그 날짜를 기록해요.
    - 근접 경보: streak >= 1(돌파 1일차 포함) OR 변동성 기준(σ20 × √days) 이내 OR days 절반 경과."""
    target = cond.get("target")
    level = float(cond["level"])
    direction = cond.get("direction", "below")
    days_req = max(1, int(cond.get("days", 1)))
    expires = str(cond.get("expires") or "9999-12-31")[:10]
    cutoff = min(market_date, expires)

    series = _resolve_series(target, price_map, fred_map, axis_baskets, cutoff, published_at=published_at)
    if published_at:
        pub_s = str(published_at)[:10]
        series_win = [(d, v) for d, v in series if d > pub_s]
    else:
        series_win = list(series)
    if not series_win and series:
        series_win = [series[-1]]
    if not series_win:
        return {
            "id": cond.get("id"), "target": target, "level": level, "direction": direction,
            "triggered": False, "near": False, "near_reason": "",
            "current_value": None, "distance_pct": None, "distance_display": "-",
            "consec_days": 0, "days_required": days_req, "asof": None, "vol_threshold": None,
        }

    last_date, last_val = series_win[-1]
    consec = 0
    for _, v in reversed(series_win):
        if _cond_hit(v, level, direction):
            consec += 1
        else:
            break

    triggered = consec >= days_req
    vol_info = compute_volatility_threshold(target, days_req, series, price_map, axis_baskets, market_date)

    # 거리 계산 및 변동성 기준 근접 여부
    near_by_vol = False
    dist_pct = round(((last_val - level) / abs(level)) * 100.0, 2) if level != 0 else round(last_val - level, 2)
    dist_display = f"{dist_pct:+.2f}%"

    if vol_info["kind"] == "rate_bp":
        dist_bp = round((last_val - level) * 100.0, 1)
        dist_display = f"{dist_bp:+.1f}bp"
        if vol_info["threshold"] is not None:
            near_by_vol = abs(dist_bp) <= vol_info["threshold"]
    elif vol_info["kind"] == "basket":
        dist_pp = round(last_val - level, 2)
        dist_display = f"{dist_pp:+.2f}%p"
        if vol_info["threshold"] is not None:
            near_by_vol = abs(dist_pp) <= vol_info["threshold"]
    else:
        if last_val > 0 and level > 0:
            dist_log = abs(math.log(last_val / level))
            if vol_info["threshold"] is not None:
                near_by_vol = dist_log <= vol_info["threshold"]

    near_by_streak = (not triggered) and (consec >= 1)  # 사용자 12/12 승인: 돌파 1일차 무조건 근접 경보
    near_by_half = (not triggered) and (days_req >= 2) and (consec >= math.ceil(days_req / 2))
    is_near = bool((not triggered) and (near_by_streak or near_by_vol or near_by_half))

    reasons = []
    if near_by_streak:
        reasons.append(f"돌파 {consec}/{days_req}일차")
    if near_by_vol:
        th_txt = f"{vol_info['threshold']}{vol_info['unit']}" if vol_info["kind"] != "price_log" else f"{vol_info.get('threshold_pct')}%"
        reasons.append(f"변동성 문턱({th_txt}) 이내")
    if near_by_half and not near_by_streak:
        reasons.append(f"days 절반({consec}/{days_req}) 경과")

    return {
        "id": cond.get("id"),
        "target": target,
        "level": level,
        "direction": direction,
        "triggered": triggered,
        "near": is_near,
        "near_reason": " · ".join(reasons),
        "current_value": round(last_val, 4),
        "distance_pct": dist_pct,
        "distance_display": dist_display,
        "consec_days": consec,
        "days_required": days_req,
        "asof": last_date,
        "is_fred": target in FRED_DATE_TARGETS,
        "vol_threshold": vol_info,
    }


def grade_milestone(cond: dict, existing: dict, price_map: dict, fred_map: dict, axis_baskets: dict, market_date: str, published_at: str):
    """검증 숫자(milestones.auto)를 claims_grader.py 규칙대로 채점해요.
    - 이미 적중/틀림으로 확정된 결과는 덮어쓰지 않아요.
    - hold_until_expiry는 만기 종가에서만 적중, 만기 전 반대쪽 발생 시 틀림, 만기 전에는 '진행 중'."""
    if isinstance(existing, dict) and existing.get("grade") in FINAL_GRADES:
        return copy.deepcopy(existing)

    target = cond.get("target")
    level = float(cond["level"])
    direction = cond.get("direction", "above")
    rule = cond.get("grade_rule") or "close_at_expiry"
    days_req = max(1, int(cond.get("days", 1)))
    expires = str(cond.get("expires") or "9999-12-31")[:10]
    cutoff = min(market_date, expires)
    expired = market_date >= expires

    series = _resolve_series(target, price_map, fred_map, axis_baskets, cutoff, published_at=published_at)
    pub = str(published_at or "")[:10]
    win = [(d, v) for d, v in series if d > pub]

    grade, gdate, ev = GRADE_OPEN, None, ""
    last_date, last_val = (win[-1] if win else (series[-1] if series else (None, None)))
    word = "이상" if direction == "above" else "이하"

    if rule == "hold_until_expiry":
        breach = next(((d, v) for d, v in win if not _cond_hit(v, level, direction)), None)
        if breach:
            grade, gdate = GRADE_WRONG, breach[0]
            ev = f"{breach[0]} 값 {breach[1]}이(가) 기준 {level} {word}를 지키지 못함 → 틀림"
        elif expired and win:
            grade, gdate = GRADE_HIT, win[-1][0]
            ev = f"만기 {expires}까지 기준 {level} {word} 유지(만기값 {win[-1][1]}) → 적중"
        else:
            ev = f"진행 중 · 최신 {last_date or '-'} 값 {last_val if last_val is not None else '-'} · 만기 {expires}"
    elif rule == "touch_by_expiry":
        # days_req 연속 충족 최초 날짜 탐색
        streak, hit_pt = 0, None
        for d, v in win:
            if _cond_hit(v, level, direction):
                streak += 1
                if streak >= days_req:
                    hit_pt = (d, v)
                    break
            else:
                streak = 0
        if hit_pt:
            grade, gdate = GRADE_HIT, hit_pt[0]
            ev = f"{hit_pt[0]} 값 {hit_pt[1]}로 기준 {level} {word} ({days_req}일) 달성 → 적중"
        elif expired and win:
            grade, gdate = GRADE_WRONG, win[-1][0]
            ev = f"만기 {expires}까지 기준 {level} {word} 미달(만기값 {win[-1][1]}) → 틀림"
        else:
            ev = f"진행 중 · 최신 {last_date or '-'} 값 {last_val if last_val is not None else '-'} · 만기 {expires}"
    else:  # close_at_expiry
        if expired and win:
            tail = win[-days_req:]
            ok = len(tail) >= days_req and all(_cond_hit(v, level, direction) for _, v in tail)
            grade, gdate = (GRADE_HIT if ok else GRADE_WRONG), win[-1][0]
            ev = f"만기 {expires} 종가 {win[-1][1]} · 기준 {level} {word} → {grade}"
        else:
            ev = f"진행 중(만기 {expires} 종가 판정) · 최신 {last_date or '-'} 값 {last_val if last_val is not None else '-'}"

    return {
        "id": cond.get("id"),
        "target": target,
        "level": level,
        "direction": direction,
        "grade_rule": rule,
        "days_required": days_req,
        "expires": expires,
        "grade": grade,
        "grade_date": gdate,
        "current_value": round(last_val, 4) if last_val is not None else None,
        "asof": last_date,
        "evidence": ev,
    }


def evaluate_rationalization_alert(q_doc: dict, active_state: dict, price_map: dict, market_date: str) -> dict:
    """합리화 경보(사용자 12/12 확정):
    ① 발행 뒤 10거래일 이상 경과
    ② ACTIVE long_axes 바구니 중앙값의 발행일 대비 SPY 초과수익이 -5%p 이하인 날이 5거래일 연속
    ③ 가장 최근 주간판의 ACTIVE 확률 >= 발행 시점 확률"""
    out = {
        "triggered": False,
        "banner": "",
        "trading_days_since": 0,
        "consecutive_underperf_days": 0,
        "latest_ex_spy_pp": None,
        "prob_not_lowered": False,
        "reason": "",
    }
    active_id = active_state.get("active_id")
    if not active_id:
        out["reason"] = "현재 ACTIVE 플레이북 없음"
        return out

    pub = str(active_state.get("published_at") or (q_doc.get("meta") or {}).get("published_at") or "")[:10]
    base_asof = str((q_doc.get("meta") or {}).get("asof") or (q_doc.get("meta") or {}).get("draft_asof") or pub)[:10]
    spy = _spy_map(price_map, market_date)
    if not spy or not base_asof:
        out["reason"] = "SPY 시세 또는 기준일 없음"
        return out

    spy_dates = sorted(spy.keys())
    pub_dates = [d for d in spy_dates if d <= base_asof]
    if not pub_dates:
        out["reason"] = "기준일 SPY 종가 없음"
        return out
    base_date = pub_dates[-1]
    after_dates = [d for d in spy_dates if d > base_date and d <= market_date]
    trading_days_since = len(after_dates)
    out["trading_days_since"] = trading_days_since

    basket_tks = _get_active_basket_tickers(q_doc, active_id)
    if not basket_tks:
        out["reason"] = "ACTIVE 바구니 종목 없음"
        return out

    ex_series = [(d, v) for d, v in _basket_excess_series(basket_tks, price_map, market_date, base_date) if d > base_date]
    consec = 0
    for _, ex_pp in reversed(ex_series):
        if ex_pp <= RATIONALIZATION_EX_SPY_PP:
            consec += 1
        else:
            break

    out["consecutive_underperf_days"] = consec
    out["latest_ex_spy_pp"] = ex_series[-1][1] if ex_series else None

    init_prob = (active_state.get("initial_probabilities") or {}).get(active_id)
    cur_prob = (active_state.get("current_probabilities") or {}).get(active_id)
    prob_ok = (init_prob is not None and cur_prob is not None and float(cur_prob) >= float(init_prob))
    out["prob_not_lowered"] = prob_ok

    if trading_days_since >= RATIONALIZATION_MIN_DAYS and consec >= RATIONALIZATION_CONSEC_DAYS and prob_ok:
        out["triggered"] = True
        out["banner"] = "⚠ 가격과 서사가 엇갈림"
        out["reason"] = (
            f"발행 뒤 {trading_days_since}거래일 경과 · ACTIVE 바구니 중앙값 SPY 초과수익 {out['latest_ex_spy_pp']:+.2f}%p "
            f"({RATIONALIZATION_EX_SPY_PP:.0f}%p 이하 {consec}거래일 연속) · 주간 확률({cur_prob}%) ≥ 발행 확률({init_prob}%)"
        )
    else:
        out["reason"] = (
            f"미발동 (경과 {trading_days_since}/{RATIONALIZATION_MIN_DAYS}일 · "
            f"부진연속 {consec}/{RATIONALIZATION_CONSEC_DAYS}일 · 확률유지={prob_ok})"
        )
    return out


def evaluate_quarterly_daily(
    q_doc: dict,
    active_state: dict,
    price_map: dict,
    market_date: str,
    fred_map: dict = None,
    stress_auto_switch: bool = STRESS_AUTO_SWITCH_DEFAULT,
) -> dict:
    """매일 종가(+FRED 관측일)로 분기 플레이북 킬·승격(combine=all|any)·검증(claims_grader 규칙)·변동성 근접경보·합리화 경보를 판정해요."""
    st = copy.deepcopy(active_state)
    pub = str(st.get("published_at") or (q_doc.get("meta") or {}).get("published_at") or "")[:10]
    base_asof = str((q_doc.get("meta") or {}).get("asof") or (q_doc.get("meta") or {}).get("draft_asof") or pub)[:10]
    axis_baskets = _build_axis_baskets(q_doc)
    pbs = {p["id"]: p for p in (q_doc.get("playbooks") or []) if p.get("id")}
    pb_states = st.setdefault("playbooks_state", {pid: p.get("state", "STANDBY") for pid, p in pbs.items()})
    probs = st.setdefault("current_probabilities", {pid: p.get("probability", 0) for pid, p in pbs.items()})
    events = st.setdefault("events", [])
    ms_results = st.setdefault("milestone_results", {})

    near_alerts = []
    act_alerts = []
    cond_snapshots = {}
    killed_now = {}
    activated_now = {}

    for pid, pb in pbs.items():
        # 1) 킬 스위치 (하나만 켜져도 킬)
        ks = pb.get("kill_switch") or {}
        for cond in list(ks.get("price") or []) + list(ks.get("auto") or []):
            res = evaluate_condition(cond, price_map, fred_map or {}, axis_baskets, market_date, published_at=base_asof)
            cond_snapshots[cond["id"]] = res
            if res["triggered"] and pb_states.get(pid) != "SUSPENDED":
                killed_now[pid] = res
            elif res["near"] and pb_states.get(pid) != "SUSPENDED":
                near_alerts.append({"playbook": pid, "kind": "kill_switch", **res})

        # 2) 승격 조건: combine ("all" 기본=AND | "any"=OR)
        at = pb.get("activation_trigger") or {}
        at_auto = list(at.get("auto") or [])
        combine = str(at.get("combine") or "all").lower()
        at_results = []
        for cond in at_auto:
            res = evaluate_condition(cond, price_map, fred_map or {}, axis_baskets, market_date, published_at=base_asof)
            cond_snapshots[cond["id"]] = res
            at_results.append(res)
            if res["near"] and pb_states.get(pid) in ("STANDBY", "ALERT"):
                near_alerts.append({"playbook": pid, "kind": "activation_trigger", **res})

        if at_results:
            is_act = all(r["triggered"] for r in at_results) if combine == "all" else any(r["triggered"] for r in at_results)
            if is_act:
                trig_list = [r for r in at_results if r["triggered"]]
                activated_now[pid] = trig_list[0]

        # 3) 검증 숫자 (milestones.auto): claims_grader 규칙 + 확정 결과 보존
        for cond in ((pb.get("milestones") or {}).get("auto") or []):
            cid = cond["id"]
            ms_results[cid] = grade_milestone(cond, ms_results.get(cid), price_map, fred_map or {}, axis_baskets, market_date, base_asof)
            cond_snapshots[cid] = ms_results[cid]

    # 킬 발동 → 즉시 SUSPENDED (판정관·감사관 번복 불가)
    for pid, res in killed_now.items():
        pb_states[pid] = "SUSPENDED"
        events.append({
            "date": market_date,
            "what": f"{pid} → SUSPENDED (가격 킬 발동)",
            "condition_id": res["id"],
            "value": res["current_value"],
            "asof": res.get("asof"),
        })

    # ACTIVE 전환 규칙 (동률이면 방어 우선: STRESS > BASE > PIVOT)
    cur_active = st.get("active_id")
    if cur_active and pb_states.get(cur_active) == "SUSPENDED":
        cands = [pid for pid in activated_now if pb_states.get(pid) != "SUSPENDED" and pid != cur_active]
        if cands:
            winner = max(cands, key=lambda x: (probs.get(x, 0), TIE_PRIORITY.get(x, 0)))
            pb_states[winner] = "ACTIVE"
            st["active_id"] = winner
            res = activated_now[winner]
            events.append({
                "date": market_date,
                "what": f"{winner} → ACTIVE (승격)",
                "condition_id": res["id"],
                "value": res["current_value"],
                "asof": res.get("asof"),
            })
        else:
            st["active_id"] = None
            events.append({
                "date": market_date,
                "what": "ACTIVE 없음(북극성 보류)",
                "condition_id": killed_now[cur_active]["id"],
                "value": killed_now[cur_active]["current_value"],
                "asof": killed_now[cur_active].get("asof"),
            })
    elif cur_active and pb_states.get(cur_active) == "ACTIVE":
        for pid, res in activated_now.items():
            if pid == cur_active or pb_states.get(pid) == "SUSPENDED":
                continue
            if stress_auto_switch and pid == "STRESS":
                pb_states[cur_active] = "STANDBY"
                pb_states["STRESS"] = "ACTIVE"
                st["active_id"] = "STRESS"
                events.append({
                    "date": market_date,
                    "what": "STRESS → ACTIVE (즉시 전환 옵션)",
                    "condition_id": res["id"],
                    "value": res["current_value"],
                    "asof": res.get("asof"),
                })
            else:
                act_alerts.append({
                    "date": market_date,
                    "playbook": pid,
                    "condition_id": res["id"],
                    "value": res["current_value"],
                    "asof": res.get("asof"),
                    "message": f"{pid} 승격 조건({res['id']}) 발동 — ACTIVE 유지, 다음 주간판에서 전환 판정",
                })

    # 사용자 12/12 승인: 데일리 맨 위 근접 경보 = ACTIVE 킬 근접 + 대기 플레이북 승격 근접만. 대기 킬 근접은 [분기 전망] 탭 전용.
    final_active = st.get("active_id")
    for a in near_alerts:
        is_top = (a.get("playbook") == final_active and a.get("kind") == "kill_switch") or (
            a.get("playbook") != final_active and a.get("kind") == "activation_trigger"
        )
        a["show_in_daily_top"] = bool(is_top)
        a["scope"] = "daily_top" if is_top else "quarterly_tab_only"

    st["rationalization_alert"] = evaluate_rationalization_alert(q_doc, st, price_map, market_date)
    st["near_trigger_alerts"] = near_alerts
    st["daily_top_near_alerts"] = [a for a in near_alerts if a.get("show_in_daily_top")]
    st["activation_alerts"] = act_alerts
    st["condition_snapshots"] = cond_snapshots
    st["superseded_results"] = evaluate_superseded_v1(q_doc, st, price_map, fred_map or {}, market_date)
    st["daily_score_line"] = compute_daily_quarterly_line(q_doc, st, price_map, market_date, killed_now=killed_now)
    st["last_evaluated"] = market_date
    return st


def compute_condition_threshold_table(q_doc: dict, price_map: dict, fred_map: dict, market_date: str) -> list:
    """모든 킬·승격 조건에 대해 현재값·문턱·σ20·변동성 거리 문턱(σ20×√days)·근접 경보 여부·표시 범위(daily_top / quarterly_tab_only)를 표로 계산해요."""
    pub = str((q_doc.get("meta") or {}).get("published_at") or (q_doc.get("meta") or {}).get("draft_asof") or market_date)[:10]
    active_id = next((p.get("id") for p in (q_doc.get("playbooks") or []) if p.get("state") == "ACTIVE"), None)
    axis_baskets = _build_axis_baskets(q_doc)
    rows = []
    for pb in (q_doc.get("playbooks") or []):
        pid = pb.get("id")
        ks = pb.get("kill_switch") or {}
        at = pb.get("activation_trigger") or {}
        items = (
            [("kill_switch", c) for c in list(ks.get("price") or []) + list(ks.get("auto") or [])]
            + [("activation_trigger", c) for c in (at.get("auto") or [])]
        )
        for kind, c in items:
            res = evaluate_condition(c, price_map, fred_map, axis_baskets, market_date, published_at=pub)
            vt = res.get("vol_threshold") or {}
            th_val = vt.get("threshold_pct") if vt.get("kind") == "price_log" else vt.get("threshold")
            is_top = (pid == active_id and kind == "kill_switch") or (pid != active_id and kind == "activation_trigger")
            rows.append({
                "playbook": pid,
                "kind": kind,
                "id": c.get("id"),
                "target": c.get("target"),
                "direction": c.get("direction"),
                "level": c.get("level"),
                "days": c.get("days"),
                "current_value": res.get("current_value"),
                "asof": res.get("asof"),
                "distance_display": res.get("distance_display"),
                "sigma20": vt.get("sigma20"),
                "threshold": th_val,
                "unit": vt.get("unit"),
                "consec_days": res.get("consec_days"),
                "triggered": res.get("triggered"),
                "near": res.get("near"),
                "near_reason": res.get("near_reason"),
                "show_in_daily_top": bool(res.get("near") and is_top),
                "scope": "daily_top" if is_top else "quarterly_tab_only",
            })
    return rows


def apply_quarterly_premise_check(theses: list, q_doc: dict, active_state: dict, market_date: str):
    """3단계 연동 시(enabled=True) 데일리 활성 시나리오 중 ACTIVE premise_tags.rates와 충돌하는 것에 premise_check=True 부여 (삭제 금지)."""
    if not active_state or not active_state.get("enabled"):
        return
    active_id = active_state.get("active_id")
    if not active_id:
        return
    pb = next((p for p in (q_doc.get("playbooks") or []) if p.get("id") == active_id), None)
    q_rates = str(((pb or {}).get("macro_premise") or {}).get("premise_tags", {}).get("rates") or "").upper()
    if not q_rates:
        return
    q_hawk = q_rates in HAWKISH_RATES
    q_dove = q_rates in DOVISH_RATES
    for th in (theses or []):
        st = str(th.get("macro_stance") or "").upper()
        conflict = (q_hawk and st in DOVISH_RATES) or (q_dove and st in HAWKISH_RATES)
        if conflict:
            th["premise_check"] = True
            prev_reason = th.get("premise_check_reason") or ""
            add_msg = f"분기 전망 ACTIVE({active_id}) 금리 전제({q_rates})와 충돌"
            th["premise_check_reason"] = f"{prev_reason} · {add_msg}".strip(" ·")
            th["premise_check_asof"] = market_date


# ==================== v2.4 D3: 도달 가능성 시험 (Q18) ====================
MONTH_BOUND_RE = re.compile(
    r"(?:\d{1,2}\s*월\s*(?:고용|물가|CPI|PCE|FOMC|실업률|비농업|소매판매|GDP|ISM|지표|보고서|발표))"
    r"|(?:(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+(?:payroll|CPI|PCE|FOMC|jobs|unemployment))",
    re.I,
)


def detect_month_bound_conditions(q_doc: dict) -> list:
    """특정 달에 묶인 지표('1월 고용' 등)를 조건에 썼는지 검사해요(Q18)."""
    hits = []
    for pb in (q_doc.get("playbooks") or []):
        pid = pb.get("id")
        ks = pb.get("kill_switch") or {}
        at = pb.get("activation_trigger") or {}
        conds = (
            list(ks.get("price") or [])
            + list(ks.get("auto") or [])
            + list(ks.get("event") or [])
            + list(at.get("auto") or [])
            + list(at.get("event") or [])
        )
        for c in conds:
            if not isinstance(c, dict):
                continue
            blob = " ".join(str(c.get(k) or "") for k in ("id", "target", "label", "description", "rule", "definition", "name"))
            m = MONTH_BOUND_RE.search(blob)
            if m:
                hits.append({
                    "playbook": pid,
                    "cond_id": c.get("id") or c.get("target"),
                    "matched": m.group(0),
                    "reason": f"{pid} 조건에 특정 달에 묶인 표현('{m.group(0)}')이 있어요. '가장 최근 발표된 ○○'로 바꿔야 해요.",
                })
    return hits


def _safe_margin_val(direction: str, level: float, trigger: bool) -> float:
    """조건을 만족(trigger=True)하거나 불만족(trigger=False)시키는 대표 수치 생성."""
    d = str(direction or "").lower()
    lv = float(level)
    step = max(abs(lv) * 0.12, 0.5)
    want_high = d in ("above", ">", ">=", "gte", "gt")
    if trigger:
        return round(lv + step, 4) if want_high else round(lv - step, 4)
    return round(lv - step, 4) if want_high else round(lv + step, 4)


def test_path_reachability(q_doc: dict, sim_days: int = 10) -> dict:
    """3-6 D3 도달 가능성 시험 (Q18):
    1) 특정 달에 묶인 지표('1월 고용')가 0개인지 확인.
    2) 비-ACTIVE 갈래마다 '그 갈래가 다른 갈래보다 먼저 ACTIVE가 되는' 가짜 가격·지표 경로를 만들어 엔진으로 검증.
    """
    month_hits = detect_month_bound_conditions(q_doc)
    playbooks = q_doc.get("playbooks") or []
    active_pb = next((p for p in playbooks if p.get("state") == "ACTIVE"), playbooks[0] if playbooks else None)
    active_id = active_pb.get("id") if active_pb else None

    # 기본 중립값(모든 킬/승격 조건이 꺼져 있는 안전 출발점)
    base_defaults = {
        "US02Y": 4.65,
        "DGS2": 4.65,
        "HY_OAS": 3.50,
        "BAMLH0A0HYM2": 3.50,
        "VIX": 19.0,
        "SMH": 430.0,
        "HYG/IEF": 0.85,
        "UNRATE": 3.9,
        "PAYEMS_3M": 120.0,
        "SPY": 700.0,
    }

    # 모든 갈래의 auto 조건에서 언급된 target 수집
    all_targets = set(base_defaults.keys())
    for pb in playbooks:
        for grp in ((pb.get("kill_switch") or {}).get("price") or [], (pb.get("kill_switch") or {}).get("auto") or [], (pb.get("activation_trigger") or {}).get("auto") or []):
            for c in grp:
                if isinstance(c, dict) and c.get("target"):
                    all_targets.add(str(c["target"]))

    results = []
    unreachable = []

    for pb in playbooks:
        pid = pb.get("id")
        if pid == active_id:
            results.append({"playbook": pid, "reachable": True, "note": "현재 ACTIVE 출발 갈래"})
            continue

        at = pb.get("activation_trigger") or {}
        auto_conds = [c for c in (at.get("auto") or []) if isinstance(c, dict) and c.get("target") and c.get("level") is not None]
        if not auto_conds:
            # 이벤트 전용 조건만 있으면 도달 가능성 경로 검증 불가 → 불합격
            results.append({"playbook": pid, "reachable": False, "reason": f"{pid}: 자동 가격·지표 승격 조건(activation_trigger.auto)이 없어 도달 경로를 검증할 수 없어요."})
            unreachable.append(pid)
            continue

        # 가짜 경로 생성:
        # 1) 이 갈래의 승격 조건은 모두 만족하게 설정
        # 2) 다른 비-ACTIVE 갈래들의 승격 조건은 가능하면 불만족하게 회피
        # 3) ACTIVE 갈래의 킬 조건이 같은 목표를 공유하면 자연스레 같이 켜지고, 아니면 ACTIVE 킬도 병행해 승격 허용
        vals = dict(base_defaults)
        locked_targets = set()

        # 먼저 이 갈래의 승격 조건 값 설정
        max_days = 1
        for c in auto_conds:
            tgt = str(c["target"])
            vals[tgt] = _safe_margin_val(c.get("direction"), c["level"], trigger=True)
            locked_targets.add(tgt)
            max_days = max(max_days, int(c.get("days") or 1))

        # 다른 비-ACTIVE 갈래의 승격 조건은 회피(잠기지 않은 target만)
        for other in playbooks:
            oid = other.get("id")
            if oid in (active_id, pid):
                continue
            for c in ((other.get("activation_trigger") or {}).get("auto") or []):
                if not isinstance(c, dict) or not c.get("target") or c.get("level") is None:
                    continue
                tgt = str(c["target"])
                if tgt not in locked_targets:
                    vals[tgt] = _safe_margin_val(c.get("direction"), c["level"], trigger=False)

        # 시뮬레이션 날짜 생성 (평일 기준)
        total_d = max(sim_days, max_days + 3)
        start_d = dt.date(2027, 1, 4)
        sim_dates = []
        cur = start_d
        while len(sim_dates) < total_d:
            if cur.weekday() < 5:
                sim_dates.append(cur.isoformat())
            cur += dt.timedelta(days=1)

        # price_map · fred_map 합성
        price_map = {}
        fred_map = {}
        for tgt in all_targets:
            v = vals.get(tgt, 100.0)
            price_map[tgt] = [{"time": d, "open": v, "high": v, "low": v, "close": v, "volume": 1000000} for d in sim_dates]
            fred_map[tgt] = [{"t": d, "v": v} for d in sim_dates]
        # HY_OAS / BAMLH0A0HYM2 / US02Y / DGS2 별칭 동기화 (실제로 설정한 쪽 우선!)
        if "BAMLH0A0HYM2" in locked_targets:
            fred_map["HY_OAS"] = fred_map["BAMLH0A0HYM2"]
        elif "HY_OAS" in locked_targets:
            fred_map["BAMLH0A0HYM2"] = fred_map["HY_OAS"]
        if "US02Y" in locked_targets:
            fred_map["DGS2"] = fred_map["US02Y"]
            price_map["DGS2"] = price_map["US02Y"]
        elif "DGS2" in locked_targets:
            fred_map["US02Y"] = fred_map["DGS2"]
            price_map["US02Y"] = price_map["DGS2"]

        # 각 비-ACTIVE 갈래가 해당 경로에서 켜지는지 직접 판정 (combine: all/any 반영)
        activated_map = {}
        for cand_pb in playbooks:
            cid = cand_pb.get("id")
            if cid == active_id:
                continue
            cat = cand_pb.get("activation_trigger") or {}
            c_autos = [c for c in (cat.get("auto") or []) if isinstance(c, dict) and c.get("target") and c.get("level") is not None]
            if not c_autos:
                activated_map[cid] = False
                continue
            combine = str(cat.get("combine") or "all").lower()
            hits = []
            for c in c_autos:
                res_c = evaluate_condition(c, price_map, fred_map, {}, sim_dates[-1], published_at=sim_dates[0])
                hits.append(bool(res_c.get("triggered")))
            activated_map[cid] = all(hits) if combine == "all" else any(hits)

        # 이 갈래만 단독으로 켜지거나, 동시 점화 시 방어 우선 순위에서 이 갈래가 먼저 이기는지 확인
        won_first = False
        if activated_map.get(pid):
            others_on = [k for k, v in activated_map.items() if v and k != pid]
            if not others_on:
                won_first = True
            else:
                # 같은 날 복수 점화 시, 일수(days)가 더 짧아 먼저 켜지거나 타이브레이커에서 이겨야 함
                my_days = max(int(c.get("days") or 1) for c in auto_conds)
                beats_all = True
                for oid in others_on:
                    opb = next((x for x in playbooks if x.get("id") == oid), {})
                    o_autos = [c for c in ((opb.get("activation_trigger") or {}).get("auto") or []) if isinstance(c, dict)]
                    o_days = max((int(c.get("days") or 1) for c in o_autos), default=99)
                    if o_days <= my_days:
                        beats_all = False
                won_first = beats_all

        if won_first:
            results.append({"playbook": pid, "reachable": True, "sim_values": {k: vals[k] for k in sorted(locked_targets)}, "sim_days": total_d})
        else:
            other_on_list = [k for k, v in activated_map.items() if v and k != pid]
            reason = (
                f"{pid}: 가짜 경로에서 {pid}가 단독/우선 점화되지 못했어요 (점화={activated_map.get(pid)}, 먼저·동시 켜진 갈래={other_on_list})."
            )
            results.append({"playbook": pid, "reachable": False, "reason": reason, "activated_map": activated_map})
            unreachable.append(pid)

    return {
        "passed": (len(month_hits) == 0) and (len(unreachable) == 0),
        "month_bound_hits": month_hits,
        "unreachable_playbooks": unreachable,
        "results": results,
    }


# ==================== 2026-12-14 2-2: E3 직후 조건 관문 (Q24 · Q25 → gate_e3.json) ====================
Q24_MIN_SIGMA_DEFAULT = 0.5  # 임시값: 기준일 값과 문턱의 거리가 0.5σ 미만이면 실패
TARGET_ALIASES_Q24 = {
    "US02Y": ("US02Y", "DGS2", "us02y"),
    "DGS2": ("DGS2", "US02Y", "us02y"),
    "US10Y": ("US10Y", "DGS10", "us10y"),
    "DGS10": ("DGS10", "US10Y", "us10y"),
    "BAMLH0A0HYM2": ("BAMLH0A0HYM2", "HY_OAS", "hy_oas"),
    "HY_OAS": ("HY_OAS", "BAMLH0A0HYM2", "hy_oas"),
    "VIX": ("VIX", "vix"),
    "ICSA": ("ICSA", "icsa"),
    "UNRATE": ("UNRATE", "unrate"),
}


def _extract_series_and_snapshot_for_q24(q_doc: dict, price_map: dict = None, fred_map: dict = None, q_facts: dict = None):
    """Q24용 통합 price_map · fred_map · snapshot 단일값 사전 구축 (visual_snapshot 및 q_facts 폴백 지원)."""
    pm = {k: list(v) for k, v in (price_map or {}).items() if isinstance(v, list) and v}
    fm = {k: list(v) for k, v in (fred_map or {}).items() if isinstance(v, list) and v}
    single_vals = {}

    snap = (q_doc or {}).get("visual_snapshot") or {}
    for sym, rows in (snap.get("series") or {}).items():
        if not isinstance(rows, list) or not rows:
            continue
        if sym in FRED_DATE_TARGETS:
            if sym not in fm:
                fm[sym] = [{"t": str(r[0])[:10], "v": float(r[4] if len(r) >= 5 else r[1])} for r in rows if isinstance(r, list) and len(r) >= 2]
        elif sym not in pm:
            pm[sym] = [{"time": str(r[0])[:10], "close": float(r[4] if len(r) >= 5 else r[1])} for r in rows if isinstance(r, list) and len(r) >= 2]
    for sym, rec in (snap.get("rel") or {}).items():
        if isinstance(rec, dict) and rec.get("close") is not None:
            single_vals.setdefault(str(sym).upper(), float(rec["close"]))

    for src in (snap.get("macro_atlas"), (q_facts or {}).get("macro_atlas")):
        for it in ((src or {}).get("items") or []):
            if not isinstance(it, dict):
                continue
            iid = str(it.get("id") or "")
            if it.get("value") is not None:
                single_vals.setdefault(iid.lower(), float(it["value"]))
                single_vals.setdefault(iid.upper(), float(it["value"]))
                for fk in ATLAS_TO_FRED.get(iid, ()):
                    single_vals.setdefault(fk, float(it["value"]))
            hist = it.get("history") or []
            if hist:
                pts = [{"t": str(p["t"])[:10], "v": float(p["v"])} for p in hist if isinstance(p, dict) and p.get("t") and p.get("v") is not None]
                pts.sort(key=lambda x: x["t"])
                for fk in ATLAS_TO_FRED.get(iid, ()):
                    if len(pts) > len(fm.get(fk) or []):
                        fm[fk] = pts

    for src_mrs in ((q_doc or {}).get("macro_regime_snapshot"), (q_facts or {}).get("macro_regime_snapshot")):
        for it in ((src_mrs or {}).get("items") or []):
            if not isinstance(it, dict) or it.get("value") is None:
                continue
            iid = str(it.get("id") or "")
            v = float(it["value"])
            single_vals.setdefault(iid.lower(), v)
            single_vals.setdefault(iid.upper(), v)
            for fk in ATLAS_TO_FRED.get(iid, ()):
                single_vals.setdefault(fk, v)

    for sym, rec in ((q_facts or {}).get("ticker_rel_perf") or {}).items():
        if isinstance(rec, dict) and rec.get("close") is not None:
            single_vals.setdefault(str(sym).upper(), float(rec["close"]))
    return pm, fm, single_vals


def _is_post_activation_deactivation(cond: dict, pb_state: str, cond_kind: str) -> bool:
    """'켜진 뒤 해제' 조건으로 명시 표시된 비-ACTIVE 갈래의 킬 조건인지 확인해요."""
    if cond_kind != "kill_switch" or str(pb_state or "").upper() == "ACTIVE":
        return False
    if cond.get("after_activation") is True or cond.get("post_activation") is True:
        return True
    if str(cond.get("scope") or cond.get("mode") or "").lower() in ("post_activation", "after_activation", "deactivation_after_activation"):
        return True
    blob = " ".join(str(cond.get(k) or "") for k in ("note", "label", "description", "rule", "level_reason", "rationale"))
    return bool(re.search(r"켜진\s*뒤\s*해제|활성화\s*후\s*해제|발동\s*후\s*해제", blob))


def evaluate_q24_condition_distances(
    q_doc: dict,
    price_map: dict = None,
    fred_map: dict = None,
    q_facts: dict = None,
    market_date: str = None,
    sigma_min: float = Q24_MIN_SIGMA_DEFAULT,
) -> dict:
    """Q24 이미 충족 · 너무 가까움 검사:
    - 켜기(activation_trigger.auto)·킬(kill_switch.price/auto)·이정표(milestones.auto) 조건마다
      기준일 값과 문턱의 거리를 해당 지표의 20거래일 변동폭(표준편차 σ20)으로 측정.
    - 기준일에 이미 충족 → 실패 (단, 비-ACTIVE 갈래의 킬 조건에 '켜진 뒤 해제' 표시가 있으면 통과).
    - 거리 < sigma_min (기본 0.5σ) → 실패.
    - 바꾼 선(adjusted=True 또는 previous_level 존재)에 그 수준을 고른 이유 한 줄(level_reason/rationale/reason)이 없으면 실패.
    """
    meta = (q_doc or {}).get("meta") or {}
    snap = (q_doc or {}).get("visual_snapshot") or {}
    asof = str(
        market_date
        or snap.get("asof")
        or meta.get("draft_asof")
        or meta.get("published_at")
        or (q_facts or {}).get("market_date")
        or dt.date.today().isoformat()
    )[:10]

    pm, fm, single_vals = _extract_series_and_snapshot_for_q24(q_doc, price_map=price_map, fred_map=fred_map, q_facts=q_facts)
    axis_baskets = _build_axis_baskets(q_doc or {})
    fails = []
    rows = []

    for pb in ((q_doc or {}).get("playbooks") or []):
        if not isinstance(pb, dict):
            continue
        pid = str(pb.get("id") or "?")
        pstate = str(pb.get("state") or "STANDBY").upper()
        ks = pb.get("kill_switch") or {}
        at = pb.get("activation_trigger") or {}
        ms = pb.get("milestones") or {}
        cond_items = (
            [("kill_switch", "kill_switch.price", c) for c in (ks.get("price") or [])]
            + [("kill_switch", "kill_switch.auto", c) for c in (ks.get("auto") or [])]
            + [("activation_trigger", "activation_trigger.auto", c) for c in (at.get("auto") or [])]
            + [("milestone", "milestones.auto", c) for c in (ms.get("auto") or [])]
        )
        for ckind, cpath, c in cond_items:
            if not isinstance(c, dict) or not c.get("target") or c.get("level") is None:
                continue
            cid = str(c.get("id") or c.get("target"))
            tgt = str(c["target"])
            level = float(c["level"])
            direction = str(c.get("direction") or "below").lower()
            field_path = f"playbooks[{pid}].{cpath}[{cid}]"

            # 시계열 및 기준일 값 조회 (별칭 포함)
            series = []
            resolved_tgt = tgt
            for cand_t in TARGET_ALIASES_Q24.get(tgt, (tgt,)):
                s_try = _resolve_series(cand_t, pm, fm, axis_baskets, asof, published_at=None)
                if len(s_try) > len(series):
                    series = s_try
                    resolved_tgt = cand_t
            cur_val = series[-1][1] if series else None
            cur_date = series[-1][0] if series else asof
            if cur_val is None:
                for cand_t in TARGET_ALIASES_Q24.get(tgt, (tgt, tgt.upper(), tgt.lower())):
                    if cand_t in single_vals:
                        cur_val = single_vals[cand_t]
                        break

            # 바꾼 선의 근거 한 줄 필수 검사
            if c.get("adjusted") or c.get("previous_level") is not None:
                reason_txt = str(c.get("level_reason") or c.get("rationale") or c.get("reason") or "").strip()
                if not reason_txt:
                    fails.append({
                        "check": "Q24",
                        "field": field_path,
                        "sentence": "",
                        "kind": "missing_level_reason",
                        "reason": f"{pid} {cid}({tgt} {level})는 문턱을 바꾼 선인데 그 수준을 고른 이유 한 줄(level_reason)이 없어요",
                    })

            if cur_val is None:
                rows.append({
                    "playbook": pid, "kind": ckind, "id": cid, "target": tgt,
                    "direction": direction, "level": level, "current_value": None,
                    "sigma20": None, "distance_sigma": None, "already_met": False,
                    "post_activation_exempt": False, "status": "no_data",
                })
                continue

            already_met = _cond_hit(cur_val, level, direction)
            post_act_ok = _is_post_activation_deactivation(c, pstate, ckind)

            # 20거래일 변동폭(σ20) 기준 거리 계산
            vol_info = compute_volatility_threshold(resolved_tgt, 1, series, pm, axis_baskets, asof)
            sigma20 = vol_info.get("sigma20")
            dist_sigma = None
            if vol_info["kind"] == "rate_bp" and sigma20 and sigma20 > 0:
                dist_bp = abs(cur_val - level) * 100.0
                dist_sigma = round(dist_bp / sigma20, 3)
            elif vol_info["kind"] == "basket" and sigma20 and sigma20 > 0:
                dist_sigma = round(abs(cur_val - level) / sigma20, 3)
            elif vol_info["kind"] == "price_log" and vol_info.get("threshold") and vol_info["threshold"] > 0 and cur_val > 0 and level > 0:
                dist_log = abs(math.log(cur_val / level))
                dist_sigma = round(dist_log / vol_info["threshold"], 3)

            status = "pass"
            if already_met:
                if post_act_ok:
                    status = "exempt_post_activation"
                else:
                    status = "fail_already_met"
                    dir_kr = "이상" if direction == "above" else "이하"
                    fails.append({
                        "check": "Q24",
                        "field": field_path,
                        "sentence": "",
                        "kind": "already_met",
                        "playbook": pid,
                        "cond_id": cid,
                        "target": tgt,
                        "current_value": cur_val,
                        "level": level,
                        "distance_sigma": dist_sigma,
                        "reason": (
                            f"{pid} {cid}({tgt} {level} {dir_kr})가 기준일({cur_date}) 현재값 {cur_val}로 이미 충족돼 있어요"
                            + (" — '켜진 뒤 해제' 조건이면 after_activation 표시를 달거나 문턱을 다시 잡아야 해요" if ckind == "kill_switch" and pstate != "ACTIVE" else "")
                        ),
                    })
            elif dist_sigma is not None and dist_sigma < float(sigma_min):
                status = "fail_too_close"
                fails.append({
                    "check": "Q24",
                    "field": field_path,
                    "sentence": "",
                    "kind": "too_close",
                    "playbook": pid,
                    "cond_id": cid,
                    "target": tgt,
                    "current_value": cur_val,
                    "level": level,
                    "sigma20": sigma20,
                    "distance_sigma": dist_sigma,
                    "reason": f"{pid} {cid}({tgt} {level})가 기준일 값({cur_val})에서 {dist_sigma:.2f}σ 거리로 너무 가까워요(하한 {sigma_min}σ, σ20={sigma20}{vol_info.get('unit') or ''}) — 문턱을 옮기고 이유 한 줄(level_reason)을 적으세요",
                })

            rows.append({
                "playbook": pid, "state": pstate, "kind": ckind, "id": cid, "target": tgt,
                "direction": direction, "level": level, "current_value": round(cur_val, 4),
                "asof": cur_date, "sigma20": sigma20, "unit": vol_info.get("unit"),
                "distance_sigma": dist_sigma, "already_met": already_met,
                "post_activation_exempt": post_act_ok, "status": status,
            })

    return {"passed": len(fails) == 0, "asof": asof, "sigma_min": sigma_min, "conditions": rows, "fails": fails}


def _canonical_target(tgt: str) -> str:
    t = str(tgt or "").strip().upper()
    if t in ("DGS2", "US02Y"):
        return "US02Y"
    if t in ("DGS10", "US10Y"):
        return "US10Y"
    if t in ("HY_OAS", "BAMLH0A0HYM2"):
        return "BAMLH0A0HYM2"
    return t


def _intersect_interval(iv1, iv2):
    """두 구간 (lo, lo_inc, hi, hi_inc)의 교집합을 구해요. 공집합이면 None."""
    lo1, l1i, hi1, h1i = iv1
    lo2, l2i, hi2, h2i = iv2
    if lo1 > lo2:
        lo, li = lo1, l1i
    elif lo2 > lo1:
        lo, li = lo2, l2i
    else:
        lo, li = lo1, (l1i and l2i)
    if hi1 < hi2:
        hi, hi_i = hi1, h1i
    elif hi2 < hi1:
        hi, hi_i = hi2, h2i
    else:
        hi, hi_i = hi1, (h1i and h2i)
    if lo > hi:
        return None
    if lo == hi and not (li and hi_i):
        return None
    return (lo, li, hi, hi_i)


def _cond_interval(level: float, direction: str, want_hit: bool):
    """조건 hit / not-hit를 만족하는 구간 (lo, lo_inc, hi, hi_inc)."""
    d = str(direction or "below").lower()
    lv = float(level)
    if d == "above":
        # hit: v >= lv, not hit: v < lv
        return (lv, True, float("inf"), False) if want_hit else (float("-inf"), False, lv, False)
    # below: hit: v <= lv, not hit: v > lv
    return (float("-inf"), False, lv, True) if want_hit else (lv, False, float("inf"), False)


def _pick_witness_in_interval(iv, default_val: float = None) -> float:
    lo, li, hi, hi_i = iv
    if math.isfinite(lo) and math.isfinite(hi):
        return round((lo + hi) / 2.0, 4)
    if default_val is not None:
        in_lo = (default_val >= lo) if li else (default_val > lo)
        in_hi = (default_val <= hi) if hi_i else (default_val < hi)
        if in_lo and in_hi:
            return round(default_val, 4)
    if math.isfinite(lo):
        step = max(abs(lo) * 0.05, 0.25)
        return round(lo + step, 4)
    if math.isfinite(hi):
        step = max(abs(hi) * 0.05, 0.25)
        return round(hi - step, 4)
    return round(default_val if default_val is not None else 100.0, 4)


def _fmt_interval(iv) -> str:
    lo, li, hi, hi_i = iv
    l_br = "[" if li else "("
    r_br = "]" if hi_i else ")"
    l_s = "-∞" if not math.isfinite(lo) else f"{lo:g}"
    r_s = "+∞" if not math.isfinite(hi) else f"{hi:g}"
    return f"{l_br}{l_s}, {r_s}{r_br}"


def _pb_requires_suspended(pb: dict, other_id: str) -> bool:
    at = (pb or {}).get("activation_trigger") or {}
    req_s = at.get("requires_suspended") or []
    if isinstance(req_s, str):
        req_s = [req_s]
    if str(other_id).upper() in {str(x).upper() for x in req_s}:
        return True
    for ev in (at.get("event") or []):
        blob = json.dumps(ev, ensure_ascii=False)
        if f"{other_id} SUSPENDED" in blob.upper() or f"{other_id} 종료" in blob:
            return True
    return False


def _solve_joint_constraints(cond_specs: list):
    """[(canon_target, level, direction, want_hit), ...]의 공통 허용 구간 dict 반환. 불능이면 None."""
    ivs = {}
    for tgt, lv, d, want_hit in cond_specs:
        iv = _cond_interval(lv, d, want_hit)
        if tgt not in ivs:
            ivs[tgt] = iv
        else:
            merged = _intersect_interval(ivs[tgt], iv)
            if merged is None:
                return None
            ivs[tgt] = merged
    return ivs


def _activation_branches(pb: dict) -> list:
    """activation_trigger.auto를 combine(all|any)에 따라 분기 목록으로 전개해요."""
    at = (pb or {}).get("activation_trigger") or {}
    autos = [c for c in (at.get("auto") or []) if isinstance(c, dict) and c.get("target") and c.get("level") is not None]
    if not autos:
        return []
    comb = str(at.get("combine") or "all").lower()
    if comb == "any":
        return [[(_canonical_target(c["target"]), float(c["level"]), c.get("direction", "below"), True)] for c in autos]
    return [[(_canonical_target(c["target"]), float(c["level"]), c.get("direction", "below"), True) for c in autos]]


def _not_killed_specs(pb: dict) -> list:
    ks = (pb or {}).get("kill_switch") or {}
    conds = [c for c in list(ks.get("price") or []) + list(ks.get("auto") or []) if isinstance(c, dict) and c.get("target") and c.get("level") is not None]
    return [(_canonical_target(c["target"]), float(c["level"]), c.get("direction", "below"), False) for c in conds]


def _verify_witness_via_d3(pb1: dict, pb2: dict, witness_vals: dict, pb1_is_active: bool) -> bool:
    """D3 도달 가능성 경로(evaluate_condition)로 증인 상태에서 두 갈래가 동시에 켜질 수 있는지 교차 검증해요."""
    sim_dates = []
    cur = dt.date(2027, 1, 4)
    while len(sim_dates) < 10:
        if cur.weekday() < 5:
            sim_dates.append(cur.isoformat())
        cur += dt.timedelta(days=1)

    all_t = set(witness_vals.keys())
    for pb in (pb1, pb2):
        for grp in ((pb.get("kill_switch") or {}).get("price") or [], (pb.get("kill_switch") or {}).get("auto") or [], (pb.get("activation_trigger") or {}).get("auto") or []):
            for c in grp:
                if isinstance(c, dict) and c.get("target"):
                    all_t.add(_canonical_target(c["target"]))

    price_map, fred_map = {}, {}
    for ct in all_t:
        v = float(witness_vals.get(ct, 100.0))
        bars = [{"time": d, "open": v, "high": v, "low": v, "close": v, "volume": 1000000} for d in sim_dates]
        fpts = [{"t": d, "v": v} for d in sim_dates]
        for alias in TARGET_ALIASES_Q24.get(ct, (ct,)):
            price_map[alias] = bars
            fred_map[alias] = fpts

    def _is_killed(pb):
        ks = pb.get("kill_switch") or {}
        for c in list(ks.get("price") or []) + list(ks.get("auto") or []):
            if isinstance(c, dict) and c.get("target") and c.get("level") is not None:
                res = evaluate_condition(c, price_map, fred_map, {}, sim_dates[-1], published_at=sim_dates[0])
                if res.get("triggered"):
                    return True
        return False

    def _is_activated(pb):
        at = pb.get("activation_trigger") or {}
        autos = [c for c in (at.get("auto") or []) if isinstance(c, dict) and c.get("target") and c.get("level") is not None]
        if not autos:
            return False
        comb = str(at.get("combine") or "all").lower()
        hits = [bool(evaluate_condition(c, price_map, fred_map, {}, sim_dates[-1], published_at=sim_dates[0]).get("triggered")) for c in autos]
        return all(hits) if comb == "all" else any(hits)

    if pb1_is_active:
        return (not _is_killed(pb1)) and _is_activated(pb2) and (not _is_killed(pb2))
    return _is_activated(pb1) and (not _is_killed(pb1)) and _is_activated(pb2) and (not _is_killed(pb2))


def evaluate_q25_simultaneous_activation(q_doc: dict) -> dict:
    """Q25 동시 켜짐 검사:
    금리 방향 전제(HAWKISH_RATES vs DOVISH_RATES)가 반대인 두 갈래가
    한 시장 상태에서 함께 ACTIVE(또는 ACTIVE 유지 + 반대 갈래 동시 점화)될 수 있는 겹침 구간이 있으면 실패."""
    playbooks = [p for p in ((q_doc or {}).get("playbooks") or []) if isinstance(p, dict) and p.get("id")]
    active_pb = next((p for p in playbooks if str(p.get("state") or "").upper() == "ACTIVE"), None)
    active_id = active_pb.get("id") if active_pb else None

    def _rate_side(pb):
        r = str(((pb.get("macro_premise") or {}).get("premise_tags") or {}).get("rates") or "").upper()
        if r in HAWKISH_RATES:
            return "HAWKISH"
        if r in DOVISH_RATES:
            return "DOVISH"
        return "NEUTRAL"

    defaults = {"US02Y": 4.60, "US10Y": 4.70, "BAMLH0A0HYM2": 3.76, "VIX": 22.0, "SMH": 430.0, "SPY": 700.0}
    fails = []
    overlaps = []

    for i in range(len(playbooks)):
        for j in range(i + 1, len(playbooks)):
            p1, p2 = playbooks[i], playbooks[j]
            s1, s2 = _rate_side(p1), _rate_side(p2)
            if not ((s1 == "HAWKISH" and s2 == "DOVISH") or (s1 == "DOVISH" and s2 == "HAWKISH")):
                continue
            id1, id2 = p1["id"], p2["id"]
            p1_act = (id1 == active_id)
            p2_act = (id2 == active_id)

            # ACTIVE가 있으면 (active_pb, other_pb) 순으로 정렬
            if p2_act and not p1_act:
                p1, p2 = p2, p1
                id1, id2 = id2, id1
                s1, s2 = s2, s1
                p1_act = True

            if p1_act:
                if _pb_requires_suspended(p2, id1):
                    continue
                nk1 = _not_killed_specs(p1)
                nk2 = _not_killed_specs(p2)
                for b2 in _activation_branches(p2):
                    ivs = _solve_joint_constraints(nk1 + b2 + nk2)
                    if ivs is None:
                        continue
                    witness = {k: _pick_witness_in_interval(v, defaults.get(k)) for k, v in ivs.items()}
                    if _verify_witness_via_d3(p1, p2, witness, pb1_is_active=True):
                        zone_str = ", ".join(f"{k}∈{_fmt_interval(v)}" for k, v in sorted(ivs.items()))
                        overlaps.append({
                            "pair": [id1, id2],
                            "kind": "active_plus_opposite_trigger",
                            "rates_sides": {id1: s1, id2: s2},
                            "intervals": {k: _fmt_interval(v) for k, v in sorted(ivs.items())},
                            "witness": witness,
                        })
                        fails.append({
                            "check": "Q25",
                            "field": f"playbooks[{id1},{id2}].overlap",
                            "sentence": zone_str,
                            "pair": [id1, id2],
                            "witness": witness,
                            "reason": (
                                f"금리 방향 전제가 반대인 {id1}({s1} · ACTIVE)과 {id2}({s2})가 동시 ACTIVE 구간({zone_str}; 예: {witness})에서 함께 켜질 수 있어요 "
                                f"— {id2} 켜기 선을 {id1} 킬 선 밖으로 분리하거나 {id1} SUSPENDED 조건을 넣으세요"
                            ),
                        })
                        break
            else:
                if _pb_requires_suspended(p1, id2) or _pb_requires_suspended(p2, id1):
                    continue
                nk1 = _not_killed_specs(p1)
                nk2 = _not_killed_specs(p2)
                found_pair = False
                for b1 in _activation_branches(p1):
                    if found_pair:
                        break
                    for b2 in _activation_branches(p2):
                        ivs = _solve_joint_constraints(b1 + nk1 + b2 + nk2)
                        if ivs is None:
                            continue
                        witness = {k: _pick_witness_in_interval(v, defaults.get(k)) for k, v in ivs.items()}
                        if _verify_witness_via_d3(p1, p2, witness, pb1_is_active=False):
                            zone_str = ", ".join(f"{k}∈{_fmt_interval(v)}" for k, v in sorted(ivs.items()))
                            overlaps.append({
                                "pair": [id1, id2],
                                "kind": "two_opposite_triggers_overlap",
                                "rates_sides": {id1: s1, id2: s2},
                                "intervals": {k: _fmt_interval(v) for k, v in sorted(ivs.items())},
                                "witness": witness,
                            })
                            fails.append({
                                "check": "Q25",
                                "field": f"playbooks[{id1},{id2}].overlap",
                                "sentence": zone_str,
                                "pair": [id1, id2],
                                "witness": witness,
                                "reason": (
                                    f"금리 방향 전제가 반대인 {id1}({s1})과 {id2}({s2})가 한 상태({zone_str}; 예: {witness})에서 동시에 켜질 수 있어요 "
                                    "— 두 갈래의 켜기/킬 문턱을 비중복으로 분리하세요"
                                ),
                            })
                            found_pair = True
                            break

    return {"passed": len(fails) == 0, "overlaps": overlaps, "fails": fails}


def run_e3_condition_gate(
    q_doc: dict,
    price_map: dict = None,
    fred_map: dict = None,
    q_facts: dict = None,
    market_date: str = None,
    sigma_min: float = Q24_MIN_SIGMA_DEFAULT,
) -> dict:
    """2026-12-14 2-2: E3 직후 조건 관문 (Q24 이미 충족/너무 가까움 + Q25 동시 켜짐) 종합 결과 → gate_e3.json."""
    q24 = evaluate_q24_condition_distances(
        q_doc, price_map=price_map, fred_map=fred_map, q_facts=q_facts,
        market_date=market_date, sigma_min=sigma_min,
    )
    q25 = evaluate_q25_simultaneous_activation(q_doc)
    all_fails = list(q24.get("fails") or []) + list(q25.get("fails") or [])
    return {
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "asof": q24.get("asof"),
        "sigma_min": sigma_min,
        "passed": (len(all_fails) == 0),
        "q24_passed": bool(q24.get("passed")),
        "q25_passed": bool(q25.get("passed")),
        "q24_fail_count": len(q24.get("fails") or []),
        "q25_fail_count": len(q25.get("fails") or []),
        "condition_distances": q24.get("conditions") or [],
        "overlap_zones": q25.get("overlaps") or [],
        "failures": all_fails,
    }


# ==================== 2026-12-14 잠금·등록·v1 채점·데일리 끝 줄·주간 연동 ====================

def build_quarterly_registry(q_doc: dict) -> dict:
    """잠금 시 장부에 등록할 4갈래 기계 조건(AUTO·EVENT) + 큰 예측 3개(EVENT) + 해부 폐기선(PANW·FTNT 2단계)을 정리해요."""
    playbooks_reg = []
    for pb in (q_doc.get("playbooks") or []):
        if not isinstance(pb, dict):
            continue
        ks = pb.get("kill_switch") or {}
        at = pb.get("activation_trigger") or {}
        ms = pb.get("milestones") or {}
        playbooks_reg.append({
            "id": pb.get("id"),
            "state": pb.get("state"),
            "probability": pb.get("probability"),
            "kill_switch": {
                "auto": list(ks.get("price") or []) + list(ks.get("auto") or []),
                "event": list(ks.get("event") or []),
            },
            "activation_trigger": {
                "combine": at.get("combine"),
                "auto": list(at.get("auto") or []),
                "event": list(at.get("event") or []),
            },
            "milestones": {
                "auto": list(ms.get("auto") or []),
                "event": list(ms.get("event") or []),
            },
        })

    big_preds_reg = []
    for bp in (q_doc.get("big_predictions") or []):
        if not isinstance(bp, dict):
            continue
        big_preds_reg.append({
            "id": bp.get("id"),
            "ticker": bp.get("ticker"),
            "metric": bp.get("metric"),
            "threshold": bp.get("threshold"),
            "direction": bp.get("direction"),
            "check_by": bp.get("check_by"),
            "source": bp.get("source") or bp.get("source_event"),
            "definition": bp.get("definition") or bp.get("metric"),
        })

    dis_kills = []
    for d in (q_doc.get("dissections") or []):
        if not isinstance(d, dict) or not d.get("kill_line"):
            continue
        dis_kills.append({
            "ticker": d.get("ticker"),
            "name": d.get("name"),
            "kind": d.get("dissection_kind") or d.get("kind"),
            "kill_line": d.get("kill_line"),
            "kill_watch": d.get("kill_watch"),
        })

    return {
        "quarter": (q_doc.get("meta") or {}).get("quarter") or q_doc.get("quarter"),
        "revision": (q_doc.get("meta") or {}).get("revision"),
        "lock_sha256": (q_doc.get("meta") or {}).get("lock_sha256"),
        "playbooks": playbooks_reg,
        "big_predictions": big_preds_reg,
        "dissection_kills": dis_kills,
    }


def evaluate_superseded_v1(
    q_doc: dict,
    active_state: dict,
    price_map: dict,
    fred_map: dict,
    market_date: str,
) -> list:
    """개정 이력(meta.superseded[])에 보관된 옛 판(v1) 조건을 만기까지 계속 채점해요."""
    sup_list = ((q_doc.get("meta") or {}).get("superseded") or [])
    if not sup_list:
        return []
    prev_by_rev = {
        str(x.get("revision") or ""): x
        for x in (active_state.get("superseded_results") or [])
        if isinstance(x, dict)
    }
    axis_baskets = _build_axis_baskets(q_doc)
    out = []
    for sup in sup_list:
        if not isinstance(sup, dict):
            continue
        rev = str(sup.get("revision") or "v1")
        prev = prev_by_rev.get(rev) or {}
        prev_ms = dict(prev.get("milestones") or {})
        base_d = str(sup.get("base_asof") or "2026-12-11")[:10]
        # 결정 6(2026-12-14 분기 개정 v2.1): 개정에서 근거 없는 조건이라 뺀 아이디는 옛 판에서도 채점하지 않아요.
        retired_ids = {str(x) for x in (sup.get("retired_ids") or []) if x}
        retired_note = str(sup.get("retired_note") or RETIRED_NOTE_DEFAULT)
        ks_res = {}
        at_res = {}
        ms_res = {}
        retired_res = {}
        for pb in (sup.get("playbooks_conditions") or []):
            if not isinstance(pb, dict):
                continue
            pid = pb.get("id") or ""
            ks = pb.get("kill_switch") or {}
            at = pb.get("activation_trigger") or {}
            ms = pb.get("milestones") or {}
            for cond in list(ks.get("price") or []) + list(ks.get("auto") or []) + list(at.get("auto") or []) + list(ms.get("auto") or []):
                cid = cond.get("id")
                if cid and cid in retired_ids:
                    retired_res[cid] = {"id": cid, "playbook": pid, "target": cond.get("target"), "level": cond.get("level"), "note": retired_note}
            for cond in list(ks.get("price") or []) + list(ks.get("auto") or []):
                cid = cond.get("id")
                if cid and cid not in retired_ids:
                    ks_res[cid] = evaluate_condition(cond, price_map, fred_map, axis_baskets, market_date, published_at=base_d)
            for cond in (at.get("auto") or []):
                cid = cond.get("id")
                if cid and cid not in retired_ids:
                    at_res[cid] = evaluate_condition(cond, price_map, fred_map, axis_baskets, market_date, published_at=base_d)
            for cond in (ms.get("auto") or []):
                cid = cond.get("id")
                if cid and cid not in retired_ids:
                    ms_res[cid] = grade_milestone(cond, prev_ms.get(cid), price_map, fred_map, axis_baskets, market_date, base_d)
        out.append({
            "revision": rev,
            "published_at": sup.get("published_at"),
            "superseded_at": sup.get("superseded_at"),
            "last_evaluated": market_date,
            "kill_switch": ks_res,
            "activation_trigger": at_res,
            "milestones": ms_res,
            "retired": retired_res,
        })
    return out


RETIRED_NOTE_DEFAULT = "근거 없는 조건이라 12/14 개정에서 뺐어요"


def _basket_1d_excess_median(tks: list, price_map: dict, market_date: str):
    """특정 기준일(market_date)의 바구니 1거래일 수익률 중앙값 − SPY 1일 수익률(%p) 계산."""
    spy = _spy_map(price_map, market_date)
    spy_dates = sorted(spy.keys())
    if len(spy_dates) < 2 or market_date not in spy:
        return None
    idx = spy_dates.index(market_date)
    if idx < 1:
        return None
    prev_d = spy_dates[idx - 1]
    spy_r1 = (spy[market_date] / spy[prev_d] - 1.0) * 100.0
    rets = []
    for tk in tks:
        bars = (price_map or {}).get(tk) or []
        m = {b["time"][:10]: float(b["close"]) for b in bars if b.get("time") and b["time"][:10] <= market_date and b.get("close")}
        if market_date in m and prev_d in m and m[prev_d] > 0:
            rets.append((m[market_date] / m[prev_d] - 1.0) * 100.0)
    if not rets:
        return None
    return round(statistics.median(rets) - spy_r1, 2)


def compute_daily_quarterly_line(
    q_doc: dict,
    active_state: dict,
    price_map: dict,
    market_date: str,
    killed_now: dict = None,
) -> dict:
    """데일리 본문 확정 뒤 붙이는 끝 채점 1줄: '오늘 시장은 분기 베팅을 지지 / 반박 / 중립 + 근거 숫자 1개'.
    내부 상태 코드(BASE·ACTIVE 등)는 화면 문구에 쓰지 않아요."""
    killed_now = killed_now or {}
    active_id = active_state.get("active_id")
    basket_tks = _get_active_basket_tickers(q_doc, active_id or ((q_doc.get("header") or {}).get("active_playbook") or "BASE"))
    tks_txt = "·".join(basket_tks) if basket_tks else "베팅 바구니"

    # 1) 오늘 킬 스위치 발동 또는 북극성 보류
    if active_id is None or killed_now:
        k_res = next(iter(killed_now.values()), None)
        if k_res and k_res.get("current_value") is not None:
            val = k_res["current_value"]
            tgt = k_res.get("target") or "기준 지표"
            line = f"오늘 시장은 분기 베팅을 반박해요 · {tgt}가 {val}로 경계선을 건드렸어요."
            return {"asof": market_date, "verdict": "반박", "line": line, "metric_label": tgt, "metric_value": val}
        line = "오늘 시장은 분기 베팅을 반박해요 · 기준선 이탈로 북극성이 보류(0%) 상태예요."
        return {"asof": market_date, "verdict": "반박", "line": line, "metric_label": "북극성", "metric_value": 0}

    # 2) 합리화 경보 발동 중
    rat = active_state.get("rationalization_alert") or {}
    if rat.get("triggered") and rat.get("latest_ex_spy_pp") is not None:
        ex_cum = float(rat["latest_ex_spy_pp"])
        line = f"오늘 시장은 분기 베팅을 반박해요 · 발행 이후 {tks_txt} 중앙값이 SPY 대비 {ex_cum:+.2f}%p예요."
        return {"asof": market_date, "verdict": "반박", "line": line, "metric_label": "발행 후 SPY 대비", "metric_value": ex_cum}

    # 3) 당일 바구니 1일 초과수익 중앙값 기준 지지 / 반박 / 중립
    ex_1d = _basket_1d_excess_median(basket_tks, price_map, market_date)
    if ex_1d is not None:
        if ex_1d >= 0.5:
            verdict = "지지"
            line = f"오늘 시장은 분기 베팅을 지지해요 · {tks_txt} 중앙값이 SPY보다 {ex_1d:+.2f}%p 앞섰어요."
        elif ex_1d <= -0.5:
            verdict = "반박"
            line = f"오늘 시장은 분기 베팅을 반박해요 · {tks_txt} 중앙값이 SPY보다 {ex_1d:+.2f}%p 뒤처졌어요."
        else:
            verdict = "중립"
            line = f"오늘 시장은 분기 베팅에 중립이에요 · {tks_txt} 중앙값이 SPY 대비 {ex_1d:+.2f}%p로 팽팽했어요."
        return {"asof": market_date, "verdict": verdict, "line": line, "metric_label": "1일 SPY 대비 중앙값", "metric_value": ex_1d}

    # 4) 폴백: 가장 가까운 근접 경보 거리 숫자 1개
    near_top = active_state.get("daily_top_near_alerts") or []
    if near_top:
        n0 = near_top[0]
        d_txt = n0.get("distance_display") or f"{n0.get('distance_pct', 0):+.2f}%"
        line = f"오늘 시장은 분기 베팅에 중립이에요 · {n0.get('target')}가 문턱까지 {d_txt} 남았어요."
        return {"asof": market_date, "verdict": "중립", "line": line, "metric_label": n0.get("target"), "metric_value": n0.get("current_value")}

    return {"asof": market_date, "verdict": "중립", "line": "오늘 시장은 분기 베팅에 중립이에요 · 기준일 SPY 대비 변동 0.00%p예요.", "metric_label": "SPY 대비", "metric_value": 0.0}


def _iter_due_quarterly_events(q_doc: dict, asof: str) -> list:
    """만기(check_by)가 asof 이하로 도래한 모든 분기 EVENT(큰 예측 + 플레이북 EVENT)를 수집해요."""
    out = []
    for bp in (q_doc.get("big_predictions") or []):
        cb = str(bp.get("check_by") or "")[:10]
        if cb and cb <= asof:
            out.append({"id": bp.get("id"), "kind": "big_prediction", "check_by": cb, "what": bp.get("statement") or bp.get("metric")})
    for pb in (q_doc.get("playbooks") or []):
        pid = pb.get("id")
        for sec in ("kill_switch", "activation_trigger", "milestones"):
            for ev in ((pb.get(sec) or {}).get("event") or []):
                cb = str(ev.get("check_by") or "")[:10]
                if cb and cb <= asof:
                    out.append({"id": ev.get("id"), "kind": f"{pid}.{sec}", "check_by": cb, "what": ev.get("what")})
    return out


def apply_weekly_quarterly_update(
    q_doc: dict,
    active_state: dict,
    weekly_q_review: dict,
    asof: str,
    ledger_claims: list = None,
    dry_run: bool = False,
):
    """주간 별도 단계:
    1) 4갈래 확률 재채점 (합 100, 한 주 ±10%p 상한 — 킬·승격 발동 주 예외) → probability_history[] 적재
    2) 만기 도래 EVENT(큰 예측 포함) 1차 출처 채점 (적중 / 빗나감 / 미확인 · 출처 주소 필수, 미확인은 적중 제외)
    3) 합리화 경보 발동 시 확률 하향 또는 만기 4주 이내 채점 가능 주장 등록 의무 검증
    돌려주는 값: (ok: bool, errors: list[str], updated_state: dict).
    """
    st = copy.deepcopy(active_state)
    errors = []
    pbs = [p for p in (q_doc.get("playbooks") or []) if isinstance(p, dict) and p.get("id")]
    pb_ids = [p["id"] for p in pbs]
    old_probs = dict(st.get("current_probabilities") or {p["id"]: p.get("probability", 0) for p in pbs})

    rev = weekly_q_review or {}
    new_probs = rev.get("probabilities")
    if not isinstance(new_probs, dict) or set(new_probs.keys()) != set(pb_ids):
        errors.append(f"4갈래 확률 키({pb_ids})가 모두 있어야 해요")
        return False, errors, st

    try:
        num_probs = {k: float(new_probs[k]) for k in pb_ids}
    except Exception:
        errors.append("확률 값이 숫자가 아니에요")
        return False, errors, st

    if abs(sum(num_probs.values()) - 100.0) > 1e-6:
        errors.append(f"네 갈래 확률 합이 {sum(num_probs.values())}이에요(반드시 100이어야 해요)")

    # 킬·승격 발동 주인지 확인 (최근 7일 이내 events에 킬·승격 포함 여부)
    try:
        asof_d = dt.date.fromisoformat(asof[:10])
        week_start = (asof_d - dt.timedelta(days=6)).isoformat()
    except Exception:
        week_start = asof[:10]
    week_events = [
        e for e in (st.get("events") or [])
        if week_start <= str(e.get("date") or "")[:10] <= asof[:10]
        and any(kw in str(e.get("what") or "") for kw in ("킬", "승격", "SUSPENDED", "ACTIVE"))
    ]
    has_switch_event = len(week_events) > 0

    deltas = {}
    for k in pb_ids:
        d = round(num_probs[k] - float(old_probs.get(k, 0)), 2)
        deltas[k] = d
        if (not has_switch_event) and abs(d) > WEEKLY_PROB_MOVE_LIMIT + 1e-9:
            errors.append(f"{k} 주간 확률 변동폭 {d:+.1f}%p가 상한(±{WEEKLY_PROB_MOVE_LIMIT:.0f}%p)을 넘었어요(킬·승격 발동 주가 아님)")

    # 만기 지난 EVENT 채점 검증
    due_events = _iter_due_quarterly_events(q_doc, asof[:10])
    ev_grades_in = rev.get("event_grades") or []
    ev_by_id = {str(x.get("id") or ""): x for x in ev_grades_in if isinstance(x, dict) and x.get("id")}
    existing_ev_results = dict(st.get("event_results") or {})
    VALID_EV_STATUS = ("적중", "빗나감", "미확인")

    for dev in due_events:
        eid = dev["id"]
        if eid in existing_ev_results and existing_ev_results[eid].get("status") in ("적중", "빗나감"):
            continue
        g = ev_by_id.get(eid)
        if not g:
            errors.append(f"만기가 지난 EVENT({eid}, {dev['check_by']}) 채점이 빠졌어요")
            continue
        st_val = str(g.get("status") or "").strip()
        if st_val not in VALID_EV_STATUS:
            errors.append(f"EVENT({eid}) 채점 상태 '{st_val}'가 잘못됐어요(적중/빗나감/미확인만 허용)")
        src_url = str(g.get("source_url") or "").strip()
        if not re.match(r"^https?://\S+", src_url):
            errors.append(f"EVENT({eid}) 채점에는 1차 출처 주소(http/https URL)가 필수예요")

    for eid, g in ev_by_id.items():
        st_val = str(g.get("status") or "").strip()
        if st_val not in VALID_EV_STATUS:
            errors.append(f"EVENT({eid}) 채점 상태 '{st_val}' 오류")
        src_url = str(g.get("source_url") or "").strip()
        if st_val in ("적중", "빗나감") and not re.match(r"^https?://\S+", src_url):
            errors.append(f"EVENT({eid}) 채점에는 출처 주소(http/https URL)가 필수예요")
        existing_ev_results[eid] = {
            "id": eid,
            "status": st_val,
            "source_url": src_url,
            "actual": g.get("actual"),
            "graded_at": asof[:10],
            "note": g.get("note") or "",
        }

    # 합리화 경보 의무 검사
    rat = st.get("rationalization_alert") or {}
    active_id = st.get("active_id")
    rat_checked = {"triggered": bool(rat.get("triggered")), "satisfied": True, "mode": "해당 없음"}
    if rat.get("triggered"):
        lowered = bool(active_id and num_probs.get(active_id, 0) < float(old_probs.get(active_id, 0)))
        # 만기 4주(28일) 이내 채점 가능한 주장 확인
        max_exp = (dt.date.fromisoformat(asof[:10]) + dt.timedelta(days=28)).isoformat()
        cand_claims = list(ledger_claims or []) + list(rev.get("rationalization_claims") or [])
        has_4w_claim = any(
            isinstance(c, dict)
            and str(c.get("made_at") or "")[:10] == asof[:10]
            and str(c.get("expires") or "")[:10]
            and asof[:10] < str(c.get("expires") or "")[:10] <= max_exp
            and c.get("ticker") and c.get("level") is not None and c.get("direction") in ("above", "below")
            for c in cand_claims
        )
        if not (lowered or has_4w_claim):
            rat_checked["satisfied"] = False
            rat_checked["mode"] = "미이행"
            errors.append("합리화 경보가 켜져 있어요: 확률을 내리거나 '왜 가격이 틀렸다고 보는지' 만기 4주 이내 채점 가능한 주장을 장부에 올려야 해요")
        else:
            rat_checked["mode"] = "확률 하향" if lowered else "4주 이내 주장 등록"

    if errors:
        return False, errors, st

    if dry_run:
        return True, [], st

    int_probs = {k: (int(v) if float(v).is_integer() else round(v, 2)) for k, v in num_probs.items()}
    st["current_probabilities"] = int_probs
    hist = st.setdefault("probability_history", [])
    hist_entry = {"date": asof[:10], **int_probs, "note": rev.get("rationale") or "주간 확률 재채점"}
    hist = [h for h in hist if str(h.get("date") or "")[:10] != asof[:10]]
    hist.append(hist_entry)
    hist.sort(key=lambda x: str(x.get("date") or ""))
    st["probability_history"] = hist

    # 미확인은 적중으로 세지 않음
    ev_vals = list(existing_ev_results.values())
    ev_hit = sum(1 for x in ev_vals if x.get("status") == "적중")
    ev_miss = sum(1 for x in ev_vals if x.get("status") == "빗나감")
    ev_unk = sum(1 for x in ev_vals if x.get("status") == "미확인")
    st["event_results"] = existing_ev_results
    st["event_scorecard"] = {
        "total": len(ev_vals),
        "hit": ev_hit,
        "miss": ev_miss,
        "unknown": ev_unk,
        "hit_rate_pct": round((ev_hit / len(ev_vals)) * 100.0, 1) if ev_vals else None,
    }
    st["weekly_review_latest"] = {
        "asof": asof[:10],
        "prev_probabilities": old_probs,
        "new_probabilities": int_probs,
        "deltas": deltas,
        "has_switch_event": has_switch_event,
        "rationale": rev.get("rationale") or "",
        "rationalization_checked": rat_checked,
    }
    return True, [], st
