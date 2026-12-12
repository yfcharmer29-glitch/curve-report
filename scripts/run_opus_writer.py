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
        return re.sub(r"\[(\d+)\]", lambda m: f"[{id_map.get(int(m.group(1)), int(m.group(1)))}]", node)
    if isinstance(node, list):
        return [_remap_footnotes_in_node(x, id_map) for x in node]
    if isinstance(node, dict):
        out = {}
        for k, v in node.items():
            if k in ("id", "symbol", "as_of_date", "type", "act"):
                out[k] = v
            elif k == "evidence" and isinstance(v, list):
                out[k] = [id_map.get(x, x) if isinstance(x, int) else _remap_footnotes_in_node(x, id_map) for x in v]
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
    writer_rules = load_text(os.path.join(ROOT, ".agents", "agents", "3_writer.md"))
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
        sig = _citation_signature(c)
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
                mp[int(c.get("id") or idx)] = _reg_cite(c)
        return mp

    m_rev = _map_stage(review_1b)
    m_j = _map_stage(judge_2c)
    m_3a = _map_stage(acts_3a)
    m_3c = _map_stage(acts_3c)
    playbooks = _remap_footnotes_in_node(playbooks, m_j)

    blocks = []
    blocks.extend(_normalize_story_blocks(_remap_footnotes_in_node((review_1b or {}).get("story_blocks") or [], m_rev), facts_doc=facts_doc))
    blocks.extend(_normalize_story_blocks(_remap_footnotes_in_node((acts_3a or {}).get("story_blocks") or [], m_3a), facts_doc=facts_doc))
    for tk, d_doc in (dissections_3b or {}).items():
        m_d = _map_stage(d_doc)
        d_blks = _normalize_story_blocks(_remap_footnotes_in_node((d_doc or {}).get("story_blocks") or [], m_d), facts_doc=facts_doc)
        for b in d_blks:
            if isinstance(b, dict):
                b.setdefault("dissection_ticker", tk)
        blocks.extend(d_blks)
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
    if os.path.exists(bundle_p):
        raw_b = open(bundle_p, "r", encoding="utf-8").read()
        mb = re.search(r"window\.CR_SAMPLE\s*=\s*(\{.*\})\s*;?\s*$", raw_b, re.S)
        if mb:
            bars_map = json.loads(mb.group(1)).get("BARS") or {}

    for b in blocks:
        if not isinstance(b, dict):
            continue
        if b.get("type") == "rule_line":
            b["text"] = qe.format_rule_line(tmp_doc, b.get("playbook_id", ""), b.get("kind", "kill"))
        elif b.get("type") == "earnings_track":
            tk = str(b.get("ticker") or "").upper()
            for r in (b.get("reports") or []):
                if r.get("date") and tk in bars_map and "SPY" in bars_map:
                    rx = qe.compute_earnings_reaction(tk, str(r["date"]), r.get("timing") or "AMC", bars_map)
                    if rx.get("ex_spy_pp") is not None:
                        r["reaction_ex_spy"] = rx["ex_spy_pp"]
                        r["timing"] = rx["timing"]

    meta = dict((judge_2c or {}).get("meta") or {})
    meta["quarter"] = quarter
    meta["format"] = "v2.3"
    meta["revision"] = "v2" if revise_base else meta.get("revision", "v1")
    meta["status"] = "draft"
    meta["published_at"] = None
    meta["lock_sha256"] = None
    meta.setdefault("draft_asof", facts_doc.get("market_date") or dt.date.today().isoformat())
    meta.setdefault("superseded", list(((revise_base or {}).get("meta") or {}).get("superseded") or []))

    return {
        "meta": meta,
        "macro_regime_snapshot": facts_doc.get("macro_regime_snapshot") or {},
        "playbooks": playbooks,
        "redteam_estimate": (redteam_2b or {}).get("redteam_estimate") or {},
        "review_4q": (review_1b or {}).get("review_4q") or {},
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
            f"당신은 분기 전망 v2.3의 [1b 복기 세션(Opus R)]입니다. 아직 판정과 베팅이 정해지지 않았습니다.\n"
            f"최근 4개 분기 복기 카드 4장(1~5·7칸), quarter_strip, leadership_heatmap, belief_vs_outcome 블록과 citations(date 필수)를 순수 JSON으로만 반환하세요.\n"
            f"## 4분기 스냅샷\n{json.dumps(facts_doc.get('quarters') or [], ensure_ascii=False)}\n"
            f"## 복기 조사 메모\n{review_md}\n"
        )
        review_1b = _run_step("1b", p_1b)

    # 2a: 판정 초안 (Opus A)
    judge_2a = store.load_step("2a") if store.has_step("2a") else None
    if _want("2a"):
        p_2a = (
            f"당신은 분기 전망 v2.3의 [2a 판정 세션(Opus A)]입니다.\n"
            f"네 갈래 플레이북(BASE·PIVOT·SLOWDOWN·STRESS), ACTIVE 후보, 해부 후보 4~6 → 2~3 선정표, 08막 변수 대응표 초안을 JSON으로 반환하세요.\n"
            f"## 복기 요약\n{json.dumps(review_1b or {}, ensure_ascii=False)[:18000]}\n"
            f"## 사실 데이터\n{json.dumps(facts_doc, ensure_ascii=False)[:22000]}\n"
            f"## 뉴스·조사\n{news_md[:22000]}\n"
        )
        judge_2a = _run_step("2a", p_2a)

    # 2b: 레드팀 (Opus B · A의 추론 비공개)
    redteam_2b = store.load_step("2b") if store.has_step("2b") else None
    if _want("2b"):
        active_brief = {
            "active_premise": ((judge_2a or {}).get("active_premise") or {}),
            "dissection_one_liners": ((judge_2a or {}).get("dissection_one_liners") or []),
        }
        p_2b = (
            f"당신은 분기 전망 v2.3의 [2b 레드팀 세션(Opus B)]입니다. A의 추론은 제공되지 않습니다.\n"
            f"ACTIVE 반론 3개 이상, 해부 대상별 약세 논리(1차 출처), 대체 갈래 보강안, 위·아래 사전 부검, redteam_estimate를 JSON으로 반환하세요.\n"
            f"## ACTIVE 전제 & 해부 주장 한 줄\n{json.dumps(active_brief, ensure_ascii=False)}\n"
            f"## 복기 요약\n{json.dumps(review_1b or {}, ensure_ascii=False)[:12000]}\n"
            f"## 뉴스·조사\n{news_md[:22000]}\n"
        )
        redteam_2b = _run_step("2b", p_2b)

    # 2c: 최종 확정 (Opus A)
    judge_2c = store.load_step("2c") if store.has_step("2c") else None
    if _want("2c"):
        p_2c = (
            f"당신은 분기 전망 v2.3의 [2c 확정 세션(Opus A)]입니다.\n"
            f"최종 확률(합 100), SLOWDOWN 조건 제안, 확정 해부 대상(dissection_targets: [ticker,...]), 08막 달력·변수 대응표를 JSON으로 반환하세요.\n"
            f"{('## 기존 잠금 v1 조건(변경 금지)\n' + json.dumps((revise_base or {}).get('playbooks') or [], ensure_ascii=False) + '\n') if revise_base else ''}"
            f"## 2a 초안\n{json.dumps(judge_2a or {}, ensure_ascii=False)[:18000]}\n"
            f"## 2b 레드팀\n{json.dumps(redteam_2b or {}, ensure_ascii=False)[:18000]}\n"
            f"{('## 사용자/감사 피드백\n' + fix_feedback + '\n') if fix_feedback else ''}"
        )
        judge_2c = _run_step("2c", p_2c)
        if revise_base and allowed_changes_path:
            allowed_keys = load_json(allowed_changes_path, [])
            diff_res = compare_quarterly_revision(revise_base, judge_2c, allowed_keys)
            if not diff_res["passed"]:
                raise RuntimeError(f"2c 개정 요청 외 변경 감지: {diff_res['unexpected_changes']}")

    # 3a: 00막 연결 + 01~03막 집필 (레드팀 원문 차단)
    acts_3a = store.load_step("3a") if store.has_step("3a") else None
    if _want("3a"):
        p_3a = (
            f"당신은 분기 전망 v2.3의 [3a 집필 세션]입니다. 00막 연결 문장과 01~03막(단정형 베팅, causal_chain, macro_strip, reaction_map)을 JSON으로 작성하세요.\n"
            f"## 확정 판정(2c)\n{json.dumps(judge_2c or {}, ensure_ascii=False)[:22000]}\n"
            f"## 복기(1b)\n{json.dumps(review_1b or {}, ensure_ascii=False)[:12000]}\n"
        )
        acts_3a = _run_step("3a", p_3a)

    # 3b_<TICKER>: 회사마다 독립 Opus 세션으로 해부 저널 집필
    targets = list((judge_2c or {}).get("dissection_targets") or [])
    dissections_3b = {}
    for tk in targets:
        tk_u = str(tk).upper().strip()
        step_id = f"3b_{tk_u}"
        if store.has_step(step_id) and not _want(step_id):
            dissections_3b[tk_u] = store.load_step(step_id)
            continue
        if _want(step_id) or _want("3b"):
            dossier_p = os.path.join(DATA_DIR, "quarterly_dossier", f"{tk_u}.md")
            dossier_txt = load_text(dossier_p) if os.path.exists(dossier_p) else ""
            p_3b = (
                f"당신은 분기 전망 v2.3의 [3b 기업 해부 세션: {tk_u}]입니다.\n"
                f"6-3의 9칸 순서(한 줄 주장, 하는 일+supply_map, filing_excerpt 3~5개, earnings_track 4회, cash_clock, reaction_map/est_vs_price, callout rebuttal, 촉매, 깨지는 조건)를 모두 채운 JSON을 작성하세요.\n"
                f"## {tk_u} 심층 조사 묶음\n{dossier_txt[:28000]}\n"
                f"## 레드팀 약세 논리\n{json.dumps((redteam_2b or {}).get('bear_cases') or {}, ensure_ascii=False)[:10000]}\n"
            )
            dissections_3b[tk_u] = _run_step(step_id, p_3b)

    # 3c: 06·07막 집필 (01~05막 본문 차단)
    acts_3c = store.load_step("3c") if store.has_step("3c") else None
    if _want("3c"):
        p_3c = (
            f"당신은 분기 전망 v2.3의 [3c 집필 세션]입니다. 06막(scenario_map, threshold_gauge, 대체 갈래, rule_line)과 07막(callout rebuttal 3개+, 위·아래 사전 부검)을 JSON으로 작성하세요.\n"
            f"## 확정 판정(2c)\n{json.dumps(judge_2c or {}, ensure_ascii=False)[:20000]}\n"
            f"## 레드팀(2b)\n{json.dumps(redteam_2b or {}, ensure_ascii=False)[:20000]}\n"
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
    parser.add_argument("--resume", action="store_true", help="v2.3 파이프라인 재개: 이미 저장된 단계 체크포인트는 건너뛰고 실패/미완료 단계부터 이어서 실행")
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
            if args.v23_pipeline:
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
