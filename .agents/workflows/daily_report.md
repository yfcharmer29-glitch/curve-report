---
description: Curve Report 오늘의 리포트를 4단계 분업 + 가설 장부 자동 갱신으로 생성한다.
---

# 오늘의 리포트 실행 워크플로 (v2.1)

1. **`cr-collector` (수집·계산관):** `python scripts/collect.py`를 실행해 16대 매크로 아틀라스·선물(`NQ=F`, `ES=F`)·사용자 차트 선 판정을 계산해 `data/facts.json`을 확정한다. 실패 시 즉시 중단·보고한다.
2. **`cr-judge` (팩트·판정·도식관):** `data/facts.json`과 `data/ledger.json`을 읽고 16대 매크로 교차 추론(`macro_evidence`) + 모든 활성 가설 3단계 스트레스 테스트(`ledger_stress_test`)를 수행해 `data/neon_judge.json`을 만든다.
3. **`cr-writer` (단독 집필가):** `facts.json`과 `neon_judge.json`만 읽고 `story_blocks` 탑다운 본문(`data/narr.json`)을 작성한다. (`Tier B` 반박은 `rebuttal` 콜아웃, `Tier C` 훼손은 도입부 배너 + 새 가설 기준으로 집필.)
4. **`cr-auditor` (독립 감사관):** 수치 충돌·숫자 나열·금지어·반증 기준·매크로 정합·**억지 반박(확증 편향)** 여부를 검수한다.
   - 불합격(REJECT) 시 사유를 붙여 해당 단계(2 또는 3)로 되돌린다(최대 2회).
   - **통과 직후, 웹 번들 빌드 직전에 반드시 `python scripts/update_ledger.py`를 실행**해 `data/ledger.json`(활성 가설·반박 이력)과 `data/ledger_archive.json`(훼손·교체 보관함)을 자동 갱신한다.
5. **웹 번들 빌드 & 배포:** 갱신된 `data/ledger.json`·`ledger_archive.json`·`facts.json`·`narr.json`을 웹 번들에 반영하고 4단계 작업 요약 보고표를 출력한다.
