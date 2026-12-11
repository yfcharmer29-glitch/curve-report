"""
아침 리포트 0단계 — 기기 간 동기화 저장소(비공개)에서 차트 선·포트폴리오를 받아 와요.

폰·아이패드·PC의 차트 작업대와 포트폴리오 탭은 바꿀 때마다 비공개 저장소(기본 <깃허브 아이디>/curve-sync)의
lines.json · portfolio.json에 저장해요(app/js/sync.js). 이 스크립트는 그 저장소를 받아
  - data/lines.json      ← lines.json      (리포트의 사용자 선 판정이 읽는 파일)
  - data/portfolio.json  ← portfolio.json  (리포트의 포트폴리오 칸이 읽는 파일 · .gitignore라 공개 안 됨)
으로 옮겨요. 작업대에서 지운 선은 여기서도 빠져요.

사용법
  python scripts/sync_pull.py                       # 저장소: <origin 소유자>/curve-sync
  python scripts/sync_pull.py --repo 아이디/저장소이름

종료 코드
  0 = 받아 옴(바뀐 게 없어도 0)
  4 = 저장소를 못 받음 → data/의 어제 선·포트폴리오로 계속 진행할 수 있어요. 사용자에게 꼭 알릴 것.
  2 = 받은 파일 모양이 깨짐 → 아무것도 바꾸지 않았어요. 사용자에게 꼭 알릴 것.
"""
import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
SYNC_DIR = os.path.join(ROOT, ".sync")


