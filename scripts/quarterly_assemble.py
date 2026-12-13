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
MAX_G_PRIME_ROUNDS = 2  # 2026-12-14 지시서 1장: 고침 최대 2회(임시값)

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


# 로컬 출처 목록 문단 감지(예: "[1] PANW 10-Q...", "출처: [1]...")
LOCAL_REF_LINE_RE = re.compile(r"^(?:[-*•]\s*)?(?:\[([a-zA-Z]?\d+)\]|(\d+)\.)\s+(.{8,})$")
ANY_CITE_TAG_RE = re.compile(r"\[([a-zA-Z0-9_]+)\]")
INTERNAL_META_KEYS = (
    "peer_reaction_source", "trail_source", "distance_source",
    "rank_source", "values_source", "null_fill", "data_ref",
)


def _quarter_start_date_qa(q_str: str):
    m = re.match(r"^(\d{4})-Q([1-4])$", str(q_str or "").strip(), re.I)
    if not m:
        return None
    y, q = int(m.group(1)), int(m.group(2))
    return dt.date(y, (q - 1) * 3 + 1, 1)


def _cite_in_belief_window(cite_obj: dict, q_str: str) -> bool:
    if not isinstance(cite_obj, dict):
        return False
    q_start = _quarter_start_date_qa(q_str)
    raw_d = str(cite_obj.get("date") or "").strip()[:10]
    if not q_start or len(raw_d) < 10:
        return False
    try:
        cd = dt.date.fromisoformat(raw_d)
        return (q_start - dt.timedelta(days=30)) <= cd <= (q_start + dt.timedelta(days=21))
    except Exception:
        return False


def _detect_d1_offset_from_doc(doc: dict, citations: list) -> int:
    """이미 조립된 분기 JSON에서 D1(복기) 출처가 오프셋 밀린 경우 정확한 양의 오프셋을 찾아요(멱등)."""
    blocks = doc.get("story_blocks") or []
    bvo_rows = []
    for b in blocks:
        if isinstance(b, dict) and b.get("type") == "belief_vs_outcome":
            bvo_rows.extend(b.get("rows") or [])
    pairs = []
    for r in bvo_rows:
        if not isinstance(r, dict) or not r.get("q"):
            continue
        bc = r.get("belief_cite")
        raw_list = bc if isinstance(bc, list) else ([bc] if bc is not None else [])
        for it in raw_list:
            if isinstance(it, int):
                pairs.append((r["q"], it))
            elif isinstance(it, str) and it.strip().lstrip("cC").isdigit():
                pairs.append((r["q"], int(it.strip().lstrip("cC"))))
    if not pairs or not citations:
        return 0
    # 현재 번호가 이미 모든 분기의 허용 창 안에 있으면 오프셋 0 (이미 정규화됨 → 멱등 보장)
    if all(1 <= cid <= len(citations) and _cite_in_belief_window(citations[cid - 1], qk) for qk, cid in pairs):
        return 0
    max_cid = max(cid for _, cid in pairs)
    for offset in range(1, len(citations) - max_cid + 1):
        if all(_cite_in_belief_window(citations[cid + offset - 1], qk) for qk, cid in pairs):
            return offset
    return 0


