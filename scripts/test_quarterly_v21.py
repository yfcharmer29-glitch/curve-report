"""분기 개정 v2.1 엔진·검사 단위 시험 (2026-12-14 결정 1·3·6)
python scripts/test_quarterly_v21.py
- 결정 1: Q1 '가격 킬' = kill_switch.price + kill_switch.auto 시장 시계열 (EVENT만 있으면 불합격)
- 결정 3: Q27 level_reason + reason_kind 필수
- 결정 6: meta.superseded[].retired_ids는 옛 판 채점에서 빠지고 '채점 멈춤'으로만 남음
"""
import copy, os, sys
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_quarterly as cq
import quarterly_engine as qe

FAILS = []


def ok(cond, msg):
    print(("  PASS " if cond else "  FAIL ") + msg)
    if not cond:
        FAILS.append(msg)


def cond(cid, target="US02Y", level=4.95, direction="above", days=5, **kw):
    c = {"id": cid, "target": target, "level": level, "direction": direction, "basis": "close",
         "days": days, "expires": "2027-03-31", "grade_rule": "touch_by_expiry"}
    c.update(kw)
    return c


def pb(pid, ks_price=None, ks_auto=None, ks_event=None, ms_auto=None):
    return {"id": pid, "state": "STANDBY", "probability": 50,
            "kill_switch": {"price": ks_price or [], "auto": ks_auto or [], "event": ks_event or []},
            "activation_trigger": {"auto": [], "event": []},
            "milestones": {"auto": ms_auto if ms_auto is not None else [cond(pid + "_M1", horizon="1M")], "event": []}}


def q1_kill_fails(doc):
    return [f for f in cq.check_q1(doc) if f["check"] == "Q1" and f["field"].endswith(".kill_switch.price")]


print("[결정 1] Q1 시장 가격 킬")


def four(base_ks, stress_ks=None):
    pbs = [pb("BASE", **base_ks), pb("PIVOT", ks_auto=[cond("P_K_A1")]), pb("SLOWDOWN", ks_auto=[cond("S_K_A1", target="US10Y", level=5.15)]),
           pb("STRESS", **(stress_ks or {"ks_price": [cond("X_K_P1", target="SMH", level=480, direction="above")]}))]
    pbs[0]["probability"], pbs[1]["probability"], pbs[2]["probability"], pbs[3]["probability"] = 40, 20, 20, 20
    return {"playbooks": pbs}


ok(not q1_kill_fails(four({"ks_auto": [cond("B_K_A1")]})), "auto 시장 시계열 킬만 있는 갈래도 통과(가격 칸 0개)")
ev = {"id": "EV_X", "what": "x", "source_type": "연준", "check_by": "2027-01-29", "horizon": "1M", "unit": "%", "expect": {"BASE": [None, 1], "STRESS": [1, None]}}
f2 = q1_kill_fails(four({"ks_event": [ev]}))
ok(len(f2) == 1 and "playbooks[BASE]" in f2[0]["field"], "EVENT 킬만 있는 갈래는 불합격")
f3 = q1_kill_fails(four({"ks_auto": [{"id": "B_bad", "target": "", "level": None}]}))
ok(len(f3) == 1, "target·level 없는 조건은 시장 킬로 세지 않음")

print("[결정 3] Q27 문턱 근거")
good = cond("G1", level_reason="2026년 최고 4.92%(2026-09-28) 위", reason_kind="history")
d4 = {"playbooks": [pb("A", ks_auto=[good], ms_auto=[dict(good, id="G2", horizon="1M")])]}
ok(cq.check_q27(d4) == [], "근거 두 칸이 다 있으면 통과")
d5 = copy.deepcopy(d4)
d5["playbooks"][0]["kill_switch"]["auto"][0].pop("level_reason")
d5["playbooks"][0]["milestones"]["auto"][0]["reason_kind"] = "feeling"
f5 = cq.check_q27(d5)
ok(len(f5) == 2 and all(x["check"] == "Q27" for x in f5), "level_reason 빠짐 · reason_kind 잘못 → 2건 불합격")
d6 = copy.deepcopy(d4)
d6["playbooks"][0]["activation_trigger"]["auto"] = [cond("AT1")]
ok(len(cq.check_q27(d6)) == 2, "켜기 조건도 검사 대상(두 칸 모두 없음 → 2건)")

print("[결정 6] 옛 판 retired_ids 채점 멈춤")
fred = {"US02Y": [{"t": f"2026-12-{d:02d}", "v": 4.7 + d * 0.01} for d in range(1, 12)]}
sup = {"revision": "v2", "published_at": "2026-12-14T06:00:44+09:00", "superseded_at": "2026-12-14", "base_asof": "2026-12-11",
       "retired_ids": ["OLD_K_P1", "OLD_M1"],
       "playbooks_conditions": [{"id": "BASE",
                                 "kill_switch": {"price": [cond("OLD_K_P1", target="SMH", level=360, direction="below", days=2)],
                                                 "auto": [cond("KEEP_K_A1")]},
                                 "activation_trigger": {"auto": [cond("KEEP_T_A1", level=5.15)]},
                                 "milestones": {"auto": [cond("OLD_M1", target="SMH", level=480, days=1, horizon="1M"),
                                                         cond("KEEP_M1", level=5.1, days=1, horizon="1M")]}}]}
