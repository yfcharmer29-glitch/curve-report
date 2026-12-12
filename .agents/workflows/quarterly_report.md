---
description: Curve Report v2.3 분기 전망(Quarterly Outlook · 한 시나리오 + 기업 해부 저널 + 네 분기 복기)을 수집·심층조사 → 8~9회 분리 Opus 세션(--v23-pipeline --resume) + Python 병합 → Q1~Q14 하드 블록 검사 → 독립 감사 → 잠금·장부 반영 순서로 생성한다.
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

## 2~3단계. 8~9회 분리 Opus 세션 (`--v23-pipeline --resume`) + Python 병합

```powershell
python scripts/run_opus_writer.py --mode quarterly --quarter <YYYY-Qn> --v23-pipeline --resume
```

- 각 단계 결과는 `data/quarterly_v23_state/<YYYY-Qn>/<step>.json`(비공개 `.gitignore`)에 자동 저장되며, 중간 실패 시 `--resume`으로 완료 단계는 건너뛰고 실패 지점부터 이어서 실행한다.

| 단계 | 프로세스 | 입력 | 차단(받지 않는 것) | 산출물 |
|---|---|---|---|---|
| **1b 복기** | Opus R (새 프로세스) | `quarterly_review_4q.md`, snapshot, 장부·보관본 | 판정·베팅(아직 없음) | 00막 분기 카드 4장, `review_4q.json` |
| **2a 판정** | Opus A | facts, news, dossier, 복기 | — | 4갈래 초안(BASE·PIVOT·SLOWDOWN·STRESS), 해부 후보 4~6 → 2~3, 대응표 |
| **2b 레드팀** | Opus B (새 프로세스) | facts, news, dossier, 복기, ACTIVE 전제, 해부 주장 한 줄 | A의 글·추론 | ACTIVE 반론 3+, 해부별 약세 논리(1차), 대체 갈래, 사전 부검, 확률 추정 |
| **2c 확정** | Opus A | `2a` + `2b` (+ 개정 시 v1 잠금 조건) | — | 최종 확률, SLOWDOWN 조건 제안, 확정 해부 대상, 08막 달력·대응표 |
| **3a 집필 1** | Opus (새 프로세스) | 확정 `2c`, facts, news, 복기 | `2b` 원문 | 00막 연결 + 01~03막 |
| **3b 해부** | Opus (회사마다 새 프로세스) | `<TICKER>.md` dossier, `2c` 주장, `2b` 약세 논리, 복기 | 다른 막 본문 | 해부 한 편(6-3 9칸) |
| **3c 집필 3** | Opus (새 프로세스) | `2b`, 확정 `2c`의 대체 갈래·조건, facts, news, 복기 | 01~05막 본문 | 06·07막 |
| **병합** | Python | 위 결과 전부 | — | `earnings_track` BMO/AMC 반응, `rule_line`, 08막, `visual_snapshot`, `citations` |

---

## 4단계. Python 하드 블록 검사 (`scripts/check_quarterly.py`)

```powershell
python scripts/check_quarterly.py --quarter <YYYY-Qn>
```

- `Q1~Q14` 하드 블록 검사 + `C4` 분기 문체 경고(`헤지 겹침` 포함)를 실행해 `data/checks_quarterly.json`에 기록한다.
- 불합격(종료 코드 `1`)이면 최대 `2회` 수정 후 재검사한다. 그래도 불합격이면 발행하지 않고 즉시 멈춘다.

---

## 7단계. 발행 주기 (12장 · 점도표 FOMC 주 토요일 초안)

- **점도표가 나오는 FOMC가 끝난 주의 토요일**에 초안을 만들고, 사용자가 주말에 읽고 `"잠금 진행"`으로 잠근다.
- 사용자 시험 주간이면 한 주 미룰 수 있으며, 예약 실행 여부는 사용자가 정하기 전까지 수동 지시로 돌린다.

| 호 | 초안 날짜(토) |
|---|---|
| 3월호 | 2027-03-20 |
| 6월호 | 2027-06-12 |
| 9월호 | 2027-09-18 |
| 11월호 | 2027-11-20 또는 11-27 (FOMC 11/16~17과 엔비디아 실적이 모두 끝난 뒤) |

---

## 8단계. 15장 기준값 및 2단계 실행 상한 (사용자 12/12 확정)

| 항목 | 확정·임시값 | 비고 |
|---|---|---|
| Q13 `'시장이 믿었던 것'` 출처 날짜 창 | **분기 시작일 −30일 ~ +21일** | **사용자 12/12 승인** (뒤쪽 `+21일` 유지) |
| 해부 후보 수 | 4~6개 검토 → 2~3편 확정 | 2단계 적용 |
| 2단계 전체 검색 수 상한 | 계획의 **1.5배 초과 시 즉시 멈추고 보고** | 계획 = 복기 분기당 6~10 + 해부 후보당 20~30 + 기존 분기 조사 |
| Opus 동일 세션 재시도 상한 | **3회 초과 시 즉시 멈추고 보고** (`V23CheckpointStore` 자동 강제) | 폴백(Sonnet/Neon) 절대 금지 |
| 완료 시 필수 보고 | **세션별 Opus 호출 수와 검색 수 표** | 2단계 완료 보고에 포함 |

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
