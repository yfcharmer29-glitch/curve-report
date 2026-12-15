# 2026-12-15 미국 증시 1차 출처 뉴스 & 반론 정리

> 정리: Claude Code 진행 세션(웹 검색 23회 · 2026-12-16 08:3x KST). 가격·등락률은 `facts.json`(Python) 값이 기준이고, 아래 기사 숫자는 출처 문장 그대로 옮긴 것이에요. 출처끼리 숫자가 엇갈리면 그대로 적었어요. 장중 보도 숫자는 종가가 아니에요.
> Tier 표기: 1 = 회사·정부·거래소 1차 자료 또는 그것을 직접 인용한 주요 통신(AP·Reuters·CNBC·Bloomberg 등) / 2 = 2차 요약·집계 사이트(검증 필요).

## 1. 지수·거시·금리
1. **[근원 PPI가 예상보다 뜨거워 3대 지수 하락 — 다우 약 786pt, 올해 상승분 반납]** (investingLive 장 마감 정리 2026-12-15 · Star-Advertiser(AP 계열) "Dow drops 786 points as energy shares weigh despite Oracle rally" · 여러 시황 사이트, Tier 1~2)
   - 보도 종가: S&P 500 약 6,893.46(−1.30%) · 다우 약 47,714(−786pt, −1.62% · 47,718.78로 적은 곳도 있음) · 나스닥 종합 23,106.43(−0.87%). facts 기준 SPY −1.27%(5일 −4.94%).
   - "다우·나스닥이 2026년 상승분을 모두 지움"(investingLive 제목). 에너지 업종이 유가 하락으로 가장 약했다는 보도(약 −2.4%, 단일 출처 숫자).
   - [Tier 2 · 1차 미확인] "S&P 500 4월 이후 가장 낮은 종가"라는 Reuters 'Trading Day' 제목이 검색에 보였지만 원문 날짜를 확인하지 못했어요 → 본문에 쓰려면 facts의 가격 이력으로만 말해야 해요.
   - https://investinglive.com/news/investinglive-americas-fx-news-wrap-15-dec-dow-and-nasdaq-erase-their-2026-gains/ · https://www.staradvertiser.com/2026/12/15/breaking-news/dow-drops-786-points-as-energy-shares-weigh-despite-oracle-rally/
2. **[11월 PPI — 헤드라인 −0.1%, 근원 +0.4%(예상 +0.2%)]** (BLS 보도자료 2026-12-15 08:30 ET · CNBC, Tier 1)
   - 최종수요 −0.1%(예상 약 −0.2%보다 덜 내림) · 상품 −1.4% · 서비스 +0.5%. 휘발유 −15.6%가 헤드라인 하락의 80% 넘게 차지(CNBC). 원유 −13.0%(BLS).
   - 근원(식품·에너지 제외) +0.4%, 전년 대비 4.9%. 헤드라인 전년 대비 5.7%(10월 6.3%)(StockAnalysis 인용).
   - 다음 발표 2027-01-14(BLS 일정).
   - https://www.bls.gov/news.release/ppi.nr0.htm · https://www.cnbc.com/2026/12/15/wholesale-prices-fell-0point1percent-in-november-but-core-excluding-food-and-energy-rose-0point4percent.html
3. **[윌리엄스 뉴욕 연은 총재 "내년 추가 긴축이 적절할 것"]** (CNBC · Bloomberg · Yahoo/Reuters 2026-12-15, Tier 1)
   - "some further tightening of the stance of policy will likely be appropriate next year", 물가는 "persistently too high, 위험은 위쪽". 시기·폭은 말하지 않고 "데이터 흐름에 따라".
   - 배경: 지난주 FOMC가 기준금리를 4.00~4.25%로 올림(올해 두 번째 인상). 시장은 1/26~27 회의 25bp 인상을 높게 반영(CME FedWatch 약 85% 보도 · Tier 2, 숫자는 출처마다 다를 수 있음).
   - https://www.cnbc.com/2026/12/15/rate-hikes-ai-new-york-fed-williams.html · https://www.bloomberg.com/news/articles/2026-12-15/fed-s-williams-says-more-tightening-needed-to-curb-inflation
