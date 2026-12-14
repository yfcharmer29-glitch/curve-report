"""사각지대 장부 공용 모듈 (scripts/missed.py · 2026-12-13 관찰판).

데일리 · 주간 · 분기(v2.4 cherry-pick) 세 층이 이 모듈 하나를 같이 써요.
  - 데일리: 코드만 실행(토큰 0). update_ledger.py 성공 뒤, git 배포 전에 data/blindspot.json 기록.
            실패해도 발행을 절대 막지 않고 직전 blindspot.json을 유지한 채 last_error만 남겨요.
            관찰 기간(6주) 동안 데일리 본문·판정관·sample_bundle.js에는 넘기지 않아요.
  - 주간:   지난 4주(20거래일) 장부로 놓친 승자 초안(10+3)과 시총 상위 15 표를 만들고,
            주간 리포트의 missed_table 완성도를 경고 전용으로 검사해요.
  - 분기:   13주치 장부 요약(summarize_quarterly_blindspot)과 6주 관찰 종료 보고(generate_blindspot_review) 제공.
"""
import argparse
import datetime as dt
import json
import os
import re
import statistics
import sys
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
OUT_DIR = os.path.join(ROOT, "out")
BUNDLE_PATH = os.path.join(ROOT, "app", "data", "sample_bundle.js")
BLINDSPOT_PATH = os.path.join(DATA_DIR, "blindspot.json")
SCAN_CACHE_PATH = os.path.join(OUT_DIR, "tv_scan_daily_cache.json")

if os.path.join(ROOT, "scripts") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "scripts"))

import tv_scan  # noqa: E402

# 5장 임시값 (사용자가 바꿀 수 있음)
DEFAULT_CONFIG = {
    "top_n": 10,                   # 상승 상위 10
    "top_mcap_n": 15,              # 시총 상위 15
    "top_mcap_pick": 3,            # 시총 상위 15 중 3
    "window_days": 21,             # 1개월(21거래일) 창
    "after_days": [5, 20],         # 경과 추적 5·20거래일
    "daily_keep_days": 130,        # 날짜별 보관 130거래일 (초과분은 월별 요약으로 접음)
    "observation_weeks": 6,        # 관찰 6주
    "weekly_to_daily_max": 2,      # 데일리로 보내기 주 최대 2개 (기존 전달 경로가 있을 때만)
    "weekly_search_budget": "10~20",
    "min_mcap_usd": 5_000_000_000, # 유동성 시총 50억 달러
    "min_val_traded_usd": 50_000_000,  # 유동성 거래대금 5천만 달러
    "capex_ref_threshold": 0.25,   # 참고 기록용 설비투자 비율 기준(코드 차단 필터 아님)
}

# 이중 상장 종목 중복 제거용 (시총 상위 15 산출 시 같은 회사 중복 방지 — 유동성 큰 본주 유지)
DUAL_CLASS_DROP = {"GOOG", "BRK.A", "NWSA", "FOX", "LBTYK", "DISCK"}

VALID_CLASSIFICATIONS = ("잡았다", "후보였지만 뺐다", "후보에도 없었다")
VALID_UNLISTED_CAUSES = (
    "입구 없음",
    "필터에 걸림",
    "우리 논리로 설명 못 함",
    "조사 부족",
    "맞힐 수 없는 재료",
)
UNPREDICTABLE_CAUSE = "맞힐 수 없는 재료"
INVALID_CITE_TOKENS = {"", "-", "—", "없음", "미확인", "n/a", "na", "none", "null", "tbd"}
DATA_MISSING_PREFIX = "자료 누락"


def is_data_missing_entry(blk):
    """blocked_by 항목이 필터 탈락이 아니라 '자료 누락'(신규 상장 등 값 부재)인지 판별해요."""
    return isinstance(blk, str) and blk.strip().startswith(DATA_MISSING_PREFIX)


def _load_json(path, default=None):
    if path and os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default
    return default


