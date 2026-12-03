"""
Curve Report v2.1 — 1단계 수집·계산관 (Python + yfinance)
- 최상단 선물 수집: NQ=F (나스닥 100 선물), ES=F (S&P 500 선물)
  * 주말·롤오버 등으로 최신 봉에 비정상 공백(NaN·0·가격 급변 공백)이 생기면 직전 정상 거래일 종가로 안전 처리해요.
- 사용자 차트 선 판정: data/lines.json의 모든 선(특히 NQ=F·ES=F 포함)의 돌파·이탈·터치·유동성 스윕을 계산해
  data/facts.json에 넣어 AI가 01장 국면 판단에 최우선으로 반영하게 해요.
- AI는 절대 숫자를 직접 계산하지 않고, 이 스크립트가 확정한 facts.json만 인용해요.

사용법:
  python scripts/collect.py            # yfinance로 최신 시세 수집 + facts.json 갱신
  python scripts/collect.py --offline  # 네트워크 없이 로컬 기존 시세로 선 판정만 재계산
"""
import argparse
import datetime
import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")

# 최상단 선물(NQ=F, ES=F) + 핵심 매크로 + 지수·섹터 ETF
CORE_SYMBOLS = [
    ("NQ=F", "NQ=F", "나스닥 100 선물"),
    ("ES=F", "ES=F", "S&P 500 선물"),
    ("HYG", "HYG", "하이일드 채권 ETF"),
    ("IEF", "IEF", "미국 7~10년 국채 ETF"),
    ("^TNX", "US10Y", "미국 10년물 금리"),
    ("^IRX", "US03MY", "미국 3개월물 금리"),
    ("^VIX", "VIX", "변동성(공포) 지수"),
    ("SPY", "SPY", "S&P 500 ETF"),
    ("QQQ", "QQQ", "나스닥 100 ETF"),
    ("SMH", "SMH", "반도체 ETF"),
    ("IGV", "IGV", "소프트웨어 ETF"),
    ("CL=F", "WTICOUSD", "WTI 원유 선물"),
    ("BZ=F", "BCOUSD", "브렌트유 선물"),
    ("GC=F", "XAUUSD", "금 선물"),
    ("HG=F", "XCUUSD", "구리 선물"),
    ("BTC-USD", "BTCUSDT", "비트코인"),
]


