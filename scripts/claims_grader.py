"""핵심 주장(claims) 기계 채점기 — 2026-12-12 (2단계 2-5).

예전에는 판정관(AI)이 글을 읽고 '적중/틀림'을 매겨서
  · 기준가·만기가 없는 주장이 처음 유리한 날 적중 처리되고
  · "12/4까지 지킨다"가 12/3에 미리 적중 처리되고
  · 같은 내용(SMH $480 아래)이 여러 번 겹쳤어요.
이제 주장마다 숫자 칸(ticker·level·direction·expires·prob·grade_rule)을 받고, 채점은 이 파일이 종가로만 해요.

채점 규칙(grade_rule)
  hold_until_expiry  지킨다·머문다: 만기 종가까지 한 번도 반대쪽 종가가 없으면 적중. 만기 전에는 '틀림'만 줄 수 있어요.
                     사용자 선(line_id)에 걸린 주장은 휩쏘 규칙(종가 1일 이탈 뒤 다음 거래일 복귀)을 적용하고, 버티면 '휩쏘 방어'(적중으로 셈).
  touch_by_expiry    닿는다·밀린다: 만기 전 어느 날이든 종가가 기준을 넘으면(아래면 밑돌면) 그날 적중. 만기까지 못 닿으면 틀림.
  close_at_expiry    만기 종가 하나로만 판정.
  manual             숫자로 못 재는 옛 주장(이사분). 새 주장에는 쓸 수 없어요.

너무 쉬운 주장(임시값 · 2026-12-12 사용자 승인으로 켬)
  z = |ln(기준일 종가 / 기준가)| ÷ (σ20 × √n),  σ20 = 최근 20거래일 일간 로그수익률 표준편차, n = 만기까지 거래일 수
  이미 안전한 쪽에 있는 '지킨다·머문다' 주장인데 z > EASY_Z 이면 REJECT_EASY=True일 때 받지 않아요.
"""
import datetime as dt
import json
import math
import os
import re

REQUIRED_FIELDS = ("ticker", "level", "direction", "expires", "prob", "grade_rule")
NEW_RULES = ("hold_until_expiry", "touch_by_expiry", "close_at_expiry")
EASY_Z = 2.0          # 임시값 · 2026-12-12 사용자 승인(표 확인 뒤 켬)
REJECT_EASY = True    # 2026-12-12 사용자 승인으로 켬
HIT = "적중"
WHIP = "휩쏘 방어"
WRONG = "틀림·철회"
OPEN = "진행 중"
REPLACED = "대체"
GRADED = (HIT, WHIP, WRONG)

# 2026-12-12 기준 장부에 있던 주장을 숫자 칸으로 옮긴 표 (한 번만 적용, 이미 grade_rule이 있으면 건너뜀)
# 만기·기준가가 없던 주장은 'manual' + 성적 제외로 둬요(예전 AI 채점은 기록으로만 남김).
MIGRATION_20261212 = {
    "CL_20261210_02": dict(ticker="CRWV", level=58.17, direction="below", expires="2026-12-18", grade_rule="hold_until_expiry"),
    "CL_20261210_01": dict(ticker="PANW", level=412.0, direction="above", expires="2026-12-18", grade_rule="hold_until_expiry", line_id="ln_panw_box"),
    "CL_20261209_02": dict(ticker="U", level=50.26, direction="above", expires="2026-12-16", grade_rule="hold_until_expiry"),
    "CL_20261209_01": dict(ticker="SMH", level=480.0, direction="below", expires="2026-12-16", grade_rule="hold_until_expiry", line_id="ln_smh_target"),
    "CL_20261208_02": dict(ticker="CRWD", level=244.24, direction="above", expires="2026-12-15", grade_rule="hold_until_expiry"),
    "CL_20261208_01": dict(ticker="APP", level=403.84, direction="above", expires="2026-12-15", grade_rule="hold_until_expiry"),
    "CL_20261207_02": dict(ticker="ORCL", level=124.45, direction="below", expires="2026-12-14", grade_rule="hold_until_expiry"),
    "CL_20261207_01": dict(ticker="ABNB", level=172.98, direction="above", expires="2026-12-11", grade_rule="hold_until_expiry"),
    "CL_20261204_02": dict(ticker="NQ=F", level=None, direction=None, expires="2026-12-11", grade_rule="manual",
                           manual_reason="두 선물의 상대 강도 주장이라 한 종목 종가로 못 재요"),
    "CL_20261204_01": dict(ticker="SMH", level=480.0, direction="below", expires="2026-12-11", grade_rule="hold_until_expiry", line_id="ln_smh_target"),
    "CL_20261203_02": dict(ticker="SMH", level=469.17, direction="below", expires="2026-12-10", grade_rule="touch_by_expiry"),
    "CL_20261203_01": dict(ticker="PANW", level=404.58, direction="above", expires="2026-12-17", grade_rule="hold_until_expiry"),
    "CL_20261202_04": dict(ticker="PANW", level=390.0, direction="above", expires="2026-12-04", grade_rule="hold_until_expiry", line_id="ln_panw_box"),
    "CL_20261202_01": dict(ticker="SMH", level=480.0, direction="below", expires=None, grade_rule="manual", scored=False,
                           manual_reason="만기가 없고 낸 날 바로 채점돼 성적에서 빼요"),
    "CL_20261202_02": dict(ticker=None, level=None, direction=None, expires=None, grade_rule="manual", scored=False,
                           manual_reason="종목·기준가·만기가 없어 성적에서 빼요"),
    "CL_20261202_03": dict(ticker="PWR", level=None, direction=None, expires=None, grade_rule="manual", scored=False,
                           manual_reason="기준가·만기가 없어 성적에서 빼요"),
}


