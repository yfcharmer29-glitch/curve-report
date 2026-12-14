"""주간 → 데일리 넘김 단위 시험 (2026-12-14 · 지시서 handoff_flowlog_20261214 가-6 · 가-3-1 · 가-3-3 · 가-3-4)
실행: python scripts/test_handoff.py   (네트워크·토큰 없음 · data/ 파일을 쓰지 않음)
"""
import copy
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding="utf-8")

import handoff as ho  # noqa: E402

RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print(f"{'PASS' if cond else 'FAIL'} {name}" + (f" — {detail}" if (detail and not cond) else ""))


# ---------------------------------------------------------------- 가짜 시세
def bdays(start="2025-10-01", n=320):
    d, out = dt.date.fromisoformat(start), []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += dt.timedelta(days=1)
    return out


DAYS = bdays()


def bars_from(closes: dict, base=110.0, vol=1_000_000, wiggle=True):
    """closes: {날짜: 종가}. 나머지 날은 base 근처(작은 흔들림)."""
    out = []
    for i, d in enumerate(DAYS):
        c = closes.get(d, base + (((i * 7) % 11) - 5) * 0.3 if wiggle else base)
        out.append({"time": d, "open": c, "high": c * 1.005, "low": c * 0.995, "close": c, "volume": vol})
    return out


def idx(d):
    return DAYS.index(d)


A = DAYS[250]  # 첫 주간판 asof(금요일 아니어도 됨)


def cand(t, ref=120.0, brk=100.0, ls_ref="ln_1", ls_brk=None):
    return {"ticker": t, "why": f"{t} 이유", "ref": {"price": ref, "level_source": ls_ref},
            "break": {"price": brk, "level_source": ls_brk or {"kind": "event", "text": f"{t} 발표일 저가"}}}


def board(asof, cands, preds=(), sectors=(), dropped=(), context=()):
    return {"asof": asof, "valid_until": (dt.date.fromisoformat(asof) + dt.timedelta(days=7)).isoformat(),
            "candidates": list(cands), "predictions": list(preds), "sectors": list(sectors),
            "dropped": list(dropped), "context": list(context)}


def fresh(raw, ledger=None, bars_map=None, doc=None):
    norm, w = ho.normalize_handoff(raw, ledger or {}, None, set(), {}, bars_map)
    doc, w = ho.apply_handoff(doc or ho.empty_doc(), norm, w)
    return doc, norm, w


def measure_on(doc, d, bars_map, ledger=None, judge=None):
    return ho.measure(doc, ledger or {}, bars_map, d, judge)


