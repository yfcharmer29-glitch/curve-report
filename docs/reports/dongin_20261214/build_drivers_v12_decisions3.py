"""동인 지도 문장 고침 (dongin_decisions3_20261214.md 2장) · 숫자는 바꾸지 않음
python docs/reports/dongin_20261214/build_drivers_v12_decisions3.py
"""
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
P = os.path.join(ROOT, "data", "quarterly", "2027-Q1_drivers.json")
d = json.load(open(P, encoding="utf-8"))
d["version"] = "v1.2"
d["source"] = d["source"] + " · 3차 결정 dongin_decisions3_20261214.md(우선): '모두' 조건은 모든 지표가 다가갈 때만 흔들림 · 가장 약한 다리는 상태 → 꺾임까지 거리"
d["wobble_rule"]["note"] = (
    "보완 2장 + 3차 결정 2장: 흔들림 = (1) 꺾임 문턱까지 남은 거리가 '보통 한 달 움직임' 안이거나 (2) 최근 20거래일 변화가 '보통 한 달 움직임'만큼 나빠짐. "
    "꺾임 조건이 '하나라도'(OR)면 지표 하나만 그래도 흔들림, '모두'(AND)면 모든 지표가 (1)이거나 모든 지표가 (2)일 때만 흔들림. "
    "꺾임까지 거리는 OR면 가장 가까운 지표, AND면 가장 먼 지표의 거리(보통 한 달 움직임 단위). "
    "서로 다른 지표의 거리 비교·순위는 이 단위로만 한다(퍼센트로 비교하지 않음). 소식 칸은 그대로.")
leg = next(l for l in d["legs"] if l["id"] == "CREDIT")
leg["why_bottleneck"] = ("깨지면 바구니와 시장 전체가 같이 팔리고, 지금 실제로 나빠지고 있다"
                         "(12/11 기준 최근 20거래일 악화가 보통 한 달 움직임의 약 3배 · drivers.py 계산)")
d["show_rules"]["weakest_leg"] = {"value": None, "reason_kind": "rule",
                                  "reason": "3차 결정 2장: 상태 순서(꺾임 > 흔들림 > 버팀), 같으면 꺾임까지 거리(보통 한 달 움직임 단위)가 짧은 쪽"}
json.dump(d, open(P, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("written v1.2")
