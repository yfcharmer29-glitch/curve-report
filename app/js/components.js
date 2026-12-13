/* =========================================================
 * components.js — 에디토리얼 시각 부품 (FT + Linear 스타일)
 * ① 4단계 가로 에디토리얼 돈의 흐름 (HTML Grid + 1.5px 직선 화살표)
 * ② 200일선·52주 초슬림 위치 바 (4px 트랙 + 8px 마커)
 * ③ 매출·마진·FCF 고해상도 미니 차트 (Chart.js, 2색 절제 팔레트)
 * ④ 섹터 피어 비교표 (세로선 제거, 가로 1px 구분선, ● 통과 / ○ 탈락)
 * ========================================================= */
(function () {
  'use strict';
  const E = window.CR_ENGINE;
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  // 차트 작도 기본색: 트레이딩뷰 시그니처 블루 (#2962FF)
  const TV_BLUE = E.TV_BLUE || '#2962FF';
  const TYPE_LABEL = { hline: '수평선', trend: '추세선', ray: '연장 사선', channel: '평행 채널', channel2: '이중 채널', zone: '박스(FVG)', triangle: '삼각형', fib: '피보나치', fibext: '피보 확장', pair: '묶음 수렴' };
  const LIGHT_LABEL = { green: '양호', yellow: '주의', red: '경고' };

  const hexA = (hex, a) => {
    const h = String(hex || TV_BLUE).replace('#', '');
    if (h.length !== 6) return `rgba(41,98,255,${a})`;
    const n = parseInt(h, 16);
    return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
  };

  function roleTag(lineOrRole) {
    if (lineOrRole && typeof lineOrRole === 'object') {
      return `<span class="tag">${esc(E.lineTagShort(lineOrRole))}</span>`;
    }
    return `<span class="tag">${esc(E.roleShort(lineOrRole))}</span>`;
  }
  function toneChip(text, tone) {
    const dot = tone === 'up' ? '<i class="sdot sdot-up"></i>' : tone === 'down' ? '<i class="sdot sdot-down"></i>' : tone === 'warn' ? '<i class="sdot sdot-warn"></i>' : '';
    return `<span class="chip">${dot}${esc(text)}</span>`;
  }
  function meaningChip(text, colorName) {
    const cls = colorName ? `chip-m-${colorName}` : 'chip-m-gray';
    return `<span class="chip ${cls}"><i class="mdot mdot-${colorName || 'gray'}"></i>${esc(text)}</span>`;
  }
  function lineVerdictChips(sig, line) {
    if (!sig) {
      const lp = line ? E.livePosition(line) : null;
      if (lp && !lp.hasData) return `<span class="chip chip-m-gray">시세가 없어 아직 판정 못 해요</span>`;
      return `<span class="chip chip-m-gray">다음 리포트에서 판정해요</span>${lp && lp.label ? `<span class="chip tnum">${esc(lp.label)}</span>` : ''}`;
    }
    if (sig.state === 'nodata') {
      return `<span class="chip chip-m-gray">시세가 없어 아직 판정 못 해요</span>`;
    }
    const chips = [];
    const col = E.meaningColor(sig.meaning, sig.state);
    const sinceTxt = E.formatSince(sig.since);
    const stTxt = sig.state_ko + (sinceTxt ? ` · ${sinceTxt}` : '');
    chips.push(meaningChip(stTxt, col));
    // 한 줄 선의 역할 칩(지금 받침 / 지금 천장) + 역할 전환
    if (sig.level !== undefined && sig.level !== null && (sig.acting_as === 'support' || sig.acting_as === 'resistance')) {
      let rTxt = sig.acting_as === 'support' ? '지금 받침' : '지금 천장';
      if (sig.flip && sig.flip.from && sig.flip.to) {
        const fTxt = sig.flip.to === 'support' ? '저항→지지 전환' : '지지→저항 전환';
        rTxt += ` · ${fTxt}${sig.flip.retested ? ' · 확인' : ''}`;
      }
      chips.push(`<span class="chip chip-role">${esc(rTxt)}</span>`);
    }
    // 구간 도형(박스·채널·수렴) 정보 칩: 기울기(횡보·상승·하락) + 안에 머문 일수 (v2.2)
    const rangeBits = [];
    if (sig.trend_ko) rangeBits.push(sig.trend_ko);
    if (Number(sig.inside_days) > 0) rangeBits.push(`안에서 ${Number(sig.inside_days)}일째`);
    if (rangeBits.length) chips.push(`<span class="chip chip-m-gray chip-range">${esc(rangeBits.join(' · '))}</span>`);
    // 거래량 주의 칩
    const vNote = sig.volume && sig.volume.note;
    if (vNote === 'light') {
      chips.push(`<span class="chip chip-m-orange">거래량 적음 — 가짜일 수 있어요</span>`);
    } else if (vNote === 'heavy') {
      chips.push(`<span class="chip chip-m-green">거래량 실림</span>`);
    }
    return chips.join(' ');
  }

  // ---------- ① 4단계 가로 에디토리얼 돈의 흐름 ----------
  const ARROW_SVG = `<div class="eflow-arrow" aria-hidden="true"><svg viewBox="0 0 28 16"><line x1="2" y1="8" x2="22" y2="8" stroke="#9B9A94" stroke-width="1.5"/><polyline points="17 3.5 22.5 8 17 12.5" fill="none" stroke="#9B9A94" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg></div>`;

  function moneyFlow(signals, calm) {
    const fallback = {
      rate:   { no: '01', title: '돈값', sub: '미국 2년물 금리',     desc: '금리 수준과 연준 방향' },
      credit: { no: '02', title: '신용', sub: 'HYG/IEF · 가산금리', desc: '신용 스프레드와 AI 빚 사슬' },
      flow:   { no: '03', title: '수급', sub: '자금 이동',          desc: '큰손 자금의 섹터 회전' },
      order:  { no: '04', title: '주문', sub: '실제 출하·수주',     desc: '현장 주문과 실적 추정치' },
    };
    const cards = signals.map((s, idx) => {
      const fb = fallback[s.key] || { no: '0' + (idx + 1), title: s.label, sub: s.sub || '', desc: '' };
      const bottleneck = !calm && s.light !== 'green';
      const dotCls = s.light === 'green' ? 'sdot-up' : s.light === 'yellow' ? 'sdot-warn' : 'sdot-down';
      return `
        <div class="eflow-card ${bottleneck ? 'is-bottleneck' : ''}">
          <div class="eflow-top">
            <span class="eflow-no">${fb.no}</span>
            <span class="eflow-state"><i class="sdot ${dotCls}"></i>${LIGHT_LABEL[s.light]}</span>
          </div>
          <div class="eflow-title">${esc(s.label || fb.title)}</div>
          <div class="eflow-sub">${esc(s.sub || fb.sub)}</div>
          <div class="eflow-desc">${esc(calm ? '평시 안정 흐름 유지' : (s.note || fb.desc))}</div>
          ${bottleneck ? '<div class="eflow-flag">병목 · 압박 단계</div>' : ''}
        </div>${idx < signals.length - 1 ? ARROW_SVG : ''}`;
    }).join('');
    return `<div class="eflow">${cards}</div>`;
  }

  // ---------- ② 200일선 · 52주 초슬림 위치 바 (4px 트랙 + 8px 마커) ----------
  function posBar(ticker, stOverride) {
    const st = stOverride ? {
      close: stOverride.close,
      ma200: stOverride.ma200,
      low52: stOverride.low52,
      high52: stOverride.high52,
      vs200: stOverride.vs200_pct ?? stOverride.vs200,
    } : E.stockStats(ticker);
    if (!st || st.close == null || st.low52 == null || st.high52 == null || st.ma200 == null) return '';
    const lo = st.low52, hi = st.high52, span = hi - lo || 1;
    const p = (v) => Math.max(0, Math.min(100, (v - lo) / span * 100));
    const curP = p(st.close), ma200P = p(st.ma200);
    const edge = (x) => x < 16 ? 'edge-l' : x > 84 ? 'edge-r' : '';
    return `
    <div class="posbar">
      <div class="posbar-head">
        <span>52주 가격 범위</span>
        <span class="tnum">200일선 대비 <b class="${st.vs200 >= 0 ? 'up' : 'down'}">${E.fmtPct(st.vs200)}</b></span>
      </div>
      <div class="posbar-stage">
        <div class="posbar-track">
          <div class="posbar-tick" style="left:${ma200P}%" title="200일선 ${E.fmtPrice(ticker, st.ma200)}">
            <span class="posbar-tick-label ${edge(ma200P)}">200일 ${E.fmtPrice(ticker, st.ma200)}</span>
          </div>
          <div class="posbar-dot" style="left:${curP}%" title="현재가 ${E.fmtPrice(ticker, st.close)}">
            <span class="posbar-cur-label tnum ${edge(curP)}">${E.fmtPrice(ticker, st.close)}</span>
          </div>
        </div>
      </div>
      <div class="posbar-foot tnum">
        <span>52주 저점 ${E.fmtPrice(ticker, lo)}</span>
        <span>52주 고점 ${E.fmtPrice(ticker, hi)}</span>
      </div>
    </div>`;
  }

  // ---------- ③ 매출 · 영업이익률 · FCF 미니 차트 (Chart.js · 컨테이너별 독립 수명주기) ----------
  const miniChartsByContainer = new Map();
  function destroyMiniCharts(container) {
    if (container) {
      const list = miniChartsByContainer.get(container) || [];
      list.forEach(c => { try { c.destroy(); } catch {} });
      miniChartsByContainer.delete(container);
      return;
    }
    for (const list of miniChartsByContainer.values()) {
      list.forEach(c => { try { c.destroy(); } catch {} });
    }
    miniChartsByContainer.clear();
  }
  function hasMountedMiniCharts(container) {
    if (!container) return false;
    const targets = container.querySelectorAll('canvas[data-mc-ticker]');
    if (!targets.length) return true;
    const list = miniChartsByContainer.get(container) || [];
    return list.length > 0 && Array.from(targets).every(cv => cv.dataset.mcMounted === '1');
  }

  function miniChartsPlaceholder(ticker, fdOverride) {
    const fd = fdOverride !== undefined ? fdOverride : window.CR_SAMPLE.FACTS_STATIC.fundamentals[ticker];
    if (!fd) return '';
    const qAttr = fdOverride ? ` data-qfund="${esc(JSON.stringify(fdOverride))}"` : '';
    if (fd.quarterly_missing) {
      const g = fd.e0 && fd.e1 ? ((fd.e1 - fd.e0) / Math.abs(fd.e0) * 100) : null;
      return `
      <div class="minicharts">
        <div class="minichart">
          <div class="minichart-head"><span>EPS 추정치</span><b class="tnum">${fd.e1 != null ? '$' + fd.e1 : '-'}</b></div>
          <div class="minichart-box"><canvas data-mc-ticker="${ticker}" data-mc-kind="eps_series"${qAttr}></canvas></div>
        </div>
        <div class="minichart">
          <div class="minichart-head"><span>내년 이익 성장</span><b class="tnum ${g != null && g >= 0 ? 'up' : 'down'}">${g != null ? E.fmtPct(g, 0) : '-'}</b></div>
          <div class="muted small" style="margin-top:8px;line-height:1.5">올해 $${fd.e0 ?? '-'} → 내년 $${fd.e1 ?? '-'}<br>다음 실적 ${fd.er_date || '미정'}</div>
        </div>
        <div class="minichart">
          <div class="minichart-head"><span>분기 매출·마진·FCF</span><b class="muted">2단계</b></div>
          <div class="muted small" style="margin-top:8px;line-height:1.5">기존 백업에 분기 시계열이 없어 2단계 자동 수집 때 연결돼요.</div>
        </div>
      </div>`;
    }
    const last = (arr) => (Array.isArray(arr) && arr.length ? arr[arr.length - 1] : null);
    const revV = last(fd.revenue), opmV = last(fd.op_margin), fcfV = last(fd.fcf);
    if (revV == null && opmV == null && fcfV == null) return '';
    const fcfDefLbl = fd.fcf_def === 'company_adjusted' ? '조정 FCF' : '영업현금흐름 − 설비투자';
    const srcMap = { yahoo_timeseries: 'Yahoo 공시 시계열', yfinance: 'Yahoo 공시 시계열' };
    const fiscalPart = fd.non_calendar_fy && fd.latest_fiscal_label ? ` · ${esc(fd.latest_fiscal_label)}` : '';
    const periodSpan = fd.periods?.length ? `최근 ${fd.periods.length}분기 (${esc(fd.periods[0])}~${esc(fd.periods[fd.periods.length - 1])})` : '';
    const srcPart = fdOverride && fd.source ? ` · 출처: ${esc(srcMap[fd.source] || fd.source)}` : '';
    const asofPart = fdOverride && fd.asof ? ` (${esc(fd.asof)} 기준)` : '';
    const srcLbl = (fdOverride || fiscalPart)
      ? `<div class="mc-foot muted small tnum">${periodSpan}${fiscalPart}${srcPart}${asofPart} · FCF 기준: ${fcfDefLbl}</div>`
      : '';
    return `
    <div class="minicharts">
      <div class="minichart">
        <div class="minichart-head"><span>매출</span><b class="tnum">${revV != null ? '$' + revV + 'B' : '-'}</b></div>
        <div class="minichart-box"><canvas data-mc-ticker="${ticker}" data-mc-kind="revenue"${qAttr}></canvas></div>
      </div>
      <div class="minichart">
        <div class="minichart-head"><span>영업이익률</span><b class="tnum">${opmV != null ? opmV + '%' : '-'}</b></div>
        <div class="minichart-box"><canvas data-mc-ticker="${ticker}" data-mc-kind="op_margin"${qAttr}></canvas></div>
      </div>
      <div class="minichart">
        <div class="minichart-head"><span>${fd.fcf_def === 'company_adjusted' ? '조정 FCF' : 'FCF'} <small class="muted" style="font-weight:400">${fd.fcf_def === 'company_adjusted' ? '' : '영업현금−설비'}</small></span><b class="tnum">${fcfV != null ? '$' + fcfV + 'B' : '-'}</b></div>
        <div class="minichart-box"><canvas data-mc-ticker="${ticker}" data-mc-kind="fcf"${qAttr}></canvas></div>
      </div>
    </div>${srcLbl}`;
  }

  function mountMiniCharts(container) {
    if (!window.Chart || !container) return;
    if (container.offsetParent === null && container.clientWidth < 40) return;
    destroyMiniCharts(container);
    const list = [];
    const isDark = document.documentElement.dataset.theme === 'dark';
    const cPrior  = isDark ? '#34363D' : '#D6D5CE';
    const cMain   = isDark ? '#ECEBE6' : '#191918';
    const cAccent = isDark ? '#6C92BF' : '#1E3A5F';
    const cBorder = isDark ? '#26272B' : '#E6E5E0';
    const cTick   = isDark ? '#6E6D68' : '#9B9A94';
    const cTipBg  = isDark ? '#ECEBE6' : '#191918';
    const cTipTx  = isDark ? '#111214' : '#FFFFFF';

    container.querySelectorAll('canvas[data-mc-ticker]').forEach(cv => {
      const ticker = cv.dataset.mcTicker, kind = cv.dataset.mcKind;
      let fd = null;
      if (cv.dataset.qfund) {
        try { fd = JSON.parse(cv.dataset.qfund); } catch {}
      }
      if (!fd) fd = window.CR_SAMPLE.FACTS_STATIC.fundamentals[ticker];
      if (!fd) return;
      const vals = fd[kind];
      if (!vals) return;
      const isLine = kind === 'op_margin';
      const unit = kind === 'op_margin' ? '%' : kind === 'eps_series' ? '' : 'B';
      const prefix = kind === 'op_margin' ? '' : '$';
      const accent = kind === 'fcf' || kind === 'eps_series' ? cAccent : cMain;

      const cfgLabels = (fd.non_calendar_fy && Array.isArray(fd.fiscal_short_periods) && fd.fiscal_short_periods.length === vals.length)
        ? fd.fiscal_short_periods
        : fd.periods;
      const cfg = isLine ? {
        type: 'line',
        data: {
          labels: cfgLabels,
          datasets: [{
            data: vals,
            borderColor: cAccent,
            borderWidth: 1.8,
            tension: 0.25,
            fill: false,
            pointRadius: vals.map((_, i) => i === vals.length - 1 ? 3.5 : 2),
            pointBackgroundColor: vals.map((_, i) => i === vals.length - 1 ? cAccent : cPrior),
            pointBorderColor: vals.map((_, i) => i === vals.length - 1 ? cAccent : cTick),
            pointHoverRadius: 4.5,
          }],
        },
      } : {
        type: 'bar',
        data: {
          labels: cfgLabels,
          datasets: [{
            data: vals,
            backgroundColor: vals.map((_, i) => i === vals.length - 1 ? accent : cPrior),
            borderRadius: 2,
            barPercentage: 0.56,
            categoryPercentage: 0.78,
          }],
        },
      };

      cfg.options = {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: cTipBg,
            titleColor: cTipTx,
            bodyColor: cTipTx,
            padding: 8,
            displayColors: false,
            callbacks: { label: (ctx) => `${prefix}${ctx.parsed.y}${unit}` },
          },
        },
        scales: {
          x: {
            grid: { display: false },
            border: { color: cBorder },
            ticks: { color: cTick, font: { size: 10, family: 'Pretendard, sans-serif' } },
          },
          y: {
            display: false,
            grid: { display: false },
            grace: '15%',
          },
        },
      };
      list.push(new window.Chart(cv.getContext('2d'), cfg));
      cv.dataset.mcMounted = '1';
    });
    miniChartsByContainer.set(container, list);
  }

  // ---------- ④ 섹터 피어 비교표 (파이낸셜 타임즈 스타일) ----------
  const EV_NAMES = ['매출가속', '마진확대', 'FCF', '가벼운설비', '서프라이즈'];
  function peerTable(sec) {
    const rjList = window.CR_SAMPLE?.LEDGER?.stock_role_judgments || [];
    const rjMeta = {
      LONG_ACTIONABLE:  { label: '롱 후보', cls: 'rb-long' },
      SHORT_ACTIONABLE: { label: '숏 후보', cls: 'rb-short' },
      THERMOMETER:      { label: '온도계',  cls: 'rb-thermo' },
      WATCH_ONLY:       { label: '보류',    cls: 'rb-watch' },
    };
    const rjTag = (tk) => {
      const hit = rjList.find(x => String(x.symbol || '').toUpperCase() === tk);
      const m = hit && rjMeta[hit.role_verdict];
      return m ? ` <span class="role-badge ${m.cls}" title="${esc(hit.role_reason || '')}">${m.label}</span>` : '';
    };
    const rows = sec.peers.map(p => `
      <tr class="${p.pass ? 'pass' : 'fail'}">
        <td class="tk"><b class="tk-link" data-chart="${p.ticker}">${p.ticker}</b>${rjTag(p.ticker)}<small>${esc(p.name)}</small></td>
        <td class="tnum">${p.liquidity_ok ? '충족' : '미달'}</td>
        <td><span class="evdots" title="${EV_NAMES.join(' · ')}">${p.ev.map((v, i) => `<i class="${v ? 'on' : ''}" title="${EV_NAMES[i]}"></i>`).join('')}</span><span class="evcnt tnum">${p.evCount}/5</span></td>
        <td class="tnum">${p.tracks.length ? p.tracks.map(t => `<span class="trk">${t}</span>`).join('') : '<span class="muted">-</span>'}</td>
        <td class="tnum ${p.rs1m >= 0 ? 'up' : 'down'}">${E.fmtPct(p.rs1m)}</td>
        <td class="tnum ${p.eps_accel >= 0 ? 'up' : 'down'}">${E.fmtPct(p.eps_accel * 100, 0)}</td>
        <td class="verdict-cell">${p.pass ? '<span class="v-pass"><i class="sdot sdot-up"></i>통과</span>' : '<span class="v-fail"><i class="sdot sdot-hollow"></i>탈락</span>'}</td>
        <td class="reason">${esc(p.reason)}</td>
      </tr>`).join('');
    return `
    <div class="table-scroll">
      <table class="peer">
        <thead><tr><th>종목</th><th>유동성</th><th title="${EV_NAMES.join(' · ')}">버는 증거</th><th>추세</th><th>RS 1개월</th><th>이익 가속</th><th>판정</th><th>1줄 사유</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </div>`;
  }

  // ---------- 본문 임베디드 Lightweight Charts (chart_single · 작업대와 100% 동일 작도 엔진) ----------
  const inlineChartsByContainer = new Map();
  function destroyInlineCharts(container) {
    if (container) {
      const list = inlineChartsByContainer.get(container) || [];
      list.forEach(item => {
        try { item.cleanup?.(); } catch {}
        try { item.ro?.disconnect(); } catch {}
        try { item.chart?.remove(); } catch {}
      });
      inlineChartsByContainer.delete(container);
      return;
    }
    for (const list of inlineChartsByContainer.values()) {
      list.forEach(item => {
        try { item.cleanup?.(); } catch {}
        try { item.ro?.disconnect(); } catch {}
        try { item.chart?.remove(); } catch {}
      });
    }
    inlineChartsByContainer.clear();
  }

  function hasMountedInlineCharts(container) {
    if (!container) return false;
    const nodes = container.querySelectorAll('.ichart-mount[data-sym]');
    if (!nodes.length) return true;
    const list = inlineChartsByContainer.get(container) || [];
    return list.length >= nodes.length && Array.from(nodes).every(n => n.dataset.ichMounted === '1');
  }

  function normalizeUserLines(userLines) {
    const norm = window.CR_CHART?.normalizeLine;
    const arr = Array.isArray(userLines) ? userLines : [];
    return norm ? arr.map(norm).filter(Boolean) : arr.map(l => ({ ...l, ticker: E.resolveSymbol(l.ticker), color: l.color || TV_BLUE }));
  }

  function refreshInlineOverlays(container, userLines) {
    if (!container) return;
    const list = inlineChartsByContainer.get(container) || [];
    if (!list.length) return;
    const normalized = normalizeUserLines(userLines);
    list.forEach(item => {
      try { item.updateLines(normalized); } catch {}
      try { item.resizeIfNeeded(); } catch {}
    });
  }

  function mountInlineCharts(container, userLines) {
    const LWC = window.LightweightCharts;
    const S = window.CR_SAMPLE;
    if (!LWC || !container) return;
    // 숨겨진 탭(display:none)에서는 0px로 깨진 차트를 만들지 않고, 탭이 보일 때 정확히 마운트
    if (container.offsetParent === null && container.clientWidth < 40) return;

    destroyInlineCharts(container);
    const list = [];
    const normalizedAll = normalizeUserLines(userLines);

    const isDark = document.documentElement.dataset.theme === 'dark';
    const tc = isDark
      ? { bg: '#17181B', text: '#9A9993', grid: '#1E2025', border: '#26272B', lblBd: '#26272B', up: '#3A9D68', down: '#D15A5A', ma20: '#6C92BF', ma200: '#6E6D68', warn: '#C28F47', accent: '#6C92BF', lblBg: 'rgba(23,24,27,0.9)' }
      : { bg: '#FFFFFF', text: '#6B6B66', grid: '#F3F2EE', border: '#E6E5E0', lblBd: '#E6E5E0', up: '#1D6F42', down: '#B43B3B', ma20: '#1E3A5F', ma200: '#9B9A94', warn: '#9A6B2F', accent: '#1E3A5F', lblBg: 'rgba(255,255,255,0.9)' };
    const toneColor = (t) => t === 'up' ? tc.up : t === 'down' ? tc.down : t === 'warn' ? tc.warn : tc.accent;

    container.querySelectorAll('.ichart-mount[data-sym]').forEach(el => {
      const sym = E.resolveSymbol(el.dataset.sym);
      const isQMode = el.dataset.qmode === '1';
      const qAsof = el.dataset.asof || '';
      let barsAll = null;
      let isLineOnly = false;
      if (isQMode) {
        const snapSeries = window.CR_QUARTERLY_SNAP?.series?.[sym] || window.CR_QUARTERLY_SNAP?.series?.[el.dataset.sym];
        if (Array.isArray(snapSeries) && snapSeries.length) {
          const filtered = qAsof ? snapSeries.filter(r => String(r[0]) <= qAsof) : snapSeries;
          if (filtered.length && filtered[0].length >= 5) {
            barsAll = filtered.map(r => ({ time: r[0], open: r[1], high: r[2], low: r[3], close: r[4] }));
          } else {
            isLineOnly = true;
            barsAll = filtered.map(r => ({ time: r[0], open: r[1], high: r[1], low: r[1], close: r[1] }));
          }
        } else {
          const raw = S.BARS[sym] || [];
          barsAll = qAsof ? raw.filter(b => b.time <= qAsof) : raw;
        }
      } else {
        barsAll = S.BARS[sym];
      }
      if (!barsAll || !barsAll.length) {
        el.innerHTML = '<div class="muted small" style="padding:12px">시세 데이터가 없어요.</div>';
        el.dataset.ichMounted = '1';
        return;
      }

      const cwNow = el.clientWidth;
      if (cwNow < 40) return;

      const isNarrow = window.innerWidth <= 640;
      const reqDays = Number(el.dataset.days) || 0;
      const visibleN = reqDays >= 60 ? Math.min(barsAll.length, reqDays) : (isNarrow ? 85 : 130);
      const bars = barsAll;
      const bDates = bars.map(b => b.time);
      const dec = S.UNIVERSE[sym]?.dec ?? 2;
      const h = isNarrow ? 310 : 380;
      const w = Math.max(cwNow, 120);

      const canLog = bars.every(b => b.low > 0);
      el.innerHTML = '';
      const chart = LWC.createChart(el, {
        width: w, height: h,
        layout: { background: { type: 'solid', color: tc.bg }, textColor: tc.text, fontFamily: 'Pretendard, Malgun Gothic, sans-serif', fontSize: 12, attributionLogo: false },
        grid: { vertLines: { color: tc.grid }, horzLines: { color: tc.grid } },
        rightPriceScale: { mode: canLog ? 1 : 0, borderColor: tc.border, scaleMargins: { top: 0.06, bottom: 0.08 } },
        timeScale: { borderColor: tc.border, rightOffset: 6, timeVisible: false },
        crosshair: { mode: 0 },
        handleScroll: { mouseWheel: false, pressedMouseMove: true, horzTouchDrag: true, vertTouchDrag: false },
        handleScale: { mouseWheel: false, pinch: true, axisPressedMouseMove: true },
        localization: { locale: 'ko-KR' },
      });

      const candle = isLineOnly
        ? chart.addLineSeries({ color: tc.accent, lineWidth: 2, priceFormat: { type: 'price', precision: dec, minMove: Math.pow(10, -dec) } })
        : chart.addCandlestickSeries({
            upColor: tc.up, downColor: tc.down, borderVisible: false, wickUpColor: tc.up, wickDownColor: tc.down,
            priceFormat: { type: 'price', precision: dec, minMove: Math.pow(10, -dec) },
          });
      candle.setData(isLineOnly
        ? bars.map(b => ({ time: b.time, value: b.close }))
        : bars.map(b => ({ time: b.time, open: b.open, high: b.high, low: b.low, close: b.close })));

      // 20일·200일선 (전체 봉 기준으로 계산해 앞쪽도 끊기지 않게)
      const firstTime = bars[0].time;
      const m20 = E.maSeriesFromBars(barsAll, 20).filter(p => p.time >= firstTime);
      const m200 = E.maSeriesFromBars(barsAll, 200).filter(p => p.time >= firstTime);
      const maOpt = (c, style = 0) => ({ color: c, lineWidth: 1.2, lineStyle: style, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
      if (m20.length) chart.addLineSeries(maOpt(tc.ma20)).setData(m20);
      if (m200.length) chart.addLineSeries(maOpt(tc.ma200, 2)).setData(m200);

      // 블록 주석 수평선 (선 설명 텍스트 없이 깔끔하게 가격선만 표시)
      let anns = [];
      try { anns = JSON.parse(el.dataset.anns || '[]'); } catch {}
      anns.forEach(a => {
        if (a.kind === 'hline' && a.price != null) {
          candle.createPriceLine({ price: a.price, color: toneColor(a.tone), lineWidth: 1.5, lineStyle: 2, axisLabelVisible: true, title: '' });
        }
      });

      // 사용자가 [차트 작업대]에 그려둔 선/추세선/채널/박스/삼각형/피보나치 (분기 모드에서는 겹치지 않음)
      let myLines = isQMode ? [] : normalizedAll.filter(l => l.ticker === sym);
      let userPriceLines = [];
      let hoverId = null;

      const syncHlines = () => {
        userPriceLines.forEach(pl => { try { candle.removePriceLine(pl); } catch {} });
        userPriceLines = [];
        const hexAFn = window.CR_CHART?.hexA || hexA;
        myLines.forEach(l => {
          if (l.type === 'hline' && isFinite(l.price)) {
            const col = l.color || TV_BLUE;
            userPriceLines.push(candle.createPriceLine({
              price: l.price,
              color: hexAFn(col, 0.6),
              lineWidth: 1,
              lineStyle: 0,
              axisLabelVisible: true,
              title: '',
            }));
          }
        });
      };
      syncHlines();

      // 투명 오버레이 캔버스 + 호버 툴팁은 항상 장착 (작업대에서 새 선을 추가하고 돌아왔을 때 즉시 반영)
      const cv = document.createElement('canvas');
      cv.className = 'ichart-ov';
      el.appendChild(cv);
      const tipEl = document.createElement('div');
      tipEl.className = 'ichart-tip';
      el.appendChild(tipEl);

      // 본문(1년치) 경계 이전 날짜가 포함된 작도가 있으면 4년치 날짜 캐시를 비동기 확보해 음수 논리 인덱스를 1거래일 오차 없이 정렬
      const hasPreRangeShape = (arr) => {
        if (!arr.length || !bDates.length) return false;
        const firstD = bDates[0];
        return arr.some(l =>
          (l.p1?.time && l.p1.time < firstD) ||
          (l.p2?.time && l.p2.time < firstD) ||
          (l.p3?.time && l.p3.time < firstD) ||
          (l.t1 && l.t1 < firstD) ||
          (l.t2 && l.t2 < firstD) ||
          (Array.isArray(l.points) && l.points.some(pt => pt?.time && pt.time < firstD))
        );
      };

      // Y축(가격축) 스케일 변화 실시간 감지용 기준 가격 2점 + X축 논리 인덱스 2점
      const recentSlice = bars.slice(-visibleN);
      const refLo = Math.min(...recentSlice.map(b => b.low));
      const refHiRaw = Math.max(...recentSlice.map(b => b.high));
      const refHi = refHiRaw > refLo ? refHiRaw : (refLo * 1.1 || 1);
      const refIdxA = 0;
      const refIdxB = Math.max(1, bars.length - 1);

      let watchRaf = null, isVisible = true, pointerDown = false;
      let lastSig = '', forceRedraw = true;
      const cleanupFns = [];

      const getPaneSize = () => {
        const cw = el.clientWidth, ch = el.clientHeight;
        const ts = chart.timeScale();
        let paneW = ts.width();
        let paneH = 0;
        const tsH = ts.height();
        if (tsH > 0 && ch > tsH) paneH = ch - tsH;
        // ts.width() 또는 ts.height()가 0일 때 실제 LWC 플롯 캔버스 크기를 직접 참조
        if (paneW <= 0 || paneH <= 0) {
          const lwcCv = el.querySelector('canvas:not(.ichart-ov)');
          if (lwcCv && lwcCv.clientWidth > 0 && lwcCv.clientHeight > 0) {
            if (paneW <= 0) paneW = lwcCv.clientWidth;
            if (paneH <= 0) paneH = lwcCv.clientHeight;
          }
        }
        if (paneW <= 0) {
          let rightW = 68;
          try {
            const pw = chart.priceScale('right')?.width?.();
            if (pw > 20 && pw < cw) rightW = pw;
          } catch (_) {}
          paneW = Math.max(0, cw - rightW);
        }
        if (paneH <= 0) paneH = Math.max(0, ch - 26);
        return { cw, ch, paneW: Math.round(paneW), paneH: Math.round(paneH), ts };
      };

      const drawUserOverlay = () => {
        const { paneW, paneH, ts } = getPaneSize();
        if (paneW <= 0 || paneH <= 0) return;
        const dpr = window.devicePixelRatio || 1;
        // 오버레이 캔버스를 우측 가격축·하단 시간축 제외한 순수 캔들 플롯 영역(paneW × paneH)에 정확히 일치시킴
        const tw = Math.round(paneW * dpr), th = Math.round(paneH * dpr);
        if (cv.width !== tw || cv.height !== th) {
          cv.width = tw; cv.height = th;
        }
        const sw = paneW + 'px', sh = paneH + 'px';
        if (cv.style.width !== sw) cv.style.width = sw;
        if (cv.style.height !== sh) cv.style.height = sh;

        const ctx = cv.getContext('2d');
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        ctx.clearRect(0, 0, paneW, paneH);
        if (!myLines.length) return;

        ctx.save();
        ctx.beginPath();
        ctx.rect(0, 0, paneW, paneH);
        ctx.clip();

        if (window.CR_CHART?.renderShapesToCanvas) {
          window.CR_CHART.renderShapesToCanvas(ctx, {
            lines: myLines,
            ticker: sym,
            dates: bDates,
            isWeekly: false,
            ts,
            candle,
            paneW,
            paneH,
            canLog,
            hoverId,
            showLabels: false, // 본문 차트는 선 설명 텍스트 없이 깔끔하게 유지 (호버/탭 시 툴팁 표시)
            isDark,
            themeColors: tc,
          });
        }
        ctx.restore();
      };

      const checkAndDraw = () => {
        const { paneW, paneH, ts } = getPaneSize();
        if (paneW <= 0 || paneH <= 0) return;
        const xA = ts.logicalToCoordinate(refIdxA);
        const xB = ts.logicalToCoordinate(refIdxB);
        const yLo = candle.priceToCoordinate(refLo);
        const yHi = candle.priceToCoordinate(refHi);
        const dpr = window.devicePixelRatio || 1;
        const f = (v) => (v === null || !isFinite(v)) ? 'n' : v.toFixed(2);
        const sig = `${f(xA)}|${f(xB)}|${f(yLo)}|${f(yHi)}|${paneW}|${paneH}|${dpr}|${hoverId || ''}|${myLines.length}`;
        if (forceRedraw || sig !== lastSig) {
          lastSig = sig;
          forceRedraw = false;
          drawUserOverlay();
        }
      };

      const stopWatch = () => {
        if (watchRaf) { cancelAnimationFrame(watchRaf); watchRaf = null; }
      };
      const watchLoop = () => {
        watchRaf = null;
        if (!el.isConnected) return;
        if (!isVisible || el.offsetParent === null || !myLines.length) return;
        checkAndDraw();
        watchRaf = requestAnimationFrame(watchLoop);
      };
      const ensureWatch = (force = false) => {
        if (force) forceRedraw = true;
        if (!myLines.length) {
          stopWatch();
          drawUserOverlay();
          return;
        }
        if (isVisible && el.offsetParent !== null && !watchRaf) {
          watchRaf = requestAnimationFrame(watchLoop);
        }
      };

      // 화면에 보이는 차트만 실시간 rAF 좌표 변화 감지(X줌/드래그 + Y축 가격 스케일 드래그·오토스케일 0ms 동기화)
      let io = null;
      if ('IntersectionObserver' in window) {
        io = new IntersectionObserver((entries) => {
          const vis = entries.some(en => en.isIntersecting);
          isVisible = vis;
          if (vis) ensureWatch(true);
          else stopWatch();
        }, { rootMargin: '140px 0px' });
        io.observe(el);
      }

      if (hasPreRangeShape(myLines)) {
        window.CR_CHART?.ensure4yBars?.(() => { forceRedraw = true; checkAndDraw(); });
      }

      const hitUserShape = (px, py, maxD = 12) => {
        if (!myLines.length || !window.CR_CHART?.hitTestShapes) return null;
        const { paneW, ts } = getPaneSize();
        return window.CR_CHART.hitTestShapes(px, py, {
          lines: myLines,
          ticker: sym,
          dates: bDates,
          isWeekly: false,
          ts,
          candle,
          paneW,
          canLog,
          maxD,
        });
      };

      const showTip = (l, px, py) => {
        if (!tipEl || !l) { if (tipEl) tipEl.classList.remove('show'); return; }
        const rLbl = E.lineTagShort ? E.lineTagShort(l) : E.roleLabel(l);
        const tLbl = TYPE_LABEL[l.type] || l.type;
        const desc = E.shapeDescription(l);
        const col = l.color || TV_BLUE;
        tipEl.innerHTML = `
          <div class="ichart-tip-hd"><i style="background:${esc(col)}"></i><b>${esc(rLbl)}</b><span class="muted small">${esc(tLbl)}</span></div>
          ${desc ? `<div class="ichart-tip-desc">${esc(desc)}</div>` : '<div class="ichart-tip-desc muted">작업대에서 설명을 입력하면 여기에 표시돼요.</div>'}
          ${l.whipsaw_rule ? `<div class="ichart-tip-rule">판정 조건: ${esc(l.whipsaw_rule)}</div>` : ''}`;
        tipEl.classList.add('show');
        const cw = el.clientWidth, ch = el.clientHeight;
        const tw = tipEl.offsetWidth || 220, th = tipEl.offsetHeight || 60;
        const left = Math.max(8, Math.min(cw - tw - 8, px + 12));
        const top = py > th + 16 ? py - th - 10 : Math.min(ch - th - 8, py + 12);
        tipEl.style.left = left + 'px';
        tipEl.style.top = Math.max(8, top) + 'px';
      };

      const onTipMove = (e) => {
        if (pointerDown) { tipEl.classList.remove('show'); return; }
        if (!myLines.length) return;
        const r = el.getBoundingClientRect();
        const px = e.clientX - r.left, py = e.clientY - r.top;
        const hit = hitUserShape(px, py, e.pointerType === 'touch' ? 18 : 12);
        const nextHover = hit ? hit.id : null;
        if (nextHover !== hoverId) { hoverId = nextHover; forceRedraw = true; checkAndDraw(); }
        showTip(hit, px, py);
      };
      const onTipLeave = () => {
        tipEl.classList.remove('show');
        if (hoverId !== null) { hoverId = null; forceRedraw = true; checkAndDraw(); }
      };
      const onTipClick = (e) => {
        if (!myLines.length) return;
        const r = el.getBoundingClientRect();
        const px = e.clientX - r.left, py = e.clientY - r.top;
        const hit = hitUserShape(px, py, 16);
        const nextHover = hit ? hit.id : null;
        if (nextHover !== hoverId) { hoverId = nextHover; forceRedraw = true; checkAndDraw(); }
        showTip(hit, px, py);
      };
      el.addEventListener('pointermove', onTipMove);
      el.addEventListener('pointerleave', onTipLeave);
      el.addEventListener('click', onTipClick);

      // X축 줌/스크롤 + Y축(우측 가격축) 드래그·더블클릭·핀치·휠 즉시 동기화
      chart.timeScale().subscribeVisibleLogicalRangeChange(() => { checkAndDraw(); ensureWatch(false); });
      const onDown = () => { pointerDown = true; ensureWatch(true); };
      const onWinMove = () => { if (pointerDown) checkAndDraw(); };
      const onUp = () => { if (pointerDown) { pointerDown = false; checkAndDraw(); ensureWatch(true); } };
      const onWheel = () => { checkAndDraw(); ensureWatch(true); };
      const onDbl = () => { checkAndDraw(); ensureWatch(true); };
      el.addEventListener('pointerdown', onDown, true);
      el.addEventListener('mousedown', onDown, true);
      el.addEventListener('touchstart', onDown, { passive: true, capture: true });
      el.addEventListener('wheel', onWheel, { passive: true, capture: true });
      el.addEventListener('dblclick', onDbl, true);
      window.addEventListener('pointermove', onWinMove, true);
      window.addEventListener('mousemove', onWinMove, true);
      window.addEventListener('touchmove', onWinMove, { passive: true, capture: true });
      window.addEventListener('pointerup', onUp, true);
      window.addEventListener('mouseup', onUp, true);
      window.addEventListener('pointercancel', onUp, true);
      window.addEventListener('touchend', onUp, { passive: true, capture: true });
      cleanupFns.push(() => {
        stopWatch();
        try { io?.disconnect(); } catch {}
        el.removeEventListener('pointermove', onTipMove);
        el.removeEventListener('pointerleave', onTipLeave);
        el.removeEventListener('click', onTipClick);
        el.removeEventListener('pointerdown', onDown, true);
        el.removeEventListener('mousedown', onDown, true);
        el.removeEventListener('touchstart', onDown, true);
        el.removeEventListener('wheel', onWheel, true);
        el.removeEventListener('dblclick', onDbl, true);
        window.removeEventListener('pointermove', onWinMove, true);
        window.removeEventListener('mousemove', onWinMove, true);
        window.removeEventListener('touchmove', onWinMove, true);
        window.removeEventListener('pointerup', onUp, true);
        window.removeEventListener('mouseup', onUp, true);
        window.removeEventListener('pointercancel', onUp, true);
        window.removeEventListener('touchend', onUp, true);
      });

      chart.timeScale().setVisibleLogicalRange({ from: Math.max(0, bars.length - visibleN), to: bars.length + 5 });
      ensureWatch(true);

      let lastW = w;
      const resizeIfNeeded = () => {
        const nw = el.clientWidth;
        if (nw > 40 && nw !== lastW) {
          lastW = nw;
          chart.applyOptions({ width: nw, height: h });
          ensureWatch(true);
        } else if (nw > 40) {
          ensureWatch(true);
        }
      };

      const ro = new ResizeObserver(resizeIfNeeded);
      ro.observe(el);
      el.dataset.ichMounted = '1';

      list.push({
        sym,
        el,
        chart,
        ro,
        resizeIfNeeded,
        updateLines(nextNormalizedAll) {
          if (isQMode) return;
          myLines = nextNormalizedAll.filter(l => l.ticker === sym);
          hoverId = null;
          tipEl.classList.remove('show');
          syncHlines();
          if (hasPreRangeShape(myLines)) {
            window.CR_CHART?.ensure4yBars?.(() => { forceRedraw = true; checkAndDraw(); });
          }
          ensureWatch(true);
        },
        cleanup: () => cleanupFns.forEach(fn => fn()),
      });
    });

    // ---- 두 시세 겹쳐 보기 (compare_chart · 2026-12-12) ----
    // 금리·VIX·달러처럼 단위가 다르면 좌우 두 축(dual), 주식끼리는 시작 = 100으로 맞춰(rebase) 겹쳐요.
    // invert에 든 시세는 축을 뒤집어 '위로 갈수록 낮아짐'으로 그려요(예: 금리 하락 = 위).
    const RATE_SYM = /^(US\d+[MY]Y?|VIX|DXY|HYG\/IEF|BAMLH0A0HYM2)$/;
    container.querySelectorAll('.cmp-mount[data-cmp]').forEach(el => {
      let spec = {};
      try { spec = JSON.parse(el.dataset.cmp || '{}'); } catch {}
      const days = Math.max(20, Math.min(300, Number(spec.days) || 120));
      const invert = new Set((spec.invert || []).map(x => E.resolveSymbol(x)));
      const series = (spec.symbols || []).slice(0, 2).map((x, idx) => {
        const sym = E.resolveSymbol(x);
        const label = (Array.isArray(spec.labels) && spec.labels[idx]) ? spec.labels[idx] : x;
        if (spec.qmode) {
          const snapSeries = window.CR_QUARTERLY_SNAP?.series || {};
          const snapS = snapSeries[x] || snapSeries[sym] || (x === 'US03M' ? snapSeries['US03MY'] : null);
          if (Array.isArray(snapS) && snapS.length) {
            let filtered = snapS.filter(r => (!spec.end || String(r[0]) <= spec.end) && (!spec.start || String(r[0]) >= spec.start));
            if (!spec.start) filtered = filtered.slice(-days);
            const pts = filtered.map(r => ({ time: r[0], value: r.length >= 5 ? r[4] : r[1] }));
            return { rawKey: x, sym, label, pts };
          }
        }
        const bars = (S.BARS[sym] || S.BARS[x] || []).filter(b => (!spec.end || b.time <= spec.end) && (!spec.start || b.time >= spec.start));
        const sliced = spec.start ? bars : bars.slice(-days);
        return { rawKey: x, sym, label, pts: sliced.map(b => ({ time: b.time, value: b.close })) };
      }).filter(x => x.pts.length > 5);
      const minNeeded = (spec.mode === 'single' || (spec.symbols || []).length === 1) ? 1 : 2;
      if (series.length < minNeeded) {
        el.innerHTML = '<div class="muted small" style="padding:12px">겹쳐 볼 시세가 없어요.</div>';
        return;
      }
      const cw = el.clientWidth;
      if (cw < 40) return;
      const mode = spec.mode || (series.length === 1 ? 'single' : (series.some(x => RATE_SYM.test(x.sym)) ? 'dual' : 'rebase'));
      const h = window.innerWidth <= 640 ? 240 : 300;
      const colors = [tc.accent, tc.warn];
      el.innerHTML = '';
      const chart = LWC.createChart(el, {
        width: cw, height: h,
        layout: { background: { type: 'solid', color: tc.bg }, textColor: tc.text, fontFamily: 'Pretendard, Malgun Gothic, sans-serif', fontSize: 12, attributionLogo: false },
        grid: { vertLines: { color: tc.grid }, horzLines: { color: tc.grid } },
        rightPriceScale: { visible: true, borderColor: tc.border, invertScale: mode === 'dual' && (invert.has(series[0].sym) || invert.has(series[0].rawKey)) },
        leftPriceScale: { visible: mode === 'dual' && series.length >= 2, borderColor: tc.border, invertScale: mode === 'dual' && series.length >= 2 && (invert.has(series[1].sym) || invert.has(series[1].rawKey)) },
        timeScale: { borderColor: tc.border, rightOffset: 3, timeVisible: false },
        crosshair: { mode: 0 },
        handleScroll: { mouseWheel: false, pressedMouseMove: true, horzTouchDrag: true, vertTouchDrag: false },
        handleScale: { mouseWheel: false, pinch: true, axisPressedMouseMove: true },
        localization: { locale: 'ko-KR' },
      });
      const lineSeriesList = [];
      series.forEach((x, i) => {
        const opt = { color: colors[i], lineWidth: 2, priceLineVisible: false, lastValueVisible: true, crosshairMarkerVisible: true };
        if (mode === 'dual') opt.priceScaleId = i === 0 ? 'right' : 'left';
        else opt.priceScaleId = 'right';
        let data = x.pts;
        if (mode === 'rebase') {
          const b0 = x.pts[0].value;
          const isInv = invert.has(x.sym) || invert.has(x.rawKey);
          data = x.pts.map(p => ({ time: p.time, value: isInv ? 200 - p.value / b0 * 100 : p.value / b0 * 100 }));
        }
        const ls = chart.addLineSeries(opt);
        ls.setData(data);
        lineSeriesList.push({ ls, meta: x, data });
      });
      // 단일 시세 오버레이(200일선, 52주 고점 등)
      if (lineSeriesList.length && Array.isArray(spec.overlays)) {
        spec.overlays.forEach((ov, oi) => {
          if (typeof ov?.value !== 'number') return;
          lineSeriesList[0].ls.createPriceLine({
            price: ov.value,
            color: oi === 0 ? tc.warn : '#8E8D86',
            lineWidth: 1,
            lineStyle: 2,
            axisLabelVisible: true,
            title: ov.label || '',
          });
        });
      }
      // 문턱선(threshold_lines)
      if (Array.isArray(spec.threshold_lines)) {
        spec.threshold_lines.forEach(tl => {
          if (typeof tl?.value !== 'number') return;
          const targetObj = lineSeriesList.find(o => o.meta.rawKey === tl.series || o.meta.sym === tl.series) || lineSeriesList[0];
          if (targetObj) {
            targetObj.ls.createPriceLine({
              price: tl.value,
              color: '#991B1B',
              lineWidth: 1,
              lineStyle: 2,
              axisLabelVisible: true,
              title: tl.label || String(tl.value),
            });
          }
        });
      }
      // 사건 마커(marks)
      if (lineSeriesList.length && Array.isArray(spec.marks) && spec.marks.length) {
        const pts0 = lineSeriesList[0].data;
        const markers = spec.marks.map(m => {
          const d = String(m.date || '').slice(0, 10);
          const hit = pts0.find(p => p.time >= d) || pts0[pts0.length - 1];
          return hit ? { time: hit.time, position: 'aboveBar', color: '#991B1B', shape: 'circle', text: m.label || d } : null;
        }).filter(Boolean).sort((a, b) => (a.time < b.time ? -1 : a.time > b.time ? 1 : 0));
        if (markers.length && typeof lineSeriesList[0].ls.setMarkers === 'function') {
          lineSeriesList[0].ls.setMarkers(markers);
        }
      }
      chart.timeScale().fitContent();
      let lastW = cw;
      const resizeIfNeeded = () => {
        const nw = el.clientWidth;
        if (nw > 40 && nw !== lastW) { lastW = nw; chart.applyOptions({ width: nw, height: h }); chart.timeScale().fitContent(); }
      };
      const ro = new ResizeObserver(resizeIfNeeded);
      ro.observe(el);
      list.push({ sym: series.map(x => x.sym).join('|'), el, chart, ro, resizeIfNeeded, updateLines() {}, cleanup() {} });
    });
    inlineChartsByContainer.set(container, list);
  }

  // ---------- 상단 1줄 신호등 (얇은 흰색 바 + 6px 점) ----------
  function signalBar(signals, reminder) {
    return `
      <div class="sig-row">
        <div class="signals">
          ${signals.map(s => {
            const cls = s.light === 'green' ? 'sdot-up' : s.light === 'yellow' ? 'sdot-warn' : 'sdot-down';
            return `<span class="sig" title="${esc(s.note)}"><i class="sdot ${cls}"></i><b>${esc(s.label)}</b><small>${LIGHT_LABEL[s.light]}</small></span>`;
          }).join('<span class="sig-sep">→</span>')}
        </div>
        <div class="reminder">${esc(reminder)}</div>
      </div>`;
  }

  function macroCards(cards) {
    return `<div class="mcards">${cards.map(c => `
      <div class="mcard"><small>${esc(c.label)}</small><b class="tnum">${esc(c.value)}</b><span class="tnum ${c.tone === 'up' ? 'up' : c.tone === 'down' ? 'down' : 'muted'}">${esc(c.sub)}</span></div>`).join('')}</div>`;
  }

  // ---------- 16대 매크로 아틀라스 & 인라인 macro_strip ----------
  function fmtAtlasVal(it) {
    const num = Number(it.value).toLocaleString('en-US', { minimumFractionDigits: it.dec, maximumFractionDigits: it.dec });
    if (it.unit === '$') return '$' + num;
    if (it.unit === 'T') return '$' + num + 'T';
    if (it.unit === 'K') return num + 'K';
    if (it.unit === 'pt') return num;
    return num + it.unit;
  }
  function fmtAtlasChg(it, useWeekly = false) {
    const val = (useWeekly && it.chg_1w !== undefined && it.chg_1w !== null) ? it.chg_1w : it.chg_1m;
    const unit = (useWeekly && it.chg_1w_unit) ? it.chg_1w_unit : it.chg_1m_unit;
    const sign = val > 0 ? '+' : '';
    const d = (unit === 'bp' || unit === 'K') ? 0 : (unit === '%' ? 1 : 2);
    return `${useWeekly ? '1W ' : ''}${sign}${Number(val).toFixed(d)}${unit}`;
  }
  function atlasSparkline(it) {
    const h = it.history || [];
    if (h.length < 2) return '';
    const W = 140, H = 34, pad = 3;
    const vals = h.map(x => x.v);
    const lo = Math.min(...vals), hi = Math.max(...vals), span = hi - lo || 1;
    const pts = h.map((x, i) => {
      const px = (pad + (i / (h.length - 1)) * (W - pad * 2)).toFixed(1);
      const py = (H - pad - ((x.v - lo) / span) * (H - pad * 2)).toFixed(1);
      return `${px},${py}`;
    });
    const last = pts[pts.length - 1].split(',');
    return `
      <div class="ma-spark-wrap" data-spark-id="${esc(it.id)}">
        <svg viewBox="0 0 ${W} ${H}" class="ma-spark" preserveAspectRatio="none">
          <polyline fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" points="${pts.join(' ')}"/>
          <circle cx="${last[0]}" cy="${last[1]}" r="2.4" fill="currentColor"/>
        </svg>
        <div class="ma-tip tnum"></div>
      </div>`;
  }

  function atlasCardHtml(it, compact = false, mode = 'daily') {
    const dict = window.CR_MACRO_DICT?.DICT?.[it.id] || {};
    const useW = mode === 'weekly' && it.chg_1w !== undefined && it.chg_1w !== null;
    const toneVal = useW ? (it.tone_1w || it.tone) : it.tone;
    const dotCls = toneVal === 'up' ? 'sdot-up' : toneVal === 'down' ? 'sdot-down' : 'sdot-hollow';
    const chgCls = toneVal === 'up' ? 'up' : toneVal === 'down' ? 'down' : 'muted';
    return `
      <div class="ma-card ${compact ? 'is-compact' : ''}" data-ma-card="${esc(it.id)}" role="button" tabindex="0" aria-expanded="false">
        <div class="ma-card-top">
          <span class="ma-name">${esc(it.name)}</span>
          <i class="sdot ${dotCls}" title="${useW ? '1주 변화 방향' : '1개월 방향'}"></i>
        </div>
        ${atlasSparkline(it)}
        <div class="ma-nums tnum">
          <b>${esc(fmtAtlasVal(it))}</b>
          <span class="${chgCls}">${esc(fmtAtlasChg(it, useW))}</span>
        </div>
        <div class="ma-card-foot">
          <span class="ma-kw">${esc(dict.keyword || it.sub_label || '')}</span>
          <span class="ma-more">해설 ▾</span>
        </div>
      </div>`;
  }

  function atlasDetailHtml(it, mode = 'daily') {
    const dict = window.CR_MACRO_DICT?.DICT?.[it.id] || {};
    const S = window.CR_SAMPLE;
    const resolvedSym = E.resolveSymbol(it.chart_sym);
    const hasChart = mode !== 'quarterly' && resolvedSym && S.UNIVERSE[resolvedSym];
    const chgCls = it.tone === 'up' ? 'up' : it.tone === 'down' ? 'down' : 'muted';
    const chgWCls = (it.tone_1w || it.tone) === 'up' ? 'up' : (it.tone_1w || it.tone) === 'down' ? 'down' : 'muted';
    const loTxt = fmtAtlasVal({ ...it, value: it.low_3m ?? it.value });
    const hiTxt = fmtAtlasVal({ ...it, value: it.high_3m ?? it.value });
    return `
      <div class="ma-panel">
        <div class="ma-panel-head">
          <div>
            <b>${esc(it.name)}</b>
            <span class="muted small tnum"> · 기준일 ${esc(it.asof || '')}</span>
          </div>
          <button type="button" class="btn xs" data-ma-close>닫기 ×</button>
        </div>
        <div class="ma-sec">
          <div class="ma-sec-label">1. 원리와 맥락</div>
          <p>${esc(dict.principle || '')}</p>
        </div>
        <div class="ma-sec">
          <div class="ma-sec-label">2. 현재 추세 & 짝꿍 보조 지표 진단</div>
          <div class="ma-diag tnum">
            <span class="chip">최신 <b>${esc(fmtAtlasVal(it))}</b></span>
            ${it.chg_1w !== undefined && it.chg_1w !== null ? `<span class="chip">1주 <b class="${chgWCls}">${esc(fmtAtlasChg(it, true).replace(/^1W\s+/, ''))}</b></span>` : ''}
            <span class="chip">1개월 <b class="${chgCls}">${esc(fmtAtlasChg(it, false))}</b></span>
            <span class="chip">3개월 범위 ${esc(loTxt)} ~ ${esc(hiTxt)} (위치 <b>${it.pos_3m_pct}%</b>)</span>
            ${it.sub_value ? `<span class="chip">${esc(it.sub_label || '보조')}: <b>${esc(it.sub_value)}</b></span>` : ''}
          </div>
          ${dict.pair_guide ? `<p class="muted small" style="margin-top:6px">${esc(dict.pair_guide)}</p>` : ''}
        </div>
        <div class="ma-sec">
          <div class="ma-sec-label">3. 증시에 미치는 다각도 영향 (갈림길)</div>
          <div class="ma-paths">
            <div class="ma-path">
              <div class="ma-path-title"><span class="up">▲</span> 상승할 때</div>
              <p>${esc(dict.up_impact || '')}</p>
            </div>
            <div class="ma-path">
              <div class="ma-path-title"><span class="down">▼</span> 하락할 때</div>
              <p>${esc(dict.down_impact || '')}</p>
            </div>
          </div>
        </div>
        <div class="ma-sec">
          <div class="ma-sec-label">4. 유리한 섹터 vs 압박받는 섹터</div>
          <div class="ma-sectors">
            <div><small class="muted">유리한 섹터</small><div class="checks">${(dict.favored || []).map(s => `<span class="chip">${esc(s)}</span>`).join('')}</div></div>
            <div><small class="muted">압박받는 섹터</small><div class="checks">${(dict.pressured || []).map(s => `<span class="chip">${esc(s)}</span>`).join('')}</div></div>
          </div>
        </div>
        ${hasChart ? `<div class="ma-panel-foot"><button type="button" class="btn sm primary" data-chart="${esc(resolvedSym)}">차트 작업대에서 작도하기 → (${esc(resolvedSym)})</button></div>` : ''}
      </div>`;
  }

  function weeklyTopMoversHtml(atlas) {
    const items = (atlas?.items || []).filter(it => it.chg_1w !== undefined && it.chg_1w !== null);
    if (!items.length) return '';
    // 단위별 체감 변동폭 정규화 점수 (%, %p, bp, T, K 간 공정 비교)
    const impactScore = (it) => {
      const v = Math.abs(Number(it.chg_1w) || 0);
      const u = it.chg_1w_unit || it.chg_1m_unit || '%';
      if (u === '%p') return v * 25;
      if (u === 'bp') return v * 0.25;
      if (u === 'T') return v * 40;
      if (u === 'K') return (v / Math.max(Math.abs(Number(it.value) || 200), 1)) * 100;
      return v;
    };
    const top3 = [...items].sort((a, b) => impactScore(b) - impactScore(a)).slice(0, 3);
    if (!top3.length) return '';
    return `
      <div class="ma-top3" aria-label="이번 주 가장 크게 움직인 매크로 TOP 3">
        <span class="ma-top3-label">이번 주 가장 크게 움직인 매크로 TOP 3</span>
        <div class="ma-top3-items">
          ${top3.map((it, idx) => {
            const tone = it.tone_1w || it.tone;
            const dotCls = tone === 'up' ? 'sdot-up' : tone === 'down' ? 'sdot-down' : 'sdot-hollow';
            const chgCls = tone === 'up' ? 'up' : tone === 'down' ? 'down' : 'muted';
            return `
              <button type="button" class="ma-top3-item" data-ma-jump="${esc(it.id)}">
                <span class="ma-top3-rk tnum">${idx + 1}</span>
                <i class="sdot ${dotCls}"></i>
                <b class="ma-top3-name">${esc(it.name)}</b>
                <span class="ma-top3-val tnum">${esc(fmtAtlasVal(it))}</span>
                <span class="ma-top3-chg tnum ${chgCls}">${esc(fmtAtlasChg(it, true).replace(/^1W\s+/, ''))}</span>
              </button>`;
          }).join('')}
        </div>
      </div>`;
  }

  function macroAtlasBoard(atlas, opts = {}) {
    if (!atlas || !atlas.items?.length) return '';
    const mode = opts.mode || atlas.mode || 'daily';
    const isWeekly = mode === 'weekly';
    const axes = window.CR_MACRO_DICT?.AXES || [];
    const byAxis = {};
    atlas.items.forEach(it => (byAxis[it.axis] = byAxis[it.axis] || []).push(it));
    const filterBtns = `<button type="button" class="ma-fbtn active" data-ma-filter="all">전체 보기</button>` +
      axes.map(a => `<button type="button" class="ma-fbtn" data-ma-filter="${a.key}">${esc(a.label)}</button>`).join('');
    const groupsHtml = axes.map(a => {
      const list = byAxis[a.key] || [];
      if (!list.length) return '';
      return `
        <div class="ma-group" data-ma-group="${a.key}">
          <div class="ma-group-title">${esc(a.title)}</div>
          <div class="ma-grid">${list.map(it => atlasCardHtml(it, false, mode)).join('')}</div>
          <div class="ma-detail-slot" data-ma-slot="${a.key}"></div>
        </div>`;
    }).join('');
    const top3Html = isWeekly ? weeklyTopMoversHtml(atlas) : '';
    return `
      <section class="ma-board" data-ma-board>
        <div class="ma-board-head">
          <div>
            <div class="ch-kicker">MACRO ATLAS${isWeekly ? ' WEEKLY' : ''} · ${esc(atlas.asof || '')}</div>
            <h2>${isWeekly ? '큰 그림: 16대 매크로 주간 추세 보드 <small>(1주 변화 강조 · 최근 3개월)</small>' : '큰 그림: 16대 매크로 추세 보드 <small>(최근 3개월)</small>'}</h2>
          </div>
          <div class="ma-board-ctrl">
            <div class="ma-filters" role="tablist">${filterBtns}</div>
            <button type="button" class="btn xs" data-ma-fold aria-expanded="true">접기</button>
          </div>
        </div>
        ${top3Html}
        <div class="ma-board-body" data-ma-body>${groupsHtml}</div>
      </section>`;
  }

  function macroStripHtml(ids, caption, atlas, mode = 'daily') {
    if (!atlas || !atlas.items?.length) return '';
    const byId = Object.fromEntries(atlas.items.map(it => [it.id, it]));
    const list = (ids || []).map(id => byId[id]).filter(Boolean);
    if (!list.length) return '';
    const cols = Math.min(4, Math.max(2, list.length));
    return `
      <figure class="fig mstrip-fig" data-mstrip>
        <div class="mstrip-grid mstrip-${cols}">${list.map(it => atlasCardHtml(it, true, mode)).join('')}</div>
        <div class="ma-detail-slot"></div>
        ${caption ? `<figcaption class="claim-cap">${esc(caption)}</figcaption>` : ''}
      </figure>`;
  }

  function bindMacroAtlas(root, atlas, mode = 'daily') {
    if (!atlas || !atlas.items?.length || !root) return;
    const byId = Object.fromEntries(atlas.items.map(it => [it.id, it]));

    // 1) 상단 보드 축 필터 & 접기/펼치기 (일간·주간 탭 독립 스코프)
    const board = root.querySelector('[data-ma-board]');
    if (board) {
      board.querySelectorAll('[data-ma-filter]').forEach(btn => btn.addEventListener('click', () => {
        const f = btn.dataset.maFilter;
        board.querySelectorAll('[data-ma-filter]').forEach(b => b.classList.toggle('active', b === btn));
        board.querySelectorAll('[data-ma-group]').forEach(g => {
          g.style.display = (f === 'all' || g.dataset.maGroup === f) ? '' : 'none';
        });
      }));
      const foldBtn = board.querySelector('[data-ma-fold]');
      const bodyEl = board.querySelector('[data-ma-body]');
      if (foldBtn && bodyEl) {
        foldBtn.addEventListener('click', () => {
          const closed = bodyEl.classList.toggle('is-collapsed');
          foldBtn.textContent = closed ? '펼치기' : '접기';
          foldBtn.setAttribute('aria-expanded', String(!closed));
        });
      }
      // 주간 TOP 3 클릭 시 보드 펼침 + 해당 지표 상세 해설 바로 열기
      board.querySelectorAll('[data-ma-jump]').forEach(btn => btn.addEventListener('click', () => {
        const id = btn.dataset.maJump;
        if (bodyEl && bodyEl.classList.contains('is-collapsed')) {
          bodyEl.classList.remove('is-collapsed');
          if (foldBtn) { foldBtn.textContent = '접기'; foldBtn.setAttribute('aria-expanded', 'true'); }
        }
        const allBtn = board.querySelector('[data-ma-filter="all"]');
        if (allBtn) allBtn.click();
        const card = board.querySelector(`[data-ma-card="${CSS.escape(id)}"]`);
        if (card) {
          if (!card.classList.contains('is-active')) card.click();
          card.scrollIntoView({ behavior: 'smooth', block: 'center' });
        }
      }));
    }

    // 2) 카드 클릭(상단 보드 + 본문 macro_strip 공용) → 해당 구역 아래 5단 상세 해설 패널 열기/닫기
    root.querySelectorAll('[data-ma-card]').forEach(card => {
      const toggle = () => {
        const id = card.dataset.maCard;
        const it = byId[id]; if (!it) return;
        const scope = card.closest('.ma-group') || card.closest('[data-mstrip]');
        if (!scope) return;
        const slot = scope.querySelector('.ma-detail-slot');
        const wasActive = card.classList.contains('is-active');
        const clearRoot = card.closest('[data-ma-board]') || scope;
        clearRoot.querySelectorAll('[data-ma-card].is-active').forEach(c => { c.classList.remove('is-active'); c.setAttribute('aria-expanded', 'false'); });
        clearRoot.querySelectorAll('.ma-detail-slot').forEach(s => s.innerHTML = '');
        if (!wasActive) {
          card.classList.add('is-active');
          card.setAttribute('aria-expanded', 'true');
          slot.innerHTML = atlasDetailHtml(it, mode);
          slot.querySelector('[data-ma-close]')?.addEventListener('click', () => {
            card.classList.remove('is-active'); card.setAttribute('aria-expanded', 'false'); slot.innerHTML = '';
          });
        }
      };
      card.addEventListener('click', toggle);
      card.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toggle(); } });
    });

    // 3) SVG 스파크라인 호버/터치 툴팁
    root.querySelectorAll('.ma-spark-wrap[data-spark-id]').forEach(wrap => {
      const it = byId[wrap.dataset.sparkId];
      const tip = wrap.querySelector('.ma-tip');
      if (!it || !it.history?.length || !tip) return;
      const show = (e) => {
        const r = wrap.getBoundingClientRect();
        const ratio = Math.max(0, Math.min(1, (e.clientX - r.left) / (r.width || 1)));
        const idx = Math.round(ratio * (it.history.length - 1));
        const pt = it.history[idx];
        tip.textContent = `${pt.t.slice(5)} · ${fmtAtlasVal({ ...it, value: pt.v })}`;
        tip.classList.add('show');
      };
      wrap.addEventListener('pointermove', show);
      wrap.addEventListener('pointerdown', show);
      wrap.addEventListener('pointerleave', () => tip.classList.remove('show'));
    });
  }

  window.CR_UI = {
    esc, TYPE_LABEL, roleTag, toneChip, meaningChip, lineVerdictChips, moneyFlow, posBar,
    miniChartsPlaceholder, mountMiniCharts, destroyMiniCharts, hasMountedMiniCharts,
    mountInlineCharts, destroyInlineCharts, hasMountedInlineCharts, refreshInlineOverlays,
    macroAtlasBoard, macroStripHtml, bindMacroAtlas,
    peerTable, signalBar, macroCards, EV_NAMES,
  };
})();
