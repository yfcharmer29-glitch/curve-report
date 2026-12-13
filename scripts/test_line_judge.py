"""line_judge v2 합성 시험. python test_line_judge.py → ALL PASSED"""
import datetime as dt
from line_judge import judge, judge_all, pick_today, build_pair, co_move


def mk(closes, lows=None, highs=None, vols=None, start="2026-06-01"):
    d = dt.date.fromisoformat(start)
    out = []
    for i, c in enumerate(closes):
        while d.weekday() >= 5:
            d += dt.timedelta(days=1)
        out.append({"time": d.isoformat(), "open": c, "high": highs[i] if highs else c * 1.005,
                    "low": lows[i] if lows else c * 0.995, "close": c, "volume": vols[i] if vols else 100})
        d += dt.timedelta(days=1)
    return out


def H(price, **kw):
    return {"id": kw.pop("id", "t"), "ticker": "X", "type": "hline", "price": price, "shape": "line", **kw}


def check(name, v, **exp):
    for k, val in exp.items():
        got = v
        for part in k.split("__"):
            got = got.get(part) if isinstance(got, dict) else None
        assert got == val, f"{name}: {k} = {got!r}, 기대 {val!r}\n{v}"
    print("ok", name)


base = [110] * 30
# --- 기본 상태 ---
check("breach1", judge(H(100, view="long"), mk(base + [99])), state="breach", days=1, meaning="warn", event_today=True)
check("exit_confirmed", judge(H(100, view="long", exit=True), mk(base + [99, 98])), state="confirmed", meaning="end", since=0)
check("shakeout", judge(H(100, view="long"), mk(base + [99, 105])), state="fakeout", meaning="shakeout", since=0)
check("fail", judge(H(100, view="long"), mk([90] * 30 + [101, 95])), state="fakeout", meaning="fail")
check("test", judge(H(100, view="long"), mk(base + [101], lows=[109.5] * 30 + [99])), state="test")
check("short_break_down", judge(H(100, view="short"), mk(base + [99, 98])), state="confirmed", meaning="confirm")
check("old", judge(H(100, view="long"), mk([90] * 30 + [101] * 2 + [130] * 12)), state="old")
check("nodata", judge(H(100, view="long"), None), state="nodata")
r = {"id": "r", "ticker": "X", "type": "ray", "p1": {"time": "2026-07-01", "price": 100}, "p2": {"time": "2026-07-10", "price": 100},
     "shape": "line", "view": "long"}
check("ray_start", judge(r, mk([90] * 10 + [110] * 30)), state="far")

# --- 역할 전환: 저항선을 넘으면 지지선 ---
cl = [90] * 30 + [101, 103, 106, 108, 101.5, 107]
lo = [c * 0.995 for c in cl]; lo[-2] = 100.4
v = judge(H(100, view="long"), mk(cl, lows=lo))
check("flip_res_to_sup", v, state="retest_held", meaning="held", acting_as="support", flip__to="support", flip__retested=True)
v = judge(H(100, view="long"), mk([110] * 30 + [99, 97, 95]))
check("flip_sup_to_res", v, state="confirmed", acting_as="resistance", flip__to="resistance", flip__retested=False)
# 되찾음: 위 → 아래(확정) → 다시 위(확정)
check("recover", judge(H(100, view="long"), mk([110] * 30 + [95] * 5 + [104, 106])), state="confirmed", meaning="recover")
# 받침으로 받아 낸 횟수
cl = [110] * 10 + [100.5] + [110] * 10 + [100.6] + [110] * 10
lo = [c * 0.995 for c in cl]; lo[10] = 99.8; lo[21] = 99.9
check("touches", judge(H(100, view="long"), mk(cl, lows=lo)), touches__as_support=2)

# --- 거래량 주의(조건 아님) ---
vols = [100] * 30 + [60, 60]
check("vol_light", judge(H(100, view="long"), mk([90] * 30 + [101, 102], vols=vols)), state="confirmed", volume__note="light")
vols = [100] * 30 + [200, 120]
check("vol_heavy", judge(H(100, view="long"), mk([90] * 30 + [101, 102], vols=vols)), volume__note="heavy")
# 금리처럼 거래량 없는 지표는 주의 없음
check("vol_none", judge(H(100, view="neutral"), mk([90] * 30 + [101, 102], vols=[0] * 32)), meaning="direction_up", volume__note=None)

# --- 방향 무관(수렴 → 발산) ---
z = {"id": "z", "ticker": "X", "type": "zone", "t1": "2026-06-01", "t2": "2026-07-01", "top": 105, "bottom": 95, "extend": True,
     "shape": "box", "view": "any"}
check("expand_down", judge(z, mk([100] * 30 + [94, 93])), state="confirmed", meaning="expand_down")
check("fake_expand", judge(z, mk([100] * 30 + [106, 101])), state="fakeout", meaning="fake_expand")
check("box_inside", judge(z, mk([100] * 31)), state="far", side_now="inside", acting_as="range")

