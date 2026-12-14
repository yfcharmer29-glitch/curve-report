"""TradingView 미국 스캐너 공용 모듈 (2026-12-12, 3-2).

collect_weekly.py에 있던 스캐너를 둘로 나눠 옮겼어요.
  ① scan_rows()          원자료 조회 (주간·데일리 공용)
  ② aggregate_weekly()   주간 집계 — 옮기기 전과 결과가 똑같아요 (트랙 D 병합은 collect_weekly.py에 그대로)
  ③ aggregate_daily()    데일리 집계 — 업종별 거래대금 가중 1일 등락률 (사용자 11/19 결정)
collect.py와 collect_weekly.py가 둘 다 여기서 가져다 써요.
"""
import datetime as dt
import json
import statistics
import urllib.request

TV_SCAN_URL = "https://scanner.tradingview.com/america/scan"
BASE_COLS = [
    "name", "description", "sector", "industry", "close",
    "Perf.W", "Perf.1M", "Perf.3M",
    "market_cap_basic", "average_volume_30d_calc",
    "SMA50", "SMA200",
    "total_revenue_yoy_growth_ttm", "operating_margin",
    "free_cash_flow_ttm", "earnings_per_share_diluted_yoy_growth_ttm",
]
DAILY_COLS = ("change", "Value.Traded")  # 데일리용으로만 더 받는 칸 (1일 등락률 %, 거래대금 $)
QUARTERLY_COLS = ("Perf.6M", "Perf.Y")    # 분기 전망용으로만 더 받는 칸 (6개월·1년 등락률 %)
SCORE_COLS = (
    "total_revenue_yoy_growth_fq",
    "earnings_per_share_diluted_ttm",
    "earnings_per_share_diluted_yoy_growth_fq",
    "earnings_per_share_forecast_next_fq",
    "earnings_release_next_date",
)  # 유니버스 전 종목 점수 칸(ev·eps_accel·e0·e1·er_date) 매일 동일 경로 계산용
BLINDSPOT_COLS = (
    "Value.Traded",
    "change",
    "capital_expenditures_ttm",
    "total_revenue_ttm",
    "earnings_release_next_date",  # 단기 수급 기록(flow_log.py) 다음 실적 예정일(신호 ①) — 같은 호출에 칸 하나만 더함
)  # 사각지대 장부(scripts/missed.py) 전용 선택 칸 — 기본 scan_rows 호출은 그대로 둠


