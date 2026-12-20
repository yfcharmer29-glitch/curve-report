"""
Curve Report v2.2 — 풀 컨텍스트 집필 패키지 생성기 (scripts/build_writer_brief.py)

[토큰 영구 고정 설계]
- 원본 data/ledger.json · data/ledger_archive.json에는 모든 과거 기록을 영구 보존합니다.
- Opus에 넘기는 writer_context.json에는 장기 운영 시에도 토큰이 늘어나지 않도록 아래 슬라이딩 윈도우를 적용합니다:
  1) 활성 시나리오(theses[]) 전체 (각 시나리오 history · box_history는 최근 20거래일 이내)
  2) 최근 20거래일 채점 이력(claims[] · weekly_predictions[] 최대 20건) + 누적 성적표(scorecard)
  3) 최근 종료·훼손 아카이브 최대 5건(archived_theses 최대 5건, archived_hypotheses 최대 5건, 최종 2건 이력만)
  4) 세부 활성 가설(active_hypotheses) 각 최근 5건 이력 + 당일 스트레스 테스트 원문
  5) 장기 65일~1년 차트 배열·스파크라인 좌표·탈락 스캐너 종목·line_hits 중복 recent_3d 제외
  6) 10일 OHLCV 캔들은 핵심 종목 + 활성 시나리오 + 포트폴리오 + 작도 종목(중복 심볼 NAS100USD/SPX500USD 제거)만 컴팩트 배열로 포함
  7) 불필요한 들여쓰기 공백 제거(compact JSON)로 데이터 손실 0% + 토큰 ~55% 절감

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
    "NQ=F", "ES=F", "RTY=F", "YM=F", "SMH", "IGV",
    "HYG/IEF", "US02Y", "US10Y", "DXY", "VIX", "XCUUSD", "XAUUSD", "WTICOUSD",
]
# 중복 선물 구심볼 및 지수 ETF 제외 (선물 NQ=F/ES=F/RTY=F/YM=F로 단일 통일)
DUPLICATE_CANDLE_ALIASES = {"NAS100USD", "SPX500USD", "US2000USD", "US30USD", "SPY", "QQQ", "IWM"}

SLIDING_WINDOW_DAYS = 20          # 최근 20거래일(약 28~30달력일) 채점·이력 상한
SLIDING_WINDOW_CALENDAR_DAYS = 30
MAX_CLAIMS_IN_CONTEXT = 20
MAX_ARCHIVE_ITEMS = 5
MAX_HYP_HISTORY = 5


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


def save_compact_json(path, obj):
    """Opus 전용 컨텍스트 파일: 불필요한 공백·줄바꿈 제거(데이터 손실 0%, 토큰 대폭 절감)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))


def load_bundle_bars():
    if not os.path.exists(BUNDLE_PATH):
        return {}, {}
    raw = open(BUNDLE_PATH, "r", encoding="utf-8").read()
    m = re.search(r"window\.CR_SAMPLE\s*=\s*(\{.*\})\s*;?\s*$", raw, re.S)
    if not m:
        return {}, {}
    bundle = json.loads(m.group(1))
    return bundle.get("BARS", {}), bundle.get("UNIVERSE", {})


def cutoff_date_iso(asof: str, calendar_days: int = SLIDING_WINDOW_CALENDAR_DAYS) -> str:
    try:
        base = dt.date.fromisoformat(asof[:10])
    except Exception:
        base = dt.date.today()
    return (base - dt.timedelta(days=calendar_days)).isoformat()


def summarize_macro_atlas(macro_atlas: dict) -> dict:
    """16대 매크로 아틀라스에서 스파크라인 장기 좌표 배열(history)만 제거하고 1D/1W/1M/3M 위치·짝꿍 보조지표를 100% 보존."""
    if not macro_atlas:
        return {}
    out_items = []
    weekly_ids = {"net_liq", "icsa"}
    for it in macro_atlas.get("items", []):
        hist = it.get("history") or []
        clean = {k: v for k, v in it.items() if k != "history"}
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