def normalize_global_citations(
    doc: dict,
    extra_cite_docs: list = None,
    search_logs_dir: str = None,
    d1_doc: dict = None,
) -> dict:
    """F5 후처리: 장별·단계별 로컬 출처([1]~[n], [c..], [q..], [r..], [d..]) 및 earnings_track 문자열 cite를
    전역 citations[] 정수 ID([1]..[N])로 통일해요.
    본문·표·belief_vs_outcome·missed_table·review_4q가 모두 같은 대응표를 쓰며, 반복 실행해도 멱등해요."""
    citations = []
    key_to_gid = {}
    d1_key_to_gid = {}
    d1_num_to_gid = {}
    sig_to_gid = {}

    # 검색 기록에서 직접 1차 URL 인덱스 구축 (vertex 리다이렉트 대체용)
    direct_urls_by_tk = {}
    if search_logs_dir and os.path.isdir(search_logs_dir):
        for fn in os.listdir(search_logs_dir):
            if not fn.endswith(".json"):
                continue
            tk_key = fn[:-5].upper()
            try:
                raw = json.load(open(os.path.join(search_logs_dir, fn), encoding="utf-8"))
                ents = raw if isinstance(raw, list) else (raw.get("entries") or raw.get("searches") or [])
                urls = []
                for e in ents:
                    for u in (e.get("urls") or []):
                        u_s = str(u or "").strip()
                        if u_s.startswith(("http://", "https://")) and "vertexaisearch.cloud.google.com" not in u_s:
                            if u_s not in urls:
                                urls.append(u_s)
                if urls:
                    direct_urls_by_tk[tk_key] = urls
            except Exception:
                pass

    def _register_cite(c: dict, raw_key: str = None, source_tag: str = "primary") -> int:
        src = str(c.get("source") or "").strip()
        title = str(c.get("title") or "").strip()
        date = str(c.get("date") or "").strip()[:10]
        url = str(c.get("url") or "").strip()
        if "vertexaisearch.cloud.google.com" in url:
            url = ""
        sig = f"{src.lower()[:32]}|{date}|{title.lower()[:32]}"
        if src == "종가·상대수익 공식 집계" and raw_key:
            sig = f"{sig}|id={raw_key}"
        if sig in sig_to_gid and (src or title):
            gid = sig_to_gid[sig]
        else:
            gid = len(citations) + 1
            entry = dict(c)
            entry["id"] = gid
            entry.setdefault("grade", "1차")
            entry.setdefault("tier", 1)
            entry.setdefault("source", src or "공시·보도")
            entry.setdefault("title", title or src or f"출처 {gid}")
            entry.setdefault("date", date or (doc.get("meta") or {}).get("draft_asof") or "2026-12-11")
            if url:
                entry["url"] = url
            else:
                entry.pop("url", None)
            citations.append(entry)
            if src or title:
                sig_to_gid[sig] = gid

        keys_to_bind = []
        if raw_key:
            keys_to_bind.append(str(raw_key).strip())
        if c.get("id") is not None:
            keys_to_bind.append(str(c["id"]).strip())
        for k_s in keys_to_bind:
            if not k_s:
                continue
            if source_tag == "d1":
                d1_key_to_gid[k_s] = gid
                if k_s.startswith(("c", "C")) and k_s[1:].isdigit():
                    d1_num_to_gid[int(k_s[1:])] = gid
                    key_to_gid[k_s] = gid
                elif k_s.isdigit():
                    d1_num_to_gid[int(k_s)] = gid
                    d1_key_to_gid[f"c{int(k_s)}"] = gid
                    key_to_gid[f"c{int(k_s)}"] = gid
            elif source_tag == "primary":
                key_to_gid[k_s] = gid
            else:
                # 보조 출처(E2 등)는 비숫자 키만 전역 맵에 넣고 기존 primary 정수 키를 덮어쓰지 않음
                if not k_s.isdigit() and k_s not in key_to_gid:
                    key_to_gid[k_s] = gid
        return gid

    def _is_d1_doc(d: dict) -> bool:
        if not isinstance(d, dict):
            return False
        if d is d1_doc:
            return True
        if d.get("review_4q") or d.get("missed_winners"):
            return True
        cits = d.get("citations") or []
        return bool(cits) and all(isinstance(x, dict) and str(x.get("id") or "").startswith(("c", "C")) for x in cits[:5])

    # 1) 전역(E3) + 보조(D1/E2/E3) citations 등록
    for c in (doc.get("citations") or []):
        if isinstance(c, dict):
            _register_cite(c, str(c.get("id")) if c.get("id") is not None else None, source_tag="primary")

    extra_list = list(extra_cite_docs or [])
    if isinstance(d1_doc, dict) and all(d is not d1_doc for d in extra_list):
        extra_list.insert(0, d1_doc)
    for src_d in extra_list:
        if not isinstance(src_d, dict):
            continue
        stag = "d1" if _is_d1_doc(src_d) else "extra"
        for c in (src_d.get("citations") or []):
            if isinstance(c, dict):
                _register_cite(c, str(c.get("id")) if c.get("id") is not None else None, source_tag=stag)

    # 이미 조립된 JSON(extra_cite_docs 없음)을 다시 정규화하는 경우: D1 오프셋 자동 탐지
    if not d1_num_to_gid:
        d1_offset = _detect_d1_offset_from_doc(doc, citations)
        if d1_offset > 0:
            for k in range(1, len(citations) - d1_offset + 1):
                gid = k + d1_offset
                d1_num_to_gid[k] = gid
                d1_key_to_gid[f"c{k}"] = gid
                d1_key_to_gid[str(k)] = gid
                key_to_gid[f"c{k}"] = gid
        else:
            # belief_vs_outcome은 이미 전역 번호지만 review_4q에 'c1' 같은 로컬 키가 남아 있는 경우 보정
            rev_qs = (doc.get("review_4q") or {}).get("quarters") or []
            bvo_by_q = {}
            for b in (doc.get("story_blocks") or []):
                if isinstance(b, dict) and b.get("type") == "belief_vs_outcome":
                    for r in (b.get("rows") or []):
                        if isinstance(r, dict) and r.get("q") and isinstance(r.get("belief_cite"), list):
                            bvo_by_q[r["q"]] = [int(x) for x in r["belief_cite"] if isinstance(x, int)]
            for rq in rev_qs:
                if not isinstance(rq, dict):
                    continue
                qk = rq.get("q") or rq.get("quarter")
                raw_bc = rq.get("belief_cite") or []
                g_bc = bvo_by_q.get(qk) or []
                if isinstance(raw_bc, list) and len(raw_bc) == len(g_bc):
                    for rk, gid in zip(raw_bc, g_bc):
                        rs = str(rk).strip()
                        if rs.startswith(("c", "C")) and rs[1:].isdigit():
                            d1_key_to_gid[rs] = gid
                            key_to_gid[rs] = gid

    # 2) 장별 로컬 출처 목록 문단 추출 및 전역 등록 (본문에서 제거)
    blocks = doc.get("story_blocks") or []
    ch_local_maps = {}
    ch_anchor_map = {}
    cleaned_blocks = []
    cur_ch = "global"
    in_local_refs = False
    for b in blocks:
        if not isinstance(b, dict):
            cleaned_blocks.append(b)
            continue
        bt = b.get("type")
        if bt == "heading":
            cur_ch = b.get("id") or cur_ch
            if b.get("anchor"):
                ch_anchor_map[cur_ch] = b.get("anchor")
            in_local_refs = False
            cleaned_blocks.append(b)
            continue
        if bt == "subheading" and re.search(r"출처|참고\s*자료|각주", str(b.get("text") or "")):
            in_local_refs = True
            continue
        if bt == "paragraph":
            txt = str(b.get("text") or "").strip()
            m_ref = LOCAL_REF_LINE_RE.match(txt)
            if (in_local_refs or txt.startswith("[1] ") or re.match(r"^\[[a-zA-Z]?\d+\]\s+[A-Za-z가-힣]", txt)) and m_ref:
                lkey = m_ref.group(1) or m_ref.group(2)
                body = m_ref.group(3).strip()
                m_dt = re.search(r"(202\d-\d{2}-\d{2})", body)
                m_url = re.search(r"(https?://\S+)", body)
                gid = _register_cite({
                    "source": body.split(",")[0].split("(")[0][:48].strip(),
                    "title": body[:160],
                    "date": m_dt.group(1) if m_dt else ((doc.get("meta") or {}).get("draft_asof") or "2026-12-11"),
                    "url": m_url.group(1).rstrip(").,") if m_url else "",
                    "grade": "1차" if any(k in body.lower() for k in ("10-q", "10-k", "8-k", "sec", "ir", "발표", "공시", "fomc", "fred", "bls")) else "언론",
                    "tier": 1,
                }, source_tag="extra")
                ch_local_maps.setdefault(cur_ch, {})[str(lkey)] = gid
                in_local_refs = True
                continue
            else:
                in_local_refs = False
        cleaned_blocks.append(b)

    # 티커별 대표 전역 출처 ID 인덱스 (earnings_track 문자열 cite 해소용)
    ticker_cites = {}
    for c in citations:
        blob = f"{c.get('source', '')} {c.get('title', '')}".upper()
        for tk in ("PANW", "FTNT", "ROIV", "MU", "PWR", "CRWD", "AVGO", "NVDA", "SPY", "FOMC", "FED"):
            if tk in blob or (tk == "PANW" and "PALO ALTO" in blob) or (tk == "FTNT" and "FORTINET" in blob) or (tk == "ROIV" and "ROIVANT" in blob):
                ticker_cites.setdefault(tk, []).append(c["id"])

    def _resolve_cite_ref(val, ch_id: str, hint_tk: str = None, hint_date: str = None, use_d1_map: bool = False, preserve_empty: bool = False):
        """문자열/배열 cite 값을 유효한 전역 정수 ID 배열로 변환해요."""
        lmap = ch_local_maps.get(ch_id) or {}
        raw_items = val if isinstance(val, list) else ([val] if val is not None else [])
        if preserve_empty and not raw_items:
            return []
        out_ids = []
        for it in raw_items:
            if isinstance(it, int):
                if use_d1_map and it in d1_num_to_gid:
                    out_ids.append(d1_num_to_gid[it])
                    continue
                if str(it) in lmap:
                    out_ids.append(lmap[str(it)])
                    continue
                if 1 <= it <= len(citations):
                    out_ids.append(it)
                    continue
            s = str(it or "").strip().strip("[]")
            if not s:
                continue
            if use_d1_map and s in d1_key_to_gid:
                out_ids.append(d1_key_to_gid[s])
            elif use_d1_map and s.isdigit() and int(s) in d1_num_to_gid:
                out_ids.append(d1_num_to_gid[int(s)])
            elif s in lmap:
                out_ids.append(lmap[s])
            elif s in key_to_gid:
                out_ids.append(key_to_gid[s])
            elif s.isdigit() and 1 <= int(s) <= len(citations):
                out_ids.append(int(s))
            else:
                # 문자열 설명(예: "PANW Q1 FY27 보도자료 (2026-11-20)") → 날짜·키워드 매칭 또는 신규 등록
                matched = None
                if hint_tk and hint_tk.upper() in ticker_cites:
                    for cid in ticker_cites[hint_tk.upper()]:
                        cobj = citations[cid - 1]
                        if hint_date and str(cobj.get("date") or "")[:7] == str(hint_date)[:7]:
                            matched = cid
                            break
                    if matched is None:
                        matched = ticker_cites[hint_tk.upper()][0]
                if matched is None:
                    if len(s) >= 4 and s.lower() not in ("none", "null", "n/a", "-", "—"):
                        m_dt = re.search(r"(202\d-\d{2}-\d{2})", s)
                        matched = _register_cite({
                            "source": (hint_tk or s.split()[0])[:32],
                            "title": s[:140],
                            "date": (m_dt.group(1) if m_dt else (hint_date or (doc.get("meta") or {}).get("draft_asof") or "2026-12-11"))[:10],
                            "grade": "1차",
                            "tier": 1,
                        }, source_tag="extra")
                if matched:
                    out_ids.append(matched)
        if not out_ids and not preserve_empty and hint_tk and hint_tk.upper() in ticker_cites:
            out_ids.append(ticker_cites[hint_tk.upper()][0])
        return list(dict.fromkeys(out_ids))

    ch01_already_norm = bool((doc.get("meta") or {}).get("_ch01_cites_normalized"))

    def _rewrite_tags_in_text(text: str, ch_id: str, is_review_ch: bool = False) -> str:
        if not isinstance(text, str) or "[" not in text:
            return text
        lmap = ch_local_maps.get(ch_id) or {}
        def _rep(m):
            tok = m.group(1)
            if tok in lmap:
                return f"[{lmap[tok]}]"
            if tok in d1_key_to_gid and (not tok.isdigit()):
                return f"[{d1_key_to_gid[tok]}]"
            if is_review_ch and (not ch01_already_norm) and tok.isdigit() and int(tok) in d1_num_to_gid:
                return f"[{d1_num_to_gid[int(tok)]}]"
            if tok in key_to_gid:
                return f"[{key_to_gid[tok]}]"
            return m.group(0)
        return ANY_CITE_TAG_RE.sub(_rep, text)

    # 3) 본문 전체 블록의 각주 태그·cite 필드 정규화 + 내부 도구 메타 키 제거
    cur_ch = "global"
    cur_anchor = ""
    for b in cleaned_blocks:
        if not isinstance(b, dict):
            continue
        if b.get("type") == "heading":
            cur_ch = b.get("id") or cur_ch
            cur_anchor = b.get("anchor") or ch_anchor_map.get(cur_ch, "")
        is_rev = (cur_anchor == "복기") or ("review" in str(cur_ch).lower())
        for ik in INTERNAL_META_KEYS:
            b.pop(ik, None)
        bt = b.get("type")
        dtk = str(b.get("dissection_ticker") or b.get("ticker") or "").upper() or None
        for k in ("text", "caption", "note", "takeaway", "summary", "title", "counter_evidence", "rebuttal", "break_trigger"):
            if isinstance(b.get(k), str):
                b[k] = _rewrite_tags_in_text(b[k], cur_ch, is_review_ch=is_rev)
        if bt == "earnings_track":
            for r in (b.get("reports") or []):
                if isinstance(r, dict):
                    cids = _resolve_cite_ref(r.get("cite"), cur_ch, hint_tk=dtk, hint_date=r.get("date"))
                    if cids:
                        r["cite"] = cids
                    for rk in ("review", "lens", "quarter_view_note"):
                        if isinstance(r.get(rk), str):
                            r[rk] = _rewrite_tags_in_text(r[rk], cur_ch, is_review_ch=is_rev)
        elif bt == "quarter_strip":
            use_d1_qs = is_rev and (not ch01_already_norm)
            if b.get("cite") is not None:
                cids = _resolve_cite_ref(b.get("cite"), cur_ch, use_d1_map=use_d1_qs, preserve_empty=True)
                if cids:
                    b["cite"] = cids
            for qit in (b.get("quarters") or []):
                if not isinstance(qit, dict):
                    continue
                if qit.get("cite") is not None:
                    cids = _resolve_cite_ref(qit.get("cite"), cur_ch, use_d1_map=use_d1_qs, preserve_empty=True)
                    if cids:
                        qit["cite"] = cids
                for qk_txt in ("event", "note", "summary", "headline", "label"):
                    if isinstance(qit.get(qk_txt), str) and "[" in qit[qk_txt]:
                        qit[qk_txt] = _rewrite_tags_in_text(qit[qk_txt], cur_ch, is_review_ch=is_rev)
                for m_it in (qit.get("metrics") or []):
                    if isinstance(m_it, dict) and m_it.get("cite") is not None:
                        cids = _resolve_cite_ref(m_it.get("cite"), cur_ch, use_d1_map=use_d1_qs, preserve_empty=True)
                        if cids:
                            m_it["cite"] = cids
        elif bt == "belief_vs_outcome":
            use_d1_bvo = not ch01_already_norm
            for r in (b.get("rows") or []):
                if isinstance(r, dict):
                    if r.get("belief_cite") is not None:
                        cids = _resolve_cite_ref(r.get("belief_cite"), cur_ch, use_d1_map=use_d1_bvo)
                        if cids:
                            r["belief_cite"] = cids
                    if r.get("outcome_cite") is not None:
                        ocids = _resolve_cite_ref(r.get("outcome_cite"), cur_ch, use_d1_map=use_d1_bvo)
                        if ocids:
                            r["outcome_cite"] = ocids
                    if r.get("q") and not r.get("outcome_fact") and not r.get("outcome_cite"):
                        r["outcome_fact"] = f"quarters.{r['q']}.indices.SPY.ret"
        elif bt == "missed_table":
            for r in (b.get("rows") or []):
                if isinstance(r, dict):
                    if isinstance(r.get("why_up"), str):
                        r["why_up"] = _rewrite_tags_in_text(r["why_up"], cur_ch, is_review_ch=True)
                    raw_c = r.get("cite")
                    # 원래 비어 있던 출처([], None, "")는 그대로 비워 둬야 Q21이 정확히 검출함
                    row_tk = str(r.get("ticker") or "").upper()
                    def _cite_already_matches_row_tk(cid_val) -> bool:
                        if not row_tk or not isinstance(cid_val, int) or not (1 <= cid_val <= len(citations)):
                            return False
                        cobj = citations[cid_val - 1]
                        blob = f"{cobj.get('source', '')} {cobj.get('title', '')}".upper()
                        aliases = {
                            "PANW": ("PANW", "PALO ALTO"),
                            "FTNT": ("FTNT", "FORTINET"),
                            "MOD": ("MOD", "MODINE", "MODEXUS"),
                            "SMMT": ("SMMT", "SUMMIT"),
                            "RBLX": ("RBLX", "ROBLOX"),
                            "S": ("SENTINELONE", "SENTINEL ONE"),
                            "NTSK": ("NTSK", "NETSKOPE"),
                            "INSM": ("INSM", "INSMED"),
                            "CHTR": ("CHTR", "CHARTER"),
                            "AXON": ("AXON",),
                            "ANT": ("ANTHROPIC", "NASDAQ-100"),
                            "META": ("META",),
                            "SPCX": ("SPCX", "SPACEX", "SPACE EXPLORATION"),
                        }.get(row_tk, (row_tk,))
                        return any(re.search(rf"(?<![A-Z0-9]){re.escape(al)}(?![A-Z0-9])", blob) for al in aliases)
                    if isinstance(raw_c, list) and len(raw_c) > 0:
                        already_matched = all(_cite_already_matches_row_tk(x) for x in raw_c if isinstance(x, int)) and any(isinstance(x, int) for x in raw_c)
                        cids = _resolve_cite_ref(raw_c, cur_ch, use_d1_map=((not already_matched) and (not ch01_already_norm)), preserve_empty=True)
                        if cids:
                            r["cite"] = cids
                    elif isinstance(raw_c, (int, str)) and str(raw_c).strip():
                        already_matched = isinstance(raw_c, int) and _cite_already_matches_row_tk(raw_c)
                        cids = _resolve_cite_ref(raw_c, cur_ch, use_d1_map=((not already_matched) and (not ch01_already_norm)), preserve_empty=True)
                        if cids:
                            r["cite"] = cids
                    # segments[] (예: INSM 실적/인수 구간, MOD 분할/인수 구간) 내부 cite와 텍스트도 동일 대응표로 매핑
                    for seg in (r.get("segments") or []):
                        if not isinstance(seg, dict):
                            continue
                        for sk in ("segment", "cause", "why_up", "note"):
                            if isinstance(seg.get(sk), str) and "[" in seg[sk]:
                                seg[sk] = _rewrite_tags_in_text(seg[sk], cur_ch, is_review_ch=True)
                        seg_c = seg.get("cite")
                        if isinstance(seg_c, list) and len(seg_c) > 0:
                            seg_matched = all(_cite_already_matches_row_tk(x) for x in seg_c if isinstance(x, int)) and any(isinstance(x, int) for x in seg_c)
                            scids = _resolve_cite_ref(seg_c, cur_ch, use_d1_map=((not seg_matched) and (not ch01_already_norm)), preserve_empty=True)
                            if scids:
                                seg["cite"] = scids
                        elif isinstance(seg_c, (int, str)) and str(seg_c).strip():
                            seg_matched = isinstance(seg_c, int) and _cite_already_matches_row_tk(seg_c)
                            scids = _resolve_cite_ref(seg_c, cur_ch, use_d1_map=((not seg_matched) and (not ch01_already_norm)), preserve_empty=True)
                            if scids:
                                seg["cite"] = scids
        elif bt == "filing_excerpt":
            if b.get("cite") is not None:
                cids = _resolve_cite_ref(b.get("cite"), cur_ch, hint_tk=dtk, use_d1_map=(is_rev and not ch01_already_norm))
                if cids:
                    b["cite"] = cids
        elif bt == "data_table":
            use_d1_dt = is_rev and (not ch01_already_norm)
            if b.get("cite") is not None:
                cids = _resolve_cite_ref(b.get("cite"), cur_ch, hint_tk=dtk, use_d1_map=use_d1_dt, preserve_empty=True)
                if cids:
                    b["cite"] = cids
            for row in (b.get("rows") or []):
                if isinstance(row, list):
                    for ci, cell in enumerate(row):
                        if isinstance(cell, str) and "[" in cell:
                            row[ci] = _rewrite_tags_in_text(cell, cur_ch, is_review_ch=is_rev)
                elif isinstance(row, dict):
                    if row.get("cite") is not None:
                        rcids = _resolve_cite_ref(row.get("cite"), cur_ch, hint_tk=dtk, use_d1_map=use_d1_dt, preserve_empty=True)
                        if rcids:
                            row["cite"] = rcids
                    if isinstance(row.get("cells"), list):
                        for ci, cell in enumerate(row["cells"]):
                            if isinstance(cell, str) and "[" in cell:
                                row["cells"][ci] = _rewrite_tags_in_text(cell, cur_ch, is_review_ch=is_rev)

    # 4) review_4q 최상위 메타 및 header / dissections / playbooks / big_predictions 내 문자열 인용 태그도 통일
    for top_k in ("header", "playbooks", "dissections", "big_predictions"):
        def _walk_rewrite(node, ch_hint):
            if isinstance(node, dict):
                for kk, vv in node.items():
                    if isinstance(vv, str) and "[" in vv:
                        node[kk] = _rewrite_tags_in_text(vv, ch_hint)
                    elif isinstance(vv, (dict, list)):
                        _walk_rewrite(vv, ch_hint)
            elif isinstance(node, list):
                for ii, vv in enumerate(node):
                    if isinstance(vv, str) and "[" in vv:
                        node[ii] = _rewrite_tags_in_text(vv, ch_hint)
                    elif isinstance(vv, (dict, list)):
                        _walk_rewrite(vv, ch_hint)
        if doc.get(top_k) is not None:
            _walk_rewrite(doc[top_k], "global")

    rev_doc = doc.get("review_4q")
    if isinstance(rev_doc, dict):
        for rq in (rev_doc.get("quarters") or []):
            if not isinstance(rq, dict):
                continue
            if rq.get("belief_cite") is not None:
                cids = _resolve_cite_ref(rq.get("belief_cite"), "ch01_review", use_d1_map=True, preserve_empty=True)
                if cids:
                    rq["belief_cite"] = cids
            for rk in ("belief", "outcome", "why", "gap", "flow", "our_report", "implication"):
                if isinstance(rq.get(rk), str):
                    rq[rk] = _rewrite_tags_in_text(rq[rk], "ch01_review", is_review_ch=True)

    doc["story_blocks"] = cleaned_blocks
    doc["citations"] = citations
    if d1_num_to_gid:
        meta_obj = doc.setdefault("meta", {})
        meta_obj["_ch01_cites_normalized"] = True
        meta_obj["_d1_cite_map"] = {str(k): v for k, v in sorted(d1_num_to_gid.items())}
    return doc


