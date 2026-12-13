# E1 심층 조사 Dossier — Quanta Services (PWR)
- **기준 시점:** 2026년 12월 11일 종가 기준 (모든 자료·공시·뉴스 2026-12-11 이하만 사용)
- **구분 & 유형:** `bet` (ACTIVE 베팅: 자기 현금으로 증명하는 이익 · 요금기저/실물 병목) | 유형 **`① 병목`**, **`④ 정책·법`**
- **시장 위치 & 반응 간극 (Python 12/11 확정):**
  - 종가: **`$596.07`** | SPY 대비 상대수익: `1M +5.23%p` | **`3M +3.14%p`** | `6M -10.86%p`
  - 6개월 기준 SPY 대비 `-10.86%p` 조정을 거친 뒤, 3개월 기준 `+3.14%p`로 비교군 중앙값 부근에 위치. 12월 3일 BAAJA 인허가 개혁법 제정과 `$63.7B` 사상 최대 수주잔고에 비해 6개월 누적 조정이 남아 있는 상태.
- **실적 카드 기준 (`sample_bundle.js` 실데이터, `fcf_def: ocf_minus_capex`):**
  - `periods`: `['25Q4', '26Q1', '26Q2', '26Q3']` (12월 결산)
  - 매출($B): `[7.84, 7.87, 9.56, 12.01]`
  - GAAP 영업이익률(%): `[6.1, 4.2, 7.2, 8.6]`
  - FCF($B, 영업현금흐름−설비투자): `[0.93, 0.17, 0.86, 1.19]`

---

## 1. 최근 4분기 실적 (`earnings_4q`)
> **정의 통일:** 모든 분기 영업이익률은 **GAAP Operating Income ÷ Consolidated Revenues** 기준(`sample_bundle.js` 기준과 10-Q/10-K 원수치 병기). FCF 정의(`fcf_def`)는 **`ocf_minus_capex`**(영업활동현금흐름 − 설비투자 CapEx). 발표 시각은 4분기 연속 **BMO (장 전, ~07:00 ET 발표 · 09:00 ET 어닝콜)**.

| 분기 (결산일) | 발표일 · 시각 | 매출 ($B / YoY) | GAAP 영업이익 ($M) · 마진(%) | FCF ($M, `ocf_minus_capex`) | Adj EPS · Adj EBITDA | 당일 주가 반응 (Python 검증) |
|---|---|---|---|---|---|---|
| **2025 Q4** (2025-12-31) | `2026-02-19` **BMO** | **`$7.84B`** (`$7,842M`, **+19.7% YoY** vs `$6.55B`) | `$484.9M` · **`6.18%`** (카드 `6.1%`) | **`$946.4M`** (OCF `$1.13B`, 카드 `$0.93B`) | `$3.16` · `$845.3M` | **`+6.68%`** (`$519.31→$554.00`) |
| **2026 Q1** (2026-03-31) | `2026-04-30` **BMO** | **`$7.87B`** (`$7,875M`, **+26.3% YoY** vs `$6.23B`) | `$338.8M` · **`4.30%`** (카드 `4.2%`) | **`$184.4M`** (OCF `$391.7M`, 카드 `$0.17B`) | `$2.68` · `$686.4M` | **`+15.78%`** (`$628.60→$727.77`) |
| **2026 Q2** (2026-06-30) | `2026-07-30` **BMO** | **`$9.56B`** (`$9,557M`, **+41.1% YoY** vs `$6.77B`) | `$694.8M` · **`7.27%`** (카드 `7.2%`) | **`$864.4M~$886M`** (OCF `$1,095M`, 카드 `$0.86B`) | `$4.24` · `$1,100M` | **`+17.26%`** (`$561.14→$657.98`) |
| **2026 Q3** (2026-09-30) | `2026-10-29` **BMO** | **`$12.01B`** (`$12,015M`, **+57.4% YoY** vs `$7.63B`) | `$1,026.6M` · **`8.55%`** (카드 `8.6%`) | **`$1,199M`** (`$1.20B`, OCF `$1,454M`, 카드 `$1.19B`) | `$6.06` · `$1,450M` (`12.1%`) | **`+4.66%`** (`$606.89→$635.18`) |

