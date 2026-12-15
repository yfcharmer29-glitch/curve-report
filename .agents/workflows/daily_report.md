---
description: Curve Report 데일리 리포트를 네온(수집·검색·판정·감사·배포) + 내 클로드 Pro Opus(원샷 집필, Sonnet/Neon 3단 폴백) 하이브리드 파이프라인으로 무인 생성한다.
---

# 오늘의 리포트 실행 워크플로 (v2.2 · 하이브리드 무인 자동화)

0. **선·포트폴리오 받아 오기 (Python):**
   - `python scripts/sync_pull.py`를 실행해 폰·아이패드·PC의 차트 작업대·포트폴리오가 저장된 비공개 동기화 저장소(`<아이디>/curve-sync`)에서 `data/lines.json`·`data/portfolio.json`을 최신으로 바꾼다. 작업대에서 지운 선은 여기서 빠진다.
   - 종료 코드 4(못 받음)·2(파일 깨짐)면 data/의 어제 선·포트폴리오로 계속 진행하되, **사용자에게 그 사실과 출력 원문을 반드시 알린다.** 선·포트폴리오 파일을 손으로 고치지 않는다.
1. **수집·계산 (`cr-collector` · Python):**
   - `python scripts/collect.py`를 실행해 16대 매크로 아틀라스·선물(`NQ=F`, `ES=F`)·사용자 차트 선 5상태 박스/휩쏘 판정을 계산해 `data/facts.json`을 확정한다. 실패 시 즉시 중단·보고한다.
   - 기준일(`market_date`)은 미국 주식 ETF(SPY 우선)의 마지막 완성 일봉 날짜이고, 모든 시리즈는 그날에서 잘린다. 기준일 뒤 선물 새벽 봉은 `facts.futures_snapshot`에만 있으며 글·판정·차트 주석에 쓰지 않는다.
   - **종료 코드 3 = 직전 실행 뒤 새 미국장 마감이 없음(휴장 등).** 이번 회차는 발행하지 않고 끝내며, 사용자에게 "새 마감이 없어 건너뛰었어요"라고 알린다. `--allow-same-date`는 사용자가 대화에서 직접 지시할 때만 쓴다.
   - 같은 실행에서 `scripts/drivers.py`가 **동인 지도**(분기 베팅의 다리 상태·바구니 하락 판독·오늘 이야기 후보 최대 2개)를 `facts.drivers_today`로 계산하고, 상태 이력을 `data/drivers_state.json`에 쌓는다(전날 판정관 `leg_news_flags`도 이때 기록). 실패해도 발행을 막지 않는다.
   - 지난 날짜를 다시 계산해 볼 때는 `python scripts/collect.py --asof YYYY-MM-DD`(결과는 `out/replay_<날짜>/facts.json`, 보관본은 안 건드림).
2. **뉴스 · 반론 검색 (네온 · `Gemini 4 Neon`):**
   - 당일 미국장 핵심 뉴스, 정치/정책 이해관계, 활성 시나리오에 반하는 반대 증거를 1차 출처(Tier 1) 중심으로 조사해 `data/news.md`에 원문 정리한다.
3. **팩트·판정 (`2_judge.md` · 네온 · `Gemini 4 Neon`):**
   - `data/facts.json`, `data/news.md`, `data/ledger.json`을 읽고 16대 매크로 교차 추론 + 방향 배타 자체 검수 + 사용자 박스 휩쏘 판독 + 3단계 스트레스 테스트(`Tier A/B/C`)를 수행해 `data/neon_judge.json`을 저장한다.
   - 동인 지도(`2_judge.md` 7번): `facts.drivers_today.pullbacks[]` 종목마다 1차 출처로 `pullback_verdicts[]`(틀렸다고 볼 조건 필수)를, 다리 소식이 있으면 `leg_news_flags[]`를 낸다. 판정관 입력에 분기 확률·갈래는 넣지 않는다(동인 지도는 '무엇을 볼지'라서 넣는다).
4. **풀 컨텍스트 패키지 생성 (Python):**
   - `python scripts/build_writer_brief.py --mode daily`를 실행해 장기 차트 좌표만 제외한 모든 재료(16대 매크로·10일 OHLCV 캔들·뉴스 원문·판정·장부·사용자 선·직전 리포트)를 `data/writer_context.json`에 묶는다. (**독립 판단 원칙:** 분기 JSON·갈래·확률은 절대 넣지 않는다.)
5. **최종 칼럼 원샷 집필 (`3_writer.md` · 내 클로드 Pro Opus):**
   - `python scripts/run_opus_writer.py --mode daily`를 실행한다 (`claude.cmd -p --model opus` 1턴 원샷 → `data/narr.json` 저장, `writer_model` 기록).
   - **3단 자동 폴백:** `opus` 실패 시 스크립트가 즉시 `sonnet`으로 자동 재시도한다. 둘 다 실패해 종료 코드 `2`(`NEON_FALLBACK_REQUIRED`)를 반환하면, 안티그래비티의 **네온(`Gemini 4 Neon`)**이 `data/writer_context.json`을 읽어 즉시 `data/narr.json`(`writer_model: "neon"`)을 대신 집필한다.