def load_json(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def git(args, cwd=None, timeout=90):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    r = subprocess.run(["git"] + args, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def origin_owner():
    code, out = git(["remote", "get-url", "origin"], cwd=ROOT)
    m = re.search(r"github\.com[:/]([^/]+)/", out.strip()) if code == 0 else None
    return m.group(1) if m else None


def fetch_repo(repo: str, url: str):
    """비공개 저장소를 .sync/<이름>으로 받아 최신으로 맞춰요. (커밋 id, 오류) 반환."""
    dest = os.path.join(SYNC_DIR, repo.split("/")[-1])
    if os.path.isdir(os.path.join(dest, ".git")):
        code, out = git(["fetch", "--depth", "1", "origin"], cwd=dest)
        if code != 0:
            return None, dest, out.strip()
        code, out = git(["reset", "--hard", "@{u}"], cwd=dest)
        if code != 0:
            return None, dest, out.strip()
    else:
        os.makedirs(SYNC_DIR, exist_ok=True)
        code, out = git(["clone", "--depth", "1", url, dest])
        if code != 0:
            return None, dest, out.strip()
    code, out = git(["rev-parse", "HEAD"], cwd=dest)
    return (out.strip() if code == 0 else "?"), dest, None


def valid_lines(doc):
    if not isinstance(doc, dict) or not isinstance(doc.get("lines"), list):
        return None, "lines.json에 lines 배열이 없어요"
    good, bad = [], 0
    for l in doc["lines"]:
        if isinstance(l, dict) and l.get("ticker") and l.get("type"):
            good.append(l)
        else:
            bad += 1
    return (good, bad), None


def valid_portfolio(doc):
    if not isinstance(doc, dict) or not isinstance(doc.get("holdings"), list):
        return None, "portfolio.json에 holdings 배열이 없어요"
    good = [h for h in doc["holdings"] if isinstance(h, dict) and h.get("ticker")]
    return (good, len(doc["holdings"]) - len(good)), None


def main():
    ap = argparse.ArgumentParser(description="동기화 저장소에서 차트 선·포트폴리오 받아 오기")
    ap.add_argument("--repo", default=None, help="아이디/저장소이름 (기본: <origin 소유자>/curve-sync)")
    ap.add_argument("--url", default=None, help="시험용: 저장소 주소를 직접 지정")
    args = ap.parse_args()

    owner = origin_owner()
    repo = args.repo or (f"{owner}/curve-sync" if owner else None)
    if not repo:
        print("[못 받음] 동기화 저장소 이름을 정하지 못했어요. --repo 아이디/curve-sync 로 알려 주세요.")
        sys.exit(4)
    url = args.url or f"https://github.com/{repo}.git"
    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="seconds")
    status_path = os.path.join(DATA_DIR, "sync_status.json")

    commit, dest, err = fetch_repo(repo, url)
    if err:
        save_json(status_path, {"ok": False, "checked_at": now, "repo": repo, "error": err[-400:]})
        print(f"[못 받음] 동기화 저장소 {repo}를 받지 못했어요 — 어제 선·포트폴리오(data/)로 계속할 수 있어요.\n  원인: {err[-400:]}")
        print("  확인: ① 저장소가 있는지 ② 이 PC의 git이 그 저장소를 읽을 수 있는지(같은 깃허브 계정으로 로그인)")
        sys.exit(4)

    changed = {"lines": False, "portfolio": False}
    summary = {}

    # ---- 차트 선 ----
    cloud_lines = load_json(os.path.join(dest, "lines.json"))
    if cloud_lines is None:
        summary["lines"] = "저장소에 아직 lines.json이 없어요(작업대에서 동기화를 켜면 생겨요) — data/lines.json 그대로"
    else:
        res, e = valid_lines(cloud_lines)
        if e:
            save_json(status_path, {"ok": False, "checked_at": now, "repo": repo, "commit": commit, "error": e})
            print(f"[깨짐] {e} — 아무것도 바꾸지 않았어요.")
            sys.exit(2)
        lines, bad = res
        cur = load_json(os.path.join(DATA_DIR, "lines.json"), {"lines": []})
        out = {
            "version": 2,
            "updated_at": cloud_lines.get("updated_at"),
            "updated_by": cloud_lines.get("updated_by"),
            "source": f"{repo}@{commit[:7]}",
            "lines": lines,
        }
        if json.dumps(cur.get("lines"), sort_keys=True, ensure_ascii=False) != json.dumps(lines, sort_keys=True, ensure_ascii=False):
            save_json(os.path.join(DATA_DIR, "lines.json"), out)
            changed["lines"] = True
        by_tk = {}
        for l in lines:
            by_tk[l["ticker"]] = by_tk.get(l["ticker"], 0) + 1
        summary["lines"] = f"{len(lines)}개 ({', '.join(f'{k} {v}' for k, v in sorted(by_tk.items()))})" + (f" · 모양이 깨진 선 {bad}개는 뺐어요" if bad else "")
        summary["lines_by_ticker"] = by_tk

    # ---- 포트폴리오 (비공개 · data/portfolio.json은 .gitignore) ----
    cloud_pf = load_json(os.path.join(dest, "portfolio.json"))
    if cloud_pf is None:
        summary["portfolio"] = "저장소에 아직 portfolio.json이 없어요 — data/portfolio.json 그대로"
    else:
        res, e = valid_portfolio(cloud_pf)
        if e:
            save_json(status_path, {"ok": False, "checked_at": now, "repo": repo, "commit": commit, "error": e})
            print(f"[깨짐] {e} — 아무것도 바꾸지 않았어요.")
            sys.exit(2)
        holdings, bad = res
        cur = load_json(os.path.join(DATA_DIR, "portfolio.json"), {"holdings": []})
        if json.dumps(cur.get("holdings"), sort_keys=True, ensure_ascii=False) != json.dumps(holdings, sort_keys=True, ensure_ascii=False):
            save_json(os.path.join(DATA_DIR, "portfolio.json"), {
                "version": 2, "updated_at": cloud_pf.get("updated_at"), "updated_by": cloud_pf.get("updated_by"),
                "source": f"{repo}@{commit[:7]}", "holdings": holdings,
            })
            changed["portfolio"] = True
        summary["portfolio"] = f"{len(holdings)}종목" + (f" · 모양이 깨진 항목 {bad}개는 뺐어요" if bad else "")

    # 공개 저장소에 올라가는 상태 파일엔 포트폴리오 내용 없이 개수만 적어요.
    save_json(status_path, {
        "ok": True, "checked_at": now, "repo": repo, "commit": commit[:12],
        "lines_count": len(load_json(os.path.join(DATA_DIR, "lines.json"), {"lines": []}).get("lines", [])),
        "lines_changed": changed["lines"], "portfolio_changed": changed["portfolio"],
    })
    print(f"SYNC OK: {repo}@{commit[:7]}")
    print(f"  선: {summary.get('lines')}{' (바뀜)' if changed['lines'] else ''}")
    print(f"  포트폴리오: {summary.get('portfolio')}{' (바뀜)' if changed['portfolio'] else ''}")


if __name__ == "__main__":
    main()
