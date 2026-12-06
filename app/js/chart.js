/* =========================================================
 * chart.js — 트레이딩뷰와 동일한 조작감의 [차트 작업대]
 * - 클릭으로 도형 선택 → 하얀 원형 조절점(핸들) + 상단 플로팅 편집 바
 * - 끝점/모서리/채널폭 핸들 드래그로 실시간 각도·위치·크기 조절
 * - 도형 몸통 드래그로 통째로 평행 이동 (차트 팬과 충돌 없음)
 * - 즉시 그리기(모달 방해 없음), 더블클릭 상세 편집, Delete 삭제, Ctrl+Z 되돌리기
 * ========================================================= */
(function () {
  'use strict';
  const S = window.CR_SAMPLE, E = window.CR_ENGINE, U = window.CR_UI;
  const LWC = window.LightweightCharts;
  const { esc } = U;

  let api, chart, candle, volSeries, ma20s, ma50s, ma100s, ma200s, wrap, canvas, ctx;
  let ticker = S.UNIVERSE['PANW'] ? 'PANW' : 'NVDA', tf = 'D', tool = 'none';
  let logMode = true, showMA = true, showSwing = true, magnet = true;
  let curBars = [], curDates = [], maMaps = { 20: {}, 50: {}, 100: {}, 200: {} };
  let pending = [], hover = null, measureBox = null;
  let selectedId = null, highlightId = null;
  let drag = null, dragDraft = null, lastTap = { id: null, t: 0 };
  let priceLines = [], rafId = null, running = false, dlgState = null;
  let undoStack = [], searchQuery = '';

  const TV_BLUE = E.TV_BLUE || '#2962FF';
  const COLORS = [TV_BLUE, '#1E3A5F', '#1D6F42', '#991B1B', '#9A6B2F', '#6B6B66', '#8B5FD6', '#191918'];
  const FIB_LEVELS = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1];
  const HINT = {
    none: '',
    hline: '수평선: 원하는 가격 높이를 한 번 클릭하세요. (Esc 취소)',
    trend: '추세선: 첫 번째 점 → 두 번째 점을 클릭하세요. (Esc 취소)',
    ray: '연장 사선: 두 점을 클릭하면 오른쪽 끝까지 자동 연장돼요. (Esc 취소)',
    channel: '평행 채널: 기준선 두 점 클릭 → 세 번째 클릭으로 평행 폭을 정하세요. (Esc 취소)',
    channel2: '이중 평행 채널: 기준선 두 점 클릭 → 세 번째 클릭으로 1단 폭을 정하면 2단 채널이 위/아래로 이어져요. (Esc 취소)',
    zone: '구간 박스(FVG): 한쪽 모서리 → 반대쪽 모서리를 클릭하세요. (Esc 취소)',
    triangle: '삼각형 1/3: 첫 번째 꼭짓점을 클릭하세요. (총 3클릭 · Esc 취소)',
    fib: '피보나치: 시작점(저점/고점) → 끝점을 클릭하세요. (Esc 취소)',
    measure: '구간 측정: 시작점 → 끝점을 클릭하면 등락률과 봉 개수를 계산해요. (Esc 닫기)',
  };

  const clone = (o) => JSON.parse(JSON.stringify(o));
  const hexA = (hex, a) => {
    const h = (hex || TV_BLUE).replace('#', '');
    if (h.length !== 6) return `rgba(41,98,255,${a})`;
    const n = parseInt(h, 16);
    return `rgba(${n >> 16 & 255},${n >> 8 & 255},${n & 255},${a})`;
  };
  const dec = (t) => S.UNIVERSE[t]?.dec ?? 2;
  const roundP = (t, v) => { const f = Math.pow(10, dec(t)); return Math.round(v * f) / f; };
  const tickerLines = () => api.getLines().filter(l => l.ticker === ticker).map(l => (dragDraft && dragDraft.id === l.id ? dragDraft : l));
  const findLine = (id) => api.getLines().find(l => l.id === id);
  const shapeColor = (l) => l.color || TV_BLUE;

  const isDark = () => document.documentElement.dataset.theme === 'dark';
  function themeColors() {
    return isDark()
      ? { bg: '#17181B', text: '#9A9993', grid: '#1E2025', border: '#26272B', cross: '#4A4B52', up: '#3A9D68', down: '#D15A5A', volUp: 'rgba(58,157,104,0.22)', volDn: 'rgba(209,90,90,0.22)', ma20: '#6C92BF', ma50: '#C28F47', ma100: '#A38BB5', ma200: '#6E6D68', lblBg: 'rgba(23,24,27,0.92)', lblBd: '#2E3036', accent: '#6C92BF', handleFill: '#17181B' }
      : { bg: '#FFFFFF', text: '#6B6B66', grid: '#F3F2EE', border: '#E6E5E0', cross: '#C9C7BE', up: '#1D6F42', down: '#B43B3B', volUp: 'rgba(29,111,66,0.18)', volDn: 'rgba(180,59,59,0.18)', ma20: '#1E3A5F', ma50: '#9A6B2F', ma100: '#7C6A8C', ma200: '#9B9A94', lblBg: 'rgba(255,255,255,0.92)', lblBd: '#E6E5E0', accent: '#1E3A5F', handleFill: '#FFFFFF' };
  }

  function applyTheme() {
    if (!chart) return;
    const c = themeColors();
    chart.applyOptions({
      layout: { background: { type: 'solid', color: c.bg }, textColor: c.text },
      grid: { vertLines: { color: c.grid }, horzLines: { color: c.grid } },
      rightPriceScale: { borderColor: c.border },
      timeScale: { borderColor: c.border },
      crosshair: { vertLine: { color: c.cross }, horzLine: { color: c.cross } },
    });
    candle.applyOptions({ upColor: c.up, downColor: c.down, wickUpColor: c.up, wickDownColor: c.down });
    ma20s.applyOptions({ color: c.ma20 }); ma50s.applyOptions({ color: c.ma50 });
    ma100s.applyOptions({ color: c.ma100 }); ma200s.applyOptions({ color: c.ma200 });
    if (curBars.length) {
      volSeries.setData(curBars.map(b => ({ time: b.time, value: b.volume, color: b.close >= b.open ? c.volUp : c.volDn })));
      updateOhlcBar(curBars[curBars.length - 1]);
    }
  }

  // ---------- 초기화 ----------
  function init(_api) {
    api = _api;
    wrap = document.getElementById('chartWrap');
    canvas = document.getElementById('overlay');
    ctx = canvas.getContext('2d');
    const c = themeColors();

    chart = LWC.createChart(document.getElementById('chart'), {
      autoSize: true,
      layout: { background: { type: 'solid', color: c.bg }, textColor: c.text, fontFamily: 'Pretendard, Malgun Gothic, Apple SD Gothic Neo, sans-serif', fontSize: 12 },
      grid: { vertLines: { color: c.grid }, horzLines: { color: c.grid } },
      rightPriceScale: { mode: logMode ? 1 : 0, borderColor: c.border, scaleMargins: { top: 0.05, bottom: 0.14 } },
      timeScale: { borderColor: c.border, rightOffset: 10, timeVisible: false },
      crosshair: { mode: 0, vertLine: { color: c.cross, style: 2 }, horzLine: { color: c.cross, style: 2 } },
      localization: { locale: 'ko-KR' },
    });

    candle = chart.addCandlestickSeries({
      upColor: c.up, downColor: c.down,
      borderVisible: false, wickUpColor: c.up, wickDownColor: c.down,
    });
    volSeries = chart.addHistogramSeries({ priceFormat: { type: 'volume' }, priceScaleId: '' });
    volSeries.priceScale().applyOptions({ scaleMargins: { top: 0.87, bottom: 0 } });

    const maOpt = (col) => ({ color: col, lineWidth: 1.3, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    ma20s  = chart.addLineSeries(maOpt(c.ma20));
    ma50s  = chart.addLineSeries(maOpt(c.ma50));
    ma100s = chart.addLineSeries(maOpt(c.ma100));
    ma200s = chart.addLineSeries(maOpt(c.ma200));

    // 트레이딩뷰 방식: 포인터 캡처로 도형 선택·핸들 드래그·몸통 이동 처리
    wrap.addEventListener('pointerdown', onPointerDown, true);
    window.addEventListener('pointermove', onPointerMove);
    window.addEventListener('pointerup', onPointerUp);

    chart.subscribeClick(onChartClick);
    chart.subscribeCrosshairMove(onCrosshair);

    // 상단 빠른 선택 버튼 (NQ=F · ES=F · 매크로)
    document.querySelectorAll('[data-qsym]').forEach(b => b.addEventListener('click', () => setTicker(b.dataset.qsym)));

    // 상단 컨트롤
    document.querySelectorAll('[data-tf]').forEach(b => b.addEventListener('click', () => {
      tf = b.dataset.tf;
      document.querySelectorAll('[data-tf]').forEach(x => x.classList.toggle('active', x.dataset.tf === tf));
      // 태블릿 세로·모바일에서 목록에서 종목을 고르면 자동으로 목록을 접어 차트를 크게 확보
    if (window.innerWidth <= 900 && !document.body.classList.contains('tv-watch-hidden')) {
      document.body.classList.add('tv-watch-hidden');
      const bw = document.getElementById('btnWatchToggle');
      if (bw) { bw.classList.remove('active'); bw.textContent = '목록'; }
    }
    loadSeries();
    }));
    document.getElementById('btnLog').addEventListener('click', (e) => {
      logMode = !logMode;
      e.currentTarget.classList.toggle('active', logMode);
      chart.priceScale('right').applyOptions({ mode: logMode ? 1 : 0 });
    });
    document.getElementById('btnMA').addEventListener('click', (e) => {
      showMA = !showMA;
      e.currentTarget.classList.toggle('active', showMA);
      [ma20s, ma50s, ma100s, ma200s].forEach(s => s.applyOptions({ visible: showMA }));
      document.getElementById('tvMaLegend').style.display = showMA ? '' : 'none';
    });
    document.getElementById('btnSwing').addEventListener('click', (e) => {
      showSwing = !showSwing;
      e.currentTarget.classList.toggle('active', showSwing);
      applySwing();
    });
    document.getElementById('btnMagnet').addEventListener('click', (e) => {
      magnet = !magnet;
      e.currentTarget.classList.toggle('active', magnet);
    });
    // 종목 목록 접기/펼치기 & 전체화면 집중 모드 (리사이즈 즉시 강제 반영)
    const forceChartResize = () => {
      const doResize = () => {
        if (chart && wrap && wrap.clientWidth > 40 && wrap.clientHeight > 40) {
          chart.resize(wrap.clientWidth, wrap.clientHeight);
        }
        window.dispatchEvent(new Event('resize'));
      };
      requestAnimationFrame(() => { doResize(); setTimeout(doResize, 70); });
    };
    const btnWatch = document.getElementById('btnWatchToggle');
    const btnMax = document.getElementById('btnMaximize');
    const syncWatchBtn = () => {
      if (!btnWatch) return;
      const hidden = document.body.classList.contains('tv-watch-hidden');
      btnWatch.classList.toggle('active', !hidden);
      btnWatch.textContent = hidden ? '목록' : '목록 접기';
    };
    const syncFocusBtn = () => {
      if (!btnMax) return;
      const on = document.body.classList.contains('tv-focus');
      btnMax.classList.toggle('active', on);
      btnMax.textContent = on ? '원래대로' : '크게';
    };
    if (window.innerWidth <= 900) document.body.classList.add('tv-watch-hidden');
    syncWatchBtn();
    syncFocusBtn();
    if (btnWatch) {
      btnWatch.addEventListener('click', () => {
        if (document.body.classList.contains('tv-focus')) {
          document.body.classList.remove('tv-focus');
          document.body.classList.remove('tv-watch-hidden');
        } else {
          document.body.classList.toggle('tv-watch-hidden');
        }
        syncFocusBtn();
        syncWatchBtn();
        forceChartResize();
      });
    }
    if (btnMax) {
      btnMax.addEventListener('click', () => {
        document.body.classList.toggle('tv-focus');
        syncFocusBtn();
        syncWatchBtn();
        forceChartResize();
      });
    }

    document.getElementById('btnFit').addEventListener('click', () => {
      chart.priceScale('right').applyOptions({ autoScale: true });
      chart.timeScale().fitContent();
    });

    // 왼쪽 도구바
    document.querySelectorAll('.tv-tool[data-tool]').forEach(b => b.addEventListener('click', () => setTool(b.dataset.tool)));
    document.getElementById('btnUndo').addEventListener('click', undo);
    document.getElementById('btnClearTicker').addEventListener('click', () => {
      const cnt = tickerLines().length;
      if (!cnt) return;
      if (!confirm(`${ticker}에 그은 선 ${cnt}개를 모두 지울까요?`)) return;
      pushUndo();
      selectShape(null);
      api.saveLines(api.getLines().filter(l => l.ticker !== ticker));
    });

    // 검색 & 오른쪽 서랍
    document.getElementById('tvSearch').addEventListener('input', (e) => { searchQuery = e.target.value.trim().toLowerCase(); renderWatchlist(); });
    document.getElementById('btnDrawerToggle').addEventListener('click', () => document.getElementById('tvDrawer').classList.toggle('open'));
    document.getElementById('btnDrawerClose').addEventListener('click', () => document.getElementById('tvDrawer').classList.remove('open'));

    document.getElementById('btnExport').addEventListener('click', exportLines);
    document.getElementById('fileImport').addEventListener('change', importLines);
    document.getElementById('btnReset').addEventListener('click', () => {
      if (confirm('내가 그은 선을 모두 지우고 이관 초기 상태로 되돌릴까요?')) { pushUndo(); selectShape(null); api.resetLines(); }
    });

    // 단축키: Esc(선택/도구 해제), Delete/Backspace(선택 도형 즉시 삭제), Ctrl+Z(되돌리기)
    document.addEventListener('keydown', (e) => {
      if (document.getElementById('lineDlg').open) return;
      const inInput = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName);
      if (e.key === 'Escape') {
        if (inInput) document.activeElement.blur();
        pending = []; measureBox = null; drag = null; dragDraft = null;
        if (tool !== 'none') setTool('none');
        else if (selectedId) selectShape(null);
        else if (document.body.classList.contains('tv-focus')) {
          document.body.classList.remove('tv-focus');
          const b = document.getElementById('btnMaximize');
          if (b) { b.classList.remove('active'); b.textContent = '크게'; }
          requestAnimationFrame(() => window.dispatchEvent(new Event('resize')));
        }
        return;
      }
      if (inInput) return;
      const onChart = document.getElementById('tab-chart').classList.contains('active');
      if (!onChart) return;
      if ((e.key === 'Delete' || e.key === 'Backspace') && selectedId) {
        e.preventDefault();
        deleteShape(selectedId);
      }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') {
        e.preventDefault();
        undo();
      }
    });

    initFloatBar();
    initDialog();
    setTicker(ticker);
  }

  function pushUndo() {
    undoStack.push(clone(api.getLines()));
    if (undoStack.length > 40) undoStack.shift();
  }
  function undo() {
    if (!undoStack.length) return;
    const prev = undoStack.pop();
    if (selectedId && !prev.some(l => l.id === selectedId)) selectShape(null);
    api.saveLines(prev);
  }
  function updateShape(id, patch, recordUndo = true) {
    if (recordUndo) pushUndo();
    const lines = api.getLines().map(l => l.id === id ? { ...l, ...patch } : l);
    api.saveLines(lines);
    syncFloatBar();
  }
  function deleteShape(id) {
    pushUndo();
    if (selectedId === id) selectShape(null);
    api.saveLines(api.getLines().filter(l => l.id !== id));
  }
  function createShape(draft) {
    pushUndo();
    const id = 'ln_' + Date.now().toString(36) + Math.random().toString(36).slice(2, 5);
    const defaultRole = draft.type === 'triangle' ? 'convergence'
      : draft.type === 'zone' ? 'liquidity_fvg'
      : 'support';
    const defaultWhipsaw = (draft.type === 'zone' || draft.type === 'triangle')
      ? '장중 이탈 후 당일 복귀는 휩쏘, 2일 연속 종가 이탈 시 무효'
      : '';
    const item = {
      id,
      created_at: new Date().toISOString().slice(0, 10),
      role: defaultRole,
      color: TV_BLUE,
      thesis_id: '',
      description: '',
      note: '',
      whipsaw_rule: defaultWhipsaw,
      ...draft,
    };
    item.role = E.normalizeRole(item.role);
    if (!item.color) item.color = TV_BLUE;
    if (item.description && !item.note) item.note = item.description.slice(0, 80);
    api.saveLines([...api.getLines(), item]);
    setTool('none');
    selectShape(id);
  }

  function flashSaved() {
    const el = document.getElementById('tvSaved');
    if (!el) return;
    el.classList.add('flash');
    setTimeout(() => el.classList.remove('flash'), 900);
  }

  function setTicker(t) {
    t = E.resolveSymbol(t);
    if (!S.UNIVERSE[t]) return;
    ticker = t; pending = []; measureBox = null; selectShape(null);
    document.querySelectorAll('[data-qsym]').forEach(b => b.classList.toggle('active', b.dataset.qsym === t));
    // 태블릿 세로·모바일에서 목록에서 종목을 고르면 자동으로 목록을 접어 차트를 크게 확보
    if (window.innerWidth <= 900 && !document.body.classList.contains('tv-watch-hidden')) {
      document.body.classList.add('tv-watch-hidden');
      const bw = document.getElementById('btnWatchToggle');
      if (bw) { bw.classList.remove('active'); bw.textContent = '목록'; }
    }
    loadSeries();
    renderWatchlist();
    renderHeader();
    refresh();
  }

  function loadSeries() {
    // 이전 종목의 수평 가격선(예: ES=F 7450)이 새 종목(예: HYG/IEF 0.84) Y축에 끼지 않게 먼저 제거!
    priceLines.forEach(pl => candle.removePriceLine(pl)); priceLines = [];
    curBars = tf === 'W' ? E.weeklyBars(ticker) : S.BARS[ticker];
    curDates = curBars.map(b => b.time);
    const d = dec(ticker), tc = themeColors();
    const canLog = curBars.length > 0 && curBars.every(b => b.low > 0);
    // 종목 전환 시 이전 종목의 가격대(예: NQ 27,000 → US02Y 4.86)에 고정되지 않도록 Y축 자동 맞춤을 즉시 초기화!
    chart.priceScale('right').applyOptions({ autoScale: true, mode: (logMode && canLog) ? 1 : 0 });
    candle.applyOptions({ priceFormat: { type: 'price', precision: d, minMove: Math.pow(10, -d) } });
    candle.setData(curBars.map(b => ({ time: b.time, open: b.open, high: b.high, low: b.low, close: b.close })));
    volSeries.setData(curBars.map(b => ({ time: b.time, value: b.volume, color: b.close >= b.open ? tc.volUp : tc.volDn })));
    const s20 = E.maSeriesFromBars(curBars, 20), s50 = E.maSeriesFromBars(curBars, 50),
          s100 = E.maSeriesFromBars(curBars, 100), s200 = E.maSeriesFromBars(curBars, 200);
    ma20s.setData(s20); ma50s.setData(s50); ma100s.setData(s100); ma200s.setData(s200);
    maMaps = {
      20: Object.fromEntries(s20.map(x => [x.time, x.value])),
      50: Object.fromEntries(s50.map(x => [x.time, x.value])),
      100: Object.fromEntries(s100.map(x => [x.time, x.value])),
      200: Object.fromEntries(s200.map(x => [x.time, x.value])),
    };
    applySwing();
    const n = curBars.length;
    const isNarrow = window.innerWidth <= 640;
    const span = tf === 'W' ? Math.min(n, 65) : Math.min(n, isNarrow ? 75 : 115);
    chart.timeScale().setVisibleLogicalRange({ from: Math.max(0, n - span), to: n + 10 });
    // 정밀도·가격대가 크게 바뀐 직후 한 프레임 뒤에 한 번 더 Y축 자동 정렬 보장
    requestAnimationFrame(() => {
      chart.priceScale('right').applyOptions({ autoScale: true, mode: (logMode && canLog) ? 1 : 0 });
    });
    updateOhlcBar(curBars[n - 1]);
  }

  function applySwing() {
    candle.setMarkers(showSwing ? E.swingMarkers(curBars, tf === 'W' ? 2 : 4) : []);
  }

  function setTool(t) {
    tool = t; pending = [];
    if (t !== 'measure') measureBox = null;
    if (t !== 'none') selectShape(null);
    document.querySelectorAll('.tv-tool[data-tool]').forEach(b => b.classList.toggle('active', b.dataset.tool === t));
    const banner = document.getElementById('tvModeBanner');
    banner.textContent = HINT[t] || '';
    banner.style.display = HINT[t] ? 'block' : 'none';
    wrap.classList.toggle('drawing', t !== 'none');
    if (t !== 'none') wrap.style.cursor = 'crosshair'; else wrap.style.cursor = '';
  }

  // ---------- 플로팅 편집 바 ----------
  function initFloatBar() {
    document.getElementById('fbColors').innerHTML = COLORS.map(c =>
      `<button type="button" class="fb-col" data-fbc="${c}" style="background:${c}" title="${c}"></button>`).join('');
    document.getElementById('fbColors').addEventListener('click', (e) => {
      const btn = e.target.closest('[data-fbc]'); if (!btn || !selectedId) return;
      updateShape(selectedId, { color: btn.dataset.fbc });
    });
    document.getElementById('fbRole').addEventListener('change', (e) => {
      if (!selectedId) return;
      updateShape(selectedId, { role: e.target.value });
    });
    const fbThesis = document.getElementById('fbThesis');
    if (fbThesis) {
      populateThesisSelect(fbThesis, '시나리오 미연결');
      fbThesis.addEventListener('change', (e) => {
        if (!selectedId) return;
        updateShape(selectedId, { thesis_id: e.target.value || '' });
      });
    }
    document.getElementById('fbExtend').addEventListener('click', () => {
      if (!selectedId) return;
      const l = findLine(selectedId); if (!l) return;
      const next = !(l.extend === true || l.type === 'ray');
      const patch = { extend: next };
      if (l.type === 'trend' && next) patch.type = 'ray';
      if (l.type === 'ray' && !next) patch.type = 'trend';
      updateShape(selectedId, patch);
    });
    const noteEl = document.getElementById('fbNote');
    const commitNote = () => {
      if (!selectedId) return;
      const l = findLine(selectedId); if (!l) return;
      const val = noteEl.value.trim();
      const prev = E.shapeDescription(l);
      if (val !== prev) updateShape(selectedId, { description: val, note: val.slice(0, 80) });
    };
    noteEl.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); commitNote(); noteEl.blur(); } });
    noteEl.addEventListener('blur', commitNote);
    document.getElementById('fbEdit').addEventListener('click', () => {
      const l = findLine(selectedId); if (l) openDialog({ editId: l.id, draft: clone(l) });
    });
    document.getElementById('fbDel').addEventListener('click', () => { if (selectedId) deleteShape(selectedId); });
    document.getElementById('fbClose')?.addEventListener('click', () => selectShape(null));
  }

  function selectShape(id) {
    selectedId = id;
    syncFloatBar();
  }
  function populateThesisSelect(sel, emptyLabel) {
    if (!sel) return;
    const theses = S.LEDGER?.theses || [];
    sel.innerHTML = `<option value="">${esc(emptyLabel)}</option>` +
      theses.map(t => `<option value="${esc(t.id)}">[${esc(t.role)}] ${esc(t.id)} · ${esc((t.title || '').slice(0, 22))}</option>`).join('');
  }

  function syncFloatBar() {
    const bar = document.getElementById('tvFloatBar');
    const bottomBar = document.getElementById('tvBottomBar');
    const l = selectedId ? findLine(selectedId) : null;
    if (!l || l.ticker !== ticker) {
      bar.classList.remove('show');
      bottomBar?.classList.remove('editing');
      return;
    }
    bar.classList.add('show');
    bottomBar?.classList.add('editing');
    document.getElementById('fbType').textContent = U.TYPE_LABEL[l.type] || l.type;
    document.getElementById('fbRole').value = E.normalizeRole(l.role);
    const fbThesis = document.getElementById('fbThesis');
    if (fbThesis) fbThesis.value = l.thesis_id || '';
    const noteEl = document.getElementById('fbNote');
    if (document.activeElement !== noteEl) noteEl.value = E.shapeDescription(l);
    const col = shapeColor(l);
    bar.querySelectorAll('.fb-col').forEach(b => b.classList.toggle('active', b.dataset.fbc.toLowerCase() === col.toLowerCase()));
    const extBtn = document.getElementById('fbExtend');
    const canExt = ['trend', 'ray', 'zone', 'channel', 'channel2'].includes(l.type);
    extBtn.style.display = canExt ? '' : 'none';
    extBtn.classList.toggle('active', l.type === 'ray' || l.extend === true);
  }

  // ---------- 로그/선형 공통 채널 기하 계산 (로그 차트 100% 평행 보장) ----------
  function useLogMath(p1, p2) {
    return logMode && p1 > 0 && p2 > 0;
  }
  function interpBasePrice(p1, p2, i1, i2, idx, isLog) {
    if (i1 === i2) return p2;
    const t = (idx - i1) / (i2 - i1);
    if (isLog && p1 > 0 && p2 > 0) return p1 * Math.pow(p2 / p1, t);
    return p1 + (p2 - p1) * t;
  }
  function channelMultiplier(l, isLog) {
    if (!isLog) return null;
    if (l.ratio && l.ratio > 0) return l.ratio;
    if (l.p1.price > 0) {
      const p1b = l.p1.price + (l.offset || 0);
      if (p1b > 0) return p1b / l.p1.price;
    }
    return 1;
  }
  function channelGeom(l, X, Y, paneW) {
    const x1 = X(l.p1.time), y1 = Y(l.p1.price), x2 = X(l.p2.time), y2 = Y(l.p2.price);
    if ([x1, y1, x2, y2].some(v => v === null)) return null;
    const isLog = useLogMath(l.p1.price, l.p2.price);
    const ratio = channelMultiplier(l, isLog);
    const off = (l.offset !== undefined && l.offset !== null)
      ? l.offset
      : (l.ratio && l.p1.price > 0 ? l.p1.price * (l.ratio - 1) : 0);

    const p1b = isLog ? l.p1.price * ratio : l.p1.price + off;
    const p2b = isLog ? l.p2.price * ratio : l.p2.price + off;
    const y1b = Y(p1b), y2b = Y(p2b);
    if (y1b === null || y2b === null) return null;

    let xe = x2, ye = y2, yeb = y2b;
    if (l.extend && x2 !== x1) {
      xe = paneW;
      const k = (xe - x1) / (x2 - x1);
      ye = y1 + (y2 - y1) * k;
      yeb = y1b + (y2b - y1b) * k;
    }
    const g = { x1, y1, x2, y2, xe, ye, y1b, y2b, yeb, isLog, ratio, off };
    if (l.type === 'channel2') {
      const p1c = isLog ? l.p1.price * ratio * ratio : l.p1.price + off * 2;
      const p2c = isLog ? l.p2.price * ratio * ratio : l.p2.price + off * 2;
      const y1c = Y(p1c), y2c = Y(p2c);
      if (y1c !== null && y2c !== null) {
        let yec = y2c;
        if (l.extend && x2 !== x1) yec = y1c + (y2c - y1c) * (xe - x1) / (x2 - x1);
        g.y1c = y1c; g.y2c = y2c; g.yec = yec;
      }
    }
    return g;
  }

  // ---------- 좌표 변환 + 자석 스냅 ----------
  function localPt(e) {
    const r = wrap.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top };
  }
  function inPane(pt) {
    const ts = chart.timeScale();
    return pt.x >= 0 && pt.x <= ts.width() && pt.y >= 0 && pt.y <= wrap.clientHeight - ts.height();
  }
  function toPoint(pt, useMagnet = true) {
    const lg = chart.timeScale().coordinateToLogical(pt.x);
    let pr = candle.coordinateToPrice(pt.y);
    if (lg === null || pr === null) return null;
    const idx = Math.round(lg);
    if (useMagnet && magnet && idx >= 0 && idx < curBars.length) {
      const b = curBars[idx];
      let best = pr, bestDist = 16;
      for (const cv of [b.high, b.low, b.open, b.close]) {
        const cy = candle.priceToCoordinate(cv);
        if (cy !== null && Math.abs(cy - pt.y) < bestDist) { bestDist = Math.abs(cy - pt.y); best = cv; }
      }
      pr = best;
    }
    return { idx, time: E.dateForIdx(idx, curDates), price: roundP(ticker, pr), x: pt.x, y: pt.y };
  }

  // ---------- 핸들(조절점) 계산 및 히트 판정 ----------
  function getHandles(l) {
    const ts = chart.timeScale();
    const paneW = ts.width();
    const X = (d) => ts.logicalToCoordinate(E.idxForDate(d, curDates));
    const Y = (p) => candle.priceToCoordinate(p);
    if (l.type === 'hline') {
      const y = Y(l.price);
      return y === null ? [] : [{ k: 'p', x: paneW * 0.5, y, cursor: 'ns-resize' }];
    }
    if (l.type === 'trend' || l.type === 'ray' || l.type === 'fib') {
      const x1 = X(l.p1.time), y1 = Y(l.p1.price), x2 = X(l.p2.time), y2 = Y(l.p2.price);
      if ([x1, y1, x2, y2].some(v => v === null)) return [];
      return [{ k: 'p1', x: x1, y: y1, cursor: 'grab' }, { k: 'p2', x: x2, y: y2, cursor: 'grab' }];
    }
    if (l.type === 'channel' || l.type === 'channel2') {
      const g = channelGeom(l, X, Y, paneW);
      if (!g) return [];
      const xm = (g.x1 + g.x2) / 2;
      const out = [
        { k: 'p1', x: g.x1, y: g.y1, cursor: 'grab' },
        { k: 'p2', x: g.x2, y: g.y2, cursor: 'grab' },
        { k: 'off', x: xm, y: (g.y1b + g.y2b) / 2, cursor: 'ns-resize' },
      ];
      if (l.type === 'channel2' && g.y1c !== undefined) {
        out.push({ k: 'off2', x: xm, y: (g.y1c + g.y2c) / 2, cursor: 'ns-resize' });
      }
      return out;
    }
    if (l.type === 'zone') {
      const x1 = X(l.t1), x2 = X(l.t2), yT = Y(Math.max(l.top, l.bottom)), yB = Y(Math.min(l.top, l.bottom));
      if ([x1, x2, yT, yB].some(v => v === null)) return [];
      return [
        { k: 'tl', x: x1, y: yT, cursor: 'nwse-resize' },
        { k: 'tr', x: x2, y: yT, cursor: 'nesw-resize' },
        { k: 'bl', x: x1, y: yB, cursor: 'nesw-resize' },
        { k: 'br', x: x2, y: yB, cursor: 'nwse-resize' },
      ];
    }
    if (l.type === 'triangle' && Array.isArray(l.points) && l.points.length >= 3) {
      const out = [];
      for (let i = 0; i < 3; i++) {
        const px = X(l.points[i].time), py = Y(l.points[i].price);
        if (px === null || py === null) return [];
        out.push({ k: 'pt' + i, x: px, y: py, cursor: 'grab' });
      }
      return out;
    }
    return [];
  }

  function hitHandle(px, py, radius = 11) {
    if (!selectedId) return null;
    const l = tickerLines().find(x => x.id === selectedId);
    if (!l) return null;
    for (const h of getHandles(l)) {
      if (Math.hypot(px - h.x, py - h.y) <= radius) return { line: l, handle: h };
    }
    return null;
  }

  function ptSegDist(px, py, x1, y1, x2, y2) {
    const dx = x2 - x1, dy = y2 - y1, l2 = dx * dx + dy * dy;
    if (!l2) return Math.hypot(px - x1, py - y1);
    const t = Math.max(0, Math.min(1, ((px - x1) * dx + (py - y1) * dy) / l2));
    return Math.hypot(px - (x1 + t * dx), py - (y1 + t * dy));
  }

  function hitTest(px, py, maxD = 10) {
    const ts = chart.timeScale(), paneW = ts.width();
    const X = (d) => ts.logicalToCoordinate(E.idxForDate(d, curDates));
    const Y = (p) => candle.priceToCoordinate(p);
    let best = null, bestD = maxD;

    for (const l of tickerLines()) {
      let d = 999;
      if (l.type === 'hline') {
        const y = Y(l.price); if (y !== null) d = Math.abs(py - y);
      } else if (l.type === 'trend' || l.type === 'ray') {
        const x1 = X(l.p1.time), y1 = Y(l.p1.price), x2 = X(l.p2.time), y2 = Y(l.p2.price);
        if (![x1, y1, x2, y2].some(v => v === null)) {
          let xe = x2, ye = y2;
          if ((l.type === 'ray' || l.extend) && x2 !== x1) { xe = paneW; ye = y1 + (y2 - y1) * (xe - x1) / (x2 - x1); }
          d = ptSegDist(px, py, x1, y1, xe, ye);
        }
      } else if (l.type === 'channel' || l.type === 'channel2') {
        const g = channelGeom(l, X, Y, paneW);
        if (g) {
          d = Math.min(ptSegDist(px, py, g.x1, g.y1, g.xe, g.ye), ptSegDist(px, py, g.x1, g.y1b, g.xe, g.yeb));
          if (l.type === 'channel2' && g.y1c !== undefined) {
            d = Math.min(d, ptSegDist(px, py, g.x1, g.y1c, g.xe, g.yec));
          }
        }
      } else if (l.type === 'zone') {
        const x1 = X(l.t1), x2r = X(l.t2), yT = Y(Math.max(l.top, l.bottom)), yB = Y(Math.min(l.top, l.bottom));
        if (![x1, x2r, yT, yB].some(v => v === null)) {
          const x2 = l.extend ? paneW : x2r;
          if (px >= Math.min(x1, x2) - 4 && px <= Math.max(x1, x2) + 4 && py >= yT - 4 && py <= yB + 4) d = 5;
        }
      } else if (l.type === 'triangle' && Array.isArray(l.points) && l.points.length >= 3) {
        const pts = l.points.slice(0, 3).map(p => ({ x: X(p.time), y: Y(p.price) }));
        if (!pts.some(p => p.x === null || p.y === null)) {
          const eD = Math.min(
            ptSegDist(px, py, pts[0].x, pts[0].y, pts[1].x, pts[1].y),
            ptSegDist(px, py, pts[1].x, pts[1].y, pts[2].x, pts[2].y),
            ptSegDist(px, py, pts[2].x, pts[2].y, pts[0].x, pts[0].y),
          );
          const s = (x1, y1, x2, y2, x3, y3) => (x1 - x3) * (y2 - y3) - (x2 - x3) * (y1 - y3);
          const d1 = s(px, py, pts[0].x, pts[0].y, pts[1].x, pts[1].y);
          const d2 = s(px, py, pts[1].x, pts[1].y, pts[2].x, pts[2].y);
          const d3 = s(px, py, pts[2].x, pts[2].y, pts[0].x, pts[0].y);
          const inside = !((d1 < 0 || d2 < 0 || d3 < 0) && (d1 > 0 || d2 > 0 || d3 > 0));
          d = inside ? Math.min(eD, 5) : eD;
        }
      } else if (l.type === 'fib') {
        const x1 = X(l.p1.time), x2 = X(l.p2.time);
        if (x1 !== null && x2 !== null && px >= Math.min(x1, x2) - 4 && px <= Math.max(x1, x2) + 4) {
          for (const lv of FIB_LEVELS) {
            const y = Y(l.p2.price + (l.p1.price - l.p2.price) * lv);
            if (y !== null) d = Math.min(d, Math.abs(py - y));
          }
        }
      }
      if (d < bestD) { bestD = d; best = l; }
    }
    return best;
  }

  // ---------- 포인터 드래그 (선택 · 끝점 수정 · 몸통 이동) ----------
  function onPointerDown(e) {
    if (e.button !== 0 || tool !== 'none') return;
    const pt = localPt(e);
    if (!inPane(pt)) return;

    // 1) 선택된 도형의 조절점(핸들) 먼저 검사 (터치 화면은 반경 22px로 넉넉하게)
    const isTouch = e.pointerType === 'touch';
    const hh = hitHandle(pt.x, pt.y, isTouch ? 22 : 11);
    if (hh) {
      e.stopPropagation(); e.preventDefault();
      const startPt = toPoint(pt, false); if (!startPt) return;
      drag = { mode: 'handle', id: hh.line.id, key: hh.handle.k, startX: pt.x, startY: pt.y, startPt, orig: clone(hh.line), moved: false, pid: e.pointerId };
      dragDraft = clone(hh.line);
      wrap.setPointerCapture?.(e.pointerId);
      wrap.style.cursor = 'grabbing';
      return;
    }

    // 2) 도형 몸통 클릭 검사
    const hit = hitTest(pt.x, pt.y, isTouch ? 18 : 10);
    if (hit) {
      e.stopPropagation(); e.preventDefault();
      selectShape(hit.id);
      const startPt = toPoint(pt, false); if (!startPt) return;
      drag = { mode: 'move', id: hit.id, startX: pt.x, startY: pt.y, startPt, orig: clone(hit), moved: false, pid: e.pointerId };
      dragDraft = clone(hit);
      wrap.setPointerCapture?.(e.pointerId);
      wrap.style.cursor = 'grabbing';
      return;
    }

    // 3) 빈 공간 클릭 → 선택 해제 (차트 팬은 그대로 허용!)
    if (selectedId) selectShape(null);
  }

  function onPointerMove(e) {
    const pt = localPt(e);
    if (drag) {
      const dist = Math.hypot(pt.x - drag.startX, pt.y - drag.startY);
      if (dist > 3) drag.moved = true;
      if (!drag.moved) return;
      const cur = toPoint(pt, drag.mode === 'handle');
      if (!cur) return;
      applyDrag(cur);
      return;
    }
    if (tool !== 'none' || !wrap) return;
    if (!inPane(pt)) { wrap.style.cursor = ''; return; }
    const hh = hitHandle(pt.x, pt.y);
    if (hh) { wrap.style.cursor = hh.handle.cursor; return; }
    const hit = hitTest(pt.x, pt.y);
    wrap.style.cursor = hit ? (hit.type === 'hline' ? 'ns-resize' : 'move') : '';
  }

  function applyDrag(cur) {
    const o = drag.orig, d = clone(o);
    const dIdx = cur.idx - drag.startPt.idx;
    const dPrice = cur.price - drag.startPt.price;
    const canLogShift = logMode && drag.startPt.price > 0 && cur.price > 0;
    const mult = canLogShift ? (cur.price / drag.startPt.price) : 1;
    const shiftPrice = (p) => roundP(ticker, canLogShift && p > 0 ? p * mult : p + dPrice);
    const shiftTime = (t) => E.dateForIdx(E.idxForDate(t, curDates) + dIdx, curDates);

    if (drag.mode === 'handle') {
      if (d.type === 'hline') {
        d.price = cur.price;
      } else if (d.type === 'trend' || d.type === 'ray' || d.type === 'fib') {
        if (drag.key === 'p1') d.p1 = { time: cur.time, price: cur.price };
        if (drag.key === 'p2') d.p2 = { time: cur.time, price: cur.price };
      } else if (d.type === 'channel' || d.type === 'channel2') {
        if (drag.key === 'p1') d.p1 = { time: cur.time, price: cur.price };
        else if (drag.key === 'p2') d.p2 = { time: cur.time, price: cur.price };
        else if (drag.key === 'off' || drag.key === 'off2') {
          const i1 = E.idxForDate(d.p1.time, curDates), i2 = E.idxForDate(d.p2.time, curDates);
          const isLog = useLogMath(d.p1.price, d.p2.price);
          const base = interpBasePrice(d.p1.price, d.p2.price, i1, i2, cur.idx, isLog);
          if (drag.key === 'off2') {
            if (isLog && base > 0 && cur.price > 0) {
              d.ratio = +(Math.sqrt(cur.price / base)).toFixed(6);
              d.offset = roundP(ticker, d.p1.price * (d.ratio - 1));
              d.logScale = true;
            } else {
              d.offset = roundP(ticker, (cur.price - base) / 2);
              if (d.p1.price > 0 && d.p1.price + d.offset > 0) d.ratio = +((d.p1.price + d.offset) / d.p1.price).toFixed(6);
            }
          } else {
            if (isLog && base > 0 && cur.price > 0) {
              d.ratio = +(cur.price / base).toFixed(6);
              d.offset = roundP(ticker, d.p1.price * (d.ratio - 1));
              d.logScale = true;
            } else {
              d.offset = roundP(ticker, cur.price - base);
              if (d.p1.price > 0 && d.p1.price + d.offset > 0) d.ratio = +((d.p1.price + d.offset) / d.p1.price).toFixed(6);
            }
          }
        }
      } else if (d.type === 'zone') {
        let t1 = o.t1, t2 = o.t2, top = Math.max(o.top, o.bottom), bot = Math.min(o.top, o.bottom);
        if (drag.key === 'tl') { t1 = cur.time; top = cur.price; }
        if (drag.key === 'tr') { t2 = cur.time; top = cur.price; }
        if (drag.key === 'bl') { t1 = cur.time; bot = cur.price; }
        if (drag.key === 'br') { t2 = cur.time; bot = cur.price; }
        d.t1 = t1 <= t2 ? t1 : t2; d.t2 = t1 <= t2 ? t2 : t1;
        d.top = Math.max(top, bot); d.bottom = Math.min(top, bot);
      } else if (d.type === 'triangle' && Array.isArray(d.points)) {
        const idx = parseInt(String(drag.key || '').replace('pt', ''), 10);
        if (idx >= 0 && idx < d.points.length) {
          d.points[idx] = { time: cur.time, price: cur.price };
        }
      }
    } else {
      // 몸통 통째로 이동 (로그 차트에서는 비율 이동으로 각도·폭 완벽 유지!)
      if (d.type === 'hline') {
        d.price = shiftPrice(o.price);
      } else if (d.type === 'trend' || d.type === 'ray' || d.type === 'channel' || d.type === 'channel2' || d.type === 'fib') {
        d.p1 = { time: shiftTime(o.p1.time), price: shiftPrice(o.p1.price) };
        d.p2 = { time: shiftTime(o.p2.time), price: shiftPrice(o.p2.price) };
        if ((d.type === 'channel' || d.type === 'channel2') && canLogShift && o.offset !== undefined) {
          d.offset = roundP(ticker, o.offset * mult);
        }
      } else if (d.type === 'zone') {
        d.t1 = shiftTime(o.t1); d.t2 = shiftTime(o.t2);
        d.top = shiftPrice(o.top); d.bottom = shiftPrice(o.bottom);
      } else if (d.type === 'triangle' && Array.isArray(o.points)) {
        d.points = o.points.map(pt => ({ time: shiftTime(pt.time), price: shiftPrice(pt.price) }));
      }
    }
    dragDraft = d;
  }

  function onPointerUp() {
    if (!drag) return;
    const finished = drag, draft = dragDraft;
    drag = null; dragDraft = null;
    wrap.style.cursor = '';
    try { wrap.releasePointerCapture?.(finished.pid); } catch {}

    if (finished.moved && draft) {
      if (['trend', 'ray', 'channel', 'channel2'].includes(draft.type) && draft.p1.time > draft.p2.time) {
        const tmp = draft.p1; draft.p1 = draft.p2; draft.p2 = tmp;
      }
      updateShape(finished.id, draft);
    } else {
      // 움직이지 않고 빠르게 두 번 클릭(더블클릭) → 상세 편집 창
      const now = Date.now();
      if (lastTap.id === finished.id && now - lastTap.t < 350) {
        lastTap = { id: null, t: 0 };
        const l = findLine(finished.id);
        if (l) openDialog({ editId: l.id, draft: clone(l) });
      } else {
        lastTap = { id: finished.id, t: now };
      }
    }
  }

  // ---------- 새 도형 그리기 클릭 (트레이딩뷰처럼 즉시 생성!) ----------
  function onChartClick(param) {
    if (tool === 'none' || !param.point) return;
    const p = toPoint(param.point, true); if (!p) return;

    if (tool === 'hline') {
      createShape({ ticker, type: 'hline', price: p.price });
      return;
    }
    if (tool === 'measure') {
      if (pending.length === 0) { measureBox = null; pending.push(p); }
      else { measureBox = { a: pending[0], b: p }; pending = []; }
      return;
    }
    if (tool === 'triangle') {
      pending.push(p);
      if (pending.length === 1) document.getElementById('tvModeBanner').textContent = '삼각형 2/3: 두 번째 꼭짓점을 클릭하세요. (Esc 취소)';
      else if (pending.length === 2) document.getElementById('tvModeBanner').textContent = '삼각형 3/3: 마지막 세 번째 꼭짓점을 클릭하세요. (Esc 취소)';
      else {
        const pts = pending.slice(0, 3).map(x => ({ time: x.time, price: x.price }));
        pending = [];
        createShape({ ticker, type: 'triangle', points: pts, role: 'convergence', color: TV_BLUE });
      }
      return;
    }
    if (tool === 'channel' || tool === 'channel2') {
      const lbl = tool === 'channel2' ? '이중 평행 채널' : '평행 채널';
      pending.push(p);
      if (pending.length === 1) document.getElementById('tvModeBanner').textContent = `${lbl} 2/3: 기준선의 끝점을 클릭하세요.`;
      else if (pending.length === 2) document.getElementById('tvModeBanner').textContent = `${lbl} 3/3: ${tool === 'channel2' ? '1단 채널 폭(가운데 공유선) 위치를 클릭하세요.' : '평행선이 놓일 위/아래 위치를 클릭하세요.'}`;
      else {
        const [a, b, c] = pending; pending = [];
        const [p1, p2] = a.idx <= b.idx ? [a, b] : [b, a];
        if (p1.idx === p2.idx) { alert('두 점의 날짜가 같으면 채널을 만들 수 없어요.'); return; }
        const isLog = useLogMath(p1.price, p2.price);
        const baseAtC = interpBasePrice(p1.price, p2.price, p1.idx, p2.idx, c.idx, isLog);
        const ratio = (isLog && baseAtC > 0 && c.price > 0) ? +(c.price / baseAtC).toFixed(6) : undefined;
        const offset = roundP(ticker, isLog && ratio ? p1.price * (ratio - 1) : (c.price - baseAtC));
        createShape({
          ticker, type: tool,
          p1: { time: p1.time, price: p1.price },
          p2: { time: p2.time, price: p2.price },
          offset, ...(ratio ? { ratio, logScale: true } : { logScale: false }),
          extend: true,
        });
      }
      return;
    }
    if (pending.length === 0) {
      pending.push(p);
      document.getElementById('tvModeBanner').textContent = '좋아요! 이제 두 번째 점을 클릭하세요. (Esc 취소)';
    } else {
      const a = pending[0], b = p; pending = [];
      if (tool === 'trend' || tool === 'ray') {
        const [p1, p2] = a.idx <= b.idx ? [a, b] : [b, a];
        if (p1.idx === p2.idx) { alert('두 점의 날짜가 같으면 사선을 만들 수 없어요.'); return; }
        createShape({ ticker, type: tool, p1: { time: p1.time, price: p1.price }, p2: { time: p2.time, price: p2.price }, extend: tool === 'ray' });
      } else if (tool === 'zone') {
        const [l, r] = a.idx <= b.idx ? [a, b] : [b, a];
        createShape({ ticker, type: 'zone', t1: l.time, t2: r.time, top: Math.max(a.price, b.price), bottom: Math.min(a.price, b.price), extend: true });
      } else if (tool === 'fib') {
        createShape({ ticker, type: 'fib', p1: { time: a.time, price: a.price }, p2: { time: b.time, price: b.price } });
      }
    }
  }

  function onCrosshair(param) {
    hover = param.point ? toPoint(param.point, true) : null;
    if (param.time) {
      const b = curBars.find(x => x.time === param.time);
      if (b) updateOhlcBar(b);
    } else if (curBars.length) updateOhlcBar(curBars[curBars.length - 1]);
  }

  // ---------- 상단 정보 바 & 관심종목 ----------
  function renderHeader() {
    const u = S.UNIVERSE[ticker], st = E.stockStats(ticker);
    const funnel = E.runFunnel(api.getLines());
    const peer = funnel.sectors.flatMap(s => s.peers).find(p => p.ticker === ticker);
    document.getElementById('tvTicker').textContent = ticker;
    document.getElementById('tvName').textContent = u.name;
    const badge = document.getElementById('tvBadge');
    if (peer) {
      badge.className = 'chip';
      badge.innerHTML = `<i class="sdot ${peer.pass ? 'sdot-up' : 'sdot-down'}"></i>${peer.pass ? `필터 통과 · 트랙 ${peer.tracks.join('+')}` : `탈락 · ${esc(peer.reason)}`}`;
    } else {
      badge.className = 'chip';
      badge.textContent = u.group;
    }
    const arrange = st.ma50 > st.ma200 ? '50일선이 200일선 위 (정배열)' : '50일선이 200일선 아래 (역배열)';
    document.getElementById('tvStats').innerHTML = `
      <span>52주 고점 대비 <b class="${st.fromHigh52 >= -5 ? 'up' : 'down'}">${E.fmtPct(st.fromHigh52)}</b></span>
      <span>200일선 대비 <b class="${st.vs200 >= 0 ? 'up' : 'down'}">${E.fmtPct(st.vs200)}</b></span>
      <span>이평선 배열 <b>${arrange}</b></span>
      <span>가격 기준일 <b>${curDates[curDates.length - 1] || S.END}</b></span>`;
  }

  function updateOhlcBar(bar) {
    if (!bar) return;
    const idx = curBars.findIndex(b => b.time === bar.time);
    const prev = idx > 0 ? curBars[idx - 1] : bar;
    const chg = prev.close ? (bar.close / prev.close - 1) * 100 : 0;
    const volM = (bar.volume / 1e6).toFixed(2) + 'M';
    document.getElementById('tvOhlc').innerHTML = `
      <span class="muted">${bar.time}</span>
      <span>시 <b>${E.fmtPrice(ticker, bar.open)}</b></span>
      <span>고 <b>${E.fmtPrice(ticker, bar.high)}</b></span>
      <span>저 <b>${E.fmtPrice(ticker, bar.low)}</b></span>
      <span>종 <b class="${chg >= 0 ? 'up' : 'down'}">${E.fmtPrice(ticker, bar.close)}</b></span>
      <span>등락 <b class="${chg >= 0 ? 'up' : 'down'}">${E.fmtPct(chg, 2)}</b></span>
      <span>거래량 <b>${volM}</b></span>`;
    const tc = themeColors();
    const m20 = maMaps[20][bar.time], m50 = maMaps[50][bar.time], m100 = maMaps[100][bar.time], m200 = maMaps[200][bar.time];
    document.getElementById('tvMaLegend').innerHTML = [
      ['20일', m20, tc.ma20], ['50일', m50, tc.ma50], ['100일', m100, tc.ma100], ['200일', m200, tc.ma200],
    ].map(([lb, v, c]) => `<span style="color:${c}">${lb} ${v !== undefined ? E.fmtNum(v, dec(ticker)) : '-'}</span>`).join('');
  }

  function renderWatchlist() {
    const lines = api.getLines();
    const counts = {};
    lines.forEach(l => counts[l.ticker] = (counts[l.ticker] || 0) + 1);
    const funnel = E.runFunnel(lines);
    const secPass = Object.fromEntries(funnel.sectors.map(s => [s.sector, `${s.peers.filter(p => p.pass).length}/${s.peers.length} 통과`]));

    const groups = {};
    for (const [t, u] of Object.entries(S.UNIVERSE)) {
      if (searchQuery && !t.toLowerCase().includes(searchQuery) && !u.name.toLowerCase().includes(searchQuery)) continue;
      (groups[u.group] = groups[u.group] || []).push(t);
    }

    const html = Object.entries(groups).map(([g, ts]) => `
      <div class="tv-wgroup">
        <div class="tv-wgroup-head">
          <span>${esc(g)}</span>
          ${secPass[g] ? `<span class="tv-gpill">${secPass[g]}</span>` : `<span class="tv-gpill">${ts.length}종</span>`}
        </div>
        ${ts.map(t => {
          const u = S.UNIVERSE[t], st = E.stockStats(t), cnt = counts[t] || 0;
          return `
          <div class="tv-wrow ${t === ticker ? 'active' : ''}" data-wt="${esc(t)}">
            <div class="tv-wleft">
              <div class="tv-wtk">
                <b>${esc(t)}</b>
                ${u.badge ? `<span class="tv-mbadge">${esc(u.badge)}</span>` : ''}
                ${cnt ? `<span class="tv-lcnt" title="내가 그은 선 ${cnt}개">${cnt}</span>` : ''}
              </div>
              <div class="tv-wname">${esc(u.name)}</div>
            </div>
            <div class="tv-wright">
              <div class="tv-wp">${E.fmtPrice(t, st.close)}</div>
              <div class="tv-wc ${st.chg1d >= 0 ? 'up' : 'down'}">${E.fmtPct(st.chg1d, 2)}</div>
            </div>
          </div>`;
        }).join('')}
      </div>`).join('');

    const el = document.getElementById('tvWatchList');
    el.innerHTML = html || '<div class="muted small" style="padding:14px">검색 결과가 없어요.</div>';
    el.querySelectorAll('[data-wt]').forEach(r => r.addEventListener('click', () => setTicker(r.dataset.wt)));
  }

  // ---------- 캔버스 오버레이 렌더링 ----------
  function frame() { if (!running) return; draw(); rafId = requestAnimationFrame(frame); }
  function start() { if (!running) { running = true; frame(); } }
  function stop() { running = false; if (rafId) cancelAnimationFrame(rafId); }

  function draw() {
    const dpr = window.devicePixelRatio || 1;
    const w = wrap.clientWidth, h = wrap.clientHeight;
    if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
      canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
      canvas.style.width = w + 'px'; canvas.style.height = h + 'px';
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    const ts = chart.timeScale(), paneW = ts.width(), paneH = h - ts.height();
    if (paneW <= 0 || paneH <= 0) return;

    const tc = themeColors();
    ctx.save();
    ctx.beginPath(); ctx.rect(0, 0, paneW, paneH); ctx.clip();
    const Xi = (i) => ts.logicalToCoordinate(i);
    const Xd = (d) => ts.logicalToCoordinate(E.idxForDate(d, curDates));
    const Y  = (p) => candle.priceToCoordinate(p);
    ctx.font = '12px Pretendard, Malgun Gothic, sans-serif';

    for (const l of tickerLines()) {
      const col = shapeColor(l);
      const sel = l.id === selectedId || l.id === highlightId;
      ctx.lineWidth = sel ? 2.6 : 2;
      ctx.strokeStyle = col; ctx.setLineDash([]);
      const lblTxt = E.shapeDescription(l);

      if (l.type === 'hline') {
        const y = Y(l.price); if (y === null) continue;
        // 드래그 중이거나 선택 중이면 캔버스에도 즉시 그려서 실시간 이동 표시
        if (sel || (dragDraft && dragDraft.id === l.id)) {
          ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(paneW, y); ctx.stroke();
        }
        const tag = (dragDraft && dragDraft.id === l.id) ? E.fmtPrice(ticker, l.price) : (lblTxt || E.roleShort(l.role));
        label(tag, 8, y - 6, col);
      } else if (l.type === 'trend' || l.type === 'ray') {
        const x1 = Xd(l.p1.time), y1 = Y(l.p1.price), x2 = Xd(l.p2.time), y2 = Y(l.p2.price);
        if ([x1, y1, x2, y2].some(v => v === null)) continue;
        let xe = x2, ye = y2;
        if ((l.type === 'ray' || l.extend) && x2 !== x1) { xe = paneW; ye = y1 + (y2 - y1) * (xe - x1) / (x2 - x1); }
        ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(xe, ye); ctx.stroke();
        if (lblTxt) label(lblTxt, x2 + 6, y2 - 8, col);
      } else if (l.type === 'channel' || l.type === 'channel2') {
        const g = channelGeom(l, Xd, Y, paneW);
        if (!g) continue;
        // 1단 채널 채움 및 경계선
        ctx.fillStyle = hexA(col, sel ? 0.18 : 0.12);
        ctx.beginPath(); ctx.moveTo(g.x1, g.y1); ctx.lineTo(g.xe, g.ye); ctx.lineTo(g.xe, g.yeb); ctx.lineTo(g.x1, g.y1b); ctx.closePath(); ctx.fill();
        ctx.beginPath(); ctx.moveTo(g.x1, g.y1); ctx.lineTo(g.xe, g.ye); ctx.moveTo(g.x1, g.y1b); ctx.lineTo(g.xe, g.yeb); ctx.stroke();
        // 1단 채널 중앙선 (로그 차트에서 픽셀 중앙 = 정확한 기하평균)
        ctx.setLineDash([4, 4]); ctx.globalAlpha = 0.55;
        ctx.beginPath(); ctx.moveTo(g.x1, (g.y1 + g.y1b) / 2); ctx.lineTo(g.xe, (g.ye + g.yeb) / 2); ctx.stroke();
        ctx.setLineDash([]); ctx.globalAlpha = 1;

        // 이중 평행 채널(channel2): 2단 채널을 위/아래로 동일 비율 이어붙임!
        if (l.type === 'channel2' && g.y1c !== undefined) {
          ctx.fillStyle = hexA(col, sel ? 0.12 : 0.06);
          ctx.beginPath(); ctx.moveTo(g.x1, g.y1b); ctx.lineTo(g.xe, g.yeb); ctx.lineTo(g.xe, g.yec); ctx.lineTo(g.x1, g.y1c); ctx.closePath(); ctx.fill();
          ctx.beginPath(); ctx.moveTo(g.x1, g.y1c); ctx.lineTo(g.xe, g.yec); ctx.stroke();
          ctx.setLineDash([4, 4]); ctx.globalAlpha = 0.5;
          ctx.beginPath(); ctx.moveTo(g.x1, (g.y1b + g.y1c) / 2); ctx.lineTo(g.xe, (g.yeb + g.yec) / 2); ctx.stroke();
          ctx.setLineDash([]); ctx.globalAlpha = 1;
        }
        const topLblY = l.type === 'channel2' && g.y2c !== undefined ? Math.min(g.y2, g.y2b, g.y2c) : Math.min(g.y2, g.y2b);
        if (lblTxt) label(lblTxt, g.x2 + 6, topLblY - 6, col);
      } else if (l.type === 'zone') {
        const x1 = Xd(l.t1), x2r = Xd(l.t2), yT = Y(Math.max(l.top, l.bottom)), yB = Y(Math.min(l.top, l.bottom));
        if ([x1, x2r, yT, yB].some(v => v === null)) continue;
        const x2 = l.extend ? paneW : x2r;
        ctx.fillStyle = hexA(col, sel ? 0.20 : 0.12);
        ctx.fillRect(x1, yT, x2 - x1, yB - yT);
        ctx.setLineDash([6, 4]); ctx.strokeRect(x1, yT, x2 - x1, yB - yT); ctx.setLineDash([]);
        if (lblTxt) label(lblTxt, x1 + 6, yT + 15, col);
      } else if (l.type === 'triangle' && Array.isArray(l.points) && l.points.length >= 3) {
        const pts = l.points.slice(0, 3).map(p => ({ x: Xd(p.time), y: Y(p.price) }));
        if (pts.some(p => p.x === null || p.y === null)) continue;
        ctx.fillStyle = hexA(col, sel ? 0.20 : 0.12);
        ctx.beginPath();
        ctx.moveTo(pts[0].x, pts[0].y); ctx.lineTo(pts[1].x, pts[1].y); ctx.lineTo(pts[2].x, pts[2].y);
        ctx.closePath(); ctx.fill(); ctx.stroke();
        pts.forEach(p => {
          ctx.beginPath(); ctx.arc(p.x, p.y, 3.2, 0, Math.PI * 2);
          ctx.fillStyle = col; ctx.fill();
        });
        if (lblTxt) {
          const cx = (pts[0].x + pts[1].x + pts[2].x) / 3;
          const topY = Math.min(pts[0].y, pts[1].y, pts[2].y);
          label(lblTxt, Math.max(8, cx - 40), topY - 8, col);
        }
      } else if (l.type === 'fib') {
        const x1 = Xd(l.p1.time), x2 = Xd(l.p2.time);
        if (x1 === null || x2 === null) continue;
        const lx = Math.min(x1, x2), rx = Math.max(x1, x2);
        for (const lv of FIB_LEVELS) {
          const pr = l.p2.price + (l.p1.price - l.p2.price) * lv;
          const y = Y(pr); if (y === null) continue;
          ctx.strokeStyle = lv === 0.618 || lv === 0.382 ? '#9A6B2F' : col;
          ctx.lineWidth = lv === 0 || lv === 1 || lv === 0.618 ? 1.6 : 1;
          ctx.beginPath(); ctx.moveTo(lx, y); ctx.lineTo(rx, y); ctx.stroke();
          ctx.fillStyle = ctx.strokeStyle;
          ctx.fillText(`${lv} (${E.fmtPrice(ticker, pr)})`, lx + 4, y - 3);
        }
      }

      // 선택된 도형에 트레이딩뷰 스타일 하얀 원형 조절점(핸들) 표시!
      if (l.id === selectedId) {
        for (const hd of getHandles(l)) {
          ctx.beginPath();
          ctx.arc(hd.x, hd.y, 5, 0, Math.PI * 2);
          ctx.fillStyle = tc.handleFill;
          ctx.fill();
          ctx.lineWidth = 2;
          ctx.strokeStyle = col;
          ctx.stroke();
        }
      }
    }

    // 구간 측정 박스
    const mb = measureBox || (tool === 'measure' && pending.length === 1 && hover ? { a: pending[0], b: hover } : null);
    if (mb) {
      const ax = Xi(mb.a.idx), ay = Y(mb.a.price), bx = Xi(mb.b.idx), by = Y(mb.b.price);
      if (![ax, ay, bx, by].some(v => v === null)) {
        const diff = mb.b.price - mb.a.price, pctV = (mb.b.price / mb.a.price - 1) * 100;
        const barsCnt = Math.abs(mb.b.idx - mb.a.idx);
        const col = diff >= 0 ? tc.up : tc.down;
        ctx.fillStyle = hexA(col, 0.12);
        ctx.fillRect(Math.min(ax, bx), Math.min(ay, by), Math.abs(bx - ax), Math.abs(by - ay));
        ctx.strokeStyle = col; ctx.lineWidth = 1.4;
        ctx.strokeRect(Math.min(ax, bx), Math.min(ay, by), Math.abs(bx - ax), Math.abs(by - ay));
        label(`${diff >= 0 ? '+' : ''}${E.fmtNum(diff, dec(ticker))} (${E.fmtPct(pctV, 2)}) · ${barsCnt}${tf === 'W' ? '주' : '거래일'}`, Math.min(ax, bx) + 6, Math.min(ay, by) - 6, col);
      }
    }

    // 새 도형 그리는 중 미리보기 (TradingView 시그니처 블루 #2962FF)
    if (hover && tool !== 'none' && tool !== 'measure') {
      ctx.strokeStyle = TV_BLUE; ctx.lineWidth = 2; ctx.setLineDash([5, 4]);
      const hx = Xi(hover.idx), hy = Y(hover.price);
      if (tool === 'hline' && hy !== null) { ctx.beginPath(); ctx.moveTo(0, hy); ctx.lineTo(paneW, hy); ctx.stroke(); }
      if (pending.length >= 1) {
        const a = pending[0], ax = Xi(a.idx), ay = Y(a.price);
        if (ax !== null && ay !== null && hx !== null && hy !== null) {
          if (pending.length === 1) {
            if (tool === 'trend' || tool === 'ray' || tool === 'channel' || tool === 'channel2' || tool === 'triangle') { ctx.beginPath(); ctx.moveTo(ax, ay); ctx.lineTo(hx, hy); ctx.stroke(); }
            if (tool === 'zone' || tool === 'fib') { ctx.fillStyle = hexA(TV_BLUE, 0.12); ctx.fillRect(ax, ay, hx - ax, hy - ay); ctx.strokeRect(ax, ay, hx - ax, hy - ay); }
          } else if (pending.length === 2 && tool === 'triangle') {
            const b = pending[1], bx = Xi(b.idx), by = Y(b.price);
            if (bx !== null && by !== null) {
              ctx.fillStyle = hexA(TV_BLUE, 0.12);
              ctx.beginPath(); ctx.moveTo(ax, ay); ctx.lineTo(bx, by); ctx.lineTo(hx, hy); ctx.closePath(); ctx.fill(); ctx.stroke();
              ctx.beginPath(); ctx.arc(bx, by, 4, 0, Math.PI * 2); ctx.fillStyle = TV_BLUE; ctx.fill();
            }
          } else if (pending.length === 2 && (tool === 'channel' || tool === 'channel2')) {
            const b = pending[1], bx = Xi(b.idx), by = Y(b.price);
            if (bx !== null && by !== null) {
              // 화면 Y축에서 직접 평행 이동 계산 → 로그/선형 모두 100% 정확한 실시간 미리보기!
              const baseYAtH = bx === ax ? by : ay + (by - ay) * (hx - ax) / (bx - ax);
              const dy = hy - baseYAtH;
              const ay2 = ay + dy, by2 = by + dy;
              ctx.fillStyle = hexA(TV_BLUE, 0.12);
              ctx.beginPath(); ctx.moveTo(ax, ay); ctx.lineTo(bx, by); ctx.lineTo(bx, by2); ctx.lineTo(ax, ay2); ctx.closePath(); ctx.fill();
              ctx.beginPath(); ctx.moveTo(ax, ay); ctx.lineTo(bx, by); ctx.moveTo(ax, ay2); ctx.lineTo(bx, by2); ctx.stroke();
              if (tool === 'channel2') {
                const ay3 = ay + dy * 2, by3 = by + dy * 2;
                ctx.fillStyle = hexA(TV_BLUE, 0.06);
                ctx.beginPath(); ctx.moveTo(ax, ay2); ctx.lineTo(bx, by2); ctx.lineTo(bx, by3); ctx.lineTo(ax, ay3); ctx.closePath(); ctx.fill();
                ctx.beginPath(); ctx.moveTo(ax, ay3); ctx.lineTo(bx, by3); ctx.stroke();
              }
            }
          }
          ctx.beginPath(); ctx.arc(ax, ay, 4, 0, Math.PI * 2); ctx.fillStyle = TV_BLUE; ctx.fill();
        }
      }
      ctx.setLineDash([]);
    }
    ctx.restore();
  }

  function label(text, x, y, col) {
    const tc = themeColors();
    const t = text.length > 32 ? text.slice(0, 31) + '…' : text;
    const w = ctx.measureText(t).width + 12;
    const yy = Math.max(18, y);
    ctx.fillStyle = tc.lblBg; ctx.fillRect(x - 2, yy - 13, w, 18);
    ctx.strokeStyle = tc.lblBd; ctx.lineWidth = 1; ctx.strokeRect(x - 2, yy - 13, w, 18);
    ctx.fillStyle = col; ctx.fillText(t, x + 4, yy);
  }

  // ---------- 가격축 라벨 + 서랍 목록 ----------
  function refresh() {
    priceLines.forEach(pl => candle.removePriceLine(pl)); priceLines = [];
    for (const l of api.getLines().filter(x => x.ticker === ticker)) {
      if (l.type !== 'hline') continue;
      priceLines.push(candle.createPriceLine({ price: l.price, color: shapeColor(l), lineWidth: 2, lineStyle: 0, axisLabelVisible: true, title: E.roleShort(l.role) }));
    }
    renderWatchlist();
    renderHeader();
    renderDrawer();
    syncFloatBar();
    flashSaved();
  }

  function renderDrawer() {
    const ls = api.getLines().filter(l => l.ticker === ticker);
    document.getElementById('wbLines').innerHTML = ls.length ? ls.map(l => {
      const j = E.judgeLine(l);
      let lv = '';
      if (l.type === 'hline') lv = E.fmtPrice(ticker, l.price);
      else if (l.type === 'trend' || l.type === 'ray') lv = '오늘 ' + E.fmtPrice(ticker, E.todayLevel(l));
      else if (l.type === 'zone') lv = `${E.fmtPrice(ticker, Math.min(l.top, l.bottom))}~${E.fmtPrice(ticker, Math.max(l.top, l.bottom))}`;
      else if (l.type === 'triangle' && j.upper_now != null) lv = `${E.fmtPrice(ticker, j.lower_now)}~${E.fmtPrice(ticker, j.upper_now)}`;
      else lv = U.TYPE_LABEL[l.type] || l.type;
      const desc = E.shapeDescription(l);
      return `<div class="wl ${l.id === selectedId ? 'is-sel' : ''}" data-id="${l.id}">
        <div class="wl-top">${U.roleTag(l.role)}${l.thesis_id ? `<span class="chip">${esc(l.thesis_id)}</span>` : ''}<span class="type">${U.TYPE_LABEL[l.type] || l.type}</span><span class="lv tnum">${lv}</span>
          <span class="wl-btns"><button class="btn xs" data-edit="${l.id}">수정</button> <button class="btn xs danger" data-del="${l.id}">삭제</button></span></div>
        <div class="wl-note">${esc(desc || '(설명 없음 — 수정 버튼으로 왜 그렸는지 적어 보세요)')}</div>
        ${l.whipsaw_rule ? `<div class="wl-rule muted small">규칙: ${esc(l.whipsaw_rule)}</div>` : ''}
        <div>${U.toneChip(j.status, j.tone)}</div>
      </div>`;
    }).join('') : '<p class="muted small">아직 이 종목에 그은 선이 없어요. 왼쪽 도구바에서 골라 차트 위에 그려 보세요!</p>';

    document.querySelectorAll('#wbLines .wl').forEach(el => {
      el.addEventListener('click', (e) => { if (!e.target.closest('button')) selectShape(el.dataset.id); });
      el.addEventListener('mouseenter', () => highlightId = el.dataset.id);
      el.addEventListener('mouseleave', () => highlightId = null);
    });
    document.querySelectorAll('[data-del]').forEach(b => b.addEventListener('click', () => deleteShape(b.dataset.del)));
    document.querySelectorAll('[data-edit]').forEach(b => b.addEventListener('click', () => {
      const l = findLine(b.dataset.edit); if (l) openDialog({ editId: l.id, draft: clone(l) });
    }));
  }

  // ---------- 상세 설정 다이얼로그 (더블클릭 / 상세 버튼) ----------
  function initDialog() {
    const dlg = document.getElementById('lineDlg');
    document.getElementById('dlgRoles').innerHTML = (E.ROLE_DEFS || []).map((r, i) =>
      `<label class="role-opt" style="--tc:${r.color}"><input type="radio" name="role" value="${r.id}" ${i === 0 ? 'checked' : ''}><span>${esc(r.label)}</span></label>`).join('');
    document.getElementById('dlgColors').innerHTML =
      COLORS.map((c, i) => `<label class="col-opt" title="${i === 0 ? 'TradingView 블루 (기본)' : c}"><input type="radio" name="color" value="${c}" ${i === 0 ? 'checked' : ''}><span style="background:${c}"></span></label>`).join('');
    populateThesisSelect(document.getElementById('dlgThesis'), '연결 없음 (일반 선)');

    const fillBtn = document.getElementById('dlgFillWhipsaw');
    if (fillBtn) {
      fillBtn.addEventListener('click', () => {
        document.getElementById('dlgWhipsaw').value =
          '장중 이탈 후 당일 복귀는 휩쏘, 2일 연속 종가 이탈 시 무효';
      });
    }

    document.getElementById('dlgCancel').addEventListener('click', () => dlg.close());
    document.getElementById('dlgDelete').addEventListener('click', () => {
      if (!dlgState?.editId) return;
      dlg.close();
      deleteShape(dlgState.editId);
    });
    document.getElementById('dlgForm').addEventListener('submit', (e) => {
      e.preventDefault();
      const role = dlg.querySelector('input[name=role]:checked')?.value || 'support';
      const color = dlg.querySelector('input[name=color]:checked')?.value || TV_BLUE;
      const description = (document.getElementById('dlgDescInput')?.value || '').trim();
      const note = description.slice(0, 80);
      const thesis_id = (document.getElementById('dlgThesis')?.value || '').trim();
      const whipsaw_rule = (document.getElementById('dlgWhipsaw')?.value || '').trim();
      const d = { ...dlgState.draft, role, color, description, note, thesis_id, whipsaw_rule };
      if (d.type === 'hline') {
        const v = parseFloat(document.getElementById('dlgPrice').value);
        if (!isNaN(v)) d.price = roundP(d.ticker, v);
      }
      dlg.close();
      if (dlgState.editId) updateShape(dlgState.editId, d);
      else createShape(d);
    });
  }

  function openDialog(state) {
    dlgState = state;
    const d = state.draft;
    const dlg = document.getElementById('lineDlg');
    document.getElementById('dlgTitle').textContent = `${state.editId ? '도형 상세 편집' : '새 ' + (U.TYPE_LABEL[d.type] || d.type)} · ${d.ticker}`;
    let desc = '';
    if (d.type === 'trend' || d.type === 'ray' || d.type === 'channel' || d.type === 'channel2' || d.type === 'fib') desc = `${d.p1.time} ${E.fmtPrice(d.ticker, d.p1.price)} → ${d.p2.time} ${E.fmtPrice(d.ticker, d.p2.price)}`;
    if (d.type === 'zone') desc = `${d.t1} ~ ${d.t2} · ${E.fmtPrice(d.ticker, d.bottom)} ~ ${E.fmtPrice(d.ticker, d.top)}`;
    if (d.type === 'triangle' && Array.isArray(d.points)) desc = d.points.map((p, i) => `P${i + 1}(${p.time} ${E.fmtPrice(d.ticker, p.price)})`).join(' → ');
    document.getElementById('dlgDesc').textContent = desc;
    document.getElementById('dlgPriceRow').style.display = d.type === 'hline' ? '' : 'none';
    if (d.type === 'hline') document.getElementById('dlgPrice').value = d.price;
    const descEl = document.getElementById('dlgDescInput');
    if (descEl) descEl.value = E.shapeDescription(d);
    const thSel = document.getElementById('dlgThesis');
    if (thSel) {
      populateThesisSelect(thSel, '연결 없음 (일반 선)');
      thSel.value = d.thesis_id || '';
    }
    const whEl = document.getElementById('dlgWhipsaw');
    if (whEl) whEl.value = d.whipsaw_rule || '';
    document.getElementById('dlgDelete').style.display = state.editId ? '' : 'none';
    const role = E.normalizeRole(d.role || (d.type === 'triangle' ? 'convergence' : d.type === 'zone' ? 'liquidity_fvg' : 'support'));
    dlg.querySelectorAll('input[name=role]').forEach(r => r.checked = r.value === role);
    const col = (d.color || TV_BLUE).toUpperCase();
    let matchedCol = false;
    dlg.querySelectorAll('input[name=color]').forEach(r => {
      const ok = r.value.toUpperCase() === col;
      r.checked = ok;
      if (ok) matchedCol = true;
    });
    if (!matchedCol) {
      const firstCol = dlg.querySelector('input[name=color]');
      if (firstCol) firstCol.checked = true;
    }
    dlg.showModal();
    setTimeout(() => descEl?.focus(), 50);
  }

  function exportLines() {
    const blob = new Blob([JSON.stringify({ version: 2, updated_at: new Date().toISOString(), lines: api.getLines() }, null, 2)], { type: 'application/json' });
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'lines.json'; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  function importLines(e) {
    const f = e.target.files[0]; if (!f) return;
    const rd = new FileReader();
    rd.onload = () => {
      try {
        const j = JSON.parse(rd.result);
        if (!Array.isArray(j.lines)) throw new Error('lines 배열이 없어요');
        if (confirm(`선 ${j.lines.length}개를 불러올까요? 지금 선은 덮어써져요.`)) { pushUndo(); selectShape(null); api.saveLines(j.lines); }
      } catch (err) { alert('파일을 읽지 못했어요: ' + err.message); }
      e.target.value = '';
    };
    rd.readAsText(f);
  }

  window.CR_CHART = { init, setTicker, refresh, applyTheme, start, stop, get ready() { return !!chart; } };
})();
