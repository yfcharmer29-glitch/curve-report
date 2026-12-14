"""
Curve Report v2.1 — 1단계 수집·계산관 (Python + FRED CSV + Yahoo Finance / yfinance)
1) 최상단 선물 수집: NQ=F (나스닥 100 선물), ES=F (S&P 500 선물) + 주말·롤오버 공백 봉 정제
2) 매크로 아틀라스 16대 핵심 지표 + 4대 짝꿍 보조 지표 수집 → data/facts.json.macro_atlas
   - 1축(금리·연준): us02y, us10y(+DFII10), fed_gap(DGS2-DGS3MO), yc_10_2(T10Y2Y)
   - 2축(신용·유동성·공포): hy_oas(+HYG/IEF 1M), net_liq(WALCL-WTREGEN-RRP), dxy, vix(+MOVE)
   - 3축(경기·물가·고용): copper(+구리/금), wti, be10y(T10YIE), icsa(주간 26주)
   - 4축(자금순환·위험선호): breadth(RSP/SPY), cyc_def(XLY/XLP), smh_rs(SMH/SPY), gold(GC=F)
3) 사용자 차트 선 판정: data/lines.json의 모든 선(NQ=F·ES=F 포함) 돌파·이탈·터치·스윕 판정

사용법:
  python scripts/collect.py             # FRED + Yahoo 실데이터 수집 → facts.json & 웹 번들 갱신
  python scripts/collect.py --offline   # 네트워크 없이 로컬 번들 시세로 선 판정만 재계산
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import datetime
import json
import math
import os
import re
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import line_judge  # noqa: E402  (차트 작업대 선 판정기 단일 기준)
import tv_scan  # noqa: E402  (3-2 업종 스캔 공용 모듈)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
BUNDLE_PATH = os.path.join(ROOT, "app", "data", "sample_bundle.js")
WORKBENCH_4Y_PATH = os.path.join(ROOT, "app", "data", "workbench_bars_4y.json")
INDEX_HTML_PATH = os.path.join(ROOT, "app", "index.html")

CORE_YF_SYMBOLS = [
    ("NQ=F", "NQ=F"),
    ("ES=F", "ES=F"),
    ("RTY=F", "RTY=F"),
    ("YM=F", "YM=F"),
    ("HYG", "HYG"),
    ("IEF", "IEF"),
    ("DX-Y.NYB", "DXY"),
    ("^VIX", "VIX"),
    ("^MOVE", "MOVE"),
    ("HG=F", "XCUUSD"),
    ("GC=F", "XAUUSD"),
    ("CL=F", "WTICOUSD"),
    ("BZ=F", "BCOUSD"),
    ("BTC-USD", "BTCUSDT"),
    ("^TNX", "US10Y"),
    ("^TYX", "US30Y"),
    ("^IRX", "US03MY"),
    ("RSP", "RSP"),
    ("SPY", "SPY"),
    ("XLY", "XLY"),
    ("XLP", "XLP"),
    ("SMH", "SMH"),
    ("IGV", "IGV"),
    # 3-1 상대수익용 섹터 ETF(최상위층 · 상대수익 계산에만 씀) + 3-2 스캐너 신선도 대조용 대형주 (2026-12-12)
    ("XLK", "XLK"), ("XLF", "XLF"), ("XLV", "XLV"), ("XLE", "XLE"), ("XLI", "XLI"), ("XLU", "XLU"),
    ("XLB", "XLB"), ("XLRE", "XLRE"), ("XLC", "XLC"), ("IWM", "IWM"),
    ("AAPL", "AAPL"), ("MSFT", "MSFT"),
]
# UNIVERSE에 있는 추가 심볼 중 Yahoo 티커가 다른 경우 매핑 (그 외 미국 주식은 심볼 그대로 수집)
UNIVERSE_YF_MAP = {
    "BTCUSDT": "BTC-USD",
    "BCOUSD": "BZ=F",
    "WTICOUSD": "CL=F",
    "XAUUSD": "GC=F",
    "XCUUSD": "HG=F",
    "DXY": "DX-Y.NYB",
    "VIX": "^VIX",
    "US10Y": "^TNX",
    "US30Y": "^TYX",
    "US03MY": "^IRX",
}
SKIP_DIRECT_YF = {"HYG/IEF", "US02Y"}
MAX_LINE_ONLY_TICKERS = 30
RETIRED_LEVELS = {
    "levels": [
        {"ticker": "SMH", "level": 480},
        {"ticker": "ES=F", "level": 7450},
        {"ticker": "PWR", "level": 641.08},
        {"ticker": "PANW", "level": [398.72, 421.22]},
    ],
    "note": "근거 없이 만들어진 시스템 기준선이라 지웠어요. 이 숫자를 '그어 둔 선'이라고 부르지 말고, 종목 역할 설명(downgrade_trigger·role_reason)·시나리오·새 주장에 쓰지 않아요. 이미 낸 주장은 만기까지 채점만 해요.",
}
SECTOR_REFERENCE_ETFS = {
    "XLE": "에너지 ETF (XLE)",
    "XLF": "금융 ETF (XLF)",
    "XLK": "기술 ETF (XLK)",
    "XLU": "유틸리티 ETF (XLU)",
    "XLI": "산업재 ETF (XLI)",
    "XLV": "헬스케어 ETF (XLV)",
    "XLY": "경기소비재 ETF (XLY)",
    "XLP": "필수소비재 ETF (XLP)",
    "XLB": "소재 ETF (XLB)",
    "XLRE": "부동산 ETF (XLRE)",
    "XLC": "커뮤니케이션 ETF (XLC)",
}

FRED_SERIES = [
    "DGS2", "DGS10", "DFII10", "DGS3MO", "T10Y2Y",
    "BAMLH0A0HYM2", "WALCL", "WTREGEN", "RRPONTSYD", "T10YIE", "ICSA",
]

# ---------- 기준일(미국장 마감일) 계산 · 2026-12-12 수정 ----------
# 예전에는 선물·매크로 날짜 중 가장 늦은 날을 기준일로 잡아서, 거의 24시간 도는 선물이
# 다음 날 새벽 봉을 만들면 기준일 전체가 하루 앞서 나갔어요(12/10 마감판이 '12/11'로 저장됨).
# 이제 기준일 = 미국 주식 ETF의 마지막 '완성된' 일봉 날짜이고, 모든 시리즈를 그날에서 잘라요.
SESSION_REF_SYMS = ("SPY", "RSP", "SMH", "IGV", "XLY", "XLP")  # 주식 정규장 달력을 그대로 따르는 ETF
FUTURES_SYMS = ("NQ=F", "ES=F", "RTY=F", "YM=F")
SESSION_CLOSE_ET = (16, 30)  # 16:00 마감 뒤 30분이 지나야 그날 봉을 '완성'으로 봐요


def _nth_sunday_utc(year: int, month: int, n: int, hour_utc: int) -> datetime.datetime:
    d = datetime.datetime(year, month, 1, hour_utc, tzinfo=datetime.timezone.utc)
    shift = (6 - d.weekday()) % 7  # 첫 일요일까지
    return d + datetime.timedelta(days=shift + 7 * (n - 1))


def us_eastern_now(now_utc: datetime.datetime = None) -> datetime.datetime:
    """미국 동부 시각(서머타임 반영, tz 없는 값). Windows에서 tzdata 없이도 돌게 직접 계산해요."""
    now_utc = now_utc or datetime.datetime.now(datetime.timezone.utc)
    y = now_utc.year
    dst_start = _nth_sunday_utc(y, 3, 2, 7)   # 3월 둘째 일요일 02:00 EST = 07:00 UTC
    dst_end = _nth_sunday_utc(y, 11, 1, 6)    # 11월 첫째 일요일 02:00 EDT = 06:00 UTC
    offset = -4 if dst_start <= now_utc < dst_end else -5
    return (now_utc + datetime.timedelta(hours=offset)).replace(tzinfo=None)


def kst_today_iso(now_utc: datetime.datetime = None) -> str:
    """한국 날짜(발행일 계산용)."""
    now_utc = now_utc or datetime.datetime.now(datetime.timezone.utc)
    return (now_utc + datetime.timedelta(hours=9)).date().isoformat()


def last_complete_session_date(bars, now_et: datetime.datetime):
    """일봉 목록에서 '완성된' 마지막 날짜. 오늘(동부) 봉은 16:30 전이면 장중이라 빼요."""
    dates = sorted({b["time"][:10] for b in (bars or []) if b.get("time") and b.get("close") is not None})
    if not dates:
        return None
    today_et = now_et.date().isoformat()
    today_done = (now_et.hour, now_et.minute) >= SESSION_CLOSE_ET
    for d in reversed(dates):
        if d > today_et:
            continue
        if d == today_et and not today_done:
            continue
        return d
    return None


def resolve_market_date(series_map: dict, now_et: datetime.datetime):
    """주식 ETF(SPY 우선) 중 처음 구해지는 '완성된 마지막 날'을 기준일로 써요."""
    for sym in SESSION_REF_SYMS:
        d = last_complete_session_date(series_map.get(sym), now_et)
        if d:
            return d, sym
    return None, None


def cut_bars(bars, cutoff: str):
    """기준일까지의 봉(kept)과 그 뒤 봉(dropped)으로 나눠요."""
    kept, dropped = [], []
    for b in bars or []:
        (kept if (b.get("time") or "")[:10] <= cutoff else dropped).append(b)
    return kept, dropped


def cut_points(points, cutoff: str):
    """FRED 같은 {t, v} 시리즈를 기준일까지 잘라요."""
    return [p for p in (points or []) if (p.get("t") or "")[:10] <= cutoff]


def load_json(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def fetch_fred_csv(series_id: str):
    """FRED 공개 CSV에서 유효한 (날짜, 값) 시계열을 수집해요."""
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={urllib.parse.quote(series_id)}"
    req = urllib.request.Request(url, headers={"User-Agent": "CurveReport/2.1"})
    text = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", errors="ignore")
    out = []
    for line in text.strip().splitlines()[1:]:
        parts = line.split(",")
        if len(parts) < 2 or parts[1] in ("", "."):
            continue
        try:
            out.append({"t": parts[0].strip(), "v": float(parts[1])})
        except ValueError:
            continue
    return out


def sanitize_bars(bars, sym):
    """선물 주말·롤오버 공백(NaN/0/평탄 가짜 봉)을 제거해 직전 정상 거래일 종가 기준으로 정제해요."""
    cleaned = []
    for b in bars:
        c = b.get("close")
        if c is None or (isinstance(c, float) and (math.isnan(c) or c <= 0)):
            continue
        o = b.get("open")
        h = b.get("high")
        l = b.get("low")
        o = c if (o is None or (isinstance(o, float) and (math.isnan(o) or o <= 0))) else o
        h = max(o, c) if (h is None or (isinstance(h, float) and math.isnan(h))) else max(h, o, c)
        l = min(o, c) if (l is None or (isinstance(l, float) and math.isnan(l))) else min(l, o, c)
        v = b.get("volume") or 0
        if isinstance(v, float) and math.isnan(v):
            v = 0
        cleaned.append({
            "time": b["time"],
            "open": round(float(o), 4),
            "high": round(float(h), 4),
            "low": round(float(l), 4),
            "close": round(float(c), 4),
            "volume": int(v),
        })
    if sym in ("NQ=F", "ES=F", "RTY=F", "YM=F") and len(cleaned) >= 2:
        last = cleaned[-1]
        if last["volume"] == 0 and last["open"] == last["high"] == last["low"] == last["close"]:
            cleaned.pop()
    if sym in YIELD_SPIKE_SYMS:
        cleaned = sanitize_yield_spikes(cleaned, sym)
    return cleaned


YIELD_SPIKE_SYMS = {"US02Y", "US10Y", "US30Y", "US03MY"}


def sanitize_yield_spikes(bars, sym: str, fred_series=None, abs_thresh: float = 1.0, rel_thresh: float = 0.20):
    """
    금리 지표(US02Y·US10Y·US30Y·US03MY) 일봉 OHLC 중 직전·직후 정상 종가 중앙값(또는 FRED 공식 종가) 대비
    ±1.0%p 또는 ±20% 이상 비정상적으로 튀는 스파이크 값을 자동 감지·보정해요.
    """
    if sym not in YIELD_SPIKE_SYMS or not bars:
        return bars
    fred_by_t = {str(pt["t"])[:10]: float(pt["v"]) for pt in (fred_series or []) if pt.get("t") and pt.get("v") is not None}
    closes = [float(b["close"]) for b in bars]
    n = len(bars)

    def _is_spike(val: float, ref: float) -> bool:
        if ref <= 0:
            return False
        return abs(val - ref) >= abs_thresh or (abs(val - ref) / ref) >= rel_thresh

    def _neighbor_median(idx: int) -> float:
        win = [closes[j] for j in range(max(0, idx - 3), min(n, idx + 4)) if j != idx and closes[j] > 0]
        if not win:
            return closes[idx]
        win.sort()
        m = len(win)
        return win[m // 2] if m % 2 == 1 else (win[m // 2 - 1] + win[m // 2]) / 2.0

    out = []
    prev_clean_close = None
    for i, b in enumerate(bars):
        t = str(b["time"])[:10]
        o = float(b["open"])
        h = float(b["high"])
        l = float(b["low"])
        c = float(b["close"])
        med = _neighbor_median(i)
        ref = fred_by_t.get(t, med)
        if _is_spike(c, ref):
            c = round(ref, 3)
        if _is_spike(o, ref):
            o = round(prev_clean_close if prev_clean_close is not None else c, 3)
        if _is_spike(h, ref):
            h = round(max(o, c), 3)
        if _is_spike(l, ref):
            l = round(min(o, c), 3)
        h = max(h, o, c)
        l = min(l, o, c)
        out.append({
            "time": t,
            "open": round(o, 4),
            "high": round(h, 4),
            "low": round(l, 4),
            "close": round(c, 4),
            "volume": int(b.get("volume") or 0),
        })
        prev_clean_close = c
    return out


def fetch_yahoo_bars(yf_sym: str, key: str, range_str: str = "1y"):
    """yfinance가 설치돼 있으면 우선 쓰고, 없으면 Yahoo Finance v8 공개 JSON으로 안전 수집해요."""
    try:
        import yfinance as yf  # type: ignore
        df = yf.Ticker(yf_sym).history(period=range_str, interval="1d", auto_adjust=False)
        if df is not None and not df.empty:
            raw = []
            for idx, row in df.iterrows():
                raw.append({
                    "time": idx.strftime("%Y-%m-%d"),
                    "open": float(row["Open"]) if row["Open"] == row["Open"] else None,
                    "high": float(row["High"]) if row["High"] == row["High"] else None,
                    "low": float(row["Low"]) if row["Low"] == row["Low"] else None,
                    "close": float(row["Close"]) if row["Close"] == row["Close"] else None,
                    "volume": int(row["Volume"]) if row["Volume"] == row["Volume"] else 0,
                })
            return sanitize_bars(raw, key)
    except Exception:
        pass

    # 순수 Python 표준 라이브러리 fallback (Yahoo Finance v8 chart API)
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(yf_sym)}?range={range_str}&interval=1d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
    j = json.loads(urllib.request.urlopen(req, timeout=15).read().decode("utf-8"))
    res = j["chart"]["result"][0]
    ts = res.get("timestamp") or []
    q = res["indicators"]["quote"][0]
    raw = []
    for i, t in enumerate(ts):
        dt = datetime.datetime.fromtimestamp(t, tz=datetime.timezone.utc).strftime("%Y-%m-%d")
        raw.append({
            "time": dt,
            "open": q["open"][i] if i < len(q["open"]) else None,
            "high": q["high"][i] if i < len(q["high"]) else None,
            "low": q["low"][i] if i < len(q["low"]) else None,
            "close": q["close"][i] if i < len(q["close"]) else None,
            "volume": q["volume"][i] if i < len(q["volume"]) else 0,
        })
    return sanitize_bars(raw, key)


def ratio_series(bars_a, bars_b, scale=1.0, dec=4):
    ma = {b["time"]: b["close"] for b in bars_a}
    mb = {b["time"]: b["close"] for b in bars_b}
    out = []
    for t in sorted(set(ma) & set(mb)):
        if mb[t] and mb[t] > 0:
            out.append({"t": t, "v": round((ma[t] / mb[t]) * scale, dec)})
    return out


def diff_series(series_a, series_b, dec=2):
    ma = {x["t"]: x["v"] for x in series_a}
    mb = {x["t"]: x["v"] for x in series_b}
    return [{"t": t, "v": round(ma[t] - mb[t], dec)} for t in sorted(set(ma) & set(mb))]


def pos_pct(vals):
    if not vals:
        return 50
    lo, hi, cur = min(vals), max(vals), vals[-1]
    if hi == lo:
        return 50
    return int(round((cur - lo) / (hi - lo) * 100))


def make_atlas_item(item_id, axis, name, series, unit, dec, chg_mode="pct", lookback=65, m1_step=21, sub_label=None, sub_value=None, chart_sym=None, invert_tone=False):
    hist = series[-lookback:]
    if not hist:
        return None
    vals = [x["v"] for x in hist]
    cur = vals[-1]
    prev_idx = max(0, len(vals) - 1 - m1_step)
    prev = vals[prev_idx]
    if chg_mode == "diff_p":
        chg = round(cur - prev, dec)
        chg_unit = "%p"
    elif chg_mode == "diff_bp":
        chg = round((cur - prev) * 100, 0)
        chg_unit = "bp"
    elif chg_mode == "diff_t":
        chg = round(cur - prev, 2)
        chg_unit = "T"
    elif chg_mode == "diff_k":
        chg = round(cur - prev, 0)
        chg_unit = "K"
    else:
        chg = round((cur / prev - 1) * 100, 1) if prev else 0.0
        chg_unit = "%"

    # 차분한 상태 점 톤 (invert_tone=True: 올라가면 시장에 부담인 지표 예: 금리·가산금리·VIX·실업수당·달러)
    if abs(chg) < (0.04 if chg_unit in ("%p", "T") else 0.4):
        tone = "neutral"
    else:
        good = (chg < 0) if invert_tone else (chg > 0)
        tone = "up" if good else "down"

    return {
        "id": item_id,
        "axis": axis,
        "name": name,
        "asof": hist[-1]["t"],
        "value": round(cur, dec),
        "unit": unit,
        "dec": dec,
        "chg_1m": chg,
        "chg_1m_unit": chg_unit,
        "pos_3m_pct": pos_pct(vals),
        "low_3m": round(min(vals), dec),
        "high_3m": round(max(vals), dec),
        "tone": tone,
        "sub_label": sub_label,
        "sub_value": sub_value,
        "chart_sym": chart_sym,
        "history": [{"t": x["t"], "v": round(x["v"], dec)} for x in hist],
    }


def build_macro_atlas(fred_map, yf_map):
    items = []

    # ---------- 1축 · 금리와 연준 (돈의 값) ----------
    dgs2 = fred_map.get("DGS2", [])
    dgs10 = fred_map.get("DGS10", [])
    dfii10 = fred_map.get("DFII10", [])
    dgs3mo = fred_map.get("DGS3MO", [])
    t10y2y = fred_map.get("T10Y2Y", [])
    fed_gap = diff_series(dgs2, dgs3mo, dec=2)

    dfii_sub = f"{dfii10[-1]['v']:.2f}% (1M {dfii10[-1]['v'] - dfii10[max(0, len(dfii10)-22)]['v']:+.2f}%p)" if dfii10 else None
    items.append(make_atlas_item("us02y", "rate", "미 2년물 금리", dgs2, "%", 2, "diff_p", 65, 21, "정책금리 선행", f"3개월물 {dgs3mo[-1]['v']:.2f}%" if dgs3mo else None, "US02Y", invert_tone=True))
    items.append(make_atlas_item("us10y", "rate", "미 10년물 금리", dgs10, "%", 2, "diff_p", 65, 21, "10년 실질금리(DFII10)", dfii_sub, "US10Y", invert_tone=True))
    items.append(make_atlas_item("fed_gap", "rate", "연준 피벗 격차", fed_gap, "%p", 2, "diff_p", 65, 21, "공식", "2년물 − 3개월물", "US02Y", invert_tone=True))
    items.append(make_atlas_item("yc_10_2", "rate", "장단기 금리차 (10Y−2Y)", t10y2y, "%p", 2, "diff_p", 65, 21, "곡선 상태", "정상화(+)" if (t10y2y and t10y2y[-1]["v"] >= 0) else "역전(-)", "US10Y", invert_tone=False))

    # ---------- 2축 · 신용, 유동성, 공포 (돈의 양과 겁) ----------
    hy_oas = fred_map.get("BAMLH0A0HYM2", [])
    hyg_ief = ratio_series(yf_map.get("HYG", []), yf_map.get("IEF", []), scale=1.0, dec=4)
    hyg_1m = None
    if len(hyg_ief) >= 22:
        hyg_chg = (hyg_ief[-1]["v"] / hyg_ief[-22]["v"] - 1) * 100
        hyg_1m = f"{hyg_ief[-1]['v']:.4f} (1M {hyg_chg:+.1f}%)"
    items.append(make_atlas_item("hy_oas", "credit", "하이일드 가산금리", hy_oas, "%", 2, "diff_bp", 65, 21, "실시간 HYG/IEF", hyg_1m, "HYG/IEF", invert_tone=True))

    # 순유동성 = WALCL(백만$) - WTREGEN(백만$) - RRPONTSYD(십억$) → 조 달러($T)
    walcl = fred_map.get("WALCL", [])
    tga = fred_map.get("WTREGEN", [])
    rrp = fred_map.get("RRPONTSYD", [])
    rrp_by_d = {x["t"]: x["v"] for x in rrp}
    rrp_dates = sorted(rrp_by_d.keys())
    def nearest_rrp(dt):
        val = 0.0
        for rd in rrp_dates:
            if rd <= dt:
                val = rrp_by_d[rd]
            else:
                break
        return val
    tga_by_d = {x["t"]: x["v"] for x in tga}
    net_liq = []
    for w in walcl:
        dt = w["t"]
        if dt in tga_by_d:
            # WALCL(M$) / 1e6 - TGA(M$) / 1e6 - RRP(B$) / 1e3 = Trillion $
            nl = (w["v"] - tga_by_d[dt]) / 1e6 - nearest_rrp(dt) / 1e3
            net_liq.append({"t": dt, "v": round(nl, 3)})
    rrp_last = rrp[-1]["v"] if rrp else 0
    nl_sub = f"연준 ${walcl[-1]['v']/1e6:.2f}T · TGA ${tga[-1]['v']/1e6:.2f}T · 역레포 소진" if (walcl and tga and rrp_last < 100) else None
    items.append(make_atlas_item("net_liq", "credit", "미 순유동성", net_liq, "T", 2, "diff_t", 26, 4, "구성(주간)", nl_sub, None, invert_tone=False))

    dxy_s = [{"t": b["time"], "v": b["close"]} for b in yf_map.get("DXY", [])]
    items.append(make_atlas_item("dxy", "credit", "달러 인덱스 (DXY)", dxy_s, "pt", 2, "pct", 65, 21, "글로벌 유동성 압력", "강달러 시 위험자산 부담", "DXY", invert_tone=True))

    vix_s = [{"t": b["time"], "v": b["close"]} for b in yf_map.get("VIX", [])]
    move_bars = yf_map.get("MOVE", [])
    move_sub = f"{move_bars[-1]['close']:.1f}" if move_bars else "수집 생략"
    items.append(make_atlas_item("vix", "credit", "주식 변동성 (VIX)", vix_s, "pt", 2, "pct", 65, 21, "채권 변동성(MOVE)", move_sub, "VIX", invert_tone=True))

    # ---------- 3축 · 경기, 물가, 고용 (실물 경제) ----------
    cu_bars = yf_map.get("XCUUSD", [])
    au_bars = yf_map.get("XAUUSD", [])
    cu_s = [{"t": b["time"], "v": b["close"]} for b in cu_bars]
    cu_au = ratio_series(cu_bars, au_bars, scale=1000.0, dec=2)
    cu_au_sub = f"{cu_au[-1]['v']:.2f} (1M {(cu_au[-1]['v']/cu_au[max(0,len(cu_au)-22)]['v']-1)*100:+.1f}%)" if cu_au else None
    items.append(make_atlas_item("copper", "macro", "구리 선물 (Dr. Copper)", cu_s, "$", 3, "pct", 65, 21, "구리/금 비율(×1000)", cu_au_sub, "XCUUSD", invert_tone=False))

    wti_s = [{"t": b["time"], "v": b["close"]} for b in yf_map.get("WTICOUSD", [])]
    items.append(make_atlas_item("wti", "macro", "WTI 원유", wti_s, "$", 2, "pct", 65, 21, "에너지 물가 압력", "급등 시 기대물가 자극", "WTICOUSD", invert_tone=True))

    be10y = fred_map.get("T10YIE", [])
    items.append(make_atlas_item("be10y", "macro", "10년 기대물가", be10y, "%", 2, "diff_p", 65, 21, "연준 목표 대비", f"{be10y[-1]['v'] - 2.0:+.2f}%p (목표 2.0%)" if be10y else None, None, invert_tone=True))

    icsa = [{"t": x["t"], "v": round(x["v"] / 1000.0, 1)} for x in fred_map.get("ICSA", [])]
    items.append(make_atlas_item("icsa", "macro", "신규 실업수당 청구", icsa, "K", 0, "diff_k", 26, 4, "주간 26주 추세", "250K 이상 시 침체 경계", None, invert_tone=True))

    # ---------- 4축 · 자금 순환과 위험선호 (시장 내부) ----------
    breadth = ratio_series(yf_map.get("RSP", []), yf_map.get("SPY", []), scale=100.0, dec=2)
    items.append(make_atlas_item("breadth", "rotation", "시장 확산도 (RSP/SPY)", breadth, "pt", 2, "pct", 65, 21, "동일가중 ÷ 시총가중", "상승 = 건강한 확산", "ES=F", invert_tone=False))

    cyc_def = ratio_series(yf_map.get("XLY", []), yf_map.get("XLP", []), scale=1.0, dec=3)
    items.append(make_atlas_item("cyc_def", "rotation", "공격 vs 방어 (XLY/XLP)", cyc_def, "x", 3, "pct", 65, 21, "임의소비 ÷ 필수소비", "하락 = 방어 피신 신호", None, invert_tone=False))

    smh_rs = ratio_series(yf_map.get("SMH", []), yf_map.get("SPY", []), scale=100.0, dec=2)
    items.append(make_atlas_item("smh_rs", "rotation", "반도체 주도력 (SMH/SPY)", smh_rs, "pt", 2, "pct", 65, 21, "시장 대비 상대강도", "상승 = AI 주도장 유효", "SMH", invert_tone=False))

    gold_s = [{"t": b["time"], "v": b["close"]} for b in au_bars]
    items.append(make_atlas_item("gold", "rotation", "금 선물 (Gold)", gold_s, "$", 1, "pct", 65, 21, "안전·화폐가치 헤지", "강세 지속 = 불확실성 반영", "XAUUSD", invert_tone=False))

    valid_items = [x for x in items if x is not None]
    latest_date = max((x["asof"] for x in valid_items), default=datetime.date.today().isoformat())
    return {"asof": latest_date, "count": len(valid_items), "items": valid_items}


def idx_for_date(date_str, dates):
    for i, d in enumerate(dates):
        if d >= date_str:
            return i
    if not dates:
        return 0
    last = datetime.date.fromisoformat(dates[-1])
    target = datetime.date.fromisoformat(date_str)
    extra, cur = 0, last
    while cur < target and extra < 2000:
        cur += datetime.timedelta(days=1)
        if cur.weekday() < 5:
            extra += 1
    return len(dates) - 1 + extra


BOX_STATE_LABELS = {
    "IN_BOX": "박스 내부 수렴 중",
    "BREAKOUT_UP": "상단 종가 돌파",
    "BREAKDOWN": "하단 종가 이탈",
    "WHIPSAW_RECOVERED": "휩쏘 방어 (경계 이탈 후 즉시 복귀)",
    "BREACH_DAY1": "하단 이탈 1일차 경계 (복귀 대기)",
    "INVALIDATED": "이탈 확정 (논리 철회)",
    "IN_TRIANGLE": "삼각형 내부 수렴 중",
    "NEAR_APEX": "꼭짓점 근접 (방향 분출 임박)",
}

ROLE_LABELS = {
    "support": "지지선 / 방어 구간",
    "resistance": "저항선 / 매물대",
    "breakout": "돌파 확인선 (트리거)",
    "invalidation": "논리 철회선 (무효 기준)",
    "convergence": "수렴 / 패턴 구간",
    "liquidity_fvg": "유동성 / FVG 존",
    "target": "목표가 / 익절 구간",
}
LEGACY_ROLE_MAP = {
    "지지/방어 박스": "support",
    "지지선 / 방어 구간": "support",
    "저항선 / 매물대": "resistance",
    "돌파 목표선": "breakout",
    "돌파 확인선 (트리거)": "breakout",
    "논리 철회선": "invalidation",
    "논리 철회선 (무효 기준)": "invalidation",
    "가설무효": "invalidation",
    "가설검증": "convergence",
    "진입관찰": "convergence",
    "수렴 / 패턴 구간": "convergence",
    "유동성 / FVG 존": "liquidity_fvg",
    "익절/유동성": "target",
    "목표가 / 익절 구간": "target",
}


def normalize_role(raw_role):
    if not raw_role:
        return "support"
    if raw_role in ROLE_LABELS:
        return raw_role
    return LEGACY_ROLE_MAP.get(str(raw_role).strip(), "support")


def role_label(raw_role):
    return ROLE_LABELS.get(normalize_role(raw_role), str(raw_role or "지지선 / 방어 구간"))


def shape_description(line):
    return str(line.get("description") or line.get("note") or "").strip()


def interp_edge_price(a_idx, a_price, b_idx, b_price, x, use_log=True):
    if a_idx == b_idx:
        return b_price
    t = (x - a_idx) / (b_idx - a_idx)
    if use_log and a_price > 0 and b_price > 0:
        return a_price * ((b_price / a_price) ** t)
    return a_price + (b_price - a_price) * t


def triangle_bounds_at(line, x, dates):
    raw_pts = line.get("points") or []
    pts = []
    for p in raw_pts[:3]:
        if isinstance(p, dict) and p.get("time") and p.get("price") is not None:
            pts.append((idx_for_date(p["time"], dates), float(p["price"])))
    if len(pts) < 3:
        return None
    pts.sort(key=lambda item: item[0])
    (x0, p0), (x1, p1), (x2, p2) = pts
    use_log = (p0 > 0 and p1 > 0 and p2 > 0)
    if x <= x1 and x1 > x0:
        va = interp_edge_price(x0, p0, x1, p1, x, use_log)
        vb = interp_edge_price(x0, p0, x2, p2, x, use_log)
    elif x2 > x1:
        va = interp_edge_price(x1, p1, x2, p2, x, use_log)
        vb = interp_edge_price(x0, p0, x2, p2, x, use_log)
    else:
        va, vb = p1, p2
    upper, lower = max(va, vb), min(va, vb)
    mid = (upper + lower) / 2.0
    width_pct = ((upper - lower) / mid * 100.0) if mid > 0 else 0.0
    return {
        "upper": round(upper, 4),
        "lower": round(lower, 4),
        "mid": round(mid, 4),
        "width_pct": round(width_pct, 2),
        "apex_idx": x2,
        "bars_to_apex": int(round(x2 - x)),
    }


def parse_confirm_days(line):
    """사용자 휩쏘/판정 규칙 메모에서 종가 이탈 확정 일수(기본 2거래일, 즉시 철회 명시 시 1거래일)를 읽어요."""
    rule = f"{line.get('whipsaw_rule', '')} {shape_description(line)}"
    if any(k in rule for k in ("2거래일", "이틀 연속", "2일 연속", "1거래일 내 복귀", "다음 날 복귀")):
        return 2
    if any(k in rule for k in ("즉시 철회", "당일 종가 이탈", "1거래일 이탈", "종가 이탈 시 즉시")):
        return 1
    return 2


def compute_recent_events(line, bars, dates, max_days=5):
    """최근 5거래일 동안의 터치·돌파·이탈·휩쏘 이력을 날짜별로 요약해요."""
    n = len(bars) - 1
    start = max(1, n - max_days + 1)
    ltype = line.get("type")
    events = []
    for i in range(start, n + 1):
        b = bars[i]
        bp = bars[i - 1]
        if ltype == "triangle":
            bn = triangle_bounds_at(line, i, dates)
            bprev = triangle_bounds_at(line, i - 1, dates)
            if not bn:
                continue
            if b["close"] > bn["upper"]:
                ev = "상단 돌파" if (bprev and bp["close"] <= bprev["upper"]) else "상단 돌파 유지"
            elif b["close"] < bn["lower"]:
                ev = "하단 이탈" if (bprev and bp["close"] >= bprev["lower"]) else "하단 이탈 유지"
            elif b["high"] > bn["upper"] or b["low"] < bn["lower"] or (bprev and (bp["close"] > bprev["upper"] or bp["close"] < bprev["lower"])):
                ev = "경계 휩쏘 복귀"
            else:
                ev = "내부 수렴"
            events.append({"date": b["time"], "close": b["close"], "event": ev})
        elif ltype == "zone":
            top = max(float(line["top"]), float(line["bottom"]))
            bot = min(float(line["top"]), float(line["bottom"]))
            if b["close"] > top:
                ev = "상단 돌파" if bp["close"] <= top else "상단 위 유지"
            elif b["close"] < bot:
                ev = "하단 이탈" if bp["close"] >= bot else "하단 연속 이탈"
            elif b["low"] < bot or bp["close"] < bot:
                ev = "하단 휩쏘 복귀"
            elif b["high"] >= top:
                ev = "상단 터치"
            else:
                ev = "박스 내부"
            events.append({"date": b["time"], "close": b["close"], "event": ev})
        elif ltype in ("hline", "trend", "ray"):
            if ltype == "hline":
                lv = lv_p = float(line["price"])
            else:
                i1, i2 = idx_for_date(line["p1"]["time"], dates), idx_for_date(line["p2"]["time"], dates)
                p1, p2 = float(line["p1"]["price"]), float(line["p2"]["price"])
                lv = interp_edge_price(i1, p1, i2, p2, i, use_log=(p1 > 0 and p2 > 0))
                lv_p = interp_edge_price(i1, p1, i2, p2, i - 1, use_log=(p1 > 0 and p2 > 0))
            if bp["close"] < lv_p and b["close"] >= lv:
                ev = "상향 돌파"
            elif bp["close"] > lv_p and b["close"] <= lv:
                ev = "하향 이탈"
            elif b["low"] <= lv <= b["high"]:
                ev = "장중 터치"
            else:
                continue
            events.append({"date": b["time"], "close": b["close"], "level": round(lv, 4), "event": ev})
    return events


# ---------- 신호판(조정이 끝나 가는지) · 2026-12-12 · r34·r35 규칙 그대로 옮김 (문턱은 모두 임시값) ----------
# 예전에는 이사 때 한 번 넣은 값이 매일 복사돼 12/4부터 불빛이 멈춰 있었어요. 이제 매일 숫자로 다시 계산해요.
SIGNAL_STAGE_LABEL = {0: "대기", 1: "대기", 2: "후보를 가까이", 3: "재진입 검토", 4: "재진입 검토"}
SIGNAL_LIGHT = {"나빠지는 중": "red", "돌아섬": "green"}  # 그 밖(좋아지는 중·보통)은 노랑 (사용자 승인 12/12)


def _hist(atlas, item_id):
    it = next((x for x in (atlas or {}).get("items", []) if x.get("id") == item_id), None)
    if not it:
        return None, []
    return it, [(p["t"], float(p["v"])) for p in (it.get("history") or []) if p.get("v") is not None]


def _chg(vals, n=21):
    return (vals[-1] - vals[-1 - n]) if len(vals) > n else None


def compute_signals(macro_atlas, bars_map, market_date, ledger_doc, prev_signals=None):
    """신용·큰손·연준·주문 네 신호와 단계를 계산해요. 데이터 날짜가 기준일보다 이르면 basis_asof로 밝혀요."""
    sigs = []

    # 1) 신용: 하이일드 가산금리(FRED, % 단위) — 60일 고점 대비 bp.
    #    FRED 값이 기준일보다 이르면(보통 하루 늦음) 당일 HYG÷IEF로 판정해요 (지시서 2-2).
    #    HYG÷IEF 문턱은 가산금리 문턱을 HYG 듀레이션 약 3.7년으로 환산한 임시값(2026-12-12 사용자 승인): 30bp≈1.1%, 15bp≈0.55%, 3bp≈0.11%.
    it, h = _hist(macro_atlas, "hy_oas")
    vals = [v for _, v in h][-60:]
    oas_now = vals[-1] if vals else None
    oas_tag = f"가산금리 {oas_now:.2f}% ({h[-1][0][5:].replace('-', '/')} 기준)" if vals else "가산금리 없음"
    hyg = [b for b in (bars_map.get("HYG/IEF") or []) if (b.get("time") or "") <= market_date]
    rc = [b["close"] for b in hyg][-60:]
    use_ratio = bool(hyg) and hyg[-1]["time"] == market_date and len(rc) >= 40 and (not vals or h[-1][0] < market_date)
    if use_ratio:
        cur, lo = rc[-1], min(rc)
        ma20 = sum(rc[-20:]) / 20
        up = (cur / lo - 1) * 100
        if (oas_now is not None and oas_now >= 5.0) or up <= 0.11:
            st = "나빠지는 중"
        elif up > 1.1 and cur > ma20:
            st = "돌아섬"
        elif up > 0.55:
            st = "좋아지는 중"
        else:
            st = "보통"
        day = (rc[-1] / rc[-2] - 1) * 100 if len(rc) >= 2 else 0.0
        sigs.append({"key": "credit", "label": "신용", "state": st,
                     "sub": f"HYG/IEF {cur:.4f} ({day:+.2f}%)",
                     "note": f"60일 저점보다 {up:+.2f}% · 20일 평균 {ma20:.4f} · {oas_tag}",
                     "value": round(cur, 4), "basis_asof": hyg[-1]["time"], "basis": "HYG/IEF",
                     "rule": "당일 HYG÷IEF로 판정(임시 환산값): 돌아섬 = 60일 저점보다 1.1% 넘게 오르고 20일 평균 위 / 좋아지는 중 = 0.55% 넘게 / 나빠지는 중 = 저점에서 0.11% 안 또는 가산금리 5% 이상"})
    elif vals:
        cur, hi = vals[-1], max(vals)
        ma20 = sum(vals[-20:]) / min(20, len(vals))
        off_bp = (hi - cur) * 100
        if cur >= 5.0 or off_bp <= 3:
            st = "나빠지는 중"
        elif off_bp > 30 and cur < ma20:
            st = "돌아섬"
        elif off_bp > 15:
            st = "좋아지는 중"
        else:
            st = "보통"
        sigs.append({"key": "credit", "label": "신용", "state": st,
                     "sub": f"가산금리 {cur:.2f}%",
                     "note": f"60일 고점 {hi:.2f}%보다 {off_bp:.0f}bp 아래 · 20일 평균 {ma20:.2f}%",
                     "value": round(cur, 3), "basis_asof": h[-1][0], "basis": "HY OAS",
                     "rule": "돌아섬: 60일 고점보다 30bp 넘게 내려오고 20일 평균 아래 / 좋아지는 중: 15bp 넘게 / 나빠지는 중: 고점에서 3bp 안 또는 5% 이상"})
    else:
        sigs.append({"key": "credit", "label": "신용", "state": "자료 없음", "sub": "가산금리 없음", "note": "하이일드 가산금리·HYG/IEF를 못 받았어요", "basis_asof": None, "rule": ""})

    # 2) 큰손(수급): SMH 종가
    smh = [b for b in (bars_map.get("SMH") or []) if (b.get("time") or "") <= market_date]
    closes = [b["close"] for b in smh][-60:]
    if len(closes) >= 20:
        cur = closes[-1]
        prior = closes[:-1]
        lo_i = min(range(len(prior)), key=lambda i: prior[i])
        rebound_hi = max(prior[lo_i + 1:]) if lo_i + 1 < len(prior) else None
        if cur <= min(prior):
            st = "나빠지는 중"
        elif rebound_hi is not None and cur > rebound_hi:
            st = "돌아섬"
        else:
            st = "보통"
        sigs.append({"key": "flow", "label": "수급", "state": st,
                     "sub": f"SMH ${cur:,.2f}",
                     "note": f"60일 종가 저점 ${min(closes):,.2f}" + (f" · 저점 뒤 반등 고점 ${rebound_hi:,.2f}" if rebound_hi else ""),
                     "value": round(cur, 2), "basis_asof": smh[-1]["time"],
                     "rule": "돌아섬: 60일 저점 뒤 반등 고점을 종가로 넘음 / 나빠지는 중: 60일 종가 저점을 새로 씀"})
    else:
        sigs.append({"key": "flow", "label": "수급", "state": "자료 없음", "sub": "SMH 없음", "note": "", "basis_asof": None, "rule": ""})

    # 3) 연준(돈값): 2년물 − 3개월물
    it_g, hg = _hist(macro_atlas, "fed_gap")
    it_2, h2 = _hist(macro_atlas, "us02y")
    gv = [v for _, v in hg]
    v2 = [v for _, v in h2]
    if gv:
        gap, g1m, y1m = gv[-1], _chg(gv), _chg(v2)
        if gap <= 0.10 or (y1m is not None and y1m <= -0.25):
            st = "돌아섬"
        elif g1m is not None and g1m <= -0.10:
            st = "좋아지는 중"
        elif g1m is not None and g1m >= 0.10:
            st = "나빠지는 중"
        else:
            st = "보통"
        sigs.append({"key": "rate", "label": "돈값", "state": st,
                     "sub": f"2년물−3개월물 {gap:+.2f}%p",
                     "note": (f"한 달 {g1m:+.2f}%p" if g1m is not None else "") + (f" · 2년물 {v2[-1]:.2f}% (한 달 {y1m * 100:+.0f}bp)" if y1m is not None else ""),
                     "value": round(gap, 3), "basis_asof": hg[-1][0],
                     "rule": "돌아섬: 격차 0.10%p 이하 또는 2년물 한 달 −25bp 이하 / 좋아지는 중: 한 달 −0.10%p 이하 / 나빠지는 중: 한 달 +0.10%p 이상"})
    else:
        sigs.append({"key": "rate", "label": "돈값", "state": "자료 없음", "sub": "금리 없음", "note": "", "basis_asof": None, "rule": ""})

    # 4) 주문: 장부의 orders 가설 상태
    od = next((a for a in (ledger_doc or {}).get("active", []) if str(a.get("id", "")).upper() == "ORDERS"), None)
    ost = (od or {}).get("status") or "없음"
    st = "나빠지는 중" if any(k in ost for k in ("약화", "깨짐", "훼손", "철회")) else ("보통" if od else "자료 없음")
    sigs.append({"key": "order", "label": "주문", "state": st, "sub": f"주문 가설 '{ost}'",
                 "note": ((od or {}).get("note") or "")[:80], "basis_asof": (od or {}).get("asof"),
                 "rule": "나빠지는 중: 장부의 '주문은 아직 살아 있다(orders)' 가설이 약화·깨짐"})

    order = {"rate": 0, "credit": 1, "flow": 2, "order": 3}
    sigs.sort(key=lambda x: order.get(x["key"], 9))
    for x in sigs:
        x["light"] = SIGNAL_LIGHT.get(x["state"], "yellow")
        x["asof"] = market_date
        x["source"] = "collect.py"

    turned = sum(1 for x in sigs if x["state"] == "돌아섬")
    credit_bad = any(x["key"] == "credit" and x["state"] == "나빠지는 중" for x in sigs)
    stage = "대기" if credit_bad else SIGNAL_STAGE_LABEL.get(min(turned, 4), "대기")
    stage_doc = {"asof": market_date, "stage": stage, "turned": turned, "credit_worsening": credit_bad,
                 "rule": "돌아선 신호 0~1개 대기 · 2개 후보를 가까이 · 3개 이상 재진입 검토 · 신용이 나빠지는 중이면 무조건 대기"}

    # 변곡점: 어제와 신호 상태가 바뀐 것만 이유로 적어요 (전날 문장 재사용 없음)
    prev_by = {}
    for x in (prev_signals or []):
        if x.get("source") == "collect.py" and x.get("state"):  # 예전 고정값(이사 때 넣은 것)과는 비교 안 함
            prev_by[x.get("key")] = x["state"]
    reasons = []
    for x in sigs:
        ps = prev_by.get(x["key"])
        if ps and ps != x["state"]:
            reasons.append(f"{x['label']}: {ps} → {x['state']} ({x['sub']})")
    inflection = {"asof": market_date, "triggered": bool(reasons), "reasons": reasons, "source": "collect.py"}
    return sigs, stage_doc, inflection


# ---------- 금리 당일 값: 미 재무부 일일 국채 수익률 (FRED는 보통 하루 늦어요) ----------
TREASURY_CSV = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
                "daily-treasury-rates.csv/{y}/all?type=daily_treasury_yield_curve&field_tdr_date_value={y}&page&_format=csv")


def parse_treasury_csv(text):
    """재무부 CSV → {날짜: {'3M':..,'2Y':..,'10Y':..}}. 머리줄 이름으로 열을 찾아요."""
    import csv
    import io
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return {}
    head = [h.strip().lower() for h in rows[0]]
    def col(*names):
        for n in names:
            if n in head:
                return head.index(n)
        return None
    ci = {"date": col("date"), "3M": col("3 mo", "3 month"), "2Y": col("2 yr", "2 year"), "10Y": col("10 yr", "10 year")}
    if ci["date"] is None or ci["2Y"] is None:
        return {}
    out = {}
    for r in rows[1:]:
        try:
            d = r[ci["date"]].strip()
            if "/" in d:
                mm, dd, yy = d.split("/")
                d = f"{int(yy):04d}-{int(mm):02d}-{int(dd):02d}"
            rec = {}
            for k in ("3M", "2Y", "10Y"):
                if ci[k] is not None and r[ci[k]].strip() not in ("", "N/A"):
                    rec[k] = float(r[ci[k]])
            if rec:
                out[d] = rec
        except Exception:
            continue
    return out


def fetch_treasury_daily(market_date):
    y = int(market_date[:4])
    out = {}
    for yy in ([y - 1, y] if market_date[5:7] == "01" else [y]):
        req = urllib.request.Request(TREASURY_CSV.format(y=yy), headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
        text = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", errors="replace")
        out.update(parse_treasury_csv(text))
    return out


def merge_treasury_into_fred(fred_map, treasury, market_date):
    """FRED 마지막 날 뒤 ~ 기준일까지의 재무부 값을 DGS2·DGS10·DGS3MO·T10Y2Y 끝에 이어 붙여요."""
    added = {}
    for fid, key in (("DGS2", "2Y"), ("DGS10", "10Y"), ("DGS3MO", "3M")):
        ser = fred_map.get(fid) or []
        last = ser[-1]["t"] if ser else ""
        new = [{"t": d, "v": treasury[d][key]} for d in sorted(treasury) if last < d <= market_date and key in treasury[d]]
        if new:
            fred_map[fid] = ser + new
            added[fid] = new[-1]["t"]
    ser = fred_map.get("T10Y2Y") or []
    last = ser[-1]["t"] if ser else ""
    new = [{"t": d, "v": round(treasury[d]["10Y"] - treasury[d]["2Y"], 2)} for d in sorted(treasury)
           if last < d <= market_date and "10Y" in treasury[d] and "2Y" in treasury[d]]
    if new:
        fred_map["T10Y2Y"] = ser + new
        added["T10Y2Y"] = new[-1]["t"]
    return added


# ---------- 3단계 숫자 층 (2026-12-12) ----------
SECTOR_ETFS = ("XLK", "XLF", "XLV", "XLE", "XLI", "XLY", "XLP", "XLU", "XLB", "XLRE", "XLC", "IWM", "RSP", "SMH", "IGV")
# TradingView 섹터 → SPDR 섹터 ETF (업종 예외: 반도체 SMH, 패키지 소프트웨어 IGV)
TV_SECTOR_ETF = {
    "Technology Services": "XLK", "Electronic Technology": "XLK", "Finance": "XLF", "Health Technology": "XLV",
    "Health Services": "XLV", "Energy Minerals": "XLE", "Industrial Services": "XLI", "Producer Manufacturing": "XLI",
    "Transportation": "XLI", "Commercial Services": "XLI", "Distribution Services": "XLI", "Utilities": "XLU",
    "Non-Energy Minerals": "XLB", "Process Industries": "XLB", "Retail Trade": "XLY", "Consumer Durables": "XLY",
    "Consumer Services": "XLY", "Consumer Non-Durables": "XLP", "Communications": "XLC",
}
TV_INDUSTRY_ETF = {"Semiconductors": "SMH", "Packaged Software": "IGV"}
NON_EQUITY = {"NQ=F", "ES=F", "RTY=F", "YM=F", "HYG/IEF", "US02Y", "US03MY", "US10Y", "US30Y", "VIX", "DXY", "MOVE",
              "XCUUSD", "XAUUSD", "WTICOUSD", "BCOUSD", "BTCUSDT", "HYG", "IEF"}


def _ret(bars, market_date, n):
    bs = [b for b in (bars or []) if (b.get("time") or "") <= market_date and b.get("close")]
    if len(bs) <= n or bs[-1]["time"] != market_date:
        return None
    return (bs[-1]["close"] / bs[-1 - n]["close"] - 1) * 100


def compute_rel_perf(bars_map, market_date, sectors, ticker_meta=None):
    """종목마다 1일·5일 수익률, SPY 대비·자기 섹터 ETF 대비 초과수익, 시나리오 바구니 중앙값 (3-1)."""
    import statistics as _st
    spy = bars_map.get("SPY")
    s1, s5 = _ret(spy, market_date, 1), _ret(spy, market_date, 5)
    if s1 is None:
        return {"asof": market_date, "benchmark": "SPY", "ok": False, "why": "SPY 기준일 일봉 없음", "items": {}, "baskets": [], "etfs": []}
    basket_etf = {}
    for sec in sectors or []:
        for t in sec.get("peers") or []:
            if sec.get("etf"):
                basket_etf.setdefault(t, sec["etf"])
    meta = ticker_meta or {}
    items = {}
    for t, bars in bars_map.items():
        if t in NON_EQUITY or t == "SPY":
            continue
        r1, r5 = _ret(bars, market_date, 1), _ret(bars, market_date, 5)
        if r1 is None:
            continue
        m = meta.get(t) or {}
        etf = basket_etf.get(t) or TV_INDUSTRY_ETF.get(m.get("industry")) or TV_SECTOR_ETF.get(m.get("sector"))
        if t in SECTOR_ETFS:
            etf = None
        e1 = _ret(bars_map.get(etf), market_date, 1) if etf else None
        items[t] = {
            "r1": round(r1, 2), "r5": round(r5, 2) if r5 is not None else None,
            "ex_spy_1d": round(r1 - s1, 2), "ex_spy_5d": round(r5 - s5, 2) if (r5 is not None and s5 is not None) else None,
            "sector_etf": etf, "ex_sector_1d": round(r1 - e1, 2) if e1 is not None else None,
        }
    baskets = []
    for sec in sectors or []:
        vals = [items[t]["ex_spy_1d"] for t in sec.get("peers") or [] if t in items]
        v5 = [items[t]["ex_spy_5d"] for t in sec.get("peers") or [] if t in items and items[t]["ex_spy_5d"] is not None]
        baskets.append({"sector": sec.get("sector"), "peers": sec.get("peers"), "n": len(vals),
                        "ex_spy_1d_med": round(_st.median(vals), 2) if vals else None,
                        "ex_spy_5d_med": round(_st.median(v5), 2) if v5 else None,
                        "outperformers": [t for t in sec.get("peers") or [] if t in items and items[t]["ex_spy_1d"] > 0]})
    etfs = [{"etf": e, "r1": items[e]["r1"], "ex_spy_1d": items[e]["ex_spy_1d"]} for e in SECTOR_ETFS if e in items]
    etfs.sort(key=lambda x: x["ex_spy_1d"], reverse=True)
    return {"asof": market_date, "benchmark": "SPY", "ok": True, "spy_r1": round(s1, 2), "spy_r5": round(s5, 2) if s5 is not None else None,
            "items": items, "baskets": baskets, "etfs": etfs,
            "rule": "초과수익 = 종목 수익률 − SPY 수익률(%p). '버텼다·선방' 표현은 ex_spy_1d > 0일 때만 (4단계 C3 검사)"}


def compute_ratesens(bars_map, market_date, n=120):
    """종목별 금리 민감도 (r35 ratesens · 정보 표시만, 점수 미반영 — 사용자 12/2 원칙).
    y = 종목 1일 수익률 − SPY 1일 수익률(%), x = 2년물 1일 변화(10bp 단위), 최근 120거래일 최소제곱 기울기와 t값."""
    def closes(sym):
        return {b["time"]: b["close"] for b in (bars_map.get(sym) or []) if b.get("close") and (b.get("time") or "") <= market_date}
    spy, y2 = closes("SPY"), closes("US02Y")
    if not spy or not y2:
        return {"asof": market_date, "ok": False, "why": "SPY 또는 2년물 일봉 없음", "items": {}}
    out = {}
    for t in bars_map:
        if t in NON_EQUITY or t == "SPY" or t in SECTOR_ETFS:
            continue
        c = closes(t)
        days = sorted(set(c) & set(spy) & set(y2))[-(n + 1):]
        if len(days) < 60:
            continue
        xs, ys = [], []
        for a, b in zip(days, days[1:]):
            xs.append((y2[b] - y2[a]) * 10)  # %p → 10bp 단위
            ys.append(((c[b] / c[a]) - (spy[b] / spy[a])) * 100)
        k = len(xs)
        mx, my = sum(xs) / k, sum(ys) / k
        sxx = sum((x - mx) ** 2 for x in xs)
        if sxx <= 0:
            continue
        beta = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
        resid = [y - my - beta * (x - mx) for x, y in zip(xs, ys)]
        se = math.sqrt(sum(r * r for r in resid) / max(1, k - 2) / sxx)
        tval = beta / se if se > 0 else 0.0
        if beta <= -0.4 and tval <= -1.5:
            label = "금리 하락에 유리"
        elif tval <= -1.0:
            label = "약하게 유리(통계 약함)"
        elif tval >= 1.0:
            label = "금리 상승 때 강했음(이유 미확인)"
        else:
            label = "영향 약함"
        out[t] = {"per_10bp_pct": round(beta, 3), "t": round(tval, 2), "days": k, "label": label}
    return {"asof": market_date, "ok": True, "items": out,
            "rule": "SPY를 뺀 1일 초과수익을 2년물 10bp 변화에 회귀(120거래일). 금리 하락에 유리 = 10bp당 −0.4% 이하·t −1.5 이하 / 약하게 유리 = t −1.0 이하 / 금리 상승 때 강했음(이유 미확인) = t +1.0 이상 / 그 밖 영향 약함. 정보 표시만, 점수 미반영 (r35)"}


def _atlas_series(atlas, item_id):
    it = next((x for x in (atlas or {}).get("items", []) if x.get("id") == item_id), None)
    return [(p["t"], float(p["v"])) for p in ((it or {}).get("history") or []) if p.get("v") is not None]


def _m1(series, n=21):
    vals = [v for _, v in series]
    return (vals[-1], vals[-1 - n]) if len(vals) > n else (None, None)


def compute_slowdown(atlas):
    """경기 둔화 교차 신호 (r34, 문턱 그대로): 원유·구리 한 달 함께 −10% 이하 + 기대물가 하락 + 2년물 상승."""
    out = {}
    for key, iid in (("wti", "wti"), ("copper", "copper"), ("be10y", "be10y"), ("us02y", "us02y")):
        cur, prev = _m1(_atlas_series(atlas, iid))
        out[key] = None if cur is None else (round((cur / prev - 1) * 100, 2) if key in ("wti", "copper") else round(cur - prev, 3))
    conds = {
        "wti_1m_le_-10pct": out["wti"] is not None and out["wti"] <= -10,
        "copper_1m_le_-10pct": out["copper"] is not None and out["copper"] <= -10,
        "be10y_1m_down": out["be10y"] is not None and out["be10y"] < 0,
        "us02y_1m_up": out["us02y"] is not None and out["us02y"] > 0,
    }
    on = all(conds.values())
    return {"on": on, "label": "⚠ 경기 둔화 · 이익 하방 주의" if on else "", "chg_1m": out, "conditions": conds,
            "rule": "WTI·구리 한 달 함께 −10% 이하 + 10년 기대물가 한 달 하락 + 2년물 한 달 상승 (r34 문턱 그대로)"}


def compute_ratepeak(atlas, rate_signal_state=None):
    """금리 고점 갈래 (r35 요약 정의 · 사용자 확인 대기): 2년물 60일 고점 대비 −15bp 넘게 + 가산금리·구리 한 달 방향."""
    y2 = _atlas_series(atlas, "us02y")
    hy = _atlas_series(atlas, "hy_oas")
    cu = _atlas_series(atlas, "copper")
    vals = [v for _, v in y2][-60:]
    if not vals:
        return {"branch": "자료 없음", "fed_turn": False}
    off_bp = round((max(vals) - vals[-1]) * 100, 1)
    hy_cur, hy_prev = _m1(hy)
    cu_cur, cu_prev = _m1(cu)
    hy_bp = round((hy_cur - hy_prev) * 100, 1) if hy_cur is not None else None
    cu_pct = round((cu_cur / cu_prev - 1) * 100, 2) if cu_cur is not None else None
    if off_bp <= 15:
        branch = "금리 고점 아님"
    elif hy_bp is not None and cu_pct is not None and hy_bp < 0 and cu_pct > 0:
        branch = "좋은 고점"
    elif hy_bp is not None and cu_pct is not None and hy_bp > 0 and cu_pct < 0:
        branch = "나쁜 고점"
    else:
        branch = "섞임"
    fed_turn = rate_signal_state == "돌아섬"
    return {"branch": branch, "us02y_off_60d_high_bp": off_bp, "us02y_60d_high": round(max(vals), 3), "hy_oas_1m_bp": hy_bp, "copper_1m_pct": cu_pct,
            "fed_turn": fed_turn, "premise_alert": branch in ("좋은 고점", "나쁜 고점") or fed_turn,
            "rule": "2년물이 60일 고점보다 15bp 넘게 내려오면 고점 후보 → 가산금리 축소+구리 상승=좋은 고점, 가산금리 확대+구리 하락=나쁜 고점, 그 밖=섞임. 연준 신호 '돌아섬'도 전제 경보 (r35 정의 · 사용자 12/2 승인)"}



def box_distance(close, top, bot):
    """박스·채널·삼각형과 종가의 거리 (2026-12-12 수정).
    박스 위면 상단 기준, 아래면 하단 기준으로 % 거리를 재고, 안이면 거리 0 + 박스 안 위치(하단 0% ~ 상단 100%)를 줘요.
    (예전에는 박스 가운데 기준이라 PANW가 '상단보다 +9.51%'로 잘못 적혔어요 — 실제 상단 기준 +6.58%)"""
    try:
        top, bot, close = float(top), float(bot), float(close)
    except (TypeError, ValueError):
        return {"distance_pct": 0.0, "distance_basis": None, "box_pos_pct": None}
    if top < bot:
        top, bot = bot, top
    if close > top and top:
        return {"distance_pct": round((close / top - 1) * 100, 2), "distance_basis": "top", "box_pos_pct": None}
    if close < bot and bot:
        return {"distance_pct": round((close / bot - 1) * 100, 2), "distance_basis": "bottom", "box_pos_pct": None}
    pos = round((close - bot) / (top - bot) * 100, 1) if top > bot else 50.0
    return {"distance_pct": 0.0, "distance_basis": "inside", "box_pos_pct": pos}


def evaluate_lines_with_judge(lines_doc, bars_map, market_date=None):
    """선 판정기(scripts/line_judge.py) 단일 경로로 전체 선·묶음 판정 + 오늘의 선 + 지표 상관 계산."""
    lines = (lines_doc or {}).get("lines") or []
    verdicts, problems = line_judge.judge_all(lines, bars_map)
    line_by_id = {l.get("id"): l for l in lines if l.get("id")}

    chart_line_signals = []
    line_hits = []
    for v in verdicts:
        sig = dict(v)
        if sig.get("is_group"):
            mids = sig.get("member_ids") or []
            members = [line_by_id.get(mid) or {} for mid in mids]
            needs_rev = any(bool(m.get("needs_review")) for m in members)
            confs = [(m.get("review") or {}).get("confidence") for m in members if isinstance(m.get("review"), dict)]
            conf = "low" if "low" in confs else ("high" if "high" in confs else None)
            ln_ref = members[0] if members else {}
        else:
            ln_ref = line_by_id.get(sig.get("line_id")) or {}
            needs_rev = bool(ln_ref.get("needs_review"))
            conf = (ln_ref.get("review") or {}).get("confidence") if isinstance(ln_ref.get("review"), dict) else None
        sig["needs_review"] = needs_rev
        sig["confidence"] = conf
        if market_date:
            sig["asof"] = market_date
        chart_line_signals.append(sig)

        # 옛 장부 코드(update_ledger의 box_history·box_events) 호환용 — 글·화면에는 쓰지 않음
        tk = sig.get("ticker")
        bars = bars_map.get(tk) or []
        close_px = bars[-1]["close"] if bars else None
        bs = line_judge.legacy_box_state(sig)
        line_hits.append({
            "line_id": sig.get("line_id"),
            "ticker": tk,
            "type": "pair" if sig.get("is_group") else ln_ref.get("type"),
            "role": "convergence" if sig.get("is_group") else (ln_ref.get("legacy_role") or ln_ref.get("role")),
            "thesis_id": ln_ref.get("thesis_id") or None,
            "description": sig.get("memo") or "",
            "note": sig.get("memo") or "",
            "whipsaw_rule": ln_ref.get("whipsaw_rule", ""),
            "box_state": bs,
            "state": sig.get("state"),
            "state_ko": sig.get("state_ko"),
            "status": sig.get("state_ko"),
            "meaning": sig.get("meaning"),
            "meaning_ko": sig.get("meaning_ko"),
            "level": sig.get("level"),
            "upper": sig.get("upper"),
            "lower": sig.get("lower"),
            "distance_pct": sig.get("distance_pct"),
            "close": close_px,
            "is_group": bool(sig.get("is_group")),
            "in_group": sig.get("in_group"),
        })

    # 오늘의 선: needs_review이면서 confidence == "low"인 선은 제외하고 고름
    eligible = [s for s in chart_line_signals if not (s.get("needs_review") and s.get("confidence") == "low")]
    lines_today = line_judge.today_groups(eligible, 5)

    # 지표 선(view == "neutral")이 오늘의 선에 들면 최근 60거래일 상관 계산
    indicator_links = {}
    for grp in lines_today:
        tk = grp.get("ticker")
        if any(v.get("view") == "neutral" for v in (grp.get("verdicts") or [])):
            indicator_links[tk] = line_judge.co_move(tk, bars_map)

    futures_hits = [h for h in line_hits if h.get("ticker") in ("NQ=F", "ES=F", "RTY=F", "YM=F")]
    return {
        "chart_line_signals": chart_line_signals,
        "line_group_problems": problems,
        "lines_today": lines_today,
        "indicator_links": indicator_links,
        "line_hits": line_hits,
        "futures_line_hits": futures_hits,
    }


def merge_bars(old_bars, new_bars, max_len=520):
    """기존 520봉 시세 위에 새로 수집한 일봉을 날짜 기준으로 병합(최신 봉 갱신·추가)."""
    by_date = {b["time"]: b for b in (old_bars or []) if b.get("time")}
    for b in (new_bars or []):
        if b.get("time"):
            by_date[b["time"]] = b
    merged = [by_date[t] for t in sorted(by_date.keys())]
    return merged[-max_len:]


def bump_index_bundle_cache(version_tag=None):
    """app/index.html의 sample_bundle.js 캐시 쿼리(?v=...)를 최신 시각으로 자동 갱신해 구 캐시 노출을 방지해요."""
    if not os.path.exists(INDEX_HTML_PATH):
        return
    tag = version_tag or datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime("%Y%m%d%H%M")
    with open(INDEX_HTML_PATH, "r", encoding="utf-8") as f:
        html = f.read()
    new_html = re.sub(r'(data/sample_bundle\.js)(?:\?v=[^"]*)?', rf'\1?v={tag}', html)
    if new_html != html:
        with open(INDEX_HTML_PATH, "w", encoding="utf-8") as f:
            f.write(new_html)


def compute_ipo_metrics(bars):
    """상장 1년 미만(200일선/50일선 부재) 신규 상장주 전용 지표를 자동 계산해요."""
    if not bars or len(bars) < 2:
        return None
    closes = [float(b["close"]) for b in bars if b.get("close") is not None]
    if not closes:
        return None
    first_close = closes[0]
    last_close = closes[-1]
    post_high = max(float(b.get("high") or b["close"]) for b in bars)
    ma5 = sum(closes[-5:]) / min(5, len(closes))
    ma10 = sum(closes[-10:]) / min(10, len(closes))
    ma20 = sum(closes[-20:]) / min(20, len(closes))
    dv_slice = bars[-min(20, len(bars)):]
    avg_dv = sum(float(b["close"]) * float(b.get("volume") or 0) for b in dv_slice) / len(dv_slice)
    return {
        "ipo_date": bars[0]["time"],
        "bars_count": len(bars),
        "first_day_close": round(first_close, 2),
        "last_close": round(last_close, 2),
        "chg_from_first_day_pct": round((last_close / first_close - 1.0) * 100.0, 2) if first_close else None,
        "post_ipo_high": round(post_high, 2),
        "drawdown_from_post_ipo_high_pct": round((last_close / post_high - 1.0) * 100.0, 2) if post_high else None,
        "ma5": round(ma5, 2),
        "ma10": round(ma10, 2),
        "ma20": round(ma20, 2),
        "vs_ma5_pct": round((last_close / ma5 - 1.0) * 100.0, 2) if ma5 else None,
        "vs_ma10_pct": round((last_close / ma10 - 1.0) * 100.0, 2) if ma10 else None,
        "vs_ma20_pct": round((last_close / ma20 - 1.0) * 100.0, 2) if ma20 else None,
        "avg_daily_dollar_vol_usd_bn": round(avg_dv / 1e9, 2),
    }


def fetch_track_d_candidates(limit_rank=30, min_mcap=20_000_000_000):
    """
    트랙 D (D_IPO_VOLUME) — 사각지대 없는 대형 신규 상장 · 거래대금 최상위 주도주 동적 포착.
    특정 종목을 하드코딩하지 않고 TradingView 미국장 거래대금 상위 30위(시총 $20B 이상) 중
    ① 상장 1년 미만(SMA200 또는 SMA50 누락) 또는 ② 재무 이력 누락(매출/EPS null)으로
    기존 트랙 A/B 1차 컷에서 탈락하는 주도주를 자동 포착해요.
    """
    cols = [
        "name", "description", "sector", "industry", "close",
        "market_cap_basic", "Value.Traded", "Perf.W", "Perf.1M",
        "SMA50", "SMA200",
        "total_revenue_yoy_growth_ttm", "operating_margin_ttm",
        "earnings_per_share_diluted_yoy_growth_ttm",
    ]
    payload = {
        "markets": ["america"],
        "symbols": {"query": {"types": ["stock", "dr"]}, "tickers": []},
        "options": {"lang": "en"},
        "columns": cols,
        "filter": [
            {"left": "market_cap_basic", "operation": "greater", "right": min_mcap},
            {"left": "Value.Traded", "operation": "greater", "right": 100_000_000},
        ],
        "sort": {"sortBy": "Value.Traded", "sortOrder": "desc"},
        "range": [0, limit_rank],
    }
    req = urllib.request.Request(
        "https://scanner.tradingview.com/america/scan",
        data=json.dumps(payload).encode("utf-8"),
        headers={"User-Agent": "Mozilla/5.0", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    hits = []
    for rank, item in enumerate(data.get("data", []), 1):
        row = dict(zip(cols, item.get("d", [])))
        sym = row.get("name")
        if not sym or "." in sym:
            continue
        sma50 = row.get("SMA50")
        sma200 = row.get("SMA200")
        rev_g = row.get("total_revenue_yoy_growth_ttm")
        eps_g = row.get("earnings_per_share_diluted_yoy_growth_ttm")
        no_sma = (sma200 is None) or (sma50 is None)
        no_fin = (rev_g is None) or (eps_g is None)
        if not (no_sma or no_fin):
            continue
        reasons = []
        if no_sma:
            reasons.append("상장 1년 미만(200일/50일선 부재)")
        if no_fin:
            reasons.append("재무 이력 누락(기존 1차 컷 사각지대)")
        hits.append({
            "ticker": sym,
            "name": row.get("description") or sym,
            "sector": row.get("sector") or "Unknown",
            "industry": row.get("industry") or "Unknown",
            "track": "D_IPO_VOLUME",
            "dv_rank": rank,
            "close": round(float(row["close"]), 2) if row.get("close") is not None else None,
            "market_cap_bn": round(float(row["market_cap_basic"]) / 1e9, 1) if row.get("market_cap_basic") else None,
            "dollar_vol_bn": round(float(row["Value.Traded"]) / 1e9, 2) if row.get("Value.Traded") else None,
            "perf_1w": round(float(row["Perf.W"]), 2) if row.get("Perf.W") is not None else None,
            "perf_1m": round(float(row["Perf.1M"]), 2) if row.get("Perf.1M") is not None else None,
            "has_sma50": sma50 is not None,
            "has_sma200": sma200 is not None,
            "rev_yoy": round(float(rev_g), 1) if rev_g is not None else None,
            "op_margin": round(float(row["operating_margin_ttm"]), 1) if row.get("operating_margin_ttm") is not None else None,
            "eps_yoy": round(float(eps_g), 1) if eps_g is not None else None,
            "track_d_reason": " + ".join(reasons) + f" · 거래대금 #{rank}",
        })
    return hits


def _compact_bar_row(b, dec=2):
    return [
        b["time"],
        round(float(b["open"]), dec),
        round(float(b["high"]), dec),
        round(float(b["low"]), dec),
        round(float(b["close"]), dec),
        int(b.get("volume") or 0),
    ]


def _expand_bar_rows(rows):
    out = []
    for r in (rows or []):
        if isinstance(r, list) and len(r) >= 5:
            out.append({
                "time": str(r[0]),
                "open": float(r[1]),
                "high": float(r[2]),
                "low": float(r[3]),
                "close": float(r[4]),
                "volume": int(r[5]) if len(r) > 5 and r[5] is not None else 0,
            })
        elif isinstance(r, dict) and r.get("time"):
            out.append(r)
    return out


def sync_workbench_bars_4y(universe_map, fred_map=None, fallback_bars=None, only_missing=False, max_len=1050):
    """
    [차트 작업대] 전용 4년치 일봉 OHLCV(period='4y')를 병렬 수집해
    압축 배열 포맷({"SYM": [["YYYY-MM-DD", o, h, l, c, v], ...]})으로
    app/data/workbench_bars_4y.json에 저장해요.
    (sample_bundle.js 및 AI writer_context.json 토큰에는 0 영향)
    """
    existing_raw = load_json(WORKBENCH_4Y_PATH, {})
    if not isinstance(existing_raw, dict):
        existing_raw = {}
    existing_bars = {k: _expand_bar_rows(v) for k, v in existing_raw.items() if isinstance(v, list)}
    fb = fallback_bars or {}

    target_syms = list((universe_map or {}).keys())
    if not target_syms:
        return {"symbols": 0, "size_bytes": 0}

    # 병렬 4년치 수집 대상 (HYG/IEF는 HYG·IEF 합성, US02Y는 FRED DGS2 활용)
    need_fetch = []
    for sym in target_syms:
        if sym in SKIP_DIRECT_YF:
            continue
        if only_missing and len(existing_bars.get(sym, [])) >= 400:
            continue
        yf_sym = UNIVERSE_YF_MAP.get(sym, sym)
        need_fetch.append((yf_sym, sym))

    # HYG/IEF 합성을 위해 HYG·IEF 보장
    if "HYG/IEF" in target_syms:
        for req_s in ("HYG", "IEF"):
            if not any(k == req_s for _, k in need_fetch) and (not only_missing or len(existing_bars.get(req_s, [])) < 400):
                need_fetch.append((req_s, req_s))

    fetched = {}
    if need_fetch:
        with ThreadPoolExecutor(max_workers=8) as ex:
            futs = {ex.submit(fetch_yahoo_bars, yf_s, sym, "4y"): (yf_s, sym) for yf_s, sym in need_fetch}
            for fut in as_completed(futs):
                yf_s, sym = futs[fut]
                try:
                    bars = fut.result()
                    if bars:
                        fetched[sym] = bars
                except Exception as e:
                    print(f"[경고] 4Y 수집 실패 {yf_s}({sym}): {e}", file=sys.stderr)

    # US02Y 4년치 (FRED DGS2 CSV)
    if "US02Y" in target_syms:
        dgs2 = (fred_map or {}).get("DGS2")
        if not dgs2 and (not only_missing or len(existing_bars.get("US02Y", [])) < 400):
            try:
                dgs2 = fetch_fred_csv("DGS2")
            except Exception as e:
                print(f"[경고] 4Y FRED DGS2 수집 실패: {e}", file=sys.stderr)
        if dgs2:
            cutoff = (datetime.date.today() - datetime.timedelta(days=365 * 4 + 30)).isoformat()
            dgs2_4y = [pt for pt in dgs2 if pt["t"] >= cutoff] or dgs2[-max_len:]
            us2_bars = []
            prev_v = dgs2_4y[0]["v"]
            for pt in dgs2_4y:
                v = round(pt["v"], 3)
                o = round(prev_v, 3)
                us2_bars.append({"time": pt["t"], "open": o, "high": max(o, v), "low": min(o, v), "close": v, "volume": 0})
                prev_v = v
            fetched["US02Y"] = us2_bars

    # 심볼별 병합 (기존 4y + 신규 4y + fallback 1y)
    merged_full = {}
    for sym in target_syms:
        if sym == "HYG/IEF":
            continue
        base = existing_bars.get(sym) or fb.get(sym) or []
        nb = fetched.get(sym) or []
        # IGV 등 비정상 구시세 교체 방지: 4y 전체를 정상 수집했으면 우선 사용
        if nb and len(nb) >= max(10, len(base) // 2):
            merged = merge_bars(base, nb, max_len=max_len)
        elif nb:
            merged = merge_bars(base, nb, max_len=max_len)
        else:
            merged = base[-max_len:]
        if merged:
            if sym in YIELD_SPIKE_SYMS:
                fred_key = {"US02Y": "DGS2", "US10Y": "DGS10", "US03MY": "DGS3MO"}.get(sym)
                merged = sanitize_yield_spikes(merged, sym, fred_series=(fred_map or {}).get(fred_key) if fred_key else None)
            merged_full[sym] = merged

    # HYG/IEF 4년치 합성
    if "HYG/IEF" in target_syms:
        hyg_b = merged_full.get("HYG") or fetched.get("HYG") or existing_bars.get("HYG") or []
        ief_b = merged_full.get("IEF") or fetched.get("IEF") or existing_bars.get("IEF") or []
        if hyg_b and ief_b:
            hb = {b["time"]: b for b in hyg_b}
            ib = {b["time"]: b for b in ief_b}
            ratio_bars = [
                {
                    "time": t,
                    "open": round(hb[t]["open"] / ib[t]["open"], 4),
                    "high": round(hb[t]["high"] / max(ib[t]["low"], 1e-6), 4),
                    "low": round(hb[t]["low"] / max(ib[t]["high"], 1e-6), 4),
                    "close": round(hb[t]["close"] / ib[t]["close"], 4),
                    "volume": hb[t]["volume"],
                }
                for t in sorted(set(hb) & set(ib))
                if ib[t]["close"] > 0 and ib[t]["open"] > 0
            ]
            if ratio_bars:
                merged_full["HYG/IEF"] = ratio_bars[-max_len:]
        elif existing_bars.get("HYG/IEF") or fb.get("HYG/IEF"):
            merged_full["HYG/IEF"] = (existing_bars.get("HYG/IEF") or fb.get("HYG/IEF"))[-max_len:]

    # 압축 배열 직렬화
    compact = {}
    for sym in target_syms:
        bs = merged_full.get(sym)
        if not bs:
            continue
        dec = int((universe_map.get(sym) or {}).get("dec", 2))
        dec = max(2, min(4, dec))
        compact[sym] = [_compact_bar_row(b, dec=dec) for b in bs[-max_len:]]

    os.makedirs(os.path.dirname(WORKBENCH_4Y_PATH), exist_ok=True)
    with open(WORKBENCH_4Y_PATH, "w", encoding="utf-8") as f:
        json.dump(compact, f, ensure_ascii=False, separators=(",", ":"))
    size_bytes = os.path.getsize(WORKBENCH_4Y_PATH)
    lens = [len(v) for v in compact.values()]
    return {
        "symbols": len(compact),
        "size_bytes": size_bytes,
        "min_bars": min(lens) if lens else 0,
        "max_bars": max(lens) if lens else 0,
    }


ETF_FUND_SYMBOLS = {
    "IGV", "SMH", "SPY", "QQQ", "IWM", "RSP", "HYG", "IEF",
    "XLK", "XLF", "XLV", "XLE", "XLI", "XLU", "XLP", "XLY", "XLB", "XLRE", "XLC",
}
LEGACY_DEFAULT_ASOF = "2026-12-04"  # 12/4 이관·초기 수집 이후 갱신 기록이 없던 구버전 칸의 보수적 기준일


def refresh_daily_fundamentals(existing_fds, bars_map, market_date, tv_by_sym=None, force_outage_tickers=None):
    """유니버스 전 종목의 데일리 점수 칸(ev·eps_accel·e0·e1·er_date)을 매일 동일 출처(tv_scan)로
    다시 계산하고 칸별 asof(field_asof)를 기록해요.
    - 실적 자료를 못 받은 종목은 직전 계산값을 유지하되 asof / field_asof를 갱신하지 않아요.
    - 기존 4분기 실적 배열(periods·revenue·op_margin·fcf)과 liquidity_ok는 보존해요.
    반환: (updated_fds, summary_dict)."""
    existing_fds = existing_fds or {}
    bars_map = bars_map or {}
    tv_by_sym = tv_by_sym or {}
    outage_set = {str(x).strip().upper() for x in (force_outage_tickers or []) if str(x).strip()}

    updated = {}
    refreshed_tks = []
    fallback_tks = []
    etf_tks = []

    for sym in sorted(existing_fds.keys()):
        prev = dict(existing_fds.get(sym) or {})
        prev_fa = dict(prev.get("field_asof") or {})
        prev_asof = prev.get("asof") or LEGACY_DEFAULT_ASOF

        bs = [b for b in (bars_map.get(sym) or []) if (b.get("time") or "")[:10] <= market_date and b.get("close") is not None]
        bar_asof = (bs[-1]["time"][:10] if bs else prev_fa.get("rs1m") or prev_asof)

        if sym in ETF_FUND_SYMBOLS:
            prev["is_etf"] = True
            prev["field_asof"] = {
                "rs1m": bar_asof,
                "trend": bar_asof,
            }
            prev["asof"] = bar_asof
            prev["score_source"] = "etf_price_only"
            prev["fundamentals_stale"] = False
            updated[sym] = prev
            etf_tks.append(sym)
            continue

        tv_row = None if (sym.upper() in outage_set) else tv_by_sym.get(sym.upper())
        calc = tv_scan.compute_score_fields_from_tv(tv_row) if tv_row is not None else None

        if calc is not None:
            prev["ev"] = calc["ev"]
            prev["eps_accel"] = calc["eps_accel"]
            if calc["e0"] is not None:
                prev["e0"] = calc["e0"]
            if calc["e1"] is not None:
                prev["e1"] = calc["e1"]
            if calc["er_date"] is not None:
                prev["er_date"] = calc["er_date"]
            prev["rev_yoy_ttm"] = calc["rev_yoy_ttm"]
            prev["op_margin_ttm"] = calc["op_margin_ttm"]
            prev["fcf_ttm_b"] = calc["fcf_ttm_b"]
            prev["eps_yoy_ttm"] = calc["eps_yoy_ttm"]
            if bs:
                closes = [float(b["close"]) for b in bs]
                prev["close"] = round(closes[-1], 2)
                prev["high52"] = round(max(float(b.get("high") or b["close"]) for b in bs[-252:]), 2)
                prev["low52"] = round(min(float(b.get("low") or b["close"]) for b in bs[-252:]), 2)
                prev["ma200"] = round(sum(closes[-200:]) / min(200, len(closes)), 2)
            prev["asof"] = market_date
            prev["field_asof"] = {
                "ev": market_date,
                "eps_accel": market_date,
                "e0": market_date if calc["e0"] is not None else prev_fa.get("e0", prev_asof),
                "e1": market_date if calc["e1"] is not None else prev_fa.get("e1", prev_asof),
                "rs1m": bar_asof,
                "trend": bar_asof,
            }
            prev["score_source"] = "daily_tv_scan"
            prev["fundamentals_stale"] = False
            updated[sym] = prev
            refreshed_tks.append(sym)
        else:
            # 실적 자료 미수신: 직전 계산값을 유지하되 asof / field_asof(실적 칸)는 절대 바꾸지 않아요.
            prev["asof"] = prev_asof
            prev["field_asof"] = {
                "ev": prev_fa.get("ev") or prev_asof,
                "eps_accel": prev_fa.get("eps_accel") or prev_asof,
                "e0": prev_fa.get("e0") or prev_asof,
                "e1": prev_fa.get("e1") or prev_asof,
                "rs1m": bar_asof,
                "trend": bar_asof,
            }
            prev["score_source"] = "prev_fallback"
            prev["fundamentals_stale"] = True
            updated[sym] = prev
            fallback_tks.append(sym)

    summary = {
        "market_date": market_date,
        "total": len(updated),
        "refreshed": len(refreshed_tks),
        "fallback": len(fallback_tks),
        "etf": len(etf_tks),
        "fallback_tickers": fallback_tks,
    }
    return updated, summary


def sync_bundle_facts(macro_atlas, line_hits=None, futures_hits=None, market_date=None, report_date=None, futures_regime=None, yf_bars=None, replace_syms=None, track_d=None, ipo_metrics=None, chart_line_signals=None, fundamentals=None, line_group_problems=None, lines_today=None, indicator_links=None, extra_uni_meta=None):
    """app/data/sample_bundle.js의 FACTS_STATIC(날짜·macro_atlas·line_hits·fundamentals)와 최신 시세(BARS)를 동기화해요."""
    if not os.path.exists(BUNDLE_PATH):
        return
    raw = open(BUNDLE_PATH, "r", encoding="utf-8").read()
    prefix, body = raw.split("window.CR_SAMPLE = ", 1)
    bundle = json.loads(body.rstrip().rstrip(";"))
    if macro_atlas:
        bundle["FACTS_STATIC"]["macro_atlas"] = macro_atlas
    if fundamentals:
        bundle["FACTS_STATIC"]["fundamentals"] = fundamentals
    if line_hits is not None:
        bundle["FACTS_STATIC"]["line_hits"] = line_hits
    if futures_hits is not None:
        bundle["FACTS_STATIC"]["futures_line_hits"] = futures_hits
    if futures_regime is not None:
        bundle["FACTS_STATIC"]["futures_regime"] = futures_regime
    if track_d is not None:
        bundle["FACTS_STATIC"]["track_d_candidates"] = track_d
    if ipo_metrics is not None:
        bundle["FACTS_STATIC"]["ipo_metrics"] = ipo_metrics
    if chart_line_signals is not None:
        bundle["FACTS_STATIC"]["chart_line_signals"] = chart_line_signals
    if line_group_problems is not None:
        bundle["FACTS_STATIC"]["line_group_problems"] = line_group_problems
    if lines_today is not None:
        bundle["FACTS_STATIC"]["lines_today"] = lines_today
    if indicator_links is not None:
        bundle["FACTS_STATIC"]["indicator_links"] = indicator_links
    gs_path = os.path.join(DATA_DIR, "line_group_suggestions.json")
    if os.path.exists(gs_path):
        gs_doc = load_json(gs_path, {})
        if isinstance(gs_doc, dict) and isinstance(gs_doc.get("group_suggestions"), list):
            bundle["LINE_GROUP_SUGGESTIONS"] = gs_doc["group_suggestions"]
    lines_file_doc = load_json(os.path.join(DATA_DIR, "lines.json"), None)
    if isinstance(lines_file_doc, dict) and isinstance(lines_file_doc.get("lines"), list):
        bundle["DEFAULT_LINES"] = lines_file_doc
    if market_date:
        bundle["FACTS_STATIC"]["market_date"] = market_date
        bundle["END"] = market_date
    if report_date:
        bundle["FACTS_STATIC"]["date"] = report_date
    if yf_bars:
        uni = bundle.get("UNIVERSE", {})
        bars_dict = bundle.setdefault("BARS", {})
        rep = set(replace_syms or [])
        extra_meta = extra_uni_meta or {}
        pruned_set = {
            str(x.get("symbol", "")).upper()
            for x in ((bundle.get("LEDGER") or {}).get("stock_role_judgments") or [])
            if x.get("role_verdict") == "PRUNE"
        }
        for sym, nb in yf_bars.items():
            if not nb:
                continue
            if sym in uni:
                if sym in rep:
                    bars_dict[sym] = nb[-260:]
                    if sym == "IGV":
                        uni["IGV"]["name"] = "소프트웨어 ETF (IGV)"
                else:
                    bars_dict[sym] = merge_bars(bars_dict.get(sym, []), nb, max_len=260)
                if sym in YIELD_SPIKE_SYMS:
                    bars_dict[sym] = sanitize_yield_spikes(bars_dict[sym], sym)
                if sym in extra_meta:
                    for fk in ("line_only", "reference"):
                        if extra_meta[sym].get(fk):
                            uni[sym][fk] = True
            elif sym in extra_meta:
                bars_dict[sym] = merge_bars(bars_dict.get(sym, []), nb, max_len=260)
                uni[sym] = dict(extra_meta[sym])
            elif track_d and sym not in pruned_set and any(td["ticker"] == sym for td in track_d):
                td_item = next(td for td in track_d if td["ticker"] == sym)
                bars_dict[sym] = merge_bars(bars_dict.get(sym, []), nb, max_len=260)
                uni[sym] = {
                    "name": td_item.get("name") or sym,
                    "group": "트랙 D · 대형 IPO 온도계",
                    "badge": "트랙 D",
                    "unit": "$",
                    "dec": 2,
                }
        if market_date:
            # 예전 실행이 남긴 '기준일 뒤' 봉(선물 새벽 봉 등)을 화면 묶음에서도 지워요.
            for sym in list(bars_dict.keys()):
                bars_dict[sym] = [b for b in bars_dict[sym] if (b.get("time") or "")[:10] <= market_date]
        ref_bars = bars_dict.get("ES=F") or bars_dict.get("NQ=F")
        if ref_bars:
            bundle["DATES"] = [b["time"] for b in ref_bars]
    with open(BUNDLE_PATH, "w", encoding="utf-8") as f:
        f.write(prefix + "window.CR_SAMPLE = ")
        json.dump(bundle, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\n")
    bump_index_bundle_cache()


def main():
    parser = argparse.ArgumentParser(description="Curve Report v2.2 1단계 수집·계산관")
    parser.add_argument("--offline", action="store_true", help="외부 수집 없이 로컬 번들로 선 판정만 계산")
    parser.add_argument("--workbench-4y-only", action="store_true", help="차트 작업대 4년치 일봉(workbench_bars_4y.json)만 갱신")
    parser.add_argument("--asof", default=None, help="재현 모드: 이 날짜(YYYY-MM-DD) 미국장 마감 기준으로 다시 계산해 out/replay_<날짜>/에만 저장 (data/·app/은 건드리지 않음)")
    parser.add_argument("--allow-same-date", action="store_true", help="새 미국장 마감이 없어도(휴장 등) 같은 기준일로 다시 계산 — 사용자가 직접 지시할 때만")
    parser.add_argument("--replay-scorefix", action="store_true", help="데일리 점수 칸 재계산 미리보기 전용: data/·app/은 건드리지 않고 out/replay_scorefix/에만 저장")
    parser.add_argument("--simulate-fund-outage", default="", help="시험용: 실적 자료 미수신을 흉내 낼 종목 목록(쉼표 구분, 예: PANW,APP 또는 ALL)")
    args = parser.parse_args()
    if args.asof:
        try:
            datetime.date.fromisoformat(args.asof)
        except ValueError:
            sys.exit(f"[중단] --asof 날짜 형식이 잘못됐어요: {args.asof} (예: 2026-12-10)")
        if args.offline or args.workbench_4y_only:
            sys.exit("[중단] --asof는 --offline·--workbench-4y-only와 함께 쓸 수 없어요.")

    lines_doc = load_json(os.path.join(DATA_DIR, "lines.json"), {"lines": []})
    facts = load_json(os.path.join(DATA_DIR, "facts.json"), {})
    prev_market_date = facts.get("market_date")
    prev_report_date = facts.get("date")
    kst_today = kst_today_iso()
    market_date = None
    futures_snapshot = {}

    bundle_bars = {}
    bundle_uni = {}
    bundle_fds = {}
    bundle_sectors = []
    bundle_atlas = None
    if os.path.exists(BUNDLE_PATH):
        raw = open(BUNDLE_PATH, "r", encoding="utf-8").read()
        bundle = json.loads(raw.split("window.CR_SAMPLE = ", 1)[1].rstrip().rstrip(";"))
        bundle_bars = bundle.get("BARS", {})
        bundle_uni = bundle.get("UNIVERSE", {})
        bundle_fds = (bundle.get("FACTS_STATIC") or {}).get("fundamentals") or {}
        bundle_sectors = (bundle.get("FACTS_STATIC") or {}).get("sectors") or []
        bundle_atlas = bundle.get("FACTS_STATIC", {}).get("macro_atlas")

    if args.workbench_4y_only:
        wb_info = sync_workbench_bars_4y(bundle_uni, fallback_bars=bundle_bars, only_missing=False)
        print(
            f"WORKBENCH 4Y OK: {wb_info['symbols']}종 | {wb_info['size_bytes']/1024/1024:.2f} MB "
            f"({wb_info['size_bytes']:,} bytes) | bars={wb_info['min_bars']}~{wb_info['max_bars']}"
        )
        return

    replace_syms = set()
    track_d_candidates = []
    extra_uni_meta = {}
    if args.offline or args.replay_scorefix:
        # 오프라인·미리보기 모드는 새 시세를 받지 않고 현재 기준일의 일봉을 그대로 쓰되,
        # --replay-scorefix는 실시간 스캐너로 전 종목 점수 칸만 새로 계산해 out/replay_scorefix/에만 저장해요.
        market_date = prev_market_date
        if not market_date:
            sys.exit("[중단] data/facts.json에 market_date가 없어요.")
        bars_map = {sym: cut_bars(bs, market_date)[0] for sym, bs in bundle_bars.items()}
        macro_atlas = facts.get("macro_atlas") or bundle_atlas
        yf_map = {}
        track_d_candidates = facts.get("track_d_candidates") or []
    else:
        if args.asof:
            # 트랙 D는 '지금' 거래대금 순위라 과거 날짜로 되돌릴 수 없어요 → 재현 모드에선 건너뜀.
            track_d_candidates = []
            print("[재현] 트랙 D 스캐너는 실시간 자료라 재현 불가 → 건너뛰어요.")
        else:
            try:
                track_d_candidates = fetch_track_d_candidates(limit_rank=30, min_mcap=20_000_000_000)
            except Exception as e:
                print(f"[경고] 트랙 D 스캐너 조회 실패: {e}", file=sys.stderr)
                track_d_candidates = facts.get("track_d_candidates") or []

        fred_map = {}
        with ThreadPoolExecutor(max_workers=6) as ex:
            futs = {ex.submit(fetch_fred_csv, fid): fid for fid in FRED_SERIES}
            for fut in as_completed(futs):
                fid = futs[fut]
                try:
                    fred_map[fid] = fut.result()
                except Exception as e:
                    print(f"[경고] FRED {fid} 수집 실패: {e}", file=sys.stderr)

        # 1) 핵심 거시·선물 + 2) UNIVERSE 전 종목 + 3) 트랙 D 포착 주도주 + 4) 선 전용/업종 참고 시세(깔때기 밖)
        regular_uni_keys = {
            k for k, m in bundle_uni.items()
            if not (isinstance(m, dict) and (m.get("line_only") or m.get("reference")))
        }
        extra_uni_meta = {}
        for etf_sym, etf_name in SECTOR_REFERENCE_ETFS.items():
            if etf_sym not in regular_uni_keys:
                extra_uni_meta[etf_sym] = {
                    "name": etf_name,
                    "group": "업종 참고 ETF",
                    "unit": "$",
                    "dec": 2,
                    "reference": True,
                }
        line_only_tickers = [
            tk for tk in sorted({l.get("ticker") for l in lines_doc.get("lines", []) if l.get("ticker")})
            if tk not in regular_uni_keys and tk not in SKIP_DIRECT_YF and tk not in SECTOR_REFERENCE_ETFS
        ][:MAX_LINE_ONLY_TICKERS]
        for tk in line_only_tickers:
            extra_uni_meta[tk] = {
                "name": tk,
                "group": "선 전용 시세",
                "unit": "$",
                "dec": 2,
                "line_only": True,
            }

        fetch_plan = []  # (yf_sym, key, period)
        planned_keys = set()
        for yf_sym, key in CORE_YF_SYMBOLS:
            period = "2y" if (key == "IGV" and (bundle_bars.get("IGV") or [{}])[-1].get("close", 0) > 180) else "1y"
            if key == "IGV" and period == "2y":
                replace_syms.add("IGV")
            fetch_plan.append((yf_sym, key, period))
            planned_keys.add(key)

        for sym in list(bundle_uni.keys()) + [td["ticker"] for td in track_d_candidates] + line_only_tickers:
            if sym in planned_keys or sym in SKIP_DIRECT_YF:
                continue
            yf_sym = UNIVERSE_YF_MAP.get(sym, sym)
            period = "1mo" if len(bundle_bars.get(sym, [])) >= 200 else "2y"
            fetch_plan.append((yf_sym, sym, period))
            planned_keys.add(sym)

        yf_map = {}
        with ThreadPoolExecutor(max_workers=8) as ex:
            futs = {ex.submit(fetch_yahoo_bars, yf_s, k, rng): (yf_s, k) for yf_s, k, rng in fetch_plan}
            for fut in as_completed(futs):
                yf_s, k = futs[fut]
                try:
                    bars = fut.result()
                    if bars:
                        yf_map[k] = bars
                except Exception as e:
                    print(f"[경고] Yahoo {yf_s}({k}) 수집 실패: {e}", file=sys.stderr)

        # ---- 기준일 결정: 주식 ETF의 마지막 '완성된' 일봉 (선물·원자재·코인 날짜는 보지 않음) ----
        now_et = us_eastern_now()
        if args.asof:
            market_date = args.asof
            has_session = any(
                any((b.get("time") or "")[:10] == market_date for b in (yf_map.get(s) or bundle_bars.get(s) or []))
                for s in SESSION_REF_SYMS
            )
            if not has_session:
                sys.exit(f"[중단] {market_date}에는 미국 주식 ETF 일봉이 없어요(휴장일이거나 수집 실패).")
            ref_sym = "asof"
        else:
            ref_map = {s: (yf_map.get(s) or bundle_bars.get(s)) for s in SESSION_REF_SYMS}
            market_date, ref_sym = resolve_market_date(ref_map, now_et)
            if not market_date:
                sys.exit("[중단] 기준일을 정할 주식 ETF 시세(SPY·RSP·SMH·IGV·XLY·XLP)를 하나도 못 받았어요.")
            if prev_market_date:
                if market_date < prev_market_date:
                    sys.exit(f"[중단] 새 기준일({market_date})이 직전 기준일({prev_market_date})보다 일러요. "
                             f"시세 수집이 덜 됐을 수 있어요 — 아무것도 저장하지 않았어요.")
                if market_date == prev_market_date and (prev_report_date or "") < kst_today and not args.allow_same_date:
                    print(f"[건너뜀] 직전 실행({prev_report_date}) 뒤 새 미국장 마감이 없어요(기준일 {market_date} 그대로 · 휴장일 등). "
                          f"같은 날짜 리포트를 덮어쓰지 않도록 아무것도 저장하지 않았어요.")
                    sys.exit(3)
        print(f"[기준일] {market_date} (근거: {ref_sym}, 지금 미국 동부 {now_et:%Y-%m-%d %H:%M})")

        # ---- 모든 시리즈를 기준일에서 자름 · 기준일 뒤 선물 봉은 참고용 스냅샷으로만 따로 둠 ----
        for src in (yf_map, bundle_bars):
            for sym in list(src.keys()):
                kept, dropped = cut_bars(src[sym], market_date)
                src[sym] = kept
                if sym in FUTURES_SYMS and dropped and sym not in futures_snapshot:
                    last = dropped[-1]
                    futures_snapshot[sym] = {
                        "time": last.get("time"), "close": last.get("close"),
                        "high": last.get("high"), "low": last.get("low"),
                    }
        for fid in list(fred_map.keys()):
            fred_map[fid] = cut_points(fred_map[fid], market_date)

        # ---- 금리 당일 값: FRED가 하루 늦으면 재무부 일일 수익률로 기준일까지 채움 (실패해도 계속, 꼬리표로 표시됨) ----
        try:
            added = merge_treasury_into_fred(fred_map, fetch_treasury_daily(market_date), market_date)
            print(f"[금리] 재무부 당일 값 보강: {added if added else '없음(FRED가 이미 기준일까지 있음 또는 재무부 미발표)'}")
        except Exception as e:
            print(f"[경고] 재무부 일일 수익률 수집 실패 — FRED 값에 '(전날 값)' 꼬리표로 진행: {e}", file=sys.stderr)

        # HYG/IEF 일봉 합성
        if "HYG" in yf_map and "IEF" in yf_map:
            hb = {b["time"]: b for b in yf_map["HYG"]}
            ib = {b["time"]: b for b in yf_map["IEF"]}
            yf_map["HYG/IEF"] = [
                {"time": t, "open": round(hb[t]["open"]/ib[t]["open"], 4), "high": round(hb[t]["high"]/max(ib[t]["low"], 1e-6), 4),
                 "low": round(hb[t]["low"]/max(ib[t]["high"], 1e-6), 4), "close": round(hb[t]["close"]/ib[t]["close"], 4), "volume": hb[t]["volume"]}
                for t in sorted(set(hb) & set(ib)) if ib[t]["close"] > 0 and ib[t]["open"] > 0
            ]

        # US02Y 일봉을 FRED DGS2 최신값으로 보강 (tail 직전 거래일 종가로 open 초기화 — 1976년 dgs2[0] 7.26% 오염 원천 차단)
        dgs2 = fred_map.get("DGS2") or []
        if dgs2:
            us2_bars = []
            tail = dgs2[-30:]
            prev_v = dgs2[-31]["v"] if len(dgs2) > 30 else tail[0]["v"]
            for pt in tail:
                v = round(pt["v"], 3)
                o = round(prev_v, 3)
                us2_bars.append({"time": pt["t"], "open": o, "high": max(o, v), "low": min(o, v), "close": v, "volume": 0})
                prev_v = v
            yf_map["US02Y"] = sanitize_yield_spikes(us2_bars, "US02Y", fred_series=dgs2)

        macro_atlas = build_macro_atlas(fred_map, yf_map)
        # FRED 일시 장애·주말 점검으로 일부 지표가 빠진 경우 직전 정상 지표로 보강해 16/16 유지
        prev_atlas = None if args.asof else (facts.get("macro_atlas") or bundle_atlas)  # 재현 모드에선 미래 값이 섞이지 않게 보강 안 함
        if prev_atlas and macro_atlas and macro_atlas.get("count", 0) < 16:
            new_by_id = {it["id"]: it for it in (macro_atlas.get("items") or []) if it.get("id")}
            merged_items = []
            for pit in (prev_atlas.get("items") or []):
                pid = pit.get("id")
                if pid not in new_by_id and (pit.get("asof") or "") > market_date:
                    continue  # 기준일보다 늦은 날짜의 옛 값은 보강에 쓰지 않음
                merged_items.append(new_by_id.get(pid, pit))
            for nit in (macro_atlas.get("items") or []):
                if nit.get("id") and not any(x.get("id") == nit["id"] for x in merged_items):
                    merged_items.append(nit)
            macro_atlas = {
                "asof": max((x.get("asof", "") for x in merged_items), default=macro_atlas.get("asof", "")),
                "count": len(merged_items),
                "items": merged_items,
            }
        # 지표마다 실제 날짜가 기준일보다 이르면(FRED는 보통 하루 늦음) '전날 값' 꼬리표를 달아요.
        if macro_atlas:
            macro_atlas["market_date"] = market_date
            for it in macro_atlas.get("items") or []:
                ia = (it.get("asof") or "")[:10]
                it["is_stale"] = bool(ia) and ia < market_date
                it["asof_tag"] = f"({ia[5:7]}/{ia[8:10]} 기준)" if it["is_stale"] else ""
        # 개별 종목 차트 선까지 모두 5상태 판독할 수 있도록 번들 시세 위에 전 종목 실시간 시세를 병합
        bars_map = {**bundle_bars}
        for sym, nb in yf_map.items():
            if nb:
                merged_b = nb[-520:] if sym in replace_syms else merge_bars(bundle_bars.get(sym, []), nb, max_len=520)
                if sym in YIELD_SPIKE_SYMS:
                    fred_key = {"US02Y": "DGS2", "US10Y": "DGS10", "US03MY": "DGS3MO"}.get(sym)
                    merged_b = sanitize_yield_spikes(merged_b, sym, fred_series=fred_map.get(fred_key) if fred_key else None)
                bars_map[sym] = merged_b

    # 선물 요약 + 사용자 선 5상태 정밀 판정
    futures_summary = {}
    for sym in ("NQ=F", "ES=F", "RTY=F", "YM=F"):
        bars = bars_map.get(sym)
        if bars and len(bars) >= 2:
            c = [b["close"] for b in bars]
            futures_summary[sym] = {
                "asof": bars[-1]["time"], "close": round(c[-1], 2),
                "chg_1d_pct": round((c[-1] / c[-2] - 1) * 100, 2),
                "ma20": round(sum(c[-20:]) / min(20, len(c)), 2),
                "ma200": round(sum(c[-200:]) / min(200, len(c)), 2),
                "above_200d": c[-1] > (sum(c[-200:]) / min(200, len(c))),
            }

    # 신호판·단계·변곡점을 매일 다시 계산 (예전 값 복사 금지)
    ledger_now = load_json(os.path.join(DATA_DIR, "ledger.json"), {})
    signals, signal_stage, inflection = compute_signals(macro_atlas, bars_map, market_date, ledger_now, prev_signals=facts.get("signals"))

    # 3-2 업종 스캔(거래대금 가중 1일 등락률) + 전 종목 점수 칸(ev·eps_accel·e0·e1·er_date) 매일 동일 경로 재계산
    ticker_sectors = dict(facts.get("ticker_sectors") or {})
    tv_score_map = {}
    if args.offline or args.asof:
        industry_flow = {"asof": market_date, "skipped": "재현·오프라인 실행이라 실시간 스캐너를 쓰지 않았어요"}
    else:
        try:
            scan_rows, scan_at = tv_scan.scan_rows(extra_cols=tv_scan.DAILY_COLS)
            fresh = tv_scan.freshness_check(scan_rows, bars_map, market_date)
            industry_flow = {"asof": market_date, "fetched_at_utc": scan_at, **tv_scan.aggregate_daily(scan_rows), "freshness": fresh,
                             "stale": fresh["stale"], "note": "stale이면 그날 사건의 근거로 쓰지 않아요"}
            for r in scan_rows:
                sym_n = str(r.get("name") or "").upper()
                if sym_n:
                    tv_score_map[sym_n] = r
                if r.get("name") in bars_map:
                    ticker_sectors[r["name"]] = {"sector": r.get("sector"), "industry": r.get("industry")}
            # 사각지대 장부(scripts/missed.py)가 같은 날 스캐너 원자료를 재사용할 수 있게 out/(gitignore)에 캐시해요.
            try:
                _cache_p = os.path.join(ROOT, "out", "tv_scan_daily_cache.json")
                os.makedirs(os.path.dirname(_cache_p), exist_ok=True)
                save_json(_cache_p, {"market_date": market_date, "fetched_at_utc": scan_at, "freshness": fresh, "rows": scan_rows})
            except Exception:
                pass
        except Exception as e:
            print(f"[경고] 업종 스캔 실패: {e}", file=sys.stderr)
            industry_flow = {"asof": market_date, "skipped": f"스캐너 조회 실패: {e}"}
        # 유니버스 전 종목(상위 600 밖 종목 포함)의 점수 칸을 1회 요청으로 보강 조회
        try:
            eq_targets = [s for s in bundle_fds.keys() if s not in ETF_FUND_SYMBOLS]
            tv_uni_map, _ = tv_scan.scan_tickers(eq_targets)
            tv_score_map.update(tv_uni_map)
        except Exception as e:
            print(f"[경고] 유니버스 실적 스캔 실패 (직전 값 유지 · asof 미갱신): {e}", file=sys.stderr)

    # 전 종목 점수 칸 재계산 (오프라인·실패 종목은 직전 값 유지 + asof 미갱신)
    outage_arg = (args.simulate_fund_outage or "").strip()
    if outage_arg.upper() == "ALL":
        outage_tks = list(bundle_fds.keys())
    else:
        outage_tks = [x.strip().upper() for x in outage_arg.split(",") if x.strip()]
    prev_fds_base = facts.get("fundamentals") or bundle_fds
    updated_fds, fds_summary = refresh_daily_fundamentals(
        prev_fds_base,
        bars_map,
        market_date,
        tv_by_sym=None if (args.offline or args.asof) else tv_score_map,
        force_outage_tickers=outage_tks,
    )
    # 3-1 상대수익 · 3-3 경기 둔화 · 3-4 금리 고점 갈래
    rel_perf = compute_rel_perf(bars_map, market_date, facts.get("sectors") or [], ticker_sectors)
    if args.replay_scorefix and (not rel_perf.get("ok")) and (facts.get("rel_perf") or {}).get("ok"):
        rel_perf = facts["rel_perf"]
    slowdown = compute_slowdown(macro_atlas)
    ratepeak = compute_ratepeak(macro_atlas, next((x["state"] for x in signals if x["key"] == "rate"), None))
    ratesens = compute_ratesens(bars_map, market_date)

    # 업종 계층 지도(2026-12-14 · peer_basket v2 · scripts/decompose.py): 층별 몫·갈라진 층·꼬리표 갈림.
    # 지도 종목 시세는 전용 사본(_tx_bars)에만 넣는다(관심종목·점수·funnel·묶음 시세는 그대로). 실패하면 동인 판독은 예전처럼 ETF와 비교해요.
    split_today, _tx_peer_ref, _tx_bars, _tx_doc = None, None, dict(bars_map), None
    try:
        import decompose as _dc
        _tx_doc = _dc.load_taxonomy()
        if _tx_doc:
            _tx_need = [t for t in _dc.needed_tickers(_tx_doc) if t not in _tx_bars or len(_tx_bars.get(t) or []) < 700]
            if not args.offline and _tx_need:
                def _tx_fetch(_t):
                    return _t, fetch_yahoo_bars(UNIVERSE_YF_MAP.get(_t, _t.replace(".", "-")), _t, "5y")
                with ThreadPoolExecutor(max_workers=8) as _ex:
                    for _t, _nb in _ex.map(lambda x: _tx_fetch(x), _tx_need):
                        if _nb:
                            _tx_bars[_t] = cut_bars(_nb, market_date)[0]
            _tx_baskets = sorted({m for l in ((_dc.load_json(os.path.join(DATA_DIR, "quarterly", f"{_tx_doc.get('quarter')}_drivers.json"), {}) or {}).get("legs") or []) for m in (l.get("members") or [])})
            split_today = _dc.split_today(_tx_doc, _tx_bars, market_date, baskets=_tx_baskets)
            _tx_peer_ref = _dc.peer_ref_for_pullbacks(_tx_doc, _tx_bars, market_date, list((_tx_doc.get("tickers") or {}).keys()), baskets=_tx_baskets, n=5)
            _sp = [f"{t} {r.get('split_kr')}" for t, r in split_today["targets"].items() if r.get("split_layer")]
            print(f"[계층] 지도 {len(split_today['targets'])}종 · 갈라진 종목 {len(_sp)}" + (f" ({', '.join(_sp[:6])})" if _sp else "")
                  + f" · 꼬리표 갈림 {sum(1 for v in split_today['tag_splits'].values() for x in v if x.get('flagged'))}")
    except Exception as e:
        split_today = {"error": f"계층 분해 실패: {e}"}
        print(f"[경고] 계층 분해 실패(발행은 계속 · 동인 판독은 ETF 비교): {e}", file=sys.stderr)

    # 동인 지도(2026-12-14 · scripts/drivers.py): 분기 베팅의 다리 상태 · 하락의 성격 판독 · 오늘 보일 이야기 후보.
    # 분기 갈래 이름·확률은 넣지 않아요(독립 판단). 실패해도 발행을 막지 않아요.
    drivers_today = None
    try:
        import drivers as _drv
        import quarterly_engine as _qe_drv
        _drv_map, _drv_q = _drv.load_active_drivers()
        if _drv_map:
            _drv_fred = _qe_drv.load_fred_map({"macro_atlas": macro_atlas})
            if not _drv_fred.get("BAMLH0A0HYM2"):
                _drv_fred = _qe_drv.load_fred_map({"macro_atlas": macro_atlas}, BUNDLE_PATH)
            _drv_state = _drv.load_state()
            _drv_live = not (args.asof or args.offline or args.replay_scorefix)
            if _drv_live:
                _drv.ingest_judge_flags(_drv_state, load_json(os.path.join(DATA_DIR, "neon_judge.json"), {}), source="daily")
                _wk_dir = os.path.join(DATA_DIR, "weekly")
                _wk_j = sorted(f for f in (os.listdir(_wk_dir) if os.path.isdir(_wk_dir) else []) if f.startswith("judge_") and f.endswith(".json"))
                if _wk_j:
                    _drv.ingest_judge_flags(_drv_state, load_json(os.path.join(_wk_dir, _wk_j[-1]), {}), source="weekly")
            _drv_sector = {k: v.get("sector_etf") for k, v in ((rel_perf or {}).get("items") or {}).items() if v.get("sector_etf")}
            drivers_today = _drv.compute_drivers_today(_drv_map, _drv_q, bars_map, _drv_fred, market_date,
                                                       spy_r5=(rel_perf or {}).get("spy_r5"), sector_map=_drv_sector, state=_drv_state,
                                                       peer_ref=_tx_peer_ref)
            if _drv_live:
                _drv.record_state(_drv_state, _drv_map.get("quarter"), market_date, drivers_today["status"])
                save_json(_drv.STATE_PATH, _drv_state)
            print(f"[동인] {drivers_today['status_line']} · 판독 {len(drivers_today['pullbacks'])}건 · 오늘 이야기 후보 {len(drivers_today['candidates'])}개")
    except Exception as e:
        drivers_today = {"error": f"동인 계산 실패: {e}", "candidates": []}
        print(f"[경고] 동인 계산 실패(발행은 계속): {e}", file=sys.stderr)

    # 주간 → 데일리 넘김(2026-12-14 · scripts/handoff.py): 주간판이 넘긴 예측·후보·업종을 Python으로만 잰다.
    # 판정관에게는 깨짐선을 처음 깬 종목의 이름·숫자만(handoff_pullback_candidates), 넘김 전체는 별도 단계 글쓴이만 본다. 실패해도 발행을 막지 않아요.
    handoff_today, handoff_pb, _ho_save = None, [], None
    try:
        import handoff as _ho
        _ho_live = not (args.asof or args.offline or args.replay_scorefix)
        _ho_doc = load_json(_ho.HANDOFF_PATH, None) if os.path.exists(_ho.HANDOFF_PATH) else None
        _ho_doc = _ho.ensure_handoff(json.loads(json.dumps(_ho_doc)) if _ho_doc else None, ledger_now)
        _ho_need = {str(p.get("target_symbol") or p.get("ticker") or "").upper() for p in (ledger_now.get("weekly_predictions") or [])
                    if p.get("id") in ((_ho_doc.get("handoff") or {}).get("predictions") or [])}
        _ho_need |= {t for t, tr in (_ho_doc.get("tracks") or {}).items() if tr.get("group") != "closed"}
        _ho_need |= {(_ho.parse_series((s.get("check") or {}).get("series")) or {}).get(k) for s in ((_ho_doc.get("handoff") or {}).get("sectors") or []) for k in ("a", "b")}
        # 넘김 전용 시세 사본: 목록 밖 종목 시세는 이 사본에만 넣는다(facts·묶음·본문 자료는 넘김이 있어도 없어도 같게)
        _ho_bars = dict(bars_map)
        for _k, _v in _tx_bars.items():  # 계층 지도 마디(check.series)용: 지도에만 있는 종목만 더함(있던 시세는 그대로)
            _ho_bars.setdefault(_k, _v)
        for _t in sorted(x for x in _ho_need if x and x not in _ho_bars):
            if args.offline:
                continue
            try:
                _nb = fetch_yahoo_bars(UNIVERSE_YF_MAP.get(_t, _t), _t, "2y")
                if _nb:
                    _ho_bars[_t] = cut_bars(_nb, market_date)[0] if args.asof else _nb
            except Exception as _e:
                print(f"[경고] 넘김 종목 {_t} 시세 수집 실패: {_e}", file=sys.stderr)
        _ho_judge = load_json(os.path.join(DATA_DIR, "neon_judge.json"), {}) if _ho_live else None
        handoff_today, _ho_rec = _ho.measure(_ho_doc, ledger_now, _ho_bars, market_date, judge_doc=_ho_judge)
        handoff_pb = _ho.pullback_candidates(handoff_today, _ho_bars, market_date)
        if _ho_live:
            _ho_save = (_ho_doc, _ho_rec)
        print(f"[넘김] {handoff_today.get('kind')}({handoff_today.get('asof')}) · 예측 {len(handoff_today['predictions'])} · 후보 {len(handoff_today['candidates'])} · 업종 {len(handoff_today['sectors'])} · 사건 {len(handoff_today['events'])}건")
    except Exception as e:
        handoff_today = {"error": f"넘김 계산 실패: {e}", "has_event": False, "events": []}
        print(f"[경고] 넘김 계산 실패(발행은 계속): {e}", file=sys.stderr)

    eval_res = evaluate_lines_with_judge(lines_doc, bars_map, market_date=market_date)
    chart_line_signals = eval_res["chart_line_signals"]
    line_group_problems = eval_res["line_group_problems"]
    lines_today = eval_res["lines_today"]
    indicator_links = eval_res["indicator_links"]
    line_hits = eval_res["line_hits"]
    futures_hits = eval_res["futures_line_hits"]

    # 기준일(market_date)은 위에서 주식 ETF의 마지막 완성 일봉으로 이미 정했어요.
    # 발행일(date)은 한국 날짜: 보통 실행한 날, 재현 모드는 기준일 다음 날.
    latest_market_date = market_date
    next_day = (datetime.date.fromisoformat(latest_market_date) + datetime.timedelta(days=1)).isoformat()
    if args.asof:
        report_date = next_day
    elif args.offline:
        report_date = facts.get("date") if (facts.get("date") or "") > latest_market_date else next_day
    else:
        report_date = max(kst_today, next_day)

    facts["market_date"] = latest_market_date
    facts["date"] = report_date
    facts["futures_snapshot"] = {
        "note": "기준일 뒤에 생긴 선물 장 초반 봉이에요. 참고용이며 거리·국면·선 판정·차트 주석에 쓰지 않아요.",
        "bars": futures_snapshot,
    }
    if macro_atlas:
        facts["macro_atlas"] = macro_atlas
    # 신규 상장주(200일선 부재) 전용 지표 자동 계산 (선 전용·업종 참고 시세는 깔때기 밖이라 제외)
    non_funnel_syms = {k for k, m in extra_uni_meta.items() if m.get("line_only") or m.get("reference")}
    non_funnel_syms |= {k for k, m in bundle_uni.items() if isinstance(m, dict) and (m.get("line_only") or m.get("reference"))}
    ipo_metrics = {}
    for sym, bs in bars_map.items():
        if sym in non_funnel_syms:
            continue
        if bs and len(bs) < 200:
            im = compute_ipo_metrics(bs)
            if im:
                ipo_metrics[sym] = im
    for td in track_d_candidates:
        tk = td["ticker"]
        if tk in ipo_metrics:
            td["ipo_metrics"] = ipo_metrics[tk]

    facts["signals"] = signals
    facts["signal_stage"] = signal_stage
    facts.setdefault("macro", {})["inflection"] = inflection
    facts["macro"]["slowdown"] = slowdown
    facts["macro"]["ratepeak"] = ratepeak
    facts["rel_perf"] = rel_perf
    facts["ratesens"] = ratesens
    facts["industry_flow"] = industry_flow
    facts["ticker_sectors"] = ticker_sectors
    facts["futures_regime"] = futures_summary
    facts["line_hits"] = line_hits
    facts["chart_line_signals"] = chart_line_signals
    facts["line_group_problems"] = line_group_problems
    facts["lines_today"] = lines_today
    facts["indicator_links"] = indicator_links
    facts["retired_levels"] = RETIRED_LEVELS
    facts["futures_line_hits"] = futures_hits
    facts["track_d_candidates"] = track_d_candidates
    facts["ipo_metrics"] = ipo_metrics
    facts["fundamentals"] = updated_fds
    facts["fundamentals_summary"] = fds_summary
    if drivers_today is not None:
        facts["drivers_today"] = drivers_today
    else:
        facts.pop("drivers_today", None)
    if split_today is not None:
        facts["split_today"] = split_today
    if handoff_today is not None:
        facts["handoff_today"] = handoff_today
        facts["handoff_pullback_candidates"] = handoff_pb
    if extra_uni_meta:
        um = dict(facts.get("universe_meta") or {})
        um.update(extra_uni_meta)
        facts["universe_meta"] = um

    # 1회성 data_fix_note 전달: pending_data_fix_note.json이 미소비 상태일 때만 facts.json에 1회 실어 판정관에게 넘기고, 소비 후엔 제거해요.
    fix_note_path = os.path.join(DATA_DIR, "pending_data_fix_note.json")
    if not (args.offline or args.asof or args.replay_scorefix):
        fn_doc = load_json(fix_note_path, None) if os.path.exists(fix_note_path) else None
        if isinstance(fn_doc, dict) and fn_doc.get("note") and not fn_doc.get("consumed"):
            facts["data_fix_note"] = fn_doc["note"]
        else:
            facts.pop("data_fix_note", None)

    if args.replay_scorefix:
        out_dir = os.path.join(ROOT, "out", "replay_scorefix")
        save_json(os.path.join(out_dir, "facts.json"), facts)
        save_json(os.path.join(out_dir, "fundamentals.json"), updated_fds)
        print(
            f"REPLAY SCOREFIX OK: market_date={latest_market_date}, "
            f"refreshed={fds_summary['refreshed']}/{fds_summary['total']} "
            f"(fallback={fds_summary['fallback']}, etf={fds_summary['etf']}) "
            f"→ out/replay_scorefix/"
        )
        return

    if args.asof:
        # 재현 모드: 보관본·화면 묶음·작업대는 건드리지 않고 결과만 따로 저장
        out_dir = os.path.join(ROOT, "out", f"replay_{args.asof}")
        save_json(os.path.join(out_dir, "facts.json"), facts)
        es = (futures_summary.get("ES=F") or {})
        nq = (futures_summary.get("NQ=F") or {})
        print(f"REPLAY OK: market_date={latest_market_date}, date={report_date}, "
              f"ES=F {es.get('asof')} {es.get('close')}, NQ=F {nq.get('asof')} {nq.get('close')}, "
              f"snapshot={list(futures_snapshot.keys())} → {os.path.relpath(out_dir, ROOT)}/facts.json")
        return

    save_json(os.path.join(DATA_DIR, "facts.json"), facts)
    if _ho_save:
        try:
            _ho.save_json(_ho.HANDOFF_PATH, _ho_save[0])
            _ho.save_json(_ho.TRACK_PATH, _ho.record_track(load_json(_ho.TRACK_PATH, None), _ho_save[1], (_ho_save[0].get("handoff") or {}).get("asof")))
        except Exception as e:
            print(f"[경고] 넘김 기록 저장 실패(발행은 계속): {e}", file=sys.stderr)

    sync_bundle_facts(
        macro_atlas if not args.offline else None,
        line_hits,
        futures_hits,
        market_date=latest_market_date,
        report_date=report_date,
        futures_regime=futures_summary,
        yf_bars=yf_map if not args.offline else None,
        replace_syms=replace_syms,
        track_d=track_d_candidates,
        ipo_metrics=ipo_metrics,
        chart_line_signals=chart_line_signals,
        fundamentals=updated_fds if not args.offline else None,
        line_group_problems=line_group_problems,
        lines_today=lines_today,
        indicator_links=indicator_links,
        extra_uni_meta=extra_uni_meta if not args.offline else None,
    )

    wb_info = None
    if not args.offline:
        wb_info = sync_workbench_bars_4y(bundle_uni, fred_map=fred_map, fallback_bars=bars_map, only_missing=False)

    box_counts = {}
    for h in line_hits:
        bs = h.get("box_state")
        if bs:
            box_counts[bs] = box_counts.get(bs, 0) + 1
    wb_msg = f", wb_4y={wb_info['symbols']}종({wb_info['size_bytes']/1024/1024:.2f}MB)" if wb_info else ""
    print(f"COLLECT OK: macro_atlas={macro_atlas['count'] if macro_atlas else 0}/16, futures={list(futures_summary.keys())}, line_hits={len(line_hits)}, track_d={[x['ticker'] for x in track_d_candidates]}, ipo_metrics={list(ipo_metrics.keys())}, box_states={box_counts}{wb_msg}")
    if rel_perf.get("ok"):
        print(f"  [상대수익] SPY {rel_perf['spy_r1']:+.2f}% · 바구니 중앙값(SPY 대비): " + " · ".join(f"{b['sector']} {b['ex_spy_1d_med']:+.2f}%p" for b in rel_perf["baskets"] if b["ex_spy_1d_med"] is not None))
    else:
        print(f"  [상대수익] 계산 못 함: {rel_perf.get('why')}")
    print(f"  [경기 둔화] {'켜짐 ' + slowdown['label'] if slowdown['on'] else '꺼짐'} {slowdown['chg_1m']} · [금리 고점] {ratepeak.get('branch')} (2년물 60일 고점 대비 -{ratepeak.get('us02y_off_60d_high_bp')}bp)")
    print(f"  [업종 스캔] " + (f"상위 {[x['industry'] for x in industry_flow.get('industries_top', [])[:3]]} · stale={industry_flow.get('stale')}" if not industry_flow.get("skipped") else industry_flow["skipped"]))
    print(f"  [신호판] 단계 {signal_stage['stage']} (돌아선 신호 {signal_stage['turned']}개) · " + " · ".join(f"{x['label']} {x['state']}({x['light']})" for x in signals) + (f" · 변곡점: {'; '.join(inflection['reasons'])}" if inflection['triggered'] else ""))
    if macro_atlas:
        for it in macro_atlas["items"]:
            print(f"  [{it['axis']:8s}] {it['id']:8s} {it['name']:22s} = {it['value']}{it['unit']} (1M {it['chg_1m']:+}{it['chg_1m_unit']}, 3M위치 {it['pos_3m_pct']}%, pts={len(it['history'])}) | {it['sub_label']}: {it['sub_value']}")


if __name__ == "__main__":
    main()
