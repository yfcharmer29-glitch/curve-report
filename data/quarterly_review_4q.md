# 2026년 최근 네 분기 시장 복기 및 놓친 승자 조사 메모 (`data/quarterly_review_4q.md`)

> 조사 기준일: **2026-12-11 (미국 마감 기준)** · 검색 로그: [`data/quarterly_search_logs/review_4q.json`](file:///C:/Users/user/OneDrive/Desktop/curve-report-wt-qv24/data/quarterly_search_logs/review_4q.json) (총 38건: Q1 8건 · Q2 6건 · Q3 7건 · Q4 7건 · 놓친 승자 10건)
> Q13 출처 날짜 창 준수(분기 시작일 `−30일 ~ +21일`):
> - `2026-Q1` (`2026-01-01` 시작): `2025-12-02 ~ 2026-01-22`
> - `2026-Q2` (`2026-04-01` 시작): `2026-03-02 ~ 2026-04-22`
> - `2026-Q3` (`2026-07-01` 시작): `2026-06-01 ~ 2026-07-22`
> - `2026-Q4` (`2026-10-01` 시작): `2026-09-01 ~ 2026-10-22`
> - 모든 인용 출처는 **2026-12-11 이하** 시점 자료만 사용.

---

## 1. 2026년 1분기 (`2026-Q1`: 2026-01-01 ~ 2026-03-31)

- **① 그 분기에 시장이 믿었던 것 (초기 출처 · 허용 창 `2025-12-02 ~ 2026-01-22`):**
  - `[기관]` Bank of America Global Research — *BofA Global Research Forecasts Stronger-than-Expected Economic Growth in 2026* (`2025-12-02`, [PR Newswire](https://www.prnewswire.com/news-releases/bofa-global-research-forecasts-stronger-than-expected-economic-growth-in-2026-302630516.html)): 2026년 미국 실질 GDP 성장률을 컨센서스 상단인 **2.4%(4Q/4Q)** 로 전망하며 AI 설비투자(CapEx) 버블 우려는 과도하고 친기업 재정·통화 완화가 순항을 이끌 것으로 진단.
  - `[기관]` BlackRock Investment Institute — *2026 Global Outlook: Pushing Limits* (`2025-12-05`, [BlackRock](https://www.scribd.com/document/1055888060/BLACKROCK-2026-Global-Outlook-Pushing-Limits-05Dec2025)): AI 인프라 병목(전력망·반도체·메모리·데이터센터) 중심의 성장 지속과 미국 주식 비중 확대를 제시.
  - `[기관]` Goldman Sachs Research — *Goldman Sachs Sets S&P 500 Target at 7,600 for 2026* / *Markets Outlook 2026: Some Like It Hot* (`2025-12-12` / `2025-12-22`, [ROIC](https://www.roic.ai/news/goldman-sachs-sets-sp-500-target-at-7600-for-2026-driven-by-ai-led-earnings-growth-12-12-2025), [Goldman Sachs](https://www.goldmansachs.com/insights/goldman-sachs-research/markets-outlook-2026-some-like-it-hot)): S&P 500 연말 목표치 **7,600**, EPS 성장률 +12%($305)와 관세 부담 완화·비침체적 연준 금리 인하(최종 3.00~3.25% 기대, Morgan Stanley *2026 US Economics Outlook* 2025-12 포함)를 기본 경로로 제시.
- **② 실제로 일어난 일 (`quarterly_facts.json` 확정 수치):**
  - 지수: `SPY -4.63%`, `QQQ -6.04%`, `SMH +6.46%` (ex_spy `+11.09%p`), `IGV -24.26%` (ex_spy `-19.63%p`), `RSP +0.19%` (`+4.82%p`), `IWM +0.75%` (`+5.38%p`).
  - 섹터 상대수익(SPY 대비): 상위 3 `XLE +41.65%p` (절대 `+37.02%`), `XLB +14.82%p` (`+10.19%`), `XLU +12.13%p` (`+7.50%`) / 하위 3 `XLK -3.06%p` (`-7.69%`), `XLY -4.10%p` (`-8.73%`), `XLF -5.23%p` (`-9.86%`).
  - 거시: `DXY +1.68` (`98.28 → 99.96`).
  - 실적 시즌 결산 (`[기관]` FactSet — *Earnings Insight*, `2026-05-01` / `2026-05-29`, [PDF 0501](https://advantage.factset.com/hubfs/Website/Resources%20Section/Research%20Desk/Earnings%20Insight/EarningsInsight_050126.pdf), [PDF 0529](https://advantage.factset.com/hubfs/Website/Resources%20Section/Research%20Desk/Earnings%20Insight/EarningsInsight_052926A.pdf)): 분기 말 기준 Q1 초기 추정치(+13.1%)를 두 배 이상 뛰어넘은 **+28.6%** 혼합 이익 성장률 달성(2021-Q4 이후 최고).
- **③ 왜 그렇게 됐나:**
  - **중동 전쟁·호르무즈 해협 봉쇄 및 유가 폭등:** 2월 말~3월 초 미국·이스라엘-이란 무력 충돌로 IRGC가 호르무즈 해협 통항을 사실상 차단하며 WTI가 2월 +33%·3월 +35% 급등(`2026-03-01`, [The Guardian](https://www.theguardian.com/business/2026/mar/01/oil-price-surge-iran-us-israel-strikes-markets); [TradingKey](https://www.tradingkey.com/analysis/stocks/us-stocks/261880634-oil-energy-stocks-2026-tradingkey)). `XLE`가 +37.02%(`+41.65%p` ex_spy) 폭등.
  - **연준 동결 장기화:** 1월 28일·3월 18일 FOMC 모두 기준금리 **3.50~3.75% 동결**(`2026-01-28`, [Federal Reserve](https://www.federalreserve.gov/newsevents/pressreleases/monetary20260128a.htm); `2026-03-19`, [JPMorgan AM](https://am.jpmorgan.com/us/en/asset-management/liq/insights/portfolio-insights/fixed-income/fixed-income-perspectives/fomc-statement-march-2026/)). 유가 충격과 끈적한 인플레이션 탓에 시장이 믿던 연속 인하 경로가 무산됨.
  - **관세 법적 전환:** 2026년 2월 미 연방대법원의 IEEPA 비상관세 위헌 판결 직후 행정부가 무역법 301조·232조 기반의 항구적 관세 체계로 전환하며 기업 설비·공급망 불확실성과 물가 압력 유지([Equitable Growth](https://www.equitablegrowth.org/our-work/resources/the-costs-of-the-trump-administrations-tariffs-diverge-for-countries-and-industries-so-far-in-2026/), [Allianz](https://www.allianz.com/content/dam/onemarketing/azcom/Allianz_com/economic-research/publications/specials/en/2026/july/2026_07_22_Trade-war-update.pdf)).
  - **소프트웨어 "SaaSpocalypse(Claude Crash)":** 자율형 AI 에이전트가 기존 좌석(Seat) 기반 SaaS 라이선스를 잠식할 것이라는 공포와 고금리 할인율 압력이 겹치며 `IGV -24.26%` 급락(2008년 4분기 이후 최악 분기, [Seeking Alpha](https://seekingalpha.com/news/4571832-igv-software-etf-crashes-24-in-worst-quarter-since-08-quant-rates-top-holdings), [StockCharts](https://articles.stockcharts.com/article/the-claude-crash-how-ai-triggered-a-historic-selloff-in-software-stocks/)).
- **④ 믿음과 결과의 간극:** 시장은 '순탄한 금리 인하 + 기술주 전반 랠리'를 믿었으나, 실제는 지정학 유가 충격과 연준 동결로 실물·에너지·동일가중(`XLE`, `XLB`, `XLU`, `RSP`)이 시장을 이겼고, 기술주 내부에서도 반도체(`SMH +6.46%`)와 소프트웨어(`IGV -24.26%`)가 극단적으로 쪼개졌음.
- **⑤ 돈의 흐름:** 고밸류 소프트웨어·금융·경기소비재 → 에너지(`XLE`)·소재(`XLB`)·유틸리티(`XLU`)·반도체 하드웨어(`SMH`)로 급격한 이동.
- **⑦ 시사점:** 금리 인하 가정이 깨질 때 멀티플과 비즈니스 모델 해자(Seat 기반 SaaS)에 의문이 붙은 영역은 즉시 매도 대상이 되며, 물리적 공급 제약 자산과 하드웨어 병목만 방어막으로 작동함.

---

## 2. 2026년 2분기 (`2026-Q2`: 2026-04-01 ~ 2026-06-30)

- **① 그 분기에 시장이 믿었던 것 (초기 출처 · 허용 창 `2026-03-02 ~ 2026-04-22`):**
  - `[기관]` Bank of America — *Global Fund Manager Survey (April 2026)* (`2026-04-14` / `2026-04-15`, [InvestingLive](https://investinglive.com/news/investors-surveyed-in-early-april-were-most-bearish-in-10-months-bofa-20260414/), [Saxo](https://www.home.saxo/content/articles/equities/bofa-fund-manager-april-survey-is-bearish-positioning-a-bullish-signal-15042026)): $563B 운용 매니저 193명이 **최근 10개월 내 가장 비관적**인 포지션을 구축하며 현금 비중을 늘리고 글로벌 주식을 축소. 호르무즈발 유가 $100+ 돌파와 **스태그플레이션**을 최대 꼬리 위험으로 지목.
  - `[기관]` Goldman Sachs Asset Management — *Market Know-How 2Q 2026* (`2026-04`, [GSAM PDF](https://am.gs.com/cms-assets/gsam-app/documents/insights/en/2026/international-market-know-how_2q26.pdf)): 자원 공급 제약("New Resource Reality")과 중동 리스크를 이유로 단기 전술적 방어 자세를 권고하고 연내 연준 동결 장기화 전망.
  - `[기관]` BlackRock — *Dynamic Patience / Q2 2026 Outlook* (`2026-04`, [BlackRock](https://www.blackrock.com/us/financial-professionals/insights/dynamic-patience)): 변동성 국면에서 장기국채 대신 단기채 인컴("Get paid to wait")을 선호하며 전력·반도체·메모리 등 물리적 병목에 선별 집중 권고.
- **② 실제로 일어난 일 (`quarterly_facts.json` 확정 수치):**
  - 지수: `SPY +14.83%`, `QQQ +27.59%`, `SMH +71.07%` (ex_spy `+56.24%p`), `IGV +13.18%` (`-1.65%p`), `RSP +10.86%` (`-3.97%p`), `IWM +21.15%` (`+6.32%p`).
  - 섹터 상대수익(SPY 대비): 상위 3 `XLK +28.53%p` (절대 `+43.36%`), `XLI -0.30%p` (`+14.53%`), `XLF -6.24%p` (`+8.59%`) / 하위 3 `XLU -16.03%p` (`-1.20%`), `XLC -18.19%p` (`-3.36%`), `XLE -28.13%p` (`-13.30%`).
  - 거시: `DXY +1.23` (`99.96 → 101.19`).
  - 실적 시즌 결산 (`[기관]` FactSet — *Earnings Insight*, `2026-08-07` / `2026-08-28`, [PDF 0807](https://advantage.factset.com/hubfs/Website/Resources%20Section/Research%20Desk/Earnings%20Insight/EarningsInsight_080726.pdf), [PDF 0828](https://advantage.factset.com/hubfs/Website/Resources%20Section/Research%20Desk/Earnings%20Insight/EarningsInsight_082826.pdf?hsCtaTracking=31d0f488-5c02-4193-b93b-f1708067f4fa%7Cb994622e-6b82-4c98-ad34-76c848088314)): 초기 예상(~23.2%)을 압도하며 8/7 기준 **+50.4%**, 8/28 최종 **+52.0%**(2021-Q2 이후 최고) 이익 성장 기록.
- **③ 왜 그렇게 됐나:**
  - **4월 초 미-이란 휴전 합의로 유가 급락:** 2026-04-08 조건부 임시 휴전 발표 직후 브렌트유가 하루 13~15% 급락($110~$125대 → $92~$95대)하며 1분기 승자였던 에너지(`XLE -28.13%p`)·유틸리티(`XLU -16.03%p`)에서 전쟁 프리미엄이 급속히 빠짐(`2026-04-08`, [Morningstar](https://global.morningstar.com/en-nd/markets/stock-markets-soar-oil-prices-tumble-us-iran-ceasefire), [Anadolu](https://www.aa.com.tr/en/energy/general/energy-prices-plunge-following-us-iran-ceasefire/56227)).
  - **AI 메모리 슈퍼사이클 폭발:** HBM·고성능 DRAM 공급 부족과 Micron의 6월 회계 3분기 폭발적 실적(매출·마진 급증)을 계기로 AI 랠리가 GPU 단일 종목을 넘어 메모리·장비 전반으로 확산되며 `SMH +71.07%`·`XLK +43.36%` 기록적 랠리([Morningstar](https://www.morningstar.com/markets/7-charts-q2-markets-highlights-big-ai-rally-gets-even-bigger), [S&P Global](https://www.spglobal.com/market-intelligence/en/news-insights/research/2026/06/micron-a-look-at-memory-ahead-of-earning), [Investing.com](https://www.investing.com/analysis/semiconductor-stocks-face-a-new-test-after-an-87-quarterly-surge-200684547)).
  - **케빈 워시(Kevin Warsh) 연준 의장 취임 및 매파 선회:** 5월 취임 후 6월 17일 첫 FOMC 성명서에서 금리는 3.50~3.75%로 동결했으나 포워드 가이던스를 축소하고 *"물가가 2% 목표 대비 높다, 위원회는 물가 안정을 달성할 것"* 이라며 강경 매파 기조를 천명(`2026-06-17`, [Federal Reserve](https://www.federalreserve.gov/newsevents/pressreleases/monetary20260617a.htm), [ING](https://think.ing.com/articles/fed-leans-hawkishly-as-it-delivers-higher-rates/)).
- **④ 믿음과 결과의 간극:** 펀드매니저들이 4월 초 스태그플레이션·유가 공포로 현금·방어 포지션을 극단적으로 쌓은 직후, 휴전 촉매가 터지며 1분기 패자였던 반도체·기술·중소형(`SMH`, `XLK`, `IWM`)이 역사적 급등을 기록하고 1분기 승자(`XLE`, `XLU`)가 꼴찌로 추락함.
- **⑤ 돈의 흐름:** 에너지·유틸리티·현금 → AI 메모리·반도체(`SMH`)·대형기술(`XLK`)·중소형(`IWM`)으로 완전 역전.
- **⑦ 시사점:** 컨센서스가 한쪽 꼬리 위험(스태그플레이션·전쟁)에 쏠려 방어 포지션을 과도하게 쌓은 직후에는 촉매 하나가 해소되는 순간 반대편 주도주가 폭발함.

---

## 3. 2026년 3분기 (`2026-Q3`: 2026-07-01 ~ 2026-09-30)

- **① 그 분기에 시장이 믿었던 것 (초기 출처 · 허용 창 `2026-06-01 ~ 2026-07-22`):**
  - `[기관]` BlackRock Investment Institute — *2026 Midyear Global Outlook: Scarcity vs. Abundance* (`2026-06/07`, [BlackRock](https://www.blackrock.com/institutions/en-global/institutional-insights/thought-leadership/blackrock-investment-institute/global-investment-outlook)): AI 인프라 물리적 희소성(전력·칩·메모리·데이터센터)이 지속되며 미국 주식 비중 확대가 유효하다고 판단.
  - `[기관]` JPMorgan / Morgan Stanley — *Midyear 2026 Outlook* (`2026-06/07`, [JPMorgan](https://www.jpmorgan.com/insights/global-research/outlook/mid-year-outlook), [Morgan Stanley](https://www.morganstanley.com/insights/articles/investment-outlook-midyear-2026)): 끈적한 물가로 연준이 연내 동결(Hold)을 유지할 것으로 보았으나(금리 인상까지는 기본 경로에 미반영), 견조한 이익과 설비투자가 시장을 지탱할 것으로 전망.
  - `[기관]` Bank of America — *Global Fund Manager Survey (July 2026)* (`2026-07`, [TradingView/Mace](https://www.tradingview.com/news/macenews:12a91c3ce094b:0-bofa-global-research-fund-manager-survey-fund-managers-reduce-cash-holdings-move-into-stocks-and-bonds-in-july/), [BigGo](https://finance.biggo.com/news/73b53596-b8a8-4ae1-a84e-b46230642f2d)): 현금 비중이 **3.6%** 까지 급락해 매도 신호 발동, **82%가 글로벌 반도체 매수(Long Semiconductors)를 가장 쏠린 거래**로, 45%가 AI 버블을 1순위 꼬리 위험으로 지목.
  - `[기관]` FactSet — *Earnings Insight* (`2026-07-10`, [PDF 0710](https://advantage.factset.com/hubfs/Website/Resources%20Section/Research%20Desk/Earnings%20Insight/EarningsInsight_071026.pdf)): 3분기에도 높은 두 자릿수 이익 성장 지속 전망.
- **② 실제로 일어난 일 (`quarterly_facts.json` 확정 수치):**
  - 지수: `SPY +2.12%`, `QQQ +0.46%`, `SMH -7.15%` (ex_spy `-9.27%p`), `IGV +17.53%` (`+15.41%p`), `RSP -2.23%` (`-4.35%p`), `IWM -7.51%` (`-9.63%p`).
  - 섹터 상대수익(SPY 대비): 상위 3 `XLE +13.68%p` (절대 `+15.80%`), `XLV +4.03%p` (`+6.15%`), `XLC +1.46%p` (`+3.58%`) / 하위 3 `XLY -9.32%p` (`-7.20%`), `XLI -11.97%p` (`-9.85%`), `XLU -15.13%p` (`-13.01%`).
  - 거시: `US02Y +0.45%p` (`4.43 → 4.88%`), `US10Y +0.46%p` (`4.83 → 5.29%`), `HY OAS +0.47%p` (`2.65 → 3.12%`), `DXY +0.26` (`101.19 → 101.45`).
  - 실적 시즌 결산 (`[기관]` FactSet — *Earnings Insight*, `2026-11-20`, [PDF 1120](https://advantage.factset.com/hubfs/Website/Resources%20Section/Research%20Desk/Earnings%20Insight/EarningsInsight_112026.pdf)): S&P 500 Q3 혼합 이익 성장률 **+32.9%**(3개 분기 연속 +25% 초과). 특히 **비-Mag7 493개 기업(+34.7%)이 Mag7(+27.0%) 성장률을 추월**하며 이익 확산 확인.
- **③ 왜 그렇게 됐나:**
  - **9월 FOMC 3년 만의 금리 인상(+25bp):** `2026-09-16` 케빈 워시 의장 체제 첫 긴축으로 만장일치(12-0) **3.75~4.00% 인상** 단행(2023년 7월 이후 첫 인상, [Federal Reserve](https://www.federalreserve.gov/newsevents/pressreleases/monetary20260916a.htm), [FT Mercati](https://www.ftmercati.com/en/federal-reserve-raises-rates-to-3-75-4-00-in-first-hike-under-chair-warsh-signal-193365.html)).
  - **미 10년물 국채금리 5.29% 돌파 및 휴전 균열 유가 반등:** 뜨거운 GDP·끈적한 CPI·AI 부채발행·9월 금리 인상이 겹치며 10년물 금리가 2007년 이후 처음으로 5%를 돌파(`5.29%` 마감), 7월 초 미-이란 휴전 균열로 유가가 재반등하며 `XLE +13.68%p` 1위 복귀([S&P Global 0708](https://www.spglobal.com/energy/en/news-research/latest-news/crude-oil/070826-factbox-oil-futures-pass-80b-as-us-iran-ceasefire-appears-to-collapse), [Corbett Road](https://www.corbettroad.com/post/q3-2026-market-review-yields-rising), [Halo Investing](https://haloinvesting.com/journal/september-2026-market-recap-treasury-yields/)).
  - **쏠림 해소 & 부채 민감주 타격:** 7월 FMS에서 82%가 쏠려 있던 반도체(`SMH -7.15%`)와 변동금리 부채 비율이 높은 중소형(`IWM -7.51%`)·유틸리티(`XLU -15.13%p`)가 금리 급등에 꺾이고, 설비부담이 적은 소프트웨어(`IGV +17.53%`)와 헬스케어(`XLV +4.03%p`)가 저가 반등함.
- **④ 믿음과 결과의 간극:** 시장은 '연내 금리 동결 + 반도체/인프라 주도'를 믿었으나, 실제는 9월 금리 인상 재개와 10년물 5.29% 쇼크가 쏠림 포지션(`SMH`)과 고차입 중소형(`IWM`)을 강타함.
- **⑤ 돈의 흐름:** 과밀 반도체(`SMH`)·금리민감 중소형/유틸리티(`IWM`, `XLU`) 이탈 → 에너지(`XLE`)·소프트웨어 반등(`IGV`)·헬스케어(`XLV`)로 이동.
- **⑦ 시사점:** 금리 인상 사이클이 재개되고 장기금리가 5%를 넘어서면, S&P 500 전체 이익이 +32.9% 성장하더라도 가장 쏠려 있던 자산과 차환·조달 비용에 취약한 영역부터 무너짐.

---

## 4. 2026년 4분기 (`2026-Q4`: 2026-10-01 ~ 2026-12-11 기준)

- **① 그 분기에 시장이 믿었던 것 (초기 출처 · 허용 창 `2026-09-01 ~ 2026-10-22`):**
  - `[기관]` Morningstar — *Q4 2026 Stock Market Outlook* (`2026-10`, [Morningstar](https://www.morningstar.com/markets/q4-2026-stock-market-outlook-individual-stock-selection-looks-increasingly-important)): 미국 증시가 내재가치 대비 약 10% 할인 상태이며 실적과 생산성 성장이 주가를 뒷받침할 것으로 보되, 대형주 편중으로 개별 종목 선별 중요성 강조.
  - `[기관]` U.S. Bank Asset Management / Goldman Sachs AM — *Q4 2026 Investment Outlook* / *Market Know-How 4Q 2026 ("Yield Ahead")* (`2026-10`, [U.S. Bank PDF](https://www.usbank.com/content/dam/usbank/en/documents/pdfs/wealth-management/q4-2026-investment-outlook.pdf), [GSAM](https://am.gs.com/en-us/advisors/insights/article/market-know-how)): 소비·대출·설비투자 기반의 경기 회복력을 전제하면서도 채권금리 상승 레짐 변화와 종목 차별화 필요성을 지적.
  - `[기관]` Bank of America — *October 2026 FMS* (`2026-10`, [Mace News](https://macenews.com/bofa-global-research-fund-manager-survey-lower-growth-and-lower-inflation-expectations-lead-to-tweaking-of-asset-allocations-in-october/), [XTB](https://www.xtb.com/int/market-analysis/news-and-research/us500-near-record-highs-weaker-bofa-survey-and-nfib-data-fail-to-dent-sentiment)): 1순위 꼬리 위험으로 '무질서한 채권금리 급등(10년물 5.9~6% 돌파 시 주식→채권 이탈)', 2순위로 'AI 과잉투자/버블'을 지목했으나 실제 증시 고점 부근에서는 여전히 실적 방어 기대가 우세.
  - `[기관]` FactSet — *Earnings Insight* (`2026-10-16`, [PDF 1016](https://advantage.factset.com/hubfs/Website/Resources%20Section/Research%20Desk/Earnings%20Insight/EarningsInsight_101626.pdf)): Q4 이익 추정치가 이례적으로 상향 조정되며 **+28.6~29.2%** 고성장 지속 예상.
- **② 실제로 일어난 일 (`quarterly_facts.json` 확정 수치 · 12/11 마감 기준):**
  - 지수: `SPY -7.52%`, `QQQ -13.41%`, `SMH -29.88%` (ex_spy `-22.36%p`), `IGV -8.82%` (`-1.30%p`), `RSP +1.87%` (`+9.39%p`), `IWM -5.27%` (`+2.25%p`).
  - 섹터 상대수익(SPY 대비): 상위 3 `XLP +18.29%p` (절대 `+10.77%`), `XLV +14.08%p` (`+6.56%`), `XLRE +14.02%p` (`+6.50%`) / 하위 3 `XLI +5.45%p` (`-2.07%`), `XLE +3.16%p` (`-4.36%`), `XLK -12.75%p` (`-20.27%`).
  - 거시: `US02Y -0.14%p` (`4.88 → 4.74%`), `US10Y -0.41%p` (`5.29 → 4.88%`), `HY OAS +0.64%p` (`3.12 → 3.76%`, 12/10 기준), `DXY +4.04` (`101.45 → 105.49`).
  - 실적 추정 (`[기관]` FactSet — *Earnings Insight*, `2026-12-04`, [FactSet](https://www.factset.com/earningsinsight), [GrowBeansprout](https://growbeansprout.com/sp500-us-market-outlook-dec-2026)): Q4 S&P 500 이익 성장률 추정 **+29.4%** (4개 분기 연속 +25% 초과 페이스, 비-Mag7 493개 기업이 성장 기여 확대).
- **③ 왜 그렇게 됐나:**
  - **12월 FOMC 올해 두 번째 인상(+25bp) 및 2027 점도표 4.6% 쇼크:** `2026-12-09` FOMC 만장일치(12-0)로 **4.00~4.25%** 인상 단행, 2027년 말 점도표 중앙값을 9월 4.1%에서 **4.6%(추가 2회 인상 시사)** 로 상향(`2026-12-09`, [KPMG](https://kpmg.com/us/en/articles/2026/december-2026-fomc-meeting.html), [MUFG Research](https://www.mufgresearch.com/rates/december-2026-fomc-recap/), [Time](https://time.com/article/2026/12/09/trump-federal-reserve-rate-hike-kevin-warsh-inflation/)).
  - **미 상무부 BIS AI 칩 원격접속 차단 & NDAA 대중 수출 차단 법제화:** `2026-11-16`(발효 `11-19`) BIS가 클라우드 원격 AI 연산 및 동남아·브라질 등 경유 수출을 통제하는 잠정최종규칙을 발표했고, `2026-12-11` 의회 NDAA(AI Overwatch Act 등)에 Blackwell급 칩 18개월 대중 수출 금지가 포함되며 `SMH -29.88%` 폭락 촉발(`2026-11-16`, [BIS](https://www.bis.gov/press-release/bis-issues-rule-addressing-remote-access-american-super-intelligence-technology); `2026-11`, [Skadden](https://www.skadden.com/insights/publications/2026/11/ai-diffusion-2-bis-introduces-new-export-controls); `2026-12-11`, [Business Standard](https://www.business-standard.com/world-news/us-lawmakers-blast-nvidia-despite-fresh-move-to-curb-chip-smuggling-126121101055_1.html)).
  - **AI 부채 사슬 균열 & 신용 스프레드 급등:** CoreWeave 5년 CDS가 `1,233bp`를 넘어 `1,314~1,400bp`대까지 치솟고(`2026-11-20`, [AI Weekly](https://aiweekly.co/alerts/coreweave-five-year-cds-blows-out-to-1233bp-as-ai-credit-trade-cracks-oracle)), Oracle 5년 CDS가 사상 최고 **385bp**(`2026-12-08`, [DSML Holdings](https://www.dsmlholdings.com/market-views/oracle-credit-default-swap-record-ai-data-centre-debt-2026-12)), 영국/웨스트버지니아 Nscale의 Anthropic $45B 임대 데이터센터(Monarch Compute Campus) 착공 중단 보도([Business Insider](https://www.businessinsider.com/debt-market-distress-data-centers-ai-stocks-2026-12), [BigGo](https://finance.biggo.com/news/8a808b7de5ad4005))가 이어지며 **미 10년물 금리가 41bp 내려오는(5.29→4.88%) 동안 하이일드 가산금리(HY OAS)는 64bp 확대(3.12→3.76%)되는 '신용 경계' 발생.**
- **④ 믿음과 결과의 간극:** 시장은 '강한 기업이익(+29.4%)이 고금리를 계속 이긴다'고 보았으나, 실제는 ①12월 추가 금리인상+매파 점도표, ②AI 칩 수출통제, ③AI 인프라 부채·CDS 균열이 동시에 겹치며 기술주(`XLK -12.75%p`)와 반도체(`SMH -29.88%`)가 무너지고 필수소비(`XLP +18.29%p`)·헬스케어(`XLV +14.08%p`)·동일가중(`RSP +9.39%p`)으로 대이동이 일어남.
- **⑤ 돈의 흐름:** 대형 반도체·부채 의존 AI 인프라 → 필수소비·헬스케어·리츠(`XLP`, `XLV`, `XLRE`) 및 동일가중(`RSP`), 그리고 아래 5절에서 확인되는 개별 촉매 보유 종목(현금인수 피인수·임상·사이버보안·비용절감)으로 이동.
- **⑥ 우리 리포트는 그때 뭐라 했나 (12/02 ~ 12/11 장부 채점 실적):**
  - 기계 채점 완료 5건 중 4건 적중(표본 부족·참고용): `SMH $480 아래 유지`(적중), `SMH $469.17 터치`(적중), `PANW $390 위 유지`(적중), `ABNB 50일선 위 유지`(적중).
  - 틀림·철회 1건: `CRWD 50일선($244.24) 위 유지` 주장(12/10 종가 $234.57 이탈로 철회) + 초기 수동 주장 중 `PWR` 약세 판단은 하원 인허가 개혁법 통과·200일선 회복으로 철회.
- **⑦ 시사점:** 10년물 금리 하락에도 하이일드 스프레드(+64bp)가 벌어지고 달러(DXY 105.49)가 뛰는 국면은 '성장·신용 경계' 신호임. 반도체 베타 하락장에서도 개별 M&A·임상·가이던스 상향·사이버보안 종목은 폭발적 알파를 냄.

---

## 5. 2026년 4분기 놓친 승자 13종 원인 조사 (`missed_winners.json`, `2026-12-11` 기준)

`SPY -7.52%`(3M `-7.31%`), `SMH -29.88%` 급락장 속에서도 아래 13종이 4분기 시장 대비 큰 초과수익을 기록했으나 시스템 필터에 걸려 놓침.

| 티커 | 종가(\$) | 시총(\$B) | 1M 수익(ex_SPY) | 3M 수익(ex_SPY) | 촉매 분류 | 핵심 차단 사유 |
|---|---:|---:|---:|---:|---|---|
| **MOD** | 253.00 | 13.5 | +131.39% (+138.57%p) | +50.89% (+58.20%p) | 사업분할 + **M&A 피인수** | 데일리피어 밖 · 시총 600위 컷 |
| **NTSK** | 33.51 | 14.0 | +50.88% (+58.06%p) | +124.15% (+131.46%p) | **실적 비트 + AI 보안** | 데일리피어 밖 · 주간순위 16위(>15) |
| **INSM** | 170.09 | 37.4 | +42.35% (+49.53%p) | +32.90% (+40.21%p) | **실적 급증 + M&A 피인수** | 데일리피어 밖 |
| **RBLX** | 71.58 | 51.2 | +39.89% (+47.07%p) | +58.01% (+65.32%p) | **실적/리텐션 + 투자의견 상향** | 데일리피어 밖 · 주간순위 72위(>15) |
| **FTNT** | 173.11 | 127.2 | +36.18% (+43.36%p) | +9.29% (+16.60%p) | **실적·가이던스 + 양자암호 수혜** | 주간순위 25위(>15) |
| **SMMT** | 23.96 | 19.2 | +33.85% (+41.03%p) | +39.30% (+46.61%p) | **임상 3상 성공** | 데일리피어 밖 · ev_score 1/5 |
| **CHTR** | 175.76 | 22.7 | +32.04% (+39.22%p) | +23.74% (+31.05%p) | **비용절감($2B) + Capex 피크아웃** | 데일리피어 밖 · ev_score 2/5 |
| **PANW** | 439.82 | 361.1 | +30.19% (+37.37%p) | +29.94% (+37.25%p) | **실적·가이던스 + M&A + 양자암호** | 주간순위 99위(>15) |
| **S** | 31.07 | 10.8 | +30.00% (+37.18%p) | +56.84% (+64.15%p) | **실적·ARR + 목표가 상향** | 데일리피어 밖 · 시총 600위 컷 |
| **AXON** | 394.08 | 32.1 | +29.52% (+36.70%p) | -17.98% (-10.67%p) | **Q3 급락 후 계약지연 해명 반등** | 데일리피어 밖 · 주간순위 83위(>15) |
| **ANT** | 121.64 | 1,625.9 | +9.09% (+16.27%p) | +9.09% (+16.40%p) | **신규상장(IPO)** | 데일리피어 밖 · 30일 거래량 누락 |
| **META** | 687.34 | 1,757.0 | +6.28% (+13.46%p) | +5.18% (+12.49%p) | **AI 광고 + Muse 흥행·Top Pick** | 데일리피어 밖 · 주간순위 34위(>15) |
| **SPCX** | 144.76 | 1,966.0 | +0.97% (+8.15%p) | -3.50% (+3.81%p) | **6월 IPO 후 흑자전환·합병협상 종료** | 데일리피어 밖 · SMA200 누락 |

### 종목별 상세 근거 및 1차/언론 출처 (`<= 2026-12-11`)

1. **`MOD` (Modexus Solutions, Inc.) — 사업구조 전환 + 삼성전자 \$14.5B 현금인수**
   - **원인:** `2026-10-01` Modine Manufacturing이 기존 Performance Technologies(자동차·열관리) 사업을 분할해 Gentherm과 RMT 합병을 완료하고, AI 데이터센터 냉각·상업용 HVAC 중심의 **Modexus Solutions**로 사명·사업 재편을 진행함. 이어 `2026-12-08~09` **삼성전자**가 주당 **\$267.35 전액 현금(총 약 \$14.5B)** 인수 본계약을 발표하며 주가가 인수가 부근(\$253)까지 1M +131.39% 폭등.
   - **출처:** Modine IR (`2026-10-01`, [Modine Release](https://investors.modine.com/news/news-details/2026/Modine-Completes-Spin-off-and-Combination-of-its-Performance-Technologies-Business-with-Gentherm/default.aspx)), Modexus/Modine IR (`2026-12-08`, [Acquisition Release](https://investors.modine.com/news/news-details/2026/Modexus-Solutions-and-Samsung-Announce-Definitive-Agreement-for-Samsung-to-Acquire-Modexus-for-267-35-Per-Share-in-Cash/default.aspx)), StockInvest (`2026-12-09`, [Digest](https://stockinvest.us/digest/digest-samsung-modexus-cooling-acquisition-2026-12-09)).

2. **`NTSK` (Netskope, Inc.) — 실적 비트 + AI 에이전트 보안 모멘텀**
   - **원인:** 분기 실적·가이던스 상회와 함께 *Netskope One* 플랫폼의 **Amazon Bedrock AgentCore** 통합·AWS Marketplace 확장 등 AI 보안 수요가 부각되고, 12월 초 신규 CFO 선임 및 월가 목표가 상향이 겹치며 11월 중순 저점 대비 급등(3M +124.15%, 1M +50.88%).
   - **출처:** Netskope IR ([Netskope Release](https://www.netskope.com/press-releases/netskope-announces-strong-fourth-quarter-and-fiscal-year-2026-financial-results)), TradingView ([Weekly Recap](https://www.tradingview.com/news/tradingview:ce35d4f9686c3:0-weekly-recap-netskope-beats-estimates-and-analysts-raise-price-targets/)), Tickeron ([NTSK +28.7%](https://tickeron.com/blogs/netskope-ntsk-shares-advance-28-7-in-a-month-after-earnings-beat-and-ai-security-momentum-52792/)).

3. **`INSM` (Insmed Incorporated) — Q3 매출 +268% 급증 + Sanofi \$41B 현금인수**
   - **원인:** Q3 2026 실적에서 신약 **BRINSUPRI** 출시 흥행에 힘입어 매출이 전년비 +268% 급증(\$524.4M)하고 ARIKAYCE FDA 우선심사(목표일 2027-01-28)를 획득한 데 이어, `2026-11-24` **Sanofi**가 주당 **\$175 현금(총 약 \$41.0B, ~46% 프리미엄)** 인수 계약을 발표하며 주가가 인수가 근접 수준으로 급등.
   - **출처:** TIKR (`2026-11`, [Sanofi $41B Buyout](https://www.tikr.com/blog/insmed-soars-14-on-41-billion-sanofi-buyout-a-major-strategic-step)), VT Markets ([INSM Earnings & Pipeline](https://www.vtmarkets.com/discover/insmed-stock-insm-share-price-forecast-news-guide/)), Nasdaq ([INSM Releases](https://www.nasdaq.com/market-activity/stocks/insm/press-releases)).

4. **`RBLX` (Roblox Corporation) — 유저 리텐션 최고치 + BofA 더블 업그레이드·AI 제작도구**
   - **원인:** 10월 말 Q3 예약(\$1.7B)·DAU(1.38억, +12% YoY)·2021년 이후 최고 리텐션을 기록했으나 Q4 가이던스 보수화로 주춤한 뒤, 12월 **BofA Securities**가 투자의견을 Neutral→Buy로 **더블 업그레이드**하고 목표가를 \$48→\$80로 상향(Morgan Stanley \$68). AI 코딩 도구 *Roblox Build*의 12월 출시가 게임 공급 붐을 이끌 것이라는 평가로 1M +39.89% 급등.
   - **출처:** Investing.com UK ([RBLX Surge](https://uk.investing.com/news/stock-market-news/why-is-roblox-stock-surging-today-93CH-5022665)), Motley Fool (`2026-12-11`, [Best Retention Since 2021](https://www.fool.com/investing/2026/12/11/roblox-just-posted-its-best-retention-since-2021-here-s-why-that-matters-for-2027/)), TradingKey ([Transcript](https://www.tradingkey.com/news/transcripts/262256141-tradingkey)).

5. **`FTNT` (Fortinet, Inc.) — Q3 호실적·가이던스 상향 + 포스트양자암호("Y2K") 사이클**
   - **원인:** Q3 2026 매출 \$2.08B(+20% YoY, 제품 매출 +37%)·빌링스 \$2.34B(+29% YoY) 호실적 및 2026년 연간 가이던스 상향(\$8.125B~\$8.215B). 여기에 12월 NSA의 포스트양자암호(PQC) 전환 권고와 PANW CEO의 "Y2K급 하드웨어·소프트웨어 교체" 발언이 하드웨어 방화벽 교체 수요가 큰 Fortinet에 강력한 매수세를 유입시킴.
   - **출처:** Nasdaq ([FTNT Q3 Earnings](https://www.nasdaq.com/articles/fortinet-surges-1103-year-date-should-you-hold-stock-now)), TIKR ([PQC Y2K Event](https://www.tikr.com/blog/fortinet-rises-3-as-palo-alto-ceo-says-updating-cryptography-will-be-like-a-y2k-event)), Trefis (`2026-12-09`, [FTNT Run](https://www.trefis.com/stock/ftnt/articles/632444/could-you-have-seen-fortinet-stock-s-run-coming/2026-12-09)).

6. **`SMMT` (Summit Therapeutics Inc.) — HARMONi-3 폐암 3상 임상 1차 평가지표 충족**
   - **원인:** `2026-11-30` 이중특이항체 **ivonescimab** + 화학요법의 1차 비소세포폐암(NSCLC) 글로벌 3상 **HARMONi-3**에서 대조군(Keytruda + 화학요법) 대비 무진행생존기간(PFS 중앙값 10.4개월 vs 6.4개월, 위험 30% 감소) 1차 평가지표 충족 발표로 당일 **+92% 폭등** (이후 별건 CRL·OS 미성숙 우려로 일부 반납했으나 1M +33.85% 유지).
   - **출처:** Motley Fool (`2026-11-30`, [HARMONi-3 Breakthrough](https://www.fool.com/coverage/stock-market-today/2026/11/30/stock-market-today-nov-30-summit-therapeutics-just-delivered-a-major-cancer-drug-breakthrough-is-the-stock-a-buy/)), Kalkine ([SMMT +57% Month](https://kalkine.com.au/news/healthcare/why-did-summit-therapeutics-nasdaqsmmt-rally-5709-in-a-month-even-with-a-split-regulatory-picture)).

7. **`CHTR` (Charter Communications, Inc.) — \$2B 비용절감 + Capex 피크아웃(FCF 전환)**
   - **원인:** 11월 Q3 실적 발표에서 Cox Communications 통합 기반 신운영모델과 **연간 \$2B 추가 비용절감** 계획을 공개한 데 이어, `2026-12-08` UBS 컨퍼런스에서 레거시 Cox 광대역 순감 둔화·Starlink 영향 제한적·2027~2028년 대규모 설비투자 축소(잉여현금흐름 급증 예고)를 확인하며 1M +32.04% 랠리.
   - **출처:** Charter Newsroom (`2026-11`, [Q3 2026 Results & Operating Model](https://corporate.charter.com/newsroom/charter-announces-third-quarter-2026-results-and-launches-new-operating-model)), StocksToBuyNow (`2026-12-08`, [UBS Conference Rally](https://www.stockstobuynow.ai/news/why-charter-communications-inc-chtr-stock-is-up-today-2026-12-08/)), Seeking Alpha ([Broadband & Cost Cuts](https://seekingalpha.com/news/4680374-charter-communications-climbs-11-percent-as-broadband-losses-ease-and-cost-cuts-target-2)).

8. **`PANW` (Palo Alto Networks, Inc.) — FY27 Q1 서프라이즈·가이던스 상향 + AI 인수 + 양자암호**
   - **원인:** `2026-11-18` FY27 Q1 매출 \$3.45B(+39% YoY, 예상 \$3.31B 상회)·조정 EPS \$1.05 서프라이즈 및 연간 매출 가이던스 상향(\$14.52B~\$14.57B), AI 스타트업 Applied Compute \$4.5B 인수 발표. 12월 NSA 포스트양자암호 권고 및 Wedbush 목표가 \$525 상향이 추가 상승 견인.
   - **출처:** Investing.com ([PANW Lifts Annual Forecast](https://www.investing.com/news/stock-market-news/cybersecurity-stocks-rise-after-palo-alto-networks-lifts-annual-forecast-93CH-5038574)), Kalkine ([PANW 1M Rally](https://kalkine.com.au/news/technology/which-developments-lifted-palo-alto-networks-nasdaqpanw-by-4272-in-one-month)), Tickeron ([PANW $525 Target](https://tickeron.com/blogs/palo-alto-networks-panw-a-50-1-rally-and-a-525-target-that-may-already-be-priced-in-58393/)).

9. **`S` (SentinelOne, Inc.) — 실적 비트 + 기록적 순신규 ARR + 목표가 상향**
   - **원인:** 최근 분기 실적에서 EPS \$0.11(예상 \$0.09)·매출 \$314.7M(+21.5% YoY) 서프라이즈와 기록적 순신규 ARR·비GAAP 마진 개선을 입증, `2026-12-07` Wells Fargo 등 애널리스트 상향과 함께 52주 신고가 경신(3M +56.84%, 1M +30.00%).
   - **출처:** MarketBeat (`2026-12-07`, [SentinelOne 52W High](https://www.marketbeat.com/instant-alerts/price-sentinelone-nyse-s-hits-new-52-week-high-on-analyst-upgrade-2026-12-07/)).

10. **`AXON` (Axon Enterprise, Inc.) — Q3 가이던스 쇼크 급락 후 '조달 지연 해명' 기술적 반등**
    - **원인:** `2026-11-05` Q3 매출 \$909M(+28% YoY)에도 컨센서스(\$934M~\$936M)·EPS(\$1.72 vs \$1.89)를 하회하고, 연방 Dedrone 대드론 계약 \$130M을 2026년 가이던스에서 제외하며 Skydio \$1.2B 지분투자 부담이 겹쳐 2년래 저점까지 급락(3M -17.98%). 이후 11월 하순~12월 초 Nasdaq 런던 컨퍼런스 등에서 연방 계약이 '취소가 아닌 정부 조달 지연'이며 핵심 사업이 ~30% 성장·소프트웨어 매출 +43% YoY(\$437M)·미국 침투율 15%에 불과함을 해명하고 신제품 Axon Body 5를 공개하며 1M +29.52% 반등.
    - **출처:** Axon IR (`2026-11-05`, [Q3 2026 Earnings](https://investor.axon.com/2026-11-05-Axon-reports-record-Q3-2026-revenue-of-909-million,-up-28-year-over-year)), Motley Fool (`2026-11-07`, [Plunged to 2-Year Low](https://www.fool.com/investing/2026/11/07/axon-plunged-to-a-2-year-low-here-s-why-it-could-be-a-golden-buying-opportunity/)), Nasdaq ([Delayed Counter-Drone Deals](https://www.nasdaq.com/articles/axon-enterprise-sees-growth-beyond-delayed-counter-drone-deals)), Investing.com ([Nasdaq London Conference](https://www.investing.com/news/transcripts/axon-at-55th-annual-nasdaq-london-investor-conference-software-leads-93CH-5076954)).

11. **`ANT` (Anthropic, PBC Class A) — 11/19 초대형 IPO 상장 및 상장 후 초과수익**
    - **원인:** `2026-11-18` 공모가 **\$83.00**(공모 밸류 약 \$1.5T) 확정 후 `2026-11-19` Nasdaq 데뷔(시초가 \$111.50, 첫날 종가 \$97.17로 장중 시총 \$2T 돌파). 이후 기술주 하락장 속에서도 대표 AI 랩 상장 모멘텀으로 \$121.64(SPY 대비 +16.27%p)까지 상승했으나, 상장 초기라 '30일 평균 거래량' 누락으로 필터 차단.
    - **출처:** Anthropic (`2026-11-18`, [IPO Pricing](https://www.anthropic.com/news/anthropic-prices-initial-public-offering)), Fortune (`2026-11-19`, [First-Day Trading](https://fortune.com/2026/11/19/anthropic-ipo-first-day-trading-nasdaq-record-valuation/)).

12. **`META` (Meta Platforms, Inc.) — AI 광고 효율화 + 'Muse' EU 앱스토어 1위·월가 Top Pick**
    - **원인:** Q4 매출 가이던스 \$73B~\$76B의 견조한 광고 본업이 CapEx 우려를 방어하는 가운데, 에이전트 AI 앱 **Muse**의 EU 27개국 출시 흥행(앱스토어 상위권) 및 12월 JPMorgan의 2027 인터넷 Top Pick 선정·Stifel Buy(\$765) 개시가 겹치며 기술주 약세장 속 +6.28%(SPY 대비 +13.46%p) 방어·반등.
    - **출처:** Investing.com ([Why Meta Rallying](https://www.investing.com/news/stock-market-news/why-is-meta-platforms-stock-rallying-today-93CH-5082267)), Stocktwits ([JPMorgan Top Pick & Muse](https://stocktwits.com/news-articles/markets/equity/meta-stock-jumps-as-jp-morgan-names-it-among-top-internet-picks-for-2027-muse-tops-eu-app-store-charts/cN580FaR9yD)), Nasdaq ([Google's Pain Meta's Gain](https://www.nasdaq.com/articles/googles-pain-metas-gain)).

13. **`SPCX` (Space Exploration Technologies Corp) — 6월 IPO 후 Q3 \$4.4B 흑자전환 + 12/07 테슬라 합병 협상 종료**
    - **원인:** `2026-06-12` 공모가 \$135로 Nasdaq 상장(첫날 종가 \$160.95) 후, Q3 2026 매출 \$14.6B(+161% YoY)·순이익 \$4.4B·조정 EBITDA \$8.8B(+306%)로 흑자전환 및 Starlink 가입자 1,300만 명 돌파. `2026-12-07` 테슬라와의 합병 논의 공식 종료로 밸류에이션·지배구조 불확실성이 해소되며 독립 성장 경로가 재부각되어 Q4 급락장 속 +0.97%(SPY 대비 +8.15%p) 상대강도 기록(상장 약 6개월 차라 `SMA200` 누락으로 필터 차단).
    - **출처:** SpaceX IR (`2026-06-11`, [IPO Pricing](https://ir.spacex.com/updates/releases-details/2026/Space-Exploration-Technologies-Corp--Announces-Pricing-of-Initial-Public-Offering/default.aspx)), Nasdaq ([Q3 Results](https://www.nasdaq.com/articles/prediction-100-week-invested-spacex-stock-will-be-worth-much-10-years)), Motley Fool (`2026-11-30`, [Starlink Driver](https://www.fool.com/investing/2026/11/30/is-this-bad-news-for-spacex-s-profit-driver-starlink/)), Seeking Alpha ([SPCX Rating Upgrade](https://seekingalpha.com/article/4977249-spacex-a-1-4-trillion-problem-just-disappeared-rating-upgrade)).

### 놓친 승자 13종이 주는 v2.4 시스템 교훈
1. **지표·유니버스 차단 사각지대:** `ANT`·`SPCX` 같은 초대형 신규상장(\$1.6T~\$2.0T)은 `30일 거래량`·`SMA200` 결측만으로 기계적 탈락했고, `MOD`·`S`는 시총 \$10.8B~\$13.5B로 `시총 600위 컷`에 걸렸으며, `FTNT`·`PANW`·`RBLX`·`META`·`NTSK`는 **사이버보안/소프트웨어 동반 부활** 흐름 속에서도 `주간 순위 15위 컷` 때문에 모두 걸러졌음.
2. **촉매 유형의 4분류:** 4분기 반도체 하락장에서 살아남은 초과수익은 ① **대형 현금인수 M&A**(`MOD`, `INSM`), ② **사이버보안·AI 보안 + 포스트양자 교체 사이클**(`NTSK`, `FTNT`, `PANW`, `S`), ③ **임상·비용절감·유저 리텐션 등 비거시 개별 촉매**(`SMMT`, `CHTR`, `RBLX`, `AXON`), ④ **초대형 신규상장·독립성장 재평가**(`ANT`, `SPCX`, `META`)에서 나왔음.