# ==================== 2026-12-14 2-1: F5 자동 정리 (autofix_log.json) ====================
PREMISE_ENUM_ALLOWED = {
    "rates": {
        "HIGHER_FOR_LONGER", "REFLATION", "HAWKISH_TIGHTENING", "INFLATION_REACCEL",
        "DISINFLATION_CUTS", "RECESSION_EASING", "DOVISH_PIVOT", "RATE_PLUNGE", "NEUTRAL_HOLD",
    },
    "credit": {"TIGHT_BENIGN", "STRESS_WIDENING", "CRUNCH_FREEZE", "HEALING_NARROWING"},
    "ai_capex": {"ACCEL_BROAD", "SELECTIVE_EARNERS", "PLATEAU_DIGEST", "CONTRACTION_CUT"},
    "earnings": {"BROAD_ACCEL", "BIFURCATED_K", "MARGIN_SQUEEZE", "RECESSION_DROP"},
    "liquidity": {"EXPANDING", "NEUTRAL_FLAT", "DRAINING", "EMERGENCY_INJECT"},
}

# 02_schema.md 8-3 열거값 대응표 (대응표에 없는 값은 절대 지어내지 않고 실패로 남김)
PREMISE_ENUM_SYNONYMS = {
    "rates": {
        "HAWKISH": "HAWKISH_TIGHTENING",
        "TIGHTENING": "HAWKISH_TIGHTENING",
        "HIGH_FOR_LONGER": "HIGHER_FOR_LONGER",
        "HIGHER_LONGER": "HIGHER_FOR_LONGER",
        "CUTS": "DISINFLATION_CUTS",
        "EASING": "RECESSION_EASING",
        "DOVISH": "DOVISH_PIVOT",
        "NEUTRAL": "NEUTRAL_HOLD",
    },
    "credit": {
        "CREDIT_EVENT": "CRUNCH_FREEZE",
        "CREDIT_CRUNCH": "CRUNCH_FREEZE",
        "CREDIT_FREEZE": "CRUNCH_FREEZE",
        "FREEZE": "CRUNCH_FREEZE",
        "WIDENING": "STRESS_WIDENING",
        "CREDIT_WIDENING": "STRESS_WIDENING",
        "BENIGN": "TIGHT_BENIGN",
        "TIGHT": "TIGHT_BENIGN",
        "NARROWING": "HEALING_NARROWING",
        "HEALING": "HEALING_NARROWING",
    },
    "ai_capex": {
        "CAPEX_CUT": "CONTRACTION_CUT",
        "CAPEX_CONTRACTION": "CONTRACTION_CUT",
        "CONTRACTION": "CONTRACTION_CUT",
        "AI_CAPEX_CUT": "CONTRACTION_CUT",
        "PLATEAU": "PLATEAU_DIGEST",
        "DIGEST": "PLATEAU_DIGEST",
        "SELECTIVE": "SELECTIVE_EARNERS",
        "BROAD_ACCEL": "ACCEL_BROAD",
        "ACCEL": "ACCEL_BROAD",
    },
    "earnings": {
        "BROAD_DOWNGRADE": "RECESSION_DROP",
        "EARNINGS_DROP": "RECESSION_DROP",
        "DOWNGRADE": "RECESSION_DROP",
        "EARNINGS_CONTRACTION": "RECESSION_DROP",
        "SQUEEZE": "MARGIN_SQUEEZE",
        "K_SHAPED": "BIFURCATED_K",
        "BIFURCATED": "BIFURCATED_K",
        "BROAD_GROWTH": "BROAD_ACCEL",
    },
    "liquidity": {
        "TIGHTENING": "DRAINING",
        "LIQUIDITY_TIGHTENING": "DRAINING",
        "LIQUIDITY_DRAIN": "DRAINING",
        "CONTRACTION": "DRAINING",
        "NEUTRAL": "NEUTRAL_FLAT",
        "FLAT": "NEUTRAL_FLAT",
        "EASING": "EXPANDING",
        "LIQUIDITY_EXPANDING": "EXPANDING",
        "EMERGENCY_QE": "EMERGENCY_INJECT",
        "QE_INJECT": "EMERGENCY_INJECT",
    },
}

