"""단기 수급 기록 (scripts/flow_log.py · 2026-12-14 · 지시서 handoff_flowlog_20261214 나장)

목적: 1월 말 사각지대 검토 때 단기 수급 칸(설계 D)의 문턱을 '자료로' 정한다. 그래서 지금은 문턱으로 거르지 않고 넓게 기록한다.
  - 돌리는 때: update_ledger.py 성공 뒤, 배포 전(missed.py와 같은 자리). 실패해도 발행을 막지 않고 last_error만 남긴다.
  - 모집단: 그날 이미 받은 스캐너 원자료 중 유동성 통과 종목(사각지대와 같은 기준) − 데일리 고정 20종.
  - 고르는 것: 거래대금 배수 상위 10 + 등락 절댓값 상위 10(겹치면 한 번).
  - 뒤따라 채우는 칸: 1·5·10·20거래일 뒤 SPY 대비 수익, 다음 날 시가·종가 이김, 사건 당일 저가 종가 이탈일(소멸 신호 ③),
    거래대금이 사건 전 20일 평균 아래로 2일 연속(소멸 신호 ② · CONFIRM_DAYS와 같은 규칙), 첫 눌림 깊이·눌림 동안 거래대금 배수,
    다음 실적 예정일(원자료에 있으면 · 신호 ①), 이후 사각지대 상위 목록에 들어갔는지·그 날짜.
  - 1년 분포 백분위(등락·거래대금): 그날 고른 종목(최대 20개)만 기존 자료원(Yahoo 일봉)에서 1년치를 받는다. 새 자료원 없음.
  - 넘기지 않는 곳: 데일리 본문 · 판정관 자료 · 화면 묶음. 검색과 토큰을 쓰지 않는다(재료 분류는 주간 판정관이 한 번에 · attach_material).
보관: 최근 130거래일은 날짜별, 그보다 오래된 것은 월별 요약으로 접는다(사각지대와 같음).
"""
import argparse
import datetime as dt
import json
import os
import statistics
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
OUT_DIR = os.path.join(ROOT, "out")
FLOWLOG_PATH = os.path.join(DATA_DIR, "flow_log.json")
BLINDSPOT_PATH = os.path.join(DATA_DIR, "blindspot.json")
if os.path.join(ROOT, "scripts") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "scripts"))

# 임시값과 근거(reason_kind)
CONFIG = {
    "top_mult_n": 10,          # structure: 지시서 나-2(넓게 기록)
    "top_move_n": 10,          # structure: 지시서 나-2
    "keep_days": 130,          # consistency: 사각지대 장부 보관과 같음
    "windows": [1, 5, 10, 20], # consistency: 지시서 나-5 추적 창
    "confirm_days": 2,         # consistency: 작업대 선 확정 CONFIRM_DAYS
    "vt_avg_days": 20,         # structure: '20일 평균 거래대금'
    "pctile_days": 250,        # structure: '지난 1년 분포' = 약 250거래일
    "pick_fetch_cap": 20,      # structure: 지시서 나-5 '그날 고른 종목(최대 20개)만'
    "follow_fetch_cap": 20,    # 원자료에 없는 추적 종목만 같은 자료원에서 받기(하루 최대)
    "min_mcap_usd": 5_000_000_000,     # consistency: 사각지대 유동성 기준
    "min_val_traded_usd": 50_000_000,  # consistency: 사각지대 유동성 기준
    "mult_buckets": [1.5, 2.0, 3.0, 5.0],    # 1월 검토 표의 구간(기록용 · 고르는 문턱 아님)
    "move_buckets": [2.0, 4.0, 7.0, 10.0],
}


