"""
차트 작업대 선 판정기 (기준 구현 v2.2 · 2026-12-14 · Claude · v2.1 가설 자동 철회는 철회선만 · v2.2 횡보 관점)

이 파일 하나가 선 판정의 유일한 기준이다. 화면(engine.js)은 판정하지 않고 이 결과를 읽기만 한다.
화면은 선을 그리는 중에 '지금 가격이 선 위/아래, 거리'만 실시간으로 보여 준다(판정 이름은 쓰지 않음).

[사용자가 정하는 것 — 선마다]
  shape  무엇인가
         line 선(수평선·사선. 지지인지 저항인지는 기계가 가격 위치로 매일 정함)
         box 박스/매물대 · channel 채널 · converge 수렴(삼각형, 또는 사선 두 개를 묶은 것)
         target 목표 · ma 이동평균
  view   내 관점   long 롱 · short 숏 · any 방향 무관(수렴 → 발산) · range 횡보(구간 안에서 오가는 것을 봄 · 채널/박스)
                   · neutral 지표(금리·유가·신용 등)
  exit   철회선    true면 관점 반대쪽으로 확정 이탈 = '관점 끝'
  memo   설명(주봉에서 그은 선 등은 여기에 적는다)
  group_id / group_kind / group_view   사선 두 개를 한 도형으로 묶을 때(두 선에 같은 값)

[기계가 정하는 것 — 매일]
  state      far 거리 있음 · approach 다가옴 · test 시험 후 버팀 · breach 넘어감 N일째 · confirmed 넘어감 확정
             · fakeout 되돌아옴(가짜 이탈) · retest_held 되시험 통과 · target_hit 목표 도달 · old 지난 사건
             · ended 도형 끝 · nodata 시세 없음
  acting_as  지금 이 선이 하는 일: support 받침 / resistance 천장 / range 구간(안에 있음)
  flip       역할 전환: 저항→지지(위로 넘음) / 지지→저항(아래로 깨짐), 확정 여부, 되시험 통과 여부
  touches    받침으로 받아 낸 횟수 / 천장으로 막아 낸 횟수(서로 떨어진 날만 셈)
  volume     넘어간 날 거래량이 평소의 몇 배인지 + 주의 문구(필수 조건 아님, 경고만)
  meaning    관점에 무슨 뜻인지
지표(neutral) 선은 좋다/나쁘다를 정하지 않는다. co_move()가 최근 60거래일 동안 그 지표와 같이/반대로
움직인 종목을 재서 넘기고, 글쓴이가 그날 거시 판단과 함께 뜻을 쓴다.

임시값: CONFIRM_DAYS 2 · NEAR_PCT 1.0 · STALE_DAYS 10 · WINDOW 120 · VOL_LIGHT 1.0 · VOL_HEAVY 1.5 · CO_MOVE_DAYS 60
"""
import datetime as _dt
import math

CONFIRM_DAYS = 2      # 종가 2번이면 확정
NEAR_PCT = 1.0        # 선까지 1% 안이면 '다가옴'
STALE_DAYS = 10       # 확정 뒤 10거래일이 지나면 '지난 사건'
WINDOW = 120          # 사건을 찾는 최근 거래일 수
VOL_LIGHT = 1.0       # 넘어간 날 거래량이 20일 평균보다 적으면 '거래량 없이 넘음' 주의
VOL_HEAVY = 1.5       # 20일 평균의 1.5배 이상이면 '거래량 실린 돌파·이탈'
CO_MOVE_DAYS = 60
RANGE_FLAT_PCT = 3.0  # 채널 가운데선이 20거래일에 3% 안으로 움직이면 '횡보'(임시값)