def scan_liquidity_rows(min_mcap=5_000_000_000, min_val_traded=50_000_000, extra_cols=(), limit=2000, urlopen=None, timeout=20):
    """사각지대 장부용 유동성 통과 미국 보통주 전체(기본 시총 50억$ 이상 · 거래대금 5천만$ 이상)를 조회해요.
    기존 데일리·주간 scan_rows()의 기본 호출과 출력은 건드리지 않아요."""
    cols = list(BASE_COLS) + [c for c in (list(BLINDSPOT_COLS) + list(extra_cols)) if c not in BASE_COLS]
    payload = {
        "filter": [
            {"left": "type", "operation": "in_range", "right": ["stock"]},
            {"left": "subtype", "operation": "in_range", "right": ["common"]},
            {"left": "exchange", "operation": "in_range", "right": ["NYSE", "NASDAQ"]},
            {"left": "market_cap_basic", "operation": "egreater", "right": int(min_mcap)},
            {"left": "Value.Traded", "operation": "egreater", "right": int(min_val_traded)},
        ],
        "options": {"lang": "en"},
        "symbols": {"query": {"types": []}, "tickers": []},
        "columns": cols,
        "sort": {"sortBy": "market_cap_basic", "sortOrder": "desc"},
        "range": [0, int(limit)],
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
    opener = urlopen or urllib.request.urlopen
    fetched_at = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    with opener(req, timeout=timeout) as resp:
        raw = json.loads(resp.read().decode("utf-8"))

    rows = []
    for item in raw.get("data", []):
        d = item.get("d") or []
        if len(d) < len(cols):
            continue
        r = dict(zip(cols, d))
        if not r.get("name") or r.get("close") is None:
            continue
        rows.append(r)
    return rows, fetched_at


def scan_rows(extra_cols=(), urlopen=None, timeout=20):
    """유동성 통과 미국 보통주(시총 30억$ 이상 · 30일 평균 거래량 50만 이상 · 10$ 이상) 최대 600개를 받아요.
    돌려주는 값: (rows, fetched_at_utc)."""
    cols = list(BASE_COLS) + [c for c in extra_cols if c not in BASE_COLS]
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
    opener = urlopen or urllib.request.urlopen
    fetched_at = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    with opener(req, timeout=timeout) as resp:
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
    return rows, fetched_at


def aggregate_weekly(rows, spy_1m_pct=0.0):
    """주간 집계: 섹터·업종 1주/1개월 지도 + 2단 깔때기 통과 후보(정렬됨). collect_weekly 옛 코드와 같은 계산."""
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

    by_eps = sorted(passed, key=lambda x: x["eps_yoy"] if x["eps_yoy"] is not None else -999, reverse=True)
    by_rs = sorted(passed, key=lambda x: x["rs_1m"], reverse=True)
    eps_rk = {x["ticker"]: i + 1 for i, x in enumerate(by_eps)}
    rs_rk = {x["ticker"]: i + 1 for i, x in enumerate(by_rs)}
    for x in passed:
        x["rank_score"] = round((eps_rk[x["ticker"]] + rs_rk[x["ticker"]]) / 2.0, 1)
    passed.sort(key=lambda x: x["rank_score"])
    return {"rows_count": len(rows), "sector_map": sector_map, "ind_map": ind_map, "passed": passed}


def _avg_value(r):
    """평소 거래대금 어림값($): 30일 평균 거래량 × 오늘 종가. 자료가 없으면 None."""
    v, c = r.get("average_volume_30d_calc"), r.get("close")
    try:
        return float(v) * float(c) if v and c and float(v) > 0 and float(c) > 0 else None
    except (TypeError, ValueError):
        return None


def _vt_x30(grp, min_cover=0.8):
    """묶음의 '평소 거래대금 대비 배수'. 평소값이 있는 종목이 80% 이상일 때만, 그 종목들끼리 견줘요."""
    pairs = [(g["Value.Traded"], _avg_value(g)) for g in grp]
    pairs = [(vt, av) for vt, av in pairs if av]
    if not grp or len(pairs) / len(grp) < min_cover:
        return None
    den = sum(av for _, av in pairs)
    return round(sum(vt for vt, _ in pairs) / den, 2) if den > 0 else None


VT_X30_NOTE = "vt_x30 = 오늘 거래대금 ÷ (30일 평균 거래량 × 오늘 종가). 평소 거래대금 대비 배수를 어림한 값이에요(1.0 = 평소)."


def aggregate_daily(rows, top_n=8, min_count=3):
    """데일리 집계: 업종별 거래대금 가중 1일 등락률·중앙값·상승 비율·거래대금 비중·평소 대비 배수·거래대금 상위 3종목."""
    use = [r for r in rows if r.get("change") is not None and (r.get("Value.Traded") or 0) > 0]
    total_vt = sum(r["Value.Traded"] for r in use) or 1.0
    by_ind = {}
    for r in use:
        by_ind.setdefault((r["sector"], r["industry"]), []).append(r)
    out = []
    for (sec, ind), grp in by_ind.items():
        if len(grp) < min_count:
            continue
        vt = sum(g["Value.Traded"] for g in grp)
        out.append({
            "sector": sec,
            "industry": ind,
            "count": len(grp),
            "chg_vw": round(sum(g["change"] * g["Value.Traded"] for g in grp) / vt, 2),
            "chg_med": round(statistics.median(g["change"] for g in grp), 2),
            "adv_pct": round(sum(1 for g in grp if g["change"] > 0) / len(grp) * 100.0, 1),
            "vt_share_pct": round(vt / total_vt * 100.0, 2),
            "vt_bn": round(vt / 1e9, 2),
            "vt_x30": _vt_x30(grp),
            "top_by_value": [{"ticker": g["name"], "chg": round(g["change"], 2), "vt_bn": round(g["Value.Traded"] / 1e9, 2),
                              "vt_x30": _vt_x30([g], min_cover=1.0)}
                             for g in sorted(grp, key=lambda x: x["Value.Traded"], reverse=True)[:3]],
        })
    out.sort(key=lambda x: x["chg_vw"], reverse=True)
    return {
        "industries_top": out[:top_n],
        "industries_bottom": list(reversed(out[-top_n:])) if len(out) > top_n else [],
        "industry_count": len(out),
        "scanned_count": len(use),
        "market_vt_x30": _vt_x30(use),
        "universe_note": "미국 대형주(NYSE·나스닥 보통주, 시총 30억$ 이상, 시총 상위 600개) 기준이에요.",
        "vt_x30_note": VT_X30_NOTE,
    }


def freshness_check(rows, bars_map, market_date, refs=("AAPL", "MSFT", "NVDA"), tol_pp=0.1):
    """스캐너 1일 등락률(change)을 기준일 일봉 등락률과 대조해요. 0.1%p 넘게 다르면 stale."""
    by = {r["name"]: r for r in rows}
    checks = []
    for t in refs:
        bars = [b for b in (bars_map.get(t) or []) if b.get("time", "") <= market_date]
        r = by.get(t)
        if not r or r.get("change") is None or len(bars) < 2 or bars[-1]["time"] != market_date:
            checks.append({"ticker": t, "ok": None, "why": "대조할 자료 없음"})
            continue
        bar_chg = (bars[-1]["close"] / bars[-2]["close"] - 1) * 100
        diff = abs(bar_chg - r["change"])
        checks.append({"ticker": t, "scanner_chg": round(r["change"], 2), "bar_chg": round(bar_chg, 2), "diff_pp": round(diff, 3), "ok": diff <= tol_pp})
    usable = [c for c in checks if c["ok"] is not None]
    stale = (not usable) or any(not c["ok"] for c in usable)
    return {"stale": stale, "checks": checks, "rule": f"AAPL·MSFT·NVDA 스캐너 1일 등락률이 {market_date} 일봉 등락률과 {tol_pp}%p 안이어야 당일 자료로 씀"}


def aggregate_quarterly(rows, spy_rets=None, min_count=3):
    """분기 전망 집계: 업종별 1M·3M·6M·1Y 중앙값 등락률 및 SPY 대비 초과수익(ex_spy_*).
    기존 aggregate_weekly / aggregate_daily 출력은 건드리지 않아요."""
    spy_rets = spy_rets or {}
    s1m = spy_rets.get("1M")
    s3m = spy_rets.get("3M")
    s6m = spy_rets.get("6M")
    s1y = spy_rets.get("1Y")

    by_ind = {}
    for r in rows or []:
        sec = r.get("sector")
        ind = r.get("industry")
        if not sec or not ind:
            continue
        by_ind.setdefault((sec, ind), []).append(r)

    def _med(vals):
        clean = [float(v) for v in vals if v is not None]
        return round(statistics.median(clean), 2) if clean else None

    def _ex(v, ref):
        if v is None or ref is None:
            return None
        return round(v - float(ref), 2)

    industries = []
    for (sec, ind), grp in by_ind.items():
        if len(grp) < min_count:
            continue
        m1 = _med([g.get("Perf.1M") for g in grp])
        m3 = _med([g.get("Perf.3M") for g in grp])
        m6 = _med([g.get("Perf.6M") for g in grp])
        m1y = _med([g.get("Perf.Y") for g in grp])
        if m1 is None and m3 is None:
            continue
        adv_3m_vals = [g.get("Perf.3M") for g in grp if g.get("Perf.3M") is not None]
        adv_3m = round(sum(1 for v in adv_3m_vals if v > 0) / len(adv_3m_vals) * 100.0, 1) if adv_3m_vals else None
        leaders = [
            g["name"]
            for g in sorted(grp, key=lambda x: x.get("Perf.3M") if x.get("Perf.3M") is not None else -9999, reverse=True)[:3]
            if g.get("name")
        ]
        industries.append({
            "sector": sec,
            "industry": ind,
            "count": len(grp),
            "perf_1m_med": m1,
            "perf_3m_med": m3,
            "perf_6m_med": m6,
            "perf_1y_med": m1y,
            "ex_spy_1m": _ex(m1, s1m),
            "ex_spy_3m": _ex(m3, s3m),
            "ex_spy_6m": _ex(m6, s6m),
            "ex_spy_1y": _ex(m1y, s1y),
            "adv_3m_pct": adv_3m,
            "leaders": leaders,
        })

    industries.sort(key=lambda x: (x["perf_3m_med"] is not None, x["perf_3m_med"] if x["perf_3m_med"] is not None else -9999), reverse=True)
    return {
        "rows_count": len(rows or []),
        "industry_count": len(industries),
        "spy_rets": {"1M": s1m, "3M": s3m, "6M": s6m, "1Y": s1y},
        "industries": industries,
        "industries_top_3m": industries[:10],
        "industries_bottom_3m": list(reversed(industries[-10:])) if len(industries) >= 10 else list(reversed(industries)),
    }


def scan_tickers(tickers, urlopen=None, timeout=20):
    """유니버스 종목 전체(상위 600 밖 종목 포함)의 최신 실적·추정치 칸을 1회 요청으로 조회해요.
    돌려주는 값: ({ticker: row_dict}, fetched_at_utc)."""
    tks = sorted({str(t).strip().upper() for t in (tickers or []) if t and "=" not in str(t) and "/" not in str(t) and not str(t).startswith("^")})
    fetched_at = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    if not tks:
        return {}, fetched_at
    cols = list(BASE_COLS) + [c for c in SCORE_COLS if c not in BASE_COLS]
    payload = {
        "filter": [
            {"left": "name", "operation": "in_range", "right": tks},
            {"left": "type", "operation": "in_range", "right": ["stock", "dr"]},
            {"left": "exchange", "operation": "in_range", "right": ["NYSE", "NASDAQ", "AMEX"]},
        ],
        "options": {"lang": "en"},
        "symbols": {"query": {"types": []}, "tickers": []},
        "columns": cols,
        "range": [0, max(200, len(tks) * 2)],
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
    opener = urlopen or urllib.request.urlopen
    with opener(req, timeout=timeout) as resp:
        raw = json.loads(resp.read().decode("utf-8"))
    by_sym = {}
    for item in raw.get("data", []):
        d = item.get("d") or []
        if len(d) < len(cols):
            continue
        r = dict(zip(cols, d))
        sym = str(r.get("name") or "").upper()
        if not sym:
            continue
        # 동명 중복(DR 등) 시 시총이 큰 본주 우선
        prev = by_sym.get(sym)
        if prev is None or (r.get("market_cap_basic") or 0) > (prev.get("market_cap_basic") or 0):
            by_sym[sym] = r
    return by_sym, fetched_at


def compute_score_fields_from_tv(row):
    """TradingView 스캐너 행(scan_rows 또는 scan_tickers)에서 데일리 점수 칸(ev·eps_accel·e0·e1·er_date)을
    단일 공식으로 계산해요. aggregate_weekly()의 ev_score(5요소) 기준과 100% 일치해요.
    실적 자료가 전혀 없으면 None을 돌려줘요."""
    if not isinstance(row, dict):
        return None
    rev_g = row.get("total_revenue_yoy_growth_ttm")
    if rev_g is None:
        rev_g = row.get("rev_yoy")
    if rev_g is None:
        rev_g = row.get("total_revenue_yoy_growth_fq")
    opm = row.get("operating_margin")
    if opm is None:
        opm = row.get("op_margin")
    fcf = row.get("free_cash_flow_ttm")
    eps_g = row.get("earnings_per_share_diluted_yoy_growth_ttm")
    if eps_g is None:
        eps_g = row.get("eps_yoy")
    if eps_g is None:
        eps_g = row.get("earnings_per_share_diluted_yoy_growth_fq")

    eps_ttm = row.get("earnings_per_share_diluted_ttm")
    next_fq = row.get("earnings_per_share_forecast_next_fq")
    er_ts = row.get("earnings_release_next_date")

    # 실적 핵심 지표가 전부 비어 있으면 자료 미수신으로 판정 (기존 값 유지 · asof 미갱신 대상)
    if all(v is None for v in (rev_g, opm, fcf, eps_g)):
        return None

    e0 = round(float(eps_ttm), 2) if eps_ttm is not None else None
    e1 = round(float(next_fq) * 4.0, 2) if next_fq is not None else None

    # GAAP 희석 EPS 전년비 성장률(TTM → FQ 폴백)만 사용 — GAAP e0와 Non-GAAP 추정치 e1을 섞어 나누는 왜곡 방지
    if eps_g is not None:
        eps_accel = round(float(eps_g) / 100.0, 2)
    else:
        eps_accel = 0.0

    ev = [
        1 if (rev_g is not None and float(rev_g) > 5.0) else 0,
        1 if (opm is not None and float(opm) > 10.0) else 0,
        1 if (fcf is not None and float(fcf) > 0.0) else 0,
        1 if ((eps_g is not None and float(eps_g) > 10.0) or (eps_g is None and eps_accel > 0.10)) else 0,
        1 if (rev_g is not None and float(rev_g) > 15.0) else 0,
    ]

    er_date = None
    if er_ts is not None:
        try:
            er_date = dt.datetime.fromtimestamp(float(er_ts), tz=dt.timezone.utc).strftime("%Y-%m-%d")
        except Exception:
            er_date = None

    return {
        "ev": ev,
        "eps_accel": eps_accel,
        "e0": e0,
        "e1": e1,
        "er_date": er_date,
        "rev_yoy_ttm": round(float(rev_g), 2) if rev_g is not None else None,
        "op_margin_ttm": round(float(opm), 2) if opm is not None else None,
        "fcf_ttm_b": round(float(fcf) / 1e9, 2) if fcf is not None else None,
        "eps_yoy_ttm": round(float(eps_g), 2) if eps_g is not None else None,
    }
