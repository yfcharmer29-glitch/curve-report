// 선과 주문 계획의 규칙. 화면과 떨어져 있어서 이 파일만 따로 시험할 수 있다. PC에서 도는 주문 프로그램도 이 파일을 그대로 쓴다.
(function (root) {
  // LIMIT 하드 스탑은 하루 폭의 네 배(5~15% 안), LOSS 하드 스탑에서 잘려도 계좌의 2%까지, SMALL 리스크 1%는 그 절반
  const R = { LIMIT: 4, LMIN: .05, LMAX: .15, LOSS: .02, SMALL: .5, TUCK: .1, NEAR: 2, AIM: 3 };

  // b: {s: 첫날 번호, o, h, l, c, v: 배열}. i는 전체 날짜 번호
  function bar(b, i) {
    const k = i - b.s;
    return b && k >= 0 && k < b.c.length ? { o: b.o[k], h: b.h[k], l: b.l[k], c: b.c[k], v: b.v[k] } : null;
  }
  function lastClose(b, i) {
    const k = Math.min(i - b.s, b.c.length - 1);
    return k >= 0 ? b.c[k] : null;
  }
  // 하루 폭: 최근 20일 동안 하루에 움직인 폭의 평균
  function atr(b, i) {
    const k = i - b.s;
    if (k < 1) return null;
    const w = Math.min(20, k);
    let s = 0;
    for (let j = k - w + 1; j <= k; j++) {
      const p = b.c[j - 1];
      s += Math.max(b.h[j] - b.l[j], Math.abs(b.h[j] - p), Math.abs(b.l[j] - p));
    }
    return s / w;
  }
  const cap = (p, a) => Math.min(R.LMAX, Math.max(R.LMIN, R.LIMIT * a / p));
  const limit = (p, a) => p * (1 - cap(p, a));

  // 선의 그날 값. 사선은 로그 눈금에서 곧은 선이다
  function val(L, i) {
    const [i1, p1] = L.a;
    if (!L.b || L.b[0] === i1) return p1;
    const [i2, p2] = L.b;
    return Math.round(1e4 * Math.exp(Math.log(p1) + (i - i1) * (Math.log(p2) - Math.log(p1)) / (i2 - i1))) / 1e4;
  }

  // 계획을 저장한 날(i0) 뒤로 선에 처음 닿은 날. 없으면 null. 닿은 뒤 체결까지 하는 것은 주문 프로그램의 몫이고, 여기서는 알리기만 한다
  function first(b, i0, end, hit) {
    for (let i = Math.max(b.s + 1, Math.floor(i0) + 1); i <= end; i++) { const d = bar(b, i), y = bar(b, i - 1); if (d && y && hit(d, y, i)) return i; }
    return null;
  }
  const bought = (b, L, i0, end) => first(b, i0, end, (d, y, i) => L.mkt || (val(L, i - 1) > y.c ? (L.way === 'stop' ? d.h >= val(L, i) : d.c > val(L, i)) : d.l <= val(L, i)));    // 위에 건 것은 종가로 넘어설 때(예전 매수 스탑은 장중에), 아래에 건 것은 내려올 때
  const cut = (b, L, i0, end) => first(b, i0, end, (d, y, i) => (L.touch ? d.l : d.c) <= val(L, i));                                      // 손절: 장중에 닿거나, 종가가 아래거나
  const goal = (b, L, i0, end) => first(b, i0, end, (d, y, i) => d.h >= val(L, i));
  const hard = (b, lim, i0, end) => first(b, i0, end, d => d.l <= lim);
  // 이 가격에 산다면: 하드 스탑까지의 폭, 그 가격, 계좌에서 차지할 몫(리스크 2%, 1%)
  function size(b, i, price) { const c = cap(price, atr(b, i)); return { cap: c, lim: price * (1 - c), big: Math.min(1, R.LOSS / c), small: Math.min(1, R.LOSS / c) * R.SMALL }; }

  // 좌우 세 봉보다 높은 고점과 낮은 저점. upto까지의 봉만 쓴다
  function pivots(b, upto, back) {
    const e = Math.min(upto - b.s, b.c.length - 1), f = Math.max(3, e - (back || 260)), o = [];
    for (let k = f; k <= e - 3; k++) {
      let hi = true, lo = true;
      for (let j = k - 3; j <= k + 3; j++) if (j !== k) { if (b.h[j] > b.h[k]) hi = false; if (b.l[j] < b.l[k]) lo = false; }
      if (hi) o.push({ i: k + b.s, p: b.h[k], w: 'h' });
      if (lo) o.push({ i: k + b.s, p: b.l[k], w: 'l' });
    }
    return o;
  }

  // 손절선 자리. 매일 리포트와 같은 기준: 산 가격 아래 가장 최근 스윙 저점 바로 밑이 먼저다.
  // 너무 가깝거나(하루 폭 두 배 안) 한계선보다 멀면, 전에 막히거나 버틴 다른 가격 가운데 알맞은 것을 쓴다. 그것도 없으면 한계선 자리
  function stopFor(b, i, buy) {
    const a = atr(b, i), lim = limit(buy, a), P = pivots(b, i, 120).filter(p => p.p < buy).reverse();
    const ok = p => p - R.TUCK * a >= lim && (buy - p) / a + R.TUCK >= R.NEAR, put = q => ({ i: q.i, w: q.w, p: q.p - R.TUCK * a });
    const low = P.find(p => p.w === 'l');
    if (low && ok(low.p)) return put(low);
    const s = P.filter(p => ok(p.p)).sort((x, y) => Math.abs((buy - x.p) / a + R.TUCK - R.AIM) - Math.abs((buy - y.p) / a + R.TUCK - R.AIM));
    return s.length ? put(s[0]) : { i, w: '', p: lim };
  }

  // ── 날짜와 거래일 번호. 앞날과 첫 봉 앞은 평일로 센다. 거래일이 아닌 날은 앞뒤 봉 사이 비율로 놓는다. cal: [{d: '2026-12-29'}, …]
  const DAY = 864e5, ms = d => Date.parse(d + 'T00:00:00Z'), iso = t => new Date(t).toISOString().slice(0, 10), wd = t => new Date(t).getUTCDay(), off = t => wd(t) === 0 || wd(t) === 6;
  function weekdays(a, z) {
    const n = Math.round((ms(z) - ms(a)) / DAY);
    let k = Math.floor(n / 7) * 5;
    for (let i = 1, s = wd(ms(a)); i <= n % 7; i++) { const w = (s + i) % 7; if (w && w !== 6) k++; }
    return k;
  }
  const gap = (a, z, all) => all ? Math.round((ms(z) - ms(a)) / DAY) : weekdays(a, z);        // all: 주말에도 봉이 있는 종목
  function idx(d, cal) {
    const n = cal.length, all = cal.all;
    if (!d || !n) return n - 1;
    if (d > cal[n - 1].d) return n - 1 + gap(cal[n - 1].d, d, all);
    if (d < cal[0].d) { const k = gap(d, cal[0].d, all); return -(k <= 15 || all ? k : k * 252 / 261); }
    let lo = 0, hi = n - 1;
    while (lo < hi) { const m = lo + hi >> 1; if (cal[m].d < d) lo = m + 1; else hi = m; }
    return cal[lo].d === d ? lo : lo - 1 + (ms(d) - ms(cal[lo - 1].d)) / (ms(cal[lo].d) - ms(cal[lo - 1].d));
  }
  function day(i, cal) {
    i = Math.round(i);
    const n = cal.length, all = cal.all;
    if (i >= 0 && i < n) return cal[i].d;
    let t = ms(cal[i < 0 ? 0 : n - 1].d), k = i < 0 ? -i : i - n + 1;
    if (i < 0 && k > 15 && !all) k = Math.round(k * 261 / 252);
    while (k > 0) { t += i < 0 ? -DAY : DAY; if (all || !off(t)) k--; }
    return iso(t);
  }

  // V: 규칙의 판 번호. 이 파일을 고치면 올린다. 화면과 PC 프로그램의 번호가 다르면 화면이 다시 설치하라고 알린다
  const api = { V: 3, R, bar, lastClose, atr, cap, limit, val, bought, cut, goal, hard, size, pivots, stopFor, idx, day };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.ENG = api;
})(typeof self !== 'undefined' ? self : this);
