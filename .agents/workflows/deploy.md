---
description: Curve Report 수정 사항을 GitHub Pages(스마트폰 웹앱)에 바로 재배포한다.
---

# 스마트폰 재배포 워크플로 ("고친 거 폰에 반영해 줘")

1. 개인정보 차단 점검: `.gitignore`가 `data/legacy/`, `app/data/legacy/`, `data/portfolio.json`, `*.zip`, `.env`를 막고 있는지 확인한다.
2. 필요하면 `scripts/migrate_legacy.py`(또는 2단계 수집기)로 `app/data/sample_bundle.js`를 갱신한다.
3. `scripts/deploy.ps1`를 실행해 변경 사항을 커밋하고 `origin main`에 푸시한다.
4. 푸시 후 `.github/workflows/deploy-pages.yml`이 자동 실행되어 약 30~60초 안에 스마트폰 웹앱에 반영된다.