# ---------------------------------------------------------------- 1) 다섯 단계 상태
def test_states():
    d = DAYS
    cl = {d[251]: 105, d[252]: 99, d[253]: 101,          # 하루 깼다 돌아옴 → 살아 있음
          d[254]: 99, d[255]: 98,                         # 2일 연속 아래 → 깨짐 관찰
          d[256]: 101, d[257]: 102}                       # 2일 연속 위 → 복귀
    bm = {"XYZ": bars_from(cl)}
    doc, _, _ = fresh(board(A, [cand("XYZ")]), bars_map=bm)
    seen = {}
    evs = {}
    for k in range(251, 258):
        today, _ = measure_on(doc, d[k], bm)
        r = today["candidates"][0]
        seen[k] = (r["state"], r["label"])
        evs[k] = [e["kind"] for e in today["events"]]
    check("상태: 깨짐선 아래 첫 종가 → 깨짐 경고", seen[252][0] == "warn", str(seen[252]))
    check("상태: 하루만 깨고 다시 위 → 살아 있음(사건은 경고 날만)", seen[253][0] == "alive" and "candidate_state" in evs[252] and not evs[253], f"{seen[253]} {evs[253]}")
    check("상태: 2일 연속 아래 → 깨짐 관찰 · '깨진 뒤 지켜보는 중'", seen[255] == ("observing", "깨진 뒤 지켜보는 중"), str(seen[255]))
    check("상태: 관찰 중 1일 위는 아직 관찰", seen[256][0] == "observing", str(seen[256]))
    check("상태: 관찰 중 2일 연속 위 → 복귀(휩쏘였음)", seen[257] == ("returned", "복귀(휩쏘였음)"), str(seen[257]))

    # 깨진 날 판정관 판독이 '약해짐'이면 복귀 표시가 바뀜
    doc2, _, _ = fresh(board(A, [cand("XYZ")]), bars_map=bm)
    for k in range(251, 258):
        judge = {"asof": d[k], "pullback_verdicts": [{"ticker": "XYZ", "reason_kind": "burden", "verdict": "짐", "source": "handoff"}]} if k == 254 else None
        today, _ = measure_on(doc2, d[k], bm, judge=judge)
    # 판독은 깨진 날(warn_date) 것만 붙음: 254일에 측정 전에 판독이 들어오면 warn_date가 아직 253이라 안 붙음 → 측정 뒤 다음 날 붙임 확인
    tr = doc2["tracks"]["XYZ"]
    doc3, _, _ = fresh(board(A, [cand("XYZ")]), bars_map=bm)
    for k in range(251, 258):
        measure_on(doc3, d[k], bm)
        if k == 254:
            ho.ingest_verdicts(doc3, {"asof": d[254], "pullback_verdicts": [{"ticker": "XYZ", "reason_kind": "burden", "verdict": "짐"}]})
    tr3 = doc3["tracks"]["XYZ"]
    check("상태: 깨진 날 판독이 지속형 짐이면 복귀 표시 '가격은 복귀, 근거는 약해진 채'",
          tr3["state"] == "returned" and tr3["label"] == "가격은 복귀, 근거는 약해진 채", f"{tr3['state']} {tr3['label']} {tr['label']}")

    # 20거래일 관찰 → 깨짐 확정(닫힘)
    cl2 = {d[k]: 95 for k in range(251, 280)}
    bm2 = {"QQQX": bars_from(cl2)}
    doc4, _, _ = fresh(board(A, [cand("QQQX")]), bars_map=bm2)
    states = []
    for k in range(251, 275):
        today, _ = measure_on(doc4, d[k], bm2)
        rows = [r for r in today["candidates"] if r["ticker"] == "QQQX"]
        states.append(rows[0]["state"] if rows else None)
    tr4 = doc4["tracks"]["QQQX"]
    check("상태: 깨짐 관찰 20거래일 복귀 없음 → 깨짐 확정 · 지난 후보",
          tr4["state"] == "confirmed_broken" and tr4["group"] == "closed" and (tr4["closed"] or {}).get("kind") == "confirmed_broken",
          f"{tr4['state']} {tr4['group']} obs={tr4['obs_days']}")
    check("상태: 확정까지 걸린 날 = 경고 1 + 관찰 20", tr4["confirmed_date"] == d[251 + 1 + 19], f"{tr4['confirmed_date']} vs {d[271]}")


# ---------------------------------------------------------------- 2) 사건 종류 · 사건 없는 날
def ledger_with(pred_id, t, op, target, deadline):
    return {"last_weekly_asof": A, "weekly_predictions": [
        {"id": pred_id, "target_symbol": t, "ticker": t, "claim": "x", "check": {"type": "close", "op": op, "target": target},
         "deadline": deadline, "expires": deadline, "status": "진행 중"}]}


