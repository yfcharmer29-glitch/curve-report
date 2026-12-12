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

# 동률 타이브레이커: 방어 우선 (STRESS > BASE > PIVOT) — 사용자 12/12 확정
TIE_PRIORITY = {"STRESS": 3, "BASE": 2, "PIVOT": 1}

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
            for fk in ATLAS_TO_FRED.get(iid, ()):
                if len(pts) >= len(out.get(fk) or []):
                    out[fk] = pts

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
    pub = meta.get("published_at")
    init_date = pub or meta.get("draft_asof") or dt.date.today().isoformat()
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


def _build_axis_baskets(q_doc: dict) -> dict:
    baskets = {}
    for p in (q_doc.get("playbooks") or []):
        for ax in (p.get("long_axes") or []):
            aid = ax.get("axis_id")
            if aid and ax.get("basket"):
                baskets[aid] = list(ax["basket"])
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
        series_win = [(d, v) for d, v in series if d > published_at]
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
    spy = _spy_map(price_map, market_date)
    if not spy or not pub:
        out["reason"] = "SPY 시세 또는 발행일 없음"
        return out

    spy_dates = sorted(spy.keys())
    pub_dates = [d for d in spy_dates if d <= pub]
    if not pub_dates:
        out["reason"] = "발행일 기준 SPY 종가 없음"
        return out
    base_date = pub_dates[-1]
    after_dates = [d for d in spy_dates if d > base_date and d <= market_date]
    trading_days_since = len(after_dates)
    out["trading_days_since"] = trading_days_since

    active_pb = next((p for p in (q_doc.get("playbooks") or []) if p.get("id") == active_id), None)
    basket_tks = []
    for ax in ((active_pb or {}).get("long_axes") or []):
        for tk in (ax.get("basket") or []):
            if tk not in basket_tks:
                basket_tks.append(tk)
    if not basket_tks:
        out["reason"] = "ACTIVE long_axes 바구니 종목 없음"
        return out

    ex_series = [(d, v) for d, v in _basket_excess_series(basket_tks, price_map, market_date, pub) if d > base_date]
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
            res = evaluate_condition(cond, price_map, fred_map or {}, axis_baskets, market_date, published_at=pub)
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
            res = evaluate_condition(cond, price_map, fred_map or {}, axis_baskets, market_date, published_at=pub)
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
            ms_results[cid] = grade_milestone(cond, ms_results.get(cid), price_map, fred_map or {}, axis_baskets, market_date, pub)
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
