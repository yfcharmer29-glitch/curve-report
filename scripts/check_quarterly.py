"""
Curve Report v2.2 — 분기 전망 Python 하드 블록 검사기 (scripts/check_quarterly.py)

검사 6종 (불합격 시 종료 코드 1, 결과는 data/checks_quarterly.json 저장):
  Q1 구조       : 플레이북 3개(BASE·PIVOT·STRESS), 확률 합 100, ACTIVE 1개 이하,
                  플레이북마다 kill_switch.price 1개 이상 & milestones.auto 1개 이상,
                  기계 조건 칸 완비, EVENT expect 숫자 범위, ACTIONABLE 필드 금지
  Q2 날짜       : C2 규칙 적용 (is_stale FRED 값을 당일 표현과 쓰거나 날짜 꼬리표 누락 시 불합격 + futures_snapshot 누출)
  Q3 상대수익   : 기간 확장(명시 없으면 1M) — '버텼다·주도·강했다'를 쓴 업종·종목·바구니의 SPY 초과수익 > 0
  Q4 금지 표현  : check_terms.json의 valuation_words + trade_directive_words (news_quote 원문 인용 예외)
  Q5 전제 분리  : PIVOT과 STRESS는 BASE의 core_tags 중 최소 하나에서 다른 값이어야 함
  Q6 작업대 보호: 실행 전후 data/lines.json SHA-256 해시 완전 일치

사용법:
  python scripts/check_quarterly.py --quarter 2027-Q1
  python scripts/check_quarterly.py --quarterly data/quarterly/TEST-Q0.json --facts data/quarterly_facts.json
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
QUARTERLY_DIR = os.path.join(DATA_DIR, "quarterly")
CHECKS_Q_PATH = os.path.join(DATA_DIR, "checks_quarterly.json")
TERMS_PATH = os.path.join(DATA_DIR, "check_terms.json")
LINES_PATH = os.path.join(DATA_DIR, "lines.json")
Q_FACTS_PATH = os.path.join(DATA_DIR, "quarterly_facts.json")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_report  # noqa: E402

VALID_STATES = {"ACTIVE", "STANDBY", "ALERT", "SUSPENDED"}
VALID_RULES = {"hold_until_expiry", "touch_by_expiry", "close_at_expiry"}
VALID_HORIZONS = {"1M", "3M", "6M"}
PREMISE_ENUMS = {
    "rates": {
        "HIGHER_FOR_LONGER", "REFLATION", "HAWKISH_TIGHTENING", "INFLATION_REACCEL",
        "DISINFLATION_CUTS", "RECESSION_EASING", "DOVISH_PIVOT", "RATE_PLUNGE", "NEUTRAL_HOLD",
    },
    "credit": {"TIGHT_BENIGN", "STRESS_WIDENING", "CRUNCH_FREEZE", "HEALING_NARROWING"},
    "ai_capex": {"ACCEL_BROAD", "SELECTIVE_EARNERS", "PLATEAU_DIGEST", "CONTRACTION_CUT"},
    "earnings": {"BROAD_ACCEL", "BIFURCATED_K", "MARGIN_SQUEEZE", "RECESSION_DROP"},
    "liquidity": {"EXPANDING", "NEUTRAL_FLAT", "DRAINING", "EMERGENCY_INJECT"},
}
VALID_SOURCE_TYPES = {"실적 발표", "가이던스", "10-Q/10-K", "연준", "정부 통계", "신용평가"}


def load_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def file_sha256(path):
    if not path or not os.path.exists(path):
        return None
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def iter_quarterly_sentences(q_doc, skip_keys, skip_news_quote=False):
    """분기 JSON의 모든 해설 문장을 (경로, 문장)으로 순회해요. skip_news_quote=True면 news_quote 블록을 건너뜀."""
    skip_extra = set(skip_keys or ()) | {
        "quarter", "published_at", "revision", "status", "lock_sha256",
        "as_of_date", "equity_asof", "fred_asof", "axis_id", "premise_tags", "core_tags",
        "grade_rule", "basis", "direction", "expires", "check_by", "source_type", "unit", "horizon",
    }

    def walk(node, path):
        if isinstance(node, dict):
            if skip_news_quote and node.get("type") == "news_quote":
                return
            for k, v in node.items():
                if k in skip_extra:
                    continue
                yield from walk(v, f"{path}.{k}" if path else k)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                yield from walk(v, f"{path}[{i}]")
        elif isinstance(node, str):
            for s in check_report.SENT_SPLIT.split(node):
                s = s.strip()
                if s:
                    yield path, s

    yield from walk(q_doc, "")


def _validate_machine_cond(cond, field_path, fails):
    if not isinstance(cond, dict):
        fails.append({"check": "Q1", "field": field_path, "sentence": "", "reason": "기계 조건이 객체(dict)가 아니에요"})
        return
    req = ("id", "target", "level", "direction", "basis", "days", "expires", "grade_rule")
    miss = [k for k in req if cond.get(k) in (None, "", [])]
    if miss:
        fails.append({"check": "Q1", "field": field_path, "sentence": "", "reason": f"기계 조건 필수 칸 누락: {', '.join(miss)}"})
        return
    if cond["direction"] not in ("above", "below"):
        fails.append({"check": "Q1", "field": field_path, "sentence": "", "reason": f"direction은 above/below여야 해요({cond['direction']})"})
    if cond["basis"] != "close":
        fails.append({"check": "Q1", "field": field_path, "sentence": "", "reason": f"basis는 'close'여야 해요({cond['basis']})"})
    if cond["grade_rule"] not in VALID_RULES:
        fails.append({"check": "Q1", "field": field_path, "sentence": "", "reason": f"grade_rule 오류({cond['grade_rule']})"})
    try:
        float(cond["level"])
        days = int(cond["days"])
        if days < 1:
            raise ValueError("days < 1")
        dt.date.fromisoformat(str(cond["expires"])[:10])
    except Exception:
        fails.append({"check": "Q1", "field": field_path, "sentence": "", "reason": "level·days(>=1)·expires(YYYY-MM-DD) 형식이 잘못됐어요"})


def _validate_event_metric(ev, field_path, fails):
    if not isinstance(ev, dict):
        fails.append({"check": "Q1", "field": field_path, "sentence": "", "reason": "EVENT 항목이 객체가 아니에요"})
        return
    if "expect" in ev:
        exp = ev.get("expect")
        if not isinstance(exp, dict) or not exp:
            fails.append({"check": "Q1", "field": f"{field_path}.expect", "sentence": "", "reason": "EVENT expect는 플레이북별 숫자 범위([하한, 상한])여야 해요"})
        else:
            intervals = []
            for pk, rng in exp.items():
                if not (isinstance(rng, (list, tuple)) and len(rng) == 2):
                    fails.append({"check": "Q1", "field": f"{field_path}.expect.{pk}", "sentence": "", "reason": f"EVENT expect.{pk}가 2원소 구간 [하한, 상한)이 아니에요({rng})"})
                    continue
                lo, hi = rng[0], rng[1]
                lo_ok = (lo is None) or isinstance(lo, (int, float))
                hi_ok = (hi is None) or isinstance(hi, (int, float))
                if (not lo_ok) or (not hi_ok) or (lo is None and hi is None):
                    fails.append({"check": "Q1", "field": f"{field_path}.expect.{pk}", "sentence": "", "reason": f"EVENT expect.{pk} 경계는 숫자(또는 외곽 열린 경계 null)여야 해요({rng})"})
                    continue
                if lo is not None and hi is not None and lo >= hi:
                    fails.append({"check": "Q1", "field": f"{field_path}.expect.{pk}", "sentence": "", "reason": f"EVENT expect.{pk} 반열린 구간 [하한, 상한)은 하한 < 상한이어야 해요({rng})"})
                    continue
                intervals.append((pk, float("-inf") if lo is None else float(lo), float("inf") if hi is None else float(hi)))
            # 한 EVENT 안의 플레이북 구간 [하한, 상한)이 서로 겹치면 불합격 (2026-12-12 v2)
            for i in range(len(intervals)):
                for j in range(i + 1, len(intervals)):
                    p1, a1, b1 = intervals[i]
                    p2, a2, b2 = intervals[j]
                    if max(a1, a2) < min(b1, b2):
                        fails.append({
                            "check": "Q1", "field": f"{field_path}.expect", "sentence": "",
                            "reason": f"EVENT 구간이 서로 겹쳐요: {p1}[{a1}, {b1}) vs {p2}[{a2}, {b2}) (반열린 구간으로 비중복 분리 필수)",
                        })
    st = ev.get("source_type")
    if st and st not in VALID_SOURCE_TYPES:
        fails.append({"check": "Q1", "field": f"{field_path}.source_type", "sentence": "", "reason": f"허용되지 않은 1차 자료 유형({st})"})


def check_q1(q_doc):
    fails = []
    # ACTIONABLE 필드 존재 전면 금지
    def scan_actionable(node, path):
        if isinstance(node, dict):
            for k, v in node.items():
                if "actionable" in str(k).lower():
                    fails.append({"check": "Q1", "field": f"{path}.{k}" if path else k, "sentence": "", "reason": f"분기 전망에 금지된 '{k}' 필드가 있어요(종목 역할은 thermometers만 허용)"})
                scan_actionable(v, f"{path}.{k}" if path else k)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                scan_actionable(v, f"{path}[{i}]")

    scan_actionable(q_doc, "")

    pbs = q_doc.get("playbooks")
    if not isinstance(pbs, list) or len(pbs) != 3:
        fails.append({"check": "Q1", "field": "playbooks", "sentence": "", "reason": f"플레이북은 정확히 3개(BASE·PIVOT·STRESS)여야 해요(현재 {0 if not isinstance(pbs, list) else len(pbs)}개)"})
        return fails

    ids = {p.get("id") for p in pbs if isinstance(p, dict)}
    if ids != {"BASE", "PIVOT", "STRESS"}:
        fails.append({"check": "Q1", "field": "playbooks", "sentence": "", "reason": f"플레이북 id는 BASE·PIVOT·STRESS여야 해요(현재 {sorted(str(x) for x in ids)})"})

    probs = [p.get("probability") for p in pbs]
    if not all(isinstance(x, (int, float)) for x in probs):
        fails.append({"check": "Q1", "field": "playbooks.probability", "sentence": "", "reason": "플레이북 확률이 숫자가 아니에요"})
    else:
        total = round(sum(probs), 4)
        if abs(total - 100.0) > 1e-6:
            fails.append({"check": "Q1", "field": "playbooks.probability", "sentence": "", "reason": f"세 플레이북 확률 합이 {total}이에요(반드시 100이어야 해요)"})

    active_cnt = sum(1 for p in pbs if p.get("state") == "ACTIVE")
    if active_cnt > 1:
        fails.append({"check": "Q1", "field": "playbooks.state", "sentence": "", "reason": f"ACTIVE 플레이북이 {active_cnt}개예요(언제나 1개 이하여야 해요)"})

    for idx, p in enumerate(pbs):
        pid = p.get("id") or f"pb[{idx}]"
        if p.get("state") not in VALID_STATES:
            fails.append({"check": "Q1", "field": f"playbooks[{pid}].state", "sentence": "", "reason": f"허용되지 않은 상태 값({p.get('state')})"})

        ks = p.get("kill_switch") or {}
        ks_price = ks.get("price") or []
        if not isinstance(ks_price, list) or len(ks_price) < 1:
            fails.append({"check": "Q1", "field": f"playbooks[{pid}].kill_switch.price", "sentence": "", "reason": f"{pid}에 가격 킬 조건(kill_switch.price)이 최소 1개 필요해요"})
        for j, c in enumerate(ks_price):
            _validate_machine_cond(c, f"playbooks[{pid}].kill_switch.price[{j}]", fails)
        for j, c in enumerate(ks.get("auto") or []):
            _validate_machine_cond(c, f"playbooks[{pid}].kill_switch.auto[{j}]", fails)
        for j, ev in enumerate(ks.get("event") or []):
            _validate_event_metric(ev, f"playbooks[{pid}].kill_switch.event[{j}]", fails)

        at = p.get("activation_trigger") or {}
        if at.get("auto"):
            comb = at.get("combine")
            if comb not in ("all", "any"):
                fails.append({"check": "Q1", "field": f"playbooks[{pid}].activation_trigger.combine", "sentence": "", "reason": f"{pid} activation_trigger에 combine('all'|'any') 칸이 필요해요(현재 {comb})"})
        for j, c in enumerate(at.get("auto") or []):
            _validate_machine_cond(c, f"playbooks[{pid}].activation_trigger.auto[{j}]", fails)
        for j, ev in enumerate(at.get("event") or []):
            _validate_event_metric(ev, f"playbooks[{pid}].activation_trigger.event[{j}]", fails)

        ms = p.get("milestones") or {}
        ms_auto = ms.get("auto") or []
        if not isinstance(ms_auto, list) or len(ms_auto) < 1:
            fails.append({"check": "Q1", "field": f"playbooks[{pid}].milestones.auto", "sentence": "", "reason": f"{pid}에 AUTO_METRIC(milestones.auto)이 최소 1개 필요해요"})
        for j, c in enumerate(ms_auto):
            _validate_machine_cond(c, f"playbooks[{pid}].milestones.auto[{j}]", fails)
            if isinstance(c, dict) and c.get("horizon") and c["horizon"] not in VALID_HORIZONS:
                fails.append({"check": "Q1", "field": f"playbooks[{pid}].milestones.auto[{j}].horizon", "sentence": "", "reason": f"만기(horizon)는 1M·3M·6M 중 하나여야 해요({c['horizon']})"})
        for j, ev in enumerate(ms.get("event") or []):
            _validate_event_metric(ev, f"playbooks[{pid}].milestones.event[{j}]", fails)

    # 바구니 1차 근거 필수 + 플레이북 간 바구니 종목 중복 금지 (사용자 12/12 결정)
    cite_by_id = {}
    for c in (q_doc.get("citations") or []):
        if isinstance(c, dict) and c.get("id") is not None:
            cite_by_id[c["id"]] = c

    TICKER_ALIASES = {
        "PANW": ["panw", "palo alto", "팔로알토"],
        "FTNT": ["ftnt", "fortinet", "포티넷"],
        "CRWD": ["crwd", "crowdstrike", "크라우드스트라이크"],
        "OKTA": ["okta", "옥타"],
        "APP": ["app", "applovin", "앱러빈"],
        "PLTR": ["pltr", "palantir", "팔란티어"],
        "U": ["unity", "유니티"],
        "ABNB": ["abnb", "airbnb", "에어비앤비"],
        "AVGO": ["avgo", "broadcom", "브로드컴"],
        "MU": ["micron", "마이크론"],
        "AMD": ["amd", "advanced micro"],
        "NVDA": ["nvda", "nvidia", "엔비디아"],
        "ORCL": ["orcl", "oracle", "오라클"],
        "PWR": ["pwr", "quanta", "콴타"],
        "PG": ["procter", "p&g", "프록터"],
        "KO": ["coca-cola", "coca cola", "코카콜라"],
        "MCK": ["mck", "mckesson", "맥케슨"],
        "CAH": ["cah", "cardinal health", "카디널"],
        "COR": ["cor", "cencora", "센코라"],
        "ANT": ["anthropic", "앤트로픽"],
    }
    PRIMARY_FILING_KWS = ("실적", "가이던스", "10-q", "10-k", "s-1", "8-k", "earnings", "guidance", "form 10", "분기 보고서")

    def _cite_matches_ticker_primary(c: dict, ticker: str) -> bool:
        if not isinstance(c, dict):
            return False
        grade = str(c.get("grade") or "").strip()
        if grade and grade != "1차":
            return False
        if not grade and c.get("tier") != 1:
            return False
        blob = f"{c.get('source', '')} {c.get('title', '')}".lower()
        if not any(kw in blob for kw in PRIMARY_FILING_KWS):
            return False
        tk_u = str(ticker).upper()
        if re.search(rf"(?<![A-Za-z]){re.escape(tk_u)}(?![A-Za-z])", f"{c.get('source', '')} {c.get('title', '')}"):
            return True
        aliases = TICKER_ALIASES.get(tk_u, [])
        return any(al in blob for al in aliases)

    basket_owners = {}
    for p in pbs:
        pid = p.get("id") or ""
        for ax_idx, ax in enumerate(p.get("long_axes") or []):
            if not isinstance(ax, dict):
                continue
            aid = ax.get("axis_id") or f"axis[{ax_idx}]"
            ev_ids = ax.get("evidence") or []
            ev_cites = [cite_by_id[eid] for eid in ev_ids if eid in cite_by_id]
            for tk in (ax.get("basket") or []):
                tk_u = str(tk).upper().strip()
                if not tk_u:
                    continue
                basket_owners.setdefault(tk_u, set()).add(pid)
                if cite_by_id:
                    if not any(_cite_matches_ticker_primary(c, tk_u) for c in ev_cites):
                        fails.append({
                            "check": "Q1",
                            "field": f"playbooks[{pid}].long_axes[{aid}].basket",
                            "sentence": "",
                            "reason": f"{pid}.{aid} 바구니 종목 {tk_u}에 대응하는 1차 실적·10-Q·가이던스 출처가 evidence({ev_ids})에 없어요",
                        })

    for tk_u, owners in sorted(basket_owners.items()):
        if len(owners) > 1:
            fails.append({
                "check": "Q1",
                "field": "playbooks.long_axes.basket",
                "sentence": "",
                "reason": f"종목 {tk_u}가 서로 다른 플레이북({', '.join(sorted(owners))})의 long_axes 바구니에 동시에 들어 있어요",
            })

    return fails


def check_q2(q_doc, q_facts, terms):
    """Q2 날짜: C2 규칙 그대로 적용. FRED stale 값을 당일 값처럼 쓰면 불합격 + futures_snapshot 수치 금지."""
    fails = []
    snap = q_doc.get("macro_regime_snapshot") or {}
    f_snap = (q_facts or {}).get("macro_regime_snapshot") or {}
    equity_asof = f_snap.get("equity_asof") or snap.get("equity_asof") or (q_facts or {}).get("market_date") or ""

    # 스냅샷 항목별 as_of_date 검사
    for idx, it in enumerate(snap.get("items") or []):
        if isinstance(it, dict) and not it.get("as_of_date"):
            fails.append({"check": "Q2", "field": f"macro_regime_snapshot.items[{idx}]", "sentence": "", "reason": f"{it.get('id') or idx}에 as_of_date가 없어요"})

    # stale 항목 목록 수집 (facts 우선, 없으면 q_doc 스냅샷)
    src_items = f_snap.get("items") or snap.get("items") or []
    words = terms.get("macro_item_words") or {}
    same_day = terms.get("same_day_words") or []
    tags = terms.get("stale_tags") or []

    stale = []
    for it in src_items:
        if not isinstance(it, dict) or it.get("value") is None:
            continue
        asof = it.get("as_of_date") or it.get("asof") or ""
        is_stale = bool(it.get("is_stale")) or (bool(asof) and bool(equity_asof) and asof < equity_asof)
        if not is_stale:
            continue
        iid = it.get("id")
        v = float(it["value"])
        pats = [check_report.num_pattern(v, 2)]
        if iid == "hy_oas":
            pats.append(re.compile(r"(?<![\d])" + str(int(round(v * 100))) + r"\s*bp"))
        if iid == "icsa":
            pats.append(check_report.num_pattern(v, 1))
            pats.append(check_report.num_pattern(v, 0))
        stale.append((iid, it, pats, asof))

    # 선물 스냅샷(NQ=F, ES=F) 본문 수치 누출 검사
    fut_checks = []
    for sym, rec in ((q_facts or {}).get("futures_snapshot") or {}).items():
        if isinstance(rec, dict) and rec.get("close") is not None and rec.get("reference_only"):
            t = rec.get("time") or rec.get("as_of_date") or ""
            if "_afterhours" in sym or (equity_asof and t > equity_asof):
                val = float(rec["close"])
                fut_checks.append((sym, rec, [check_report.num_pattern(val, 0), check_report.num_pattern(val, 1), check_report.num_pattern(val, 2)]))

    for field, s in iter_quarterly_sentences(q_doc, terms.get("skip_keys"), skip_news_quote=False):
        for iid, it, pats, asof in stale:
            if not any(p.search(s) for p in pats):
                continue
            if words.get(iid) and not any(w in s for w in words[iid]):
                continue
            tagged = any(t in s for t in tags) or (asof and (asof in s or f"{int(asof[5:7])}/{int(asof[8:10])}" in s))
            sd = [w for w in same_day if w in s]
            if not tagged:
                fails.append({"check": "Q2", "field": field, "sentence": s, "reason": f"{it.get('name')} 값은 {asof} 기준(하루 늦은 FRED/지표 값)인데 날짜 꼬리표가 없어요"})
            elif sd:
                fails.append({"check": "Q2", "field": field, "sentence": s, "reason": f"하루 늦은 {it.get('name')}({asof} 기준) 값을 '{sd[0]}' 같은 당일 표현과 함께 썼어요"})
        for sym, rec, pats in fut_checks:
            if any(p.search(s) for p in pats):
                fails.append({"check": "Q2", "field": field, "sentence": s, "reason": f"참고용 선물 스냅샷({sym} {rec.get('close')})을 본문 숫자로 썼어요"})
    return fails


def _detect_period(text):
    if re.search(r"1년|1Y|연간|12개월", text, re.I):
        return "1y"
    if re.search(r"6개월|6M|반기", text, re.I):
        return "6m"
    if re.search(r"3개월|3M|분기", text, re.I):
        return "3m"
    if re.search(r"1개월|1M|한\s*달", text, re.I):
        return "1m"
    return "1m"


def check_q3(q_doc, q_facts, terms):
    """Q3 상대수익(기간 확장): '버텼다·주도·강했다'를 쓴 업종·종목·바구니는 해당 기간(명시 없으면 1M) SPY 초과수익 > 0."""
    fails = []
    if not q_facts:
        return fails

    hold_words = terms.get("quarterly_hold_words") or terms.get("hold_words") or []
    excl = terms.get("hold_exclude") or []
    crash = terms.get("crash_context") or []

    # 1) 업종별 기간별 SPY 초과수익 맵
    ind_map = {}
    for row in ((q_facts.get("industry_quarterly") or {}).get("industries") or []):
        name = row.get("industry")
        if name:
            ind_map[name] = row

    # 2) 종목/ETF별 기간별 SPY 초과수익 맵
    tk_map = dict(q_facts.get("ticker_rel_perf") or {})
    for row in ((q_facts.get("top_layer_etf_rel") or {}).get("rows") or []):
        sym = row.get("symbol")
        if sym and sym not in tk_map:
            tk_map[sym] = row

    # 3) 플레이북 long_axes 바구니 중앙값 계산
    basket_map = {}
    for pb in (q_doc.get("playbooks") or []):
        for ax in (pb.get("long_axes") or []):
            ax_name = ax.get("name") or ax.get("axis_id")
            if not ax_name:
                continue
            rec = {"aliases": [ax_name]}
            if ax.get("axis_id"):
                rec["aliases"].append(ax["axis_id"])
            for p in ("1m", "3m", "6m", "1y"):
                vals = [tk_map[t].get(f"ex_spy_{p}") for t in (ax.get("basket") or []) if t in tk_map and tk_map[t].get(f"ex_spy_{p}") is not None]
                rec[f"ex_spy_{p}"] = round(statistics.median(vals), 2) if vals else None
            basket_map[ax_name] = rec

    ind_aliases = dict(terms.get("industry_aliases") or {})
    tk_aliases = dict(terms.get("ticker_aliases") or {})

    for field, s in iter_quarterly_sentences(q_doc, terms.get("skip_keys"), skip_news_quote=True):
        sent_period = _detect_period(s)
        for cl in check_report.split_clauses(check_report.QUOTE_RE.sub(" ", s)):
            c_clean = cl
            for e in excl:
                c_clean = c_clean.replace(e, " ")
            hw = [w for w in hold_words if w in c_clean] + [w for w in crash if w in cl]
            if not hw:
                continue
            period = _detect_period(cl) if re.search(r"1년|1Y|6개월|6M|3개월|3M|1개월|1M|한\s*달", cl, re.I) else sent_period
            key = f"ex_spy_{period}"

            # 업종 대조
            for ind_name, row in ind_map.items():
                names_to_check = [ind_name] + list(ind_aliases.get(ind_name) or [])
                if any(n and n.lower() in cl.lower() for n in names_to_check):
                    ex = row.get(key)
                    if ex is not None and ex <= 0:
                        fails.append({
                            "check": "Q3", "field": field, "sentence": s,
                            "reason": f"'{hw[0]}' 표현인데 업종 '{ind_name}'의 {period.upper()} SPY 초과수익이 {ex:+.2f}%p예요(0 이하)",
                        })

            # 종목/ETF 대조
            for t in sorted(check_report._mentioned_tickers(cl, tk_map.keys(), tk_aliases)):
                ex = tk_map[t].get(key)
                if ex is not None and ex <= 0:
                    fails.append({
                        "check": "Q3", "field": field, "sentence": s,
                        "reason": f"'{hw[0]}' 표현인데 {t}의 {period.upper()} SPY 초과수익이 {ex:+.2f}%p예요(0 이하)",
                    })

            # 바구니 대조
            for bname, rec in basket_map.items():
                if any(a in cl for a in rec["aliases"]):
                    ex = rec.get(key)
                    if ex is not None and ex <= 0:
                        fails.append({
                            "check": "Q3", "field": field, "sentence": s,
                            "reason": f"'{hw[0]}' 표현인데 바구니 '{bname}'의 {period.upper()} SPY 초과수익 중앙값이 {ex:+.2f}%p예요(0 이하)",
                        })

    return fails


def check_q4(q_doc, terms):
    """Q4 금지 표현: 밸류에이션(싸다/저평가/고평가/비싸다/착각 등) + 매매 지시 단어. news_quote 원문 인용은 예외."""
    fails = []
    val_words = terms.get("valuation_words") or ["싸다", "저평가", "고평가", "비싸다", "밸류에이션 매력", "착각"]
    trade_words = terms.get("trade_directive_words") or ["매수하세요", "담으세요", "팔아라", "사세요", "지금 들어가세요", "비중 늘리세요"]

    for field, s in iter_quarterly_sentences(q_doc, terms.get("skip_keys"), skip_news_quote=True):
        # 조건 자체 설명이나 원문 인용이 아닌 서술 문장 검사
        for w in val_words:
            if w in s:
                fails.append({"check": "Q4", "field": field, "sentence": s, "reason": f"금지된 밸류에이션/주관 표현 '{w}'이(가) 들어 있어요(사용자 12/2 원칙)"})
                break
        for w in trade_words:
            if w in s:
                fails.append({"check": "Q4", "field": field, "sentence": s, "reason": f"금지된 매매 지시 표현 '{w}'이(가) 들어 있어요(헌법 제2조)"})
                break
    return fails


def check_q5(q_doc):
    """Q5 전제 분리: PIVOT과 STRESS는 BASE의 core_tags 가운데 최소 하나에서 다른 값이어야 함."""
    fails = []
    pbs = {p.get("id"): p for p in (q_doc.get("playbooks") or []) if isinstance(p, dict)}
    base = pbs.get("BASE")
    if not base:
        return fails

    # 열거값 유효성 검사
    for pid, pb in pbs.items():
        mp = pb.get("macro_premise") or {}
        ptags = mp.get("premise_tags") or {}
        for k, allowed in PREMISE_ENUMS.items():
            v = ptags.get(k)
            if v not in allowed:
                fails.append({"check": "Q5", "field": f"playbooks[{pid}].macro_premise.premise_tags.{k}", "sentence": "", "reason": f"premise_tags.{k} 값({v})이 고정 열거값에 없어요"})

    base_mp = base.get("macro_premise") or {}
    base_tags = base_mp.get("premise_tags") or {}
    core_tags = base_mp.get("core_tags") or []
    if not isinstance(core_tags, list) or not (1 <= len(core_tags) <= 2) or any(k not in PREMISE_ENUMS for k in core_tags):
        fails.append({"check": "Q5", "field": "playbooks[BASE].macro_premise.core_tags", "sentence": "", "reason": f"BASE의 core_tags는 premise_tags 키 중 1~2개여야 해요({core_tags})"})
        return fails

    for pid in ("PIVOT", "STRESS"):
        pb = pbs.get(pid)
        if not pb:
            continue
        other_tags = (pb.get("macro_premise") or {}).get("premise_tags") or {}
        diffs = [k for k in core_tags if other_tags.get(k) != base_tags.get(k)]
        if not diffs:
            fails.append({
                "check": "Q5",
                "field": f"playbooks[{pid}].macro_premise.premise_tags",
                "sentence": "",
                "reason": f"{pid}의 premise_tags가 BASE의 core_tags({core_tags})와 모두 같아요(최소 1개 이상 달라야 해요)",
            })
    return fails


def check_q6(lines_path, expected_sha):
    """Q6 작업대 보호: 실행 전후 data/lines.json SHA-256 해시 완전 일치."""
    fails = []
    if not expected_sha:
        return fails
    cur_sha = file_sha256(lines_path)
    if cur_sha != expected_sha:
        fails.append({
            "check": "Q6",
            "field": "data/lines.json",
            "sentence": "",
            "reason": f"실행 중 data/lines.json이 수정됐어요(전 {expected_sha[:12]} ≠ 후 {str(cur_sha)[:12]}). 감시선은 제안 목록에만 적어야 해요",
        })
    return fails


def run_quarterly_checks(q_doc, q_facts=None, terms=None, lines_path=LINES_PATH, lines_hash_before=None):
    terms = terms or load_json(TERMS_PATH, {})
    expected_lines_sha = lines_hash_before or (q_facts or {}).get("lines_sha256_before")
    fails = []
    fails.extend(check_q1(q_doc))
    fails.extend(check_q2(q_doc, q_facts, terms))
    fails.extend(check_q3(q_doc, q_facts, terms))
    fails.extend(check_q4(q_doc, terms))
    fails.extend(check_q5(q_doc))
    fails.extend(check_q6(lines_path, expected_lines_sha))

    seen, uniq = set(), []
    for x in fails:
        k = (x["check"], x["field"], x["sentence"], x["reason"])
        if k not in seen:
            seen.add(k)
            uniq.append(x)
    return uniq


def main():
    ap = argparse.ArgumentParser(description="Curve Report v2.2 분기 전망 Python 하드 블록 검사기 (Q1~Q6)")
    ap.add_argument("--quarter", type=str, default=None, help="대상 분기 (예: TEST-Q0, 2027-Q1)")
    ap.add_argument("--quarterly", type=str, default=None, help="검사할 분기 JSON 경로 직접 지정")
    ap.add_argument("--facts", type=str, default=Q_FACTS_PATH, help="분기 facts JSON 경로")
    ap.add_argument("--lines-path", type=str, default=LINES_PATH, help="검사할 lines.json 경로")
    ap.add_argument("--lines-hash-before", type=str, default=None, help="실행 전 lines.json SHA-256 해시")
    ap.add_argument("--output", type=str, default=CHECKS_Q_PATH, help="결과 저장 경로 (기본: data/checks_quarterly.json)")
    ap.add_argument("--no-save", action="store_true", help="파일 저장 없이 검사 결과만 출력")
    args = ap.parse_args()

    q_path = args.quarterly
    if not q_path:
        if not args.quarter:
            print("[오류] --quarter 또는 --quarterly 경로를 지정하세요.", file=sys.stderr)
            sys.exit(1)
        q_path = os.path.join(QUARTERLY_DIR, f"{args.quarter}.json")

    q_doc = load_json(q_path, None)
    if not q_doc:
        print(f"[오류] 분기 JSON을 읽지 못했어요: {q_path}", file=sys.stderr)
        sys.exit(1)

    q_facts = load_json(args.facts, {}) if args.facts and os.path.exists(args.facts) else {}
    terms = load_json(TERMS_PATH, {})
    quarter = args.quarter or (q_doc.get("meta") or {}).get("quarter") or os.path.splitext(os.path.basename(q_path))[0]

    fails = run_quarterly_checks(q_doc, q_facts=q_facts, terms=terms, lines_path=args.lines_path, lines_hash_before=args.lines_hash_before)
    doc = {
        "quarter": quarter,
        "quarterly_path": os.path.relpath(q_path, ROOT) if os.path.abspath(q_path).startswith(os.path.abspath(ROOT)) else q_path,
        "quarterly_sha256": file_sha256(q_path),
        "checked_at": dt.datetime.now().isoformat(timespec="seconds"),
        "passed": not fails,
        "failures": fails,
    }
    if not args.no_save:
        os.makedirs(os.path.dirname(args.output), exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=2)

    if fails:
        print(f"QUARTERLY CHECKS FAIL ({quarter}): {len(fails)}건")
        for x in fails:
            print(f"  [{x['check']}] {x['field']}: {x['reason']}" + (f" — \"{x['sentence'][:140]}\"" if x["sentence"] else ""))
        sys.exit(1)
    print(f"QUARTERLY CHECKS PASS ({quarter}): Q1~Q6 모두 통과")


if __name__ == "__main__":
    main()
