# G' 재실행 수정 지시 (F5 Python Q1~Q22 + G 독립 감사 지적 사항)

## 1. E3 확정 수정
- **Q5 전제 태그 고정 열거값 엄수:** `playbooks[STRESS].macro_premise.premise_tags`는 반드시 아래 고정 열거값만 쓰세요:
  - `credit`: `"CRUNCH_FREEZE"` (또는 `"STRESS_WIDENING"`)
  - `ai_capex`: `"CONTRACTION_CUT"`
  - `earnings`: `"RECESSION_DROP"` (또는 `"MARGIN_SQUEEZE"`)
  - `liquidity`: `"DRAINING"`
- **Q2 하루 늦은 지표 날짜 꼬리표:** `header.summary`(및 모든 문장)에 하이일드 가산금리(`3.76%`)를 쓸 때 반드시 `(12/10 기준)`을 붙이세요.
- **Q16 베팅 장 공통 축 단어 일치:** `dissections`의 `axis_keyword`는 실제 베팅 장(`ch02_bet`) 제목·본문에 등장하는 단어로 맞추세요 (`PANW`: `"구독"`, `FTNT`: `"현금"` 또는 `"청구"`).
- **A2 독립 해부 ROIV 1차 원문 URL 교체:** `ROIV`의 `non_macro_primary_cite`는 EDGAR 목록 주소가 아닌 2Q FY26 10-Q(`2026-11-09`) 원문 문서 URL과 매출·순현금 `$4.2B`·부채 `$0` 공시 근거로 명시하세요.
- **A3 `considered_dropped` 시총 상위 5 독립 조건 검토 명시:** `AAPL`·`MSFT`·`GOOGL`·`NVDA`·`AMZN` 각각에 대해 10년 갈래 민감도 `'-'` 유무(모두 0개)와 독립 해부 미선정 이유(1차 자료상 거시 독립성 부족 또는 설비투자·광고 경기 민감성 등)를 한 줄씩 명시하세요.
- **A5·A6 플레이북 조건 정합성:**
  - `BASE`·`PIVOT` 동시 충족 시 방어 우선 타이브레이커(`STRESS > SLOWDOWN > BASE > PIVOT`) 적용 및 `PIVOT` 승격 `US02Y < 4.35`(5d) AND `SMH > 480`(3d)로 겹침 제거.
  - `MS_BASE_A01`은 이미 안전한 4.25가 아니라 의미 있는 거리(예: `BAMLH0A0HYM2 < 4.00` 또는 `PANW`/`FTNT` 3M 상대수익 `+5%p`)로 조정하고, `MS_SLOW_A01`은 `quarterly_facts`에 실재하는 `US02Y`·`BAMLH0A0HYM2`·`XLP`·`SMH` 타깃만 쓰세요(`UNRATE` 제외).
- **A8 `big_predictions` 컨센서스 표기 정합:** 컨센서스 숫자와 출처가 있는 예측(`US02Y` 등)에만 `consensus_value`/`consensus_source`를 달고, 회사 가이던스 대비 예측(`PANW`·`FTNT`)은 `kicker`에 '가이던스 대비'로 정확히 맞추세요.

## 2. F2 저자 수정 (`F2_dissect_PANW`, `F2_dissect_FTNT`만 재집필)
- **Q4 밸류에이션 금지어 제거:** `'싸게'`, `'비싸게'`, `'싸다'`, `'비싸다'` 표현을 본문에서 완전히 제거하세요(12/2 원칙 — 예: "비싸게 산 성장" → "높은 대가를 치른 인수", "싸게 사 둔 재고" → "이전 원가로 확보한 재고").
- **Q11 FTNT 정직한 단서 태그 필수:** `FTNT`는 Python 판정이 `'되돌림'`이므로, `'미반영'` 표현을 절대 쓰지 말고, 불리한 사실(고점 대비 조정·제품 마진 하락·리프레시 역기저 우려)을 담은 정직한 단서 문단을 반드시 `<!-- caveat:start -->` 와 `<!-- caveat:end -->` 주석으로 감싸세요!

## 3. F4 그림 편집관 수정
- **Q7 `belief_vs_outcome` 출처·fact 필수:** `belief_vs_outcome` 4개 분기 행마다 `belief_cite`는 정수 배열(`[1, 2]`)로, `outcome_fact`는 `"quarters.2026-Q1.indices.SPY.ret"`~`"quarters.2026-Q4.indices.SPY.ret"` 형식으로 반드시 채우세요!
- **Q8 `rel_bars` 기간 금지:** `rel_bars`의 `window`는 절대 `"5d"`나 `"1d"`를 쓰지 말고 반드시 **`"3m"`**으로 넣으세요!
- **Q14 `earnings_track` 4회 발표 + 비교군 필수:** `PANW`, `FTNT`, `ROIV` 세 `earnings_track` 블록 모두 `quarters`가 아니라 **`reports` 배열(정확히 최근 4개 분기 발표, 각 항목에 `date`, `period`, `fiscal_label`, `rev`, `op_margin`, `fcf`, `fcf_def`, `guide`, `review`, `cite`)**과 **`peers` 배열(비교군 1~2곳, 예: PANW→`["CRWD","FTNT"]`, FTNT→`["PANW","CRWD"]`, ROIV→`["VRTX","INSM"]`)**를 dossier 1차 숫자로 빠짐없이 채우세요!
- **Q21 `missed_table` 빈칸 0개:** `missed_table` 13개 행 전부에서 `cause`(예: 잡았다면 `"관찰·시나리오 포착"`, 뺐다면 `"후보 탈락(사유)"`, 후보에도 없었다면 5가지 원인 중 하나), `why_up`(오른 이유 1줄), `cite`(비어 있지 않은 출처 문자열 또는 번호 배열 — `[]` 금지!)를 빠짐없이 채우세요!
