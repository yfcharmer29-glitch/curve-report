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
import datetime as dt
import json
import os
import statistics
import sys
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

    # 사용자 차트 박스·선의 이번 주(최근 5거래일) 이벤트 집계
    box_events = []
    for ln in lines_doc.get("lines", []):
        tk = ln.get("ticker")
        bars = bars_map.get(tk)
        if not bars or len(bars) < 6:
            continue
        is_key = (ln.get("type") == "zone") or (ln.get("role") in ("지지/방어 박스", "돌파 목표선", "논리 철회선", "가설무효")) or bool(ln.get("thesis_id"))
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
        latest = daily_collect.judge_user_line(ln, bars)
        had_whipsaw = any(d["state"] == "WHIPSAW_RECOVERED" for d in day_states)
        had_breakout = any(d["state"] == "BREAKOUT_UP" for d in day_states)
        had_inval = any(d["state"] == "INVALIDATED" for d in day_states)
        box_events.append({
            "line_id": ln.get("id"),
            "ticker": tk,
            "role": ln.get("role"),
            "thesis_id": ln.get("thesis_id"),
            "note": ln.get("note", ""),
            "whipsaw_rule": ln.get("whipsaw_rule", ""),
            "latest_state": latest.get("box_state"),
            "latest_status": latest.get("status"),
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

    return {
        "source": "TradingView America Scanner API",
        "scanned_count": len(rows),
        "funnel_passed_count": len(passed),
        "sectors_top": sector_map[:6],
        "sectors_bottom": list(reversed(sector_map[-4:])) if len(sector_map) >= 4 else [],
        "industries_top": ind_map[:8],
        "industries_bottom": list(reversed(ind_map[-6:])) if len(ind_map) >= 6 else [],
        "candidates": passed[:15],
    }


def main():
    parser = argparse.ArgumentParser(description="Curve Report v2.2 주간 데이터 집계기")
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

    bundle_bars = {}
    bundle_atlas = None
    if os.path.exists(BUNDLE_PATH):
        raw = open(BUNDLE_PATH, "r", encoding="utf-8").read()
        bundle = json.loads(raw.split("window.CR_SAMPLE = ", 1)[1].rstrip().rstrip(";"))
        bundle_bars = bundle.get("BARS", {})
        bundle_atlas = bundle.get("FACTS_STATIC", {}).get("macro_atlas")

    yf_map = {}
    if args.offline:
        macro_atlas = bundle_atlas
        bars_map = bundle_bars
    else:
        fred_map = {}
        for fid in daily_collect.FRED_SERIES:
            try:
                fred_map[fid] = daily_collect.fetch_fred_csv(fid)
            except Exception as e:
                print(f"[경고] FRED {fid} 수집 실패: {e}", file=sys.stderr)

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

    macro_weekly = enrich_macro_weekly(macro_atlas)
    indices_weekly = summarize_weekly_indices(yf_map, bundle_bars)
    ledger_weekly = summarize_weekly_ledger_and_boxes(lines_doc, bars_map)

    scanner_data = {"source": "offline", "scanned_count": 0, "sectors_top": [], "sectors_bottom": [], "industries_top": [], "industries_bottom": [], "candidates": []}
    if not args.offline:
        try:
            scanner_data = fetch_tradingview_scanner(spy_1m_pct=spy_1m_pct)
        except Exception as e:
            print(f"[경고] TradingView 스캐너 호출 실패 (로컬 폴백): {e}", file=sys.stderr)
            scanner_data["error"] = str(e)

    weekly_facts = {
        "asof": asof,
        "market_asof": market_asof,
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "already_published": already,
        "macro_atlas": macro_weekly,
        "indices": indices_weekly,
        "ledger_review": ledger_weekly,
        "money_flow_scanner": scanner_data,
    }
    out_path = os.path.join(WEEKLY_DIR, f"facts_{asof}.json")
    save_json(out_path, weekly_facts)
    print(
        f"WEEKLY COLLECT OK ({asof}, market_asof={market_asof}): "
        f"macro={macro_weekly['count'] if macro_weekly else 0}/16 | "
        f"indices={len(indices_weekly)} | box_events={len(ledger_weekly['box_events'])} | "
        f"tv_scanned={scanner_data.get('scanned_count', 0)} (passed={scanner_data.get('funnel_passed_count', 0)}, "
        f"top_ind={len(scanner_data.get('industries_top', []))})"
    )


if __name__ == "__main__":
    main()
