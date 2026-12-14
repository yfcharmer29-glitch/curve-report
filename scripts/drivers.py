"""동인 지도 v1.1 (2026-12-14 · 지시서 dongin_map_v1_20261214.md 5-2장 + 보완 dongin_map_v1_addendum_20261214.md 2장 우선)

분기 베팅이 서 있는 '다리'(신용·계약·돈값·ABNB)의 상태를 매일 숫자로 판정하고,
바구니·같은 다리 종목의 하락을 '근거가 살아 있는 눌림' / '종목 쪽 이유를 찾을 하락'으로 나누고,
데일리에 동인 이야기를 쓸 날인지(최대 2개) 고른다.

- 숫자는 모두 여기서 계산한다(AI는 숫자를 추정하지 않음).
- 꺾임 숫자는 분기 파일(data/quarterly/<quarter>.json)의 켜기 조건을 그대로 읽어 quarterly_engine.evaluate_condition으로 잰다.
- 소식 칸은 판정관 leg_news_flags를 상태 이력(data/drivers_state.json)에 쌓아, 이틀 연속이거나 주간 확인일 때만 반영한다.
- 출력(drivers_today)에는 분기 갈래 이름·확률을 넣지 않는다(판정관·글쓴이 독립 판단 원칙).
"""
import copy
import datetime as dt
import json
import os

import quarterly_engine as qe

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
STATE_PATH = os.path.join(DATA_DIR, "drivers_state.json")

STATUS_RANK = {"hold": 0, "wobble": 1, "break": 2}
STATUS_KR = {"hold": "버팀", "wobble": "흔들림", "break": "꺾임"}
STATUS_MARK = {"hold": "●", "wobble": "◐", "break": "○"}
TIER_RANK = {"core": 0, "background": 1, "support": 2}
MEASURE_KR = {"HYG/IEF": "HYG/IEF", "BAMLH0A0HYM2": "하이일드 가산금리", "VIX": "VIX", "US02Y": "2년물 금리",
              "US10Y": "10년물 금리", "ICSA": "신규 실업수당 청구"}
STATE_KEEP = 120  # 상태 이력 보관 개수(거래일)


# ---------------------------------------------------------------- 자료 읽기
def drivers_path(quarter: str) -> str:
    return os.path.join(DATA_DIR, "quarterly", f"{quarter}_drivers.json")


def load_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def load_active_drivers():
    """켜져 있는 분기의 동인 지도와 분기 파일을 돌려줘요. 없으면 (None, None)."""
    ap = load_json(os.path.join(DATA_DIR, "quarterly", "active_playbook.json"), {}) or {}
    quarter = ap.get("quarter")
    if not quarter:
        return None, None
    drv = load_json(drivers_path(quarter), None)
    q_doc = load_json(os.path.join(DATA_DIR, "quarterly", f"{quarter}.json"), None)
    if not drv or not q_doc:
        return None, None
    return drv, q_doc


def judge_view(drivers: dict) -> dict:
    """판정관에게 넘기는 동인 지도: '무엇을 볼지'만 남기고 분기 갈래 연결(status_rules의 playbook)은 뺀다."""
    out = {k: copy.deepcopy(drivers.get(k)) for k in ("quarter", "bet", "legs", "pullback_rules", "show_rules")}
    sr = {}
    for leg_id, r in (drivers.get("status_rules") or {}).items():
        if not isinstance(r, dict):
            continue
        sr[leg_id] = {
            "wobble_numeric": "꺾임 문턱까지 남은 거리가 그 지표의 '보통 한 달 움직임' 안이거나, 최근 20거래일 변화가 그만큼 나빠짐(Python이 잼)" if r.get("break") else None,
            "wobble_news": r.get("wobble_news") or [],
            "break_news": r.get("break_news") or [],
            "break_numeric": (r.get("break") or {}).get("label"),
        }
    out["status_rules"] = sr
    return out


def _n(v, default=None):
    """숫자 칸: {"value", "reason_kind", "reason"} 또는 맨 숫자."""
    if isinstance(v, dict):
        v = v.get("value")
    return default if v is None else v


