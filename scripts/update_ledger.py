"""
Curve Report v2.2 — 활성 시나리오(Active Theses) · 배타성 검수 · 박스 휩쏘 연동 · 매일 채점 자동 갱신기
Step 4(감사관 통과 직후 ~ 웹 번들 빌드 직전)에 실행됩니다.

기능:
  1. data/ledger.json 및 data/ledger_archive.json을 v3 구조(theses[] + claims[] + scorecard + active[])로
     초기화·유지하며, data/legacy/data/ledger.json의 기존 16개 가설을 손실 없이 보존합니다.
  2. 방향 배타 & 매크로 전제 충돌 검사(check_exclusivity):
     - 동일 섹터·자산군(또는 동일 핵심 종목)에 LONG과 SHORT 동시 존재 차단
     - 정면 충돌하는 매크로 전제(예: HIGHER_FOR_LONGER vs DISINFLATION_CUTS) 동시 존재 차단
  3. data/facts.json의 line_hits[](5상태 박스·휩쏘 판독)를 각 시나리오에 자동 연동:
     - WHIPSAW_RECOVERED → 성급히 철회하지 않고 '휩쏘 방어' 상태로 유지
     - INVALIDATED → 변명 없이 즉시 '훼손(철회)' 처리 후 아카이브(archived_theses[])로 영구 보관
  4. 매일 핵심 주장 채점(claims[]) 및 성적표(scorecard), 진행 일수(days_active),
     3단계 가설 스트레스 테스트(Tier A/B/C)를 자동 누적하고 sample_bundle.js에 동기화합니다.
  5. --simulate 옵션으로 배타성 검수 + 5상태 박스/휩쏘 + 시나리오 철회/아카이브 + 채점 누적 +
     Tier A/B/C 전체 시뮬레이션 검증을 임시 폴더에서 수행합니다.
"""
import argparse
import copy
import datetime as dt
import json
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
LEGACY_LEDGER = os.path.join(DATA_DIR, "legacy", "data", "ledger.json")
LEDGER_PATH = os.path.join(DATA_DIR, "ledger.json")
ARCHIVE_PATH = os.path.join(DATA_DIR, "ledger_archive.json")
NEON_PATH = os.path.join(DATA_DIR, "neon_judge.json")
FACTS_PATH = os.path.join(DATA_DIR, "facts.json")
DAILY_DIR = os.path.join(DATA_DIR, "daily")
QUARTERLY_DIR = os.path.join(DATA_DIR, "quarterly")
CHECKS_Q_PATH = os.path.join(DATA_DIR, "checks_quarterly.json")
ACTIVE_PLAYBOOK_PATH = os.path.join(QUARTERLY_DIR, "active_playbook.json")
BUNDLE_PATH = os.path.join(ROOT, "app", "data", "sample_bundle.js")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import claims_grader  # noqa: E402  (2026-12-12 주장 기계 채점)
import quarterly_engine  # noqa: E402  (v2.2 분기 전망 잠금·매일 규칙 엔진)

# 4단계 하드 블록 (2026-12-12): True면 data/checks.json이 통과·기준일 일치·narr 해시 일치가 아닐 때
# 장부·보관본·번들을 하나도 쓰지 않고 끝내요. 사용자 승인 전에는 False(경고만).
CHECKS_HARD_BLOCK = False
CHECKS_PATH = os.path.join(DATA_DIR, "checks.json")