STATE_KO = {
    "edge_test": "변 시험 후 버팀",
    "far": "거리 있음", "approach": "다가옴", "test": "시험 후 버팀", "breach": "넘어감",
    "confirmed": "넘어감 확정", "fakeout": "되돌아옴(가짜 이탈)", "retest_held": "되시험 통과",
    "target_hit": "목표 도달", "old": "지난 사건", "nodata": "시세 없음", "ended": "도형 끝",
}
MEANING_KO = {
    "confirm": "관점 쪽으로 넘어감",
    "recover": "잃었던 선을 되찾음",
    "warn": "관점 반대쪽으로 넘어감",
    "end": "관점을 접기로 한 선을 넘어감",
    "target_hit": "목표에 닿음",
    "expand_up": "수렴이 끝나고 위로 발산",
    "expand_down": "수렴이 끝나고 아래로 발산",
    "direction_up": "지표가 선 위로 올라섬",
    "direction_down": "지표가 선 아래로 내려옴",
    "shakeout": "반대로 흔들었다가 돌아옴",
    "fail": "넘으려다 실패하고 돌아옴",
    "fake_expand": "발산하는 듯하다가 다시 수렴 안으로",
    "held": "넘어간 선이 이제 반대편에서 받쳐 줌",
    "held_against": "깨진 선이 이제 반대편에서 막고 있음",
    "flip_confirmed": "역할 전환 확인",
    "range_support": "아래 변이 받쳐 줌(구간 안으로 되밀림)",
    "range_resist": "위 변이 막아 줌(구간 안으로 되밀림)",
    "range_near_low": "아래 변에 다가옴",
    "range_near_high": "위 변에 다가옴",
    "range_break_up": "횡보가 끝나고 위로 벗어남",
    "range_break_down": "횡보가 끝나고 아래로 벗어남",
    "none": "",
}
SHAPE_KO = {"line": "선", "box": "박스/매물대", "channel": "채널", "converge": "수렴", "target": "목표", "ma": "이동평균"}
VIEW_KO = {"long": "롱", "short": "숏", "any": "방향 무관", "range": "횡보", "neutral": "지표"}
RATE_TICKERS = {"US02Y", "US10Y", "US30Y", "US03MY"}
LEGACY_SHAPE = {"floor": "line", "ceiling": "line", "pivot": "line", "triangle": "converge"}


# ---------------- 기하 ----------------
def idx_for_date(date_str, dates):
    for i, d in enumerate(dates):
        if d >= date_str:
            return i
    if not dates:
        return 0
    last, target = _dt.date.fromisoformat(dates[-1]), _dt.date.fromisoformat(date_str)
    extra, cur = 0, last
    while cur < target and extra < 2000:
        cur += _dt.timedelta(days=1)
        if cur.weekday() < 5:
            extra += 1
    return len(dates) - 1 + extra


def _interp(a_i, a_p, b_i, b_p, x, use_log=True):
    if a_i == b_i:
        return b_p
    t = (x - a_i) / (b_i - a_i)
    if use_log and a_p > 0 and b_p > 0:
        return a_p * ((b_p / a_p) ** t)
    return a_p + (b_p - a_p) * t


def _ray_value(l, i, dates):
    i1, i2 = idx_for_date(l["p1"]["time"], dates), idx_for_date(l["p2"]["time"], dates)
    if i < min(i1, i2):                       # 그은 첫 점 전에는 선이 없음
        return None
    if l.get("type") == "trend" and l.get("extend") is False and i > max(i1, i2):
        return None
    p1, p2 = float(l["p1"]["price"]), float(l["p2"]["price"])
    return _interp(i1, p1, i2, p2, i, p1 > 0 and p2 > 0)


def norm_shape(line):
    s = line.get("shape")
    if s:
        return LEGACY_SHAPE.get(s, s)
    t = line.get("type")
    return {"zone": "box", "channel": "channel", "channel2": "channel", "triangle": "converge", "fibext": "target",
            "pair": line.get("group_kind") or "converge"}.get(t, "line")


