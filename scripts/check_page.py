"""
발행 전 화면 검사 (2026-12-15) — 화면을 헤드리스(창 없는 브라우저)로 열어 페이지 오류가 0인지 봐요.

  python scripts/check_page.py            # app/ 화면 검사 → data/checks_page.json · 통과 0 / 불합격 1 / 검사 못 함 3
  python scripts/check_page.py --no-write # 기록 파일을 쓰지 않고 결과만 출력

- 왜: 12/15 판정 결과에 new_faces·similar_regimes 칸이 없어서 renderDaily가 .map 오류로 멈췄는데,
  Python 검사(check_report.py)는 글만 보니 이걸 못 잡았어요. 화면 코드가 실제로 도는지는 화면을 열어 봐야 알아요.
- 무엇을: PC(1280×800)와 폰(390×844) 두 크기에서 다섯 탭(오늘·주간·분기·차트 작업대·내 포트폴리오)을 차례로 열어요.
  공개 묶음은 보유 종목이 0개라 포트폴리오 점검 코드가 안 돌아요. 그래서 이 검사 브라우저 안에만 가짜 보유 종목 1개를 넣어요
  (사용자 포트폴리오 파일은 읽지도 쓰지도 않아요).
- 불합격(종료 코드 1) 조건: 잡히지 않은 페이지 오류(pageerror)가 1건이라도 있거나, 오늘의 리포트 탭에 장(.chapter)이 하나도 안 그려짐.
  콘솔 오류(console.error)는 기록만 하고 막지 않아요(네트워크 동기화 꺼짐 같은 정상 경우가 섞여요).
- 검사 못 함(종료 코드 3): Playwright가 없거나 브라우저를 못 띄움. 이것도 통과가 아니니 push하지 않아요.
- 숫자 계산 없음. 화면이 오류 없이 뜨는지만 봐요.
"""
import argparse
import datetime as dt
import functools
import http.server
import json
import os
import socketserver
import sys
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_PATH = os.path.join(ROOT, "data", "checks_page.json")
BUNDLE_PATH = os.path.join(ROOT, "app", "data", "sample_bundle.js")
TABS = [("daily", "dailyRoot"), ("weekly", "weeklyRoot"), ("quarterly", "quarterlyRoot"), ("chart", None), ("portfolio", "pfRoot")]
VIEWPORTS = [("pc", 1280, 800), ("mobile", 390, 844)]
KEY_PF = "cr_portfolio_v2_mig"


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class _Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def _start_server(directory):
    httpd = _Server(("127.0.0.1", 0), functools.partial(_QuietHandler, directory=directory))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, httpd.server_address[1]


def _bundle_info(bundle_path):
    """묶음 기준일과, 가짜 보유 종목에 쓸 종목 하나(마지막 종가 포함)를 읽어요."""
    try:
        raw = open(bundle_path, encoding="utf-8").read()
        doc = json.loads(raw[raw.index("{"):].rstrip().rstrip(";"))
    except Exception as e:  # 묶음이 깨졌으면 화면도 안 떠요 → 검사에서 잡혀요
        return {"end": None, "probe": None, "error": f"묶음 읽기 실패: {e}"}
    bars = doc.get("BARS") or {}
    probe = None
    for t in ["SPY", "QQQ"] + list(bars.keys()):
        rows = bars.get(t) or []
        if rows and rows[-1].get("close"):
            probe = {"ticker": t, "close": rows[-1]["close"]}
            break
    return {"end": doc.get("END"), "probe": probe, "error": None}


