"""넘김 문단 별도 단계 (scripts/handoff_writer.py · 2026-12-14 · 지시서 가-3·3-1)

데일리 본문이 확정된 뒤(글쓴이 → 검사 → 고쳐 쓰기가 끝난 뒤), 넘김 사건이 있는 날에만 이야기 1개(2~4문장)를 따로 쓴다.
  - 이 단계 글쓴이는 '왜'를 스스로 만들지 않는다. 판정관 독립 판독(pullback_verdicts)과 Python 사실만 쓸 수 있다.
  - 상태(깨짐·복귀)는 Python이 이미 정했다. 글은 그 상태를 옮길 뿐이다.
  - 본문(narr.json의 다른 칸)은 건드리지 않는다. 결과는 narr.json의 handoff_story 칸 하나에만 쓴다.
  - 같은 날 같은 종목의 동인 이야기가 있으면 merge_into(그 이야기 id)로 이어 붙인다(화면에서 하나로).
사용:
  python scripts/handoff_writer.py              # 사건이 있으면 쓰고, 없으면 handoff_story를 지우고 끝
  python scripts/handoff_writer.py --dry-context # 글쓴이에게 줄 자료만 out/handoff/에 쓰고 끝(호출 없음)
  python scripts/handoff_writer.py --remove      # handoff_story 칸 지우기(넘김 문단 때문에 검사가 막힐 때)
실패해도 발행을 막지 않는다: 글쓴이 호출이 실패하면 넘김 문단 없이 끝난다(종료 코드 0).
"""
import argparse
import datetime as dt
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.stdout.reconfigure(encoding="utf-8")

import handoff as ho  # noqa: E402

RECITAL_RE = re.compile(r"(맞았어요|틀렸어요|적중했어요|적중이에요|빗나갔어요|빗나감이에요|적중|빗나감)\s*[.!。]?\s*$")
RATIONALIZE_RE = re.compile(r"(일시적|기회|개미\s*털기|기계적\s*매도|저가\s*매수|싸게\s*살|흔들기)")
STILL_VALID_RE = re.compile(r"(아직\s*유효|여전히\s*유효|유효해요|유효합니다|살아\s*있어요|그림은\s*그대로)")


def load(p, d=None):
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return d


