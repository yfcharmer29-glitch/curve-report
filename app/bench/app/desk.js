// 화면과 주문 계획. 차트는 chart.js, 저장은 book.js, 규칙은 engine.js가 맡고 여기서는 보여 주고 고치기만 한다.
// S.lines[종목]에는 작도(ref, chan, fib, fibx, rect, tri, rr)와 계획(buy, stop, take)이 함께 들어 있다. buy에서 on이 꺼져 있으면 아직 저장하지 않은 계획이다.
// 이 화면은 토스에 직접 주문하지 않는다. 서명한 주문을 비공개 저장소에 넣으면(deal.js, js/trade.js) 토스 키를 가진 PC 프로그램이 읽어서 넣는다. 연결하지 않았으면 계획만 남는다.
if (BOOK.HOST) {
  const $ = id => document.getElementById(id), mq = q => matchMedia(q), PH = mq('(max-width:639px)'), MID = mq('(max-width:859px)'), HOST = BOOK.HOST;
  const h = (t, o, ...k) => {
    const e = document.createElement(t);
    for (const [a, v] of Object.entries(o || {})) { if (v == null || v === false) continue; if (a.startsWith('on')) e.addEventListener(a.slice(2), v); else if (a === 'class') e.className = v; else if (a === 'html') e.innerHTML = v; else e.setAttribute(a, v === true ? '' : v); }
    e.append(...k.flat(9).filter(x => x != null && x !== false && x !== ''));
    return e;
  };
  const btn = (t, f, c, o) => h('button', { type: 'button', class: c, onclick: f, ...o }, t);
  const G = {
    trend: '<path d="M6.6 17.4L17.4 6.6"/><circle cx="5" cy="19" r="2"/><circle cx="19" cy="5" r="2"/>', line: '<path d="M3 12h6.4M14.6 12H21"/><circle cx="12" cy="12" r="2.4"/>',
    chan: '<path d="M4 13.5L16 4.5M8 20l12-9"/><path d="M6 16.8l12-9" stroke-dasharray="2 2.6"/>', fib: '<path d="M4 5h16M4 10h16M4 14h16M4 19h16"/><path d="M6 19L18 5" stroke-dasharray="1.5 2.6"/>',
    chan2: '<path d="M3.5 11.6L13 4.5M5.6 17.3L18.4 7.7M11 20.4L20.5 13.3"/>', find: '<circle cx="10.5" cy="10.5" r="6"/><path d="M15 15l5.5 5.5"/>',
    ext: '<path d="M3 21L21 3"/><circle cx="8.6" cy="15.4" r="2" fill="var(--pn)"/><circle cx="15.4" cy="8.6" r="2" fill="var(--pn)"/>', fibx: '<path d="M11 4h9.5M11 8.5h9.5M11 13h9.5"/><path d="M3.5 20.5l5-11 4 7.5"/>', rr: '<path d="M5 4.5h14v9H5z" fill="currentColor" fill-opacity=".22"/><path d="M5 13.5h14v6H5z"/>',
    rect: '<rect x="4.5" y="6.5" width="15" height="11" rx="1"/>', rule: '<path d="M4 15.5L15.5 4 20 8.5 8.5 20z"/><path d="M7.6 11.9l2 2M11 8.5l2 2"/>', bin: '<path d="M5 7h14M10 7V4.5h4V7M7 7l1 13h8l1-13"/>',
    undo: '<path d="M8 5L4 9l4 4"/><path d="M4 9h10a5.5 5.5 0 0 1 0 11h-3"/>', redo: '<path d="M16 5l4 4-4 4"/><path d="M20 9H10a5.5 5.5 0 0 0 0 11h3"/>', list: '<path d="M8.5 6H20M8.5 12H20M8.5 18H20M4 6h.01M4 12h.01M4 18h.01"/>',
    ord: '<path d="M7.5 20V4M4 7.5L7.5 4 11 7.5M16.5 4v16M13 16.5l3.5 3.5 3.5-3.5"/>', pos: '<rect x="3.5" y="7.5" width="17" height="12" rx="1.6"/><path d="M8.5 7.5V5.6c0-.6.5-1.1 1.1-1.1h4.8c.6 0 1.1.5 1.1 1.1v1.9M3.5 12.5h17"/>', more: '<path d="M5 12h.01M12 12h.01M19 12h.01" stroke-width="3"/>', pen: '<path d="M4 20l1-4L16.5 4.5l3 3L8 19z"/><path d="M14 7l3 3"/>',
  };
  const ic = k => h('span', { html: `<svg class="i" viewBox="0 0 24 24" aria-hidden="true">${G[k]}</svg>` });
  const { val, bar, lastClose } = ENG, { ORDER, MAS, r2 } = CHART, KEEP = { buy: 1, stop: 1, take: 1, rr: 1 };               // KEEP: 계획으로 따로 저장하는 것
  const size = x => { const a = Math.abs(x * 100); return (a < 9.95 ? a.toFixed(1) : Math.round(a).toLocaleString('en-US')) + '%'; }, flat = x => Math.abs(x) < 5e-4, pct = x => (flat(x) ? '' : x < 0 ? '−' : '+') + size(x), tone = x => flat(x) ? '' : x < 0 ? 'dn' : 'up';
  const usd = x => '$' + Math.round(x).toLocaleString('en-US'), shr = q => (q >= 100 ? q.toFixed(1) : q.toFixed(2)) + '주', md = d => `${+d.slice(5, 7)}/${+d.slice(8, 10)}`;
  // 왼쪽 도구는 묶음마다 하나만 보인다. 마지막에 쓴 것이 나오고, 옆의 작은 화살표로 다른 것을 고른다
  const GROUP = [['line', '선', [['trend', '추세선', 'Alt+T'], ['ext', '연장선'], ['line', '수평선', 'Alt+H'], ['chan', '평행 채널', 'Alt+C'], ['chan2', '2단 평행 채널']]], ['fib', '피보나치', [['fib', '피보나치 되돌림', 'Alt+F'], ['fibx', '추세 기반 피보나치']]], ['rr', '손익비', [['rr', '손익비']]], ['box', '박스와 측정', [['rect', '박스', 'Alt+B'], ['rule', '측정', 'Alt+M']]]];
  const TOOL = GROUP.flatMap(g => g[2]), SPAN = [[63, '3개월'], [126, '6개월'], [252, '1년'], [504, '2년'], [1008, '4년']], KIND = '지수·금리·원자재';

  let days = [], stocks = [], by = {}, Q = {}, lead = { L: [] }, track = null, ver = '', credit = '', B = {}, raw = {}, files = {}, tk = null, sel = null, tp = null, base = '', hist = [], fore = [], sheet = '', auto = false, late = false, asked = 0, slow = false;      // sheet: 열린 창. 넓은 화면은 order, watch, 폰은 dock까지. auto면 할 일이 끝나면 저절로 닫힌다
  const S = { lines: {}, pos: {} };
  const UI = { range: 252, week: false, log: true, ma: { 20: true, 50: true, 200: true }, vol: true, rs: false, rise: true, kr: false, magnet: true, dock: false, tab: 'pos', tk: null, last: {}, adv: false, gord: [], ord: [], shut: {}, all: {}, sw: { watch: 300, order: 296 }, wl: false, acct: 0, told: false, fill: '', min: 0 };
  const keepUI = () => BOOK.put('cr_bench_ui_v1', UI);
  const mini = () => UI.min && tk && MIN.can(tk) ? UI.min : 0;                                          // 지금 분봉으로 보고 있으면 1이나 5. 분봉이 없는 종목으로 넘어가면 일봉이 나오고, 돌아오면 다시 분봉이다

  // ── 시세
  const json = async (u, o) => { const r = await fetch(u, o); if (!r.ok) throw new Error(u + ' ' + r.status); return r.json(); }, data = n => json(`data/${n}.json?v=${ver}`);
  const dec = (t = tk) => (by[t] && by[t].m != null) ? by[t].m : 2, num = (x, t = tk) => CHART.num(x, dec(t));
  function unpack(t) {
    const { s, d, u, q } = raw[t], n = q.length / 5, k = 10 ** dec(t), o = [], hi = [], l = [], c = [], v = [];
    let p = 0, j = 0, cal = days;
    for (let i = 0; i < n; i++) { o.push((p += q[j++]) / k); hi.push((p += q[j++]) / k); l.push((p += q[j++]) / k); c.push((p += q[j++]) / k); v.push(q[j++] * u); }
    if (d) { let a = 0, m = 0; cal = d.map(x => { a += x; const s = new Date(a * 864e5).toISOString().slice(0, 10); while (m + 1 < days.length && days[m + 1].d <= s) m++; return { d: s, p: days[m].p }; }); cal.all = cal.some(x => new Date(x.d).getUTCDay() === 6); }     // 거래일이 다른 종목은 제 달력을 쓴다
    return { s: d ? 0 : s, cal, vol: v.some(x => x > 0), o, h: hi, l, c, v };
  }
  async function need(ts) {
    ts = [...new Set(ts)].filter(t => by[t]);
    await Promise.all([...new Set(ts.filter(t => !raw[t]).map(t => by[t].f))].map(async k => { files[k] = files[k] || data('p' + String(k).padStart(2, '0')); try { for (const r of await files[k]) raw[r.t] = r; } catch (e) { delete files[k]; throw e; } }));
    for (const t of ts) if (!B[t] && raw[t]) B[t] = unpack(t);
  }
  const cal = (t = tk) => B[t] ? B[t].cal : days, end = (t = tk) => Math.min(cal(t).length - 1, B[t] ? B[t].s + B[t].c.length - 1 : 1e9), name = t => by[t] ? by[t].n : t, lab = t => LIST.NAME[t] || t, trade = (t = tk) => !by[t].x;       // trade: 살 수 있는 종목
  const today = (t = tk) => cal(t)[end(t)].d, date = (i, t = tk) => { const d = BOOK.day(i, cal(t)); return (d.slice(0, 4) === days[days.length - 1].d.slice(0, 4) ? '' : d.slice(2, 4) + '/') + md(d); };
  const close = (t = tk) => B[t] ? lastClose(B[t], end(t)) : (Q[t] || [])[0], L0 = () => S.lines[tk] || (S.lines[tk] = []), cur = () => L0().find(l => l.id === sel), live = (t = tk) => (HOST.trade ? HOST.trade.px(t, days[days.length - 1].d) : null), nowp = (t = tk) => { const q = live(t); return q ? q.p : close(t); }, tmr = (L, t = tk) => L.mkt ? nowp(t) : val(L, end(t) + 1);      // nowp: PC가 알려 준 지금 가격. 없으면 마지막 종가
  const stopOf = (t = tk) => (S.lines[t] || []).find(l => l.k === 'stop'), takeOf = (t = tk) => (S.lines[t] || []).find(l => l.k === 'take'), buys = (t = tk) => (S.lines[t] || []).filter(l => l.k === 'buy'), draft = () => buys().find(l => !l.on), aim = () => { const c = cur(); return c && c.k === 'buy' ? c : draft() || buys()[0]; };
  // 지금 가격보다 위에 걸면 종가가 넘어선 다음 장에 사는 종가 돌파, 아래에 걸면 내려올 때 사는 지정가. 주문을 넣은 뒤에는 그때 정해진 대로 둔다(stop은 예전에 걸어 둔 장중 스탑)
  // 한 번에(L.once): 위에 걸면 장중에 넘는 순간, 아래에 걸면 내려오는 순간, 가격을 정하지 않으면 지금 모두 산다
  const way = (L, t = tk) => L.oc ? 'oc' : L.mkt ? 'now' : L.on && L.way ? L.way : tmr(L, t) > nowp(t) ? (L.once ? 'stop' : 'cl') : 'limit', typ = (L, t = tk) => (L.once ? { now: '한 번에 시장가 매수', stop: '한 번에 돌파 매수', limit: '한 번에 지정가 매수' } : { oc: '시가·종가 매수', now: '시가·종가 매수', cl: '종가 돌파 매수', stop: '매수 스탑', limit: '지정가 매수' })[way(L, t)], id = () => BOOK.uid();
  const other = L => `남은 절반 매수 (${DEAL.halfway(L.id).o ? '종가' : '다음 시가'})`;      // 절반이 먼저 나간 주문
  const HOWTO = { cl: '정규장 종가가 이 가격 위로 끝나면, 다음 장 시가와 종가에 반씩 사요.', limit: '이 가격까지 내려오면 절반, 그날 종가에 나머지 절반을 사요.', stop: '장중에 이 가격을 넘으면 절반, 그날 종가에 나머지 절반을 사요.' }, howto = L => (L.once ? DEAL.once(way(L)) : L.mkt ? DEAL.halves() : HOWTO[way(L)]);
  // 이 종목을 한 번에 사고파는지. 손절선과 익절선은 종목에 하나씩이라 방법도 종목마다 하나다
  const solo = (t = tk) => [...buys(t), stopOf(t), takeOf(t)].some(L => L && L.once), TIGHT = .02;      // TIGHT: 한 번에 살 때 처음 놓아 두는 손절가. 사용자가 분봉을 보고 옮긴다
  // 지난 사흘 안에 종가로 이미 넘은 선인지. 그러면 종가 돌파가 아니라 시가·종가로 사야 한다
  const passed = (L, t = tk) => { const b = B[t], e = end(t); if (!b || L.mkt || L.once || L.k !== 'buy' || !(close(t) > val(L, e))) return false; for (let i = e - 1; i >= Math.max(b.s, e - 3); i--) if (lastClose(b, i) <= val(L, i)) return true; return false; };

  // 뉴욕 장이 끝나고 여덟 시간이 지나도록 평일 이틀 치 종가가 비어 있으면 아침 갱신이 멈춘 것으로 본다(휴장일 하루는 봐준다)
  function stuck() {
    const p = Object.fromEntries(new Intl.DateTimeFormat('en-US', { timeZone: 'America/New_York', hourCycle: 'h23', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit' }).formatToParts(new Date(Date.now() - 8 * 36e5)).map(x => [x.type, x.value]));
    let t = Date.parse(`${p.year}-${p.month}-${p.day}T00:00:00Z`) - (+p.hour < 16 ? 864e5 : 0), n = 0;
    for (const last = Date.parse(days[days.length - 1].d + 'T00:00:00Z'); t > last; t -= 864e5) if (new Date(t).getUTCDay() % 6) n++;
    return n > 1;
  }
  const upto = c => h('span', { class: slow ? c.replace('mu', 'dn') : c, title: slow ? '아침 시세 갱신이 늦어지고 있어요' : '이 날 종가까지 들어 있어요' }, `${md(today())} 종가${slow ? ' · 갱신 지연' : ''}`);

  // ── 저장한 것 읽어 오기
  function pos() {                                                 // 내 포트폴리오 탭에 적은 것 위에 토스에서 읽은 것을 얹는다. 모의로 산 것이 있으면 그것이 앞선다
    S.pos = BOOK.holdings();
    for (const h of [...DEAL.holds()].sort((a, b) => (a.sim || 0) - (b.sim || 0))) if (!h.kr && by[h.t]) { const o = S.pos[h.t]; S.pos[h.t] = { avg: h.avg, q: 0, d: h.d || (o && !h.sim ? o.d : ''), sl: o && !h.sim ? o.sl : 0, tp: o && !h.sim ? o.tp : 0, pc: h }; }
    for (const t in S.pos) limits(t);
  }
  function limits(t) { const P = S.pos[t], b = B[t]; if (!P || !b) return; const e = end(t); P.i = P.d ? Math.max(b.s, Math.min(e, Math.round(BOOK.idx(P.d, cal(t))))) : null; P.lim = ENG.limit(P.avg, ENG.atr(b, Math.max(b.s + 1, P.i == null ? e : P.i)) || P.avg * .025); if (P.pc && P.pc.hard) P.lim = P.pc.hard; }
  function plansOf(t) {
    const a = BOOK.plans(t, cal(t)), P = S.pos[t], y = cal(t)[Math.max(0, end(t) - 1)].d;
    if (P) for (const [k, p] of [['stop', P.sl], ['take', P.tp]]) if (p && !a.some(l => l.k === k)) a.push({ id: 'pf-' + k, k, ...(k === 'stop' ? { touch: false } : {}), a: [end(t), p], b: null, since: y, from: true });     // 포트폴리오에 적어 둔 손절가. 옮기기 전에는 따로 저장하지 않는다
    return a;
  }
  function pull(t) {
    limits(t);
    S.lines[t] = [...BOOK.drawings(t, cal(t)), ...(trade(t) ? plansOf(t) : BOOK.plans(t, cal(t)))];
  }
  const others = () => { for (const t of new Set([...BOOK.planned(), ...Object.keys(S.pos)])) if (by[t] && t !== tk) S.lines[t] = plansOf(t); for (const t in S.lines) if (t !== tk && !BOOK.planned().includes(t) && !S.pos[t]) delete S.lines[t]; };

  // ── 저장과 되돌리기
  const pack = () => JSON.stringify(L0());
  function commit() { const a = L0(); BOOK.keep(tk, a.filter(l => !KEEP[l.k]), cal(), dec()); BOOK.keepPlans(tk, a.filter(l => KEEP[l.k] && !l.from), cal(), dec()); base = pack(); }
  function remember(fresh) { const now = pack(); if (fresh) hist = fore = []; else if (base && now !== base) { hist = [...hist, base].slice(-60); fore = []; } base = now; steps(); }
  const steps = () => { $('undo').disabled = !hist.length; $('redo').disabled = !fore.length; };
  function turn(a, z) { if (!a.length) return; z.push(base); S.lines[tk] = JSON.parse(a.pop()); if (!cur()) sel = null; steps(); commit(); lay(true); ticket(); dock(); ctx(); relist(); }
  const undo = () => turn(hist, fore = [...fore]), redo = () => turn(fore, hist = [...hist]);

  // ── 자리 찾기: 전고점, 전저점
  function swing(w) {                                              // 그 뒤로 깨지지 않은 고점이나 저점. 고점은 8% 안에서 가장 높은 것
    const b = B[tk], z = end(), c = close(), hi = w === 'h', g = d => hi ? d.h : -d.l, a = 1.5 * (ENG.atr(b, z) || 0);
    let top = -Infinity, back = Infinity, m = null, got = null;
    for (let i = z; i >= Math.max(b.s + 5, z - 126); i--) {
      const d = bar(b, i);
      if (!d) continue;
      const v = g(d), broken = v <= top, pulled = v - back >= a;
      top = Math.max(top, v); back = Math.min(back, hi ? d.l : -d.h);
      if (z - i <= (hi ? 126 : 20) && (!m || v > g(m.d))) m = { i, p: hi ? d.h : d.l, w, d };
      if (i === z || broken || !pulled || (hi ? d.h <= c * 1.003 : d.l >= c * .985)) continue;
      let ok = true;
      for (let j = i - 5; j < i && ok; j++) { const e = bar(b, j); if (e && g(e) > v) ok = false; }
      if (!ok) continue;
      if (!hi) return { i, p: d.l, w };
      if (!got || d.h < c * 1.08) got = { i, p: d.h, w };
    }
    return got || m || { i: z, p: c, w };
  }
  const entry = () => { const L = S.pos[tk] ? null : aim(); return S.pos[tk] ? S.pos[tk].avg : L ? tmr(L) : nowp(); };
  const mark = L => { L.since = today(); delete L.way; if (L.from) { delete L.from; L.id = id(); } return L; };                         // 새로 놓거나 옮긴 날. 신호는 그 뒤의 봉만 본다
  function put(L, p, at) { L.a = [at ? at[0] : end(), r2(p)]; L.b = null; L.at = at || null; delete L.src; delete L.q; return mark(L); }
  function low(L) { const p = ENG.stopFor(B[tk], end(), S.pos[tk] ? nowp() : entry()); put(L, p.p, p.w ? [p.i, p.w] : null); L.auto = L.a[1]; return L; }      // auto: 저절로 놓은 자리. 손으로 옮기면 값이 달라져 저절로 놓은 것이 아니게 된다
  // 추세선과 채널에 걸린 주문은 그 선을 따라간다
  function follow() {
    for (const L of L0()) if (L.src) {
      const D = L0().find(d => d.id === L.src);
      if (!D || !D.b) { delete L.src; delete L.q; continue; }
      const q = L.q || 0;
      L.a = [D.a[0], +CHART.val(D, D.a[0], q).toFixed(4)]; L.b = [D.b[0], +CHART.val(D, D.b[0], q).toFixed(4)]; L.at = null;
    }
  }
  const aimAt = (L, o) => { if (o.D && o.D.b) { L.src = o.D.id; L.q = o.q || 0; mark(L); follow(); } else put(L, o.p, o.at); };
  const NOT = '사고팔 수 있는 종목이 아니라 흐름을 보는 지표예요. 선만 그을 수 있어요.';

  // ── 계획 만들기와 저장
  const buy0 = p => ({ id: id(), k: 'buy', on: false, mode: 'small', pct: 0, a: [end(), p], b: null, since: today(), ...(solo() ? { once: true } : {}) }), out0 = (k, p) => ({ id: id(), k, ...(k === 'stop' ? { touch: solo() } : {}), a: [end(), p], b: null, since: today(), ...(solo() ? { once: true } : {}) });
  // rel: 매수가에서 몇 % 아래인지. 손으로 옮기기 전까지는 매수가를 따라간다
  const tight = (L, r) => { L.rel = r || L.rel || TIGHT; put(L, entry() * (1 - L.rel)); L.auto = L.a[1]; return L; }, loose1 = () => { const A = aim(), c = stopOf(); if (A && A.once && !A.on && c && !c.src && c.auto === c.a[1] && !S.pos[tk]) seat(c); }, seat = L => (L.once && !S.pos[tk] ? tight(L) : low(L));      // seat: 손절선을 저절로 놓을 자리
  // 반반과 한 번에를 바꾼다. 걸어 둔 주문이 다른 방법이면 손절선이 함께 바뀌어 버리니 먼저 정리하게 한다
  function method(v) {
    if (solo() === v) return true;
    if (buys().some(x => x.on && !!x.once !== v)) { hint(`${v ? '반반으로' : '한 번에'} 걸어 둔 주문이 있어요. 그 주문을 먼저 취소하거나, 체결된 뒤에 바꿔 주세요.`); return false; }
    const c = stopOf(), auto = c && c.auto === c.a[1] && !S.pos[tk];
    for (const x of [...buys(), c, takeOf()]) if (x) { if (v) x.once = true; else delete x.once; if (x.k === 'buy' && x.mkt) { if (v) delete x.oc; else x.oc = true; } if (x.k !== 'buy') mark(x); }
    if (c) { c.touch = v; if (auto) seat(c); }
    after(); return true;
  }
  function onceAt(o) { if (!method(true) && !solo()) return; orderAt({ ...o, once: true }); }                          // 분봉에서 오른쪽 클릭으로
  function orderAt(o) {
    if (!trade()) { hint(NOT); return; }
    let L = draft();
    if (!L) L0().push(L = buy0(nowp())); if (o.once) L.once = true;
    delete L.mkt; delete L.oc; if (o.mkt) { L.mkt = true; put(L, nowp()); } else aimAt(L, o);
    sel = L.id;
    if (!stopOf()) L0().push(seat(out0('stop', close()))); fitOut(L);
    show(); after();
  }
  function fitOut(L) {                                             // 매수가가 바뀌면 저절로 놓았던 손절가를 다시 잡는다. 손으로 놓은 것은 매수가보다 위거나 하드 스탑보다 한참 아래일 때만. 매수가 아래로 온 익절가는 지운다
    const c = stopOf(), t = takeOf(), wait = buys().some(x => x.on); if (S.pos[tk]) return;
    if (c && (tmr(c) >= tmr(L) * (c.once ? .9995 : .995) || (!c.src && !wait && (c.auto === c.a[1] || tmr(c) < advice(L).lim * .98)))) seat(c);
    if (t && tmr(t) <= tmr(L)) S.lines[tk] = L0().filter(l => l !== t);
  }
  const show = () => { if (!MID.matches && sheet !== 'order') side('order', true); };        // 넓은 화면에서만 주문창을 연다. 좁으면 차트의 꼬리표로 충분하다
  function planned(L) {                                            // 손익비 상자를 그대로 계획 세 줄로 바꾼다
    if (!trade()) { hint(NOT); return; }
    const [e, t, z] = [L.a[1], L.b[1], L.c[1]], P = S.pos[tk], line = (k, p) => { let x = k === 'stop' ? stopOf() : takeOf(); if (!x) L0().push(x = out0(k, p)); put(x, p); };
    S.lines[tk] = L0().filter(l => l !== L);
    let N = draft();
    if (!N) L0().push(N = buy0(e));
    delete N.mkt; if (!N.once) delete N.oc; put(N, e); line('stop', z); line('take', t);
    sel = N.id; show(); after();
    if (P) hint('손절가와 익절가는 이미 가진 주식에도 함께 적용돼요.');
  }
  function exitAt(k, o) {
    if (!trade()) { hint(NOT); return; }
    let L = k === 'stop' ? stopOf() : takeOf();
    if (!L) L0().push(L = out0(k, close()));
    if (o === 'low') low(L); else aimAt(L, o);
    const e = entry(), p = tmr(L), lone = !S.pos[tk] && !buys().length;
    sel = L.id; after();
    if (lone) hint(k === 'stop' ? '손절가를 정했어요. 매수 계획이나 포지션이 생기면 적용돼요.' : '익절가를 정했어요. 매수 계획이나 포지션이 생기면 적용돼요.');
    else if (S.pos[tk] && !buys().length) { if (k === 'stop' ? p >= nowp() : p <= nowp()) hint(k === 'stop' ? '손절가가 지금 가격보다 위예요. 내려 주세요.' : '익절가가 지금 가격보다 아래예요. 올려 주세요.'); }
    else if (k === 'stop' ? p >= e : p <= e) hint(k === 'stop' ? '손절가가 매수가보다 위예요. 내려 주세요.' : '익절가가 매수가보다 아래예요. 올려 주세요.');
  }
  function tidy() { if (!S.pos[tk] && !buys().length) S.lines[tk] = L0().filter(l => l.k !== 'stop' && l.k !== 'take'); }
  function drop(L) { const N = L.k === 'buy' && L.memo && DEAL.on() && DEAL.halfway(L.id) ? noted({ id: L.id, ticker: tk, memo: L.memo }) : []; S.lines[tk] = L0().filter(l => l !== L); if (L.k === 'buy') tidy(); if (sel === L.id) sel = null; if (L.k === 'buy' && auto && !draft()) side(''); if (L.from) { const K = HOST.book(); HOST.saveBook({ ...K, holdings: (K.holdings || []).map(o => (BOOK.into(o.ticker) === tk ? { ...o, [L.k === 'stop' ? 'stop_loss' : 'take_profit']: null } : o)) }); pos(); } after(); if (N.length) HOST.savePlans([...HOST.plans(), ...N]); if (L.k === 'buy') unbuy(tk, L.id); }      // from: 예전에 직접 적어 둔 손절가와 익절가. 적어 둔 곳에서도 지운다
  const advice = (L, t = tk) => ENG.size(B[t], end(t), tmr(L, t));
  function fit(L, t = tk) { const z = advice(L, t); L.pct = L.mode === 'small' ? z.small : L.mode === 'big' ? z.big : Math.max(0, Math.min(L.pct || 0, z.big)); return z; }                                  // 계좌에서 차지할 몫
  function wrong(L) {                                              // 저장할 수 없는 까닭
    const c = stopOf(), t = takeOf(), p = tmr(L);
    if (!(L.pct > .0005)) return '비중을 정해 주세요.';
    if (c && tmr(c) >= p) return '손절가가 매수가보다 위예요.';
    if (t && tmr(t) <= p) return '익절가가 매수가보다 아래예요.';
    return '';
  }
  async function send(L, yes) {                                    // yes: 왼쪽 위 단추의 창에서 이미 확인했다
    if (!stopOf()) L0().push(seat(out0('stop', close()))); loose1();
    fit(L);
    const w = wrong(L), pc = DEAL.on(), x = DEAL.st(), t0 = tk;
    if (w) { sel = L.id; lay(); hint(w); show(); return; }
    if (pc && !can()) return;
    if (L.once && pc && !x.once) { hint(OLD); return; }
    const cut = L.once && stopOf(), own = !!(S.pos[tk] && S.pos[tk].pc);
    if (pc && x.live && !yes && !await sure(`${name(tk)} ${typ(L)} ${L.mkt ? '' : num(tmr(L))}`, `계좌의 ${size(L.pct)}를 진짜로 사요. ${cut ? `장중에 손절가 ${num(tmr(cut))}에 닿으면 ${own ? '이미 가진 것까지 ' : ''}한 번에 모두 팔아요(계좌의 −${size(L.pct * Math.max(0, 1 - tmr(cut) / tmr(L)))}). ` : ''}하드 스탑에서 잘리면 계좌의 −${size(L.pct * advice(L).cap)}예요. PC에서 정한 한 번 최대 금액을 넘으면 그만큼만 사요. ${whole() && !cut ? '체결되면 이미 가진 것까지 이 종목 전체에 자동 손절이 걸려요. ' : ''}${howto(L)}`, '주문하기')) return;
    if (tk !== t0 || !L0().includes(L)) return;
    if (DEAL.order(L.id)) L.id = id();                             // 끝난 주문의 번호는 다시 쓰지 않는다
    L.way = way(L); L.on = true; L.since = today(); L.ord = new Date().toISOString(); L.cap = room().r; L.n = 1 + Math.max(0, ...HOST.plans().map(o => o.seq || 0)); sel = null; if (auto) side('');
    after();
    if (pc) { await place(tk); hint(howto(L)); return; }
    toast('buy', '계획 저장', `${name(tk)} ${typ(L)} ${L.mkt ? (L.once ? '' : '절반씩') : num(tmr(L))}, 계좌의 ${size(L.pct)}.${UI.told ? '' : ' PC와 연결하기 전이라 실제 주문은 나가지 않아요.'}`, UI.told ? 2600 : 9000);
    if (!UI.told) { UI.told = true; keepUI(); }
  }
  // 토스에 있는데 자동 손절이 꺼진 종목. 손절선을 그어 두었어도 PC가 팔지 않는다
  const idle = (t = tk) => { const q = S.pos[t] && S.pos[t].pc; return !!q && (DEAL.st().live || !!q.sim) && !q.exit && !(DEAL.on() ? DEAL.armed(t) : q.guard); };
  const whole = () => { const h = S.pos[tk] && S.pos[tk].pc; return !!h && !h.sim && DEAL.st().live && !DEAL.armed(tk); };          // 손절 없이 갖고 있던 종목을 더 사는 경우
  // ── PC로 보내기. 한 종목의 매수, 손절, 익절을 한 장으로 묶어 서명한다
  const OLD = 'PC 프로그램이 옛 판이라 한 번에 사고팔 수 없어요. 토스 매매 창을 한 번 열어 새 판으로 바꿔 주세요.';
  const unlike = x => (!x.rule || x.rule === ENG.V ? '' : x.rule < ENG.V ? 'PC 프로그램이 옛 판이에요. 토스 매매 창을 한 번 열어 새 판으로 바꿔 주세요.' : '열어 둔 이 페이지가 옛 판이에요. 새로고침하면 새 판으로 바뀌어요.');      // 페이지와 PC의 매매 규칙이 다르면 주문을 보내지 않는다
  function can() { const x = DEAL.st(); if (x.live && !x.ready) { DEAL.T.pull(true); hint('PC의 토스 매매 창에서 한 번에 살 최대 금액을 먼저 정해 주세요.'); return false; } if (unlike(x)) { hint(unlike(x)); return false; } return true; }
  async function post(t, p) {
    try { await DEAL.send(t, p); if (!DEAL.st().alive) hint('PC의 토스 매매 프로그램이 꺼져 있어요. 켜지면 주문이 들어가요.'); } catch (e) { hint(e.message); }
    if (tk) { lay(true); ticket(); dock(); }
  }
  async function place(t, o = {}) {                                // 지금 그어 둔 대로 보낸다
    for (const L of buys(t)) if (L.on && !L.way) L.way = way(L, t);
    if (t === tk) commit();
    const p = DEAL.parts(t), d = DEAL.sent(t), guard = o.guard != null ? o.guard : DEAL.armed(t) || (!DEAL.held(t) && p.buys.length > 0);
    await post(t, { ...p, guard, ...(guard || p.buys.length ? {} : { stop: null, take: null }), sell: d ? d.sell : null });      // 이미 가진 종목을 더 사는 주문은 체결된 뒤에 손절이 켜진다
  }
  // 취소와 매도는 마지막으로 보낸 주문에서 그 부분만 바꾼다. 아직 정정하지 않은 선이 함께 나가지 않게
  const empty = { guard: false, buys: [], stop: null, take: null, sell: null };
  function unbuy(t, lid) { const d = DEAL.on() && DEAL.sent(t); if (!d || !d.buys.some(x => x.id === lid)) return; const b = d.buys.filter(x => x.id !== lid); return post(t, b.length || DEAL.held(t) ? { ...d, buys: b } : empty); }
  async function amend() {                                         // 옮긴 선을 PC에 다시 알린다
    const w = buys().filter(L => L.on).map(wrong).find(Boolean), c = stopOf(), P = S.pos[tk];
    if (w) { hint(w); return; }
    if (P && c && c.touch && tmr(c) >= nowp()) { hint('손절가가 지금 가격보다 위예요. 내려 주세요.'); return; }
    if (!can()) return;
    if (solo() && !DEAL.st().once) { hint(OLD); return; }
    if (DEAL.st().live && !await sure(`${name(tk)} 정정`, [c && `손절 ${num(tmr(c))} (${c.once ? '장중에 닿으면 한 번에' : c.touch ? '장중 터치' : '종가 기준'})`, takeOf() && `익절 ${num(tmr(takeOf()))}`, ...buys().filter(L => L.on).map(L => `${typ(L)} ${L.mkt ? '' : num(tmr(L))}`)].filter(Boolean).join(', '), '정정하기')) return;
    for (const L of buys()) if (L.on) { L.way = way(L); L.cap = room().r; if (!L.ord) L.ord = new Date().toISOString(); }
    await place(tk);
  }
  function undoAmend() {                                           // 마지막으로 보낸 자리로 되돌린다
    const d = DEAL.sent(tk); if (!d) return;
    const pt = q => q && [BOOK.idx(q[0], cal()), q[1]], back = (L, o) => { L.a = pt(o.a); L.b = pt(o.b); delete L.src; delete L.q; L.at = null; };
    for (const L of buys()) { const o = d.buys.find(x => x.id === L.id); if (!o) { if (L.on) L.on = false; continue; } back(L, o); L.on = true; L.way = o.way; if (o.way === 'now' || o.way === 'oc') L.mkt = true; else delete L.mkt; if (o.way === 'oc') L.oc = true; else delete L.oc; if (o.once) L.once = true; else delete L.once; L.mode = o.risk === 2 ? 'big' : o.risk === 1 ? 'small' : 'own'; if (o.pct) L.pct = o.pct; L.cap = o.cap; }
    for (const [k, o] of [['stop', d.stop], ['take', d.take]]) { let L = k === 'stop' ? stopOf() : takeOf(); if (!o) { if (L) S.lines[tk] = L0().filter(x => x !== L); continue; } if (!L) L0().push(L = out0(k, o.a[1])); back(L, o); if (o.once) L.once = true; else delete L.once; if (k === 'stop') L.touch = o.touch; }
    after();
  }
  async function arm(v) {                                          // 토스에 있는 종목의 자동 손절을 켜고 끈다
    const P = S.pos[tk], x = DEAL.st();
    if (!P || !P.pc || !can()) return;
    if (v) {
      let c = stopOf(); if (!c) L0().push(c = low(out0('stop', close()))); else if (c.from) mark(c);
      after();
      if (nowp() <= P.lim) { hint('지금 가격이 이미 하드 스탑 아래라 켜면 바로 팔려요. 매도하거나 그대로 들고 갈지 먼저 정해 주세요.'); return; }
      if (c.touch && tmr(c) >= nowp()) { hint('손절가가 지금 가격보다 위예요. 내려 주세요.'); return; }
      if (c.once && !x.once) { hint(OLD); return; }
    }
    if (x.live && !await sure(`${name(tk)} 자동 손절 ${v ? '켜기' : '끄기'}`, v ? `${stopOf().once ? `손절가 ${num(tmr(stopOf()))}에 장중에 닿으면 한 번에 모두` : stopOf().touch ? `손절가 ${num(tmr(stopOf()))}에 장중에 닿으면 절반, 그날 종가에 절반` : `종가가 손절가 ${num(tmr(stopOf()))} 아래면 다음 장 시가와 종가에 반씩`} 팔아요. 하드 스탑 ${num(P.lim)}에 닿으면 바로 모두 팔아요.` : '손절가와 하드 스탑에 닿아도 팔지 않아요.', v ? '켜기' : '끄기')) return;
    await place(tk, { guard: v });
  }
  async function sellNow(part, pick) {                             // pick: 창 안에서 전량과 절반을 고른다(왼쪽 위 단추)
    const x = DEAL.st(), d = DEAL.sent(tk);
    const all = h('input', { type: 'checkbox', id: 'so', checked: solo() }), opt = h('label', { class: 'chk s', for: 'so' }, all, h('span', 0, '나누지 않고 한 번에 팔기'));
    const say = () => `${x.live ? '진짜로 팔아요. ' : '모의로 팔아요. '}${part < 1 ? (all.checked ? '가진 것의 절반만 팔아요. ' : '가진 것의 절반을 둘로 나눠요. ') : ''}${DEAL.cuts(all.checked)}${part < 1 ? '' : ' 다 팔리면 이 종목에 걸어 둔 주문도 취소돼요.'}`;
    const say1 = () => { $('sm').textContent = say(); }, parts = h('div'), turn1 = v => { part = v; parts.replaceChildren(seg('얼마나', [[1, '전량'], [.5, '절반']], part, turn1)); if ($('sure').open) say1(); };
    all.addEventListener('change', say1); if (pick) turn1(part);
    if (!await sure(pick ? `${name(tk)} 매도` : `${name(tk)} ${part < 1 ? '절반' : '전량'} 매도`, say(), '매도하기', pick ? h('div', { class: 'tk' }, parts, opt) : opt)) return;
    await post(tk, { ...(d || empty), sell: { id: id(), part, ...(all.checked ? { once: true } : {}), at: new Date().toISOString() } });
  }
  // ── 왼쪽 위의 작은 매도·매수 단추. 매수는 언제나 시가·종가 반반이다(2027-01-01 사용자). 누르면 창 하나에서 확인하고 바로 낸다
  function spotStop() {                                            // 살 때 함께 걸 손절선: 이미 있으면 그것, 선(신고가 선이나 수렴 윗변)을 넘은 종목이면 그 선 바로 밑(리포트와 같다), 아니면 주문 창이 놓던 자리
    const c = stopOf(), b = B[tk], e = end(), p = nowp(), a = ENG.atr(b, e); if (c) return { p: tmr(c), why: '지금 그어 둔 손절선' };
    const q = HIGH.edge(b, e), z = q ? r2(q.p - ENG.R.TUCK * a) : 0; if (z && z < p * .995 && z > ENG.limit(p, a)) return { p: z, at: q.name === HIGH.LINE ? [q.from, 'h'] : null, why: `${q.name} 바로 밑` };
    const s = ENG.stopFor(b, e, p); return { p: r2(s.p), at: s.w ? [s.i, s.w] : null, why: !s.w ? '하드 스탑과 같은 자리' : s.w === 'l' ? '전저점 바로 밑' : '막혔던 고점 바로 밑' };
  }
  const sells = () => { const q = S.pos[tk] && S.pos[tk].pc; return !!q && DEAL.on() && (DEAL.st().live || !!q.sim); };
  function quickies() { const on = !!DEAL.T && trade(); $('qk').hidden = !on; $('stage').classList.toggle('qk', on); $('qs').disabled = !sells(); $('qs').title = sells() ? '이 종목 팔기' : '토스에 가진 주식이 없어요'; }
  async function qorder(k) {
    if (!trade()) { hint(NOT); return; }
    if (!DEAL.on()) { hint('PC의 토스 매매와 연결하면 여기서 바로 주문할 수 있어요.', ['주문 연결', () => { hint(); box(true); }]); return; }
    const D = DEAL.sent(tk), x = DEAL.st(), t0 = tk;
    if (k === 'sell') { if (!sells()) return; if (D && D.sell) { hint('이미 매도 주문이 걸려 있어요.', ['매도 취소', () => { hint(); unsell(); }]); return; } sellNow(1, true); return; }
    if (!can()) return;
    if (buys().some(L => L.on && L.mkt && !L.once)) { hint('시가·종가 매수가 이미 걸려 있어요.', ['주문 보기', () => { hint(); side('order'); }]); return; }
    if (solo()) { hint('이 종목은 한 번에 사고팔기로 되어 있어요. 주문 창에서 반반으로 바꾸면 눌러서 살 수 있어요.', ['주문 보기', () => { hint(); side('order'); }]); return; }
    const L = { ...buy0(nowp()), mkt: true, oc: true }, z = spotStop(), sum1 = h('dl', { class: 'sumr' }), wn = h('p', { class: 'wn' }), rk = h('div');
    if (z.p >= nowp()) { hint('손절선이 지금 가격보다 위에 있어요. 손절선을 먼저 내려 주세요.'); return; }
    const paint = () => {
      const v = fit(L), cash = DEAL.st().cash;
      rk.replaceChildren(seg('리스크', [['small', '리스크 1%'], ['big', '리스크 2%']], L.mode, m => { L.mode = m; paint(); }));
      rows(sum1, [['계좌 비중', size(L.pct)], ['손절가', `${num(z.p)} (${pct(z.p / nowp() - 1)})`], ['', z.why + (stopOf() ? '' : ', 종가로 확인'), 'mu s'], ['하드 스탑', `${num(v.lim)} (−${size(v.cap)})`], ['최대 손실', `계좌의 −${size(L.pct * v.cap)}`, 'dn'], cash != null && ['지금 달러로 살 수 있는 비중', size(cash)]]);
      wn.textContent = warns(L); wn.hidden = !wn.textContent;
    };
    paint();
    if (!await sure(`${name(tk)} 매수`, `${x.live ? '진짜로 사요. ' : '모의로 사요. '}${DEAL.halves('')}${whole() ? ' 체결되면 이미 가진 것까지 이 종목 전체에 자동 손절이 걸려요.' : ''}`, '매수하기', h('div', { class: 'tk' }, rk, sum1, wn)) || tk !== t0) return;
    if (!stopOf()) { const c = put(out0('stop', z.p), z.p, z.at); c.auto = c.a[1]; L0().push(c); }
    L0().push(L); await send(L, true);
  }
  const unsell = () => { const d = DEAL.sent(tk); if (d) post(tk, { ...d, sell: null }); };
  // 이 선이 마지막으로 보낸 것과 다른지
  function moved(L) {
    if (!DEAL.dirty(tk)) return false;
    const p = DEAL.parts(tk), d = DEAL.sent(tk), j = x => JSON.stringify(x ? { ...x, at: 0 } : null);
    return L.k === 'buy' ? !!L.on && j(p.buys.find(x => x.id === L.id)) !== j(d && d.buys.find(x => x.id === L.id)) : !!d && j(p[L.k]) !== j(d[L.k]);
  }
  const sure = (t, m, y, more) => new Promise(done => { const d = $('sure'); $('su').textContent = t; $('sm').textContent = m; $('sy').textContent = y; $('sy').classList.toggle('sell', /^매도/.test(y)); $('sx1').replaceChildren(more || ''); $('sx1').hidden = !more; let v = false; $('sy').onclick = () => { v = true; d.close(); }; d.onclose = () => { d.onclose = null; done(v); }; d.showModal(); });

  // PC가 알려 온 체결과 취소를 계획에 옮긴다. 내가 취소한 주문은 어느 기기에서 취소했든 거둔다(다른 기기가 '작성 중'으로 되살리지 않게). 체결된 매수선은 거두고, 다 판 종목의 손절선과 익절선도 거둔다
  const noted = z => (z.memo ? [{ id: 'note-' + z.id, ticker: z.ticker, kind: 'note', memo: z.memo, since: today(z.ticker), updated_at: new Date().toISOString() }] : []);      // 산 종목의 진입 근거는 메모로 남긴다
  function absorb() {
    if (!DEAL.T) return false;
    const P0 = HOST.plans(), F = DEAL.fills(), x = DEAL.st(), seen = UI.fill || '', news = F.filter(f => f.at > seen); let P = P0;
    for (const o of P0) if (o.kind === 'buy' && o.on) { const q = DEAL.order(o.id); if (!q) continue; if (q.s === 'done' || (/gone|fail/.test(q.s) && q.leg && (q.leg.o === 1 || q.leg.c === 1))) P = P.flatMap(z => (z.id !== o.id ? [z] : noted(z))); else if (q.s === 'gone' && q.why === 'user') P = P.filter(z => z.id !== o.id); else if (q.s === 'gone' || q.s === 'fail') { P = P.map(z => (z.id === o.id ? { ...z, on: false } : z)); if (q.m && q.why !== 'user') toast('stop', `${name(o.ticker)} 매수 주문 ${q.s === 'gone' ? '취소' : '거절'}`, q.m, 9000); } }
    for (const f of news) if (f.k === 'sell' && !f.part && !DEAL.held(f.t) && !P.some(z => z.ticker === f.t && z.kind === 'buy' && z.on)) P = P.filter(z => z.ticker !== f.t || (z.kind !== 'stop' && z.kind !== 'take'));
    // 포지션도 매수 주문도 없는데 남은 손절선과 익절선은 거둔다(다른 기기에서 주문을 취소했거나 토스 앱에서 직접 판 종목). PC가 잔고를 읽어 알려 온 때가 그 선과 그 종목의 마지막 주문·체결보다 20분 넘게 뒤일 때만이라, 막 산 종목의 손절선은 그대로다
    if (x.paired && DEAL.known()) {
      const now0 = Date.parse(x.at), got = new Set([...DEAL.holds().map(h => h.t), ...Object.keys(BOOK.holdings()), ...P.filter(z => z.kind === 'buy').map(z => z.ticker)]), last = {};
      for (const q of [...F, ...DEAL.orders()]) last[q.t] = Math.max(last[q.t] || 0, Date.parse(q.at) || 0, Date.parse(q.ch) || 0);
      const bare = z => (z.kind === 'stop' || z.kind === 'take') && !got.has(z.ticker) && now0 - Math.max(Date.parse(z.updated_at) || 0, last[z.ticker] || 0) > 12e5;
      if (P.some(bare)) P = P.filter(z => !bare(z));
    }
    for (const f of seen ? news.slice(-3) : []) toast(f.k === 'buy' ? 'buy' : f.g > 0 ? 'take' : 'stop', `${name(f.t)} ${f.k === 'buy' ? '매수' : EXIT[f.why] || '매도'}${LEG(f)} 체결${f.sim ? ' (모의)' : ''}`, `${num(f.p, f.t)}${f.k === 'buy' && f.w ? `, 계좌의 ${size(f.w)}` : f.g != null ? `, ${pct(f.g)}` : ''}`, 12000);
    if (F.length && F[F.length - 1].at !== seen) { UI.fill = F[F.length - 1].at; keepUI(); }
    if (P !== P0) HOST.savePlans(P);
    return P !== P0;
  }
  const EXIT = { hard: '하드 스탑', stop: '손절', take: '익절', now: '매도' }, LEG = f => (f.leg === 'o' ? ' 첫 절반' : f.leg === 'c' ? ' 종가 몫' : '');
  // 주문창을 새로 그려야 할 만큼 달라졌는지 보는 요약. 가격만 바뀌었으면 숫자만 고쳐 쓴다(누르려던 단추가 사라지지 않게)
  const gist = () => { const x = DEAL.st(), h = S.pos[tk] && S.pos[tk].pc; return JSON.stringify([x.paired, x.mode, x.ready, x.alive, x.late, x.open, DEAL.sent(tk), h && { ...h, w: 0 }, !!live(), buys().map(L => DEAL.word(tk, L.id)), S.pos[tk] && S.pos[tk].avg]); };
  // PC에서 새 소식이 왔을 때. 적고 있던 칸은 건드리지 않는다
  let press = 0, owed = false; const hands = () => CHART.busy || Date.now() - press < 3000;      // 누르는 사이에 새로 그리면 누른 것이 사라진다. 손을 뗄 때까지(길어야 3초) 미룬다
  addEventListener('pointerdown', () => { press = Date.now(); }, true);
  for (const k of ['pointerup', 'pointercancel']) addEventListener(k, () => { press = 0; setTimeout(() => { if (hands()) return; if (late) refresh(); if (owed) { owed = false; deals(); } }, 60); }, true);
  function deals() {
    if (!tk) return;
    if (CHART.busy) { late = true; return; }
    if (hands()) { owed = true; return; }
    if (absorb()) { refresh(); return; }
    pos(); others();
    const e = document.activeElement, typing = e && $('order').contains(e) && /INPUT/.test(e.tagName);
    lay(true); head(); turned(); if (typing || (tp && tp.sum0 === gist())) patch(); else ticket(); dock(); prices(); stream1(); if ($('trade').open) box();
  }
  // 고친 뒤 할 일을 한곳에 모은다. soft는 입력칸을 새로 만들지 않는다
  function after(soft) {
    follow(); loose1();
    const c = stopOf(), A = aim();
    let loose = false;
    if (c) for (const x of buys()) if (x.on && tmr(c) >= tmr(x)) { x.on = false; loose = true; soft = false; }
    if (A) fit(A);
    remember(); commit(); lay(true); if (soft) patch(); else ticket(); dock(); ctx(); relist();
    if (loose) hint('손절가가 매수가보다 위로 가서 계획을 풀었어요. 고친 뒤 다시 저장해 주세요.');
  }

  // ── 신호: 저장한 날 뒤로 닿은 선
  function signs(t) {
    const b = B[t], e = b && end(t), P = S.pos[t], o = {}, c = cal(t), from = L => Math.max(BOOK.idx(L.since, c), P && P.i != null ? P.i : -1);
    if (!b) return o;
    for (const L of buys(t)) if (L.on) { const i = ENG.bought(b, L, BOOK.idx(L.since, c), e); if (i != null) (o.buy = o.buy || {})[L.id] = i; }
    if (!P) return o;
    const s = stopOf(t), k = takeOf(t);
    if (s) o.stop = ENG.cut(b, s, from(s), e);
    if (k) o.take = ENG.goal(b, k, from(k), e);
    const i0 = P.i == null ? e - 1 : P.i;                          // 아직 아래에 있으면 처음 닿은 날, 되찾았으면 최근 열 봉 안의 것만
    o.hard = P.lim ? ENG.hard(b, P.lim, close(t) <= P.lim ? i0 : Math.max(e - 10, i0), e) : null;
    return o;
  }
  function word(t) {                                               // 한 종목의 가장 급한 신호 하나
    const o = signs(t), d = i => date(i, t), h = S.pos[t] && S.pos[t].pc;
    if (h && h.exit) return [h.half ? `${EXIT[h.exit]} 절반 매도, 나머지는 종가에` : `${EXIT[h.exit]} 나가는 중`, 'dn', EXIT[h.exit]];
    if (h && h.lock) return ['분할 확인 필요', 'dn', '확인'];
    if (h && h.off) return [`${h.off.map(k => ({ hard: '하드 스탑', stop: '손절', take: '익절' })[k]).join(', ')} 안 걸림`, 'dn', '확인'];
    if (h && h.guard && o.hard == null && o.take == null) return o.stop != null && !h.touch ? [`손절 신호 ${d(o.stop)}`, 'dn', '손절'] : null;
    if (o.hard != null) return ['하드 스탑 이탈 ' + d(o.hard), 'dn', '하드 스탑'];
    if (o.stop != null) return ['손절 신호 ' + d(o.stop), 'dn', '손절'];
    if (o.take != null) return ['익절가 도달 ' + d(o.take), 'up', '익절'];
    if (o.buy) { const [k, i] = Object.entries(o.buy).sort((x, y) => x[1] - y[1])[0], L = buys(t).find(x => x.id === k); return [(L && !L.mkt && L.way !== 'limit' ? '매수가 넘음 ' : '매수가 닿음 ') + d(i), 'bu', '매수가']; }
    return null;
  }

  // ── 차트에 얹는 주문선
  function tags() {
    if (!trade()) return [];
    const P = S.pos[tk], o = [], c = nowp(), e = entry(), stop = stopOf(), g0 = signs(tk), pc = DEAL.on(), off = idle(), more = sheet === 'order' || (P && (!stop || tmr(stop) < P.lim)), hit = i => i == null || pc ? '' : ` · ${date(i)} 닿음`, fix = L => (pc && moved(L) ? [[DEAL.sent(tk) ? '정정' : '주문', amend, 'go', 'PC에 다시 알리기']] : []);      // 하드 스탑은 주문창을 볼 때와 손절선보다 먼저 닿을 때만 그린다
    for (const L of L0()) {
      if (!ORDER[L.k]) continue;
      const p = tmr(L), g = p / e - 1;
      if (L.k === 'buy') { fit(L); o.push({ id: L.id, L, k: 'buy', p, ghost: !L.on, drag: !L.src && !L.mkt && !(pc && DEAL.halfway(L.id)), text: pc && DEAL.halfway(L.id) ? other(L) : `${typ(L)} (${UI.acct ? shr(L.pct * UI.acct / p) : '비중 ' + size(L.pct)})${pc && L.on ? ' · ' + DEAL.word(tk, L.id)[0] : hit(g0.buy && g0.buy[L.id])}`, btn: [...(L.on ? fix(L) : [[pc ? '주문' : '저장', () => send(L), 'go', pc ? '매수 주문' : '계획 저장']]), ['✕', () => drop(L), 'x', L.on ? (pc ? '주문 취소' : '계획 취소') : '지우기']] }); }
      else o.push({ id: L.id, L, k: L.k, p, ghost: off || (!P && !buys().some(x => x.on)), drag: !L.src, text: `${L.k === 'stop' ? '손절' : '익절'} ${pct(g)}${off ? ' · 꺼짐' : hit(L.k === 'stop' ? g0.stop : g0.take)}`, btn: [...fix(L), ...(off && pc && L.k === 'stop' ? [['켜기', () => arm(true), 'go', '자동 손절 켜기']] : []), ['✕', () => drop(L), 'x', L.k === 'stop' ? '손절 지우기' : '익절 지우기']] });
    }
    const from = P && P.i != null ? P.i : null;
    if (P) {
      if (more && P.lim) o.push({ id: 'hard', k: 'hard', p: P.lim, from, text: `하드 스탑 ${pct(P.lim / P.avg - 1)}`, btn: [] });
      o.push({ id: 'pos', k: 'pos', p: P.avg, from, text: `평단 ${num(P.avg)}`, pl: c / P.avg - 1, plt: pct(c / P.avg - 1), btn: [] });
    } else if (more && buys().length) o.push({ id: 'hard', k: 'hard', ghost: true, p: advice(aim()).lim, text: '하드 스탑', btn: [] });
    return o;
  }
  function fills() {                                               // 매매 기록과 매수일을 작은 세모로
    const P = S.pos[tk], a = [...BOOK.trades(tk), ...DEAL.fills().filter(f => f.t === tk && !!f.sim === (DEAL.st().mode === 'sim')).map(f => ({ d: f.d, w: f.k, p: f.p }))], z = end();
    if (P && P.i != null && !a.some(x => x.w === 'buy')) a.push({ d: P.d, w: 'buy', p: P.avg });
    const q = bid(), t1 = q && q.bar ? q.d : ''; return a.map(x => ({ i: x.d === t1 ? z + 1 : Math.floor(BOOK.idx(x.d, cal())), p: x.p, w: x.w })).filter(x => x.i >= B[tk].s && x.i <= z + (t1 ? 1 : 0));
  }
  const look = () => ({ week: UI.week, log: UI.log, ma: UI.ma, vol: UI.vol, rs: UI.rs, rise: UI.rise !== false && trade() && tk !== 'SPY' && tk !== 'QQQ', magnet: UI.magnet, dec: dec(), narrow: PH.matches, lines: L0(), sel, tags: tags(), fills: fills(), live: bid() });
  const bid = () => { const q = live(), b = q && HOST.trade.bar && HOST.trade.bar(tk, days[days.length - 1].d); return q && { p: q.p, up: q.p >= close(), d: q.d, bar: b && b.length === 3 && b.every(x => x > 0) ? b : null }; };
  const draw = keep => CHART.show(B[tk], end(), look(), keep);
  const lay = grow => { const g = tags(); CHART.sync({ lines: L0(), sel, tags: g, fills: fills(), live: bid() }, grow); if (mini() && trade()) MIN.mark(slim(g)); }, slim = g => g.map(x => ({ k: x.k, p: x.p, ghost: x.ghost, text: x.text.replace(/ \(.*?\)/, '').replace(/ · .*/, '') }));      // slim: 분봉에는 짧은 이름만 붙인다
  function pick(L) {
    const n = L ? L.id : null;
    if (n === sel) { if (L && ORDER[L.k]) show(); return; }
    sel = n; lay(); ctx();
    if (L && ORDER[L.k]) { show(); ticket(); } else if (auto && !draft()) side(''); else ticket();
  }
  function edit(L, done) {
    if (done) { if (KEEP[L.k]) { const me = sel === L.id; mark(L); if (me) sel = L.id; } for (const x of L0()) if (x.src === L.id) mark(x); after(true); if (ORDER[L.k]) ticket(); if (late) refresh(); return; }
    follow(); const A = aim(); if (A && (A === L || A.src === L.id || !A.on)) fit(A); lay(); patch();
  }

  // ── 맨 위와 왼쪽 위 글
  function head() {
    const n = Object.keys(S.pos).length;
    const thin = PH.matches && by[tk].x; $('nm').textContent = thin ? lab(tk) : name(tk); $('sub').textContent = thin ? '' : lab(tk);          // 폰에서는 선물과 지수의 이름이 길어 단추를 밀어낸다
    sum();
    $('bd').textContent = '포지션' + (n ? ` ${n}` : '');
    const b = HOST.back(); $('back').hidden = !b; $('back').replaceChildren('←', h('span', { class: 'w' }, b || '')); $('back').title = b || '';
    legend(null); pill(); quickies();
  }
  // 맨 위의 지금 가격. 분봉으로 볼 때는 그 마지막 체결을 쓴다(데이마켓이나 애프터마켓의 것일 수 있다). 트레이딩뷰의 창은 제 가격을 보여 주니 어제 종가를 숨긴다
  const when = s => (s && s !== 'reg' && MIN.W[s] ? ' ' + MIN.W[s] : '');
  function sum() {
    if (mini() && !trade()) { $('sum').replaceChildren(h('span', { class: 'mu w' }, `${MIN.from(tk)} 실시간`)); return; }
    const q = (mini() && MIN.last(tk)) || live(), c = q ? q.p : nowp(), p = q ? close() : lastClose(B[tk], end() - 1), g = p ? c / p - 1 : 0;
    $('sum').replaceChildren(h('b', 0, num(c)), h('span', { class: tone(g) }, pct(g)), q ? h('span', { class: 'mu w', title: q.now ? '이 PC의 토스 매매 프로그램이 1초마다 보내 주는 가격이에요' : 'PC가 1분마다 토스에서 받아 오는 가격이에요' }, `${q.now ? '실시간' : DEAL.hm(q.at)}${when(q.s)}`) : upto('mu w'));
  }
  // PC 프로그램과 이어졌는지, 모의인지 실전인지
  function pill() {
    const x = DEAL.st(), e = $('tr'), bad = x.paired && (!x.alive || x.err || x.pause);
    e.hidden = !DEAL.T || (PH.matches && !!by[tk].x); e.dataset.s = !x.paired ? 'off' : bad ? 'bad' : x.live ? 'live' : 'sim';
    e.replaceChildren(...(x.paired ? [h('i', { class: 'dot' })] : []), !x.paired ? (x.waiting ? '연결 중' : '주문 연결') : !x.alive ? 'PC 꺼짐' : x.err ? '확인 필요' : x.pause ? '멈춤' : x.live ? '실전' : '모의');
  }
  const vol = v => v >= 1e5 ? (v / 1e5).toFixed(2) + 'B' : v >= 100 ? (v / 100).toFixed(1) + 'M' : Math.round(v) + '0K';
  // 평소에는 리포트가 이 종목을 보는 까닭만 한 줄 두고, 봉 위에 십자선을 올렸을 때 그 봉의 값을 보여 준다
  function legend(o) {
    $('over').classList.toggle('dim', !!o && CHART.box[0] < 640);           // 좁은 화면에서는 봉의 값과 꼬리표가 겹치니 하나만 보인다
    if (!o) { const y = LIST.why(track, tk, num, PH.matches); $('lg').replaceChildren(PH.matches ? h('p', 0, live() ? h('span', { class: 'mu' }, bid().bar ? `${DEAL.hm(live().at)} 가격` : `${DEAL.hm(live().at)} 가격, 봉은 ${md(today())}까지`) : upto('mu')) : '', y && h('p', { class: 'mu wy' }, y)); return; }
    const g = o.c / o.y - 1, t = tone(g), c = (k, v) => h('span', 0, k + ' ', h('span', { class: t }, num(v))), m = o.d ? [] : MAS.filter(n => UI.ma[n]).map(n => { const v = CHART.avg(n, o.i); return v && h('span', 0, h('i', { class: 'sw', style: `background:var(--m${n})` }), `${n} `, h('span', { class: 'mu' }, num(v))); }), f = CHART.opts.fills.filter(e => e.i >= o.i0 && e.i <= o.i);
    $('lg').replaceChildren(h('p', 0, h('b', 0, o.d ? `${md(o.d)}${live() && live().s === 'reg' && DEAL.st().open ? ' 지금' : ''}` : date(o.i)), c('시', o.o), c('고', o.h), c('저', o.l), c('종', o.c), h('span', { class: t }, pct(g))), h('p', 0, m, UI.vol && B[tk].vol && !o.d && h('span', { class: 'mu' }, '거래량 ' + vol(o.v)), UI.rs && !o.d && h('span', 0, 'RS ', h('span', { class: 'mu' }, CHART.strength(o.i).toFixed(1)))), ...f.map(e => h('p', 0, `${e.w === 'buy' ? '매수' : '매도'} 체결 @ ${num(e.p)}`)));
  }
  function hint(t, a) { const e = $('hint'); clearTimeout(hint.t); e.hidden = !t; if (!t) return; e.replaceChildren(h('span', 0, t), btn(a ? a[0] : '닫기', a ? a[1] : () => hint())); if (!a) hint.t = setTimeout(() => hint(), 6000); }
  function toast(k, t, s, ms) { const e = h('div', { class: 'to', 'data-k': k }, h('b', 0, t), s, btn('✕', () => e.remove(), 'x', { 'aria-label': '닫기' })); const w = $('toast'); w.append(e); while (w.children.length > (PH.matches ? 2 : 3)) w.firstChild.remove(); setTimeout(() => e.remove(), ms || 7000); }

  // ── 고른 작도에서 바로 주문하기
  function acts(L) {                                              // [바로 보이는 것, 더 보기 안의 것]
    const buy = o => () => orderAt(o), out = (k, o) => () => exitAt(k, o), F = f => { const [, p0] = L.a, [, p1] = L.b; return L.k === 'fib' ? CHART.lev(p1, p1, p0, f, L.lin) : CHART.lev(L.c[1], p0, p1, f); }, wide = [];
    if (L.k === 'ref' && L.b) { if (!L.seg) wide.push([L.ext ? '왼쪽 연장 끄기' : '왼쪽으로도 연장', () => { L.ext = !L.ext; after(); }]); if (!L.ext) wide.push([L.seg ? '오른쪽으로 연장' : '두 점 사이만', () => { if (L.seg) delete L.seg; else L.seg = true; after(); }]); }
    if (!trade() || L.k === 'tri') return [[], wide];
    if (L.k === 'chan') { const n = L.two ? 2 : 1, u = CHART.wide(L) > 0 ? n : 0; return [[['하단 매수', buy({ D: L, q: n - u }), 'buy'], ['상단 돌파 매수', buy({ D: L, q: u }), 'buy']], [L.two && ['가운데 선 매수', buy({ D: L, q: 1 }), 'buy'], ['하단 이탈 손절', out('stop', { D: L, q: n - u }), 'sl'], ['상단 익절', out('take', { D: L, q: u }), 'tp']].filter(Boolean)]; }
    if (L.k === 'fib') return [[.5, .618].map(f => [`${f}에 매수`, buy({ p: F(f) }), 'buy']), [['0.382에 매수', buy({ p: F(.382) }), 'buy'], ['0.786에 매수', buy({ p: F(.786) }), 'buy']]];
    if (L.k === 'fibx') return L.b[1] > L.a[1] ? [[1, 2].map(f => [`${f}에 익절`, out('take', { p: F(f) }), 'tp']), [...[1.272, 1.618, 2.618].map(f => [`${f}에 익절`, out('take', { p: F(f) }), 'tp']), ['셋째 점 아래 손절', out('stop', { p: L.c[1] * .998 }), 'sl']]] : [[1, 1.618].map(f => [`${f}에 매수`, buy({ p: F(f) }), 'buy']), []];
    if (L.k === 'rr') return [[['이대로 주문', () => planned(L), 'buy']], []];
    if (L.k === 'rect') { const [lo, hi] = [L.a[1], L.b[1]].sort((x, y) => x - y); return [[['상단 돌파 매수', buy({ p: hi }), 'buy'], ['하단 매수', buy({ p: lo }), 'buy']], [['하단 이탈 손절', out('stop', { p: lo * .998 }), 'sl'], ['상단 익절', out('take', { p: hi }), 'tp']]]; }
    const o = { D: L, p: L.a[1] };
    return [[['매수', buy(o), 'buy'], ['손절', out('stop', o), 'sl'], ['익절', out('take', o), 'tp']], wide];
  }
  function ctx() {
    const w = $('ctx'), L = cur();
    w.hidden = !L || !!ORDER[L.k];
    if (w.hidden) return;
    const lone = !S.pos[tk] && !aim(), [a, z] = acts(L).map(v => (lone ? v.filter(q => q[2] !== 'sl' && q[2] !== 'tp') : v)), copy =      // 포지션도 매수 계획도 없으면 손절가와 익절가를 놓을 데가 없다
      () => { const N = BOOK.copy(L); delete N.raw; delete N.gid; N.id = 'ln_' + id(); for (const q of ['a', 'b', 'c']) if (N[q]) N[q] = [N[q][0], r2(N[q][1] * 1.01)]; L0().push(N); sel = N.id; after(); };
    w.replaceChildren(h('div', { class: 'r' }, a.map(([t, f, c]) => btn(t, f, null, { style: `color:var(--${c})` })), h('button', { type: 'button', title: '선 지우기 (Delete)', 'aria-label': '선 지우기', class: 'ib', onclick: () => drop(L) }, ic('bin')),
      h('button', { type: 'button', title: '더 보기', 'aria-label': '더 보기', 'aria-haspopup': 'menu', class: 'ib', onclick: e => under(e.currentTarget, [...z.map(([t, f, c]) => [t, f, '', c]), z.length ? '-' : null, KEEP[L.k] ? null : [L.memo ? '메모 고치기' : '메모 쓰기', () => memo(L)], [L.lock ? '잠금 해제' : '잠금', () => { L.lock = !L.lock; after(); }], ['복제', copy]]) }, ic('more'))),
      L.memo && !KEEP[L.k] ? h('button', { type: 'button', class: 'n', title: '메모 고치기', onclick: () => memo(L) }, L.memo) : '');
  }
  function memo(L) { const d = $('memo'), x = $('mt'); x.value = L.memo || ''; d.showModal(); $('mf').onsubmit = e => { e.preventDefault(); d.close(); const v = x.value.trim(), N = L0().find(l => l.id === L.id); if (!N || v === (N.memo || '')) return; if (v) N.memo = v; else delete N.memo; after(); }; }

  // ── 주문창
  const now1 = L => { L.mkt = true; if (L.once) delete L.oc; else L.oc = true; delete L.ord; delete L.src; delete L.q; L.b = null; put(L, nowp()); }, SMALL = () => { const s = DEAL.st().ses; return `종가 몫에서 1주가 안 되는 금액은 토스 규칙 때문에 마감 한 시간 전${s ? `(${DEAL.hm(s.last)})` : ''}에 사요.`; };
  const seg = (lab, V, now, set) => h('span', { class: 'seg', role: 'group', 'aria-label': lab }, V.map(([v, t]) => h('button', { type: 'button', 'aria-pressed': String(v === now), onclick: () => set(v) }, t)));
  const chips = (...k) => h('div', { class: 'ch' }, k.filter(Boolean).map(([t, f]) => btn(t, f)));
  function price(k, lab, get, set) { const f = h('input', { type: 'number', inputmode: 'decimal', step: 'any', min: '0', id: 'p_' + k }), o = h('output'); f.addEventListener('change', () => { const v = +f.value; if (v > 0) set(v); }); tp.f.push(() => { const v = get(); if (document.activeElement !== f) f.value = v.toFixed(dec()); }); tp[k] = o; return h('label', { class: 'pr' }, h('span', { class: 'mu' }, lab), f, o); }
  const linked = L => h('p', { class: 's' }, '선을 옮기면 이 가격도 같이 움직여요. ', btn('연동 해제', () => { put(L, tmr(L)); after(); }));
  const adv = (...k) => h('details', { class: 'adv', open: UI.adv, ontoggle: e => { if (UI.adv !== e.currentTarget.open) { UI.adv = e.currentTarget.open; keepUI(); } } }, h('summary', 0, '자세히'), h('div', { class: 'tk' }, k));
  function ticket() {
    const w = $('order'), P = S.pos[tk], L = aim(), c = stopOf(), t = takeOf(), k = [], pc = DEAL.on(), X = DEAL.st(), D = pc ? DEAL.sent(tk) : null;
    if (sheet !== 'order') { tp = null; return; }
    tp = { f: [] };
    if (!trade()) { w.replaceChildren(h('p', { class: 's' }, NOT)); return; }
    const sl = () => c ? [price('stop', '손절가', () => tmr(c), v => { put(c, v); after(true); }), c.src && linked(c)] : btn('손절 추가', () => exitAt('stop', 'low'), 'ln'), pt = () => t && [price('take', '익절가', () => tmr(t), v => { put(t, v); after(true); }), t.src && linked(t)];
    const how = () => [c && !c.once && h('div', { class: 'gp' }, h('span', { class: 'mu' }, '파는 방법'), h('p', { class: 's' }, `${c.touch ? '장중에 손절가에 닿으면 절반, 그날 종가에 절반' : '종가가 손절가 아래면 다음 장 시가와 종가에 반씩'} 팔아요. 하드 스탑에 닿으면 바로 모두 팔아요.`), c.touch && btn('손절을 종가 기준으로 바꾸기', () => { c.touch = false; mark(c); after(); }, 'ln')),
      chips(c && ['손절을 전저점 아래로', () => { low(c); after(true); }], c && P && ['손절을 본절로', () => { put(c, P.avg); after(true); }], t ? ['익절 지우기', () => drop(t)] : ['익절 추가', () => { const e = entry(), s = c ? tmr(c) : e * .92; exitAt('take', { p: Math.max(e + 2 * Math.max(e - s, e * .02), nowp() * 1.02) }); }])];
    // 반반과 한 번에. PC 프로그램이 새 판일 때만 고를 수 있다
    const pick = () => (pc && X.once) || solo() ? [seg('사고파는 방법', [[false, '반반'], [true, '한 번에']], solo(), v => { if (!method(v)) ticket(); }), solo() && h('p', { class: 's' }, `${t ? '손절가나 익절가에' : '손절가에'} 장중에 닿으면 ${P ? '가진 것을 ' : ''}한 번에 모두 팔아요.${X.late && X.open ? ' 마감 한 시간 전부터는 1주 단위로만 사고팔 수 있어요.' : ''}`)] : null;
    const near = () => { const e = tmr(L), q = HOST.trade && HOST.trade.bar && HOST.trade.bar(tk, days[days.length - 1].d), lo = q && q[1 + 1]; return chips(...[.01, .02, .03].map(r => [`−${100 * r}%`, () => { if (P) put(c, e * (1 - r)); else tight(c, r); after(true); }]), lo > 0 && lo < e * .9995 && lo > e * .85 && ['오늘 저가 아래', () => { put(c, lo - Math.max(.01, lo * .0005)); after(true); }], !t && ['익절 추가', () => exitAt('take', { p: Math.max(e + 2 * Math.max(e - tmr(c), e * .005), nowp() * 1.003) })]); };
    const re = () => tp.fix = h('div', { class: 'gp', hidden: true });                                                      // 옮긴 선이 있을 때만 patch가 단추를 채운다
    if (L) {
      const M = h('input', { type: 'text', maxlength: '120', placeholder: '예: 3개월 저항 돌파', id: 'pm', autocomplete: 'off' }), own = h('input', { type: 'number', inputmode: 'decimal', min: '0', max: '100', step: 'any', id: 'pa' }), acc = h('input', { type: 'number', inputmode: 'numeric', min: '0', step: '100', id: 'pq', placeholder: '선택' });
      M.value = L.memo || ''; M.addEventListener('input', () => { L.memo = M.value; }); M.addEventListener('change', () => after(true));
      own.addEventListener('change', () => { const v = Math.max(0, +own.value || 0) / 100; L.mode = 'own'; L.pct = v; after(); if (L.pct < v - .0005) hint(`하드 스탑에서 잘려도 계좌의 2%를 넘지 않게 ${size(L.pct)}까지만 넣었어요.`); }); tp.f.push(() => { if (document.activeElement !== own) own.value = (100 * L.pct).toFixed(1); });
      acc.value = UI.acct || ''; acc.addEventListener('change', () => { UI.acct = Math.max(0, +acc.value || 0); keepUI(); lay(); patch(); });
      const q = pc ? DEAL.word(tk, L.id) : null, on = pc ? L.on || (q[0] !== '주문 전' && q) : L.on;
      if (pc && L.on && DEAL.halfway(L.id)) k.push(h('div', { class: 'l' }, h('h2', 0, `${X.live ? '' : '모의 '}매수`), h('span', { class: q[1] }, q[0])), h('p', { class: q[1] === 'dn' ? 'wn' : 's' }, q[2]), sl(), pt(), re(), btn('나머지 사지 않기', () => drop(L), 'big no', { id: 'cx' }));
      else k.push(h('div', { class: 'l' }, h('h2', 0, `${pc && !X.live ? '모의 ' : ''}${P ? '추가 매수' : '매수'}${pc ? '' : ' 계획'}`), h('span', { class: pc ? (on ? q[1] : 'mu') : L.on ? 'bu' : 'mu' }, pc ? (on ? q[0] : '작성 중') : L.on ? '저장됨' : '작성 중')), pc && on && q[2] && h('p', { class: q[0] === '대기' ? 's' : 'wn' }, q[2]),
        pick(), seg('주문 방법', [['line', '가격 정하기'], ['oc', L.once ? '지금 바로' : '시가·종가']], L.mkt ? 'oc' : 'line', v => { const was = L.mkt; if (v === 'line') { delete L.mkt; delete L.oc; if (was) { if (L.once) put(L, nowp() * .998); else { const s = swing('h'); put(L, s.p, [s.i, 'h']); } } } else if (!was) now1(L); fitOut(L); after(); }),
        L.mkt && L.once ? h('div', { class: 'gp' }, !(pc && on && q[2]) && h('p', 0, DEAL.once('now')), pc && !X.near && h('p', { class: 's' }, '이 기기에서는 주문이 PC에 닿기까지 10초쯤 걸려요.'))
          : L.mkt ? h('div', { class: 'gp' }, !(pc && on && q[2]) && h('p', 0, DEAL.halves(pc && on ? L.ord : '')), h('p', { class: 's' }, SMALL()))
          : [h('div', 0, price('buy', '주문가', () => tmr(L), v => { put(L, v); after(true); }), tp.typ = h('p', { class: 's ty' })), L.on && L.way === 'stop' && !L.once && btn('종가 돌파로 바꾸기', () => { mark(L); after(); }, 'ln'), tp.pass = h('p', { class: 'wn', hidden: true }), L.src && linked(L)], sl(), L.once && c && !c.src && near(), pt(),
        seg('리스크', [['small', '리스크 1%'], ['big', '리스크 2%'], ...(L.mode === 'own' ? [['own', '직접 입력']] : [])], L.mode, v => { L.mode = v; after(); }), tp.sum = h('dl', { class: 'sumr' }), tp.warn = h('p', { class: 'wn', role: 'alert' }),
        pc ? [L.on ? [re(), btn('주문 취소', () => drop(L), 'big no', { id: 'cx' })] : btn(`${X.live ? '' : '모의 '}매수 주문`, () => send(L), 'big', { id: 'go' }), h('p', { class: 's' }, X.live ? 'PC가 때맞춰 소수점 시장가로 사요.' + (whole() ? ' 체결되면 이미 가진 것까지 이 종목 전체에 자동 손절이 걸려요.' : '') : '모의라서 진짜 주문은 나가지 않아요. 가격은 진짜예요.')]
          : [L.on ? [btn('샀으면 체결 기록하기', () => record('buy', L), 'big', { id: 'rc' }), btn('계획 취소', () => drop(L), 'big no', { id: 'cx' })] : btn('계획 저장', () => send(L), 'big', { id: 'go' }), DEAL.T && h('p', { class: 's' }, 'PC와 연결하면 여기서 바로 주문할 수 있어요. ', btn('주문 연결', () => box(true)))],
        adv(!L.mkt && h('div', { class: 'gp' }, h('span', { class: 'mu' }, '주문가를 한 번에'), chips(['전고점에', () => { const s = swing('h'); put(L, s.p, [s.i, 'h']); after(true); }], ['전저점에', () => { const s = swing('l'); put(L, s.p, [s.i, 'l']); after(true); }], ['현재가에', () => { put(L, nowp()); after(true); }])),
          how(), h('label', { class: 'pr' }, h('span', { class: 'mu' }, '비중 %'), own, h('output')), h('label', { class: 'pr' }, h('span', { class: 'mu' }, '계좌 $'), acc, h('output')), h('p', { class: 's' }, '계좌 크기를 적으면 금액과 수량도 보여요. 이 브라우저에만 남아요.'), tp.det = h('dl', { class: 'sumr' }), h('label', { class: 'gp' }, h('span', { class: 'mu' }, '진입 근거'), M)));
    }
    const own = P && P.pc && pc, still = own && !X.live && !P.pc.sim, sell = own && D && D.sell && DEAL.word(tk, D.sell.id);     // still: 모의에서는 토스에 진짜로 있는 종목을 건드리지 않는다
    if (P) k.push(h('div', { class: 'tk' + (L ? ' box' : '') }, h('div', { class: 'l' }, h('h2', 0, P.pc && P.pc.sim ? '포지션 (모의)' : '포지션'), tp.sig = h('span')), tp.pos = h('dl', { class: 'sumr' }), !L && !still && [sl(), pt(), c && own && pick()], !L && !still && (tp.low = h('p', { class: 'wn' })),
      still ? h('p', { class: 's' }, '토스에 진짜로 있는 종목이에요. 모의에서는 팔거나 손절을 걸 수 없고, 실전으로 바꾸면 쓸 수 있어요.')
        : own ? [!L && re(), h('div', { class: 'gp' }, h('span', { class: 'mu' }, '자동 손절'), seg('자동 손절', [[true, '켜짐'], [false, '꺼짐']], DEAL.armed(tk), v => { if (v !== DEAL.armed(tk)) arm(v); }), !DEAL.armed(tk) && h('p', { class: 's' }, idle() && h('b', { class: 'dn' }, `지금은 손절가${solo() ? '에 닿아도' : ' 아래로 마감해도'}, 하드 스탑에 닿아도 팔지 않아요. `), solo() ? '켜면 손절가나 하드 스탑에 닿을 때 한 번에 PC가 팔아요.' : '켜면 손절가에서는 반씩, 하드 스탑에서는 한 번에 PC가 팔아요.')),
          sell ? [h('p', { class: 's' }, `${D.sell.part < 1 ? '절반' : '전량'} 매도: ${sell[2] || sell[0]}`), btn(P.pc.half ? '나머지 팔지 않기' : '매도 취소', unsell, 'ln')] : h('div', { class: 'two' }, btn('전량 매도', () => sellNow(1), 'big no'), btn('절반 매도', () => sellNow(.5), 'big no'))]
        : P.pc ? h('p', { class: 's' }, '토스에 있는 종목이에요. 이 기기를 PC와 연결하면 여기서 팔거나 손절을 걸 수 있어요. ', btn('주문 연결', () => box(true))) : btn('팔았으면 청산 기록하기', () => record('sell'), 'big no'), !L && btn('추가 매수', () => { const s = swing('h'); orderAt({ p: s.p, at: [s.i, 'h'] }); }, 'ln', { id: 'mk' }), !L && !still && adv(how())));
    if (!L && !P) k.push(btn(pc ? '매수 주문 만들기' : '매수 계획 만들기', () => { const s = swing('h'); orderAt({ p: s.p, at: [s.i, 'h'] }); }, 'big', { id: 'mk' }), h('p', { class: 's' }, mq('(pointer:coarse)').matches ? '차트에 그은 선을 눌러도 돼요.' : '차트에 그은 선을 누르거나, 원하는 가격을 오른쪽 클릭해도 돼요.'), !pc && btn('이미 가진 종목이면 포지션 넣기', () => record('buy'), 'ln', { id: 'rc' }), c && sl(), t && pt());
    w.replaceChildren(h('div', { class: 'tk' }, k.flat(3).filter(Boolean)));
    tp.sum0 = gist(); patch();
  }
  const rows = (e, a) => e.replaceChildren(...a.filter(Boolean).flatMap(([k, v, c]) => [h('dt', 0, k), h('dd', { class: c }, v)]));
  const COUNT = d => [...d.x].filter(c => c === '1').length, room = () => days[days.length - 1];
  function warns(L) {                                              // 이대로 사면 걸리는 것 하나
    const z = advice(L), w = wrong(L), c = stopOf(), R = room();
    const X = DEAL.st(), over = DEAL.on() && X.stock != null && !L.on && X.stock + L.pct > R.r / 100 + .005, poor = DEAL.on() && X.cash != null && !(L.on && DEAL.order(L.id) && DEAL.order(L.id).leg) && L.pct > X.cash + .002;      // PC가 알려 준 지금 주식 비중에 이 매수를 더해 한도를 넘는지
    return w || (poor ? `${X.live ? '달러가' : '모의 계좌의 남은 돈이'} 모자라요. 모자라는 몫은 사지 않아요.${X.live ? ' 토스에서 미리 환전해 두세요.' : ''}` : '') || (over && R.r ? `지금 주식이 계좌의 ${size(X.stock)}라, 사면 위험 신호에 따른 한도 ${R.r}%를 넘어요.` : !R.r ? '위험 신호 셋이 모두 켜져 새로 사는 것을 쉬는 구간이에요.' : c && tmr(c) < z.lim * .998 ? '손절가가 하드 스탑보다 아래예요. 그 전에 하드 스탑에서 팔려요.' : '');
  }
  function patch() {
    if (!tp || !tk || !trade()) return;
    const P = S.pos[tk], L = aim(), c = stopOf(), t = takeOf(), e = entry(), C = nowp();
    for (const f of tp.f) f();
    if (tp.fix) { const n = !DEAL.dirty(tk) ? 0 : DEAL.sent(tk) ? 1 : 2; if (tp.fn !== n) { tp.fn = n; tp.fix.hidden = !n; tp.fix.replaceChildren(...(n ? [btn(n === 1 ? '정정하기' : '주문하기', amend, 'big', { id: 'am' }), n === 1 ? btn('되돌리기', undoAmend, 'ln') : ''] : [])); } }
    if (tp.pos && P) { const g = C / P.avg - 1, w = word(tk); rows(tp.pos, [['평단가', num(P.avg)], live() && ['현재가', num(C)], ['수익률', pct(g), tone(g)], P.pc && P.pc.w > 0 && ['계좌 비중', size(P.pc.w)], P.lim && ['하드 스탑', `${num(P.lim)} (${pct(P.lim / P.avg - 1)})`]]); tp.sig.className = w ? w[1] : ''; tp.sig.textContent = w ? w[0] : ''; }
    if (tp.low) { tp.low.textContent = P && c && P.lim && tmr(c) < P.lim * .998 ? '손절가가 하드 스탑보다 아래라 하드 스탑에서 먼저 팔려요.' : ''; tp.low.hidden = !tp.low.textContent; }
    if (tp.stop && c) tp.stop.textContent = pct(tmr(c) / e - 1);
    if (tp.take && t) tp.take.textContent = pct(tmr(t) / e - 1);
    if (!L || !tp.sum) return;
    const z = fit(L), p = tmr(L), w = wrong(L), risk = c && tmr(c) < p, A = UI.acct, R = room();
    if (tp.typ) { tp.typ.textContent = L.once ? howto(L) : `${typ(L).replace(' 매수', '')}: ${HOWTO[way(L)]}`; tp.buy.textContent = pct(p / C - 1); }
    if (tp.pass) { const v = !L.on && passed(L); if (tp.pass.hidden === v) { tp.pass.hidden = !v; tp.pass.replaceChildren(...(v ? ['종가가 이미 이 가격을 넘었어요. 돌파로 사려면 시가·종가로 사야 해요. ', btn('시가·종가로 바꾸기', () => { now1(L); fitOut(L); after(); })] : [])); } }
    rows(tp.sum, [['계좌 비중', size(L.pct)], A && ['주문금액', usd(L.pct * A)], A && ['수량', shr(L.pct * A / p)], L.once && risk && ['손절되면', `계좌의 −${size(L.pct * (1 - tmr(c) / p))}`, 'dn'], ['최대 손실', `계좌의 −${size(L.pct * z.cap)}`, 'dn'], DEAL.on() && DEAL.st().cash != null && ['지금 달러로 살 수 있는 비중', size(DEAL.st().cash)]]);
    if (tp.det) rows(tp.det, [['하드 스탑', `${num(z.lim)} (−${size(z.cap)})`], risk && ['손절 시 손실', `계좌의 −${size(L.pct * (1 - tmr(c) / p))}`], t && risk && ['손익비', `1 : ${((tmr(t) - p) / (p - tmr(c))).toFixed(1)}`], ['주식 비중 한도', `${R.r}% (위험 신호 ${COUNT(R)}개)`]]);
    tp.warn.textContent = warns(L); tp.warn.hidden = !tp.warn.textContent;
  }

  // ── 주문 연결 창. PC 프로그램과 이어진 상태를 보여 주고, 이 기기를 연결하거나 자동 주문을 모두 멈춘다
  function box(open) {
    const x = DEAL.st(), w = $('tb'), T = DEAL.T, d = $('trade'), P = (...t) => h('p', { class: 's' }, ...t), age = x.at ? Math.max(0, Date.now() - Date.parse(x.at)) / 6e4 : 0, note = x.notes.slice(-4).reverse();
    if (!T) return;
    if (d.open && w.contains(document.activeElement) && document.activeElement.id === 'tc' && !open) return;                        // 코드를 치는 중이다
    const near = h('dl', { class: 'sumr' });
    if (x.seen) rows(near, [['PC 프로그램', x.alive ? '켜져 있어요' : `꺼져 있어요 (마지막 ${DEAL.md(x.at)} ${DEAL.hm(x.at)})`, x.alive ? 'up' : 'dn'], ['모드', x.live ? '실전' : '모의'], x.ses && ['정규장', `${DEAL.hm(x.ses.open)}~${DEAL.hm(x.ses.close)}`], x.stock != null && x.paired && [x.live ? '주식 비중' : '모의 주식 비중', size(x.stock)], x.pause && ['자동 주문', '모두 멈춤', 'dn']]);
    const pairing = () => {
      const c = h('input', { type: 'text', id: 'tc', maxlength: '12', placeholder: '예: 7K4Q-M9TX', autocomplete: 'off', autocapitalize: 'characters', spellcheck: 'false', 'aria-label': '연결 코드' }), m = h('p', { class: 'wn', role: 'alert' }), b = h('button', { type: 'submit', class: 'big' }, '이 기기 연결하기');
      return h('form', { class: 'gp', onsubmit: async e => { e.preventDefault(); b.disabled = true; m.textContent = ''; try { await T.pair(c.value); c.blur(); box(); } catch (z) { m.textContent = z.message; } b.disabled = false; } }, c, b, m);
    };
    w.replaceChildren(...[
      x.err && h('p', { class: 'wn' }, x.err), unlike(x) && h('p', { class: 'wn' }, unlike(x)), x.seen && near,
      !x.sync ? [P('주문은 비공개 저장소를 거쳐 PC로 가요. 먼저 이 기기의 동기화를 켜 주세요.'), btn('동기화 켜기', () => { d.close(); HOST.sync(); }, 'big')]
        : x.paired ? [note.length && h('div', { class: 'gp' }, h('span', { class: 'mu' }, 'PC가 남긴 알림'), note.map(n => P(h('b', 0, `${DEAL.md(n.at)} ${DEAL.hm(n.at)}${n.t ? ' ' + name(n.t) : ''} `), n.m))),
          btn(x.pause ? '자동 주문 다시 켜기' : '자동 주문 모두 멈추기', async () => { if (await sure(x.pause ? '자동 주문을 다시 켤까요?' : '자동 주문을 모두 멈출까요?', x.pause ? '걸어 둔 매수와 손절을 다시 지켜봐요.' : '매수도 손절도 나가지 않아요. 토스 앱에서 직접 낸 주문은 그대로예요.', x.pause ? '다시 켜기' : '모두 멈추기')) { try { await T.halt(!x.pause); hint('PC에 알렸어요. 10초쯤 뒤에 바뀌어요.'); } catch (e) { hint(e.message); } d.close(); } }, 'big' + (x.pause ? '' : ' no')),
          P('모의와 실전은 PC의 토스 매매 창에서만 바꿀 수 있어요.'), btn('이 기기 연결 끊기', async () => { if (await sure('이 기기의 연결을 끊을까요?', '이 기기에서는 주문을 낼 수 없게 돼요. 걸어 둔 주문은 그대로예요.', '연결 끊기')) { await T.forget(); box(); } }, 'ln')]
        : x.waiting ? P('PC의 답을 기다리고 있어요. 20초쯤 걸려요. 그대로면 코드를 다시 확인해 주세요.')
        : [P(x.seen ? 'PC의 토스 매매 폴더에서 [연결 코드 받기]를 열면 코드가 떠요. 그 코드를 여기에 넣어 주세요.' : 'PC에서 토스 매매 프로그램을 켜면 여덟 글자 코드가 떠요. 그 코드를 여기에 넣으면 이 페이지에서 주문할 수 있어요.'), pairing(), P('토스 키는 PC에만 있고 이 페이지는 알지 못해요.')],
    ].flat(3).filter(Boolean));
    if (open && !d.open) { d.showModal(); T.pull(true); }
  }
  // 관심종목의 가격만 바꿔 쓴다. 목록을 새로 그리지 않아 보던 자리가 그대로다
  function prices() {
    for (const e of $('watch').querySelectorAll('.wl')) { const t = e.dataset.t, r = e.querySelectorAll('.r'); if (!live(t) || r.length < 3) continue; const [a, b, c, k] = quote(t); r[0].textContent = a; r[1].textContent = b; r[2].textContent = c; r[1].className = 'r ch1 ' + k; r[2].className = 'r ' + k; }
  }

  // 이 PC의 프로그램이 1초마다 보내 주는 가격: 누르거나 적던 것이 끊기지 않게 숫자만 바꿔 쓴다
  function quick(K) {
    if (!tk || document.hidden) return;
    turned(); const me = K.includes(tk);
    if (me && !CHART.busy) { lay(); sum(); if (sheet === 'order') patch(); }
    if (sheet === 'watch') prices();
    if (!$('dock').hidden) for (const r of $('dkb').querySelectorAll('tr[data-t]')) { const t = r.dataset.t, P = S.pos[t]; if (UI.tab !== 'pos' || !K.includes(t) || !P || !by[t]) continue; const a = r.querySelector('[data-l="현재가"]'), b = r.querySelector('[data-l="수익률"]'), g = nowp(t) / P.avg - 1; if (a) a.textContent = num(nowp(t), t); if (b) b.replaceChildren(col(pct(g), g)); }
  }
  // 1초마다 받아 볼 종목: 보는 차트, 포지션과 주문, 펼쳐진 관심종목
  function stream() { if (!DEAL.T || !DEAL.T.follow) return; DEAL.T.follow([tk, ...Object.keys(S.pos), ...Object.keys(S.lines).filter(t => buys(t).length), ...(sheet === 'watch' ? [...$('watch').querySelectorAll('.wl')].filter(e => e.offsetParent).map(e => e.dataset.t) : [])].filter(t => by[t] && !by[t].x)); }

  // ── 체결 기록: 직접 사고판 것을 [내 포트폴리오] 탭에 적어 준다. 수량은 묻지 않는다
  function record(w, L) {
    const P = S.pos[tk], d = $('fill'), more = w === 'buy' && P, p = $('rp'), a = $('rd');
    $('rh').textContent = `${name(tk)} ${w === 'sell' ? '청산 기록' : more ? '추가 매수 기록' : '매수 기록'}`;
    $('rl').textContent = w === 'sell' ? '판 가격' : more ? '새 평단가 (토스 앱에 보이는 값)' : '산 가격 (평단가)';
    p.value = (w === 'sell' ? close() : more ? P.avg : L ? tmr(L) : close()).toFixed(dec()); p.step = 'any';
    a.value = today(); a.max = new Date(Date.now() + 864e5).toISOString().slice(0, 10); $('rn').value = w === 'buy' && L ? L.memo || '' : '';
    $('rs').textContent = w === 'sell' ? '보유 종목에서 빼고 매매 기록에 남겨요.' : 'PORTFOLIO 탭에 들어가고, 차트에 평단이 그려져요.';
    d.showModal(); p.select();
    $('rf').onsubmit = e => {
      e.preventDefault();
      const x = +p.value, at = a.value || today(), m = $('rn').value.trim(), K = HOST.book(), H = [...(K.holdings || [])], T = [...(K.trades || [])], mine = o => BOOK.into(o.ticker) === tk;
      if (!(x > 0)) return;
      d.close();
      if (w === 'buy') {
        const n = H.findIndex(mine);
        if (n >= 0) H[n] = { ...H[n], avg_price: x }; else H.push({ ticker: tk, amt_krw: null, shares: null, avg_price: x, stop_loss: null, bought_at: at, take_profit: null, memo: m });
        T.unshift({ date: at, action: 'buy', ticker: tk, entry_price: more ? null : x, exit_price: null, pnl_pct: null, vs_spx: null, memo: more ? `추가 매수, 새 평단가 ${num(x)}${m ? '. ' + m : ''}` : m });
        if (L) S.lines[tk] = L0().filter(l => l !== L);
      } else {
        const q = i => { const k = days.findIndex(z => z.d >= i); return days[k < 0 ? days.length - 1 : k].p; }, g = 100 * (x / P.avg - 1);
        T.unshift({ date: at, action: 'sell', ticker: tk, entry_price: P.avg, exit_price: x, pnl_pct: +g.toFixed(2), vs_spx: P.d ? +(g - 100 * (q(at) / q(P.d) - 1)).toFixed(2) : null, memo: m });
        for (let n = H.length - 1; n >= 0; n--) if (mine(H[n])) H.splice(n, 1);
        S.lines[tk] = L0().filter(l => l.k !== 'stop' && l.k !== 'take');
      }
      sel = null; if (auto) side(''); UI.tab = 'pos'; keepUI();
      HOST.saveBook({ ...K, holdings: H, trades: T });
      pos();
      if (w === 'buy') for (const l of L0()) if (l.k === 'stop' || l.k === 'take') l.since = today();
      remember(true); commit(); others(); draw(true); render();
      toast(w === 'buy' ? 'buy' : 'ref', w === 'buy' ? '포지션에 넣었어요' : '청산을 기록했어요', `${name(tk)} @ ${num(x)}`, 3500);
    };
  }

  // ── 아래 창
  const TAB = [['pos', '포지션'], ['ord', '주문'], ['fil', '체결']];
  function table(H, R, none) {
    if (!R.length) return h('p', { class: 'em' }, none);
    return h('table', { class: 'tb' }, h('thead', 0, h('tr', 0, H.map(([t, c]) => h('th', { class: c }, t)))), h('tbody', 0, R.map(r => h('tr', { 'data-t': r.t, onclick: e => { if (!e.target.closest('button,input')) open(r.t); } }, r.c.map((x, k) => h('td', { class: (H[k][1] || '') + (H[k][2] ? ' ' + H[k][2] : ''), 'data-l': H[k][0] }, x))))));
  }
  const col = (x, v) => h('span', { class: tone(v) }, x), state = (t, none) => { const w = word(t); return w ? h('b', { class: w[1] }, w[0]) : h('span', { class: 'mu' }, none); };
  // 자동 손절이 꺼진 종목은 신호가 떠도 팔리지 않으니 붉게 알리고, 그 자리에서 켜게 한다. 켜기 전에 손절가와 하드 스탑을 한 번 보여 준다
  const guard = (t, P) => { if (!idle(t)) return state(t, DEAL.armed(t) || (P.pc && P.pc.guard) ? `자동 손절 켜짐${P.pc && P.pc.once ? ', 한 번에' : ''}` : P.pc ? '토스 보유' : '직접 적음'); const w = word(t); return h('span', { class: 'off' }, h('b', { class: 'dn', title: '손절가 아래로 마감해도, 하드 스탑에 닿아도 팔지 않아요' }, (w ? w[0] + ', ' : '') + '자동 손절 꺼짐'), DEAL.on() && btn('켜기', async () => { await open(t); if (tk !== t) return; if (sheet !== 'order') side('order'); arm(true); }, '', { 'aria-label': `${name(t)} 자동 손절 켜기` })); };
  function dock() {
    const nar = PH.matches, on = nar ? sheet === 'dock' : UI.dock;
    $('dock').hidden = !on; $('bd').setAttribute('aria-pressed', String(on));
    if (!on) return;
    if (!TAB.some(([k]) => k === UI.tab)) UI.tab = 'pos';
    const x = DEAL.st(), pc = DEAL.on(), hold = Object.entries(S.pos).filter(([t]) => by[t]), rest = DEAL.holds().filter(q => !by[q.t]), fil = DEAL.fills().filter(f => !!f.sim === (x.mode === 'sim')).slice(-30).reverse(), sells = pc ? DEAL.orders().filter(o => o.k === 'sell' && /wait|hold|sent/.test(o.s)) : [], ords = Object.keys(S.lines).filter(t => by[t]).flatMap(t => buys(t).filter(l => l.on).map(L => [t, L])), n = { pos: hold.length + rest.length, ord: ords.length + sells.length }, w = $('dkb'), R = room();
    const info = h('span', { title: '장세, 반도체, 신용 신호 가운데 켜진 수에 따라 새로 살 수 있는 한도가 정해져요' }, `위험 신호 ${COUNT(R)}개, 새로 살 때 주식 비중 한도 `, h('b', 0, R.r + '%'), credit && BOOK.idx(credit, days) < days.length - 13 ? ` (신용 신호는 ${md(credit)} 자료)` : '');      // 신용 자료는 한 주에 한 번 나와서 열흘쯤 늦는 것은 정상이다
    if (UI.tab === 'fil' && !fil.length) UI.tab = 'pos';
    $('dkt').replaceChildren(...TAB.filter(([k]) => k !== 'fil' || fil.length).map(([k, t]) => h('button', { type: 'button', role: 'tab', 'aria-selected': String(UI.tab === k), onclick: () => { UI.tab = k; keepUI(); dock(); } }, t + (n[k] ? ` ${n[k]}` : ''))), h('div', { id: 'acc' }, info), btn('✕', () => { UI.dock = false; keepUI(); dock(); }, 'w', { 'aria-label': '아래 창 닫기' }));
    if (UI.tab === 'pos') {
      const W = DEAL.holds().length > 0, row = (t, c) => ({ t, c: W ? c : c.filter((_, i) => i !== 4) });
      w.replaceChildren(table([['종목'], ['평단가'], ['현재가'], ['수익률'], ...(W ? [['비중']] : []), ['손절가'], ['상태', 't']], [...hold.map(([t, P]) => { const c = nowp(t), k = stopOf(t), g = c / P.avg - 1; return row(t, [[name(t), P.pc && P.pc.sim ? h('span', { class: 'mu' }, ' 모의') : ''], num(P.avg, t), num(c, t), col(pct(g), g), P.pc && P.pc.w ? size(P.pc.w) : '', k ? num(tmr(k, t), t) : '없음', guard(t, P)]); }),
        ...rest.map(q => { const c = q.kr ? q.last : (HOST.trade.px(q.t, '') || {}).p || 0, g = c && q.avg ? c / q.avg - 1 : 0, f = v => (v ? (q.kr ? Math.round(v).toLocaleString('ko-KR') + '원' : CHART.num(v, 2)) : ''); return row(q.t, [q.n || q.t, f(q.avg), f(c), c ? col(pct(g), g) : '', q.w ? size(q.w) : '', '', h('span', { class: 'mu' }, q.kr ? '국내 주식' : '작업대에 없는 종목')]); })], pc ? '보유 종목이 없어요.' : '보유 종목이 없어요. PC의 토스 매매 프로그램과 이어지면 토스에 있는 종목이 여기에 나와요.'));
    } else if (UI.tab === 'fil') w.replaceChildren(table([['종목'], ['날짜'], ['구분', 't'], ['체결가'], ['수익률'], ['비중']], fil.map(f => ({ t: f.t, c: [[name(f.t), f.sim ? h('span', { class: 'mu' }, ' 모의') : ''], `${DEAL.md(f.at)} ${DEAL.hm(f.at)}`, (f.k === 'buy' ? '매수' : EXIT[f.why] || '매도') + (LEG(f) || (f.part ? ' 일부' : '')), num(f.p, f.t), f.g != null ? col(pct(f.g), f.g) : '', f.w ? size(f.w) + (f.small ? ' (소액 한도)' : '') : ''] })), ''));
    else w.replaceChildren(table([['종목'], ['구분', 't'], ['주문가'], ['현재가 대비'], ['손절가'], ['비중'], ['상태', 't'], ['', '', 'w2']], [...ords.map(([t, L]) => { const p = tmr(L, t), k = stopOf(t), i = B[t] ? ENG.bought(B[t], L, BOOK.idx(L.since, cal(t)), end(t)) : null, q = pc ? DEAL.word(t, L.id) : null; return { t, c: [name(t), pc && DEAL.halfway(L.id) ? other(L) : typ(L, t) + (L.src ? ' (선 연동)' : ''), L.mkt ? '절반씩' : num(p, t), L.mkt ? '' : pct(p / nowp(t) - 1), k ? num(tmr(k, t), t) : '없음', B[t] ? (fit(L, t), size(L.pct)) : '', q ? h('span', { class: q[1], title: q[2] }, q[0]) : i == null ? h('span', { class: 'mu' }, '기다리는 중') : h('b', { class: 'bu' }, `${date(i, t)} 닿음`), btn('취소', () => cancel(t, L.id))] }; }),
      ...sells.map(o => { const q = DEAL.word(o.t, o.id); return { t: o.t, c: [name(o.t), '매도', '절반씩', '', '', '', h('span', { class: q[1], title: q[2] }, q[0]), ''] }; })], pc ? '걸어 둔 주문이 없어요.' : '저장한 매수 계획이 없어요.'));
    if (nar) w.prepend(h('p', { class: 'ac' }, info));
  }
  function cancel(t, lid) {                                        // 다른 종목의 계획은 차트를 바꾸지 않고 지운다. 살 계획도 포지션도 없으면 손절과 익절도 함께
    if (t === tk) { const L = L0().find(l => l.id === lid); if (L) drop(L); return; }
    unbuy(t, lid);
    const a = HOST.plans().filter(o => o.id !== lid), left = S.pos[t] || a.some(o => o.ticker === t && o.kind === 'buy');
    HOST.savePlans(left ? a : a.filter(o => o.ticker !== t || o.kind === 'rr')); others(); dock(); watch();
  }

  // ── 종목
  async function open(t, o = {}) {
    if (!by[t]) { hint(`${t}는 아직 시세가 들어 있지 않은 종목이에요.`); if (tk) return; t = 'NVDA'; }
    const n = ++asked;
    if (!B[t]) { $('wait').hidden = false; $('wait').replaceChildren(h('p', 0, '시세를 불러오고 있어요')); try { await need([t]); } catch { if (n === asked) $('wait').replaceChildren(h('p', 0, '시세를 불러오지 못했어요.'), btn('다시 불러오기', () => open(t, o))); return; } }
    if (n !== asked) return;                                       // 그사이 다른 종목을 눌렀다
    $('wait').hidden = true;
    const same = tk === t;
    if (!same && tk) { CHART.tool(null); hint(); if (auto) { sheet = home(); auto = false; } }
    tk = t; if (!same) { sel = null; pull(t); others(); }
    UI.tk = t; keepUI(); remember(!same);
    draw(same); render();
  }
  function refresh(kind) {                                         // 다른 기기나 다른 탭에서 바뀐 것을 받아들인다. 긋는 중이면 끝난 뒤에
    if (!tk) return;
    if (hands()) { late = true; return; }
    late = false;
    const was = pack();
    pos(); pull(tk); others(); if (!cur()) sel = null;
    if (pack() !== was) remember(true); else base = pack();
    const t = Object.keys(S.lines).filter(x => !B[x]);
    draw(true); render();
    if (t.length) need(t).then(() => { t.forEach(limits); dock(); watch(); }).catch(() => {});
  }
  const mine = () => [...new Set([...Object.keys(S.pos), ...BOOK.planned()])].filter(t => by[t]);
  // 선을 그어 둔 종목은 선을 손본 지 두 주가 안 됐거나 가격이 선 가까이(하루 폭의 두 배 안) 와 있을 때만 목록에 둔다. 선은 지우지 않고, 검색하면 언제든 나온다
  let drew = null, near = [];
  function lined() {
    const A = HOST.lines(), from = new Date(Date.now() - 14 * 864e5).toISOString(), ok = new Set();
    if (drew === A) return near;
    for (const o of A) {
      const t = BOOK.into(o.ticker), q = Q[t];
      if (!by[t] || !trade(t) || !q || ok.has(t)) continue;
      const L = String(o.local_modified_at || o.created_at || '') < from && BOOK.read(o, days);
      if (L === false || (L && LIST.levels(L, days.length - 1, q[0]).some(p => Math.abs(p - q[0]) <= 2 * q[2]))) ok.add(t);
    }
    drew = A; return near = [...ok].sort();
  }
  const cut = (x, d) => (x < 0 ? '−' : '') + CHART.num(Math.abs(x), d), leads = new Map();                                // 주도주: 티커 → lead.json의 한 줄
  // 목록의 한 줄: 로고, 티커, 가격, 변동, 변동률. 이름은 검색에서만 보이고, 관심종목에서는 마우스를 올리면 나온다. in: 들어 있는 묶음
  const quote = t => { const q = Q[t]; if (!q) return ['', '', '', '']; const v = live(t), p = v ? v.p : q[0], b = v ? q[0] : q[1], g = p / b - 1; return [num(p, t), cut(p - b, dec(t)), cut(100 * g, 2) + '%', Math.abs(g) < 5e-5 ? '' : g < 0 ? 'dn' : 'up']; };      // [가격, 변동, 변동률, 색]. 지금 가격이 있으면 마지막 종가와 견준다
  function line(t, o = {}) {
    const q = Q[t], [p0, p1, p2, c] = quote(t), w = o.sign && word(t), up = leads.get(t), own = o.in === LIST.LEAD, note = own && !w && up[6];
    return h('button', { type: 'button', class: `wl${t === tk ? ' on' : ''}${up && !own ? ' ld' : ''}`, 'data-t': t, 'data-in': o.in, title: [[name(t), by[t].g].join(' · '), up && `주도주 (6개월 +${up[1]}%)${o.top ? ', 업종에서 거래대금이 가장 커요' : ''}`, up && { '고점 돌파': '최근 사흘 안에 한 달 고점을 종가로 넘었어요', '급등': '일주일 동안 같은 업종보다 훨씬 많이 올랐어요', '급락': '일주일 동안 같은 업종보다 훨씬 많이 빠졌어요' }[up[6]], LIST.why(track, t, x => num(x, t)), w && w[0]].filter(Boolean).join('\n'), onclick: () => { if ($('find').open) $('find').close(); open(t); } },
      LIST.mark(t), h('span', { class: 'tt' }, h('b', 0, lab(t)), o.name && h('span', { class: 'mu' }, name(t)), w && h('em', { class: w[1] }, w[2]), note && h('em', { class: 'nt' }, note)),
      h('span', { class: 'r' }, q && p0), h('span', { class: 'r ch1 ' + c }, q && p1), h('span', { class: 'r ' + c }, q && p2));
  }
  function groups() { const sec = {}; for (const s of stocks) ((sec[s.s] = sec[s.s] || {})[s.g] = sec[s.s][s.g] || []).push(s.t); const ko = (a, b) => (a === KIND) - (b === KIND) || a.localeCompare(b, 'ko'); return Object.keys(sec).sort(ko).map(s => h('details', 0, h('summary', 0, s), Object.keys(sec[s]).sort(ko).map(g => h('details', 0, h('summary', 0, g), sec[s][g].map(t => line(t, { name: true })))))); }
  // 접은 것과 펼친 것. 최근 제외만 처음에 접혀 있다
  const shy = k => k.endsWith(LIST.GONE), folded = k => k in UI.shut ? UI.shut[k] : shy(k), tuck = (o, k, v, none) => { o = { ...o }; if (v === none) delete o[k]; else o[k] = v; return o; };
  let had = '';                                                    // 선을 긋거나 계획을 세워 목록에 들어올 종목이 달라졌을 때만 다시 그린다
  const relist = () => { if (sheet === 'watch' && mine() + '|' + lined() !== had) watch(); };
  function watch() {
    if (sheet !== 'watch' || !tk || LIST.busy) return;
    const w = $('watch'), my = new Set(mine()), at = w.contains(document.activeElement) && document.activeElement.dataset, was = at && at.t && [at.t, at.in];
    const rows = (T, g, top) => T.map(t => line(t, { in: g, top: t === top, sign: my.has(t) }));
    const block = (c, id, k, box, o) => {
      box.hidden = folded(k);
      return h('section', { class: c, 'data-id': id, 'data-fix': o.fix }, h('div', { class: 'hd' }, h('button', { type: 'button', class: c === 'wg' ? 'wh' : 'sh', 'aria-expanded': String(!box.hidden), 'aria-keyshortcuts': o.fix ? null : 'Alt+ArrowUp Alt+ArrowDown', title: o.tip || (o.fix ? '누르면 접혀요' : '누르면 접히고, 누른 채 끌면 옮겨져요'), onclick: e => { box.hidden = !box.hidden; e.currentTarget.setAttribute('aria-expanded', String(!box.hidden)); UI.shut = tuck(UI.shut, k, box.hidden, shy(k)); keepUI(); stream1(); } }, h('i', { class: 'ct' }), h('span', 0, id)), o.more), box);
    };
    w.replaceChildren(PH.matches ? btn([ic('find'), '종목 검색'], () => find(), 'sq') : '', ...LIST.build({ by, leads, track, mine: [...my], lined: lined(), macro: stocks.filter(s => s.s === KIND).map(s => s.t), now: tk, gord: UI.gord, ord: UI.ord }).map(g => block('wg', g.id, g.id, h('div', { class: 'gl' }, g.rows ? rows(g.rows, g.id) : g.secs.map(s => {
      const k = `${g.id}/${s.id}`, n = (s.more || []).length, full = n && UI.all[k];
      return block('sc', s.id, k, h('div', { class: 'sl' }, rows(full ? [...s.rows, ...s.more] : s.rows, g.id, s.top)), { fix: g.fix, tip: s.tip, more: n > 0 && btn(full ? '줄이기' : `${n}개 더`, () => { UI.all = tuck(UI.all, k, !full, false); keepUI(); watch(); }, 'mo') });
    })), {})));
    had = mine() + '|' + lined();
    if (was) { const e = [...w.querySelectorAll('.wl')].find(x => x.dataset.t === was[0] && x.dataset.in === was[1]); if (e) e.focus({ preventScroll: true }); }
  }
  function find(first) { if (!tk) return; $('q').value = typeof first === 'string' ? first : ''; $('find').showModal(); $('q').focus(); results(); }
  function results() {
    const q = $('q').value.trim().toLowerCase(), w = $('res'), full = t => line(t, { name: true, sign: true });
    if (!q) { const my = mine(), deep = ((track || {}).deep || []).map(x => x[0]).filter(t => by[t] && !my.includes(t)); w.replaceChildren(...my.map(full), deep.length ? h('h3', { class: 'sec' }, LIST.DEEP) : '', ...deep.map(t => line(t, { name: true })), h('h3', { class: 'sec' }, '업종'), ...groups()); return; }
    const k = s => { const a = [s.t, lab(s.t)].map(x => x.toLowerCase()); return (a.includes(q) ? 8 : 0) + (a.some(x => x.startsWith(q)) ? 4 : 0) + (s.n.toLowerCase().startsWith(q) ? 2 : 0); }, m = stocks.filter(s => [s.n, s.t, s.e, s.g, s.s, LIST.NAME[s.t], LIST.ALSO[s.t]].some(x => x && x.toLowerCase().includes(q))).sort((a, b) => k(b) - k(a)).slice(0, 60);
    w.replaceChildren(...(m.length ? m.map(s => line(s.t, { name: true })) : [h('p', { class: 'em' }, '찾는 종목이 없어요. S&P 500과 나스닥 100 종목, 업종 ETF, 지수·금리·원자재와 전에 보던 종목이 들어 있어요.')]));
  }

  // ── 창과 메뉴
  const home = () => UI.wl && !MID.matches ? 'watch' : '';
  function side(k, a) {
    CHART.clear();
    if (k === 'watch' || (!k && sheet === 'watch')) { UI.wl = k === 'watch'; keepUI(); }
    sheet = !k && sheet === 'order' ? home() : k; auto = !!a; panes(); if (tk) lay();
  }
  const LOW = { watch: 220, order: 272 }, wide = () => Math.max(LOW[sheet] || 220, Math.min(UI.sw[sheet] || 300, 640, innerWidth - (MID.matches ? 56 : 390)));      // 창 폭. 차트가 너무 좁아지지 않는 데까지만
  function fitSide() { if (LOW[sheet]) { $('side').style.setProperty('--sw', wide() + 'px'); $('grip').setAttribute('aria-valuenow', Math.round(wide())); } }
  function sizeSide(w, done) { if (!LOW[sheet]) return; UI.sw = { ...UI.sw, [sheet]: Math.round(Math.max(LOW[sheet], Math.min(w, 640))) }; fitSide(); if (done) { UI.sw[sheet] = Math.round(wide()); keepUI(); } }
  function panes() {
    if (!PH.matches && sheet === 'dock') sheet = '';
    const s = sheet;
    $('side').hidden = s !== 'order' && s !== 'watch'; $('order').hidden = s !== 'order'; $('watch').hidden = s !== 'watch'; $('sf').hidden = s !== 'watch'; fitSide(); $('st').textContent = s === 'watch' ? '관심종목' : `주문  ${tk ? lab(tk) : ''}`;
    for (const b of document.querySelectorAll('[data-s]')) b.setAttribute('aria-pressed', String(b.dataset.s === s));
    if (tk) { ticket(); dock(); watch(); stream1(); }
  }
  let at0 = [0, 0];
  function pop(items, x, y) {
    const w = $('pop'); at0 = [x, y];
    w.replaceChildren(...items.filter(Boolean).map(i => i === '-' ? h('hr') : i instanceof Node ? i : h('button', { type: 'button', role: 'menuitem', style: i[3] ? `color:var(--${i[3]})` : null, onclick: () => { shut(); i[1](); } }, h('span', { style: 'display:flex;gap:10px;align-items:center' }, i[4] && ic(i[4]), i[0]), i[2] && h('kbd', 0, i[2]))));
    w.hidden = false; const r = w.getBoundingClientRect(); w.style.left = Math.max(8, Math.min(innerWidth - r.width - 8, x)) + 'px'; w.style.top = Math.max(8, Math.min(innerHeight - r.height - 8, y)) + 'px';
  }
  const shut = () => { $('pop').hidden = true; };
  const tick = (t, on, f, c) => { const x = h('input', { type: 'checkbox', onchange: () => { f(x.checked); keepUI(); draw(true); head(); keys(); } }); x.checked = on; return h('label', 0, h('span', 0, c && h('i', { class: 'sw', style: `background:var(${c})` }), t), x); };
  const into = (t, now, f) => h('button', { type: 'button', role: 'menuitem', 'aria-haspopup': 'menu', onclick: () => pop(f(), ...at0) }, h('span', 0, t), h('span', { class: 'mu' }, now, h('i', { class: 'ct r' })));
  const back = (t, f) => h('button', { type: 'button', class: 'bk', onclick: () => pop(f(), ...at0) }, h('span', 0, h('i', { class: 'ct l' }), t));
  const menuMa = () => [back('이동평균선', menuInd), '-', ...MAS.map(n => tick(`${n}일`, !!UI.ma[n], v => { UI.ma = { ...UI.ma, [n]: v }; }, `--m${n}`))];
  const menuInd = () => [into('이동평균선', MAS.filter(n => UI.ma[n]).join(' '), menuMa), tick('거래량', UI.vol, v => { UI.vol = v; }), tick('상대강도 (S&P 500 대비)', UI.rs, v => { UI.rs = v; }), tick('신고가 선과 수렴 (0.236, 목표가)', UI.rise !== false, v => { UI.rise = v; })];
  const menuPer = () => SPAN.map(([n, t]) => [t, () => view(n), n === UI.range ? '✓' : '']);
  const paintKr = () => { document.documentElement.toggleAttribute('data-kr', UI.kr); };
  const spot = p => { const up = p > nowp(), P = S.pos[tk], line = ['수평선 긋기', () => { L0().push({ id: sel = 'ln_' + id(), k: 'ref', a: [end(), p], b: null }); after(); }]; return trade() ? [[`${num(p)}  ${up ? '종가 돌파 매수' : '지정가 매수'}`, () => orderAt({ p }), '', 'buy'], (P || aim()) && ['손절가로 지정', () => exitAt('stop', { p }), '', 'sl'], (P || aim()) && ['익절가로 지정', () => exitAt('take', { p }), '', 'tp'], '-', line] : [line]; };
  function view(n) { UI.range = n; keepUI(); CHART.view(n); keys(); }
  const menuMore = () => [...(PH.matches ? [h('div', { class: 'tw' }, btn('되돌리기', () => { shut(); undo(); }, '', { disabled: !hist.length }), btn('다시 하기', () => { shut(); redo(); }, '', { disabled: !fore.length })), into('지표', '', menuInd), into('기간', SPAN.find(x => x[0] === UI.range)[1], menuPer), '-'] : []),
    tick('로그 스케일', UI.log, v => { UI.log = v; }), tick('자석 (고가·저가에 붙기)', UI.magnet, v => { UI.magnet = v; }), tick('작도 숨기기', CHART.opts.hide, v => CHART.sync({ hide: v })), tick('작도 잠금', CHART.opts.lock, v => CHART.sync({ lock: v })), ['작도 모두 삭제', wipe], '-',
    tick('국내식 봉 색 (상승 빨강)', UI.kr, v => { UI.kr = v; paintKr(); }), DEAL.T && ['주문 연결', () => box(true), !DEAL.on() ? '꺼짐' : DEAL.st().live ? '실전' : '모의'], ['기기 간 동기화', () => HOST.sync(), HOST.synced() ? '켜짐' : '꺼짐'], ['예전 작업대 열기', () => HOST.old()]];
  function wipe() { const a = L0().filter(l => !ORDER[l.k]); if (!a.length) return; S.lines[tk] = L0().filter(l => ORDER[l.k]); sel = null; after(); hint(`${name(tk)}에 그은 선 ${a.length}개를 지웠어요.`, ['되돌리기', () => { hint(); undo(); }]); }
  const under = (b, items) => { const r = b.getBoundingClientRect(); pop(items, r.left, r.bottom + 4); }, caret = () => h('i', { class: 'ct' });
  function keys() {
    const n = mini(); for (const [i, v] of [['min1', 1], ['min5', 5]]) { $(i).hidden = !MIN.may(tk); $(i).setAttribute('aria-pressed', String(n === v)); }
    $('day1').setAttribute('aria-pressed', String(!n && !UI.week)); $('wk1').setAttribute('aria-pressed', String(!n && UI.week)); $('per').disabled = $('ind').disabled = !!n; $('per').replaceChildren((SPAN.find(x => x[0] === UI.range) || SPAN[2])[1], caret()); $('ind').replaceChildren('지표', caret());
    rail();
  }
  function rail() {
    for (const w of $('rail').children) { const g = GROUP.find(x => x[0] === w.dataset.g), T = g[2].find(x => x[0] === CHART.pen) || g[2].find(x => x[0] === UI.last[g[0]]) || g[2][0], m = w.firstChild; if (m.dataset.t !== T[0]) { m.dataset.t = T[0]; m.title = T[2] ? `${T[1]} (${T[2]})` : T[1]; m.setAttribute('aria-label', T[1]); m.replaceChildren(ic(T[0])); } m.setAttribute('aria-pressed', String(CHART.pen === T[0])); }
  }
  function build() {
    const choose = (g, t) => { UI.last = { ...UI.last, [g]: t }; keepUI(); CHART.tool(t); };
    $('rail').replaceChildren(...GROUP.map(([g, gl, T]) => {
      const w = h('div', { class: 'tg', 'data-g': g }), open1 = () => { const q = w.getBoundingClientRect(); pop(T.map(([t, n, s]) => [n, () => choose(g, t), s, '', t]), q.right + 3, q.top); };
      w.append(h('button', { type: 'button', onclick: e => { const t = e.currentTarget.dataset.t; CHART.tool(CHART.pen === t ? null : t); }, oncontextmenu: e => { e.preventDefault(); if (T.length > 1) open1(); } }), ...(T.length > 1 ? [h('button', { type: 'button', class: 'ca', title: `다른 ${gl} 도구`, 'aria-label': `다른 ${gl} 도구`, 'aria-haspopup': 'menu', onclick: open1 }, h('i', { class: 'ct r' }))] : []));
      return w;
    }));
    $('tabs').replaceChildren(...[['draw', 'pen', '작도'], ['order', 'ord', '주문'], ['dock', 'pos', '포지션'], ['watch', 'list', '종목']].map(([s, i, l]) => h('button', { type: 'button', 'data-s': s, onclick: () => {
      if (s === 'draw') { pop([h('div', { class: 'gr' }, TOOL.map(([k, n]) => h('button', { type: 'button', onclick: () => { shut(); pen(k); } }, ic(k), n)))], 8, innerHeight); return; }
      side(sheet === s ? '' : s);
    } }, ic(i), l)));
    $('undo').replaceChildren(ic('undo')); $('redo').replaceChildren(ic('redo')); $('more').replaceChildren(ic('more'));
  }
  // 분봉은 일봉 위에 덮는다. 일봉은 그 밑에 그대로 있어서 돌아오면 보던 자리다
  function face() {
    const n = mini(), was = $('stage').classList.contains('mm');
    if (n && !was) { CHART.tool(null); CHART.clear(); hint(); if (sel) pick(null); }
    $('stage').classList.toggle('mm', !!n); for (const i of ['rail', 'chart']) $(i).inert = !!n;
    if (n) MIN.show($('mini'), tk, n, { dark: document.documentElement.dataset.theme === 'dark', dec: dec(), tags: slim(tags()) }); else MIN.hide();
  }
  const turned = () => { if (!!mini() !== $('stage').classList.contains('mm') || MIN.may(tk) === $('min1').hidden) { head(); keys(); face(); } };      // 분봉을 받을 수 있게 됐거나 없게 됐을 때
  const reset = () => (mini() ? MIN.view() : CHART.view());
  $('mini').addEventListener('contextmenu', e => {                 // 분봉에서 오른쪽 클릭: 그 가격에 한 번에 사기, 손절가와 익절가
    if (!e.target.closest('.ow')) return; e.preventDefault(); const p0 = MIN.price(e.clientY), p = p0 && r2(p0), has = S.pos[tk] || aim(), q = DEAL.on() && DEAL.st().once && p;
    pop([...(q ? [[`${num(p)}  한 번에 ${p > nowp() ? '돌파' : '지정가'} 매수`, () => onceAt({ p }), '', 'buy'], ['지금 한 번에 매수', () => onceAt({ mkt: true }), '', 'buy'], has && ['손절가로 지정', () => exitAt('stop', { p }), '', 'sl'], has && ['익절가로 지정', () => exitAt('take', { p }), '', 'tp'], '-'] : []), ['차트 초기화', reset, 'Alt+R']], e.clientX, e.clientY);
  });
  const pen = t => { if (t && mini()) hint('선은 일봉에서 그어요.', ['일봉 보기', () => { hint(); $('day1').click(); }]); else CHART.tool(t); };
  function render() { head(); panes(); ctx(); keys(); face(); stream1(); }
  let wait1 = null; const stream1 = () => { clearTimeout(wait1); wait1 = setTimeout(stream, 400); };

  // ── 켜기
  const HOW = '왼쪽 도구로 선을 긋고, 그 선을 누르면 바로 주문 계획을 세울 수 있어요.', theme = v => { document.documentElement.dataset.theme = v === 'dark' ? 'dark' : 'light'; if (tk) face(); };
  const meta = () => json('data/meta.json', { cache: 'no-cache' });
  async function boot(want) {
    try {
      const m = await meta();
      ver = m.v; credit = m.credit || '';
      [stocks, days, Q, lead, track] = await Promise.all([...['stocks', 'days', 'quotes', 'lead'].map(data), data('track').catch(() => null)]);
    } catch { $('wait').replaceChildren(h('p', 0, '시세를 불러오지 못했어요.'), btn('다시 불러오기', () => location.reload())); return; }
    by = Object.fromEntries(stocks.map(s => [s.t, s])); for (const x of lead.L) leads.set(x[0], x);
    const u = BOOK.get('cr_bench_ui_v1');
    if (u) for (const k in UI) if (u[k] != null && typeof u[k] === typeof (UI[k] === null ? '' : UI[k])) UI[k] = u[k];
    if (!SPAN.some(x => x[0] === UI.range)) UI.range = 252;
    for (const k of ['ord', 'gord']) UI[k] = Array.isArray(UI[k]) ? UI[k].map(x => LIST.renew(String(x))) : [];
    UI.shut = LIST.tidy(UI.shut, track);
    sheet = home(); slow = stuck(); paintKr(); build();
    CHART.init($('chart'), $('over'), {
      pick, edit, hover: o => tk && legend(o), tag: () => side(sheet === 'order' ? '' : 'order', true), make: L => { L.id = KEEP[L.k] ? id() : 'ln_' + id(); if (KEEP[L.k]) L.since = today(); L0().push(L); sel = L.id; after(); if (late) refresh(); },
      cross: (c, t) => { const p = $('plus'); if (!c) { if (t || !p.matches(':hover')) p.hidden = true; return; } p.hidden = false; p.dataset.p = c.p; p.style.transform = `translate(${CHART.box[0] - 27}px,${c.y - 12}px)`; },
      menu: (p, x, y, q) => pop([...spot(p), q && q.L && !q.fixed && !ORDER[q.L.k] && ['이 선 삭제', () => drop(q.L)], '-', ['차트 초기화', () => CHART.view(), 'Alt+R']], x, y),
      tool: (k, n) => {
        const g = k && GROUP.find(x => x[2].some(t => t[0] === k));
        if (g && UI.last[g[0]] !== k) { UI.last = { ...UI.last, [g[0]]: k }; keepUI(); }
        rail();
        if (!k) { if ($('hint').textContent.includes('취소')) hint(); if (late) setTimeout(refresh); return; }
        const [s, z] = k === 'line' ? ['수평선을 그을 가격', '을'] : k === 'rr' ? ['진입가', '를'] : k === 'fibx' ? [['상승이 시작된 저점', '을'], ['그다음 고점', '을'], ['눌림 저점이나 돌파한 자리', '를']][n] : [['첫 점', '을'], ['둘째 점', '을'], [k === 'chan2' ? '가운데 선이 지날 곳' : '채널의 반대쪽', '을']][n];
        hint(PH.matches || mq('(pointer:coarse)').matches ? `화면을 끌어 십자를 ${s}에 맞추고 톡 누르세요.` : `${s}${z} 클릭하세요.`, ['취소', () => CHART.tool(null)]);
      },
    });
    CHART.view(UI.range);
    pos();
    const first = [want, UI.tk, ...Object.keys(S.pos), ...BOOK.planned(), 'NVDA'].find(t => by[t]);
    await open(first);
    if (slow) hint(`시세가 ${md(days[days.length - 1].d)} 종가에서 멈춰 있어요. 아침 갱신이 늦어지고 있어요.`);
    else if (want && !by[want]) hint(`${want}는 아직 시세가 들어 있지 않은 종목이에요.`);
    else if (!HOST.lines().length && !BOOK.planned().length) hint(HOW);
    const t = mine().filter(x => !B[x]);                           // 보유와 계획의 신호는 봉을 받아 온 뒤에 센다
    if (t.length) need(t).then(() => { t.forEach(limits); others(); dock(); watch(); }).catch(() => {});
    MIN.on(() => { if (tk && mini()) sum(); });
    if (DEAL.T) { DEAL.T.on(deals); if (DEAL.T.tick) DEAL.T.tick(quick); if (absorb()) refresh(); }
    HOST.hook({ open, refresh, theme, back: () => { if (tk) head(); }, focus: () => CHART.view() });
  }

  // ── 단추와 단축키
  const on = (i, f) => $(i).addEventListener('click', e => { if (tk) f(e); });
  const span = (n, w = UI.week) => { if (n && !MIN.can(tk)) { UI.min = n; keepUI(); DEAL.T.knock(); hint(DEAL.st().alive ? '이 PC의 토스 매매 프로그램과 잇고 있어요. 브라우저가 로컬 네트워크에 연결해도 되는지 물으면 허용해 주세요.' : 'PC의 토스 매매 프로그램이 꺼져 있어서 분봉을 받을 수 없어요.'); return; } const same = UI.week === w; UI.min = n; UI.week = w; keepUI(); if (!n) draw(same); head(); keys(); face(); };
  on('who', () => find()); on('min1', () => span(1)); on('min5', () => span(5)); on('day1', () => span(0, false)); on('wk1', () => span(0, true)); on('back', () => HOST.goBack());
  on('qs', () => qorder('sell')); on('qb', () => qorder('buy'));
  on('ind', e => under(e.currentTarget, menuInd())); on('per', e => under(e.currentTarget, menuPer())); on('undo', undo); on('redo', redo); on('more', e => under(e.currentTarget, menuMore()));
  on('tr', () => box(true)); on('bo', () => side(sheet === 'order' ? '' : 'order')); on('bw', () => side(sheet === 'watch' ? '' : 'watch')); on('bd', () => { UI.dock = !UI.dock; keepUI(); dock(); }); on('sx', () => side('')); on('plus', e => { const r = e.currentTarget.getBoundingClientRect(); pop(spot(+$('plus').dataset.p), r.left - 220, r.top - 20); });
  on('sf', () => find()); $('sf').replaceChildren(ic('find'));
  LIST.sortable($('watch'), (now, id, group) => { if (now) { const k = group ? 'gord' : 'ord'; UI[k] = LIST.moved(group ? LIST.GROUPS : LIST.IND, UI[k], now, id); keepUI(); } watch(); });
  LIST.resizer($('grip'), wide, sizeSide, () => sizeSide(sheet === 'watch' ? 300 : 296, true)); addEventListener('resize', fitSide);
  $('watch').addEventListener('keydown', e => {                     // 위아래 화살표로 다음 종목을 넘겨 본다
    const v = { ArrowUp: -1, ArrowDown: 1 }[e.key], w = e.target.closest('.wl');
    if (!v || !w || e.altKey) return;
    e.preventDefault(); const a = [...$('watch').querySelectorAll('.wl')].filter(x => x.offsetParent), n = a[a.indexOf(w) + v];
    if (n) { n.focus(); n.scrollIntoView({ block: 'nearest' }); open(n.dataset.t); }
  });
  $('q').addEventListener('input', results); $('q').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); const b = $('res').querySelector('.wl'); if (b) b.click(); } });
  for (const d of document.querySelectorAll('dialog')) d.addEventListener('click', e => { if (e.target === d || e.target.closest('[data-x]')) d.close(); });
  addEventListener('pointerdown', e => { if (!$('pop').hidden && !$('pop').contains(e.target)) shut(); }, true);
  addEventListener('keydown', e => {
    if (!tk || document.querySelector('dialog[open]')) return;
    const typing = /INPUT|TEXTAREA|SELECT/.test(e.target.tagName), mod = e.ctrlKey || e.metaKey, L = cur(), k = e.key;
    if (k === 'Escape') { if (!$('pop').hidden) shut(); else if (CHART.pen) CHART.tool(null); else if (typing) e.target.blur(); else pick(null); return; }
    if (typing) return;
    if (mod && e.code === 'KeyZ') { e.preventDefault(); e.shiftKey ? redo() : undo(); return; }
    if (mod && e.code === 'KeyY') { e.preventDefault(); redo(); return; }
    if (mod) return;
    if (e.altKey) { const t = { KeyT: 'trend', KeyH: 'line', KeyC: 'chan', KeyF: 'fib', KeyB: 'rect', KeyM: 'rule' }[e.code]; if (t) { e.preventDefault(); pen(t); } else if (e.code === 'KeyR') { e.preventDefault(); reset(); } return; }
    if ((k === 'Delete' || k === 'Backspace') && L) { e.preventDefault(); drop(L); return; }
    if (L && !L.src && !L.lock && /^Arrow/.test(k) && !e.target.closest('button,[role=tab]')) { e.preventDefault(); CHART.nudge(L, { ArrowRight: 1, ArrowLeft: -1 }[k] || 0, { ArrowUp: 1, ArrowDown: -1 }[k] || 0, e.shiftKey); return; }
    if (/^[a-zA-Z]$/.test(k)) { e.preventDefault(); find(k); }
  });
  let was = PH.matches, seen = Date.now();
  new ResizeObserver(() => { if (tk && was !== PH.matches) { was = PH.matches; sheet = home(); draw(false); render(); } }).observe($('stage'));
  // 오래 켜 둔 화면으로 돌아오면 새 시세가 올라왔는지 본다
  document.addEventListener('visibilitychange', async () => {
    if (document.hidden || Date.now() - seen < 18e5 || !ver) return;
    seen = Date.now();
    try { if ((await meta()).v !== ver) hint('새 시세가 올라왔어요.', ['새로 고침', () => location.reload()]); } catch { /* 다음에 다시 본다 */ }
  });
  // 화면 자체가 새 판으로 바뀌었는지도 10분마다 본다. 켜 둔 창은 새로고침하기 전까지 옛 화면이라, 새로 그은 선이 안 보인다
  const made = s => (String(s).match(/js\/app\.js\?v=(\w+)/) || [])[1];
  setInterval(async () => {
    if (document.hidden) return;
    try { const old = made([...window.parent.document.scripts].map(q => q.src).join(' ')), now = made(await (await fetch('../index.html', { cache: 'no-cache' })).text()); if (old && now && now !== old) hint('화면이 새로 바뀌었어요.', ['새로 고침', () => window.parent.location.reload()]); } catch { /* 다음에 다시 본다 */ }
  }, 6e5);
  theme(HOST.theme()); boot(HOST.want());
}
