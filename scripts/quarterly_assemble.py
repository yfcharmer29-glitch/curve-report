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
ANY_CITE_TAG_RE = re.compile(r"\[([a-zA-Z]?\d+)\]")
INTERNAL_META_KEYS = (
    "peer_reaction_source", "trail_source", "distance_source",
    "rank_source", "values_source", "null_fill", "data_ref",
)


def normalize_global_citations(doc: dict, extra_cite_docs: list = None, search_logs_dir: str = None) -> dict:
    """F5 후처리: 장별 로컬 출처([1]~[n], [c..], [q..], [r..], [d..]) 및 earnings_track 문자열 cite를
    전역 citations[] 정수 ID([1]..[N])로 자동 연결하고, 본문에 섞인 로컬 출처 목록 문단을 정리해요."""
    citations = []
    key_to_gid = {}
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

    def _register_cite(c: dict, raw_key: str = None) -> int:
        src = str(c.get("source") or "").strip()
        title = str(c.get("title") or "").strip()
        date = str(c.get("date") or "").strip()[:10]
        url = str(c.get("url") or "").strip()
        if "vertexaisearch.cloud.google.com" in url:
            url = ""
        sig = f"{src.lower()[:32]}|{date}|{title.lower()[:32]}"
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
        if raw_key:
            key_to_gid[str(raw_key).strip()] = gid
        if c.get("id") is not None:
            key_to_gid[str(c["id"]).strip()] = gid
        return gid

    # 1) 전역 + 보조(D1/E2/E3) citations 등록
    for c in (doc.get("citations") or []):
        if isinstance(c, dict):
            _register_cite(c, str(c.get("id")) if c.get("id") is not None else None)
    for src_d in (extra_cite_docs or []):
        if not isinstance(src_d, dict):
            continue
        for c in (src_d.get("citations") or []):
            if isinstance(c, dict):
                _register_cite(c, str(c.get("id")) if c.get("id") is not None else None)

    # 2) 장별 로컬 출처 목록 문단 추출 및 전역 등록 (본문에서 제거)
    blocks = doc.get("story_blocks") or []
    ch_local_maps = {}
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
                })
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

    def _resolve_cite_ref(val, ch_id: str, hint_tk: str = None, hint_date: str = None):
        """문자열/배열 cite 값을 유효한 전역 정수 ID 배열로 변환해요."""
        lmap = ch_local_maps.get(ch_id) or {}
        raw_items = val if isinstance(val, list) else ([val] if val is not None else [])
        out_ids = []
        for it in raw_items:
            if isinstance(it, int) and 1 <= it <= len(citations):
                out_ids.append(it)
                continue
            s = str(it or "").strip().strip("[]")
            if not s:
                continue
            if s in lmap:
                out_ids.append(lmap[s])
            elif s in key_to_gid:
                out_ids.append(key_to_gid[s])
            elif s.isdigit() and 1 <= int(s) <= len(citations):
                out_ids.append(int(s))
            else:
                # 문자열 설명(예: "PANW Q1 FY27 보도자료 (2026-11-20)") → 날짜·키워드 매칭 또는 신규 등록
                matched = None
                su = s.upper()
                if hint_tk and hint_tk.upper() in ticker_cites:
                    for cid in ticker_cites[hint_tk.upper()]:
                        cobj = citations[cid - 1]
                        if hint_date and str(cobj.get("date") or "")[:7] == str(hint_date)[:7]:
                            matched = cid
                            break
                    if matched is None:
                        matched = ticker_cites[hint_tk.upper()][0]
                if matched is None:
                    # 문자열 자체가 설명이면 전역 citations에 1건 등록
                    if len(s) >= 4 and s.lower() not in ("none", "null", "n/a", "-", "—"):
                        m_dt = re.search(r"(202\d-\d{2}-\d{2})", s)
                        matched = _register_cite({
                            "source": (hint_tk or s.split()[0])[:32],
                            "title": s[:140],
                            "date": (m_dt.group(1) if m_dt else (hint_date or (doc.get("meta") or {}).get("draft_asof") or "2026-12-11"))[:10],
                            "grade": "1차",
                            "tier": 1,
                        })
                if matched:
                    out_ids.append(matched)
        if not out_ids and hint_tk and hint_tk.upper() in ticker_cites:
            out_ids.append(ticker_cites[hint_tk.upper()][0])
        return list(dict.fromkeys(out_ids))

    def _rewrite_tags_in_text(text: str, ch_id: str) -> str:
        if not isinstance(text, str) or "[" not in text:
            return text
        lmap = ch_local_maps.get(ch_id) or {}
        def _rep(m):
            tok = m.group(1)
            if tok in lmap:
                return f"[{lmap[tok]}]"
            if tok in key_to_gid:
                return f"[{key_to_gid[tok]}]"
            return m.group(0)
        return ANY_CITE_TAG_RE.sub(_rep, text)

    # 3) 본문 전체 블록의 각주 태그·cite 필드 정규화 + 내부 도구 메타 키 제거
    cur_ch = "global"
    for b in cleaned_blocks:
        if not isinstance(b, dict):
            continue
        if b.get("type") == "heading":
            cur_ch = b.get("id") or cur_ch
        for ik in INTERNAL_META_KEYS:
            b.pop(ik, None)
        bt = b.get("type")
        dtk = str(b.get("dissection_ticker") or b.get("ticker") or "").upper() or None
        for k in ("text", "caption", "note", "takeaway", "summary", "title", "counter_evidence", "rebuttal", "break_trigger"):
            if isinstance(b.get(k), str):
                b[k] = _rewrite_tags_in_text(b[k], cur_ch)
        if bt == "earnings_track":
            for r in (b.get("reports") or []):
                if isinstance(r, dict):
                    cids = _resolve_cite_ref(r.get("cite"), cur_ch, hint_tk=dtk, hint_date=r.get("date"))
                    if cids:
                        r["cite"] = cids
                    for rk in ("review", "lens", "quarter_view_note"):
                        if isinstance(r.get(rk), str):
                            r[rk] = _rewrite_tags_in_text(r[rk], cur_ch)
        elif bt == "belief_vs_outcome":
            for r in (b.get("rows") or []):
                if isinstance(r, dict):
                    if r.get("belief_cite") is not None:
                        cids = _resolve_cite_ref(r.get("belief_cite"), cur_ch)
                        if cids:
                            r["belief_cite"] = cids
                    if r.get("outcome_cite") is not None:
                        ocids = _resolve_cite_ref(r.get("outcome_cite"), cur_ch)
                        if ocids:
                            r["outcome_cite"] = ocids
                    if r.get("q") and not r.get("outcome_fact") and not r.get("outcome_cite"):
                        r["outcome_fact"] = f"quarters.{r['q']}.indices.SPY.ret"
        elif bt == "missed_table":
            for r in (b.get("rows") or []):
                if isinstance(r, dict) and r.get("cite") is not None:
                    if isinstance(r["cite"], list):
                        cids = _resolve_cite_ref(r["cite"], cur_ch, hint_tk=r.get("ticker"))
                        if cids:
                            r["cite"] = cids
        elif bt == "filing_excerpt":
            if b.get("cite") is not None:
                cids = _resolve_cite_ref(b.get("cite"), cur_ch, hint_tk=dtk)
                if cids:
                    b["cite"] = cids

    doc["story_blocks"] = cleaned_blocks
    doc["citations"] = citations
    return doc


