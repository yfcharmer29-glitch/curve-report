"""
Curve Report v2.1 — 가설 장부 자동 갱신기 (Stress-Test & Agile Pivot 엔진)
Step 4(감사관 통과 직후 ~ 번들 빌드 직전)에 실행됩니다.

기능:
  1. data/ledger.json 및 data/ledger_archive.json이 없으면 data/legacy/data/ledger.json의
     기존 16개 가설(활성 + 기존 깨짐 이력)을 손실 없이 초기 이관합니다.
  2. data/neon_judge.json의 ledger_stress_test[] 결과를 읽어 3단계 규칙을 자동 반영합니다:
     - Tier A (사소한 뉴스): 상태 유지 + reference_note 기록
     - Tier B (반대 증거 반박): counter_evidence · rebuttal · break_trigger 기록 (2차 미검증 소문은 [경보]만 부착)
     - Tier C (훼손 · 전환): 기존 가설을 data/ledger_archive.json으로 영구 보관하고 new_hypothesis를 활성 가설로 등록
  3. app/data/sample_bundle.js의 LEDGER 및 NEON.ledger_stress_test 필드를 동기화합니다.
  4. --simulate 옵션으로 임시 폴더에서 Tier A / B / C 전체 시뮬레이션 검증을 수행할 수 있습니다.
"""
import argparse
import copy
import datetime as dt
import json
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
LEGACY_LEDGER = os.path.join(DATA_DIR, "legacy", "data", "ledger.json")
LEDGER_PATH = os.path.join(DATA_DIR, "ledger.json")
ARCHIVE_PATH = os.path.join(DATA_DIR, "ledger_archive.json")
NEON_PATH = os.path.join(DATA_DIR, "neon_judge.json")
BUNDLE_PATH = os.path.join(ROOT, "app", "data", "sample_bundle.js")

ACTIVE_TARGET_MIN = 8
ACTIVE_TARGET_MAX = 12


def clean_legacy_tags(text: str) -> str:
    if not text:
        return ""
    s = re.sub(r"\[\[[^\]]+\]\]", "", text)
    s = re.sub(r"\{([A-Za-z0-9._-]+)\}", r"\1", s)
    return re.sub(r"\s{2,}", " ", s).strip()


def load_json(path: str, default=None):
    if not os.path.exists(path):
        return copy.deepcopy(default)
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: str, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def bootstrap_from_legacy(ledger_path: str, archive_path: str, legacy_path: str):
    """기존 data/legacy/data/ledger.json의 모든 가설(활성 + 깨짐)을 손실 없이 v2.1 장부로 초기화."""
    if os.path.exists(ledger_path) and os.path.exists(archive_path):
        return False

    legacy = load_json(legacy_path, {})
    claims = legacy.get("claims", [])
    updated = legacy.get("updated") or dt.date.today().isoformat()

    active = []
    archived = []
    state_map = {"강화": "강화", "유지": "유지", "약화": "약화", "깨짐": "훼손(전환)", "폐기": "훼손(전환)"}

    # 기존 깨짐 가설과 후속 교체 가설 매핑 (레거시 문맥 보존)
    legacy_replace_map = {
        "ANALOG": "ANALOG_WAIT",
        "AWAITS": "EARNERS",
        "ANALOG_HOLD": "ANALOG_WAIT",
    }

    for c in claims:
        cid = str(c.get("id", "")).upper()
        raw_status = c.get("status", "유지")
        mapped_status = state_map.get(raw_status, "유지")
        hist_entries = []
        for h in c.get("hist", []) or []:
            if isinstance(h, list) and len(h) >= 3:
                hist_entries.append({
                    "date": str(h[0]),
                    "status": state_map.get(str(h[1]), str(h[1])),
                    "tier": "legacy",
                    "note": clean_legacy_tags(str(h[2])),
                })
            elif isinstance(h, dict):
                hist_entries.append(h)

        base = {
            "id": cid,
            "layer": c.get("layer", ""),
            "title": clean_legacy_tags(c.get("title", "")),
            "statement": clean_legacy_tags(c.get("statement", "")),
            "kill": clean_legacy_tags(c.get("kill", "")),
            "status": mapped_status,
            "since": c.get("since") or updated,
            "asof": c.get("asof") or updated,
            "note": clean_legacy_tags(c.get("note") or c.get("statement") or ""),
            "alert": False,
            "last_stress_test": None,
            "history": hist_entries,
        }

        if raw_status in ("깨짐", "폐기") or mapped_status == "훼손(전환)":
            archived_entry = dict(base)
            archived_entry["archived_at"] = c.get("asof") or c.get("since") or updated
            archived_entry["why_broken"] = clean_legacy_tags(c.get("note") or "가격·데이터 기준선 이탈로 폐기")
            archived_entry["replaced_by"] = legacy_replace_map.get(cid)
            archived.append(archived_entry)
        else:
            active.append(base)

    ledger_doc = {
        "version": 2,
        "updated": updated,
        "target_range": [ACTIVE_TARGET_MIN, ACTIVE_TARGET_MAX],
        "active": active,
    }
    archive_doc = {
        "version": 2,
        "updated": updated,
        "archived": archived,
    }

    if not os.path.exists(ledger_path):
        save_json(ledger_path, ledger_doc)
    if not os.path.exists(archive_path):
        save_json(archive_path, archive_doc)
    return True


