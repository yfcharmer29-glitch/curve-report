"""업종 계층 지도 · 등락 분해 단위 시험 (2026-12-14 · peer_basket_20261214 v2 4장)
실행: python scripts/test_decompose.py   (네트워크 없음 · data/ 파일을 쓰지 않음)
"""
import datetime as dt
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding="utf-8")

import decompose as dc  # noqa: E402

RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print(f"{'PASS' if cond else 'FAIL'} {name}" + (f" — {detail}" if (detail and not cond) else ""))


def bdays(start, n):
    d, out = dt.date.fromisoformat(start), []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += dt.timedelta(days=1)
    return out


DAYS = bdays("2023-09-01", 820)
LAST = DAYS[-1]

TAX = {
    "quarter": "TEST", "tag_axes": ["pricing", "customer"],
    "nodes": [
        {"id": "L1_SW", "name": "소프트웨어", "parent": None, "level": 1},
        {"id": "L2_SEC", "name": "보안", "parent": "L1_SW", "level": 2},
        {"id": "L2_DATA", "name": "데이터·AI", "parent": "L1_SW", "level": 2},
        {"id": "L3_NET", "name": "네트워크 보안", "parent": "L2_SEC", "level": 3},
        {"id": "L3_EP", "name": "엔드포인트", "parent": "L2_SEC", "level": 3},
        {"id": "L3_ID", "name": "신원", "parent": "L2_SEC", "level": 3},
        {"id": "L3_DC", "name": "데이터 클라우드", "parent": "L2_DATA", "level": 3},
        {"id": "L2_ADS", "name": "광고", "parent": "L1_SW", "level": 2},
        {"id": "L3_AD", "name": "모바일 광고", "parent": "L2_ADS", "level": 3},
    ],
    "tickers": {
        "PANW": {"node": "L3_NET", "tags": {"pricing": "subscription", "customer": "large"}},
        "FTNT": {"node": "L3_NET", "tags": {"pricing": "appliance", "customer": "mid"}},
        "CHKP": {"node": "L3_NET", "tags": {"pricing": "appliance", "customer": "large"}},
        "N4": {"node": "L3_NET", "tags": {"pricing": "subscription", "customer": "large"}},
        "N5": {"node": "L3_NET", "tags": {"pricing": "subscription", "customer": "mid"}},
        "CRWD": {"node": "L3_EP", "tags": {"pricing": "seat", "customer": "large"}},
        "S": {"node": "L3_EP", "tags": {"pricing": "seat", "customer": "mid"}},
        "ZS": {"node": "L3_EP", "tags": {"pricing": "seat", "customer": "large"}, "excluded_reason": "인수 진행 중(주가가 거래 조건에 묶임)"},
        "OKTA": {"node": "L3_ID", "tags": {"pricing": "seat", "customer": "mid"}},
        "SAIL": {"node": "L3_ID", "tags": {"pricing": "seat", "customer": "large"}},
        "ID3": {"node": "L3_ID", "tags": {"pricing": "seat", "customer": "mid"}},
        "SNOW": {"node": "L3_DC", "tags": {"pricing": "usage", "customer": "large"}},
        "MDB": {"node": "L3_DC", "tags": {"pricing": "usage", "customer": "mid"}},
        "DDOG": {"node": "L3_DC", "tags": {"pricing": "usage", "customer": "mid"}},
        "IBMX": {"node": "L3_DC", "mixed": True, "tags": {"pricing": "usage", "customer": "large"}},
        "AD1": {"node": "L3_AD", "tags": {"pricing": "usage", "customer": "mid"}},
        "AD2": {"node": "L3_AD", "tags": {"pricing": "usage", "customer": "mid"}},
    },
    "excluded": {"CYBR": "상장 폐지(2026-02 PANW에 흡수)"},
}
BASKETS = ("PANW", "FTNT")


