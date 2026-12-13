"""분기 전망 v2.4 넓은 후보(B) · 갈래 민감도 · 놓친 승자(D1 공용 `missed.py`) 모듈.

원칙 (지시서 3-1, 3-9):
  - 모집단은 반드시 `tv_scan.scan_liquidity_rows`(시총 50억$, 거래대금 5천만$)만 사용한다.
    (`scan_rows`의 시총 600위·거래량 50만 컷을 쓰지 않는다.)
  - 설비투자는 걸러 내지 않는다.
  - 한 출처에서 최대 6개, 전체 18~30개.
  - 비교군이 5개 미만이거나 시총이 5,000억 달러를 넘으면 초대형 비교군(시총 상위 10)을 쓴다.
  - 반응 판정('미반영' / '되돌림' / '이미 반영')은 Python이 고정한다.
  - 놓친 승자 계산은 `main`의 `scripts/missed.py`를 그대로 호출한다(따로 짜지 않음).
"""
import argparse
import datetime as dt
import json
import math
import os
import statistics
import sys
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
SCRIPTS_DIR = os.path.join(ROOT, "scripts")
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import collect as daily_collect  # noqa: E402
import missed as blindspot_mod   # noqa: E402
import tv_scan                   # noqa: E402

# 9장 임시값 (사용자가 바꿀 수 있음)
CANDIDATE_CONFIG = {
    "min_mcap_usd": 5_000_000_000,
    "min_val_traded_usd": 50_000_000,
    "max_per_source": 6,
    "target_min": 18,
    "target_max": 30,
    "mega_cap_top_n": 15,
    "mega_cap_pick_max": 6,
    "outside_frame_max": 4,
    "mega_peer_mcap_usd": 500_000_000_000,
    "mega_peer_min_industry_size": 5,
    "mega_peer_top_n": 10,
    "path_sens_months": 120,
    "path_sens_min_sample": 6,
    "path_sens_se_mult": 1.0,
    "missed_loser_threshold_pp": -10.0,
}

WIDE_EXTRA_COLS = (
    "Perf.6M",
    "Perf.Y",
    "price_52_week_high",
    "free_cash_flow_margin_ttm",
    "total_debt",
    "cash_n_short_term_invest_fq",
    "operating_margin_fy",
    "earnings_per_share_diluted_yoy_growth_fq",
    "earnings_per_share_forecast_next_fq",
    "earnings_per_share_diluted_ttm",
)

# 병목 단계 지도 기본 묶음 (우선순위 없음 — 여러 출처 중 하나)
BOTTLENECK_MAP_TICKERS = [
    "GEV", "ETN", "PWR", "VRT", "HUBB", "MTZ", "EME", "MOD",
    "AVGO", "MU", "TSM", "ANET", "PANW", "FTNT", "CRWD",
]

DUAL_CLASS_DROP = {"GOOG", "BRK.A", "NWSA", "FOX", "LBTYK", "DISCK"}

PATH_REGIME_DEF = {
    "window": "최근 120개 완성월 (10년, FRED 월말 DGS2 · BAA10Y 변화 + PAYEMS·UNRATE 병기; FRED 공개 CSV에서 BAMLH0A0HYM2는 최근 3년으로 제한되어 10년 단일 기준으로 BAA10Y 사용)",
    "credit_series": "BAA10Y",
    "credit_series_note": "FRED 공개 CSV의 BAMLH0A0HYM2는 ICE 라이선스로 최근 3년만 제공돼 10년 갈래 민감도는 FRED 순수 신용 가산금리 BAA10Y(무디스 Baa − 10Y 국채)를 단일 기준으로 사용해요(실시간 킬·승격 조건은 계속 BAMLH0A0HYM2 유지).",
    "rules": {
        "BASE": "월간 2년물 변화 >= 0bp AND 신용 가산금리(BAA10Y) 변화 <= 0bp (금리 상승·유지 + 신용 안정)",
        "STRESS": "월간 2년물 변화 >= 0bp AND 신용 가산금리(BAA10Y) 변화 > 0bp (금리 상승·유지 + 신용 확대)",
        "PIVOT": "월간 2년물 변화 < 0bp AND 신용 가산금리(BAA10Y) 변화 <= 0bp (금리 하락 + 신용 안정)",
        "SLOWDOWN": "월간 2년물 변화 < 0bp AND 신용 가산금리(BAA10Y) 변화 > 0bp (금리 하락 + 신용 확대)",
    },
    "sign_rule": "월평균 SPY 대비 초과수익(mean)이 표준오차(SE = sd/√n)의 1배를 넘으면 '+'(mean > SE) 또는 '-'(mean < -SE), 그 이내(|mean| <= SE)면 '0'. 표본 6달 미만 → '표본 부족'.",
}


def _load_json(path, default=None):
    if path and os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default
    return default