4. **[국채 금리 — 발표 직후엔 살짝 올랐다는 보도, 종가 기준은 facts]** (FXEmpire·Finimize 등, Tier 2)
   - 발표 직후 2년물 약 4.74%, 10년물 약 4.87% 보도. 다른 한 보도는 "2년물 4.68%대로 되돌림, 10년물 4.83% 아래".
   - **facts(재무부 당일 값): 2년물 4.67%(1M −0.21%p) · 10년물 4.84%(1M −0.31%p, 3M위치 0%) · 기대물가 2.07%.** 근원 PPI가 뜨거웠는데도 하루 마감은 금리가 내린 쪽이에요. 장중 보도 숫자는 본문에 쓰지 않음.
   - https://www.fxempire.com/forecasts/article/gold-and-silver-ease-as-hotter-core-ppi-pushes-treasury-yields-higher-1652502
5. **[유가 4개월 최저 — 수요 우려가 중동 해운 위협보다 큼]** (Reuters via Investing.com 2026-12-15, Tier 1)
   - 장중 약 2% 하락. WTI 장중 76.09~76.63달러 보도. 내년 공급 증가가 소비 증가를 넘을 것이라는 분석가 인용. facts WTI 76.13달러(1M −14.0%, 3M위치 0%) · 구리 1M −12.6%.
   - https://www.investing.com/news/commodities-news/oil-prices-fall-to-fourmonth-low-as-demand-worries-outweigh-shipping-threats-5088032
6. **[이번 주 남은 일정]** (FXEmpire 주간 일정 · 각종 미리보기, Tier 2)
   - 12/16(수) 11월 소매판매(이번 해 컨센서스는 검색으로 확인 못 함 · 12/15 정리의 '0%'는 2차 출처)
   - 12/17(목) 마이크론(MU) 회계 1분기 실적(장 마감 뒤 · 회사 가이던스 매출 615억±15억 달러, 컨센서스 약 618~619억 달러 보도) · 러트닉 상무장관 상원 은행위(수출 통제·엔비디아 관련, 형식은 청문회/선서 면담으로 출처마다 다름) · ECB·BOE, 그날 밤 BOJ
   - 12/18(금) 나스닥-100 옛 구성 마지막 거래일(12/21 개장 전 변경)
   - https://www.fxempire.com/forecasts/article/the-week-ahead-oracle-micron-earnings-and-retail-sales-test-stocks-1651899

## 2. 반도체 · AI 인프라 · 부채 사슬
7. **[오라클(ORCL) 약 +10% — 실적 다음 날 분석가 호평]** (CNBC "Oracle pops 10% as analysts applaud earnings momentum" 2026-12-15, Tier 1)
   - 실적(12/14 장 마감 뒤): 매출 220.9억 달러(+38%), OCI 매출 100.4억 달러(+146%), 구글·메타 등 신규 계약 420억 달러. 조정 EPS 2.04달러(예상 1.89).
   - **RPO 6,380억 달러(1분기 6,640억에서 감소)** — 일부 보도는 "AI 컴퓨팅 접근을 제한하는 미국 정부 임시 규칙" 영향이라고 씀. 잉여현금흐름은 여전히 마이너스, 부채 큼.
   - 오라클 반등이 다른 기술주 매수로 번지지 않았다는 보도(시황 정리, Tier 2). facts 기준 ORCL +9.86%(5일 +11.46%), IGV +0.62%.
   - https://www.cnbc.com/2026/12/15/oracle-stock-earnings.html
