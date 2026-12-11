"""
긴급 조치 (2026-12-12 토 08:20 자동 발행 전에 실행)

무엇을 하나요?
  data/daily/2026-12-11.json 은 실제로는 '12/10(목) 미국장 마감' 판이에요.
  오늘 08:20 실행도 기준일을 2026-12-11로 잡기 때문에, 그대로 두면
    ① 이 파일이 진짜 12/11 마감판으로 덮어써지고
    ② 판정관이 새로 낼 주장 id(CL_20261211_xx)가 지난 주장과 겹쳐 내용이 덮이고
    ③ 장부의 역할 변화·가설 이력(날짜 + 종목으로 중복 제거)이 지워질 수 있어요.
  그래서 '12/10 실행'이 만든 날짜 표시만 2026-12-10으로 옮겨요.
  글 본문(narr 안의 문장)은 그날 기록이라 손대지 않아요.

안전장치
  - 기본은 미리보기(--apply 없으면 아무것도 안 씀)
  - 2026-12-11.json 본문이 '12월 10일 미국 증시'로 시작하지 않으면 중단
    (이미 08:20 실행이 덮어썼다는 뜻 → git 기록에서 복구해야 함)
  - 2026-12-10.json 이 이미 있으면 중단
  - 바꾸기 전 원본을 data/legacy_archive/backup_hotfix_20261212/ 에 복사
  - 주간 예측의 만기(expires·deadline = 2026-12-11)는 실제 달력 날짜라 그대로 둠

사용법 (저장소 맨 위 폴더에서)
  python scripts/hotfix_relabel_20261210.py           # 미리보기
  python scripts/hotfix_relabel_20261210.py --apply   # 실제 적용
"""
import json
import os
import shutil
import sys

OLD = "2026-12-11"
NEW = "2026-12-10"
NEW_REPORT_DATE = "2026-12-11"  # 이 판이 실제로 나간 한국 날짜

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
DAILY = os.path.join(DATA, "daily")
BACKUP = os.path.join(DATA, "legacy_archive", "backup_hotfix_20261212")

SRC = os.path.join(DAILY, f"{OLD}.json")
DST = os.path.join(DAILY, f"{NEW}.json")
DATES = os.path.join(DAILY, "dates.json")
LEDGER = os.path.join(DATA, "ledger.json")
ARCHIVE = os.path.join(DATA, "ledger_archive.json")
FACTS = os.path.join(DATA, "facts.json")

# 주간 예측 만기는 진짜 달력 날짜(12/11 금요일 마감)라 바꾸면 안 돼요.
KEEP_PATHS = {"weekly_predictions[].expires", "weekly_predictions[].deadline"}


def load(p):
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def save(p, obj):
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, p)


