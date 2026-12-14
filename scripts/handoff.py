"""주간 → 데일리 넘김 (scripts/handoff.py · 2026-12-14 · 지시서 handoff_flowlog_20261214 가장)

주간판이 고정 형식(`weekly_handoff`)으로 넘긴 예측·후보·업종을 데일리가 매일 Python으로만 잰다(토큰 0).
  - 정리(normalize_handoff): level_source 없는 항목 빼기 · 같은 판 중복 · 온도계·지표는 context로 · 후보 5개 상한(가-1·3-2·3-3·3-4)
  - 교체(apply_handoff): 새 판이 '지금 후보'를 통째로 대신 · 지난 후보는 상태별로 닫거나 관찰을 이어 감 · 같은 종목은 기록 하나(가-3-3·3-4)
  - 측정(measure): 예측 쪽·거리·남은 거래일, 후보 다섯 단계 상태(Python이 정함), 업종 확인 숫자 → facts.handoff_today (가-2·3-1)
상태 파일: data/weekly_handoff.json(넘김·추적 기록) · data/weekly_track.json(매일 기록·주마다 묶음별 종목 수).
판정관 입력에는 주간의 결론·이유가 들어가지 않는다: 깨짐선을 처음 깬 종목의 이름과 Python 숫자만 handoff_pullback_candidates로 넘긴다.
"""
import copy
import datetime as dt
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
HANDOFF_PATH = os.path.join(DATA_DIR, "weekly_handoff.json")
TRACK_PATH = os.path.join(DATA_DIR, "weekly_track.json")

# 임시값과 근거(reason_kind) — 공통 원칙: 숫자마다 근거
MAX_CANDIDATES = 5      # user_constraint: 사용자는 한 번에 3종목쯤 보유 → 고를 여지 + 매일 다 읽을 크기(가-3-3, 임시값)
MAX_SECTORS = 3         # structure: 지시서 가-1
MAX_CONTEXT = 3         # structure: 지시서 가-3-2
CONFIRM_DAYS = 2        # consistency: 작업대 선 확정(line_judge.CONFIRM_DAYS)과 같은 2거래일
OBSERVE_DAYS = 20       # consistency: 추적 창 20거래일과 같음
TYPICAL_DAY_OBS = 756   # consistency: 동인 지도 '보통 한 달 움직임'과 같은 3년 창(1일 변화로)
TRACK_KEEP_DAYS = 130   # consistency: 사각지대 장부 보관과 같음
LEVEL_SOURCE_KINDS = ("event", "history", "structure", "consistency")
WEAKENED_KINDS = ("leg_hit", "burden")   # 판정관 판독 중 '근거가 약해진 하락'(다리를 건드림 · 지속형 짐)
OPPORTUNITY_KINDS = ("transient",)        # '기회'로 읽을 수 있는 판독(일시적 재료 · 1차 출처)

STATE_KR = {"alive": "살아 있음", "warn": "깨짐 경고", "observing": "깨짐 관찰", "returned": "복귀", "confirmed_broken": "깨짐 확정"}
GROUP_KR = {"current": "지금 후보", "observing": "깨짐 관찰", "await_decision": "복귀 · 다음 주간판 결정 대기", "closed": "지난 후보"}
SIDE_KR = {"right": "맞는 쪽", "wrong": "틀리는 쪽"}

# 미국 증시 휴장일(남은 거래일 계산용 · NYSE 공지 기준)
US_HOLIDAYS = {
    "2026-11-26", "2026-12-25", "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31",
    "2027-06-18", "2027-07-05", "2027-09-06", "2027-11-25", "2027-12-24",
}
INDICATOR_SYMS = {"VIX", "US02Y", "US10Y", "US30Y", "US05Y", "DXY", "TNX", "BAMLH0A0HYM2", "ICSA", "WTI", "BRENT"}
INDICATOR_GROUP_HINTS = ("거시", "선물", "지표")


# ---------------------------------------------------------------- 공용
def load_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = f"{path}.tmp.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _f(v):
    try:
        x = float(v)
        return x if x == x else None
    except (TypeError, ValueError):
        return None


def trading_days_between(start: str, end: str) -> int:
    """start 다음 날부터 end까지(end 포함) 미국 거래일 수. end <= start면 0."""
    if not start or not end or end <= start:
        return 0
    d, e, n = dt.date.fromisoformat(start), dt.date.fromisoformat(end), 0
    while d < e:
        d += dt.timedelta(days=1)
        if d.weekday() < 5 and d.isoformat() not in US_HOLIDAYS:
            n += 1
    return n


def empty_doc():
    return {"version": 1, "updated": None, "handoff": None, "warnings": [], "tracks": {}, "pred_sides": {},
            "sector_sides": {}, "last_measured": None, "boards": []}


def empty_track_doc():
    return {"version": 1, "daily": [], "weekly_counts": []}


# ---------------------------------------------------------------- 분류: 온도계·지표 (가-3-2)
def is_indicator(t: str, universe: dict = None) -> bool:
    t = str(t or "").upper()
    if not t:
        return False
    if "/" in t or t.startswith("^") or t.endswith("=F") or t.endswith("=X") or t in INDICATOR_SYMS:
        return True
    g = str(((universe or {}).get(t) or {}).get("group") or "")
    return any(h in g for h in INDICATOR_GROUP_HINTS)


