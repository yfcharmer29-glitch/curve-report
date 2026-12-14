"""분기 개정 v2.1 · 조건 근거 재료 계산 (Python만 · 저장소 밖 임시)
python qa_materials.py <worktree_root> <out_json>
- FRED(DGS2·DGS10·BAMLH0A0HYM2·VIXCLS·ICSA) 10년, Yahoo(HYG·IEF·SMH·SPY·PANW·FTNT) 10년
- 조건마다: 10년 분포에서 문턱 백분위, 문턱 너머 비율, 연도별 최고·최저(날짜), 최근 1년 고점·저점(날짜), 12/11 값, 같은 지표·문턱을 쓰는 다른 조건
- SMH 20거래일 SPY 대비 초과수익 3년 분포 상위 20% 경계
"""
import json, sys, os, urllib.request, urllib.parse, datetime as dt, statistics, bisect
sys.stdout.reconfigure(encoding="utf-8")
root, out_p = sys.argv[1], sys.argv[2]
ASOF = "2026-12-11"
START10 = "2016-12-12"

def fred(sid):
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={urllib.parse.quote(sid)}&cosd=2006-01-01"
    req = urllib.request.Request(url, headers={"User-Agent": "CurveReport/2.1"})
    text = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", errors="ignore")
    out = []
    for line in text.strip().splitlines()[1:]:
        p = line.split(",")
        if len(p) < 2 or p[1] in ("", "."):
            continue
        try:
            out.append((p[0].strip(), float(p[1])))
        except ValueError:
            pass
    return out

def yf_close(sym, period="10y"):
    # collect.py와 같은 Yahoo v8 공개 JSON 방식(조정 전 종가)
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?range={period}&interval=1d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
    j = json.loads(urllib.request.urlopen(req, timeout=30).read().decode("utf-8"))
    res = j["chart"]["result"][0]
    ts = res.get("timestamp") or []
    cl = res["indicators"]["quote"][0]["close"]
    out = []
    for t, c in zip(ts, cl):
        if c is None or c <= 0:
            continue
        out.append((dt.datetime.fromtimestamp(t, tz=dt.timezone.utc).strftime("%Y-%m-%d"), float(c)))
    return out

series = {}
src_note = {}
for key, sid in (("US02Y", "DGS2"), ("US10Y", "DGS10"), ("BAMLH0A0HYM2", "BAMLH0A0HYM2"), ("VIX", "VIXCLS"), ("ICSA", "ICSA")):
    try:
        s = fred(sid)
        series[key] = s
        src_note[key] = f"FRED {sid}"
    except Exception as e:
        print("FRED fail", sid, e)
for sym in ("HYG", "IEF", "SMH", "SPY", "PANW", "FTNT"):
    try:
        series[sym] = yf_close(sym)
        src_note[sym] = f"Yahoo {sym} 종가"
    except Exception as e:
        print("YF fail", sym, e)
if series.get("HYG") and series.get("IEF"):
    ief = dict(series["IEF"])
    series["HYG/IEF"] = [(d, round(v / ief[d], 5)) for d, v in series["HYG"] if d in ief]
    src_note["HYG/IEF"] = "Yahoo HYG÷IEF 종가 비율(배당 미조정)"
for k, v in series.items():
    v = [(d, x) for d, x in v if d <= ASOF]
    series[k] = v
    print(k, len(v), v[0][0] if v else None, v[-1] if v else None)

ICSA_K = 1000.0  # 조건 문턱은 천 건 단위(240 = 24만 건)

def cond_list(q):
    out = []
    for pb in q["playbooks"]:
        for blk in ("kill_switch", "activation_trigger", "milestones"):
            for kind in ("price", "auto"):
                for c in ((pb.get(blk) or {}).get(kind) or []):
                    out.append((pb["id"], blk, kind, c))
    return out

q = json.load(open(os.path.join(root, "data", "quarterly", "2027-Q1.json"), encoding="utf-8"))
conds = cond_list(q)

def window(s, start):
    return [(d, v) for d, v in s if d >= start]