8. **[엔비디아(NVDA) 52주 신저가 — 중국 출하 중단·결제 기한 연장 보도]** (Reuters via CNBC 2026-12-15 · TechCrunch · FT 인용 보도, Tier 1)
   - Reuters(소식통 2명): 미국 규정상 판매가 허용된 L20·RTX Pro 5000·RTX Pro 6000D의 중국 출하를 중단한다고 고객에 통보, 12월 RTX Pro 5500 출하도 취소. 이유·기간은 밝히지 않음. 회사 공식 입장 없음.
   - FT: 아마존 364일·메타 90일 결제 기한(평소보다 김). 엔비디아 SEC 서류에도 "투자등급 고객의 대형 데이터센터 건설에 90일~1년 결제 기한을 줄 수 있다"는 문구.
   - BofA·Evercore ISI가 성장 전망을 낮췄다는 보도(AI 자금 조달 우려·맞춤 칩 경쟁·네오클라우드 수요 둔화, Tier 2).
   - facts 기준 NVDA −3.56%(5일 −8.19%), SMH −1.28%(5일 −3.15%). 52주 고점 대비 약 50% 아래라는 보도(숫자는 facts로만).
   - https://www.cnbc.com/2026/12/15/nvidia-halts-china-shipments-of-ai-chips-that-comply-with-us-export-rules-sources-say.html · https://techcrunch.com/2026/12/15/nvidia-reportedly-pauses-ai-chip-shipments-to-china
9. **[나스닥-100 변경 — 앤트로픽(ANT) 편입, 코어위브(CRWV) 제외 · 12/21 개장 전]** (Nasdaq 발표 인용 Yahoo Finance · StockAnalysis · TheStreet 2026-12-12~15, Tier 1~2)
   - 앤트로픽은 '패스트 엔트리'(12/3 발표 규칙)로 편입, 코어위브는 연간 재조정에서 11/30 기준 시가총액(약 267억 달러) 미달로 제외. 함께 편입: GM·HLT·KMB·MDLN / 제외: ALNY·DXCM·MCHP·ODFL.
   - 추종 자산 8,000억 달러 이상(나스닥) → 추종 펀드가 ANT를 사고 CRWV를 팔아야 함. 민주당 주 5곳 재무 담당자가 편입 연기를 요청했으나 나스닥은 일정 유지(Reuters 인용, 단일 출처).
   - facts 기준 CRWV +4.27%(5일 −8.09%) — 당일 상승 이유의 1차 소식은 찾지 못함.
   - https://stockanalysis.com/news/nasdaq-100-reconstitution-2026-coreweave-out/ · https://www.thestreet.com/investing/anthropic-in-coreweave-out-nasdaq-100
10. **[AI 차입자 쪽에 몰린 신용 압박 · 하이일드 전체는 11월 고점 부근]** (financialmarkets.com 2026-12 · Reuters 등급별 가산금리 인용, Tier 2)
    - AI 차입자 채권 가산금리 중앙값 526bp(12/7 기준, 단일 출처). BB 약 240bp·BB− 300bp 위로 넓어지고, CCC는 11월 말 고점(약 1,415bp)에서 조금 좁혀짐(Reuters 인용). 하이일드 펀드 연속 월간 순유출(11/30까지).
    - **facts: 하이일드 가산금리 3.85%(1M +62bp, 3M위치 100%) · HYG/IEF 0.8253(1M −3.4%) · VIX 25.4.** 기사 속 가산금리 숫자(3.65·3.76·377bp)는 날짜가 달라 본문에 쓰지 않음.
    - https://www.financialmarkets.com/article/junk-bond-spreads-have-not-broken-their-november-high-the-stress-is-piling-up-in
11. **[Nscale 'Monarch'(앤트로픽용) 공사 중단 — 새 소식 없음]** (CNBC 12/11 · Construction Dive, Tier 1)
    - 12/9 중단 발표 이후 자금 조달 완료 보도 없음. 2027년 1분기 조달 예상, 엔비디아 신용 보강·브리지론 논의. 앤트로픽 계약 해지 가능 조항 보도(Bloomberg·FT).
    - https://www.constructiondive.com/news/anthropic-data-center-provider-nscale-pauses-west-virginia-project/877153/
