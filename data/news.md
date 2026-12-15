# 2026-12-14 미국 증시 1차 출처 뉴스 & 반론 정리

> 정리: Claude Code 진행 세션(웹 검색 22회 · 2026-12-15 08:2x KST). 가격·등락률은 `facts.json`(Python) 값이 기준이고, 아래 기사 숫자는 출처 문장 그대로 옮긴 것이에요. 출처끼리 숫자가 엇갈리면 그대로 적었어요.
> Tier 표기: 1 = 회사·정부·거래소 1차 자료 또는 그것을 직접 인용한 주요 통신(AP·Reuters·CNBC 등) / 2 = 2차 요약·집계 사이트(검증 필요).

## 1. 지수·거시·금리 (Tier 1 중심)
1. **[장 초반 반등이 꺾여 3대 지수 1% 안팎 하락 — 은행·기술주 약세]** (CNBC 라이브 2026-12-13/14 · Yahoo Finance 라이브 2026-12-14 · Newsquawk US Market Wrap 2026-12-14 21:30, Tier 1)
   - 보도 종가: S&P 500 6,984.58(약 −1.2%) · 다우 48,499.55(−494.33pt, −1.01%) · 나스닥 종합 23,308.75(약 −1.2%). facts 기준 SPY −1.11%.
   - Newsquawk: "기술주의 초반 강세가 뒤집히며 전반 심리를 눌렀고, AI·사이버보안 우려 속 안전자산 수요로 국채 금리는 전 구간 하락, 곡선은 강세 평탄화(bull flattening), 화요일 PPI 앞둠."
   - [Tier 2 · 단일 출처] thecompanychronicle.com은 "S&P 500이 고점 대비 10.7% 아래로 다시 조정 구간"이라고 썼어요. 1차 확인 안 됨 — 본문 인용 시 facts의 52주 고점 값으로만 말해야 해요.
   - https://www.cnbc.com/2026/12/13/stock-market-today-live-updates.html · https://www.newsquawk.com/headlines/newsquawk-us-market-wrap---stocks-slide-and-treasuries-gain-amid-lingering-ai-concerns-ahead-of-ppi
2. **[은행주 약세 지속 — KBW 은행지수 여름 고점 대비 약 20% 하락, KRE 11거래일 연속 하락 진행]** (Yahoo Finance "8 of America's biggest banks are now in a bear market" · TradingView 뉴스, 2026-12-14, Tier 1~2)
   - 꼽힌 이유: 12월 FOMC 25bp 인상과 2027년 추가 인상 예상, 대출 약세, AI 관련 신용 노출 우려, 투자은행 수수료 감소. 다음 이정표는 1/14 JPM 실적.
   - 출처 간 세부(인상 날짜 등)가 엇갈려 숫자는 보도 인용으로만.
   - https://finance.yahoo.com/markets/article/bank-stocks-are-crashing-8-of-americas-biggest-banks-are-now-in-a-bear-market-142551050.html
3. **[무살렘 세인트루이스 연은 총재 "몇 번 더 인상" — 봄까지 인상 필요]** (CNBC 인터뷰 2026-12-14, Tier 1)
   - 근원 물가 약 3.5%(그의 기준)는 "너무 높다", 경제는 강하다, 2028년 하반기 2% 복귀면 적절. 2026·2027년 FOMC 투표권 없음.
   - https://www.cnbc.com/2026/12/14/fed-alberto-musalem-interest-rate-hikes-inflation.html
4. **[이번 주 일정]** (Babypips·ZeroHedge·Newsquawk 주간 일정, Tier 2 — 날짜는 각 기관 일정표로 재확인 권장)
   - 12/15(화) 11월 PPI 08:30 ET · 12월 엠파이어스테이트 제조업(전월 7.8, 컨센서스 6~10.7로 엇갈림) · 보먼(투표권)·윌리엄스(투표권) 연설(보먼은 16일로 적은 곳도 있음)
   - 12/16(수) 11월 소매판매 08:30 ET(헤드라인 컨센서스 0%, 전월 +0.2%)
   - 12/17(목) ECB·BOE 결정, 그날 밤 BOJ · 러트닉 상무장관 상원 은행위 증언 · 마이크론(MU) 회계 1분기 실적(장 마감 뒤)
   - https://babypips.com/analysis/fundies-cheat-sheet-2026-12-14-boe-ecb-boj-us-ppi-retail-sales · https://www.zerohedge.com/markets/key-events-busy-week-ppi-retail-sales-pmis-oracle-and-central-banks-galore
5. **[금리 선물 — 2027년 두 번 인상 반영]** (CME FedWatch 인용 보도들, Tier 2 · 숫자 엇갈림)
   - 1월 인상 확률 67%(CBS 인용)~85%(시장 노트)로 출처마다 달라요. 본문에 숫자로 쓰지 않는 것을 권해요.
   - https://www.cbsnews.com/news/fed-rate-hike-december-2026-economists-2027/

