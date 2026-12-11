"""
Curve Report v2.2 — 분기 전망 잠금 · 매일 규칙 판정 · 합리화 경보 엔진 (scripts/quarterly_engine.py)

기능:
  1. 잠금 해시(compute_lock_sha256) 및 무결성 검증(verify_lock_integrity):
     세 플레이북의 activation_trigger · kill_switch · milestones를 키 순 정규화 JSON으로 SHA-256 잠금.
     잠금 뒤 숫자가 하나라도 바뀌면 거절하고 아무 파일도 쓰지 않음.
     ACTIVE 전환(킬·승격)은 규칙의 실행이므로 잠금 위반이 아님.
  2. 매일 기계 조건 판정(evaluate_quarterly_daily):
     - kill_switch.price / kill_switch.auto / activation_trigger.auto / milestones.auto 종가 판정
     - 바구니(axis_id)는 바구니 중앙값으로 계산
     - 전환 규칙: 킬 발동 → SUSPENDED, ACTIVE 킬 시 승격 후보 중 최고 확률 승격 또는 'ACTIVE 없음(북극성 보류)'
     - 근접 경보(거리 2% 이내 또는 days 절반 이상 경과)
     - 합리화 경보(임시값: 발행 뒤 10거래일+ AND 바구니 중앙값 SPY 초과수익 -5%p 이하 5거래일 연속 AND 주간 ACTIVE 확률 ≥ 발행 확률)
  3. 데일리 활성 시나리오 premise_check 연결(apply_quarterly_premise_check — enabled=True일 때만 동작)
"""
import copy
import datetime as dt
import hashlib
import json
import math
import statistics

HAWKISH_RATES = {"HIGHER_FOR_LONGER", "REFLATION", "HAWKISH_TIGHTENING", "INFLATION_REACCEL"}
DOVISH_RATES = {"DISINFLATION_CUTS", "RECESSION_EASING", "DOVISH_PIVOT", "RATE_PLUNGE"}

# 임시값 (10장 — 2단계 검토 시 사용자가 최종 확정)
RATIONALIZATION_MIN_DAYS = 10
RATIONALIZATION_EX_SPY_PP = -5.0
RATIONALIZATION_CONSEC_DAYS = 5
NEAR_TRIGGER_PCT = 2.0
WEEKLY_PROB_MOVE_LIMIT = 10.0


def compute_lock_sha256(q_doc: dict) -> str:
    """세 플레이북의 activation_trigger · kill_switch · milestones를 키 순 정규화 JSON으로 묶어 SHA-256 계산."""
    pbs = sorted(
        [p for p in (q_doc.get("playbooks") or []) if isinstance(p, dict)],
        key=lambda x: str(x.get("id") or ""),
    )
    payload = [
        {
            "id": p.get("id"),
            "activation_trigger": p.get("activation_trigger") or {},
            "kill_switch": p.get("kill_switch") or {},
            "milestones": p.get("milestones") or {},
        }
        for p in pbs
    ]
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def verify_lock_integrity(q_doc: dict, active_state: dict = None):
    """잠긴 분기 전망의 조건 무결성 검증. 돌려주는 값: (ok: bool, message: str)."""
    meta = q_doc.get("meta") or {}
    meta_lock = meta.get("lock_sha256")
    state_lock = None
    if isinstance(active_state, dict) and active_state.get("quarter") == meta.get("quarter") and active_state.get("revision", "v1") == meta.get("revision", "v1"):
        state_lock = active_state.get("lock_sha256")

    expected = meta_lock or state_lock
    if not expected:
        return True, "미잠금 상태(초안)"
    actual = compute_lock_sha256(q_doc)
    if meta_lock and actual != meta_lock:
        return False, f"잠금 해시 불일치(meta.lock_sha256={meta_lock[:12]} ≠ 계산값={actual[:12]}). 조건을 바꾸려면 v2 개정 승인 절차가 필요해요."
    if state_lock and actual != state_lock:
        return False, f"잠금 해시 불일치(active_playbook.lock_sha256={state_lock[:12]} ≠ 계산값={actual[:12]}). 조건 변조 감지."
    return True, f"잠금 무결성 통과({actual[:12]})"


