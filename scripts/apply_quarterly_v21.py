"""2027-Q1 분기 개정 v2.1 적용기 (2026-12-14 · 지시서 quarterly_amend_v21 + 결정 1차·2차)
python scripts/apply_quarterly_v21.py [--qualifier] [--dry-run]

숫자는 모두 Python 계산값(docs/reports/qamend_20261214/decisions_calc.json · decisions2_calc.json)을 그대로 써요.
- SMH 가격 킬 3개 삭제(BASE_K_P1·PIVOT_K_P1·STRESS_K_P1)
- PIVOT_M1·SLOW_K_P1 → 측정 전용 축 SEMI_LEAD(SMH 발행 뒤 누적 SPY 대비 초과수익) ≥ +16.70%p
- BASE_T_A1·PIVOT_K_A1 4.95 → 4.92 (2년물 1년 최고 종가 2026-09-28)
- STRESS_T_A2·BASE_K_A4 0.80 → 0.795 (2025-04-07 앞뒤 5거래일 HYG/IEF 최저 종가 2025-04-04)
- 모든 시장 시계열 조건에 level_reason + reason_kind
- 바뀐 숫자를 인용한 문장·그림 숫자, Python 생성 규칙 줄(rule_line) 다시 생성
- v2를 meta.superseded[]로 옮기고(retired_ids로 SMH 5개 채점 멈춤) lock_sha256 다시 계산
--qualifier: '모든 갈래 문턱 가운데 가장 가깝다' 문구를 '베팅을 깨는 쪽 문턱 가운데'로 고침(사용자 결정 대기 항목)
"""
import argparse, copy, datetime as dt, json, os, re, sys
sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import quarterly_engine as qe

Q_PATH = os.path.join(ROOT, "data", "quarterly", "2027-Q1.json")
ARCHIVE_REL = "data/quarterly/2027-Q1_v2.json"
CALC1 = os.path.join(ROOT, "docs", "reports", "qamend_20261214", "decisions_calc.json")
CALC2 = os.path.join(ROOT, "docs", "reports", "qamend_20261214", "decisions2_calc.json")
REASONS = os.path.join(ROOT, "docs", "reports", "qamend_20261214", "reasons_draft_opus.json")
CHANGE_OUT = os.path.join(ROOT, "docs", "reports", "qamend_20261214", "change_table.json")

RETIRED = ["BASE_K_P1", "PIVOT_K_P1", "STRESS_K_P1", "PIVOT_M1", "SLOW_K_P1"]
DELETED = ["BASE_K_P1", "PIVOT_K_P1", "STRESS_K_P1"]
RETIRED_NOTE = "근거 없는 조건이라 12/14 개정에서 뺐어요"


def get_path(doc, path):
    cur = doc
    for tok in re.findall(r"[^.\[\]]+|\[\d+\]", path):
        cur = cur[int(tok[1:-1])] if tok.startswith("[") else cur[tok]
    return cur


def set_path(doc, path, value):
    toks = re.findall(r"[^.\[\]]+|\[\d+\]", path)
    cur = doc
    for tok in toks[:-1]:
        cur = cur[int(tok[1:-1])] if tok.startswith("[") else cur[tok]
    last = toks[-1]
    if last.startswith("["):
        cur[int(last[1:-1])] = value
    else:
        cur[last] = value


