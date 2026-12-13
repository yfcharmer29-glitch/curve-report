"""
Curve Report v2.2 — 내 클로드 Pro Opus 원샷 집필기 (scripts/run_opus_writer.py)

역할:
  .agents/agents/3_writer.md + docs/01_constitution.md + docs/02_schema.md +
  풀 컨텍스트(data/writer_context.json 또는 data/weekly/writer_context_<asof>.json)를
  단일 프롬프트로 합쳐 stdin으로 넘기고, stdout에서 완성된 리포트 JSON을 1턴에 받아 저장합니다.

필수 안전 규칙:
  1. 실행 파일 탐색: shutil.which("claude.cmd") or shutil.which("claude")
  2. 인자: ["-p", "--model", <model>, "--max-turns", "1", "--output-format", "text"]
     (--bare 절대 금지 — Pro 구독 로그인 무시 방지)
  3. 서브프로세스 환경변수에서 ANTHROPIC_API_KEY 제거 (무조건 Pro 구독 계정 사용)
  4. 윈도우 한글 깨짐 방지: encoding="utf-8", errors="replace", PYTHONIOENCODING="utf-8", timeout=600
  5. 3단 자동 폴백:
     - 1순위: opus
     - 2순위: sonnet (opus 한도 초과·오류 시 자동 재시도)
     - 3순위: 종료 코드 2 반환 (안티그래비티 네온이 즉시 대신 집필 후 writer_model="neon"으로 배포)

사용법:
  python scripts/run_opus_writer.py --mode daily
  python scripts/run_opus_writer.py --mode weekly --asof 2026-12-04
  python scripts/run_opus_writer.py --mode daily --output data/narr_opus_test.json
"""
import argparse
import copy
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
WEEKLY_DIR = os.path.join(DATA_DIR, "weekly")
QUARTERLY_DIR = os.path.join(DATA_DIR, "quarterly")

EXIT_OK = 0
EXIT_NEON_FALLBACK = 2
TIMEOUT_SEC = 600


def load_text(path: str) -> str:
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def load_json(path: str, default=None):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: str, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def find_claude_cli() -> str:
    """윈도우 우선순위: shutil.which('claude.cmd') or shutil.which('claude') + npm 전역 경로 보강."""
    found = shutil.which("claude.cmd") or shutil.which("claude")
    if found:
        return found
    appdata_npm = os.path.expandvars(r"%APPDATA%\npm\claude.cmd")
    if os.path.exists(appdata_npm):
        return appdata_npm
    return ""


def build_clean_env() -> dict:
    """ANTHROPIC_API_KEY를 제거해 무조건 사용자의 Claude Pro 구독 로그인으로만 실행되도록 보장."""
    env = os.environ.copy()
    env.pop("ANTHROPIC_API_KEY", None)
    env["PYTHONIOENCODING"] = "utf-8"
    # Node / npm 전역 경로 보강 (무인 예약 실행 시 PATH 누락 대비)
    extra_dirs = [
        os.path.expandvars(r"%APPDATA%\npm"),
        r"C:\Program Files\nodejs",
    ]
    cur_path = env.get("PATH") or env.get("Path") or ""
    for d in extra_dirs:
        if os.path.isdir(d) and d.lower() not in cur_path.lower():
            cur_path = d + os.pathsep + cur_path
    env["PATH"] = cur_path
    return env


def extract_json_object(raw: str) -> dict:
    """마크다운 코드펜스(```json ... ```)나 앞뒤 안내 문구가 섞여도 안전하게 최외곽 JSON 객체를 추출."""
    if not raw or not raw.strip():
        raise ValueError("빈 출력(stdout empty)")
    text = raw.strip()

    # 1) ```json ... ``` 또는 ``` ... ``` 코드펜스 우선 추출
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fence:
        try:
            return json.loads(fence.group(1))
        except json.JSONDecodeError:
            pass

    # 2) 전체가 바로 JSON인 경우
    if text.startswith("{") and text.endswith("}"):
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass

    # 3) 첫 '{'부터 마지막 '}'까지 슬라이싱
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return json.loads(text[start : end + 1])

    raise ValueError(f"JSON 객체를 찾을 수 없습니다 (앞 200자: {text[:200]!r})")


def validate_report_json(obj: dict, mode: str):
    if not isinstance(obj, dict):
        raise ValueError("최상위 출력이 JSON 객체가 아닙니다.")
    if not isinstance(obj.get("thesis"), dict) or not obj["thesis"].get("headline"):
        raise ValueError("필수 필드 thesis.headline 누락")
    blocks = obj.get("story_blocks")
    if not isinstance(blocks, list) or len(blocks) < 5:
        raise ValueError(f"story_blocks가 비어 있거나 너무 적습니다 ({0 if not isinstance(blocks, list) else len(blocks)}개)")
    grid_cnt = sum(1 for b in blocks if isinstance(b, dict) and b.get("type") == "chart_grid")
    if grid_cnt > 0:
        raise ValueError(
            f"story_blocks에 금지된 chart_grid 블록이 {grid_cnt}건 포함되어 있습니다. "
            "모든 차트는 전체 폭 chart_single 단독 블록으로 순차 작성하세요."
        )
    if mode == "daily":
        if not any(b.get("type") == "regime_brief" for b in blocks):
            raise ValueError("데일리 story_blocks에 01장 regime_brief 블록이 누락되었습니다.")
    elif mode == "weekly":
        preds = obj.get("weekly_predictions")
        if not isinstance(preds, list) or len(preds) < 1:
            raise ValueError("주간 리포트에 weekly_predictions가 누락되었습니다.")
        for idx, p in enumerate(preds):
            if not isinstance(p, dict) or not (p.get("target_symbol") or p.get("ticker")) or not p.get("claim"):
                raise ValueError("weekly_predictions 항목에 target_symbol(또는 ticker)과 claim이 필요합니다.")
            chk = p.get("check")
            if not isinstance(chk, dict) or not chk.get("type") or not chk.get("op") or "target" not in chk:
                raise ValueError(f"weekly_predictions[{idx}]에 자동 채점 칸 check(type·op·target)가 필요합니다.")
            if chk.get("op") in (">=", "<=") and chk.get("target") is None:
                raise ValueError(f"weekly_predictions[{idx}].check.target 숫자가 비어 있습니다.")
            if not p.get("deadline"):
                raise ValueError(f"weekly_predictions[{idx}]에 마감일(deadline)이 필요합니다.")


def strip_h2_section(text: str, heading_prefix: str) -> str:
    """마크다운에서 특정 '## <heading_prefix>'부터 다음 '## ' 제목 직전까지만 정확히 빼고 나머지는 보존해요."""
    pattern = re.compile(
        r"(?:\r?\n---\s*)?\r?\n" + re.escape(heading_prefix) + r"[^\n]*[\s\S]*?(?=\r?\n(?:---\s*\r?\n)?## |\Z)"
    )
    return pattern.sub("", text).rstrip()


WRITER_DAILY_ONLY_SECTIONS = (
    "## 풀 컨텍스트 심층 집필 원칙",
    "## 스트레스 테스트 · 박스 휩쏘",
    "## 16대 매크로 아틀라스 인용 규칙",
    "## 권장 탑다운 전개 리듬",
    "## Python 자료 따르기",
)


def load_writer_rules_for_mode(mode: str, path: str = None) -> str:
    """모드별(daily / weekly / quarterly)로 3_writer.md에서 자기 모드에 해당하는 ## 구간만 정확히 추출해요.
    - daily: 기존 9개 구간 그대로 (## 주간 모드 · ## 분기 전망 제외)
    - weekly: 기존 10개 구간 그대로 (## 분기 전망 제외)
    - quarterly: 공통 4개(문체와 정보 밀도, 문장 원칙, 핵심 집필 방식, 금지) + 분기 전용 1개만 유지
      (데일리·주간 전용 5개와 ## 주간 모드 제외)
    """
    raw = load_text(path or os.path.join(ROOT, ".agents", "agents", "3_writer.md"))
    if mode == "daily":
        out = strip_h2_section(raw, "## 주간 모드")
        out = strip_h2_section(out, "## 분기 전망")
        return out
    if mode == "weekly":
        return strip_h2_section(raw, "## 분기 전망")
    if mode == "quarterly":
        out = strip_h2_section(raw, "## 주간 모드")
        for prefix in WRITER_DAILY_ONLY_SECTIONS:
            out = strip_h2_section(out, prefix)
        return out
    return raw


def load_judge_rules_for_mode(mode: str, path: str = None) -> str:
    """모드별(daily / weekly / quarterly)로 2_judge.md에서 해당 구간만 추출해요."""
    raw = load_text(path or os.path.join(ROOT, ".agents", "agents", "2_judge.md"))
    if mode == "daily":
        out = strip_h2_section(raw, "## 주간 모드")
        out = strip_h2_section(out, "## 분기 전망")
        return out
    if mode == "weekly":
        return strip_h2_section(raw, "## 분기 전망")
    if mode == "quarterly":
        out = strip_h2_section(raw, "## 할 일")
        out = strip_h2_section(out, "## 주간 모드")
        return out
    return raw


def load_editor_rules(path: str = None) -> str:
    """분기 전망 v2.4 F3 편집장 지시문(.agents/agents/editor.md)을 불러와요."""
    return load_text(path or os.path.join(ROOT, ".agents", "agents", "editor.md"))


def load_figure_editor_rules(path: str = None) -> str:
    """분기 전망 v2.4 F4 그림 편집관 지시문(.agents/agents/figure_editor.md)을 불러와요."""
    return load_text(path or os.path.join(ROOT, ".agents", "agents", "figure_editor.md"))


def load_auditor_rules_for_mode(mode: str, path: str = None) -> str:
    """모드별(daily / weekly / quarterly)로 4_auditor.md에서 해당 구간만 추출해요."""
    raw = load_text(path or os.path.join(ROOT, ".agents", "agents", "4_auditor.md"))
    if mode == "daily":
        out = strip_h2_section(raw, "## 주간 모드")
        out = strip_h2_section(out, "## 분기 전망")
        return out
    if mode == "weekly":
        return strip_h2_section(raw, "## 분기 전망")
    if mode == "quarterly":
        out = strip_h2_section(raw, "## 검수 체크리스트")
        out = strip_h2_section(out, "## 주간 모드")
        return out
    return raw


def build_prompt(mode: str, context_path: str) -> str:
    writer_rules = load_writer_rules_for_mode(mode)
    constitution = load_text(os.path.join(ROOT, "docs", "01_constitution.md"))
    schema_doc = load_text(os.path.join(ROOT, "docs", "02_schema.md"))
    context_text = load_text(context_path)

    mode_task = (
        "오늘의 데일리 Curve Report 본문(`data/narr.json` 스키마)을 1턴에 완성하세요. "
        "반드시 `headline_reminder`, `thesis`(`headline` [40자 이내 1문장, 대시—·숫자 나열 금지], `headline_bullets` [정확히 3개, 각 45자 이내 핵심 수치·종목 불릿], `summary`, `changed_from_yesterday`, `narrative_pivot`), "
        "`macro_box`, `lines_today`(`WRITER_CONTEXT.lines_today`와 순서·종목·`line_ids` 일치, 비어 있으면 `[]`, 항목당 2~3문장으로 선 가격·거리% 대신 뜻만 작성), "
        "`story_blocks`(01장 `regime_brief`(`claim` 포함) + 02~04장 `heading`/`claim`/`paragraph`/`news_quote`/`macro_strip`/`chart_single`/`compare_chart`/`rel_bars`/`ratesens_table`/`data_table`/`stock_metrics`/`callout` — **`chart_grid` 절대 금지, 모든 차트는 전체 폭 `chart_single` 단독 사용**, 장마다 '주장 한두 문장 → 자료 → 그림이 보여 주는 것' 사슬), "
        "`portfolio_talk`, `closing`, `citations` 키를 정확히 갖추세요 (`line_summary`·`line_feedback`은 새 판에서 쓰지 않습니다)."
        if mode == "daily"
        else
        "이번 주 주간 Curve Report 본문(`data/weekly/<asof>.json` 스키마)을 1턴에 완성하세요. "
        "반드시 `asof`, `week_label`, `thesis`(`headline` [40자 이내 1문장, 대시—·숫자 나열 금지], `headline_bullets` [정확히 3개, 각 45자 이내 주간 핵심 수치 불릿], `summary`, `score_summary`, `narrative_pivot`), "
        "`story_blocks`(**`chart_grid` 절대 금지, 모든 차트는 전체 폭 `chart_single` 단독 순차 소환**: "
        "01장 한 주 결산(채점 표는 Python이 만들고 글은 '이번 주 시장이 우리 판단에 던진 질문' 1~2개를 해석으로 작성) → "
        "02장 초반 `NQ=F`·`ES=F` 각각 전체 폭 `chart_single` + 월~금 5거래일 휩쏘에서 금요일 종가로 귀결된 주간 국면 서술·자금 이동 지도·기관 리포트 원문·의도적 반론 사냥 및 반박 → "
        "03장 다음 주 전략 지도·일정표·스캐너 주목 종목별 전체 폭 `chart_single` + `stock_metrics` + `[차트 작업대]` 작도 기준선(지지·방어 박스 / 돌파 확인선 / 논리 철회선) 구체적 숫자 필수 제시), "
        "`weekly_predictions`(2~3개, 만기일 종가 한 번으로 판정할 수 있게 작성·'2거래일 연속' 금지, 구조화 필드 `id`/`claim`/`target_symbol`/`ticker`/`check:{type,op,target}`/`deadline`/`expires`/`prob`/`status`/`result`/`actual_value`/`graded_at`/`basis` 필수, 동일 종목·만기 중복 금지), `proposals`, `citations` 키를 정확히 갖추세요."
    )

    return f"""당신은 Curve Report의 단독 수석 집필가(Opus)입니다.
아래 헌법·집필 지침·스키마와 풀 컨텍스트 리서치 자료를 모두 직접 읽고, **판정관 요약을 단순 복붙하지 말고** `news` 원문·기관 리포트·16대 매크로·최근 10일 캔들(밑꼬리 휩쏘·수렴)·사용자 차트 작도 메모·직전 리포트 흐름을 유기적으로 엮어 기관 전략 리포트 수준의 깊은 FT 에디토리얼 문장으로 집필하세요.

[집필 임무]
{mode_task}

[출력 형식 — 절대 규칙]
- 설명 문장, 인사말, 마크다운 설명 없이 **오직 순수 JSON 객체(`{{ ... }}`) 하나만** 출력하세요.
- 모든 숫자는 반드시 아래 `WRITER_CONTEXT`에 실재하는 수치만 인용하고 새 숫자를 추측·계산하지 마세요.
- 쉬운 한국어 `"~요"`체, 한 문장에 숫자 최대 2개, 매수/매도 지시 금지, PER 평가 금지, 레드팀 경고에는 반드시 `invalidation_rule` 포함, 채점 20건 미만 `(표본 부족 · 참고용)` 병기, 이모지 금지.
- 문장 원칙(집필 지침 '문장 원칙'): 주어는 시장·돈·종목이에요. Python·판정관·장부·신호판·판독기·영문 상태 코드·내부 키(MAIN/SUB 등)를 주어나 근거로 쓰지 말고, "~로 둬요/적어요/판정됐어요" 같은 장부 동사 대신 판단으로 끝내세요. 숫자는 잣대(평소 대비 `vt_x30`·비중 `vt_share_pct`·기간 위치·SPY 대비)와 함께 쓰세요. 상태 이름(유지·강화·국면 배지)은 칩이 보여 주니 글은 이야기를 쓰세요. 독자를 '사용자'라고 부르지 마세요.
- 주장 사슬(집필 지침 '주장 사슬'): 장 첫머리는 `claim` 1~2문장, 주장마다 그 자리에서 증거 자료 하나, 자료 `caption`은 '그림이 보여 주는 주장' 1~2문장(선 목록·'Figure' 설명 금지), 문단은 4문장 안팎, 숫자가 많으면 문단 대신 자료로.
- `changed_from_yesterday`: `label`은 "어제 한 말, 오늘 시장의 답", `items` 최대 3개(판단이 바뀌었거나 굳어진 것만 해석 모양으로 쓰고, 해당 항목이 없으면 빈 배열 `[]`). "맞았어요·적중했어요·틀렸어요·오답이에요·고쳤어요·바로잡아요·정정해요" 및 "N건 중 M건·적중률" 낭독 금지. 자료 정정은 `housekeeping` 배열로만, `closing.prediction_note`는 Python이 자동 채우므로 글쓴이가 적지 마세요.
- `lines_today` (그어 둔 선을 쓰는 법): 독자는 가격과 거리를 칩과 차트로 이미 봅니다. 항목당 2~3문장, 숫자는 잣대와 함께 1개까지(선 가격·거리% 금지), 상태 이름·영문 코드·'기계 판정'·'사용자' 금지. 선 이름은 칩에 적힌 모양 그대로 쓰세요(매물대를 추세선이라 부르지 마세요). 역할 전환·수렴→발산·거래량 주의는 사람 말 이야기로 쓰고, 횡보 관점 선(view range)은 구간 안 움직임(아래 변이 받쳐 줌·위 변이 막아 줌·횡보가 끝나고 벗어남)을 이야기로 쓰되 구간 안 위치%·일수 숫자는 늘어놓지 말고, 지표 선은 `indicator_links`와 거시 판단을 함께 써서 호재/악재를 고정하지 마세요. `retired_levels`에 적힌 지운 시스템 기준선을 '그어 둔 선'처럼 쓰지 마세요.

================ [01. 헌법 (docs/01_constitution.md)] ================
{constitution}

================ [02. 집필 지침 (.agents/agents/3_writer.md)] ================
{writer_rules}

================ [03. 스키마 (docs/02_schema.md)] ================
{schema_doc}

================ [04. 풀 컨텍스트 리서치 패키지 ({os.path.basename(context_path)})] ================
{context_text}
"""


def invoke_claude_once(claude_bin: str, model: str, prompt: str, env: dict, timeout: int, isolated_no_tools: bool = False):
    # 필수 인자: --bare 절대 금지! 2026-12-14: --output-format json으로 usage(input/output/cache_read/cache_write) 추출
    # isolated_no_tools=True(E2 레드팀 등): --tools "" + 빈 임시 cwd로 저장소 파일 접근 원천 차단
    import tempfile
    sys_scripts = os.path.join(ROOT, "scripts")
    if sys_scripts not in sys.path:
        sys.path.insert(0, sys_scripts)
    import usage_tracker as ut

    cmd = [claude_bin, "-p", "--model", model, "--max-turns", "1", "--output-format", "json"]
    if isolated_no_tools:
        cmd.extend(["--tools", ""])
    t0 = time.time()
    if isolated_no_tools:
        with tempfile.TemporaryDirectory(prefix="cr_isolated_") as tmp_cwd:
            proc = subprocess.run(
                cmd,
                input=prompt,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                timeout=timeout,
                cwd=tmp_cwd,
            )
    else:
        proc = subprocess.run(
            cmd,
            input=prompt,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=timeout,
            cwd=ROOT,
        )
    elapsed = round(time.time() - t0, 1)
    body, usage = ut.extract_claude_json_envelope(proc.stdout or "")
    return proc.returncode, body, proc.stderr or "", elapsed, usage


# ================= 분기 전망(--mode quarterly): 5회 완전 분리 Opus 세션 + Python 병합 =================
# 앞 세션의 글·추론을 뒤 세션에 넘기지 않으며, Opus 실패 시 폴백(Sonnet/Neon) 없이 즉시 중단한다.

def _invoke_opus_quarterly_step(step_label: str, prompt: str, timeout: int, return_usage: bool = False, isolated_no_tools: bool = False):
    claude_bin = find_claude_cli()
    if not claude_bin:
        raise RuntimeError("Claude Code CLI(claude.cmd / claude)를 찾지 못했습니다. (분기 모드는 폴백 없음)")
    env = build_clean_env()
    iso_tag = ", isolated=--tools ''" if isolated_no_tools else ""
    print(f"  [분기 {step_label}] 별도 OS 프로세스 호출 (--model opus, prompt={len(prompt):,}자, timeout={timeout}s{iso_tag})...", flush=True)
    rc, out, err, elapsed, usage = invoke_claude_once(claude_bin, "opus", prompt, env, timeout, isolated_no_tools=isolated_no_tools)
    if rc != 0:
        msg = (err.strip() or out.strip() or f"exit={rc}")[:400]
        raise RuntimeError(f"[{step_label}] Opus 호출 실패 (rc={rc}, {elapsed}s): {msg}")
    parsed = extract_json_object(out)
    tok_note = f", tokens={(usage['input']+usage['output']+usage['cache_read']+usage['cache_write']):,}" if isinstance(usage, dict) else ""
    print(f"  [분기 {step_label}] OK ({elapsed}s{tok_note})")
    return (parsed, usage) if return_usage else parsed


def _build_quarterly_prompts_common():
    constitution = load_text(os.path.join(ROOT, "docs", "01_constitution.md"))
    schema_doc = load_text(os.path.join(ROOT, "docs", "02_schema.md"))
    facts_text = load_text(os.path.join(DATA_DIR, "quarterly_facts.json"))
    news_path = os.path.join(DATA_DIR, "quarterly_news.md")
    news_text = load_text(news_path) if os.path.exists(news_path) else "(quarterly_news.md 없음)"
    return constitution, schema_doc, facts_text, news_text


_CITE_ENTITY_ALIASES = [
    ("federal reserve", ["federal reserve", "연준", "fomc"]),
    ("bls_cpi", ["소비자물가", "cpi"]),
    ("bls_jobs", ["고용보고서", "employment situation", "비농업", "신규 고용"]),
    ("bea_gdp", ["bea", "경제분석국", "실질 gdp", "gdp"]),
    ("ism_mfg", ["제조업 pmi", "manufacturing pmi"]),
    ("ism_svc", ["서비스업 pmi", "services pmi"]),
    ("ism_both", ["제조업·서비스업 pmi", "ism"]),
    ("moodys", ["moody"]),
    ("fitch", ["fitch"]),
    ("sp_global", ["s&p global", "gpu 파이낸싱"]),
    ("broadcom", ["broadcom", "avgo", "브로드컴"]),
    ("palo_alto", ["palo alto", "panw", "팔로알토"]),
    ("fortinet", ["fortinet", "ftnt", "포티넷"]),
    ("crowdstrike", ["crowdstrike", "crwd", "크라우드스트라이크"]),
    ("applovin", ["applovin", "app"]),
    ("airbnb", ["airbnb", "abnb"]),
    ("palantir", ["palantir", "pltr"]),
    ("unity", ["unity"]),
    ("quanta", ["quanta", "pwr"]),
    ("nvidia", ["nvidia", "nvda", "엔비디아"]),
    ("amd", ["amd", "advanced micro"]),
    ("micron", ["micron", "마이크론"]),
    ("oracle", ["oracle", "오라클"]),
    ("procter_gamble", ["procter", "p&g", "프록터"]),
    ("coca_cola", ["coca-cola", "coca cola", "코카콜라"]),
    ("mckesson", ["mckesson", "맥케슨"]),
    ("cardinal_health", ["cardinal health", "카디널"]),
    ("anthropic", ["anthropic", "앤트로픽"]),
    ("factset", ["factset", "팩트셋"]),
    ("blackrock", ["blackrock", "블랙록"]),
    ("goldman", ["goldman"]),
    ("morgan_stanley", ["morgan stanley"]),
    ("jpmorgan", ["j.p. morgan", "jpmorgan", "jp모건"]),
    ("vanguard", ["vanguard", "뱅가드"]),
    ("schwab", ["schwab", "슈왑"]),
    ("bofa", ["bank of america", "bofa"]),
    ("fidelity", ["fidelity"]),
    ("ubs", ["ubs"]),
    ("iea", ["iea", "국제에너지기구", "원유 시장 보고서"]),
    ("treasury_fred", ["treasury", "재무부", "fred", "quarterly_facts"]),
    ("korea_export", ["산업통상자원부", "반도체 수출"]),
    ("us_house", ["연방 하원", "인허가 개혁법", "baaja", "적정비용"]),
    ("bis_export", ["상무부", "산업안보국", "bis", "임시 최종규칙", "원격 접속"]),
    ("ndaa_2027", ["국방수권법", "ndaa", "하원 군사위원회"]),
    ("gartner_idc", ["gartner", "idc"]),
]


def _citation_signature(c: dict) -> str:
    blob = f"{c.get('source', '')} {c.get('title', '')}".lower()
    # Specific split checks first (e.g. Micron vs Oracle vs Micron/Oracle, ISM mfg vs svc)
    has_mu = any(k in blob for k in ("micron", "마이크론"))
    has_orcl = any(k in blob for k in ("oracle", "오라클"))
    if has_mu and has_orcl:
        return "micron_oracle"
    if has_mu:
        return "micron"
    if has_orcl:
        return "oracle"
    has_mfg = "제조업" in blob or "manufacturing" in blob
    has_svc = "서비스업" in blob or "services" in blob
    if has_mfg and has_svc:
        return "ism_both"
    if has_mfg:
        return "ism_mfg"
    if has_svc:
        return "ism_svc"
    for key, kws in _CITE_ENTITY_ALIASES:
        if any(kw in blob for kw in kws):
            return key
    return re.sub(r"\s+", "", blob)[:48]


def _remap_footnotes_in_node(node, id_map: dict):
    if not id_map:
        return node
    if isinstance(node, str):
        def _rep(m):
            key = m.group(1)
            if key in id_map:
                return f"[{id_map[key]}]"
            try:
                old = int(key)
                return f"[{id_map[old]}]" if old in id_map else m.group(0)
            except Exception:
                return m.group(0)
        return re.sub(r"\[([A-Za-z0-9_-]+)\]", _rep, node)
    if isinstance(node, list):
        return [_remap_footnotes_in_node(x, id_map) for x in node]
    if isinstance(node, dict):
        out = {}
        is_filing = node.get("type") == "filing_excerpt"
        for k, v in node.items():
            if k in ("id", "symbol", "as_of_date", "type", "act"):
                out[k] = v
            elif k in ("evidence", "cite", "cites", "belief_cite", "outcome_cite", "citations", "primary_citation"):
                if isinstance(v, (int, str)) and v in id_map:
                    out[k] = id_map[v]
                elif isinstance(v, list):
                    out[k] = [id_map[x] if (isinstance(x, (int, str)) and x in id_map) else _remap_footnotes_in_node(x, id_map) for x in v]
                else:
                    out[k] = _remap_footnotes_in_node(v, id_map)
            elif is_filing and k == "rows" and isinstance(v, list):
                new_rows = []
                for row in v:
                    if isinstance(row, list) and len(row) > 3:
                        nr = list(row)
                        c4 = nr[3]
                        if isinstance(c4, (int, str)) and c4 in id_map:
                            nr[3] = id_map[c4]
                        elif isinstance(c4, list):
                            nr[3] = [id_map[x] if (isinstance(x, (int, str)) and x in id_map) else x for x in c4]
                        new_rows.append(nr)
                    else:
                        new_rows.append(_remap_footnotes_in_node(row, id_map))
                out[k] = new_rows
            else:
                out[k] = _remap_footnotes_in_node(v, id_map)
        return out
    return node