def checks_gate(facts_doc: dict, override_reason: str = None):
    """data/checks.json 문지기. 돌려주는 값: (발행해도 되는지, 사유 문자열)."""
    import hashlib
    md = (facts_doc or {}).get("market_date")
    narr_path = os.path.join(DATA_DIR, "narr.json")
    chk = load_json(CHECKS_PATH, None)
    problems = []
    if not chk:
        problems.append("data/checks.json이 없어요(check_report.py를 건너뜀)")
    else:
        if not chk.get("passed"):
            problems.append(f"검사 불합격 {len(chk.get('failures') or [])}건")
        if chk.get("market_date") != md:
            problems.append(f"검사 기준일 {chk.get('market_date')} ≠ facts 기준일 {md}")
        if os.path.exists(narr_path):
            canon = json.dumps(load_json(narr_path, {}), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            h = hashlib.sha256(canon.encode("utf-8")).hexdigest()
            if chk.get("narr_sha256") != h:
                problems.append("검사한 뒤 narr.json이 바뀌었어요(해시 불일치)")
    if not problems:
        return True, "검사 통과"
    why = " · ".join(problems)
    if override_reason:
        return True, f"검사 무시 발행(사용자 지시: {override_reason}) — {why}"
    if CHECKS_HARD_BLOCK:
        fail_path = os.path.join(DATA_DIR, f"check_fail_{md}.json")
        save_json(fail_path, {"market_date": md, "why": why, "checks": chk})
        return False, why
    return True, f"[경고만 · 하드 블록 꺼짐] {why}"
MAX_BUNDLED_DAILY = 30

ACTIVE_TARGET_MIN = 8
ACTIVE_TARGET_MAX = 12

# 정면 충돌하는 매크로 전제 그룹 (왼쪽 그룹과 오른쪽 그룹이 활성 시나리오에 공존하면 REJECT)
HAWKISH_STANCES = {"HIGHER_FOR_LONGER", "REFLATION", "HAWKISH_TIGHTENING", "INFLATION_REACCEL"}
DOVISH_STANCES = {"DISINFLATION_CUTS", "RECESSION_EASING", "DOVISH_PIVOT", "RATE_PLUNGE"}


def clean_legacy_tags(text: str) -> str:
    if not text:
        return ""
    s = re.sub(r"\[\[[^\]]+\]\]", "", text)
    s = re.sub(r"\{([A-Za-z0-9._-]+)\}", r"\1", s)
    return re.sub(r"\s{2,}", " ", s).strip()


def load_json(path: str, default=None):
    if not os.path.exists(path):
        return copy.deepcopy(default)
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: str, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def default_active_theses(asof: str):
    """현재 실데이터(12/2~12/3) 기준 초기 활성 시나리오 3개 (MAIN 1 + SUB 2, 방향 배타 통과)."""
    return [
        {
            "id": "TH_MAIN_CYBER",
            "role": "MAIN",
            "title": "고금리·수출 규제 속 실적 확인형 순수 사이버보안 우위",
            "direction": "LONG",
            "target_scope": "순수 사이버보안",
            "allowed_industries": ["cybersecurity", "security", "network security", "endpoint", "identity", "사이버보안", "보안"],
            "macro_stance": "HIGHER_FOR_LONGER",
            "premise": "매크로(미 2년물 4.86%·실질금리 주도 상승)와 신용 내러티브(AI 데이터센터 채권 가산금리 +118bp), 그리고 정치/정책 이해관계(대중 반도체 수출 규제 및 상원 청문회 압박)가 맞물려 하드웨어 변동성이 커진 사이, 필수 보안 예산 집행이 확인된 순수 사이버보안으로 자금이 이동해요.",
            "target_stocks": [
                {"ticker": "PANW", "reason": "매출·연간 가이던스 동반 상향, AI 도입 확산에 따른 필수 보안 예산 방어"},
                {"ticker": "FTNT", "reason": "완만한 마진 개선과 상대적 저이격 추세 유지"},
                {"ticker": "CRWD", "reason": "엔드포인트 보안 매출 성장 및 거래대금 최상위 주도"},
            ],
            "invalidation_rule": "PANW 사용자 지지 박스 하단을 2거래일 연속 종가 이탈하거나 차기 실적 이익 추정치가 하향 전환되면 즉시 철회해요.",
            "linked_chart_ids": [],
            "status": "유지",
            "started_at": "2026-11-27",
            "asof": asof,
            "days_active": 6,
            "box_state": "IN_BOX",
            "box_history": [],
            "history": [
                {"date": "2026-11-27", "status": "유지", "note": "AI 빚 사슬 경계 속 'AI로 버는 쪽·보안' 대표 시나리오 개시"},
                {"date": "2026-12-02", "status": "유지", "note": "반도체 -2.5% 하락에도 ABNB 보합·보안주 추세 생존 확인 (단, 소문 과열 [경보] 병기)"},
            ],
        },
        {
            "id": "TH_SUB_POWER",
            "role": "SUB",
            "title": "미국 하원 인허가 개혁법 통과에 따른 전력망 시공 재평가 관찰",
            "direction": "LONG",
            "target_scope": "전력망 시공·전기 인력",
            "allowed_industries": ["engineering", "construction", "electrical", "grid", "power", "infrastructure", "전력망", "시공", "전기"],
            "macro_stance": "HIGHER_FOR_LONGER",
            "premise": "정치/정책 이해관계(하원 송전선 인허가 개혁법 249-176 통과·소송 기한 6년→150일 단축)가 고금리 환경에서도 전력망 투자 가시성을 열어주어, 200일선 회복 뒤 사흘째 안착을 시험해요.",
            "target_stocks": [
                {"ticker": "PWR", "reason": "북미 송전선·데이터센터 전기 인프라 시공 1등, 인허가 개혁법 직접 수혜"},
                {"ticker": "STRL", "reason": "데이터센터 부지·전기 인프라 시공 동반 강세"},
            ],
            "invalidation_rule": "PWR가 200일선 논리 철회선 아래로 2거래일 연속 종가 이탈하거나 법안 시행 지연이 공시되면 즉시 철회해요.",
            "linked_chart_ids": [],
            "status": "유지",
            "started_at": "2026-12-01",
            "asof": asof,
            "days_active": 2,
            "box_state": "IN_BOX",
            "box_history": [],
            "history": [
                {"date": "2026-12-01", "status": "유지", "note": "인허가 개혁법 통과 확인으로 기존 하루짜리 반등 판단을 고치고 SUB 시나리오 편입"},
                {"date": "2026-12-02", "status": "유지", "note": "PWR +4.2% 이틀 연속 상승으로 200일선 +6.5% 안착 시험 중"},
            ],
        },
        {
            "id": "TH_SUB_SEMI_WAIT",
            "role": "WATCH_AXIS",
            "title": "반도체(SMH) $480 저항선 아래 변동성 소화 및 수출 규제 경계",
            "direction": "NEUTRAL",
            "target_scope": "반도체 하드웨어(SMH)",
            "allowed_industries": ["semiconductor", "semiconductors", "memory", "foundry", "chip", "반도체", "메모리"],
            "macro_stance": "HIGHER_FOR_LONGER",
            "premise": "한국 11월 반도체 수출 629.8억 달러 사상 최대에도, 정치/정책 이해관계(11/19 수출 규정·12/3 엔비디아 상원 청문회)와 최상위 GPU 임대료 하락 보도가 반등 고점 $480 돌파를 막고 있어요.",
            "target_stocks": [
                {"ticker": "SMH", "reason": "반등 저항 $480 돌파 여부가 반도체 재진입 판단 기준선"},
            ],
            "invalidation_rule": "SMH가 $480 돌파 목표선을 거래량 동반 종가로 돌파 안착하면 대기 시나리오를 종료하고 상승 추세로 전환해요.",
            "linked_chart_ids": [],
            "status": "유지",
            "started_at": "2026-11-27",
            "asof": asof,
            "days_active": 6,
            "box_state": None,
            "box_history": [],
            "history": [
                {"date": "2026-11-27", "status": "유지", "note": "SMH 반등 고점 $480 아래 매물 소화 확인까지 관망 개시"},
                {"date": "2026-12-02", "status": "유지", "note": "SMH -2.5%(455.42) 마감, $480 저항 아래 약세 유지"},
            ],
        },
    ]


def default_daily_claims():
    """어제·최근 핵심 주장의 채점 이력."""
    return [
        {
            "id": "CL_20261202_01",
            "thesis_id": "TH_SUB_SEMI_WAIT",
            "made_at": "2026-12-01",
            "claim": "반도체 ETF(SMH)는 반등 고점 $480 저항선 아래에서 재차 밀린다",
            "grade": "적중",
            "grade_date": "2026-12-02",
            "evidence": "12/2 종가 $455.42(-2.5%) 마감으로 $480 저항 판단이 들어맞았어요.",
        },
        {
            "id": "CL_20261202_02",
            "thesis_id": "TH_MAIN_CYBER",
            "made_at": "2026-12-01",
            "claim": "반도체 투매가 나와도 실적 보안·플랫폼주(PANW·ABNB)는 지지 구간을 방어한다",
            "grade": "휩쏘 방어",
            "grade_date": "2026-12-02",
            "evidence": "장중 흔들림에도 ABNB 보합권(-0.1%) 마감·보안주 추세 방어로 기존 시나리오를 지켰어요.",
        },
        {
            "id": "CL_20261202_03",
            "thesis_id": "TH_SUB_POWER",
            "made_at": "2026-12-01",
            "claim": "PWR 반등은 재료 없는 하루짜리 기술적 반등에 그친다",
            "grade": "틀림·철회",
            "grade_date": "2026-12-02",
            "evidence": "하원 인허가 개혁법 통과(249-176) 및 이틀 연속 상승으로 200일선 회복 → 기존 판단을 정직하게 철회했어요.",
        },
        {
            "id": "CL_20261202_04",
            "thesis_id": "TH_MAIN_CYBER",
            "made_at": "2026-12-02",
            "claim": "PANW는 12/4 고용보고서까지 사용자 지지 박스 하단을 종가로 지켜낸다",
            "grade": "진행 중",
            "grade_date": None,
            "evidence": "내일 엔비디아 상원 청문회 및 12/4 고용보고서 반응으로 자동 채점해요.",
        },
    ]


KNOWN_INDUSTRY_META = {
    "PANW": "Technology / Cybersecurity · Network Security",
    "FTNT": "Technology / Cybersecurity · Network Security",
    "CRWD": "Technology / Cybersecurity · Endpoint Security",
    "OKTA": "Technology / Cybersecurity · Identity Security",
    "ABNB": "Consumer Cyclical / Travel Platform · Online Lodging & Hospitality",
    "U": "Technology / Real-Time 3D Engine & AdTech Gaming Platform",
    "APP": "Technology / Mobile Advertising & AdTech Software Platform",
    "PLTR": "Technology / Enterprise AI Software Platform",
    "RCL": "Consumer Cyclical / Leisure Travel & Cruise Hospitality",
    "PWR": "Industrials / Engineering & Construction · North America Grid Power Infrastructure",
    "EME": "Industrials / Engineering & Construction · Electrical Contracting",
    "GEV": "Industrials / Power Generation & Grid Equipment",
    "ETN": "Industrials / Electrical Equipment & Power Management",
    "CRWV": "Technology / Neocloud · AI Data Center Cloud Infrastructure",
    "ORCL": "Technology / Database & Cloud Data Center Infrastructure Software",
    "SMH": "ETF / Semiconductors Hardware",
    "NVDA": "Technology / Semiconductors · AI GPU",
    "AVGO": "Technology / Semiconductors · Custom ASIC & Networking",
    "AMD": "Technology / Semiconductors · CPU & GPU",
    "MU": "Technology / Semiconductors · Memory & HBM",
    "TXN": "Technology / Semiconductors · Analog",
    "MPWR": "Technology / Semiconductors · Analog Power Management",
    "ANT": "Technology / Frontier AI Model Lab · Software",
    "SPCX": "Industrials / Aerospace & Satellite Launch",
    "IGV": "ETF / Enterprise Software",
    "DHI": "Consumer Cyclical / Homebuilding & Construction",
    "ICLR": "Healthcare / Clinical Research Organization (CRO)",
    "STRL": "Industrials / Engineering & Construction · Data Center Civil Infrastructure",
}


def check_exclusivity(theses: list) -> dict:
    """
    복수 시나리오 방향 배타 & 매크로 전제 충돌 & 관망 축 분리 검사기 (감사관 12·18번 규칙의 코드 강제판).
    - 금지 1: 동일 target_scope(또는 동일 대표 종목)에 LONG과 SHORT 동시 주장
    - 금지 2: 정면 충돌하는 macro_stance(매파 고금리 vs 비둘기 금리급락) 동시 전제
    - 규칙 3: MAIN 최대 1개(방향성), SUB 최대 3개(방향성 LONG/SHORT 전용), NEUTRAL 관망 묶음은 WATCH_AXIS로 분리
    """
    active_t = [t for t in (theses or []) if t.get("status") not in ("훼손(철회)", "적중(완료)", "폐기")]
    conflicts = []

    mains = [t["id"] for t in active_t if t.get("role") == "MAIN"]
    subs = [t["id"] for t in active_t if t.get("role") == "SUB"]
    watch_axes = [t["id"] for t in active_t if t.get("role") == "WATCH_AXIS"]
    neutral_in_sub = [
        t["id"] for t in active_t
        if t.get("role") == "SUB" and str(t.get("direction", "")).upper() == "NEUTRAL"
    ]
    if len(mains) > 1:
        conflicts.append({"code": "MULTIPLE_MAIN", "message": f"대표 시나리오(MAIN)가 2개 이상입니다: {mains}"})
    if len(subs) > 3:
        conflicts.append({"code": "TOO_MANY_SUB", "message": f"방향성 추가 시나리오(SUB)가 3개를 초과했습니다({len(subs)}개): {subs}"})
    if neutral_in_sub:
        conflicts.append({
            "code": "NEUTRAL_IN_SUB_SLOT",
            "ids": neutral_in_sub,
            "message": f"직접 방향성 없는 관망 묶음({neutral_in_sub})이 SUB 슬롯을 점유하고 있어요. role: 'WATCH_AXIS'로 분리해야 해요.",
        })

    # 1) 동일 섹터·자산군 LONG vs SHORT 충돌 검사
    for i in range(len(active_t)):
        for j in range(i + 1, len(active_t)):
            a, b = active_t[i], active_t[j]
            da, db = str(a.get("direction", "")).upper(), str(b.get("direction", "")).upper()
            if {da, db} != {"LONG", "SHORT"}:
                continue
            sa = re.sub(r"\s+", "", str(a.get("target_scope", "")).lower())
            sb = re.sub(r"\s+", "", str(b.get("target_scope", "")).lower())
            scope_same = bool(sa and sb and (sa == sb or sa in sb or sb in sa))

            tks_a = {str(x.get("ticker", "")).upper() for x in (a.get("target_stocks") or []) if x.get("ticker")}
            tks_b = {str(x.get("ticker", "")).upper() for x in (b.get("target_stocks") or []) if x.get("ticker")}
            overlap_tks = sorted(tks_a & tks_b)

            if scope_same or overlap_tks:
                conflicts.append({
                    "code": "SAME_SCOPE_CONFLICT",
                    "ids": [a["id"], b["id"]],
                    "message": f"동일 대상({a.get('target_scope')} / 종목 {overlap_tks or '동일 섹터'})에 LONG({a['id'] if da=='LONG' else b['id']})과 SHORT({b['id'] if db=='SHORT' else a['id']})를 동시에 주장할 수 없어요.",
                })

    # 2) 매크로 전제(macro_stance) 정면 충돌 검사
    hawk_ids = [t["id"] for t in active_t if str(t.get("macro_stance", "")).upper() in HAWKISH_STANCES]
    dove_ids = [t["id"] for t in active_t if str(t.get("macro_stance", "")).upper() in DOVISH_STANCES]
    if hawk_ids and dove_ids:
        conflicts.append({
            "code": "MACRO_STANCE_CONFLICT",
            "ids": hawk_ids + dove_ids,
            "message": f"매크로 전제가 정면 충돌해요: 고금리·인플레 전제({hawk_ids}) vs 디스인플레·금리급락 전제({dove_ids}). 충돌 시나리오 중 하나를 철회해야 해요.",
        })

    return {
        "passed": len(conflicts) == 0,
        "active_main": len(mains),
        "active_sub": len(subs),
        "active_watch_axis": len(watch_axes),
        "conflicts": conflicts,
    }


def check_scope_consistency(theses: list, stock_role_judgments: list = None, facts_doc: dict = None) -> dict:
    """
    시나리오별 허용 업종(allowed_industries)과 연결 종목의 실제 업종(sector/industry) 불일치 자동 검수기.
    - 억지 라벨링(Scope Mismatch) 탐지 시 경고를 반환(감사관 18번 REJECT 연동).
    - 비교 온도계(role_verdict == 'THERMOMETER')는 보조 비교 지표이므로 핵심 편입 검증(target_stocks / ACTIONABLE / WATCH_ONLY)에서 제외.
    """
    meta_by_sym = dict(KNOWN_INDUSTRY_META)

    # facts_doc(track_d_candidates / tv_scanner / funnel_candidates)에서 실시간 업종 보강
    for src_key in ("track_d_candidates", "tv_scanner", "funnel_candidates"):
        for row in ((facts_doc or {}).get(src_key) or []):
            if isinstance(row, dict) and row.get("ticker"):
                sym = str(row["ticker"]).upper()
                sec = str(row.get("sector") or "").strip()
                ind = str(row.get("industry") or "").strip()
                if sec or ind:
                    combined = f"{sec} / {ind}".strip(" /")
                    meta_by_sym[sym] = f"{meta_by_sym.get(sym, '')} | {combined}".strip(" |")

    # stock_role_judgments에 기록된 industry/sector도 반영
    for j in (stock_role_judgments or []):
        if isinstance(j, dict) and j.get("symbol"):
            sym = str(j["symbol"]).upper()
            if j.get("industry") or j.get("sector"):
                extra = f"{j.get('sector', '')} / {j.get('industry', '')}".strip(" /")
                meta_by_sym[sym] = f"{meta_by_sym.get(sym, '')} | {extra}".strip(" |")

    active_t = [t for t in (theses or []) if t.get("status") not in ("훼손(철회)", "적중(완료)", "폐기")]
    t_by_id = {t["id"]: t for t in active_t if t.get("id")}

    mismatches = []
    checked = 0
    seen_pairs = set()

    def _inspect(th: dict, sym: str, source_tag: str):
        nonlocal checked
        allowed = [str(k).strip().lower() for k in (th.get("allowed_industries") or []) if str(k).strip()]
        if not allowed:
            return
        pair = (th["id"], sym)
        if pair in seen_pairs:
            return
        seen_pairs.add(pair)
        meta_str = meta_by_sym.get(sym, "")
        if not meta_str:
            return
        checked += 1
        meta_low = meta_str.lower()
        if not any(kw in meta_low for kw in allowed):
            mismatches.append({
                "code": "SCOPE_MISMATCH",
                "thesis_id": th["id"],
                "target_scope": th.get("target_scope", ""),
                "symbol": sym,
                "source": source_tag,
                "stock_industry": meta_str,
                "allowed_industries": th.get("allowed_industries", []),
                "message": (
                    f"[억지 라벨링 경고] {sym}({meta_str})은(는) {th['id']}({th.get('target_scope')})의 "
                    f"허용 업종({', '.join(th.get('allowed_industries', [])[:4])})과 불일치해요. "
                    f"별도 SUB 시나리오로 분리하거나 linked_thesis_id: null로 전환하세요."
                ),
            })

    # 1) 시나리오 target_stocks 검증
    for th in active_t:
        for st in (th.get("target_stocks") or []):
            sym = str(st.get("ticker", "")).upper() if isinstance(st, dict) else str(st).upper()
            if sym:
                _inspect(th, sym, "target_stocks")

    # 2) stock_role_judgments 연결 검증 (비교용 THERMOMETER 및 PRUNE 제외)
    for j in (stock_role_judgments or []):
        verdict = str(j.get("role_verdict", "")).upper()
        tid = j.get("linked_thesis_id")
        sym = str(j.get("symbol", "")).upper()
        if not sym or not tid or tid not in t_by_id:
            continue
        if verdict in ("LONG_ACTIONABLE", "SHORT_ACTIONABLE", "WATCH_ONLY"):
            _inspect(t_by_id[tid], sym, f"role_judgment:{verdict}")

    return {"passed": len(mismatches) == 0, "checked_links": checked, "mismatches": mismatches}


def compute_days_active(started_at: str, asof: str) -> int:
    try:
        d1 = dt.date.fromisoformat(started_at[:10])
        d2 = dt.date.fromisoformat(asof[:10])
        return max(1, (d2 - d1).days + 1)
    except Exception:
        return 1


def compute_scorecard(claims: list) -> dict:
    """성적 계산은 claims_grader.compute_scorecard 하나로만 해요 (2026-12-12)."""
    return claims_grader.compute_scorecard(claims)


def upsert_history(history: list, entry: dict):
    target_date = entry.get("date")
    for idx in range(len(history) - 1, -1, -1):
        if history[idx].get("date") == target_date:
            history[idx] = entry
            return
    history.append(entry)


def bootstrap_from_legacy(ledger_path: str, archive_path: str, legacy_path: str):
    """기존 data/legacy/data/ledger.json의 16개 가설 + v3 활성 시나리오/채점을 손실 없이 초기화·업그레이드."""
    legacy = load_json(legacy_path, {})
    claims = legacy.get("claims", [])
    updated = legacy.get("updated") or dt.date.today().isoformat()

    created_new = not (os.path.exists(ledger_path) and os.path.exists(archive_path))
    ledger_doc = load_json(ledger_path, {}) if os.path.exists(ledger_path) else {}
    archive_doc = load_json(archive_path, {}) if os.path.exists(archive_path) else {}

    if not ledger_doc.get("active") and claims:
        active = []
        archived = []
        state_map = {"강화": "강화", "유지": "유지", "약화": "약화", "깨짐": "훼손(철회)", "폐기": "훼손(철회)"}
        legacy_replace_map = {"ANALOG": "ANALOG_WAIT", "AWAITS": "EARNERS", "ANALOG_HOLD": "ANALOG_WAIT"}

        for c in claims:
            cid = str(c.get("id", "")).upper()
            raw_status = c.get("status", "유지")
            mapped_status = state_map.get(raw_status, "유지")
            hist_entries = []
            for h in c.get("hist", []) or []:
                if isinstance(h, list) and len(h) >= 3:
                    hist_entries.append({
                        "date": str(h[0]),
                        "status": state_map.get(str(h[1]), str(h[1])),
                        "tier": "legacy",
                        "note": clean_legacy_tags(str(h[2])),
                    })
                elif isinstance(h, dict):
                    hist_entries.append(h)

            base = {
                "id": cid, "layer": c.get("layer", ""), "title": clean_legacy_tags(c.get("title", "")),
                "statement": clean_legacy_tags(c.get("statement", "")), "kill": clean_legacy_tags(c.get("kill", "")),
                "status": mapped_status, "since": c.get("since") or updated, "asof": c.get("asof") or updated,
                "note": clean_legacy_tags(c.get("note") or c.get("statement") or ""), "alert": False,
                "last_stress_test": None, "history": hist_entries,
            }
            if raw_status in ("깨짐", "폐기") or mapped_status == "훼손(철회)":
                archived_entry = dict(base)
                archived_entry["archived_at"] = c.get("asof") or c.get("since") or updated
                archived_entry["why_broken"] = clean_legacy_tags(c.get("note") or "가격·데이터 기준선 이탈로 폐기")
                archived_entry["replaced_by"] = legacy_replace_map.get(cid)
                archived.append(archived_entry)
            else:
                active.append(base)
        ledger_doc["active"] = active
        if not archive_doc.get("archived"):
            archive_doc["archived"] = archived

    # v3 필드 보장 (기존 active/archived 손실 없이 theses[] + claims[] 추가)
    ledger_doc["version"] = 3
    ledger_doc.setdefault("updated", updated)
    ledger_doc.setdefault("target_range", [ACTIVE_TARGET_MIN, ACTIVE_TARGET_MAX])
    if not ledger_doc.get("theses"):
        ledger_doc["theses"] = default_active_theses(updated)
    if not ledger_doc.get("claims"):
        ledger_doc["claims"] = default_daily_claims()

    archive_doc["version"] = 3
    archive_doc.setdefault("updated", updated)
    archive_doc.setdefault("archived", [])
    archive_doc.setdefault("archived_theses", [])

    save_json(ledger_path, ledger_doc)
    save_json(archive_path, archive_doc)
    return created_new


def sync_theses_with_boxes_and_judge(ledger_doc: dict, archive_doc: dict, neon_doc: dict, facts_doc: dict):
    """
    1. facts.json의 line_hits(5상태 박스/휩쏘 판독)를 활성 시나리오에 자동 반영
    2. neon_judge.json의 thesis_updates[] 및 daily_claim_grading[] 반영
    3. 철회(INVALIDATED / 훼손(철회)) 및 목표 달성(적중(완료)) 시나리오를 archived_theses[]로 자동 이관
    4. 배타성 검사(exclusivity_check) 및 성적표(scorecard) 자동 갱신
    """
    asof = neon_doc.get("asof") or facts_doc.get("market_date") or ledger_doc.get("updated") or dt.date.today().isoformat()
    theses = ledger_doc.setdefault("theses", [])
    archived_theses = archive_doc.setdefault("archived_theses", [])
    claims = ledger_doc.setdefault("claims", [])
    line_hits = (facts_doc or {}).get("line_hits") or []

    hit_by_id = {h["line_id"]: h for h in line_hits if h.get("line_id")}
    hits_by_thesis = {}
    for h in line_hits:
        tid = h.get("thesis_id")
        if tid:
            hits_by_thesis.setdefault(tid, []).append(h)

    auto_pivots = []

    # A. neon_judge.json의 thesis_updates 적용 (신규 추가 · 상태 갱신 · 철회)
    for upd in (neon_doc.get("thesis_updates") or []):
        action = str(upd.get("action", "update")).lower()
        tid = upd.get("id")
        if action == "add" and tid:
            if not any(t["id"] == tid for t in theses):
                new_t = copy.deepcopy(upd)
                new_t.pop("action", None)
                new_t.setdefault("started_at", asof)
                new_t.setdefault("asof", asof)
                new_t.setdefault("status", "유지")
                new_t.setdefault("box_history", [])
                new_t.setdefault("history", [{"date": asof, "status": new_t["status"], "note": new_t.get("premise", "")}])
                theses.append(new_t)
        elif tid:
            target = next((t for t in theses if t["id"] == tid), None)
            if target:
                for k in ("title", "role", "direction", "target_scope", "allowed_industries", "macro_stance", "premise", "target_stocks", "invalidation_rule", "linked_chart_ids", "status"):
                    if k in upd and upd[k] is not None:
                        target[k] = upd[k]
                if upd.get("why_broken"):
                    target["why_broken"] = upd["why_broken"]
                if upd.get("note"):
                    upsert_history(target.setdefault("history", []), {"date": asof, "status": target.get("status", "유지"), "note": upd["note"]})

    # B. 각 활성 시나리오에 연결된 차트 박스 5상태 연동 + 진행 일수 계산 + 자동 철회/아카이브
    remaining = []
    for th in theses:
        th["asof"] = asof
        th["days_active"] = compute_days_active(th.get("started_at", asof), asof)

        linked_ids = list(th.get("linked_chart_ids") or [])
        linked_hits = []
        seen = set()
        for lid in linked_ids:
            if lid in hit_by_id and lid not in seen:
                linked_hits.append(hit_by_id[lid]); seen.add(lid)
        for h in hits_by_thesis.get(th["id"], []):
            if h["line_id"] not in seen:
                linked_hits.append(h); seen.add(h["line_id"])
                if h["line_id"] not in linked_ids:
                    linked_ids.append(h["line_id"])
        th["linked_chart_ids"] = linked_ids

        # 우선순위: INVALIDATED > BREACH_DAY1 > WHIPSAW_RECOVERED > BREAKOUT_UP > IN_BOX
        prio = {"INVALIDATED": 5, "BREACH_DAY1": 4, "WHIPSAW_RECOVERED": 3, "BREAKOUT_UP": 2, "IN_BOX": 1}
        best_hit = None
        for h in linked_hits:
            bs = h.get("box_state")
            if bs and (best_hit is None or prio.get(bs, 0) > prio.get(best_hit.get("box_state"), 0)):
                best_hit = h

        if best_hit:
            bs = best_hit["box_state"]
            th["box_state"] = bs
            th["box_summary"] = best_hit.get("status") or best_hit.get("box_state_label")
            upsert_history(th.setdefault("box_history", []), {
                "date": asof,
                "line_id": best_hit["line_id"],
                "ticker": best_hit["ticker"],
                "box_state": bs,
                "summary": th["box_summary"],
            })
            # 휩쏘 방어 → 성급히 접지 않고 '휩쏘 방어' 기록
            if bs == "WHIPSAW_RECOVERED" and th.get("status") not in ("훼손(철회)", "적중(완료)"):
                th["status"] = "휩쏘 방어"
                upsert_history(th.setdefault("history", []), {
                    "date": asof, "status": "휩쏘 방어",
                    "note": f"[{best_hit['ticker']} 휩쏘 방어] {th['box_summary']} — 기존 시나리오를 유지해요.",
                })
            elif bs == "BREAKOUT_UP":
                # 2026-12-12: 차트 돌파만으로 '강화'로 올리지 않아요 (헌법 제3조 — 강화는 새 1차 사실이 있을 때만, 판정관이 정함)
                pass
            elif bs == "BREACH_DAY1" and th.get("status") in ("유지", "강화"):
                th["status"] = "약화"
            elif bs == "INVALIDATED":
                th["status"] = "훼손(철회)"
                th["why_broken"] = th.get("why_broken") or f"연결된 사용자 차트 기준선({best_hit['ticker']} · {best_hit.get('role')}) 이탈 확정({th['box_summary']})"
                upsert_history(th.setdefault("history", []), {
                    "date": asof, "status": "훼손(철회)",
                    "note": f"[차트 기준 이탈 확정 → 즉시 철회] {th['why_broken']}",
                })

        if th.get("status") in ("훼손(철회)", "적중(완료)"):
            arc_item = copy.deepcopy(th)
            arc_item["archived_at"] = asof
            arc_item["why_broken"] = arc_item.get("why_broken") or ("목표 달성 완료" if th.get("status") == "적중(완료)" else "전제 훼손으로 철회")
            dup_i = next((i for i, a in enumerate(archived_theses) if a.get("id") == arc_item["id"] and a.get("archived_at") == asof), None)
            if dup_i is not None:
                archived_theses[dup_i] = arc_item
            else:
                archived_theses.insert(0, arc_item)
            if th.get("status") == "훼손(철회)":
                auto_pivots.append({
                    "date": asof,
                    "archived_id": th["id"],
                    "archived_title": th.get("title", th["id"]),
                    "why_broken": arc_item["why_broken"],
                    "new_id": None,
                    "new_title": "",
                    "new_statement": "",
                })
        else:
            remaining.append(th)

    ledger_doc["theses"] = remaining

    # C. 핵심 주장 (2026-12-12): 판정관이 낸 새 주장은 숫자 칸을 검사해 받고, 채점은 Python이 종가로만 해요.
    #    판정관의 적중/틀림 판정은 숫자로 못 재는 옛 주장(manual)에만 쓰고, 나머지는 judge_note 메모로만 남겨요.
    market_date = (facts_doc or {}).get("market_date") or (facts_doc or {}).get("market_asof") or asof
    price_map = claims_grader.load_price_map(BUNDLE_PATH, facts_doc)
    lines_now = load_json(os.path.join(DATA_DIR, "lines.json"), {"lines": []})
    claim_report = claims_grader.ingest_and_grade(
        claims, neon_doc.get("daily_claim_grading") or [], price_map, market_date, lines_now, made_default=market_date)
    if claim_report["rejected"]:
        ledger_doc["rejected_claims"] = (claim_report["rejected"] + (ledger_doc.get("rejected_claims") or []))[:20]
    ledger_doc["claim_easy_check"] = {
        "asof": market_date, "threshold_z": claims_grader.EASY_Z, "reject_enabled": claims_grader.REJECT_EASY,
        "rows": claim_report["easy_table"],
    }
    # 3-4 전제 감시 (2026-12-12): 금리 고점 갈래가 '좋은/나쁜 고점'이거나 연준 신호가 '돌아섬'이면
    #     HIGHER_FOR_LONGER 시나리오 전부에 premise_check를 Python이 달아요. 글쓴이는 그날 ①장에서 다뤄요. (방향 배타 규칙은 그대로)
    rp = (((facts_doc or {}).get("macro") or {}).get("ratepeak")) or {}
    for th in ledger_doc.get("theses", []):
        if th.get("macro_stance") == "HIGHER_FOR_LONGER":
            th["premise_check"] = bool(rp.get("premise_alert"))
            th["premise_check_reason"] = (f"금리 고점 갈래 '{rp.get('branch')}'" + (" · 연준 신호 돌아섬" if rp.get("fed_turn") else "")) if rp.get("premise_alert") else ""
            th["premise_check_asof"] = market_date
    ledger_doc["claim_intake_log"] = {k: claim_report[k] for k in ("accepted", "rejected", "closed_dupes", "migrated")}
    ledger_doc["claim_intake_log"]["asof"] = market_date

    ledger_doc["scorecard"] = compute_scorecard(claims)

    # D. 동적 종목 역할 판정(stock_role_judgments) 갱신 및 직전 대비 역할 변화(role_changes) 누적
    new_judgments = neon_doc.get("stock_role_judgments")
    if isinstance(new_judgments, list) and new_judgments:
        prev_by_sym = {
            str(x.get("symbol", "")).upper(): x
            for x in (ledger_doc.get("stock_role_judgments") or [])
            if x.get("symbol")
        }
        role_changes = list(ledger_doc.get("role_changes") or [])
        merged_map = dict(prev_by_sym)
        for item in new_judgments:
            sym = str(item.get("symbol", "")).upper()
            if not sym:
                continue
            old = prev_by_sym.get(sym)
            new_role = item.get("role_verdict")
            if old and old.get("role_verdict") and new_role and old.get("role_verdict") != new_role:
                chg_entry = {
                    "date": asof,
                    "symbol": sym,
                    "from_role": old.get("role_verdict"),
                    "to_role": new_role,
                    "reason": item.get("role_reason", ""),
                }
                role_changes = [
                    rc for rc in role_changes
                    if not (rc.get("date") == asof and rc.get("symbol") == sym)
                ]
                role_changes.insert(0, chg_entry)
            merged_map[sym] = {**item, "symbol": sym, "asof": asof}
        ledger_doc["stock_role_judgments"] = list(merged_map.values())
        ledger_doc["role_changes"] = role_changes[:40]
    else:
        ledger_doc.setdefault("stock_role_judgments", [])
        ledger_doc.setdefault("role_changes", [])

    ex = check_exclusivity(ledger_doc["theses"])
    # 동일 종목 또는 동일 시나리오 축의 LONG_ACTIONABLE vs SHORT_ACTIONABLE 충돌 추가 검사
    rjs = ledger_doc.get("stock_role_judgments") or []
    long_syms = {x["symbol"] for x in rjs if x.get("role_verdict") == "LONG_ACTIONABLE"}
    short_syms = {x["symbol"] for x in rjs if x.get("role_verdict") == "SHORT_ACTIONABLE"}
    dup_dir = sorted(long_syms & short_syms)
    if dup_dir:
        ex["conflicts"].append({
            "code": "ROLE_DIRECTION_CONFLICT",
            "ids": dup_dir,
            "message": f"동일 종목({dup_dir})에 LONG_ACTIONABLE과 SHORT_ACTIONABLE을 동시에 지정할 수 없어요.",
        })
        ex["passed"] = False
    ledger_doc["exclusivity_check"] = ex
    ledger_doc["scope_check"] = check_scope_consistency(ledger_doc["theses"], ledger_doc.get("stock_role_judgments"), facts_doc)
    return auto_pivots


def apply_stress_tests(ledger_doc: dict, archive_doc: dict, neon_doc: dict, facts_doc: dict = None):
    """
    1) 활성 시나리오(theses[]) 박스 연동·채점·배타성 검사 실행
    2) 기존 가설(active[])에 대한 3단계 스트레스 테스트(Tier A/B/C) 실행
    """
    asof = neon_doc.get("asof") or dt.date.today().isoformat()
    tests = neon_doc.get("ledger_stress_test") or []
    active = ledger_doc.setdefault("active", [])
    archived = archive_doc.setdefault("archived", [])

    thesis_pivots = sync_theses_with_boxes_and_judge(ledger_doc, archive_doc, neon_doc, facts_doc or {})
    stats = {
        "tier_a": 0, "tier_b": 0, "tier_c": 0,
        "pivots": list(thesis_pivots),
        "warnings": [],
        "exclusivity": ledger_doc["exclusivity_check"],
        "scope_check": ledger_doc.get("scope_check", {"passed": True, "checked_links": 0, "mismatches": []}),
        "scorecard": ledger_doc["scorecard"],
    }

    if not ledger_doc["exclusivity_check"]["passed"]:
        for c in ledger_doc["exclusivity_check"]["conflicts"]:
            stats["warnings"].append(f"[배타성 위반 · REJECT] {c['message']}")
    if not stats["scope_check"].get("passed", True):
        for m in stats["scope_check"].get("mismatches", []):
            stats["warnings"].append(f"[업종 범위 위반 · REJECT] {m['message']}")
    log = ledger_doc.get("claim_intake_log") or {}
    for r in log.get("rejected") or []:
        stats["warnings"].append(f"[주장 받지 않음] {r['id']}: {r['reason']} — {r.get('claim') or ''}")
    for d in log.get("closed_dupes") or []:
        stats["warnings"].append(f"[같은 종목·같은 만기] {d['closed']} → {d['as']} (새 주장 {d['by']})")

    for t in tests:
        tier = str(t.get("tier", "A")).upper().replace("TIER", "").strip()
        hid = str(t.get("hypothesis_id") or t.get("id") or "").upper()
        status_req = t.get("status")
        is_pivot = (tier == "C") or (status_req in ("훼손(전환)", "훼손(철회)"))

        idx = next((i for i, h in enumerate(active) if str(h.get("id", "")).upper() == hid), None)

        if is_pivot:
            pivot = t.get("pivot_action") or {}
            archive_id = str(pivot.get("archive_id") or hid).upper()
            arc_idx = next((i for i, h in enumerate(active) if str(h.get("id", "")).upper() == archive_id), None)
            new_h = pivot.get("new_hypothesis") or {}
            new_id = str(new_h.get("id") or "").upper() if new_h else None
            why_broken = (pivot.get("why_broken") or t.get("counter_evidence") or "반박 불가능한 1차 사실·가격선 이탈").strip()

            if arc_idx is not None:
                broken_hyp = active.pop(arc_idx)
                broken_hyp["status"] = "훼손(철회)"
                broken_hyp["asof"] = asof
                broken_hyp["archived_at"] = asof
                broken_hyp["why_broken"] = why_broken
                broken_hyp["counter_evidence"] = t.get("counter_evidence", "")
                broken_hyp["replaced_by"] = new_id
                broken_hyp["last_stress_test"] = {
                    "date": asof, "tier": "C", "status": "훼손(철회)",
                    "counter_evidence": t.get("counter_evidence", ""), "why_broken": why_broken, "replaced_by": new_id,
                }
                upsert_history(broken_hyp.setdefault("history", []), {
                    "date": asof, "status": "훼손(철회)", "tier": "C",
                    "note": f"[내러티브 훼손 · 철회] {why_broken}", "counter_evidence": t.get("counter_evidence", ""),
                })
                dup_i = next((i for i, a in enumerate(archived) if a.get("id") == archive_id and a.get("archived_at") == asof), None)
                if dup_i is not None:
                    archived[dup_i] = broken_hyp
                else:
                    archived.insert(0, broken_hyp)

                stats["pivots"].append({
                    "date": asof, "archived_id": archive_id, "archived_title": broken_hyp.get("title", archive_id),
                    "why_broken": why_broken, "new_id": new_id,
                    "new_title": new_h.get("title", "") if new_h else "",
                    "new_statement": new_h.get("statement", "") if new_h else "",
                })
            else:
                existing_arc = next((a for a in archived if a.get("id") == archive_id and a.get("archived_at") == asof), None)
                if existing_arc:
                    stats["pivots"].append({
                        "date": asof, "archived_id": archive_id, "archived_title": existing_arc.get("title", archive_id),
                        "why_broken": existing_arc.get("why_broken", why_broken), "new_id": existing_arc.get("replaced_by"),
                        "new_title": new_h.get("title", "") if new_h else "",
                        "new_statement": new_h.get("statement", "") if new_h else "",
                    })
                else:
                    stats["warnings"].append(f"Tier C 대상 가설 {archive_id}를 활성 목록에서 찾지 못했습니다.")

            if new_h and new_id and not any(str(h.get("id", "")).upper() == new_id for h in active):
                active.insert(0, {
                    "id": new_id, "layer": new_h.get("layer", "판"), "title": new_h.get("title", ""),
                    "statement": new_h.get("statement", ""), "kill": new_h.get("kill", ""),
                    "status": "유지", "since": asof, "asof": asof,
                    "note": f"[{archive_id} 훼손 교체] {new_h.get('statement', '')}", "alert": False,
                    "replaced_from": archive_id,
                    "last_stress_test": {"date": asof, "tier": "C_NEW", "status": "유지", "note": f"{archive_id} 철회 후 신규 채택"},
                    "history": [{"date": asof, "status": "유지", "tier": "C_NEW", "note": f"[{archive_id} 철회 교체 신규 채택] {new_h.get('statement', '')}"}],
                })
            stats["tier_c"] += 1
            continue

        if idx is None:
            stats["warnings"].append(f"가설 {hid}를 활성 목록에서 찾지 못했습니다.")
            continue

        hyp = active[idx]
        alert_flag = bool(t.get("alert", False))

        if tier == "B":
            new_status = status_req or hyp.get("status", "유지")
            if new_status != hyp.get("status"):
                hyp["since"] = asof
            hyp["status"] = new_status
            hyp["asof"] = asof
            hyp["alert"] = alert_flag
            ce = (t.get("counter_evidence") or "").strip()
            rb = (t.get("rebuttal") or "").strip()
            bt = (t.get("break_trigger") or "").strip()
            if rb:
                hyp["note"] = rb
            hyp["last_stress_test"] = {
                "date": asof, "tier": "B", "status": new_status, "alert": alert_flag,
                "counter_evidence": ce, "rebuttal": rb, "break_trigger": bt,
            }
            upsert_history(hyp.setdefault("history", []), {
                "date": asof, "status": new_status, "tier": "B", "alert": alert_flag,
                "note": rb or hyp.get("note", ""), "counter_evidence": ce, "rebuttal": rb, "break_trigger": bt,
            })
            stats["tier_b"] += 1
        else:
            ref_note = (t.get("reference_note") or t.get("note") or "").strip()
            hyp["asof"] = asof
            if alert_flag:
                hyp["alert"] = True
            hyp["last_stress_test"] = {
                "date": asof, "tier": "A", "status": hyp.get("status", "유지"),
                "alert": alert_flag, "reference_note": ref_note,
            }
            if ref_note:
                upsert_history(hyp.setdefault("history", []), {
                    "date": asof, "status": hyp.get("status", "유지"),
                    "tier": "A", "alert": alert_flag, "note": f"[참고] {ref_note}",
                })
            stats["tier_a"] += 1

    ledger_doc["updated"] = asof
    archive_doc["updated"] = asof
    ledger_doc["today_pivots"] = stats["pivots"]
    return stats


def retire_legacy_predictions(facts_doc: dict, archive_doc: dict, price_map: dict) -> int:
    """이사 전 예측 장부(facts.predictions·track_record)를 가격으로 채점해 ledger_archive.json으로 옮기고 facts에서 빼요 (2026-12-12).
    정답 장부는 ledger.json 하나예요. 옮긴 뒤에도 만기가 남은 것은 만기가 지나면 한 번 채점해요(보관용, 성적표에는 안 넣음)."""
    md = (facts_doc or {}).get("market_date") or dt.date.today().isoformat()
    moved = 0
    if (facts_doc or {}).get("predictions") is not None or "track_record" in (facts_doc or {}):
        preds = facts_doc.get("predictions") or []
        archive_doc["legacy_predictions"] = {
            "moved_at": md,
            "note": "이사 전(11/19~12/3) 확률 붙은 예측. 2026-12-12에 facts에서 빼서 보관만 해요. 성적표(ledger.scorecard)에는 넣지 않아요.",
            "old_track_record": facts_doc.get("track_record"),
            "items": preds,
        }
        facts_doc.pop("predictions", None)
        facts_doc.pop("track_record", None)
        moved = len(preds)
    lp = archive_doc.get("legacy_predictions")
    if lp and any(p.get("result") in claims_grader.PENDING_LEGACY for p in lp.get("items") or []):
        lp["items"] = claims_grader.grade_legacy_predictions(lp["items"], price_map, (facts_doc or {}).get("macro_atlas"), md)
        lp["last_graded"] = md
    return moved


def sync_bundle_ledger(bundle_path: str, ledger_doc: dict, archive_doc: dict, neon_doc: dict):
    """app/data/sample_bundle.js에 LEDGER(theses + claims + scorecard + exclusivity + active/archive) 동기화."""
    if not os.path.exists(bundle_path):
        return False
    with open(bundle_path, "r", encoding="utf-8") as f:
        raw = f.read()
    m = re.search(r"window\.CR_SAMPLE\s*=\s*(\{.*\})\s*;?\s*$", raw, re.S)
    if not m:
        return False
    bundle = json.loads(m.group(1))
    bundle["LEDGER"] = {
        "version": 3,
        "updated": ledger_doc.get("updated"),
        "theses": ledger_doc.get("theses", []),
        "archived_theses": archive_doc.get("archived_theses", []),
        "claims": ledger_doc.get("claims", []),
        "scorecard": ledger_doc.get("scorecard", {}),
        "rejected_claims": ledger_doc.get("rejected_claims", []),
        "claim_easy_check": ledger_doc.get("claim_easy_check", {}),
        "legacy_predictions": archive_doc.get("legacy_predictions", {}),
        "weekly_predictions": ledger_doc.get("weekly_predictions", []),
        "weekly_prediction_scorecard": ledger_doc.get("weekly_prediction_scorecard", {}),
        "exclusivity_check": ledger_doc.get("exclusivity_check", {"passed": True, "conflicts": []}),
        "scope_check": ledger_doc.get("scope_check", {"passed": True, "checked_links": 0, "mismatches": []}),
        "active": ledger_doc.get("active", []),
        "archive": archive_doc.get("archived", []),
        "today_pivots": ledger_doc.get("today_pivots", []),
        "stock_role_judgments": ledger_doc.get("stock_role_judgments", []),
        "role_changes": ledger_doc.get("role_changes", []),
    }
    # 작업대 '주간 후보' 묶음(2026-12-14 · 넘김 가-3-1·3-3): 살아 있음 / 깨짐 관찰 / 복귀 / 지난 후보
    try:
        import handoff as ho_mod
        ho_doc = load_json(ho_mod.HANDOFF_PATH, None)
        if isinstance(ho_doc, dict):
            bundle["HANDOFF"] = ho_mod.bundle_view(ho_doc, ledger_doc)
    except Exception as e:
        print(f"  [경고] 주간 후보 묶음 동기화 건너뜀: {e}", file=sys.stderr)
    if neon_doc:
        bundle["NEON"] = neon_doc
    ap_live = load_json(ACTIVE_PLAYBOOK_PATH, None)
    if ap_live is not None:
        bundle["ACTIVE_PLAYBOOK"] = ap_live
    narr_doc = load_json(os.path.join(DATA_DIR, "narr.json"), None)
    if narr_doc and isinstance(narr_doc.get("story_blocks"), list):
        bundle["NARR"] = narr_doc
    audit_doc = load_json(os.path.join(DATA_DIR, "audit.json"), None)
    if audit_doc:
        bundle["AUDIT"] = audit_doc
    facts_doc = load_json(FACTS_PATH, None)
    if facts_doc and isinstance(bundle.get("FACTS_STATIC"), dict):
        for k in ("date", "market_date", "signals", "signal_stage", "macro", "futures_regime", "macro_atlas", "line_hits", "futures_line_hits",
                  "chart_line_signals", "line_group_problems", "lines_today", "indicator_links",
                  "rel_perf", "ratesens", "fundamentals"):
            if facts_doc.get(k) is not None:
                bundle["FACTS_STATIC"][k] = facts_doc[k]
        # 옛 예측 장부는 facts에서 빠졌으면 화면 묶음에서도 빼요 (화면은 LEDGER.claims·scorecard만 읽음)
        for k in ("predictions", "track_record"):
            if k not in facts_doc:
                bundle["FACTS_STATIC"].pop(k, None)
        if facts_doc.get("market_date"):
            bundle["END"] = facts_doc["market_date"]
    header = raw[: m.start()]
    with open(bundle_path, "w", encoding="utf-8") as f:
        f.write(header)
        f.write("window.CR_SAMPLE = ")
        json.dump(bundle, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\n")
    idx_path = os.path.join(ROOT, "app", "index.html")
    if os.path.exists(idx_path):
        tag = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime("%Y%m%d%H%M")
        with open(idx_path, "r", encoding="utf-8") as hf:
            html = hf.read()
        new_html = re.sub(r'(data/sample_bundle\.js)(?:\?v=[^"]*)?', rf'\1?v={tag}', html)
        if new_html != html:
            with open(idx_path, "w", encoding="utf-8") as hf:
                hf.write(new_html)
    return True


def run_simulation():
    """
    통합 시뮬레이션 검증:
      1. 시나리오 방향 배타성 체크 (동일 섹터 LONG+SHORT 차단 / 매크로 전제 충돌 차단 / 정상 통과)
      2. 5상태 박스·휩쏘 판정 (IN_BOX / BREAKOUT_UP / WHIPSAW_RECOVERED 당일·익일 / BREACH_DAY1 / INVALIDATED)
      3. 휩쏘 방어 시 시나리오 유지 + 이탈 확정 시 즉시 철회·아카이브 이동 + 채점 누적 + Tier A/B/C 멱등성
    """
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    import collect as collect_mod

    print("=== [SIMULATION v2.2] 배타성 · 5상태 박스 휩쏘 · 채점 누적 통합 검증 ===")

    # 1. 배타성 검사 테스트
    clean_chk = check_exclusivity(default_active_theses("2026-12-03"))
    assert clean_chk["passed"], f"Clean theses should pass: {clean_chk}"

    same_scope_bad = [
        {"id": "T1", "role": "MAIN", "direction": "LONG", "target_scope": "금융", "macro_stance": "HIGHER_FOR_LONGER", "target_stocks": [{"ticker": "JPM"}], "status": "유지"},
        {"id": "T2", "role": "SUB", "direction": "SHORT", "target_scope": "금융", "macro_stance": "HIGHER_FOR_LONGER", "target_stocks": [{"ticker": "BAC"}], "status": "유지"},
    ]
    chk1 = check_exclusivity(same_scope_bad)
    assert not chk1["passed"] and any(c["code"] == "SAME_SCOPE_CONFLICT" for c in chk1["conflicts"]), "Same-scope LONG+SHORT must be rejected"

    macro_bad = [
        {"id": "T1", "role": "MAIN", "direction": "LONG", "target_scope": "에너지", "macro_stance": "INFLATION_REACCEL", "target_stocks": [{"ticker": "XLE"}], "status": "유지"},
        {"id": "T2", "role": "SUB", "direction": "LONG", "target_scope": "장기국채", "macro_stance": "DISINFLATION_CUTS", "target_stocks": [{"ticker": "TLT"}], "status": "유지"},
    ]
    chk2 = check_exclusivity(macro_bad)
    assert not chk2["passed"] and any(c["code"] == "MACRO_STANCE_CONFLICT" for c in chk2["conflicts"]), "Opposing macro stances must be rejected"

    # NEUTRAL이 SUB 슬롯을 점유하면 차단, WATCH_AXIS로 분리하면 정상 통과 검증
    neutral_sub_bad = [
        {"id": "T_WAIT", "role": "SUB", "direction": "NEUTRAL", "target_scope": "반도체", "macro_stance": "HIGHER_FOR_LONGER", "target_stocks": [{"ticker": "SMH"}], "status": "유지"},
    ]
    chk_ns = check_exclusivity(neutral_sub_bad)
    assert not chk_ns["passed"] and any(c["code"] == "NEUTRAL_IN_SUB_SLOT" for c in chk_ns["conflicts"]), "NEUTRAL in SUB must be rejected"
    print("  [PASS 1/4] 방향 배타 · 매크로 충돌 · WATCH_AXIS 슬롯 분리: 정상 통과 · 동일섹터/매크로/관망SUB 위반 REJECT 확인")

    # 1-B. 업종 범위 일치(Scope Mismatch · 억지 라벨링) 자동 차단 + 실전 ledger.json 검수
    scope_bad_theses = [
        {
            "id": "TH_MAIN_CYBER", "role": "MAIN", "direction": "LONG", "target_scope": "순수 사이버보안",
            "allowed_industries": ["cybersecurity", "security", "사이버보안", "보안"],
            "target_stocks": [{"ticker": "PANW"}, {"ticker": "ABNB"}], "status": "유지",
        }
    ]
    sc_bad = check_scope_consistency(scope_bad_theses)
    assert not sc_bad["passed"] and any(m["symbol"] == "ABNB" and m["code"] == "SCOPE_MISMATCH" for m in sc_bad["mismatches"]), "ABNB in CYBER must trigger SCOPE_MISMATCH"

    if os.path.exists(LEDGER_PATH):
        live_ledger = load_json(LEDGER_PATH, {})
        live_facts = load_json(FACTS_PATH, {})
        live_ex = check_exclusivity(live_ledger.get("theses", []))
        live_sc = check_scope_consistency(live_ledger.get("theses", []), live_ledger.get("stock_role_judgments", []), live_facts)
        assert live_ex["passed"], f"Live ledger exclusivity failed: {live_ex}"
        assert live_sc["passed"], f"Live ledger scope mismatch: {live_sc}"
        print(
            f"  [PASS 2/4] 업종 범위 일치(Scope Mismatch): ABNB→CYBER 억지 라벨링 REJECT 확인 · "
            f"실전 ledger.json PASS (MAIN {live_ex['active_main']}/SUB {live_ex['active_sub']}/WATCH_AXIS {live_ex['active_watch_axis']}, 검수 {live_sc['checked_links']}건 일치)"
        )
    else:
        print("  [PASS 2/4] 업종 범위 일치(Scope Mismatch): ABNB→CYBER 억지 라벨링 REJECT 확인")

    # 2. 선 판정기(line_judge.py) + 옛 장부 호환 legacy_box_state 테스트
    import line_judge as _lj
    box = {
        "id": "sim_box", "ticker": "PANW", "type": "zone", "shape": "box", "view": "long", "exit": True,
        "thesis_id": "TH_MAIN_CYBER", "t1": "2026-11-25", "t2": "2026-12-01", "top": 390.0, "bottom": 360.0,
    }
    cases = [
        ("IN_BOX", [
            {"time": "2026-11-28", "high": 380, "low": 366, "close": 374, "volume": 100},
            {"time": "2026-12-01", "high": 382, "low": 366, "close": 374, "volume": 100},
            {"time": "2026-12-02", "high": 385, "low": 368, "close": 378, "volume": 100},
        ]),
        ("BREAKOUT_UP", [
            {"time": "2026-11-28", "high": 385, "low": 368, "close": 378, "volume": 100},
            {"time": "2026-12-01", "high": 389, "low": 370, "close": 388, "volume": 100},
            {"time": "2026-12-02", "high": 398, "low": 387, "close": 395, "volume": 100},
        ]),
        ("WHIPSAW_RECOVERED", [
            {"time": "2026-11-27", "high": 380, "low": 366, "close": 374, "volume": 100},
            {"time": "2026-11-28", "high": 375, "low": 362, "close": 368, "volume": 100},
            {"time": "2026-12-01", "high": 368, "low": 354, "close": 356, "volume": 100},
            {"time": "2026-12-02", "high": 371, "low": 355, "close": 365, "volume": 100},
        ]),
        ("BREACH_DAY1", [
            {"time": "2026-11-28", "high": 380, "low": 366, "close": 374, "volume": 100},
            {"time": "2026-12-01", "high": 372, "low": 361, "close": 364, "volume": 100},
            {"time": "2026-12-02", "high": 365, "low": 353, "close": 356, "volume": 100},
        ]),
        ("INVALIDATED", [
            {"time": "2026-11-27", "high": 380, "low": 366, "close": 374, "volume": 100},
            {"time": "2026-11-28", "high": 375, "low": 362, "close": 368, "volume": 100},
            {"time": "2026-12-01", "high": 365, "low": 353, "close": 356, "volume": 100},
            {"time": "2026-12-02", "high": 358, "low": 348, "close": 351, "volume": 100},
        ]),
    ]
    for expected, bars in cases:
        v = _lj.judge(box, bars)
        got = _lj.legacy_box_state(v)
        assert got == expected, f"Expected {expected}, got {got} (state={v.get('state')}, meaning={v.get('meaning')})"
    print("  [PASS 3/4] line_judge + legacy_box_state 호환 판정: IN_BOX · BREAKOUT_UP · WHIPSAW · BREACH_DAY1 · INVALIDATED 5/5 통과")

    # 3. 장부 자동 누적 + 휩쏘 방어 유지 + 이탈 확정 즉시 아카이브 + 채점 성적표 + 멱등성
    with tempfile.TemporaryDirectory() as tmp:
        sim_l = os.path.join(tmp, "ledger.json")
        sim_a = os.path.join(tmp, "ledger_archive.json")
        bootstrap_from_legacy(sim_l, sim_a, LEGACY_LEDGER)

        ledger_doc = load_json(sim_l)
        archive_doc = load_json(sim_a)
        sim_facts = {
            "market_date": "2026-12-04",
            "line_hits": [
                {"line_id": "ln_mx8zh6algf8", "ticker": "PANW", "role": "지지/방어 박스", "thesis_id": "TH_MAIN_CYBER", "box_state": "WHIPSAW_RECOVERED", "status": "휩쏘 방어 — 장중 하단 이탈 후 당일 종가 복귀"},
                {"line_id": "ln_sim_pwr_inval", "ticker": "PWR", "role": "논리 철회선", "thesis_id": "TH_SUB_POWER", "box_state": "INVALIDATED", "status": "이탈 확정 — 논리 철회선 연속 종가 이탈"},
            ],
        }
        sim_neon = {
            "asof": "2026-12-04",
            "daily_claim_grading": [
                {"id": "CL_20261202_04", "grade": "휩쏘 방어", "grade_date": "2026-12-04", "evidence": "PANW 장중 하단 이탈 후 종가 즉시 복귀로 휩쏘 방어 확정"},
            ],
            "ledger_stress_test": [
                {"hypothesis_id": "FED", "tier": "A", "status": "강화", "reference_note": "참고사항"},
                {"hypothesis_id": "ORDERS", "tier": "B", "status": "약화", "counter_evidence": "GPU 임대료 하락", "rebuttal": "한국 수출 최대", "break_trigger": "SMH 200일선 3일 이탈"},
            ],
        }
        stats = apply_stress_tests(ledger_doc, archive_doc, sim_neon, sim_facts)
        cyber = next(t for t in ledger_doc["theses"] if t["id"] == "TH_MAIN_CYBER")
        assert cyber["status"] == "휩쏘 방어", f"Expected 휩쏘 방어, got {cyber['status']}"
        assert not any(t["id"] == "TH_SUB_POWER" for t in ledger_doc["theses"]), "INVALIDATED thesis must move out of active theses"
        assert any(t["id"] == "TH_SUB_POWER" for t in archive_doc["archived_theses"]), "INVALIDATED thesis must be archived"
        # 2026-12-12~: 판정관의 '휩쏘 방어' 판정은 숫자로 재는 주장에선 메모로만 남고, 채점은 종가로 Python이 해요
        cl = next((c for c in ledger_doc["claims"] if c["id"] == "CL_20261202_04"), None)
        if cl is not None:
            assert cl.get("graded_by") == "python" and cl.get("judge_note"), "숫자 주장은 Python 채점 + 판정관 판정은 메모"
        assert ledger_doc["scorecard"].get("graded_by") == "python"
        assert ledger_doc["exclusivity_check"]["passed"] is True

        # 멱등성 재실행
        apply_stress_tests(ledger_doc, archive_doc, sim_neon, sim_facts)
        assert len([a for a in archive_doc["archived_theses"] if a["id"] == "TH_SUB_POWER"]) == 1
        print(f"  [PASS 4/4] 장부 자동 연동: TH_MAIN_CYBER(휩쏘 방어 유지) · TH_SUB_POWER(이탈 확정→아카이브) · 성적표({ledger_doc['scorecard']['hit_rate_pct']}%) · 멱등성 통과")

    print("=== [SIMULATION v2.2] ALL ASSERTIONS PASSED ===")


def claims_dry_run():
    """지금 장부·facts·판정관 파일로 주장 채점과 z 표를 계산해 보여만 줘요. 아무 파일도 쓰지 않아요."""
    ledger_doc = copy.deepcopy(load_json(LEDGER_PATH, {}))
    facts_doc = load_json(FACTS_PATH, {})
    neon_doc = load_json(NEON_PATH, {})
    claims = ledger_doc.get("claims") or []
    md = facts_doc.get("market_date") or neon_doc.get("asof")
    rep = claims_grader.ingest_and_grade(claims, neon_doc.get("daily_claim_grading") or [],
                                         claims_grader.load_price_map(BUNDLE_PATH, facts_doc), md,
                                         load_json(os.path.join(DATA_DIR, "lines.json"), {"lines": []}), made_default=md)
    sc = claims_grader.compute_scorecard(claims)
    print(f"=== 주장 기계 채점 미리보기 (기준일 {md}, 파일 변경 없음) ===")
    for c in claims:
        print(f"  {c['id']:15s} {str(c.get('ticker') or '-'):6s} {str(c.get('grade_rule')):18s} {c.get('grade'):6s} {'(성적 제외)' if c.get('scored') is False else ''} {c.get('evidence') or c.get('manual_reason') or ''}")
    print(f"  성적: {sc['label']}")
    print(f"=== 너무 쉬운 주장 표 (z > {claims_grader.EASY_Z}면 '거절 대상' · 지금 자동 거절 {'켜짐' if claims_grader.REJECT_EASY else '꺼짐'}) ===")
    print("  id              종목   방향  기준가     기준일 종가  σ20(%)  n  z     안전한쪽  거절대상  결과")
    for r in rep["easy_table"]:
        print(f"  {r['id']:15s} {r['ticker']:6s} {r['direction']:5s} {r['level']:9.2f}  {r['ref_close']:9.2f}  {r['sigma20_pct']:5.2f}  {r['n_days']:2d} {r['z']:5.2f}  {'예' if r['safe_side'] else '아니오':4s}  {'예' if r['would_reject'] else '-':4s}  {r['grade']}")
    for r in rep["rejected"]:
        print(f"  [받지 않음] {r['id']}: {r['reason']}")


def extract_story_symbols(report_doc: dict) -> tuple:
    """story_blocks에서 소환된 모든 차트 티커와 stock_metrics 티커를 추출해요."""
    chart_syms = []
    metric_syms = []
    for blk in (report_doc or {}).get("story_blocks") or []:
        if not isinstance(blk, dict):
            continue
        bt = blk.get("type")
        if bt == "chart_single" and blk.get("symbol"):
            chart_syms.append(blk["symbol"])
        elif bt == "chart_grid":
            for it in blk.get("items") or []:
                if isinstance(it, dict) and it.get("symbol"):
                    chart_syms.append(it["symbol"])
        elif bt == "regime_brief":
            for it in blk.get("futures") or []:
                if isinstance(it, dict) and it.get("symbol"):
                    chart_syms.append(it["symbol"])
        elif bt == "stock_metrics" and blk.get("symbol"):
            chart_syms.append(blk["symbol"])
            metric_syms.append(blk["symbol"])
    return list(dict.fromkeys(chart_syms)), list(dict.fromkeys(metric_syms))


def sync_bundle_weekly(bundle_path: str, weekly_dir: str, asof: str = None, facts_doc: dict = None, allow_fetch: bool = True):
    """
    data/weekly/dates.json 및 모든 주간 리포트 JSON을 sample_bundle.js(WEEKLY_ARCHIVE + WEEKLY)에 동기화하고,
    story_blocks 소환 종목 + 스캐너 후보의 BARS·fundamentals를 자동 병합(누락 시 1회 보충 수집)해요.
    """
    if not os.path.exists(bundle_path):
        return False
    dates_path = os.path.join(weekly_dir, "dates.json")
    dates_doc = load_json(dates_path, {"dates": []})
    entries = dates_doc.get("dates", []) if isinstance(dates_doc, dict) else []
    if not entries:
        return False
    reports = {}
    for e in entries:
        ea = e.get("asof") if isinstance(e, dict) else str(e)
        rp = os.path.join(weekly_dir, f"{ea}.json")
        if os.path.exists(rp):
            reports[ea] = load_json(rp, {})
    if not reports:
        return False

    with open(bundle_path, "r", encoding="utf-8") as f:
        raw = f.read()
    m = re.search(r"window\.CR_SAMPLE\s*=\s*(\{.*\})\s*;?\s*$", raw, re.S)
    if not m:
        return False
    bundle = json.loads(m.group(1))
    bundle["WEEKLY_ARCHIVE"] = {
        "dates": entries,
        "reports": reports,
    }
    latest_asof = entries[0]["asof"] if isinstance(entries[0], dict) else str(entries[0])
    target_asof = asof if (asof and asof in reports) else latest_asof
    if facts_doc is None and target_asof:
        facts_doc = load_json(os.path.join(weekly_dir, f"facts_{target_asof}.json"), {})
    # 2-2 접힌 자료 칸 '시총 상위 15의 4주' 표는 코드(facts.blindspot_weekly)에서 자동 부착해요
    if target_asof and target_asof in reports and isinstance(facts_doc, dict):
        bw = facts_doc.get("blindspot_weekly") or {}
        if bw.get("top15_4w") and not reports[target_asof].get("top15_4w"):
            reports[target_asof]["top15_4w"] = bw["top15_4w"]
    if latest_asof in reports:
        bundle["WEEKLY"] = reports[latest_asof]

    # ---------- BARS · fundamentals · UNIVERSE 자동 병합 & 누락 티커 1회 보충 수집 ----------
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    import collect as daily_collect
    import collect_weekly as cw

    bars_dict = bundle.setdefault("BARS", {})
    uni_dict = bundle.setdefault("UNIVERSE", {})
    fds_dict = bundle.setdefault("FACTS_STATIC", {}).setdefault("fundamentals", {})

    if facts_doc is None and target_asof:
        facts_doc = load_json(os.path.join(weekly_dir, f"facts_{target_asof}.json"), {})
    facts_doc = facts_doc or {}

    # 1) facts_<asof>.json에 미리 수집된 bars / fundamentals / universe_meta 병합
    for sym, nb in (facts_doc.get("bars") or {}).items():
        if nb:
            bars_dict[sym] = daily_collect.merge_bars(bars_dict.get(sym, []), nb, max_len=520)
    for sym, fd in (facts_doc.get("fundamentals") or {}).items():
        if fd:
            if sym in fds_dict and fds_dict[sym].get("revenue") and fd.get("quarterly_missing"):
                continue
            fds_dict[sym] = fd
    for sym, meta in (facts_doc.get("universe_meta") or {}).items():
        if sym not in uni_dict and meta:
            uni_dict[sym] = meta

    # 2) 최종 주간 리포트 story_blocks 소환 종목 + 스캐너 통과 후보(상위 15) 누락 검사 → 저장 직전 1회 보충 수집
    target_report = reports.get(target_asof) or {}
    story_charts, story_metrics = extract_story_symbols(target_report)
    scanner_cands = (facts_doc.get("money_flow_scanner") or {}).get("candidates") or []
    scanner_map = {c["ticker"]: c for c in scanner_cands if c.get("ticker")}
    scanner_tks = list(scanner_map.keys())[:15]

    all_required = list(dict.fromkeys(story_charts + story_metrics + scanner_tks))
    alias_map = {"NAS100USD": "NQ=F", "QQQ": "NQ=F", "SPX500USD": "ES=F", "SPY": "ES=F", "US2000USD": "RTY=F", "IWM": "RTY=F", "US30USD": "YM=F"}
    resolved_required = [alias_map.get(s, s) for s in all_required]

    missing_tks = []
    for sym in resolved_required:
        if sym in daily_collect.SKIP_DIRECT_YF:
            continue
        is_eq = (sym not in cw.NON_EQUITY_SYMBOLS) and (not sym.startswith("^")) and ("=" not in sym) and ("/" not in sym)
        need_bar = not bars_dict.get(sym) or len(bars_dict.get(sym, [])) < 30
        need_fd = is_eq and (sym in story_metrics or sym in scanner_map) and (
            not fds_dict.get(sym) or (fds_dict[sym].get("asof") or "") < (target_asof or "")
        )
        if need_bar or need_fd:
            missing_tks.append(sym)

    if allow_fetch and missing_tks:
        print(f"  [보충 수집] 웹 번들 누락 티커 {len(missing_tks)}개 자동 보충 중: {missing_tks}")
        supp_bars, supp_fds, supp_uni = cw.collect_supplemental_market_data(
            missing_tks,
            existing_bars=bars_dict,
            existing_fds=fds_dict,
            scanner_map=scanner_map,
        )
        for sym, nb in supp_bars.items():
            if nb:
                bars_dict[sym] = daily_collect.merge_bars(bars_dict.get(sym, []), nb, max_len=520)
        for sym, fd in supp_fds.items():
            if fd:
                fds_dict[sym] = fd
        for sym, meta in supp_uni.items():
            if sym not in uni_dict and meta:
                uni_dict[sym] = meta
        # 보충 수집 결과를 facts_<asof>.json에도 동기 기록
        if target_asof and (supp_bars or supp_fds):
            fp = os.path.join(weekly_dir, f"facts_{target_asof}.json")
            if os.path.exists(fp):
                f_on_disk = load_json(fp, {})
                f_on_disk.setdefault("bars", {}).update(supp_bars)
                f_on_disk.setdefault("fundamentals", {}).update(supp_fds)
                f_on_disk.setdefault("universe_meta", {}).update(supp_uni)
                save_json(fp, f_on_disk)

    header = raw[: m.start()]
    with open(bundle_path, "w", encoding="utf-8") as f:
        f.write(header)
        f.write("window.CR_SAMPLE = ")
        json.dump(bundle, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\n")
    idx_path = os.path.join(ROOT, "app", "index.html")
    if os.path.exists(idx_path):
        tag = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime("%Y%m%d%H%M")
        with open(idx_path, "r", encoding="utf-8") as hf:
            html = hf.read()
        new_html = re.sub(r'(data/sample_bundle\.js)(?:\?v=[^"]*)?', rf'\1?v={tag}', html)
        if new_html != html:
            with open(idx_path, "w", encoding="utf-8") as hf:
                hf.write(new_html)
    return True


def upsert_weekly_dates(weekly_dir: str, asof: str, report_doc: dict):
    """data/weekly/dates.json에 해당 주차 항목을 최신순으로 중복 없이 갱신."""
    dates_path = os.path.join(weekly_dir, "dates.json")
    dates_doc = load_json(dates_path, {"dates": []})
    entries = dates_doc.get("dates", []) if isinstance(dates_doc, dict) else []
    label = report_doc.get("week_label") or f"{asof} 주간판"
    headline = (report_doc.get("thesis") or {}).get("headline") or report_doc.get("one_line") or ""
    new_entry = {"asof": asof, "label": label, "headline": headline[:80]}
    entries = [e for e in entries if (e.get("asof") if isinstance(e, dict) else str(e)) != asof]
    entries.append(new_entry)
    entries.sort(key=lambda x: x.get("asof", "") if isinstance(x, dict) else str(x), reverse=True)
    save_json(dates_path, {"updated": asof, "dates": entries})
    return entries


def save_daily_archive(daily_dir: str, facts_doc: dict, narr_doc: dict, audit_doc: dict = None, neon_doc: dict = None, quarterly_daily_line: dict = None):
    """오늘의 데일리 리포트를 data/daily/<asof>.json으로 영구 보관하고 data/daily/dates.json을 최신순 갱신.
    facts.market_date가 과거에 머물러 있더라도 futures_regime / macro_atlas / neon_judge / narr 중 최신 마감일을 자동 채택해
    이전 날짜 리포트를 덮어쓰는 사고를 원천 차단합니다."""
    if not narr_doc or not isinstance(narr_doc.get("story_blocks"), list):
        return None, []

    candidates = [
        (facts_doc or {}).get("market_date"),
        (((facts_doc or {}).get("futures_regime") or {}).get("ES=F") or {}).get("asof"),
        (((facts_doc or {}).get("futures_regime") or {}).get("NQ=F") or {}).get("asof"),
        ((facts_doc or {}).get("macro_atlas") or {}).get("asof"),
        (narr_doc or {}).get("asof"),
        (neon_doc or {}).get("asof"),
    ]
    valid = [c[:10] for c in candidates if isinstance(c, str) and re.match(r"^\d{4}-\d{2}-\d{2}", c)]
    asof = max(valid) if valid else dt.date.today().isoformat()
    if not narr_doc.get("asof"):
        narr_doc["asof"] = asof

    next_day = (dt.date.fromisoformat(asof) + dt.timedelta(days=1)).isoformat()
    raw_rdate = (facts_doc or {}).get("date") or ""
    report_date = raw_rdate if (re.match(r"^\d{4}-\d{2}-\d{2}", raw_rdate) and raw_rdate[:10] > asof) else next_day
    writer_model = narr_doc.get("writer_model") or "opus"
    headline = ((narr_doc.get("thesis") or {}).get("headline") or "").strip()

    record = {
        "asof": asof,
        "report_date": report_date,
        "writer_model": writer_model,
        "narr": narr_doc,
        "signals": (facts_doc or {}).get("signals") or [],
        "signal_stage": (facts_doc or {}).get("signal_stage") or {},
        "macro_inflection": ((facts_doc or {}).get("macro") or {}).get("inflection") or {"triggered": False, "reasons": []},
        "audit": audit_doc or {},
        # 주장 사슬 자료(rel_bars·ratesens_table)는 그날 숫자로 그려야 해서 보관본에 함께 남겨요 (2026-12-12)
        "visual_data": {
            "rel_perf": (facts_doc or {}).get("rel_perf"),
            "ratesens": (facts_doc or {}).get("ratesens"),
        },
    }
    if (facts_doc or {}).get("lines_today") is not None:
        record["lines_today"] = facts_doc["lines_today"]
    if (facts_doc or {}).get("chart_line_signals") is not None:
        record["chart_line_signals"] = facts_doc["chart_line_signals"]
    if isinstance(quarterly_daily_line, dict) and quarterly_daily_line.get("line"):
        record["quarterly_daily_line"] = quarterly_daily_line
    os.makedirs(daily_dir, exist_ok=True)
    save_json(os.path.join(daily_dir, f"{asof}.json"), record)

    dates_path = os.path.join(daily_dir, "dates.json")
    dates_doc = load_json(dates_path, {"dates": []})
    entries = dates_doc.get("dates", []) if isinstance(dates_doc, dict) else []
    new_entry = {
        "asof": asof,
        "report_date": report_date,
        "label": f"{asof} 마감",
        "headline": headline[:80],
        "writer_model": writer_model,
    }
    entries = [e for e in entries if (e.get("asof") if isinstance(e, dict) else str(e)) != asof]
    entries.append(new_entry)
    entries.sort(key=lambda x: x.get("asof", "") if isinstance(x, dict) else str(x), reverse=True)
    save_json(dates_path, {"updated": asof, "dates": entries})
    return asof, entries


def sync_bundle_daily(bundle_path: str, daily_dir: str, max_bundled: int = MAX_BUNDLED_DAILY):
    """data/daily/dates.json과 최근 N건(기본 30건) 데일리 리포트를 sample_bundle.js에 동기화 (디스크에는 전체 영구 보관)."""
    if not os.path.exists(bundle_path):
        return False
    dates_path = os.path.join(daily_dir, "dates.json")
    dates_doc = load_json(dates_path, {"dates": []})
    entries = dates_doc.get("dates", []) if isinstance(dates_doc, dict) else []
    if not entries:
        return False
    reports = {}
    for e in entries[:max_bundled]:
        asof = e.get("asof") if isinstance(e, dict) else str(e)
        rp = os.path.join(daily_dir, f"{asof}.json")
        if os.path.exists(rp):
            reports[asof] = load_json(rp, {})
    if not reports:
        return False

    with open(bundle_path, "r", encoding="utf-8") as f:
        raw = f.read()
    m = re.search(r"window\.CR_SAMPLE\s*=\s*(\{.*\})\s*;?\s*$", raw, re.S)
    if not m:
        return False
    bundle = json.loads(m.group(1))
    bundle["DAILY_ARCHIVE"] = {
        "dates": entries,
        "max_bundled": max_bundled,
        "reports": reports,
    }
    header = raw[: m.start()]
    with open(bundle_path, "w", encoding="utf-8") as f:
        f.write(header)
        f.write("window.CR_SAMPLE = ")
        json.dump(bundle, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\n")
    idx_path = os.path.join(ROOT, "app", "index.html")
    if os.path.exists(idx_path):
        tag = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime("%Y%m%d%H%M")
        with open(idx_path, "r", encoding="utf-8") as hf:
            html = hf.read()
        new_html = re.sub(r'(data/sample_bundle\.js)(?:\?v=[^"]*)?', rf'\1?v={tag}', html)
        if new_html != html:
            with open(idx_path, "w", encoding="utf-8") as hf:
                hf.write(new_html)
    return True


def quarterly_checks_gate(q_path: str, checks_q_path: str = CHECKS_Q_PATH):
    """분기 전망 문지기: checks_quarterly.json의 passed: true AND sha256이 현재 분기 JSON과 일치해야 통과 (하드 블록)."""
    import hashlib
    chk = load_json(checks_q_path, None)
    problems = []
    if not chk:
        problems.append("data/checks_quarterly.json이 없어요(check_quarterly.py를 먼저 실행하세요)")
    else:
        if not chk.get("passed"):
            problems.append(f"분기 Python 검사 불합격 {len(chk.get('failures') or [])}건")
        if os.path.exists(q_path):
            h = hashlib.sha256(open(q_path, "rb").read()).hexdigest()
            if chk.get("quarterly_sha256") != h:
                problems.append("검사한 뒤 분기 JSON이 바뀌었어요(해시 불일치)")
        else:
            problems.append(f"분기 JSON 파일이 없어요({q_path})")
    if not problems:
        return True, "분기 검사 통과"
    return False, " · ".join(problems)


def upsert_quarterly_dates(quarterly_dir: str, quarter: str, q_doc: dict):
    """data/quarterly/dates.json에 분기 아카이브 목록을 최신순으로 중복 없이 갱신."""
    dates_path = os.path.join(quarterly_dir, "dates.json")
    dates_doc = load_json(dates_path, {"dates": []})
    entries = dates_doc.get("dates", []) if isinstance(dates_doc, dict) else []
    meta = q_doc.get("meta") or {}
    pub = meta.get("published_at")
    sort_date = pub or meta.get("draft_asof") or dt.date.today().isoformat()
    new_entry = {
        "quarter": quarter,
        "published_at": pub,
        "draft_asof": meta.get("draft_asof"),
        "revision": meta.get("revision", "v1"),
        "status": meta.get("status", "draft"),
        "title": (meta.get("title") or f"{quarter} 분기 전망")[:80],
    }
    entries = [e for e in entries if (e.get("quarter") if isinstance(e, dict) else str(e)) != quarter]
    entries.append(new_entry)
    entries.sort(key=lambda x: ((x.get("published_at") or x.get("draft_asof") or ""), x.get("quarter", "")) if isinstance(x, dict) else ("", str(x)), reverse=True)
    save_json(dates_path, {"updated": sort_date, "dates": entries})
    return entries


def sync_bundle_quarterly(bundle_path: str, quarterly_dir: str, active_playbook: dict = None):
    """data/quarterly/dates.json, 분기 아카이브 JSON들, active_playbook.json을 sample_bundle.js에 동기화하고 index.html 캐시 버스터 갱신."""
    if not os.path.exists(bundle_path):
        return False
    dates_path = os.path.join(quarterly_dir, "dates.json")
    dates_doc = load_json(dates_path, {"dates": []})
    entries = dates_doc.get("dates", []) if isinstance(dates_doc, dict) else []
    reports = {}
    for e in entries:
        q = e.get("quarter") if isinstance(e, dict) else str(e)
        qp = os.path.join(quarterly_dir, f"{q}.json")
        if os.path.exists(qp):
            reports[q] = load_json(qp, {})
    if not reports:
        return False

    with open(bundle_path, "r", encoding="utf-8") as f:
        raw = f.read()
    m = re.search(r"window\.CR_SAMPLE\s*=\s*(\{.*\})\s*;?\s*$", raw, re.S)
    if not m:
        return False
    bundle = json.loads(m.group(1))
    bundle["QUARTERLY_ARCHIVE"] = {
        "dates": entries,
        "reports": reports,
    }
    latest_q = entries[0]["quarter"] if isinstance(entries[0], dict) else str(entries[0])
    if latest_q in reports:
        bundle["QUARTERLY"] = reports[latest_q]
    if active_playbook is None:
        active_playbook = load_json(os.path.join(quarterly_dir, "active_playbook.json"), None)
    if active_playbook is not None:
        bundle["ACTIVE_PLAYBOOK"] = active_playbook

    header = raw[: m.start()]
    with open(bundle_path, "w", encoding="utf-8") as f:
        f.write(header)
        f.write("window.CR_SAMPLE = ")
        json.dump(bundle, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\n")
    idx_path = os.path.join(ROOT, "app", "index.html")
    if os.path.exists(idx_path):
        tag = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime("%Y%m%d%H%M")
        with open(idx_path, "r", encoding="utf-8") as hf:
            html = hf.read()
        new_html = re.sub(r'(data/sample_bundle\.js)(?:\?v=[^"]*)?', rf'\1?v={tag}', html)
        if new_html != html:
            with open(idx_path, "w", encoding="utf-8") as hf:
                hf.write(new_html)
    return True


def run_quarterly_update(
    quarter: str,
    quarterly_dir: str = QUARTERLY_DIR,
    checks_q_path: str = CHECKS_Q_PATH,
    bundle_path: str = BUNDLE_PATH,
    do_lock: bool = False,
    enable_link: bool = False,
    no_bundle: bool = False,
    lock_asof: str = None,
):
    """분기 전망 반영기: ① 잠금 무결성 검사(실패 시 아무 파일도 안 씀) → ② 문지기 검사 → ③ 잠금(기준일=잠금일 market_date)/갱신/번들 동기화."""
    q_path = os.path.join(quarterly_dir, f"{quarter}.json")
    q_doc = load_json(q_path, None)
    if not q_doc:
        print(f"[중단] 분기 JSON 파일이 없어요({q_path}).", file=sys.stderr)
        return False

    ap_path = os.path.join(quarterly_dir, "active_playbook.json")
    existing_ap = load_json(ap_path, None)

    # 1) 잠금 무결성 검사 최우선 (잠긴 분기 JSON의 조건이 변조됐으면 아무 파일도 쓰지 않고 즉시 중단!)
    lock_ok, lock_msg = quarterly_engine.verify_lock_integrity(q_doc, existing_ap)
    print(f"[분기 잠금 무결성] {lock_msg}")
    if not lock_ok:
        print("[중단] 잠긴 분기 전망의 조건이 변경됐어요. 장부·화면을 하나도 쓰지 않고 멈춰요.", file=sys.stderr)
        return False

    # 2) 분기 Python 하드 블록 문지기 검사
    ok, gate_msg = quarterly_checks_gate(q_path, checks_q_path)
    print(f"[분기 검사 문지기] {gate_msg}")
    if not ok:
        print("[중단] 분기 Python 검사(check_quarterly.py)가 통과하지 않아 아무 파일도 쓰지 않았어요.", file=sys.stderr)
        return False

    meta = q_doc.setdefault("meta", {})
    facts_now = load_json(FACTS_PATH, {})
    q_facts = load_json(os.path.join(DATA_DIR, "quarterly_facts.json"), {})

    # 2-1: visual_snapshot 누락 시에만 발행 시점 그림 자료 영구 동결 (v2.4 기존 동결 스냅샷은 그대로 보존)
    need_snap = not q_doc.get("visual_snapshot")
    if need_snap:
        snap_asof = str(
            (lock_asof if do_lock else None)
            or meta.get("draft_asof")
            or meta.get("published_at")
            or facts_now.get("market_date")
            or dt.date.today().isoformat()
        )[:10]
        b_bars, b_fds = {}, {}
        if os.path.exists(bundle_path):
            raw_b = open(bundle_path, "r", encoding="utf-8").read()
            mb = re.search(r"window\.CR_SAMPLE\s*=\s*(\{.*\})\s*;?\s*$", raw_b, re.S)
            if mb:
                bobj = json.loads(mb.group(1))
                b_bars = bobj.get("BARS") or {}
                b_fds = (bobj.get("FACTS_STATIC") or {}).get("fundamentals") or {}
        # 4y 워크벤치 바 보강(300거래일 확보)
        wb4y = load_json(os.path.join(ROOT, "app", "data", "workbench_bars_4y.json"), {})
        for sym, rows in (wb4y.get("bars") or wb4y or {}).items():
            if isinstance(rows, list) and rows and isinstance(rows[0], list) and len(rows) > len(b_bars.get(sym) or []):
                b_bars[sym] = [{"time": r[0], "open": r[1], "high": r[2], "low": r[3], "close": r[4], "volume": r[5] if len(r) > 5 else 0} for r in rows]
        merged_fds = dict(b_fds)
        merged_fds.update(q_facts.get("fundamentals") or {})
        daily_arc = load_json(os.path.join(DATA_DIR, "daily", f"{snap_asof}.json"), {}) or {}
        rs_doc = (daily_arc.get("visual_data") or {}).get("ratesens") or facts_now.get("ratesens") or {}
        fred_map = quarterly_engine.load_fred_map(facts_now, bundle_path)
        est_hist = load_json(os.path.join(DATA_DIR, "est_hist.json"), {})
        qf_snap = dict(q_facts)
        if not qf_snap.get("macro_atlas"):
            qf_snap["macro_atlas"] = daily_arc.get("macro_atlas") or facts_now.get("macro_atlas")
        q_doc["visual_snapshot"] = quarterly_engine.build_visual_snapshot(
            q_doc, qf_snap, b_bars, merged_fds,
            ratesens_doc=rs_doc, fred_map=fred_map, estimates_map=est_hist.get("items") or {}, asof=snap_asof,
        )
        save_json(q_path, q_doc)

    if do_lock:
        # 기준일 = 3단계 잠금일의 market_date 종가, published_at = 잠금/발행 시각(KST)
        lock_ts = (
            lock_asof
            or dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="seconds")
        )
        meta["published_at"] = str(lock_ts)
        if not meta.get("lock_sha256"):
            meta["lock_sha256"] = quarterly_engine.compute_lock_sha256(q_doc)
        meta["status"] = "locked"
        save_json(q_path, q_doc)
        print(f"  [잠금 완료] published_at={meta['published_at']} | lock_sha256={meta['lock_sha256'][:16]}...")

    if existing_ap and existing_ap.get("quarter") == quarter and existing_ap.get("revision") == meta.get("revision", "v1"):
        ap = copy.deepcopy(existing_ap)
        ap["lock_sha256"] = meta.get("lock_sha256")
        ap["status"] = meta.get("status", "draft")
        ap["published_at"] = meta.get("published_at")
        if do_lock and meta.get("published_at") and ap.get("probability_history"):
            ap["probability_history"][0]["date"] = str(meta["published_at"])[:10]
        if enable_link:
            ap["enabled"] = True
    else:
        ap = quarterly_engine.init_active_playbook(q_doc, enabled=enable_link)

    # 장부 등록: 4갈래 AUTO·EVENT + 큰 예측 3개(source·definition) + 해부 폐기선(PANW·FTNT 2단계)
    registry = quarterly_engine.build_quarterly_registry(q_doc)
    ap["registry"] = registry
    if meta.get("superseded"):
        pm_init = quarterly_engine.ensure_spy_in_price_map(claims_grader.load_price_map(bundle_path, facts_now), facts_now, bundle_path)
        fm_init = quarterly_engine.load_fred_map(facts_now, bundle_path)
        md_init = str(meta.get("asof") or meta.get("draft_asof") or facts_now.get("market_date") or dt.date.today().isoformat())[:10]
        ap["superseded_results"] = quarterly_engine.evaluate_superseded_v1(q_doc, ap, pm_init, fm_init, md_init)

    save_json(ap_path, ap)
    if os.path.exists(LEDGER_PATH):
        ledger_reg = load_json(LEDGER_PATH, {"version": 3, "theses": [], "claims": [], "active": []})
        ledger_reg["quarterly_registry"] = registry
        save_json(LEDGER_PATH, ledger_reg)
    entries = upsert_quarterly_dates(quarterly_dir, quarter, q_doc)

    synced = False
    if not no_bundle:
        synced = sync_bundle_quarterly(bundle_path, quarterly_dir, active_playbook=ap)

    print(
        f"QUARTERLY UPDATED ({quarter}, rev={meta.get('revision', 'v1')}, status={meta.get('status', 'draft')}): "
        f"enabled={ap.get('enabled')} | lock={str(ap.get('lock_sha256') or 'none')[:12]} | "
        f"archive={len(entries)}건 | bundle_sync={synced}"
    )
    return True


def main():
    parser = argparse.ArgumentParser(description="Curve Report v2.2 시나리오·가설 장부 자동 갱신기")
    parser.add_argument("--mode", choices=["daily", "weekly", "quarterly"], default="daily", help="실행 모드 (daily, weekly 또는 quarterly)")
    parser.add_argument("--asof", type=str, default=None, help="주간 모드 기준일 (YYYY-MM-DD)")
    parser.add_argument("--quarter", type=str, default=None, help="분기 모드 대상 분기 (예: TEST-Q0, 2027-Q1)")
    parser.add_argument("--quarterly-dir", type=str, default=QUARTERLY_DIR, help="분기 디렉터리 경로 (기본: data/quarterly)")
    parser.add_argument("--checks-quarterly", type=str, default=CHECKS_Q_PATH, help="분기 검사 JSON 경로")
    parser.add_argument("--lock", action="store_true", help="3단계 승인 시 조건 잠금(lock_sha256 기록)")
    parser.add_argument("--enable-link", action="store_true", help="3단계 승인 시 데일리·주간 연동 및 배지 활성화")
    parser.add_argument("--simulate", action="store_true", help="배타성·박스 휩쏘·채점 누적 통합 시뮬레이션 실행")
    parser.add_argument("--no-bundle", action="store_true", help="sample_bundle.js 동기화 생략")
    parser.add_argument("--offline", action="store_true", help="누락 티커 네트워크 보충 수집 생략")
    parser.add_argument("--claims-dry-run", action="store_true", help="핵심 주장 기계 채점·쉬운 주장(z) 표만 출력 (파일은 하나도 안 바꿈)")
    parser.add_argument("--override-checks", type=str, default=None, help="검사 불합격이어도 발행 — 사용자가 대화에서 직접 지시할 때만. 사유를 적어요 (에이전트 스스로 사용 금지)")
    parser.add_argument("--weekly-quarterly-review", type=str, default=None, help="주간 분기 재채점 JSON 경로 (미지정 시 data/weekly/quarterly_review_<asof>.json 탐색)")
    parser.add_argument("--skip-missed", action="store_true", help="사각지대 장부(missed.py) 기록 생략 (안전·바이트 동일성 시험용)")
    parser.add_argument("--skip-flowlog", action="store_true", help="단기 수급 기록(flow_log.py) 생략 (안전·바이트 동일성 시험용)")
    args = parser.parse_args()

    if args.simulate:
        run_simulation()
        return
    if args.claims_dry_run:
        claims_dry_run()
        return
    if args.mode == "quarterly":
        quarter = args.quarter
        if not quarter:
            print("[오류] --mode quarterly에는 --quarter <YYYY-Qn>가 필요해요.", file=sys.stderr)
            sys.exit(1)
        ok = run_quarterly_update(
            quarter=quarter,
            quarterly_dir=args.quarterly_dir,
            checks_q_path=args.checks_quarterly,
            bundle_path=BUNDLE_PATH,
            do_lock=args.lock,
            enable_link=args.enable_link,
            no_bundle=args.no_bundle,
            lock_asof=args.asof,
        )
        sys.exit(0 if ok else 2)

    if args.mode == "daily":
        # 문지기는 어떤 파일도 쓰기 전에 (2026-12-12 · 4단계)
        ok, gate_msg = checks_gate(load_json(FACTS_PATH, {}), args.override_checks)
        print(f"[검사 문지기] {gate_msg}")
        if not ok:
            print("[중단] Python 검사(check_report.py)가 통과하지 않아 장부·보관본·번들을 하나도 쓰지 않았어요. 전날 리포트가 그대로 남아요. 배포(git push)도 하지 마세요.", file=sys.stderr)
            sys.exit(2)

    bootstrap_from_legacy(LEDGER_PATH, ARCHIVE_PATH, LEGACY_LEDGER)
    ledger_doc = load_json(LEDGER_PATH, {"version": 3, "theses": [], "claims": [], "active": []})
    archive_doc = load_json(ARCHIVE_PATH, {"version": 3, "archived": [], "archived_theses": []})

    if args.mode == "weekly":
        weekly_dir = os.path.join(DATA_DIR, "weekly")
        asof = args.asof
        if not asof and os.path.isdir(weekly_dir):
            cand = sorted([f[6:-5] for f in os.listdir(weekly_dir) if f.startswith("facts_") and f.endswith(".json")], reverse=True)
            asof = cand[0] if cand else dt.date.today().isoformat()
        asof = asof or dt.date.today().isoformat()

        w_judge_path = os.path.join(weekly_dir, f"judge_{asof}.json")
        w_facts_path = os.path.join(weekly_dir, f"facts_{asof}.json")
        w_report_path = os.path.join(weekly_dir, f"{asof}.json")

        neon_doc = load_json(w_judge_path, None) or load_json(NEON_PATH, {})
        if not neon_doc.get("asof"):
            neon_doc["asof"] = asof
        facts_doc = load_json(w_facts_path, None) or load_json(FACTS_PATH, {})
        # 주간 facts.json의 ledger_review.box_events를 line_hits 형태로 연결 가능하게 보강
        if not facts_doc.get("line_hits") and (facts_doc.get("ledger_review") or {}).get("box_events"):
            facts_doc = dict(facts_doc)
            facts_doc["line_hits"] = [
                {
                    "line_id": b["line_id"], "ticker": b["ticker"], "role": b.get("role"),
                    "thesis_id": b.get("thesis_id"), "box_state": b.get("latest_state"),
                    "status": b.get("latest_status"),
                }
                for b in facts_doc["ledger_review"]["box_events"]
            ]

        stats = apply_stress_tests(ledger_doc, archive_doc, neon_doc, facts_doc)

        # 주간 핵심 예측(weekly_predictions) 자동 채점 + 중복 방지·조기 오답 병합
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        import collect_weekly as cw

        # 번들 시세 + facts 보충 시세로 자동 채점용 시세 맵 구성
        grade_bars = {}
        if os.path.exists(BUNDLE_PATH):
            b_raw = open(BUNDLE_PATH, "r", encoding="utf-8").read()
            bm = re.search(r"window\.CR_SAMPLE\s*=\s*(\{.*\})\s*;?\s*$", b_raw, re.S)
            if bm:
                grade_bars = dict(json.loads(bm.group(1)).get("BARS", {}))
        for sym, nb in (facts_doc.get("bars") or {}).items():
            if nb:
                grade_bars[sym] = nb

        report_doc = load_json(w_report_path, {}) if os.path.exists(w_report_path) else {}
        incoming_wp = report_doc.get("weekly_predictions") or neon_doc.get("weekly_predictions") or []

        existing_wp = ledger_doc.setdefault("weekly_predictions", [])
        graded_wp, wp_sc = cw.grade_weekly_predictions(existing_wp, grade_bars, facts_doc.get("macro_atlas"), asof)
        merged_wp = cw.merge_weekly_predictions(graded_wp, incoming_wp, asof)
        merged_wp, wp_sc = cw.grade_weekly_predictions(merged_wp, grade_bars, facts_doc.get("macro_atlas"), asof)
        ledger_doc["weekly_predictions"] = merged_wp
        ledger_doc["weekly_prediction_scorecard"] = wp_sc

        ledger_doc["last_weekly_asof"] = asof

        # 주간 → 데일리 넘김 저장(2026-12-14 · 가-1·3-3·3-4): 새 판이 '지금 후보'를 통째로 교체. 블록이 없으면 예측만 있는 넘김.
        # 같은 종목은 기록 하나를 이어 쓰고, 깨짐선을 낮춰 다시 올리면 새 근거가 있어야 해요. 실패해도 주간 발행은 계속.
        try:
            import handoff as ho_mod
            ho_doc = load_json(ho_mod.HANDOFF_PATH, None)
            raw_h = report_doc.get("weekly_handoff")
            if isinstance(raw_h, dict):
                raw_h = dict(raw_h)
                raw_h.setdefault("asof", asof)
                raw_h.setdefault("valid_until", (dt.date.fromisoformat(asof) + dt.timedelta(days=7)).isoformat())
                lines_h = load_json(os.path.join(DATA_DIR, "lines.json"), {}) or {}
                b_uni = {}
                if os.path.exists(BUNDLE_PATH):
                    bm_h = re.search(r"window\.CR_SAMPLE\s*=\s*(\{.*\})\s*;?\s*$", open(BUNDLE_PATH, "r", encoding="utf-8").read(), re.S)
                    b_uni = (json.loads(bm_h.group(1)).get("UNIVERSE") or {}) if bm_h else {}
                norm_h, h_warns = ho_mod.normalize_handoff(raw_h, ledger=ledger_doc, line_ids={l.get("id") for l in lines_h.get("lines") or []},
                                                           universe=b_uni, bars_map=grade_bars or None)
            else:
                norm_h, h_warns = ho_mod.auto_predictions_only(ledger_doc, asof), []
            if norm_h:
                ho_doc, h_warns = ho_mod.apply_handoff(ho_doc, norm_h, h_warns)
                save_json(ho_mod.HANDOFF_PATH, ho_doc)
                print(f"  [넘김] {norm_h.get('kind')}({asof}) 저장 · 예측 {len(norm_h.get('predictions') or [])} · 후보 {len(norm_h.get('candidates') or [])} · 업종 {len(norm_h.get('sectors') or [])} · 경고 {len(h_warns)}건")
                for w in h_warns:
                    print(f"    [넘김 경고] {w}")
        except Exception as e:
            print(f"  [경고 · 넘김 저장 건너뜀 — 주간 발행 계속] {e}", file=sys.stderr)

        # 단기 수급 기록 재료 분류(나-5): 주간 판정관 flow_material을 flow_log.json 그 행에 붙인다(본문 밖 · 실패해도 계속)
        try:
            import flow_log as fl_mod
            n_fm = fl_mod.attach_material(neon_doc.get("flow_material") or [], path=os.environ.get("CR_FLOWLOG_PATH") or fl_mod.FLOWLOG_PATH)
            if n_fm:
                print(f"  [수급 기록] 재료 분류 {n_fm}건을 붙였어요")
        except Exception as e:
            print(f"  [경고 · 수급 기록 재료 분류 붙이기 건너뜀] {e}", file=sys.stderr)

        # 7-2 주간 분기 연동 (enabled=True이고 quarterly_review가 있을 때 확률 재채점·EVENT 채점·합리화 경보 검증)
        ap_w = load_json(ACTIVE_PLAYBOOK_PATH, None)
        if isinstance(ap_w, dict) and ap_w.get("enabled") is True and ap_w.get("quarter"):
            q_w_path = os.path.join(QUARTERLY_DIR, f"{ap_w['quarter']}.json")
            q_w_doc = load_json(q_w_path, None)
            if q_w_doc:
                l_ok, l_msg = quarterly_engine.verify_lock_integrity(q_w_doc, ap_w)
                if not l_ok:
                    print(f"[중단] 분기 잠금 무결성 위반: {l_msg}", file=sys.stderr)
                    sys.exit(2)
                w_rev_path = args.weekly_quarterly_review or os.path.join(weekly_dir, f"quarterly_review_{asof}.json")
                if os.path.exists(w_rev_path):
                    w_rev_doc = load_json(w_rev_path, {})
                    ok_w, errs_w, ap_w_new = quarterly_engine.apply_weekly_quarterly_update(
                        q_w_doc, ap_w, w_rev_doc, asof, ledger_claims=ledger_doc.get("claims")
                    )
                    if not ok_w:
                        print("[중단] 주간 분기 재채점 검사 불합격: " + " · ".join(errs_w), file=sys.stderr)
                        sys.exit(2)
                    save_json(ACTIVE_PLAYBOOK_PATH, ap_w_new)

        save_json(LEDGER_PATH, ledger_doc)
        save_json(ARCHIVE_PATH, archive_doc)

        dates_entries = []
        if os.path.exists(w_report_path):
            dates_entries = upsert_weekly_dates(weekly_dir, asof, report_doc)

        synced_l = False
        synced_w = False
        if not args.no_bundle:
            synced_l = sync_bundle_ledger(BUNDLE_PATH, ledger_doc, archive_doc, None)
            synced_w = sync_bundle_weekly(
                BUNDLE_PATH,
                weekly_dir,
                asof=asof,
                facts_doc=facts_doc,
                allow_fetch=(not args.offline),
            )
            if not args.offline and os.path.exists(BUNDLE_PATH):
                try:
                    import collect as daily_collect
                    b_raw2 = open(BUNDLE_PATH, "r", encoding="utf-8").read()
                    bm2 = re.search(r"window\.CR_SAMPLE\s*=\s*(\{.*\})\s*;?\s*$", b_raw2, re.S)
                    if bm2:
                        b_obj2 = json.loads(bm2.group(1))
                        daily_collect.sync_workbench_bars_4y(
                            b_obj2.get("UNIVERSE", {}),
                            fallback_bars=b_obj2.get("BARS", {}),
                            only_missing=True,
                        )
                except Exception:
                    pass

        ex = stats["exclusivity"]
        sc = stats["scorecard"]
        print(
            f"WEEKLY LEDGER UPDATED ({asof}): "
            f"시나리오 {len(ledger_doc['theses'])}개(MAIN {ex['active_main']}/SUB {ex['active_sub']}, 배타={'PASS' if ex['passed'] else 'FAIL'}) | "
            f"주장 채점 {sc['graded']}건 | 주간예측 채점 {wp_sc['graded']}/{wp_sc['total']}건 | "
            f"주차 목록 {len(dates_entries)}건 | bundle_ledger={synced_l}, bundle_weekly={synced_w}"
        )
        for w in stats["warnings"]:
            print(f"  [경고] {w}")
        return

    neon_doc = load_json(NEON_PATH, {})
    facts_doc = load_json(FACTS_PATH, {})
    narr_doc = load_json(os.path.join(DATA_DIR, "narr.json"), None)
    audit_doc = load_json(os.path.join(DATA_DIR, "audit.json"), None)

    if args.override_checks:
        audit_doc = dict(audit_doc or {})
        audit_doc["override"] = {"reason": args.override_checks, "gate": gate_msg, "at": dt.datetime.now().isoformat(timespec="seconds")}

    stats = apply_stress_tests(ledger_doc, archive_doc, neon_doc, facts_doc)

    # 7-1 분기 전망 매일 연동 (active_playbook.json의 enabled=True일 때만 동작 — 1·2단계에서는 완전히 꺼짐)
    # 사각지대 관찰 보호: 데일리 필터·점수·후보·본문 서술·theses 전제는 건드리지 않아요.
    ap_live = load_json(ACTIVE_PLAYBOOK_PATH, None)
    quarterly_daily_line = None
    if isinstance(ap_live, dict) and ap_live.get("enabled") is True and ap_live.get("quarter"):
        q_live_path = os.path.join(QUARTERLY_DIR, f"{ap_live['quarter']}.json")
        q_live_doc = load_json(q_live_path, None)
        if q_live_doc:
            l_ok, l_msg = quarterly_engine.verify_lock_integrity(q_live_doc, ap_live)
            if not l_ok:
                print(f"[중단] 분기 잠금 무결성 위반: {l_msg}", file=sys.stderr)
                sys.exit(2)
            md_q = facts_doc.get("market_date") or dt.date.today().isoformat()
            pm_q = quarterly_engine.ensure_spy_in_price_map(claims_grader.load_price_map(BUNDLE_PATH, facts_doc), facts_doc, BUNDLE_PATH)
            fm_q = quarterly_engine.load_fred_map(facts_doc, BUNDLE_PATH)
            ap_updated = quarterly_engine.evaluate_quarterly_daily(q_live_doc, ap_live, pm_q, md_q, fred_map=fm_q)
            save_json(ACTIVE_PLAYBOOK_PATH, ap_updated)
            quarterly_daily_line = ap_updated.get("daily_score_line")

    moved = retire_legacy_predictions(facts_doc, archive_doc, claims_grader.load_price_map(BUNDLE_PATH, facts_doc))
    if moved:
        save_json(FACTS_PATH, facts_doc)
        print(f"  [정리] 이사 전 예측 {moved}건을 채점해 ledger_archive.json(legacy_predictions)으로 옮기고 facts에서 뺐어요")
    save_json(LEDGER_PATH, ledger_doc)
    save_json(ARCHIVE_PATH, archive_doc)

    # 데일리 closing.prediction_note는 글쓴이가 쓰지 않고 Python 성적표 한 줄로 채워요 (2026-12-14)
    if isinstance(narr_doc, dict):
        sc_now = ledger_doc.get("scorecard") or {}
        tot_c = int(sc_now.get("total") or 0)
        grd_c = int(sc_now.get("graded") or 0)
        if tot_c == 0:
            py_pnote = "12/15부터 새로 세요 · 낸 예측 0건 · 첫 채점은 만기 뒤"
        elif grd_c == 0:
            py_pnote = f"12/15부터 낸 예측 {tot_c}건 · 첫 채점은 만기 뒤"
        else:
            py_pnote = sc_now.get("label") or f"채점 완료 {grd_c}건"
        narr_doc.setdefault("closing", {})["prediction_note"] = py_pnote
        save_json(os.path.join(DATA_DIR, "narr.json"), narr_doc)

    archived_asof, daily_entries = save_daily_archive(
        DAILY_DIR, facts_doc, narr_doc, audit_doc, neon_doc=neon_doc, quarterly_daily_line=quarterly_daily_line
    )
    if archived_asof and narr_doc and narr_doc.get("asof") != archived_asof:
        narr_doc["asof"] = archived_asof
        save_json(os.path.join(DATA_DIR, "narr.json"), narr_doc)

    synced = False
    synced_daily = False
    if not args.no_bundle:
        synced = sync_bundle_ledger(BUNDLE_PATH, ledger_doc, archive_doc, neon_doc)
        synced_daily = sync_bundle_daily(BUNDLE_PATH, DAILY_DIR)

    # 1회성 data_fix_note 소비 처리: 다음 데일리 1회 발행이 끝나면 consumed=True로 잠가 그 뒤 날짜에는 넘기지 않아요.
    fix_note_path = os.path.join(DATA_DIR, "pending_data_fix_note.json")
    if os.path.exists(fix_note_path):
        fn_doc = load_json(fix_note_path, None)
        if isinstance(fn_doc, dict) and not fn_doc.get("consumed"):
            fn_doc["consumed"] = True
            fn_doc["consumed_on"] = archived_asof or ledger_doc.get("updated")
            fn_doc["consumed_at"] = dt.datetime.now().isoformat(timespec="seconds")
            save_json(fix_note_path, fn_doc)
            print(f"  [안내] 1회성 data_fix_note 소비 완료 ({fn_doc['consumed_on']}) — 다음 날부터는 전달하지 않아요")

    ex = stats["exclusivity"]
    sc = stats["scorecard"]
    print(
        f"LEDGER v3 UPDATED ({ledger_doc.get('updated')}): "
        f"시나리오 {len(ledger_doc['theses'])}개(MAIN {ex['active_main']}/SUB {ex['active_sub']}, 배타검사={'PASS' if ex['passed'] else 'FAIL'}) | "
        f"주장 채점 {sc['graded']}건(적중 {sc['hit']}·휩쏘방어 {sc['whipsaw_defended']}·철회 {sc['wrong_invalidated']}) · {sc.get('label', '')} | "
        f"세부가설 {len(ledger_doc['active'])}개/아카이브 {len(archive_doc['archived'])}개 | "
        f"데일리보관 {len(daily_entries)}건({archived_asof}) | bundle_sync={synced}, daily_sync={synced_daily}"
    )
    for w in stats["warnings"]:
        print(f"  [경고] {w}")

    # 2-1 사각지대 장부 기록 (코드 전용 · 토큰 0 · update_ledger 성공 뒤, git 배포 전)
    # 실패해도 발행을 절대 막지 않으며, 데일리 보관본·장부·sample_bundle.js에는 일절 영향을 주지 않아요.
    bs_res = None
    if not args.skip_missed:
        try:
            sys.path.insert(0, os.path.join(ROOT, "scripts"))
            import missed as blindspot_mod
            bs_path = os.environ.get("CR_BLINDSPOT_PATH") or blindspot_mod.BLINDSPOT_PATH
            force_err = os.environ.get("CR_MISSED_FAIL_TEST") == "1"
            bs_res = blindspot_mod.safe_record_daily(
                market_date=archived_asof or facts_doc.get("market_date"),
                blindspot_path=bs_path,
                facts_doc=facts_doc,
                ledger_doc=ledger_doc,
                allow_network=(not args.offline),
                force_error=force_err,
            )
            if bs_res.get("ok"):
                rec = bs_res.get("record") or {}
                print(
                    f"  [사각지대 장부] {rec.get('market_date')} 기록 완료 "
                    f"(선정 {len(rec.get('top_winners') or [])}종 · stale={rec.get('scanner_stale')})"
                )
        except Exception as e:
            print(f"  [경고 · 사각지대 장부 호출 예외 무시 — 발행 계속] {e}", file=sys.stderr)

    # 단기 수급 기록(2026-12-14 · 나-2 · 코드 전용 · 토큰 0 · missed.py와 같은 자리): 실패해도 발행을 절대 막지 않아요.
    # data/flow_log.json 하나만 써요(데일리 본문·판정관 자료·화면 묶음에는 넘기지 않음).
    if not args.skip_flowlog:
        try:
            sys.path.insert(0, os.path.join(ROOT, "scripts"))
            import flow_log as fl_mod
            fl_res = fl_mod.safe_record_daily(
                market_date=archived_asof or facts_doc.get("market_date"),
                flowlog_path=os.environ.get("CR_FLOWLOG_PATH") or fl_mod.FLOWLOG_PATH,
                facts_doc=facts_doc,
                liq_rows=(bs_res or {}).get("liq_rows"),
                spy_bars=(bs_res or {}).get("spy_bars"),
                allow_network=(not args.offline),
                force_error=os.environ.get("CR_FLOWLOG_FAIL_TEST") == "1",
            )
            if fl_res.get("ok"):
                rec = fl_res.get("record") or {}
                print(f"  [수급 기록] {rec.get('market_date')} 기록 완료 (고른 종목 {len(rec.get('picks') or [])} · 뒤따라 채운 기록 {fl_res.get('updated_rows', 0)} · stale={rec.get('scanner_stale')})")
        except Exception as e:
            print(f"  [경고 · 수급 기록 호출 예외 무시 — 발행 계속] {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
