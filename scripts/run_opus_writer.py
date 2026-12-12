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
    ("us_house", ["연방 하원", "인허가 개혁법"]),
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
        elif bt in ("news_quote", "stock_metrics"):
            nb = dict(b)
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


def main():
    parser = argparse.ArgumentParser(description="Curve Report v2.2 내 클로드 Pro Opus 원샷 집필기")
    parser.add_argument("--mode", choices=["daily", "weekly", "quarterly"], default="daily", help="집필 모드 (daily, weekly 또는 quarterly)")
    parser.add_argument("--asof", type=str, default=None, help="주간 모드 기준일 YYYY-MM-DD")
    parser.add_argument("--quarter", type=str, default=None, help="분기 모드 대상 분기 (예: 2027-Q1)")
    parser.add_argument("--steps", type=str, default=None, help="분기 모드 실행 단계 지정 (쉼표 구분, 기본: 2a,2b,2c,3a,3b,merge)")
    parser.add_argument("--feedback-file", type=str, default=None, help="분기 모드 재작성 시 불합격 사유/결정 사항 파일 경로")
    parser.add_argument("--revise-base", type=str, default=None, help="분기 개정 모드: 2c 기준 초안 JSON 경로 (예: data/quarterly/2027-Q1.json)")
    parser.add_argument("--allowed-changes", type=str, default=None, help="분기 개정 모드: 허용 변경 키 목록 JSON 경로 (요청 외 변경 시 병합 중단)")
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
