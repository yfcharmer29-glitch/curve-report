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
import quarterly_assemble  # noqa: E402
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
        # 결정 1(2026-12-14 분기 개정 v2.1): '가격 킬' = 시장이 매일 매기는 값(주가·ETF·금리·가산금리·VIX·비율 시계열)으로 판정되는 킬.
        # kill_switch.price와 kill_switch.auto의 시장 시계열 조건을 함께 세고, 사건(EVENT) 킬만 있는 갈래는 불합격.
        ks_market = [c for c in (list(ks_price) if isinstance(ks_price, list) else []) + list(ks.get("auto") or [])
                     if isinstance(c, dict) and str(c.get("target") or "").strip() and c.get("level") is not None]
        if len(ks_market) < 1:
            fails.append({"check": "Q1", "field": f"playbooks[{pid}].kill_switch.price", "sentence": "", "reason": f"{pid}에 시장 가격으로 판정되는 킬 조건(kill_switch.price 또는 kill_switch.auto의 시장 시계열)이 최소 1개 필요해요"})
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
        max_et = 5 if (q_doc.get("schema_version") == "v2.4" or (q_doc.get("meta") or {}).get("format") == "v2.4") else 3
        if not (2 <= et_count <= max_et) and not not_found_ok:
            fails.append({"check": "Q1", "field": "story_blocks", "sentence": "", "reason": f"기업 해부가 {et_count}편이에요(2~{max_et}편 또는 '찾지 못함' 명시 블록이 필요해요)"})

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


def lines_snapshot_path(quarter: str) -> str:
    """분기 발행 시점 lines.json 사본(사용자 선은 사용자 것 · 분기가 지금 파일을 잠그지 않는다 · 2026-12-14 dongin_decisions3 0장)."""
    return os.path.join(QUARTERLY_DIR, f"{quarter}_lines_at_publish.json")


def check_q6(lines_path, expected_sha, quarter=None, in_run_hash=None):
    """Q6 작업대 보호(2026-12-14 개정):
    - 기본: 분기 사실 파일의 lines_sha256_before와 '발행 시점 사본'(data/quarterly/<분기>_lines_at_publish.json) 해시가 같은지 본다.
      지금의 data/lines.json은 확인하지 않는다(사용자가 선을 지우거나 고쳐도 분기 검사는 실패하지 않음).
    - in_run_hash(--lines-hash-before를 직접 준 실행만): 그 실행 하나의 전후로 data/lines.json이 바뀌지 않았는지 본다(파이프라인이 사용자 선을 쓰지 않았는지)."""
    fails = []
    if in_run_hash:
        cur_sha = file_sha256(lines_path)
        if cur_sha != in_run_hash:
            fails.append({"check": "Q6", "field": "data/lines.json", "sentence": "",
                          "reason": f"이번 실행 중 data/lines.json이 수정됐어요(전 {in_run_hash[:12]} ≠ 후 {str(cur_sha)[:12]}). 감시선은 제안 목록에만 적어야 해요"})
        return fails
    if not expected_sha:
        return fails
    snap = lines_snapshot_path(quarter) if quarter else None
    if not snap or not os.path.exists(snap):
        fails.append({"check": "Q6", "field": "data/quarterly/<분기>_lines_at_publish.json", "sentence": "",
                      "reason": f"분기 발행 시점 lines.json 사본이 없어요({snap}). collect_quarterly가 만들거나, 기록된 해시({expected_sha[:12]})가 맞는 커밋에서 꺼내 두세요"})
        return fails
    snap_sha = file_sha256(snap)
    if snap_sha != expected_sha:
        fails.append({"check": "Q6", "field": os.path.relpath(snap, ROOT).replace("\\", "/"), "sentence": "",
                      "reason": f"발행 시점 lines.json 사본 해시가 기록과 달라요(기록 {expected_sha[:12]} ≠ 사본 {str(snap_sha)[:12]})"})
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
            cols = b.get("columns") or []
            row_facts = b.get("row_facts") if isinstance(b.get("row_facts"), dict) else {}
            # 3열 고정 포맷(rows[i] = [항목, 수치1, 수치2, cite])에서만 4번째 원소를 행 cite로 인정;
            # 4열 이상(columns >= 4)이거나 4번째 원소가 실수(float)/None이면 블록 cite 또는 row_facts를 사용
            for ri, row in enumerate(b.get("rows") or []):
                if not isinstance(row, list):
                    continue
                row_has_num = any(_has_number(c) for c in row[1:])
                if not row_has_num:
                    continue
                rc = blk_cite
                if len(row) > 3 and (not cols or len(cols) <= 3):
                    cand = row[3]
                    if isinstance(cand, list) or isinstance(cand, int) or (isinstance(cand, str) and cand.strip().isdigit()):
                        rc = cand
                rf = row_facts.get(str(ri)) or b.get("fact")
                _check_cite_or_fact(f"story_blocks[{i}].rows[{ri}]", rc, rf, True)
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
    ANNUAL_SKIP_RE = re.compile(r"연간|연\s*매출|FY\s*2\d|가이던스|전망치|컨센서스|RPO|수주잔고|시총|시가총액")
    for field, s in iter_quarterly_sentences(q_doc, skip_keys={"citations"}, skip_news_quote=True):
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


def _norm_cite_title(s: str) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip().lower()


def _detect_d1_cites_window(q_doc: dict, d1_doc: dict = None):
    """D1 출처 목록과 최종 citations 내 매핑(d1_num -> gid, valid_d1_gids, gid -> d1_orig)을 구해요."""
    cits = q_doc.get("citations") or []
    cite_by_id = {c.get("id"): c for c in cits if isinstance(c, dict) and isinstance(c.get("id"), int)}
    d1_num_to_gid = {}
    gid_to_d1_orig = {}

    if isinstance(d1_doc, dict) and (d1_doc.get("citations") or []):
        d1_cits = [c for c in (d1_doc.get("citations") or []) if isinstance(c, dict)]
        for idx, dc in enumerate(d1_cits, start=1):
            dc_id = str(dc.get("id") or f"c{idx}").strip()
            k_num = int(dc_id[1:]) if dc_id.lower().startswith("c") and dc_id[1:].isdigit() else idx
            dt_s = str(dc.get("date") or "")[:10]
            t_s = _norm_cite_title(dc.get("title") or dc.get("source") or "")
            s_s = _norm_cite_title(dc.get("source") or "")
            matched_gid = None
            for cid, fc in cite_by_id.items():
                f_dt = str(fc.get("date") or "")[:10]
                f_t = _norm_cite_title(fc.get("title") or fc.get("source") or "")
                f_s = _norm_cite_title(fc.get("source") or "")
                if dt_s and f_dt == dt_s and ((t_s and (t_s[:28] in f_t or f_t[:28] in t_s)) or (s_s and s_s == f_s and t_s[:16] == f_t[:16])):
                    matched_gid = cid
                    break
            if matched_gid is not None:
                d1_num_to_gid[k_num] = matched_gid
                gid_to_d1_orig[matched_gid] = dc
    else:
        meta_map = (q_doc.get("meta") or {}).get("_d1_cite_map")
        if isinstance(meta_map, dict) and meta_map:
            for k, v in meta_map.items():
                if str(k).isdigit() and isinstance(v, int):
                    d1_num_to_gid[int(k)] = v
        else:
            offset = None
            for cid in sorted(cite_by_id.keys()):
                fc = cite_by_id[cid]
                blob = f"{fc.get('source', '')} {fc.get('title', '')}".lower()
                if ("bank of america" in blob or "bofa" in blob) and str(fc.get("date") or "").startswith("2025-12"):
                    offset = cid - 1
                    break
            if offset is not None and offset > 0:
                for k in range(1, len(cits) - offset + 1):
                    gid = k + offset
                    if gid in cite_by_id:
                        d1_num_to_gid[k] = gid
    return cite_by_id, d1_num_to_gid, gid_to_d1_orig