def test_events():
    d = DAYS
    # 예측 쪽 바뀜 · 만기
    led = ledger_with("wp_1", "PRED", ">=", 100.0, d[254])
    bm = {"PRED": bars_from({d[251]: 103, d[252]: 103, d[253]: 97, d[254]: 98}, base=103)}
    doc, _, _ = fresh(board(A, [], preds=["wp_1"]), ledger=led, bars_map=bm)
    t1, _ = measure_on(doc, d[251], bm, ledger=led)
    t2, _ = measure_on(doc, d[252], bm, ledger=led)
    t3, _ = measure_on(doc, d[253], bm, ledger=led)
    t4, _ = measure_on(doc, d[254], bm, ledger=led)
    check("사건 없는 날: has_event false", (not t2["has_event"]) and t2["events"] == [], str(t2["events"]))
    check("사건: 예측이 맞는 쪽 → 틀리는 쪽으로 넘어감", [e["kind"] for e in t3["events"]] == ["prediction_side_flip"], str(t3["events"]))
    p3 = t3["predictions"][0]
    check("예측 칸: 거리 %·보통 하루 움직임 단위·남은 거래일",
          p3["distance_pct"] < 0 and p3["typical_day_pct"] and p3["distance_days"] is not None and p3["remaining_trading_days"] == 1, json.dumps(p3, ensure_ascii=False)[:300])
    check("사건: 예측 만기일", "prediction_expiry" in [e["kind"] for e in t4["events"]], str(t4["events"]))

    # 후보 기준선 닿음
    cl = {d[251]: 130, d[252]: 125, d[253]: 120.2}
    bm2 = {"TOUCH": bars_from(cl, base=130)}
    doc2, _, _ = fresh(board(A, [cand("TOUCH", ref=120.0, brk=100.0)]), bars_map=bm2)
    measure_on(doc2, d[251], bm2)
    measure_on(doc2, d[252], bm2)
    t5, _ = measure_on(doc2, d[253], bm2)
    check("사건: 후보가 기준선에 닿음", [e["kind"] for e in t5["events"]] == ["candidate_touch_ref"], str(t5["events"]))

    # 업종 확인 숫자 뒤집힘
    sec = {"name": "가짜 업종", "why": "x", "check": {"series": "SECA/SPY 5일", "op": ">=", "value": 0.0, "reason_kind": "structure", "reason": "시장보다 앞서는지"}}
    spy = bars_from({}, base=100, wiggle=False)
    seca = {d[k]: 100 for k in range(240, 260)}
    seca.update({d[252]: 103, d[253]: 104, d[254]: 96})
    bm3 = {"SECA": bars_from(seca, base=100, wiggle=False), "SPY": spy}
    doc3, norm3, w3 = fresh(board(A, [], sectors=[sec]), bars_map=bm3)
    measure_on(doc3, d[253], bm3)
    t6, _ = measure_on(doc3, d[254], bm3)
    check("사건: 업종 확인 숫자 뒤집힘", [e["kind"] for e in t6["events"]] == ["sector_flip"], str(t6["events"]))
    # 잴 수 없는 업종은 빠짐
    bad = {"name": "못 재는 업종", "check": {"series": "보안주 강도", "op": ">=", "value": 1, "reason_kind": "structure"}}
    norm4, w4 = ho.normalize_handoff(board(A, [], sectors=[bad]), {}, None, set(), {}, bm3)
    check("정리: Python이 잴 수 없는 업종 check는 경고와 함께 뺌", not norm4["sectors"] and any("잴 수 있는" in x for x in w4), str(w4))


# ---------------------------------------------------------------- 3) 정리 규칙 (가-1 · 3-2 · 3-3 · 3-4)
def test_normalize():
    led = {"stock_role_judgments": [{"symbol": "SMH", "role_verdict": "THERMOMETER"}]}
    raw = board(A, [cand("AAA"), {"ticker": "NOLS", "ref": {"price": 10}, "break": {"price": 9}},
                    cand("AAA", ref=999), cand("SMH"), cand("US10Y"),
                    cand("BBB"), cand("CCC"), cand("DDD"), cand("EEE"), cand("FFF")],
                context=[{"ticker": "BBB", "why": "후보와 겹침"}, {"ticker": "TXN", "why": "온도계"}])
    norm, w = ho.normalize_handoff(raw, led, None, None, {}, None)
    tk = [c["ticker"] for c in norm["candidates"]]
    check("정리: level_source 없는 항목은 경고와 함께 그 항목만 뺌", "NOLS" not in tk and any("NOLS" in x and "근거" in x for x in w), str(w))
    check("정리: 같은 판 중복은 첫 항목만", tk.count("AAA") == 1 and norm["candidates"][0]["ref"]["price"] == 120.0, str(tk))
    ctx = [c["ticker"] for c in norm["context"]]
    check("정리: 온도계·지표는 후보에서 context로 옮김(깨짐 규칙 없음)", "SMH" in ctx and "US10Y" in ctx and "SMH" not in tk and "US10Y" not in tk, f"{tk} {ctx}")
    check("정리: 후보이면서 context에도 있으면 후보로 남기고 context에서 지움", "BBB" in tk and "BBB" not in ctx, f"{tk} {ctx}")
    check("정리: context 최대 3", len(ctx) <= 3, str(ctx))
    check("정리: 후보 5개 상한(주간판 순서대로 앞 5개)", tk == ["AAA", "BBB", "CCC", "DDD", "EEE"] and any("FFF" in x and "5개" in x for x in w), str(tk))


