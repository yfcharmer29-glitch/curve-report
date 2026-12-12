"""
Curve Report v2.3 — 분기 전망 Python 하드 블록 검사기 (scripts/check_quarterly.py)

검사 14종 (불합격 시 종료 코드 1, 결과는 data/checks_quarterly.json 저장):
  Q1 구조       : 플레이북 3~4개(BASE·PIVOT·[SLOWDOWN]·STRESS), 확률 합 100, ACTIVE 1개 이하,
                  kill_switch.price ≥ 1 & milestones.auto ≥ 1, citations[].date 필수,
                  v2.3 모드에서 00막 복기 + 해부 2~3편(또는 '찾지 못함' 명시)
  Q2 날짜       : C2 규칙 적용
  Q3 상대수익   : 기간 확장(명시 없으면 1M) SPY 초과수익 > 0
  Q4 금지 표현  : 밸류에이션 + 매매 지시 단어 금지
  Q5 전제 분리  : 모든 대체 갈래가 ACTIVE의 core_tags 중 최소 1개에서 다를 것
  Q6 작업대 보호: 실행 전후 data/lines.json SHA-256 일치
  Q7 숫자 출처  : 새 블록 15종의 모든 숫자 칸에 유효한 cite 또는 visual_snapshot fact 경로
  Q8 기간       : 분기 rel_bars는 1m·3m·6m·1y만, compare_chart/chart_single ≥ 60거래일 (5일·하루 새 경고)
  Q9 카드 숫자  : 본문·카드·earnings_track 동일 숫자 오차 5% 이내, 카드 period_end ≤ report_date
  Q10 해부 구성 : 해부별 6-3의 9칸 + filing_excerpt ≥ 3, earnings_track ≥ 1, supply_map/cash_clock ≥ 1, reaction_map/est_vs_price ≥ 1, callout rebuttal ≥ 1
  Q11 반응 간극 : '아직 반응하지 않았다·덜 올랐다' 종목은 비교군 내 x ≥ 중앙값 & y ≤ 중앙값 (대체 지표 시 설명 필수)
  Q12 전환 문장 : 킬·승격·전환은 rule_line으로만 (문단 내 조건 문턱 숫자 + 전환 동사 금지)
  Q13 복기      : 4개 분기 카드 1~5·7칸, '시장이 믿었던 것' 출처 날짜 분기 시작 -30일 ~ +21일, snapshot fact, (복기 · …) 링크 실존
  Q14 실적 복기 : earnings_track 최근 4회, 숫자 cite, Python BMO/AMC 반응값 일치, 비교군 ≥ 1
  + C4 문체 경고(비차단, '헤지 겹침' 포함)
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
import quarterly_engine  # noqa: E402

VALID_STATES = {"ACTIVE", "STANDBY", "ALERT", "SUSPENDED"}
VALID_PLAYBOOK_IDS = {"BASE", "PIVOT", "SLOWDOWN", "STRESS"}
REQUIRED_CORE_PLAYBOOKS = {"BASE", "PIVOT", "STRESS"}
V23_BLOCK_TYPES = {
    "quarter_strip", "leadership_heatmap", "belief_vs_outcome", "earnings_track",
    "causal_chain", "cash_clock", "supply_map", "reaction_map", "est_vs_price",
    "filing_excerpt", "scenario_map", "threshold_gauge", "quarter_calendar",
    "event_table", "rule_line",
}
VALID_Q_REL_WINDOWS = {"1m", "3m", "6m", "1y"}
VALID_FCF_DEFS = {"ocf_minus_capex", "company_adjusted"}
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
    if not isinstance(pbs, list) or not (3 <= len(pbs) <= 4):
        fails.append({"check": "Q1", "field": "playbooks", "sentence": "", "reason": f"플레이북은 3~4개(BASE·PIVOT·[SLOWDOWN]·STRESS)여야 해요(현재 {0 if not isinstance(pbs, list) else len(pbs)}개)"})
        return fails

    ids = {p.get("id") for p in pbs if isinstance(p, dict)}
    if not ids.issubset(VALID_PLAYBOOK_IDS) or not REQUIRED_CORE_PLAYBOOKS.issubset(ids) or len(ids) != len(pbs):
        fails.append({"check": "Q1", "field": "playbooks", "sentence": "", "reason": f"플레이북 id는 BASE·PIVOT·[SLOWDOWN]·STRESS 조합이어야 해요(현재 {sorted(str(x) for x in ids)})"})

    # citations[].date 필수 (v2.3 · 11-1)
    for idx_c, c in enumerate(q_doc.get("citations") or []):
        if isinstance(c, dict) and not str(c.get("date") or "").strip():
            fails.append({"check": "Q1", "field": f"citations[{idx_c}].date", "sentence": "", "reason": f"출처 [{c.get('id', idx_c)}]에 발행 날짜(date)가 없어요"})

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
        "MTZ": ["mtz", "mastec", "마스텍"],
        "GEV": ["gev", "ge vernova", "버노바"],
        "ETN": ["etn", "eaton", "이튼"],
        "EME": ["eme", "emcor", "엠코"],
        "VRT": ["vrt", "vertiv", "버티브"],
        "FNV": ["fnv", "franco-nevada", "프랑코"],
        "WPM": ["wpm", "wheaton", "휘튼"],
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

    # v2.3 구조 확인: v2.3 포맷이거나 새 블록이 있으면 00막 복기 + 해부 2~3편(또는 '찾지 못함' 명시) 필수
    blocks = q_doc.get("story_blocks") or []
    is_v23 = (q_doc.get("meta") or {}).get("format") == "v2.3" or any(isinstance(b, dict) and b.get("type") in V23_BLOCK_TYPES for b in blocks)
    if is_v23:
        has_review = any(isinstance(b, dict) and b.get("type") in ("quarter_strip", "belief_vs_outcome") for b in blocks) or bool(q_doc.get("review_4q"))
        if not has_review:
            fails.append({"check": "Q1", "field": "story_blocks", "sentence": "", "reason": "v2.3 분기 전망에 00막 네 분기 복기 블록(quarter_strip·belief_vs_outcome)이 없어요"})
        et_count = sum(1 for b in blocks if isinstance(b, dict) and b.get("type") == "earnings_track")
        not_found_ok = bool(q_doc.get("dissection_not_found")) or any(
            isinstance(b, dict) and (b.get("not_found") or "찾지 못했어요" in str(b.get("text") or ""))
            for b in blocks
        )
        if not (2 <= et_count <= 3) and not not_found_ok:
            fails.append({"check": "Q1", "field": "story_blocks", "sentence": "", "reason": f"v2.3 기업 해부가 {et_count}편이에요(2~3편 또는 '찾지 못함' 명시 블록이 필요해요)"})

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
        if field.startswith("review_4q") or "(복기" in s:
            continue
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

            # 종목/ETF 대조 (SPY는 벤치마크 기준 자체이므로 제외)
            for t in sorted(check_report._mentioned_tickers(cl, tk_map.keys(), tk_aliases)):
                if t == "SPY":
                    continue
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
    """Q5 전제 분리: 모든 대체 갈래가 ACTIVE(없으면 BASE)의 core_tags 중 최소 하나에서 다른 값이어야 함."""
    fails = []
    pbs = {p.get("id"): p for p in (q_doc.get("playbooks") or []) if isinstance(p, dict)}
    if not pbs:
        return fails

    # 열거값 유효성 검사
    for pid, pb in pbs.items():
        mp = pb.get("macro_premise") or {}
        ptags = mp.get("premise_tags") or {}
        for k, allowed in PREMISE_ENUMS.items():
            v = ptags.get(k)
            if v not in allowed:
                fails.append({"check": "Q5", "field": f"playbooks[{pid}].macro_premise.premise_tags.{k}", "sentence": "", "reason": f"premise_tags.{k} 값({v})이 고정 열거값에 없어요"})

    anchor_pb = next((p for p in pbs.values() if p.get("state") == "ACTIVE"), None) or pbs.get("BASE")
    if not anchor_pb:
        return fails
    anchor_id = anchor_pb.get("id") or "BASE"
    anchor_mp = anchor_pb.get("macro_premise") or {}
    anchor_tags = anchor_mp.get("premise_tags") or {}
    core_tags = anchor_mp.get("core_tags") or []
    if not isinstance(core_tags, list) or not (1 <= len(core_tags) <= 2) or any(k not in PREMISE_ENUMS for k in core_tags):
        fails.append({"check": "Q5", "field": f"playbooks[{anchor_id}].macro_premise.core_tags", "sentence": "", "reason": f"{anchor_id}의 core_tags는 premise_tags 키 중 1~2개여야 해요({core_tags})"})
        return fails

    for pid, pb in pbs.items():
        if pid == anchor_id:
            continue
        other_tags = (pb.get("macro_premise") or {}).get("premise_tags") or {}
        diffs = [k for k in core_tags if other_tags.get(k) != anchor_tags.get(k)]
        if not diffs:
            fails.append({
                "check": "Q5",
                "field": f"playbooks[{pid}].macro_premise.premise_tags",
                "sentence": "",
                "reason": f"{pid}의 premise_tags가 {anchor_id}의 core_tags({core_tags})와 모두 같아요(최소 1개 이상 달라야 해요)",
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


def _resolve_snap_fact(snap, path):
    """visual_snapshot 내부 경로(예: quarters.2026-Q1.indices.SPY.ret, rel.PANW.3m)를 조회해요."""
    if not isinstance(snap, dict) or not path:
        return None, False
    segs = [s for s in re.sub(r"\[(\d+)\]", r".\1", str(path)).split(".") if s]
    cur = snap
    for seg in segs:
        if isinstance(cur, list):
            if seg.isdigit() and int(seg) < len(cur):
                cur = cur[int(seg)]
            else:
                hit = next((x for x in cur if isinstance(x, dict) and (x.get("quarter") == seg or x.get("id") == seg or x.get("symbol") == seg)), None)
                if hit is None:
                    return None, False
                cur = hit
        elif isinstance(cur, dict) and seg in cur:
            cur = cur[seg]
        else:
            return None, False
    return cur, (cur is not None)


def _cite_ids_list(val):
    if val is None or val == "":
        return []
    if isinstance(val, int):
        return [val]
    if isinstance(val, str) and val.strip().isdigit():
        return [int(val.strip())]
    if isinstance(val, list):
        out = []
        for x in val:
            if isinstance(x, int):
                out.append(x)
            elif isinstance(x, str) and x.strip().isdigit():
                out.append(int(x.strip()))
        return out
    return []


def _has_number(val) -> bool:
    return bool(re.search(r"\d", str(val or "")))


def check_q7(q_doc):
    """Q7 숫자 출처: 새 블록(7장)의 모든 숫자 칸에 유효한 cite나 visual_snapshot fact 경로가 있어야 해요."""
    fails = []
    cite_ids = {c.get("id") for c in (q_doc.get("citations") or []) if isinstance(c, dict) and c.get("id") is not None}
    snap = q_doc.get("visual_snapshot") or {}

    def _check_cite_or_fact(field, cite_val, fact_val, require_one=True):
        cids = _cite_ids_list(cite_val)
        bad_c = [cid for cid in cids if cid not in cite_ids]
        if bad_c:
            fails.append({"check": "Q7", "field": field, "sentence": "", "reason": f"존재하지 않는 출처 번호(cite={bad_c})를 참조했어요"})
        fact_ok = False
        if fact_val:
            _, fact_ok = _resolve_snap_fact(snap, fact_val)
            if not fact_ok:
                fails.append({"check": "Q7", "field": field, "sentence": "", "reason": f"visual_snapshot에 없는 fact 경로({fact_val})예요"})
        if require_one and not cids and not fact_val:
            fails.append({"check": "Q7", "field": field, "sentence": "", "reason": "숫자 항목에 cite 번호나 visual_snapshot fact 경로가 없어요"})

    for i, b in enumerate(q_doc.get("story_blocks") or []):
        if not isinstance(b, dict):
            continue
        bt = b.get("type")
        if bt == "quarter_strip":
            for qi, qit in enumerate(b.get("quarters") or []):
                for mi, m in enumerate(qit.get("metrics") or []):
                    if m.get("fact") or _has_number(m.get("val")):
                        _check_cite_or_fact(f"story_blocks[{i}].quarters[{qi}].metrics[{mi}]", m.get("cite") or qit.get("cite"), m.get("fact"), True)
        elif bt == "belief_vs_outcome":
            for ri, r in enumerate(b.get("rows") or []):
                _check_cite_or_fact(f"story_blocks[{i}].rows[{ri}].belief_cite", r.get("belief_cite"), None, True)
                _check_cite_or_fact(f"story_blocks[{i}].rows[{ri}].outcome", r.get("outcome_cite"), r.get("outcome_fact"), True)
        elif bt == "earnings_track":
            for ri, r in enumerate(b.get("reports") or []):
                _check_cite_or_fact(f"story_blocks[{i}].reports[{ri}].cite", r.get("cite"), None, True)
        elif bt == "causal_chain":
            for ni, n in enumerate(b.get("nodes") or []):
                if n.get("fact") or _has_number(n.get("sub")):
                    _check_cite_or_fact(f"story_blocks[{i}].nodes[{ni}]", n.get("cite"), n.get("fact"), True)
        elif bt == "cash_clock":
            for ri, r in enumerate(b.get("rows") or []):
                for side in ("out", "in"):
                    for pi, p in enumerate(r.get(side) or []):
                        if _has_number(p.get("amt")) or _has_number(p.get("t")) or p.get("label"):
                            _check_cite_or_fact(f"story_blocks[{i}].rows[{ri}].{side}[{pi}]", p.get("cite"), p.get("fact"), True)
        elif bt == "supply_map":
            for ti, t in enumerate(b.get("tiers") or []):
                for ni, n in enumerate(t.get("nodes") or []):
                    if n.get("cite") is not None or n.get("fact") or (n.get("bottleneck") and _has_number(n.get("note"))):
                        _check_cite_or_fact(f"story_blocks[{i}].tiers[{ti}].nodes[{ni}]", n.get("cite"), n.get("fact"), True)
        elif bt == "filing_excerpt":
            blk_cite = b.get("cite")
            for ri, row in enumerate(b.get("rows") or []):
                rc = row[3] if isinstance(row, list) and len(row) > 3 else blk_cite
                if isinstance(row, list) and (_has_number(row[1] if len(row) > 1 else "") or _has_number(row[2] if len(row) > 2 else "")):
                    _check_cite_or_fact(f"story_blocks[{i}].rows[{ri}]", rc, None, True)
    return fails


def check_q8(q_doc):
    """Q8 기간: 분기 rel_bars는 1m·3m·6m·1y만, compare_chart/chart_single ≥ 60거래일. 5일·하루 새는 경고."""
    fails = []
    warns = []
    SHORT_WINDOW_RE = re.compile(r"(?:5거래일|5일\s*(?:동안|새|간|수익|등락|변동)|하루\s*새)")
    for i, b in enumerate(q_doc.get("story_blocks") or []):
        if not isinstance(b, dict):
            continue
        bt = b.get("type")
        if bt == "rel_bars":
            win = str(b.get("window") or "").lower()
            if win not in VALID_Q_REL_WINDOWS:
                fails.append({
                    "check": "Q8",
                    "field": f"story_blocks[{i}].window",
                    "sentence": "",
                    "reason": f"분기 전망 rel_bars 기간이 '{win or '(비어 있음)'}'예요(1m·3m·6m·1y만 허용, 1d·5d 금지)",
                })
        elif bt in ("compare_chart", "chart_single"):
            days = b.get("days")
            if days is not None:
                try:
                    if int(days) < 60:
                        fails.append({
                            "check": "Q8",
                            "field": f"story_blocks[{i}].days",
                            "sentence": "",
                            "reason": f"분기 전망 {bt} 기간이 {days}거래일이에요(60거래일 이상이어야 해요)",
                        })
                except Exception:
                    pass
        elif bt in ("paragraph", "claim"):
            txt = str(b.get("text") or "")
            m = SHORT_WINDOW_RE.search(txt)
            if m:
                warns.append({
                    "check": "Q8",
                    "kind": "short_period_warn",
                    "field": f"story_blocks[{i}].text",
                    "sentence": txt[:160],
                    "reason": f"분기 전망 본문에 단기 성과 표현('{m.group(0)}')이 있어요(1M·3M·분기 단위 권장)",
                })
    return fails, warns


def _parse_dollar_billions(val):
    """'$3.44B', '$3,445M', '34.4억 달러', 3.44 등을 억/십억 달러(B) 단위로 변환해요."""
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val or "").replace(",", "").strip()
    m_b = re.search(r"\$\s*(-?\d+(?:\.\d+)?)\s*[Bb](?![A-Za-z])", s)
    if m_b:
        return float(m_b.group(1))
    m_m = re.search(r"\$\s*(-?\d+(?:\.\d+)?)\s*[Mm](?![A-Za-z])", s)
    if m_m:
        return float(m_m.group(1)) / 1000.0
    m_kr = re.search(r"(-?\d+(?:\.\d+)?)\s*억\s*달러", s)
    if m_kr:
        return float(m_kr.group(1)) / 10.0
    return None


def check_q9(q_doc):
    """Q9 카드 숫자: 본문·카드·earnings_track 동일 회사 매출/FCF 차이 5% 이내 + 카드 period_end ≤ report_date."""
    fails = []
    snap = q_doc.get("visual_snapshot") or {}
    snap_asof = str(snap.get("asof") or (q_doc.get("meta") or {}).get("draft_asof") or "")[:10]
    fds = snap.get("fundamentals") or {}

    # 1) 카드 분기가 마지막 실적 발표일(또는 asof)보다 뒤면 불합격
    for tk, fd in fds.items():
        if not isinstance(fd, dict):
            continue
        raw_pe = fd.get("period_end")
        if isinstance(raw_pe, list):
            pe_dates = [str(x)[:10] for x in raw_pe if x]
            p_end = max(pe_dates) if pe_dates else ""
        else:
            p_end = str(raw_pe or "")[:10]
        r_date = str(fd.get("report_date") or "")[:10]
        if p_end and r_date and p_end > r_date:
            fails.append({
                "check": "Q9",
                "field": f"visual_snapshot.fundamentals.{tk}",
                "sentence": "",
                "reason": f"{tk} 카드 결산일({p_end})이 마지막 실적 발표일({r_date})보다 뒤예요",
            })
        elif p_end and snap_asof and p_end > snap_asof:
            fails.append({
                "check": "Q9",
                "field": f"visual_snapshot.fundamentals.{tk}",
                "sentence": "",
                "reason": f"{tk} 카드 결산일({p_end})이 기준일({snap_asof})보다 미래예요",
            })

    # 2) earnings_track 최신 분기 매출 & FCF(같은 fcf_def끼리만!) vs 카드 최신 분기 대조 (5% 이내)
    for i, b in enumerate(q_doc.get("story_blocks") or []):
        if not isinstance(b, dict) or b.get("type") != "earnings_track":
            continue
        tk = str(b.get("ticker") or "").upper()
        fd = fds.get(tk)
        reps = b.get("reports") or []
        for ri, r in enumerate(reps):
            r_def = r.get("fcf_def") or b.get("fcf_def")
            if r_def and r_def not in VALID_FCF_DEFS:
                fails.append({
                    "check": "Q9",
                    "field": f"story_blocks[{i}].reports[{ri}].fcf_def",
                    "sentence": "",
                    "reason": f"{tk} earnings_track fcf_def가 허용값({sorted(VALID_FCF_DEFS)})이 아니에요({r_def})",
                })
        if not (isinstance(fd, dict) and fd.get("revenue") and reps):
            continue
        card_rev = fd["revenue"][-1]
        latest_rep = sorted(reps, key=lambda r: str(r.get("date") or ""))[-1]
        et_rev = _parse_dollar_billions(latest_rep.get("rev"))
        if card_rev and et_rev is not None and abs(card_rev) > 0:
            diff_pct = abs(et_rev - float(card_rev)) / abs(float(card_rev)) * 100.0
            if diff_pct > 5.0:
                fails.append({
                    "check": "Q9",
                    "field": f"story_blocks[{i}].reports",
                    "sentence": f"{tk} earnings_track 매출 {latest_rep.get('rev')} vs 카드 ${card_rev}B",
                    "reason": f"{tk} earnings_track 최신 매출(${et_rev:.2f}B)과 카드 매출(${float(card_rev):.2f}B) 차이가 {diff_pct:.1f}%예요(5% 초과)",
                })
        # FCF는 반드시 같은 fcf_def(ocf_minus_capex vs company_adjusted)끼리만 비교해요 (사용자 12/12 원칙)
        card_fcf_def = fd.get("fcf_def") or "ocf_minus_capex"
        et_fcf_def = latest_rep.get("fcf_def") or b.get("fcf_def") or "ocf_minus_capex"
        if card_fcf_def == et_fcf_def and fd.get("fcf"):
            card_fcf = fd["fcf"][-1]
            et_fcf = _parse_dollar_billions(latest_rep.get("fcf"))
            if card_fcf is not None and et_fcf is not None and abs(float(card_fcf)) > 0.05:
                diff_f = abs(et_fcf - float(card_fcf)) / abs(float(card_fcf)) * 100.0
                if diff_f > 5.0:
                    fails.append({
                        "check": "Q9",
                        "field": f"story_blocks[{i}].reports",
                        "sentence": f"{tk} earnings_track FCF {latest_rep.get('fcf')} vs 카드 ${card_fcf}B ({card_fcf_def})",
                        "reason": f"{tk} 같은 FCF 기준({card_fcf_def})에서 earnings_track(${et_fcf:.2f}B)과 카드(${float(card_fcf):.2f}B) 차이가 {diff_f:.1f}%예요(5% 초과)",
                    })

    # 3) 본문 문장에서 언급된 분기 매출 및 동일 기준 FCF vs 카드 최신 분기 대조 (5% 이내)
    ANNUAL_SKIP_RE = re.compile(r"연간|연\s*매출|FY\s*2\d|가이던스|전망치|RPO|수주잔고|시총|시가총액")
    for field, s in iter_quarterly_sentences(q_doc, skip_keys=set(), skip_news_quote=True):
        if ANNUAL_SKIP_RE.search(s):
            continue
        for tk, fd in fds.items():
            if not (isinstance(fd, dict) and fd.get("revenue")):
                continue
            if not re.search(rf"(?<![A-Za-z]){re.escape(tk)}(?![A-Za-z])", s):
                continue
            if "매출" in s:
                m_seg = re.search(r"매출[^.。;]{0,36}?(\$\s*\d+(?:\.\d+)?\s*[BMbm](?![A-Za-z])|\d+(?:\.\d+)?\s*억\s*달러)", s)
                if m_seg:
                    txt_rev = _parse_dollar_billions(m_seg.group(1))
                    card_rev = float(fd["revenue"][-1])
                    if txt_rev is not None and card_rev > 0:
                        diff_pct = abs(txt_rev - card_rev) / card_rev * 100.0
                        if diff_pct > 5.0:
                            fails.append({
                                "check": "Q9",
                                "field": field,
                                "sentence": s[:160],
                                "reason": f"{tk} 본문 매출(${txt_rev:.2f}B)과 카드 최신 분기 매출(${card_rev:.2f}B) 차이가 {diff_pct:.1f}%예요(5% 초과)",
                            })
            # 본문 FCF 대조: '조정 FCF'로 표기된 경우 company_adjusted로 간주해 같은 fcf_def끼리만 비교
            if ("FCF" in s or "잉여현금" in s) and fd.get("fcf"):
                txt_def = "company_adjusted" if re.search(r"조정\s*FCF|조정\s*잉여현금|Adjusted\s*FCF", s, re.I) else "ocf_minus_capex"
                card_def = fd.get("fcf_def") or "ocf_minus_capex"
                if txt_def == card_def:
                    m_f = re.search(r"(?:FCF|잉여현금)[^.。;]{0,36}?(\$\s*-?\d+(?:\.\d+)?\s*[BMbm](?![A-Za-z])|-?\d+(?:\.\d+)?\s*억\s*달러)", s)
                    if m_f:
                        txt_fcf = _parse_dollar_billions(m_f.group(1))
                        card_fcf = float(fd["fcf"][-1])
                        if txt_fcf is not None and abs(card_fcf) > 0.05:
                            diff_f = abs(txt_fcf - card_fcf) / abs(card_fcf) * 100.0
                            if diff_f > 5.0:
                                fails.append({
                                    "check": "Q9",
                                    "field": field,
                                    "sentence": s[:160],
                                    "reason": f"{tk} 본문 FCF(${txt_fcf:.2f}B, {txt_def})와 카드 FCF(${card_fcf:.2f}B, {card_def}) 차이가 {diff_f:.1f}%예요(5% 초과)",
                                })
    return fails


def check_q10(q_doc):
    """Q10 해부 구성: 해부마다 6-3의 9칸 + filing_excerpt ≥ 3, earnings_track ≥ 1, supply_map/cash_clock ≥ 1, reaction_map/est_vs_price ≥ 1, callout rebuttal ≥ 1."""
    fails = []
    blocks = q_doc.get("story_blocks") or []
    # 해부 그룹 식별: q_doc.dissections[] 메타 또는 story_blocks[].dissection_ticker 기준
    groups = {}
    for idx, b in enumerate(blocks):
        if not isinstance(b, dict):
            continue
        dtk = b.get("dissection_ticker")
        if dtk:
            groups.setdefault(str(dtk).upper(), []).append(b)
    # dissection_ticker가 안 붙어 있지만 earnings_track이 있으면 해당 ticker 기준으로 인접 구간(또는 전체 해부 메타) 검사
    if not groups:
        et_indices = [(i, str(b.get("ticker") or "").upper()) for i, b in enumerate(blocks) if isinstance(b, dict) and b.get("type") == "earnings_track"]
        for pos, (et_i, tk) in enumerate(et_indices):
            lo = 0 if pos == 0 else et_indices[pos - 1][0] + 1
            hi = et_indices[pos + 1][0] if pos + 1 < len(et_indices) else len(blocks)
            groups[tk or f"D{pos+1}"] = [b for b in blocks[lo:hi] if isinstance(b, dict)]

    # 명시적 dissections 메타에 9칸 확인
    REQ_9 = ("one_liner", "business", "evidence", "earnings_4q", "money_path", "not_priced_in", "bear_rebuttal", "catalysts", "invalidation")
    for d in (q_doc.get("dissections") or []):
        if not isinstance(d, dict):
            continue
        tk = str(d.get("ticker") or "?")
        secs = d.get("sections") or {}
        if isinstance(secs, dict) and secs:
            miss9 = [k for k in REQ_9 if not secs.get(k)]
            if miss9:
                fails.append({"check": "Q10", "field": f"dissections[{tk}]", "sentence": "", "reason": f"{tk} 해부에 6-3 필수 칸이 빠졌어요: {', '.join(miss9)}"})

    for tk, g_blocks in groups.items():
        types = [b.get("type") for b in g_blocks]
        fe_cnt = sum(1 for t in types if t == "filing_excerpt")
        et_cnt = sum(1 for t in types if t == "earnings_track")
        has_money_or_sup = any(t in ("supply_map", "cash_clock") for t in types)
        has_react_or_est = any(t in ("reaction_map", "est_vs_price") for t in types)
        has_rebuttal = any(b.get("type") == "callout" and b.get("variant") == "rebuttal" for b in g_blocks)
        if fe_cnt < 3:
            fails.append({"check": "Q10", "field": f"dissection[{tk}]", "sentence": "", "reason": f"{tk} 해부에 공시 발췌(filing_excerpt)가 {fe_cnt}개예요(3개 이상 필요)"})
        if et_cnt < 1:
            fails.append({"check": "Q10", "field": f"dissection[{tk}]", "sentence": "", "reason": f"{tk} 해부에 최근 4회 실적 복기(earnings_track)가 없어요"})
        if not has_money_or_sup:
            fails.append({"check": "Q10", "field": f"dissection[{tk}]", "sentence": "", "reason": f"{tk} 해부에 공급망 위치도(supply_map) 또는 현금 시계(cash_clock)가 없어요"})
        if not has_react_or_est:
            fails.append({"check": "Q10", "field": f"dissection[{tk}]", "sentence": "", "reason": f"{tk} 해부에 반응 지도(reaction_map) 또는 추정치·주가 비교(est_vs_price)가 없어요"})
        if not has_rebuttal:
            fails.append({"check": "Q10", "field": f"dissection[{tk}]", "sentence": "", "reason": f"{tk} 해부에 약세 논리·우리 답(callout rebuttal) 칸이 없어요"})
    return fails


def check_q11(q_doc):
    """Q11 반응 간극: '아직 반응하지 않았다·덜 올랐다·주가는 따라오지 않았다' 종목은 6-2 기준(x ≥ 중앙값, y ≤ 중앙값) 충족 필수."""
    fails = []
    snap = q_doc.get("visual_snapshot") or {}
    rel_map = snap.get("rel") or {}
    est_map = snap.get("estimates") or {}
    blocks = q_doc.get("story_blocks") or []

    # reaction_map 블록별 피어 중앙값 & 대체 지표 공시 검사
    rmap_by_tk = {}
    for i, b in enumerate(blocks):
        if not isinstance(b, dict) or b.get("type") != "reaction_map":
            continue
        pts = []
        if isinstance(b.get("points"), list):
            for p in b["points"]:
                if isinstance(p, dict) and p.get("ticker") and isinstance(p.get("x"), (int, float)) and isinstance(p.get("y"), (int, float)):
                    pts.append((str(p["ticker"]).upper(), float(p["x"]), float(p["y"])))
        if not pts and isinstance(b.get("items"), list):
            for tk in b["items"]:
                tku = str(tk).upper()
                y = (rel_map.get(tku) or {}).get("3m")
                x = (est_map.get(tku) or {}).get("chg_3m_pct")
                if x is None and isinstance(b.get("x_values"), dict):
                    x = b["x_values"].get(tku)
                if isinstance(x, (int, float)) and isinstance(y, (int, float)):
                    pts.append((tku, float(x), float(y)))
        if pts:
            med_x = statistics.median([x for _, x, _ in pts])
            med_y = statistics.median([y for _, _, y in pts])
            for tku, x, y in pts:
                rmap_by_tk[tku] = {"x": x, "y": y, "med_x": med_x, "med_y": med_y}
        # 대체 지표 사용 시 fallback_note 필수
        used_fb = bool(b.get("used_fallback")) or bool(b.get("x_values"))
        if used_fb and not str(b.get("fallback_note") or "").strip():
            fails.append({
                "check": "Q11",
                "field": f"story_blocks[{i}].fallback_note",
                "sentence": "",
                "reason": "추정치 이력 대신 대체 지표를 썼는데 그림 아래 대체 안내(fallback_note)가 없어요",
            })

    UNDER_RE = re.compile(r"아직\s*(?:충분히\s*)?반응하지\s*않았|덜\s*올랐|주가는?\s*(?:아직\s*)?따라오지\s*않았|시장이\s*아직\s*반응하지\s*않")
    NEG_GUARD_RE = re.compile(r"찾지\s*못|아니에요|이미\s*반응|배제|탈락")
    known_tks = set(rel_map.keys()) | set(rmap_by_tk.keys())

    for field, s in iter_quarterly_sentences(q_doc, skip_keys=set(), skip_news_quote=True):
        if not UNDER_RE.search(s) or NEG_GUARD_RE.search(s):
            continue
        mentioned = [tk for tk in known_tks if len(tk) >= 2 and re.search(rf"(?<![A-Za-z]){re.escape(tk)}(?![A-Za-z])", s)]
        for tk in sorted(mentioned):
            if tk in rmap_by_tk:
                m = rmap_by_tk[tk]
                if not (m["x"] >= m["med_x"] and m["y"] <= m["med_y"]):
                    fails.append({
                        "check": "Q11",
                        "field": field,
                        "sentence": s[:160],
                        "reason": f"{tk}에 '아직 반응하지 않았다'고 썼지만 반응 지도 기준(x={m['x']:.1f} vs 중앙값 {m['med_x']:.1f}, y={m['y']:+.1f}%p vs 중앙값 {m['med_y']:+.1f}%p)에 맞지 않아요",
                    })
            else:
                y3 = (rel_map.get(tk) or {}).get("3m")
                if isinstance(y3, (int, float)) and y3 > 5.0:
                    fails.append({
                        "check": "Q11",
                        "field": field,
                        "sentence": s[:160],
                        "reason": f"{tk}는 3M SPY 대비 {y3:+.1f}%p 앞서 있는데 '아직 반응하지 않았다'고 썼어요(반응 지도 근거 없음)",
                    })
    return fails


def check_q12(q_doc):
    """Q12 전환 문장: 킬·승격·전환은 rule_line으로만. 문단 안에서 조건 문턱 숫자와 전환 동사가 한 문장에 나오면 불합격."""
    fails = []
    levels = set()
    for pb in (q_doc.get("playbooks") or []):
        for sec, subs in (("kill_switch", ("price", "auto")), ("activation_trigger", ("auto",))):
            for sub in subs:
                for c in ((pb.get(sec) or {}).get(sub) or []):
                    if isinstance(c, dict) and c.get("level") is not None:
                        levels.add(float(c["level"]))
    if not levels:
        return fails

    level_pats = []
    for lv in sorted(levels, key=lambda x: (abs(x - round(x)) < 1e-6, -x)):
        pats = [check_report.num_pattern(lv, 2)]
        if abs(lv - round(lv)) < 1e-6:
            pats.append(re.compile(rf"(?<![\d.]){int(round(lv))}(?![\d.])"))
        elif abs(lv * 10 - round(lv * 10)) < 1e-6:
            pats.append(check_report.num_pattern(lv, 1))
        level_pats.append((lv, pats))

    TRANS_VERB_RE = re.compile(r"넘어가|접어|접고|종료|승격|전환해|길로\s*(?:넘어|바뀌|이동)")
    for i, b in enumerate(q_doc.get("story_blocks") or []):
        if not isinstance(b, dict) or b.get("type") not in ("paragraph", "claim"):
            continue
        txt = str(b.get("text") or "")
        for s in check_report.SENT_SPLIT.split(txt):
            s = s.strip()
            if not s or not TRANS_VERB_RE.search(s):
                continue
            for lv, pats in level_pats:
                if any(p.search(s) for p in pats):
                    fails.append({
                        "check": "Q12",
                        "field": f"story_blocks[{i}].text",
                        "sentence": s[:160],
                        "reason": f"문단에 조건 문턱 숫자({lv})와 전환 표현이 함께 있어요 — 전환·종료 문장은 반드시 rule_line 블록으로만 써야 해요",
                    })
                    break
    return fails


def _quarter_start_date(q_str: str):
    m = re.match(r"^(\d{4})-Q([1-4])$", str(q_str or "").strip(), re.I)
    if not m:
        return None
    y, q = int(m.group(1)), int(m.group(2))
    return dt.date(y, (q - 1) * 3 + 1, 1)


def check_q13(q_doc):
    """Q13 복기: 4분기 카드 1~5·7칸, '시장이 믿었던 것' 출처 날짜 분기 시작 −30일~+21일(사용자 12/12 승인 · 뒤쪽 +21일 유지), snapshot fact, (복기 · …) 링크 실존."""
    fails = []
    snap = q_doc.get("visual_snapshot") or {}
    cite_by_id = {c.get("id"): c for c in (q_doc.get("citations") or []) if isinstance(c, dict) and c.get("id") is not None}
    blocks = q_doc.get("story_blocks") or []

    qs_blocks = [b for b in blocks if isinstance(b, dict) and b.get("type") == "quarter_strip"]
    bvo_blocks = [b for b in blocks if isinstance(b, dict) and b.get("type") == "belief_vs_outcome"]
    rev_doc = q_doc.get("review_4q") or {}
    if not qs_blocks and not bvo_blocks and not rev_doc:
        return fails

    present_quarters = set()

    # 1) review_4q 카드 4장 & 1~5·7칸 확인
    if rev_doc:
        rq_list = rev_doc.get("quarters") or []
        if len(rq_list) != 4:
            fails.append({"check": "Q13", "field": "review_4q.quarters", "sentence": "", "reason": f"네 분기 복기 카드가 {len(rq_list)}장이에요(4장이어야 해요)"})
        for qi, qcard in enumerate(rq_list):
            qk = qcard.get("q") or qcard.get("quarter") or ""
            if qk:
                present_quarters.add(qk)
            req_fields = ("belief", "outcome", "why", "gap", "flow", "implication")
            miss = [k for k in req_fields if not str(qcard.get(k) or "").strip()]
            if miss:
                fails.append({"check": "Q13", "field": f"review_4q.quarters[{qi}]", "sentence": "", "reason": f"{qk} 복기 카드에 필수 칸이 빠졌어요: {', '.join(miss)}"})
            # belief_cite 날짜 창 검사: 분기 시작일 −30일 ~ +21일 (사용자 12/12 승인 · 뒤쪽 +21일 유지)
            q_start = _quarter_start_date(qk)
            for cid in _cite_ids_list(qcard.get("belief_cite")):
                c = cite_by_id.get(cid)
                if c and q_start and c.get("date"):
                    try:
                        cd = dt.date.fromisoformat(str(c["date"])[:10])
                        if not (q_start - dt.timedelta(days=30) <= cd <= q_start + dt.timedelta(days=21)):
                            fails.append({
                                "check": "Q13",
                                "field": f"review_4q.quarters[{qi}].belief_cite",
                                "sentence": "",
                                "reason": f"{qk} '시장이 믿었던 것' 출처 [{cid}] 날짜({cd})가 허용 창({q_start - dt.timedelta(days=30)} ~ {q_start + dt.timedelta(days=21)}) 밖이에요(사후 서술 금지)",
                            })
                    except Exception:
                        pass

    # 2) quarter_strip: 4분기 + 모든 metric이 snapshot fact 경로
    for bi, b in enumerate(qs_blocks):
        qlist = b.get("quarters") or []
        if len(qlist) != 4:
            fails.append({"check": "Q13", "field": f"quarter_strip[{bi}]", "sentence": "", "reason": f"quarter_strip에 분기가 {len(qlist)}개예요(4개여야 해요)"})
        for qi, qit in enumerate(qlist):
            if qit.get("q"):
                present_quarters.add(qit["q"])
            for mi, m in enumerate(qit.get("metrics") or []):
                if not m.get("fact"):
                    fails.append({"check": "Q13", "field": f"quarter_strip[{bi}].quarters[{qi}].metrics[{mi}]", "sentence": "", "reason": "'일어난 일' 숫자는 visual_snapshot의 fact 경로로 연결해야 해요"})
                else:
                    _, ok = _resolve_snap_fact(snap, m["fact"])
                    if not ok:
                        fails.append({"check": "Q13", "field": f"quarter_strip[{bi}].quarters[{qi}].metrics[{mi}]", "sentence": "", "reason": f"snapshot에 없는 fact 경로({m['fact']})예요"})

    # 3) belief_vs_outcome: 4분기 + belief_cite 날짜 창(-30일 ~ +21일)
    for bi, b in enumerate(bvo_blocks):
        rows = b.get("rows") or []
        if len(rows) != 4:
            fails.append({"check": "Q13", "field": f"belief_vs_outcome[{bi}]", "sentence": "", "reason": f"belief_vs_outcome이 {len(rows)}분기예요(4분기여야 해요)"})
        for ri, r in enumerate(rows):
            qk = r.get("q") or ""
            if qk:
                present_quarters.add(qk)
            q_start = _quarter_start_date(qk)
            for cid in _cite_ids_list(r.get("belief_cite")):
                c = cite_by_id.get(cid)
                if c and q_start and c.get("date"):
                    try:
                        cd = dt.date.fromisoformat(str(c["date"])[:10])
                        if not (q_start - dt.timedelta(days=30) <= cd <= q_start + dt.timedelta(days=21)):
                            fails.append({
                                "check": "Q13",
                                "field": f"belief_vs_outcome[{bi}].rows[{ri}].belief_cite",
                                "sentence": "",
                                "reason": f"{qk} '시장이 믿었던 것' 출처 [{cid}] 날짜({cd})가 허용 창({q_start - dt.timedelta(days=30)} ~ {q_start + dt.timedelta(days=21)}) 밖이에요(사후 서술 금지)",
                            })
                    except Exception:
                        pass

    # 4) 본문 '(복기 · YYYY년 N분기)' 꼬리표 실존 카드 연결 확인
    REV_TAG_RE = re.compile(r"\(복기\s*[·・\-]\s*(\d{4})(?:년\s*(\d)분기|-Q(\d))\)")
    for field, s in iter_quarterly_sentences(q_doc, skip_keys=set(), skip_news_quote=True):
        for m in REV_TAG_RE.finditer(s):
            ref_q = f"{m.group(1)}-Q{m.group(2) or m.group(3)}"
            if present_quarters and ref_q not in present_quarters:
                fails.append({
                    "check": "Q13",
                    "field": field,
                    "sentence": s[:160],
                    "reason": f"본문 꼬리표 '{m.group(0)}'가 가리키는 {ref_q} 카드가 00막 복기에 없어요(실존: {sorted(present_quarters)})",
                })
    return fails


def check_q14(q_doc, bars_map=None):
    """Q14 실적 복기: earnings_track 최근 4회, 숫자 cite, Python BMO/AMC 반응값 일치, 비교군 ≥ 1."""
    fails = []
    snap = q_doc.get("visual_snapshot") or {}
    cite_ids = {c.get("id") for c in (q_doc.get("citations") or []) if isinstance(c, dict) and c.get("id") is not None}

    # 가격 맵 준비: visual_snapshot.series 우선, 부족하면 bars_map 보충
    price_map = {}
    for sym, rows in (snap.get("series") or {}).items():
        if isinstance(rows, list) and rows:
            price_map[sym] = [{"time": str(r[0])[:10], "close": float(r[4] if len(r) >= 5 else r[1])} for r in rows]
    for sym, rows in (bars_map or {}).items():
        if sym not in price_map and rows:
            price_map[sym] = rows

    for i, b in enumerate(q_doc.get("story_blocks") or []):
        if not isinstance(b, dict) or b.get("type") != "earnings_track":
            continue
        tk = str(b.get("ticker") or "").upper()
        reps = b.get("reports") or []
        peers = [p for p in (b.get("peers") or []) if str(p).strip()]
        if len(reps) < 4:
            fails.append({
                "check": "Q14",
                "field": f"story_blocks[{i}].reports",
                "sentence": "",
                "reason": f"{tk} earnings_track에 실적 발표가 {len(reps)}회뿐이에요(최근 4회 모두 있어야 해요)",
            })
        if len(peers) < 1:
            fails.append({
                "check": "Q14",
                "field": f"story_blocks[{i}].peers",
                "sentence": "",
                "reason": f"{tk} earnings_track에 비교군이 없어요(1곳 이상 필요)",
            })
        for ri, r in enumerate(reps):
            cids = _cite_ids_list(r.get("cite"))
            if not cids or any(cid not in cite_ids for cid in cids):
                fails.append({
                    "check": "Q14",
                    "field": f"story_blocks[{i}].reports[{ri}].cite",
                    "sentence": "",
                    "reason": f"{tk} {r.get('period', ri)} 실적에 유효한 cite 번호가 없어요",
                })
            # Python BMO/AMC 반응값 대조
            if r.get("date") and r.get("reaction_ex_spy") is not None and tk in price_map and "SPY" in price_map:
                timing = r.get("timing") or "AMC"
                py_rx = quarterly_engine.compute_earnings_reaction(tk, str(r["date"]), timing, price_map)
                py_val = py_rx.get("ex_spy_pp")
                if py_val is not None:
                    try:
                        w_val = float(r["reaction_ex_spy"])
                        if abs(w_val - py_val) > 0.25:
                            fails.append({
                                "check": "Q14",
                                "field": f"story_blocks[{i}].reports[{ri}].reaction_ex_spy",
                                "sentence": f"{tk} {r.get('date')} ({timing}): 기재 {w_val:+.2f}%p vs Python {py_val:+.2f}%p",
                                "reason": f"{tk} {r.get('period', '')} 실적 다음 날 반응({w_val:+.2f}%p)이 Python 계산값({py_val:+.2f}%p, {timing})과 달라요",
                            })
                    except Exception:
                        fails.append({
                            "check": "Q14",
                            "field": f"story_blocks[{i}].reports[{ri}].reaction_ex_spy",
                            "sentence": "",
                            "reason": f"{tk} 실적 반응값 형식이 숫자가 아니에요({r.get('reaction_ex_spy')})",
                        })
    return fails


DOUBLE_HEDGE_RE = re.compile(
    r"(?:[가-힣]\s*수도\s*있|수\s*있지만|가능성(?:이|은)|여지(?:가|는)|아닐까)"
    r"[^.。!?]{0,45}"
    r"(?:[가-힣]\s*수도\s*있|가능성도|여지도|수\s*있어요|일지\s*모르|불확실해)"
)


def check_quarterly_style(q_doc, terms):
    """C4 분기 문체 경고 (비차단): 기존 C4(도구 이름·'사용자'·장부 동사·상태 따옴표) + 헤지 겹침."""
    warns = check_report.run_style({"story_blocks": q_doc.get("story_blocks") or []}, terms or {})
    # 분기 문체 추가 경고: 헤지 겹침
    for field, s in iter_quarterly_sentences(q_doc, (terms or {}).get("skip_keys"), skip_news_quote=True):
        m = DOUBLE_HEDGE_RE.search(s)
        if m:
            warns.append({
                "check": "C4",
                "kind": "double_hedge",
                "field": field,
                "sentence": s[:160],
                "reason": f"헤지 겹침('{m.group(0)}') — 강한 주관 규칙에 따라 하나의 입장으로 정리해요",
            })
    return warns


def run_quarterly_checks(q_doc, q_facts=None, terms=None, lines_path=LINES_PATH, lines_hash_before=None, bars_map=None, strict_v23=False, return_meta=False):
    terms = terms or load_json(TERMS_PATH, {})
    expected_lines_sha = lines_hash_before or (q_facts or {}).get("lines_sha256_before")
    meta = q_doc.get("meta") or {}
    is_legacy_v1 = (not strict_v23) and (meta.get("revision") == "v1") and bool(meta.get("lock_sha256")) and (meta.get("format") != "v2.3")

    fails = []
    fails.extend(check_q1(q_doc))
    fails.extend(check_q2(q_doc, q_facts, terms))
    fails.extend(check_q3(q_doc, q_facts, terms))
    fails.extend(check_q4(q_doc, terms))
    fails.extend(check_q5(q_doc))
    fails.extend(check_q6(lines_path, expected_lines_sha))

    v23_fails = []
    v23_fails.extend(check_q7(q_doc))
    q8_f, q8_w = check_q8(q_doc)
    v23_fails.extend(q8_f)
    v23_fails.extend(check_q9(q_doc))
    v23_fails.extend(check_q10(q_doc))
    v23_fails.extend(check_q11(q_doc))
    v23_fails.extend(check_q12(q_doc))
    v23_fails.extend(check_q13(q_doc))
    v23_fails.extend(check_q14(q_doc, bars_map=bars_map))

    if not is_legacy_v1:
        fails.extend(v23_fails)

    seen, uniq = set(), []
    for x in fails:
        k = (x["check"], x["field"], x["sentence"], x["reason"])
        if k not in seen:
            seen.add(k)
            uniq.append(x)

    if return_meta:
        style_warns = check_quarterly_style(q_doc, terms) + q8_w
        return uniq, {
            "style_warnings": style_warns,
            "legacy_v1_notes": v23_fails if is_legacy_v1 else [],
            "is_legacy_v1": is_legacy_v1,
        }
    return uniq


def main():
    ap = argparse.ArgumentParser(description="Curve Report v2.3 분기 전망 Python 하드 블록 검사기 (Q1~Q14 + C4 경고)")
    ap.add_argument("--quarter", type=str, default=None, help="대상 분기 (예: TEST-Q0, 2027-Q1)")
    ap.add_argument("--quarterly", type=str, default=None, help="검사할 분기 JSON 경로 직접 지정")
    ap.add_argument("--facts", type=str, default=Q_FACTS_PATH, help="분기 facts JSON 경로")
    ap.add_argument("--lines-path", type=str, default=LINES_PATH, help="검사할 lines.json 경로")
    ap.add_argument("--lines-hash-before", type=str, default=None, help="실행 전 lines.json SHA-256 해시")
    ap.add_argument("--output", type=str, default=CHECKS_Q_PATH, help="결과 저장 경로 (기본: data/checks_quarterly.json)")
    ap.add_argument("--strict-v23", action="store_true", help="잠긴 v1 아카이브에도 Q7~Q14 하드 블록 강제 적용")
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

    # Q14 Python 반응 대조용 번들 시세 로드
    bars_map = {}
    bundle_p = os.path.join(ROOT, "app", "data", "sample_bundle.js")
    if os.path.exists(bundle_p):
        raw_b = open(bundle_p, "r", encoding="utf-8").read()
        mb = re.search(r"window\.CR_SAMPLE\s*=\s*(\{.*\})\s*;?\s*$", raw_b, re.S)
        if mb:
            bars_map = json.loads(mb.group(1)).get("BARS") or {}

    fails, extra = run_quarterly_checks(
        q_doc, q_facts=q_facts, terms=terms, lines_path=args.lines_path,
        lines_hash_before=args.lines_hash_before, bars_map=bars_map,
        strict_v23=args.strict_v23, return_meta=True,
    )
    doc = {
        "quarter": quarter,
        "quarterly_path": os.path.relpath(q_path, ROOT) if os.path.abspath(q_path).startswith(os.path.abspath(ROOT)) else q_path,
        "quarterly_sha256": file_sha256(q_path),
        "checked_at": dt.datetime.now().isoformat(timespec="seconds"),
        "passed": not fails,
        "failures": fails,
        "style_warnings": extra["style_warnings"],
        "legacy_v1_notes": extra["legacy_v1_notes"],
    }
    if not args.no_save:
        os.makedirs(os.path.dirname(args.output), exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=2)

    if fails:
        print(f"QUARTERLY CHECKS FAIL ({quarter}): {len(fails)}건 | 문체 경고 {len(extra['style_warnings'])}건")
        for x in fails:
            print(f"  [{x['check']}] {x['field']}: {x['reason']}" + (f" — \"{x['sentence'][:140]}\"" if x["sentence"] else ""))
        sys.exit(1)
    scope_lbl = "Q1~Q6 통과 (v1 아카이브)" if extra["is_legacy_v1"] else "Q1~Q14 모두 통과"
    print(f"QUARTERLY CHECKS PASS ({quarter}): {scope_lbl} | 문체 경고 {len(extra['style_warnings'])}건")


if __name__ == "__main__":
    main()
