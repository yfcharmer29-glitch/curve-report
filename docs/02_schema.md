# 02. 데이터 구조(스키마) 정의

> 스키마(Schema) = **데이터 서랍장의 칸 이름표**예요. 모든 에이전트는 이 칸 이름 그대로 읽고 써요.

## 파일 한눈에 보기

| 파일 | 누가 쓰나 | 누가 읽나 | 내용 |
|---|---|---|---|
| `data/lines.json` | 사용자(차트 작업대) | 수집·계산관 | 사용자가 그은 선·박스·각주 |
| `data/portfolio.json` | 사용자(예전에 직접 적은 것) | 수집·계산관 | 보유 종목, 평단가. 지금은 토스에서 읽어요(이 문서 끝의 `pc.json`) |
| `data/facts.json` | 수집·계산관(Python) | 모두 | **확정 숫자**. AI 계산 금지 |
| `data/neon_judge.json` | 팩트·판정·도식관 | 집필가, 감사관, 장부갱신 | 뉴스 검증, 스트레스 테스트, 판정, 강한 의견 |
| `data/ledger.json` | 장부 갱신기(`update_ledger.py`) | 판정관, 웹앱 | 활성 가설 장부 (8~12개 유지, 반박·상태 이력 누적) |
| `data/ledger_archive.json` | 장부 갱신기(`update_ledger.py`) | 웹앱 | 훼손·폐기되어 교체된 가설 보관함 (삭제 금지) |
| `data/narr.json` | 단독 집필가 | 감사관, 웹앱 | 최신 데일리 리포트 본문 문장 (`story_blocks`) |
| `data/daily/<날짜>.json` | 장부 갱신기(`update_ledger.py`) | 웹앱 | 날짜별 데일리 리포트 영구 보관함 (`data/daily/dates.json` 색인 포함) |
| `data/audit.json` | 독립 감사관 | 웹앱 | 검수 결과, 4단계 요약표 |

> 프로토타입(시험판)에서는 브라우저가 파일을 바로 못 읽어서, 위 내용을 `app/data/sample_bundle.js` 한 파일에 묶어 넣었어요. 2단계에서 진짜 JSON 파일 읽기로 바꿔요.

---

## 1. `lines.json` — 사용자 차트 선

```json
{
  "version": 2,
  "updated_at": "2026-12-03T09:00:00+09:00",
  "lines": [
    {
      "id": "ln_8f2a",
      "ticker": "NVDA",
      "type": "hline",
      "role": "가설무효",
      "note": "여기 종가 이탈하면 AI 랠리 가설 폐기",
      "price": 168.5,
      "created_at": "2026-12-01"
    },
    {
      "id": "ln_91bc",
      "ticker": "NVDA",
      "type": "trend",
      "role": "가설검증",
      "note": "11월 저점 잇는 상승 추세선",
      "p1": { "time": "2026-10-20", "price": 160.0 },
      "p2": { "time": "2026-11-20", "price": 172.0 },
      "extend": true
    },
    {
      "id": "ln_tri01",
      "ticker": "NQ=F",
      "type": "triangle",
      "role": "convergence",
      "color": "#2962FF",
      "thesis_id": "TH_MAIN_CYBER",
      "description": "4월 고점부터 이어진 하락 추세와 바닥 지지가 맞물리는 삼각수렴. 상단 돌파 시 AI 보안주 재가속 확인, 하단 깨면 횡보 연장",
      "note": "4월 고점 하락 추세와 바닥 지지 삼각수렴",
      "whipsaw_rule": "장중 이탈 후 당일 복귀는 휩쏘, 2일 연속 종가 이탈 시 무효",
      "points": [
        { "time": "2026-10-15", "price": 27600.0 },
        { "time": "2026-11-02", "price": 25800.0 },
        { "time": "2026-12-12", "price": 26900.0 }
      ]
    }
  ]
}
```

| 칸 | 뜻 | 값 |
|---|---|---|
| `type` | 도형 종류 | `hline`(수평선) · `trend`(추세선) · `ray`(연장 사선) · `channel`(평행 채널) · `channel2`(이중 채널) · `zone`(구간 박스) · **`triangle`(3클릭 삼각형)** · `fib`(피보나치) · `fibext`(피보 확장) |
| `shape` | 선 모양 (2026-12-14 새 칸) | `line`(선) · `box`(박스/매물대) · `channel`(채널) · `converge`(수렴) · `target`(목표) · `ma`(이동평균). 지지/저항은 고르지 않고 기계(`scripts/line_judge.py`)가 가격 위치로 매일 정해요 |
| `view` | 내 관점 (2026-12-14 새 칸) | `long`(롱) · `short`(숏) · `any`(방향 무관 · 수렴→발산) · `neutral`(지표 — 좋다/나쁘다 고정 금지) |
| `exit` | 철회선 여부 (2026-12-14 새 칸) | `true`면 관점 반대쪽으로 확정 이탈 = `관점 끝`(`meaning: "end"`). `any`·`neutral`에선 숨김 |
| `confirm_days` | 확정 종가 횟수 (2026-12-14 새 칸) | `1`~`3` (기본 `2`) |
| `group_id` / `group_kind` / `group_view` / `group_name` | 두 사선 묶음 (2026-12-14 새 칸) | 같은 종목 사선 2개를 수렴(`converge`)·채널(`channel`)·확산(`broaden`) 한 도형으로 묶을 때 두 선에 같은 값 저장 |
| `legacy_role` / `role` | 옛 역할 (보존 전용) | 기존 선의 옛 역할 기록(`needs_review: true`, `review: {confidence, why}`로 사용자 확인 대기) |
| `color` | 선 색상 | 기본값 **TradingView 블루 `#2962FF`** (채움 `rgba(41,98,255,0.12)`, 선 두께 `2px`) |
| `description` | 메모 | 왜 여기에 그었는지, 주봉에서 그었는지 원문 기록 → `chart_line_signals`에 전달 |
| `points` | 삼각형 꼭짓점 3개 | `triangle` 전용: `[{ time, price }, { time, price }, { time, price }]` |
| `thesis_id` | 연결 시나리오 ID (선택) | 예: `TH_MAIN_CYBER` (빈 값이면 일반 선) |
| `note` | 1줄 요약 각주 | 하위 호환용 요약 (`description` 앞부분 자동 동기화) |
| `whipsaw_rule` | 예전 규칙 메모 (읽기 전용 보존) | 옛 선의 휩쏘 규칙 원문 |
| `extend` | 오른쪽으로 연장 | `true`면 오늘까지 이어서 계산 |

**단일 판정기(`scripts/line_judge.py`) 출력 (`facts.json`):**
- `chart_line_signals[]`: 선·묶음마다 `{line_id, ticker, shape, shape_ko, view, exit, group_id, is_group, member_ids, state, state_ko, since, event_today, side_now, acting_as, flip, touches, volume, meaning, meaning_ko, level 또는 upper/lower, position_pct, distance_pct, direction, memo, needs_review, confidence}`
- `line_group_problems[]`: 짝이 지워지는 등 깨진 묶음 경고(`{group_id, member_ids, reason}`)
- `lines_today[]`: 오늘 일어난 일 상위 5종목(`needs_review && confidence=="low"` 제외) `[{ticker, line_ids:[...], verdicts:[...]}]`
- `indicator_links`: `lines_today`에 포함된 지표 선(`view=="neutral"`)의 최근 60거래일 상관(`co_move`: `together`, `opposite`, `macro_together`, `macro_opposite`)

**사선 오늘 가격 계산법:** 두 점 사이를 **거래일 순번** 기준으로 직선 연장해요.
`오늘 선 가격 = p1.price + (p2.price − p1.price) × (오늘 순번 − p1 순번) ÷ (p2 순번 − p1 순번)`

---

## 2. `portfolio.json` — 내 포트폴리오

```json
{
  "holdings": [
    { "ticker": "NVDA", "shares": 10, "avg_price": 150.0, "take_profit": 210.0, "memo": "AI 주력" }
  ]
}
```

---

## 3. `facts.json` — 확정 숫자 (Python 전용)

```json
{
  "date": "2026-12-03",
  "macro": {
    "us2y":   { "value": 3.62, "chg_5d_bp": -8, "state": "완화" },
    "hy_oas": { "value": 3.05, "chg_5d_bp": 12, "state": "주의" },
    "rrp":    { "value_bn": 82, "display": "잔액 소진(해석 제외)" },
    "smh":    { "close": 312.4, "above_200d": true },
    "copper": { "close": 5.12, "chg_20d_pct": 4.1 },
    "inflection": { "triggered": false, "reasons": [] }
  },
  "macro_atlas": {
    "asof": "2026-12-03",
    "items": [
      {
        "id": "us02y", "axis": "rate", "name": "미 2년물 금리",
        "value": 4.84, "unit": "%", "dec": 2,
        "chg_1m": 0.19, "chg_1m_unit": "%p", "pos_3m_pct": 92,
        "tone": "down",
        "sub_label": "기준", "sub_value": "연준 정책금리 선행",
        "chart_sym": "US02Y",
        "history": [{ "t": "2026-09-02", "v": 4.41 }, { "t": "2026-12-01", "v": 4.84 }]
      }
    ]
  },
  "signals": [
    { "key": "rate",   "label": "돈값",  "light": "green" },
    { "key": "credit", "label": "신용",  "light": "yellow" },
    { "key": "flow",   "label": "수급",  "light": "green" },
    { "key": "order",  "label": "주문",  "light": "green" }
  ],
  "track_d_candidates": [
    {
      "ticker": "ANT", "track": "D_IPO_VOLUME", "dv_rank": 3,
      "market_cap_bn": 1684.2, "dollar_vol_bn": 23.88,
      "track_d_reason": "상장 1년 미만(200일/50일선 부재) + 재무 이력 누락 · 거래대금 #3"
    }
  ],
  "ipo_metrics": {
    "ANT": {
      "ipo_date": "2026-11-19", "bars_count": 11, "first_day_close": 97.17,
      "chg_from_first_day_pct": 29.67, "post_ipo_high": 128.3, "drawdown_from_post_ipo_high_pct": -1.79,
      "ma5": 118.4, "ma10": 112.2, "ma20": 111.5, "avg_daily_dollar_vol_usd_bn": 29.52
    }
  }
```

