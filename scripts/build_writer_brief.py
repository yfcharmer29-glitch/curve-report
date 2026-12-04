"""
Curve Report v2.2 — 풀 컨텍스트 집필 패키지 생성기 (scripts/build_writer_brief.py)
용량 상한으로 내용을 깎지 않고, 웹 차트 렌더링용 장기 좌표 배열(65일~1년 일봉·스파크라인 좌표)만
제외한 모든 리서치·수치·캔들·뉴스·장부·직전 리포트 재료를 100% 원문 그대로 묶어
Claude Pro Opus 원샷 집필기에 넘겨줄 JSON 컨텍스트 파일을 생성합니다.

사용법:
  python scripts/build_writer_brief.py --mode daily
  python scripts/build_writer_brief.py --mode weekly [--asof YYYY-MM-DD]
"""
import argparse
import copy
import datetime as dt
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
WEEKLY_DIR = os.path.join(DATA_DIR, "weekly")
BUNDLE_PATH = os.path.join(ROOT, "app", "data", "sample_bundle.js")

CORE_CONTEXT_SYMBOLS = [
    "NQ=F", "ES=F", "SPY", "QQQ", "IWM", "SMH", "IGV",
    "HYG/IEF", "US02Y", "US10Y", "DXY", "VIX", "XCUUSD", "XAUUSD", "WTICOUSD",
]


def load_json(path, default=None):
    if not path or not os.path.exists(path):
        return copy.deepcopy(default)
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_text(path, default=""):
    if not path or not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def save_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def load_bundle_bars():
    if not os.path.exists(BUNDLE_PATH):
        return {}, {}
    raw = open(BUNDLE_PATH, "r", encoding="utf-8").read()
    m = re.search(r"window\.CR_SAMPLE\s*=\s*(\{.*\})\s*;?\s*$", raw, re.S)
    if not m:
        return {}, {}
    bundle = json.loads(m.group(1))
    return bundle.get("BARS", {}), bundle.get("UNIVERSE", {})


def summarize_macro_atlas(macro_atlas: dict) -> dict:
    """16대 매크로 아틀라스에서 스파크라인 장기 좌표 배열(history)만 제거하고 1D/1W/1M/3M 위치·짝꿍 보조지표를 100% 보존."""
    if not macro_atlas:
        return {}
    out_items = []
    weekly_ids = {"net_liq", "icsa"}
    for it in macro_atlas.get("items", []):
        hist = it.get("history") or []
        clean = {k: v for k, v in it.items() if k != "history"}
        # 1일 변화(주간 지표는 직전 주 대비) 및 1주 변화 보강 계산
        if len(hist) >= 2:
            cur = float(hist[-1]["v"])
            prev_1d = float(hist[-2]["v"])
            unit_m = it.get("chg_1m_unit", "%")
            if unit_m == "%":
                clean["chg_1d"] = round((cur / prev_1d - 1.0) * 100.0, 2) if prev_1d else 0.0
            elif unit_m == "bp":
                clean["chg_1d"] = round((cur - prev_1d) * 100.0, 1)
            elif unit_m == "K":
                clean["chg_1d"] = round(cur - prev_1d, 1)
            else:
                clean["chg_1d"] = round(cur - prev_1d, 2)
            clean["chg_1d_unit"] = unit_m

            if "chg_1w" not in clean or clean["chg_1w"] is None:
                step = 1 if it.get("id") in weekly_ids else min(5, len(hist) - 1)
                prev_1w = float(hist[-1 - step]["v"])
                if unit_m == "%":
                    clean["chg_1w"] = round((cur / prev_1w - 1.0) * 100.0, 2) if prev_1w else 0.0
                elif unit_m == "bp":
                    clean["chg_1w"] = round((cur - prev_1w) * 100.0, 1)
                elif unit_m == "K":
                    clean["chg_1w"] = round(cur - prev_1w, 1)
                else:
                    clean["chg_1w"] = round(cur - prev_1w, 2)
                clean["chg_1w_unit"] = unit_m
        clean["history_points_omitted"] = len(hist)
        out_items.append(clean)
    return {
        "asof": macro_atlas.get("asof"),
        "mode": macro_atlas.get("mode", "daily"),
        "count": len(out_items),
        "items": out_items,
    }


