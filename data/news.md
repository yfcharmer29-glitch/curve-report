# 2026-12-17 미국 증시 1차 출처 뉴스 & 반론 정리

> 정리: Claude Code 진행 세션(웹 검색 27회 · 2026-12-18 08:2x~08:4x KST). 가격·등락률은 `facts.json`(Python) 값이 기준이고, 아래 기사 숫자는 출처 문장 그대로 옮긴 것이에요. 출처끼리 숫자가 엇갈리면 그대로 적었어요. 장중 보도 숫자는 종가가 아니에요.
> Tier 표기: 1 = 회사·정부·거래소 1차 자료 또는 그것을 직접 인용한 주요 통신(AP·Reuters·CNBC·Bloomberg 등) / 2 = 2차 요약·집계 사이트(검증 필요).

## 1. 지수·거시·금리
1. **[3대 지수 급등 — S&P 500 올해 두 번째로 좋은 날, 반도체·엔비디아가 이끎]** (AP "How major US stock indexes fared Thursday 12/17/2026"(Yahoo Finance·Chron 게재) · Motley Fool 장 마감 정리 · WSVN(AP), Tier 1~2)
   - 보도 종가: S&P 500 7,196.60(+222.52pt, 약 +3.2%) · 다우 48,973.79(+1,057.37pt, 약 +2.2%) · 나스닥 종합 24,420.18(+971.68pt, +4.14%) · 러셀 2000 2,667.86(약 +2.3%).
   - AP: "S&P 500 올해 두 번째로 좋은 날". 주간으로 S&P 약 +1.9%, 나스닥 약 +3.5%, 다우 거의 보합(보도 문장).
   - facts 기준 SPY +3.30%(5일 +2.22%).
   - https://finance.yahoo.com/markets/stocks/articles/major-us-stock-indexes-fared-214033744.html · https://fool.com/coverage/stock-market-today/2026/12/17/stock-market-today-dec-17-stocks-surge-as-nvidia-jumps-nearly-12-is-wall-street-s-ai-sell-off-over · https://wsvn.com/news/us-world/wall-street-ai-boom-rally/
2. **[신규 실업수당 청구 18.1만 건 — 1969년 5월 이후 최저와 같은 수준]** (노동부 주간 발표 2026-12-17 · Reuters 인용 Korea Times · FXStreet · stockanalysis, Tier 1)
   - 12/12 주간 18.1만 건(직전 수정 19.5만, −1.4만). 예상 19.4만~19.5만(출처마다 다름). 4주 평균 18.7만.
   - 계속 청구는 3만 건 늘어난 168.3만(12/5 주간).
   - [경보] Reuters: 최소 17개 주 실업급여 시스템에 사이버 공격이 있었다는 보도 — 청구 숫자가 덜 잡혔을 수 있음. 씨티 클라크: "앞으로 몇 주 청구가 반등할 것".
   - **facts 신규 실업수당 청구 181.0K(1M −21K, 3M위치 0%).**
   - https://www.koreatimes.co.kr/world/20261218/us-weekly-jobless-claims-back-at-more-than-57-year-lows · https://www.fxstreet.com/news/united-states-weekly-initial-jobless-claims-decline-to-181k-vs-194k-expected-202612171333 · https://stockanalysis.com/news/jobless-claims-december-17-2026/
3. **[12월 필라델피아 연은 제조업 지수 2.3 — 4개월 연속 하락, 예상 12.3 밑]** (필라델피아 연은 MBOS 2026-12 보고서 · Advisor Perspectives, Tier 1)
   - 전체 활동 2.3(11월 6.3). 신규 주문 21.5(11월 −0.4)로 반등, 출하 26.7. 고용 5.3(11월 11.6). 지불 가격 51.3(58.2), 받는 가격 23.2(47.0)로 반 토막. 6개월 뒤 설비투자 기대 35.1(+16).
   - 응답 수집 12/7~12/14 — 12/9 연준 인상 뒤 첫 조사.
   - https://www.philadelphiafed.org/surveys-and-data/regional-economic-analysis/mbos-2026-12 · https://www.advisorperspectives.com/dshort/updates/2026/12/17/philadelphia-fed-manufacturing-index-december-2026
