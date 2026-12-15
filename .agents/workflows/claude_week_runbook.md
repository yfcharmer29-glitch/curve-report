# Claude Code 이번 주 실행 안내서 (2026-12-14 ~ 12-20)

> **누가 읽나**: 사용자 PC의 Claude Code. `curve-report` 폴더에서 연다.
> **왜**: 안티그래비티 사용량이 이번 주 바닥났다. 이번 주 데일리·주간은 Claude Code가 **안티그래비티와 같은 순서·같은 스크립트·같은 검사**로 발행한다. 다음 주(12/21~)부터 안티그래비티가 이어받는다(사용자 결정 12/14 06:57).
> **기준 문서**: `.agents/workflows/daily_report.md`, `.agents/workflows/weekly_report.md`. 이 안내서는 그 문서에서 **네온(Gemini 4 Neon)이 맡던 칸만 Claude로 바꾸는 방법**을 적는다. 나머지는 그 문서를 그대로 따른다.
> 우선순위: `AGENTS.md` → `docs/01_constitution.md` → 워크플로 문서 → 이 안내서.

---

## 0. 이번 주 발행 일정
| 언제 | 무엇 | 비고 |
|---|---|---|
| 12/14(월) 사용자가 정한 때 | 주간판(12/11 주) | `weekly_report.md` |
| 12/15(화)~12/19(토) 08:20 무렵 | 데일리 5판 | `daily_report.md`. 새 장부·새 작업대 첫 주 |
| 12/20(일) 09:40 무렵 | 주간판(12/18 주) | 사각지대 '놓친 이유' 첫 표 |
| 12/20 주간 뒤 | 인수인계 마무리 | 6장 |

---

## 1. 한 번만 하는 준비

1. **안티그래비티 예약 실행 끄기**: 같은 아침에 둘이 돌면 같은 날짜 판이 두 번 나온다. 사용량이 중간에 풀려도 돌지 않게 이번 주는 꺼 둔다. 어디서 예약하는지 모르면 사용자에게 묻는다.
2. **이 파일을 `.agents/workflows/claude_week_runbook.md`로 둔다.**
3. **폴더 맨 위에 `CLAUDE.md`를 만들지 않는다.** 글쓴이(`run_opus_writer.py`가 부르는 `claude -p`), 판정·감사 세션도 이 폴더에서 돈다. 맨 위 `CLAUDE.md`가 있으면 그 세션들이 진행자 지시를 읽어 버려서 독립성이 깨진다.
4. **표기 줄(코드 변경은 이것 하나만)**:
   - 판마다 `narr.json`·`neon_judge.json`·감사 결과에 `run_by: "claude-code"`를 넣는다. 판정·감사·뉴스에는 각각 `judge_model`·`auditor_model`·`news_model`도 넣는다. 파일 이름(`neon_judge.json` 등)은 바꾸지 않는다(다음 주 안티그래비티가 그대로 읽는다).
   - 데일리·주간 화면 맨 아래 작은 글씨 한 줄: "이번 판은 Claude Code가 검색·판정·감사를 맡았어요." `run_by`가 있을 때만 보인다.
   - 커밋: `claude-week: 실행자 표기 줄`. 예약 시각 앞뒤 1시간을 피한다.
5. **예약 실행(사용자 결정 12/14 08:11)**: 작업 스케줄러 `Curve 데일리 (Claude 주)`(화~토 08:20, 12/19까지)·`Curve 주간 (Claude 주)`(일 09:40, 12/20까지)가 `scripts/claude_week_scheduled.ps1`로 `claude -p --model opus --permission-mode dontAsk`를 부른다. 권한은 `.claude/settings.local.json` 허용 목록만(사용자가 직접 만듦). 로그는 `logs/`.
   - 허용 목록은 단독 명령만 맞는다. 명령은 하나씩 실행하고 앞뒤에 다른 명령을 붙이지 않는다.
   - 판정·감사·분기 재채점 세션: `python scripts/claude_week_session.py session <daily_judge|daily_audit|weekly_judge|weekly_audit|weekly_qreview> <기준일> <출력 파일>`. 감사 불합격 되돌리기: `python scripts/claude_week_session.py revise <daily|weekly> <기준일> <회차>` → 안내대로 `run_opus_writer.py --context ...`.