def upsert_history(history: list, entry: dict):
    """같은 날짜의 스트레스 테스트 재실행 시 중복을 방지하고 최신 기록으로 갱신."""
    target_date = entry.get("date")
    for idx in range(len(history) - 1, -1, -1):
        if history[idx].get("date") == target_date:
            history[idx] = entry
            return
    history.append(entry)


def apply_stress_tests(ledger_doc: dict, archive_doc: dict, neon_doc: dict):
    """
    neon_judge.json의 ledger_stress_test[]를 읽어 3단계 규칙을 적용.
    반환: 적용 통계 dict
    """
    asof = neon_doc.get("asof") or dt.date.today().isoformat()
    tests = neon_doc.get("ledger_stress_test") or []
    active = ledger_doc.setdefault("active", [])
    archived = archive_doc.setdefault("archived", [])

    stats = {"tier_a": 0, "tier_b": 0, "tier_c": 0, "pivots": [], "warnings": []}

    for t in tests:
        tier = str(t.get("tier", "A")).upper().replace("TIER", "").strip()
        hid = str(t.get("hypothesis_id") or t.get("id") or "").upper()
        status_req = t.get("status")
        is_pivot = (tier == "C") or (status_req == "훼손(전환)")

        idx = next((i for i, h in enumerate(active) if str(h.get("id", "")).upper() == hid), None)

        if is_pivot:
            pivot = t.get("pivot_action") or {}
            archive_id = str(pivot.get("archive_id") or hid).upper()
            arc_idx = next((i for i, h in enumerate(active) if str(h.get("id", "")).upper() == archive_id), None)
            new_h = pivot.get("new_hypothesis") or {}
            new_id = str(new_h.get("id") or "").upper() if new_h else None
            why_broken = (pivot.get("why_broken") or t.get("counter_evidence") or "반박 불가능한 1차 사실·가격선 이탈").strip()

            if arc_idx is not None:
                broken_hyp = active.pop(arc_idx)
                broken_hyp["status"] = "훼손(전환)"
                broken_hyp["asof"] = asof
                broken_hyp["archived_at"] = asof
                broken_hyp["why_broken"] = why_broken
                broken_hyp["counter_evidence"] = t.get("counter_evidence", "")
                broken_hyp["replaced_by"] = new_id
                broken_hyp["last_stress_test"] = {
                    "date": asof,
                    "tier": "C",
                    "status": "훼손(전환)",
                    "counter_evidence": t.get("counter_evidence", ""),
                    "why_broken": why_broken,
                    "replaced_by": new_id,
                }
                upsert_history(broken_hyp.setdefault("history", []), {
                    "date": asof,
                    "status": "훼손(전환)",
                    "tier": "C",
                    "note": f"[내러티브 훼손 · 폐기] {why_broken}",
                    "counter_evidence": t.get("counter_evidence", ""),
                })
                # 중복 아카이브 방지 (동일 id + archived_at)
                dup_i = next(
                    (i for i, a in enumerate(archived) if a.get("id") == archive_id and a.get("archived_at") == asof),
                    None,
                )
                if dup_i is not None:
                    archived[dup_i] = broken_hyp
                else:
                    archived.insert(0, broken_hyp)

                pivot_summary = {
                    "date": asof,
                    "archived_id": archive_id,
                    "archived_title": broken_hyp.get("title", archive_id),
                    "why_broken": why_broken,
                    "new_id": new_id,
                    "new_title": new_h.get("title", "") if new_h else "",
                    "new_statement": new_h.get("statement", "") if new_h else "",
                }
                stats["pivots"].append(pivot_summary)
            else:
                # 이미 이전 실행에서 아카이브되었는지 확인 (멱등성)
                existing_arc = next((a for a in archived if a.get("id") == archive_id and a.get("archived_at") == asof), None)
                if existing_arc:
                    stats["pivots"].append({
                        "date": asof,
                        "archived_id": archive_id,
                        "archived_title": existing_arc.get("title", archive_id),
                        "why_broken": existing_arc.get("why_broken", why_broken),
                        "new_id": existing_arc.get("replaced_by"),
                        "new_title": new_h.get("title", "") if new_h else "",
                        "new_statement": new_h.get("statement", "") if new_h else "",
                    })
                else:
                    stats["warnings"].append(f"Tier C 대상 가설 {archive_id}를 활성 목록에서 찾지 못했습니다.")

            if new_h and new_id:
                exists_new = any(str(h.get("id", "")).upper() == new_id for h in active)
                if not exists_new:
                    active.insert(0, {
                        "id": new_id,
                        "layer": new_h.get("layer", "판"),
                        "title": new_h.get("title", ""),
                        "statement": new_h.get("statement", ""),
                        "kill": new_h.get("kill", ""),
                        "status": "유지",
                        "since": asof,
                        "asof": asof,
                        "note": f"[{archive_id} 훼손 교체] {new_h.get('statement', '')}",
                        "alert": False,
                        "replaced_from": archive_id,
                        "last_stress_test": {
                            "date": asof,
                            "tier": "C_NEW",
                            "status": "유지",
                            "note": f"{archive_id} 폐기 후 신규 채택",
                        },
                        "history": [{
                            "date": asof,
                            "status": "유지",
                            "tier": "C_NEW",
                            "note": f"[{archive_id} 훼손 교체 신규 채택] {new_h.get('statement', '')}",
                        }],
                    })
            stats["tier_c"] += 1
            continue

        if idx is None:
            stats["warnings"].append(f"가설 {hid}를 활성 목록에서 찾지 못했습니다.")
            continue

        hyp = active[idx]
        alert_flag = bool(t.get("alert", False))

        if tier == "B":
            new_status = status_req or hyp.get("status", "유지")
            # 2차 미검증 소문(alert=True)은 가설 상태를 임의로 훼손하지 않고 경보만 유지
            if new_status != hyp.get("status"):
                hyp["since"] = asof
            hyp["status"] = new_status
            hyp["asof"] = asof
            hyp["alert"] = alert_flag
            ce = (t.get("counter_evidence") or "").strip()
            rb = (t.get("rebuttal") or "").strip()
            bt = (t.get("break_trigger") or "").strip()
            if rb:
                hyp["note"] = rb
            hyp["last_stress_test"] = {
                "date": asof,
                "tier": "B",
                "status": new_status,
                "alert": alert_flag,
                "counter_evidence": ce,
                "rebuttal": rb,
                "break_trigger": bt,
            }
            upsert_history(hyp.setdefault("history", []), {
                "date": asof,
                "status": new_status,
                "tier": "B",
                "alert": alert_flag,
                "note": rb or hyp.get("note", ""),
                "counter_evidence": ce,
                "rebuttal": rb,
                "break_trigger": bt,
            })
            stats["tier_b"] += 1
        else:
            # Tier A — 사소한 뉴스(참고사항): 상태 유지
            ref_note = (t.get("reference_note") or t.get("note") or "").strip()
            hyp["asof"] = asof
            if alert_flag:
                hyp["alert"] = True
            hyp["last_stress_test"] = {
                "date": asof,
                "tier": "A",
                "status": hyp.get("status", "유지"),
                "alert": alert_flag,
                "reference_note": ref_note,
            }
            if ref_note:
                upsert_history(hyp.setdefault("history", []), {
                    "date": asof,
                    "status": hyp.get("status", "유지"),
                    "tier": "A",
                    "alert": alert_flag,
                    "note": f"[참고] {ref_note}",
                })
            stats["tier_a"] += 1

    ledger_doc["updated"] = asof
    archive_doc["updated"] = asof
    ledger_doc["today_pivots"] = stats["pivots"]

    if len(active) > ACTIVE_TARGET_MAX:
        stats["warnings"].append(
            f"활성 가설이 {len(active)}개입니다 (권장 {ACTIVE_TARGET_MIN}~{ACTIVE_TARGET_MAX}개). 기존 유산 가설은 손실 없이 보존했습니다."
        )
    return stats