### 3-A. 동인 지도 (`facts.drivers_today` · `scripts/drivers.py` · 2026-12-14)
- 지도: `data/quarterly/<quarter>_drivers.json`(분기 잠금과 별개 · 다리 `legs[]`·`status_rules`·`wobble_rule`·`pullback_rules`·`show_rules`). 꺾임 숫자는 분기 파일의 켜기 조건을 그대로 읽는다. 숫자 칸은 모두 `{"value", "reason_kind", "reason"}`(근거 없는 숫자는 넣지 않음 · 보완 2장).
  - `wobble_rule.typical_month["<지표>|<below|above>"]`: '보통 한 달 움직임' = 지난 3년 20거래일(ICSA는 4주) 변화 중 나쁜 방향 상위 20% 경계(`history` · `docs/reports/dongin_20261214/qa_typical_month.py`). 흔들림 = 꺾임 조건 지표 하나라도 남은 거리 ≤ 1개 또는 최근 20거래일 나쁜 변화 ≥ 1개.
  - `status_rules.RATES.condition_events`: 위쪽 경계 없음. 2년물 올해 최고 자리 돌파는 사건으로만 기록(상태는 버팀).
- 상태 이력: `data/drivers_state.json` `{"quarter", "entries": [{"market_date", "status": {다리: hold|wobble|break}, "flags_daily": [], "flags_weekly": [], "news_flags": []}]}` (데일리 collect만 씀 · 재현·오프라인 모드는 안 씀)
- `facts.drivers_today`(데일리): `{asof, status: {다리: {name, short, tier, status, status_kr, mark, prev_status, prev_source(이력|계산(직전 거래일)), changed, reasons[], distance_to_break[{label, target, level, direction, current, asof, triggered, distance, typical_month, typical_unit, distance_months, change_20d_adverse, change_months, near, moved}], condition_events[], break_combine(하나라도|모두), break_distance_months(하나라도=가장 가까운 지표 · 모두=가장 먼 지표), news_applied{}}}
  - 흔들림(3차 결정 2장): '하나라도' 다리는 지표 하나만 다가가도, '모두' 다리는 모든 지표가 같이 다가갈 때만. `weakest_leg` = 상태(꺾임>흔들림>버팀) → 같으면 `break_distance_months`가 짧은 쪽. 서로 다른 지표의 거리 비교·순위는 '보통 한 달 움직임' 단위로만 한다., status_line, weakest_leg, pullbacks[], events_today[], candidates[], rule}`
  - `pullbacks[]`: `{ticker, leg, role, r5, r20, ex_spy_5d, sector_etf, sector_r5, sector_ratio, volume_mult_today, panic_fingerprint, explained_by[], classification: live_pullback|suspect_stock|none, why, needs_judge[]}`
  - `candidates[]`(최대 2개 · 빈 배열이면 데일리에 동인 이야기 없음): `{id, kind: leg|pullback|event, leg, leg_name, status, status_kr, conds[1|3|4], triggers[], readings[]}` (조건 2는 보완 2장으로 조건 1에 흡수)
  - 분기 갈래 이름·확률은 넣지 않는다(판정관·글쓴이 독립 판단).
- 주간 `facts_<asof>.json`의 `drivers_week`: `{week_start, week_end, days_recorded, changes[{date, leg, from, to}], status_end, status_line, weakest_leg, status_now, legs[]}`
- 판정관(`neon_judge.json`): `pullback_verdicts[{ticker, python_classification, verdict, reason_kind: leg_hit|burden|transient|not_found, reason, source_url, falsifier, burden_ends}]`, `leg_news_flags[{leg, kind: wobble|break, topic, source_url, source_tier, weekly_confirmed}]`
- 글(`narr.json`): 동인 문단은 `story_blocks`의 `paragraph`에 `driver_ref`(후보 id)와 하락 판독이면 `falsifier`를 단다. 주간은 `driver_ref: "WEEK"` + `status_line`.
- 주간 분기 재채점(`quarterly_review_<asof>.json`): 확률을 옮기면 `moved_by_leg: {leg, why}` 필수(없으면 검사 경고).

