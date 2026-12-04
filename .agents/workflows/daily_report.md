---
description: Curve Report 데일리 리포트를 네온(수집·검색·판정·감사·배포) + 내 클로드 Pro Opus(원샷 집필, Sonnet/Neon 3단 폴백) 하이브리드 파이프라인으로 무인 생성한다.
---

# 오늘의 리포트 실행 워크플로 (v2.2 · 하이브리드 무인 자동화)

1. **수집·계산 (`cr-collector` · Python):**
   - `python scripts/collect.py`를 실행해 16대 매크로 아틀라스·선물(`NQ=F`, `ES=F`)·사용자 차트 선 5상태 박스/휩쏘 판정을 계산해 `data/facts.json`을 확정한다. 실패 시 즉시 중단·보고한다.
2. **뉴스 · 반론 검색 (네온 · `Gemini 4 Neon`):**
   - 당일 미국장 핵심 뉴스, 정치/정책 이해관계, 활성 시나리오에 반하는 반대 증거를 1차 출처(Tier 1) 중심으로 조사해 `data/news.md`에 원문 정리한다.
3. **팩트·판정 (`2_judge.md` · 네온 · `Gemini 4 Neon`):**
   - `data/facts.json`, `data/news.md`, `data/ledger.json`을 읽고 16대 매크로 교차 추론 + 방향 배타 자체 검수 + 사용자 박스 휩쏘 판독 + 3단계 스트레스 테스트(`Tier A/B/C`)를 수행해 `data/neon_judge.json`을 저장한다.
4. **풀 컨텍스트 패키지 생성 (Python):**
   - `python scripts/build_writer_brief.py --mode daily`를 실행해 장기 차트 좌표만 제외한 모든 재료(16대 매크로·10일 OHLCV 캔들·뉴스 원문·판정·장부·사용자 선·직전 리포트)를 `data/writer_context.json`에 묶는다.
5. **최종 칼럼 원샷 집필 (`3_writer.md` · 내 클로드 Pro Opus):**
   - `python scripts/run_opus_writer.py --mode daily`를 실행한다 (`claude.cmd -p --model opus` 1턴 원샷 → `data/narr.json` 저장, `writer_model` 기록).
   - **3단 자동 폴백:** `opus` 실패 시 스크립트가 즉시 `sonnet`으로 자동 재시도한다. 둘 다 실패해 종료 코드 `2`(`NEON_FALLBACK_REQUIRED`)를 반환하면, 안티그래비티의 **네온(`Gemini 4 Neon`)**이 `data/writer_context.json`을 읽어 즉시 `data/narr.json`(`writer_model: "neon"`)을 대신 집필한다.
6. **독립 감사 (`4_auditor.md` · 네온 · `Gemini 4 Neon`):**
   - 수치 충돌·숫자 나열·금지어·반증 기준·매크로 정합·확증 편향 차단·방향 배타 금지·박스 휩쏘 정합성을 검수한다. (불합격 시 최대 2회 수정)
7. **장부 갱신 · 날짜별 보관 · 웹 빌드 · 무인 배포 (Python + Git):**
   - 감사 통과 직후 `python scripts/update_ledger.py --mode daily`를 실행해 `data/ledger.json`, `data/ledger_archive.json`, 날짜별 데일리 보관함(`data/daily/<기준일>.json`, `data/daily/dates.json`), `app/data/sample_bundle.js`를 자동 동기화한다.
   - `git status`로 개인정보(`data/portfolio.json`, `data/writer_context.json` 등) 미포함을 확인한 뒤 무인 `git add -A && git commit && git push origin main`으로 GitHub Pages에 자동 배포한다.