def build_bounded_ledger(ledger: dict, archive: dict, asof: str) -> dict:
    """
    장기 운영 토큰 영구 고정용 슬라이딩 윈도우:
      - 원본 ledger.json / ledger_archive.json은 수정하지 않음(100% 영구 보존)
      - 컨텍스트에는 활성 시나리오 전체 + 최근 20거래일 채점 이력 + 최근 종료 아카이브 최대 5건만 적재
    """
    cut = cutoff_date_iso(asof, SLIDING_WINDOW_CALENDAR_DAYS)

    # 1) 활성 시나리오 전체 (각 history / box_history 최근 20건 이내)
    # 독립 판단 원칙: 분기 전망 관련 필드(premise_check* 등)는 집필 입력에서 완전히 제거해요.
    bounded_theses = []
    for th in ledger.get("theses", []):
        t = copy.deepcopy(th)
        for qk in ("premise_check", "premise_check_reason", "premise_check_asof"):
            t.pop(qk, None)
        if isinstance(t.get("history"), list):
            t["history"] = [x for x in t["history"] if (x.get("date") or "") >= cut][-SLIDING_WINDOW_DAYS:] or t["history"][-3:]
        if isinstance(t.get("box_history"), list):
            t["box_history"] = [x for x in t["box_history"] if (x.get("date") or "") >= cut][-SLIDING_WINDOW_DAYS:]
        bounded_theses.append(t)

    # 2) 최근 20거래일 채점 이력 (진행 중은 항상 유지 + 완료 건은 최근 20거래일/최대 20건)
    all_claims = ledger.get("claims", [])
    recent_claims = [
        c for c in all_claims
        if c.get("grade") == "진행 중" or (c.get("grade_date") or c.get("made_at") or "") >= cut
    ][:MAX_CLAIMS_IN_CONTEXT]

    all_wpreds = ledger.get("weekly_predictions", [])
    recent_wpreds = [
        p for p in all_wpreds
        if (p.get("status") or p.get("result")) in ("진행 중", "진행중", None)
        or (p.get("deadline") or p.get("expires") or "") >= cut
    ][:15]
    graded_wpreds = [
        p for p in all_wpreds
        if (p.get("status") or p.get("result")) in ("적중", "오답", "조기 오답")
    ][:15]

    # 3) 세부 활성 가설 (각 history 최근 5건만 + 당일 last_stress_test 전문)
    bounded_hyps = []
    for h in ledger.get("active", []):
        item = {k: v for k, v in h.items() if k != "history"}
        hist = h.get("history") or []
        item["recent_history"] = hist[-MAX_HYP_HISTORY:]
        bounded_hyps.append(item)

    # 4) 최근 종료·훼손 아카이브 최대 5건 (원본 전체는 data/ledger_archive.json에 영구 보존)
    def trim_archive(arr):
        out = []
        for a in (arr or [])[:MAX_ARCHIVE_ITEMS]:
            # 독립 판단 원칙: 아카이브로 옮겨진 시나리오에도 분기 키(premise_check*)가 남아 있어 활성 시나리오와 똑같이 뺀다.
            item = {k: v for k, v in a.items() if k != "history" and k not in ("premise_check", "premise_check_reason", "premise_check_asof")}
            if a.get("history"):
                item["final_history"] = a["history"][-2:]
            out.append(item)
        return out

    return {
        "window_policy": f"활성 시나리오 전체 · 최근 {SLIDING_WINDOW_DAYS}거래일(기준 {cut}~) 채점 최대 {MAX_CLAIMS_IN_CONTEXT}건 · 아카이브 최대 {MAX_ARCHIVE_ITEMS}건",
        "theses": bounded_theses,
        "claims_recent_20d": recent_claims,
        "scorecard": ledger.get("scorecard", {}),
        "exclusivity_check": ledger.get("exclusivity_check", {}),
        "active_hypotheses": bounded_hyps,
        "stock_role_judgments": ledger.get("stock_role_judgments", []),
        "recent_role_changes": (ledger.get("role_changes") or [])[:10],
        "weekly_predictions": recent_wpreds,
        "graded_weekly_predictions": graded_wpreds,
        "weekly_prediction_scorecard": ledger.get("weekly_prediction_scorecard", {}),
        "recent_archive_theses_max5": trim_archive(archive.get("archived_theses")),
        "recent_archive_hypotheses_max5": trim_archive(archive.get("archived")),
    }