# ---------------------------------------------------------------- 시계열 도구
def series(target: str, price_map: dict, fred_map: dict, market_date: str) -> list:
    """(날짜, 값) 오름차순. FRED 시리즈는 관측 날짜 그대로(보통 하루 늦음)."""
    return qe._resolve_series(target, price_map or {}, fred_map or {}, {}, market_date)


def _op(v, op, x):
    if v is None or x is None:
        return False
    return {"le": v <= x, "lt": v < x, "ge": v >= x, "gt": v > x}[op]


def _find_cond(q_doc: dict, cond_id: str):
    for pb in q_doc.get("playbooks") or []:
        for part in ("activation_trigger", "kill_switch", "milestones"):
            for kind in ("auto", "price"):
                for c in ((pb.get(part) or {}).get(kind) or []):
                    if isinstance(c, dict) and c.get("id") == cond_id:
                        return c
    return None


def typical_for(drivers: dict, target: str, direction: str):
    """'보통 한 달 움직임'(보완 2장): 지난 3년 20거래일 변화 중 나쁜 방향 상위 20% 경계."""
    return ((drivers.get("wobble_rule") or {}).get("typical_month") or {}).get(f"{target}|{direction}")


def adverse_distance(cur, level, direction, kind):
    """꺾임 문턱까지 나쁜 방향으로 남은 거리. pct=지금 값 대비 %, abs=%p. 0 이하면 이미 넘어섬."""
    if cur is None:
        return None
    if kind == "pct":
        return required_move_pct(cur, level, direction)
    return round((cur - level) if direction == "below" else (level - cur), 4)


def adverse_change(ser: list, direction: str, kind: str, step: int):
    """최근 step관측 변화를 나쁜 방향(+)으로. pct=%, abs=%p."""
    if not ser or len(ser) <= step:
        return None
    a, b = ser[-1 - step][1], ser[-1][1]
    if kind == "pct":
        if not a:
            return None
        c = (b / a - 1) * 100.0
    else:
        c = b - a
    return round(c if direction == "above" else -c, 4)


def required_move_pct(cur: float, level: float, direction: str):
    """꺾임 문턱까지 '지금 값에서 얼마나 더 움직여야 하는지'(%). 0 이하면 이미 넘어섬."""
    if cur is None or not cur:
        return None
    if direction == "below":
        return round((cur - level) / abs(cur) * 100.0, 2)
    return round((level - cur) / abs(cur) * 100.0, 2)


# ---------------------------------------------------------------- 1) 다리 상태
def cond_row(c: dict, drivers: dict, price_map, fred_map, market_date):
    """분기 조건 1건을 엔진으로 재고, 문턱까지 남은 거리·최근 20거래일 변화를 '보통 한 달 움직임' 단위로 잰다."""
    direction = c.get("direction", "below")
    r = qe.evaluate_condition(c, price_map, fred_map, {}, market_date, published_at=None)
    cur = r.get("current_value")
    row = {
        "label": f"{MEASURE_KR.get(c['target'], c['target'])} {c['level']} {'아래' if direction == 'below' else '위'} {c.get('days', 1)}{'주' if c['target'] == 'ICSA' else '거래일'} 연속",
        "target": c["target"], "level": float(c["level"]), "direction": direction,
        "days_required": int(c.get("days", 1)), "consec_days": r.get("consec_days"),
        "current": cur, "asof": r.get("asof"), "triggered": bool(r.get("triggered")),
        "required_move_pct": required_move_pct(cur, float(c["level"]), direction),
        "_cid": c.get("id"),
    }
    tm = typical_for(drivers, c["target"], direction)
    if tm and tm.get("value"):
        ser = series(c["target"], price_map, fred_map, market_date)
        dist = adverse_distance(cur, float(c["level"]), direction, tm["kind"])
        chg = adverse_change(ser, direction, tm["kind"], int(tm.get("step_obs") or 20))
        tv = float(tm["value"])
        row.update({
            "typical_month": tv, "typical_unit": tm["unit"], "typical_step_obs": int(tm.get("step_obs") or 20),
            "distance": dist, "distance_months": None if dist is None else round(dist / tv, 2),
            "change_20d_adverse": chg, "change_months": None if chg is None else round(chg / tv, 2),
            "change_from": ser[-1 - int(tm.get("step_obs") or 20)][0] if ser and len(ser) > int(tm.get("step_obs") or 20) else None,
        })
    return row