### 3-B. 동적 종목 역할 판정 (`stock_role_judgments[]` & `role_changes[]`)
판정관(`2_judge.md`)이 매 발행마다 데이터와 논리로 재판정해 `neon_judge.json`과 `ledger.json`에 저장해요:
```json
{
  "symbol": "ANT",
  "track": "D",
  "role_verdict": "THERMOMETER",
  "direction": "NEUTRAL",
  "linked_thesis_id": "TH_MAIN_CYBER",
  "role_reason": "시총 1.68조·거래대금 3위의 핵심 주도주이나 상장 11거래일·12/21 나스닥100 편입·락업 수급 착시가 있어 지표로 추적해요.",
  "signal_link": "AI 연구소 자금줄 및 기존 SaaS(IGV) 잠식 온도계",
  "upgrade_trigger": "12/21 지수 편입 소화 + 첫 실적 확인 후 20일선 안착·상장 고점 돌파 시 LONG_ACTIONABLE 승격",
  "downgrade_trigger": "상장일 종가($97.17) 종가 이탈 시 AI 밸류에이션 경계 상향"
}
```
- `role_verdict` 5분류: `LONG_ACTIONABLE`(롱 관찰 후보) · `SHORT_ACTIONABLE`(숏 관찰 후보) · `THERMOMETER`(온도계) · `WATCH_ONLY`(보류) · `PRUNE`(제외 권고).
- 역할이 직전 발행 대비 바뀌면 `ledger.json.role_changes[]`에 `{ date, symbol, from_role, to_role, reason }`으로 자동 누적돼요.
    { "key": "order",  "label": "주문",  "light": "green" }
  ],
  "funnel": {
    "sectors": [
      {
        "sector": "반도체",
        "peers": [
          {
            "ticker": "NVDA",
            "liquidity_ok": true,
            "earn_evidence": { "rev_accel": true, "margin_up": true, "fcf_pos": true, "light_capex": true, "surprise": true },
            "earn_count": 5,
            "trend_track": "A",
            "pass": true,
            "fail_reason": null,
            "eps_accel": 0.18,
            "rs_1m": 6.2
          }
        ]
      }
    ],
    "ranked": ["NVDA", "AVGO"]
  },
  "stocks": {
    "NVDA": {
      "close": 181.2, "ma10": 178.0, "ma20": 175.1, "ma50": 170.3, "ma200": 150.2,
      "high52": 195.0, "low52": 95.0,
      "fundamentals": { "periods": ["Q1","Q2","Q3","Q4"], "revenue": [...], "op_margin": [...], "fcf": [...] }
    }
  },
  "line_hits": [
    {
      "line_id": "ln_a77d", "ticker": "PANW", "type": "zone", "role": "지지/방어 박스",
      "thesis_id": "TH_CYBER", "whipsaw_rule": "1일 내 복귀 시 휩쏘, 2일 연속 종가 이탈 시 철회",
      "box_state": "WHIPSAW_RECOVERED", "box_state_label": "휩쏘 방어(유동성 스윕 복귀)",
      "status": "휩쏘 방어 — 박스 하단 장중 이탈 후 종가 복귀",
      "distance_pct": 1.2, "distance_basis": "top", "box_pos_pct": null
    }
  ],
  "signals": [
    { "key": "credit", "label": "신용", "state": "좋아지는 중", "light": "yellow", "sub": "HYG/IEF 0.7712",
      "value": 0.7712, "rule": "…", "source": "collect.py", "asof": "2026-12-10", "basis_asof": "2026-12-10" }
  ],
  "signal_stage": { "asof": "2026-12-10", "stage": "대기", "turned": 0, "credit_worsening": false }
}
```

- `distance_pct`: 박스·채널·삼각형은 위면 상단 기준, 아래면 하단 기준, 안이면 0이고 `box_pos_pct`(하단 0% ~ 상단 100%)로 위치를 줘요. `distance_basis` = `top`/`bottom`/`inside`. 수평선·추세선은 선 기준.
- `signals`: 매일 `collect.py`가 계산(`source: "collect.py"`, `asof` = `market_date`). 불빛: 나빠지는 중 = red, 돌아섬 = green, 그 밖 = yellow. 예측 장부(`predictions`·`track_record`)는 2026-12-12부터 facts에 없어요 → `ledger.json` 참고.

### 판정 규칙 (Python이 계산)

| 기능 | 규칙 |
|---|---|
| 기계 컷 1단계 | 유동성 통과 **AND** 버는 증거 5개 중 3개 이상 **AND** 추세 트랙 A·B·C 중 하나 |
| 트랙 A | 종가 > 200일선 |
| 트랙 B | 종가 < 200일선 이지만 50일선 상향 돌파 + 1개월 RS > 0 |
| 트랙 C | `lines.json`에 이 종목 도형이 1개 이상 → 무조건 통과 |
| 2단계 정렬 | `eps_accel`(이익 가속도)와 `rs_1m`(상대강도) 2축 순위 평균 |
| 수평선 판정 | `위에서 유지` · `아래에서 눌림` · `오늘 상향 돌파` · `오늘 하향 이탈` · `터치`(±0.5% 이내) |
| 사선 판정 | 오늘 선 가격을 구한 뒤 수평선과 같은 규칙 |
| 박스 5상태 판정 | `IN_BOX`(박스 내부 수렴 중) · `BREAKOUT_UP`(상단 종가 돌파) · `WHIPSAW_RECOVERED`(장중/직전일 하단 이탈 후 종가 즉시 복귀 → 휩쏘 판정) · `BREACH_DAY1`(1일차 종가 이탈 경계) · `INVALIDATED`(사용자 규칙 기준 이탈 확정 → 즉시 철회) |
| 수익 보호선 | 수익률 +10% 이상이면 본전·10일선·20일선·익절선 대비 위치 점검 |
| 고이격 경고 | 종가가 20일선 대비 +15% 이상 벌어지면 `고이격` |
| 역레포 | 잔액 < 1,000억 달러 → `잔액 소진(해석 제외)` |

---

## 4. `neon_judge.json` — 판정·도식관 결과

```json
{
  "news": [
    { "headline": "...", "source": "Reuters", "tier": 1, "status": "확인" },
    { "headline": "...", "source": "블로그", "tier": 2, "status": "경보", "first_seen": "2026-12-02" }
  ],
  "hypotheses": [
    { "id": "H1", "title": "AI 설비투자 2차 파동", "state": "유지", "alert": false }
  ],
  "sector_board": [ { "sector": "반도체", "ticker": "NVDA", "verdict": "통과", "reason_1line": "..." } ],
  "line_review": [ { "line_id": "ln_8f2a", "comment": "..." } ],
  "strong_opinions": [
    { "type": "레드팀 경고", "text": "...", "invalidation": { "line_id": "ln_8f2a", "price": 168.5, "direction": "종가 이탈" } }
  ],
  "macro_evidence": {
    "supporting_ids": ["us02y", "us10y", "fed_gap", "smh_rs"],
    "dissenting_ids": ["hy_oas", "copper"],
    "cross_reads": {
      "rate_decomp": "10년물 상승이 실질금리(DFII10) 주도인지 기대물가(be10y) 주도인지 판독",
      "liq_credit": "hy_oas(HYG/IEF) + net_liq + dxy + vix(MOVE) 종합 판독",
      "real_economy": "copper(구리/금) + wti + icsa 실물 체온 판독",
      "market_internals": "breadth(RSP/SPY) + cyc_def(XLY/XLP) + smh_rs 내부 체력 판독"
    }
  },
  "ledger_stress_test": [
    {
      "id": "FED",
      "tier": "A",
      "status": "유지",
      "reference_note": "사소한 단발 뉴스 — 기존 금리 경로와 충돌 없음"
    },
    {
      "id": "ORDERS",
      "tier": "B",
      "status": "약화",
      "counter_evidence": "11/19 수출 규정 뒤 최상위 GPU 임대료 20%대 하락 보도",
      "rebuttal": "한국 11월 반도체 수출 사상 최대(629.8억 달러)와 마이크론 2027~28년 공급 빠듯 발언으로 실제 하드웨어 주문 훼손은 미확인",
      "break_trigger": "대형 클라우드 4사 중 1곳 이상이 설비투자(CapEx) 가이던스 축소를 공식 발표하거나 SMH가 200일선 아래에서 3거래일 마감",
      "source_tier": 1
    },
    {
      "id": "EXAMPLE_BROKEN",
      "tier": "C",
      "status": "훼손(전환)",
      "counter_evidence": "Tier 1 팩트 또는 사용자 가설무효선 종가 이탈",
      "pivot_action": {
        "archive_id": "EXAMPLE_BROKEN",
        "why_broken": "데이터로 반박 불가능한 전제 훼손 사유",
        "new_hypothesis": { "id": "NEW_ID", "layer": "섹터", "title": "새 가설 제목", "statement": "새 전제", "kill": "새 깨짐 조건" }
      }
    }
  ],
  "user_rule_check": {
    "changed_from": "박스권 횡보", "changed_to": "하락 추세",
    "user_rule": "지수 차트가 무너지면 매매를 쉬거나 방어주로 (사용자 11/10)",
    "applies": true, "facts": "NQ=F가 12/7 장중 저점을 종가로 내줬고 4대 선물이 모두 200일선 아래예요"
  },
  "flow_svg": "<svg ...>...</svg>"
}
```

- `hypotheses[].state` 값: `유지` · `강화` · `약화` · `폐기`. `alert: true`면 `[경보]` 태그를 붙여요. `강화`는 새 1차 사실이 있을 때만이에요(헌법 제3조).
- `user_rule_check`는 가격 구간이 바뀐 날에만 써요. 사실로만 적고 매매 지시 표현은 쓰지 않아요. 글쓴이가 포트폴리오 칸에 옮겨요.
- `strong_opinions[].invalidation`은 **필수**예요. 없으면 감사관이 불합격 처리해요.

## 4-B. `ledger.json` & `ledger_archive.json` — 활성 시나리오(`theses[]`) + 매일 채점 주장(`claims[]`)

```json
{
  "version": 3,
  "updated": "2026-12-03",
  "theses": [
    {
      "id": "TH_MACRO_MAIN",
      "role": "MAIN",
      "title": "고금리·AI 부채 경계 속 실적 확인형 순수 사이버보안 우위",
      "direction": "LONG",
      "target_scope": "순수 사이버보안",
      "allowed_industries": ["cybersecurity", "security", "network security", "endpoint", "identity", "사이버보안", "보안"],
      "macro_stance": "HIGHER_FOR_LONGER",
      "premise": "매크로(2년물 4.86%, 실질금리 주도 상승) + 내러티브(AI 빚 사슬 경계) + 정치/정책 이해관계(반도체 대중 수출 규제·상원 청문회 압박 속 기업 보안 지출 방어)",
      "target_stocks": [
        { "ticker": "PANW", "reason": "매출·가이던스 동반 상향 + AI 확산에 따른 필수 보안 수요" },
        { "ticker": "FTNT", "reason": "완만한 마진 개선 + 상대적 저이격 방어" }
      ],
      "invalidation_rule": "PANW·FTNT가 사용자 지지 박스 하단을 2거래일 연속 종가 이탈하거나 차기 실적 가이던스 하향",
      "linked_chart_ids": ["ln_panw_box"],
      "status": "유지",
      "started_at": "2026-11-27",
      "days_active": 6,
      "box_state": "IN_BOX",
      "box_history": [{ "date": "2026-12-02", "line_id": "ln_panw_box", "box_state": "IN_BOX", "summary": "수렴 중" }],
      "history": []
    }
  ],
  "claims": [
    {
      "id": "CL_20261210_01",
      "thesis_id": "TH_MAIN_CYBER",
      "made_at": "2026-12-10",
      "claim": "12/18 종가까지 PANW는 사용자 지지 박스 상단($412.00) 위에서 추세를 지켜낸다",
      "ticker": "PANW", "level": 412.0, "direction": "above",
      "grade_rule": "hold_until_expiry", "expires": "2026-12-18", "prob": 65, "line_id": "ln_panw_box",
      "grade": "진행 중", "grade_date": null, "graded_by": "python", "scored": true, "easy_z": 1.12,
      "evidence": "12/10 종가 439.12 · 기준 412.00 위 유지 중 (+6.58%) · 만기 12/18",
      "judge_note": "판정관이 적은 근거(메모로만)"
    }
  ],
  "scorecard": {
    "graded": 6, "hit": 4, "whipsaw_defended": 1, "wrong_invalidated": 1, "in_progress": 9, "excluded": 3,
    "hit_rate_pct": 83.3, "strict_hit_rate_pct": 66.7, "brier": 0.18, "brier_n": 2, "small_sample": true,
    "label": "적중률 83% (6건 중 5건 · 휩쏘 포함 1건) · Brier 0.18(확률 있는 2건) · 표본 부족 · 참고용",
    "graded_by": "python"
  },
  "rejected_claims": [{ "id": "CL_…", "reason": "필수 칸 없음: prob", "asof": "2026-12-11" }],
  "claim_easy_check": { "threshold_z": 2.0, "reject_enabled": false, "rows": [] },
  "exclusivity_check": { "passed": true, "active_main": 1, "active_sub": 3, "active_watch_axis": 1, "conflicts": [] },
  "scope_check": { "passed": true, "checked_links": 11, "mismatches": [] },
  "active": []
}
```

- **핵심 주장 채점 (2026-12-12~):** 채점·성적은 `scripts/claims_grader.py`가 종가로만 한다. 새 주장은 `ticker`·`level`·`direction`·`expires`·`prob`·`grade_rule`이 모두 있어야 받는다. 정답 장부는 `ledger.json` 하나이고, 이사 전 예측(`facts.predictions`·`track_record`)은 `ledger_archive.json`의 `legacy_predictions`에 보관만 한다. 화면·글쓴이는 `ledger.scorecard`만 읽는다.
- **역할 슬롯 분리 (`MAIN` · `SUB` · `WATCH_AXIS`):**
  - `MAIN`(최대 1개)·`SUB`(최대 3개)은 실제 방향성(`LONG` 또는 `SHORT`)이 선 활성 시나리오에만 배정해요.
  - 직접 진입 후보 없이 온도계·대기주만 추적하는 `NEUTRAL` 묶음(예: `TH_SUB_SEMI_WAIT`)은 `role: "WATCH_AXIS"`(관망 축)로 분리해 `SUB` 슬롯을 점유하지 않게 해요.
- **시나리오 범위 일치(`Scope Mismatch`) 차단 & 자동 분화(Auto-Spawn):**
  - 모든 시나리오는 `target_scope`와 `allowed_industries[]`를 명시하며, 종목의 실제 업종(`sector`·`industry`)이 불일치하면 `update_ledger.py`가 경고를 띄우고 감사관(`4_auditor.md` 18번)이 즉시 `REJECT`해요.
  - 기존 시나리오에 안 맞는 유망/보유 종목이 공통 논리로 2개 이상 모이면 새 `SUB` 시나리오를 자동 신설하고, 단일 종목이면 `linked_thesis_id: null`(독립 관찰 후보)로 유지해요.
- **방향 배타 금지 규칙 (코드·감사관 이중 강제):**
  1) 동일 `target_scope`에 `LONG`과 `SHORT`가 공존하면 `exclusivity_check.passed = false` → 감사관 즉시 `REJECT`.
  2) `macro_stance` 정면 충돌 쌍(`HIGHER_FOR_LONGER`/`REFLATION` vs `DISINFLATION_CUTS`/`RECESSION_EASING`)이 활성 시나리오에 동시 존재하면 `REJECT`.

---

## 5. `narr.json` — 리포트 본문 (v2.1 `story_blocks` 인라인 증거 소환 구조)

고정된 섹션 카드 대신, `story_blocks[]` 배열에 **7가지 블록**을 논리 전개 순서대로 자유롭게 배치해요.

```json
{
  "headline_reminder": "상단 신호등 옆 1~2문장: 신호 색깔을 읊지 말고 '그래서 지금 어떤 때인지'",
  "thesis": {
    "headline": "40자 이내 짧은 결론 1문장 (대시—·숫자 나열 금지)",
    "headline_bullets": [
      "핵심 근거·수치 1줄 (45자 이내, 예: 선물이 200일선 아래로 되밀렸어요 (ES=F, NQ=F))",
      "핵심 근거·수치 1줄 (45자 이내, 예: 반도체 반등이 $480 문턱에서 멈췄어요 (SMH))",
      "핵심 근거·수치 1줄 (45자 이내, 예: 보안·시공 강세 (PANW, PWR))"
    ],
    "summary": ["핵심 결론 문단 (3~4문장)"],
    "changed_from_yesterday": {
      "label": "어제 한 말, 오늘 시장의 답",
      "items": ["최대 3개 · 결론을 바꾸거나 굳힌 것만 · '어제 ~라고 봤어요. 오늘 ~. 그래서 ~.' · 틀린 것은 맨 위에 '틀렸어요.'로 시작 · 머리말(고쳤어요:/맞았어요:) 금지"],
      "housekeeping": ["자료 정정 한 줄씩 (확정 종가·평단·좌표·채점 기준가 등) · 화면 맨 아래 '기록 정정' 접힘에만 나옴 · 없으면 빈 배열"]
    },
    "narrative_pivot": {
      "triggered": false,
      "date": "2026-12-03",
      "archived_id": "ORDERS",
      "archived_title": "폐기된 가설 제목",
      "why_broken": "반박 불가능했던 1차 팩트·이탈 가격선 사유",
      "new_id": "NEW_HYP",
      "new_title": "새로 교체된 가설 제목",
      "new_statement": "새 가설 핵심 문장"
    }
  },
  "macro_box": ["변곡점 날만 자동 펼쳐지는 상세 거시 해설"],
  "story_blocks": [
    {
      "type": "regime_brief",
      "kicker": "01",
      "claim": "01장 주장 1~2문장 (태그·차트 위에 굵게)",
      "title": "지금의 국면 판단: 종합 진단과 선물 차트 위치",
      "price_regime": "박스권 횡보",
      "tone_regime": "주의(쏠림·거시 역행)",
      "futures": [
        { "symbol": "NQ=F", "title": "나스닥 100 선물 (NQ=F)", "note": "사용자 관찰 박스 상단 저항 점검", "annotations": [] },
        { "symbol": "ES=F", "title": "S&P 500 선물 (ES=F)", "note": "전고점 부근 숨고르기", "annotations": [] }
      ],
      "chart_caption": "Figure 0. 나스닥 100·S&P 500 선물 2분할 차트 (작업대 사용자 선 자동 오버레이)",
      "paragraphs": ["사용자 선물 작도 선 최우선 해석 문단", "내부 주도 축 vs 상단 저항 축 설명 문단"],
      "caution": ["지금 주의할 것 항목 1", "항목 2"],
      "wait_for": ["지금 기다릴 것 항목 1 (구체적 가격선·내부 확산 조건)", "항목 2"],
      "bridge_next": "02장(금리·신용)으로 넘어가는 의문형·인과 연결 문장"
    },
    { "type": "heading", "kicker": "02", "text": "소제목" },
    { "type": "paragraph", "bridge": false, "text": "본문 문단 (위첨자 각주 [1] 지원)" },
    {
      "type": "news_quote",
      "category": "거시 · 연준",
      "source": "Reuters",
      "date": "2026-12-02",
      "tier": "Tier1",
      "headline": "뉴스/발언 핵심 제목",
      "bullets": ["핵심 요점 1", "핵심 요점 2"]
    },
    {
      "type": "chart_single",
      "symbol": "PANW",
      "title": "PANW — 돌파 후 20일선 이격 점검",
      "caption": "차트 설명 및 사용자 작업대 선 자동 겹침 (신규 리포트는 chart_grid 금지, 모든 차트를 전체 폭 chart_single로 순차 소환)",
      "annotations": [
        { "kind": "hline", "price": 345.95, "label": "20일선 지지", "tone": "accent" }
      ]
    },
    {
      "type": "data_table",
      "kind": "custom",
      "title": "이번 주 핵심 경제지표 일정 & 컨센서스",
      "caption": "표 설명",
      "columns": ["일시", "지표", "예상(컨센서스)", "의미"],
      "rows": [["12/04", "미국 고용보고서", "...", "..."]]
    },
    {
      "type": "data_table",
      "kind": "peer_funnel",
      "title": "섹터 피어 기계 컷 통과 · 탈락 비교",
      "caption": "실시간 1단계 기계 컷과 2단계 2축 정렬 결과"
    },
    {
      "type": "stock_metrics",
      "symbol": "PANW",
      "caption": "52주·200일선 위치 및 분기 매출·영업이익률·FCF 추이"
    },
    {
      "type": "macro_strip",
      "ids": ["net_liq", "breadth", "copper"],
      "caption": "본문 논리의 핵심이 된 매크로 지표 2~4개 인라인 소환 (클릭 시 5단 해설 패널 열림)"
    },
    {
      "type": "callout",
      "variant": "rebuttal",
      "hypothesis_id": "ORDERS",
      "title": "반대 증거 스트레스 테스트 — 기존 논리 방어",
      "counter_evidence": "오늘 나온 반대 신호 (수치·출처 포함)",
      "rebuttal": "구체적 데이터·1차 출처에 근거한 논리적 반박",
      "break_trigger": "이 반박이 틀렸다고 인정할 가격선/지표 기준선"
    },
    { "type": "claim", "text": "장 첫머리·전환점·장 끝의 주장 1~2문장 (예: 현금 버는 플랫폼의 이야기는 멀쩡해요. 발목을 잡는 건 금리예요.)" },
    {
      "type": "rel_bars",
      "symbols": ["APP", "ABNB", "U", "PANW", "CRWV"],
      "window": "1d",
      "title": "선택: 짧은 제목",
      "caption": "이 그림이 보여 주는 주장 1~2문장 (숫자는 facts.rel_perf에서 화면이 그림)"
    },
    {
      "type": "compare_chart",
      "symbols": ["ABNB", "US02Y"],
      "invert": ["US02Y"],
      "days": 120,
      "mode": "선택: dual(좌우 두 축, 금리·VIX·달러가 끼면 기본) | rebase(시작 = 100, 주식끼리 기본)",
      "caption": "그림에서 실제로 보이는 관계 1~2문장"
    },
    {
      "type": "ratesens_table",
      "symbols": ["ABNB", "U", "APP", "DHI", "RCL"],
      "caption": "표가 보여 주는 주장 1~2문장 (숫자·한 줄 뜻은 facts.ratesens에서 화면이 그림)"
    },
    {
      "type": "callout",
      "variant": "counterview",
      "title": "반대로 볼 수도 있어요",
      "text": "시장의 반론 2~3문장"
    },
    {
      "type": "callout",
      "variant": "redteam",
      "ticker": "PANW",
      "title": "[강한 의견 / 레드팀 경고]",
      "text": "재료 소멸·고이격 직언",
      "invalidation_rule": "단, 사용자가 그은 상단 추세선 위에서 종가로 사흘 이상 안착하면 이 경고는 폐기해요."
    }
  ],
  "lines_today": [
    { "ticker": "OKTA", "line_ids": ["ln_mxcbfijwmi0"], "text": "2~3문장: 선이 무엇이었고 오늘 시장이 거기서 무엇을 했고 관점에 무슨 뜻인지(선 가격·거리% 금지, facts.lines_today와 순서·아이디 일치)" }
  ],
  "line_summary": "(옛 칸 · 2026-12-14 이후 새 판에서는 쓰지 않음, 지난 보관본 호환 전용)",
  "line_feedback": { "_legacy": "(옛 칸 · 2026-12-14 이후 새 판에서는 쓰지 않음, 지난 보관본 호환 전용)" },
  "portfolio_talk": {
    "ABNB": { "nature": "...", "thesis_ok": "...", "advice": "..." }
  },
  "closing": {
    "scenario_1line": "오늘 이야기 한 문장 (시나리오 코드·상태 이름 없이)",
    "watch_points": ["당장 확인할 가격선·일정"],
    "prediction_note": "1~2문장: 이번 채점이 우리 논리에 뜻하는 것 (성적 숫자를 쓰면 표본 부족 표기 유지)"
  },
  "citations": [
    { "id": 1, "source": "Reuters", "tier": 1, "title": "출처 제목", "date": "2026-12-02" }
  ]
}
```

## 7. `data/weekly/<asof>.json` & `data/weekly/dates.json` — 주간 리포트 (v2.2 3막 `story_blocks`)

```json
{
  "asof": "2026-12-04",
  "week_label": "2026년 12월 1주차 (12/04 마감 기준)",
  "thesis": {
    "headline": "40자 이내 주간 결론 1문장 (대시—·숫자 나열 금지)",
    "headline_bullets": [
      "주간 핵심 근거·수치 1줄 (45자 이내)",
      "주간 핵심 근거·수치 1줄 (45자 이내)",
      "주간 핵심 근거·수치 1줄 (45자 이내)"
    ],
    "summary": ["이번 주 결론 문단 1", "결론 문단 2", "결론 문단 3"],
    "score_summary": "주간 주장 채점 및 시나리오 요약 1줄",
    "narrative_pivot": null
  },
  "macro_atlas": { "mode": "weekly", "asof": "2026-12-04", "items": [] },
  "story_blocks": [
    { "type": "heading", "kicker": "01", "text": "한 주 결산과 논리 채점" },
    { "type": "heading", "kicker": "02", "text": "한 주간 자금 이동과 반론 검증" },
    { "type": "heading", "kicker": "03", "text": "다음 주 전략 지도 (어디를 볼까)" }
  ],
  "weekly_predictions": [
    {
      "id": "wp_20261204_01",
      "claim": "다음 주(12/11) 종가 기준 SMH가 $480 저항선 아래에 머문다",
      "target_symbol": "SMH",
      "ticker": "SMH",
      "check": { "type": "price", "op": "<=", "target": 480.0 },
      "deadline": "2026-12-11",
      "expires": "2026-12-11",
      "prob": 65,
      "status": "진행 중",
      "result": "진행 중",
      "actual_value": null,
      "graded_at": null,
      "basis": "기준선 근거"
    }
  ],
  "proposals": ["운영·관찰 개선 아이디어 (코드·포트폴리오·선 직접 수정 금지, 제안만 기록)"],
  "citations": [
    { "id": 1, "tier": 1, "source": "BlackRock Weekly Commentary", "title": "...", "date": "2026-12-01" }
  ]
}
```

- `weekly_predictions[]` 자동 채점 규칙:
  - `check.type`: `"price"`(종가·200일선 대조) 또는 `"macro"`(16대 매크로 아틀라스 최신값 대조)
  - `check.op`: `">="` · `"<="` · `">ma200"` · `"<ma200"`
  - `status`: `"진행 중"` · `"적중"` · `"오답"` · `"조기 오답"` (동일 종목·동일 만기 중복 금지, 방향 반전 시 기존 예측은 `"조기 오답"` 처리)
  - 과거 데이터(`ticker`, `expires`, `result`만 있는 항목)도 하위 호환 유지
- `data/weekly/dates.json`: `{ "updated": "2026-12-04", "dates": [{ "asof": "2026-12-04", "label": "...", "headline": "..." }] }`
- 웹 번들 `window.CR_SAMPLE.WEEKLY_ARCHIVE`에 자동 동기화돼 `[주간 리포트]` 탭 상단 주차 선택 드롭다운으로 과거 주간판까지 모두 열람할 수 있어요.
- 참고: 기존 과거 발행본에 남아 있는 `chart_grid` 블록은 브라우저에서 1열 전체 폭 세로 스택으로 하위 호환 렌더링하지만, **신규 리포트에서는 `chart_grid` 사용이 전면 금지**돼요.

---

## 6. `audit.json` — 감사 결과

```json
{
  "passed": true,
  "checks": [
    { "name": "수치 충돌", "ok": true },
    { "name": "숫자 나열(한 문장 3개 이상)", "ok": true },
    { "name": "금지어", "ok": true },
    { "name": "반증 기준 누락", "ok": true },
    { "name": "논리 빈틈", "ok": true }
  ],
  "summary_table": [
    { "stage": "1. 수집·계산관", "model": "Gemini 4 Hydrogen + Python", "result": "..." }
  ]
}
```

### 6-B. 실행자 표기 칸 (선택 · claude-week 2026-12-14)
- 모든 칸은 **있을 때만** 쓰고, 없으면 예전과 똑같이 동작해요.
- `run_by`: 누가 이 판을 돌렸는지(예: `"claude-code"`). `narr.json`·`data/weekly/<asof>.json`(집필 스크립트가 환경변수 `CURVE_RUN_BY`로 남김), `neon_judge.json`·`judge_<asof>.json`·`audit.json`(`scripts/stamp_run_by.py`로 남김).
- `judge_model`·`news_model`: 판정 파일에, `auditor_model`: 감사 파일에 붙여요.
- 화면: 본문(`narr`·주간 json)에 `run_by: "claude-code"`가 있으면 맨 아래에 "이번 판은 Claude Code가 검색·판정·감사를 맡았어요." 한 줄이 보여요.

---

## 8. 분기 전망 (`data/quarterly/`) — Quarterly Outlook v2.2

### 8-1. 파일 목록

| 파일 | 내용 |
|---|---|
| `data/quarterly/<YYYY-Qn>.json` | 분기 전망 완성본 (초안 `status: "draft"` 포함) |
| `data/quarterly/active_playbook.json` | 상태·확률 이력·사건 기록·연동 스위치(`enabled`). 3단계 승인 후 데일리·주간이 읽고 씀 |
| `data/quarterly/dates.json` | 분기 아카이브 목록 (`updated`, `dates[]`) — 주간판과 동일 구조 |
| `data/quarterly_facts.json` | 분기 수집 결과 (`scripts/collect_quarterly.py`) |
| `data/quarterly_news.md` | 분기 심층 조사 메모 (출처 등급 `1차`/`기관`/`언론` + 날짜 필수) |
| `data/quarterly_judge.json` | 2a 판정 / 2c 확정 세션 결과 |
| `data/quarterly_redteam.json` | 2b 레드팀 독립 세션 결과 |
| `data/checks_quarterly.json` | Python 하드 블록 검사 결과 (`scripts/check_quarterly.py`) |

### 8-2. 기계 조건 공통 형식 (`kill_switch`, `activation_trigger`, `milestones.auto`)

```json
{
  "id": "KS_BASE_01",
  "target": "HYG/IEF",
  "level": 0.80,
  "direction": "below",
  "basis": "close",
  "days": 3,
  "expires": "2027-03-31",
  "grade_rule": "hold_until_expiry"
}
```

- `target`: 종목/ETF 기호(예: `HYG/IEF`, `SMH`), FRED 시리즈(예: `DGS2`, `BAMLH0A0HYM2`), 또는 `long_axes` 바구니 `axis_id` (바구니는 **바구니 중앙값**으로 계산).
- `direction`: `"above"` | `"below"`. `basis`: `"close"` 고정. `days`: 연속 거래일 수(`>= 1`).
- `grade_rule`: `"hold_until_expiry"` | `"touch_by_expiry"` | `"close_at_expiry"`.
- 위 형식을 채울 수 없는 조건은 기계 조건 칸에 넣지 않고 `event[]`로 보낸다.

### 8-3. `premise_tags` 고정 열거값 및 `macro_stance` 매핑 표

| `premise_tags` 키 | 허용 열거값 |
|---|---|
| `rates` | `HIGHER_FOR_LONGER`, `REFLATION`, `HAWKISH_TIGHTENING`, `INFLATION_REACCEL`, `DISINFLATION_CUTS`, `RECESSION_EASING`, `DOVISH_PIVOT`, `RATE_PLUNGE`, `NEUTRAL_HOLD` |
| `credit` | `TIGHT_BENIGN`, `STRESS_WIDENING`, `CRUNCH_FREEZE`, `HEALING_NARROWING` |
| `ai_capex` | `ACCEL_BROAD`, `SELECTIVE_EARNERS`, `PLATEAU_DIGEST`, `CONTRACTION_CUT` |
| `earnings` | `BROAD_ACCEL`, `BIFURCATED_K`, `MARGIN_SQUEEZE`, `RECESSION_DROP` |
| `liquidity` | `EXPANDING`, `NEUTRAL_FLAT`, `DRAINING`, `EMERGENCY_INJECT` |

- `premise_tags.rates`는 기존 데일리 시나리오 `macro_stance`와 **동일한 이름 체계**를 사용한다:
  - 매파/고금리 그룹(`HAWKISH_STANCES`): `HIGHER_FOR_LONGER`, `REFLATION`, `HAWKISH_TIGHTENING`, `INFLATION_REACCEL`
  - 비둘기/완화 그룹(`DOVISH_STANCES`): `DISINFLATION_CUTS`, `RECESSION_EASING`, `DOVISH_PIVOT`, `RATE_PLUNGE`
  - 중립: `NEUTRAL_HOLD`
  - 3단계 연동 시 데일리 활성 시나리오의 `macro_stance`가 `ACTIVE` 플레이북 `premise_tags.rates`와 반대 그룹이면 Python이 `premise_check: true`를 부여한다(삭제 금지).
- `BASE`는 `premise_tags` 키 5개 중 **1~2개**를 `core_tags[]`로 지정한다. `PIVOT`과 `STRESS`는 `BASE`의 `core_tags` 가운데 최소 1개에서 다른 값이어야 한다(Q5 검사).

### 8-4. 분기 전망 JSON (`data/quarterly/<YYYY-Qn>.json`) & `EVENT_METRIC`

- `meta`: `{ quarter, published_at, revision ("v1"), status ("draft"|"published"), title, subtitle, lock_sha256 (3단계 잠금 시 기록), superseded[] (v2 개정 시 옛 조건 보관) }`
- `macro_regime_snapshot`: `{ equity_asof, fred_asof, items[] }` — 모든 항목에 `as_of_date`와 `is_stale` 포함.
- `playbooks[]` (정확히 3개: `BASE`/`MAIN`/`ACTIVE`, `PIVOT`/`PIVOT`/`STANDBY`, `STRESS`/`STRESS`/`ALERT`; 확률 합 `100`, `ACTIVE` 1개 이하):
  - `id`, `role`, `state` (`ACTIVE` | `STANDBY` | `ALERT` | `SUSPENDED`), `probability`, `title`, `one_liner`
  - `macro_premise`: `{ text, premise_tags, core_tags (BASE 전용 1~2개) }`
  - `market_view`: `{ market_believes, our_evidence, if_market_right }`
  - `long_axes[]`: `{ axis_id, name, why, industries[], basket[] (3~8개), evidence[] (citations 번호) }`
  - `avoid_axes[]`: `{ name, why }` (이익·현금흐름·수요 근거만, 밸류·매매지시 금지)
  - `activation_trigger`: `{ auto[], event[] }` (`STANDBY`·`ALERT` 전용)
  - `kill_switch`: `{ price[], auto[], event[] }` (`price`는 플레이북마다 최소 1개 필수)
  - `milestones`: `{ auto[], event[] }` (`auto`는 플레이북마다 1~2개 필수, 만기 `horizon`: `"1M"` | `"3M"` | `"6M"`)
  - `thermometers[]`: `{ ticker, axis_id, note }` — **관찰 편입 권한 없음. `ACTIONABLE` 필드는 아예 만들지 않음.**
- `EVENT_METRIC` 형식:
  `{ id, what, source_type ("실적 발표"|"가이던스"|"10-Q/10-K"|"연준"|"정부 통계"|"신용평가"), check_by, horizon, unit, expect: { BASE:[lo,hi], PIVOT:[lo,hi], STRESS:[lo,hi] } }`
- `story_blocks[]`: `00막`(1호는 `"채점할 지난 분기 없음"`) + `01~06막`, 기존 `report.js` 블록 엔진 재사용.
- `watchlist_suggestions[]`: `06막` `[차트 작업대]` 감시선 제안 목록 (`data/lines.json`에 쓰지 않음).
- `redteam_estimate`: `{ BASE, PIVOT, STRESS }` (레드팀 독립 추정 확률, 화면에 최종 확률 옆 병기).
- `citations[]`: 본문 위첨자 `[1]`, `[2]`와 연동되는 출처 목록.

### 8-5. `data/quarterly/active_playbook.json`

```json
{
  "enabled": false,
  "quarter": "TEST-Q0",
  "revision": "v1",
  "status": "draft",
  "published_at": "2026-12-11",
  "active_id": "BASE",
  "lock_sha256": null,
  "playbooks_state": { "BASE": "ACTIVE", "PIVOT": "STANDBY", "STRESS": "ALERT" },
  "initial_probabilities": { "BASE": 55, "PIVOT": 25, "STRESS": 20 },
  "current_probabilities": { "BASE": 55, "PIVOT": 25, "STRESS": 20 },
  "probability_history": [],
  "events": [],
  "near_trigger_alerts": [],
  "rationalization_alert": { "triggered": false, "trading_days_since": 0, "consecutive_underperf_days": 0, "reason": "" }
}
```
- 1단계·2단계에서는 `enabled: false`로 유지해 데일리·주간 연동과 상단 배지를 완전히 끈다. 3단계 승인 시 `update_ledger.py --mode quarterly --lock --enable-link`로 잠금과 연동을 켠다.

### 8-6. 분기 전망 v2.3 확장 (`visual_snapshot` · 4갈래 `SLOWDOWN` · 새 시각 부품 15종 · `Q7~Q14`)
- **4갈래 플레이북:** `playbooks[]`는 3~4개(`BASE`, `PIVOT`, 선택 `SLOWDOWN`, `STRESS`), 확률 합 `100`, `ACTIVE <= 1`. 동률 우선순위는 **STRESS → SLOWDOWN → BASE → PIVOT**(방어 우선). 모든 대체 갈래는 `ACTIVE`의 `core_tags` 중 최소 1개에서 달라야 한다(Q5).
- **`visual_snapshot` (발행 시점 영구 동결):** `asof`, `rel`(1m·3m·6m·1y SPY 대비 %p + `close`/`ma200`/`vs200_pct`/`low52`/`high52`), `ratesens`, `fundamentals`(본문·플레이북 종목, `source`/`asof`/`period_end`/`report_date`/`fcf_def`[`"ocf_minus_capex"` | `"company_adjusted"`]/`non_calendar_fy`/`latest_fiscal_label` 필수), `series`(asof까지 300거래일), `estimates`(추정 EPS 이력 `data/est_hist.json`), `quarters`(발행 분기 + 앞 3분기 시장 요약), `macro_atlas`. 분기 화면(`renderQuarterly`)은 오직 `visual_snapshot`만 읽는다.
- **새 시각자료 부품 15종 (`story_blocks[]`, 모든 숫자는 `cite` 또는 `fact` 경로 필수 — Q7):**
  - 복기(00막): `quarter_strip`, `leadership_heatmap`, `belief_vs_outcome`
  - 해부(04~05막): `earnings_track` (`timing: "BMO"|"AMC"`, `fcf_def: "ocf_minus_capex"|"company_adjusted"`, 비달력 회계연도 `fiscal_label`, `reaction_ex_spy` Python 검증 — Q9·Q14), `supply_map`, `cash_clock`, `filing_excerpt`, `reaction_map` (Q11), `est_vs_price`
  - 인과·전환·달력(01~08막): `causal_chain`, `scenario_map`, `threshold_gauge`, `quarter_calendar`, `event_table`, `rule_line` (Q12)
- **`citations[].date` 필수:** 모든 출처에 발행 날짜(`YYYY-MM-DD`)를 기록한다. 복기 `'시장이 믿었던 것'` 출처는 분기 시작일 기준 **`−30일 ~ +21일`** 이내여야 한다(Q13 · **사용자 12/12 승인**, 뒤쪽 `+21일` 유지).

## 9. 주간 → 데일리 넘김 · 단기 수급 기록 (2026-12-14 · 지시서 handoff_flowlog_20261214)

### 9-1. `weekly_handoff` (주간판 JSON 블록 · 주간 글쓴이가 매주 냄)
- `{asof, valid_until, sectors[≤3], candidates[≤5], context[≤3], predictions[ids], dropped[]}`
- `sectors[]`: `{name, why, check: {series: "A/B N일" 또는 "A N일", op: ">="|"<=", value, reason_kind, reason}}` — Python이 매일 잴 수 있는 것만(못 재면 검사기가 뺌).
- `candidates[]`: `{ticker, why, ref: {price, level_source}, break: {price, level_source}}` — `level_source` = 사용자 선 id 또는 `{kind: event|history|structure|consistency, text}`. 없으면 그 항목만 뺌(경고 · 발행은 막지 않음). 온도계·지표는 `context`로 옮김. 앞 5개만(주간판 순서).
- `dropped[]`: `{ticker, reason}` — 지난 후보를 뺀 이유. 결정 대기 종목은 다시 올리거나 여기에 이유를 적음.
- 블록이 없는 주(12/11 주간판)는 장부의 진행 중 주간 예측으로 `kind: "predictions_only", auto: true` 넘김을 자동으로 만듦.

### 9-2. `data/weekly_handoff.json` (넘김·추적 기록 · `scripts/handoff.py`)
- `handoff`(지금 적용 중인 넘김) · `warnings` · `boards[]`(판마다 후보·예측·업종) · `pred_sides` · `sector_sides` · `last_measured`
- `tracks.<TICKER>`: 같은 종목은 기록 하나. `group`: `current`(지금 후보) | `observing`(깨짐 관찰 · 판에서 빠졌어도 계속) | `await_decision`(복귀 · 다음 주간판 결정 대기) | `closed`(지난 후보 · `closed.kind`: `replaced` 교체됨 | `confirmed_broken` 깨짐 확정)
- `state`(Python이 정함): `alive` 살아 있음 → `warn` 깨짐 경고(깨짐선 아래 첫 종가) → `observing` 깨짐 관찰(2거래일 연속 아래) → `returned` 복귀(관찰 중 2거래일 연속 위 · 표시 "복귀(휩쏘였음)", 깨진 날 판독이 `leg_hit`·`burden`이면 "가격은 복귀, 근거는 약해진 채") | `confirmed_broken`(관찰 20거래일 복귀 없음)
- `weeks_listed`(연속 N주째) · `line_history[]`(옛 선) · `relisted`(다시 올림) · `lowered_breaks[]`({asof, old, new, reason, text} · 같은 근거면 거부) · `break_verdict`(깨진 날 판정관 판독) · `state_log[]`

### 9-3. `facts.handoff_today` · `facts.handoff_pullback_candidates` (collect.py · 매일)
- `predictions[]`: `close`, `distance_pct`, `typical_day_pct`(보통 하루 움직임 · 3년 1일 변화 나쁜 방향 상위 20% 경계), `distance_days`, `remaining_trading_days`, `side`, `side_changed`, `expiry_today`
- `candidates[]`: `state`, `label`, `changes[]`, `distance_ref_pct`, `distance_break_pct`, `touched_ref`, `first_break_close`, `value_traded_mult20`, `weeks_listed`, `relisted`, `lowered_breaks`, `break_verdict`
- `sectors[]`: `current`, `side`, `flipped` · `events[]`(kind: `prediction_side_flip` | `prediction_expiry` | `candidate_state` | `candidate_touch_ref` | `sector_flip`) · `has_event` · `groups` · `lowered_notes`
- 판정관 자료(facts_slim)에서는 `handoff_today`를 뺌. `handoff_pullback_candidates`는 깨짐선을 처음 깬 종목의 이름과 Python 숫자만(주간의 이유 없음) → 판정관 `pullback_verdicts[]`에 `"source": "handoff"`.
- 본문 글쓴이 자료(writer_context)에는 둘 다 들어가지 않음(넘김이 있어도 없어도 바이트 같음).
- `data/weekly_track.json`: `daily[]`(130거래일) · `weekly_counts[]`(판마다 묶음별 종목 수).

### 9-4. `narr.handoff_story` (별도 단계 `scripts/handoff_writer.py` · 넘김 사건이 있는 날만)
- `{title, text(2~4문장), falsifier, tickers, events, notes, merge_into(같은 종목 동인 이야기 driver_ref · 그 뒤에 붙음), verdicts_used, handoff_asof, market_date, writer_model, lint_warnings, generated_at}`
- 검사(C4 · 경고만): `handoff_noise` · `handoff_recital` · `handoff_no_falsifier` · `handoff_rationalize` · `handoff_still_valid` · `handoff_story_count`
- 화면 묶음 `HANDOFF`(작업대 '주간 예측'·'주간 후보 · 살아 있음/깨짐 관찰/복귀'·'지난 후보' · 다른 묶음에서 빼지 않음).

### 9-5. `data/flow_log.json` (단기 수급 기록 · `scripts/flow_log.py` · update_ledger 뒤 · 본문·판정관·화면 밖)
- `daily[]`(130거래일 · 그보다 오래되면 `monthly_archive`로 접음) · `last_error`
- 하루: `{market_date, scanner_stale, population, excluded_fixed, spy_change_pct, credit_leg, picks[]}`
- `picks[]`(거래대금 배수 상위 10 ∪ 등락 절댓값 상위 10 · 데일리 고정 20종 뺌): `ticker, sector, industry, mcap_bn, change_pct, value_traded_m, mult(스캐너 · mult_basis), mult20(일봉 20일 평균 대비), close, open, high, low, close_pos, pctile_change_1y, pctile_vt_1y, spy_change_pct, credit_leg, rank_avg_vt/rank_of, picked_by, next_er_date, vt20_base_m`
- `follow`: `ex_spy{1,5,10,20}`, `next_day{open_ret, close_ret, win, win_amt}`, `low_break_date`(소멸 ③), `vt_fade_date`(소멸 ② · 2일 연속), `first_pullback{depth_pct, days, vt_mult, ended}`, `blindspot_first_seen`, `flow_first` · `done`(20거래일 뒤 마감)
- `material`: 주간 판정관 `flow_material[]`({id 또는 ticker+market_date, material, persistence, burden, source_url, note})을 update_ledger 주간이 붙임.
- 1월 검토 표: `python scripts/flow_log.py --review`.

## 10. 업종 계층 지도 · 등락 분해 (2026-12-14 · 지시서 peer_basket_20261214 v2)

### 10-1. `data/taxonomy.json` (분기마다 판정관이 다시 정함 · 분기 사이에는 인수·상장 폐지 때만 기록과 함께 바꿈)
- 맨 위: `{version, quarter, updated, decided_by, rules, tag_axes[≤4], nodes[], tickers{}, excluded{}, change_log[]}`
- `nodes[]`: `{id, name, parent, level(1~3), source}` — L0은 SPY(마디 없음). 구성 종목 `members`는 `tickers.<T>.node`에서 Python이 계산해요(두 곳에 적지 않음).
- `tickers.<T>`: `{node, revenue_share{name, share_pct, fiscal_year}, mixed, tags{pricing, customer, ai}, peers_fine[], excluded[], source{form, fiscal_year_end, url}, updated}`
  - `node`: 종목 하나에 경로 하나. 10-K 매출 구성에서 50% 이상인 제품군의 마디. 50% 넘는 제품군이 없으면 `mixed: true` + 가장 큰 쪽.
  - `peers_fine`: 같은 제품군이고 10-K에서 서로를 경쟁사로 적은 종목만(사람이 확인한 기록 · 계산은 `node`로 함).
  - `excluded_reason`(있으면 비교 대상에서 뺌): 인수 진행 중 · 거래 정지 등. 상장 폐지는 `excluded{}`로 옮김.
- `tag_axes`: 분기마다 최대 4개로 고정(`pricing` 과금 방식 · `customer` 주 고객 · `ai` AI와의 관계). 값은 10-K 문구에서 판정관이 정하고 출처를 남김.
  - `tag_axes_off`: 이번 분기에 끈 축과 이유(2027-Q1: `ai` — 거의 모두 'AI를 판다'라 무리를 가르지 못함 · 다음 분기 판정관이 다시 정의). 값은 기록으로 남고 계산에서만 빠짐.
  - `tags.inferred[]`: 공시에 직접 없는 추정 꼬리표 축. 계산·기록에는 쓰지만 '꼬리표로 갈렸다'는 본문 문장에는 쓰지 않음(판정관이 출처로 확정하면 여기서 뺌).

### 10-2. `facts.split_today` (collect.py · 매일 · `scripts/decompose.py`)
- `{asof, window(1), quarter, targets{}, tag_splits{}, basket, source, rule}` · 실패하면 `{error}`만(발행 계속).
- `targets.<T>`: `path{L1,L2,L3}`, `mixed`, `market_pct`, `stock_pct`, `node_values_pct{L0,L1,L2,L3,stock}`, `layers[]`({layer: L1|L2|L3|company, share_pct, own_typical_pct, own_exceeded, obs}), `max_share_pct`, `max_share_typical_pct`, `max_share_obs`, `l1_method`, `split_layer`(없으면 null), `split_kr`, `split_text`, `l3_fallback`, `l2_fallback`, `fine_level`, `fine_peers`, `fine_median_pct`
  - 층별 몫: 시장(SPY) · L1−시장 · L2−L1 · L3−L2 · 종목−L3. 묶음 값 = 비교 대상 수익률의 중앙값.
  - 비교 대상: 자기 자신 · `excluded_reason` 종목 · 상장 폐지 종목을 뺌. 분기 동인 지도 다리의 `members`(베팅 바구니)끼리는 서로 뺌.
  - L3 비교 대상이 3종 미만이면 L2와 비교(`l3_fallback: true` · L3 몫 없음 · 글에서 "업계와 비교했어요"라고 밝힘).
  - L1 값(v2.1): L2 업계 중앙값들의 중앙값(업계마다 한 표 · 종목 수가 많은 업계가 끌고 가지 않게). 업계가 둘뿐이면 둘의 평균(`l1_method`에 기록).
  - 갈라짐 문턱(v2.1 · consistency): `max_share_typical_pct` = 그 종목 '가장 큰 층 몫(절댓값)'의 지난 3년(756거래일) 분포 상위 20% 경계. 오늘 가장 큰 |몫|이 이 값을 넘을 때만 `split_layer`. 아니면 "특별히 갈라진 곳은 없어요". (층마다 따로 문턱을 걸던 v2는 하루에 한 층이라도 우연히 넘을 확률이 약 59%였음.)
  - `own_typical_pct`·`own_exceeded`: 그 층만의 3년 상위 20% 경계(참고 · 바구니 동반 하락 판정에만 씀).
- `tag_splits.<L1>`: `{axes[], axes_off, top_axis, max_diff_pct, typical_pct, obs, flagged, body_usable, text, body_note}`
  - `axes[]`: `{axis, groups{값: {median_pct, members}}, skipped_small_groups, diff_pct, top, bottom, inferred_members}` — 3종 이상 그룹만.
  - 켜진 축 중 '가장 큰 그룹 차이'가 그 값의 3년 분포 상위 20% 경계(`typical_pct`)를 넘으면 `flagged`(후보일 뿐 · 이유는 판정관).
  - `body_usable`: 걸린 두 그룹에 `inferred` 꼬리표 종목이 없을 때만 true → `text`(본문용 한 문장). 아니면 `text` null + `body_note`(계산·기록만).
- `basket`: `{tickers, company_share_pct, joint_drop, text}` — 바구니 종목이 같은 날 모두 회사 몫이 음수이고 회사 몫이 그 층만의 보통 하루 차이(`own_typical_pct`)를 넘으면 "바구니 동반 하락" → 판정관이 계약 다리를 점검.
- 지도 종목 시세는 전용 사본(`_tx_bars` · 5년)에만 넣어요. 관심종목·점수·화면 묶음 시세는 바뀌지 않아요. 판정관 자료(facts_slim)에는 들어가요(어디서 갈라졌는지·바구니 동반 하락 확인용). 본문 글쓴이 자료에는 `drivers_today.pullbacks[].split`으로만 가요(`split_today` 자체는 안 감).

### 10-3. 쓰는 곳
- 동인 눌림 판독(`drivers_today.pullbacks[]`): '업종 대비 몇 배'를 L3(모자라면 L2) 동종 중앙값 5거래일로 잼 → `sector_etf`에 "○○ 동종 중앙값(N종)", `sector_r5`. 옛 ETF 값은 `etf_ref{etf, r5}`로 나란히. `split{layer, text, fine_level, fine_peers}`(5거래일 분해). L1·L2에서 갈렸으면 바깥 힘(눌림 후보 쪽)이라는 한 문장을 `explains`에 붙이고, 동종은 안 빠졌는데 회사 몫으로 빠졌으면 `suspect_stock`(종목 쪽 이유 찾기).
- 주간 넘김 `check.series`: 지도 마디 id도 받음(예: `L3_SEC_NETWORK/SPY 20일` = 마디 중앙값 20일 수익률 − SPY).
- 단기 수급 기록 `picks[].split`: `{layer, path, tag_flags}` · 지도 밖이면 null.
- 매일 업종 흐름 표(600종 · TradingView 산업 분류)는 관찰 기간 동안 그대로 둬요.

---

## 차트 작업대 (`app/bench`, 2026-12-29)

[차트 작업대] 탭은 `app/bench/index.html`을 안쪽 화면(iframe)으로 띄워요. 예전 작업대(`app/js/chart.js`)는 리포트 안 차트가 같이 쓰고, 새 화면의 ⋯ 메뉴에서 열 수 있어요.

**시세 (`app/bench/data/`)** — `scripts/bench_update.py`만 만들어요. 평일 미국장이 끝난 뒤 하루 두 번(한국 시간 화~토 아침 6시 37분과 8시 17분), 그리고 저장소에 올릴 때마다(`.github/workflows/deploy-pages.yml`) 마지막 종가까지 이어 붙여요. 새 봉이 들어온 만큼 가장 오래된 봉은 지워서 종목마다 1,251봉(5년 가까이)을 유지해요. 거래일 표(`days.json`)는 줄이지 않아요. 선을 날짜 순번으로 그리기 때문에, 봉이 지워져도 선이 제자리에 있게 하려는 거예요. 새 시세를 못 받으면 떠 있는 자료를 그대로 두고, 평일 이틀 치가 비면 화면의 날짜가 빨간 '갱신 지연'으로 바뀌어요. 파일 모양은 그 스크립트 맨 위에 적혀 있어요. 종목을 더하려면 `stocks.json`에 한 줄, 시세 파일(`pNN.json`)에 봉을 넣어요.

**다른 탭도 같은 시세를 써요 (`app/js/fresh.js`)** — [내 포트폴리오]의 현재가와 지수 비교, 리포트 글 속의 종목 링크는 `bench/data`를 읽어요. 예전에는 리포트를 올릴 때마다 `data/sample_bundle.js`를 새로 만들었지만, 이제 그 파일은 예전 리포트를 보여 줄 때만 써요. `bench/data`를 못 받으면 그 파일의 값으로 보여요.

**관심종목 (`app/bench/app/list.js`)** — 묶음 일곱 개가 위에서부터 놓여요. 해외선물, 보유·계획, 집중 관찰, 주도주(업종별), 시나리오(시나리오별), 선 그은 종목, 지수·환율이에요. 한 종목은 위쪽 묶음에 한 번만 나와요. 주도주 묶음만은 위에 나온 종목도 빼지 않고 그날의 주도주를 모두 담아요. 묶음과 업종의 차례, 접은 것, 창 폭은 브라우저(`cr_bench_ui_v1`)에만 남아요. 업종 이름과 그 안의 세부 업종(`stocks.json`의 `g`)도 이 파일에서 정해요. 지수 선물은 저장은 `NQ=F` 그대로 하고 화면에는 `NQ1!`로 보여요.

| 묶음 | 들어오는 때 | 나가는 때 |
|---|---|---|
| 보유·계획 | 포트폴리오에 있거나 주문 계획이 있을 때 | 둘 다 없어졌을 때 |
| 집중 관찰 | 리포트가 맨 앞에 세운 카드(`picks`) | 다음 리포트가 고르지 않으면 시나리오의 '기타'로 내려가요 |
| 주도주 | 반년 상승률 위 20% 가운데 1년 고점에서 8% 안(`data/lead.json`) | 그 조건에서 벗어났을 때 |
| 시나리오 | 리포트의 이야기(`body`의 `story`), 앞에 세우지 않은 카드(`rest`), 업종 대장주(`inds`와 `groups`에서 하나씩) | 카드의 접을 가격(`dn`) 아래로 마감했을 때, 시나리오를 접을 조건(`check`의 `down`)이 모두 맞았을 때, 리포트에 다섯 번 이어서 안 나왔을 때, 새 리포트가 두 주 동안 없을 때 |
| 선 그은 종목 | 선을 손본 지 두 주가 안 됐거나, 가격이 선에서 하루 폭의 두 배 안에 있을 때 | 둘 다 아닐 때. 목록에서만 숨고 선은 그대로예요 |

주도주는 업종마다 거래대금이 가장 큰 종목과 특이점이 있는 종목만 펼쳐 두고 나머지는 '몇 개 더'로 접어요. 특이점은 `lead.json` 한 줄의 마지막 칸이에요. `고점 돌파`는 최근 사흘 안에 한 달 고점을 종가로 넘은 것, `급등`과 `급락`은 일주일 등락이 같은 업종 평균과 10%p 넘게 벌어진 것이에요. 다섯 번, 두 주, 두 배 같은 숫자는 임시로 정한 값이에요.

**시나리오 파일 (`app/bench/story.json` → `data/track.json`)** — 리포트를 낼 때 `python3 scripts/bench_story.py report.json --made 낸날 --basis 종가날`로 `story.json`을 만들어 함께 올려요(매일 리포트가 발행할 때 스스로 불러요). 그 뒤로는 시세를 받을 때마다 `scripts/bench_update.py`의 `track()`이 종가와 맞춰 보고 `track.json`을 만들어요. 두 단계 모두 AI를 쓰지 않아요. 이야기에 짧은 이름(`short`, '반도체 반등'처럼 주식 용어로)을 적어 두면 목록에 그 이름이 나와요. 빠진 종목은 까닭과 함께 다섯 거래일 동안 '최근 제외'에 남아요. 종목과 까닭, 접을 가격만 적고 보유 종목이나 금액은 적지 않아요.

**로고 (`app/bench/logo/`)** — npm의 `us-stock-logos`(MIT)를 `scripts/bench_logos.py`로 한 장에 모은 거예요. 종목이 새로 들어왔을 때만 다시 만들어요. 로고와 상표의 권리는 각 회사에 있어요.

**선 (`lines.json`)** — 형식은 위 1장과 같아요. 새 작업대가 더 쓰는 칸만 적어요.

| 칸 | 뜻 |
|---|---|
| `extend_left` | `true`면 왼쪽으로도 끝까지 이어요(연장선) |
| `locked` | `true`면 끌어도 움직이지 않아요 |
| `logScale` (`fib`) | `true`면 되돌림을 비율로 나눠요. 없으면 예전처럼 차이로 나눠요 |
| `ticker`가 `QQQ.US`·`SPY.US`·`IWM.US` | ETF 차트에 그은 선이에요. 예전 코드가 `QQQ`를 `NQ=F`로 바꿔 읽어서 이름을 달리해요 |

**주문 계획 (`plans.json`)** — 이 저장소에는 없어요. 사용자 브라우저(`cr_plans_v1`)와 비공개 동기화 저장소에만 있어요. 화면에 그은 그대로를 적은 것이고, 실제로 PC에 걸린 것은 아래의 `orders.json`이에요.

```json
{ "version": 1, "plans": [
  { "id": "a1", "ticker": "NVDA", "kind": "buy", "on": true, "risk": 1, "market": false, "seq": 1,
    "p1": {"time": "2026-11-20", "price": 171.2}, "p2": {"time": "2026-12-15", "price": 150.4},
    "link": "ln_x", "q": 0, "memo": "", "since": "2026-12-28", "updated_at": "…" },
  { "id": "a2", "ticker": "NVDA", "kind": "stop", "touch": false, "p1": {"time": "2026-12-21", "price": 133.1}, "p2": null, "since": "2026-12-28" }
] }
```

- `kind`: `buy`(사는 선) · `stop`(손절) · `take`(익절) · `rr`(손익비 상자, `p3`가 손절가) · `note`(진입 근거 메모)
- `note`는 선이 아니라 글이에요. 매수 주문이 체결되면 그 주문의 `memo`가 `{ "id": "note-a1", "ticker", "kind": "note", "memo", "since", "updated_at" }`로 남고, [내 포트폴리오]의 종목 카드에서 적거나 고칠 수 있어요. 차트에는 그리지 않아요
- `market`: `true`면 시장가. `split`도 `true`면 시가와 종가에 절반씩 사는 시가·종가 분할이에요
- 그날 값: `p2`가 없으면 `p1.price`, 있으면 두 점을 **거래일 순번과 로그 가격**으로 이은 값
- `on`: 저장한 계획만 `true`. `risk`: 하드 스탑에서 잘릴 때 계좌에서 잃는 몫(1 또는 2 %). 직접 정했으면 `null`이고 `pct`(계좌 비중)를 써요
- `touch`: `false`면 종가로 확인하고 다음 시가에, `true`면 장중에 닿을 때 바로. `since`: 이 날 뒤의 봉부터 닿았는지 봐요
- 규칙(하드 스탑 = 하루 폭 네 배, 5~15% 안)은 `app/bench/app/engine.js`가 기준이에요
- `way`: 주문을 넣을 때 정해진 방식. `stop`(넘어서면 삼) · `limit`(내려오면 삼) · `now`(시장가) · `oc`(시가·종가 분할). `cap`: 그때 화면이 보여 준 주식 비중 한도(%). `ordered_at`: 주문한 시각
- 계좌 크기, 수량, 금액은 어디에도 적지 않아요

**주문과 PC 프로그램 (2026-12-30)** — 이 페이지는 토스 키를 모르고 토스에 직접 주문하지 않아요. 사용자의 PC에 설치한 '토스 매매' 프로그램이 정규장에서 가격을 보다가 넣어요. 프로그램 소스는 이 저장소에 없고 사용자의 PC에 있어요.

| 파일 | 있는 곳 | 쓰는 쪽 | 내용 |
|---|---|---|---|
| `orders.json` | 비공개 저장소 `main` | 페이지(`app/js/trade.js`) | 종목마다 한 장인 서명한 주문. 기기 연결 요청도 여기로 가요 |
| `pc.json` | 비공개 저장소 `pc` 가지 | PC 프로그램 | 모드, 장 시간, 보유 종목(티커·평단·계좌 비중), 주문 상태, 체결, 알림. 늘 새로 덮어써서 기록이 쌓이지 않아요 |
| `px.json` | 비공개 저장소 `pc` 가지 | PC 프로그램 | 작업대에 있는 모든 종목의 지금 가격. 정규장과 그 앞 한 시간 반 동안 1분마다 |
| `log.json` | 비공개 저장소 `pc` 가지 | PC 프로그램 | 날마다의 계좌 수익률과 끝난 매매. 장이 끝난 뒤와 새로 사고판 뒤에 다시 세요 |

```json
{ "id": "NVDA", "dev": "d_ab12…", "at": "2026-12-29T15:31:02.123Z", "sig": "…",
  "body": "{\"v\":1,\"t\":\"NVDA\",\"at\":\"…\",\"mode\":\"sim\",\"guard\":true,\"buys\":[{\"id\":\"a1\",\"way\":\"limit\",\"a\":[\"2026-11-20\",171.2],\"b\":null,\"risk\":1,\"cap\":50,\"at\":\"…\"}],\"stop\":{\"touch\":false,\"a\":[…],\"b\":null},\"take\":null,\"sell\":null}" }