# ---------------- 시세 ----------------
def load_price_map(bundle_path, facts_doc=None):
    """번들 BARS + facts.bars(주간 보충분)로 {종목: [일봉...]}을 만들어요."""
    out = {}
    if bundle_path and os.path.exists(bundle_path):
        raw = open(bundle_path, "r", encoding="utf-8").read()
        m = re.search(r"window\.CR_SAMPLE\s*=\s*(\{.*\})\s*;?\s*$", raw, re.S)
        if m:
            out.update(json.loads(m.group(1)).get("BARS", {}) or {})
    for sym, bars in ((facts_doc or {}).get("bars") or {}).items():
        if bars and len(bars) >= len(out.get(sym) or []):
            out[sym] = bars
    return out


def _bars(price_map, ticker, upto):
    return [b for b in (price_map.get(ticker) or []) if b.get("time") and b["time"] <= upto and b.get("close") is not None]


def _fmt(v):
    return f"{v:,.2f}"


def _md(d):
    return f"{int(d[5:7])}/{int(d[8:10])}" if d else "-"


def _busdays(a, b):
    """a 다음 날부터 b까지 평일 수 (미국 휴장일은 무시하는 근사치)."""
    if not a or not b or b <= a:
        return 0
    d0, d1 = dt.date.fromisoformat(a), dt.date.fromisoformat(b)
    n, d = 0, d0
    while d < d1:
        d += dt.timedelta(days=1)
        if d.weekday() < 5:
            n += 1
    return n


def easy_z(c, price_map):
    """기준일 종가·σ20·만기까지 거래일로 z를 계산해요. 계산 못 하면 None."""
    if c.get("level") in (None, 0) or not c.get("ticker") or not c.get("made_at") or not c.get("expires"):
        return None
    bars = _bars(price_map, c["ticker"], c["made_at"])
    if len(bars) < 21:
        return None
    closes = [b["close"] for b in bars[-21:]]
    rets = [math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes)) if closes[i - 1] > 0]
    if len(rets) < 2:
        return None
    mu = sum(rets) / len(rets)
    sigma = math.sqrt(sum((r - mu) ** 2 for r in rets) / (len(rets) - 1))
    n = _busdays(c["made_at"], c["expires"])
    if sigma <= 0 or n <= 0:
        return None
    ref = closes[-1]
    lvl = float(c["level"])
    safe = (ref > lvl) if c.get("direction") == "above" else (ref < lvl)
    return {"z": round(abs(math.log(ref / lvl)) / (sigma * math.sqrt(n)), 2), "ref_close": ref, "ref_date": bars[-1]["time"],
            "sigma20_pct": round(sigma * 100, 2), "n_days": n, "safe_side": safe}


# ---------------- 채점 ----------------
def _ok(px, lvl, direction):
    return px >= lvl if direction == "above" else px <= lvl