12. **[클라우드플레어(NET) 86억 달러 AI 연산 계약 — 12/14 장 마감 뒤 발표]** (회사 8-K 보도자료 · Reuters · Bloomberg, Tier 1)
    - 미국 AI 회사(이름 비공개)와 7년, 86억 달러 이상(CPU 연산 인프라 79억 + 클라우드 서비스 7.5억 이상). 설비 지출 약 23억 달러 예상, 4분기 매출 목표 상향(8.75~8.76억 달러). GPU가 아니라 CPU — AI 에이전트 트래픽 증가 대비.
    - 다음 날 아침 약 6% 상승 보도(장중, Tier 2).
    - https://www.sec.gov/Archives/edgar/data/0001477333/000147733326000063/net8k12142026exhibit991.htm · https://www.bloomberg.com/news/articles/2026-12-14/cloudflare-signs-8-6-billion-computing-deal-with-major-ai-lab
13. **[마이크론(MU) 12/17 실적 앞두고]** — facts 기준 MU +0.49%(5일 +11.74%), AVGO +0.53%(5일 +12.15%), AMD +1.78%. 반도체 안에서 메모리·AVGO와 NVDA가 갈림.

## 3. 사이버보안 · 현금창출 플랫폼 · 소비
14. **[사이버보안 반등 — 지수 하락 속 상승]** (Seeking Alpha 장중 "Okta climbs 6% as cybersecurity peers trade higher" · Benzinga · FourWeekMBA, Tier 2)
    - BUG ETF +3.55%(FourWeekMBA). OKTA 장중 약 6%(Seeking Alpha 13:09 ET). Benzinga는 사이버 공격 소식과 클라우드플레어 계약을 이유로 들었으나 **원문 날짜·내용을 확인하지 못함 [경보]**. 회사별 1차 소식은 찾지 못함.
    - facts 기준 OKTA +5.20% · PANW +2.21% · CRWD +1.94% · FTNT +1.92%(PANW·FTNT·CRWD·OKTA 모두 5일은 −6.7%~−9.9%). IGV +0.62%.
    - https://seekingalpha.com/news/4682870-okta-climbs-6-percent-as-cybersecurity-peers-trade-higher
15. **[버리의 PANW·CRWD 공매도 — 밸류에이션 논리]** (Benzinga · Motley Fool 12/8 · TipRanks, Tier 2 · 근거는 버리 본인 Substack)
    - PANW가 올해 초 매출의 10배 미만에서 30배로 올랐다는 주장, "회사 목표를 달성해도 연 5.5% 수익" 계산. 반대쪽: 두 회사 영업 지표에 뚜렷한 악화 없음(분석 인용). Bernstein은 양자 내성 암호 이슈의 매출 효과가 오래가지 않을 것이라 경고.
    - https://www.fool.com/investing/2026/12/08/big-short-investor-michael-burry-is-betting-against-the-year-s-hottest-cybersecurity-stocks-should-you-sell/
16. **[CRWD–Zscaler 인수 진행 중]** — 12/15 새 1차 소식 없음(12/15 정리 13번 그대로 · 종료 예상 CRWD 회계 2028년 하반기, 주주 승인·HSR 필요).
17. **[앱러빈(APP)]** — 12/15 새 1차 소식 찾지 못함. facts 기준 APP +0.14%(5일 −0.19%). 12/14 보도 종가 431.93~432.54달러(Seeking Alpha·Yahoo) → **주간 예측 APP ≥ $439.37(만기 12/18) 판정은 facts 종가로만.** Culper 공매도 보고서(12/8) 독립 검증은 여전히 없음.
18. **[유니티(U) 하락 — 실버레이크 지분 매각 서류]** (Seeking Alpha 2026-12-15, Tier 2 · SEC Form 144 언급)
    - 실버레이크가 일부 주식 매각 계획 서류를 냈다는 보도(수량 표기가 출처 안에서도 엇갈림). 다른 보도는 밸류에이션 부담·내부자 매도를 이유로 듦. facts 기준 U −3.91%(5일 −8.79%).
    - https://seekingalpha.com/news/4682789-unity-software-drops-amid-disclosure-that-silver-lake-plans-to-reduce-stake