FCF_DEF_SYNONYMS = {
    "영업현금흐름 − 설비투자": "ocf_minus_capex",
    "영업현금흐름 - 설비투자": "ocf_minus_capex",
    "영업현금흐름-설비투자": "ocf_minus_capex",
    "영업현금흐름 빼기 설비투자": "ocf_minus_capex",
    "표준 FCF": "ocf_minus_capex",
    "표준 fcf": "ocf_minus_capex",
    "ocf - capex": "ocf_minus_capex",
    "ocf − capex": "ocf_minus_capex",
    "ocf_minus_capex": "ocf_minus_capex",
    "회사 조정": "company_adjusted",
    "회사 조정 FCF": "company_adjusted",
    "회사 조정 fcf": "company_adjusted",
    "조정 FCF": "company_adjusted",
    "조정 fcf": "company_adjusted",
    "adjusted fcf": "company_adjusted",
    "non-gaap fcf": "company_adjusted",
    "company_adjusted": "company_adjusted",
}

INTERNAL_FILE_RE = re.compile(
    r"(?:quarterly_facts\.json|candidates_wide\.json|path_sensitivity\.json|missed_winners\.json|facts\.json|ledger\.json)",
    re.I,
)


def _index_snapshot_numbers(snap: dict, q_facts: dict = None) -> list:
    """visual_snapshot과 q_facts의 숫자 값과 경로 목록을 인덱싱해요."""
    out = []

    def _walk(node, path):
        if isinstance(node, bool):
            return
        if isinstance(node, (int, float)):
            out.append((path, float(node)))
        elif isinstance(node, dict):
            for k, v in node.items():
                if k in ("series", "history"):
                    continue
                _walk(v, f"{path}.{k}" if path else str(k))
        elif isinstance(node, list):
            for idx, v in enumerate(node):
                if isinstance(v, dict) and (v.get("quarter") or v.get("id") or v.get("symbol")):
                    key = v.get("quarter") or v.get("id") or v.get("symbol")
                    _walk(v, f"{path}.{key}" if path else str(key))
                else:
                    _walk(v, f"{path}[{idx}]")

    if isinstance(snap, dict):
        for top_k in ("quarters", "rel", "fundamentals", "macro_atlas"):
            if top_k in snap:
                _walk(snap[top_k], top_k)
    if isinstance(q_facts, dict):
        for top_k in ("quarters", "macro_regime_snapshot", "ticker_rel_perf"):
            if top_k in q_facts and top_k not in (snap or {}):
                _walk(q_facts[top_k], top_k)
    return out


def _match_number_fact_path(val_nums: list, num_index: list, row_text: str = "", hint_tk: str = None, hint_q: str = None):
    """행의 숫자 값들이 visual_snapshot/facts 숫자와 문맥(티커·분기)까지 일치하는 경로만 연결해요(억지 매칭 금지)."""
    if not val_nums or not num_index:
        return None
    row_u = str(row_text or "").upper()
    tk_u = str(hint_tk or "").upper()
    q_s = str(hint_q or "")
    best = None
    best_score = -1
    for num in val_nums:
        # 연도(2020~2030), 소형 정수(0~5)는 문맥 없는 우연 일치가 잦으므로 제외
        if abs(num) < 1e-9 or (float(num).is_integer() and (abs(num) <= 5 or 2020 <= num <= 2035)):
            continue
        for path, ref_val in num_index:
            tol = max(0.015, abs(ref_val) * 0.002)
            if abs(num - ref_val) > tol:
                continue
            pu = path.upper()
            segs = path.split(".")
            # 문맥 검증: 티커 경로는 해당 티커가 행/블록에 있어야 하고, 분기 경로는 해당 분기 또는 지표명이 일치해야 함
            if segs[0] in ("rel", "fundamentals", "ticker_rel_perf") and len(segs) >= 2:
                path_tk = segs[1].upper()
                if path_tk != tk_u and not re.search(rf"(?<![A-Z]){re.escape(path_tk)}(?![A-Z])", row_u):
                    continue
                score = 5
            elif segs[0] == "quarters" and len(segs) >= 2:
                path_q = segs[1]
                q_num = path_q[-1] if len(path_q) >= 2 else ""
                if q_s and path_q != q_s:
                    continue
                if not q_s and f"{q_num}분기" not in row_text and path_q not in row_text:
                    continue
                score = 4
            elif segs[0] in ("macro_atlas", "macro_regime_snapshot"):
                macro_kw_map = {
                    "us02y": ("2년물", "US02Y"), "us10y": ("10년물", "US10Y"), "hy_oas": ("가산금리", "하이일드", "HY_OAS", "BAMLH"),
                    "vix": ("VIX", "변동성"), "dxy": ("달러", "DXY"), "icsa": ("실업수당", "ICSA"), "copper": ("구리",),
                    "wti": ("유가", "WTI"), "fed_gap": ("피벗 격차", "fed_gap", "2년물"), "gold": ("금", "GOLD"),
                }
                mid = segs[-2].lower() if len(segs) >= 3 else ""
                kws = macro_kw_map.get(mid)
                if not kws or not any(kw.lower() in row_text.lower() for kw in kws):
                    continue
                score = 3
            else:
                continue
            if score > best_score:
                best_score = score
                best = path
    return best


def sync_playbook_probabilities_ssot(doc: dict, entries: list = None) -> dict:
    """머리 막대·카드·본문 확률 표가 모두 최종 playbooks[].probability 단일 출처를 읽게 동기화해요."""
    pb_by_id = {str(p.get("id") or "").upper(): p for p in (doc.get("playbooks") or []) if isinstance(p, dict) and p.get("id")}
    if not pb_by_id:
        return doc
    for bi, b in enumerate(doc.get("story_blocks") or []):
        if not isinstance(b, dict) or b.get("type") != "data_table":
            continue
        cols = [str(c or "") for c in (b.get("columns") or [])]
        pb_col = next((i for i, c in enumerate(cols) if re.search(r"갈래|플레이북|시나리오", c)), -1)
        prob_col = next((i for i, c in enumerate(cols) if "확률" in c), -1)
        state_col = next((i for i, c in enumerate(cols) if "상태" in c), -1)
        if pb_col < 0 or prob_col < 0:
            continue
        for ri, row in enumerate(b.get("rows") or []):
            if not isinstance(row, list) or len(row) <= max(pb_col, prob_col):
                continue
            pid = str(row[pb_col] or "").strip().upper()
            pb = pb_by_id.get(pid)
            if not pb:
                continue
            target_prob = pb.get("probability")
            old_prob = row[prob_col]
            new_prob = f"{target_prob}%" if (isinstance(old_prob, str) and "%" in old_prob) else target_prob
            if old_prob != new_prob:
                row[prob_col] = new_prob
                if entries is not None:
                    entries.append({
                        "category": "playbook_prob_ssot",
                        "field": f"story_blocks[{bi}].rows[{ri}][{prob_col}]",
                        "before": old_prob,
                        "after": new_prob,
                        "reason": f"{pid} 본문 표 확률을 playbooks.probability 최종값({target_prob}%)으로 동기화",
                    })
            if state_col >= 0 and len(row) > state_col and pb.get("state") and row[state_col] != pb["state"]:
                old_st = row[state_col]
                row[state_col] = pb["state"]
                if entries is not None:
                    entries.append({
                        "category": "playbook_prob_ssot",
                        "field": f"story_blocks[{bi}].rows[{ri}][{state_col}]",
                        "before": old_st,
                        "after": pb["state"],
                        "reason": f"{pid} 본문 표 상태를 playbooks.state({pb['state']})로 동기화",
                    })
    return doc