def check_q13b(q_doc, d1_doc=None):
    """Q13b 복기 장 인용 번호 정합성(2026-12-14 fix3 1장 2):
    복기 장(ch01_review)의 모든 인라인 각주와 블록 cite가 D1 대응표를 거친 최종 전역 번호인지,
    그리고 가리키는 출처가 D1 원래 출처(및 놓친 승자 행 종목)와 일치하는지 검사해요."""
    fails = []
    blocks = q_doc.get("story_blocks") or []
    cite_by_id, d1_num_to_gid, gid_to_d1_orig = _detect_d1_cites_window(q_doc, d1_doc=d1_doc)
    if not cite_by_id or not d1_num_to_gid:
        return fails

    valid_d1_gids = set(d1_num_to_gid.values())
    aux_ok_gids = set()
    for cid, fc in cite_by_id.items():
        blob = f"{fc.get('source', '')} {fc.get('title', '')}"
        if any(w in blob for w in ("종가·상대수익 공식 집계", "불리한 패턴", "quarterly_facts")):
            aux_ok_gids.add(cid)
    d1_min_gid = min(valid_d1_gids)

    TICKER_ALIASES = {
        "PANW": ("PANW", "PALO ALTO"),
        "FTNT": ("FTNT", "FORTINET"),
        "MOD": ("MOD", "MODINE", "MODEXUS", "SAMSUNG"),
        "SMMT": ("SMMT", "SUMMIT"),
        "RBLX": ("RBLX", "ROBLOX"),
        "S": ("SENTINELONE", "SENTINEL ONE"),
        "NTSK": ("NTSK", "NETSKOPE"),
        "INSM": ("INSM", "INSMED", "SANOFI"),
        "CHTR": ("CHTR", "CHARTER"),
        "AXON": ("AXON",),
        "ANT": ("ANTHROPIC", "NASDAQ-100"),
        "META": ("META",),
        "SPCX": ("SPCX", "SPACEX", "SPACE EXPLORATION"),
    }

    def _cite_matches_tk(cid: int, tk: str) -> bool:
        fc = cite_by_id.get(cid)
        if not fc:
            return False
        blob = f"{fc.get('source', '')} {fc.get('title', '')}".upper()
        aliases = TICKER_ALIASES.get(tk.upper(), (tk.upper(),))
        return any(re.search(rf"(?<![A-Z0-9]){re.escape(al)}(?![A-Z0-9])", blob) for al in aliases)

    def _check_inline_tags(text: str, field: str):
        if not isinstance(text, str) or "[" not in text:
            return
        TICKER_KWS = (
            ("INSM", ("인스메드", "INSM")),
            ("MOD", ("모딘", "MOD")),
            ("SMMT", ("써밋", "SMMT")),
            ("RBLX", ("로블록스", "RBLX")),
            ("S", ("센티넬원",)),
            ("NTSK", ("넷스코프", "NTSK")),
            ("CHTR", ("차터", "CHTR")),
        )
        for sent in check_report.SENT_SPLIT.split(text):
            sent = sent.strip()
            if not sent or "[" not in sent:
                continue
            sent_tks = [tk_k for tk_k, kws in TICKER_KWS if any(kw in sent for kw in kws)]
            for m in re.finditer(r"\[(\d+)(?:\s*[–\-~]\s*(\d+))?\]", sent):
                a = int(m.group(1))
                b_end = int(m.group(2)) if m.group(2) else a
                for cid in range(a, min(b_end, a + 10) + 1):
                    if cid not in valid_d1_gids and cid not in aux_ok_gids:
                        fc = cite_by_id.get(cid) or {}
                        fails.append({
                            "check": "Q13b",
                            "field": field,
                            "sentence": sent[:140],
                            "reason": f"복기 장 인라인 각주 [{cid}]가 D1 최종 대응표 범위({d1_min_gid}~{max(valid_d1_gids)}) 밖의 출처('{fc.get('source', '?')}')를 가리켜요 — 앞 단계 로컬 번호가 그대로 남았어요",
                        })
                        continue
                    if sent_tks and not any(_cite_matches_tk(cid, tk_k) for tk_k in sent_tks):
                        fc = cite_by_id.get(cid) or {}
                        fails.append({
                            "check": "Q13b",
                            "field": field,
                            "sentence": sent[:140],
                            "reason": f"복기 장 {'/'.join(sent_tks)} 문장의 각주 [{cid}]가 무관한 출처('{fc.get('source', '?')} / {str(fc.get('title', ''))[:40]}')를 가리켜요 — D1 오프셋 누락 의심",
                        })

    def _check_cite_list(raw_c, field: str, row_tk: str = None, context: str = ""):
        cids = _cite_ids_list(raw_c)
        for cid in cids:
            fc = cite_by_id.get(cid)
            if not fc:
                fails.append({
                    "check": "Q13b",
                    "field": field,
                    "sentence": context[:120],
                    "reason": f"복기 장 블록 cite [{cid}]가 citations 목록에 없어요",
                })
                continue
            if cid not in valid_d1_gids and cid not in aux_ok_gids:
                fails.append({
                    "check": "Q13b",
                    "field": field,
                    "sentence": context[:120],
                    "reason": f"복기 장 블록 cite [{cid}]가 D1 최종 대응표 밖의 출처('{fc.get('source', '?')}')를 가리켜요",
                })
                continue
            if cid in gid_to_d1_orig:
                dc = gid_to_d1_orig[cid]
                d_dt = str(dc.get("date") or "")[:10]
                f_dt = str(fc.get("date") or "")[:10]
                if d_dt and f_dt and d_dt != f_dt:
                    fails.append({
                        "check": "Q13b",
                        "field": field,
                        "sentence": context[:120],
                        "reason": f"복기 장 cite [{cid}] 날짜({f_dt})가 D1 원래 출처 날짜({d_dt})와 달라요",
                    })
            if row_tk and not _cite_matches_tk(cid, row_tk):
                fails.append({
                    "check": "Q13b",
                    "field": field,
                    "sentence": context[:120],
                    "reason": f"놓친 승자 {row_tk}의 cite [{cid}]가 무관한 출처('{fc.get('source', '?')} / {str(fc.get('title', ''))[:40]}')를 가리켜요",
                })

    in_review = False
    for bi, b in enumerate(blocks):
        if not isinstance(b, dict):
            continue
        bt = b.get("type")
        if bt == "heading":
            anc = str(b.get("anchor") or "")
            bid = str(b.get("id") or "")
            in_review = (anc == "복기") or ("review" in bid.lower())
            continue
        if not in_review:
            continue

        for k in ("text", "caption", "note", "summary", "takeaway"):
            if isinstance(b.get(k), str):
                _check_inline_tags(b[k], f"story_blocks[{bi}].{k}")

        if bt == "quarter_strip":
            if b.get("cite") is not None:
                _check_cite_list(b.get("cite"), f"story_blocks[{bi}].cite", context="quarter_strip")
            for qi, qit in enumerate(b.get("quarters") or []):
                if not isinstance(qit, dict):
                    continue
                if qit.get("cite") is not None:
                    _check_cite_list(qit.get("cite"), f"story_blocks[{bi}].quarters[{qi}].cite", context=str(qit.get("q") or ""))
                for mi, m_it in enumerate(qit.get("metrics") or []):
                    if isinstance(m_it, dict) and m_it.get("cite") is not None:
                        _check_cite_list(m_it.get("cite"), f"story_blocks[{bi}].quarters[{qi}].metrics[{mi}].cite", context=str(m_it.get("label") or ""))
        elif bt == "belief_vs_outcome":
            for ri, r in enumerate(b.get("rows") or []):
                if not isinstance(r, dict):
                    continue
                if r.get("belief_cite") is not None:
                    _check_cite_list(r.get("belief_cite"), f"story_blocks[{bi}].rows[{ri}].belief_cite", context=str(r.get("q") or ""))
                if r.get("outcome_cite") is not None:
                    _check_cite_list(r.get("outcome_cite"), f"story_blocks[{bi}].rows[{ri}].outcome_cite", context=str(r.get("q") or ""))
        elif bt == "data_table":
            if b.get("cite") is not None:
                _check_cite_list(b.get("cite"), f"story_blocks[{bi}].cite", context=str(b.get("caption") or "data_table"))
            for ri, row in enumerate(b.get("rows") or []):
                if isinstance(row, list):
                    for ci, cell in enumerate(row):
                        if isinstance(cell, str):
                            _check_inline_tags(cell, f"story_blocks[{bi}].rows[{ri}][{ci}]")
                elif isinstance(row, dict):
                    if row.get("cite") is not None:
                        _check_cite_list(row.get("cite"), f"story_blocks[{bi}].rows[{ri}].cite", context=str((row.get("cells") or [""])[0]))
                    for ci, cell in enumerate(row.get("cells") or []):
                        if isinstance(cell, str):
                            _check_inline_tags(cell, f"story_blocks[{bi}].rows[{ri}].cells[{ci}]")
        elif bt == "missed_table":
            for ri, r in enumerate(b.get("rows") or []):
                if not isinstance(r, dict):
                    continue
                rtk = str(r.get("ticker") or "").upper()
                if isinstance(r.get("why_up"), str):
                    _check_inline_tags(r["why_up"], f"story_blocks[{bi}].rows[{ri}].why_up")
                if r.get("cite") is not None and r.get("cite") != "출처 미확보":
                    _check_cite_list(r.get("cite"), f"story_blocks[{bi}].rows[{ri}].cite", row_tk=rtk, context=rtk)
                for si, seg in enumerate(r.get("segments") or []):
                    if not isinstance(seg, dict):
                        continue
                    for sk in ("segment", "cause", "why_up"):
                        if isinstance(seg.get(sk), str):
                            _check_inline_tags(seg[sk], f"story_blocks[{bi}].rows[{ri}].segments[{si}].{sk}")
                    if seg.get("cite") is not None:
                        _check_cite_list(seg.get("cite"), f"story_blocks[{bi}].rows[{ri}].segments[{si}].cite", row_tk=rtk, context=f"{rtk}:{seg.get('segment', '')}")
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


def check_q10_v24(q_doc):
    """Q10 해부 (v2.4 개정): 해부마다 4-1 다섯 질문(원리·증거·가격·반대·확인) 답변 블록 + 4-2 필수 그림 셋(원리 1 · 숫자/가격 1 · 공시 1 이상)."""
    fails = []
    blocks = q_doc.get("story_blocks") or []
    fig_reqs = q_doc.get("figure_requests") or []
    req_by_tk = {str(r.get("dissection_ticker") or "").upper() for r in fig_reqs if isinstance(r, dict)}

    # 해부 챕터별 블록 그룹화
    groups = {}
    cur_tk = None
    for b in blocks:
        if not isinstance(b, dict):
            continue
        if b.get("type") == "heading":
            cur_tk = str(b.get("dissection_ticker") or "").upper() or None
        tk = str(b.get("dissection_ticker") or cur_tk or "").upper()
        if tk:
            groups.setdefault(tk, []).append(b)

    REQ_ANS = ("원리", "증거", "가격", "반대", "확인")
    PRINCIPLE_VISUALS = {"supply_map", "cash_clock", "earnings_track", "causal_chain", "timeline", "compare_chart", "ratesens_table"}
    NUM_PRICE_VISUALS = {"earnings_track", "est_vs_price", "reaction_map"}

    for tk, g_blocks in groups.items():
        # 1) 다섯 질문 답변 태그 확인
        answered = set()
        for b in g_blocks:
            for a in (b.get("answers") or []):
                answered.add(str(a).strip())
        miss_ans = [a for a in REQ_ANS if a not in answered]
        if miss_ans:
            fails.append({
                "check": "Q10",
                "field": f"dissection[{tk}].answers",
                "sentence": "",
                "reason": f"{tk} 해부에 4-1 필수 질문 답변이 빠졌어요: {', '.join(miss_ans)}",
            })

        # 2) 필수 그림 셋 (원리 1, 숫자·가격 1, 공시 1 이상 — 공급망·현금시계 강제 없음!)
        types = [b.get("type") for b in g_blocks]
        has_principle_fig = (
            any(t in PRINCIPLE_VISUALS for t in types)
            or any(b.get("type") == "data_table" and b.get("role") == "principle" for b in g_blocks)
            or (tk in req_by_tk and any(b.get("type") == "data_table" for b in g_blocks))
        )
        has_num_price_fig = any(t in NUM_PRICE_VISUALS for t in types)
        fe_cnt = sum(1 for t in types if t == "filing_excerpt")
        if not has_principle_fig:
            fails.append({"check": "Q10", "field": f"dissection[{tk}]", "sentence": "", "reason": f"{tk} 해부에 원리를 보여 주는 그림(또는 표+새 그림 요청)이 없어요"})
        if not has_num_price_fig:
            fails.append({"check": "Q10", "field": f"dissection[{tk}]", "sentence": "", "reason": f"{tk} 해부에 숫자와 가격 그림(earnings_track · est_vs_price · reaction_map 중 하나)이 없어요"})
        if fe_cnt < 1:
            fails.append({"check": "Q10", "field": f"dissection[{tk}]", "sentence": "", "reason": f"{tk} 해부에 공시 발췌(filing_excerpt)가 1개 이상 필요해요"})
    return fails


def check_q11_v24(q_doc):
    """Q11 강화 (v2.4): 반응 표현이 Python 판정과 일치해야 하며, '되돌림'이면 '미반영' 표현 금지 + 정직한 단서 문단 필수."""
    fails = list(check_q11(q_doc))
    blocks = q_doc.get("story_blocks") or []

    # 종목별 Python 반응 판정 수집
    verdict_by_tk = {}
    for d in (q_doc.get("dissections") or []):
        if isinstance(d, dict) and d.get("ticker"):
            tk = str(d["ticker"]).upper()
            v = d.get("reaction_verdict")
            vs52 = d.get("vs_52w_high_pct")
            ex1y = d.get("ex_spy_1y")
            if v == "되돌림" or (isinstance(vs52, (int, float)) and vs52 <= -30.0) or (isinstance(ex1y, (int, float)) and ex1y > 0.0 and v != "이미 반영"):
                verdict_by_tk[tk] = "되돌림"
            elif v:
                verdict_by_tk[tk] = v

    # 해부별 블록 묶음
    groups = {}
    cur_tk = None
    for b in blocks:
        if not isinstance(b, dict):
            continue
        if b.get("type") == "heading":
            cur_tk = str(b.get("dissection_ticker") or "").upper() or None
        tk = str(b.get("dissection_ticker") or cur_tk or "").upper()
        if tk:
            groups.setdefault(tk, []).append(b)

    UNPRICED_RE = re.compile(r"미반영|아직\s*반응하지\s*않았|시장이\s*아직\s*모르|아직\s*발견되지\s*않")
    NEG_RE = re.compile(r"아니에요|아니다|아니라|말할\s*수\s*없|금지")

    for tk, v in verdict_by_tk.items():
        if v != "되돌림":
            continue
        g_blocks = groups.get(tk) or []
        has_caveat = any(b.get("is_honest_caveat") for b in g_blocks)
        if not has_caveat:
            fails.append({
                "check": "Q11",
                "field": f"dissection[{tk}]",
                "sentence": "",
                "reason": f"{tk}의 Python 반응 판정이 '되돌림'인데 정직한 단서 문단(is_honest_caveat)이 없어요",
            })
        for bi, b in enumerate(g_blocks):
            txt = str(b.get("text") or b.get("caption") or "")
            for s in check_report.SENT_SPLIT.split(txt):
                s = s.strip()
                if s and UNPRICED_RE.search(s) and not NEG_RE.search(s):
                    fails.append({
                        "check": "Q11",
                        "field": f"dissection[{tk}].block[{bi}]",
                        "sentence": s[:160],
                        "reason": f"{tk}은(는) '되돌림' 판정이라 '미반영' 표현을 쓸 수 없어요",
                    })
    return fails


def _load_search_log_entries(log_path: str):
    if not log_path or not os.path.exists(log_path):
        return None
    try:
        raw = json.load(open(log_path, "r", encoding="utf-8"))
        if isinstance(raw, list):
            return raw
        if isinstance(raw, dict):
            return raw.get("entries") or raw.get("searches") or []
    except Exception:
        return None
    return None