```

- `body`는 서명한 글자 그대로예요. 고치거나 다시 만들면 서명이 맞지 않아 PC가 받지 않아요. 고칠 때는 그 종목의 주문 전체를 새로 써서 다시 서명해요
- 기기마다 자기 열쇠(ECDSA P-256, 브라우저 밖으로 꺼낼 수 없음)를 써요. PC 창에 뜬 여덟 글자 코드를 한 번 넣으면 공개 열쇠가 등록돼요
- `mode`가 PC의 지금 모드와 다르면 받지 않아요. 모의와 실전은 PC의 창에서만 바꿔요
- `guard`: `true`면 손절선과 하드 스탑에서 PC가 전량 팔아요. 페이지에서 산 종목은 저절로 켜지고, 원래 갖고 있던 종목은 사용자가 켜야 걸려요
- 화면은 `plans.json`(그은 것)과 마지막으로 보낸 주문을 견줘서 다르면 [정정하기]를 보여요(`app/bench/app/deal.js`)
- 규칙은 화면과 PC가 같은 `engine.js`를 써요. 고치면 그 파일의 `V`를 올리고 PC의 것도 새로 넣어야 해요. 번호가 다르면 화면이 알려요
- **시가·종가 분할(`way: "oc"`)**: 주문한 뒤 처음 오는 시가와 종가에 절반씩 사요(장중에 주문하면 그날 종가, 다음 거래일 시가 차례). 시가 몫은 장이 열리고 30분 안에, 종가 몫은 마감 2분 전부터 1주 단위로 사요. 종가 몫에서 1주가 안 되는 금액은 토스가 마감 한 시간 전까지만 받아서 그때 사요. 놓친 절반은 미루지 않고 취소해요. 손절은 첫 절반이 체결된 때부터 걸려요

```json
{ "v": 1, "at": "…", "d": ["2026-04-22", "2026-04-23"], "r": [0, -0.31],
  "trips": [{ "t": "NVDA", "a": "2026-05-04", "z": "2026-05-20", "p": 171.2, "x": 183.9, "g": 0.0721, "n": 2 }],
  "open": { "AMD": "2026-12-01" }, "tail": { "005930": { "d": ["…"], "c": [71000] } }, "gap": 0, "odd": 0 }