def init_active_playbook(q_doc: dict, enabled: bool = False) -> dict:
    """분기 JSON으로부터 초기 active_playbook.json 상태를 만들어요."""
    meta = q_doc.get("meta") or {}
    pbs = q_doc.get("playbooks") or []
    states = {p["id"]: p.get("state", "STANDBY") for p in pbs if p.get("id")}
    probs = {p["id"]: p.get("probability", 0) for p in pbs if p.get("id")}
    active_id = next((pid for pid, st in states.items() if st == "ACTIVE"), None)
    pub = meta.get("published_at") or dt.date.today().isoformat()
    return {
        "enabled": bool(enabled),
        "quarter": meta.get("quarter"),
        "revision": meta.get("revision", "v1"),
        "status": meta.get("status", "draft"),
        "published_at": pub,
        "active_id": active_id,
        "lock_sha256": meta.get("lock_sha256"),
        "playbooks_state": states,
        "initial_probabilities": dict(probs),
        "current_probabilities": dict(probs),
        "probability_history": [{"date": pub, **probs, "note": "발행 초기 확률"}],
        "events": [],
        "activation_alerts": [],
        "near_trigger_alerts": [],
        "milestone_results": {},
        "rationalization_alert": {
            "triggered": False,
            "trading_days_since": 0,
            "consecutive_underperf_days": 0,
            "latest_ex_spy_pp": None,
            "reason": "",
        },
        "last_evaluated": None,
    }


def _build_axis_baskets(q_doc: dict) -> dict:
    baskets = {}
    for p in (q_doc.get("playbooks") or []):
        for ax in (p.get("long_axes") or []):
            aid = ax.get("axis_id")
            if aid and ax.get("basket"):
                baskets[aid] = list(ax["basket"])
    return baskets


def _resolve_series(target: str, price_map: dict, fred_map: dict, axis_baskets: dict, market_date: str):
    """target(종목, HYG/IEF, FRED, 바구니 axis_id)의 (date, value) 정렬 시계열을 돌려줘요."""
    # 1) 바구니 중앙값
    if target in axis_baskets:
        tks = axis_baskets[target]
        per_tk = {}
        all_dates = set()
        for tk in tks:
            m = {b["time"][:10]: float(b["close"]) for b in (price_map.get(tk) or []) if b.get("time") and b["time"][:10] <= market_date and b.get("close") is not None}
            if m:
                per_tk[tk] = m
                all_dates.update(m.keys())
        out = []
        for d in sorted(all_dates):
            vals = [m[d] for m in per_tk.values() if d in m]
            if vals:
                out.append((d, round(statistics.median(vals), 4)))
        return out

    # 2) 가격 맵 직접 조회
    if target in (price_map or {}):
        return [
            (b["time"][:10], float(b["close"]))
            for b in price_map[target]
            if b.get("time") and b["time"][:10] <= market_date and b.get("close") is not None
        ]

    # 3) HYG/IEF 비율 합성
    if target == "HYG/IEF" and price_map and price_map.get("HYG") and price_map.get("IEF"):
        hyg = {b["time"][:10]: float(b["close"]) for b in price_map["HYG"] if b.get("time") and b["time"][:10] <= market_date and b.get("close")}
        ief = {b["time"][:10]: float(b["close"]) for b in price_map["IEF"] if b.get("time") and b["time"][:10] <= market_date and b.get("close")}
        return [(d, round(hyg[d] / ief[d], 5)) for d in sorted(set(hyg) & set(ief))]

    # 4) FRED 시계열
    if fred_map and target in fred_map:
        return [
            (str(pt["t"])[:10], float(pt["v"]))
            for pt in fred_map[target]
            if pt.get("t") and str(pt["t"])[:10] <= market_date and pt.get("v") is not None
        ]
    return []


def _cond_hit(val: float, level: float, direction: str) -> bool:
    return (val >= level) if direction == "above" else (val <= level)