def edges_at(line, i, dates, closes):
    """i번째 봉에서 선의 경계. 한 줄 선이면 {'mid'}, 구간이면 {'upper','lower'}. 없으면 None."""
    t = line.get("type")
    if norm_shape(line) == "ma" and line.get("period"):
        n = int(line["period"])
        return {"mid": sum(closes[i - n + 1:i + 1]) / n} if i + 1 >= n else None
    if t == "hline":
        return {"mid": float(line["price"])}
    if t in ("ray", "trend"):
        v = _ray_value(line, i, dates)
        return None if v is None else {"mid": v}
    if t == "pair":                           # 사선 두 개를 묶은 도형
        a, b = line["members"]
        va, vb = _ray_value(a, i, dates), _ray_value(b, i, dates)
        if va is None or vb is None:
            return None
        if line.get("_sign") is not None and (va - vb) * line["_sign"] <= 0:
            return None                       # 두 선이 만난 뒤(꼭짓점을 지남) = 도형 끝
        return {"upper": max(va, vb), "lower": min(va, vb)}
    if t in ("channel", "channel2"):
        i1, i2 = idx_for_date(line["p1"]["time"], dates), idx_for_date(line["p2"]["time"], dates)
        if i < min(i1, i2):
            return None
        p1, p2 = float(line["p1"]["price"]), float(line["p2"]["price"])
        use_log = (line.get("logScale") is not False) and p1 > 0 and p2 > 0
        tt = 1.0 if i1 == i2 else (i - i1) / (i2 - i1)
        base = p1 * ((p2 / p1) ** tt) if use_log else (p2 if i1 == i2 else p1 + (p2 - p1) * tt)
        off = float(line.get("offset") or 0)
        ratio = float(line["ratio"]) if line.get("ratio") and float(line["ratio"]) > 0 else (max(0.05, (p1 + off) / p1) if use_log else None)
        l1 = base * ratio if use_log else base + off
        if t == "channel2":
            l2 = base * ratio * ratio if use_log else base + off * 2
            lo, _, hi = sorted([base, l1, l2])
        else:
            hi, lo = max(base, l1), min(base, l1)
        return {"upper": hi, "lower": lo}
    if t == "zone":
        i1, i2 = idx_for_date(line["t1"], dates), idx_for_date(line["t2"], dates)
        if i < min(i1, i2) or (line.get("extend") is False and i > max(i1, i2)):
            return None
        top, bot = max(float(line["top"]), float(line["bottom"])), min(float(line["top"]), float(line["bottom"]))
        return {"upper": top, "lower": bot}
    if t == "triangle":
        pts = sorted((idx_for_date(p["time"], dates), float(p["price"])) for p in (line.get("points") or [])[:3]
                     if isinstance(p, dict) and p.get("time") and p.get("price") is not None)
        if len(pts) < 3:
            return None
        (x0, p0), (x1, p1), (x2, p2) = pts
        if i > x2:
            return None
        ul = p0 > 0 and p1 > 0 and p2 > 0
        if i <= x1 and x1 > x0:
            va, vb = _interp(x0, p0, x1, p1, i, ul), _interp(x0, p0, x2, p2, i, ul)
        elif x2 > x1:
            va, vb = _interp(x1, p1, x2, p2, i, ul), _interp(x0, p0, x2, p2, i, ul)
        else:
            va, vb = p1, p2
        return {"upper": max(va, vb), "lower": min(va, vb)}
    if t == "fibext":
        p1, p2, p3 = float(line["p1"]["price"]), float(line["p2"]["price"]), float(line["p3"]["price"])
        lv = float(line.get("target_level") or 1.0)
        tgt = p3 * ((p2 / p1) ** lv) if (p1 > 0 and p2 > 0 and p3 > 0) else p3 + (p2 - p1) * lv
        return {"mid": tgt, "start_idx": idx_for_date(line["p3"]["time"], dates)}
    return None


# ---------------- 묶음(사선 두 개) ----------------
def build_pair(members, dates):
    """같은 묶음의 사선 두 개 → 판정용 도형 하나. 문제가 있으면 (None, 이유)."""
    if len(members) != 2:
        return None, f"묶음 선이 {len(members)}개예요(2개여야 해요). 짝이 지워졌으면 묶음이 풀려요."
    a, b = members
    if a.get("ticker") != b.get("ticker"):
        return None, "두 선의 종목이 달라요"
    if any(m.get("type") not in ("ray", "trend") for m in members):
        return None, "사선(연장선·추세선)만 묶을 수 있어요"
    n = len(dates) - 1
    start = max(min(idx_for_date(m["p1"]["time"], dates), idx_for_date(m["p2"]["time"], dates)) for m in members)
    if start > n:
        return None, "두 선이 아직 함께 시작하지 않았어요"
    va0, vb0 = _ray_value(a, start, dates), _ray_value(b, start, dates)
    va1, vb1 = _ray_value(a, n, dates), _ray_value(b, n, dates)
    if None in (va0, vb0):
        return None, "선 값을 계산할 수 없어요"
    sign = 1 if va0 > vb0 else -1
    w0 = abs(va0 - vb0) / ((va0 + vb0) / 2)
    crossed = va1 is None or vb1 is None or (va1 - vb1) * sign <= 0
    w1 = None if crossed else abs(va1 - vb1) / ((va1 + vb1) / 2)
    if crossed:
        kind = "converge"
    elif w1 < w0 * 0.85:
        kind = "converge"
    elif w1 > w0 * 1.15:
        kind = "broaden"
    else:
        kind = "channel"
    g = {"id": a.get("group_id"), "ticker": a["ticker"], "type": "pair", "members": [a, b], "_sign": sign,
         "group_kind": a.get("group_kind") or kind, "detected_kind": kind,
         "view": a.get("group_view") or "any", "exit": bool(a.get("group_exit")),
         "description": a.get("group_name") or " / ".join(str(m.get("description") or m.get("note") or "") for m in members),
         "member_ids": [a["id"], b["id"]]}
    return g, None