def _count_from_search_log(entries: list):
    """검색 기록 파일([{'query', 'timestamp', 'urls'}])에서 유효 검색 수와 고유 URL/원문 수를 직접 집계해요."""
    valid_searches = 0
    unique_urls = set()
    for e in (entries or []):
        if not isinstance(e, dict):
            continue
        q = str(e.get("query") or "").strip()
        ts = str(e.get("timestamp") or "").strip()
        urls = e.get("urls") or e.get("opened_urls") or []
        if isinstance(urls, str):
            urls = [urls]
        clean_urls = [str(u).strip() for u in urls if str(u).strip().startswith(("http://", "https://"))]
        if q and ts:
            valid_searches += 1
        for u in clean_urls:
            unique_urls.add(u)
    return valid_searches, len(unique_urls)


def check_q15(q_doc, search_logs_dir: str = None, require_logs: bool = False):
    """Q15 조사 하한: 별도 조사 세션의 검색 기록 파일(검색어·시각·연 주소)에서 직접 집계해
    dossier마다 검색 20번·원문 10개, 공통+유형 칸 모두 값 또는 not_found, 복기 분기당 검색 6번을 검증해요."""
    fails = []
    rm = q_doc.get("research_meta") or {}
    dossiers = rm.get("dossiers") or []
    COMMON_SLOTS = ("earnings_4q", "external_source", "bear_report", "news_90d", "catalysts_3", "peer_earnings")
    logs_dir = search_logs_dir or os.path.join(DATA_DIR, "quarterly_search_logs")

    for d in dossiers:
        if not isinstance(d, dict):
            continue
        tk = str(d.get("ticker") or "?")
        # 검색 기록 파일 또는 인라인 search_log에서 직접 집계 (자기 보고 숫자만 믿지 않음)
        entries = None
        if isinstance(d.get("search_log"), list):
            entries = d["search_log"]
        else:
            cand_paths = [d.get("log_path"), os.path.join(logs_dir, f"{tk.upper()}.json")]
            for cp in cand_paths:
                if cp:
                    abs_cp = cp if os.path.isabs(cp) else os.path.join(ROOT, cp)
                    loaded = _load_search_log_entries(abs_cp)
                    if loaded is not None:
                        entries = loaded
                        break

        if entries is not None:
            sc, ps = _count_from_search_log(entries)
        elif require_logs:
            fails.append({"check": "Q15", "field": f"dossier[{tk}].search_log", "sentence": "", "reason": f"{tk} 별도 조사 세션의 검색 기록 파일이 없어요(검색어·시각·연 주소 필수)"})
            sc, ps = 0, 0
        else:
            sc = int(d.get("search_count") or 0)
            ps = int(d.get("primary_sources") or 0)

        if sc < 20:
            fails.append({"check": "Q15", "field": f"dossier[{tk}].search_count", "sentence": "", "reason": f"{tk} 검색 기록 집계 수가 {sc}번이에요(하한 20번 미달)"})
        if ps < 10:
            fails.append({"check": "Q15", "field": f"dossier[{tk}].primary_sources", "sentence": "", "reason": f"{tk} 검색 기록 고유 원문 URL이 {ps}개예요(하한 10개 미달)"})
        slots = d.get("slots") or {}
        for k in COMMON_SLOTS:
            v = slots.get(k)
            if v is None or v == "" or v == []:
                fails.append({"check": "Q15", "field": f"dossier[{tk}].slots.{k}", "sentence": "", "reason": f"{tk} dossier 공통 칸 '{k}'이 비어 있어요(값 또는 not_found 필요)"})
        for tk_key in (d.get("required_type_slots") or []):
            v = slots.get(tk_key)
            if v is None or v == "" or v == []:
                fails.append({"check": "Q15", "field": f"dossier[{tk}].slots.{tk_key}", "sentence": "", "reason": f"{tk} dossier 유형별 칸 '{tk_key}'이 비어 있어요(값 또는 not_found 필요)"})

    # 복기 분기별 검색 기록 검증 (별도 파일 review_4q.json 또는 인라인 search_log)
    rev_log_all = _load_search_log_entries(os.path.join(logs_dir, "review_4q.json"))
    for rq in (rm.get("review_quarters") or []):
        if not isinstance(rq, dict):
            continue
        q_lbl = str(rq.get("quarter") or "?")
        if isinstance(rq.get("search_log"), list):
            sc, _ = _count_from_search_log(rq["search_log"])
        elif rq.get("log_path"):
            abs_rp = rq["log_path"] if os.path.isabs(rq["log_path"]) else os.path.join(ROOT, rq["log_path"])
            ent = _load_search_log_entries(abs_rp)
            sc, _ = _count_from_search_log(ent or [])
        elif rev_log_all is not None:
            q_ents = [e for e in rev_log_all if isinstance(e, dict) and str(e.get("quarter") or "").strip() == q_lbl]
            sc, _ = _count_from_search_log(q_ents)
        elif require_logs:
            fails.append({"check": "Q15", "field": f"review_quarters[{q_lbl}].search_log", "sentence": "", "reason": f"복기 {q_lbl} 검색 기록 파일이 없어요"})
            sc = 0
        else:
            sc = int(rq.get("search_count") or 0)
        if sc < 6:
            fails.append({"check": "Q15", "field": f"review_quarters[{q_lbl}].search_count", "sentence": "", "reason": f"복기 {q_lbl} 검색 기록 집계 수가 {sc}번이에요(분기당 하한 6번 미달)"})
    return fails


VISIBLE_TOOL_RE = re.compile(
    r"(?<![A-Za-z])Python(?![A-Za-z])|파이썬|판정관|감사관|장부\s*동사|기계\s*판정"
    r"|(?<![A-Za-z0-9])(?:D1|D2|D3|E1|E2|E3|F1|F2|F3|F4|F5)\s*(?:복기|판정|초안|레드팀|확정|개요|산문|편집|그림|조립|전|단계|세션|에서)",
    re.I,
)
INTERNAL_FILENAME_RE = re.compile(
    r"(?:quarterly_facts|candidates_wide|path_sensitivity|missed_winners|facts|ledger|active_playbook)\.json",
    re.I,
)


def check_q4_visible_tools(q_doc):
    """I10 + 1장 5번 + 12/14 추가: 화면에 보이는 캡션·문단·주장·그림 메모·인용 제목·big_predictions(statement·why_bold)에
    'Python'·내부 JSON 파일명·내부 단계명(D2 복기 등)이 나오지 않게 하드 차단해요."""
    fails = []
    if not ((q_doc.get("schema_version") == "v2.4") or ((q_doc.get("meta") or {}).get("format") == "v2.4")):
        return fails
    VISIBLE_KEYS = ("text", "caption", "title", "note", "takeaway", "fallback_note", "summary", "headline", "subtitle", "claim", "detail")
    for idx, b in enumerate(q_doc.get("story_blocks") or []):
        if not isinstance(b, dict):
            continue
        for k in VISIBLE_KEYS:
            v = b.get(k)
            if isinstance(v, str) and v.strip():
                m = VISIBLE_TOOL_RE.search(v) or INTERNAL_FILENAME_RE.search(v)
                if m:
                    fails.append({
                        "check": "Q4",
                        "field": f"story_blocks[{idx}].{k}",
                        "sentence": v[:160],
                        "reason": f"화면에 보이는 칸에 내부 도구 이름/파일명('{m.group(0)}')이 들어 있어요 — 시장 말로 바꿔야 해요(I10)",
                    })
    # big_predictions의 statement · why_bold 등 화면 노출 문장 검사 (12/14 추가 ①)
    BP_VISIBLE_KEYS = ("statement", "why_bold", "title", "claim", "detail", "consensus_source", "beat_norm_note")
    for idx, bp in enumerate(q_doc.get("big_predictions") or []):
        if not isinstance(bp, dict):
            continue
        for k in BP_VISIBLE_KEYS:
            v = bp.get(k)
            if isinstance(v, str) and v.strip():
                m = VISIBLE_TOOL_RE.search(v) or INTERNAL_FILENAME_RE.search(v)
                if m:
                    fails.append({
                        "check": "Q4",
                        "field": f"big_predictions[{idx}].{k}",
                        "sentence": v[:160],
                        "reason": f"큰 예측({bp.get('id', idx+1)}) {k}에 내부 도구/단계명('{m.group(0)}')이 노출돼 있어요 — 시장 말로 바꿔야 해요",
                    })
    for idx, c in enumerate(q_doc.get("citations") or []):
        if not isinstance(c, dict):
            continue
        cid = c.get("id", idx + 1)
        for k in ("source", "title"):
            v = c.get(k)
            if isinstance(v, str) and v.strip():
                m = VISIBLE_TOOL_RE.search(v) or INTERNAL_FILENAME_RE.search(v)
                if m:
                    fails.append({
                        "check": "Q4",
                        "field": f"citations[{cid}].{k}",
                        "sentence": v[:160],
                        "reason": f"인용 [{cid}]에 내부 도구 이름/파일명('{m.group(0)}')이 노출돼 있어요 — '종가·상대수익 공식 집계' 같은 중립 표현으로 바꿔야 해요",
                    })
                    break
    return fails