def clean_line_hits(hits: list) -> list:
    """line_hits에서 recent_10d_ohlcv와 중복되는 recent_3d 배열만 제거해 용량 절감."""
    cleaned = []
    for h in hits or []:
        cleaned.append({k: v for k, v in h.items() if k != "recent_3d"})
    return cleaned


def find_previous_weekly_report(asof: str) -> dict:
    dates_doc = load_json(os.path.join(WEEKLY_DIR, "dates.json"), {"dates": []})
    entries = dates_doc.get("dates", []) if isinstance(dates_doc, dict) else []
    for e in entries:
        d = e.get("asof") if isinstance(e, dict) else str(e)
        if d < asof:
            rp = os.path.join(WEEKLY_DIR, f"{d}.json")
            if os.path.exists(rp):
                return strip_report_chart_coords(load_json(rp, {}))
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
        fundamentals = dict(daily_facts_fallback.get("fundamentals", {}))
        fundamentals.update(facts_raw.get("fundamentals") or {})
        for sym, nb in (facts_raw.get("bars") or {}).items():
            if nb:
                bars_map[sym] = nb
        for sym, meta in (facts_raw.get("universe_meta") or {}).items():
            if sym not in universe and meta:
                universe[sym] = meta
        sectors_def = daily_facts_fallback.get("sectors", [])
        macro_summary = summarize_macro_atlas(facts_raw.get("macro_atlas") or daily_facts_fallback.get("macro_atlas"))
        scanner_section = facts_raw.get("money_flow_scanner", {})
        line_hits = clean_line_hits((facts_raw.get("ledger_review") or {}).get("box_events") or daily_facts_fallback.get("line_hits", []))
        chart_line_signals = (
            facts_raw.get("chart_line_signals")
            or (facts_raw.get("ledger_review") or {}).get("chart_line_signals")
            or daily_facts_fallback.get("chart_line_signals")
            or []
        )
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
        latest_w_facts = {}
        if os.path.isdir(WEEKLY_DIR):
            cand = sorted([f for f in os.listdir(WEEKLY_DIR) if f.startswith("facts_") and f.endswith(".json")], reverse=True)
            if cand:
                latest_w_facts = load_json(os.path.join(WEEKLY_DIR, cand[0]), {})
        scanner_section = latest_w_facts.get("money_flow_scanner", {})
        line_hits = clean_line_hits(facts_raw.get("line_hits", []))
        chart_line_signals = facts_raw.get("chart_line_signals") or []
        indices_section = latest_w_facts.get("indices", [])
        out_path = os.path.join(DATA_DIR, "writer_context.json")

    # chart_line_signals가 비어 있으면 line_judge 단일 경로로 즉석 판정
    lines_today = facts_raw.get("lines_today")
    indicator_links = facts_raw.get("indicator_links")
    line_group_problems = facts_raw.get("line_group_problems") or []
    if (not chart_line_signals or lines_today is None) and lines_doc.get("lines"):
        import sys as _sys
        if os.path.join(ROOT, "scripts") not in _sys.path:
            _sys.path.insert(0, os.path.join(ROOT, "scripts"))
        import collect as _col
        ev = _col.evaluate_lines_with_judge(lines_doc, bars_map, market_date=asof)
        if not chart_line_signals:
            chart_line_signals = ev["chart_line_signals"]
        if lines_today is None:
            lines_today = ev["lines_today"]
        if indicator_links is None:
            indicator_links = ev["indicator_links"]
        if not line_group_problems:
            line_group_problems = ev["line_group_problems"]
    lines_today = lines_today or []
    indicator_links = indicator_links or {}

    # 최상단 핵심 구역: user_chart_drawings (far·old·nodata·ended 제외, 나머지는 개수만 전달)
    _OMIT_STATES = {"far", "old", "nodata", "ended"}
    active_drawings = [d for d in chart_line_signals if d.get("state") not in _OMIT_STATES]
    omitted_counts = {}
    for d in chart_line_signals:
        st = d.get("state")
        if st in _OMIT_STATES:
            omitted_counts[st] = omitted_counts.get(st, 0) + 1
    user_chart_drawings = {
        "rule": "선 판정은 Python(line_judge.py)이 이미 끝냈어요. 상태가 far·old·nodata·ended인 선은 제외했고, 글은 숫자가 아니라 '선이 무엇이었고 오늘 거기서 무슨 일이 있었고 관점에 무슨 뜻인지'만 전해요.",
        "total_count": len(chart_line_signals),
        "active_count": len(active_drawings),
        "omitted_counts": omitted_counts,
        "drawings": active_drawings,
        "line_group_problems": line_group_problems,
    }

    line_tickers = sorted({l["ticker"] for l in lines_doc.get("lines", []) if l.get("ticker")})
    thesis_tickers = sorted({
        st["ticker"]
        for th in ledger.get("theses", [])
        for st in (th.get("target_stocks") or [])
        if st.get("ticker")
    })
    pf_tickers = sorted({h["ticker"] for h in pf_clean if h.get("ticker")})
    peer_tickers = sorted({p for s in sectors_def for p in s.get("peers", [])})

    track_d_list = facts_raw.get("track_d_candidates") or scanner_section.get("track_d_candidates") or []
    ipo_metrics_map = facts_raw.get("ipo_metrics") or {}
    track_d_tickers = [td["ticker"] for td in track_d_list if td.get("ticker")]
    scanner_tickers = [c["ticker"] for c in (scanner_section.get("candidates") or [])[:18] if c.get("ticker")]
    all_stat_tickers = []
    for t in CORE_CONTEXT_SYMBOLS + track_d_tickers + thesis_tickers + pf_tickers + line_tickers + peer_tickers + scanner_tickers:
        if t and t not in DUPLICATE_CANDLE_ALIASES and t not in all_stat_tickers and t in bars_map:
            all_stat_tickers.append(t)

    symbol_stats = {}
    for t in all_stat_tickers:
        st = calc_symbol_stats(bars_map[t])
        if st:
            st["name"] = (universe.get(t) or {}).get("name", t)
            if t in fundamentals:
                st["fundamentals"] = fundamentals[t]
            if t in ipo_metrics_map:
                st["ipo_metrics"] = ipo_metrics_map[t]
            rp_item = ((facts_raw.get("rel_perf") or {}).get("items") or {}).get(t)
            if rp_item:
                st["rel_perf"] = rp_item  # SPY·섹터 ETF 대비 초과수익 — '버텼다·선방'은 ex_spy_1d > 0일 때만
            rs_item = ((facts_raw.get("ratesens") or {}).get("items") or {}).get(t)
            if rs_item:
                st["ratesens"] = rs_item  # 금리 민감도(정보 표시만, 점수·추천 근거로 쓰지 않음)
            symbol_stats[t] = st

    # 최근 10거래일 OHLCV 캔들 원문: 컴팩트 행 [date, O, H, L, C, V] 형식으로 용량 절감 + 100% 원문 수치 보존
    candle_targets = []
    for t in ["NQ=F", "ES=F", "SMH", "IGV"] + track_d_tickers + thesis_tickers + pf_tickers + line_tickers:
        if t and t not in DUPLICATE_CANDLE_ALIASES and t not in candle_targets and t in bars_map:
            candle_targets.append(t)

    recent_10d_ohlcv = {
        "_columns": ["time", "open", "high", "low", "close", "volume"],
        "series": {
            t: [[b["time"], b["open"], b["high"], b["low"], b["close"], b.get("volume", 0)] for b in bars_map[t][-10:]]
            for t in candle_targets
        },
    }

    # 핵심 주장은 글을 쓰기 전에 오늘 종가로 미리 기계 채점해 넘겨요 (2026-12-12).
    # update_ledger.py가 글 뒤에 같은 입력으로 같은 채점을 하므로, 글과 장부의 채점이 어긋나지 않아요.
    try:
        import sys as _sys
        _sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import claims_grader
        ledger = copy.deepcopy(ledger)
        md = facts_raw.get("market_date") or facts_raw.get("market_asof") or asof
        pre = claims_grader.ingest_and_grade(
            ledger.setdefault("claims", []), (judge_raw or {}).get("daily_claim_grading") or [],
            claims_grader.load_price_map(BUNDLE_PATH, facts_raw), md, lines_doc, made_default=md)
        ledger["scorecard"] = claims_grader.compute_scorecard(ledger["claims"])
        if pre["rejected"]:
            print(f"[경고] 판정관 새 주장 {len(pre['rejected'])}건이 숫자 칸 부족 등으로 장부에 못 들어가요: " + "; ".join(f"{r['id']} {r['reason']}" for r in pre["rejected"]))
    except Exception as e:
        pre = {"rejected": []}
        print(f"[경고] 주장 미리 채점 실패 — 어제 장부 값으로 진행: {e}")

    bounded_ledger = build_bounded_ledger(ledger, archive, asof)
    bounded_ledger["claims_rejected_today"] = pre.get("rejected") or []
    bounded_ledger["claims_grading_rule"] = "채점은 Python이 종가로만 함(claims_grader.py). 글은 이 표의 grade·evidence·scorecard.label을 그대로 옮기고 다르게 쓰지 않는다. 받지 않은 주장(claims_rejected_today)은 오늘의 주장으로 쓰지 않는다."
    # 주간 facts에 방금 채점된 주간 예측이 있으면 최신 채점 결과로 우선 반영
    facts_lr = facts_raw.get("ledger_review") or {}
    facts_wpreds = facts_lr.get("weekly_predictions")
    facts_wsc = facts_lr.get("weekly_prediction_scorecard")
    if mode == "weekly" and isinstance(facts_wpreds, list):
        graded_from_facts = [
            p for p in facts_wpreds
            if (p.get("status") or p.get("result")) in ("적중", "오답", "조기 오답")
        ][:15]
        if graded_from_facts:
            bounded_ledger["graded_weekly_predictions"] = graded_from_facts
        if isinstance(facts_wsc, dict) and facts_wsc:
            bounded_ledger["weekly_prediction_scorecard"] = facts_wsc

    context = {
        "meta": {
            "mode": mode,
            "asof": asof,
            "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
            "token_policy": "장기 좌표·중복 recent_3d 제외 + 슬라이딩 윈도우(활성 시나리오 전체 · 최근 20거래일 채점 · 아카이브 최대 5건)로 토큰 영구 고정",
        },
        "user_chart_drawings": user_chart_drawings,
        "lines_today": lines_today,
        "indicator_links": indicator_links,
        "macro_atlas_16": macro_summary,
        "macro_signals_and_inflection": {
            "macro": facts_raw.get("macro"),
            "signals": facts_raw.get("signals"),
            "signal_stage": facts_raw.get("signal_stage"),
            "slowdown": (facts_raw.get("macro") or {}).get("slowdown"),
            "ratepeak": (facts_raw.get("macro") or {}).get("ratepeak"),
            "industry_flow": facts_raw.get("industry_flow"),
            "rel_perf_baskets": (facts_raw.get("rel_perf") or {}).get("baskets"),
            "rel_perf_etfs": (facts_raw.get("rel_perf") or {}).get("etfs"),
            "spy_r1": (facts_raw.get("rel_perf") or {}).get("spy_r1"),
            "futures_regime": facts_raw.get("futures_regime"),
            "indices_weekly": indices_section,
        },
        "symbol_stats_and_fundamentals": symbol_stats,
        "recent_10d_ohlcv": recent_10d_ohlcv,
        "sector_peers_and_scanner": {
            "sectors": sectors_def,
            "track_d_candidates": track_d_list,
            "ipo_metrics": ipo_metrics_map,
            "money_flow_scanner": scanner_section,
        },
        "news_and_reports_fulltext": {
            "source_file": os.path.relpath(news_path, ROOT) if os.path.exists(news_path) else None,
            "markdown": news_md,
            "judge_news_fallback": judge_raw.get("news", []) if not news_md else [],
        },
        "neon_judge_full": strip_handoff_and_flow(judge_raw),
        "ledger_bounded": bounded_ledger,
        "graded_weekly_predictions": {
            "scorecard": bounded_ledger.get("weekly_prediction_scorecard", {}),
            "items": bounded_ledger.get("graded_weekly_predictions", []),
        },
        "user_lines_full": {
            "lines": lines_doc.get("lines", []),
            "line_hits": line_hits,
        },
        "retired_levels": {
            "levels": [
                {"ticker": "SMH", "level": 480},
                {"ticker": "ES=F", "level": 7450},
                {"ticker": "PWR", "level": 641.08},
                {"ticker": "PANW", "level": [398.72, 421.22]},
            ],
            "note": "근거 없이 만들어진 시스템 기준선이라 지웠어요. 이 숫자를 '그어 둔 선'이라고 부르지 말고, 이 숫자로 새 주장을 만들지 않아요. 이미 낸 주장은 만기까지 채점만 해요.",
        },
        "user_portfolio_context": pf_clean,
        "previous_report_full": prev_report,
    }
    # 동인 지도(2026-12-14): 데일리는 오늘 이야기 후보가 있는 날만 쓰고, 주간은 매번 '이번 주 다리' 한 문단을 쓴다.
    # 분기 갈래·확률은 들어가지 않는다(drivers.py가 갈래 이름을 빼고 만든다).
    if mode == "daily":
        dtd = facts_raw.get("drivers_today")
        if isinstance(dtd, dict) and not dtd.get("error"):
            context["drivers_today"] = {
                "asof": dtd.get("asof"),
                "candidates": dtd.get("candidates") or [],
                "status_line": dtd.get("status_line"),
                "status": {k: {kk: v.get(kk) for kk in ("name", "status_kr", "prev_status", "changed", "reasons", "distance_to_break", "condition_events")}
                           for k, v in (dtd.get("status") or {}).items()},
                "pullbacks": dtd.get("pullbacks") or [],
                "events_today": dtd.get("events_today") or [],
                "rule": "candidates가 빈 배열이면 동인 이야기를 쓰지 않는다(변화 없음 문장도 금지). 있으면 01장 안 흐름에 맞는 자리에 paragraph 블록으로, 후보 하나에 하나씩(driver_ref = 후보 id).",
            }
    if mode == "weekly":
        dwk = facts_raw.get("drivers_week")
        if isinstance(dwk, dict) and not dwk.get("error"):
            context["drivers_week"] = dwk
        # 주간 → 데일리 넘김(2026-12-14): 지난 넘김 자기 채점 표(Python) + 이번 판이 낼 weekly_handoff 형식.
        # 단기 수급 기록(flow_log_week)과 재료 분류(flow_material)는 관찰 기간이라 넣지 않는다.
        hrv = facts_raw.get("handoff_review")
        if isinstance(hrv, dict) and not hrv.get("error"):
            context["handoff_review"] = hrv
        context["weekly_handoff_format"] = {
            "rule": "3_writer.md 주간 모드 '주간 → 데일리 넘김' 그대로. 후보 최대 5(새 판이 통째로 교체) · 업종 최대 3(Python이 매일 잴 수 있는 series만) · 온도계·지표는 context(최대 3) · 가격마다 level_source(사용자 선 id 또는 {kind: event|history|structure|consistency, text}) · 지난 후보를 빼면 dropped에 이유 한 줄.",
            "example": {"asof": "YYYY-MM-DD", "valid_until": "YYYY-MM-DD",
                        "sectors": [{"name": "보안 소프트웨어", "why": "한 문장", "check": {"series": "IGV/SPY 20일", "op": ">=", "value": 0.0, "reason_kind": "structure", "reason": "업종이 시장을 앞서는지 여부"}}],
                        "candidates": [{"ticker": "PANW", "why": "한 문장", "ref": {"price": 432.33, "level_source": "ln_xxx"},
                                        "break": {"price": 405.10, "level_source": {"kind": "event", "text": "12/8 공매도 발표일 저가"}}}],
                        "context": [{"ticker": "TXN", "why": "한 문장"}],
                        "predictions": ["wp_YYYYMMDD_01"], "dropped": [{"ticker": "OLD", "reason": "한 줄"}]},
        }
    # 주간 모드에서만 사각지대 장부 4주 초안과 주간 선 변화(lines_week)를 전달 (관찰 기간 동안 데일리에는 절대 넘기지 않음)
    if mode == "weekly":
        if facts_raw.get("blindspot_weekly"):
            context["blindspot_weekly"] = facts_raw.get("blindspot_weekly")
        lw = facts_raw.get("lines_week") or (facts_raw.get("ledger_review") or {}).get("lines_week") or []
        context["lines_week"] = lw

    # 5단계(사용자 '점수 교체 진행' 승인 후 1회성): facts.data_fix_note 또는 미소비 pending_data_fix_note.json이 있을 때만 1회 전달
    fix_note_path = os.path.join(DATA_DIR, "pending_data_fix_note.json")
    if mode == "daily":
        dfn = facts_raw.get("data_fix_note")
        if not dfn and os.path.exists(fix_note_path):
            fn_doc = load_json(fix_note_path, None)
            if isinstance(fn_doc, dict) and fn_doc.get("note") and not fn_doc.get("consumed"):
                dfn = fn_doc["note"]
        if dfn:
            context["data_fix_note"] = dfn

    verify_writer_context_independence(context)
    save_compact_json(out_path, context)
    size_kb = os.path.getsize(out_path) / 1024.0
    char_cnt = len(open(out_path, encoding="utf-8").read())
    print(
        f"WRITER BRIEF OK ({mode}, asof={asof}): {os.path.relpath(out_path, ROOT)} "
        f"({char_cnt:,} chars / {size_kb:.1f} KB) | macro={macro_summary.get('count', 0)}/16 | "
        f"stats={len(symbol_stats)}종 | ohlcv_10d={len(candle_targets)}종 | "
        f"claims={len(bounded_ledger['claims_recent_20d'])} | archive={len(bounded_ledger['recent_archive_hypotheses_max5'])}"
    )
    print(f"[독립 판단 확인] ({mode}) 분기 JSON·갈래·확률 0건 (입력 분리 통과)")
    return out_path