def grade_claim(c, price_map, market_date, whipsaw_line_ids):
    """구조화된 주장 하나를 종가로 채점해 c를 고쳐요. 바뀐 결과(grade)를 돌려줘요."""
    rule = c.get("grade_rule")
    if rule not in NEW_RULES or c.get("closed_by"):
        return c.get("grade")
    t, lvl, d, made, exp = c["ticker"], float(c["level"]), c["direction"], c.get("made_at"), c["expires"]
    word = "위" if d == "above" else "아래"
    end = min(exp, market_date)
    win = [b for b in _bars(price_map, t, end) if b["time"] > (made or "")]
    expired = market_date >= exp
    if c.get("whipsaw_ok") is not None:
        whip_ok = bool(c["whipsaw_ok"])
    else:
        whip_ok = bool(c.get("line_id")) and c.get("line_id") in whipsaw_line_ids
    grade, gdate, ev, whips = OPEN, None, "", []

    if rule == "hold_until_expiry":
        i = 0
        while i < len(win):
            b = win[i]
            if _ok(b["close"], lvl, d):
                i += 1
                continue
            if whip_ok and b["time"] < exp:
                nxt = win[i + 1] if i + 1 < len(win) else None
                if nxt is None:
                    ev = f"{_md(b['time'])} 종가 {_fmt(b['close'])}가 기준 {_fmt(lvl)} {word}를 1일 이탈 — 다음 거래일 복귀 여부로 휩쏘 판정"
                    break
                if _ok(nxt["close"], lvl, d):
                    whips.append(b["time"])
                    i += 2
                    continue
                grade, gdate = WRONG, nxt["time"]
                ev = f"{_md(b['time'])}·{_md(nxt['time'])} 이틀 연속 종가가 기준 {_fmt(lvl)} {word}를 지키지 못함 → 틀림(만기 전 이탈 확정)"
                break
            grade, gdate = WRONG, b["time"]
            ev = f"{_md(b['time'])} 종가 {_fmt(b['close'])}가 기준 {_fmt(lvl)} {word}를 지키지 못함 → 틀림" + ("(만기일 종가)" if b["time"] >= exp else "(만기 전 이탈)")
            break
        else:
            if expired and win:
                last = win[-1]
                grade, gdate = (WHIP if whips else HIT), last["time"]
                ev = f"만기 {_md(exp)}까지 종가가 기준 {_fmt(lvl)} {word}를 지킴(만기 종가 {_fmt(last['close'])})" + (f" · 휩쏘 {len(whips)}회({', '.join(_md(w) for w in whips)}) 규칙대로 복귀" if whips else "")
        if grade == OPEN and not ev:
            if win:
                last = win[-1]
                ev = f"{_md(last['time'])} 종가 {_fmt(last['close'])} · 기준 {_fmt(lvl)} {word} 유지 중 ({(last['close'] / lvl - 1) * 100:+.2f}%) · 만기 {_md(exp)}"
            else:
                ev = f"아직 채점할 종가가 없어요 · 만기 {_md(exp)}"
    elif rule == "touch_by_expiry":
        hit = next((b for b in win if _ok(b["close"], lvl, d)), None)
        if hit:
            grade, gdate = HIT, hit["time"]
            ev = f"{_md(hit['time'])} 종가 {_fmt(hit['close'])}로 기준 {_fmt(lvl)} {word}에 닿음 → 적중"
        elif expired and win:
            grade, gdate = WRONG, win[-1]["time"]
            ev = f"만기 {_md(exp)}까지 종가가 기준 {_fmt(lvl)} {word}에 닿지 못함(만기 종가 {_fmt(win[-1]['close'])}) → 틀림"
        else:
            last = win[-1] if win else None
            ev = (f"{_md(last['time'])} 종가 {_fmt(last['close'])} · 기준 {_fmt(lvl)}까지 {(lvl / last['close'] - 1) * 100:+.2f}% 남음 · 만기 {_md(exp)}" if last else f"아직 채점할 종가가 없어요 · 만기 {_md(exp)}")
    elif rule == "close_at_expiry":
        if expired and win:
            last = win[-1]
            ok = _ok(last["close"], lvl, d)
            grade, gdate = (HIT if ok else WRONG), last["time"]
            ev = f"만기 {_md(exp)} 종가 {_fmt(last['close'])} · 기준 {_fmt(lvl)} {word} → {'적중' if ok else '틀림'}"
        else:
            last = win[-1] if win else None
            ev = (f"{_md(last['time'])} 종가 {_fmt(last['close'])} · 기준 {_fmt(lvl)} · 만기 {_md(exp)} 종가로만 판정" if last else f"만기 {_md(exp)} 종가로만 판정")

    c["grade"], c["grade_date"], c["evidence"] = grade, gdate, ev
    c["whipsaw_days"] = whips
    c["graded_by"] = "python"
    return grade