def _normalize_story_blocks(blocks: list, facts_doc: dict = None) -> list:
    """Opus가 생성한 보조 블록 타입(act_header/subheading/table/axis_compare/market_vs_evidence/top_layer_rel_table/axis_card/axis_split/thermometers/thermometer_list/condition_table/obituary/premortem/probability_compare/list/playbook_overview 등)을
    report.js renderBlock()이 100% 렌더링하는 표준 블록(heading/paragraph/data_table/chart_single/callout/news_quote/macro_strip)으로 정규화."""
    out = []
    for b in (blocks or []):
        if not isinstance(b, dict):
            continue
        bt = b.get("type")
        if bt == "heading":
            nb = dict(b)
            txt = str(nb.get("text") or "")
            m_act = re.match(r"^0?([0-6])막\s*[.·:\-—]\s*(.+)$", txt)
            if m_act:
                nb["kicker"] = f"0{m_act.group(1)}"
                nb["text"] = m_act.group(2).strip()
            elif not nb.get("kicker") and nb.get("act") and nb.get("level") == 1:
                nb["kicker"] = str(nb["act"]).zfill(2)
            for junk in ("act", "level", "order"):
                nb.pop(junk, None)
            out.append(nb)
        elif bt == "data_table":
            nb = dict(b)
            nb.setdefault("kind", "custom")
            for junk in ("act", "order"):
                nb.pop(junk, None)
            out.append(nb)
        elif bt == "paragraph":
            if b.get("title"):
                out.append({"type": "heading", "text": str(b["title"])})
            nb = {"type": "paragraph", "text": b.get("text") or ""}
            if b.get("bridge"):
                nb["bridge"] = True
            out.append(nb)
        elif bt == "macro_strip":
            nb = dict(b)
            if not nb.get("caption") and nb.get("note"):
                nb["caption"] = nb["note"]
            if not nb.get("ids"):
                nb["ids"] = list(nb.get("supporting_ids") or []) + list(nb.get("dissenting_ids") or [])
            for junk in ("act", "order", "note", "supporting_ids", "dissenting_ids"):
                nb.pop(junk, None)
            out.append(nb)
        elif bt == "callout":
            nb = dict(b)
            if not nb.get("variant"):
                tone = str(nb.get("tone") or "").lower()
                nb["variant"] = "counterview" if tone == "neutral" else "redteam"
            for junk in ("act", "order", "tone", "tag", "citations"):
                nb.pop(junk, None)
            out.append(nb)
        elif bt in (
            "news_quote", "stock_metrics", "claim", "compare_chart", "rel_bars", "ratesens_table",
            "quarter_strip", "leadership_heatmap", "belief_vs_outcome", "earnings_track",
            "causal_chain", "cash_clock", "supply_map", "reaction_map", "est_vs_price",
            "filing_excerpt", "scenario_map", "threshold_gauge", "quarter_calendar",
            "event_table", "rule_line",
        ):
            nb = dict(b)
            if bt == "news_quote" and nb.get("quote") and not nb.get("bullets"):
                nb["bullets"] = [str(nb.pop("quote"))]
            for junk in ("act", "order"):
                nb.pop(junk, None)
            out.append(nb)
        elif bt == "chart_single":
            nb = dict(b)
            if not nb.get("symbol") and nb.get("ticker"):
                nb["symbol"] = nb["ticker"]
            if not nb.get("annotations"):
                raw_lines = nb.get("lines") or nb.get("ref_lines") or nb.get("overlays") or []
                anns = []
                for ln in raw_lines:
                    if isinstance(ln, dict):
                        px = ln.get("price") if ln.get("price") is not None else (ln.get("level") if ln.get("level") is not None else ln.get("value"))
                        if px is not None:
                            anns.append({"kind": "hline", "price": px, "label": ln.get("label", ""), "tone": "accent"})
                nb["annotations"] = anns
            for junk in ("ticker", "lines", "ref_lines", "overlays", "width", "layout", "act", "order"):
                nb.pop(junk, None)
            out.append(nb)
        elif bt == "act_header":
            out.append({"type": "heading", "kicker": str(b.get("act") or b.get("kicker") or ""), "text": b.get("title") or b.get("text") or ""})
            if b.get("subtitle"):
                out.append({"type": "paragraph", "text": b["subtitle"]})
        elif bt == "subheading":
            out.append({"type": "heading", "text": b.get("text") or b.get("title") or ""})
        elif bt == "table":
            out.append({
                "type": "data_table", "kind": "custom",
                "title": b.get("title") or "",
                "caption": b.get("caption") or b.get("note") or "",
                "columns": b.get("columns") or [],
                "rows": b.get("rows") or [],
            })
        elif bt == "playbook_overview":
            rows = []
            for it in (b.get("items") or []):
                if isinstance(it, dict):
                    rows.append([
                        f"{it.get('id', '')} ({it.get('state', '')})",
                        f"{it.get('probability', '')}%",
                        it.get("title", ""),
                        it.get("summary", ""),
                    ])
            out.append({
                "type": "data_table", "kind": "custom",
                "title": b.get("title") or "세 갈래 플레이북 개요",
                "columns": ["플레이북", "확률", "제목", "핵심 요약"],
                "rows": rows,
            })
        elif bt in ("axis_compare", "market_vs_evidence"):
            axes_items = b.get("axes") if isinstance(b.get("axes"), list) else [b]
            for ax in axes_items:
                if not isinstance(ax, dict):
                    continue
                lbl = ax.get("axis_label") or ax.get("axis") or "핵심 축"
                out.append({
                    "type": "data_table", "kind": "custom",
                    "title": f"{lbl} — 시장이 믿는 것 vs 우리의 근거 vs 시장이 맞다면",
                    "columns": ["구분", "내용"],
                    "rows": [
                        ["시장이 믿는 것", ax.get("market_believes", "")],
                        ["우리의 근거", ax.get("our_evidence", "")],
                        ["시장이 맞다면", ax.get("if_market_right", "")],
                    ],
                })
        elif bt == "top_layer_rel_table":
            raw_etf = (facts_doc or {}).get("top_layer_etf_rel") or {}
            if isinstance(raw_etf, dict) and isinstance(raw_etf.get("rows"), list):
                etf_map = {str(r.get("symbol")): r for r in raw_etf["rows"] if isinstance(r, dict) and r.get("symbol")}
            elif isinstance(raw_etf, list):
                etf_map = {str(r.get("symbol")): r for r in raw_etf if isinstance(r, dict) and r.get("symbol")}
            else:
                etf_map = raw_etf if isinstance(raw_etf, dict) else {}
            syms = b.get("symbols") or list(etf_map.keys())
            rows = []
            for sym in syms:
                rec = etf_map.get(sym) or {}
                def _fmt_pp(v):
                    return "-" if v is None else f"{v:+.2f}%p"
                rows.append([
                    sym,
                    rec.get("label") or rec.get("name") or "",
                    _fmt_pp(rec.get("ex_spy_1m")),
                    _fmt_pp(rec.get("ex_spy_3m")),
                    _fmt_pp(rec.get("ex_spy_6m")),
                    _fmt_pp(rec.get("ex_spy_1y")),
                ])
            out.append({
                "type": "data_table", "kind": "custom",
                "title": b.get("title") or "최상위 섹터 · 스타일 ETF 상대수익표 (SPY 대비 %p)",
                "caption": b.get("caption") or "",
                "columns": ["ETF", "구분", "1M", "3M", "6M", "1Y"],
                "rows": rows,
            })
        elif bt == "axis_card":
            side = str(b.get("side") or b.get("stance") or "").strip()
            name = str(b.get("name") or b.get("title") or "").strip()
            basket = [str(x) for x in (b.get("basket") or []) if x]
            head_txt = f"{name} ({' · '.join(basket)})" if basket else name
            if head_txt:
                h_blk = {"type": "heading", "text": head_txt}
                if side:
                    h_blk["kicker"] = f"{side} 축" if not side.endswith("축") else side
                out.append(h_blk)
            if b.get("text"):
                out.append({"type": "paragraph", "text": b["text"]})
        elif bt == "axis_split":
            rows = []
            for x in (b.get("beneficiary_axes") or []):
                rows.append(["수혜 축", str(x)])
            for x in (b.get("vulnerable_axes") or []):
                rows.append(["취약 · 회피 축", str(x)])
            out.append({
                "type": "data_table", "kind": "custom",
                "title": "BASE 수혜 축 vs 취약 축 구분",
                "caption": b.get("caption") or "",
                "columns": ["구분", "축"],
                "rows": rows,
            })
        elif bt in ("thermometers", "thermometer_list"):
            items = [it for it in (b.get("items") or []) if isinstance(it, dict)]
            has_val = any(it.get("value") for it in items)
            rows = []
            for it in items:
                if has_val:
                    rows.append([it.get("ticker", ""), it.get("value", ""), it.get("note", "")])
                else:
                    rows.append([it.get("ticker", ""), it.get("note", "")])
            pb_lbl = b.get("playbook") or b.get("playbook_id") or ""
            out.append({
                "type": "data_table", "kind": "custom",
                "title": b.get("title") or f"{pb_lbl} 핵심 온도계 (관찰 편입 권한 없음)".strip(),
                "columns": ["종목/지표", "현재값", "측정 대상 및 판독 기준"] if has_val else ["종목/지표", "측정 대상 및 판독 기준"],
                "rows": rows,
            })
        elif bt == "condition_table":
            rows = []
            for r in (b.get("rows") or []):
                if isinstance(r, dict):
                    rows.append([str(r.get("kind", "")), str(r.get("id", "")), str(r.get("text", ""))])
                elif isinstance(r, list):
                    rows.append([str(x) for x in r])
            out.append({
                "type": "data_table", "kind": "custom",
                "title": b.get("title") or f"{b.get('playbook_id', '')} 조건표".strip(),
                "columns": b.get("columns") or ["구분", "ID", "조건"],
                "rows": rows,
            })
        elif bt == "obituary":
            if b.get("title"):
                out.append({"type": "heading", "text": str(b["title"])})
            if b.get("intro"):
                out.append({"type": "paragraph", "text": str(b["intro"])})
            items = b.get("items") or []
            if items:
                rows = []
                for it in items:
                    if isinstance(it, dict):
                        rows.append([str(it.get("id", "")), str(it.get("text", ""))])
                    else:
                        rows.append(["", str(it)])
                out.append({
                    "type": "data_table", "kind": "custom",
                    "title": "즉시 종료 선언 조건",
                    "columns": ["조건 ID", "종료 선언 내용"],
                    "rows": rows,
                })
            if b.get("closing"):
                out.append({"type": "paragraph", "text": str(b["closing"])})
        elif bt == "premortem":
            if b.get("title"):
                out.append({"type": "heading", "text": str(b["title"])})
            for para in (b.get("paragraphs") or []):
                if para:
                    out.append({"type": "paragraph", "text": str(para)})
        elif bt == "probability_compare":
            if b.get("title"):
                out.append({"type": "heading", "text": str(b["title"])})
            fin = b.get("final") or {}
            rt = b.get("redteam") or {}
            rows = []
            for pid in ("BASE", "PIVOT", "STRESS"):
                fv = fin.get(pid)
                rv = rt.get(pid)
                gap = f"{fv - rv:+d}%p" if isinstance(fv, (int, float)) and isinstance(rv, (int, float)) else "-"
                rows.append([pid, f"{fv}%" if fv is not None else "-", f"{rv}%" if rv is not None else "-", gap])
            out.append({
                "type": "data_table", "kind": "custom",
                "title": "최종 확률 vs 레드팀 추정",
                "columns": ["플레이북", "최종 확률", "레드팀 추정", "차이"],
                "rows": rows,
            })
            if b.get("text"):
                out.append({"type": "paragraph", "text": str(b["text"])})
        elif bt == "milestone_ref":
            if b.get("text"):
                out.append({"type": "paragraph", "text": b["text"]})
        elif bt == "list":
            items = b.get("items") or []
            rows = [[str(i + 1), str(x)] for i, x in enumerate(items)]
            out.append({
                "type": "data_table", "kind": "custom",
                "title": b.get("title") or "핵심 점검 목록",
                "columns": ["#", "내용"],
                "rows": rows,
            })
        else:
            if b.get("text"):
                out.append({"type": "paragraph", "text": b["text"]})
    return out


def merge_quarterly_outputs(quarter: str, facts_doc: dict, judge_final: dict, redteam_doc: dict, acts_1_3: dict, acts_4_5: dict, prev_quarter_scorecard: dict = None) -> dict:
    """Python 병합: 00막 + 01~03막 + 04~05막 + 06막(기계 조건표·감시선 제안) + citations 통합·각주 전수 재매핑 + 블록 표준화."""
    playbooks = judge_final.get("playbooks") or []
    macro_snap = facts_doc.get("macro_regime_snapshot") or {}

    # 1) citations 통합 & 3a / 3b 각각의 old_id -> canonical_id 매핑 생성
    clean_cites = []
    sig_to_id = {}

    def _register_cite(c: dict) -> int:
        sig = _citation_signature(c)
        if sig in sig_to_id:
            return sig_to_id[sig]
        # 앞 막에 합본 출처(ism_both / micron_oracle)가 이미 있으면 세부 출처를 합본 ID로 통합
        if sig in ("ism_mfg", "ism_svc") and "ism_both" in sig_to_id:
            return sig_to_id["ism_both"]
        if sig == "micron" and "micron_oracle" in sig_to_id:
            return sig_to_id["micron_oracle"]
        new_id = len(clean_cites) + 1
        entry = dict(c)
        entry["id"] = new_id
        # citations 스키마 통일 (grade: "1차"|"기관"|"언론", tier: 1|2)
        raw_g = str(entry.get("grade") or entry.get("tier") or "1차").strip()
        if "기관" in raw_g:
            entry["grade"] = "기관"
            entry["tier"] = 1
        elif "언론" in raw_g or raw_g == "2":
            entry["grade"] = "언론"
            entry["tier"] = 2
        else:
            entry["grade"] = "1차"
            entry["tier"] = 1
        clean_cites.append(entry)
        sig_to_id[sig] = new_id
        return new_id

    map_judge = {}
    for idx, c in enumerate((judge_final or {}).get("citations") or [], start=1):
        if isinstance(c, dict):
            old_id = int(c.get("id") or idx)
            map_judge[old_id] = _register_cite(c)

    map_3a = {}
    for idx, c in enumerate((acts_1_3 or {}).get("citations") or [], start=1):
        if isinstance(c, dict):
            old_id = int(c.get("id") or idx)
            map_3a[old_id] = _register_cite(c)

    map_3b = {}
    for idx, c in enumerate((acts_4_5 or {}).get("citations") or [], start=1):
        if isinstance(c, dict):
            old_id = int(c.get("id") or idx)
            map_3b[old_id] = _register_cite(c)

    playbooks = _remap_footnotes_in_node(playbooks, map_judge or map_3a)

    # 1-B) 각 플레이북 kill_switch.auto 대상(예: VIX)이 thermometers에 누락됐으면 자동 동기화
    for pb in playbooks:
        ths = pb.setdefault("thermometers", [])
        th_tks = {str(x.get("ticker", "")).upper() for x in ths if isinstance(x, dict)}
        for ac in ((pb.get("kill_switch") or {}).get("auto") or []):
            tgt = str(ac.get("target") or "").upper()
            if tgt and tgt not in th_tks:
                ths.append({
                    "ticker": ac["target"],
                    "axis_id": "MACRO_CREDIT",
                    "note": f"자동 킬 기준({ac.get('id', '')}): 종가 {ac.get('level')} {'위' if ac.get('direction') == 'above' else '아래'} {ac.get('days')}거래일 연속 마감 시 {pb.get('id')}를 중단해요.",
                })
                th_tks.add(tgt)

    blocks_3a = _normalize_story_blocks(_remap_footnotes_in_node((acts_1_3 or {}).get("story_blocks") or [], map_3a), facts_doc=facts_doc)
    blocks_3b = _normalize_story_blocks(_remap_footnotes_in_node((acts_4_5 or {}).get("story_blocks") or [], map_3b), facts_doc=facts_doc)

    # 00막 · 지난 분기 채점 (Python 생성)
    act00 = [
        {"type": "heading", "kicker": "00", "text": "지난 분기 채점"},
    ]
    if not prev_quarter_scorecard:
        act00.append({"type": "paragraph", "text": "채점할 지난 분기 없음 (분기 전망 1호예요)."})
    else:
        act00.append({
            "type": "data_table",
            "kind": "custom",
            "title": f"지난 분기({prev_quarter_scorecard.get('quarter', '')}) 채점 결산",
            "columns": ["구분", "내용", "결과"],
            "rows": prev_quarter_scorecard.get("rows") or [],
        })
        if prev_quarter_scorecard.get("interpretation"):
            act00.append({"type": "paragraph", "text": prev_quarter_scorecard["interpretation"]})

    # 06막 · 추적 장치 (Python 생성: 가격 킬 + 자동 킬 + 승격 + 검증 숫자 전부 포함)
    cond_rows = []
    for pb in playbooks:
        pid = pb.get("id", "")
        for c in (pb.get("kill_switch") or {}).get("price") or []:
            cond_rows.append([pid, "가격 킬", c.get("id", ""), f"{c.get('target')} {c.get('direction')} {c.get('level')} ({c.get('days')}일)", c.get("expires", "")])
        for c in (pb.get("kill_switch") or {}).get("auto") or []:
            cond_rows.append([pid, "자동 킬", c.get("id", ""), f"{c.get('target')} {c.get('direction')} {c.get('level')} ({c.get('days')}일)", c.get("expires", "")])
        for c in (pb.get("activation_trigger") or {}).get("auto") or []:
            cond_rows.append([pid, "승격 조건", c.get("id", ""), f"{c.get('target')} {c.get('direction')} {c.get('level')} ({c.get('days')}일)", c.get("expires", "")])
        for c in (pb.get("milestones") or {}).get("auto") or []:
            cond_rows.append([pid, f"검증({c.get('horizon', '3M')})", c.get("id", ""), f"{c.get('target')} {c.get('direction')} {c.get('level')} ({c.get('days')}일)", c.get("expires", "")])

    act06 = [
        {"type": "heading", "kicker": "06", "text": "추적 장치 — 장부 조건과 차트 감시선 제안"},
        {
            "type": "data_table",
            "kind": "custom",
            "title": "장부에 등록할 기계 조건 목록 (Python 생성)",
            "caption": "승인·잠금 뒤 매일 Python이 종가로 자동 판정해요.",
            "columns": ["플레이북", "종류", "ID", "조건 (종가 기준)", "만기"],
            "rows": cond_rows,
        },
    ]

    story_blocks = act00 + blocks_3a + blocks_3b + act06

    # 실제 본문 + 플레이북에서 인용된 번호만 깔끔히 유지 (고아 출처 제거 + 양쪽 동시 재매핑)
    used_ids = set(int(m) for m in re.findall(r"\[(\d+)\]", json.dumps(story_blocks, ensure_ascii=False)))
    used_ids.update(int(m) for m in re.findall(r"\[(\d+)\]", json.dumps(playbooks, ensure_ascii=False)))
    for pb in playbooks:
        for ax in (pb.get("long_axes") or []):
            for ev in (ax.get("evidence") or []):
                if isinstance(ev, int):
                    used_ids.add(ev)
    if used_ids:
        final_cites = []
        compact_map = {}
        for c in clean_cites:
            if c["id"] in used_ids:
                nid = len(final_cites) + 1
                compact_map[c["id"]] = nid
                nc = dict(c)
                nc["id"] = nid
                final_cites.append(nc)
        story_blocks = _remap_footnotes_in_node(story_blocks, compact_map)
        playbooks = _remap_footnotes_in_node(playbooks, compact_map)
        clean_cites = final_cites

    meta = dict(judge_final.get("meta") or {})
    meta.setdefault("quarter", quarter)
    if "published_at" not in meta:
        meta["published_at"] = None if meta.get("status", "draft") == "draft" else (facts_doc.get("market_date") or dt.date.today().isoformat())
    meta.setdefault("draft_asof", facts_doc.get("market_date") or dt.date.today().isoformat())
    meta.setdefault("revision", "v1")
    meta.setdefault("status", "draft")
    meta.setdefault("title", f"{quarter} 분기 전망")
    meta.setdefault("subtitle", "")
    meta.setdefault("lock_sha256", None)
    meta.setdefault("superseded", [])

    return {
        "meta": meta,
        "macro_regime_snapshot": macro_snap,
        "playbooks": playbooks,
        "redteam_estimate": (redteam_doc or {}).get("redteam_estimate") or judge_final.get("redteam_estimate") or {},
        "story_blocks": story_blocks,
        "watchlist_suggestions": judge_final.get("watchlist_suggestions") or (acts_4_5 or {}).get("watchlist_suggestions") or [],
        "citations": clean_cites,
        "writer_model": "opus",
        "writer_generated_at": dt.datetime.now().isoformat(timespec="seconds"),
    }


def _snapshot_playbook_core(doc: dict) -> dict:
    """개정 기계 비교용 핵심 칸 스냅샷(probability, premise_tags/core_tags, long_axes[].basket, kill_switch, activation_trigger, milestones, EVENT expect)."""
    snap = {}
    for pb in (doc.get("playbooks") or []):
        pid = pb.get("id")
        if not pid:
            continue
        snap[f"{pid}.probability"] = pb.get("probability")
        mp = pb.get("macro_premise") or {}
        pt = mp.get("premise_tags") or {}
        for tk in ("rates", "credit", "ai_capex", "earnings", "liquidity"):
            snap[f"{pid}.premise_tags.{tk}"] = pt.get(tk)
        if "core_tags" in mp or pid == "BASE":
            snap[f"{pid}.core_tags"] = sorted(mp.get("core_tags") or [])
        axes_map = {}
        for ax in (pb.get("long_axes") or []):
            if isinstance(ax, dict) and ax.get("axis_id"):
                axes_map[ax["axis_id"]] = list(ax.get("basket") or [])
        for aid, bsk in sorted(axes_map.items()):
            snap[f"{pid}.long_axes.{aid}.basket"] = bsk

        def _norm_cond(c):
            return {k: c.get(k) for k in ("target", "level", "direction", "basis", "days", "expires", "grade_rule", "horizon") if k in c}

        ks = pb.get("kill_switch") or {}
        for sub in ("price", "auto"):
            for c in (ks.get(sub) or []):
                if isinstance(c, dict) and c.get("id"):
                    snap[f"{pid}.kill_switch.{sub}.{c['id']}"] = _norm_cond(c)
        for ev in (ks.get("event") or []):
            if isinstance(ev, dict) and ev.get("id"):
                snap[f"{pid}.kill_switch.event.{ev['id']}.expect"] = ev.get("expect")

        at = pb.get("activation_trigger") or {}
        if at.get("auto") or "combine" in at:
            snap[f"{pid}.activation_trigger.combine"] = at.get("combine")
        for c in (at.get("auto") or []):
            if isinstance(c, dict) and c.get("id"):
                snap[f"{pid}.activation_trigger.auto.{c['id']}"] = _norm_cond(c)
        for ev in (at.get("event") or []):
            if isinstance(ev, dict) and ev.get("id"):
                snap[f"{pid}.activation_trigger.event.{ev['id']}.expect"] = ev.get("expect")

        ms = pb.get("milestones") or {}
        for c in (ms.get("auto") or []):
            if isinstance(c, dict) and c.get("id"):
                snap[f"{pid}.milestones.auto.{c['id']}"] = _norm_cond(c)
        for ev in (ms.get("event") or []):
            if isinstance(ev, dict) and ev.get("id"):
                snap[f"{pid}.milestones.event.{ev['id']}.expect"] = ev.get("expect")
    return snap


def compare_quarterly_revision(base_doc: dict, new_doc: dict, allowed_keys=None) -> dict:
    """개정 입력 초안과 새 2c 결과의 핵심 칸을 기계 비교해요. 요청 목록(allowed_keys)에 없는 변경이 있으면 passed=False."""
    before = _snapshot_playbook_core(base_doc)
    after = _snapshot_playbook_core(new_doc)
    allowed = set(allowed_keys or [])
    all_keys = sorted(set(before.keys()) | set(after.keys()))

    actual_changes = []
    unrequested_changes = []
    for k in all_keys:
        bval = before.get(k, "__MISSING__")
        aval = after.get(k, "__MISSING__")
        if bval != aval:
            is_req = k in allowed
            rec = {
                "key": k,
                "before": None if bval == "__MISSING__" else bval,
                "after": None if aval == "__MISSING__" else aval,
                "requested": is_req,
            }
            actual_changes.append(rec)
            if not is_req:
                unrequested_changes.append(rec)

    actual_keys = {c["key"] for c in actual_changes}
    unchanged_requested = sorted(allowed - actual_keys)
    return {
        "passed": len(unrequested_changes) == 0,
        "requested_keys": sorted(allowed),
        "actual_changes": actual_changes,
        "unrequested_changes": unrequested_changes,
        "unchanged_requested": unchanged_requested,
    }


def _build_quarterly_guardrails(facts_doc: dict) -> str:
    stale_lines = []
    for it in ((facts_doc.get("macro_regime_snapshot") or {}).get("items") or []):
        if it.get("is_stale"):
            stale_lines.append(f"  - {it.get('id')} ({it.get('name')}): {it.get('value')}{it.get('unit') or ''} ({it.get('as_of_date')} 기준 — 반드시 날짜 꼬리표 병기, '오늘·하루 새·당일·금요일' 같은 당일 단어 금지)")
    stale_txt = "\n".join(stale_lines) if stale_lines else "  (없음)"
    return f"""[Python Q1~Q6 하드 블록 필수 규칙 — 하나라도 어기면 자동 불합격]
1. Q1 구조:
   - playbooks는 정확히 3개: id="BASE"(role="MAIN", state="ACTIVE"), id="PIVOT"(role="PIVOT", state="STANDBY"), id="STRESS"(role="STRESS", state="ALERT").
   - 세 플레이북 probability 합 = 정확히 100. ACTIVE는 최대 1개.
   - 모든 플레이북에 kill_switch.price 최소 1개, milestones.auto 1~2개 필수.
   - 모든 기계 조건(kill_switch.price/auto, activation_trigger.auto, milestones.auto)은 반드시 8개 칸 완비:
     {{"id": "...", "target": "종목/ETF/BAMLH0A0HYM2/US02Y/VIX/axis_id", "level": 숫자, "direction": "above"|"below", "basis": "close", "days": 1이상정수, "expires": "YYYY-MM-DD", "grade_rule": "hold_until_expiry"|"touch_by_expiry"|"close_at_expiry"}}
     (milestones.auto에는 "horizon": "1M"|"3M"|"6M" 추가; 바구니 axis_id 대상은 발행일 대비 SPY 초과수익 중앙값 %p 단위)
   - activation_trigger.auto가 1개 이상이면 반드시 activation_trigger.combine("all" 또는 "any") 칸 필수.
   - 모든 EVENT_METRIC(milestones.event 등)은 {{"id", "what", "source_type"("실적 발표"|"가이던스"|"10-Q/10-K"|"연준"|"정부 통계"|"신용평가"), "check_by": "YYYY-MM-DD", "horizon": "1M"|"3M"|"6M", "unit": "...", "expect": {{"BASE": [하한, 상한], ...}}}} 형식 필수.
   - EVENT_METRIC.expect의 플레이북 구간은 반열린 구간 [하한, 상한)(하한 < 상한, 외곽 열린 경계 null 허용)으로 서로 절대 겹치지 않아야 함!
   - 'ACTIONABLE' / 'actionable' 키 이름은 JSON 어디에도 절대 만들지 마세요(종목 역할은 thermometers[]만 허용).
2. Q2 날짜 (stale 지표 목록):
{stale_txt}
   - NQ=F·ES=F 가격 숫자는 본문에 절대 쓰지 마세요(futures_snapshot 참고 전용).
3. Q3 상대수익 (기간 확장):
   - 문장에서 '버텼/버틴/선방/방어/주도/강했/앞섰' 표현을 쓰는 업종·종목·바구니는 그 문장이 말하는 기간(명시 없으면 1M)의 SPY 초과수익(ex_spy_1m/3m/6m/1y)이 반드시 0보다 커야 합니다.
   - ex_spy가 0 이하인 업종·종목·바구니에는 위 표현을 절대 쓰지 마세요.
4. Q4 금지 표현:
   - '싸다/싸게/저평가/고평가/비싸다/밸류 매력/밸류 부담/착각' 및 매매 지시('매수하세요/담으세요/팔아라/비중 늘리세요' 등) 전면 금지 (news_quote 원문 인용만 예외).
   - 문체는 쉬운 한국어 "~요"체, 이모지 금지, chart_grid 금지(차트는 chart_single 단독).
5. Q5 전제 분리 (고정 열거값만 사용):
   - rates: HIGHER_FOR_LONGER | REFLATION | HAWKISH_TIGHTENING | INFLATION_REACCEL | DISINFLATION_CUTS | RECESSION_EASING | DOVISH_PIVOT | RATE_PLUNGE | NEUTRAL_HOLD
   - credit: TIGHT_BENIGN | STRESS_WIDENING | CRUNCH_FREEZE | HEALING_NARROWING
   - ai_capex: ACCEL_BROAD | SELECTIVE_EARNERS | PLATEAU_DIGEST | CONTRACTION_CUT
   - earnings: BROAD_ACCEL | BIFURCATED_K | MARGIN_SQUEEZE | RECESSION_DROP
   - liquidity: EXPANDING | NEUTRAL_FLAT | DRAINING | EMERGENCY_INJECT
   - BASE는 core_tags로 위 5개 키 중 1~2개 지정. PIVOT과 STRESS는 각각 BASE의 core_tags 중 최소 1개에서 다른 값을 가져야 합니다.
6. target 선택 주의:
   - 기계 조건 target은 반드시 quarterly_facts.json의 ticker_rel_perf 또는 top_layer_etf_rel에 실재하는 심볼(예: BAMLH0A0HYM2, SMH, IGV, PANW, US02Y, US10Y, VIX, RSP, IWM, XLP 등)이나 long_axes의 axis_id를 쓰세요.
   - long_axes[].basket의 모든 종목은 해당 축의 evidence[]에 1차 등급(실적 발표·가이던스·10-Q/10-K) 출처가 1개 이상 있어야 하며, 서로 다른 플레이북 바구니에 같은 종목이 중복되면 불합격입니다."""