def thermometer_set(ledger: dict = None, universe: dict = None, extra=None) -> set:
    out = {str(j.get("symbol") or "").upper() for j in ((ledger or {}).get("stock_role_judgments") or [])
           if j.get("role_verdict") == "THERMOMETER"}
    for t, meta in (universe or {}).items():
        if "온도계" in str((meta or {}).get("group") or ""):
            out.add(str(t).upper())
    out |= {str(x).upper() for x in (extra or [])}
    out.discard("")
    return out


# ---------------------------------------------------------------- 근거 칸 (가-1)
def valid_level_source(ls, line_ids=None) -> bool:
    if isinstance(ls, str):
        return bool(ls.strip()) and (line_ids is None or ls.strip() in line_ids)
    if isinstance(ls, dict):
        return ls.get("kind") in LEVEL_SOURCE_KINDS and bool(str(ls.get("text") or "").strip())
    return False


def level_source_key(ls) -> str:
    if isinstance(ls, str):
        return "line:" + ls.strip()
    if isinstance(ls, dict):
        return f"{ls.get('kind')}:" + re.sub(r"\s+", "", str(ls.get("text") or ""))
    return ""


def level_source_text(ls) -> str:
    if isinstance(ls, str):
        return f"작업대 선 {ls}"
    if isinstance(ls, dict):
        return str(ls.get("text") or "")
    return ""


SERIES_RE = re.compile(r"^\s*([A-Za-z0-9_.^=\-]+)(?:\s*/\s*([A-Za-z0-9_.^=\-]+))?\s+(\d+)\s*(?:일|D|d)\s*$")


def parse_series(series: str):
    m = SERIES_RE.match(str(series or ""))
    if not m:
        return None
    return {"a": m.group(1).upper(), "b": (m.group(2) or "").upper() or None, "n": int(m.group(3))}


# ---------------------------------------------------------------- 1) 정리
def normalize_handoff(raw: dict, ledger: dict = None, line_ids=None, thermo=None, universe=None, bars_map=None):
    """주간판 weekly_handoff를 검사기 규칙대로 정리해요. 돌려주는 값: (정리된 넘김, 경고 목록). 발행은 막지 않아요."""
    raw = raw or {}
    warns = []
    thermo = thermo if thermo is not None else thermometer_set(ledger, universe)
    out = {"asof": raw.get("asof"), "valid_until": raw.get("valid_until"),
           "kind": raw.get("kind") or "full", "sectors": [], "candidates": [], "context": [], "predictions": [],
           "dropped": []}

    # 업종 (최대 3 · Python이 매일 잴 수 있는 시계열만)
    for s in (raw.get("sectors") or []):
        chk = (s or {}).get("check") or {}
        ps = parse_series(chk.get("series"))
        name = (s or {}).get("name") or chk.get("series")
        if not ps or chk.get("op") not in (">=", "<=") or _f(chk.get("value")) is None:
            warns.append(f"업종 '{name}': 매일 잴 수 있는 check(series 'A/B N일' · op · value)가 아니라 뺐어요")
            continue
        _nodes = _taxonomy_nodes()
        if bars_map is not None and ((ps["a"] not in bars_map and ps["a"] not in _nodes) or (ps["b"] and ps["b"] not in bars_map and ps["b"] not in _nodes)):
            warns.append(f"업종 '{name}': {chk.get('series')}의 시세가 없어 Python이 잴 수 없어 뺐어요")
            continue
        if not chk.get("reason_kind"):
            warns.append(f"업종 '{name}': 숫자 {chk.get('value')}에 근거(reason_kind)가 없어 뺐어요")
            continue
        if len(out["sectors"]) >= MAX_SECTORS:
            warns.append(f"업종 '{name}': 최대 {MAX_SECTORS}개를 넘어 뺐어요")
            continue
        out["sectors"].append({"name": name, "why": s.get("why"), "check": dict(chk)})

    # 후보 (최대 5 · 같은 판 중복 · 온도계·지표는 context로)
    seen = set()
    moved = []
    for c in (raw.get("candidates") or []):
        t = str((c or {}).get("ticker") or "").upper().strip()
        if not t:
            continue
        if t in seen:
            warns.append(f"후보 {t}: 같은 판에 두 번 있어 첫 항목만 남겼어요")
            continue
        if t in thermo or is_indicator(t, universe):
            moved.append({"ticker": t, "why": c.get("why"), "moved_from": "candidates"})
            warns.append(f"후보 {t}: {'온도계' if t in thermo else '지표'}라 깨짐 규칙을 쓰지 않아 context로 옮겼어요")
            seen.add(t)
            continue
        ref, brk = (c.get("ref") or {}), (c.get("break") or {})
        bad = []
        if _f(ref.get("price")) is None or not valid_level_source(ref.get("level_source"), line_ids):
            bad.append("기준선")
        if _f(brk.get("price")) is None or not valid_level_source(brk.get("level_source"), line_ids):
            bad.append("깨짐선")
        if bad:
            warns.append(f"후보 {t}: {'·'.join(bad)}에 근거(level_source: 사용자 선 id 또는 kind·text)가 없어 그 항목만 뺐어요")
            continue
        seen.add(t)
        if len(out["candidates"]) >= MAX_CANDIDATES:
            warns.append(f"후보 {t}: 지금 후보는 {MAX_CANDIDATES}개까지라 주간판 순서대로 앞 {MAX_CANDIDATES}개만 남겼어요")
            continue
        out["candidates"].append({"ticker": t, "why": c.get("why"),
                                  "ref": {"price": _f(ref.get("price")), "level_source": ref.get("level_source")},
                                  "break": {"price": _f(brk.get("price")), "level_source": brk.get("level_source")}})

    # context (최대 3 · 후보와 겹치면 후보로 남기고 context에서 지움)
    cand_t = {c["ticker"] for c in out["candidates"]}
    cseen = set()
    for c in list(raw.get("context") or []) + moved:
        t = str((c or {}).get("ticker") or "").upper().strip()
        if not t or t in cseen:
            continue
        if t in cand_t:
            warns.append(f"context {t}: 후보에도 있어 후보로 남기고 context에서 지웠어요")
            continue
        if len(out["context"]) >= MAX_CONTEXT:
            warns.append(f"context {t}: 최대 {MAX_CONTEXT}개를 넘어 뺐어요")
            continue
        cseen.add(t)
        out["context"].append({"ticker": t, "why": c.get("why"), **({"moved_from": c["moved_from"]} if c.get("moved_from") else {})})

    # 예측 (장부에 이미 있는 check 형식 예측 id만)
    wp = {p.get("id"): p for p in ((ledger or {}).get("weekly_predictions") or []) if p.get("id")}
    for pid in (raw.get("predictions") or []):
        p = wp.get(pid)
        if not p or not isinstance(p.get("check"), dict) or _f((p.get("check") or {}).get("target")) is None:
            warns.append(f"예측 {pid}: 장부에 check 형식으로 없어 뺐어요")
            continue
        if pid not in out["predictions"]:
            out["predictions"].append(pid)

    for d in (raw.get("dropped") or []):
        if isinstance(d, dict) and d.get("ticker"):
            out["dropped"].append({"ticker": str(d["ticker"]).upper(), "reason": d.get("reason")})
    if not out["candidates"] and not out["sectors"] and out["predictions"] and out["kind"] == "full":
        out["kind"] = "predictions_only"
    return out, warns