def migrate_existing(claims):
    """이사 표(MIGRATION_20261212)로 옛 주장에 숫자 칸을 붙여요. 이미 grade_rule이 있으면 건너뜀."""
    n = 0
    for c in claims:
        if c.get("grade_rule"):
            continue
        spec = MIGRATION_20261212.get(c.get("id"))
        if not spec:
            c["grade_rule"] = "manual"
            c["scored"] = False
            c["manual_reason"] = "숫자 칸이 없는 옛 주장이라 성적에서 빼요"
            n += 1
            continue
        c.update({k: v for k, v in spec.items()})
        c.setdefault("prob", None)
        if spec["grade_rule"] in NEW_RULES:
            c["ai_grade_before"] = c.get("grade")  # 예전 AI 채점은 기록으로만
        else:
            c["ai_grade"] = c.get("grade")
        n += 1
    return n


def validate_new(c, price_map, market_date, existing_ids):
    """새 주장 검사 — 문제가 있으면 이유 문자열, 없으면 None."""
    miss = [k for k in REQUIRED_FIELDS if c.get(k) in (None, "", [])]
    if miss:
        return f"필수 칸 없음: {', '.join(miss)}"
    if c["grade_rule"] not in NEW_RULES:
        return f"grade_rule은 {'/'.join(NEW_RULES)} 중 하나여야 해요(받은 값: {c['grade_rule']})"
    if c["direction"] not in ("above", "below"):
        return f"direction은 above/below여야 해요(받은 값: {c['direction']})"
    try:
        lvl = float(c["level"])
        prob = float(c["prob"])
        dt.date.fromisoformat(c["expires"])
    except Exception:
        return "level·prob 숫자 또는 expires 날짜(YYYY-MM-DD) 형식이 틀렸어요"
    if lvl <= 0:
        return "level은 0보다 커야 해요"
    if not (50 <= prob <= 95):
        return f"prob는 50~95여야 해요(받은 값: {c['prob']})"
    if c["expires"] <= (c.get("made_at") or market_date):
        return "만기가 낸 날보다 뒤여야 해요"
    if not price_map.get(c["ticker"]):
        return f"{c['ticker']} 시세가 없어 채점할 수 없어요"
    if c.get("id") in existing_ids:
        return "이미 있는 id예요"
    return None