4. **[국채 금리 이틀째 상승 · 연준 인사들 '추가 인상' 발언]** (CNBC "Treasury yields rise for a second day as stocks recover and oil climbs" 2026-12-17 · CNBC 12/15 윌리엄스 · Investing.com 보우먼 · FXStreet 굴스비, Tier 1)
   - CNBC: 10년물 약 4.995%(+10bp) · 2년물 약 4.817% · 30년물 약 5.38%(장중 시점 숫자).
   - 윌리엄스(뉴욕 연은): 내년 추가 인상이 "적절할 가능성이 크다", 물가 2% 복귀 2029년으로 늦춤. 해맥(클리블랜드)·무살렘(세인트루이스): 2027년 몇 차례 더 인상. 굴스비(시카고): AI 관련 수요 과열을 봐야 하지만 경로를 미리 약속하면 안 된다. 보우먼: 점진적 조정, 인하 여부 언급 안 함.
   - 1월 인상 확률 80%대 보도는 2차 집계(Tier 2) — 숫자는 쓰지 않음.
   - **facts(재무부 당일 값): 2년물 4.81%(1M +0.01%p) · 10년물 4.99%(1M −0.11%p, 3M위치 32%) · 장단기 금리차 0.18%p · 연준 피벗 격차 0.41%p · 기대물가 2.13%.**
   - https://www.cnbc.com/2026/12/17/treasury-yields-bonds-fed.html · https://www.cnbc.com/2026/12/15/rate-hikes-ai-new-york-fed-williams.html · https://www.investing.com/news/economy-news/feds-bowman-backs-last-rate-hike-wont-commit-to-future-cuts-5090462 · https://fxstreet.com/news/feds-goolsbee-ai-related-price-pressure-overheating-must-be-watched-202612171350
5. **[ECB 0.25%p 인상(예금금리 2.75%) · 영란은행 5대4 동결(4%, 시장은 인상 예상)]** (CNBC 2026-12-17 · Investing.com · Quartz, Tier 1)
   - ECB 올해 세 번째 인상, "특정 금리 경로를 미리 약속하지 않음". 영란은행은 4명이 4.25% 인상 표결, 11월 물가 3.6%.
   - 달러 지수: 12/16 약 106.65(2025년 3월 이후 최고) 뒤 12/17 약 106.0~106.2로 밀림(FXStreet·MarketScreener, Tier 1~2). 일본은행 결정은 12/18(금).
   - **facts DXY 106.03(1M +2.5%, 3M위치 91%).**
   - https://www.cnbc.com/2026/12/17/boe-ecb-fed-interest-rates.html · https://www.investing.com/news/economy-news/bank-of-england-narrowly-votes-to-leave-interest-rates-unchanged-5092308 · https://www.fxstreet.com/news/fx-today-ecb-raises-boe-holds-and-the-boj-decides-on-friday-202612171749