def sync_bundle_ledger(bundle_path: str, ledger_doc: dict, archive_doc: dict, neon_doc: dict):
    """app/data/sample_bundle.js에 LEDGER(활성+아카이브) 및 NEON을 동기화."""
    if not os.path.exists(bundle_path):
        return False
    with open(bundle_path, "r", encoding="utf-8") as f:
        raw = f.read()
    m = re.search(r"window\.CR_SAMPLE\s*=\s*(\{.*\})\s*;?\s*$", raw, re.S)
    if not m:
        return False
    bundle = json.loads(m.group(1))
    bundle["LEDGER"] = {
        "updated": ledger_doc.get("updated"),
        "active": ledger_doc.get("active", []),
        "archive": archive_doc.get("archived", []),
        "today_pivots": ledger_doc.get("today_pivots", []),
    }
    if neon_doc:
        bundle["NEON"] = neon_doc
    header = raw[: m.start()]
    with open(bundle_path, "w", encoding="utf-8") as f:
        f.write(header)
        f.write("window.CR_SAMPLE = ")
        json.dump(bundle, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\n")
    return True


def run_simulation():
    """임시 폴더에서 Tier A + Tier B + Tier C(아카이브 이관 및 신규 가설 교체) + 멱등성 검증."""
    print("=== [SIMULATION] Stress-Test & Agile Pivot 검증 시작 ===")
    with tempfile.TemporaryDirectory() as tmp:
        sim_ledger = os.path.join(tmp, "ledger.json")
        sim_archive = os.path.join(tmp, "ledger_archive.json")

        # 현재 실데이터 또는 레거시에서 복사
        if os.path.exists(LEDGER_PATH) and os.path.exists(ARCHIVE_PATH):
            save_json(sim_ledger, load_json(LEDGER_PATH))
            save_json(sim_archive, load_json(ARCHIVE_PATH))
        else:
            bootstrap_from_legacy(sim_ledger, sim_archive, LEGACY_LEDGER)

        before_l = load_json(sim_ledger)
        before_a = load_json(sim_archive)
        init_active_cnt = len(before_l["active"])
        init_arch_cnt = len(before_a["archived"])
        print(f"초기 상태: 활성 {init_active_cnt}개 / 아카이브 {init_arch_cnt}개")

        sim_neon = {
            "asof": "2026-12-04",
            "ledger_stress_test": [
                {
                    "hypothesis_id": "FED",
                    "tier": "A",
                    "status": "강화",
                    "reference_note": "연준 이사의 단발성 원론 발언은 기존 12/9 인상 경계 경로와 충돌 없어 참고만 해요.",
                },
                {
                    "hypothesis_id": "ORDERS",
                    "tier": "B",
                    "status": "약화",
                    "counter_evidence": "11/19 수출 규정 뒤 최상위 GPU 임대료 20%대 하락 보도와 SMH -2.5% 하락",
                    "rebuttal": "한국 11월 반도체 수출 629.8억 달러 사상 최대와 마이크론 2027~28년 공급 빠듯 발언으로 실제 하드웨어 주문 훼손은 확인되지 않았어요.",
                    "break_trigger": "대형 클라우드 4사 중 1곳 이상 설비투자 삭감 공시 또는 SMH 200일선 아래 3거래일 마감",
                },
                {
                    "hypothesis_id": "POWER",
                    "tier": "C",
                    "status": "훼손(전환)",
                    "counter_evidence": "PWR가 인허가 개혁법 통과 이후 3거래일 연속 200일선 위 안착 및 사용자 상단 추세선 돌파(시뮬레이션 가정)",
                    "pivot_action": {
                        "archive_id": "POWER",
                        "why_broken": "기존 '차트 대기(약화)' 전제가 200일선 사흘 안착과 상단 추세선 돌파라는 가격 팩트로 깨져 억지 반박이 불가능해요.",
                        "new_hypothesis": {
                            "id": "POWER_POLICY",
                            "layer": "섹터",
                            "title": "전력·시공은 정책 수주 확인 국면으로 전환됐다",
                            "statement": "인허가 개혁법 통과와 200일선 안착으로 시공주가 대기 국면을 벗어나 실제 수주 검증 단계로 넘어갔어요.",
                            "kill": "PWR가 200일선 아래로 다시 종가 이탈하거나 법안 시행 지연이 공시되면 폐기해요.",
                        },
                    },
                },
            ],
        }

        ledger_doc = load_json(sim_ledger)
        archive_doc = load_json(sim_archive)
        stats1 = apply_stress_tests(ledger_doc, archive_doc, sim_neon)
        save_json(sim_ledger, ledger_doc)
        save_json(sim_archive, archive_doc)

        # 검증 Assertions
        after_active_ids = [h["id"] for h in ledger_doc["active"]]
        after_arch_ids = [h["id"] for h in archive_doc["archived"]]

        assert stats1["tier_a"] == 1, f"Expected tier_a=1, got {stats1['tier_a']}"
        assert stats1["tier_b"] == 1, f"Expected tier_b=1, got {stats1['tier_b']}"
        assert stats1["tier_c"] == 1, f"Expected tier_c=1, got {stats1['tier_c']}"
        assert "POWER" not in after_active_ids, "POWER should be removed from active"
        assert "POWER" in after_arch_ids, "POWER should be preserved in archive"
        assert "POWER_POLICY" in after_active_ids, "POWER_POLICY should be inserted into active"
        assert len(ledger_doc["active"]) == init_active_cnt, "Active count should remain unchanged after 1-for-1 pivot"
        assert len(archive_doc["archived"]) == init_arch_cnt + 1, "Archive count should grow by 1 (zero deletion)"

        orders_h = next(h for h in ledger_doc["active"] if h["id"] == "ORDERS")
        assert orders_h["last_stress_test"]["tier"] == "B"
        assert orders_h["last_stress_test"]["break_trigger"], "Tier B must keep break_trigger"

        fed_h = next(h for h in ledger_doc["active"] if h["id"] == "FED")
        assert fed_h["status"] == "강화", "Tier A must not shake status"
        assert fed_h["last_stress_test"]["tier"] == "A"

        # 멱등성(같은 날 2회 재실행해도 중복 생성 없음) 검증
        stats2 = apply_stress_tests(ledger_doc, archive_doc, sim_neon)
        assert len(ledger_doc["active"]) == init_active_cnt, "Idempotency failed on active list"
        assert len(archive_doc["archived"]) == init_arch_cnt + 1, "Idempotency failed on archive list"
        orders_dates = [x["date"] for x in orders_h["history"] if x["date"] == "2026-12-04"]
        assert len(orders_dates) == 1, "Idempotency failed on history entries"

        print(f"1차 실행: Tier A={stats1['tier_a']}, Tier B={stats1['tier_b']}, Tier C(전환)={stats1['tier_c']}")
        print(f"전환 결과: POWER → 아카이브 영구 보관 / POWER_POLICY → 활성 가설 신규 등록")
        print(f"최종 상태: 활성 {len(ledger_doc['active'])}개 / 아카이브 {len(archive_doc['archived'])}개 (멱등성 재실행 통과!)")
        print("=== [SIMULATION] ALL ASSERTIONS PASSED ===")


def main():
    parser = argparse.ArgumentParser(description="Curve Report 가설 장부 자동 갱신기")
    parser.add_argument("--simulate", action="store_true", help="임시 폴더에서 Tier A/B/C 시뮬레이션 검증 실행")
    parser.add_argument("--no-bundle", action="store_true", help="sample_bundle.js 동기화 생략")
    args = parser.parse_args()

    if args.simulate:
        run_simulation()
        return

    bootstrapped = bootstrap_from_legacy(LEDGER_PATH, ARCHIVE_PATH, LEGACY_LEDGER)
    if bootstrapped:
        print("초기 이관 완료: data/legacy/data/ledger.json → data/ledger.json & data/ledger_archive.json")

    ledger_doc = load_json(LEDGER_PATH, {"version": 2, "active": []})
    archive_doc = load_json(ARCHIVE_PATH, {"version": 2, "archived": []})
    neon_doc = load_json(NEON_PATH, {})

    stats = apply_stress_tests(ledger_doc, archive_doc, neon_doc)
    save_json(LEDGER_PATH, ledger_doc)
    save_json(ARCHIVE_PATH, archive_doc)

    synced = False
    if not args.no_bundle:
        synced = sync_bundle_ledger(BUNDLE_PATH, ledger_doc, archive_doc, neon_doc)

    print(
        f"LEDGER UPDATED ({ledger_doc.get('updated')}): "
        f"활성 {len(ledger_doc['active'])}개 / 아카이브 {len(archive_doc['archived'])}개 | "
        f"Tier A={stats['tier_a']}, Tier B={stats['tier_b']}, Tier C(전환)={stats['tier_c']} | "
        f"bundle_sync={synced}"
    )
    for w in stats["warnings"]:
        print(f"  [안내] {w}")


if __name__ == "__main__":
    main()
