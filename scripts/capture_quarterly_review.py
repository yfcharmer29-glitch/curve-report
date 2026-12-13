"""분기 전망 검토용 스크린샷 캡처 및 빈 캡처 차단 검증기 (scripts/capture_quarterly_review.py).

2026-12-14 1장 4번:
  - 렌더 완료(#tab-quarterly.active, #quarterlyRoot .story-flow 블록 수 > 0, 폰트 로드, 높이 확보)를 기다린 뒤 캡처해요.
  - 'JS 오류 0건'만으로 통과시키지 않고, 파일 크기·본문 블록 수·가로 넘침·큰 예측 카드 채움 여부를 모두 검사해
    빈 화면 캡처(예: 22KB 빈 페이지)를 즉시 실패 처리해요.
"""
import argparse
import functools
import http.server
import json
import os
import socketserver
import sys
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.join(ROOT, "app")


def validate_capture(
    png_path: str,
    block_count: int,
    *,
    min_bytes: int = 30000,
    full_page: bool = False,
    js_errors: list = None,
    overflow_px: float = 0.0,
    empty_prediction_cards: int = 0,
) -> dict:
    """캡처 결과 파일이 빈 화면이 아닌지 블록 수·파일 크기·JS 오류·가로 넘침으로 검증해요."""
    reasons = []
    exists = bool(png_path and os.path.exists(png_path))
    size_bytes = os.path.getsize(png_path) if exists else 0
    eff_min = max(min_bytes, 80000) if full_page else min_bytes

    if not exists:
        reasons.append(f"스크린샷 파일이 생성되지 않았어요({png_path})")
    if int(block_count or 0) <= 0:
        reasons.append(f"본문 블록 수가 {block_count}개예요(렌더 완료 전 빈 캡처)")
    if exists and size_bytes < eff_min:
        reasons.append(f"스크린샷 용량이 {size_bytes:,}B로 하한({eff_min:,}B) 미만이에요(빈 페이지 의심)")
    if js_errors:
        reasons.append(f"JS 오류 {len(js_errors)}건: {js_errors[0]}")
    if overflow_px > 1.5:
        reasons.append(f"가로 넘침 {overflow_px:.1f}px 발생")
    if int(empty_prediction_cards or 0) > 0:
        reasons.append(f"머리 큰 예측 카드 중 {empty_prediction_cards}칸이 비어 있어요")

    return {
        "passed": len(reasons) == 0,
        "path": png_path,
        "size_bytes": size_bytes,
        "block_count": int(block_count or 0),
        "overflow_px": round(float(overflow_px or 0.0), 2),
        "empty_prediction_cards": int(empty_prediction_cards or 0),
        "js_errors": list(js_errors or []),
        "reasons": reasons,
    }


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def _start_static_server(directory: str):
    handler = functools.partial(_QuietHandler, directory=directory)
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    th = threading.Thread(target=httpd.serve_forever, daemon=True)
    th.start()
    return httpd, port


