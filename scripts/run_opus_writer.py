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
        "`macro_box`, `story_blocks`(01장 `regime_brief`(`claim` 포함) + 02~04장 `heading`/`claim`/`paragraph`/`news_quote`/`macro_strip`/`chart_single`/`compare_chart`/`rel_bars`/`ratesens_table`/`data_table`/`stock_metrics`/`callout` — **`chart_grid` 절대 금지, 모든 차트는 전체 폭 `chart_single` 단독 사용**, 장마다 '주장 한두 문장 → 자료 → 그림이 보여 주는 것' 사슬), "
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
- 문장 원칙(집필 지침 '문장 원칙'): 주어는 시장·돈·종목이에요. Python·판정관·장부·신호판·판독기·영문 상태 코드·내부 키(MAIN/SUB 등)를 주어나 근거로 쓰지 말고, "~로 둬요/적어요/판정됐어요" 같은 장부 동사 대신 판단으로 끝내세요. 숫자는 잣대(평소 대비 `vt_x30`·비중 `vt_share_pct`·기간 위치·SPY 대비)와 함께 쓰세요. 상태 이름(유지·강화·국면 배지)은 칩이 보여 주니 글은 이야기를 쓰세요. 독자를 '사용자'라고 부르지 마세요.
- 주장 사슬(집필 지침 '주장 사슬'): 장 첫머리는 `claim` 1~2문장, 주장마다 그 자리에서 증거 자료 하나, 자료 `caption`은 '그림이 보여 주는 주장' 1~2문장(선 목록·'Figure' 설명 금지), 문단은 4문장 안팎, 숫자가 많으면 문단 대신 자료로.
- `changed_from_yesterday`: `label`은 "어제 한 말, 오늘 시장의 답", `items` 최대 3개(틀린 것은 맨 위 "틀렸어요."로 시작, 맞힌 주장 나열·머리말 금지), 자료 정정은 `housekeeping` 배열로.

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


# ================= 분기 전망(--mode quarterly): 5회 완전 분리 Opus 세션 + Python 병합 =================
# 앞 세션의 글·추론을 뒤 세션에 넘기지 않으며, Opus 실패 시 폴백(Sonnet/Neon) 없이 즉시 중단한다.

def _invoke_opus_quarterly_step(step_label: str, prompt: str, timeout: int) -> dict:
    claude_bin = find_claude_cli()
    if not claude_bin:
        raise RuntimeError("Claude Code CLI(claude.cmd / claude)를 찾지 못했습니다. (분기 모드는 폴백 없음)")
    env = build_clean_env()
    print(f"  [분기 {step_label}] 별도 OS 프로세스 호출 (--model opus, prompt={len(prompt):,}자, timeout={timeout}s)...", flush=True)
    rc, out, err, elapsed = invoke_claude_once(claude_bin, "opus", prompt, env, timeout)
    if rc != 0:
        msg = (err.strip() or out.strip() or f"exit={rc}")[:400]
        raise RuntimeError(f"[{step_label}] Opus 호출 실패 (rc={rc}, {elapsed}s): {msg}")
    parsed = extract_json_object(out)
    print(f"  [분기 {step_label}] OK ({elapsed}s)")
    return parsed


def _build_quarterly_prompts_common():
    constitution = load_text(os.path.join(ROOT, "docs", "01_constitution.md"))
    schema_doc = load_text(os.path.join(ROOT, "docs", "02_schema.md"))
    facts_text = load_text(os.path.join(DATA_DIR, "quarterly_facts.json"))
    news_path = os.path.join(DATA_DIR, "quarterly_news.md")
    news_text = load_text(news_path) if os.path.exists(news_path) else "(quarterly_news.md 없음)"
    return constitution, schema_doc, facts_text, news_text


def merge_quarterly_outputs(quarter: str, facts_doc: dict, judge_final: dict, redteam_doc: dict, acts_1_3: dict, acts_4_5: dict, prev_quarter_scorecard: dict = None) -> dict:
    """Python 병합: 00막(1호는 안내 1줄 / 2호+ 채점표) + 01~03막 + 04~05막 + 06막(기계 조건표·감시선 제안) + citations 번호 정리."""
    playbooks = judge_final.get("playbooks") or []
    macro_snap = facts_doc.get("macro_regime_snapshot") or {}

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

    # 06막 · 추적 장치 (Python 생성: 기계 조건 표 + 감시선 제안 목록 — lines.json에 쓰지 않음)
    cond_rows = []
    for pb in playbooks:
        pid = pb.get("id", "")
        for c in (pb.get("kill_switch") or {}).get("price") or []:
            cond_rows.append([pid, "가격 킬", c.get("id", ""), f"{c.get('target')} {c.get('direction')} {c.get('level')} ({c.get('days')}일)", c.get("expires", "")])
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

    # citations 병합 및 번호 재정렬
    raw_cites = []
    for src_obj in (acts_1_3, acts_4_5, judge_final, redteam_doc):
        for c in (src_obj or {}).get("citations") or []:
            if isinstance(c, dict):
                raw_cites.append(c)
    seen_titles, clean_cites = set(), []
    for c in raw_cites:
        key = (c.get("source", ""), c.get("title", ""), c.get("date", ""))
        if key in seen_titles:
            continue
        seen_titles.add(key)
        entry = dict(c)
        entry["id"] = len(clean_cites) + 1
        clean_cites.append(entry)

    story_blocks = (
        act00
        + list((acts_1_3 or {}).get("story_blocks") or [])
        + list((acts_4_5 or {}).get("story_blocks") or [])
        + act06
    )

    meta = dict(judge_final.get("meta") or {})
    meta.setdefault("quarter", quarter)
    meta.setdefault("published_at", facts_doc.get("market_date") or dt.date.today().isoformat())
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