def sanitize_citations_and_tiers(doc: dict, entries: list = None) -> dict:
    """1장 5번: 인용 제목·출처에서 '(Python 확정)'과 내부 JSON 파일명을 사람 말로 바꾸고,
    2차 컨센서스·증권사 투자의견·초안 요약의 출처 등급(grade/tier)을 교정해요."""
    BROKER_OR_CONSENSUS_RE = re.compile(
        r"컨센서스|consensus|투자의견|의견\s*(?:하향|상향|변경)|bernstein|goldman|morgan\s*stanley|bofa|jpmorgan|citi|ubs|barclays|jefferies|wedbush|심층\s*자료에\s*인용",
        re.I,
    )
    DRAFT_SUMMARY_RE = re.compile(r"D[123]\s*(?:판정\s*초안이\s*인용한|복기\s*|초안이\s*인용한)", re.I)

    for idx, c in enumerate(doc.get("citations") or []):
        if not isinstance(c, dict):
            continue
        cid = c.get("id", idx + 1)
        src = str(c.get("source") or "")
        title = str(c.get("title") or "")
        blob = f"{src} {title}"

        # 1) 내부 파일명 / Python 도구명 / visual_snapshot 치환
        if re.search(r"visual_snapshot\s*:", blob, re.I):
            cleaned_src = re.sub(r"visual_snapshot\s*:\s*", "", src, flags=re.I).strip()
            cleaned_title = re.sub(r"visual_snapshot\s*:\s*", "", title, flags=re.I).strip()
            new_src = f"{cleaned_src} 공식 집계" if cleaned_src else "거시·신용 지표 공식 집계"
            new_title = f"{cleaned_title} 공식 집계" if cleaned_title else new_src
            if entries is not None:
                entries.append({
                    "category": "citation_wording",
                    "field": f"citations[{cid}]",
                    "before": {"source": src, "title": title},
                    "after": {"source": new_src, "title": new_title},
                    "reason": "화면 인용에서 내부 코드명('visual_snapshot:') 제거",
                })
            c["source"] = new_src
            c["title"] = new_title
            src, title = new_src, new_title
            blob = f"{src} {title}"
        if INTERNAL_FILE_RE.search(blob) or re.search(r"\(?Python\s*확정\)?|내부\s*확정\s*수치\s*묶음", blob, re.I):
            new_label = "종가·상대수익 공식 집계"
            if src != new_label or title != new_label:
                if entries is not None:
                    entries.append({
                        "category": "citation_wording",
                        "field": f"citations[{cid}]",
                        "before": {"source": src, "title": title},
                        "after": {"source": new_label, "title": new_label},
                        "reason": "화면 인용에서 도구명('(Python 확정)') 및 내부 파일명 제거",
                    })
                c["source"] = new_label
                c["title"] = new_label
                src = title = new_label

        # 2) 'D2 판정 초안이 인용한 ...' 내부 단계명 제거 및 2차 등급 교정
        if DRAFT_SUMMARY_RE.search(src) or DRAFT_SUMMARY_RE.search(title):
            new_src = DRAFT_SUMMARY_RE.sub("", src).strip()
            new_title = DRAFT_SUMMARY_RE.sub("", title).strip()
            if not new_src.endswith("요약") and "(" in new_src:
                new_src = new_src.replace("보도자료 (", "보도자료 요약 (")
                new_title = new_title.replace("보도자료 (", "보도자료 요약 (")
            old_state = {"source": src, "title": title, "grade": c.get("grade"), "tier": c.get("tier")}
            c["source"] = new_src
            c["title"] = new_title
            c["grade"] = "2차"
            c["tier"] = 2
            if entries is not None:
                entries.append({
                    "category": "citation_tier",
                    "field": f"citations[{cid}]",
                    "before": old_state,
                    "after": {"source": new_src, "title": new_title, "grade": "2차", "tier": 2},
                    "reason": "내부 단계명('D2 판정 초안') 제거 및 요약 출처를 2차 등급으로 교정",
                })
            continue

        # 3) 컨센서스(tier 2) 또는 증권사 투자의견(Bernstein 등)이 '1차'로 잘못 표기된 경우 → '2차·기관'
        #    (단, FRED 공식 시계열은 'ICE BofA' 명칭이 들어가더라도 1차 공공 통계이므로 제외)
        is_fred_primary = bool(re.search(r"\bFRED\b|BAMLH0A0HYM2|DGS\d+", f"{src} {title}", re.I))
        is_sec_like = (not is_fred_primary) and (
            BROKER_OR_CONSENSUS_RE.search(f"{src} {title}") or (c.get("tier") == 2 and c.get("grade") == "1차")
        )
        if is_sec_like and c.get("grade") == "1차":
            old_g, old_t = c.get("grade"), c.get("tier")
            c["grade"] = "2차·기관"
            c["tier"] = 2
            if entries is not None:
                entries.append({
                    "category": "citation_tier",
                    "field": f"citations[{cid}]",
                    "before": {"grade": old_g, "tier": old_t},
                    "after": {"grade": "2차·기관", "tier": 2},
                    "reason": "컨센서스·증권사 투자의견 출처 등급을 '2차·기관'(tier 2)으로 교정",
                })
    return doc