def _save_json(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def fetch_yahoo_monthly_closes(ticker: str, range_str: str = "15y") -> dict:
    """Yahoo Finance 월봉 종가({ 'YYYY-MM': close })를 조회해요 (10년 갈래 민감도·2년 SPY 대비용)."""
    yf_sym = ticker.replace(".", "-")
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(yf_sym)}?range={range_str}&interval=1mo&includeAdjustedClose=true"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    res = (data.get("chart") or {}).get("result") or []
    if not res:
        return {}
    ts = res[0].get("timestamp") or []
    q = ((res[0].get("indicators") or {}).get("quote") or [{}])[0]
    adj = ((res[0].get("indicators") or {}).get("adjclose") or [{}])[0].get("adjclose")
    closes = adj if adj and any(x is not None for x in adj) else (q.get("close") or [])
    out = {}
    for t, c in zip(ts, closes):
        if t is None or c is None:
            continue
        ym = dt.datetime.fromtimestamp(int(t), tz=dt.timezone.utc).strftime("%Y-%m")
        out[ym] = float(c)
    return out


def _fetch_fred_monthly_map(series_id: str) -> dict:
    pts = daily_collect.fetch_fred_csv(series_id)
    out = {}
    for p in pts:
        if isinstance(p, dict):
            d = p.get("t") or p.get("date") or p.get("time")
            v = p.get("v") if p.get("v") is not None else p.get("value")
        else:
            d, v = p[0], p[1]
        if d and v is not None:
            out[str(d)[:7]] = float(v)
    return out


def classify_monthly_regimes(asof: str = None, months: int = 120, credit_series: str = "BAA10Y") -> dict:
    """최근 120개 완성월(10년)을 네 갈래(BASE / PIVOT / SLOWDOWN / STRESS)로 대칭 기준(0bp)으로 분류해요."""
    cutoff_ym = (asof or dt.date.today().isoformat())[:7]
    # 현재 진행 중인 달(cutoff_ym)은 완성월이 아니므로 직전 완성월까지 포함 (단 말일 28일 이후면 포함)
    include_cur = bool(asof and len(asof) >= 10 and int(asof[8:10]) >= 28)

    dgs2 = _fetch_fred_monthly_map("DGS2")
    hy = _fetch_fred_monthly_map(credit_series)
    payems = _fetch_fred_monthly_map("PAYEMS")
    unrate = _fetch_fred_monthly_map("UNRATE")

    all_yms = sorted(set(dgs2) & set(hy))
    if include_cur:
        all_yms = [m for m in all_yms if m <= cutoff_ym]
    else:
        all_yms = [m for m in all_yms if m < cutoff_ym]

    # 직전월 대비 변화 계산을 위해 months + 1개월 확보
    sel = all_yms[-(months + 1):]
    month_rows = {}
    for i in range(1, len(sel)):
        ym, prev = sel[i], sel[i - 1]
        dd2 = round((dgs2[ym] - dgs2[prev]) * 100.0, 1)
        dhy = round((hy[ym] - hy[prev]) * 100.0, 1)

        pay_keys = [k for k in sorted(payems) if k <= ym]
        pay_3m = round((payems[pay_keys[-1]] - payems[pay_keys[-4]]) / 3.0, 1) if len(pay_keys) >= 4 else None
        un_keys = [k for k in sorted(unrate) if k <= ym]
        un_val = unrate[un_keys[-1]] if un_keys else None

        if dd2 >= 0.0 and dhy <= 0.0:
            reg = "BASE"
        elif dd2 >= 0.0 and dhy > 0.0:
            reg = "STRESS"
        elif dd2 < 0.0 and dhy <= 0.0:
            reg = "PIVOT"
        else:
            reg = "SLOWDOWN"
        month_rows[ym] = {
            "regime": reg,
            "d2_bp": dd2,
            "hy_bp": dhy,
            "dgs2": round(dgs2[ym], 2),
            "hy_oas": round(hy[ym], 2),
            "pay_3m_k": pay_3m,
            "unrate": un_val,
        }

    counts = dict(Counter(v["regime"] for v in month_rows.values()))
    return {
        "definition": PATH_REGIME_DEF,
        "window_months": len(month_rows),
        "range": [min(month_rows), max(month_rows)] if month_rows else [],
        "regime_counts": {k: counts.get(k, 0) for k in ("BASE", "PIVOT", "SLOWDOWN", "STRESS")},
        "months": month_rows,
    }


