"""
차트 작업대 시세 갱신 — 장이 끝난 뒤 일봉을 새로 받아 app/bench/data 를 최신으로 만들어요.

  python scripts/bench_update.py                         # 저장소 안의 자료를 그 자리에서 고침
  python scripts/bench_update.py --live <지금 떠 있는 자료 주소>   # 배포할 때: 어제 올린 자료에 이어 붙임

- 어디서: 시세는 Yahoo 차트 자료, 2년물 금리는 미국 재무부 표, 신용 신호는 FRED 공개 표예요. 모두 열쇠가 필요 없어요.
- 언제: 평일 미국장이 끝난 뒤 하루 두 번, 그리고 저장소에 올릴 때마다(.github/workflows/deploy-pages.yml)
- 어떻게: 가진 자료 끝에 그 뒤 봉만 이어 붙여요. 겹치는 날로 값을 견주고, 주식 분할이 있었으면 옛 가격도 같이 맞춰요.
- 지우기: 새 봉이 들어온 만큼 가장 오래된 봉을 지워서 봉 수(BARS)와 용량이 늘지 않아요.
- 못 받으면: 그 종목은 가진 값을 그대로 둬요. 절반 넘게 실패하면 아무것도 고치지 않고 지금 떠 있는 자료를 그대로 써요.
- 장중에 돌리면 아직 끝나지 않은 오늘 봉은 버려요.
- 개인정보는 읽지도 쓰지도 않아요. 숫자는 여기서만 계산하고, 화면은 보여 주기만 해요.

자료 모양 (app/bench/data)
  stocks.json  종목 목록 {t 티커, n 이름, e 영어 이름, g 업종, s 부문, f 시세 파일 번호, m 소수 자릿수, y Yahoo 이름, x 살 수 없는 지표, c 거래일이 다른 종목, l 주도주 후보}
  days.json    뉴욕 거래일 {d 날짜, p S&P 500 종가, g 장(0 하락 1 횡보 2 상승), x 위험 신호 셋(장·반도체·신용), r 새로 살 수 있는 한도 %}
  pNN.json     일봉 {t, s 첫 거래일 번호 또는 d 날짜(앞날과의 차이), u 거래량 단위(만 주), q 시가·고가·저가·종가(앞 값과의 차이)와 거래량}
  quotes.json  {티커: [마지막 종가, 그 전 종가, 하루 폭]}   lead.json  마지막 날의 주도주   track.json  시나리오 종목(app/bench/story.json을 종가와 맞춰 본 것)   meta.json  기준일, 만든 때, 신용 신호 자료의 마지막 날(credit)
"""
import argparse
import bisect
import csv
import datetime as dt
import io
import json
import os
import shutil
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "app", "bench", "data")
FMT = 1
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36", "Accept": "application/json,text/csv,*/*"}
DAY0 = dt.date(1970, 1, 1)
OVER = 16            # 이만큼 앞에서부터 다시 받아 겹치는 날을 견줘요(달력 날수)
BARS = 1251          # 종목마다 남기는 봉 수(4년 치와, 이동평균을 셀 1년 치)
CAP = (100, 100, 50, 0)      # 켜진 위험 신호 수 → 새로 살 수 있는 한도. 하락장이면 25를 넘지 않아요

iso = lambda n: (DAY0 + dt.timedelta(int(n))).isoformat()
num = lambda s: (dt.date.fromisoformat(s) - DAY0).days


def say(*a):
    print(*a, flush=True)


# ---------- 받아 오기
def get(url, timeout=25, who=""):
    with urllib.request.urlopen(urllib.request.Request(url, headers={**UA, "User-Agent": who} if who else UA), timeout=timeout) as r:
        return r.read().decode("utf-8")


def chart(y, start, until=None):
    """Yahoo 일봉. {날짜: [시, 고, 저, 종, 거래량, 배당 반영 종가]}와 못 받은 까닭"""
    p2 = int(until or time.time())
    err = ""
    for k in range(6):
        u = f"https://query{k % 2 + 1}.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(y)}?period1={num(start) * 86400}&period2={p2}&interval=1d&events=split"
        try:
            return parse(json.loads(get(u))), ""
        except urllib.error.HTTPError as e:
            err = f"http {e.code}"
            if e.code in (400, 404, 422):
                break
            time.sleep(2 * (k + 1))
        except Exception as e:  # 끊김, 빈 답
            err = str(e)[:80]
            time.sleep(1 + k)
    return None, err


def parse(j):
    r = j["chart"]["result"][0]
    q, T = r["indicators"]["quote"][0], r.get("timestamp") or []
    adj = ((r["indicators"].get("adjclose") or [{}])[0] or {}).get("adjclose") or q.get("close") or []
    out = {}
    for i, s in enumerate(T):
        o, h, l, c = (q[k][i] for k in ("open", "high", "low", "close"))
        if not o or not c or h == 0 or l == 0:       # 선물은 아침에 시가·고가·저가가 0인 임시 줄이 와요. 봉으로 쓰면 0까지 내려가는 봉이 생겨요
            continue
        # 환율은 런던 자정 기준이라 여름에는 전날 23시로 찍혀요. 한 시간을 더해도 다른 종목의 날짜는 바뀌지 않아요
        out[iso((s + 3600) // 86400)] = [o, max(x for x in (o, h, l, c) if x is not None), min(x for x in (o, h, l, c) if x is not None), c, (q.get("volume") or [0] * len(T))[i] or 0, adj[i] if i < len(adj) and adj[i] else c]
    return out


def curl(url, timeout=15):
    return subprocess.run(["curl", "-fsSL", "--max-time", str(timeout), url], capture_output=True, text=True, timeout=timeout + 5, check=True).stdout


def fred(sid, start):
    """FRED 공개 표. 부르는 이름(User-Agent)에 따라 답을 안 주는 때가 있어 몇 가지로 불러 봐요"""
    u, err = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}&cosd={start}", ""
    for name, way in (("기본", lambda: get(u, 12, "CurveReport/3.0")), ("curl", lambda: curl(u)), ("파이썬", lambda: get(u, 12, "Python-urllib/3")), ("브라우저", lambda: get(u, 12))):
        try:
            L = way().strip().splitlines()
            if not L or "," not in L[0] or L[0].lstrip().startswith("<"):
                raise RuntimeError("표가 아니에요")
            v = [(a, float(b)) for a, b in (x.split(",")[:2] for x in L[1:] if "," in x) if b.strip() not in ("", ".")]
            if v:
                return v, name
        except Exception as e:
            err = str(e)[:80]
    return None, err


def two_year(start):
    """2년물 금리: 재무부 표(그날 값이 그날 올라와요). 안 되면 FRED"""
    out, now = {}, dt.date.today().year
    try:
        for y in range(int(start[:4]), now + 1):
            u = f"https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{y}/all?type=daily_treasury_yield_curve&field_tdr_date_value={y}&page&_format=csv"
            R = list(csv.reader(io.StringIO(get(u, 25))))
            k = [h.strip().lower() for h in R[0]].index("2 yr")
            for r in R[1:]:
                m, d, yy = r[0].split("/")
                if r[k].strip():
                    out[f"{yy}-{m}-{d}"] = float(r[k])
    except Exception as e:
        say("재무부 표를 읽지 못했어요:", str(e)[:80])
    if out:
        return [(d, out[d]) for d in sorted(out) if d >= start], "재무부"
    return fred("DGS2", start)


def closed(d, now=None):
    """그날 뉴욕 정규장이 끝났나"""
    n = now or dt.datetime.now(dt.timezone.utc)
    ny = n.astimezone(ZoneInfo("America/New_York"))
    return d < ny.date().isoformat() or (d == ny.date().isoformat() and (ny.hour, ny.minute) >= (16, 15))


# ---------- 시세 줄 풀기와 묶기. 값은 모두 정수(가격은 10^m배, 거래량은 u만 주 단위)
def unpack(r, days):
    q, d, p, i = r["q"], [], 0, 0
    n = len(q) // 5
    if "d" in r:
        a = 0
        for x in r["d"]:
            a += x
            d.append(iso(a))
    else:
        d = days[r["s"]:r["s"] + n]
    rows = {}
    for k in range(n):
        b = []
        for _ in range(4):
            p += q[i]
            b.append(p)
            i += 1
        b.append(q[i])
        i += 1
        rows[d[k]] = b
    return rows


def pack(t, rows, u, days, own):
    """rows: {날짜: [시, 고, 저, 종, 거래량]}. own이면 자기 거래일을 함께 적고, 아니면 뉴욕 거래일의 빈 날을 앞 종가로 메워요"""
    ds = sorted(rows)
    q, p = [], 0
    if own:
        dd, a = [], 0
        for d in ds:
            dd.append(num(d) - a)
            a = num(d)
    else:
        s, e = bisect.bisect_left(days, ds[0]), bisect.bisect_right(days, ds[-1])
        ds = days[s:e]
    last = None
    for d in ds:
        b = rows.get(d) or [last] * 4 + [0]
        for x in b[:4]:
            q.append(x - p)
            p = x
        q.append(b[4])
        last = b[3]
    return dict(t=t, d=dd, u=u, q=q) if own else dict(t=t, s=s, u=u, q=q)


def ints(b, m, u):
    """받은 봉을 정수로"""
    k = 10 ** m
    o, h, l, c = (int(round(x * k)) for x in b[:4])
    return [o, max(o, h, l, c), min(o, h, l, c), c, int(round(b[4] / 1e4 / u))]


def ratio(a, b):
    k = 10000
    return [int(round(x * k)) for x in (a[0] / b[0], a[1] / b[2], a[2] / b[1], a[3] / b[3])] + [0]


def merge(rows, new, m, u):
    """가진 봉 rows에 새로 받은 봉을 잇는다. 분할이 있었으면 (배율)을 돌려준다"""
    both = [d for d in rows if d in new]
    k = 10 ** m
    f = 1.0
    if both:
        R = sorted(new[d][3] * k / rows[d][3] for d in both if rows[d][3])
        mid = R[len(R) // 2] if R else 1.0
        near = [x for x in R if abs(x / mid - 1) < .004]
        if abs(mid - 1) > .004 and len(near) >= max(2, .7 * len(R)):
            f = mid
            for d, b in rows.items():
                rows[d] = [int(round(x * f)) for x in b[:4]] + [int(round(b[4] / f))]
    for d, b in new.items():
        rows[d] = ints(b, m, u)
    return f


# ---------- 장과 위험 신호. 매일 리포트와 같은 기준이에요
def ma(P, i, w):
    return sum(P[i - w + 1:i + 1]) / w if i - w + 1 >= 0 else None


def regime(P, i):
    m, m2 = ma(P, i, 200), ma(P, i - 20, 200) if i >= 219 else None
    if not (m and m2):
        return 1
    return 0 if P[i] < m and m < m2 else 2 if P[i] > m and P[i] / P[i - 126] - 1 > .05 else 1


def known(series, d, lag):
    """그날 실제로 알 수 있던 마지막 값(lag일 뒤 공개)"""
    k = bisect.bisect_right([num(a) + lag for a, _ in series], num(d)) - 1
    return series[k][1] if k >= 0 else None


def signals(days, i, spy, smh, baa, nfci, prev):
    """[반도체, 신용]. 자료가 없으면 전날 값을 이어 써요"""
    d, d0 = days[i], days[i - 63]
    out = list(prev)
    if all(x and a in x for x in (spy, smh) for a in (d, d0)):
        out[0] = int((smh[d][5] / spy[d][5]) / (smh[d0][5] / spy[d0][5]) - 1 <= -.08)
    if baa and nfci:
        b, b0, n, n0 = known(baa, d, 1), known(baa, d0, 1), known(nfci, d, 5), known(nfci, d0, 5)
        out[1] = int((b is not None and b0 is not None and round(b - b0, 4) >= .25) or (n is not None and n0 is not None and round(n - n0, 4) >= .1))
    return out


def crossed(b, days):
    """최근 사흘 안에 한 달 고점을 종가로 새로 넘었고 지금도 그 위에 있나"""
    top = lambda e: max((b[a][1] for a in days[e - 20:e] if a in b), default=0)
    n = len(days)
    for e in range(n - 1, n - 4, -1):
        d, y = days[e], days[e - 1]
        if d in b and y in b and b[d][3] > top(e) and b[y][3] <= top(e - 1):
            return b[days[-1]][3] > top(e)
    return False


def leaders(S, B, R, days):
    """마지막 날의 주도주: 반년 상승률 위 20% 가운데 1년 고점에서 8% 안에 있는 종목. 수로 자르지 않고 모두 적어요.
    [티커, 반년 상승률 %, 1년 고점까지 %, 종가, 하루 등락 %, 20일 평균 거래대금(백만 달러), 특이점]
    특이점은 '고점 돌파'(crossed), 또는 일주일 등락이 같은 업종 평균과 10%p 넘게 벌어진 '급등'과 '급락'"""
    d, d1, d0, y = days[-1], days[-2], days[-127], days[-252:]
    C = [s for s in S if s.get("l") and all(a in B[s["t"]] for a in (d, d1, d0, days[-6]))]
    r = sorted((B[s["t"]][d][3] / B[s["t"]][d0][3] - 1, s["t"]) for s in C)
    top = r[int(-(-(len(r) - 1) * .8 // 1)):]
    week = {s["t"]: B[s["t"]][d][3] / B[s["t"]][days[-6]][3] - 1 for s in C}
    ind, sec, of = {}, {}, {s["t"]: s for s in S}
    for s in C:
        ind.setdefault(s["g"], []).append(s["t"])
        sec.setdefault(s["s"], []).append(s["t"])
    out = []
    for v, t in reversed(top):
        b = B[t]
        far = b[d][3] / max(b[a][1] for a in y if a in b) - 1
        if far < -.08:
            continue
        home = ind[of[t]["g"]] if len(ind[of[t]["g"]]) >= 3 else sec[of[t]["s"]]      # 업종에 세 종목이 안 되면 부문과 견줘요
        q = [week[x] for x in home if x != t]
        gap = week[t] - sum(q) / len(q) if q else 0
        val = sum(b[a][3] / 100 * b[a][4] * R[t]["u"] for a in days[-20:] if a in b) / 20 / 100
        out.append([t, round(100 * v), round(100 * far, 1), b[d][3] / 100, round(100 * (b[d][3] / b[d1][3] - 1), 1), round(val), "고점 돌파" if crossed(b, days) else "급등" if gap >= .1 else "급락" if gap <= -.1 else ""])
    return out


def atr(b, m):
    """하루 폭: 최근 20일 동안 하루에 움직인 폭의 평균(가격)"""
    z = sorted(b)[-21:]
    w = [max(b[a][1] - b[a][2], abs(b[a][1] - b[y][3]), abs(b[a][2] - b[y][3])) for y, a in zip(z, z[1:])]
    return float(f"{sum(w) / len(w) / 10 ** m:.4g}") if w else 0


# ---------- 시나리오 종목: 리포트가 다룬 것(app/bench/story.json)을 날마다 종가와 맞춰 보고, 시나리오와 멀어지면 빼요
KEEP = 10       # 새 리포트가 이만큼(거래일) 없으면 모두 비워요. 임시로 정한 값
WEEK = 5        # 빠진 종목과 그 까닭을 보여 주는 거래일


def track(T, old, S, B, R, days):
    """T: story.json, old: 지난번 track.json. 빼는 때는 셋이에요.
    ① 카드에 적은 '접을 가격' 아래로 마감했을 때. 시나리오 하나를 접을 조건이 모두 맞으면 거기 든 종목이 함께 빠져요
    ② 리포트에 다섯 번 이어서 안 나왔을 때(scripts/bench_story.py가 story.json에서 빼요)
    ③ 새 리포트가 두 주 동안 없을 때"""
    T, old, m = T or {}, old or {}, {s["t"]: 10 ** s.get("m", 2) for s in S}
    shut = lambda t, d: B[t][d][3] / m[t] if t in B and d in B[t] else None
    age = lambda d: len(days) - bisect.bisect_right(days, d)                 # 그날 뒤로 지난 거래일
    stale = lambda d: days[bisect.bisect_right(days, d) + KEEP] if age(d) > KEEP else ""
    broke = lambda t, p, basis: next((d for d in days if p and d > basis and (shut(t, d) or p) < p), "")
    size = lambda t: sum(B[t][a][3] * B[t][a][4] for a in days[-20:] if a in B[t]) * R[t]["u"] / m[t]
    LATE = "2주간 새 리포트 없음"
    own, by, stories, reps = {}, {}, [], []                                  # own: 제 카드 때문에, by: 시나리오가 끝나서 빠진 종목
    deep = [dict(q, basis=T["basis"], last=T["made"]) for q in T.get("deep", [])]
    for q in deep + T.get("also", []):
        d, z = broke(q["t"], q.get("fold"), q["basis"]), stale(q["last"])
        if d or z:
            own[q["t"]] = [q["t"], f"{q['fold']:,.2f} 종가 이탈" if d else LATE, d or z]
    live = lambda t: t in B and t not in own
    for q in T.get("stories", []):
        C = [c for c in q.get("fold", []) if c[0] in B]
        text = " · ".join(f"{t} {p:,.2f}" for t, _, p in C) + f" {'모두 ' if len(C) > 1 else ''}종가 {'돌파' if C and C[0][1] == '>' else '이탈'}"
        d, z = next((d for d in days if C and d > q["basis"] and all(shut(t, d) is not None and (shut(t, d) > p if k == ">" else shut(t, d) < p) for t, k, p in C)), ""), stale(q["last"])
        if d or z:
            by.update({t: [t, f"'{q['name']}' 종료, {text}" if d else LATE, d or z] for t in q["tks"]})
        elif any(map(live, q["tks"])):
            stories.append(dict(name=q["name"], title=q["title"], tks=[t for t in q["tks"] if live(t)], fold=text if C else ""))
    for q in T.get("inds", []):
        c = [t for t in q["tks"] if live(t)]
        if not c or stale(q["last"]):
            continue
        t = max(c, key=size)
        t = next((x[0] for x in old.get("reps", []) if x[1] == q["name"] and x[0] in c and size(x[0]) > .7 * size(t)), t)      # 거래대금이 엇비슷하면 어제 대표를 그대로
        d = broke(t, q.get("fold"), q["basis"])
        if d:
            own[t] = [t, f"{q['fold']:,.2f} 종가 이탈", d]
        elif t not in {x[0] for x in reps}:
            reps.append([t, q["name"], q.get("fold") or 0])
    row = lambda Q: [[q["t"], q["why"], q.get("fold") or 0] for q in Q if live(q["t"])]
    deep, also, reps = row(deep), row(T.get("also", [])), [x for x in reps if live(x[0])]
    now = {x[0] for x in deep + also} | {t for q in stories for t in q["tks"]}
    was = {x[0] for x in old.get("deep", []) + old.get("also", [])} | {t for q in old.get("stories", []) for t in q["tks"]}
    left = {x[0]: x for x in [*old.get("gone", []), *by.values(), *own.values()]}
    for t in was - now - set(left):
        left[t] = [t, "리포트 5회 연속 미언급", days[-1]]
    gone = sorted((x for t, x in left.items() if t in B and t not in now | {y[0] for y in reps} and age(x[2]) < WEEK), key=lambda x: (x[2], x[0]), reverse=True)
    return dict(fmt=1, made=T.get("made", ""), deep=deep, stories=stories, also=also, reps=reps, gone=gone)


# ---------- 파일
def trim(B, days):
    """가장 오래된 봉을 지워 봉 수를 BARS로 맞춰요. 거래일 표(days.json)는 줄이지 않아서, 봉이 지워져도 그어 둔 선은 제자리에 있어요"""
    if len(days) <= BARS:
        return 0
    first, n = days[-BARS], 0
    for b in B.values():
        for d in [d for d in b if d < first]:
            del b[d]
            n += 1
    return n


def read(where, name):
    if where.startswith("http"):
        return json.loads(get(f"{where}/{name}?t={int(time.time())}", 40))
    with open(os.path.join(where, name), encoding="utf-8") as f:
        return json.load(f)


def maybe(where, name):
    try:
        return read(where, name)
    except Exception:
        return None


def lines(path, rows):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("[\n" + ",\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in rows) + "\n]\n")


def load(where, files):
    with ThreadPoolExecutor(8) as ex:
        parts = list(ex.map(lambda k: read(where, f"p{k:02d}.json"), range(files)))
    return read(where, "days.json"), {r["t"]: r for p in parts for r in p}


def save(out, S, D, R, B, asof, miss, credit="", story=None, old=None):
    end, out = out, out.rstrip("/\\") + ".new"                    # 옆 폴더에 다 쓴 다음 한꺼번에 바꿔 놓아요. 쓰다가 멈춰도 반쯤 고친 자료가 남지 않게
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    days = [r["d"] for r in D]
    gone = trim(B, days)
    if gone:
        say(f"가장 오래된 봉 {gone}개를 지웠어요. 이제 {days[-BARS]}부터 {BARS}거래일 치예요")
    for k in range(max(s["f"] for s in S) + 1):
        lines(os.path.join(out, f"p{k:02d}.json"), [pack(s["t"], B[s["t"]], R[s["t"]]["u"], days, bool(s.get("c"))) for s in S if s["f"] == k and B.get(s["t"])])
    lines(os.path.join(out, "days.json"), D)
    Q = {}
    for s in S:
        b = B.get(s["t"])
        if b:
            z = sorted(b)[-2:]
            Q[s["t"]] = [b[z[-1]][3] / 10 ** s.get("m", 2), b[z[0]][3] / 10 ** s.get("m", 2), atr(b, s.get("m", 2))]
    dump = lambda name, o: open(os.path.join(out, name), "w", encoding="utf-8", newline="\n").write(json.dumps(o, ensure_ascii=False, separators=(",", ":")) + "\n")
    dump("quotes.json", Q)
    dump("lead.json", dict(d=asof, L=leaders(S, B, R, days)))
    dump("track.json", track(story, old, S, B, R, days))
    now = dt.datetime.now(dt.timezone.utc)
    dump("meta.json", dict(fmt=FMT, asof=asof, built=now.isoformat(timespec="seconds"), v=now.strftime("%Y%m%d%H%M%S"), n=len(Q), miss=miss, credit=credit))
    os.makedirs(end, exist_ok=True)
    for name in os.listdir(out):
        os.replace(os.path.join(out, name), os.path.join(end, name))
    os.rmdir(out)


def mirror(live, src, out):
    """새 시세를 못 받았을 때: 지금 떠 있는 자료가 저장소 것보다 새것이면 그대로 옮겨 담아, 화면이 옛날로 돌아가지 않게 해요"""
    try:
        if read(live, "meta.json")["asof"] <= read(src, "meta.json")["asof"]:
            return say("저장소 자료가 가장 새것이라 그대로 둬요")
        names = [f"p{k:02d}.json" for k in range(max(s["f"] for s in read(src, "stocks.json")) + 1)] + ["days.json", "quotes.json", "lead.json", "track.json", "meta.json"]
        with ThreadPoolExecutor(8) as ex:
            texts = list(ex.map(lambda name: json.dumps(read(live, name), ensure_ascii=False, separators=(",", ":")) + "\n", names))
        os.makedirs(out, exist_ok=True)
        for name, text in zip(names, texts):
            with open(os.path.join(out, name), "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        say("지금 떠 있는 자료를 그대로 옮겨 담았어요")
    except Exception as e:
        say("지금 떠 있는 자료를 읽지 못했어요:", str(e)[:80])


def update(src, out, live="", fetch=chart, fred=fred, two=two_year, now=None):
    S = read(src, "stocks.json")
    files = max(s["f"] for s in S) + 1
    M = read(src, "meta.json")
    asof = M["asof"]
    D, R = load(src, files)
    if live:                       # 어제 올린 자료가 저장소 자료보다 새것이면 거기에 이어요
        try:
            m = read(live, "meta.json")
            if m.get("fmt") == FMT and m["asof"] > asof:
                D2, R2 = load(live, files)
                if len(R2) > .95 * len(R) and D2[0]["d"] == D[0]["d"]:
                    D, R, asof, M = D2, {**R, **R2}, m["asof"], m
        except Exception as e:
            say("지금 떠 있는 자료를 읽지 못해 저장소 자료에서 시작해요:", str(e)[:80])
    days = [r["d"] for r in D]
    B = {s["t"]: unpack(R[s["t"]], days) for s in S if s["t"] in R}
    for b in B.values():           # 0이 섞인 봉이 이미 들어 있으면 지우고 새로 받은 봉으로 채워요
        for d in [d for d, v in b.items() if min(v[:4]) <= 0]:
            del b[d]
    start = iso(num(asof) - OVER)
    base, err = fetch("^GSPC", start)
    if not base:
        say("지수 시세를 받지 못했어요. 자료를 그대로 둬요:", err)
        return False
    fresh = [d for d in sorted(base) if d > days[-1] and closed(d, now)]
    asof2 = fresh[-1] if fresh else days[-1]
    P = [r["p"] for r in D] + [round(base[d][3], 2) for d in fresh]
    for i, r in enumerate(D):                          # 겹치는 날은 고쳐진 종가로
        if r["d"] in base:
            r["p"] = P[i] = round(base[r["d"]][3], 2)
    days += fresh

    # 시세
    todo = [s for s in S if s["t"] in B and s["t"] not in ("HYG/IEF", "US02Y")]
    G, miss = {}, []
    with ThreadPoolExecutor(8) as ex:
        for s, (v, e) in zip(todo, ex.map(lambda s: (base, "") if s.get("y") == "^GSPC" else fetch(s.get("y") or s["t"].replace(".", "-"), start), todo)):
            if v:
                G[s["t"]] = {d: b for d, b in v.items() if d <= asof2 and (s.get("c") or d in days)}
            if not v or max(G[s["t"]] or [""]) < asof2:
                miss.append(s["t"])
    if len(G) < .5 * len(todo):
        say(f"{len(todo)}종목 가운데 {len(G)}종목만 받았어요. 자료를 그대로 둬요.")
        return False
    for s in todo:
        if G.get(s["t"]):
            f = merge(B[s["t"]], G[s["t"]], s.get("m", 2), R[s["t"]]["u"])
            if f != 1:
                say(f"{s['t']}: 겹치는 날의 가격이 {f:.4f}배라 옛 가격을 같이 맞췄어요(주식 분할)")
    if "HYG/IEF" in B:             # 하이일드 채권 ÷ 국채. 예전 작업대와 같은 셈법이라 전에 그은 선이 봉에 그대로 맞아요
        a, b = B["HYG"], B["IEF"]
        for d in a:
            if d >= start and d in b:
                B["HYG/IEF"][d] = ratio(a[d], b[d])
    if "US02Y" in B:
        b, k = B["US02Y"], 1000
        y2, e2 = two(min(start, iso(num(max(b)) - 3)))
        for d, v in y2 or []:
            old = [x for x in b if x < d]
            if d <= asof2 and old:
                p, c = b[max(old)][3], int(round(v * k))
                b[d] = [p, max(p, c), min(p, c), c, 0]
        say(f"2년물 금리 {max(b)}까지 ({e2})" if y2 else f"2년물 금리를 받지 못했어요: {e2}")

    # 장과 위험 신호. 새 날을 더하고, 최근 며칠은 늦게 나온 자료로 다시 재요
    for d in fresh:
        D.append(dict(d=d, p=P[len(D)], g=1, x="000", r=0))
    first = max(63, len(D) - len(fresh) - 5)
    far = days[first - 63]
    (spy, _), (smh, _) = fetch("SPY", far), fetch("SMH", far)
    with ThreadPoolExecutor(2) as ex:
        (baa, e3), (nf, e4) = ex.map(lambda k: fred(k, iso(num(far) - 30)), ("BAA10Y", "NFCI"))
    credit = min(baa[-1][0], nf[-1][0]) if baa and nf else M.get("credit", "")
    say(f"신용 신호 자료 BAA10Y {baa[-1][0]} ({e3}), NFCI {nf[-1][0]} ({e4})" if baa and nf else f"신용 신호 자료를 받지 못해 전날 값을 이어 써요: {e3} / {e4}")
    for i in range(first, len(D)):
        was = [int(c) for c in D[i - 1 if i >= len(D) - len(fresh) else i]["x"][1:]]      # 자료가 없으면 새 날은 전날 값을, 있던 날은 제 값을 지켜요
        g, x = regime(P, i), signals(days, i, spy, smh, baa, nf, was)
        z = [int(g != 2)] + x
        D[i].update(g=g, x="".join(map(str, z)), r=min(CAP[sum(z)], 25) if g == 0 else CAP[sum(z)])
    save(out, S, D, R, B, asof2, miss, credit, maybe(os.path.join(src, ".."), "story.json"), maybe(live or src, "track.json"))
    say(f"{asof} → {asof2}. 새 거래일 {len(fresh)}일, 받은 종목 {len(G)}/{len(todo)}" + (f", 마지막 날 봉이 없는 종목 {len(miss)}개: {' '.join(miss[:15])}" if miss else ""))
    return True


def main():
    ap = argparse.ArgumentParser(description="차트 작업대 시세를 최신으로")
    ap.add_argument("--src", default=DATA)
    ap.add_argument("--out", default="")
    ap.add_argument("--live", default="", help="지금 떠 있는 자료 주소(…/bench/data)")
    a = ap.parse_args()
    out, live = a.out or a.src, a.live.rstrip("/")
    try:
        ok = update(a.src, out, live)
    except Exception:
        traceback.print_exc()
        ok = False
    if not ok and live:
        mirror(live, a.src, out)
    sys.exit(0 if ok else 2)


if __name__ == "__main__":
    main()