## 2. 반도체 · AI 인프라 · 부채 사슬
6. **[오라클(ORCL) 회계 2분기(11/30 마감) 실적 — 장 마감 뒤 발표]** (Oracle 실적 발표·콜 녹취 보도: Investing.com, StockTitan, GuruFocus, ZeroHedge, 2026-12-14, Tier 1)
   - 매출 220.9억 달러(+38%), 클라우드 인프라(OCI) 매출 약 100억 달러(+146%), 신규 클라우드 인프라 계약 420억 달러(구글·메타 등).
   - **RPO(남은 계약 잔고) 6,380억 달러 — 1분기 말 6,640억 달러에서 감소.** CFO는 "규제 변화와 관련된 일부 계약 제외"라고만 말했고 어떤 계약·얼마인지는 밝히지 않음.
   - 분기 설비투자 약 308억 달러(전년 120억), 분기 잉여현금흐름 약 −244억 달러. 2027회계연도 설비투자 계획 900~950억 달러 유지, 상반기 약 593억 달러 집행. 잉여현금흐름은 2027회계연도 하반기까지 마이너스, 2028회계연도 하반기 플러스 전환 예상.
   - 연간 매출 900억 달러+ 유지, 비GAAP EPS 8.10달러+로 상향.
   - 시간외 반응은 출처마다 +0.6%~+6%로 엇갈리고 "초반 급등을 반납"(ZeroHedge) 보도도 있어요 → **기준일(12/14) 종가 밖 정보라 본문의 기준일 숫자로 쓰지 않음.** facts 기준 정규장 ORCL +1.46%.
   - https://www.stocktitan.net/articles/oracle-q2-fiscal-2027-earnings-cloud-growth-capex-cash-flow · https://www.zerohedge.com/markets/oracle-fades-initial-spike-backlog-unexpectedly-shrinks-capex-explodes-record-31-billion · https://www.gurufocus.com/news/9255553/oracle-q2-fy2027-earnings-revenue-of-22089-million-beats-estimates-gaap-eps-of-158-tops-153-forecast
7. **[AI 데이터센터 부채 — 프로젝트 채권 가산금리 확대]** (Reuters/LSEG 인용 Forbes 2026-12-14, Tier 1~2)
   - 데이터센터 프로젝트 채권 가산금리 3개월 중앙값 +118bp(대형 클라우드 +18bp, 반도체 +30bp). AI 관련 부채 총 6,800억 달러(Forbes). 오라클 5년 CDS 2009년 이후 최고(Reuters 12/12 인용 보도).
   - 코어위브 무담보 채권 수익률 약 17.5% 등은 2차 분석이라 [경보].
   - https://www.forbes.com/sites/petercohan/2026/12/14/new-risks-emerge-as-ai-debt-reaches-680-billion/
8. **[Nscale, 앤트로픽 'Monarch' 공사 중단 — 자금 조달 2027년 1분기 예상]** (CNBC 2026-12-11 · Yahoo Finance, Tier 1)
   - 12/11 이후 새 소식 없음. 앤트로픽은 납기 지연 시 계약 해지 가능, 2월까지 조달 기한 보도, 엔비디아 브리지론 보증 논의가 예상보다 길어짐.
   - https://www.cnbc.com/2026/12/11/the-tech-download-nscale-financing.html
9. **[엔비디아(NVDA) — 상원의원들 수출 면허 취소 요구 · 12/17 러트닉 증언]** (Washington Post 보도 인용 Spokesman-Review·The Hill 2026-12-14, 상원 은행위 서한 PDF, Tier 1)
   - 워런·김(민주)·뱅크스·케네디(공화) 의원이 중국·동남아 판매 면허 취소 등 10개 조치를 요구. 정책 변화는 아직 없음.
   - 배경: 엔비디아는 12/9 지연된 10-Q를 제출(내부통제 중대 결함, SEC·주 당국 조사, Megaspeed 관련 증권 소송 공시 · 과거 실적 재작성은 없음).
   - facts 기준 NVDA −3.07%, SMH −2.85%(5일 −1.99%).
   - https://www.spokesman.com/stories/2026/dec/14/senators-demand-lutnick-revoke-nvidia-licenses-and/ · https://www.cnbc.com/2026/12/09/nvidia-files-delayed-10-q-after-jensen-huang-return.html
10. **[코어위브(CRWV) 추가 하락]** (MarketBeat 2026-12-14, Tier 2) — 장중 −2.9% 보도, facts 기준 −2.94%(5일 −12.56%).
11. **[마이크론(MU) 12/17 실적]** (회사 일정 확인 보도, Tier 1~2) — 회사 매출 가이던스 615억±15억 달러. 옵션 시장 예상 변동 약 13.5%(2차).

