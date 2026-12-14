"""claude-week 판정·감사·분기 재채점 세션 도우미 (2026-12-14 · 이번 주만 · 안내서 claude_week_runbook.md)

진행 세션은 자료 묶기(파일 옮기기)와 결과 JSON 형식 확인·저장만 한다. 내용은 새 `claude -p --model opus` 세션이 쓴다.
새 세션은 파일 읽기 도구(Read·Grep·Glob)만 쓰고, 결과 JSON을 답으로 낸다. 서로의 대화는 넘기지 않는다.

  python scripts/claude_week_session.py session daily_judge  <asof> data/neon_judge.json
  python scripts/claude_week_session.py session daily_audit  <asof> data/audit.json
  python scripts/claude_week_session.py session weekly_judge <asof> data/weekly/judge_<asof>.json
  python scripts/claude_week_session.py session weekly_audit <asof> data/weekly/audit_<asof>.json
  python scripts/claude_week_session.py session weekly_qreview <asof> data/weekly/quarterly_review_<asof>.json
  python scripts/claude_week_session.py revise daily  <asof> <round>   # 감사 불합격 → 글쓴이 되돌리기 자료
  python scripts/claude_week_session.py revise weekly <asof> <round>
자료 묶음·원문 출력은 out/claude_week/ (git 제외)에 둔다.
"""
import argparse, json, os, sys, time, subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, "out", "claude_week")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import run_opus_writer as row  # find_claude_cli, build_clean_env, extract_json_object
import usage_tracker as ut

sys.stdout.reconfigure(encoding="utf-8")


def load(p, d=None):
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return d


def dump(p, obj, indent=1):
    os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=indent)


def build_pack(role, asof):
    pack = os.path.join(WORK, f"pack_{role}_{asof}")
    os.makedirs(pack, exist_ok=True)
    files = []
    weekly = role.startswith("weekly")
    facts = load(os.path.join(ROOT, "data", "weekly", f"facts_{asof}.json") if weekly else os.path.join(ROOT, "data", "facts.json"), {})
    name = "facts_weekly_slim.json" if weekly else "facts_slim.json"
    # 판정관에게는 주간 넘김의 결론·이유를 넘기지 않는다(독립 판단 · 넘김 가-3): handoff_today는 판정관 사본에서 뺀다.
    # 깨짐선을 처음 깬 종목은 이름·Python 숫자만 handoff_pullback_candidates로 남는다.
    drop = {"bars"} | ({"handoff_today"} if role in ("daily_judge", "weekly_judge") else set())
    dump(os.path.join(pack, name), {k: v for k, v in facts.items() if k not in drop})
    files.append((name, "facts에서 일봉(bars)" + ("·주간 넘김(handoff_today)" if "handoff_today" in drop else "") + "만 뺀 사본"))
    if role in ("weekly_audit", "daily_audit"):
        wc_path = os.path.join(ROOT, "data", "weekly", f"writer_context_{asof}.json") if weekly else os.path.join(ROOT, "data", "writer_context.json")
        wc = load(wc_path, {})
        dump(os.path.join(pack, "python_symbol_stats.json"),
             {k: wc.get(k) for k in ("symbol_stats_and_fundamentals", "recent_10d_ohlcv")})
        files.append(("python_symbol_stats.json", "집필 자료 중 Python이 일봉에서 계산한 종목 통계(이동평균·일간/5일 등락·52주 고저)·최근 10일 일봉 — 본문 숫자 대조용"))
    if role == "weekly_audit":
        r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "check_report.py"), "--weekly",
                            os.path.join(ROOT, "data", "weekly", f"{asof}.json"), "--weekly-facts",
                            os.path.join(ROOT, "data", "weekly", f"facts_{asof}.json")],
                           cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
        with open(os.path.join(pack, "weekly_check_output.txt"), "w", encoding="utf-8") as f:
            f.write((r.stdout or "") + (r.stderr or "") + f"\n(exit={r.returncode})\n")
        files.append(("weekly_check_output.txt", "주간 Python 검사 출력"))
    if role in ("daily_judge", "weekly_judge"):
        # 동인 지도(2026-12-14): '무엇을 볼지'만 넘긴다. 분기 갈래 연결·확률은 빠진 판정관용 사본.
        try:
            import drivers as dv
            drv, _ = dv.load_active_drivers()
            if drv:
                dump(os.path.join(pack, "drivers_map.json"), dv.judge_view(drv))
                files.append(("drivers_map.json", "동인 지도(다리·볼 것·소식 칸·판독 규칙 · 분기 갈래·확률 없음)"))
        except Exception as e:
            print(f"(동인 지도 묶기 생략: {e})")
    ledger = load(os.path.join(ROOT, "data", "ledger.json"), {})
    if role == "weekly_qreview":
        dump(os.path.join(pack, "ledger.json"), ledger)
        files.append(("ledger.json", "data/ledger.json 사본"))
    else:
        # 데일리·주간 판정/감사는 분기 갈래·확률을 읽지 않는다(독립 판단 원칙)
        dump(os.path.join(pack, "ledger_no_quarterly.json"), {k: v for k, v in ledger.items() if k != "quarterly_registry"})
        files.append(("ledger_no_quarterly.json", "data/ledger.json 사본(분기 등록부 quarterly_registry만 뺌)"))
    return pack, files


