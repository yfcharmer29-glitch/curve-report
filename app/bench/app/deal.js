// 주문: 저장한 계획과 PC의 '토스 매매' 프로그램에 보낸 주문을 견준다. 서명하고 보내고 받는 일은 바깥 화면의 js/trade.js가 맡고, 여기서는 화면이 물어보는 것에 답한다.
// 이 페이지는 토스 키를 모르고 토스에 직접 주문하지도 않는다. 가격을 보고 있다가 토스에 넣는 것은 PC 프로그램이다.
const DEAL = (() => {
  const H = BOOK.HOST, T = H && H.trade;
  const NIL = { sync: false, seen: false, alive: false, paired: false, waiting: false, mode: 'sim', live: false, ready: true, pause: false, err: '', ses: null, open: false, late: false, rule: 0, stock: null, room: null, notes: [], devs: [], at: '' };
  const st = () => (T ? T.st() : NIL), on = () => st().paired, LIVE = { wait: 1, hold: 1, sent: 1 }, r4 = x => +(+x).toFixed(4);
  const order = id => (T ? T.order(id) : null), holds = () => (T ? T.holds() : []), held = t => holds().find(h => h.t === t && !!h.sim === (st().mode === 'sim')) || null;

  // ── 저장한 계획 → PC가 알아듣는 모양. 선은 날짜와 가격 그대로 보내고, 그날의 값은 PC가 같은 규칙(engine.js)으로 센다
  const ln = o => ({ a: [o.p1.time, r4(o.p1.price)], b: o.p2 && !o.market ? [o.p2.time, r4(o.p2.price)] : null });
  function parts(t) {
    const P = H.plans().filter(o => o.ticker === t), s = P.find(o => o.kind === 'stop'), k = P.find(o => o.kind === 'take');
    return { buys: P.filter(o => o.kind === 'buy' && o.on).map(o => ({ id: o.id, way: o.split ? 'oc' : o.market ? 'now' : o.way || 'limit', ...ln(o), risk: o.risk || null, ...(o.risk ? {} : { pct: r4(o.pct || 0) }), cap: o.cap == null ? 100 : o.cap, at: o.ordered_at || o.updated_at })), stop: s ? { touch: !!s.touch, ...ln(s) } : null, take: k ? ln(k) : null };
  }
  // ── 지금 PC에 걸려 있는 것. 체결됐거나 끝난 주문은 뺀다. 없으면 null
  function sent(t) {
    const d = T && T.doc(t);
    if (!d || d.mode !== st().mode) return null;
    const ok = T.acked(t), alive = id => { const o = order(id); return o ? !!LIVE[o.s] : !ok; }, buys = (d.buys || []).filter(L => alive(L.id)), sell = d.sell && alive(d.sell.id) ? d.sell : null, h = held(t);
    if (ok && !buys.length && !sell && !h) return null;
    // 손절이 켜져 있는지는 PC가 알려 준 것이 앞선다(사면 PC가 켠다). 이미 가진 종목을 더 사려고 걸어 둔 것만으로는 켜지지 않는다
    return { guard: h && ok ? !!h.guard : !!d.guard || (!h && buys.length > 0), buys, stop: d.stop || null, take: d.take || null, sell };
  }
  const bare = p => JSON.stringify([p.buys.map(({ at, ...L }) => L), p.stop, p.take]);
  // 고친 뒤 아직 보내지 않은 것이 있는지
  function dirty(t) { if (!on()) return false; const p = parts(t), d = sent(t); if (!d) return p.buys.length > 0; return (d.guard || d.buys.length || p.buys.length) && bare(p) !== bare(d); }
  const armed = t => { const d = on() && sent(t); return !!d && d.guard; };

  const WORD = { wait: ['대기', 'bu'], hold: ['보류', 'dn'], sent: ['체결 중', 'bu'], gone: ['취소됨', 'mu'], fail: ['거절됨', 'dn'], done: ['체결', 'mu'] };
  function word(t, id) {                                           // 주문 하나의 상태: [말, 색, 까닭]
    const d = T && T.doc(t), o = order(id), has = !!d && d.mode === st().mode && [...(d.buys || []), d.sell].some(L => L && L.id === id);
    if (o && !LIVE[o.s]) return [...WORD[o.s], o.m || ''];
    if (!has) return ['주문 전', 'mu', ''];
    if (!T.acked(t)) return st().alive ? ['전송 중', 'mu', ''] : ['PC 꺼짐', 'dn', 'PC의 토스 매매 프로그램이 켜지면 주문이 들어가요'];
    return o ? [...WORD[o.s], o.m || ''] : ['대기', 'bu', ''];
  }
  const two = n => String(n).padStart(2, '0'), hm = t => { const d = new Date(t); return two(d.getHours()) + ':' + two(d.getMinutes()); }, md = t => { const d = new Date(t); return `${d.getMonth() + 1}/${d.getDate()}`; };
  function market() { const s = st().ses; if (!s) return ''; const o = st().open; return o ? `정규장 열림 (${hm(s.close)}까지)` : `다음 정규장 ${new Date(s.open).toDateString() === new Date().toDateString() ? '오늘' : md(s.open)} ${hm(s.open)}`; }
  // 바로 사거나 팔 때 언제 나가는지
  function soon(buy) { const s = st(); if (!s.ses) return ''; if (s.open && !(buy && s.late)) return '지금 바로 들어가요.'; return s.open ? '정규장 마지막 한 시간에는 소수점으로 살 수 없어서 다음 정규장이 열리면 들어가요.' : `${market()}이 열리면 들어가요.`; }
  // 시가·종가 분할이 언제 나가는지. 주문한 때(t, 없으면 지금) 뒤로 처음 오는 시가와 종가다. PC 프로그램(core.js의 legs)과 같은 규칙
  function halves(t) {
    const s = st().ses, n = t ? Date.parse(t) : Date.now();
    if (!s) return '다음에 오는 시가와 종가에 절반씩 사요.';
    const o = Date.parse(s.open);
    return n < o + 3e5 ? `${Date.now() < o ? (new Date(o).toDateString() === new Date().toDateString() ? '오늘 ' : md(o) + ' ') : ''}${hm(o)} 시가에 절반, ${hm(s.close)} 종가에 절반 사요.` : n < Date.parse(s.last) - 1e4 ? `${hm(s.close)} 종가에 절반, 다음 거래일 시가에 절반 사요.` : '다음 거래일 시가와 종가에 절반씩 사요.';
  }
  return { T, st, on, order, orders: () => (T ? T.orders() : []), holds, held, parts, sent, dirty, armed, word, hm, md, market, soon, halves, send: (t, p) => T.send(t, p), fills: () => (T ? T.fills() : []) };
})();
