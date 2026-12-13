# 입구 지도 (Coverage Map) · 2026-12-13

> 기준 시세: `2026-12-11` 종가 (SPY 1개월 `-7.18%`) · 유동성 모집단: NYSE/NASDAQ 보통주 중 시총 50억 달러 이상 & 거래대금 5천만 달러 이상 **1,109종** (`116개` 업종)
> 이 지도는 사각지대 장부(`scripts/missed.py`)의 `entrances`·`blocked_by` 판정 기준표로 그대로 써요.

---

## 1-1. 종목이 들어오는 모든 길 (Entrances)

| 길 | 파일:줄 | 조건 · 기준값 | 하루/주 최대 수 | 비고 |
|---|---|---|---|---|
| 수집·유니버스 목록 (실적·점수 포함) | `app/data/sample_bundle.js` (`UNIVERSE`/`FACTS_STATIC.fundamentals`), `scripts/collect.py:1589-1685`, `scripts/collect.py:1795-1865`, `scripts/tv_scan.py:327-373` | 기존 번들에 등록된 고정 종목(주식 47 + ETF 2 `IGV`/`SMH` + 거시·선물 18). 매일 `scan_tickers`로 점수 칸 재계산 | 주식·ETF **49종** 고정 (자동 확장 없음) | 주간 `sync_bundle_weekly` 또는 수동 개편 때만 추가 |
| 데일리 깔때기 트랙 A | `app/js/engine.js:393-425`, `data/facts.json` (`sectors[].peers`) | `sectors[].peers` 20종 중 `liquidity_ok` AND `evCount >= 3` AND `close > SMA200` | 하루 최대 **20종** (5개 섹터 고정 피어) | 20종 밖 종목은 데일리 깔때기에 들어올 수 없음 |
| 데일리 깔때기 트랙 B | `app/js/engine.js:401-405` | `sectors[].peers` 20종 중 `close <= SMA200` AND `close > SMA50` AND `rs1m > 0` AND `liquidity_ok` AND `evCount >= 3` | 하루 최대 **20종** (트랙 A와 합산) | 200일선 아래 반등 초기 포착용 |
| 사용자 선 (트랙 C) | `data/lines.json`, `scripts/collect.py:2046`, `app/js/engine.js:402-406` | `data/lines.json`에 사용자가 그린 도형이 1개 이상 있는 종목 → 유동성·증거·추세 무관 무조건 통과 | 상한 없음 (현재 주식·ETF **31종** + 거시·선물 8종) | 데일리·주간 수집 및 깔때기 최우선 통과 |
| 데일리 트랙 D (대형 신규·거래대금 예외) | `scripts/collect.py:1346-1418`, 호출 `scripts/collect.py:1827` | NYSE/NASDAQ `stock`/`dr`, `mcap >= $20B`, `Value.Traded >= $100M`, 당일 거래대금 상위 **30위**, AND (`SMA50`/`SMA200`/`rev_yoy`/`eps_yoy` 중 1개 이상 누락) | 하루 최대 **30종** (실제 충족 현재 **3종**: `SPCX`, `ANT`, `SNDK`) | 이평선·실적이 모두 있는 성숙 대형주는 통과 불가 |
| 관찰 · 온도계 · 보유 | `data/ledger.json` (`theses[]`, `stock_role_judgments[]`), `data/portfolio.json`, `scripts/build_writer_brief.py:354-371` | 활성 시나리오(`MAIN` 1 + `SUB` 0~3 + `WATCH_AXIS`) 연결 종목, 역할 판정(`LONG_ACTIONABLE`/`SHORT_ACTIONABLE`/`THERMOMETER`/`WATCH_ONLY`), 보유 종목 | 시나리오 `MAIN` 1 + `SUB` 0~3 / 역할 판정 현재 **63종** | `PRUNE` 제외 |
| 주간 스캐너 후보 (1차 풀 + 2단 깔때기) | `scripts/tv_scan.py:34-78`, `scripts/tv_scan.py:128-176`, `scripts/collect_weekly.py:246-299`, `scripts/collect_weekly.py:852` | NYSE/NASDAQ 보통주, `mcap >= $3B`, `avg_vol_30d >= 50만`, `close >= $10`, 시총 상위 **600개** → `ev_score >= 3` AND (트랙 A 또는 B) → `eps_yoy`·`rs_1m` 2축 순위 평균 정렬 | 1차 풀 **600종** → 주간 후보 상위 **15종**(`passed[:15]`) + 트랙 D (보충 시세 최대 22종+α) | `2026-12-11` 기준 250종이 2단 통과했으나 **235종은 상위 15위 컷에서 탈락** |
| 주간 뉴스 · 딥리서치에서 찾은 이름 | `.agents/workflows/weekly_report.md:33-46`, `.agents/agents/2_judge.md` | 1차 출처·기관 리포트 조사 중 포착한 종목 (방향 배타·`allowed_industries` 일치 필수) | 코드 상한 없음 | **주간→데일리 자동 전달 큐 없음**(판정관이 `ledger.json`에 올릴 때만 다음 데일리로 이어짐) |
| 분기 전망 후보 (`main` v1 + `quarterly-v23`) | `data/quarterly/2027-Q1.json`, `scripts/quarterly_engine.py`, `quarterly-v23:scripts/collect_quarterly.py` | `main` 3갈래 바구니 **14종** + 온도계 **11종** / `quarterly-v23` 4갈래 바구니 **16종**(`PWR`·`MTZ` 추가) + 해부 대상(지시 4~6종, 시험판 `GEV`·`ETN`) + `tv_scan` 600종 기반 업종 비교군 | 분기당 바구니 14~16종, 해부 4~6종 | 분기 전망은 축·온도계만 정하고 관찰 편입은 현행 경로에 위임 |