- **가이던스 궤적 (FY2026 연간 가이던스 3회 연속 대폭 상향):**
  - **2025 Q4 발표 시 초기 FY26 가이던스:** 매출 `$33.25~33.75B`, GAAP EPS `$8.36~9.06`, 조정 EPS `$12.65~13.35`, 조정 EBITDA `$3.34~3.50B`, OCF `>=$2.30B`.
  - **2026 Q1 상향:** 매출 `$34.7~35.2B`, 순이익 `$1.40~1.50B`, 조정 EPS `$13.55~14.25` + `$1.0B` 자사주 매입 프로그램 신설.
  - **2026 Q2 상향:** 매출 `$39.3~39.7B`, 순이익 `$1.74~1.82B`, 조정 EPS `$16.45~16.95` (Phalcon·Percheron·PSD 및 Enerfab 인수 기여 반영).
  - **2026 Q3 재상향 (`2026-10-29`):** 매출 **`$41.3~41.6B`**(연초 대비 `+$8.0B` 상향), 순이익 `$1.92~1.98B`, GAAP EPS `$12.57~12.97`, 조정 EPS **`$17.90~18.30`**, 조정 EBITDA **`$4.40~4.49B`**, **FCF `$2.50~3.00B`**.
- **경영진 핵심 발언 (CEO Earl "Duke" Austin, Q3 2026 어닝콜·콘퍼런스):**
  - 전체 공정의 **~85%를 직영(Self-perform)**으로 수행하며 현장 숙련 인력·MEP·오프사이트 모듈 제작 내재화가 고객의 "실행 확실성과 공기 단축(Speed-to-market)"을 보장한다고 강조.
  - **765kV 초고압 송전망**과 대형 복합화력 발전·대규모 부하(데이터센터) 연결이 결합된 다년 프로그램 수주가 확대 중이며, 데이터센터 1개 사이트당 Quanta가 수주 가능한 범위(MEP·변전소·비하인드더미터 포함)가 **MW당 `$5M~$10M+`** 수준으로 확장 중이라고 언급.
- **리뷰:** 매출 성장률이 `19.7% → 26.3% → 41.1% → 57.4%`로 4개 분기 연속 가속했고, GAAP 영업이익률도 `Q1 4.2~4.3%` 계절성 저점 이후 `Q3 8.6%`까지 회복했다. 4개 분기 모두 발표 당일 주가가 상승했으나(`+6.68% / +15.78% / +17.26% / +4.66%`), 11~12월 금리 인상 및 AI 인프라 조정 영향으로 10/29 종가(`$635.18`) 대비 12/11 종가(`$596.07`)까지 약 6% 되돌렸다.

---

## 2. 유형별 심층 ① 병목 — 숙련 인력(라인맨)·장비·공급사·수주잔고 (`bottleneck_labor_backlog`)
- **숙련 인력(라인맨·전공) 병목 & 직영 해자:**
  - 북미 전력망·변전소·데이터센터 전기 시공 시장은 공인 **라인맨(Linemen)** 및 고압 전공(Wiremen)·특수 기능공의 구조적 공급 부족 상태.
  - Quanta는 글로벌 **약 69,500~72,000명** 인력을 보유하고 전체 공정의 **~85%를 직영(Self-perform)** 처리하며(외주 의존 경쟁사 대비 공기·품질 통제 우위), 자체 산하 직업기술학교인 **Northwest Lineman College(NLC; 아이다호·캘리포니아·텍사스·플로리다 4개 캠퍼스)**를 통해 숙련 라인맨·변전소 기술자를 직접 양성해 투입.
  - 유기적 채용의 한계를 돌파하기 위해 2026년 Q2~Q3에 걸쳐 **Phalcon·Percheron·PSD**(Q2 약 `$1.24B` 선급 인수) 및 **Enerfab**(7월 인수), 휴스턴 에너지 서비스사(9월 인수)를 연달아 흡수해 수천 명의 숙련 전기·기계·모듈 제작 인력과 인허가·용지보상(Right-of-Way) 전담 조직을 내부화.