def test_auto_predictions_only():
    led = {"last_weekly_asof": "2026-12-11", "weekly_predictions": [
        {"id": f"wp_20261211_0{i}", "target_symbol": t, "check": {"op": ">=", "target": 1.0}, "deadline": "2026-12-18", "status": "진행 중"}
        for i, t in ((1, "PANW"), (2, "APP"), (3, "SMH"))] + [
        {"id": "wp_old", "target_symbol": "X", "check": {"op": ">=", "target": 1}, "deadline": "2026-12-04", "status": "적중"}]}
    doc = ho.ensure_handoff(ho.empty_doc(), led)
    h = doc["handoff"]
    check("자동 넘김: 주간판에 블록이 없으면 진행 중 예측만으로 predictions_only",
          h["kind"] == "predictions_only" and h["auto"] and sorted(h["predictions"]) == ["wp_20261211_01", "wp_20261211_02", "wp_20261211_03"]
          and not h["candidates"] and not h["sectors"], json.dumps(h, ensure_ascii=False)[:300])
    doc2 = ho.ensure_handoff(doc, led)
    check("자동 넘김: 같은 주간판이면 다시 만들지 않음", len(doc2["boards"]) == 1, str(len(doc2["boards"])))


def test_replace_and_merge():
    d = DAYS
    A2, A3 = d[256], d[261]
    # 첫 판: KEEP·DROP(살아 있음)·OBS(깨짐 관찰로 갈 것)
    cl = {d[k]: 95 for k in range(252, 256)}          # OBS는 252~255 아래
    cl.update({d[257]: 105, d[258]: 106})              # 새 판 뒤 2일 위 → 복귀 · 결정 대기
    bm = {"KEEP": bars_from({}, base=130), "DROP": bars_from({}, base=130), "OBS": bars_from(cl, base=110)}
    doc, _, _ = fresh(board(A, [cand("KEEP"), cand("DROP"), cand("OBS")]), bars_map=bm)
    for k in range(251, 257):
        measure_on(doc, d[k], bm)
    check("교체 준비: OBS 깨짐 관찰", doc["tracks"]["OBS"]["state"] == "observing", doc["tracks"]["OBS"]["state"])
    # 둘째 판: KEEP 다시(선 바꿈) · NEW 추가 · DROP은 이유와 함께 뺌 · OBS는 빠짐
    doc, _, w = fresh(board(A2, [cand("KEEP", ref=125.0, brk=105.0), cand("NEW")], dropped=[{"ticker": "DROP", "reason": "실적 뒤 근거 사라짐"}]), bars_map=bm, doc=doc)
    tk = doc["tracks"]
    check("교체: 새 판이 지금 후보를 통째로 대신(지금 후보 = KEEP·NEW)",
          sorted(t for t, r in tk.items() if r["group"] == "current") == ["KEEP", "NEW"], str({t: r["group"] for t, r in tk.items()}))
    check("교체: 빠진 살아 있는 후보는 '교체됨'으로 닫고 이유를 남김",
          tk["DROP"]["group"] == "closed" and tk["DROP"]["closed"]["kind"] == "replaced" and tk["DROP"]["closed"]["why"] == "실적 뒤 근거 사라짐", str(tk["DROP"]["closed"]))
    check("교체: 빠진 깨짐 관찰 후보는 관찰을 이어 감", tk["OBS"]["group"] == "observing", tk["OBS"]["group"])
    check("합치기: 연속으로 다시 올리면 같은 기록 · 연속 2주째", tk["KEEP"]["weeks_listed"] == 2 and tk["KEEP"]["first_listed"] == A, f"{tk['KEEP']['weeks_listed']} {tk['KEEP']['first_listed']}")
    check("합치기: 선이 바뀌면 옛 값은 기록에 남김", tk["KEEP"]["line_history"] and tk["KEEP"]["line_history"][-1]["break"]["price"] == 100.0, str(tk["KEEP"]["line_history"]))
    bv = ho.bundle_view(doc)
    check("작업대 묶음: 살아 있음·깨짐 관찰·지난 후보 · 연속 표시",
          bv["alive"] == ["KEEP", "NEW"] and bv["observing"] == ["OBS"] and bv["past"] == ["DROP"] and "연속 2주째" in bv["rows"]["KEEP"]["notes"], json.dumps({k: bv[k] for k in ("alive", "observing", "returned", "past")}))
    for k in range(257, 259):
        today, _ = measure_on(doc, d[k], bm)
    check("교체: 관찰 중 빠진 후보가 복귀하면 '복귀 · 다음 주간판 결정 대기'",
          tk["OBS"]["group"] == "await_decision" and tk["OBS"]["label"] == "복귀 · 다음 주간판 결정 대기", f"{tk['OBS']['group']} {tk['OBS']['label']}")
    check("작업대 묶음: 결정 대기는 '복귀' 묶음", ho.bundle_view(doc)["returned"] == ["OBS"], str(ho.bundle_view(doc)["returned"]))
    # 셋째 판: OBS를 다시 올리지도, 이유도 안 적음 → 경고
    doc, _, w3 = fresh(board(A3, [cand("KEEP", ref=125.0, brk=105.0)], dropped=[{"ticker": "NEW", "reason": "업종 약해짐"}]), bars_map=bm, doc=doc)
    check("교체: 결정 대기 종목을 다시 올리지도 뺀 이유도 없으면 경고", any("OBS" in x and "이유" in x for x in w3), str(w3))
    check("합치기: 3주 연속", doc["tracks"]["KEEP"]["weeks_listed"] == 3, str(doc["tracks"]["KEEP"]["weeks_listed"]))