def evaluate_condition(cond: dict, price_map: dict, fred_map: dict, axis_baskets: dict, market_date: str, published_at: str = None):
    """기계 조건 1건을 평가해요. 돌려주는 값: dict(triggered, near, current_value, distance_pct, consec_days, days_required, asof)."""
    target = cond.get("target")
    level = float(cond["level"])
    direction = cond.get("direction", "below")
    days_req = max(1, int(cond.get("days", 1)))
    expires = str(cond.get("expires") or "9999-12-31")[:10]
    cutoff = min(market_date, expires)

    series = _resolve_series(target, price_map, fred_map, axis_baskets, cutoff)
    if published_at:
        series_win = [(d, v) for d, v in series if d > published_at]
    else:
        series_win = list(series)
    if not series_win and series:
        series_win = [series[-1]]
    if not series_win:
        return {
            "id": cond.get("id"), "target": target, "triggered": False, "near": False,
            "current_value": None, "distance_pct": None, "consec_days": 0, "days_required": days_req, "asof": None,
        }

    last_date, last_val = series_win[-1]
    # 연속 충족 일수 계산 (마지막 날부터 역순)
    consec = 0
    for _, v in reversed(series_win):
        if _cond_hit(v, level, direction):
            consec += 1
        else:
            break

    # 발행일 이후 기간 중 연속 days_req 충족한 적이 있는지 (킬/승격은 당일 기준 최근 days_req 연속 또는 누적)
    triggered = consec >= days_req
    dist_pct = round(((last_val - level) / abs(level)) * 100.0, 2) if level != 0 else 0.0
    near_by_dist = abs(dist_pct) <= NEAR_TRIGGER_PCT
    near_by_days = (not triggered) and (days_req >= 2) and (consec >= math.ceil(days_req / 2))

    return {
        "id": cond.get("id"),
        "target": target,
        "level": level,
        "direction": direction,
        "triggered": triggered,
        "near": bool((not triggered) and (near_by_dist or near_by_days)),
        "current_value": round(last_val, 4),
        "distance_pct": dist_pct,
        "consec_days": consec,
        "days_required": days_req,
        "asof": last_date,
    }


def evaluate_rationalization_alert(q_doc: dict, active_state: dict, price_map: dict, market_date: str) -> dict:
    """합리화 경보(7-1 임시값):
    ① 발행 뒤 10거래일 이상 경과
    ② ACTIVE long_axes 바구니 중앙값의 발행일 대비 SPY 초과수익이 -5%p 이하인 날이 5거래일 연속
    ③ 가장 최근 주간판의 ACTIVE 확률 >= 발행 시점 확률
    셋 모두 참일 때만 triggered=True."""
    out = {
        "triggered": False,
        "banner": "",
        "trading_days_since": 0,
        "consecutive_underperf_days": 0,
        "latest_ex_spy_pp": None,
        "prob_not_lowered": False,
        "reason": "",
    }
    active_id = active_state.get("active_id")
    if not active_id:
        out["reason"] = "현재 ACTIVE 플레이북 없음"
        return out

    pub = str(active_state.get("published_at") or (q_doc.get("meta") or {}).get("published_at") or "")[:10]
    spy_bars = [b for b in (price_map.get("SPY") or []) if b.get("time") and b["time"][:10] <= market_date and b.get("close") is not None]
    if not spy_bars or not pub:
        out["reason"] = "SPY 시세 또는 발행일 없음"
        return out

    # 발행일(또는 직전 거래일) 기준 종가
    spy_by_d = {b["time"][:10]: float(b["close"]) for b in spy_bars}
    spy_dates = sorted(spy_by_d.keys())
    pub_dates = [d for d in spy_dates if d <= pub]
    if not pub_dates:
        out["reason"] = "발행일 기준 SPY 종가 없음"
        return out
    base_date = pub_dates[-1]
    spy_base = spy_by_d[base_date]

    after_dates = [d for d in spy_dates if d > base_date and d <= market_date]
    trading_days_since = len(after_dates)
    out["trading_days_since"] = trading_days_since

    # ACTIVE 플레이북의 모든 long_axes 바구니 종목 취합
    active_pb = next((p for p in (q_doc.get("playbooks") or []) if p.get("id") == active_id), None)
    basket_tks = []
    for ax in ((active_pb or {}).get("long_axes") or []):
        for tk in (ax.get("basket") or []):
            if tk not in basket_tks:
                basket_tks.append(tk)
    if not basket_tks:
        out["reason"] = "ACTIVE long_axes 바구니 종목 없음"
        return out

    tk_maps = {}
    tk_base = {}
    for tk in basket_tks:
        m = {b["time"][:10]: float(b["close"]) for b in (price_map.get(tk) or []) if b.get("time") and b["time"][:10] <= market_date and b.get("close") is not None}
        bds = [d for d in sorted(m.keys()) if d <= pub]
        if bds and m[bds[-1]] > 0:
            tk_maps[tk] = m
            tk_base[tk] = m[bds[-1]]

    if not tk_maps:
        out["reason"] = "바구니 종목 기준일 종가 없음"
        return out

    daily_ex = []
    for d in after_dates:
        spy_ret = (spy_by_d[d] / spy_base - 1.0) * 100.0
        tk_rets = []
        for tk, m in tk_maps.items():
            if d in m:
                tk_rets.append((m[d] / tk_base[tk] - 1.0) * 100.0)
        if tk_rets:
            med_ret = statistics.median(tk_rets)
            daily_ex.append((d, round(med_ret - spy_ret, 2)))

    consec = 0
    for _, ex_pp in reversed(daily_ex):
        if ex_pp <= RATIONALIZATION_EX_SPY_PP:
            consec += 1
        else:
            break

    out["consecutive_underperf_days"] = consec
    out["latest_ex_spy_pp"] = daily_ex[-1][1] if daily_ex else None

    init_prob = (active_state.get("initial_probabilities") or {}).get(active_id)
    cur_prob = (active_state.get("current_probabilities") or {}).get(active_id)
    prob_ok = (init_prob is not None and cur_prob is not None and float(cur_prob) >= float(init_prob))
    out["prob_not_lowered"] = prob_ok

    if trading_days_since >= RATIONALIZATION_MIN_DAYS and consec >= RATIONALIZATION_CONSEC_DAYS and prob_ok:
        out["triggered"] = True
        out["banner"] = "⚠ 가격과 서사가 엇갈림"
        out["reason"] = (
            f"발행 뒤 {trading_days_since}거래일 경과 · ACTIVE 바구니 중앙값 SPY 초과수익 {out['latest_ex_spy_pp']:+.2f}%p "
            f"({RATIONALIZATION_EX_SPY_PP:.0f}%p 이하 {consec}거래일 연속) · 주간 확률({cur_prob}%) ≥ 발행 확률({init_prob}%)"
        )
    else:
        out["reason"] = (
            f"미발동 (경과 {trading_days_since}/{RATIONALIZATION_MIN_DAYS}일 · "
            f"부진연속 {consec}/{RATIONALIZATION_CONSEC_DAYS}일 · 확률유지={prob_ok})"
        )
    return out


