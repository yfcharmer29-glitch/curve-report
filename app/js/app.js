/* =========================================================
 * app.js — 탭 전환, 저장(localStorage), 전체 다시 그리기
 * ========================================================= */
(function () {
  'use strict';
  const S = window.CR_SAMPLE, E = window.CR_ENGINE;
  const KEY_LINES = 'cr_lines_v2_mig', KEY_PF = 'cr_portfolio_v2_mig', KEY_TAB = 'cr_tab', KEY_THEME = 'cr_theme';
  const clone = (o) => JSON.parse(JSON.stringify(o));
  const load = (k, def) => { try { const v = localStorage.getItem(k); return v ? JSON.parse(v) : clone(def); } catch { return clone(def); } };

  // 기존 로컬 저장 선의 중복 선물·지수 ETF 심볼(NAS100USD/SPX500USD/US2000USD/US30USD/SPY/QQQ/IWM)을 표준 선물로 자동 이관 + 중복 제거
  const rawLoadedLines = load(KEY_LINES, S.DEFAULT_LINES).lines || [];
  let linesMigrated = false;
  const seenKeys = new Set();
  const loadedLines = [];
  rawLoadedLines.forEach(l => {
    const mapped = E.resolveSymbol(l.ticker);
    if (mapped !== l.ticker) { l.ticker = mapped; linesMigrated = true; }
    const sig = `${l.ticker}|${l.type}|${l.price ?? ''}|${l.top ?? ''}|${l.bottom ?? ''}|${l.p1?.time ?? ''}|${l.p1?.price ?? ''}|${l.p2?.time ?? ''}|${l.p2?.price ?? ''}`;
    if (seenKeys.has(sig)) { linesMigrated = true; return; }
    seenKeys.add(sig);
    loadedLines.push(l);
  });
  // 기존 저장 선을 유지하면서 새로 추가된 NQ=F / ES=F 기본 선만 없으면 자동 보강
  ['NQ=F', 'ES=F'].forEach(sym => {
    if (!loadedLines.some(l => l.ticker === sym)) {
      S.DEFAULT_LINES.lines.filter(l => l.ticker === sym).forEach(l => { loadedLines.push(clone(l)); linesMigrated = true; });
    }
  });
  if (linesMigrated) {
    try { localStorage.setItem(KEY_LINES, JSON.stringify({ version: 2, updated_at: new Date().toISOString(), lines: loadedLines })); } catch (_) {}
  }
  const state = {
    lines: loadedLines,
    portfolio: load(KEY_PF, S.DEFAULT_PORTFOLIO),
    demoCalm: false,
    tab: localStorage.getItem(KEY_TAB) || 'daily',
    theme: localStorage.getItem(KEY_THEME) || 'light',
  };

  function applyTheme(theme) {
    state.theme = theme;
    localStorage.setItem(KEY_THEME, theme);
    document.documentElement.dataset.theme = theme;
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.content = theme === 'dark' ? '#111214' : '#F9F9F7';
    const btn = document.getElementById('btnTheme');
    if (btn) btn.textContent = theme === 'dark' ? '라이트' : '다크';
    if (window.CR_CHART.ready) window.CR_CHART.applyTheme();
    ['dailyRoot', 'weeklyRoot'].forEach(id => {
      const el = document.getElementById(id);
      if (!el) return;
      if (window.CR_UI?.mountMiniCharts) window.CR_UI.mountMiniCharts(el);
      if (window.CR_UI?.mountInlineCharts) window.CR_UI.mountInlineCharts(el, state.lines);
    });
  }

  const api = {
    getLines: () => state.lines,
    saveLines(lines) {
      state.lines = lines;
      localStorage.setItem(KEY_LINES, JSON.stringify({ version: 2, updated_at: new Date().toISOString(), lines }));
      toast('선이 저장됐어요 · 리포트에 바로 반영돼요');
      renderAll();
    },
    resetLines() { api.saveLines(clone(S.DEFAULT_LINES.lines)); },
    savePortfolio(pf) {
      state.portfolio = pf;
      localStorage.setItem(KEY_PF, JSON.stringify(pf));
      toast('포트폴리오가 저장됐어요');
      renderAll();
    },
  };

  function renderAll() {
    window.CR_REPORT.renderDaily(document.getElementById('dailyRoot'), state);
    window.CR_REPORT.renderWeekly(document.getElementById('weeklyRoot'), state);
    window.CR_PORTFOLIO.render(document.getElementById('pfRoot'), state, api);
    if (window.CR_CHART.ready) window.CR_CHART.refresh();
  }

  function showTab(tab) {
    state.tab = tab; localStorage.setItem(KEY_TAB, tab);
    document.querySelectorAll('.tabbtn').forEach(b => b.classList.toggle('active', b.dataset.tab === tab));
    document.querySelectorAll('.tab').forEach(s => s.classList.toggle('active', s.id === 'tab-' + tab));
    document.body.classList.toggle('mode-chart', tab === 'chart');
    if (tab !== 'chart') document.body.classList.remove('tv-focus');
    if (tab === 'chart') {
      if (!window.CR_CHART.ready) window.CR_CHART.init(api);
      window.CR_CHART.start();
    } else {
      window.CR_CHART.stop();
      if (tab === 'daily' || tab === 'weekly') {
        const el = document.getElementById(tab === 'daily' ? 'dailyRoot' : 'weeklyRoot');
        if (window.CR_UI?.mountMiniCharts) window.CR_UI.mountMiniCharts(el);
        if (window.CR_UI?.mountInlineCharts) window.CR_UI.mountInlineCharts(el, state.lines);
      }
    }
    window.scrollTo({ top: 0 });
  }

  function openChart(ticker) {
    showTab('chart');
    window.CR_CHART.setTicker(E.resolveSymbol(ticker));
  }

  let toastTimer;
  function toast(msg) {
    const t = document.getElementById('toast');
    t.textContent = msg; t.classList.add('show');
    clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove('show'), 1800);
  }

  document.addEventListener('DOMContentLoaded', () => {
    if (!window.LightweightCharts) {
      document.getElementById('libWarn').style.display = 'block';
    }
    document.querySelectorAll('.tabbtn').forEach(b => b.addEventListener('click', () => showTab(b.dataset.tab)));
    // 어디서든 data-chart="종목" 을 누르면 차트 작업대로 이동
    document.body.addEventListener('click', (e) => {
      const el = e.target.closest('[data-chart]');
      if (el) openChart(el.dataset.chart);
    });
    document.getElementById('demoCalm').addEventListener('change', (e) => { state.demoCalm = e.target.checked; renderAll(); });
    document.getElementById('btnTheme').addEventListener('click', () => applyTheme(state.theme === 'dark' ? 'light' : 'dark'));
    applyTheme(state.theme);
    renderAll();
    const h = decodeURIComponent(location.hash.replace(/^#/, ''));
    const resolvedH = E.resolveSymbol(h);
    if (h === 'chart') showTab('chart');
    else if (resolvedH && S.UNIVERSE[resolvedH]) openChart(resolvedH);
    else showTab(state.tab);
  });

  window.CR_APP = { state, api, openChart, showTab };
})();
