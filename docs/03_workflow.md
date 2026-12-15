# 03. 작업 흐름(워크플로) 정의

> 워크플로(Workflow) = **리포트가 만들어지는 조립 라인 순서**예요.

## 전체 흐름

```mermaid
flowchart LR
    U["사용자<br/>차트 선·포트폴리오"] --> L["lines.json<br/>portfolio.json"]
    L --> H["① 수집·계산관<br/>Gemini 4 Hydrogen + Python"]
    H --> F["facts.json"]
    F --> N["② 팩트·판정·도식관<br/>Gemini 4 Neon"]
    N --> J["neon_judge.json"]
    F --> W["③ 단독 집필가<br/>Claude Opus 5.5"]
    J --> W
    W --> R["narr.json"]
    R --> A["④ 독립 감사관<br/>Gemini 4 Neon"]
    F --> A
    J --> A
    A -->|통과| B["웹페이지 빌드<br/>+ 4단계 요약표"]
    A -->|불합격| W
```

## 단계별 역할

### ① 수집·계산관 — Gemini 4 Hydrogen + Python
- **하는 일:** 시세 수집 → 2단 깔때기(기계 컷 → 2축 정렬) 계산 → 사용자 선 돌파·터치 판정 → 포트폴리오 수익 보호선 점검.
- **결과물:** `data/facts.json`
- **금지:** AI가 머리로 숫자를 계산하거나 반올림을 바꾸는 것. 숫자는 모두 Python 출력 그대로.

### ② 팩트·판정·도식관 — Gemini 4 Neon
- **하는 일:** Tier 1 뉴스 검증(출처 2단계 원칙), 섹터 피어 통과/탈락 1줄 사유, 사용자 각주와 시장 대조, `[강한 의견 / 레드팀 경고]` 작성(반증 기준 필수), **돈의 흐름 SVG 1장** 생성.
- **결과물:** `data/neon_judge.json`

### ③ 단독 집필가 — Claude Opus 5.5
- **읽는 파일:** `facts.json`, `neon_judge.json` **두 개만**.
- **하는 일:** 숫자 나열 없이 쉬운 "~요"체로 본문 작성. 사용자 선과 각주를 가장 먼저 다뤄요.
- **결과물:** `data/narr.json`

### ④ 독립 감사관 — Gemini 4 Neon
- **검수 항목:**
  1. 수치 충돌 — 본문 숫자가 `facts.json`과 다르면 불합격
  2. 숫자 나열 — 한 문장에 숫자 3개 이상이면 불합격
  3. 금지어 — 매매 권유 표현이 있으면 불합격
  4. 반증 기준 — 강한 의견에 폐기 조건이 없으면 불합격
  5. 논리 빈틈 — 4단계 인과(돈값→신용→수급→주문)와 모순되면 지적
  6. 삭제 항목 — 100점 점수표·ICT 조정 중 목록이 나오면 불합격
- **통과 시:** 웹페이지 빌드 + 아래 **4단계 작업 요약 보고표** 출력.
- **불합격 시:** 사유를 붙여 ③ 집필가에게 되돌려요(최대 2회).

## 4단계 작업 요약 보고표 (출력 형식)

| 단계 | 담당 | 결과 | 특이사항 |
|---|---|---|---|
| 1. 수집·계산 | Gemini 4 Hydrogen + Python | 통과 종목 수, 선 판정 수 | 데이터 누락 여부 |
| 2. 팩트·판정·도식 | Gemini 4 Neon | 확인 뉴스 / 경보 뉴스 | 강한 의견 개수 |
| 3. 집필 | Claude Opus 5.5 | 본문 완성 | 재작성 횟수 |
| 3-B. Python 검사 | `check_report.py` | C1·C2·C3 통과 / 불합격 (+ C4 문체 경고, 발행 영향 없음) | 걸린 문장 |
| 4. 감사 | Gemini 4 Neon (판정관과 다른 새 세션) | 통과 / 불합격 | 지적 사항 |
| 5. 화면 검사 | `check_page.py` (헤드리스 · PC 1280·폰 390 · 다섯 탭) | 페이지 오류 0 → 배포 / 1건 이상·검사 못 함 → 배포 멈춤 | 오류 원문(`data/checks_page.json`) |

## 실행 시점

| 언제 | 무엇 |
|---|---|
| 화~토 08:20 (한국 시간, 미국장 마감 뒤) | 오늘의 리포트 (실제 순서는 `.agents/workflows/daily_report.md`) |
| 매주 일요일 09:40 | 주간 리포트 (가설 장부·예측 채점 정리) |
| 사용자가 선을 새로 그었을 때 | 다음 리포트에 자동 반영 |

## 진행 단계

- **1단계 (지금):** 문서 3종 + 샘플 데이터로 도는 로컬 웹앱 프로토타입.
- **2단계 (다음):** GitHub Pages(무료 웹 호스팅) + Supabase(무료 온라인 데이터 저장소)로 PC·폰 선 동기화, GitHub Actions(자동 실행 예약)로 매일 리포트 생성.

## 폴더 구조

```
curve-report/
├─ docs/                 문서 3종
├─ .agents/agents/       에이전트 4종 설정
├─ .agents/workflows/    실행 워크플로
├─ app/                  웹앱 (index.html 더블클릭으로 열기)
│  ├─ index.html
│  ├─ css/style.css
│  ├─ js/ (app.js, chart.js, components.js, portfolio.js)
│  └─ data/sample_bundle.js   샘플 데이터 묶음
└─ data/                 실제 JSON 파일 자리 (2단계부터 사용)
```
