"""2차 결정(12/14 14:30) 숫자 계산 · Python만
python qa_decisions2_calc.py <out_json>
A: 2025-04-07 앞뒤 5거래일 HYG/IEF 최저 종가(Yahoo 종가 비율, 엔진 HYG/IEF 정의와 같은 종가÷종가)
B: 2년물(FRED DGS2) 1년 최고 종가와 날짜 (2025-12-11 ~ 2026-12-11)
"""
import json, sys, urllib.request, urllib.parse, datetime as dt
sys.stdout.reconfigure(encoding="utf-8")
out_p = sys.argv[1]
ASOF = "2026-12-11"

def fred(sid, start):
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={urllib.parse.quote(sid)}&cosd={start}"
    req = urllib.request.Request(url, headers={"User-Agent": "CurveReport/2.1"})
    text = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", errors="ignore")
    out = []
    for line in text.strip().splitlines()[1:]:
        p = line.split(",")
        if len(p) >= 2 and p[1] not in ("", "."):
            out.append((p[0].strip(), float(p[1])))
    return [(d, v) for d, v in out if d <= ASOF]

def yahoo(sym, rng="3y"):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?range={rng}&interval=1d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
    j = json.loads(urllib.request.urlopen(req, timeout=30).read().decode("utf-8"))
    r = j["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    return {dt.datetime.fromtimestamp(t, tz=dt.timezone.utc).strftime("%Y-%m-%d"): float(c)
            for t, c in zip(r.get("timestamp") or [], q["close"]) if c is not None}

hyg, ief = yahoo("HYG"), yahoo("IEF")
dates = sorted(d for d in hyg if d in ief)
i0 = dates.index("2025-04-07")
win = dates[i0 - 5:i0 + 6]
ratios = [(d, round(hyg[d] / ief[d], 5)) for d in win]
lo = min(ratios, key=lambda x: x[1])
res = {"A_STRESS_T_A2": {"window": [win[0], win[-1]], "n_days": len(win), "ratios": ratios,
                         "min": lo, "level": round(lo[1], 4),
                         "asof_ratio": round(hyg[ASOF] / ief[ASOF], 4)}}
dgs2 = fred("DGS2", "2025-01-01")
y1 = [(d, v) for d, v in dgs2 if d >= "2025-12-11"]
mx = max(y1, key=lambda x: (x[1], x[0]))
ties = [d for d, v in y1 if v == mx[1]]
res["B_BASE_T_A1"] = {"window": [y1[0][0], y1[-1][0]], "max": mx, "dates_at_max": ties, "level": mx[1], "asof": dgs2[-1]}
json.dump(res, open(out_p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(res, ensure_ascii=False, indent=1))