def _inject_and_wait(page, q_doc: dict, dark: bool = False):
    """분기 탭을 열고 대상 분기 JSON을 주입해 실제 DOM 블록이 그려질 때까지 대기해요."""
    quarter = (q_doc.get("meta") or {}).get("quarter") or q_doc.get("quarter") or "2027-Q1"
    revision = (q_doc.get("meta") or {}).get("revision") or "v2.4"
    status = (q_doc.get("meta") or {}).get("status") or "draft"

    page.evaluate(
        """([qDoc, quarter, revision, status, dark]) => {
            if (!window.CR_SAMPLE) throw new Error('window.CR_SAMPLE missing');
            window.CR_SAMPLE.QUARTERLY = qDoc;
            window.CR_SAMPLE.QUARTERLY_ARCHIVE = {
              updated: (qDoc.meta && qDoc.meta.draft_asof) || '',
              dates: [{ quarter, revision, status }],
              reports: { [quarter]: qDoc }
            };
            const btn = document.querySelector('.tabbtn[data-tab="quarterly"]');
            if (btn) btn.click();
            const root = document.getElementById('quarterlyRoot');
            if (root && window.CR_REPORT && window.CR_REPORT.renderQuarterly) {
              window.CR_REPORT.renderQuarterly(root, {
                tab: 'quarterly',
                theme: dark ? 'dark' : 'light',
                selectedQuarter: quarter,
                lines: [],
                portfolio: { holdings: [] }
              });
            }
            document.documentElement.dataset.theme = dark ? 'dark' : 'light';
            const themeBtn = document.getElementById('btnTheme');
            if (themeBtn) themeBtn.textContent = dark ? '라이트' : '다크';
            window.scrollTo(0, 0);
        }""",
        [q_doc, quarter, revision, status, dark],
    )

    page.wait_for_function(
        """() => {
            const tab = document.getElementById('tab-quarterly');
            const root = document.getElementById('quarterlyRoot');
            if (!tab || !root) return false;
            const visible = getComputedStyle(tab).display !== 'none';
            const title = root.querySelector('.paper-title');
            const blocks = root.querySelectorAll('.story-flow > *');
            return visible && title && title.textContent.trim().length > 0 && blocks.length > 0 && document.body.scrollHeight > 900;
        }""",
        timeout=15000,
    )
    page.evaluate("() => document.fonts ? document.fonts.ready : Promise.resolve()")
    page.wait_for_timeout(450)

    metrics = page.evaluate(
        """() => {
            const root = document.getElementById('quarterlyRoot');
            const blocks = root ? root.querySelectorAll('.story-flow > *').length : 0;
            const cards = root ? Array.from(root.querySelectorAll('.qv-bet-card .qv-bc-title')) : [];
            const emptyCards = cards.filter(el => !el.textContent.trim()).length;
            const overflow = Math.max(0, document.documentElement.scrollWidth - window.innerWidth);
            const title = root && root.querySelector('.paper-title') ? root.querySelector('.paper-title').textContent.trim() : '';
            const kicker = root && root.querySelector('.paper-kicker') ? root.querySelector('.paper-kicker').textContent.trim() : '';
            const probText = root && root.querySelector('.q-prob-items') ? root.querySelector('.q-prob-items').textContent.trim() : '';
            return {
              block_count: blocks,
              card_count: cards.length,
              empty_prediction_cards: emptyCards,
              overflow_px: overflow,
              scroll_height: document.body.scrollHeight,
              title,
              kicker,
              prob_text: probText,
              theme: document.documentElement.dataset.theme || 'light',
            };
        }"""
    )
    return metrics


