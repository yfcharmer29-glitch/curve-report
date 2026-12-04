---
description: Curve Report v2.2 주간 리포트를 5단계(중복방지·수집 → 기관 원문 딥리서치·반론 사냥 → 주간 판정 → 3막 story_blocks 집필 → 감사·장부 갱신·배포)로 생성한다.
---

# 주간 리포트 실행 워크플로 (v2.2 · 매주 일요일 아침)

> **절대 원칙:**
> - 직전 금요일 미국장 종가(`asof`) 기준 발행. 이미 발행된 주차면 검색·집필 없이 즉시 종료한다.
> - **완전 고정:** 맨 앞 16대 매크로 추세 보드(주간 변화 강조) + 탑다운 논리 전개 방식뿐이다. 과거 고정 병목 지도(`cards.json`)는 사용하지 않는다.
> - **임의 수정 금지:** 주간 실행 중 헌법·코드·개인 포트폴리오(`data/portfolio.json`)·사용자 차트 선(`data/lines.json`)은 절대 수정하지 않는다. 개선 아이디어는 리포트 말미 `proposals[]`('제안')에만 적는다.

---

## 1단계. 사전 체크 & 주간 데이터 집계 (`cr-collector`)
1. 먼저 중복 발행을 막기 위해 아래 명령을 실행한다:
   ```powershell
   python scripts/collect_weekly.py --asof-only
   ```
   - 출력이 `"already": true`이면 **이미 발행된 주차이므로 즉시 종료**한다.
2. 미발행(`"already": false`)이면 주간 집계를 실행한다:
   ```powershell
   python scripts/collect_weekly.py
   ```
   - `data/weekly/facts_<asof>.json` 생성 확인:
     - ① 16대 매크로 아틀라스 주간판 (1주 변화 + 1개월 변화 + 3개월 추세 + `DFII10`/`HYG/IEF`/`MOVE`/`구리/금`)
     - ② 주간 지수·선물 흐름 (`NQ=F`, `ES=F`, `^GSPC`, `^NDX`, `^RUT`, `SMH`, `IGV`)
     - ③ 한 주간 활성 시나리오·주장 채점 결산 + 사용자 차트 박스(`lines.json`) 5거래일 휩쏘/돌파/이탈 이력
     - ④ TradingView 스캐너 API 기반 1주/1개월 업종 자금 이동 지도 + 2단 깔때기 다음 주 후보 종목군

## 2단계. 주간 딥리서치 & 의도적 반론 사냥 (`data/weekly/news_<asof>.md`)
1. 이번 주 시장 핵심 변수, 연준·거시 일정, 정치·정책 이해관계, 자금 유입 업종·종목을 폭넓게 조사한다.
2. **Tier 1 1차 출처와 무료 기관 주간 리포트 원문 5~8건**을 반드시 직접 확인해 출처·날짜·핵심 수치를 `data/weekly/news_<asof>.md`에 정리한다:
   - 예: BlackRock Weekly Commentary, Charles Schwab Market Perspective, FactSet Earnings Insight, 연준(Fed) 연설문·FOMC 의사록, Reuters·Bloomberg·WSJ·정부 공식 통계.
3. **의도적 반론 사냥(필수):** 현재 활성 시나리오(`MAIN` / `SUB`)에 정면으로 반하는 비관·반대 리포트와 역행 지표를 일부러 수집해 별도 섹션에 기록한다.

## 3단계. 주간 판정 (`2_judge.md` 주간 모드 · Gemini 4 Neon)
- 입력: `data/weekly/facts_<asof>.json`, `data/weekly/news_<asof>.md`, `data/ledger.json`.
- 출력: `data/weekly/judge_<asof>.json`.
1. 지난 5거래일 데일리 채점과 16대 매크로 1주 변화를 종합해 활성 시나리오별 **주간 최종 스트레스 테스트** 수행:
   - 반박 가능한 반대 자료는 구체적 수치·1차 출처로 논리적 반박(`rebuttal` + `break_trigger`).
   - 반박 불가능한 **'내러티브 훼손'** 또는 사용자 박스 `INVALIDATED` 확정 시 변명 없이 즉시 철회(아카이브 이동) 및 다음 주 새 시나리오 교체.