def run_quarterly_pipeline(quarter: str, timeout: int, output_path: str):
    """5회 완전 분리 Opus 세션(2a → 2b → 2c → 3a → 3b) + Python 병합. 폴백 없음."""
    constitution, schema_doc, facts_text, news_text = _build_quarterly_prompts_common()
    facts_doc = json.loads(facts_text)

    # 2a 판정 (Opus A): facts + news → quarterly_judge.json (초안)
    p_2a = f"""당신은 Curve Report 분기 전망 2a 판정관(Opus A)입니다.
오직 순수 JSON 객체 하나만 출력하세요.
필수 키: meta(quarter='{quarter}', revision='v1', status='draft', title, subtitle), playbooks(BASE 전체, PIVOT·STRESS 뼈대, 확률 합 100), base_premises({{premise_tags, core_tags, core_claims[]}}), watchlist_suggestions[].
금지: ACTIONABLE 필드, 싸다/비싸다/저평가/고평가/매매지시, NQ=F·ES=F 본문 수치 인용.

[헌법]\n{constitution}\n\n[스키마]\n{schema_doc}\n\n[quarterly_facts.json]\n{facts_text}\n\n[quarterly_news.md]\n{news_text}"""
    judge_draft = _invoke_opus_quarterly_step("2a 판정", p_2a, timeout)
    save_json(os.path.join(DATA_DIR, "quarterly_judge.json"), judge_draft)

    # 2b 레드팀 (Opus B — 새 OS 프로세스): facts + news + BASE 전제 목록 JSON만 전달 (2a 글·추론 차단)
    base_premises = judge_draft.get("base_premises") or {
        "premise_tags": (next((p for p in judge_draft.get("playbooks") or [] if p.get("id") == "BASE"), {}).get("macro_premise") or {}).get("premise_tags"),
        "core_tags": (next((p for p in judge_draft.get("playbooks") or [] if p.get("id") == "BASE"), {}).get("macro_premise") or {}).get("core_tags"),
        "core_claims": [],
    }
    p_2b = f"""당신은 Curve Report 분기 전망 2b 독립 레드팀(Opus B)입니다. 앞 세션의 추론은 제공되지 않으며, 오직 아래 BASE 전제 목록 JSON과 원자료만으로 독립 반박하세요.
오직 순수 JSON 객체 하나만 출력하세요.
필수 키: counterarguments(BASE를 깨는 가장 강한 반론 3개, 각 1차 출처 포함), pivot_proposal, stress_proposal, premortem("6개월 뒤 크게 졌다면 왜"), obituary(사전 사망선고서), redteam_estimate({{BASE, PIVOT, STRESS}}, 합 100), citations[].
조건: PIVOT과 STRESS는 BASE의 core_tags 중 최소 1개에서 다른 premise_tags 값을 가져야 합니다.

[헌법]\n{constitution}\n\n[BASE 전제 목록 JSON]\n{json.dumps(base_premises, ensure_ascii=False, indent=2)}\n\n[quarterly_facts.json]\n{facts_text}\n\n[quarterly_news.md]\n{news_text}"""
    redteam_doc = _invoke_opus_quarterly_step("2b 레드팀", p_2b, timeout)
    save_json(os.path.join(DATA_DIR, "quarterly_redteam.json"), redteam_doc)

    # 2c 확정 (Opus A — 새 OS 프로세스): judge + redteam → 최종 확률·킬·승격·검증 숫자 확정
    p_2c = f"""당신은 Curve Report 분기 전망 2c 확정 판정관(Opus A)입니다.
2a 초안과 2b 독립 레드팀을 종합해 최종 playbooks(3개, 확률 합 100, ACTIVE 1개 이하, 각 kill_switch.price 1개+, milestones.auto 1~2개+, EVENT expect 숫자 범위, ACTIONABLE 금지)를 확정하세요.
최종 BASE 확률이 redteam_estimate.BASE보다 15%p 넘게 높다면 probability_gap_reason을 반드시 작성하세요(02막 또는 05막에 반영).
오직 순수 JSON 객체 하나만 출력하세요.

[헌법]\n{constitution}\n\n[스키마]\n{schema_doc}\n\n[2a 초안]\n{json.dumps(judge_draft, ensure_ascii=False)}\n\n[2b 레드팀]\n{json.dumps(redteam_doc, ensure_ascii=False)}"""
    judge_final = _invoke_opus_quarterly_step("2c 확정", p_2c, timeout)
    save_json(os.path.join(DATA_DIR, "quarterly_judge.json"), judge_final)

    # 3a 집필 1 (새 OS 프로세스): 확정 judge + facts + news만 (redteam 원문 차단) → 01~03막
    p_3a = f"""당신은 Curve Report 분기 전망 3a 집필가(Opus)입니다.
01막(핵심 선언), 02막(시장이 믿는 것 vs 우리의 근거 — 축마다 '시장이 맞다면' 필수), 03막(BASE 해부 — 수혜 축 vs 취약 축, 온도계)을 story_blocks[]로 작성하세요.
오직 순수 JSON 객체({{"story_blocks": [...], "citations": [...]}})만 출력하세요.
금지: 싸다/저평가/고평가/비싸다/착각/매매지시/chart_grid, stale FRED 값을 당일 값처럼 쓰기, SPY보다 약한 업종·종목에 '버텼다/주도/강했다' 쓰기.

[헌법]\n{constitution}\n\n[확정 judge]\n{json.dumps(judge_final, ensure_ascii=False)}\n\n[quarterly_facts.json]\n{facts_text}\n\n[quarterly_news.md]\n{news_text}"""
    acts_1_3 = _invoke_opus_quarterly_step("3a 집필1(01~03막)", p_3a, timeout)

    # 3b 집필 2 (새 OS 프로세스): redteam + 확정 judge의 PIVOT·STRESS·킬 조건 + facts + news만 (01~03막 본문 차단) → 04~05막
    ps_subset = {
        "meta": judge_final.get("meta"),
        "probability_gap_reason": judge_final.get("probability_gap_reason"),
        "playbooks": [
            {
                "id": p.get("id"), "role": p.get("role"), "state": p.get("state"), "probability": p.get("probability"),
                "title": p.get("title"), "macro_premise": p.get("macro_premise"), "kill_switch": p.get("kill_switch"),
                "activation_trigger": p.get("activation_trigger"), "milestones": p.get("milestones"),
                "long_axes": p.get("long_axes"), "avoid_axes": p.get("avoid_axes"), "thermometers": p.get("thermometers"),
            }
            for p in (judge_final.get("playbooks") or [])
        ],
    }
    p_3b = f"""당신은 Curve Report 분기 전망 3b 집필가(Opus)입니다. 01~03막 본문은 제공되지 않습니다.
04막(PIVOT·STRESS 플레이북)과 05막(레드팀 — BASE를 깨는 가장 강한 반론 3개 callout:redteam, 사전 부검, 사전 사망선고서)을 story_blocks[]로 작성하세요.
오직 순수 JSON 객체({{"story_blocks": [...], "citations": [...]}})만 출력하세요.

[헌법]\n{constitution}\n\n[2b 레드팀]\n{json.dumps(redteam_doc, ensure_ascii=False)}\n\n[확정 플레이북·킬 조건]\n{json.dumps(ps_subset, ensure_ascii=False)}\n\n[quarterly_facts.json]\n{facts_text}\n\n[quarterly_news.md]\n{news_text}"""
    acts_4_5 = _invoke_opus_quarterly_step("3b 집필2(04~05막)", p_3b, timeout)

    merged = merge_quarterly_outputs(quarter, facts_doc, judge_final, redteam_doc, acts_1_3, acts_4_5)
    save_json(output_path, merged)
    print(f"OPUS QUARTERLY OK ({quarter}): blocks={len(merged['story_blocks'])} | citations={len(merged['citations'])} | saved={os.path.relpath(output_path, ROOT)}")
    return merged