def ingest_and_grade(claims, incoming, price_map, market_date, lines_doc, made_default=None):
    """판정관이 낸 daily_claim_grading을 받아 장부(claims)를 고치고 전부 종가로 다시 채점해요.
    claims 리스트를 제자리에서 바꾸고 {accepted, rejected, closed_dupes, easy_table, migrated}를 돌려줘요."""
    report = {"accepted": [], "rejected": [], "closed_dupes": [], "easy_table": [], "migrated": 0}
    report["migrated"] = migrate_existing(claims)
    whipsaw_ids = {l.get("id") for l in (lines_doc or {}).get("lines", [])
                   if l.get("id") and (l.get("whipsaw_rule") or l.get("type") in ("zone", "channel", "channel2", "triangle"))}
    by_id = {c.get("id"): c for c in claims}

    for raw in (incoming or []):
        cid = raw.get("id")
        if not cid:
            continue
        cur = by_id.get(cid)
        if cur is not None:
            # 이미 있는 주장: 숫자로 재는 주장이면 AI 판정은 메모로만, manual 주장만 AI 판정을 받아요
            if cur.get("grade_rule") in NEW_RULES:
                if raw.get("evidence"):
                    cur["judge_note"] = raw["evidence"]
            elif cur.get("grade_rule") == "manual" and cur.get("scored", True):
                for k in ("grade", "grade_date", "evidence"):
                    if raw.get(k) is not None:
                        cur[k] = raw[k]
            continue
        c = {k: raw.get(k) for k in ("id", "thesis_id", "made_at", "claim", "ticker", "level", "level_source", "direction", "expires", "prob", "grade_rule", "line_id")}
        c["made_at"] = c.get("made_at") or made_default or market_date
        why = validate_new(c, price_map, market_date, set(by_id))
        z = easy_z(c, price_map) if why is None else None
        if why is None and z and REJECT_EASY and c["grade_rule"] in ("hold_until_expiry", "close_at_expiry") and z["safe_side"] and z["z"] > EASY_Z:
            why = f"너무 쉬운 주장(z={z['z']} > {EASY_Z}: 이미 기준에서 σ×√n의 {z['z']}배 떨어진 안전한 쪽)"
        if why:
            report["rejected"].append({"id": cid, "claim": raw.get("claim"), "reason": why, "asof": market_date})
            continue
        c["level"], c["prob"] = float(c["level"]), int(round(float(c["prob"])))
        c["whipsaw_ok"] = bool(c.get("line_id")) and c.get("line_id") in whipsaw_ids
        c.update({"grade": OPEN, "grade_date": None, "evidence": "", "scored": True})
        if z:
            c["easy_z"] = z["z"]
        # 같은 종목·같은 만기 주장은 하나만 (r34 close_dupes): 반대 방향이면 옛 것 '틀림(조기 오답)', 같은 방향이면 '대체'
        for old in claims:
            if old.get("ticker") == c["ticker"] and old.get("expires") == c["expires"] and old.get("grade") == OPEN and old.get("grade_rule") in NEW_RULES:
                if old.get("direction") == c["direction"]:
                    old.update({"grade": REPLACED, "grade_date": market_date, "scored": False, "closed_by": cid,
                                "evidence": f"같은 종목·같은 만기 새 주장 {cid}로 대체(성적에서 뺌)"})
                else:
                    old.update({"grade": WRONG, "grade_date": market_date, "closed_by": cid,
                                "evidence": f"같은 종목·같은 만기에 반대 방향 새 주장 {cid}가 나와 조기 오답 처리"})
                report["closed_dupes"].append({"closed": old["id"], "by": cid, "as": old["grade"]})
        claims.insert(0, c)
        by_id[cid] = c
        report["accepted"].append(cid)

    for c in claims:
        # 숫자로 못 재는 옛 주장(manual)이 만기를 넘겼는데 판정관 채점이 없으면 성적에서 빼고 닫아요 (2026-12-12)
        if (c.get("grade_rule") == "manual" and c.get("scored", True) and c.get("grade") == OPEN
                and c.get("expires") and c["expires"] <= market_date):
            why = "만기가 지났지만 종가로 채점할 수 없는 옛 주장이라 성적에서 빼요"
            if c.get("evidence"):
                c["judge_note"] = c["evidence"]
            c.update({"grade": "채점 불가", "grade_date": market_date, "scored": False, "manual_reason": why, "evidence": why})
        grade_claim(c, price_map, market_date, whipsaw_ids)
        if c.get("grade_rule") in NEW_RULES:
            z = easy_z(c, price_map)
            if z:
                c["easy_z"] = z["z"]
                report["easy_table"].append({
                    "id": c["id"], "ticker": c["ticker"], "rule": c["grade_rule"], "direction": c["direction"],
                    "level": c["level"], "ref_date": z["ref_date"], "ref_close": z["ref_close"], "sigma20_pct": z["sigma20_pct"],
                    "n_days": z["n_days"], "z": z["z"], "safe_side": z["safe_side"],
                    "would_reject": bool(c["grade_rule"] in ("hold_until_expiry", "close_at_expiry") and z["safe_side"] and z["z"] > EASY_Z),
                    "grade": c["grade"],
                })
    return report