def check_q16(q_doc):
    """Q16 연결 (v2.4 개정 · 사용자 12/13 반영 2차):
    - 베팅 해부: 'ACTIVE 베팅과 이어지는 한 줄'(bet_link) + 베팅 장 공통 축 단어
    - 독립 해부 (최대 1편 · 맞는 후보 없으면 0편 허용):
      1) 1차 자료 근거(이익을 움직이는 변수가 금리·신용·고용이 아니라는 공시·숫자: non_macro_primary_cite) **필수**
      2) 갈래 민감도는 거부용(veto)만: 네 갈래 중 '-'가 하나라도 있으면 독립 해부 불가
      3) **영업현금흐름(OCF) 플러스 회사만** 허용 (ocf_positive가 False이거나 ocf_ttm <= 0이면 불가)
      4) **임상·허가(FDA/NDA/PDUFA)·소송 같은 맞힐 수 없는 재료가 주된 이유면 불가**
    """
    fails = []
    dissections = q_doc.get("dissections") or []
    indep_list = []
    bet_axis_words = []
    UNPRED_PRIMARY_RE = re.compile(r"임상|FDA|NDA|sNDA|PDUFA|허가\s*일정|승인\s*일정|소송|항소|특허\s*분쟁|인수\s*소문|M&A\s*소문", re.I)

    for d in dissections:
        if not isinstance(d, dict):
            continue
        tk = str(d.get("ticker") or "?")
        kind = str(d.get("kind") or "bet").lower()
        if kind == "independent":
            indep_list.append(tk)
            ev = d.get("path_independent_evidence") or {}
            sens = ev.get("regimes") or {}
            has_primary = bool(str(ev.get("non_macro_primary_cite") or "").strip())
            def _reg_sign(rv):
                return rv.get("sign") if isinstance(rv, dict) else (str(rv).strip() if rv is not None else "")
            neg_regs = [reg for reg in ("BASE", "PIVOT", "SLOWDOWN", "STRESS") if _reg_sign(sens.get(reg)) == "-"]
            if not has_primary:
                fails.append({
                    "check": "Q16",
                    "field": f"dissections[{tk}].path_independent_evidence.non_macro_primary_cite",
                    "sentence": "",
                    "reason": f"독립 해부 {tk}에 필수 1차 자료 근거(이익 변수가 금리·신용·고용이 아니라는 공시·숫자)가 없어요",
                })
            if neg_regs:
                fails.append({
                    "check": "Q16",
                    "field": f"dissections[{tk}].path_independent_evidence.regimes",
                    "sentence": "",
                    "reason": f"독립 해부 {tk}의 10년 갈래 민감도에 '-'({', '.join(neg_regs)})가 있어 거부 기준에 걸렸어요(네 갈래 중 '-' 0개 필수)",
                })
            # 영업현금흐름(OCF) 플러스 필수
            ocf_pos = ev.get("ocf_positive")
            ocf_val = ev.get("ocf_ttm")
            if ocf_pos is False or (isinstance(ocf_val, (int, float)) and ocf_val <= 0):
                fails.append({
                    "check": "Q16",
                    "field": f"dissections[{tk}].path_independent_evidence.ocf",
                    "sentence": "",
                    "reason": f"독립 해부 {tk}의 영업현금흐름(OCF)이 플러스가 아니에요 — 영업현금흐름 플러스 회사만 독립 해부할 수 있어요",
                })
            elif ocf_pos is None and ocf_val is None:
                # 구 픽스처 하위 호환: 명시적 ocf_ttm/ocf_positive가 있으면 검사하고, v2.4 본 보고서에서 누락 시 차단
                if (q_doc.get("meta") or {}).get("revision") != "v2-sample":
                    fails.append({
                        "check": "Q16",
                        "field": f"dissections[{tk}].path_independent_evidence.ocf",
                        "sentence": "",
                        "reason": f"독립 해부 {tk}에 영업현금흐름(OCF) 플러스 확인(`ocf_positive`/`ocf_ttm`)이 빠졌어요",
                    })
            # 임상·허가·소송 등 맞힐 수 없는 재료가 주된 이유면 불가
            driver_blob = " ".join(str(x or "") for x in (ev.get("primary_driver"), ev.get("non_macro_primary_cite"), d.get("one_liner")))
            if UNPRED_PRIMARY_RE.search(driver_blob):
                fails.append({
                    "check": "Q16",
                    "field": f"dissections[{tk}].path_independent_evidence.primary_driver",
                    "sentence": driver_blob[:140],
                    "reason": f"독립 해부 {tk}의 주된 이유에 임상·허가·소송 같은 맞힐 수 없는 재료가 들어 있어요 — 독립 해부 불가 대상이에요",
                })
        else:
            bl = str(d.get("bet_link") or "").strip()
            if not bl:
                fails.append({
                    "check": "Q16",
                    "field": f"dissections[{tk}].bet_link",
                    "sentence": "",
                    "reason": f"베팅 해부 {tk}의 'ACTIVE 베팅과 이어지는 한 줄'(bet_link)이 비어 있어요",
                })
            kw = str(d.get("axis_keyword") or "").strip()
            if kw:
                bet_axis_words.append((tk, kw))

    if len(indep_list) > 1:
        fails.append({
            "check": "Q16",
            "field": "dissections(independent)",
            "sentence": "",
            "reason": f"독립 해부가 {len(indep_list)}편({', '.join(indep_list)})이에요(최대 1편 이하만 허용)",
        })

    # 베팅 장 제목이나 첫 문단에 베팅 해부 공통 축 단어가 나오는지 확인
    if bet_axis_words:
        blocks = q_doc.get("story_blocks") or []
        bet_text = ""
        in_bet = False
        for b in blocks:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "heading":
                in_bet = (b.get("anchor") == "베팅")
                if in_bet:
                    bet_text += " " + str(b.get("text") or "")
            elif in_bet and b.get("type") in ("claim", "paragraph"):
                bet_text += " " + str(b.get("text") or "")
        if bet_text.strip():
            for tk, kw in bet_axis_words:
                if kw not in bet_text:
                    fails.append({
                        "check": "Q16",
                        "field": "anchor[베팅]",
                        "sentence": "",
                        "reason": f"베팅 장 제목·본문에 베팅 해부 {tk}의 공통 축 단어('{kw}')가 없어요",
                    })
    return fails


def check_q17(q_doc):
    """Q17 큰 예측 (v2.4 강화 · 12/13 반영):
    - 정확히 3개, 해부 출신 ≥ 1(기대 범위 숫자), 컨센서스 대비 ≥ 1(출처 포함), 킬·승격 부정형 0개
    - 해부·베팅에서 뺀 종목(`considered_dropped`에 있고 활성 해부/ACTIVE 축에 없는 종목)으로 큰 예측 생성 금지(I5)
    - '회사 가이던스 상단 도달 / 범위 안 / 위쪽 절반'처럼 평소 넘기는 기준은 지난 4분기 가이던스 대비 실적(`past_4q_vs_guide`)과
      평소 상회 폭 초과(`exceeds_4q_beat_norm: true`) 또는 컨센서스 대비 숫자가 없으면 대담한 예측 불인정
    """
    fails = []
    bps = q_doc.get("big_predictions") or []
    if len(bps) != 3:
        fails.append({"check": "Q17", "field": "big_predictions", "sentence": "", "reason": f"큰 예측은 정확히 3개여야 해요(현재 {len(bps)}개)"})
        if not bps:
            return fails

    dis_tks = {str(d.get("ticker") or "").upper() for d in (q_doc.get("dissections") or []) if isinstance(d, dict)}
    active_pb = next((p for p in (q_doc.get("playbooks") or []) if isinstance(p, dict) and p.get("state") == "ACTIVE"), {})
    active_basket = {str(t).upper() for ax in (active_pb.get("long_axes") or []) for t in (ax.get("basket") or []) if t}
    dropped_tks = {str(r.get("ticker") if isinstance(r, dict) else r).upper() for r in (q_doc.get("considered_dropped") or []) if r}
    dropped_only = dropped_tks - dis_tks - active_basket

    from_dis = 0
    vs_cons = 0
    NEG_KILL_RE = re.compile(
        r"(?:킬|종료|승격|전환)\s*(?:조건|선|스위치)?[이가은는]?\s*(?:안\s*켜|켜지지\s*않|발동(?:하지|되지)\s*않|일어나지\s*않|깨지지\s*않|미발동)"
        r"|(?:가산금리|2년물|VIX|실업률)[^.。]{0,20}(?:넘지\s*않는다|깨지\s*않는다|내려가지\s*않는다|일어나지\s*않는다)"
    )
    SOFT_GUIDE_RE = re.compile(r"가이던스\s*(?:상단[에을]?\s*(?:닿|도달)|위쪽\s*절반|범위\s*안|부합)")

    for idx, bp in enumerate(bps):
        if not isinstance(bp, dict):
            fails.append({
                "check": "Q17",
                "field": f"big_predictions[{idx}]",
                "sentence": "",
                "reason": f"큰 예측 {idx + 1}번 카드가 비어 있거나 객체가 아니에요",
            })
            continue
        card_head = str(bp.get("title") or bp.get("claim") or bp.get("statement") or "").strip()
        if len(card_head) < 6:
            fails.append({
                "check": "Q17",
                "field": f"big_predictions[{idx}].statement",
                "sentence": card_head,
                "reason": f"머리 큰 예측 {idx + 1}번 카드 문장(title/claim/statement)이 비어 있어요 — 빈 카드는 허용되지 않아요",
            })
        txt = " ".join(str(bp.get(k) or "") for k in ("title", "claim", "statement", "detail", "why_bold", "metric"))
        if NEG_KILL_RE.search(txt) or bp.get("is_negated_kill"):
            fails.append({
                "check": "Q17",
                "field": f"big_predictions[{idx}]",
                "sentence": txt[:140],
                "reason": "킬·승격 조건의 부정형('○○가 일어나지 않는다')은 큰 예측으로 쓸 수 없어요",
            })
        tk = str(bp.get("ticker") or "").upper()
        if tk and tk in dropped_only:
            fails.append({
                "check": "Q17",
                "field": f"big_predictions[{idx}].ticker",
                "sentence": txt[:140],
                "reason": f"해부·베팅에서 뺀 종목({tk})으로는 큰 예측을 만들 수 없어요(I5)",
            })
        has_cons = (bp.get("consensus_value") is not None and str(bp.get("consensus_source") or "").strip())
        if SOFT_GUIDE_RE.search(card_head):
            has_4q = bool(str(bp.get("past_4q_vs_guide") or "").strip())
            exceeds = bool(bp.get("exceeds_4q_beat_norm"))
            if not (has_4q and (exceeds or has_cons)):
                fails.append({
                    "check": "Q17",
                    "field": f"big_predictions[{idx}]",
                    "sentence": card_head[:140],
                    "reason": "회사가 평소 넘기는 '가이던스 상단 도달·위쪽 절반' 수준은 대담한 예측이 아니에요 — 지난 4분기 가이던스 대비 실적(past_4q_vs_guide)을 적고 그 평소 폭보다 높거나 컨센서스와 다른 숫자여야 해요",
                })
        if bp.get("from_dissection") or (tk and tk in dis_tks):
            if _has_number(bp.get("expected_range") or card_head):
                from_dis += 1
        if has_cons:
            vs_cons += 1

    if from_dis < 1:
        fails.append({"check": "Q17", "field": "big_predictions", "sentence": "", "reason": "큰 예측 중 해부 대상에서 나온 숫자 예측이 1개 이상 있어야 해요"})
    if vs_cons < 1:
        fails.append({"check": "Q17", "field": "big_predictions", "sentence": "", "reason": "큰 예측 중 시장 컨센서스와 다른 숫자(컨센서스 값+출처 포함)가 1개 이상 있어야 해요"})
    return fails


def check_q18(q_doc):
    """Q18 도달 가능성: 모든 갈래에 먼저 켜지는 경로가 있고, 특정 달 지표('1월 고용')가 0개."""
    fails = []
    res = quarterly_engine.test_path_reachability(q_doc)
    for h in (res.get("month_bound_hits") or []):
        fails.append({"check": "Q18", "field": f"playbooks[{h['playbook']}].{h['cond_id']}", "sentence": h["matched"], "reason": h["reason"]})
    for r in (res.get("results") or []):
        if not r.get("reachable"):
            fails.append({"check": "Q18", "field": f"playbooks[{r['playbook']}]", "sentence": "", "reason": r.get("reason") or f"{r['playbook']} 도달 불가"})
    return fails


def check_q19(q_doc, f2_prose=None, f3_prose=None):
    """Q19 편집 보존: F3 전후 숫자 집합, 반론 핵심·출처, 정직한 단서 문단 보존."""
    if f2_prose is not None and f3_prose is not None:
        res = quarterly_assemble.check_f3_preservation(f2_prose, f3_prose)
        return res.get("failures") or []
    f3c = q_doc.get("f3_edit_check")
    if isinstance(f3c, dict):
        if f3c.get("f2_prose") is not None and f3c.get("f3_prose") is not None:
            return quarterly_assemble.check_f3_preservation(f3c["f2_prose"], f3c["f3_prose"]).get("failures") or []
        return list(f3c.get("failures") or [])
    return []


SENTENCE_TITLE_RE = re.compile(
    r"(?:다|요|까|나|라|지|면|는가|인가|한다|된다|이다|있다|없다|지켜요|이긴다|올린다|높인다|받는다|바뀐다|열린다|돌아온다|앞선다|시험하나|있나|이유|자리|줄|길)[\s.!?]*$"
)
VERB_OR_PRED_RE = re.compile(
    r"(?:다|요|까|나|지|면|는가|인가|한다|된다|이다|있다|없다|오른|내린|올라가|내려가|갈라지|쌓인|받는|이긴|바뀐|꺾인|버틴|돌아온|커진|열린|줄어|늘어|앞선|시험|깨지|흔들)"
)


def _is_sentence_title(title: str) -> bool:
    """장 제목이 명사구 나열이 아니라 주장 문장형인지 판별해요."""
    t = str(title or "").strip()
    if len(t) < 6:
        return False
    # 콜론 뒤 부제가 있으면 뒤쪽 절 우선 확인
    core = t.split(":", 1)[1].strip() if ":" in t else t
    return bool(VERB_OR_PRED_RE.search(core))