# ---------------- 뜻 ----------------
def meaning_of(line, direction, returned=False):
    """확정 이동의 뜻. direction +1 위로 / -1 아래로. returned = 예전에 있던 쪽으로 돌아옴."""
    ov = line.get("on_up") if direction > 0 else line.get("on_down")
    if ov:
        return ov
    shape, view = norm_shape(line), line.get("view") or "neutral"
    if shape == "target":
        return "target_hit"
    if view == "any":
        return "expand_up" if direction > 0 else "expand_down"
    if view == "range":
        return "range_break_up" if direction > 0 else "range_break_down"
    if view == "neutral":
        return "direction_up" if direction > 0 else "direction_down"
    good = 1 if view == "long" else -1
    if direction == good:
        return "recover" if returned else "confirm"
    return "end" if line.get("exit") else "warn"


# ---------------- 사건 찾기 ----------------
def _runs(sides):
    runs = []
    for i, s in enumerate(sides):
        if runs and runs[-1][0] == s:
            runs[-1][2] = i
        else:
            runs.append([s, i, i])
    return runs


def _vol_ratio(bars, i, n=20):
    vols = [float(b.get("volume") or 0) for b in bars[max(0, i - n):i]]
    v = float(bars[i].get("volume") or 0)
    if len(vols) < 10 or v <= 0 or sum(vols) <= 0:
        return None
    return v / (sum(vols) / len(vols))


def _volume_note(x):
    if x is None:
        return None
    if x < VOL_LIGHT:
        return "light"       # 거래량 없이 넘음 — 가짜일 수 있어요(주의)
    if x >= VOL_HEAVY:
        return "heavy"       # 거래량 실린 돌파·이탈
    return "normal"


VOLUME_KO = {"light": "거래량이 평소보다 적은 채 넘어서 가짜일 수 있어요", "heavy": "평소보다 큰 거래량이 실렸어요", "normal": ""}


def _touches(line, bars, dates, closes, lo_i, n, near_pct):
    """받침으로 받아 낸 횟수 / 천장으로 막아 낸 횟수. 이어진 날은 한 번으로 센다."""
    sup = res = 0
    last_s = last_r = -99
    for i in range(lo_i, n + 1):
        e = edges_at(line, i, dates, closes)
        if e is None:
            continue
        b = bars[i]
        for lvl in ([e["mid"]] if "mid" in e else [e["upper"], e["lower"]]):
            band = lvl * near_pct / 100
            if b["close"] > lvl and b["low"] <= lvl + band:
                if i - last_s > 3:
                    sup += 1
                last_s = i
            elif b["close"] < lvl and b["high"] >= lvl - band:
                if i - last_r > 3:
                    res += 1
                last_r = i
    return {"as_support": sup, "as_resistance": res}