qd = {"meta": {"superseded": [sup]}, "playbooks": []}
res = qe.evaluate_superseded_v1(qd, {}, {}, fred, "2026-12-11")
r = res[0]
graded = set(r["kill_switch"]) | set(r["activation_trigger"]) | set(r["milestones"])
ok("OLD_K_P1" not in graded and "OLD_M1" not in graded, "퇴역 아이디는 채점 결과에 없음")
ok({"KEEP_K_A1", "KEEP_T_A1", "KEEP_M1"} <= graded, "남은 조건은 그대로 채점")
ok(set(r["retired"]) == {"OLD_K_P1", "OLD_M1"} and r["retired"]["OLD_M1"]["note"] == "근거 없는 조건이라 12/14 개정에서 뺐어요",
   "퇴역 아이디는 '근거 없는 조건이라 12/14 개정에서 뺐어요'로만 표시")
sup_no = dict(sup)
sup_no.pop("retired_ids")
r2 = qe.evaluate_superseded_v1({"meta": {"superseded": [sup_no]}, "playbooks": []}, {}, {}, fred, "2026-12-11")[0]
ok("OLD_M1" in r2["milestones"] and r2["retired"] == {}, "retired_ids가 없으면 예전처럼 모두 채점")

print("[2차 결정 C] 측정 전용 축 measure_axes")
spy = [{"time": f"2026-12-{d:02d}", "close": 100.0} for d in range(8, 19)]
smh = [{"time": f"2026-12-{d:02d}", "close": 100.0 + (d - 11) * 5.0} for d in range(8, 19)]
pm = {"SPY": spy, "SMH": smh}
mq = four({"ks_auto": [cond("B_K_A1")]})
mq["measure_axes"] = {"SEMI_LEAD": ["SMH"]}
mq["header"] = {"active_playbook": "BASE", "bet_basket": ["PANW"]}
ok(qe._build_axis_baskets(mq).get("SEMI_LEAD") == ["SMH"], "엔진이 measure_axes를 축 시계열로 읽음")
ok("SMH" not in qe._get_active_basket_tickers(mq, "BASE") and "SMH" not in qe._get_active_basket_tickers(mq, "PIVOT"), "합리화 경보 바구니에는 안 들어감")
ok(not [f for f in cq.check_q1(mq) if "long_axes" in f["field"]], "Q1 바구니 검사(1차 출처·중복)에 안 걸림")
sc = cond("PIVOT_M1", target="SEMI_LEAD", level=16.7, direction="above", days=1)
r_lo = qe.evaluate_condition(sc, pm, {}, qe._build_axis_baskets(mq), "2026-12-13", published_at="2026-12-11")
r_hi = qe.evaluate_condition(sc, pm, {}, qe._build_axis_baskets(mq), "2026-12-15", published_at="2026-12-11")
ok(r_lo["current_value"] == 10.0 and not r_lo["triggered"], f"발행 뒤 +10%p면 안 켜짐({r_lo['current_value']})")
ok(r_hi["current_value"] == 20.0 and r_hi["triggered"], f"발행 뒤 +20%p면 켜짐({r_hi['current_value']})")
mq["playbooks"][1]["milestones"]["auto"] = [dict(sc, horizon="3M")]
mq["playbooks"][1]["kill_switch"]["auto"] = [cond("P_K_A1"), dict(sc, id="X_SEMI", days=3)]
ok("+16.7%p" in qe.format_rule_line(mq, "PIVOT", "kill"), "규칙 줄은 '+16.7%p'로 읽음")

print("[Q6] 발행 시점 lines.json 사본 (2026-12-14 dongin_decisions3 0장)")
import tempfile  # noqa: E402
_snap = cq.lines_snapshot_path("2027-Q1")
_exp = cq.file_sha256(_snap)
_tmp = tempfile.NamedTemporaryFile("wb", suffix=".json", delete=False)
_tmp.write(b'{"lines": []}'); _tmp.close()
ok(cq.check_q6(_tmp.name, _exp, quarter="2027-Q1") == [], "지금 lines.json이 달라도(사용자가 선을 지움) 사본이 맞으면 통과")
ok(cq.check_q6(_tmp.name, "0" * 64, quarter="2027-Q1") != [], "사본 해시가 기록과 다르면 불합격")
ok(cq.check_q6(_tmp.name, _exp, quarter="2099-Q1") != [], "사본이 없으면 불합격")
ok(cq.check_q6(_tmp.name, None, quarter="2027-Q1") == [], "기록된 해시가 없으면 검사 안 함(예전과 같음)")
ok(cq.check_q6(_tmp.name, _exp, quarter="2027-Q1", in_run_hash=cq.file_sha256(_tmp.name)) == [], "이번 실행 전후 해시를 직접 줬고 그대로면 통과")
ok(cq.check_q6(_tmp.name, _exp, quarter="2027-Q1", in_run_hash="1" * 64) != [], "이번 실행 중 바뀌면 불합격")
os.unlink(_tmp.name)

print()
if FAILS:
    print(f"TEST_QUARTERLY_V21 FAILED: {len(FAILS)}건")
    sys.exit(1)
print("TEST_QUARTERLY_V21 ALL PASSED")
