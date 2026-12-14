"""drivers.py 단위 시험 (동인 지도 v1 · 지시서 5-5)
- 2장 경계값마다 하나 · 3장 세 판독마다 하나 · 4장 보이기 조건 네 가지와 '아무 일 없는 날'
- 문턱은 실제 분기 파일(data/quarterly/2027-Q1.json v2.1)에서 읽는다: 신용 꺾임 0.795(2차 결정 A) · 돈값 버팀 위쪽 4.92(2차 결정 B)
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


# ------------------------------------------------------------------ 0) 분기 파일 값과 연결
print("[0] 문턱이 분기 파일 v2.1 값과 연결됨")
w1 = D["status_rules"]["CREDIT"]["wobble"][0]
ok(abs(dv.rule_value(w1, Q) - 0.795 * 1.025) < 1e-9, f"신용 흔들림 경계 = 0.795 × 1.025 = {dv.rule_value(w1, Q)}")
ok(D["status_rules"]["RATES"]["hold_band"]["hi"] == 4.92, "돈값 버팀 위쪽 4.92(2차 결정 B)")
ok(dv._find_cond(Q, "STRESS_T_A2")["level"] == 0.795, "신용 꺾임 = STRESS_T_A2 0.795(분기 파일)")

# ------------------------------------------------------------------ 1) 2장 경계값
print("[1] 2장 경계값 · 신용")
pm, fm = base_env()
ok(status(pm, fm)["CREDIT"]["status"] == "hold", "평온(0.84 · 3.60% · 변화 없음) → 버팀")
pm2 = copy.deepcopy(pm); pm2["HYG/IEF"] = bars([0.84] * 70 + [0.814875])
r = status(pm2, fm)["CREDIT"]
ok(r["status"] == "wobble" and "CR_W1" in r["measures"] and r["measures"]["CR_W1"]["in_zone"], "HYG/IEF 0.814875(경계 그대로) → 흔들림")
pm2["HYG/IEF"] = bars([0.82] * 70 + [0.8150])
ok(status(pm2, fm)["CREDIT"]["status"] == "hold", "HYG/IEF 0.8150(경계 바로 위, 20일 변화 작음) → 버팀")
fm2 = copy.deepcopy(fm); fm2["BAMLH0A0HYM2"] = fred([4.0] * 60 + [4.25])
ok(status(pm, fm2)["CREDIT"]["status"] == "wobble", "가산금리 4.25% → 흔들림")
fm2["BAMLH0A0HYM2"] = fred([4.0] * 60 + [4.24])
ok(status(pm, fm2)["CREDIT"]["status"] == "hold", "가산금리 4.24%(한 달 +24bp) → 버팀")
pm3 = copy.deepcopy(pm); pm3["HYG/IEF"] = bars([0.85] * 59 + [0.85 * 0.98])
ok(status(pm3, fm)["CREDIT"]["status"] == "wobble", "HYG/IEF 20거래일 -2.00% → 흔들림")
pm3["HYG/IEF"] = bars([0.85] * 59 + [0.85 * 0.9801])
ok(status(pm3, fm)["CREDIT"]["status"] == "hold", "HYG/IEF 20거래일 -1.99% → 버팀")
fm3 = copy.deepcopy(fm); fm3["BAMLH0A0HYM2"] = fred([3.40] * 50 + [3.80])
ok(status(pm, fm3)["CREDIT"]["status"] == "wobble", "가산금리 21관측 +40bp → 흔들림")
fm3["BAMLH0A0HYM2"] = fred([3.40] * 50 + [3.79])
ok(status(pm, fm3)["CREDIT"]["status"] == "hold", "가산금리 21관측 +39bp → 버팀")
pm4 = copy.deepcopy(pm); pm4["HYG/IEF"] = bars([0.80] * 70 + [0.79] * 5)
r = status(pm4, fm)["CREDIT"]
ok(r["status"] == "break", "HYG/IEF 0.795 아래 5거래일 → 꺾임")
pm4["HYG/IEF"] = bars([0.80] * 70 + [0.79] * 4)
ok(status(pm4, fm)["CREDIT"]["status"] == "wobble", "HYG/IEF 0.795 아래 4거래일 → 흔들림(아직 꺾임 아님)")
fm4 = copy.deepcopy(fm); fm4["BAMLH0A0HYM2"] = fred([4.6] * 60 + [4.76] * 3)
ok(status(pm, fm4)["CREDIT"]["status"] == "break", "가산금리 4.75% 위 3관측 → 꺾임")
pm5 = copy.deepcopy(pm); pm5["VIX"] = bars([20.0] * 70 + [36.0] * 2)
ok(status(pm5, fm)["CREDIT"]["status"] == "break", "VIX 35 위 2거래일 → 꺾임")

print("[1] 2장 경계값 · 돈값")
pm6 = copy.deepcopy(pm); pm6["US02Y"] = bars([4.6] * 70 + [4.45])
ok(status(pm6, fm)["RATES"]["status"] == "hold", "2년물 4.45% → 버팀")
pm6["US02Y"] = bars([4.6] * 70 + [4.44])
ok(status(pm6, fm)["RATES"]["status"] == "wobble", "2년물 4.44% → 흔들림")
pm6["US02Y"] = bars([4.6] * 70 + [4.95])
r = status(pm6, fm)["RATES"]
ok(r["status"] == "hold" and any("4.92" in x for x in r["reasons"]), "2년물 4.95%(버팀 위쪽 4.92 위) → 버팀 + 이유 한 줄")
pm7 = copy.deepcopy(pm); pm7["US02Y"] = bars([4.6] * 70 + [4.29] * 5)
ok(status(pm7, fm)["RATES"]["status"] == "wobble", "2년물 4.30 아래 5거래일이지만 가산금리 3.3 위 → 흔들림(꺾임은 둘 다)")
fm7 = copy.deepcopy(fm); fm7["BAMLH0A0HYM2"] = fred([3.5] * 60 + [3.29] * 5)
ok(status(pm7, fm7)["RATES"]["status"] == "break", "2년물 4.30 아래 + 가산금리 3.3 아래(각 5) → 꺾임")

print("[1] 2장 경계값 · ABNB")
fm8 = copy.deepcopy(fm); fm8["ICSA"] = fred([200.0] * 24 + [221.0, 221.0], weekly_days(26))
ok(status(pm, fm8)["ABNB"]["status"] == "wobble", "실업수당 22.1만 2주 연속 → 흔들림")
fm8["ICSA"] = fred([200.0] * 24 + [221.0, 219.0], weekly_days(26))
ok(status(pm, fm8)["ABNB"]["status"] == "hold", "실업수당 22.1만 → 21.9만(연속 끊김) → 버팀")
fm8["ICSA"] = fred([200.0] * 23 + [241.0, 241.0, 241.0], weekly_days(26))
pm8 = copy.deepcopy(pm); pm8["US10Y"] = bars([4.6] * 70 + [4.49] * 5)
ok(status(pm8, fm8)["ABNB"]["status"] == "break", "실업수당 24만 위 3주 + 10년물 4.5 아래 5 → 꺾임")
ok(status(pm, fm8)["ABNB"]["status"] == "wobble", "실업수당 24만 위 3주만(10년물 그대로) → 흔들림")

print("[1] 소식 칸(이틀 연속·주간 확인)")
flag = {"leg": "CONTRACTS", "kind": "wobble", "topic": "FTNT 가이던스 하향", "source_url": "https://example.com/ir"}
st1 = {"entries": [{"market_date": "2026-12-10", "news_flags": [flag]}]}
ok(status(pm, fm, state=st1)["CONTRACTS"]["status"] == "hold", "소식 하루 → 상태 그대로(버팀)")
st2 = {"entries": [{"market_date": "2026-12-09", "news_flags": [flag]}, {"market_date": "2026-12-10", "news_flags": [flag]}]}
ok(status(pm, fm, state=st2)["CONTRACTS"]["status"] == "wobble", "소식 이틀 연속 → 흔들림")
st3 = {"entries": [{"market_date": "2026-12-10", "news_flags": [dict(flag, weekly_confirmed=True)]}]}
ok(status(pm, fm, state=st3)["CONTRACTS"]["status"] == "wobble", "주간 확인 소식 → 흔들림")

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

# ------------------------------------------------------------------ 3) 4장 보이기
print("[3] 4장 보이기 조건")
pm, fm = base_env()
lr = status(pm, fm)
ok(dv.show_today(D, lr, [], []) == [], "아무 일 없는 날 → 후보 0개(칸 자체가 없음)")
lr1 = status(pm, fm, prev={"CREDIT": "wobble", "CONTRACTS": "hold", "RATES": "hold", "ABNB": "hold"})
c1 = dv.show_today(D, lr1, [], [])
ok(len(c1) == 1 and c1[0]["leg"] == "CREDIT" and 1 in c1[0]["conds"], "조건 1: 신용 흔들림 → 버팀으로 바뀐 날")
fm2 = copy.deepcopy(fm); fm2["BAMLH0A0HYM2"] = fred([3.40] * 50 + [3.75, 3.80])
c2 = dv.show_today(D, status(pm, fm2), [], [])
ok(len(c2) == 1 and c2[0]["conds"] == [2], "조건 2: 가산금리 한 달 +40bp 구간에 처음 들어온 날")
pm2 = copy.deepcopy(pm); pm2["HYG/IEF"] = bars([0.81] * 78 + [0.803, 0.801])
c2b = dv.show_today(D, status(pm2, fm), [], [])
ok(c2b and any(t.get("type") == "near_break" for t in c2b[0]["triggers"]), "조건 2: HYG/IEF가 꺾임 문턱까지 남은 길의 1/3 안(0.8016 아래)으로 처음 들어온 날")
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