def autofix_quarterly_report(doc: dict, q_facts: dict = None) -> tuple:
    """2026-12-14 2-1 F5 자동 정리:
    1) premise_tags: 02_schema.md 허용 열거값 대응표로 매핑 (대응표 밖 값은 유지 → Q5 실패)
    2) fcf_def: '영업현금흐름 − 설비투자' → ocf_minus_capex, '회사 조정' → company_adjusted
    3) 표 숫자 행: cite/fact가 비어 있고 visual_snapshot·q_facts에 동일 숫자가 있으면 fact 경로 연결 (없으면 실패로 남김)
    4) 인용 도구명/내부 파일명/등급 교정 + 본문 확률 표 SSOT 동기화
    돌려주는 값: (doc, autofix_log_dict)."""
    entries = []

    # 1) premise_tags 열거값 정규화 + core_tags 값→키 교정 + EVENT 문자열→객체 정규화
    val_to_key = {v: k for k, vals in PREMISE_ENUM_ALLOWED.items() for v in vals}
    for pb in (doc.get("playbooks") or []):
        if not isinstance(pb, dict):
            continue
        pid = pb.get("id") or "?"
        mp = pb.get("macro_premise") or {}
        ptags = mp.get("premise_tags")
        if isinstance(ptags, dict):
            for k, allowed in PREMISE_ENUM_ALLOWED.items():
                raw_v = ptags.get(k)
                if raw_v is None or raw_v in allowed:
                    continue
                norm_k = str(raw_v).strip().upper().replace(" ", "_").replace("-", "_")
                mapped = PREMISE_ENUM_SYNONYMS.get(k, {}).get(norm_k)
                if mapped and mapped in allowed:
                    ptags[k] = mapped
                    entries.append({
                        "category": "premise_tags",
                        "field": f"playbooks[{pid}].macro_premise.premise_tags.{k}",
                        "before": raw_v,
                        "after": mapped,
                        "reason": f"02_schema.md 열거값 대응표로 정규화 ({raw_v} → {mapped})",
                    })
        # core_tags에 premise_tags 키 대신 enum 값이 들어온 경우 키로 자동 교정
        ctags = mp.get("core_tags")
        if isinstance(ctags, list) and ctags:
            fixed_ct = []
            changed_ct = False
            for ct in ctags:
                cts = str(ct).strip()
                if cts in PREMISE_ENUM_ALLOWED:
                    fixed_ct.append(cts)
                elif cts.upper() in val_to_key:
                    fixed_ct.append(val_to_key[cts.upper()])
                    changed_ct = True
                else:
                    fixed_ct.append(cts)
            fixed_ct = list(dict.fromkeys(fixed_ct))
            if changed_ct:
                entries.append({
                    "category": "core_tags",
                    "field": f"playbooks[{pid}].macro_premise.core_tags",
                    "before": list(ctags),
                    "after": fixed_ct,
                    "reason": "core_tags의 열거값 문자열을 premise_tags 키 이름으로 정규화",
                })
                mp["core_tags"] = fixed_ct

        # kill_switch/activation_trigger/milestones의 event[] 정규화 (문자열→객체 + source_type 허용 열거값 교정)
        ALLOWED_ST = {"실적 발표", "가이던스", "10-Q/10-K", "연준", "정부 통계", "신용평가"}
        def _norm_source_type(raw_st: str, what_txt: str = "") -> str:
            s = str(raw_st or "").strip()
            if s in ALLOWED_ST:
                return s
            blob = f"{s} {what_txt}"
            if any(w in blob for w in ("신용평가", "Moody", "Fitch", "S&P Global", "신용등급", "등급 하향")):
                return "신용평가"
            if any(w in blob for w in ("연준", "FOMC", "점도표", "금리 결정")):
                return "연준"
            if any(w in blob for w in ("노동부", "상무부", "BIS", "BLS", "BEA", "정부", "CPI", "PCE", "고용", "실업", "물가", "GDP")):
                return "정부 통계"
            if any(w in blob for w in ("10-Q", "10-K", "SEC", "공시")):
                return "10-Q/10-K"
            if any(w in blob for w in ("가이던스", "전망치")):
                return "가이던스"
            return "실적 발표"

        for sec_k in ("kill_switch", "activation_trigger", "milestones"):
            sec = pb.get(sec_k)
            if not isinstance(sec, dict) or not isinstance(sec.get("event"), list):
                continue
            new_evs = []
            for ei, ev in enumerate(sec["event"]):
                if isinstance(ev, str) and ev.strip():
                    ev_obj = {
                        "id": f"EV_{pid}_{sec_k[:2].upper()}_{ei+1:02d}",
                        "what": ev.strip(),
                        "source_type": _norm_source_type("", ev),
                        "check_by": "2027-03-31",
                    }
                    new_evs.append(ev_obj)
                    entries.append({
                        "category": "event_object",
                        "field": f"playbooks[{pid}].{sec_k}.event[{ei}]",
                        "before": ev,
                        "after": ev_obj,
                        "reason": "문자열 EVENT 항목을 02_schema.md 객체 형식으로 정규화",
                    })
                elif isinstance(ev, dict):
                    raw_st = ev.get("source_type")
                    if raw_st and raw_st not in ALLOWED_ST:
                        new_st = _norm_source_type(raw_st, str(ev.get("what") or ""))
                        ev["source_type"] = new_st
                        entries.append({
                            "category": "event_source_type",
                            "field": f"playbooks[{pid}].{sec_k}.event[{ei}].source_type",
                            "before": raw_st,
                            "after": new_st,
                            "reason": f"EVENT source_type 허용값으로 정규화 ({raw_st} → {new_st})",
                        })
                    new_evs.append(ev)
                else:
                    new_evs.append(ev)
            sec["event"] = new_evs

    # 2) fcf_def 정규화 (A1·A2: '영업현금흐름에서 설비투자를 뺀 표준 FCF' 류 자유 서술 포함)
    def _norm_fcf_def(raw_val: str):
        if not isinstance(raw_val, str) or not raw_val.strip():
            return None
        s = raw_val.strip()
        if s in ("ocf_minus_capex", "company_adjusted"):
            return s
        mapped = FCF_DEF_SYNONYMS.get(s) or FCF_DEF_SYNONYMS.get(s.lower())
        if mapped:
            return mapped
        sl = s.lower()
        if ("영업현금흐름" in s and ("설비투자" in s or "capex" in sl)) or ("ocf" in sl and "capex" in sl) or ("표준 fcf" in sl and "조정" not in s and "adjusted" not in sl):
            return "ocf_minus_capex"
        if "회사 조정" in s or "회사조정" in s or "company_adjusted" in sl or "adjusted fcf" in sl or "조정 fcf" in sl:
            return "company_adjusted"
        return None

    for bi, b in enumerate(doc.get("story_blocks") or []):
        if not isinstance(b, dict) or b.get("type") != "earnings_track":
            continue
        raw_top = b.get("fcf_def")
        mapped_top = _norm_fcf_def(raw_top)
        if mapped_top and mapped_top != raw_top:
            b["fcf_def"] = mapped_top
            entries.append({
                "category": "fcf_def",
                "field": f"story_blocks[{bi}].fcf_def",
                "before": raw_top,
                "after": mapped_top,
                "reason": f"fcf_def 허용 열거값으로 정규화 ({raw_top} → {mapped_top})",
            })
        for ri, r in enumerate(b.get("reports") or []):
            if not isinstance(r, dict):
                continue
            raw_r = r.get("fcf_def")
            mapped_r = _norm_fcf_def(raw_r)
            if mapped_r and mapped_r != raw_r:
                r["fcf_def"] = mapped_r
                entries.append({
                    "category": "fcf_def",
                    "field": f"story_blocks[{bi}].reports[{ri}].fcf_def",
                    "before": raw_r,
                    "after": mapped_r,
                    "reason": f"fcf_def 허용 열거값으로 정규화 ({raw_r} → {mapped_r})",
                })

    # 3) 표 숫자 행: cite/fact가 비어 있으면 visual_snapshot / q_facts에서 같은 숫자 경로 매칭
    snap = doc.get("visual_snapshot") or {}
    num_index = _index_snapshot_numbers(snap, q_facts)
    for bi, b in enumerate(doc.get("story_blocks") or []):
        if not isinstance(b, dict):
            continue
        bt = b.get("type")
        if bt in ("data_table", "filing_excerpt"):
            if b.get("cite") or b.get("fact"):
                continue
            dtk = b.get("dissection_ticker") or b.get("ticker")
            row_facts = b.get("row_facts") if isinstance(b.get("row_facts"), dict) else {}
            attached_any = False
            for ri, row in enumerate(b.get("rows") or []):
                if not isinstance(row, list):
                    continue
                row_txt = " ".join(str(c or "") for c in row)
                nums = []
                hint_q = None
                for cell in row:
                    if isinstance(cell, (int, float)) and not isinstance(cell, bool):
                        nums.append(float(cell))
                    elif isinstance(cell, str):
                        mq = re.search(r"202\d-Q[1-4]", cell)
                        if mq:
                            hint_q = mq.group(0)
                        # 날짜(YYYY-MM-DD, MM/DD) 제거 후 숫자만 추출
                        cleaned_cell = re.sub(r"202\d-\d{2}-\d{2}|\b\d{1,2}/\d{1,2}\b", " ", cell)
                        for m_n in re.finditer(r"[+\-−]?\d+(?:\.\d+)?", cleaned_cell):
                            try:
                                nums.append(float(m_n.group(0).replace("−", "-")))
                            except Exception:
                                pass
                if not nums:
                    continue
                matched_path = _match_number_fact_path(nums, num_index, row_text=row_txt, hint_tk=dtk, hint_q=hint_q)
                if matched_path:
                    row_facts[str(ri)] = matched_path
                    attached_any = True
                    entries.append({
                        "category": "table_row_fact",
                        "field": f"story_blocks[{bi}].rows[{ri}]",
                        "before": None,
                        "after": matched_path,
                        "reason": f"visual_snapshot/facts 일치 숫자 경로 자동 연결 ({matched_path})",
                    })
            if attached_any:
                b["row_facts"] = row_facts
        elif bt == "quarter_strip":
            for qi, qit in enumerate(b.get("quarters") or []):
                if not isinstance(qit, dict):
                    continue
                qk = qit.get("q")
                for mi, m in enumerate(qit.get("metrics") or []):
                    if not isinstance(m, dict) or m.get("cite") or m.get("fact"):
                        continue
                    nums = [float(x.replace("−", "-")) for x in re.findall(r"[+\-−]?\d+(?:\.\d+)?", str(m.get("val") or ""))]
                    matched_path = _match_number_fact_path(nums, num_index, row_text=str(m.get("label") or "") + " " + str(m.get("val") or ""), hint_q=qk)
                    if matched_path:
                        m["fact"] = matched_path
                        entries.append({
                            "category": "table_row_fact",
                            "field": f"story_blocks[{bi}].quarters[{qi}].metrics[{mi}]",
                            "before": None,
                            "after": matched_path,
                            "reason": f"visual_snapshot 일치 숫자 경로 자동 연결 ({matched_path})",
                        })

    # 4) 인용 도구명·내부 파일명·출처 등급 교정 + 확률 표 SSOT + belief_vs_outcome/threshold_gauge 보정
    # belief_vs_outcome의 belief_cite가 Q13 창 밖인데 review_4q에 유효한 분기 초 cite가 있으면 자동 동기화
    rev_q_map = {
        str(rq.get("q") or rq.get("quarter") or ""): rq.get("belief_cite")
        for rq in ((doc.get("review_4q") or {}).get("quarters") or [])
        if isinstance(rq, dict) and (rq.get("q") or rq.get("quarter"))
    }
    cits_list = doc.get("citations") or []
    for bi, b in enumerate(doc.get("story_blocks") or []):
        if not isinstance(b, dict):
            continue
        if b.get("type") == "belief_vs_outcome":
            for ri, r in enumerate(b.get("rows") or []):
                if not isinstance(r, dict) or not r.get("q"):
                    continue
                qk = str(r["q"])
                cur_bc = r.get("belief_cite") or []
                cur_ok = bool(cur_bc) and all(isinstance(x, int) and 1 <= x <= len(cits_list) and _cite_in_belief_window(cits_list[x - 1], qk) for x in cur_bc)
                ref_bc = rev_q_map.get(qk) or []
                ref_ok = bool(ref_bc) and all(isinstance(x, int) and 1 <= x <= len(cits_list) and _cite_in_belief_window(cits_list[x - 1], qk) for x in ref_bc)
                if not cur_ok and ref_ok:
                    entries.append({
                        "category": "belief_cite_ssot",
                        "field": f"story_blocks[{bi}].rows[{ri}].belief_cite",
                        "before": cur_bc,
                        "after": ref_bc,
                        "reason": f"{qk} belief_cite를 review_4q의 유효 분기 초 출처({ref_bc})로 동기화",
                    })
                    r["belief_cite"] = list(ref_bc)
        elif b.get("type") == "threshold_gauge":
            # visual_snapshot에 있는 current 값이 비어 있으면 자동 채움 (I11 방지)
            for gi, it in enumerate(b.get("items") or [b]):
                if not isinstance(it, dict) or it.get("current") is not None:
                    continue
                sym = str(it.get("target") or it.get("symbol") or "").upper()
                if not sym:
                    continue
                s_rows = (snap.get("series") or {}).get(sym)
                val_fill = None
                if isinstance(s_rows, list) and s_rows:
                    last = s_rows[-1]
                    val_fill = float(last[4] if len(last) >= 5 else last[1])
                elif isinstance((snap.get("rel") or {}).get(sym), dict) and snap["rel"][sym].get("close") is not None:
                    val_fill = float(snap["rel"][sym]["close"])
                if val_fill is not None:
                    it["current"] = round(val_fill, 4)
                    entries.append({
                        "category": "threshold_gauge_current",
                        "field": f"story_blocks[{bi}].items[{gi}].current",
                        "before": None,
                        "after": it["current"],
                        "reason": f"threshold_gauge {sym} 비어 있는 current 값을 visual_snapshot({it['current']})으로 보충",
                    })

    # 5) 2026-12-14 fix3 1장 1·3 & 3장 4: 하루 늦은 FRED/지표 날짜 꼬리표 자동 보강(Q2),
    #    독립 해부 heading dissection_kind 동기화, rule_line ref_ids 보충
    _autofix_q2_stale_date_tags(doc, q_facts=q_facts, entries=entries)
    _autofix_heading_dissection_kind(doc, entries=entries)
    _autofix_rule_line_ref_ids(doc, entries=entries)

    sanitize_citations_and_tiers(doc, entries=entries)
    sync_playbook_probabilities_ssot(doc, entries=entries)

    by_cat = {}
    for e in entries:
        by_cat[e["category"]] = by_cat.get(e["category"], 0) + 1
    autofix_log = {
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "applied_count": len(entries),
        "by_category": by_cat,
        "entries": entries,
    }
    return doc, autofix_log