---

## 1-2. 종목을 막는 모든 필터 (Blocking Filters)

| 필터 | 파일:줄 | 기준값 | 처음 정한 날 | 실제 작동 현황 |
|---|---|---|---|---|
| 업종 제외 | **코드에 없음** (참고: `scripts/update_ledger.py:391-420` `check_scope_consistency`) | 하드코딩된 제외 업종 없음 (`allowed_industries`는 시나리오 억지 연결만 경고) | `2026-12-07` (억지 라벨 차단) | 특정 업종을 통째로 막는 코드 필터는 없음 |
| 설비투자 비율 (`capex_ratio`) | **코드에 없음** (문서 흔적: `docs/02_schema.md:176` `light_capex`) | 코드상 비율 상한 미구현 (실제 5요소 코드는 `rev_yoy > 15%` 사용, `FCF > 0`만 간접 영향) | `2026-12-02` (v2.0 초안 문서 표기) | **코드가 막지 않음** — 단 `missed.py`가 참고 지표(`capex/rev`)로 함께 기록해 6주 뒤 평가 |
| 거래소 · 종목 유형 컷 | `scripts/tv_scan.py:40-42` | `type=stock`, `subtype=common`, `exchange in [NYSE, NASDAQ]` | `2026-12-04` | ADR/DR(TSM 등), ETF, OTC는 주간 600 풀에서 제외 (트랙 D만 `dr` 허용) |
| 시총 · 거래량 · 주가 · 상위 600 컷 | `scripts/tv_scan.py:43-51` | `mcap >= $3B`, `avg_vol_30d >= 500,000`, `close >= $10`, **시총 상위 600개(`range: [0, 600]`)** | `2026-12-04` (`2026-12-12` `tv_scan.py` 통합) | **가장 큰 물리적 사각지대**: 유동성 통과 1,109종 중 **516종**이 600위·거래량 컷 밖 |
| 데일리 고정 피어 컷 | `app/js/engine.js:393-425`, `data/facts.json` (`sectors[].peers`) | 5개 섹터 **20종** 고정 | `2026-12-02` (`2026-12-07` 개편) | 나머지 1,089종은 데일리 깔때기 진입 불가 |
| 트랙 D 예외 컷 | `scripts/collect.py:1346-1418` | `mcap >= $20B`, `Value.Traded >= $100M`, 거래대금 30위 이내, AND 이평(50/200)·실적 누락 필수 | `2026-12-07` | 이평·실적이 정상인 성숙 대형주(`META`·`AAPL` 등)는 통과 불가 |
| 주간 필수 지표 누락 컷 | `scripts/tv_scan.py:139` | `SMA200`, `Perf.1M`, `Perf.W` 중 1개라도 `null`이면 제외 | `2026-12-04` | 상장 1년 미만 종목 제외(대신 트랙 D가 대형주만 구제) |
| 버는 증거 수 (`ev_score`) | `scripts/tv_scan.py:142-151`, `414-420`, `app/js/engine.js:399-405` | 5요소 중 **`>= 3`개** (`rev_yoy>5%`, `opm>10%`, `fcf>0`, `eps_yoy>10%`, `rev_yoy>15%`) | `2026-12-02` (`2026-12-13` 단일 공식 통일) | `WMT`(2/5), `TSLA`(2/5) 등 고성장·고마진이 아닌 대형주 탈락 |
| 추세 조건 (트랙 A/B) | `scripts/tv_scan.py:149-151`, `app/js/engine.js:400-405` | 트랙 A(`close > SMA200`) OR 트랙 B(`close > SMA50` AND `rs_1m > 0`) | `2026-12-02` | `MSFT`, `GOOGL`, `NVDA`, `TSLA` 등 이평선 하회 종목 차단 |
| 주간 2축 순위 절단 | `scripts/tv_scan.py:169-175`, `scripts/collect_weekly.py:263` | `rank_score = (rank(eps_yoy) + rank(rs_1m)) / 2` 상위 **15종**만 채택 | `2026-12-04` | **대형주 최대 병목**: `META`(34위), `AVGO`(35위), `LLY`(87위), `AAPL`(159위) 탈락 |

