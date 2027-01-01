// 분봉: 지금 움직이는 것만 본다. 선 긋기와 주문은 일봉에서 하고, desk.js가 볼 때만 이 창으로 일봉을 덮는다.
//   주식: 이 PC의 토스 매매 프로그램이 1초마다 보내 주는 1분봉을 직접 그린다(js/trade.js의 mins). 그 PC에서만 보이고, 받은 봉은 어디에도 저장하지 않는다.
//   지수 선물, 원자재, 환율, 비트코인: 트레이딩뷰가 무료로 내주는 차트를 그쪽 주소의 창(iframe)으로 띄운다. 그쪽 코드는 이 페이지의 저장소와 열쇠에 닿지 못한다.
// SRC에는 그 차트에서 늦지 않게 나오는 것만 적는다(2027-01-01 장중에 하나씩 띄워 보고 골랐다). 미국 주식은 15분 늦게 나오고, 선물 자체(ES1!, NQ1!)와 국채 금리는 막혀 있어서 넣지 않았다.
const MIN = (() => {
  const cfd = (s, n, o = '선물과') => ['OANDA:' + s, '오안다', `오안다의 ${n} CFD 시세예요. ${o} 같이 움직이고 값은 조금 달라요.`], oan = s => ['OANDA:' + s, '오안다', '오안다 실시간 시세예요.'];
  const SRC = {
    'NQ=F': cfd('NAS100USD', '나스닥 100'), 'ES=F': cfd('SPX500USD', 'S&P 500'), 'RTY=F': cfd('US2000USD', '러셀 2000'), 'YM=F': cfd('US30USD', '다우 30'), NDX: cfd('NAS100USD', '나스닥 100', '지수와'), SPX: cfd('SPX500USD', 'S&P 500', '지수와'),
    WTICOUSD: oan('WTICOUSD'), BCOUSD: oan('BCOUSD'), NG: oan('NATGASUSD'), XAUUSD: oan('XAUUSD'), XCUUSD: oan('XCUUSD'), USDJPY: oan('USDJPY'),
    DXY: ['CAPITALCOM:DXY', '캐피탈닷컴', '캐피탈닷컴의 달러 지수 CFD 시세예요. 달러 지수와 값은 조금 달라요.'], VIX: ['CAPITALCOM:VIX', '캐피탈닷컴', '캐피탈닷컴의 변동성 지수 CFD 시세예요. VIX 지수와 값이 달라요.'], BTCUSDT: ['BINANCE:BTCUSDT', '바이낸스', '바이낸스 실시간 시세예요.'],
  };
  const css = v => getComputedStyle(document.documentElement).getPropertyValue(v).trim(), el = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x) e.textContent = x; return e; };
  const T = () => (BOOK.HOST && BOOK.HOST.trade) || null, stock = t => !SRC[t] && !/[^A-Z.]/.test(t) && !/^US\d/.test(t), can = t => !!SRC[t] || (stock(t) && !!T() && !!T().canMin && T().canMin()), may = t => !!SRC[t] || (stock(t) && !!T() && !!T().mayMin && T().mayMin());
  let box = null, wrap = null, tell = null, now = null;             // now: 지금 보고 있는 것 {t, n, own}

  function show(e, t, n, o) {
    if (!wrap) { box = e; wrap = el('div', 'fr'); const f = el('footer'), a = el('a', '', 'TradingView'); a.target = '_blank'; a.rel = 'noopener'; a.title = '트레이딩뷰에서 크게 보기'; f.append(el('span'), a); wrap.append(el('p', '', '차트를 불러오고 있어요')); e.append(wrap, f); }
    const s = SRC[t], [w, a] = box.lastChild.children; clearTimeout(off); w.textContent = w.title = s ? s[2] : '토스 실시간 시세예요. 색이 깔린 곳은 정규장이 아닌 시간이에요.'; a.hidden = !s; box.hidden = false;
    if (s) { rest(); a.href = 'https://kr.tradingview.com/chart/?symbol=' + encodeURIComponent(s[0]); frame([s[0], n, o.dark].join(), url(s[0], n, o.dark), `${s[0]} ${n}분봉`); } else { for (const x of pool.values()) x.classList.remove('on'); run(t, n, o); }
    now = { t, n, own: !s };
  }
  function hide() { if (!box || box.hidden) return; box.hidden = true; now = null; rest(); clearTimeout(off); off = setTimeout(() => { for (const x of pool.values()) x.remove(); pool.clear(); }, 6e4); }      // 일봉으로 돌아가고 1분 뒤에는 받기도 멈춘다

  // ── 트레이딩뷰의 창
  let pool = new Map(), off = null;                                 // pool: 띄워 둔 창. 번갈아 볼 때 기다리지 않게 마지막 셋까지 남긴다
  const url = (s, n, dark) => 'https://www.tradingview-widget.com/embed-widget/advanced-chart/?locale=kr#' + encodeURIComponent(JSON.stringify({ autosize: true, symbol: s, interval: String(n), timezone: 'Asia/Seoul', theme: dark ? 'dark' : 'light', style: '1', locale: 'kr', backgroundColor: css('--bg'), gridColor: css('--grid'), hide_side_toolbar: true, hide_top_toolbar: true, hide_volume: true, allow_symbol_change: false, save_image: false, calendar: false, support_host: 'https://www.tradingview.com', width: '100%', height: '100%', utm_source: location.hostname, utm_medium: 'widget', utm_campaign: 'advanced-chart', 'page-uri': location.host + location.pathname }));
  function frame(k, src, title) {
    let f = pool.get(k);
    if (f) pool.delete(k); else { f = el('iframe'); f.title = title; f.setAttribute('sandbox', 'allow-scripts allow-same-origin allow-popups allow-popups-to-escape-sandbox'); f.referrerPolicy = 'origin'; f.src = src; wrap.append(f); }
    pool.set(k, f); for (const [q, x] of pool) if (pool.size > 3 && q !== k) { x.remove(); pool.delete(q); }
    for (const [q, x] of pool) x.classList.toggle('on', q === k);
  }

  // ── 직접 그리는 분봉. B: {시작한 분: [시, 고, 저, 종, 거래량]}, R: 화면에 놓은 봉, S: 장의 시각(분) [[시작, 끝, 이름표]]
  const LC = LightweightCharts, KST = 540, W = { day: '데이마켓', pre: '프리마켓', reg: '정규장', post: '애프터마켓' }, two = x => String(x).padStart(2, '0'), hm = s => `${two(Math.floor(s / 3600) % 24)}:${two(Math.floor(s / 60) % 60)}`, md = s => { const d = new Date(s * 1e3); return `${d.getUTCMonth() + 1}/${d.getUTCDate()}`; };
  let ow = null, lg = null, msg = null, chart = null, cs = null, vs = null, B = new Map(), R = [], S = [], stop = null, L = [], tags = [], was = '', dec = 2, fresh = 0, raf = 0, sleep = null;
  const ses = k => { const x = S.find(y => k >= y[0] && k < y[1]); return x ? x[2] : ''; }, num = x => CHART.num(x, dec);
  const bg = ['bottom', 'top'].map(at => ({ zOrder: () => at, renderer: () => ({ draw: g => g.useMediaCoordinateSpace(({ context: c, mediaSize: z }) => {      // 정규장이 아닌 시간은 바탕에 옅은 색을 깔고, 그 위에 이름을 적는다
    if (!chart || !R.length) return; const X = i => chart.timeScale().logicalToCoordinate(i), w = Math.abs(X(1) - X(0)) / 2; c.font = '500 12px ' + css('--font'); c.textBaseline = 'top';
    for (let i = 0, j; i < R.length; i = j) { const s = R[i].s; for (j = i + 1; j < R.length && R[j].s === s;) j++; if (!s || s === 'reg') continue; const a = X(i) - w, b = X(j - 1) + w; if (b < 0 || a > z.width) continue; if (at === 'bottom') { c.fillStyle = css('--shade'); c.fillRect(a, 0, b - a, z.height); continue; } const x = Math.max(a, 0) + 10; if (b - x > 62) { c.fillStyle = css('--mu'); c.fillText(W[s], x, 40); } }
  }) }) }));
  function make() {
    ow = el('div', 'ow'); lg = el('div', 'lg'); msg = el('p', 'ms'); wrap.append(ow, lg, msg);
    chart = LC.createChart(ow, { autoSize: true, layout: { attributionLogo: true }, rightPriceScale: { scaleMargins: { top: .1, bottom: .2 } }, timeScale: { timeVisible: true, secondsVisible: false, rightOffset: 6, barSpacing: 7, minBarSpacing: .6, tickMarkFormatter: (s, k) => (k < 3 ? md(s) : hm(s)) }, crosshair: { mode: 0 }, localization: { priceFormatter: p => num(p), timeFormatter: s => `${md(s)} ${hm(s)}` } });
    vs = chart.addSeries(LC.HistogramSeries, { priceScaleId: 'vol', priceFormat: { type: 'volume' }, lastValueVisible: false, priceLineVisible: false }); chart.priceScale('vol').applyOptions({ scaleMargins: { top: .86, bottom: 0 } });
    cs = chart.addSeries(LC.CandlestickSeries, { priceLineVisible: true, lastValueVisible: true, priceLineStyle: 1, autoscaleInfoProvider: f => { const q = f(), c = R.length && R[R.length - 1].c, v = c ? tags.map(x => x.p).filter(p => Math.abs(p / c - 1) < .02) : []; if (q && q.priceRange && v.length) { q.priceRange.minValue = Math.min(q.priceRange.minValue, ...v); q.priceRange.maxValue = Math.max(q.priceRange.maxValue, ...v); } return q; } }); cs.attachPrimitive({ updateAllViews() {}, paneViews: () => bg });      // 2% 안에 있는 주문선은 늘 보이게 한다
    chart.subscribeCrosshairMove(p => say(p.point && p.logical != null ? R[p.logical] : null)); new MutationObserver(paint).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme', 'data-kr'] }); matchMedia('(prefers-color-scheme:dark)').addEventListener('change', paint);
    for (const e of ['pointerdown', 'wheel']) ow.addEventListener(e, () => { fresh = 0; }, { capture: true, passive: true });
  }
  function paint() {
    if (!chart) return; const c = { mu: css('--mu'), line: css('--line'), up: css('--up'), dn: css('--dn'), grid: css('--grid'), cross: css('--cross') };
    chart.applyOptions({ layout: { background: { type: 'solid', color: css('--bg') }, textColor: c.mu, fontFamily: css('--font'), fontSize: 13 }, grid: { vertLines: { color: c.grid }, horzLines: { color: c.grid } }, rightPriceScale: { borderColor: c.line }, timeScale: { borderColor: c.line }, crosshair: { vertLine: { color: c.mu, labelBackgroundColor: c.cross }, horzLine: { color: c.mu, labelBackgroundColor: c.cross } } });
    cs.applyOptions({ upColor: c.up, downColor: c.dn, borderUpColor: c.up, borderDownColor: c.dn, wickUpColor: c.up, wickDownColor: c.dn }); was = ''; mark(tags); if (R.length) put(true);
  }
  const bar = r => ({ time: r.k * 60, open: r.o, high: r.h, low: r.l, close: r.c }), vol = r => ({ time: r.k * 60, value: r.v, color: css(r.c >= r.o ? '--vu' : '--vd') });
  // 받아 둔 1분봉을 화면의 봉으로 묶는다. k에는 한국 시간을 더해 둔다(차트가 시각을 그대로 적게)
  function fold(n, from) { const o = []; for (const k of [...B.keys()].filter(k => k >= from).sort((a, b) => a - b)) { const [a, h, l, c, v] = B.get(k), g = Math.floor(k / n) * n + KST, z = o[o.length - 1]; if (z && z.k === g) { z.h = Math.max(z.h, h); z.l = Math.min(z.l, l); z.c = c; z.v += v; } else o.push({ k: g, o: a, h, l, c, v, s: ses(k) }); } return o; }
  // 처음 보는 자리: 가격은 봉에 맞추고 시간은 마지막 봉까지. 종목이나 봉을 바꾸면 언제나 여기서 시작한다. 가격 축을 손으로 늘려 둔 채 넘어가면 앞 종목의 가격대에 머물러 봉이 화면 밖에 있다
  function view() { if (!chart || !now || !now.own) return; const n = R.length, w = Math.max(30, Math.min(n, Math.round(ow.clientWidth / 8))); chart.priceScale('right').applyOptions({ autoScale: true }); if (n) chart.timeScale().setVisibleLogicalRange({ from: n - w, to: n + Math.max(4, w * .06) }); }
  function put(all) {
    const n = now.n, old = R.length ? R[0].k : 0, last = R.length ? R[R.length - 1].k : 0;
    if (all) {
      const ts = chart.timeScale(), v = R.length && !fresh ? ts.getVisibleLogicalRange() : null; R = fold(n, 0); cs.setData(R.map(bar)); vs.setData(R.map(vol));
      if (v) { const d = R.findIndex(r => r.k === old); if (d > 0) ts.setVisibleLogicalRange({ from: v.from + d, to: v.to + d }); } else view();
    } else { const a = fold(n, last - KST - n).filter(r => r.k >= last - n); for (const r of a) { const i = R.findIndex(x => x.k === r.k); if (i >= 0) R[i] = r; else R.push(r); cs.update(bar(r), r.k < last); vs.update(vol(r), r.k < last); } }
    say(null);
  }
  function say(r) {
    if (!lg) return; const z = r || R[R.length - 1]; if (!z) { lg.replaceChildren(); return; }
    const i = R.indexOf(z), t = i > 0 ? (z.c >= R[i - 1].c ? 'up' : 'dn') : '', c = (k, v) => { const s = el('span', '', k + ' '); s.append(el('span', t, num(v))); return s; }, at = `${md(z.k * 60)} ${hm(z.k * 60)}`;
    if (r) lg.replaceChildren(el('b', '', at), ...(z.s && z.s !== 'reg' ? [el('span', 'mu', W[z.s])] : []), c('시', z.o), c('고', z.h), c('저', z.l), c('종', z.c));
    else if (Date.now() / 6e4 - Math.max(...B.keys()) > 3) lg.replaceChildren(el('span', 'mu', `마지막 체결 ${md((Math.max(...B.keys()) + KST) * 60)} ${hm((Math.max(...B.keys()) + KST) * 60)}`)); else lg.replaceChildren();      // 거래가 뜸하면 언제 것인지 알린다
  }
  function heard(m) {
    if (m.lost) { msg.textContent = R.length ? 'PC 프로그램과 다시 잇고 있어요' : 'PC 프로그램과 잇고 있어요'; msg.hidden = false; return; }
    if (m.none) { msg.textContent = '토스에서 분봉을 주지 않는 종목이에요'; msg.hidden = false; return; }
    if (m.S) S = m.S; if (!m.b) { if (m.S && R.length) put(true); return; }
    const top = R.length ? R[R.length - 1].k - KST - now.n : Infinity; let deep = !R.length; for (const [k, ...v] of m.b) { B.set(k, v); if (k < top) deep = true; }
    msg.hidden = true; if (m.S) deep = true; put(deep); if (!deep) fresh = 0; if (tell) tell();
  }
  function rest() { if (stop) stop(); stop = null; clearTimeout(sleep); for (const e of [ow, lg, msg]) if (e) e.hidden = true; }
  function run(t, n, o) {
    if (!chart) make(); for (const e of [ow, lg]) e.hidden = false; dec = o.dec; cs.applyOptions({ priceFormat: { type: 'price', precision: dec, minMove: 10 ** -dec } });
    if (stop && now && now.t === t && now.n === n) { mark(o.tags); return; }
    if (stop) stop(); B = new Map(); R = []; cs.setData([]); vs.setData([]); say(null); msg.textContent = '분봉을 불러오고 있어요'; msg.hidden = false; now = { t, n, own: true }; was = ''; tags = o.tags; paint(); fresh = 1; view();      // fresh: 지난 봉을 다 받을 때까지, 또는 화면을 만질 때까지는 새로 받을 때마다 처음 자리로 맞춘다
    stop = T().mins(t, n === 5 ? 1200 : 600, heard);
  }
  // 손절가, 주문가, 평단가. 여기서는 보기만 하고 옮기는 것은 일봉에서 한다
  const KEY = { buy: ['--buy', 0], stop: ['--sl', 0], take: ['--tp', 0], hard: ['--sl', 1], pos: ['--mu', 2] };
  function mark(a) {
    tags = a || []; if (!chart || !now || !now.own) return; const k = JSON.stringify(tags.map(x => [x.k, x.p, x.text, !!x.ghost])); if (k === was) return; was = k; for (const x of L) cs.removePriceLine(x);
    L = tags.map(x => cs.createPriceLine({ price: x.p, color: css(KEY[x.k][0]), lineWidth: 1, lineStyle: x.ghost ? 2 : KEY[x.k][1], axisLabelVisible: true, title: x.text }));
  }
  // 창을 오래 가려 두면 받기를 멈추고, 돌아오면 다시 받는다
  document.addEventListener('visibilitychange', () => { clearTimeout(sleep); if (!now || !now.own) return; const { t, n } = now; if (document.hidden) sleep = setTimeout(() => { if (stop) stop(); stop = null; }, 6e4); else if (!stop) stop = T().mins(t, n === 5 ? 1200 : 600, heard); });
  // 지금 가격: 분봉으로 보고 있는 주식 t의 마지막 체결. s는 어느 장인지. 종목을 막 바꿨으면 아직 앞 종목의 것이라 주지 않는다
  const last = t => { if (!now || !now.own || now.t !== t || !R.length) return null; const z = R[R.length - 1], k = Math.max(...B.keys()); return { p: z.c, at: new Date(k * 6e4).toISOString(), s: ses(k) || 'reg', now: true }; };
  return { can, may, stock, from: t => SRC[t][1], show, hide, mark, view, last, price: y => { const p = now && now.own && cs.coordinateToPrice(y - ow.getBoundingClientRect().top); return p > 0 ? p : null; }, on: f => { tell = f; }, W, get at() { const z = now && now.own && R[R.length - 1]; return z ? { t: now.t, n: now.n, x: chart.timeScale().logicalToCoordinate(R.length - 1), y: cs.priceToCoordinate(z.c), w: chart.timeScale().width(), h: ow.clientHeight - chart.timeScale().height(), bars: R.length } : null; } };      // at: 마지막 봉이 있는 자리(시험에서 본다)
})();