6. **[유가 이틀째 상승 — 이란, 하루 만에 유조선 8척 이상 공격(전쟁 뒤 최다)]** (CNBC "Oil prices surge 4% as Iran escalates attacks on Middle East tankers" · Al Jazeera · The National 2026-12-17, Tier 1)
   - 24시간 사이 최소 8척(알자지라 9건) — 이라크 바스라 인근, 사우디 라스알카프지 동쪽, UAE 푸자이라, 지부티 앞바다 침몰(실종자 보도). IRGC "호르무즈 해협 관리 새 단계" 선언. 미국의 이란 원유 해상 봉쇄에 대한 대응이라는 분석.
   - CNBC: 브렌트 약 +4%, 89.66달러(장중). 12/16 정산가 WTI 78.34·브렌트 86.18달러(출처마다 날짜 표기 엇갈림). 10월 이후 첫 미국 원유 재고 감소 보도(EIA 원문은 확인 못 함 [경보]).
   - **facts WTI 80.52달러(1M −6.4%, 3M위치 16%) · 구리 5.48달러(1M −8.3%) · 기대물가 2.13%(3M위치 19%).**
   - https://www.cnbc.com/2026/12/17/oil-price-iran-war-strait-hormuz-tanker-attack.html · https://www.aljazeera.com/news/2026/12/17/iran-attacks-most-tankers-in-single-day-since-start-of-war · https://www.thenationalnews.com/business/energy/2026/12/17/oil-prices-climb-for-a-second-day-as-tanker-attacks-spread-across-the-gulf/
7. **[남은 일정 — 12/18(금) 쿼드러플 위칭 + 나스닥-100·S&P 500 정기 변경 직전 거래일]** (Nasdaq 발표 인용 StockTitan · Investing.com, Tier 1~2)
   - 12/18 지수 선물·지수 옵션·개별 종목 옵션 동시 만기. 12/21 개장 전 나스닥-100에 앤트로픽(ANT)·GM·힐튼·킴벌리클라크·메드라인 편입(CRWV 제외는 12/16 정리 그대로). 지수 펀드는 금요일 종가에 맞춰 거래 — 거래량이 커질 수 있음.
   - 12/18 일본은행 결정. 주간 예측 만기도 12/18 종가.
   - https://www.stocktitan.net/articles/quadruple-witching-december-2026 · https://www.investing.com/analysis/quad-witching-friday-67-expirations-since-2010-say-watch-volume-not-range-200693542

## 2. 반도체 · AI 인프라 · 부채 사슬
8. **[엔비디아 +11.75% — 앤트로픽 170억 달러 칩 구매 자금 조달 협의 보도(Bloomberg)]** (Bloomberg "Goldman, Apollo in Talks on $17 Billion Anthropic Chip Financing Deal" 2026-12-16 · Yahoo Finance · Quartz, Tier 1)
   - 골드만삭스·아폴로·블랙스톤이 앤트로픽의 엔비디아 칩 구매 자금 약 170억 달러를 주선하는 **초기 협의**. 칩을 담보로 한 자산담보부 부채라는 보도와 구조(대출·리스·벤더 금융)가 정해지지 않았다는 보도가 엇갈림. 마무리는 2027년 초 가능.
   - 엔비디아의 5,000억 달러 금융 플랫폼 첫 거래가 될 것이라는 보도(아폴로·블랙록·블랙스톤·브룩필드·골드만·KKR 참여). "엔비디아가 개별 거래의 최대 25%까지 칩 잔존가치를 받쳐 줄 수 있다"는 내용은 한 출처뿐 [경보: 미확인].
   - 10월 블랙스톤 등이 앤트로픽 브로드컴 칩용 630억 달러 제공에 합의한 전례.
   - Yahoo Finance: NVDA 종가 137.77달러(+14.49, +11.75%). 올해 여전히 약 −29%라는 보도.
   - facts 기준 NVDA +11.75%(5일 +9.72%) · AMD +11.60%(5일 +24.48%) · AVGO +7.87% · SMH +8.33%(5일 +13.25%) · ANT +4.64%(5일 +18.33%).
   - https://www.bloomberg.com/news/articles/2026-12-16/goldman-apollo-weigh-17-billion-chip-debt-deal-for-anthropic · https://finance.yahoo.com/markets/stocks/articles/anthropic-talks-borrow-17-billion-204530743.html · https://qz.com/how-anthropic-got-to-a-17-billion-loan-for-nvidia-chips-a-timeline
