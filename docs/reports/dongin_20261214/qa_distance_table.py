"""갈래까지 거리 · 베팅을 깨는 문턱까지 거리 ('보통 한 달 움직임' 단위 · 보완 3장 + 3차 결정 2장) · Python만
python docs/reports/dongin_20261214/qa_distance_table.py out/replay_2026-12-11/facts.json <out_md>

- 지표별 값은 drivers.py가 12/11 재현에서 잰 distance_to_break 행(엔진 evaluate_condition의 현재 값)을 그대로 쓴다.
- 갈래까지 거리: 켜기 조건이 '하나라도'(any)면 가장 가까운 지표, '모두'(all)면 가장 먼 지표의 거리.
  유지 일수는 거리에 섞지 않고 칸으로 따로 적는다(문턱에 닿은 뒤 그만큼 연속으로 머물러야 켜짐).
- BASE 킬 조건(베팅을 깨는 쪽)은 '하나라도' 꺼지는 조건으로 본다.
"""
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
facts = json.load(open(sys.argv[1], encoding="utf-8"))
q = json.load(open(os.path.join(ROOT, "data", "quarterly", "2027-Q1.json"), encoding="utf-8"))
dmap = json.load(open(os.path.join(ROOT, "data", "quarterly", "2027-Q1_drivers.json"), encoding="utf-8"))
dtd = facts["drivers_today"]
rows = [r for v in dtd["status"].values() for r in v["distance_to_break"]]
NM = {"HYG/IEF": "HYG/IEF", "BAMLH0A0HYM2": "하이일드 가산금리", "VIX": "VIX", "US02Y": "2년물", "ICSA": "실업수당(천 건)", "US10Y": "10년물"}


def find_row(c):
    return next((r for r in rows if r["target"] == c["target"] and abs(r["level"] - float(c["level"])) < 1e-9
                 and r["direction"] == c.get("direction", "below")), None)


def fmt(v, unit):
    return f"{round(v * 100)}bp" if unit == "%p" else f"{v:.2f}%"


def cond_line(c, r):
    sign = "≤" if c.get("direction", "below") == "below" else "≥"
    unit_d = "주" if c["target"] == "ICSA" else "일"
    return (f"{NM.get(c['target'], c['target'])} {sign} {c['level']}: 지금 {r['current']}({r['asof']}) · 남은 {fmt(r['distance'], r['typical_unit'])}"
            f" = **{r['distance_months']}**단위 · 닿은 뒤 {c.get('days', 1)}{unit_d} 유지(지금 연속 {r.get('consec_days') or 0})")


out_rows, summary = [], {}
pb_by_id = {p["id"]: p for p in q["playbooks"]}
targets = [("STRESS", "activation_trigger", "신용 경색 갈래 켜짐"), ("PIVOT", "activation_trigger", "금리 전환 갈래 켜짐"),
           ("SLOWDOWN", "activation_trigger", "경기 둔화 갈래 켜짐"), ("BASE", "kill_switch", "지금 길(BASE)이 꺼짐 = 베팅을 깨는 쪽")]
for pid, part, what in targets:
    block = pb_by_id[pid].get(part) or {}
    conds = [c for k in ("auto", "price") for c in (block.get(k) or []) if c.get("target") and c.get("level") is not None]
    comb = str(block.get("combine") or ("any" if part == "kill_switch" else "all")).lower()
    pairs = [(c, find_row(c)) for c in conds]
    miss = [c["id"] for c, r in pairs if not r]
    ds = [max(0.0, r["distance_months"]) for c, r in pairs if r and r.get("distance_months") is not None]
    dist = (min(ds) if comb == "any" else max(ds)) if ds and not miss else None
    out_rows.append({"pid": pid, "what": what, "comb": "하나라도" if comb == "any" else "모두", "dist": None if dist is None else round(dist, 2),
                     "lines": [cond_line(c, r) for c, r in pairs if r], "missing": miss})
    summary[pid] = None if dist is None else round(dist, 2)

lines = ["### 갈래까지 거리 (보통 한 달 움직임 단위 · 12/11)", "",
         "| 갈래 | 뜻 | 조건 묶음 | 갈래까지 거리 | 조건별 (지금 값 · 남은 거리 · 유지 일수) |", "|---|---|---|---|---|"]
for o in sorted(out_rows, key=lambda o: (o["dist"] is None, o["dist"] if o["dist"] is not None else 0)):
    lines.append(f"| {o['pid']} | {o['what']} | {o['comb']} | **{o['dist']}** | {'<br>'.join(o['lines'])}{' · 빠진 조건 ' + ','.join(o['missing']) if o['missing'] else ''} |")

lines += ["", "### (참고) 지표별 거리", "", "| 지표 · 문턱 | 12/11 값(관측일) | 남은 거리 | 보통 한 달 움직임 | 한 달 단위 | 지금 값 대비 % |", "|---|---|---|---|---|---|"]
seen = set()
for r in sorted(rows, key=lambda r: (r.get("distance_months") is None, r.get("distance_months") or 0)):
    key = (r["target"], r["level"], r["direction"])
    if key in seen or r.get("distance_months") is None:
        continue
    seen.add(key)
    lines.append(f"| {NM.get(r['target'], r['target'])} {'≤' if r['direction'] == 'below' else '≥'} {r['level']} | {r['current']} ({r['asof']}) | {fmt(r['distance'], r['typical_unit'])} | {fmt(r['typical_month'], r['typical_unit'])} | {r['distance_months']} | {abs(r['required_move_pct']):.2f}% |")

legs = {k: {"status": v["status"], "break_combine": v.get("break_combine"), "break_distance_months": v.get("break_distance_months")} for k, v in dtd["status"].items()}
summary_all = {"playbook_distance_months": summary, "legs": legs, "weakest_leg": dtd.get("weakest_leg")}
md = "\n".join(lines) + "\n\n" + json.dumps(summary_all, ensure_ascii=False)
open(sys.argv[2], "w", encoding="utf-8").write(md + "\n")
print(md)