def run_quarterly_pipeline(
    quarter: str,
    timeout: int,
    output_path: str,
    steps_filter=None,
    fix_feedback: str = None,
    revise_base_path: str = None,
    allowed_changes_path: str = None,
):
    """5회 완전 분리 Opus 세션(2a → 2b → 2c → 3a → 3b) + Python 병합. 폴백 없음.
    개정 모드(revise_base_path 지정 시): 2c 입력을 2a 초안이 아닌 기존 완성 초안으로 삼고,
    기계 비교(compare_quarterly_revision)에서 요청 외 변경이 1건이라도 있으면 병합하지 않고 중단해요."""
    constitution, schema_doc, facts_text, news_text = _build_quarterly_prompts_common()
    facts_doc = json.loads(facts_text)
    guardrails = _build_quarterly_guardrails(facts_doc)
    steps = set(steps_filter) if steps_filter else {"2a", "2b", "2c", "3a", "3b", "merge"}
    fb_block = f"\n\n[요청된 수정 · 결정 사항 — 아래 항목만 정확히 반영하고 요청하지 않은 값은 바꾸지 마세요]\n{fix_feedback}\n" if fix_feedback else ""

    revise_base_doc = load_json(revise_base_path, None) if (revise_base_path and os.path.exists(revise_base_path)) else None
    allowed_keys = None
    if allowed_changes_path and os.path.exists(allowed_changes_path):
        ac_doc = load_json(allowed_changes_path, None)
        if isinstance(ac_doc, list):
            allowed_keys = ac_doc
        elif isinstance(ac_doc, dict):
            allowed_keys = ac_doc.get("allowed_keys") or ac_doc.get("requested_keys") or []

    judge_draft_path = os.path.join(DATA_DIR, "quarterly_stage_2a.json")
    judge_final_path = os.path.join(DATA_DIR, "quarterly_judge.json")
    redteam_path = os.path.join(DATA_DIR, "quarterly_redteam.json")
    s3a_path = os.path.join(DATA_DIR, "quarterly_stage_3a.json")
    s3b_path = os.path.join(DATA_DIR, "quarterly_stage_3b.json")
    rev_diff_path = os.path.join(DATA_DIR, "quarterly_revision_diff.json")

    # 2a 판정 (Opus A): facts + news → quarterly_judge 초안
    if "2a" in steps:
        p_2a = f"""당신은 Curve Report 분기 전망 2a 판정관(Opus A)입니다.
오직 순수 JSON 객체 하나만 출력하세요. 설명 문장이나 코드펜스 외 텍스트를 쓰지 마세요.
필수 최상위 키:
- meta: {{quarter: "{quarter}", published_at: "{facts_doc.get('market_date', '2026-12-11')}", revision: "v1", status: "draft", title: "...", subtitle: "..."}}
- playbooks: [BASE(전체 상세), PIVOT(뼈대), STRESS(뼈대)] — 확률 합 100, 스키마·Q1~Q5 엄수
- base_premises: {{premise_tags: {{...}}, core_tags: [...], core_claims: ["핵심 주장 3~5개"]}}
- watchlist_suggestions: [{{ticker, role, level, reason}}] (감시선 제안 목록만, 4~6건)

{guardrails}{fb_block}
[헌법]\n{constitution}\n\n[스키마]\n{schema_doc}\n\n[quarterly_facts.json]\n{facts_text}\n\n[quarterly_news.md]\n{news_text}"""
        judge_draft = _invoke_opus_quarterly_step("2a 판정", p_2a, timeout)
        save_json(judge_draft_path, judge_draft)
        save_json(judge_final_path, judge_draft)
    else:
        judge_draft = load_json(judge_draft_path) or load_json(judge_final_path, {})

    # 2b 레드팀 (Opus B — 새 OS 프로세스): facts + news + BASE 전제 목록 JSON만 전달 (2a 글·추론 완전 차단!)
    if "2b" in steps:
        base_pb = next((p for p in (judge_draft.get("playbooks") or []) if p.get("id") == "BASE"), {})
        base_premises = judge_draft.get("base_premises") or {
            "premise_tags": (base_pb.get("macro_premise") or {}).get("premise_tags"),
            "core_tags": (base_pb.get("macro_premise") or {}).get("core_tags"),
            "core_claims": [(base_pb.get("macro_premise") or {}).get("text", "")],
        }
        p_2b = f"""당신은 Curve Report 분기 전망 2b 독립 레드팀(Opus B)입니다. 앞 세션의 글·추론은 제공되지 않으며, 오직 아래 BASE 전제 목록 JSON과 원자료만으로 독립적으로 강하게 반박하세요.
오직 순수 JSON 객체 하나만 출력하세요.
필수 최상위 키:
- counterarguments: 정확히 3개 [{{title, target_core_tag, primary_source, date, argument, invalidation_rule}}] — 각각 1차 출처 필수, 허수아비 반론 금지
- pivot_proposal: PIVOT 플레이북 완성안 (macro_premise·market_view·long_axes·avoid_axes·activation_trigger·kill_switch·milestones·thermometers 완비, BASE core_tags 중 최소 1개 다름)
- stress_proposal: STRESS 플레이북 완성안 (위와 동일, BASE core_tags 중 최소 1개 다름)
- premortem: "6개월 뒤 크게 졌다면 왜" 상세 서술 (문자열)
- obituary: 사전 사망선고서 (BASE가 틀렸을 때 미리 정한 종료 선언문, 문자열)
- redteam_estimate: {{"BASE": 정수, "PIVOT": 정수, "STRESS": 정수}} (합 100)
- citations: [{{source, grade, tier, title, date}}]

{guardrails}{fb_block}
[헌법]\n{constitution}\n\n[BASE 전제 목록 JSON]\n{json.dumps(base_premises, ensure_ascii=False, indent=2)}\n\n[quarterly_facts.json]\n{facts_text}\n\n[quarterly_news.md]\n{news_text}"""
        redteam_doc = _invoke_opus_quarterly_step("2b 레드팀", p_2b, timeout)
        save_json(redteam_path, redteam_doc)
    else:
        redteam_doc = load_json(redteam_path, {})

    # 2c 확정 (Opus A — 새 OS 프로세스): 개정 모드면 기존 완성 초안(revise_base_doc) 기준, 신규면 2a+2b 기준
    if "2c" in steps:
        if revise_base_doc:
            base_compact = {
                "meta": revise_base_doc.get("meta"),
                "playbooks": revise_base_doc.get("playbooks"),
                "redteam_estimate": revise_base_doc.get("redteam_estimate"),
                "watchlist_suggestions": revise_base_doc.get("watchlist_suggestions"),
                "citations": revise_base_doc.get("citations"),
            }
            p_2c = f"""당신은 Curve Report 분기 전망 2c 개정 판정관(Opus A)입니다.
중요: 도구(파일 읽기·검색·명령 실행 등)를 절대 호출하지 마세요. 필요한 모든 자료가 아래에 포함돼 있습니다. 1턴 안에 오직 순수 JSON 객체 하나만 출력하세요.

[개정 모드 절대 규칙 — 기계 비교 문지기 적용]
- 아래 [기준 초안 JSON]이 현재 승인된 기준선입니다.
- [요청된 수정 · 결정 사항]에 명시된 항목만 정확히 수정하세요.
- 요청하지 않은 probability, premise_tags, core_tags, long_axes[].basket, kill_switch, activation_trigger(combine 포함), milestones, EVENT expect·source·definition, meta.published_at(null 유지)·meta.draft_asof는 단 하나도 바꾸지 말고 기준 초안과 100% 동일하게 보존하세요.
- 요청 목록에 없는 변경이 1건이라도 검출되면 Python 기계 비교 문지기가 즉시 중단합니다.
- 모든 EVENT의 source·definition 칸을 빠짐없이 유지하세요.
- 새 1차 자료(AMD·PG·KO·MCK·CAH 등)를 citations[]에 추가하고 해당 축 long_axes[].evidence[]에 정확한 ID로 연결하세요.

{guardrails}{fb_block}
[헌법]\n{constitution}\n\n[스키마]\n{schema_doc}\n\n[기준 초안 JSON]\n{json.dumps(base_compact, ensure_ascii=False)}\n\n[quarterly_news.md]\n{news_text}"""
        else:
            p_2c = f"""당신은 Curve Report 분기 전망 2c 확정 판정관(Opus A)입니다.
중요: 도구(파일 읽기·검색·명령 실행 등)를 절대 호출하지 마세요. 필요한 모든 자료가 아래에 포함돼 있습니다. 1턴 안에 오직 순수 JSON 객체 하나만 출력하세요.
2a 초안과 2b 독립 레드팀을 종합해 최종 meta, playbooks(3개 완전체), redteam_estimate, watchlist_suggestions를 확정하세요.
최종 BASE 확률이 redteam_estimate.BASE보다 15%p 넘게 높으면 probability_gap_reason을 반드시 명시하세요(02막 또는 05막에 반영).

{guardrails}{fb_block}
[헌법]\n{constitution}\n\n[스키마]\n{schema_doc}\n\n[2a 초안]\n{json.dumps(judge_draft, ensure_ascii=False)}\n\n[2b 레드팀]\n{json.dumps(redteam_doc, ensure_ascii=False)}"""
        judge_final = _invoke_opus_quarterly_step("2c 확정", p_2c, timeout)
        save_json(judge_final_path, judge_final)
    else:
        judge_final = load_json(judge_final_path, {})

    # 개정 모드 기계 비교 문지기 (요청 목록 외 변경이 1건이라도 있으면 3a·3b·병합 전 즉시 중단!)
    if revise_base_doc is not None and allowed_keys is not None:
        diff_res = compare_quarterly_revision(revise_base_doc, judge_final, allowed_keys)
        save_json(rev_diff_path, diff_res)
        print(
            f"[개정 기계 비교] 요청={len(diff_res['requested_keys'])}건 | "
            f"실제변경={len(diff_res['actual_changes'])}건 | "
            f"요청외변경={len(diff_res['unrequested_changes'])}건 | "
            f"미반영요청={len(diff_res['unchanged_requested'])}건"
        )
        for ch in diff_res["actual_changes"]:
            tag = "요청됨" if ch["requested"] else "요청외(!)"
            print(f"  [{tag}] {ch['key']}: {ch['before']} -> {ch['after']}")
        if not diff_res["passed"]:
            raise RuntimeError(
                f"개정 기계 비교 불합격: 요청 목록에 없는 변경 {len(diff_res['unrequested_changes'])}건 발견 — 병합하지 않고 중단해요 "
                f"({[c['key'] for c in diff_res['unrequested_changes']]})"
            )

    # 3a 집필 1 (새 OS 프로세스): 확정 judge + facts + news만 (redteam 원문 차단!) → 01~03막
    if "3a" in steps:
        p_3a = f"""당신은 Curve Report 분기 전망 3a 집필가(Opus)입니다. 레드팀 원문은 제공되지 않습니다.
중요: 도구(파일 읽기·검색·명령 실행 등)를 절대 호출하지 마세요. 아래 제공된 자료만으로 1턴 안에 오직 순수 JSON 객체({{"story_blocks": [...], "citations": [...]}})만 출력하세요.
01막(핵심 선언: 향후 1~4분기 자본 이동의 큰 그림과 세 갈래 개요), 02막(시장이 믿는 것 vs 우리의 근거: 컨센서스 이익 추정치·수급과 1차 자료 비교, 축마다 '시장이 맞다면' 필수 포함, 최상위 섹터 ETF 상대수익 표는 최상위층에만 배치), 03막(BASE 해부: 수혜 축 vs 취약 축, 이익 가속·현금흐름 근거, 온도계, 차트 1~2개는 전체 폭 chart_single 단독)을 story_blocks[]로 충실히 집필하세요.
본문 핵심 사실 뒤에는 [1], [2] 각주를 달고 citations[]에 출처 등급("1차"|"기관"|"언론")과 날짜를 적으세요.

{guardrails}{fb_block}
[헌법]\n{constitution}\n\n[확정 judge]\n{json.dumps(judge_final, ensure_ascii=False)}\n\n[quarterly_facts.json]\n{facts_text}\n\n[quarterly_news.md]\n{news_text}"""
        acts_1_3 = _invoke_opus_quarterly_step("3a 집필1(01~03막)", p_3a, timeout)
        save_json(s3a_path, acts_1_3)
    else:
        acts_1_3 = load_json(s3a_path, {})

    # 3b 집필 2 (새 OS 프로세스): redteam + 확정 judge의 PIVOT·STRESS·킬 조건 + facts + news만 (01~03막 본문 차단!) → 04~05막
    if "3b" in steps:
        ps_subset = {
            "meta": judge_final.get("meta"),
            "probability_gap_reason": judge_final.get("probability_gap_reason"),
            "redteam_estimate": judge_final.get("redteam_estimate") or redteam_doc.get("redteam_estimate"),
            "playbooks": [
                {
                    "id": p.get("id"), "role": p.get("role"), "state": p.get("state"), "probability": p.get("probability"),
                    "title": p.get("title"), "one_liner": p.get("one_liner"), "macro_premise": p.get("macro_premise"),
                    "kill_switch": p.get("kill_switch"), "activation_trigger": p.get("activation_trigger"),
                    "milestones": p.get("milestones"), "long_axes": p.get("long_axes"),
                    "avoid_axes": p.get("avoid_axes"), "thermometers": p.get("thermometers"),
                }
                for p in (judge_final.get("playbooks") or [])
            ],
        }
        p_3b = f"""당신은 Curve Report 분기 전망 3b 집필가(Opus)입니다. 01~03막 본문은 제공되지 않습니다.
중요: 도구(파일 읽기·검색·명령 실행 등)를 절대 호출하지 마세요. 아래 제공된 자료만으로 1턴 안에 오직 순수 JSON 객체({{"story_blocks": [...], "citations": [...]}})만 출력하세요.
04막(PIVOT·STRESS 플레이북: 전제가 뒤집혔을 때 볼 지도, 승격·킬 조건, 차트 1개는 전체 폭 chart_single 단독)과 05막(레드팀: BASE를 깨는 가장 강한 반론 3개를 각각 callout variant="redteam" + invalidation_rule 필수로 작성, 사전 부검 "6개월 뒤 크게 졌다면 왜", 사전 사망선고서, 그리고 최종 BASE 확률과 레드팀 추정 차가 15%p 초과 시 그 이유 명시)을 story_blocks[]로 충실히 집필하세요.

{guardrails}{fb_block}
[헌법]\n{constitution}\n\n[2b 레드팀]\n{json.dumps(redteam_doc, ensure_ascii=False)}\n\n[확정 플레이북·킬 조건]\n{json.dumps(ps_subset, ensure_ascii=False)}\n\n[quarterly_facts.json]\n{facts_text}\n\n[quarterly_news.md]\n{news_text}"""
        acts_4_5 = _invoke_opus_quarterly_step("3b 집필2(04~05막)", p_3b, timeout)
        save_json(s3b_path, acts_4_5)
    else:
        acts_4_5 = load_json(s3b_path, {})

    if "merge" in steps:
        merged = merge_quarterly_outputs(quarter, facts_doc, judge_final, redteam_doc, acts_1_3, acts_4_5)
        save_json(output_path, merged)
        print(f"OPUS QUARTERLY OK ({quarter}): blocks={len(merged['story_blocks'])} | citations={len(merged['citations'])} | saved={os.path.relpath(output_path, ROOT)}")
        return merged
    return None


JOURNAL_FORBIDDEN_WORDS = [
    ("킬 스위치", re.compile(r"킬\s*스위치")),
    ("킬", re.compile(r"(?<![가-힣])킬(?![로그램])|가격\s*킬|자동\s*킬|이벤트\s*킬|킬선")),
    ("승격", re.compile(r"승격")),
    ("레드팀", re.compile(r"레드팀")),
    ("플레이북", re.compile(r"플레이북")),
    ("BASE", re.compile(r"(?<![A-Za-z_])BASE(?![A-Za-z_])")),
    ("PIVOT", re.compile(r"(?<![A-Za-z_])PIVOT(?![A-Za-z_])")),
    ("STRESS", re.compile(r"(?<![A-Za-z_])STRESS(?![A-Za-z_])")),
    ("ACTIVE", re.compile(r"(?<![A-Za-z_])ACTIVE(?![A-Za-z_])")),
    ("STANDBY", re.compile(r"(?<![A-Za-z_])STANDBY(?![A-Za-z_])")),
    ("ALERT", re.compile(r"(?<![A-Za-z_])ALERT(?![A-Za-z_])")),
    ("SUSPENDED", re.compile(r"(?<![A-Za-z_])SUSPENDED(?![A-Za-z_])")),
    ("Python", re.compile(r"(?<![A-Za-z_])Python(?![A-Za-z_])|파이썬")),
    ("판정관", re.compile(r"판정관")),
    ("감사관", re.compile(r"감사관")),
    ("장부", re.compile(r"장부")),
    ("AUTO_METRIC", re.compile(r"AUTO_METRIC")),
    ("EVENT_METRIC", re.compile(r"EVENT_METRIC")),
    ("core_tags", re.compile(r"core_tags")),
    ("사용자", re.compile(r"사용자")),
]


def check_quarterly_body_jargon(story_blocks: list) -> list:
    """저널 에디션 본문(story_blocks) 내 기계·내부 금지어 전수 검사."""
    hits = []
    skip_keys = {"type", "variant", "kind", "symbol", "symbols", "invert", "ids", "mode", "kicker", "tone", "window"}

    def walk(node, path):
        if isinstance(node, dict):
            for k, v in node.items():
                if k in skip_keys:
                    continue
                walk(v, f"{path}.{k}" if path else k)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, f"{path}[{i}]")
        elif isinstance(node, str):
            for label, rx in JOURNAL_FORBIDDEN_WORDS:
                m = rx.search(node)
                if m:
                    hits.append({"word": label, "match": m.group(0), "field": path, "snippet": node[:140]})

    walk(story_blocks, "story_blocks")
    return hits


def run_quarterly_journal_3split(quarter: str, timeout: int, output_path: str, steps_filter=None, fix_feedback: str = None):
    """저널 에디션 3세션 분리 Opus 집필(3a: 01+03막 · 3b: 02막 기업 5곳 해부 · 3c: 04+05막 독립) + Python 병합.
    기존 확정된 playbooks[]·확률·바구니·기계 조건·redteam_estimate·watchlist_suggestions는 1바이트도 바꾸지 않고 보존해요."""
    base_doc = load_json(output_path, None)
    if not base_doc or not base_doc.get("playbooks"):
        raise RuntimeError(f"기존 확정 분기 JSON이 없습니다: {output_path}")

    constitution, _, facts_text, news_text = _build_quarterly_prompts_common()
    facts_doc = json.loads(facts_text)
    writer_rules = load_writer_rules_for_mode("quarterly")
    dossier_path = os.path.join(DATA_DIR, "quarterly_dossier.md")
    dossier_text = load_text(dossier_path) if os.path.exists(dossier_path) else ""
    redteam_doc = load_json(os.path.join(DATA_DIR, "quarterly_redteam.json"), {})
    guardrails = _build_quarterly_guardrails(facts_doc)
    steps = set(steps_filter) if steps_filter else {"3a", "3b", "3c", "merge"}
    fb_block = f"\n\n[추가 수정 요청]\n{fix_feedback}\n" if fix_feedback else ""

    j3a_path = os.path.join(DATA_DIR, "quarterly_journal_3a.json")
    j3b_path = os.path.join(DATA_DIR, "quarterly_journal_3b.json")
    j3c_path = os.path.join(DATA_DIR, "quarterly_journal_3c.json")

    base_cites_ref = json.dumps(base_doc.get("citations") or [], ensure_ascii=False)
    playbooks_ref = json.dumps(base_doc.get("playbooks") or [], ensure_ascii=False)
    rt_est_ref = json.dumps(base_doc.get("redteam_estimate") or {}, ensure_ascii=False)

    journal_rules = f"""[저널 에디션 절대 문체 · 금지어 · 블록 규칙]
1. 문체: 진짜 리서치 저널(레오폴드 서한 스타일)처럼 깊은 인과와 공시 숫자로 설득하는 차분한 한국어 "~요"체.
   - `3_writer.md`의 '문장 원칙'(주어는 시장·돈·기업, 숫자는 잣대와 함께, 문단은 4문장 안팎)과 '주장 사슬'(장 첫머리는 `claim` 1~2문장 → 그 자리에서 증거 그림/표 → 캡션은 그림이 보여 주는 주장 → 연결어로 다음 주장)을 따르세요.
2. **본문 금지어 (단 1건도 출현 금지!):**
   - `킬`, `킬 스위치`, `가격 킬`, `승격`, `레드팀`, `플레이북`, `BASE`, `PIVOT`, `STRESS`, `ACTIVE`, `STANDBY`, `ALERT`, `SUSPENDED`, `Python`, `파이썬`, `판정관`, `감사관`, `장부`, `AUTO_METRIC`, `EVENT_METRIC`, `core_tags`, `사용자`
   - 대체 표현: BASE → "가장 유력한 길" / "메인 시나리오", PIVOT → "금리가 꺾이는 길" / "변수 ①", STRESS → "신용이 흔들리는 길" / "변수 ②", 레드팀 → "반대편 시각" / "다르게 보는 쪽", 킬 → "이 생각이 틀렸다는 신호" / "미련 없이 접는 기준", 승격 → "판이 넘어가는 신호".
   - 조건을 표·코드처럼 기계적으로 나열하지 말고 자연스러운 문장으로 녹여 쓰세요(예: "만약 회사채 가산금리가 4.75% 위로 사흘 내리 올라서거나 2년물 금리가 4.35% 아래로 닷새 동안 내려앉으면, 이 이야기는 미련 없이 접고 다음 길로 넘어가요").
3. **허용 표준 블록만 사용:**
   - `heading` ({{"type":"heading","kicker":"01","text":"..."}})
   - `claim` ({{"type":"claim","text":"굵은 핵심 주장 1~2문장"}})
   - `paragraph` ({{"type":"paragraph","text":"3~4문장"}})
   - `macro_strip` ({{"type":"macro_strip","ids":["us02y","hy_oas","net_liq","smh_rs"],"caption":"그림이 보여 주는 주장"}})
   - `compare_chart` ({{"type":"compare_chart","symbols":["ABNB","US02Y"],"invert":["US02Y"],"days":120,"title":"...","caption":"..."}})
   - `rel_bars` ({{"type":"rel_bars","symbols":["APP","ABNB","U","PANW","CRWV"],"window":"1d","title":"...","caption":"..."}})
   - `ratesens_table` ({{"type":"ratesens_table","symbols":["DHI","RCL","ABNB","U","APP"],"title":"...","caption":"..."}})
   - `chart_single` ({{"type":"chart_single","symbol":"PANW","title":"...","annotations":[{{"kind":"hline","price":439.82,"label":"...","tone":"accent"}}],"caption":"..."}})
   - `stock_metrics` ({{"type":"stock_metrics","symbol":"PANW","caption":"..."}})
   - `news_quote` ({{"type":"news_quote","tier":"확인","category":"어닝콜·10-Q","source":"...","date":"YYYY-MM-DD","headline":"...","bullets":["..."]}})
   - `data_table` ({{"type":"data_table","kind":"custom","title":"...","columns":[...],"rows":[[...]],"caption":"..."}})
   - `top_layer_rel_table` (01막 최상위 섹터 ETF 상대수익표: {{"type":"top_layer_rel_table","title":"최상위 섹터 · 스타일 ETF 상대수익표 (SPY 대비 %p)","caption":"..."}})
   - `callout` (05막 반대편 시각 3개 필수: {{"type":"callout","variant":"redteam","title":"반대편 시각 1. ...","text":"...","invalidation_rule":"..."}} — variant 값만 "redteam"이고 title·text에는 '레드팀' 단어를 절대 쓰지 마세요!)
4. **각주 규칙:**
   - 기존 확정 출처 번호 `[1]`~`[30]`을 그대로 인용할 수 있고, `quarterly_dossier.md`에서 새로 인용하는 1차 자료(BIS 임시 최종규칙, FY2027 NDAA, BAAJA 인허가·원인자 부담 법안, PANW·APP·PLTR·ORCL·AVGO 어닝콜 Q&A 등)는 `[31]`, `[32]`...로 이어 붙여 `citations[]`에 추가하세요(`id`, `source`, `grade`:"1차"|"기관"|"언론", `tier`:1|2, `title`, `date`).
5. **Python Q2·Q3·Q4 엄수:**
   - stale 지표(`hy_oas` 3.76% `2026-12-10 기준`, `net_liq` 5.88조 달러 `2026-12-09 기준`, `icsa` 193.0K `2026-12-05 기준`)는 인용할 때마다 날짜 꼬리표 필수, 당일 표현(`오늘·하루 새·금요일` 등) 금지.
   - 밸류 표현(`싸다/비싸다/저평가/고평가/밸류 매력/부담/착각`) 및 매매 지시 금지.
   - `ex_spy`가 0 이하인 종목·업종에 '버텼/선방/방어/주도/강했/앞섰' 금지.
   - `XLP`·`XLV`는 최상위 ETF 상대수익표에만 쓰고 개별 축 근거로 쓰지 마세요.
   - 한 문장에 숫자 최대 2개, 이모지 금지."""

    # 3a: 01막(세상의 판 읽기) + 03막(가장 유력한 길)
    if "3a" in steps:
        p_3a = f"""당신은 Curve Report 분기 전망 저널 에디션 3a 집필가(Opus)입니다.
중요: 도구(파일 읽기·검색·명령 실행 등)를 절대 호출하지 마세요. 1턴 안에 오직 순수 JSON 객체({{"act01_blocks": [...], "act03_blocks": [...], "citations": [...]}})만 출력하세요.
(반대편 시각 원문은 제공되지 않습니다.)

[담당 범위]
1. `act01_blocks` (**01막 · 세상의 판 읽기: 돈값·정책·전력망·신용이 만나는 자리**, kicker="01"):
   - 백악관·의회와 케빈 워시 연준의 정면충돌(12/9 12-0 만장일치 인상 4.00~4.25%, 점도표 4.6%, 재정 적자·국채 발행 압력), BIS 11/19·12/11 대중 AI 반도체 원격 접속·우회 통제와 FY2027 NDAA(국방·사이버보안·주권 AI 예산 고정), 12/1 하원 통과 BAAJA 인허가 개혁법의 **데이터센터 전력망 '원인자 부담(10년 550억 달러)'** 조항, 그리고 사모신용·하이일드 만기 벽과 AI 부채 사슬(Moody's·Fitch·S&P)을 한 줄기의 거대한 인과 이야기로 꿰세요.
   - 최상위 섹터·스타일 ETF 상대수익표(`top_layer_rel_table`) 1개, 핵심 거시 카드(`macro_strip`) 1~2개, `compare_chart` 1개(예: `["SMH","US02Y"]` invert `["US02Y"]`), 그리고 시장이 믿는 것 vs 1차 근거 vs **'시장이 맞다면 시장은 무엇을 알고 있나'** 비교표(`data_table`)를 포함하세요.
2. `act03_blocks` (**03막 · 가장 유력한 길: 왜 현금으로 증명하는 도입 기업이 이기는가**, kicker="03"):
   - 50% 확률의 메인 시나리오가 왜 지금 가장 설득력 있는지 자본 흐름과 정책·신용 구조로 풀어내세요.
   - 두 수혜 축(사이버보안 플랫폼 `PANW·FTNT·CRWD` / AI 도입 현금 플랫폼 `APP·PLTR·U·ABNB`)과 피해야 할 취약 고리(빚으로 짓는 AI 인프라·은행)를 명확히 대조하세요. (의료 유통 축은 메인 시나리오에 넣지 마세요.)
   - 함께 보는 온도계(`HYG/IEF`, `SMH`, `ORCL`, `CRWV`, `OKTA`, `US02Y`, `VIX`)와 이 이야기가 틀렸다고 인정하고 접을 자연어 기준선(가산금리 4.75% 사흘·2년물 4.35% 닷새·VIX 32 사흘·대형 클라우드 4사 중 2곳 이상 설비투자 하향)을 문장으로 자연스럽게 녹여 쓰세요.

{journal_rules}
{guardrails}{fb_block}
[3_writer.md 문장 원칙·주장 사슬]\n{writer_rules}
[헌법]\n{constitution}
[기존 확정 시나리오 데이터(내부 참고용 — 영문 코드·기계 용어는 본문에 절대 노출 금지)]\n{playbooks_ref}
[기존 출처 1~30]\n{base_cites_ref}
[quarterly_dossier.md]\n{dossier_text}
[quarterly_news.md]\n{news_text}
[quarterly_facts.json]\n{facts_text}"""
        res_3a = _invoke_opus_quarterly_step("저널 3a(01+03막)", p_3a, timeout)
        save_json(j3a_path, res_3a)
    else:
        res_3a = load_json(j3a_path, {})

    # 3b: 02막(핵심 기업 5곳 심층 해부)
    if "3b" in steps:
        p_3b = f"""당신은 Curve Report 분기 전망 저널 에디션 3b 기업 해부 전문 집필가(Opus)입니다.
중요: 도구(파일 읽기·검색·명령 실행 등)를 절대 호출하지 마세요. 1턴 안에 오직 순수 JSON 객체({{"act02_blocks": [...], "citations": [...]}})만 출력하세요.

[담당 범위 — 02막 · 공시와 숫자로 뜯어본 다섯 기업의 진짜 체력, kicker="02"]
- 단순 매출/EPS 1줄 요약이 아니라, 레오폴드 서한·심층 리서치 저널 수준으로 **아래 5개 대표 기업**을 `quarterly_dossier.md`의 1차 공시(10-K/10-Q)와 어닝콜 발언을 근거로 깊게 해부하세요:
  1. **팔로알토 네트웍스 (`PANW`)** — 플랫폼 통합(순증 ~170곳, NRR 120%+), RPO 210억 달러, 조정 FCF 마진 56.2%, Prisma AIRS·Cortex, Applied Compute 45억 달러 전액 주식 인수와 마진 희석 트레이드오프, 니케시 아로라 "취약점 대재앙" 발언.
  2. **앱러빈 (`APP`)** — 모바일 게임 재가속 + 이커머스 세 자릿수 확장, 순이익률 66%·조정 EBITDA 84%·FCF 14억 달러(EBITDA 전환율 77%), AI 모델을 키웠는데 매출 대비 연산 비용 비중이 오히려 내려간 역설, 순레버리지 0.1배 미만과 32억 달러 자사주 추가, 애플·구글 플랫폼 정책 리스크.
  3. **팔란티어 (`PLTR`)** — 미국 상업 매출(+148%, 9.84억 달러)이 정부 매출을 처음 추월한 변곡점, NDR 165%, 미국 상업 RDV 65.17억 달러, Rule of 40 158%·FCF 마진 53%, 알렉스 카프 "가진 자와 못 가진 자" 주권 AI·온톨로지 락인, 미국 편중 84% 취약점.
  4. **오라클 (`ORCL`) [대조군 ① · 빚과 설비의 시간차]** — RPO 4,550억→6,000억 달러대 폭증 뒤에 숨은 12개월 인식 13% vs 13~60개월 장기 분산 구조, 선집행 CapEx의 FCF 압박, 채권·운용리스 확대와 5년물 CDS 350bp+, BAAJA 전력망 '원인자 부담' 법안이 겹친 부담.
  5. **브로드컴 (`AVGO`) [대조군 ② · 현금 받는 하드웨어 승자와 금리 전환 레버리지]** — 맞춤형 XPU(+270%, AI 매출 223억 달러·FY27 가이던스 1,250억 달러) + VMware(GPM 94%, 영업이익률 83%) 이중 엔진, HBM 탑재로 연결 GPM은 73%로 낮아졌지만 영업이익률 66%·분기 FCF 133억 달러(CapEx 단 9억 달러)·고객사 선수금 상쇄 구조, 혹 탄 어닝콜 발언과 소수 5대 고객 집중 취약점.
- 반드시 **5개 기업 비교 요약표(`data_table`: 사업 모델 · RPO/성장 동력 · FCF 마진/전환 · 부채/CapEx 부담 · 핵심 취약점)** 1개, `rel_bars` 1개(`["APP","PLTR","PANW","AVGO","ORCL","CRWV"]`, `window:"5d"`), `stock_metrics` 2개(`PANW`, `APP` 또는 `PLTR`), `chart_single` 2개(`PANW`, `ORCL` 또는 `AVGO`), 경영진 어닝콜 핵심 발언 `news_quote` 2~3개를 적재적소에 배치하세요.
- 기업마다 **"이 회사의 약한 고리는 어디인가"**를 숨기지 말고 균형 있게 쓰세요.

{journal_rules}
{guardrails}{fb_block}
[3_writer.md 문장 원칙·주장 사슬]\n{writer_rules}
[헌법]\n{constitution}
[기존 출처 1~30]\n{base_cites_ref}
[quarterly_dossier.md]\n{dossier_text}
[quarterly_news.md]\n{news_text}
[quarterly_facts.json]\n{facts_text}"""
        res_3b = _invoke_opus_quarterly_step("저널 3b(02막 기업 5곳 해부)", p_3b, timeout)
        save_json(j3b_path, res_3b)
    else:
        res_3b = load_json(j3b_path, {})

    # 3c: 04막(두 가지 변수와 대비 시나리오) + 05막(틀릴 수 있는 가장 아픈 이유) — 3a/3b 원문 완전 차단!
    if "3c" in steps:
        p_3c = f"""당신은 Curve Report 분기 전망 저널 에디션 3c 집필가(Opus)입니다.
중요: 도구(파일 읽기·검색·명령 실행 등)를 절대 호출하지 마세요. 1턴 안에 오직 순수 JSON 객체({{"act04_blocks": [...], "act05_blocks": [...], "citations": [...]}})만 출력하세요.
(앞선 01~03막 본문은 제공되지 않습니다. 원자료와 반대편 시각 자료만으로 독립적으로 날카롭게 쓰세요.)

[담당 범위]
1. `act04_blocks` (**04막 · 판을 뒤집는 두 가지 변수와 대비 시나리오**, kicker="04"):
   - **변수 ① · 금리가 꺾이는 길 (25%):** 11월 헤드라인 CPI(-0.1%)·비농업 고용(-6,000명)·유가/구리 급락이 이어져 2년물 금리가 4.45% 아래로 닷새 동안 내려오고 반도체 지수(SMH)가 $480 위를 사흘 연속 회복할 때 열리는 판. `AVGO`(FY27 AI 1,250억 달러)·`MU`(FYQ1 615억 달러)·`AMD`(Q3 데이터센터 +97%, Q4 170억 달러) 3사의 1차 실적 숫자와 금리 민감도 표(`ratesens_table` 1개)·`US02Y` 차트(`chart_single`)로 증명하세요.
   - **변수 ② · 신용이 흔들리는 길 (25%):** 연준의 추가 인상과 사모신용(실질 부도율 5.8%)·하이일드 만기 벽·레버리지론 부도율 상승이 겹쳐 하이일드 가산금리가 4.25%를 사흘 넘거나 VIX가 30을 사흘 넘을 때, 그리고 대형 클라우드 4사 중 2곳 이상이 설비투자를 공식 하향할 때 열리는 판. 방어 현금흐름 4사(`PG` 매출 233억·영업현금흐름 58억, `KO` 영업이익률 33.4%·FCF 130억+, `MCK` 매출 1,110억·FCF 29억, `CAH` Non-GAAP 영업이익 첫 10억 돌파)의 1차 공시 숫자로만 근거를 쓰세요(`XLP`·`XLV`를 축 근거로 쓰지 마세요!).
   - 두 대비 길 역시 어떤 신호가 나오면 접는지(예: 2년물 4.95% 돌파·SMH $395 이탈 / 가산금리 3.10% 아래 복귀) 자연스러운 문장으로 녹여 쓰세요.
2. `act05_blocks` (**05막 · 이 이야기가 틀릴 수 있는 가장 아픈 이유**, kicker="05"):
   - 가장 유력한 길(50%)을 정면으로 흔드는 **반대편 시각 3가지**를 각각 `callout` (`variant: "redteam"`, `title: "반대편 시각 1. ..."`, `text`, `invalidation_rule` 필수)로 날카롭게 작성하세요(1차 출처 근거 필수, 허수아비 반론 금지, 본문·제목에 '레드팀' 단어 절대 금지!).
   - **"6개월 뒤 이 판단이 크게 빗나갔다면 왜일까"** 사전 부검(위쪽으로 빗나가는 경로 vs 아래쪽으로 빗나가는 경로)을 깊게 서술하세요.
   - **미리 정해 둔 종료 선언**과 **다르게 보는 쪽(45%)과의 확률 5%p 차이 이유**를 차분한 저널 어조로 마무리하세요.

{journal_rules}
{guardrails}{fb_block}
[3_writer.md 문장 원칙·주장 사슬]\n{writer_rules}
[헌법]\n{constitution}
[기존 확정 시나리오 데이터(내부 참고용 — 영문 코드·기계 용어는 본문에 절대 노출 금지)]\n{playbooks_ref}
[다르게 보는 쪽 확률 추정]\n{rt_est_ref}
[2b 반대편 분석 원문]\n{json.dumps(redteam_doc, ensure_ascii=False)}
[기존 출처 1~30]\n{base_cites_ref}
[quarterly_dossier.md]\n{dossier_text}
[quarterly_news.md]\n{news_text}
[quarterly_facts.json]\n{facts_text}"""
        res_3c = _invoke_opus_quarterly_step("저널 3c(04+05막)", p_3c, timeout)
        save_json(j3c_path, res_3c)
    else:
        res_3c = load_json(j3c_path, {})

    if "merge" in steps:
        # 1) 기존 1~30 출처를 그대로 먼저 등록해 playbooks[] 각주 번호를 1도 흔들지 않음!
        clean_cites = []
        sig_to_id = {}

        def _register_keep(c: dict, force_id: int = None) -> int:
            sig = _citation_signature(c)
            if force_id is None and sig in sig_to_id:
                return sig_to_id[sig]
            if force_id is None and sig in ("ism_mfg", "ism_svc") and "ism_both" in sig_to_id:
                return sig_to_id["ism_both"]
            if force_id is None and sig == "micron" and "micron_oracle" in sig_to_id:
                return sig_to_id["micron_oracle"]
            new_id = force_id if force_id is not None else (len(clean_cites) + 1)
            entry = dict(c)
            entry["id"] = new_id
            raw_g = str(entry.get("grade") or entry.get("tier") or "1차").strip()
            if "기관" in raw_g:
                entry["grade"] = "기관"
                entry["tier"] = 1
            elif "언론" in raw_g or raw_g == "2":
                entry["grade"] = "언론"
                entry["tier"] = 2
            else:
                entry["grade"] = "1차"
                entry["tier"] = 1
            clean_cites.append(entry)
            sig_to_id.setdefault(sig, new_id)
            return new_id

        base_id_set = {}
        for idx, c in enumerate((base_doc.get("citations") or []), start=1):
            if isinstance(c, dict):
                cid = int(c.get("id") or idx)
                _register_keep(c, force_id=cid)
                base_id_set[cid] = cid

        def _map_stage_cites(stage_doc: dict) -> dict:
            mp = dict(base_id_set)
            for idx, c in enumerate((stage_doc or {}).get("citations") or [], start=1):
                if isinstance(c, dict):
                    old_id = int(c.get("id") or idx)
                    if old_id in base_id_set:
                        # 기존 1..30 번호가 같은 출처면 그대로 유지, 다르면 시그니처 매핑
                        orig = clean_cites[old_id - 1]
                        if _citation_signature(orig) == _citation_signature(c):
                            mp[old_id] = old_id
                        else:
                            mp[old_id] = _register_keep(c)
                    else:
                        mp[old_id] = _register_keep(c)
            return mp

        m3a = _map_stage_cites(res_3a)
        m3b = _map_stage_cites(res_3b)
        m3c = _map_stage_cites(res_3c)

        act00 = [
            {"type": "heading", "kicker": "00", "text": "지난 분기 채점"},
            {"type": "paragraph", "text": "이번 2027년 1분기 전망이 첫 호예요. 지난 분기 채점 기록은 다음 호부터 이 자리에 쌓여요."},
        ]
        act01 = _normalize_story_blocks(_remap_footnotes_in_node((res_3a or {}).get("act01_blocks") or [], m3a), facts_doc=facts_doc)
        act02 = _normalize_story_blocks(_remap_footnotes_in_node((res_3b or {}).get("act02_blocks") or [], m3b), facts_doc=facts_doc)
        act03 = _normalize_story_blocks(_remap_footnotes_in_node((res_3a or {}).get("act03_blocks") or [], m3a), facts_doc=facts_doc)
        act04 = _normalize_story_blocks(_remap_footnotes_in_node((res_3c or {}).get("act04_blocks") or [], m3c), facts_doc=facts_doc)
        act05 = _normalize_story_blocks(_remap_footnotes_in_node((res_3c or {}).get("act05_blocks") or [], m3c), facts_doc=facts_doc)

        story_blocks = act00 + act01 + act02 + act03 + act04 + act05

        # 사용된 출처만 정리하되 기존 playbooks[]가 참조하는 출처는 100% 보존 + 동시 재매핑
        playbooks = copy.deepcopy(base_doc["playbooks"])
        used_ids = set(int(m) for m in re.findall(r"\[(\d+)\]", json.dumps(story_blocks, ensure_ascii=False)))
        used_ids.update(int(m) for m in re.findall(r"\[(\d+)\]", json.dumps(playbooks, ensure_ascii=False)))
        for pb in playbooks:
            for ax in (pb.get("long_axes") or []):
                for ev in (ax.get("evidence") or []):
                    if isinstance(ev, int):
                        used_ids.add(ev)
        # 기존 1..30 전부 유지(고아 방지: 본문이나 playbooks에서 모두 쓰이도록) + 31+ 중 실제 쓰인 것만 압축
        final_cites = []
        compact_map = {}
        for c in clean_cites:
            if c["id"] in used_ids:
                nid = len(final_cites) + 1
                compact_map[c["id"]] = nid
                nc = dict(c)
                nc["id"] = nid
                final_cites.append(nc)
        story_blocks = _remap_footnotes_in_node(story_blocks, compact_map)
        playbooks = _remap_footnotes_in_node(playbooks, compact_map)

        jargon_hits = check_quarterly_body_jargon(story_blocks)
        merged = dict(base_doc)
        merged["playbooks"] = playbooks
        merged["story_blocks"] = story_blocks
        merged["citations"] = final_cites
        merged["writer_model"] = "opus"
        merged["writer_generated_at"] = dt.datetime.now().isoformat(timespec="seconds")
        save_json(output_path, merged)
        print(
            f"OPUS QUARTERLY JOURNAL OK ({quarter}): blocks={len(story_blocks)} | citations={len(final_cites)} | "
            f"jargon_hits={len(jargon_hits)} | saved={os.path.relpath(output_path, ROOT)}"
        )
        for h in jargon_hits[:15]:
            print(f"  [금지어] {h['word']} @ {h['field']}: {h['snippet']}")
        return merged
    return None