9. **[러트닉 상무장관 상원 은행위 청문회 — 3시간 넘게 양당 추궁]** (CNBC 라이브 · NBC News · PBS · Yahoo News 2026-12-17, Tier 1)
   - 엔비디아 칩 중국 밀반출(메가스피드) 관련. 러트닉: 메가스피드 임원 앨리스 황이 "곧" 기소될 것, 해외 위치 칩을 통한 중국 접근 구멍은 "이제 막혔다", 엔비디아·AMD도 밀반출을 못 막으면 "책임에서 자유롭지 않다", 젠슨 황이 알았냐는 질문엔 "그렇게 생각하지 않는다". 상무부가 엔비디아 칩 12만 7천 개 중국행 허가를 낸 적 있다고 언급.
   - 워런(민주) "수출 통제를 되돌렸다", 앤디 김(민주) "장관 자격 없다". 새 규정·허가 변경 발표는 없음.
   - https://www.cnbc.com/2026/12/17/howard-lutnick-testimony-live-updates.html · https://www.nbcnews.com/politics/trump-administration/live-blog/trump-howard-lutnick-senate-nvidia-huang-china-epstein-live-updates-rcna615075 · https://www.pbs.org/newshour/politics/live-updates-commerce-secretary-lutnick-testifies-in-senate-hearing-on-ai-chips-and-china
10. **[마이크론(MU) 회계 1분기 — 매출 636억 달러로 예상 넘음, 장 마감 뒤 하락]** (AP "Micron: Fiscal Q1 Earnings Snapshot" · Seeking Alpha · TheStreet · Investing.com 2026-12-17, Tier 1)
    - 매출 약 636.1억 달러(전년 136.4억, +366%) · 조정 EPS 39.93달러(예상 약 38.44~38.47) · 비GAAP 총마진 87.0% · 영업이익률 83.6%.
    - 회계 2분기 가이던스: 매출 680억±15억 달러, 조정 EPS 43.50달러. 자사주 매입 한도 360억 달러 추가(분기 중 매입은 없었음), 분기 배당 0.15달러.
    - 시간외 하락 폭 보도 약 −2.7%~−6%(시점마다 다름). "실적 전 11월 저점 대비 70% 넘게 올랐다"는 보도 — 기대가 이미 높았다는 해석. HBM·설비투자 세부는 확인 못 함.
    - facts 기준 MU 정규장 +7.24%(5일 +21.14%). 시간외 값은 facts에 없음 — 본문 숫자로 쓰지 않음.
    - https://finance.yahoo.com/markets/stocks/articles/micron-fiscal-q1-earnings-snapshot-211549568.html · https://seekingalpha.com/news/4684082-micron-q1-revenue-surges-366-while-margins-strengthen · https://za.investing.com/news/stock-market-news/micron-shares-slip-5-despite-record-quarter-strong-outlook-4634615
11. **[자빌(JBL) 연간 전망 대폭 상향 — AI 매출 +92% 예상]** (Jabil 회계 1분기 실적 발표 12/16 · 콜 녹취록(Motley Fool) · Yahoo Finance, Tier 1)
    - 2027 회계연도 매출 전망 약 504억 달러(약 60억 상향), 핵심 EPS 22.25달러(17.55에서). AI 관련 매출 약 276억 달러(+92%), 클라우드·데이터센터 인프라 213억 달러. AI 매출이 여러 하이퍼스케일러로 분산.
    - 주가 약 +22% 보도. 코어위브 상승 배경으로도 언급됨.
    - https://www.fool.com/earnings/call-transcripts/2026/12/16/jabil-jbl-q1-2027-earnings-call-transcript/ · https://finance.yahoo.com/markets/stocks/articles/jabil-soars-22-blowout-guidance-143256478.html
