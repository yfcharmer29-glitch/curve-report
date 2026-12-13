"""Curve Report v2.4 — 검색 횟수 · 토큰 사용량 기록 및 요약 모듈 (scripts/usage_tracker.py).

지원 범위 (2026-12-14 지시서 3장):
  - 로컬 Claude CLI (`--output-format json`, 2.1.337 검증):
      usage.input_tokens, usage.output_tokens,
      usage.cache_read_input_tokens, usage.cache_creation_input_tokens
  - Gemini 응답 메타데이터:
      prompt_token_count / input, candidates_token_count / output
  - 검색 횟수:
      기존 검색 기록 파일(data/quarterly_search_logs/*.json 등)에서 직접 집계
  - 출력:
      usage_log.json (단계별 + 분기 G' 회차별 합계 + 전체 합계 + 미기록 단계)
      usage_summary  (보고서 JSON 하단 작은 회색 글씨 렌더링용 · 달러 환산 없음)
"""
import datetime as dt
import json
import os
from collections import defaultdict


def extract_claude_json_envelope(raw_stdout: str):
    """Claude CLI `--output-format json` 출력에서 (본문 텍스트, usage 딕셔너리)를 안전하게 추출해요.
    구버전 텍스트 출력이나 비JSON 오류 응답이면 원문과 빈 usage를 반환해요."""
    if not raw_stdout:
        return "", None
    txt = raw_stdout.strip()
    if not txt.startswith("{"):
        return raw_stdout, None
    try:
        env = json.loads(txt)
    except Exception:
        return raw_stdout, None
    if not isinstance(env, dict) or ("result" not in env and "usage" not in env):
        return raw_stdout, None
    body = env.get("result")
    if body is None:
        body = ""
    u = env.get("usage") or {}
    usage = {
        "input": int(u.get("input_tokens") or 0),
        "output": int(u.get("output_tokens") or 0),
        "cache_read": int(u.get("cache_read_input_tokens") or 0),
        "cache_write": int(u.get("cache_creation_input_tokens") or 0),
    }
    # modelUsage가 있으면 실제 canonical 모델명도 보조 기록
    mu = env.get("modelUsage") or {}
    if isinstance(mu, dict) and mu:
        usage["canonical_model"] = next(iter(mu.keys()))
    return str(body), usage


def extract_gemini_usage(meta: dict) -> dict:
    """Gemini API/에이전트 응답 usage_metadata에서 입력·출력 토큰을 추출해요."""
    if not isinstance(meta, dict):
        return {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0}
    return {
        "input": int(meta.get("prompt_token_count") or meta.get("input_tokens") or meta.get("input") or 0),
        "output": int(meta.get("candidates_token_count") or meta.get("output_tokens") or meta.get("output") or 0),
        "cache_read": int(meta.get("cached_content_token_count") or meta.get("cache_read") or 0),
        "cache_write": int(meta.get("cache_write") or 0),
    }


def _norm_model_family(model: str) -> str:
    m = str(model or "").lower()
    if "opus" in m:
        return "Opus"
    if "sonnet" in m:
        return "Sonnet"
    if "haiku" in m:
        return "Haiku"
    if "gemini" in m or "neon" in m or "flash" in m:
        return "Gemini"
    return model or "기타"


def load_usage_log(path: str, mode: str = "daily", asof: str = None) -> dict:
    if path and os.path.exists(path):
        try:
            doc = json.load(open(path, "r", encoding="utf-8"))
            if isinstance(doc, dict):
                doc.setdefault("stages", [])
                doc.setdefault("fix_rounds", [])
                doc.setdefault("incomplete_stages", [])
                return doc
        except Exception:
            pass
    return {
        "mode": mode,
        "asof": asof or dt.date.today().isoformat(),
        "updated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "stages": [],
        "fix_rounds": [],
        "incomplete_stages": [],
        "totals": {},
    }


def record_stage_usage(
    log_doc: dict,
    stage: str,
    model: str,
    usage: dict = None,
    searches: int = 0,
    sessions: int = 1,
    fix_round: int = 0,
    recorded: bool = True,
) -> dict:
    """단계별 사용량 1건을 누적·갱신하고 totals와 summary를 재계산해요."""
    u = usage or {}
    entry = {
        "stage": str(stage),
        "model": _norm_model_family(model),
        "raw_model": str(model or ""),
        "fix_round": int(fix_round),
        "sessions": int(sessions),
        "input": int(u.get("input") or 0),
        "output": int(u.get("output") or 0),
        "cache_read": int(u.get("cache_read") or 0),
        "cache_write": int(u.get("cache_write") or 0),
        "searches": int(searches or 0),
        "recorded": bool(recorded),
        "timestamp": dt.datetime.now().isoformat(timespec="seconds"),
    }
    log_doc.setdefault("stages", []).append(entry)
    if not recorded:
        inc = log_doc.setdefault("incomplete_stages", [])
        lbl = f"{stage}(fix{fix_round})" if fix_round else str(stage)
        if lbl not in inc:
            inc.append(lbl)
    return recompute_usage_totals(log_doc)


