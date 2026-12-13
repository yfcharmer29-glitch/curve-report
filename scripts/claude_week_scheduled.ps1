# claude-week 예약 실행기 (2026-12-14 · 사용자 결정 08:11 · 12/20까지만)
# Windows 작업 스케줄러가 부른다. Claude Code를 opus로 헤드리스 실행하고 전체 출력을 logs/에 남긴다.
# 권한은 .claude/settings.local.json 허용 목록만 쓴다(한꺼번에 푸는 옵션 안 씀).
param(
    [Parameter(Mandatory = $true)][ValidateSet('daily', 'weekly', 'test')][string]$Mode
)
$ErrorActionPreference = 'Continue'
# Windows PowerShell 5.1: 한글 프롬프트·출력이 깨지지 않게 UTF-8로 맞춘다
$utf8 = New-Object System.Text.UTF8Encoding($false)
$OutputEncoding = $utf8
[Console]::OutputEncoding = $utf8
[Console]::InputEncoding = $utf8
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$now = Get-Date
$stamp = $now.ToString('yyyy-MM-dd')
$logDir = Join-Path $Root 'logs'
New-Item -ItemType Directory -Force $logDir | Out-Null
$kind = if ($Mode -eq 'weekly') { 'weekly' } else { 'daily' }
$suffix = if ($Mode -eq 'test') { '_test' } else { '' }
$log = Join-Path $logDir ("claude_{0}_{1}{2}.txt" -f $kind, $stamp, $suffix)

function Write-Log([string]$msg) { Add-Content -Path $log -Value $msg -Encoding utf8 }
Write-Log ("=== 시작 {0} · 모드 {1} ===" -f $now.ToString('yyyy-MM-dd HH:mm:ss'), $Mode)

# 늦은 데일리 막기: 11:00이 넘었으면 돌리지 않는다(프롬프트에도 같은 규칙을 넣는다)
if ($Mode -eq 'daily' -and $now.Hour -ge 11) {
    Write-Log "11:00이 넘어 오늘 데일리는 돌리지 않았어요(늦은 판 방지). 발행 없음."
    exit 0
}

$timeLine = "지금 시각은 {0}(KST)이에요." -f $now.ToString('yyyy-MM-dd HH:mm')
$common = "사람에게 묻지 못하는 예약 실행이다. 런북의 '멈춰야 할 때'에 걸리면 발행하지 않고 멈춘 지점과 이유를 기록에 남긴다. " +
    "권한은 허용 목록만 쓴다: 셸 명령은 한 번에 하나씩 단독으로 실행하고(예: python scripts/collect.py), 앞뒤에 Get-Date·종료 코드 출력·cd·파이프·리디렉션·세미콜론을 붙이지 않는다. 걸린 시간은 실행기가 로그에 남긴다. " +
    "판정·감사(·주간 분기 재채점)는 python scripts/claude_week_session.py session <역할> <기준일> <출력 파일>로 opus 새 세션을 부르고, 감사 불합격 되돌리기 자료는 python scripts/claude_week_session.py revise <daily|weekly> <기준일> <회차>로 만든다. " +
    "표기 도장은 python scripts/stamp_run_by.py를 쓴다. 판이 끝나면 docs/reports/claude_week_20261215.md에 한 덩어리를 덧붙인다."
switch ($Mode) {
    'daily'  { $prompt = "$timeLine ``.agents/workflows/claude_week_runbook.md`` 2장대로 데일리 실행. $common 지금 시각이 11:00을 넘었으면 아무것도 하지 말고 기록만 남기고 끝낸다." }
    'weekly' { $prompt = "$timeLine ``.agents/workflows/claude_week_runbook.md`` 3장대로 주간 실행. $common" }
    'test'   { $prompt = "시험: 0~1단계까지만 하고 발행하지 마. 커밋·push·장부 갱신·집필·판정도 하지 마. 0~1단계 결과와 막힌 권한이 있었는지만 짧게 보고해. $timeLine ``.agents/workflows/claude_week_runbook.md`` 2장대로 데일리 실행. $common" }
}

# 구독 로그인으로만 돌게 API 키는 뺀다(run_opus_writer.py와 같은 방식)
Remove-Item Env:ANTHROPIC_API_KEY -ErrorAction SilentlyContinue
$env:CURVE_RUN_BY = 'claude-code'
$claude = (Get-Command claude.cmd -ErrorAction SilentlyContinue).Source
if (-not $claude) { $claude = Join-Path $env:APPDATA 'npm\claude.cmd' }

Write-Log ("프롬프트: {0}" -f $prompt)
# Claude는 따로 숨긴 콘솔에서 돌린다(같은 콘솔을 쓰면 Ctrl+C 신호에 실행기까지 끊겨 0xC000013A로 멈춤 · 12/14 시험)
$base = [IO.Path]::GetFileNameWithoutExtension($log)
$promptFile = Join-Path $logDir ($base + '.prompt.txt')
$outFile = Join-Path $logDir ($base + '.claude_out.txt')
[IO.File]::WriteAllText($promptFile, $prompt, $utf8)
$cmdLine = '/c ""{0}" -p --model opus --permission-mode dontAsk --output-format text < "{1}" > "{2}" 2>&1"' -f $claude, $promptFile, $outFile
$proc = Start-Process -FilePath $env:ComSpec -ArgumentList $cmdLine -WorkingDirectory $Root -WindowStyle Hidden -Wait -PassThru
$rc = $proc.ExitCode
if (Test-Path $outFile) { Get-Content $outFile -Encoding utf8 | ForEach-Object { Write-Log ([string]$_) } }
Write-Log ("=== 끝 {0} · 종료 코드 {1} ===" -f (Get-Date).ToString('yyyy-MM-dd HH:mm:ss'), $rc)
Write-Log "--- git status ---"
git status --short 2>&1 | ForEach-Object { Write-Log ([string]$_) }
exit $rc