19. **[에어비앤비(ABNB)·로열캐리비안(RCL)]** — 12/15 회사별 1차 소식 찾지 못함(Tickeron: RCL 회사 소식 없음). facts 기준 ABNB −3.05%, RCL −2.07%, DHI −3.36%.
20. **[은행주]** — 12/15 종가 보도 못 찾음. 12/14 KRE −1.6%, 11거래일 연속 하락(2025-11 이후 최저) 보도(TheStreet·etf.net, Tier 2).

## 4. 반대 증거 · 반론 (Counter-Evidence)
- **반론 1 (연준이 조인다 `FED` 반대):** 근원 PPI가 +0.4%로 뜨겁고 윌리엄스가 "내년 추가 긴축"을 말했는데도, facts의 하루 마감 금리는 2년물 4.67%·10년물 4.84%로 내려갔어요(10년물 3M위치 0%). 유가 4개월 최저(facts WTI 1M −14.0%)·구리(1M −12.6%)·기대물가(2.07%, 1M −0.17%p)가 함께 내려 '성장 둔화' 쪽 가격이 매파 발언보다 강하다는 반론이 가능해요. 헤드라인 PPI는 −0.1%였어요.
- **반론 2 (증설 자금이 빚으로 `CREDIT` · AI 부채 사슬 숏 반대):** 오라클이 하루에 약 10%(facts +9.86%) 오르며 분석가 호평을 받았고, 클라우드플레어도 86억 달러 AI 계약을 공시했어요. CRWV도 +4.27%로 반등했어요. 다만 같은 날 엔비디아가 고객에게 결제 기한을 최대 364일까지 늘려 줬다는 FT 보도는 '판매자가 빚을 대 주는' 신호라 반대 방향 증거이기도 해요. 오라클 RPO 감소·마이너스 FCF도 그대로예요.
- **반론 3 (사이버보안 롱 반대):** 오늘은 4종목 모두 지수보다 강했지만(facts ex_spy_1d PANW +3.48 · FTNT +3.19 · CRWD +3.21 · OKTA +6.47), 5일 수익률은 모두 SPY보다 나빠요(ex_spy_5d −1.74·−2.08·−4.96·−2.64). 하루 반등의 회사별 1차 이유는 찾지 못했고(Benzinga 설명은 [경보]), 버리 공매도의 밸류에이션 논리(매출 30배)는 해소되지 않았어요.
- **반론 4 (현금창출 플랫폼 롱 반대):** APP는 Culper 보고서의 성장 질 문제가 독립 검증으로 해소되지 않았고, ABNB는 회사 소식 없이 −3.05%(소비 쪽 DHI −3.36%·RCL −2.07%와 같은 방향)였어요. 유가·구리 하락과 함께 보면 소비 둔화 쪽 반론이 커져요.
- **반론 5 (반도체 관망 `TH_SUB_SEMI_WAIT` 반대 · 롱 쪽 반론):** NVDA는 신저가지만 MU(5일 +11.74%)·AVGO(5일 +12.15%)·AMD(+1.78%)는 버텨서 반도체 안이 갈라졌어요. 12/17 마이크론이 컨센서스(약 618~619억 달러)를 넘기면 바닥 신호를 늦게 잡을 위험이 있어요. 반대로 같은 날 러트닉 증언에서 수출 제한이 나오거나 엔비디아 중국 출하 중단이 확인되면 하방 위험이에요.
