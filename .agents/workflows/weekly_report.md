---
description: Curve Report v2.2 주간 리포트를 5단계(중복방지·수집 → 기관 원문 딥리서치·반론 사냥 → 주간 판정 → 3막 story_blocks 집필 → 감사·장부 갱신·배포)로 생성한다.
---

# 주간 리포트 실행 워크플로 (v2.3 · 매주 일요일 09:40 KST)

> **절대 원칙:**
> - 직전 금요일 미국장 종가(`asof`) 기준, 매주 일요일 09:40(KST) 발행. 이미 발행된 주차면 검색·집필 없이 즉시 종료한다.
> - **완전 고정:** 맨 앞 16대 매크로 추세 보드(주간 변화 TOP 3 + 1주 변화 강조) + 탑다운 논리 전개 방식뿐이다. 과거 고정 병목 지도(`cards.json`)는 사용하지 않는다.
> - **차트 전체 폭 통일:** `chart_grid`(2~3분할 차트) 사용을 전면 금지한다. 선물(`NQ=F`, `ES=F`)이나 비교 대상 종목도 모두 전체 폭 `chart_single` 블록으로 순차 소환한다.
> - **임의 수정 금지:** 주간 실행 중 헌법·코드·개인 포트폴리오(`data/portfolio.json`)·사용자 차트 선(`data/lines.json`)은 절대 수정하지 않는다. 개선 아이디어는 리포트 말미 `proposals[]`('제안')에만 적는다.

---

## 1단계. 사전 체크 & 주간 데이터 집계 (`cr-collector`)
0. 먼저 `python scripts/sync_pull.py`로 동기화 저장소의 최신 차트 선·포트폴리오를 받아 온다(위 '임의 수정 금지'의 예외 — 사용자가 작업대에서 직접 바꾼 내용을 그대로 옮기는 것). 종료 코드 4·2면 어제 데이터로 계속하되 사용자에게 알린다.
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
     - ③ 한 주간 활성 시나리오·주장 채점 결산 + 사용자 차트 박스(`lines.json`) 5거래일 휩쏘/돌파/이탈 이력 + **미채점 주간 예측(`weekly_predictions`) 자동 채점 결과**
     - ④ TradingView 스캐너 API 기반 1주/1개월 업종 자금 이동 지도 + 2단 깔때기 다음 주 후보 종목군(상위 15종목)
     - ⑤ **신규 스캐너 후보(상위 15) + 활성 시나리오 + 감시 종목의 최근 1년 일봉 OHLCV(`bars`) 및 실적·52주·200일선·마진·FCF(`fundamentals`) 자동 수집**
     - ⑥ **사각지대 장부 4주 초안(`blindspot_weekly`: 상위 10 + 시총 상위 15 중 3 + 접힘용 `top15_4w`) 자동 집계** (첫 주간판은 그날 스캐너 1개월 수익 기준, 과거 역산 없음)

## 2단계. 주간 딥리서치 & 의도적 반론 사냥 (`data/weekly/news_<asof>.md`)
1. 이번 주 시장 핵심 변수, 연준·거시 일정, 정치·정책 이해관계, 자금 유입 업종·종목을 폭넓게 조사한다.
2. **Tier 1 1차 출처와 무료 기관 주간 리포트 원문 5~8건**을 반드시 직접 확인해 출처·날짜·핵심 수치를 `data/weekly/news_<asof>.md`에 정리한다:
   - 예: BlackRock Weekly Commentary, Charles Schwab Market Perspective, FactSet Earnings Insight, 연준(Fed) 연설문·FOMC 의사록, Reuters·Bloomberg·WSJ·정부 공식 통계.
3. **의도적 반론 사냥(필수):** 현재 활성 시나리오(`MAIN` / `SUB`)에 정면으로 반하는 비관·반대 리포트와 역행 지표를 일부러 수집해 별도 섹션에 기록한다.
4. **사각지대 놓친 승자 조사 (주간 검색 예산 +10~20회):** `facts_<asof>.json`의 `blindspot_weekly.rows` 중 우리 목록에 없던 종목마다 '왜 올랐나'를 1~2회 검색해 1차·언론 출처와 함께 `news_<asof>.md`에 기록한다.

## 3단계. 주간 판정 (`2_judge.md` 주간 모드 · Gemini 4 Neon)
- 입력: `data/weekly/facts_<asof>.json`, `data/weekly/news_<asof>.md`, `data/ledger.json`.
- 출력: `data/weekly/judge_<asof>.json`.
1. 지난 5거래일 데일리 채점과 16대 매크로 1주 변화를 종합해 활성 시나리오별 **주간 최종 스트레스 테스트** 수행:
   - 반박 가능한 반대 자료는 구체적 수치·1차 출처로 논리적 반박(`rebuttal` + `break_trigger`).
   - 반박 불가능한 **'내러티브 훼손'** 또는 사용자 박스 `INVALIDATED` 확정 시 변명 없이 즉시 철회(아카이브 이동) 및 다음 주 새 시나리오 교체.
