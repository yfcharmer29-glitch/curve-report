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

  // 차트 작도 기본색: 트레이딩뷰 시그니처 블루 (#2962FF) + 7종 세분화 역할
  const TV_BLUE = E.TV_BLUE || '#2962FF';
  const ROLE_COLOR = Object.fromEntries((E.ROLE_DEFS || []).map(r => [r.id, r.color]));
  const TYPE_LABEL = { hline: '수평선', trend: '추세선', ray: '연장 사선', channel: '평행 채널', channel2: '이중 채널', zone: '박스(FVG)', triangle: '삼각형', fib: '피보나치' };
  const LIGHT_LABEL = { green: '양호', yellow: '주의', red: '경고' };

  const hexA = (hex, a) => {
    const h = String(hex || TV_BLUE).replace('#', '');
    if (h.length !== 6) return `rgba(41,98,255,${a})`;
    const n = parseInt(h, 16);
    return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
  };

  function roleTag(role) {
    return `<span class="tag">${esc(E.roleShort(role))}</span>`;
  }
  function toneChip(text, tone) {
    const dot = tone === 'up' ? '<i class="sdot sdot-up"></i>' : tone === 'down' ? '<i class="sdot sdot-down"></i>' : tone === 'warn' ? '<i class="sdot sdot-warn"></i>' : '';
    return `<span class="chip">${dot}${esc(text)}</span>`;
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
  function posBar(ticker) {
    const st = E.stockStats(ticker); if (!st) return '';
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

  // ---------- ③ 매출 · 영업이익률 · FCF 미니 차트 (Chart.js) ----------
  let chartInstances = [];
  function destroyMiniCharts() {
    chartInstances.forEach(c => c.destroy());
    chartInstances = [];
  }

  function miniChartsPlaceholder(ticker) {
    const fd = window.CR_SAMPLE.FACTS_STATIC.fundamentals[ticker]; if (!fd) return '';
    if (fd.quarterly_missing) {
      const g = fd.e0 && fd.e1 ? ((fd.e1 - fd.e0) / Math.abs(fd.e0) * 100) : null;
      return `
      <div class="minicharts">
        <div class="minichart">
          <div class="minichart-head"><span>EPS 추정치</span><b class="tnum">${fd.e1 != null ? '$' + fd.e1 : '-'}</b></div>
          <div class="minichart-box"><canvas data-mc-ticker="${ticker}" data-mc-kind="eps_series"></canvas></div>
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
    const last = (arr) => arr[arr.length - 1];
    return `
    <div class="minicharts">
      <div class="minichart">
        <div class="minichart-head"><span>매출</span><b class="tnum">$${last(fd.revenue)}B</b></div>
        <div class="minichart-box"><canvas data-mc-ticker="${ticker}" data-mc-kind="revenue"></canvas></div>
      </div>
      <div class="minichart">
        <div class="minichart-head"><span>영업이익률</span><b class="tnum">${last(fd.op_margin)}%</b></div>
        <div class="minichart-box"><canvas data-mc-ticker="${ticker}" data-mc-kind="op_margin"></canvas></div>
      </div>
      <div class="minichart">
        <div class="minichart-head"><span>FCF (잉여현금)</span><b class="tnum">$${last(fd.fcf)}B</b></div>
        <div class="minichart-box"><canvas data-mc-ticker="${ticker}" data-mc-kind="fcf"></canvas></div>
      </div>
    </div>`;
  }

  function mountMiniCharts(container) {
    destroyMiniCharts();
    if (!window.Chart) return;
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
      const fd = window.CR_SAMPLE.FACTS_STATIC.fundamentals[ticker];
      if (!fd) return;
      const vals = fd[kind];
      if (!vals) return;
      const isLine = kind === 'op_margin';
      const unit = kind === 'op_margin' ? '%' : kind === 'eps_series' ? '' : 'B';
      const prefix = kind === 'op_margin' ? '' : '$';
      const accent = kind === 'fcf' || kind === 'eps_series' ? cAccent : cMain;

      const cfg = isLine ? {
        type: 'line',
        data: {
          labels: fd.periods,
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
          labels: fd.periods,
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
      chartInstances.push(new window.Chart(cv.getContext('2d'), cfg));
    });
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

  // ---------- 본문 임베디드 Lightweight Charts (chart_single / chart_grid) ----------
  let inlineCharts = [];
  function destroyInlineCharts() {
    inlineCharts.forEach(item => {
      try { item.cleanup?.(); } catch {}
      try { item.ro?.disconnect(); } catch {}
      try { item.chart?.remove(); } catch {}
    });
    inlineCharts = [];
  }

  function mountInlineCharts(container, userLines) {
    destroyInlineCharts();
    const LWC = window.LightweightCharts;
    const S = window.CR_SAMPLE;
    if (!LWC || !container) return;

    const isDark = document.documentElement.dataset.theme === 'dark';
    const tc = isDark
      ? { bg: '#17181B', text: '#9A9993', grid: '#1E2025', border: '#26272B', up: '#3A9D68', down: '#D15A5A', ma20: '#6C92BF', ma200: '#6E6D68', warn: '#C28F47', accent: '#6C92BF', lblBg: 'rgba(23,24,27,0.9)' }
      : { bg: '#FFFFFF', text: '#6B6B66', grid: '#F3F2EE', border: '#E6E5E0', up: '#1D6F42', down: '#B43B3B', ma20: '#1E3A5F', ma200: '#9B9A94', warn: '#9A6B2F', accent: '#1E3A5F', lblBg: 'rgba(255,255,255,0.9)' };
    const toneColor = (t) => t === 'up' ? tc.up : t === 'down' ? tc.down : t === 'warn' ? tc.warn : tc.accent;

    container.querySelectorAll('.ichart-mount[data-sym]').forEach(el => {
      const sym = E.resolveSymbol(el.dataset.sym);
      const isGrid = el.dataset.grid === '1';
      const barsAll = S.BARS[sym];
      if (!barsAll || !barsAll.length) { el.innerHTML = '<div class="muted small" style="padding:12px">시세 데이터가 없어요.</div>'; return; }

      const isNarrow = window.innerWidth <= 640;
      const visibleN = isNarrow ? 85 : 130;
      const bars = barsAll;
      const bDates = bars.map(b => b.time);
      const dec = S.UNIVERSE[sym]?.dec ?? 2;
      const h = isNarrow ? 310 : 380;
      const w = Math.max(el.clientWidth || 300, 120);

      const canLog = bars.every(b => b.low > 0);
      el.innerHTML = '';
      const chart = LWC.createChart(el, {
        width: w, height: h,
        layout: { background: { type: 'solid', color: tc.bg }, textColor: tc.text, fontFamily: 'Pretendard, Malgun Gothic, sans-serif', fontSize: 12 },
        grid: { vertLines: { color: tc.grid }, horzLines: { color: tc.grid } },
        rightPriceScale: { mode: canLog ? 1 : 0, borderColor: tc.border, scaleMargins: { top: 0.06, bottom: 0.08 } },
        timeScale: { borderColor: tc.border, rightOffset: 6, timeVisible: false },
        crosshair: { mode: 0 },
        handleScroll: { mouseWheel: false, pressedMouseMove: true, horzTouchDrag: true, vertTouchDrag: false },
        handleScale: { mouseWheel: false, pinch: true, axisPressedMouseMove: true },
        localization: { locale: 'ko-KR' },
      });

      const candle = chart.addCandlestickSeries({
        upColor: tc.up, downColor: tc.down, borderVisible: false, wickUpColor: tc.up, wickDownColor: tc.down,
        priceFormat: { type: 'price', precision: dec, minMove: Math.pow(10, -dec) },
      });
      candle.setData(bars.map(b => ({ time: b.time, open: b.open, high: b.high, low: b.low, close: b.close })));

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

      // 사용자가 [차트 작업대]에 그려둔 선/추세선/채널/박스/삼각형/피보나치 자동 겹침 (기본색 TradingView 블루 #2962FF, 선 위 고정 텍스트 미표시 → 호버/탭 툴팁)
      const myLines = (userLines || []).filter(l => l.ticker === sym);
      myLines.forEach(l => {
        if (l.type === 'hline') {
          candle.createPriceLine({ price: l.price, color: l.color || TV_BLUE, lineWidth: 2, lineStyle: 0, axisLabelVisible: true, title: '' });
        }
      });

      // 사선/연장선/채널/박스/삼각형/피보나치는 투명 오버레이 캔버스에 X·Y 배율 실시간 동기화 렌더링
      const nonH = myLines.filter(l => l.type !== 'hline');
      let cv = null, tipEl = null;
      let syncRaf = null, syncUntil = 0, pointerDown = false;
      const cleanupFns = [];

      const ptSegDist = (px, py, x1, y1, x2, y2) => {
        const dx = x2 - x1, dy = y2 - y1, l2 = dx * dx + dy * dy;
        if (!l2) return Math.hypot(px - x1, py - y1);
        const t = Math.max(0, Math.min(1, ((px - x1) * dx + (py - y1) * dy) / l2));
        return Math.hypot(px - (x1 + t * dx), py - (y1 + t * dy));
      };
      const ptInTri = (px, py, ax, ay, bx, by, cx, cy) => {
        const s = (x1, y1, x2, y2, x3, y3) => (x1 - x3) * (y2 - y3) - (x2 - x3) * (y1 - y3);
        const d1 = s(px, py, ax, ay, bx, by), d2 = s(px, py, bx, by, cx, cy), d3 = s(px, py, cx, cy, ax, ay);
        return !((d1 < 0 || d2 < 0 || d3 < 0) && (d1 > 0 || d2 > 0 || d3 > 0));
      };

      const drawUserOverlay = () => {
        if (!cv || !nonH.length) return;
        const dpr = window.devicePixelRatio || 1;
        const cw = el.clientWidth, ch = el.clientHeight;
        if (!cw || !ch) return;
        const tw = Math.round(cw * dpr), th = Math.round(ch * dpr);
        if (cv.width !== tw || cv.height !== th) {
          cv.width = tw; cv.height = th;
          cv.style.width = cw + 'px'; cv.style.height = ch + 'px';
        }
        const ctx = cv.getContext('2d');
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        ctx.clearRect(0, 0, cw, ch);
        const ts = chart.timeScale();
        const paneW = ts.width(), paneH = ch - ts.height();
        if (paneW <= 0 || paneH <= 0) return;
        ctx.save(); ctx.beginPath(); ctx.rect(0, 0, paneW, paneH); ctx.clip();

        const Xd = (d) => ts.logicalToCoordinate(E.idxForDate(d, bDates));
        const Y = (p) => candle.priceToCoordinate(p);
        const FIB_LEVELS = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1];

        for (const l of nonH) {
          const col = l.color || TV_BLUE;
          ctx.strokeStyle = col; ctx.lineWidth = 2; ctx.setLineDash([]);
          if (l.type === 'trend' || l.type === 'ray') {
            const x1 = Xd(l.p1.time), y1 = Y(l.p1.price), x2 = Xd(l.p2.time), y2 = Y(l.p2.price);
            if ([x1, y1, x2, y2].some(v => v === null)) continue;
            let xe = x2, ye = y2;
            if ((l.type === 'ray' || l.extend) && x2 !== x1) { xe = paneW; ye = y1 + (y2 - y1) * (xe - x1) / (x2 - x1); }
            ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(xe, ye); ctx.stroke();
          } else if (l.type === 'channel' || l.type === 'channel2') {
            const x1 = Xd(l.p1.time), y1 = Y(l.p1.price), x2 = Xd(l.p2.time), y2 = Y(l.p2.price);
            if ([x1, y1, x2, y2].some(v => v === null)) continue;
            const useLog = canLog && l.p1.price > 0 && l.p2.price > 0;
            const ratio = (l.ratio && l.ratio > 0)
              ? l.ratio
              : (useLog ? Math.max(0.05, (l.p1.price + (l.offset || 0)) / l.p1.price) : null);
            const p1b = useLog ? l.p1.price * ratio : l.p1.price + (l.offset || 0);
            const p2b = useLog ? l.p2.price * ratio : l.p2.price + (l.offset || 0);
            const y1b = Y(p1b), y2b = Y(p2b);
            if (y1b === null || y2b === null) continue;
            let xe = x2, ye = y2, yeb = y2b;
            if (l.extend && x2 !== x1) { xe = paneW; ye = y1 + (y2 - y1) * (xe - x1) / (x2 - x1); yeb = y1b + (y2b - y1b) * (xe - x1) / (x2 - x1); }
            ctx.fillStyle = hexA(col, 0.12);
            ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(xe, ye); ctx.lineTo(xe, yeb); ctx.lineTo(x1, y1b); ctx.closePath(); ctx.fill();
            ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(xe, ye); ctx.moveTo(x1, y1b); ctx.lineTo(xe, yeb); ctx.stroke();
            if (l.type === 'channel2') {
              const p1c = useLog ? l.p1.price * ratio * ratio : l.p1.price + (l.offset || 0) * 2;
              const p2c = useLog ? l.p2.price * ratio * ratio : l.p2.price + (l.offset || 0) * 2;
              const y1c = Y(p1c), y2c = Y(p2c);
              if (y1c !== null && y2c !== null) {
                let yec = y2c;
                if (l.extend && x2 !== x1) yec = y1c + (y2c - y1c) * (xe - x1) / (x2 - x1);
                ctx.fillStyle = hexA(col, 0.07);
                ctx.beginPath(); ctx.moveTo(x1, y1b); ctx.lineTo(xe, yeb); ctx.lineTo(xe, yec); ctx.lineTo(x1, y1c); ctx.closePath(); ctx.fill();
                ctx.beginPath(); ctx.moveTo(x1, y1c); ctx.lineTo(xe, yec); ctx.stroke();
              }
            }
          } else if (l.type === 'zone') {
            const x1 = Xd(l.t1), x2r = Xd(l.t2), yT = Y(Math.max(l.top, l.bottom)), yB = Y(Math.min(l.top, l.bottom));
            if ([x1, x2r, yT, yB].some(v => v === null)) continue;
            const x2 = l.extend ? paneW : x2r;
            ctx.fillStyle = hexA(col, 0.12);
            ctx.fillRect(x1, yT, x2 - x1, yB - yT);
            ctx.setLineDash([5, 4]); ctx.strokeRect(x1, yT, x2 - x1, yB - yT); ctx.setLineDash([]);
          } else if (l.type === 'triangle' && Array.isArray(l.points) && l.points.length >= 3) {
            const pts = l.points.slice(0, 3).map(p => ({ x: Xd(p.time), y: Y(p.price) }));
            if (pts.some(p => p.x === null || p.y === null)) continue;
            ctx.fillStyle = hexA(col, 0.12);
            ctx.beginPath();
            ctx.moveTo(pts[0].x, pts[0].y); ctx.lineTo(pts[1].x, pts[1].y); ctx.lineTo(pts[2].x, pts[2].y);
            ctx.closePath(); ctx.fill(); ctx.stroke();
            pts.forEach(p => {
              ctx.beginPath(); ctx.arc(p.x, p.y, 3, 0, Math.PI * 2);
              ctx.fillStyle = col; ctx.fill();
            });
          } else if (l.type === 'fib') {
            const x1 = Xd(l.p1.time), x2 = Xd(l.p2.time);
            if (x1 === null || x2 === null) continue;
            const lx = Math.min(x1, x2), rx = l.extend ? paneW : Math.max(x1, x2);
            const lo = Math.min(l.p1.price, l.p2.price), hi = Math.max(l.p1.price, l.p2.price);
            const useLog = canLog && lo > 0 && hi > 0;
            FIB_LEVELS.forEach(r => {
              const p = useLog ? Math.exp(Math.log(lo) + (Math.log(hi) - Math.log(lo)) * r) : lo + (hi - lo) * r;
              const y = Y(p);
              if (y === null) return;
              ctx.setLineDash(r === 0 || r === 1 ? [] : [4, 3]);
              ctx.beginPath(); ctx.moveTo(lx, y); ctx.lineTo(rx, y); ctx.stroke();
            });
            ctx.setLineDash([]);
          }
        }
        ctx.restore();
      };

      // 본문 차트 도형 호버/탭 시 역할 라벨 + 사용자 설명 툴팁 표시
      const hitUserShape = (px, py, maxD = 12) => {
        if (!myLines.length) return null;
        const ts = chart.timeScale(), paneW = ts.width();
        const Xd = (d) => ts.logicalToCoordinate(E.idxForDate(d, bDates));
        const Y = (p) => candle.priceToCoordinate(p);
        let best = null, bestD = maxD;
        for (const l of myLines) {
          let d = 999;
          if (l.type === 'hline') {
            const y = Y(l.price); if (y !== null) d = Math.abs(py - y);
          } else if (l.type === 'trend' || l.type === 'ray') {
            const x1 = Xd(l.p1.time), y1 = Y(l.p1.price), x2 = Xd(l.p2.time), y2 = Y(l.p2.price);
            if (![x1, y1, x2, y2].some(v => v === null)) {
              let xe = x2, ye = y2;
              if ((l.type === 'ray' || l.extend) && x2 !== x1) { xe = paneW; ye = y1 + (y2 - y1) * (xe - x1) / (x2 - x1); }
              d = ptSegDist(px, py, x1, y1, xe, ye);
            }
          } else if (l.type === 'zone') {
            const x1 = Xd(l.t1), x2r = Xd(l.t2), yT = Y(Math.max(l.top, l.bottom)), yB = Y(Math.min(l.top, l.bottom));
            if (![x1, x2r, yT, yB].some(v => v === null)) {
              const x2 = l.extend ? paneW : x2r;
              if (px >= Math.min(x1, x2) - 4 && px <= Math.max(x1, x2) + 4 && py >= yT - 4 && py <= yB + 4) d = 5;
            }
          } else if (l.type === 'triangle' && Array.isArray(l.points) && l.points.length >= 3) {
            const pts = l.points.slice(0, 3).map(p => ({ x: Xd(p.time), y: Y(p.price) }));
            if (!pts.some(p => p.x === null || p.y === null)) {
              const eD = Math.min(
                ptSegDist(px, py, pts[0].x, pts[0].y, pts[1].x, pts[1].y),
                ptSegDist(px, py, pts[1].x, pts[1].y, pts[2].x, pts[2].y),
                ptSegDist(px, py, pts[2].x, pts[2].y, pts[0].x, pts[0].y),
              );
              d = ptInTri(px, py, pts[0].x, pts[0].y, pts[1].x, pts[1].y, pts[2].x, pts[2].y) ? Math.min(eD, 5) : eD;
            }
          } else if (l.type === 'channel' || l.type === 'channel2') {
            const x1 = Xd(l.p1.time), y1 = Y(l.p1.price), x2 = Xd(l.p2.time), y2 = Y(l.p2.price);
            if (![x1, y1, x2, y2].some(v => v === null)) {
              let xe = x2, ye = y2;
              if (l.extend && x2 !== x1) { xe = paneW; ye = y1 + (y2 - y1) * (xe - x1) / (x2 - x1); }
              d = ptSegDist(px, py, x1, y1, xe, ye);
            }
          }
          if (d < bestD) { bestD = d; best = l; }
        }
        return best;
      };

      const showTip = (l, px, py) => {
        if (!tipEl || !l) { if (tipEl) tipEl.classList.remove('show'); return; }
        const rLbl = E.roleLabel(l.role);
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

      if (myLines.length) {
        tipEl = document.createElement('div');
        tipEl.className = 'ichart-tip';
        el.appendChild(tipEl);
        const onTipMove = (e) => {
          if (pointerDown) { tipEl.classList.remove('show'); return; }
          const r = el.getBoundingClientRect();
          const px = e.clientX - r.left, py = e.clientY - r.top;
          const hit = hitUserShape(px, py, e.pointerType === 'touch' ? 18 : 12);
          showTip(hit, px, py);
        };
        const onTipLeave = () => tipEl?.classList.remove('show');
        el.addEventListener('pointermove', onTipMove);
        el.addEventListener('pointerleave', onTipLeave);
        el.addEventListener('click', (e) => {
          const r = el.getBoundingClientRect();
          const px = e.clientX - r.left, py = e.clientY - r.top;
          const hit = hitUserShape(px, py, 16);
          showTip(hit, px, py);
        });
        cleanupFns.push(() => {
          el.removeEventListener('pointermove', onTipMove);
          el.removeEventListener('pointerleave', onTipLeave);
        });
      }

      const runSyncFrame = () => {
        drawUserOverlay();
        if (pointerDown || performance.now() < syncUntil) {
          syncRaf = requestAnimationFrame(runSyncFrame);
        } else {
          syncRaf = null;
        }
      };
      const kickSync = (ms = 260) => {
        syncUntil = Math.max(syncUntil, performance.now() + ms);
        if (!syncRaf) syncRaf = requestAnimationFrame(runSyncFrame);
      };

      if (nonH.length) {
        cv = document.createElement('canvas');
        cv.className = 'ichart-ov';
        el.appendChild(cv);
        // X축 줌/스크롤 + Y축(우측 가격축) 드래그/더블클릭/핀치 모두 프레임 단위로 실시간 동기화
        chart.timeScale().subscribeVisibleLogicalRangeChange(() => kickSync(260));
        const onDown = () => { pointerDown = true; kickSync(300); };
        const onMove = () => { if (pointerDown) kickSync(200); };
        const onUp = () => { if (pointerDown) { pointerDown = false; kickSync(350); } };
        const onTouchMove = () => kickSync(260);
        const onWheel = () => kickSync(260);
        const onDbl = () => kickSync(400);
        el.addEventListener('pointerdown', onDown, true);
        el.addEventListener('pointermove', onMove, true);
        el.addEventListener('touchstart', onDown, { passive: true, capture: true });
        el.addEventListener('touchmove', onTouchMove, { passive: true, capture: true });
        el.addEventListener('wheel', onWheel, { passive: true, capture: true });
        el.addEventListener('dblclick', onDbl, true);
        window.addEventListener('pointerup', onUp, true);
        window.addEventListener('pointercancel', onUp, true);
        window.addEventListener('touchend', onUp, { passive: true, capture: true });
        cleanupFns.push(() => {
          if (syncRaf) cancelAnimationFrame(syncRaf);
          el.removeEventListener('pointerdown', onDown, true);
          el.removeEventListener('pointermove', onMove, true);
          el.removeEventListener('touchstart', onDown, true);
          el.removeEventListener('touchmove', onTouchMove, true);
          el.removeEventListener('wheel', onWheel, true);
          el.removeEventListener('dblclick', onDbl, true);
          window.removeEventListener('pointerup', onUp, true);
          window.removeEventListener('pointercancel', onUp, true);
          window.removeEventListener('touchend', onUp, true);
        });
      }

      chart.timeScale().setVisibleLogicalRange({ from: Math.max(0, bars.length - visibleN), to: bars.length + 5 });
      kickSync(320);

      const ro = new ResizeObserver(() => {
        const nw = el.clientWidth;
        if (nw > 40) {
          chart.applyOptions({ width: nw, height: h });
          kickSync(220);
        }
      });
      ro.observe(el);
      inlineCharts.push({ chart, ro, cleanup: () => cleanupFns.forEach(fn => fn()) });
    });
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

  function atlasDetailHtml(it) {
    const dict = window.CR_MACRO_DICT?.DICT?.[it.id] || {};
    const S = window.CR_SAMPLE;
    const resolvedSym = E.resolveSymbol(it.chart_sym);
    const hasChart = resolvedSym && S.UNIVERSE[resolvedSym];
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
        ${caption ? `<figcaption>${esc(caption)}</figcaption>` : ''}
      </figure>`;
  }

  function bindMacroAtlas(root, atlas) {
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
          slot.innerHTML = atlasDetailHtml(it);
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
    esc, ROLE_COLOR, TYPE_LABEL, roleTag, toneChip, moneyFlow, posBar,
    miniChartsPlaceholder, mountMiniCharts, destroyMiniCharts,
    mountInlineCharts, destroyInlineCharts,
    macroAtlasBoard, macroStripHtml, bindMacroAtlas,
    peerTable, signalBar, macroCards, EV_NAMES,
  };
})();