COMMON_TAIL = """
규칙: 새 숫자를 계산하지 않습니다(자료에 있는 숫자만 인용). PER·싸다/비싸다 금지. 매매 지시 표현 금지. '강화'는 새 1차 사실이 있을 때만.
출력: 마지막 답에 JSON 객체 하나만 ```json 코드펜스로 내세요. 다른 설명은 붙이지 마세요. 파일을 쓰려고 하지 마세요(진행자가 저장합니다).
"""

PROMPTS = {
"daily_judge": """당신은 Curve Report 판정관(cr-judge, 데일리 모드)입니다. 진행자와 분리된 새 세션입니다.
기준일(market_date): {asof}

먼저 Read로 읽으세요.
- {root}/docs/01_constitution.md (최상위 규칙)
- {root}/.agents/agents/2_judge.md (당신의 지침 · '주간 모드'·'분기 전용' 칸은 읽지 않음)
- {root}/docs/02_schema.md 의 '4. neon_judge.json'과 '4-B. ledger.json' 절
- {root}/data/news.md (오늘 뉴스·반론 검색 원문 정리)
- 자료 묶음 폴더 {pack} 의 파일: {files}
  (JSON은 큰 파일입니다. Grep으로 필요한 칸을 찾고 Read의 offset/limit으로 나눠 읽으세요.)
분기 전망 파일(data/quarterly/)은 읽지 않습니다.

할 일: 2_judge.md 데일리 규칙대로 판정해 `data/neon_judge.json` 형식(02_schema.md 4절) JSON 하나를 만드세요.
asof는 "{asof}"로 쓰고, macro_evidence · thesis_updates[] · ledger_stress_test[] · stock_role_judgments[] · daily_claim_grading[](오늘의 새 주장 0~2개, 2_judge.md 4번의 숫자 칸 모두) · user_rule_check(해당 시) · strong_opinions[](각자 invalidation)를 갖추세요.
동인 지도(2_judge.md 7번): facts_slim.json의 drivers_today.pullbacks[] 종목마다 pullback_verdicts[] 하나(falsifier 필수, suspect_stock이면 이유를 그 자리에서 찾아 reason_kind 넷 중 하나 · 순서 leg_hit > burden > transient > not_found, 지속형 짐(진행 중 인수 희석·소송·규제 심사)이 하나라도 있으면 burden · 판독 전에 ledger.json의 그 종목 기존 사유를 같이 봄 · "급등 뒤 차익 실현"은 pullbacks[].r20이 run_up_r20_ge 이상일 때만), 다리 소식이 있으면 leg_news_flags[](없으면 []).
facts_slim.json의 handoff_pullback_candidates[](있을 때만) 종목도 같은 네 갈래 표로 pullback_verdicts[]에 하나씩 넣고 "source":"handoff"를 답니다(python_classification은 null · 종목 이름과 숫자만 받았으니 이유는 1차 출처로 직접 찾음).
facts.retired_levels 숫자는 어디에도 쓰지 않습니다.
""" + COMMON_TAIL,
"daily_audit": """당신은 Curve Report 독립 감사관(cr-auditor, 데일리 모드)입니다. 판정관·글쓴이와 다른 새 세션입니다.
기준일(market_date): {asof}

먼저 Read로 읽으세요.
- {root}/docs/01_constitution.md, {root}/docs/03_workflow.md
- {root}/.agents/agents/4_auditor.md (검수 체크리스트 1~17 · 주간·분기 전용 칸은 읽지 않음)
- 감사 대상 본문: {root}/data/narr.json
- Python 검사 결과: {root}/data/checks.json
- {root}/data/news.md
- 자료 묶음 폴더 {pack} 의 파일: {files}
판정관의 추론 파일(data/neon_judge.json)은 읽지 않습니다.

할 일: 체크리스트대로 감사하고 아래 JSON 하나를 내세요.
{{"asof":"{asof}","mode":"daily","passed":true|false,
 "checks":[{{"name":"수치 충돌","ok":true,"note":"..."}}, ... 체크리스트 각 항목],
 "fail_reasons":[{{"item":"...","where":"칸 이름","sentence":"문제 문장(짧게)","fix":"글쓴이가 고칠 방향"}}],
 "summary_table":[{{"stage":"1. 수집·계산","model":"Python","result":"...","note":""}},{{"stage":"2. 뉴스·반론 검색","model":"Claude Code(진행 세션)","result":"...","note":""}},{{"stage":"3. 판정","model":"Claude opus(새 세션)","result":"...","note":""}},{{"stage":"4. 집필","model":"<writer_model>","result":"...","note":""}},{{"stage":"5. 감사","model":"Claude opus(새 세션)","result":"통과|불합격","note":""}}]}}
checks.json의 passed가 false이면 passed는 반드시 false입니다. 본문을 직접 고치지 말고 지적만 합니다.
출력: 마지막 답에 JSON 객체 하나만 ```json 코드펜스로 내세요. 파일을 쓰려고 하지 마세요.
""",
"weekly_judge": """당신은 Curve Report 주간 판정관(cr-judge, 주간 모드)입니다. 진행자와 분리된 새 세션입니다.
기준일(asof): {asof} (직전 금요일 미국장 종가)

먼저 Read로 읽으세요.
- {root}/docs/01_constitution.md (최상위 규칙)
- {root}/.agents/agents/2_judge.md (당신의 지침 · '주간 모드'와 '사각지대 장부' 칸을 적용, 분기 전용 칸은 읽지 않음)
- {root}/docs/02_schema.md 의 '4. neon_judge.json'과 '4-B. ledger.json' 절
- {root}/data/weekly/news_{asof}.md (이번 주 딥리서치·반론 사냥·사각지대 조사 원문 정리)
- 자료 묶음 폴더 {pack} 의 파일: {files}
  (JSON은 큰 파일입니다. Grep으로 필요한 칸을 찾고 Read의 offset/limit으로 나눠 읽으세요.)
분기 전망 파일(data/quarterly/)은 읽지 않습니다.

할 일: 2_judge.md 주간 모드대로 판정해 아래 JSON 하나를 만드세요.
- asof, mode:"weekly"
- macro_evidence (5가지 교차 추론 + supporting_ids 3~5 + dissenting_ids 1~2)
- thesis_updates[] (활성 시나리오마다 주간 최종 스트레스 테스트 결과 · 필요 시 add/철회 · 방향 배타 자체 점검)
- ledger_stress_test[] (Tier A/B/C · counter_evidence · rebuttal · break_trigger · alert)
- stock_role_judgments[] (5분류 · THERMOMETER/WATCH_ONLY엔 upgrade_trigger 필수)
- weekly_predictions[] 2~3개: 각 id("wp_{asof_compact}_01" 형식), claim, target_symbol, check{{type,op,target}}, deadline(7~45일 뒤 거래일), prob(50~95), status:"진행 중", actual_value:null, graded_at:null, 그리고 하위 호환 ticker·expires·result:"진행 중"·basis. **check 칸 필수.** 만기일 종가 한 번으로 판정할 수 있게 쓰고 '2거래일 연속' 같은 조건은 쓰지 않습니다. 동일 종목·동일 만기 중복 금지. 기준 숫자는 자료에 있는 숫자만 쓰고 출처를 basis에 적습니다. facts.retired_levels 숫자는 쓰지 않습니다.
- blindspot_classification[]: facts의 blindspot_weekly.rows 모든 행에 대해 {{ticker, classification, cause, why_up, cite, first_seen, repeatable}}. classification은 '잡았다'·'후보였지만 뺐다'·'후보에도 없었다' 셋 중 하나만(설명은 cause에).
- strong_opinions[] (있다면 · 각자 invalidation 필수), proposals[] (개선 아이디어만)
- flow_material[] (2_judge.md 주간 모드 '단기 수급 재료 분류'): facts_weekly_slim.json의 flow_log_week 행마다 {{id, ticker, market_date, material:"있음"|"없음", persistence:"지속형"|"일시적"|null, burden:true|false, source_url(1차 출처 · 없으면 null), note(한 줄)}}. 검색은 이 칸에 10~20번 안에서 씁니다. 주간판 본문 재료가 아닙니다(관찰 기간 기록용). 행이 없으면 [].
- leg_news_flags[] (2_judge.md 주간 모드 '동인 지도': 이번 주 1차 출처로 다시 확인된 다리 소식만 weekly_confirmed:true · 없으면 []). 주간 예측 중 하나 이상은 다리(drivers_week)에서 냅니다.
""" + COMMON_TAIL,
"weekly_audit": """당신은 Curve Report 독립 감사관(cr-auditor, 주간 모드)입니다. 판정관·글쓴이와 다른 새 세션입니다.
기준일(asof): {asof}

먼저 Read로 읽으세요.
- {root}/docs/01_constitution.md, {root}/docs/03_workflow.md
- {root}/.agents/agents/4_auditor.md (검수 체크리스트 1~17 + '주간 모드 추가 검수 기준' + '사각지대 표 핑계 남용 감사' · 분기 전용 칸은 읽지 않음)
- 감사 대상 주간 본문: {root}/data/weekly/{asof}.json
- {root}/data/weekly/news_{asof}.md
- 자료 묶음 폴더 {pack} 의 파일: {files} (주간 Python 검사 출력 포함 · data/checks.json은 데일리 파일이라 읽지 않음)
판정관의 추론 파일(data/weekly/judge_{asof}.json, data/neon_judge.json)은 읽지 않습니다.

할 일: 체크리스트대로 감사하고 아래 JSON 하나를 내세요.
{{"asof":"{asof}","mode":"weekly","passed":true|false,
 "checks":[{{"name":"수치 충돌","ok":true,"note":"..."}}, ... 체크리스트 각 항목 + 주간 추가 기준 각 항목],
 "fail_reasons":[{{"item":"...","where":"story_blocks[i] 또는 칸 이름","sentence":"문제 문장(짧게)","fix":"글쓴이가 고칠 방향"}}],
 "summary_table":[{{"stage":"1. 수집·계산","model":"Python","result":"...","note":""}},{{"stage":"2. 뉴스·반론 검색","model":"Claude Code(진행 세션)","result":"...","note":""}},{{"stage":"3. 판정","model":"Claude opus(새 세션)","result":"...","note":""}},{{"stage":"4. 집필","model":"<writer_model>","result":"...","note":""}},{{"stage":"5. 감사","model":"Claude opus(새 세션)","result":"통과|불합격","note":""}}]}}
주간 Python 검사 출력에 불합격(차단)이 있으면 passed는 반드시 false입니다(경고는 감사관이 내용으로 판단). 본문을 직접 고치지 말고 지적만 합니다.
출력: 마지막 답에 JSON 객체 하나만 ```json 코드펜스로 내세요. 파일을 쓰려고 하지 마세요.
""",
"weekly_qreview": """당신은 Curve Report 주간 분기 재채점관입니다. 판정관·글쓴이·감사관과 다른 새 세션이며, 이번 주 독립 정리(주간판 발행 준비·감사)가 끝난 뒤에만 돕니다.
기준일(asof): {asof}

먼저 Read로 읽으세요.
- {root}/docs/01_constitution.md (제0조 3 · 제4조 5: 분기 전망은 채점받는 가설, 가격 킬은 되돌릴 수 없음)
- {root}/.agents/workflows/weekly_report.md 5단계 2 (재채점 규칙)
- {root}/data/quarterly/active_playbook.json (현재 갈래·확률·events·rationalization_alert)
- active_playbook.json의 quarter에 해당하는 {root}/data/quarterly/<quarter>.json (갈래 정의·EVENT·큰 예측)
- 이번 주 독립 결과: {root}/data/weekly/{asof}.json, {root}/data/weekly/news_{asof}.md
- 자료 묶음 폴더 {pack} 의 파일: {files}

규칙(어기면 장부 단계가 막습니다):
- 네 갈래 확률을 모두 적고 합은 정확히 100. 지난 확률 대비 한 주 변동은 갈래마다 ±10%p 이내(이번 주 events에 킬·승격이 있으면 예외).
- check_by가 지난 EVENT(큰 예측 포함)는 하나도 빠짐없이 status를 '적중'·'빗나감'·'미확인' 중 하나로, 1차 출처 URL(http/https)과 함께 채점. 1차 출처가 없으면 '미확인'.
- rationalization_alert.triggered가 true이면 ACTIVE 갈래 확률을 내리거나, 만기 4주 이내에 종가로 채점 가능한 주장(made_at={asof}, ticker, level, direction above/below, expires)을 rationalization_claims에 올립니다.
- 확률 근거는 이번 주 사실(가격·1차 출처)로만 씁니다. 가격 킬로 내려간 갈래를 되살리지 않습니다.
- 확률을 하나라도 옮기면 moved_by_leg를 반드시 씁니다(동인 지도 data/quarterly/<quarter>_drivers.json의 다리 id: CREDIT·CONTRACTS·RATES·ABNB 중, 그리고 그 다리의 이번 주 사실 한 줄). 옮기지 않았으면 빈 객체.

출력 JSON: {{"asof":"{asof}","probabilities":{{"<갈래id>":정수,...}},"moved_by_leg":{{"leg":"CREDIT","why":"한 줄"}},"event_grades":[{{"id":"...","status":"적중|빗나감|미확인","source_url":"https://...","actual":"...","note":"..."}}],"rationalization_claims":[],"rationale":"한두 문장"}}
""" + COMMON_TAIL,
}


