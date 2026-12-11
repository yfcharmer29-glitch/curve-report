"""
Curve Report v2.2 — 주간 데이터 집계 · TradingView 스캐너 수집기 (scripts/collect_weekly.py)
매주 일요일 아침(직전 금요일 미국장 종가 기준) 실행됩니다.
규칙·코드·포트폴리오(pf)·사용자 차트 선(lines.json)은 절대 수정하지 않습니다.

사용법:
  python scripts/collect_weekly.py --asof-only   # 직전 금요일 기준일 계산 + 중복 발행 체크만 수행
  python scripts/collect_weekly.py               # data/weekly/facts_<asof>.json 전체 집계
  python scripts/collect_weekly.py --asof 2026-12-04  # 특정 기준일 지정 실행
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import datetime as dt
import json
import os
import statistics
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
WEEKLY_DIR = os.path.join(DATA_DIR, "weekly")
DATES_PATH = os.path.join(WEEKLY_DIR, "dates.json")
BUNDLE_PATH = os.path.join(ROOT, "app", "data", "sample_bundle.js")

sys.path.insert(0, os.path.join(ROOT, "scripts"))
import collect as daily_collect

WEEKLY_INDEX_SYMBOLS = [
    ("NQ=F", "NQ=F", "나스닥 100 선물"),
    ("ES=F", "ES=F", "S&P 500 선물"),
    ("^GSPC", "^GSPC", "S&P 500 지수"),
    ("^NDX", "^NDX", "나스닥 100 지수"),
    ("^RUT", "^RUT", "러셀 2000 (중소형)"),
    ("SMH", "SMH", "반도체 ETF"),
    ("IGV", "IGV", "소프트웨어 ETF"),
]

TV_SCAN_URL = "https://scanner.tradingview.com/america/scan"


def load_json(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def latest_friday_iso(ref_date=None) -> str:
    """직전(또는 오늘이 금요일이면 오늘) 금요일 날짜 YYYY-MM-DD 반환."""
    d = ref_date or dt.date.today()
    # Monday=0 .. Friday=4 .. Sunday=6
    offset = (d.weekday() - 4) % 7
    return (d - dt.timedelta(days=offset)).isoformat()


def check_already_published(asof: str) -> bool:
    dates_doc = load_json(DATES_PATH, {"dates": []})
    entries = dates_doc.get("dates", []) if isinstance(dates_doc, dict) else dates_doc
    for e in entries:
        val = e.get("asof") if isinstance(e, dict) else str(e)
        if val == asof:
            return True
    return False


def enrich_macro_weekly(macro_atlas: dict) -> dict:
    """16대 매크로 아틀라스 각 항목에 1주 변화(chg_1w, chg_1w_unit, tone_1w)를 추가."""
    if not macro_atlas or not macro_atlas.get("items"):
        return macro_atlas
    out = json.loads(json.dumps(macro_atlas))
    invert_ids = {"us02y", "us10y", "fed_gap", "hy_oas", "dxy", "vix", "wti", "be10y", "icsa"}
    weekly_series_ids = {"net_liq", "icsa"}

    for it in out["items"]:
        hist = it.get("history") or []
        if len(hist) < 2:
            it["chg_1w"] = 0.0
            it["chg_1w_unit"] = it.get("chg_1m_unit", "%")
            it["tone_1w"] = "neutral"
            continue
        step = 1 if it["id"] in weekly_series_ids else min(5, len(hist) - 1)
        cur = float(hist[-1]["v"])
        prev = float(hist[-1 - step]["v"])
        unit_m = it.get("chg_1m_unit", "%")
        if unit_m == "%":
            chg = round(((cur / prev) - 1.0) * 100.0, 2) if prev else 0.0
        elif unit_m == "bp":
            chg = round((cur - prev) * 100.0, 1)
        elif unit_m == "K":
            chg = round(cur - prev, 1)
        else:
            chg = round(cur - prev, 2)

        it["chg_1w"] = chg
        it["chg_1w_unit"] = unit_m
        inv = it["id"] in invert_ids
        if abs(chg) < 1e-6:
            tone = "neutral"
        elif chg > 0:
            tone = "down" if inv else "up"
        else:
            tone = "up" if inv else "down"
        it["tone_1w"] = tone
    out["mode"] = "weekly"
    return out


def summarize_weekly_indices(yf_map: dict, bundle_bars: dict) -> list:
    rows = []
    for yf_sym, key, label in WEEKLY_INDEX_SYMBOLS:
        bars = yf_map.get(key) or bundle_bars.get(key) or []
        if len(bars) < 6:
            continue
        c = [b["close"] for b in bars]
        last = bars[-1]
        w_bars = bars[-5:]
        w_open = w_bars[0]["open"]
        w_high = max(b["high"] for b in w_bars)
        w_low = min(b["low"] for b in w_bars)
        w_prev = c[-6]
        m_prev = c[-22] if len(c) >= 22 else c[0]
        ma200 = sum(c[-200:]) / min(200, len(c))
        chg_1w = round((c[-1] / w_prev - 1.0) * 100.0, 2) if w_prev else 0.0
        chg_1m = round((c[-1] / m_prev - 1.0) * 100.0, 2) if m_prev else 0.0
        vs_200 = round((c[-1] / ma200 - 1.0) * 100.0, 2) if ma200 else 0.0
        rows.append({
            "symbol": key,
            "name": label,
            "asof": last["time"],
            "close": round(c[-1], 2),
            "week_open": round(w_open, 2),
            "week_high": round(w_high, 2),
            "week_low": round(w_low, 2),
            "chg_1w_pct": chg_1w,
            "chg_1m_pct": chg_1m,
            "vs_200d_pct": vs_200,
            "above_200d": c[-1] > ma200,
        })
    return rows


def summarize_weekly_ledger_and_boxes(lines_doc: dict, bars_map: dict) -> dict:
    ledger = load_json(os.path.join(DATA_DIR, "ledger.json"), {})
    archive = load_json(os.path.join(DATA_DIR, "ledger_archive.json"), {})

    # 활성 시나리오별 주간 종목 수익률 및 상태 요약
    theses_summary = []
    for th in ledger.get("theses", []):
        stock_perf = []
        for st in th.get("target_stocks", []):
            tk = st.get("ticker")
            bars = bars_map.get(tk) or []
            chg_1w = round((bars[-1]["close"] / bars[-6]["close"] - 1.0) * 100.0, 2) if len(bars) >= 6 and bars[-6]["close"] else None
            stock_perf.append({"ticker": tk, "chg_1w_pct": chg_1w, "reason": st.get("reason", "")})
        valid_r = [x["chg_1w_pct"] for x in stock_perf if x["chg_1w_pct"] is not None]
        avg_1w = round(sum(valid_r) / len(valid_r), 2) if valid_r else None
        theses_summary.append({
            "id": th.get("id"),
            "role": th.get("role"),
            "title": th.get("title"),
            "direction": th.get("direction"),
            "target_scope": th.get("target_scope"),
            "status": th.get("status"),
            "days_active": th.get("days_active", 1),
            "box_state": th.get("box_state"),
            "avg_1w_pct": avg_1w,
            "stocks": stock_perf,
            "invalidation_rule": th.get("invalidation_rule"),
        })

    # 사용자 차트 박스·선·삼각형의 이번 주(최근 5거래일) 이벤트 집계 + 전체 chart_line_signals 생성
    box_events = []
    chart_line_signals = []
    for ln in lines_doc.get("lines", []):
        tk = ln.get("ticker")
        bars = bars_map.get(tk)
        if not bars or len(bars) < 2:
            continue
        latest = daily_collect.judge_user_line(ln, bars)
        chart_line_signals.append(daily_collect.build_chart_line_signal(latest))
        if len(bars) < 6:
            continue
        role_code = daily_collect.normalize_role(ln.get("role"))
        is_key = (
            ln.get("type") in ("zone", "triangle")
            or role_code in ("support", "breakout", "invalidation", "convergence", "liquidity_fvg")
            or bool(ln.get("thesis_id"))
            or bool(daily_collect.shape_description(ln))
        )
        if not is_key:
            continue
        day_states = []
        for offset in range(4, -1, -1):
            sub_bars = bars[: len(bars) - offset]
            if len(sub_bars) < 2:
                continue
            j = daily_collect.judge_user_line(ln, sub_bars)
            if j.get("box_state"):
                day_states.append({"date": sub_bars[-1]["time"], "state": j["box_state"], "status": j["status"]})
        had_whipsaw = any(d["state"] == "WHIPSAW_RECOVERED" for d in day_states)
        had_breakout = any(d["state"] == "BREAKOUT_UP" for d in day_states)
        had_inval = any(d["state"] in ("INVALIDATED", "BREAKDOWN") for d in day_states)
        box_events.append({
            "line_id": ln.get("id"),
            "ticker": tk,
            "shape_type": ln.get("type"),
            "role": role_code,
            "role_label": daily_collect.role_label(role_code),
            "thesis_id": ln.get("thesis_id"),
            "description": daily_collect.shape_description(ln),
            "note": ln.get("note", ""),
            "whipsaw_rule": ln.get("whipsaw_rule", ""),
            "latest_state": latest.get("box_state"),
            "latest_status": latest.get("status"),
            "current_level": daily_collect.build_chart_line_signal(latest).get("current_level"),
            "week_flags": {
                "whipsaw_defended": had_whipsaw,
                "breakout_up": had_breakout,
                "invalidated": had_inval,
            },
            "week_trace": day_states,
        })

    return {
        "theses": theses_summary,
        "archived_theses_count": len(archive.get("archived_theses", [])),
        "archived_hyps_count": len(archive.get("archived", [])),
        "claims": ledger.get("claims", []),
        "scorecard": ledger.get("scorecard", {}),
        "exclusivity_check": ledger.get("exclusivity_check", {"passed": True, "conflicts": []}),
        "box_events": box_events,
        "chart_line_signals": chart_line_signals,
    }


def fetch_tradingview_scanner(spy_1m_pct: float = 0.0) -> dict:
    """
    TradingView 스캐너 공개 JSON API(브라우저 불필요)로 미국 유동성 통과 종목을 조회해
    1주/1개월 업종별 자금 이동 지도 + 2단 깔때기 다음 주 후보 종목군을 자동 산출.
    """
    cols = [
        "name", "description", "sector", "industry", "close",
        "Perf.W", "Perf.1M", "Perf.3M",
        "market_cap_basic", "average_volume_30d_calc",
        "SMA50", "SMA200",
        "total_revenue_yoy_growth_ttm", "operating_margin",
        "free_cash_flow_ttm", "earnings_per_share_diluted_yoy_growth_ttm",
    ]
    payload = {
        "filter": [
            {"left": "type", "operation": "in_range", "right": ["stock"]},
            {"left": "subtype", "operation": "in_range", "right": ["common"]},
            {"left": "exchange", "operation": "in_range", "right": ["NYSE", "NASDAQ"]},
            {"left": "market_cap_basic", "operation": "egreater", "right": 3_000_000_000},
            {"left": "average_volume_30d_calc", "operation": "egreater", "right": 500_000},
            {"left": "close", "operation": "egreater", "right": 10},
        ],
        "options": {"lang": "en"},
        "symbols": {"query": {"types": []}, "tickers": []},
        "columns": cols,
        "sort": {"sortBy": "market_cap_basic", "sortOrder": "desc"},
        "range": [0, 600],
    }
    req = urllib.request.Request(
        TV_SCAN_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Origin": "https://www.tradingview.com",
            "Referer": "https://www.tradingview.com/",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        raw = json.loads(resp.read().decode("utf-8"))

    rows = []
    for item in raw.get("data", []):
        d = item.get("d") or []
        if len(d) < len(cols):
            continue
        r = dict(zip(cols, d))
        if not r.get("sector") or not r.get("industry") or r.get("close") is None:
            continue
        rows.append(r)

    # 1) 섹터별 1주·1개월 자금 이동 지도
    by_sector = {}
    by_industry = {}
    for r in rows:
        pw = r.get("Perf.W")
        pm = r.get("Perf.1M")
        if pw is None or pm is None:
            continue
        by_sector.setdefault(r["sector"], []).append(r)
        by_industry.setdefault((r["sector"], r["industry"]), []).append(r)

    sector_map = []
    for sec, grp in by_sector.items():
        if len(grp) < 4:
            continue
        w_vals = [g["Perf.W"] for g in grp if g.get("Perf.W") is not None]
        m_vals = [g["Perf.1M"] for g in grp if g.get("Perf.1M") is not None]
        adv_w = sum(1 for v in w_vals if v > 0) / len(w_vals) * 100.0
        sector_map.append({
            "sector": sec,
            "count": len(grp),
            "perf_1w_med": round(statistics.median(w_vals), 2),
            "perf_1m_med": round(statistics.median(m_vals), 2),
            "adv_1w_pct": round(adv_w, 1),
            "leaders": [g["name"] for g in sorted(grp, key=lambda x: x.get("Perf.W") or -999, reverse=True)[:3]],
        })
    sector_map.sort(key=lambda x: x["perf_1w_med"], reverse=True)

    ind_map = []
    for (sec, ind), grp in by_industry.items():
        if len(grp) < 3:
            continue
        w_vals = [g["Perf.W"] for g in grp if g.get("Perf.W") is not None]
        m_vals = [g["Perf.1M"] for g in grp if g.get("Perf.1M") is not None]
        adv_w = sum(1 for v in w_vals if v > 0) / len(w_vals) * 100.0
        ind_map.append({
            "sector": sec,
            "industry": ind,
            "count": len(grp),
            "perf_1w_med": round(statistics.median(w_vals), 2),
            "perf_1m_med": round(statistics.median(m_vals), 2),
            "adv_1w_pct": round(adv_w, 1),
            "leaders": [g["name"] for g in sorted(grp, key=lambda x: x.get("Perf.W") or -999, reverse=True)[:3]],
        })
    ind_map.sort(key=lambda x: x["perf_1w_med"], reverse=True)

    # 2) 2단 깔때기 다음 주 주목 후보 종목 스크리닝 (PER 미사용! 버는 증거 + 이익가속 + 추세 + RS)
    passed = []
    for r in rows:
        close = r.get("close") or 0
        sma50 = r.get("SMA50")
        sma200 = r.get("SMA200")
        rev_g = r.get("total_revenue_yoy_growth_ttm")
        opm = r.get("operating_margin")
        fcf = r.get("free_cash_flow_ttm")
        eps_g = r.get("earnings_per_share_diluted_yoy_growth_ttm")
        pm = r.get("Perf.1M")
        pw = r.get("Perf.W")
        if None in (sma200, pm, pw):
            continue
        rs_1m = round(pm - spy_1m_pct, 2)
        ev_score = sum([
            1 if (rev_g is not None and rev_g > 5) else 0,
            1 if (opm is not None and opm > 10) else 0,
            1 if (fcf is not None and fcf > 0) else 0,
            1 if (eps_g is not None and eps_g > 10) else 0,
            1 if (rev_g is not None and rev_g > 15) else 0,
        ])
        track_a = close > sma200
        track_b = (not track_a) and (sma50 is not None and close > sma50) and (rs_1m > 0)
        if ev_score >= 3 and (track_a or track_b):
            passed.append({
                "ticker": r["name"],
                "name": r.get("description", ""),
                "sector": r["sector"],
                "industry": r["industry"],
                "close": round(close, 2),
                "perf_1w": round(pw, 2),
                "perf_1m": round(pm, 2),
                "rs_1m": rs_1m,
                "vs_200d_pct": round((close / sma200 - 1.0) * 100.0, 2) if sma200 else 0.0,
                "rev_yoy": round(rev_g, 1) if rev_g is not None else None,
                "op_margin": round(opm, 1) if opm is not None else None,
                "eps_yoy": round(eps_g, 1) if eps_g is not None else None,
                "ev_score": ev_score,
                "track": "A" if track_a else "B",
            })

    # 2단계 정렬: 이익 가속(eps_yoy) 순위 + 상대강도(rs_1m) 순위 평균
    by_eps = sorted(passed, key=lambda x: x["eps_yoy"] if x["eps_yoy"] is not None else -999, reverse=True)
    by_rs = sorted(passed, key=lambda x: x["rs_1m"], reverse=True)
    eps_rk = {x["ticker"]: i + 1 for i, x in enumerate(by_eps)}
    rs_rk = {x["ticker"]: i + 1 for i, x in enumerate(by_rs)}
    for x in passed:
        x["rank_score"] = round((eps_rk[x["ticker"]] + rs_rk[x["ticker"]]) / 2.0, 1)
    passed.sort(key=lambda x: x["rank_score"])

    # 트랙 D (D_IPO_VOLUME) 병합: 200일선·실적 이력 누락 대형 주도주를 탈락시키지 않고 자동 편입
    track_d_list = []
    try:
        track_d_list = daily_collect.fetch_track_d_candidates(limit_rank=30, min_mcap=20_000_000_000)
    except Exception:
        track_d_list = []
    existing_tks = {x["ticker"] for x in passed[:15]}
    merged_candidates = list(passed[:15])
    for td in track_d_list:
        if td["ticker"] not in existing_tks:
            merged_candidates.append({
                "ticker": td["ticker"],
                "name": td["name"],
                "sector": td["sector"],
                "industry": td["industry"],
                "close": td["close"],
                "perf_1w": td.get("perf_1w") or 0.0,
                "perf_1m": td.get("perf_1m") or 0.0,
                "rs_1m": round((td.get("perf_1m") or 0.0) - spy_1m_pct, 2),
                "vs_200d_pct": None,
                "rev_yoy": td.get("rev_yoy"),
                "op_margin": td.get("op_margin"),
                "eps_yoy": td.get("eps_yoy"),
                "ev_score": None,
                "track": "D_IPO_VOLUME",
                "dv_rank": td.get("dv_rank"),
                "market_cap_bn": td.get("market_cap_bn"),
                "dollar_vol_bn": td.get("dollar_vol_bn"),
                "track_d_reason": td.get("track_d_reason"),
            })
            existing_tks.add(td["ticker"])

    return {
        "source": "TradingView America Scanner API",
        "scanned_count": len(rows),
        "funnel_passed_count": len(passed),
        "track_d_count": len(track_d_list),
        "track_d_candidates": track_d_list,
        "sectors_top": sector_map[:6],
        "sectors_bottom": list(reversed(sector_map[-4:])) if len(sector_map) >= 4 else [],
        "industries_top": ind_map[:8],
        "industries_bottom": list(reversed(ind_map[-6:])) if len(ind_map) >= 6 else [],
        "candidates": merged_candidates,
    }


def fetch_ticker_fundamentals(ticker: str, bars: list = None, scanner_row: dict = None) -> dict:
    """
    개별 종목의 분기 매출·영업이익률·FCF·EPS·52주 고저·200일선을 수집해요.
    1순위: yfinance(설치 시), 2순위: Yahoo Finance fundamentals-timeseries 공개 JSON API,
    3순위: TradingView 스캐너 행(scanner_row) 폴백.
    """
    fd = {
        "liquidity_ok": True,
        "ev": [1, 1, 1, 1, 0],
        "eps_accel": 0.0,
        "e0": None,
        "e1": None,
        "er_date": None,
        "periods": [],
        "revenue": [],
        "op_margin": [],
        "fcf": [],
    }
    if bars and len(bars) >= 2:
        closes = [float(b["close"]) for b in bars]
        hi52 = max(float(b["high"]) for b in bars[-252:])
        lo52 = min(float(b["low"]) for b in bars[-252:])
        ma200 = sum(closes[-200:]) / min(200, len(closes))
        fd["close"] = round(closes[-1], 2)
        fd["high52"] = round(hi52, 2)
        fd["low52"] = round(lo52, 2)
        fd["ma200"] = round(ma200, 2)

    if scanner_row:
        eps_yoy = scanner_row.get("eps_yoy")
        rev_yoy = scanner_row.get("rev_yoy")
        opm_ttm = scanner_row.get("op_margin")
        if eps_yoy is not None:
            fd["eps_accel"] = round(float(eps_yoy) / 100.0, 2)
        fd["ev"] = [
            1 if (rev_yoy is not None and rev_yoy > 5) else 0,
            1 if (opm_ttm is not None and opm_ttm > 10) else 0,
            1,
            1 if (eps_yoy is not None and eps_yoy > 10) else 0,
            1 if (rev_yoy is not None and rev_yoy > 15) else 0,
        ]

    # 1) yfinance 우선 시도 (설치된 환경)
    got_quarterly = False
    try:
        import yfinance as yf  # type: ignore
        tk = yf.Ticker(ticker)
        inc = tk.quarterly_income_stmt
        cf = tk.quarterly_cashflow
        if inc is not None and not inc.empty:
            cols = list(reversed(list(inc.columns)[:4]))
            rev_row = next((k for k in ("Total Revenue", "Operating Revenue") if k in inc.index), None)
            oi_row = next((k for k in ("Operating Income", "EBIT") if k in inc.index), None)
            fcf_row = next((k for k in ("Free Cash Flow",) if cf is not None and not cf.empty and k in cf.index), None)
            if rev_row:
                periods, revs, opms, fcfs = [], [], [], []
                for col in cols:
                    dstr = col.strftime("%Y-%m-%d")
                    q = (int(dstr[5:7]) - 1) // 3 + 1
                    rv = inc.loc[rev_row, col]
                    if rv is None or rv != rv or float(rv) <= 0:
                        continue
                    rv_b = round(float(rv) / 1e9, 2)
                    oi = inc.loc[oi_row, col] if oi_row else None
                    om = round((float(oi) / float(rv)) * 100.0, 1) if (oi is not None and oi == oi) else 0.0
                    fv = cf.loc[fcf_row, col] if (fcf_row and col in cf.columns) else None
                    fv_b = round(float(fv) / 1e9, 2) if (fv is not None and fv == fv) else 0.0
                    periods.append(f"{dstr[2:4]}Q{q}")
                    revs.append(rv_b)
                    opms.append(om)
                    fcfs.append(fv_b)
                if len(periods) >= 2:
                    fd["periods"], fd["revenue"], fd["op_margin"], fd["fcf"] = periods, revs, opms, fcfs
                    got_quarterly = True
    except Exception:
        pass

    # 2) 순수 표준 라이브러리: Yahoo Finance fundamentals-timeseries v1 API
    if not got_quarterly:
        try:
            now = int(time.time())
            p1 = now - 86400 * 540
            types = "quarterlyTotalRevenue,quarterlyOperatingIncome,quarterlyFreeCashFlow,quarterlyDilutedEPS"
            url = (
                f"https://query1.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/"
                f"{urllib.parse.quote(ticker)}?type={types}&period1={p1}&period2={now}"
            )
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
            raw = json.loads(urllib.request.urlopen(req, timeout=12).read().decode("utf-8"))
            series_map = {}
            for res in raw.get("timeseries", {}).get("result", []):
                tlist = res.get("meta", {}).get("type") or []
                if not tlist:
                    continue
                tname = tlist[0]
                entries = res.get(tname) or []
                series_map[tname] = {
                    e.get("asOfDate"): e.get("reportedValue", {}).get("raw")
                    for e in entries
                    if e.get("asOfDate") and e.get("reportedValue", {}).get("raw") is not None
                }
            rev_m = series_map.get("quarterlyTotalRevenue", {})
            oi_m = series_map.get("quarterlyOperatingIncome", {})
            fcf_m = series_map.get("quarterlyFreeCashFlow", {})
            eps_m = series_map.get("quarterlyDilutedEPS", {})
            dates = sorted(rev_m.keys())[-4:]
            if len(dates) >= 2:
                periods, revs, opms, fcfs, eps_vals = [], [], [], [], []
                for d in dates:
                    rv = float(rev_m[d])
                    if rv <= 0:
                        continue
                    q = (int(d[5:7]) - 1) // 3 + 1
                    periods.append(f"{d[2:4]}Q{q}")
                    revs.append(round(rv / 1e9, 2))
                    oi = oi_m.get(d)
                    opms.append(round((float(oi) / rv) * 100.0, 1) if oi is not None else 0.0)
                    fv = fcf_m.get(d)
                    fcfs.append(round(float(fv) / 1e9, 2) if fv is not None else 0.0)
                    if d in eps_m:
                        eps_vals.append(round(float(eps_m[d]), 2))
                if len(periods) >= 2:
                    fd["periods"] = periods
                    fd["revenue"] = revs
                    fd["op_margin"] = opms
                    fd["fcf"] = fcfs
                    if eps_vals:
                        fd["e0"] = round(sum(eps_vals[-4:]), 2)
                        fd["e1"] = round(eps_vals[-1] * 4, 2)
                    # 버는 증거 5요소 자동 보강 (매출가속, 마진확대, FCF+, 이익가속, 성장성)
                    rev_up = len(revs) >= 2 and revs[-1] > revs[0]
                    mar_up = len(opms) >= 2 and opms[-1] >= opms[0]
                    fcf_pos = len(fcfs) >= 1 and fcfs[-1] > 0
                    eps_up = len(eps_vals) >= 2 and eps_vals[-1] > eps_vals[0]
                    fd["ev"] = [
                        1 if rev_up else 0,
                        1 if mar_up else 0,
                        1 if fcf_pos else 0,
                        1 if (eps_up or fd["eps_accel"] > 0.1) else 0,
                        1 if (revs[-1] > revs[-2] if len(revs) >= 2 else False) else 0,
                    ]
                    if fd["eps_accel"] == 0.0 and len(eps_vals) >= 2 and abs(eps_vals[0]) > 1e-6:
                        fd["eps_accel"] = round((eps_vals[-1] - eps_vals[0]) / abs(eps_vals[0]), 2)
                    got_quarterly = True
        except Exception:
            pass

    # 3) 분기 시계열이 없는 종목(일부 ETF·ADR 등)은 스캐너/추정치 폴백으로 빈 차트 방지
    if not got_quarterly:
        fd["quarterly_missing"] = True
        fd["periods"] = ["TTM"]
        if scanner_row:
            opm = scanner_row.get("op_margin")
            fd["op_margin"] = [round(float(opm), 1)] if opm is not None else [0.0]
        if fd.get("e0") is not None and fd.get("e1") is not None:
            fd["eps_series"] = [fd["e0"], fd["e1"]]
        else:
            fd["eps_series"] = [0.0, 0.0]

    return fd


NON_EQUITY_SYMBOLS = {
    "NQ=F", "ES=F", "RTY=F", "YM=F", "^GSPC", "^NDX", "^RUT",
    "US02Y", "US10Y", "US30Y", "US03MY", "HYG/IEF", "DXY", "VIX", "MOVE",
    "XCUUSD", "XAUUSD", "WTICOUSD", "BCOUSD", "BTCUSDT",
}


def collect_supplemental_market_data(
    tickers: list,
    existing_bars: dict = None,
    existing_fds: dict = None,
    scanner_map: dict = None,
    need_bars_only: set = None,
    force_refresh: bool = False,
) -> tuple:
    """
    주간 스캐너 후보·활성 시나리오·작도·본문 소환 종목 중 번들에 없거나 최신화가 필요한 티커의
    최근 1년 일봉 OHLCV(bars)와 분기 실적(fundamentals)을 병렬 수집해요.
    반환: (bars_out, fds_out, uni_meta_out)
    """
    existing_bars = existing_bars or {}
    existing_fds = existing_fds or {}
    scanner_map = scanner_map or {}
    need_bars_only = set(need_bars_only or set())

    unique_tks = []
    for t in tickers:
        t = str(t or "").strip()
        if t and t not in unique_tks and t not in daily_collect.SKIP_DIRECT_YF:
            unique_tks.append(t)

    bar_targets = []
    fd_targets = []
    for t in unique_tks:
        cur_b = existing_bars.get(t) or []
        if force_refresh or len(cur_b) < 200:
            bar_targets.append(t)
        is_eq = (t not in NON_EQUITY_SYMBOLS) and (t not in need_bars_only) and (not t.startswith("^")) and ("=" not in t) and ("/" not in t)
        cur_fd = existing_fds.get(t)
        if is_eq and (force_refresh or not cur_fd or (cur_fd.get("quarterly_missing") and not cur_fd.get("revenue"))):
            fd_targets.append(t)

    bars_out = {}
    if bar_targets:
        def _fetch_b(sym):
            yf_sym = daily_collect.UNIVERSE_YF_MAP.get(sym, sym)
            return sym, daily_collect.fetch_yahoo_bars(yf_sym, sym, "1y")

        with ThreadPoolExecutor(max_workers=6) as ex:
            futs = [ex.submit(_fetch_b, sym) for sym in bar_targets]
            for fut in as_completed(futs):
                try:
                    sym, nb = fut.result()
                    if nb:
                        bars_out[sym] = nb
                except Exception as e:
                    print(f"[경고] 주간 보충 시세 수집 실패: {e}", file=sys.stderr)

    fds_out = {}
    if fd_targets:
        def _fetch_f(sym):
            b = bars_out.get(sym) or existing_bars.get(sym)
            return sym, fetch_ticker_fundamentals(sym, bars=b, scanner_row=scanner_map.get(sym))

        with ThreadPoolExecutor(max_workers=6) as ex:
            futs = [ex.submit(_fetch_f, sym) for sym in fd_targets]
            for fut in as_completed(futs):
                try:
                    sym, fd = fut.result()
                    if fd:
                        fds_out[sym] = fd
                except Exception as e:
                    print(f"[경고] 주간 펀더멘털 수집 실패: {e}", file=sys.stderr)

    uni_meta_out = {}
    for t in unique_tks:
        sr = scanner_map.get(t)
        if sr:
            uni_meta_out[t] = {
                "name": sr.get("name") or t,
                "group": f"주간 스캐너 · {sr.get('sector') or '미국 주식'}",
                "grade": f"스캐너 통과 (트랙 {sr.get('track', 'A')})",
                "badge": "스캐너",
                "unit": "$",
                "dec": 2,
            }
        elif t in bars_out or t in fds_out:
            uni_meta_out[t] = {
                "name": t,
                "group": "주간 관찰 종목",
                "grade": "주간 관찰",
                "badge": "관찰",
                "unit": "$",
                "dec": 2,
            }
    return bars_out, fds_out, uni_meta_out


def normalize_weekly_prediction(p: dict) -> dict:
    """과거 텍스트형(ticker/expires/result)과 신규 구조화형(target_symbol/check/deadline/status)을 양방향 호환 정규화."""
    item = dict(p or {})
    sym = item.get("target_symbol") or item.get("ticker") or ""
    dl = item.get("deadline") or item.get("expires") or ""
    st = item.get("status") or item.get("result") or "진행 중"
    if st == "진행중":
        st = "진행 중"
    item["target_symbol"] = sym
    item["ticker"] = sym
    item["deadline"] = dl
    item["expires"] = dl
    item["status"] = st
    item["result"] = st
    item.setdefault("actual_value", None)
    item.setdefault("graded_at", None)
    return item


def _check_direction(chk: dict):
    """방향 충돌(조기 오답) 감지용 부호: 상방(+1) vs 하방(-1)."""
    if not isinstance(chk, dict):
        return 0
    op = str(chk.get("op") or "").strip().lower()
    if op in (">=", ">", ">ma200"):
        return 1
    if op in ("<=", "<", "<ma200"):
        return -1
    return 0


def merge_weekly_predictions(existing_list: list, new_list: list, asof: str) -> list:
    """
    주간 예측 병합 규칙:
      1) 동일 종목(target_symbol)·동일 만기(deadline) 중복 예측 금지.
      2) 진행 중인 동일 종목 예측의 방향을 뒤집는 새 예측이 들어오면 기존 예측을 '조기 오답' 처리.
    """
    merged = [normalize_weekly_prediction(x) for x in (existing_list or [])]
    for raw_new in (new_list or []):
        np = normalize_weekly_prediction(raw_new)
        pid = np.get("id")
        sym = (np.get("target_symbol") or "").upper()
        dl = np.get("deadline") or ""
        new_dir = _check_direction(np.get("check"))

        # 같은 ID가 이미 있으면 스킵 (이미 채점된 이력 보존)
        if pid and any(x.get("id") == pid for x in merged):
            continue

        # 동일 종목 진행 중 예측과 충돌/중복 검사
        duplicate = False
        for old in merged:
            if (old.get("target_symbol") or "").upper() != sym:
                continue
            old_dir = _check_direction(old.get("check"))
            if old.get("deadline") == dl:
                # 같은 종목·같은 만기: 방향이 반대면 기존 조기 오답 처리, 같거나 불명이면 중복 차단
                if old.get("status") == "진행 중" and new_dir != 0 and old_dir != 0 and new_dir == -old_dir:
                    old["status"] = "조기 오답"
                    old["result"] = "조기 오답"
                    old["graded_at"] = asof
                    old["grade_note"] = f"{asof} 반대 방향 예측({pid})으로 입장 전환되어 조기 오답 처리"
                else:
                    duplicate = True
                break
            elif old.get("status") == "진행 중" and new_dir != 0 and old_dir != 0 and new_dir == -old_dir:
                old["status"] = "조기 오답"
                old["result"] = "조기 오답"
                old["graded_at"] = asof
                old["grade_note"] = f"{asof} 반대 방향 예측({pid})으로 입장 전환되어 조기 오답 처리"

        if not duplicate:
            merged.insert(0, np)
    return merged


def grade_weekly_predictions(preds: list, bars_map: dict, macro_atlas: dict, asof: str) -> tuple:
    """
    미채점 weekly_predictions를 직전 금요일 종가(bars_map) 및 16대 매크로(macro_atlas)와 대조해 자동 채점해요.
    반환: (갱신된 예측 리스트, 성적표 scorecard dict)
    """
    atlas_by_id = {it["id"]: it for it in ((macro_atlas or {}).get("items") or []) if it.get("id")}
    updated = []
    for raw in (preds or []):
        p = normalize_weekly_prediction(raw)
        chk = p.get("check")
        dl = p.get("deadline") or ""
        if p["status"] == "진행 중" and isinstance(chk, dict) and dl and asof >= dl:
            ctype = str(chk.get("type") or "price").lower()
            op = str(chk.get("op") or "").strip().lower()
            target = chk.get("target")
            sym = p.get("target_symbol") or ""
            actual = None
            hit = None

            if ctype == "macro":
                it = atlas_by_id.get(sym)
                if it and it.get("value") is not None:
                    actual = float(it["value"])
                    if op == ">=" and target is not None:
                        hit = actual >= float(target)
                    elif op == "<=" and target is not None:
                        hit = actual <= float(target)
            else:
                bars = (bars_map or {}).get(sym) or []
                # deadline 이하 마지막 거래일 종가 사용
                elig = [b for b in bars if (b.get("time") or "") <= dl] or bars
                if elig:
                    closes = [float(b["close"]) for b in elig]
                    actual = round(closes[-1], 2)
                    ma200 = sum(closes[-200:]) / min(200, len(closes)) if closes else None
                    if op == ">=" and target is not None:
                        hit = actual >= float(target)
                    elif op == "<=" and target is not None:
                        hit = actual <= float(target)
                    elif op == ">ma200" and ma200 is not None:
                        hit = actual > ma200
                    elif op == "<ma200" and ma200 is not None:
                        hit = actual < ma200

            if hit is not None:
                p["status"] = "적중" if hit else "오답"
                p["result"] = p["status"]
                p["actual_value"] = actual
                p["graded_at"] = asof
        updated.append(p)

    graded_items = [x for x in updated if x.get("status") in ("적중", "오답", "조기 오답")]
    hit_cnt = sum(1 for x in graded_items if x.get("status") == "적중")
    miss_cnt = sum(1 for x in graded_items if x.get("status") == "오답")
    early_cnt = sum(1 for x in graded_items if x.get("status") == "조기 오답")
    in_prog = sum(1 for x in updated if x.get("status") == "진행 중")
    graded_cnt = len(graded_items)
    rate = round((hit_cnt / graded_cnt) * 100.0, 1) if graded_cnt else None
    scorecard = {
        "total": len(updated),
        "graded": graded_cnt,
        "hit": hit_cnt,
        "miss": miss_cnt,
        "early_miss": early_cnt,
        "in_progress": in_prog,
        "hit_rate_pct": rate,
        "small_sample": graded_cnt < 20,
    }
    return updated, scorecard


def main():
    parser = argparse.ArgumentParser(description="Curve Report v2.3 주간 데이터 집계기")
    parser.add_argument("--asof-only", action="store_true", help="기준 금요일 날짜 계산 및 중복 발행 여부만 확인")
    parser.add_argument("--asof", type=str, default=None, help="기준 날짜 직접 지정 (YYYY-MM-DD)")
    parser.add_argument("--offline", action="store_true", help="외부 API 호출 없이 로컬 번들로만 집계")
    args = parser.parse_args()

    asof = args.asof or latest_friday_iso()
    already = check_already_published(asof)
    if args.asof_only:
        print(json.dumps({"asof": asof, "already": already}, ensure_ascii=False))
        return

    os.makedirs(WEEKLY_DIR, exist_ok=True)
    lines_doc = load_json(os.path.join(DATA_DIR, "lines.json"), {"lines": []})
    ledger_doc = load_json(os.path.join(DATA_DIR, "ledger.json"), {})

    bundle_bars = {}
    bundle_uni = {}
    bundle_fds = {}
    bundle_atlas = None
    if os.path.exists(BUNDLE_PATH):
        raw = open(BUNDLE_PATH, "r", encoding="utf-8").read()
        bundle = json.loads(raw.split("window.CR_SAMPLE = ", 1)[1].rstrip().rstrip(";"))
        bundle_bars = bundle.get("BARS", {})
        bundle_uni = bundle.get("UNIVERSE", {})
        bundle_fds = bundle.get("FACTS_STATIC", {}).get("fundamentals", {})
        bundle_atlas = bundle.get("FACTS_STATIC", {}).get("macro_atlas")

    yf_map = {}
    if args.offline:
        macro_atlas = bundle_atlas
        bars_map = dict(bundle_bars)
    else:
        fred_map = {}
        for fid in daily_collect.FRED_SERIES:
            try:
                fred_map[fid] = daily_collect.fetch_fred_csv(fid)
            except Exception as e:
                print(f"[경고] FRED {fid} 수집 실패: {e}", file=sys.stderr)
        # 금요일 금리는 FRED에 월요일에야 올라와요 → 재무부 일일 수익률로 금요일 값까지 채움 (2026-12-12)
        try:
            added = daily_collect.merge_treasury_into_fred(fred_map, daily_collect.fetch_treasury_daily(asof), asof)
            print(f"[금리] 재무부 당일 값 보강: {added if added else '없음'}")
        except Exception as e:
            print(f"[경고] 재무부 일일 수익률 수집 실패 — FRED 값에 '(전날 값)' 꼬리표로 진행: {e}", file=sys.stderr)

        extra_yf = list(daily_collect.CORE_YF_SYMBOLS) + [
            ("^GSPC", "^GSPC"), ("^NDX", "^NDX"), ("^RUT", "^RUT"), ("IGV", "IGV"),
        ]
        seen_keys = set()
        for yf_sym, key in extra_yf:
            if key in seen_keys:
                continue
            seen_keys.add(key)
            try:
                yf_map[key] = daily_collect.fetch_yahoo_bars(yf_sym, key, "1y")
            except Exception as e:
                print(f"[경고] Yahoo {yf_sym}({key}) 수집 실패: {e}", file=sys.stderr)

        if "HYG" in yf_map and "IEF" in yf_map:
            hb = {b["time"]: b for b in yf_map["HYG"]}
            ib = {b["time"]: b for b in yf_map["IEF"]}
            yf_map["HYG/IEF"] = [
                {"time": t, "open": round(hb[t]["open"]/ib[t]["open"], 4), "high": round(hb[t]["high"]/max(ib[t]["low"], 1e-6), 4),
                 "low": round(hb[t]["low"]/max(ib[t]["high"], 1e-6), 4), "close": round(hb[t]["close"]/ib[t]["close"], 4), "volume": hb[t]["volume"]}
                for t in sorted(set(hb) & set(ib)) if ib[t]["close"] > 0 and ib[t]["open"] > 0
            ]

        macro_atlas = daily_collect.build_macro_atlas(fred_map, yf_map)
        bars_map = {**bundle_bars, **yf_map}

    # 실제 시장 마지막 거래일 확인 (금요일 휴장 대응)
    spy_bars = yf_map.get("SPY") or yf_map.get("^GSPC") or bars_map.get("SPY") or []
    market_asof = spy_bars[-1]["time"] if spy_bars else asof
    spy_1m_pct = round((spy_bars[-1]["close"] / spy_bars[-22]["close"] - 1.0) * 100.0, 2) if len(spy_bars) >= 22 else 0.0

    scanner_data = {"source": "offline", "scanned_count": 0, "sectors_top": [], "sectors_bottom": [], "industries_top": [], "industries_bottom": [], "candidates": []}
    if not args.offline:
        try:
            scanner_data = fetch_tradingview_scanner(spy_1m_pct=spy_1m_pct)
        except Exception as e:
            print(f"[경고] TradingView 스캐너 호출 실패 (로컬 폴백): {e}", file=sys.stderr)
            scanner_data["error"] = str(e)

    # 스캐너 상위 15 + 활성 시나리오 + 감시 종목의 1년 일봉(BARS) & 펀더멘털(fundamentals) 자동 보충 수집
    scanner_cands = scanner_data.get("candidates") or []
    scanner_map = {c["ticker"]: c for c in scanner_cands if c.get("ticker")}
    thesis_tks = [
        st["ticker"]
        for th in (ledger_doc.get("theses") or [])
        for st in (th.get("target_stocks") or [])
        if st.get("ticker")
    ]
    line_tks = [l["ticker"] for l in (lines_doc.get("lines") or []) if l.get("ticker")]
    pred_tks = [
        p.get("target_symbol") or p.get("ticker")
        for p in (ledger_doc.get("weekly_predictions") or [])
        if (p.get("check") or {}).get("type", "price") != "macro" and (p.get("target_symbol") or p.get("ticker"))
    ]
    supp_tickers = list(scanner_map.keys())[:22] + [td["ticker"] for td in (scanner_data.get("track_d_candidates") or [])] + thesis_tks + line_tks + pred_tks

    supp_bars, supp_fds, supp_uni = ({}, {}, {})
    if not args.offline and supp_tickers:
        supp_bars, supp_fds, supp_uni = collect_supplemental_market_data(
            supp_tickers,
            existing_bars=bars_map,
            existing_fds=bundle_fds,
            scanner_map=scanner_map,
        )
        for k, v in supp_bars.items():
            if v:
                bars_map[k] = daily_collect.merge_bars(bars_map.get(k, []), v, max_len=520)

    macro_weekly = enrich_macro_weekly(macro_atlas)
    # 지표 날짜가 주간 기준일보다 이르면 꼬리표 (예: 하이일드 가산금리는 하루 늦음)
    if macro_weekly:
        macro_weekly["market_date"] = asof
        for it in macro_weekly.get("items") or []:
            ia = (it.get("asof") or "")[:10]
            it["is_stale"] = bool(ia) and ia < asof
            it["asof_tag"] = f"({ia[5:7]}/{ia[8:10]} 기준)" if it["is_stale"] else ""
    # 신호판도 주간 기준일로 다시 계산 (데일리와 같은 규칙)
    try:
        prev_facts = load_json(os.path.join(DATA_DIR, "facts.json"), {})
        w_signals, w_stage, w_infl = daily_collect.compute_signals(macro_weekly, bars_map, asof, ledger_doc, prev_signals=prev_facts.get("signals"))
    except Exception as e:
        print(f"[경고] 신호판 계산 실패: {e}", file=sys.stderr)
        w_signals, w_stage, w_infl = [], {}, {}
    indices_weekly = summarize_weekly_indices(yf_map, bundle_bars)
    ledger_weekly = summarize_weekly_ledger_and_boxes(lines_doc, bars_map)

    # 미채점 주간 예측 자동 채점 (직전 금요일 종가·매크로 대조)
    graded_wpreds, wpred_scorecard = grade_weekly_predictions(
        ledger_doc.get("weekly_predictions") or [],
        bars_map,
        macro_weekly,
        asof,
    )
    ledger_weekly["weekly_predictions"] = graded_wpreds
    ledger_weekly["weekly_prediction_scorecard"] = wpred_scorecard

    # 신규 상장주(200일선 부재) 전용 지표 계산
    weekly_ipo_metrics = {}
    for sym, bs in bars_map.items():
        if bs and len(bs) < 200:
            im = daily_collect.compute_ipo_metrics(bs)
            if im:
                weekly_ipo_metrics[sym] = im
    for td in (scanner_data.get("track_d_candidates") or []):
        if td["ticker"] in weekly_ipo_metrics:
            td["ipo_metrics"] = weekly_ipo_metrics[td["ticker"]]

    weekly_facts = {
        "asof": asof,
        "market_asof": market_asof,
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "already_published": already,
        "macro_atlas": macro_weekly,
        "signals": w_signals,
        "signal_stage": w_stage,
        "signal_inflection": w_infl,
        "indices": indices_weekly,
        "ledger_review": ledger_weekly,
        "chart_line_signals": ledger_weekly.get("chart_line_signals", []),
        "track_d_candidates": scanner_data.get("track_d_candidates") or [],
        "ipo_metrics": weekly_ipo_metrics,
        "money_flow_scanner": scanner_data,
        "bars": supp_bars,
        "fundamentals": supp_fds,
        "universe_meta": supp_uni,
    }
    out_path = os.path.join(WEEKLY_DIR, f"facts_{asof}.json")
    save_json(out_path, weekly_facts)
    wb_msg = ""
    if not args.offline and bundle_uni:
        try:
            wb_info = daily_collect.sync_workbench_bars_4y(
                bundle_uni,
                fred_map=fred_map if "fred_map" in locals() else None,
                fallback_bars=bars_map,
                only_missing=False,
            )
            wb_msg = f" | wb_4y={wb_info['symbols']}종({wb_info['size_bytes']/1024/1024:.2f}MB)"
        except Exception as e:
            print(f"[경고] 주간 4Y 작업대 캔들 동기화 실패: {e}", file=sys.stderr)
    print(
        f"WEEKLY COLLECT OK ({asof}, market_asof={market_asof}): "
        f"macro={macro_weekly['count'] if macro_weekly else 0}/16 | "
        f"indices={len(indices_weekly)} | box_events={len(ledger_weekly['box_events'])} | "
        f"tv_scanned={scanner_data.get('scanned_count', 0)} (passed={scanner_data.get('funnel_passed_count', 0)}) | "
        f"supp_bars={len(supp_bars)}, supp_fds={len(supp_fds)} | "
        f"wpreds_graded={wpred_scorecard['graded']}/{wpred_scorecard['total']}{wb_msg}"
    )


if __name__ == "__main__":
    main()