def auto_predictions_only(ledger: dict, asof: str = None):
    """12/11 주간판처럼 weekly_handoff 블록이 없을 때: 장부의 진행 중 주간 예측으로 '예측만 있는 넘김'을 만든다(가-1)."""
    asof = asof or (ledger or {}).get("last_weekly_asof")
    if not asof:
        return None
    ids = [p["id"] for p in ((ledger or {}).get("weekly_predictions") or [])
           if p.get("id") and isinstance(p.get("check"), dict) and (p.get("status") or p.get("result")) == "진행 중"
           and (p.get("deadline") or p.get("expires") or "") >= asof]
    vu = (dt.date.fromisoformat(asof) + dt.timedelta(days=7)).isoformat()
    return {"asof": asof, "valid_until": vu, "kind": "predictions_only", "auto": True,
            "note": "주간판에 weekly_handoff 블록이 없어 장부의 진행 중 주간 예측으로 자동으로 만든 넘김(업종·후보 없음)",
            "sectors": [], "candidates": [], "context": [], "predictions": ids, "dropped": []}


# ---------------------------------------------------------------- 2) 교체 · 같은 종목 합치기
def _new_track(c: dict, asof: str) -> dict:
    return {"ticker": c["ticker"], "group": "current", "state": "alive", "label": STATE_KR["alive"],
            "ref": c["ref"], "break": c["break"], "why": c.get("why"),
            "first_listed": asof, "last_listed": asof, "weeks_listed": 1, "listed_asofs": [asof],
            "line_history": [], "below_streak": 0, "above_streak": 0, "obs_days": 0,
            "warn_date": None, "observe_date": None, "returned_date": None, "confirmed_date": None,
            "break_verdict": None, "weakened": False, "relisted": None, "lowered_breaks": [], "closed": None,
            "pre_warn_state": "alive", "recompute_from": asof, "last_date": asof, "state_log": [], "last_touch_date": None}