6. **실행 방식**: 이번 주는 **사용자가 아침에 Claude Code를 열고 "데일리 실행"이라고 치는 방식**을 기본으로 한다. 자동 예약(Windows 작업 스케줄러 + `claude -p`)은 권한 확인 없이 명령을 돌리는 설정이 필요하다. 사용자가 원한다고 분명히 말할 때만 만든다.
7. **권한**: 이 폴더 안의 `python scripts/*.py`, `git`(add·commit·push·status·log·diff), 웹 검색·가져오기만 쓴다. `git push --force`, 폴더 밖 파일 삭제, `rm -rf`는 쓰지 않는다.

---

## 2. 데일리 실행 ("데일리 실행")

`daily_report.md`의 0~7단계를 **순서 그대로** 한다. 네온 칸만 아래처럼 바꾼다.

| 단계 | 원래 | 이번 주 |
|---|---|---|
| 0 선·포트폴리오 받기 | Python | 그대로 (`sync_pull.py`) |
| 1 수집·계산 | Python | 그대로 (`collect.py`). 종료 코드 3이면 발행하지 않고 끝낸다 |
| 2 뉴스·반론 검색 | 네온 | **진행 세션(지금의 Claude Code)**이 웹 검색으로 모아 `data/news.md`에 원문 정리. 검색은 넉넉하게(대략 15~30회). 1차 출처 우선, 활성 시나리오에 반하는 증거를 일부러 찾는다 |
| 3 판정 | 네온 | **새 세션**: `claude -p --model opus`. `.agents/agents/2_judge.md`를 지침으로 `facts.json`·`news.md`·`ledger.json`을 읽고 `data/neon_judge.json`을 쓴다. JSON 형식 검사 통과 후 다음 단계 |
| 4 집필 자료 묶기 | Python | 그대로 (`build_writer_brief.py --mode daily`). 분기 자료는 들어가지 않는다 |
| 5 집필 | 내 Claude Pro Opus | 그대로 (`run_opus_writer.py --mode daily`, opus → sonnet 자동 재시도). **둘 다 실패하면 네온 대신 쓰지 않는다.** 발행하지 않고 사용자에게 알린다 |
| 5-B Python 검사 | Python | 그대로 (`check_report.py`). C1~C3 불합격은 글쓴이에게 되돌려 최대 2회 |
| 5-C 넘김 문단 | Python + 별도 글쓴이 | 본문 확정 뒤 `handoff_writer.py`(사건 없으면 토큰 0) → `check_report.py` 다시. 넘김 문단 때문에 C1~C3 불합격이면 `handoff_writer.py --remove` 뒤 다시 검사 |
| 6 독립 감사 | 네온 | **새 세션**: `claude -p --model opus`. `.agents/agents/4_auditor.md`를 지침으로 쓴다. 판정 세션과 다른 세션이어야 한다. 출력 파일은 워크플로·지침이 정한 이름 그대로. 불합격이면 글쓴이에게 되돌려 최대 2회 |
| 7 장부·보관·배포 | Python + git | 그대로 (`update_ledger.py --mode daily` → **`check_page.py`(화면 검사 · 0일 때만 다음)** → 개인정보 확인 → push). 화면 검사 1·3이면 push하지 않고 기록·보고 |

**독립성 규칙(중요)**
- 진행 세션은 명령 실행, 뉴스 모으기, 파일 옮기기만 한다. **판정·본문·감사 내용을 직접 쓰거나 고치지 않는다.**
- 판정·감사는 매번 새 `claude -p` 세션이다. 서로의 대화를 넘기지 않고 파일로만 주고받는다.
- **모델(사용자 결정 12/14)**: 진행 세션은 opus(`/model opus`). 판정(`2_judge`)·감사(`4_auditor`)·분기 재채점은 모두 `claude -p --model opus` 새 세션이다. 집필은 `run_opus_writer.py` 그대로(opus 먼저).
- **사용량이 모자랄 때**: 모델을 내리기 전에 **먼저 사용자에게 묻는다.** 사용자가 허락하면 내리는 순서는 **감사 → 진행 세션**이다. **판정·집필은 내리지 않는다.** (집필 스크립트가 opus 실패 때 sonnet으로 다시 시도하는 자동 재시도는 고장 대비라 그대로 둔다.) 내렸으면 그날 기록에 남긴다.
- 12/14 주간판(12/11 주)은 처음에 sonnet 판정을 시작했으나 결과가 나오기 전에 멈추고 opus로 다시 판정했다(집필 전).

**멈춰야 할 때**
- 사용량 한도에 걸리면 그 자리에서 멈춘다. **7단계(장부·배포) 전이면 아무것도 쓰지 않는다**(전날 리포트가 그대로 남는다). 사용자에게 어디서 멈췄는지 알린다.
- `--override-checks`, `--allow-same-date`는 사용자가 대화에서 직접 말할 때만 쓴다.
- 하드 블록은 꺼져 있다(`CHECKS_HARD_BLOCK = False`). 켜지 않는다.