class V23CheckpointStore:
    """분기 전망 v2.3 다중 Opus 세션(1b, 2a, 2b, 2c, 3a, 3b_<TICKER>, 3c, merge) 단계별 자동 저장·재개(--resume)."""

    def __init__(self, quarter: str, state_root: str = None):
        self.quarter = quarter
        self.base_dir = os.path.join(state_root or os.path.join(DATA_DIR, "quarterly_v23_state"), quarter)
        os.makedirs(self.base_dir, exist_ok=True)
        self.manifest_path = os.path.join(self.base_dir, "manifest.json")

    def step_path(self, step_name: str) -> str:
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(step_name))
        return os.path.join(self.base_dir, f"{safe}.json")

    def has_step(self, step_name: str) -> bool:
        p = self.step_path(step_name)
        if not os.path.exists(p):
            return False
        data = load_json(p, None)
        return isinstance(data, dict) and bool(data)

    def load_step(self, step_name: str) -> dict:
        return load_json(self.step_path(step_name), None)

    def save_step(self, step_name: str, payload: dict) -> str:
        p = self.step_path(step_name)
        save_json(p, payload)
        mf = load_json(self.manifest_path, {"quarter": self.quarter, "completed": {}, "attempts": {}, "last_failed": None})
        mf.setdefault("completed", {})[step_name] = dt.datetime.now().isoformat(timespec="seconds")
        if mf.get("last_failed") == step_name:
            mf["last_failed"] = None
        save_json(self.manifest_path, mf)
        return p

    def bump_attempt(self, step_name: str, max_attempts: int = 3) -> int:
        mf = load_json(self.manifest_path, {"quarter": self.quarter, "completed": {}, "attempts": {}})
        att = mf.setdefault("attempts", {})
        cur = int(att.get(step_name, 0))
        if cur >= max_attempts:
            raise RuntimeError(
                f"v2.3 단계 '{step_name}' Opus 재시도 상한({max_attempts}회) 초과 — 즉시 멈추고 보고합니다."
            )
        att[step_name] = cur + 1
        save_json(self.manifest_path, mf)
        return att[step_name]

    def mark_failed(self, step_name: str, error_msg: str):
        mf = load_json(self.manifest_path, {"quarter": self.quarter, "completed": {}, "attempts": {}})
        mf["last_failed"] = step_name
        mf["last_error"] = str(error_msg)[:400]
        mf["failed_at"] = dt.datetime.now().isoformat(timespec="seconds")
        save_json(self.manifest_path, mf)