2. TradingView 스캐너에서 포착된 강한 자금 흐름이 있으면 `SUB` 시나리오 후보로 검토하되, **방향 배타 금지(동일 축 롱/숏 충돌 및 매크로 전제 충돌 절대 차단)** 엄수.
3. 다음 주 채점할 **주간 핵심 예측 2~3개**(명확한 가격·지표 기준선, 만기 7~45일, 확률 50~95%) 확정.

## 4단계. 풀 컨텍스트 패키징 & 내 클로드 Pro Opus 원샷 집필 (`3_writer.md` 주간 모드)
1. 풀 컨텍스트 패키지 생성:
   ```powershell
   python scripts/build_writer_brief.py --mode weekly --asof <asof>
   ```
   - `data/weekly/writer_context_<asof>.json` 생성 (장기 차트 좌표만 제외, 16대 매크로 주간 요약·10일 OHLCV 캔들·TradingView 스캐너 자금 지도·`news_<asof>.md` 원문·`judge_<asof>.json`·`ledger.json`·`lines.json`·직전 주간판 전문 포함).
2. 내 클로드 Pro Opus 원샷 집필 실행:
   ```powershell
   python scripts/run_opus_writer.py --mode weekly --asof <asof>
   ```
   - 출력: `data/weekly/<asof>.json` (`writer_model: "opus" | "sonnet"` 자동 기록 + 스파크라인용 `macro_atlas` 자동 결합).
   - **3단 자동 폴백:** `opus` 실패 시 `sonnet` 자동 재시도, 둘 다 실패(종료 코드 `2`) 시 안티그래비티 **네온(`Gemini 4 Neon`)**이 `writer_context_<asof>.json`을 읽어 즉시 `writer_model: "neon"`으로 대신 집필한다.
   - 데일리와 동일한 `story_blocks` 인라인 소환 엔진으로 **단일 흐름의 3막 주간 리포트** 작성:
     - **도입 (`thesis`):** 이번 주 판의 결론 3줄 + 주간 핵심 채점 요약 (철회 시 `narrative_pivot` 배너 포함)
     - **상단 고정:** 16대 매크로 아틀라스 (1주 변화 강조 모드)
     - **01장 · 한 주 결산과 논리 채점:** `MAIN`/`SUB` 시나리오 성적표, 매일 낸 주장 채점 결과, 내 차트 박스(`lines.json`)의 휩쏘 방어·돌파·훼손 복기.
     - **02장 · 한 주간 자금 이동과 반론 검증:** `NQ=F`·`ES=F` 주간 국면 차트(`chart_grid`) + 1주/1개월 업종 자금 지도 표(`data_table`) + 무료 기관 리포트 인용(`news_quote`) + 우리 논리에 반하는 반대 자료와 논리적 반박(`callout: rebuttal`) 또는 내러티브 훼손 전환 선언.
     - **03장 · 다음 주 전략 지도 (어디를 볼까):** 다음 주 유지·신설 `MAIN`/`SUB` 시나리오, 다음 주 핵심 경제지표·실적 일정표(`data_table`), 스캐너+뉴스+시각자료로 검증한 다음 주 주목 업종·종목(각 종목별 `chart_single` + `stock_metrics` + 작업대에 미리 박스 쳐둘 핵심 가격 구간 제안), 다음 주 채점용 주간 예측(`weekly_predictions`), 말미 운영 개선 아이디어(`proposals[]`).

## 5단계. 독립 감사(`4_auditor.md`) · 주간 장부 갱신 · 자동 배포
1. 감사관이 수치 충돌·금지어(매수/매도 지시)·PER 평가·억지 반박(확증 편향)·방향 배타 위반·차트 박스 휩쏘 정합성을 교차 검수한다. (불합격 시 최대 2회 수정)
2. 감사 통과 직후 주간 장부·주차 목록·웹 번들을 자동 갱신한다:
   ```powershell
   python scripts/update_ledger.py --mode weekly --asof <asof>
   ```
   - `data/weekly/<asof>.json`, `data/weekly/dates.json`, `data/ledger.json`, `data/ledger_archive.json`, `app/data/sample_bundle.js`만 갱신 확인 (`data/portfolio.json`, `data/lines.json` 미변경 검증).
3. 모바일(390px)·PC 화면 넘침 및 JS 오류 0건 확인 후 GitHub Pages에 `git push`로 배포한다.
