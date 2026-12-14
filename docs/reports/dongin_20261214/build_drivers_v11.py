"""동인 지도 v1.1 파일 만들기 (dongin_map_v1_addendum_20261214.md 2장) · 숫자는 Python이 옮긴다
python docs/reports/dongin_20261214/build_drivers_v11.py

- 흔들림 숫자(0.82·4.25%·+40bp·4.3~4.45%·22만 건·1/3 거리)를 지우고 '보통 한 달 움직임' 규칙 하나로 바꾼다.
- 돈값 다리의 위쪽 경계(hold_band)를 없앤다. 4.92% 돌파는 사건으로만 기록한다(condition_events).
- 숫자마다 reason_kind와 근거 문장을 단다.
"""
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
P = os.path.join(ROOT, "data", "quarterly", "2027-Q1_drivers.json")
TM = os.path.join(os.path.dirname(os.path.abspath(__file__)), "typical_month.json")

d = json.load(open(P, encoding="utf-8"))
tm = json.load(open(TM, encoding="utf-8"))


def num(v, kind, reason):
    return {"value": v, "reason_kind": kind, "reason": reason}


d["version"] = "v1.1"
d["source"] = ("2027-Q1.json(v2.1) header·playbooks·bet_common_review에서 추림 · Claude 12/14 · 지시서 dongin_map_v1_20261214.md "
               "+ 보완 dongin_map_v1_addendum_20261214.md(우선) · 꺾임 = 분기 갈래 켜기 조건 그대로 · 흔들림 = '보통 한 달 움직임' 규칙 하나")

typ = {}
for key, v in tm["typical_month"].items():
    tgt, direction = key.split("|")
    unit_txt = "%" if v["unit"] == "%" else "%p"
    typ[key] = {
        "target": tgt, "direction": direction, "kind": "pct" if v["unit"] == "%" else "abs",
        "value": v["value"], "unit": unit_txt, "value_bp": v.get("value_bp"), "step_obs": v["step_obs"],
        "reason_kind": "history",
        "reason": (f"{v['source']} · 변화 끝 날짜 {v['window_end_from']}~{v['window_end_to']}의 "
                   f"{'4주(주간 4관측 ≈ 20거래일)' if v['step_obs'] == 4 else '20거래일'} 변화 {v['n']}개 중 "
                   f"{'하락' if direction == 'below' else '상승'}(나쁜 방향) 상위 20% 경계"),
        "n": v["n"], "source": v["source"], "calc": "docs/reports/dongin_20261214/qa_typical_month.py → typical_month.json",
    }

d["wobble_rule"] = {
    "note": "보완 2장: 흔들림 = 꺾임 조건의 각 지표가 (1) 꺾임 문턱까지 남은 거리가 '보통 한 달 움직임' 안이거나 (2) 최근 20거래일 변화가 '보통 한 달 움직임'만큼 나빠짐. "
            "꺾임 조건이 '모두'(all)로 묶인 다리도 지표 하나만 해당하면 흔들림으로 본다(해석 · 12/14 기록). 소식 칸은 그대로.",
    "near_months": num(1.0, "rule", "보완 2장: 남은 거리가 '보통 한 달 움직임' 한 번 안"),
    "move_months": num(1.0, "rule", "보완 2장: 최근 20거래일 변화가 '보통 한 달 움직임'만큼 나빠짐"),
    "lookback_obs": num(20, "consistency", "'보통 한 달 움직임'을 잰 창과 같은 20거래일(주간 ICSA는 step_obs 4관측)"),
    "typical_month": typ,
    "typical_month_rule": num(0.8, "consistency", "지난 3년 20거래일 변화 중 나쁜 방향 상위 20% 경계 — 분기 SEMI_LEAD 문턱과 같은 상위 20% 규칙(보완 2장)"),
}

sr = d["status_rules"]
sr["note"] = ("보완 2장. 꺾임 = 분기 갈래 켜기 조건(분기 파일에서 그대로 읽음 · 값을 복사하지 않음) 또는 1차 출처 소식. "
              "흔들림 = wobble_rule('보통 한 달 움직임') 또는 판정관 소식(이틀 연속·주간 확인). 다리별 흔들림 숫자는 두지 않는다.")
sr["CREDIT"] = {
    "break": {"playbook": "STRESS", "part": "activation_trigger", "label": "신용 꺾임 조건"},
    "break_news": ["AI 인프라 회사의 하이일드 강등(1차 출처)"],
    "wobble_news": sr["CREDIT"].get("wobble_news") or [],
}
sr["CONTRACTS"] = {
    "break": None,
    "break_news": sr["CONTRACTS"].get("break_news") or [],
    "wobble_news": sr["CONTRACTS"].get("wobble_news") or [],
    "note": "보완 2장: 계약 다리는 그대로(BCR2 · 소식 칸만)",
}
sr["RATES"] = {
    "break": {"playbook": "PIVOT", "part": "activation_trigger", "label": "돈값 꺾임 조건"},
    "break_news": [],
    "wobble_news": sr["RATES"].get("wobble_news") or [],
    "note": "보완 2장: 위쪽 경계 없음. 2년물이 올해 최고 자리를 넘는 건 베팅에 유리한 쪽이라 버팀 유지 · 사건으로만 기록(condition_events).",
    "condition_events": [{"playbook": "BASE", "part": "activation_trigger", "cond": "BASE_T_A1",
                          "label": "2년물이 1년 최고 종가 자리 위(돈값이 더 비싸지는 쪽 · 상태는 버팀)"}],
}
sr["ABNB"] = {
    "break": {"playbook": "SLOWDOWN", "part": "activation_trigger", "label": "소비 꺾임 조건"},
    "break_news": ["ABNB 가이던스가 4분기 실적보다 낮음(1차 출처)"],
    "wobble_news": sr["ABNB"].get("wobble_news") or [],
}

prov = "보완 2장: 가설 문턱이 아니라 분류 기준이라 임시값 · 1월 말 사각지대 점검 때 실제 판독 결과로 다시 본다"
d["pullback_rules"] = {
    "note": "지시서 3장 · 보완 2장(임시값). 숫자 조건만 Python이 잰다. 다리·소식 조건은 판정관이 1차 출처로 판단한다.",
    "trigger": {"r5_le": num(-5.0, "provisional", prov), "ex_spy_5d_le": num(-2.0, "provisional", prov),
                "lookback_obs": num(5, "provisional", prov),
                "label": "5거래일 -5% 이상 하락이고 지수보다 2%p 이상 더 빠짐"},
    "sector_ratio_max": num(2.0, "provisional", prov),
    "run_up_r20_ge": num(20.0, "provisional", prov),
    "run_up_lookback_obs": num(20, "provisional", prov),
    "volume_mult_ge": num(2.0, "provisional", prov),
    "volume_avg_obs": num(20, "provisional", prov),
    "recovery_pct_ge": num(50.0, "provisional", prov),
    "sector_etf_fallback": d["pullback_rules"]["sector_etf_fallback"],
}
d["show_rules"] = {
    "note": "지시서 4장 · 보완 2장: 조건 1(다리 상태가 바뀐 날) · 3(하락 판독) · 4(다리 일정). 조건 2(흔들림 첫 진입·1/3 거리)는 조건 1에 흡수되어 지움.",
    "max_stories": num(2, "spec", "지시서 4장: 하루 최대 2개"),
}
for leg in d["legs"]:
    for ev in leg.get("events") or []:
        ev.setdefault("reason_kind", "schedule")
json.dump(d, open(P, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("written", P, "typical", {k: (v["value"], v["unit"]) for k, v in typ.items()})