def strip_handoff_and_flow(judge_doc):
    """본문 글쓴이 입력에서 빼는 것(2026-12-14 넘김·수급 기록 지시서):
    - 주간 넘김 후보에 대한 판정관 판독(source='handoff') — 넘김 문단은 본문이 확정된 뒤 별도 단계에서만 쓴다(가-3-1)
    - 단기 수급 재료 분류(flow_material) — 관찰 기간이라 본문에 넣지 않는다(나-5)
    넘김·수급 기록이 있어도 없어도 본문 집필 자료가 같게 하려는 것."""
    if not isinstance(judge_doc, dict):
        return judge_doc
    out = {k: v for k, v in judge_doc.items() if k != "flow_material"}
    if isinstance(out.get("pullback_verdicts"), list):
        out["pullback_verdicts"] = [v for v in out["pullback_verdicts"] if not (isinstance(v, dict) and v.get("source") == "handoff")]
    return out


FORBIDDEN_QUARTERLY_KEYS = {
    "active_playbook",
    "playbooks",
    "playbooks_state",
    "initial_probabilities",
    "current_probabilities",
    "lock_sha256",
    "visual_snapshot",
    "quarterly_registry",
    "quarterly_facts",
    "premise_check",
    "premise_check_reason",
    "premise_check_asof",
    "rationalization_alert",
    "activation_trigger",
    "kill_switch",
}


def verify_writer_context_independence(context: dict):
    """독립 판단 단계(데일리·주간) 입력에 분기 JSON·갈래·확률이 들어가지 않았는지 검증해요."""
    hits = []

    def _walk(node, path):
        if isinstance(node, dict):
            for k, v in node.items():
                p = f"{path}.{k}" if path else k
                if k in FORBIDDEN_QUARTERLY_KEYS:
                    hits.append(f"금지 분기 키({p})")
                _walk(v, p)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                _walk(v, f"{path}[{i}]")

    _walk(context, "")
    if hits:
        raise RuntimeError(f"독립 판단 입력 위반: 분기 자료 혼입 감지 -> {', '.join(hits[:5])}")
    return True


def main():
    parser = argparse.ArgumentParser(description="Curve Report v2.2 풀 컨텍스트 집필 패키지 생성기 (토큰 영구 고정)")
    parser.add_argument("--mode", choices=["daily", "weekly"], default="daily", help="패키지 모드 (daily 또는 weekly)")
    parser.add_argument("--asof", type=str, default=None, help="기준일 YYYY-MM-DD")
    args = parser.parse_args()
    build_context(args.mode, args.asof)


if __name__ == "__main__":
    main()
