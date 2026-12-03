/* =========================================================
 * report.js — v2.1 인라인 증거 소환형 탑다운 리포트 렌더러
 * story_blocks[] 배열의 7종 블록을 논리 흐름 그대로 본문에 소환해요:
 *   1. heading / paragraph   2. news_quote     3. chart_single
 *   4. chart_grid (2~3분할)  5. data_table     6. stock_metrics
 *   7. callout (counterview / redteam + 반증 차트 기준)
 * ========================================================= */
(function () {
  'use strict';
  const S = window.CR_SAMPLE, E = window.CR_ENGINE, U = window.CR_UI;
  const { esc } = U;

  function richText(text, lines) {
    const filled = E.fillPlaceholders(text || '', lines);
    return esc(filled).replace(/\[(\d+)\]/g, '<sup class="fn-ref"><a href="#fn-$1" data-fn="$1">[$1]</a></sup>');
  }
  const paras = (arr, lines) => (arr || []).map(t => `<p>${richText(t, lines)}</p>`).join('');

  // ---------- 7종 story_blocks 렌더러 ----------
  function renderBlock(blk, ctx) {
    const { lines, funnel } = ctx;
    switch (blk.type) {
      case 'regime_brief': {
        const futCells = (blk.futures || []).map(it => {
          const sym = it.symbol;
          const st = E.stockStats(sym);
          const myCnt = lines.filter(l => l.ticker === sym).length;
          const annsAttr = esc(JSON.stringify(it.annotations || []));
          return `
            <div class="cgrid-cell">
              <div class="ichart-head compact">
                <div class="ichart-id">
                  <b class="tk-link" data-chart="${esc(sym)}">${esc(sym)}</b>
                  <span class="muted small">${esc(it.title || S.UNIVERSE[sym]?.name || '')}</span>
                </div>
                <div class="ichart-meta tnum">
                  ${st ? `<span class="ichart-px">${E.fmtPrice(sym, st.close)}</span><span class="${st.chg1d >= 0 ? 'up' : 'down'}">${E.fmtPct(st.chg1d, 2)}</span>` : ''}
                  <button class="btn xs" data-chart="${esc(sym)}">작업대</button>
                </div>
              </div>
              <div class="ichart-mount" data-sym="${esc(sym)}" data-grid="1" data-anns="${annsAttr}"></div>
              <div class="cgrid-foot">
                <span class="muted small">${esc(it.note || '')}</span>
                ${myCnt ? `<span class="chip">내 선 ${myCnt}개 겹침</span>` : `<span class="muted small">작업대에서 선 긋기</span>`}
              </div>
            </div>`;
        }).join('');

        // 사용자가 NQ=F · ES=F에 그어둔 선의 실시간 판정 요약
        const futUserLines = lines.filter(l => l.ticker === 'NQ=F' || l.ticker === 'ES=F');
        const futLineStrip = futUserLines.length ? `
          <div class="rb-lines">
            <div class="rb-lines-title">내 선물 작도 선 실시간 판정 (최우선 기준)</div>
            ${futUserLines.map(l => {
              const j = E.judgeLine(l);
              const lv = l.type === 'hline' ? E.fmtPrice(l.ticker, l.price)
                : l.type === 'zone' ? `${E.fmtPrice(l.ticker, Math.min(l.top, l.bottom))}~${E.fmtPrice(l.ticker, Math.max(l.top, l.bottom))}`
                : (l.type === 'trend' || l.type === 'ray') ? `오늘 ${E.fmtPrice(l.ticker, E.todayLevel(l))}` : (U.TYPE_LABEL[l.type] || l.type);
              return `<div class="rb-litem">
                <b class="tk-link" data-chart="${esc(l.ticker)}">${esc(l.ticker)}</b>
                ${U.roleTag(l.role)}<span class="tnum small">${lv}</span>
                ${U.toneChip(j.status, j.tone)}
                ${l.note ? `<span class="muted small">— ${esc(l.note)}</span>` : ''}
              </div>`;
            }).join('')}
          </div>` : '';

        return `
          <section class="sb-regime">
            <div class="sb-heading">
              ${blk.kicker ? `<div class="ch-kicker">${esc(blk.kicker)}</div>` : ''}
              <h2>${esc(blk.title || '지금의 국면 판단')}</h2>
            </div>
            <div class="rb-tags">
              <span class="rb-badge"><small>가격 구간</small><b>${esc(blk.price_regime || '')}</b></span>
              <span class="rb-badge rb-tone"><small>신뢰도 · 톤</small><b>${esc(blk.tone_regime || '')}</b></span>
            </div>
            <figure class="fig sb-cgrid-fig">
              <div class="cgrid cgrid-2">${futCells}</div>
              ${blk.chart_caption ? `<figcaption>${richText(blk.chart_caption, lines)}</figcaption>` : ''}
            </figure>
            ${futLineStrip}
            ${(blk.paragraphs || []).map(p => `<p class="sb-p">${richText(p, lines)}</p>`).join('')}
            <div class="rb-grid">
              <div class="rb-col rb-caution">
                <div class="rb-col-title">지금 주의할 것</div>
                <ul>${(blk.caution || []).map(c => `<li>${richText(c, lines)}</li>`).join('')}</ul>
              </div>
              <div class="rb-col rb-wait">
                <div class="rb-col-title">지금 기다릴 것</div>
                <ul>${(blk.wait_for || []).map(w => `<li>${richText(w, lines)}</li>`).join('')}</ul>
              </div>
            </div>
            ${blk.bridge_next ? `<p class="sb-p bridge">${richText(blk.bridge_next, lines)}</p>` : ''}
          </section>`;
      }

      case 'heading':
        return `
          <div class="sb-heading">
            ${blk.kicker ? `<div class="ch-kicker">${esc(blk.kicker)}</div>` : ''}
            <h2>${esc(blk.text)}</h2>
          </div>`;

      case 'paragraph':
        return `<p class="sb-p ${blk.bridge ? 'bridge' : ''}">${richText(blk.text, lines)}</p>`;

      case 'news_quote': {
        const isWarn = blk.tier === '경보';
        return `
          <aside class="sb-quote ${isWarn ? 'is-warn' : ''}">
            <div class="sb-quote-meta">
              <span class="chip">${isWarn ? '<i class="sdot sdot-warn"></i>2차 보도 [경보]' : '<i class="sdot sdot-up"></i>Tier 1 확인'}</span>
              ${blk.category ? `<span class="muted small">${esc(blk.category)}</span>` : ''}
              <span class="sb-quote-src muted small tnum">${esc(blk.source || '')} · ${esc(blk.date || '')}</span>
            </div>
            <div class="sb-quote-head">${esc(blk.headline)}</div>
            ${blk.bullets?.length ? `<ul class="sb-quote-list">${blk.bullets.map(b => `<li>${richText(b, lines)}</li>`).join('')}</ul>` : ''}
          </aside>`;
      }

      case 'chart_single': {
        const sym = blk.symbol;
        const st = E.stockStats(sym);
        const myCnt = lines.filter(l => l.ticker === sym).length;
        const annsAttr = esc(JSON.stringify(blk.annotations || []));
        return `
          <figure class="fig sb-chart-fig">
            <div class="ichart-head">
              <div class="ichart-id">
                <b class="tk-link" data-chart="${esc(sym)}">${esc(sym)}</b>
                <span class="muted small">${esc(blk.title || S.UNIVERSE[sym]?.name || '')}</span>
              </div>
              <div class="ichart-meta tnum">
                ${st ? `<span class="ichart-px">${E.fmtPrice(sym, st.close)}</span><span class="${st.chg1d >= 0 ? 'up' : 'down'}">${E.fmtPct(st.chg1d, 2)}</span>` : ''}
                ${myCnt ? `<span class="chip">내 선 ${myCnt}개 겹침</span>` : ''}
                <button class="btn xs" data-chart="${esc(sym)}">작업대</button>
              </div>
            </div>
            <div class="ichart-mount" data-sym="${esc(sym)}" data-grid="0" data-anns="${annsAttr}"></div>
            ${blk.caption ? `<figcaption>${richText(blk.caption, lines)}</figcaption>` : ''}
          </figure>`;
      }

      case 'chart_grid': {
        const cols = blk.cols === 3 ? 3 : 2;
        const cells = (blk.items || []).map(it => {
          const sym = it.symbol;
          const st = E.stockStats(sym);
          const myCnt = lines.filter(l => l.ticker === sym).length;
          const annsAttr = esc(JSON.stringify(it.annotations || []));
          return `
            <div class="cgrid-cell">
              <div class="ichart-head compact">
                <div class="ichart-id">
                  <b class="tk-link" data-chart="${esc(sym)}">${esc(sym)}</b>
                  <span class="muted small">${esc(it.title || S.UNIVERSE[sym]?.name || '')}</span>
                </div>
                <div class="ichart-meta tnum">
                  ${st ? `<span class="ichart-px">${E.fmtPrice(sym, st.close)}</span><span class="${st.chg1d >= 0 ? 'up' : 'down'}">${E.fmtPct(st.chg1d, 2)}</span>` : ''}
                </div>
              </div>
              <div class="ichart-mount" data-sym="${esc(sym)}" data-grid="1" data-anns="${annsAttr}"></div>
              <div class="cgrid-foot">
                <span class="muted small">${esc(it.note || '')}</span>
                ${myCnt ? `<span class="chip">내 선 ${myCnt}</span>` : ''}
              </div>
            </div>`;
        }).join('');
        return `
          <figure class="fig sb-cgrid-fig">
            <div class="cgrid cgrid-${cols}">${cells}</div>
            ${blk.caption ? `<figcaption>${richText(blk.caption, lines)}</figcaption>` : ''}
          </figure>`;
      }

      case 'data_table': {
        if (blk.kind === 'peer_funnel') {
          const rankHtml = `<div class="rankline"><span>2단계 정렬 (이익 가속 × 상대강도)</span>${funnel.ranked.map(p => `<span class="rankchip tnum" data-chart="${p.ticker}"><b>${p.rank}</b>${p.ticker}</span>`).join('')}</div>`;
          const tablesHtml = funnel.sectors.map(sec => `
            <div class="fig-sub">
              <div class="fig-sub-head"><b>${esc(sec.sector)}</b><span class="muted small tnum">${sec.peers.filter(p => p.pass).length} / ${sec.peers.length} 통과</span></div>
              ${U.peerTable(sec)}
            </div>`).join('');
          return `
            <figure class="fig sb-table-fig">
              ${blk.title ? `<div class="sb-fig-title">${esc(blk.title)}</div>` : ''}
              ${rankHtml}${tablesHtml}
              ${blk.caption ? `<figcaption>${richText(blk.caption, lines)}</figcaption>` : ''}
            </figure>`;
        }
        return `
          <figure class="fig sb-table-fig">
            ${blk.title ? `<div class="sb-fig-title">${esc(blk.title)}</div>` : ''}
            <div class="table-scroll">
              <table class="simple">
                <thead><tr>${(blk.columns || []).map(c => `<th>${esc(c)}</th>`).join('')}</tr></thead>
                <tbody>${(blk.rows || []).map(r => `<tr>${r.map((cell, i) => `<td${i === 0 ? ' class="tnum"' : ''}>${richText(cell, lines)}</td>`).join('')}</tr>`).join('')}</tbody>
              </table>
            </div>
            ${blk.caption ? `<figcaption>${richText(blk.caption, lines)}</figcaption>` : ''}
          </figure>`;
      }

      case 'stock_metrics': {
        const sym = blk.symbol;
        const st = E.stockStats(sym);
        return `
          <figure class="fig fig-stock">
            <div class="ichart-head compact" style="margin-bottom:10px">
              <div class="ichart-id"><b class="tk-link" data-chart="${esc(sym)}">${esc(sym)}</b> <span class="muted small">체력 증명 · ${esc(S.UNIVERSE[sym]?.name || '')}</span></div>
              ${st ? `<div class="ichart-meta tnum"><span>현재 ${E.fmtPrice(sym, st.close)}</span><span class="${st.vs200 >= 0 ? 'up' : 'down'}">200일선 ${E.fmtPct(st.vs200)}</span></div>` : ''}
            </div>
            <div class="viz">${U.posBar(sym)}${U.miniChartsPlaceholder(sym)}</div>
            ${blk.caption ? `<figcaption>${richText(blk.caption, lines)}</figcaption>` : ''}
          </figure>`;
      }

      case 'macro_strip':
        return U.macroStripHtml(blk.ids, blk.caption, S.FACTS_STATIC.macro_atlas);

      case 'callout': {
        if (blk.variant === 'counterview') {
          return `
            <div class="counter-box">
              <div class="counter-title">${esc(blk.title || '반대로 볼 수도 있어요')}</div>
              <p>${richText(blk.text, lines)}</p>
            </div>`;
        }
        return `
          <div class="opinion red">
            <div class="opinion-head">
              <span class="opinion-label">${esc(blk.title || '[강한 의견 / 레드팀 경고]')}</span>
              ${blk.ticker ? `<span class="tag">${esc(blk.ticker)}</span>` : ''}
            </div>
            <p>${richText(blk.text, lines)}</p>
            ${blk.invalidation_rule ? `<p class="invalid">반증 기준 — ${richText(blk.invalidation_rule, lines)}</p>` : ''}
          </div>`;
      }

      default:
        return '';
    }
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
    const pt = S.NARR.portfolio_talk?.[r.ticker];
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

  // ================= 오늘의 리포트 (v2.1 story_blocks) =================
  function renderDaily(root, state) {
    const F = S.FACTS_STATIC, N = S.NARR, NE = S.NEON, lines = state.lines;
    const funnel = E.runFunnel(lines);
    const mac = E.macro();
    const inflection = state.demoCalm ? false : F.macro.inflection.triggered;
    const signals = state.demoCalm ? F.signals.map(s => ({ ...s, light: 'green' })) : F.signals;
    const dataTag = S.IS_REAL_MIGRATED ? 'v2.1 실데이터 탑다운 리포트' : '샘플 데이터';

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

    // 본문 story_blocks 순차 렌더링
    const storyHtml = (N.story_blocks || []).map(b => renderBlock(b, { lines, funnel })).join('');

    // 04. 시장의 답장 (내 차트 선 + 내 포트폴리오)
    const order = { down: 0, up: 1, neutral: 2, muted: 3 };
    const sortedLines = [...lines].sort((a, b) => {
      const ja = E.judgeLine(a), jb = E.judgeLine(b);
      const ea = /오늘|스윕/.test(ja.status) ? 0 : 1, eb = /오늘|스윕/.test(jb.status) ? 0 : 1;
      return ea - eb || (order[ja.tone] - order[jb.tone]);
    });
    const previewLines = sortedLines.slice(0, 8);
    const restLines = sortedLines.slice(8);
    const fbMap = N.line_feedback || {};
    const defaultFb = '차트 작업대에 등록된 기준선이에요. 클릭해 역할 태그와 각주를 채우면 다음 리포트 해설에 최우선 반영돼요.';
    const lineHtml = previewLines.length
      ? previewLines.map(l => lineRow(l, fbMap[l.id] || defaultFb, lines)).join('') +
        (restLines.length ? `<details class="fold" style="margin-top:10px"><summary>나머지 내 차트 선 ${restLines.length}개 더 보기</summary>${restLines.map(l => lineRow(l, fbMap[l.id] || defaultFb, lines)).join('')}</details>` : '')
      : '<p class="muted">아직 그은 선이 없어요. [차트 작업대]에서 선을 그어 보세요.</p>';

    const holdings = state.portfolio.holdings.map(h => E.checkHolding(h, lines));
    const pfHtml = holdings.length
      ? holdings.map(h => holdingRow(h, lines)).join('')
      : '<p class="muted small">개인정보 보호를 위해 공개 배포판에는 보유 계좌가 비어 있어요. [내 포트폴리오] 탭에서 내 종목을 직접 등록하거나 <code>portfolio.json</code>을 불러오면 이 기기에서만 비공개로 대조해 드려요.</p>';

    const ch4Html = `
      <section class="chapter ch4-reply">
        <h3>내 차트 선 대조 <small>총 ${lines.length}개 · 사용자 선 = 최우선 시장 신호</small></h3>
        <p>${richText(N.line_summary || '', lines)}</p>
        <div class="line-list">${lineHtml}</div>
        <h3>보유 포트폴리오 직언 <small>성격 · 근거 유지 · 수익 보호선</small></h3>
        <div class="pf-list">${pfHtml}</div>
      </section>`;

    // 05. 최종 정리
    const CL = N.closing || {};
    const ch5Html = `
      <section class="chapter closing">
        <div class="ch-kicker">05</div>
        <h2>오늘의 최종 정리: 그래서 무엇을 지켜볼 것인가</h2>
        <div class="closing-box">
          <div class="closing-item">
            <div class="closing-label">확정 · 수정된 시나리오</div>
            <p class="closing-main">${richText(CL.scenario_1line || '', lines)}</p>
          </div>
          <div class="closing-item">
            <div class="closing-label">당장 확인할 차트 가격선과 일정</div>
            <ul class="closing-list">${(CL.watch_points || []).map(w => `<li>${richText(w, lines)}</li>`).join('')}</ul>
          </div>
          <div class="closing-item">
            <div class="closing-label">예측 및 채점 현황</div>
            <p class="muted">${richText(CL.prediction_note || '', lines)}</p>
          </div>
        </div>
      </section>`;

    // 부록 · 출처 각주 & 접힘 자료
    const pr = E.predictions();
    const rateText = pr.rate === null ? '-' : `${pr.rate.toFixed(0)}%`;
    const A = S.AUDIT;
    const appendixHtml = `
      <section class="chapter appendix">
        <div class="ch-kicker">APPENDIX</div>
        <h2>출처 각주 및 참고 자료</h2>
        <details class="fold" id="foldCitations" open>
          <summary>본문 출처 각주 (${(N.citations || []).length}건 · 출처 2단계 원칙)</summary>
          <ol class="citations">
            ${(N.citations || []).map(c => `<li id="fn-${c.id}"><span class="chip">Tier ${c.tier}</span> <b>${esc(c.source)}</b> — ${esc(c.title)} <span class="muted small tnum">(${c.date})</span></li>`).join('')}
          </ol>
        </details>
        <details class="fold"><summary>가설 장부 (${NE.hypotheses.length}건)</summary>
          <div class="table-scroll"><table class="simple"><thead><tr><th>가설</th><th>상태</th><th>근거</th></tr></thead><tbody>
          ${NE.hypotheses.map(h => `<tr><td><b>${h.id}</b> ${esc(h.title)}</td><td><span class="chip">${h.state}</span>${h.alert ? ' <span class="alert">[경보]</span>' : ''}</td><td class="muted">${esc(h.basis)}</td></tr>`).join('')}
          </tbody></table></div>
        </details>
        <details class="fold"><summary>새 얼굴 발굴</summary>
          ${NE.new_faces.map(n => `<div class="face"><b>${n.ticker}</b> <span class="muted">${esc(n.name)}</span><p>${esc(n.text)}</p></div>`).join('')}
        </details>
        <details class="fold"><summary>닮은 과거 국면 (20거래일 이상 기준)</summary>
          ${NE.similar_regimes.map(r => `<div class="face"><b>${esc(r.period)}</b> <span class="chip tnum">${r.days}거래일</span><p>${esc(r.text)}</p></div>`).join('')}
        </details>
        <details class="fold"><summary>예측 채점표 — 적중률 ${rateText} ${pr.smallSample ? '(표본 부족 · 참고용)' : ''}</summary>
          <p class="muted small">채점 완료 ${pr.graded}건 중 ${pr.hit}건 적중이에요.${pr.smallSample ? ' 20건이 쌓이기 전까지는 참고용으로만 봐요.' : ''}</p>
          <div class="table-scroll"><table class="simple"><thead><tr><th>종목</th><th>예측</th><th>확률</th><th>만기</th><th>결과</th></tr></thead><tbody>
          ${pr.list.map(p => `<tr><td><b>${esc(p.ticker)}</b></td><td>${esc(p.claim)}${p.auto_grade ? ' <small class="muted">(자동 채점)</small>' : ''}${p.memo ? `<br><small class="muted">${esc(p.memo)}</small>` : ''}</td><td class="tnum">${p.prob}%</td><td class="tnum">${p.expires}</td><td><span class="res ${p.result === '적중' ? 'up' : /오답/.test(p.result) ? 'down' : ''}">${p.result}</span>${p.live ? `<br><small class="muted">${p.live}</small>` : ''}</td></tr>`).join('')}
          </tbody></table></div>
        </details>
        <details class="fold"><summary>4단계 AI 분업 및 독립 감사 요약표 — ${A.passed ? '통과' : '불합격'}</summary>
          <div class="checks">${A.checks.map(c => U.toneChip(c.name, c.ok ? 'up' : 'down')).join('')}</div>
          <div class="table-scroll"><table class="simple"><thead><tr><th>단계</th><th>담당</th><th>결과</th><th>특이사항</th></tr></thead><tbody>
          ${A.summary_table.map(r => `<tr><td><b>${esc(r.stage)}</b></td><td>${esc(r.model)}</td><td>${esc(r.result)}</td><td class="muted">${esc(r.note)}</td></tr>`).join('')}
          </tbody></table></div>
        </details>
      </section>`;

    const atlasHtml = U.macroAtlasBoard(F.macro_atlas);

    root.innerHTML = `
      <div class="report-shell">
        <div class="sticky-signal">${U.signalBar(signals, N.headline_reminder)}</div>
        <article class="paper">
          ${thesisHtml}
          ${atlasHtml}
          <div class="story-flow">${storyHtml}</div>
          ${ch4Html}
          ${ch5Html}
          ${appendixHtml}
        </article>
        <p class="disclaimer">이 리포트는 매매 권유가 아니에요. 모든 판단과 책임은 본인에게 있어요.</p>
      </div>`;

    root.querySelectorAll('[data-fn]').forEach(a => a.addEventListener('click', (e) => {
      e.preventDefault();
      const fold = document.getElementById('foldCitations');
      if (fold) fold.open = true;
      const target = document.getElementById('fn-' + a.dataset.fn);
      if (target) target.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }));

    U.bindMacroAtlas(root, F.macro_atlas);
    U.mountMiniCharts(root);
    U.mountInlineCharts(root, lines);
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
            <div class="paper-kicker tnum">WEEKLY REVIEW · ${esc(W.week)}</div>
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
            <div class="table-scroll"><table class="simple"><tbody>${NE.hypotheses.map(h => `<tr><td><b>${h.id}</b> ${esc(h.title)}</td><td><span class="chip">${h.state}</span>${h.alert ? ' <span class="alert">[경보]</span>' : ''}</td></tr>`).join('')}</tbody></table></div>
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