---

## 1-3. 덮지 못하는 곳 (유동성 통과 전체 대조)

- **모집단:** NYSE/NASDAQ 보통주 중 시총 50억 달러 이상 & 거래대금 5천만 달러 이상 = **1,109종** (`116`개 업종)
- **구조적 입구 0개 종목** (주간 600 스캐너·데일리 피어·사용자 선·트랙 D·장부·보유·분기 어디에도 들어올 길이 없는 종목): **512종 (46.2%)**
  - 원인의 대부분은 `tv_scan.scan_rows()`의 **시총 상위 600개 절단(`range: [0, 600]`)**과 **30일 평균 거래량 50만 주 컷**이에요.
- **업종 전체가 100% 사각지대인 업종 (8개 업종, 17종):**
  - `Finance / Specialty Insurance`: 4종 전부 입구 0개
  - `Producer Manufacturing / Metal Fabrication`: 3종 전부 입구 0개
  - `Transportation / Marine Shipping`: 3종 전부 입구 0개
  - `Non-Energy Minerals / Forest Products`: 2종 전부 입구 0개
  - `Producer Manufacturing / Miscellaneous Manufacturing`: 2종 전부 입구 0개
  - `Consumer Services / Media Conglomerates`: 1종 전부 입구 0개
  - `Non-Energy Minerals / Aluminum`: 1종 전부 입구 0개
  - `Retail Trade / Department Stores`: 1종 전부 입구 0개

### 들어올 길이 0개인 종목이 많은 업종 (상위 25개 업종)