def judge(line, bars, confirm_days=None, near_pct=NEAR_PCT, stale_days=STALE_DAYS):
    cd = int(confirm_days or line.get("confirm_days") or CONFIRM_DAYS)
    shape = norm_shape(line)
    base = {"line_id": line.get("id"), "ticker": line.get("ticker"), "shape": shape, "shape_ko": SHAPE_KO.get(shape, shape),
            "view": line.get("view"), "exit": bool(line.get("exit")), "group_id": line.get("group_id"),
            "member_ids": line.get("member_ids"),
            "memo": str(line.get("description") or line.get("note") or "").strip()}
    if not bars or len(bars) < 3:
        return {**base, "state": "nodata", "state_ko": STATE_KO["nodata"], "event_today": False}
    dates = [b["time"] for b in bars]
    closes = [float(b["close"]) for b in bars]
    n = len(bars) - 1
    e_now = edges_at(line, n, dates, closes)
    if e_now is None:
        return {**base, "state": "ended", "state_ko": STATE_KO["ended"], "event_today": False}

    lo_i = max(0, n - WINDOW)
    pos, lv_series = [], []
    for i in range(lo_i, n + 1):
        e = edges_at(line, i, dates, closes)
        if e is None or ("start_idx" in e and i < e["start_idx"]):
            pos.append(None); lv_series.append(None); continue
        c = closes[i]
        pos.append((1 if c > e["mid"] else -1) if "mid" in e else (1 if c > e["upper"] else (-1 if c < e["lower"] else 0)))
        lv_series.append(e)
    first = next((k for k, p in enumerate(pos) if p is not None), None)
    if first is None:
        return {**base, "state": "nodata", "state_ko": STATE_KO["nodata"], "event_today": False}
    pos = [p if p is not None else 0 for p in pos[first:]]
    off = lo_i + first
    last, c0 = bars[n], closes[n]

    if "mid" in e_now:
        lvl = e_now["mid"]
        dist = (c0 / lvl - 1) * 100
        geo = {"level": round(lvl, 4), "distance_pct": round(dist, 2)}
        touch = last["low"] <= lvl <= last["high"]
    else:
        up, dn = e_now["upper"], e_now["lower"]
        inside_pct = (c0 - dn) / (up - dn) * 100 if up > dn else 50
        d_up, d_dn = (c0 / up - 1) * 100, (c0 / dn - 1) * 100
        dist = d_up if abs(d_up) < abs(d_dn) else d_dn
        geo = {"upper": round(up, 4), "lower": round(dn, 4), "distance_pct": round(dist, 2),
               "position_pct": round(max(-50, min(150, inside_pct)), 1)}
        touch = last["high"] > up or last["low"] < dn

    out = dict(base, **geo)
    side = pos[-1]
    out["side_now"] = {1: "above", -1: "below", 0: "inside"}[side]
    out["acting_as"] = {1: "support", -1: "resistance", 0: "range"}[side]
    out["touches"] = _touches(line, bars, dates, closes, off, n, near_pct)
    if line.get("type") == "pair":
        out["group_kind"] = line.get("group_kind")
        out["detected_kind"] = line.get("detected_kind")

    # 구간 도형(박스·채널·수렴·묶음): 기울기, 구간 안에 머문 일수, 오늘 변 시험
    if "upper" in e_now:
        e_back = edges_at(line, max(off, n - 20), dates, closes)
        if e_back and "upper" in e_back:
            m_now, m_back = (e_now["upper"] + e_now["lower"]) / 2, (e_back["upper"] + e_back["lower"]) / 2
            sl = (m_now / m_back - 1) * 100 if m_back else 0
            out["slope_20d_pct"] = round(sl, 2)
            out["trend_ko"] = "횡보" if abs(sl) < RANGE_FLAT_PCT else ("상승" if sl > 0 else "하락")
        k = 0
        while k < len(pos) and pos[-1 - k] == 0:
            k += 1
        out["inside_days"] = k
        edge = None
        if side == 0:
            band_up, band_dn = e_now["upper"] * (1 - near_pct / 100), e_now["lower"] * (1 + near_pct / 100)
            if last["low"] <= e_now["lower"] and c0 > e_now["lower"]:
                edge = "lower_hold"
            elif last["high"] >= e_now["upper"] and c0 < e_now["upper"]:
                edge = "upper_reject"
            elif c0 <= band_dn:
                edge = "near_lower"
            elif c0 >= band_up:
                edge = "near_upper"
        out["edge"] = edge
        if (line.get("view") == "range" and edge and side == 0 and pos[-2:-1] == [0]
                and shape in ("box", "channel")):
            em = {"lower_hold": "range_support", "upper_reject": "range_resist",
                  "near_lower": "range_near_low", "near_upper": "range_near_high"}[edge]
            was_near = False
            if edge.startswith("near"):
                e_prev = edges_at(line, n - 1, dates, closes)
                if e_prev and "upper" in e_prev:
                    cp = closes[n - 1]
                    was_near = (cp <= e_prev["lower"] * (1 + near_pct / 100)) if edge == "near_lower" else (cp >= e_prev["upper"] * (1 - near_pct / 100))
            return {**out, "state": "edge_test" if edge.endswith(("hold", "reject")) else "approach",
                    "state_ko": "변 시험 후 버팀" if edge.endswith(("hold", "reject")) else "변에 다가옴",
                    "since": 0, "event_today": not was_near, "meaning": em, "meaning_ko": MEANING_KO[em]}

    # 목표선
    if shape == "target":
        good = -1 if line.get("view") == "short" else 1
        for k in range(len(pos)):
            i, e = off + k, lv_series[k + first]
            if e is not None and ((good > 0 and bars[i]["high"] >= e["mid"]) or (good < 0 and bars[i]["low"] <= e["mid"])):
                return {**out, "state": "target_hit", "state_ko": STATE_KO["target_hit"], "since": n - i,
                        "event_today": i == n, "meaning": "target_hit", "meaning_ko": MEANING_KO["target_hit"]}
        st = "approach" if abs(dist) <= near_pct else "far"
        return {**out, "state": st, "state_ko": STATE_KO[st], "since": None, "event_today": False, "meaning": "none", "meaning_ko": ""}

    rl = [(s, a + off, b + off, (b - a + 1) >= cd or k == 0) for k, (s, a, b) in enumerate(_runs(pos))]
    C = rl[-1]
    E = next((r for r in reversed(rl[:-1]) if r[3]), None)
    c_len = C[2] - C[1] + 1
    view = line.get("view") or "neutral"
    good = {"long": 1, "short": -1}.get(view, 0)

    def flip_info(d, confirmed, retested):
        if "mid" not in e_now:
            return None
        return {"from": "resistance" if d > 0 else "support", "to": "support" if d > 0 else "resistance",
                "confirmed": confirmed, "retested": retested}

    if E is not None and E[0] != C[0]:
        d = 1 if C[0] > E[0] else -1
        # 예전에 C 쪽에 자리 잡았던 적이 있으면 '되찾음/다시 잃음'
        idxE = rl.index(E)
        returned = any(r[3] and r[0] == C[0] for r in rl[:idxE])
        if C[0] == 0:          # 구간 밖에 있다가 구간 안으로 돌아옴
            from_side = E[0]
            if view == "any":
                m = "fake_expand"
            elif good == 0:
                m = "direction_down" if from_side > 0 else "direction_up"
            else:
                m = "recover" if from_side == -good else "warn"
        else:
            m = meaning_of(line, d, returned)
        vx = _vol_ratio(bars, C[1])
        vol = {"cross_day": dates[C[1]], "x_avg20": None if vx is None else round(vx, 2), "note": _volume_note(vx)}
        vol["note_ko"] = VOLUME_KO.get(vol["note"] or "", "")
        common = {"direction": d, "meaning": m, "meaning_ko": MEANING_KO.get(m, ""), "volume": vol, "into_range": C[0] == 0}
        if c_len < cd:
            st_ko = (f"구간 안으로 돌아옴 {c_len}일째" if C[0] == 0 else f"넘어감 {c_len}일째")
            return {**out, **common, "state": "breach", "state_ko": st_ko, "since": c_len - 1, "event_today": True,
                    "days": c_len, "confirm_days": cd, "flip": flip_info(d, False, False)}
        confirmed_at = C[1] + cd - 1
        since = n - confirmed_at
        if C[0] != 0:
            retest_day = None
            for i in range(confirmed_at + 1, n + 1):
                e = edges_at(line, i, dates, closes)
                if e is None:
                    continue
                ref = e.get("mid") if "mid" in e else (e["upper"] if d > 0 else e["lower"])
                if (d > 0 and bars[i]["low"] <= ref * (1 + near_pct / 100)) or (d < 0 and bars[i]["high"] >= ref * (1 - near_pct / 100)):
                    retest_day = i
            if retest_day is not None and n - retest_day <= stale_days:
                hm = "flip_confirmed" if good == 0 else ("held" if d == good else "held_against")
                return {**out, **common, "state": "retest_held", "state_ko": STATE_KO["retest_held"], "since": n - retest_day,
                        "event_today": retest_day == n, "cross_meaning": m, "meaning": hm, "meaning_ko": MEANING_KO[hm],
                        "crossed_days_ago": n - C[1], "flip": flip_info(d, True, True)}
        if since > stale_days:
            return {**out, **common, "state": "old", "state_ko": STATE_KO["old"], "since": since, "event_today": False,
                    "flip": flip_info(d, True, False)}
        return {**out, **common, "state": "confirmed",
                "state_ko": ("구간 안으로 돌아옴 확정" if C[0] == 0 else STATE_KO["confirmed"]),
                "since": since, "event_today": since == 0, "flip": flip_info(d, True, False)}

    if E is not None and E[0] == C[0] and len(rl) >= 2:
        exc = rl[-2]
        since = n - C[1]
        if since <= stale_days:
            fd = 1 if exc[0] > C[0] else -1
            if view == "any":
                fm = "fake_expand"
            elif good == 0:
                fm = "none"
            else:
                fm = "fail" if fd == good else "shakeout"
            vx = _vol_ratio(bars, exc[1])
            return {**out, "state": "fakeout", "state_ko": STATE_KO["fakeout"], "since": since, "event_today": since == 0,
                    "direction": fd, "excursion_days": exc[2] - exc[1] + 1, "meaning": fm,
                    "meaning_ko": MEANING_KO.get(fm) or f"넘어갔다가 {exc[2] - exc[1] + 1}일 만에 돌아옴",
                    "volume": {"cross_day": dates[exc[1]], "x_avg20": None if vx is None else round(vx, 2), "note": _volume_note(vx)}}

    if touch:
        return {**out, "state": "test", "state_ko": STATE_KO["test"], "since": 0, "event_today": True, "meaning": "none", "meaning_ko": ""}
    if abs(dist) <= near_pct:
        e_prev = edges_at(line, n - 1, dates, closes)
        was_near = False
        if e_prev is not None:
            ref = e_prev.get("mid") if "mid" in e_prev else (e_prev["upper"] if dist >= 0 else e_prev["lower"])
            was_near = abs(closes[n - 1] / ref - 1) * 100 <= near_pct
        return {**out, "state": "approach", "state_ko": STATE_KO["approach"], "since": None, "event_today": not was_near,
                "meaning": "none", "meaning_ko": ""}
    return {**out, "state": "far", "state_ko": STATE_KO["far"], "since": None, "event_today": False, "meaning": "none", "meaning_ko": ""}


