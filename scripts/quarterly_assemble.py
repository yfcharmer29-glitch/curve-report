"""분기 전망 v2.4 F5 변환기 · F3 편집 보존 검사(Q19) · 검토용 내보내기(7장) 모듈.

역할:
  1. check_f3_preservation(f2_prose, f3_prose) — Q19: F3 편집장 전후 숫자 집합,
     반론 핵심·출처 번호, 정직한 단서 문단이 보존됐는지 기계 검사.
  2. assemble_quarterly_report(outline_doc, prose_md, figures_doc, base_meta) —
     F1 개요 + F3 산문([그림: ...] 자리) + F4 그림 입력 JSON을 `story_blocks` JSON으로 변환.
  3. export_review_bundle(...) — 7장 검토용 폴더
     (`C:\\Users\\user\\OneDrive\\Desktop\\curve-report-review\\<YYYYMMDD_HHMM>\\`)에
     outline.md, text.md, <quarter>.json, 스크린샷, checks.json, audit.json, 조사량 표,
     넓은 후보 표, figure_requests.json, missed_winners.json, path_sensitivity.json,
     considered_dropped.md, method_feedback.md를 자동 내보냄.
"""
import datetime as dt
import json
import os
import re
import shutil

DEFAULT_REVIEW_BASE = r"C:\Users\user\OneDrive\Desktop\curve-report-review"

# 숫자 추출 패턴 (%, %p, bp, 달러, 억, 조, 년/월/일, 소수 포함)
NUM_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_])[+\-−]?\d+(?:,\d{3})*(?:\.\d+)?(?:\s*(?:%p|%|bp|억\s*달러|조\s*달러|달러|배|주|개월|거래일|년|월|일|곳|사|종))?")
CITE_NUM_RE = re.compile(r"\[(\d+)\]")
FIGURE_SLOT_RE = re.compile(r"^\s*\[그림:\s*(.+)\]\s*$")
ANCHOR_ORDER = ("머리", "복기", "베팅", "해부", "깨지면", "반론", "달력")


def _extract_number_tokens(text: str) -> list:
    """편집 전후 대조용 숫자 토큰 집합을 정규화해 추출해요(−와 - 통일, 쉼표 유지)."""
    cleaned = re.sub(r"\[(\d+)\]", "", text or "")  # 각주 번호는 별도 검사
    cleaned = re.sub(r"<!--[\s\S]*?-->", "", cleaned)
    cleaned = cleaned.replace("−", "-")
    toks = []
    for m in NUM_TOKEN_RE.finditer(cleaned):
        val = re.sub(r"\s+", " ", m.group(0).strip())
        if val:
            toks.append(val)
    return sorted(toks)


def _extract_tagged_blocks(text: str, tag: str) -> list:
    """<!-- tag:start --> ... <!-- tag:end --> 블록을 추출해요."""
    pat = re.compile(rf"<!--\s*{re.escape(tag)}:start\s*-->([\s\S]*?)<!--\s*{re.escape(tag)}:end\s*-->")
    return [m.group(1).strip() for m in pat.finditer(text or "")]


def check_f3_preservation(f2_prose: str, f3_prose: str) -> dict:
    """Q19: F3 편집장 전후로 ① 숫자 집합 ② 반론 핵심·출처 번호 ③ 정직한 단서 문단이 보존됐는지 검사해요."""
    fails = []

    # 1) 숫자 집합 보존
    n_before = _extract_number_tokens(f2_prose)
    n_after = _extract_number_tokens(f3_prose)
    if n_before != n_after:
        from collections import Counter
        cb, ca = Counter(n_before), Counter(n_after)
        removed = sorted((cb - ca).elements())
        added = sorted((ca - cb).elements())
        fails.append({
            "check": "Q19",
            "field": "f3_edit.numbers",
            "sentence": "",
            "kind": "number_set_changed",
            "removed": removed[:15],
            "added": added[:15],
            "reason": f"F3 편집장이 숫자를 바꿨어요 (사라짐: {removed[:5]}, 추가됨: {added[:5]})",
        })

    # 2) 반론 핵심 · 출처 번호 보존
    reb_before = _extract_tagged_blocks(f2_prose, "rebuttal")
    reb_after = _extract_tagged_blocks(f3_prose, "rebuttal")
    if len(reb_after) < len(reb_before):
        fails.append({
            "check": "Q19",
            "field": "f3_edit.rebuttal",
            "sentence": "",
            "kind": "rebuttal_dropped",
            "reason": f"F3 편집장이 반론 블록을 지웠어요 ({len(reb_before)}개 → {len(reb_after)}개)",
        })
    cites_b = sorted(set(CITE_NUM_RE.findall("\n".join(reb_before))))
    cites_a = sorted(set(CITE_NUM_RE.findall("\n".join(reb_after))))
    missing_cites = [c for c in cites_b if c not in cites_a]
    if missing_cites:
        fails.append({
            "check": "Q19",
            "field": "f3_edit.rebuttal_citations",
            "sentence": "",
            "kind": "rebuttal_citation_dropped",
            "missing_citations": missing_cites,
            "reason": f"F3 편집장이 반론 출처 번호({missing_cites})를 빠뜨렸어요",
        })

    # 3) 정직한 단서 문단 보존
    cav_before = _extract_tagged_blocks(f2_prose, "caveat")
    cav_after = _extract_tagged_blocks(f3_prose, "caveat")
    if len(cav_after) < len(cav_before) or any(len(c) < 20 for c in cav_after):
        fails.append({
            "check": "Q19",
            "field": "f3_edit.caveat",
            "sentence": "",
            "kind": "caveat_dropped",
            "reason": f"F3 편집장이 정직한 단서 문단을 지우거나 과도하게 줄였어요 ({len(cav_before)}개 → {len(cav_after)}개)",
        })

    return {
        "passed": len(fails) == 0,
        "numbers_before_count": len(n_before),
        "numbers_after_count": len(n_after),
        "rebuttals_before": len(reb_before),
        "rebuttals_after": len(reb_after),
        "caveats_before": len(cav_before),
        "caveats_after": len(cav_after),
        "failures": fails,
    }