def _break_eval(rule: dict, q_doc: dict, price_map, fred_map, market_date, drivers: dict = None):
    """분기 켜기 조건(combine any/all)을 엔진으로 잰다."""
    if not rule:
        return False, [], None
    pb = next((p for p in q_doc.get("playbooks") or [] if p.get("id") == rule.get("playbook")), None)
    at = (pb or {}).get(rule.get("part") or "activation_trigger") or {}
    conds = [c for c in (at.get("auto") or []) if isinstance(c, dict) and c.get("target") and c.get("level") is not None]
    comb = str(at.get("combine") or "all").lower()
    rows = [cond_row(c, drivers or {}, price_map, fred_map, market_date) for c in conds]
    hits = [r["triggered"] for r in rows]
    broken = (any(hits) if comb == "any" else (all(hits) and bool(hits)))
    return broken, rows, comb


def combined_distance(rows: list, comb: str):
    """꺾임까지의 거리(보통 한 달 움직임 단위 · decisions3 2장): '하나라도'(any)면 가장 가까운 지표, '모두'(all)면 가장 먼 지표."""
    ds = [max(0.0, r["distance_months"]) for r in rows if r.get("distance_months") is not None]
    if not ds:
        return None
    return round(min(ds) if comb == "any" else max(ds), 2)


def _fmt(v, unit):
    if v is None:
        return "-"
    return f"{round(v * 100)}bp" if unit == "%p" else f"{v:.2f}%"


def news_flags_confirmed(state: dict, market_date: str, leg_id: str):
    """소식 칸: 판정관 leg_news_flags가 직전 두 기록일에 연속으로 있거나(같은 다리·같은 단계), 주간 확인이면 반영."""
    entries = sorted([e for e in (state or {}).get("entries") or [] if (e.get("market_date") or "") < market_date],
                     key=lambda e: e["market_date"])
    out = {}
    last2 = entries[-2:]
    for kind in ("wobble", "break"):
        def has(e):
            return [f for f in e.get("news_flags") or [] if f.get("leg") == leg_id and f.get("kind") == kind]
        weekly = [f for e in entries[-5:] for f in has(e) if f.get("weekly_confirmed")]
        both = len(last2) == 2 and has(last2[0]) and has(last2[1])
        if weekly or both:
            src = (weekly or has(last2[1]))[0]
            out[kind] = {"topic": src.get("topic"), "source_url": src.get("source_url"),
                         "how": "주간 확인" if weekly else "판정관 이틀 연속"}
    return out