def recompute_usage_totals(log_doc: dict) -> dict:
    """단계 배열에서 모델별·회차별·전체 합계를 재계산하고 UI용 usage_summary를 생성해요."""
    stages = log_doc.get("stages") or []
    by_model = defaultdict(lambda: {"sessions": 0, "input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "total_tokens": 0})
    by_round = defaultdict(lambda: {"sessions": 0, "input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "total_tokens": 0, "searches": 0, "unrecorded_sessions": 0})

    tot_in = tot_out = tot_cr = tot_cw = tot_s = tot_sess = 0
    for st in stages:
        if not isinstance(st, dict):
            continue
        fam = _norm_model_family(st.get("model") or st.get("raw_model"))
        inp = int(st.get("input") or 0)
        out = int(st.get("output") or 0)
        cr = int(st.get("cache_read") or 0)
        cw = int(st.get("cache_write") or 0)
        sr = int(st.get("searches") or 0)
        ss = int(st.get("sessions") or 0)
        t_tok = inp + out + cr + cw
        fr = int(st.get("fix_round") or 0)

        tot_in += inp
        tot_out += out
        tot_cr += cr
        tot_cw += cw
        tot_s += sr
        tot_sess += ss

        bm = by_model[fam]
        bm["sessions"] += ss
        bm["input"] += inp
        bm["output"] += out
        bm["cache_read"] += cr
        bm["cache_write"] += cw
        bm["total_tokens"] += t_tok

        br = by_round[fr]
        br["sessions"] += ss
        br["input"] += inp
        br["output"] += out
        br["cache_read"] += cr
        br["cache_write"] += cw
        br["total_tokens"] += t_tok
        br["searches"] += sr
        if not st.get("recorded", True):
            br["unrecorded_sessions"] += ss

    fix_rounds_list = []
    for rk in sorted(by_round.keys()):
        row = dict(by_round[rk])
        row["round"] = rk
        row["label"] = "최초 운행" if rk == 0 else f"고침 {rk}회차(fix{rk})"
        fix_rounds_list.append(row)

    total_tokens = tot_in + tot_out + tot_cr + tot_cw
    has_incomplete = bool(log_doc.get("incomplete_stages")) or any(not st.get("recorded", True) for st in stages)

    log_doc["fix_rounds"] = fix_rounds_list
    log_doc["totals"] = {
        "sessions": tot_sess,
        "searches": tot_s,
        "input": tot_in,
        "output": tot_out,
        "cache_read": tot_cr,
        "cache_write": tot_cw,
        "total_tokens": total_tokens,
        "by_model": dict(by_model),
        "has_incomplete": has_incomplete,
    }
    log_doc["updated_at"] = dt.datetime.now().isoformat(timespec="seconds")
    log_doc["summary"] = build_usage_summary(log_doc)
    return log_doc


def _fmt_kr_tokens(n: int) -> str:
    n = int(n or 0)
    if n <= 0:
        return "0"
    if n >= 10_000:
        man = round(n / 10_000)
        return f"{man:,}만"
    if n >= 1_000:
        return f"{n / 1_000:.1f}천"
    return f"{n:,}"


def build_usage_summary(log_doc: dict) -> dict:
    """보고서 JSON에 붙일 경량 usage_summary(화면 하단 작은 회색 1~2줄용 · 달러 환산 없음)."""
    t = log_doc.get("totals") or {}
    total_tokens = int(t.get("total_tokens") or 0)
    cache_read = int(t.get("cache_read") or 0)
    searches = int(t.get("searches") or 0)
    by_model = t.get("by_model") or {}
    has_inc = bool(t.get("has_incomplete"))

    model_parts = []
    for fam in ("Opus", "Sonnet", "Gemini", "Haiku"):
        mt = int((by_model.get(fam) or {}).get("total_tokens") or 0)
        if mt > 0:
            model_parts.append(f"{fam} {_fmt_kr_tokens(mt)}")

    parts = []
    if searches > 0:
        parts.append(f"검색 {searches:,}번")
    if total_tokens > 0:
        tok_txt = f"토큰 약 {_fmt_kr_tokens(total_tokens)}"
        sub = []
        if model_parts:
            sub.append(" · ".join(model_parts))
        if cache_read > 0:
            sub.append(f"캐시 읽기 {_fmt_kr_tokens(cache_read)} 포함")
        if sub:
            tok_txt += f" ({' / '.join(sub)})"
        parts.append(tok_txt)
    if has_inc:
        parts.append("일부 단계 기록 없음")

    line = f"이번 호를 쓰는 데 {' · '.join(parts)}" if parts else "이번 호 사용량: 일부 단계 기록 없음"
    return {
        "searches": searches,
        "total_tokens": total_tokens,
        "cache_read": cache_read,
        "by_model": {k: int(v.get("total_tokens") or 0) for k, v in by_model.items() if int(v.get("total_tokens") or 0) > 0},
        "has_incomplete": has_inc,
        "incomplete_stages": list(log_doc.get("incomplete_stages") or []),
        "display_line": line,
    }


def save_usage_log(path: str, log_doc: dict):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    recompute_usage_totals(log_doc)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(log_doc, f, ensure_ascii=False, indent=2)