# ---------------- 전체 판정 (묶음 포함) ----------------
def judge_all(lines, bars_map):
    """선 전체 → 판정 목록. 묶음(group_id)은 도형 하나로 따로 판정하고, 묶음 오류는 problems로 돌려준다."""
    verdicts, problems, groups = [], [], {}
    for l in lines:
        if l.get("group_id"):
            groups.setdefault(l["group_id"], []).append(l)
    for l in lines:
        v = judge(l, bars_map.get(l.get("ticker")))
        if l.get("group_id") in groups:
            v["in_group"] = l["group_id"]
        verdicts.append(v)
    for gid, members in groups.items():
        bars = bars_map.get(members[0].get("ticker"))
        if not bars:
            continue
        g, why = build_pair(members, [b["time"] for b in bars])
        if g is None:
            problems.append({"group_id": gid, "member_ids": [m["id"] for m in members], "reason": why})
            for v in verdicts:
                if v.get("in_group") == gid:
                    v.pop("in_group", None)          # 묶음이 깨지면 선은 하나씩 판정
            continue
        gv = judge(g, bars)
        gv["line_id"] = gid
        gv["is_group"] = True
        verdicts.append(gv)
    return verdicts, problems


# ---------------- 지표 선: 같이/반대로 움직인 종목 ----------------
def _changes(ticker, bars):
    out = {}
    for a, c in zip(bars, bars[1:]):
        if ticker in RATE_TICKERS:
            out[c["time"]] = c["close"] - a["close"]
        elif a["close"] > 0 and c["close"] > 0:
            out[c["time"]] = math.log(c["close"] / a["close"])
    return out


