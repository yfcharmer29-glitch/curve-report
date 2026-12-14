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
import tv_scan

WEEKLY_INDEX_SYMBOLS = [
    ("NQ=F", "NQ=F", "나스닥 100 선물"),
    ("ES=F", "ES=F", "S&P 500 선물"),
    ("^GSPC", "^GSPC", "S&P 500 지수"),
    ("^NDX", "^NDX", "나스닥 100 지수"),
    ("^RUT", "^RUT", "러셀 2000 (중소형)"),
    ("SMH", "SMH", "반도체 ETF"),
    ("IGV", "IGV", "소프트웨어 ETF"),
]

TV_SCAN_URL = tv_scan.TV_SCAN_URL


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

    # 사용자 차트 선·박스·수렴의 이번 주(최근 5거래일) 이벤트 집계 + 전체 chart_line_signals + lines_week (line_judge 단일 기준)
    import line_judge as _lj
    box_events = []
    lines_week = []
    eval_res = daily_collect.evaluate_lines_with_judge(lines_doc, bars_map)
    chart_line_signals = eval_res["chart_line_signals"]
    indicator_links = dict(eval_res["indicator_links"] or {})
    sig_by_id = {s.get("line_id"): s for s in chart_line_signals if s.get("line_id")}
    _GOOD_MEANINGS = {"confirm", "recover", "expand_up", "target_hit", "held"}
    _BAD_MEANINGS = {"warn", "end", "expand_down", "held_against"}

    for ln in lines_doc.get("lines", []):
        tk = ln.get("ticker")
        bars = bars_map.get(tk)
        if not bars or len(bars) < 6:
            continue
        latest_v = sig_by_id.get(ln.get("id")) or _lj.judge(ln, bars)
        day_states = []
        raw_week = []
        for offset in range(4, -1, -1):
            sub_bars = bars[: len(bars) - offset]
            if len(sub_bars) < 3:
                continue
            j = _lj.judge(ln, sub_bars)
            raw_week.append((sub_bars[-1]["time"], j))
            bs = _lj.legacy_box_state(j)
            if bs:
                day_states.append({"date": sub_bars[-1]["time"], "state": bs, "status": j.get("state_ko")})

        # 이번 주 상태 변화·역할 전환 선 수집 (lines_week)
        week_state_seq = [j.get("state") for _, j in raw_week]
        state_changed = len(set(week_state_seq)) > 1 or any(j.get("event_today") for _, j in raw_week)
        has_flip = bool(latest_v.get("flip"))
        if (state_changed or has_flip) and latest_v.get("state") not in ("far", "old", "nodata", "ended"):
            entry = {
                "line_id": ln.get("id"),
                "ticker": tk,
                "shape": latest_v.get("shape"),
                "shape_ko": latest_v.get("shape_ko"),
                "view": latest_v.get("view"),
                "exit": bool(latest_v.get("exit")),
                "memo": latest_v.get("memo") or "",
                "state": latest_v.get("state"),
                "state_ko": latest_v.get("state_ko"),
                "since": latest_v.get("since"),
                "meaning": latest_v.get("meaning"),
                "meaning_ko": latest_v.get("meaning_ko"),
                "acting_as": latest_v.get("acting_as"),
                "flip": latest_v.get("flip"),
                "volume": latest_v.get("volume"),
                "week_states": [{"date": d, "state": j.get("state"), "state_ko": j.get("state_ko")} for d, j in raw_week],
            }
            lines_week.append(entry)
            if latest_v.get("view") == "neutral" and tk not in indicator_links:
                indicator_links[tk] = _lj.co_move(tk, bars_map)

        is_key = (
            ln.get("type") in ("zone", "triangle")
            or bool(ln.get("exit"))
            or bool(ln.get("thesis_id"))
            or bool(daily_collect.shape_description(ln))
        )
        if not is_key:
            continue
        had_whipsaw = any(j.get("state") == "fakeout" for _, j in raw_week)
        had_breakout = any(j.get("meaning") in _GOOD_MEANINGS for _, j in raw_week)
        had_inval = any(j.get("meaning") in _BAD_MEANINGS for _, j in raw_week)
        box_events.append({
            "line_id": ln.get("id"),
            "ticker": tk,
            "shape_type": ln.get("type"),
            "role": ln.get("legacy_role") or ln.get("role"),
            "thesis_id": ln.get("thesis_id"),
            "description": daily_collect.shape_description(ln),
            "note": ln.get("note", ""),
            "whipsaw_rule": ln.get("whipsaw_rule", ""),
            "latest_state": _lj.legacy_box_state(latest_v),
            "latest_status": latest_v.get("state_ko"),
            "current_level": {k: latest_v[k] for k in ("level", "upper", "lower", "distance_pct", "position_pct") if k in latest_v},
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
        "line_group_problems": eval_res["line_group_problems"],
        "lines_today": eval_res["lines_today"],
        "lines_week": lines_week,
        "indicator_links": indicator_links,
    }


def fetch_tradingview_scanner(spy_1m_pct: float = 0.0) -> dict:
    """
    TradingView 스캐너 공개 JSON API(브라우저 불필요)로 미국 유동성 통과 종목을 조회해
    1주/1개월 업종별 자금 이동 지도 + 2단 깔때기 다음 주 후보 종목군을 자동 산출.
    (2026-12-12: 조회·집계는 scripts/tv_scan.py 공용 모듈로 옮김 — 결과는 옮기기 전과 같음)
    """
    rows, _fetched_at = tv_scan.scan_rows()
    agg = tv_scan.aggregate_weekly(rows, spy_1m_pct)
    sector_map, ind_map, passed = agg["sector_map"], agg["ind_map"], agg["passed"]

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


NON_CALENDAR_FY_END_MONTH = {
    "PANW": 7, "NVDA": 1, "CRWD": 1, "OKTA": 1, "SAIL": 1, "CRM": 1, "WMT": 1, "DELL": 1, "SNOW": 1,
    "AVGO": 10, "ADI": 10, "SNPS": 10, "HPE": 10, "MU": 8, "COST": 8,
    "ORCL": 5, "MCK": 3, "CAH": 6, "PG": 6, "MSFT": 6, "AAPL": 9, "ADBE": 11, "ZS": 7,
}


def compute_fiscal_metadata(ticker: str, period_ends: list, periods: list = None) -> dict:
    """회계연도가 달력(12월 결산)과 다른 회사의 결산월·회계분기 라벨을 계산해요 (예: 'FY27 1분기 · 10월 결산')."""
    tk = str(ticker or "").upper().strip()
    pends = [str(d)[:10] for d in (period_ends or []) if d and len(str(d)) >= 7]
    fy_end = NON_CALENDAR_FY_END_MONTH.get(tk)
    months = [int(d[5:7]) for d in pends]
    off_calendar = (fy_end is not None and fy_end != 12) or (bool(months) and not set(months).issubset({3, 6, 9, 12}))
    if not off_calendar or not pends:
        return {
            "non_calendar_fy": False,
            "fy_end_month": 12,
            "fiscal_periods": [],
            "fiscal_short_periods": [],
            "latest_fiscal_label": None,
        }
    f_full, f_short = [], []
    for idx, d in enumerate(pends):
        y, m = int(d[:4]), int(d[5:7])
        day = int(d[8:10]) if len(d) >= 10 else 28
        # 52/53주 회계 달력 보정 (예: AVGO 2026-11-01은 10월 말 결산 FY26 Q4)
        eff_y, eff_m = y, m
        if day <= 6:
            eff_m = 12 if m == 1 else m - 1
            eff_y = y - 1 if m == 1 else y
        if fy_end is not None:
            fy = eff_y if eff_m <= fy_end else (eff_y + 1)
            m_after = (eff_m - fy_end - 1) % 12 + 1
            fq = max(1, min(4, (m_after + 1) // 3))
            f_full.append(f"FY{str(fy)[2:]} {fq}분기 · {eff_m}월 결산")
            f_short.append(f"FY{str(fy)[2:]}Q{fq}({eff_m}월)")
        else:
            pl = (periods[idx] if periods and idx < len(periods) else f"{str(eff_y)[2:]}Q{(eff_m - 1)//3 + 1}")
            f_full.append(f"{pl} · {eff_m}월 결산")
            f_short.append(f"{pl}({eff_m}월)")
    return {
        "non_calendar_fy": True,
        "fy_end_month": fy_end,
        "fiscal_periods": f_full,
        "fiscal_short_periods": f_short,
        "latest_fiscal_label": f_full[-1] if f_full else None,
    }


def detect_missing_latest_quarters(fds_map: dict, asof: str) -> list:
    """수집 시 최신 실적 발표일 대비 period_end 누락 의심 종목을 자동 감지해 경고를 남겨요 (2-4 확장)."""
    warns = []
    try:
        d_asof = dt.date.fromisoformat(str(asof)[:10])
    except Exception:
        return warns
    for tk, fd in sorted((fds_map or {}).items()):
        if not isinstance(fd, dict) or tk in ("SMH", "IGV", "SPY", "QQQ"):
            continue
        pends = [str(x)[:10] for x in (fd.get("period_end") or []) if x]
        if not pends:
            continue
        try:
            d_last = dt.date.fromisoformat(pends[-1])
        except Exception:
            continue
        gap_days = (d_asof - d_last).days
        # 직전 결산일로부터 125일 이상 지났는데 다음 분기가 없으면 최신 실적 보도자료(8-K) 누락 의심 경고
        if gap_days >= 125:
            warns.append({
                "ticker": tk,
                "last_period_end": pends[-1],
                "asof": str(asof)[:10],
                "gap_days": gap_days,
                "reason": f"마지막 결산일({pends[-1]}) 이후 {gap_days}일 경과 — 최신 분기 보도자료(8-K Exhibit 99.1) 누락 여부를 확인하세요",
            })
    return warns


def fetch_ticker_fundamentals(ticker: str, bars: list = None, scanner_row: dict = None, asof: str = None) -> dict:
    """
    개별 종목의 분기 매출·영업이익률·FCF·EPS·52주 고저·200일선을 수집해요.
    1순위: yfinance(설치 시), 2순위: Yahoo Finance fundamentals-timeseries 공개 JSON API,
    3순위: TradingView 스캐너 행(scanner_row) 폴백.
    v2.3 (2026-12-12): source · asof · period_end · report_date · fcf_def · 비달력 회계연도 결산월 기록 및 미래 분기(period_end > cutoff) 자동 차단.
    """
    cutoff = str(asof or (bars[-1]["time"][:10] if bars and bars[-1].get("time") else dt.date.today().isoformat()))[:10]
    fd = {
        "liquidity_ok": True,
        "ev": [1, 1, 1, 1, 0],
        "eps_accel": 0.0,
        "e0": None,
        "e1": None,
        "er_date": None,
        "periods": [],
        "period_end": [],
        "revenue": [],
        "op_margin": [],
        "fcf": [],
        "fcf_def": "ocf_minus_capex",
        "source": "tv_scanner" if scanner_row else "none",
        "asof": cutoff,
        "report_date": None,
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
        calc_tv = tv_scan.compute_score_fields_from_tv(scanner_row)
        if calc_tv is not None:
            fd["eps_accel"] = calc_tv["eps_accel"]
            fd["ev"] = calc_tv["ev"]
            if calc_tv["e0"] is not None:
                fd["e0"] = calc_tv["e0"]
            if calc_tv["e1"] is not None:
                fd["e1"] = calc_tv["e1"]
            if calc_tv["er_date"] is not None:
                fd["er_date"] = calc_tv["er_date"]
            fd["rev_yoy_ttm"] = calc_tv["rev_yoy_ttm"]
            fd["op_margin_ttm"] = calc_tv["op_margin_ttm"]
            fd["fcf_ttm_b"] = calc_tv["fcf_ttm_b"]
            fd["eps_yoy_ttm"] = calc_tv["eps_yoy_ttm"]
            fd["score_source"] = "weekly_tv_scan"
            bar_d = (bars[-1]["time"][:10] if bars and bars[-1].get("time") else dt.date.today().isoformat())
            fd["asof"] = bar_d
            fd["field_asof"] = {
                "ev": bar_d, "eps_accel": bar_d,
                "e0": bar_d, "e1": bar_d,
                "rs1m": bar_d, "trend": bar_d,
            }

    # 1) yfinance 우선 시도 (설치된 환경)
    got_quarterly = False
    try:
        import yfinance as yf  # type: ignore
        tk = yf.Ticker(ticker)
        # 마지막 실적 발표일 추출 (가능하면 period_end > report_date 차단 기준에 함께 사용)
        last_rep_date = None
        try:
            ed = tk.earnings_dates
            if ed is not None and not ed.empty:
                past_ed = [idx.strftime("%Y-%m-%d") for idx in ed.index if idx.strftime("%Y-%m-%d") <= cutoff]
                if past_ed:
                    last_rep_date = max(past_ed)
        except Exception:
            pass
        if last_rep_date:
            fd["report_date"] = last_rep_date
            fd["er_date"] = last_rep_date
        date_limit = min(cutoff, last_rep_date) if last_rep_date else cutoff

        inc = tk.quarterly_income_stmt
        cf = tk.quarterly_cashflow
        if inc is not None and not inc.empty:
            cols = [c for c in reversed(list(inc.columns)) if c.strftime("%Y-%m-%d") <= date_limit][-4:]
            rev_row = next((k for k in ("Total Revenue", "Operating Revenue") if k in inc.index), None)
            oi_row = next((k for k in ("Operating Income", "EBIT") if k in inc.index), None)
            fcf_row = next((k for k in ("Free Cash Flow",) if cf is not None and not cf.empty and k in cf.index), None)
            if rev_row:
                periods, pends, revs, opms, fcfs = [], [], [], [], []
                for col in cols:
                    dstr = col.strftime("%Y-%m-%d")
                    if dstr > date_limit:
                        continue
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
                    pends.append(dstr)
                    revs.append(rv_b)
                    opms.append(om)
                    fcfs.append(fv_b)
                if len(periods) >= 2:
                    fd["periods"], fd["period_end"], fd["revenue"], fd["op_margin"], fd["fcf"] = periods, pends, revs, opms, fcfs
                    fd["fcf_def"] = "ocf_minus_capex"
                    fd["source"] = "yfinance"
                    if not fd.get("report_date") and pends:
                        fd["report_date"] = cutoff
                    fd.update(compute_fiscal_metadata(ticker, pends, periods))
                    got_quarterly = True
    except Exception:
        pass

    # 2) 순수 표준 라이브러리: Yahoo Finance fundamentals-timeseries v1 API
    if not got_quarterly:
        try:
            now = int(time.time())
            p1 = now - 86400 * 540
            types = (
                "quarterlyTotalRevenue,quarterlyOperatingRevenue,"
                "quarterlyOperatingIncome,quarterlyEBIT,"
                "quarterlyFreeCashFlow,quarterlyOperatingCashFlow,quarterlyCapitalExpenditure,"
                "quarterlyDilutedEPS"
            )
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
            rev_m = series_map.get("quarterlyTotalRevenue") or series_map.get("quarterlyOperatingRevenue") or {}
            oi_m = series_map.get("quarterlyOperatingIncome") or series_map.get("quarterlyEBIT") or {}
            fcf_m = series_map.get("quarterlyFreeCashFlow") or {}
            ocf_m = series_map.get("quarterlyOperatingCashFlow") or {}
            cap_m = series_map.get("quarterlyCapitalExpenditure") or {}
            eps_m = series_map.get("quarterlyDilutedEPS") or {}
            dates = [d for d in sorted(rev_m.keys()) if d <= cutoff][-4:]
            if len(dates) >= 2:
                periods, pends, revs, opms, fcfs, eps_vals = [], [], [], [], [], []
                for d in dates:
                    rv = float(rev_m[d])
                    if rv <= 0:
                        continue
                    q = (int(d[5:7]) - 1) // 3 + 1
                    periods.append(f"{d[2:4]}Q{q}")
                    pends.append(d)
                    revs.append(round(rv / 1e9, 2))
                    oi = oi_m.get(d)
                    opms.append(round((float(oi) / rv) * 100.0, 1) if oi is not None else 0.0)
                    fv = fcf_m.get(d)
                    if fv is None and d in ocf_m and d in cap_m:
                        fv = float(ocf_m[d]) + float(cap_m[d])
                    fcfs.append(round(float(fv) / 1e9, 2) if fv is not None else 0.0)
                    if d in eps_m:
                        eps_vals.append(round(float(eps_m[d]), 2))
                if len(periods) >= 2:
                    fd["periods"] = periods
                    fd["period_end"] = pends
                    fd["revenue"] = revs
                    fd["op_margin"] = opms
                    fd["fcf"] = fcfs
                    fd["fcf_def"] = "ocf_minus_capex"
                    fd["source"] = "yahoo_timeseries"
                    if not fd.get("report_date"):
                        fd["report_date"] = cutoff
                    fd.update(compute_fiscal_metadata(ticker, pends, periods))
                    # 이미 통일된 스캐너 점수(weekly_tv_scan)가 계산됐다면 덮어쓰지 않고, 없을 때만 Yahoo 4분기 폴백 계산
                    if fd.get("score_source") != "weekly_tv_scan":
                        if eps_vals:
                            fd["e0"] = round(sum(eps_vals[-4:]), 2)
                            fd["e1"] = round(eps_vals[-1] * 4, 2)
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
                        fd["score_source"] = "weekly_yahoo_fallback"
                        bar_d = (bars[-1]["time"][:10] if bars and bars[-1].get("time") else dt.date.today().isoformat())
                        fd["asof"] = bar_d
                        fd["field_asof"] = {
                            "ev": bar_d, "eps_accel": bar_d,
                            "e0": bar_d, "e1": bar_d,
                            "rs1m": bar_d, "trend": bar_d,
                        }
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
        is_eq = (t not in NON_EQUITY_SYMBOLS) and (t not in need_bars_only) and (not t.startswith("^")) and ("=" not in t) and ("/" not in t) and (t not in daily_collect.ETF_FUND_SYMBOLS)
        cur_fd = existing_fds.get(t)
        # 기존 이사/12-04 고정 값을 건너뛰던 조건 제거: 모든 주식 대상은 매 주간 수집에서 최신 실적·점수로 갱신해요.
        if is_eq:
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
        tv_lookup = dict(scanner_map)
        try:
            tv_extra, _ = tv_scan.scan_tickers(fd_targets)
            for k_tv, v_tv in tv_extra.items():
                tv_lookup[k_tv] = v_tv
        except Exception as e:
            print(f"[경고] 주간 유니버스 실적 스캔 실패: {e}", file=sys.stderr)

        def _fetch_f(sym):
            b = bars_out.get(sym) or existing_bars.get(sym)
            return sym, fetch_ticker_fundamentals(sym, bars=b, scanner_row=tv_lookup.get(sym))

        with ThreadPoolExecutor(max_workers=6) as ex:
            futs = [ex.submit(_fetch_f, sym) for sym in fd_targets]
            for fut in as_completed(futs):
                try:
                    sym, fd = fut.result()
                    if fd:
                        cur_prev = existing_fds.get(sym) or {}
                        # 기존 4분기 차트 배열이 있는데 이번에 못 받았으면 차트 배열 보존
                        if fd.get("quarterly_missing") and cur_prev.get("revenue"):
                            for ck in ("periods", "revenue", "op_margin", "fcf"):
                                if cur_prev.get(ck):
                                    fd[ck] = cur_prev[ck]
                            fd.pop("quarterly_missing", None)
                        # 실적·추정치를 전혀 못 받아 기본값만 남았다면 직전 값 유지 + asof 미갱신
                        if not fd.get("score_source") and cur_prev:
                            keep = dict(cur_prev)
                            keep.setdefault("asof", daily_collect.LEGACY_DEFAULT_ASOF)
                            keep["fundamentals_stale"] = True
                            keep["score_source"] = "prev_fallback"
                            fds_out[sym] = keep
                        else:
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

    # 2-2 사각지대 장부(missed.py) 4주 초안 + 시총 상위 15의 4주 표 생성 (실패해도 주간 수집을 막지 않음)
    blindspot_weekly = None
    try:
        import missed as blindspot_mod
        blindspot_weekly = blindspot_mod.build_weekly_missed_draft(
            market_asof=market_asof,
            allow_network=(not args.offline),
        )
    except Exception as e:
        print(f"[경고] 사각지대 주간 초안 생성 실패(주간 수집 계속): {e}", file=sys.stderr)

    # 동인 지도(2026-12-14): 한 주 다리 상태 변화 · 가장 약한 다리 (데일리 collect가 쌓은 data/drivers_state.json에서)
    drivers_week = None
    try:
        import drivers as drv_mod
        _dmap, _ = drv_mod.load_active_drivers()
        if _dmap:
            _daily_facts = load_json(os.path.join(ROOT, "data", "facts.json"), {}) or {}
            _dtd = _daily_facts.get("drivers_today") if (_daily_facts.get("market_date") == market_asof) else None
            _now = (_dtd or {}).get("status") if isinstance(_dtd, dict) else None
            drivers_week = drv_mod.weekly_summary(drv_mod.load_state(), market_asof, leg_res_now=_now)
            if _now:
                drivers_week["status_now"] = {k: {kk: v.get(kk) for kk in ("name", "status_kr", "reasons", "distance_to_break")} for k, v in _now.items()}
            drivers_week["legs"] = [{k: l.get(k) for k in ("id", "name", "short", "tier", "why_bottleneck")} for l in _dmap.get("legs") or []]
    except Exception as e:
        drivers_week = {"error": f"동인 주간 요약 실패: {e}"}
        print(f"[경고] 동인 주간 요약 실패(주간 수집 계속): {e}", file=sys.stderr)

    # 주간 → 데일리 넘김 자기 채점 표(가-3-1 5번) · 단기 수급 기록 그 주 상위(나-5 재료 분류 대상 · 판정관만, 본문 밖)
    handoff_review, flow_log_week = None, []
    try:
        import handoff as ho_mod
        handoff_review = ho_mod.weekly_review(load_json(ho_mod.HANDOFF_PATH, {}) or {}, load_json(ho_mod.TRACK_PATH, {}) or {}, market_asof)
    except Exception as e:
        handoff_review = {"error": f"넘김 자기 채점 표 실패: {e}"}
        print(f"[경고] 넘김 자기 채점 표 실패(주간 수집 계속): {e}", file=sys.stderr)
    try:
        import flow_log as fl_mod
        flow_log_week = fl_mod.weekly_top(load_json(fl_mod.FLOWLOG_PATH, {}) or {}, market_asof)
    except Exception as e:
        print(f"[경고] 수급 기록 주간 상위 생략(주간 수집 계속): {e}", file=sys.stderr)

    weekly_facts = {
        "asof": asof,
        "market_asof": market_asof,
        "drivers_week": drivers_week,
        "handoff_review": handoff_review,
        "flow_log_week": flow_log_week,
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "already_published": already,
        "macro_atlas": macro_weekly,
        "signals": w_signals,
        "signal_stage": w_stage,
        "signal_inflection": w_infl,
        "indices": indices_weekly,
        "ledger_review": ledger_weekly,
        "chart_line_signals": ledger_weekly.get("chart_line_signals", []),
        "lines_today": ledger_weekly.get("lines_today", []),
        "lines_week": ledger_weekly.get("lines_week", []),
        "indicator_links": ledger_weekly.get("indicator_links", {}),
        "retired_levels": daily_collect.RETIRED_LEVELS,
        "track_d_candidates": scanner_data.get("track_d_candidates") or [],
        "ipo_metrics": weekly_ipo_metrics,
        "money_flow_scanner": scanner_data,
        "blindspot_weekly": blindspot_weekly,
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
