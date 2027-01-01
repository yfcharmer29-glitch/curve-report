/* =========================================================
 * app.js — 탭 전환, 저장(localStorage), 전체 다시 그리기
 * ========================================================= */
(function () {
  'use strict';
  const S = window.CR_SAMPLE, E = window.CR_ENGINE;
  const KEY_LINES = 'cr_lines_v2_mig', KEY_PF = 'cr_portfolio_v2_mig', KEY_TAB = 'cr_tab', KEY_THEME = 'cr_theme', KEY_SCROLL = 'cr_tab_scroll_v1', KEY_PLANS = 'cr_plans_v1', KEY_ORDERS = 'cr_orders_v1';
  const BENCH_V = '202701023'; // bench 폴더를 고치면 같이 올려요(옛 화면이 남지 않게)
  const clone = (o) => JSON.parse(JSON.stringify(o));
  const load = (k, def) => { try { const v = localStorage.getItem(k); return v ? JSON.parse(v) : clone(def); } catch { return clone(def); } };
  const loadSession = (k, def) => { try { const v = sessionStorage.getItem(k); return v ? JSON.parse(v) : clone(def); } catch { return clone(def); } };

  // 기존 로컬 저장 선의 중복 선물·지수 ETF 심볼(NAS100USD/SPX500USD/US2000USD/US30USD/SPY/QQQ/IWM)을 표준 선물로 자동 이관 + 중복 제거
  const rawLoadedLines = load(KEY_LINES, S.DEFAULT_LINES).lines || [];
  let linesMigrated = false;
  const seenKeys = new Set();
  const loadedLines = [];
  rawLoadedLines.forEach(l => {
    const mapped = E.resolveSymbol(l.ticker);
    if (mapped !== l.ticker) { l.ticker = mapped; linesMigrated = true; }
    const norm = window.CR_CHART?.normalizeLine ? window.CR_CHART.normalizeLine(l) : l;
    if (!norm) return;
    const sig = `${norm.ticker}|${norm.type}|${norm.price ?? ''}|${norm.top ?? ''}|${norm.bottom ?? ''}|${norm.p1?.time ?? ''}|${norm.p1?.price ?? ''}|${norm.p2?.time ?? ''}|${norm.p2?.price ?? ''}|${norm.p3?.time ?? ''}|${norm.p3?.price ?? ''}|${Array.isArray(norm.points) ? norm.points.map(p => `${p.time}:${p.price}`).join(',') : ''}`;
    if (seenKeys.has(sig)) { linesMigrated = true; return; }
    seenKeys.add(sig);
    loadedLines.push(norm);
  });
  // 기존 저장 선을 유지하면서 새로 추가된 NQ=F / ES=F 기본 선만 없으면 자동 보강
  // (기기 간 동기화가 켜져 있으면 저장소가 정본이라 보강하지 않아요 — 지운 선이 되살아나지 않게)
  const syncOn = !!(window.CR_SYNC && window.CR_SYNC.isEnabled());
  if (!syncOn) ['NQ=F', 'ES=F'].forEach(sym => {
    if (!loadedLines.some(l => l.ticker === sym)) {
      S.DEFAULT_LINES.lines.filter(l => l.ticker === sym).forEach(l => {
        const nl = window.CR_CHART?.normalizeLine ? window.CR_CHART.normalizeLine(clone(l)) : clone(l);
        if (nl) { loadedLines.push(nl); linesMigrated = true; }
      });
    }
  });
  if (linesMigrated) {
    try { localStorage.setItem(KEY_LINES, JSON.stringify({ version: 2, updated_at: new Date().toISOString(), lines: loadedLines })); } catch (_) {}
  }
  const state = {
    lines: loadedLines,
    portfolio: load(KEY_PF, S.DEFAULT_PORTFOLIO),
    plans: (() => { const p = load(KEY_PLANS, { plans: [] }).plans; return Array.isArray(p) ? p : []; })(), // 차트 작업대의 주문 계획
    orders: (() => { const p = load(KEY_ORDERS, { orders: [] }).orders; return Array.isArray(p) ? p : []; })(), // PC 프로그램에 보낸 서명한 주문(js/trade.js)
    demoCalm: false,
    tab: localStorage.getItem(KEY_TAB) || 'daily',
    theme: localStorage.getItem(KEY_THEME) || 'light',
  };

  // 탭별 스크롤 위치 저장·복원 (메모리 + sessionStorage) & 작업대 복귀 컨텍스트
  const scrollPositions = Object.assign({ daily: 0, weekly: 0, quarterly: 0, portfolio: 0 }, loadSession(KEY_SCROLL, {}));
  const renderedTabs = { daily: false, weekly: false, quarterly: false, portfolio: false };
  const dirtyTabs = { daily: false, weekly: false, quarterly: false, portfolio: false };
  const tabTheme = { daily: '', weekly: '', quarterly: '' };
  let returnContext = null; // { tab: 'daily' | 'weekly' | 'quarterly', scrollY: number }
  let restoringScroll = false;
  let scrollSaveRaf = null;

  function persistScrollPositions() {
    try { sessionStorage.setItem(KEY_SCROLL, JSON.stringify(scrollPositions)); } catch (_) {}
  }
  function saveTabScroll(tab, y) {
    if (!tab || tab === 'chart') return;
    scrollPositions[tab] = Math.max(0, Math.round(y));
    persistScrollPositions();
  }
  function resetTabScroll(tab) {
    if (!tab || tab === 'chart') return;
    scrollPositions[tab] = 0;
    persistScrollPositions();
    if (state.tab === tab) window.scrollTo({ top: 0, behavior: 'instant' });
  }
  function updateBackButton() {
    bench.api?.back();
    const btn = document.getElementById('btnBackToReport');
    if (!btn) return;
    const label = backLabel();
    btn.textContent = label ? '← ' + label : '';
    btn.style.display = label ? '' : 'none';
  }
  function backLabel() {
    if (state.tab !== 'chart' || !returnContext) return '';
    return { daily: '읽던 리포트로', weekly: '읽던 위클리로', quarterly: '읽던 분기 전망으로' }[returnContext.tab] || '';
  }
  function goBack() {
    if (!returnContext) return;
    const { tab, scrollY } = returnContext;
    returnContext = null;
    showTab(tab, { scrollTo: scrollY });
  }

  // ---------- 차트 작업대 (bench 폴더, 안쪽 화면) ----------
  // 선·주문 계획·보유 종목은 모두 아래 CR_BENCH_HOST를 거쳐 이 파일의 api로 저장돼요. 그래서 기기 간 동기화가 전과 똑같이 돌아요.
  const bench = { frame: null, api: null, want: '', dirty: false, old: false };
  function showBench() {
    if (!bench.frame) {
      window.CR_CHART.mergeDefaults?.(api);
      const f = bench.frame = document.createElement('iframe');
      f.id = 'benchFrame'; f.title = '차트 작업대'; f.src = 'bench/index.html?v=' + BENCH_V;
      document.getElementById('tab-chart').prepend(f);
    } else if (bench.api && bench.dirty) {
      bench.dirty = false;
      bench.api.refresh();
    }
    try { bench.frame.contentWindow.focus(); } catch (_) {}
  }
  function showOld(on) { // 예전 작업대(스토캐스틱·RSI, 묶음, 선 목록)도 그대로 열 수 있어요
    bench.old = !!on;
    document.getElementById('tab-chart').classList.toggle('old', bench.old);
    document.body.classList.toggle('old-wb', bench.old);
    if (state.tab !== 'chart') return;
    if (bench.old) {
      if (!window.CR_CHART.ready) window.CR_CHART.init(api);
      window.CR_CHART.start();
      window.CR_CHART.refresh();
    } else {
      window.CR_CHART.stop();
      document.body.classList.remove('tv-focus');
      showBench();
    }
  }
  window.CR_BENCH_HOST = {
    hook(a) { bench.api = a; a.theme(state.theme); const t = bench.want; bench.want = ''; if (t) a.open(t); else if (bench.dirty) { bench.dirty = false; a.refresh(); } },
    want() { const t = bench.want; bench.want = ''; return t; },
    theme: () => state.theme,
    alias: (t) => E.resolveSymbol(t),
    defaults: (t, type) => ({ shape: E.defaultShapeForType(type), view: E.defaultViewForLine(t, type) }),
    lines() { state.lines.forEach(l => { if (l && !l.id) l.id = 'ln_' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6); }); return state.lines; },
    saveLines(next, gone) { if (gone && gone.length) window.CR_CHART.markDeletedIds?.(gone); api.saveLines(next, { quiet: true }); },
    plans: () => state.plans,
    savePlans: (next) => api.savePlans(next),
    book: () => state.portfolio,
    saveBook: (pf) => api.savePortfolio(pf, { quiet: true }),
    back: backLabel, goBack,
    old: () => showOld(true),
    sync: () => window.CR_SYNC?.openDialog(),
    synced: () => !!window.CR_SYNC?.isEnabled(),
    trade: window.CR_TRADE || null,
  };

  function restoreScrollExact(targetY) {
    const y = Math.max(0, Math.round(targetY || 0));
    restoringScroll = true;
    window.scrollTo({ top: y, behavior: 'instant' });
    requestAnimationFrame(() => {
      window.scrollTo({ top: y, behavior: 'instant' });
      requestAnimationFrame(() => {
        window.scrollTo({ top: y, behavior: 'instant' });
        restoringScroll = false;
      });
    });
  }

  function applyTheme(theme) {
    const prevY = state.tab !== 'chart' ? window.scrollY : 0;
    state.theme = theme;
    localStorage.setItem(KEY_THEME, theme);
    document.documentElement.dataset.theme = theme;
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.content = theme === 'dark' ? '#111214' : '#F9F9F7';
    const btn = document.getElementById('btnTheme');
    if (btn) btn.textContent = theme === 'dark' ? '라이트' : '다크';
    if (window.CR_CHART.ready) window.CR_CHART.applyTheme();
    bench.api?.theme(theme);
    ['v3DailyFrame', 'v3WeeklyFrame', 'v3QuarterlyFrame'].forEach((fid) => {
      const v3Frame = document.getElementById(fid);
      if (!v3Frame) return;
      try {
        if (v3Frame.contentWindow) v3Frame.contentWindow.postMessage({ type: 'cr-theme', theme }, '*');
        if (v3Frame.contentDocument && v3Frame.contentDocument.documentElement) {
          v3Frame.contentDocument.documentElement.dataset.theme = theme;
          v3Frame.contentDocument.documentElement.style.colorScheme = theme;
        }
      } catch (_) {}
    });
    if (state.tab === 'daily' || state.tab === 'weekly' || state.tab === 'quarterly') {
      const rootId = state.tab === 'daily' ? 'dailyRoot' : (state.tab === 'weekly' ? 'weeklyRoot' : 'quarterlyRoot');
      const el = document.getElementById(rootId);
      if (el && renderedTabs[state.tab]) {
        if (window.CR_UI?.mountMiniCharts) window.CR_UI.mountMiniCharts(el);
        if (window.CR_UI?.mountInlineCharts) window.CR_UI.mountInlineCharts(el, state.lines);
        tabTheme[state.tab] = theme;
        restoreScrollExact(prevY);
      }
    }
  }

  function renderTabNow(tab) {
    if (tab === 'daily') {
      const el = document.getElementById('dailyRoot');
      window.CR_REPORT.renderDaily(el, state);
      renderedTabs.daily = true;
      dirtyTabs.daily = false;
      tabTheme.daily = state.theme;
    } else if (tab === 'weekly') {
      const el = document.getElementById('weeklyRoot');
      window.CR_REPORT.renderWeekly(el, state);
      renderedTabs.weekly = true;
      dirtyTabs.weekly = false;
      tabTheme.weekly = state.theme;
    } else if (tab === 'quarterly') {
      const el = document.getElementById('quarterlyRoot');
      if (window.CR_REPORT.renderQuarterly) window.CR_REPORT.renderQuarterly(el, state);
      renderedTabs.quarterly = true;
      dirtyTabs.quarterly = false;
      tabTheme.quarterly = state.theme;
    } else if (tab === 'portfolio') {
      window.CR_PORTFOLIO.render(document.getElementById('pfRoot'), state, api);
      renderedTabs.portfolio = true;
      dirtyTabs.portfolio = false;
    }
  }

  const api = {
    getLines: () => state.lines,
    // quiet: 새 작업대가 스스로 저장할 때(알림을 띄우지 않고, 되돌아온 변경으로도 치지 않아요)
    saveLines(lines, { quiet = false } = {}) {
      const norm = window.CR_CHART?.normalizeLine;
      const next = norm ? (lines || []).map(norm).filter(Boolean) : (lines || []);
      next.forEach(l => { if (l && !l.id) l.id = 'ln_' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6); });
      state.lines = next;
      localStorage.setItem(KEY_LINES, JSON.stringify({ version: 2, updated_at: new Date().toISOString(), lines: next }));
      if (!quiet) bench.dirty = true;
      if (window.CR_SYNC?.isEnabled()) {
        if (!quiet) pendingSaveToast.lines = true;
        window.CR_SYNC.notifyLocalChange('lines');
        if (!quiet) toast('선이 저장됐어요 · 다른 기기로 보내는 중');
      } else if (!quiet) {
        toast('이 기기에만 저장됐어요 · 위의 [동기화]를 켜면 다른 기기와 아침 리포트에도 반영돼요');
      }
      if (window.CR_CHART.ready) window.CR_CHART.refresh();
      // 숨겨진 탭 DOM은 갈아엎지 않고 dirty 표시만 해두었다가 복귀 시 정확히 동기화 + 스크롤 유지
      dirtyTabs.daily = true;
      dirtyTabs.weekly = true;
      dirtyTabs.quarterly = true;
      dirtyTabs.portfolio = true;
      if (state.tab !== 'chart') {
        const y = window.scrollY;
        renderTabNow(state.tab);
        restoreScrollExact(y);
      }
    },
    resetLines() { api.saveLines(clone(S.DEFAULT_LINES.lines)); },
    savePlans(plans) {
      state.plans = Array.isArray(plans) ? plans : [];
      localStorage.setItem(KEY_PLANS, JSON.stringify({ version: 1, updated_at: new Date().toISOString(), plans: state.plans }));
      if (window.CR_SYNC?.isEnabled()) window.CR_SYNC.notifyLocalChange('plans');
    },
    getOrders: () => state.orders,
    saveOrders(orders) {
      state.orders = Array.isArray(orders) ? orders : [];
      try { localStorage.setItem(KEY_ORDERS, JSON.stringify({ version: 1, updated_at: new Date().toISOString(), orders: state.orders })); } catch (_) {}
      if (window.CR_SYNC?.isEnabled()) window.CR_SYNC.notifyLocalChange('orders', 150); // 주문은 기다리지 않고 바로 올려요
    },
    savePortfolio(pf, { quiet = false } = {}) {
      state.portfolio = pf;
      localStorage.setItem(KEY_PF, JSON.stringify(pf));
      if (!quiet) bench.dirty = true;
      if (window.CR_SYNC?.isEnabled()) {
        if (!quiet) pendingSaveToast.portfolio = true;
        window.CR_SYNC.notifyLocalChange('portfolio');
        if (!quiet) toast('포트폴리오가 저장됐어요 · 다른 기기로 보내는 중');
      } else if (!quiet) {
        toast('이 기기에만 저장됐어요 · 위의 [동기화]를 켜면 다른 기기와 아침 리포트에도 반영돼요');
      }
      dirtyTabs.daily = true;
      dirtyTabs.weekly = true;
      dirtyTabs.quarterly = true;
      dirtyTabs.portfolio = true;
      if (window.CR_CHART.ready) window.CR_CHART.refresh();
      if (state.tab !== 'chart') {
        const y = window.scrollY;
        renderTabNow(state.tab);
        restoreScrollExact(y);
      }
    },
  };

  // 기기 간 동기화: 다른 기기에서 바뀐 선·포트폴리오를 받아 이 기기 화면에 반영 (다시 올리지 않음)
  const pendingSaveToast = { lines: false, portfolio: false, plans: false, orders: false };
  let lastErrToastAt = 0;
  function applyRemote(kind, data) {
    if (kind === 'lines') {
      const norm = window.CR_CHART?.normalizeLine;
      const next = norm ? (data || []).map(norm).filter(Boolean) : (data || []);
      state.lines = next;
      try { localStorage.setItem(KEY_LINES, JSON.stringify({ version: 2, updated_at: new Date().toISOString(), lines: next })); } catch (_) {}
    } else if (kind === 'plans') {
      state.plans = Array.isArray(data) ? data : [];
      try { localStorage.setItem(KEY_PLANS, JSON.stringify({ version: 1, updated_at: new Date().toISOString(), plans: state.plans })); } catch (_) {}
    } else if (kind === 'orders') {
      state.orders = Array.isArray(data) ? data : [];
      try { localStorage.setItem(KEY_ORDERS, JSON.stringify({ version: 1, updated_at: new Date().toISOString(), orders: state.orders })); } catch (_) {}
      bench.api?.refresh();
      return;
    } else {
      // 저장소에는 보유 종목만 있어요. 이 기기에 적어 둔 매매 기록과 자동 규칙은 지우지 않아요(2026-12-29 고침)
      state.portfolio = {
        holdings: Array.isArray(data?.holdings) ? data.holdings : [],
        trades: Array.isArray(data?.trades) ? data.trades : (state.portfolio.trades || []),
        auto_rules: Array.isArray(data?.auto_rules) ? data.auto_rules : (state.portfolio.auto_rules || []),
      };
      try { localStorage.setItem(KEY_PF, JSON.stringify(state.portfolio)); } catch (_) {}
    }
    renderAll();
  }
  function onSyncEvent(type, info) {
    if (info.kind === 'orders' && type !== 'error') return;
    if (type === 'received') {
      toast({ lines: '다른 기기에서 바꾼 선을 받아왔어요', plans: '다른 기기에서 바꾼 주문 계획을 받아왔어요' }[info.kind] || '다른 기기에서 바꾼 포트폴리오를 받아왔어요');
    } else if (type === 'sent' && pendingSaveToast[info.kind]) {
      pendingSaveToast[info.kind] = false;
      toast('모든 기기와 아침 리포트에 동기화됐어요');
    } else if (type === 'error') {
      const now = Date.now();
      if (pendingSaveToast[info.kind] || now - lastErrToastAt > 5 * 60 * 1000) {
        lastErrToastAt = now;
        pendingSaveToast[info.kind] = false;
        toast(`동기화 실패 · ${info.message} — 이 기기엔 저장돼 있고, 연결되면 다시 올려요`, 4000);
      }
    }
  }

  function renderAll() {
    dirtyTabs.daily = true;
    dirtyTabs.weekly = true;
    dirtyTabs.portfolio = true;
    if (state.tab !== 'chart') {
      const y = window.scrollY;
      renderTabNow(state.tab);
      restoreScrollExact(y);
    }
    if (window.CR_CHART.ready) window.CR_CHART.refresh();
    bench.api?.refresh();
  }

  function showTab(tab, opts = {}) {
    const prevTab = state.tab;
    if (!opts.skipSave && prevTab && prevTab !== tab && prevTab !== 'chart') {
      saveTabScroll(prevTab, window.scrollY);
    }
    state.tab = tab;
    document.body.dataset.tab = tab;
    localStorage.setItem(KEY_TAB, tab);
    document.querySelectorAll('.tabbtn').forEach(b => { b.classList.toggle('active', b.dataset.tab === tab); if (b.dataset.tab === tab) { const box = b.parentElement; if (box.scrollWidth > box.clientWidth) box.scrollLeft = b.offsetLeft - box.offsetLeft - (box.clientWidth - b.offsetWidth) / 2; } }); // 폰에서는 고른 탭이 잘리지 않게 가운데로 밀어요
    document.querySelectorAll('.tab').forEach(s => s.classList.toggle('active', s.id === 'tab-' + tab));
    document.body.classList.toggle('mode-chart', tab === 'chart');
    if (tab !== 'chart') document.body.classList.remove('tv-focus');

    if (tab === 'chart') {
      if (!opts.fromReportLink) returnContext = null;
      if (bench.old) showOld(true); else showBench();
      updateBackButton();
      window.scrollTo({ top: 0, behavior: 'instant' });
      return;
    }

    window.CR_CHART.stop();
    if (!opts.keepReturn) returnContext = null;
    updateBackButton();

    if (tab === 'daily' || tab === 'weekly' || tab === 'quarterly') {
      const rootId = tab === 'daily' ? 'dailyRoot' : (tab === 'weekly' ? 'weeklyRoot' : 'quarterlyRoot');
      const el = document.getElementById(rootId);
      if (!renderedTabs[tab] || dirtyTabs[tab]) {
        renderTabNow(tab);
      } else {
        // 동일 날짜/주차/분기 리포트 복귀 시 DOM 재렌더링 없이 표시만 복원 + 차트/오버레이 동기화
        const themeChanged = tabTheme[tab] !== state.theme;
        if (themeChanged || !window.CR_UI?.hasMountedMiniCharts?.(el)) {
          window.CR_UI?.mountMiniCharts?.(el);
        }
        if (themeChanged || !window.CR_UI?.hasMountedInlineCharts?.(el)) {
          window.CR_UI?.mountInlineCharts?.(el, state.lines);
        } else {
          window.CR_UI?.refreshInlineOverlays?.(el, state.lines);
        }
        tabTheme[tab] = state.theme;
      }
    } else if (tab === 'portfolio') {
      if (!renderedTabs.portfolio || dirtyTabs.portfolio) renderTabNow('portfolio');
    }

    const targetY = opts.scrollTo !== undefined ? opts.scrollTo : (scrollPositions[tab] || 0);
    restoreScrollExact(targetY);
  }

  function openChart(ticker) {
    const prevTab = state.tab;
    let fromReport = false;
    if (prevTab === 'daily' || prevTab === 'weekly' || prevTab === 'quarterly') {
      const y = window.scrollY;
      saveTabScroll(prevTab, y);
      returnContext = { tab: prevTab, scrollY: y };
      fromReport = true;
    }
    showTab('chart', { fromReportLink: fromReport, skipSave: fromReport });
    const t = E.resolveSymbol(ticker);
    if (bench.old && S.UNIVERSE[t]) { window.CR_CHART.setTicker(t, { scrollRow: true }); return; }
    if (bench.old) showOld(false);
    if (bench.api) bench.api.open(t); else bench.want = t;
  }

  let toastTimer;
  function toast(msg, ms) {
    const t = document.getElementById('toast');
    t.textContent = msg; t.classList.add('show');
    clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove('show'), ms || 1800);
  }

  document.addEventListener('DOMContentLoaded', () => {
    if (!window.LightweightCharts) {
      document.getElementById('libWarn').style.display = 'block';
    }
    document.querySelectorAll('.tabbtn').forEach(b => b.addEventListener('click', () => showTab(b.dataset.tab)));
    document.getElementById('btnBackToReport')?.addEventListener('click', goBack);
    document.getElementById('btnNewBench')?.addEventListener('click', () => showOld(false));
    // 새 작업대는 상단 메뉴를 뺀 나머지 높이를 꽉 채워요(폰에서는 메뉴 높이가 달라요)
    const bar = document.querySelector('.topbar');
    if (bar && window.ResizeObserver) new ResizeObserver(() => document.documentElement.style.setProperty('--bar', bar.offsetHeight + 'px')).observe(bar);
    // 어디서든 data-chart="종목" 을 누르면 차트 작업대로 이동 (현재 리포트 스크롤 저장)
    document.body.addEventListener('click', (e) => {
      const el = e.target.closest('[data-chart]');
      if (el) openChart(el.dataset.chart);
    });
    // 스크롤 위치 수시 저장 (새로고침·빠른 탭 전환 대비)
    window.addEventListener('scroll', () => {
      if (restoringScroll || state.tab === 'chart') return;
      if (scrollSaveRaf) return;
      scrollSaveRaf = requestAnimationFrame(() => {
        scrollSaveRaf = null;
        if (!restoringScroll && state.tab !== 'chart') {
          saveTabScroll(state.tab, window.scrollY);
        }
      });
    }, { passive: true });
    document.getElementById('demoCalm').addEventListener('change', (e) => { state.demoCalm = e.target.checked; renderAll(); });
    document.getElementById('btnTheme').addEventListener('click', () => applyTheme(state.theme === 'dark' ? 'light' : 'dark'));
    applyTheme(state.theme);
    const h = decodeURIComponent(location.hash.replace(/^#/, ''));
    const resolvedH = E.resolveSymbol(h);
    if (h === 'chart') showTab('chart', { skipSave: true });
    else if (resolvedH && (S.UNIVERSE[resolvedH] || /^[A-Z][A-Z0-9.]{0,6}$/.test(h))) {
      bench.want = resolvedH;
      showTab('chart', { skipSave: true });
    } else {
      showTab(state.tab, { skipSave: true });
    }
    if (window.CR_TRADE) {
      window.CR_TRADE.init({ getOrders: api.getOrders, saveOrders: api.saveOrders });
      window.CR_TRADE.on(() => { const gone = window.CR_PORTFOLIO.settle(state, api); if (gone.length) toast(`토스에서 이미 판 ${gone.length}종목을 직접 적은 목록에서 뺐어요`, 6000); dirtyTabs.portfolio = true; try { document.getElementById('v3DailyFrame')?.contentWindow?.postMessage({ type: 'cr-mine' }, location.origin); } catch (_) {} if (state.tab === 'portfolio' && !document.getElementById('pfRoot')?.contains(document.activeElement)) { const y = window.scrollY; renderTabNow('portfolio'); restoreScrollExact(y); } });
    }
    if (window.CR_SYNC) {
      window.CR_SYNC.init({
        getLocal: (kind) => kind === 'lines' ? state.lines : kind === 'plans' ? state.plans : kind === 'orders' ? state.orders : { holdings: state.portfolio.holdings || [] },
        applyRemote,
        onEvent: onSyncEvent,
        getDefaults: (kind) => {
          if (kind === 'plans' || kind === 'orders') return [];
          if (kind !== 'lines') return { holdings: [] };
          const norm = window.CR_CHART?.normalizeLine;
          const defs = (S.DEFAULT_LINES && Array.isArray(S.DEFAULT_LINES.lines)) ? JSON.parse(JSON.stringify(S.DEFAULT_LINES.lines)) : [];
          return norm ? defs.map(norm).filter(Boolean) : defs;
        },
      });
    }
  });

  window.CR_APP = { state, api, openChart, showTab, resetTabScroll };
})();