def all_conds(doc):
    for pb in doc["playbooks"]:
        for blk in ("kill_switch", "activation_trigger", "milestones"):
            for kind in ("price", "auto"):
                for c in ((pb.get(blk) or {}).get(kind) or []):
                    yield pb["id"], blk, kind, c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--qualifier", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    v2 = json.load(open(Q_PATH, encoding="utf-8"))
    if (v2.get("meta") or {}).get("revision") != "v2":
        print(f"[중단] 지금 분기 파일 revision이 v2가 아니에요({(v2.get('meta') or {}).get('revision')}).", file=sys.stderr)
        sys.exit(2)
    calc1 = json.load(open(CALC1, encoding="utf-8"))
    calc2 = json.load(open(CALC2, encoding="utf-8"))
    opus = {r["id"]: r for r in json.load(open(REASONS, encoding="utf-8"))["reasons"]}

    semi = round(float(calc1["SEMI_LEAD_60d"]["p80_top20_boundary_pp"]), 2)          # 16.7
    semi_n = calc1["SEMI_LEAD_60d"]["n"]
    y2_lvl = float(calc2["B_BASE_T_A1"]["level"])                                       # 4.92
    y2_date = calc2["B_BASE_T_A1"]["max"][0]                                            # 2026-09-28
    hy_lo_date, hy_lo_raw = calc2["A_STRESS_T_A2"]["min"]                               # 2025-04-04, 0.79495
    hy_lvl = round(float(hy_lo_raw), 3)                                                 # 0.795
    hy_now = float(calc2["A_STRESS_T_A2"]["asof_ratio"])                                # 0.8298
    hy_dist = round((hy_now - hy_lvl) / hy_now * 100.0, 1)                              # 4.2
    fed = calc1["BASE_T_A1"]["DFEDTARU_asof"][1]                                        # 4.25
    panw_d = calc1["BASE_M1"]["yahoo_52w_intraday_high"][0]
    ftnt_d = calc1["BASE_M2"]["yahoo_52w_intraday_high"][0]
    print(f"[숫자] SEMI_LEAD {semi}%p(n={semi_n}) · 2년물 {y2_lvl}%({y2_date}) · HYG/IEF {hy_lvl}({hy_lo_date}, 원값 {hy_lo_raw}) · 거리 {hy_dist}% · 정책금리 상단 {fed}%")

    doc = copy.deepcopy(v2)
    changes = []

    def log(key, before, after, requested_by):
        changes.append({"key": key, "before": before, "after": after, "requested_by": requested_by})

    # 1) 조건
    for pb in doc["playbooks"]:
        for blk in ("kill_switch", "activation_trigger", "milestones"):
            for kind in ("price", "auto"):
                arr = (pb.get(blk) or {}).get(kind)
                if not isinstance(arr, list):
                    continue
                keep = []
                for c in arr:
                    if c["id"] in DELETED:
                        log(f"{pb['id']}.{blk}.{kind}.{c['id']}", f"{c['target']} {c['level']} {c['direction']} {c['days']}일", "삭제", "지시서 1장(SMH 가격 킬 삭제)")
                        continue
                    keep.append(c)
                pb[blk][kind] = keep

    reasons = {
        "BASE_T_A1": ("history", f"2년물 1년 최고 종가 {y2_lvl}%({y2_date}) 위에서 5일 버티면, 시장이 올해 어느 때보다 높은 금리 경로를 가격에 넣은 거예요. 12/10 인상 뒤 정책금리 상단 {fed}%에 25bp를 더한 자리는 이미 넘어 있어 쓰지 않았어요."),
        "PIVOT_K_A1": ("history", f"완화 길이 켜진 뒤 2년물이 다시 1년 최고 종가 {y2_lvl}%({y2_date}) 위에서 5일 머물면, 인하 전제와 반대로 금리가 올해 최고를 넘은 것이라 이 길을 접어요. 기본 길 켜기 문턱(BASE_T_A1)과 같은 자리예요."),
        "STRESS_T_A2": ("consistency", f"가산금리 3년 최고 4.61%(2025-04-07) 앞뒤 5거래일 가운데 HYG/IEF 최저 종가 {hy_lvl}({hy_lo_date})예요. 같은 충격 때보다 더 나빠졌는지를 가산금리 문턱(STRESS_T_A1)과 같은 뜻으로 재요."),
        "BASE_K_A4": ("consistency", None),   # 기존 문장 유지(STRESS 켜기 문턱과 같게)
        "BASE_M1": ("structure", f"PANW 52주 장중 고점 $481.24({panw_d})를 종가로 넘는지 봐요. 12월에 밀린 부분을 소화하고 추세가 이어지는지 확인하는 자리예요."),
        "BASE_M2": ("structure", f"FTNT 52주 장중 고점 $197.13({ftnt_d})을 종가로 넘는지 봐요. 10월 급락 전 고점을 되찾는지 확인하는 자리예요."),
        "PIVOT_M1": ("history", f"SMH의 지난 3년 60거래일 SPY 대비 초과수익 분포({semi_n}개)에서 상위 20% 경계 +{semi}%p예요. 발행 뒤 반도체가 시장을 이만큼 앞서면 주도권을 되찾은 것으로 봐요."),
        "SLOW_K_P1": ("history", f"SMH의 지난 3년 60거래일 SPY 대비 초과수익 분포({semi_n}개)에서 상위 20% 경계 +{semi}%p예요. 둔화 길이 켜진 뒤 반도체가 발행 뒤 시장을 이만큼 3일 앞서면 둔화 전제와 맞지 않아 접어요."),
        "STRESS_T_A1": ("history", None),     # opus 초안: 3년 최고 4.61%(2025-04-07) 위
    }
    level_change = {"BASE_T_A1": y2_lvl, "PIVOT_K_A1": y2_lvl, "STRESS_T_A2": hy_lvl, "BASE_K_A4": hy_lvl}
    by_decision = {"BASE_T_A1": "2차 결정 B", "PIVOT_K_A1": "2차 결정 B", "STRESS_T_A2": "2차 결정 A", "BASE_K_A4": "2차 결정 A"}

    unresolved = []
    for pid, blk, kind, c in all_conds(doc):
        cid = c["id"]
        if cid in ("PIVOT_M1", "SLOW_K_P1"):
            before = f"{c['target']} {c['level']} {c['direction']} {c['days']}일"
            c["target"] = "SEMI_LEAD"
            c["level"] = semi
            c["direction"] = "above"
            log(f"{pid}.{blk}.{kind}.{cid}", before, f"SEMI_LEAD {semi} above {c['days']}일", "2차 결정 C(측정 전용 축)")
        if cid in level_change and c["level"] != level_change[cid]:
            log(f"{pid}.{blk}.{kind}.{cid}.level", c["level"], level_change[cid], by_decision[cid])
            c["level"] = level_change[cid]
        old_reason = str(c.get("level_reason") or "").strip()
        if cid in reasons:
            kind_r, txt = reasons[cid]
            if txt is None:
                txt = old_reason or (opus.get(cid) or {}).get("level_reason") or ""
        elif cid in opus and opus[cid].get("resolved"):
            kind_r = opus[cid]["reason_kind"]
            txt = old_reason or opus[cid]["level_reason"]
        else:
            unresolved.append(cid)
            continue
        if not txt:
            unresolved.append(cid)
            continue
        if txt != old_reason:
            log(f"{pid}.{blk}.{kind}.{cid}.level_reason", old_reason or None, txt, "지시서 0장(근거 한 줄)")
        log(f"{pid}.{blk}.{kind}.{cid}.reason_kind", c.get("reason_kind"), kind_r, "지시서 0장(근거 종류)")
        c["level_reason"] = txt
        c["reason_kind"] = kind_r
    if unresolved:
        print(f"[중단] 근거를 못 댄 조건: {unresolved}", file=sys.stderr)
        sys.exit(3)

    doc["measure_axes"] = {"SEMI_LEAD": ["SMH"]}
    log("measure_axes", None, {"SEMI_LEAD": ["SMH"]}, "2차 결정 C")

    # 2) 문장·그림 숫자 (승인된 변경)
    near = f"약 {hy_dist}%"
    hy_s = f"{hy_lvl:g}"           # '0.795'
    y2_s = f"{y2_lvl:g}"
    text_edits = [
        ("header.subhead", "HYG/IEF 0.80이에요.", f"HYG/IEF {hy_s}예요.", "2차 결정 A"),
        ("header.macro_strip[2].text", "STRESS 켜기 문턱 0.80까지 약 3.6%만", f"STRESS 켜기 문턱 {hy_s}까지 {near}만", "2차 결정 A"),
        ("header.market_belief_axis.if_market_right", "HYG/IEF 0.80에서", f"HYG/IEF {hy_s}에서", "2차 결정 A"),
        ("playbooks[3].one_liner", "켜기 문턱 0.80에", f"켜기 문턱 {hy_s}에", "2차 결정 A"),
        ("outline.structure_reason", "(HYG/IEF 0.80)", f"(HYG/IEF {hy_s})", "2차 결정 A"),
        ("outline.chapters[6].title", "HYG/IEF 0.80이에요", f"HYG/IEF {hy_s}예요", "2차 결정 A"),
        ("outline.chapters[6].claim", "HYG/IEF 0.80이에요. 지금 0.8298이라 약 3.6%만", f"HYG/IEF {hy_s}예요. 지금 0.8298이라 {near}만", "2차 결정 A"),
        ("outline.chapters[6].figure_slots[0]", "HYG/IEF 0.80이 가장", f"HYG/IEF {hy_s}가 가장", "2차 결정 A"),
        ("outline.chapters[6].figure_slots[0]", "0.8298→0.80,", f"0.8298→{hy_s},", "2차 결정 A"),
        ("outline.chapters[6].figure_slots[0]", "4.30/4.95", f"4.30/{y2_s}", "2차 결정 B"),
        ("outline.chapters[8].claim", "HYG/IEF 0.80은", f"HYG/IEF {hy_s}는", "2차 결정 A"),
        ("story_blocks[170].text", "HYG/IEF 0.80이에요", f"HYG/IEF {hy_s}예요", "2차 결정 A"),
        ("story_blocks[171].text", "가격 비율) 0.80이에요. 지금 0.8298이라 남은 거리는 약 3.6%뿐", f"가격 비율) {hy_s}예요. 지금 0.8298이라 남은 거리는 {near}뿐", "2차 결정 A"),
        ("story_blocks[178].text", "문턱까지 남은 약 3.6%는", f"문턱까지 남은 {near}는", "2차 결정 A"),
        ("story_blocks[241].text", "신용 체온계가 0.80에서", f"신용 체온계가 {hy_s}에서", "2차 결정 A"),
        ("story_blocks[180].transitions[0].rule", "HYG/IEF가 0.80 아래", f"HYG/IEF가 {hy_s} 아래", "2차 결정 A"),
        ("story_blocks[197].text", "SMH가 480 위에서 종가로 마감하면 반도체가 주도권을 되찾은 것으로 봐요.",
         f"반도체(SMH)가 발행 뒤 SPY보다 {semi:g}%p 이상 앞서면 반도체가 주도권을 되찾은 것으로 봐요.", "지시서 2장(SMH 인용 문장) · 2차 결정 C"),
        ("story_blocks[207].rows[4][2]", "HYG/IEF가 0.80 쪽", f"HYG/IEF가 {hy_s} 쪽", "2차 결정 A"),
        ("story_blocks[210].text", "HYG/IEF가 0.80 쪽", f"HYG/IEF가 {hy_s} 쪽", "2차 결정 A"),
        ("story_blocks[237].text", "0.80까지 약 3.6%만", f"{hy_s}까지 {near}만", "2차 결정 A"),
        ("story_blocks[239].rows[0][1]", "HYG/IEF 0.80 하향", f"HYG/IEF {hy_s} 하향", "2차 결정 A"),
        ("story_blocks[239].rows[4][1]", "2년물 4.95% 상회", f"2년물 {y2_s}% 상회", "2차 결정 B"),
        ("story_blocks[239].caption", "HYG/IEF 0.80이고", f"HYG/IEF {hy_s}이고", "2차 결정 A"),
    ]
    qualifier_edits = [
        ("header.subhead", "다만 지금 가장 가까운 경계선은", "다만 지금 베팅을 깨는 쪽에서 가장 가까운 경계선은"),
        ("outline.structure_reason", "가장 가까운 경계선(HYG/IEF", "베팅을 깨는 쪽 가장 가까운 경계선(HYG/IEF"),
        ("outline.chapters[8].claim", "매일 보는 가장 가까운 경계선이에요.", "매일 보는, 베팅을 깨는 쪽 가장 가까운 경계선이에요."),
        ("story_blocks[32].text", "지금 가장 가까이 다가온 경계는 금리가 아니라 신용 쪽이에요", "지금 베팅을 깨는 쪽에서 가장 가까이 다가온 경계는 금리가 아니라 신용 쪽이에요"),
        ("story_blocks[174].text", "게이지 여섯 개를 나란히 놓으면 바늘이 문턱 바로 앞까지 온 건 HYG/IEF 하나예요.", "게이지 여섯 개를 나란히 놓으면 베팅을 깨는 쪽에서 바늘이 문턱 가장 앞까지 온 건 HYG/IEF예요."),
        ("story_blocks[239].rows[0][1]", "· 가장 가까운 경계", "· 베팅을 깨는 쪽 가장 가까운 경계"),
        ("story_blocks[239].caption", "지금 가장 가까운 경계는 HYG/IEF", "베팅을 깨는 쪽에서 지금 가장 가까운 경계는 HYG/IEF"),
        ("header.macro_strip[2].text", "지금 모든 갈래 문턱 중 가장 가까운 경계선이에요.", "베팅을 깨는 쪽 문턱 가운데 지금 가장 가까운 경계선이에요."),
        ("outline.chapters[6].claim", "모든 갈래 문턱 가운데 가장 가까워요.", "베팅을 깨는 쪽 문턱 가운데 가장 가까워요."),
        ("outline.chapters[6].figure_slots[0]", "모든 문턱 중 HYG/IEF", "베팅을 깨는 쪽 문턱 중 HYG/IEF"),
        ("story_blocks[171].text", "모든 갈래 문턱 가운데 가장 가까워요.", "베팅을 깨는 쪽 문턱 가운데 가장 가까워요."),
        ("story_blocks[237].text", "모든 경계선 가운데 지금 가장 가까운 선이에요.", "베팅을 깨는 쪽 경계선 가운데 지금 가장 가까운 선이에요."),
        ("story_blocks[173].caption", "게이지 여섯 개 가운데 바늘이 문턱 바로 앞까지 온 건 HYG/IEF 하나예요. 금리와 고용은 아직 이야기를 바꿀 자리에 오지 않았어요.",
         f"베팅을 깨는 쪽 게이지 가운데 바늘이 문턱에 가장 가까운 건 HYG/IEF예요. 2년물 위 경계({y2_s}%)는 더 가깝지만 넘으면 지금 길이 굳어지는 쪽이고, 고용은 아직 이야기를 바꿀 자리에 오지 않았어요."),
    ]
    edits = list(text_edits) + ([(p, o, n, "결정 대기: 가장 가까운 문턱 문구") for p, o, n in qualifier_edits] if args.qualifier else [])
    for path, old, new, why in edits:
        s = get_path(doc, path)
        if s.count(old) != 1:
            print(f"[중단] 문장 고칠 자리를 정확히 1번 찾지 못했어요: {path} · '{old}' ({s.count(old)}번)", file=sys.stderr)
            sys.exit(4)
        set_path(doc, path, s.replace(old, new))
        log(path, old, new, why)

    # 그림 숫자
    g = doc["story_blocks"][173]
    assert g["type"] == "threshold_gauges"
    for gg in g["gauges"]:
        if gg["id"] == "HYG_IEF":
            log("story_blocks[173].gauges[HYG_IEF]", {"threshold": gg["threshold"], "distance_note": gg.get("distance_note")}, {"threshold": hy_lvl, "distance_note": near}, "2차 결정 A")
            gg["threshold"], gg["distance_note"] = hy_lvl, near
        if gg["id"] == "US02Y_HIGH":
            log("story_blocks[173].gauges[US02Y_HIGH].threshold", gg["threshold"], y2_lvl, "2차 결정 B")
            gg["threshold"] = y2_lvl
    c176 = doc["story_blocks"][176]
    assert c176["type"] == "compare_chart"
    for tl in c176["threshold_lines"]:
        if tl["series"] == "HYG/IEF":
            log("story_blocks[176].threshold_lines[HYG/IEF]", {"value": tl["value"], "label": tl["label"]}, {"value": hy_lvl, "label": hy_s}, "2차 결정 A")
            tl["value"], tl["label"] = hy_lvl, hy_s

    # Python 생성 규칙 줄 다시 생성 (기존에도 format_rule_line 생성문과 같았던 블록만)
    b187 = doc["story_blocks"][187]
    assert b187.get("rule_ids") == ["BASE_K_P1"]
    new_ids = [c["id"] for c in (doc["playbooks"][0]["kill_switch"].get("price") or []) + (doc["playbooks"][0]["kill_switch"].get("auto") or [])]
    log("story_blocks[187].rule_ids", b187["rule_ids"], new_ids, "지시서 1장(삭제한 BASE_K_P1 자리)")
    b187["rule_ids"] = new_ids
    for k in ("level", "basis"):
        if k in b187:
            log(f"story_blocks[187].{k}", b187[k], None, "지시서 1장(삭제한 BASE_K_P1의 숫자)")
            b187.pop(k)
    for i in (182, 184, 186, 187, 188):
        b = doc["story_blocks"][i]
        old_gen = qe.format_rule_line(v2, b["playbook_id"], b["kind"])
        assert old_gen.strip() == str(v2["story_blocks"][i]["text"]).strip(), f"block {i} 원래 생성문과 다름"
        new_txt = qe.format_rule_line(doc, b["playbook_id"], b["kind"])
        if new_txt != b["text"]:
            log(f"story_blocks[{i}].text(rule_line 생성)", b["text"], new_txt, "조건 변경에 따른 Python 생성문")
            b["text"] = new_txt

    # 3) 메타 · 개정 이력 · 잠금
    m = doc["meta"]
    kst = dt.timezone(dt.timedelta(hours=9))
    now = dt.datetime.now(kst).isoformat(timespec="seconds")
    v2m = v2["meta"]
    sup_v2 = {
        "revision": "v2",
        "published_at": str(v2m.get("published_at") or "")[:10],   # v1 항목과 같은 날짜 표기(전체 시각은 보관본 archive_file에)
        "superseded_at": now[:10],
        "base_asof": str(v2m.get("asof") or "2026-12-11")[:10],
        "lock_sha256": v2m.get("lock_sha256"),
        "title": v2m.get("title"),
        "probabilities": {p["id"]: p.get("probability") for p in v2["playbooks"]},
        "reason": ("v2.1 근거 개정(12/14): 문턱마다 '왜 이 숫자인가' 한 줄과 근거 종류(사건·과거 분포·가격 자리·다른 조건과 맞춤)를 달고, 근거 없는 SMH 가격 조건 5개를 뺐어요"
                   f"(가격 킬 3개 삭제 · 이정표·둔화 킬 2개는 반도체의 발행 뒤 SPY 대비 초과수익 +{semi:g}%p로 교체). "
                   f"2년물 위 문턱 4.95→{y2_s}%(1년 최고 종가), HYG/IEF 문턱 0.80→{hy_s}(2025년 4월 신용 충격 최저). 확률·큰 예측은 그대로예요."),
        "archive_file": ARCHIVE_REL,
        "retired_ids": list(RETIRED),
        "retired_note": RETIRED_NOTE,
        "playbooks_conditions": [
            {"id": p["id"], "state": p.get("state"), "probability": p.get("probability"),
             "kill_switch": copy.deepcopy(p.get("kill_switch")), "activation_trigger": copy.deepcopy(p.get("activation_trigger")),
             "milestones": copy.deepcopy(p.get("milestones"))}
            for p in v2["playbooks"]
        ],
    }
    m["superseded"] = list(m.get("superseded") or []) + [sup_v2]
    log("meta.superseded[+]", None, {k: v for k, v in sup_v2.items() if k != "playbooks_conditions"}, "지시서 3장(개정 경로)")
    log("meta.revision", m.get("revision"), "v2.1", "지시서 3장")
    m["revision"] = "v2.1"
    log("meta.published_at", m.get("published_at"), now, "지시서 3장(개정 발행 시각)")
    m["published_at"] = now
    new_lock = qe.compute_lock_sha256(doc)
    log("meta.lock_sha256", m.get("lock_sha256"), new_lock, "지시서 3장(잠금 다시 계산)")
    m["lock_sha256"] = new_lock

    print(f"[변경] {len(changes)}건 · 새 잠금 {new_lock[:16]} · 개정 시각 {now}")
    if args.dry_run:
        print("[dry-run] 파일을 쓰지 않았어요.")
        return
    arch = os.path.join(ROOT, *ARCHIVE_REL.split("/"))
    if not os.path.exists(arch):
        json.dump(v2, open(arch, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    json.dump(doc, open(Q_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    json.dump({"generated_at": now, "qualifier_applied": bool(args.qualifier), "changes": changes},
              open(CHANGE_OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"[저장] {Q_PATH} · {arch} · {CHANGE_OUT}")


if __name__ == "__main__":
    main()