INDICATOR_TICKERS = {"US02Y", "US10Y", "US30Y", "US03MY", "WTICOUSD", "BCOUSD", "XAUUSD", "XCUUSD", "HYG/IEF", "HYG", "IEF",
                     "DXY", "VIX", "BTCUSDT"}


def co_move(indicator, bars_map, days=CO_MOVE_DAYS, top=4, min_abs=0.3):
    """최근 days거래일 일간 변화의 상관. 같이 움직인 쪽 / 반대로 움직인 쪽. |r| < min_abs는 버림(약함).
    together·opposite = 종목·업종 ETF·지수, macro_together·macro_opposite = 다른 거시 지표(금리·원자재·신용·공포지수)."""
    x = _changes(indicator, bars_map.get(indicator) or [])
    res = []
    for t, b in bars_map.items():
        if t == indicator or not b:
            continue
        y = _changes(t, b)
        k = sorted(set(x) & set(y))[-days:]
        if len(k) < int(days * 0.7):
            continue
        a, bb = [x[i] for i in k], [y[i] for i in k]
        ma, mb = sum(a) / len(a), sum(bb) / len(bb)
        sa, sb = math.sqrt(sum((v - ma) ** 2 for v in a)), math.sqrt(sum((v - mb) ** 2 for v in bb))
        if sa and sb:
            r = sum((p - ma) * (q - mb) for p, q in zip(a, bb)) / (sa * sb)
            if abs(r) >= min_abs:
                res.append({"ticker": t, "r": round(r, 2)})
    res.sort(key=lambda z: z["r"])
    mk = [z for z in res if z["ticker"] not in INDICATOR_TICKERS]
    mc = [z for z in res if z["ticker"] in INDICATOR_TICKERS]
    return {"indicator": indicator, "days": days,
            "together": [z for z in reversed(mk) if z["r"] > 0][:top], "opposite": [z for z in mk if z["r"] < 0][:top],
            "macro_together": [z for z in reversed(mc) if z["r"] > 0][:top], "macro_opposite": [z for z in mc if z["r"] < 0][:top],
            "note": "최근 움직임의 상관일 뿐 원인이 아니에요. 국면이 바뀌면 달라져요."}