def apply_handoff(doc: dict, handoff: dict, warns: list = None):
    """새 주간판의 넘김을 적용해요(교체). 같은 종목은 기록 하나를 이어 쓰고, 지난 후보는 상태별로 닫거나 관찰을 이어 가요."""
    warns = warns if warns is not None else []
    doc = doc if isinstance(doc, dict) else empty_doc()
    tracks = doc.setdefault("tracks", {})
    asof = handoff.get("asof")
    new_t = []
    prev_asof = (doc.get("handoff") or {}).get("asof")
    for c in handoff.get("candidates") or []:
        t = c["ticker"]
        tr = tracks.get(t)
        if tr is None:
            tracks[t] = _new_track(c, asof)
            new_t.append(t)
            continue
        old_brk = (tr.get("break") or {}).get("price")
        new_brk = (c.get("break") or {}).get("price")
        grp = tr.get("group")
        lowered = old_brk is not None and new_brk is not None and new_brk < old_brk
        broken = (grp in ("observing", "await_decision") or tr.get("state") == "observing"
                  or (grp == "closed" and (tr.get("closed") or {}).get("kind") == "confirmed_broken"))
        if broken:
            if lowered:
                if level_source_key(c["break"].get("level_source")) == level_source_key((tr.get("break") or {}).get("level_source")):
                    warns.append(f"후보 {t}: 깨진 뒤 깨짐선을 {old_brk}→{new_brk}로 낮춰 다시 올렸는데 근거가 옛 선과 같아 뺐어요(끼워 맞추기 의심)")
                    continue
                tr.setdefault("lowered_breaks", []).append({
                    "asof": asof, "old": old_brk, "new": new_brk, "reason": level_source_text(c["break"].get("level_source")),
                    "text": f"깨짐선을 낮춰 다시 올렸어요({old_brk} → {new_brk}, {level_source_text(c['break'].get('level_source'))})"})
            tr["relisted"] = {"asof": asof, "from_group": grp, "from_state": tr.get("state"), "label": "다시 올림"}
        else:
            tr["relisted"] = None
        if (tr.get("ref") or {}) != c["ref"] or (tr.get("break") or {}) != c["break"]:
            tr.setdefault("line_history", []).append({"asof": asof, "ref": tr.get("ref"), "break": tr.get("break")})
        consecutive = grp == "current" and prev_asof and tr.get("last_listed") == prev_asof
        tr["weeks_listed"] = int(tr.get("weeks_listed") or 0) + 1 if consecutive else 1
        tr.update({"ref": c["ref"], "break": c["break"], "why": c.get("why"), "group": "current", "last_listed": asof,
                   "closed": None, "recompute_from": asof, "last_date": asof})
        tr.setdefault("listed_asofs", []).append(asof)
        # 상태는 새 선으로 다시 계산(측정 때 asof까지 종가 2개를 새 깨짐선으로 다시 돌림)
        tr.update({"state": "alive", "label": STATE_KR["alive"], "below_streak": 0, "above_streak": 0, "obs_days": 0,
                   "pre_warn_state": "alive"})
        new_t.append(t)
    keep = set(new_t)
    dropped_reason = {d["ticker"]: d.get("reason") for d in (handoff.get("dropped") or [])}
    for t, tr in tracks.items():
        if t in keep or tr.get("group") == "closed":
            continue
        st = tr.get("state")
        if tr.get("group") == "current" and st == "observing":
            tr["group"] = "observing"
            tr["label"] = "깨진 뒤 지켜보는 중"
            continue
        if tr.get("group") == "observing":
            continue
        why = dropped_reason.get(t)
        if not why:
            warns.append(f"지난 후보 {t}: 새 판에서 빠졌는데 뺀 이유(dropped)가 없어요")
        tr["group"] = "closed"
        tr["closed"] = {"asof": asof, "kind": "replaced", "why": why, "state_at_close": st}
        tr["label"] = "교체됨"
    doc["handoff"] = handoff
    doc["warnings"] = warns
    doc.setdefault("boards", []).append({"asof": asof, "kind": handoff.get("kind"), "candidates": new_t,
                                         "predictions": list(handoff.get("predictions") or []),
                                         "sectors": [s.get("name") for s in handoff.get("sectors") or []]})
    return doc, warns


# ---------------------------------------------------------------- 3) 다섯 단계 상태 (Python이 정함)
def _label(tr):
    st, grp = tr.get("state"), tr.get("group")
    if st == "returned":
        if grp == "await_decision":
            return GROUP_KR["await_decision"]
        return "가격은 복귀, 근거는 약해진 채" if tr.get("weakened") else "복귀(휩쏘였음)"
    if st == "observing":
        return "깨진 뒤 지켜보는 중"
    return STATE_KR.get(st, st)


def step_state(tr: dict, d: str, close: float) -> list:
    """하루 종가로 상태를 한 칸 옮겨요. 돌려주는 값: 이날 바뀐 상태 [(from, to)]."""
    brk = (tr.get("break") or {}).get("price")
    if brk is None or close is None:
        return []
    below = close < brk
    s0 = s = tr.get("state") or "alive"
    if s in ("alive", "returned"):
        if below:
            tr["pre_warn_state"] = s
            s = "warn"
            tr["below_streak"] = 1
            tr["warn_date"] = d
    elif s == "warn":
        if below:
            tr["below_streak"] = int(tr.get("below_streak") or 0) + 1
            if tr["below_streak"] >= CONFIRM_DAYS:
                s = "observing"
                tr["observe_date"] = d
                tr["obs_days"] = 1
                tr["above_streak"] = 0
        else:
            s = tr.get("pre_warn_state") or "alive"
            tr["below_streak"] = 0
    elif s == "observing":
        tr["above_streak"] = 0 if below else int(tr.get("above_streak") or 0) + 1
        if tr["above_streak"] >= CONFIRM_DAYS:
            s = "returned"
            tr["returned_date"] = d
            tr["below_streak"] = 0
            if tr.get("group") == "observing":
                tr["group"] = "await_decision"
        else:
            tr["obs_days"] = int(tr.get("obs_days") or 0) + 1
            if tr["obs_days"] >= OBSERVE_DAYS:
                s = "confirmed_broken"
                tr["confirmed_date"] = d
                tr["group"] = "closed"
                tr["closed"] = {"asof": d, "kind": "confirmed_broken", "why": f"깨짐 관찰 {OBSERVE_DAYS}거래일 동안 복귀 없음",
                                "state_at_close": "observing"}
    tr["state"] = s
    tr["label"] = _label(tr)
    if s != s0:
        tr.setdefault("state_log", []).append({"date": d, "from": s0, "to": s})
        return [(s0, s)]
    return []


def _bars_upto(bars, d):
    return [b for b in (bars or []) if (b.get("time") or "")[:10] <= d and _f(b.get("close")) is not None]


