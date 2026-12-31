// 분봉: 지금 움직이는 것만 본다. 선 긋기와 주문은 일봉에서 하고, desk.js가 볼 때만 이 창으로 일봉을 덮는다.
// 지수 선물, 원자재, 환율, 비트코인은 트레이딩뷰가 무료로 내주는 차트를 그쪽 주소의 창(iframe)으로 띄운다. 그쪽 코드는 이 페이지의 저장소와 열쇠에 닿지 못한다.
// SRC에는 그 차트에서 늦지 않게 나오는 것만 적는다(2027-01-01 장중에 하나씩 띄워 보고 골랐다). 미국 주식은 15분 늦게 나오고, 선물 자체(ES1!, NQ1!)와 국채 금리는 막혀 있어서 넣지 않았다.
const MIN = (() => {
  const cfd = (s, n, o = '선물과') => ['OANDA:' + s, '오안다', `오안다의 ${n} CFD 시세예요. ${o} 같이 움직이고 값은 조금 달라요.`], oan = s => ['OANDA:' + s, '오안다', '오안다 실시간 시세예요.'];
  const SRC = {
    'NQ=F': cfd('NAS100USD', '나스닥 100'), 'ES=F': cfd('SPX500USD', 'S&P 500'), 'RTY=F': cfd('US2000USD', '러셀 2000'), 'YM=F': cfd('US30USD', '다우 30'), NDX: cfd('NAS100USD', '나스닥 100', '지수와'), SPX: cfd('SPX500USD', 'S&P 500', '지수와'),
    WTICOUSD: oan('WTICOUSD'), BCOUSD: oan('BCOUSD'), NG: oan('NATGASUSD'), XAUUSD: oan('XAUUSD'), XCUUSD: oan('XCUUSD'), USDJPY: oan('USDJPY'),
    DXY: ['CAPITALCOM:DXY', '캐피탈닷컴', '캐피탈닷컴의 달러 지수 CFD 시세예요. 달러 지수와 값은 조금 달라요.'], VIX: ['CAPITALCOM:VIX', '캐피탈닷컴', '캐피탈닷컴의 변동성 지수 CFD 시세예요. VIX 지수와 값이 달라요.'], BTCUSDT: ['BINANCE:BTCUSDT', '바이낸스', '바이낸스 실시간 시세예요.'],
  };
  const css = v => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
  const url = (s, n, dark) => 'https://www.tradingview-widget.com/embed-widget/advanced-chart/?locale=kr#' + encodeURIComponent(JSON.stringify({ autosize: true, symbol: s, interval: String(n), timezone: 'Asia/Seoul', theme: dark ? 'dark' : 'light', style: '1', locale: 'kr', backgroundColor: css('--bg'), gridColor: css('--grid'), hide_side_toolbar: true, hide_top_toolbar: true, hide_volume: true, allow_symbol_change: false, save_image: false, calendar: false, support_host: 'https://www.tradingview.com', width: '100%', height: '100%', utm_source: location.hostname, utm_medium: 'widget', utm_campaign: 'advanced-chart', 'page-uri': location.host + location.pathname }));
  let box = null, pool = new Map(), off = null;                      // pool: 띄워 둔 창. 번갈아 볼 때 기다리지 않게 마지막 셋까지 남긴다
  function frame(k, src, title) {
    let f = pool.get(k);
    if (f) pool.delete(k); else {
      f = document.createElement('iframe'); f.title = title; f.setAttribute('sandbox', 'allow-scripts allow-same-origin allow-popups allow-popups-to-escape-sandbox'); f.referrerPolicy = 'origin'; f.src = src;
      box.firstChild.append(f);
    }
    pool.set(k, f); for (const [q, x] of pool) if (pool.size > 3 && q !== k) { x.remove(); pool.delete(q); }
    for (const [q, x] of pool) x.classList.toggle('on', q === k);
  }
  function show(e, t, n, dark) {
    const [s, , say] = SRC[t]; clearTimeout(off); box = e;
    if (!e.firstChild) { const d = document.createElement('div'), p = document.createElement('p'), f = document.createElement('footer'), a = document.createElement('a'); d.className = 'fr'; p.textContent = '차트를 불러오고 있어요'; d.append(p); a.target = '_blank'; a.rel = 'noopener'; a.textContent = 'TradingView'; a.title = '트레이딩뷰에서 크게 보기'; f.append(document.createElement('span'), a); e.append(d, f); }
    const [w, a] = e.lastChild.children; w.textContent = w.title = say; a.href = 'https://kr.tradingview.com/chart/?symbol=' + encodeURIComponent(s);
    frame([s, n, dark].join(), url(s, n, dark), `${s} ${n}분봉`); e.hidden = false;
  }
  function hide() { if (!box || box.hidden) return; box.hidden = true; clearTimeout(off); off = setTimeout(() => { for (const x of pool.values()) x.remove(); pool.clear(); }, 6e4); }      // 일봉으로 돌아가고 1분 뒤에는 받기도 멈춘다
  return { can: t => !!SRC[t], from: t => SRC[t][1], show, hide };
})();