def check_q20(q_doc):
    """Q20 닻 (v2.4 개정): 7개 닻 순서, 장 6~10개, 문장형 장 제목, 장마다 claim, 개요 장 구성 이유 한 줄."""
    fails = []
    outline = q_doc.get("outline") or {}
    if not str(outline.get("structure_reason") or "").strip():
        fails.append({"check": "Q20", "field": "outline.structure_reason", "sentence": "", "reason": "F1 개요에 장 구성 이유 한 줄(structure_reason)이 없어요"})

    blocks = q_doc.get("story_blocks") or []
    headings = [b for b in blocks if isinstance(b, dict) and b.get("type") == "heading"]
    if not (6 <= len(headings) <= 10):
        fails.append({"check": "Q20", "field": "story_blocks(headings)", "sentence": "", "reason": f"장 수가 {len(headings)}개예요(6~10개 범위여야 해요)"})

    # 7개 닻 순서 검사 ('머리'는 header/meta 존재로 충족, 나머지 6개 닻은 heading.anchor 순서 검사)
    has_head = bool((q_doc.get("header") or {}).get("headline") or (q_doc.get("thesis") or {}).get("headline"))
    found_anchors = ["머리"] if has_head else []
    for h in headings:
        anc = h.get("anchor")
        if anc and anc in ("복기", "베팅", "해부", "깨지면", "반론", "달력"):
            if not found_anchors or found_anchors[-1] != anc:
                found_anchors.append(anc)

    expected = ["머리", "복기", "베팅", "해부", "깨지면", "반론", "달력"]
    # 중복 해부 등 허용하되 모든 닻이 존재하고 첫 등장 인덱스가 strictly increasing인지 확인
    positions = {}
    for idx, a in enumerate(found_anchors):
        if a not in positions:
            positions[a] = idx
    missing_anc = [a for a in expected if a not in positions]
    if missing_anc:
        fails.append({"check": "Q20", "field": "anchors", "sentence": "", "reason": f"필수 닻이 빠졌어요: {', '.join(missing_anc)}"})
    else:
        pos_seq = [positions[a] for a in expected]
        if pos_seq != sorted(pos_seq):
            fails.append({"check": "Q20", "field": "anchors", "sentence": " → ".join(found_anchors), "reason": f"7개 닻 순서가 뒤바뀌었어요(필수 순서: {' → '.join(expected)})"})

    # 장마다 문장형 제목 & claim 1개 이상 확인
    cur_ch = None
    ch_claims = {}
    for b in blocks:
        if not isinstance(b, dict):
            continue
        if b.get("type") == "heading":
            cur_ch = b.get("id") or b.get("text")
            ch_claims[cur_ch] = 0
            title = str(b.get("text") or "")
            if not _is_sentence_title(title):
                fails.append({"check": "Q20", "field": f"heading[{cur_ch}]", "sentence": title, "reason": f"장 제목('{title}')이 명사형이에요 — 주장 문장형으로 써야 해요"})
        elif b.get("type") == "claim" and cur_ch is not None:
            ch_claims[cur_ch] = ch_claims.get(cur_ch, 0) + 1

    for ch_id, cnt in ch_claims.items():
        if cnt < 1:
            fails.append({"check": "Q20", "field": f"chapter[{ch_id}]", "sentence": "", "reason": f"장 '{ch_id}'에 굵은 주장(claim) 블록이 없어요"})
    return fails


def check_q21(q_doc):
    """Q21 놓친 승자: 복기 장에 missed_table이 있고, 모든 행에 분류·원인·오른 이유(출처)가 있어야 함."""
    fails = []
    blocks = q_doc.get("story_blocks") or []
    cur_anchor = None
    review_missed = []
    for b in blocks:
        if not isinstance(b, dict):
            continue
        if b.get("type") == "heading":
            cur_anchor = b.get("anchor")
        elif b.get("type") == "missed_table" and cur_anchor == "복기":
            review_missed.append(b)
    if not review_missed:
        fails.append({"check": "Q21", "field": "anchor[복기].missed_table", "sentence": "", "reason": "복기 장에 놓친 승자 표(missed_table)가 없어요"})
        return fails

    rows = review_missed[0].get("rows") or []
    if not rows:
        fails.append({"check": "Q21", "field": "missed_table.rows", "sentence": "", "reason": "놓친 승자 표에 행이 0개예요"})
        return fails

    for i, r in enumerate(rows):
        tk = str(r.get("ticker") or f"row#{i+1}")
        cls = str(r.get("classification") or "").strip()
        cause = str(r.get("cause") or "").strip()
        why = str(r.get("why_up") or "").strip()
        raw_c = r.get("cite")
        if isinstance(raw_c, list):
            cite = ", ".join(str(x).strip() for x in raw_c if str(x).strip())
        else:
            cite = str(raw_c or r.get("source") or "").strip()
        if not cls:
            fails.append({"check": "Q21", "field": f"missed_table[{tk}].classification", "sentence": "", "reason": f"{tk}: 분류가 비어 있어요"})
        if not cause:
            fails.append({"check": "Q21", "field": f"missed_table[{tk}].cause", "sentence": "", "reason": f"{tk}: 원인이 비어 있어요"})
        unverified_ok = (cite == "출처 미확보" and "출처 미확보" in why)
        if not unverified_ok and (not why or not cite or cite.lower() in ("없음", "n/a", "-", "—")):
            fails.append({"check": "Q21", "field": f"missed_table[{tk}].why_up", "sentence": "", "reason": f"{tk}: 오른 이유 한 줄 또는 출처가 비어 있어요"})
    return fails


def check_q22(q_doc, candidates_wide=None):
    """Q22 후보 입구 (사용자 보정 반영):
    1) 넓은 후보 모집단이 scan_liquidity_rows (scan_rows 600위·거래량 50만 컷 금지)
    2) 체급 상위 출처(mega_cap_top15) 1개 이상
    3) 한 출처당 6개 이하
    4) 시총 상위 5는 좁힌 후보 또는 '검토했지만 뺀 후보 표'(considered_dropped)에 모두 존재
    (※ 설비투자 25% 필터는 코드에 없으므로 Q22에서 제외)
    """
    fails = []
    cw = candidates_wide if isinstance(candidates_wide, dict) else (q_doc.get("candidates_wide") or {})
    if not cw:
        return fails

    pool_src = str(cw.get("pool_source") or "").strip()
    if pool_src != "scan_liquidity_rows":
        fails.append({
            "check": "Q22",
            "field": "candidates_wide.pool_source",
            "sentence": pool_src,
            "reason": f"넓은 후보 모집단이 '{pool_src or '(없음)'}'이에요 — 반드시 scan_liquidity_rows(시총 50억$·거래대금 5천만$)를 써야 해요(scan_rows 600위 컷 금지)",
        })

    src_counts = cw.get("source_counts") or {}
    if int(src_counts.get("mega_cap_top15") or 0) < 1:
        fails.append({
            "check": "Q22",
            "field": "candidates_wide.source_counts.mega_cap_top15",
            "sentence": "",
            "reason": "넓은 후보에 '체급 상위'(mega_cap_top15) 출처가 0개예요(1개 이상 필수)",
        })
    for sname, cnt in src_counts.items():
        if int(cnt or 0) > 6:
            fails.append({
                "check": "Q22",
                "field": f"candidates_wide.source_counts.{sname}",
                "sentence": "",
                "reason": f"출처 '{sname}'에서 {cnt}개를 뽑았어요(한 출처당 최대 6개)",
            })

    top5 = [str(t).upper() for t in (cw.get("top5_mcap") or [])]
    narrowed = {str(d.get("ticker") if isinstance(d, dict) else d).upper() for d in (q_doc.get("narrowed_candidates") or q_doc.get("dissections") or []) if d}
    dropped = {str(d.get("ticker") if isinstance(d, dict) else d).upper() for d in (q_doc.get("considered_dropped") or []) if d}
    covered = narrowed | dropped
    missing_t5 = [t for t in top5 if t not in covered]
    if missing_t5:
        fails.append({
            "check": "Q22",
            "field": "considered_dropped",
            "sentence": "",
            "reason": f"시총 상위 5 중 좁힌 후보·'검토했지만 뺀 후보 표' 어디에도 없는 종목이 있어요: {', '.join(missing_t5)}",
        })
    return fails


def _to_float_opt(val):
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).replace(",", "").replace("−", "-").strip()
    m = re.search(r"[+\-]?\d+(?:\.\d+)?", s)
    return float(m.group(0)) if m else None