def test_lowered_break():
    d = DAYS
    cl = {d[k]: 95 for k in range(252, 256)}
    bm = {"LOW": bars_from(cl, base=110), "LOW2": bars_from(cl, base=110)}
    same_ls = {"kind": "event", "text": "발표일 저가"}
    doc, _, _ = fresh(board(A, [cand("LOW", ls_brk=same_ls), cand("LOW2", ls_brk=same_ls)]), bars_map=bm)
    for k in range(251, 256):
        measure_on(doc, d[k], bm)
    check("깨짐선 낮춤 준비: 둘 다 깨짐 관찰", all(doc["tracks"][t]["state"] == "observing" for t in ("LOW", "LOW2")))
    A2 = d[256]
    raw = board(A2, [cand("LOW", brk=90.0, ls_brk={"kind": "event", "text": "발표일  저가"}),            # 같은 근거(띄어쓰기만 다름)
                     cand("LOW2", brk=90.0, ls_brk={"kind": "history", "text": "2025년 8월 저점 90"})])  # 새 근거
    doc, _, w = fresh(raw, bars_map=bm, doc=doc)
    check("깨짐선 낮춤: 같은 근거로 낮춰 다시 올리면 경고와 함께 뺌", any("LOW:" in x.replace("후보 LOW:", "LOW:") and "같아" in x for x in w) and doc["tracks"]["LOW"]["group"] != "current", f"{w} {doc['tracks']['LOW']['group']}")
    tr2 = doc["tracks"]["LOW2"]
    check("깨짐선 낮춤: 새 근거면 통과하고 '다시 올림' + 옛 선 → 새 선 표시",
          tr2["group"] == "current" and (tr2["relisted"] or {}).get("label") == "다시 올림"
          and tr2["lowered_breaks"] and "100.0 → 90.0" in tr2["lowered_breaks"][-1]["text"], json.dumps(tr2["lowered_breaks"], ensure_ascii=False))
    today, _ = measure_on(doc, d[256], bm)
    check("깨짐선 낮춤: handoff_today.lowered_notes에 따로 셈", any("LOW2" in n and "낮춰" in n for n in today["lowered_notes"]), str(today["lowered_notes"]))
    rv = ho.weekly_review(doc, {"daily": []}, d[260])
    check("자기 채점 표: 깨짐선 낮춘 다시 올림 수를 따로 셈", rv["lowered_break_count"] == 1, str(rv["lowered_break_count"]))
    check("새 선으로 다시 계산: 새 깨짐선 90 위면 살아 있음", tr2["state"] == "alive", tr2["state"])