def run_track(tr: dict, bars: list, market_date: str) -> list:
    """기록이 마지막으로 잰 날 다음부터 market_date까지 종가를 차례로 넣어요. 새 선이면 먼저 asof까지 종가 2개로 다시 계산해요."""
    changes = []
    if not bars:
        return changes
    rf = tr.pop("recompute_from", None)
    if rf:
        hist = _bars_upto(bars, rf)[-CONFIRM_DAYS:]
        tr.update({"state": "alive", "below_streak": 0, "above_streak": 0, "obs_days": 0, "pre_warn_state": "alive"})
        n0 = len(tr.setdefault("state_log", []))
        for b in hist:
            step_state(tr, b["time"][:10], _f(b["close"]))
        del tr["state_log"][n0:]  # 새 선으로 다시 계산한 과거는 오늘의 사건이 아님
        tr["baseline_state"] = tr["state"]
        tr["last_date"] = rf
    last = tr.get("last_date") or ""
    for b in bars:
        d = (b.get("time") or "")[:10]
        if d <= last or d > market_date or _f(b.get("close")) is None:
            continue
        if tr.get("group") == "closed":
            break
        for fr, to in step_state(tr, d, _f(b["close"])):
            changes.append({"date": d, "from": fr, "to": to})
        tr["last_date"] = d
    return changes


# ---------------------------------------------------------------- 4) 측정
def typical_day_move(bars: list, adverse: str, market_date: str):
    """'보통 하루 움직임': 지난 3년 1거래일 변화(%) 중 나쁜 방향 상위 20% 경계(동인 지도와 같은 계산 · index int(0.8×(n−1)))."""
    cl = [_f(b["close"]) for b in _bars_upto(bars, market_date)][-(TYPICAL_DAY_OBS + 1):]
    ch = []
    for a, b in zip(cl[:-1], cl[1:]):
        if a:
            r = (b / a - 1) * 100.0
            ch.append(-r if adverse == "down" else r)
    if len(ch) < 60:
        return None, len(ch)
    srt = sorted(ch)
    return round(srt[int(0.8 * (len(srt) - 1))], 4), len(ch)


def _ret_n(bars, n, market_date):
    b = _bars_upto(bars, market_date)
    if len(b) <= n or not _f(b[-1 - n]["close"]):
        return None
    return (_f(b[-1]["close"]) / _f(b[-1 - n]["close"]) - 1) * 100.0


def _taxonomy_nodes():
    """업종 계층 지도 마디 id(예: L3_SEC_NETWORK) — 주간 넘김 check.series에 쓸 수 있어요(peer_basket v2 3장)."""
    try:
        import decompose as _dc
        return {n["id"] for n in ((_dc.load_taxonomy() or {}).get("nodes") or [])}
    except Exception:
        return set()


def _series_ret(sym, n, bars_map, market_date):
    if sym in _taxonomy_nodes() and sym not in (bars_map or {}):
        import decompose as _dc
        return _dc.node_return(_dc.load_taxonomy(), sym, bars_map, n, market_date)
    return _ret_n((bars_map or {}).get(sym), n, market_date)


def sector_value(chk: dict, bars_map: dict, market_date: str):
    ps = parse_series(chk.get("series"))
    if not ps:
        return None
    ra = _series_ret(ps["a"], ps["n"], bars_map, market_date)
    if ra is None:
        return None
    if ps["b"]:
        rb = _series_ret(ps["b"], ps["n"], bars_map, market_date)
        return None if rb is None else round(ra - rb, 2)
    return round(ra, 2)


def _vt_mult(bars, market_date, n=20):
    b = _bars_upto(bars, market_date)
    if len(b) < n + 1:
        return None, None
    vt = [(_f(x["close"]) or 0) * (x.get("volume") or 0) for x in b]
    base = sum(vt[-(n + 1):-1]) / n
    return round(vt[-1] / 1e6, 1), (round(vt[-1] / base, 2) if base else None)


def ingest_verdicts(doc: dict, judge_doc: dict):
    """판정관 판독을 '깨짐선을 처음 깬 날'의 판독으로 붙여요(복귀 때 '근거는 약해진 채' 표시용)."""
    if not isinstance(judge_doc, dict):
        return 0
    jd = judge_doc.get("asof")
    n = 0
    for v in judge_doc.get("pullback_verdicts") or []:
        t = str(v.get("ticker") or "").upper()
        tr = (doc.get("tracks") or {}).get(t)
        if not tr or not tr.get("warn_date") or tr.get("warn_date") != jd:
            continue
        tr["break_verdict"] = {"date": jd, "reason_kind": v.get("reason_kind"), "verdict": v.get("verdict"),
                               "source": v.get("source"), "reason": (v.get("reason") or "")[:300]}
        tr["weakened"] = v.get("reason_kind") in WEAKENED_KINDS
        tr["label"] = _label(tr)
        n += 1
    return n