def check_q23(q_doc, candidates_wide=None):
    """Q23 오른 종목의 '계속 오를 이유' 검사 (2026-12-14 개정 · 운행 3부터 적용):
    - 공통 조건: 베팅 대표 해부 대상(kind != 'independent')의 종가는 200일선 위여야 함(200일선 아래면 실패).
    - 반응 판정이 '이미 반영'이면 unreacted_angle.type이 아래 넷 중 하나 이상을 숫자와 출처로 증명해야 함:
      1) estimate_outrun: 추정치(또는 가이던스/RPO 대체) 변화율 ≥ 주가 상승률, period·cite 필수 (밸류에이션 단어 금지)
      2) duration: 1차 출처 cite ≥ 1 + 지속 기간(날짜/분기) + 시장 기대 숫자 필수
      3) next_link: 같은 사슬 다음 고리 회사의 반응 판정이 '미반영'
      4) dated_event: 날짜가 정해진 촉매 사건 + 숫자 근거 + cite
    """
    fails = []
    cw = candidates_wide if isinstance(candidates_wide, dict) else (q_doc.get("candidates_wide") or {})
    wide_by_tk = {
        str(c.get("ticker") or "").upper(): c
        for c in (cw.get("candidates") or [])
        if isinstance(c, dict) and c.get("ticker")
    }
    snap_rel = ((q_doc.get("visual_snapshot") or {}).get("rel") or {})
    cite_by_id = {
        c.get("id"): c
        for c in (q_doc.get("citations") or [])
        if isinstance(c, dict) and c.get("id") is not None
    }
    ALLOWED_TYPES = {"estimate_outrun", "duration", "next_link", "dated_event"}
    VAL_WORDS = ("싸다", "저평가", "비싸다", "고평가", "밸류에이션 매력", "PER")

    for d in (q_doc.get("dissections") or []):
        if not isinstance(d, dict):
            continue
        if str(d.get("kind") or "bet").lower() == "independent":
            continue
        tk = str(d.get("ticker") or "?").upper()
        wc = wide_by_tk.get(tk) or {}
        sr = snap_rel.get(tk) or {}

        # 0) 공통 조건: 베팅 대표는 종가가 200일선 위여야 함
        vs200 = d.get("vs200_pct")
        if vs200 is None:
            vs200 = wc.get("vs200_pct")
        if vs200 is None:
            vs200 = sr.get("vs200_pct")
        if vs200 is None:
            c_px = d.get("close") or wc.get("close") or sr.get("close")
            m200 = d.get("ma200") or wc.get("ma200") or sr.get("ma200")
            if isinstance(c_px, (int, float)) and isinstance(m200, (int, float)) and m200 > 0:
                vs200 = (c_px / m200 - 1.0) * 100.0
        above_200 = d.get("above_200d") if d.get("above_200d") is not None else wc.get("above_200d")
        if (above_200 is False) or (isinstance(vs200, (int, float)) and vs200 <= 0.0):
            fails.append({
                "check": "Q23",
                "field": f"dissections[{tk}].vs200_pct",
                "sentence": f"vs200_pct={vs200}",
                "reason": f"베팅 대표 {tk}가 200일선 아래(vs200={vs200}%)예요 — 추세가 깨진 종목은 온도계로만 보고 베팅 대표로 올릴 수 없어요",
            })

        verdict = str(d.get("reaction_verdict") or wc.get("reaction_verdict") or "").strip()
        if verdict != "이미 반영":
            continue

        ua_raw = d.get("unreacted_angle")
        ua_list = [x for x in ua_raw if isinstance(x, dict)] if isinstance(ua_raw, list) else ([ua_raw] if isinstance(ua_raw, dict) and ua_raw else [])
        if not ua_list:
            fails.append({
                "check": "Q23",
                "field": f"dissections[{tk}].unreacted_angle",
                "sentence": "",
                "reason": f"{tk}의 반응 판정이 '이미 반영'인데 계속 오를 각도(unreacted_angle: estimate_outrun·duration·next_link·dated_event)가 비어 있어요",
            })
            continue

        # list 형태(복수 각도 제시)면 넷 중 하나 이상이 조건을 통과하면 통과, 모두 실패하면 첫 실패 사유 기록
        angle_pass = False
        first_angle_fails = []
        for ua in ua_list:
            afails = []
            utype = str(ua.get("type") or "").strip()
            if utype not in ALLOWED_TYPES:
                afails.append({
                    "check": "Q23",
                    "field": f"dissections[{tk}].unreacted_angle.type",
                    "sentence": utype,
                    "reason": f"{tk}의 unreacted_angle.type('{utype}')이 허용값(estimate_outrun · duration · next_link · dated_event)이 아니에요",
                })
                if not first_angle_fails:
                    first_angle_fails = afails
                continue

            claim = str(ua.get("claim") or ua.get("event") or ua.get("why_unknown") or "").strip()
            nums = ua.get("numbers") if isinstance(ua.get("numbers"), dict) else {}
            nums_raw = ua.get("numbers")
            nums_txt = json.dumps(nums_raw, ensure_ascii=False) if isinstance(nums_raw, (dict, list)) else str(nums_raw or "")
            cite = ua.get("cite")
            cite_ids = _cite_ids_list(cite)
            has_cite = bool(cite_ids) or (isinstance(cite, list) and len(cite) > 0) or (isinstance(cite, str) and bool(cite.strip()))

            if utype == "estimate_outrun":
                est_chg = _to_float_opt(
                    ua.get("estimate_chg_pct")
                    if ua.get("estimate_chg_pct") is not None
                    else (ua.get("proxy_chg_pct") if ua.get("proxy_chg_pct") is not None else (nums.get("estimate_chg_pct") if nums.get("estimate_chg_pct") is not None else (nums.get("proxy_chg_pct") if nums.get("proxy_chg_pct") is not None else nums.get("guide_raise_pct"))))
                )
                px_chg = _to_float_opt(
                    ua.get("price_chg_pct") if ua.get("price_chg_pct") is not None else nums.get("price_chg_pct")
                )
                period = str(ua.get("period") or nums.get("period") or "").strip()
                if est_chg is None or px_chg is None or not period or not has_cite:
                    afails.append({
                        "check": "Q23",
                        "field": f"dissections[{tk}].unreacted_angle",
                        "sentence": claim[:140],
                        "reason": f"{tk}의 estimate_outrun에 추정치(또는 대체 지표) 변화율 · 주가 상승률 · 기간(period) · 출처(cite)가 모두 있어야 해요",
                    })
                elif est_chg < px_chg:
                    afails.append({
                        "check": "Q23",
                        "field": f"dissections[{tk}].unreacted_angle.estimate_chg_pct",
                        "sentence": f"est={est_chg}% vs price={px_chg}% ({period})",
                        "reason": f"{tk}의 추정치/대체 지표 상향률({est_chg:+.1f}%)이 같은 기간({period}) 주가 상승률({px_chg:+.1f}%)보다 낮아요(이상이어야 통과)",
                    })
                blob_val = f"{claim} {nums_txt}"
                for vw in VAL_WORDS:
                    if vw in blob_val:
                        afails.append({
                            "check": "Q23",
                            "field": f"dissections[{tk}].unreacted_angle.claim",
                            "sentence": claim[:140],
                            "reason": f"{tk}의 estimate_outrun에 밸류에이션 표현('{vw}')이 들어 있어요 — 속도 비교만 써야 해요",
                        })
                        break

            elif utype == "duration":
                horizon_txt = str(ua.get("duration_horizon") or ua.get("horizon") or nums.get("duration_horizon") or nums.get("horizon") or "").strip()
                mkt_exp = ua.get("market_expectation") if ua.get("market_expectation") is not None else (ua.get("consensus_expectation") if ua.get("consensus_expectation") is not None else nums.get("market_expectation"))
                mkt_exp_txt = json.dumps(mkt_exp, ensure_ascii=False) if isinstance(mkt_exp, (dict, list)) else str(mkt_exp or "").strip()
                has_primary_cite = False
                if cite_ids:
                    if cite_by_id:
                        for cid in cite_ids:
                            cobj = cite_by_id.get(cid)
                            if isinstance(cobj, dict) and (str(cobj.get("grade") or "").strip() == "1차" or cobj.get("tier") == 1):
                                has_primary_cite = True
                                break
                    else:
                        has_primary_cite = True
                elif isinstance(cite, str) and cite.strip() and any(k in cite.lower() for k in ("10-k", "10-q", "8-k", "공시", "보도자료", "1차", "어닝콜", "ir")):
                    has_primary_cite = True
                if not has_primary_cite:
                    afails.append({
                        "check": "Q23",
                        "field": f"dissections[{tk}].unreacted_angle.cite",
                        "sentence": claim[:140],
                        "reason": f"{tk}의 duration 각도에 1차 출처(공시·계약·실적 자료) cite가 1개 이상 있어야 해요",
                    })
                if not horizon_txt or not re.search(r"202\d|203\d|분기|년|개월|Q[1-4]|FY\d", horizon_txt, re.I):
                    afails.append({
                        "check": "Q23",
                        "field": f"dissections[{tk}].unreacted_angle.duration_horizon",
                        "sentence": horizon_txt[:100],
                        "reason": f"{tk}의 duration 각도에 지속 기간(날짜나 분기: duration_horizon)이 없어요",
                    })
                if not mkt_exp_txt or not _has_number(mkt_exp_txt):
                    afails.append({
                        "check": "Q23",
                        "field": f"dissections[{tk}].unreacted_angle.market_expectation",
                        "sentence": mkt_exp_txt[:100],
                        "reason": f"{tk}의 duration 각도에 시장 기대가 지속 기간을 다 반영하지 않았다는 숫자(market_expectation)가 없어요",
                    })

            elif utype == "next_link":
                if not claim or not nums_txt.strip() or not _has_number(nums_txt) or not has_cite:
                    afails.append({
                        "check": "Q23",
                        "field": f"dissections[{tk}].unreacted_angle",
                        "sentence": claim[:140],
                        "reason": f"{tk}의 next_link에 claim · 숫자 근거(numbers) · 출처(cite)가 모두 있어야 해요",
                    })
                nl_tk = str(ua.get("next_link_ticker") or ua.get("target_ticker") or "").upper()
                nl_verdict = str(ua.get("next_link_verdict") or (wide_by_tk.get(nl_tk) or {}).get("reaction_verdict") or "").strip()
                if nl_verdict != "미반영":
                    afails.append({
                        "check": "Q23",
                        "field": f"dissections[{tk}].unreacted_angle.next_link_verdict",
                        "sentence": f"{nl_tk}:{nl_verdict}",
                        "reason": f"{tk}의 다음 고리({nl_tk or '?'}) 반응 판정이 '{nl_verdict or '미확인'}'이에요 — 다음 고리 회사는 반드시 '미반영'이어야 해요",
                    })

            elif utype == "dated_event":
                if not claim or not nums_txt.strip() or not _has_number(nums_txt) or not has_cite:
                    afails.append({
                        "check": "Q23",
                        "field": f"dissections[{tk}].unreacted_angle",
                        "sentence": claim[:140],
                        "reason": f"{tk}의 dated_event에 claim · 숫자 근거(numbers) · 출처(cite)가 모두 있어야 해요",
                    })
                else:
                    # 2026-12-14 fix3 3장 1: dated_event 강화 — 날짜만으로는 통과 불가,
                    # 확인할 숫자 문턱이 지난 4분기 평소 가이던스 상회 폭(beat norm)을 넘어야 함(Q17과 동일 기준)
                    p4q = ua.get("past_4q_vs_guide") if isinstance(ua.get("past_4q_vs_guide"), list) else (nums.get("past_4q_vs_guide") if isinstance(nums.get("past_4q_vs_guide"), list) else None)
                    exceeds_flag = ua.get("exceeds_4q_beat_norm") if "exceeds_4q_beat_norm" in ua else nums.get("exceeds_4q_beat_norm")
                    th_beat_pct = _to_float_opt(
                        ua.get("threshold_vs_guide_pct") if ua.get("threshold_vs_guide_pct") is not None
                        else (nums.get("threshold_vs_guide_pct") if nums.get("threshold_vs_guide_pct") is not None else nums.get("threshold_beat_pct"))
                    )
                    norm_beat_pct = _to_float_opt(
                        ua.get("past_4q_norm_beat_pct") if ua.get("past_4q_norm_beat_pct") is not None
                        else (nums.get("past_4q_norm_beat_pct") if nums.get("past_4q_norm_beat_pct") is not None else nums.get("norm_beat_pct"))
                    )
                    if norm_beat_pct is None and p4q:
                        beats = []
                        for qrow in p4q:
                            if not isinstance(qrow, dict):
                                continue
                            g_nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", str(qrow.get("guide") or "").replace(",", ""))]
                            a_nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", str(qrow.get("actual") or "").replace(",", ""))]
                            if g_nums and a_nums:
                                g_top = max(g_nums)
                                act_v = a_nums[0]
                                if g_top > 0:
                                    beats.append((act_v - g_top) / g_top * 100.0)
                        if beats:
                            norm_beat_pct = max(beats)
                    if th_beat_pct is None:
                        g_top_v = _to_float_opt(ua.get("guide_top") if ua.get("guide_top") is not None else nums.get("guide_top"))
                        th_v = _to_float_opt(ua.get("threshold") if ua.get("threshold") is not None else nums.get("threshold"))
                        if g_top_v and th_v and g_top_v > 0:
                            th_beat_pct = (th_v - g_top_v) / g_top_v * 100.0

                    justif = str(ua.get("threshold_justification") or nums.get("threshold_justification") or "").strip()
                    if exceeds_flag is False:
                        afails.append({
                            "check": "Q23",
                            "field": f"dissections[{tk}].unreacted_angle.exceeds_4q_beat_norm",
                            "sentence": claim[:140],
                            "reason": f"{tk}의 dated_event 확인 문턱이 지난 4분기 평소 상회 폭(exceeds_4q_beat_norm=false)을 넘지 못해요",
                        })
                    elif th_beat_pct is not None and norm_beat_pct is not None and th_beat_pct <= norm_beat_pct:
                        afails.append({
                            "check": "Q23",
                            "field": f"dissections[{tk}].unreacted_angle.threshold",
                            "sentence": f"threshold_vs_guide={th_beat_pct:+.2f}% <= past_4q_norm={norm_beat_pct:+.2f}%",
                            "reason": f"{tk}의 dated_event 문턱 상회 폭({th_beat_pct:+.2f}%)이 지난 4분기 평소 상회 폭({norm_beat_pct:+.2f}%) 이하예요 — 날짜만으로는 통과할 수 없어요",
                        })
                    elif (exceeds_flag is not True) and (not p4q or len(p4q) < 2) and (not justif):
                        afails.append({
                            "check": "Q23",
                            "field": f"dissections[{tk}].unreacted_angle.past_4q_vs_guide",
                            "sentence": claim[:140],
                            "reason": f"{tk}의 dated_event에 지난 4분기 가이던스 대비 실적(past_4q_vs_guide)과 평소 상회 폭 초과 판정(exceeds_4q_beat_norm) 또는 문턱 선택 사유(threshold_justification)가 필요해요",
                        })

            if not afails:
                angle_pass = True
                break
            if not first_angle_fails:
                first_angle_fails = afails
        if not angle_pass:
            fails.extend(first_angle_fails)
    return fails


def check_q24(q_doc, q_facts=None, bars_map=None, fred_map=None, sigma_min=0.5):
    """Q24 이미 충족 · 너무 가까움 (2026-12-14 2-2):
    기준일에 이미 충족된 조건(단 '켜진 뒤 해제' 표시 예외) 또는 20거래일 변동폭(σ20) 기준 0.5σ 미만 거리 차단."""
    res = quarterly_engine.evaluate_q24_condition_distances(
        q_doc, price_map=bars_map, fred_map=fred_map, q_facts=q_facts, sigma_min=sigma_min,
    )
    return list(res.get("fails") or [])