def check_qreview(doc, asof):
    import quarterly_engine as qe
    ap = load(os.path.join(ROOT, "data", "quarterly", "active_playbook.json"), {})
    q = load(os.path.join(ROOT, "data", "quarterly", f"{ap.get('quarter')}.json"), {})
    ledger = load(os.path.join(ROOT, "data", "ledger.json"), {})
    ok, errs, _ = qe.apply_weekly_quarterly_update(q, ap, doc, asof, ledger_claims=ledger.get("claims"), dry_run=True)
    return ok, errs


def run_session(a):
    pack, files = build_pack(a.role, a.asof)
    files_txt = ", ".join(f"{n}({d})" for n, d in files)
    prompt = PROMPTS[a.role].format(asof=a.asof, asof_compact=a.asof.replace("-", ""), root=ROOT.replace("\\", "/"),
                                    pack=pack.replace("\\", "/"), files=files_txt)
    if a.extra:
        prompt += "\n\n추가 지시(진행자): " + a.extra
    claude = row.find_claude_cli()
    env = row.build_clean_env()
    cmd = [claude, "-p", "--model", a.model, "--max-turns", str(a.max_turns), "--output-format", "json",
           "--tools", "Read,Grep,Glob", "--add-dir", pack, "--no-session-persistence"]
    t0 = time.time()
    print(f"SESSION START role={a.role} model={a.model} pack={os.path.relpath(pack, ROOT)}", flush=True)
    proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, timeout=a.timeout, cwd=ROOT)
    elapsed = round(time.time() - t0, 1)
    body, usage = ut.extract_claude_json_envelope(proc.stdout or "")
    raw_path = os.path.join(WORK, f"raw_{a.role}_{a.asof}_{int(t0)}.txt")
    with open(raw_path, "w", encoding="utf-8") as f:
        f.write((proc.stdout or "") + "\n--- STDERR ---\n" + (proc.stderr or ""))
    if proc.returncode != 0:
        print(f"SESSION FAIL rc={proc.returncode} elapsed={elapsed}s raw={os.path.relpath(raw_path, ROOT)}\n{(proc.stderr or '')[:800]}")
        sys.exit(1)
    try:
        doc = row.extract_json_object(body)
    except Exception as e:
        print(f"SESSION JSON FAIL: {e} raw={os.path.relpath(raw_path, ROOT)}\n--- body head ---\n{(body or '')[:1500]}")
        sys.exit(1)
    if a.role == "weekly_qreview":
        ok, errs = check_qreview(doc, a.asof)
        if not ok:
            dump(os.path.join(WORK, f"qreview_rejected_{a.asof}.json"), doc)
            print("SESSION QREVIEW CHECK FAIL: " + " · ".join(errs))
            sys.exit(2)
    dump(os.path.join(ROOT, a.out) if not os.path.isabs(a.out) else a.out, doc)
    try:
        if a.role.startswith("weekly"):
            u_path = os.path.join(ROOT, "data", "weekly", f"usage_log_{a.asof}.json")
            u_doc = ut.load_usage_log(u_path, mode="weekly", asof=a.asof)
        else:
            u_path = os.path.join(ROOT, "data", "usage_log.json")
            u_doc = ut.load_usage_log(u_path, mode="daily", asof=a.asof)
        ut.record_stage_usage(u_doc, stage=a.role, model=a.model, usage=usage, recorded=isinstance(usage, dict))
        ut.save_usage_log(u_path, u_doc)
    except Exception as e:
        print(f"(사용량 기록 생략: {e})")
    extra = f" passed={doc.get('passed')}" if "passed" in doc else ""
    print(f"SESSION OK role={a.role} elapsed={elapsed}s{extra} keys={list(doc.keys())} saved={a.out}")