12. **[코어위브(CRWV) 이틀째 상승]** (Investing.com "Why is CoreWeave stock surging today?" 12/17, Tier 1~2)
    - 오전 +8.3%(51.09달러) 보도, 자빌 실적·AI 수요 전망을 이유로 듦. New Street Research 신규 '강력 매수'(목표 75달러), Mizuho 중립 유지·목표 50달러로 인하.
    - 12/21 나스닥-100 제외 그대로. facts 기준 CRWV +9.44%(5일 +17.48%).
    - https://www.investing.com/news/stock-market-news/why-is-coreweave-stock-surging-today-93CH-5092423
13. **[오라클(ORCL) 실적 뒤 반등 이어짐]** (Motley Fool "Why Oracle Stock Keeps Gaining" 12/17 · 24/7 Wall St. 12/16, Tier 2)
    - 장중 +6~7% 보도(12/16 종가 112.42달러). 회계 2분기 매출 +38%(221억 달러), 클라우드 인프라 +146%가 근거로 반복 인용. 연초 대비 여전히 약 −42%.
    - 12/17 회사 1차 새 소식은 못 찾음. facts 기준 ORCL +6.75%(5일 +24.03%).
    - https://www.fool.com/investing/2026/12/17/why-oracle-stock-is-up-today/ · https://247wallst.com/investing/2026/12/16/oracle-is-down-42-this-year-even-after-a-15-rebound-in-the-past-week-what-will-it-take-to-get-orcl-stock-back-to-125/
14. **[전력 인프라 — 앤트로픽 칩 대출 보도에 같이 상승]** (Yahoo Finance "GE Vernova Rises 5%, Eaton Up 5% as Anthropic Seeks $17 Billion Loan for Nvidia Chips" 12/17, Tier 1~2)
    - GEV 자체 새 소식 없이 앤트로픽 보도로 상승, 이튼·버티브·콴타도 함께. GEV는 앞서 레드번·JPM 하향 뒤 6거래일 약 19% 밀렸다가 12/16 배당 두 배·자사주 200억 달러로 반등(12/16 정리 11번).
    - facts 기준 GEV +4.97%(5일 +16.40%) · ETN +5.22% · PWR +7.67%(5일 +9.01%) · EME +4.30%.
    - https://finance.yahoo.com/markets/stocks/articles/ge-vernova-rises-5-eaton-180013603.html
15. **[하이일드 신용 — 12/17 당일 1차 숫자 못 찾음]** (집계 사이트, Tier 2)
    - "12/15 기준 하이일드 가산금리 3.91%, 수익률 8.57%" 집계 페이지. CCC 가산금리 1,150~1,350bp 보도(날짜 다름). 12/17 공식 값(FRED BAMLH0A0HYM2)은 확인 못 함.
    - **facts: 하이일드 가산금리 3.89%(1M +46bp, 3M위치 98%) · HYG/IEF 0.8365(+0.93%, 1M −1.3%) · VIX 20.38(1M −17.0%) · MOVE 87.8.** 신호판: 신용 '보통 → 돌아섬'.
    - https://www.cnbc.com/2026/12/04/junk-bond-ccc-yields-bond-funds.html

## 3. 사이버보안 · 현금창출 플랫폼 · 소비 · 주택
16. **[앱러빈(APP) — 크리테오 인수 구속력 있는 제안(주당 27.50달러 현금) · 분석가 목표가 상향]** (AppLovin·Criteo 공동 보도자료(Business Wire) · SEC 8-K 2026-12-16 · Investing.com·MarketBeat 12/17, Tier 1)
    - 지분가치 약 15억 달러(순현금 차감 약 12억 달러), 보유 현금으로 지급. 크리테오가 프랑스 노사협의·미국 이전을 마친 뒤 풋옵션 행사로 수락하는 구조. 마무리 2027년 중반 보도.
    - 12/17 니덤 목표가 475 → 550달러(매수 유지, "기업가치 1,440억 달러 대비 하방 작음"). 미즈호 신규 '시장수익률 상회'(550), BTIG 550, JPM 비중확대 상향(525) 보도(날짜 일부 불분명).
    - MarketBeat: 12/17 시가 448.21달러. Culper 공매도 보고서(12/8) 독립 검증 여전히 없음.
    - facts 기준 APP +0.42%(SPY 대비 −2.89%p) — 지수 급등일에 뒤처짐. **주간 예측 APP ≥ $439.37(만기 12/18) 판정은 facts 종가로만.**
    - https://www.businesswire.com/news/home/20261216900641/en/AppLovin-Submits-Binding-Offer-to-Acquire-Criteo-for-$27.50-Per-Share-in-Cash-to-Accelerate-Growth-of-Consumer-Advertising-Business · https://www.sec.gov/Archives/edgar/data/0001751008/000119312526498548/d175026dex991.htm · https://investing.com/news/analyst-ratings/applovin-stock-price-target-raised-to-550-by-needham-on-crto-deal-93CH-5092377
