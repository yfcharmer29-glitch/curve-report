"""분기 v2.1 문장 정정 (dongin_decisions3_20261214.md 1장) · 조건·숫자·잠금은 그대로
python docs/reports/dongin_20261214/apply_quarterly_v21_decisions3.py

규칙: 서로 다른 지표의 거리 비교·순위는 '보통 한 달 움직임' 단위로만 한다(Python). 글에 고정된 최상급("가장 가까운")을 쓰지 않는다.
- 13곳(1차 결정 1장에서 승인한 문구 포함) + 같은 최상급·순위를 쓰던 곳(one_liner · 06장 '가장 먼저 시험' · 170 제목 · 171 첫 문장 · 172 '줄을 세우면 맨 앞' · 180·181 '가장 가까운 갈림길' · 237 '먼저 울릴 가능성')
- 172의 99bp는 drivers.py가 잰 12/11 하이일드 가산금리 문턱 거리(distance_table_20261211.md)
- 06장 게이지의 '가장 가까움' 표시는 엔진 계산이 아니라 분기 파일에 적힌 칸(nearest: true)이라 그 칸만 지운다.
- 한 곳이라도 정확히 한 번 맞지 않으면 아무것도 쓰지 않는다. 잠금 해시가 바뀌면 쓰지 않는다.
"""
import datetime as dt
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import quarterly_engine as qe  # noqa: E402

QP = os.path.join(ROOT, "data", "quarterly", "2027-Q1.json")
CT = os.path.join(ROOT, "docs", "reports", "qamend_20261214", "change_table.json")
TAG = "승인(decisions3 1장): 서로 다른 지표 거리를 퍼센트로 비교하던 최상급 삭제"
MONTH = "한 달 내내 나빠지는 쪽으로 움직였어요"

EDITS = [
    # (경로, 바꿀 부분, 새 부분, 13곳 여부)
    ("header.subhead", "다만 지금 베팅을 깨는 쪽에서 가장 가까운 경계선은 하이일드 가산금리가 아니라 HYG/IEF 0.795예요.",
     f"다만 신용 쪽 경계선 HYG/IEF 0.795까지는 약 4.2% 남았고, {MONTH}.", True),
    ("header.macro_strip[2].text", "베팅을 깨는 쪽 문턱 가운데 지금 가장 가까운 경계선이에요.", f"{MONTH}.", True),
    ("playbooks[3].one_liner", "HYG/IEF가 0.8298로 켜기 문턱 0.795에 가장 가까이 와 있어,", "HYG/IEF도 0.8298로 켜기 문턱 0.795까지 약 4.2% 남아,", False),
    ("outline.structure_reason", "베팅을 깨는 쪽 가장 가까운 경계선(HYG/IEF 0.795)과 날짜로", "매일 보는 신용 경계선(HYG/IEF 0.795)과 날짜로", True),
    ("outline.chapters[6].claim", "이 베팅을 가장 먼저 시험할 선은 HYG/IEF 0.795예요.", "이 베팅을 매일 시험하는 선 가운데 하나는 HYG/IEF 0.795예요.", False),
    ("outline.chapters[6].claim", "지금 0.8298이라 약 4.2%만 남았고, 베팅을 깨는 쪽 문턱 가운데 가장 가까워요.", f"지금 0.8298이라 약 4.2% 남았고, {MONTH}.", True),
    ("outline.chapters[6].figure_slots[0]", "[그림: 베팅을 깨는 쪽 문턱 중 HYG/IEF 0.795가 가장 가까워요 · ", "[그림: 베팅을 깨는 문턱까지 남은 거리 · ", True),
    ("outline.chapters[8].claim", "HYG/IEF 0.795는 매일 보는, 베팅을 깨는 쪽 가장 가까운 경계선이에요.", "HYG/IEF 0.795는 매일 보는 신용 경계선이에요.", True),
    ("story_blocks[32].text", "0.8298까지 내려와 있어, 지금 베팅을 깨는 쪽에서 가장 가까이 다가온 경계는 금리가 아니라 신용 쪽이에요[6].",
     f"0.8298까지 내려와, 신용 쪽 경계선 0.795까지 약 4.2% 남았고 {MONTH}[6].", True),
    ("story_blocks[170].text", "이 베팅을 가장 먼저 시험할 선은 하이일드 가산금리가 아니라 HYG/IEF 0.795예요",
     "신용 쪽에서 매일 시험하는 선은 하이일드 가산금리와 HYG/IEF 0.795예요", False),
    ("story_blocks[172].text", "하지만 문턱까지 남은 거리로 줄을 세우면 맨 앞에 서는 건 이 숫자가 아니에요.",
     "다만 문턱 4.75%까지는 아직 99bp 남아 있어요.", False),
    ("story_blocks[171].text", "하지만 우리 베팅에 가장 가까이 다가온 선은 HYG/IEF", "하지만 우리가 매일 함께 보는 선은 HYG/IEF", False),
    ("story_blocks[171].text", "남은 거리는 약 4.2%뿐이고, 베팅을 깨는 쪽 문턱 가운데 가장 가까워요.", f"남은 거리는 약 4.2%이고, {MONTH}.", True),
    ("story_blocks[173].caption",
     "베팅을 깨는 쪽 게이지 가운데 바늘이 문턱에 가장 가까운 건 HYG/IEF예요. 2년물 위 경계(4.92%)는 더 가깝지만 넘으면 지금 길이 굳어지는 쪽이고, 고용은 아직 이야기를 바꿀 자리에 오지 않았어요.",
     f"게이지마다 문턱까지 남은 거리가 달라요. 지표마다 평소 움직이는 폭이 달라서 남은 퍼센트로 순위를 매기지 않아요. HYG/IEF는 {MONTH}. 2년물 위 경계(4.92%)는 넘으면 지금 길이 굳어지는 쪽이에요.", True),
    ("story_blocks[174].text", "게이지 여섯 개를 나란히 놓으면 베팅을 깨는 쪽에서 바늘이 문턱 가장 앞까지 온 건 HYG/IEF예요.",
     "게이지 여섯 개를 나란히 놓으면 HYG/IEF는 한 달 내내 문턱 쪽으로 움직였어요.", True),
    ("story_blocks[180].caption", "가장 가까운 갈림길은 신용 쪽 선 하나만 넘어도 열리는 스트레스 갈래예요.", "스트레스 갈래는 신용 쪽 선 하나만 넘어도 열려요.", False),
    ("story_blocks[181].text", "가장 가까운 갈림길은 스트레스 쪽이에요. 신용 쪽 선 세 개 가운데 하나만 먼저 넘어도 이 길이 열려요. 그리고 그 셋 중 맨 앞에 서 있는 게 HYG/IEF예요.",
     f"스트레스 갈래는 신용 쪽 선 세 개 가운데 하나만 먼저 넘어도 열려요. 그 셋 가운데 HYG/IEF는 {MONTH}.", False),
    ("story_blocks[237].text", " 베팅을 깨는 쪽 경계선 가운데 지금 가장 가까운 선이에요.", "", True),
    ("story_blocks[237].text", "넓어졌지만[5], 경계선까지 남은 거리로 보면 체온계 비율이 먼저 울릴 가능성이 커요.",
     "넓어졌어요[5]. 두 선은 평소 움직이는 폭이 달라서, 어느 쪽이 먼저 울릴지는 남은 퍼센트로 가리지 않아요.", False),
    ("story_blocks[239].rows[0][1]", "· 베팅을 깨는 쪽 가장 가까운 경계", "· 매일 보는 신용 경계", True),
    ("story_blocks[239].caption", "베팅을 깨는 쪽에서 지금 가장 가까운 경계는 HYG/IEF 0.795이고,", "매일 보는 신용 경계는 HYG/IEF 0.795이고,", True),
]


