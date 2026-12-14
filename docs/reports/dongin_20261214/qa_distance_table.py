"""베팅을 깨는 문턱(BASE 킬 조건)까지 남은 거리를 '보통 한 달 움직임' 단위로 (보완 3장) · Python만
python docs/reports/dongin_20261214/qa_distance_table.py out/replay_2026-12-11/facts.json <out_md>

값은 drivers.py가 12/11 재현에서 잰 distance_to_break 행(엔진 evaluate_condition의 현재 값 · 같은 target·level·direction)을 그대로 쓴다.
"""
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
facts = json.load(open(sys.argv[1], encoding="utf-8"))
q = json.load(open(os.path.join(ROOT, "data", "quarterly", "2027-Q1.json"), encoding="utf-8"))
dtd = facts["drivers_today"]
rows = [r for v in dtd["status"].values() for r in v["distance_to_break"]]
base = next(p for p in q["playbooks"] if p["id"] == "BASE")
kills = [c for k in ("auto", "price") for c in (base["kill_switch"].get(k) or [])]
NM = {"HYG/IEF": "HYG/IEF", "BAMLH0A0HYM2": "하이일드 가산금리", "VIX": "VIX", "US02Y": "2년물 금리", "ICSA": "신규 실업수당 청구(천 건)", "US10Y": "10년물 금리"}
out = []
for c in kills:
    m = next((r for r in rows if r["target"] == c["target"] and abs(r["level"] - float(c["level"])) < 1e-9 and r["direction"] == c.get("direction", "below")), None)
    if not m:
        out.append({"id": c["id"], "missing": True})
        continue
    unit = m["typical_unit"]
    f = (lambda v: f"{round(v * 100)}bp") if unit == "%p" else (lambda v: f"{v:.2f}%")
    out.append({"id": c["id"], "target": c["target"], "level": c["level"], "direction": c.get("direction"), "days": c.get("days"),
                "current": m["current"], "asof": m["asof"], "distance": m["distance"], "distance_txt": f(m["distance"]),
                "typical": m["typical_month"], "typical_txt": f(m["typical_month"]), "months": m["distance_months"],
                "required_move_pct": m["required_move_pct"]})
ok = sorted([o for o in out if not o.get("missing")], key=lambda o: o["months"])
by_pct = sorted(ok, key=lambda o: abs(o["required_move_pct"]))
lines = ["| 순위 | 조건 | 문턱 | 12/11 값(관측일) | 남은 거리 | 보통 한 달 움직임 | 한 달 움직임 단위 | (참고) 지금 값 대비 % |",
         "|---|---|---|---|---|---|---|---|"]
for i, o in enumerate(ok, 1):
    lines.append(f"| {i} | {o['id']} {NM.get(o['target'], o['target'])} | {'≤' if o['direction'] == 'below' else '≥'} {o['level']} · {o['days']}{'주' if o['target'] == 'ICSA' else '일'} | {o['current']} ({o['asof']}) | {o['distance_txt']} | {o['typical_txt']} | **{o['months']}** | {abs(o['required_move_pct']):.2f}% |")
summary = {
    "closest_in_typical_months": ok[0]["id"] if ok else None,
    "closest_in_pct": by_pct[0]["id"] if by_pct else None,
    "hyg_ief_rank_months": next((i for i, o in enumerate(ok, 1) if o["target"] == "HYG/IEF"), None),
    "missing": [o["id"] for o in out if o.get("missing")],
}
md = "\n".join(lines) + "\n\n" + json.dumps(summary, ensure_ascii=False)
open(sys.argv[2], "w", encoding="utf-8").write(md + "\n")
print(md)
