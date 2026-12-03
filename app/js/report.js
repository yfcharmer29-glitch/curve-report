/* =========================================================
 * report.js — [오늘의 리포트] · [주간 리포트]
 * 조각난 카드가 아닌 "하나의 연속된 기관 전략 리포트 용지(820px)" +
 * 본문 사이 삽입 도표(Figure) + 위첨자 각주([1], [2]) 구조
 * ========================================================= */
(function () {
  'use strict';
  const S = window.CR_SAMPLE, E = window.CR_ENGINE, U = window.CR_UI;
  const { esc } = U;

  // {{line:...}} 치환 + [1] 형태 각주를 클릭 가능한 위첨자로 변환
  function richText(text, lines) {
    const filled = E.fillPlaceholders(text || '', lines);
    return esc(filled).replace(/\[(\d+)\]/g, '<sup class="fn-ref"><a href="#fn-$1" data-fn="$1">[$1]</a></sup>');
  }
  const paras = (arr, lines, cls = '') => arr.map(t => `<p${cls ? ` class="${cls}"` : ''}>${richText(t, lines)}</p>`).join('');

  function opinionBox(op, lines, ticker) {
    const isRed = op.type === '레드팀 경고';
    const label = isRed ? '[강한 의견 / 레드팀 경고]' : '[강한 의견]';
    const tk = ticker || op.ticker;
    return `
      <div class="opinion ${isRed ? 'red' : 'strong'}">
        <div class="opinion-head">
          <span class="opinion-label">${label}</span>
          ${tk ? `<span class="tag">${esc(tk)}</span>` : ''}
        </div>
        <p>${richText(op.text, lines)}</p>
        <p class="invalid">반증 기준 — ${esc(E.invalidationText(op.invalidation, lines, tk))}</p>
      </div>`;
  }

  function lineRow(l, comment, lines) {
    const j = E.judgeLine(l);
    let lvText = '';
    if (l.type === 'hline') lvText = E.fmtPrice(l.ticker, l.price);
    else if (l.type === 'trend' || l.type === 'ray') lvText = `오늘 선 가격 ${E.fmtPrice(l.ticker, E.todayLevel(l))}`;
    else if (l.type === 'zone') lvText = `${E.fmtPrice(l.ticker, Math.min(l.top, l.bottom))} ~ ${E.fmtPrice(l.ticker, Math.max(l.top, l.bottom))}`;
    else lvText = U.TYPE_LABEL[l.type] || l.type;
    return `
      <div class="lrow">
        <div class="lrow-head">
          <b class="tk-link" data-chart="${esc(l.ticker)}">${esc(l.ticker)}</b>
          ${U.roleTag(l.role)}<span class="type">${U.TYPE_LABEL[l.type] || l.type}</span>
          <span class="lv tnum">${lvText}</span>
          ${U.toneChip(j.status, j.tone)}
        </div>
        <div class="lrow-note">“${esc(l.note || '(각주 없음)')}”</div>
        <div class="lrow-comment">${richText(comment, lines)}</div>
      </div>`;
  }

  function holdingRow(r, lines) {
    if (r.noData) return `<div class="hrow"><b>${esc(r.ticker)}</b> <span class="chip">시세 데이터 없음</span></div>`;
    const pt = S.NARR.ch4_reply.portfolio_talk[r.ticker];
    const isRed = r.warns.some(w => w.type === 'gap' || w.type === 'material');
    const detailHtml = pt ? `
      <dl class="pf-dl">
        <div><dt>움직임 성격</dt><dd>${richText(pt.nature, lines)}</dd></div>
        <div><dt>근거 유지</dt><dd>${richText(pt.thesis_ok, lines)}</dd></div>
        <div><dt>직언</dt><dd>${richText(pt.advice, lines)}</dd></div>
      </dl>` : `<p>${r.protectOn ? '수익이 10%를 넘어 수익 보호선 점검 대상이에요. 본전과 10·20일선 위치를 확인해 보세요.' : '아직 수익 보호선 점검 구간은 아니에요. 200일선 유지 여부만 차분히 확인해요.'}</p>`;

    return `
      <div class="hrow ${isRed ? 'hrow-warn' : ''}">
        <div class="hrow-head">
          <b class="tk-link" data-chart="${esc(r.ticker)}">${esc(r.ticker)}</b>
          <span class="muted small">${esc(S.UNIVERSE[r.ticker]?.name || '')}</span>
          <span class="tnum ${r.pnl >= 0 ? 'up' : 'down'}"><b>${E.fmtPct(r.pnl)}</b></span>
          ${r.protectOn ? '<span class="chip">수익 보호선 점검</span>' : ''}
        </div>
        ${r.checks.length ? `<div class="checks">${r.checks.map(c => U.toneChip(c.text, c.ok ? 'up' : 'down')).join('')}</div>` : ''}
        ${r.warns.length ? `<div class="checks">${r.warns.map(w => U.toneChip(w.text, 'warn')).join('')}</div>` : ''}
        ${detailHtml}
      </div>`;
  }

  // ================= 오늘의 리포트 (연속 에디토리얼 용지) =================
  function renderDaily(root, state) {
    const F = S.FACTS_STATIC, N = S.NARR, NE = S.NEON, lines = state.lines;
    const funnel = E.runFunnel(lines);
    const mac = E.macro();
    const inflection = state.demoCalm ? false : F.macro.inflection.triggered;
    const signals = state.demoCalm ? F.signals.map(s => ({ ...s, light: 'green' })) : F.signals;

    // 도입 · Executive Thesis
    const dataTag = S.IS_REAL_MIGRATED ? '기존 백업 실데이터 이관' : '샘플 데이터';
    const thesisHtml = `
      <header class="paper-head">
        <div class="paper-kicker tnum">CURVE REPORT · ${F.date} · 미국장 ${F.market_date} 마감 기준 · ${dataTag}</div>
        <h1 class="paper-title">${esc(N.thesis.headline)}</h1>
        <div class="paper-lead">${paras(N.thesis.summary, lines)}</div>
        <div class="delta-box">
          <div class="delta-title">${esc(N.thesis.changed_from_yesterday.label)}</div>
          <ul>${N.thesis.changed_from_yesterday.items.map(it => `<li>${richText(it, lines)}</li>`).join('')}</ul>
        </div>
      </header>
      <details class="macro-box ${inflection ? 'is-inflection' : ''}" ${inflection ? 'open' : ''}>
        <summary><i class="sdot ${inflection ? 'sdot-warn' : 'sdot-up'}"></i>${inflection ? '변곡점 감지 — 거시 지표 상세 자동 펼침' : '평시 모드 — 거시 지표 상세 (눌러서 펼치기)'}</summary>
        ${inflection ? `<div class="checks">${F.macro.inflection.reasons.map(r => U.toneChip(r, 'warn')).join('')}</div>${paras(N.macro_box, lines)}` : '<p class="muted small">오늘은 큰 거시 변곡점이 없어요. 위 핵심 요약과 상단 신호등만 확인하면 충분해요.</p>'}
        ${U.macroCards(mac.cards)}
      </details>`;

    // 01. 판의 원인
    const ch1Html = `
      <section class="chapter">
        <div class="ch-kicker">01</div>
        <h2>${esc(N.ch1_cause.title)}</h2>
        ${paras(N.ch1_cause.paragraphs, lines)}
        <figure class="fig">
          ${U.moneyFlow(signals, state.demoCalm)}
          <figcaption>Figure 1. 오늘의 4단계 매크로 인과 사슬 — 돈값에서 주문으로 내려오는 경로와 병목 점검</figcaption>
        </figure>
        <div class="counter-box">
          <div class="counter-title">반대로 볼 수도 있어요</div>
          <p>${richText(N.ch1_cause.counter, lines)}</p>
        </div>
      </section>`;

    // 02. 돈의 이동
    const sectorTables = funnel.sectors.map(sec => `
      <div class="fig-sub">
        <div class="fig-sub-head"><b>${esc(sec.sector)}</b><span class="muted small tnum">${sec.peers.filter(p => p.pass).length} / ${sec.peers.length} 통과</span></div>
        ${U.peerTable(sec)}
      </div>`).join('');
    const rankHtml = `<div class="rankline"><span>2단계 정렬 (이익 가속 × 상대강도)</span>${funnel.ranked.map(p => `<span class="rankchip tnum" data-chart="${p.ticker}"><b>${p.rank}</b>${p.ticker}</span>`).join('')}</div>`;
    const ch2Html = `
      <section class="chapter">
        <div class="ch-kicker">02</div>
        <h2>${esc(N.ch2_sector.title)}</h2>
        <p class="bridge">${richText(N.ch2_sector.bridge, lines)}</p>
        ${paras(N.ch2_sector.paragraphs, lines)}
        <figure class="fig">
          ${rankHtml}
          ${sectorTables}
          <figcaption>Figure 2. 1단계 기계 컷(유동성 · 버는 증거 5개 중 3개 이상 · 추세 트랙 A/B/C) 통과 및 탈락 비교</figcaption>
        </figure>
      </section>`;

    // 03. 주목 종목 심층 해부
    const stockItemsHtml = N.ch3_stocks.items.map((item, idx) => {
      const st = E.stockStats(item.ticker);
      const r = funnel.ranked.find(p => p.ticker === item.ticker);
      const myLines = lines.filter(l => l.ticker === item.ticker);
      return `
      <div class="stock-essay">
        <div class="stock-essay-head">
          <div>
            <b class="stock-tk">${item.ticker}</b>
            <span class="muted">${esc(S.UNIVERSE[item.ticker].name)}</span>
          </div>
          <div class="focus-meta tnum">
            <span class="price">${E.fmtPrice(item.ticker, st.close)}</span>
            <span class="${st.chg1d >= 0 ? 'up' : 'down'}">${E.fmtPct(st.chg1d, 2)}</span>
            ${r ? `<span class="chip">정렬 ${r.rank}위</span>` : '<span class="chip">탈락</span>'}
            <button class="btn sm" data-chart="${item.ticker}">차트 열기</button>
          </div>
        </div>
        <div class="essay-block">
          <div class="essay-label">무슨 회사이며 지금 왜 숫자가 붙나</div>
          <p>${richText(item.business_story, lines)}</p>
        </div>
        <div class="essay-block">
          <div class="essay-label">섹터 공통 흐름 vs 이 종목만의 고유 이유</div>
          <p>${richText(item.sector_vs_unique, lines)}</p>
        </div>
        ${opinionBox(item.opinion, lines, item.ticker)}
        <div class="watch-next">
          <span class="watch-next-label">핵심 변수 · 다음 일정</span>
          <span>${richText(item.watch_next, lines)}</span>
        </div>
        <figure class="fig fig-stock">
          <div class="viz">${U.posBar(item.ticker)}${U.miniChartsPlaceholder(item.ticker)}</div>
          <figcaption>Figure 3-${idx + 1}. ${item.ticker} 52주·200일선 위치 및 최근 4개 분기 매출 · 영업이익률 · FCF 추이${myLines.length ? ` (사용자 선 ${myLines.length}개 연결됨)` : ''}</figcaption>
        </figure>
      </div>`;
    }).join('');
    const ch3Html = `
      <section class="chapter">
        <div class="ch-kicker">03</div>
        <h2>${esc(N.ch3_stocks.title)}</h2>
        <p class="bridge">${richText(N.ch3_stocks.bridge, lines)}</p>
        ${stockItemsHtml}
      </section>`;

    // 04. 시장의 답장 (내 차트 선 + 내 포트폴리오)
    const order = { down: 0, up: 1, neutral: 2, muted: 3 };
    const sortedLines = [...lines].sort((a, b) => {
      const ja = E.judgeLine(a), jb = E.judgeLine(b);
      const ea = /오늘|스윕/.test(ja.status) ? 0 : 1, eb = /오늘|스윕/.test(jb.status) ? 0 : 1;
      return ea - eb || (order[ja.tone] - order[jb.tone]);
    });
    const lineHtml = sortedLines.length
      ? sortedLines.map(l => lineRow(l, N.ch4_reply.line_feedback[l.id] || '새로 그은 선이에요. 다음 리포트부터 집필가가 이 각주를 최우선 신호로 반영해 해설을 붙여요.', lines)).join('')
      : '<p class="muted">아직 그은 선이 없어요. [차트 작업대]에서 선을 그어 보세요.</p>';
    const holdings = state.portfolio.holdings.map(h => E.checkHolding(h, lines));
    const pfHtml = holdings.map(h => holdingRow(h, lines)).join('') || '<p class="muted">포트폴리오가 비어 있어요.</p>';
    const ch4Html = `
      <section class="chapter">
        <div class="ch-kicker">04</div>
        <h2>${esc(N.ch4_reply.title)}</h2>
        <p class="bridge">${richText(N.ch4_reply.bridge, lines)}</p>
        <h3>내가 그은 차트 선 대조 <small>사용자 선 = 최우선 시장 신호</small></h3>
        <p>${richText(N.ch4_reply.line_summary, lines)}</p>
        <div class="line-list">${lineHtml}</div>
        <h3>보유 포트폴리오 직언 <small>성격 · 근거 유지 · 수익 보호선</small></h3>
        <div class="pf-list">${pfHtml}</div>
      </section>`;

    // 05. 오늘의 최종 정리
    const ch5Html = `
      <section class="chapter closing">
        <div class="ch-kicker">05</div>
        <h2>${esc(N.ch5_closing.title)}</h2>
        <div class="closing-box">
          <div class="closing-item">
            <div class="closing-label">확정 · 수정된 시나리오</div>
            <p class="closing-main">${richText(N.ch5_closing.scenario_1line, lines)}</p>
          </div>
          <div class="closing-item">
            <div class="closing-label">당장 확인할 차트 가격선과 일정</div>
            <ul class="closing-list">${N.ch5_closing.watch_points.map(w => `<li>${richText(w, lines)}</li>`).join('')}</ul>
          </div>
          <div class="closing-item">
            <div class="closing-label">예측 및 채점 현황</div>
            <p class="muted">${richText(N.ch5_closing.prediction_note, lines)}</p>
          </div>
        </div>
      </section>`;

    // 하단 접힘 자료 & 출처 각주
    const pr = E.predictions();
    const rateText = pr.rate === null ? '-' : `${pr.rate.toFixed(0)}%`;
    const A = S.AUDIT;
    const appendixHtml = `
      <section class="chapter appendix">
        <div class="ch-kicker">APPENDIX</div>
        <h2>출처 각주 및 참고 자료</h2>
        <details class="fold" id="foldCitations" open>
          <summary>본문 출처 각주 (${N.citations.length}건 · 출처 2단계 원칙)</summary>
          <ol class="citations">
            ${N.citations.map(c => `<li id="fn-${c.id}"><span class="chip">Tier ${c.tier}</span> <b>${esc(c.source)}</b> — ${esc(c.title)} <span class="muted small tnum">(${c.date})</span></li>`).join('')}
          </ol>
        </details>
        <details class="fold"><summary>가설 장부 (H1 ~ H4)</summary>
          <div class="table-wrap"><table class="simple"><thead><tr><th>가설</th><th>상태</th><th>근거</th></tr></thead><tbody>
          ${NE.hypotheses.map(h => `<tr><td><b>${h.id}</b> ${esc(h.title)}</td><td><span class="chip">${h.state}</span>${h.alert ? ' <span class="alert">[경보]</span>' : ''}</td><td class="muted">${esc(h.basis)}</td></tr>`).join('')}
          </tbody></table></div>
        </details>
        <details class="fold"><summary>새 얼굴 발굴</summary>
          ${NE.new_faces.map(n => `<div class="face"><b>${n.ticker}</b> <span class="muted">${esc(n.name)}</span><p>${esc(n.text)}</p></div>`).join('')}
        </details>
        <details class="fold"><summary>닮은 과거 국면 (20거래일 이상 기준)</summary>
          ${NE.similar_regimes.map(r => `<div class="face"><b>${esc(r.period)}</b> <span class="chip tnum">${r.days}거래일</span> <span class="chip tnum">유사도 ${r.similarity}%</span><p>${esc(r.text)}</p></div>`).join('')}
        </details>
        <details class="fold"><summary>예측 채점표 — 적중률 ${rateText} ${pr.smallSample ? '(표본 부족 · 참고용)' : ''}</summary>
          <p class="muted small">채점 완료 ${pr.graded}건 중 ${pr.hit}건 적중이에요.${pr.smallSample ? ' 20건이 쌓이기 전까지는 참고용으로만 봐요.' : ''}</p>
          <div class="table-wrap"><table class="simple"><thead><tr><th>종목</th><th>예측</th><th>확률</th><th>만기</th><th>결과</th></tr></thead><tbody>
          ${pr.list.map(p => `<tr><td><b>${esc(p.ticker)}</b></td><td>${esc(p.claim)}${p.auto_grade ? ' <small class="muted">(자동 채점)</small>' : ''}${p.memo ? `<br><small class="muted">${esc(p.memo)}</small>` : ''}</td><td class="tnum">${p.prob}%</td><td class="tnum">${p.expires}</td><td><span class="res ${p.result === '적중' ? 'up' : /오답/.test(p.result) ? 'down' : ''}">${p.result}</span>${p.live ? `<br><small class="muted">${p.live}</small>` : ''}</td></tr>`).join('')}
          </tbody></table></div>
        </details>
        <details class="fold"><summary>4단계 AI 분업 및 독립 감사 요약표 — ${A.passed ? '통과' : '불합격'}</summary>
          <div class="checks">${A.checks.map(c => U.toneChip(c.name, c.ok ? 'up' : 'down')).join('')}</div>
          <div class="table-wrap"><table class="simple"><thead><tr><th>단계</th><th>담당</th><th>결과</th><th>특이사항</th></tr></thead><tbody>
          ${A.summary_table.map(r => `<tr><td><b>${esc(r.stage)}</b></td><td>${esc(r.model)}</td><td>${esc(r.result)}</td><td class="muted">${esc(r.note)}</td></tr>`).join('')}
          </tbody></table></div>
        </details>
      </section>`;

    root.innerHTML = `
      <div class="report-shell">
        <div class="sticky-signal">${U.signalBar(signals, N.headline_reminder)}</div>
        <article class="paper">
          ${thesisHtml}
          ${ch1Html}
          ${ch2Html}
          ${ch3Html}
          ${ch4Html}
          ${ch5Html}
          ${appendixHtml}
        </article>
        <p class="disclaimer">이 리포트는 매매 권유가 아니에요. 모든 판단과 책임은 본인에게 있어요.</p>
      </div>`;

    // 위첨자 각주 [1] 클릭 시 하단 각주 접힘 열고 부드럽게 이동
    root.querySelectorAll('[data-fn]').forEach(a => a.addEventListener('click', (e) => {
      e.preventDefault();
      const fold = document.getElementById('foldCitations');
      if (fold) fold.open = true;
      const target = document.getElementById('fn-' + a.dataset.fn);
      if (target) target.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }));

    U.mountMiniCharts(root);
  }

  // ================= 주간 리포트 =================
  function renderWeekly(root, state) {
    const W = S.WEEKLY, NE = S.NEON, lines = state.lines;
    const pr = E.predictions();
    const watch = lines.map(l => ({ l, j: E.judgeLine(l) }))
      .filter(x => x.j.distance_pct !== undefined)
      .sort((a, b) => Math.abs(a.j.distance_pct) - Math.abs(b.j.distance_pct)).slice(0, 5);
    const LT = { green: '양호', yellow: '주의', red: '경고' };
    const dotOf = (c) => c === 'green' ? 'sdot-up' : c === 'yellow' ? 'sdot-warn' : 'sdot-down';
    root.innerHTML = `
      <div class="report-shell">
        <article class="paper">
          <header class="paper-head">
            <div class="paper-kicker tnum">WEEKLY REVIEW · ${esc(W.week)} · 샘플 데이터</div>
            <h1 class="paper-title">${esc(W.one_line)}</h1>
          </header>
          <section class="chapter">
            <div class="ch-kicker">01</div>
            <h2>4단계 사슬, 이번 주 변화</h2>
            <div class="chain">${W.chain_change.map(c => `<div class="chain-item"><b>${c.label}</b><div class="chain-st"><i class="sdot ${dotOf(c.from)}"></i><small>${LT[c.from]}</small> → <i class="sdot ${dotOf(c.to)}"></i><small>${LT[c.to]}</small></div><p>${esc(c.text)}</p></div>`).join('')}</div>
          </section>
          <section class="chapter">
            <div class="ch-kicker">02</div>
            <h2>섹터 순위 변화</h2>
            ${W.sector_rank.map(s => `<div class="srow"><span class="${s.move === '▲' ? 'up' : 'down'}">${s.move}</span> <b>${esc(s.sector)}</b> <span class="muted">${esc(s.text)}</span></div>`).join('')}
          </section>
          <section class="chapter">
            <div class="ch-kicker">03</div>
            <h2>가설 장부 주간 정리</h2>
            <div class="table-wrap"><table class="simple"><tbody>${NE.hypotheses.map(h => `<tr><td><b>${h.id}</b> ${esc(h.title)}</td><td><span class="chip">${h.state}</span>${h.alert ? ' <span class="alert">[경보]</span>' : ''}</td></tr>`).join('')}</tbody></table></div>
          </section>
          <section class="chapter">
            <div class="ch-kicker">04</div>
            <h2>이번 주 복기</h2>
            ${W.review.map(t => `<p>${esc(t)}</p>`).join('')}
            <p class="muted small tnum">누적 적중률 ${pr.rate === null ? '-' : pr.rate.toFixed(0) + '%'} ${pr.smallSample ? '(표본 부족 · 참고용)' : ''}</p>
          </section>
          <section class="chapter">
            <div class="ch-kicker">05</div>
            <h2>다음 주 감시선 <small>현재가와 가장 가까운 내 선</small></h2>
            ${watch.length ? watch.map(x => `<div class="srow"><b class="tk-link" data-chart="${x.l.ticker}">${x.l.ticker}</b> ${U.roleTag(x.l.role)} <span class="muted">${esc(x.l.note)}</span> ${U.toneChip(x.j.status, x.j.tone)} <small class="muted tnum">거리 ${E.fmtPct(x.j.distance_pct)}</small></div>`).join('') : '<p class="muted">감시할 선이 없어요.</p>'}
          </section>
        </article>
        <p class="disclaimer">이 리포트는 매매 권유가 아니에요. 모든 판단과 책임은 본인에게 있어요.</p>
      </div>`;
  }

  window.CR_REPORT = { renderDaily, renderWeekly };
})();