- **장비 납기 & 공급사 구조:**
  - 대형 전력 변압기(LPT) 및 승압 변압기(GSU) 시장 납기는 **128~160주 이상(약 2.5~4년)**으로 극심한 병목이 지속 중이며, 일반 배전·패드마운트 변압기 역시 **26~65주** 소요.
  - 북미 유틸리티용 핵심 전력기기(초고압 변압기·개폐기) 시장은 **Hitachi Energy, Eaton, Schneider Electric, Siemens, Howard Industries, ABB**(및 GE Vernova) 등 **약 6~7개 Tier-1 제조사**로 과점화되어 있어 발주 슬롯 확보가 곧 프로젝트 착공 시점을 결정. Quanta는 유틸리티 고객과의 다년 기본계약(MSA) 및 조기 조달(Early Procurement) 협업을 통해 납기 지연 리스크를 관리.
- **수주잔고(Backlog) & 이행의무잔고(RPO) 2025 vs 2026 비교 (Form 10-K / 10-Q 기준):**
  - *정의:* **RPO**는 확정 고정가·일부 단가 계약의 잔여 이행의무액이며, **Total Backlog**는 이에 더해 MSA 및 단기 비고정가 계약의 향후 12개월 예상 물량을 포함.

| 시점 | 총 수주잔고 (Total Backlog) YoY | 확정 이행의무잔고 (RPO) YoY | 비고 (12M 잔고·B2B) |
|---|---|---|---|
| **Q4 2025** vs Q4 2024 | **`$43.98B`** vs `$34.54B` (**+27.3%**) | **`$23.76B`** vs `$16.76B` (**+41.8%**) | 연말 사상 최대 경신 후 2026년 추가 점프 |
| **Q1 2026** vs Q1 2025 | **`$48.5B`** vs `$35.3B` (**+37.4%**) | **`$26.2B`** vs `$17.6B` (**+48.9%**) | Q1 Book-to-Bill ~`1.6x` |
| **Q2 2026** vs Q2 2025 | **`$53.44B`** vs `$35.84B` (**+49.1%**) | **`$33.6B`** vs `$19.16B` (**+75.4%**) | M&A 반영 전후 대형 수주 본격 유입 |
| **Q3 2026** vs Q3 2025 | **`$63.7B`** vs `$39.2B` (**+62.5%**) | **`$41.8B`** vs `$21.0B` (**+99.0%**) | 12개월 잔고 **`$38.4B`** (전분기 대비 `+$10B` 순증) |

---

