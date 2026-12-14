"""drivers.py 단위 시험 (동인 지도 v1.1 · 지시서 5-5 + 보완 dongin_map_v1_addendum_20261214.md 2장)
- 꺾임(분기 켜기 조건)·흔들림('보통 한 달 움직임' 거리·변화 · '모두' 조건은 모든 지표가 같이 · 3차 결정 2장) 경계값 · 3장 세 판독 · 4장 보이기 조건 1·3·4와 '아무 일 없는 날'
- 꺾임 문턱은 실제 분기 파일(2027-Q1.json v2.1), 보통 한 달 움직임은 2027-Q1_drivers.json(typical_month.json 계산값)에서 읽는다
  python scripts/test_drivers.py
"""
import copy
import datetime as dt
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import drivers as dv  # noqa: E402

ROOT = os.path.dirname(HERE)
Q = json.load(open(os.path.join(ROOT, "data", "quarterly", "2027-Q1.json"), encoding="utf-8"))
D = json.load(open(os.path.join(ROOT, "data", "quarterly", "2027-Q1_drivers.json"), encoding="utf-8"))
MD = "2026-12-11"
FAILS = []


def ok(cond, msg):
    print(("  PASS " if cond else "  FAIL ") + msg)
    if not cond:
        FAILS.append(msg)


def bdays(n, end=MD):
    out, d = [], dt.date.fromisoformat(end)
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d -= dt.timedelta(days=1)
    return out[::-1]


DAYS = bdays(80)


def bars(vals, vol=None):
    vals = list(vals)
    pad = [vals[0]] * (len(DAYS) - len(vals)) + vals
    out = []
    for i, (d, c) in enumerate(zip(DAYS, pad)):
        v = (vol[i - (len(DAYS) - len(vol))] if vol and i >= len(DAYS) - len(vol) else 1_000_000)
        out.append({"time": d, "open": c, "high": c * 1.01, "low": c * 0.99, "close": c, "volume": v})
    return out


def fred(vals, days=None):
    days = days or DAYS[:-1]  # FRED는 하루 늦음
    pad = [vals[0]] * (len(days) - len(vals)) + list(vals)
    return [{"t": d, "v": v} for d, v in zip(days, pad)]


def weekly_days(n):
    out, d = [], dt.date.fromisoformat("2026-12-05")
    for _ in range(n):
        out.append(d.isoformat())
        d -= dt.timedelta(days=7)
    return out[::-1]


def base_env():
    pm = {"HYG/IEF": bars([0.84]), "VIX": bars([18.0]), "US02Y": bars([4.70]), "US10Y": bars([4.85]), "SPY": bars([600.0]),
          "IGV": bars([100.0]), "XLY": bars([200.0])}
    for t in ("PANW", "FTNT", "ABNB", "CRWD", "OKTA"):
        pm[t] = bars([100.0])
    fm = {"BAMLH0A0HYM2": fred([3.60]), "ICSA": fred([195.0], weekly_days(26))}
    return pm, fm


def status(pm, fm, prev=None, state=None):
    return dv.leg_status(D, Q, pm, fm, MD, prev_status=prev, state=state)


# ------------------------------------------------------------------ 0) 분기 파일 값과 연결 · 숫자마다 근거
print("[0] 꺾임은 분기 파일 v2.1 켜기 조건 · 흔들림은 '보통 한 달 움직임' · 숫자마다 reason_kind")
ok(dv._find_cond(Q, "STRESS_T_A2")["level"] == 0.795, "신용 꺾임 = STRESS_T_A2 0.795(분기 파일)")
ok("hold_band" not in json.dumps(D["status_rules"]["RATES"]), "돈값 다리 위쪽 경계 없음(보완 2장)")
ok(not any(r.get("wobble") for r in D["status_rules"].values() if isinstance(r, dict)), "다리별 흔들림 숫자(0.82·4.25%·+40bp·4.3~4.45%·22만 건) 없음")
ok("near_break_fraction" not in D["show_rules"], "1/3 거리 없음")
TMJ = json.load(open(os.path.join(ROOT, "docs", "reports", "dongin_20261214", "typical_month.json"), encoding="utf-8"))["typical_month"]
TM = D["wobble_rule"]["typical_month"]
ok(all(TM[k]["value"] == TMJ[k]["value"] and TM[k]["reason_kind"] == "history" for k in TMJ) and len(TM) == len(TMJ),
   "보통 한 달 움직임 값 = qa_typical_month.py 계산값 그대로(history)")