def test_pullback_candidates():
    d = DAYS
    bm = {"PB": bars_from({d[252]: 95}, base=110), "SPY": bars_from({}, base=100)}
    doc, _, _ = fresh(board(A, [cand("PB")]), bars_map=bm)
    measure_on(doc, d[251], bm)
    today, _ = measure_on(doc, d[252], bm)
    pc = ho.pullback_candidates(today, bm, d[252])
    keys = set(pc[0].keys()) if pc else set()
    check("판정관 후보: 깨짐선을 처음 깬 날 종목 이름만(주간의 이유·선 값 없음)",
          len(pc) == 1 and pc[0]["ticker"] == "PB" and not ({"why", "ref", "break", "label"} & keys), str(keys))


# ---------------------------------------------------------------- 4) 검사기 경고 (가-5 · 3-1)
def test_lint():
    import check_report as cr
    facts = {"handoff_today": {"has_event": True, "candidates": [{"ticker": "OBS", "state": "observing"}]}}
    base = {"story_blocks": []}

    def kinds(hs, f=facts, narr=None):
        n = dict(narr or base, handoff_story=hs)
        return {w["kind"] for w in cr.check_handoff(n, f)}

    k1 = kinds({"text": "OBS가 깨짐선 아래로 내려갔어요. 일시적 매도라 오히려 기회예요.", "falsifier": "x", "verdicts_used": []})
    check("검사: 판정관 '일시적' 판독 없이 기회 → handoff_rationalize", "handoff_rationalize" in k1, str(k1))
    k1b = kinds({"text": "OBS가 깨짐선 아래로 내려갔어요. 일시적 매도라는 판독이에요.", "falsifier": "x", "verdicts_used": [{"reason_kind": "transient"}]})
    check("검사: 판정관이 transient면 rationalize 아님", "handoff_rationalize" not in k1b, str(k1b))
    k2 = kinds({"text": "OBS 그림은 아직 유효해요. 지켜봐요.", "falsifier": "x"})
    check("검사: 깨짐 관찰 중인데 '유효' → handoff_still_valid", "handoff_still_valid" in k2, str(k2))
    k3 = kinds({"text": "PANW가 기준 위에서 끝났어요. 이번 주 예측은 맞았어요.", "falsifier": ""})
    check("검사: 맞았어요로 끝남 → handoff_recital · 조건 없음 → handoff_no_falsifier", {"handoff_recital", "handoff_no_falsifier"} <= k3, str(k3))
    k4 = kinds({"text": "무언가 있었어요. 그래서요.", "falsifier": "x"}, f={"handoff_today": {"has_event": False}})
    check("검사: 사건 없는 날 넘김 문단 → handoff_noise", "handoff_noise" in k4, str(k4))
    narr3 = {"story_blocks": [{"type": "paragraph", "driver_ref": f"LEG_{i}"} for i in range(3)]}
    k5 = kinds({"text": "가. 나.", "falsifier": "x"}, narr=narr3)
    check("검사: 동인 이야기 3개 + 넘김 → 하루 3개 넘음", "handoff_story_count" in k5, str(k5))
    k6 = kinds({"text": "가. 나.", "falsifier": "x", "merge_into": "LEG_0"}, narr=narr3)
    check("검사: 같은 종목 동인 이야기에 합치면 3개 안", "handoff_story_count" not in k6, str(k6))
    check("검사: 넘김 문단이 없으면 경고 없음", cr.check_handoff({"story_blocks": []}, facts) == [])