def dump(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def involved_tickers(today: dict) -> list:
    out = []
    for e in today.get("events") or []:
        t = e.get("ticker")
        if t and t not in out:
            out.append(t)
    return out


def build_context(facts: dict, narr: dict, judge: dict) -> dict:
    """글쓴이에게 줄 자료(사건 · 관련 항목 Python 숫자 · 판정관 판독 · 데일리 독립 판단 · 이어 붙일 동인 이야기)."""
    today = facts.get("handoff_today") or {}
    tks = involved_tickers(today)
    preds = [p for p in today.get("predictions") or [] if p.get("ticker") in tks]
    cands = [c for c in today.get("candidates") or [] if c.get("ticker") in tks]
    secs = [s for s in today.get("sectors") or [] if s.get("flipped")]
    verdicts = [v for v in (judge or {}).get("pullback_verdicts") or [] if str(v.get("ticker") or "").upper() in tks]
    roles = {str(j.get("symbol") or "").upper(): j for j in (judge or {}).get("stock_role_judgments") or []}
    opposite = []
    for t in tks:
        j = roles.get(t) or {}
        rv = j.get("role_verdict")
        weekly_dir = None
        for p in preds:
            if p.get("ticker") == t:
                weekly_dir = "up" if p.get("op") == ">=" else "down"
        if any(c.get("ticker") == t for c in cands):
            weekly_dir = "up"
        daily_dir = {"LONG_ACTIONABLE": "up", "SHORT_ACTIONABLE": "down"}.get(rv)
        if rv == "PRUNE" or (weekly_dir and daily_dir and weekly_dir != daily_dir):
            opposite.append({"ticker": t, "weekly": weekly_dir, "daily_role": rv, "daily_reason": (j.get("role_reason") or "")[:300]})
    # 같은 종목의 동인 이야기(본문) → 하나로 합침
    merge_into = None
    dtd = facts.get("drivers_today") or {}
    pb_by_t = {p.get("ticker"): p for p in dtd.get("pullbacks") or []}
    for blk in narr.get("story_blocks") or []:
        ref = blk.get("driver_ref")
        if not ref:
            continue
        cand = next((c for c in dtd.get("candidates") or [] if c.get("id") == ref), {})
        cand_t = set(cand.get("tickers") or []) | {t for t in pb_by_t if t in json.dumps(cand, ensure_ascii=False)}
        if cand_t & set(tks) or any(t in (blk.get("text") or "") for t in tks):
            merge_into = {"driver_ref": ref, "text": blk.get("text")}
            break
    has_opp_verdict = {str(v.get("ticker")).upper(): v.get("reason_kind") for v in verdicts}
    return {
        "market_date": today.get("market_date"), "handoff_asof": today.get("asof"), "kind": today.get("kind"),
        "events": today.get("events") or [], "predictions": preds, "candidates": cands, "sectors": secs,
        "judge_verdicts": verdicts, "verdict_kinds_by_ticker": has_opp_verdict,
        "daily_opposite_signals": opposite, "lowered_notes": today.get("lowered_notes") or [],
        "merge_into": merge_into,
        "rules": [
            "이야기 1개, 2~4문장. 모양: 무슨 일이 있었나 → 왜 그랬나(근거) → 주간이 본 그림에 무슨 뜻인가. 틀렸다고 볼 조건은 falsifier 칸에 따로 한 문장.",
            "'맞았어요/틀렸어요/적중/빗나감'으로 끝내지 않아요. 채점은 나열하지 않고 해석해요.",
            "'왜'는 judge_verdicts(판정관이 1차 출처로 판독한 것)와 이 자료의 Python 숫자로만 써요. 스스로 이유를 만들지 않아요. 판독이 없으면 '판정관 판독은 아직 없어요'라고 써요.",
            "틀리는 쪽으로 간 날을 '일시적·기계적 매도라 오히려 기회'로 읽으려면 그 종목 판독 reason_kind가 transient여야 해요. 판독이 없거나 leg_hit·burden이면 '주간이 본 그림이 약해졌어요'라고 써요.",
            "상태는 candidates[].state_kr·label을 그대로 옮겨요. 깨짐 관찰 중에는 '아직 유효'라고 쓰지 않고 '깨진 뒤 지켜보는 중'이라고 써요. 복귀는 오늘 상태가 복귀로 바뀐 날에만 써요.",
            "label이 '가격은 복귀, 근거는 약해진 채'면 그 말을 그대로 써요. 가격이 돌아왔다고 근거까지 돌아왔다고 쓰지 않아요.",
            "daily_opposite_signals가 있으면 '이번 주 데일리 판단은 주간 그림과 반대예요'라고 숨기지 않고 써요.",
            "merge_into가 있으면 그 동인 이야기 바로 뒤에 이어 붙는 문단이에요. 그 문단에 이미 쓴 사실을 되풀이하지 않아요.",
            "숫자는 이 자료에 있는 값만, 한 문장에 숫자 2개 이하. 거리는 % 또는 '보통 하루 움직임' 단위(distance_days)로. 매수·매도 권유 금지. '~요'체.",
        ],
    }


def lint(story: dict, ctx: dict, today: dict) -> list:
    """가-5 검사와 같은 규칙으로 스스로 한 번 확인(경고 문자열 목록)."""
    w = []
    text = (story.get("text") or "").strip()
    sents = [s for s in re.split(r"(?<=[.!?요])\s+", text) if s.strip()]
    if any(RECITAL_RE.search(s) for s in sents):
        w.append("handoff_recital: 채점 결과로 끝나는 문장이 있어요")
    if not (story.get("falsifier") or "").strip():
        w.append("handoff_no_falsifier: 틀렸다고 볼 조건이 없어요")
    kinds = ctx.get("verdict_kinds_by_ticker") or {}
    if RATIONALIZE_RE.search(text) and not any(k in ho.OPPORTUNITY_KINDS for k in kinds.values()):
        w.append("handoff_rationalize: 판정관의 '일시적' 판독 없이 일시적·기회 같은 말을 썼어요")
    obs = [c["ticker"] for c in today.get("candidates") or [] if c.get("state") == "observing"]
    if obs and STILL_VALID_RE.search(text):
        w.append("handoff_still_valid: 깨짐 관찰 중인 후보를 '유효'라고 썼어요")
    if not (2 <= len(sents) <= 4):
        w.append(f"handoff_length: 2~4문장이어야 하는데 {len(sents)}문장이에요")
    return w


PROMPT = """당신은 Curve Report 넘김 문단 글쓴이입니다. 데일리 본문은 이미 확정됐고, 당신은 '주간이 넘긴 것'에 오늘 생긴 일 하나만 따로 씁니다.
아래 HANDOFF_CONTEXT의 rules를 모두 지키세요. 상태·숫자는 Python 값, 이유는 판정관 판독(judge_verdicts)만 씁니다.
{feedback}
출력: JSON 객체 하나만 ```json 코드펜스로. 형식: {{"text": "2~4문장", "falsifier": "틀렸다고 볼 조건 한 문장(근거 있는 가격 자리 또는 날짜)"}}

HANDOFF_CONTEXT:
{ctx}
"""


def call_writer(ctx: dict, feedback: str = "", models=("opus", "sonnet"), timeout=300):
    import run_opus_writer as row
    claude = row.find_claude_cli()
    env = row.build_clean_env()
    prompt = PROMPT.format(ctx=json.dumps(ctx, ensure_ascii=False, indent=1),
                           feedback=("직전 초안의 문제(고쳐서 다시 쓰세요): " + feedback) if feedback else "")
    errs = []
    for m in models:
        try:
            rc, out, err, elapsed, _u = row.invoke_claude_once(claude, m, prompt, env, timeout, isolated_no_tools=True)
            if rc != 0:
                errs.append(f"{m}: rc={rc}")
                continue
            body = out
            try:
                env_j = json.loads(out)
                body = env_j.get("result") or out
            except Exception:
                pass
            return row.extract_json_object(body), m
        except Exception as e:
            errs.append(f"{m}: {e}")
    raise RuntimeError("; ".join(errs))


def assemble(story: dict, ctx: dict, today: dict, model: str, warns: list) -> dict:
    tks = involved_tickers(today)
    return {
        "title": "주간이 넘긴 것 · " + " · ".join(tks or [e.get("name") for e in today.get("events") or [] if e.get("name")]),
        "text": (story.get("text") or "").strip(),
        "falsifier": (story.get("falsifier") or "").strip(),
        "tickers": tks,
        "events": [e.get("text") for e in today.get("events") or []],
        "notes": list(ctx.get("lowered_notes") or []) + [f"{c['ticker']}: {c.get('label')}" for c in ctx.get("candidates") or []],
        "merge_into": (ctx.get("merge_into") or {}).get("driver_ref"),
        "verdicts_used": [{"ticker": v.get("ticker"), "reason_kind": v.get("reason_kind"), "verdict": v.get("verdict"),
                           "source": v.get("source")} for v in ctx.get("judge_verdicts") or []],
        "handoff_asof": today.get("asof"), "market_date": today.get("market_date"),
        "writer_model": model, "lint_warnings": warns,
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--facts", default=os.path.join(DATA, "facts.json"))
    ap.add_argument("--narr", default=os.path.join(DATA, "narr.json"))
    ap.add_argument("--judge", default=os.path.join(DATA, "neon_judge.json"))
    ap.add_argument("--dry-context", action="store_true")
    ap.add_argument("--remove", action="store_true")
    a = ap.parse_args()
    narr = load(a.narr, {}) or {}
    if a.remove:
        if narr.pop("handoff_story", None) is not None:
            dump(a.narr, narr)
        print("HANDOFF STORY REMOVED")
        return 0
    facts = load(a.facts, {}) or {}
    today = facts.get("handoff_today") or {}
    if today.get("error") or not today.get("has_event"):
        if narr.pop("handoff_story", None) is not None:
            dump(a.narr, narr)
        print(f"HANDOFF NO EVENT ({today.get('market_date')}): 넘김 사건이 없어 문단을 쓰지 않아요" + (f" · {today.get('error')}" if today.get("error") else ""))
        return 0
    ctx = build_context(facts, narr, load(a.judge, {}) or {})
    out_dir = os.path.join(ROOT, "out", "handoff")
    dump(os.path.join(out_dir, f"context_{today.get('market_date')}.json"), ctx)
    if a.dry_context:
        print(f"HANDOFF CONTEXT OK: 사건 {len(ctx['events'])}건 → out/handoff/context_{today.get('market_date')}.json")
        return 0
    try:
        story, model = call_writer(ctx)
        warns = lint(story, ctx, today)
        if warns:
            story2, model2 = call_writer(ctx, feedback=" / ".join(warns))
            warns2 = lint(story2, ctx, today)
            if len(warns2) <= len(warns):
                story, model, warns = story2, model2, warns2
    except Exception as e:
        print(f"[경고] 넘김 문단 글쓴이 실패 — 넘김 문단 없이 발행 계속: {e}", file=sys.stderr)
        narr.pop("handoff_story", None)
        dump(a.narr, narr)
        return 0
    narr["handoff_story"] = assemble(story, ctx, today, model, warns)
    dump(a.narr, narr)
    print(f"HANDOFF STORY OK ({today.get('market_date')}): 사건 {len(ctx['events'])}건 · model={model} · 이어 붙임={narr['handoff_story']['merge_into']} · 경고 {len(warns)}건")
    return 0


if __name__ == "__main__":
    sys.exit(main())
