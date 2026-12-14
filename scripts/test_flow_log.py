"""단기 수급 기록 단위 시험 (2026-12-14 · 지시서 handoff_flowlog_20261214 나-4 · 나-5)
실행: python scripts/test_flow_log.py            (네트워크 없음 · data/ 파일을 쓰지 않음)
      python scripts/test_flow_log.py --identity (임시 복사본에서 update_ledger 데일리를 모듈 있음/없음/강제 예외로 돌려
                                                  flow_log.json 말고 모든 출력이 바이트까지 같은지 확인)
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding="utf-8")

import flow_log as fl  # noqa: E402

RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print(f"{'PASS' if cond else 'FAIL'} {name}" + (f" — {detail}" if (detail and not cond) else ""))


def bdays(start, n):
    d, out = dt.date.fromisoformat(start), []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += dt.timedelta(days=1)
    return out


def test_math():
    hist = list(range(1, 101))
    check("백분위: 분포 한가운데", fl.percentile_rank(hist, 50.5) == 50.0, str(fl.percentile_rank(hist, 50.5)))
    check("백분위: 최댓값보다 크면 100", fl.percentile_rank(hist, 1000) == 100.0)
    check("백분위: 최솟값보다 작으면 0", fl.percentile_rank(hist, -1) == 0.0)
    check("백분위: 같은 값은 절반으로 셈", fl.percentile_rank([1] * 10 + [2] * 10, 1) == 25.0, str(fl.percentile_rank([1] * 10 + [2] * 10, 1)))
    check("백분위: 관측 20개 미만이면 None", fl.percentile_rank([1, 2, 3], 2) is None)
    check("종가 위치: (C−L)/(H−L)", fl.close_position(108, 100, 110) == 0.8)
    check("종가 위치: 고가=저가면 None", fl.close_position(100, 100, 100) is None)
    w = fl.next_day_win(100, 101, 99)
    check("다음 날 이김: 시가만 이겨도 이김 · 이긴 폭은 이긴 쪽 큰 값", w == {"open_ret": 1.0, "close_ret": -1.0, "win": True, "win_amt": 1.0}, str(w))
    w2 = fl.next_day_win(100, 98, 99.5)
    check("다음 날 이김: 둘 다 아래면 짐", w2["win"] is False and w2["win_amt"] is None, str(w2))
    w3 = fl.next_day_win(100, 100, 102)
    check("다음 날 이김: 같으면 이김(≥)", w3["win"] is True and w3["win_amt"] == 2.0, str(w3))
    check("다음 날 이김: 다음 날 값이 없으면 판단 안 함", fl.next_day_win(100, None, None)["win"] is None)
    check("거래대금 식음: 기준 아래 2일 연속인 날", fl.fade_after([500, 90, 120, 90, 80, 70], 100, 2) == 4)
    check("거래대금 식음: 하루만 아래면 아님", fl.fade_after([500, 90, 120, 90, 120], 100, 2) is None)
    pb = fl.first_pullback([100, 104, 101, 98, 105, 103], [1000, 900, 600, 400, 700, 500], 500)
    check("첫 눌림: 고점 104에서 98까지 깊이 · 날 수 · 그동안 거래대금 배수 · 끝남",
          pb["depth_pct"] == round((98 / 104 - 1) * 100, 2) and pb["days"] == 2 and pb["vt_mult"] == 1.0 and pb["ended"], str(pb))


def mk_bars(days, closes, vol=1_000_000, lows=None):
    out = []
    for i, d in enumerate(days):
        c = closes[i]
        lo = (lows or {}).get(d, c * 0.99)
        out.append({"time": d, "open": c * 0.998, "high": c * 1.01, "low": lo, "close": c, "volume": vol})
    return out


def fake_world():
    days = bdays("2025-11-03", 300)
    md = days[260]
    spy = mk_bars(days, [500 + (i % 7) * 0.5 for i in range(300)])
    base = [50 + ((i * 7) % 11 - 5) * 0.4 for i in range(300)]
    hot = list(base)
    hot[260] = 60.0  # 사건일 +20%
    for k in range(261, 300):
        hot[k] = 58.0 - (k - 261) * 0.05
    hot_bars = mk_bars(days, hot, lows={md: 55.0})
    hot_bars[260]["volume"] = 6_000_000
    for k in range(261, 300):
        hot_bars[k]["volume"] = 500_000 if k >= 264 else 2_000_000  # 사흘 뒤부터 거래대금이 식음
    calm = mk_bars(days, base)
    bars = {"HOT": hot_bars, "CALM": calm, "PEER": calm}
    liq = [
        {"name": "HOT", "description": "Hot Co", "sector": "Tech", "industry": "Software", "market_cap_basic": 2e10,
         "change": 19.5, "Value.Traded": 3.6e8, "average_volume_30d_calc": 1.0e6, "close": 60.0, "earnings_release_next_date": 1800000000},
        {"name": "CALM", "description": "Calm Co", "sector": "Tech", "industry": "Software", "market_cap_basic": 1e10,
         "change": 0.3, "Value.Traded": 5.0e7, "average_volume_30d_calc": 1.0e6, "close": 50.0},
        {"name": "PEER", "description": "Fixed peer", "sector": "Tech", "industry": "Semis", "market_cap_basic": 5e11,
         "change": 25.0, "Value.Traded": 9e9, "average_volume_30d_calc": 1.0e6, "close": 50.0},
    ]
    facts = {"market_date": md, "sectors": [{"name": "반도체", "peers": ["PEER"]}],
             "drivers_today": {"status": {"CREDIT": {"status": "wobble"}}}, "industry_flow": {"freshness": {"stale": False}}}
    return days, md, spy, bars, liq, facts


def test_record_and_follow():
    days, md, spy, bars, liq, facts = fake_world()
    fetch = lambda t, rng="1y": bars.get(t, [])
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "flow_log.json")
        res = fl.record_daily(market_date=md, flowlog_path=path, facts_doc=facts, liq_rows=liq, spy_bars=spy,
                              allow_network=False, fetch_bars=fetch, blindspot_doc={}, base_doc=fl.empty_doc())
        day = res["record"]
        tk = [r["ticker"] for r in day["picks"]]
        check("모집단: 데일리 고정 종목(peers)은 뺌", "PEER" not in tk and day["population"] == 2, str(tk))
        hot = next(r for r in day["picks"] if r["ticker"] == "HOT")
        check("고름: 배수·등락 둘 다 상위면 한 번만 · 이유 둘 다", tk.count("HOT") == 1 and sorted(hot["picked_by"]) == ["move", "mult"], str(hot["picked_by"]))
        check("칸: 스캐너 배수와 근거 표시", hot["mult"] == 6.0 and "scanner" in hot["mult_basis"], str(hot["mult"]))
        check("칸: 20일 평균 대비 배수(일봉)", hot["mult20"] is not None and hot["mult20"] > 5, str(hot["mult20"]))
        check("칸: 1년 분포 백분위(등락·거래대금) 최상단", hot["pctile_change_1y"] == 100.0 and hot["pctile_vt_1y"] == 100.0, f"{hot['pctile_change_1y']} {hot['pctile_vt_1y']}")
        check("칸: 종가 위치·SPY 같은 날·신용 다리·다음 실적", hot["close_pos"] is not None and hot["spy_change_pct"] is not None
              and hot["credit_leg"] == "wobble" and hot["next_er_date"] == "2027-01-15", json.dumps({k: hot[k] for k in ("close_pos", "spy_change_pct", "credit_leg", "next_er_date")}))
        check("칸: 모집단 안 평균 거래대금 순위", hot["rank_avg_vt"] in (1, 2) and hot["rank_of"] == 2, f"{hot['rank_avg_vt']}/{hot['rank_of']}")
        # 뒤따라 채우기: 21거래일 돌림
        for k in range(261, 283):
            fl.record_daily(market_date=days[k], flowlog_path=path, facts_doc=dict(facts, market_date=days[k]), liq_rows=[],
                            spy_bars=spy, allow_network=False, fetch_bars=fetch,
                            blindspot_doc={"first_seen_index": {"HOT": {"first_seen": days[270]}}})
        doc = json.load(open(path, encoding="utf-8"))
        row = next(r for d in doc["daily"] if d["market_date"] == md for r in d["picks"] if r["ticker"] == "HOT")
        fo = row["follow"]
        check("뒤따름: 1·5·10·20거래일 SPY 대비 수익", sorted(fo["ex_spy"].keys(), key=int) == ["1", "5", "10", "20"], str(fo["ex_spy"]))
        exp1 = round(((58.0 / 60.0 - 1) - (spy[261]["close"] / spy[260]["close"] - 1)) * 100, 2)
        check("뒤따름: 1일 SPY 대비 계산 맞음", fo["ex_spy"]["1"] == exp1, f"{fo['ex_spy']['1']} vs {exp1}")
        check("뒤따름: 다음 날 시가·종가 이김", fo["next_day"] and fo["next_day"]["win"] is False, str(fo["next_day"]))
        check("뒤따름: 사건일 저가(55) 아래 종가 없음 → 이탈일 None", fo["low_break_date"] is None, str(fo["low_break_date"]))
        check("뒤따름: 거래대금이 사건 전 평균 아래 2일 연속인 날", fo["vt_fade_date"] is not None, str(fo["vt_fade_date"]))
        check("뒤따름: 첫 눌림 깊이", fo["first_pullback"] and fo["first_pullback"]["depth_pct"] < 0, str(fo["first_pullback"]))
        check("뒤따름: 나중에 사각지대 상위 목록에 들어간 날", fo["blindspot_first_seen"] == days[270] and fo["flow_first"] is True, str(fo.get("blindspot_first_seen")))
        check("뒤따름: 20거래일 지나면 마감(trail 지움)", row["done"] and "trail" not in row, str(row.get("done")))
        n = fl.attach_material([{"ticker": "HOT", "market_date": md, "material": "있음", "persistence": "일시적", "burden": False,
                                 "source_url": "https://example.com/pr"}], path=path)
        doc = json.load(open(path, encoding="utf-8"))
        row = next(r for d in doc["daily"] if d["market_date"] == md for r in d["picks"] if r["ticker"] == "HOT")
        check("주간 재료 분류: 그 행에 붙음(본문 밖)", n == 1 and row["material"]["persistence"] == "일시적", str(row.get("material")))
        rv = fl.review_tables(doc)
        check("1월 검토 표: 배수×등락 구간 · 소멸 신호까지 거래일 · 재료별", rv["rows"] >= 2 and rv["by_mult_move"] and rv["days_to_vt_fade"]["n"] >= 1
              and rv["by_material"]["일시적"]["n"] == 1, json.dumps({k: rv[k] for k in ("rows", "days_to_vt_fade", "next_day_win_rate")}, ensure_ascii=False))
        top = fl.weekly_top(doc, days[262])
        check("주간 상위: 판정관 재료 분류 대상 목록", any(r["ticker"] == "HOT" and r["side"] == "up" for r in top), str(top)[:200])


def test_stale_and_roll():
    days, md, spy, bars, liq, facts = fake_world()
    f2 = dict(facts, industry_flow={"freshness": {"stale": True}})
    res = fl.record_daily(market_date=md, flowlog_path=os.devnull, facts_doc=f2, liq_rows=liq, spy_bars=spy,
                          allow_network=False, fetch_bars=lambda t, r="1y": [], blindspot_doc={}, base_doc=fl.empty_doc(),
                          dry_run=True, out_dir=tempfile.mkdtemp())
    check("스캐너 묵은 날: 고르지 않고 표시만", res["record"]["scanner_stale"] and res["record"]["picks"] == [])
    doc = fl.empty_doc()
    doc["daily"] = [{"market_date": d, "picks": [{"ticker": "A", "mult": 2.5, "change_pct": 5.0, "follow": {"ex_spy": {"20": 1.0}}}]}
                    for d in bdays("2026-01-02", 140)]
    fl._roll_monthly(doc, 130)
    check("보관: 130거래일 넘는 날은 월별 요약으로 접음", len(doc["daily"]) == 130 and doc["monthly_archive"]
          and sum(v["days"] for v in doc["monthly_archive"].values()) == 10, str({k: v["days"] for k, v in doc["monthly_archive"].items()}))


def test_fail_open():
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "flow_log.json")
        prev = fl.empty_doc()
        prev["daily"] = [{"market_date": "2026-12-10", "picks": []}]
        json.dump(prev, open(path, "w", encoding="utf-8"))
        res = fl.safe_record_daily(flowlog_path=path, market_date="2026-12-11", facts_doc={}, liq_rows=[], allow_network=False, force_error=True)
        doc = json.load(open(path, encoding="utf-8"))
        check("실패해도 막지 않음: ok=False 돌려줌(예외 안 던짐)", res["ok"] is False and "강제" in res["error"], str(res))
        check("실패해도 막지 않음: 지난 기록 그대로 · last_error만", doc["daily"] == prev["daily"] and doc["last_error"]["market_date"] == "2026-12-11", str(doc.get("last_error")))


# ---------------------------------------------------------------- 바이트 같음(update_ledger 데일리 · 임시 복사본)
def _tree_hash(root, skip):
    out = {}
    for base in ("data", "app"):
        for dp, _, fs in os.walk(os.path.join(root, base)):
            for f in fs:
                p = os.path.join(dp, f)
                rel = os.path.relpath(p, root).replace("\\", "/")
                if rel in skip or ".tmp." in rel:
                    continue
                b = open(p, "rb").read()
                if rel == "data/pending_data_fix_note.json":  # 기존 코드가 consumed_at에 실행 시각(now)을 적어 몇 초 차이 → 그 칸만 빼고 비교
                    import re as _re
                    b = _re.sub(rb'"consumed_at": "[^"]*"', b'"consumed_at": ""', b)
                out[rel] = hashlib.sha256(b).hexdigest()
    return out


def _copy_repo(dst):
    for d in ("scripts", "data", "app", "docs", ".agents"):
        src = os.path.join(ROOT, d)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(dst, d), ignore=shutil.ignore_patterns("__pycache__"))


def test_identity():
    tmp = tempfile.mkdtemp(prefix="cr_flid_")
    try:
        runs = {}
        for name, extra, env_add in (("without", ["--skip-flowlog"], {}), ("with", [], {}), ("forced_error", [], {"CR_FLOWLOG_FAIL_TEST": "1"})):
            d = os.path.join(tmp, name)
            _copy_repo(d)
            env = dict(os.environ, PYTHONIOENCODING="utf-8", CR_FAKE_NOW="2026-12-15T07:00:00", **env_add)
            r = subprocess.run([sys.executable, os.path.join(d, "scripts", "update_ledger.py"), "--mode", "daily", "--offline", "--skip-missed"] + extra,
                               cwd=d, capture_output=True, text=True, encoding="utf-8", env=env)
            runs[name] = (d, r)
            print(f"  [{name}] rc={r.returncode} · " + " | ".join([l for l in r.stdout.splitlines() if "수급" in l or "LEDGER" in l.upper()][:3]))
        skip = {"data/flow_log.json"}
        h = {k: _tree_hash(v[0], skip) for k, v in runs.items()}
        diff1 = sorted(k for k in set(h["with"]) | set(h["without"]) if h["with"].get(k) != h["without"].get(k))
        diff2 = sorted(k for k in set(h["forced_error"]) | set(h["without"]) if h["forced_error"].get(k) != h["without"].get(k))
        check("바이트 같음: update_ledger 성공(세 경우 모두 rc=0)", all(v[1].returncode == 0 for v in runs.values()),
              " / ".join(f"{k}:{v[1].returncode}:{v[1].stderr[-300:]}" for k, v in runs.items()))
        check("바이트 같음: 모듈 있음/없음 — flow_log.json 말고 data·app 출력이 같음", not diff1, str(diff1[:10]))
        check("바이트 같음: 강제 예외여도 다른 출력이 같고 발행 계속", not diff2, str(diff2[:10]))
        fe = json.load(open(os.path.join(runs["forced_error"][0], "data", "flow_log.json"), encoding="utf-8")) if os.path.exists(os.path.join(runs["forced_error"][0], "data", "flow_log.json")) else {}
        check("강제 예외: flow_log.json에 last_error만 남음", bool((fe or {}).get("last_error")), str((fe or {}).get("last_error")))
        if diff1 or diff2:
            for k in (diff1 + diff2)[:3]:
                print("   다른 파일:", k)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--identity", action="store_true")
    a = ap.parse_args()
    tests = [test_math, test_record_and_follow, test_stale_and_roll, test_fail_open] + ([test_identity] if a.identity else [])
    for fn in tests:
        try:
            fn()
        except Exception as e:
            import traceback
            traceback.print_exc()
            check(f"{fn.__name__} 예외 없음", False, f"{type(e).__name__}: {e}")
    bad = [r for r in RESULTS if not r[1]]
    print(f"\n시험 {len(RESULTS)}개 · 통과 {len(RESULTS) - len(bad)} · 실패 {len(bad)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