def compute_path_sensitivity(tickers: list, asof: str = None, regime_info: dict = None, spy_monthly: dict = None) -> dict:
    """종목별 10년 4갈래 민감도(월평균 SPY 대비 초과수익, 표준오차 1배 기준 −/0/+, 표본 달 수, 6달 미만 '표본 부족')를 계산해요."""
    reg_info = regime_info or classify_monthly_regimes(asof=asof, months=CANDIDATE_CONFIG["path_sens_months"])
    month_map = reg_info.get("months") or {}
    yms = sorted(month_map.keys())

    if spy_monthly is None:
        spy_monthly = fetch_yahoo_monthly_closes("SPY", "15y")
    spy_rets = {}
    for i in range(1, len(yms)):
        ym, prev = yms[i], yms[i - 1]
        if ym in spy_monthly and prev in spy_monthly and spy_monthly[prev] > 0:
            spy_rets[ym] = (spy_monthly[ym] / spy_monthly[prev] - 1.0) * 100.0
    # 첫 달(yms[0])도 직전월이 spy_monthly에 있으면 포함
    if yms:
        spy_keys = sorted(spy_monthly.keys())
        if yms[0] in spy_keys:
            idx0 = spy_keys.index(yms[0])
            if idx0 > 0 and spy_monthly[spy_keys[idx0 - 1]] > 0:
                spy_rets[yms[0]] = (spy_monthly[yms[0]] / spy_monthly[spy_keys[idx0 - 1]] - 1.0) * 100.0

    # 2Y SPY 수익률도 함께 계산해 돌려줌
    spy_2y_ret = None
    if len(yms) >= 24 and yms[-1] in spy_monthly and yms[-24] in spy_monthly and spy_monthly[yms[-24]] > 0:
        spy_2y_ret = round((spy_monthly[yms[-1]] / spy_monthly[yms[-24]] - 1.0) * 100.0, 2)

    monthly_by_tk = {}
    uniq_tks = list(dict.fromkeys(str(t).upper() for t in tickers if t))
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(fetch_yahoo_monthly_closes, tk, "15y"): tk for tk in uniq_tks}
        for fut in as_completed(futs):
            tk = futs[fut]
            try:
                monthly_by_tk[tk] = fut.result() or {}
            except Exception:
                monthly_by_tk[tk] = {}

    se_mult = CANDIDATE_CONFIG["path_sens_se_mult"]
    min_n = CANDIDATE_CONFIG["path_sens_min_sample"]
    items = {}
    for tk in uniq_tks:
        mclose = monthly_by_tk.get(tk) or {}
        mkeys = sorted(mclose.keys())
        buckets = defaultdict(list)
        for ym in yms:
            if ym not in spy_rets or ym not in mclose:
                continue
            idx = mkeys.index(ym)
            if idx == 0:
                continue
            prev_c = mclose[mkeys[idx - 1]]
            if prev_c <= 0:
                continue
            tk_ret = (mclose[ym] / prev_c - 1.0) * 100.0
            ex = tk_ret - spy_rets[ym]
            buckets[month_map[ym]["regime"]].append(ex)

        per_reg = {}
        non_neg_ok = 0
        valid_regimes = 0
        for reg in ("BASE", "PIVOT", "SLOWDOWN", "STRESS"):
            vals = buckets.get(reg) or []
            n = len(vals)
            avg_raw = statistics.mean(vals) if vals else None
            sd_raw = statistics.stdev(vals) if n >= 2 else None
            se_raw = (sd_raw / math.sqrt(n)) if (sd_raw is not None and n >= 2) else None
            avg = round(avg_raw, 2) if avg_raw is not None else None
            se = round(se_raw, 2) if se_raw is not None else None
            t_stat = round(avg_raw / se_raw, 2) if (avg_raw is not None and se_raw and se_raw > 0) else None
            if n < min_n:
                sign = "표본 부족"
                status = "표본 부족"
            else:
                valid_regimes += 1
                status = "ok"
                if se_raw is not None and se_raw > 0:
                    if avg_raw > se_mult * se_raw:
                        sign = "+"
                    elif avg_raw < -se_mult * se_raw:
                        sign = "-"
                    else:
                        sign = "0"
                else:
                    sign = "0"
                if sign in ("+", "0"):
                    non_neg_ok += 1
            per_reg[reg] = {
                "avg_ex_spy_pp": avg,
                "se_pp": se,
                "t_stat": t_stat,
                "sign": sign,
                "months": n,
                "status": status,
            }

        # 2Y ex-SPY 계산
        ex_spy_2y = None
        if len(yms) >= 24 and yms[-1] in mclose and yms[-24] in mclose and mclose[yms[-24]] > 0 and spy_2y_ret is not None:
            tk_2y = (mclose[yms[-1]] / mclose[yms[-24]] - 1.0) * 100.0
            ex_spy_2y = round(tk_2y - spy_2y_ret, 2)

        neg_regimes = [reg for reg in ("BASE", "PIVOT", "SLOWDOWN", "STRESS") if per_reg[reg]["sign"] == "-"]
        has_negative = len(neg_regimes) > 0
        items[tk] = {
            "ticker": tk,
            "regimes": per_reg,
            "valid_regimes": valid_regimes,
            "non_negative_count": non_neg_ok,
            "negative_regimes": neg_regimes,
            "path_veto": has_negative,
            "path_independent_ok": (not has_negative) and (valid_regimes >= 3),
            "ex_spy_2y": ex_spy_2y,
        }

    pass_tks = [tk for tk, v in items.items() if v["path_independent_ok"]]
    veto_tks = [tk for tk, v in items.items() if v["path_veto"]]
    valid_tks = [tk for tk, v in items.items() if v["valid_regimes"] >= 3]
    return {
        "asof": asof,
        "definition": reg_info["definition"],
        "window_months": reg_info["window_months"],
        "range": reg_info["range"],
        "regime_counts": reg_info["regime_counts"],
        "spy_2y_ret": spy_2y_ret,
        "summary": {
            "total_tickers": len(items),
            "valid_sample_tickers": len(valid_tks),
            "no_negative_count": len(pass_tks),
            "veto_count": len(veto_tks),
            "veto_tickers": veto_tks,
            "pass_3plus_count": len([tk for tk, v in items.items() if v["non_negative_count"] >= 3]),
            "pass_no_negative_tickers": pass_tks,
        },
        "items": items,
    }


