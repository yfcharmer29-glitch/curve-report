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

  function richText(text, lines, fnPrefix = 'fn-') {
    const filled = E.fillPlaceholders(text || '', lines);
    return esc(filled).replace(/\[(\d+)\]/g, `<sup class="fn-ref"><a href="#${fnPrefix}$1" data-fn="$1" data-fnp="${fnPrefix}">[$1]</a></sup>`);
  }
  const paras = (arr, lines, fnPrefix = 'fn-') => (arr || []).map(t => `<p>${richText(t, lines, fnPrefix)}</p>`).join('');

  // 동적 종목 역할 판정(stock_role_judgments) FT 스타일 배지 & 1줄 전환 조건
  const ROLE_VERDICT_META = {
    LONG_ACTIONABLE:  { label: '롱 후보', cls: 'rb-long' },
    SHORT_ACTIONABLE: { label: '숏 후보', cls: 'rb-short' },
    THERMOMETER:      { label: '온도계',  cls: 'rb-thermo' },
    WATCH_ONLY:       { label: '보류',    cls: 'rb-watch' },
    PRUNE:            { label: '제외',    cls: 'rb-prune' },
  };
  function roleJudgmentOf(sym) {
    const list = S.LEDGER?.stock_role_judgments || S.NEON?.stock_role_judgments || [];
    if (!sym || !list.length) return null;
    const key = String(sym).toUpperCase().trim();
    return list.find(x => String(x.symbol || '').toUpperCase() === key) || null;
  }
  function roleBadgeHtml(sym) {
    const rj = roleJudgmentOf(sym);
    if (!rj) return '';
    const m = ROLE_VERDICT_META[rj.role_verdict];
    if (!m) return '';
    return `<span class="role-badge ${m.cls}" title="${esc(rj.role_reason || '')}">${esc(m.label)}</span>`;
  }
  function roleTriggerLineHtml(sym) {
    const rj = roleJudgmentOf(sym);
    if (!rj) return '';
    const isAct = rj.role_verdict === 'LONG_ACTIONABLE' || rj.role_verdict === 'SHORT_ACTIONABLE';
    const trigLabel = isAct ? '철회 조건' : '승격 조건';
    const trigVal = isAct ? (rj.downgrade_trigger || rj.upgrade_trigger) : (rj.upgrade_trigger || rj.downgrade_trigger);
    const sigPart = rj.role_verdict === 'THERMOMETER' && rj.signal_link
      ? `<span class="role-trig-sig">측정: ${esc(rj.signal_link)}</span>` : '';
    if (!trigVal && !sigPart) return '';
    return `<div class="role-trig-bar">${sigPart}${trigVal ? `<span class="role-trig-txt"><b>${trigLabel}:</b> ${esc(trigVal)}</span>` : ''}</div>`;
  }

  // 헤드라인 직하단 핵심 근거·수치 3줄 불릿 (티커·등락 수치 강조, 과거 데이터 하위 호환)
  function headlineBulletsHtml(bullets, lines, fnPrefix = 'fn-') {
    if (!Array.isArray(bullets) || !bullets.length) return '';
    const formatItem = (txt) => {
      let html = richText(txt, lines, fnPrefix);
      // 괄호 안 종목·수치 묶음 강조 (예: (SMH -2.5%), (ES=F, NQ=F))
      html = html.replace(/\(([^()]{2,50})\)/g, (_, inner) => {
        const styled = inner
          .replace(/([+]\d+(?:\.\d+)?%p?)/g, '<span class="up">$1</span>')
          .replace(/([-−]\d+(?:\.\d+)?%p?)/g, '<span class="down">$1</span>')
          .replace(/\b([A-Z]{2,5}(?:=F|\/[A-Z]{2,5})?|\$[0-9,.]+|US\d{2}Y|VIX|DXY)\b/g, '<b>$1</b>');
        return `<span class="hb-meta tnum">(${styled})</span>`;
      });
      // 문장 본문 속 달러/퍼센트 핵심 수치도 가볍게 강조
      html = html.replace(/(?<!">)(\$\d+(?:,\d{3})*(?:\.\d+)?)/g, '<b class="tnum">$1</b>');
      return html;
    };
    return `<ul class="headline-bullets">${bullets.slice(0, 3).map(b => `<li>${formatItem(b)}</li>`).join('')}</ul>`;
  }

  // ---------- 7종 story_blocks 렌더러 ----------
  function renderBlock(blk, ctx) {
    const { lines, funnel, atlas, mode = 'daily', fnPrefix = 'fn-', vdata = null, asof = null } = ctx;
    const rt = (t) => richText(t, lines, fnPrefix);
    switch (blk.type) {
      // ---- 주장 사슬용 블록 (2026-12-12) ----
      case 'claim':
        return `<p class="sb-claim">${rt(blk.text || '')}</p>`;

      case 'compare_chart': {
        const syms = (blk.symbols || []).slice(0, 2);
        const inv = new Set(blk.invert || []);
        const spec = { symbols: syms, invert: blk.invert || [], days: blk.days || 120, mode: blk.mode || null, end: asof || null };
        const RATE = /^(US\d+[MY]Y?|VIX|DXY|HYG\/IEF)$/;
        const dual = (blk.mode || (syms.some(x => RATE.test(x)) ? 'dual' : 'rebase')) === 'dual';
        const nm = (x) => (S.UNIVERSE[x]?.name ? `${x} ${S.UNIVERSE[x].name}` : x);
        const legend = syms.map((x, i) => {
          const side = dual ? (i === 0 ? '오른쪽 축' : '왼쪽 축') : '시작 = 100';
          const flip = inv.has(x) ? ' · 뒤집음(위로 갈수록 낮아짐)' : '';
          return `<span class="cmp-key cmp-k${i}"><i></i>${esc(nm(x))} <small class="muted">(${side}${flip})</small></span>`;
        }).join('');
        return `
          <figure class="fig sb-chart-fig">
            ${blk.title ? `<div class="sb-fig-title">${esc(blk.title)}</div>` : ''}
            <div class="cmp-legend">${legend}</div>
            <div class="cmp-mount" data-cmp="${esc(JSON.stringify(spec))}"></div>
            ${blk.caption ? `<figcaption class="claim-cap">${rt(blk.caption)}</figcaption>` : ''}
          </figure>`;
      }

      case 'rel_bars': {
        const rp = vdata?.rel_perf;
        const win = blk.window === '5d' ? '5d' : '1d';
        const key = win === '5d' ? 'r5' : 'r1';
        const spy = rp ? (win === '5d' ? rp.spy_r5 : rp.spy_r1) : null;
        const rows = (blk.symbols || []).map(x => ({ x, it: rp?.items?.[x] })).filter(r => r.it && r.it[key] != null);
        if (!rows.length || spy == null) return `<p class="muted small">그날 상대 성과 자료가 없어요.</p>`;
        const all = rows.map(r => r.it[key]).concat([spy]);
        const mx = Math.max(1, ...all.map(v => Math.abs(v)));
        const bar = (label, v, cls) => {
          const wpct = Math.abs(v) / mx * 50;
          const side = v >= 0 ? `left:50%;width:${wpct}%` : `left:${50 - wpct}%;width:${wpct}%`;
          return `<div class="rb-row ${cls}"><span class="rb-name">${label}</span><span class="rb-track"><span class="rb-mid"></span><span class="rb-fill" style="${side}"></span></span><span class="rb-val tnum">${E.fmtPct(v, 2)}</span></div>`;
        };
        const body = rows.map(r => bar(`<b class="tk-link" data-chart="${esc(r.x)}">${esc(r.x)}</b>`, r.it[key], (r.it[win === '5d' ? 'ex_spy_5d' : 'ex_spy_1d'] ?? 0) > 0 ? 'beat' : 'lag')).join('');
        return `
          <figure class="fig sb-table-fig">
            ${blk.title ? `<div class="sb-fig-title">${esc(blk.title)}</div>` : ''}
            <div class="relbars">${bar('<b>SPY</b> <small class="muted">시장</small>', spy, 'bench')}${body}</div>
            <div class="muted small">${win === '5d' ? '5거래일' : '하루'} 등락률 · 초록 = 시장(SPY)보다 나음, 빨강 = 시장보다 못함</div>
            ${blk.caption ? `<figcaption class="claim-cap">${rt(blk.caption)}</figcaption>` : ''}
          </figure>`;
      }

      case 'ratesens_table': {
        const rs = vdata?.ratesens;
        const rows = (blk.symbols || []).map(x => ({ x, it: rs?.items?.[x] })).filter(r => r.it);
        if (!rows.length) return `<p class="muted small">그날 금리 민감도 자료가 없어요.</p>`;
        const trust = (t) => { const a = Math.abs(t || 0); return a >= 2.5 ? '●●● 뚜렷함' : a >= 1.5 ? '●●○ 보통' : '●○○ 약함'; };
        const days = rows[0].it.days || 120;
        return `
          <figure class="fig sb-table-fig">
            ${blk.title ? `<div class="sb-fig-title">${esc(blk.title)}</div>` : ''}
            <div class="table-scroll"><table class="simple">
              <thead><tr><th>종목</th><th>2년물이 0.1%p 내릴 때<br><small class="muted">시장보다 더 오른 정도</small></th><th>믿을 만한 정도</th><th>한 줄 뜻</th></tr></thead>
              <tbody>${rows.map(r => {
                const v = -(r.it.per_10bp_pct || 0);
                return `<tr><td class="tnum"><b class="tk-link" data-chart="${esc(r.x)}">${esc(r.x)}</b></td><td class="tnum ${v > 0 ? 'up' : v < 0 ? 'down' : ''}">${E.fmtPct(v, 2)}</td><td class="tnum">${trust(r.it.t)}</td><td>${esc(r.it.label || '')}</td></tr>`;
              }).join('')}</tbody>
            </table></div>
            <div class="muted small">최근 ${days}거래일, 시장(SPY) 움직임을 뺀 뒤 2년물 금리 변화에 따라 더 오르고 내린 정도예요. 정보로만 보고 점수에는 쓰지 않아요.</div>
            ${blk.caption ? `<figcaption class="claim-cap">${rt(blk.caption)}</figcaption>` : ''}
          </figure>`;
      }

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
              <div class="ichart-mount" data-sym="${esc(sym)}" data-grid="0" data-anns="${annsAttr}"></div>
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
                : (l.type === 'triangle' && j.upper_now != null) ? `${E.fmtPrice(l.ticker, j.lower_now)}~${E.fmtPrice(l.ticker, j.upper_now)}`
                : (l.type === 'trend' || l.type === 'ray') ? `오늘 ${E.fmtPrice(l.ticker, E.todayLevel(l))}` : (U.TYPE_LABEL[l.type] || l.type);
              const lDesc = E.shapeDescription(l);
              return `<div class="rb-litem">
                <b class="tk-link" data-chart="${esc(l.ticker)}">${esc(l.ticker)}</b>
                ${U.roleTag(l.role)}<span class="tnum small">${lv}</span>
                ${U.toneChip(j.status, j.tone)}
                ${lDesc ? `<span class="muted small">— ${esc(lDesc)}</span>` : ''}
              </div>`;
            }).join('')}
          </div>` : '';

        return `
          <section class="sb-regime">
            <div class="sb-heading">
              ${blk.kicker ? `<div class="ch-kicker">${esc(blk.kicker)}</div>` : ''}
              <h2>${esc(blk.title || '지금의 국면 판단')}</h2>
            </div>
            ${blk.claim ? `<p class="sb-claim">${rt(blk.claim)}</p>` : ''}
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
            ${blk.caption ? `<figcaption class="claim-cap">${richText(blk.caption, lines)}</figcaption>` : ''}
          </figure>`;
      }

      case 'chart_grid': {
        // 과거 발행본 하위 호환: chart_grid 내부 차트도 1열 전체 폭(chart_single과 동일 폭·높이)으로 세로 스택 렌더링
        const stacked = (blk.items || []).map(it => {
          const sym = it.symbol;
          const st = E.stockStats(sym);
          const myCnt = lines.filter(l => l.ticker === sym).length;
          const annsAttr = esc(JSON.stringify(it.annotations || []));
          return `
            <figure class="fig sb-chart-fig">
              <div class="ichart-head">
                <div class="ichart-id">
                  <b class="tk-link" data-chart="${esc(sym)}">${esc(sym)}</b>
                  <span class="muted small">${esc(it.title || S.UNIVERSE[sym]?.name || '')}</span>
                </div>
                <div class="ichart-meta tnum">
                  ${st ? `<span class="ichart-px">${E.fmtPrice(sym, st.close)}</span><span class="${st.chg1d >= 0 ? 'up' : 'down'}">${E.fmtPct(st.chg1d, 2)}</span>` : ''}
                  ${myCnt ? `<span class="chip">내 선 ${myCnt}개 겹침</span>` : ''}
                  <button class="btn xs" data-chart="${esc(sym)}">작업대</button>
                </div>
              </div>
              <div class="ichart-mount" data-sym="${esc(sym)}" data-grid="0" data-anns="${annsAttr}"></div>
              ${it.note ? `<figcaption>${richText(it.note, lines, fnPrefix)}</figcaption>` : ''}
            </figure>`;
        }).join('');
        return `
          <div class="sb-cgrid-stack">
            ${stacked}
            ${blk.caption ? `<p class="sb-stack-cap">${richText(blk.caption, lines, fnPrefix)}</p>` : ''}
          </div>`;
      }

      case 'missed_table': {
        const rows = Array.isArray(blk.rows) ? blk.rows : [];
        const fmtPct = (v) => {
          if (v === null || v === undefined || v === '') return '—';
          const n = Number(v);
          if (Number.isNaN(n)) return esc(String(v));
          return `${n >= 0 ? '+' : ''}${n.toFixed(1)}%p`;
        };
        const clsTone = (c) => {
          if (c === '잡았다') return 'ms-caught';
          if (c === '후보였지만 뺐다') return 'ms-dropped';
          return 'ms-missed';
        };
        const bodyRows = rows.map(r => {
          const tk = String(r.ticker || '').trim();
          const exVal = r.ex_spy_1m ?? r.ex_spy_4w ?? r.rel_4w;
          const exNum = Number(exVal);
          const exCls = !Number.isNaN(exNum) ? (exNum >= 0 ? 'up' : 'down') : '';
          const cls = String(r.classification || '후보에도 없었다');
          const cause = String(r.cause || '');
          const why = String(r.why_up || '');
          const cite = String(r.cite || r.source || '');
          const rep = r.repeatable === true;
          const bucketTag = r.bucket === 'top15_mcap' ? '<span class="ms-chip ms-mcap">시총15</span>' : (r.bucket === 'both' ? '<span class="ms-chip ms-mcap">상위10·시총15</span>' : '');
          const repTag = rep ? '<span class="ms-chip ms-rep">되풀이</span>' : '';
          const fsText = r.first_seen ? `첫 등장 ${esc(r.first_seen)}` : '';
          const after20 = r.after_20d_ex_spy !== null && r.after_20d_ex_spy !== undefined ? ` · 20일 뒤 ${fmtPct(r.after_20d_ex_spy)}` : '';
          const metaLine = (fsText || after20) ? `<div class="ms-meta tnum">${fsText}${after20}</div>` : '';
          return `
            <tr>
              <td class="tnum ms-col-tk">
                <b class="tk-link" data-chart="${esc(tk)}">${esc(tk)}</b>
                ${bucketTag}
                ${r.industry ? `<div class="ms-sub">${esc(r.industry)}</div>` : ''}
              </td>
              <td class="tnum r ${exCls}"><b>${fmtPct(exVal)}</b></td>
              <td><span class="ms-badge ${clsTone(cls)}">${esc(cls)}</span></td>
              <td class="ms-col-cause">${esc(cause)}${r.blocked_by && r.blocked_by.length ? `<div class="ms-sub">${esc(Array.isArray(r.blocked_by) ? r.blocked_by.join(' · ') : r.blocked_by)}</div>` : ''}</td>
              <td class="ms-col-why">
                <div>${rt(why)} ${repTag}</div>
                ${cite ? `<div class="ms-cite">출처: ${esc(cite)}</div>` : ''}
                ${metaLine}
              </td>
            </tr>`;
        }).join('');
        const takeaway = blk.takeaway || blk.summary || blk.paragraph || '';
        return `
          <figure class="fig sb-table-fig sb-missed-fig">
            <div class="sb-fig-title">${esc(blk.title || '놓친 승자 사각지대 표 (지난 4주)')}</div>
            ${blk.subtitle ? `<div class="ms-subtitle muted small">${esc(blk.subtitle)}</div>` : ''}
            <div class="table-scroll">
              <table class="simple missed-table">
                <thead>
                  <tr>
                    <th>종목</th>
                    <th class="r">4주 SPY 대비</th>
                    <th>분류</th>
                    <th>원인</th>
                    <th>오른 이유 · 출처</th>
                  </tr>
                </thead>
                <tbody>${bodyRows || '<tr><td colspan="5" class="muted">기록된 항목이 없어요.</td></tr>'}</tbody>
              </table>
            </div>
            ${takeaway ? `<div class="missed-takeaway">${rt(takeaway)}</div>` : ''}
            ${blk.caption ? `<figcaption>${rt(blk.caption)}</figcaption>` : ''}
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
                <tbody>${(blk.rows || []).map(r => `<tr>${r.map((cell, i) => {
                  const raw = String(cell ?? '').trim();
                  const mSym = i === 0 ? raw.match(/^([A-Z][A-Z0-9=/-]{0,7})(?:\b|\s|$)/) : null;
                  const badge = mSym ? roleBadgeHtml(mSym[1]) : '';
                  return `<td${i === 0 ? ' class="tnum"' : ''}>${richText(cell, lines)}${badge ? ' ' + badge : ''}</td>`;
                }).join('')}</tr>`).join('')}</tbody>
              </table>
            </div>
            ${blk.caption ? `<figcaption>${richText(blk.caption, lines)}</figcaption>` : ''}
          </figure>`;
      }

      case 'stock_metrics': {
        const sym = blk.symbol;
        const st = E.stockStats(sym);
        const rj = roleJudgmentOf(sym);
        const im = S.FACTS_STATIC?.ipo_metrics?.[sym];
        const rightMeta = st
          ? `<div class="ichart-meta tnum"><span>현재 ${E.fmtPrice(sym, st.close)}</span>${im ? `<span class="${(im.chg_from_first_day_pct || 0) >= 0 ? 'up' : 'down'}">상장일 대비 ${E.fmtPct(im.chg_from_first_day_pct)}</span>` : `<span class="${st.vs200 >= 0 ? 'up' : 'down'}">200일선 ${E.fmtPct(st.vs200)}</span>`}</div>`
          : '';
        return `
          <figure class="fig fig-stock">
            <div class="ichart-head compact" style="margin-bottom:10px">
              <div class="ichart-id">
                <b class="tk-link" data-chart="${esc(sym)}">${esc(sym)}</b>
                ${roleBadgeHtml(sym)}
                <span class="muted small">체력 증명 · ${esc(S.UNIVERSE[sym]?.name || '')}</span>
              </div>
              ${rightMeta}
            </div>
            ${rj?.role_reason ? `<div class="role-reason-line muted small">${esc(rj.role_reason)}</div>` : ''}
            ${roleTriggerLineHtml(sym)}
            <div class="viz">${U.posBar(sym)}${U.miniChartsPlaceholder(sym)}</div>
            ${blk.caption ? `<figcaption>${richText(blk.caption, lines)}</figcaption>` : ''}
          </figure>`;
      }

      case 'macro_strip':
        return U.macroStripHtml(blk.ids, blk.caption, atlas || S.FACTS_STATIC.macro_atlas, mode);

      case 'callout': {
        if (blk.variant === 'rebuttal') {
          return `
            <aside class="rebut-box">
              <div class="rebut-head">
                <span class="rebut-kicker">반증 방어 · Tier B</span>
                ${blk.hypothesis_id ? `<span class="chip">${esc(blk.hypothesis_id)}</span>` : ''}
                <span class="rebut-title">${esc(blk.title || '반대 증거 스트레스 테스트')}</span>
              </div>
              <dl class="rebut-dl">
                <div><dt>반대 신호</dt><dd>${richText(blk.counter_evidence || '', lines)}</dd></div>
                <div><dt>논리적 반박</dt><dd>${richText(blk.rebuttal || '', lines)}</dd></div>
                <div><dt>반박 실패 기준선</dt><dd class="rebut-trigger">${richText(blk.break_trigger || '', lines)}</dd></div>
              </dl>
            </aside>`;
        }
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
    else if (l.type === 'triangle' && j.upper_now != null) lvText = `${E.fmtPrice(l.ticker, j.lower_now)} ~ ${E.fmtPrice(l.ticker, j.upper_now)}`;
    else lvText = U.TYPE_LABEL[l.type] || l.type;
    const desc = E.shapeDescription(l);
    return `
      <div class="lrow">
        <div class="lrow-head">
          <b class="tk-link" data-chart="${esc(l.ticker)}">${esc(l.ticker)}</b>
          ${U.roleTag(l.role)}<span class="type">${U.TYPE_LABEL[l.type] || l.type}</span>
          <span class="lv tnum">${lvText}</span>
          ${U.toneChip(j.status, j.tone)}
        </div>
        <div class="lrow-note">“${esc(desc || '(설명 없음)')}”</div>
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

  // ---------- 공용 블록 빌더: 진행 중 시나리오 보드 / 가설 장부 / 4단계 감사표 ----------
  const BOX_META = {
    IN_BOX: { label: '박스 수렴 중', tone: 'neutral' },
    BREAKOUT_UP: { label: '상단 돌파', tone: 'up' },
    WHIPSAW_RECOVERED: { label: '휩쏘 방어', tone: 'up' },
    BREACH_DAY1: { label: '하단 이탈 1일차 경계', tone: 'warn' },
    INVALIDATED: { label: '이탈 확정 · 철회', tone: 'down' },
  };
  const GRADE_TONE = { '적중': 'up', '휩쏘 방어': 'up', '진행 중': 'neutral', '진행중': 'neutral', '틀림·철회': 'down', '오답': 'down', '조기 오답': 'down' };

  function buildThesisBoardHtml(ledgerData, lines, opts = {}) {
    const isWeekly = opts.mode === 'weekly';
    const thesesList = ledgerData?.theses || [];
    if (!thesesList.length) return '';
    const claimsList = ledgerData?.claims || [];
    const sc = ledgerData?.scorecard || { graded: 0, hit: 0, whipsaw_defended: 0, wrong_invalidated: 0, hit_rate_pct: null, small_sample: true };
    const exChk = ledgerData?.exclusivity_check || { passed: true, conflicts: [] };
    const scChk = ledgerData?.scope_check || { passed: true, mismatches: [] };

    const liveBoxForThesis = (th) => {
      const linked = lines.filter(l => (l.thesis_id && l.thesis_id === th.id) || (th.linked_chart_ids || []).includes(l.id));
      const prio = { INVALIDATED: 5, BREACH_DAY1: 4, WHIPSAW_RECOVERED: 3, BREAKOUT_UP: 2, IN_BOX: 1 };
      let best = null, bestLine = null;
      for (const l of linked) {
        const j = E.judgeLine(l);
        if (j.box_state && (!best || (prio[j.box_state] || 0) > (prio[best.box_state] || 0))) {
          best = j; bestLine = l;
        }
      }
      if (best) return { state: best.box_state, line: bestLine, status: best.status };
      if (th.box_state) return { state: th.box_state, line: linked[0] || null, status: th.box_summary || '' };
      return { state: null, line: linked[0] || null, status: '' };
    };

    const showClaims = !isWeekly && claimsList.length > 0;
    return `
      <section class="thesis-board" ${isWeekly ? '' : 'id="thesisBoard"'}>
        <div class="tb-head">
          <div>
            <div class="ch-kicker">${isWeekly ? 'ACTIVE THESES · WEEKLY OVERVIEW' : 'ACTIVE THESES &amp; DAILY SCORECARD'}</div>
            <h2 class="tb-h2">${isWeekly ? '진행 중인 핵심 시나리오 (MAIN · SUB)' : '진행 중인 핵심 시나리오 &amp; 어제 주장 채점판'}</h2>
          </div>
          <div class="tb-badges">
            ${U.toneChip(exChk.passed ? '방향 배타 통과' : '방향 충돌 감지', exChk.passed ? 'up' : 'down')}
            ${U.toneChip(scChk.passed ? '업종 일치 통과' : '억지 라벨링 경고', scChk.passed ? 'up' : 'down')}
            <span class="chip tnum">채점 ${sc.graded}건 · 방어포함 적중률 ${sc.hit_rate_pct === null ? '-' : sc.hit_rate_pct + '%'}${sc.small_sample ? ' (표본 부족 · 참고용)' : ''}</span>
          </div>
        </div>
        <div class="tb-list">
          ${thesesList.map(th => {
            const lb = liveBoxForThesis(th);
            const bm = lb.state ? BOX_META[lb.state] : null;
            const liveStatus = lb.state === 'WHIPSAW_RECOVERED' ? '휩쏘 방어' : (lb.state === 'INVALIDATED' ? '훼손(철회)' : (th.status || '유지'));
            const stTone = liveStatus === '강화' || liveStatus === '휩쏘 방어' ? 'up' : liveStatus === '약화' ? 'warn' : liveStatus === '훼손(철회)' ? 'down' : 'neutral';
            const isMain = th.role === 'MAIN';
            const isWatch = th.role === 'WATCH_AXIS';
            const roleLabel = isWatch ? '관망 축' : (th.role || 'SUB');
            return `
              <div class="tb-card ${isMain ? 'is-main' : isWatch ? 'is-watch' : ''}">
                <div class="tb-top">
                  <span class="tb-role ${isMain ? 'is-main' : isWatch ? 'is-watch' : ''}">${esc(roleLabel)}</span>
                  <span class="chip">${esc(th.direction || 'NEUTRAL')}</span>
                  <span class="muted small">${esc(th.target_scope || '')}</span>
                  <span class="tb-right">
                    <span class="chip tnum">${th.days_active || 1}일째</span>
                    ${bm ? U.toneChip('차트 ' + bm.label, bm.tone) : ''}
                    ${U.toneChip(liveStatus, stTone)}
                  </span>
                </div>
                <div class="tb-title">${esc(th.title || '')}</div>
                <div class="tb-stocks">
                  ${(th.target_stocks || []).map(st => `<button type="button" class="tb-tk" data-chart="${esc(st.ticker)}"><b>${esc(st.ticker)}</b></button>`).join('')}
                  ${lb.line ? `<span class="muted small">· 연결 차트: <b class="tk-link" data-chart="${esc(lb.line.ticker)}">${esc(lb.line.ticker)}</b> ${esc(lb.line.role || '')}</span>` : ''}
                </div>
                <details class="tb-more">
                  <summary>매크로·정치/정책 근거 · 종목 선정 이유 · 논리 철회 기준 보기</summary>
                  <dl class="rebut-dl compact">
                    <div><dt>핵심 근거</dt><dd>${esc(th.premise || '')}</dd></div>
                    <div><dt>주목 종목</dt><dd>${(th.target_stocks || []).map(st => `<b class="tk-link" data-chart="${esc(st.ticker)}">${esc(st.ticker)}</b> ${esc(st.reason || '')}`).join(' / ')}</dd></div>
                    <div><dt>논리 철회 기준</dt><dd class="rebut-trigger">${esc(th.invalidation_rule || '')}</dd></div>
                    ${lb.line?.whipsaw_rule ? `<div><dt>내 휩쏘 규칙</dt><dd>${esc(lb.line.whipsaw_rule)}</dd></div>` : ''}
                  </dl>
                </details>
              </div>`;
          }).join('')}
        </div>
        ${showClaims ? `
          <div class="tb-claims">
            <div class="tb-subhd">어제 핵심 주장의 오늘 채점 결과 <span class="muted small tnum">(적중 ${sc.hit} · 휩쏘 방어 ${sc.whipsaw_defended} · 틀림·철회 ${sc.wrong_invalidated} · 진행 중 ${sc.in_progress})${sc.label ? ` · ${esc(sc.label)}` : ''}</span></div>
            <div class="table-scroll">
              <table class="simple">
                <thead><tr><th>시나리오</th><th>핵심 주장</th><th>채점</th><th>확인 근거</th></tr></thead>
                <tbody>
                  ${claimsList.slice(0, 6).map(c => `
                    <tr>
                      <td class="tnum"><b>${esc(c.thesis_id || '-')}</b><br><small class="muted">${esc(c.made_at || '')}</small></td>
                      <td>${esc(c.claim || '')}</td>
                      <td class="verdict-cell">${U.toneChip(c.grade || '진행 중', GRADE_TONE[c.grade] || 'neutral')}</td>
                      <td class="muted">${esc(c.evidence || '')}</td>
                    </tr>`).join('')}
                </tbody>
              </table>
            </div>
          </div>` : ''}
      </section>`;
  }

  function buildLedgerAccordionHtml(ledgerData, NE, foldId = 'foldLedger') {
    const activeHyps = (ledgerData?.active && ledgerData.active.length)
      ? ledgerData.active
      : (NE?.hypotheses || []).map(h => ({
          id: h.id, layer: h.layer || '', title: h.title, status: h.state,
          alert: !!h.alert, statement: h.basis, kill: '', note: h.basis, history: [],
        }));
    const archivedHyps = [
      ...(ledgerData?.archived_theses || []).map(t => ({
        id: t.id, layer: `${t.role || 'THESIS'} · ${t.direction || ''}`, title: t.title,
        archived_at: t.archived_at || t.asof, why_broken: t.why_broken, statement: t.premise,
        kill: t.invalidation_rule, history: t.history || [], replaced_by: t.replaced_by,
      })),
      ...(ledgerData?.archive || []),
    ];
    const renderStressTag = (st) => {
      if (!st) return '';
      if (st.tier === 'B') return '<span class="chip hyp-tier-b">Tier B 반박 방어</span>';
      if (st.tier === 'A') return '<span class="chip">Tier A 참고</span>';
      if (st.tier === 'C_NEW') return '<span class="chip hyp-tier-b">신규 교체</span>';
      return '';
    };
    const activeHypHtml = activeHyps.map(h => {
      const st = h.last_stress_test;
      const hist = [...(h.history || [])].reverse().slice(0, 6);
      const stressBlock = st && st.tier === 'B' ? `
        <div class="hyp-stress">
          <div class="hyp-stress-hd">최근 스트레스 테스트 (Tier B · ${esc(st.date || '')})</div>
          <dl class="rebut-dl compact">
            <div><dt>반대 신호</dt><dd>${esc(st.counter_evidence || '')}</dd></div>
            <div><dt>논리적 반박</dt><dd>${esc(st.rebuttal || '')}</dd></div>
            <div><dt>반박 실패 기준선</dt><dd class="rebut-trigger">${esc(st.break_trigger || '')}</dd></div>
          </dl>
        </div>` : (st && st.tier === 'A' && st.reference_note ? `
        <div class="hyp-stress is-ref">
          <div class="hyp-stress-hd">최근 참고사항 (Tier A · ${esc(st.date || '')})</div>
          <p>${esc(st.reference_note)}</p>
        </div>` : '');
      const histHtml = hist.length ? `
        <div class="hyp-hist">
          <div class="hyp-subhd">최근 상태 변화 이력</div>
          <ul class="hyp-hist-list">
            ${hist.map(x => `<li><span class="tnum muted">${esc(x.date || '')}</span> <span class="chip">${esc(x.status || '')}</span>${x.tier === 'B' ? ' <span class="chip hyp-tier-b">반박</span>' : x.tier === 'A' ? ' <span class="chip">참고</span>' : ''} <span>${esc(x.note || '')}</span></li>`).join('')}
          </ul>
        </div>` : '';
      return `
        <details class="hyp-item ${st && st.tier === 'B' ? 'has-rebuttal' : ''}">
          <summary class="hyp-sum">
            <span class="hyp-sum-main">
              <b class="hyp-id">${esc(h.id)}</b>
              ${h.layer ? `<span class="hyp-layer">${esc(h.layer)}</span>` : ''}
              <span class="hyp-title">${esc(h.title)}</span>
            </span>
            <span class="hyp-sum-meta">
              <span class="chip">${esc(h.status || '유지')}</span>
              ${renderStressTag(st)}
              ${h.alert ? '<span class="alert">[경보]</span>' : ''}
            </span>
          </summary>
          <div class="hyp-body">
            ${h.statement ? `<div class="hyp-kv"><span class="hyp-k">핵심 전제</span><span>${esc(h.statement)}</span></div>` : ''}
            ${h.kill ? `<div class="hyp-kv"><span class="hyp-k">깨짐 조건</span><span class="muted">${esc(h.kill)}</span></div>` : ''}
            ${!st && h.note ? `<div class="hyp-kv"><span class="hyp-k">최신 근거</span><span>${esc(h.note)}</span></div>` : ''}
            ${stressBlock}
            ${histHtml}
          </div>
        </details>`;
    }).join('');
    const archiveHypHtml = archivedHyps.length ? archivedHyps.map(a => {
      const hist = [...(a.history || [])].reverse().slice(0, 5);
      return `
        <details class="hyp-item is-archived">
          <summary class="hyp-sum">
            <span class="hyp-sum-main">
              <b class="hyp-id">${esc(a.id)}</b>
              ${a.layer ? `<span class="hyp-layer">${esc(a.layer)}</span>` : ''}
              <span class="hyp-title">${esc(a.title)}</span>
            </span>
            <span class="hyp-sum-meta">
              <span class="chip tnum">폐기 · ${esc(a.archived_at || a.asof || '')}</span>
              ${a.replaced_by ? `<span class="chip">교체 → ${esc(a.replaced_by)}</span>` : ''}
            </span>
          </summary>
          <div class="hyp-body">
            <div class="hyp-kv"><span class="hyp-k">훼손 사유</span><span class="rebut-trigger">${esc(a.why_broken || a.note || '')}</span></div>
            ${a.statement ? `<div class="hyp-kv"><span class="hyp-k">기존 전제</span><span class="muted">${esc(a.statement)}</span></div>` : ''}
            ${a.kill ? `<div class="hyp-kv"><span class="hyp-k">깨짐 조건</span><span class="muted">${esc(a.kill)}</span></div>` : ''}
            ${hist.length ? `<div class="hyp-hist"><div class="hyp-subhd">폐기 전 이력</div><ul class="hyp-hist-list">${hist.map(x => `<li><span class="tnum muted">${esc(x.date || '')}</span> <span class="chip">${esc(x.status || '')}</span> <span>${esc(x.note || '')}</span></li>`).join('')}</ul></div>` : ''}
          </div>
        </details>`;
    }).join('') : '<p class="muted small">아직 폐기·교체된 가설 이력이 없어요.</p>';

    return `
      <details class="fold" id="${esc(foldId)}" data-ledger-fold>
        <summary>가설 장부 — 활성 ${activeHyps.length}건 · 훼손·교체 이력 ${archivedHyps.length}건 (눌러서 각 가설 이력·반박 확인)</summary>
        <div class="ledger-tabs" role="tablist">
          <button type="button" class="ledger-tab active" data-ltab="active">활성 가설 (${activeHyps.length})</button>
          <button type="button" class="ledger-tab" data-ltab="archive">훼손 · 교체 이력 (${archivedHyps.length})</button>
        </div>
        <div class="ledger-panel active" data-lpanel="active">${activeHypHtml}</div>
        <div class="ledger-panel" data-lpanel="archive">${archiveHypHtml}</div>
      </details>`;
  }

  function buildAuditAccordionHtml(A) {
    if (!A || !Array.isArray(A.checks) || !A.checks.length) return '';
    return `
      <details class="fold"><summary>4단계 AI 분업 및 독립 감사 요약표 — ${A.passed ? '통과' : '불합격'}</summary>
        <div class="checks">${A.checks.map(c => U.toneChip(c.name, c.ok ? 'up' : 'down')).join('')}</div>
        ${Array.isArray(A.summary_table) && A.summary_table.length ? `
          <div class="table-scroll"><table class="simple"><thead><tr><th>단계</th><th>담당</th><th>결과</th><th>특이사항</th></tr></thead><tbody>
          ${A.summary_table.map(r => `<tr><td><b>${esc(r.stage)}</b></td><td>${esc(r.model)}</td><td>${esc(r.result)}</td><td class="muted">${esc(r.note)}</td></tr>`).join('')}
          </tbody></table></div>` : ''}
      </details>`;
  }

  function fmtCheckRule(chk) {
    if (!chk || typeof chk !== 'object') return '';
    const opMap = { '>=': '이상 (≥)', '<=': '이하 (≤)', '>ma200': '200일선 위', '<ma200': '200일선 아래' };
    const opLbl = opMap[String(chk.op || '').toLowerCase()] || chk.op || '';
    const tgt = (chk.target !== undefined && chk.target !== null) ? `${chk.target} ` : '';
    const typeLbl = chk.type === 'macro' ? '매크로' : '종가';
    return `${typeLbl} ${tgt}${opLbl}`.trim();
  }

  // ================= 오늘의 리포트 (v2.2 story_blocks + 과거 데일리 아카이브 선택) =================
  function renderDaily(root, state) {
    const F = S.FACTS_STATIC, NE = S.NEON, lines = state.lines;
    const dArchive = S.DAILY_ARCHIVE || { dates: [], reports: {} };
    const dDates = dArchive.dates || [];
    const latestDailyAsof = dDates.length ? (dDates[0].asof || dDates[0]) : (F.market_date || '');
    if (!state.selectedDaily || (dDates.length && !dDates.some(d => (d.asof || d) === state.selectedDaily))) {
      state.selectedDaily = latestDailyAsof;
    }
    const archivedRec = state.selectedDaily && dArchive.reports?.[state.selectedDaily];
    const isPastDaily = Boolean(latestDailyAsof && state.selectedDaily && state.selectedDaily !== latestDailyAsof);

    const N = (archivedRec && archivedRec.narr) ? archivedRec.narr : S.NARR;
    const reportDate = (archivedRec && archivedRec.report_date) ? archivedRec.report_date : F.date;
    const marketDate = (archivedRec && archivedRec.asof) ? archivedRec.asof : F.market_date;
    const rawInflection = (archivedRec && archivedRec.macro_inflection) ? archivedRec.macro_inflection : F.macro.inflection;
    const rawSignals = (archivedRec && Array.isArray(archivedRec.signals) && archivedRec.signals.length) ? archivedRec.signals : F.signals;
    const A = (archivedRec && archivedRec.audit && Array.isArray(archivedRec.audit.checks)) ? archivedRec.audit : S.AUDIT;

    const funnel = E.runFunnel(lines);
    const mac = E.macro();
    const inflection = state.demoCalm ? false : !!rawInflection?.triggered;
    const signals = state.demoCalm ? rawSignals.map(s => ({ ...s, light: 'green' })) : rawSignals;
    const dataTag = S.IS_REAL_MIGRATED ? 'v2.2 실데이터 탑다운 리포트' : '샘플 데이터';

    const dailyPickerHtml = dDates.length ? `
      <div class="weekly-bar">
        <div class="weekly-bar-left">
          <span class="ch-kicker" style="margin:0">DAILY ARCHIVE</span>
          <span class="muted small">발행된 데일리 (${dDates.length}건)</span>
          ${isPastDaily ? `<span class="chip">과거판 열람 중</span><button type="button" class="btn xs" id="btnLatestDaily">최신판으로</button>` : ''}
        </div>
        <label class="weekly-pick-wrap">
          <span class="muted small">날짜 선택</span>
          <select id="dailyPicker" class="weekly-select">
            ${dDates.map((d, idx) => {
              const asof = d.asof || d;
              const lbl = (d.label || `${asof} 마감`) + (idx === 0 ? ' (최신)' : '');
              return `<option value="${esc(asof)}" ${asof === state.selectedDaily ? 'selected' : ''}>${esc(lbl)}</option>`;
            }).join('')}
          </select>
        </label>
      </div>` : '';

    // 내러티브 훼손 · 가설 교체 배너 (Tier C 발생 시에만 핵심 요약 직하단에 표시)
    const ledgerData = S.LEDGER || { active: [], archive: [], today_pivots: [] };
    const pivotItems = [];
    if (N.thesis?.narrative_pivot?.triggered) {
      pivotItems.push(N.thesis.narrative_pivot);
    }
    (ledgerData.today_pivots || []).forEach(p => {
      if (!pivotItems.some(x => x.archived_id === p.archived_id)) pivotItems.push(p);
    });
    const pivotBannerHtml = pivotItems.length ? pivotItems.map(p => `
      <aside class="pivot-banner">
        <div class="pivot-head">
          <span class="pivot-kicker">[내러티브 훼손 · 가설 교체]</span>
          ${p.date ? `<span class="chip tnum">${esc(p.date)}</span>` : ''}
        </div>
        <dl class="rebut-dl">
          <div><dt>폐기된 가설</dt><dd><b>${esc(p.archived_id || '')}</b> ${esc(p.archived_title || '')}</dd></div>
          <div><dt>반박 불가 사유</dt><dd>${richText(p.why_broken || '', lines)}</dd></div>
          ${p.new_id ? `<div><dt>새 교체 가설</dt><dd><b>${esc(p.new_id)}</b> ${esc(p.new_title || '')}${p.new_statement ? ` — ${richText(p.new_statement, lines)}` : ''}</dd></div>` : ''}
        </dl>
      </aside>`).join('') : '';

    // [진행 중인 핵심 시나리오 & 어제 주장 채점판] — 도입부 직하단 FT 요약 블록
    const thesisBoardHtml = buildThesisBoardHtml(ledgerData, lines, { mode: 'daily' });

    // '어제 한 말, 오늘 시장의 답'(최대 3줄) + 자료 정정은 부록 접힘으로 (2026-12-12)
    const deltaCfy = (N.thesis && N.thesis.changed_from_yesterday) || {};
    const deltaItems = Array.isArray(deltaCfy.items) ? deltaCfy.items : [];
    const housekeeping = Array.isArray(deltaCfy.housekeeping) ? deltaCfy.housekeeping : [];

    const thesisHtml = `
      <header class="paper-head">
        <div class="paper-kicker tnum">CURVE REPORT · ${esc(reportDate)} · 미국장 ${esc(marketDate)} 마감 기준 · ${dataTag}${N.writer_model ? ` · 집필 ${esc(String(N.writer_model).toUpperCase())}` : ''}</div>
        <h1 class="paper-title">${esc(N.thesis.headline)}</h1>
        ${headlineBulletsHtml(N.thesis.headline_bullets, lines, 'fn-')}
        <div class="paper-lead">${paras(N.thesis.summary, lines)}</div>
        ${deltaItems.length ? `
        <div class="delta-box">
          <div class="delta-title">${esc(deltaCfy.label || '어제 한 말, 오늘 시장의 답')}</div>
          <ul>${deltaItems.map(it => `<li>${richText(it, lines)}</li>`).join('')}</ul>
        </div>` : ''}
      </header>
      ${pivotBannerHtml}
      ${thesisBoardHtml}
      <details class="macro-box ${inflection ? 'is-inflection' : ''}" ${inflection ? 'open' : ''}>
        <summary><i class="sdot ${inflection ? 'sdot-warn' : 'sdot-up'}"></i>${inflection ? '변곡점 감지 — 거시 지표 상세 자동 펼침' : '평시 모드 — 거시 지표 상세 (눌러서 펼치기)'}</summary>
        ${inflection ? `<div class="checks">${(rawInflection?.reasons || []).map(r => U.toneChip(r, 'warn')).join('')}</div>${paras(N.macro_box, lines)}` : '<p class="muted small">오늘은 큰 거시 변곡점이 없어요. 위 핵심 요약과 상단 신호등만 확인하면 충분해요.</p>'}
        ${U.macroCards(mac.cards)}
      </details>`;

    // 본문 story_blocks 순차 렌더링
    // 주장 사슬 자료(상대 성과·금리 민감도)는 그날 보관본 값을 먼저, 없으면 오늘 자료(같은 날일 때만)
    const vdata = (archivedRec && archivedRec.visual_data) ? archivedRec.visual_data
      : (marketDate === F.market_date ? { rel_perf: F.rel_perf, ratesens: F.ratesens } : null);
    const storyHtml = (N.story_blocks || []).map(b => renderBlock(b, { lines, funnel, vdata, asof: marketDate })).join('');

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

    // 부록 · 출처 각주 & 접힘 자료 (2탭 가설 장부: 활성 가설 / 훼손·교체 이력)
    const pr = E.predictions();
    const rateText = pr.rate === null ? '-' : `${pr.rate.toFixed(0)}%`;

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
        ${housekeeping.length ? `<details class="fold"><summary>기록 정정 ${housekeeping.length}건 (숫자·평단·좌표 다시 읽기)</summary>
          <ul class="closing-list">${housekeeping.map(h => `<li>${richText(h, lines)}</li>`).join('')}</ul>
        </details>` : ''}
        ${buildLedgerAccordionHtml(ledgerData, NE, 'foldLedger')}
        <details class="fold"><summary>새 얼굴 발굴</summary>
          ${NE.new_faces.map(n => `<div class="face"><b>${n.ticker}</b> <span class="muted">${esc(n.name)}</span><p>${esc(n.text)}</p></div>`).join('')}
        </details>
        <details class="fold"><summary>닮은 과거 국면 (20거래일 이상 기준)</summary>
          ${NE.similar_regimes.map(r => `<div class="face"><b>${esc(r.period)}</b> <span class="chip tnum">${r.days}거래일</span><p>${esc(r.text)}</p></div>`).join('')}
        </details>
        <details class="fold"><summary>예측 채점표 — 적중률 ${rateText} ${pr.smallSample ? '(표본 부족 · 참고용)' : ''}</summary>
          <p class="muted small">채점 완료 ${pr.graded}건 중 ${pr.hit}건 적중이에요${pr.whipsaw ? `(휩쏘 방어 ${pr.whipsaw}건 포함)` : ''}.${pr.brier != null ? ` Brier ${pr.brier.toFixed(2)}(0에 가까울수록 확률이 정직해요).` : ''} 채점은 종가로만 기계가 해요.${pr.smallSample ? ' 20건이 쌓이기 전까지는 참고용으로만 봐요.' : ''}</p>
          <div class="table-scroll"><table class="simple"><thead><tr><th>종목</th><th>예측</th><th>확률</th><th>만기</th><th>결과</th></tr></thead><tbody>
          ${pr.list.map(p => `<tr${p.scored ? '' : ' class="muted"'}><td><b>${esc(p.ticker)}</b></td><td>${esc(p.claim)}${p.ruleText ? ` <small class="muted">(${esc(p.ruleText)})</small>` : ''}${p.memo ? `<br><small class="muted">${esc(p.memo)}</small>` : ''}</td><td class="tnum">${p.prob != null ? p.prob + '%' : '-'}</td><td class="tnum">${p.expires}</td><td><span class="res ${/적중|휩쏘/.test(p.result) ? 'up' : /오답|틀림/.test(p.result) ? 'down' : ''}">${p.result}</span>${p.live ? `<br><small class="muted">${p.live}</small>` : ''}</td></tr>`).join('')}
          </tbody></table></div>
        </details>
        ${buildAuditAccordionHtml(A)}
      </section>`;

    const atlasHtml = U.macroAtlasBoard(F.macro_atlas);
    const qTopBadgeHtml = buildQuarterlyTopBadgeHtml();

    root.innerHTML = `
      <div class="report-shell">
        <div class="sticky-signal">${U.signalBar(signals, N.headline_reminder)}</div>
        ${qTopBadgeHtml}
        ${dailyPickerHtml}
        <article class="paper">
          ${(archivedRec && archivedRec.audit && archivedRec.audit.override) ? `<div class="callout redteam" style="margin-bottom:16px"><b>검사 무시 발행</b> — 이 리포트는 Python 검사를 통과하지 못했지만 사용자 지시로 발행했어요. 사유: ${esc(archivedRec.audit.override.reason || '')}</div>` : ''}
          ${thesisHtml}
          ${atlasHtml}
          <div class="story-flow">${storyHtml}</div>
          ${ch4Html}
          ${ch5Html}
          ${appendixHtml}
        </article>
        <p class="disclaimer">이 리포트는 매매 권유가 아니에요. 모든 판단과 책임은 본인에게 있어요.</p>
      </div>`;

    const dailyPicker = root.querySelector('#dailyPicker');
    if (dailyPicker) {
      dailyPicker.addEventListener('change', async (e) => {
        const picked = e.target.value;
        state.selectedDaily = picked;
        if (!dArchive.reports?.[picked]) {
          try {
            const resp = await fetch(`../data/daily/${encodeURIComponent(picked)}.json`);
            if (resp.ok) {
              dArchive.reports = dArchive.reports || {};
              dArchive.reports[picked] = await resp.json();
            }
          } catch (_) { /* 정적 오프라인 환경에서는 번들 데이터 폴백 */ }
        }
        renderDaily(root, state);
        window.CR_APP?.resetTabScroll?.('daily');
      });
    }
    const btnLatestDaily = root.querySelector('#btnLatestDaily');
    if (btnLatestDaily) {
      btnLatestDaily.addEventListener('click', () => {
        state.selectedDaily = latestDailyAsof;
        renderDaily(root, state);
        window.CR_APP?.resetTabScroll?.('daily');
      });
    }

    root.querySelectorAll('[data-fn]').forEach(a => a.addEventListener('click', (e) => {
      e.preventDefault();
      const fold = document.getElementById('foldCitations');
      if (fold) fold.open = true;
      const target = document.getElementById('fn-' + a.dataset.fn);
      if (target) target.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }));

    root.querySelectorAll('.ledger-tab').forEach(btn => btn.addEventListener('click', () => {
      const target = btn.dataset.ltab;
      const box = btn.closest('#foldLedger');
      if (!box) return;
      box.querySelectorAll('.ledger-tab').forEach(b => b.classList.toggle('active', b === btn));
      box.querySelectorAll('.ledger-panel').forEach(p => p.classList.toggle('active', p.dataset.lpanel === target));
    }));

    root.querySelectorAll('[data-goto-tab]').forEach(btn => btn.addEventListener('click', () => {
      window.CR_APP?.showTab?.(btn.dataset.gotoTab);
    }));

    U.bindMacroAtlas(root, F.macro_atlas);
    U.mountMiniCharts(root);
    U.mountInlineCharts(root, lines);
  }

  // ================= 주간 리포트 (v2.2 3막 story_blocks + 주차 선택) =================
  function renderWeekly(root, state) {
    const lines = state.lines;
    const funnel = E.runFunnel(lines);
    const pr = E.predictions();
    const archive = S.WEEKLY_ARCHIVE || { dates: [], reports: {} };
    const dates = archive.dates || [];

    // 선택된 주차 결정 (기본 최신 주차)
    const latestAsof = dates.length ? (dates[0].asof || dates[0]) : (S.WEEKLY?.asof || '');
    if (!state.selectedWeek || (dates.length && !archive.reports?.[state.selectedWeek])) {
      state.selectedWeek = latestAsof;
    }
    const W = (state.selectedWeek && archive.reports?.[state.selectedWeek]) || S.WEEKLY || {};
    const hasV22 = Array.isArray(W.story_blocks) && W.story_blocks.length > 0;

    const pickerHtml = dates.length ? `
      <div class="weekly-bar">
        <div class="weekly-bar-left">
          <span class="ch-kicker" style="margin:0">WEEKLY ARCHIVE</span>
          <span class="muted small">발행된 주간판 (${dates.length}건)</span>
        </div>
        <label class="weekly-pick-wrap">
          <span class="muted small">주차 선택</span>
          <select id="weeklyPicker" class="weekly-select">
            ${dates.map(d => {
              const asof = d.asof || d;
              const lbl = d.label || `${asof} 주간판`;
              return `<option value="${esc(asof)}" ${asof === state.selectedWeek ? 'selected' : ''}>${esc(lbl)}</option>`;
            }).join('')}
          </select>
        </label>
      </div>` : '';

    const watch = lines.map(l => ({ l, j: E.judgeLine(l) }))
      .filter(x => x.j.distance_pct !== undefined)
      .sort((a, b) => Math.abs(a.j.distance_pct) - Math.abs(b.j.distance_pct)).slice(0, 6);

    if (!hasV22) {
      // 레거시 주간판 폴백
      const NE = S.NEON;
      const LT = { green: '양호', yellow: '주의', red: '경고' };
      const dotOf = (c) => c === 'green' ? 'sdot-up' : c === 'yellow' ? 'sdot-warn' : 'sdot-down';
      root.innerHTML = `
        <div class="report-shell">
          ${pickerHtml}
          <article class="paper">
            <header class="paper-head">
              <div class="paper-kicker tnum">WEEKLY REVIEW · ${esc(W.week || '')}</div>
              <h1 class="paper-title">${esc(W.one_line || '')}</h1>
            </header>
            <section class="chapter">
              <div class="ch-kicker">01</div>
              <h2>4단계 사슬, 이번 주 변화</h2>
              <div class="chain">${(W.chain_change || []).map(c => `<div class="chain-item"><b>${c.label}</b><div class="chain-st"><i class="sdot ${dotOf(c.from)}"></i><small>${LT[c.from]}</small> → <i class="sdot ${dotOf(c.to)}"></i><small>${LT[c.to]}</small></div><p>${esc(c.text)}</p></div>`).join('')}</div>
            </section>
            <section class="chapter">
              <div class="ch-kicker">02</div>
              <h2>가설 장부 주간 정리</h2>
              <div class="table-scroll"><table class="simple"><tbody>${(NE?.hypotheses || []).map(h => `<tr><td><b>${h.id}</b> ${esc(h.title)}</td><td><span class="chip">${h.state}</span></td></tr>`).join('')}</tbody></table></div>
            </section>
          </article>
          <p class="disclaimer">이 리포트는 매매 권유가 아니에요. 모든 판단과 책임은 본인에게 있어요.</p>
        </div>`;
      const oldPicker = root.querySelector('#weeklyPicker');
      if (oldPicker) {
        oldPicker.addEventListener('change', (e) => {
          state.selectedWeek = e.target.value;
          renderWeekly(root, state);
          window.CR_APP?.resetTabScroll?.('weekly');
        });
      }
      return;
    }

    const wAtlas = W.macro_atlas || S.FACTS_STATIC.macro_atlas;
    const atlasHtml = U.macroAtlasBoard(wAtlas, { mode: 'weekly' });
    const ledgerData = S.LEDGER || { theses: [], active: [], archive: [], archived_theses: [], weekly_predictions: [] };
    const weeklyThesisBoardHtml = buildThesisBoardHtml(ledgerData, lines, { mode: 'weekly' });
    const storyHtml = W.story_blocks.map(b => renderBlock(b, { lines, funnel, atlas: wAtlas, mode: 'weekly', fnPrefix: 'wfn-', vdata: W.visual_data || { rel_perf: S.FACTS_STATIC.rel_perf, ratesens: S.FACTS_STATIC.ratesens } })).join('');
    const th = W.thesis || {};
    const pv = th.narrative_pivot;
    const pivotHtml = pv && pv.triggered ? `
      <aside class="pivot-banner">
        <div class="pivot-head">
          <span class="pivot-kicker">[주간 내러티브 훼손 · 시나리오 교체]</span>
          ${pv.date ? `<span class="chip tnum">${esc(pv.date)}</span>` : ''}
        </div>
        <dl class="rebut-dl">
          <div><dt>철회 시나리오</dt><dd><b>${esc(pv.archived_id || '')}</b> ${esc(pv.archived_title || '')}</dd></div>
          <div><dt>반박 불가 사유</dt><dd>${richText(pv.why_broken || '', lines, 'wfn-')}</dd></div>
          ${pv.new_id ? `<div><dt>새 시나리오</dt><dd><b>${esc(pv.new_id)}</b> ${esc(pv.new_title || '')}</dd></div>` : ''}
        </dl>
      </aside>` : '';

    // 주간 예측 2단 구분: [지난주 예측 채점 결과(누적 적중률 포함)] + [다음 주 채점용 신규 핵심 예측]
    const allLedgerWpreds = ledgerData.weekly_predictions || [];
    const gradedWpreds = allLedgerWpreds.filter(p => {
      const st = p.status || p.result || '';
      return st === '적중' || st === '오답' || st === '조기 오답';
    });
    const wpSc = ledgerData.weekly_prediction_scorecard || {
      graded: gradedWpreds.length,
      hit: gradedWpreds.filter(p => (p.status || p.result) === '적중').length,
      miss: gradedWpreds.filter(p => (p.status || p.result) === '오답').length,
      early_miss: gradedWpreds.filter(p => (p.status || p.result) === '조기 오답').length,
      hit_rate_pct: gradedWpreds.length ? Math.round((gradedWpreds.filter(p => (p.status || p.result) === '적중').length / gradedWpreds.length) * 1000) / 10 : null,
      small_sample: gradedWpreds.length < 20,
    };
    const wPreds = W.weekly_predictions || [];
    const wpRateTxt = wpSc.hit_rate_pct === null || wpSc.hit_rate_pct === undefined ? '-' : `${wpSc.hit_rate_pct}%`;

    const gradedPredHtml = `
      <div class="wpred-block">
        <div class="wpred-subhd">
          <span>지난주 예측 채점 결과</span>
          <span class="chip tnum">누적 적중률 ${wpRateTxt} (${wpSc.hit || 0}/${wpSc.graded || 0}건${wpSc.early_miss ? ` · 조기오답 ${wpSc.early_miss}` : ''})${wpSc.small_sample !== false ? ' · 표본 부족(참고용)' : ''}</span>
        </div>
        ${gradedWpreds.length ? `
          <div class="table-scroll">
            <table class="simple">
              <thead><tr><th>종목/지표</th><th>예측 내용 및 기준선</th><th>실제값</th><th>확률</th><th>마감일</th><th>채점</th></tr></thead>
              <tbody>
                ${gradedWpreds.slice(0, 10).map(p => {
                  const sym = p.target_symbol || p.ticker || '';
                  const st = p.status || p.result || '진행 중';
                  const ruleTxt = fmtCheckRule(p.check);
                  const actTxt = (p.actual_value !== undefined && p.actual_value !== null) ? String(p.actual_value) : '-';
                  return `
                    <tr>
                      <td><b class="${S.BARS?.[sym] ? 'tk-link' : ''}" ${S.BARS?.[sym] ? `data-chart="${esc(sym)}"` : ''}>${esc(sym)}</b></td>
                      <td>${esc(p.claim)}${ruleTxt ? `<br><small class="muted">${esc(ruleTxt)}</small>` : ''}${p.grade_note ? `<br><small class="muted">${esc(p.grade_note)}</small>` : ''}</td>
                      <td class="tnum">${esc(actTxt)}</td>
                      <td class="tnum">${p.prob}%</td>
                      <td class="tnum">${esc(p.deadline || p.expires || '')}</td>
                      <td class="verdict-cell">${U.toneChip(st, GRADE_TONE[st] || 'neutral')}</td>
                    </tr>`;
                }).join('')}
              </tbody>
            </table>
          </div>` : `<p class="muted small" style="margin:6px 0 0">아직 마감일이 지난 자동 채점 완료 주간 예측이 없어요. 다음 주 금요일 종가 기준으로 자동 채점돼 여기 누적돼요.</p>`}
      </div>`;

    const nextPredHtml = wPreds.length ? `
      <div class="wpred-block">
        <div class="wpred-subhd">
          <span>다음 주 채점용 신규 핵심 예측</span>
          <span class="muted small">자동 채점 기준선 · 만기 45일 이내 · 확률 50~95%</span>
        </div>
        <div class="table-scroll">
          <table class="simple">
            <thead><tr><th>종목/지표</th><th>예측 내용 및 기준선</th><th>확률</th><th>만기</th><th>상태</th></tr></thead>
            <tbody>
              ${wPreds.map(p => {
                const sym = p.target_symbol || p.ticker || '';
                const st = p.status || p.result || '진행 중';
                const ruleTxt = fmtCheckRule(p.check);
                return `
                  <tr>
                    <td><b class="${S.BARS?.[sym] ? 'tk-link' : ''}" ${S.BARS?.[sym] ? `data-chart="${esc(sym)}"` : ''}>${esc(sym)}</b></td>
                    <td>${esc(p.claim)}${ruleTxt ? `<br><small class="muted">자동 채점 조건: ${esc(ruleTxt)}</small>` : ''}${p.basis ? `<br><small class="muted">${esc(p.basis)}</small>` : ''}</td>
                    <td class="tnum">${p.prob}%</td>
                    <td class="tnum">${esc(p.deadline || p.expires || '')}</td>
                    <td class="verdict-cell">${U.toneChip(st, GRADE_TONE[st] || 'neutral')}</td>
                  </tr>`;
              }).join('')}
            </tbody>
          </table>
        </div>
      </div>` : '';

    const predHtml = (gradedWpreds.length || wPreds.length) ? `
      <section class="chapter">
        <div class="ch-kicker">WEEKLY PREDICTIONS &amp; SCORECARD</div>
        <h2>주간 예측 채점 및 다음 주 핵심 예측</h2>
        ${gradedPredHtml}
        ${nextPredHtml}
      </section>` : '';

    const watchHtml = `
      <section class="chapter">
        <div class="ch-kicker">MY CHART WATCHLIST</div>
        <h2>다음 주 감시선 <small>현재가와 가장 가까운 내 차트 박스·기준선 (lines.json 자동 연동)</small></h2>
        ${watch.length ? watch.map(x => `
          <div class="srow">
            <b class="tk-link" data-chart="${esc(x.l.ticker)}">${esc(x.l.ticker)}</b>
            ${U.roleTag(x.l.role)}
            ${x.l.thesis_id ? `<span class="chip">${esc(x.l.thesis_id)}</span>` : ''}
            <span class="muted">${esc(x.l.note || '(각주 없음)')}</span>
            ${U.toneChip(x.j.status, x.j.tone)}
            <small class="muted tnum">거리 ${E.fmtPct(x.j.distance_pct)}</small>
          </div>`).join('') : '<p class="muted">감시할 선이 없어요.</p>'}
      </section>`;

    // 운영·관찰 개선 제안: 내용이 있을 때만 <details> 접힘 아코디언으로 표시 (비어 있으면 생략)
    const cleanProposals = (W.proposals || []).map(p => String(p || '').trim()).filter(Boolean);
    const proposalsFoldHtml = cleanProposals.length ? `
      <details class="fold">
        <summary>운영 · 관찰 개선 제안 (${cleanProposals.length}건 · 코드·포트폴리오·선 임의 수정 없이 아이디어만 기록)</summary>
        <ul class="closing-list" style="margin:4px 0 0">${cleanProposals.map(p => `<li>${richText(p, lines, 'wfn-')}</li>`).join('')}</ul>
      </details>` : '';

    const top15Rows = Array.isArray(W.top15_4w) ? W.top15_4w : (Array.isArray(W.blindspot_top15_4w) ? W.blindspot_top15_4w : []);
    const top15FoldHtml = top15Rows.length ? `
      <details class="fold" id="foldWeeklyTop15">
        <summary>시총 상위 15의 4주 (${top15Rows.length}종 · 코드 집계)</summary>
        <div class="table-scroll">
          <table class="simple top15-table">
            <thead>
              <tr>
                <th class="r">#</th>
                <th>종목</th>
                <th class="r">시총($B)</th>
                <th class="r">4주 SPY 대비</th>
                <th>우리 목록</th>
                <th>막는 필터</th>
              </tr>
            </thead>
            <tbody>
              ${top15Rows.map((r, idx) => {
                const ex = r.ex_spy_1m ?? r.ex_spy_4w;
                const exNum = Number(ex);
                const exTxt = (ex === null || ex === undefined || Number.isNaN(exNum)) ? '—' : `${exNum >= 0 ? '+' : ''}${exNum.toFixed(1)}%p`;
                const exCls = !Number.isNaN(exNum) ? (exNum >= 0 ? 'up' : 'down') : '';
                const il = Array.isArray(r.in_lists) && r.in_lists.length ? r.in_lists.join(', ') : '없음';
                const blk = Array.isArray(r.blocked_by) && r.blocked_by.length ? r.blocked_by.join(' · ') : '통과';
                const mcapTxt = r.mcap_bn !== null && r.mcap_bn !== undefined ? Number(r.mcap_bn).toLocaleString('en-US', { maximumFractionDigits: 1 }) : '—';
                return `<tr>
                  <td class="r tnum muted">${idx + 1}</td>
                  <td class="tnum"><b class="tk-link" data-chart="${esc(r.ticker || '')}">${esc(r.ticker || '')}</b></td>
                  <td class="r tnum">${mcapTxt}</td>
                  <td class="r tnum ${exCls}"><b>${exTxt}</b></td>
                  <td class="small">${esc(il)}</td>
                  <td class="small muted">${esc(blk)}</td>
                </tr>`;
              }).join('')}
            </tbody>
          </table>
        </div>
      </details>` : '';

    const weeklyAuditHtml = buildAuditAccordionHtml(W.audit);
    const weeklyLedgerHtml = buildLedgerAccordionHtml(ledgerData, S.NEON, 'foldWeeklyLedger');

    const weeklyAppendixHtml = `
      <section class="chapter appendix">
        <div class="ch-kicker">APPENDIX</div>
        <h2>출처 각주 및 참고 자료</h2>
        ${(W.citations || []).length ? `
          <details class="fold" id="foldWeeklyCitations" open>
            <summary>주간 딥리서치 출처 (${W.citations.length}건 · 무료 기관 원문 &amp; Tier 1 확인)</summary>
            <ol class="citations">
              ${W.citations.map(c => `<li id="wfn-${c.id}"><span class="chip">Tier ${c.tier || 1}</span> <b>${esc(c.source)}</b> — ${esc(c.title)} <span class="muted small tnum">(${esc(c.date || '')})</span></li>`).join('')}
            </ol>
          </details>` : ''}
        ${top15FoldHtml}
        ${weeklyLedgerHtml}
        ${weeklyAuditHtml}
        ${proposalsFoldHtml}
      </section>`;

    const qTopBadgeHtml = buildQuarterlyTopBadgeHtml();
    root.innerHTML = `
      <div class="report-shell">
        ${qTopBadgeHtml}
        ${pickerHtml}
        <article class="paper">
          <header class="paper-head">
            <div class="paper-kicker tnum">CURVE REPORT WEEKLY · ${esc(W.week_label || W.asof || '')}${W.writer_model ? ` · 집필 ${esc(String(W.writer_model).toUpperCase())}` : ''}</div>
            <h1 class="paper-title">${esc(th.headline || '')}</h1>
            ${headlineBulletsHtml(th.headline_bullets, lines, 'wfn-')}
            <div class="paper-lead">${paras(th.summary || [], lines, 'wfn-')}</div>
            ${th.score_summary ? `
              <div class="delta-box">
                <div class="delta-title">이번 주 논리 · 주장 채점 요약</div>
                <p style="margin:0;font-size:13.8px;line-height:1.7">${richText(th.score_summary, lines, 'wfn-')}</p>
              </div>` : ''}
          </header>
          ${pivotHtml}
          ${atlasHtml}
          ${weeklyThesisBoardHtml}
          <div class="story-flow">${storyHtml}</div>
          ${predHtml}
          ${watchHtml}
          ${weeklyAppendixHtml}
        </article>
        <p class="disclaimer">이 리포트는 매매 권유가 아니에요. 매매·손절선·차트 박스 결정과 책임은 본인에게 있어요.</p>
      </div>`;

    const picker = root.querySelector('#weeklyPicker');
    if (picker) {
      picker.addEventListener('change', (e) => {
        state.selectedWeek = e.target.value;
        renderWeekly(root, state);
        window.CR_APP?.resetTabScroll?.('weekly');
      });
    }
    root.querySelectorAll('[data-fn]').forEach(a => a.addEventListener('click', (e) => {
      e.preventDefault();
      const fold = root.querySelector('#foldWeeklyCitations');
      if (fold) fold.open = true;
      const target = document.getElementById('wfn-' + a.dataset.fn);
      if (target) target.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }));
    root.querySelectorAll('.ledger-tab').forEach(btn => btn.addEventListener('click', () => {
      const target = btn.dataset.ltab;
      const box = btn.closest('[data-ledger-fold]');
      if (!box) return;
      box.querySelectorAll('.ledger-tab').forEach(b => b.classList.toggle('active', b === btn));
      box.querySelectorAll('.ledger-panel').forEach(p => p.classList.toggle('active', p.dataset.lpanel === target));
    }));

    root.querySelectorAll('[data-goto-tab]').forEach(btn => btn.addEventListener('click', () => {
      window.CR_APP?.showTab?.(btn.dataset.gotoTab);
    }));

    U.bindMacroAtlas(root, wAtlas);
    U.mountMiniCharts(root);
    U.mountInlineCharts(root, lines);
  }

  // ================= 3단계 데일리·주간 상단 큰 그림 배지 (enabled===true일 때만 표시) =================
  const Q_PATH_LABEL = {
    BASE:   { full: '가장 유력한 길', short: '가장 유력한 길' },
    PIVOT:  { full: '변수 ① · 금리가 꺾이는 길', short: '금리 전환' },
    STRESS: { full: '변수 ② · 신용이 흔들리는 길', short: '신용 경색' },
  };
  const qPathFull = (id) => Q_PATH_LABEL[id]?.full || String(id || '');
  const qPathShort = (id) => Q_PATH_LABEL[id]?.short || String(id || '');
  const fmtQuarterKr = (q) => String(q || '').replace(/^(\d{4})-Q(\d)$/i, '$1 $2분기');

  function buildQuarterlyTopBadgeHtml() {
    const ap = S.ACTIVE_PLAYBOOK;
    if (!ap || ap.enabled !== true) return '';
    const qLabel = fmtQuarterKr(ap.quarter || '');
    const probs = ap.current_probabilities || {};
    const activeId = ap.active_id;
    const rat = ap.rationalization_alert;
    const actAlerts = ap.activation_alerts || [];
    // 사용자 12/12 승인: 데일리 맨 위에는 지금 보는 길의 틀림 신호 근접 + 대비 길의 전환 신호 근접만 올림
    const rawNear = ap.near_trigger_alerts || [];
    const nearAlerts = Array.isArray(ap.daily_top_near_alerts)
      ? ap.daily_top_near_alerts
      : rawNear.filter(a => (a.playbook === activeId && a.kind === 'kill_switch') || (a.playbook !== activeId && a.kind === 'activation_trigger'));

    let alertPart = '';
    if (rat && rat.triggered) {
      alertPart = `<span class="qbadge-alert">${esc(rat.banner || '가격과 서사가 엇갈리고 있어요')}</span>`;
    } else if (actAlerts.length) {
      const a0 = actAlerts[0];
      alertPart = `<span class="qbadge-alert">판이 넘어가는 신호: ${esc(qPathShort(a0.playbook))} 조건 충족</span>`;
    } else if (nearAlerts.length) {
      const n0 = nearAlerts[0];
      const dTxt = n0.distance_display || `${n0.distance_pct > 0 ? '+' : ''}${n0.distance_pct}%`;
      alertPart = `<span class="qbadge-warn">신호 근접: ${esc(qPathShort(n0.playbook))} ${esc(n0.target)} (${esc(dTxt)})</span>`;
    }

    const others = ['BASE', 'PIVOT', 'STRESS'].filter(x => x !== activeId).map(x => `${qPathShort(x)} ${probs[x] ?? '-'}%`).join(' / ');
    const statusPart = activeId
      ? `${esc(qLabel)} 큰 그림 · <b>${esc(qPathShort(activeId))} (${probs[activeId] ?? '-'}%)</b> · ${esc(others)}`
      : `${esc(qLabel)} 큰 그림 · <b>방향 재점검 중</b> (주간판에서 다음 길 결정)`;

    return `
      <div class="q-top-banner ${alertPart ? 'has-alert' : ''}">
        <div class="q-top-banner-main tnum">${alertPart}${alertPart ? '<span class="qbadge-sep">·</span>' : ''}<span>${statusPart}</span></div>
        <button type="button" class="btn xs" data-goto-tab="quarterly">자세히 →</button>
      </div>`;
  }

  // ================= 분기 전망 (v2.2 Quarterly Outlook — 저널 에디션) =================
  const Q_STATE_META = {
    ACTIVE:    { label: '지금 보는 길', cls: 'qs-active' },
    STANDBY:   { label: '대비',        cls: 'qs-standby' },
    ALERT:     { label: '경계',        cls: 'qs-alert' },
    SUSPENDED: { label: '접은 길',     cls: 'qs-suspended' },
    HOLD:      { label: '방향 재점검', cls: 'qs-hold' },
  };

  function buildProbTrendSvg(history, events) {
    if (!Array.isArray(history) || history.length < 2) return '';
    const W = 680, H = 150, padL = 34, padR = 14, padT = 16, padB = 26;
    const plotW = W - padL - padR, plotH = H - padT - padB;
    const n = history.length;
    const xAt = (i) => padL + (n > 1 ? (i / (n - 1)) * plotW : plotW / 2);
    const yAt = (v) => padT + (1 - Math.max(0, Math.min(100, Number(v) || 0)) / 100) * plotH;
    const series = [
      { key: 'BASE',   color: '#1E3A5F', label: qPathShort('BASE') },
      { key: 'PIVOT',  color: '#6B7B8C', label: qPathShort('PIVOT') },
      { key: 'STRESS', color: '#9E5A5A', label: qPathShort('STRESS') },
    ];
    const eventDates = new Set((events || []).map(e => e.date));
    const gridLines = [0, 25, 50, 75, 100].map(v => {
      const y = yAt(v).toFixed(1);
      return `<line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="var(--border)" stroke-dasharray="${v === 50 ? '3 3' : 'none'}" stroke-width="1"/>
        <text x="${padL - 6}" y="${(+y + 3).toFixed(1)}" text-anchor="end" fill="var(--muted)" font-size="10">${v}%</text>`;
    }).join('');
    const paths = series.map(s => {
      const pts = history.map((h, i) => `${xAt(i).toFixed(1)},${yAt(h[s.key]).toFixed(1)}`).join(' ');
      return `<polyline fill="none" stroke="${s.color}" stroke-width="2" points="${pts}"/>`;
    }).join('');
    const dots = history.map((h, i) => {
      const isEv = eventDates.has(h.date);
      const x = xAt(i).toFixed(1);
      const yBase = yAt(h.BASE).toFixed(1);
      const lbl = (i === 0 || i === n - 1 || isEv) ? `<text x="${x}" y="${H - 7}" text-anchor="middle" fill="var(--muted)" font-size="10">${esc(String(h.date || '').slice(5))}</text>` : '';
      const dot = isEv ? `<circle cx="${x}" cy="${yBase}" r="4" fill="#991B1B" stroke="#FFFFFF" stroke-width="1.5"><title>${esc(h.date)} 전환·경보</title></circle>` : '';
      return lbl + dot;
    }).join('');

    return `
      <div class="q-trend-box">
        <div class="q-trend-head">
          <b>시나리오 확률 추이</b>
          <div class="q-trend-legend">
            ${series.map(s => `<span><i style="background:${s.color}"></i>${esc(s.label)}</span>`).join('')}
            ${eventDates.size ? '<span><i style="background:#991B1B"></i>전환·경보</span>' : ''}
          </div>
        </div>
        <svg viewBox="0 0 ${W} ${H}" class="q-trend-svg" role="img" aria-label="시나리오 확률 추이 차트">
          ${gridLines}${paths}${dots}
        </svg>
      </div>`;
  }

  function renderQuarterly(root, state) {
    const lines = state.lines;
    const funnel = E.runFunnel(lines);
    const qArchive = S.QUARTERLY_ARCHIVE || { dates: [], reports: {} };
    const qDates = qArchive.dates || [];
    const latestQ = qDates.length ? (qDates[0].quarter || qDates[0]) : (S.QUARTERLY?.meta?.quarter || '');

    if (!state.selectedQuarter || (qDates.length && !qArchive.reports?.[state.selectedQuarter])) {
      state.selectedQuarter = latestQ;
    }
    const Q = (state.selectedQuarter && qArchive.reports?.[state.selectedQuarter]) || S.QUARTERLY || null;

    if (!Q || !Array.isArray(Q.playbooks)) {
      root.innerHTML = `
        <div class="report-shell">
          <article class="paper">
            <header class="paper-head">
              <div class="paper-kicker">QUARTERLY OUTLOOK</div>
              <h1 class="paper-title">아직 등록된 분기 전망이 없어요</h1>
              <p class="muted">분기 전망이 발행되면 이곳에 세 갈래 시나리오와 심층 분석 본문이 표시돼요.</p>
            </header>
          </article>
        </div>`;
      return;
    }

    const meta = Q.meta || {};
    const ap = S.ACTIVE_PLAYBOOK || null;
    const isCurrentQ = ap && ap.quarter === meta.quarter;
    const linkEnabled = Boolean(isCurrentQ && ap.enabled === true);
    const isDraft = meta.status !== 'published' || !linkEnabled;
    const rtEst = Q.redteam_estimate || {};

    const pickerHtml = qDates.length ? `
      <div class="weekly-bar">
        <div class="weekly-bar-left">
          <span class="ch-kicker" style="margin:0">QUARTERLY OUTLOOK</span>
          <span class="muted small">분기 전망 (${qDates.length}건)</span>
          ${isDraft ? '<span class="chip q-draft-chip">초안 · 연동 꺼짐</span>' : '<span class="chip">데일리·주간 연동 중</span>'}
          ${meta.lock_sha256 ? `<span class="chip tnum" title="기준선 잠금 해시: ${esc(meta.lock_sha256)}">기준선 잠김</span>` : ''}
        </div>
        <label class="weekly-pick-wrap">
          <span class="muted small">분기 선택</span>
          <select id="quarterlyPicker" class="weekly-select">
            ${qDates.map(d => {
              const qk = d.quarter || d;
              const lbl = `${fmtQuarterKr(qk)} (${d.revision || 'v1'}${d.status === 'draft' ? ' · 초안' : ''})`;
              return `<option value="${esc(qk)}" ${qk === state.selectedQuarter ? 'selected' : ''}>${esc(lbl)}</option>`;
            }).join('')}
          </select>
        </label>
      </div>` : '';

    const pbs = Q.playbooks || [];
    const pbStateMap = (isCurrentQ && ap.playbooks_state) ? ap.playbooks_state : Object.fromEntries(pbs.map(p => [p.id, p.state]));
    const pbProbMap = (isCurrentQ && ap.current_probabilities) ? ap.current_probabilities : Object.fromEntries(pbs.map(p => [p.id, p.probability]));
    const noActive = isCurrentQ && ap.active_id === null;
    const condSnaps = (isCurrentQ && ap.condition_snapshots) ? ap.condition_snapshots : {};

    const probBarHtml = `
      <div class="q-prob-wrap">
        <div class="q-prob-top tnum">
          <div class="q-prob-items">
            ${pbs.map(p => {
              const prob = pbProbMap[p.id] ?? p.probability;
              return `<span class="q-prob-item q-pi-${esc(String(p.id || '').toLowerCase())}"><i></i><b>${esc(qPathShort(p.id))}</b> ${prob}%</span>`;
            }).join('')}
          </div>
          ${rtEst.BASE !== undefined ? `<span class="q-rt-note">다르게 보는 쪽 ${esc(String(rtEst.BASE))}%${rtEst.PIVOT !== undefined ? ` · 금리 전환 ${esc(String(rtEst.PIVOT))}%` : ''}${rtEst.STRESS !== undefined ? ` · 신용 경색 ${esc(String(rtEst.STRESS))}%` : ''}</span>` : ''}
        </div>
        <div class="q-prob-bar" role="img" aria-label="시나리오 확률 분할 바">
          ${pbs.map(p => {
            const prob = pbProbMap[p.id] ?? p.probability;
            return `<div class="q-seg q-seg-${esc(String(p.id || '').toLowerCase())}" style="width:${prob}%">${prob >= 15 ? `${esc(qPathShort(p.id))} ${prob}%` : `${prob}%`}</div>`;
          }).join('')}
        </div>
      </div>`;

    // 상단 3열 카드 표면: 길의 이름 · 상태 · 확률 · 한 줄 핵심 서사 · 어느 쪽을 보나만 깔끔히 표시
    const cardsHtml = `
      <div class="q-pb-grid">
        ${pbs.map(p => {
          const stKey = pbStateMap[p.id] || p.state || 'STANDBY';
          const sm = Q_STATE_META[stKey] || Q_STATE_META.STANDBY;
          const prob = pbProbMap[p.id] ?? p.probability;
          const axes = p.long_axes || [];
          return `
            <div class="q-pb-card q-pb-${esc(String(p.id || '').toLowerCase())} ${stKey === 'ACTIVE' ? 'is-active' : ''}">
              <div class="q-pb-head">
                <div class="q-pb-id-row">
                  <span class="q-pb-id">${esc(qPathFull(p.id))}</span>
                  <span class="q-state-badge ${sm.cls}">${esc(sm.label)}</span>
                </div>
                <div class="q-pb-prob tnum">${prob}%</div>
              </div>
              <div class="q-pb-title">${esc(p.title || '')}</div>
              <p class="q-pb-one">${esc(p.one_liner || '')}</p>
              ${axes.length ? `
                <div class="q-card-axes">
                  <div class="q-card-axes-lbl">어느 쪽을 보나</div>
                  ${axes.map(ax => `
                    <div class="q-card-axis-item">
                      <span class="q-card-axis-name">${esc(ax.name || '')}</span>
                      <span class="q-basket">${(ax.basket || []).map(t => `<button type="button" class="tb-tk" data-chart="${esc(t)}"><b>${esc(t)}</b></button>`).join('')}</span>
                    </div>`).join('')}
                </div>` : ''}
            </div>`;
        }).join('')}
      </div>`;

    const holdBannerHtml = noActive
      ? `<div class="q-hold-banner"><span class="q-state-badge qs-hold">방향 재점검</span> <span>기존 길이 틀렸다는 신호가 켜졌어요. 이번 주간 리포트에서 다음 길을 다시 정해요.</span></div>`
      : '';

    const trendHtml = isCurrentQ ? buildProbTrendSvg(ap.probability_history, ap.events) : '';

    const vdata = { rel_perf: S.FACTS_STATIC.rel_perf, ratesens: S.FACTS_STATIC.ratesens };
    const qAsof = meta.draft_asof || meta.published_at || S.FACTS_STATIC.market_date || null;
    const storyHtml = (Q.story_blocks || []).map(b => renderBlock(b, { lines, funnel, atlas: S.FACTS_STATIC.macro_atlas, mode: 'quarterly', fnPrefix: 'qfn-', vdata, asof: qAsof })).join('');

    // 하단 접힘 서랍 전용: 기계 기준선 · 검증표 · 온도계 · 감시선 제안 · 개정 이력
    const fmtCondLine = (c) => {
      const snap = condSnaps[c.id];
      const st = !snap && S.BARS?.[c.target] ? E.stockStats(c.target) : null;
      const curVal = snap?.current_value ?? (st ? st.close : null);
      const distTxt = snap?.distance_display || (curVal != null && c.level ? `${((curVal - c.level) / Math.abs(c.level) * 100 >= 0 ? '+' : '')}${(((curVal - c.level) / Math.abs(c.level)) * 100).toFixed(2)}%` : null);
      const dirTxt = c.direction === 'above' ? '이상' : '이하';
      const asofTag = snap?.asof && snap?.is_fred ? ` (${snap.asof.slice(5).replace('-', '/')} 기준)` : '';
      return `<li class="tnum"><b>${esc(c.target)}</b> ${esc(String(c.level))} ${dirTxt} (${c.days}거래일 연속 · 만기 ${esc(c.expires)})${curVal != null ? ` <span class="muted">· 현재 ${curVal}${asofTag} (${distTxt})</span>` : ''}</li>`;
    };

    const fmtExpectKr = (exp) => {
      if (!exp || typeof exp !== 'object') return '';
      return Object.entries(exp).map(([k, rng]) => {
        const [lo, hi] = Array.isArray(rng) ? rng : [null, null];
        const rTxt = (lo != null && hi != null) ? `${lo}~${hi}` : (lo != null ? `${lo} 이상` : `${hi} 미만`);
        return `${qPathShort(k)}: ${rTxt}`;
      }).join(' · ');
    };

    const drawerPbHtml = pbs.map(p => {
      const ks = p.kill_switch || {};
      const at = p.activation_trigger || {};
      const ms = p.milestones || {};
      return `
        <div class="q-drawer-pb">
          <div class="q-drawer-pb-hd"><b>${esc(qPathFull(p.id))}</b> <span class="muted small tnum">(${pbProbMap[p.id] ?? p.probability}%)</span></div>
          <div class="q-sec">
            <div class="q-sec-lbl">이 생각이 틀렸다는 신호 (매일 종가 자동 확인)</div>
            <ul class="q-cond-list">
              ${[...(ks.price || []), ...(ks.auto || [])].map(fmtCondLine).join('')}
              ${(ks.event || []).map(e => `<li><span class="chip">발표 확인</span> ${esc(e.what || '')} <span class="muted small">(${esc(e.source || e.source_type || '')} · 확인 ${esc(e.check_by || '')})</span></li>`).join('')}
            </ul>
          </div>
          ${(at.auto || []).length || (at.event || []).length ? `
            <div class="q-sec">
              <div class="q-sec-lbl">판이 넘어가는 신호 ${at.combine ? `<span class="chip">${at.combine === 'any' ? '하나 이상 충족' : '모두 충족'}</span>` : ''}</div>
              <ul class="q-cond-list">
                ${(at.auto || []).map(fmtCondLine).join('')}
                ${(at.event || []).map(e => `<li><span class="chip">발표 확인</span> ${esc(e.what || '')} <span class="muted small">(${esc(e.source || e.source_type || '')} · 확인 ${esc(e.check_by || '')})</span></li>`).join('')}
              </ul>
            </div>` : ''}
          <div class="q-sec">
            <div class="q-sec-lbl">1 · 3 · 6개월 확인 기준</div>
            <ul class="q-cond-list">
              ${(ms.auto || []).map(c => `<li class="tnum"><span class="chip">시장 숫자 확인 · ${esc(c.horizon || '3M')}</span> <b>${esc(c.target)}</b> ${esc(String(c.level))} ${c.direction === 'above' ? '이상' : '이하'} (만기 ${esc(c.expires)})</li>`).join('')}
              ${(ms.event || []).map(e => `<li><span class="chip">발표 확인 · ${esc(e.horizon || '3M')}</span> ${esc(e.what || '')} <span class="muted small">(${esc(e.source || e.source_type || '')} · ${esc(e.check_by || '')} · ${esc(fmtExpectKr(e.expect))})</span></li>`).join('')}
            </ul>
          </div>
          ${(p.avoid_axes || []).length ? `
            <div class="q-sec">
              <div class="q-sec-lbl">피해야 할 쪽</div>
              <ul class="q-cond-list">${(p.avoid_axes || []).map(a => `<li><b>${esc(a.name)}</b> — ${esc(a.why || '')}</li>`).join('')}</ul>
            </div>` : ''}
          ${(p.thermometers || []).length ? `
            <div class="q-sec">
              <div class="q-sec-lbl">함께 보는 온도계</div>
              <ul class="q-cond-list">${(p.thermometers || []).map(th => `<li><b class="tk-link" data-chart="${esc(th.ticker)}">${esc(th.ticker)}</b> <span class="muted small">${esc(th.note || '')}</span></li>`).join('')}</ul>
            </div>` : ''}
        </div>`;
    }).join('');

    const watchSugTableHtml = (Q.watchlist_suggestions || []).length ? `
      <div class="q-sec" style="margin-top:14px">
        <div class="q-sec-lbl">차트 작업대 감시선 제안 (자동 기록되지 않음 · 직접 선택해 작도)</div>
        <div class="table-scroll">
          <table class="simple">
            <thead><tr><th>종목</th><th>역할</th><th>제안 가격/구간</th><th>이유</th><th>작업대</th></tr></thead>
            <tbody>
              ${(Q.watchlist_suggestions || []).map(w => `
                <tr>
                  <td><b class="tk-link" data-chart="${esc(w.ticker)}">${esc(w.ticker)}</b></td>
                  <td><span class="chip">${esc(w.role || '')}</span></td>
                  <td class="tnum">${esc(String(w.level ?? w.zone ?? '-'))}</td>
                  <td class="muted">${esc(w.reason || '')}</td>
                  <td><button type="button" class="btn xs" data-chart="${esc(w.ticker)}">열기</button></td>
                </tr>`).join('')}
            </tbody>
          </table>
        </div>
      </div>` : '';

    const supersededBlockHtml = (meta.superseded || []).length ? `
      <div class="q-sec" style="margin-top:14px">
        <div class="q-sec-lbl">개정 이력 (${(meta.superseded || []).length}건 — 이전 기준선은 만기까지 채점 유지)</div>
        <pre class="q-pre">${esc(JSON.stringify(meta.superseded, null, 2))}</pre>
      </div>` : `
      <div class="q-sec" style="margin-top:14px">
        <div class="q-sec-lbl">개정 이력 (0건 · ${esc(meta.revision || 'v1')} 최초 버전)</div>
        <p class="muted small">확정된 기준선을 바꾸려면 다음 개정 승인 절차가 필요해요. 아직 바뀐 옛 기준선은 없어요.</p>
      </div>`;

    const techDrawerHtml = `
      <details class="fold q-tech-drawer">
        <summary>뒤에서 자동으로 확인하는 기준선 · 검증표 보기</summary>
        <div class="q-tech-drawer-body">
          ${drawerPbHtml}
          ${watchSugTableHtml}
          ${supersededBlockHtml}
        </div>
      </details>`;

    const citeHtml = `
      <section class="chapter appendix">
        <div class="ch-kicker">APPENDIX</div>
        <h2>기준선 서랍 및 출처 각주</h2>
        ${techDrawerHtml}
        <details class="fold" id="foldQuarterlyCitations">
          <summary>분기 전망 출처 각주 (${(Q.citations || []).length}건)</summary>
          <ol class="citations">
            ${(Q.citations || []).map(c => `<li id="qfn-${c.id}"><span class="chip">${esc(c.grade || ('Tier ' + (c.tier || 1)))}</span> <b>${esc(c.source || '')}</b> — ${esc(c.title || '')} <span class="muted small tnum">(${esc(c.date || '')})</span></li>`).join('')}
          </ol>
        </details>
      </section>`;

    root.innerHTML = `
      <div class="report-shell">
        ${pickerHtml}
        <article class="paper">
          <header class="paper-head">
            <div class="paper-kicker tnum">QUARTERLY OUTLOOK · ${esc(fmtQuarterKr(meta.quarter || ''))} · ${esc(meta.revision || 'v1')} · ${meta.published_at ? `확정일 ${esc(meta.published_at)}` : `잠금 전 초안${meta.draft_asof ? ` (자료 ${esc(meta.draft_asof)})` : ''}`}${isDraft ? ' · 초안 · 연동 꺼짐' : ''}</div>
            <h1 class="paper-title">${esc(meta.title || `${fmtQuarterKr(meta.quarter)} 분기 전망`)}</h1>
            ${meta.subtitle ? `<p class="paper-lead">${esc(meta.subtitle)}</p>` : ''}
            ${holdBannerHtml}
            ${probBarHtml}
          </header>
          ${cardsHtml}
          ${trendHtml}
          <div class="story-flow">${storyHtml}</div>
          ${citeHtml}
        </article>
        <p class="disclaimer">분기 전망은 3~12개월 시야의 채점받는 가설이며 매매 권유나 손절 보류 근거가 아니에요.</p>
      </div>`;

    const qPicker = root.querySelector('#quarterlyPicker');
    if (qPicker) {
      qPicker.addEventListener('change', (e) => {
        state.selectedQuarter = e.target.value;
        renderQuarterly(root, state);
        window.CR_APP?.resetTabScroll?.('quarterly');
      });
    }
    root.querySelectorAll('[data-fn]').forEach(a => a.addEventListener('click', (e) => {
      e.preventDefault();
      const fold = root.querySelector('#foldQuarterlyCitations');
      if (fold) fold.open = true;
      const target = document.getElementById('qfn-' + a.dataset.fn);
      if (target) target.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }));

    U.bindMacroAtlas(root, S.FACTS_STATIC.macro_atlas);
    U.mountMiniCharts(root);
    U.mountInlineCharts(root, lines);
  }

  window.CR_REPORT = { renderDaily, renderWeekly, renderQuarterly };
})();