def stats_for(c):
    tgt, lvl, dirn = c["target"], float(c["level"]), c["direction"]
    s = series.get(tgt)
    if not s:
        return {"available": False}
    scale = ICSA_K if tgt == "ICSA" else 1.0
    s10 = window(s, START10)
    vals = sorted(v for _, v in s10)
    L = lvl * scale
    pct_below = round(100.0 * bisect.bisect_left(vals, L) / len(vals), 1)
    beyond = sum(1 for v in vals if (v >= L if dirn == "above" else v <= L))
    yearly = {}
    for d, v in s10:
        y = d[:4]
        lo, hi = yearly.get(y, ((d, v), (d, v)))
        yearly[y] = (lo if lo[1] <= v else (d, v), hi if hi[1] >= v else (d, v))
    s1 = window(s, "2025-12-11")
    hi1 = max(s1, key=lambda x: x[1]) if s1 else None
    lo1 = min(s1, key=lambda x: x[1]) if s1 else None
    def fmt(x):
        return round(x / scale, 4)
    return {
        "available": True,
        "source": src_note.get(tgt),
        "obs_10y": len(vals), "from": s10[0][0], "to": s10[-1][0],
        "asof_value": fmt(s[-1][1]), "asof_date": s[-1][0],
        "level_percentile_10y": pct_below,
        "share_beyond_level_10y_pct": round(100.0 * beyond / len(vals), 1),
        "median_10y": fmt(statistics.median(vals)),
        "p10_p90_10y": [fmt(vals[int(0.1 * (len(vals) - 1))]), fmt(vals[int(0.9 * (len(vals) - 1))])],
        "p05_p95_10y": [fmt(vals[int(0.05 * (len(vals) - 1))]), fmt(vals[int(0.95 * (len(vals) - 1))])],
        "yearly_low_high": {y: {"low": [lo[0], fmt(lo[1])], "high": [hi[0], fmt(hi[1])]} for y, (lo, hi) in sorted(yearly.items())},
        "high_1y": [hi1[0], fmt(hi1[1])] if hi1 else None,
        "low_1y": [lo1[0], fmt(lo1[1])] if lo1 else None,
        "unit_note": "ICSA는 천 건 단위" if tgt == "ICSA" else "",
    }

rows = []
for pid, blk, kind, c in conds:
    same = [f"{p2}.{b2}.{c2['id']}({c2['direction']} {c2['level']}, {c2['days']}일)" for p2, b2, k2, c2 in conds
            if c2 is not c and c2["target"] == c["target"] and abs(float(c2["level"]) - float(c["level"])) < 1e-9]
    same_target = [f"{c2['id']}({c2['direction']} {c2['level']})" for p2, b2, k2, c2 in conds if c2 is not c and c2["target"] == c["target"]]
    rows.append({
        "id": c["id"], "playbook": pid, "block": blk, "kind": kind,
        "target": c["target"], "level": c["level"], "direction": c["direction"], "days": c["days"],
        "existing_level_reason": c.get("level_reason") or "",
        "same_level_elsewhere": same, "same_target_conditions": same_target,
        "materials": stats_for(c),
    })

# SMH 20거래일 SPY 대비 초과수익 · 지난 3년 분포
semi = {}
if series.get("SMH") and series.get("SPY"):
    spy = dict(series["SPY"])
    smh = [(d, v) for d, v in series["SMH"] if d in spy]
    ex = []
    for i in range(20, len(smh)):
        d0, a0 = smh[i - 20]
        d1, a1 = smh[i]
        ex.append((d1, ((a1 / a0) - (spy[d1] / spy[d0])) * 100.0))
    ex3 = [(d, x) for d, x in ex if d >= "2023-12-11"]
    xs = sorted(x for _, x in ex3)
    p80 = xs[int(0.8 * (len(xs) - 1))]
    semi = {"definition": "SMH 20거래일 수익률 − SPY 20거래일 수익률(%p), Yahoo 종가", "window": [ex3[0][0], ex3[-1][0]], "n": len(xs),
            "p80_top20_boundary_pp": round(p80, 2), "asof_value_pp": round(ex[-1][1], 2),
            "median_pp": round(statistics.median(xs), 2)}
    print("SEMI", semi)

json.dump({"asof": ASOF, "sources": src_note, "conditions": rows, "semi_lead_20d": semi}, open(out_p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("saved", out_p, len(rows))