def run_check(app_root=ROOT, bundle_path=BUNDLE_PATH):
    info = _bundle_info(bundle_path)
    res = {
        "checked_at": dt.datetime.now().isoformat(timespec="seconds"),
        "bundle_end": info["end"],
        "ok": False,
        "status": "fail",
        "page_errors": [],
        "console_errors": [],
        "tabs": {},
        "notes": [],
    }
    if info["error"]:
        res["page_errors"].append({"viewport": "-", "tab": "-", "message": info["error"]})
    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:
        res["status"] = "cannot_run"
        res["notes"].append(f"Playwright를 불러오지 못했어요: {e}")
        return res

    holding = None
    if info["probe"]:
        # 수익률 10% 넘는 쪽(본전·10일선·20일선 점검 줄)까지 돌게 평단을 종가의 80%로 둬요. 값은 검사 브라우저 안에만 있어요.
        holding = {"ticker": info["probe"]["ticker"], "avg_price": round(info["probe"]["close"] * 0.8, 2),
                   "amt_krw": 1000000, "memo": "화면 검사용 가짜 보유"}
        res["notes"].append(f"가짜 보유 종목 1개({holding['ticker']})로 포트폴리오 점검 코드를 돌렸어요")

    httpd, port = _start_server(app_root)
    url = f"http://127.0.0.1:{port}/app/index.html"
    try:
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(headless=True)
            except Exception as e:
                res["status"] = "cannot_run"
                res["notes"].append(f"헤드리스 브라우저를 띄우지 못했어요: {e}")
                return res
            for vp_name, w, h in VIEWPORTS:
                ctx = browser.new_context(viewport={"width": w, "height": h})
                init = {}
                if holding:
                    init[KEY_PF] = json.dumps({"version": 2, "holdings": [holding]}, ensure_ascii=False)
                ctx.add_init_script(
                    "(() => { const kv = %s; try { for (const k in kv) if (localStorage.getItem(k) === null) localStorage.setItem(k, kv[k]); } catch (_) {} })();"
                    % json.dumps(init, ensure_ascii=False)
                )
                page = ctx.new_page()
                cur = {"tab": "load"}
                page.on("pageerror", lambda err, vp=vp_name: res["page_errors"].append(
                    {"viewport": vp, "tab": cur["tab"], "message": str(err)[:500]}))
                page.on("console", lambda m, vp=vp_name: res["console_errors"].append(
                    {"viewport": vp, "tab": cur["tab"], "message": m.text[:300]}) if m.type == "error" else None)
                try:
                    page.goto(url, wait_until="load", timeout=30000)
                    page.wait_for_function("() => Boolean(window.CR_SAMPLE && window.CR_REPORT)", timeout=15000)
                except Exception as e:
                    res["page_errors"].append({"viewport": vp_name, "tab": "load", "message": f"화면을 열지 못했어요: {e}"[:500]})
                    ctx.close()
                    continue
                page.wait_for_timeout(800)
                for tab, root_id in TABS:
                    cur["tab"] = tab
                    try:
                        page.click(f'button.tabbtn[data-tab="{tab}"]', timeout=5000)
                    except Exception as e:
                        res["page_errors"].append({"viewport": vp_name, "tab": tab, "message": f"탭 버튼을 누르지 못했어요: {e}"[:500]})
                        continue
                    page.wait_for_timeout(1200)
                    stat = page.evaluate(
                        """(rid) => {
                          const el = rid ? document.getElementById(rid) : null;
                          return { html_len: el ? el.innerHTML.length : null,
                                   chapters: el ? el.querySelectorAll('.chapter').length : null };
                        }""",
                        root_id,
                    )
                    res["tabs"].setdefault(vp_name, {})[tab] = stat
                    if tab == "daily" and not stat.get("chapters"):
                        res["page_errors"].append({"viewport": vp_name, "tab": tab,
                                                   "message": "오늘의 리포트에 장(.chapter)이 하나도 그려지지 않았어요"})
                ctx.close()
            browser.close()
    finally:
        httpd.shutdown()

    res["ok"] = len(res["page_errors"]) == 0
    res["status"] = "pass" if res["ok"] else "fail"
    return res


def main():
    ap = argparse.ArgumentParser(description="발행 전 화면 검사: 헤드리스로 다섯 탭을 열어 페이지 오류 0 확인")
    ap.add_argument("--app-root", default=ROOT, help="app/ 폴더를 품은 저장소 뿌리(기본: 이 저장소)")
    ap.add_argument("--out", default=OUT_PATH, help="기록 파일(기본: data/checks_page.json)")
    ap.add_argument("--no-write", action="store_true", help="기록 파일을 쓰지 않음")
    a = ap.parse_args()

    res = run_check(app_root=os.path.abspath(a.app_root),
                    bundle_path=os.path.join(os.path.abspath(a.app_root), "app", "data", "sample_bundle.js"))
    if not a.no_write:
        os.makedirs(os.path.dirname(a.out), exist_ok=True)
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=1)
            f.write("\n")

    print(f"[화면 검사] 묶음 기준일 {res['bundle_end']} · 페이지 오류 {len(res['page_errors'])}건 · 콘솔 오류 {len(res['console_errors'])}건(기록만)")
    for e in res["page_errors"]:
        print(f"  [페이지 오류] {e['viewport']} · {e['tab']} · {e['message']}")
    for n in res["notes"]:
        print(f"  [안내] {n}")
    if res["status"] == "pass":
        print("[통과] 페이지 오류 0건이에요. 배포해도 돼요.")
        sys.exit(0)
    if res["status"] == "cannot_run":
        print("[중단] 화면 검사를 돌리지 못했어요. 통과가 아니니 배포(git push)하지 마세요.", file=sys.stderr)
        sys.exit(3)
    print("[중단] 화면에 페이지 오류가 있어요. 배포(git push)하지 말고, 이 기록(data/checks_page.json)과 함께 사용자에게 알려 주세요.", file=sys.stderr)
    sys.exit(1)


if __name__ == "__main__":
    main()