```

- `log.json`의 `r`은 그날 계좌 수익률(%)이에요. 현금까지 넣은 계좌 전체로 세고, 넣고 뺀 돈과 환전은 수익으로 치지 않아요. `trips`는 처음 산 날(`a`)부터 다 판 날(`z`)까지를 한 번으로 센 것이고 `g`는 수수료를 뺀 수익률이에요
- `s`·`idle`: 계좌가 비어 있던 때가 열 거래일 넘게 있었으면, 그 마지막 날의 차례(`d`의 순번)와 그 기간이에요. 화면은 그 뒤부터 세요. 돈이 없던 때를 0%로 이어 붙여 지수와 견주면 가만히 있던 것이 실력처럼 보이기 때문이에요. 돈을 넣어 둔 채 현금으로 쉰 때는 빼지 않아요
- `open`: 지금 들고 있는 종목을 처음 산 날. `tail`: 작업대에 없는 종목의 최근 종가. `gap`·`odd`: 토스 기록과 지금 잔고가 맞지 않는 정도와 종목 수. 크면 화면이 알려요
- 수량과 금액은 PC 안에서 세고 버려요. `log.json`에도 날짜, 비율, 한 주 가격만 있어요
- [내 포트폴리오](`app/js/portfolio.js`)는 보여 주기만 해요. 계좌 수익률(지수와 비교), 보유 종목, 매매 성적 세 덩어리예요. 사고팔기와 선은 모두 차트 작업대에서 해요. 예전에 직접 적은 목록(`portfolio.json`)은 토스에 없는 종목만 '직접 적음'으로 보여 주고, 여기에 새로 저장하지 않아요. 토스 기록에 같은 때 사서 판 매매가 있으면 그 목록에서 저절로 빼고, 적어 둔 메모는 `note`로 옮겨 매매 성적에 남겨요
