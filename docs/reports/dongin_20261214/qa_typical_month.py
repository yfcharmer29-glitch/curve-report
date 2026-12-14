"""동인 지도 '보통 한 달 움직임' 계산 · Python만 (dongin_map_v1_addendum_20261214.md 2장)
python docs/reports/dongin_20261214/qa_typical_month.py <out_json>

정의(addendum 2장): 지난 3년 20거래일 변화 중 나쁜 방향 상위 20% 경계(history).
SEMI_LEAD(분기 v2.1 결정 C)와 같은 규칙(consistency): 변화 끝 날짜 2023-12-11 ~ 2026-12-11, 겹치는 창,
정렬 뒤 index int(0.8 × (n−1)) 값(qa_decisions_calc.py 결정 2와 같은 계산).

단위(분기 엔진 compute_volatility_threshold와 같은 갈래 · consistency):
- 금리·가산금리(US02Y=DGS2, US10Y=DGS10, BAMLH0A0HYM2): 20관측 차이(%p) → bp로도 표기
- 비율·지수·건수(HYG/IEF, VIX, ICSA): 20관측(ICSA는 주간이라 4관측 = 약 20거래일) 단순 변화율(%)
'나쁜 방향' = 그 다리를 꺾는 쪽(꺾임 조건의 direction): below면 하락, above면 상승.
"""
import datetime as dt
import json
import sys
import urllib.parse
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")
OUT = sys.argv[1]
ASOF = "2026-12-11"
START = "2023-12-11"


def fred(sid, start="2022-10-01"):
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={urllib.parse.quote(sid)}&cosd={start}"
    req = urllib.request.Request(url, headers={"User-Agent": "CurveReport/2.1"})
    text, err = None, None
    for wait in (0, 3, 8, 15):
        try:
            import time
            time.sleep(wait)
            text = urllib.request.urlopen(req, timeout=40).read().decode("utf-8", errors="ignore")
            break
        except Exception as e:  # FRED 일시 404/502 → 다시 시도
            err = e
    if text is None:
        raise err
    out = []
    for line in text.strip().splitlines()[1:]:
        p = line.split(",")
        if len(p) >= 2 and p[1] not in ("", "."):
            out.append((p[0].strip(), float(p[1])))
    return [(d, v) for d, v in out if d <= ASOF]


def yahoo(sym, rng="5y"):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?range={rng}&interval=1d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
    j = json.loads(urllib.request.urlopen(req, timeout=40).read().decode("utf-8"))
    r = j["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    return {dt.datetime.fromtimestamp(t, tz=dt.timezone.utc).strftime("%Y-%m-%d"): float(c)
            for t, c in zip(r.get("timestamp") or [], q["close"]) if c is not None}


hyg, ief, vix = yahoo("HYG"), yahoo("IEF"), yahoo("^VIX")
SER = {
    "HYG/IEF": [(d, hyg[d] / ief[d]) for d in sorted(set(hyg) & set(ief)) if d <= ASOF],
    "VIX": [(d, v) for d, v in sorted(vix.items()) if d <= ASOF],
    "BAMLH0A0HYM2": fred("BAMLH0A0HYM2"),
    "US02Y": fred("DGS2"),
    "US10Y": fred("DGS10"),
    "ICSA": [(d, v / 1000.0) for d, v in fred("ICSA")],   # 천 건(K) — 분기 조건 240과 같은 단위
}
KIND = {"HYG/IEF": "pct", "VIX": "pct", "ICSA": "pct", "BAMLH0A0HYM2": "abs", "US02Y": "abs", "US10Y": "abs"}
STEP = {"ICSA": 4}
SRC = {"HYG/IEF": "Yahoo HYG÷IEF 종가", "VIX": "Yahoo ^VIX 종가", "BAMLH0A0HYM2": "FRED BAMLH0A0HYM2",
       "US02Y": "FRED DGS2", "US10Y": "FRED DGS10", "ICSA": "FRED ICSA(주간, 천 건)"}


def typical(target, direction):
    s = SER[target]
    k = STEP.get(target, 20)
    ch = []
    for i in range(k, len(s)):
        d1, v1 = s[i]
        d0, v0 = s[i - k]
        if d1 < START:
            continue
        c = (v1 / v0 - 1) * 100.0 if KIND[target] == "pct" else (v1 - v0)
        ch.append(c if direction == "above" else -c)   # 나쁜 방향을 +로
    srt = sorted(ch)
    p80 = srt[int(0.8 * (len(srt) - 1))]
    return {"target": target, "direction": direction, "unit": "%" if KIND[target] == "pct" else "%p",
            "value": round(p80, 4), "value_bp": round(p80 * 100) if KIND[target] == "abs" else None,
            "n": len(srt), "step_obs": k, "window_end_from": START, "window_end_to": s[-1][0],
            "median_adverse": round(srt[len(srt) // 2], 4), "source": SRC[target],
            "last": {"date": s[-1][0], "value": round(s[-1][1], 4)}}


PAIRS = [("HYG/IEF", "below"), ("BAMLH0A0HYM2", "above"), ("VIX", "above"), ("US02Y", "below"),
         ("BAMLH0A0HYM2", "below"), ("ICSA", "above"), ("US10Y", "below")]
res = {"asof": ASOF, "definition": "지난 3년(변화 끝 날짜 2023-12-11~2026-12-11) 20거래일 변화 중 나쁜 방향 상위 20% 경계 · 정렬 index int(0.8×(n−1))",
       "typical_month": {f"{t}|{d}": typical(t, d) for t, d in PAIRS}}
json.dump(res, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
for k, v in res["typical_month"].items():
    print(k, v["value"], v["unit"], "bp" if v["value_bp"] is not None else "", v["value_bp"], "n", v["n"], v["window_end_to"], "median", v["median_adverse"], "last", v["last"])