# ---------------- 오늘의 선 ----------------
PRIORITY = {"end": 0, "warn": 1, "fail": 1, "held_against": 1, "expand_down": 1, "expand_up": 2, "confirm": 2, "recover": 2,
            "direction_up": 3, "direction_down": 3, "flip_confirmed": 3, "held": 3, "shakeout": 3, "fake_expand": 3,
            "target_hit": 3, "range_support": 2, "range_resist": 2, "range_break_up": 2, "range_break_down": 1,
            "range_near_low": 3, "range_near_high": 3, "none": 5}
STATE_PRI = {"breach": 0, "confirmed": 0, "fakeout": 1, "retest_held": 2, "target_hit": 2, "edge_test": 2, "test": 3, "approach": 4}


def pick_today(verdicts, limit=5):
    cand = [v for v in verdicts if v.get("event_today") and not v.get("in_group")]
    cand += [v for v in verdicts if v.get("exit") and v.get("state") == "approach" and v not in cand and not v.get("in_group")]
    cand.sort(key=lambda v: (PRIORITY.get(v.get("meaning") or "none", 5), STATE_PRI.get(v.get("state"), 9)))
    return cand[:limit]


def today_groups(verdicts, limit=5):
    """오늘의 선을 종목별로 묶음. 묶음(사선 두 개)에 든 선은 묶음 판정 하나로만 나온다."""
    picked = pick_today(verdicts, limit=limit * 3)
    groups, order = {}, []
    for v in picked:
        t = v.get("ticker")
        if t not in groups:
            groups[t] = []
            order.append(t)
        groups[t].append(v)
    return [{"ticker": t, "line_ids": [v["line_id"] for v in groups[t]], "verdicts": groups[t]} for t in order[:limit]]


def legacy_box_state(v):
    """옛 장부 코드(update_ledger의 가설 상태·box_history, 주간 box_events)용. 글·화면에는 쓰지 않는다.
    2026-12-14 고침: 가설을 통째로 접는 INVALIDATED는 사용자가 '철회선'으로 정한 선(meaning=end)에서만 나온다.
    그 밖에 관점 반대쪽으로 넘어간 선은 '약화'(BREACH_DAY1)까지만 — 가격선 하나로 가설을 죽이지 않는다."""
    st, m = v.get("state"), v.get("meaning")
    weak = ("warn", "expand_down", "held_against", "fail")
    goodm = ("confirm", "recover", "target_hit", "expand_up", "held")
    if st == "edge_test":
        return "IN_BOX"
    if st in ("breach", "confirmed", "old", "retest_held"):
        if m == "end":
            return "INVALIDATED" if st != "breach" else "BREACH_DAY1"
        if m in weak:
            return "BREACH_DAY1"
        return "BREAKOUT_UP" if m in goodm else "IN_BOX"
    if st == "fakeout":
        return "WHIPSAW_RECOVERED"
    if st == "target_hit":
        return "BREAKOUT_UP"
    if st in ("nodata", "ended"):
        return None
    return "IN_BOX"