def compute_scorecard(claims):
    """성적은 이 함수 하나로만 계산해요. 화면·글쓴이는 ledger.scorecard만 읽어요."""
    scored = [c for c in (claims or []) if c.get("scored", True) and c.get("grade") != REPLACED]
    graded = [c for c in scored if c.get("grade") in GRADED]
    hit = sum(1 for c in graded if c["grade"] == HIT)
    whip = sum(1 for c in graded if c["grade"] == WHIP)
    wrong = sum(1 for c in graded if c["grade"] == WRONG)
    in_prog = sum(1 for c in scored if c.get("grade") == OPEN)
    excluded = len(claims or []) - len(scored)
    n = len(graded)
    rate = round((hit + whip) / n * 100.0, 1) if n else None
    strict = round(hit / n * 100.0, 1) if n else None
    with_p = [c for c in graded if isinstance(c.get("prob"), (int, float))]
    brier = round(sum((c["prob"] / 100.0 - (1.0 if c["grade"] in (HIT, WHIP) else 0.0)) ** 2 for c in with_p) / len(with_p), 3) if with_p else None
    small = n < 20
    total_cnt = len(claims or [])
    if total_cnt == 0:
        label = "12/15부터 새로 세요"
    elif n == 0:
        label = f"12/15부터 낸 예측 {total_cnt}건 · 첫 채점은 만기 뒤"
    else:
        label = f"적중률 {rate:.0f}% ({n}건 중 {hit + whip}건" + (f" · 휩쏘 포함 {whip}건" if whip else "") + ")"
        if brier is not None:
            label += f" · Brier {brier:.2f}(확률 있는 {len(with_p)}건)"
        if small:
            label += " · 표본 부족 · 참고용"
    return {
        "total": len(claims or []),
        "graded": n,
        "hit": hit,
        "whipsaw_defended": whip,
        "wrong_invalidated": wrong,
        "in_progress": in_prog,
        "excluded": excluded,
        "hit_rate_pct": rate,
        "strict_hit_rate_pct": strict,
        "brier": brier,
        "brier_n": len(with_p),
        "small_sample": small,
        "label": label,
        "rule": "적중률 = (적중 + 휩쏘 방어) ÷ 채점 완료 · 휩쏘 방어는 따로 표시 · Brier = 평균((확률 − 결과)²) · 만기·기준가 없는 주장과 '대체'는 제외",
        "graded_by": "python",
    }


# ---------------- 옛 예측 장부(facts.predictions) 정리 ----------------
LEGACY_WAIT = "진행 중(보관 · 만기에 한 번 채점)"
PENDING_LEGACY = ("진행중", "진행 중", LEGACY_WAIT)


def _sma(closes, n=200):
    return sum(closes[-n:]) / n if len(closes) >= n else None


def grade_legacy_predictions(preds, price_map, macro_atlas, market_date):
    """이사 전 확률 붙은 예측을 가격으로 한 번 채점해 보관용 목록으로 돌려줘요."""
    hy = {}
    for it in (macro_atlas or {}).get("items", []):
        if it.get("id") == "hy_oas":
            hy = {p["t"]: float(p["v"]) for p in it.get("history") or []}
    out = []
    for p in preds or []:
        q = dict(p)
        res = p.get("result")
        exp = p.get("expires")
        pending = res in PENDING_LEGACY
        if pending and p.get("auto_grade") and exp and exp <= market_date and p.get("dir") in ("above", "below"):
            t = p.get("ticker")
            if t == "BAMLH0A0HYM2" and hy:
                ds = [d for d in sorted(hy) if d <= exp]
                if ds and p.get("level") is not None:
                    v = hy[ds[-1]]
                    ok = v > p["level"] if p["dir"] == "above" else v < p["level"]
                    q["result"], q["memo"] = ("적중" if ok else "오답"), f"{t} {ds[-1]} 값 {v:.2f} · 기준 {p['level']:.2f} (2026-12-12 기계 채점)"
            else:
                bars = _bars(price_map, t, exp)
                if bars and bars[-1]["time"] <= exp:
                    last = bars[-1]
                    lvl = p.get("level")
                    basis = "기준"
                    if lvl is None and "200일선" in (p.get("claim") or ""):
                        lvl = _sma([b["close"] for b in bars], 200)
                        basis = "200일선"
                    if lvl is not None:
                        ok = last["close"] > lvl if p["dir"] == "above" else last["close"] < lvl
                        q["result"] = "적중" if ok else "오답"
                        q["memo"] = f"{t} {last['time']} 종가 {last['close']:.2f} · {basis} {lvl:.2f} (2026-12-12 기계 채점)"
            if q.get("result") in PENDING_LEGACY:
                q["result"], q["memo"] = "채점 불가", "시세·기준가가 없어 기계 채점을 못 했어요 (2026-12-12)"
        elif pending and exp and exp <= market_date:
            q["result"], q["memo"] = "채점 불가", ((p.get("memo") or "") + " 수동 예측이라 기계 채점 대상이 아니에요 (2026-12-12)").strip()
        elif pending:
            q["result"] = LEGACY_WAIT
        out.append(q)
    return out