def measure(doc: dict, ledger: dict, bars_map: dict, market_date: str, judge_doc: dict = None):
    """오늘의 넘김 측정 → (handoff_today, 오늘 기록 한 줄). doc(추적 기록)을 고쳐요."""
    doc = doc if isinstance(doc, dict) else empty_doc()
    ho = doc.get("handoff") or {}
    prev_measured = doc.get("last_measured")
    if judge_doc:
        ingest_verdicts(doc, judge_doc)
    wp = {p.get("id"): p for p in ((ledger or {}).get("weekly_predictions") or [])}
    preds, cands, secs, events = [], [], [], []

    for pid in ho.get("predictions") or []:
        p = wp.get(pid)
        if not p:
            continue
        chk = p.get("check") or {}
        t = str(p.get("target_symbol") or p.get("ticker") or "").upper()
        bars = _bars_upto(bars_map.get(t), market_date)
        tgt, op = _f(chk.get("target")), chk.get("op")
        deadline = p.get("deadline") or p.get("expires")
        row = {"id": pid, "ticker": t, "claim": p.get("claim"), "op": op, "target": tgt, "deadline": deadline,
               "status": p.get("status")}
        if not bars or tgt is None or op not in (">=", "<="):
            row["error"] = "시세 또는 check 없음"
            preds.append(row)
            continue
        close = _f(bars[-1]["close"])
        right = close >= tgt if op == ">=" else close <= tgt
        side = "right" if right else "wrong"
        cushion = (close - tgt) / close * 100.0 if op == ">=" else (tgt - close) / close * 100.0
        typ, nobs = typical_day_move(bars, "down" if op == ">=" else "up", market_date)
        prev = (doc.setdefault("pred_sides", {}).get(pid) or {})
        changed = bool(prev.get("side")) and prev.get("side") != side and prev.get("date") != bars[-1]["time"][:10]
        expiry = deadline == market_date
        row.update({"close": round(close, 2), "close_date": bars[-1]["time"][:10],
                    "distance_pct": round(cushion, 2), "typical_day_pct": typ, "typical_obs": nobs,
                    "distance_days": (round(cushion / typ, 2) if typ else None),
                    "remaining_trading_days": trading_days_between(market_date, deadline),
                    "side": side, "side_kr": SIDE_KR[side], "prev_side": prev.get("side"), "side_changed": changed,
                    "expiry_today": expiry})
        if changed:
            events.append({"kind": "prediction_side_flip", "id": pid, "ticker": t,
                           "text": f"{t} 주간 예측이 {SIDE_KR.get(prev.get('side'))}에서 {SIDE_KR[side]}으로 넘어갔어요(종가 {round(close, 2)} · 기준 {op} {tgt})"})
        if expiry:
            events.append({"kind": "prediction_expiry", "id": pid, "ticker": t,
                           "text": f"{t} 주간 예측 만기일이에요(종가 {round(close, 2)} · 기준 {op} {tgt} · 오늘 {SIDE_KR[side]})"})
        doc["pred_sides"][pid] = {"side": side, "date": bars[-1]["time"][:10]}
        preds.append(row)

    for t, tr in sorted((doc.get("tracks") or {}).items()):
        if tr.get("group") == "closed" and (tr.get("closed") or {}).get("asof", "") < (prev_measured or market_date):
            continue
        bars = bars_map.get(t) or []
        prior_state = tr.get("state")
        changes = run_track(tr, bars, market_date) if tr.get("group") != "closed" or tr.get("recompute_from") else []
        b = _bars_upto(bars, market_date)
        last = b[-1] if b else None
        close = _f(last["close"]) if last else None
        ref, brk = (tr.get("ref") or {}).get("price"), (tr.get("break") or {}).get("price")
        touched = bool(last and ref is not None and _f(last.get("low")) is not None and _f(last.get("high")) is not None
                       and _f(last["low"]) <= ref <= _f(last["high"]))
        touch_event = touched and tr.get("last_touch_date") != (b[-2]["time"][:10] if len(b) > 1 else None) and last["time"][:10] == market_date
        if touched and last:
            tr["last_touch_date"] = last["time"][:10]
        vt_m, vt_x = _vt_mult(bars, market_date)
        new_changes = [c for c in changes if not prev_measured or c["date"] > prev_measured]
        first_break_today = any(c["to"] == "warn" and c["date"] == market_date for c in new_changes)
        row = {"ticker": t, "group": tr.get("group"), "group_kr": GROUP_KR.get(tr.get("group")),
               "state": tr.get("state"), "state_kr": STATE_KR.get(tr.get("state")), "label": tr.get("label"),
               "prev_state": prior_state, "changes": new_changes, "close": round(close, 2) if close else None,
               "close_date": last["time"][:10] if last else None,
               "ref": tr.get("ref"), "break": tr.get("break"),
               "distance_ref_pct": round((close / ref - 1) * 100.0, 2) if (close and ref) else None,
               "distance_break_pct": round((close / brk - 1) * 100.0, 2) if (close and brk) else None,
               "touched_ref": touched, "first_break_close": first_break_today,
               "value_traded_musd": vt_m, "value_traded_mult20": vt_x,
               "weeks_listed": tr.get("weeks_listed"), "relisted": tr.get("relisted"),
               "lowered_breaks": tr.get("lowered_breaks") or [], "obs_days": tr.get("obs_days"),
               "break_verdict": tr.get("break_verdict"), "weakened": tr.get("weakened"),
               "why": tr.get("why"), "closed": tr.get("closed")}
        for c in new_changes:
            if c["to"] in ("warn", "observing", "returned", "confirmed_broken"):
                events.append({"kind": "candidate_state", "ticker": t, "date": c["date"], "to": c["to"],
                               "text": f"{t} 후보가 {STATE_KR[c['to']]}로 바뀌었어요({c['date']} · 깨짐선 {brk} · 지금 표시 '{tr.get('label')}')"})
        if touch_event:
            events.append({"kind": "candidate_touch_ref", "ticker": t,
                           "text": f"{t}가 기준선 {ref}에 닿았어요(장중 {last.get('low')}~{last.get('high')} · 종가 {round(close, 2)})"})
        cands.append(row)

    for s in ho.get("sectors") or []:
        chk = s.get("check") or {}
        v = sector_value(chk, bars_map, market_date)
        if v is None:
            secs.append({"name": s.get("name"), "series": chk.get("series"), "error": "잴 수 없음"})
            continue
        right = v >= _f(chk["value"]) if chk.get("op") == ">=" else v <= _f(chk["value"])
        side = "right" if right else "wrong"
        prev = (doc.setdefault("sector_sides", {}).get(s.get("name")) or {})
        flipped = bool(prev.get("side")) and prev.get("side") != side and prev.get("date") != market_date
        if flipped:
            events.append({"kind": "sector_flip", "name": s.get("name"),
                           "text": f"업종 '{s.get('name')}' 확인 숫자가 뒤집혔어요({chk.get('series')} {v:+.2f} · 기준 {chk.get('op')} {chk.get('value')})"})
        doc["sector_sides"][s.get("name")] = {"side": side, "date": market_date}
        secs.append({"name": s.get("name"), "series": chk.get("series"), "op": chk.get("op"), "value": _f(chk.get("value")),
                     "current": v, "side": side, "side_kr": SIDE_KR[side], "flipped": flipped,
                     "reason_kind": chk.get("reason_kind"), "reason": chk.get("reason")})

    groups = {g: sorted(t for t, tr in (doc.get("tracks") or {}).items() if tr.get("group") == g)
              for g in ("current", "observing", "await_decision")}
    lowered_notes = [f"{t}: {lb['text']}" for t, tr in (doc.get("tracks") or {}).items()
                     if tr.get("group") != "closed" for lb in (tr.get("lowered_breaks") or []) if lb.get("asof") == ho.get("asof")]
    today = {
        "asof": ho.get("asof"), "valid_until": ho.get("valid_until"), "kind": ho.get("kind"), "auto": bool(ho.get("auto")),
        "market_date": market_date, "predictions": preds, "candidates": cands, "sectors": secs,
        "context": ho.get("context") or [], "events": events, "has_event": bool(events),
        "groups": groups, "lowered_notes": lowered_notes, "warnings": doc.get("warnings") or [],
        "rule": "has_event가 false면 넘김 문단을 쓰지 않아요. 상태(깨짐·복귀)는 Python이 정하고, '왜'는 판정관 판독과 Python 숫자로만 써요.",
    }
    doc["last_measured"] = market_date
    doc["updated"] = market_date
    rec = {"market_date": market_date, "handoff_asof": ho.get("asof"), "kind": ho.get("kind"),
           "predictions": [{k: r.get(k) for k in ("id", "ticker", "close", "side", "distance_pct", "distance_days", "remaining_trading_days")} for r in preds],
           "candidates": [{k: r.get(k) for k in ("ticker", "group", "state", "close", "distance_break_pct", "value_traded_mult20", "touched_ref")} for r in cands],
           "sectors": [{k: r.get(k) for k in ("name", "current", "side")} for r in secs],
           "events": [e["kind"] + ":" + str(e.get("ticker") or e.get("name") or "") for e in events],
           "group_counts": {g: len(v) for g, v in groups.items()}}
    return today, rec


