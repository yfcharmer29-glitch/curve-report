"""
Curve Report v2.2 — 분기 전망 수집기 (scripts/collect_quarterly.py)

역할:
  1. scripts/tv_scan.py의 scan_rows + aggregate_quarterly를 재사용해
     업종별 1M·3M·6M·1Y 등락률과 SPY 대비 초과수익(ex_spy_*)을 계산해요.
  2. 섹터 ETF(XLK..XLC) 및 IWM·RSP·SMH·IGV·HYG/IEF 상대수익 표는 최상위층(top_layer_only)에만 기록해요.
  3. 16대 매크로 아틀라스 스냅샷(macro_regime_snapshot)에 모든 항목별 as_of_date와 is_stale을 붙이고,
     주식 종가 기준일(equity_asof)과 FRED 기준일(fred_asof)을 분리 기록해요.
  4. NQ=F·ES=F는 참고용 futures_snapshot에만 두고 본문 숫자로 쓰지 않아요(Q2/C2 동일).
  5. 실행 전 data/lines.json SHA-256 해시를 기록해 Q6(작업대 보호) 검사를 지원해요.

사용법:
  python scripts/collect_quarterly.py --quarter 2027-Q1
  python scripts/collect_quarterly.py --quarter TEST-Q0 --offline
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
BUNDLE_PATH = os.path.join(ROOT, "app", "data", "sample_bundle.js")
WORKBENCH_4Y_PATH = os.path.join(ROOT, "app", "data", "workbench_bars_4y.json")
FACTS_PATH = os.path.join(DATA_DIR, "facts.json")
LINES_PATH = os.path.join(DATA_DIR, "lines.json")
OUT_PATH = os.path.join(DATA_DIR, "quarterly_facts.json")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import collect as daily_collect  # noqa: E402
import collect_weekly  # noqa: E402
import quarterly_engine  # noqa: E402
import tv_scan  # noqa: E402

QUARTERLY_DIR = os.path.join(DATA_DIR, "quarterly")
EST_HIST_PATH = os.path.join(DATA_DIR, "est_hist.json")
NON_EQUITY_SYMS = {"HYG/IEF", "US02Y", "US10Y", "US30Y", "US03MY", "VIX", "DXY", "NQ=F", "ES=F", "RTY=F", "YM=F", "BAMLH0A0HYM2"}
ETF_LIKE_SYMS = {"SPY", "QQQ", "SMH", "IGV", "RSP", "IWM", "XLK", "XLF", "XLV", "XLE", "XLI", "XLU", "XLP", "XLY", "XLB", "XLRE", "XLC", "HYG", "IEF"}

TOP_LAYER_ETFS = [
    ("XLK", "기술"), ("XLF", "금융"), ("XLV", "헬스케어"), ("XLE", "에너지"),
    ("XLI", "산업재"), ("XLU", "유틸리티"), ("XLP", "필수소비"), ("XLY", "임의소비"),
    ("XLB", "소재"), ("XLRE", "부동산"), ("XLC", "커뮤니케이션"),
    ("IWM", "중소형(IWM)"), ("RSP", "동일가중(RSP)"), ("SMH", "반도체(SMH)"),
    ("IGV", "소프트웨어(IGV)"), ("HYG/IEF", "하이일드/국채(HYG/IEF)"),
]
PERIOD_BARS = {"1M": 21, "3M": 63, "6M": 126, "1Y": 252}
FRED_IDS = {"us02y", "us10y", "fed_gap", "yc_10_2", "hy_oas", "be10y", "net_liq", "icsa"}


def load_json(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def file_sha256(path):
    if not os.path.exists(path):
        return None
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def load_bundle_bars():
    bars = {}
    if os.path.exists(BUNDLE_PATH):
        raw = open(BUNDLE_PATH, "r", encoding="utf-8").read()
        m = re.search(r"window\.CR_SAMPLE\s*=\s*(\{.*\})\s*;?\s*$", raw, re.S)
        if m:
            bars.update(json.loads(m.group(1)).get("BARS") or {})
    if os.path.exists(WORKBENCH_4Y_PATH):
        wb = load_json(WORKBENCH_4Y_PATH, {})
        for sym, rows in (wb.get("bars") or wb or {}).items():
            if not isinstance(rows, list) or not rows:
                continue
            if isinstance(rows[0], list):
                conv = [{"time": r[0], "open": r[1], "high": r[2], "low": r[3], "close": r[4], "volume": r[5] if len(r) > 5 else 0} for r in rows]
                if len(conv) >= len(bars.get(sym) or []):
                    bars[sym] = conv
            elif isinstance(rows[0], dict) and len(rows) >= len(bars.get(sym) or []):
                bars[sym] = rows
    return bars


def calc_period_returns(bars, cutoff_date):
    clean = [b for b in (bars or []) if (b.get("time") or "")[:10] <= cutoff_date and b.get("close") is not None]
    if len(clean) < 2:
        return {"as_of_date": None, "close": None, "1M": None, "3M": None, "6M": None, "1Y": None}
    last = clean[-1]
    c_now = float(last["close"])
    out = {"as_of_date": last["time"][:10], "close": round(c_now, 4)}
    for k, step in PERIOD_BARS.items():
        if len(clean) > step and float(clean[-1 - step]["close"]) > 0:
            prev = float(clean[-1 - step]["close"])
            out[k] = round((c_now / prev - 1.0) * 100.0, 2)
        else:
            out[k] = None
    return out


def fetch_missing_etf_bars(bars_map, needed_syms, cutoff_date):
    from concurrent.futures import ThreadPoolExecutor, as_completed
    req = list(needed_syms)
    if "HYG/IEF" in req:
        for s in ("HYG", "IEF"):
            if s not in req:
                req.append(s)
    missing = [
        s for s in req
        if s != "HYG/IEF" and len([b for b in (bars_map.get(s) or []) if (b.get("time") or "")[:10] <= cutoff_date]) < 260
    ]
    if missing:
        with ThreadPoolExecutor(max_workers=8) as ex:
            futs = {ex.submit(daily_collect.fetch_yahoo_bars, sym, sym, "2y"): sym for sym in missing}
            for fut in as_completed(futs):
                sym = futs[fut]
                try:
                    fetched = fut.result()
                    if fetched:
                        bars_map[sym] = daily_collect.sanitize_bars(fetched, sym)
                except Exception:
                    continue
    # HYG/IEF 비율 보강 (4y/2y 길이 확보)
    if bars_map.get("HYG") and bars_map.get("IEF") and len(bars_map.get("HYG/IEF") or []) < 260:
        hyg = {b["time"][:10]: float(b["close"]) for b in bars_map["HYG"] if b.get("time") and b.get("close")}
        ief = {b["time"][:10]: float(b["close"]) for b in bars_map["IEF"] if b.get("time") and b.get("close")}
        bars_map["HYG/IEF"] = [{"time": d, "close": round(hyg[d] / ief[d], 5)} for d in sorted(set(hyg) & set(ief))]


def build_macro_regime_snapshot(facts_doc, equity_asof):
    atlas = (facts_doc or {}).get("macro_atlas") or {}
    items_out = []
    fred_dates = []
    for it in atlas.get("items") or []:
        asof = it.get("asof") or atlas.get("asof") or equity_asof
        is_fred = it.get("id") in FRED_IDS
        if is_fred and asof:
            fred_dates.append(asof)
        is_stale = bool(it.get("is_stale")) if "is_stale" in it else (asof < equity_asof if (asof and equity_asof) else False)
        items_out.append({
            "id": it.get("id"),
            "axis": it.get("axis"),
            "name": it.get("name"),
            "value": it.get("value"),
            "unit": it.get("unit"),
            "dec": it.get("dec"),
            "chg_1m": it.get("chg_1m"),
            "chg_1m_unit": it.get("chg_1m_unit"),
            "pos_3m_pct": it.get("pos_3m_pct"),
            "tone": it.get("tone"),
            "sub_label": it.get("sub_label"),
            "sub_value": it.get("sub_value"),
            "as_of_date": asof,
            "is_fred": is_fred,
            "is_stale": is_stale,
        })
    return {
        "equity_asof": equity_asof,
        "fred_asof": max(fred_dates) if fred_dates else equity_asof,
        "count": len(items_out),
        "items": items_out,
    }


def discover_quarterly_tickers(quarter: str) -> list:
    """분기 JSON의 모든 basket · thermometers · dissection_targets · comparison_peers 종목을 자동 추출해요 (2-5)."""
    q_path = os.path.join(QUARTERLY_DIR, f"{quarter}.json")
    q_doc = load_json(q_path, {}) or {}
    syms = set()
    for pb in (q_doc.get("playbooks") or []):
        for ax in (pb.get("long_axes") or []):
            for t in (ax.get("basket") or []):
                if t:
                    syms.add(str(t).strip())
        for th in (pb.get("thermometers") or []):
            if isinstance(th, dict) and th.get("ticker"):
                syms.add(str(th["ticker"]).strip())
    for k in ("dissection_targets", "comparison_peers"):
        for t in (q_doc.get(k) or []):
            if isinstance(t, str) and t.strip():
                syms.add(t.strip())
    for blk in (q_doc.get("story_blocks") or []):
        if isinstance(blk, dict):
            for k in ("symbol", "ticker"):
                if blk.get(k):
                    syms.add(str(blk[k]).strip())
            for k in ("symbols", "peers", "items", "highlight"):
                if isinstance(blk.get(k), list):
                    for x in blk[k]:
                        if isinstance(x, str) and x.strip():
                            syms.add(x.strip())
    return sorted(syms)


def _is_suspect_fundamental(fd: dict, cutoff: str) -> str:
    """미래 분기(26Q4 등), 빈 데이터(TTM/revenue 없음), 또는 초기 견본 의심(source/period_end 누락) 여부를 판정해요 (2-4)."""
    if not isinstance(fd, dict) or not fd.get("periods") or len(fd.get("revenue") or []) < 2:
        return "missing"
    if fd.get("source") in (None, "", "none", "tv_scanner"):
        return "no_real_source"
    ps = [str(p) for p in (fd.get("periods") or [])]
    if any("26Q4" in p for p in ps) and cutoff < "2027-01-15":
        return "future_26Q4"
    pends = fd.get("period_end") or []
    if isinstance(pends, list) and any(str(d)[:10] > cutoff for d in pends if d):
        return "period_after_asof"
    if not fd.get("period_end") and "close" not in fd:
        return "legacy_seed"
    return ""


def refresh_quarterly_fundamentals(target_equities: list, bars_map: dict, equity_asof: str, offline: bool = False):
    """분기 종목 + 오염·누락된 번들 종목의 실적을 yfinance/Yahoo로 재수집해 source·asof·period_end·report_date를 기록해요."""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    bundle_fds = {}
    if os.path.exists(BUNDLE_PATH):
        raw = open(BUNDLE_PATH, "r", encoding="utf-8").read()
        m = re.search(r"window\.CR_SAMPLE\s*=\s*(\{.*\})\s*;?\s*$", raw, re.S)
        if m:
            bundle_fds = (json.loads(m.group(1)).get("FACTS_STATIC") or {}).get("fundamentals") or {}

    need_fetch = {}
    for sym in sorted(set(target_equities) | set(bundle_fds.keys())):
        if sym in NON_EQUITY_SYMS or sym in ETF_LIKE_SYMS or "/" in sym:
            continue
        fd = bundle_fds.get(sym)
        reason = _is_suspect_fundamental(fd, equity_asof)
        if sym in target_equities and (not fd or not fd.get("source") or reason):
            need_fetch[sym] = reason or "quarterly_target"
        elif reason in ("future_26Q4", "period_after_asof", "legacy_seed", "missing", "no_real_source"):
            need_fetch[sym] = reason

    refreshed = {}
    if not offline and need_fetch:
        with ThreadPoolExecutor(max_workers=6) as ex:
            futs = {
                ex.submit(collect_weekly.fetch_ticker_fundamentals, sym, bars_map.get(sym), None, equity_asof): sym
                for sym in need_fetch
            }
            for fut in as_completed(futs):
                sym = futs[fut]
                try:
                    fd_new = fut.result()
                    if fd_new and fd_new.get("periods"):
                        refreshed[sym] = fd_new
                except Exception:
                    continue

    # main의 데일리 매일 갱신 경로(refresh_daily_fundamentals · field_asof · score_source)와 충돌하지 않도록
    # 데일리 점수 칸(liquidity_ok, ev, eps_accel, e0, e1, er_date, field_asof, score_source, asof)은 건드리지 않고
    # 분기 시계열·fcf_def·비달력 결산월 메타만 교체해요 (baad7a0 ↔ daily-scorefix 정합 정리).
    SERIES_KEYS = (
        "periods", "period_end", "revenue", "op_margin", "fcf", "fcf_def",
        "source", "report_date", "quarterly_missing",
        "non_calendar_fy", "fy_end_month", "fiscal_periods", "fiscal_short_periods", "latest_fiscal_label",
    )
    merged = {}
    for sym, fd in bundle_fds.items():
        if sym in refreshed:
            item = dict(fd)
            for k in SERIES_KEYS:
                if k in refreshed[sym]:
                    item[k] = refreshed[sym][k]
            item["quarterly_series_asof"] = refreshed[sym].get("asof") or equity_asof
            item.pop("quarterly_missing", None) if not refreshed[sym].get("quarterly_missing") else None
            merged[sym] = item
        else:
            item = dict(fd)
            item.setdefault("source", "yfinance_bundle" if "close" in item else "legacy_seed")
            item.setdefault("quarterly_series_asof", equity_asof)
            item.setdefault("fcf_def", "ocf_minus_capex")
            if item.get("period_end") and "non_calendar_fy" not in item:
                item.update(collect_weekly.compute_fiscal_metadata(sym, item.get("period_end"), item.get("periods")))
            merged[sym] = item
    for sym, fd in refreshed.items():
        if sym not in merged:
            item = dict(fd)
            item.setdefault("quarterly_series_asof", item.get("asof") or equity_asof)
            merged[sym] = item
    missing_q_warns = collect_weekly.detect_missing_latest_quarters(merged, equity_asof)
    for w in missing_q_warns:
        print(f"  [경고 · 최신 분기 누락 의심] {w['ticker']}: {w['reason']}")
    return merged, refreshed, need_fetch


def update_est_hist(scanner_rows: list, asof: str):
    """스캐너 e0/e1 추정치를 data/est_hist.json에 날짜별로 누적해요 (6-2 반응 간극용)."""
    if not scanner_rows:
        return
    hist = load_json(EST_HIST_PATH, {"dates": [], "items": {}})
    items = hist.setdefault("items", {})
    for r in scanner_rows:
        sym = r.get("ticker") or r.get("name")
        if not sym:
            continue
        e0 = r.get("eps_curr_fy") or r.get("e0")
        e1 = r.get("eps_next_fy") or r.get("e1")
        if e0 is None and e1 is None:
            continue
        arr = items.setdefault(sym, [])
        arr = [x for x in arr if x.get("date") != asof]
        arr.append({"date": asof, "e0": e0, "e1": e1})
        arr.sort(key=lambda x: x["date"])
        items[sym] = arr[-260:]
    dates = sorted(set(hist.get("dates") or []) | {asof})[-260:]
    hist["dates"] = dates
    save_json(EST_HIST_PATH, hist)


def collect_quarterly(quarter: str, offline: bool = False, out_path: str = OUT_PATH, sync_bundle_fund: bool = False):
    lines_sha_before = file_sha256(LINES_PATH)
    # 분기 발행 시점 lines.json 사본(읽기만 · 사용자 파일은 쓰지 않음): check_quarterly Q6은 이 사본을 확인한다(2026-12-14)
    try:
        import shutil
        shutil.copyfile(LINES_PATH, os.path.join(DATA_DIR, "quarterly", f"{quarter}_lines_at_publish.json"))
    except Exception as e:
        print(f"[경고] 발행 시점 lines.json 사본 저장 실패: {e}", file=sys.stderr)
    facts_daily = load_json(FACTS_PATH, {})
    equity_asof = facts_daily.get("market_date") or dt.date.today().isoformat()

    bars_map = load_bundle_bars()
    q_syms = discover_quarterly_tickers(quarter)
    etf_syms = ["SPY", "QQQ"] + [sym for sym, _ in TOP_LAYER_ETFS]
    all_needed_bars = sorted(set(etf_syms) | {s for s in q_syms if s not in ("US02Y", "US10Y", "VIX", "DXY", "BAMLH0A0HYM2")})
    if not offline:
        fetch_missing_etf_bars(bars_map, all_needed_bars, equity_asof)

    # SPY 기준 수익률 (1M/3M/6M/1Y)
    spy_info = calc_period_returns(bars_map.get("SPY"), equity_asof)
    spy_rets = {k: spy_info.get(k) for k in ("1M", "3M", "6M", "1Y")}

    # 최상위층 섹터 ETF 상대수익 표 (축의 근거나 종목 발굴에 사용 금지)
    top_layer_rows = []
    for sym, label in TOP_LAYER_ETFS:
        info = calc_period_returns(bars_map.get(sym), equity_asof)
        row = {
            "symbol": sym,
            "label": label,
            "as_of_date": info["as_of_date"],
            "close": info["close"],
        }
        for k in ("1M", "3M", "6M", "1Y"):
            v = info.get(k)
            sv = spy_rets.get(k)
            row[f"ret_{k.lower()}"] = v
            row[f"ex_spy_{k.lower()}"] = round(v - sv, 2) if (v is not None and sv is not None) else None
        top_layer_rows.append(row)

    # 기존 tv_scan.py 재사용 업종 집계 (1M/3M/6M/1Y + SPY 초과수익)
    industry_scan = {
        "source": "TradingView America Scanner API (tv_scan.aggregate_quarterly)",
        "as_of_date": equity_asof,
        "fetched_at_utc": None,
        "rows_count": 0,
        "industry_count": 0,
        "spy_rets": spy_rets,
        "industries": [],
        "industries_top_3m": [],
        "industries_bottom_3m": [],
    }
    if not offline:
        rows, fetched_at = tv_scan.scan_rows(extra_cols=tv_scan.QUARTERLY_COLS)
        agg = tv_scan.aggregate_quarterly(rows, spy_rets=spy_rets)
        industry_scan.update(agg)
        industry_scan["fetched_at_utc"] = fetched_at
        update_est_hist(rows, equity_asof)

    # 2-4 & 2-5: 분기 종목 + 오염/누락 종목 fundamentals 실데이터 보강
    all_fds, refreshed_fds, audit_reasons = refresh_quarterly_fundamentals(q_syms, bars_map, equity_asof, offline=offline)
    fred_map = quarterly_engine.load_fred_map(facts_daily, BUNDLE_PATH)
    quarters_summary = quarterly_engine.compute_four_quarters_summary(bars_map, fred_map, equity_asof)

    # 요청 시 sample_bundle.js의 FACTS_STATIC.fundamentals + 누락 BARS(300거래일) 동기화
    if sync_bundle_fund and os.path.exists(BUNDLE_PATH):
        raw_b = open(BUNDLE_PATH, "r", encoding="utf-8").read()
        mb = re.search(r"window\.CR_SAMPLE\s*=\s*(\{.*\})\s*;?\s*$", raw_b, re.S)
        if mb:
            bobj = json.loads(mb.group(1))
            bobj.setdefault("FACTS_STATIC", {})["fundamentals"] = all_fds
            b_bars = bobj.setdefault("BARS", {})
            for sym in all_needed_bars:
                if sym in bars_map and (sym not in b_bars or len(b_bars[sym]) < 260):
                    b_bars[sym] = bars_map[sym][-320:]
            with open(BUNDLE_PATH, "w", encoding="utf-8") as bf:
                bf.write(raw_b[: mb.start()] + "window.CR_SAMPLE = ")
                json.dump(bobj, bf, ensure_ascii=False, separators=(",", ":"))
                bf.write(";\n")

    # 선물은 참고용 스냅샷으로만 보존 (본문 수치 금지)
    fut_snap = {}
    for fsym in ("NQ=F", "ES=F"):
        fbars = [b for b in (bars_map.get(fsym) or []) if (b.get("time") or "")[:10] <= equity_asof]
        if fbars:
            fut_snap[fsym] = {
                "as_of_date": fbars[-1]["time"][:10],
                "close": fbars[-1]["close"],
                "reference_only": True,
            }
    for fsym, rec in (facts_daily.get("futures_snapshot") or {}).items():
        if isinstance(rec, dict) and rec.get("close") is not None:
            fut_snap[f"{fsym}_afterhours"] = dict(rec, reference_only=True)

    # 종목별 기간별 상대수익 (Q3 상대수익 검사용)
    ticker_rel_perf = {}
    for sym, sb in bars_map.items():
        if sym in ("NQ=F", "ES=F", "RTY=F", "YM=F"):
            continue
        info = calc_period_returns(sb, equity_asof)
        if info["close"] is None:
            continue
        entry = {"as_of_date": info["as_of_date"], "close": info["close"]}
        for k in ("1M", "3M", "6M", "1Y"):
            v = info.get(k)
            sv = spy_rets.get(k)
            entry[f"ret_{k.lower()}"] = v
            entry[f"ex_spy_{k.lower()}"] = round(v - sv, 2) if (v is not None and sv is not None) else None
        ticker_rel_perf[sym] = entry

    doc = {
        "quarter": quarter,
        "collected_at": dt.datetime.now().isoformat(timespec="seconds"),
        "market_date": equity_asof,
        "equity_asof": equity_asof,
        "lines_sha256_before": lines_sha_before,
        "macro_regime_snapshot": build_macro_regime_snapshot(facts_daily, equity_asof),
        "spy_benchmark": {"symbol": "SPY", "as_of_date": spy_info["as_of_date"], "close": spy_info["close"], "returns": spy_rets},
        "top_layer_etf_rel": {
            "top_layer_only": True,
            "note": "최상위 상대수익 표 전용 (축의 근거나 종목 발굴에 사용 금지)",
            "as_of_date": equity_asof,
            "rows": top_layer_rows,
        },
        "industry_quarterly": industry_scan,
        "ticker_rel_perf": ticker_rel_perf,
        "fundamentals": {k: all_fds[k] for k in sorted(all_fds) if k in set(q_syms) | set(refreshed_fds)},
        "fundamentals_refreshed": sorted(refreshed_fds.keys()),
        "fundamentals_audit_reasons": audit_reasons,
        "quarters": quarters_summary,
        "futures_snapshot": fut_snap,
    }
    save_json(out_path, doc)
    print(
        f"QUARTERLY FACTS OK ({quarter}, equity_asof={equity_asof}, fred_asof={doc['macro_regime_snapshot']['fred_asof']}): "
        f"etfs={len(top_layer_rows)} | industries={industry_scan['industry_count']} | tickers={len(ticker_rel_perf)} | "
        f"refreshed_fund={len(refreshed_fds)} | quarters={len(quarters_summary)} | saved={os.path.relpath(out_path, ROOT)}"
    )
    return doc


def main():
    ap = argparse.ArgumentParser(description="Curve Report v2.3 분기 전망 수집기")
    ap.add_argument("--quarter", type=str, required=True, help="대상 분기 (예: 2027-Q1, TEST-Q0)")
    ap.add_argument("--offline", action="store_true", help="네트워크 없이 로컬 번들/facts 기준으로만 수집")
    ap.add_argument("--sync-bundle-fund", action="store_true", help="재수집한 fundamentals와 누락 분기 BARS를 sample_bundle.js에 반영")
    ap.add_argument("--output", type=str, default=OUT_PATH, help="저장 경로 (기본: data/quarterly_facts.json)")
    args = ap.parse_args()
    collect_quarterly(args.quarter, offline=args.offline, out_path=args.output, sync_bundle_fund=args.sync_bundle_fund)


if __name__ == "__main__":
    main()