**발행 뒤 사용자에게 보고(짧게, "~요"체)**
- 기준일, 헤드라인, `style_summary` 한 줄, `grade_recital` 건수
- "그어 둔 선이 오늘 말한 것" 항목 수
- 분기 배지·끝 채점 줄이 붙었는지
- 다시 쓴 횟수, 검색 횟수, 걸린 시간
- 사용량이 화면에 보이면 남은 %

---

## 3. 주간 실행 ("주간 실행")

`weekly_report.md`의 1~5단계를 순서 그대로 한다. 네온 칸만 바꾼다.
- **2단계 딥리서치·반론 사냥·사각지대 조사**: 진행 세션이 웹 검색으로 한다. 넉넉하게(데일리보다 많이). 결과는 `data/weekly/news_<asof>.md`.
- **3단계 주간 판정**: 새 세션 `claude -p --model opus`, `2_judge.md` 주간 모드. 주간 예측 2~3개는 **`check` 칸 필수**다(없으면 집필 검사가 막는다). 만기일 종가 한 번으로 판정할 수 있게 쓴다.
- **4단계 집필**: 그대로(`run_opus_writer.py --mode weekly`). opus·sonnet 둘 다 실패하면 발행하지 않는다.
- **5단계 감사**: 새 세션 `claude -p --model opus`, `4_auditor.md`.
- **5단계 분기 재채점**: 감사와도 다른 **새 세션**(`claude -p --model opus`)에서 `quarterly_review_<asof>.json`을 만든다. 한 주 독립 정리가 끝난 뒤에만 한다. 규칙(±10%p, 킬·승격 예외, EVENT 1차 출처 채점, 합리화 경보 의무)은 워크플로 그대로다.
- 배포 전에 PC·390px 화면 넘침·JS 오류·빈 차트 0건을 확인한다(워크플로 그대로). `python scripts/check_page.py`가 0이 아니면 push하지 않는다.

---

## 4. 이번 주에 하지 않는 것
- 코드·지침·문턱·점수·검사 단어 목록을 바꾸지 않는다(1장 4의 표기 줄만 예외).
- 발행이 막힐 만큼 고장 나면, 고칠 수 있는 가장 작은 수정만 한다. 커밋 제목은 `claude-week: 고침 - <무엇>`이고, 사용자에게 바로 알린다. 고장이 크면 그날은 발행하지 않는다.
- 사용자 데이터(`data/lines.json`, 포트폴리오, 동기화 저장소)는 쓰지 않는다. 받기(`sync_pull.py`)만 한다.
- 사각지대 관찰 규칙(필터·점수·데일리 본문 고정)을 지킨다.
- 브랜치 작업이 필요하면 `git worktree`를 쓴다. main에서는 발행 커밋만 한다.

---

## 5. 매일 남길 기록 (다음 주 인수인계용)
`docs/reports/claude_week_20261215.md`에 판마다 한 덩어리씩 덧붙인다.
```
## 12/15 데일리 (기준일 12/12)
- 실행: 시작 08:20 · 끝 08:58 · 단계 0~7 모두
- 모델: 뉴스 진행세션(Claude Code opus) · 판정 opus · 집필 opus(재시도 0) · 감사 opus · (내린 것 있으면 무엇을·왜·사용자 허락 시각)
- 검색: 22회 · 원문 9개
- 검사: C1 0 · C2 0 · C3 0 · C4 N건(요약) · grade_recital 0 · lines_today 4항목 · 분기 끝 줄 있음
- 다시 쓰기: 0회 · 감사 불합격: 0회
- 안티그래비티 방식과 다르게 한 것: 없음 / 있으면 무엇을 왜
- 고친 코드: 없음 / 커밋 id
- 사용자에게 알린 문제: 없음
```

---

## 6. 인수인계 마무리 (12/20 주간 뒤)
- `docs/reports/claude_week_20261215.md` 맨 위에 요약을 붙인다.
  - 이번 주 발행 7판(주간 2 + 데일리 5)의 성공·실패
  - 반복된 C4 경고 종류
  - 고친 코드 목록(커밋 id)
  - 남은 문제
  - 다음 주 안티그래비티가 할 일: 예약 실행 다시 켜기, 표기 줄은 `run_by`가 없으면 안 보이니 그대로 둬도 됨
- 사용자에게 "인수인계 문서 준비 끝"이라고 알린다. 사용자는 다음 주 안티그래비티에게 이 문서부터 읽으라고 한다.