17. **[사이버보안]** — 12/17 업종·회사별 1차 소식 찾지 못함. 12/2 NSA 양자내성암호 권고 뒤 랠리(12/3 CRWD 약 +14%, PANW 약 +15%) 이후 흐름. CRWD의 지스케일러 인수 추진에 규제·통합 위험 지적(Tier 2). 같은 날 신규 실업수당 청구 기사에 "17개 주 급여 시스템 사이버 공격" 보도(2번)가 있으나 업종 주가와 연결한 1차 보도는 없음.
    - facts 기준 PANW +2.35% · CRWD +2.54% · FTNT +3.07% · OKTA +1.54% · IGV +3.37% — 사이버 4종 모두 SPY(+3.30%)보다 뒤처짐(ex_spy_1d PANW −0.95 · CRWD −0.76 · FTNT −0.23 · OKTA −1.76). 5일은 PANW +6.12% · FTNT +4.72% · CRWD +2.78%.
    - https://www.cnbc.com/investingclub/2026/12/03/cyber-stocks-soar-on-new-ai-fears-how-we-view-crowdstrike-palo-alto.html
18. **[레나(LEN) 회계 4분기 — 주문 −20%, 1분기 총마진 가이던스 약 11%]** (Lennar 실적 발표·콜(Yahoo Finance·Investing.com 녹취) 2026-12-17, Tier 1)
    - 신규 주문 15,954채(전년 −20%, 회사 가이던스 19,500~20,500 밑). 주택 총마진 12.2%(손상차손 전 14.4%), 커뮤니티 손상 1.63억 달러, 인센티브 매출의 12.8%. 조정 EPS 0.79달러(예상 약 1.41~1.43), 매출 76.5억 달러(예상 약 87억).
    - 1분기 가이던스: 주문 약 16,000 · 인도 15,500 · 총마진 약 11% · 평균 가격 약 35만 달러. 4분기 자사주 매입 멈춘 것으로 보인다는 분석.
    - 주가 −5.33% 보도. facts 기준 DHI −0.29%(SPY 대비 −3.59%p, 5일 −7.60%).
    - https://finance.yahoo.com/markets/stocks/articles/lennar-stocks-fall-5-33-185840431.html · https://in.investing.com/news/stock-market-news/earnings-call-transcript-lennar-misses-q4-2026-estimates-as-housing-weakens-93CH-5763596
19. **[유니티(U)]** — 12/17 회사 1차 소식 못 찾음(12/15 CFO 4.7만 주 매도 보도·실버레이크 지분 매각 보도 이어짐). 오전 약 −1% 시세 보도는 장중 값. facts 기준 U +2.02%(SPY 대비 −1.28%p, 5일 −9.75%).
20. **[에어비앤비(ABNB)·로열캐리비안(RCL)]** — 12/17 회사별 1차 소식 못 찾음. facts 기준 ABNB +0.13% · RCL +0.30% — 지수 급등일에 거의 제자리(SPY 대비 각각 −3.17%p · −3.01%p). 같은 날 유가 약 +4%(6번).