5-B. **Python 검사 3종 + 문체 경고 (`python scripts/check_report.py`):**
   - 집필 직후, 감사 전에 실행한다. C1 신호판 당일성 · C2 숫자 날짜(하루 늦은 값 꼬리표) · C3 상대수익('버텼다·선방'은 SPY보다 나았을 때만) · Q_INDEP(글쓴이 입력에 분기 자료 미혼입) · C4 문체 경고(도구 이름·장부 동사·상태 이름 인용·잣대 없는 거래대금·'어제 한 말' 칸 모양 · 분기 연동 시 끝 채점 줄 유무/숫자 경고). 결과는 `data/checks.json`.
   - 종료 코드 1(불합격)이면 실패 문장과 이유를 글쓴이에게 돌려 고치게 하고 다시 검사한다(최대 2회).
   - **하드 블록이 켜져 있으면**(`scripts/update_ledger.py`의 `CHECKS_HARD_BLOCK = True`) 2회 뒤에도 불합격일 때 **발행하지 않고** 사용자에게 걸린 문장과 이유를 "~요"체로 보고한다. 전날 리포트는 그대로 둔다.
   - **하드 블록이 꺼져 있는 동안**(사용자 승인 전, 기본값)은 2회 뒤에도 불합격이면 그대로 발행하되, 걸린 문장과 이유를 사용자에게 반드시 보고한다.
   - `data/checks.json`은 손으로 고치거나 다시 만들지 않는다. 단어 목록은 `data/check_terms.json`(사용자 승인 뒤에만 수정).
   - **C4 문체 경고(`style_warnings`)는 발행을 막지 않는다.** C1~C3 때문에 글쓴이에게 되돌릴 때만 C4 경고 문장도 함께 넘겨 고치게 하고, C4만 있으면 다시 쓰지 않는다. 발행 보고에 `style_summary` 한 줄(예: "도구 이름 3 · 장부 동사 1")을 붙인다.
5-C. **주간 넘김 문단 (별도 단계 · 2026-12-14 · `python scripts/handoff_writer.py`):**
   - 본문이 C1~C3를 통과해 확정된 뒤에만 돌린다. `facts.handoff_today.has_event`가 false면 아무것도 쓰지 않고(토큰 0) 끝난다.
   - 사건이 있으면 별도 글쓴이(opus → sonnet)가 `narr.handoff_story` 하나(2~4문장 + falsifier)를 붙인다. 본문 `story_blocks`는 건드리지 않는다. 글쓴이 실패는 넘김 문단 없이 계속한다.
   - 이어서 `python scripts/check_report.py`를 **다시** 돌려 `checks.json`의 narr 해시를 새로 맞춘다. 넘김 문단 때문에 C1~C3가 불합격이면 `python scripts/handoff_writer.py --remove` 뒤 다시 검사한다(본문은 고치지 않음).
6. **독립 감사 (`4_auditor.md` · 네온 · `Gemini 4 Neon`):**
   - 수치 충돌·숫자 나열·금지어·반증 기준·매크로 정합·확증 편향 차단·방향 배타 금지·박스 휩쏘 정합성을 검수한다. (불합격 시 최대 2회 수정)
7. **장부 갱신 · 날짜별 보관 · 웹 빌드 · 무인 배포 (Python + Git):**
   - `update_ledger.py`는 맨 앞에서 `data/checks.json`(통과 · 기준일 일치 · narr 해시 일치)을 확인한다. 하드 블록이 켜져 있으면 불합격일 때 종료 코드 2로 아무것도 쓰지 않고 끝나며, 이때는 **배포(git push)도 하지 않는다.** `--override-checks "사유"`는 사용자가 대화에서 직접 지시할 때만 쓴다(에이전트 스스로 사용 금지).
   - 감사 통과 직후 `python scripts/update_ledger.py --mode daily`를 실행해 `data/ledger.json`, `data/ledger_archive.json`, 날짜별 데일리 보관함(`data/daily/<기준일>.json`, `data/daily/dates.json`), `app/data/sample_bundle.js`를 자동 동기화한다.
   - `update_ledger.py` 맨 끝에서 `scripts/missed.py`가 **사각지대 장부(`data/blindspot.json`)**를 코드로만(토큰 0) 기록한다. 실패해도 발행을 절대 막지 않고 직전 장부를 유지한 채 `last_error`만 남기고 배포를 계속한다. (관찰 기간 동안 데일리 본문·판정관·`sample_bundle.js`에는 넘기지 않는다.)
   - 바로 뒤에서 `scripts/flow_log.py`가 **단기 수급 기록(`data/flow_log.json`)**을 같은 방식(코드 전용 · 토큰 0 · 실패해도 `last_error`만)으로 쓴다. 데일리 본문·판정관·화면 묶음에는 넘기지 않는다.
   - **화면 검사(필수 · 2026-12-15 · `python scripts/check_page.py`):** `update_ledger.py`가 `app/data/sample_bundle.js`를 쓴 뒤, `git add` 전에 돌린다. 화면을 헤드리스(창 없는 브라우저)로 열어 PC 1280·폰 390에서 다섯 탭을 차례로 누르고(이 검사 브라우저 안에만 가짜 보유 종목 1개), 결과를 `data/checks_page.json`에 쓴다.
     - 종료 코드 0(페이지 오류 0건)일 때만 다음 줄로 간다.
     - **1(페이지 오류 · 오늘 판 빈 화면)·3(검사 못 함)이면 commit·push하지 않는다.** 경고가 아니라 멈춤이다. 출력 원문을 그날 기록에 남기고 사용자에게 "~요"체로 알린다. 전날 판이 화면에 그대로 남는다. 고칠 수 있는 가장 작은 화면 코드 수정(예: 판정 칸 기본값)은 `claude-week: 고침 - <무엇>`으로 하고 검사를 다시 돌린다.
     - 콘솔 오류(`console_errors`)는 기록만 하고 막지 않는다.
   - `git status`로 개인정보(`data/portfolio.json`, `data/writer_context.json` 등) 미포함을 확인한 뒤 무인 `git add -A && git commit && git push origin main`으로 GitHub Pages에 자동 배포한다.