def _autofix_q2_stale_date_tags(doc: dict, q_facts: dict = None, entries: list = None):
    """Q2 자동 꼬리표(1장 1 · 3장 4 기본 켜짐):
    facts의 macro_regime_snapshot(또는 doc 스냅샷)에서 하루 늦게 들어오는 FRED/지표 값(as_of_date < equity_asof)이
    본문/머리/플레이북/개요 문장에 날짜 꼬리표 없이 등장하면, facts의 실제 as_of_date에서만 가져온 '(MM/DD 기준)' 꼬리표를 붙여요."""
    try:
        import check_report as _cr
    except Exception:
        try:
            from scripts import check_report as _cr
        except Exception:
            _cr = None

    snap = doc.get("macro_regime_snapshot") or {}
    f_snap = (q_facts or {}).get("macro_regime_snapshot") or {}
    equity_asof = f_snap.get("equity_asof") or snap.get("equity_asof") or (q_facts or {}).get("market_date") or ""
    src_items = f_snap.get("items") or snap.get("items") or []
    if not src_items:
        return

    terms_p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "check_terms.json")
    terms = {}
    if os.path.exists(terms_p):
        try:
            terms = json.load(open(terms_p, "r", encoding="utf-8"))
        except Exception:
            terms = {}
    words = terms.get("macro_item_words") or {
        "hy_oas": ["하이일드", "HY OAS", "가산금리", "신용 스프레드", "BAMLH0A0HYM2"],
        "icsa": ["실업수당", "신규 실업", "ICSA", "실업 청구"],
        "us02y": ["2년물", "DGS2"],
        "us10y": ["10년물", "DGS10"],
        "us3m": ["3개월물", "DGS3MO"],
        "fed_gap": ["fed_gap", "연준 경로 간극", "피벗 격차"],
    }
    stale_tags = terms.get("stale_tags") or ["전일", "전거래일", "기준", "확정치", "지연"]
    sent_split = _cr.SENT_SPLIT if _cr else re.compile(r"(?<=[.!?。])\s+|\n+")

    stale_specs = []
    for it in src_items:
        if not isinstance(it, dict) or it.get("value") is None:
            continue
        asof = str(it.get("as_of_date") or it.get("asof") or "").strip()
        if not asof or len(asof) < 10:
            continue
        is_stale = bool(it.get("is_stale")) or (bool(equity_asof) and asof < equity_asof)
        if not is_stale:
            continue
        iid = str(it.get("id") or "")
        v = float(it["value"])
        mm, dd = int(asof[5:7]), int(asof[8:10])
        tag_str = f"({mm:02d}/{dd:02d} 기준)"
        pats = []
        if _cr:
            pats.append(_cr.num_pattern(v, 2))
            if iid == "hy_oas":
                pats.append(re.compile(r"(?<![\d])" + str(int(round(v * 100))) + r"\s*bp"))
            if iid == "icsa":
                pats.append(_cr.num_pattern(v, 1))
                pats.append(_cr.num_pattern(v, 0))
        else:
            pats.append(re.compile(rf"(?<![\d.]){re.escape(f'{v:.2f}')}(?![\d.])"))
            if iid == "icsa":
                pats.append(re.compile(rf"(?<![\d.]){int(round(v))}(?![\d.])"))
        # 값 + 단위까지 매칭하는 치환 패턴(꼬리표를 숫자 바로 뒤에 자연스럽게 삽입)
        if iid == "icsa":
            rep_pat = re.compile(rf"((?<![\d.]){int(round(v))}(?:\.0+)?\s*[Kk만건명]?)")
        elif iid == "hy_oas":
            rep_pat = re.compile(rf"((?<![\d.]){re.escape(f'{v:.2f}')}\s*%?|(?<![\d]){int(round(v * 100))}\s*bp)")
        else:
            rep_pat = re.compile(rf"((?<![\d.]){re.escape(f'{v:.2f}')}\s*(?:%p|%|bp)?)")
        stale_specs.append((iid, it.get("name") or iid, asof, f"{mm}/{dd}", f"{mm:02d}/{dd:02d}", tag_str, pats, rep_pat, words.get(iid) or []))

    if not stale_specs:
        return

    def _patch_text(txt: str, field_path: str) -> str:
        if not isinstance(txt, str) or not txt.strip():
            return txt
        parts = re.split(r"((?<=[.!?。])\s+|\n+)", txt)
        changed_any = False
        for pi in range(0, len(parts), 2):
            s = parts[pi]
            if not s or not s.strip():
                continue
            orig_s = s
            for iid, nm, asof, md1, md2, tag_str, pats, rep_pat, kws in stale_specs:
                if not any(p.search(s) for p in pats):
                    continue
                if kws and not any(w in s for w in kws):
                    continue
                tagged = any(t in s for t in stale_tags) or (asof in s) or (md1 in s) or (md2 in s)
                if tagged:
                    continue
                m = rep_pat.search(s)
                if m:
                    s = s[:m.end()] + tag_str + s[m.end():]
            if s != orig_s:
                parts[pi] = s
                changed_any = True
                if entries is not None:
                    entries.append({
                        "category": "q2_stale_date_tag",
                        "field": field_path,
                        "before": orig_s[:140],
                        "after": s[:160],
                        "reason": "하루 늦은 FRED/지표 값에 facts as_of_date 기준 날짜 꼬리표 자동 부착(Q2)",
                    })
        return "".join(parts) if changed_any else txt

    # Q2가 검사하는 주요 텍스트 경로 전체 순회
    hdr = doc.get("header")
    if isinstance(hdr, dict):
        for k in ("headline", "summary", "probability_reason"):
            if isinstance(hdr.get(k), str):
                hdr[k] = _patch_text(hdr[k], f"header.{k}")
        ap = hdr.get("active_premise")
        if isinstance(ap, dict):
            for k in ("thesis_summary", "headline", "text", "note"):
                if isinstance(ap.get(k), str):
                    ap[k] = _patch_text(ap[k], f"header.active_premise.{k}")
        for mi, m in enumerate(hdr.get("macro_strip") or []):
            if isinstance(m, dict) and isinstance(m.get("text"), str):
                m["text"] = _patch_text(m["text"], f"header.macro_strip[{mi}].text")

    for pi, pb in enumerate(doc.get("playbooks") or []):
        if not isinstance(pb, dict):
            continue
        if isinstance(pb.get("one_liner"), str):
            pb["one_liner"] = _patch_text(pb["one_liner"], f"playbooks[{pi}].one_liner")
        mp = pb.get("macro_premise")
        if isinstance(mp, dict) and isinstance(mp.get("text"), str):
            mp["text"] = _patch_text(mp["text"], f"playbooks[{pi}].macro_premise.text")

    outl = doc.get("outline")
    if isinstance(outl, dict):
        for ci, ch in enumerate(outl.get("chapters") or []):
            if isinstance(ch, dict):
                for k in ("claim", "summary", "title"):
                    if isinstance(ch.get(k), str):
                        ch[k] = _patch_text(ch[k], f"outline.chapters[{ci}].{k}")

    for bi, b in enumerate(doc.get("story_blocks") or []):
        if not isinstance(b, dict):
            continue
        for k in ("text", "caption", "note", "summary", "takeaway", "counter_evidence", "rebuttal", "break_trigger"):
            if isinstance(b.get(k), str):
                b[k] = _patch_text(b[k], f"story_blocks[{bi}].{k}")


def _autofix_heading_dissection_kind(doc: dict, entries: list = None):
    """독립 해부(independent_dissections / dissections[kind='independent']) 종목의 heading 블록에
    dissection_kind='independent'를 일관되게 맞춰요(1장 3)."""
    indep_tks = {
        str(ind.get("ticker") or "").upper()
        for ind in (doc.get("independent_dissections") or [])
        if isinstance(ind, dict) and ind.get("ticker")
    }
    for d in (doc.get("dissections") or []):
        if isinstance(d, dict) and str(d.get("kind") or "").lower() == "independent" and d.get("ticker"):
            indep_tks.add(str(d["ticker"]).upper())
    if not indep_tks:
        return
    for bi, b in enumerate(doc.get("story_blocks") or []):
        if not isinstance(b, dict) or b.get("type") != "heading":
            continue
        htk = str(b.get("dissection_ticker") or b.get("ticker") or "").upper()
        if not htk:
            bid = str(b.get("id") or "")
            if bid.startswith("ch_dissect_"):
                htk = bid[len("ch_dissect_"):].upper()
        if htk and htk in indep_tks and b.get("dissection_kind") != "independent":
            old_v = b.get("dissection_kind")
            b["dissection_kind"] = "independent"
            if entries is not None:
                entries.append({
                    "category": "heading_dissection_kind",
                    "field": f"story_blocks[{bi}].dissection_kind",
                    "before": old_v,
                    "after": "independent",
                    "reason": f"독립 해부 종목 {htk} heading의 dissection_kind를 'independent'로 동기화",
                })


def _autofix_rule_line_ref_ids(doc: dict, entries: list = None):
    """rule_line의 ref_ids가 본문이 나열한 같은 갈래·같은 섹션(kill/activate/milestone) 조건 ID를
    모두 담도록 자동 보충해요(1장 3)."""
    conds_by_prefix = {}
    all_conds = []
    for pb in (doc.get("playbooks") or []):
        if not isinstance(pb, dict):
            continue
        pid = str(pb.get("id") or "").upper()
        for sec_k, code in (("kill_switch", "K"), ("activation_trigger", "T"), ("milestones", "M")):
            sec = pb.get(sec_k) or {}
            if not isinstance(sec, dict):
                continue
            prefix = f"{pid}_{code}_"
            for grp in ("price", "auto", "event"):
                for c in (sec.get(grp) or []):
                    if not isinstance(c, dict) or not c.get("id"):
                        continue
                    cid = str(c["id"])
                    conds_by_prefix.setdefault(prefix, []).append((cid, grp, c))
                    all_conds.append((cid, prefix, grp, c))

    def _cond_mentioned(txt: str, grp: str, c: dict) -> bool:
        if grp in ("price", "auto"):
            lv = c.get("level")
            tgt = str(c.get("target") or "").upper()
            if lv is None:
                return False
            lv_f = float(lv)
            lv_strs = {f"{lv_f:g}", f"{lv_f:.2f}", f"{lv_f:.1f}"}
            if abs(lv_f - round(lv_f)) < 1e-6:
                lv_strs.add(str(int(round(lv_f))))
            if not any(ls in txt for ls in lv_strs):
                return False
            tgt_kws = {
                "BAMLH0A0HYM2": ("하이일드", "HY", "가산금리"),
                "HYG/IEF": ("HYG/IEF", "하이일드/국채", "체온계"),
                "VIX": ("VIX", "변동성"),
                "^VIX": ("VIX", "변동성"),
                "DGS2": ("2년물", "US02Y", "DGS2"),
                "US02Y": ("2년물", "US02Y", "DGS2"),
                "DGS10": ("10년물", "US10Y", "DGS10"),
                "US10Y": ("10년물", "US10Y", "DGS10"),
                "ICSA": ("실업수당", "ICSA", "신규 실업"),
                "UNRATE": ("실업률", "UNRATE"),
                "SMH": ("SMH", "반도체"),
            }.get(tgt, (tgt,))
            return any(kw in txt for kw in tgt_kws)
        else:
            what = str(c.get("what") or "").strip()
            if not what:
                return False
            tokens = [w for w in re.findall(r"[A-Z0-9가-힣]{2,}", what) if w not in ("발표", "확인", "연속", "이상", "이하", "기준")]
            return sum(1 for w in tokens[:6] if w in txt) >= 2

    for bi, b in enumerate(doc.get("story_blocks") or []):
        if not isinstance(b, dict) or b.get("type") != "rule_line":
            continue
        txt = str(b.get("text") or "")
        if not txt:
            continue
        raw_refs = b.get("ref_ids")
        refs = list(raw_refs) if isinstance(raw_refs, list) else []
        if not refs:
            continue
        # 이미 담긴 ref_ids의 prefix(예: BASE_K_) 계열 조건 중 본문에 나열된 것을 모두 추가
        prefixes = set()
        for r in refs:
            m_p = re.match(r"^([A-Z]+_[KTM]_)", str(r))
            if m_p:
                prefixes.add(m_p.group(1))
        if not prefixes:
            continue
        added = []
        for pfx in sorted(prefixes):
            for cid, grp, c in conds_by_prefix.get(pfx, []):
                if cid not in refs and _cond_mentioned(txt, grp, c):
                    refs.append(cid)
                    added.append(cid)
        if added:
            old_refs = list(raw_refs)
            b["ref_ids"] = refs
            if entries is not None:
                entries.append({
                    "category": "rule_line_ref_ids",
                    "field": f"story_blocks[{bi}].ref_ids",
                    "before": old_refs,
                    "after": refs,
                    "reason": f"rule_line 본문이 나열한 조건 ID({', '.join(added)})를 ref_ids에 보충",
                })