2. TradingView 스캐너에서 포착된 강한 자금 흐름이 있으면 `SUB` 시나리오 후보로 검토하되, **방향 배타 금지(동일 축 롱/숏 충돌 및 매크로 전제 충돌 절대 차단)** 엄수.
3. **단기 수급 재료 분류(2026-12-14 · 관찰 기간 기록용 · 본문 밖):** `facts_<asof>.json`의 `flow_log_week`(그 주 단기 수급 상승·하락 상위) 행마다 1차 출처로 재료 있음/없음 · 지속형/일시적 · 오래 남는 짐을 나눠 `flow_material[]`에 넣는다(검색 10~20번 추가). `update_ledger --mode weekly`가 `data/flow_log.json` 그 행에 붙인다.
4. 다음 주 채점할 **주간 핵심 예측 2~3개**(구조화 `check` 필드 + 명확한 `target_symbol`·가격/지표 기준선·`deadline` 7~45일·확률 50~95%) 확정. 동일 종목·동일 만기 중복 금지, 방향을 뒤집으면 기존 예측 `조기 오답` 처리.

## 4단계. 풀 컨텍스트 패키징 & 내 클로드 Pro Opus 원샷 집필 (`3_writer.md` 주간 모드)
1. 풀 컨텍스트 패키지 생성:
   ```powershell
   python scripts/build_writer_brief.py --mode weekly --asof <asof>
   ```
   - `data/weekly/writer_context_<asof>.json` 생성 (장기 차트 좌표만 제외, 16대 매크로 주간 요약·10일 OHLCV 캔들·TradingView 스캐너 자금 지도·**지난주 주간 예측 자동 채점 결과(`graded_weekly_predictions`) 및 누적 적중률**·`news_<asof>.md` 원문·`judge_<asof>.json`·`ledger.json`·`lines.json`·직전 주간판 전문 포함).
2. 내 클로드 Pro Opus 원샷 집필 실행:
   ```powershell
   python scripts/run_opus_writer.py --mode weekly --asof <asof>
   ```
   - 출력: `data/weekly/<asof>.json` (`writer_model: "opus" | "sonnet"` 자동 기록 + 스파크라인용 `macro_atlas` 자동 결합, `chart_grid` 사용 시 자동 반려).
   - **3단 자동 폴백:** `opus` 실패 시 `sonnet` 자동 재시도, 둘 다 실패(종료 코드 `2`) 시 안티그래비티 **네온(`Gemini 4 Neon`)**이 `writer_context_<asof>.json`을 읽어 즉시 `writer_model: "neon"`으로 대신 집필한다.
   - 데일리와 동일한 `story_blocks` 인라인 소환 엔진으로 **단일 흐름의 3막 주간 리포트** 작성 (모든 차트는 전체 폭 `chart_single` 단독 사용, `chart_grid` 전면 금지):
     - **도입 (`thesis`):** 이번 주 판의 결론 1문장(40자 이내) + 3줄 핵심 불릿 + 주간 핵심 채점 요약 (철회 시 `narrative_pivot` 배너 포함)
     - **상단 고정:** 16대 매크로 아틀라스 (주간 변동 TOP 3 요약 스트립 + 1주 변화 강조 모드) + 진행 중인 시나리오 카드판
     - **01장 첫머리 · 지난 넘김 자기 채점(2026-12-14):** `writer_context.handoff_review`(Python 표)를 나열하지 않고 틀린 이유의 해석으로 시작한다. 결정 대기 종목은 다시 올리거나 `dropped`에 이유를 적는다. 깨짐선을 낮춘 다시 올림은 따로 센다.
     - **01장 · 한 주 결산과 논리 채점:** `MAIN`/`SUB` 시나리오 성적표, 지난주 주간 예측 자동 채점 성적표(`graded_weekly_predictions`) 및 매일 주장 채점 결과, 내 차트 박스(`lines.json`)의 휩쏘 방어·돌파·훼손 복기.
     - **02장 · 한 주간 자금 이동과 반론 검증:** 초반에 `NQ=F`·`ES=F`를 각각 전체 폭 `chart_single`(사용자 `lines.json` 자동 오버레이)로 순차 배치하고, 단순 일일 등락이 아니라 **월~금 5거래일 동안의 흔들림(휩쏘)과 금요일 종가 기준 주간 국면 귀결**을 명확히 서술 + 1주/1개월 업종 자금 지도 표(`data_table`) + 무료 기관 리포트 인용(`news_quote`) + 우리 논리에 반하는 반대 자료와 논리적 반박(`callout: rebuttal`) 또는 내러티브 훼손 전환 선언.
     - **03장 · 다음 주 전략 지도 (어디를 볼까):** 다음 주 유지·신설 `MAIN`/`SUB` 시나리오, 다음 주 핵심 경제지표·실적 일정표(`data_table`), 스캐너 2단 깔때기+뉴스+시각자료로 검증한 다음 주 주목 업종·종목(각 종목별 전체 폭 `chart_single` + `stock_metrics` + **다음 주 `[차트 작업대]`에 미리 그려둘 핵심 가격 구간: 지지·방어 박스 / 돌파 확인선 / 논리 철회선을 구체적 숫자와 함께 표 또는 요약 줄로 필수 제시**), 다음 주 자동 채점용 구조화 주간 예측(`weekly_predictions`), **주간 → 데일리 넘김(`weekly_handoff` 고정 형식 · 3_writer.md · `docs/02_schema.md` 9-1)**, 말미 운영 개선 아이디어(`proposals[]`).