def make_bars(shocks=None, seed=7, quiet_last=False):
    """모든 종목 = 시장 + 업계 + 제품군 + 회사 잡음(작게). shocks: {ticker: 마지막 날 추가 수익(%)}"""
    rnd = random.Random(seed)
    idx = dc.Index(TAX)
    tick = list(TAX["tickers"]) + ["SPY"]
    px = {t: 100.0 for t in tick}
    out = {t: [] for t in tick}
    for i, d in enumerate(DAYS):
        m = rnd.gauss(0, 1.0)
        l2 = {n: rnd.gauss(0, 0.6) for n in ("L2_SEC", "L2_DATA")}
        l3 = {n: rnd.gauss(0, 0.5) for n in ("L3_NET", "L3_EP", "L3_ID", "L3_DC")}
        for t in tick:
            if t == "SPY":
                r = m
            else:
                p = idx.path[t]
                r = m + l2.get(p["L2"], 0.0) + l3.get(p["L3"], 0.0) + rnd.gauss(0, 0.8)
            if d == LAST and quiet_last:
                r = m  # 조용한 날: 모든 종목이 시장만큼만 움직임
            if d == LAST and shocks and t != "SPY":
                r += (shocks.get(t, 0.0) if not callable(shocks) else shocks(t, idx))
            px[t] *= 1 + r / 100.0
            out[t].append({"time": d, "open": px[t], "high": px[t], "low": px[t], "close": round(px[t], 6), "volume": 1e6})
    return out


def test_sets():
    idx = dc.Index(TAX)
    c = idx.comparison("PANW", "L3_NET", BASKETS)
    check("비교 대상: 자기 자신 뺌", "PANW" not in c, str(c))
    check("비교 대상: 바구니끼리 뺌(PANW 비교에 FTNT 없음)", "FTNT" not in c and c == ["CHKP", "N4", "N5"], str(c))
    c2 = idx.comparison("CHKP", "L3_NET", BASKETS)
    check("비교 대상: 바구니가 아닌 종목은 바구니 종목과 비교함", "PANW" in c2 and "FTNT" in c2, str(c2))
    c3 = idx.comparison("CRWD", "L3_EP", BASKETS)
    check("비교 대상: 인수 진행 종목(ZS) 뺌", "ZS" not in c3 and c3 == ["S"], str(c3))
    c4 = idx.comparison("OKTA", "L2_SEC", BASKETS)
    check("비교 대상: 상장 폐지 종목(CYBR)은 지도 밖", "CYBR" not in c4)


def test_fallback_and_mixed():
    bm = make_bars()
    R = dc.Returns(bm, 1)
    idx = dc.Index(TAX)
    r = dc.decompose_ticker(idx, R, "CRWD", LAST, BASKETS)
    check("L3 동종 3종 미만이면 L2와 비교(l3_fallback)", r["l3_fallback"] and r["fine_level"] == "L2"
          and "L3" not in [x["layer"] for x in r["layers"]], json.dumps({k: r[k] for k in ("l3_fallback", "fine_level", "fine_peers")}, ensure_ascii=False))
    r4 = dc.decompose_ticker(idx, R, "AD1", LAST, BASKETS)
    check("업계 비교 대상도 3종 미만이면 큰 묶음과 비교(l2_fallback)", r4["l2_fallback"] and r4["fine_level"] == "L1"
          and [x["layer"] for x in r4["layers"]] == ["L1", "company"], json.dumps({k: r4[k] for k in ("l2_fallback", "fine_level")}))
    r2 = dc.decompose_ticker(idx, R, "IBMX", LAST, BASKETS)
    check("복합 표시(mixed)", r2["mixed"] is True)
    r3 = dc.decompose_ticker(idx, R, "PANW", LAST, BASKETS)
    tot = sum(x["share_pct"] for x in r3["layers"]) + r3["market_pct"]
    check("층별 몫을 더하면 종목 등락", abs(tot - r3["stock_pct"]) < 0.03, f"{tot} vs {r3['stock_pct']}")