def _save_json_atomic(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = f"{path}.tmp.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def _load_bundle(bundle_path=BUNDLE_PATH):
    if not bundle_path or not os.path.exists(bundle_path):
        return {}
    try:
        raw = open(bundle_path, "r", encoding="utf-8").read()
        m = re.search(r"window\.CR_SAMPLE\s*=\s*(\{.*\})\s*;?\s*$", raw, re.S)
        return json.loads(m.group(1)) if m else {}
    except Exception:
        return {}


def _fetch_spy_bars(bundle=None, facts_doc=None, allow_network=True):
    """SPY 일봉을 반환해요(번들 → facts → Yahoo 라이브 순)."""
    bars = ((bundle or {}).get("BARS") or {}).get("SPY") or []
    if not bars and isinstance(facts_doc, dict):
        bars = ((facts_doc.get("bars") or {}).get("SPY")) or []
    if not bars and allow_network:
        try:
            import collect as daily_collect
            bars = daily_collect.fetch_yahoo_bars("SPY", "SPY", "6mo") or []
        except Exception:
            bars = []
    return bars


def _spy_stats_for_date(spy_bars, market_date=None):
    """기준일(market_date) 이하 SPY 종가와 21거래일(1M)·63거래일(3M) 등락률(%)을 계산해요."""
    bars = [b for b in (spy_bars or []) if not market_date or (b.get("time") or "") <= market_date]
    if not bars:
        return None, 0.0, None, []
    dates = [b["time"] for b in bars]
    c_now = float(bars[-1]["close"])
    ret_1m = round((c_now / float(bars[-22]["close"]) - 1.0) * 100.0, 2) if len(bars) >= 22 and bars[-22].get("close") else 0.0
    ret_3m = round((c_now / float(bars[-64]["close"]) - 1.0) * 100.0, 2) if len(bars) >= 64 and bars[-64].get("close") else None
    return c_now, ret_1m, ret_3m, dates


def load_list_context(data_dir=DATA_DIR, bundle_path=BUNDLE_PATH, facts_doc=None, ledger_doc=None):
    """현재 시스템의 모든 목록(데일리 피어·유니버스·사용자선·트랙D·장부·보유·분기)을 로드해요."""
    facts = facts_doc if isinstance(facts_doc, dict) else (_load_json(os.path.join(data_dir, "facts.json"), {}) or {})
    ledger = ledger_doc if isinstance(ledger_doc, dict) else (_load_json(os.path.join(data_dir, "ledger.json"), {}) or {})
    lines_doc = _load_json(os.path.join(data_dir, "lines.json"), {}) or {}
    pf_doc = _load_json(os.path.join(data_dir, "portfolio.json"), {}) or {}
    bundle = _load_bundle(bundle_path)

    # 분기 전망(활성 플레이북이 있으면 그 분기, 없으면 최신 파일)
    q_baskets, q_thermos = set(), set()
    ap = _load_json(os.path.join(data_dir, "quarterly", "active_playbook.json"), {}) or {}
    q_id = ap.get("quarter")
    q_path = os.path.join(data_dir, "quarterly", f"{q_id}.json") if q_id else None
    if q_path and os.path.exists(q_path):
        q_doc = _load_json(q_path, {}) or {}
        for pb in (q_doc.get("playbooks") or []):
            for ax in (pb.get("long_axes") or []):
                for t in (ax.get("basket") or []):
                    if t:
                        q_baskets.add(str(t).upper())
            for th in (pb.get("thermometers") or []):
                if isinstance(th, dict) and th.get("ticker"):
                    q_thermos.add(str(th["ticker"]).upper())

    peer_set = {str(p).upper() for s in (facts.get("sectors") or []) for p in (s.get("peers") or []) if p}
    uni_set = {
        str(k).upper()
        for k, meta in (bundle.get("UNIVERSE") or {}).items()
        if not (isinstance(meta, dict) and (meta.get("line_only") or meta.get("reference")))
    }
    line_set = {str(l.get("ticker")).upper() for l in (lines_doc.get("lines") or []) if l.get("ticker")}
    pf_set = {str(h.get("ticker")).upper() for h in (pf_doc.get("holdings") or []) if h.get("ticker")}
    track_d_set = {str(x.get("ticker")).upper() for x in (facts.get("track_d_candidates") or []) if x.get("ticker")}
    role_map = {}
    for j in (ledger.get("stock_role_judgments") or []):
        sym = str(j.get("symbol") or "").upper()
        if sym:
            role_map[sym] = j.get("role_verdict") or "WATCH_ONLY"

    # 주간 → 데일리 넘김 후보(2026-12-14 · 가-4): 관찰 목록·점수·funnel에는 넣지 않고 in_lists에 별도 이름으로만 남겨요
    ho_doc = _load_json(os.path.join(data_dir, "weekly_handoff.json"), {}) or {}
    handoff_set = {str(t).upper() for t, tr in (ho_doc.get("tracks") or {}).items() if (tr or {}).get("group") != "closed"}

    thesis_tickers = set()
    for th in (ledger.get("theses") or []):
        for st in (th.get("target_stocks") or []):
            if isinstance(st, dict) and st.get("ticker"):
                thesis_tickers.add(str(st["ticker"]).upper())

    return {
        "facts": facts,
        "ledger": ledger,
        "bundle": bundle,
        "peer_set": peer_set,
        "uni_set": uni_set,
        "line_set": line_set,
        "pf_set": pf_set,
        "track_d_set": track_d_set,
        "role_map": role_map,
        "thesis_tickers": thesis_tickers,
        "q_baskets": q_baskets,
        "q_thermos": q_thermos,
        "handoff_set": handoff_set,
    }


def evaluate_ticker_coverage(row, spy_1m_pct, spy_3m_pct, lists_ctx, in_scan600, weekly_ranks, weekly_total):
    """입구 지도(1장) 기준 그대로 한 종목의 목록 소속(`in_lists`), 가능한 입구(`entrances`),
    실제 차단 필터(`blocked_by`), 참고 지표(`capex_ratio`)를 판정해요."""
    t = str(row.get("name") or "").upper()
    mcap = float(row.get("market_cap_basic") or 0.0)
    vt = float(row.get("Value.Traded") or 0.0)
    avg_vol = float(row.get("average_volume_30d_calc") or 0.0)
    close = float(row.get("close") or 0.0)
    sma50 = row.get("SMA50")
    sma200 = row.get("SMA200")
    rev_g = row.get("total_revenue_yoy_growth_ttm")
    opm = row.get("operating_margin")
    fcf = row.get("free_cash_flow_ttm")
    eps_g = row.get("earnings_per_share_diluted_yoy_growth_ttm")
    pm = row.get("Perf.1M")
    p3m = row.get("Perf.3M")
    pw = row.get("Perf.W")
    rev_ttm = row.get("total_revenue_ttm")
    capex_ttm = row.get("capital_expenditures_ttm")

    capex_ratio = None
    if rev_ttm is not None and capex_ttm is not None:
        try:
            if float(rev_ttm) > 0:
                capex_ratio = round(abs(float(capex_ttm)) / float(rev_ttm), 3)
        except (TypeError, ValueError):
            capex_ratio = None

    ev_score = sum([
        1 if (rev_g is not None and float(rev_g) > 5.0) else 0,
        1 if (opm is not None and float(opm) > 10.0) else 0,
        1 if (fcf is not None and float(fcf) > 0.0) else 0,
        1 if (eps_g is not None and float(eps_g) > 10.0) else 0,
        1 if (rev_g is not None and float(rev_g) > 15.0) else 0,
    ])
    ex_spy_1m = round(float(pm) - float(spy_1m_pct), 2) if pm is not None else None
    ex_spy_3m = round(float(p3m) - float(spy_3m_pct), 2) if (p3m is not None and spy_3m_pct is not None) else None

    track_a = (sma200 is not None and close > float(sma200))
    track_b = (not track_a) and (sma50 is not None and close > float(sma50)) and (ex_spy_1m is not None and ex_spy_1m > 0.0)

    peer_set = lists_ctx["peer_set"]
    line_set = lists_ctx["line_set"]
    pf_set = lists_ctx["pf_set"]
    track_d_set = lists_ctx["track_d_set"]
    role_map = lists_ctx["role_map"]
    thesis_tickers = lists_ctx["thesis_tickers"]
    q_baskets = lists_ctx["q_baskets"]
    q_thermos = lists_ctx["q_thermos"]

    # 그날 우리 목록 소속 여부
    in_lists = []
    if t in peer_set:
        in_lists.append("데일리피어")
    if t in line_set:
        in_lists.append("사용자선(C)")
    if t in track_d_set:
        in_lists.append("트랙D")
    if t in thesis_tickers:
        in_lists.append("활성시나리오")
    if t in role_map and role_map[t] != "PRUNE":
        in_lists.append(f"장부({role_map[t]})")
    if t in pf_set:
        in_lists.append("보유")
    if t in q_baskets:
        in_lists.append("분기바구니")
    elif t in q_thermos:
        in_lists.append("분기온도계")
    if t in (lists_ctx.get("handoff_set") or ()):
        in_lists.append("weekly_handoff")

    # 입구 지도 기준 들어올 수 있었던 길
    entrances = []
    if t in peer_set:
        entrances.append("데일리_깔때기")
    if t in line_set:
        entrances.append("트랙C")
    if t in track_d_set:
        entrances.append("트랙D")
    if t in in_scan600:
        w_rk0 = weekly_ranks.get(t)
        if w_rk0 is not None and w_rk0 <= 15:
            entrances.append(f"주간_스캐너_상위15({w_rk0}위)")
        else:
            entrances.append("주간_스캐너600")
    if t in role_map and role_map[t] != "PRUNE":
        entrances.append("장부역할")
    if t in pf_set:
        entrances.append("보유")
    if t in q_baskets or t in q_thermos:
        entrances.append("분기")

    # 막은 필터와 실제 값 (입구 지도 1-2 기준)
    # 값이 비어서(신규 상장 등 0/None) 걸린 항목은 '자료 누락(...)'으로 남기고 필터 탈락 집계에서 제외해요.
    avg_vol_raw = row.get("average_volume_30d_calc")
    avg_vol_missing = (avg_vol_raw is None) or (avg_vol <= 0)
    all_fin_missing = all(v is None for v in (rev_g, opm, fcf, eps_g))

    blocked_by = []
    if t not in peer_set:
        blocked_by.append("데일리피어 밖(20종 고정)")
    if t not in in_scan600:
        if avg_vol_missing:
            blocked_by.append("자료 누락(30일 평균 거래량 없음)")
        elif avg_vol < 500_000:
            blocked_by.append(f"거래량 컷(avg_vol_30d {int(avg_vol):,} < 500,000)")
        elif close <= 0:
            blocked_by.append("자료 누락(종가 없음)")
        elif close < 10.0:
            blocked_by.append(f"주가 컷(close ${close:.2f} < $10)")
        else:
            blocked_by.append(f"시총 600위 컷(mcap ${mcap/1e9:.1f}B)")
    else:
        if None in (sma200, pm, pw):
            miss = [k for k, v in [("SMA200", sma200), ("Perf.1M", pm), ("Perf.W", pw)] if v is None]
            blocked_by.append(f"자료 누락({','.join(miss)})")
        else:
            if all_fin_missing:
                blocked_by.append("자료 누락(재무 지표 없음)")
            elif ev_score < 3:
                blocked_by.append(f"버는증거 미달(ev_score {ev_score}/5 < 3)")
            if not (track_a or track_b):
                vs200 = round((close / float(sma200) - 1.0) * 100.0, 1) if sma200 else None
                vs50 = round((close / float(sma50) - 1.0) * 100.0, 1) if sma50 else None
                rs_txt = f"{ex_spy_1m:+.1f}%p" if ex_spy_1m is not None else "null"
                blocked_by.append(f"추세 탈락(200일선 {vs200}%, 50일선 {vs50}%, RS1M {rs_txt})")
            w_rk = weekly_ranks.get(t)
            if w_rk is not None and w_rk > 15:
                blocked_by.append(f"주간 순위 컷({w_rk}위/{weekly_total} > 15위)")

    return {
        "ticker": t,
        "name": row.get("description") or t,
        "sector": row.get("sector") or "Unknown",
        "industry": row.get("industry") or "Unknown",
        "mcap_bn": round(mcap / 1e9, 1),
        "val_traded_m": round(vt / 1e6, 1),
        "close": round(close, 2),
        "perf_1m": round(float(pm), 2) if pm is not None else None,
        "perf_3m": round(float(p3m), 2) if p3m is not None else None,
        "ex_spy_1m": ex_spy_1m,
        "ex_spy_3m": ex_spy_3m,
        "ev_score": ev_score,
        "capex_ratio": capex_ratio,
        "weekly_rank": weekly_ranks.get(t),
        "in_lists": in_lists,
        "entrances": entrances,
        "blocked_by": blocked_by,
    }


def _trading_days_after(dates, start_date, end_date):
    """dates(오름차순 거래일 목록) 기준으로 start_date 이후 end_date까지 지난 거래일 수를 세요."""
    if not start_date or not end_date or end_date <= start_date:
        return 0
    if dates:
        return sum(1 for d in dates if start_date < d <= end_date)
    try:
        cal = (dt.date.fromisoformat(end_date) - dt.date.fromisoformat(start_date)).days
        return max(0, int(round(cal * 5.0 / 7.0)))
    except Exception:
        return 0


def _roll_old_daily_into_monthly(doc, keep_days=130):
    """최근 keep_days 거래일만 daily에 두고, 오래된 날짜는 monthly_archive로 접어요."""
    daily = doc.get("daily") or []
    if len(daily) <= keep_days:
        return
    daily.sort(key=lambda x: x.get("market_date") or "")
    overflow = daily[:-keep_days]
    doc["daily"] = daily[-keep_days:]
    archive = doc.setdefault("monthly_archive", {})

    by_month = defaultdict(list)
    for rec in overflow:
        ym = (rec.get("market_date") or "unknown")[:7]
        by_month[ym].append(rec)

    for ym, recs in by_month.items():
        cur = archive.get(ym) or {
            "days": 0, "valid_days": 0, "stale_days": 0,
            "ticker_counts": {}, "blocker_counts": {}, "data_missing_counts": {},
            "industry_counts": {}, "max_ex_spy_1m_by_ticker": {},
        }
        cur.setdefault("data_missing_counts", {})
        for rec in recs:
            cur["days"] += 1
            if rec.get("scanner_stale"):
                cur["stale_days"] += 1
                continue
            cur["valid_days"] += 1
            for item in (rec.get("top_winners") or []):
                tk = item.get("ticker")
                if not tk:
                    continue
                cur["ticker_counts"][tk] = cur["ticker_counts"].get(tk, 0) + 1
                ex = item.get("ex_spy_1m")
                if ex is not None:
                    prev = cur["max_ex_spy_1m_by_ticker"].get(tk)
                    if prev is None or ex > prev:
                        cur["max_ex_spy_1m_by_ticker"][tk] = ex
                ind = item.get("industry") or "Unknown"
                cur["industry_counts"][ind] = cur["industry_counts"].get(ind, 0) + 1
                for blk in (item.get("blocked_by") or []):
                    if is_data_missing_entry(blk):
                        cur["data_missing_counts"][blk] = cur["data_missing_counts"].get(blk, 0) + 1
                        continue
                    bkey = blk.split("(")[0].strip()
                    cur["blocker_counts"][bkey] = cur["blocker_counts"].get(bkey, 0) + 1
        cur["unique_tickers"] = len(cur["ticker_counts"])
        archive[ym] = cur


def _empty_blindspot_doc():
    return {
        "version": 1,
        "updated": None,
        "config": dict(DEFAULT_CONFIG),
        "last_error": None,
        "first_seen_index": {},
        "daily": [],
        "monthly_archive": {},
    }


def _load_daily_scan_cache(cache_path=SCAN_CACHE_PATH, market_date=None):
    cached = _load_json(cache_path, None)
    if isinstance(cached, dict) and cached.get("rows"):
        if not market_date or cached.get("market_date") == market_date:
            return cached
    return None


def record_daily(
    market_date=None,
    blindspot_path=BLINDSPOT_PATH,
    data_dir=DATA_DIR,
    bundle_path=BUNDLE_PATH,
    facts_doc=None,
    ledger_doc=None,
    scan_rows_600=None,
    liq_rows=None,
    spy_bars=None,
    freshness=None,
    dry_run=False,
    out_dir=None,
    allow_network=True,
    force_error=False,
):
    """데일리 사각지대 장부를 1일치 기록해요(토큰 0).
    dry_run=True이면 data/blindspot.json은 절대 건드리지 않고 out_dir에만 결과를 써요."""
    if force_error:
        raise RuntimeError("강제 예외 시험(force_error=True)")

    lists_ctx = load_list_context(
        data_dir=data_dir,
        bundle_path=bundle_path,
        facts_doc=facts_doc,
        ledger_doc=ledger_doc,
    )
    facts = lists_ctx["facts"]
    bundle = lists_ctx["bundle"]
    md = market_date or facts.get("market_date") or dt.date.today().isoformat()

    if spy_bars is None:
        spy_bars = _fetch_spy_bars(bundle=bundle, facts_doc=facts, allow_network=allow_network)
    spy_close, spy_1m_pct, spy_3m_pct, spy_dates = _spy_stats_for_date(spy_bars, md)

    # 1) 600종 기본 스캐너 원자료 (데일리 캐시 우선 → 없으면 라이브 조회)
    if scan_rows_600 is None:
        cached = _load_daily_scan_cache(SCAN_CACHE_PATH, md)
        if cached:
            scan_rows_600 = cached.get("rows") or []
            if freshness is None:
                freshness = cached.get("freshness")
        elif allow_network:
            scan_rows_600, _ = tv_scan.scan_rows(extra_cols=tv_scan.DAILY_COLS)
        else:
            scan_rows_600 = []

    if freshness is None:
        if isinstance((facts.get("industry_flow") or {}).get("freshness"), dict):
            freshness = facts["industry_flow"]["freshness"]
        elif scan_rows_600:
            freshness = tv_scan.freshness_check(scan_rows_600, bundle.get("BARS") or {}, md)
        else:
            freshness = {"stale": True, "checks": [], "rule": "스캐너 원자료 없음"}
    scanner_stale = bool(freshness.get("stale", False))

    # 2) 유동성 통과 전체(mcap >= 50억$, Value.Traded >= 5천만$)
    if liq_rows is None:
        if allow_network:
            liq_rows, _ = tv_scan.scan_liquidity_rows(
                min_mcap=DEFAULT_CONFIG["min_mcap_usd"],
                min_val_traded=DEFAULT_CONFIG["min_val_traded_usd"],
                extra_cols=tv_scan.BLINDSPOT_COLS,
            )
        else:
            liq_rows = [
                r for r in (scan_rows_600 or [])
                if (r.get("market_cap_basic") or 0) >= DEFAULT_CONFIG["min_mcap_usd"]
                and (r.get("Value.Traded") or 0) >= DEFAULT_CONFIG["min_val_traded_usd"]
            ]

    in_scan600 = {str(r.get("name") or "").upper() for r in (scan_rows_600 or []) if r.get("name")}
    agg_w = tv_scan.aggregate_weekly(scan_rows_600 or [], spy_1m_pct=spy_1m_pct)
    weekly_passed_list = agg_w.get("passed") or []
    weekly_ranks = {x["ticker"].upper(): i + 1 for i, x in enumerate(weekly_passed_list)}
    weekly_total = len(weekly_passed_list)

    evaluated = []
    close_by_ticker = {}
    for r in liq_rows:
        ev = evaluate_ticker_coverage(r, spy_1m_pct, spy_3m_pct, lists_ctx, in_scan600, weekly_ranks, weekly_total)
        evaluated.append(ev)
        if ev["close"] > 0:
            close_by_ticker[ev["ticker"]] = ev["close"]

    # 시총 상위 15 (이중 상장 중복 제거)
    by_mcap = sorted(evaluated, key=lambda x: x["mcap_bn"], reverse=True)
    top15_mcap = []
    for item in by_mcap:
        if item["ticker"] in DUAL_CLASS_DROP:
            continue
        top15_mcap.append(dict(item))
        if len(top15_mcap) == DEFAULT_CONFIG["top_mcap_n"]:
            break

    # 유동성 통과 중 1M SPY 대비 상위 10 (이중 상장 중복 제거)
    with_1m = [x for x in evaluated if x["ex_spy_1m"] is not None and x["ticker"] not in DUAL_CLASS_DROP]
    by_1m = sorted(with_1m, key=lambda x: x["ex_spy_1m"], reverse=True)
    top10 = by_1m[: DEFAULT_CONFIG["top_n"]]
    top10_set = {x["ticker"] for x in top10}

    # 시총 상위 15 중 1M SPY 대비 상위 3 (겹치면 한 번만, bucket="both")
    top15_with_1m = [x for x in top15_mcap if x["ex_spy_1m"] is not None]
    top3_mcap = sorted(top15_with_1m, key=lambda x: x["ex_spy_1m"], reverse=True)[: DEFAULT_CONFIG["top_mcap_pick"]]
    top3_set = {x["ticker"] for x in top3_mcap}

    selected = []
    seen = set()
    for item in top10:
        row_copy = dict(item)
        row_copy["bucket"] = "both" if item["ticker"] in top3_set else "top10"
        selected.append(row_copy)
        seen.add(item["ticker"])
    for item in top3_mcap:
        if item["ticker"] in seen:
            continue
        row_copy = dict(item)
        row_copy["bucket"] = "top15_mcap"
        selected.append(row_copy)
        seen.add(item["ticker"])

    # 기존 장부 로드 (dry_run이면 원본 파일이 없어도 빈 문서에서 시작, 절대 원본을 덮어쓰지 않음)
    doc = _load_json(blindspot_path, None)
    if not isinstance(doc, dict) or not isinstance(doc.get("daily"), list):
        doc = _empty_blindspot_doc()
    else:
        doc = json.loads(json.dumps(doc))  # deepcopy

    fs_idx = doc.setdefault("first_seen_index", {})

    # 1) 기존 first_seen 종목들의 5거래일·20거래일 경과 SPY 대비 수익률 갱신
    if not scanner_stale and spy_close and spy_close > 0:
        for tk, meta in fs_idx.items():
            f_date = meta.get("first_seen")
            f_close = meta.get("first_close")
            f_spy = meta.get("first_spy_close")
            if not f_date or not f_close or not f_spy or f_date >= md:
                continue
            elapsed = _trading_days_after(spy_dates, f_date, md)
            cur_close = close_by_ticker.get(tk)
            if cur_close is None:
                continue
            ex_after = round(((cur_close / float(f_close) - 1.0) - (spy_close / float(f_spy) - 1.0)) * 100.0, 2)
            if elapsed >= 5 and meta.get("after_5d_ex_spy") is None:
                meta["after_5d_ex_spy"] = ex_after
                meta["after_5d_date"] = md
            if elapsed >= 20 and meta.get("after_20d_ex_spy") is None:
                meta["after_20d_ex_spy"] = ex_after
                meta["after_20d_date"] = md

    # 2) 오늘 선정 종목에 first_seen 및 5d/20d 경과 수익 부착
    for item in selected:
        tk = item["ticker"]
        if tk not in fs_idx:
            fs_idx[tk] = {
                "first_seen": md,
                "first_close": item["close"],
                "first_spy_close": spy_close,
                "after_5d_ex_spy": None,
                "after_5d_date": None,
                "after_20d_ex_spy": None,
                "after_20d_date": None,
                "days_seen": 1,
            }
        else:
            if not any(d.get("market_date") == md for d in doc.get("daily", [])):
                fs_idx[tk]["days_seen"] = int(fs_idx[tk].get("days_seen") or 0) + 1
        meta = fs_idx[tk]
        item["first_seen"] = meta["first_seen"]
        item["after_5d_ex_spy"] = meta.get("after_5d_ex_spy")
        item["after_20d_ex_spy"] = meta.get("after_20d_ex_spy")

    # 시총 상위 15 표에도 first_seen 정보(있으면) 부착
    for item in top15_mcap:
        meta = fs_idx.get(item["ticker"])
        item["first_seen"] = meta["first_seen"] if meta else None
        item["after_5d_ex_spy"] = meta.get("after_5d_ex_spy") if meta else None
        item["after_20d_ex_spy"] = meta.get("after_20d_ex_spy") if meta else None

    day_record = {
        "market_date": md,
        "recorded_at": dt.datetime.now().isoformat(timespec="seconds"),
        "spy_close": round(spy_close, 2) if spy_close is not None else None,
        "spy_1m_pct": spy_1m_pct,
        "spy_3m_pct": spy_3m_pct,
        "scanner_stale": scanner_stale,
        "scanner_freshness": freshness,
        "liquidity_count": len(evaluated),
        "top_winners": selected,
        "top15_mcap": top15_mcap,
    }

    # 같은 market_date가 이미 있으면 덮어쓰고, 없으면 추가 (멱등성)
    doc["daily"] = [d for d in doc.get("daily", []) if d.get("market_date") != md]
    doc["daily"].append(day_record)
    doc["daily"].sort(key=lambda x: x.get("market_date") or "")

    # 130거래일 초과분은 월별 요약으로 접기
    _roll_old_daily_into_monthly(doc, keep_days=int(doc["config"].get("daily_keep_days", 130)))

    # 기존 일자 레코드의 경과 수익률도 최신 first_seen_index와 동기화
    for rec in doc["daily"]:
        for item in (rec.get("top_winners") or []):
            meta = fs_idx.get(item.get("ticker"))
            if meta:
                item["after_5d_ex_spy"] = meta.get("after_5d_ex_spy")
                item["after_20d_ex_spy"] = meta.get("after_20d_ex_spy")

    doc["updated"] = md
    doc["last_error"] = None

    if dry_run:
        target_dir = out_dir or os.path.join(OUT_DIR, "blindspot_dryrun")
        os.makedirs(target_dir, exist_ok=True)
        out_json = os.path.join(target_dir, "blindspot_dryrun.json")
        _save_json_atomic(out_json, doc)
        out_md = os.path.join(target_dir, f"dryrun_summary_{md}.md")
        with open(out_md, "w", encoding="utf-8") as f:
            f.write(_format_dryrun_markdown(day_record))
        return {"ok": True, "dry_run": True, "out_json": out_json, "out_md": out_md, "record": day_record, "doc": doc,
                "liq_rows": liq_rows, "spy_bars": spy_bars}

    _save_json_atomic(blindspot_path, doc)
    return {"ok": True, "dry_run": False, "path": blindspot_path, "record": day_record, "doc": doc,
            "liq_rows": liq_rows, "spy_bars": spy_bars}  # 단기 수급 기록(flow_log.py)이 같은 원자료를 다시 받지 않게 메모리로만 넘김


def safe_record_daily(blindspot_path=BLINDSPOT_PATH, **kwargs):
    """fail-open 래퍼: 어떤 예외가 나도 발행을 절대 막지 않아요.
    전날 blindspot.json 내용을 그대로 유지한 채 last_error만 기록하고 정상 반환해요."""
    try:
        return record_daily(blindspot_path=blindspot_path, **kwargs)
    except Exception as exc:
        err_msg = f"{type(exc).__name__}: {exc}"
        print(f"[경고 · 사각지대 장부 기록 건너뜀 — 발행 계속] {err_msg}", file=sys.stderr)
        if not kwargs.get("dry_run"):
            try:
                prev = _load_json(blindspot_path, None)
                if not isinstance(prev, dict):
                    prev = _empty_blindspot_doc()
                prev["last_error"] = {
                    "at": dt.datetime.now().isoformat(timespec="seconds"),
                    "market_date": kwargs.get("market_date"),
                    "error": err_msg,
                }
                _save_json_atomic(blindspot_path, prev)
            except Exception as write_exc:
                print(f"[경고 · last_error 저장 실패 — 발행 계속] {write_exc}", file=sys.stderr)
        return {"ok": False, "error": err_msg}


def _format_dryrun_markdown(rec):
    lines = [
        f"# 사각지대 장부 데일리 미리보기 ({rec['market_date']})",
        "",
        f"- SPY 종가: `{rec['spy_close']}` · 1M `{rec['spy_1m_pct']:+.2f}%` · 3M `{rec['spy_3m_pct']}%` · 유동성 모집단 `{rec['liquidity_count']:,}종` · 스캐너 stale: `{rec['scanner_stale']}`",
        "",
        "## 선정 종목 (상승 상위 10 + 시총 상위 15 중 3 · 중복 제거)",
        "",
        "| 구분 | 종목 | 업종 | 시총($B) | 1M SPY 대비 | 3M SPY 대비 | capex/rev | 우리 목록 | 막는 필터 | 첫 등장 |",
        "|---|---|---|---:|---:|---:|---:|---|---|---|",
    ]
    for it in rec.get("top_winners") or []:
        ex1 = f"{it['ex_spy_1m']:+.2f}%p" if it.get("ex_spy_1m") is not None else "—"
        ex3 = f"{it['ex_spy_3m']:+.2f}%p" if it.get("ex_spy_3m") is not None else "—"
        cr = f"{it['capex_ratio']:.3f}" if it.get("capex_ratio") is not None else "—"
        il = ", ".join(it.get("in_lists") or []) or "없음"
        blk = " · ".join(it.get("blocked_by") or []) or "통과"
        b_lbl = {"top10": "상승10", "top15_mcap": "시총15중3", "both": "상승10·시총15"}.get(it.get("bucket"), "")
        lines.append(f"| {b_lbl} | **{it['ticker']}** | {it['industry']} | {it['mcap_bn']:,.1f} | {ex1} | {ex3} | {cr} | {il} | {blk} | {it.get('first_seen') or '—'} |")
    return "\n".join(lines) + "\n"


# =========================================================
# 2-2. 주간: 4주 초안 생성 + 시총 상위 15 4주 표 + 경고 전용 검사
# =========================================================
def build_weekly_missed_draft(
    market_asof,
    blindspot_path=BLINDSPOT_PATH,
    blindspot_doc=None,
    data_dir=DATA_DIR,
    bundle_path=BUNDLE_PATH,
    allow_network=True,
    window_days=20,
    top_n=10,
    top_mcap_pick=3,
):
    """지난 4주(20거래일) 장부에서 주간 놓친 승자 초안(10+3)과 시총 상위 15의 4주 표를 만들어요.
    첫 주간판이라 유효한 일별 기록이 아직 없으면, 과거를 역산해 채우지 않고 그날 스캐너 1개월 수익으로 바로 만들어요."""
    doc = blindspot_doc if isinstance(blindspot_doc, dict) else (_load_json(blindspot_path, None) or _empty_blindspot_doc())
    valid_days = [
        d for d in (doc.get("daily") or [])
        if not d.get("scanner_stale") and (d.get("market_date") or "") <= market_asof
    ]
    valid_days.sort(key=lambda x: x.get("market_date") or "")
    recent = valid_days[-window_days:]
    fs_idx = doc.get("first_seen_index") or {}

    if not recent:
        # 첫 주간판: 과거를 다시 계산해 채우지 않고 그날 스캐너 1개월 수익으로 바로 생성
        snap = safe_record_daily(
            market_date=market_asof,
            blindspot_path=blindspot_path,
            data_dir=data_dir,
            bundle_path=bundle_path,
            dry_run=True,
            out_dir=os.path.join(OUT_DIR, "blindspot_weekly_snap"),
            allow_network=allow_network,
        )
        rec = (snap or {}).get("record") or {"top_winners": [], "top15_mcap": [], "market_date": market_asof}
        rows = []
        for it in (rec.get("top_winners") or []):
            r = dict(it)
            r["days_in_4w"] = 1
            r["first_seen"] = r.get("first_seen") or market_asof
            rows.append(r)
        return {
            "asof": market_asof,
            "source_mode": "first_week_1m_snapshot",
            "valid_days_used": 0,
            "stale_days_skipped": sum(1 for d in (doc.get("daily") or []) if d.get("scanner_stale")),
            "expected_row_count": len(rows),
            "rows": rows,
            "top15_4w": rec.get("top15_mcap") or [],
            "has_daily_bridge": False,
            "daily_bridge_note": "주간 후보를 데일리 판정으로 자동 전달하는 기존 경로가 없어, '되풀이' 여부만 표에 표시해요(새 경로 미신설).",
            "search_budget_add": "10~20회 (우리 목록 밖 종목당 1~2회)",
        }

    # 4주치 유효 기록 집계
    by_tk = {}
    top15_latest = recent[-1].get("top15_mcap") or []
    top15_set = {x["ticker"] for x in top15_latest if x.get("ticker")}

    for rec in recent:
        r_date = rec.get("market_date")
        for it in (rec.get("top_winners") or []):
            tk = it.get("ticker")
            if not tk:
                continue
            cur = by_tk.get(tk)
            if cur is None:
                c = dict(it)
                c["days_in_4w"] = 1
                c["peak_ex_spy_1m"] = it.get("ex_spy_1m")
                c["latest_date"] = r_date
                by_tk[tk] = c
            else:
                cur["days_in_4w"] += 1
                if it.get("ex_spy_1m") is not None and (cur.get("peak_ex_spy_1m") is None or it["ex_spy_1m"] > cur["peak_ex_spy_1m"]):
                    cur["peak_ex_spy_1m"] = it["ex_spy_1m"]
                if r_date >= (cur.get("latest_date") or ""):
                    for k in ("close", "ex_spy_1m", "ex_spy_3m", "mcap_bn", "val_traded_m", "in_lists", "entrances", "blocked_by", "capex_ratio", "ev_score", "weekly_rank"):
                        if k in it:
                            cur[k] = it[k]
                    cur["latest_date"] = r_date
                if it.get("bucket") == "both" or (cur.get("bucket") != it.get("bucket")):
                    cur["bucket"] = "both"

    # first_seen · 5d/20d 최신화
    for tk, item in by_tk.items():
        meta = fs_idx.get(tk)
        if meta:
            item["first_seen"] = meta.get("first_seen") or item.get("first_seen")
            item["after_5d_ex_spy"] = meta.get("after_5d_ex_spy")
            item["after_20d_ex_spy"] = meta.get("after_20d_ex_spy")

    all_items = sorted(
        by_tk.values(),
        key=lambda x: x.get("ex_spy_1m") if x.get("ex_spy_1m") is not None else -9999,
        reverse=True,
    )
    top10 = [x for x in all_items if x.get("bucket") in ("top10", "both")][:top_n]
    if len(top10) < top_n:
        used = {x["ticker"] for x in top10}
        for x in all_items:
            if x["ticker"] not in used:
                top10.append(x)
                used.add(x["ticker"])
            if len(top10) == top_n:
                break

    top15_pool = [x for x in top15_latest if x.get("ex_spy_1m") is not None]
    top3_mcap = sorted(top15_pool, key=lambda x: x["ex_spy_1m"], reverse=True)[:top_mcap_pick]

    rows = []
    seen = set()
    top3_tks = {x["ticker"] for x in top3_mcap}
    for x in top10:
        r = dict(x)
        r["bucket"] = "both" if x["ticker"] in top3_tks else "top10"
        rows.append(r)
        seen.add(x["ticker"])
    for x in top3_mcap:
        if x["ticker"] in seen:
            continue
        r = dict(by_tk.get(x["ticker"]) or x)
        r["bucket"] = "top15_mcap"
        r["first_seen"] = (fs_idx.get(x["ticker"]) or {}).get("first_seen") or r.get("first_seen") or recent[-1].get("market_date")
        r["days_in_4w"] = r.get("days_in_4w") or 1
        rows.append(r)
        seen.add(x["ticker"])

    return {
        "asof": market_asof,
        "source_mode": "blindspot_ledger_4w",
        "valid_days_used": len(recent),
        "window_range": [recent[0].get("market_date"), recent[-1].get("market_date")],
        "stale_days_skipped": sum(1 for d in (doc.get("daily") or []) if d.get("scanner_stale")),
        "expected_row_count": len(rows),
        "rows": rows,
        "top15_4w": top15_latest,
        "has_daily_bridge": False,
        "daily_bridge_note": "주간 후보를 데일리 판정으로 자동 전달하는 기존 경로가 없어, '되풀이' 여부만 표에 표시해요(새 경로 미신설).",
        "search_budget_add": "10~20회 (우리 목록 밖 종목당 1~2회)",
    }


def _find_missed_blocks(weekly_report_doc):
    blocks = []
    for b in (weekly_report_doc or {}).get("story_blocks") or []:
        if isinstance(b, dict) and b.get("type") == "missed_table":
            blocks.append(b)
    return blocks


def check_weekly_missed(weekly_report_doc, draft_doc=None):
    """주간 리포트의 missed_table 블록을 검사해요 (관찰 기간 경고 전용 — 발행을 막지 않음).
    4장 필수 검출 4종:
      1) 행 수 불일치 (장부 초안 행 수와 다름)
      2) 원인 빈칸 (또는 분류·오른 이유·출처 누락)
      3) 출처 없는 '맞힐 수 없는 재료'
      4) first_seen 누락
    """
    warnings = []
    blocks = _find_missed_blocks(weekly_report_doc)
    if not blocks:
        warnings.append({
            "code": "missing_missed_table",
            "severity": "warning",
            "message": "주간 리포트 story_blocks에 missed_table 블록이 없어요.",
        })
        return {"ok": False, "warning_only": True, "checked_rows": 0, "warnings": warnings}

    block = blocks[0]
    rows = block.get("rows") or []

    # 1) 행 수 일치 검사
    expected_n = None
    if isinstance(draft_doc, dict):
        expected_n = draft_doc.get("expected_row_count")
        if expected_n is None and isinstance(draft_doc.get("rows"), list):
            expected_n = len(draft_doc["rows"])
    if expected_n is not None and len(rows) != expected_n:
        warnings.append({
            "code": "row_count_mismatch",
            "severity": "warning",
            "expected": expected_n,
            "actual": len(rows),
            "message": f"missed_table 행 수({len(rows)}행)가 장부 초안({expected_n}행)과 달라요.",
        })

    unlisted_cnt = 0
    excuse_cnt = 0
    for idx, row in enumerate(rows):
        tk = str(row.get("ticker") or f"row#{idx+1}")
        cls = str(row.get("classification") or "").strip()
        cause = str(row.get("cause") or "").strip()
        why_up = str(row.get("why_up") or "").strip()
        cite = str(row.get("cite") or row.get("source") or "").strip()
        first_seen = str(row.get("first_seen") or "").strip()

        if cls not in VALID_CLASSIFICATIONS:
            warnings.append({
                "code": "invalid_classification",
                "severity": "warning",
                "ticker": tk,
                "message": f"{tk}: 분류(classification)가 비어 있거나 허용값({', '.join(VALID_CLASSIFICATIONS)}) 밖이에요 ('{cls}').",
            })

        # 2) 원인 빈칸 검사
        if not cause:
            warnings.append({
                "code": "missing_cause",
                "severity": "warning",
                "ticker": tk,
                "message": f"{tk}: 원인(cause) 칸이 비어 있어요.",
            })
        elif cls == "후보에도 없었다":
            unlisted_cnt += 1
            if not any(cause.startswith(v) for v in VALID_UNLISTED_CAUSES):
                warnings.append({
                    "code": "invalid_unlisted_cause",
                    "severity": "warning",
                    "ticker": tk,
                    "message": f"{tk}: '후보에도 없었다' 원인('{cause}')은 5종({', '.join(VALID_UNLISTED_CAUSES)}) 중 하나로 시작해야 해요.",
                })
            if cause.startswith(UNPREDICTABLE_CAUSE) or cause.startswith("조사 부족"):
                excuse_cnt += 1

        if not why_up:
            warnings.append({
                "code": "missing_why_up",
                "severity": "warning",
                "ticker": tk,
                "message": f"{tk}: 오른 이유 한 줄(why_up)이 비어 있어요.",
            })

        cite_clean = cite.lower()
        cite_missing = cite_clean in INVALID_CITE_TOKENS or len(cite) < 2
        if cite_missing:
            warnings.append({
                "code": "missing_cite",
                "severity": "warning",
                "ticker": tk,
                "message": f"{tk}: 출처(cite)가 비어 있어요.",
            })

        # 3) 출처 없는 '맞힐 수 없는 재료' 검사
        if cause.startswith(UNPREDICTABLE_CAUSE) and cite_missing:
            warnings.append({
                "code": "unverified_unpredictable_catalyst",
                "severity": "warning",
                "ticker": tk,
                "message": f"{tk}: '맞힐 수 없는 재료'는 그 재료를 보도한 출처가 있을 때만 쓸 수 있어요.",
            })

        # 4) first_seen 누락 검사
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", first_seen):
            warnings.append({
                "code": "missing_first_seen",
                "severity": "warning",
                "ticker": tk,
                "message": f"{tk}: 첫 등장 날짜(first_seen, YYYY-MM-DD)가 비어 있거나 형식이 잘못됐어요 ('{first_seen}').",
            })

        if "repeatable" not in row or not isinstance(row.get("repeatable"), bool):
            warnings.append({
                "code": "missing_repeatable",
                "severity": "warning",
                "ticker": tk,
                "message": f"{tk}: 되풀이 여부(repeatable: true/false) 표시가 없어요.",
            })

    # 감사관 참고용: 핑계 남용 비율 경보
    if unlisted_cnt >= 3 and (excuse_cnt / unlisted_cnt) > 0.5:
        warnings.append({
            "code": "excuse_abuse_notice",
            "severity": "warning",
            "message": f"후보 밖 종목 {unlisted_cnt}건 중 '맞힐 수 없는 재료·조사 부족'이 {excuse_cnt}건({excuse_cnt/unlisted_cnt*100:.0f}%)이에요 — 감사관 핑계 여부 확인이 필요해요.",
        })

    return {
        "ok": len(warnings) == 0,
        "warning_only": True,
        "checked_rows": len(rows),
        "warnings": warnings,
    }


# =========================================================
# 2-3 & 3장. 분기(13주) 공용 요약 & 6주 관찰 종료 리뷰 생성
# =========================================================
def summarize_quarterly_blindspot(blindspot_doc, weeks=13):
    """분기 v2.4 D1 복기용 공용 집계 (13주 = 65거래일). 분기 브랜치에서 그대로 import해요."""
    valid = [d for d in (blindspot_doc.get("daily") or []) if not d.get("scanner_stale")]
    valid.sort(key=lambda x: x.get("market_date") or "")
    window = valid[-(weeks * 5):]
    fs_idx = blindspot_doc.get("first_seen_index") or {}

    blocker_items = defaultdict(list)
    data_missing_items = {}
    industry_items = defaultdict(set)
    capex_high_items = {}
    top15_missed = {}

    for rec in window:
        for it in (rec.get("top_winners") or []):
            tk = it.get("ticker")
            if not tk:
                continue
            # weekly_handoff는 별도 이름으로만 셈(가-4): '우리 목록에 있었다' 집계에는 넣지 않아요
            in_lists = [x for x in (it.get("in_lists") or []) if x != "weekly_handoff"]
            if not in_lists:
                industry_items[it.get("industry") or "Unknown"].add(tk)
            for blk in (it.get("blocked_by") or []):
                if is_data_missing_entry(blk):
                    data_missing_items[tk] = blk
                    continue
                bkey = blk.split("(")[0].strip()
                blocker_items[bkey].append(it)
            cr = it.get("capex_ratio")
            if cr is not None and cr > DEFAULT_CONFIG["capex_ref_threshold"]:
                capex_high_items[tk] = it
            if it.get("bucket") in ("top15_mcap", "both") and not in_lists:
                top15_missed[tk] = it

    def _avg_20d(tks):
        vals = [fs_idx[t]["after_20d_ex_spy"] for t in tks if t in fs_idx and fs_idx[t].get("after_20d_ex_spy") is not None]
        return round(statistics.mean(vals), 2) if vals else None

    blocker_summary = []
    for bkey, items in sorted(blocker_items.items(), key=lambda kv: -len({x["ticker"] for x in kv[1]})):
        uniq = {x["ticker"]: x for x in items}
        ex1s = [x["ex_spy_1m"] for x in uniq.values() if x.get("ex_spy_1m") is not None]
        blocker_summary.append({
            "blocker": bkey,
            "unique_tickers": len(uniq),
            "avg_ex_spy_1m": round(statistics.mean(ex1s), 2) if ex1s else None,
            "avg_after_20d_ex_spy": _avg_20d(uniq.keys()),
            "sample_tickers": sorted(uniq.keys())[:8],
        })

    return {
        "weeks": weeks,
        "valid_days": len(window),
        "window_range": [window[0]["market_date"], window[-1]["market_date"]] if window else [],
        "blocker_summary": blocker_summary,
        "data_missing_excluded": {
            "count": len(data_missing_items),
            "items": [{"ticker": k, "reason": v} for k, v in sorted(data_missing_items.items())],
        },
        "capex_above_25_pct": {
            "count": len(capex_high_items),
            "avg_after_20d_ex_spy": _avg_20d(capex_high_items.keys()),
            "tickers": sorted(capex_high_items.keys()),
        },
        "top15_mcap_unlisted": {
            "count": len(top15_missed),
            "avg_after_20d_ex_spy": _avg_20d(top15_missed.keys()),
            "tickers": sorted(top15_missed.keys()),
        },
        "uncovered_industries": [
            {"industry": ind, "unique_tickers": len(tks), "tickers": sorted(tks)[:6]}
            for ind, tks in sorted(industry_items.items(), key=lambda kv: -len(kv[1]))
        ],
    }


def generate_blindspot_review(blindspot_doc, weekly_reports=None, asof=None, out_path=None):
    """3장: 관찰 기간(6주) 종료 시 docs/reports/blindspot_review_<날짜>.md 생성.
    아무것도 자동으로 바꾸지 않고 사용자 선택지만 정리해요."""
    asof = asof or blindspot_doc.get("updated") or dt.date.today().isoformat()
    qsum = summarize_quarterly_blindspot(blindspot_doc, weeks=DEFAULT_CONFIG["observation_weeks"])
    fs_idx = blindspot_doc.get("first_seen_index") or {}

    # 주간 리포트들의 원인별 집계
    cause_tickers = defaultdict(set)
    for wdoc in (weekly_reports or []):
        for b in _find_missed_blocks(wdoc):
            for r in (b.get("rows") or []):
                tk = r.get("ticker")
                c = (r.get("cause") or "미분류").split("(")[0].strip()
                if tk:
                    cause_tickers[c].add(tk)

    lines = [
        f"# 사각지대 관찰 종료 보고 (6주) · {asof}",
        "",
        f"> 집계 구간: `{qsum['window_range'][0] if qsum['window_range'] else '—'} ~ {qsum['window_range'][1] if qsum['window_range'] else '—'}` (유효 {qsum['valid_days']}거래일)",
        "> **주의:** 이 보고서는 어떤 규칙도 자동으로 바꾸지 않아요. 숫자를 검토한 뒤 아래 선택지 중 사용자가 결정해요.",
        "",
        "## 1. 원인별 건수 및 첫 등장 뒤 20거래일 SPY 대비 평균",
        "",
        "| 원인 | 고유 종목 수 | 첫 등장 뒤 20거래일 SPY 대비 평균 | 대표 종목 |",
        "|---|---:|---:|---|",
    ]
    if cause_tickers:
        for cause, tks in sorted(cause_tickers.items(), key=lambda kv: -len(kv[1])):
            vals = [fs_idx[t]["after_20d_ex_spy"] for t in tks if t in fs_idx and fs_idx[t].get("after_20d_ex_spy") is not None]
            avg20 = f"{statistics.mean(vals):+.2f}%p" if vals else "집계 중"
            lines.append(f"| {cause} | {len(tks)} | {avg20} | {', '.join(sorted(tks)[:6])} |")
    else:
        lines.append("| (주간 분류 누적 전) | 0 | — | — |")

    lines.extend([
        "",
        "## 2. 필터별 놓친 종목 수와 수익 (설비투자 비율 · 시총 상위 15 포함)",
        "",
        "| 막은 필터 | 고유 종목 수 | 평균 1M SPY 대비 | 20거래일 뒤 SPY 대비 평균 | 예시 종목 |",
        "|---|---:|---:|---:|---|",
    ])
    for b in qsum["blocker_summary"]:
        ex1 = f"{b['avg_ex_spy_1m']:+.2f}%p" if b["avg_ex_spy_1m"] is not None else "—"
        a20 = f"{b['avg_after_20d_ex_spy']:+.2f}%p" if b["avg_after_20d_ex_spy"] is not None else "집계 중"
        lines.append(f"| {b['blocker']} | {b['unique_tickers']} | {ex1} | {a20} | {', '.join(b['sample_tickers'])} |")

    c25 = qsum["capex_above_25_pct"]
    t15 = qsum["top15_mcap_unlisted"]
    dm = qsum.get("data_missing_excluded") or {"count": 0, "items": []}
    dm_txt = ", ".join(f"{x['ticker']}({x['reason']})" for x in dm["items"]) if dm["items"] else "없음"
    lines.extend([
        "",
        f"- **자료 누락 (필터 탈락 집계에서 제외):** `{dm['count']}종` ({dm_txt})",
        f"- **설비투자 비율 > 25% 참고 집계:** `{c25['count']}종` (20거래일 뒤 평균 `{c25['avg_after_20d_ex_spy']}`%p · 종목: `{', '.join(c25['tickers']) or '없음'}`)",
        f"- **시총 상위 15 중 우리 목록 밖 급등:** `{t15['count']}종` (20거래일 뒤 평균 `{t15['avg_after_20d_ex_spy']}`%p · 종목: `{', '.join(t15['tickers']) or '없음'}`)",
        "",
        "## 3. 들어올 길이 없었던 업종",
        "",
        "| 업종 | 목록 밖 급등 종목 수 | 예시 종목 |",
        "|---|---:|---|",
    ])
    for u in qsum["uncovered_industries"][:15]:
        lines.append(f"| {u['industry']} | {u['unique_tickers']} | {', '.join(u['tickers'])} |")

    lines.extend([
        "",
        "## 4. 사용자가 고를 선택지 (자동 변경 없음)",
        "",
        "1. **현행 유지:** 20거래일 뒤 추가 상승이 미미하거나 대부분 '맞힐 수 없는 재료'라면 필터를 그대로 유지해요.",
        "2. **시총 상위 15 예외 통로 열기:** 시총 상위 15 중 추세·실적이 살아 있는 종목을 주간 순위 15위 컷에서 별도 예외로 통과시켜요.",
        "3. **주간 스캐너 600위 컷 확장:** `tv_scan.scan_rows` 상한을 600 → 1,200으로 넓혀 중대형 사각지대(513종)를 줄여요.",
        "4. **특정 업종 새 입구 추가:** 반복 누락된 업종에 한해 데일리 피어 또는 주간 추적 축을 추가해요.",
        "",
    ])
    md = "\n".join(lines)
    if out_path:
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(md)
    return md


def main():
    parser = argparse.ArgumentParser(description="Curve Report 사각지대 장부 모듈 (데일리·주간·분기 공용)")
    parser.add_argument("--mode", choices=["daily", "weekly", "review"], default="daily")
    parser.add_argument("--asof", type=str, default=None, help="기준일 YYYY-MM-DD")
    parser.add_argument("--dry-run", action="store_true", help="data/blindspot.json을 쓰지 않고 out/blindspot_dryrun/에만 저장")
    parser.add_argument("--out-dir", type=str, default=None, help="dry-run 출력 디렉터리")
    parser.add_argument("--blindspot-path", type=str, default=BLINDSPOT_PATH)
    parser.add_argument("--offline", action="store_true", help="네트워크 호출 생략")
    parser.add_argument("--fail-test", action="store_true", help="fail-open 안전 시험용 강제 예외 발생")
    args = parser.parse_args()

    if args.mode == "daily":
        res = safe_record_daily(
            market_date=args.asof,
            blindspot_path=args.blindspot_path,
            dry_run=args.dry_run,
            out_dir=args.out_dir,
            allow_network=(not args.offline),
            force_error=args.fail_test,
        )
        if res.get("ok"):
            rec = res["record"]
            tag = "DRY-RUN" if res.get("dry_run") else "RECORDED"
            print(
                f"BLINDSPOT {tag} ({rec['market_date']}): "
                f"선정 {len(rec['top_winners'])}종 (시총15 {len(rec['top15_mcap'])}종) | "
                f"모집단 {rec['liquidity_count']}종 | stale={rec['scanner_stale']}"
            )
            if res.get("out_md"):
                print(f"  요약표: {res['out_md']}")
        else:
            print(f"BLINDSPOT FAIL-OPEN: {res.get('error')}")
        return

    if args.mode == "weekly":
        asof = args.asof or dt.date.today().isoformat()
        draft = build_weekly_missed_draft(
            market_asof=asof,
            blindspot_path=args.blindspot_path,
            allow_network=(not args.offline),
        )
        print(
            f"BLINDSPOT WEEKLY DRAFT ({asof}): mode={draft['source_mode']} | "
            f"rows={draft['expected_row_count']} | top15={len(draft['top15_4w'])}"
        )
        if args.dry_run:
            target = args.out_dir or os.path.join(OUT_DIR, "blindspot_dryrun")
            os.makedirs(target, exist_ok=True)
            p = os.path.join(target, f"weekly_draft_{asof}.json")
            _save_json_atomic(p, draft)
            print(f"  저장: {p}")
        return

    if args.mode == "review":
        doc = _load_json(args.blindspot_path, _empty_blindspot_doc())
        asof = args.asof or doc.get("updated") or dt.date.today().isoformat()
        out_p = os.path.join(ROOT, "docs", "reports", f"blindspot_review_{asof}.md")
        if args.dry_run:
            out_p = os.path.join(args.out_dir or os.path.join(OUT_DIR, "blindspot_dryrun"), f"blindspot_review_{asof}.md")
        generate_blindspot_review(doc, asof=asof, out_path=out_p)
        print(f"BLINDSPOT REVIEW WRITTEN: {out_p}")


if __name__ == "__main__":
    main()
