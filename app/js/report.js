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
    const rawStr = typeof text === 'string' ? text : (text == null ? '' : (Array.isArray(text) ? text.join(' ') : String(text)));
    const filled = E.fillPlaceholders(rawStr, lines);
    let html = esc(filled).replace(/\[(\d+)\]/g, `<sup class="fn-ref"><a href="#${fnPrefix}$1" data-fn="$1" data-fnp="${fnPrefix}">[$1]</a></sup>`);
    // 분기 전망 복기 꼬리표 연결: (복기 · 2026년 3분기) 또는 (복기 · 2026-Q3) → #qrev-2026-Q3
    if (fnPrefix === 'qfn-') {
      html = html.replace(/\(복기\s*[·・\-]\s*(\d{4})(?:년\s*(\d)분기|-Q(\d))\)/g, (m, y, q1, q2) => {
        const qn = q1 || q2;
        return `<a class="qrev-ref" href="#qrev-${y}-Q${qn}" data-qrev="${y}-Q${qn}">${m}</a>`;
      });
    }
    return html;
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

  // ---------- visual_snapshot 경로 조회 헬퍼 (v2.3) ----------
  function resolveSnapFact(snap, path) {
    if (!snap || !path) return null;
    const parts = String(path).replace(/\[(\d+)\]/g, '.$1').split('.').filter(Boolean);
    let cur = snap;
    for (const seg of parts) {
      if (cur == null) return null;
      if (Array.isArray(cur)) {
        if (/^\d+$/.test(seg)) {
          cur = cur[Number(seg)];
        } else {
          cur = cur.find(x => x && (x.quarter === seg || x.id === seg || x.symbol === seg));
        }
      } else if (typeof cur === 'object') {
        cur = cur[seg];
      } else {
        return null;
      }
    }
    return cur;
  }
  function fmtCiteSups(cites, fnPrefix = 'qfn-') {
    const arr = Array.isArray(cites) ? cites : (cites != null ? [cites] : []);
    return arr.filter(x => x !== null && x !== undefined && x !== '').map(id =>
      `<sup class="fn-ref"><a href="#${fnPrefix}${esc(id)}" data-fn="${esc(id)}" data-fnp="${fnPrefix}">[${esc(id)}]</a></sup>`
    ).join('');
  }
  function fmtSnapVal(v, unit = '') {
    if (v === null || v === undefined || v === '') return '-';
    if (typeof v === 'number') {
      if (unit === '%p') return `${v >= 0 ? '+' : ''}${v.toFixed(1)}%p`;
      if (unit === '%') return `${v >= 0 ? '+' : ''}${v.toFixed(1)}%`;
      if (unit === 'bp') return `${v >= 0 ? '+' : ''}${Math.round(v * 100)}bp`;
      return String(Math.round(v * 100) / 100);
    }
    return String(v);
  }
  function fmtRuleLineClient(qDoc, pid, kind) {
    const pb = (qDoc?.playbooks || []).find(p => p.id === pid);
    if (!pb) return '';
    const pname = qPathShort(pid);
    const fmtC = (c) => {
      const dir = c.direction === 'above' ? '위' : '아래';
      return `${c.target} ${c.level} ${dir}(${c.days || 1}거래일 연속)`;
    };
    if (kind === 'activate') {
      const at = pb.activation_trigger || {};
      const parts = (at.auto || []).map(fmtC);
      if (!parts.length) return `${pname} 전환 조건이 없어요.`;
      const joiner = at.combine === 'any' ? ' 또는 ' : ' 그리고 ';
      return `${parts.join(joiner)} 충족 시 ${pname}의 문이 열려요.`;
    }
    const ks = pb.kill_switch || {};
    const parts = [...(ks.price || []), ...(ks.auto || [])].map(fmtC);
    if (!parts.length) return `${pname} 종료 조건이 없어요.`;
    return `${parts.join(' 또는 ')} 확인 시 ${pname}을 접고 다음 길로 넘어가요.`;
  }

  // ---------- story_blocks 렌더러 (기존 11종 + v2.3 분기 저널 부품 15종) ----------
  function renderBlock(blk, ctx) {
    const { lines, funnel, atlas, mode = 'daily', fnPrefix = 'fn-', vdata = null, asof = null, snap = null, qDoc = null, ap = null, axisByTicker = null, pbProbMap = null, pbStateMap = null } = ctx;
    const isQ = mode === 'quarterly';
    const rt = (t) => richText(t, lines, fnPrefix);
    switch (blk.type) {
      // ---- 주장 사슬용 블록 (2026-12-12) ----
      case 'claim':
        return `<p class="sb-claim">${rt(blk.text || '')}</p>`;

      case 'compare_chart': {
        // Mode A: 범주형/분기별 다중 선형 SVG 차트 (예: PANW RPO·cRPO·매출 증가율 분기 비교)
        if (Array.isArray(blk.x) && blk.x.length && Array.isArray(blk.series) && blk.series.some(s => s && Array.isArray(s.values))) {
          const xs = blk.x;
          const sList = blk.series.filter(s => s && Array.isArray(s.values));
          const allVals = [];
          sList.forEach(s => s.values.forEach(v => { if (typeof v === 'number' && isFinite(v)) allVals.push(v); }));
          if (!allVals.length) return '';
          const vMin = Math.min(...allVals), vMax = Math.max(...allVals);
          const pad = Math.max(3, (vMax - vMin) * 0.22);
          const yLo = Math.floor((vMin - pad) / 5) * 5;
          const yHi = Math.ceil((vMax + pad) / 5) * 5;
          const W = 580, H = 235, pL = 44, pR = 24, pT = 22, pB = 34;
          const sx = (i) => pL + (xs.length > 1 ? (i / (xs.length - 1)) * (W - pL - pR) : (W - pL - pR) / 2);
          const sy = (v) => pT + (1 - (v - yLo) / (yHi - yLo || 1)) * (H - pT - pB);
          const palette = ['#1E3A5F', '#9A6B2F', '#1D6F42', '#9E5A5A'];
          const ticks = [0, 0.25, 0.5, 0.75, 1].map(f => yLo + f * (yHi - yLo));
          const gridSvg = ticks.map(tv => {
            const yy = sy(tv).toFixed(1);
            return `<line x1="${pL}" y1="${yy}" x2="${W - pR}" y2="${yy}" stroke="var(--border)" stroke-dasharray="3 3"/>
              <text x="${pL - 6}" y="${(+yy + 3.5).toFixed(1)}" text-anchor="end" fill="var(--muted)" font-size="10">${Math.round(tv)}%</text>`;
          }).join('');
          const xSvg = xs.map((lbl, i) => `<text x="${sx(i).toFixed(1)}" y="${H - 10}" text-anchor="middle" fill="var(--muted)" font-size="11">${esc(String(lbl))}</text>`).join('');
          const linesSvg = sList.map((s, si) => {
            const col = palette[si % palette.length];
            let segs = [], cur = [];
            const dots = [];
            s.values.forEach((v, i) => {
              if (typeof v === 'number' && isFinite(v)) {
                const px = sx(i), py = sy(v);
                cur.push(`${px.toFixed(1)},${py.toFixed(1)}`);
                const dy = si === 0 ? -9 : (si === 1 ? 14 : -9);
                dots.push(`<circle cx="${px.toFixed(1)}" cy="${py.toFixed(1)}" r="4" fill="${col}" stroke="var(--surface)" stroke-width="1.5"/>
                  <text x="${px.toFixed(1)}" y="${(py + dy).toFixed(1)}" text-anchor="middle" fill="${col}" font-size="10.5" font-weight="700">${v}%</text>`);
              } else if (cur.length) {
                segs.push(cur); cur = [];
              }
            });
            if (cur.length) segs.push(cur);
            const polySvg = segs.filter(sg => sg.length >= 2).map(sg => `<polyline fill="none" stroke="${col}" stroke-width="2.2" points="${sg.join(' ')}"/>`).join('');
            return polySvg + dots.join('');
          }).join('');
          const legend = sList.map((s, si) => `<span class="cmp-key"><i style="background:${palette[si % palette.length]}"></i>${esc(s.label || '')}</span>`).join('');
          const annsHtml = Array.isArray(blk.annotations) && blk.annotations.length
            ? `<div class="muted small" style="margin-top:6px">${blk.annotations.map(a => `<span><b>${esc(a.x || '')}:</b> ${esc(a.text || '')}</span>`).join(' · ')}</div>`
            : '';
          return `
            <figure class="fig sb-chart-fig qv-block">
              ${blk.title ? `<div class="sb-fig-title">${esc(blk.title)}</div>` : ''}
              <div class="cmp-legend">${legend}</div>
              <svg viewBox="0 0 ${W} ${H}" class="qv-svg" role="img" aria-label="${esc(blk.ticker || '')} 분기 추이 비교">${gridSvg}${linesSvg}${xSvg}</svg>
              ${annsHtml}
              ${blk.caption ? `<figcaption class="claim-cap">${rt(blk.caption)}</figcaption>` : ''}
            </figure>`;
        }

        // Mode B: 시계열 차트 (symbols / tickers / series 모두 지원, 단일 종목 + 오버레이 지원)
        const inv = new Set(blk.invert || []);
        const nm = (x) => (S.UNIVERSE[x]?.name ? `${x} ${S.UNIVERSE[x].name}` : (x === 'US03M' ? 'US03M 미 3개월물 국채금리' : (x === 'BAMLH0A0HYM2' ? '하이일드 가산금리(%)' : x)));
        let rawList = [];
        if (Array.isArray(blk.symbols) && blk.symbols.length) {
          rawList = blk.symbols.map(s => ({ key: s, label: nm(s), invert: inv.has(s) }));
        } else if (Array.isArray(blk.tickers) && blk.tickers.length) {
          rawList = blk.tickers.map(s => ({ key: s, label: nm(s), invert: inv.has(s) }));
        } else if (Array.isArray(blk.series) && blk.series.length) {
          rawList = blk.series.map(it => (typeof it === 'string'
            ? { key: it, label: nm(it), invert: inv.has(it) }
            : { key: it.key || it.symbol || it.ticker || '', label: it.label || nm(it.key || ''), invert: Boolean(it.invert) || inv.has(it.key) }
          )).filter(x => x.key);
        }
        const seriesSpec = rawList.slice(0, 2);
        const syms = seriesSpec.map(x => x.key);
        const invList = seriesSpec.filter(x => x.invert).map(x => x.key);
        const WIN_DAYS = { '1m': 25, '3m': 65, '6m': 130, '1y': 260 };
        let start = null, end = asof || null, days = blk.days || WIN_DAYS[blk.window] || 120;
        if (typeof blk.range === 'string' && blk.range.includes('~')) {
          const parts = blk.range.split('~').map(x => x.trim());
          if (parts[0]) start = parts[0];
          if (parts[1]) end = parts[1];
          days = 300;
        }
        const RATE = /^(US\d+[MY]Y?|VIX|DXY|HYG\/IEF|BAMLH0A0HYM2)$/;
        const US_YIELD = /^US\d+[MY]Y?$/;
        let chartMode = blk.mode || null;
        if (chartMode === 'quarter_cumulative') chartMode = 'rebase';
        if (!chartMode) {
          if (syms.length === 1) chartMode = 'single';
          else if (syms.length === 2 && syms.every(x => US_YIELD.test(x))) chartMode = 'same_scale';
          else chartMode = syms.some(x => RATE.test(x)) ? 'dual' : 'rebase';
        }
        const spec = {
          symbols: syms,
          labels: seriesSpec.map(x => x.label),
          invert: invList,
          days,
          start,
          end,
          mode: chartMode,
          qmode: isQ,
          overlays: Array.isArray(blk.overlays) ? blk.overlays : [],
          threshold_lines: Array.isArray(blk.threshold_lines) ? blk.threshold_lines : [],
          marks: Array.isArray(blk.marks) ? blk.marks : [],
        };
        const legend = seriesSpec.map((item, i) => {
          const side = chartMode === 'dual' ? (i === 0 ? '오른쪽 축' : '왼쪽 축')
            : (chartMode === 'same_scale' ? '같은 % 축' : (chartMode === 'single' ? '종가' : '시작 = 100'));
          const flip = item.invert ? ' · 뒤집음(위로 갈수록 낮아짐)' : '';
          return `<span class="cmp-key cmp-k${i}"><i></i>${esc(item.label)} <small class="muted">(${side}${flip})</small></span>`;
        }).join('') + (blk.spread_label ? `<span class="chip tnum">${esc(blk.spread_label)}</span>` : '');
        const marksNote = Array.isArray(blk.marks) && blk.marks.length
          ? `<div class="muted small tnum" style="margin-top:4px">${blk.marks.map(m => `<span class="chip" style="margin-right:6px">${esc(m.date || '')} ${esc(m.label || '')}</span>`).join('')}</div>`
          : '';
        return `
          <figure class="fig sb-chart-fig">
            ${blk.title ? `<div class="sb-fig-title">${esc(blk.title)}</div>` : ''}
            <div class="cmp-legend">${legend}</div>
            <div class="cmp-mount" data-cmp="${esc(JSON.stringify(spec))}"></div>
            ${marksNote}
            ${blk.caption ? `<figcaption class="claim-cap">${rt(blk.caption)}</figcaption>` : ''}
          </figure>`;
      }

      case 'rel_bars': {
        if (isQ) {
          const WIN_LBL = { '1m': '1개월(1M)', '3m': '3개월(3M)', '6m': '6개월(6M)', '1y': '1년(1Y)' };
          const qWin = WIN_LBL[blk.window] ? blk.window : '3m';
          const relMap = snap?.rel || {};
          const unit = blk.unit || '%p';
          let rows = [];
          if (Array.isArray(blk.bars) && blk.bars.length) {
            rows = blk.bars
              .map(b => ({ x: b.ticker || b.label || '', v: Number(b.value) }))
              .filter(r => r.x && isFinite(r.v));
          } else {
            rows = (blk.symbols || [])
              .map(x => ({ x, v: relMap[x]?.[qWin] }))
              .filter(r => typeof r.v === 'number' && isFinite(r.v));
          }
          if (!rows.length) return `<p class="muted small">분기 기준 상대 성과 자료가 없어요.</p>`;
          const mx = Math.max(2, ...rows.map(r => Math.abs(r.v)));
          const bar = (label, v, cls) => {
            const wpct = Math.abs(v) / mx * 50;
            const side = v >= 0 ? `left:50%;width:${wpct}%` : `left:${50 - wpct}%;width:${wpct}%`;
            const valTxt = `${v >= 0 ? '+' : ''}${v.toFixed(2)}${unit}`;
            return `<div class="rb-row ${cls}"><span class="rb-name">${label}</span><span class="rb-track"><span class="rb-mid"></span><span class="rb-fill" style="${side}"></span></span><span class="rb-val tnum">${valTxt}</span></div>`;
          };
          const body = rows.map(r => bar(`<b>${esc(r.x)}</b>`, r.v, r.v > 0 ? 'beat' : 'lag')).join('');
          return `
            <figure class="fig sb-table-fig">
              ${blk.title ? `<div class="sb-fig-title">${esc(blk.title)}</div>` : ''}
              <div class="relbars">${body}</div>
              <div class="muted small">${WIN_LBL[qWin]} 시장(SPY) 대비 초과수익(${esc(unit)}) · 초록 = 시장보다 강함, 빨강 = 시장보다 약함${snap?.asof ? ` · ${esc(snap.asof)} 기준` : ''}${blk.note ? ` · ${esc(blk.note)}` : ''}</div>
              ${blk.caption ? `<figcaption class="claim-cap">${rt(blk.caption)}</figcaption>` : ''}
            </figure>`;
        }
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
        const rs = isQ ? snap?.ratesens : vdata?.ratesens;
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
                const symCell = isQ ? `<b>${esc(r.x)}</b>` : `<b class="tk-link" data-chart="${esc(r.x)}">${esc(r.x)}</b>`;
                return `<tr><td class="tnum">${symCell}</td><td class="tnum ${v > 0 ? 'up' : v < 0 ? 'down' : ''}">${E.fmtPct(v, 2)}</td><td class="tnum">${trust(r.it.t)}</td><td>${esc(r.it.label || '')}</td></tr>`;
              }).join('')}</tbody>
            </table></div>
            <div class="muted small">${isQ ? `최근 ${days}거래일, 시장(SPY) 움직임을 뺀 뒤 2년물 금리 변화에 따라 더 오르고 내린 정도예요.${snap?.asof ? ` (${esc(snap.asof)} 기준)` : ''}` : `최근 ${days}거래일, 시장(SPY) 움직임을 뺀 뒤 2년물 금리 변화에 따라 더 오르고 내린 정도예요. 정보로만 보고 점수에는 쓰지 않아요.`}</div>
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

        // 사용자가 NQ=F · ES=F에 그어둔 선의 판정 요약 (Python line_judge 결과 읽기)
        const futUserLines = lines.filter(l => l.ticker === 'NQ=F' || l.ticker === 'ES=F');
        const futLineStrip = futUserLines.length ? `
          <div class="rb-lines">
            <div class="rb-lines-title">내 선물 작도 선 판정</div>
            ${futUserLines.map(l => {
              const { signal, isPending } = E.getSignalForLine(l);
              const sig = isPending ? null : signal;
              const lv = sig && sig.level != null ? E.fmtPrice(l.ticker, sig.level)
                : (sig && sig.upper != null && sig.lower != null) ? `${E.fmtPrice(l.ticker, sig.lower)}~${E.fmtPrice(l.ticker, sig.upper)}`
                : l.type === 'hline' ? E.fmtPrice(l.ticker, l.price)
                : l.type === 'zone' ? `${E.fmtPrice(l.ticker, Math.min(l.top, l.bottom))}~${E.fmtPrice(l.ticker, Math.max(l.top, l.bottom))}`
                : (l.type === 'trend' || l.type === 'ray') ? `오늘 ${E.fmtPrice(l.ticker, E.todayLevel(l))}` : (U.TYPE_LABEL[l.type] || l.type);
              const lDesc = E.shapeDescription(l);
              return `<div class="rb-litem">
                <b class="tk-link" data-chart="${esc(l.ticker)}">${esc(l.ticker)}</b>
                ${U.roleTag(l)}<span class="tnum small">${lv}</span>
                ${U.lineVerdictChips(sig, l)}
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

      case 'heading': {
        const typeChips = Array.isArray(blk.dissection_types) && blk.dissection_types.length
          ? blk.dissection_types.map(t => `<span class="chip qv-type-chip">${esc(t)}</span>`).join('')
          : '';
        const indepChip = blk.dissection_kind === 'independent' ? '<span class="chip qv-indep-chip">독립 해부</span>' : '';
        return `
          <div class="sb-heading"${blk.id ? ` id="${esc(blk.id)}"` : ''}>
            ${(blk.kicker || typeChips || indepChip) ? `<div class="ch-kicker qv-kicker-row">${blk.kicker ? `<span>${esc(blk.kicker)}</span>` : ''}${indepChip}${typeChips}</div>` : ''}
            <h2>${esc(blk.text)}</h2>
          </div>`;
      }

      case 'subheading':
        return `<h3 class="sb-subhead">${esc(blk.text || '')}</h3>`;

      case 'toc': {
        const items = Array.isArray(blk.items) ? blk.items : [];
        if (!items.length) return '';
        return `
          <nav class="qv-toc" aria-label="분기 전망 목차">
            ${items.map(it => `<a href="#${esc(it.id || '')}" data-qjump="${esc(it.id || '')}">${esc(it.label || '')}</a>`).join('')}
          </nav>`;
      }

      case 'bet_cards': {
        const items = Array.isArray(blk.items) ? blk.items : [];
        if (!items.length) return '';
        return `
          <div class="qv-bet-cards">
            ${items.map((it, idx) => `
              <div class="qv-bet-card">
                <div class="qv-bc-meta tnum">${esc(it.kicker || `큰 예측 ${idx + 1}${it.when ? ' · ' + it.when : ''}`)}</div>
                <div class="qv-bc-title">${esc(it.title || it.claim || '')}</div>
                ${(it.detail || it.consensus_note) ? `<div class="qv-bc-sub">${esc(it.detail || it.consensus_note)}</div>` : ''}
              </div>`).join('')}
          </div>`;
      }

      case 'alt_paths': {
        const items = Array.isArray(blk.items) ? blk.items : [];
        if (!items.length) return '';
        return `
          <div class="qv-alt-grid">
            ${items.map(it => `
              <div class="qv-alt-card">
                <div class="qv-alt-hd"><b>${esc(it.name || '')}</b>${it.prob != null ? `<span class="chip tnum">${esc(String(it.prob))}%</span>` : ''}</div>
                ${it.summary ? `<p class="qv-alt-p">${rt(it.summary)}</p>` : ''}
                ${it.winners ? `<div class="qv-alt-win"><b>이기는 쪽:</b> ${rt(it.winners)}</div>` : ''}
                ${it.rule_line ? `<div class="qv-alt-rule">${rt(it.rule_line)}</div>` : ''}
              </div>`).join('')}
          </div>`;
      }

      case 'horizon_chips': {
        const fmtP = (v) => (typeof v === 'number' ? `${v >= 0 ? '+' : ''}${v.toFixed(1)}%p` : (v ?? '—'));
        const fmtPct = (v) => (typeof v === 'number' ? `${v >= 0 ? '+' : ''}${v.toFixed(1)}%` : (v ?? '—'));
        const clsOf = (v) => (typeof v === 'number' ? (v >= 0 ? 'up' : 'down') : '');
        const items = Array.isArray(blk.items) ? blk.items : (Array.isArray(blk.chips) && blk.chips.length
          ? blk.chips.map(c => ({ label: c.label || '', val: c.value, txt: typeof c.value === 'number' ? `${c.value >= 0 ? '+' : ''}${c.value.toFixed(1)}${c.unit || ''}` : String(c.value ?? '—'), cls: clsOf(c.value) }))
          : [
            { label: '2년 S&P 500 대비', val: blk.ex_spy_2y, txt: fmtP(blk.ex_spy_2y), cls: clsOf(blk.ex_spy_2y) },
            { label: '1년 S&P 500 대비', val: blk.ex_spy_1y, txt: fmtP(blk.ex_spy_1y), cls: clsOf(blk.ex_spy_1y) },
            { label: '52주 고점 대비', val: blk.vs_52w_high_pct, txt: fmtPct(blk.vs_52w_high_pct), cls: clsOf(blk.vs_52w_high_pct) },
          ]);
        const vTag = blk.reaction_verdict || blk.verdict || '';
        return `
          <figure class="fig qv-block">
            <div class="qv-hchips tnum">
              ${items.map(it => `
                <div class="qv-hchip">
                  <span class="muted small">${esc(it.label || '')}</span>
                  <b class="${esc(it.cls || '')}">${esc(String(it.txt ?? it.val ?? '—'))}</b>
                </div>`).join('')}
              ${vTag ? `<div class="qv-hchip"><span class="muted small">반응 판정</span><b>${esc(vTag)}</b></div>` : ''}
            </div>
            ${blk.caption ? `<figcaption class="claim-cap">${rt(blk.caption)}</figcaption>` : ''}
          </figure>`;
      }

      case 'path_chips': {
        const regs = Object.assign({}, blk.regimes || {});
        if (Array.isArray(blk.chips) && blk.chips.length) {
          blk.chips.forEach(c => {
            const k = c.regime || c.path || c.id;
            if (k) regs[k] = c;
          });
        }
        const order = [
          ['BASE', '고금리 지속'],
          ['PIVOT', '금리 전환'],
          ['SLOWDOWN', '경기 둔화'],
          ['STRESS', '신용 경색'],
        ];
        const signCls = (s) => (s === '+' ? 'up' : (s === '-' ? 'down' : 'muted'));
        const periodLabel = blk.period_label || blk.window_label || blk.window || '';
        return `
          <figure class="fig qv-block qv-pchips-wrap">
            <div class="qv-pchips-lbl">${esc(blk.title || `${blk.ticker ? blk.ticker + ' ' : ''}10년 갈래 민감도`)}${periodLabel ? ` <span class="muted small">(${esc(periodLabel)})</span>` : ''}</div>
            <div class="qv-pchips tnum">
              ${order.map(([k, lbl]) => {
                const r = regs[k] || {};
                const s = r.sign || '표본 부족';
                const mTxt = r.months != null ? `${r.months}개월` : '';
                const tTxt = typeof r.t_stat === 'number' ? `t ${r.t_stat.toFixed(2)}` : '';
                const avgTxt = typeof r.avg_ex_spy_pp === 'number' ? `${r.avg_ex_spy_pp >= 0 ? '+' : ''}${r.avg_ex_spy_pp.toFixed(2)}%p` : '';
                const sub = [avgTxt, tTxt, mTxt].filter(Boolean).join(' · ');
                return `
                  <div class="qv-pchip">
                    <span class="qv-pc-name">${esc(lbl)}</span>
                    <b class="${signCls(s)}">${esc(s)}</b>
                    <small class="muted">${esc(sub)}</small>
                  </div>`;
              }).join('')}
            </div>
            ${blk.caption ? `<figcaption class="claim-cap">${rt(blk.caption)}</figcaption>` : ''}
          </figure>`;
      }

      case 'timeline': {
        const items = (Array.isArray(blk.items) && blk.items.length) ? blk.items : (Array.isArray(blk.events) ? blk.events : []);
        if (!items.length) return '';
        const hlFrom = blk.highlight_range?.from || '';
        const hlTo = blk.highlight_range?.to || '';
        const inHighlight = (dStr) => {
          if (!hlFrom || !hlTo || !dStr) return false;
          const d0 = String(dStr).slice(0, 10);
          return d0 >= hlFrom && d0 <= hlTo;
        };
        return `
          <figure class="fig qv-block qv-tl-fig">
            ${blk.title ? `<div class="sb-fig-title">${esc(blk.title)}</div>` : ''}
            <ul class="qv-tl">
              ${items.map(it => {
                const tags = Array.isArray(it.tests) ? it.tests : (it.test ? [it.test] : []);
                const tks = Array.isArray(it.tickers) ? it.tickers : [];
                const roleChip = it.role ? `<span class="chip qv-tl-chip">${esc(it.role)}</span>` : '';
                const tkChips = tks.map(t => `<span class="chip tnum">${esc(t)}</span>`).join('');
                const isHl = inHighlight(it.date);
                return `
                  <li class="${isHl ? 'is-hl' : ''}">
                    <span class="qv-tl-d tnum">${esc(it.date || '')}</span>
                    <span class="qv-tl-body"><b>${rt(it.text || it.event || '')}</b>${fmtCiteSups(it.cite, fnPrefix)} ${tkChips}${roleChip}${tags.length ? ' ' + tags.map(t => `<span class="chip qv-tl-chip">${esc(t)}</span>`).join('') : ''}</span>
                  </li>`;
              }).join('')}
            </ul>
            ${blk.caption ? `<figcaption class="claim-cap">${rt(blk.caption)}</figcaption>` : ''}
          </figure>`;
      }

      case 'rebuttal_box': {
        return `
          <div class="qv-rbox">
            <div class="qv-rb-row is-a">
              <div class="qv-rb-lab">${esc(blk.counter_label || '반대 의견 (반대편 검토 세션)')}</div>
              <div>${rt(blk.counter || '')}</div>
            </div>
            <div class="qv-rb-row is-b">
              <div class="qv-rb-lab">${esc(blk.answer_label || '우리 답')}</div>
              <div>${rt(blk.answer || '')}</div>
            </div>
            <div class="qv-rb-row is-c">
              <div class="qv-rb-lab">${esc(blk.break_label || '우리 답이 틀릴 조건')}</div>
              <div>${rt(blk.break_condition || '')}</div>
            </div>
          </div>`;
      }

      case 'paragraph': {
        // 동인 지도(2026-12-14): 하락 판독 문단의 '틀렸다고 볼 조건'과 주간 다리 상태 기호 줄은 문단 아래 작게
        const fals = blk.falsifier ? `<p class="sb-driver-sub">틀렸다고 볼 조건: ${rt(blk.falsifier)}</p>` : '';
        const sline = blk.status_line ? `<p class="sb-driver-sub sb-driver-line">${esc(blk.status_line)}</p>` : '';
        return `<p class="sb-p ${blk.bridge ? 'bridge' : ''}">${rt(blk.text)}</p>${fals}${sline}`;
      }

      case 'news_quote': {
        const isWarn = blk.tier === '경보';
        const okBadge = isQ ? '원문 확인' : 'Tier 1 확인';
        return `
          <aside class="sb-quote ${isWarn ? 'is-warn' : ''}">
            <div class="sb-quote-meta">
              <span class="chip">${isWarn ? '<i class="sdot sdot-warn"></i>2차 보도 [경보]' : `<i class="sdot sdot-up"></i>${okBadge}`}</span>
              ${blk.category ? `<span class="muted small">${esc(blk.category)}</span>` : ''}
              <span class="sb-quote-src muted small tnum">${esc(blk.source || '')} · ${esc(blk.date || '')}</span>
            </div>
            <div class="sb-quote-head">${esc(blk.headline)}</div>
            ${blk.bullets?.length ? `<ul class="sb-quote-list">${blk.bullets.map(b => `<li>${rt(b)}</li>`).join('')}</ul>` : ''}
          </aside>`;
      }

      case 'chart_single': {
        const sym = blk.symbol;
        const annsAttr = esc(JSON.stringify(blk.annotations || []));
        if (isQ) {
          const rel = snap?.rel?.[sym];
          const pxTxt = rel?.close != null ? `<span class="ichart-px">${E.fmtPrice(sym, rel.close)}</span>` : '';
          const vs200Txt = rel?.vs200_pct != null ? `<span class="${rel.vs200_pct >= 0 ? 'up' : 'down'}">200일선 ${E.fmtPct(rel.vs200_pct)}</span>` : '';
          return `
            <figure class="fig sb-chart-fig">
              <div class="ichart-head">
                <div class="ichart-id">
                  <b>${esc(sym)}</b>
                  <span class="muted small">${esc(blk.title || S.UNIVERSE[sym]?.name || '')}</span>
                </div>
                <div class="ichart-meta tnum">${pxTxt}${vs200Txt}${asof ? `<span class="muted small">${esc(asof)} 기준</span>` : ''}</div>
              </div>
              <div class="ichart-mount" data-sym="${esc(sym)}" data-grid="0" data-qmode="1" data-asof="${esc(asof || '')}" data-days="${esc(String(blk.days || 120))}" data-anns="${annsAttr}"></div>
              ${blk.caption ? `<figcaption class="claim-cap">${rt(blk.caption)}</figcaption>` : ''}
            </figure>`;
        }
        const st = E.stockStats(sym);
        const myCnt = lines.filter(l => l.ticker === sym).length;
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
            ${blk.caption ? `<figcaption class="claim-cap">${rt(blk.caption)}</figcaption>` : ''}
          </figure>`;
      }

      case 'chart_grid': {
        // 과거 발행본 하위 호환: chart_grid 내부 차트도 1열 전체 폭(chart_single과 동일 폭·높이)으로 세로 스택 렌더링
        const stacked = (blk.items || []).map(it => {
          const sym = it.symbol;
          const annsAttr = esc(JSON.stringify(it.annotations || []));
          if (isQ) {
            const rel = snap?.rel?.[sym];
            return `
              <figure class="fig sb-chart-fig">
                <div class="ichart-head">
                  <div class="ichart-id">
                    <b>${esc(sym)}</b>
                    <span class="muted small">${esc(it.title || S.UNIVERSE[sym]?.name || '')}</span>
                  </div>
                  <div class="ichart-meta tnum">
                    ${rel?.close != null ? `<span class="ichart-px">${E.fmtPrice(sym, rel.close)}</span>` : ''}
                    ${rel?.vs200_pct != null ? `<span class="${rel.vs200_pct >= 0 ? 'up' : 'down'}">200일선 ${E.fmtPct(rel.vs200_pct)}</span>` : ''}
                  </div>
                </div>
                <div class="ichart-mount" data-sym="${esc(sym)}" data-grid="0" data-qmode="1" data-asof="${esc(asof || '')}" data-days="${esc(String(it.days || 120))}" data-anns="${annsAttr}"></div>
                ${it.note ? `<figcaption>${rt(it.note)}</figcaption>` : ''}
              </figure>`;
          }
          const st = E.stockStats(sym);
          const myCnt = lines.filter(l => l.ticker === sym).length;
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
              ${it.note ? `<figcaption>${rt(it.note)}</figcaption>` : ''}
            </figure>`;
        }).join('');
        return `
          <div class="sb-cgrid-stack">
            ${stacked}
            ${blk.caption ? `<p class="sb-stack-cap">${rt(blk.caption)}</p>` : ''}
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
        const retColLabel = blk.return_col_label || (mode === 'quarterly' ? '분기 SPY 대비' : '4주 SPY 대비');
        const bodyRows = rows.map(r => {
          const tk = String(r.ticker || '').trim();
          const exVal = r.ex_spy_q ?? r.ex_spy_3m ?? r.ex_spy_1m ?? r.ex_spy_4w ?? r.rel_4w;
          const exNum = Number(exVal);
          const exCls = !Number.isNaN(exNum) ? (exNum >= 0 ? 'up' : 'down') : '';
          const cls = String(r.classification || '후보에도 없었다');
          const cause = String(r.cause || '');
          const why = String(r.why_up || '');
          const citeRaw = r.cite ?? r.source ?? '';
          const citeHtml = Array.isArray(citeRaw)
            ? (citeRaw.length ? `<div class="ms-cite">출처: ${rt(citeRaw.map(c => `[${c}]`).join(''))}</div>` : '')
            : (String(citeRaw).trim() ? `<div class="ms-cite">출처: ${rt(String(citeRaw).trim())}</div>` : '');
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
                ${citeHtml}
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
                    <th class="r">${esc(retColLabel)}</th>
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
              ${blk.caption ? `<figcaption>${rt(blk.caption)}</figcaption>` : ''}
            </figure>`;
        }
        const cols = blk.columns || [];
        const pbColIdx = isQ ? cols.findIndex(c => /갈래|플레이북|시나리오/.test(String(c || ''))) : -1;
        const probColIdx = isQ ? cols.findIndex(c => /확률/.test(String(c || ''))) : -1;
        const stateColIdx = isQ ? cols.findIndex(c => /상태/.test(String(c || ''))) : -1;
        return `
          <figure class="fig sb-table-fig">
            ${blk.title ? `<div class="sb-fig-title">${esc(blk.title)}</div>` : ''}
            <div class="table-scroll">
              <table class="simple">
                <thead><tr>${cols.map(c => `<th>${esc(c)}</th>`).join('')}</tr></thead>
                <tbody>${(blk.rows || []).map(r => {
                  const rowCells = Array.isArray(r) ? r : (Array.isArray(r?.cells) ? r.cells : []);
                  const rowCites = (!Array.isArray(r) && Array.isArray(r?.cite) && r.cite.length) ? r.cite : null;
                  const rowPbId = (pbColIdx >= 0 && rowCells.length) ? String(rowCells[pbColIdx] ?? '').trim().toUpperCase() : '';
                  const matchedPb = rowPbId && pbProbMap && Object.prototype.hasOwnProperty.call(pbProbMap, rowPbId) ? rowPbId : '';
                  return `<tr>${rowCells.map((cell, i) => {
                    let displayCell = cell;
                    if (matchedPb && i === probColIdx && pbProbMap[matchedPb] !== undefined) {
                      displayCell = typeof cell === 'string' && cell.includes('%') ? `${pbProbMap[matchedPb]}%` : pbProbMap[matchedPb];
                    } else if (matchedPb && i === stateColIdx && pbStateMap && pbStateMap[matchedPb]) {
                      displayCell = pbStateMap[matchedPb];
                    }
                    const raw = String(displayCell ?? '').trim();
                    const mSym = (!isQ && i === 0) ? raw.match(/^([A-Z][A-Z0-9=/-]{0,7})(?:\b|\s|$)/) : null;
                    const badge = mSym ? roleBadgeHtml(mSym[1]) : '';
                    const citeTail = (rowCites && i === rowCells.length - 1 && !/\[\d+\]/.test(raw)) ? fmtCiteSups(rowCites, fnPrefix) : '';
                    return `<td${i === 0 ? ' class="tnum"' : ''}>${rt(displayCell)}${badge ? ' ' + badge : ''}${citeTail}</td>`;
                  }).join('')}</tr>`;
                }).join('')}</tbody>
              </table>
            </div>
            ${blk.caption ? `<figcaption>${rt(blk.caption)}</figcaption>` : ''}
          </figure>`;
      }

      case 'stock_metrics': {
        const sym = blk.symbol;
        if (isQ) {
          const rel = snap?.rel?.[sym] || null;
          const fd = snap?.fundamentals?.[sym] || null;
          if (!rel && !fd) return '';
          const axName = blk.axis_name || axisByTicker?.[sym] || '';
          const r3m = rel?.['3m'], r6m = rel?.['6m'];
          const relChips = [
            rel?.close != null ? `<span>${E.fmtPrice(sym, rel.close)}</span>` : '',
            rel?.vs200_pct != null ? `<span class="${rel.vs200_pct >= 0 ? 'up' : 'down'}">200일선 ${E.fmtPct(rel.vs200_pct)}</span>` : '',
            typeof r3m === 'number' ? `<span class="${r3m >= 0 ? 'up' : 'down'}">3M SPY대비 ${r3m >= 0 ? '+' : ''}${r3m.toFixed(1)}%p</span>` : '',
            typeof r6m === 'number' ? `<span class="${r6m >= 0 ? 'up' : 'down'}">6M SPY대비 ${r6m >= 0 ? '+' : ''}${r6m.toFixed(1)}%p</span>` : '',
          ].filter(Boolean).join('');
          const posHtml = rel ? U.posBar(sym, rel) : '';
          const mcHtml = fd ? U.miniChartsPlaceholder(sym, fd) : '';
          if (!posHtml && !mcHtml && !relChips) return '';
          return `
            <figure class="fig fig-stock q-stock-card" data-q-stock="${esc(sym)}">
              <div class="ichart-head compact" style="margin-bottom:10px">
                <div class="ichart-id">
                  <b>${esc(sym)}</b>
                  ${axName ? `<span class="chip">${esc(axName)}</span>` : ''}
                  <span class="muted small">${esc(S.UNIVERSE[sym]?.name || '')}${snap?.asof ? ` · ${esc(snap.asof)} 기준` : ''}</span>
                </div>
                <div class="ichart-meta tnum q-stock-meta">${relChips}</div>
              </div>
              <div class="viz">${posHtml}${mcHtml}</div>
              ${blk.caption ? `<figcaption>${rt(blk.caption)}</figcaption>` : ''}
            </figure>`;
        }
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
            ${blk.caption ? `<figcaption>${rt(blk.caption)}</figcaption>` : ''}
          </figure>`;
      }

      case 'macro_strip':
        return U.macroStripHtml(blk.ids, blk.caption, isQ ? (snap?.macro_atlas || atlas) : (atlas || S.FACTS_STATIC.macro_atlas), mode);

      case 'callout': {
        if (blk.variant === 'rebuttal') {
          return `
            <aside class="rebut-box">
              <div class="rebut-head">
                <span class="rebut-kicker">${isQ ? '반론과 재반박' : '반증 방어 · Tier B'}</span>
                ${!isQ && blk.hypothesis_id ? `<span class="chip">${esc(blk.hypothesis_id)}</span>` : ''}
                <span class="rebut-title">${esc(blk.title || (isQ ? '반대 의견 검증' : '반대 증거 스트레스 테스트'))}</span>
              </div>
              <dl class="rebut-dl">
                <div><dt>${isQ ? '반대 의견' : '반대 신호'}</dt><dd>${rt(blk.counter_evidence || '')}</dd></div>
                <div><dt>${isQ ? '우리 답' : '논리적 반박'}</dt><dd>${rt(blk.rebuttal || '')}</dd></div>
                <div><dt>${isQ ? '우리 답이 틀릴 조건' : '반박 실패 기준선'}</dt><dd class="rebut-trigger">${rt(blk.break_trigger || '')}</dd></div>
              </dl>
            </aside>`;
        }
        if (blk.variant === 'counterview') {
          return `
            <div class="counter-box">
              <div class="counter-title">${esc(blk.title || '반대로 볼 수도 있어요')}</div>
              <p>${rt(blk.text || blk.body || '')}</p>
            </div>`;
        }
        return `
          <div class="opinion red">
            <div class="opinion-head">
              <span class="opinion-label">${esc(blk.title || '[강한 의견 / 레드팀 경고]')}</span>
              ${blk.ticker ? `<span class="tag">${esc(blk.ticker)}</span>` : ''}
            </div>
            <p>${rt(blk.text)}</p>
            ${blk.invalidation_rule ? `<p class="invalid">${isQ ? '이 반론을 거두는 조건 — ' : '반증 기준 — '}${rt(blk.invalidation_rule)}</p>` : ''}
          </div>`;
      }

      // ================= v2.3 분기 저널 새 시각자료 부품 15종 =================
      case 'quarter_strip': {
        const qs = blk.quarters || [];
        if (!qs.length) return '';
        const fmtQVal = (val, basis) => {
          if (typeof val === 'number' && isFinite(val)) {
            const unit = /%p/.test(String(basis || '')) ? '%p' : '%';
            return `${val >= 0 ? '+' : ''}${val.toFixed(2)}${unit}`;
          }
          return basis ? String(basis) : '—';
        };
        return `
          <figure class="fig qv-block qv-qstrip">
            ${blk.title ? `<div class="sb-fig-title">${esc(blk.title)}</div>` : ''}
            <div class="qv-qstrip-grid">
              ${qs.map(item => {
                const hasLegacy = Array.isArray(item.metrics) && item.metrics.length > 0;
                const metricsHtml = hasLegacy
                  ? item.metrics.map(m => {
                    const v = m.fact ? resolveSnapFact(snap, m.fact) : m.val;
                    const disp = (typeof v === 'number') ? fmtSnapVal(v, m.unit || '%') : esc(v ?? '-');
                    const tone = typeof v === 'number' ? (v > 0 ? 'up' : v < 0 ? 'down' : '') : '';
                    return `<div class="qv-qm"><span>${esc(m.name || '')}</span><b class="tnum ${tone}">${disp}${fmtCiteSups(m.cite, fnPrefix)}</b></div>`;
                  }).join('')
                  : [
                    item.spy_q !== undefined ? `<div class="qv-qm"><span>SPY${item.spy_note ? ` (${esc(item.spy_note)})` : ''}</span><b class="tnum ${item.spy_q >= 0 ? 'up' : 'down'}">${item.spy_q >= 0 ? '+' : ''}${Number(item.spy_q).toFixed(2)}%</b></div>` : '',
                    item.leader ? `<div class="qv-qm"><span>1위 · ${esc(item.leader)}</span><b class="tnum ${typeof item.leader_value === 'number' ? (item.leader_value >= 0 ? 'up' : 'down') : ''}">${esc(fmtQVal(item.leader_value, item.leader_basis))}</b></div>` : '',
                    item.laggard ? `<div class="qv-qm"><span>꼴찌 · ${esc(item.laggard)}</span><b class="tnum ${typeof item.laggard_value === 'number' ? (item.laggard_value >= 0 ? 'up' : 'down') : ''}">${esc(fmtQVal(item.laggard_value, item.laggard_basis))}</b></div>` : '',
                  ].filter(Boolean).join('');
                return `
                  <div class="qv-qcard" id="qrev-${esc(item.q || '')}">
                    <div class="qv-qcard-hd">
                      <b class="tnum">${esc(fmtQuarterKr(item.q || ''))}</b>
                      ${fmtCiteSups(item.cite, fnPrefix)}
                    </div>
                    ${item.line ? `<p class="qv-qcard-line">${rt(item.line)}</p>` : ''}
                    <div class="qv-qcard-metrics">${metricsHtml}</div>
                  </div>`;
              }).join('')}
            </div>
            ${blk.caption ? `<figcaption class="claim-cap">${rt(blk.caption)}</figcaption>` : ''}
          </figure>`;
      }

      case 'leadership_heatmap': {
        const qNames = blk.quarters || (snap?.quarters || []).map(x => x.quarter);
        const rows = blk.rows || [];
        if (!rows.length || !qNames.length) return '';
        const qByKey = Object.fromEntries((snap?.quarters || []).map(x => [x.quarter, x]));
        const cellVal = (sym, qk) => {
          const qObj = qByKey[qk];
          if (!qObj) return null;
          if (qObj.sectors?.[sym]?.ex_spy != null) return qObj.sectors[sym].ex_spy;
          if (qObj.indices?.[sym]?.ex_spy != null) return qObj.indices[sym].ex_spy;
          return null;
        };
        const heatBg = (v) => {
          if (v === null || v === undefined) return '';
          const a = Math.min(0.28, Math.max(0.05, Math.abs(v) / 35));
          return v >= 0 ? `background:rgba(29,111,66,${a.toFixed(2)})` : `background:rgba(180,59,59,${a.toFixed(2)})`;
        };
        return `
          <figure class="fig qv-block qv-heatmap">
            ${blk.title ? `<div class="sb-fig-title">${esc(blk.title)}</div>` : ''}
            <div class="table-scroll">
              <table class="simple qv-hm-tbl">
                <thead><tr><th>섹터 · 스타일</th>${qNames.map(q => `<th class="tnum">${esc(q)}</th>`).join('')}</tr></thead>
                <tbody>
                  ${rows.map(sym => `
                    <tr>
                      <td><b>${esc(sym)}</b>${S.UNIVERSE[sym]?.name ? ` <small class="muted">${esc(S.UNIVERSE[sym].name)}</small>` : ''}</td>
                      ${qNames.map(qk => {
                        const v = cellVal(sym, qk);
                        return `<td class="tnum qv-hm-cell ${v > 0 ? 'up' : v < 0 ? 'down' : 'muted'}" style="${heatBg(v)}">${v != null ? `${v >= 0 ? '+' : ''}${v.toFixed(1)}%p` : '-'}</td>`;
                      }).join('')}
                    </tr>`).join('')}
                </tbody>
              </table>
            </div>
            <div class="muted small">시장(SPY) 대비 분기 초과수익(%p) · 초록 = 시장보다 강함, 빨강 = 시장보다 약함</div>
            ${blk.caption ? `<figcaption class="claim-cap">${rt(blk.caption)}</figcaption>` : ''}
          </figure>`;
      }

      case 'belief_vs_outcome': {
        const rows = blk.rows || [];
        if (!rows.length) return '';
        return `
          <figure class="fig qv-block qv-bvo">
            ${blk.title ? `<div class="sb-fig-title">${esc(blk.title)}</div>` : ''}
            <div class="qv-bvo-list">
              ${rows.map(r => {
                const factVal = r.outcome_fact ? resolveSnapFact(snap, r.outcome_fact) : null;
                const factTxt = (factVal != null && typeof factVal !== 'object') ? ` (${fmtSnapVal(factVal, r.unit || '%')})` : '';
                return `
                  <div class="qv-bvo-card" id="qrev-bvo-${esc(r.q || '')}">
                    <div class="qv-bvo-q tnum">${esc(fmtQuarterKr(r.q || ''))}</div>
                    <div class="qv-bvo-pair">
                      <div class="qv-bvo-col"><small class="muted">시장이 믿은 것</small><p>${rt(r.belief || '')}${fmtCiteSups(r.belief_cite, fnPrefix)}</p></div>
                      <div class="qv-bvo-arrow" aria-hidden="true">→</div>
                      <div class="qv-bvo-col"><small class="muted">실제 결과</small><p>${rt(r.outcome || '')}${esc(factTxt)}${fmtCiteSups(r.outcome_cite, fnPrefix)}</p></div>
                    </div>
                    ${r.gap ? `<div class="qv-bvo-gap"><b>간극</b> ${rt(r.gap)}</div>` : ''}
                  </div>`;
              }).join('')}
            </div>
            ${blk.caption ? `<figcaption class="claim-cap">${rt(blk.caption)}</figcaption>` : ''}
          </figure>`;
      }

      case 'earnings_track': {
        const reps = blk.reports || [];
        if (!reps.length) return '';
        const dirMeta = { up: { lbl: '가이던스 상향 ▲', cls: 'up' }, flat: { lbl: '가이던스 유지 ─', cls: 'muted' }, down: { lbl: '가이던스 하향 ▼', cls: 'down' } };
        const rawPeers = Array.isArray(blk.peers) ? blk.peers : [];
        const peerStrs = rawPeers.filter(p => typeof p === 'string');
        const peerObjs = rawPeers.filter(p => p && typeof p === 'object');
        const peersData = (blk.peers_data || []).concat(peerObjs.map(po => {
          const parts = [];
          if (po.quarter) parts.push(po.quarter);
          if (po.report_date) parts.push(po.report_date);
          if (po.reaction) parts.push(`반응 ${po.reaction}`);
          if (po.metric && po.value != null) parts.push(`${po.metric} ${po.value >= 0 ? '+' : ''}${po.value}${po.unit || ''}`);
          if (po.note || po.lens) parts.push(po.note || po.lens);
          return { ticker: po.ticker || '', summary: parts.join(' · ') };
        }));
        const reactTone = (txt) => {
          const s = String(txt || '');
          if (/(?:^|\s|약\s*)\+/.test(s)) return 'up';
          if (/(?:^|\s|약\s*)-/.test(s)) return 'down';
          return 'muted';
        };
        return `
          <figure class="fig qv-block qv-etrack">
            <div class="qv-et-hd">
              <div>
                <div class="sb-fig-title" style="margin:0">${esc(blk.title || `${blk.ticker || ''} 최근 4회 실적 복기`)}</div>
                ${blk.fiscal_note ? `<div class="muted small">${esc(blk.fiscal_note)}</div>` : ''}
                ${peerStrs.length ? `<div class="muted small">비교군: ${esc(peerStrs.join(' · '))}</div>` : ''}
              </div>
              <span class="chip tnum">${esc(blk.ticker || '')} · ${reps.length}개 분기</span>
            </div>
            <div class="qv-et-grid">
              ${reps.map(r => {
                const hasGuideObj = r.guide && typeof r.guide === 'object';
                const g = hasGuideObj ? (dirMeta[String(r.guide.dir || 'flat').toLowerCase()] || dirMeta.flat) : null;
                const guideStr = typeof r.guide === 'string' ? `매출 가이던스 ${r.guide}` : (r.gpm_guide ? `마진 가이던스 ${r.gpm_guide}` : '');
                const rx = r.reaction_ex_spy;
                const rxTxt = typeof rx === 'number' ? `${rx >= 0 ? '▲ +' : '▼ '}${rx.toFixed(1)}%p` : (r.reaction ? String(r.reaction) : '-');
                const rxCls = typeof rx === 'number' ? (rx >= 0 ? 'up' : 'down') : reactTone(r.reaction);
                const rxLabel = typeof rx === 'number' ? '실적 반응(SPY 대비)' : '실적 직후 반응';
                const timingLbl = r.timing ? (r.timing === 'BMO' ? ' · 장 전(당일)' : ' · 장 후(익일)') : '';
                const fcfDef = r.fcf_def || blk.fcf_def || 'ocf_minus_capex';
                const fcfLbl = fcfDef === 'company_adjusted' ? '조정 FCF' : 'FCF (영업현금−설비)';
                const periodLbl = r.fiscal_label || r.quarter || (r.period_end_month ? `${r.period || ''} · ${r.period_end_month}월 결산` : (r.period || ''));
                const dateLbl = r.report_date || r.date || '';
                const revVal = r.rev ?? (r.revenue_b != null ? `$${r.revenue_b}B` : (r.revenue_bn != null ? `$${r.revenue_bn}B` : '-'));
                const revYoy = r.rev_yoy ?? r.revenue_yoy_pct;
                const fcfVal = r.fcf ?? (r.fcf_b != null ? `$${r.fcf_b}B` : (r.fcf_bn != null ? `$${r.fcf_bn}B` : '-'));
                let mLbl = '영업이익률', mVal = '-';
                if (r.gpm_actual_pct != null) {
                  mLbl = '매출총이익률';
                  mVal = r.gpm_underlying_pct != null && r.gpm_underlying_pct !== r.gpm_actual_pct
                    ? `${r.gpm_actual_pct}% (기저 ${r.gpm_underlying_pct}%)`
                    : `${r.gpm_actual_pct}%`;
                } else if (r.non_gaap_op_margin_pct != null && r.gaap_op_margin_pct != null) {
                  mVal = `${r.non_gaap_op_margin_pct}% (GAAP ${r.gaap_op_margin_pct}%)`;
                } else if (r.gaap_opm_pct != null) {
                  mVal = r.adj_ebitda_margin_pct != null ? `${r.gaap_opm_pct}% (EBITDA ${r.adj_ebitda_margin_pct}%)` : `${r.gaap_opm_pct}%`;
                } else if (r.opm_pct != null) {
                  mVal = `${r.opm_pct}%`;
                } else if (r.op_margin != null) {
                  mVal = `${r.op_margin}%`;
                }
                const reviewTxt = r.review || r.lens || r.gaze || '';
                return `
                  <div class="qv-et-card">
                    <div class="qv-et-top tnum">
                      <b>${esc(periodLbl)}</b>
                      <span class="muted small">${esc(dateLbl)}${timingLbl}${fmtCiteSups(r.cite, fnPrefix)}</span>
                    </div>
                    <div class="qv-et-nums tnum">
                      <div><small>매출</small><b>${esc(String(revVal))}${revYoy != null ? ` <em class="${Number(revYoy) >= 0 ? 'up' : 'down'}">(${Number(revYoy) >= 0 ? '+' : ''}${revYoy}%)</em>` : ''}</b></div>
                      <div><small>${mLbl}</small><b>${esc(mVal)}</b></div>
                      <div><small>${fcfLbl}</small><b>${esc(String(fcfVal))}</b></div>
                    </div>
                    <div class="qv-et-badges">
                      ${r.surprise ? `<span class="chip tnum">서프라이즈 ${esc(String(r.surprise))}</span>` : ''}
                      ${g ? `<span class="chip ${g.cls}">${g.lbl}${r.guide?.val ? ` (${esc(String(r.guide.val))})` : ''}</span>` : ''}
                      ${guideStr ? `<span class="chip tnum">${esc(guideStr)}</span>` : ''}
                      ${r.billings_b != null ? `<span class="chip tnum">청구액 $${r.billings_b}B${r.billings_yoy_pct != null ? ` (+${r.billings_yoy_pct}%)` : ''}</span>` : ''}
                    </div>
                    <div class="qv-et-react tnum">
                      <span>${rxLabel}</span>
                      <b class="${rxCls}">${esc(rxTxt)}</b>
                      ${r.est_30d_chg != null ? `<span class="muted small">· 30일 추정 ${Number(r.est_30d_chg) >= 0 ? '+' : ''}${r.est_30d_chg}%</span>` : ''}
                    </div>
                    ${r.quote ? `<blockquote class="qv-et-quote">“${esc(r.quote)}”</blockquote>` : ''}
                    ${reviewTxt ? `<p class="qv-et-rev">${rt(reviewTxt)}</p>` : ''}
                  </div>`;
              }).join('')}
            </div>
            ${blk.next ? `
              <div class="qv-et-viewnote tnum">
                <b>다음 시험 (${esc(blk.next.quarter || '')} · ${esc(blk.next.report_date || '')}):</b>
                가이던스 ${esc(blk.next.gpm_guide || blk.next.guide || '')} · 우리 확인선 <b>${esc(blk.next.our_threshold || '')}</b>${fmtCiteSups(blk.next.cite, fnPrefix)}
              </div>` : ''}
            ${peersData.length ? `
              <div class="qv-et-peers">
                <div class="qv-sub-lbl">같은 기간 비교군 흐름</div>
                ${peersData.map(pd => `
                  <div class="qv-et-peer-row tnum">
                    <b>${esc(pd.ticker || '')}</b>
                    <span class="muted small">${esc(pd.summary || '')}</span>
                  </div>`).join('')}
              </div>` : ''}
            ${(blk.peer_reactions || []).length ? `
              <div class="qv-et-preact tnum">
                <span class="muted small">${esc(blk.peer_reactions_label || '비교군 반응')}</span>
                ${(blk.peer_reactions || []).map(pr => `<span class="${Number(pr.val) >= 0 ? 'up' : 'down'}">${esc(pr.label || '')} ${typeof pr.val === 'number' ? `${pr.val >= 0 ? '+' : ''}${pr.val.toFixed(1)}%p` : esc(String(pr.val || ''))}</span>`).join('')}
              </div>` : ''}
            ${blk.quarter_view_note ? `<div class="qv-et-viewnote muted small"><b>그 분기의 시선:</b> ${rt(blk.quarter_view_note)}</div>` : ''}
            ${blk.note ? `<div class="qv-et-viewnote muted small">${rt(blk.note)}</div>` : ''}
            ${(blk.summary || []).length ? `
              <ul class="qv-et-sum">${(blk.summary || []).map(s => `<li>${rt(s)}</li>`).join('')}</ul>` : ''}
            ${blk.caption ? `<figcaption class="claim-cap">${rt(blk.caption)}</figcaption>` : ''}
          </figure>`;
      }

      case 'causal_chain': {
        let nodes = blk.nodes || [];
        const edges = blk.edges || [];
        const hi = new Set(blk.highlight || []);
        if (!nodes.length && Array.isArray(blk.steps) && blk.steps.length) {
          nodes = blk.steps.map((s, idx) => ({
            id: `s${idx}`,
            label: s.label || '',
            sub: s.text || '',
            hot: Boolean(s.emphasis),
            fork: (idx === blk.steps.length - 1 && blk.branch) ? `<b>${esc(blk.branch.label || '깨지는 경우')}:</b> ${blk.branch.text || ''}` : '',
          }));
        }
        if (!nodes.length) return '';
        const isVert = blk.layout === 'vertical' || Boolean(blk.steps) || nodes.some(n => n.fork || n.hot);
        if (isVert) {
          return `
            <figure class="fig qv-block qv-cchain is-vert">
              ${blk.title ? `<div class="sb-fig-title">${esc(blk.title)}</div>` : ''}
              <div class="qv-cc-vflow">
                ${nodes.map((n, idx) => {
                  const isHot = Boolean(n.hot) || hi.has(n.id);
                  const fv = n.fact ? resolveSnapFact(snap, n.fact) : null;
                  const fvTxt = (fv != null && typeof fv !== 'object') ? fmtSnapVal(fv, n.unit || '') : '';
                  return `
                    <div class="qv-cc-vstep ${isHot ? 'is-hot' : ''}">
                      <div class="qv-cc-vn tnum">${idx + 1}</div>
                      <div class="qv-cc-vbody">
                        <b>${esc(n.label || '')}${fmtCiteSups(n.cite, fnPrefix)}</b>
                        ${n.sub ? `<div class="qv-cc-sub">${rt(n.sub)}</div>` : ''}
                        ${fvTxt ? `<div class="qv-cc-val tnum">${esc(fvTxt)}</div>` : ''}
                      </div>
                    </div>
                    ${n.fork ? `<div class="qv-cc-fork">${rt(n.fork)}</div>` : ''}
                    ${idx < nodes.length - 1 ? '<div class="qv-cc-var">↓</div>' : ''}`;
                }).join('')}
              </div>
              ${blk.caption ? `<figcaption class="claim-cap">${rt(blk.caption)}</figcaption>` : ''}
            </figure>`;
        }
        const edgeByFrom = {};
        edges.forEach(e => { (edgeByFrom[e.from] = edgeByFrom[e.from] || []).push(e); });
        return `
          <figure class="fig qv-block qv-cchain">
            ${blk.title ? `<div class="sb-fig-title">${esc(blk.title)}</div>` : ''}
            <div class="qv-cc-flow">
              ${nodes.map((n, idx) => {
                const fv = n.fact ? resolveSnapFact(snap, n.fact) : null;
                const fvTxt = (fv != null && typeof fv !== 'object') ? fmtSnapVal(fv, n.unit || '') : '';
                const nextEdge = (edgeByFrom[n.id] || [])[0];
                return `
                  <div class="qv-cc-node ${hi.has(n.id) ? 'is-hi' : ''}">
                    ${hi.has(n.id) ? '<span class="qv-cc-now">지금 여기</span>' : `<span class="qv-cc-step tnum">0${idx + 1}</span>`}
                    <div class="qv-cc-lbl">${esc(n.label || '')}${fmtCiteSups(n.cite, fnPrefix)}</div>
                    ${n.sub ? `<div class="qv-cc-sub">${rt(n.sub)}</div>` : ''}
                    ${fvTxt ? `<div class="qv-cc-val tnum">${esc(fvTxt)}</div>` : ''}
                  </div>
                  ${idx < nodes.length - 1 ? `<div class="qv-cc-arrow"><span>→</span>${nextEdge?.label ? `<small>${esc(nextEdge.label)}</small>` : ''}</div>` : ''}`;
              }).join('')}
            </div>
            ${blk.caption ? `<figcaption class="claim-cap">${rt(blk.caption)}</figcaption>` : ''}
          </figure>`;
      }

      case 'cash_clock': {
        const rows = blk.rows || [];
        if (!rows.length) return '';
        const hasSharedAxis = Boolean(blk.shared_timeline) || rows.some(r => Array.isArray(r.bars));
        if (hasSharedAxis) {
          const maxM = Number(blk.max_months) || 36;
          const ticks = blk.ticks || [0, Math.round(maxM / 3), Math.round(maxM * 2 / 3), maxM];
          return `
            <figure class="fig qv-block qv-cclock is-shared">
              ${blk.title ? `<div class="sb-fig-title">${esc(blk.title)}</div>` : ''}
              <div class="qv-ccl-shared">
                ${rows.map(r => `
                  <div class="qv-ccls-row">
                    <div class="qv-ccls-name"><b>${esc(r.name || r.ticker || '')}</b></div>
                    <div class="qv-ccls-track">
                      ${(r.bars || []).map(bar => {
                        const left = Math.max(0, Math.min(100, (Number(bar.start || 0) / maxM) * 100));
                        const w = Math.max(4, Math.min(100 - left, ((Number(bar.end || maxM) - Number(bar.start || 0)) / maxM) * 100));
                        const cls = bar.dir === 'in' ? 'is-in' : 'is-out';
                        return `<div class="qv-ccls-bar ${cls}" style="left:${left.toFixed(1)}%;width:${w.toFixed(1)}%" title="${esc(bar.label || '')}"><span>${esc(bar.label || '')}${fmtCiteSups(bar.cite, fnPrefix)}</span></div>`;
                      }).join('')}
                    </div>
                  </div>`).join('')}
                <div class="qv-ccls-axis tnum">
                  ${ticks.map(t => `<span>${t === 0 ? '주문' : `${t}개월`}</span>`).join('')}
                </div>
              </div>
              ${blk.caption ? `<figcaption class="claim-cap">${rt(blk.caption)}</figcaption>` : ''}
            </figure>`;
        }
        return `
          <figure class="fig qv-block qv-cclock">
            ${blk.title ? `<div class="sb-fig-title">${esc(blk.title)}</div>` : ''}
            <div class="qv-ccl-list">
              ${rows.map(r => `
                <div class="qv-ccl-row">
                  <div class="qv-ccl-tk"><b>${esc(r.ticker || '')}</b>${r.name ? `<small class="muted">${esc(r.name)}</small>` : ''}</div>
                  <div class="qv-ccl-lanes">
                    <div class="qv-ccl-lane is-out">
                      <span class="qv-ccl-tag">돈이 나감</span>
                      <div class="qv-ccl-pills">
                        ${(r.out || []).map(p => `<span class="qv-ccl-pill tnum"><b>${esc(p.t || '')}</b> ${esc(p.amt || '')} <small>${esc(p.label || '')}</small>${fmtCiteSups(p.cite, fnPrefix)}</span>`).join('') || '<span class="muted small">-</span>'}
                      </div>
                    </div>
                    <div class="qv-ccl-lane is-in">
                      <span class="qv-ccl-tag">돈이 들어옴</span>
                      <div class="qv-ccl-pills">
                        ${(r.in || []).map(p => `<span class="qv-ccl-pill tnum"><b>${esc(p.t || '')}</b> ${esc(p.amt || '')} <small>${esc(p.label || '')}</small>${fmtCiteSups(p.cite, fnPrefix)}</span>`).join('') || '<span class="muted small">-</span>'}
                      </div>
                    </div>
                  </div>
                </div>`).join('')}
            </div>
            ${blk.caption ? `<figcaption class="claim-cap">${rt(blk.caption)}</figcaption>` : ''}
          </figure>`;
      }

      case 'supply_map': {
        const tiers = blk.tiers || [];
        if (!tiers.length) return '';
        return `
          <figure class="fig qv-block qv-smap">
            ${blk.title ? `<div class="sb-fig-title">${esc(blk.title)}</div>` : ''}
            <div class="qv-sm-grid">
              ${tiers.map((tier, idx) => `
                <div class="qv-sm-tier">
                  <div class="qv-sm-thead"><span class="tnum">0${idx + 1}</span><b>${esc(tier.name || '')}</b></div>
                  <div class="qv-sm-nodes">
                    ${(tier.nodes || []).map(n => `
                      <div class="qv-sm-node ${n.bottleneck ? 'is-bn' : ''} ${n.is_subject ? 'is-me' : ''}">
                        <div class="qv-sm-nhd">
                          ${n.ticker ? `<b class="tnum">${esc(n.ticker)}</b>` : ''}
                          <span>${esc(n.label || '')}${fmtCiteSups(n.cite, fnPrefix)}</span>
                          ${n.bottleneck ? '<span class="qv-bn-chip">병목</span>' : ''}
                        </div>
                        ${n.note ? `<div class="qv-sm-note">${rt(n.note)}</div>` : ''}
                      </div>`).join('')}
                  </div>
                </div>`).join('')}
            </div>
            ${blk.caption ? `<figcaption class="claim-cap">${rt(blk.caption)}</figcaption>` : ''}
          </figure>`;
      }

      case 'reaction_map': {
        const hi = new Set(blk.highlight || []);
        let pts = Array.isArray(blk.points) ? blk.points.filter(p => typeof p.x === 'number' && typeof p.y === 'number') : [];
        if (!pts.length && Array.isArray(blk.items)) {
          pts = blk.items.map(tk => {
            const y = snap?.rel?.[tk]?.['3m'];
            const est = snap?.estimates?.[tk];
            const x = typeof est?.chg_3m_pct === 'number' ? est.chg_3m_pct : (typeof blk.x_values?.[tk] === 'number' ? blk.x_values[tk] : null);
            return (typeof x === 'number' && typeof y === 'number') ? { ticker: tk, x, y } : null;
          }).filter(Boolean);
        }
        if (!pts.length) return `<p class="muted small">반응 지도 자료가 없어요.</p>`;
        const med = (arr) => { const s = [...arr].sort((a, b) => a - b); const m = Math.floor(s.length / 2); return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };
        const mx = med(pts.map(p => p.x)), my = med(pts.map(p => p.y));
        const xs = pts.map(p => p.x), ys = pts.map(p => p.y);
        const xPad = Math.max(2, (Math.max(...xs) - Math.min(...xs)) * 0.22);
        const yPad = Math.max(3, (Math.max(...ys) - Math.min(...ys)) * 0.22);
        const xLo = Math.min(...xs) - xPad, xHi = Math.max(...xs) + xPad;
        const yLo = Math.min(...ys) - yPad, yHi = Math.max(...ys) + yPad;
        const W = 560, H = 300, pL = 52, pR = 24, pT = 22, pB = 38;
        const sx = (v) => pL + ((v - xLo) / (xHi - xLo || 1)) * (W - pL - pR);
        const sy = (v) => pT + (1 - (v - yLo) / (yHi - yLo || 1)) * (H - pT - pB);
        const cx = sx(mx), cy = sy(my);
        return `
          <figure class="fig qv-block qv-rmap">
            ${blk.title ? `<div class="sb-fig-title">${esc(blk.title)}</div>` : ''}
            <svg viewBox="0 0 ${W} ${H}" class="qv-svg" role="img" aria-label="비교군 반응 지도">
              <rect x="${pL}" y="${pT}" width="${W - pL - pR}" height="${H - pT - pB}" fill="var(--bg)" stroke="var(--border)"/>
              <rect x="${cx.toFixed(1)}" y="${cy.toFixed(1)}" width="${(W - pR - cx).toFixed(1)}" height="${(H - pB - cy).toFixed(1)}" fill="rgba(30,58,95,0.07)"/>
              <line x1="${cx.toFixed(1)}" y1="${pT}" x2="${cx.toFixed(1)}" y2="${H - pB}" stroke="var(--caption)" stroke-dasharray="4 3"/>
              <line x1="${pL}" y1="${cy.toFixed(1)}" x2="${W - pR}" y2="${cy.toFixed(1)}" stroke="var(--caption)" stroke-dasharray="4 3"/>
              <text x="${W - pR - 6}" y="${pT + 14}" text-anchor="end" fill="var(--muted)" font-size="10.5">실적↑ · 이미 반응함</text>
              <text x="${W - pR - 6}" y="${H - pB - 8}" text-anchor="end" fill="var(--accent)" font-size="11" font-weight="700">실적↑ · 아직 반응 안 함</text>
              <text x="${pL + 6}" y="${pT + 14}" text-anchor="start" fill="var(--muted)" font-size="10.5">추정↓ · 주가만 먼저 뜀</text>
              <text x="${pL + 6}" y="${H - pB - 8}" text-anchor="start" fill="var(--muted)" font-size="10.5">둘 다 약함</text>
              ${pts.map(p => {
                const px = sx(p.x), py = sy(p.y), isHi = hi.has(p.ticker);
                return `<g>
                  <circle cx="${px.toFixed(1)}" cy="${py.toFixed(1)}" r="${isHi ? 6.5 : 4.5}" fill="${isHi ? '#1E3A5F' : '#8E8D86'}" stroke="#FFFFFF" stroke-width="1.5"/>
                  <text x="${(px + (px > W - 165 ? -9 : 9)).toFixed(1)}" y="${(py + 3.5).toFixed(1)}" text-anchor="${px > W - 165 ? 'end' : 'start'}" fill="${isHi ? '#1E3A5F' : 'var(--text)'}" font-size="${isHi ? 11.5 : 10.5}" font-weight="${isHi ? 700 : 500}">${esc(p.ticker)} (${p.x >= 0 ? '+' : ''}${p.x.toFixed(1)}%, ${p.y >= 0 ? '+' : ''}${p.y.toFixed(1)}%p)</text>
                </g>`;
              }).join('')}
              <text x="${(pL + W - pR) / 2}" y="${H - 8}" text-anchor="middle" fill="var(--muted)" font-size="11">${esc(blk.x_label || '최근 3개월 이익 추정치 변화(%)')}</text>
              <text x="14" y="${(pT + H - pB) / 2}" text-anchor="middle" fill="var(--muted)" font-size="11" transform="rotate(-90 14 ${(pT + H - pB) / 2})">${esc(blk.y_label || '3개월 SPY 대비(%p)')}</text>
            </svg>
            ${blk.peer_group_label ? `<div class="muted small">비교군: ${esc(blk.peer_group_label)}${blk.peer_group_type === 'mega_cap_top10' ? ' (초대형 비교군)' : ''}</div>` : ''}
            ${blk.fallback_note ? `<div class="muted small">${esc(blk.fallback_note)}</div>` : ''}
            ${blk.caption ? `<figcaption class="claim-cap">${rt(blk.caption)}</figcaption>` : ''}
          </figure>`;
      }

      case 'est_vs_price': {
        const tk = blk.ticker || '';
        const days = Math.max(20, Math.min(300, Number(blk.days) || 120));
        let pPts = blk.series?.price || [];
        if (!pPts.length && snap?.series?.[tk]?.length) {
          pPts = snap.series[tk].slice(-days).map(r => [r[0], r.length >= 5 ? r[4] : r[1]]);
        }
        const ePts = blk.series?.est || snap?.estimates?.[tk]?.history || [];
        if (pPts.length < 2) return `<p class="muted small">${esc(tk)} 주가 시계열이 없어요.</p>`;
        const norm = (arr) => {
          const b0 = Number(arr[0][1]) || 1;
          return arr.map(([t, v], i) => ({ t, i, v: (Number(v) / b0) * 100 }));
        };
        const np = norm(pPts);
        const ne = ePts.length >= 2 ? norm(ePts) : [];
        const allV = np.map(x => x.v).concat(ne.map(x => x.v), [100]);
        const yLo = Math.min(...allV) - 4, yHi = Math.max(...allV) + 4;
        const W = 560, H = 210, pL = 44, pR = 20, pT = 16, pB = 26;
        const sx = (i, n) => pL + (n > 1 ? (i / (n - 1)) * (W - pL - pR) : 0);
        const sy = (v) => pT + (1 - (v - yLo) / (yHi - yLo || 1)) * (H - pT - pB);
        const poly = (arr) => arr.map((p, i) => `${sx(i, arr.length).toFixed(1)},${sy(p.v).toFixed(1)}`).join(' ');
        const y100 = sy(100).toFixed(1);
        return `
          <figure class="fig qv-block qv-evp">
            ${blk.title ? `<div class="sb-fig-title">${esc(blk.title)}</div>` : ''}
            <div class="cmp-legend">
              <span class="cmp-key cmp-k0"><i></i>${esc(tk)} 주가 (시작 = 100)</span>
              ${ne.length ? `<span class="cmp-key cmp-k1"><i></i>다음 해 추정 EPS (시작 = 100)</span>` : `<span class="muted small">추정 EPS 이력 누적 중 (${ePts.length}일)</span>`}
            </div>
            <svg viewBox="0 0 ${W} ${H}" class="qv-svg" role="img" aria-label="${esc(tk)} 추정치와 주가 비교">
              <line x1="${pL}" y1="${y100}" x2="${W - pR}" y2="${y100}" stroke="var(--border)" stroke-dasharray="3 3"/>
              <text x="${pL - 6}" y="${(+y100 + 3).toFixed(1)}" text-anchor="end" fill="var(--muted)" font-size="10">100</text>
              <polyline fill="none" stroke="#1E3A5F" stroke-width="2" points="${poly(np)}"/>
              ${ne.length ? `<polyline fill="none" stroke="#9A6B2F" stroke-width="2" stroke-dasharray="5 3" points="${poly(ne)}"/>` : ''}
              <text x="${pL}" y="${H - 6}" fill="var(--muted)" font-size="10">${esc(np[0].t)}</text>
              <text x="${W - pR}" y="${H - 6}" text-anchor="end" fill="var(--muted)" font-size="10">${esc(np[np.length - 1].t)}</text>
            </svg>
            ${blk.peer_group_label ? `<div class="muted small">비교군: ${esc(blk.peer_group_label)}${blk.peer_group_type === 'mega_cap_top10' ? ' (초대형 비교군)' : ''}</div>` : ''}
            ${blk.fallback_note ? `<div class="muted small">${esc(blk.fallback_note)}</div>` : ''}
            ${blk.caption ? `<figcaption class="claim-cap">${rt(blk.caption)}</figcaption>` : ''}
          </figure>`;
      }

      case 'filing_excerpt': {
        const rows = blk.rows || [];
        const excerpts = Array.isArray(blk.excerpts) ? blk.excerpts : [];
        const fLines = Array.isArray(blk.lines) ? blk.lines : [];
        const fItems = Array.isArray(blk.items) ? blk.items : [];
        let tblHtml = '';
        if (rows.length) {
          tblHtml = `
            <div class="table-scroll">
              <table class="simple qv-fl-tbl">
                <thead><tr><th>항목</th><th>이번</th><th>전년 · 기준</th></tr></thead>
                <tbody>${rows.map(r => `<tr><td>${esc(r[0] || '')}</td><td class="tnum"><b>${esc(r[1] ?? '')}</b>${fmtCiteSups(r[3], fnPrefix)}</td><td class="tnum muted">${esc(r[2] ?? '')}</td></tr>`).join('')}</tbody>
              </table>
            </div>`;
        } else if (excerpts.length) {
          const hasDate = excerpts.some(e => e.date);
          tblHtml = `
            <div class="table-scroll">
              <table class="simple qv-fl-tbl">
                <thead><tr>${hasDate ? '<th>날짜</th>' : ''}<th>항목</th><th>공시 내용</th><th>의미</th></tr></thead>
                <tbody>${excerpts.map(e => `<tr>${hasDate ? `<td class="tnum">${esc(e.date || '')}</td>` : ''}<td><b>${esc(e.label || '')}</b></td><td class="tnum">${esc(e.text || '')}</td><td class="muted">${rt(e.meaning || '')}</td></tr>`).join('')}</tbody>
              </table>
            </div>`;
        } else if (fLines.length || fItems.length) {
          const pairs = fLines.length ? fLines.map(x => [x.label, x.value]) : fItems.map(x => [x.label, x.text]);
          tblHtml = `
            <div class="table-scroll">
              <table class="simple qv-fl-tbl">
                <thead><tr><th>항목</th><th>공시 수치</th></tr></thead>
                <tbody>${pairs.map(([k, v]) => `<tr><td>${esc(k || '')}</td><td class="tnum"><b>${esc(String(v ?? ''))}</b></td></tr>`).join('')}</tbody>
              </table>
            </div>`;
        }
        const band = blk.band || null;
        const bandHtml = band ? `
          <div class="qv-fl-why tnum">
            <b>확인선 대조:</b> 직전 실적 ${esc(String(band.last_actual))}${esc(band.unit || '')} → 가이던스 ${esc(String(band.guide_low))}~${esc(String(band.guide_high))}${esc(band.unit || '')} · <b>우리 문턱 ${esc(String(band.threshold))}${esc(band.unit || '')}</b> (상단 대비 +${esc(String(band.threshold_vs_guide_top_pct))}%, 지난 4분기 상회 폭 ${esc(band.past_4q_beat_range_pct || '')})
          </div>` : '';
        return `
          <aside class="qv-filing">
            <div class="qv-fl-hd">
              <div><span class="chip">공시 발췌</span> <b>${esc(blk.doc || blk.source || blk.title || '')}</b></div>
              <span class="muted small tnum">${esc(blk.date || '')}${fmtCiteSups(blk.cite, fnPrefix)}</span>
            </div>
            ${tblHtml}
            ${bandHtml}
            ${blk.quote ? `<blockquote class="qv-fl-quote">“${esc(blk.quote)}”</blockquote>` : ''}
            ${blk.why ? `<div class="qv-fl-why"><b>왜 중요한가</b> ${rt(blk.why)}</div>` : ''}
            ${blk.caption ? `<div class="qv-fl-why">${rt(blk.caption)}</div>` : ''}
          </aside>`;
      }

      case 'scenario_map': {
        // 가로: 미국 2년물(%), 세로: 하이일드 가산금리(%) 4갈래 영역 지도
        const xCut = Number(blk.x_cut) || 4.45;
        const yCut = Number(blk.y_cut) || 4.00;
        const xLo = 3.6, xHi = 5.2, yLo = 2.6, yHi = 5.2;
        const W = 560, H = 290, pL = 50, pR = 20, pT = 18, pB = 34;
        const sx = (v) => pL + (Math.max(0, Math.min(1, (v - xLo) / (xHi - xLo))) * (W - pL - pR));
        const sy = (v) => pT + (1 - Math.max(0, Math.min(1, (v - yLo) / (yHi - yLo)))) * (H - pT - pB);
        const cx = sx(xCut), cy = sy(yCut);
        const lastOf = (sym, fb) => {
          const s = snap?.series?.[sym];
          if (Array.isArray(s) && s.length) { const last = s[s.length - 1]; return Number(last.length >= 5 ? last[4] : last[1]); }
          return fb;
        };
        const curX = Number(blk.current_x ?? lastOf('US02Y', 4.74));
        const curY = Number(blk.current_y ?? lastOf('BAMLH0A0HYM2', 3.76));
        const trail = Array.isArray(blk.trail) ? blk.trail : [];
        return `
          <figure class="fig qv-block qv-scenmap">
            ${blk.title ? `<div class="sb-fig-title">${esc(blk.title)}</div>` : ''}
            <svg viewBox="0 0 ${W} ${H}" class="qv-svg" role="img" aria-label="네 갈래 시나리오 지도">
              <rect x="${pL}" y="${pT}" width="${(cx - pL).toFixed(1)}" height="${(cy - pT).toFixed(1)}" fill="rgba(140,114,80,0.12)"/>
              <rect x="${cx.toFixed(1)}" y="${pT}" width="${(W - pR - cx).toFixed(1)}" height="${(cy - pT).toFixed(1)}" fill="rgba(158,90,90,0.12)"/>
              <rect x="${pL}" y="${cy.toFixed(1)}" width="${(cx - pL).toFixed(1)}" height="${(H - pB - cy).toFixed(1)}" fill="rgba(107,123,140,0.10)"/>
              <rect x="${cx.toFixed(1)}" y="${cy.toFixed(1)}" width="${(W - pR - cx).toFixed(1)}" height="${(H - pB - cy).toFixed(1)}" fill="rgba(30,58,95,0.09)"/>
              <rect x="${pL}" y="${pT}" width="${W - pL - pR}" height="${H - pT - pB}" fill="none" stroke="var(--border)"/>
              <line x1="${cx.toFixed(1)}" y1="${pT}" x2="${cx.toFixed(1)}" y2="${H - pB}" stroke="var(--caption)" stroke-dasharray="4 3"/>
              <line x1="${pL}" y1="${cy.toFixed(1)}" x2="${W - pR}" y2="${cy.toFixed(1)}" stroke="var(--caption)" stroke-dasharray="4 3"/>
              <text x="${pL + 8}" y="${pT + 18}" fill="#7C531E" font-size="11.5" font-weight="700">경기 둔화 (SLOWDOWN)</text>
              <text x="${W - pR - 8}" y="${pT + 18}" text-anchor="end" fill="#991B1B" font-size="11.5" font-weight="700">신용 경색 (STRESS)</text>
              <text x="${pL + 8}" y="${H - pB - 10}" fill="#536578" font-size="11.5" font-weight="700">금리 전환 (PIVOT)</text>
              <text x="${W - pR - 8}" y="${H - pB - 10}" text-anchor="end" fill="#1E3A5F" font-size="11.5" font-weight="700">가장 유력한 길 (BASE)</text>
              ${trail.length >= 2 ? `<polyline fill="none" stroke="#1E3A5F" stroke-width="1.6" stroke-dasharray="3 2" points="${trail.map(pt => `${sx(pt.x).toFixed(1)},${sy(pt.y).toFixed(1)}`).join(' ')}"/>` : ''}
              <circle cx="${sx(curX).toFixed(1)}" cy="${sy(curY).toFixed(1)}" r="6.5" fill="#1E3A5F" stroke="#FFFFFF" stroke-width="2"/>
              <text x="${(sx(curX) - 8).toFixed(1)}" y="${(sy(curY) - 10).toFixed(1)}" text-anchor="end" fill="#1E3A5F" font-size="11" font-weight="700">지금 (${curX.toFixed(2)}% / ${curY.toFixed(2)}%)</text>
              <text x="${(pL + W - pR) / 2}" y="${H - 7}" text-anchor="middle" fill="var(--muted)" font-size="11">미국 2년물 금리 (%) · 경계 ${xCut}%</text>
              <text x="14" y="${(pT + H - pB) / 2}" text-anchor="middle" fill="var(--muted)" font-size="11" transform="rotate(-90 14 ${(pT + H - pB) / 2})">하이일드 가산금리 (%) · 경계 ${yCut}%</text>
            </svg>
            ${blk.caption ? `<figcaption class="claim-cap">${rt(blk.caption)}</figcaption>` : ''}
          </figure>`;
      }

      case 'threshold_gauges':
      case 'threshold_gauge': {
        let items = Array.isArray(blk.items) ? blk.items : [];
        if (!items.length && Array.isArray(blk.gauges) && blk.gauges.length) {
          items = blk.gauges.map(g => {
            const dirTxt = g.direction === 'above' ? '이상' : '이하';
            return {
              target: g.id || g.label,
              label: g.label || g.id || '',
              current: g.current,
              nearest: Boolean(g.nearest),
              distance_note: g.distance_note || '',
              rule: g.rule || '',
              cite: g.cite,
              thresholds: [{ val: Number(g.threshold), label: `문턱 ${g.threshold} ${dirTxt}${g.rule ? ` (${g.rule})` : ''}` }],
            };
          });
        }
        if (!items.length && qDoc?.playbooks) {
          const byT = {};
          const snaps = ap?.condition_snapshots || {};
          qDoc.playbooks.forEach(pb => {
            const conds = [...(pb.kill_switch?.price || []), ...(pb.kill_switch?.auto || []), ...(pb.activation_trigger?.auto || [])];
            conds.forEach(c => {
              if (!c?.target || c.level == null) return;
              if (blk.target && c.target !== blk.target) return;
              const rec = (byT[c.target] = byT[c.target] || { target: c.target, label: c.target, current: snaps[c.id]?.current_value ?? snap?.rel?.[c.target]?.close ?? null, thresholds: [] });
              if (rec.current == null && snap?.series?.[c.target]?.length) {
                const last = snap.series[c.target][snap.series[c.target].length - 1];
                rec.current = Number(last.length >= 5 ? last[4] : last[1]);
              }
              rec.thresholds.push({ val: Number(c.level), label: `${qPathShort(pb.id)} ${c.level}`, playbook: pb.id });
            });
          });
          items = Object.values(byT).slice(0, 4);
        }
        if (!items.length) return '';
        return `
          <figure class="fig qv-block qv-tgauge">
            ${blk.title ? `<div class="sb-fig-title">${esc(blk.title)}</div>` : ''}
            <div class="qv-tg-list">
              ${items.map(it => {
                const ths = (it.thresholds || []).filter(t => isFinite(Number(t.val)));
                const vals = ths.map(t => Number(t.val)).concat(isFinite(Number(it.current)) ? [Number(it.current)] : []);
                if (!vals.length) return '';
                const lo = Math.min(...vals), hi = Math.max(...vals), pad = Math.max(0.02, (hi - lo) * 0.25);
                const minV = lo - pad, maxV = hi + pad, span = maxV - minV || 1;
                const pos = (v) => Math.max(4, Math.min(96, ((v - minV) / span) * 100));
                return `
                  <div class="qv-tg-row ${it.nearest ? 'is-nearest' : ''}">
                    <div class="qv-tg-head tnum">
                      <b>${esc(it.label || it.target || '')}${fmtCiteSups(it.cite, fnPrefix)} ${it.nearest ? '<span class="chip qbadge-warn">가장 가까움</span>' : ''}</b>
                      <span>현재 <b>${it.current != null ? esc(String(it.current)) : '-'}${esc(it.unit || '')}</b>${it.distance_note ? ` <small class="muted">(거리 ${esc(it.distance_note)})</small>` : ''}</span>
                    </div>
                    <div class="qv-tg-track">
                      ${ths.map(t => `<span class="qv-tg-tick" style="left:${pos(Number(t.val)).toFixed(1)}%" title="${esc(t.label)}"><i></i><em class="tnum">${esc(String(t.val))}</em></span>`).join('')}
                      ${it.current != null ? `<span class="qv-tg-cur" style="left:${pos(Number(it.current)).toFixed(1)}%"></span>` : ''}
                    </div>
                    <div class="qv-tg-legend">${ths.map(t => `<span class="chip tnum">${esc(t.label || String(t.val))}</span>`).join('')}</div>
                  </div>`;
              }).join('')}
            </div>
            ${blk.caption ? `<figcaption class="claim-cap">${rt(blk.caption)}</figcaption>` : ''}
          </figure>`;
      }

      case 'quarter_calendar': {
        const evs = blk.events || [];
        if (!evs.length) return '';
        return `
          <figure class="fig qv-block qv-qcal">
            ${blk.title ? `<div class="sb-fig-title">${esc(blk.title)}</div>` : ''}
            <div class="qv-cal-list">
              ${evs.map(e => `
                <div class="qv-cal-row">
                  <div class="qv-cal-date tnum">${esc(e.date || '')}</div>
                  <div class="qv-cal-main">
                    <div class="qv-cal-name"><b>${esc(e.name || '')}</b>${(e.tests || []).map(p => `<span class="qv-pb-pill q-seg-${esc(String(p).toLowerCase())}">${esc(qPathShort(p))}</span>`).join('')}</div>
                    ${e.note ? `<div class="muted small">${rt(e.note)}</div>` : ''}
                  </div>
                </div>`).join('')}
            </div>
            ${blk.caption ? `<figcaption class="claim-cap">${rt(blk.caption)}</figcaption>` : ''}
          </figure>`;
      }

      case 'event_table': {
        const rows = blk.rows || [];
        if (!rows.length) return '';
        return `
          <figure class="fig qv-block qv-evtbl">
            ${blk.title ? `<div class="sb-fig-title">${esc(blk.title)}</div>` : ''}
            <div class="table-scroll">
              <table class="simple">
                <thead><tr><th>이런 일이 생기면</th><th>어느 갈래로 기우나</th><th>해부 대상에 무슨 뜻인가</th><th>다시 볼 것</th></tr></thead>
                <tbody>
                  ${rows.map(r => {
                    const cells = Array.isArray(r) ? r : [r.trigger, r.leans, r.impact, r.watch];
                    return `<tr><td><b>${rt(cells[0] || '')}</b></td><td>${rt(cells[1] || '')}</td><td>${rt(cells[2] || '')}</td><td class="muted">${rt(cells[3] || '')}</td></tr>`;
                  }).join('')}
                </tbody>
              </table>
            </div>
            ${blk.caption ? `<figcaption class="claim-cap">${rt(blk.caption)}</figcaption>` : ''}
          </figure>`;
      }

      case 'rule_line': {
        const txt = blk.text || fmtRuleLineClient(qDoc, blk.playbook_id, blk.kind);
        const kindLbl = blk.kind === 'activate' ? '판이 넘어가는 기준' : '이 길을 접는 기준';
        return `
          <div class="qv-ruleline">
            <span class="qv-rl-tag q-seg-${esc(String(blk.playbook_id || 'base').toLowerCase())}">${esc(qPathShort(blk.playbook_id))} · ${kindLbl}</span>
            <p>${esc(txt)}</p>
          </div>`;
      }

      default:
        return '';
    }
  }

  function lineRowLegacy(l, comment, lines, archivedHits) {
    const hit = (archivedHits || []).find(h => h.line_id === l.id);
    const lp = E.livePosition(l);
    let lvText = '';
    if (l.type === 'hline') lvText = E.fmtPrice(l.ticker, l.price);
    else if (l.type === 'trend' || l.type === 'ray') lvText = `오늘 선 가격 ${E.fmtPrice(l.ticker, E.todayLevel(l))}`;
    else if (l.type === 'zone') lvText = `${E.fmtPrice(l.ticker, Math.min(l.top, l.bottom))} ~ ${E.fmtPrice(l.ticker, Math.max(l.top, l.bottom))}`;
    else if (l.type === 'triangle' && lp.upper != null) lvText = `${E.fmtPrice(l.ticker, lp.lower)} ~ ${E.fmtPrice(l.ticker, lp.upper)}`;
    else lvText = U.TYPE_LABEL[l.type] || l.type;
    const desc = E.shapeDescription(l);
    const stText = hit?.status || lp.label || '참고 도형';
    return `
      <div class="lrow">
        <div class="lrow-head">
          <b class="tk-link" data-chart="${esc(l.ticker)}">${esc(l.ticker)}</b>
          ${U.roleTag(l.legacy_role || l.role)}<span class="type">${U.TYPE_LABEL[l.type] || l.type}</span>
          <span class="lv tnum">${lvText}</span>
          ${U.toneChip(stText, 'neutral')}
        </div>
        <div class="lrow-note">“${esc(desc || '(설명 없음)')}”</div>
        <div class="lrow-comment">${richText(comment, lines)}</div>
      </div>`;
  }

  function lineRowNew(l, sig, lines) {
    let lvText = '';
    if (sig && sig.level != null) lvText = E.fmtPrice(l.ticker, sig.level);
    else if (sig && sig.upper != null && sig.lower != null) lvText = `${E.fmtPrice(l.ticker, sig.lower)} ~ ${E.fmtPrice(l.ticker, sig.upper)}`;
    else if (l.type === 'hline') lvText = E.fmtPrice(l.ticker, l.price);
    else if (l.type === 'trend' || l.type === 'ray') lvText = `오늘 ${E.fmtPrice(l.ticker, E.todayLevel(l))}`;
    else if (l.type === 'zone') lvText = `${E.fmtPrice(l.ticker, Math.min(l.top, l.bottom))} ~ ${E.fmtPrice(l.ticker, Math.max(l.top, l.bottom))}`;
    else lvText = U.TYPE_LABEL[l.type] || l.type;
    const desc = E.shapeDescription(l);
    return `
      <div class="lrow">
        <div class="lrow-head">
          <b class="tk-link" data-chart="${esc(l.ticker)}">${esc(l.ticker)}</b>
          ${U.roleTag(l)}<span class="type">${U.TYPE_LABEL[l.type] || l.type}</span>
          <span class="lv tnum">${lvText}</span>
        </div>
        <div class="wl-chips" style="margin:4px 0">${U.lineVerdictChips(sig, l)}</div>
        ${sig?.meaning_ko ? `<div class="wl-meaning">${esc(sig.meaning_ko)}</div>` : ''}
        <div class="lrow-note">“${esc(desc || '(메모 없음)')}”</div>
      </div>`;
  }

  function buildLinesTodayHtml(factsLinesToday, narrLinesToday, lines, marketDate) {
    if (!Array.isArray(factsLinesToday) && !Array.isArray(narrLinesToday)) return '';
    const groups = Array.isArray(factsLinesToday) ? factsLinesToday : [];
    const narrList = Array.isArray(narrLinesToday) ? narrLinesToday : [];
    if (!groups.length && !narrList.length) {
      return `
        <section class="lines-today-box">
          <div class="lt-head">
            <h2>그어 둔 선이 오늘 말한 것</h2>
            ${marketDate ? `<span class="muted small tnum">${esc(marketDate)} 종가 기준</span>` : ''}
          </div>
          <p class="lt-empty">오늘은 그어 둔 선에서 새로 일어난 일이 없어요.</p>
        </section>`;
    }
    const lineById = Object.fromEntries((lines || []).map(l => [l.id, l]));
    const itemsHtml = groups.map(grp => {
      const tk = grp.ticker;
      const verdicts = Array.isArray(grp.verdicts) ? grp.verdicts : [];
      const narrItem = narrList.find(n => n.ticker === tk) || null;
      const v0 = verdicts[0] || {};
      const col = E.meaningColor(v0.meaning, v0.state);
      const chipsPerVerdict = verdicts.map(v => {
        const lObj = lineById[v.line_id];
        const namePart = v.memo ? v.memo.slice(0, 24) : (lObj ? E.lineTagShort(lObj) : (v.shape_ko || '선'));
        return `<span class="chip">${esc(namePart)}</span> ${U.lineVerdictChips(v, lObj)}`;
      }).join(' ');
      const bodyText = narrItem?.text
        ? richText(narrItem.text, lines)
        : esc(verdicts.map(v => v.meaning_ko).filter(Boolean).join(' · ') || '오늘 새로운 움직임이 포착됐어요.');
      return `
        <div class="lt-item is-${col}">
          <div class="lt-item-top">
            <b class="tk-link" data-chart="${esc(tk)}">${esc(tk)}</b>
            ${chipsPerVerdict}
          </div>
          <p class="lt-item-text">${bodyText}</p>
        </div>`;
    }).join('');
    return `
      <section class="lines-today-box">
        <div class="lt-head">
          <h2>그어 둔 선이 오늘 말한 것</h2>
          ${marketDate ? `<span class="muted small tnum">${esc(marketDate)} 종가 기준</span>` : ''}
        </div>
        <div class="lt-list">${itemsHtml}</div>
      </section>`;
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
      const hits = Array.isArray(S.FACTS_STATIC?.line_hits) ? S.FACTS_STATIC.line_hits : [];
      const prio = { INVALIDATED: 5, BREACH_DAY1: 4, WHIPSAW_RECOVERED: 3, BREAKOUT_UP: 2, IN_BOX: 1 };
      let best = null, bestLine = null;
      for (const l of linked) {
        const h = hits.find(x => x.line_id === l.id);
        if (h && h.box_state && (!best || (prio[h.box_state] || 0) > (prio[best.box_state] || 0))) {
          best = h; bestLine = l;
        }
      }
      if (best) return { state: best.box_state, line: bestLine, status: best.status || '' };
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
            <span class="chip tnum">${(sc.total || 0) === 0 && (sc.graded || 0) === 0
              ? '12/15부터 새로 세요'
              : (sc.graded === 0
                ? `12/15부터 낸 예측 ${sc.total || 0}건 · 첫 채점은 만기 뒤`
                : `채점 ${sc.graded}건 · 방어포함 적중률 ${sc.hit_rate_pct === null ? '-' : sc.hit_rate_pct + '%'}${sc.small_sample ? ' (표본 부족 · 참고용)' : ''}`)}</span>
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
  function renderUsageFooter(doc) {
    const us = doc && (doc.usage_summary || (doc.usage_log && doc.usage_log.summary));
    if (!us) return '';
    let line = us.display_line || '';
    if (!line) {
      const fmtTok = (n) => {
        const v = Number(n || 0);
        if (v <= 0) return '';
        if (v >= 10000) return `${Math.round(v / 10000).toLocaleString()}만`;
        if (v >= 1000) return `${(v / 1000).toFixed(1)}천`;
        return v.toLocaleString();
      };
      const parts = [];
      if (us.searches > 0) parts.push(`검색 ${Number(us.searches).toLocaleString()}번`);
      if (us.total_tokens > 0) {
        const sub = [];
        const bm = us.by_model || {};
        ['Opus', 'Sonnet', 'Gemini', 'Haiku'].forEach(k => {
          if (bm[k] > 0) sub.push(`${k} ${fmtTok(bm[k])}`);
        });
        const mTxt = sub.length ? sub.join(' · ') : '';
        const cTxt = us.cache_read > 0 ? `캐시 읽기 ${fmtTok(us.cache_read)} 포함` : '';
        const paren = [mTxt, cTxt].filter(Boolean).join(' / ');
        parts.push(`토큰 약 ${fmtTok(us.total_tokens)}${paren ? ` (${paren})` : ''}`);
      }
      if (us.has_incomplete) parts.push('일부 단계 기록 없음');
      line = parts.length ? `이번 호를 쓰는 데 ${parts.join(' · ')}` : '이번 호 사용량: 일부 단계 기록 없음';
    }
    return `<p class="usage-footer tnum">${esc(line)}</p>`;
  }

  // 실행자 표기 줄 (claude-week · 2026-12-14): run_by가 있는 판에만 보여요. 없으면 아무것도 안 나와요.
  function renderRunByFooter(doc) {
    if (!doc || doc.run_by !== 'claude-code') return '';
    return `<p class="usage-footer run-by-footer">이번 판은 Claude Code가 검색·판정·감사를 맡았어요.</p>`;
  }

  const V3_DAILIES = [
    { key: '2027-01-01-v4', label: '2027-01-01 (데일리 리포트)', src: 'v4/daily/2027-01-01/index.html', badge: '데일리 리포트' },
    { key: '2026-12-31-v4', label: '2026-12-31 (데일리 리포트)', src: 'v4/daily/2026-12-31/index.html', badge: '데일리 리포트' },
    { key: '2026-12-30-new', label: '2026-12-30 (새 양식)', src: 'v4/daily/2026-12-30-new/index.html', badge: '새 양식' },
    { key: '2026-12-30-v4', label: '2026-12-30 (이전 양식)', src: 'v4/daily/2026-12-30/index.html', badge: '데일리 리포트' },
    { key: '2026-12-29-v4', label: '2026-12-29 (데일리 리포트)', src: 'v4/daily/2026-12-29/index.html', badge: '데일리 리포트' },
    { key: '2026-12-28-v4', label: '2026-12-28 (견본, 대조용)', src: 'v4/daily/2026-12-28/index.html', badge: '견본' },
    { key: '2026-12-24-v3', label: '2026-12-24 (V3 데일리)', src: 'v3/daily/2026-12-24/index.html' },
    { key: '2026-12-23-v3', label: '2026-12-23 (V3 데일리)', src: 'v3/daily/2026-12-23/index.html' },
    { key: '2026-12-22-v3', label: '2026-12-22 (V3 데일리)', src: 'v3/daily/2026-12-22/index.html' },
    { key: '2026-12-19-v3', label: '2026-12-19 (V3 데일리 · 12/18 미국 마감)', src: 'v3/daily/2026-12-19/index.html' }
  ];

  const V3_TK_SKIP_TAGS = new Set([
    'SCRIPT', 'STYLE', 'NOSCRIPT', 'A', 'BUTTON', 'SUMMARY', 'CODE', 'PRE',
    'SVG', 'TEXTAREA', 'INPUT', 'SELECT', 'OPTION', 'TEMPLATE'
  ]);
  const V3_TK_RE = /HYG\/IEF|[A-Z][A-Z0-9.=^-]{0,9}/g;

  // 종목 코드이기도 하지만 글에서는 다른 뜻으로 쓰는 낱말. 한 글자(시나리오 C, D)도 마찬가지라 잇지 않아요
  const V3_TK_WORDS = new Set(['IT', 'ON', 'MS', 'PM', 'ALL', 'KEY', 'ES', 'DD', 'SW', 'IR', 'IP', 'CB', 'CL', 'COO', 'DOW', 'PEG']);
  function resolveV3ChartSym(tok, sure) { // sure: 종목 이름표 자리에 홀로 적힌 코드
    if (!tok) return null;
    const sym = E.resolveSymbol(tok);
    if (sym && S.UNIVERSE && S.UNIVERSE[sym]) return sym;
    return window.CR_FRESH?.has(tok) && (sure || (tok.length > 1 && !V3_TK_WORDS.has(tok))) ? tok : null; // 새 작업대에 있는 종목
  }

  function enhanceV3FrameLinks(doc) {
    if (!doc || !doc.body || !doc.documentElement) return;
    if (doc.documentElement.dataset.crTkLinked) return;
    doc.documentElement.dataset.crTkLinked = '1';
    Promise.resolve(window.CR_FRESH?.ready).then(() => linkV3Frame(doc)); // 종목 목록을 받은 뒤에 이어요
  }

  function linkV3Frame(doc) {
    if (!doc.body || !doc.defaultView) return; // 그사이 다른 날짜로 넘어갔을 때

    if (!doc.getElementById('cr-v3-tk-style') && doc.head) {
      const st = doc.createElement('style');
      st.id = 'cr-v3-tk-style';
      st.textContent =
        '.v3-tk-link{cursor:pointer;border-bottom:1px dotted var(--accent,#1E3A5F);transition:color .12s,border-color .12s}' +
        '.v3-tk-link:hover{color:var(--accent,#1E3A5F);border-bottom-style:solid}' +
        'code[data-cr-chart]{cursor:pointer;border-bottom:1px dotted var(--accent,#1E3A5F);transition:color .12s,background-color .12s,border-color .12s}' +
        'code[data-cr-chart]:hover{color:var(--accent,#1E3A5F);border-bottom-style:solid}' +
        '.tk-link[data-cr-chart]{cursor:pointer}';
      doc.head.appendChild(st);
    }

    const markClickable = (el, sym) => {
      el.setAttribute('data-cr-chart', sym);
      if (!el.hasAttribute('role')) el.setAttribute('role', 'button');
      if (!el.hasAttribute('tabindex')) el.setAttribute('tabindex', '0');
      if (!el.title) el.title = `차트 작업대에서 보기 (${sym})`;
    };

    // 1) 기존 .tk-link 중 클릭 미연결 요소 보강
    doc.querySelectorAll('.tk-link').forEach((el) => {
      if (el.hasAttribute('data-v2-chart') || el.hasAttribute('data-cr-chart')) return;
      const sym = resolveV3ChartSym((el.textContent || '').trim());
      if (sym) markClickable(el, sym);
    });

    // 2) <code> 안의 종목 코드 연결 (예: <code>NVDA</code>, <code>U</code>, <code>ANT +12.78%</code>)
    doc.querySelectorAll('code').forEach((el) => {
      if (el.closest('a,button,summary,[data-cr-chart],[data-v2-chart],[data-chart]')) return;
      const txt = (el.textContent || '').trim();
      let sym = resolveV3ChartSym(txt);
      if (!sym) {
        const m = txt.match(/^(HYG\/IEF|[A-Z][A-Z0-9.=^-]{0,9})(?=\s+[+\-$0-9])/);
        if (m) sym = resolveV3ChartSym(m[1]);
      }
      if (sym) markClickable(el, sym);
    });

    // 3) 본문 텍스트 노드 안의 차트 지원 종목 연결
    const walker = doc.createTreeWalker(doc.body, NodeFilter.SHOW_TEXT);
    const nodes = [];
    let cur;
    while ((cur = walker.nextNode())) {
      const p = cur.parentElement;
      if (!p || !cur.nodeValue || !/[A-Z]/.test(cur.nodeValue) || p.closest('svg')) continue; // 그림 속 글자는 그대로 둬요. 바꾸면 안 보여요
      let skip = false;
      for (let anc = p; anc && anc !== doc.body; anc = anc.parentElement) {
        if (V3_TK_SKIP_TAGS.has(anc.tagName) || anc.hasAttribute('data-cr-chart') || anc.hasAttribute('data-v2-chart') || anc.hasAttribute('data-chart') || anc.classList?.contains('tk-link')) {
          skip = true;
          break;
        }
      }
      if (!skip) nodes.push(cur);
    }

    for (const node of nodes) {
      const text = node.nodeValue;
      const parentTag = node.parentElement ? node.parentElement.tagName : '';
      V3_TK_RE.lastIndex = 0;
      let m, lastIdx = 0;
      let frag = null;
      while ((m = V3_TK_RE.exec(text))) {
        const tok = m[0];
        const start = m.index;
        const end = start + tok.length;
        const prevCh = start > 0 ? text[start - 1] : '';
        const nextCh = end < text.length ? text[end] : '';
        if (prevCh && /[A-Za-z0-9&$%._-]/.test(prevCh)) continue;
        if (nextCh && /[A-Za-z0-9&%._-]/.test(nextCh)) continue;
        const sure = text.trim() === tok && /(^|\s)(tk|rp-sub)(\s|$)/.test(node.parentElement?.className || '');
        const sym = tok === 'GE' && /^\s?버노바/.test(text.slice(end)) ? 'GEV' : resolveV3ChartSym(tok, sure);
        if (!sym) continue;
        if (tok.length === 1 && !sure) {
          const rest = text.slice(end);
          const okSingle =
            (prevCh === '(' && (nextCh === ')' || nextCh === ',' || nextCh === ' ')) ||
            prevCh === '·' || nextCh === '·' || nextCh === '(' ||
            /^\s*\(\$?[\d.]/.test(rest) ||
            (text.trim() === tok && /^(TD|TH|B|STRONG)$/.test(parentTag));
          if (!okSingle) continue;
        }
        if (!frag) frag = doc.createDocumentFragment();
        if (start > lastIdx) frag.appendChild(doc.createTextNode(text.slice(lastIdx, start)));
        const sp = doc.createElement('span');
        sp.className = 'v3-tk-link';
        sp.textContent = tok;
        markClickable(sp, sym);
        frag.appendChild(sp);
        lastIdx = end;
      }
      if (frag) {
        if (lastIdx < text.length) frag.appendChild(doc.createTextNode(text.slice(lastIdx)));
        node.parentNode.replaceChild(frag, node);
      }
    }

    const triggerOpen = (el, e) => {
      const sym = el.getAttribute('data-cr-chart');
      if (!sym) return;
      e.preventDefault();
      e.stopPropagation();
      if (window.CR_APP && typeof window.CR_APP.openChart === 'function') {
        window.CR_APP.openChart(sym);
      }
    };
    doc.addEventListener('click', (e) => {
      const el = e.target && e.target.closest ? e.target.closest('[data-cr-chart]') : null;
      if (el) triggerOpen(el, e);
    });
    doc.addEventListener('keydown', (e) => {
      if (e.key !== 'Enter' && e.key !== ' ') return;
      const el = e.target && e.target.closest ? e.target.closest('[data-cr-chart]') : null;
      if (el) triggerOpen(el, e);
    });
  }

  function mountV3Embed(root, { kicker, badge, pickerId, pickerLabel, frameId, hit, options, selectedKey, onSelect }) {
    root.innerHTML = `
      <div class="report-shell">
        <div class="weekly-bar">
          <div class="weekly-bar-left">
            <span class="ch-kicker" style="margin:0">${esc(kicker)}</span>
            <span class="chip">${esc(badge)}</span>
            <a class="chip" href="${esc(hit.src)}" target="_blank" rel="noopener" style="text-decoration:none;cursor:pointer">새 창으로 보기 ↗</a>
          </div>
          <label class="weekly-pick-wrap">
            <span class="muted small">${esc(pickerLabel)}</span>
            <select id="${esc(pickerId)}" class="weekly-select">
              ${options.map(o => `<option value="${esc(o.key)}" ${o.key === selectedKey ? 'selected' : ''}>${esc(o.label)}</option>`).join('')}
            </select>
          </label>
        </div>
        <div class="paper" style="padding:0;overflow:hidden">
          <iframe id="${esc(frameId)}" src="${esc(hit.src)}" title="${esc(hit.label)}" style="width:100%;min-height:82vh;border:0;display:block;background:transparent"></iframe>
        </div>
      </div>`;
    const picker = root.querySelector('#' + pickerId);
    if (picker) picker.addEventListener('change', (e) => onSelect(e.target.value));
    const frame = root.querySelector('#' + frameId);
    if (frame) {
      let firstLoad = true;
      const syncFrame = () => {
        try {
          const theme = document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light';
          if (frame.contentWindow) frame.contentWindow.postMessage({ type: 'cr-theme', theme }, '*');
          const doc = frame.contentDocument;
          if (!doc || !doc.documentElement) return;
          doc.documentElement.dataset.theme = theme;
          doc.documentElement.style.colorScheme = theme;
          if (doc.body) doc.body.classList.add('in-embed');
          enhanceV3FrameLinks(doc);
          fit(doc);
        } catch (_) {}
      };
      // 글 길이에 맞춰 창 높이를 맞춰요. 접힌 칸을 펴거나 그림이 늦게 그려져도 안에서 따로 스크롤하지 않게요
      const fit = (doc) => {
        const rp = doc.getElementById('rp'), h = rp ? Math.ceil(rp.getBoundingClientRect().bottom + (doc.defaultView.scrollY || 0)) + 40 : Math.max(doc.documentElement.scrollHeight, doc.body ? doc.body.scrollHeight : 0) + 24;
        if (rp || h > frame.clientHeight + 24 || !frame.style.height) frame.style.height = Math.max(h, 624) + 'px';
      };
      frame.addEventListener('load', () => {
        syncFrame();
        try { const w = frame.contentWindow, doc = frame.contentDocument, at = doc.getElementById('rp') || doc.body; if (w.ResizeObserver) new w.ResizeObserver(() => fit(doc)).observe(at); } catch (_) {}
        setTimeout(syncFrame, 180);
        setTimeout(syncFrame, 500);
        if (!firstLoad) window.scrollTo({ top: 0, behavior: 'smooth' });
        firstLoad = false;
      });
    }
  }

  function renderDaily(root, state) {
    const F = S.FACTS_STATIC, NE = S.NEON || {}, lines = state.lines;
    const dArchive = S.DAILY_ARCHIVE || { dates: [], reports: {} };
    const dDates = dArchive.dates || [];
    const latestDailyAsof = V3_DAILIES.length
      ? V3_DAILIES[0].key
      : (dDates.length ? (dDates[0].asof || dDates[0]) : (F.market_date || ''));
    const isV3Daily = (k) => V3_DAILIES.some(v => v.key === k);
    if (!state.selectedDaily || (!isV3Daily(state.selectedDaily) && dDates.length && !dDates.some(d => (d.asof || d) === state.selectedDaily))) {
      state.selectedDaily = latestDailyAsof;
    }
    const v3DailyHit = V3_DAILIES.find(v => v.key === state.selectedDaily);
    if (v3DailyHit) {
      const allOptions = [
        ...V3_DAILIES.map((v, idx) => ({ key: v.key, label: v.label + (idx === 0 ? ' (최신)' : '') })),
        ...dDates.map(d => {
          const asof = d.asof || d;
          return { key: asof, label: (d.label || `${asof} 마감`) + ' (구 v2)' };
        })
      ];
      mountV3Embed(root, {
        kicker: v3DailyHit.badge ? 'DAILY REPORT' : 'DAILY REPORT · V3',
        badge: v3DailyHit.badge || 'V3 공식 발행 · 18명 점검',
        pickerId: 'dailyPicker',
        pickerLabel: '날짜 선택',
        frameId: 'v3DailyFrame',
        hit: v3DailyHit,
        options: allOptions,
        selectedKey: state.selectedDaily,
        onSelect: (val) => {
          state.selectedDaily = val;
          renderDaily(root, state);
          window.CR_APP?.resetTabScroll?.('daily');
        }
      });
      return;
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
            ${V3_DAILIES.map((v, idx) => `<option value="${esc(v.key)}">${esc(v.label + (idx === 0 ? ' (최신)' : ''))}</option>`).join('')}
            ${dDates.map((d, idx) => {
              const asof = d.asof || d;
              const lbl = (d.label || `${asof} 마감`) + (V3_DAILIES.length ? ' (구 v2)' : (idx === 0 ? ' (최신)' : ''));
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

    const isViewingLatest = !archivedRec || marketDate === F.market_date;
    const activeLinesTodayFacts = archivedRec && archivedRec.lines_today !== undefined
      ? archivedRec.lines_today
      : (isViewingLatest ? F.lines_today : undefined);
    const activeChartSignals = archivedRec && Array.isArray(archivedRec.chart_line_signals)
      ? archivedRec.chart_line_signals
      : (isViewingLatest && Array.isArray(F.chart_line_signals) ? F.chart_line_signals : []);
    const hasNewLineJudge = activeChartSignals.some(s => s && ('state_ko' in s || 'meaning' in s));
    const isLegacyArchive = !!(archivedRec && !Array.isArray(N.lines_today) && archivedRec.lines_today === undefined && (N.line_summary || N.line_feedback));

    const linesTodayHtml = !isLegacyArchive
      ? buildLinesTodayHtml(activeLinesTodayFacts, N.lines_today, lines, marketDate)
      : '';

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
      ${linesTodayHtml}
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
    // 주간 → 데일리 넘김 문단(2026-12-14): 본문 확정 뒤 별도 단계에서 쓴 칸(handoff_story). 같은 종목 동인 이야기가 있으면 그 뒤에 이어 붙여요.
    const HS = (N.handoff_story && String(N.handoff_story.text || '').trim()) ? N.handoff_story : null;
    const handoffHtml = HS ? `
      <aside class="handoff-story">
        <div class="handoff-kicker">${esc(HS.title || '주간이 넘긴 것')}</div>
        <p>${richText(HS.text, lines)}</p>
        ${HS.falsifier ? `<p class="handoff-fals"><b>틀렸다고 볼 조건</b> ${richText(HS.falsifier, lines)}</p>` : ''}
        ${(HS.notes || []).length ? `<ul class="handoff-notes">${HS.notes.map(n => `<li>${esc(n)}</li>`).join('')}</ul>` : ''}
      </aside>` : '';
    let handoffPlaced = false;
    const storyHtml = (N.story_blocks || []).map(b => {
      const h = renderBlock(b, { lines, funnel, vdata, asof: marketDate });
      if (HS && !handoffPlaced && HS.merge_into && b.driver_ref === HS.merge_into) { handoffPlaced = true; return h + handoffHtml; }
      return h;
    }).join('') + (HS && !handoffPlaced ? handoffHtml : '');

    // 04. 시장의 답장 (내 차트 선 + 내 포트폴리오)
    const sigById = Object.fromEntries(activeChartSignals.map(s => [s.line_id || s.id, s]).filter(([k]) => k));
    let lineHtml = '';
    let ch4SummaryHtml = '';
    if (isLegacyArchive || !hasNewLineJudge) {
      // 지난 보관본(예: 12/10판)은 예전 모양 그대로 표시
      const fbMap = N.line_feedback || {};
      const defaultFb = '차트 작업대에 등록된 기준선이에요. 클릭해 메모를 채우면 다음 리포트에 반영돼요.';
      const archivedHits = (archivedRec && archivedRec.line_hits) || [];
      const previewLines = lines.slice(0, 8);
      const restLines = lines.slice(8);
      lineHtml = previewLines.length
        ? previewLines.map(l => lineRowLegacy(l, fbMap[l.id] || defaultFb, lines, archivedHits)).join('') +
          (restLines.length ? `<details class="fold" style="margin-top:10px"><summary>나머지 내 차트 선 ${restLines.length}개 더 보기</summary>${restLines.map(l => lineRowLegacy(l, fbMap[l.id] || defaultFb, lines, archivedHits)).join('')}</details>` : '')
        : '<p class="muted">아직 그은 선이 없어요. [CHART]에서 선을 그어 보세요.</p>';
      ch4SummaryHtml = N.line_summary ? `<p>${richText(N.line_summary, lines)}</p>` : '';
    } else {
      // 새 판: 오늘 일어난 일 → 뜻 우선순위 → 나머지 순 정렬, line_feedback/line_summary 미사용
      const sortedLines = [...lines].sort((a, b) => {
        const sa = sigById[a.id], sb = sigById[b.id];
        const ea = sa?.event_today ? 0 : 1, eb = sb?.event_today ? 0 : 1;
        if (ea !== eb) return ea - eb;
        const pa = E.meaningPriority(sa?.meaning), pb = E.meaningPriority(sb?.meaning);
        if (pa !== pb) return pa - pb;
        return String(a.ticker || '').localeCompare(String(b.ticker || ''));
      });
      const previewLines = sortedLines.slice(0, 8);
      const restLines = sortedLines.slice(8);
      lineHtml = previewLines.length
        ? previewLines.map(l => lineRowNew(l, sigById[l.id] || null, lines)).join('') +
          (restLines.length ? `<details class="fold" style="margin-top:10px"><summary>나머지 내 차트 선 ${restLines.length}개 더 보기</summary>${restLines.map(l => lineRowNew(l, sigById[l.id] || null, lines)).join('')}</details>` : '')
        : '<p class="muted">아직 그은 선이 없어요. [CHART]에서 선을 그어 보세요.</p>';
    }

    const holdings = state.portfolio.holdings.map(h => E.checkHolding(h, lines));
    const pfHtml = holdings.length
      ? holdings.map(h => holdingRow(h, lines)).join('')
      : '<p class="muted small">개인정보 보호를 위해 공개 페이지에는 보유 계좌가 비어 있어요. 내 종목은 [PORTFOLIO] 탭에서 볼 수 있어요.</p>';

    const ch4Html = `
      <section class="chapter ch4-reply">
        <h3>내 차트 선 대조 <small>총 ${lines.length}개 · 오늘 일어난 일 → 뜻 우선순위 순</small></h3>
        ${ch4SummaryHtml}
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
            <p class="muted">${(() => {
              const scNow = ledgerData?.scorecard || {};
              if (!isLegacyArchive && (scNow.total || 0) === 0 && (scNow.graded || 0) === 0) {
                return '12/15부터 새로 세요 · 낸 예측 0건 · 첫 채점은 만기 뒤';
              }
              if (!isLegacyArchive && (scNow.graded || 0) === 0 && (scNow.total || 0) > 0) {
                return `12/15부터 낸 예측 ${scNow.total}건 · 첫 채점은 만기 뒤`;
              }
              return richText(CL.prediction_note || scNow.label || '12/15부터 새로 세요', lines);
            })()}</p>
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
        ${(NE.new_faces || []).length ? `<details class="fold"><summary>새 얼굴 발굴</summary>
          ${(NE.new_faces || []).map(n => `<div class="face"><b>${esc(n.ticker)}</b> <span class="muted">${esc(n.name)}</span><p>${esc(n.text)}</p></div>`).join('')}
        </details>` : ''}
        ${(NE.similar_regimes || []).length ? `<details class="fold"><summary>닮은 과거 국면 (20거래일 이상 기준)</summary>
          ${(NE.similar_regimes || []).map(r => `<div class="face"><b>${esc(r.period)}</b> <span class="chip tnum">${r.days}거래일</span><p>${esc(r.text)}</p></div>`).join('')}
        </details>` : ''}
        <details class="fold"><summary>예측 채점표 — ${pr.list.length === 0 ? '12/15부터 새로 세요' : `적중률 ${rateText} ${pr.smallSample ? '(표본 부족 · 참고용)' : ''}`}</summary>
          ${pr.list.length === 0
            ? '<p class="muted small">12/15부터 새로 세요.</p>'
            : `<p class="muted small">채점 완료 ${pr.graded}건 중 ${pr.hit}건 적중이에요${pr.whipsaw ? `(휩쏘 방어 ${pr.whipsaw}건 포함)` : ''}.${pr.brier != null ? ` Brier ${pr.brier.toFixed(2)}(0에 가까울수록 확률이 정직해요).` : ''} 채점은 종가로만 기계가 해요.${pr.smallSample ? ' 20건이 쌓이기 전까지는 참고용으로만 봐요.' : ''}</p>
          <div class="table-scroll"><table class="simple"><thead><tr><th>종목</th><th>예측</th><th>확률</th><th>만기</th><th>결과</th></tr></thead><tbody>
          ${pr.list.map(p => `<tr${p.scored ? '' : ' class="muted"'}><td><b>${esc(p.ticker)}</b></td><td>${esc(p.claim)}${p.ruleText ? ` <small class="muted">(${esc(p.ruleText)})</small>` : ''}${p.memo ? `<br><small class="muted">${esc(p.memo)}</small>` : ''}</td><td class="tnum">${p.prob != null ? p.prob + '%' : '-'}</td><td class="tnum">${p.expires}</td><td><span class="res ${/적중|휩쏘/.test(p.result) ? 'up' : /오답|틀림/.test(p.result) ? 'down' : ''}">${p.result}</span>${p.live ? `<br><small class="muted">${p.live}</small>` : ''}</td></tr>`).join('')}
          </tbody></table></div>`}
        </details>
        ${buildAuditAccordionHtml(A)}
      </section>`;

    const atlasHtml = U.macroAtlasBoard(F.macro_atlas);
    const qTopBadgeHtml = buildQuarterlyTopBadgeHtml(marketDate);

    // 2장 3번: 본문 확정 뒤 별도 단계(Python 규칙)가 붙이는 데일리 끝 채점 1줄 (enabled===true일 때만)
    const apLive = S.ACTIVE_PLAYBOOK;
    const qDailyLine = (apLive && apLive.enabled === true)
      ? (archivedRec?.quarterly_daily_line || (!isPastDaily && apLive.daily_score_line?.asof === marketDate ? apLive.daily_score_line : null))
      : null;
    const qDailyLineHtml = (qDailyLine && qDailyLine.line) ? `
      <div class="q-daily-score-line tnum">
        <span class="chip ${qDailyLine.verdict === '지지' ? 'q-sl-up' : qDailyLine.verdict === '반박' ? 'q-sl-down' : ''}">분기 베팅 대조 · ${esc(qDailyLine.verdict || '')}</span>
        <span>${esc(qDailyLine.line)}</span>
      </div>` : '';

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
          ${qDailyLineHtml}
          ${appendixHtml}
          ${renderUsageFooter(N)}
          ${renderRunByFooter(N)}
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

  const V3_WEEKLIES = [
    { key: '2027-01-01-sample', label: '2027-01-01 (위클리 새 견본)', src: 'v4/weekly/2027-01-01-sample/index.html', badge: '견본' },
    { key: '2026-12-27-sample', label: '2026-12-27 (위클리 견본)', src: 'v4/weekly/2026-12-27/index.html', badge: '견본' },
    { key: '2026-12-20-v3', label: '2026-12-20 (V3 위클리 · 크리스마스 주간 전망)', src: 'v3/weekly/2026-12-20/index.html' }
  ];

  // ================= 주간 리포트 (V3 iframe + 구 v2.2 폴백) =================
  function renderWeekly(root, state) {
    const lines = state.lines;
    const funnel = E.runFunnel(lines);
    const pr = E.predictions();
    const archive = S.WEEKLY_ARCHIVE || { dates: [], reports: {} };
    const dates = archive.dates || [];

    // 선택된 주차 결정 (기본 최신 주차 · V3 우선)
    const latestAsof = V3_WEEKLIES.length
      ? V3_WEEKLIES[0].key
      : (dates.length ? (dates[0].asof || dates[0]) : (S.WEEKLY?.asof || ''));
    const isV3Weekly = (k) => V3_WEEKLIES.some(v => v.key === k);
    if (!state.selectedWeek || (!isV3Weekly(state.selectedWeek) && dates.length && !archive.reports?.[state.selectedWeek])) {
      state.selectedWeek = latestAsof;
    }
    const v3WeeklyHit = V3_WEEKLIES.find(v => v.key === state.selectedWeek);
    if (v3WeeklyHit) {
      const allOptions = [
        ...V3_WEEKLIES.map((v, idx) => ({ key: v.key, label: v.label + (idx === 0 ? ' (최신)' : '') })),
        ...dates.map(d => {
          const asof = d.asof || d;
          return { key: asof, label: (d.label || `${asof} 위클리`) + ' (구 v2)' };
        })
      ];
      mountV3Embed(root, {
        kicker: v3WeeklyHit.badge ? 'WEEKLY OUTLOOK' : 'WEEKLY OUTLOOK · V3',
        badge: v3WeeklyHit.badge || 'V3 공식 발행 · 일요일 위클리',
        pickerId: 'weeklyPicker',
        pickerLabel: '주차 선택',
        frameId: 'v3WeeklyFrame',
        hit: v3WeeklyHit,
        options: allOptions,
        selectedKey: state.selectedWeek,
        onSelect: (val) => {
          state.selectedWeek = val;
          renderWeekly(root, state);
          window.CR_APP?.resetTabScroll?.('weekly');
        }
      });
      return;
    }

    const W = (state.selectedWeek && archive.reports?.[state.selectedWeek]) || S.WEEKLY || {};
    const hasV22 = Array.isArray(W.story_blocks) && W.story_blocks.length > 0;

    const pickerHtml = (V3_WEEKLIES.length || dates.length) ? `
      <div class="weekly-bar">
        <div class="weekly-bar-left">
          <span class="ch-kicker" style="margin:0">WEEKLY ARCHIVE</span>
          <span class="muted small">발행된 위클리 리포트 (${V3_WEEKLIES.length + dates.length}건)</span>
        </div>
        <label class="weekly-pick-wrap">
          <span class="muted small">주차 선택</span>
          <select id="weeklyPicker" class="weekly-select">
            ${V3_WEEKLIES.map((v, idx) => `<option value="${esc(v.key)}">${esc(v.label + (idx === 0 ? ' (최신)' : ''))}</option>`).join('')}
            ${dates.map(d => {
              const asof = d.asof || d;
              const lbl = (d.label || `${asof} 위클리`) + (V3_WEEKLIES.length ? ' (구 v2)' : '');
              return `<option value="${esc(asof)}" ${asof === state.selectedWeek ? 'selected' : ''}>${esc(lbl)}</option>`;
            }).join('')}
          </select>
        </label>
      </div>` : '';

    const watch = lines.map(l => {
      const { signal, isPending } = E.getSignalForLine(l);
      const sig = isPending ? null : signal;
      const lp = E.livePosition(l);
      const dist = sig && sig.distance_pct !== undefined ? sig.distance_pct : lp.distance_pct;
      return { l, sig, dist };
    })
      .filter(x => x.dist !== undefined && x.dist !== null && !isNaN(x.dist))
      .sort((a, b) => Math.abs(a.dist) - Math.abs(b.dist)).slice(0, 6);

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

    const isEmptyWeeklyLedger = allLedgerWpreds.length === 0 && gradedWpreds.length === 0;
    const gradedPredHtml = `
      <div class="wpred-block">
        <div class="wpred-subhd">
          <span>지난주 예측 채점 결과</span>
          <span class="chip tnum">${isEmptyWeeklyLedger
            ? '12/15부터 새로 세요'
            : `누적 적중률 ${wpRateTxt} (${wpSc.hit || 0}/${wpSc.graded || 0}건${wpSc.early_miss ? ` · 조기오답 ${wpSc.early_miss}` : ''})${wpSc.small_sample !== false ? ' · 표본 부족(참고용)' : ''}`}</span>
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
          </div>` : `<p class="muted small" style="margin:6px 0 0">${isEmptyWeeklyLedger ? '12/15부터 새로 세요.' : '아직 마감일이 지난 자동 채점 완료 주간 예측이 없어요. 다음 주 금요일 종가 기준으로 자동 채점돼 여기 누적돼요.'}</p>`}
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

    const predHtml = `
      <section class="chapter">
        <div class="ch-kicker">WEEKLY PREDICTIONS &amp; SCORECARD</div>
        <h2>주간 예측 채점 및 다음 주 핵심 예측</h2>
        ${gradedPredHtml}
        ${nextPredHtml}
      </section>`;

    const watchHtml = `
      <section class="chapter">
        <div class="ch-kicker">MY CHART WATCHLIST</div>
        <h2>다음 주 감시선 <small>현재가와 가장 가까운 내 차트 박스·기준선 (lines.json 자동 연동)</small></h2>
        ${watch.length ? watch.map(x => `
          <div class="srow">
            <b class="tk-link" data-chart="${esc(x.l.ticker)}">${esc(x.l.ticker)}</b>
            ${U.roleTag(x.l)}
            ${x.l.thesis_id ? `<span class="chip">${esc(x.l.thesis_id)}</span>` : ''}
            <span class="muted">${esc(E.shapeDescription(x.l) || '(메모 없음)')}</span>
            ${U.lineVerdictChips(x.sig, x.l)}
            <small class="muted tnum">거리 ${E.fmtPct(x.dist)}</small>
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

    const qTopBadgeHtml = buildQuarterlyTopBadgeHtml(W.asof || '');
    const weeklyQuarterlyHtml = buildWeeklyQuarterlyRebalanceHtml(W.asof || '');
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
          ${weeklyQuarterlyHtml}
          ${weeklyAppendixHtml}
          ${renderUsageFooter(W)}
          ${renderRunByFooter(W)}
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
    BASE:     { full: '가장 유력한 길', short: '가장 유력한 길' },
    PIVOT:    { full: '변수 ① · 금리가 꺾이는 길', short: '금리 전환' },
    SLOWDOWN: { full: '변수 ② · 경기가 식는 길', short: '경기 둔화' },
    STRESS:   { full: '변수 ② · 신용이 흔들리는 길', short: '신용 경색' },
  };
  const qPathFull = (id, hasSlowdown = false) => {
    if (id === 'STRESS' && hasSlowdown) return '변수 ③ · 신용이 흔들리는 길';
    return Q_PATH_LABEL[id]?.full || String(id || '');
  };
  const qPathShort = (id) => Q_PATH_LABEL[id]?.short || String(id || '');
  const fmtQuarterKr = (q) => String(q || '').replace(/^(\d{4})-Q(\d)$/i, '$1 $2분기');

  function _sanitizeInternalTermsKr(txt) {
    return String(txt || '')
      .replace(/\bBASE\b/g, '우리의 베팅')
      .replace(/\bPIVOT\b/g, '금리 전환')
      .replace(/\bSLOWDOWN\b/g, '경기 둔화')
      .replace(/\bSTRESS\b/g, '신용 경색')
      .replace(/\bACTIVE\b/g, '지금 보는 길')
      .replace(/\bSUSPENDED\b/g, '접힌 길')
      .replace(/\bSTANDBY\b/g, '대기')
      .replace(/\bALERT\b/g, '경계');
  }

  function buildQuarterlyTopBadgeHtml(todayAsof = '') {
    const ap = S.ACTIVE_PLAYBOOK;
    if (!ap || ap.enabled !== true) return '';
    const qLabel = fmtQuarterKr(ap.quarter || '');
    const probs = ap.current_probabilities || {};
    const activeId = ap.active_id;
    const rat = ap.rationalization_alert;
    const actAlerts = ap.activation_alerts || [];
    const evalDate = todayAsof || ap.last_evaluated || '';
    const todayEvents = (ap.events || []).filter(e => evalDate && String(e.date || '').slice(0, 10) === String(evalDate).slice(0, 10));
    // 사용자 12/12 승인: 데일리 맨 위에는 지금 보는 길의 틀림 신호 근접 + 대비 길의 전환 신호 근접만 올림
    const rawNear = ap.near_trigger_alerts || [];
    const nearAlerts = Array.isArray(ap.daily_top_near_alerts)
      ? ap.daily_top_near_alerts
      : rawNear.filter(a => (a.playbook === activeId && a.kind === 'kill_switch') || (a.playbook !== activeId && a.kind === 'activation_trigger'));

    let alertPart = '';
    if (rat && rat.triggered) {
      alertPart = `<span class="qbadge-alert">${esc(rat.banner || '가격과 서사가 엇갈림')}</span>`;
    } else if (todayEvents.length) {
      const ev0 = todayEvents[todayEvents.length - 1];
      alertPart = `<span class="qbadge-alert">${esc(_sanitizeInternalTermsKr(ev0.what || '시나리오 전환'))}</span>`;
    } else if (actAlerts.length) {
      const a0 = actAlerts[0];
      alertPart = `<span class="qbadge-alert">판이 넘어가는 신호: ${esc(qPathShort(a0.playbook))} 조건 충족</span>`;
    } else if (nearAlerts.length) {
      const n0 = nearAlerts[0];
      const dTxt = n0.distance_display || `${n0.distance_pct > 0 ? '+' : ''}${n0.distance_pct}%`;
      alertPart = `<span class="qbadge-warn">신호 근접: ${esc(qPathShort(n0.playbook))} ${esc(n0.target)} (${esc(dTxt)})</span>`;
    }

    const allIds = ['BASE', 'SLOWDOWN', 'STRESS', 'PIVOT'].filter(x => probs[x] !== undefined);
    const orderedIds = activeId
      ? [activeId, ...allIds.filter(x => x !== activeId).sort((a, b) => (probs[b] ?? 0) - (probs[a] ?? 0))]
      : [...allIds].sort((a, b) => (probs[b] ?? 0) - (probs[a] ?? 0));
    const segs = orderedIds.map(x => {
      const lbl = (x === activeId) ? '우리의 베팅' : qPathShort(x);
      return `${lbl} ${probs[x] ?? '-'}%`;
    });
    const statusPart = activeId
      ? `${esc(qLabel)} · ${segs.map((s, i) => i === 0 ? `<b>${esc(s)}</b>` : esc(s)).join(' · ')}`
      : `${esc(qLabel)} · <b>방향 재점검 중</b> · ${esc(segs.join(' · '))}`;

    return `
      <div class="q-top-banner ${alertPart ? 'has-alert' : ''}">
        <div class="q-top-banner-main tnum">${alertPart}${alertPart ? '<span class="qbadge-sep">·</span>' : ''}<span>${statusPart}</span></div>
        <button type="button" class="btn xs" data-goto-tab="quarterly">→ 자세히</button>
      </div>`;
  }

  function buildWeeklyQuarterlyRebalanceHtml(weekAsof = '') {
    const ap = S.ACTIVE_PLAYBOOK;
    if (!ap || ap.enabled !== true) return '';
    const probs = ap.current_probabilities || {};
    const rev = ap.weekly_review_latest || null;
    const deltas = (rev && rev.deltas) ? rev.deltas : {};
    const activeId = ap.active_id;
    const allIds = ['BASE', 'SLOWDOWN', 'STRESS', 'PIVOT'].filter(x => probs[x] !== undefined);
    const orderedIds = activeId
      ? [activeId, ...allIds.filter(x => x !== activeId).sort((a, b) => (probs[b] ?? 0) - (probs[a] ?? 0))]
      : allIds;
    const rat = ap.rationalization_alert || {};
    const evList = Object.values(ap.event_results || {});
    const evSc = ap.event_scorecard || null;

    return `
      <section class="chapter q-weekly-rebalance">
        <div class="ch-kicker">QUARTERLY PROBABILITY REVIEW</div>
        <h2>분기 시나리오 확률 재채점 <small>${esc(fmtQuarterKr(ap.quarter || ''))} · 한 주 ±10%p 상한</small></h2>
        <div class="table-scroll">
          <table class="simple">
            <thead><tr><th>시나리오 갈래</th><th class="r">현재 확률</th><th class="r">주간 변화</th><th>상태</th></tr></thead>
            <tbody>
              ${orderedIds.map(id => {
                const lbl = (id === activeId) ? '우리의 베팅' : qPathShort(id);
                const p = probs[id] ?? '-';
                const d = deltas[id];
                const dTxt = (d === undefined || d === null) ? '—' : `${d > 0 ? '+' : ''}${d}%p`;
                const stKey = (ap.playbooks_state || {})[id] || 'STANDBY';
                const stLbl = (Q_STATE_META[stKey]?.label) || '대기';
                return `<tr>
                  <td><b>${esc(lbl)}</b></td>
                  <td class="r tnum"><b>${esc(String(p))}%</b></td>
                  <td class="r tnum ${d > 0 ? 'up' : d < 0 ? 'down' : 'muted'}">${esc(dTxt)}</td>
                  <td><span class="chip">${esc(stLbl)}</span></td>
                </tr>`;
              }).join('')}
            </tbody>
          </table>
        </div>
        ${rev && rev.rationale ? `<p class="muted small" style="margin-top:8px"><b>재채점 근거 (${esc(rev.asof || weekAsof)}):</b> ${esc(rev.rationale)}</p>` : ''}
        <p class="muted small" style="margin-top:6px"><b>합리화 경보 점검:</b> ${rat.triggered ? `<span class="qbadge-alert">${esc(rat.banner || '발동')}</span> — ${esc(rat.reason || '')}` : `미발동 (${esc(rat.reason || '정상')})`}</p>
        ${evList.length ? `
          <div style="margin-top:10px">
            <div class="q-sec-lbl">만기 도래 발표(EVENT) 채점 ${evSc ? `· 적중 ${evSc.hit}/${evSc.total}건 (미확인 ${evSc.unknown}건 제외)` : ''}</div>
            <ul class="q-cond-list">
              ${evList.map(ev => `<li><span class="chip">${esc(ev.status)}</span> <b>${esc(ev.id)}</b> ${ev.actual ? `(${esc(String(ev.actual))})` : ''} ${ev.source_url ? `<a href="${esc(ev.source_url)}" target="_blank" rel="noopener">출처</a>` : ''}</li>`).join('')}
            </ul>
          </div>` : ''}
      </section>`;
  }

  // ================= 분기 전망 (v2.3 Quarterly Outlook — 저널 에디션) =================
  const Q_STATE_META = {
    ACTIVE:    { label: '지금 보는 길', cls: 'qs-active' },
    STANDBY:   { label: '대비',        cls: 'qs-standby' },
    ALERT:     { label: '경계',        cls: 'qs-alert' },
    SUSPENDED: { label: '접은 길',     cls: 'qs-suspended' },
    HOLD:      { label: '방향 재점검', cls: 'qs-hold' },
  };
  const Q_ETF_NAMES = {
    SMH: '반도체(SMH)', IGV: '소프트웨어(IGV)', SPY: 'S&P 500(SPY)', QQQ: '나스닥 100(QQQ)',
    RSP: '동일가중(RSP)', IWM: '중소형(IWM)', XLK: '기술(XLK)', XLF: '금융(XLF)',
    XLV: '헬스케어(XLV)', XLE: '에너지(XLE)', XLI: '산업재(XLI)', XLU: '유틸리티(XLU)',
    XLP: '필수소비(XLP)', XLY: '임의소비(XLY)', XLB: '소재(XLB)', XLRE: '부동산(XLRE)', XLC: '통신(XLC)',
  };

  function buildProbTrendSvg(history, events, pbIds) {
    if (!Array.isArray(history) || history.length < 2) return '';
    const W = 680, H = 150, padL = 34, padR = 14, padT = 16, padB = 26;
    const plotW = W - padL - padR, plotH = H - padT - padB;
    const n = history.length;
    const xAt = (i) => padL + (n > 1 ? (i / (n - 1)) * plotW : plotW / 2);
    const yAt = (v) => padT + (1 - Math.max(0, Math.min(100, Number(v) || 0)) / 100) * plotH;
    const allSeries = [
      { key: 'BASE',     color: '#1E3A5F', label: qPathShort('BASE') },
      { key: 'PIVOT',    color: '#6B7B8C', label: qPathShort('PIVOT') },
      { key: 'SLOWDOWN', color: '#8C7250', label: qPathShort('SLOWDOWN') },
      { key: 'STRESS',   color: '#9E5A5A', label: qPathShort('STRESS') },
    ];
    const idSet = new Set(pbIds && pbIds.length ? pbIds : ['BASE', 'PIVOT', 'STRESS']);
    const series = allSeries.filter(s => idSet.has(s.key) || history.some(h => h[s.key] !== undefined));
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
      const lbl = (i === 0 || i === n - 1 || isEv) ? `<text x="${x}" y="${H - 7}" text-anchor="middle" fill="var(--muted)" font-size="10">${esc(String(h.date || '').slice(5, 10))}</text>` : '';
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

  const V3_QUARTERS = [
    { quarter: '2027-Q1-v3', label: '2027년 1분기 (V3 · 메인 + 18개 분야)', src: 'v3/2027-Q1/index.html' }
  ];

  function renderQuarterly(root, state) {
    const qArchive = S.QUARTERLY_ARCHIVE || { dates: [], reports: {} };
    const qDates = qArchive.dates || [];
    const latestQ = V3_QUARTERS.length
      ? V3_QUARTERS[0].quarter
      : (qDates.length ? (qDates[0].quarter || qDates[0]) : (S.QUARTERLY?.meta?.quarter || ''));

    const isV3Key = (k) => V3_QUARTERS.some(v => v.quarter === k);
    if (!state.selectedQuarter || (!isV3Key(state.selectedQuarter) && qDates.length && !qArchive.reports?.[state.selectedQuarter])) {
      state.selectedQuarter = latestQ;
    }

    const v3Hit = V3_QUARTERS.find(v => v.quarter === state.selectedQuarter);
    if (v3Hit) {
      window.CR_QUARTERLY_SNAP = null;
      const bustSrc = `${v3Hit.src}${v3Hit.src.includes('?') ? '&' : '?'}v=${Date.now()}`;
      const allOptions = [
        ...V3_QUARTERS.map(v => ({ key: v.quarter, label: v.label })),
        ...qDates.map(d => {
          const qk = d.quarter || d;
          const lbl = d.status === 'draft' ? `${fmtQuarterKr(qk)} (구 v2 초안)` : `${fmtQuarterKr(qk)} (구 v2 · ${d.revision || 'v1'})`;
          return { key: qk, label: lbl };
        })
      ];
      root.innerHTML = `
        <div class="report-shell">
          <div class="weekly-bar">
            <div class="weekly-bar-left">
              <span class="ch-kicker" style="margin:0">QUARTERLY OUTLOOK · V3</span>
              <span class="chip">V3 공식 발행 · 분야 18편</span>
              <a class="chip" href="${esc(bustSrc)}" target="_blank" rel="noopener" style="text-decoration:none;cursor:pointer">새 창으로 보기 ↗</a>
            </div>
            <label class="weekly-pick-wrap">
              <span class="muted small">분기 선택</span>
              <select id="quarterlyPicker" class="weekly-select">
                ${allOptions.map(o => `<option value="${esc(o.key)}" ${o.key === state.selectedQuarter ? 'selected' : ''}>${esc(o.label)}</option>`).join('')}
              </select>
            </label>
          </div>
          <div class="paper" style="padding:0;overflow:hidden">
            <iframe id="v3QuarterlyFrame" src="${esc(bustSrc)}" title="${esc(v3Hit.label)}" style="width:100%;min-height:82vh;border:0;display:block;background:transparent"></iframe>
          </div>
        </div>`;

      const picker = root.querySelector('#quarterlyPicker');
      if (picker) {
        picker.addEventListener('change', (e) => {
          state.selectedQuarter = e.target.value;
          renderQuarterly(root, state);
        });
      }
      const frame = root.querySelector('#v3QuarterlyFrame');
      if (frame) {
        let firstLoad = true;
        const syncFrame = () => {
          try {
            const theme = document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light';
            if (frame.contentWindow) frame.contentWindow.postMessage({ type: 'cr-theme', theme }, '*');
            const doc = frame.contentDocument;
            if (!doc || !doc.documentElement) return;
            doc.documentElement.dataset.theme = theme;
            doc.documentElement.style.colorScheme = theme;
            if (doc.body) doc.body.classList.add('in-embed');
            enhanceV3FrameLinks(doc);
            const h = Math.max(doc.documentElement.scrollHeight, doc.body ? doc.body.scrollHeight : 0, 600);
            frame.style.height = (h + 24) + 'px';
          } catch (_) {}
        };
        frame.addEventListener('load', () => {
          syncFrame();
          setTimeout(syncFrame, 180);
          setTimeout(syncFrame, 500);
          if (!firstLoad) window.scrollTo({ top: 0, behavior: 'smooth' });
          firstLoad = false;
        });
      }
      return;
    }

    const Q = (state.selectedQuarter && qArchive.reports?.[state.selectedQuarter]) || S.QUARTERLY || null;

    if (!Q || !Array.isArray(Q.playbooks)) {
      window.CR_QUARTERLY_SNAP = null;
      root.innerHTML = `
        <div class="report-shell">
          <article class="paper">
            <header class="paper-head">
              <div class="paper-kicker">QUARTERLY OUTLOOK</div>
              <h1 class="paper-title">아직 등록된 분기 전망이 없어요</h1>
              <p class="muted">분기 전망이 발행되면 이곳에 시나리오와 심층 분석 본문이 표시돼요.</p>
            </header>
          </article>
        </div>`;
      return;
    }

    // 2-1: 분기 화면은 오직 Q.visual_snapshot만 읽음 (데일리 실시간 자료와 완전 격리)
    const snap = Q.visual_snapshot || null;
    window.CR_QUARTERLY_SNAP = snap;

    const meta = Q.meta || {};
    const ap = S.ACTIVE_PLAYBOOK || null;
    const isCurrentQ = ap && ap.quarter === meta.quarter && ap.revision === (meta.revision || 'v1');
    const linkEnabled = Boolean(isCurrentQ && ap.enabled === true);
    const isPublished = meta.status === 'published' || meta.status === 'locked';
    const isDraft = !isPublished;
    const rtEst = Q.redteam_estimate || {};

    const pickerHtml = qDates.length ? `
      <div class="weekly-bar">
        <div class="weekly-bar-left">
          <span class="ch-kicker" style="margin:0">QUARTERLY OUTLOOK</span>
          <span class="muted small">분기 전망 (${qDates.length}건)</span>
          ${isDraft ? '<span class="chip q-draft-chip">잠금 전 초안</span>' : (linkEnabled ? '<span class="chip">데일리·주간 연동 중</span>' : '<span class="chip">기준선 잠김 (연동 꺼짐)</span>')}
          ${meta.lock_sha256 ? `<span class="chip tnum" title="기준선 잠금 해시: ${esc(meta.lock_sha256)}">기준선 잠김</span>` : ''}
        </div>
        <label class="weekly-pick-wrap">
          <span class="muted small">분기 선택</span>
          <select id="quarterlyPicker" class="weekly-select">
            ${V3_QUARTERS.map(v => `<option value="${esc(v.quarter)}" ${v.quarter === state.selectedQuarter ? 'selected' : ''}>${esc(v.label)}</option>`).join('')}
            ${qDates.map(d => {
              const qk = d.quarter || d;
              const lbl = d.status === 'draft' ? `${fmtQuarterKr(qk)} (구 v2 초안)` : `${fmtQuarterKr(qk)} (구 v2 · ${d.revision || 'v1'})`;
              return `<option value="${esc(qk)}" ${qk === state.selectedQuarter ? 'selected' : ''}>${esc(lbl)}</option>`;
            }).join('')}
          </select>
        </label>
      </div>` : '';

    const pbs = Q.playbooks || [];
    const hasSlowdown = pbs.some(p => p.id === 'SLOWDOWN');
    // 단일 출처(SSOT): 연동이 켜진 현재 분기만 active_playbook을 읽고, 잠금 전 초안·과거 분기는 항상 Q.playbooks[].probability 최종값을 사용
    const pbStateMap = (linkEnabled && ap.playbooks_state) ? ap.playbooks_state : Object.fromEntries(pbs.map(p => [p.id, p.state]));
    const pbProbMap = (linkEnabled && ap.current_probabilities) ? ap.current_probabilities : Object.fromEntries(pbs.map(p => [p.id, p.probability]));
    const noActive = linkEnabled && ap.active_id === null;
    const condSnaps = (linkEnabled && ap.condition_snapshots) ? ap.condition_snapshots : {};

    const axisByTicker = {};
    pbs.forEach(pb => {
      (pb.long_axes || []).forEach(ax => {
        (ax.basket || []).forEach(tk => { if (!axisByTicker[tk]) axisByTicker[tk] = ax.name || ax.axis_id || ''; });
      });
    });

    const rtParts = pbs
      .filter(p => rtEst[p.id] !== undefined)
      .map((p, idx) => idx === 0 ? `반대편 검토의 확률 ${esc(String(rtEst[p.id]))}%` : `${esc(qPathShort(p.id))} ${esc(String(rtEst[p.id]))}%`)
      .join(' · ');

    const probBarHtml = `
      <div class="q-prob-wrap">
        <div class="q-prob-top tnum">
          <div class="q-prob-items">
            ${pbs.map((p, idx) => {
              const prob = pbProbMap[p.id] ?? p.probability;
              const isBet = idx === 0 || (pbStateMap[p.id] || p.state) === 'ACTIVE';
              const segLbl = isBet ? '우리의 베팅' : qPathShort(p.id);
              return `<span class="q-prob-item q-pi-${esc(String(p.id || '').toLowerCase())}"><i></i><b>${esc(segLbl)}</b> ${prob}%</span>`;
            }).join('')}
          </div>
          ${rtParts ? `<span class="q-rt-note">${rtParts}</span>` : ''}
        </div>
        <div class="q-prob-bar" role="img" aria-label="시나리오 확률 분할 바">
          ${pbs.map((p, idx) => {
            const prob = pbProbMap[p.id] ?? p.probability;
            const isBet = idx === 0 || (pbStateMap[p.id] || p.state) === 'ACTIVE';
            const segLbl = isBet ? '우리의 베팅' : qPathShort(p.id);
            return `<div class="q-seg q-seg-${esc(String(p.id || '').toLowerCase())}" style="width:${prob}%">${prob >= 15 ? `${esc(segLbl)} ${prob}%` : `${prob}%`}</div>`;
          }).join('')}
        </div>
      </div>`;

    // 상단 카드 표면: 3갈래 = 3열, 4갈래 = 2×2 (모바일 1열)
    const cardsHtml = `
      <div class="q-pb-grid ${pbs.length >= 4 ? 'q-pb-4' : ''}">
        ${pbs.map(p => {
          const stKey = pbStateMap[p.id] || p.state || 'STANDBY';
          const sm = Q_STATE_META[stKey] || Q_STATE_META.STANDBY;
          const prob = pbProbMap[p.id] ?? p.probability;
          const axes = p.long_axes || [];
          return `
            <div class="q-pb-card q-pb-${esc(String(p.id || '').toLowerCase())} ${stKey === 'ACTIVE' ? 'is-active' : ''}">
              <div class="q-pb-head">
                <div class="q-pb-id-row">
                  <span class="q-pb-id">${esc(qPathFull(p.id, hasSlowdown))}</span>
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
                      <span class="q-basket">${(ax.basket || []).map(t => `<span class="tb-tk"><b>${esc(t)}</b></span>`).join('')}</span>
                    </div>`).join('')}
                </div>` : ''}
            </div>`;
        }).join('')}
      </div>`;

    const holdBannerHtml = noActive
      ? `<div class="q-hold-banner"><span class="q-state-badge qs-hold">방향 재점검</span> <span>기존 길이 틀렸다는 신호가 켜졌어요. 이번 위클리 리포트에서 다음 길을 다시 정해요.</span></div>`
      : '';

    const trendHtml = isCurrentQ ? buildProbTrendSvg(ap.probability_history, ap.events, pbs.map(p => p.id)) : '';

    const qAsof = snap?.asof || meta.draft_asof || meta.published_at || null;
    const vdata = { rel_perf: null, ratesens: snap?.ratesens || null };
    const storyHtml = (Q.story_blocks || []).map(b => renderBlock(b, {
      lines: [], funnel: null, atlas: snap?.macro_atlas || null,
      mode: 'quarterly', fnPrefix: 'qfn-', vdata, asof: qAsof, snap, qDoc: Q, ap, axisByTicker, pbProbMap, pbStateMap,
    })).join('');

    // 하단 접힘 서랍: 숫자로 정해 둔 기준선과 채점표 (2-6 라벨 통일)
    const fmtCondLine = (c) => {
      const cSnap = condSnaps[c.id];
      let curVal = cSnap?.current_value ?? snap?.rel?.[c.target]?.close ?? null;
      if (curVal == null && snap?.series?.[c.target]?.length) {
        const last = snap.series[c.target][snap.series[c.target].length - 1];
        curVal = last.length >= 5 ? last[4] : last[1];
      }
      const distTxt = cSnap?.distance_display || (curVal != null && c.level ? `${((curVal - c.level) / Math.abs(c.level) * 100 >= 0 ? '+' : '')}${(((curVal - c.level) / Math.abs(c.level)) * 100).toFixed(2)}%` : null);
      const dirTxt = c.direction === 'above' ? '이상' : '이하';
      const asofTag = cSnap?.asof && cSnap?.is_fred ? ` (${cSnap.asof.slice(5).replace('-', '/')} 기준)` : (qAsof ? ` (${qAsof.slice(5).replace('-', '/')} 기준)` : '');
      return `<li class="tnum"><b>${esc(c.target)}</b> ${esc(String(c.level))} ${dirTxt} (${c.days}거래일 연속 · 만기 ${esc(c.expires)})${curVal != null ? ` <span class="muted">· 기준 ${curVal}${asofTag}${distTxt ? ` (${distTxt})` : ''}</span>` : ''}</li>`;
    };

    const fmtExpectKr = (exp) => {
      if (!exp || typeof exp !== 'object') return '';
      return Object.entries(exp).map(([k, rng]) => {
        const [lo, hi] = Array.isArray(rng) ? rng : [null, null];
        const rTxt = (lo != null && hi != null) ? `${lo}~${hi}` : (lo != null ? `${lo} 이상` : `${hi} 미만`);
        return `${qPathShort(k)}: ${rTxt}`;
      }).join(' · ');
    };

    const fmtCompanion = (th) => {
      const tk = String(th.ticker || '').toUpperCase();
      const etfLbl = Q_ETF_NAMES[tk];
      return etfLbl
        ? `<li><b>${esc(etfLbl)}</b> <span class="muted small">${esc(th.note || '')}</span></li>`
        : `<li><b>${esc(th.ticker)}</b> <span class="muted small">${esc(th.note || '')}</span></li>`;
    };

    const drawerPbHtml = pbs.map(p => {
      const ks = p.kill_switch || {};
      const at = p.activation_trigger || {};
      const ms = p.milestones || {};
      return `
        <div class="q-drawer-pb">
          <div class="q-drawer-pb-hd"><b>${esc(qPathFull(p.id, hasSlowdown))}</b> <span class="muted small tnum">(${pbProbMap[p.id] ?? p.probability}%)</span></div>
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
              <div class="q-sec-lbl">함께 보는 종목</div>
              <ul class="q-cond-list">${(p.thermometers || []).map(fmtCompanion).join('')}</ul>
            </div>` : ''}
        </div>`;
    }).join('');

    const watchSugTableHtml = (Q.watchlist_suggestions || []).length ? `
      <div class="q-sec" style="margin-top:14px">
        <div class="q-sec-lbl">참고 가격대 목록 (자동 기록되지 않음)</div>
        <div class="table-scroll">
          <table class="simple">
            <thead><tr><th>종목</th><th>역할</th><th>참고 가격/구간</th><th>이유</th></tr></thead>
            <tbody>
              ${(Q.watchlist_suggestions || []).map(w => `
                <tr>
                  <td><b>${esc(w.ticker)}</b></td>
                  <td><span class="chip">${esc(w.role || '')}</span></td>
                  <td class="tnum">${esc(String(w.level ?? w.zone ?? '-'))}</td>
                  <td class="muted">${esc(w.reason || '')}</td>
                </tr>`).join('')}
            </tbody>
          </table>
        </div>
      </div>` : '';

    const supList = Array.isArray(meta.superseded) ? meta.superseded : [];
    const vfList = Array.isArray(meta.visual_fixes) ? meta.visual_fixes : [];
    const supResults = (ap && Array.isArray(ap.superseded_results)) ? ap.superseded_results : [];
    const vfCardsHtml = vfList.map(vf => `
      <div class="q-sup-card">
        <div class="q-sup-hd tnum">
          <b>${esc(vf.label || '화면 수정')}</b>
          ${vf.date ? `<span class="chip">${esc(vf.date)} · 잠금 조건·본문 불변</span>` : ''}
        </div>
        ${vf.note ? `<p class="muted small" style="margin:4px 0 0">${esc(vf.note)}</p>` : ''}
      </div>`).join('');
    const supersededBlockHtml = (supList.length || vfList.length) ? `
      <div class="q-sec" style="margin-top:14px">
        <div class="q-sec-lbl">개정 이력 (개정 ${supList.length}건${vfList.length ? ` · 화면 수정 ${vfList.length}건` : ''} — 이전 기준선은 만기까지 채점 유지)</div>
        ${vfCardsHtml}
        ${supList.map(s => {
          const rev = s.revision || 'v1';
          const probsTxt = s.probabilities
            ? Object.entries(s.probabilities).map(([k, v]) => `${qPathShort(k)} ${v}%`).join(' · ')
            : '';
          const sr = supResults.find(x => x.revision === rev);
          const msVals = sr ? Object.values(sr.milestones || {}) : [];
          const ksVals = sr ? Object.values(sr.kill_switch || {}) : [];
          const trigKs = ksVals.filter(x => x.triggered).length;
          const retiredVals = sr ? Object.values(sr.retired || {}) : [];
          return `
            <div class="q-sup-card">
              <div class="q-sup-hd tnum">
                <b>${esc(rev)}</b>
                <span class="chip">${esc(s.published_at || '')} 발행 → ${esc(s.superseded_at || '')} 개정</span>
                ${s.lock_sha256 ? `<span class="muted small">잠금 ${esc(String(s.lock_sha256).slice(0, 12))}</span>` : ''}
              </div>
              ${s.title ? `<div class="small" style="margin-top:4px"><b>${esc(s.title)}</b></div>` : ''}
              ${probsTxt ? `<div class="muted small tnum" style="margin-top:2px">당시 확률: ${esc(probsTxt)}</div>` : ''}
              ${s.reason ? `<p class="muted small" style="margin:4px 0 0">${esc(s.reason)}</p>` : ''}
              ${sr ? `<div class="muted small tnum" style="margin-top:4px">만기 채점 유지(${esc(sr.last_evaluated || '')} 기준): 킬 ${ksVals.length}건(발동 ${trigKs}건) · 이정표 ${msVals.length}건 추적 중</div>` : ''}
              ${retiredVals.length ? `<div class="muted small tnum" style="margin-top:2px">채점 멈춤 ${retiredVals.length}건: ${retiredVals.map(r => esc(String(r.id || ''))).join(' · ')} — ${esc(retiredVals[0].note || '')}</div>` : ''}
              <details style="margin-top:6px"><summary class="muted small" style="cursor:pointer">옛 기준선 상세 보기</summary><pre class="q-pre" style="margin-top:6px">${esc(JSON.stringify(s, null, 2))}</pre></details>
            </div>`;
        }).join('')}
      </div>` : `
      <div class="q-sec" style="margin-top:14px">
        <div class="q-sec-lbl">개정 이력 (0건 · ${esc(meta.revision || 'v1')} 최초 버전)</div>
        <p class="muted small">확정된 기준선을 바꾸려면 다음 개정 승인 절차가 필요해요. 아직 바뀐 옛 기준선은 없어요.</p>
      </div>`;

    const techDrawerHtml = `
      <details class="fold q-tech-drawer">
        <summary>숫자로 정해 둔 기준선과 채점표</summary>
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

    const headerBetCardsHtml = Array.isArray(Q.big_predictions) && Q.big_predictions.length ? `
      <div class="qv-bet-cards" style="margin-top:16px">
        ${Q.big_predictions.map((it, idx) => {
          const whenTxt = it.when || it.scoring?.event_window || it.scoring?.expiry || '';
          const metaParts = [it.kicker || `큰 예측 ${idx + 1}`];
          if (!it.kicker && it.ticker) metaParts.push(it.ticker);
          if (!it.kicker && whenTxt) metaParts.push(whenTxt);
          const titleTxt = it.title || it.claim || it.statement || '';
          const subTxt = it.detail || it.consensus_note || it.why_bold || (it.expected_range ? `기대 범위 ${it.expected_range}` : '');
          return `
          <div class="qv-bet-card">
            <div class="qv-bc-meta tnum">${esc(metaParts.join(' · '))}</div>
            <div class="qv-bc-title">${esc(titleTxt)}</div>
            ${subTxt ? `<div class="qv-bc-sub">${esc(subTxt)}</div>` : ''}
          </div>`;
        }).join('')}
      </div>` : '';

    const headKickerParts = ['QUARTERLY OUTLOOK', fmtQuarterKr(meta.quarter || '')];
    if (isDraft) {
      headKickerParts.push(meta.draft_asof ? `잠금 전 초안 · ${meta.draft_asof} 자료` : '잠금 전 초안');
    } else {
      const pubDate = meta.published_at ? String(meta.published_at).slice(0, 10) : '';
      const dataAsof = meta.draft_asof || meta.asof || snap?.asof || '';
      if (pubDate) headKickerParts.push(`${pubDate} 발행`);
      if (dataAsof) headKickerParts.push(`${dataAsof} 자료`);
    }

    root.innerHTML = `
      <div class="report-shell">
        ${pickerHtml}
        <article class="paper">
          <header class="paper-head">
            <div class="paper-kicker tnum">${esc(headKickerParts.join(' · '))}</div>
            <h1 class="paper-title q-paper-title">${esc((Q.header && Q.header.headline) || meta.title || `${fmtQuarterKr(meta.quarter)} 분기 전망`)}</h1>
            ${meta.subtitle ? `<p class="paper-lead">${esc(meta.subtitle)}</p>` : ''}
            ${holdBannerHtml}
            ${probBarHtml}
            ${headerBetCardsHtml}
          </header>
          ${Q.schema_version === 'v2.4' ? '' : cardsHtml}
          ${trendHtml}
          <div class="story-flow">${storyHtml}</div>
          ${citeHtml}
          ${renderUsageFooter(Q)}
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
    root.querySelectorAll('[data-qrev]').forEach(a => a.addEventListener('click', (e) => {
      e.preventDefault();
      const qk = a.dataset.qrev;
      const target = document.getElementById('qrev-' + qk) || document.getElementById('qrev-bvo-' + qk);
      if (target) target.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }));

    U.bindMacroAtlas(root, snap?.macro_atlas, 'quarterly');
    U.mountMiniCharts(root);
    U.mountInlineCharts(root, []);
  }

  window.CR_REPORT = { renderDaily, renderWeekly, renderQuarterly };
})();