def calc_symbol_stats(bars: list) -> dict:
    if not bars or len(bars) < 2:
        return {}
    c = [float(b["close"]) for b in bars]
    n = len(c) - 1
    def sma(k):
        return round(sum(c[-k:]) / k, 4) if len(c) >= k else None
    def pct(a, b):
        return round((a / b - 1.0) * 100.0, 2) if b else None

    ma10, ma20, ma50, ma200 = sma(10), sma(20), sma(50), sma(200)
    hi52 = max(float(b["high"]) for b in bars[-252:])
    lo52 = min(float(b["low"]) for b in bars[-252:])
    return {
        "asof": bars[-1]["time"],
        "close": round(c[-1], 4),
        "chg_1d_pct": pct(c[-1], c[-2]),
        "chg_5d_pct": pct(c[-1], c[-6]) if len(c) >= 6 else None,
        "chg_1m_pct": pct(c[-1], c[-22]) if len(c) >= 22 else None,
        "ma10": ma10, "ma20": ma20, "ma50": ma50, "ma200": ma200,
        "gap_20d_pct": pct(c[-1], ma20) if ma20 else None,
        "vs_200d_pct": pct(c[-1], ma200) if ma200 else None,
        "high_52w": round(hi52, 4),
        "low_52w": round(lo52, 4),
        "from_high_52w_pct": pct(c[-1], hi52),
        "volume": bars[-1].get("volume"),
    }


def strip_report_chart_coords(report_doc: dict) -> dict:
    """직전 리포트 전문에서 스파크라인 좌표 배열(macro_atlas.items[].history)만 제거해 텍스트·표·판정 원문 100% 보존."""
    if not report_doc:
        return {}
    clean = copy.deepcopy(report_doc)
    if isinstance(clean.get("macro_atlas"), dict) and clean["macro_atlas"].get("items"):
        clean["macro_atlas"] = summarize_macro_atlas(clean["macro_atlas"])
    return clean


def find_previous_weekly_report(asof: str) -> dict:
    dates_doc = load_json(os.path.join(WEEKLY_DIR, "dates.json"), {"dates": []})
    entries = dates_doc.get("dates", []) if isinstance(dates_doc, dict) else []
    for e in entries:
        d = e.get("asof") if isinstance(e, dict) else str(e)
        if d < asof:
            rp = os.path.join(WEEKLY_DIR, f"{d}.json")
            if os.path.exists(rp):
                return strip_report_chart_coords(load_json(rp, {}))
    # 이전 주차가 없으면 현재 가장 최근 주간판 참고
    if entries:
        d = entries[0].get("asof") if isinstance(entries[0], dict) else str(entries[0])
        rp = os.path.join(WEEKLY_DIR, f"{d}.json")
        if os.path.exists(rp):
            return strip_report_chart_coords(load_json(rp, {}))
    return {}


