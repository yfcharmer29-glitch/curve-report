# Curve Report — 수정 사항을 GitHub Pages(스마트폰 웹앱)로 바로 재배포하는 스크립트
param(
  [string]$Message = "Update Curve Report"
)

$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

# 1. 개인정보 파일이 혹시라도 올라가는지 이중 안전 점검
$stagedCheck = git status --short
if ($stagedCheck -match "portfolio\.json|data/legacy|\.env|\.zip") {
  Write-Error "개인정보/백업 파일이 감지돼 배포를 중단했어요! .gitignore를 확인하세요."
  exit 1
}

# 2. 커밋 & 푸시 (푸시하면 GitHub Actions가 약 30초 안에 폰 웹앱을 자동 갱신)
git add -A
$diff = git diff --cached --name-only
if (-not $diff) {
  Write-Host "바뀐 내용이 없어서 그대로 최신 상태예요."
  exit 0
}

git commit -m $Message
git push origin main
Write-Host "GitHub에 올렸어요! 약 30~60초 뒤 스마트폰에서 새로고침하면 반영돼요."