def leg_status(drivers: dict, q_doc: dict, price_map: dict, fred_map: dict, market_date: str,
               prev_status: dict = None, state: dict = None) -> dict:
    """보완 2장 규칙으로 다리 상태를 판정한다 → {leg_id: {status, prev_status, changed, reasons[], distance_to_break[], condition_events[]}}
    꺾임 = 분기 갈래 켜기 조건 또는 확인된 꺾임 소식.
    흔들림 = (1) 문턱까지 남은 거리 ≤ 보통 한 달 움직임 × near_months 또는 (2) 최근 20거래일 나쁜 방향 변화 ≥ 보통 한 달 움직임 × move_months.
             꺾임 조건이 '하나라도'(any)면 지표 하나만 그래도, '모두'(all)면 모든 지표가 (1)이거나 모든 지표가 (2)일 때(decisions3 2장).
             또는 확인된 흔들림 소식."""
    rules_all = drivers.get("status_rules") or {}
    wr = drivers.get("wobble_rule") or {}
    near_m = float(_n(wr.get("near_months"), 1.0))
    move_m = float(_n(wr.get("move_months"), 1.0))
    out = {}
    for leg in drivers.get("legs") or []:
        lid = leg["id"]
        rules = rules_all.get(lid) or {}
        status, reasons = "hold", []
        broken, brk_rows, comb = _break_eval(rules.get("break"), q_doc, price_map, fred_map, market_date, drivers)
        if broken:
            status = "break"
            reasons.append(f"{(rules.get('break') or {}).get('label', '꺾임 조건')}을 넘었어요: " +
                           " · ".join(r["label"] for r in brk_rows if r["triggered"]))
        meas = [r for r in brk_rows if not (r.get("distance_months") is None and r.get("change_months") is None)]
        for r in meas:
            r["near"] = r.get("distance_months") is not None and r["distance_months"] <= near_m
            r["moved"] = r.get("change_months") is not None and r["change_months"] >= move_m
        if meas:
            if comb == "any":
                near_rows = [r for r in meas if r["near"]]
                moved_rows = [r for r in meas if r["moved"]]
            else:  # '모두': 모든 지표가 같이 다가와야 흔들림
                near_rows = meas if all(r["near"] for r in meas) else []
                moved_rows = meas if all(r["moved"] for r in meas) else []
            if near_rows or moved_rows:
                if STATUS_RANK[status] < STATUS_RANK["wobble"]:
                    status = "wobble"
                for r in near_rows:
                    nm = MEASURE_KR.get(r["target"], r["target"])
                    reasons.append(f"{nm}: 꺾임 문턱 {r['level']}까지 {_fmt(r['distance'], r['typical_unit'])} 남음 — 보통 한 달 움직임({_fmt(r['typical_month'], r['typical_unit'])}) 안")
                for r in moved_rows:
                    nm = MEASURE_KR.get(r["target"], r["target"])
                    reasons.append(f"{nm}: 최근 {r['typical_step_obs']}{'주' if r['target'] == 'ICSA' else '거래일'} {_fmt(r['change_20d_adverse'], r['typical_unit'])} 나빠짐 — 보통 한 달 움직임({_fmt(r['typical_month'], r['typical_unit'])})의 {r['change_months']}배")
                if comb != "any":
                    reasons.append("꺾임 조건이 '모두'라 모든 지표가 같이 다가왔어요")
        news = news_flags_confirmed(state, market_date, lid)
        for kind in ("wobble", "break"):
            if kind in news and STATUS_RANK[status] < STATUS_RANK[kind]:
                status = kind
                reasons.append(f"소식({news[kind]['how']}): {news[kind]['topic']}")
        cevs = []
        for ce in rules.get("condition_events") or []:
            c = _find_cond(q_doc, ce.get("cond"))
            if not c:
                continue
            rr = qe.evaluate_condition(c, price_map, fred_map, {}, market_date, published_at=None)
            if rr.get("current_value") is not None and _op(rr["current_value"], "ge" if c.get("direction") == "above" else "le", float(c["level"])):
                cevs.append({"label": ce.get("label"), "target": c["target"], "level": float(c["level"]),
                             "current": rr["current_value"], "consec_days": rr.get("consec_days"), "asof": rr.get("asof")})
        ps = (prev_status or {}).get(lid)
        dist = [{k: v for k, v in r.items() if k != "_cid"} for r in brk_rows]
        out[lid] = {
            "name": leg.get("name"), "short": leg.get("short"), "tier": leg.get("tier"),
            "status": status, "status_kr": STATUS_KR[status], "mark": STATUS_MARK[status],
            "prev_status": ps, "changed": bool(ps) and ps != status,
            "reasons": reasons, "distance_to_break": dist, "condition_events": cevs,
            "break_combine": ("하나라도" if comb == "any" else "모두") if comb else None,
            "break_distance_months": combined_distance(brk_rows, comb) if comb else None,
            "news_applied": news,
        }
    return out


def weakest_key(lr_item):
    """가장 약한 다리(decisions3 2장): 상태(꺾임>흔들림>버팀) → 같으면 꺾임까지 거리(보통 한 달 움직임 단위)가 짧은 쪽 → 거리 없는 다리(소식만)는 뒤."""
    st, d = lr_item.get("status"), lr_item.get("break_distance_months")
    return (-STATUS_RANK.get(st, 0), d if d is not None else 9e9)


# ---------------------------------------------------------------- 2) 하락의 성격 판독
def _closes(price_map, sym, market_date):
    return [b for b in (price_map.get(sym) or []) if (b.get("time") or "")[:10] <= market_date]