| 섹터 | 업종 | 입구 0개 종목 수 | 업종 전체(유동성 통과) | 사각 비율 |
|---|---|---:|---:|---:|
| Technology Services | Packaged Software | 39 | 83 | 47% |
| Finance | Real Estate Investment Trusts | 33 | 59 | 56% |
| Health Technology | Pharmaceuticals: Major | 21 | 41 | 51% |
| Electronic Technology | Aerospace & Defense | 18 | 31 | 58% |
| Health Technology | Medical Specialties | 16 | 39 | 41% |
| Health Technology | Biotechnology | 15 | 25 | 60% |
| Producer Manufacturing | Industrial Machinery | 15 | 32 | 47% |
| Finance | Regional Banks | 12 | 18 | 67% |
| Technology Services | Information Technology Services | 12 | 21 | 57% |
| Retail Trade | Specialty Stores | 11 | 20 | 55% |
| Commercial Services | Miscellaneous Commercial Services | 10 | 21 | 48% |
| Industrial Services | Engineering & Construction | 10 | 17 | 59% |
| Finance | Property/Casualty Insurance | 9 | 14 | 64% |
| Finance | Investment Managers | 9 | 24 | 38% |
| Electronic Technology | Semiconductors | 9 | 33 | 27% |
| Distribution Services | Wholesale Distributors | 8 | 12 | 67% |
| Consumer Non-Durables | Food: Specialty/Candy | 8 | 12 | 67% |
| Technology Services | Internet Software/Services | 8 | 18 | 44% |
| Non-Energy Minerals | Precious Metals | 8 | 17 | 47% |
| Electronic Technology | Electronic Equipment/Instruments | 8 | 12 | 67% |
| Finance | Major Banks | 7 | 22 | 32% |
| Producer Manufacturing | Building Products | 7 | 8 | 88% |
| Producer Manufacturing | Electrical Products | 7 | 14 | 50% |
| Finance | Investment Banks/Brokers | 7 | 20 | 35% |
| Utilities | Electric Utilities | 7 | 33 | 21% |

*(전체 116개 업종 중 101개 업종에서 입구 0개 종목이 1개 이상 발생했어요.)*

### 시총 상위 15 종목별 입구 · 차단 필터 대조표

> 이중 상장 주식(`GOOG` $3,260.7B, `BRK.A` $1,192.3B · 30일 평균 거래량 194주)은 같은 회사 중복을 피하기 위해 유동성이 큰 본주(`GOOGL`, `BRK.B`)로 합쳐 15개 회사를 보여줘요. (`capex/rev`는 현재 코드 필터가 아니라 참고 수치예요.)