## 3. 사이버보안 · 현금창출 플랫폼
12. **[사이버보안 — 장 초반 강세 뒤 하락 마감]** (hdfcsky 장중 보도 Tier 2 · facts)
    - 장 초반 CRWD +2.73%, FTNT +1.96%, PANW +0.90%(장중 · 2차). 마감은 facts 기준 PANW −2.20%(5일 −5.50%), FTNT −2.74%, CRWD −1.75%(5일 −7.39%), OKTA +0.42%. IGV −1.12%.
    - 12/14 당일 사이버보안 종목만의 새 1차 소식은 찾지 못했어요. Newsquawk는 국채 강세 배경으로 "AI·사이버보안 우려"를 들었어요.
13. **[CRWD–Zscaler 전액 주식 인수(약 439억 달러) 진행 상황]** (SEC 8-K·425 서류, Tier 1)
    - 종료 예상: CRWD 회계 2028년 하반기(2027년 8월~2028년 1월). Zscaler 주주 승인(창업자 측 약 34% 찬성 약정)·HSR 심사 필요. **진행 중 인수 = 지속형 짐 후보.**
    - [경보] 한 10-Q 문구가 "11/20 종료"로 읽힌다는 2차 지적이 있으나 다른 모든 출처와 충돌 — 확인 전에는 쓰지 않음.
    - https://www.sec.gov/Archives/edgar/data/0001535527/000110465926130785/tm2630454d1_8k.htm
14. **[앱러빈(APP) −3.7% — Culper 공매도 보고서(12/8) 여진]** (MarketBeat 2026-12-14 · Yahoo Finance, Tier 1~2)
    - 보도 종가 432.20달러(−3.64%). facts 기준 APP −3.70%(5일 +11.02%). **주간 예측 APP ≥ $439.37(만기 12/18) 아래로 내려옴.**
    - Culper(12/8 공개): AXON 픽셀 사이트 21,727곳 중 약 65%를 껍데기·사기·저신뢰·비활성으로 분류, 6월 이후 픽셀 증가의 79%가 그쪽이라 주장. 회사는 "오해의 소지가 있고 거짓"이라고 반박. 독립 검증 없음.
    - https://finance.yahoo.com/markets/stocks/articles/applovin-shares-volatile-culper-research-190739927.html
15. **[에어비앤비(ABNB)]** — 12/14 새 1차 소식 없음. 최근 1차 가이던스는 11/5 3분기 실적(연 매출 성장 '10%대 후반'으로 상향). facts 기준 ABNB −2.02%, RCL −4.51%.
16. **[유니티(U) −5.77%]** — 당일 1차 소식 찾지 못함(facts 값만).

## 4. 반대 증거 · 반론 (Counter-Evidence)
- **반론 1 (연준이 조인다 `FED` 반대):** 국채 금리가 전 구간 내렸고(facts: 2년물 4.72% · 1M −0.14%p, 10년물 4.86% · 3M위치 4%), 곡선이 강세 평탄화했어요. 유가(1M −12.8%)·구리(1M −14.4%)·기대물가(2.08%, 1M −0.16%p)가 함께 내려가고, 수요일 소매판매 컨센서스도 0%예요. 무살렘의 매파 발언에도 시장 금리는 '성장 둔화' 쪽으로 움직였다는 반론이 가능해요.
- **반론 2 (증설 자금이 빚으로 `CREDIT` · AI 부채 사슬 숏 반대):** 오라클은 OCI 매출 +146%, 새 계약 420억 달러, EPS 가이던스 상향으로 수요 자체는 강하다는 숫자를 냈고, 정규장에서 ORCL은 +1.46%로 지수를 앞섰어요. 엔비디아 10-Q도 과거 실적 재작성 없이 제출됐어요. 다만 RPO 감소(6,640억→6,380억)·분기 FCF −244억 달러는 같은 발표 안의 반대 숫자예요.
- **반론 3 (사이버보안 롱 반대):** 마이클 버리가 PANW 공매도를 공개(11/30~12/1)했고 CRWD도 공매도 대상으로 밝힘(포지션 여부는 출처마다 다름). 미즈호는 FTNT를 '시장수익률 하회' 유지. 오늘 PANW·FTNT가 지수보다 더 빠졌어요(facts ex_spy_1d −1.09·−1.62). 근거는 주로 버리 본인 글·뉴스레터라 [경보].
- **반론 4 (현금창출 플랫폼 롱 반대):** APP는 Culper 보고서가 제기한 전자상거래 성장의 질 문제가 회사 반박 외에 독립 검증으로 해소되지 않았고, 오늘 −3.70%로 주간 예측 기준선($439.37) 아래로 내려왔어요.
- **반론 5 (반도체 관망 `TH_SUB_SEMI_WAIT` 반대 · 롱 쪽 반론):** AVGO는 5일 +12.22%로 반도체 안에서 홀로 강하고, MU도 5일 +9.07%예요. 12/17 마이크론 실적이 가이던스(615억 달러)를 넘기면 바닥 신호를 늦게 잡을 위험이 있어요. 반대로 12/17 러트닉 증언에서 수출 제한이 나오면 하방 위험이에요.