def main():
    parser = argparse.ArgumentParser(description="Curve Report v2.2 내 클로드 Pro Opus 원샷 집필기")
    parser.add_argument("--mode", choices=["daily", "weekly", "quarterly"], default="daily", help="집필 모드 (daily, weekly 또는 quarterly)")
    parser.add_argument("--asof", type=str, default=None, help="주간 모드 기준일 YYYY-MM-DD")
    parser.add_argument("--quarter", type=str, default=None, help="분기 모드 대상 분기 (예: 2027-Q1)")
    parser.add_argument("--context", type=str, default=None, help="입력 writer_context JSON 경로 직접 지정")
    parser.add_argument("--output", type=str, default=None, help="출력 JSON 경로 직접 지정 (기본: data/narr.json 또는 data/weekly/<asof>.json)")
    parser.add_argument("--timeout", type=int, default=TIMEOUT_SEC, help="실행 타임아웃(초), 기본 600")
    parser.add_argument("--models", type=str, default="opus,sonnet", help="폴백 모델 순서 (기본: opus,sonnet · quarterly는 opus 단독)")
    args = parser.parse_args()

    if args.mode == "quarterly":
        quarter = args.quarter or "2027-Q1"
        output_path = args.output or os.path.join(QUARTERLY_DIR, f"{quarter}.json")
        try:
            run_quarterly_pipeline(quarter, args.timeout, output_path)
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