| 순위 | 종목 | 시총($B) | 1M SPY 대비 | 버는증거 | capex/rev(참고) | 들어올 수 있는 길 | 막는 필터 (실제 값) |
|---:|---|---:|---:|---:|---:|---|---|
| 1 | **AAPL** | 4,921.3 | +4.06%p | 5/5 | 0.019 | 주간_스캐너600 | 데일리피어 밖(20종 고정) · 주간 순위 컷(159위/250 > 15위) |
| 2 | **MSFT** | 3,266.9 | -10.48%p | 5/5 | 0.392 | 주간_스캐너600 | 데일리피어 밖(20종 고정) · 추세 탈락(200일선 -1.9%, 50일선 -13.9%, RS1M -10.5%p) |
| 3 | **GOOGL** | 3,266.3 | -0.15%p | 5/5 | 0.339 | 주간_스캐너600 | 데일리피어 밖(20종 고정) · 추세 탈락(200일선 -19.8%, 50일선 -11.9%, RS1M -0.1%p) |
| 4 | **NVDA** | 3,060.7 | -19.02%p | 5/5 | 0.028 | 데일리_깔때기, 트랙C, 주간_스캐너600, 장부역할, 분기 | 추세 탈락(200일선 -36.3%, 50일선 -31.0%, RS1M -19.0%p) |
| 5 | **AMZN** | 2,729.1 | -0.55%p | 4/5 | 0.270 | 주간_스캐너600 | 데일리피어 밖(20종 고정) · 주간 순위 컷(132위/250 > 15위) |
| 6 | **SPCX** | 1,966.0 | +8.15%p | 0/5 | — | 트랙D, 주간_스캐너600, 장부역할 | 데일리피어 밖(20종 고정) · 자료 누락(SMA200 · 필터 탈락 제외) |
| 7 | **META** | 1,757.0 | +13.46%p | 5/5 | 0.432 | 주간_스캐너600 | 데일리피어 밖(20종 고정) · 주간 순위 컷(34위/250 > 15위) |
| 8 | **AVGO** | 1,674.6 | +7.41%p | 5/5 | 0.018 | 데일리_깔때기, 주간_스캐너600, 장부역할, 분기 | 주간 순위 컷(35위/250 > 15위) |
| 9 | **ANT** | 1,625.9 | +16.27%p | 0/5 | — | 트랙C, 트랙D, 장부역할 | 데일리피어 밖(20종 고정) · 자료 누락(30일 평균 거래량 없음 · 필터 탈락 제외) |
| 10 | **TSLA** | 1,380.2 | -2.50%p | 2/5 | 0.149 | 주간_스캐너600 | 데일리피어 밖(20종 고정) · 버는증거 미달(2/5 < 3) · 추세 탈락(200일선 -8.1%, 50일선 -8.6%, RS1M -2.5%p) |
| 11 | **LLY** | 1,293.4 | +4.13%p | 5/5 | 0.219 | 주간_스캐너600 | 데일리피어 밖(20종 고정) · 주간 순위 컷(87위/250 > 15위) |
| 12 | **BRK.B** | 1,191.0 | +4.36%p | 4/5 | 0.057 | 주간_스캐너600 | 데일리피어 밖(20종 고정) · 주간 순위 컷(182위/250 > 15위) |
| 13 | **WMT** | 983.2 | +7.05%p | 2/5 | 0.041 | 주간_스캐너600 | 데일리피어 밖(20종 고정) · 버는증거 미달(2/5 < 3) |
| 14 | **MU** | 969.3 | +4.56%p | 5/5 | 0.231 | 데일리_깔때기, 트랙C, 주간_스캐너600, 장부역할, 분기 | 추세 탈락(200일선 -4.5%, 50일선 -7.6%, RS1M +4.6%p) |
| 15 | **JPM** | 804.4 | -4.48%p | 4/5 | 0.000 | 주간_스캐너600 | 데일리피어 밖(20종 고정) · 추세 탈락(200일선 -7.0%, 50일선 -8.2%, RS1M -4.5%p) |

**핵심 관찰:**
- 시총 상위 15 중 **현재 우리 목록(장부·사용자선·트랙D·분기)에 들어 있는 종목은 5종(`NVDA`·`SPCX`·`AVGO`·`ANT`·`MU`)뿐**이에요.
- 최근 1개월 SPY 대비 **+13.46%p** 급등한 **`META`**는 버는 증거 `5/5`·추세 통과인데도, 데일리 20종 피어 밖이고 주간 2축 순위 **34위/250**(상위 15위 컷)에서 탈락해 후보에 못 들어왔어요. (`capex/rev = 0.432`로 참고 기록)
- **`WMT`**(+7.05%p)는 버는 증거 `2/5 < 3`에 막혔고, **`AAPL`**(+4.06%p)·**`LLY`**(+4.13%p)·**`BRK.B`**(+4.36%p)는 모두 주간 상위 15위 컷에서 탈락했어요.
- **`ANT`**(+16.27%p)·**`SPCX`**(+8.15%p)는 신규 상장으로 30일 평균 거래량·200일선 값이 비어 있어 주간 600 스캐너에서는 **자료 누락(필터 탈락에서 제외)**으로 기록되며, **트랙 D** 덕분에 포착됐어요.