def capture_quarterly_screenshots(q_json_path: str, out_dir: str, prefix: str = "recheck") -> dict:
    """PC(1280x800 · 라이트/다크/전체/푸터) + 모바일(390x844 · 머리/전체/푸터) 캡처 및 빈 화면 검증."""
    from playwright.sync_api import sync_playwright

    os.makedirs(out_dir, exist_ok=True)
    with open(q_json_path, "r", encoding="utf-8") as f:
        q_doc = json.load(f)

    httpd, port = _start_static_server(APP_DIR)
    url = f"http://127.0.0.1:{port}/index.html"
    results = []
    all_passed = True

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)

            # 1) PC (1280 x 800)
            ctx_pc = browser.new_context(viewport={"width": 1280, "height": 800}, device_scale_factor=1)
            page = ctx_pc.new_page()
            js_errs_pc = []
            page.on("pageerror", lambda err: js_errs_pc.append(str(err)))
            page.goto(url, wait_until="domcontentloaded", timeout=20000)
            page.wait_for_function("() => Boolean(window.CR_SAMPLE && window.CR_REPORT)", timeout=15000)

            m_pc = _inject_and_wait(page, q_doc, dark=False)
            page.evaluate("() => window.scrollTo(0, 0)")
            page.wait_for_timeout(150)
            p_head = os.path.join(out_dir, f"{prefix}_header_pc.png")
            page.screenshot(path=p_head, full_page=False)
            results.append(("header_pc", validate_capture(p_head, m_pc["block_count"], min_bytes=35000, full_page=False, js_errors=js_errs_pc, overflow_px=m_pc["overflow_px"], empty_prediction_cards=m_pc["empty_prediction_cards"]), m_pc))

            p_full = os.path.join(out_dir, f"{prefix}_full_pc.png")
            page.screenshot(path=p_full, full_page=True)
            results.append(("full_pc", validate_capture(p_full, m_pc["block_count"], min_bytes=100000, full_page=True, js_errors=js_errs_pc, overflow_px=m_pc["overflow_px"], empty_prediction_cards=m_pc["empty_prediction_cards"]), m_pc))

            # 다크 모드 머리 (스크롤 최상단 고정 후 캡처)
            m_dark = _inject_and_wait(page, q_doc, dark=True)
            page.evaluate("() => window.scrollTo(0, 0)")
            page.wait_for_timeout(150)
            p_dark = os.path.join(out_dir, f"{prefix}_header_dark_pc.png")
            page.screenshot(path=p_dark, full_page=False)
            results.append(("header_dark_pc", validate_capture(p_dark, m_dark["block_count"], min_bytes=35000, full_page=False, js_errors=js_errs_pc, overflow_px=m_dark["overflow_px"], empty_prediction_cards=m_dark["empty_prediction_cards"]), m_dark))

            # 라이트 모드 푸터
            _inject_and_wait(page, q_doc, dark=False)
            page.evaluate("() => window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(300)
            p_foot = os.path.join(out_dir, f"{prefix}_footer_pc.png")
            page.screenshot(path=p_foot, full_page=False)
            results.append(("footer_pc", validate_capture(p_foot, m_pc["block_count"], min_bytes=25000, full_page=False, js_errors=js_errs_pc, overflow_px=m_pc["overflow_px"], empty_prediction_cards=m_pc["empty_prediction_cards"]), m_pc))
            ctx_pc.close()

            # 2) 모바일 390px (390 x 844)
            ctx_m = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1)
            page_m = ctx_m.new_page()
            js_errs_m = []
            page_m.on("pageerror", lambda err: js_errs_m.append(str(err)))
            page_m.goto(url, wait_until="domcontentloaded", timeout=20000)
            page_m.wait_for_function("() => Boolean(window.CR_SAMPLE && window.CR_REPORT)", timeout=15000)

            m_mob = _inject_and_wait(page_m, q_doc, dark=False)
            p_mhead = os.path.join(out_dir, f"{prefix}_header_390.png")
            page_m.screenshot(path=p_mhead, full_page=False)
            results.append(("header_390", validate_capture(p_mhead, m_mob["block_count"], min_bytes=25000, full_page=False, js_errors=js_errs_m, overflow_px=m_mob["overflow_px"], empty_prediction_cards=m_mob["empty_prediction_cards"]), m_mob))

            p_mfull = os.path.join(out_dir, f"{prefix}_full_390.png")
            page_m.screenshot(path=p_mfull, full_page=True)
            results.append(("full_390", validate_capture(p_mfull, m_mob["block_count"], min_bytes=100000, full_page=True, js_errors=js_errs_m, overflow_px=m_mob["overflow_px"], empty_prediction_cards=m_mob["empty_prediction_cards"]), m_mob))

            page_m.evaluate("() => window.scrollTo(0, document.body.scrollHeight)")
            page_m.wait_for_timeout(300)
            p_mfoot = os.path.join(out_dir, f"{prefix}_footer_390.png")
            page_m.screenshot(path=p_mfoot, full_page=False)
            results.append(("footer_390", validate_capture(p_mfoot, m_mob["block_count"], min_bytes=20000, full_page=False, js_errors=js_errs_m, overflow_px=m_mob["overflow_px"], empty_prediction_cards=m_mob["empty_prediction_cards"]), m_mob))
            ctx_m.close()

            browser.close()
    finally:
        httpd.shutdown()
        httpd.server_close()

    captures = []
    for name, val, met in results:
        if not val["passed"]:
            all_passed = False
        captures.append({"name": name, **val, "kicker": met.get("kicker"), "prob_text": met.get("prob_text"), "scroll_height": met.get("scroll_height")})

    return {"passed": all_passed, "out_dir": out_dir, "captures": captures}


def main():
    ap = argparse.ArgumentParser(description="분기 전망 검토용 스크린샷 캡처 및 빈 화면 검증기")
    ap.add_argument("--quarterly", required=True, help="분기 JSON 경로")
    ap.add_argument("--out-dir", required=True, help="스크린샷 출력 폴더")
    ap.add_argument("--prefix", default="recheck", help="파일 접두사")
    args = ap.parse_args()

    res = capture_quarterly_screenshots(args.quarterly, args.out_dir, prefix=args.prefix)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if not res["passed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