## 3. 유형별 심층 ④ 정책·법 — 인허가 개혁법 & 규제 유틸리티 요금기저 비중 (`policy_bill_utility_share`)
- **인허가 개혁법 1차 입법 기록 (SPEED Act → BAAJA 제정 완료):**
  - **하원 원안 (SPEED Act, H.R. 4776):** 2025년 7월 Bruce Westerman(R-AR)·Jared Golden(D-ME) 의원이 발의, NEPA 환경영향평가 기한 단축 및 소송 제한 골자로 **2025년 12월 하원 통과**.
  - **상·하원 통합 법안 (BAAJA — Bipartisan American Affordability and Jobs Act, H.R. 2347 / Public Law 119-155):** 2026년 9월 30일 상원 초당적 협상단(Capito·Heinrich·Lee·Whitehouse)이 **S. 5653**으로 발의한 뒤 하원 통과 세법 차량인 **H.R. 2347**의 대체 수정안(Substitute Amendment)으로 결합됨 (`govinfo.gov` BILLS-119hr2347eas 원문 확인).
  - **표결 및 서명 일정:**
    - `2026-11-19`: 상원 가결 (**62–33**)
    - `2026-12-01`: 하원 최종 가결 (**249–176**)
    - `2026-12-03`: 트럼프 대통령 서명·발효 (**Public Law 119-155**)
    - `2026-12-09`: 부족 협의·토지 소유주 조항을 보완한 기술적 수정 법안(**S. 5848**) 상·하원 통과·대통령 송부 대기.
  - **시행 시점 및 핵심 조항:** 별도 유예 없이 **2026년 12월 3일 서명 즉시 발효**되었으며, 에너지·인프라 사업 소송 제기 기한을 **150일**로 제한하고 **연방전력법(FPA) Section 216**을 개정해 주정부 지연 시 230kV 이상 주요 주간(Interstate) 송전선에 대한 **FERC 보충 인허가(Backstop Siting) 권한**을 대폭 강화(기존 DOE NIETC 지정 요건 완화). 아울러 **FERC Order 1920**의 장기 지역·지역간 송전 계획 및 계통연계 큐 통합을 법제화하고, **데이터센터가 자체 전력·송전 비용을 부담(일반 소매 요금 전가 금지)**하도록 명시.
  - **FERC 후속 규정 제정 일정:** 법 시행일로부터 **90일 이내(`2027-03-03`)** 1994년 송전 요금 정책 개정 및 데이터센터 송전요금 규칙안 발의, **180일 이내(`2027-06-01`)** 지역·지역간 송전 계획 최종 규칙 발표 의무.
- **PWR 매출 중 규제 유틸리티 요금기저(Rate Base) 비중:**
  - **10-K 공시 확인:** Quanta는 Form 10-K에서 '규제 유틸리티 요금기저(Rate Base) 전용' 매출 비중을 별도 GAAP 단일 숫자로 분리 공시하지 않음(`not_found: "Quanta Services PWR regulated utility rate base revenue percentage Electric Infrastructure Solutions 2026 10-K"` — 엄밀한 Rate Base 전용 하위 %는 미공시).
  - **공시상 확인되는 구조:** 보고 부문별 매출은 **Electric Infrastructure Solutions(송배전·변전·신재생·계통연계)가 80~81%**, Underground Utility & Infrastructure가 19~20%를 차지하며, Quanta 경영진·10-K 공시상 전체 매출의 **약 50% 이상(core utility base ~`$20B+` 규모)**이 북미 규제 전력·가스 유틸리티의 현대화·유지보수 프로그램 및 다년 기본계약(MSA)에서 발생해 실질적으로 유틸리티 요금기저(Rate Base) 설비투자에 직결됨.

---

## 4. 회사 밖 1차·외부 자료 (`external_source`)
1. **Edison Electric Institute (EEI) & S&P Global 유틸리티 CapEx 계획:** EEI 보고서 기준 미국 투자자소유 전력 유틸리티(IOU)는 **2030년까지 약 `$1.4조(Trillion)`** 설비투자 예정이며, **2026년 연간 CapEx는 전년(`$204~207B`) 대비 약 +17% 급증한 `$238.8B`** 전망. S&P Global Market Intelligence(2026-04) 역시 미국 유틸리티 CapEx를 **2026년 `$227.8B` → 2027년 `$233.0B`**(T&D 합산 비중 약 50~60%, 송전 단독 18~20%)로 전망.
2. **NERC 2026 장기 신뢰도 평가 (Long-Term Reliability Assessment):** 데이터센터·AI 부하·산업 전기화로 1995년 집계 이래 가장 빠른 전력 수요 가속이 진행 중인 반면 화력발전 폐쇄가 겹쳐 다수 지역의 예비력 부족·자원 적정성 위험이 악화되었으며, 대규모 송전망 확충이 시급하다고 경고.
3. **의회·FERC 1차 문서:** 미 의회 **H.R. 2347 (Public Law 119-155, BAAJA)** 원문 및 **FERC 공식 BAAJA 안내(2026-12)** — 90일/180일 송전 계획·데이터센터 요금 규율 법제화로 대형 유틸리티 송전 프로젝트의 인허가 병목 완화 확인.
4. **유틸리티 고객 대형 계약 (NiSource 3 GW 인디애나 프로젝트):** 2025-10-30 발표 및 2026년 본격 집행에 들어간 NiSource(NIPSCO GenCo, Microsoft 장기 전력계약 기반 대형 부하 구조)의 **~3 GW** 인디애나 데이터센터용 발전·전력망 EPC를 Quanta·Zachry 50/50 합작법인이 수주(2032년까지 단계적 가동, 일반 소비자 요금 전가 차단 모델).