def test_peers_fine():
    import copy
    tax = copy.deepcopy(TAX)
    tax["tickers"]["CHKP"]["peers_fine"] = ["PANW", "FTNT", "N4"]  # N5는 서로 경쟁사로 적지 않음
    tax["tickers"]["N4"]["peers_fine"] = ["CHKP"]
    idx = dc.Index(tax)
    R = dc.Returns(make_bars(), 1)
    r = dc.decompose_ticker(idx, R, "CHKP", LAST, BASKETS)
    check("세부 동종 = 같은 제품군 + 서로 경쟁사로 적은 종목만", r["fine_peers"] == ["FTNT", "N4", "PANW"] and not r["l3_fallback"], str(r["fine_peers"]))
    r2 = dc.decompose_ticker(idx, R, "N4", LAST, BASKETS)
    check("세부 동종이 3종 미만(서로 적은 종목 1개)이면 L2로", r2["l3_fallback"] and r2["fine_level"] == "L2", str(r2["fine_peers"]))


def test_layers():
    idx = dc.Index(TAX)
    # 조용한 날: 모든 층의 몫이 보통 하루 차이 안 → 갈라진 곳 없음
    R = dc.Returns(make_bars(quiet_last=True), 1)
    quiet = [dc.decompose_ticker(idx, R, t, LAST, BASKETS) for t in ("CHKP", "N4", "SNOW", "OKTA")]
    check("보통 하루 차이를 못 넘으면 '갈라진 곳 없음'", all(q["split_layer"] is None and q["split_text"].startswith("특별히 갈라진 곳은 없어요") for q in quiet),
          str([q["split_layer"] for q in quiet]))
    # 작은 회사 차이(보통 하루 차이 안쪽): 가장 큰 몫이 회사여도 갈림으로 표시하지 않음
    R = dc.Returns(make_bars(lambda t, ix: -0.3 if t == "CHKP" else 0.0, quiet_last=True), 1)
    q = dc.decompose_ticker(idx, R, "CHKP", LAST, BASKETS)
    top = max(q["layers"], key=lambda x: abs(x["share_pct"]))
    check("가장 큰 몫이라도 보통 하루 차이 안이면 '없음'", top["layer"] == "company" and q["split_layer"] is None, json.dumps(top, ensure_ascii=False))
    # 회사 충격: CHKP만 −8%
    R = dc.Returns(make_bars({"CHKP": -8.0}), 1)
    r = dc.decompose_ticker(idx, R, "CHKP", LAST, BASKETS)
    check("회사에서 갈림: CHKP만 −8%", r["split_layer"] == "company" and "CHKP만 따로 빠졌어요" in r["split_text"], f"{r['split_layer']} {r['split_text']}")
    # 제품군 충격: 네트워크 보안 전체 −5%
    R = dc.Returns(make_bars(lambda t, ix: -5.0 if ix.path[t].get("L3") == "L3_NET" else 0.0), 1)
    r = dc.decompose_ticker(idx, R, "CHKP", LAST, BASKETS)
    check("제품군에서 갈림: 네트워크 보안만 −5%", r["split_layer"] == "L3" and "네트워크 보안만 따로 빠졌어요" in r["split_text"], f"{r['split_layer']} {r['split_text']}")
    # 업계 충격: 데이터·AI 전체 −5% (L1의 소수 업계)
    R = dc.Returns(make_bars(lambda t, ix: -5.0 if ix.path[t].get("L2") == "L2_DATA" else 0.0), 1)
    r = dc.decompose_ticker(idx, R, "SNOW", LAST, BASKETS)
    check("업계에서 갈림: 데이터·AI 전체 −5%", r["split_layer"] == "L2" and "데이터·AI만 따로 빠졌어요" in r["split_text"], f"{r['split_layer']} {r['split_text']}")
    # 큰 업계가 L1 중앙값을 끌고 가는 경우(묶음 값 = 구성 종목 중앙값의 성질): 보안 전체 −5%는 L1로 읽힘을 기록해 둔다
    R = dc.Returns(make_bars(lambda t, ix: -5.0 if ix.path[t].get("L2") == "L2_SEC" else 0.0), 1)
    r = dc.decompose_ticker(idx, R, "OKTA", LAST, BASKETS)
    check("큰 업계(L1 구성의 절반 이상)가 빠지면 L1이 같이 끌려 L1·L2 중 하나로 읽힘", r["split_layer"] in ("L1", "L2"), f"{r['split_layer']}")
    # 큰 묶음: 소프트웨어 전체 −6%, SPY 그대로
    R = dc.Returns(make_bars(lambda t, ix: -6.0 if t != "SPY" else 0.0), 1)
    r = dc.decompose_ticker(idx, R, "SNOW", LAST, BASKETS)
    check("큰 묶음에서 갈림: 소프트웨어 전체 −6%", r["split_layer"] == "L1" and "다 같이 빠졌어요" in r["split_text"], f"{r['split_layer']} {r['split_text']}")


