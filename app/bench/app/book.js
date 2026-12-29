// 저장: 그은 선은 예전 작업대와 같은 모양으로, 주문 계획은 따로. 둘 다 바깥 화면(app.js)을 거쳐 이 기기와 비공개 저장소에 들어간다.
// 화면 안에서는 날짜를 그 종목의 거래일 번호로 바꿔 쓴다. 손대지 않은 선은 저장된 그대로 돌려주어 한 글자도 바뀌지 않는다.
const BOOK = (() => {
  const HOST = (() => { try { return window.parent !== window ? window.parent.CR_BENCH_HOST : null; } catch { return null; } })();
  const DAY = 864e5, ms = d => Date.parse(d + 'T00:00:00Z'), iso = t => new Date(t).toISOString().slice(0, 10), wd = t => new Date(t).getUTCDay(), off = t => wd(t) === 0 || wd(t) === 6;
  const BLUE = '#2962FF', GRAY = '#9B9A94', PLAIN = [BLUE, GRAY, '#2f7de1'], copy = o => JSON.parse(JSON.stringify(o));
  const uid = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 6), now = () => new Date().toISOString();

  // ── 날짜와 거래일 번호. 앞날과 첫 봉 앞은 평일로 센다. 거래일이 아닌 날은 앞뒤 봉 사이 비율로 놓는다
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

  // ── 예전 작업대는 QQQ, SPY, IWM을 선물 차트로 보냈다. 그 종목에 새로 긋는 선은 이름을 달리해 섞이지 않게 한다
  const alias = t => HOST.alias(t), out = t => alias(t) !== t ? t + '.US' : t, into = t => String(t || '').replace(/\.US$/, '');

  // ── 저장된 선 → 화면의 선
  const at = (p, cal) => [idx(p.time, cal), +p.price];
  function read(o, cal) {
    const L = { id: o.id }, col = o.color && !PLAIN.some(c => c.toLowerCase() === String(o.color).toLowerCase()) ? o.color : null, two = (k, seg) => { L.k = k; L.a = at(o.p1, cal); L.b = at(o.p2, cal); if (seg) L.seg = true; };
    if (o.type === 'hline') { L.k = 'ref'; L.a = [cal.length - 1, +o.price]; L.b = null; }
    else if ((o.type === 'trend' || o.type === 'ray') && o.p1 && o.p2) { two('ref', o.type === 'trend' && !o.extend); if (o.extend_left) L.ext = true; }
    else if ((o.type === 'channel' || o.type === 'channel2') && o.p1 && o.p2) {
      two('chan', o.extend === false);
      const r = +o.ratio > 0 ? +o.ratio : Math.max(.05, (+o.p1.price + (+o.offset || 0)) / +o.p1.price), m = (L.a[0] + L.b[0]) / 2;
      L.c = [m, Math.sqrt(L.a[1] * L.b[1]) * r];
      if (o.type === 'channel2') L.two = true;
    } else if (o.type === 'zone') { L.k = 'rect'; L.a = [idx(o.t1, cal), Math.max(+o.top, +o.bottom)]; L.b = [idx(o.t2, cal), Math.min(+o.top, +o.bottom)]; if (o.extend) L.xr = true; }
    else if (o.type === 'triangle' && (o.points || []).length > 2) { L.k = 'tri'; [L.a, L.b, L.c] = o.points.map(p => at(p, cal)); }
    else if (o.type === 'fib' && o.p1 && o.p2) { two('fib', !o.extend); if (!o.logScale) L.lin = true; }
    else if (o.type === 'fibext' && o.p1 && o.p2 && o.p3) { two('fibx', o.extend === false); L.c = at(o.p3, cal); }
    else return null;
    if ([L.a, L.b, L.c].some(p => p && !(isFinite(p[0]) && p[1] > 0)) || (L.b && L.k !== 'rect' && L.k !== 'tri' && L.a[0] === L.b[0])) return null;
    if (col) L.col = col;
    if (o.locked) L.lock = true;
    if (o.group_id) L.gid = o.group_id;
    const m = String(o.description || o.note || '').trim();
    if (m) L.memo = m;
    L.raw = o;
    return L;
  }
  const shape = L => JSON.stringify([L.k, L.a, L.b, L.c, !!L.ext, !!L.seg, !!L.xr, !!L.two]), rest = L => JSON.stringify([!!L.lock, L.memo || '']);
  const TYPE = { chan: 'channel', rect: 'zone', tri: 'triangle', fib: 'fib', fibx: 'fibext' };

  // ── 화면의 선 → 저장할 선. 바뀐 점만 새로 적는다
  function write(L, t, cal, dec) {
    const was = L.raw && read(L.raw, cal);
    if (was && shape(was) === shape(L) && rest(was) === rest(L)) return L.raw;
    const type = L.raw ? (L.raw.type === 'ray' && L.seg ? 'trend' : L.raw.type) : L.k === 'ref' ? (!L.b ? 'hline' : L.ext ? 'ray' : 'trend') : L.two ? 'channel2' : TYPE[L.k], tk = out(t), rd = x => +x.toFixed(dec);
    const o = L.raw ? { ...L.raw } : { id: L.id, ticker: tk, type, created_at: new Date(Date.now() - new Date().getTimezoneOffset() * 6e4).toISOString().slice(0, 10), ...HOST.defaults(tk, type), exit: false, confirm_days: 2, color: type === 'fibext' ? GRAY : BLUE, thesis_id: '', description: '', note: '' };
    if (!was || shape(was) !== shape(L)) {
      o.type = type;
      const pt = (k, q) => { const w = was && was[k], n = L[k]; return { time: w && q && w[0] === n[0] ? q.time : day(n[0], cal), price: w && q && w[1] === n[1] ? q.price : rd(n[1]) }; };
      if (type === 'hline') o.price = rd(L.a[1]);
      else if (type === 'zone') {
        const [p, q] = L.a[0] <= L.b[0] ? [L.a, L.b] : [L.b, L.a], w = was && [was.a[0], was.b[0]];
        o.t1 = w && p[0] === Math.min(...w) ? (w[0] <= w[1] ? L.raw.t1 : L.raw.t2) : day(p[0], cal); o.t2 = w && q[0] === Math.max(...w) ? (w[0] <= w[1] ? L.raw.t2 : L.raw.t1) : day(q[0], cal);
        o.top = rd(Math.max(p[1], q[1])); o.bottom = rd(Math.min(p[1], q[1])); o.extend = !!L.xr;
      } else if (type === 'triangle') o.points = ['a', 'b', 'c'].map((k, n) => pt(k, L.raw && L.raw.points[n]));
      else {
        o.p1 = pt('a', o.p1); o.p2 = pt('b', o.p2);
        if (type === 'fibext') { o.p3 = pt('c', o.p3); if (L.seg || o.extend === false || !L.raw) o.extend = !L.seg; }
        else if (type === 'ray') { o.extend = true; if (L.ext) o.extend_left = true; else delete o.extend_left; }
        else o.extend = !L.seg;
        if (type === 'trend') { if (L.ext) o.extend_left = true; else delete o.extend_left; }
        if (L.k === 'chan' && L.c) { const r = L.c[1] / ENG.val(L, L.c[0]); if (!was || Math.abs(r / (was.c[1] / ENG.val(was, was.c[0])) - 1) > 1e-4) { o.ratio = +r.toFixed(6); o.logScale = true; } if (!was || o.ratio !== L.raw.ratio || o.p1.price !== L.raw.p1.price) o.offset = +(o.p1.price * ((+o.ratio > 0 ? +o.ratio : r) - 1)).toFixed(dec + 2); }
        if (type === 'fib' && !L.raw) o.logScale = true;
      }
      o.local_modified_at = now(); o._dirty_local = true;
    }
    if (L.lock) o.locked = true; else delete o.locked;
    if (!was || (was.memo || '') !== (L.memo || '')) { o.description = L.memo || ''; o.note = o.description.slice(0, 80); }
    return o;
  }

  // 화면이 마지막으로 읽거나 저장한 글자를 기억해 둔다. 그사이 다른 기기에서 더하거나 바꾼 선을 지우거나 덮어쓰지 않으려고
  const lines = t => HOST.lines().filter(o => into(o.ticker) === t), seen = new Map(), known = new Map(), str = JSON.stringify;
  const drawings = (t, cal) => lines(t).map(o => { const L = read(copy(o), cal); if (L) seen.set(o.id, str(o)); return L; }).filter(Boolean);
  // 한 종목의 선을 저장한다. 화면이 못 읽는 선은 그대로 둔다
  function keep(t, Ls, cal, dec) {
    const mine = new Map(Ls.map(L => [L.id, L])), next = [], gone = [];
    let diff = false;
    for (const o of HOST.lines()) {
      if (into(o.ticker) !== t) { next.push(o); continue; }
      const L = mine.get(o.id), was = seen.get(o.id), now0 = str(o);
      if (!L) { if (was) { gone.push(o); diff = true; } else next.push(o); continue; }
      const n = write(L, t, cal, dec), s = str(n);
      mine.delete(o.id);
      if (s === now0 || (was !== now0 && s === was)) { next.push(o); continue; }              // 내가 건드리지 않은 선
      next.push(n); diff = true;
    }
    for (const L of mine.values()) { const n = write(L, t, cal, dec); if (seen.get(L.id) === str(n)) continue; next.push(n); diff = true; }      // 다른 기기에서 지운 선은 되살리지 않는다
    if (!diff) return false;
    const G = new Set(gone.map(o => o.group_id).filter(Boolean));               // 짝이 지워진 선은 묶음을 푼다
    if (G.size) next.forEach((o, i) => { if (G.has(o.group_id)) { const n = next[i] = { ...o, ungroup_notice: '짝이 지워져 묶음이 풀렸어요', local_modified_at: now(), _dirty_local: true }; for (const k of ['group_id', 'group_kind', 'group_view', 'group_name']) delete n[k]; } });
    HOST.saveLines(next, gone.map(o => o.id));
    for (const o of gone) seen.delete(o.id);
    const got = new Map(lines(t).map(o => [o.id, o]));
    for (const L of Ls) { const o = got.get(L.id); if (!o) continue; seen.set(o.id, str(o)); L.raw = copy(o); if (!o.group_id) delete L.gid; }
    return true;
  }

  // ── 주문 계획. 가격 하나나 두 점을 날짜로 적어 두어, 화면이 없어도 그날 값을 셀 수 있다
  const KIND = { buy: 1, stop: 1, take: 1, rr: 1 }, RISK = { small: 1, big: 2 };
  function plan(o, cal) {
    const P = p => p ? at(p, cal) : null, L = { id: o.id, k: o.kind, a: P(o.p1), b: P(o.p2) };
    if (!KIND[o.kind] || !L.a || !(L.a[1] > 0)) return null;
    if (o.kind === 'rr') { L.c = P(o.p3); if (!L.b || !L.c) return null; if (o.locked) L.lock = true; }
    if (o.link) { L.src = o.link; L.q = o.q || 0; }
    if (o.mark) L.at = [idx(o.mark.time, cal), o.mark.w];
    if (o.kind === 'buy') { L.on = !!o.on; L.mode = o.risk === 2 ? 'big' : o.risk === 1 ? 'small' : 'own'; if (L.mode === 'own') L.pct = +o.pct || 0; if (o.market) L.mkt = true; if (o.seq) L.n = o.seq; }
    if (o.kind === 'stop') L.touch = !!o.touch;
    if (o.memo) L.memo = o.memo;
    L.since = o.since;
    return L;
  }
  function item(L, t, cal, dec, o) {
    const p = q => q ? { time: day(q[0], cal), price: +q[1].toFixed(L.src ? 4 : dec) } : null;
    return { id: L.id, ticker: t, kind: L.k, ...(L.k === 'buy' ? { on: !!L.on, risk: RISK[L.mode] || null, ...(L.mode === 'own' ? { pct: +(L.pct || 0).toFixed(4) } : {}), market: !!L.mkt, ...(L.n ? { seq: L.n } : {}) } : L.k === 'stop' ? { touch: !!L.touch } : {}),
      p1: p(L.a), p2: p(L.b), ...(L.c ? { p3: p(L.c) } : {}), ...(L.src ? { link: L.src, q: L.q || 0 } : {}), ...(L.at ? { mark: { time: day(L.at[0], cal), w: L.at[1] } } : {}), ...(L.lock ? { locked: true } : {}), memo: L.memo || '', since: L.since || cal[cal.length - 1].d, updated_at: (o && o.updated_at) || now() };
  }
  const planned = () => [...new Set(HOST.plans().map(o => o.ticker))], bare = o => str({ ...o, updated_at: 0 });
  const plans = (t, cal) => HOST.plans().filter(o => o.ticker === t).map(o => { const L = plan(o, cal); if (L) known.set(o.id, bare(o)); return L; }).filter(Boolean);
  function keepPlans(t, Ls, cal, dec) {
    const mine = new Map(Ls.map(L => [L.id, L])), next = [];
    let diff = false;
    for (const o of HOST.plans()) {
      if (o.ticker !== t) { next.push(o); continue; }
      const L = mine.get(o.id), was = known.get(o.id), now0 = bare(o);
      if (!L) { if (was) { known.delete(o.id); diff = true; } else next.push(o); continue; }
      const n = item(L, t, cal, dec, o), s = bare(n);
      mine.delete(o.id);
      if (s === now0 || (was !== now0 && s === was)) { next.push(o); continue; }
      n.updated_at = now(); next.push(n); known.set(n.id, s); diff = true;
    }
    for (const L of mine.values()) { const n = item(L, t, cal, dec), s = bare(n); if (known.get(L.id) === s) continue; next.push(n); known.set(n.id, s); diff = true; }
    if (diff) HOST.savePlans(next);
    return diff;
  }

  // ── 포지션: [내 포트폴리오] 탭에 적힌 것을 읽는다. 수량과 금액은 화면에 꺼내지 않는다
  function holdings() {
    const o = {};
    for (const h of HOST.book().holdings || []) {
      const t = into(h.ticker), p = +h.avg_price;
      if (!t || !(p > 0)) continue;
      const d = String(h.bought_at || h.buy_date || '').slice(0, 10), q = +h.shares || 0, x = o[t];
      if (x) { const w = x.q && q ? [x.q, q] : [1, 1]; x.avg = (x.avg * w[0] + p * w[1]) / (w[0] + w[1]); x.q += q; x.d = [x.d, d].filter(Boolean).sort()[0] || ''; }       // 같은 종목이 두 줄이면 합친다
      else o[t] = { avg: p, q, d, sl: +h.stop_loss || 0, tp: +h.take_profit || 0 };
    }
    return o;
  }
  const trades = t => (HOST.book().trades || []).filter(x => into(x.ticker) === t && x.date).map(x => ({ d: String(x.date).slice(0, 10), w: x.action === 'sell' ? 'sell' : 'buy', p: +(x.action === 'sell' ? x.exit_price : x.entry_price) })).filter(x => x.p > 0);

  const get = k => { try { return JSON.parse(localStorage.getItem(k)); } catch { return null; } }, put = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* 막힌 곳에서는 그냥 넘어간다 */ } };
  return { HOST, idx, day, read, write, drawings, lines, keep, plans, planned, keepPlans, holdings, trades, uid, into, get, put, copy };
})();