def _ret(bars, n):
    if len(bars) <= n:
        return None
    a, b = bars[-1 - n]["close"], bars[-1]["close"]
    return round((b / a - 1) * 100.0, 2) if a else None


def pullback_reading(drivers: dict, price_map: dict, market_date: str, spy_r5=None, sector_map: dict = None,
                     leg_res: dict = None, peer_ref: dict = None) -> list:
    """지시서 3장 숫자 조건: 바구니·같은 다리 종목 중 '판독이 필요한 하락'만 골라 숫자를 잰다.
    결과 classification: live_pullback(숫자 조건 충족 · 소식·다리 조건은 판정관) / suspect_stock(업종의 2배 넘게 빠짐) / none."""
    raw = drivers.get("pullback_rules") or {}
    fb = raw.get("sector_etf_fallback") or {}
    trg = {k: _n(v) for k, v in (raw.get("trigger") or {}).items() if k != "label"}
    pr = {k: _n(v) for k, v in raw.items() if k not in ("trigger", "sector_etf_fallback", "note")}
    lb5 = int(trg.get("lookback_obs") or 5)
    lb20 = int(pr.get("run_up_lookback_obs") or 20)
    vavg = int(pr.get("volume_avg_obs") or 20)
    spy = _closes(price_map, "SPY", market_date)
    if spy_r5 is None:
        spy_r5 = _ret(spy, lb5)
    credit_broken = ((leg_res or {}).get("CREDIT") or {}).get("status") == "break"
    out, seen = [], set()
    for leg in drivers.get("legs") or []:
        names = list(leg.get("members") or []) + [p for p in (leg.get("peers") or []) if p not in fb.values() and p != "IGV"]
        for sym in names:
            if sym in seen:
                continue
            seen.add(sym)
            bars = _closes(price_map, sym, market_date)
            if len(bars) < max(lb20, vavg) + 2 or bars[-1]["time"][:10] != market_date:
                continue
            r5, r20 = _ret(bars, lb5), _ret(bars, lb20)
            ex5 = None if (r5 is None or spy_r5 is None) else round(r5 - spy_r5, 2)
            if r5 is None or ex5 is None or not (r5 <= trg.get("r5_le", -5.0) and ex5 <= trg.get("ex_spy_5d_le", -2.0)):
                continue
            etf = (sector_map or {}).get(sym) or fb.get(sym)
            eb = _closes(price_map, etf, market_date) if etf else []
            etf_s5 = _ret(eb, lb5) if eb else None
            # 업종 계층 지도(2026-12-14 · peer_basket v2 3장): '업종 대비 몇 배'를 ETF 대신 L3(모자라면 L2) 동종 중앙값으로 잰다.
            pref = (peer_ref or {}).get(sym)
            if pref and pref.get("r") is not None:
                s5, sector_label = round(pref["r"], 2), pref.get("label")
            else:
                s5, sector_label = etf_s5, etf
            ratio = round(r5 / s5, 2) if (s5 is not None and s5 < 0) else None
            split5 = (pref or {}).get("split_layer")
            vols = [b.get("volume") or 0 for b in bars]
            fp = None
            for i in range(len(bars) - lb5, len(bars)):
                prior = vols[max(0, i - vavg):i]
                avg = (sum(prior) / len(prior)) if prior else 0
                hi, lo, c = bars[i]["high"], bars[i]["low"], bars[i]["close"]
                vm = round(vols[i] / avg, 2) if avg else None
                rec = round((c - lo) / (hi - lo) * 100.0, 1) if hi > lo else None
                if vm is not None and rec is not None and vm >= pr.get("volume_mult_ge", 2.0) and rec >= pr.get("recovery_pct_ge", 50.0):
                    fp = {"date": bars[i]["time"][:10], "volume_mult": vm, "recovery_pct": rec}
            prior_last = vols[-(vavg + 1):-1]
            vm_last = round(vols[-1] / (sum(prior_last) / len(prior_last)), 2) if prior_last and sum(prior_last) else None
            explains = []
            if s5 is not None and s5 < 0 and ratio is not None and ratio <= pr.get("sector_ratio_max", 2.0):
                explains.append(f"업종({sector_label})도 5거래일 {s5:+.2f}% 빠졌고, 종목 하락폭은 업종의 {ratio}배")
            if split5 in ("L1", "L2"):
                explains.append(pref.get("split_text"))
            if r20 is not None and r20 >= pr.get("run_up_r20_ge", 20.0):
                explains.append(f"직전 {lb20}거래일 {r20:+.2f}% 오른 뒤(과열이 식음)")
            if fp:
                explains.append(f"{fp['date']} 거래량 평소의 {fp['volume_mult']}배·장중 저점에서 {fp['recovery_pct']}% 회복")
            leg_st = ((leg_res or {}).get(leg["id"]) or {}).get("status")
            if ratio is not None and ratio > pr.get("sector_ratio_max", 2.0):
                cls, why = "suspect_stock", f"업종({sector_label})의 {ratio}배 넘게 빠져 종목 쪽 이유를 찾을 하락"
            elif split5 == "company" and s5 is not None and s5 >= 0:
                cls, why = "suspect_stock", f"동종({sector_label})은 빠지지 않았는데 혼자 빠져 종목 쪽 이유를 찾을 하락"
            elif credit_broken:
                cls, why = "none", "신용 다리가 꺾인 날이라 종목 문제가 아니라 시장 문제로 봐요"
            elif leg_st and leg_st != "hold":
                cls, why = "none", f"이 종목의 다리가 {STATUS_KR.get(leg_st, leg_st)}이라 눌림이라고 부르지 않아요"
            elif explains:
                cls, why = "live_pullback", "숫자 조건 충족(다리 밖의 힘으로 설명됨) · 소식·다리 조건은 판정관이 1차 출처로 확인"
            else:
                cls, why = "none", "숫자로는 다리 밖의 힘이 보이지 않아요(판정관이 소식으로 확인)"
            out.append({
                "ticker": sym, "leg": leg["id"], "role": "member" if sym in (leg.get("members") or []) else "peer",
                "asof": market_date, "r5": r5, "r20": r20, "ex_spy_5d": ex5, "sector_etf": sector_label, "sector_r5": s5,
                "etf_ref": {"etf": etf, "r5": etf_s5} if pref else None,
                "split": ({"layer": split5, "text": pref.get("split_text"), "fine_level": pref.get("fine_level"),
                           "fine_peers": pref.get("fine_peers")} if pref else None),
                "sector_ratio": ratio, "volume_mult_today": vm_last, "panic_fingerprint": fp,
                "explained_by": explains, "classification": cls, "why": why,
                "needs_judge": ["회사 쪽 다리를 건드리는 소식이 없는지(가이던스 하향·계약 취소·경영진 이탈)",
                                "그날 나쁜 소식이 다리와 관계없는지(1차 출처)",
                                "틀렸다고 볼 조건: 근거 있는 가격 자리 하나 + 다음 다리 확인일"]
                               + (["종목 쪽 이유를 그 자리에서 찾아 넷(다리를 건드림·지속형 짐·일시적·찾지 못함) 중 하나로 나눔"] if cls == "suspect_stock" else []),
            })
    return out