def parse(path):
    return [int(x) if x.isdigit() else x for x in re.findall(r"[^.\[\]]+", path)]


def get_parent(doc, path):
    keys = parse(path)
    node = doc
    for k in keys[:-1]:
        node = node[k]
    return node, keys[-1]


q = json.load(open(QP, encoding="utf-8"))
lock_before = qe.compute_lock_sha256(q)
assert lock_before == q["meta"]["lock_sha256"], "잠금이 이미 맞지 않아요"
log = []
for path, old, new, in13 in EDITS:
    par, k = get_parent(q, path)
    cur = par[k]
    n = cur.count(old)
    if n != 1:
        print(f"[중단] {path}: 바꿀 부분이 {n}번 나와요 → 아무것도 쓰지 않아요\n  {old}")
        sys.exit(1)
    par[k] = cur.replace(old, new)
    log.append({"key": path, "before": old, "after": new, "requested_by": TAG + (" · 13곳" if in13 else " · 13곳 밖 같은 최상급")})

g = q["story_blocks"][173]
gi = next(i for i, x in enumerate(g.get("gauges") or []) if x.get("nearest"))
g["gauges"][gi].pop("nearest")
log.append({"key": f"story_blocks[173].gauges[{gi}].nearest", "before": True, "after": None,
            "requested_by": TAG + " · 게이지 '가장 가까움' 표시(분기 파일에 적힌 칸 · 엔진 계산 아님)"})

left = []
txt = json.dumps({k: v for k, v in q.items() if k not in ("meta",) and not k.startswith("review_")}, ensure_ascii=False)
for w in ("가장 가까", "베팅을 깨는 쪽", "맨 앞에 서", "가장 먼저 시험", "먼저 울릴 가능성"):
    if w in txt:
        left.append(w)

lock_after = qe.compute_lock_sha256(q)
if lock_after != lock_before:
    print("[중단] 잠금 해시가 바뀌어요 → 쓰지 않아요")
    sys.exit(1)
q["meta"].setdefault("text_corrections", []).append({
    "date": dt.date.today().isoformat(), "revision": q["meta"]["revision"],
    "note": "v2.1 문장 정정: 서로 다른 지표 거리를 퍼센트로 비교하던 표현 삭제(최상급 '가장 가까운' 등). 조건·숫자·잠금은 그대로.",
    "by": "dongin_decisions3_20261214.md 1장", "changes": len(log),
})
json.dump(q, open(QP, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
ct = json.load(open(CT, encoding="utf-8"))
ct["changes"].extend(log)
ct.setdefault("notes", []).append(f"{dt.date.today().isoformat()} decisions3 1장: 문장 정정 {len(log)}건(13곳 + 같은 최상급 6곳 + 게이지 표시 1칸). 잠금 {lock_after[:12]} 그대로.")
json.dump(ct, open(CT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"OK 문장 정정 {len(log)}건 · 잠금 {lock_after[:12]} 그대로 · 남은 낱말 {left}")