## 4. 반대 증거 · 반론 (Counter-Evidence)
- **반론 1 (오늘 급등의 '질' · 반도체 반등 지속 반대):** 골드만삭스 트레이딩 쪽은 이번 상승을 "참여가 적은 과매도 반등"으로 봤다는 보도가 있어요(오른 종목 수가 비슷한 지수 상승일 중앙값보다 훨씬 적다는 주장, Tier 2). HSBC 케트너는 모멘텀 투자자들의 극단적 반대 베팅이 되감기며 강제 매수가 나왔다고 했어요. 재료인 앤트로픽 170억 달러는 **초기 협의**이고, 중국 수출 확대는 여전히 미국 쪽 확인이 없으며, 청문회에선 새 허가 대신 기소·통제 강화 얘기가 나왔어요. 마이크론은 예상을 넘었는데도 시간외에서 밀렸어요(기대가 이미 가격에 들어갔다는 해석). 반면 facts 확산도(RSP/SPY) 29.56, 3M위치 79%라 '좁은 상승' 주장과 결이 다른 숫자도 있어요.
- **반론 2 (증설 자금이 빚으로 `CREDIT` · AI 부채 사슬 숏 반대):** 앤트로픽 170억 달러 칩 담보 대출을 골드만·아폴로·블랙스톤이 주선하려 하고, 코어위브가 이틀 연속 올랐어요(+9.44%). 빚을 내 칩을 사는 길이 아직 열려 있다는 반대 증거예요. HYG/IEF +0.93%, 신호판 신용 '돌아섬'. 다만 facts 하이일드 가산금리는 3.89%로 3M위치 98%(1M +46bp)이고, 이번 대출은 결국 AI 부채 사슬이 더 길어진다는 뜻이기도 해요. CRWV는 12/21 나스닥-100에서 빠져요.
- **반론 3 (연준이 조인다 `FED` 쪽 · 둔화 반대 증거):** 신규 실업수당 청구 18.1만 건(1969년 이후 최저와 같은 수준), 연준 인사들(윌리엄스·해맥·무살렘)이 2027년 추가 인상을 말했고, 10년물은 4.99%로 이틀째 올랐어요. 유가는 이란 유조선 공격으로 다시 뛰었어요. **반대로** 필라델피아 연은 지수는 2.3으로 예상(12.3)을 크게 밑돌고 받는 가격 지수가 반 토막 났으며, 실업수당 숫자는 17개 주 시스템 사이버 공격으로 덜 잡혔을 수 있다는 경고가 있어요. facts 구리(1M −8.3%)·WTI(1M −6.4%)·기대물가(3M위치 19%)도 아직 둔화 쪽이에요.
- **반론 4 (전력망 시공 · 전력 인프라 롱 쪽 · 근거 질):** 오늘 GEV·ETN·PWR 상승은 회사 자체 소식이 아니라 앤트로픽 대출 보도에 묻어간 것이라는 보도예요. 자빌 AI 매출 +92% 전망은 데이터센터 수요의 1차 증거지만, 같은 날 레나 주문 −20%·마진 11% 가이던스처럼 금리에 민감한 실물 쪽은 나빠지고 있어요.
- **반론 5 (사이버보안·현금창출 플랫폼 롱 반대):** 지수가 3% 넘게 오른 날 사이버 4종목(PANW·CRWD·FTNT·OKTA)과 APP·ABNB·RCL·U는 모두 SPY보다 뒤처졌어요(facts ex_spy_1d 전부 마이너스). APP는 크리테오 인수·목표가 상향이라는 1차 재료가 있었는데도 +0.42%에 그쳤어요. 돈이 반도체·AI 인프라로 몰리면서 롱 바구니에서 빠져나간 날로 읽힐 수 있어요. 반대로 5일 기준으로는 PANW +6.12%·FTNT +4.72%로 아직 플러스예요.