def run_revise(a):
    """감사 불합격 → 글쓴이 되돌리기: 집필 자료 사본에 감사 지적·직전 초안만 덧붙인다(내용은 안 건드림)."""
    if a.mode == "weekly":
        ctx_p = os.path.join(ROOT, "data", "weekly", f"writer_context_{a.asof}.json")
        draft_p = os.path.join(ROOT, "data", "weekly", f"{a.asof}.json")
        audit_p = os.path.join(ROOT, "data", "weekly", f"audit_{a.asof}.json")
    else:
        ctx_p = os.path.join(ROOT, "data", "writer_context.json")
        draft_p = os.path.join(ROOT, "data", "narr.json")
        audit_p = os.path.join(ROOT, "data", "audit.json")
    ctx, draft, audit = load(ctx_p, {}), load(draft_p, {}), load(audit_p, {})
    checks = load(os.path.join(ROOT, "data", "checks.json"), {}) if a.mode == "daily" else None
    for k in ("usage_summary", "macro_atlas", "writer_generated_at", "run_by", "writer_model", "audit"):
        draft.pop(k, None)
    ctx["REVISION_REQUEST"] = {
        "round": a.round,
        "instruction": (
            "독립 감사(또는 Python 검사)에서 불합격한 직전 초안(PREVIOUS_DRAFT)을 고친 완성본 JSON 하나를 다시 내세요. "
            "지적을 모두 반영하고, 지적되지 않은 부분은 될 수 있으면 그대로 두세요. "
            "숫자는 이 WRITER_CONTEXT에 실제로 있는 값만 씁니다(symbol_stats_and_fundamentals·recent_10d_ohlcv의 값도 Python 값이라 인용 가능, 잣대를 함께). "
            "어디에도 없는 숫자는 빼거나 말로 바꾸세요. 한 문장 숫자 2개 이하."
        ),
        "AUDIT_FAIL_REASONS": audit.get("fail_reasons"),
        "PYTHON_CHECK_FAILURES": (checks or {}).get("failures") if checks else None,
        "PREVIOUS_DRAFT": draft,
    }
    out = os.path.join(WORK, f"writer_context_{a.mode}_{a.asof}_rev{a.round}.json")
    dump(out, ctx, indent=None)
    print(f"REVISE CONTEXT OK: {os.path.relpath(out, ROOT)}  →  python scripts/run_opus_writer.py --mode {a.mode}"
          + (f" --asof {a.asof}" if a.mode == "weekly" else "") + f" --context {os.path.relpath(out, ROOT)}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("session")
    s.add_argument("role", choices=sorted(PROMPTS))
    s.add_argument("asof")
    s.add_argument("out")
    s.add_argument("--model", default="opus")
    s.add_argument("--max-turns", type=int, default=80)
    s.add_argument("--timeout", type=int, default=3000)
    s.add_argument("--extra", default="")
    r = sub.add_parser("revise")
    r.add_argument("mode", choices=["daily", "weekly"])
    r.add_argument("asof")
    r.add_argument("round", type=int)
    a = ap.parse_args()
    os.makedirs(WORK, exist_ok=True)
    if a.cmd == "session":
        run_session(a)
    else:
        run_revise(a)


if __name__ == "__main__":
    main()