def sync_candidates_wide_ssot(doc: dict, wide_doc: dict = None, ps_doc: dict = None) -> dict:
    """I3 단일 진실 원천(SSOT): 1Y·2Y SPY 대비, 52주 고점 대비, 3M, 반응 판정을 candidates_wide 한 곳에서만 동기화해요."""
    wide_by_tk = {str(c.get("ticker") or "").upper(): c for c in ((wide_doc or {}).get("candidates") or []) if isinstance(c, dict)}
    ps_items = (ps_doc or {}).get("items") or {}

    indep_tks = {str(ind.get("ticker") or "").upper() for ind in (doc.get("independent_dissections") or []) if isinstance(ind, dict) and ind.get("ticker")}
    for d in (doc.get("dissections") or []):
        if not isinstance(d, dict) or not d.get("ticker"):
            continue
        tk = str(d["ticker"]).upper()
        if tk in indep_tks:
            d["kind"] = "independent"
        wc = wide_by_tk.get(tk) or {}
        if wc.get("reaction_verdict"):
            d["reaction_verdict"] = wc["reaction_verdict"]
        if wc.get("vs_52w_high_pct") is not None:
            d["vs_52w_high_pct"] = wc["vs_52w_high_pct"]
        if wc.get("ex_spy_1y") is not None:
            d["ex_spy_1y"] = wc["ex_spy_1y"]
        if wc.get("ex_spy_2y") is not None:
            d["ex_spy_2y"] = wc["ex_spy_2y"]
        elif (ps_items.get(tk) or {}).get("ex_spy_2y") is not None:
            d["ex_spy_2y"] = ps_items[tk]["ex_spy_2y"]
        if wc.get("ex_spy_3m") is not None:
            d["ex_spy_3m"] = wc["ex_spy_3m"]
        # A8: price_position의 sma50/sma200/vs200_pct를 candidates_wide 계산값으로 채우고 도구 문구 제거
        pp = d.get("price_position")
        if isinstance(pp, dict) and wc:
            if pp.get("vs200_pct") is None and wc.get("vs200_pct") is not None:
                pp["vs200_pct"] = wc["vs200_pct"]
            if pp.get("sma200") is None and wc.get("ma200") is not None:
                pp["sma200"] = wc["ma200"]
            if pp.get("sma50") is None and wc.get("ma50") is not None:
                pp["sma50"] = wc["ma50"]
            if pp.get("vs50_pct") is None and wc.get("vs50_pct") is not None:
                pp["vs50_pct"] = wc["vs50_pct"]
            if isinstance(pp.get("vs200_note"), str) and any(w in pp["vs200_note"] for w in ("장부", "파이썬", "Python")):
                pp.pop("vs200_note", None)
        if d.get("kind") == "independent":
            ev = d.setdefault("path_independent_evidence", {})
            if tk in ps_items:
                ev["regimes"] = (ps_items[tk] or {}).get("regimes") or {}
            # independent_dissections[]에 기록된 Q16 4조건 필드를 dissections[].path_independent_evidence로 자동 동기화
            for ind in (doc.get("independent_dissections") or []):
                if isinstance(ind, dict) and str(ind.get("ticker") or "").upper() == tk:
                    for ik in ("ocf_positive", "ocf_ttm", "non_macro_primary_cite", "primary_driver"):
                        if ind.get(ik) is not None and ev.get(ik) is None:
                            ev[ik] = ind[ik]
                    if ind.get("driver") and not ev.get("primary_driver"):
                        ev["primary_driver"] = ind["driver"]

    # horizon_chips 블록 동기화 + independent heading dissection_kind 동기화
    for b in (doc.get("story_blocks") or []):
        if not isinstance(b, dict):
            continue
        if b.get("type") == "heading":
            htk = str(b.get("dissection_ticker") or b.get("ticker") or "").upper()
            if not htk:
                bid = str(b.get("id") or "")
                if bid.startswith("ch_dissect_"):
                    htk = bid[len("ch_dissect_"):].upper()
            if htk and htk in indep_tks:
                b["dissection_kind"] = "independent"
            continue
        if b.get("type") != "horizon_chips":
            continue
        tk = str(b.get("ticker") or b.get("dissection_ticker") or "").upper()
        wc = wide_by_tk.get(tk) or {}
        if not wc:
            continue
        if wc.get("ex_spy_1y") is not None:
            b["ex_spy_1y"] = wc["ex_spy_1y"]
        if wc.get("ex_spy_2y") is not None:
            b["ex_spy_2y"] = wc["ex_spy_2y"]
        elif (ps_items.get(tk) or {}).get("ex_spy_2y") is not None:
            b["ex_spy_2y"] = ps_items[tk]["ex_spy_2y"]
        if wc.get("vs_52w_high_pct") is not None:
            b["vs_52w_high_pct"] = wc["vs_52w_high_pct"]
        if wc.get("reaction_verdict"):
            b["verdict"] = wc["reaction_verdict"]
    return doc


def detect_repeated_audit_issues(prev_audit: dict, cur_audit: dict) -> list:
    """이전 바퀴와 같은 장·같은 규칙의 지적이 되풀이됐는지 찾아내요(1장: 반복 지적은 audit_open.md로 넘김)."""
    prev_sigs = set()
    for it in ((prev_audit or {}).get("issues") or []):
        if isinstance(it, dict):
            sig = f"{str(it.get('chapter') or '').strip()}|{str(it.get('rule') or it.get('criterion') or '').strip()[:36]}"
            if sig != "|":
                prev_sigs.add(sig)
    repeated = []
    for it in ((cur_audit or {}).get("issues") or []):
        if isinstance(it, dict):
            sig = f"{str(it.get('chapter') or '').strip()}|{str(it.get('rule') or it.get('criterion') or '').strip()[:36]}"
            if sig in prev_sigs:
                repeated.append(it)
    return repeated


def build_audit_open_md(audit_doc: dict, checks_doc: dict = None, fix_round: int = 2, repeated_issues: list = None) -> str:
    """1장: G' 최대 2회 뒤에도 남은 감사 지적 및 Python 검사 항목을 장별로 묶어 audit_open.md로 만들어요."""
    lines = [
        f"# 미해결 감사 · 검사 항목 (`audit_open.md` · 고침 {fix_round}회차 종료)",
        "",
        f"- 감사 판정: **{(audit_doc or {}).get('verdict', 'UNKNOWN')}** (고침 상한 {MAX_G_PRIME_ROUNDS}회 도달로 추가 재실행 중단 → 사람 검토 H로 넘김)",
        f"- Python 검사: `passed={(checks_doc or {}).get('passed')}` · 실패 {len((checks_doc or {}).get('fails') or [])}건 · 경고 {len((checks_doc or {}).get('warns') or [])}건",
        "",
    ]
    if repeated_issues:
        lines.append("## 이전 바퀴와 되풀이된 지적 (조기 넘김 대상)")
        for it in repeated_issues:
            lines.append(f"- **[{it.get('id', '-')}] {it.get('chapter', '')}** ({it.get('rule') or it.get('criterion') or ''}): {it.get('problem') or it.get('detail') or ''}")
        lines.append("")

    # 장별 감사 지적 묶기
    by_ch = {}
    for it in ((audit_doc or {}).get("issues") or []):
        if not isinstance(it, dict):
            continue
        ch = str(it.get("chapter") or "전체").strip()
        by_ch.setdefault(ch, []).append(it)

    lines.append("## 독립 감사관 남은 지적 (장별)")
    if not by_ch:
        lines.append("- 없음")
    else:
        for ch, items in by_ch.items():
            lines.append(f"### {ch}")
            for it in items:
                sev = it.get("severity") or ""
                rule = it.get("rule") or it.get("criterion") or ""
                prob = it.get("problem") or it.get("detail") or ""
                fix = it.get("fix") or ""
                lines.append(f"- **[{it.get('id', '-')} · {sev}] {rule}:** {prob}")
                if fix:
                    lines.append(f"  - 권고: {fix}")
            lines.append("")

    fails = (checks_doc or {}).get("fails") or []
    lines.append(f"## Python Q1~Q23 남은 실패 ({len(fails)}건)")
    if not fails:
        lines.append("- 없음")
    else:
        for f in fails:
            lines.append(f"- **[{f.get('check')}] `{f.get('field')}`**: {f.get('reason')}")
    lines.append("")
    return "\n".join(lines)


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
    audit_open_md: str = "",
    usage_log: dict = None,
    autofix_log: dict = None,
    gate_e3: dict = None,
    screenshot_paths: list = None,
    review_base: str = DEFAULT_REVIEW_BASE,
    stamp: str = None,
    fix_round: int = None,
) -> str:
    """7장 + 2026-12-14 보완 검토용 내보내기 폴더를 repo 바깥 경로에 생성해요."""
    ts = stamp or dt.datetime.now().strftime("%Y%m%d_%H%M")
    if fix_round is not None and fix_round > 0 and f"_fix{fix_round}" not in ts:
        ts = f"{ts}_fix{fix_round}"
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
    if audit_open_md:
        _wtext("audit_open.md", audit_open_md)
    if usage_log is not None:
        _wjson("usage_log.json", usage_log)
    if autofix_log is not None:
        _wjson("autofix_log.json", autofix_log)
    if gate_e3 is not None:
        _wjson("gate_e3.json", gate_e3)
    for sp in (screenshot_paths or []):
        if sp and os.path.exists(sp):
            shutil.copy2(sp, os.path.join(out_dir, os.path.basename(sp)))
    return out_dir
