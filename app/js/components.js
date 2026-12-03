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

  // 차트 선 그리기용 절제된 에디토리얼 톤
  const ROLE_COLOR = { '가설검증': '#1D6F42', '가설무효': '#991B1B', '진입관찰': '#1E3A5F', '익절/유동성': '#6B6B66' };
  const TYPE_LABEL = { hline: '수평선', trend: '사선', ray: '연장 사선', channel: '평행 채널', zone: '박스(FVG)', fib: '피보나치' };
  const LIGHT_LABEL = { green: '양호', yellow: '주의', red: '경고' };

  function roleTag(role) {
    return `<span class="tag">${esc(role)}</span>`;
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
    const rows = sec.peers.map(p => `
      <tr class="${p.pass ? 'pass' : 'fail'}">
        <td class="tk"><b class="tk-link" data-chart="${p.ticker}">${p.ticker}</b><small>${esc(p.name)}</small></td>
        <td class="tnum">${p.liquidity_ok ? '충족' : '미달'}</td>
        <td><span class="evdots" title="${EV_NAMES.join(' · ')}">${p.ev.map((v, i) => `<i class="${v ? 'on' : ''}" title="${EV_NAMES[i]}"></i>`).join('')}</span><span class="evcnt tnum">${p.evCount}/5</span></td>
        <td class="tnum">${p.tracks.length ? p.tracks.map(t => `<span class="trk">${t}</span>`).join('') : '<span class="muted">-</span>'}</td>
        <td class="tnum ${p.rs1m >= 0 ? 'up' : 'down'}">${E.fmtPct(p.rs1m)}</td>
        <td class="tnum ${p.eps_accel >= 0 ? 'up' : 'down'}">${E.fmtPct(p.eps_accel * 100, 0)}</td>
        <td class="verdict-cell">${p.pass ? '<span class="v-pass"><i class="sdot sdot-up"></i>통과</span>' : '<span class="v-fail"><i class="sdot sdot-hollow"></i>탈락</span>'}</td>
        <td class="reason">${esc(p.reason)}</td>
      </tr>`).join('');
    return `
    <div class="table-wrap">
      <table class="peer">
        <thead><tr><th>종목</th><th>유동성</th><th title="${EV_NAMES.join(' · ')}">버는 증거</th><th>추세</th><th>RS 1개월</th><th>이익 가속</th><th>판정</th><th>1줄 사유</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </div>`;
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

  window.CR_UI = {
    esc, ROLE_COLOR, TYPE_LABEL, roleTag, toneChip, moneyFlow, posBar,
    miniChartsPlaceholder, mountMiniCharts, destroyMiniCharts, peerTable, signalBar, macroCards, EV_NAMES,
  };
})();