def assemble_quarterly_report(
    outline_doc: dict,
    prose_md: str,
    figures_doc: dict,
    base_meta: dict,
) -> dict:
    """F5 변환기: F1 개요 + F3 산문 + F4 그림 JSON → v2.4 `story_blocks` 포함 분기 JSON 완성."""
    fig_by_exact = {}
    fig_by_id = {}
    raw_slots = list(figures_doc.get("slots") or []) + list(figures_doc.get("figures") or [])
    for slot in raw_slots:
        if not isinstance(slot, dict) or not isinstance(slot.get("block"), dict):
            continue
        if slot.get("slot_id"):
            fig_by_id[str(slot["slot_id"]).strip()] = slot
        if slot.get("slot"):
            s_raw = str(slot["slot"]).strip()
            fig_by_exact[s_raw] = slot
            m_s = FIGURE_SLOT_RE.match(s_raw)
            if m_s:
                inner_s = m_s.group(1).strip()
                fig_by_exact[inner_s] = slot
                fig_by_id[inner_s.split("|")[0].split("·")[0].strip()] = slot

    chapters_meta = {c.get("id"): c for c in (outline_doc.get("chapters") or []) if isinstance(c, dict)}
    story_blocks = []

    # TOC(장 링크 한 줄) 블록 자동 생성
    toc_items = []
    for ch in (outline_doc.get("chapters") or []):
        if isinstance(ch, dict) and ch.get("id"):
            lbl = ch.get("nav_label") or ch.get("anchor") or ch.get("title", "")[:12]
            if ch.get("dissection_ticker"):
                lbl = f"해부: {ch['dissection_ticker']}"
            toc_items.append({"id": ch["id"], "label": lbl})
    if toc_items:
        story_blocks.append({"type": "toc", "items": toc_items})

    # 산문을 장 단위로 파싱
    cur_ch_id = None
    cur_dis_tk = None
    in_caveat = False
    cur_answers = None
    pending_ch = None
    next_is_claim = False

    for raw_line in (prose_md or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line == "<!-- caveat:start -->":
            in_caveat = True
            continue
        if line == "<!-- caveat:end -->":
            in_caveat = False
            continue
        if line.startswith("<!-- rebuttal:"):
            continue
        if line == "<!-- claim -->":
            next_is_claim = True
            continue
        if line == "<!-- rule_line -->":
            continue
        m_ch = re.match(r"^<!--\s*chapter:([^>]+?)\s*-->$", line)
        if m_ch:
            pending_ch = {}
            for kv in m_ch.group(1).split(","):
                if "=" in kv:
                    k, v = kv.split("=", 1)
                    pending_ch[k.strip()] = v.strip()
            continue
        m_ans = re.match(r"^<!--\s*answers:\s*([^\-]+?)\s*-->$", line)
        if m_ans:
            cur_answers = [x.strip() for x in m_ans.group(1).split(",") if x.strip()]
            continue
        if line.startswith("<!--") and line.endswith("-->"):
            continue

        # 장 제목 (`## {#id} 제목` 또는 `<!-- chapter:... -->` + `## 제목`)
        if line.startswith("## "):
            body = line[3:].strip()
            m_id = re.match(r"^\{#([a-zA-Z0-9_\-]+)\}\s*(.+)$", body)
            if m_id:
                cur_ch_id, title = m_id.group(1), m_id.group(2).strip()
            elif pending_ch and pending_ch.get("id"):
                cur_ch_id, title = pending_ch["id"], body
            else:
                cur_ch_id, title = f"ch_{len(story_blocks)}", body
            cm = dict(chapters_meta.get(cur_ch_id) or {})
            if pending_ch:
                for k, v in pending_ch.items():
                    if v:
                        cm[k] = v
                pending_ch = None
            blk = {
                "type": "heading",
                "id": cur_ch_id,
                "anchor": cm.get("anchor"),
                "kicker": cm.get("kicker") or "",
                "text": title,
            }
            cur_dis_tk = cm.get("dissection_ticker") or None
            if cur_dis_tk:
                blk["dissection_ticker"] = cur_dis_tk
                blk["dissection_kind"] = cm.get("dissection_kind", "bet")
                blk["dissection_types"] = cm.get("dissection_types") or []
            story_blocks.append(blk)
            cur_answers = None
            next_is_claim = False
            continue

        if line.startswith("### "):
            story_blocks.append({"type": "subheading", "chapter_id": cur_ch_id, "text": line[4:].strip()})
            continue

        # 굵은 주장(`> claim: ...` 또는 `<!-- claim -->` 직후 줄)
        if line.startswith("> claim:") or next_is_claim:
            txt = line[8:].strip() if line.startswith("> claim:") else line
            if txt.startswith("**") and txt.endswith("**") and len(txt) > 4:
                txt = txt[2:-2].strip()
            blk = {"type": "claim", "chapter_id": cur_ch_id, "text": txt}
            if cur_dis_tk:
                blk["dissection_ticker"] = cur_dis_tk
            if cur_answers:
                blk["answers"] = list(cur_answers)
            story_blocks.append(blk)
            next_is_claim = False
            continue

        # 그림 자리(`[그림: ...]`)
        m_fig = FIGURE_SLOT_RE.match(line)
        if m_fig:
            inner = m_fig.group(1).strip()
            slot_id = inner.split("|")[0].split("·")[0].strip()
            slot = fig_by_exact.get(line) or fig_by_exact.get(inner) or fig_by_id.get(slot_id)
            if slot is None:
                # 앞 25자 부분 일치 폴백 (F3 편집 후 미세한 띄어쓰기 차이 보정)
                norm_in = re.sub(r"\s+", "", inner)[:28]
                for k_ex, v_ex in fig_by_exact.items():
                    if norm_in and norm_in in re.sub(r"\s+", "", k_ex):
                        slot = v_ex
                        break
            if slot and isinstance(slot.get("block"), dict):
                blk = dict(slot["block"])
                blk.setdefault("chapter_id", cur_ch_id)
                if cur_dis_tk:
                    blk.setdefault("dissection_ticker", cur_dis_tk)
                if cur_answers and "answers" not in blk:
                    blk["answers"] = list(cur_answers)
                story_blocks.append(blk)
            continue

        # 일반 산문 문단
        blk = {"type": "paragraph", "chapter_id": cur_ch_id, "text": line}
        if cur_dis_tk:
            blk["dissection_ticker"] = cur_dis_tk
        if in_caveat:
            blk["is_honest_caveat"] = True
        if cur_answers:
            blk["answers"] = list(cur_answers)
        story_blocks.append(blk)

    doc = dict(base_meta)
    doc["schema_version"] = "v2.4"
    doc["outline"] = outline_doc
    doc["figure_requests"] = figures_doc.get("figure_requests") or []
    doc["story_blocks"] = story_blocks
    return doc


def export_review_bundle(
    quarter_doc: dict,
    outline_md: str = "",
    prose_md: str = "",
    checks_doc: dict = None,
    audit_doc: dict = None,
    research_counts: dict = None,
    candidates_wide: dict = None,
    figure_requests: list = None,
    missed_winners: dict = None,
    path_sensitivity: dict = None,
    considered_dropped_md: str = "",
    method_feedback_md: str = "",
    screenshot_paths: list = None,
    review_base: str = DEFAULT_REVIEW_BASE,
    stamp: str = None,
) -> str:
    """7장 검토용 내보내기 폴더를 repo 바깥 경로에 생성해요."""
    ts = stamp or dt.datetime.now().strftime("%Y%m%d_%H%M")
    out_dir = os.path.join(review_base, ts)
    os.makedirs(out_dir, exist_ok=True)
    quarter = quarter_doc.get("quarter") or "2027-Q1"

    def _wtext(name, content):
        with open(os.path.join(out_dir, name), "w", encoding="utf-8") as f:
            f.write(content or "")

    def _wjson(name, obj):
        with open(os.path.join(out_dir, name), "w", encoding="utf-8") as f:
            json.dump(obj if obj is not None else {}, f, ensure_ascii=False, indent=2)

    _wtext("outline.md", outline_md)
    _wtext("text.md", prose_md)
    _wjson(f"{quarter}.json", quarter_doc)
    _wjson("checks.json", checks_doc or {})
    _wjson("audit.json", audit_doc or {})
    _wjson("research_counts.json", research_counts or {})
    _wjson("candidates_wide.json", candidates_wide or {})
    _wjson("figure_requests.json", figure_requests if figure_requests is not None else (quarter_doc.get("figure_requests") or []))
    _wjson("missed_winners.json", missed_winners or {})
    _wjson("path_sensitivity.json", path_sensitivity or {})
    _wtext("considered_dropped.md", considered_dropped_md)
    if method_feedback_md:
        _wtext("method_feedback.md", method_feedback_md)
    for sp in (screenshot_paths or []):
        if sp and os.path.exists(sp):
            shutil.copy2(sp, os.path.join(out_dir, os.path.basename(sp)))
    return out_dir