def bare_numbers(node, path=""):
    """reason_kind 없이 놓인 숫자 찾기(날짜·관측 수 n·step_obs·value_bp 같은 설명 칸은 근거 있는 칸 안에 있으면 통과)."""
    bad = []
    if isinstance(node, dict):
        if "reason_kind" in node:
            return bad
        for k, v in node.items():
            bad += bare_numbers(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            bad += bare_numbers(v, f"{path}[{i}]")
    elif isinstance(node, (int, float)) and not isinstance(node, bool):
        bad.append(path)
    return bad


bn = bare_numbers({k: D[k] for k in ("wobble_rule", "pullback_rules", "show_rules", "status_rules")})
ok(not bn, f"동인 지도 숫자마다 reason_kind와 근거 {bn[:5]}")
ok(all(ev.get("reason_kind") and (ev.get("source") or ev.get("note")) for l in D["legs"] for ev in l.get("events") or []), "일정 날짜마다 근거(출처)")


def tmv(key):
    return TM[key]["value"]


# ------------------------------------------------------------------ 1) 경계값 (보통 한 달 움직임 = typical_month.json)
print(f"[1] 경계값 · 신용 (HYG/IEF {tmv('HYG/IEF|below')}% · 가산금리 {tmv('BAMLH0A0HYM2|above')}%p · VIX {tmv('VIX|above')}%)")
pm, fm = base_env()
ok(status(pm, fm)["CREDIT"]["status"] == "hold", "평온(0.84 · 3.60% · VIX 18 · 변화 없음) → 버팀")
th = 0.795 / (1 - tmv("HYG/IEF|below") / 100.0)
pm2 = copy.deepcopy(pm); pm2["HYG/IEF"] = bars([round(th - 0.0003, 4)])
r = status(pm2, fm)["CREDIT"]
ok(r["status"] == "wobble" and any(x.get("near") for x in r["distance_to_break"]), f"HYG/IEF {round(th - 0.0003, 4)}: 꺾임 0.795까지 한 달 움직임 안 → 흔들림")
pm2["HYG/IEF"] = bars([round(th + 0.0003, 4)])
ok(status(pm2, fm)["CREDIT"]["status"] == "hold", f"HYG/IEF {round(th + 0.0003, 4)}: 한 달 움직임 밖 → 버팀")
m = tmv("HYG/IEF|below") / 100.0
pm3 = copy.deepcopy(pm); pm3["HYG/IEF"] = bars([0.85] * 59 + [0.85 * (1 - m - 0.0001)])
r = status(pm3, fm)["CREDIT"]
ok(r["status"] == "wobble" and any(x.get("moved") for x in r["distance_to_break"]), "HYG/IEF 20거래일 하락이 한 달 움직임보다 큼 → 흔들림")
pm3["HYG/IEF"] = bars([0.85] * 59 + [0.85 * (1 - m + 0.0001)])
ok(status(pm3, fm)["CREDIT"]["status"] == "hold", "HYG/IEF 20거래일 하락이 한 달 움직임보다 작음 → 버팀")
mo = tmv("BAMLH0A0HYM2|above")
fm3 = copy.deepcopy(fm); fm3["BAMLH0A0HYM2"] = fred([3.40] * 50 + [round(3.40 + mo + 0.01, 2)])
ok(status(pm, fm3)["CREDIT"]["status"] == "wobble", f"가산금리 20관측 +{round((mo + 0.01) * 100)}bp → 흔들림")
fm3["BAMLH0A0HYM2"] = fred([3.40] * 50 + [round(3.40 + mo - 0.01, 2)])
ok(status(pm, fm3)["CREDIT"]["status"] == "hold", f"가산금리 20관측 +{round((mo - 0.01) * 100)}bp → 버팀")
fm3["BAMLH0A0HYM2"] = fred([round(4.75 - mo + 0.01, 2)])
ok(status(pm, fm3)["CREDIT"]["status"] == "wobble", f"가산금리 {round(4.75 - mo + 0.01, 2)}%: 꺾임 4.75%까지 한 달 움직임 안 → 흔들림")
fm3["BAMLH0A0HYM2"] = fred([round(4.75 - mo - 0.01, 2)])
ok(status(pm, fm3)["CREDIT"]["status"] == "hold", f"가산금리 {round(4.75 - mo - 0.01, 2)}% → 버팀")
mv = tmv("VIX|above") / 100.0
pm5 = copy.deepcopy(pm); pm5["VIX"] = bars([18.0] * 59 + [18.0 * (1 + mv + 0.002)])
ok(status(pm5, fm)["CREDIT"]["status"] == "wobble", "VIX 20거래일 상승이 한 달 움직임보다 큼 → 흔들림")
pm5["VIX"] = bars([18.0] * 59 + [18.0 * (1 + mv - 0.002)])
ok(status(pm5, fm)["CREDIT"]["status"] == "hold", "VIX 20거래일 상승이 한 달 움직임보다 작음 → 버팀")
pm4 = copy.deepcopy(pm); pm4["HYG/IEF"] = bars([0.80] * 70 + [0.79] * 5)
ok(status(pm4, fm)["CREDIT"]["status"] == "break", "HYG/IEF 0.795 아래 5거래일 → 꺾임")
pm4["HYG/IEF"] = bars([0.80] * 70 + [0.79] * 4)
ok(status(pm4, fm)["CREDIT"]["status"] == "wobble", "HYG/IEF 0.795 아래 4거래일 → 흔들림(아직 꺾임 아님)")
fm4 = copy.deepcopy(fm); fm4["BAMLH0A0HYM2"] = fred([4.6] * 60 + [4.76] * 3)
ok(status(pm, fm4)["CREDIT"]["status"] == "break", "가산금리 4.75% 위 3관측 → 꺾임")
pm5 = copy.deepcopy(pm); pm5["VIX"] = bars([20.0] * 70 + [36.0] * 2)
ok(status(pm5, fm)["CREDIT"]["status"] == "break", "VIX 35 위 2거래일 → 꺾임")

print(f"[1] 경계값 · 돈값 (꺾임 '모두' · 2년물 {tmv('US02Y|below')}%p · 가산금리 {tmv('BAMLH0A0HYM2|below')}%p · 위쪽 경계 없음)")
m2 = tmv("US02Y|below")
mob = tmv("BAMLH0A0HYM2|below")
pm6 = copy.deepcopy(pm); pm6["US02Y"] = bars([round(4.30 + m2 - 0.01, 2)])
ok(status(pm6, fm)["RATES"]["status"] == "hold", f"2년물 {round(4.30 + m2 - 0.01, 2)}%만 한 달 움직임 안(가산금리는 멀리) → 버팀(모두 조건)")
fm6 = copy.deepcopy(fm); fm6["BAMLH0A0HYM2"] = fred([round(3.30 + mob - 0.01, 2)])
r = status(pm6, fm6)["RATES"]
ok(r["status"] == "wobble" and any("모두" in x for x in r["reasons"]), f"2년물·가산금리 둘 다 한 달 움직임 안 → 흔들림")
pm6["US02Y"] = bars([round(4.30 + m2 + 0.01, 2)])
ok(status(pm6, fm6)["RATES"]["status"] == "hold", f"2년물 {round(4.30 + m2 + 0.01, 2)}%(밖) · 가산금리 안 → 버팀")
pm6["US02Y"] = bars([4.70] * 59 + [round(4.70 - m2 - 0.01, 2)])
ok(status(pm6, fm)["RATES"]["status"] == "hold", f"2년물만 20거래일 -{round((m2 + 0.01) * 100)}bp → 버팀(모두 조건)")
fm6b = copy.deepcopy(fm); fm6b["BAMLH0A0HYM2"] = fred([3.60] * 50 + [round(3.60 - mob - 0.01, 2)])
ok(status(pm6, fm6b)["RATES"]["status"] == "wobble", "2년물·가산금리 둘 다 20거래일 동안 한 달 움직임보다 많이 내림 → 흔들림")
pm6["US02Y"] = bars([4.70] * 59 + [round(4.70 - m2 + 0.01, 2)])
ok(status(pm6, fm6b)["RATES"]["status"] == "hold", "가산금리만 많이 내림 → 버팀")
pm6["US02Y"] = bars([4.6] * 70 + [4.95] * 10)
r = status(pm6, fm)["RATES"]
ok(r["status"] == "hold" and not r["reasons"] and r["condition_events"] and r["condition_events"][0]["level"] == 4.92,
   "2년물 4.95%(올해 최고 자리 4.92 위) → 버팀 유지 · 사건으로만 기록")
pm7 = copy.deepcopy(pm); pm7["US02Y"] = bars([4.6] * 70 + [4.29] * 5)
ok(status(pm7, fm)["RATES"]["status"] == "hold", "2년물 4.30 아래 5거래일이지만 가산금리 3.3에서 멀리 → 버팀(꺾임·흔들림 모두 둘 다)")
fm7 = copy.deepcopy(fm); fm7["BAMLH0A0HYM2"] = fred([3.5] * 60 + [3.29] * 5)
ok(status(pm7, fm7)["RATES"]["status"] == "break", "2년물 4.30 아래 + 가산금리 3.3 아래(각 5) → 꺾임")
r = status(pm7, fm)["RATES"]
ok(r["break_combine"] == "모두" and r["break_distance_months"] == max(x["distance_months"] for x in r["distance_to_break"]),
   f"'모두' 다리의 꺾임까지 거리 = 가장 먼 지표({r['break_distance_months']})")
rc = status(pm, fm)["CREDIT"]
ok(rc["break_combine"] == "하나라도" and rc["break_distance_months"] == min(x["distance_months"] for x in rc["distance_to_break"]),
   f"'하나라도' 다리의 꺾임까지 거리 = 가장 가까운 지표({rc['break_distance_months']})")

print(f"[1] 경계값 · ABNB (꺾임 '모두' · 실업수당 4주 {tmv('ICSA|above')}% · 10년물 {tmv('US10Y|below')}%p)")
mi = tmv("ICSA|above") / 100.0
m10 = tmv("US10Y|below")
fm8 = copy.deepcopy(fm); fm8["ICSA"] = fred([200.0] * 25 + [round(200 * (1 + mi) + 0.5, 1)], weekly_days(26))
ok(status(pm, fm8)["ABNB"]["status"] == "hold", "실업수당만 4주 한 달 움직임보다 많이 오름 → 버팀(모두 조건)")
pm9 = copy.deepcopy(pm); pm9["US10Y"] = bars([4.85] * 59 + [round(4.85 - m10 - 0.01, 2)])
ok(status(pm9, fm)["ABNB"]["status"] == "hold", "10년물만 20거래일 하락이 한 달 움직임보다 큼 → 버팀(12/11 모양)")
r = status(pm9, fm8)["ABNB"]
ok(r["status"] == "wobble", "실업수당 4주 상승 + 10년물 20거래일 하락 둘 다 한 달 움직임 넘음 → 흔들림")
fm8["ICSA"] = fred([200.0] * 25 + [round(200 * (1 + mi) - 0.5, 1)], weekly_days(26))
ok(status(pm9, fm8)["ABNB"]["status"] == "hold", "실업수당 상승이 한 달 움직임에 못 미침 → 버팀")
thi = 240 / (1 + mi)
fm8["ICSA"] = fred([round(thi + 0.5, 1)], weekly_days(26))
pm10 = copy.deepcopy(pm); pm10["US10Y"] = bars([round(4.5 + m10 - 0.01, 2)])
ok(status(pm10, fm8)["ABNB"]["status"] == "wobble", "실업수당·10년물 둘 다 꺾임 문턱까지 한 달 움직임 안 → 흔들림")
ok(status(pm, fm8)["ABNB"]["status"] == "hold", "실업수당만 문턱 가까이 → 버팀")
fm8["ICSA"] = fred([200.0] * 23 + [241.0, 241.0, 241.0], weekly_days(26))
pm8 = copy.deepcopy(pm); pm8["US10Y"] = bars([4.6] * 70 + [4.49] * 5)
ok(status(pm8, fm8)["ABNB"]["status"] == "break", "실업수당 24만 위 3주 + 10년물 4.5 아래 5 → 꺾임")
ok(status(pm, fm8)["ABNB"]["status"] == "hold", "실업수당 24만 위 3주만(10년물 멀리) → 버팀(모두 조건)")

print("[1] 가장 약한 다리 (상태 → 꺾임까지 거리)")
ok(dv.weakest_key({"status": "wobble", "break_distance_months": 4.0}) < dv.weakest_key({"status": "hold", "break_distance_months": 1.0}), "흔들림이 버팀보다 약함")
ok(dv.weakest_key({"status": "hold", "break_distance_months": 2.4}) < dv.weakest_key({"status": "hold", "break_distance_months": 2.6}), "같은 상태면 거리가 짧은 쪽")
ok(dv.weakest_key({"status": "hold", "break_distance_months": 9.0}) < dv.weakest_key({"status": "hold", "break_distance_months": None}), "거리 없는 다리(소식만)는 뒤")
ws2 = dv.weekly_summary({"entries": [{"market_date": "2026-12-10", "status": {"CREDIT": "hold", "RATES": "hold"},
                                       "break_distance_months": {"CREDIT": 2.6, "RATES": 2.4}}]}, MD)
ok(ws2["weakest_leg"] == "RATES", "주간 요약도 같은 순서(같은 버팀이면 거리 2.4 < 2.6)")

print("[1] 소식 칸(이틀 연속·주간 확인)")
flag = {"leg": "CONTRACTS", "kind": "wobble", "topic": "FTNT 가이던스 하향", "source_url": "https://example.com/ir"}
st1 = {"entries": [{"market_date": "2026-12-10", "news_flags": [flag]}]}
ok(status(pm, fm, state=st1)["CONTRACTS"]["status"] == "hold", "소식 하루 → 상태 그대로(버팀)")
st2 = {"entries": [{"market_date": "2026-12-09", "news_flags": [flag]}, {"market_date": "2026-12-10", "news_flags": [flag]}]}
ok(status(pm, fm, state=st2)["CONTRACTS"]["status"] == "wobble", "소식 이틀 연속 → 흔들림")
st3 = {"entries": [{"market_date": "2026-12-10", "news_flags": [dict(flag, weekly_confirmed=True)]}]}
ok(status(pm, fm, state=st3)["CONTRACTS"]["status"] == "wobble", "주간 확인 소식 → 흔들림")
bflag = {"leg": "CREDIT", "kind": "break", "topic": "AI 인프라 회사 하이일드 강등", "source_url": "https://example.com/rating"}
st4 = {"entries": [{"market_date": "2026-12-09", "news_flags": [bflag]}, {"market_date": "2026-12-10", "news_flags": [bflag]}]}
ok(status(pm, fm, state=st4)["CREDIT"]["status"] == "break", "신용 꺾임 소식(하이일드 강등) 이틀 연속 → 꺾임")

# ------------------------------------------------------------------ 2) 3장 판독
print("[2] 3장 판독")
pm, fm = base_env()
pm["SPY"] = bars([600.0] * 75 + [600.0 * 0.99] * 5)            # SPY 5일 -1%
pm["IGV"] = bars([100.0] * 75 + [96.0] * 5)                    # 업종 5일 -4%
pm["PANW"] = bars([70.0] * 60 + [100.0] * 15 + [94.0] * 5)      # 20일 +34%, 5일 -6%(업종의 1.5배)
pm["CRWD"] = bars([100.0] * 75 + [86.0] * 5)                   # 5일 -14%(업종의 3.5배)
pm["OKTA"] = bars([100.0] * 75 + [99.0] * 5)                   # 판독 대상 아님
lr = status(pm, fm)
pb = {p["ticker"]: p for p in dv.pullback_reading(D, pm, MD, leg_res=lr)}
ok(pb.get("PANW", {}).get("classification") == "live_pullback", f"PANW → live_pullback ({pb.get('PANW', {}).get('sector_ratio')}배)")
ok(pb.get("CRWD", {}).get("classification") == "suspect_stock", f"CRWD → suspect_stock ({pb.get('CRWD', {}).get('sector_ratio')}배)")
ok("OKTA" not in pb, "OKTA(-1%) → 판독 대상 아님")
pm2 = copy.deepcopy(pm); pm2["IGV"] = bars([100.0] * 80); pm2["PANW"] = bars([100.0] * 75 + [94.0] * 5)
pb2 = {p["ticker"]: p for p in dv.pullback_reading(D, pm2, MD, leg_res=lr)}
ok(pb2.get("PANW", {}).get("classification") == "none", "업종은 그대로·과열 없음·거래량 평범 → none(숫자로 설명 안 됨)")
lr_b = copy.deepcopy(lr); lr_b["CREDIT"]["status"] = "break"
pb3 = {p["ticker"]: p for p in dv.pullback_reading(D, pm, MD, leg_res=lr_b)}
ok(pb3["PANW"]["classification"] == "none" and "신용" in pb3["PANW"]["why"], "신용 꺾인 날 → 눌림이라 부르지 않음(none)")
vol = [1_000_000] * 79 + [3_000_000]
pm4 = copy.deepcopy(pm2); pm4["PANW"] = bars([100.0] * 75 + [94.0] * 5, vol=vol)
pm4["PANW"][-1].update({"low": 90.0, "high": 95.0, "close": 94.0})
pb4 = {p["ticker"]: p for p in dv.pullback_reading(D, pm4, MD, leg_res=lr)}
ok(pb4["PANW"]["classification"] == "live_pullback" and pb4["PANW"]["panic_fingerprint"], "거래량 3배·장중 저점에서 80% 회복 → live_pullback(공포 매도 지문)")

# ------------------------------------------------------------------ 3) 4장 보이기 (보완 2장: 조건 2는 조건 1에 흡수)
print("[3] 4장 보이기 조건(1·3·4)")
pm, fm = base_env()
lr = status(pm, fm)
ok(dv.show_today(D, lr, [], []) == [], "아무 일 없는 날 → 후보 0개(칸 자체가 없음)")
lr1 = status(pm, fm, prev={"CREDIT": "wobble", "CONTRACTS": "hold", "RATES": "hold", "ABNB": "hold"})
c1 = dv.show_today(D, lr1, [], [])
ok(len(c1) == 1 and c1[0]["leg"] == "CREDIT" and 1 in c1[0]["conds"], "조건 1: 신용 흔들림 → 버팀으로 바뀐 날")
m = TM["HYG/IEF|below"]["value"] / 100.0
pm2 = copy.deepcopy(pm); pm2["HYG/IEF"] = bars([0.85] * 79 + [0.85 * (1 - m - 0.001)])
out2 = dv.compute_drivers_today(D, Q, pm2, fm, MD, spy_r5=0.0, state={"entries": []})
c2 = out2["candidates"]
ok(len(c2) == 1 and c2[0]["leg"] == "CREDIT" and c2[0]["conds"] == [1] and out2["status"]["CREDIT"]["prev_status"] == "hold"
   and "계산" in (out2["status"]["CREDIT"]["prev_source"] or ""),
   "흔들림에 처음 들어온 날 = 조건 1(이력 없으면 직전 거래일을 같은 규칙으로 계산)")
st_prev = {"entries": [{"market_date": "2026-12-10", "status": {"CREDIT": "wobble", "CONTRACTS": "hold", "RATES": "hold", "ABNB": "hold"}}]}
out2b = dv.compute_drivers_today(D, Q, pm2, fm, MD, spy_r5=0.0, state=st_prev)
ok(out2b["candidates"] == [] and out2b["status"]["CREDIT"]["prev_source"] == "이력", "이력에 전날 흔들림이 있으면 그대로 → 후보 없음")
ok(all(c.get("conds") != [2] for c in c1 + c2), "조건 2(흔들림 첫 진입·1/3 거리) 없음")
pm3 = copy.deepcopy(pm); pm3["SPY"] = bars([600.0] * 75 + [594.0] * 5); pm3["IGV"] = bars([100.0] * 75 + [96.0] * 5)
pm3["PANW"] = bars([70.0] * 60 + [100.0] * 15 + [94.0] * 5)
lr3 = status(pm3, fm)
c3 = dv.show_today(D, lr3, dv.pullback_reading(D, pm3, MD, leg_res=lr3), [])
ok(len(c3) == 1 and c3[0]["kind"] == "pullback" and c3[0]["conds"] == [3], "조건 3: 바구니 종목 5일 -6%·지수보다 5%p 더 빠진 날")
evs = dv.events_today(D, "2027-01-27")
c4 = dv.show_today(D, lr, [], evs)
ok(len(c4) == 1 and c4[0]["conds"] == [4] and c4[0]["leg"] == "RATES", "조건 4: 1월 FOMC 결정일(2027-01-27, 연준 일정)")
ok(dv.events_today(D, "2027-02-08") == [], "날짜가 확정 안 된 실적(FTNT 창 2/4~2/10)은 조건 4를 켜지 않음")
many = dv.show_today(D, lr1, dv.pullback_reading(D, pm3, MD, leg_res=lr3), evs)
ok(len(many) == 2 and [s["conds"][0] for s in many] == [1, 3], "하루 최대 2개 · 조건 번호 순서")

# ------------------------------------------------------------------ 4) 독립 판단 원칙
print("[4] 독립 판단 원칙")
pm, fm = base_env()
out = dv.compute_drivers_today(D, Q, pm, fm, MD, spy_r5=0.0, state={"entries": []})
txt = json.dumps(out, ensure_ascii=False)
bad = [w for w in ("STRESS", "PIVOT", "SLOWDOWN", "BASE_", "playbook", "probab", "확률", "갈래") if w in txt]
ok(not bad, f"drivers_today에 분기 갈래 이름·확률 없음 {bad}")
jv = json.dumps(dv.judge_view(D), ensure_ascii=False)
bad2 = [w for w in ("STRESS", "PIVOT", "SLOWDOWN", "playbook", "확률") if w in jv]
ok(not bad2, f"판정관용 동인 지도에 갈래 이름 없음 {bad2}")

# ------------------------------------------------------------------ 5) 상태 이력
print("[5] 상태 이력")
st = {"entries": []}
ok(dv.ingest_judge_flags(st, {"asof": "2026-12-10", "leg_news_flags": [flag, {"leg": "X", "kind": "bad"}]}) and len(st["entries"][0]["news_flags"]) == 1, "판정관 소식 기록(형식 틀린 항목은 버림)")
dv.ingest_judge_flags(st, {"asof": "2026-12-10", "leg_news_flags": [dict(flag, weekly_confirmed=True), dict(flag, topic="미확인")]}, source="weekly")
e10 = st["entries"][0]
ok(len(e10["flags_daily"]) == 1 and len(e10["flags_weekly"]) == 1 and len(e10["news_flags"]) == 2 and not e10["flags_daily"][0].get("weekly_confirmed"),
   "주간 판정관 소식은 따로 보관(확인된 것만) · 데일리와 합쳐 읽음 · 데일리는 주간 확인 표시를 못 씀")
dv.record_state(st, "2027-Q1", MD, out["status"])
ok(dv.prev_status_from(st, "2026-12-14") == {k: v["status"] for k, v in out["status"].items()}, "다음 날 전날 상태를 읽음")
ok(dv.prev_status_from(st, MD) == {}, "같은 날 기록은 '전날'로 읽지 않음")
ws = dv.weekly_summary({"entries": [{"market_date": "2026-12-04", "status": {"CREDIT": "hold"}}, {"market_date": "2026-12-10", "status": {"CREDIT": "wobble"}}]}, MD)
ok(ws["changes"] == [{"date": "2026-12-10", "leg": "CREDIT", "from": "hold", "to": "wobble"}] and ws["weakest_leg"] == "CREDIT", "주간 요약: 한 주 상태 변화·가장 약한 다리")

print("[6] 검사(check_report · 경고만)")
import check_report as cr  # noqa: E402
facts_q = {"drivers_today": {"candidates": [], "status": out["status"]}}
facts_c = {"drivers_today": {"candidates": [{"id": "LEG_CREDIT"}, {"id": "PULLBACK_CONTRACTS"}], "status": out["status"]}}
head = {"type": "regime_brief"}
h2 = {"type": "heading", "kicker": "02", "title": "x"}
good = {"type": "paragraph", "driver_ref": "LEG_CREDIT", "text": "신용 판독기가 한 달 내내 조금씩 밀렸어요. 경계선까지 4.2% 남았어요."}
kinds = lambda ws: sorted({w["kind"] for w in ws})
ok(kinds(cr.check_drivers({"story_blocks": [head, good, h2]}, facts_q)) == ["driver_noise"], "driver_noise: 후보 없는 날 동인 문단")
ok(cr.check_drivers({"story_blocks": [head, good, h2]}, facts_c) == [], "후보 있는 날 01장 안의 바른 문단 → 경고 0")
bad1 = dict(good, text="◐ 신용 다리가 흔들려요. 1.1 2.2 3.3 4.4 5.5")
ok(kinds(cr.check_drivers({"story_blocks": [head, bad1, h2]}, facts_c)) == ["driver_listing"], "driver_listing: 기호로 시작·숫자 5개")
okn = dict(good, text="에어비앤비가 오른 날이에요. 11월 중순 이후 최근 20거래일 동안 10년물 금리가 22bp 내려왔어요. 보통 한 달 폭의 1.38배예요.")
ok(cr.check_drivers({"story_blocks": [head, okn, h2]}, facts_c) == [], "이름·기간 속 숫자(10년물·20거래일·11월)는 세지 않음")
bad2 = {"type": "paragraph", "driver_ref": "PULLBACK_CONTRACTS", "text": "보안주가 이번 주 크게 빠진 건 결이 달라요."}
ok(kinds(cr.check_drivers({"story_blocks": [head, bad2, h2]}, facts_c)) == ["pullback_no_falsifier"], "pullback_no_falsifier: 하락 판독 문단에 틀렸다고 볼 조건 없음")
ok(kinds(cr.check_drivers({"story_blocks": [head, h2, good]}, facts_c)) == ["driver_place"], "driver_place: 02장 뒤에 놓임")
mb = cr.check_weekly_moved_by_leg({"current_probabilities": {"BASE": 37, "STRESS": 21}}, {"probabilities": {"BASE": 35, "STRESS": 23}})
ok(mb and mb["kind"] == "moved_by_leg_missing", "moved_by_leg_missing: 확률을 옮겼는데 다리 없음")
ok(cr.check_weekly_moved_by_leg({"current_probabilities": {"BASE": 37}}, {"probabilities": {"BASE": 35}, "moved_by_leg": {"leg": "CREDIT", "why": "x"}}) is None, "다리가 있으면 경고 없음")

print()
if FAILS:
    print(f"TEST_DRIVERS FAILED ({len(FAILS)}건)")
    sys.exit(1)
print("TEST_DRIVERS ALL PASSED")