def _load(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _save(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = f"{path}.tmp.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _f(v):
    try:
        x = float(v)
        return x if x == x else None
    except (TypeError, ValueError):
        return None


def empty_doc():
    return {"version": 1, "updated": None, "config": dict(CONFIG), "last_error": None, "daily": [], "monthly_archive": {}}


# ---------------------------------------------------------------- 계산(단위 시험 대상)
def percentile_rank(history: list, value: float):
    """value가 history 분포에서 몇 백분위인지(0~100 · 같은 값은 절반으로 셈)."""
    h = [x for x in history if x is not None]
    if value is None or len(h) < 20:
        return None
    lt = sum(1 for x in h if x < value)
    eq = sum(1 for x in h if x == value)
    return round((lt + 0.5 * eq) / len(h) * 100.0, 1)


def close_position(close, low, high):
    """종가 위치 (종가 − 저가) / (고가 − 저가). 고가 = 저가면 None."""
    c, l, h = _f(close), _f(low), _f(high)
    if None in (c, l, h) or h <= l:
        return None
    return round((c - l) / (h - l), 3)


def next_day_win(event_close, next_open, next_close):
    """다음 날 시가·종가 수익과 이김(시가 또는 종가 ≥ 그날 종가) · 이긴 폭(이긴 쪽 중 큰 수익)."""
    c0 = _f(event_close)
    if not c0:
        return None
    o1, c1 = _f(next_open), _f(next_close)
    ro = None if o1 is None else round((o1 / c0 - 1) * 100.0, 2)
    rc = None if c1 is None else round((c1 / c0 - 1) * 100.0, 2)
    wins = [r for r in (ro, rc) if r is not None and r >= 0]
    return {"open_ret": ro, "close_ret": rc, "win": (bool(wins) if (ro is not None or rc is not None) else None),
            "win_amt": max(wins) if wins else None}


def first_pullback(closes: list, vts: list, vt_base: float):
    """사건 다음 날부터 첫 눌림: 사건 종가에서 시작한 고점 아래로 내려간 첫 구간의 깊이(%)·날 수·그동안 거래대금 배수.
    다시 고점 위 종가가 나오면 그 눌림은 끝(ended=True)."""
    if not closes:
        return None
    peak = closes[0]
    depth, days, pvts, ended = 0.0, 0, [], False
    for i in range(1, len(closes)):
        c = closes[i]
        if c is None:
            continue
        if c >= peak:
            if days:
                ended = True
                break
            peak = c
            continue
        days += 1
        depth = min(depth, (c / peak - 1) * 100.0)
        if i < len(vts) and vts[i] is not None:
            pvts.append(vts[i])
    if not days:
        return {"depth_pct": 0.0, "days": 0, "vt_mult": None, "ended": False, "peak": peak}
    vm = round(statistics.mean(pvts) / vt_base, 2) if (pvts and vt_base) else None
    return {"depth_pct": round(depth, 2), "days": days, "vt_mult": vm, "ended": ended, "peak": round(peak, 4)}


def fade_after(vts: list, base: float, confirm: int = 2):
    """거래대금이 기준(사건 전 20일 평균) 아래로 confirm일 연속 내려간 날의 위치(사건일 = 0). 없으면 None."""
    if not base:
        return None
    run = 0
    for i in range(1, len(vts)):
        v = vts[i]
        if v is not None and v < base:
            run += 1
            if run >= confirm:
                return i
        else:
            run = 0
    return None


def bucket(v, edges):
    if v is None:
        return None
    for e in edges:
        if v < e:
            return f"<{e}"
    return f">={edges[-1]}"


# ---------------------------------------------------------------- 자료
def _fixed_peers(facts):
    return {str(p).upper() for s in (facts.get("sectors") or []) for p in (s.get("peers") or []) if p}


def _credit_leg(facts):
    st = (((facts.get("drivers_today") or {}).get("status") or {}).get("CREDIT") or {})
    return st.get("status")


def _fetch_bars_default(t, rng="1y"):
    import collect as daily_collect
    return daily_collect.fetch_yahoo_bars(t.replace(".", "-"), t, rng) or []


def _er_date(row):
    v = row.get("earnings_release_next_date")
    if v in (None, ""):
        return None
    try:
        return dt.datetime.fromtimestamp(float(v), tz=dt.timezone.utc).date().isoformat()
    except Exception:
        return str(v)[:10]


def _spy_close_on(spy_bars, d):
    for b in reversed(spy_bars or []):
        if (b.get("time") or "")[:10] == d:
            return _f(b.get("close"))
    return None


def _spy_chg_on(spy_bars, d):
    bs = [b for b in (spy_bars or []) if (b.get("time") or "")[:10] <= d]
    if len(bs) < 2 or bs[-1]["time"][:10] != d:
        return None
    return round((_f(bs[-1]["close"]) / _f(bs[-2]["close"]) - 1) * 100.0, 2)


def pick_rows(liq_rows, exclude=(), n_mult=10, n_move=10):
    """모집단에서 거래대금 배수 상위 n_mult + 등락 절댓값 상위 n_move(겹치면 한 번). 배수는 스캐너 칸으로 고른다."""
    pop = []
    for r in liq_rows or []:
        t = str(r.get("name") or "").upper()
        if not t or t in exclude:
            continue
        chg, vt, av, c = _f(r.get("change")), _f(r.get("Value.Traded")), _f(r.get("average_volume_30d_calc")), _f(r.get("close"))
        base = (av * c) if (av and c) else None
        mult = round(vt / base, 2) if (vt and base) else None
        pop.append({"ticker": t, "row": r, "chg": chg, "vt": vt, "mult": mult, "avg_vt": base})
    by_mult = sorted([p for p in pop if p["mult"] is not None], key=lambda p: -p["mult"])[:n_mult]
    by_move = sorted([p for p in pop if p["chg"] is not None], key=lambda p: -abs(p["chg"]))[:n_move]
    picks, seen = [], {}
    for why, lst in (("mult", by_mult), ("move", by_move)):
        for p in lst:
            if p["ticker"] in seen:
                seen[p["ticker"]]["picked_by"].append(why)
                continue
            q = dict(p, picked_by=[why])
            seen[p["ticker"]] = q
            picks.append(q)
    rank = {p["ticker"]: i + 1 for i, p in enumerate(sorted([p for p in pop if p["avg_vt"]], key=lambda p: -p["avg_vt"]))}
    return picks, pop, rank


def build_pick_row(p, md, bars, spy_bars, rank, pop_n, credit):
    r = p["row"]
    bs = [b for b in (bars or []) if (b.get("time") or "")[:10] <= md and _f(b.get("close")) is not None]
    ev = bs[-1] if bs and bs[-1]["time"][:10] == md else None
    vts = [(_f(b["close"]) or 0) * (b.get("volume") or 0) for b in bs]
    chs = [((_f(b["close"]) / _f(a["close"])) - 1) * 100.0 for a, b in zip(bs[:-1], bs[1:]) if _f(a["close"])]
    n20, nyr = CONFIG["vt_avg_days"], CONFIG["pctile_days"]
    vt20 = statistics.mean(vts[-(n20 + 1):-1]) if (ev and len(vts) > n20) else None
    vt_ev = vts[-1] if ev else None
    close = _f(ev["close"]) if ev else _f(r.get("close"))
    row = {
        "id": f"{md}:{p['ticker']}", "market_date": md, "ticker": p["ticker"], "name": r.get("description"),
        "sector": r.get("sector"), "industry": r.get("industry"),
        "mcap_bn": round((_f(r.get("market_cap_basic")) or 0) / 1e9, 1),
        "change_pct": None if p["chg"] is None else round(p["chg"], 2),
        "value_traded_m": None if p["vt"] is None else round(p["vt"] / 1e6, 1),
        "mult": p["mult"], "mult_basis": "scanner: Value.Traded ÷ (30일 평균 거래량 × 종가) — 20일 평균을 원자료로 못 구해 스캐너 칸으로 고름",
        "mult20": round(vt_ev / vt20, 2) if (vt_ev and vt20) else None,
        "mult20_basis": "yahoo 일봉: 그날 거래대금 ÷ 직전 20거래일 평균 거래대금(종가×거래량)" if (vt_ev and vt20) else None,
        "close": None if close is None else round(close, 4),
        "open": _f(ev.get("open")) if ev else None, "high": _f(ev.get("high")) if ev else None, "low": _f(ev.get("low")) if ev else None,
        "close_pos": close_position(close, ev.get("low"), ev.get("high")) if ev else None,
        "pctile_change_1y": percentile_rank(chs[-(nyr + 1):-1], chs[-1]) if (ev and len(chs) > 20) else None,
        "pctile_vt_1y": percentile_rank(vts[-(nyr + 1):-1], vt_ev) if (ev and len(vts) > 20) else None,
        "pctile_obs": min(nyr, max(0, len(chs) - 1)) if ev else 0,
        "spy_change_pct": _spy_chg_on(spy_bars, md),
        "credit_leg": credit,
        "rank_avg_vt": rank.get(p["ticker"]), "rank_of": pop_n,
        "rank_basis": "유동성 모집단 안 30일 평균 거래량×종가 순위(스캐너 칸 · 정규장 20일 평균 대신)",
        "picked_by": p["picked_by"],
        "next_er_date": _er_date(r), "er_source": "scanner earnings_release_next_date" if _er_date(r) else "원자료에 없음",
        "vt20_base_m": None if vt20 is None else round(vt20 / 1e6, 2),
        "bars_source": "yahoo 1y" if ev else "스캐너만(일봉 못 받음)",
        "follow": {"ex_spy": {}, "next_day": None, "low_break_date": None, "vt_fade_date": None,
                   "first_pullback": None, "blindspot_first_seen": None, "flow_first": None},
        "trail": [[md, None if close is None else round(close, 4), None if vt_ev is None else round(vt_ev), _f(ev.get("open")) if ev else None,
                   _spy_close_on(spy_bars, md)]],
        "done": False, "material": None,
    }
    return row


def refresh_follow(row: dict, blindspot_doc: dict = None):
    """trail(사건일부터 매일 [날짜, 종가, 거래대금, 시가, SPY 종가])로 뒤따르는 칸을 다시 계산해요."""
    tr = row.get("trail") or []
    if not tr:
        return row
    c0, s0 = tr[0][1], tr[0][4]
    fol = row.setdefault("follow", {})
    for k in CONFIG["windows"]:
        if len(tr) > k and tr[k][1] and c0 and tr[k][4] and s0:
            fol.setdefault("ex_spy", {})[str(k)] = round(((tr[k][1] / c0 - 1) - (tr[k][4] / s0 - 1)) * 100.0, 2)
    if len(tr) > 1:
        fol["next_day"] = next_day_win(c0, tr[1][3], tr[1][1])
    low = row.get("low")
    if low is not None and not fol.get("low_break_date"):
        for x in tr[1:]:
            if x[1] is not None and x[1] < low:
                fol["low_break_date"] = x[0]
                break
    base = (row.get("vt20_base_m") or 0) * 1e6
    i = fade_after([x[2] for x in tr], base, CONFIG["confirm_days"])
    fol["vt_fade_date"] = tr[i][0] if i is not None else None
    fol["first_pullback"] = first_pullback([x[1] for x in tr], [x[2] for x in tr], base)
    fs = ((blindspot_doc or {}).get("first_seen_index") or {}).get(row["ticker"]) or {}
    if fs.get("first_seen"):
        fol["blindspot_first_seen"] = fs["first_seen"]
        fol["flow_first"] = row["market_date"] < fs["first_seen"]
    if len(tr) > max(CONFIG["windows"]):
        row["done"] = True
        row["trail_len"] = len(tr)
        row.pop("trail", None)
    return row


def _roll_monthly(doc, keep):
    daily = sorted(doc.get("daily") or [], key=lambda d: d["market_date"])
    if len(daily) <= keep:
        doc["daily"] = daily
        return
    old, doc["daily"] = daily[:-keep], daily[-keep:]
    arch = doc.setdefault("monthly_archive", {})
    for rec in old:
        ym = rec["market_date"][:7]
        cur = arch.setdefault(ym, {"days": 0, "picks": 0, "cells": {}})
        cur["days"] += 1
        for r in rec.get("picks") or []:
            cur["picks"] += 1
            key = f"{bucket(r.get('mult20') or r.get('mult'), CONFIG['mult_buckets'])}|{bucket(abs(r.get('change_pct') or 0), CONFIG['move_buckets'])}"
            cell = cur["cells"].setdefault(key, {"n": 0, "ex20": [], "low_break": 0, "fade": 0})
            cell["n"] += 1
            e20 = ((r.get("follow") or {}).get("ex_spy") or {}).get("20")
            if e20 is not None:
                cell["ex20"].append(e20)
            cell["low_break"] += 1 if (r.get("follow") or {}).get("low_break_date") else 0
            cell["fade"] += 1 if (r.get("follow") or {}).get("vt_fade_date") else 0


# ---------------------------------------------------------------- 하루 기록
def record_daily(market_date=None, flowlog_path=FLOWLOG_PATH, facts_doc=None, liq_rows=None, spy_bars=None,
                 freshness=None, allow_network=True, dry_run=False, out_dir=None, force_error=False,
                 fetch_bars=None, blindspot_doc=None, base_doc=None):
    if force_error:
        raise RuntimeError("강제 예외 시험(force_error=True)")
    facts = facts_doc if isinstance(facts_doc, dict) else (_load(os.path.join(DATA_DIR, "facts.json"), {}) or {})
    md = market_date or facts.get("market_date")
    fetch = fetch_bars or (_fetch_bars_default if allow_network else (lambda t, rng="1y": []))
    if spy_bars is None:
        spy_bars = (facts.get("bars") or {}).get("SPY") or []
        if not spy_bars:
            try:
                import missed as ms
                spy_bars = ms._fetch_spy_bars(bundle=ms._load_bundle(), facts_doc=facts, allow_network=allow_network)
            except Exception:
                spy_bars = []
    if freshness is None:
        freshness = (facts.get("industry_flow") or {}).get("freshness") or {}
    stale = bool(freshness.get("stale", False))
    if liq_rows is None and allow_network:
        import tv_scan
        liq_rows, _ = tv_scan.scan_liquidity_rows(min_mcap=CONFIG["min_mcap_usd"], min_val_traded=CONFIG["min_val_traded_usd"],
                                                  extra_cols=tv_scan.BLINDSPOT_COLS)
    liq_rows = liq_rows or []
    doc = base_doc if isinstance(base_doc, dict) else _load(flowlog_path, None)
    doc = json.loads(json.dumps(doc)) if isinstance(doc, dict) and isinstance(doc.get("daily"), list) else empty_doc()
    if blindspot_doc is None:
        blindspot_doc = _load(BLINDSPOT_PATH, {}) or {}

    exclude = _fixed_peers(facts)
    credit = _credit_leg(facts)
    day = {"market_date": md, "recorded_at": dt.datetime.now().isoformat(timespec="seconds"), "scanner_stale": stale,
           "population": 0, "excluded_fixed": sorted(exclude), "spy_close": _spy_close_on(spy_bars, md),
           "spy_change_pct": _spy_chg_on(spy_bars, md), "credit_leg": credit, "picks": []}
    updated = 0
    cache = {}
    if not stale and liq_rows:
        picks, pop, rank = pick_rows(liq_rows, exclude, CONFIG["top_mult_n"], CONFIG["top_move_n"])
        day["population"] = len(pop)
        for p in picks[:CONFIG["pick_fetch_cap"]]:
            try:
                cache[p["ticker"]] = fetch(p["ticker"], "1y")
            except Exception:
                cache[p["ticker"]] = []
        day["picks"] = [build_pick_row(p, md, cache.get(p["ticker"]), spy_bars, rank, len(pop), credit) for p in picks]
        # 업종 계층 지도(peer_basket v2 3장): 지도 안 종목이면 그날 갈라진 층·꼬리표를 남긴다(1월 검토: 혼자 vs 무리로 움직인 종목)
        _st = facts.get("split_today") or {}
        for row in day["picks"]:
            sr = (_st.get("targets") or {}).get(row["ticker"])
            if sr and not sr.get("error"):
                l1 = (sr.get("path") or {}).get("L1", {}).get("id")
                row["split"] = {"layer": sr.get("split_layer"), "path": {k: v.get("id") for k, v in (sr.get("path") or {}).items()},
                                "tag_flags": ([((_st.get("tag_splits") or {}).get(l1) or {}).get("top_axis")]
                                              if ((_st.get("tag_splits") or {}).get(l1) or {}).get("flagged") else [])}
            else:
                row["split"] = None  # 계층 지도 밖
    if True:  # 지난 기록 뒤따라 채우기는 오늘 고를 원자료가 없거나 묵어도 해요(일봉은 같은 자료원)
        # 지난 기록 뒤따라 채우기(오늘 원자료 → 없으면 같은 자료원 일봉 · 하루 최대 follow_fetch_cap개)
        by_t = {str(r.get("name") or "").upper(): r for r in liq_rows}
        spy_c = day["spy_close"]
        fetched = 0
        for rec in doc.get("daily") or []:
            if rec["market_date"] >= md:
                continue
            for row in rec.get("picks") or []:
                if row.get("done") or not row.get("trail"):
                    continue
                if row["trail"][-1][0] >= md:
                    continue
                t = row["ticker"]
                need_open = len(row["trail"]) == 1
                c = vt = o = None
                if t in cache or need_open or t not in by_t:
                    if t not in cache and fetched < CONFIG["follow_fetch_cap"]:
                        try:
                            cache[t] = fetch(t, "1mo")
                        except Exception:
                            cache[t] = []
                        fetched += 1
                    bb = [b for b in cache.get(t) or [] if (b.get("time") or "")[:10] == md]
                    if bb:
                        c, o = _f(bb[0]["close"]), _f(bb[0].get("open"))
                        vt = (c or 0) * (bb[0].get("volume") or 0)
                if c is None and t in by_t:
                    c, vt = _f(by_t[t].get("close")), _f(by_t[t].get("Value.Traded"))
                if c is None:
                    continue
                row["trail"].append([md, round(c, 4), None if vt is None else round(vt), o, spy_c])
                refresh_follow(row, blindspot_doc)
                updated += 1
        for row in day["picks"]:
            refresh_follow(row, blindspot_doc)
    doc["daily"] = [d for d in doc.get("daily") or [] if d["market_date"] != md] + [day]
    _roll_monthly(doc, int(doc.get("config", {}).get("keep_days") or CONFIG["keep_days"]))
    doc["updated"] = md
    doc["last_error"] = None
    if dry_run:
        od = out_dir or os.path.join(OUT_DIR, "flow_log_dryrun")
        _save(os.path.join(od, "flow_log_dryrun.json"), doc)
        with open(os.path.join(od, f"dryrun_summary_{md}.md"), "w", encoding="utf-8") as f:
            f.write(summary_markdown(day))
        return {"ok": True, "dry_run": True, "record": day, "updated_rows": updated, "out_dir": od}
    _save(flowlog_path, doc)
    return {"ok": True, "dry_run": False, "record": day, "updated_rows": updated, "path": flowlog_path}


def safe_record_daily(flowlog_path=FLOWLOG_PATH, **kw):
    """실패해도 발행을 막지 않아요: 지난 기록은 그대로 두고 last_error만 남겨요."""
    try:
        return record_daily(flowlog_path=flowlog_path, **kw)
    except Exception as exc:
        msg = f"{type(exc).__name__}: {exc}"
        print(f"[경고 · 단기 수급 기록 건너뜀 — 발행 계속] {msg}", file=sys.stderr)
        if not kw.get("dry_run"):
            try:
                prev = _load(flowlog_path, None)
                prev = prev if isinstance(prev, dict) else empty_doc()
                prev["last_error"] = {"at": dt.datetime.now().isoformat(timespec="seconds"), "market_date": kw.get("market_date"), "error": msg}
                _save(flowlog_path, prev)
            except Exception as e2:
                print(f"[경고 · last_error 저장 실패 — 발행 계속] {e2}", file=sys.stderr)
        return {"ok": False, "error": msg}


def summary_markdown(day: dict) -> str:
    L = [f"# 단기 수급 기록 미리보기 ({day['market_date']})", "",
         f"- 모집단 {day['population']}종(고정 {len(day['excluded_fixed'])}종 뺌) · SPY {day['spy_change_pct']}% · 신용 다리 {day['credit_leg']} · stale {day['scanner_stale']}", "",
         "| 종목 | 업종 | 등락% | 거래대금($M) | 배수(스캐너) | 배수(20일) | 등락 1년 백분위 | 거래대금 1년 백분위 | 종가 위치 | 고른 이유 | 다음 실적 |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in day.get("picks") or []:
        L.append(f"| {r['ticker']} | {r.get('industry') or r.get('sector')} | {r.get('change_pct')} | {r.get('value_traded_m')} | {r.get('mult')} | {r.get('mult20')} | "
                 f"{r.get('pctile_change_1y')} | {r.get('pctile_vt_1y')} | {r.get('close_pos')} | {'·'.join(r.get('picked_by') or [])} | {r.get('next_er_date') or '-'} |")
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------- 주간: 재료 분류(판정관 · 본문 밖)
def weekly_top(doc: dict, week_end: str, days: int = 5, n: int = 5) -> list:
    """그 주 기록에서 상승·하락 상위 n개씩(판정관 재료 분류 대상 · 본문에 넣지 않음)."""
    recs = sorted([d for d in (doc or {}).get("daily") or [] if d["market_date"] <= week_end], key=lambda d: d["market_date"])[-days:]
    rows = [r for d in recs for r in d.get("picks") or [] if r.get("change_pct") is not None]
    up = sorted(rows, key=lambda r: -r["change_pct"])[:n]
    dn = sorted(rows, key=lambda r: r["change_pct"])[:n]
    keep = ("id", "market_date", "ticker", "name", "industry", "change_pct", "mult", "mult20", "close_pos", "next_er_date")
    return [dict({k: r.get(k) for k in keep}, side="up") for r in up] + [dict({k: r.get(k) for k in keep}, side="down") for r in dn]


def attach_material(items: list, path: str = FLOWLOG_PATH) -> int:
    """주간 판정관의 flow_material[{id 또는 ticker+market_date, material, persistence, burden, source_url, note}]을 그 행에 붙여요."""
    if not items:
        return 0
    doc = _load(path, None)
    if not isinstance(doc, dict):
        return 0
    idx = {r["id"]: r for d in doc.get("daily") or [] for r in d.get("picks") or []}
    n = 0
    for it in items:
        if not isinstance(it, dict):
            continue
        rid = it.get("id") or f"{it.get('market_date')}:{str(it.get('ticker') or '').upper()}"
        r = idx.get(rid)
        if not r:
            continue
        r["material"] = {k: it.get(k) for k in ("material", "persistence", "burden", "source_url", "note")}
        r["material"]["classified_at"] = dt.date.today().isoformat()
        n += 1
    if n:
        _save(path, doc)
    return n


def _q(xs, p):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    return round(xs[int(p * (len(xs) - 1))], 2)


def review_tables(doc: dict) -> dict:
    """1월 말 사각지대 검토 '단기 수급' 장 표(Python만 계산 · 글은 해석만):
    ① 배수 × 등락 구간별 표본 수와 20거래일 SPY 대비 수익 분포(중앙값·하위 20%·상위 20%)
    ② 소멸 신호(③ 사건일 저가 이탈 · ② 거래대금 식음)까지 걸린 거래일 분포
    ③ 다음 날 이김 비율 · 종가 위치 상·하단별 20일 수익 · 재료 분류(지속형/일시적)별 20일 수익"""
    rows = [r for d in (doc or {}).get("daily") or [] for r in d.get("picks") or []]
    cells = defaultdict(list)
    for r in rows:
        m = r.get("mult20") if r.get("mult20") is not None else r.get("mult")
        key = (bucket(m, CONFIG["mult_buckets"]), bucket(abs(r.get("change_pct") or 0), CONFIG["move_buckets"]), "up" if (r.get("change_pct") or 0) >= 0 else "down")
        cells[key].append(r)

    def dist(rs):
        e20 = [((x.get("follow") or {}).get("ex_spy") or {}).get("20") for x in rs]
        e20 = [v for v in e20 if v is not None]
        return {"n": len(rs), "n_done20": len(e20), "ex20_p20": _q(e20, 0.2), "ex20_med": _q(e20, 0.5), "ex20_p80": _q(e20, 0.8)}

    def days_to(rs, fld):
        out = []
        for x in rs:
            d0, d1 = x.get("market_date"), (x.get("follow") or {}).get(fld)
            if d0 and d1:
                out.append(sum(1 for i in range((dt.date.fromisoformat(d1) - dt.date.fromisoformat(d0)).days)
                               if (dt.date.fromisoformat(d0) + dt.timedelta(days=i + 1)).weekday() < 5))
        return {"n": len(out), "med": _q(out, 0.5), "p80": _q(out, 0.8)}

    nd = [((x.get("follow") or {}).get("next_day") or {}).get("win") for x in rows]
    nd = [v for v in nd if v is not None]
    return {
        "rows": len(rows), "days": len((doc or {}).get("daily") or []),
        "by_mult_move": [{"mult": k[0], "move": k[1], "side": k[2], **dist(v)} for k, v in sorted(cells.items(), key=lambda kv: str(kv[0]))],
        "days_to_low_break": days_to(rows, "low_break_date"),
        "days_to_vt_fade": days_to(rows, "vt_fade_date"),
        "next_day_win_rate": (round(sum(nd) / len(nd) * 100, 1) if nd else None), "next_day_n": len(nd),
        "close_pos_top": dist([x for x in rows if (x.get("close_pos") or 0) >= 0.8]),
        "close_pos_bottom": dist([x for x in rows if x.get("close_pos") is not None and x["close_pos"] <= 0.2]),
        "by_material": {k: dist([x for x in rows if ((x.get("material") or {}).get("persistence")) == k]) for k in ("지속형", "일시적")},
        "monthly_archive": (doc or {}).get("monthly_archive") or {},
    }


def main():
    ap = argparse.ArgumentParser(description="단기 수급 기록(코드 전용 · 토큰 0)")
    ap.add_argument("--review", action="store_true", help="1월 검토용 표만 출력(파일을 쓰지 않음)")
    ap.add_argument("--dry-run", action="store_true", help="out/flow_log_dryrun/에만 쓰기(data/flow_log.json 안 건드림)")
    ap.add_argument("--facts", default=None, help="facts.json 경로(재현 때 out/replay_<날짜>/facts.json)")
    ap.add_argument("--market-date", default=None)
    ap.add_argument("--fresh", action="store_true", help="기존 기록 없이 빈 문서에서 시작(미리 돌리기용)")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    if a.review:
        print(json.dumps(review_tables(_load(FLOWLOG_PATH, {}) or {}), ensure_ascii=False, indent=1))
        return
    facts =_load(a.facts or os.path.join(DATA_DIR, "facts.json"), {}) or {}
    res = record_daily(market_date=a.market_date or facts.get("market_date"), facts_doc=facts, dry_run=a.dry_run,
                       base_doc=empty_doc() if a.fresh else None)
    rec = res["record"]
    print(f"FLOW LOG {'DRYRUN ' if a.dry_run else ''}OK ({rec['market_date']}): 모집단 {rec['population']} · 고른 종목 {len(rec['picks'])} · 뒤따라 채운 기록 {res['updated_rows']} · stale={rec['scanner_stale']}")
    print(summary_markdown(rec))


if __name__ == "__main__":
    main()
