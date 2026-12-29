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

  let api, chart, candle, volSeries, ma20s, ma50s, ma100s, ma200s, bbUpperS, bbBasisS, bbLowerS, wrap, canvas, ctx;
  let ticker = S.UNIVERSE['PANW'] ? 'PANW' : 'NVDA', tf = 'D', tool = 'none';
  let logMode = true, showMA = true, showSwing = true, magnet = true;
  let curBars = [], curDates = [], maMaps = { 20: {}, 50: {}, 100: {}, 200: {} };
  let pending = [], hover = null, measureBox = null;
  let selectedId = null, selectedIds = new Set(), highlightId = null, hoverShapeId = null;
  let ctxToastTimer = null;
  let drag = null, dragDraft = null, lastTap = { id: null, t: 0 };
  let priceLines = [], rafId = null, running = false, dlgState = null, pairDlgState = null;
  let undoStack = [], searchQuery = '', drawerTab = 'all';
  const KEY_DISMISSED_GS = 'cr_dismissed_group_sug_v1';

  function getDismissedGroupSugs() {
    try { return new Set(JSON.parse(localStorage.getItem(KEY_DISMISSED_GS) || '[]')); } catch { return new Set(); }
  }
  function dismissGroupSug(key) {
    const s = getDismissedGroupSugs();
    s.add(key);
    try { localStorage.setItem(KEY_DISMISSED_GS, JSON.stringify([...s])); } catch (_) {}
  }
  function groupSugKey(g) {
    return `${g.ticker}:${(g.member_ids || []).slice().sort().join('+')}`;
  }
  function getOpenGroupSuggestions(allLines) {
    const raw = S.LINE_GROUP_SUGGESTIONS || [];
    if (!Array.isArray(raw) || !raw.length) return [];
    const dismissed = getDismissedGroupSugs();
    const byId = Object.fromEntries((allLines || []).map(l => [l.id, l]));
    return raw.filter(g => {
      if (!Array.isArray(g.member_ids) || g.member_ids.length !== 2) return false;
      if (dismissed.has(groupSugKey(g))) return false;
      const [a, b] = g.member_ids.map(id => byId[id]);
      if (!a || !b) return false;
      if (a.group_id && a.group_id === b.group_id) return false;
      return true;
    });
  }

  // ---------- 4년치 지연 로딩 캐시 (작업대 전용 · 최초 1회 fetch) ----------
  const WB_4Y_URL = 'data/workbench_bars_4y.json?v=' + Date.now();
  const wb4yCache = {};
  const wb4yDatesCache = {};
  let wb4yState = 'idle'; // 'idle' | 'loading' | 'ready' | 'failed'
  const wbWeeklyCache = {};

  function get4yDates(sym) {
    const k = E.resolveSymbol(sym);
    return wb4yDatesCache[k] || null;
  }

  function getDailyBars(sym) {
    const k = E.resolveSymbol(sym);
    if (wb4yCache[k] && wb4yCache[k].length) return wb4yCache[k];
    return S.BARS[k] || [];
  }

  function getWorkbenchWeeklyBars(sym) {
    const k = E.resolveSymbol(sym);
    const daily = getDailyBars(k);
    const verKey = `${k}_${daily.length}_${daily.length ? daily[daily.length - 1].time : ''}`;
    if (wbWeeklyCache[verKey]) return wbWeeklyCache[verKey];
    const out = [];
    let cur = null, curWk = null;
    for (const b of daily) {
      const dt = new Date(b.time + 'T00:00:00Z');
      const day = dt.getUTCDay();
      const mon = new Date(dt);
      mon.setUTCDate(dt.getUTCDate() - ((day + 6) % 7));
      const wk = mon.toISOString().slice(0, 10);
      if (wk !== curWk) {
        if (cur) out.push(cur);
        curWk = wk;
        cur = { time: b.time, open: b.open, high: b.high, low: b.low, close: b.close, volume: b.volume || 0 };
      } else {
        cur.time = b.time;
        if (b.high > cur.high) cur.high = b.high;
        if (b.low < cur.low) cur.low = b.low;
        cur.close = b.close;
        cur.volume += (b.volume || 0);
      }
    }
    if (cur) out.push(cur);
    wbWeeklyCache[verKey] = out;
    return out;
  }

  const wb4yReadyCbs = [];
  function ensure4yBars(onReady) {
    if (typeof onReady === 'function') {
      if (wb4yState === 'ready') { try { onReady(); } catch (_) {} }
      else wb4yReadyCbs.push(onReady);
    }
    if (wb4yState !== 'idle') return;
    wb4yState = 'loading';
    fetch(WB_4Y_URL)
      .then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then(data => {
        if (!data || typeof data !== 'object') throw new Error('Invalid 4y JSON');
        for (const [sym, rows] of Object.entries(data)) {
          if (!Array.isArray(rows) || !rows.length) continue;
          const mapped = rows.map(r => ({
            time: String(r[0]),
            open: +r[1], high: +r[2], low: +r[3], close: +r[4],
            volume: r[5] != null ? +r[5] : 0,
          }));
          wb4yCache[sym] = mapped;
          wb4yDatesCache[sym] = mapped.map(b => b.time);
        }
        wb4yState = 'ready';
        while (wb4yReadyCbs.length) {
          const cb = wb4yReadyCbs.shift();
          try { cb(); } catch (_) {}
        }
        if (chart && ticker) {
          loadSeries();
          rebuildPriceLines();
          renderWatchlist();
          renderMiniVerdict();
          renderDrawer();
          syncFloatBar();
          draw();
        }
      })
      .catch(() => { wb4yState = 'failed'; wb4yReadyCbs.length = 0; });
  }

  // 4년치·1년치 일봉/주봉 공용 날짜 ↔ 논리 인덱스 변환 (차트 좌측 경계 이전·휴장일·미래 연장선 100% 정합)
  function parseUtcMs(dateStr) {
    if (!dateStr) return NaN;
    const p = String(dateStr).slice(0, 10).split('-');
    if (p.length !== 3) return NaN;
    return Date.UTC(+p[0], +p[1] - 1, +p[2]);
  }
  function addWeekdaysLocal(dateStr, n) {
    const d = new Date(dateStr + 'T00:00:00Z');
    let k = 0;
    while (k < n) { d.setUTCDate(d.getUTCDate() + 1); const w = d.getUTCDay(); if (w !== 0 && w !== 6) k++; }
    return d.toISOString().slice(0, 10);
  }
  function countWeekdaysBetween(startStr, endStr) {
    const sMs = parseUtcMs(startStr), eMs = parseUtcMs(endStr);
    if (!isFinite(sMs) || !isFinite(eMs) || eMs <= sMs) return 0;
    const totalDays = Math.round((eMs - sMs) / 86400000);
    const fullWeeks = Math.floor(totalDays / 7);
    const rem = totalDays % 7;
    const startDow = new Date(sMs).getUTCDay();
    let extra = 0;
    for (let i = 1; i <= rem; i++) {
      const dow = (startDow + i) % 7;
      if (dow !== 0 && dow !== 6) extra++;
    }
    return fullWeeks * 5 + extra;
  }
  function interpInSortedDates(d, dates) {
    let lo = 0, hi = dates.length - 1;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (dates[mid] < d) lo = mid + 1; else hi = mid;
    }
    if (dates[lo] === d || lo === 0) return lo;
    const t0 = parseUtcMs(dates[lo - 1]), t1 = parseUtcMs(dates[lo]), td = parseUtcMs(d);
    if (isFinite(t0) && isFinite(t1) && isFinite(td) && t1 > t0) {
      return (lo - 1) + Math.max(0, Math.min(1, (td - t0) / (t1 - t0)));
    }
    return lo;
  }
  function dateToLogical(date, dates, isWeekly = false, sym = '') {
    if (!dates || !dates.length) return 0;
    const d = normalizeTimeVal(date);
    if (!d) return 0;
    const first = dates[0], last = dates[dates.length - 1];
    // 1) 차트 좌측 경계 이전(예: 4년 작업대에서 그린 1년 이전 시작점) → 음수 논리 인덱스로 정확한 기울기 유지
    if (d < first) {
      if (!isWeekly && sym) {
        const full = get4yDates(sym);
        if (full && full.length && full[0] <= first) {
          const iFirst = interpInSortedDates(first, full);
          if (d >= full[0]) {
            return interpInSortedDates(d, full) - iFirst;
          }
          const bdExtra = countWeekdaysBetween(d, full[0]);
          return -iFirst - (bdExtra <= 15 ? bdExtra : bdExtra * (252 / 261));
        }
      }
      if (isWeekly) {
        const diffDays = (parseUtcMs(d) - parseUtcMs(first)) / 86400000;
        return isFinite(diffDays) ? diffDays / 7 : 0;
      }
      const bd = countWeekdaysBetween(d, first);
      return -(bd <= 15 ? bd : bd * (252 / 261));
    }
    // 2) 차트 우측 경계 이후(미래 연장선·삼각형 꼭짓점)
    if (d > last) {
      if (isWeekly) {
        const diffDays = (parseUtcMs(d) - parseUtcMs(last)) / 86400000;
        return dates.length - 1 + (isFinite(diffDays) ? diffDays / 7 : 0);
      }
      return dates.length - 1 + countWeekdaysBetween(last, d);
    }
    // 3) 차트 범위 내 (정확 일치 또는 휴장일 선형 보간)
    return interpInSortedDates(d, dates);
  }
  function idxForCurDate(date) {
    return dateToLogical(date, curDates, tf === 'W', ticker);
  }
  function dateForCurIdx(i) {
    i = Math.round(i);
    if (!curDates.length) return S.END || '';
    if (i < 0) {
      if (tf === 'W') {
        const d = new Date(curDates[0] + 'T00:00:00Z');
        d.setUTCDate(d.getUTCDate() + i * 7);
        return d.toISOString().slice(0, 10);
      }
      const d = new Date(curDates[0] + 'T00:00:00Z');
      let k = 0, need = -i;
      while (k < need) { d.setUTCDate(d.getUTCDate() - 1); const w = d.getUTCDay(); if (w !== 0 && w !== 6) k++; }
      return d.toISOString().slice(0, 10);
    }
    if (i < curDates.length) return curDates[i];
    if (tf === 'W') {
      const d = new Date(curDates[curDates.length - 1] + 'T00:00:00Z');
      d.setUTCDate(d.getUTCDate() + (i - (curDates.length - 1)) * 7);
      return d.toISOString().slice(0, 10);
    }
    return addWeekdaysLocal(curDates[curDates.length - 1], i - (curDates.length - 1));
  }

  // ---------- [차트 작업대] 전용 보조지표 5종 상태 & 계산 ----------
  const KEY_IND = 'cr_wb_indicators_v1';
  const KEY_IND_FOLD = 'cr_wb_ind_fold_v1';
  const KEY_WL_COLLAPSED = 'cr_wb_wl_collapsed_v1';
  const KEY_OSC_RATIO = 'cr_wb_osc_ratio_v1';
  const KEY_WL_WIDTH = 'cr_wb_wl_width_v1';
  const KEY_MV_HEIGHT = 'cr_wb_mv_height_v1';
  const KEY_MV_COLLAPSED = 'cr_wb_mv_collapsed_v1';
  const KEY_SHOW_LABELS = 'cr_wb_show_labels_v1';
  const KEY_DELETED_LINES = 'curve_deleted_line_ids';
  const KEY_DELETED_LINES_OLD = 'cr_deleted_line_ids_v1';
  let mvHeight = (() => {
    const v = parseInt(localStorage.getItem(KEY_MV_HEIGHT) || '', 10);
    return (!isNaN(v) && v >= 100 && v <= 560) ? v : 210;
  })();
  let mvCollapsed = localStorage.getItem(KEY_MV_COLLAPSED) === '1';
  let showLabels = localStorage.getItem(KEY_SHOW_LABELS) !== '0';

  // v1 이관(D/draw.json) 시절 좀비 선 핀셋 제거 목록 (최근 브라우저에서 사용자가 직접 그린 선은 100% 보존)
  const PURGE_LEGACY_LINE_IDS = [
    'leg_04fhwby', 'leg_137cwtf', 'leg_1xa72cv', 'leg_2wvqgep', 'leg_47owwex',
    'leg_5munbl3', 'leg_6ojiapw', 'leg_77kmq16', 'leg_87f22ll', 'leg_9crbdu3',
    'leg_9lwp8qg', 'leg_9v8hqvu', 'leg_amcwy8a', 'leg_b5zm24k', 'leg_e3svvsw',
    'leg_fizz8o9', 'leg_fkx1le7', 'leg_fqcp09s', 'leg_frf1l6v', 'leg_gkgdu82',
    'leg_gzg57zs', 'leg_hefrqrb', 'leg_i4jf7i0', 'leg_ihvzigt', 'leg_iyyhlsp',
    'leg_jjr6zoa', 'leg_keg8z7v', 'leg_kxxkoui', 'leg_lzst0bi', 'leg_moywrxy',
    'leg_mpsw5qx', 'leg_oc48i12', 'leg_of2uo0r', 'leg_oj8rnqo', 'leg_oy4nwvp',
    'leg_ptqi12z', 'leg_qsjwglf', 'leg_spt6urz', 'leg_tys0d5n', 'leg_vc3uny5',
    'leg_xl3yifh', 'leg_xrqre53', 'leg_xxzsp0j', 'leg_yzxehr2', 'leg_zv2lfra',
    'nq_moywrxy',
  ];
  const PURGE_LEGACY_SET = new Set(PURGE_LEGACY_LINE_IDS);

  // app.js가 localStorage를 읽기 직전에 실행되어 좀비 이관 선 ID만 핀셋 청소 (사용자 최근 작도는 절대 건드리지 않음)
  (function purgeLegacyLocalStorageEarly() {
    try {
      const raw = localStorage.getItem('cr_lines_v2_mig');
      if (!raw) return;
      const parsed = JSON.parse(raw);
      if (!parsed || !Array.isArray(parsed.lines)) return;
      const cleaned = parsed.lines.filter(l => {
        if (!l || typeof l !== 'object') return false;
        const lid = String(l.id || '');
        if (PURGE_LEGACY_SET.has(lid)) return false;
        if (l.migrated === true && !String(l.description || '').trim()) return false;
        return true;
      });
      if (cleaned.length !== parsed.lines.length) {
        parsed.lines = cleaned;
        parsed.updated_at = new Date().toISOString();
        localStorage.setItem('cr_lines_v2_mig', JSON.stringify(parsed));
      }
    } catch (_) {}
  })();

  let userOscRatio = (() => {
    const v = parseFloat(localStorage.getItem(KEY_OSC_RATIO) || '');
    return (!isNaN(v) && v >= 0.15 && v <= 0.65) ? v : null;
  })();
  let wlWidth = (() => {
    const v = parseInt(localStorage.getItem(KEY_WL_WIDTH) || '', 10);
    return (!isNaN(v) && v >= 220 && v <= 520) ? v : 292;
  })();

  // 옛 도형 스키마(box/rect/line/trendline · Unix초 · 색상 누락) 완벽 정규화
  const LEGACY_TYPE_MAP = { box: 'zone', rect: 'zone', rectangle: 'zone', fvg: 'zone', line: 'hline', horizontal: 'hline', trendline: 'trend' };
  function normalizeTimeVal(v) {
    if (v === null || v === undefined) return '';
    if (typeof v === 'number' && isFinite(v)) {
      const ms = v > 1e12 ? v : v * 1000;
      return new Date(ms).toISOString().slice(0, 10);
    }
    const s = String(v).trim();
    if (/^\d{9,13}$/.test(s)) {
      const num = Number(s);
      return new Date(num > 1e12 ? num : num * 1000).toISOString().slice(0, 10);
    }
    return s.slice(0, 10);
  }
  function normalizeLine(raw) {
    if (!raw || typeof raw !== 'object') return null;
    const l = { ...raw };
    l.ticker = E.resolveSymbol(l.ticker);
    const tLow = String(l.type || '').toLowerCase();
    l.type = LEGACY_TYPE_MAP[tLow] || tLow || 'hline';
    l.color = l.color || (l.type === 'fibext' ? FIB_EXT_GRAY : TV_BLUE);
    if (l.p1 && typeof l.p1 === 'object') l.p1 = { ...l.p1, time: normalizeTimeVal(l.p1.time), price: Number(l.p1.price) };
    if (l.p2 && typeof l.p2 === 'object') l.p2 = { ...l.p2, time: normalizeTimeVal(l.p2.time), price: Number(l.p2.price) };
    if (l.p3 && typeof l.p3 === 'object') l.p3 = { ...l.p3, time: normalizeTimeVal(l.p3.time), price: Number(l.p3.price) };
    if (l.t1 !== undefined) l.t1 = normalizeTimeVal(l.t1);
    if (l.t2 !== undefined) l.t2 = normalizeTimeVal(l.t2);
    if (l.type === 'zone') {
      if (l.t1 === undefined && l.p1) l.t1 = l.p1.time;
      if (l.t2 === undefined && l.p2) l.t2 = l.p2.time;
      if (l.top === undefined && l.p1 && l.p2) l.top = Math.max(l.p1.price, l.p2.price);
      if (l.bottom === undefined && l.p1 && l.p2) l.bottom = Math.min(l.p1.price, l.p2.price);
    }
    if (Array.isArray(l.points)) {
      l.points = l.points.map(pt => ({ time: normalizeTimeVal(pt.time), price: Number(pt.price) }));
    }
    return l;
  }

  // id 기준 안전한 localStorage 병합 + 좀비 이관 선 핀셋 제거 + 삭제 영구 기억(curve_deleted_line_ids)
  function loadDeletedIds() {
    const out = new Set();
    try {
      const cur = JSON.parse(localStorage.getItem(KEY_DELETED_LINES) || '[]');
      if (Array.isArray(cur)) cur.forEach(id => out.add(String(id)));
      const old = JSON.parse(localStorage.getItem(KEY_DELETED_LINES_OLD) || '[]');
      if (Array.isArray(old) && old.length) {
        old.forEach(id => out.add(String(id)));
        localStorage.setItem(KEY_DELETED_LINES, JSON.stringify([...out]));
        localStorage.removeItem(KEY_DELETED_LINES_OLD);
      }
    } catch (_) {}
    return out;
  }
  function markDeletedIds(ids) {
    const list = Array.isArray(ids) ? ids : [ids];
    if (!list.length) return;
    const s = loadDeletedIds();
    list.forEach(id => { if (id) s.add(String(id)); });
    try { localStorage.setItem(KEY_DELETED_LINES, JSON.stringify([...s].slice(-400))); } catch (_) {}
  }
  function markDeletedId(id) { markDeletedIds([id]); }

  function mergeDefaultLinesSafely() {
    const rawExisting = (api.getLines() || []).map(normalizeLine).filter(Boolean);
    const deleted = loadDeletedIds();
    let changed = false;

    // 1) localStorage에 남아있던 옛 이관 선(PURGE_LEGACY_SET) 핀셋 제거 (최근 사용자 선은 100% 보존)
    const existing = rawExisting.filter(l => {
      const lid = String(l.id || '');
      const isZombie = PURGE_LEGACY_SET.has(lid) || (l.migrated === true && !String(l.description || '').trim());
      if (isZombie) { changed = true; return false; }
      return true;
    });

    // 2) sample_bundle.js의 기본 선 중 삭제 기억(curve_deleted_line_ids)·좀비 목록에 없는 항목만 안전 병합
    //    (기기 간 동기화가 켜져 있으면 저장소가 정본 — 기본 선을 끼워 넣지 않아요. 다른 기기에서 지운 선이 되살아나지 않게)
    const syncOn = !!(window.CR_SYNC && window.CR_SYNC.isEnabled());
    const defs = syncOn ? [] : ((S.DEFAULT_LINES && Array.isArray(S.DEFAULT_LINES.lines)) ? S.DEFAULT_LINES.lines : []).map(normalizeLine).filter(Boolean);
    const byId = new Set(existing.map(l => l.id).filter(Boolean));
    for (const dl of defs) {
      const lid = String(dl.id || '');
      if (!lid || byId.has(lid) || deleted.has(lid) || PURGE_LEGACY_SET.has(lid)) continue;
      existing.push(clone(dl));
      byId.add(lid);
      changed = true;
    }

    if (changed) {
      try {
        localStorage.setItem('cr_lines_v2_mig', JSON.stringify({ version: 2, updated_at: new Date().toISOString(), lines: existing }));
      } catch (_) {}
      const curArr = api.getLines();
      if (Array.isArray(curArr)) {
        curArr.length = 0;
        existing.forEach(x => curArr.push(x));
      }
    }
  }
  const IND_DEFS = [
    { id: 'stoch5',  label: 'Stoch (5,3,3)',    kind: 'stoch', n: 5,  sk: 3,  sd: 3,  defaultOn: true },
    { id: 'stoch10', label: 'Stoch (10,6,6)',   kind: 'stoch', n: 10, sk: 6,  sd: 6,  defaultOn: true },
    { id: 'stoch20', label: 'Stoch (20,12,12)', kind: 'stoch', n: 20, sk: 12, sd: 12, defaultOn: true },
    { id: 'rsi14',   label: 'RSI (14)',         kind: 'rsi',   n: 14, defaultOn: false },
    { id: 'bb20',    label: 'BB (20,2)',        kind: 'bb',    n: 20, mult: 2, defaultOn: false },
  ];
  const OSC_IDS = ['stoch5', 'stoch10', 'stoch20', 'rsi14'];

  function loadIndState() {
    const def = Object.fromEntries(IND_DEFS.map(d => [d.id, d.defaultOn]));
    try {
      const raw = JSON.parse(localStorage.getItem(KEY_IND) || 'null');
      if (raw && typeof raw === 'object') {
        for (const d of IND_DEFS) if (typeof raw[d.id] === 'boolean') def[d.id] = raw[d.id];
      }
    } catch (_) {}
    return def;
  }
  let indState = loadIndState();
  let indCollapsed = localStorage.getItem(KEY_IND_FOLD) === '1';
  let wlCollapsed = (() => { try { return JSON.parse(localStorage.getItem(KEY_WL_COLLAPSED) || '{}') || {}; } catch { return {}; } })();
  let visibleWatchTickers = [];

  const oscPanes = {}; // id -> { el, lblEl, chart, kSeries, dSeries, bandHi, bandLo, guideHi, guideLo, guideMid }
  let indMaps = { stoch5: {}, stoch10: {}, stoch20: {}, rsi14: {}, bb20: {} };
  let bbSeriesData = []; // [{time, upper, basis, lower}]
  let syncingRange = false, syncingCross = false;
  let lastHoverBar = null;

  function saveIndState() {
    try { localStorage.setItem(KEY_IND, JSON.stringify(indState)); } catch (_) {}
  }

  function calcSMA(vals, period) {
    const out = new Array(vals.length).fill(null);
    let sum = 0, cnt = 0;
    for (let i = 0; i < vals.length; i++) {
      if (vals[i] !== null && !isNaN(vals[i])) { sum += vals[i]; cnt++; }
      if (i >= period) {
        const prev = vals[i - period];
        if (prev !== null && !isNaN(prev)) { sum -= prev; cnt--; }
      }
      if (i + 1 >= period && cnt === period) out[i] = sum / period;
    }
    return out;
  }

  function calcStochSlow(bars, period, smoothK, smoothD) {
    const n = bars.length;
    const fastK = new Array(n).fill(null);
    for (let i = period - 1; i < n; i++) {
      let hh = -Infinity, ll = Infinity;
      for (let j = i - period + 1; j <= i; j++) {
        if (bars[j].high > hh) hh = bars[j].high;
        if (bars[j].low < ll) ll = bars[j].low;
      }
      const den = hh - ll;
      fastK[i] = den > 0 ? ((bars[i].close - ll) / den) * 100 : 50;
    }
    const slowK = calcSMA(fastK, smoothK);
    const slowD = calcSMA(slowK, smoothD);
    const kArr = [], dArr = [], map = {};
    for (let i = 0; i < n; i++) {
      const t = bars[i].time;
      const kv = slowK[i] !== null ? +slowK[i].toFixed(2) : null;
      const dv = slowD[i] !== null ? +slowD[i].toFixed(2) : null;
      if (kv !== null) kArr.push({ time: t, value: kv });
      if (dv !== null) dArr.push({ time: t, value: dv });
      if (kv !== null || dv !== null) map[t] = { k: kv, d: dv };
    }
    return { kArr, dArr, map };
  }

  // 트레이딩뷰 ta.rsi(close, 14)와 동일한 Wilder's RMA
  function calcRSI(bars, period = 14) {
    const n = bars.length;
    const arr = [], map = {};
    if (n <= period) return { arr, map };
    let sumG = 0, sumL = 0;
    for (let i = 1; i <= period; i++) {
      const diff = bars[i].close - bars[i - 1].close;
      if (diff > 0) sumG += diff; else sumL += -diff;
    }
    let avgG = sumG / period;
    let avgL = sumL / period;
    const pushAt = (i, ag, al) => {
      const rsi = al === 0 ? (ag === 0 ? 50 : 100) : 100 - 100 / (1 + ag / al);
      const val = +rsi.toFixed(2);
      arr.push({ time: bars[i].time, value: val });
      map[bars[i].time] = val;
    };
    pushAt(period, avgG, avgL);
    for (let i = period + 1; i < n; i++) {
      const diff = bars[i].close - bars[i - 1].close;
      const g = diff > 0 ? diff : 0;
      const l = diff < 0 ? -diff : 0;
      avgG = (avgG * (period - 1) + g) / period;
      avgL = (avgL * (period - 1) + l) / period;
      pushAt(i, avgG, avgL);
    }
    return { arr, map };
  }

  // 트레이딩뷰 ta.bb(close, 20, 2)와 동일한 SMA(20) ± 2 * Population StdDev(20)
  function calcBB(bars, period = 20, mult = 2) {
    const n = bars.length;
    const upper = [], basis = [], lower = [], rows = [], map = {};
    for (let i = period - 1; i < n; i++) {
      let sum = 0;
      for (let j = i - period + 1; j <= i; j++) sum += bars[j].close;
      const mean = sum / period;
      let sq = 0;
      for (let j = i - period + 1; j <= i; j++) {
        const d = bars[j].close - mean;
        sq += d * d;
      }
      const sd = Math.sqrt(sq / period);
      const t = bars[i].time;
      const u = mean + mult * sd, b = mean, l = mean - mult * sd;
      upper.push({ time: t, value: u });
      basis.push({ time: t, value: b });
      lower.push({ time: t, value: l });
      rows.push({ time: t, upper: u, basis: b, lower: l });
      map[t] = { upper: u, basis: b, lower: l };
    }
    return { upper, basis, lower, rows, map };
  }

  const TV_BLUE = E.TV_BLUE || '#2962FF';
  const FIB_EXT_GRAY = '#9B9A94';
  const COLORS = [TV_BLUE, FIB_EXT_GRAY, '#1E3A5F', '#1D6F42', '#991B1B', '#9A6B2F', '#6B6B66', '#8B5FD6', '#191918'];
  const FIB_LEVELS = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1];
  const FIB_EXT_LEVELS = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1, 1.272, 1.618, 2, 2.618];
  const fibExtPrice = (p1p, p2p, p3p, lv, isLog) => {
    if (isLog && p1p > 0 && p2p > 0 && p3p > 0) return p3p * Math.pow(p2p / p1p, lv);
    return p3p + (p2p - p1p) * lv;
  };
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
    fibext: '추세기반 피보나치 확장 1/3: 추세 시작점(1번 점)을 클릭하세요. (총 3클릭 · Esc 취소)',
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
  const tickerLines = () => (api.getLines() || [])
    .map(normalizeLine)
    .filter(l => l && l.ticker === ticker)
    .map(l => (dragDraft && dragDraft.id === l.id ? normalizeLine(dragDraft) : l));
  const findLine = (id) => {
    const found = (api.getLines() || []).find(l => l.id === id);
    return found ? normalizeLine(found) : null;
  };
  const shapeColor = (l) => l.color || (l.type === 'fibext' ? FIB_EXT_GRAY : TV_BLUE);

  // 핵심 수정: 메인 차트 timeScale.visible=false일 때 LWC v4가 ts.width()=0을 반환하는 버그 원천 차단!
  function getPaneDims() {
    const w = wrap ? wrap.clientWidth : 0;
    const h = wrap ? wrap.clientHeight : 0;
    const ts = chart ? chart.timeScale() : null;
    const tsW = ts ? ts.width() : 0;
    const tsH = ts ? ts.height() : 0;
    const rpsW = chart?.priceScale?.('right')?.width?.() || 72;
    const paneW = tsW > 0 ? tsW : Math.max(0, w - rpsW);
    const paneH = Math.max(0, h - tsH);
    return { w, h, paneW, paneH, ts };
  }

  function rebuildPriceLines() {
    if (!candle) return;
    priceLines.forEach(pl => { try { candle.removePriceLine(pl); } catch (_) {} });
    priceLines = [];
    for (const l of tickerLines()) {
      if (l.type !== 'hline') continue;
      const col = shapeColor(l);
      const isAct = selectedIds.has(l.id) || l.id === selectedId || l.id === highlightId || l.id === hoverShapeId;
      priceLines.push(candle.createPriceLine({
        price: Number(l.price),
        color: isAct ? col : hexA(col, 0.6),
        lineWidth: isAct ? 2 : 1,
        lineStyle: 0,
        axisLabelVisible: true,
        title: showLabels ? E.lineChartLabel(l) : '',
      }));
    }
  }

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
    for (const oid of OSC_IDS) {
      const p = oscPanes[oid];
      if (!p) continue;
      p.chart.applyOptions({
        layout: { background: { type: 'solid', color: c.bg }, textColor: c.text },
        grid: { vertLines: { color: c.grid }, horzLines: { color: c.grid } },
        rightPriceScale: { borderColor: c.border },
        timeScale: { borderColor: c.border },
        crosshair: { vertLine: { color: c.cross }, horzLine: { color: c.cross } },
      });
      p.bandLo?.applyOptions({ topColor: c.bg, bottomColor: c.bg });
    }
    if (curBars.length) {
      volSeries.setData(curBars.map(b => ({ time: b.time, value: b.volume, color: b.close >= b.open ? c.volUp : c.volDn })));
      updateOhlcBar(lastHoverBar || curBars[curBars.length - 1]);
    }
  }

  // ---------- 하단 초슬림 오실레이터 생성 · 동기화 · 높이 제한 ----------
  function initOscillators() {
    const c = themeColors();
    for (const oid of OSC_IDS) {
      const def = IND_DEFS.find(d => d.id === oid);
      const paneEl = document.getElementById('oscPane-' + oid);
      const chartEl = document.getElementById('oscChart-' + oid);
      const lblEl = document.getElementById('oscLbl-' + oid);
      if (!paneEl || !chartEl) continue;

      const oc = LWC.createChart(chartEl, {
        autoSize: true,
        layout: { background: { type: 'solid', color: c.bg }, textColor: c.text, attributionLogo: false, fontFamily: 'Pretendard, Malgun Gothic, Apple SD Gothic Neo, sans-serif', fontSize: 10 },
        grid: { vertLines: { color: c.grid }, horzLines: { visible: false } },
        rightPriceScale: {
          borderColor: c.border,
          minimumWidth: 72,
          scaleMargins: { top: 0.08, bottom: 0.08 },
          autoScale: false,
        },
        timeScale: { borderColor: c.border, rightOffset: 10, timeVisible: false, visible: false },
        crosshair: { mode: 0, vertLine: { color: c.cross, style: 2 }, horzLine: { color: c.cross, style: 2 } },
        localization: { locale: 'ko-KR' },
        handleScroll: { mouseWheel: true, pressedMouseMove: true, horzTouchDrag: true, vertTouchDrag: false },
        handleScale: { axisPressedMouseMove: { time: true, price: false }, mouseWheel: true, pinch: true },
      });

      const isRsi = def.kind === 'rsi';
      const hiLv = isRsi ? 70 : 80;
      const loLv = isRsi ? 30 : 20;
      const bandColor = isRsi ? 'rgba(126, 87, 194, 0.09)' : 'rgba(41, 98, 255, 0.06)';
      const lineColK = isRsi ? '#7E57C2' : '#2962FF';

      // 고정 0~100 범위 및 20~80(또는 30~70) 은은한 음영 밴드
      const bandHi = oc.addAreaSeries({
        topColor: bandColor, bottomColor: bandColor, lineColor: 'transparent', lineWidth: 0,
        priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false,
        autoscaleInfoProvider: () => ({ priceRange: { minValue: 0, maxValue: 100 } }),
      });
      const bandLo = oc.addAreaSeries({
        topColor: c.bg, bottomColor: c.bg, lineColor: 'transparent', lineWidth: 0,
        priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false,
      });

      // 스토캐스틱 3종은 %D 이평선 없이 Slow %K 단일 파동만 깔끔하게 렌더링
      const kSeries = oc.addLineSeries({
        color: lineColK, lineWidth: 1.5,
        priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: true,
        autoscaleInfoProvider: () => ({ priceRange: { minValue: 0, maxValue: 100 } }),
      });

      // 80/20 또는 70/30 점선 기준선
      kSeries.createPriceLine({ price: hiLv, color: isRsi ? 'rgba(126,87,194,0.45)' : 'rgba(120,123,134,0.45)', lineWidth: 1, lineStyle: 2, axisLabelVisible: false, title: '' });
      kSeries.createPriceLine({ price: loLv, color: isRsi ? 'rgba(126,87,194,0.45)' : 'rgba(120,123,134,0.45)', lineWidth: 1, lineStyle: 2, axisLabelVisible: false, title: '' });

      oc.timeScale().subscribeVisibleLogicalRangeChange((rng) => syncLogicalRange(oid, rng));
      oc.subscribeCrosshairMove((param) => syncCrosshair(oid, param));

      oscPanes[oid] = { el: paneEl, lblEl, chart: oc, kSeries, bandHi, bandLo, hiLv, loLv, isRsi };
    }

    // 메인 차트 시간축 → 모든 오실레이터 동기화
    chart.timeScale().subscribeVisibleLogicalRangeChange((rng) => syncLogicalRange('main', rng));
  }

  function syncLogicalRange(srcId, rng) {
    if (syncingRange || !rng) return;
    syncingRange = true;
    try {
      if (srcId !== 'main' && chart) chart.timeScale().setVisibleLogicalRange(rng);
      for (const oid of OSC_IDS) {
        if (oid === srcId || !indState[oid] || !oscPanes[oid]) continue;
        oscPanes[oid].chart.timeScale().setVisibleLogicalRange(rng);
      }
    } catch (_) {}
    syncingRange = false;
  }

  function syncCrosshair(srcId, param) {
    if (syncingCross) return;
    syncingCross = true;
    try {
      const t = param && param.time ? param.time : null;
      if (t) {
        const b = curBars.find(x => x.time === t);
        if (b) {
          lastHoverBar = b;
          updateOhlcBar(b);
        }
        if (srcId !== 'main' && chart && b) {
          chart.setCrosshairPosition?.(b.close, t, candle);
        }
        for (const oid of OSC_IDS) {
          if (oid === srcId || !indState[oid] || !oscPanes[oid]) continue;
          const p = oscPanes[oid];
          const v = p.isRsi ? indMaps.rsi14[t] : indMaps[oid][t]?.k;
          if (v !== undefined && v !== null) p.chart.setCrosshairPosition?.(v, t, p.kSeries);
        }
      } else {
        if (srcId !== 'main' && chart) chart.clearCrosshairPosition?.();
        for (const oid of OSC_IDS) {
          if (oid === srcId || !oscPanes[oid]) continue;
          oscPanes[oid].chart.clearCrosshairPosition?.();
        }
        if (curBars.length) {
          lastHoverBar = curBars[curBars.length - 1];
          updateOhlcBar(lastHoverBar);
        }
      }
    } catch (_) {}
    syncingCross = false;
  }

  function layoutChartPanes() {
    const area = document.getElementById('tvChartArea');
    const stack = document.getElementById('tvOscStack');
    const hsplit = document.getElementById('tvHSplit');
    if (!area || !stack || !chart) return;
    const activeOsc = OSC_IDS.filter(id => indState[id] && oscPanes[id]);
    const availH = Math.max(320, area.clientHeight || 560);
    // 기본 초슬림 비율(3종=28%, 4종=34%) 또는 사용자가 스플리터로 조절한 비율(15~65%) 적용
    const ratioByCnt = { 0: 0, 1: 0.14, 2: 0.21, 3: 0.28, 4: 0.34 };
    const ratio = activeOsc.length
      ? (userOscRatio !== null ? Math.max(0.15, Math.min(0.65, userOscRatio)) : (ratioByCnt[activeOsc.length] || 0.28))
      : 0;
    const totalOscH = activeOsc.length ? Math.floor(availH * ratio) : 0;
    const extraAxisH = activeOsc.length ? 16 : 0;
    const basePaneH = activeOsc.length ? Math.max(34, Math.floor((totalOscH - extraAxisH) / activeOsc.length)) : 0;

    if (hsplit) hsplit.classList.toggle('is-hidden', activeOsc.length === 0);
    // 하단 오실레이터가 1개라도 켜져 있으면 메인 차트 X축 숨기고 맨 아래 오실레이터만 X축 표시
    chart.applyOptions({ timeScale: { visible: activeOsc.length === 0 } });
    stack.style.height = totalOscH ? `${totalOscH}px` : '0px';

    let usedH = 0;
    for (const oid of OSC_IDS) {
      const p = oscPanes[oid];
      if (!p) continue;
      const idx = activeOsc.indexOf(oid);
      const on = idx >= 0;
      p.el.classList.toggle('is-hidden', !on);
      if (on) {
        const isBottom = idx === activeOsc.length - 1;
        const h = isBottom ? Math.max(44, totalOscH - usedH) : basePaneH;
        usedH += h;
        p.el.style.height = `${h}px`;
        p.chart.applyOptions({ timeScale: { visible: isBottom } });
      }
    }

    requestAnimationFrame(() => {
      const w = area.clientWidth;
      if (w > 40 && wrap && wrap.clientHeight > 40) {
        chart.resize(w, wrap.clientHeight);
      }
      const curRng = chart.timeScale().getVisibleLogicalRange();
      for (const oid of activeOsc) {
        const p = oscPanes[oid];
        if (!p) continue;
        const ph = p.el.clientHeight;
        if (w > 40 && ph > 20) p.chart.resize(w, ph);
        if (curRng) {
          try { p.chart.timeScale().setVisibleLogicalRange(curRng); } catch (_) {}
        }
      }
    });
  }

  function updateIndicatorsData() {
    const tc = themeColors();
    // 1) Stoch Slow 3종 + RSI 14
    const timesAll = curBars.map(b => b.time);
    for (const def of IND_DEFS) {
      if (def.kind === 'stoch') {
        const res = calcStochSlow(curBars, def.n, def.sk, def.sd);
        indMaps[def.id] = res.map;
        const p = oscPanes[def.id];
        if (p) {
          p.bandHi.applyOptions({ topColor: 'rgba(41,98,255,0.06)', bottomColor: 'rgba(41,98,255,0.06)' });
          p.bandLo.applyOptions({ topColor: tc.bg, bottomColor: tc.bg });
          p.bandHi.setData(timesAll.map(t => ({ time: t, value: 80 })));
          p.bandLo.setData(timesAll.map(t => ({ time: t, value: 20 })));
          p.kSeries.setData(res.kArr);
        }
      } else if (def.kind === 'rsi') {
        const res = calcRSI(curBars, def.n);
        indMaps.rsi14 = res.map;
        const p = oscPanes.rsi14;
        if (p) {
          p.bandHi.applyOptions({ topColor: 'rgba(126,87,194,0.09)', bottomColor: 'rgba(126,87,194,0.09)' });
          p.bandLo.applyOptions({ topColor: tc.bg, bottomColor: tc.bg });
          p.bandHi.setData(timesAll.map(t => ({ time: t, value: 70 })));
          p.bandLo.setData(timesAll.map(t => ({ time: t, value: 30 })));
          p.kSeries.setData(res.arr);
        }
      } else if (def.kind === 'bb') {
        const res = calcBB(curBars, def.n, def.mult);
        indMaps.bb20 = res.map;
        bbSeriesData = res.rows;
        if (bbUpperS && bbBasisS && bbLowerS) {
          bbUpperS.setData(res.upper);
          bbBasisS.setData(res.basis);
          bbLowerS.setData(res.lower);
          const vis = !!indState.bb20;
          bbUpperS.applyOptions({ visible: vis });
          bbBasisS.applyOptions({ visible: vis });
          bbLowerS.applyOptions({ visible: vis });
        }
      }
    }
    layoutChartPanes();
    renderIndicatorLegend(lastHoverBar || curBars[curBars.length - 1]);
  }

  const EYE_ON_SVG = '<svg viewBox="0 0 24 24"><path d="M1 12s4-7 11-7 11 7 11 7-4 7-11 7-11-7-11-7z"/><circle cx="12" cy="12" r="3"/></svg>';
  const EYE_OFF_SVG = '<svg viewBox="0 0 24 24"><path d="M17.94 17.94A10.94 10.94 0 0 1 12 19c-7 0-11-7-11-7a21.77 21.77 0 0 1 5.06-5.94"/><path d="M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 7 11 7a21.8 21.8 0 0 1-3.22 4.3"/><line x1="1" y1="1" x2="23" y2="23"/></svg>';

  function renderIndicatorLegend(bar) {
    const rowsEl = document.getElementById('tvIndRows');
    const stackEl = document.getElementById('tvLegendStack');
    const colBtn = document.getElementById('btnIndCollapse');
    if (stackEl) stackEl.classList.toggle('is-collapsed', indCollapsed);
    if (colBtn) {
      colBtn.textContent = indCollapsed ? 'v' : '^';
      colBtn.setAttribute('aria-expanded', String(!indCollapsed));
    }
    if (!rowsEl) return;
    const t = bar ? bar.time : (curDates[curDates.length - 1] || '');
    const d = dec(ticker);

    rowsEl.innerHTML = IND_DEFS.map(def => {
      const on = !!indState[def.id];
      let valsHtml = '';
      if (def.kind === 'stoch') {
        const v = indMaps[def.id][t];
        const ks = v && v.k !== null ? v.k.toFixed(1) : '-';
        valsHtml = `<span style="color:#2962FF">${ks}</span>`;
        const lbl = oscPanes[def.id]?.lblEl;
        if (lbl) lbl.innerHTML = `${def.label} <span style="color:#2962FF;margin-left:4px">${ks}</span>`;
      } else if (def.kind === 'rsi') {
        const v = indMaps.rsi14[t];
        const rs = v !== undefined && v !== null ? v.toFixed(1) : '-';
        valsHtml = `<span style="color:#7E57C2">${rs}</span>`;
        const lbl = oscPanes.rsi14?.lblEl;
        if (lbl) lbl.innerHTML = `${def.label} <span style="color:#7E57C2;margin-left:4px">${rs}</span>`;
      } else if (def.kind === 'bb') {
        const v = indMaps.bb20[t];
        if (v) {
          valsHtml = `<span style="color:#2962FF">${E.fmtNum(v.upper, d)}</span><span>${E.fmtNum(v.basis, d)}</span><span style="color:#2962FF">${E.fmtNum(v.lower, d)}</span>`;
        } else {
          valsHtml = '<span>-</span>';
        }
      }
      return `
        <div class="tv-ind-row ${on ? '' : 'is-off'}" data-ind-toggle="${def.id}" title="${def.label} ${on ? '숨기기' : '표시'}">
          <button type="button" class="tv-eye-btn" aria-label="${def.label} 토글">${on ? EYE_ON_SVG : EYE_OFF_SVG}</button>
          <span class="tv-ind-name">${def.label}</span>
          <span class="tv-ind-vals">${valsHtml}</span>
        </div>`;
    }).join('');
  }

  function toggleIndicator(id) {
    if (!(id in indState)) return;
    indState[id] = !indState[id];
    saveIndState();
    if (id === 'bb20' && bbUpperS && bbBasisS && bbLowerS) {
      const vis = !!indState.bb20;
      bbUpperS.applyOptions({ visible: vis });
      bbBasisS.applyOptions({ visible: vis });
      bbLowerS.applyOptions({ visible: vis });
    } else {
      layoutChartPanes();
    }
    renderIndicatorLegend(lastHoverBar || curBars[curBars.length - 1]);
  }

  function initSplitters() {
    const shell = document.querySelector('.tv-shell');
    if (shell) shell.style.setProperty('--wl-w', `${wlWidth}px`);

    // 1) 수평 스플리터 (하단 보조지표 영역 위아래 높이 드래그 · 15~65% · localStorage 저장)
    const hsplit = document.getElementById('tvHSplit');
    if (hsplit) {
      hsplit.addEventListener('pointerdown', (e) => {
        if (e.button !== 0) return;
        const area = document.getElementById('tvChartArea');
        if (!area) return;
        e.preventDefault();
        hsplit.classList.add('is-dragging');
        try { hsplit.setPointerCapture?.(e.pointerId); } catch (_) {}
        const onMove = (ev) => {
          const rect = area.getBoundingClientRect();
          if (rect.height < 120) return;
          const distFromBottom = rect.bottom - ev.clientY;
          userOscRatio = Math.max(0.15, Math.min(0.65, distFromBottom / rect.height));
          layoutChartPanes();
        };
        const onUp = () => {
          hsplit.classList.remove('is-dragging');
          if (userOscRatio !== null) {
            try { localStorage.setItem(KEY_OSC_RATIO, userOscRatio.toFixed(3)); } catch (_) {}
          }
          window.removeEventListener('pointermove', onMove);
          window.removeEventListener('pointerup', onUp);
        };
        window.addEventListener('pointermove', onMove);
        window.addEventListener('pointerup', onUp);
      });
      hsplit.addEventListener('dblclick', () => {
        userOscRatio = null;
        try { localStorage.removeItem(KEY_OSC_RATIO); } catch (_) {}
        layoutChartPanes();
      });
    }

    // 2) 수직 스플리터 (우측 Watchlist 좌우 폭 드래그 · 220~520px · localStorage 저장)
    const vsplit = document.getElementById('tvVSplit');
    if (vsplit && shell) {
      vsplit.addEventListener('pointerdown', (e) => {
        if (e.button !== 0) return;
        e.preventDefault();
        vsplit.classList.add('is-dragging');
        try { vsplit.setPointerCapture?.(e.pointerId); } catch (_) {}
        const onMove = (ev) => {
          const rect = shell.getBoundingClientRect();
          wlWidth = Math.max(220, Math.min(520, Math.round(rect.right - ev.clientX)));
          shell.style.setProperty('--wl-w', `${wlWidth}px`);
          layoutChartPanes();
        };
        const onUp = () => {
          vsplit.classList.remove('is-dragging');
          try { localStorage.setItem(KEY_WL_WIDTH, String(wlWidth)); } catch (_) {}
          window.removeEventListener('pointermove', onMove);
          window.removeEventListener('pointerup', onUp);
        };
        window.addEventListener('pointermove', onMove);
        window.addEventListener('pointerup', onUp);
      });
      vsplit.addEventListener('dblclick', () => {
        wlWidth = 292;
        shell.style.setProperty('--wl-w', '292px');
        try { localStorage.removeItem(KEY_WL_WIDTH); } catch (_) {}
        layoutChartPanes();
      });
    }

    // 3) Watchlist 섹션 일괄 접기/펼치기 버튼
    const btnFoldAll = document.getElementById('btnFoldAll');
    if (btnFoldAll) {
      btnFoldAll.addEventListener('click', () => {
        const secs = buildDynamicWatchSections();
        const allCollapsed = secs.length > 0 && secs.every(s => !!wlCollapsed[s.id]);
        for (const s of secs) wlCollapsed[s.id] = !allCollapsed;
        try { localStorage.setItem(KEY_WL_COLLAPSED, JSON.stringify(wlCollapsed)); } catch (_) {}
        renderWatchlist();
      });
    }

    // 4) 우측 Watchlist ↔ 하단 미니 판정 카드 세로 높이 드래그 스플리터 (100px ~ 65% · localStorage 저장)
    const mvEl = document.getElementById('tvMiniVerdict');
    const mvSplit = document.getElementById('tvMvSplit');
    const watchEl = document.getElementById('tvWatch');
    if (mvEl) {
      mvEl.style.setProperty('--mv-h', `${mvHeight}px`);
      mvEl.classList.toggle('is-collapsed', mvCollapsed);
    }
    if (mvSplit) mvSplit.classList.toggle('is-hidden', mvCollapsed);
    if (mvSplit && mvEl && watchEl) {
      mvSplit.addEventListener('pointerdown', (e) => {
        if (e.button !== 0 || mvCollapsed) return;
        e.preventDefault();
        mvSplit.classList.add('is-dragging');
        try { mvSplit.setPointerCapture?.(e.pointerId); } catch (_) {}
        const onMove = (ev) => {
          const rect = watchEl.getBoundingClientRect();
          if (rect.height < 200) return;
          const maxH = Math.max(140, Math.floor(rect.height * 0.65));
          mvHeight = Math.max(100, Math.min(maxH, Math.round(rect.bottom - ev.clientY)));
          mvEl.style.setProperty('--mv-h', `${mvHeight}px`);
        };
        const onUp = () => {
          mvSplit.classList.remove('is-dragging');
          try { localStorage.setItem(KEY_MV_HEIGHT, String(mvHeight)); } catch (_) {}
          window.removeEventListener('pointermove', onMove);
          window.removeEventListener('pointerup', onUp);
        };
        window.addEventListener('pointermove', onMove);
        window.addEventListener('pointerup', onUp);
      });
      mvSplit.addEventListener('dblclick', () => {
        mvHeight = 210;
        mvEl.style.setProperty('--mv-h', '210px');
        try { localStorage.removeItem(KEY_MV_HEIGHT); } catch (_) {}
      });
    }
  }

  // ---------- 초기화 ----------
  function init(_api) {
    api = _api;
    mergeDefaultLinesSafely();
    wrap = document.getElementById('chartWrap');
    canvas = document.getElementById('overlay');
    ctx = canvas.getContext('2d');
    const c = themeColors();

    chart = LWC.createChart(document.getElementById('chart'), {
      autoSize: true,
      layout: { background: { type: 'solid', color: c.bg }, textColor: c.text, attributionLogo: false, fontFamily: 'Pretendard, Malgun Gothic, Apple SD Gothic Neo, sans-serif', fontSize: 12 },
      grid: { vertLines: { color: c.grid }, horzLines: { color: c.grid } },
      rightPriceScale: { mode: logMode ? 1 : 0, borderColor: c.border, minimumWidth: 72, scaleMargins: { top: 0.05, bottom: 0.14 } },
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

    // 볼린저 밴드(20, 2) 메인 오버레이 시리즈 (기본 OFF)
    bbUpperS = chart.addLineSeries({ color: 'rgba(41,98,255,0.72)', lineWidth: 1.1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false, visible: !!indState.bb20 });
    bbBasisS = chart.addLineSeries({ color: 'rgba(41,98,255,0.55)', lineWidth: 1, lineStyle: 2, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false, visible: !!indState.bb20 });
    bbLowerS = chart.addLineSeries({ color: 'rgba(41,98,255,0.72)', lineWidth: 1.1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false, visible: !!indState.bb20 });

    initOscillators();

    // 레전드 눈 아이콘 토글 & 접기/펼치기 (차트 포인터 이벤트와 충돌 차단)
    const legendStack = document.getElementById('tvLegendStack');
    if (legendStack) {
      legendStack.addEventListener('pointerdown', (e) => e.stopPropagation());
    }
    const indRowsEl = document.getElementById('tvIndRows');
    if (indRowsEl) {
      indRowsEl.addEventListener('click', (e) => {
        const row = e.target.closest('[data-ind-toggle]');
        if (row) { e.stopPropagation(); toggleIndicator(row.dataset.indToggle); }
      });
    }
    const btnIndCol = document.getElementById('btnIndCollapse');
    if (btnIndCol) {
      btnIndCol.addEventListener('click', (e) => {
        e.stopPropagation();
        indCollapsed = !indCollapsed;
        try { localStorage.setItem(KEY_IND_FOLD, indCollapsed ? '1' : '0'); } catch (_) {}
        renderIndicatorLegend(lastHoverBar || curBars[curBars.length - 1]);
      });
    }

    // 차트 영역 리사이즈 시 초슬림 비율 자동 재계산
    const chartArea = document.getElementById('tvChartArea');
    if (chartArea && typeof ResizeObserver !== 'undefined') {
      new ResizeObserver(() => layoutChartPanes()).observe(chartArea);
    }

    // 트레이딩뷰 방식: 포인터 캡처로 도형 선택·핸들 드래그·몸통 이동 처리
    wrap.addEventListener('pointerdown', onPointerDown, true);
    wrap.addEventListener('contextmenu', onCanvasContextMenu);
    document.addEventListener('pointerdown', (ev) => {
      const menu = document.getElementById('tvCtxMenu');
      if (menu && menu.classList.contains('show') && !menu.contains(ev.target)) hideCtxMenu();
    });
    window.addEventListener('resize', hideCtxMenu);
    wrap.addEventListener('pointerleave', () => {
      hoverShapeId = null;
      hideShapeTip();
    });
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
    const btnLabels = document.getElementById('btnLabels');
    if (btnLabels) {
      btnLabels.classList.toggle('active', showLabels);
      btnLabels.addEventListener('click', () => {
        showLabels = !showLabels;
        btnLabels.classList.toggle('active', showLabels);
        try { localStorage.setItem(KEY_SHOW_LABELS, showLabels ? '1' : '0'); } catch (_) {}
        rebuildPriceLines();
      });
    }
    // 종목 목록 접기/펼치기 & 전체화면 집중 모드 (리사이즈 즉시 강제 반영)
    const forceChartResize = () => {
      const doResize = () => {
        layoutChartPanes();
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
      clearCurrentTickerLines();
    });

    // 검색 & 오른쪽 서랍
    document.getElementById('tvSearch').addEventListener('input', (e) => { searchQuery = e.target.value.trim().toLowerCase(); renderWatchlist(); });
    document.getElementById('btnDrawerToggle').addEventListener('click', () => document.getElementById('tvDrawer').classList.toggle('open'));
    document.getElementById('btnDrawerClose').addEventListener('click', () => document.getElementById('tvDrawer').classList.remove('open'));

    document.getElementById('btnExport').addEventListener('click', exportLines);
    document.getElementById('fileImport').addEventListener('change', importLines);
    document.getElementById('btnReset').addEventListener('click', () => {
      const syncOn = !!(window.CR_SYNC && window.CR_SYNC.isEnabled());
      const msg = syncOn
        ? '내가 그은 선을 모두 지우고 이관 초기 상태로 되돌릴까요?\n\n동기화가 켜져 있어서 폰·아이패드·PC와 아침 리포트의 선도 모두 바뀌어요.'
        : '내가 그은 선을 모두 지우고 이관 초기 상태로 되돌릴까요?';
      if (confirm(msg)) { pushUndo(); selectShape(null); api.resetLines(); }
    });

    // 단축키: Esc(선택/도구 해제), Delete/Backspace(선택 도형 즉시 삭제), Ctrl+Z(되돌리기)
    document.addEventListener('keydown', (e) => {
      if (document.getElementById('lineDlg').open) return;
      const inInput = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName);
      if (e.key === 'Escape') {
        const menu = document.getElementById('tvCtxMenu');
        if (menu && menu.classList.contains('show')) { hideCtxMenu(); return; }
        if (inInput) document.activeElement.blur();
        pending = []; measureBox = null; drag = null; dragDraft = null;
        if (tool !== 'none') setTool('none');
        else if (selectedId || selectedIds.size) selectShape(null);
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
      if ((e.key === 'Delete' || e.key === 'Backspace') && (selectedIds.size || selectedId)) {
        e.preventDefault();
        const ids = getSelectedIds();
        if (ids.length) deleteShapes(ids);
        return;
      }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'g') {
        e.preventDefault();
        if (e.shiftKey) ungroupSelectedLines();
        else groupSelectedLines();
        return;
      }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') {
        e.preventDefault();
        undo();
        return;
      }
      // 키보드 고속 종목 전환 (↓ / Space = 다음 종목, ↑ = 이전 종목, 접힌 섹션 자동 건너뜀)
      if (e.key === 'ArrowDown' || e.key === ' ' || e.key === 'ArrowUp') {
        if (!visibleWatchTickers.length) return;
        e.preventDefault();
        const curIdx = visibleWatchTickers.indexOf(ticker);
        const step = e.key === 'ArrowUp' ? -1 : 1;
        const nextIdx = curIdx < 0
          ? (step > 0 ? 0 : visibleWatchTickers.length - 1)
          : (curIdx + step + visibleWatchTickers.length) % visibleWatchTickers.length;
        setTicker(visibleWatchTickers[nextIdx], { keepWatchOpen: true, scrollRow: true });
      }
    });

    initSplitters();
    initFloatBar();
    initDialog();
    initPairDialog();
    const wlTabsEl = document.getElementById('wlTabs');
    if (wlTabsEl) {
      wlTabsEl.addEventListener('click', (e) => {
        const btn = e.target.closest('[data-wltab]');
        if (!btn) return;
        drawerTab = btn.dataset.wltab || 'all';
        wlTabsEl.querySelectorAll('.wl-tab').forEach(b => b.classList.toggle('active', b.dataset.wltab === drawerTab));
        renderDrawer();
      });
    }
    setTicker(ticker);
    ensure4yBars();
  }

  function pushUndo() {
    undoStack.push(clone(api.getLines()));
    if (undoStack.length > 40) undoStack.shift();
  }
  function undo() {
    if (!undoStack.length) return;
    const prev = undoStack.pop();
    const prevIds = new Set(prev.map(l => l.id));
    for (const sid of [...selectedIds]) { if (!prevIds.has(sid)) selectedIds.delete(sid); }
    if (selectedId && !prevIds.has(selectedId)) selectedId = [...selectedIds].pop() || null;
    api.saveLines(prev);
  }
  function updateShape(id, patch, recordUndo = true) {
    if (recordUndo) pushUndo();
    const all = api.getLines();
    const target = all.find(l => l.id === id);
    const geomOrMetaChanged = Object.keys(patch || {}).some(k =>
      ['price', 'p1', 'p2', 'p3', 't1', 't2', 'top', 'bottom', 'points', 'offset', 'ratio', 'extend', 'shape', 'view', 'exit', 'confirm_days', 'group_id', 'group_kind', 'group_view'].includes(k)
    );
    const stamp = geomOrMetaChanged ? { local_modified_at: new Date().toISOString(), _dirty_local: true } : {};
    const gid = target?.group_id;
    const syncGroupPatch = {};
    for (const gk of ['group_kind', 'group_view', 'group_name']) {
      if (patch && gk in patch) syncGroupPatch[gk] = patch[gk];
    }
    const lines = all.map(l => {
      if (l.id === id) {
        const next = { ...l, ...patch, ...stamp };
        if (patch && 'ungroup_notice' in patch && !patch.ungroup_notice) delete next.ungroup_notice;
        return next;
      }
      if (gid && l.group_id === gid && Object.keys(syncGroupPatch).length) {
        return { ...l, ...syncGroupPatch, ...stamp };
      }
      return l;
    });
    api.saveLines(lines);
    syncFloatBar();
  }
  function updateShapes(ids, patch, recordUndo = true) {
    const idSet = new Set((ids || []).filter(Boolean));
    if (!idSet.size) return;
    if (recordUndo) pushUndo();
    const all = api.getLines();
    const geomOrMetaChanged = Object.keys(patch || {}).some(k =>
      ['price', 'p1', 'p2', 'p3', 't1', 't2', 'top', 'bottom', 'points', 'offset', 'ratio', 'extend', 'shape', 'view', 'exit', 'confirm_days', 'group_id', 'group_kind', 'group_view'].includes(k)
    );
    const stamp = geomOrMetaChanged ? { local_modified_at: new Date().toISOString(), _dirty_local: true } : {};
    const lines = all.map(l => {
      if (!idSet.has(l.id)) return l;
      const next = { ...l, ...patch, ...stamp };
      if (patch && 'view' in patch && !E.viewHasExit(patch.view)) next.exit = false;
      return next;
    });
    api.saveLines(lines);
    syncFloatBar();
  }
  function shiftLinesPosition(ids, { dPct = 0, dBars = 0 } = {}) {
    const idSet = new Set((ids || []).filter(Boolean));
    if (!idSet.size || (!dPct && !dBars)) return;
    pushUndo();
    const mult = 1 + dPct;
    const shiftP = (p) => roundP(ticker, p * mult);
    const shiftT = (t) => (dBars && t ? dateForCurIdx(idxForCurDate(t) + dBars) : t);
    const stamp = { local_modified_at: new Date().toISOString(), _dirty_local: true };
    const lines = api.getLines().map(l => {
      if (!idSet.has(l.id)) return l;
      const d = clone(l);
      if (d.type === 'hline' && dPct) {
        d.price = shiftP(d.price);
      } else if (['trend', 'ray', 'channel', 'channel2', 'fib', 'fibext'].includes(d.type)) {
        if (d.p1) d.p1 = { time: shiftT(d.p1.time), price: dPct ? shiftP(d.p1.price) : d.p1.price };
        if (d.p2) d.p2 = { time: shiftT(d.p2.time), price: dPct ? shiftP(d.p2.price) : d.p2.price };
        if (d.type === 'fibext' && d.p3) d.p3 = { time: shiftT(d.p3.time), price: dPct ? shiftP(d.p3.price) : d.p3.price };
        if ((d.type === 'channel' || d.type === 'channel2') && dPct && d.offset !== undefined) {
          d.offset = roundP(ticker, d.offset * mult);
        }
      } else if (d.type === 'zone') {
        if (dBars) { d.t1 = shiftT(d.t1); d.t2 = shiftT(d.t2); }
        if (dPct) { d.top = shiftP(d.top); d.bottom = shiftP(d.bottom); }
      } else if (d.type === 'triangle' && Array.isArray(d.points)) {
        d.points = d.points.map(pt => ({ time: shiftT(pt.time), price: dPct ? shiftP(pt.price) : pt.price }));
      }
      return { ...d, ...stamp };
    });
    api.saveLines(lines);
    syncFloatBar();
  }
  function showCtxToast(msg) {
    const el = document.getElementById('tvCtxToast');
    if (!el) return;
    el.textContent = msg;
    el.classList.add('show');
    clearTimeout(ctxToastTimer);
    ctxToastTimer = setTimeout(() => el.classList.remove('show'), 2200);
  }
  function hideCtxMenu() {
    const menu = document.getElementById('tvCtxMenu');
    if (menu) menu.classList.remove('show');
  }
  function groupSelectedLines() {
    const ids = getSelectedIds();
    if (ids.length < 2) {
      showCtxToast('Ctrl+클릭으로 선을 2개 이상 선택한 뒤 Ctrl+G를 눌러 주세요.');
      return false;
    }
    const picked = ids.map(id => findLine(id)).filter(Boolean);
    if (picked.length < 2) return false;
    const isPairRays = picked.length === 2 && picked.every(l => l.type === 'ray' || l.type === 'trend');
    const geo = isPairRays ? E.detectPairGeometry(picked) : null;
    const kind = geo?.ok ? (geo.detected_kind || 'converge') : 'custom';
    const defView = E.INDICATOR_TICKERS.has(E.resolveSymbol(ticker)) ? 'neutral' : (kind === 'converge' ? 'any' : 'long');
    applyPairGroup(ids, { group_kind: kind, group_view: defView, group_name: '' });
    const kindLabel = kind === 'converge' ? '삼각수렴·발산' : (kind === 'parallel' ? '채널 묶음' : '선 그룹');
    showCtxToast(`${kindLabel}으로 ${picked.length}개 선을 그룹화했어요 (Ctrl+Z 되돌리기)`);
    return true;
  }
  function ungroupSelectedLines() {
    const ids = getSelectedIds();
    const gids = [...new Set(ids.map(id => findLine(id)?.group_id).filter(Boolean))];
    if (!gids.length) {
      showCtxToast('그룹으로 묶인 선이 선택되어 있지 않아요.');
      return false;
    }
    pushUndo();
    const gidSet = new Set(gids);
    const next = api.getLines().map(l => {
      if (!l.group_id || !gidSet.has(l.group_id)) return l;
      const copy = { ...l, local_modified_at: new Date().toISOString(), _dirty_local: true };
      delete copy.group_id;
      delete copy.group_kind;
      delete copy.group_view;
      delete copy.group_name;
      return copy;
    });
    api.saveLines(next);
    showCtxToast('그룹을 해제했어요. 선 자체는 그대로 남아 있어요.');
    return true;
  }
  function openCtxMenu(clientX, clientY) {
    const menu = document.getElementById('tvCtxMenu');
    if (!menu) return;
    const ids = getSelectedIds();
    const picked = ids.map(id => findLine(id)).filter(Boolean);
    if (!picked.length) { hideCtxMenu(); return; }
    const primary = picked[picked.length - 1];
    const isMulti = picked.length >= 2;
    const hasGroup = picked.some(l => !!l.group_id);
    const canPairDlg = picked.length === 2 && picked.every(l => l.type === 'ray' || l.type === 'trend');
    const curCol = shapeColor(primary).toLowerCase();
    const curView = E.normView(primary);
    const curShape = E.normShape(primary);
    const hasTime = picked.some(l => l.type !== 'hline');
    const canExtend = picked.some(l => ['trend', 'ray', 'zone', 'channel', 'channel2', 'fib', 'fibext'].includes(l.type));
    const isExtended = primary.type === 'ray' || primary.extend === true;
    const headTitle = isMulti
      ? `<b>${picked.length}개 선 선택됨</b>`
      : `<b>${esc(U.TYPE_LABEL[primary.type] || primary.type)}</b> · ${esc(E.lineTagShort(primary))}`;
    const grpBadge = hasGroup ? `<span>${esc(primary.group_name || '그룹 묶임')}</span>` : '';
    const viewOpts = (E.VIEW_DEFS || [
      { id: 'long', label: '롱' }, { id: 'short', label: '숏' }, { id: 'any', label: '수렴→발산' }, { id: 'range', label: '횡보' }, { id: 'neutral', label: '지표' }
    ]);
    const shapeOpts = (E.SHAPE_DEFS || [
      { id: 'line', label: '선' }, { id: 'channel', label: '채널' }, { id: 'box', label: '박스' }, { id: 'converge', label: '수렴' }, { id: 'fib', label: '피보' }
    ]);

    menu.innerHTML = `
      <div class="tv-ctx-head"><span>${headTitle}</span>${grpBadge}</div>
      <button type="button" class="tv-ctx-item" data-ctx="group" ${isMulti ? '' : 'disabled'}>
        <span>${isMulti ? `그룹화 (${picked.length}개)` : '그룹화 (Ctrl+클릭 2개 이상)'}</span><span class="kbd">Ctrl+G</span>
      </button>
      ${hasGroup ? `<button type="button" class="tv-ctx-item" data-ctx="ungroup"><span>그룹 해제</span><span class="kbd">Ctrl+Shift+G</span></button>` : ''}
      ${canPairDlg ? `<button type="button" class="tv-ctx-item" data-ctx="pairdlg"><span>수렴 그룹 이름·관점 설정...</span></button>` : ''}
      <div class="tv-ctx-sep"></div>
      <div class="tv-ctx-sec">
        <div class="tv-ctx-lbl"><span>선 색깔</span></div>
        <div class="tv-ctx-colors">
          ${COLORS.map(c => `<button type="button" class="tv-ctx-col ${c.toLowerCase() === curCol ? 'active' : ''}" data-ctx-col="${c}" style="background:${c}" title="${c}"></button>`).join('')}
        </div>
      </div>
      <div class="tv-ctx-sep"></div>
      <div class="tv-ctx-sec">
        <div class="tv-ctx-lbl"><span>카테고리 · 관점</span>${E.viewHasExit(curView) ? `<label style="display:inline-flex;align-items:center;gap:3px;cursor:pointer"><input type="checkbox" data-ctx-exit ${primary.exit ? 'checked' : ''}><span>철회선</span></label>` : ''}</div>
        <div class="tv-ctx-chips">
          ${viewOpts.map(v => `<button type="button" class="tv-ctx-chip ${v.id === curView ? 'active' : ''}" data-ctx-view="${esc(v.id)}">${esc(v.label)}</button>`).join('')}
        </div>
      </div>
      <div class="tv-ctx-sec">
        <div class="tv-ctx-lbl"><span>카테고리 · 모양</span></div>
        <div class="tv-ctx-chips">
          ${shapeOpts.map(s => `<button type="button" class="tv-ctx-chip ${s.id === curShape ? 'active' : ''}" data-ctx-shape="${esc(s.id)}">${esc(s.label)}</button>`).join('')}
        </div>
      </div>
      <div class="tv-ctx-sep"></div>
      <div class="tv-ctx-sec">
        <div class="tv-ctx-lbl"><span>위치 조절</span></div>
        <div class="tv-ctx-nudges">
          <button type="button" class="tv-ctx-nudge" data-ctx-nudge="up" title="가격 +0.5% 올리기">▲ +0.5%</button>
          <button type="button" class="tv-ctx-nudge" data-ctx-nudge="down" title="가격 -0.5% 내리기">▼ -0.5%</button>
          <button type="button" class="tv-ctx-nudge" data-ctx-nudge="left" ${hasTime ? '' : 'disabled'} title="왼쪽으로 1봉 이동">◀ -1봉</button>
          <button type="button" class="tv-ctx-nudge" data-ctx-nudge="right" ${hasTime ? '' : 'disabled'} title="오른쪽으로 1봉 이동">▶ +1봉</button>
        </div>
      </div>
      ${canExtend ? `<button type="button" class="tv-ctx-item" data-ctx="extend"><span>오른쪽 끝까지 연장</span><span class="kbd">${isExtended ? 'ON' : 'OFF'}</span></button>` : ''}
      ${!isMulti ? `<button type="button" class="tv-ctx-item" data-ctx="edit"><span>좌표·메모 상세 편집...</span><span class="kbd">더블클릭</span></button>` : ''}
      <div class="tv-ctx-sep"></div>
      <button type="button" class="tv-ctx-item danger" data-ctx="delete">
        <span>${isMulti ? `선택한 선 ${picked.length}개 삭제` : '선 삭제'}</span><span class="kbd">Delete</span>
      </button>
    `;

    menu.querySelector('[data-ctx="group"]')?.addEventListener('click', () => { groupSelectedLines(); hideCtxMenu(); });
    menu.querySelector('[data-ctx="ungroup"]')?.addEventListener('click', () => { ungroupSelectedLines(); hideCtxMenu(); });
    menu.querySelector('[data-ctx="pairdlg"]')?.addEventListener('click', () => { hideCtxMenu(); openPairDialog(ids); });
    menu.querySelectorAll('[data-ctx-col]').forEach(b => b.addEventListener('click', () => {
      updateShapes(ids, { color: b.dataset.ctxCol });
      hideCtxMenu();
    }));
    menu.querySelectorAll('[data-ctx-view]').forEach(b => b.addEventListener('click', () => {
      updateShapes(ids, { view: b.dataset.ctxView });
      openCtxMenu(clientX, clientY);
    }));
    menu.querySelector('[data-ctx-exit]')?.addEventListener('change', (ev) => {
      updateShapes(ids, { exit: !!ev.target.checked });
    });
    menu.querySelectorAll('[data-ctx-shape]').forEach(b => b.addEventListener('click', () => {
      updateShapes(ids, { shape: b.dataset.ctxShape });
      openCtxMenu(clientX, clientY);
    }));
    menu.querySelectorAll('[data-ctx-nudge]').forEach(b => b.addEventListener('click', () => {
      const dir = b.dataset.ctxNudge;
      if (dir === 'up') shiftLinesPosition(ids, { dPct: 0.005 });
      else if (dir === 'down') shiftLinesPosition(ids, { dPct: -0.005 });
      else if (dir === 'left') shiftLinesPosition(ids, { dBars: -1 });
      else if (dir === 'right') shiftLinesPosition(ids, { dBars: 1 });
    }));
    menu.querySelector('[data-ctx="extend"]')?.addEventListener('click', () => {
      const next = !isExtended;
      const all = api.getLines();
      const idSet = new Set(ids);
      pushUndo();
      const updated = all.map(l => {
        if (!idSet.has(l.id)) return l;
        const patch = { extend: next, local_modified_at: new Date().toISOString(), _dirty_local: true };
        if (l.type === 'trend' && next) patch.type = 'ray';
        if (l.type === 'ray' && !next) patch.type = 'trend';
        return { ...l, ...patch };
      });
      api.saveLines(updated);
      syncFloatBar();
      hideCtxMenu();
    });
    menu.querySelector('[data-ctx="edit"]')?.addEventListener('click', () => {
      hideCtxMenu();
      openDialog({ editId: primary.id, draft: clone(primary) });
    });
    menu.querySelector('[data-ctx="delete"]')?.addEventListener('click', () => {
      hideCtxMenu();
      deleteShapes(ids);
    });

    menu.classList.add('show');
    const rect = menu.getBoundingClientRect();
    const left = Math.max(8, Math.min(window.innerWidth - rect.width - 8, clientX));
    const top = Math.max(8, Math.min(window.innerHeight - rect.height - 8, clientY));
    menu.style.left = `${left}px`;
    menu.style.top = `${top}px`;
  }
  function onCanvasContextMenu(e) {
    if (tool !== 'none') return;
    const pt = localPt(e);
    if (!inPane(pt)) { hideCtxMenu(); return; }
    const hit = hitTest(pt.x, pt.y, 12);
    if (!hit) { hideCtxMenu(); return; }
    e.preventDefault();
    e.stopPropagation();
    hideShapeTip();
    if (!selectedIds.has(hit.id)) selectShape(hit.id);
    openCtxMenu(e.clientX, e.clientY);
  }
  function deleteShapes(ids) {
    const idSet = new Set((ids || []).filter(Boolean));
    if (!idSet.size) return;
    pushUndo();
    markDeletedIds([...idSet]);
    for (const sid of idSet) selectedIds.delete(sid);
    if (selectedId && idSet.has(selectedId)) selectedId = [...selectedIds].pop() || null;
    const before = api.getLines();
    const affectedGroups = new Set();
    before.forEach(l => { if (idSet.has(l.id) && l.group_id) affectedGroups.add(l.group_id); });
    const remaining = before.filter(l => !idSet.has(l.id)).map(l => {
      if (l.group_id && affectedGroups.has(l.group_id)) {
        const next = { ...l, ungroup_notice: '짝이 지워져 묶음이 풀렸어요', local_modified_at: new Date().toISOString(), _dirty_local: true };
        delete next.group_id;
        delete next.group_kind;
        delete next.group_view;
        delete next.group_name;
        return next;
      }
      return l;
    });
    api.saveLines(remaining);
  }
  function deleteShape(id) {
    deleteShapes([id]);
  }
  function clearCurrentTickerLines() {
    const cur = tickerLines();
    if (!cur.length) return;
    if (!confirm(`${ticker}에 그은 선 ${cur.length}개를 모두 지울까요? (삭제된 선은 다시 살아나지 않아요)`)) return;
    deleteShapes(cur.map(l => l.id));
  }
  function createShape(draft) {
    pushUndo();
    const id = 'ln_' + Date.now().toString(36) + Math.random().toString(36).slice(2, 5);
    const tk = E.resolveSymbol(draft.ticker || ticker);
    const defaultShape = E.defaultShapeForType(draft.type);
    const defaultView = E.defaultViewForLine(tk, draft.type);
    const defaultColor = draft.type === 'fibext' ? FIB_EXT_GRAY : TV_BLUE;
    const item = {
      id,
      created_at: new Date().toISOString().slice(0, 10),
      shape: defaultShape,
      view: defaultView,
      exit: false,
      confirm_days: 2,
      color: defaultColor,
      thesis_id: '',
      description: '',
      note: '',
      local_modified_at: new Date().toISOString(),
      _dirty_local: true,
      ...draft,
    };
    if (!item.color) item.color = defaultColor;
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

  // 새 작업대(bench)가 열릴 때: 기본 선을 한 번 합쳐 둔다(예전 작업대를 열지 않아도 같은 선이 보이게)
  function mergeDefaults(_api) { if (!api) api = _api; mergeDefaultLinesSafely(); }

  function setTicker(t, opts = {}) {
    t = E.resolveSymbol(t);
    if (!S.UNIVERSE[t]) return;
    ticker = t; pending = []; measureBox = null; selectShape(null);
    document.querySelectorAll('[data-qsym]').forEach(b => b.classList.toggle('active', b.dataset.qsym === t));
    // 태블릿 세로·모바일에서 목록에서 종목을 고르면 자동으로 목록을 접어 차트를 크게 확보
    if (!opts.keepWatchOpen && window.innerWidth <= 900 && !document.body.classList.contains('tv-watch-hidden')) {
      document.body.classList.add('tv-watch-hidden');
      const bw = document.getElementById('btnWatchToggle');
      if (bw) { bw.classList.remove('active'); bw.textContent = '목록'; }
    }
    loadSeries();
    renderWatchlist();
    renderMiniVerdict();
    renderHeader();
    refresh();
    if (opts.scrollRow) {
      const row = document.querySelector(`#tvWatchList .tv-wrow[data-wt="${CSS.escape(t)}"]`);
      row?.scrollIntoView({ block: 'nearest' });
    }
  }

  // [차트 열기]: 그 선의 종목 차트로 가서 선을 고른다(확인 필요 카드·오늘 일어난 일 목록)
  function openLineOnChart(lineId) {
    const l = findLine(lineId);
    if (!l) return;
    const tk = E.resolveSymbol(l.ticker);
    if (!S.UNIVERSE[tk] || !getDailyBars(tk).length) {
      alert(`${tk}는 시세가 없어 차트를 열 수 없어요.`);
      return;
    }
    if (tk !== ticker) setTicker(tk, { scrollRow: true });
    selectShape(l.id);
    refresh();
    renderDrawer();
    document.getElementById('tvChartArea')?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }

  function loadSeries() {
    // 이전 종목의 수평 가격선(예: ES=F 7450)이 새 종목(예: HYG/IEF 0.84) Y축에 끼지 않게 먼저 제거!
    priceLines.forEach(pl => candle.removePriceLine(pl)); priceLines = [];
    curBars = tf === 'W' ? getWorkbenchWeeklyBars(ticker) : getDailyBars(ticker);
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
    updateIndicatorsData();
    const n = curBars.length;
    const isNarrow = window.innerWidth <= 640;
    // 4년치(약 1,000봉)에서도 캔들이 납작해지지 않게 최근 6~9개월(약 165봉) 기본 확대 뷰 유지
    const span = tf === 'W' ? Math.min(n, 75) : Math.min(n, isNarrow ? 95 : 165);
    const rng = { from: Math.max(0, n - span), to: n + 10 };
    chart.timeScale().setVisibleLogicalRange(rng);
    syncLogicalRange('main', rng);
    // 정밀도·가격대가 크게 바뀐 직후 한 프레임 뒤에 한 번 더 Y축 자동 정렬 보장
    requestAnimationFrame(() => {
      chart.priceScale('right').applyOptions({ autoScale: true, mode: (logMode && canLog) ? 1 : 0 });
    });
    lastHoverBar = curBars[n - 1] || null;
    updateOhlcBar(lastHoverBar);
    rebuildPriceLines();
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
      const btn = e.target.closest('[data-fbc]');
      const ids = getSelectedIds();
      if (!btn || !ids.length) return;
      updateShapes(ids, { color: btn.dataset.fbc });
    });
    const fbView = document.getElementById('fbView');
    const fbExit = document.getElementById('fbExit');
    if (fbView) {
      fbView.addEventListener('change', (e) => {
        const ids = getSelectedIds(); if (!ids.length) return;
        const v = e.target.value;
        const patch = { view: v };
        if (!E.viewHasExit(v)) patch.exit = false;
        updateShapes(ids, patch);
      });
    }
    if (fbExit) {
      fbExit.addEventListener('change', (e) => {
        const ids = getSelectedIds(); if (!ids.length) return;
        updateShapes(ids, { exit: !!e.target.checked });
      });
    }
    const fbThesis = document.getElementById('fbThesis');
    if (fbThesis) {
      populateThesisSelect(fbThesis, '시나리오 미연결');
      fbThesis.addEventListener('change', (e) => {
        const ids = getSelectedIds(); if (!ids.length) return;
        updateShapes(ids, { thesis_id: e.target.value || '' });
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
      const ids = getSelectedIds();
      if (ids.length >= 2) { groupSelectedLines(); return; }
      const l = findLine(selectedId); if (l) openDialog({ editId: l.id, draft: clone(l) });
    });
    document.getElementById('fbDel').addEventListener('click', () => {
      const ids = getSelectedIds();
      if (ids.length) deleteShapes(ids);
    });
    document.getElementById('fbClose')?.addEventListener('click', () => selectShape(null));
  }

  function getSelectedIds() {
    const ids = [...selectedIds].filter(id => findLine(id)?.ticker === ticker);
    if (!ids.length && selectedId && findLine(selectedId)?.ticker === ticker) return [selectedId];
    return ids;
  }
  function syncDrawerSelection() {
    const box = document.getElementById('wbLines');
    if (!box) return;
    box.querySelectorAll('.wl[data-id]').forEach(el => {
      el.classList.toggle('is-sel', selectedIds.has(el.dataset.id));
    });
  }
  function selectShape(id, opts = {}) {
    if (!id) {
      selectedIds.clear();
      selectedId = null;
    } else if (opts.toggle) {
      if (selectedIds.has(id)) {
        selectedIds.delete(id);
        selectedId = [...selectedIds].pop() || null;
      } else {
        selectedIds.add(id);
        selectedId = id;
      }
    } else {
      selectedIds = new Set([id]);
      selectedId = id;
    }
    rebuildPriceLines();
    syncDrawerSelection();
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
    const ids = getSelectedIds();
    const l = selectedId ? findLine(selectedId) : (ids.length ? findLine(ids[ids.length - 1]) : null);
    if (!l || l.ticker !== ticker) {
      bar.classList.remove('show');
      bottomBar?.classList.remove('editing');
      return;
    }
    bar.classList.add('show');
    bottomBar?.classList.add('editing');
    const isMulti = ids.length >= 2;
    document.getElementById('fbType').textContent = isMulti ? `${ids.length}개 선택` : (U.TYPE_LABEL[l.type] || l.type);
    const editBtn = document.getElementById('fbEdit');
    if (editBtn) editBtn.textContent = isMulti ? '그룹화 (Ctrl+G)' : '상세';
    const vw = E.normView(l);
    const fbView = document.getElementById('fbView');
    if (fbView) {
      // 횡보는 박스·채널에서만 보인다
      const shp = E.normShape(l);
      fbView.querySelectorAll('option').forEach(o => {
        const ok = E.viewAllowedForShape(o.value, shp) || o.value === vw;
        o.hidden = !ok; o.disabled = !ok;
      });
      fbView.value = vw;
    }
    const fbExitWrap = document.getElementById('fbExitWrap');
    const fbExit = document.getElementById('fbExit');
    if (fbExitWrap) fbExitWrap.style.display = E.viewHasExit(vw) ? '' : 'none';
    if (fbExit) fbExit.checked = !!l.exit;
    const fbThesis = document.getElementById('fbThesis');
    if (fbThesis) fbThesis.value = l.thesis_id || '';
    const noteEl = document.getElementById('fbNote');
    if (document.activeElement !== noteEl) noteEl.value = E.shapeDescription(l);
    const col = shapeColor(l);
    bar.querySelectorAll('.fb-col').forEach(b => b.classList.toggle('active', b.dataset.fbc.toLowerCase() === col.toLowerCase()));
    const extBtn = document.getElementById('fbExtend');
    const canExt = ['trend', 'ray', 'zone', 'channel', 'channel2', 'fib', 'fibext'].includes(l.type);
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
  function channelGeom(l, X, Y, paneW, isLogAllowed = logMode) {
    if (!l.p1 || !l.p2) return null;
    const x1 = X(l.p1.time), y1 = Y(l.p1.price), x2 = X(l.p2.time), y2 = Y(l.p2.price);
    if ([x1, y1, x2, y2].some(v => v === null || !isFinite(v))) return null;
    const isLog = !!(isLogAllowed && l.p1.price > 0 && l.p2.price > 0);
    const ratio = channelMultiplier(l, isLog);
    const off = (l.offset !== undefined && l.offset !== null)
      ? l.offset
      : (l.ratio && l.p1.price > 0 ? l.p1.price * (l.ratio - 1) : 0);

    const p1b = isLog ? l.p1.price * ratio : l.p1.price + off;
    const p2b = isLog ? l.p2.price * ratio : l.p2.price + off;
    const y1b = Y(p1b), y2b = Y(p2b);
    if (y1b === null || y2b === null || !isFinite(y1b) || !isFinite(y2b)) return null;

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
      if (y1c !== null && y2c !== null && isFinite(y1c) && isFinite(y2c)) {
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
    const { paneW, paneH } = getPaneDims();
    return pt.x >= 0 && pt.x <= paneW && pt.y >= 0 && pt.y <= paneH;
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
    return { idx, time: dateForCurIdx(idx), price: roundP(ticker, pr), x: pt.x, y: pt.y };
  }

  // ---------- 핸들(조절점) 계산 및 히트 판정 ----------
  function getHandles(l) {
    const { paneW, ts } = getPaneDims();
    const X = (d) => ts.logicalToCoordinate(idxForCurDate(d));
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
    if (l.type === 'fibext' && l.p1 && l.p2 && l.p3) {
      const x1 = X(l.p1.time), y1 = Y(l.p1.price), x2 = X(l.p2.time), y2 = Y(l.p2.price), x3 = X(l.p3.time), y3 = Y(l.p3.price);
      if ([x1, y1, x2, y2, x3, y3].some(v => v === null)) return [];
      return [
        { k: 'p1', x: x1, y: y1, cursor: 'grab' },
        { k: 'p2', x: x2, y: y2, cursor: 'grab' },
        { k: 'p3', x: x3, y: y3, cursor: 'grab' },
      ];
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

  function hitTestShapes(px, py, opts) {
    const {
      lines = [], ticker: sym = '', dates = [], isWeekly = false,
      ts, candle: candleS, paneW = 0, canLog = true, maxD = 10,
    } = opts || {};
    if (!lines.length || !ts || !candleS || paneW <= 0) return null;
    const X = (d) => ts.logicalToCoordinate(dateToLogical(d, dates, isWeekly, sym));
    const Y = (p) => candleS.priceToCoordinate(p);
    let best = null, bestD = maxD;

    for (const l of lines) {
      let d = 999;
      if (l.type === 'hline') {
        const y = Y(l.price); if (y !== null && isFinite(y)) d = Math.abs(py - y);
      } else if ((l.type === 'trend' || l.type === 'ray') && l.p1 && l.p2) {
        const x1 = X(l.p1.time), y1 = Y(l.p1.price), x2 = X(l.p2.time), y2 = Y(l.p2.price);
        if (![x1, y1, x2, y2].some(v => v === null || !isFinite(v))) {
          let xe = x2, ye = y2;
          if ((l.type === 'ray' || l.extend) && x2 !== x1) { xe = paneW; ye = y1 + (y2 - y1) * (xe - x1) / (x2 - x1); }
          d = ptSegDist(px, py, x1, y1, xe, ye);
        }
      } else if (l.type === 'channel' || l.type === 'channel2') {
        const g = channelGeom(l, X, Y, paneW, canLog);
        if (g) {
          d = Math.min(ptSegDist(px, py, g.x1, g.y1, g.xe, g.ye), ptSegDist(px, py, g.x1, g.y1b, g.xe, g.yeb));
          if (l.type === 'channel2' && g.y1c !== undefined) {
            d = Math.min(d, ptSegDist(px, py, g.x1, g.y1c, g.xe, g.yec));
          }
        }
      } else if (l.type === 'zone') {
        const x1 = X(l.t1), x2r = X(l.t2), yT = Y(Math.max(l.top, l.bottom)), yB = Y(Math.min(l.top, l.bottom));
        if (![x1, x2r, yT, yB].some(v => v === null || !isFinite(v))) {
          const x2 = l.extend ? paneW : x2r;
          if (px >= Math.min(x1, x2) - 4 && px <= Math.max(x1, x2) + 4 && py >= yT - 4 && py <= yB + 4) d = 5;
        }
      } else if (l.type === 'triangle' && Array.isArray(l.points) && l.points.length >= 3) {
        const pts = l.points.slice(0, 3).map(p => ({ x: X(p.time), y: Y(p.price) }));
        if (!pts.some(p => p.x === null || p.y === null || !isFinite(p.x) || !isFinite(p.y))) {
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
      } else if (l.type === 'fib' && l.p1 && l.p2) {
        const x1 = X(l.p1.time), x2 = X(l.p2.time);
        if (x1 !== null && x2 !== null && isFinite(x1) && isFinite(x2)) {
          const lx = Math.min(x1, x2), rx = l.extend ? paneW : Math.max(x1, x2);
          if (px >= lx - 4 && px <= rx + 4) {
            for (const lv of FIB_LEVELS) {
              const y = Y(l.p2.price + (l.p1.price - l.p2.price) * lv);
              if (y !== null && isFinite(y)) d = Math.min(d, Math.abs(py - y));
            }
          }
        }
      } else if (l.type === 'fibext' && l.p1 && l.p2 && l.p3) {
        const x1 = X(l.p1.time), y1 = Y(l.p1.price), x2 = X(l.p2.time), y2 = Y(l.p2.price), x3 = X(l.p3.time), y3 = Y(l.p3.price);
        if (![x1, y1, x2, y2, x3, y3].some(v => v === null || !isFinite(v))) {
          d = Math.min(ptSegDist(px, py, x1, y1, x2, y2), ptSegDist(px, py, x2, y2, x3, y3));
          const lx = x3;
          const rx = l.extend === false ? Math.max(x3 + 120, x1, x2, x3) : paneW;
          if (px >= Math.min(lx, rx) - 4 && px <= Math.max(lx, rx) + 4) {
            for (const lv of FIB_EXT_LEVELS) {
              const pr = fibExtPrice(l.p1.price, l.p2.price, l.p3.price, lv, canLog);
              const y = Y(pr);
              if (y !== null && isFinite(y)) d = Math.min(d, Math.abs(py - y));
            }
          }
        }
      }
      if (d < bestD) { bestD = d; best = l; }
    }
    return best;
  }

  function hitTest(px, py, maxD = 10) {
    const { paneW, ts } = getPaneDims();
    return hitTestShapes(px, py, {
      lines: tickerLines(), ticker, dates: curDates, isWeekly: tf === 'W',
      ts, candle, paneW, canLog: logMode, maxD,
    });
  }

  // ---------- 포인터 드래그 (선택 · Ctrl 다중선택 · 끝점 수정 · 몸통 이동) ----------
  function onPointerDown(e) {
    if (e.button !== 0 || tool !== 'none') return;
    hideCtxMenu();
    const pt = localPt(e);
    if (!inPane(pt)) return;

    const isTouch = e.pointerType === 'touch';
    const isMultiMod = e.ctrlKey || e.metaKey;

    // Ctrl/Cmd + 클릭: 도형 다중 선택 토글 (드래그 방해 없이 깔끔하게 선택)
    if (isMultiMod) {
      const hitMulti = hitTest(pt.x, pt.y, isTouch ? 18 : 11);
      if (hitMulti) {
        e.stopPropagation(); e.preventDefault();
        selectShape(hitMulti.id, { toggle: true });
        const cnt = getSelectedIds().length;
        if (cnt >= 2) showCtxToast(`${cnt}개 선 선택됨 · Ctrl+G로 그룹화하거나 우클릭해 편집하세요`);
      }
      return;
    }

    // 1) 선택된 도형의 조절점(핸들) 먼저 검사 (터치 화면은 반경 22px로 넉넉하게)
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
    if (selectedId || selectedIds.size) selectShape(null);
  }

  function hideShapeTip() {
    const tip = document.getElementById('tvShapeTip');
    if (tip) tip.classList.remove('show');
  }
  function showShapeTip(l, pt) {
    const tip = document.getElementById('tvShapeTip');
    if (!tip || !l || !wrap) return;
    const desc = E.shapeDescription(l);
    const rLbl = E.lineTagShort(l);
    const grpTxt = l.group_name ? ` · ${l.group_name}` : (l.group_id ? ' · 묶음 수렴' : '');
    tip.innerHTML = `<div class="st-role">[${esc(rLbl)}${esc(grpTxt)}] ${esc(U.TYPE_LABEL[l.type] || l.type)}</div>${desc ? `<div class="st-desc">${esc(desc)}</div>` : ''}`;
    tip.classList.add('show');
    const maxL = Math.max(8, wrap.clientWidth - tip.offsetWidth - 12);
    const maxT = Math.max(8, wrap.clientHeight - tip.offsetHeight - 12);
    tip.style.left = `${Math.max(8, Math.min(maxL, pt.x + 14))}px`;
    tip.style.top = `${Math.max(8, Math.min(maxT, pt.y - tip.offsetHeight - 10))}px`;
  }

  function onPointerMove(e) {
    const pt = localPt(e);
    if (drag) {
      hideShapeTip();
      const dist = Math.hypot(pt.x - drag.startX, pt.y - drag.startY);
      if (dist > 3) drag.moved = true;
      if (!drag.moved) return;
      const cur = toPoint(pt, drag.mode === 'handle');
      if (!cur) return;
      applyDrag(cur);
      return;
    }
    if (tool !== 'none' || !wrap) { hoverShapeId = null; hideShapeTip(); return; }
    if (!inPane(pt)) { wrap.style.cursor = ''; hoverShapeId = null; hideShapeTip(); return; }
    const hh = hitHandle(pt.x, pt.y);
    if (hh) { wrap.style.cursor = hh.handle.cursor; hoverShapeId = hh.line.id; showShapeTip(hh.line, pt); return; }
    const hit = hitTest(pt.x, pt.y);
    hoverShapeId = hit ? hit.id : null;
    wrap.style.cursor = hit ? (hit.type === 'hline' ? 'ns-resize' : 'move') : '';
    if (hit) showShapeTip(hit, pt); else hideShapeTip();
  }

  function applyDrag(cur) {
    const o = drag.orig, d = clone(o);
    const dIdx = cur.idx - drag.startPt.idx;
    const dPrice = cur.price - drag.startPt.price;
    const canLogShift = logMode && drag.startPt.price > 0 && cur.price > 0;
    const mult = canLogShift ? (cur.price / drag.startPt.price) : 1;
    const shiftPrice = (p) => roundP(ticker, canLogShift && p > 0 ? p * mult : p + dPrice);
    const shiftTime = (t) => dateForCurIdx(idxForCurDate(t) + dIdx);

    if (drag.mode === 'handle') {
      if (d.type === 'hline') {
        d.price = cur.price;
      } else if (d.type === 'trend' || d.type === 'ray' || d.type === 'fib') {
        if (drag.key === 'p1') d.p1 = { time: cur.time, price: cur.price };
        if (drag.key === 'p2') d.p2 = { time: cur.time, price: cur.price };
      } else if (d.type === 'fibext') {
        if (drag.key === 'p1') d.p1 = { time: cur.time, price: cur.price };
        if (drag.key === 'p2') d.p2 = { time: cur.time, price: cur.price };
        if (drag.key === 'p3') d.p3 = { time: cur.time, price: cur.price };
      } else if (d.type === 'channel' || d.type === 'channel2') {
        if (drag.key === 'p1') d.p1 = { time: cur.time, price: cur.price };
        else if (drag.key === 'p2') d.p2 = { time: cur.time, price: cur.price };
        else if (drag.key === 'off' || drag.key === 'off2') {
          const i1 = idxForCurDate(d.p1.time), i2 = idxForCurDate(d.p2.time);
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
      } else if (d.type === 'trend' || d.type === 'ray' || d.type === 'channel' || d.type === 'channel2' || d.type === 'fib' || d.type === 'fibext') {
        d.p1 = { time: shiftTime(o.p1.time), price: shiftPrice(o.p1.price) };
        d.p2 = { time: shiftTime(o.p2.time), price: shiftPrice(o.p2.price) };
        if (d.type === 'fibext' && o.p3) {
          d.p3 = { time: shiftTime(o.p3.time), price: shiftPrice(o.p3.price) };
        }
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
    if (tool === 'fibext') {
      pending.push(p);
      if (pending.length === 1) document.getElementById('tvModeBanner').textContent = '추세기반 피보나치 확장 2/3: 추세 끝점(2번 점)을 클릭하세요. (Esc 취소)';
      else if (pending.length === 2) document.getElementById('tvModeBanner').textContent = '추세기반 피보나치 확장 3/3: 되돌림 끝점(3번 점)을 클릭하세요. (Esc 취소)';
      else {
        const [a, b, c] = pending; pending = [];
        if (a.price === b.price) { alert('1번 점과 2번 점의 가격이 같으면 피보나치 확장을 계산할 수 없어요.'); return; }
        createShape({
          ticker, type: 'fibext',
          p1: { time: a.time, price: a.price },
          p2: { time: b.time, price: b.price },
          p3: { time: c.time, price: c.price },
          extend: true,
          role: 'target',
          color: FIB_EXT_GRAY,
        });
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
    syncCrosshair('main', param);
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
    document.getElementById('tvStats').innerHTML = `
      <span>52주고 <b class="${st.fromHigh52 >= -5 ? 'up' : 'down'}">${E.fmtPct(st.fromHigh52)}</b></span>
      <span>200일선 <b class="${st.vs200 >= 0 ? 'up' : 'down'}">${E.fmtPct(st.vs200)}</b></span>`;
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
    renderIndicatorLegend(bar);
  }

  function getPortfolioTickers() {
    try {
      const pf = JSON.parse(localStorage.getItem('cr_portfolio_v2_mig') || 'null') || S.DEFAULT_PORTFOLIO;
      const hs = Array.isArray(pf?.holdings) ? pf.holdings : [];
      return hs.map(h => E.resolveSymbol(h.ticker)).filter(t => t && S.UNIVERSE[t]);
    } catch { return []; }
  }

  function buildDynamicWatchSections() {
    const ledger = S.LEDGER || {};
    const theses = ledger.theses || [];
    const judgments = ledger.stock_role_judgments || [];
    const jBySym = Object.fromEntries(judgments.map(j => [String(j.symbol || '').toUpperCase(), j]));
    const sections = [];
    const placedInPrimary = new Set();

    // 0) 내 선이 있는 종목 (맨 위 고정 · 역할 PRUNE 포함 · 시세 없으면 '시세 없음')
    const lineTks = [...new Set((api.getLines() || []).map(l => E.resolveSymbol(l.ticker)).filter(Boolean))].sort();
    if (lineTks.length) {
      sections.push({ id: 'sec_mylines', title: '내 선이 있는 종목', items: lineTks, allowNoData: true });
    }

    // 1) 보유 포트폴리오 (실제 로컬 보유 종목)
    const pfTks = [...new Set(getPortfolioTickers())];
    if (pfTks.length) {
      sections.push({ id: 'sec_portfolio', title: '보유 포트폴리오', items: pfTks });
    }

    // 1-A) V3 리포트 본문 자동 연동 (선물·거시 / 종목) + 재료 소멸·논리 변경 자동 제외
    const RW = S.REPORT_WATCH || null;
    const isMacroProtected = (t) => {
      const sym = E.resolveSymbol(t);
      if (!sym) return false;
      if (E.INDICATOR_TICKERS && E.INDICATOR_TICKERS.has(sym)) return true;
      if (['NQ=F', 'ES=F', 'RTY=F', 'YM=F', 'NG', 'USDJPY', 'MOVE', 'VIX3M', 'BKLN', 'BIZD', 'KRE', 'RSP'].includes(sym)) return true;
      return S.UNIVERSE[sym]?.group === '해외선물 · 거시 기준';
    };
    const prunedByReport = new Set(
      ((RW && RW.pruned_tickers) || []).map(t => E.resolveSymbol(t)).filter(t => t && !isMacroProtected(t))
    );
    if (RW) {
      const addRwSection = (id, title, list) => {
        if (!Array.isArray(list) || !list.length) return;
        const items = [];
        const notes = {};
        for (const it of list) {
          const t = E.resolveSymbol(typeof it === 'string' ? it : it.ticker);
          if (!t || items.includes(t)) continue;
          items.push(t);
          if (typeof it === 'object' && it.note) notes[t] = it.note;
        }
        if (items.length) {
          sections.push({ id, title, items, allowNoData: true, notes });
          items.forEach(t => placedInPrimary.add(t));
        }
      };
      addRwSection('sec_report_futures', '본문 등장 · 선물 / 거시', RW.futures);
      addRwSection('sec_report_stocks', '본문 등장 · 종목', RW.stocks);
    }

    // 1-B) 주간 후보 (2026-12-14 · 주간 → 데일리 넘김): 만료된 예측은 숨기고 살아 있는 항목만 표시
    const HO = S.HANDOFF || null;
    if (HO && HO.rows) {
      const noteOf = t => {
        const r = HO.rows[t] || {};
        return [r.label, ...(r.notes || [])].filter(Boolean).join(' · ');
      };
      const mk = (id, title, arr) => {
        const items = [...new Set((arr || []).map(t => E.resolveSymbol(t) || t))].filter(t => !prunedByReport.has(t));
        if (items.length) sections.push({ id, title, items, allowNoData: true, notes: Object.fromEntries(items.map(t => [t, noteOf(t)])) });
      };
      const todayRef = S.END || '';
      const preds = (HO.predictions || []).filter(p => p && p.ticker && (!todayRef || !p.deadline || String(p.deadline) > todayRef));
      if (preds.length) {
        const items = [...new Set(preds.map(p => E.resolveSymbol(p.ticker) || p.ticker))];
        const notes = {};
        preds.forEach(p => { const t = E.resolveSymbol(p.ticker) || p.ticker; notes[t] = [notes[t], `예측 ${p.op || ''} ${p.target ?? ''} · 만기 ${String(p.deadline || '').slice(5).replace('-', '/')}`].filter(Boolean).join(' · '); });
        sections.push({ id: 'sec_handoff_pred', title: '주간 예측', items, allowNoData: true, notes });
      }
      mk('sec_handoff_alive', '주간 후보 · 살아 있음', HO.alive);
      mk('sec_handoff_observing', '주간 후보 · 깨짐 관찰', HO.observing);
      mk('sec_handoff_returned', '주간 후보 · 복귀', HO.returned);
      mk('sec_handoff_past', '지난 후보', HO.past);
    }

    // 2) 활성 방향성 시나리오별 관찰 후보 (ledger.json theses 기반 동적 생성 — 하드코딩 없음)
    const dirLabel = { LONG: '롱', SHORT: '숏', NEUTRAL: '관망' };
    for (const th of theses) {
      if (th.role === 'WATCH_AXIS') continue;
      const tks = [];
      for (const st of (th.target_stocks || [])) {
        const sym = E.resolveSymbol(st.ticker);
        if (sym && S.UNIVERSE[sym] && !prunedByReport.has(sym) && !placedInPrimary.has(sym) && !tks.includes(sym)) tks.push(sym);
      }
      for (const j of judgments) {
        if (j.linked_thesis_id === th.id && (j.role_verdict === 'LONG_ACTIONABLE' || j.role_verdict === 'SHORT_ACTIONABLE')) {
          const sym = E.resolveSymbol(j.symbol);
          if (sym && S.UNIVERSE[sym] && !prunedByReport.has(sym) && !placedInPrimary.has(sym) && !tks.includes(sym)) tks.push(sym);
        }
      }
      if (tks.length) {
        const dTag = dirLabel[th.direction] || '';
        const title = `${th.target_scope || th.id}${dTag ? ` (${dTag})` : ''}`;
        sections.push({ id: `sec_${th.id}`, title, items: tks });
        tks.forEach(t => placedInPrimary.add(t));
      }
    }

    // 3) 온도계 (stock_role_judgments 기반 동적 수집)
    const thermoTks = judgments
      .filter(j => j.role_verdict === 'THERMOMETER' && S.UNIVERSE[j.symbol] && !prunedByReport.has(j.symbol) && !placedInPrimary.has(j.symbol))
      .map(j => j.symbol);
    if (thermoTks.length) {
      sections.push({ id: 'sec_thermometer', title: '온도계', items: thermoTks });
      thermoTks.forEach(t => placedInPrimary.add(t));
    }

    // 4) 보류 (돌파·눌림 대기)
    const watchTks = judgments
      .filter(j => j.role_verdict === 'WATCH_ONLY' && S.UNIVERSE[j.symbol] && !prunedByReport.has(j.symbol) && !placedInPrimary.has(j.symbol))
      .map(j => j.symbol);
    if (watchTks.length) {
      sections.push({ id: 'sec_watch_only', title: '보류 (돌파·눌림 대기)', items: watchTks });
      watchTks.forEach(t => placedInPrimary.add(t));
    }

    // 5) 거시 · 해외선물 및 미분류 종목 (S.UNIVERSE 나머지)
    const restByGroup = {};
    for (const [t, u] of Object.entries(S.UNIVERSE)) {
      if (placedInPrimary.has(t)) continue;
      if (prunedByReport.has(t) || jBySym[t]?.role_verdict === 'PRUNE') continue;
      const g = u.group || '기타';
      (restByGroup[g] = restByGroup[g] || []).push(t);
    }
    for (const [g, ts] of Object.entries(restByGroup)) {
      sections.push({ id: `sec_u_${g}`, title: g, items: ts });
    }

    // 5-B) 재료 소멸 · 자동 제외 (기본 접힘 · 최근 14일 제외 이력)
    if (RW && Array.isArray(RW.dropped) && RW.dropped.length) {
      const items = [];
      const notes = {};
      for (const d of RW.dropped) {
        const t = E.resolveSymbol(d.ticker);
        if (!t || items.includes(t)) continue;
        items.push(t);
        notes[t] = [d.reason || '자동 제외', d.dropped_at ? d.dropped_at.slice(5).replace('-', '/') : ''].filter(Boolean).join(' · ');
      }
      if (items.length) {
        sections.push({ id: 'sec_report_dropped', title: '재료 소멸 · 자동 제외', items, allowNoData: true, notes, defaultCollapsed: true });
      }
    }

    // 6) 검색할 때는 위 묶음에 없는 종목(관찰 대상 아님 등)도 모두 찾는다
    if (searchQuery) {
      const shown = new Set(sections.flatMap(s => s.items));
      const others = Object.keys(S.UNIVERSE).filter(t => !shown.has(t));
      if (others.length) sections.push({ id: 'sec_search_others', title: '그 밖의 종목', items: others });
    }
    return sections;
  }

  function renderWatchlist() {
    const lines = api.getLines();
    const counts = {};
    lines.forEach(l => counts[l.ticker] = (counts[l.ticker] || 0) + 1);

    const sections = buildDynamicWatchSections();
    const navOrder = [];
    const navSeen = new Set();

    const html = sections.map(sec => {
      const ts = sec.items.filter(t => {
        const u = S.UNIVERSE[t];
        if (!u && !sec.allowNoData) return false;
        if (!searchQuery) return true;
        return t.toLowerCase().includes(searchQuery) || ((u && u.name) || '').toLowerCase().includes(searchQuery);
      });
      if (!ts.length) return '';
      const isCol = !searchQuery && (wlCollapsed[sec.id] !== undefined ? !!wlCollapsed[sec.id] : !!sec.defaultCollapsed);
      if (!isCol) {
        for (const t of ts) {
          if (!navSeen.has(t)) { navSeen.add(t); navOrder.push(t); }
        }
      }
      return `
      <div class="tv-wgroup ${isCol ? 'is-collapsed' : ''}" data-sec="${esc(sec.id)}">
        <button type="button" class="tv-wgroup-head" data-sec-toggle="${esc(sec.id)}">
          <span class="tv-wgroup-left">
            <span class="tv-wgroup-chev">⌄</span>
            <span class="tv-wgroup-title">${esc(sec.title)}</span>
          </span>
          <span class="tv-gpill">${ts.length}</span>
        </button>
        <div class="tv-wgroup-body">
          ${ts.map(t => {
            const u = S.UNIVERSE[t];
            const bs = u ? getDailyBars(t) : [];
            if (!u || !bs.length) {
              const cnt0 = counts[t] || 0;
              return `
            <div class="tv-wrow is-nodata" title="시세가 없어 차트를 열 수 없어요">
              <div class="tv-wleft">
                <div class="tv-wtk"><b>${esc(t)}</b>${cnt0 ? `<i class="tv-blue-dot" title="내 작도 ${cnt0}개"></i>` : ''}</div>
                <div class="tv-wname">${esc((u && u.name) || '')}</div>
                ${sec.notes && sec.notes[t] ? `<div class="tv-wnote" title="${esc(sec.notes[t])}">${esc(sec.notes[t])}</div>` : ''}
              </div>
              <div class="tv-wcell tv-wp muted">시세 없음</div>
              <div class="tv-wcell tv-wchg"></div>
              <div class="tv-wcell tv-wc"></div>
            </div>`;
            }
            const last = bs[bs.length - 1], prev = bs[bs.length - 2] || last;
            const close = last ? last.close : 0;
            const diff = last && prev ? (last.close - prev.close) : 0;
            const chg = prev && prev.close ? (diff / prev.close) * 100 : 0;
            const d = dec(t);
            const cnt = counts[t] || 0;
            const tone = diff >= 0 ? 'up' : 'down';
            const diffStr = `${diff > 0 ? '+' : ''}${E.fmtNum(diff, Math.min(d, 2))}`;
            const pxStr = E.fmtNum(close, d);
            return `
            <div class="tv-wrow ${t === ticker ? 'active' : ''}" data-wt="${esc(t)}">
              <div class="tv-wleft">
                <div class="tv-wtk">
                  <b>${esc(t)}</b>
                  ${cnt ? `<i class="tv-blue-dot" title="내 작도 ${cnt}개"></i>` : ''}
                </div>
                <div class="tv-wname">${esc(u.name)}</div>
                ${sec.notes && sec.notes[t] ? `<div class="tv-wnote" title="${esc(sec.notes[t])}">${esc(sec.notes[t])}</div>` : ''}
              </div>
              <div class="tv-wcell tv-wp">${pxStr}</div>
              <div class="tv-wcell tv-wchg ${tone}">${diffStr}</div>
              <div class="tv-wcell tv-wc ${tone}">${E.fmtPct(chg, 2)}</div>
            </div>`;
          }).join('')}
        </div>
      </div>`;
    }).join('');

    visibleWatchTickers = navOrder;
    const btnFold = document.getElementById('btnFoldAll');
    if (btnFold) {
      const allCol = sections.length > 0 && sections.every(s => !!wlCollapsed[s.id]);
      btnFold.textContent = allCol ? '모두 펼치기' : '모두 접기';
    }
    const el = document.getElementById('tvWatchList');
    el.innerHTML = html || '<div class="muted small" style="padding:14px">검색 결과가 없어요.</div>';
    el.querySelectorAll('[data-sec-toggle]').forEach(btn => btn.addEventListener('click', () => {
      const sid = btn.dataset.secToggle;
      wlCollapsed[sid] = !wlCollapsed[sid];
      try { localStorage.setItem(KEY_WL_COLLAPSED, JSON.stringify(wlCollapsed)); } catch (_) {}
      renderWatchlist();
    }));
    el.querySelectorAll('[data-wt]').forEach(r => r.addEventListener('click', () => setTicker(r.dataset.wt)));
  }

  function renderMiniVerdict() {
    const el = document.getElementById('tvMiniVerdict');
    if (!el) return;
    const u = S.UNIVERSE[ticker];
    if (!u) { el.innerHTML = ''; return; }
    const bs = getDailyBars(ticker);
    const last = bs[bs.length - 1], prev = bs[bs.length - 2] || last;
    const close = last ? last.close : 0;
    const chg = prev && prev.close ? (close / prev.close - 1) * 100 : 0;
    const tone = chg >= 0 ? 'up' : 'down';

    const ledger = S.LEDGER || {};
    const j = (ledger.stock_role_judgments || []).find(x => String(x.symbol || '').toUpperCase() === ticker);
    const th = j?.linked_thesis_id ? (ledger.theses || []).find(t => t.id === j.linked_thesis_id) : null;

    let badgeHtml = '';
    let ruleLabel = '기준';
    let ruleText = '';
    let reasonText = '';
    if (j) {
      badgeHtml = U.roleBadge ? U.roleBadge(j.role_verdict) : `<span class="chip">${esc(j.role_verdict)}</span>`;
      reasonText = j.role_reason || '';
      if (j.role_verdict === 'LONG_ACTIONABLE' || j.role_verdict === 'SHORT_ACTIONABLE') {
        ruleLabel = '철회 조건:';
        ruleText = j.downgrade_trigger || j.role_reason || '';
      } else {
        ruleLabel = '승격 조건:';
        ruleText = j.upgrade_trigger || j.signal_link || j.role_reason || '';
      }
    } else {
      badgeHtml = `<span class="role-badge rb-thermo">${esc(u.badge || '거시/선물')}</span>`;
      ruleLabel = '추적 축:';
      const thHit = (ledger.theses || []).find(t => (t.target_stocks || []).some(st => st.ticker === ticker));
      reasonText = thHit ? (thHit.premise || '') : `${u.group || '거시·선물'} 기준 지표로 시장 국면과 방향을 판독해요.`;
      ruleText = thHit ? thHit.invalidation_rule : '주요 지지·저항 가격선 돌파/이탈 여부를 추적해요.';
    }

    el.classList.toggle('is-collapsed', mvCollapsed);
    el.style.setProperty('--mv-h', `${mvHeight}px`);
    const mvSplit = document.getElementById('tvMvSplit');
    if (mvSplit) mvSplit.classList.toggle('is-hidden', mvCollapsed);

    el.innerHTML = `
      <div class="tv-mv-head">
        <div class="tv-mv-sym"><b>${esc(ticker)}</b><span>${esc(u.name)}</span></div>
        <div class="tv-mv-hright">
          <div class="tv-mv-px">${E.fmtPrice(ticker, close)} <span class="${tone}">${E.fmtPct(chg, 2)}</span></div>
          <button type="button" class="tv-mv-toggle" id="btnMvCollapse" title="${mvCollapsed ? '판정 카드 펼치기' : '판정 카드 접기'}">${mvCollapsed ? '▴' : '▾'}</button>
        </div>
      </div>
      <div class="tv-mv-body">
        <div class="tv-mv-meta">
          ${badgeHtml}
          ${th ? `<span class="tv-mv-thesis" title="${esc(th.title || th.id)}">${esc(th.target_scope || th.id)}</span>` : `<span class="tv-mv-thesis">${esc(u.group || '')}</span>`}
        </div>
        ${reasonText ? `<p class="tv-mv-reason">${esc(reasonText)}</p>` : ''}
        <div class="tv-mv-rule"><b>${ruleLabel}</b>${esc(ruleText)}</div>
      </div>`;

    document.getElementById('btnMvCollapse')?.addEventListener('click', () => {
      mvCollapsed = !mvCollapsed;
      try { localStorage.setItem(KEY_MV_COLLAPSED, mvCollapsed ? '1' : '0'); } catch (_) {}
      renderMiniVerdict();
    });
  }

  // ---------- 공용 작도 렌더러 (Single Source of Truth · 작업대 & 본문 chart_single 100% 동일) ----------
  function drawLabelOn(c2d, text, x, y, col, active = false, darkFlag = isDark(), tc = themeColors()) {
    const t = text.length > 26 ? text.slice(0, 25) + '…' : text;
    c2d.save();
    c2d.font = '10.5px Pretendard, Malgun Gothic, sans-serif';
    c2d.globalAlpha = active ? 1.0 : 0.68;
    const w = c2d.measureText(t).width + 10;
    const yy = Math.max(16, y);
    c2d.fillStyle = darkFlag
      ? (active ? 'rgba(23,24,27,0.92)' : 'rgba(23,24,27,0.62)')
      : (active ? 'rgba(255,255,255,0.92)' : 'rgba(255,255,255,0.68)');
    c2d.fillRect(x - 2, yy - 12, w, 16);
    c2d.strokeStyle = tc.lblBd || tc.border || '#E6E5E0';
    c2d.lineWidth = active ? 1 : 0.6;
    c2d.strokeRect(x - 2, yy - 12, w, 16);
    c2d.fillStyle = col;
    c2d.fillText(t, x + 3, yy - 1);
    c2d.restore();
  }

  function renderShapesToCanvas(c2d, opts) {
    const {
      lines = [], ticker: sym = '', dates = [], isWeekly = false,
      ts, candle: candleS, paneW = 0, paneH = 0, canLog = true,
      selectedId: selId = null, selectedIds: selIds = null, highlightId: hiId = null, hoverId: hovId = null,
      dragDraft: draftObj = null, showLabels: lblOn = false,
      isDark: darkFlag = isDark(), themeColors: tc = themeColors(),
      getHandlesFn = null,
    } = opts || {};
    if (!c2d || !lines.length || !ts || !candleS || paneW <= 0 || paneH <= 0) return;

    const Xd = (d) => ts.logicalToCoordinate(dateToLogical(d, dates, isWeekly, sym));
    const Y  = (p) => candleS.priceToCoordinate(p);
    const drawLbl = (txt, lx, ly, col, act) => drawLabelOn(c2d, txt, lx, ly, col, act, darkFlag, tc);

    // 묶인 사선 쌍(수렴/채널) 사이를 옅게 칠하기
    const groupedPairs = {};
    for (const l of lines) {
      if (l.group_id && (l.type === 'ray' || l.type === 'trend') && l.p1 && l.p2) {
        (groupedPairs[l.group_id] = groupedPairs[l.group_id] || []).push(l);
      }
    }
    for (const [gid, pair] of Object.entries(groupedPairs)) {
      if (pair.length !== 2) continue;
      const [a, b] = pair;
      const ax1 = Xd(a.p1.time), ay1 = Y(a.p1.price), ax2 = Xd(a.p2.time), ay2 = Y(a.p2.price);
      const bx1 = Xd(b.p1.time), by1 = Y(b.p1.price), bx2 = Xd(b.p2.time), by2 = Y(b.p2.price);
      if ([ax1, ay1, ax2, ay2, bx1, by1, bx2, by2].some(v => v === null || !isFinite(v))) continue;
      if (ax2 === ax1 || bx2 === bx1) continue;
      const ma = (ay2 - ay1) / (ax2 - ax1), mb = (by2 - by1) / (bx2 - bx1);
      const xStart = Math.max(Math.min(ax1, ax2), Math.min(bx1, bx2));
      let xEnd = paneW;
      if (Math.abs(ma - mb) > 1e-6) {
        const xCross = ((by1 - mb * bx1) - (ay1 - ma * ax1)) / (ma - mb);
        if (xCross > xStart && xCross < paneW) xEnd = xCross;
      }
      if (xEnd <= xStart) continue;
      const yaS = ay1 + ma * (xStart - ax1), ybS = by1 + mb * (xStart - bx1);
      const yaE = ay1 + ma * (xEnd - ax1), ybE = by1 + mb * (xEnd - bx1);
      const col = shapeColor(a);
      const act = pair.some(m => m.id === selId || (selIds && selIds.has(m.id)) || m.id === hiId || m.id === hovId);
      c2d.save();
      c2d.fillStyle = hexA(col, act ? 0.13 : 0.065);
      c2d.beginPath();
      c2d.moveTo(xStart, yaS);
      c2d.lineTo(xEnd, yaE);
      c2d.lineTo(xEnd, ybE);
      c2d.lineTo(xStart, ybS);
      c2d.closePath();
      c2d.fill();
      if (lblOn) {
        const gLabel = a.group_name ? `[수렴·발산] ${a.group_name}` : '[수렴·발산]';
        const lx = Math.max(8, Math.min(paneW - 120, (xStart + xEnd) / 2 - 20));
        const ly = Math.min(yaS, ybS, yaE, ybE) - 6;
        drawLbl(gLabel, lx, ly, col, act);
      }
      c2d.restore();
    }

    for (const l of lines) {
      const col = shapeColor(l);
      const isSel = l.id === selId || (selIds && selIds.has(l.id));
      const active = isSel || l.id === hiId || l.id === hovId;
      const strokeCol = active ? col : hexA(col, 0.6);
      const fillAlpha = active ? 0.14 : 0.06;
      c2d.lineWidth = active ? 2 : 1.5;
      c2d.strokeStyle = strokeCol;
      c2d.setLineDash([]);
      const lblTxt = E.shapeDescription(l);
      const shortTag = E.lineChartLabel(l);
      const shortSummary = lblTxt ? `[${shortTag}] ${lblTxt.length > 18 ? lblTxt.slice(0, 18) + '…' : lblTxt}` : `[${shortTag}]`;

      if (l.type === 'hline') {
        const y = Y(l.price); if (y === null || !isFinite(y)) continue;
        if (active || (draftObj && draftObj.id === l.id)) {
          c2d.beginPath(); c2d.moveTo(0, y); c2d.lineTo(paneW, y); c2d.stroke();
        }
        if (draftObj && draftObj.id === l.id) {
          drawLbl(E.fmtPrice(sym, l.price), 8, y - 6, col, true);
        } else if (lblOn) {
          drawLbl(shortSummary, 8, y - 6, col, active);
        }
      } else if ((l.type === 'trend' || l.type === 'ray') && l.p1 && l.p2) {
        const x1 = Xd(l.p1.time), y1 = Y(l.p1.price), x2 = Xd(l.p2.time), y2 = Y(l.p2.price);
        if ([x1, y1, x2, y2].some(v => v === null || !isFinite(v))) continue;
        let xe = x2, ye = y2;
        if ((l.type === 'ray' || l.extend) && x2 !== x1) { xe = paneW; ye = y1 + (y2 - y1) * (xe - x1) / (x2 - x1); }
        c2d.beginPath(); c2d.moveTo(x1, y1); c2d.lineTo(xe, ye); c2d.stroke();
        if (lblOn && lblTxt) drawLbl(shortSummary, Math.max(8, x2 + 6), y2 - 8, col, active);
      } else if (l.type === 'channel' || l.type === 'channel2') {
        const g = channelGeom(l, Xd, Y, paneW, canLog);
        if (!g) continue;
        const drawBandDivs = (ya1, yae, yb1, ybe, alphaScale = 1) => {
          // 4등분 점선: 2/4(중심선)은 뚜렷한 점선, 1/4·3/4는 잔점선
          c2d.setLineDash([5, 4]); c2d.globalAlpha = (active ? 0.58 : 0.38) * alphaScale;
          c2d.beginPath(); c2d.moveTo(g.x1, (ya1 + yb1) / 2); c2d.lineTo(g.xe, (yae + ybe) / 2); c2d.stroke();
          c2d.setLineDash([2, 4]); c2d.globalAlpha = (active ? 0.4 : 0.24) * alphaScale;
          c2d.beginPath();
          c2d.moveTo(g.x1, ya1 + (yb1 - ya1) * 0.25); c2d.lineTo(g.xe, yae + (ybe - yae) * 0.25);
          c2d.moveTo(g.x1, ya1 + (yb1 - ya1) * 0.75); c2d.lineTo(g.xe, yae + (ybe - yae) * 0.75);
          c2d.stroke();
          c2d.setLineDash([]); c2d.globalAlpha = 1;
        };
        c2d.fillStyle = hexA(col, fillAlpha);
        c2d.beginPath(); c2d.moveTo(g.x1, g.y1); c2d.lineTo(g.xe, g.ye); c2d.lineTo(g.xe, g.yeb); c2d.lineTo(g.x1, g.y1b); c2d.closePath(); c2d.fill();
        c2d.beginPath(); c2d.moveTo(g.x1, g.y1); c2d.lineTo(g.xe, g.ye); c2d.moveTo(g.x1, g.y1b); c2d.lineTo(g.xe, g.yeb); c2d.stroke();
        drawBandDivs(g.y1, g.ye, g.y1b, g.yeb, 1);

        if (l.type === 'channel2' && g.y1c !== undefined) {
          c2d.fillStyle = hexA(col, active ? 0.09 : 0.04);
          c2d.beginPath(); c2d.moveTo(g.x1, g.y1b); c2d.lineTo(g.xe, g.yeb); c2d.lineTo(g.xe, g.yec); c2d.lineTo(g.x1, g.y1c); c2d.closePath(); c2d.fill();
          c2d.beginPath(); c2d.moveTo(g.x1, g.y1c); c2d.lineTo(g.xe, g.yec); c2d.stroke();
          drawBandDivs(g.y1b, g.yeb, g.y1c, g.yec, 0.9);
        }
        const topLblY = l.type === 'channel2' && g.y2c !== undefined ? Math.min(g.y2, g.y2b, g.y2c) : Math.min(g.y2, g.y2b);
        if (lblOn && lblTxt) drawLbl(shortSummary, Math.max(8, g.x2 + 6), topLblY - 6, col, active);
      } else if (l.type === 'zone') {
        const x1 = Xd(l.t1), x2r = Xd(l.t2), yT = Y(Math.max(l.top, l.bottom)), yB = Y(Math.min(l.top, l.bottom));
        if ([x1, x2r, yT, yB].some(v => v === null || !isFinite(v))) continue;
        const x2 = l.extend ? paneW : x2r;
        const rxL = Math.min(x1, x2), rxW = Math.abs(x2 - x1);
        c2d.fillStyle = hexA(col, fillAlpha);
        c2d.fillRect(rxL, yT, rxW, yB - yT);
        c2d.setLineDash([6, 4]); c2d.strokeRect(rxL, yT, rxW, yB - yT); c2d.setLineDash([]);
        if (lblOn && lblTxt) drawLbl(shortSummary, Math.max(8, rxL + 6), yT + 15, col, active);
      } else if (l.type === 'triangle' && Array.isArray(l.points) && l.points.length >= 3) {
        const pts = l.points.slice(0, 3).map(p => ({ x: Xd(p.time), y: Y(p.price) }));
        if (pts.some(p => p.x === null || p.y === null || !isFinite(p.x) || !isFinite(p.y))) continue;
        c2d.fillStyle = hexA(col, fillAlpha);
        c2d.beginPath();
        c2d.moveTo(pts[0].x, pts[0].y); c2d.lineTo(pts[1].x, pts[1].y); c2d.lineTo(pts[2].x, pts[2].y);
        c2d.closePath(); c2d.fill(); c2d.stroke();
        pts.forEach(p => {
          c2d.beginPath(); c2d.arc(p.x, p.y, active ? 3.2 : 2.4, 0, Math.PI * 2);
          c2d.fillStyle = strokeCol; c2d.fill();
        });
        if (lblOn && lblTxt) {
          const cx = (pts[0].x + pts[1].x + pts[2].x) / 3;
          const topY = Math.min(pts[0].y, pts[1].y, pts[2].y);
          drawLbl(shortSummary, Math.max(8, cx - 40), topY - 8, col, active);
        }
      } else if (l.type === 'fib' && l.p1 && l.p2) {
        const x1 = Xd(l.p1.time), x2 = Xd(l.p2.time);
        if (x1 === null || x2 === null || !isFinite(x1) || !isFinite(x2)) continue;
        const lx = Math.min(x1, x2), rx = l.extend ? paneW : Math.max(x1, x2);
        for (const lv of FIB_LEVELS) {
          // 새 작업대에서 그은 되돌림(logScale)은 로그 눈금에서 비율로 나눠요
          const pr = l.logScale && canLog && l.p1.price > 0 && l.p2.price > 0 ? l.p2.price * Math.pow(l.p1.price / l.p2.price, lv) : l.p2.price + (l.p1.price - l.p2.price) * lv;
          const y = Y(pr); if (y === null || !isFinite(y)) continue;
          const baseCol = lv === 0.618 || lv === 0.382 ? '#9A6B2F' : col;
          c2d.strokeStyle = active ? baseCol : hexA(baseCol, 0.6);
          c2d.lineWidth = lv === 0 || lv === 1 || lv === 0.618 ? (active ? 1.8 : 1.4) : 1;
          c2d.beginPath(); c2d.moveTo(lx, y); c2d.lineTo(rx, y); c2d.stroke();
          if (lblOn) {
            c2d.save();
            c2d.globalAlpha = active ? 1 : 0.68;
            c2d.font = '10.5px Pretendard, Malgun Gothic, sans-serif';
            c2d.fillStyle = baseCol;
            c2d.fillText(`${lv} (${E.fmtPrice(sym, pr)})`, Math.max(4, lx + 4), y - 3);
            c2d.restore();
          }
        }
      } else if (l.type === 'fibext' && l.p1 && l.p2 && l.p3) {
        const x1 = Xd(l.p1.time), y1 = Y(l.p1.price);
        const x2 = Xd(l.p2.time), y2 = Y(l.p2.price);
        const x3 = Xd(l.p3.time), y3 = Y(l.p3.price);
        if ([x1, y1, x2, y2, x3, y3].some(v => v === null || !isFinite(v))) continue;
        // 1) 추세 기준선 2개 (p1 → p2 → p3) 연한 회색 점선
        c2d.save();
        c2d.strokeStyle = active ? col : hexA(col, 0.52);
        c2d.lineWidth = active ? 1.4 : 1.1;
        c2d.setLineDash([4, 3]);
        c2d.beginPath(); c2d.moveTo(x1, y1); c2d.lineTo(x2, y2); c2d.lineTo(x3, y3); c2d.stroke();
        c2d.setLineDash([]);
        // 2) 확장 레벨 수평선 (기본 연한 회색 #9B9A94)
        const lx = x3;
        const rx = l.extend === false ? Math.max(x3 + 120, x1, x2, x3) : paneW;
        for (const lv of FIB_EXT_LEVELS) {
          const pr = fibExtPrice(l.p1.price, l.p2.price, l.p3.price, lv, canLog);
          const y = Y(pr); if (y === null || !isFinite(y)) continue;
          const isKey = lv === 0 || lv === 1 || lv === 1.618;
          c2d.strokeStyle = active ? col : hexA(col, isKey ? 0.78 : 0.55);
          c2d.lineWidth = isKey ? (active ? 1.7 : 1.3) : (active ? 1.3 : 1.0);
          c2d.setLineDash(isKey ? [] : [3, 3]);
          c2d.beginPath(); c2d.moveTo(lx, y); c2d.lineTo(rx, y); c2d.stroke();
          if (lblOn) {
            c2d.save();
            c2d.setLineDash([]);
            c2d.globalAlpha = active ? 1 : (isKey ? 0.82 : 0.68);
            c2d.font = '10.5px Pretendard, Malgun Gothic, sans-serif';
            c2d.fillStyle = col;
            c2d.fillText(`${lv} (${E.fmtPrice(sym, pr)})`, Math.max(4, lx + 4), y - 3);
            c2d.restore();
          }
        }
        c2d.restore();
      }

      if (isSel && typeof getHandlesFn === 'function') {
        for (const hd of getHandlesFn(l)) {
          c2d.beginPath();
          c2d.arc(hd.x, hd.y, 5, 0, Math.PI * 2);
          c2d.fillStyle = tc.handleFill || '#FFFFFF';
          c2d.fill();
          c2d.lineWidth = 2;
          c2d.strokeStyle = col;
          c2d.stroke();
        }
      }
    }
  }

  // ---------- 캔버스 오버레이 렌더링 ----------
  function frame() { if (!running) return; draw(); rafId = requestAnimationFrame(frame); }
  function start() { if (!running) { running = true; frame(); } }
  function stop() { running = false; if (rafId) cancelAnimationFrame(rafId); }

  function draw() {
    const dpr = window.devicePixelRatio || 1;
    const { w, h, paneW, paneH, ts } = getPaneDims();
    if (w <= 0 || h <= 0) return;
    if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
      canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
      canvas.style.width = w + 'px'; canvas.style.height = h + 'px';
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    if (paneW <= 0 || paneH <= 0 || !ts) return;

    const tc = themeColors();
    ctx.save();
    ctx.beginPath(); ctx.rect(0, 0, paneW, paneH); ctx.clip();
    const Xi = (i) => ts.logicalToCoordinate(i);
    const Xd = (d) => ts.logicalToCoordinate(idxForCurDate(d));
    const Y  = (p) => candle.priceToCoordinate(p);
    ctx.font = '12px Pretendard, Malgun Gothic, sans-serif';

    // 볼린저 밴드(20,2) 켜져 있을 때 은은한 반투명 파란 채움 (사용자 작도 뒤쪽 레이어)
    if (indState.bb20 && bbSeriesData.length >= 2) {
      const ptsU = [], ptsL = [];
      for (const r of bbSeriesData) {
        const x = Xd(r.time);
        if (x === null || x < -30 || x > paneW + 30) continue;
        const yu = Y(r.upper), yl = Y(r.lower);
        if (yu !== null && yl !== null) { ptsU.push([x, yu]); ptsL.push([x, yl]); }
      }
      if (ptsU.length >= 2) {
        ctx.fillStyle = 'rgba(41, 98, 255, 0.07)';
        ctx.beginPath();
        ctx.moveTo(ptsU[0][0], ptsU[0][1]);
        for (let i = 1; i < ptsU.length; i++) ctx.lineTo(ptsU[i][0], ptsU[i][1]);
        for (let i = ptsL.length - 1; i >= 0; i--) ctx.lineTo(ptsL[i][0], ptsL[i][1]);
        ctx.closePath();
        ctx.fill();
      }
    }

    renderShapesToCanvas(ctx, {
      lines: tickerLines(),
      ticker,
      dates: curDates,
      isWeekly: tf === 'W',
      ts,
      candle,
      paneW,
      paneH,
      canLog: logMode,
      selectedId,
      selectedIds,
      highlightId,
      hoverId: hoverShapeId,
      dragDraft,
      showLabels,
      isDark: isDark(),
      themeColors: tc,
      getHandlesFn: getHandles,
    });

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

    // 새 도형 그리는 중 미리보기 (기본 TradingView 블루 #2962FF · 피보 확장은 연한 회색 #9B9A94)
    if (hover && tool !== 'none' && tool !== 'measure') {
      const prevCol = tool === 'fibext' ? FIB_EXT_GRAY : TV_BLUE;
      ctx.strokeStyle = prevCol; ctx.lineWidth = tool === 'fibext' ? 1.5 : 2; ctx.setLineDash([5, 4]);
      const hx = Xi(hover.idx), hy = Y(hover.price);
      if (tool === 'hline' && hy !== null) { ctx.beginPath(); ctx.moveTo(0, hy); ctx.lineTo(paneW, hy); ctx.stroke(); }
      if (pending.length >= 1) {
        const a = pending[0], ax = Xi(a.idx), ay = Y(a.price);
        if (ax !== null && ay !== null && hx !== null && hy !== null) {
          if (pending.length === 1) {
            if (tool === 'trend' || tool === 'ray' || tool === 'channel' || tool === 'channel2' || tool === 'triangle' || tool === 'fibext') { ctx.beginPath(); ctx.moveTo(ax, ay); ctx.lineTo(hx, hy); ctx.stroke(); }
            if (tool === 'zone' || tool === 'fib') { ctx.fillStyle = hexA(prevCol, 0.12); ctx.fillRect(ax, ay, hx - ax, hy - ay); ctx.strokeRect(ax, ay, hx - ax, hy - ay); }
          } else if (pending.length === 2 && tool === 'fibext') {
            const b = pending[1], bx = Xi(b.idx), by = Y(b.price);
            if (bx !== null && by !== null) {
              ctx.beginPath(); ctx.moveTo(ax, ay); ctx.lineTo(bx, by); ctx.lineTo(hx, hy); ctx.stroke();
              ctx.beginPath(); ctx.arc(bx, by, 4, 0, Math.PI * 2); ctx.fillStyle = prevCol; ctx.fill();
              // 3번 점 이동 시 확장 레벨 실시간 미리보기
              for (const lv of FIB_EXT_LEVELS) {
                const pr = fibExtPrice(a.price, b.price, hover.price, lv, logMode);
                const y = Y(pr);
                if (y === null || !isFinite(y)) continue;
                const isKey = lv === 0 || lv === 1 || lv === 1.618;
                ctx.strokeStyle = hexA(prevCol, isKey ? 0.85 : 0.55);
                ctx.lineWidth = isKey ? 1.4 : 1;
                ctx.setLineDash(isKey ? [] : [3, 3]);
                ctx.beginPath(); ctx.moveTo(hx, y); ctx.lineTo(paneW, y); ctx.stroke();
                ctx.fillStyle = prevCol;
                ctx.font = '10.5px Pretendard, Malgun Gothic, sans-serif';
                ctx.fillText(`${lv} (${E.fmtPrice(ticker, pr)})`, Math.max(4, hx + 4), y - 3);
              }
              ctx.setLineDash([5, 4]);
              ctx.strokeStyle = prevCol;
            }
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
              const drawPrevDivs = (y1a, y1b, y2a, y2b) => {
                ctx.save();
                ctx.setLineDash([4, 4]); ctx.globalAlpha = 0.55;
                ctx.beginPath(); ctx.moveTo(ax, (y1a + y2a) / 2); ctx.lineTo(bx, (y1b + y2b) / 2); ctx.stroke();
                ctx.setLineDash([2, 4]); ctx.globalAlpha = 0.35;
                ctx.beginPath();
                ctx.moveTo(ax, y1a + (y2a - y1a) * 0.25); ctx.lineTo(bx, y1b + (y2b - y1b) * 0.25);
                ctx.moveTo(ax, y1a + (y2a - y1a) * 0.75); ctx.lineTo(bx, y1b + (y2b - y1b) * 0.75);
                ctx.stroke();
                ctx.restore();
              };
              ctx.fillStyle = hexA(TV_BLUE, 0.12);
              ctx.beginPath(); ctx.moveTo(ax, ay); ctx.lineTo(bx, by); ctx.lineTo(bx, by2); ctx.lineTo(ax, ay2); ctx.closePath(); ctx.fill();
              ctx.beginPath(); ctx.moveTo(ax, ay); ctx.lineTo(bx, by); ctx.moveTo(ax, ay2); ctx.lineTo(bx, by2); ctx.stroke();
              drawPrevDivs(ay, by, ay2, by2);
              if (tool === 'channel2') {
                const ay3 = ay + dy * 2, by3 = by + dy * 2;
                ctx.fillStyle = hexA(TV_BLUE, 0.06);
                ctx.beginPath(); ctx.moveTo(ax, ay2); ctx.lineTo(bx, by2); ctx.lineTo(bx, by3); ctx.lineTo(ax, ay3); ctx.closePath(); ctx.fill();
                ctx.beginPath(); ctx.moveTo(ax, ay3); ctx.lineTo(bx, by3); ctx.stroke();
                drawPrevDivs(ay2, by2, ay3, by3);
              }
            }
          }
          ctx.beginPath(); ctx.arc(ax, ay, 4, 0, Math.PI * 2); ctx.fillStyle = prevCol; ctx.fill();
        }
      }
      ctx.setLineDash([]);
    }
    ctx.restore();
  }

  function label(text, x, y, col, active = false) {
    drawLabelOn(ctx, text, x, y, col, active, isDark(), themeColors());
  }

  // ---------- 가격축 라벨 + 서랍 목록 ----------
  function refresh() {
    rebuildPriceLines();
    renderWatchlist();
    renderMiniVerdict();
    renderHeader();
    renderDrawer();
    syncFloatBar();
    flashSaved();
  }

  function formatAsofShort(d) {
    if (!d) return '';
    const s = String(d).slice(0, 10);
    if (/^\d{4}-\d{2}-\d{2}$/.test(s)) return `${Number(s.slice(5, 7))}/${Number(s.slice(8, 10))} 종가 기준`;
    return `${s} 종가 기준`;
  }

  function formatLevelSummary(l, sig) {
    const tk = l.ticker;
    if (sig && sig.level != null) return E.fmtPrice(tk, sig.level);
    if (sig && sig.upper != null && sig.lower != null) return `${E.fmtPrice(tk, sig.lower)}~${E.fmtPrice(tk, sig.upper)}`;
    if (l.type === 'hline') return E.fmtPrice(tk, l.price);
    if (l.type === 'trend' || l.type === 'ray') return '오늘 ' + E.fmtPrice(tk, E.todayLevel(l));
    if (l.type === 'zone') return `${E.fmtPrice(tk, Math.min(l.top, l.bottom))}~${E.fmtPrice(tk, Math.max(l.top, l.bottom))}`;
    if (l.type === 'triangle') {
      const bars = S.BARS[E.resolveSymbol(tk)];
      const tb = bars && bars.length ? E.triangleBoundsAt(l, bars.length - 1, bars.map(b => b.time)) : null;
      if (tb) return `${E.fmtPrice(tk, tb.lower)}~${E.fmtPrice(tk, tb.upper)}`;
    }
    return U.TYPE_LABEL[l.type] || l.type;
  }

  function ungroupPair(gid) {
    if (!gid) return;
    pushUndo();
    const next = api.getLines().map(l => {
      if (l.group_id !== gid) return l;
      const copy = { ...l, local_modified_at: new Date().toISOString(), _dirty_local: true };
      delete copy.group_id;
      delete copy.group_kind;
      delete copy.group_view;
      delete copy.group_name;
      return copy;
    });
    api.saveLines(next);
  }

  function approveLineReview(id) {
    const next = api.getLines().map(l => {
      if (l.id !== id) return l;
      const copy = { ...l };
      delete copy.needs_review;
      return copy;
    });
    api.saveLines(next);
  }

  function approveAllHighReview() {
    const all = api.getLines();
    const targets = all.filter(l => l.needs_review && (l.review?.confidence === 'high'));
    if (!targets.length) { alert('확신 높은 선 제안이 남아 있지 않아요.'); return; }
    if (!confirm(`확신 높은 제안 ${targets.length}개를 한 번에 모두 맞아요로 확정할까요?`)) return;
    pushUndo();
    const idSet = new Set(targets.map(l => l.id));
    const next = all.map(l => {
      if (!idSet.has(l.id)) return l;
      const copy = { ...l };
      delete copy.needs_review;
      return copy;
    });
    api.saveLines(next);
  }

  function applyPairGroup(ids, opts) {
    const idSet = new Set(ids);
    const gid = 'grp_' + Date.now().toString(36) + Math.random().toString(36).slice(2, 5);
    pushUndo();
    const next = api.getLines().map(l => {
      if (!idSet.has(l.id)) return l;
      const copy = {
        ...l,
        group_id: gid,
        group_kind: opts.group_kind || 'converge',
        group_view: opts.group_view || 'any',
        group_name: opts.group_name || '',
        local_modified_at: new Date().toISOString(),
        _dirty_local: true,
      };
      delete copy.ungroup_notice;
      return copy;
    });
    api.saveLines(next);
  }

  function setDrawerTab(tab) {
    drawerTab = tab || 'all';
    const wlTabsEl = document.getElementById('wlTabs');
    if (wlTabsEl) wlTabsEl.querySelectorAll('.wl-tab').forEach(b => b.classList.toggle('active', b.dataset.wltab === drawerTab));
    renderDrawer();
  }

  function renderDrawer() {
    const box = document.getElementById('wbLines');
    if (!box) return;
    const allLines = api.getLines();
    const ls = tickerLines();
    const sigMap = E.getSignalMap();
    const openGroupSugs = getOpenGroupSuggestions(allLines);
    const reviewLines = allLines.filter(l => l.needs_review);
    const totalReviewCount = reviewLines.length + openGroupSugs.length;

    const revCntEl = document.getElementById('wlReviewCnt');
    if (revCntEl) {
      revCntEl.textContent = String(totalReviewCount);
      revCntEl.style.display = totalReviewCount > 0 ? '' : 'none';
    }

    // ---------- 탭 3: 확인 필요 ----------
    if (drawerTab === 'review') {
      const highCnt = reviewLines.filter(l => l.review?.confidence === 'high').length;
      const sortedLines = [...reviewLines].sort((a, b) => {
        const ca = a.review?.confidence === 'low' ? 0 : 1;
        const cb = b.review?.confidence === 'low' ? 0 : 1;
        return ca - cb || String(a.ticker || '').localeCompare(String(b.ticker || ''));
      });
      const sortedSugs = [...openGroupSugs].sort((a, b) => {
        const ca = a.confidence === 'low' ? 0 : 1;
        const cb = b.confidence === 'low' ? 0 : 1;
        return ca - cb || String(a.ticker || '').localeCompare(String(b.ticker || ''));
      });

      if (!sortedLines.length && !sortedSugs.length) {
        box.innerHTML = '<p class="muted small" style="padding:10px 4px">확인할 제안이 모두 정리됐어요.</p>';
        return;
      }

      const topBar = highCnt > 0 ? `
        <div class="wl-review-top">
          <span class="muted small">확신 낮음부터 보여 드려요</span>
          <button type="button" class="btn xs primary" id="btnApproveAllHigh">확신 높은 제안 모두 맞아요 (${highCnt})</button>
        </div>` : '<div class="wl-review-top"><span class="muted small">확신 낮은 제안부터 확인해 주세요</span></div>';

      const kindKo = { converge: '수렴', channel: '채널', broaden: '확산' };
      const groupCardsHtml = sortedSugs.map(g => {
        const key = groupSugKey(g);
        const isLow = g.confidence === 'low';
        return `<div class="wl-rev-card is-group-sug ${isLow ? 'is-low' : ''}">
          <div class="wl-rev-head">
            <b class="tk-link" data-jump="${esc(g.ticker)}">${esc(g.ticker)}</b>
            <span class="tag">묶기 제안</span>
            <span class="chip ${isLow ? 'chip-m-orange' : 'chip-m-blue'}">${isLow ? '확신 낮음' : '확신 높음'}</span>
          </div>
          <div class="wl-rev-prop">${esc(g.ticker)}의 두 사선을 하나의 ${esc(kindKo[g.group_kind] || '수렴')}으로 묶을까요?</div>
          <div class="wl-rev-why">이유: ${esc(g.why || '두 사선이 좁아지며 수렴 모양을 이뤄요')}</div>
          <div class="wl-rev-acts">
            <button type="button" class="btn xs primary" data-gs-accept="${esc(key)}">묶기</button>
            <button type="button" class="btn xs" data-gs-dismiss="${esc(key)}">따로 두기</button>
            <button type="button" class="btn xs" data-open-line="${esc(g.member_ids[0])}">차트 열기</button>
          </div>
        </div>`;
      }).join('');

      const lineCardsHtml = sortedLines.map(l => {
        const isLow = l.review?.confidence === 'low';
        const shTxt = E.SHAPE_KO[E.normShape(l)] || '선';
        const vwTxt = E.VIEW_KO[E.normView(l)] || '롱';
        const exTxt = (l.exit && E.viewHasExit(E.normView(l))) ? ' · 철회선' : '';
        const why = l.review?.why || '기존 선 정보로 추정했어요';
        const memo = E.shapeDescription(l);
        return `<div class="wl-rev-card ${isLow ? 'is-low' : ''}">
          <div class="wl-rev-head">
            <b class="tk-link" data-jump="${esc(l.ticker)}">${esc(l.ticker)}</b>
            <span class="type">${esc(U.TYPE_LABEL[l.type] || l.type)}</span>
            <span class="chip ${isLow ? 'chip-m-orange' : 'chip-m-green'}">${isLow ? '확신 낮음' : '확신 높음'}</span>
          </div>
          <div class="wl-rev-prop">제안: ${esc(shTxt)} · ${esc(vwTxt)}${esc(exTxt)}</div>
          <div class="wl-rev-why">이유: ${esc(why)}</div>
          ${memo ? `<div class="wl-note" style="margin-top:4px">${esc(memo)}</div>` : ''}
          <div class="wl-rev-acts">
            <button type="button" class="btn xs primary" data-rev-ok="${esc(l.id)}">맞아요</button>
            <button type="button" class="btn xs" data-rev-edit="${esc(l.id)}">고칠게요</button>
            <button type="button" class="btn xs" data-open-line="${esc(l.id)}">차트 열기</button>
          </div>
        </div>`;
      }).join('');

      box.innerHTML = topBar + groupCardsHtml + lineCardsHtml;

      document.getElementById('btnApproveAllHigh')?.addEventListener('click', approveAllHighReview);
      box.querySelectorAll('[data-jump]').forEach(el => el.addEventListener('click', () => setTicker(el.dataset.jump)));
      box.querySelectorAll('[data-rev-ok]').forEach(b => b.addEventListener('click', () => approveLineReview(b.dataset.revOk)));
      box.querySelectorAll('[data-rev-edit]').forEach(b => b.addEventListener('click', () => {
        const l = findLine(b.dataset.revEdit);
        if (!l) return;
        if (l.ticker !== ticker && S.UNIVERSE[l.ticker]) setTicker(l.ticker);
        openDialog({ editId: l.id, draft: clone(l) });
      }));
      box.querySelectorAll('[data-gs-accept]').forEach(b => b.addEventListener('click', () => {
        const g = openGroupSugs.find(x => groupSugKey(x) === b.dataset.gsAccept);
        if (!g) return;
        applyPairGroup(g.member_ids, {
          group_kind: g.group_kind || 'converge',
          group_view: g.group_view || 'any',
          group_name: `${g.ticker} 수렴`,
        });
      }));
      box.querySelectorAll('[data-gs-dismiss]').forEach(b => b.addEventListener('click', () => {
        dismissGroupSug(b.dataset.gsDismiss);
        renderDrawer();
      }));
      box.querySelectorAll('[data-open-line]').forEach(b => b.addEventListener('click', () => openLineOnChart(b.dataset.openLine)));
      return;
    }

    // ---------- 탭 2: 오늘 일어난 일 ----------
    if (drawerTab === 'today') {
      const signals = Array.isArray(S.FACTS_STATIC?.chart_line_signals) ? S.FACTS_STATIC.chart_line_signals : [];
      const todaySigs = signals
        .filter(s => !s.in_group && (s.event_today || (s.exit && s.state === 'approach')))
        .sort((a, b) => E.meaningPriority(a.meaning) - E.meaningPriority(b.meaning));
      if (!todaySigs.length) {
        box.innerHTML = '<p class="muted small" style="padding:10px 4px">오늘은 그어 둔 선에서 새로 일어난 일이 없어요.</p>';
        return;
      }
      box.innerHTML = todaySigs.map(sig => {
        const l = allLines.find(x => x.id === sig.line_id);
        const tag = sig.is_group
          ? `[${({ converge: '수렴', channel: '채널', broaden: '확산' })[sig.group_kind] || '수렴'}·${E.VIEW_KO[sig.view] || '방향 무관'}]`
          : `[${l ? E.lineTagShort(l) : `${sig.shape_ko || '선'}·${E.VIEW_KO[sig.view] || '롱'}`}]`;
        const asofTxt = formatAsofShort(sig.asof || S.FACTS_STATIC?.market_date || S.END);
        return `<div class="wl" data-jump-tk="${esc(sig.ticker)}" data-jump-id="${esc(sig.line_id)}">
          <div class="wl-top">
            <b class="tk-link">${esc(sig.ticker)}</b>
            <span class="tag">${esc(tag)}</span>
            ${sig.needs_review && sig.confidence === 'low' ? '<span class="chip chip-m-orange">확인 전</span>' : ''}
            ${(sig.member_ids?.[0] || (!String(sig.line_id || '').startsWith('grp_') && sig.line_id)) ? `<span class="wl-btns"><button type="button" class="btn xs" data-open-line="${esc(sig.member_ids?.[0] || sig.line_id)}">차트 열기</button></span>` : ''}
          </div>
          <div class="wl-chips">${U.lineVerdictChips(sig, l)}</div>
          ${sig.meaning_ko ? `<div class="wl-meaning">${esc(sig.meaning_ko)}</div>` : ''}
          ${sig.memo ? `<div class="wl-note">${esc(sig.memo)}</div>` : ''}
          ${asofTxt ? `<div class="wl-asof">${esc(asofTxt)}</div>` : ''}
        </div>`;
      }).join('');
      box.querySelectorAll('[data-jump-tk]').forEach(el => el.addEventListener('click', () => {
        const tk = el.dataset.jumpTk;
        if (tk && S.UNIVERSE[tk]) setTicker(tk);
        if (el.dataset.jumpId && !el.dataset.jumpId.startsWith('grp_')) selectShape(el.dataset.jumpId);
      }));
      box.querySelectorAll('[data-open-line]').forEach(b => b.addEventListener('click', (ev) => {
        ev.stopPropagation();
        openLineOnChart(b.dataset.openLine);
      }));
      return;
    }

    // ---------- 탭 1: 전체 (현재 종목) ----------
    const problems = (S.FACTS_STATIC?.line_group_problems || []).filter(p =>
      (p.member_ids || []).some(mid => ls.some(l => l.id === mid))
    );
    const probBanner = problems.map(p =>
      `<div class="wl-warn-banner">묶음 경고: ${esc(p.reason)}</div>`
    ).join('');

    if (!ls.length) {
      box.innerHTML = probBanner + '<p class="muted small">아직 이 종목에 그은 선이 없어요. 왼쪽 도구바에서 골라 차트 위에 그려 보세요!</p>';
      return;
    }

    const bulkBar = `
      <div class="wl-bulkbar">
        <label class="wl-chk-all"><input type="checkbox" id="wlChkAll"><span>전체 (${ls.length})</span></label>
        <div class="wl-bulk-btns">
          <button type="button" class="btn xs" id="btnGroupSelected" disabled title="같은 종목의 사선 두 개를 골라 묶어요">두 선 묶기</button>
          <button type="button" class="btn xs danger" id="btnDelSelected" disabled>선택 삭제</button>
          <button type="button" class="btn xs danger" id="btnDelAllTicker">모두 삭제</button>
        </div>
      </div>`;

    // 묶인 쌍과 단독 선 분리
    const groupMap = {};
    const singles = [];
    for (const l of ls) {
      if (l.group_id) (groupMap[l.group_id] = groupMap[l.group_id] || []).push(l);
      else singles.push(l);
    }

    const groupItemsHtml = Object.entries(groupMap).map(([gid, members]) => {
      if (members.length < 2) {
        members.forEach(m => singles.push(m));
        return '';
      }
      const gSig = sigMap[gid] || null;
      const anyDirty = members.some(m => m._dirty_local);
      const showSig = (!anyDirty && gSig) ? gSig : null;
      const gKindKo = { converge: '수렴', channel: '채널', broaden: '확산' }[members[0].group_kind || 'converge'] || '수렴';
      const gViewKo = E.VIEW_KO[members[0].group_view || 'any'] || '방향 무관';
      const gName = members[0].group_name || `${ticker} ${gKindKo}`;
      const asofTxt = showSig ? formatAsofShort(showSig.asof || S.FACTS_STATIC?.market_date || S.END) : '';
      const chipsHtml = showSig
        ? U.lineVerdictChips(showSig, null)
        : '<span class="chip chip-m-gray">다음 리포트에서 판정해요</span>';
      return `<div class="wl wl-group-card" data-gid="${esc(gid)}">
        <div class="wl-top">
          <span class="tag">[${esc(gKindKo)}·${esc(gViewKo)}]</span>
          <b>${esc(gName)}</b>
          <span class="wl-btns"><button type="button" class="btn xs" data-ungroup="${esc(gid)}">묶음 풀기</button></span>
        </div>
        <div class="wl-chips">${chipsHtml}</div>
        ${showSig?.meaning_ko ? `<div class="wl-meaning">${esc(showSig.meaning_ko)}</div>` : ''}
        ${asofTxt ? `<div class="wl-asof">${esc(asofTxt)}</div>` : ''}
        <details class="wl-group-members">
          <summary>묶인 사선 ${members.length}개 펼치기</summary>
          ${members.map(m => `
            <div class="wl-member-sub">
              <span>${esc(U.TYPE_LABEL[m.type] || m.type)} · ${esc(E.shapeDescription(m) || formatLevelSummary(m, null))}</span>
              <span>
                <button type="button" class="btn xs" data-edit="${esc(m.id)}">수정</button>
                <button type="button" class="btn xs danger" data-del="${esc(m.id)}">삭제</button>
              </span>
            </div>`).join('')}
        </details>
      </div>`;
    }).join('');

    const singleItemsHtml = singles.map(l => {
      const { signal, isPending, asof } = E.getSignalForLine(l);
      const sig = isPending ? null : signal;
      const lv = formatLevelSummary(l, sig);
      const desc = E.shapeDescription(l);
      const tag = `[${E.lineTagShort(l)}]`;
      const asofTxt = sig ? formatAsofShort(asof) : '';
      return `<div class="wl ${(selectedIds.has(l.id) || l.id === selectedId) ? 'is-sel' : ''}" data-id="${esc(l.id)}">
        ${l.ungroup_notice ? `<div class="wl-warn-banner">${esc(l.ungroup_notice)} <button type="button" class="btn xs" data-dismiss-notice="${esc(l.id)}">확인</button></div>` : ''}
        <div class="wl-top">
          <input type="checkbox" class="wl-chk" data-chk="${esc(l.id)}" aria-label="선택">
          <span class="tag">${esc(tag)}</span>
          ${l.thesis_id ? `<span class="chip">${esc(l.thesis_id)}</span>` : ''}
          <span class="type">${esc(U.TYPE_LABEL[l.type] || l.type)}</span>
          <span class="lv tnum">${esc(lv)}</span>
          <span class="wl-btns"><button type="button" class="btn xs" data-edit="${esc(l.id)}">수정</button> <button type="button" class="btn xs danger" data-del="${esc(l.id)}">삭제</button></span>
        </div>
        <div class="wl-chips">${U.lineVerdictChips(sig, l)}</div>
        ${sig?.meaning_ko ? `<div class="wl-meaning">${esc(sig.meaning_ko)}</div>` : ''}
        <div class="wl-note">${esc(desc || '(메모 없음 — 수정에서 적어 주세요)')}</div>
        ${asofTxt ? `<div class="wl-asof">${esc(asofTxt)}</div>` : ''}
      </div>`;
    }).join('');

    box.innerHTML = probBanner + bulkBar + groupItemsHtml + singleItemsHtml;

    const chkAll = document.getElementById('wlChkAll');
    const btnGroupSel = document.getElementById('btnGroupSelected');
    const btnDelSel = document.getElementById('btnDelSelected');
    const btnDelAll = document.getElementById('btnDelAllTicker');
    const getCheckedIds = () => Array.from(box.querySelectorAll('.wl-chk:checked')).map(c => c.dataset.chk);
    const syncBulkBtn = () => {
      const checked = getCheckedIds();
      if (btnDelSel) {
        btnDelSel.disabled = checked.length === 0;
        btnDelSel.textContent = checked.length ? `선택 삭제 (${checked.length})` : '선택 삭제';
      }
      if (btnGroupSel) {
        const picked = checked.map(id => findLine(id)).filter(Boolean);
        const canPair = picked.length === 2
          && picked[0].ticker === picked[1].ticker
          && ['ray', 'trend'].includes(picked[0].type)
          && ['ray', 'trend'].includes(picked[1].type);
        btnGroupSel.disabled = checked.length < 2;
        btnGroupSel.classList.toggle('primary', canPair);
      }
      if (chkAll) chkAll.checked = checked.length > 0 && checked.length === singles.length;
    };

    chkAll?.addEventListener('change', () => {
      box.querySelectorAll('.wl-chk').forEach(c => { c.checked = chkAll.checked; });
      syncBulkBtn();
    });
    box.querySelectorAll('.wl-chk').forEach(c => c.addEventListener('change', syncBulkBtn));
    btnGroupSel?.addEventListener('click', () => {
      const ids = getCheckedIds();
      openPairDialog(ids);
    });
    btnDelSel?.addEventListener('click', () => {
      const ids = getCheckedIds();
      if (!ids.length) return;
      if (!confirm(`선택한 선 ${ids.length}개를 삭제할까요? (삭제된 선은 다시 살아나지 않아요)`)) return;
      deleteShapes(ids);
    });
    btnDelAll?.addEventListener('click', clearCurrentTickerLines);

    box.querySelectorAll('.wl[data-id]').forEach(el => {
      el.addEventListener('click', (e) => {
        if (e.target.closest('button, input, label, summary')) return;
        selectShape(el.dataset.id, { toggle: !!(e.ctrlKey || e.metaKey) });
      });
      el.addEventListener('contextmenu', (e) => {
        e.preventDefault();
        if (!selectedIds.has(el.dataset.id)) selectShape(el.dataset.id);
        openCtxMenu(e.clientX, e.clientY);
      });
      el.addEventListener('mouseenter', () => highlightId = el.dataset.id);
      el.addEventListener('mouseleave', () => highlightId = null);
    });
    box.querySelectorAll('[data-del]').forEach(b => b.addEventListener('click', () => deleteShape(b.dataset.del)));
    box.querySelectorAll('[data-edit]').forEach(b => b.addEventListener('click', () => {
      const l = findLine(b.dataset.edit); if (l) openDialog({ editId: l.id, draft: clone(l) });
    }));
    box.querySelectorAll('[data-ungroup]').forEach(b => b.addEventListener('click', () => {
      if (confirm('두 선의 묶음을 풀까요? 선 자체는 그대로 남아요.')) ungroupPair(b.dataset.ungroup);
    }));
    box.querySelectorAll('[data-dismiss-notice]').forEach(b => b.addEventListener('click', () => {
      updateShape(b.dataset.dismissNotice, { ungroup_notice: '' }, false);
    }));
  }

  // ---------- 두 선 묶기(수렴) 다이얼로그 ----------
  function initPairDialog() {
    const dlg = document.getElementById('pairDlg');
    if (!dlg) return;
    document.getElementById('pairViews').innerHTML = (E.VIEW_DEFS || []).map((v, i) =>
      `<label class="role-opt"><input type="radio" name="pview" value="${v.id}" ${v.id === 'any' ? 'checked' : ''}><span>${esc(v.label)}</span></label>`
    ).join('');
    document.getElementById('pairCancel')?.addEventListener('click', () => dlg.close());
    document.getElementById('pairForm')?.addEventListener('submit', (e) => {
      e.preventDefault();
      if (!pairDlgState) return;
      if (pairDlgState.geo.crossed && !confirm('이미 끝난 수렴이에요. 그래도 묶을까요?')) return;
      const view = dlg.querySelector('input[name=pview]:checked')?.value || 'any';
      const name = (document.getElementById('pairNameInput')?.value || '').trim();
      const ids = pairDlgState.ids;
      const kind = pairDlgState.geo.detected_kind || 'converge';
      dlg.close();
      applyPairGroup(ids, { group_kind: kind, group_view: view, group_name: name });
    });
  }

  function openPairDialog(ids) {
    const picked = (ids || []).map(id => findLine(id)).filter(Boolean);
    const geo = E.detectPairGeometry(picked);
    if (!geo.ok) {
      alert(geo.error);
      return false;
    }
    const dlg = document.getElementById('pairDlg');
    if (!dlg) return false;
    pairDlgState = { ids: picked.map(l => l.id), geo };
    document.getElementById('pairTitle').textContent = `두 선 묶기 · ${picked[0].ticker}`;
    document.getElementById('pairMembers').textContent = picked.map((l, i) =>
      `${i + 1}) ${U.TYPE_LABEL[l.type] || l.type}${E.shapeDescription(l) ? ' · ' + E.shapeDescription(l) : ''}`
    ).join(' / ');
    document.getElementById('pairDetectBox').textContent = geo.kind_ko;
    const warnBox = document.getElementById('pairWarnBox');
    if (geo.warn_apex) {
      warnBox.style.display = '';
      warnBox.textContent = geo.warn_apex;
    } else {
      warnBox.style.display = 'none';
      warnBox.textContent = '';
    }
    const defView = E.INDICATOR_TICKERS.has(E.resolveSymbol(picked[0].ticker)) ? 'neutral' : 'any';
    dlg.querySelectorAll('input[name=pview]').forEach(r => {
      r.checked = r.value === defView;
      // 횡보는 평행(채널)으로 묶일 때만
      const lab = r.closest('label');
      if (lab) lab.style.display = E.viewAllowedForShape(r.value, geo.detected_kind || 'converge') ? '' : 'none';
    });
    const nameEl = document.getElementById('pairNameInput');
    if (nameEl) nameEl.value = '';
    dlg.showModal();
    return true;
  }

  // 상세 창: 횡보 버튼은 모양이 박스·채널일 때만, 철회선 체크는 롱·숏일 때만 보인다(v2.2)
  function syncDlgViewOptions(dlg) {
    const shape = dlg.querySelector('input[name=shape]:checked')?.value || 'line';
    dlg.querySelectorAll('input[name=view]').forEach(r => {
      const ok = E.viewAllowedForShape(r.value, shape);
      const lab = r.closest('label');
      if (lab) lab.style.display = ok ? '' : 'none';
      if (!ok && r.checked) {
        r.checked = false;
        const fallback = dlg.querySelector('input[name=view][value=long]');
        if (fallback) fallback.checked = true;
      }
    });
    const vw = dlg.querySelector('input[name=view]:checked')?.value || 'long';
    const wrap = document.getElementById('dlgExitWrap');
    if (wrap) wrap.style.display = E.viewHasExit(vw) ? '' : 'none';
  }

  // ---------- 상세 설정 다이얼로그 (더블클릭 / 상세 버튼) ----------
  function initDialog() {
    const dlg = document.getElementById('lineDlg');
    document.getElementById('dlgShapes').innerHTML = (E.SHAPE_DEFS || []).map((s, i) =>
      `<label class="role-opt"><input type="radio" name="shape" value="${s.id}" ${i === 0 ? 'checked' : ''}><span>${esc(s.label)}</span></label>`).join('');
    document.getElementById('dlgViews').innerHTML = (E.VIEW_DEFS || []).map((v, i) =>
      `<label class="role-opt"><input type="radio" name="view" value="${v.id}" ${i === 0 ? 'checked' : ''}><span>${esc(v.label)}</span></label>`).join('');
    document.getElementById('dlgColors').innerHTML =
      COLORS.map((c, i) => `<label class="col-opt" title="${i === 0 ? 'TradingView 블루 (기본)' : c}"><input type="radio" name="color" value="${c}" ${i === 0 ? 'checked' : ''}><span style="background:${c}"></span></label>`).join('');
    populateThesisSelect(document.getElementById('dlgThesis'), '연결 없음 (일반 선)');

    dlg.querySelectorAll('input[name=view]').forEach(r => r.addEventListener('change', () => syncDlgViewOptions(dlg)));
    dlg.querySelectorAll('input[name=shape]').forEach(r => r.addEventListener('change', () => syncDlgViewOptions(dlg)));

    document.getElementById('dlgCancel').addEventListener('click', () => dlg.close());
    document.getElementById('dlgDelete').addEventListener('click', () => {
      if (!dlgState?.editId) return;
      dlg.close();
      deleteShape(dlgState.editId);
    });
    document.getElementById('dlgForm').addEventListener('submit', (e) => {
      e.preventDefault();
      const shape = dlg.querySelector('input[name=shape]:checked')?.value || E.defaultShapeForType(dlgState.draft.type);
      const view = dlg.querySelector('input[name=view]:checked')?.value || 'long';
      const exit = E.viewHasExit(view) ? !!document.getElementById('dlgExit')?.checked : false;
      const confirm_days = Math.max(1, Math.min(3, parseInt(document.getElementById('dlgConfirmDays')?.value || '2', 10) || 2));
      const color = dlg.querySelector('input[name=color]:checked')?.value || TV_BLUE;
      const description = (document.getElementById('dlgDescInput')?.value || '').trim();
      const note = description.slice(0, 80);
      const thesis_id = (document.getElementById('dlgThesis')?.value || '').trim();
      const d = { ...dlgState.draft, shape, view, exit, confirm_days, color, description, note, thesis_id };
      delete d.needs_review;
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
    document.getElementById('dlgTitle').textContent = `${state.editId ? '선 상세 수정' : '새 ' + (U.TYPE_LABEL[d.type] || d.type)} · ${d.ticker}`;
    let desc = '';
    if (d.type === 'trend' || d.type === 'ray' || d.type === 'channel' || d.type === 'channel2' || d.type === 'fib') desc = `${d.p1.time} ${E.fmtPrice(d.ticker, d.p1.price)} → ${d.p2.time} ${E.fmtPrice(d.ticker, d.p2.price)}`;
    if (d.type === 'fibext' && d.p1 && d.p2 && d.p3) desc = `P1(${d.p1.time} ${E.fmtPrice(d.ticker, d.p1.price)}) → P2(${d.p2.time} ${E.fmtPrice(d.ticker, d.p2.price)}) → P3(${d.p3.time} ${E.fmtPrice(d.ticker, d.p3.price)})`;
    if (d.type === 'zone') desc = `${d.t1} ~ ${d.t2} · ${E.fmtPrice(d.ticker, d.bottom)} ~ ${E.fmtPrice(d.ticker, d.top)}`;
    if (d.type === 'triangle' && Array.isArray(d.points)) desc = d.points.map((p, i) => `P${i + 1}(${p.time} ${E.fmtPrice(d.ticker, p.price)})`).join(' → ');
    document.getElementById('dlgDesc').textContent = desc;
    document.getElementById('dlgPriceRow').style.display = d.type === 'hline' ? '' : 'none';
    if (d.type === 'hline') document.getElementById('dlgPrice').value = d.price;

    const shape = E.normShape(d);
    dlg.querySelectorAll('input[name=shape]').forEach(r => { r.checked = r.value === shape; });
    const view = E.normView(d);
    dlg.querySelectorAll('input[name=view]').forEach(r => { r.checked = r.value === view; });
    const exitEl = document.getElementById('dlgExit');
    if (exitEl) exitEl.checked = !!d.exit;
    syncDlgViewOptions(dlg);
    const cdEl = document.getElementById('dlgConfirmDays');
    if (cdEl) cdEl.value = String(d.confirm_days || 2);

    const descEl = document.getElementById('dlgDescInput');
    if (descEl) descEl.value = E.shapeDescription(d);

    const legacyWrap = document.getElementById('dlgLegacyWhipsawWrap');
    const legacyEl = document.getElementById('dlgLegacyWhipsaw');
    if (legacyWrap && legacyEl) {
      if (d.whipsaw_rule) {
        legacyWrap.style.display = '';
        legacyEl.textContent = d.whipsaw_rule;
      } else {
        legacyWrap.style.display = 'none';
        legacyEl.textContent = '';
      }
    }

    const thFold = document.getElementById('dlgThesisFold');
    if (thFold) thFold.open = false;
    const thSel = document.getElementById('dlgThesis');
    if (thSel) {
      populateThesisSelect(thSel, '연결 없음 (일반 선)');
      thSel.value = d.thesis_id || '';
    }
    document.getElementById('dlgDelete').style.display = state.editId ? '' : 'none';
    const col = (d.color || (d.type === 'fibext' ? FIB_EXT_GRAY : TV_BLUE)).toUpperCase();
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

  window.CR_CHART = {
    init, setTicker, refresh, applyTheme, start, stop,
    mergeDefaults, markDeletedIds,
    openDialog, openPairDialog, setDrawerTab, ungroupPair,
    get ready() { return !!chart; },
    // Single Source of Truth 공용 작도 API (본문 chart_single과 100% 동일 엔진)
    TV_BLUE,
    hexA,
    normalizeLine,
    normalizeTimeVal,
    dateToLogical,
    get4yDates,
    ensure4yBars,
    channelGeom,
    renderShapesToCanvas,
    hitTestShapes,
  };
})();