def test_tags():
    idx = dc.Index(TAX)
    # 우연한 작은 차이: 충격 없는 날은 걸리지 않음
    R = dc.Returns(make_bars(seed=11), 1)
    ts = dc.tag_split(idx, R, "L1_SW", LAST)
    check("꼬리표: 충격 없는 날은 갈림으로 안 걸림", not any(x["flagged"] for x in ts), json.dumps([(x["axis"], x["diff_pct"], x["typical_pct"]) for x in ts]))
    check("꼬리표: 3종 미만 그룹(appliance 2종)은 비교에서 뺌", "appliance" in (next(x for x in ts if x["axis"] == "pricing")["skipped_small_groups"]),
          str(next(x for x in ts if x["axis"] == "pricing")))
    # 좌석 과금만 −4%
    R = dc.Returns(make_bars(lambda t, ix: -4.0 if (TAX["tickers"][t]["tags"]["pricing"] == "seat") else 0.0, seed=11), 1)
    ts = dc.tag_split(idx, R, "L1_SW", LAST)
    pr = next(x for x in ts if x["axis"] == "pricing")
    check("꼬리표: 좌석 과금만 −4%면 과금 방식 축이 걸림(바닥 = seat)", pr["flagged"] and pr["bottom"] == "seat", json.dumps({k: pr.get(k) for k in ("diff_pct", "typical_pct", "top", "bottom")}))


def test_basket_and_day():
    R_bars = make_bars({"PANW": -7.0, "FTNT": -6.0})
    out = dc.split_today(TAX, R_bars, LAST, baskets=BASKETS)
    b = out["basket"]
    check("바구니 동반 하락: PANW·FTNT가 같은 날 동종보다 함께 더 빠짐", b and b["joint_drop"] and "계약 다리" in b["text"], json.dumps(b, ensure_ascii=False)[:300])
    out2 = dc.split_today(TAX, make_bars({"PANW": -7.0}), LAST, baskets=BASKETS)
    check("바구니 동반 하락: 하나만 빠지면 아님", out2["basket"] and not out2["basket"]["joint_drop"])
    check("하루 묶음: 인수 진행 종목은 대상에서 뺌", "ZS" not in out["targets"])
    nr = dc.node_return(TAX, "L3_NET", R_bars, 5, LAST)
    check("마디 수익률(주간 넘김 check.series용)", nr is not None, str(nr))