def record_track(track_doc: dict, rec: dict, ho_asof: str = None):
    track_doc = track_doc if isinstance(track_doc, dict) else empty_track_doc()
    track_doc["daily"] = [d for d in track_doc.get("daily") or [] if d.get("market_date") != rec["market_date"]] + [rec]
    track_doc["daily"].sort(key=lambda d: d["market_date"])
    track_doc["daily"] = track_doc["daily"][-TRACK_KEEP_DAYS:]
    if ho_asof:
        wc = [w for w in track_doc.get("weekly_counts") or [] if w.get("asof") != ho_asof]
        wc.append({"asof": ho_asof, "as_of_market_date": rec["market_date"], **rec.get("group_counts", {})})
        track_doc["weekly_counts"] = sorted(wc, key=lambda w: w["asof"])
    return track_doc


def pullback_candidates(today: dict, bars_map: dict, market_date: str) -> list:
    """깨짐선 아래로 처음 종가를 낸 후보 → 판정관 눌림 판독 후보. 종목 이름과 Python 숫자만(주간의 결론·이유·선 값 없음)."""
    out = []
    spy = bars_map.get("SPY") or []
    s5 = _ret_n(spy, 5, market_date)
    for c in today.get("candidates") or []:
        if not c.get("first_break_close"):
            continue
        b = bars_map.get(c["ticker"]) or []
        r1, r5, r20 = (_ret_n(b, n, market_date) for n in (1, 5, 20))
        _, vx = _vt_mult(b, market_date)
        out.append({"ticker": c["ticker"], "asof": market_date,
                    "r1": None if r1 is None else round(r1, 2), "r5": None if r5 is None else round(r5, 2),
                    "r20": None if r20 is None else round(r20, 2),
                    "ex_spy_5d": None if (r5 is None or s5 is None) else round(r5 - s5, 2),
                    "value_traded_mult20": vx,
                    "needs_judge": ["이 종목 하락의 이유를 1차 출처로 찾아 넷(다리를 건드림·지속형 짐·일시적·찾지 못함) 중 하나로 나눔",
                                    "틀렸다고 볼 조건: 근거 있는 가격 자리 하나 + 다음 확인일"]})
    return out