# ---------------------------------------------------------------- 5) 별도 단계 · 본문 입력이 같은지
def test_writer_stage():
    with tempfile.TemporaryDirectory() as td:
        fp, np_ = os.path.join(td, "facts.json"), os.path.join(td, "narr.json")
        json.dump({"handoff_today": {"has_event": False, "market_date": "2026-12-15"}}, open(fp, "w", encoding="utf-8"))
        json.dump({"story_blocks": [], "handoff_story": {"text": "옛 문단"}}, open(np_, "w", encoding="utf-8"))
        r = subprocess.run([sys.executable, os.path.join(HERE, "handoff_writer.py"), "--facts", fp, "--narr", np_],
                           capture_output=True, text=True, encoding="utf-8")
        n = json.load(open(np_, encoding="utf-8"))
        check("별도 단계: 사건 없는 날은 넘김 문단을 쓰지 않음(옛 칸도 지움 · 토큰 0)", "HANDOFF NO EVENT" in r.stdout and "handoff_story" not in n, r.stdout + r.stderr)
        json.dump({"story_blocks": [], "handoff_story": {"text": "x"}}, open(np_, "w", encoding="utf-8"))
        r2 = subprocess.run([sys.executable, os.path.join(HERE, "handoff_writer.py"), "--narr", np_, "--remove"], capture_output=True, text=True, encoding="utf-8")
        check("별도 단계: --remove로 넘김 문단만 뺌", "handoff_story" not in json.load(open(np_, encoding="utf-8")), r2.stdout)


def test_body_identity():
    """넘김이 있어도 없어도 본문 글쓴이 자료(writer_context)는 바이트까지 같아요(가-3-1 시험)."""
    import build_writer_brief as bwb
    orig = bwb.load_json
    base_facts = orig(os.path.join(ROOT, "data", "facts.json"), {}) or {}
    base_judge = orig(os.path.join(ROOT, "data", "neon_judge.json"), {}) or {}
    plain_f = {k: v for k, v in base_facts.items() if k not in ("handoff_today", "handoff_pullback_candidates")}
    plain_j = {k: v for k, v in base_judge.items() if k != "flow_material"}
    plain_j["pullback_verdicts"] = [v for v in plain_j.get("pullback_verdicts") or [] if v.get("source") != "handoff"]
    with_f = dict(plain_f, handoff_today={"has_event": True, "events": [{"kind": "candidate_state", "ticker": "ZZZ"}],
                                          "candidates": [{"ticker": "ZZZ", "why": "주간의 이유"}]},
                  handoff_pullback_candidates=[{"ticker": "ZZZ"}])
    with_j = dict(plain_j, flow_material=[{"ticker": "AAA", "material": "있음"}])
    with_j["pullback_verdicts"] = list(plain_j["pullback_verdicts"]) + [{"ticker": "ZZZ", "source": "handoff", "reason_kind": "burden"}]

    def run(fd, jd):
        def fake(path, default=None):
            p = os.path.normpath(path)
            if p.endswith(os.path.join("data", "facts.json")):
                return copy.deepcopy(fd)
            if p.endswith(os.path.join("data", "neon_judge.json")):
                return copy.deepcopy(jd)
            return orig(path, default)
        orig_save = bwb.save_compact_json
        bwb.load_json = fake
        bwb.save_compact_json = lambda path, obj: None  # data/에 쓰지 않음
        try:
            ctx = bwb.build_context("daily", base_facts.get("asof"))
        finally:
            bwb.load_json = orig
            bwb.save_compact_json = orig_save
        ctx = ctx[0] if isinstance(ctx, tuple) else ctx
        s = json.dumps(ctx, ensure_ascii=False, sort_keys=True, default=str)
        import re as _re
        return _re.sub(r'"(generated_at|built_at|created_at)": "[^"]*"', "", s)

    a, b = run(plain_f, plain_j), run(with_f, with_j)
    check("본문 입력: 넘김·수급 재료가 있어도 없어도 writer_context 바이트 같음", a == b and "ZZZ" not in b and "flow_material" not in b,
          f"len {len(a)} vs {len(b)}")


def main():
    for fn in (test_states, test_events, test_normalize, test_auto_predictions_only, test_replace_and_merge,
               test_lowered_break, test_pullback_candidates, test_lint, test_writer_stage, test_body_identity):
        try:
            fn()
        except Exception as e:
            import traceback
            traceback.print_exc()
            check(f"{fn.__name__} 예외 없음", False, f"{type(e).__name__}: {e}")
    bad = [r for r in RESULTS if not r[1]]
    print(f"\n시험 {len(RESULTS)}개 · 통과 {len(RESULTS) - len(bad)} · 실패 {len(bad)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