def check_q25(q_doc):
    """Q25 동시 켜짐 (2026-12-14 2-2):
    금리 방향 전제가 반대인 두 갈래가 한 상태에서 동시에 ACTIVE가 될 수 있는 겹침 구간 차단."""
    res = quarterly_engine.evaluate_q25_simultaneous_activation(q_doc)
    return list(res.get("fails") or [])


def _q26_series_aliases(key: str) -> list:
    ku = str(key or "").strip().upper()
    if ku == "US03M":
        return ["US03M", "DGS3MO", "US03MY"]
    if ku == "US02Y":
        return ["US02Y", "DGS2"]
    if ku == "US10Y":
        return ["US10Y", "DGS10"]
    if ku in ("HY_OAS", "BAMLH0A0HYM2"):
        return ["BAMLH0A0HYM2", "HY_OAS"]
    return [str(key or "").strip(), ku]


Q27_REASON_KINDS = ("event", "history", "structure", "consistency")


def check_q27(q_doc):
    """Q27 문턱 근거 (2026-12-14 분기 개정 v2.1 · 결정 3):
    모든 시장 시계열 조건(kill_switch.price/auto, activation_trigger.auto, milestones.auto)에
    level_reason(왜 이 숫자인가 한 줄)과 reason_kind(event|history|structure|consistency)가 있어야 해요."""
    fails = []
    for pb in (q_doc.get("playbooks") or []):
        if not isinstance(pb, dict):
            continue
        pid = str(pb.get("id") or "?")
        ks = pb.get("kill_switch") or {}
        at = pb.get("activation_trigger") or {}
        ms = pb.get("milestones") or {}
        items = (
            [("kill_switch.price", c) for c in (ks.get("price") or [])]
            + [("kill_switch.auto", c) for c in (ks.get("auto") or [])]
            + [("activation_trigger.auto", c) for c in (at.get("auto") or [])]
            + [("milestones.auto", c) for c in (ms.get("auto") or [])]
        )
        for path, c in items:
            if not isinstance(c, dict):
                continue
            cid = str(c.get("id") or c.get("target") or "?")
            field = f"playbooks[{pid}].{path}[{cid}]"
            if not str(c.get("level_reason") or "").strip():
                fails.append({"check": "Q27", "field": field, "sentence": "",
                              "reason": f"{pid} {cid}({c.get('target')} {c.get('level')})에 '왜 이 숫자인가' 한 줄(level_reason)이 없어요"})
            kind = str(c.get("reason_kind") or "").strip()
            if kind not in Q27_REASON_KINDS:
                fails.append({"check": "Q27", "field": field, "sentence": "",
                              "reason": f"{pid} {cid}의 근거 종류(reason_kind)가 event·history·structure·consistency 중 하나가 아니에요(현재 '{kind}')"})
    return fails


def check_q26(q_doc):
    """Q26 빈 그림 (2026-12-14 화면 수정):
    숫자 칸이 비었거나, 표 행 0개, 시세 0개, 막대·게이지 값 null, '없어요'·'[object Object]' 대체 문구가
    하나라도 있는 그림 블록을 차단해요."""
    fails = []
    snap = q_doc.get("visual_snapshot") or {}
    snap_series = snap.get("series") or {}
    snap_rel = snap.get("rel") or {}
    blocks = q_doc.get("story_blocks") or []

    BAD_PHRASES = ("겹쳐 볼 시세가 없어요", "자료가 없어요", "[object Object]")
    VISUAL_TYPES = {
        "quarter_strip", "data_table", "missed_table", "compare_chart", "rel_bars",
        "horizon_chips", "path_chips", "earnings_track", "filing_excerpt", "causal_chain",
        "threshold_gauge", "threshold_gauges", "timeline", "quarter_calendar",
        "belief_vs_outcome", "reaction_map", "chart_single", "supply_map", "cash_clock",
        "est_vs_price", "macro_atlas",
    }

    def _add(idx, btype, reason):
        fails.append({
            "check": "Q26",
            "field": f"story_blocks[{idx}]({btype})",
            "sentence": "",
            "reason": reason,
        })

    def _has_series(sym):
        for cand in _q26_series_aliases(sym):
            arr = snap_series.get(cand)
            if isinstance(arr, list) and len(arr) >= 5:
                return True
        return False

    for i, b in enumerate(blocks):
        if not isinstance(b, dict):
            continue
        bt = str(b.get("type") or "").strip()
        if bt not in VISUAL_TYPES:
            continue

        raw_txt = json.dumps(b, ensure_ascii=False)
        for bad in BAD_PHRASES:
            if bad in raw_txt:
                _add(i, bt, f"그림 블록 안에 대체·오류 문구('{bad}')가 들어 있어요")

        if bt == "quarter_strip":
            qs = b.get("quarters") or []
            if not qs:
                _add(i, bt, "quarter_strip에 분기 카드가 0개예요")
            else:
                for qi, qit in enumerate(qs):
                    if not isinstance(qit, dict):
                        _add(i, bt, f"quarter_strip 카드[{qi}] 형식이 비어 있어요")
                        continue
                    has_m = isinstance(qit.get("metrics"), list) and any(
                        isinstance(m, dict) and (m.get("value") is not None or m.get("fact"))
                        for m in qit["metrics"]
                    )
                    has_alt = any(qit.get(k) not in (None, "", []) for k in ("spy_q", "leader", "laggard"))
                    if not (has_m or has_alt):
                        _add(i, bt, f"quarter_strip 카드[{qi}]({qit.get('q') or qit.get('label') or '?'})에 표시할 숫자가 하나도 없어요")

        elif bt == "data_table":
            rows = b.get("rows") or []
            if not rows:
                _add(i, bt, "data_table 행(rows)이 0개예요")
            else:
                empty_r = 0
                for r in rows:
                    cells = r if isinstance(r, list) else (r.get("cells") if isinstance(r, dict) else None)
                    if not isinstance(cells, list) or not any(str(c).strip() for c in cells if c is not None):
                        empty_r += 1
                if empty_r > 0:
                    _add(i, bt, f"data_table에 비어 있거나 셀이 없는 행이 {empty_r}개 있어요")

        elif bt == "missed_table":
            rows = b.get("rows") or []
            if not rows:
                _add(i, bt, "missed_table 행이 0개예요")

        elif bt == "compare_chart":
            # Mode A: category x + numeric series[].values
            x_vals = b.get("x")
            ser = b.get("series")
            is_cat = (
                isinstance(x_vals, list) and len(x_vals) >= 2
                and isinstance(ser, list) and len(ser) >= 1
                and all(isinstance(s, dict) and isinstance(s.get("values"), list) and any(isinstance(v, (int, float)) for v in s["values"]) for s in ser)
            )
            if not is_cat:
                # Mode B: time-series keys from symbols / tickers / series
                keys = []
                for field_k in ("symbols", "tickers"):
                    if isinstance(b.get(field_k), list):
                        for x in b[field_k]:
                            if isinstance(x, str) and x.strip():
                                keys.append(x.strip())
                if not keys and isinstance(ser, list):
                    for x in ser:
                        if isinstance(x, str) and x.strip():
                            keys.append(x.strip())
                        elif isinstance(x, dict):
                            k = x.get("key") or x.get("symbol") or x.get("ticker")
                            if isinstance(k, str) and k.strip():
                                keys.append(k.strip())
                if not keys:
                    _add(i, bt, "compare_chart에 시세 키(symbols/tickers/series)가 없어요")
                else:
                    missing = [k for k in keys if not _has_series(k)]
                    if missing:
                        _add(i, bt, f"compare_chart가 가리키는 시세 키가 visual_snapshot.series에 없어요: {', '.join(missing)}")

        elif bt == "chart_single":
            sym = b.get("symbol") or b.get("ticker")
            if not sym or not _has_series(sym):
                _add(i, bt, f"chart_single 시세 키({sym or '?'})가 visual_snapshot.series에 없어요")

        elif bt == "rel_bars":
            bars = b.get("bars")
            syms = b.get("symbols")
            if isinstance(bars, list) and bars:
                bad_bars = [
                    x for x in bars
                    if not isinstance(x, dict) or not any(isinstance(x.get(k), (int, float)) for k in ("value", "v", "ex_spy", "ex_spy_3m", "ret"))
                ]
                if bad_bars:
                    _add(i, bt, f"rel_bars에 막대 값이 비어 있는 항목이 {len(bad_bars)}개 있어요")
            elif isinstance(syms, list) and syms:
                win = str(b.get("window") or "3m").lower()
                miss = [s for s in syms if not isinstance((snap_rel.get(s) or {}).get(win), (int, float))]
                if miss:
                    _add(i, bt, f"rel_bars 종목({', '.join(miss)})의 {win} 상대수익 값이 visual_snapshot.rel에 없어요")
            else:
                _add(i, bt, "rel_bars에 bars/symbols 자료가 없어요")

        elif bt == "horizon_chips":
            chips = b.get("chips")
            if isinstance(chips, list) and chips:
                if not any(isinstance(c, dict) and (c.get("value") is not None or c.get("text")) for c in chips):
                    _add(i, bt, "horizon_chips에 값이 채워진 칩이 없어요")
            else:
                tk = str(b.get("ticker") or "").upper()
                has_inline = any(b.get(k) is not None for k in ("ex_spy_3m", "ex_spy_1y", "ex_spy_2y", "vs_52w_high_pct"))
                if not has_inline and tk not in snap_rel:
                    _add(i, bt, f"horizon_chips 종목({tk or '?'})의 기간별 수익 숫자가 없어요")

        elif bt == "path_chips":
            chips = b.get("chips")
            regs = b.get("regimes")
            if isinstance(chips, list) and chips:
                num_ok = sum(
                    1 for c in chips
                    if isinstance(c, dict) and any(isinstance(c.get(k), (int, float)) for k in ("avg_ex_spy_pp", "ex_spy_pp", "value"))
                )
                if num_ok == 0:
                    _add(i, bt, "path_chips에 숫자 값이 채워진 갈래 칩이 0개예요")
            elif isinstance(regs, dict) and regs:
                num_ok = sum(
                    1 for v in regs.values()
                    if isinstance(v, dict) and any(isinstance(v.get(k), (int, float)) for k in ("avg_ex_spy_pp", "ex_spy_pp"))
                )
                if num_ok == 0:
                    _add(i, bt, "path_chips regimes에 숫자 값이 채워진 갈래가 0개예요")
            else:
                _add(i, bt, "path_chips에 chips/regimes 자료가 없어요")

        elif bt == "earnings_track":
            reps = b.get("reports") or b.get("quarters") or []
            if not reps:
                _add(i, bt, "earnings_track에 실적 행(reports)이 0개예요")
            else:
                for ri, r in enumerate(reps):
                    if not isinstance(r, dict):
                        _add(i, bt, f"earnings_track 행[{ri}]이 비어 있어요")
                        continue
                    has_rev = any(r.get(k) not in (None, "", "-") for k in ("rev", "revenue", "revenue_b", "revenue_bn"))
                    has_mgn = any(r.get(k) not in (None, "", "-") for k in ("op_margin", "non_gaap_op_margin_pct", "gaap_op_margin_pct", "gaap_opm_pct", "opm_pct", "gpm_actual_pct", "adj_ebitda_margin_pct"))
                    if not (has_rev and has_mgn):
                        _add(i, bt, f"earnings_track 행[{ri}]({r.get('q') or r.get('quarter') or '?'})에 매출 또는 마진 숫자가 비어 있어요")

        elif bt == "filing_excerpt":
            body_items = b.get("rows") or b.get("excerpts") or b.get("lines") or b.get("items") or []
            has_txt = bool(str(b.get("quote") or b.get("text") or "").strip())
            if not body_items and not has_txt:
                _add(i, bt, "filing_excerpt에 본문 행(rows/excerpts/lines/items)이 0개예요")

        elif bt == "causal_chain":
            nodes = b.get("nodes") or b.get("steps") or []
            if not nodes:
                _add(i, bt, "causal_chain에 단계(nodes/steps)가 0개예요")

        elif bt in ("threshold_gauge", "threshold_gauges"):
            items = b.get("items") or b.get("gauges") or []
            if not items:
                _add(i, bt, f"{bt}에 게이지 항목이 0개예요")
            else:
                for gi, g in enumerate(items):
                    if not isinstance(g, dict):
                        _add(i, bt, f"{bt}[{gi}] 형식이 비어 있어요")
                        continue
                    cur = g.get("current") if g.get("current") is not None else g.get("value")
                    th = g.get("threshold") if g.get("threshold") is not None else g.get("level")
                    if cur is None or th is None:
                        _add(i, bt, f"{bt}[{gi}]({g.get('label') or g.get('target') or '?'})의 current 또는 threshold 값이 null이에요")

        elif bt in ("timeline", "quarter_calendar"):
            items = b.get("items") or b.get("events") or []
            if not items:
                _add(i, bt, f"{bt}에 일정 항목이 0개예요")

        elif bt == "belief_vs_outcome":
            rows = b.get("rows") or []
            if not rows:
                _add(i, bt, "belief_vs_outcome에 분기 행이 0개예요")

        elif bt == "reaction_map":
            pts = b.get("points") or []
            items = b.get("items") or []
            if not pts and not items:
                _add(i, bt, "reaction_map에 점(points/items)이 0개예요")

    return fails