# ---------------------------------------------------------------- 5) 화면 묶음(작업대 '주간 후보')
def bundle_view(doc: dict, ledger: dict = None) -> dict:
    """작업대 왼쪽 목록 '주간 후보' 묶음용. 닫힌 종목은 '지난 후보'로만."""
    doc = doc or {}
    rows = {}
    for t, tr in (doc.get("tracks") or {}).items():
        notes = [lb.get("text") for lb in tr.get("lowered_breaks") or []][-1:]
        if tr.get("relisted"):
            notes.append("다시 올림")
        if (tr.get("weeks_listed") or 0) >= 2 and tr.get("group") == "current":
            notes.append(f"연속 {tr['weeks_listed']}주째")
        rows[t] = {"group": tr.get("group"), "state": tr.get("state"), "label": tr.get("label"),
                   "ref": (tr.get("ref") or {}).get("price"), "break": (tr.get("break") or {}).get("price"),
                   "notes": notes, "closed": tr.get("closed")}
    sub = lambda g, st=None: sorted(t for t, r in rows.items() if r["group"] == g and (st is None or r["state"] in st))
    return {
        "asof": (doc.get("handoff") or {}).get("asof"), "updated": doc.get("updated"),
        "alive": sub("current", ("alive", "warn")),
        "observing": sorted(set(sub("current", ("observing",))) | set(sub("observing"))),
        "returned": sorted(set(sub("current", ("returned",))) | set(sub("await_decision"))),
        "past": sub("closed"),
        "rows": rows,
        "predictions": [{"id": p.get("id"), "ticker": str(p.get("target_symbol") or p.get("ticker") or "").upper(),
                         "op": (p.get("check") or {}).get("op"), "target": (p.get("check") or {}).get("target"),
                         "deadline": p.get("deadline") or p.get("expires"), "status": p.get("status")}
                        for p in ((ledger or {}).get("weekly_predictions") or [])
                        if p.get("id") in set((doc.get("handoff") or {}).get("predictions") or [])],
    }


def weekly_review(doc: dict, track_doc: dict, week_end: str) -> dict:
    """주간 자기 채점용 Python 표(가-3-1 5번): 지난 넘김의 결과(깨짐·쪽 바뀜·만기 쪽·깨짐선 낮춤·결정 대기).
    다음 주간판 첫 장은 이 표를 나열하지 않고 '틀린 이유의 해석'으로 시작한다."""
    doc = doc or {}
    ho = doc.get("handoff") or {}
    ho_asof = ho.get("asof")
    days = [d for d in (track_doc or {}).get("daily") or [] if (d.get("handoff_asof") == ho_asof and d.get("market_date") <= week_end)]
    preds = {}
    for d in days:
        for p in d.get("predictions") or []:
            e = preds.setdefault(p["id"], {"id": p["id"], "ticker": p.get("ticker"), "sides": [], "last": None})
            if p.get("side"):
                e["sides"].append(p["side"])
            e["last"] = p
    pred_rows = [{"id": k, "ticker": v["ticker"], "final_side": (v["last"] or {}).get("side"),
                  "final_close": (v["last"] or {}).get("close"), "side_flips": sum(1 for a, b in zip(v["sides"], v["sides"][1:]) if a != b),
                  "days_wrong_side": v["sides"].count("wrong"), "days": len(v["sides"])} for k, v in preds.items()]
    cand_rows = []
    for t, tr in (doc.get("tracks") or {}).items():
        if ho_asof not in (tr.get("listed_asofs") or []):
            continue
        log = [x for x in tr.get("state_log") or [] if x.get("date", "") > (ho_asof or "") and x.get("date", "") <= week_end]
        cand_rows.append({"ticker": t, "state_now": tr.get("state"), "label": tr.get("label"), "group": tr.get("group"),
                          "transitions": log, "touched_ref_last": tr.get("last_touch_date"),
                          "break_verdict": tr.get("break_verdict"), "weeks_listed": tr.get("weeks_listed"),
                          "lowered_breaks": [lb for lb in tr.get("lowered_breaks") or [] if lb.get("asof") == ho_asof],
                          "relisted": tr.get("relisted")})
    await_ = sorted(t for t, tr in (doc.get("tracks") or {}).items() if tr.get("group") == "await_decision")
    return {"handoff_asof": ho_asof, "kind": ho.get("kind"), "week_end": week_end, "days_measured": len(days),
            "predictions": pred_rows, "candidates": cand_rows, "await_decision": await_,
            "lowered_break_count": sum(len(c["lowered_breaks"]) for c in cand_rows),
            "group_counts_by_week": (track_doc or {}).get("weekly_counts") or [],
            "rule": "결과 목록이 아니라 틀린 이유의 해석으로 시작해요. await_decision 종목은 이번 판에서 다시 올리거나 빼고 이유를 적어요(dropped). 깨짐선을 낮춘 다시 올림은 따로 세요."}


def ensure_handoff(doc: dict, ledger: dict):
    """넘김이 아직 없으면(또는 장부의 주간판이 더 새로우면) 예측만 있는 넘김을 자동으로 만들어요."""
    doc = doc if isinstance(doc, dict) else empty_doc()
    cur = doc.get("handoff") or {}
    lw = (ledger or {}).get("last_weekly_asof")
    if not cur or (lw and (cur.get("asof") or "") < lw):
        auto = auto_predictions_only(ledger, lw)
        if auto:
            doc, _ = apply_handoff(doc, auto, [])
    return doc
