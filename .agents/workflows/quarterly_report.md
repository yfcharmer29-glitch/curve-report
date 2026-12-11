---
description: Curve Report v2.2 분기 전망(Quarterly Outlook · 3~12개월 최상위 전략 보고서)을 수집·심층조사 → 5회 완전 분리 Opus 세션(2a 판정·2b 레드팀·2c 확정·3a 집필1·3b 집필2) + Python 병합 → Q1~Q6 하드 블록 검사 → 독립 감사 → 잠금·장부 반영 순서로 생성한다.
---

# 분기 전망(Quarterly Outlook) 실행 워크플로 (v2.2)

> **절대 원칙:**
> - 분기 전망은 데일리·주간의 **북극성**이되 신념이 아니라 **채점받는 가설**이다.
> - **역할 분리:** 분기 전망은 축과 온도계만 정한다(`ACTIONABLE` 필드 금지). 관찰 편입은 현행 선별 경로(`tv_scan.py`·`collect_weekly.py`·`engine.js`)가 정하고, 매수 자리·손절선은 사용자가 정한다.
> - **세션 완전 분리:** `2a 판정` → `2b 레드팀` → `2c 확정` → `3a 집필1(01~03막)` → `3b 집필2(04~05막)` 각각 별도 OS 프로세스(`claude.cmd --model opus --max-turns 1 --output-format text`, `--bare` 금지, `ANTHROPIC_API_KEY` 제거)로 실행하며 앞 세션의 글·추론을 뒤 세션에 넘기지 않는다.
> - **폴백 없음:** Opus 호출 실패 시 Sonnet이나 Neon으로 대체하지 말고 즉시 멈춘 뒤 보고한다.
> - **작업대 보호:** 실행 전후 `data/lines.json` SHA-256 해시가 완전히 같아야 한다(Q6). 감시선은 `06막` 제안 목록에만 적고 `lines.json`에 절대 쓰지 않는다.

---

## 1단계. 분기 수집 (`scripts/collect_quarterly.py`) & 심층 조사 (`data/quarterly_news.md`)

1. 실행 전 `data/lines.json` SHA-256 해시를 기록하고 분기 데이터를 수집한다:
   ```powershell
   python scripts/collect_quarterly.py --quarter <YYYY-Qn>
   ```
   - `scripts/tv_scan.py`의 `scan_rows` + `aggregate_quarterly`를 재사용해 업종별 `1M`·`3M`·`6M`·`1Y` 수익률과 `SPY` 대비 초과수익을 계산한다.
   - 섹터 ETF(`XLK..XLC`, `IWM`, `RSP`, `SMH`, `IGV`, `HYG/IEF`)는 **상대수익 표 최상위층**에만 사용한다(축의 근거·종목 발굴 금지).
   - `macro_regime_snapshot`의 모든 항목에 `as_of_date`와 `is_stale`을 붙이고 주식 종가 날짜(`equity_asof`)와 FRED 날짜(`fred_asof`)를 분리 기록한다.
   - `NQ=F`·`ES=F`는 참고용 `futures_snapshot`에만 둔다(본문 수치 금지).
2. 심층 조사 결과를 `data/quarterly_news.md`에 정리한다:
   - **1차 자료 원문 20개 이상:** 실적 발표, 가이던스, 10-Q/10-K, 연준 발표, 정부 통계, 신용 자료
   - **기관 분기 전망 6~10건**
   - **반론:** 플레이북마다 3건 이상(특히 `BASE`의 `core_tags`를 정면 반박하는 자료 필수)
   - 모든 항목에 출처 등급(`1차` / `기관` / `언론`)과 날짜를 적고, 못 찾은 것은 `"찾지 못함(검색어: …)"`으로 남긴다.

---

## 2~3단계. 5회 독립 Opus 세션 판정·레드팀·집필 + Python 병합 (`scripts/run_opus_writer.py --mode quarterly`)

