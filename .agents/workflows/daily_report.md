---
description: Curve Report 오늘의 리포트를 4단계 분업으로 생성한다.
---

# 오늘의 리포트 실행 워크플로

1. `cr-collector`(수집·계산관)를 실행해 `data/facts.json`을 만든다. Python 실행이 실패하면 여기서 멈추고 보고한다.
2. `cr-judge`(팩트·판정·도식관)를 실행해 `data/neon_judge.json`을 만든다.
3. `cr-writer`(단독 집필가)를 실행해 `data/narr.json`을 만든다.
4. `cr-auditor`(독립 감사관)를 실행한다.
   - 불합격이면 사유를 붙여 3번으로 되돌린다(최대 2회).
   - 통과하면 웹페이지를 빌드하고 4단계 작업 요약 보고표를 출력한다.

> 2단계에서 GitHub Actions(자동 실행 예약)로 매일 아침 자동 실행되게 연결한다.