# ---------------------------------------------------------------- 3) 오늘 보일지
def events_today(drivers: dict, market_date: str) -> list:
    out = []
    for leg in drivers.get("legs") or []:
        for ev in leg.get("events") or []:
            if ev.get("date") == market_date:
                out.append({"leg": leg["id"], "what": ev.get("what"), "date": ev["date"], "source": ev.get("source")})
    return out


def show_today(drivers: dict, leg_res: dict, pullbacks: list, evs: list) -> list:
    """지시서 4장·보완 2장: 조건 1(다리 상태가 바뀐 날)·3(하락 판독)·4(다리 일정)로 데일리 동인 이야기 후보를 최대 2개 고른다. 없으면 [].
    (조건 2 '흔들림 첫 진입·1/3 거리'는 조건 1에 흡수되어 지움)"""
    legs = {l["id"]: l for l in drivers.get("legs") or []}
    stories = {}

    def story(key, leg_id, kind):
        if key not in stories:
            lr = leg_res.get(leg_id) or {}
            stories[key] = {"id": key, "kind": kind, "leg": leg_id, "leg_name": (legs.get(leg_id) or {}).get("name"),
                            "status": lr.get("status"), "status_kr": lr.get("status_kr"), "triggers": [], "readings": [],
                            "_tier": TIER_RANK.get((legs.get(leg_id) or {}).get("tier"), 9)}
        return stories[key]

    for lid, lr in leg_res.items():
        if lr.get("changed"):
            story(f"LEG_{lid}", lid, "leg")["triggers"].append(
                {"cond": 1, "what": f"다리 상태가 바뀜: {STATUS_KR.get(lr['prev_status'], lr['prev_status'])} → {lr['status_kr']}", "reasons": lr.get("reasons")})
    for p in pullbacks or []:
        s = story(f"PULLBACK_{p['leg']}", p["leg"], "pullback")
        s["readings"].append(p)
    for s in stories.values():
        if s["kind"] == "pullback":
            s["triggers"].append({"cond": 3, "what": "바구니·같은 다리 종목이 5거래일 -5% 이상, 지수보다 2%p 이상 더 빠짐",
                                  "tickers": [r["ticker"] for r in s["readings"]]})
    for e in evs or []:
        story(f"EVENT_{e['leg']}", e["leg"], "event")["triggers"].append({"cond": 4, **e})
    ranked = sorted(stories.values(), key=lambda s: (min(t["cond"] for t in s["triggers"]),
                                                      -STATUS_RANK.get(s.get("status") or "hold", 0), s["_tier"]))
    out = []
    for s in ranked[: int(_n((drivers.get("show_rules") or {}).get("max_stories"), 2))]:
        s = dict(s)
        s.pop("_tier", None)
        s["conds"] = sorted({t["cond"] for t in s["triggers"]})
        out.append(s)
    return out


