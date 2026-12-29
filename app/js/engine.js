/* =========================================================
 * engine.js — "수집·계산관(Python)" 대역
 * 프로토타입에서는 브라우저가 계산하지만, 운영에서는 같은 규칙을
 * Python이 계산해 facts.json에 넣어요. (규칙: docs/02_schema.md)
 * ========================================================= */
(function () {
  'use strict';
  const S = window.CR_SAMPLE;

  // TradingView 시그니처 블루 기본색 & 선 모양·관점 메타 (판정은 Python line_judge.py 단일 기준)
  const TV_BLUE = '#2962FF';
  const SHAPE_DEFS = [
    { id: 'line',     label: '선' },
    { id: 'box',      label: '박스/매물대' },
    { id: 'channel',  label: '채널' },
    { id: 'converge', label: '수렴' },
    { id: 'target',   label: '목표' },
    { id: 'ma',       label: '이동평균' },
  ];
  const VIEW_DEFS = [
    { id: 'long',    label: '롱', short: '롱' },
    { id: 'short',   label: '숏', short: '숏' },
    { id: 'any',     label: '방향 무관(수렴→발산)', short: '방향 무관' },
    { id: 'range',   label: '횡보(구간 안에서 오감)', short: '횡보', shapes: ['box', 'channel'] },
    { id: 'neutral', label: '지표', short: '지표' },
  ];
  // 철회선 체크가 의미 있는 관점(롱·숏만)
  const NO_EXIT_VIEWS = new Set(['any', 'neutral', 'range']);
  function viewHasExit(view) { return !NO_EXIT_VIEWS.has(view); }
  // 횡보 관점은 박스·채널에서만 고를 수 있다(v2.2)
  function viewAllowedForShape(view, shape) {
    const def = VIEW_DEFS.find(v => v.id === view);
    return !def || !def.shapes || def.shapes.includes(shape);
  }
  const SHAPE_KO = Object.fromEntries(SHAPE_DEFS.map(s => [s.id, s.label]));
  const VIEW_KO = Object.fromEntries(VIEW_DEFS.map(v => [v.id, v.short]));
  const INDICATOR_TICKERS = new Set([
    'US02Y', 'US10Y', 'US30Y', 'US03MY', 'WTICOUSD', 'BCOUSD',
    'XAUUSD', 'XCUUSD', 'HYG/IEF', 'HYG', 'IEF', 'DXY', 'VIX', 'BTCUSDT',
  ]);
  const LEGACY_SHAPE_MAP = { floor: 'line', ceiling: 'line', pivot: 'line', triangle: 'converge' };
  const LEGACY_ROLE_SHORT = {
    support: '지지/방어', '지지/방어 박스': '지지/방어', '지지선 / 방어 구간': '지지/방어',
    resistance: '저항/매물', '저항선 / 매물대': '저항/매물',
    breakout: '돌파 확인', '돌파 목표선': '돌파 확인', '돌파 확인선 (트리거)': '돌파 확인',
    invalidation: '철회선', '논리 철회선': '철회선', '논리 철회선 (무효 기준)': '철회선', '가설무효': '철회선',
    convergence: '수렴', '가설검증': '수렴', '진입관찰': '수렴', '수렴 / 패턴 구간': '수렴',
    liquidity_fvg: '박스', '유동성 / FVG 존': '박스',
    target: '목표', '익절/유동성': '목표', '목표가 / 익절 구간': '목표',
  };
  const MEANING_PRIORITY = {
    end: 0, warn: 1, fail: 1, held_against: 1, expand_down: 1,
    expand_up: 2, confirm: 2, recover: 2,
    direction_up: 3, direction_down: 3, flip_confirmed: 3, held: 3, shakeout: 3, fake_expand: 3, target_hit: 3,
    range_support: 2, range_resist: 2, range_break_up: 2, range_break_down: 1, range_near_low: 3, range_near_high: 3,
    none: 5,
  };

  function defaultShapeForType(type) {
    return ({ zone: 'box', channel: 'channel', channel2: 'channel', triangle: 'converge', fibext: 'target', pair: 'converge' })[type] || 'line';
  }
  function defaultViewForLine(ticker, type) {
    if (INDICATOR_TICKERS.has(resolveSymbol(ticker))) return 'neutral';
    if (type === 'triangle' || type === 'pair') return 'any';
    return 'long';
  }
  function normShape(l) {
    if (!l || typeof l !== 'object') return 'line';
    if (l.shape) return LEGACY_SHAPE_MAP[l.shape] || l.shape;
    if (l.type === 'pair') return l.group_kind || 'converge';
    return defaultShapeForType(l.type);
  }
  function normView(l) {
    if (!l || typeof l !== 'object') return 'long';
    if (l.view && VIEW_KO[l.view]) return l.view;
    if (l.group_view && VIEW_KO[l.group_view]) return l.group_view;
    return defaultViewForLine(l.ticker, l.type);
  }
  function lineTagShort(l) {
    if (!l || typeof l !== 'object') return '선';
    const sh = SHAPE_KO[normShape(l)] || '선';
    const vw = VIEW_KO[normView(l)] || '롱';
    const ex = (l.exit && viewHasExit(normView(l))) ? ' · 철회' : '';
    return `${sh}·${vw}${ex}`;
  }
  function lineChartLabel(l) {
    if (!l || typeof l !== 'object') return '선';
    const shId = normShape(l), vwId = normView(l);
    const sh = shId === 'box' ? '박스' : (SHAPE_KO[shId] || '선');
    const vw = vwId === 'any' ? '발산' : (VIEW_KO[vwId] || '롱');
    const ex = (l.exit && viewHasExit(vwId)) ? ' · 철회' : '';
    return `${sh}·${vw}${ex}`;
  }
  function meaningColor(meaning, state) {
    if (state === 'old' || state === 'ended' || state === 'nodata' || state === 'far') return 'gray';
    if (['confirm', 'recover', 'held', 'shakeout', 'expand_up', 'target_hit',
         'range_support', 'range_resist', 'range_break_up'].includes(meaning)) return 'green';
    if (['warn', 'fail', 'expand_down', 'range_break_down'].includes(meaning)) return 'orange';
    if (['end', 'held_against'].includes(meaning)) return 'red';
    if (['direction_up', 'direction_down', 'flip_confirmed'].includes(meaning)) return 'blue';
    return 'gray';
  }
  function meaningPriority(meaning) {
    return meaning in MEANING_PRIORITY ? MEANING_PRIORITY[meaning] : 5;
  }
  function formatSince(since) {
    if (since === null || since === undefined || isNaN(since)) return '';
    return Number(since) === 0 ? '오늘' : `${since}일 전`;
  }
  function roleLabel(roleOrLine) {
    if (roleOrLine && typeof roleOrLine === 'object') return lineTagShort(roleOrLine);
    return LEGACY_ROLE_SHORT[roleOrLine] || String(roleOrLine || '선');
  }
  function roleShort(roleOrLine) {
    return roleLabel(roleOrLine);
  }
  function shapeDescription(l) {
    return String(l?.description || l?.note || '').trim();
  }

  // 중복 선물·지수 ETF를 단일 선물 표준 심볼(NQ=F·ES=F·RTY=F·YM=F)로 통일
  const SYMBOL_ALIAS = {
    NAS100USD: 'NQ=F', QQQ: 'NQ=F',
    SPX500USD: 'ES=F', SPY: 'ES=F',
    US2000USD: 'RTY=F', IWM: 'RTY=F',
    US30USD: 'YM=F',
  };
  const resolveSymbol = (t) => (t && SYMBOL_ALIAS[t] ? SYMBOL_ALIAS[t] : t);

  const sma = (arr, n, i) => { if (i + 1 < n) return null; let s = 0; for (let k = i - n + 1; k <= i; k++) s += arr[k]; return s / n; };
  const pct = (a, b) => (a / b - 1) * 100;

  function fmtNum(v, dec) {
    if (v === null || v === undefined || isNaN(v)) return '-';
    return v.toLocaleString('en-US', { minimumFractionDigits: dec, maximumFractionDigits: dec });
  }
  function fmtPrice(ticker, v) {
    if (v === null || v === undefined || isNaN(v)) return '-';
    const u = S.UNIVERSE[resolveSymbol(ticker)];
    const dec = u?.dec ?? 2;
    const unit = u?.unit ?? '$';
    const s = fmtNum(v, dec);
    if (unit === '%') return s + '%';
    if (unit === '$') return '$' + s;
    return s;
  }
  const fmtPct = (v, d = 1) => (v === null || v === undefined || isNaN(v) ? '-' : (v > 0 ? '+' : '') + v.toFixed(d) + '%');

  // ---------- 날짜 ↔ 거래일 순번 ----------
  const DATES = S.DATES;
  const DATE_IDX = Object.fromEntries(DATES.map((d, i) => [d, i]));
  function addWeekdays(dateStr, n) {
    const d = new Date(dateStr + 'T00:00:00Z'); let k = 0;
    while (k < n) { d.setUTCDate(d.getUTCDate() + 1); const w = d.getUTCDay(); if (w !== 0 && w !== 6) k++; }
    return d.toISOString().slice(0, 10);
  }
  function idxForDate(date, dates = DATES) {
    if (dates === DATES && date in DATE_IDX) return DATE_IDX[date];
    const last = dates[dates.length - 1];
    if (date > last) {
      if (dates === DATES) {
        let i = dates.length - 1, d = last;
        while (d < date && i < dates.length + 2000) { d = addWeekdays(d, 1); i++; }
        return i;
      }
      // 주봉 연장
      const diffDays = (new Date(date + 'T00:00:00Z') - new Date(last + 'T00:00:00Z')) / 86400000;
      return dates.length - 1 + Math.round(diffDays / 7);
    }
    for (let i = 0; i < dates.length; i++) if (dates[i] >= date) return i;
    return 0;
  }
  function dateForIdx(i, dates = DATES) {
    i = Math.round(i);
    if (i < 0) return dates[0];
    if (i < dates.length) return dates[i];
    if (dates === DATES) return addWeekdays(dates[dates.length - 1], i - (dates.length - 1));
    const d = new Date(dates[dates.length - 1] + 'T00:00:00Z');
    d.setUTCDate(d.getUTCDate() + (i - (dates.length - 1)) * 7);
    return d.toISOString().slice(0, 10);
  }

  // ---------- 일봉 → 주봉 묶기 ----------
  const weeklyCache = {};
  function weeklyBars(t) {
    const key = resolveSymbol(t);
    if (weeklyCache[key]) return weeklyCache[key];
    const bars = S.BARS[key]; if (!bars) return [];
    const out = [];
    let cur = null, curKey = null;
    for (const b of bars) {
      const d = new Date(b.time + 'T00:00:00Z');
      const day = d.getUTCDay() || 7; // 월=1..일=7
      d.setUTCDate(d.getUTCDate() - (day - 1));
      const wk = d.toISOString().slice(0, 10);
      if (wk !== curKey) {
        if (cur) out.push(cur);
        curKey = wk;
        cur = { time: wk, open: b.open, high: b.high, low: b.low, close: b.close, volume: b.volume };
      } else {
        cur.high = Math.max(cur.high, b.high);
        cur.low = Math.min(cur.low, b.low);
        cur.close = b.close;
        cur.volume += b.volume;
      }
    }
    if (cur) out.push(cur);
    weeklyCache[key] = out;
    return out;
  }

  // 새로 받은 봉으로 바꾸고, 앞서 계산해 둔 값을 지운다(fresh.js)
  function putBars(t, bars) { S.BARS[t] = bars; delete statsCache[t]; delete weeklyCache[t]; }

  function maSeriesFromBars(bars, n) {
    const c = bars.map(b => b.close);
    const out = [];
    for (let i = 0; i < c.length; i++) {
      const v = sma(c, n, i);
      if (v !== null) out.push({ time: bars[i].time, value: +v.toFixed(5) });
    }
    return out;
  }
  function maSeries(t, n) { return maSeriesFromBars(S.BARS[resolveSymbol(t)], n); }

  // ---------- 스윙 고점/저점 마커 ----------
  function swingMarkers(bars, k = 4) {
    const out = [];
    for (let i = k; i < bars.length - k; i++) {
      let isHigh = true, isLow = true;
      for (let j = i - k; j <= i + k; j++) {
        if (j === i) continue;
        if (bars[j].high >= bars[i].high) isHigh = false;
        if (bars[j].low <= bars[i].low) isLow = false;
      }
      if (isHigh) out.push({ time: bars[i].time, position: 'aboveBar', color: '#B43B3B', shape: 'arrowDown', size: 0.65 });
      else if (isLow) out.push({ time: bars[i].time, position: 'belowBar', color: '#1D6F42', shape: 'arrowUp', size: 0.65 });
    }
    return out;
  }

  // ---------- 종목별 지표 ----------
  const statsCache = {};
  function stockStats(t) {
    const key = resolveSymbol(t);
    if (statsCache[key]) return statsCache[key];
    const bars = S.BARS[key]; if (!bars) return null;
    const c = bars.map(b => b.close); const n = c.length - 1;
    const st = {
      ticker: key, close: c[n], prevClose: c[n - 1],
      chg1d: pct(c[n], c[n - 1]), chg1dAbs: c[n] - c[n - 1],
      ma10: sma(c, 10, n), ma20: sma(c, 20, n), ma50: sma(c, 50, n), ma100: sma(c, 100, n), ma200: sma(c, 200, n),
      high52: Math.max(...bars.slice(-252).map(b => b.high)),
      low52: Math.min(...bars.slice(-252).map(b => b.low)),
      ret1m: pct(c[n], c[n - 21]), ret5d: pct(c[n], c[n - 5]),
      chg5dAbs: c[n] - c[n - 5],
      volume: bars[n].volume,
    };
    st.gap20 = pct(st.close, st.ma20);
    st.vs200 = pct(st.close, st.ma200);
    st.fromHigh52 = pct(st.close, st.high52);
    statsCache[key] = st;
    return st;
  }

  // ---------- 선 기하 계산 전용 (판정은 하지 않음 — Python line_judge.py 결과만 읽음) ----------
  function interpEdgePrice(a, b, x, useLog) {
    if (a.idx === b.idx) return b.price;
    const t = (x - a.idx) / (b.idx - a.idx);
    if (useLog && a.price > 0 && b.price > 0) return a.price * Math.pow(b.price / a.price, t);
    return a.price + (b.price - a.price) * t;
  }

  function lineLevelAt(line, idx, dates = DATES) {
    if (line.type === 'hline') return Number(line.price);
    if ((line.type === 'trend' || line.type === 'ray') && line.p1 && line.p2) {
      const i1 = idxForDate(line.p1.time, dates), i2 = idxForDate(line.p2.time, dates);
      if (idx < Math.min(i1, i2)) return null;
      if (line.type === 'trend' && line.extend === false && idx > Math.max(i1, i2)) return null;
      const p1 = Number(line.p1.price), p2 = Number(line.p2.price);
      return interpEdgePrice({ idx: i1, price: p1 }, { idx: i2, price: p2 }, idx, p1 > 0 && p2 > 0);
    }
    return null;
  }
  function todayLevel(line) {
    const bars = S.BARS[resolveSymbol(line.ticker)];
    const dates = bars ? bars.map(b => b.time) : DATES;
    const n = dates.length - 1;
    if (line.type === 'hline' || line.type === 'trend' || line.type === 'ray') return lineLevelAt(line, n, dates);
    return null;
  }

  function triangleBoundsAt(line, x, bDates) {
    const pts = (line.points || []).map(p => ({ idx: idxForDate(p.time, bDates), price: Number(p.price) })).filter(p => !isNaN(p.price));
    if (pts.length < 3) return null;
    pts.sort((a, b) => a.idx - b.idx);
    const [p0, p1, p2] = pts;
    const useLog = p0.price > 0 && p1.price > 0 && p2.price > 0;
    let vA, vB;
    if (x <= p1.idx && p1.idx > p0.idx) {
      vA = interpEdgePrice(p0, p1, x, useLog);
      vB = interpEdgePrice(p0, p2, x, useLog);
    } else if (p2.idx > p1.idx) {
      vA = interpEdgePrice(p1, p2, x, useLog);
      vB = interpEdgePrice(p0, p2, x, useLog);
    } else {
      vA = p1.price; vB = p2.price;
    }
    const upper = Math.max(vA, vB), lower = Math.min(vA, vB);
    const mid = (upper + lower) / 2;
    const widthPct = mid > 0 ? ((upper - lower) / mid) * 100 : 0;
    return { upper, lower, mid, widthPct, apexIdx: p2.idx, barsToApex: Math.round(p2.idx - x) };
  }

  function livePosition(line) {
    const sym = resolveSymbol(line.ticker);
    const bars = S.BARS[sym];
    if (!bars || bars.length < 2) return { hasData: false, label: '시세가 없어 아직 판정 못 해요' };
    const bDates = bars.map(b => b.time);
    const n = bars.length - 1, c0 = bars[n].close;
    if (line.type === 'hline' || line.type === 'trend' || line.type === 'ray') {
      const lv = lineLevelAt(line, n, bDates);
      if (lv === null || !isFinite(lv) || lv <= 0) return { hasData: true, label: '선 범위 밖' };
      const dist = pct(c0, lv);
      const side = c0 >= lv ? '위' : '아래';
      return { hasData: true, level: lv, distance_pct: +dist.toFixed(2), label: `지금 선 ${side} ${Math.abs(dist).toFixed(1)}%` };
    }
    if (line.type === 'zone') {
      const up = Math.max(Number(line.top), Number(line.bottom)), dn = Math.min(Number(line.top), Number(line.bottom));
      if (c0 > up) return { hasData: true, upper: up, lower: dn, distance_pct: +pct(c0, up).toFixed(2), label: `지금 상단 위 ${Math.abs(pct(c0, up)).toFixed(1)}%` };
      if (c0 < dn) return { hasData: true, upper: up, lower: dn, distance_pct: +pct(c0, dn).toFixed(2), label: `지금 하단 아래 ${Math.abs(pct(c0, dn)).toFixed(1)}%` };
      const pos = up > dn ? Math.round((c0 - dn) / (up - dn) * 100) : 50;
      return { hasData: true, upper: up, lower: dn, position_pct: pos, distance_pct: 0, label: `지금 박스 안 (${pos}%)` };
    }
    if (line.type === 'channel' || line.type === 'channel2') {
      const i1 = idxForDate(line.p1.time, bDates), i2 = idxForDate(line.p2.time, bDates);
      const p1 = Number(line.p1.price), p2 = Number(line.p2.price);
      const useLog = (line.logScale !== false) && p1 > 0 && p2 > 0;
      const base = interpEdgePrice({ idx: i1, price: p1 }, { idx: i2, price: p2 }, n, useLog);
      const off = Number(line.offset || 0);
      const ratio = (line.ratio && Number(line.ratio) > 0) ? Number(line.ratio) : (useLog ? Math.max(0.05, (p1 + off) / p1) : null);
      const l1 = useLog ? base * ratio : base + off;
      let up, dn;
      if (line.type === 'channel2') {
        const l2 = useLog ? base * ratio * ratio : base + off * 2;
        const arr = [base, l1, l2].sort((a, b) => a - b);
        dn = arr[0]; up = arr[2];
      } else {
        up = Math.max(base, l1); dn = Math.min(base, l1);
      }
      if (c0 > up) return { hasData: true, upper: up, lower: dn, distance_pct: +pct(c0, up).toFixed(2), label: `지금 채널 위 ${Math.abs(pct(c0, up)).toFixed(1)}%` };
      if (c0 < dn) return { hasData: true, upper: up, lower: dn, distance_pct: +pct(c0, dn).toFixed(2), label: `지금 채널 아래 ${Math.abs(pct(c0, dn)).toFixed(1)}%` };
      const pos = up > dn ? Math.round((c0 - dn) / (up - dn) * 100) : 50;
      return { hasData: true, upper: up, lower: dn, position_pct: pos, distance_pct: 0, label: `지금 채널 안 (${pos}%)` };
    }
    if (line.type === 'triangle') {
      const bNow = triangleBoundsAt(line, n, bDates);
      if (!bNow) return { hasData: true, label: '도형 끝' };
      if (bNow.barsToApex < 0) return { hasData: true, label: '도형 끝' };
      const up = bNow.upper, dn = bNow.lower;
      if (c0 > up) return { hasData: true, upper: up, lower: dn, distance_pct: +pct(c0, up).toFixed(2), label: `지금 삼각형 위 ${Math.abs(pct(c0, up)).toFixed(1)}%` };
      if (c0 < dn) return { hasData: true, upper: up, lower: dn, distance_pct: +pct(c0, dn).toFixed(2), label: `지금 삼각형 아래 ${Math.abs(pct(c0, dn)).toFixed(1)}%` };
      const pos = up > dn ? Math.round((c0 - dn) / (up - dn) * 100) : 50;
      return { hasData: true, upper: up, lower: dn, position_pct: pos, distance_pct: 0, label: `지금 수렴 안 (${pos}%)` };
    }
    if (line.type === 'fibext' && line.p1 && line.p2 && line.p3) {
      const p1 = Number(line.p1.price), p2 = Number(line.p2.price), p3 = Number(line.p3.price);
      const lv = Number(line.target_level || 1.0);
      const tgt = (p1 > 0 && p2 > 0 && p3 > 0) ? p3 * Math.pow(p2 / p1, lv) : p3 + (p2 - p1) * lv;
      const dist = pct(c0, tgt);
      return { hasData: true, level: tgt, distance_pct: +dist.toFixed(2), label: `목표까지 ${fmtPct(dist, 1)}` };
    }
    return { hasData: true, label: '다음 리포트에서 판정해요' };
  }

  function detectPairGeometry(members) {
    if (!Array.isArray(members) || members.length !== 2) {
      return { ok: false, error: `사선 2개를 골라 주세요 (지금 ${members ? members.length : 0}개 선택됨)` };
    }
    const [a, b] = members;
    if (resolveSymbol(a.ticker) !== resolveSymbol(b.ticker)) {
      return { ok: false, error: '두 선의 종목이 달라요' };
    }
    if (!['ray', 'trend'].includes(a.type) || !['ray', 'trend'].includes(b.type)) {
      return { ok: false, error: '사선(연장선·추세선)만 묶을 수 있어요' };
    }
    const sym = resolveSymbol(a.ticker);
    const bars = S.BARS[sym];
    const dates = bars && bars.length ? bars.map(x => x.time) : DATES;
    const n = dates.length - 1;
    const startA = Math.min(idxForDate(a.p1.time, dates), idxForDate(a.p2.time, dates));
    const startB = Math.min(idxForDate(b.p1.time, dates), idxForDate(b.p2.time, dates));
    const start = Math.max(startA, startB);
    if (start > n) return { ok: false, error: '두 선이 아직 함께 시작하지 않았어요' };
    const va0 = lineLevelAt(a, start, dates), vb0 = lineLevelAt(b, start, dates);
    const va1 = lineLevelAt(a, n, dates), vb1 = lineLevelAt(b, n, dates);
    if (va0 === null || vb0 === null || !isFinite(va0) || !isFinite(vb0)) {
      return { ok: false, error: '선 값을 계산할 수 없어요' };
    }
    const sign = va0 > vb0 ? 1 : -1;
    const w0 = Math.abs(va0 - vb0) / ((va0 + vb0) / 2 || 1);
    const crossed = va1 === null || vb1 === null || (va1 - vb1) * sign <= 0;
    const w1 = crossed ? null : Math.abs(va1 - vb1) / ((va1 + vb1) / 2 || 1);
    let detected_kind = 'channel', kind_ko = '나란해요 → 채널';
    if (crossed || w1 < w0 * 0.85) {
      detected_kind = 'converge';
      kind_ko = '두 선이 점점 좁아져요 → 수렴';
    } else if (w1 > w0 * 1.15) {
      detected_kind = 'broaden';
      kind_ko = '벌어져요 → 확산';
    }
    return {
      ok: true,
      detected_kind,
      kind_ko,
      crossed,
      warn_apex: crossed ? '이미 끝난 수렴이에요. 그래도 묶을까요?' : '',
      start_idx: start,
      sign,
    };
  }

  function getSignalMap(factsOverride) {
    const f = factsOverride || S.FACTS_STATIC || {};
    const list = Array.isArray(f.chart_line_signals) ? f.chart_line_signals : [];
    const map = {};
    for (const s of list) {
      const id = s.line_id || s.id;
      if (id) map[id] = s;
    }
    return map;
  }

  function getSignalForLine(line, factsOverride) {
    const f = factsOverride || S.FACTS_STATIC || {};
    const id = typeof line === 'string' ? line : (line?.line_id || line?.id);
    const sig = id ? getSignalMap(f)[id] || null : null;
    const isModifiedAfter = !!(line && typeof line === 'object' && line.local_modified_at && (!sig || !sig.asof || line.local_modified_at.slice(0, 10) > sig.asof || line.local_modified_at));
    // 새로 긋거나 마지막 리포트 뒤 이 기기에서 고친 선은 다음 리포트에서 판정
    if (!sig || (line && typeof line === 'object' && line.local_modified_at && line._dirty_local)) {
      return { signal: null, isPending: true, asof: f.market_date || S.END || '' };
    }
    return { signal: sig, isPending: false, asof: sig.asof || f.market_date || S.END || '' };
  }

  // ---------- 2단 깔때기 ----------
  function runFunnel(lines) {
    const F = S.FACTS_STATIC; const spy = stockStats(F.benchmark);
    const userTickers = new Set(lines.map(l => l.ticker));
    const sectors = F.sectors.map(sec => {
      const peers = sec.peers.map(t => {
        const st = stockStats(t), fd = F.fundamentals[t];
        const evCount = fd.ev.reduce((a, b) => a + b, 0);
        const rs1m = st.ret1m - spy.ret1m;
        const trA = st.close > st.ma200;
        const trB = !trA && st.close > st.ma50 && rs1m > 0;
        const trC = userTickers.has(t);
        const tracks = [trA && 'A', trB && 'B', trC && 'C'].filter(Boolean);
        const mechPass = fd.liquidity_ok && evCount >= 3 && (trA || trB);
        const pass = mechPass || trC;
        let reason;
        if (!fd.liquidity_ok) reason = '유동성 부족';
        else if (evCount < 3 && !(trA || trB)) reason = `버는 증거 부족(${evCount}/5) + 추세 탈락`;
        else if (evCount < 3) reason = `버는 증거 부족(${evCount}/5)`;
        else if (!(trA || trB)) reason = st.close > st.ma50 ? '50일선 위지만 시장보다 약함(RS 마이너스)' : '200일선·50일선 모두 아래';
        else reason = `트랙 ${tracks.filter(x => x !== 'C').join('')} · 버는 증거 ${evCount}/5`;
        if (trC && !mechPass) reason = `사용자 선 우선 통과 (기계 기준: ${reason})`;
        return { ticker: t, name: S.UNIVERSE[t].name, liquidity_ok: fd.liquidity_ok, ev: fd.ev, evCount, tracks, trA, trB, trC, pass, mechPass, reason, eps_accel: fd.eps_accel, rs1m, close: st.close, vs200: st.vs200 };
      });
      return { sector: sec.sector, etf: sec.etf, peers };
    });
    const passed = sectors.flatMap(s => s.peers).filter(p => p.pass);
    const byE = [...passed].sort((a, b) => b.eps_accel - a.eps_accel);
    const byR = [...passed].sort((a, b) => b.rs1m - a.rs1m);
    passed.forEach(p => { p.rankE = byE.indexOf(p) + 1; p.rankR = byR.indexOf(p) + 1; p.rankAvg = (p.rankE + p.rankR) / 2; });
    const ranked = [...passed].sort((a, b) => a.rankAvg - b.rankAvg || b.rs1m - a.rs1m);
    ranked.forEach((p, i) => p.rank = i + 1);
    return { sectors, ranked };
  }

  // ---------- 매크로 ----------
  function macro() {
    const F = S.FACTS_STATIC.macro;
    const y = stockStats('US02Y'), hi = stockStats('HYG/IEF'), vix = stockStats('VIX'), smh = stockStats('SMH'), cu = stockStats('XCUUSD');
    const rrpDisplay = F.rrp.value_bn < 100 ? '잔액 소진(해석 제외)' : null;
    return {
      cards: [
        { key: 'US02Y', label: '2년물 금리', value: fmtPrice('US02Y', y.close), sub: `5일 ${(y.chg5dAbs * 100 >= 0 ? '+' : '') + Math.round(y.chg5dAbs * 100)}bp`, tone: y.chg5dAbs < 0 ? 'up' : 'down' },
        { key: 'HYG/IEF', label: 'HYG/IEF (순수신용)', value: fmtPrice('HYG/IEF', hi.close), sub: `5일 ${fmtPct(hi.ret5d)}`, tone: hi.ret5d >= 0 ? 'up' : 'down' },
        { key: 'VIX', label: 'VIX 공포지수', value: fmtPrice('VIX', vix.close), sub: `1일 ${fmtPct(vix.chg1d)}`, tone: vix.chg1d <= 0 ? 'up' : 'down' },
        { key: 'SMH', label: 'SMH 반도체', value: fmtPrice('SMH', smh.close), sub: smh.close > smh.ma200 ? '200일선 위' : '200일선 아래', tone: smh.close > smh.ma200 ? 'up' : 'down' },
        { key: 'XCUUSD', label: '구리 (XCUUSD)', value: fmtPrice('XCUUSD', cu.close), sub: `1개월 ${fmtPct(cu.ret1m)}`, tone: cu.ret1m >= 0 ? 'up' : 'down' },
        { key: 'RRP', label: '역레포 잔액', value: rrpDisplay ? '잔액 소진' : F.rrp.value_bn + 'B', sub: rrpDisplay ? '(해석 제외)' : '', tone: 'muted' },
      ],
    };
  }

  // ---------- 포트폴리오 점검 ----------
  function checkHolding(h, lines) {
    const st = stockStats(h.ticker);
    if (!st) return { ...h, noData: true };
    const pnl = pct(st.close, h.avg_price);
    const checks = [];
    if (pnl >= 10) {
      checks.push({ label: '본전', ok: st.close > h.avg_price, text: st.close > h.avg_price ? '본전 위' : '본전 이탈' });
      checks.push({ label: '10일선', ok: st.close > st.ma10, text: st.close > st.ma10 ? '10일선 위' : '10일선 아래' });
      checks.push({ label: '20일선', ok: st.close > st.ma20, text: st.close > st.ma20 ? '20일선 위' : '20일선 아래' });
      if (h.take_profit) {
        const d = pct(h.take_profit, st.close);
        checks.push({ label: '익절선', ok: st.close < h.take_profit, text: st.close >= h.take_profit ? '익절선 도달' : `익절선까지 ${d.toFixed(1)}%` });
      }
    }
    const warns = [];
    if (st.gap20 >= 15) warns.push({ type: 'gap', text: `고이격: 20일선보다 ${st.gap20.toFixed(1)}% 위` });
    if (st.close < st.ma200) warns.push({ type: 'trend', text: '200일선 아래 (추세 생존 실패)' });
    const mr = (S.NEON?.material_risk || {})[h.ticker];
    if (mr) warns.push({ type: 'material', text: mr });
    const myLines = lines.filter(l => l.ticker === h.ticker);
    return { ...h, st, pnl, checks, warns, lineCount: myLines.length, protectOn: pnl >= 10 };
  }

  // 예측 채점표 = 장부(ledger.json)의 핵심 주장 하나만 봐요. 성적은 Python이 계산한 LEDGER.scorecard 그대로 (2026-12-12)
  function predictions() {
    const L = S.LEDGER || {};
    const sc = L.scorecard || {};
    const list = (L.claims || []).map(c => {
      let live = null;
      if (c.grade === '진행 중' && c.level != null && c.ticker && S.BARS[c.ticker]) {
        const cl = stockStats(c.ticker)?.close;
        if (cl != null) live = (c.direction === 'above' ? cl >= c.level : cl <= c.level) ? '현재 기준 충족' : '현재 기준 미충족';
      }
      const ruleText = { hold_until_expiry: '만기까지 지킴', touch_by_expiry: '만기 전 닿음', close_at_expiry: '만기 종가', manual: '수동(성적 제외)' }[c.grade_rule] || '';
      return {
        ticker: c.ticker || '-', claim: c.claim || '', prob: c.prob, expires: c.expires || '-',
        result: c.grade || '진행 중', memo: c.evidence || c.manual_reason || '', live, ruleText,
        scored: c.scored !== false && c.grade !== '대체', auto_grade: c.graded_by === 'python',
      };
    });
    return {
      list,
      graded: sc.graded || 0,
      hit: (sc.hit || 0) + (sc.whipsaw_defended || 0),
      whipsaw: sc.whipsaw_defended || 0,
      rate: (sc.hit_rate_pct == null) ? null : sc.hit_rate_pct,
      brier: sc.brier,
      label: sc.label || '',
      smallSample: sc.small_sample !== false,
    };
  }

  function invalidationText(inv, lines, ticker) {
    if (inv.custom_text) return fillPlaceholders(inv.custom_text, lines);
    const line = lines.find(l => l.id === inv.line_id);
    if (line) {
      const lv = line.type === 'zone' ? (inv.direction === 'above' ? Math.max(line.top, line.bottom) : Math.min(line.top, line.bottom)) : todayLevel(line);
      const p = fmtPrice(line.ticker, lv);
      if (inv.fallback_text) return fillPlaceholders(inv.fallback_text, lines);
      return inv.direction === 'above'
        ? `단, 사용자가 그은 ${p} 선을 종가로 넘기면 이 의견은 폐기해요.`
        : `단, 사용자가 그은 ${p} 선을 종가로 깨면 이 의견은 폐기해요.`;
    }
    const st = stockStats(ticker);
    const p = fmtPrice(ticker, st ? st.ma50 : null);
    return `단, 기준이 되던 사용자 선이 지워져서 50일선(${p})을 대신 써요. 이 선을 종가로 ${inv.direction === 'above' ? '넘기면' : '깨면'} 이 의견은 폐기해요.`;
  }

  function fillPlaceholders(text, lines) {
    return text
      .replace(/\{\{line:([\w-]+)\}\}/g, (_, id) => { const l = lines.find(x => x.id === id); return l ? fmtPrice(l.ticker, l.type === 'zone' ? l.bottom : todayLevel(l)) : '(지워진 선)'; })
      .replace(/\{\{close:([\w/]+)\}\}/g, (_, t) => fmtPrice(t, stockStats(t)?.close));
  }

  window.CR_ENGINE = {
    SYMBOL_ALIAS, resolveSymbol, TV_BLUE,
    SHAPE_DEFS, VIEW_DEFS, SHAPE_KO, VIEW_KO, INDICATOR_TICKERS, viewHasExit, viewAllowedForShape,
    defaultShapeForType, defaultViewForLine, normShape, normView,
    lineTagShort, lineChartLabel, meaningColor, meaningPriority, formatSince,
    roleLabel, roleShort, shapeDescription, triangleBoundsAt,
    fmtNum, fmtPrice, fmtPct, pct, stockStats, putBars, weeklyBars, maSeries, maSeriesFromBars, swingMarkers,
    idxForDate, dateForIdx, lineLevelAt, todayLevel, livePosition, detectPairGeometry,
    getSignalMap, getSignalForLine,
    runFunnel, macro, checkHolding,
    predictions, invalidationText, fillPlaceholders,
  };
})();