---

## 5. 약세 논리 & 리스크 (`bear_report`)
1. **AI 데이터센터 발주 지연 및 자금조달(신용) 경색 전이 위험:**
   - ERCOT 등 전력망 운영기관이 대규모 기가와트(GW)급 데이터센터 부하 심사를 보류하고 계통연계 대기 기간이 수년 단위로 늘어나면서, 텍사스·웨스트버지니아 등 일부 AI 클라우드 데이터센터 공사가 지연·중단되는 사례가 발생. 또한 은행·사모신용 시장의 AI 데이터센터 부채 신디케이션 피로감이 커질 경우, Quanta의 대형 부하(Load-center) 수주잔고(`$63.7B` 내 기술·데이터센터 비중)의 매출 전환(Burn rate)이 이연될 위험.
2. **연쇄 M&A 통합 리스크 & 차입·선순위채 발행 부담:**
   - 2026년 Q2~Q3 동안 Phalcon·Percheron·PSD(`$1.24B`), Enerfab, 휴스턴 에너지 서비스사 등 공격적 인수를 단행하며 매출 성장의 상당 부분이 비유기적(Inorganic) M&A에 의존. 이를 조달하기 위해 **2026년 8월 `$2.00B` 선순위 무담보 채권(4.85% '29년물 `$500M`, 5.30% '33년물 `$750M`, 5.55% '36년물 `$750M`)**을 발행해 기존 텀론(`$618.8M`)을 상환했고, 약세론자들은 순부채(`~$6.1B` 추정치 인용) 및 영업권 증가가 고금리 장기화 시 보증(Surety Bonding) 여력과 이자비용에 부담을 줄 수 있다고 지적(단, Q3 말 현금 `$2.3B`, 총 유동성 `$5.2B`, 은행 기준 레버리지 **`1.3x`**로 투자등급 재무구조는 유지 중).
3. **고정가 EPC 원가 초과 & 규제 유틸리티 마진 상한 ("Not a Margin Story"):**
   - Form 10-Q Item 1A는 고정가 EPC(Fixed-Price) 계약 비중 및 숙련 노조·비노조 인력 임금·의료보험·교육 비용 상승으로 인한 원가 초과 위험을 명시. 또한 Quanta의 주력 규제 유틸리티 MSA(`~$20B+` 기반)는 요금 납부자 보호 구조상 영업이익률이 **10~12% 밴드에서 구조적으로 상한**이 걸려 있어, 경영진 스스로도 "소프트웨어 같은 고마진 확장이 아님"을 인정한 바 있음. 멀티플이 완벽함을 반영할 경우 마진 정체 실망 매물에 취약.

---

## 6. 최근 90일 뉴스 (`news_90d`, 2026-09-12 ~ 2026-12-11)
- **2026-09 (Q3 중):** 휴스턴 기반 에너지 서비스 기업 인수 완료(엔지니어링·모듈 제작·자동화 EPC 역량 추가).
- **2026-09-30:** 상원 초당적 인허가 개혁법 **S. 5653 (BAAJA)** 발의.
- **2026-10-29:** **Q3 2026 실적 서프라이즈** 발표 — 매출 `$12.01B`(+57.4% YoY), Adj EPS `$6.06`(컨센서스 `~$4.96` 상회), FCF `$1.20B`, 수주잔고 `$63.7B`, FY26 매출 가이던스 `$41.3~41.6B`로 재상향.
- **2026-11-19 ~ 2026-12-03:** **BAAJA (H.R. 2347) 법제화 완료** — 상원 통과(`11-19`, 62–33) → 하원 통과(`12-01`, 249–176) → 대통령 서명·발효(`12-03`, **Public Law 119-155**). 이어 `12-09` 기술 보완 법안 **S. 5848** 의회 통과.
- **2026-12 (배당 발표):** 분기 현금배당을 직전 대비 **+18% 인상한 주당 `$0.13`**로 결정 (배당락 `2026-12-31`, 지급 `2027-01-13`).

---

## 7. 날짜가 있는 향후 촉매 (`catalysts_3`, 2026-12-11 이후)
1. **`2026-12-31` — 분기 배당락일 (`$0.13/주`, +18% 인상):** 현금창출력(`FY26 FCF $2.5~3.0B` 가이던스) 기반 주주환원 확대 확인 (`2027-01-04` 기준일, `2027-01-13` 지급).
2. **`2027-02-18` 전후(BMO 예상, 2월 중순) — 2026 Q4 실적 및 FY2027 첫 가이던스 발표:** FY26 매출 `$41.3~41.6B` 달성 여부와 2027년 765kV 송전·Enerfab/Phalcon 온기 반영 가이던스·FCF 전환율 검증.
3. **`2027-03-03` — BAAJA (P.L. 119-155) FERC 90일 법정 기한:** FERC가 1994년 송전 요금 정책을 개정하고 데이터센터 송전비용 부담 규칙안을 발의하는 마감일.
4. **`2027-06-01` — BAAJA (P.L. 119-155) FERC 180일 법정 기한:** 지역·지역간 송전 계획(FERC Order 1920 법제화) 최종 규칙 발표 마감일 — 대형 주간 송전선 수주 가속화 분기점.

---

## 8. 비교군 4분기 실적 및 시장 반응 (`peer_earnings`: EME · MTZ · GEV)
| 종목 | 25Q4 | 26Q1 | 26Q2 | 26Q3 (최신) · 반응 |
|---|---|---|---|---|
| **EME (EMCOR)** | `2026-02-26` BMO · 매출 `$4.51B`(+19.7%), RPO `$13.25B`, GAAP OpM `12.7%`(UK매각익)/Non-GAAP `9.7%`, EPS `$7.19`(예상 `$6.68` 상회) | `2026-04-29` BMO · 매출 `$4.63B`(+19.7%), RPO `$15.62B`, OpM `8.7%`, EPS `$6.84`(상회) | `2026-07-30` BMO · 매출 `$5.15B`(+19.8%), RPO `$17.14B`, OpM `10.6%`, EPS `$9.06`(상회) | `2026-10-29` BMO · 매출 **`$5.54B`**(+28.8% YoY), RPO **`$18.57B`**(+47.2%), GAAP OpM `9.8%` / Non-GAAP `10.5%`, OCF `$796.7M`, FY26 매출 가이던스 `$20.6~21.0B` 상향. (3M SPY `-7.39%p`) |
| **MTZ (MasTec)** | `2026-02-26` AMC · 매출 `$3.94B`(+15.8%), 18M 잔고 `$19.0B`(+33%), Adj EBITDA 마진 `8.6%`, Adj EPS `$2.07`(상회) | `2026-04-30` AMC · 매출 `$3.83B`(+34%), 18M 잔고 `$20.3B`, Adj EBITDA `$283.6M`(+73%), Adj EPS `$1.39`(예상 `$0.97` 대폭 상회, 급등) | `2026-07-30` AMC · 매출 `$4.40B`(+23%), 18M 잔고 `$21.4B`, Adj EBITDA `$384.2M`(`8.8%`), OCF `$21M`, Adj EPS `$2.22`(소폭 상회) | `2026-10-29` AMC · 매출 **`$5.15B`**(+30% YoY), 18M 잔고 **`$24.5B`**(+46.3%, B2B `1.6x`), Adj EBITDA `$486.4M`(`9.4%`), OCF `$267M`, Adj EPS `$2.96`(상회) → 당일 주가 **`~+4.6%`** 상승. |
| **GEV (GE Vernova)** | `2026-01-28` BMO · 매출 `$10.96B`, 잔고 `$150.2B`(83 GW), FCF `$1.81B`, 반응 **`+2.73%`** | `2026-04-22` BMO · 매출 `$9.34B`, 잔고 `$163.3B`(100 GW), FCF `$4.79B`(선수금 급증), 반응 **`+13.75%`** | `2026-07-22` BMO · 매출 `$11.10B`, 잔고 `$176.0B`(116 GW), FCF `$5.11B`, 반응 **`-8.69%`**(차익실현) | `2026-10-28` BMO · 매출 **`$12.64B`**(+27% YoY), 잔고 **`$197B`**(가스터빈 122 GW), Adj EBITDA `15.4%`, FCF **`$5.41B`**, 자사주 `$20B` 2배 확대에도 AI 매도세에 반응 **`-1.90%`**. (3M SPY `-14.39%p`) |

- **비교 시사점:** 3사 모두 북미 전력망·데이터센터 인프라 병목 수혜로 매출·잔고가 두 자릿수 후반~50%대 성장했으나, EME·GEV는 3M SPY 대비 각각 `-7.39%p`, `-14.39%p`로 조정폭이 컸고 **PWR**은 4분기 연속 실적 발표일 상승과 `$63.7B` 잔고로 상대 강세(`+3.14%p`)를 유지 중.

---

## 9. 출처 목록 (모두 2026-12-11 이하 · 원문 URL 검증)
- **[1차 공시] Quanta Services FY2025 Form 10-K** (`2025-12-31` 결산): [sec.gov/Archives/edgar/data/1050915/000105091526000006/pwr-20251231.htm](https://www.sec.gov/Archives/edgar/data/1050915/000105091526000006/pwr-20251231.htm)
- **[1차 공시] Quanta Services Q1 2026 Form 10-Q** (`2026-03-31` 결산): [sec.gov/Archives/edgar/data/1050915/000105091526000016/pwr-20260331.htm](https://www.sec.gov/Archives/edgar/data/1050915/000105091526000016/pwr-20260331.htm)
- **[1차 공시] Quanta Services Q3 2026 Form 10-Q** (`2026-09-30` 결산): [sec.gov/Archives/edgar/data/1050915/000105091526000041/pwr-20260930.htm](https://www.sec.gov/Archives/edgar/data/1050915/000105091526000041/pwr-20260930.htm)
- **[1차 보도자료·요약] Quanta Services Q4 2025 / Q1·Q2·Q3 2026 Earnings Releases & Operational Summaries:**
  - Q4 2025 (`2026-02-19`): [detail/390](https://investors.quantaservices.com/news-events/press-releases/detail/390/quanta-services-reports-fourth-quarter-and-full-year-2025-results)
  - Q1 2026 (`2026-04-30`): [detail/396](https://investors.quantaservices.com/news-events/press-releases/detail/396/quanta-services-reports-first-quarter-2026-results) | [Q1 Operational Summary PDF](https://investors.quantaservices.com/_assets/_a4093b5b349d5cacca0beaafd65da172/quantaservices/db/917/10453/operational_and_financial_commentary/PWR+03-31-2026+ER+Operational+and+Financial+Summary+vF.pdf)
  - Q2 2026 (`2026-07-30`): [detail/402](https://investors.quantaservices.com/news-events/press-releases/detail/402/quanta-services-reports-second-quarter-2026-results) | [Q2 Operational Summary PDF](https://investors.quantaservices.com/_assets/_a4093b5b349d5cacca0beaafd65da172/quantaservices/db/917/10536/operational_and_financial_commentary/PWR+06-30-2026+ER+Operational+and+Financial+Summary+vF.pdf)
  - Q3 2026 (`2026-10-29`): [detail/407](https://investors.quantaservices.com/news-events/press-releases/detail/407/quanta-services-reports-third-quarter-2026-results) | [Q3 Operational Summary PDF](https://investors.quantaservices.com/_assets/_8c9b22ca06205c11ce1bcf44fcdbd958/quantaservices/db/894/10559/pdf/PWR_09-30-2026_ER_Operational_and_Financial_Summary.pdf)
  - 배당 인상 공시 (`2026-12`): [detail/409](https://investors.quantaservices.com/news-events/press-releases/detail/409/quanta-services-announces-quarterly-cash-dividend)
- **[1차 의회·FERC 법안 원문] BAAJA (H.R. 2347 / P.L. 119-155) & SPEED Act (H.R. 4776):**
  - GovInfo 법안 원문 (`BILLS-119hr2347eas`): [govinfo.gov](https://www.govinfo.gov/content/pkg/BILLS-119hr2347eas/html/BILLS-119hr2347eas.htm)
  - FERC 공식 BAAJA 페이지: [ferc.gov/media/bipartisan-american-affordability-and-jobs-act-2026-baaja](https://www.ferc.gov/media/bipartisan-american-affordability-and-jobs-act-2026-baaja)
  - 법률 요약 (Dentons `2026-12-08`, Foley Hoag `2026-12`, Sullivan & Cromwell `2026-12`): [Dentons](https://www.dentons.com/en/insights/alerts/2026/december/8/landmark-legislation-overhauls-federal-permitting) | [Foley Hoag](https://foleyhoag.com/news-and-insights/blogs/energy-and-climate-counsel/2026/december/baaja-blast-off-what-changed-on-the-way-to-the-president-s-desk/) | [SullCrom](https://www.sullcrom.com/insights/memo/2026/December/Congress-Passes-Key-Permitting-Reform-Legislation)
- **[회사 밖 유틸리티·신뢰도 자료]**
  - EEI Industry Capital Expenditures PDF: [eei.org](https://www.eei.org/-/media/Project/EEI/Documents/Issues-and-Policy/Finance-And-Tax/EEI-Industry-Capital-Expenditures.pdf)
  - S&P Global Market Intelligence (`2026-04`): [spglobal.com](https://www.spglobal.com/market-intelligence/en/news-insights/research/2026/04/surging-energy-demand-puts-us-utility-capex-forecast-near-1-3t-in-2026-30)
  - NERC 2026 LTRA: [ourenergypolicy.org](https://www.ourenergypolicy.org/resources/long-term-reliability-assessment-2026/)
  - NiSource ~3 GW Indiana 계약 & Microsoft: [Quanta PR](https://investors.quantaservices.com/news-events/press-releases/detail/386/building-upon-decades-of-power-generation-experience-quanta-expands-its-total-solutions-platform-and-announces-its-selection-by-nisource-to-provide-power-generation-and-grid-infrastructure-solutions-for-a-large-load-customer) | [NiSource](https://www.nisource.com/news/article/nisource-announces-long-term-agreement-with-microsoft-expected-to-increase-customer-savings-and-support-indiana-s-economic-growth)
- **[비교군 1차 실적 공시]**
  - EME Q3 2026: [emcorgroup.com](https://emcorgroup.com/investor-relations/press-releases/2026-news/emcor-group-inc-reports-third-quarter-2026-results)
  - MTZ Q2/Q3 2026: [investors.mastec.com](https://investors.mastec.com/news-releases/news-release-details/mastec-reports-second-quarter-2026-results-and-updates-full-year)
  - GEV Q3 2026 (`2026-10-28`): [gevernova.com](https://www.gevernova.com/news/ge-vernova-reports-strong-third-quarter-2026-financial-performance)
- **[약세·공급망·채권 보조 출처]** [Fitch Ratings / Senior Notes / Debt](https://www.cbonds.com/comments/721345/) | [Transformer Lead Times 2026](https://energy-solutions.co/supply-chain/grid-equipment/transformer-lead-times-by-type-and-market) | [MSCI Power & Permits Risks](https://www.msci.com/research-and-insights/blog-post/power-permits-and-pushback-the-risks-facing-us-data-center-growth) | [Moomoo Bear Caution](https://www.moomoo.com/news/post/1005390557/quanta-services-slides-as-recent-analyst-caution-meets-broader-ai)
