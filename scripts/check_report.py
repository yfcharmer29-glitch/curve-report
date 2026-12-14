"""리포트 Python 검사 3종 (4단계 · 2026-12-12) — 글쓴이가 narr.json을 쓴 직후, 감사관보다 먼저 돌아요.

C1 신호판 당일성 : 신호판 4개·변곡점의 asof가 기준일이고 collect.py가 계산한 값인지 (보관본 검사 땐 보관본 신호판도) + chart_grid 금지
C2 숫자 날짜     : 하루 늦은(is_stale) 매크로 값이 본문에 나오면 같은 문장에 날짜 꼬리표가 있는지,
                   '오늘·하루 새' 같은 당일 표현과 함께 쓰이지 않았는지, 기준일 뒤 선물 스냅샷 값이 본문에 없는지
C3 상대수익      : '버텼다·선방·폭락장에도' 같은 표현과 함께 나온 종목은 SPY 대비 1일 초과수익이 0보다 큰지,
                   바구니 이름과 함께 나오면 바구니 중앙값이 0보다 큰지
C4 문체 경고     : (2026-12-12) 도구 이름·장부 동사·상태 이름 인용·잣대 없는 거래대금·'어제 한 말' 칸 모양·주장 사슬 모양.
                   발행을 막지 않아요. checks.json의 style_warnings에만 남고 passed·종료 코드에 영향이 없어요.

결과는 data/checks.json: {market_date, narr_sha256, passed, failures:[{check, field, sentence, reason}], style_warnings:[…]}. 불합격이면 종료 코드 1.
단어 목록은 data/check_terms.json (코드 수정 없이 조정).

사용법
  python scripts/check_report.py                      # 오늘 narr.json + facts.json 검사 → data/checks.json
  python scripts/check_report.py --archive-dry-run    # 보관된 데일리 리포트 전부를 검사해 표로만 보여 줌 (아무 파일도 안 씀)
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
BUNDLE_PATH = os.path.join(ROOT, "app", "data", "sample_bundle.js")
CHECKS_PATH = os.path.join(DATA_DIR, "checks.json")
TERMS_PATH = os.path.join(DATA_DIR, "check_terms.json")
FRED_ITEMS = ("us02y", "us10y", "fed_gap", "yc_10_2", "hy_oas", "be10y", "net_liq", "icsa")


def load_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def file_sha256(path):
    """narr.json 내용의 지문. 줄바꿈(CRLF/LF)·들여쓰기가 달라도 내용이 같으면 같은 값 (2026-12-12 · 윈도 git 줄바꿈 변환 대비)."""
    with open(path, "r", encoding="utf-8") as f:
        doc = json.load(f)
    canon = json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


# ---------------- 본문 문장 뽑기 ----------------
SENT_SPLIT = re.compile(r"(?<=[.!?。])\s+|\n+")


def iter_sentences(narr, skip_keys):
    """narr 안의 모든 글을 (필드 경로, 문장)으로 돌려줘요. 차트 좌표·출처·날짜 같은 칸은 건너뜀."""
    def walk(node, path):
        if isinstance(node, dict):
            for k, v in node.items():
                if k in skip_keys:
                    continue
                yield from walk(v, f"{path}.{k}" if path else k)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                yield from walk(v, f"{path}[{i}]")
        elif isinstance(node, str):
            for s in SENT_SPLIT.split(node):
                s = s.strip()
                if s:
                    yield path, s
    yield from walk(narr, "")


def num_pattern(v, dec=2):
    """4.78 → '4.78'이 다른 숫자의 일부가 아닐 때만 맞는 정규식."""
    txt = f"{v:,.{dec}f}"
    return re.compile(r"(?<![\d.,])" + re.escape(txt) + r"(?![\d])")


# ---------------- 검사 ----------------
def check_c1(facts, market_date, narr=None, archive=None):
    fails = []
    sigs = facts.get("signals") or []
    if len(sigs) < 4:
        fails.append({"check": "C1", "field": "facts.signals", "sentence": "", "reason": f"신호판이 {len(sigs)}개뿐이에요(4개 필요)"})
    for x in sigs:
        if x.get("asof") != market_date:
            fails.append({"check": "C1", "field": f"facts.signals[{x.get('key')}]", "sentence": x.get("sub") or "", "reason": f"신호 날짜 {x.get('asof')} ≠ 기준일 {market_date}"})
        if x.get("source") != "collect.py":
            fails.append({"check": "C1", "field": f"facts.signals[{x.get('key')}]", "sentence": x.get("sub") or "", "reason": "collect.py가 계산한 신호가 아니에요(예전 값 복사 의심)"})
    infl = ((facts.get("macro") or {}).get("inflection")) or {}
    if infl.get("asof") != market_date:
        fails.append({"check": "C1", "field": "facts.macro.inflection", "sentence": "; ".join(infl.get("reasons") or [])[:120], "reason": f"변곡점 날짜 {infl.get('asof')} ≠ 기준일 {market_date}"})
    grid = [i for i, b in enumerate((narr or {}).get("story_blocks") or []) if isinstance(b, dict) and b.get("type") == "chart_grid"]
    if grid:
        fails.append({"check": "C1", "field": f"story_blocks{grid}", "sentence": "", "reason": "금지된 chart_grid(분할 차트) 블록이 있어요 — 모든 차트는 전체 폭 chart_single"})
    if narr and narr.get("asof") and narr["asof"] != market_date:
        fails.append({"check": "C1", "field": "narr.asof", "sentence": "", "reason": f"글 날짜 {narr['asof']} ≠ 기준일 {market_date}"})
    if archive is not None:
        a_sigs = archive.get("signals") or []
        if [(x.get("key"), x.get("state"), x.get("light"), x.get("asof")) for x in a_sigs] != [(x.get("key"), x.get("state"), x.get("light"), x.get("asof")) for x in sigs]:
            fails.append({"check": "C1", "field": "archive.signals", "sentence": "", "reason": "보관본 신호판이 그날 계산값과 달라요"})
        for k, v in (("archive.asof", archive.get("asof")), ("archive.narr.asof", (archive.get("narr") or {}).get("asof")), ("archive.audit.asof", (archive.get("audit") or {}).get("asof"))):
            if v and v != market_date:
                fails.append({"check": "C1", "field": k, "sentence": "", "reason": f"{v} ≠ 기준일 {market_date}"})
    return fails


def check_c2(facts, market_date, narr, terms):
    fails = []
    items = {it.get("id"): it for it in ((facts.get("macro_atlas") or {}).get("items") or [])}
    words = terms.get("macro_item_words") or {}
    same_day = terms.get("same_day_words") or []
    tags = terms.get("stale_tags") or []
    stale = []
    for iid, it in items.items():
        if not it.get("is_stale") or it.get("value") is None:
            continue
        v = float(it["value"])
        pats = [num_pattern(v, 2)]
        if iid == "hy_oas":
            pats.append(re.compile(r"(?<![\d])" + str(int(round(v * 100))) + r"\s*bp"))
        stale.append((iid, it, pats))
    snap = []
    for sym, rec in (facts.get("futures_snapshot") or {}).items():
        val = rec.get("close") if isinstance(rec, dict) else None
        if val and (rec.get("time") or "") > market_date:
            snap.append((sym, rec, [num_pattern(float(val), 0), num_pattern(float(val), 1), num_pattern(float(val), 2)]))
    for field, s in iter_sentences(narr, set(terms.get("skip_keys") or [])):
        for iid, it, pats in stale:
            if not any(p.search(s) for p in pats):
                continue
            if words.get(iid) and not any(w in s for w in words[iid]):
                continue  # 같은 숫자지만 다른 대상
            tagged = any(t in s for t in tags)
            sd = [w for w in same_day if w in s]
            if not tagged:
                fails.append({"check": "C2", "field": field, "sentence": s, "reason": f"{it.get('name')} 값은 {it.get('asof')} 기준(하루 늦은 값)인데 날짜 꼬리표가 없어요"})
            elif sd:
                fails.append({"check": "C2", "field": field, "sentence": s, "reason": f"하루 늦은 {it.get('name')} 값을 '{sd[0]}' 같은 당일 표현과 함께 썼어요"})
        for sym, rec, pats in snap:
            if any(p.search(s) for p in pats):
                fails.append({"check": "C2", "field": field, "sentence": s, "reason": f"{sym} {rec.get('time')} 새벽 스냅샷 값({rec.get('close')})을 본문 숫자로 썼어요"})
    return fails


QUOTE_RE = re.compile(r"'[^']*'|‘[^’]*’|\"[^\"]*\"|“[^”]*”")
CLAUSE_SEP = re.compile(r"\s+vs\.?\s+|\s+VS\s+|반면|하지만|그러나|지만[, ]|는데[, ]|하되\s|되,\s|고,\s|,\s")


def split_clauses(s):
    """문장을 대비 표현·쉼표로 나눠요. 괄호 안 쉼표(PANW, APP)는 나누지 않아요."""
    masked, depth = [], 0
    for ch in s:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth = max(0, depth - 1)
        masked.append("\x00" if (ch == "," and depth) else ch)
    parts = CLAUSE_SEP.split("".join(masked))
    return [p.replace("\x00", ",").strip() for p in parts if p and p.strip()]


def _mentioned_tickers(s, universe, aliases):
    found = set()
    for t in universe:
        if re.search(r"(?<![A-Za-z0-9=/])" + re.escape(t) + r"(?![A-Za-z0-9=/])", s):
            found.add(t)
    for t, names in (aliases or {}).items():
        if t in universe and any(n in s for n in names):
            found.add(t)
    return found


def check_c3(facts, narr, terms):
    fails = []
    rp = facts.get("rel_perf") or {}
    if not rp.get("ok"):
        return [{"check": "C3", "field": "facts.rel_perf", "sentence": "", "reason": f"상대수익 자료가 없어 검사 못 함: {rp.get('why')}"}], True
    items = rp.get("items") or {}
    baskets = {b["sector"]: b for b in rp.get("baskets") or []}
    hold = terms.get("hold_words") or []
    excl = terms.get("hold_exclude") or []
    crash = terms.get("crash_context") or []
    b_alias = terms.get("basket_aliases") or {}
    for field, s in iter_sentences(narr, set(terms.get("skip_keys") or [])):
        # 따옴표 안(가설·메모 인용)은 오늘 주가 서술이 아니라서 빼고, 대비 문장은 절마다 따로 봐요
        for cl in split_clauses(QUOTE_RE.sub(" ", s)):
            c_clean = cl
            for e in excl:
                c_clean = c_clean.replace(e, " ")
            hw = [w for w in hold if w in c_clean] + [w for w in crash if w in cl]
            if not hw:
                continue
            for t in sorted(_mentioned_tickers(cl, items.keys(), terms.get("ticker_aliases"))):
                ex = items[t]["ex_spy_1d"]
                if ex <= 0:
                    fails.append({"check": "C3", "field": field, "sentence": s,
                                  "reason": f"'{hw[0]}' 표현인데 {t}는 SPY보다 {ex:+.2f}%p (지수보다 더 빠졌거나 같아요)"})
            for bname, names in b_alias.items():
                if any(n in cl for n in names) and bname in baskets:
                    med = baskets[bname].get("ex_spy_1d_med")
                    if med is not None and med <= 0:
                        fails.append({"check": "C3", "field": field, "sentence": s,
                                      "reason": f"'{hw[0]}' 표현인데 '{bname}' 바구니 SPY 대비 중앙값이 {med:+.2f}%p예요"})
    return fails, False


AMOUNT_RE = re.compile(r"\$\s?[\d,]+(?:\.\d+)?\s?[BMK](?![A-Za-z])|[\d,.]+\s?(?:억|조)\s?달러")
STATUS_QUOTE_TMPL = r"['‘\"“]\s*(?:{})\s*['’\"”]"
RETIRED_LEVEL_SPECS = [
    ("SMH", ["SMH"], [r"(?<![\d.,])480(?:\.0+)?(?![\d])"]),
    ("ES=F", ["ES=F", "S&P 500 선물", "S&P500 선물", "S&P 선물"], [r"(?<![\d.,])7,?450(?:\.0+)?(?![\d])"]),
    ("PWR", ["PWR", "콴타"], [r"(?<![\d.,])641\.08(?![\d])"]),
    ("PANW", ["PANW", "팔로알토", "팔로 알토"], [r"(?<![\d.,])398\.72(?![\d])", r"(?<![\d.,])421\.22(?![\d])"]),
]
RETIRED_LINE_WORDS = ("확인선", "관문", "박스", "선")
DISTANCE_RECITAL_RE = re.compile(r"(?:추세선|저항선|지지선|철회선|넥라인|상단선|하단선|라인|선)[^.!?。\n]{0,24}[+-]\s?\d+(?:\.\d+)?%")
NUM_TOKEN_RE = re.compile(r"(?<!\[)\b\d+(?:,\d{3})*(?:\.\d+)?%?(?!\])")
INDICATOR_TICKERS_C4 = {"US02Y", "US10Y", "US30Y", "US03MY", "WTICOUSD", "BCOUSD", "XAUUSD", "XCUUSD", "HYG/IEF", "HYG", "IEF", "DXY", "VIX", "BTCUSDT"}
GRADE_RECITAL_RE = re.compile(r"맞았어요|적중했어요|틀렸어요|오답이에요|고쳤어요|바로잡아요|정정해요|\d+\s*건\s*중\s*\d+\s*건|적중률")


def _word_re(w):
    """영문 낱말(MAIN·SUB·facts 등)은 다른 낱말의 일부일 때 안 걸리게, 한글은 그대로 찾아요."""
    if re.fullmatch(r"[A-Za-z_]+", w):
        return re.compile(r"(?<![A-Za-z_])" + re.escape(w) + r"(?![A-Za-z_])")
    return re.compile(re.escape(w))


def check_c4(narr, terms, facts=None):
    """C4 문체 경고 (2026-12-12) — 발행을 막지 않고 보고만 해요. checks.json의 style_warnings로 남겨요.
    ① 우리 도구·내부 이름(Python·판정관·장부·신호판·영문 상태 코드 등)이 글에 나옴, 독자를 '사용자'라고 부름
    ② 장부 동사(~로 둬요·적어요·판정됐어요·켜졌어요 등)
    ③ 상태 이름을 따옴표로 옮김('유지'·'강화'·'대기' 등)
    ④ 거래대금 금액을 잣대(평소 대비·비중·기간 위치·비교) 없이 씀
    ⑤ '어제 한 말' 칸: 제목, 3개 초과, 머리말(고쳤어요:·맞았어요: 등)
    ⑥ 주장 사슬 모양: 장 첫머리 주장 블록 유무, 긴 문단(5문장 넘음), 설명형 캡션('Figure'), 자료 없이 문단 세 개 연속"""
    warns = []
    skip = set(terms.get("skip_keys") or []) | set(terms.get("style_skip_keys") or [])
    machine = [(w, _word_re(w)) for w in terms.get("style_machine_words") or []]
    reader = terms.get("style_reader_words") or []
    verbs = terms.get("style_ledger_verbs") or []
    status = terms.get("style_status_words") or []
    status_re = re.compile(STATUS_QUOTE_TMPL.format("|".join(re.escape(s) for s in status))) if status else None
    yard = terms.get("style_yardstick_words") or []
    for field, s in iter_sentences(narr, skip):
        hit_m = [w for w, rx in machine if rx.search(s)]
        if hit_m:
            warns.append({"check": "C4", "kind": "machine", "field": field, "sentence": s,
                          "reason": f"도구·내부 이름을 글에 썼어요: {', '.join(hit_m[:4])} → 시장 말로 바꿔요"})
        hit_r = [w for w in reader if w in s]
        if hit_r:
            warns.append({"check": "C4", "kind": "reader", "field": field, "sentence": s,
                          "reason": f"독자를 '{hit_r[0]}'라고 불렀어요 → '작업대의 ○○선', '그어 둔 박스'처럼 선 이름으로"})
        hit_v = [v for v in verbs if v in s]
        if hit_v:
            warns.append({"check": "C4", "kind": "ledger_verb", "field": field, "sentence": s,
                          "reason": f"장부 동사: '{hit_v[0].strip()}' → 판단(~예요·~라고 봐요)으로 끝내요"})
        if status_re and status_re.search(s):
            warns.append({"check": "C4", "kind": "status_quote", "field": field, "sentence": s,
                          "reason": f"상태 이름을 따옴표로 옮겼어요: {status_re.search(s).group(0)} → 칩에 맡기고 이야기를 써요"})
        if "거래대금" in s:
            for cl in split_clauses(s):
                if "거래대금" in cl and AMOUNT_RE.search(cl) and not any(y in cl for y in yard):
                    warns.append({"check": "C4", "kind": "yardstick", "field": field, "sentence": s,
                                  "reason": f"거래대금 금액에 잣대가 없어요: '{AMOUNT_RE.search(cl).group(0)}' → 평소 대비(vt_x30)·비중(vt_share_pct)으로"})
                    break
        if any(lw in s for lw in RETIRED_LINE_WORDS):
            for rtk, rnames, rpats in RETIRED_LEVEL_SPECS:
                tk_hit = any(
                    (re.search(r"(?<![A-Za-z0-9=/])" + re.escape(rn) + r"(?![A-Za-z0-9=/])", s) if re.fullmatch(r"[A-Za-z0-9=/]+", rn) else (rn in s))
                    for rn in rnames
                )
                if tk_hit and any(re.search(rp, s) for rp in rpats):
                    warns.append({"check": "C4", "kind": "retired_level", "field": field, "sentence": s,
                                  "reason": f"지운 시스템 기준선({rtk})을 '그어 둔 선'처럼 썼어요 → 새 주장·기준선 표현에 쓰지 않아요"})
                    break
        dm = DISTANCE_RECITAL_RE.search(s)
        if dm:
            warns.append({"check": "C4", "kind": "distance_recital", "field": field, "sentence": s,
                          "reason": f"선 거리 낭독('{dm.group(0)}') → 거리%는 칩에 맡기고 시장 뜻만 써요"})
        if field != "closing.prediction_note":
            gm = GRADE_RECITAL_RE.search(s)
            if gm:
                warns.append({"check": "C4", "kind": "grade_recital", "field": field, "sentence": s,
                              "reason": f"채점 낭독('{gm.group(0)}') → 결과는 표·칩에 맡기고, 판단이 바뀔 때만 '왜'로 해석해요"})
    # ⑥ 주장 사슬 모양 (주장 한두 문장 → 자료 → 그림이 보여 주는 것)
    blocks = narr.get("story_blocks") or []
    sent_n = lambda t: len([x for x in SENT_SPLIT.split(str(t or "")) if x.strip()])
    max_sent = terms.get("style_paragraph_max_sentences") or 5
    cap_bad = terms.get("style_caption_desc_marks") or []
    has_claim = False
    run = 0
    visual_types = {"chart_single", "compare_chart", "rel_bars", "ratesens_table", "data_table", "macro_strip", "stock_metrics", "news_quote", "callout", "regime_brief"}
    for i, b in enumerate(blocks):
        if not isinstance(b, dict):
            continue
        t = b.get("type")
        if t == "claim" or (t == "regime_brief" and b.get("claim")):
            has_claim = True
        paras = [b.get("text")] if t == "paragraph" else (b.get("paragraphs") or []) if t == "regime_brief" else []
        for j, ptxt in enumerate(paras):
            if sent_n(ptxt) > max_sent:
                warns.append({"check": "C4", "kind": "long_para", "field": f"story_blocks[{i}]" + (f".paragraphs[{j}]" if t == "regime_brief" else ".text"),
                              "sentence": str(ptxt)[:160], "reason": f"한 문단이 {sent_n(ptxt)}문장이에요(최대 {max_sent}). 주장 → 자료 → 그림이 보여 주는 것으로 쪼개요"})
        cap = b.get("caption") or b.get("chart_caption")
        if cap and any(str(cap).lstrip().startswith(m) or (m.startswith("*") and m[1:] in str(cap)) for m in cap_bad):
            warns.append({"check": "C4", "kind": "caption", "field": f"story_blocks[{i}].caption", "sentence": str(cap)[:160],
                          "reason": "자료 캡션이 설명이에요 → 이 그림이 보여 주는 주장 한두 문장으로"})
        if t == "paragraph":
            run += 1
            if run == 3:
                warns.append({"check": "C4", "kind": "visual_gap", "field": f"story_blocks[{i}]", "sentence": str(b.get("text") or "")[:120],
                              "reason": "자료 없이 문단이 세 개째 이어져요 → 숫자는 그림·표로 꺼내요"})
        elif t in visual_types or t == "claim":
            run = 0
    if blocks and not has_claim:
        warns.append({"check": "C4", "kind": "claim", "field": "story_blocks", "sentence": "",
                      "reason": "장 첫머리 주장(claim 블록·regime_brief.claim)이 하나도 없어요"})
    # ⑤ '어제 한 말' 칸
    cfy = ((narr.get("thesis") or {}).get("changed_from_yesterday") or {})
    items = cfy.get("items") or []
    want_label = terms.get("style_delta_label")
    if want_label and cfy and cfy.get("label") != want_label:
        warns.append({"check": "C4", "kind": "delta", "field": "thesis.changed_from_yesterday.label", "sentence": str(cfy.get("label") or ""),
                      "reason": f"칸 제목은 '{want_label}'이에요"})
    mx = terms.get("style_delta_max_items") or 3
    if len(items) > mx:
        warns.append({"check": "C4", "kind": "delta", "field": "thesis.changed_from_yesterday.items", "sentence": "",
                      "reason": f"{len(items)}개예요(최대 {mx}개). 결론을 바꾼 것만 남기고 자료 정정은 housekeeping으로"})
    for i, it in enumerate(items):
        head = str(it).lstrip()
        pre = next((p for p in terms.get("style_delta_prefixes") or [] if head.startswith(p)), None)
        if pre:
            warns.append({"check": "C4", "kind": "delta", "field": f"thesis.changed_from_yesterday.items[{i}]", "sentence": str(it),
                          "reason": f"머리말 '{pre}' → 무엇을 예상했는지·시장이 어떻게 갔는지·왜·지금 판단 순의 해석으로 써요"})
    # ⑦ 그어 둔 선이 오늘 말한 것 (lines_today) — C4 line_numbers / fixed_valence + C5 구조 경고
    n_lt = narr.get("lines_today")
    f_lt = (facts or {}).get("lines_today")
    ind_links = (facts or {}).get("indicator_links") or {}
    neutral_tks = set(INDICATOR_TICKERS_C4)
    if isinstance(f_lt, list):
        for g in f_lt:
            if any(v.get("view") == "neutral" for v in (g.get("verdicts") or [])):
                neutral_tks.add(g.get("ticker"))
    if isinstance(n_lt, list):
        for idx, item in enumerate(n_lt):
            if not isinstance(item, dict):
                continue
            txt = str(item.get("text") or "")
            tk = str(item.get("ticker") or "")
            # 숫자 개수 > 2 경고 (각주 [1] 제외)
            nums = NUM_TOKEN_RE.findall(re.sub(r"\[\d+\]", "", txt))
            if len(nums) > 2:
                warns.append({"check": "C4", "kind": "line_numbers", "field": f"lines_today[{idx}].text", "sentence": txt[:160],
                              "reason": f"{tk} 선 설명에 숫자가 {len(nums)}개예요(최대 2개 이하 권장 · 칩에 맡기고 뜻만 써요)"})
            # 지표 선 호재/악재 고정 단정 경고
            if tk in neutral_tks and ("호재" in txt or "악재" in txt):
                link_obj = ind_links.get(tk) if isinstance(ind_links, dict) else None
                link_tks = []
                if isinstance(link_obj, dict):
                    for lk in ("together", "opposite", "macro_together", "macro_opposite"):
                        link_tks.extend([z.get("ticker") for z in (link_obj.get(lk) or []) if isinstance(z, dict) and z.get("ticker")])
                has_rel_basis = bool(link_obj) and (
                    any(lt_k in txt for lt_k in link_tks)
                    or any(w in txt for w in ("같이", "반대로", "상관", "업종", "밀렸", "올랐"))
                )
                if not has_rel_basis:
                    warns.append({"check": "C4", "kind": "fixed_valence", "field": f"lines_today[{idx}].text", "sentence": txt[:160],
                                  "reason": f"지표 선({tk})에 indicator_links 근거 없이 '호재/악재'로 단정했어요 → 거시 판단 + 같이/반대로 움직인 쪽을 함께 써요"})
        if isinstance(f_lt, list):
            n_sig = [(str(x.get("ticker") or ""), list(x.get("line_ids") or [])) for x in n_lt if isinstance(x, dict)]
            f_sig = [(str(x.get("ticker") or ""), list(x.get("line_ids") or [])) for x in f_lt if isinstance(x, dict)]
            if n_sig != f_sig:
                warns.append({"check": "C5", "kind": "lines_today_mismatch", "field": "lines_today", "sentence": "",
                              "reason": f"narr.lines_today({n_sig})가 facts.lines_today({f_sig})와 종목·아이디 순서가 달라요"})
    # ⑧ 새 주장의 기준선 출처(level_source) 누락 경고 (발행 차단 안 함)
    neon_path = os.path.join(DATA_DIR, "neon_judge.json")
    neon_doc = load_json(neon_path, {}) if facts is not None else {}
    for c in (neon_doc.get("daily_claim_grading") or []):
        if isinstance(c, dict) and c.get("level") is not None and not (c.get("level_source") or c.get("line_id")):
            warns.append({"check": "C4", "kind": "level_no_source", "field": f"daily_claim_grading[{c.get('id') or ''}]",
                          "sentence": str(c.get("claim") or "")[:140],
                          "reason": f"{c.get('ticker')} 기준선({c.get('level')})의 출처(level_source)가 없어요 → 작업대 선 ID · 날짜 붙은 전고점/전저점/매물대 · 이동평균 이름을 적어요"})
    return warns


def run_style(narr, terms, facts=None):
    seen, uniq = set(), []
    for x in check_c4(narr, terms, facts=facts) + check_drivers(narr, facts) + check_handoff(narr, facts):
        k = (x["kind"], x["field"], x["sentence"])
        if k not in seen:
            seen.add(k)
            uniq.append(x)
    return uniq


DRIVER_MARKS = ("●", "◐", "○", "①", "②", "③", "④", "⑤")
DRIVER_STATUS_WORDS = ("버팀", "흔들림", "꺾임")
DRIVER_DATE_RE = re.compile(r"\d{1,2}/\d{1,2}|\d+\s*(?:년물|거래일|일선|주선|분기|월|년)")  # 날짜·이름 속 숫자(10년물·20거래일·11월)는 세지 않음
DRIVER_NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")


def check_drivers(narr, facts):
    """동인 지도 검사(2026-12-14 · 경고만 · 발행 차단 안 함)
    driver_noise: 후보가 없는 날 동인 문단 / driver_listing: 다리 이름·기호로 시작하거나 숫자 4개 초과
    pullback_no_falsifier: '눌림' 판독에 틀렸다고 볼 조건 없음 / driver_place: 01장 밖에 놓임"""
    warns = []
    dtd = (facts or {}).get("drivers_today")
    if not isinstance(dtd, dict) or dtd.get("error"):
        return warns
    cand_ids = {c.get("id") for c in dtd.get("candidates") or []}
    legs = dtd.get("status") or {}
    leg_names = [v.get("name") for v in legs.values() if v.get("name")] + [f"{v.get('short')} 다리" for v in legs.values() if v.get("short")]
    blocks = narr.get("story_blocks") or []
    ch2 = next((i for i, b in enumerate(blocks) if b.get("type") == "heading" and str(b.get("kicker") or "").strip() in ("02", "2")), None)
    for i, b in enumerate(blocks):
        if b.get("type") != "paragraph":
            continue
        ref = b.get("driver_ref")
        text = str(b.get("text") or "")
        field = f"story_blocks[{i}]"
        if not ref:
            if "근거가 살아 있는 눌림" in text and not str(b.get("falsifier") or "").strip():
                warns.append({"check": "C4", "kind": "pullback_no_falsifier", "field": field, "sentence": text[:160],
                              "reason": "'근거가 살아 있는 눌림' 판독에 틀렸다고 볼 조건(falsifier: 가격 자리 + 다음 다리 확인일)이 없어요"})
            continue
        if not cand_ids:
            warns.append({"check": "C4", "kind": "driver_noise", "field": field, "sentence": text[:160],
                          "reason": "오늘은 동인 이야기 후보가 없는데 동인 문단이 있어요 → 바뀔 때만 써요(변화 없음 문장도 금지)"})
        elif ref not in cand_ids:
            warns.append({"check": "C4", "kind": "driver_noise", "field": field, "sentence": text[:160],
                          "reason": f"driver_ref '{ref}'가 오늘 후보({', '.join(sorted(x for x in cand_ids if x))})에 없어요"})
        head = text.lstrip(" \"'“‘[(")
        starts_bad = head.startswith(DRIVER_MARKS) or any(head.startswith(w) for w in DRIVER_STATUS_WORDS) or any(n and head.startswith(n) for n in leg_names) or "다리" in head[:6]
        nums = DRIVER_NUM_RE.findall(DRIVER_DATE_RE.sub(" ", text))
        if starts_bad or len(nums) > 4:
            why = []
            if starts_bad:
                why.append("다리 이름·상태·기호로 시작해요 → 무슨 일이 있었는지로 시작해요")
            if len(nums) > 4:
                why.append(f"숫자가 {len(nums)}개예요(4개 이하)")
            warns.append({"check": "C4", "kind": "driver_listing", "field": field, "sentence": text[:160], "reason": " · ".join(why)})
        if (str(ref).startswith("PULLBACK_") or "눌림" in text) and not str(b.get("falsifier") or "").strip():
            warns.append({"check": "C4", "kind": "pullback_no_falsifier", "field": field, "sentence": text[:160],
                          "reason": "하락 판독 문단에 틀렸다고 볼 조건(falsifier: 근거 있는 가격 자리 + 다음 다리 확인일)이 없어요"})
        if ch2 is not None and i > ch2:
            warns.append({"check": "C4", "kind": "driver_place", "field": field, "sentence": text[:160],
                          "reason": "동인 이야기는 01장 안(02장 제목 앞)에 둬요"})
    return warns


def check_handoff(narr, facts):
    """주간 → 데일리 넘김 문단 검사(2026-12-14 · 지시서 가-5·3-1 · 경고만 · 발행 차단 안 함)
    handoff_noise: 넘김 사건이 없는 날 넘김 문단 / handoff_recital: 채점 결과로 끝나는 문장 / handoff_no_falsifier: 틀렸다고 볼 조건 없음
    handoff_rationalize: 판정관 '일시적' 판독 없이 일시적·기회·개미털기 / handoff_still_valid: 깨짐 관찰 중인데 '유효'
    handoff_story_count: 동인 이야기와 합쳐 하루 3개 넘음"""
    hs = (narr or {}).get("handoff_story")
    if not isinstance(hs, dict) or not str(hs.get("text") or "").strip():
        return []
    try:
        import handoff_writer as hw
    except Exception:
        return []
    warns = []
    text = str(hs.get("text") or "")
    today = (facts or {}).get("handoff_today") or {}
    field = "handoff_story"
    if not today.get("has_event"):
        warns.append({"check": "C4", "kind": "handoff_noise", "field": field, "sentence": text[:160],
                      "reason": "오늘은 넘김 사건이 없는데 넘김 문단이 있어요 → 바뀔 때만 써요"})
    sents = [s for s in re.split(r"(?<=[.!?요])\s+", text) if s.strip()]
    for s in sents:
        if hw.RECITAL_RE.search(s):
            warns.append({"check": "C4", "kind": "handoff_recital", "field": field, "sentence": s[:160],
                          "reason": "'맞았어요/틀렸어요/적중/빗나감'으로 끝나요 → 왜 그랬는지와 주간 그림에 주는 뜻으로 써요"})
    if not str(hs.get("falsifier") or "").strip():
        warns.append({"check": "C4", "kind": "handoff_no_falsifier", "field": field, "sentence": text[:160],
                      "reason": "틀렸다고 볼 조건(falsifier)이 없어요"})
    kinds = [v.get("reason_kind") for v in hs.get("verdicts_used") or []]
    if hw.RATIONALIZE_RE.search(text) and not any(k in hw.ho.OPPORTUNITY_KINDS for k in kinds):
        warns.append({"check": "C4", "kind": "handoff_rationalize", "field": field, "sentence": text[:160],
                      "reason": "판정관의 1차 출처 '일시적' 판독 없이 일시적·기회·개미털기 같은 말을 썼어요 → '주간이 본 그림이 약해졌어요'"})
    obs = [c.get("ticker") for c in today.get("candidates") or [] if c.get("state") == "observing"]
    if obs and hw.STILL_VALID_RE.search(text):
        warns.append({"check": "C4", "kind": "handoff_still_valid", "field": field, "sentence": text[:160],
                      "reason": f"깨짐 관찰 중({', '.join(obs)})인데 '유효'라고 썼어요 → '깨진 뒤 지켜보는 중'"})
    n_drv = sum(1 for b in (narr.get("story_blocks") or []) if b.get("type") == "paragraph" and b.get("driver_ref"))
    if n_drv + (0 if hs.get("merge_into") else 1) > 3:
        warns.append({"check": "C4", "kind": "handoff_story_count", "field": field, "sentence": text[:120],
                      "reason": f"동인 이야기 {n_drv}개와 합쳐 하루 3개를 넘어요"})
    return warns


def check_weekly_moved_by_leg(ap_live: dict, w_rev: dict):
    """moved_by_leg_missing: 주간 분기 재채점에서 확률을 옮겼는데 어느 다리 때문인지 없으면 경고(발행 차단 안 함)."""
    old = (ap_live or {}).get("current_probabilities") or {}
    new = (w_rev or {}).get("probabilities") or {}
    moved = [k for k, v in new.items() if k in old and int(v) != int(old[k])]
    mbl = (w_rev or {}).get("moved_by_leg") or {}
    if moved and not (isinstance(mbl, dict) and str(mbl.get("leg") or "").strip()):
        return {"check": "C4", "kind": "moved_by_leg_missing", "field": "quarterly_review.moved_by_leg", "sentence": "",
                "reason": f"분기 확률을 옮겼는데({', '.join(moved)}) 어느 다리 때문인지(moved_by_leg)가 없어요"}
    return None


def style_summary(warns):
    by = {}
    for w in warns:
        by[w["kind"]] = by.get(w["kind"], 0) + 1
    names = {"machine": "도구 이름", "reader": "'사용자' 호칭", "ledger_verb": "장부 동사", "status_quote": "상태 이름 인용", "yardstick": "잣대 없는 금액", "delta": "어제 칸",
             "long_para": "긴 문단", "caption": "설명 캡션", "visual_gap": "자료 없는 문단 줄", "claim": "주장 블록 없음", "quarterly_line": "분기 끝 채점 줄",
             "retired_level": "지운 시스템 선", "line_numbers": "선 숫자 과다", "distance_recital": "거리 낭독", "fixed_valence": "지표 호재/악재 고정",
             "lines_today_mismatch": "C5 lines_today 불일치", "grade_recital": "채점 낭독", "level_no_source": "기준선 출처 없음",
             "driver_noise": "동인 군말", "driver_listing": "동인 나열", "pullback_no_falsifier": "눌림 반증 없음", "driver_place": "동인 자리",
             "moved_by_leg_missing": "확률 이동 다리 없음"}
    parts = []
    for k, v in by.items():
        if k == "distance_recital" and v <= 3:
            continue
        parts.append(f"{names.get(k, k)} {v}")
    return " · ".join(parts) or "없음"


def run_checks(facts, narr, terms, market_date, archive=None):
    f1 = check_c1(facts, market_date, narr, archive)
    f2 = check_c2(facts, market_date, narr, terms)
    f3, c3_skipped = check_c3(facts, narr, terms)
    fails = f1 + f2 + f3
    # 같은 문장·같은 이유는 한 번만
    seen, uniq = set(), []
    for x in fails:
        k = (x["check"], x["field"], x["sentence"], x["reason"])
        if k not in seen:
            seen.add(k)
            uniq.append(x)
    return uniq


# ---------------- 보관본 재현 (켜기 전 시험용) ----------------
def _bundle():
    raw = open(BUNDLE_PATH, "r", encoding="utf-8").read()
    m = re.search(r"window\.CR_SAMPLE\s*=\s*(\{.*\})\s*;?\s*$", raw, re.S)
    return json.loads(m.group(1)) if m else {}


def facts_for_archive(day, archive, bundle, facts_now):
    """보관된 날(day)의 검사용 facts를 다시 만들어요.
    - 신호판·변곡점: 보관본에 남은 그대로
    - 하루 늦은 값: FRED 계열 지표는 그날 아침 기준으로 '전날 값'이 들어갔다고 보고 history에서 day 이전 마지막 값
    - 상대수익: 번들 일봉 + SPY(번들에 없으면 SMH ÷ (SMH/SPY 비율)로 역산)"""
    atlas_now = facts_now.get("macro_atlas") or bundle.get("FACTS_STATIC", {}).get("macro_atlas") or {}
    items = []
    for it in atlas_now.get("items") or []:
        hist = [p for p in it.get("history") or [] if p.get("t", "") <= day]
        if not hist:
            continue
        x = {"id": it["id"], "name": it.get("name")}
        if it["id"] in FRED_ITEMS:
            prev = [p for p in hist if p["t"] < day]
            if prev:
                x.update({"value": prev[-1]["v"], "asof": prev[-1]["t"], "is_stale": True})
        else:
            x.update({"value": hist[-1]["v"], "asof": hist[-1]["t"], "is_stale": hist[-1]["t"] < day})
        items.append(x)
    bars = dict(bundle.get("BARS") or {})
    spy_note = "SPY 일봉"
    if not bars.get("SPY"):
        rs = next((it for it in atlas_now.get("items") or [] if it["id"] == "smh_rs"), None)
        smh = {b["time"]: b["close"] for b in bars.get("SMH") or []}
        if rs:
            bars["SPY"] = [{"time": p["t"], "close": smh[p["t"]] * 100 / p["v"]} for p in rs["history"] if p["t"] in smh and p["v"]]
            spy_note = "SPY 역산(SMH ÷ SMH/SPY 비율 · 근사)"
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import collect  # noqa: E402
    rel = collect.compute_rel_perf(bars, day, facts_now.get("sectors") or [], facts_now.get("ticker_sectors") or {})
    rel["spy_note"] = spy_note
    sig_now = archive.get("signals") or []
    return {
        "market_date": day,
        "signals": sig_now,
        "macro": {"inflection": dict(archive.get("macro_inflection") or {})},
        "macro_atlas": {"items": items},
        "rel_perf": rel,
        "sectors": facts_now.get("sectors"),
    }


def archive_dry_run(terms):
    facts_now = load_json(os.path.join(DATA_DIR, "facts.json"), {})
    bundle = _bundle()
    daily_dir = os.path.join(DATA_DIR, "daily")
    days = sorted(f[:-5] for f in os.listdir(daily_dir) if re.match(r"\d{4}-\d{2}-\d{2}\.json$", f))
    print("=== 보관된 데일리 리포트 검사 (켜기 전 시험 · 아무 파일도 안 씀) ===")
    summary = []
    for day in days:
        arc = load_json(os.path.join(daily_dir, f"{day}.json"), {})
        f = facts_for_archive(day, arc, bundle, facts_now)
        fails = run_checks(f, arc.get("narr") or {}, terms, day, archive=None)
        style = run_style(arc.get("narr") or {}, terms)
        by = {c: [x for x in fails if x["check"] == c] for c in ("C1", "C2", "C3")}
        summary.append((day, len(by["C1"]), len(by["C2"]), len(by["C3"]), len(style), style_summary(style)))
        print(f"\n## {day} 마감판 — C1 {len(by['C1'])}건 · C2 {len(by['C2'])}건 · C3 {len(by['C3'])}건 · C4 경고 {len(style)}건 ({f['rel_perf'].get('spy_note')}, SPY {f['rel_perf'].get('spy_r1')}%)")
        for c in ("C1", "C2", "C3"):
            shown = by[c] if c != "C1" else by[c][:2]
            for x in shown:
                print(f"  [{c}] {x['field']}: {x['reason']}" + (f"\n        └ \"{x['sentence'][:160]}\"" if x["sentence"] else ""))
            if c == "C1" and len(by[c]) > 2:
                print(f"  [C1] … 외 {len(by[c]) - 2}건 (같은 종류)")
    print("\n=== 요약 ===")
    for day, a, b, c, w, ws in summary:
        print(f"  {day}: C1 {a} · C2 {b} · C3 {c} → {'불합격' if (a or b or c) else '통과'} · C4 경고 {w} ({ws})")
    print("  ※ 보관본 재현: 신호판은 보관본 그대로, 하루 늦은 값은 FRED 계열 지표의 '전날 값'으로 가정, 선물 스냅샷 검사는 재현 불가라 뺐어요.")


SCORE_STALE_MAX_TRADING_DAYS = 5  # 임시값(사용자 확인 필요): 점수 칸 asof가 기준일보다 5거래일 넘게 오래되면 경고만 출력
ETF_SKIP_FRESHNESS = {
    "IGV", "SMH", "SPY", "QQQ", "IWM", "RSP", "HYG", "IEF",
    "XLK", "XLF", "XLV", "XLE", "XLI", "XLU", "XLP", "XLY", "XLB", "XLRE", "XLC",
}


def _trading_days_between(asof_str, market_date_str, trading_dates=None):
    """asof_str부터 market_date_str까지 경과한 거래일 수를 계산해요."""
    if not asof_str or not market_date_str:
        return None
    a = str(asof_str)[:10]
    m = str(market_date_str)[:10]
    if a >= m:
        return 0
    if trading_dates:
        td = sorted({str(d)[:10] for d in trading_dates if d})
        if td and a >= td[0]:
            return sum(1 for d in td if a < d <= m)
    # 거래일 배열보다 오래된 날짜는 평일(월~금) 수로 계산해요.
    try:
        d0 = dt.date.fromisoformat(a)
        d1 = dt.date.fromisoformat(m)
        cnt = 0
        cur = d0 + dt.timedelta(days=1)
        while cur <= d1:
            if cur.weekday() < 5:
                cnt += 1
            cur += dt.timedelta(days=1)
        return cnt
    except Exception:
        return None


def check_score_freshness(facts, bundle=None, market_date=None, max_trading_days=SCORE_STALE_MAX_TRADING_DAYS):
    """점수 칸 신선도 검사 (경고 전용 · 발행 차단 안 함).
    각 종목의 점수 칸(ev·eps_accel·rs1m·trend) asof가 market_date보다 max_trading_days(임시값 5거래일) 넘게
    오래됐거나 비어 있으면 경고를 돌려줘요."""
    warns = []
    md = str(market_date or (facts or {}).get("market_date") or "")[:10]
    if not md:
        return warns
    bundle = bundle or {}
    fds = (facts or {}).get("fundamentals") or ((bundle.get("FACTS_STATIC") or {}).get("fundamentals") or {})
    if not fds:
        return warns

    trading_dates = list(bundle.get("DATES") or [])
    if not trading_dates:
        spy_bars = (bundle.get("BARS") or {}).get("SPY") or []
        trading_dates = [b.get("time") for b in spy_bars if isinstance(b, dict) and b.get("time")]

    sectors = (facts or {}).get("sectors") or ((bundle.get("FACTS_STATIC") or {}).get("sectors") or [])
    funnel_set = {t for s in sectors for t in (s.get("peers") or [])}

    for sym in sorted(fds.keys()):
        fd = fds.get(sym)
        if not isinstance(fd, dict):
            continue
        if fd.get("is_etf") or sym in ETF_SKIP_FRESHNESS:
            continue
        fa = fd.get("field_asof") if isinstance(fd.get("field_asof"), dict) else {}
        top_asof = fd.get("asof")
        in_funnel = sym in funnel_set
        check_fields = ("ev", "eps_accel", "rs1m", "trend") if fa else ("ev", "eps_accel")
        if fd.get("fundamentals_stale"):
            warns.append({
                "check": "FRESHNESS",
                "ticker": sym,
                "field": "fundamentals",
                "in_funnel": in_funnel,
                "asof": str(top_asof)[:10] if top_asof else None,
                "market_date": md,
                "age_trading_days": _trading_days_between(top_asof, md, trading_dates) if top_asof else None,
                "reason": f"{sym} 실적 자료 미수신으로 직전 값 유지 중 (기준일 {str(top_asof)[:10] if top_asof else '없음'} · asof 미갱신)",
            })
        for fld in check_fields:
            f_asof = fa.get(fld) if fld in fa else top_asof
            if not f_asof:
                warns.append({
                    "check": "FRESHNESS",
                    "ticker": sym,
                    "field": fld,
                    "in_funnel": in_funnel,
                    "asof": None,
                    "market_date": md,
                    "age_trading_days": None,
                    "reason": f"{sym}.{fld} 기준일(asof)이 없어요 (고정·미갱신 의심)",
                })
                continue
            age = _trading_days_between(f_asof, md, trading_dates)
            if age is not None and age > max_trading_days:
                warns.append({
                    "check": "FRESHNESS",
                    "ticker": sym,
                    "field": fld,
                    "in_funnel": in_funnel,
                    "asof": str(f_asof)[:10],
                    "market_date": md,
                    "age_trading_days": age,
                    "reason": f"{sym}.{fld} 기준일({str(f_asof)[:10]})이 {md}보다 {age}거래일 오래됐어요 (임시 기준 {max_trading_days}거래일 초과)",
                })
    return warns


def main():
    ap = argparse.ArgumentParser(description="리포트 Python 검사 3종 (C1 신호판 당일성 · C2 숫자 날짜 · C3 상대수익) + C4 문체 경고 + 점수 신선도 경고 + 주간 사각지대 경고")
    ap.add_argument("--archive-dry-run", action="store_true", help="보관된 데일리 리포트 전부를 검사해 표로만 보여 줌 (파일 변경 없음)")
    ap.add_argument("--facts", default=None, help="검사할 facts.json 경로 직접 지정 (기본: data/facts.json)")
    ap.add_argument("--dry-run", action="store_true", help="data/checks.json을 쓰지 않고 검사 결과만 출력")
    ap.add_argument("--writer-context", default=None, help="독립 판단 검사할 writer_context JSON 경로 (미지정 시 data/writer_context.json 확인)")
    ap.add_argument("--weekly", default=None, help="주간 리포트 JSON 경로 — 사각지대 표(missed_table) 완성도 및 분기 연동을 검사해요")
    ap.add_argument("--weekly-facts", default=None, help="주간 facts_<asof>.json 경로 (장부 초안 행 수 대조용)")
    ap.add_argument("--weekly-review", default=None, help="주간 분기 확률 재채점 JSON 경로 (미지정 시 data/weekly/quarterly_review_<asof>.json)")
    args = ap.parse_args()
    if args.weekly:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import missed as blindspot_mod
        w_doc = load_json(args.weekly, {})
        wf_doc = load_json(args.weekly_facts, {}) if args.weekly_facts else {}
        draft = wf_doc.get("blindspot_weekly") if isinstance(wf_doc, dict) else None
        res = blindspot_mod.check_weekly_missed(w_doc, draft_doc=draft)
        warns = res.get("warnings") or []
        if warns:
            print(f"WEEKLY BLINDSPOT WARNING ({len(warns)}건 · 관찰 기간 경고 전용 · 발행 차단 안 함):")
            for w in warns:
                print(f"  [{w['code']}] {w['message']}")
        else:
            print(f"WEEKLY BLINDSPOT PASS (checked_rows={res.get('checked_rows', 0)} · 경고 0건)")

        # 주간 → 데일리 넘김 형식 검사(경고 전용 · 2026-12-14 지시서 가-1·3-2·3-3·3-4)
        try:
            import handoff as ho_mod
            led_h = load_json(os.path.join(DATA_DIR, "ledger.json"), {})
            lines_h = load_json(os.path.join(DATA_DIR, "lines.json"), {}) or {}
            bnd_h = _bundle() if os.path.exists(BUNDLE_PATH) else {}
            wh = (w_doc or {}).get("weekly_handoff")
            if not isinstance(wh, dict):
                print("WEEKLY HANDOFF WARNING (경고 전용): weekly_handoff 블록이 없어요 → 장부의 진행 중 주간 예측으로 '예측만 있는 넘김'을 자동으로 만들어요")
            else:
                _, h_warns = ho_mod.normalize_handoff(wh, ledger=led_h, line_ids={l.get("id") for l in lines_h.get("lines") or []},
                                                      universe=bnd_h.get("UNIVERSE") or {}, bars_map=bnd_h.get("BARS") or None)
                prev_h = load_json(ho_mod.HANDOFF_PATH, {}) or {}
                for t, tr in (prev_h.get("tracks") or {}).items():
                    if tr.get("group") == "await_decision" and t not in {str(c.get("ticker") or "").upper() for c in wh.get("candidates") or []} \
                            and t not in {str(d.get("ticker") or "").upper() for d in wh.get("dropped") or []}:
                        h_warns.append(f"복귀 대기 {t}: 다시 올리거나 빼고 이유(dropped)를 적어야 해요")
                if h_warns:
                    print(f"WEEKLY HANDOFF WARNING ({len(h_warns)}건 · 그 항목만 빼고 진행 · 발행 차단 안 함):")
                    for w in h_warns:
                        print(f"  [HANDOFF] {w}")
                else:
                    print("WEEKLY HANDOFF PASS (형식·근거·중복·상한 경고 0건)")
        except Exception as e:
            print(f"WEEKLY HANDOFF CHECK SKIPPED: {e}")

        # 주간 독립 판단 입력 검사 (writer_context_<asof>.json 존재 시)
        w_asof = str((w_doc or {}).get("asof") or "")[:10]
        w_ctx_path = args.writer_context or (os.path.join(DATA_DIR, "weekly", f"writer_context_{w_asof}.json") if w_asof else None)
        if w_ctx_path and os.path.exists(w_ctx_path):
            indep_fails = check_writer_independence(w_ctx_path)
            if indep_fails:
                for x in indep_fails:
                    print(f"  [Q_INDEP] {x['field']}: {x['reason']}", file=sys.stderr)
                sys.exit(1)
            print(f"WEEKLY WRITER INDEPENDENCE PASS ({os.path.basename(w_ctx_path)} · 분기 파일 0건)")

        # 주간 분기 연동 하드 검사 (±10%p 제한 · 만기 EVENT 1차 출처 채점 · 합리화 경보 의무)
        ap_live = load_json(os.path.join(DATA_DIR, "quarterly", "active_playbook.json"), None)
        if isinstance(ap_live, dict) and ap_live.get("enabled") is True and ap_live.get("quarter"):
            w_rev_path = args.weekly_review or (os.path.join(DATA_DIR, "weekly", f"quarterly_review_{w_asof}.json") if w_asof else None)
            if w_rev_path and os.path.exists(w_rev_path):
                import quarterly_engine as qe
                q_doc = load_json(os.path.join(DATA_DIR, "quarterly", f"{ap_live['quarter']}.json"), None)
                w_rev = load_json(w_rev_path, {})
                mbl_warn = check_weekly_moved_by_leg(ap_live, w_rev)
                if mbl_warn:
                    print(f"WEEKLY DRIVERS WARNING (경고 전용 · 발행 차단 안 함): [{mbl_warn['kind']}] {mbl_warn['reason']}")
                ledger_doc = load_json(os.path.join(DATA_DIR, "ledger.json"), {})
                ok_w, errs_w, _ = qe.apply_weekly_quarterly_update(
                    q_doc, ap_live, w_rev, w_asof, ledger_claims=ledger_doc.get("claims"), dry_run=True
                )
                if not ok_w:
                    print(f"WEEKLY QUARTERLY FAIL ({len(errs_w)}건):")
                    for e in errs_w:
                        print(f"  [Q_WEEKLY] {e}")
                    sys.exit(1)
                print(f"WEEKLY QUARTERLY PASS ({w_asof} · ±10%p·EVENT·합리화 경보 의무 통과)")
        return
    terms = load_json(TERMS_PATH, {})
    if args.archive_dry_run:
        archive_dry_run(terms)
        return
    facts = load_json(args.facts or os.path.join(DATA_DIR, "facts.json"), {})
    narr_path = os.path.join(DATA_DIR, "narr.json")
    narr = load_json(narr_path, {})
    md = facts.get("market_date")
    fails = run_checks(facts, narr, terms, md)
    ctx_path = args.writer_context or os.path.join(DATA_DIR, "writer_context.json")
    if os.path.exists(ctx_path):
        fails.extend(check_writer_independence(ctx_path))
    style = run_style(narr, terms, facts=facts)
    ap_live = load_json(os.path.join(DATA_DIR, "quarterly", "active_playbook.json"), None)
    if isinstance(ap_live, dict) and ap_live.get("enabled") is True:
        q_line_warn = check_daily_quarterly_line_warning(ap_live, narr, md)
        if q_line_warn:
            style.append(q_line_warn)
    bundle = _bundle() if os.path.exists(BUNDLE_PATH) else {}
    freshness_warns = check_score_freshness(facts, bundle=bundle, market_date=md, max_trading_days=SCORE_STALE_MAX_TRADING_DAYS)
    doc = {
        "market_date": md,
        "narr_sha256": file_sha256(narr_path) if os.path.exists(narr_path) else None,
        "checked_at": dt.datetime.now().isoformat(timespec="seconds"),
        "passed": not fails,
        "failures": fails,
        "style_warnings": style,
        "style_summary": style_summary(style),
        "freshness_max_trading_days": SCORE_STALE_MAX_TRADING_DAYS,
        "freshness_warnings": freshness_warns,
    }
    if not args.dry_run:
        with open(CHECKS_PATH, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=2)
    if freshness_warns:
        uniq_tks = sorted({w["ticker"] for w in freshness_warns})
        print(f"점수 신선도 경고 ({md}, 기준 {SCORE_STALE_MAX_TRADING_DAYS}거래일): {len(freshness_warns)}건 · {len(uniq_tks)}종목 (경고 전용 · 발행 차단 안 함)")
        for w in freshness_warns[:12]:
            print(f"  [FRESHNESS] {w['reason']}")
        if len(freshness_warns) > 12:
            print(f"  … 외 {len(freshness_warns) - 12}건")
    if style:
        print(f"C4 문체 경고 ({md}): {len(style)}건 — {style_summary(style)} (발행에는 영향 없음)")
        for x in style[:12]:
            print(f"  [C4·{x['kind']}] {x['field']}: {x['reason']}" + (f" — \"{x['sentence'][:120]}\"" if x["sentence"] else ""))
        if len(style) > 12:
            print(f"  … 외 {len(style) - 12}건 (data/checks.json의 style_warnings)")
    if fails:
        print(f"CHECKS FAIL ({md}): {len(fails)}건")
        for x in fails:
            print(f"  [{x['check']}] {x['field']}: {x['reason']}" + (f" — \"{x['sentence'][:140]}\"" if x["sentence"] else ""))
        sys.exit(1)
    print(f"CHECKS PASS ({md}): C1·C2·C3 모두 통과 (점수 신선도 경고 {len(freshness_warns)}건)")


FORBIDDEN_QUARTERLY_CTX_KEYS = {
    "active_playbook",
    "playbooks",
    "playbooks_state",
    "initial_probabilities",
    "current_probabilities",
    "lock_sha256",
    "visual_snapshot",
    "quarterly_registry",
    "quarterly_facts",
    "premise_check",
    "premise_check_reason",
    "premise_check_asof",
    "rationalization_alert",
    "activation_trigger",
    "kill_switch",
}


def check_writer_independence(writer_context_path: str) -> list:
    """새 검사(Q_INDEP): 데일리·주간 글쓴이(독립 판단 단계) 입력에 분기 JSON·갈래·확률이 들어가면 실패."""
    ctx = load_json(writer_context_path, None)
    if not isinstance(ctx, dict):
        return []
    fails = []

    def _walk(node, path):
        if isinstance(node, dict):
            for k, v in node.items():
                p = f"{path}.{k}" if path else k
                if k in FORBIDDEN_QUARTERLY_CTX_KEYS:
                    fails.append({
                        "check": "Q_INDEP",
                        "field": p,
                        "sentence": "",
                        "reason": f"독립 판단 입력({os.path.basename(writer_context_path)})에 분기 전용 키 '{k}'가 들어 있어요",
                    })
                _walk(v, p)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                _walk(v, f"{path}[{i}]")

    _walk(ctx, "")
    return fails


def check_daily_quarterly_line_warning(ap_live: dict, narr: dict, market_date: str):
    """분기 연동이 켜졌을 때 데일리 끝 채점 한 줄(지지/반박/중립 + 숫자 1개) 누락·숫자 없음 경고 (발행 차단 안 함)."""
    q_line = None
    if isinstance(narr, dict) and isinstance(narr.get("quarterly_line"), dict):
        q_line = narr.get("quarterly_line")
    elif isinstance(ap_live, dict) and isinstance(ap_live.get("daily_score_line"), dict):
        dl = ap_live["daily_score_line"]
        if not market_date or str(dl.get("asof") or "")[:10] == str(market_date)[:10]:
            q_line = dl
    if not q_line and market_date:
        arc = load_json(os.path.join(DATA_DIR, "daily", f"{str(market_date)[:10]}.json"), None)
        if isinstance(arc, dict) and isinstance(arc.get("quarterly_daily_line"), dict):
            q_line = arc.get("quarterly_daily_line")

    line_txt = str((q_line or {}).get("line") or "").strip()
    if not line_txt:
        return {
            "check": "C4",
            "kind": "quarterly_line",
            "field": "daily_score_line",
            "sentence": "",
            "reason": "분기 연동 중인데 데일리 끝 채점 한 줄('지지/반박/중립 + 근거 숫자 1개')이 아직 없어요 (경고 전용)",
        }
    if not re.search(r"\d", line_txt):
        return {
            "check": "C4",
            "kind": "quarterly_line",
            "field": "daily_score_line",
            "sentence": line_txt,
            "reason": "데일리 끝 채점 한 줄에 근거 숫자 1개가 빠져 있어요 (경고 전용)",
        }
    return None


if __name__ == "__main__":
    main()