# ---------------------------------------------------------------- 상태 이력
def load_state(path=STATE_PATH) -> dict:
    st = load_json(path, None)
    return st if isinstance(st, dict) else {"entries": []}


def ingest_judge_flags(state: dict, judge_doc: dict, source: str = "daily") -> bool:
    """판정관 leg_news_flags를 그 판의 기준일 기록에 붙인다(다음 날 collect가 부름).
    source=daily(데일리 판정관) | weekly(주간 판정관 · weekly_confirmed=true인 것만). 같은 날 두 출처는 따로 보관하고 합쳐 읽는다."""
    if not isinstance(judge_doc, dict):
        return False
    md = str(judge_doc.get("asof") or judge_doc.get("market_date") or "")[:10]
    flags = judge_doc.get("leg_news_flags")
    if not md or not isinstance(flags, list):
        return False
    ent = next((e for e in state.setdefault("entries", []) if e.get("market_date") == md), None)
    if ent is None:
        ent = {"market_date": md}
        state["entries"].append(ent)
    good = [f for f in flags if isinstance(f, dict) and f.get("leg") and f.get("kind") in ("wobble", "break")]
    if source == "weekly":
        good = [dict(f, weekly_confirmed=True) for f in good if f.get("weekly_confirmed")]
    else:
        good = [{k: v for k, v in f.items() if k != "weekly_confirmed"} for f in good]
    ent[f"flags_{source}"] = good
    ent["news_flags"] = list(ent.get("flags_daily") or []) + list(ent.get("flags_weekly") or [])
    return True


def prev_status_from(state: dict, market_date: str) -> dict:
    ents = sorted([e for e in (state or {}).get("entries") or [] if (e.get("market_date") or "") < market_date and e.get("status")],
                  key=lambda e: e["market_date"])
    return dict(ents[-1]["status"]) if ents else {}


def record_state(state: dict, quarter: str, market_date: str, leg_res: dict):
    state["quarter"] = quarter
    ent = next((e for e in state.setdefault("entries", []) if e.get("market_date") == market_date), None)
    if ent is None:
        ent = {"market_date": market_date}
        state["entries"].append(ent)
    ent["status"] = {k: v["status"] for k, v in leg_res.items()}
    ent["break_distance_months"] = {k: v.get("break_distance_months") for k, v in leg_res.items()}
    ent["recorded_at"] = dt.datetime.now().isoformat(timespec="seconds")
    state["entries"] = sorted(state["entries"], key=lambda e: e["market_date"])[-STATE_KEEP:]
    return state