def test_pullback_ref():
    bm = make_bars({"CHKP": -9.0})
    ref = dc.peer_ref_for_pullbacks(TAX, bm, LAST, ["PANW", "CHKP", "CRWD"], baskets=BASKETS, n=5)
    check("눌림 판독 기준: L3 동종 중앙값 · 라벨", ref["PANW"]["fine_level"] == "L3" and "네트워크 보안" in ref["PANW"]["label"], str(ref.get("PANW", {}).get("label")))
    check("눌림 판독 기준: CRWD는 L2로 내려감(라벨 '업계')", ref["CRWD"]["fine_level"] == "L2" and "보안 업계 중앙값" in ref["CRWD"]["label"], str(ref["CRWD"]["label"]))
    # drivers 연결: peer_ref가 있으면 ETF 대신 동종 중앙값으로 배수를 잰다
    import drivers as drv
    drivers = {"legs": [{"id": "CONTRACTS", "members": ["PANW", "FTNT"], "peers": ["CHKP"]}],
               "pullback_rules": {"trigger": {"r5_le": -1.0, "ex_spy_5d_le": -0.5, "lookback_obs": 5}, "sector_ratio_max": 2.0,
                                  "sector_etf_fallback": {"CHKP": "IGVX"}}}
    pm = dict(bm)
    pm["IGVX"] = bm["SPY"]
    rows = drv.pullback_reading(drivers, pm, LAST, sector_map={}, peer_ref=ref)
    ch = next((r for r in rows if r["ticker"] == "CHKP"), None)
    check("동인 판독: 업종 대비 배수를 L3 동종 중앙값으로 · ETF 값은 나란히", ch and "네트워크 보안 동종 중앙값" in (ch["sector_etf"] or "") and ch["etf_ref"]["etf"] == "IGVX"
          and ch["split"]["layer"] in ("company", None), json.dumps({k: (ch or {}).get(k) for k in ("sector_etf", "sector_r5", "sector_ratio", "classification", "split")}, ensure_ascii=False)[:400])
    rows0 = drv.pullback_reading(drivers, pm, LAST, sector_map={})
    ch0 = next((r for r in rows0 if r["ticker"] == "CHKP"), None)
    check("동인 판독: 지도가 없으면 예전처럼 ETF와 비교", ch0 and ch0["sector_etf"] == "IGVX" and ch0["split"] is None, str((ch0 or {}).get("sector_etf")))


def test_review():
    bs = {"first_seen_index": {"PANW": {"after_20d_ex_spy": 5.0}, "CHKP": {"after_20d_ex_spy": -1.0}, "SNOW": {}, "XOM": {}}}
    fl = {"daily": [{"picks": [{"split": {"layer": "company"}}, {"split": None}, {"split": {"layer": None}}]}]}
    rv = dc.review_tables(TAX, bs, fl)
    net = next(r for r in rv["by_node"] if r["node"] == "L3_NET")
    check("검토: 마디별 놓친 승자 수 · 20일 중앙값", net["n_missed"] == 2 and net["after_20d_ex_spy_median"] == 2.0 and rv["outside_map"] == 1, json.dumps(net, ensure_ascii=False))
    check("검토: 수급 기록 갈라진 층 분포", rv["flow_split_layers"] == {"company": 1, "지도 밖": 1, "갈라진 곳 없음": 1}, str(rv["flow_split_layers"]))


def test_handoff_series():
    import handoff as ho
    ps = ho.parse_series("L3_SEC_NETWORK/SPY 20일")
    check("주간 넘김: 지도 마디 id를 check.series로 읽음", ps and ps["a"] == "L3_SEC_NETWORK" and ps["b"] == "SPY" and ps["n"] == 20, str(ps))


def main():
    for fn in (test_sets, test_peers_fine, test_fallback_and_mixed, test_layers, test_tags, test_basket_and_day, test_pullback_ref, test_review, test_handoff_series):
        try:
            fn()
        except Exception as e:
            import traceback
            traceback.print_exc()
            check(f"{fn.__name__} 예외 없음", False, f"{type(e).__name__}: {e}")
    bad = [r for r in RESULTS if not r[1]]
    print(f"\n시험 {len(RESULTS)}개 · 통과 {len(RESULTS) - len(bad)} · 실패 {len(bad)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
