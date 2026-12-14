"""결정 문서(12/14 14시) 숫자 계산 · Python만
python qa_decisions_calc.py <worktree_root> <out_json>
"""
import json, sys, os, urllib.request, urllib.parse, datetime as dt, statistics, re
sys.stdout.reconfigure(encoding="utf-8")
root, out_p = sys.argv[1], sys.argv[2]
ASOF = "2026-12-11"

def fred(sid, start="2016-01-01"):
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={urllib.parse.quote(sid)}&cosd={start}"
    req = urllib.request.Request(url, headers={"User-Agent": "CurveReport/2.1"})
    text = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", errors="ignore")
    out = []
    for line in text.strip().splitlines()[1:]:
        p = line.split(",")
        if len(p) >= 2 and p[1] not in ("", "."):
            try:
                out.append((p[0].strip(), float(p[1])))
            except ValueError:
                pass
    return [(d, v) for d, v in out if d <= ASOF]

def yahoo(sym, rng="5y"):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?range={rng}&interval=1d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
    j = json.loads(urllib.request.urlopen(req, timeout=30).read().decode("utf-8"))
    r = j["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    out = []
    for i, t in enumerate(r.get("timestamp") or []):
        d = dt.datetime.fromtimestamp(t, tz=dt.timezone.utc).strftime("%Y-%m-%d")
        c, h = q["close"][i], q["high"][i]
        if c is None or d > ASOF:
            continue
        out.append({"time": d, "close": float(c), "high": float(h) if h is not None else None})
    return out

res = {}

# 결정 4 · STRESS_T_A2: 지난 3년 가산금리 >= 4.75 인 날들의 HYG/IEF 중앙값
baml = fred("BAMLH0A0HYM2", "2006-01-01")
hyg, ief = yahoo("HYG", "5y"), yahoo("IEF", "5y")
hi = {b["time"]: b["close"] for b in hyg}
ii = {b["time"]: b["close"] for b in ief}
ratio = {d: hi[d] / ii[d] for d in hi if d in ii}
win = [(d, v) for d, v in baml if d >= "2023-12-11"]
days_ge = [(d, v) for d, v in win if v >= 4.75]
r_ge = [ratio[d] for d, _ in days_ge if d in ratio]
mx = max(win, key=lambda x: x[1])
alt = {}
for cut in (4.4, 4.0):
    dd = [d for d, v in win if v >= cut and d in ratio]
    alt[str(cut)] = {"days": len(dd), "median_hyg_ief": round(statistics.median([ratio[d] for d in dd]), 4) if dd else None,
                     "dates": [dd[0], dd[-1]] if dd else None}
res["STRESS_T_A2"] = {
    "baml_window": [win[0][0], win[-1][0]], "baml_obs": len(win),
    "baml_max": mx, "days_baml_ge_4_75": len(days_ge),
    "median_hyg_ief_on_those_days": round(statistics.median(r_ge), 4) if r_ge else None,
    "hyg_ief_at_baml_max_date": round(ratio.get(mx[0]), 4) if mx[0] in ratio else None,
    "alternatives_not_applied": alt,
}

# 결정 2 · SMH 60거래일 SPY 대비 초과수익, 지난 3년 분포 상위 20% 경계
smh, spy = yahoo("SMH", "5y"), yahoo("SPY", "5y")
sp = {b["time"]: b["close"] for b in spy}
sm = [(b["time"], b["close"]) for b in smh if b["time"] in sp]
ex = []
for i in range(60, len(sm)):
    d0, a0 = sm[i - 60]
    d1, a1 = sm[i]
    ex.append((d1, ((a1 / a0) - (sp[d1] / sp[d0])) * 100.0))
ex3 = sorted(x for d, x in ex if d >= "2023-12-11")
p80 = ex3[int(0.8 * (len(ex3) - 1))]
res["SEMI_LEAD_60d"] = {"definition": "SMH 60거래일 수익률 − SPY 60거래일 수익률(%p), Yahoo 종가", "window_end_from": "2023-12-11",
                        "n": len(ex3), "p80_top20_boundary_pp": round(p80, 2), "median_pp": round(statistics.median(ex3), 2),
                        "asof_value_pp": round(ex[-1][1], 2), "asof_date": ex[-1][0]}

# 결정 4 · BASE_T_A1: 정책금리 상단 + 25bp
fed = fred("DFEDTARU", "2024-01-01")
res["BASE_T_A1"] = {"DFEDTARU_asof": fed[-1], "level": round(fed[-1][1] + 0.25, 2),
                    "last_change": next(((fed[i][0], fed[i - 1][1], fed[i][1]) for i in range(len(fed) - 1, 0, -1) if fed[i][1] != fed[i - 1][1]), None)}

# 결정 4 · BASE_M1/M2: 52주 장중 고점과 날짜 (Yahoo high + 번들 BARS high 대조)
bundle = open(os.path.join(root, "app", "data", "sample_bundle.js"), encoding="utf-8").read()
mb = re.search(r"window\.CR_SAMPLE\s*=\s*(\{.*\})\s*;?\s*$", bundle, re.S)
bars = (json.loads(mb.group(1)).get("BARS") or {}) if mb else {}
for cid, tk, lvl in (("BASE_M1", "PANW", 481.24), ("BASE_M2", "FTNT", 197.13)):
    yb = [b for b in yahoo(tk, "2y") if b["time"] >= "2025-12-11" and b["high"]]
    yhi = max(yb, key=lambda b: b["high"])
    bb = [b for b in (bars.get(tk) or []) if str(b.get("time", ""))[:10] >= "2025-12-11" and b.get("high")]
    bhi = max(bb, key=lambda b: float(b["high"])) if bb else None
    exact_y = [b["time"] for b in yb if abs(b["high"] - lvl) < 0.006]
    exact_b = [str(b["time"])[:10] for b in bb if abs(float(b["high"]) - lvl) < 0.006]
    res[cid] = {"ticker": tk, "level": lvl,
                "yahoo_52w_intraday_high": [yhi["time"], round(yhi["high"], 2)],
                "bundle_52w_intraday_high": [str(bhi["time"])[:10], round(float(bhi["high"]), 2)] if bhi else None,
                "dates_high_equals_level_yahoo": exact_y, "dates_high_equals_level_bundle": exact_b}

json.dump(res, open(out_p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(res, ensure_ascii=False, indent=1))