# ---------------------------------------------------------------- 한 번에
def compute_drivers_today(drivers: dict, q_doc: dict, price_map: dict, fred_map: dict, market_date: str,
                          spy_r5=None, sector_map: dict = None, state: dict = None, peer_ref: dict = None) -> dict:
    prev = prev_status_from(state, market_date)
    prev_src = "이력" if prev else None
    missing = [l["id"] for l in drivers.get("legs") or [] if l["id"] not in prev]
    if missing:
        # 상태 이력이 없는 다리(첫 실행·지난 날짜 재현): 직전 거래일 자료로 같은 규칙을 다시 재서 '전날 상태'로 쓴다.
        spy_dates = [b["time"][:10] for b in (price_map.get("SPY") or []) if (b.get("time") or "")[:10] < market_date]
        if spy_dates:
            pd_ = max(spy_dates)
            calc = leg_status(drivers, q_doc, price_map, fred_map, pd_, prev_status=None, state=state)
            for k in missing:
                if k in calc:
                    prev[k] = calc[k]["status"]
            prev_src = (prev_src + "+" if prev_src else "") + f"계산({pd_})"
    lr = leg_status(drivers, q_doc, price_map, fred_map, market_date, prev_status=prev, state=state)
    for v in lr.values():
        v["prev_source"] = prev_src
    pbs = pullback_reading(drivers, price_map, market_date, spy_r5=spy_r5, sector_map=sector_map, leg_res=lr, peer_ref=peer_ref)
    evs = events_today(drivers, market_date)
    cands = show_today(drivers, lr, pbs, evs)
    weakest = sorted(lr.items(), key=lambda kv: weakest_key(kv[1]))[0][0] if lr else None
    return {
        "quarter": drivers.get("quarter"), "asof": market_date, "source": "scripts/drivers.py",
        "status": lr, "status_line": " · ".join(f"{v['short']} {v['mark']}" for v in lr.values()),
        "weakest_leg": weakest, "pullbacks": pbs, "events_today": evs, "candidates": cands,
        "rule": "candidates가 빈 날은 데일리에 동인 이야기를 쓰지 않아요(4장). 숫자는 이 칸 값만 인용해요.",
    }


def weekly_summary(state: dict, week_end: str, days: int = 7, leg_res_now: dict = None) -> dict:
    """주간: 한 주 상태 변화와 가장 약한 다리."""
    end = dt.date.fromisoformat(week_end)
    start = (end - dt.timedelta(days=days - 1)).isoformat()
    ents = sorted([e for e in (state or {}).get("entries") or [] if e.get("status") and (e.get("market_date") or "") <= week_end],
                  key=lambda e: e["market_date"])
    in_week = [e for e in ents if e["market_date"] >= start]
    before = [e for e in ents if e["market_date"] < start]
    base = before[-1]["status"] if before else (in_week[0]["status"] if in_week else {})
    last = (in_week[-1]["status"] if in_week else (leg_res_now and {k: v["status"] for k, v in leg_res_now.items()})) or {}
    last_d = (in_week[-1].get("break_distance_months") if in_week else
              (leg_res_now and {k: v.get("break_distance_months") for k, v in leg_res_now.items()})) or {}
    changes = []
    prev = dict(base)
    for e in in_week:
        for k, v in e["status"].items():
            if prev.get(k) and prev[k] != v:
                changes.append({"date": e["market_date"], "leg": k, "from": prev[k], "to": v})
            prev[k] = v
    weakest = sorted(last.items(), key=lambda kv: weakest_key({"status": kv[1], "break_distance_months": last_d.get(kv[0])}))[0][0] if last else None
    return {"week_start": start, "week_end": week_end, "days_recorded": len(in_week), "changes": changes,
            "status_end": last, "break_distance_months_end": last_d, "status_line": " · ".join(f"{k} {STATUS_MARK.get(v, '')}" for k, v in last.items()),
            "weakest_leg": weakest,
            "rule": "주간 01장 '이번 주 다리' 한 문단: 상태가 바뀐 다리와 가장 약한 다리만. 분기 확률을 옮겼다면 어느 다리 때문인지 한 문장."}