```powershell
python scripts/run_opus_writer.py --mode quarterly --quarter <YYYY-Qn>
```

| 단계 | 프로세스 | 입력 | 차단(받지 않는 것) | 산출물 |
|---|---|---|---|---|
| **2a 판정** | Opus A | `quarterly_facts.json`, `quarterly_news.md` | — | `data/quarterly_judge.json` (초안) |
| **2b 레드팀** | Opus B (새 프로세스) | `quarterly_facts.json`, `quarterly_news.md`, `BASE` 전제 목록 JSON | A의 글·추론 | `data/quarterly_redteam.json` |
| **2c 확정** | Opus A (새 프로세스) | `quarterly_judge.json` + `quarterly_redteam.json` | — | `data/quarterly_judge.json` (확정; BASE 확률이 레드팀 추정보다 `15%p` 초과 높으면 사유 필수) |
| **3a 집필 1** | Opus (새 프로세스) | 확정 `judge`, `facts`, `news` | `redteam` 원문 | `01~03막` |
| **3b 집필 2** | Opus (새 프로세스) | `redteam`, 확정 `judge`의 `PIVOT`·`STRESS`·킬 조건, `facts`, `news` | `01~03막` 본문 | `04~05막` |
| **병합** | Python | 위 결과 전부 | — | `00막`·`06막` 표 생성, `citations[]` 정리 → `data/quarterly/<YYYY-Qn>.json` |

---

## 4단계. Python 하드 블록 검사 (`scripts/check_quarterly.py`)

```powershell
python scripts/check_quarterly.py --quarter <YYYY-Qn>
```

- `Q1 구조` · `Q2 날짜` · `Q3 상대수익(기간 확장)` · `Q4 금지 표현(밸류/매매지시, news_quote 예외)` · `Q5 전제 분리(core_tags)` · `Q6 작업대 보호(lines.json 해시)`를 검사하고 `data/checks_quarterly.json`에 기록한다.
- 불합격(종료 코드 `1`)이면 글쓴이에게 돌려 최대 `2회` 수정 후 재검사한다. 그래도 불합격이면 발행하지 않고 즉시 멈춘다.

---

## 5단계. 독립 감사관 (`.agents/agents/4_auditor.md` 분기 모드)

- 판정·집필과 완전히 다른 **새 세션**에서 실행한다.
- 읽는 파일: `data/quarterly/<YYYY-Qn>.json`, `data/quarterly_facts.json`, `data/quarterly_news.md`, `data/checks_quarterly.json`.
- 앞·뒤 막 모순, 레드팀 허수아비 여부, `"시장이 맞다면"` 실질성, 의미상 전제 중복을 검수한다.
- `checks_quarterly.json`이 불합격이면 `audit.passed`는 반드시 `false`다.

---

## 6단계. 초안 반영(2단계) / 잠금·연동 개시(3단계 승인 후)

- **초안 반영 (연동 꺼짐):**
  ```powershell
  python scripts/update_ledger.py --mode quarterly --quarter <YYYY-Qn>
  ```
  - `checks_quarterly.json` 문지기(`passed: true` + SHA-256 일치)를 통과해야만 실행된다.
  - `active_playbook.json`의 `enabled: false`를 유지한 채 `[분기 전망]` 탭 번들(`sample_bundle.js`)만 갱신한다.
- **승인 후 잠금 및 연동 켜기 (3단계 · 사용자 명시 승인 필수):**
  ```powershell
  python scripts/update_ledger.py --mode quarterly --quarter <YYYY-Qn> --lock --enable-link
  ```
  - `activation_trigger`·`kill_switch`·`milestones` 정규화 JSON의 `lock_sha256`을 기록·잠금하고, 기계 조건을 장부에 등록하며 데일리·주간 연동과 상단 배지를 켠다.
  - 잠금 이후 조건이 단 한 글자라도 변조되면 `update_ledger.py`는 아무 파일도 쓰지 않고 즉시 중단한다.