## 5단계. 독립 감사(`4_auditor.md`) · 주간 분기 재채점 · 주간 장부 갱신 · 자동 배포
1. 감사관이 수치 충돌·금지어(매수/매도 지시)·PER 평가·`chart_grid` 금지·억지 반박(확증 편향)·방향 배타 위반·차트 박스 휩쏘 정합성·신규 종목 작도 기준선 제시 여부·**사각지대 표(`missed_table`) 핑계 남용 여부**를 교차 검수한다. (집필 직후 `python scripts/check_report.py --weekly data/weekly/<asof>.json --weekly-facts data/weekly/facts_<asof>.json`으로 사각지대 표 경고 및 독립 판단·분기 연동 검사를 먼저 돌린다. 불합격 시 최대 2회 수정)
2. **별도 단계 · 분기 시나리오 확률 재채점 (분기 연동 활성 시):** 한 주를 독립 정리한 뒤 별도 단계(`data/weekly/quarterly_review_<asof>.json`)에서 네 갈래 확률을 재채점한다(한 주 ±10%p 상한, 킬·승격 발동 주 예외 · 만기 도래 EVENT 1차 출처 URL 채점 · 합리화 경보 시 확률 하향 또는 4주 이내 채점 가능 주장 등록 필수).
3. 감사 통과 직후 주간 장부·자동 예측 채점·주차 목록·웹 번들을 자동 갱신한다:
   ```powershell
   python scripts/update_ledger.py --mode weekly --asof <asof>
   ```
   - `ledger.json` 미채점 `weekly_predictions` 자동 채점 및 누적 적중률 갱신.
   - `weekly_handoff`를 검사기 규칙대로 정리(근거 없는 항목·온도계·지표·5개 넘는 후보 처리)해 `data/weekly_handoff.json`에 적용한다(새 판이 지금 후보를 통째로 교체 · 블록이 없으면 예측만 있는 넘김 자동). `check_report.py --weekly`의 WEEKLY HANDOFF 경고를 먼저 본다.
   - 판정관 `flow_material`을 `data/flow_log.json` 행에 붙인다(본문 밖).
   - `data/weekly/<asof>.json`의 `story_blocks`에서 소환된 모든 종목 + 스캐너 통과 후보의 `BARS`·`fundamentals`를 `app/data/sample_bundle.js`에 자동 병합(누락 티커 발견 시 저장 직전 자동 1회 보충 수집 → 빈 차트·빈 체력 바 0건 보장).
   - `data/weekly/<asof>.json`, `data/weekly/dates.json`, `data/ledger.json`, `data/ledger_archive.json`, `app/data/sample_bundle.js`만 갱신 확인 (`data/portfolio.json`, `data/lines.json` 미변경 검증).
3. 모바일(390px)·PC 화면 넘침 및 JS 오류·빈 차트 0건 확인 후 GitHub Pages에 `git push`로 배포한다.
   - **화면 검사(필수 · 2026-12-15):** `git add` 전에 `python scripts/check_page.py`를 돌린다(헤드리스 · PC 1280·폰 390 · 다섯 탭 · 결과 `data/checks_page.json`). 종료 코드 0일 때만 commit·push한다. **1(페이지 오류)·3(검사 못 함)이면 push하지 않고** 출력 원문을 그날 기록에 남긴 뒤 사용자에게 알린다. 경고가 아니라 멈춤이다.