# --- 사선 두 개 묶기 ---
up = {"id": "a", "ticker": "X", "type": "ray", "p1": {"time": "2026-06-01", "price": 120}, "p2": {"time": "2026-07-13", "price": 110},
      "group_id": "g1", "group_view": "any"}
dn = {"id": "b", "ticker": "X", "type": "ray", "p1": {"time": "2026-06-01", "price": 80}, "p2": {"time": "2026-07-13", "price": 90},
      "group_id": "g1", "group_view": "any"}
bars = mk([100] * 45 + [112, 115])
g, why = build_pair([up, dn], [b["time"] for b in bars])
assert g and g["detected_kind"] == "converge", (g, why); print("ok pair_detect_converge")
V, P = judge_all([up, dn], {"X": bars})
gv = next(v for v in V if v.get("is_group"))
check("pair_expand_up", gv, state="confirmed", meaning="expand_up")
assert all(v.get("in_group") == "g1" for v in V if not v.get("is_group")), V
assert [v["line_id"] for v in pick_today(V)] == ["g1"], pick_today(V); print("ok pair_members_hidden")
# 짝이 지워진 묶음 → 문제로 보고, 선은 하나씩 판정
V, P = judge_all([up], {"X": bars})
assert P and "2개" in P[0]["reason"] and not any(v.get("in_group") for v in V), (V, P); print("ok pair_broken")
other = dict(dn, ticker="Y")
g, why = build_pair([up, other], [b["time"] for b in bars])
assert g is None and "종목" in why; print("ok pair_ticker_mismatch")
# 평행이면 채널로 알아봄
par = dict(dn, p1={"time": "2026-06-01", "price": 80}, p2={"time": "2026-07-13", "price": 70})
up2 = dict(up, p1={"time": "2026-06-01", "price": 120}, p2={"time": "2026-07-13", "price": 105})
g, _ = build_pair([up2, par], [b["time"] for b in bars])
assert g["detected_kind"] == "channel", g["detected_kind"]; print("ok pair_detect_channel")

# --- 오늘의 선 순서 ---
vs = [dict(judge(H(100, view="long", id="a"), mk([90] * 30 + [101])), line_id="a"),
      dict(judge(H(100, view="long", exit=True), mk(base + [99])), line_id="b")]
assert [v["line_id"] for v in pick_today(vs)] == ["b", "a"]; print("ok pick_today")

# --- 지표 상관 ---
import math
xs = [100 * math.exp(0.01 * math.sin(i)) for i in range(80)]
bm = {"IND": mk(xs), "SAME": mk([2 * c for c in xs]), "OPP": mk([20000 / c for c in xs])}
cm = co_move("IND", bm)
assert cm["together"][0]["ticker"] == "SAME" and cm["opposite"][0]["ticker"] == "OPP", cm; print("ok co_move")
# --- 횡보(구간 안에서 오가는 것) ---
ch = {"id": "c", "ticker": "X", "type": "zone", "t1": "2026-06-01", "t2": "2026-07-01", "top": 110, "bottom": 90, "extend": True,
      "shape": "box", "view": "range"}
cl = [100] * 30 + [95, 92]
lo = [c * 0.995 for c in cl]; lo[-1] = 89.5
check("range_support", judge(ch, mk(cl, lows=lo)), state="edge_test", meaning="range_support", event_today=True, edge="lower_hold")
cl = [100] * 30 + [104, 108]
hi = [c * 1.005 for c in cl]; hi[-1] = 110.5
check("range_resist", judge(ch, mk(cl, highs=hi)), meaning="range_resist")
check("range_near_low", judge(ch, mk([100] * 30 + [95, 90.5])), state="approach", meaning="range_near_low", event_today=True)
check("range_break_down", judge(ch, mk([100] * 30 + [88, 87])), state="confirmed", meaning="range_break_down")
v = judge(ch, mk([100] * 31))
assert v["inside_days"] >= 31 and v.get("trend_ko") == "횡보", v; print("ok range_inside_days")
# 롱 관점 채널은 변 시험을 사건으로 올리지 않고 정보만 남김
chl = dict(ch, view="long")
cl = [100] * 30 + [95, 92]; lo = [c * 0.995 for c in cl]; lo[-1] = 89.5
v = judge(chl, mk(cl, lows=lo)); assert v.get("edge") == "lower_hold" and v["state"] != "edge_test", v; print("ok edge_info_only")

# --- 옛 장부용 상태: 가설을 접는 건 철회선뿐 ---
from line_judge import legacy_box_state as LB
assert LB({"state": "confirmed", "meaning": "end"}) == "INVALIDATED"
assert LB({"state": "confirmed", "meaning": "warn"}) == "BREACH_DAY1"
assert LB({"state": "breach", "meaning": "end"}) == "BREACH_DAY1"
assert LB({"state": "confirmed", "meaning": "confirm"}) == "BREAKOUT_UP"
assert LB({"state": "fakeout", "meaning": "shakeout"}) == "WHIPSAW_RECOVERED"
print("ok legacy_box_state")
print("ALL PASSED")
