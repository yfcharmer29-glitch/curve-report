/* =========================================================
 * engine.js — "수집·계산관(Python)" 대역
 * 프로토타입에서는 브라우저가 계산하지만, 운영에서는 같은 규칙을
 * Python이 계산해 facts.json에 넣어요. (규칙: docs/02_schema.md)
 * ========================================================= */
(function () {
  'use strict';
  const S = window.CR_SAMPLE;

  // TradingView 시그니처 블루 기본색 & 7종 역할 세분화 (구버전 태그 자동 호환)
  const TV_BLUE = '#2962FF';
  const ROLE_DEFS = [
    { id: 'support',       label: '지지선 / 방어 구간',     short: '지지/방어',  color: TV_BLUE },
    { id: 'resistance',    label: '저항선 / 매물대',       short: '저항/매물',  color: TV_BLUE },
    { id: 'breakout',      label: '돌파 확인선 (트리거)',  short: '돌파 확인',  color: TV_BLUE },
    { id: 'invalidation',  label: '논리 철회선 (무효 기준)', short: '논리 철회', color: TV_BLUE },
    { id: 'convergence',   label: '수렴 / 패턴 구간',      short: '수렴/패턴',  color: TV_BLUE },
    { id: 'liquidity_fvg', label: '유동성 / FVG 존',       short: '유동성/FVG', color: TV_BLUE },
    { id: 'target',        label: '목표가 / 익절 구간',    short: '목표/익절',  color: TV_BLUE },
  ];
  const LEGACY_ROLE_MAP = {
    '지지/방어 박스': 'support',
    '지지선 / 방어 구간': 'support',
    '저항선 / 매물대': 'resistance',
    '돌파 목표선': 'breakout',
    '돌파 확인선 (트리거)': 'breakout',
    '논리 철회선': 'invalidation',
    '논리 철회선 (무효 기준)': 'invalidation',
    '가설무효': 'invalidation',
    '가설검증': 'convergence',
    '진입관찰': 'convergence',
    '수렴 / 패턴 구간': 'convergence',
    '유동성 / FVG 존': 'liquidity_fvg',
    '익절/유동성': 'target',
    '목표가 / 익절 구간': 'target',
  };
  const ROLE_BY_ID = Object.fromEntries(ROLE_DEFS.map(r => [r.id, r]));
  function normalizeRole(role) {
    if (!role) return 'support';
    if (ROLE_BY_ID[role]) return role;
    return LEGACY_ROLE_MAP[role] || 'support';
  }
  function roleLabel(role) {
    const id = normalizeRole(role);
    return ROLE_BY_ID[id]?.label || String(role || '지지선 / 방어 구간');
  }
  function roleShort(role) {
    const id = normalizeRole(role);
    return ROLE_BY_ID[id]?.short || roleLabel(role);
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

  // ---------- 사용자 선 판정 ----------
  function lineLevelAt(line, idx, dates = DATES) {
    if (line.type === 'hline') return line.price;
    if (line.type === 'trend' || line.type === 'ray') {
      const i1 = idxForDate(line.p1.time, dates), i2 = idxForDate(line.p2.time, dates);
      if (i1 === i2) return line.p2.price;
      return line.p1.price + (line.p2.price - line.p1.price) * (idx - i1) / (i2 - i1);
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

  function parseConfirmDays(line) {
    const rule = `${line.whipsaw_rule || ''} ${line.description || ''} ${line.note || ''}`;
    if (/2거래일|이틀 연속|2일 연속|1거래일 내 복귀|다음 날 복귀/.test(rule)) return 2;
    if (/즉시 철회|당일 종가 이탈|1거래일 이탈|종가 이탈 시 즉시/.test(rule)) return 1;
    return 2;
  }

  function interpEdgePrice(a, b, x, useLog) {
    if (a.idx === b.idx) return b.price;
    const t = (x - a.idx) / (b.idx - a.idx);
    if (useLog && a.price > 0 && b.price > 0) return a.price * Math.pow(b.price / a.price, t);
    return a.price + (b.price - a.price) * t;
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

  function judgeLine(line) {
    const bars = S.BARS[resolveSymbol(line.ticker)];
    if (!bars || bars.length < 2) return { status: '시세 없음', tone: 'muted', box_state: null };
    const bDates = bars.map(b => b.time);
    const n = bars.length - 1, last = bars[n], prev = bars[n - 1];
    const confirmDays = parseConfirmDays(line);
    const roleId = normalizeRole(line.role);

    if (line.type === 'triangle') {
      const bNow = triangleBoundsAt(line, n, bDates);
      const bPrev = triangleBoundsAt(line, n - 1, bDates);
      if (!bNow) return { status: '꼭짓점 부족', tone: 'muted', box_state: null };
      let box_state, status, tone;
      if (last.close > bNow.upper) {
        box_state = 'BREAKOUT_UP'; tone = 'up';
        status = `삼각형 상단 종가 돌파 (상단 ${fmtPrice(line.ticker, bNow.upper)})`;
      } else if (last.close < bNow.lower) {
        box_state = 'BREAKDOWN'; tone = 'down';
        status = `삼각형 하단 종가 이탈 (하단 ${fmtPrice(line.ticker, bNow.lower)})`;
      } else {
        const prevOut = bPrev && (prev.close > bPrev.upper || prev.close < bPrev.lower);
        const intraOut = last.high > bNow.upper || last.low < bNow.lower;
        if (intraOut || prevOut) {
          box_state = 'WHIPSAW_RECOVERED'; tone = 'up';
          status = '휩쏘 방어 — 경계 이탈 후 삼각형 내부 복귀';
        } else if ((bNow.barsToApex >= 0 && bNow.barsToApex <= 5) || bNow.widthPct <= 2.5) {
          box_state = 'NEAR_APEX'; tone = 'warn';
          status = `꼭짓점 근접 (잔여 ${Math.max(0, bNow.barsToApex)}거래일 · 폭 ${bNow.widthPct.toFixed(1)}%)`;
        } else {
          box_state = 'IN_TRIANGLE'; tone = 'neutral';
          status = `삼각형 내부 수렴 중 (잔여 ${bNow.barsToApex}거래일 · 폭 ${bNow.widthPct.toFixed(1)}%)`;
        }
      }
      return {
        status, tone, box_state,
        upper_now: bNow.upper, lower_now: bNow.lower,
        bars_to_apex: bNow.barsToApex, width_pct: Number(bNow.widthPct.toFixed(2)),
        level: bNow.mid, distance_pct: pct(last.close, bNow.mid),
      };
    }

    if (line.type === 'zone') {
      const i1 = idxForDate(line.t1, bDates), i2 = idxForDate(line.t2, bDates);
      const top = Math.max(line.top, line.bottom), bot = Math.min(line.top, line.bottom);
      if (!line.extend && n > i2) return { status: '박스 기간 종료', tone: 'muted', level: null, box_state: null };
      if (n < Math.min(i1, i2)) return { status: '박스 시작 전', tone: 'muted', level: null, box_state: null };
      const mid = (top + bot) / 2;
      let status, tone, box_state;
      if (last.close > top) {
        box_state = 'BREAKOUT_UP'; tone = 'up';
        status = prev.close <= top ? '상단 돌파 (BREAKOUT_UP)' : (last.low <= top ? '상단 지지 후 돌파 유지' : '박스 상단 위 유지');
      } else if (last.close >= bot) {
        if (last.low < bot) { box_state = 'WHIPSAW_RECOVERED'; status = '휩쏘 방어 (장중 하단 이탈 후 종가 복귀)'; tone = 'up'; }
        else if (prev.close < bot) { box_state = 'WHIPSAW_RECOVERED'; status = '휩쏘 방어 (직전일 이탈 후 당일 복귀)'; tone = 'up'; }
        else { box_state = 'IN_BOX'; status = '박스 내부 수렴 중 (IN_BOX)'; tone = 'neutral'; }
      } else {
        if (confirmDays <= 1 || prev.close < bot) {
          box_state = 'INVALIDATED'; status = '이탈 확정 · 논리 철회 (INVALIDATED)'; tone = 'down';
        } else {
          box_state = 'BREACH_DAY1'; status = '하단 이탈 1일차 경계 (BREACH_DAY1)'; tone = 'warn';
        }
      }
      return { status, tone, box_state, level: null, top, bot, distance_pct: pct(last.close, mid) };
    }
    if (line.type === 'channel' || line.type === 'channel2') {
      const i1 = idxForDate(line.p1.time, bDates), i2 = idxForDate(line.p2.time, bDates);
      const useLog = (line.logScale !== false) && line.p1.price > 0 && line.p2.price > 0;
      const t = i1 === i2 ? 1 : (n - i1) / (i2 - i1);
      const base = useLog ? line.p1.price * Math.pow(line.p2.price / line.p1.price, t)
        : (i1 === i2 ? line.p2.price : line.p1.price + (line.p2.price - line.p1.price) * t);
      const ratio = (line.ratio && line.ratio > 0)
        ? line.ratio
        : (useLog ? Math.max(0.05, (line.p1.price + (line.offset || 0)) / line.p1.price) : null);
      const line1 = useLog ? base * ratio : base + (line.offset || 0);
      if (line.type === 'channel2') {
        const line2 = useLog ? base * ratio * ratio : base + (line.offset || 0) * 2;
        const lvls = [base, line1, line2].sort((a, b) => a - b);
        const [lo, mid, hi] = lvls;
        let status = '이중 채널 안 움직임', tone = 'neutral', box_state = 'IN_BOX';
        if (last.close > hi) { status = '이중 채널 최상단 돌파'; tone = 'up'; box_state = 'BREAKOUT_UP'; }
        else if (last.close < lo) { status = '이중 채널 최하단 이탈'; tone = 'down'; box_state = prev.close < lo ? 'INVALIDATED' : 'BREACH_DAY1'; }
        else if (last.close >= mid) { status = '이중 채널 상단 구간'; tone = 'up'; box_state = 'IN_BOX'; }
        else { status = '이중 채널 하단 구간'; tone = 'neutral'; box_state = 'IN_BOX'; }
        return { status, tone, box_state, level: mid, distance_pct: pct(last.close, mid) };
      }
      const top = Math.max(base, line1), bot = Math.min(base, line1);
      let status = '채널 안에서 움직임', tone = 'neutral', box_state = 'IN_BOX';
      if (last.close > top) { status = '채널 상단 돌파'; tone = 'up'; box_state = 'BREAKOUT_UP'; }
      else if (last.close < bot) { status = '채널 하단 이탈'; tone = 'down'; box_state = prev.close < bot ? 'INVALIDATED' : 'BREACH_DAY1'; }
      return { status, tone, box_state, level: (top + bot) / 2, distance_pct: pct(last.close, (top + bot) / 2) };
    }
    if (line.type === 'fib') {
      const hi = Math.max(line.p1.price, line.p2.price), lo = Math.min(line.p1.price, line.p2.price);
      const r = (last.close - lo) / (hi - lo || 1);
      const f618 = hi - (hi - lo) * 0.618, f382 = hi - (hi - lo) * 0.382;
      let status = `되돌림 구간 (${(r * 100).toFixed(0)}%)`, tone = 'neutral';
      if (last.close > hi) { status = '피보나치 고점 위 돌파'; tone = 'up'; }
      else if (last.close < lo) { status = '피보나치 저점 이탈'; tone = 'down'; }
      else if (last.close >= f618 && last.close <= f382) { status = '황금 되돌림 구간 (0.382~0.618)'; tone = 'up'; }
      return { status, tone, box_state: null, level: (hi + lo) / 2, distance_pct: pct(last.close, (hi + lo) / 2) };
    }
    if (line.type === 'fibext' && line.p1 && line.p2 && line.p3) {
      const p1 = line.p1.price, p2 = line.p2.price, p3 = line.p3.price;
      const useLog = p1 > 0 && p2 > 0 && p3 > 0;
      const lvl = (r) => useLog ? p3 * Math.pow(p2 / p1, r) : p3 + (p2 - p1) * r;
      const upDir = p2 >= p1;
      const lv100 = lvl(1), lv1618 = lvl(1.618);
      const extRatio = useLog
        ? (Math.log(p2 / p1) ? Math.log(Math.max(last.close, 1e-6) / p3) / Math.log(p2 / p1) : 0)
        : ((p2 - p1) ? (last.close - p3) / (p2 - p1) : 0);
      let status = `확장 ${extRatio.toFixed(2)} 구간`, tone = 'neutral';
      if (upDir ? last.close >= lv1618 : last.close <= lv1618) { status = '1.618 확장 목표 도달'; tone = 'up'; }
      else if (upDir ? last.close >= lv100 : last.close <= lv100) { status = '1.0 확장 구간 돌파'; tone = 'up'; }
      else if (upDir ? last.close < p3 : last.close > p3) { status = '기점(0.0) 이탈'; tone = 'down'; }
      return { status, tone, box_state: null, level: lv100, distance_pct: pct(last.close, lv100) };
    }
    const lv = lineLevelAt(line, n, bDates), lvPrev = lineLevelAt(line, n - 1, bDates);
    const isInvalRole = roleId === 'invalidation';
    const isTargetRole = roleId === 'breakout' || roleId === 'target';
    let status, tone, box_state = null;
    if (isInvalRole) {
      if (last.close < lv) {
        if (confirmDays <= 1 || prev.close < lvPrev) { box_state = 'INVALIDATED'; status = '이탈 확정 · 논리 철회 (INVALIDATED)'; tone = 'down'; }
        else { box_state = 'BREACH_DAY1'; status = '철회선 이탈 1일차 경계 (BREACH_DAY1)'; tone = 'warn'; }
      } else if (last.low < lv || prev.close < lvPrev) {
        box_state = 'WHIPSAW_RECOVERED'; status = '휩쏘 방어 (철회선 이탈 후 종가 복귀)'; tone = 'up';
      } else {
        box_state = 'IN_BOX'; status = '철회선 위 유지'; tone = 'up';
      }
      return { status, tone, box_state, level: lv, distance_pct: pct(last.close, lv) };
    }
    if (isTargetRole && last.close >= lv) box_state = 'BREAKOUT_UP';
    if (prev.close < lvPrev && last.close >= lv) { status = '오늘 상향 돌파'; tone = 'up'; }
    else if (prev.close > lvPrev && last.close <= lv) { status = '오늘 하향 이탈'; tone = 'down'; }
    else if (last.low <= lv && last.high >= lv) { status = last.close >= lv ? '장중 터치 후 위 마감' : '장중 터치 후 아래 마감'; tone = 'neutral'; }
    else if (Math.abs(pct(last.close, lv)) <= 0.5) { status = '터치 직전 (0.5% 이내)'; tone = 'neutral'; }
    else if (last.close > lv) { status = '위에서 유지'; tone = 'up'; }
    else { status = '아래에서 눌림'; tone = 'down'; }
    return { status, tone, box_state, level: lv, distance_pct: pct(last.close, lv) };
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
    const mr = S.NEON.material_risk[h.ticker];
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
    SYMBOL_ALIAS, resolveSymbol, TV_BLUE, ROLE_DEFS, normalizeRole, roleLabel, roleShort, shapeDescription, triangleBoundsAt,
    fmtNum, fmtPrice, fmtPct, pct, stockStats, weeklyBars, maSeries, maSeriesFromBars, swingMarkers,
    idxForDate, dateForIdx, lineLevelAt, todayLevel, judgeLine, runFunnel, macro, checkHolding,
    predictions, invalidationText, fillPlaceholders,
  };
})();