def _merge_v23_outputs(quarter: str, facts_doc: dict, review_1b: dict, judge_2c: dict, redteam_2b: dict, acts_3a: dict, dissections_3b: dict, acts_3c: dict, revise_base: dict = None) -> dict:
    """v2.3 병합: 00막 복기 + 01~03막 + 04~05막(기업 해부) + 06~07막 + 08막 달력/대응표 + rule_line + BMO/AMC 반응 계산."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import quarterly_engine as qe

    playbooks = copy.deepcopy(judge_2c.get("playbooks") or (revise_base or {}).get("playbooks") or [])
    clean_cites = []
    sig_to_id = {}

    def _reg_cite(c: dict) -> int:
        src_n = re.sub(r"\s+", " ", str(c.get("source") or "").strip().lower())
        dt_n = str(c.get("date") or "").strip()[:10]
        ttl_n = re.sub(r"\s+", " ", str(c.get("title") or "").strip().lower())[:44]
        sig = f"{src_n}|{dt_n}|{ttl_n}"
        if sig in sig_to_id:
            return sig_to_id[sig]
        nid = len(clean_cites) + 1
        entry = dict(c)
        entry["id"] = nid
        entry.setdefault("date", facts_doc.get("market_date") or dt.date.today().isoformat())
        clean_cites.append(entry)
        sig_to_id[sig] = nid
        return nid

    def _map_stage(doc):
        mp = {}
        for idx, c in enumerate((doc or {}).get("citations") or [], start=1):
            if isinstance(c, dict):
                raw_id = c.get("id")
                nid = _reg_cite(c)
                if raw_id is not None:
                    mp[raw_id] = nid
                    mp[str(raw_id)] = nid
                    try:
                        mp[int(raw_id)] = nid
                    except Exception:
                        pass
                else:
                    mp[idx] = nid
        return mp

    m_rev = _map_stage(review_1b)
    m_j = _map_stage(judge_2c)
    m_3a = {**m_j, **_map_stage(acts_3a)}
    m_3c = {**m_j, **_map_stage(acts_3c)}
    playbooks = _remap_footnotes_in_node(playbooks, m_j)

    blocks = []
    blocks.extend(_normalize_story_blocks(_remap_footnotes_in_node((review_1b or {}).get("story_blocks") or [], m_rev), facts_doc=facts_doc))
    blocks.extend(_normalize_story_blocks(_remap_footnotes_in_node((acts_3a or {}).get("story_blocks") or [], m_3a), facts_doc=facts_doc))
    for tk, d_doc in (dissections_3b or {}).items():
        m_d = {**m_j, **_map_stage(d_doc)}
        raw_in = (d_doc or {}).get("story_blocks") or []
        pre_expanded = []
        for b in raw_in:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "filing_excerpt" and isinstance(b.get("excerpts"), list) and b["excerpts"]:
                for ex_i, sub in enumerate(b["excerpts"]):
                    if isinstance(sub, dict):
                        nb = dict(sub)
                        nb["type"] = "filing_excerpt"
                        nb["dissection_ticker"] = tk
                        if b.get("section"):
                            nb.setdefault("section", b["section"])
                        if ex_i == 0 and b.get("title") and not nb.get("title"):
                            nb["title"] = b["title"]
                        pre_expanded.append(nb)
                continue
            nb = dict(b)
            nb.setdefault("dissection_ticker", tk)
            pre_expanded.append(nb)
        expanded_d_blks = _normalize_story_blocks(_remap_footnotes_in_node(pre_expanded, m_d), facts_doc=facts_doc)
        blocks.extend(expanded_d_blks)
    blocks.extend(_normalize_story_blocks(_remap_footnotes_in_node((acts_3c or {}).get("story_blocks") or [], m_3c), facts_doc=facts_doc))

    # 08막 달력 & 변수 대응표 (Python 병합)
    if (judge_2c or {}).get("quarter_calendar") or (judge_2c or {}).get("event_table"):
        blocks.append({"type": "heading", "kicker": "08", "text": "분기 달력과 변수 대응표"})
        if (judge_2c or {}).get("quarter_calendar"):
            blocks.append({"type": "quarter_calendar", "title": "다음 호까지의 주요 일정", "events": judge_2c["quarter_calendar"]})
        if (judge_2c or {}).get("event_table"):
            blocks.append({"type": "event_table", "title": "핵심 변수 대응표", "rows": judge_2c["event_table"]})

    # rule_line 문장 Python 자동 채움 (Q12) + earnings_track 반응 Python 자동 채움 (Q14)
    tmp_doc = {"playbooks": playbooks}
    bars_map = {}
    bundle_p = os.path.join(ROOT, "app", "data", "sample_bundle.js")
    wb4y_p = os.path.join(ROOT, "app", "data", "workbench_bars_4y.json")
    bundle_obj = {}
    if os.path.exists(bundle_p):
        raw_b = open(bundle_p, "r", encoding="utf-8").read()
        mb = re.search(r"window\.CR_SAMPLE\s*=\s*(\{.*\})\s*;?\s*$", raw_b, re.S)
        if mb:
            bundle_obj = json.loads(mb.group(1))
            bars_map.update(bundle_obj.get("BARS") or {})
    if os.path.exists(wb4y_p):
        wb = load_json(wb4y_p, {})
        for sym, rows in (wb.get("bars") or wb or {}).items():
            if isinstance(rows, list) and rows and isinstance(rows[0], list):
                conv = [{"time": r[0], "open": r[1], "high": r[2], "low": r[3], "close": r[4], "volume": r[5] if len(r) > 5 else 0} for r in rows]
                if len(conv) >= len(bars_map.get(sym) or []):
                    bars_map[sym] = conv

    def _flatten_rebut_field(val):
        if isinstance(val, str):
            return val
        if isinstance(val, dict):
            parts = []
            for k in ("title", "text", "body", "summary"):
                if val.get(k):
                    parts.append(str(val[k]).strip())
            if val.get("new_evidence"):
                ne = val["new_evidence"]
                if isinstance(ne, list):
                    parts.append(" ".join(str(x).strip() for x in ne if x))
                else:
                    parts.append(str(ne).strip())
            cites = val.get("cite") or val.get("cites")
            c_str = ""
            if isinstance(cites, list):
                c_str = "".join(f"[{x}]" for x in cites if x is not None)
            elif cites is not None:
                c_str = f"[{cites}]"
            joined = " ".join(p for p in parts if p)
            return f"{joined}{c_str}" if (joined and c_str and c_str not in joined) else joined
        if isinstance(val, list):
            parts = []
            for it in val:
                if isinstance(it, dict):
                    parts.append(_flatten_rebut_field(it))
                elif it:
                    parts.append(str(it))
            return " ".join(p for p in parts if p)
        return str(val or "")

    for b in blocks:
        if not isinstance(b, dict):
            continue
        bt = b.get("type")
        if bt == "rule_line":
            pb_id = b.get("playbook_id") or b.get("playbook") or ""
            rk = b.get("kind") or b.get("rule") or "kill"
            b["playbook_id"] = pb_id
            b["kind"] = rk
            b["text"] = qe.format_rule_line(tmp_doc, pb_id, rk)
        elif bt == "earnings_track":
            if not b.get("reports") and isinstance(b.get("quarters"), list):
                b["reports"] = b.pop("quarters")
            if not b.get("peers"):
                lifted = []
                for r in (b.get("reports") or []):
                    for p in (r.get("peers") or []):
                        if p and p not in lifted:
                            lifted.append(p)
                if lifted:
                    b["peers"] = lifted
            tk = str(b.get("ticker") or b.get("dissection_ticker") or "").upper()
            for r in (b.get("reports") or []):
                if r.get("date") and tk in bars_map and "SPY" in bars_map:
                    rx = qe.compute_earnings_reaction(tk, str(r["date"]), r.get("timing") or "AMC", bars_map)
                    if rx.get("ex_spy_pp") is not None:
                        r["reaction_ex_spy"] = rx["ex_spy_pp"]
                        r["timing"] = rx["timing"]
        elif bt == "cash_clock":
            if not b.get("rows") and (isinstance(b.get("in"), list) or isinstance(b.get("out"), list)):
                tk = str(b.get("ticker") or b.get("dissection_ticker") or "").upper()
                def _norm_lane(arr):
                    out_l = []
                    for it in (arr or []):
                        if isinstance(it, dict):
                            out_l.append({
                                "t": str(it.get("t") or ""),
                                "amt": str(it.get("amt") or it.get("value") or it.get("note") or ""),
                                "label": str(it.get("label") or ""),
                                "cite": it.get("cite"),
                            })
                    return out_l
                b["rows"] = [{"ticker": tk, "in": _norm_lane(b.get("in")), "out": _norm_lane(b.get("out"))}]
        elif bt == "supply_map":
            if not b.get("tiers") and isinstance(b.get("nodes"), list):
                groups = {}
                order = []
                LAYER_LABELS = {
                    "upstream": "원자재 · 부품 공급", "input": "원자재 · 기초 입력",
                    "peer": "인접 발전 · 시공 축", "core": "핵심 병목 · 제조",
                    "bottleneck": "핵심 병목", "downstream": "고객 · 데이터센터 · 전력망",
                    "output": "최종 수요처", "end": "최종 수요 · 데이터센터",
                }
                for n in b["nodes"]:
                    if not isinstance(n, dict):
                        continue
                    lk = str(n.get("layer") or n.get("role") or "core").lower()
                    if lk not in groups:
                        groups[lk] = []
                        order.append(lk)
                    groups[lk].append({
                        "ticker": n.get("ticker") or "",
                        "label": n.get("label") or "",
                        "note": n.get("note") or n.get("detail") or "",
                        "bottleneck": bool(n.get("bottleneck") or lk == "bottleneck"),
                        "cite": n.get("cite"),
                    })
                b["tiers"] = [{"name": LAYER_LABELS.get(k, k), "nodes": groups[k]} for k in order]
        elif bt == "est_vs_price":
            if not b.get("ticker") and b.get("dissection_ticker"):
                b["ticker"] = b["dissection_ticker"]
        elif bt == "filing_excerpt":
            if not b.get("doc"):
                b["doc"] = b.get("source") or b.get("title") or ""
        elif bt == "rel_bars":
            if not b.get("symbols") and isinstance(b.get("items"), list):
                b["symbols"] = [it.get("symbol") for it in b["items"] if isinstance(it, dict) and it.get("symbol")]
        elif bt == "callout":
            if b.get("variant") == "rebuttal":
                b["counter_evidence"] = _flatten_rebut_field(b.get("counter_evidence"))
                b["rebuttal"] = _flatten_rebut_field(b.get("rebuttal"))
                b["break_trigger"] = _flatten_rebut_field(b.get("break_trigger"))
            elif not b.get("text") and b.get("body"):
                b["text"] = str(b["body"])
        elif bt == "quarter_calendar":
            for ev in (b.get("events") or []):
                if isinstance(ev, dict):
                    if not ev.get("name") and ev.get("event"):
                        ev["name"] = ev["event"]
                    if not ev.get("tests") and ev.get("playbooks"):
                        ev["tests"] = ev["playbooks"]
                    if not ev.get("note") and ev.get("date_type"):
                        ev["note"] = ev["date_type"]
        elif bt == "event_table":
            norm_rows = []
            for r in (b.get("rows") or []):
                if isinstance(r, dict) and "trigger" not in r and "what" in r:
                    exp = r.get("expect") or {}
                    leans = " / ".join(f"{k}: {v}" for k, v in exp.items()) if isinstance(exp, dict) else str(exp)
                    norm_rows.append({
                        "trigger": f"{r.get('date', '')} · {r.get('what', '')}".strip(" ·"),
                        "leans": leans,
                        "impact": r.get("why") or "",
                        "watch": ", ".join(r.get("ids") or []) if r.get("ids") else "1차 공시·발표치 확인",
                    })
                else:
                    norm_rows.append(r)
            b["rows"] = norm_rows
        elif bt == "reaction_map":
            # 실제 12/11 ticker_rel_perf + 1차 공시 확정 수주·청구액·가이던스 성장률 기반 비교군 산점도
            rel_all = facts_doc.get("ticker_rel_perf") or {}
            dtk = str(b.get("dissection_ticker") or "").upper()
            cand_x = [
                ("GEV", 31.2),   # 수주잔고 연초비 $150.2B->$197B (+31.2%)
                ("ETN", 46.0),   # Electrical 전체 수주잔고 YoY (+46.0%)
                ("PWR", 44.8),   # 수주잔고 연초비 $43.98B->$63.7B (+44.8%)
                ("FTNT", 29.0),  # Q3 청구액 YoY (+29.0%, 매출 +20.5%)
                ("CRWD", 27.0),  # FY27 Q3 Ending ARR YoY (+27.0%)
                ("PANW", 26.5),  # FY27 연간 매출 가이던스 중앙값 YoY (+26.5%)
            ]
            b["x_label"] = "1차 공시 핵심 선행지표 성장률 (수주잔고·청구액·ARR·연간 가이던스, %)"
            b["y_label"] = "3개월 SPY 대비 초과수익 (%p · 12/11 마감)"
            b["items"] = [t for t, _ in cand_x]
            b["points"] = [
                {"ticker": t, "x": xv, "y": float(rel_all[t]["ex_spy_3m"])}
                for t, xv in cand_x if t in rel_all and rel_all[t].get("ex_spy_3m") is not None
            ]
            b["highlight"] = [dtk] if dtk in ("GEV", "ETN") else ["GEV", "ETN"]
            b["used_fallback"] = True
            b["fallback_note"] = "컨센서스 추정치 60일 이력 누적 전이라 가로축은 1차 공시 선행지표(수주잔고·청구액·ARR·연간 가이던스 성장률, 중앙값 +30.1%), 세로축은 12/11 마감 3개월 SPY 초과수익(중앙값 +4.38%p)으로 그렸어요."
            # 원시 내부 코드가 남은 임시 rows가 있으면 제거해 표/출처 충돌 방지
            b.pop("rows", None)
            b.pop("columns", None)

    meta = dict((judge_2c or {}).get("meta") or {})
    meta["quarter"] = quarter
    meta["format"] = "v2.3"
    meta["revision"] = "v2" if revise_base else meta.get("revision", "v1")
    meta["status"] = "draft"
    meta["published_at"] = None
    meta["lock_sha256"] = None
    meta.setdefault("draft_asof", facts_doc.get("market_date") or dt.date.today().isoformat())
    meta.setdefault("superseded", list(((revise_base or {}).get("meta") or {}).get("superseded") or []))

    merged_doc = {
        "meta": meta,
        "macro_regime_snapshot": facts_doc.get("macro_regime_snapshot") or {},
        "playbooks": playbooks,
        "redteam_estimate": (redteam_2b or {}).get("redteam_estimate") or {},
        "review_4q": _remap_footnotes_in_node((review_1b or {}).get("review_4q") or {}, m_rev),
        "candidate_table": _remap_footnotes_in_node((judge_2c or {}).get("candidate_table") or [], m_j),
        "dissection_targets": _remap_footnotes_in_node(list((judge_2c or {}).get("dissection_targets") or []), m_j),
        "dissection_one_liners": _remap_footnotes_in_node((judge_2c or {}).get("dissection_one_liners") or [], m_j),
        "big_predictions": _remap_footnotes_in_node((judge_2c or {}).get("big_predictions") or [], m_j),
        "slowdown_proposal_reason": _remap_footnotes_in_node((judge_2c or {}).get("slowdown_proposal_reason") or "", m_j),
        "dissections": [
            {"ticker": tk, "sections": (d_doc or {}).get("sections") or {}}
            for tk, d_doc in (dissections_3b or {}).items()
        ],
        "story_blocks": blocks,
        "watchlist_suggestions": (judge_2c or {}).get("watchlist_suggestions") or [],
        "citations": clean_cites,
        "writer_model": "opus",
        "writer_generated_at": dt.datetime.now().isoformat(timespec="seconds"),
    }
    # visual_snapshot 자동 첨부 (Q4 · Q9 · Q11 · Q14 및 자체 완결 렌더링용)
    try:
        facts_daily = load_json(os.path.join(DATA_DIR, "facts.json"), {})
        fred_map = qe.load_fred_map(facts_daily, bundle_p)
        all_fds = dict((bundle_obj.get("FACTS_STATIC") or {}).get("fundamentals") or {})
        all_fds.update(facts_doc.get("fundamentals") or {})
        est_hist = load_json(os.path.join(DATA_DIR, "est_hist.json"), {})
        merged_doc["visual_snapshot"] = qe.build_visual_snapshot(
            merged_doc,
            facts_doc,
            bars_map=bars_map,
            fundamentals_map=all_fds,
            ratesens_doc=(facts_daily.get("visual_data") or {}).get("ratesens") or facts_daily.get("ratesens"),
            fred_map=fred_map,
            estimates_map=est_hist,
            asof=meta.get("draft_asof") or facts_doc.get("market_date"),
        )
    except Exception as _e:
        print(f"  [경고] visual_snapshot 빌드 생략: {_e}", flush=True)
    return merged_doc


def run_quarterly_v23_pipeline(
    quarter: str,
    timeout: int,
    output_path: str,
    resume: bool = True,
    steps_filter=None,
    revise_base_path: str = None,
    allowed_changes_path: str = None,
    fix_feedback: str = None,
    runner_override=None,
    state_root: str = None,
):
    """분기 전망 v2.3 8~9회 분리 Opus 세션 오케스트레이터 — 단계별 자동 저장 및 --resume 재개 지원."""
    store = V23CheckpointStore(quarter, state_root=state_root)
    facts_doc = load_json(os.path.join(DATA_DIR, "quarterly_facts.json"), {})
    news_p = os.path.join(DATA_DIR, "quarterly_news.md")
    news_md = load_text(news_p) if os.path.exists(news_p) else ""
    rev_p = os.path.join(DATA_DIR, "quarterly_review_4q.md")
    review_md = load_text(rev_p) if os.path.exists(rev_p) else ""
    revise_base = load_json(revise_base_path, None) if revise_base_path else None
    claude_bin = None if runner_override else find_claude_cli()
    env = None if runner_override else build_clean_env()
    if not runner_override and not claude_bin:
        raise RuntimeError("Claude Code CLI(claude)를 찾지 못했습니다. 분기 전망은 폴백 없이 중단합니다.")

    def _want(step_id: str) -> bool:
        return (not steps_filter) or (step_id in steps_filter)

    def _run_step(step_id: str, prompt_text: str) -> dict:
        if resume and store.has_step(step_id):
            print(f"  [RESUME SKIP] {step_id} — 기존 체크포인트 사용({os.path.relpath(store.step_path(step_id), ROOT)})", flush=True)
            return store.load_step(step_id)
        attempt_no = store.bump_attempt(step_id, max_attempts=3)
        try:
            if runner_override:
                res = runner_override(step_id, prompt_text)
            else:
                # 분기 모드는 오직 Opus 단독 호출 — Sonnet/Neon 폴백 경로 없음
                res = _invoke_opus_quarterly_step(f"v2.3-{step_id} (#{attempt_no})", prompt_text, timeout)
            store.save_step(step_id, res)
            print(f"  [SAVED] {step_id} -> {os.path.relpath(store.step_path(step_id), ROOT)}", flush=True)
            return res
        except Exception as e:
            store.mark_failed(step_id, str(e))
            raise RuntimeError(f"v2.3 단계 '{step_id}' 실패 (시도 {attempt_no}/3 · 이후 --resume으로 이 단계부터 이어서 실행 가능): {e}") from e

    # 1b: 네 분기 복기 (Opus R · 판정/베팅 정보 완전 차단)
    review_1b = store.load_step("1b") if store.has_step("1b") else None
    if _want("1b"):
        p_1b = (
            "당신은 분기 전망 v2.3의 [1b 복기 세션(Opus R)]입니다. 아직 판정과 베팅이 전혀 정해지지 않았습니다.\n"
            "반드시 설명 없이 순수 JSON 객체 하나만 출력하세요.\n"
            "## 필수 출력 JSON 구조\n"
            '{\n'
            '  "review_4q": {\n'
            '    "quarters": [ /* 2026-Q1, 2026-Q2, 2026-Q3, 2026-Q4 4장 모두 균등 분량·출처 */\n'
            '      {"q":"2026-Q1","belief":"...","belief_cite":[1],"outcome":"...","why":"...","gap":"...","flow":"...","our_report":"(Q4만 기재, 나머지는 빈 문자열)","implication":"..."}\n'
            '    ],\n'
            '    "patterns": ["네 분기에 되풀이된 패턴 2~3개"],\n'
            '    "same_vs_diff": [["구분","그때(2026 Q1~Q3)","지금(2026 Q4 12/11)"]]\n'
            '  },\n'
            '  "story_blocks": [\n'
            '    {"type":"heading","kicker":"00","text":"지난 네 분기 복기"},\n'
            '    {"type":"claim","text":"네 분기를 관통하는 핵심 결론 1~2문장"},\n'
            '    {"type":"quarter_strip","title":"2026년 최근 네 분기 시장 숫자","quarters":[\n'
            '      {"q":"2026-Q1","line":"한 줄 요약","cite":[1],"metrics":[{"name":"SPY","fact":"quarters.2026-Q1.indices.SPY.ret","unit":"%"},{"name":"SMH","fact":"quarters.2026-Q1.indices.SMH.ret","unit":"%"},{"name":"IGV","fact":"quarters.2026-Q1.indices.IGV.ret","unit":"%"}]}\n'
            '      /* 4분기 모두, metrics의 모든 숫자는 반드시 visual_snapshot의 fact 경로(quarters.2026-Qn.indices.XXX.ret 등)만 사용! */\n'
            '    ],"caption":"그림이 보여 주는 주장 1~2문장"},\n'
            '    {"type":"leadership_heatmap","title":"섹터·스타일 분기별 SPY 대비 초과수익 열지도","rows":["XLK","XLF","XLE","XLI","XLV","XLP","SMH","IGV"],"quarters":["2026-Q1","2026-Q2","2026-Q3","2026-Q4"],"caption":"주장 1~2문장"},\n'
            '    {"type":"belief_vs_outcome","title":"분기별 시장이 믿은 것 vs 실제 결과","rows":[\n'
            '      {"q":"2026-Q1","belief":"...","belief_cite":[1],"outcome":"...","outcome_fact":"quarters.2026-Q1.indices.SPY.ret","outcome_cite":[2],"gap":"..."}\n'
            '      /* 4분기 모두! belief_cite의 출처 date는 반드시 그 분기 시작일 -30일 ~ +21일 이내! */\n'
            '    ],"caption":"주장 1~2문장"},\n'
            '    {"type":"paragraph","text":"네 분기 되풀이 패턴과 우리 4분기 채점 기록(적중률 80%, 5건 중 4건, 표본 부족 · 참고용) 요약 (4문장 안팎)"},\n'
            '    {"type":"data_table","kind":"custom","title":"그때와 지금의 같은 점 · 다른 점","columns":["비교 축","지난 분기들(Q1~Q3)","지금(Q4 · 12/11 기준)"],"rows":[...],"caption":"주장 1~2문장"}\n'
            '  ],\n'
            '  "citations": [{"id":1,"grade":"기관","tier":1,"source":"...","title":"...","date":"YYYY-MM-DD"}]\n'
            '}\n'
            "## 절대 규칙 (Q2·Q4·Q7·Q13·C4)\n"
            "- 밸류에이션 표현(싸다·비싸다·저평가·고평가·착각), 매매 지시, '사용자' 호칭, 도구 이름(Python·판정관·장부·스냅샷), 헤지 겹침 금지. 쉬운 한국어 '~요'체.\n"
            "- HY OAS(3.76%)는 반드시 '(12/10 기준)' 날짜 꼬리표 병기(당일 표현과 혼용 금지).\n"
            "- 모든 citations[]에 정확한 date(YYYY-MM-DD) 필수. 각 분기 belief_cite 출처의 date는 반드시 허용 창(Q1: 2025-12-02~2026-01-22, Q2: 2026-03-02~2026-04-22, Q3: 2026-06-01~2026-07-22, Q4: 2026-09-01~2026-10-22) 안이어야 함!\n"
            f"## 4분기 스냅샷 확정 숫자 (quarters)\n{json.dumps(facts_doc.get('quarters') or [], ensure_ascii=False)}\n"
            f"## 복기 조사 메모 (data/quarterly_review_4q.md)\n{review_md}\n"
        )
        review_1b = _run_step("1b", p_1b)

    # 2a: 판정 초안 (Opus A)
    dossier_main_p = os.path.join(DATA_DIR, "quarterly_dossier.md")
    dossier_main_md = load_text(dossier_main_p) if os.path.exists(dossier_main_p) else ""
    dossiers_dir = os.path.join(DATA_DIR, "quarterly_dossier")
    dossier_summaries = []
    if os.path.isdir(dossiers_dir):
        for fn in sorted(os.listdir(dossiers_dir)):
            if fn.endswith(".md"):
                dossier_summaries.append(f"### {fn}\n" + load_text(os.path.join(dossiers_dir, fn))[:4500])
    dossiers_blob = "\n\n".join(dossier_summaries)

    judge_2a = store.load_step("2a") if store.has_step("2a") else None
    if _want("2a"):
        p_2a = (
            "당신은 분기 전망 v2.3의 [2a 판정 세션(Opus A)]입니다.\n"
            "중요: 도구(파일 읽기·검색·명령 실행 등)를 절대 호출하지 마세요. 필요한 모든 자료가 아래에 포함돼 있습니다. 1턴 안에 설명 없이 오직 순수 JSON 객체 하나만 출력하세요.\n"
            "## 임무\n"
            "1. v1의 BASE·PIVOT·STRESS 기계 조건(kill_switch·activation_trigger·milestones)은 절대 바꾸지 말고 그대로 유지하세요.\n"
            "2. 새 4번째 갈래 `SLOWDOWN`(경기가 식어 금리는 내리지만 신용은 나빠지는 길, role='SLOWDOWN', state='STANDBY')을 추가해 총 4개 플레이북(확률 합 100, ACTIVE는 확률 최고 1개, 동률 시 STRESS>SLOWDOWN>BASE>PIVOT)을 만드세요.\n"
            "   - SLOWDOWN의 premise_tags는 ACTIVE(BASE)의 core_tags(['rates','credit']) 중 최소 1개에서 달라야 함(예: rates='RECESSION_EASING', credit='STRESS_WIDENING', ai_capex='PLATEAU_DIGEST', earnings='MARGIN_SQUEEZE', liquidity='NEUTRAL_FLAT').\n"
            "   - SLOWDOWN의 long_axes 바구니 종목(예: FNV·WPM)은 다른 플레이북 바구니와 겹치면 안 되며(Q1), 반드시 citations[]에 1차 실적/10-Q 출처가 있어야 함.\n"
            "3. 기업 해부 후보 6개(GEV·ETN·PWR·CRWD·AVGO·PANW)를 검토해 `candidate_table`(종목, 유형①~④, 반응 간극 숫자, 선정/탈락 이유)을 만들고, 최종 해부 대상 2~3개(`dissection_targets: [ticker,...]` 및 `dissection_one_liners`)를 뽑으세요.\n"
            "   - 6-2 반응 간극 기준: 비교군 안에서 x(가이던스 상향폭/수주잔고 증가율/실적 가속) ≥ 중앙값 AND y(3M SPY 대비 %p) ≤ 중앙값인 종목만 '아직 반응하지 않았다'로 선정! (이미 3M +24.9%p 오른 PANW 등에 '아직 반응하지 않았다' 금지! 유형 ② 잠긴 수요 / ③ 비용 역전 / ④ 정책 지출은 정직하게 구분.)\n"
            "4. 08막 `quarter_calendar`(2027-03-20 3월호 전까지)와 `event_table`(6~8줄: trigger, leans, impact, watch) 초안을 작성하세요.\n"
            "## 필수 키: playbooks(4개), active_premise, candidate_table, dissection_targets, dissection_one_liners, quarter_calendar, event_table, watchlist_suggestions, citations(date 필수)\n"
            f"## 기존 잠금 v1 playbooks (BASE·PIVOT·STRESS 조건 절대 불변)\n{json.dumps((revise_base or {}).get('playbooks') or [], ensure_ascii=False)}\n"
            f"## 1b 복기 요약\n{json.dumps((review_1b or {}).get('review_4q') or {}, ensure_ascii=False)[:6000]}\n"
            f"## 거시·상대수익 사실\n{json.dumps({k: facts_doc.get(k) for k in ('market_date','macro_regime_snapshot','top_layer_etf_rel')}, ensure_ascii=False)[:10000]}\n"
            f"## 세상의 판 & 뉴스\n{dossier_main_md[:7000]}\n{news_md[:7000]}\n"
            f"## 후보 기업별 심층 조사\n{dossiers_blob[:22000]}\n"
        )
        judge_2a = _run_step("2a", p_2a)

    # 2b: 레드팀 (Opus B · A의 추론 비공개)
    redteam_2b = store.load_step("2b") if store.has_step("2b") else None
    if _want("2b"):
        active_brief = {
            "active_premise": ((judge_2a or {}).get("active_premise") or {}),
            "dissection_one_liners": ((judge_2a or {}).get("dissection_one_liners") or []),
            "dissection_targets": ((judge_2a or {}).get("dissection_targets") or []),
        }
        p_2b = (
            "당신은 분기 전망 v2.3의 [2b 레드팀 세션(Opus B)]입니다. A의 추론과 확률은 비공개입니다.\n"
            "중요: 도구(파일 읽기·검색·명령 실행 등)를 절대 호출하지 마세요. 필요한 모든 자료가 아래에 포함돼 있습니다. 1턴 안에 설명 없이 오직 순수 JSON 객체 하나만 출력하세요.\n"
            "## 임무\n"
            "1. ACTIVE 전제에 대한 1차 출처 기반 정면 반론 3개 이상(`counter_arguments[]`, 그중 1개는 해부 대상 전체를 동시에 흔드는 공통 위험 필수).\n"
            "2. 해부 대상 종목별 약세 논리 1~2개(`bear_cases: {TICKER: [{title, counter_evidence, primary_source, date, cite_id}]}`) — 반드시 1차 공시·실적·리스크 요인 근거.\n"
            "3. 위·아래 두 방향 사전 부검(`premortem_downside`, `premortem_upside`).\n"
            "4. 독립 확률 추정(`redteam_estimate: {BASE, PIVOT, SLOWDOWN, STRESS}`, 합 100).\n"
            "5. SLOWDOWN·PIVOT·STRESS 보강 의견(`alt_playbook_notes`).\n"
            "6. 모든 citations[]에 date(YYYY-MM-DD) 필수.\n"
            f"## ACTIVE 전제 & 해부 주장 한 줄\n{json.dumps(active_brief, ensure_ascii=False)}\n"
            f"## 1b 복기 요약\n{json.dumps((review_1b or {}).get('review_4q') or {}, ensure_ascii=False)[:6000]}\n"
            f"## 세상의 판 & 뉴스 & 후보 심층 조사\n{dossier_main_md[:7000]}\n{news_md[:7000]}\n{dossiers_blob[:20000]}\n"
        )
        redteam_2b = _run_step("2b", p_2b)

    # 2c: 최종 확정 (Opus A)
    judge_2c = store.load_step("2c") if store.has_step("2c") else None
    if _want("2c"):
        p_2c = (
            "당신은 분기 전망 v2.3의 [2c 확정 세션(Opus A)]입니다.\n"
            "중요: 도구(파일 읽기·검색·명령 실행 등)를 절대 호출하지 마세요. 필요한 모든 자료가 아래에 포함돼 있습니다. 1턴 안에 설명 없이 오직 순수 JSON 객체 하나만 출력하세요.\n"
            "## 절대 준수\n"
            "1. v1의 BASE·PIVOT·STRESS `kill_switch`·`activation_trigger`·`milestones` 값은 1글자도 바꾸지 말고 그대로 유지하세요!\n"
            "2. 4개 플레이북(`BASE`·`PIVOT`·`SLOWDOWN`·`STRESS`) 최종 확률(합 100), ACTIVE(확률 최고 1개), SLOWDOWN 조건 제안(근거 포함 `slowdown_proposal_reason`), 최종 해부 대상 2~3개(`dissection_targets`), 확정 `candidate_table`, `quarter_calendar`(2027-03-20 3월호 전까지 일정), `event_table`(6~8줄), `big_predictions`(01막 큰 예측 1~3개), `meta` (`title`, `subtitle`)를 확정하세요.\n"
            "3. 레드팀 추정과 15%p 넘게 다르면 `prob_gap_reason`에 사유를 적으세요.\n"
            "4. 모든 플레이북 바구니 종목은 서로 겹치면 안 되며(Q1), 각 바구니 종목에 대응하는 1차 실적/10-Q/가이던스 출처가 `evidence[]`와 `citations[]`(date 필수)에 모두 있어야 합니다.\n"
            f"## 기존 잠금 v1 playbooks (BASE·PIVOT·STRESS 조건 절대 불변)\n{json.dumps((revise_base or {}).get('playbooks') or [], ensure_ascii=False)}\n"
            f"## 2a 초안\n{json.dumps(judge_2a or {}, ensure_ascii=False)[:20000]}\n"
            f"## 2b 레드팀\n{json.dumps(redteam_2b or {}, ensure_ascii=False)[:18000]}\n"
            f"{('## 사용자/감사 피드백\n' + fix_feedback + '\n') if fix_feedback else ''}"
        )
        judge_2c = _run_step("2c", p_2c)
        # v1 잠금 조건 불변 강제 검증 (BASE·PIVOT·STRESS kill_switch/activation_trigger/milestones)
        if revise_base and isinstance(judge_2c.get("playbooks"), list):
            v1_by_id = {p["id"]: p for p in (revise_base.get("playbooks") or []) if isinstance(p, dict) and p.get("id")}
            for pb in judge_2c["playbooks"]:
                pid = pb.get("id")
                if pid in v1_by_id:
                    for lock_k in ("kill_switch", "activation_trigger", "milestones"):
                        pb[lock_k] = copy.deepcopy(v1_by_id[pid].get(lock_k))
            store.save_step("2c", judge_2c)
        if revise_base and allowed_changes_path:
            allowed_keys = load_json(allowed_changes_path, [])
            diff_res = compare_quarterly_revision(revise_base, judge_2c, allowed_keys)
            if not diff_res["passed"]:
                raise RuntimeError(f"2c 개정 요청 외 변경 감지: {diff_res['unexpected_changes']}")

    # 3a: 00막 연결 + 01~03막 집필 (레드팀 원문 차단)
    acts_3a = store.load_step("3a") if store.has_step("3a") else None
    if _want("3a"):
        p_3a = (
            "당신은 분기 전망 v2.3의 [3a 집필 세션]입니다. 레드팀 원문은 차단됩니다.\n"
            "중요: 도구(파일 읽기·검색·명령 실행 등)를 절대 호출하지 마세요. 필요한 모든 자료가 아래에 포함돼 있습니다. 1턴 안에 설명 없이 오직 순수 JSON 객체 하나만 출력하세요.\n"
            "## 작성 범위: 00막 복기→베팅 연결 문단 + 01막(우리의 베팅) + 02막(왜 지금 이 판인가) + 03막(시장이 믿는 것 vs 우리)\n"
            "## 필수 구성\n"
            "- 01막: 첫 문장은 단정형 베팅 + 숫자로 된 큰 예측 하나(`claim` 블록) + 대표 `causal_chain` + 복기 연결 꼬리표 `(복기 · 2026년 N분기)`와 그때와 지금의 다른 점 1줄.\n"
            "- 02막: `causal_chain`(또는 거시 인과 문단), `macro_strip`(2~4개 ID: `us02y`,`hy_oas`,`net_liq`,`copper` 등), 섹터 ETF `data_table`(1M·3M 두 칸만!).\n"
            "- 03막: 시장 vs 우리 간극 `data_table`(간극마다 '시장이 맞다면 시장은 무엇을 알고 있나' 필수!) + 비교군 `reaction_map`(items/points/highlight/used_fallback/fallback_note 필수!) + `rel_bars`(window는 반드시 `3m`!).\n"
            "## 절대 규칙 (Q2·Q3·Q4·Q7·Q8·Q11·Q12·C4)\n"
            "- 확률 숫자는 본문에 쓰지 말고 '우리는 이 길에 건다'처럼 단정형으로. 헤지 겹침 금지. 밸류에이션·매매지시 금지.\n"
            "- 문단에 킬/승격 문턱 숫자(4.35, 4.45, 4.75, 480, 395 등)와 전환 동사('넘어가·접어·종료·승격')를 절대 함께 쓰지 말 것(Q12)! 대체 갈래 이야기는 06막 몫.\n"
            "- HY OAS(3.76%)는 반드시 '(12/10 기준)' 날짜 꼬리표 병기.\n"
            "- '아직 반응하지 않았다·덜 올랐다' 표현은 반드시 reaction_map에서 x ≥ 중앙값 AND y ≤ 중앙값인 종목에만 사용(Q11)!\n"
            "- 5일·5거래일·하루 새 성과 표현 금지(Q8). 회사는 이름과 한 줄만(깊은 해부는 04~05막 몫).\n"
            "- 모든 citations[]에 date(YYYY-MM-DD) 필수.\n"
            "## 출력 JSON: {\"story_blocks\": [...], \"citations\": [...]}\n"
            f"## 확정 판정(2c)\n{json.dumps(judge_2c or {}, ensure_ascii=False)[:18000]}\n"
            f"## 복기 요약(1b)\n{json.dumps((review_1b or {}).get('review_4q') or {}, ensure_ascii=False)[:6000]}\n"
            f"## 세상의 판 & 거시 사실\n{dossier_main_md[:8000]}\n{json.dumps({k: facts_doc.get(k) for k in ('market_date','macro_regime_snapshot','top_layer_etf_rel')}, ensure_ascii=False)[:10000]}\n"
        )
        acts_3a = _run_step("3a", p_3a)

    # 3b_<TICKER>: 회사마다 독립 Opus 세션으로 해부 저널 집필
    raw_targets = list((judge_2c or {}).get("dissection_targets") or [])
    dissections_3b = {}
    for idx_t, tk_item in enumerate(raw_targets):
        if isinstance(tk_item, dict):
            tk_u = str(tk_item.get("ticker") or "").upper().strip()
            target_spec = tk_item
        else:
            tk_u = str(tk_item).upper().strip()
            target_spec = {"ticker": tk_u}
        if not tk_u:
            continue
        step_id = f"3b_{tk_u}"
        if store.has_step(step_id) and not _want(step_id):
            dissections_3b[tk_u] = store.load_step(step_id)
            continue
        if _want(step_id) or _want("3b"):
            dossier_p = os.path.join(DATA_DIR, "quarterly_dossier", f"{tk_u}.md")
            dossier_txt = load_text(dossier_p) if os.path.exists(dossier_p) else ""
            fd_tk = (facts_doc.get("fundamentals") or {}).get(tk_u) or {}
            rel_tk = (facts_doc.get("ticker_rel_perf") or {}).get(tk_u) or {}
            act_kicker = "04" if idx_t == 0 else "05"
            p_3b = (
                f"당신은 분기 전망 v2.3의 [3b 기업 해부 세션: {tk_u}]입니다. 다른 막 본문은 차단됩니다.\n"
                "중요: 도구(파일 읽기·검색·명령 실행 등)를 절대 호출하지 마세요. 필요한 모든 자료가 아래에 포함돼 있습니다. 1턴 안에 설명 없이 오직 순수 JSON 객체 하나만 출력하세요.\n"
                f"## 작성 범위: {act_kicker}막 · 기업 해부 저널 — {tk_u} (본문 3,500~5,000자, 그림 5~7개, 문단 4문장 안팎)\n"
                "## 6-3 필수 9칸 순서 (모든 칸 누락 금지 — Q10)\n"
                "1. 한 줄 주장 (`claim` + 유형 ①병목/②잠긴 수요/③비용 역전/④정책 지출)\n"
                "2. 이 회사가 하는 일 (3문장 + `supply_map`으로 공급망과 병목 강조)\n"
                "3. 오를 수밖에 없는 증거 (`filing_excerpt` **3~5개**, 각 rows에 `[항목, 값, 전년, cite_id]`, 짧은 인용 1문장 이내, '왜 중요한가' 1줄)\n"
                "4. 최근 네 번의 실적 복기 (`earnings_track`: **정확히 4회 발표**, `date`, `period`, `fiscal_label`(비달력 회계연도면 'FY27 1분기 · 10월 결산' 형태), `timing: 'BMO'|'AMC'`, `rev`, `rev_yoy`, `op_margin`, `fcf`, `fcf_def: 'ocf_minus_capex'|'company_adjusted'`, `surprise`, `guide: {dir, val}`, `review`, `cite: [id]`, `peers: [1~2곳]`, `peers_data`, `summary` 3줄 — 주가 반응 `reaction_ex_spy`는 Python이 자동 채우므로 생략하거나 null)\n"
                "5. 돈의 길 (`cash_clock` — out/in 모든 항목에 반드시 `cite: [id]` 필수! Q7)\n"
                "6. 시장이 아직 반응하지 않은 증거 (`reaction_map` + `est_vs_price`, 추정치 이력 60일 미만이면 `used_fallback: true`와 `fallback_note` 필수! Q11)\n"
                "   - 중요: 이 종목의 3M SPY 초과수익이 비교군 중앙값보다 높으면 '아직 반응하지 않았다·덜 올랐다' 표현을 절대 쓰지 말고(Q11), 왜 잠긴 수요/비용 구조/병목이 계속 작동하는지로 서술하세요!\n"
                "7. 그런데 왜 아직 안 올랐나 / 핵심 약세 논리 (`callout` `variant: 'rebuttal'` — `counter_evidence`에 레드팀 약세 논리 원문과 1차 출처, `rebuttal`에 새 근거 1개 이상 포함한 우리 답, `break_trigger`에 숫자·날짜 조건)\n"
                "8. 무엇이 확인되면 시장이 따라오나 (날짜가 있는 촉매만)\n"
                "9. 이 이야기가 깨지는 조건 (매수·손절 지시 아닌 판단 변경 사실 조건)\n"
                "## 숫자 일관성 & 문체 규칙 (Q4·Q9·Q12·C4)\n"
                f"- 카드 최신 실적 기준 ({tk_u}): {json.dumps({k: fd_tk.get(k) for k in ('periods','period_end','revenue','op_margin','fcf','fcf_def','latest_fiscal_label','source')}, ensure_ascii=False)}\n"
                f"- 3M/6M 상대수익 ({tk_u}): {json.dumps(rel_tk, ensure_ascii=False)}\n"
                "- 본문·earnings_track·카드 매출 차이는 5% 이내(Q9). 회사 조정 FCF를 쓸 땐 반드시 '조정 FCF'로 표기하고 `fcf_def: 'company_adjusted'` 명시!\n"
                "- 분기 숫자를 쓸 땐 연간 가이던스나 전년 동기가 불리하면 반드시 함께 적을 것(감사관 1번 규칙).\n"
                "- 복기 근거를 끌어다 쓸 땐 `(복기 · 2026년 N분기)` 꼬리표와 그때와 다른 점 1줄 병기.\n"
                "- 문단에 킬/승격 문턱 숫자와 전환 동사 금지(Q12). 밸류에이션·매매지시·헤지 겹침 금지.\n"
                "## 출력 JSON: {\"sections\": {\"one_liner\":true,\"business\":true,\"evidence\":true,\"earnings_4q\":true,\"money_path\":true,\"not_priced_in\":true,\"bear_rebuttal\":true,\"catalysts\":true,\"invalidation\":true}, \"story_blocks\": [...], \"citations\": [...]}\n"
                f"## {tk_u} 심층 조사 묶음\n{dossier_txt[:24000]}\n"
                f"## 2c 확정 주장 & 2b 레드팀 약세 논리\n{json.dumps({'target_spec': target_spec, 'one_liners': (judge_2c or {}).get('dissection_one_liners'), 'bear_case': ((redteam_2b or {}).get('bear_cases') or {}).get(tk_u)}, ensure_ascii=False)[:10000]}\n"
                f"## 1b 복기 요약\n{json.dumps((review_1b or {}).get('review_4q') or {}, ensure_ascii=False)[:5000]}\n"
            )
            dissections_3b[tk_u] = _run_step(step_id, p_3b)

    # 3c: 06·07막 집필 (01~05막 본문 차단)
    acts_3c = store.load_step("3c") if store.has_step("3c") else None
    if _want("3c"):
        p_3c = (
            "당신은 분기 전망 v2.3의 [3c 집필 세션]입니다. 01~05막 본문은 차단됩니다.\n"
            "중요: 도구(파일 읽기·검색·명령 실행 등)를 절대 호출하지 마세요. 필요한 모든 자료가 아래에 포함돼 있습니다. 1턴 안에 설명 없이 오직 순수 JSON 객체 하나만 출력하세요.\n"
            "## 작성 범위: 06막(이 전제가 깨지면) + 07막(반론 → 우리 답 → 우리 답이 틀릴 조건 + 위·아래 사전 부검)\n"
            "## 필수 구성\n"
            "- 06막: `heading`(kicker '06'), `claim`, `scenario_map`(x_cut:4.45, y_cut:4.00, current_x:4.74, current_y:3.76), `threshold_gauge`, 대체 갈래(PIVOT·SLOWDOWN·STRESS)마다 1문단 + 그 길에서 이기는 회사 1~2곳 + **`rule_line` 블록**(BASE kill, PIVOT activate, SLOWDOWN activate, STRESS activate).\n"
            "  - **중요(Q12):** 킬·승격·전환의 문턱 숫자(4.35, 4.45, 4.75, 4.00, 480, 395 등)와 전환 동사('넘어가·접어·종료·승격')를 절대 `paragraph`에 직접 쓰지 말고 오직 `rule_line` 블록에만 맡기세요!\n"
            "- 07막: `heading`(kicker '07'), `callout` `variant: 'rebuttal'` **3개 이상** (반드시 1개는 해부 대상 전체를 동시에 흔드는 공통 위험! `counter_evidence`에 레드팀 원문+1차 출처, `rebuttal`에 새 근거 1개 이상 포함한 우리 답 — 복기 인용 시 `(복기 · 2026년 N분기)`와 다른 점 1줄 병기, `break_trigger`에 숫자·날짜 조건) + 위·아래 두 방향 사전 부검(`callout` `variant: 'counterview'` 또는 문단).\n"
            "- HY OAS(3.76%)는 반드시 '(12/10 기준)' 날짜 꼬리표 병기. 밸류·매매지시·헤지 겹침 금지. 모든 citations[]에 date 필수.\n"
            "## 출력 JSON: {\"story_blocks\": [...], \"citations\": [...]}\n"
            f"## 확정 판정(2c)\n{json.dumps(judge_2c or {}, ensure_ascii=False)[:18000]}\n"
            f"## 레드팀(2b)\n{json.dumps(redteam_2b or {}, ensure_ascii=False)[:18000]}\n"
            f"## 복기 요약(1b)\n{json.dumps((review_1b or {}).get('review_4q') or {}, ensure_ascii=False)[:5000]}\n"
        )
        acts_3c = _run_step("3c", p_3c)

    if _want("merge"):
        merged = _merge_v23_outputs(
            quarter, facts_doc, review_1b or {}, judge_2c or {}, redteam_2b or {},
            acts_3a or {}, dissections_3b, acts_3c or {}, revise_base=revise_base,
        )
        save_json(output_path, merged)
        print(f"OPUS QUARTERLY v2.3 MERGE OK ({quarter}): blocks={len(merged['story_blocks'])} | cites={len(merged['citations'])} | saved={os.path.relpath(output_path, ROOT)}")
        return merged
    return None


def _invoke_opus_quarterly_text_step(step_label: str, prompt: str, timeout: int, return_usage: bool = False):
    """F2 산문 · F3 편집장 등 마크다운 산문을 돌려받는 별도 OS 프로세스 Opus 호출(폴백 없음)."""
    claude_bin = find_claude_cli()
    if not claude_bin:
        raise RuntimeError("Claude Code CLI(claude.cmd / claude)를 찾지 못했습니다. (분기 모드는 폴백 없음)")
    env = build_clean_env()
    print(f"  [분기 {step_label}] 별도 OS 프로세스 호출 (--model opus, prompt={len(prompt):,}자, timeout={timeout}s)...", flush=True)
    rc, out, err, elapsed, usage = invoke_claude_once(claude_bin, "opus", prompt, env, timeout)
    if rc != 0:
        msg = (err.strip() or out.strip() or f"exit={rc}")[:400]
        raise RuntimeError(f"[{step_label}] Opus 호출 실패 (rc={rc}, {elapsed}s): {msg}")
    text = out.strip()
    if not text:
        raise RuntimeError(f"[{step_label}] Opus 빈 응답")
    tok_note = f", tokens={(usage['input']+usage['output']+usage['cache_read']+usage['cache_write']):,}" if isinstance(usage, dict) else ""
    print(f"  [분기 {step_label}] OK ({elapsed}s, {len(text):,}자{tok_note})")
    return (text, usage) if return_usage else text


V24_TYPE_CATALOG_13 = (
    "① 병목(공급 제약·납기·단가) · ② 잠긴 수요(다년 계약·RPO·선수금) · ③ 비용 구조 역전(매출>비용 레버리지) · "
    "④ 정책·법(법안·예산·규제·판결 일정) · ⑤ 회복(구조조정·이익률 턴어라운드) · ⑥ 자본 배분(자사주·부채상환·분사) · "
    "⑦ 매크로 민감도(금리·달러·원자재 방향 수혜) · ⑧ 제품·가격 주기(신제품·교체 주기·가격 인상) · "
    "⑨ 사업 구성 변화(일회→구독 전환) · ⑩ 수급(보조로만) · ⑪ 우려 해소(과도한 걱정을 반박하는 1차 숫자) · "
    "⑫ 체급·대차대조표(순현금·점유율 흡수) · ⑬ 투자 회수(설비투자 정점 통과·잉여현금 회복)"
)


def _v24_select_keys(obj: dict, keys: tuple) -> dict:
    if not isinstance(obj, dict):
        return {}
    return {k: obj[k] for k in keys if k in obj}


def _v24_pack_wide_for_prompt(wide_doc: dict) -> dict:
    """길이 자르기 없이 필요한 핵심 행·칸만 구조로 추려 넘겨요."""
    if not isinstance(wide_doc, dict):
        return {}
    keep_cols = (
        "ticker", "name", "sector", "industry", "mcap_bn", "close", "sources",
        "peer_group_label", "horiz_metric", "horiz_val", "peer_med_horiz",
        "ex_spy_3m", "peer_med_ex_spy_3m", "ex_spy_1y", "ex_spy_2y",
        "vs_52w_high_pct", "reaction_verdict", "path_sensitivity",
    )
    return {
        "asof": wide_doc.get("asof"),
        "pool_source": wide_doc.get("pool_source"),
        "liquidity_pool_count": wide_doc.get("liquidity_pool_count"),
        "top5_mcap": wide_doc.get("top5_mcap"),
        "top15_mcap": wide_doc.get("top15_mcap"),
        "source_counts": wide_doc.get("source_counts"),
        "candidates": [_v24_select_keys(c, keep_cols) for c in (wide_doc.get("candidates") or []) if isinstance(c, dict)],
    }


def _v24_pack_e3_structured(e3_res: dict, include_citations: bool = True) -> dict:
    """E3 확정 자료를 잘림 없이 구조 그대로 전달해요 (quarter_calendar·event_table·playbooks·dissections·big_predictions 100% 보존)."""
    keys = (
        "meta", "header", "playbooks", "dissection_targets", "dissections",
        "dissection_one_liners", "independent_dissections", "independent_none_reason",
        "considered_dropped", "big_predictions", "quarter_calendar", "event_table",
    )
    out = _v24_select_keys(e3_res or {}, keys)
    if include_citations and isinstance(e3_res, dict) and e3_res.get("citations"):
        out["citations"] = e3_res["citations"]
    return out


def _v24_pack_d1_structured(d1_res: dict, include_missed: bool = True) -> dict:
    keys = ("review_4q", "adverse_patterns", "citations")
    if include_missed:
        keys = keys + ("missed_winners", "missed_takeaway")
    return _v24_select_keys(d1_res or {}, keys)


def _v24_pack_e2_structured(e2_res: dict) -> dict:
    return _v24_select_keys(
        e2_res or {},
        ("counter_arguments", "bear_cases", "premortem_downside", "premortem_upside", "redteam_estimate", "alt_playbook_notes", "citations"),
    )


def _v24_pack_dossier_structured(dossiers_by_tk: dict, tickers: list = None, max_lines_per_doc: int = None) -> str:
    """필요한 종목의 dossier만 구조로 묶어 전달해요 (문장 중간 문자열 자르기 금지)."""
    tks = [t.upper() for t in (tickers or list(dossiers_by_tk.keys())) if t and t.upper() in dossiers_by_tk]
    parts = []
    for tk in tks:
        lines = dossiers_by_tk[tk].splitlines()
        if max_lines_per_doc and len(lines) > max_lines_per_doc:
            body = "\n".join(lines[:max_lines_per_doc])
        else:
            body = dossiers_by_tk[tk]
        parts.append(f"### {tk}.md\n{body}")
    return "\n\n".join(parts)


def _split_md_by_chapters(md_text: str) -> list:
    """`<!-- chapter:id=..., ... -->` 주석 기준으로 마크다운을 [(ch_id, section_text)] 리스트로 분리해요."""
    if not md_text or not md_text.strip():
        return []
    pat = re.compile(r"(?=<!--\s*chapter:id=([^\s,>]+))")
    matches = list(pat.finditer(md_text))
    if not matches:
        return [("__all__", md_text)]
    out = []
    if matches[0].start() > 0 and md_text[:matches[0].start()].strip():
        out.append(("__preamble__", md_text[:matches[0].start()].strip()))
    for i, m in enumerate(matches):
        ch_id = m.group(1).strip()
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(md_text)
        out.append((ch_id, md_text[start:end].strip()))
    return out


def _splice_md_chapters(base_md: str, updated_sections: dict) -> str:
    """기존 전체 마크다운(base_md)에서 updated_sections에 포함된 장만 교체하고 나머지 장은 바이트 그대로 유지해요."""
    parts = _split_md_by_chapters(base_md)
    if not parts:
        return "\n\n".join(v.strip() for v in updated_sections.values() if v and v.strip())
    seen = set()
    out = []
    for ch_id, body in parts:
        if ch_id in updated_sections and updated_sections[ch_id].strip():
            out.append(updated_sections[ch_id].strip())
            seen.add(ch_id)
        else:
            out.append(body)
    for ch_id, body in updated_sections.items():
        if ch_id not in seen and body and body.strip():
            out.append(body.strip())
    return "\n\n".join(out) + "\n"


def run_quarterly_v24_pipeline(
    quarter: str,
    timeout: int,
    output_path: str,
    asof: str = None,
    resume: bool = True,
    steps_filter=None,
    revise_base_path: str = None,
    fix_feedback: str = None,
    runner_override=None,
    state_root: str = None,
    review_out_dir: str = None,
    fix_round: int = 0,
    revision: str = "v2-run3",
    targeted_chapters: list = None,
    full_f3: bool = False,
    targeted_audit: bool = False,
):
    """분기 전망 v2.4 전체 배선 오케스트레이터 (단계 A~I 중 D1~H 자동 연결 · 폴백 없음 · --resume 지원).

    실제로 불러오는 지시문 파일:
      - D1 (Opus R 복기): docs/01_constitution.md + 3_writer.md (분기: 공통+분기 구간)
      - D2 (Opus A 판정): docs/01_constitution.md + 2_judge.md (분기 구간)
      - D3 (Python): quarterly_engine.detect_month_bound_conditions + test_path_reachability (Q18)
      - E1 관문 (Python): check_quarterly.check_q15 (dossier 검색 20회·원문 10개 하한)
      - E2 (Opus B 레드팀): docs/01_constitution.md + 2_judge.md (분기 구간, A 추론 차단)
      - E3 (Opus A 확정): docs/01_constitution.md + 2_judge.md (분기 구간) + Q17/D3 검증
      - F1 (Opus 주필 개요): docs/01_constitution.md + 3_writer.md (분기 구간)
      - F2 (Opus 저자들 분리): docs/01_constitution.md + 3_writer.md (분기 구간)
      - F3 (Opus 편집장 통독): docs/01_constitution.md + editor.md + 3_writer.md (분기 구간) + Q19 대조
      - F4 (Opus 그림 편집관): docs/01_constitution.md + figure_editor.md
      - F5 (Python 조립): quarterly_assemble.assemble_quarterly_report + check_quarterly.run_quarterly_checks (Q1~Q22)
      - G  (독립 감사관): docs/01_constitution.md + 4_auditor.md (분기 구간) + check_quarterly.audit_v24_precheck
      - H  (검토 내보내기): quarterly_assemble.export_review_bundle
    """
    sys_scripts = os.path.join(ROOT, "scripts")
    if sys_scripts not in sys.path:
        sys.path.insert(0, sys_scripts)
    import check_quarterly as cq
    import quarterly_assemble as qa
    import quarterly_candidates as qc
    import quarterly_engine as qe
    import usage_tracker as ut

    if int(fix_round or 0) > qa.MAX_G_PRIME_ROUNDS and not targeted_chapters:
        raise RuntimeError(
            f"G' 고침 횟수 상한({qa.MAX_G_PRIME_ROUNDS}회)을 초과했어요(요청: {fix_round}회) — "
            "더 돌리지 않고 남은 지적을 audit_open.md에 적어 검토 폴더로 내보내야 해요."
        )

    store = V23CheckpointStore(quarter, state_root=state_root or os.path.join(DATA_DIR, "quarterly_v24_state"))
    usage_log_path = os.path.join(store.base_dir, "usage_log.json")
    usage_log = ut.load_usage_log(usage_log_path, mode="quarterly", asof=asof)
    constitution = load_text(os.path.join(ROOT, "docs", "01_constitution.md"))
    writer_q_rules = load_writer_rules_for_mode("quarterly")
    judge_q_rules = load_judge_rules_for_mode("quarterly")
    editor_rules = load_editor_rules()
    fig_editor_rules = load_figure_editor_rules()
    auditor_q_rules = load_auditor_rules_for_mode("quarterly")

    facts_doc = load_json(os.path.join(DATA_DIR, "quarterly_facts.json"), {}) or {}
    asof = asof or facts_doc.get("market_date") or dt.date.today().isoformat()
    revise_base = load_json(revise_base_path, None) if (revise_base_path and os.path.exists(revise_base_path)) else None
    wide_path = os.path.join(store.base_dir, "candidates_wide.json")
    ps_path = os.path.join(store.base_dir, "path_sensitivity.json")
    mw_path = os.path.join(store.base_dir, "missed_winners.json")
    outside_path = os.path.join(store.base_dir, "outside_proposals.json")
    review_md_path = os.path.join(DATA_DIR, "quarterly_review_4q.md")
    shallow_path = os.path.join(DATA_DIR, "quarterly_shallow.json")
    dossiers_dir = os.path.join(DATA_DIR, "quarterly_dossier")

    def _want(step_id: str) -> bool:
        return (not steps_filter) or (step_id in steps_filter)

    def _run_json_step(step_id: str, prompt_text: str, isolated_no_tools: bool = False) -> dict:
        if resume and store.has_step(step_id):
            print(f"  [RESUME SKIP] {step_id}", flush=True)
            return store.load_step(step_id)
        attempt_no = store.bump_attempt(step_id, max_attempts=3)
        try:
            u_meta = None
            if runner_override:
                res = runner_override(step_id, prompt_text)
            else:
                res, u_meta = _invoke_opus_quarterly_step(
                    f"v2.4-{step_id} (#{attempt_no})", prompt_text, timeout,
                    return_usage=True, isolated_no_tools=isolated_no_tools,
                )
            ut.record_stage_usage(
                usage_log,
                stage=step_id,
                model="opus",
                usage=u_meta,
                fix_round=fix_round,
                recorded=isinstance(u_meta, dict),
            )
            ut.save_usage_log(usage_log_path, usage_log)
            store.save_step(step_id, res)
            return res
        except Exception as e:
            store.mark_failed(step_id, str(e))
            raise RuntimeError(f"v2.4 단계 '{step_id}' 실패 (시도 {attempt_no}/3): {e}") from e

    def _run_md_step(step_id: str, prompt_text: str) -> str:
        md_path = os.path.join(store.base_dir, f"{step_id}.md")
        if resume and os.path.exists(md_path):
            print(f"  [RESUME SKIP] {step_id}", flush=True)
            return load_text(md_path)
        attempt_no = store.bump_attempt(step_id, max_attempts=3)
        try:
            u_meta = None
            if runner_override:
                raw_res = runner_override(step_id, prompt_text)
                res = raw_res if isinstance(raw_res, str) else json.dumps(raw_res, ensure_ascii=False)
            else:
                res, u_meta = _invoke_opus_quarterly_text_step(f"v2.4-{step_id} (#{attempt_no})", prompt_text, timeout, return_usage=True)
            ut.record_stage_usage(
                usage_log,
                stage=step_id,
                model="opus",
                usage=u_meta,
                fix_round=fix_round,
                recorded=isinstance(u_meta, dict),
            )
            ut.save_usage_log(usage_log_path, usage_log)
            os.makedirs(os.path.dirname(md_path), exist_ok=True)
            with open(md_path, "w", encoding="utf-8") as f:
                f.write(res)
            return res
        except Exception as e:
            store.mark_failed(step_id, str(e))
            raise RuntimeError(f"v2.4 단계 '{step_id}' 실패 (시도 {attempt_no}/3): {e}") from e

    # A · B: 자료·갈래 민감도·놓친 승자·넓은 후보 (요청 시 자동 실행)
    if _want("A") or _want("B"):
        import tv_scan
        liq_rows, _ = tv_scan.scan_liquidity_rows(
            min_mcap=qc.CANDIDATE_CONFIG["min_mcap_usd"],
            min_val_traded=qc.CANDIDATE_CONFIG["min_val_traded_usd"],
            extra_cols=qc.WIDE_EXTRA_COLS,
        )
        rows_clean = [r for r in liq_rows if r.get("name") and str(r["name"]).upper() not in qc.DUAL_CLASS_DROP]
        top15_tks = [str(r["name"]).upper() for r in sorted(rows_clean, key=lambda x: x.get("market_cap_basic") or 0, reverse=True)[:15]]
        ps_doc = qc.compute_path_sensitivity(top15_tks, asof=asof)
        save_json(ps_path, ps_doc)
        mw_doc = qc.build_quarterly_missed_winners(asof=asof, prev_quarter_doc=revise_base)
        save_json(mw_path, mw_doc)
        outside_props = load_json(outside_path, []) or []
        wide_doc = qc.build_wide_candidates(asof=asof, liq_rows=liq_rows, path_sens=ps_doc, outside_proposals=outside_props)
        save_json(wide_path, wide_doc)
    else:
        wide_doc = load_json(wide_path, {}) or {}
        ps_doc = load_json(ps_path, {}) or {}
        mw_doc = load_json(mw_path, {}) or {}

    review_md = load_text(review_md_path) if os.path.exists(review_md_path) else ""
    shallow_doc = load_json(shallow_path, {}) or {}

    # D1: 복기 (Opus R · 새 프로세스)
    d1_res = store.load_step("D1") if store.has_step("D1") else None
    if _want("D1"):
        p_d1 = (
            f"당신은 분기 전망 v2.4의 [D1 복기 세션(Opus R)]입니다. 아직 판정과 베팅이 정해지지 않았습니다.\n"
            f"중요: 도구(파일 읽기·검색·명령 실행 등)를 절대 호출하지 마세요. 필요한 모든 자료가 아래에 포함돼 있습니다. 1턴 안에 설명 없이 오직 순수 JSON 객체 하나만 출력하세요.\n"
            f"필수 키:\n"
            f"- review_4q: {{quarters: [{{q, belief, belief_cite:[id], outcome, why, gap, flow, our_report, implication}}], patterns: [...], same_vs_diff: [[구분, 그때, 지금]]}}\n"
            f"  (Q13 필수: 각 분기 belief_cite 출처 date는 Q1 2025-12-02~2026-01-22 / Q2 2026-03-02~2026-04-22 / Q3 2026-06-01~2026-07-22 / Q4 2026-09-01~2026-10-22 범위 안!)\n"
            f"- adverse_patterns: 베팅에 불리할 수 있는 복기 패턴 1~3개 (E2 레드팀에 그대로 전달)\n"
            f"- missed_winners: 놓친 승자 초안 13종 전부 분류 [{{ticker, industry, bucket, ex_spy_q, classification('잡았다'|'후보였지만 뺐다'|'후보에도 없었다'), cause(후보에도 없었다면 '입구 없음'|'유형 없음'|'베팅 연결로 잘림'|'조사 부족'|'맞힐 수 없는 재료' 중 하나; 아래 ①~⑬ 유형 목록에 이미 있는 이유라면 절대 '유형 없음'으로 쓰지 말 것! '맞힐 수 없는 재료'는 인용 출처가 실제로 인수/임상/단발 재료를 보도한 경우에만 허용!), why_up, cite, repeatable(true|false)}}]\n"
            f"- missed_takeaway: 놓친 승자들이 우리 방법에 뜻하는 바 1문단\n"
            f"- citations: [{{id, grade('1차'|'기관'|'언론'), tier, source, title, date('YYYY-MM-DD'), url}}]\n\n"
            f"=== [오를 이유 유형 목록 (①~⑬ — 있는 유형을 '유형 없음'으로 분류하지 마세요)] ===\n{V24_TYPE_CATALOG_13}\n\n"
            f"=== [헌법] ===\n{constitution}\n\n=== [집필 지침 · 분기 모드] ===\n{writer_q_rules}\n\n"
            f"=== [4분기 스냅샷] ===\n{json.dumps(facts_doc.get('quarters') or [], ensure_ascii=False)}\n\n"
            f"=== [놓친 승자 초안 (scripts/missed.py)] ===\n{json.dumps(mw_doc, ensure_ascii=False)}\n\n"
            f"=== [복기·놓친 승자 조사 메모] ===\n{review_md}\n"
        )
        d1_res = _run_json_step("D1", p_d1)

    # D2: 판정 (Opus A · 새 프로세스 · 2_judge.md 분기 구간 로드 · 옛 확률/레드팀 숫자 전달 전면 금지!)
    d2_ran_fresh = False
    d2_res = store.load_step("D2") if store.has_step("D2") else None
    if _want("D2"):
        d2_existed = resume and store.has_step("D2")
        p_d2 = (
            f"당신은 분기 전망 v2.4의 [D2 판정 세션(Opus A)]입니다.\n"
            f"중요: 도구(파일 읽기·검색·명령 실행 등)를 절대 호출하지 마세요. 필요한 모든 자료가 아래에 포함돼 있습니다. 1턴 안에 설명 없이 오직 순수 JSON 객체 하나만 출력하세요.\n"
            f"필수 키:\n"
            f"- playbooks: 4개 [BASE, PIVOT, SLOWDOWN, STRESS], 확률 합 100. 각 갈래 필수 키: `id`, `role`('MAIN'|'PIVOT'|'SLOWDOWN'|'STRESS'), `state`('ACTIVE'|'STANDBY'|'ALERT', ACTIVE 1개 이하), `probability`(정수, 합 100), `title`, `one_liner`, `macro_premise`({{text, premise_tags:{{rates,credit,ai_capex,earnings,liquidity}}, core_tags(BASE 전용 1~2개)}}), `kill_switch`({{price:[...], auto:[...], event:[...]}}), `activation_trigger`({{combine:'all'|'any', auto:[...], event:[...]}}), `milestones`({{auto:[...], event:[...]}}).\n"
            f"  - **기계 조건 필수 형식(02_schema.md 8-2 · 필드명 엄수!):** `kill_switch.price/auto`, `activation_trigger.auto`, `milestones.auto`의 모든 항목은 반드시 `{{id, target, level(숫자), direction('above'|'below'), basis:'close', days(>=1 정수), expires:'2027-03-31', grade_rule('touch_by_expiry'|'hold_until_expiry'|'close_at_expiry')}}` 형식으로 쓰세요 (`milestones.auto`는 `horizon:'1M'|'3M'|'6M'` 추가, 비-ACTIVE 킬의 '켜진 뒤 해제'는 `after_activation:true` 추가). 허용 `target` 예: `US02Y`, `US10Y`, `BAMLH0A0HYM2`, `VIX`, `SMH`, `SPY`, `HYG/IEF`, `ICSA`, `UNRATE`, 종목 티커.\n"
            f"  - **premise_tags 고정 열거값(02_schema.md 8-3):** rates(`HIGHER_FOR_LONGER`|`REFLATION`|`HAWKISH_TIGHTENING`|`INFLATION_REACCEL`|`DISINFLATION_CUTS`|`RECESSION_EASING`|`DOVISH_PIVOT`|`RATE_PLUNGE`|`NEUTRAL_HOLD`), credit(`TIGHT_BENIGN`|`STRESS_WIDENING`|`CRUNCH_FREEZE`|`HEALING_NARROWING`), ai_capex(`ACCEL_BROAD`|`SELECTIVE_EARNERS`|`PLATEAU_DIGEST`|`CONTRACTION_CUT`), earnings(`BROAD_ACCEL`|`BIFURCATED_K`|`MARGIN_SQUEEZE`|`RECESSION_DROP`), liquidity(`EXPANDING`|`NEUTRAL_FLAT`|`DRAINING`|`EMERGENCY_INJECT`).\n"
            f"  - Q18 필수: '1월 고용' 등 특정 달 지표 금지 → '최근 3개월 평균 고용'·'실업률' 등 사용. 모든 갈래가 서로 다른 가격/지표 경로에서 먼저 ACTIVE가 될 수 있게 조건 설계!\n"
            f"  - Q24·Q25 필수: 기준일({asof})에 이미 충족된 조건(비-ACTIVE 킬의 '켜진 뒤 해제'는 `after_activation: true` 명시) 및 20일 변동폭 0.5σ 미만 문턱 금지! 금리 방향 전제가 반대인 두 갈래(예: BASE vs PIVOT, SLOWDOWN vs STRESS)가 한 상태에서 동시에 켜지지 않게 문턱을 비중복으로 분리하세요!\n"
            f"  - 주의: 옛 호 확률이나 이전 판정 확률은 제공하지 않습니다. 아래 거시·복기·후보 자료만 보고 4갈래 확률을 독립적으로 산정하세요.\n"
            f"- active_premise: {{headline, core_tags, bet_axis_keyword, thesis_summary}}\n"
            f"- narrowed_candidates: 4~6개 [{{ticker, name, kind('bet'|'independent'), types(['① 병목', ...]), bet_link(bet일 때 ACTIVE와 연결 1줄), unreacted_angle(bet이 '이미 반영'일 때: estimate_outrun | duration | next_link | dated_event 중 하나와 숫자·출처), path_independent_evidence(independent일 때: ocf_positive=true, 임상·허가·소송 배제, non_macro_primary_cite 필수, 10년 갈래 민감도 '-' 0개!), why_picked, required_type_slots([...])}}]\n"
            f"  - Q23 개정: 베팅 대표는 반드시 **종가 > 200일선**이어야 합니다(200일선 아래 종목은 온도계로만). 이미 많이 오른 종목도 `estimate_outrun`(추정치 상향 ≥ 주가 상승) · `duration`(1차 지속 증거 + 시장 기대 숫자) · `next_link`(미반영 다음 고리) · `dated_event` 중 하나를 숫자로 보이면 대표 후보가 될 수 있습니다.\n"
            f"- considered_dropped: 시총 상위 5(AAPL, MSFT, GOOGL, NVDA, AMZN) 중 narrowed_candidates에 없는 종목은 모두 빠짐없이 포함 + 기타 탈락 주요 후보 [{{ticker, mcap_bn, bull_reason, bear_reason, drop_reason}}]\n"
            f"- dissection_targets: E1 깊은 조사 후 최종 2~3개 선정 예정인 4~6개 티커 목록\n"
            f"- dissection_one_liners: [{{ticker, kind, one_liner}}]\n"
            f"- citations: [{{id, grade, tier, source, title, date, url}}]\n\n"
            f"=== [헌법] ===\n{constitution}\n\n=== [판정관 지침 · 분기 전망 v2.4 모드] ===\n{judge_q_rules}\n\n"
            f"=== [넓은 후보 (B · 30종 · 10년 갈래 민감도 포함)] ===\n{json.dumps(_v24_pack_wide_for_prompt(wide_doc), ensure_ascii=False)}\n\n"
            f"=== [얕은 조사 메모 (C)] ===\n{json.dumps(shallow_doc, ensure_ascii=False)}\n\n"
            f"=== [D1 복기 요약] ===\n{json.dumps(_v24_pack_d1_structured(d1_res, include_missed=False), ensure_ascii=False)}\n\n"
            f"=== [거시·상대수익 사실] ===\n{json.dumps(_v24_select_keys(facts_doc, ('market_date','macro_regime_snapshot','top_layer_etf_rel')), ensure_ascii=False)}\n"
        )
        d2_res = _run_json_step("D2", p_d2)
        if not d2_existed:
            d2_ran_fresh = True
            # 3장 제안 3: D2가 새로 실행됐으면 기존 E2 캐시를 폐기해 반드시 새 E2를 실행
            e2_ckpt = os.path.join(store.base_dir, "E2.json")
            if os.path.exists(e2_ckpt):
                os.remove(e2_ckpt)

    # D3: 도달 가능성 시험 (Python · Q18)
    d3_res = store.load_step("D3") if store.has_step("D3") else None
    if _want("D3"):
        d2_qdoc = {"playbooks": (d2_res or {}).get("playbooks") or []}
        month_errs = qe.detect_month_bound_conditions(d2_qdoc)
        reach = qe.test_path_reachability(d2_qdoc)
        d3_res = {"month_bound_errors": month_errs, "reachability": reach, "passed": (not month_errs and bool(reach.get("passed")))}
        store.save_step("D3", d3_res)
        if not d3_res["passed"]:
            raise RuntimeError(f"v2.4 D3 도달 가능성(Q18) 불합격: month_errs={len(month_errs)}, unreachable={reach.get('unreachable')}")

    # E1 관문: dossier 조사 하한 검사 (Q15 · 검색 기록 집계) — D2 좁힌 후보 파일만 엄격 로드
    narrowed_tks = [
        str(c.get("ticker") if isinstance(c, dict) else c).upper()
        for c in ((d2_res or {}).get("narrowed_candidates") or (d2_res or {}).get("dissection_targets") or [])
        if (isinstance(c, dict) and c.get("ticker")) or isinstance(c, str)
    ]
    dossiers_by_tk = {}
    if os.path.isdir(dossiers_dir):
        target_fns = [f"{tk}.md" for tk in narrowed_tks] if narrowed_tks else sorted(fn for fn in os.listdir(dossiers_dir) if fn.endswith(".md"))
        for fn in target_fns:
            fp = os.path.join(dossiers_dir, fn)
            if os.path.exists(fp):
                dossiers_by_tk[fn[:-3].upper()] = load_text(fp)
    dossiers_blob = _v24_pack_dossier_structured(dossiers_by_tk, max_lines_per_doc=140)
    research_meta_path = os.path.join(store.base_dir, "research_meta.json")
    research_meta = load_json(research_meta_path, None)
    if _want("E1_gate") or (_want("E2") and isinstance(research_meta, dict)):
        q15_fails = cq.check_q15(research_meta or {}, require_logs=True)
        store.save_step("E1_Q15", {"passed": len(q15_fails) == 0, "failures": q15_fails})
        if q15_fails:
            raise RuntimeError(f"v2.4 E1 조사 하한(Q15 · 검색 기록 집계) 불합격: {q15_fails[:3]}")

    # E2: 레드팀 (Opus B · 새 프로세스 · A 추론·확률 완전 차단 + CLI --tools "" + 빈 임시 cwd 격리!)
    e2_res = store.load_step("E2") if store.has_step("E2") else None
    if _want("E2"):
        active_brief = {
            "active_premise": (d2_res or {}).get("active_premise"),
            "dissection_one_liners": (d2_res or {}).get("dissection_one_liners"),
            "dissection_targets": narrowed_tks,
            "adverse_patterns_from_d1": (d1_res or {}).get("adverse_patterns"),
        }
        p_e2 = (
            f"당신은 분기 전망 v2.4의 [E2 독립 레드팀(Opus B)]입니다. A의 추론과 확률은 비공개입니다.\n"
            f"중요: 도구(파일 읽기·검색·명령 실행 등)를 절대 호출하지 마세요. 1턴 안에 설명 없이 오직 순수 JSON 객체 하나만 출력하세요 (counter_arguments, bear_cases, premortem_downside, premortem_upside, redteam_estimate, alt_playbook_notes, citations).\n"
            f"- counter_arguments: 3개 이상 (반드시 1개는 D1 불리한 패턴 유래, 1개는 해부 후보 전체를 동시에 흔드는 공통 위험 포함, 각각 1차 출처·날짜 필수)\n"
            f"- bear_cases: 후보({', '.join(narrowed_tks)}) 각각 1차 공시 기반 약세 논리\n"
            f"- redteam_estimate: {{BASE, PIVOT, SLOWDOWN, STRESS}} (합 100 · 오직 아래 거시·복기·dossier 근거만으로 독립 추정)\n\n"
            f"=== [헌법] ===\n{constitution}\n\n=== [판정관 지침 · 분기 전망 v2.4 모드] ===\n{judge_q_rules}\n\n"
            f"=== [ACTIVE 전제 · 해부 주장 · D1 불리한 패턴] ===\n{json.dumps(active_brief, ensure_ascii=False)}\n\n"
            f"=== [깊은 조사 dossier ({', '.join(dossiers_by_tk.keys())})] ===\n{dossiers_blob}\n"
        )
        e2_res = _run_json_step("E2", p_e2, isolated_no_tools=True)

    # E3: 확정 (Opus A · 새 프로세스 · 2_judge.md 분기 구간 로드) + 직후 조건 관문(Q24·Q25, 실패 시 최대 2회 E3 재호출)
    wide_by_tk_all = {str(c.get("ticker") or "").upper(): c for c in ((wide_doc or {}).get("candidates") or []) if isinstance(c, dict)}
    e3_res = store.load_step("E3") if store.has_step("E3") else None
    gate_e3_path = os.path.join(store.base_dir, "gate_e3.json")
    gate_e3_doc = load_json(gate_e3_path, None) if os.path.exists(gate_e3_path) else None
    if _want("E3") or _want("E3_gate"):
        bundle_p_e3 = os.path.join(ROOT, "app", "data", "sample_bundle.js")
        bars_e3, fred_e3 = {}, {}
        try:
            if os.path.exists(bundle_p_e3):
                mb_e3 = re.search(r"window\.CR_SAMPLE\s*=\s*(\{.*\})\s*;?\s*$", open(bundle_p_e3, "r", encoding="utf-8").read(), re.S)
                if mb_e3:
                    bars_e3 = json.loads(mb_e3.group(1)).get("BARS") or {}
            facts_daily_e3 = load_json(os.path.join(DATA_DIR, "facts.json"), {}) or {}
            fred_e3 = qe.load_fred_map(facts_daily_e3, bundle_p_e3)
        except Exception:
            pass

        d2_struct = _v24_select_keys(d2_res or {}, ("playbooks", "active_premise", "narrowed_candidates", "considered_dropped", "dissection_targets", "dissection_one_liners"))
        wide_ssot_narrowed = {tk: _v24_select_keys(wide_by_tk_all.get(tk) or {}, ("ticker", "close", "ex_spy_3m", "ex_spy_1y", "ex_spy_2y", "vs_52w_high_pct", "reaction_verdict", "path_sensitivity")) for tk in narrowed_tks}

        def _build_e3_prompt(extra_gate_fb: str = "") -> str:
            fb_parts = [x for x in (fix_feedback, extra_gate_fb) if x]
            fb_block = ("=== [수정 피드백] ===\n" + "\n\n".join(fb_parts) + "\n") if fb_parts else ""
            return (
                f"당신은 분기 전망 v2.4의 [E3 확정 판정관(Opus A)]입니다.\n"
                f"중요: 도구(파일 읽기·검색·명령 실행 등)를 절대 호출하지 마세요. 1턴 안에 설명 없이 오직 순수 JSON 객체 하나만 출력하세요 (meta, header, playbooks, dissection_targets, dissections, dissection_one_liners, independent_dissections, independent_none_reason, considered_dropped, big_predictions, quarter_calendar, event_table, citations).\n"
                f"- `header.headline`과 `meta.title`에 동일한 베팅 제목 1문장을 넣으세요.\n"
                f"- **독립 해부 강화 규칙 (Q16):** ① 영업현금흐름(OCF)이 플러스(`ocf_positive: true`, `ocf_ttm > 0`)인 회사만 가능, ② 임상·허가(FDA/NDA/PDUFA)·소송 같은 맞힐 수 없는 재료가 주된 이유면 불가, ③ 이익 변수가 금리·신용·고용이 아니라는 1차 자료(`non_macro_primary_cite`) 필수, ④ 10년 갈래 민감도에 '-' 0개. 맞는 후보가 없으면 억지로 넣지 말고 `independent_dissections: []`, `independent_none_reason: \"이번 호 독립 해부 없음 — ...\"`으로 정직하게 밝히고 탈락 사유를 `considered_dropped`에 적으세요!\n"
                f"- **큰 예측 강화 규칙 (Q17 · 정확히 3개):** ① 해부·베팅에서 뺀 종목(`considered_dropped`에만 있는 종목)으로 큰 예측을 만들지 마세요! ② **셋 중 둘 이상**은 '지금 상태가 이어진다'가 아니라 **컨센서스나 시장 가격과 다른 방향·크기**여야 해요(컨센서스 값은 1차 집계 인용, 비교 표본이 적으면 본문에 명시). ③ '회사 가이던스 상단 도달' 수준 금지 — `past_4q_vs_guide`를 적고 평소 상회 폭 초과(`exceeds_4q_beat_norm: true`) 또는 컨센서스 대비 숫자(`consensus_value` + `consensus_source`)여야 해요. ④ 킬·승격 부정형 0개. ⑤ 모든 큰 예측 `statement`·`why_bold`에 문장이 채워져 있어야 하며 `D2`·`D3`·`Python` 등 내부 단계/도구 이름을 절대 쓰지 마세요(Q4).\n"
                f"- **Q23 오른 종목 '계속 오를 이유' (개정 · 2026-12-14):** 베팅 대표 해부 대상은 반드시 **종가 > 200일선**(`vs200_pct > 0`). 반응 판정이 `'이미 반영'`이면 `unreacted_angle`에 `estimate_outrun`(`estimate_chg_pct >= price_chg_pct`, `period`, `cite`), `duration`(1차 출처 `cite` ≥ 1, `duration_horizon`, `market_expectation` 숫자), `next_link`(`next_link_verdict: '미반영'`), `dated_event` 중 하나 이상을 숫자와 출처로 반드시 채우세요!\n"
                f"- **시장 믿음 진단 정합(감사 기준 14번):** `'이미 반영'`이거나 1Y SPY 대비 상위 10%인 종목을 '시장이 차갑게 본다·외면한다'고 진단하지 마세요. 시장 믿음 진단은 날짜 찍힌 기관 의견·추정치·포지션 자료로만 세우세요.\n"
                f"- **조건 관문 (Q24·Q25):** 기준일({asof})에 이미 충족된 조건(비-ACTIVE 킬의 '켜진 뒤 해제'는 `after_activation: true` 명시) 및 20거래일 변동폭 0.5σ 미만 문턱을 금지해요. 문턱을 바꿀 때는 `level_reason` 한 줄 이유를 꼭 적으세요. 금리 방향 전제가 반대인 두 갈래(예: BASE vs PIVOT)가 한 상태에서 동시에 ACTIVE가 되는 겹침 구간도 금지해요.\n"
                f"- **1Y·2Y SPY 대비 및 52주 고점 숫자(I3):** 반드시 아래 `[candidates_wide 공식 수치]`를 그대로 쓰세요.\n"
                f"- `playbooks` 4개는 D3 도달 가능성(Q18)과 고정 열거값(Q5: `core_tags`는 반드시 `['rates', 'credit']` 등 `premise_tags` **키 이름** 1~2개)을 유지하고, `event[]` 항목은 반드시 객체(`{{id, what, source_type, check_by}}`)로 쓰세요.\n"
                f"- **해부 대상 확정(2~4개):** 베팅 대표(`kind: 'bet'`)는 반드시 **종가 > 200일선**인 종목만 올리고(200일선 아래 종목은 `considered_dropped`로 빼고 온도계로만!), 독립 해부(`kind: 'independent'`)는 베팅 바구니·베팅 공통 재검토와 완전히 분리해 표기하세요.\n"
                f"- `considered_dropped`: 시총 상위 5(AAPL, MSFT, GOOGL, NVDA, AMZN) + E1에서 탈락시킨 후보 모두 포함.\n\n"
                f"=== [헌법] ===\n{constitution}\n\n=== [판정관 지침 · 분기 전망 v2.4 모드] ===\n{judge_q_rules}\n\n"
                f"=== [candidates_wide 공식 수치 (단일 진실 원천)] ===\n{json.dumps(wide_ssot_narrowed, ensure_ascii=False)}\n\n"
                f"=== [D2 판정 초안] ===\n{json.dumps(d2_struct, ensure_ascii=False)}\n\n"
                f"=== [E2 레드팀] ===\n{json.dumps(_v24_pack_e2_structured(e2_res), ensure_ascii=False)}\n\n"
                f"=== [깊은 조사 dossier ({', '.join(dossiers_by_tk.keys())})] ===\n{dossiers_blob}\n\n"
                f"{fb_block}"
            )

        if _want("E3"):
            e3_res = _run_json_step("E3", _build_e3_prompt())

        # E3 직후 Python 조건 관문(Q24·Q25): 실패하면 E3로 최대 2회 되돌림, 결과는 gate_e3.json 저장
        max_e3_retries = 2
        for gate_round in range(max_e3_retries + 1):
            e3_probe = {
                "meta": {"draft_asof": asof},
                "macro_regime_snapshot": facts_doc.get("macro_regime_snapshot") or {},
                "playbooks": (e3_res or {}).get("playbooks") or [],
            }
            gate_e3_doc = qe.run_e3_condition_gate(
                e3_probe, price_map=bars_e3, fred_map=fred_e3, q_facts=facts_doc, market_date=asof,
            )
            gate_e3_doc["retry_round"] = gate_round
            save_json(gate_e3_path, gate_e3_doc)
            if gate_e3_doc.get("passed") or not _want("E3") or gate_round >= max_e3_retries:
                break
            gate_fb = (
                f"[E3 조건 관문(Q24·Q25) 불합격 — 재시도 {gate_round + 1}/{max_e3_retries}]\n"
                + "\n".join(f"- [{f['check']}] {f['field']}: {f['reason']}" for f in (gate_e3_doc.get("failures") or []))
            )
            # 재시도 시 기존 E3 체크포인트를 덮어쓰고 새 세션으로 재확정
            e3_ckpt = os.path.join(store.base_dir, "E3.json")
            if os.path.exists(e3_ckpt):
                os.remove(e3_ckpt)
            e3_res = _run_json_step("E3", _build_e3_prompt(gate_fb))
        if gate_e3_doc and not gate_e3_doc.get("passed") and _want("E3"):
            print(f"  [경고] E3 조건 관문(Q24·Q25) {max_e3_retries}회 재시도 후 미해결 {len(gate_e3_doc.get('failures') or [])}건 → gate_e3.json 기록", flush=True)

    # F1: 개요 (Opus 주필 · 새 프로세스)
    f1_res = store.load_step("F1") if store.has_step("F1") else None
    if _want("F1"):
        p_f1 = (
            f"당신은 분기 전망 v2.4의 [F1 개요 주필(Opus)]입니다.\n"
            f"중요: 도구(파일 읽기·검색·명령 실행 등)를 절대 호출하지 마세요. 1턴 안에 설명 없이 오직 순수 JSON 객체 하나만 출력하세요 (structure_reason, chapters: [{{id, anchor, title, claim, author_group, dissection_ticker, dissection_types, sources, figure_slots}}]).\n"
            f"- Q20 엄수: 총 **6~10개 장**, 닻 7개 순서(`머리`는 상단 헤더, 본문 장 `anchor`는 반드시 `복기` → `베팅` → `해부`(확정된 `dissection_targets` 종목당 1장) → `깨지면` → `반론` → `달력` 순서, `structure_reason`에 장 구성 이유 1줄 필수!).\n"
            f"- 독립 해부가 0편이면 `베팅` 장 또는 개요에 `'이번 호 독립 해부 없음'`과 검토 이유를 반영하세요.\n"
            f"- 모든 장 `title`은 반드시 **주장 문장형**(명사형 금지). 그림 자리에 `'Python'` 등 도구 이름 금지.\n"
            f"- `author_group`: `review`(복기), `bet`(베팅+전개), `dissect_<TICKER>`(해부 종목마다 별도 저자), `break_rebut`(깨지면·반론), `calendar`(달력).\n\n"
            f"=== [헌법] ===\n{constitution}\n\n=== [집필 지침 · 분기 전망 v2.4 모드] ===\n{writer_q_rules}\n\n"
            f"=== [E3 확정안 (전체 구조)] ===\n{json.dumps(_v24_pack_e3_structured(e3_res, include_citations=False), ensure_ascii=False)}\n\n"
            f"=== [D1 복기] ===\n{json.dumps(_v24_pack_d1_structured(d1_res, include_missed=False), ensure_ascii=False)}\n"
            f"{('=== [수정 피드백] ===\n' + fix_feedback + '\n') if fix_feedback else ''}"
        )
        f1_res = _run_json_step("F1", p_f1)

    # 3장 2: G' 고침 시 표적 장 자동 결정 (명시적 targeted_chapters 우선, 없으면 이전 G.json의 fix_chapters 사용)
    prev_g = store.load_step("G") if store.has_step("G") else None
    eff_target_chs = set(targeted_chapters or [])
    if not eff_target_chs and fix_round >= 1 and isinstance(prev_g, dict) and prev_g.get("fix_chapters"):
        eff_target_chs = {str(c).strip() for c in prev_g["fix_chapters"] if str(c).strip() and str(c).strip() != "header"}
    need_full_f3 = bool(full_f3)
    if not need_full_f3 and isinstance(prev_g, dict) and eff_target_chs:
        # 감사 기준 1(장 사이 흐름)·4(전체 그림 구성) 지적이 있으면 전체 F3 통독
        for iss in (prev_g.get("issues") or []):
            if isinstance(iss, dict) and re.search(r"장\s*사이\s*흐름|전체\s*통독", str(iss.get("problem") or "")):
                need_full_f3 = True
                break

    # F2: 산문 (Opus 저자들 분리 · 서로의 본문 차단 · 표적 고침 시 해당 장만 재실행)
    f2_parts = []
    if _want("F2") or any(s.startswith("F2_") for s in (steps_filter or [])):
        chapters = (f1_res or {}).get("chapters") or []
        groups = []
        seen_g = set()
        for ch in chapters:
            ag = str(ch.get("author_group") or ch.get("anchor") or ch.get("id") or "main")
            if ag not in seen_g:
                seen_g.add(ag)
                groups.append(ag)
        if not groups:
            groups = ["review", "bet", "break_rebut", "calendar"]
        e3_for_f2 = _v24_pack_e3_structured(e3_res, include_citations=True)
        for ag in groups:
            step_id = f"F2_{ag}"
            my_chs = [c for c in chapters if str(c.get("author_group") or c.get("anchor") or c.get("id") or "main") == ag]
            my_ch_ids = {str(c.get("id") or "") for c in my_chs}
            md_p = os.path.join(store.base_dir, f"{step_id}.md")
            is_targeted = (not eff_target_chs) or bool(my_ch_ids & eff_target_chs)
            if (not (_want("F2") or _want(step_id))) or (eff_target_chs and (not is_targeted) and os.path.exists(md_p)):
                if os.path.exists(md_p):
                    f2_parts.append(load_text(md_p))
                continue
            extra_ctx = []
            if "review" in ag or any(c.get("anchor") == "복기" for c in my_chs):
                extra_ctx.append(f"=== [D1 복기 · 놓친 승자] ===\n{json.dumps(_v24_pack_d1_structured(d1_res, include_missed=True), ensure_ascii=False)}")
            for ch in my_chs:
                dtk = str(ch.get("dissection_ticker") or "").upper()
                if not dtk and ag.startswith("dissect_"):
                    dtk = ag.split("_", 1)[1].upper()
                if dtk and dtk in dossiers_by_tk:
                    wc_ssot = _v24_select_keys(wide_by_tk_all.get(dtk) or {}, ("ticker", "close", "ex_spy_3m", "ex_spy_1y", "ex_spy_2y", "vs_52w_high_pct", "reaction_verdict", "peer_group_label"))
                    extra_ctx.append(f"=== [{dtk} 공식 가격·상대수익 (candidates_wide 단일 출처 — 반드시 이 숫자만 사용)] ===\n{json.dumps(wc_ssot, ensure_ascii=False)}")
                    extra_ctx.append(f"=== [{dtk} 깊은 조사 dossier 원문] ===\n{dossiers_by_tk[dtk]}")
                    raw_bc = (e2_res or {}).get("bear_cases")
                    if isinstance(raw_bc, dict):
                        bc = raw_bc.get(dtk)
                    elif isinstance(raw_bc, list):
                        bc = [x for x in raw_bc if isinstance(x, dict) and str(x.get("ticker") or x.get("symbol") or "").upper() == dtk]
                    else:
                        bc = None
                    if bc:
                        extra_ctx.append(f"=== [{dtk} E2 레드팀 약세 논리] ===\n{json.dumps(bc, ensure_ascii=False)}")
            if any(k in ag for k in ("rebut", "break")) or any(c.get("anchor") in ("깨지면", "반론") for c in my_chs):
                extra_ctx.append(f"=== [E2 레드팀 전문] ===\n{json.dumps(_v24_pack_e2_structured(e2_res), ensure_ascii=False)}")
                extra_ctx.append(f"=== [D1 불리한 패턴] ===\n{json.dumps((d1_res or {}).get('adverse_patterns') or [], ensure_ascii=False)}")
            if "bet" in ag or any(c.get("anchor") == "베팅" for c in my_chs):
                extra_ctx.append(f"=== [D1 복기 요약] ===\n{json.dumps(_v24_pack_d1_structured(d1_res, include_missed=False), ensure_ascii=False)}")
            extra_blob = "\n\n".join(extra_ctx)
            p_f2 = (
                f"당신은 분기 전망 v2.4의 [F2 저자 세션: {ag}]입니다. 다른 저자의 본문은 차단됩니다.\n"
                f"중요: 도구(파일 읽기·검색·명령 실행 등)를 절대 호출하지 마세요. JSON이 아닌 마크다운 산문으로 작성하세요.\n"
                f"형식·품질 규칙 (F5 자동 파싱 + 감사 기준):\n"
                f"- 각 장 맨 위에 `<!-- chapter:id=<장id>,anchor=<닻>,dissection_ticker=<해부티커 또는 빈값> -->` 주석을 두고 바로 다음 줄에 `## <문장형 제목>`을 쓰세요.\n"
                f"- 장 첫머리에 `<!-- claim -->` 다음 줄에 굵은 주장 1~2문장을 쓰세요.\n"
                f"- **문단 길이(I12):** 모든 문단은 **4문장 안팎(최대 4문장)**으로 끊고, 그림 없이 3문단 넘게 이어지지 않게 하세요.\n"
                f"- **도구 이름 금지(I10):** 본문·그림 자리 어디에도 `'Python'`, `'파이썬'`, `'판정관'`, `'감사관'`, `'장부'`를 쓰지 마세요.\n"
                f"- **전환 문장(Q12):** 플레이북 문턱 숫자(`4.35`, `4.45`, `4.75`, `4.25`, `4.0`, `480`)와 전환 표현을 일반 문단에 함께 쓰지 말고 `rule_line` 그림 자리에만 맡기세요.\n"
                f"- **출처 표기:** 본문 말미에 별도 로컬 출처 목록을 나열하지 말고 전역 `E3.citations` 번호(`[1]`, `[2]` 등)만 각주로 쓰세요.\n"
                f"- 해부 장에서는 5질문(`<!-- answers:원리 -->`, `<!-- answers:증거 -->`, `<!-- answers:가격 -->`, `<!-- answers:반대 -->`, `<!-- answers:확인 -->`)을 모두 달고, 반응 판정이 '되돌림'이면 정직한 단서 문단을 반드시 `<!-- caveat:start -->` ... `<!-- caveat:end -->`로 감싸세요('미반영' 표현 금지!).\n"
                f"- 반론 장에서는 반론 2개 이상(복기 유래 1 + 해부 공통 1)을 각각 `<!-- rebuttal:start -->` ... `<!-- rebuttal:end -->`로 감싸고, `rel_bars` 주장은 반드시 **3개월(3m)** 기준으로 쓰세요.\n"
                f"- 그림 자리는 단독 줄에 `[그림: 보여 줄 주장 · 원하는 모양 · 자료 키]`로 남기세요.\n\n"
                f"=== [헌법] ===\n{constitution}\n\n=== [집필 지침 · 분기 전망 v2.4 모드] ===\n{writer_q_rules}\n\n"
                f"=== [담당 개요(F1)] ===\n{json.dumps(my_chs, ensure_ascii=False)}\n\n"
                f"=== [E3 확정 자료 (전체 구조)] ===\n{json.dumps(e3_for_f2, ensure_ascii=False)}\n\n"
                f"{extra_blob}\n"
                f"{('=== [감사/수정 피드백] ===\n' + fix_feedback + '\n') if fix_feedback else ''}"
            )
            f2_parts.append(_run_md_step(step_id, p_f2))
    f2_combined = "\n\n".join(p.strip() for p in f2_parts if p and p.strip())
    if f2_combined:
        with open(os.path.join(store.base_dir, "F2_combined.md"), "w", encoding="utf-8") as f:
            f.write(f2_combined)
    elif os.path.exists(os.path.join(store.base_dir, "F2_combined.md")):
        f2_combined = load_text(os.path.join(store.base_dir, "F2_combined.md"))

    # F3: 편집장 (Opus 새 프로세스 · 표적 고침 시 고친 장만 편집해 기존 F3.md에 병합 + Q19 기계 대조)
    f3_path = os.path.join(store.base_dir, "F3.md")
    f3_md = load_text(f3_path) if os.path.exists(f3_path) else ""
    if _want("F3"):
        if eff_target_chs and (not need_full_f3) and f3_md.strip():
            f2_sec_map = dict(_split_md_by_chapters(f2_combined))
            target_blob = "\n\n".join(
                f2_sec_map[cid] for cid, _ in _split_md_by_chapters(f2_combined)
                if cid in eff_target_chs and cid in f2_sec_map
            )
            p_f3_t = (
                f"당신은 분기 전망 v2.4의 [F3 표적 편집장(Opus)]입니다. 아래 고친 장({', '.join(sorted(eff_target_chs))})만 다듬으세요.\n"
                f"중요: 도구 호출 금지. HTML 주석(`<!-- ... -->`)과 `[그림: ...]` 줄, 숫자 집합(연도·월 표기 예: `'2027년'`, `'2월'` 및 단위 포함!), 반론 핵심/출처, 정직한 단서 문단은 Q19가 자동 대조하므로 단 하나도 빼거나 바꾸지 말고 다듬은 해당 장들의 마크다운만 출력하세요.\n\n"
                f"=== [헌법] ===\n{constitution}\n\n=== [편집장 지침 (.agents/agents/editor.md)] ===\n{editor_rules}\n\n"
                f"=== [표적 수정 대상 장 산문] ===\n{target_blob}\n"
            )
            edited_sub = _run_md_step("F3_targeted", p_f3_t)
            edited_map = dict(_split_md_by_chapters(edited_sub))
            f3_md = _splice_md_chapters(f3_md, edited_map)
            with open(f3_path, "w", encoding="utf-8") as f:
                f.write(f3_md)
        else:
            p_f3 = (
                f"당신은 분기 전망 v2.4의 [F3 편집장(Opus)]입니다. 전체 산문을 통독해 흐름·연결·중복·용어만 다듬고, 5문장 넘는 긴 문단은 의미·숫자를 1개도 바꾸지 않고 3~4문장씩 두 문단으로 나누세요.\n"
                f"중요: 도구(파일 읽기·검색·명령 실행 등)를 절대 호출하지 마세요. HTML 주석(`<!-- ... -->`)과 `[그림: ...]` 줄, 숫자 집합(연도·월 표기 예: `'2027년'`, `'2월'` 및 단위 포함!), 반론 핵심/출처, 정직한 단서 문단은 Q19가 자동 대조하므로 단 하나도 빼거나 바꾸지 말고(연결 문장을 고칠 때도 기존 `'2월'`·`'2027년'` 같은 숫자·월 토큰을 그대로 유지!) 다듬은 마크다운 전체만 출력하세요.\n\n"
                f"=== [헌법] ===\n{constitution}\n\n=== [편집장 지침 (.agents/agents/editor.md)] ===\n{editor_rules}\n\n"
                f"=== [집필 지침 · 분기 전망 v2.4 모드] ===\n{writer_q_rules}\n\n"
                f"=== [F2 결합 산문] ===\n{f2_combined}\n"
            )
            f3_md = _run_md_step("F3", p_f3)
        q19 = qa.check_f3_preservation(f2_combined, f3_md)
        store.save_step("Q19", q19)
        if not q19.get("passed"):
            raise RuntimeError(f"v2.4 F3 편집장 Q19 보존 검사 불합격: {q19.get('failures')}")

    # F4: 그림 편집관 (Opus 새 프로세스 · 표적 고침 시 해당 장만 갱신 + 19만 자 초과 시 장별 분할 · 3장 2·3)
    F4_MAX_PROMPT_CHARS = 190000
    f4_res = store.load_step("F4") if store.has_step("F4") else None
    if _want("F4"):
        dis_tks_e3 = [str(t).upper() for t in ((e3_res or {}).get("dissection_targets") or []) if t]
        f4_ps_sub = {tk: ((ps_doc or {}).get("items") or {}).get(tk) for tk in dis_tks_e3 if ((ps_doc or {}).get("items") or {}).get(tk)}
        f4_wide_sub = {tk: _v24_select_keys(wide_by_tk_all.get(tk) or {}, ("ticker", "close", "ex_spy_3m", "ex_spy_1y", "ex_spy_2y", "vs_52w_high_pct", "reaction_verdict", "peer_group_label")) for tk in dis_tks_e3}
        f4_dossiers = _v24_pack_dossier_structured(dossiers_by_tk, tickers=dis_tks_e3, max_lines_per_doc=120)

        def _build_f4_prompt(prose_chunk: str, include_d1: bool = True, chunk_tks: list = None) -> str:
            tks_use = chunk_tks if chunk_tks is not None else dis_tks_e3
            sub_doss = _v24_pack_dossier_structured(dossiers_by_tk, tickers=tks_use, max_lines_per_doc=120) if tks_use else ""
            sub_wide = {tk: f4_wide_sub[tk] for tk in tks_use if tk in f4_wide_sub}
            sub_ps = {tk: f4_ps_sub[tk] for tk in tks_use if tk in f4_ps_sub}
            return (
                f"당신은 분기 전망 v2.4의 [F4 그림 편집관(Opus)]입니다.\n"
                f"중요: 도구(파일 읽기·검색·명령 실행 등)를 절대 호출하지 마세요. 아래 산문의 모든 `[그림: ...]` 자리에 최적 부품과 입력 JSON을 매핑하고, 맞는 부품이 없으면 표로 대체하고 `figure_requests`에 남기세요.\n"
                f"1턴 안에 설명 없이 오직 순수 JSON 객체({{\"figures\": [{{\"slot\": \"[그림: ...] 원문 그대로\", \"block\": {{...}}}}], \"figure_requests\": [...]}})만 출력하세요.\n"
                f"필수 확인:\n"
                f"- **도구 이름 전면 금지(I10):** `caption`·`note`·`title`·`fallback_note` 어느 칸에도 `'Python'`, `'파이썬'`, `'판정관'`, `'감사관'`, `'장부'`를 절대 쓰지 마세요! 내부 메타 키(`peer_reaction_source`, `trail_source` 등)도 넣지 마세요.\n"
                f"- **전역 출처 정수 ID 필수(Q7·Q14):** `earnings_track.reports[].cite`와 `belief_vs_outcome.rows[].belief_cite`는 반드시 아래 `E3/D1 citations`의 **정수 번호 배열**(`[1]`, `[12]` 등)로 넣으세요!\n"
                f"- **1Y·2Y·52주 고점 단일 출처(I3):** `horizon_chips`에는 반드시 아래 `[candidates_wide 공식 수치]`만 쓰세요.\n"
                f"- 복기 장의 놓친 승자 표는 반드시 `type: \"missed_table\"` (rows 13개, D1 missed_winners 그대로 사용, 모든 행 cause·why_up·cite 채움)로 넣으세요(Q21).\n"
                f"- `rel_bars`의 `window`는 반드시 `\"3m\"`만 쓰세요(Q8).\n"
                f"- **공시 발췌 필수(Q10):** 각 해부 장({', '.join(tks_use)})마다 반드시 **`type: \"filing_excerpt\"` 블록을 1개 이상** 넣으세요(`data_table`로 대체 금지!) + 원리 그림 1 + `earnings_track`(reports 4분기 + peers 1~2곳). 유형과 무관한 `supply_map`/`cash_clock`은 넣지 마세요.\n"
                f"- **종목 전용 `rule_line`:** 해부 장의 `rule_line`에는 그 종목의 실제 폐기선(종가 기준 지지선·50일선 등)을 `text`에 직접 적고 `playbook_id`는 비워 두세요(거시 갈래 `rule_line`은 깨지면 장에서만 `playbook_id` 지정).\n"
                f"- 달력 장에는 아래 `E3.quarter_calendar`와 `E3.event_table` 원본 행을 빠짐없이 반영하세요(I9).\n"
                f"- 깨지면 장에는 `rule_line` 블록(`playbook_id`, `kind`: `kill`|`activate`)을 포함하세요.\n\n"
                f"=== [헌법] ===\n{constitution}\n\n=== [그림 편집관 지침 (.agents/agents/figure_editor.md)] ===\n{fig_editor_rules}\n\n"
                f"=== [대상 산문] ===\n{prose_chunk}\n\n"
                + (f"=== [D1 복기 · 놓친 승자 13종 (전체 구조)] ===\n{json.dumps(_v24_pack_d1_structured(d1_res, include_missed=True), ensure_ascii=False)}\n\n" if include_d1 else "")
                + f"=== [E3 확정 자료 (전체 구조 · quarter_calendar/event_table 포함)] ===\n{json.dumps(_v24_pack_e3_structured(e3_res, include_citations=True), ensure_ascii=False)}\n\n"
                + (f"=== [candidates_wide 공식 수치 (단일 진실 원천)] ===\n{json.dumps(sub_wide, ensure_ascii=False)}\n\n" if sub_wide else "")
                + (f"=== [해부 대상 10년 갈래 민감도] ===\n{json.dumps(sub_ps, ensure_ascii=False)}\n\n" if sub_ps else "")
                + (f"=== [해부 대상 dossier ({', '.join(tks_use)})] ===\n{sub_doss}\n" if sub_doss else "")
                + (f"=== [감사/검사 수정 피드백] ===\n{fix_feedback}\n" if fix_feedback else "")
            )

        if eff_target_chs and isinstance(f4_res, dict) and (f4_res.get("figures") or []):
            # 표적 F4: 고친 장의 [그림: ...] 슬롯만 다시 생성하고 기존 F4.json과 병합
            f3_secs = _split_md_by_chapters(f3_md)
            target_md = "\n\n".join(body for cid, body in f3_secs if cid in eff_target_chs)
            t_tks = [cid[len("ch_dissect_"):].upper() for cid in eff_target_chs if cid.startswith("ch_dissect_")]
            p_f4_t = _build_f4_prompt(target_md, include_d1=("ch01_review" in eff_target_chs), chunk_tks=t_tks)
            f4_patch = _run_json_step("F4_targeted", p_f4_t)
            by_slot = {str(x.get("slot") or "").strip(): x for x in (f4_res.get("figures") or []) if isinstance(x, dict) and x.get("slot")}
            for x in (f4_patch.get("figures") or []):
                if isinstance(x, dict) and x.get("slot"):
                    by_slot[str(x["slot"]).strip()] = x
            # F3 최종 산문의 슬롯 순서대로 정렬 + 누락 방지
            f3_slots = re.findall(r"\[그림:[^\]]+\]", f3_md)
            merged_figs = []
            used_slots = set()
            for sl in f3_slots:
                k_sl = sl.strip()
                if k_sl in by_slot and k_sl not in used_slots:
                    merged_figs.append(by_slot[k_sl])
                    used_slots.add(k_sl)
            for k_sl, v_fig in by_slot.items():
                if k_sl not in used_slots:
                    merged_figs.append(v_fig)
            f4_res = {
                "figures": merged_figs,
                "figure_requests": list(f4_res.get("figure_requests") or []) + [
                    fr for fr in (f4_patch.get("figure_requests") or [])
                    if fr not in (f4_res.get("figure_requests") or [])
                ],
            }
            store.save_step("F4", f4_res)
        else:
            p_f4 = _build_f4_prompt(f3_md, include_d1=True, chunk_tks=dis_tks_e3)
            if len(p_f4) > F4_MAX_PROMPT_CHARS:
                # 3장 3: F4 입력이 19만 자를 넘으면 장별 청크로 분할 실행 후 병합
                f3_secs = _split_md_by_chapters(f3_md)
                chunk_groups = [
                    ("chunk1", [s for s in f3_secs if not s[0].startswith("ch_dissect_") and s[0] not in ("ch_break", "ch_rebut", "ch_calendar")]),
                    ("chunk2", [s for s in f3_secs if s[0].startswith("ch_dissect_")]),
                    ("chunk3", [s for s in f3_secs if s[0] in ("ch_break", "ch_rebut", "ch_calendar")]),
                ]
                all_figs, all_reqs = [], []
                for cname, secs in chunk_groups:
                    if not secs:
                        continue
                    c_md = "\n\n".join(b for _, b in secs)
                    c_ids = {cid for cid, _ in secs}
                    c_tks = [cid[len("ch_dissect_"):].upper() for cid in c_ids if cid.startswith("ch_dissect_")]
                    cp = _build_f4_prompt(c_md, include_d1=("ch01_review" in c_ids), chunk_tks=c_tks)
                    cres = _run_json_step(f"F4_{cname}", cp)
                    all_figs.extend(cres.get("figures") or [])
                    all_reqs.extend(cres.get("figure_requests") or [])
                f4_res = {"figures": all_figs, "figure_requests": all_reqs}
                store.save_step("F4", f4_res)
            else:
                f4_res = _run_json_step("F4", p_f4)

        # F4 직후 Python 확인 (2026-12-14 Q26 방지): F4가 고른 자료 키가 visual_snapshot에 실존하는지 즉시 검사
        try:
            _b_map = {}
            _bundle_p = os.path.join(ROOT, "app", "data", "sample_bundle.js")
            if os.path.exists(_bundle_p):
                _mb = re.search(r"window\.CR_SAMPLE\s*=\s*(\{.*\})\s*;?\s*$", open(_bundle_p, "r", encoding="utf-8").read(), re.S)
                if _mb:
                    _b_map.update(json.loads(_mb.group(1)).get("BARS") or {})
            _facts_daily = load_json(os.path.join(DATA_DIR, "facts.json"), {}) or {}
            _fred_map = qe.load_fred_map(_facts_daily, _bundle_p)
            _probe_doc = {
                "meta": {"quarter": quarter, "draft_asof": asof},
                "playbooks": (e3_res or {}).get("playbooks") or [],
                "story_blocks": [
                    x.get("block") for x in ((f4_res or {}).get("figures") or [])
                    if isinstance(x, dict) and isinstance(x.get("block"), dict)
                ],
            }
            _probe_doc["visual_snapshot"] = qe.build_visual_snapshot(
                _probe_doc, facts_doc, bars_map=_b_map, fundamentals_map={}, fred_map=_fred_map, asof=asof,
            )
            _f4_q26 = cq.check_q26(_probe_doc)
            store.save_step("F4_key_check", {"passed": len(_f4_q26) == 0, "failures": _f4_q26})
            if _f4_q26:
                print(f"  [F4 직후 Q26 경고] visual_snapshot 누락·빈 그림 {len(_f4_q26)}건 발견:", flush=True)
                for _x in _f4_q26[:8]:
                    print(f"    - {_x['field']}: {_x['reason']}", flush=True)
                raise RuntimeError(f"F4 직후 Q26 빈 그림/자료 키 검증 실패({len(_f4_q26)}건): {_f4_q26[0]['reason']}")
        except RuntimeError:
            raise
        except Exception as _f4e:
            print(f"  [경고] F4 직후 자료 키 검증 생략: {_f4e}", flush=True)

    # F5: 변환 (Python · quarterly_assemble + 전역 출처 매핑 + wide SSOT + visual_snapshot + check_quarterly Q1~Q22)
    assembled = load_json(output_path, None) if os.path.exists(output_path) else None
    checks_doc = None
    if _want("F5"):
        header_obj = dict((e3_res or {}).get("header") or {})
        meta_obj = dict((e3_res or {}).get("meta") or {})
        headline_str = str(header_obj.get("headline") or meta_obj.get("title") or f"{quarter} 분기 전망").strip()
        header_obj["headline"] = headline_str
        meta_obj["title"] = headline_str
        meta_obj.update({
            "quarter": quarter,
            "format": "v2.4",
            "revision": revision,
            "status": "draft",
            "published_at": None,
            "lock_sha256": None,
            "draft_asof": asof,
        })
        dis_list = copy.deepcopy((e3_res or {}).get("dissections") or [])
        base_meta = {
            "quarter": quarter,
            "meta": meta_obj,
            "header": header_obj,
            "macro_regime_snapshot": facts_doc.get("macro_regime_snapshot") or {},
            "playbooks": (e3_res or {}).get("playbooks") or [],
            "redteam_estimate": (e2_res or {}).get("redteam_estimate") or {},
            "review_4q": (d1_res or {}).get("review_4q") or {},
            "dissections": dis_list,
            "dissection_targets": (e3_res or {}).get("dissection_targets") or [d.get("ticker") for d in dis_list if isinstance(d, dict) and d.get("ticker")],
            "dissection_one_liners": (e3_res or {}).get("dissection_one_liners") or [],
            "independent_dissections": (e3_res or {}).get("independent_dissections") or [],
            "independent_none_reason": (e3_res or {}).get("independent_none_reason") or "",
            "considered_dropped": (e3_res or {}).get("considered_dropped") or [],
            "big_predictions": (e3_res or {}).get("big_predictions") or [],
            "research_meta": (research_meta or {}).get("research_meta") or {},
            "citations": list((e3_res or {}).get("citations") or []),
            "figure_requests": (f4_res or {}).get("figure_requests") or [],
            "writer_model": "opus",
            "writer_generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        }
        assembled = qa.assemble_quarterly_report(
            outline_doc=f1_res or {},
            prose_md=f3_md,
            figures_doc=f4_res or {},
            base_meta=base_meta,
        )
        # F4 포맷 보정 + rule_line Python 자동 채움 (Q12) + candidates_wide SSOT 동기화(I3) + 전역 출처 자동 연결(Q7·Q14)
        for b in (assembled.get("story_blocks") or []):
            if not isinstance(b, dict):
                continue
            if b.get("type") == "rule_line":
                pb_id = b.get("playbook_id") or b.get("playbook") or ""
                rk = b.get("kind") or b.get("rule") or "kill"
                # 종목 전용 폐기선(ticker 또는 dissection_ticker가 있고 이미 text가 있으면)은 거시 갈래 문장으로 덮어쓰지 않음!
                is_stock_rule = bool((b.get("ticker") or b.get("dissection_ticker")) and str(b.get("text") or "").strip())
                if pb_id and not is_stock_rule:
                    b["playbook_id"] = pb_id
                    b["kind"] = rk
                    b["text"] = qe.format_rule_line(assembled, pb_id, rk)
            elif b.get("type") == "earnings_track" and not b.get("reports") and isinstance(b.get("quarters"), list):
                b["reports"] = b.pop("quarters")
        qa.sync_candidates_wide_ssot(assembled, wide_doc=wide_doc, ps_doc=ps_doc)
        qa.normalize_global_citations(
            assembled,
            extra_cite_docs=[d1_res, e2_res, e3_res],
            search_logs_dir=os.path.join(DATA_DIR, "quarterly_search_logs"),
            d1_doc=d1_res,
        )
        # visual_snapshot 자동 첨부
        bars_map = {}
        fred_map = {}
        try:
            bundle_p = os.path.join(ROOT, "app", "data", "sample_bundle.js")
            bundle_obj = {}
            if os.path.exists(bundle_p):
                mb = re.search(r"window\.CR_SAMPLE\s*=\s*(\{.*\})\s*;?\s*$", open(bundle_p, "r", encoding="utf-8").read(), re.S)
                if mb:
                    bundle_obj = json.loads(mb.group(1))
                    bars_map.update(bundle_obj.get("BARS") or {})
            facts_daily = load_json(os.path.join(DATA_DIR, "facts.json"), {}) or {}
            fred_map = qe.load_fred_map(facts_daily, bundle_p)
            all_fds = dict((bundle_obj.get("FACTS_STATIC") or {}).get("fundamentals") or {})
            all_fds.update(facts_doc.get("fundamentals") or {})
            assembled["visual_snapshot"] = qe.build_visual_snapshot(
                assembled,
                facts_doc,
                bars_map=bars_map,
                fundamentals_map=all_fds,
                ratesens_doc=(facts_daily.get("visual_data") or {}).get("ratesens") or facts_daily.get("ratesens"),
                fred_map=fred_map,
                estimates_map=load_json(os.path.join(DATA_DIR, "est_hist.json"), {}) or {},
                asof=asof,
            )
        except Exception as _e:
            print(f"  [경고] v2.4 visual_snapshot 빌드 생략: {_e}", flush=True)
        # 2-1 F5 자동 정리 (premise_tags · fcf_def · 표 숫자 fact 경로 · Q2 날짜 꼬리표 · 메타 · 인용 문구/등급 · 확률 표 SSOT) → autofix_log.json
        assembled, autofix_log_doc = qa.autofix_quarterly_report(assembled, q_facts=facts_doc)
        if isinstance(usage_log, dict) and usage_log.get("summary"):
            assembled["usage_summary"] = usage_log["summary"]
        save_json(os.path.join(store.base_dir, "autofix_log.json"), autofix_log_doc)
        save_json(output_path, assembled)
        fails_list, chk_meta = cq.run_quarterly_checks(
            assembled,
            q_facts=facts_doc,
            bars_map=bars_map or None,
            fred_map=fred_map or None,
            candidates_wide=wide_doc or None,
            f2_prose=f2_combined or None,
            f3_prose=f3_md or None,
            d1_doc=d1_res or None,
            return_meta=True,
        )
        checks_doc = {
            "passed": len(fails_list) == 0,
            "fails": fails_list,
            "warns": (chk_meta or {}).get("style_warnings") or [],
            "meta": chk_meta,
        }
        store.save_step("F5_checks", checks_doc)

    # G: 독립 감사관 (새 독립 세션 · 4_auditor.md 분기 구간 로드 · 잘림 없음)
    g_res = store.load_step("G") if store.has_step("G") else None
    if _want("G"):
        eff_checks = checks_doc if isinstance(checks_doc, dict) else (store.load_step("F5_checks") or {})
        pre_audit = cq.audit_v24_precheck(assembled or {}, candidates_wide=wide_doc or None)
        audit_view = {k: v for k, v in (assembled or {}).items() if k != "visual_snapshot"}
        audit_scope_note = ""
        if targeted_audit and eff_target_chs:
            # 고친 장의 story_blocks + 관련 dissections/big_predictions만 추려 표적 감사 수행
            scoped_blocks = []
            cur_id = None
            for blk in (audit_view.get("story_blocks") or []):
                if isinstance(blk, dict) and blk.get("type") == "heading":
                    cur_id = str(blk.get("id") or "")
                if cur_id in eff_target_chs:
                    scoped_blocks.append(blk)
            audit_view = dict(audit_view)
            audit_view["story_blocks"] = scoped_blocks
            t_tks = {c[len("ch_dissect_"):].upper() for c in eff_target_chs if c.startswith("ch_dissect_")}
            if t_tks:
                audit_view["dissections"] = [d for d in (audit_view.get("dissections") or []) if isinstance(d, dict) and str(d.get("ticker") or "").upper() in t_tks]
            audit_scope_note = (
                f"\n[표적 감사 범위 지정 — 사용자 승인]\n"
                f"- 이번 감사는 표적 고침 대상 장({', '.join(sorted(eff_target_chs))})과 전체 Python 검사 결과(`checks.json`)만 감사하세요.\n"
                f"- 고치지 않은 다른 장(복기·베팅·ABNB·AAPL·깨지면·반론 등)에 대한 새 지적은 올리지 마세요.\n"
                f"- `checks.json.passed == true`이고 표적 고침 대상 장에 block 위반이 없으면 `verdict: \"PASS\"`를 주세요.\n"
            )
        p_g = (
            f"당신은 분기 전망 v2.4의 [G 독립 감사관]입니다. 앞 세션의 대화는 비공개입니다.\n"
            f"참고: 분기 전망 v2.4는 사용자 승인에 따라 4갈래(BASE·PIVOT·SLOWDOWN·STRESS)로 운영합니다(지시서 10장). 4갈래 자체를 헌법 위반으로 삼지 말고 각 갈래의 논리·조건·본문을 검수하세요.{audit_scope_note}\n"
            f"중요: 도구(파일 읽기·검색·명령 실행 등)를 절대 호출하지 마세요. 1턴 안에 설명 없이 오직 순수 JSON 객체({{\"verdict\": \"PASS\"|\"REJECT\", \"issues\": [...], \"fix_chapters\": [...]}})만 출력하세요.\n\n"
            f"=== [헌법] ===\n{constitution}\n\n=== [감사관 지침 · 분기 전망 v2.4 감사 기준 (.agents/agents/4_auditor.md)] ===\n{auditor_q_rules}\n\n"
            f"=== [Python 검사 결과 (Q1~Q25 + precheck)] ===\n{json.dumps({'checks': eff_checks, 'pre_audit': pre_audit}, ensure_ascii=False)}\n\n"
            f"=== [조립된 분기 보고서 JSON ({'표적 감사 대상 장' if (targeted_audit and eff_target_chs) else '본문 전체'})] ===\n{json.dumps(audit_view, ensure_ascii=False)}\n"
        )
        g_res = _run_json_step("G", p_g)

    # H: 검토용 내보내기 (Python · repo 밖 curve-report-review/<YYYYMMDD_HHMM>/)
    exported_dir = None
    if _want("H"):
        outline_md = json.dumps(f1_res or {}, ensure_ascii=False, indent=2)
        cd_rows = (e3_res or {}).get("considered_dropped") or []
        cd_md = "\n".join(
            f"- {r.get('ticker', r)}: {r.get('reason', '')}" if isinstance(r, dict) else f"- {r}"
            for r in cd_rows
        )
        rev_base = os.path.dirname(review_out_dir) if review_out_dir else qa.DEFAULT_REVIEW_BASE
        rev_stamp = os.path.basename(review_out_dir) if review_out_dir else None
        autofix_path = os.path.join(store.base_dir, "autofix_log.json")
        exported_dir = qa.export_review_bundle(
            quarter_doc=assembled or {},
            outline_md=outline_md,
            prose_md=f3_md,
            checks_doc=checks_doc or store.load_step("F5_checks") or {},
            audit_doc=g_res or {},
            research_counts=research_meta or {},
            candidates_wide=wide_doc or {},
            figure_requests=(f4_res or {}).get("figure_requests") or [],
            missed_winners=mw_doc or {},
            path_sensitivity=ps_doc or {},
            considered_dropped_md=cd_md,
            usage_log=usage_log,
            autofix_log=load_json(autofix_path, None) if os.path.exists(autofix_path) else None,
            gate_e3=gate_e3_doc,
            review_base=rev_base,
            stamp=rev_stamp,
        )
        store.save_step("H_export", {"review_dir": exported_dir})

    return {
        "quarter": quarter,
        "output_path": output_path,
        "review_dir": exported_dir,
        "checks_passed": bool((checks_doc or {}).get("passed")) if isinstance(checks_doc, dict) else None,
        "audit_verdict": (g_res or {}).get("verdict") if isinstance(g_res, dict) else None,
    }


def main():
    parser = argparse.ArgumentParser(description="Curve Report v2.3 내 클로드 Pro Opus 원샷 집필기")
    parser.add_argument("--mode", choices=["daily", "weekly", "quarterly"], default="daily", help="집필 모드 (daily, weekly 또는 quarterly)")
    parser.add_argument("--asof", type=str, default=None, help="주간 모드 기준일 YYYY-MM-DD")
    parser.add_argument("--quarter", type=str, default=None, help="분기 모드 대상 분기 (예: 2027-Q1)")
    parser.add_argument("--steps", type=str, default=None, help="분기 모드 실행 단계 지정 (쉼표 구분, 기본: 2a,2b,2c,3a,3b,merge)")
    parser.add_argument("--feedback-file", type=str, default=None, help="분기 모드 재작성 시 불합격 사유/결정 사항 파일 경로")
    parser.add_argument("--revise-base", type=str, default=None, help="분기 개정 모드: 2c 기준 초안 JSON 경로 (예: data/quarterly/2027-Q1.json)")
    parser.add_argument("--allowed-changes", type=str, default=None, help="분기 개정 모드: 허용 변경 키 목록 JSON 경로 (요청 외 변경 시 병합 중단)")
    parser.add_argument("--journal-3split", action="store_true", help="저널 에디션 3세션 분리 집필 (3a: 01+03막 · 3b: 02막 기업 해부 · 3c: 04+05막 독립 · playbooks[] 보존)")
    parser.add_argument("--v23-pipeline", action="store_true", help="분기 전망 v2.3 8~9세션 분리 오케스트레이터 실행 (1b, 2a, 2b, 2c, 3a, 3b_<TICKER>, 3c, merge)")
    parser.add_argument("--v24-pipeline", action="store_true", help="분기 전망 v2.4 전체 배선 오케스트레이터 실행 (A, B, D1, D2, D3, E2, E3, F1, F2, F3, F4, F5, G, H · 폴백 없음)")
    parser.add_argument("--fix-round", type=int, default=0, help="G' 고침 회차 (최대 2회 상한)")
    parser.add_argument("--targeted-chapters", type=str, default=None, help="표적 고침 대상 장 ID (쉼표 구분, 예: ch_dissect_PANW,ch_calendar)")
    parser.add_argument("--full-f3", action="store_true", help="표적 고침에서도 F3 편집장을 전체 통독 모드로 실행")
    parser.add_argument("--targeted-audit", action="store_true", help="G 감사를 표적 고침 대상 장 + 전체 Python 검사 결과로만 한정")
    parser.add_argument("--state-root", type=str, default=None, help="v2.4 체크포인트 상태 폴더 루트")
    parser.add_argument("--review-out", type=str, default=None, help="H 검토 폴더 출력 경로")
    parser.add_argument("--revision", type=str, default="v2-run3", help="분기 보고서 revision 태그 (기본: v2-run3)")
    parser.add_argument("--resume", action="store_true", help="v2.3/v2.4 파이프라인 재개: 이미 저장된 단계 체크포인트는 건너뛰고 실패/미완료 단계부터 이어서 실행")
    parser.add_argument("--context", type=str, default=None, help="입력 writer_context JSON 경로 직접 지정")
    parser.add_argument("--output", type=str, default=None, help="출력 JSON 경로 직접 지정 (기본: data/narr.json 또는 data/weekly/<asof>.json)")
    parser.add_argument("--timeout", type=int, default=TIMEOUT_SEC, help="실행 타임아웃(초), 기본 600")
    parser.add_argument("--models", type=str, default="opus,sonnet", help="폴백 모델 순서 (기본: opus,sonnet · quarterly는 opus 단독)")
    args = parser.parse_args()

    if args.mode == "quarterly":
        quarter = args.quarter or "2027-Q1"
        output_path = args.output or os.path.join(QUARTERLY_DIR, f"{quarter}.json")
        steps_filter = [s.strip() for s in args.steps.split(",") if s.strip()] if args.steps else None
        fb_text = load_text(args.feedback_file) if (args.feedback_file and os.path.exists(args.feedback_file)) else None
        try:
            if args.v24_pipeline:
                run_quarterly_v24_pipeline(
                    quarter,
                    args.timeout,
                    output_path,
                    asof=args.asof,
                    resume=args.resume,
                    steps_filter=steps_filter,
                    revise_base_path=args.revise_base,
                    fix_feedback=fb_text,
                    state_root=args.state_root,
                    review_out_dir=args.review_out,
                    fix_round=args.fix_round,
                    revision=args.revision,
                    targeted_chapters=[s.strip() for s in args.targeted_chapters.split(",") if s.strip()] if args.targeted_chapters else None,
                    full_f3=args.full_f3,
                    targeted_audit=args.targeted_audit,
                )
            elif args.v23_pipeline:
                run_quarterly_v23_pipeline(
                    quarter,
                    args.timeout,
                    output_path,
                    resume=args.resume,
                    steps_filter=steps_filter,
                    revise_base_path=args.revise_base,
                    allowed_changes_path=args.allowed_changes,
                    fix_feedback=fb_text,
                )
            elif args.journal_3split:
                run_quarterly_journal_3split(
                    quarter,
                    args.timeout,
                    output_path,
                    steps_filter=steps_filter,
                    fix_feedback=fb_text,
                )
            else:
                run_quarterly_pipeline(
                    quarter,
                    args.timeout,
                    output_path,
                    steps_filter=steps_filter,
                    fix_feedback=fb_text,
                    revise_base_path=args.revise_base,
                    allowed_changes_path=args.allowed_changes,
                )
            sys.exit(EXIT_OK)
        except Exception as e:
            print(f"[분기 집필 중단 — 폴백 없음] {e}", file=sys.stderr)
            sys.exit(1)

    # 입출력 경로 결정
    asof = args.asof
    if args.mode == "weekly":
        if not asof and os.path.isdir(WEEKLY_DIR):
            cand = sorted([f[15:-5] for f in os.listdir(WEEKLY_DIR) if f.startswith("writer_context_") and f.endswith(".json")], reverse=True)
            asof = cand[0] if cand else dt.date.today().isoformat()
        asof = asof or dt.date.today().isoformat()
        context_path = args.context or os.path.join(WEEKLY_DIR, f"writer_context_{asof}.json")
        output_path = args.output or os.path.join(WEEKLY_DIR, f"{asof}.json")
    else:
        context_path = args.context or os.path.join(DATA_DIR, "writer_context.json")
        output_path = args.output or os.path.join(DATA_DIR, "narr.json")

    if not os.path.exists(context_path):
        print(f"[오류] 집필 컨텍스트 파일이 없습니다: {context_path}", file=sys.stderr)
        print("먼저 python scripts/build_writer_brief.py 를 실행하세요.", file=sys.stderr)
        sys.exit(EXIT_NEON_FALLBACK)

    claude_bin = find_claude_cli()
    if not claude_bin:
        print("[폴백] Claude Code CLI(claude.cmd / claude)를 찾지 못했습니다. NEON_FALLBACK_REQUIRED", file=sys.stderr)
        sys.exit(EXIT_NEON_FALLBACK)

    prompt = build_prompt(args.mode, context_path)
    env = build_clean_env()
    models = [m.strip() for m in args.models.split(",") if m.strip()]

    print(f"OPUS WRITER START: cli={claude_bin} | mode={args.mode} | prompt_chars={len(prompt):,} | chain={' -> '.join(models)} -> neon")

    errors = []
    for idx, model in enumerate(models, start=1):
        print(f"  [{idx}/{len(models)}] 시도 중: --model {model} (timeout={args.timeout}s)...", flush=True)
        try:
            rc, out, err, elapsed, u_meta = invoke_claude_once(claude_bin, model, prompt, env, args.timeout)
            if rc != 0:
                msg = (err.strip() or out.strip() or f"exit={rc}")[:400]
                print(f"  [실패] {model} ({elapsed}s, rc={rc}): {msg}", file=sys.stderr)
                errors.append({"model": model, "rc": rc, "error": msg})
                continue

            parsed = extract_json_object(out)
            validate_report_json(parsed, args.mode)

            # 집필 모델 메타데이터 및 사용량(3장) 기록
            parsed["writer_model"] = model
            parsed["writer_generated_at"] = dt.datetime.now().isoformat(timespec="seconds")
            # 실행자 표기 (claude-week · 2026-12-14): CURVE_RUN_BY가 있을 때만 남겨요. 없으면 예전과 똑같아요.
            run_by = (os.environ.get("CURVE_RUN_BY") or "").strip()
            if run_by:
                parsed["run_by"] = run_by
            sys_scripts = os.path.join(ROOT, "scripts")
            if sys_scripts not in sys.path:
                sys.path.insert(0, sys_scripts)
            import usage_tracker as ut
            u_asof = asof or dt.date.today().isoformat()
            u_log_path = os.path.join(WEEKLY_DIR, f"usage_log_{u_asof}.json") if args.mode == "weekly" else os.path.join(DATA_DIR, "usage_log.json")
            u_doc = ut.load_usage_log(u_log_path, mode=args.mode, asof=u_asof)
            ut.record_stage_usage(
                u_doc,
                stage=f"{args.mode}_writer",
                model=model,
                usage=u_meta,
                recorded=isinstance(u_meta, dict),
            )
            ut.save_usage_log(u_log_path, u_doc)
            parsed["usage_summary"] = u_doc.get("summary")

            # 주간 모드: 웹 스파크라인 표시용 전체 macro_atlas를 facts_<asof>.json에서 자동 결합
            if args.mode == "weekly":
                w_facts = load_json(os.path.join(WEEKLY_DIR, f"facts_{asof}.json"), {})
                if w_facts.get("macro_atlas"):
                    parsed["macro_atlas"] = w_facts["macro_atlas"]
                parsed.setdefault("asof", asof)

            save_json(output_path, parsed)
            print(
                f"OPUS WRITER OK: writer_model={model} | elapsed={elapsed}s | "
                f"blocks={len(parsed['story_blocks'])} | saved={os.path.relpath(output_path, ROOT)}"
            )
            sys.exit(EXIT_OK)
        except subprocess.TimeoutExpired:
            print(f"  [실패] {model}: 타임아웃({args.timeout}초 초과)", file=sys.stderr)
            errors.append({"model": model, "error": f"timeout>{args.timeout}s"})
        except Exception as e:
            print(f"  [실패] {model}: JSON 파싱/검증 오류 — {e}", file=sys.stderr)
            errors.append({"model": model, "error": str(e)})

    # 3순위: Opus · Sonnet 모두 실패 → Neon 자동 폴백 신호(exit code 2) 반환
    print(
        "NEON_FALLBACK_REQUIRED: Opus 및 Sonnet 호출이 모두 실패했습니다. "
        "안티그래비티 네온(Gemini 4 Neon)이 writer_model='neon'으로 즉시 대신 집필하고 배포를 이어가세요.",
        file=sys.stderr,
    )
    print(json.dumps({"status": "NEON_FALLBACK_REQUIRED", "errors": errors}, ensure_ascii=False), file=sys.stderr)
    sys.exit(EXIT_NEON_FALLBACK)


if __name__ == "__main__":
    main()