def audit_v24_precheck(q_doc, candidates_wide=None):
    """6-2 감사관(4_auditor.md)용 사전 검수 도우미 — 8장 감사관 반려 시나리오 + 2-3 시장 믿음 진단 정합성 포함:
    1) 유형과 무관한 그림(예: 회복형 ⑤ 해부에 공급망 위치도 supply_map)
    2) '맞힐 수 없는 재료'로 분류했는데 인용 출처/요약이 실적·가이던스 등 다른 이유를 보도함
    3) 독립 해부 검토 누락('베팅과 맞지 않아서' 하나뿐인데 3-10 갈래 무관 조건 통과)
    4) 시장 믿음 진단('시장은 ○○를 차갑게/외면/의심한다')이 반응 판정('이미 반영') 또는 1Y SPY 대비 상위 10%와 충돌
    """
    rejects = []
    blocks = q_doc.get("story_blocks") or []
    dis_types = {str(d.get("ticker") or "").upper(): [str(t) for t in (d.get("types") or [])] for d in (q_doc.get("dissections") or []) if isinstance(d, dict)}

    cur_tk = None
    for bi, b in enumerate(blocks):
        if not isinstance(b, dict):
            continue
        if b.get("type") == "heading":
            cur_tk = str(b.get("dissection_ticker") or "").upper() or None
        tk = str(b.get("dissection_ticker") or cur_tk or "").upper()
        if b.get("type") == "supply_map" and tk in dis_types:
            ts = " ".join(dis_types[tk])
            if "회복" in ts and "병목" not in ts:
                rejects.append({
                    "rule": "AUDITOR_IRRELEVANT_FIGURE",
                    "field": f"story_blocks[{bi}]",
                    "reason": f"회복형 해부({tk})에 주장과 무관한 공급망 위치도(supply_map)가 들어 있어요 — 감사관 반려 대상이에요.",
                })

    # '맞힐 수 없는 재료' 핑계 남용 검사: 출처/보도 내용이 임상·인수·소문이 아니라 실적·가이던스·계약이면 반려
    UNPRED_KW = re.compile(r"임상|FDA|승인|인수|M&A|매각|소문|루머|피인수|합병|소송|판결", re.I)
    FUND_KW = re.compile(r"실적|가이던스|매출|영업이익|수주|계약|어닝|10-Q|10-K|마진", re.I)
    for bi, b in enumerate(blocks):
        if not isinstance(b, dict) or b.get("type") != "missed_table":
            continue
        for ri, r in enumerate(b.get("rows") or []):
            cause = str(r.get("cause") or "")
            if cause.startswith("맞힐 수 없는 재료"):
                ev_txt = f"{r.get('why_up', '')} {r.get('cite', '')} {r.get('source_headline', '')}"
                if FUND_KW.search(ev_txt) and not UNPRED_KW.search(ev_txt):
                    rejects.append({
                        "rule": "AUDITOR_FAKE_UNPREDICTABLE",
                        "field": f"missed_table.rows[{ri}]({r.get('ticker')})",
                        "reason": f"{r.get('ticker')}: '맞힐 수 없는 재료'로 분류했지만 출처는 다른 이유({ev_txt[:80]})를 보도해요 — 감사관 반려 대상이에요.",
                    })

    # 독립 해부 검토 누락 검사
    for item in (q_doc.get("considered_dropped") or []):
        if not isinstance(item, dict):
            continue
        if item.get("dropped_only_for_bet_mismatch") and item.get("passes_path_independent"):
            rejects.append({
                "rule": "AUDITOR_MISSED_INDEPENDENT",
                "field": f"considered_dropped[{item.get('ticker')}]",
                "reason": f"{item.get('ticker')}: 뺀 이유가 '베팅 불일치' 하나뿐인데 갈래 무관 조건을 통과해요 — 독립 해부 검토 누락으로 감사관 반려 대상이에요.",
            })

    # 2-3: 시장 믿음 진단과 반응 판정·상대수익 충돌 검사 (block)
    cw = candidates_wide if isinstance(candidates_wide, dict) else (q_doc.get("candidates_wide") or {})
    wide_cands = [c for c in (cw.get("candidates") or []) if isinstance(c, dict) and c.get("ticker")]
    ex1y_all = sorted([float(c["ex_spy_1y"]) for c in wide_cands if isinstance(c.get("ex_spy_1y"), (int, float))])
    top10_cut = ex1y_all[max(0, int(len(ex1y_all) * 0.9) - 1)] if len(ex1y_all) >= 5 else 50.0
    hot_tickers = {}
    for c in wide_cands:
        tku = str(c["ticker"]).upper()
        v = str(c.get("reaction_verdict") or "").strip()
        ex1 = c.get("ex_spy_1y")
        if v == "이미 반영" or (isinstance(ex1, (int, float)) and ex1 >= top10_cut):
            hot_tickers[tku] = {"verdict": v, "ex_spy_1y": ex1}
    for d in (q_doc.get("dissections") or []):
        if isinstance(d, dict) and d.get("ticker"):
            tku = str(d["ticker"]).upper()
            v = str(d.get("reaction_verdict") or "").strip()
            ex1 = d.get("ex_spy_1y")
            if v == "이미 반영" or (isinstance(ex1, (int, float)) and ex1 >= top10_cut):
                hot_tickers.setdefault(tku, {"verdict": v, "ex_spy_1y": ex1})

    COLD_MARKET_RE = re.compile(r"시장은[^.。!?]{0,40}(?:차갑게|외면|의심|무시|비관|냉담|기피)")
    ALIAS_BY_TK = {"PANW": ("PANW", "팔로알토", "보안주"), "FTNT": ("FTNT", "포티넷", "보안주")}
    if hot_tickers:
        for bi, b in enumerate(blocks):
            if not isinstance(b, dict) or b.get("type") not in ("paragraph", "claim"):
                continue
            txt = str(b.get("text") or "")
            for s in check_report.SENT_SPLIT.split(txt):
                s = s.strip()
                if not s or not COLD_MARKET_RE.search(s):
                    continue
                for tku, info in hot_tickers.items():
                    kws = ALIAS_BY_TK.get(tku, (tku,))
                    if any(kw in s for kw in kws):
                        rejects.append({
                            "rule": "AUDITOR_MARKET_BELIEF_CONTRADICTION",
                            "field": f"story_blocks[{bi}].text",
                            "reason": (
                                f"{tku}(반응 판정={info.get('verdict') or '-'}, 1Y SPY 대비={info.get('ex_spy_1y')}%p)에 대해 "
                                f"'시장이 차갑게/외면/의심한다'고 진단해 가격·반응 자료와 충돌해요(2-3 block) — \"{s[:100]}\""
                            ),
                        })
                        break
    return {"passed": len(rejects) == 0, "rejects": rejects}


def run_quarterly_checks(q_doc, q_facts=None, terms=None, lines_path=LINES_PATH, lines_hash_before=None, bars_map=None, fred_map=None, strict_v23=False, return_meta=False, f2_prose=None, f3_prose=None, candidates_wide=None, d1_doc=None):
    terms = terms or load_json(TERMS_PATH, {})
    expected_lines_sha = (q_facts or {}).get("lines_sha256_before")
    meta = q_doc.get("meta") or {}
    is_v24 = (q_doc.get("schema_version") == "v2.4") or (meta.get("format") == "v2.4")
    is_legacy_v1 = (not strict_v23) and (not is_v24) and (meta.get("revision") == "v1") and bool(meta.get("lock_sha256")) and (meta.get("format") != "v2.3")

    fails = []
    fails.extend(check_q1(q_doc))
    fails.extend(check_q2(q_doc, q_facts, terms))
    fails.extend(check_q3(q_doc, q_facts, terms))
    fails.extend(check_q4(q_doc, terms))
    fails.extend(check_q5(q_doc))
    fails.extend(check_q6(lines_path, expected_lines_sha, quarter=meta.get("quarter"), in_run_hash=lines_hash_before))

    v23_fails = []
    v23_fails.extend(check_q7(q_doc))
    q8_f, q8_w = check_q8(q_doc)
    v23_fails.extend(q8_f)
    v23_fails.extend(check_q9(q_doc))
    v23_fails.extend(check_q10_v24(q_doc) if is_v24 else check_q10(q_doc))
    v23_fails.extend(check_q11_v24(q_doc) if is_v24 else check_q11(q_doc))
    v23_fails.extend(check_q12(q_doc))
    v23_fails.extend(check_q13(q_doc))
    v23_fails.extend(check_q14(q_doc, bars_map=bars_map))

    if is_v24:
        v23_fails.extend(check_q4_visible_tools(q_doc))
        v23_fails.extend(check_q13b(q_doc, d1_doc=d1_doc))
        v23_fails.extend(check_q15(q_doc))
        v23_fails.extend(check_q16(q_doc))
        v23_fails.extend(check_q17(q_doc))
        v23_fails.extend(check_q18(q_doc))
        v23_fails.extend(check_q19(q_doc, f2_prose=f2_prose, f3_prose=f3_prose))
        v23_fails.extend(check_q20(q_doc))
        v23_fails.extend(check_q21(q_doc))
        v23_fails.extend(check_q22(q_doc, candidates_wide=candidates_wide))
        # Q23: 운행 3부터 본 적용 (run2 revision에서는 경고/시험용, 그 외 v2.4 본 보고서 및 심은 오류 시험에서 하드 적용)
        if str((q_doc.get("meta") or {}).get("revision") or "") != "v2-run2":
            v23_fails.extend(check_q23(q_doc, candidates_wide=candidates_wide))
        # Q24 · Q25 (2026-12-14 2-2): E3 조건 관문 (이미 충족/0.5σ 미만 · 반대 금리 갈래 동시 켜짐)
        v23_fails.extend(check_q24(q_doc, q_facts=q_facts, bars_map=bars_map, fred_map=fred_map))
        v23_fails.extend(check_q25(q_doc))
        # Q26 (2026-12-14 화면 수정): 빈 그림 차단 (숫자 비움·표 행 0·시세 0·게이지 null·대체 문구)
        v23_fails.extend(check_q26(q_doc))
        # Q27 (2026-12-14 분기 개정 v2.1 결정 3): 시장 시계열 조건마다 level_reason + reason_kind 필수
        v23_fails.extend(check_q27(q_doc))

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
            "is_v24": is_v24,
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
    scope_lbl = "Q1~Q6 통과 (v1 아카이브)" if extra["is_legacy_v1"] else ("Q1~Q27 모두 통과" if extra.get("is_v24") else "Q1~Q14 모두 통과")
    print(f"QUARTERLY CHECKS PASS ({quarter}): {scope_lbl} | 문체 경고 {len(extra['style_warnings'])}건")


if __name__ == "__main__":
    main()