def judge_reaction_verdict(horiz_val, peer_med_h, vert_val, peer_med_v, vs_52w_high_pct, ex_spy_1y):
    """3-1 Python 반응 판정 고정 규칙 ('미반영' / '되돌림' / '이미 반영' / '약세')."""
    if vert_val is None or peer_med_v is None:
        return "판정 불가"
    if vert_val > peer_med_v:
        return "이미 반영"
    if horiz_val is not None and peer_med_h is not None and horiz_val >= peer_med_h:
        is_pullback = (
            (vs_52w_high_pct is not None and vs_52w_high_pct <= -30.0)
            or (ex_spy_1y is not None and ex_spy_1y > 0.0)
        )
        return "되돌림" if is_pullback else "미반영"
    return "약세"


def _horiz_metric_of(row):
    """비교군 가로 지표: EPS 추정 성장 → 매출 YoY → 영업이익률 순 (같은 비교군에서는 하나로 통일)."""
    e_fq = row.get("earnings_per_share_diluted_yoy_growth_fq")
    e_ttm = row.get("earnings_per_share_diluted_yoy_growth_ttm")
    rev = row.get("total_revenue_yoy_growth_ttm")
    return e_fq, e_ttm, rev


def build_wide_candidates(
    asof: str = None,
    liq_rows: list = None,
    facts_daily: dict = None,
    blindspot_doc: dict = None,
    path_sens: dict = None,
    outside_proposals: list = None,
    allow_network: bool = True,
) -> dict:
    """3-1 B 단계 넓은 후보 (18~30개, 한 출처 최대 6개, 모집단 scan_liquidity_rows 고정, 설비투자 필터 없음)."""
    facts_daily = facts_daily if isinstance(facts_daily, dict) else (_load_json(os.path.join(DATA_DIR, "facts.json"), {}) or {})
    blindspot_doc = blindspot_doc if isinstance(blindspot_doc, dict) else (_load_json(blindspot_mod.BLINDSPOT_PATH, {}) or {})
    asof = asof or facts_daily.get("market_date") or dt.date.today().isoformat()

    if liq_rows is None:
        if not allow_network:
            raise RuntimeError("offline 모드에서는 liq_rows를 넘겨줘야 해요.")
        liq_rows, _ = tv_scan.scan_liquidity_rows(
            min_mcap=CANDIDATE_CONFIG["min_mcap_usd"],
            min_val_traded=CANDIDATE_CONFIG["min_val_traded_usd"],
            extra_cols=WIDE_EXTRA_COLS,
        )

    # SPY 3M / 1Y 수익률
    spy_3m, spy_1y = 0.0, 0.0
    if allow_network:
        try:
            spy_b = daily_collect.fetch_yahoo_bars("SPY", "SPY", "2y") or []
            spy_b = [b for b in spy_b if b["time"] <= asof]
            if len(spy_b) >= 64:
                spy_3m = round((spy_b[-1]["close"] / spy_b[-64]["close"] - 1.0) * 100.0, 2)
            if len(spy_b) >= 252:
                spy_1y = round((spy_b[-1]["close"] / spy_b[-252]["close"] - 1.0) * 100.0, 2)
        except Exception:
            pass

    rows_clean = [r for r in liq_rows if r.get("name") and str(r["name"]).upper() not in DUAL_CLASS_DROP]
    by_sym = {str(r["name"]).upper(): r for r in rows_clean}
    by_mcap = sorted(rows_clean, key=lambda x: x.get("market_cap_basic") or 0, reverse=True)
    top15_mcap = by_mcap[: CANDIDATE_CONFIG["mega_cap_top_n"]]
    top10_mcap = by_mcap[: CANDIDATE_CONFIG["mega_peer_top_n"]]
    top5_mcap_syms = [str(x["name"]).upper() for x in by_mcap[:5]]

    # 업종별 그룹핑 (비교군용)
    by_ind = defaultdict(list)
    for r in rows_clean:
        if r.get("industry"):
            by_ind[r["industry"]].append(r)

    max_per = CANDIDATE_CONFIG["max_per_source"]
    source_buckets = {}

    # 1) 병목 단계 지도 묶음
    source_buckets["bottleneck_map"] = [t for t in BOTTLENECK_MAP_TICKERS if t in by_sym][:max_per]

    # 2) 관찰 목록 · 데일리 깔때기
    peer_tks = [str(p).upper() for s in (facts_daily.get("sectors") or []) for p in (s.get("peers") or []) if str(p).upper() in by_sym]
    source_buckets["watchlist_funnel"] = list(dict.fromkeys(peer_tks))[:max_per]

    # 3) 업종 스캔 상위·하위 업종 대표주
    ind_perf = []
    for ind, grp in by_ind.items():
        if len(grp) < 4:
            continue
        p3s = [g["Perf.3M"] for g in grp if g.get("Perf.3M") is not None]
        if p3s:
            ind_perf.append((statistics.median(p3s), ind, grp))
    ind_perf.sort(key=lambda x: x[0], reverse=True)
    ind_picks = []
    for _, _, grp in (ind_perf[:3] + ind_perf[-3:]):
        best = sorted(grp, key=lambda x: x.get("market_cap_basic") or 0, reverse=True)
        if best:
            ind_picks.append(str(best[0]["name"]).upper())
    source_buckets["industry_top_bottom"] = list(dict.fromkeys(ind_picks))[:max_per]

    # 4) 실적 서프라이즈 · EPS 성장 상위
    eps_sorted = sorted(
        [r for r in rows_clean if r.get("earnings_per_share_diluted_yoy_growth_fq") is not None],
        key=lambda x: x["earnings_per_share_diluted_yoy_growth_fq"],
        reverse=True,
    )
    source_buckets["earnings_guidance"] = [str(r["name"]).upper() for r in eps_sorted[:max_per]]

    # 5) 이익률 회복(턴어라운드): 현재 영업이익률 > 연간 영업이익률 + 2%p
    turn_cands = [
        r for r in rows_clean
        if r.get("operating_margin") is not None and r.get("operating_margin_fy") is not None
        and r["operating_margin"] > r["operating_margin_fy"] + 2.0
    ]
    turn_cands.sort(key=lambda x: (x["operating_margin"] - x["operating_margin_fy"]), reverse=True)
    source_buckets["margin_turnaround"] = [str(r["name"]).upper() for r in turn_cands[:max_per]]

    # 6) 자사주·잉여현금 수익률 상위 (FCF / 시총)
    fcf_yield_cands = [
        r for r in rows_clean
        if (r.get("free_cash_flow_ttm") or 0) > 0 and (r.get("market_cap_basic") or 0) > 0
    ]
    fcf_yield_cands.sort(key=lambda x: x["free_cash_flow_ttm"] / x["market_cap_basic"], reverse=True)
    source_buckets["buyback_fcf_yield"] = [str(r["name"]).upper() for r in fcf_yield_cands[:max_per]]

    # 7) 금리 민감도 상위·하위 (facts.ratesens)
    rs_items = ((facts_daily.get("ratesens") or {}).get("items") or {})
    rs_valid = [(k.upper(), v.get("beta_2y")) for k, v in rs_items.items() if isinstance(v, dict) and v.get("beta_2y") is not None and k.upper() in by_sym]
    rs_valid.sort(key=lambda x: x[1])
    source_buckets["ratesens_extremes"] = list(dict.fromkeys([x[0] for x in (rs_valid[:3] + rs_valid[-3:])]))[:max_per]

    # 8) 52주 고점 대비 낙폭 크지만 이익 성장 상향
    dd_up = []
    for r in rows_clean:
        hi = r.get("price_52_week_high")
        c = r.get("close")
        eg = r.get("earnings_per_share_diluted_yoy_growth_ttm")
        if hi and c and hi > 0 and eg is not None and eg >= 15.0:
            dd = (c / hi - 1.0) * 100.0
            if dd <= -20.0:
                dd_up.append((dd, str(r["name"]).upper()))
    dd_up.sort(key=lambda x: x[0])
    source_buckets["drawdown_est_up"] = [x[1] for x in dd_up[:max_per]]

    # 9) 체급 상위 (시총 상위 15 중 실적·추정치 변화 큰 순 최대 6 — Q22 필수 출처!)
    mega_scored = sorted(
        top15_mcap,
        key=lambda x: abs(x.get("earnings_per_share_diluted_yoy_growth_fq") or x.get("earnings_per_share_diluted_yoy_growth_ttm") or 0),
        reverse=True,
    )
    source_buckets["mega_cap_top15"] = [str(r["name"]).upper() for r in mega_scored[: CANDIDATE_CONFIG["mega_cap_pick_max"]]]

    # 10) 순현금·잉여현금 상위
    nc_cands = []
    for r in rows_clean:
        cash = r.get("cash_n_short_term_invest_fq")
        debt = r.get("total_debt")
        mcap = r.get("market_cap_basic")
        fcfm = r.get("free_cash_flow_margin_ttm")
        if cash is not None and debt is not None and mcap and mcap > 0 and (fcfm or 0) > 15:
            nc_ratio = (cash - debt) / mcap
            if nc_ratio > 0:
                nc_cands.append((nc_ratio, str(r["name"]).upper()))
    nc_cands.sort(key=lambda x: x[0], reverse=True)
    source_buckets["net_cash_fcf"] = [x[1] for x in nc_cands[:max_per]]

    # 11) 갈래 민감도가 낮은 종목 (4갈래 중 3개 이상 0/+)
    ps_items = (path_sens or {}).get("items") or {}
    low_ps = [tk for tk, v in ps_items.items() if v.get("path_independent_ok") and tk in by_sym]
    source_buckets["low_path_sensitivity"] = low_ps[:max_per]

    # 12) 사각지대 장부 (`data/blindspot.json` 반복 상위 — missed.py 데이터 재사용)
    bs_cnt = Counter()
    for rec in (blindspot_doc.get("daily") or []):
        if rec.get("scanner_stale"):
            continue
        for it in (rec.get("top_winners") or []):
            tk = str(it.get("ticker") or "").upper()
            if tk in by_sym:
                bs_cnt[tk] += 1
    source_buckets["blindspot_ledger"] = [tk for tk, _ in bs_cnt.most_common(max_per)]

    # 13) 틀 밖 제안 (C 단계 Sonnet 최대 4개 — 유동성만 확인)
    outside_ok = []
    for prop in (outside_proposals or []):
        tk = str(prop.get("ticker") if isinstance(prop, dict) else prop).upper()
        if tk in by_sym and tk not in outside_ok:
            outside_ok.append(tk)
        if len(outside_ok) >= CANDIDATE_CONFIG["outside_frame_max"]:
            break
    if outside_ok:
        source_buckets["outside_frame"] = outside_ok

    # 라운드 로빈으로 18~30개 균형 선정 (체급 상위 우선 보장, 한 출처 최대 6개)
    picked_sources = defaultdict(list)
    ordered_tks = []
    source_order = [
        "mega_cap_top15", "bottleneck_map", "watchlist_funnel", "blindspot_ledger",
        "low_path_sensitivity", "outside_frame", "drawdown_est_up", "margin_turnaround",
        "net_cash_fcf", "earnings_guidance", "industry_top_bottom", "buyback_fcf_yield", "ratesens_extremes",
    ]
    for rank_i in range(max_per):
        for sname in source_order:
            lst = source_buckets.get(sname) or []
            if rank_i < len(lst):
                tk = lst[rank_i]
                picked_sources[tk].append(sname)
                if tk not in ordered_tks and len(ordered_tks) < CANDIDATE_CONFIG["target_max"]:
                    ordered_tks.append(tk)

    # 종목별 비교군·반응 간극·장기 맥락 부착
    candidates = []
    for tk in ordered_tks:
        r = by_sym[tk]
        mcap = float(r.get("market_cap_basic") or 0)
        ind = r.get("industry") or "Unknown"
        ind_peers = by_ind.get(ind) or []
        use_mega_peer = (len(ind_peers) < CANDIDATE_CONFIG["mega_peer_min_industry_size"]) or (mcap > CANDIDATE_CONFIG["mega_peer_mcap_usd"])
        peers = top10_mcap if use_mega_peer else ind_peers
        peer_type = "mega_cap_top10" if use_mega_peer else "same_industry"

        # 비교군 내 가로 지표 통일 (EPS TTM 성장률 우선 → 매출 성장률 폴백)
        p_eps = [p.get("earnings_per_share_diluted_yoy_growth_ttm") for p in peers if p.get("earnings_per_share_diluted_yoy_growth_ttm") is not None]
        if len(p_eps) >= max(3, len(peers) // 2) and r.get("earnings_per_share_diluted_yoy_growth_ttm") is not None:
            h_metric = "eps_yoy_ttm"
            h_val = round(float(r["earnings_per_share_diluted_yoy_growth_ttm"]), 2)
            peer_med_h = round(statistics.median(p_eps), 2)
        else:
            p_rev = [p.get("total_revenue_yoy_growth_ttm") for p in peers if p.get("total_revenue_yoy_growth_ttm") is not None]
            h_metric = "rev_yoy_ttm"
            h_val = round(float(r["total_revenue_yoy_growth_ttm"]), 2) if r.get("total_revenue_yoy_growth_ttm") is not None else None
            peer_med_h = round(statistics.median(p_rev), 2) if p_rev else None

        p_3m = [round(float(p["Perf.3M"]) - spy_3m, 2) for p in peers if p.get("Perf.3M") is not None]
        ex_3m = round(float(r["Perf.3M"]) - spy_3m, 2) if r.get("Perf.3M") is not None else None
        peer_med_v = round(statistics.median(p_3m), 2) if p_3m else None

        ex_1y = round(float(r["Perf.Y"]) - spy_1y, 2) if r.get("Perf.Y") is not None else None
        hi52 = r.get("price_52_week_high")
        close = float(r.get("close") or 0)
        vs_52w = round((close / float(hi52) - 1.0) * 100.0, 2) if (hi52 and float(hi52) > 0 and close > 0) else None
        verdict = judge_reaction_verdict(h_val, peer_med_h, ex_3m, peer_med_v, vs_52w, ex_1y)

        rev_ttm, capex_ttm = r.get("total_revenue_ttm"), r.get("capital_expenditures_ttm")
        capex_ratio = round(abs(float(capex_ttm)) / float(rev_ttm), 3) if (rev_ttm and capex_ttm is not None and float(rev_ttm) > 0) else None

        candidates.append({
            "ticker": tk,
            "name": r.get("description") or tk,
            "sector": r.get("sector") or "Unknown",
            "industry": ind,
            "mcap_bn": round(mcap / 1e9, 1),
            "val_traded_m": round(float(r.get("Value.Traded") or 0) / 1e6, 1),
            "close": round(close, 2),
            "sources": picked_sources[tk],
            "peer_group_type": peer_type,
            "peer_group_label": "초대형 비교군 (시총 상위 10)" if use_mega_peer else f"{ind} ({len(peers)}종)",
            "peer_count": len(peers),
            "horiz_metric": h_metric,
            "horiz_val": h_val,
            "peer_med_horiz": peer_med_h,
            "ex_spy_3m": ex_3m,
            "peer_med_ex_spy_3m": peer_med_v,
            "ex_spy_1y": ex_1y,
            "ex_spy_2y": (ps_items.get(tk) or {}).get("ex_spy_2y"),
            "vs_52w_high_pct": vs_52w,
            "reaction_verdict": verdict,
            "capex_ratio_ref": capex_ratio,
            "path_sensitivity": (ps_items.get(tk) or {}).get("regimes"),
        })

    # 출처별 개수 집계 (Q22 검사용)
    per_source_counts = {k: len([c for c in candidates if k in c["sources"]]) for k in source_order if source_buckets.get(k)}

    return {
        "asof": asof,
        "pool_source": "scan_liquidity_rows",
        "pool_filter": {
            "min_mcap_usd": CANDIDATE_CONFIG["min_mcap_usd"],
            "min_val_traded_usd": CANDIDATE_CONFIG["min_val_traded_usd"],
            "capex_filter_applied": False,
        },
        "liquidity_pool_count": len(rows_clean),
        "top5_mcap": top5_mcap_syms,
        "top15_mcap": [str(x["name"]).upper() for x in top15_mcap],
        "source_counts": per_source_counts,
        "count": len(candidates),
        "candidates": candidates,
    }


def build_quarterly_missed_winners(asof: str, prev_quarter_doc: dict = None, blindspot_doc: dict = None, allow_network: bool = True) -> dict:
    """3-9 놓친 승자 복기(D1) — 반드시 main의 `scripts/missed.py`를 그대로 사용한다(따로 짜지 않음)."""
    bs_doc = blindspot_doc if isinstance(blindspot_doc, dict) else (_load_json(blindspot_mod.BLINDSPOT_PATH, None) or blindspot_mod._empty_blindspot_doc())
    qsum = blindspot_mod.summarize_quarterly_blindspot(bs_doc, weeks=13)
    valid_days = qsum.get("valid_days", 0)
    short_ledger = valid_days < 40  # 관찰이 12/13에 시작돼 13주가 안 찼으면 스캐너 수익 보강 표시

    # missed.py의 build_weekly_missed_draft(65거래일 창)로 상위 10 + 시총 15 중 3 추출 (장부 짧으면 스캐너 스냅샷 자동 폴백)
    draft = blindspot_mod.build_weekly_missed_draft(
        market_asof=asof,
        blindspot_doc=bs_doc,
        allow_network=allow_network,
        window_days=65,
        top_n=10,
        top_mcap_pick=3,
    )

    # 하락 쪽: 지난 호 해부·큰 예측 종목 중 분기 SPY 대비 -10%p 이하 점검
    losers = []
    if isinstance(prev_quarter_doc, dict):
        prev_tks = set()
        for d in (prev_quarter_doc.get("dissections") or []):
            if isinstance(d, dict) and (d.get("ticker") or d.get("symbol")):
                prev_tks.add(str(d.get("ticker") or d.get("symbol")).upper())
        for bp in (prev_quarter_doc.get("big_predictions") or []):
            if isinstance(bp, dict) and bp.get("ticker"):
                prev_tks.add(str(bp["ticker"]).upper())
        if prev_tks and allow_network:
            try:
                tv_map, _ = tv_scan.scan_tickers(sorted(prev_tks))
                spy_b = daily_collect.fetch_yahoo_bars("SPY", "SPY", "6mo") or []
                spy_3m = round((spy_b[-1]["close"] / spy_b[-64]["close"] - 1.0) * 100.0, 2) if len(spy_b) >= 64 else 0.0
                for tk in sorted(prev_tks):
                    row = tv_map.get(tk)
                    if row and row.get("Perf.3M") is not None:
                        ex3 = round(float(row["Perf.3M"]) - spy_3m, 2)
                        if ex3 <= CANDIDATE_CONFIG["missed_loser_threshold_pp"]:
                            losers.append({"ticker": tk, "ex_spy_3m": ex3, "source": "prev_quarter_dissection_or_prediction"})
            except Exception:
                pass

    return {
        "asof": asof,
        "engine_module": "scripts/missed.py",
        "ledger_short_fallback": short_ledger,
        "ledger_note": (
            f"사각지대 장부 유효 기록이 {valid_days}거래일로 13주 미만이라 모자란 기간은 스캐너 수익으로 보강했어요."
            if short_ledger else f"사각지대 장부 13주({valid_days}거래일) 누적 기록 기준이에요."
        ),
        "quarterly_summary_13w": qsum,
        "winners_draft": draft.get("rows") or [],
        "top15_snapshot": draft.get("top15_4w") or [],
        "losers_below_minus10pp": losers,
    }


def merge_outside_proposals(wide_path: str, proposals_path: str, liq_rows: list = None, asof: str = None) -> dict:
    """C 단계 Sonnet의 틀 밖 탐색 제안(최대 4개)을 유동성 확인 후 candidates_wide.json에 합쳐요."""
    wide_doc = _load_json(wide_path, {}) or {}
    props_raw = _load_json(proposals_path, []) or []
    props = props_raw.get("proposals") if isinstance(props_raw, dict) else props_raw
    if not isinstance(props, list) or not props:
        return wide_doc
    asof = asof or wide_doc.get("asof")
    rebuilt = build_wide_candidates(
        asof=asof,
        liq_rows=liq_rows,
        outside_proposals=props[: CANDIDATE_CONFIG["outside_frame_max"]],
        allow_network=(liq_rows is None),
    )
    _save_json(wide_path, rebuilt)
    return rebuilt


def main():
    ap = argparse.ArgumentParser(description="분기 전망 v2.4 넓은 후보(B) · 10년 갈래 민감도 · 놓친 승자(missed.py) 계산기")
    ap.add_argument("--asof", type=str, default=None, help="기준일 YYYY-MM-DD")
    ap.add_argument("--path-sens-top15", action="store_true", help="시총 상위 15 실제 10년 갈래 민감도 계산")
    ap.add_argument("--merge-outside", type=str, default=None, help="C 단계 틀 밖 제안 JSON 경로 (wide에 병합)")
    ap.add_argument("--out-dir", type=str, default=os.path.join(ROOT, "out", "quarterly_v24_stage1"))
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    facts_daily = _load_json(os.path.join(DATA_DIR, "facts.json"), {}) or {}
    asof = args.asof or facts_daily.get("market_date") or dt.date.today().isoformat()

    liq_rows, _ = tv_scan.scan_liquidity_rows(
        min_mcap=CANDIDATE_CONFIG["min_mcap_usd"],
        min_val_traded=CANDIDATE_CONFIG["min_val_traded_usd"],
        extra_cols=WIDE_EXTRA_COLS,
    )
    rows_clean = [r for r in liq_rows if r.get("name") and str(r["name"]).upper() not in DUAL_CLASS_DROP]
    by_mcap = sorted(rows_clean, key=lambda x: x.get("market_cap_basic") or 0, reverse=True)
    top15_tks = [str(r["name"]).upper() for r in by_mcap[:15]]

    ps = compute_path_sensitivity(top15_tks, asof=asof)
    _save_json(os.path.join(args.out_dir, "path_sensitivity_top15.json"), ps)

    wide = build_wide_candidates(asof=asof, liq_rows=liq_rows, facts_daily=facts_daily, path_sens=ps)
    _save_json(os.path.join(args.out_dir, "candidates_wide.json"), wide)

    mw = build_quarterly_missed_winners(asof=asof)
    _save_json(os.path.join(args.out_dir, "missed_winners.json"), mw)

    print(
        f"QUARTERLY V2.4 PREP OK ({asof}): pool={wide['liquidity_pool_count']} ({wide['pool_source']}) | "
        f"wide_candidates={wide['count']} | path_sens_months={ps['window_months']} {ps['regime_counts']} | "
        f"missed_winners={len(mw['winners_draft'])} (via {mw['engine_module']})"
    )


if __name__ == "__main__":
    main()