def evaluate_quarterly_daily(
    q_doc: dict,
    active_state: dict,
    price_map: dict,
    market_date: str,
    fred_map: dict = None,
    stress_auto_switch: bool = False,
) -> dict:
    """매일 종가로 분기 플레이북 킬·승격·검증·근접경보·합리화 경보를 판정해 새 active_state를 돌려줘요."""
    st = copy.deepcopy(active_state)
    pub = str(st.get("published_at") or (q_doc.get("meta") or {}).get("published_at") or "")[:10]
    axis_baskets = _build_axis_baskets(q_doc)
    pbs = {p["id"]: p for p in (q_doc.get("playbooks") or []) if p.get("id")}
    pb_states = st.setdefault("playbooks_state", {pid: p.get("state", "STANDBY") for pid, p in pbs.items()})
    probs = st.setdefault("current_probabilities", {pid: p.get("probability", 0) for pid, p in pbs.items()})
    events = st.setdefault("events", [])

    near_alerts = []
    act_alerts = []
    cond_snapshots = {}
    killed_now = {}
    activated_now = {}

    # 1) 모든 플레이북의 킬·승격·검증 조건 평가
    for pid, pb in pbs.items():
        ks = pb.get("kill_switch") or {}
        for cond in list(ks.get("price") or []) + list(ks.get("auto") or []):
            res = evaluate_condition(cond, price_map, fred_map or {}, axis_baskets, market_date, published_at=pub)
            cond_snapshots[cond["id"]] = res
            if res["triggered"] and pb_states.get(pid) != "SUSPENDED":
                killed_now[pid] = res
            elif res["near"] and pb_states.get(pid) != "SUSPENDED":
                near_alerts.append({"playbook": pid, "kind": "kill_switch", **res})

        at = pb.get("activation_trigger") or {}
        for cond in (at.get("auto") or []):
            res = evaluate_condition(cond, price_map, fred_map or {}, axis_baskets, market_date, published_at=pub)
            cond_snapshots[cond["id"]] = res
            if res["triggered"]:
                activated_now[pid] = res
            elif res["near"] and pb_states.get(pid) in ("STANDBY", "ALERT"):
                near_alerts.append({"playbook": pid, "kind": "activation_trigger", **res})

        for cond in ((pb.get("milestones") or {}).get("auto") or []):
            res = evaluate_condition(cond, price_map, fred_map or {}, axis_baskets, market_date, published_at=pub)
            cond_snapshots[cond["id"]] = res
            st.setdefault("milestone_results", {})[cond["id"]] = res

    # 2) 킬 발동 → 즉시 SUSPENDED (판정관·감사관 번복 불가)
    for pid, res in killed_now.items():
        pb_states[pid] = "SUSPENDED"
        events.append({
            "date": market_date,
            "what": f"{pid} → SUSPENDED (가격 킬 발동)",
            "condition_id": res["id"],
            "value": res["current_value"],
        })

    # 3) ACTIVE 전환 규칙
    cur_active = st.get("active_id")
    if cur_active and pb_states.get(cur_active) == "SUSPENDED":
        # ACTIVE가 내려감 → 승격 조건이 켜진 대기 플레이북 중 확률이 높은 쪽으로 승격
        cands = [pid for pid in activated_now if pb_states.get(pid) != "SUSPENDED" and pid != cur_active]
        if cands:
            winner = max(cands, key=lambda x: (probs.get(x, 0), x == "PIVOT"))
            pb_states[winner] = "ACTIVE"
            st["active_id"] = winner
            res = activated_now[winner]
            events.append({
                "date": market_date,
                "what": f"{winner} → ACTIVE (승격)",
                "condition_id": res["id"],
                "value": res["current_value"],
            })
        else:
            st["active_id"] = None
            events.append({
                "date": market_date,
                "what": "ACTIVE 없음(북극성 보류)",
                "condition_id": killed_now[cur_active]["id"],
                "value": killed_now[cur_active]["current_value"],
            })
    elif cur_active and pb_states.get(cur_active) == "ACTIVE":
        # ACTIVE가 살아 있는데 대기 플레이북 승격 조건만 켜진 경우
        for pid, res in activated_now.items():
            if pid == cur_active or pb_states.get(pid) == "SUSPENDED":
                continue
            if stress_auto_switch and pid == "STRESS":
                pb_states[cur_active] = "STANDBY"
                pb_states["STRESS"] = "ACTIVE"
                st["active_id"] = "STRESS"
                events.append({
                    "date": market_date,
                    "what": "STRESS → ACTIVE (즉시 전환 옵션)",
                    "condition_id": res["id"],
                    "value": res["current_value"],
                })
            else:
                act_alerts.append({
                    "date": market_date,
                    "playbook": pid,
                    "condition_id": res["id"],
                    "value": res["current_value"],
                    "message": f"{pid} 승격 조건({res['id']}) 발동 — ACTIVE 유지, 다음 주간판에서 전환 판정",
                })

    # 4) 합리화 경보 판정
    st["rationalization_alert"] = evaluate_rationalization_alert(q_doc, st, price_map, market_date)
    st["near_trigger_alerts"] = near_alerts
    st["activation_alerts"] = act_alerts
    st["condition_snapshots"] = cond_snapshots
    st["last_evaluated"] = market_date
    return st