def build_context(mode: str, asof: str = None):
    bars_map, universe = load_bundle_bars()
    ledger = load_json(os.path.join(DATA_DIR, "ledger.json"), {})
    archive = load_json(os.path.join(DATA_DIR, "ledger_archive.json"), {})
    lines_doc = load_json(os.path.join(DATA_DIR, "lines.json"), {"lines": []})
    portfolio_raw = load_json(os.path.join(DATA_DIR, "portfolio.json"), {"holdings": []})

    # 포트폴리오는 투자금 원화 금액은 제외하고 종목·평단·손절선·매수일·메모만 포함 (프라이버시 안전 + 분석 정확도 유지)
    pf_clean = [
        {
            "ticker": h.get("ticker"),
            "avg_price": h.get("avg_price"),
            "stop_loss": h.get("stop_loss"),
            "take_profit": h.get("take_profit"),
            "buy_date": h.get("buy_date"),
            "memo": h.get("memo", ""),
        }
        for h in portfolio_raw.get("holdings", [])
    ]

    if mode == "weekly":
        if not asof and os.path.isdir(WEEKLY_DIR):
            cand = sorted([f[6:-5] for f in os.listdir(WEEKLY_DIR) if f.startswith("facts_") and f.endswith(".json")], reverse=True)
            asof = cand[0] if cand else dt.date.today().isoformat()
        asof = asof or dt.date.today().isoformat()

        facts_raw = load_json(os.path.join(WEEKLY_DIR, f"facts_{asof}.json"), {})
        judge_raw = load_json(os.path.join(WEEKLY_DIR, f"judge_{asof}.json"), None) or load_json(os.path.join(DATA_DIR, "neon_judge.json"), {})
        news_path = os.path.join(WEEKLY_DIR, f"news_{asof}.md")
        news_md = load_text(news_path, "")
        prev_report = find_previous_weekly_report(asof)
        daily_facts_fallback = load_json(os.path.join(DATA_DIR, "facts.json"), {})
        fundamentals = daily_facts_fallback.get("fundamentals", {})
        sectors_def = daily_facts_fallback.get("sectors", [])
        macro_summary = summarize_macro_atlas(facts_raw.get("macro_atlas") or daily_facts_fallback.get("macro_atlas"))
        scanner_section = facts_raw.get("money_flow_scanner", {})
        line_hits = (facts_raw.get("ledger_review") or {}).get("box_events") or daily_facts_fallback.get("line_hits", [])
        indices_section = facts_raw.get("indices", [])
        out_path = os.path.join(WEEKLY_DIR, f"writer_context_{asof}.json")
    else:
        facts_raw = load_json(os.path.join(DATA_DIR, "facts.json"), {})
        asof = asof or facts_raw.get("market_date") or dt.date.today().isoformat()
        judge_raw = load_json(os.path.join(DATA_DIR, "neon_judge.json"), {})
        news_path = os.path.join(DATA_DIR, "news.md")
        news_md = load_text(news_path, "")
        prev_report = strip_report_chart_coords(load_json(os.path.join(DATA_DIR, "narr.json"), {}))
        fundamentals = facts_raw.get("fundamentals", {})
        sectors_def = facts_raw.get("sectors", [])
        macro_summary = summarize_macro_atlas(facts_raw.get("macro_atlas"))
        # 최근 주간 스캐너 결과가 있으면 참고용으로 함께 포함
        latest_w_facts = {}
        if os.path.isdir(WEEKLY_DIR):
            cand = sorted([f for f in os.listdir(WEEKLY_DIR) if f.startswith("facts_") and f.endswith(".json")], reverse=True)
            if cand:
                latest_w_facts = load_json(os.path.join(WEEKLY_DIR, cand[0]), {})
        scanner_section = latest_w_facts.get("money_flow_scanner", {})
        line_hits = facts_raw.get("line_hits", [])
        indices_section = latest_w_facts.get("indices", [])
        out_path = os.path.join(DATA_DIR, "writer_context.json")

    # 핵심 심볼 수집: 지수/선물/매크로 + 활성 시나리오 종목 + 포트폴리오 + lines.json 작도 종목 + 섹터 피어
    line_tickers = sorted({l["ticker"] for l in lines_doc.get("lines", []) if l.get("ticker")})
    thesis_tickers = sorted({
        st["ticker"]
        for th in ledger.get("theses", [])
        for st in (th.get("target_stocks") or [])
        if st.get("ticker")
    })
    pf_tickers = sorted({h["ticker"] for h in pf_clean if h.get("ticker")})
    peer_tickers = sorted({p for s in sectors_def for p in s.get("peers", [])})

    all_stat_tickers = []
    for t in CORE_CONTEXT_SYMBOLS + thesis_tickers + pf_tickers + line_tickers + peer_tickers:
        if t and t not in all_stat_tickers and t in bars_map:
            all_stat_tickers.append(t)

    symbol_stats = {}
    for t in all_stat_tickers:
        st = calc_symbol_stats(bars_map[t])
        if st:
            st["name"] = (universe.get(t) or {}).get("name", t)
            if t in fundamentals:
                st["fundamentals"] = fundamentals[t]
            symbol_stats[t] = st

    # 최근 10거래일 OHLCV 캔들 원문 (NQ=F, ES=F + lines.json 작도 종목 + 활성 시나리오/포트폴리오 종목)
    candle_targets = []
    for t in ["NQ=F", "ES=F", "SMH", "IGV"] + thesis_tickers + pf_tickers + line_tickers:
        if t and t not in candle_targets and t in bars_map:
            candle_targets.append(t)

    recent_10d_ohlcv = {
        t: [
            {
                "time": b["time"], "open": b["open"], "high": b["high"],
                "low": b["low"], "close": b["close"], "volume": b.get("volume", 0),
            }
            for b in bars_map[t][-10:]
        ]
        for t in candle_targets
    }

    context = {
        "meta": {
            "mode": mode,
            "asof": asof,
            "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
            "note": "웹 차트용 장기 좌표 배열(65일~1년 일봉·스파크라인 좌표)만 제외하고 모든 리서치·수치·캔들·뉴스·장부·직전 리포트를 100% 원문으로 포함한 풀 컨텍스트 패키지입니다.",
        },
        "macro_atlas_16": macro_summary,
        "macro_signals_and_inflection": {
            "macro": facts_raw.get("macro"),
            "signals": facts_raw.get("signals"),
            "futures_regime": facts_raw.get("futures_regime"),
            "indices_weekly": indices_section,
        },
        "symbol_stats_and_fundamentals": symbol_stats,
        "recent_10d_ohlcv": recent_10d_ohlcv,
        "sector_peers_and_scanner": {
            "sectors": sectors_def,
            "money_flow_scanner": scanner_section,
        },
        "news_and_reports_fulltext": {
            "source_file": os.path.relpath(news_path, ROOT) if os.path.exists(news_path) else None,
            "markdown": news_md,
            "judge_news_fallback": judge_raw.get("news", []) if not news_md else [],
        },
        "neon_judge_full": judge_raw,
        "ledger_full": {
            "theses": ledger.get("theses", []),
            "claims": ledger.get("claims", []),
            "scorecard": ledger.get("scorecard", {}),
            "exclusivity_check": ledger.get("exclusivity_check", {}),
            "active_hypotheses": ledger.get("active", []),
            "weekly_predictions": ledger.get("weekly_predictions", []),
            "recent_archive_theses": (archive.get("archived_theses") or [])[:10],
            "recent_archive_hypotheses": (archive.get("archived") or [])[:10],
        },
        "user_lines_full": {
            "lines": lines_doc.get("lines", []),
            "line_hits": line_hits,
        },
        "user_portfolio_context": pf_clean,
        "previous_report_full": prev_report,
    }

    save_json(out_path, context)
    size_kb = os.path.getsize(out_path) / 1024.0
    print(
        f"WRITER BRIEF OK ({mode}, asof={asof}): {os.path.relpath(out_path, ROOT)} "
        f"({size_kb:.1f} KB) | macro={macro_summary.get('count', 0)}/16 | "
        f"stats={len(symbol_stats)}종 | ohlcv_10d={len(recent_10d_ohlcv)}종 | "
        f"news_chars={len(news_md)} | lines={len(lines_doc.get('lines', []))}"
    )
    return out_path


def main():
    parser = argparse.ArgumentParser(description="Curve Report v2.2 풀 컨텍스트 집필 패키지 생성기")
    parser.add_argument("--mode", choices=["daily", "weekly"], default="daily", help="패키지 모드 (daily 또는 weekly)")
    parser.add_argument("--asof", type=str, default=None, help="기준일 YYYY-MM-DD")
    args = parser.parse_args()
    build_context(args.mode, args.asof)


if __name__ == "__main__":
    main()
