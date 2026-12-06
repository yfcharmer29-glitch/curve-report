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
        for p in preds:
            if not isinstance(p, dict) or not (p.get("target_symbol") or p.get("ticker")) or not p.get("claim"):
                raise ValueError("weekly_predictions 항목에 target_symbol(또는 ticker)과 claim이 필요합니다.")


def build_prompt(mode: str, context_path: str) -> str:
    writer_rules = load_text(os.path.join(ROOT, ".agents", "agents", "3_writer.md"))
    constitution = load_text(os.path.join(ROOT, "docs", "01_constitution.md"))
    schema_doc = load_text(os.path.join(ROOT, "docs", "02_schema.md"))
    context_text = load_text(context_path)

    mode_task = (
        "오늘의 데일리 Curve Report 본문(`data/narr.json` 스키마)을 1턴에 완성하세요. "
        "반드시 `headline_reminder`, `thesis`(`headline` [40자 이내 1문장, 대시—·숫자 나열 금지], `headline_bullets` [정확히 3개, 각 45자 이내 핵심 수치·종목 불릿], `summary`, `changed_from_yesterday`, `narrative_pivot`), "
        "`macro_box`, `story_blocks`(01장 `regime_brief` + 02~04장 `heading`/`paragraph`/`news_quote`/`macro_strip`/`chart_single`/`data_table`/`stock_metrics`/`callout` — **`chart_grid` 절대 금지, 모든 차트는 전체 폭 `chart_single` 단독 사용**), "
        "`line_summary`, `line_feedback`, `portfolio_talk`, `closing`, `citations` 키를 정확히 갖추세요."
        if mode == "daily"
        else
        "이번 주 주간 Curve Report 본문(`data/weekly/<asof>.json` 스키마)을 1턴에 완성하세요. "
        "반드시 `asof`, `week_label`, `thesis`(`headline` [40자 이내 1문장, 대시—·숫자 나열 금지], `headline_bullets` [정확히 3개, 각 45자 이내 주간 핵심 수치 불릿], `summary`, `score_summary`, `narrative_pivot`), "
        "`story_blocks`(**`chart_grid` 절대 금지, 모든 차트는 전체 폭 `chart_single` 단독 순차 소환**: "
        "01장 한 주 결산·지난주 주간 예측 자동 채점(`graded_weekly_predictions`) 및 논리 채점 → "
        "02장 초반 `NQ=F`·`ES=F` 각각 전체 폭 `chart_single` + 월~금 5거래일 휩쏘에서 금요일 종가로 귀결된 주간 국면 서술·자금 이동 지도·기관 리포트 원문·의도적 반론 사냥 및 반박 → "
        "03장 다음 주 전략 지도·일정표·스캐너 주목 종목별 전체 폭 `chart_single` + `stock_metrics` + `[차트 작업대]` 작도 기준선(지지·방어 박스 / 돌파 확인선 / 논리 철회선) 구체적 숫자 필수 제시), "
        "`weekly_predictions`(2~3개, 구조화 필드 `id`/`claim`/`target_symbol`/`ticker`/`check:{type,op,target}`/`deadline`/`expires`/`prob`/`status`/`result`/`actual_value`/`graded_at`/`basis` 포함, 동일 종목·만기 중복 금지), `proposals`, `citations` 키를 정확히 갖추세요."
    )

    return f"""당신은 Curve Report의 단독 수석 집필가(Opus)입니다.
아래 헌법·집필 지침·스키마와 풀 컨텍스트 리서치 자료를 모두 직접 읽고, **판정관 요약을 단순 복붙하지 말고** `news` 원문·기관 리포트·16대 매크로·최근 10일 캔들(밑꼬리 휩쏘·수렴)·사용자 차트 작도 메모·직전 리포트 흐름을 유기적으로 엮어 기관 전략 리포트 수준의 깊은 FT 에디토리얼 문장으로 집필하세요.

[집필 임무]
{mode_task}

[출력 형식 — 절대 규칙]
- 설명 문장, 인사말, 마크다운 설명 없이 **오직 순수 JSON 객체(`{{ ... }}`) 하나만** 출력하세요.
- 모든 숫자는 반드시 아래 `WRITER_CONTEXT`에 실재하는 수치만 인용하고 새 숫자를 추측·계산하지 마세요.
- 쉬운 한국어 `"~요"`체, 한 문장에 숫자 최대 2개, 매수/매도 지시 금지, PER 평가 금지, 레드팀 경고에는 반드시 `invalidation_rule` 포함, 채점 20건 미만 `(표본 부족 · 참고용)` 병기, 이모지 금지.

================ [01. 헌법 (docs/01_constitution.md)] ================
{constitution}

================ [02. 집필 지침 (.agents/agents/3_writer.md)] ================
{writer_rules}

================ [03. 스키마 (docs/02_schema.md)] ================
{schema_doc}

================ [04. 풀 컨텍스트 리서치 패키지 ({os.path.basename(context_path)})] ================
{context_text}
"""


def invoke_claude_once(claude_bin: str, model: str, prompt: str, env: dict, timeout: int):
    # 필수 인자: --bare 절대 금지!
    cmd = [claude_bin, "-p", "--model", model, "--max-turns", "1", "--output-format", "text"]
    t0 = time.time()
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
    return proc.returncode, proc.stdout or "", proc.stderr or "", elapsed


def main():
    parser = argparse.ArgumentParser(description="Curve Report v2.2 내 클로드 Pro Opus 원샷 집필기")
    parser.add_argument("--mode", choices=["daily", "weekly"], default="daily", help="집필 모드 (daily 또는 weekly)")
    parser.add_argument("--asof", type=str, default=None, help="주간 모드 기준일 YYYY-MM-DD")
    parser.add_argument("--context", type=str, default=None, help="입력 writer_context JSON 경로 직접 지정")
    parser.add_argument("--output", type=str, default=None, help="출력 JSON 경로 직접 지정 (기본: data/narr.json 또는 data/weekly/<asof>.json)")
    parser.add_argument("--timeout", type=int, default=TIMEOUT_SEC, help="실행 타임아웃(초), 기본 600")
    parser.add_argument("--models", type=str, default="opus,sonnet", help="폴백 모델 순서 (기본: opus,sonnet)")
    args = parser.parse_args()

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
            rc, out, err, elapsed = invoke_claude_once(claude_bin, model, prompt, env, args.timeout)
            if rc != 0:
                msg = (err.strip() or out.strip() or f"exit={rc}")[:400]
                print(f"  [실패] {model} ({elapsed}s, rc={rc}): {msg}", file=sys.stderr)
                errors.append({"model": model, "rc": rc, "error": msg})
                continue

            parsed = extract_json_object(out)
            validate_report_json(parsed, args.mode)

            # 집필 모델 메타데이터 기록
            parsed["writer_model"] = model
            parsed["writer_generated_at"] = dt.datetime.now().isoformat(timespec="seconds")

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