def apply_quarterly_premise_check(theses: list, q_doc: dict, active_state: dict, market_date: str):
    """3단계 연동 시(enabled=True) 데일리 활성 시나리오 중 ACTIVE premise_tags.rates와 충돌하는 것에 premise_check=True 부여 (삭제 금지)."""
    if not active_state or not active_state.get("enabled"):
        return
    active_id = active_state.get("active_id")
    if not active_id:
        return
    pb = next((p for p in (q_doc.get("playbooks") or []) if p.get("id") == active_id), None)
    q_rates = str(((pb or {}).get("macro_premise") or {}).get("premise_tags", {}).get("rates") or "").upper()
    if not q_rates:
        return
    q_hawk = q_rates in HAWKISH_RATES
    q_dove = q_rates in DOVISH_RATES
    for th in (theses or []):
        st = str(th.get("macro_stance") or "").upper()
        conflict = (q_hawk and st in DOVISH_RATES) or (q_dove and st in HAWKISH_RATES)
        if conflict:
            th["premise_check"] = True
            prev_reason = th.get("premise_check_reason") or ""
            add_msg = f"분기 전망 ACTIVE({active_id}) 금리 전제({q_rates})와 충돌"
            th["premise_check_reason"] = f"{prev_reason} · {add_msg}".strip(" ·")
            th["premise_check_asof"] = market_date