def load_json(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def sanitize_futures_bars(bars, sym):
    """선물 주말·롤오버 공백(NaN/0/비정상 빈 봉)을 제거하고 직전 정상 거래일 종가 기준으로 안전 정제해요."""
    cleaned = []
    for b in bars:
        c = b.get("close")
        o = b.get("open")
        h = b.get("high")
        l = b.get("low")
        if c is None or (isinstance(c, float) and (math.isnan(c) or c <= 0)):
            continue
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
    # 최신 봉이 선물 주말·롤오버 직후 거래량 0 & 시고저종 완전 동일(가짜 평탄 봉)이면 직전 정상 봉을 최신으로 사용
    if sym in ("NQ=F", "ES=F") and len(cleaned) >= 2:
        last = cleaned[-1]
        if last["volume"] == 0 and last["open"] == last["high"] == last["low"] == last["close"]:
            cleaned.pop()
    return cleaned


def fetch_yfinance_bars(yf_symbols, period="14mo"):
    try:
        import yfinance as yf
    except ImportError:
        print("[안내] yfinance가 설치돼 있지 않아요. `pip install yfinance` 후 실행하거나 --offline 모드를 쓰세요.", file=sys.stderr)
        return None

    bars_map = {}
    for yf_sym, key, _ in yf_symbols:
        try:
            df = yf.Ticker(yf_sym).history(period=period, interval="1d", auto_adjust=False)
            if df is None or df.empty:
                continue
            raw = []
            for idx, row in df.iterrows():
                dt = idx.strftime("%Y-%m-%d")
                raw.append({
                    "time": dt,
                    "open": float(row["Open"]) if row["Open"] == row["Open"] else None,
                    "high": float(row["High"]) if row["High"] == row["High"] else None,
                    "low": float(row["Low"]) if row["Low"] == row["Low"] else None,
                    "close": float(row["Close"]) if row["Close"] == row["Close"] else None,
                    "volume": int(row["Volume"]) if row["Volume"] == row["Volume"] else 0,
                })
            bars = sanitize_futures_bars(raw, key)
            if bars:
                bars_map[key] = bars
        except Exception as e:
            print(f"[경고] {yf_sym}({key}) 수집 실패: {e}", file=sys.stderr)

    # HYG/IEF 순수신용 판독기 자동 합성
    if "HYG" in bars_map and "IEF" in bars_map:
        hb = {b["time"]: b for b in bars_map["HYG"]}
        ib = {b["time"]: b for b in bars_map["IEF"]}
        ratio_bars = []
        for t in sorted(set(hb) & set(ib)):
            if ib[t]["close"] > 0 and ib[t]["open"] > 0:
                o = round(hb[t]["open"] / ib[t]["open"], 4)
                c = round(hb[t]["close"] / ib[t]["close"], 4)
                h = round(max(o, c, hb[t]["high"] / max(ib[t]["low"], 1e-6)), 4)
                l = round(min(o, c, hb[t]["low"] / max(ib[t]["high"], 1e-6)), 4)
                ratio_bars.append({"time": t, "open": o, "high": h, "low": l, "close": c, "volume": hb[t]["volume"]})
        if ratio_bars:
            bars_map["HYG/IEF"] = ratio_bars
    return bars_map


def idx_for_date(date_str, dates):
    for i, d in enumerate(dates):
        if d >= date_str:
            return i
    # 미래 날짜는 주말 제외 거래일 순번 연장
    if not dates:
        return 0
    last = datetime.date.fromisoformat(dates[-1])
    target = datetime.date.fromisoformat(date_str)
    extra = 0
    cur = last
    while cur < target and extra < 2000:
        cur += datetime.timedelta(days=1)
        if cur.weekday() < 5:
            extra += 1
    return len(dates) - 1 + extra


def judge_user_line(line, bars):
    """docs/02_schema.md 판정 규칙 그대로 사용자 선 돌파·이탈·터치·유동성 스윕 계산."""
    if not bars or len(bars) < 2:
        return {"line_id": line["id"], "ticker": line["ticker"], "role": line.get("role"), "note": line.get("note", ""), "status": "시세 없음"}
    dates = [b["time"] for b in bars]
    n = len(bars) - 1
    last, prev = bars[n], bars[n - 1]
    ltype = line.get("type")

    if ltype == "zone":
        top = max(float(line["top"]), float(line["bottom"]))
        bot = min(float(line["top"]), float(line["bottom"]))
        mid = (top + bot) / 2.0
        if last["close"] > top:
            status = "박스 위 돌파 (오늘)" if prev["close"] <= top else ("박스 터치 후 위 마감" if last["low"] <= top else "박스 위 유지")
        elif last["close"] >= bot:
            status = "유동성 스윕 (꼬리로 아래 찍고 복귀)" if last["low"] < bot else "박스 안 진입"
        else:
            status = "박스 아래 이탈 (오늘)" if prev["close"] >= bot else "박스 아래 머묾"
        return {
            "line_id": line["id"], "ticker": line["ticker"], "type": ltype,
            "role": line.get("role"), "note": line.get("note", ""),
            "top": top, "bottom": bot, "close": last["close"],
            "distance_pct": round((last["close"] / mid - 1) * 100, 2) if mid else 0,
            "status": status,
        }

    if ltype in ("hline", "trend", "ray"):
        if ltype == "hline":
            lv = lv_prev = float(line["price"])
        else:
            i1 = idx_for_date(line["p1"]["time"], dates)
            i2 = idx_for_date(line["p2"]["time"], dates)
            p1, p2 = float(line["p1"]["price"]), float(line["p2"]["price"])
            if i1 == i2:
                lv = lv_prev = p2
            else:
                lv = p1 + (p2 - p1) * (n - i1) / (i2 - i1)
                lv_prev = p1 + (p2 - p1) * (n - 1 - i1) / (i2 - i1)
        dist = (last["close"] / lv - 1) * 100 if lv else 0
        if prev["close"] < lv_prev and last["close"] >= lv:
            status = "오늘 상향 돌파"
        elif prev["close"] > lv_prev and last["close"] <= lv:
            status = "오늘 하향 이탈"
        elif last["low"] <= lv <= last["high"]:
            status = "장중 터치 후 위 마감" if last["close"] >= lv else "장중 터치 후 아래 마감"
        elif abs(dist) <= 0.5:
            status = "터치 직전 (0.5% 이내)"
        elif last["close"] > lv:
            status = "위에서 유지"
        else:
            status = "아래에서 눌림"
        return {
            "line_id": line["id"], "ticker": line["ticker"], "type": ltype,
            "role": line.get("role"), "note": line.get("note", ""),
            "level": round(lv, 4), "close": last["close"],
            "distance_pct": round(dist, 2), "status": status,
        }

    return {"line_id": line["id"], "ticker": line["ticker"], "type": ltype, "role": line.get("role"), "note": line.get("note", ""), "status": "참고 도형"}


def compute_line_hits(lines_doc, bars_map):
    hits = []
    for l in lines_doc.get("lines", []):
        sym = l.get("ticker")
        if sym in bars_map:
            hits.append(judge_user_line(l, bars_map[sym]))
    return hits


def main():
    parser = argparse.ArgumentParser(description="Curve Report v2.1 1단계 Python 수집·계산관")
    parser.add_argument("--offline", action="store_true", help="외부 수집 없이 로컬 번들 시세로 선 판정만 계산")
    args = parser.parse_args()

    lines_doc = load_json(os.path.join(DATA_DIR, "lines.json"), {"lines": []})
    facts = load_json(os.path.join(DATA_DIR, "facts.json"), {})
    watch = load_json(os.path.join(DATA_DIR, "watch.json"), {"groups": []})

    if args.offline:
        bundle_path = os.path.join(ROOT, "app", "data", "sample_bundle.js")
        raw = open(bundle_path, "r", encoding="utf-8").read()
        j = json.loads(raw.split("window.CR_SAMPLE = ", 1)[1].rstrip().rstrip(";"))
        bars_map = j.get("BARS", {})
    else:
        # 최상단 선물(NQ=F, ES=F) + 핵심 매크로 + watch.json 종목 합치기
        sym_list = list(CORE_SYMBOLS)
        seen = {k for _, k, _ in sym_list}
        for g in watch.get("groups", []):
            for it in g.get("items", []):
                k = it["k"]
                if k in seen or "/" in k or k.endswith("USD") or k.startswith("US"):
                    continue
                sym_list.append((k, k, it.get("name", k)))
                seen.add(k)
        bars_map = fetch_yfinance_bars(sym_list)
        if not bars_map:
            sys.exit(1)

    # 선물 최신 요약(NQ=F, ES=F) 확정
    futures_summary = {}
    for sym in ("NQ=F", "ES=F"):
        bars = bars_map.get(sym)
        if bars and len(bars) >= 2:
            c = [b["close"] for b in bars]
            ma20 = sum(c[-20:]) / min(20, len(c))
            ma50 = sum(c[-50:]) / min(50, len(c))
            ma200 = sum(c[-200:]) / min(200, len(c))
            futures_summary[sym] = {
                "asof": bars[-1]["time"],
                "close": round(c[-1], 2),
                "chg_1d_pct": round((c[-1] / c[-2] - 1) * 100, 2),
                "ma20": round(ma20, 2),
                "ma50": round(ma50, 2),
                "ma200": round(ma200, 2),
                "above_200d": c[-1] > ma200,
            }

    line_hits = compute_line_hits(lines_doc, bars_map)
    futures_hits = [h for h in line_hits if h["ticker"] in ("NQ=F", "ES=F")]

    facts["futures_regime"] = futures_summary
    facts["line_hits"] = line_hits
    facts["futures_line_hits"] = futures_hits
    save_json(os.path.join(DATA_DIR, "facts.json"), facts)

    print(f"COLLECT OK ({'offline' if args.offline else 'yfinance'}): futures={list(futures_summary.keys())}, line_hits={len(line_hits)}, futures_hits={len(futures_hits)}")


if __name__ == "__main__":
    main()