def sync_candidates_wide_ssot(doc: dict, wide_doc: dict = None, ps_doc: dict = None) -> dict:
    """I3 단일 진실 원천(SSOT): 1Y·2Y SPY 대비, 52주 고점 대비, 3M, 반응 판정을 candidates_wide 한 곳에서만 동기화해요."""
    wide_by_tk = {str(c.get("ticker") or "").upper(): c for c in ((wide_doc or {}).get("candidates") or []) if isinstance(c, dict)}
    ps_items = (ps_doc or {}).get("items") or {}

    for d in (doc.get("dissections") or []):
        if not isinstance(d, dict) or not d.get("ticker"):
            continue
        tk = str(d["ticker"]).upper()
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
        if d.get("kind") == "independent" and tk in ps_items:
            ev = d.setdefault("path_independent_evidence", {})
            ev["regimes"] = (ps_items[tk] or {}).get("regimes") or {}

    # horizon_chips 블록도 candidates_wide SSOT 값으로 자동 동기화
    for b in (doc.get("story_blocks") or []):
        if not isinstance(b, dict) or b.get("type") != "horizon_chips":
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
    for sp in (screenshot_paths or []):
        if sp and os.path.exists(sp):
            shutil.copy2(sp, os.path.join(out_dir, os.path.basename(sp)))
    return out_dir