def relabel_exact(obj, path, changes):
    """값이 정확히 OLD 인 문자열만 NEW 로 바꿔요(KEEP_PATHS 제외). 문장 안의 날짜는 안 건드려요."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else k
            if isinstance(v, str):
                if v == OLD and p not in KEEP_PATHS:
                    obj[k] = NEW
                    changes.append(p)
            else:
                relabel_exact(v, p, changes)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            p = f"{path}[]"
            if isinstance(v, str):
                if v == OLD and p not in KEEP_PATHS:
                    obj[i] = NEW
                    changes.append(p)
            else:
                relabel_exact(v, p, changes)


def main():
    apply = "--apply" in sys.argv
    print(f"[모드] {'적용' if apply else '미리보기(아무것도 안 씀)'}")

    # ---- 사전 점검 ----
    if not os.path.exists(SRC):
        sys.exit(f"[중단] {SRC} 가 없어요.")
    if os.path.exists(DST):
        sys.exit(f"[중단] {DST} 가 이미 있어요. 이미 적용했는지 확인하세요.")
    daily = load(SRC)
    first = ((daily.get("narr") or {}).get("thesis") or {}).get("summary") or [""]
    if not str(first[0]).startswith("12월 10일 미국 증시"):
        sys.exit("[중단] 2026-12-11.json 본문이 '12월 10일 미국 증시'로 시작하지 않아요. "
                 "08:20 실행이 이미 덮어썼을 수 있어요 → git log 로 13:56 커밋(42f7683)의 파일을 꺼내 복구하세요.")

    # ---- 1) 데일리 파일: 날짜 칸만 바꿔 새 이름으로 ----
    d_changes = []
    for key in ("asof",):
        if daily.get(key) == OLD:
            daily[key] = NEW
            d_changes.append(key)
    if daily.get("report_date") == "2026-12-12":
        daily["report_date"] = NEW_REPORT_DATE
        d_changes.append("report_date")
    narr = daily.get("narr") or {}
    if narr.get("asof") == OLD:
        narr["asof"] = NEW
        d_changes.append("narr.asof")
    piv = (narr.get("thesis") or {}).get("narrative_pivot") or {}
    if piv.get("date") == OLD:
        piv["date"] = NEW
        d_changes.append("narr.thesis.narrative_pivot.date")
    aud = daily.get("audit") or {}
    if aud.get("asof") == OLD:
        aud["asof"] = NEW
        d_changes.append("audit.asof")
    daily["relabel_note"] = ("2026-12-12 긴급 조치: 원래 2026-12-11로 저장됐지만 주식은 12/10 종가, "
                             "선물은 12/11 장 초반 스냅샷이었어요. 본문은 그날 기록 그대로 둬요.")
    print(f"[데일리] {os.path.basename(SRC)} → {os.path.basename(DST)} / 바뀐 칸: {d_changes}")

    # ---- 2) dates.json ----
    dates = load(DATES)
    hit = 0
    for e in dates.get("dates", []):
        if e.get("asof") == OLD:
            e["asof"] = NEW
            e["report_date"] = NEW_REPORT_DATE
            e["label"] = f"{NEW} 마감"
            hit += 1
    dates["updated"] = NEW
    print(f"[dates.json] 바뀐 항목 {hit}개")
    if hit != 1:
        sys.exit("[중단] dates.json 에서 2026-12-11 항목이 정확히 1개가 아니에요.")

    # ---- 3) ledger.json ----
    ledger = load(LEDGER)
    id_map = {}
    for c in ledger.get("claims", []):
        cid = c.get("id", "")
        if c.get("made_at") == OLD and cid.startswith("CL_20261211_"):
            new_id = cid.replace("CL_20261211_", "CL_20261210_")
            id_map[cid] = new_id
            c["id"] = new_id
    l_changes = []
    relabel_exact(ledger, "", l_changes)
    summary = {}
    for p in l_changes:
        summary[p] = summary.get(p, 0) + 1
    print(f"[ledger.json] 주장 id 바꿈: {id_map}")
    print(f"[ledger.json] 날짜 칸 바꿈: {summary}")

    # ---- 4) ledger_archive.json ----
    archive = load(ARCHIVE)
    a_changes = []
    relabel_exact(archive, "", a_changes)
    print(f"[ledger_archive.json] 날짜 칸 바꿈: {a_changes}")

    # ---- 5) facts.json (다음 실행이 max()로 이 날짜를 다시 읽으므로 사실대로) ----
    facts = load(FACTS)
    f_changes = []
    if facts.get("market_date") == OLD:
        facts["market_date"] = NEW
        f_changes.append("market_date")
    if facts.get("date") == "2026-12-12":
        facts["date"] = NEW_REPORT_DATE
        f_changes.append("date")
    print(f"[facts.json] 바뀐 칸: {f_changes}")

    # ---- 남은 2026-12-11 점검 (주간 예측 만기 6개만 남아야 정상) ----
    left = []

    def scan(o, p):
        if isinstance(o, dict):
            for k, v in o.items():
                scan(v, f"{p}.{k}" if p else k)
        elif isinstance(o, list):
            for v in o:
                scan(v, f"{p}[]")
        elif isinstance(o, str) and o == OLD:
            left.append(p)
    scan(ledger, "")
    print(f"[점검] ledger.json에 남은 '{OLD}' 값: {len(left)}개 {sorted(set(left))} (주간 예측 만기 6개면 정상)")
    if any(p not in KEEP_PATHS for p in left):
        sys.exit("[중단] 주간 예측 만기 말고 다른 곳에 2026-12-11이 남았어요.")

    if not apply:
        print("[미리보기 끝] 문제없으면 --apply 로 다시 실행하세요.")
        return

    # ---- 백업 후 쓰기 ----
    os.makedirs(BACKUP, exist_ok=True)
    for p in (SRC, DATES, LEDGER, ARCHIVE, FACTS):
        shutil.copy2(p, os.path.join(BACKUP, os.path.basename(p)))
    save(DST, daily)
    os.remove(SRC)
    save(DATES, dates)
    save(LEDGER, ledger)
    save(ARCHIVE, archive)
    save(FACTS, facts)
    print(f"[적용 끝] 백업: {BACKUP}")
    print("다음: git add -A && git commit -m \"hotfix: 12/10 마감판 날짜 바로잡기\" && git push origin main")


if __name__ == "__main__":
    main()
