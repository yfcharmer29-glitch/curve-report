/* =========================================================
 * trade.js — 이 페이지에서 낸 주문을 내 PC의 '토스 매매' 프로그램에 전하고, 체결과 보유 종목을 받아 와요
 *
 *  - 이 페이지는 토스 키를 모르고, 토스에 직접 주문하지 않아요. 비공개 저장소에 서명한 주문을 넣으면 PC 프로그램이 읽어 가요.
 *  - 기기마다 자기 열쇠(ECDSA)를 만들어 써요. 개인 열쇠는 브라우저 밖으로 꺼낼 수 없게 만들고, PC에는 공개 열쇠만 한 번 등록해요(연결 코드).
 *  - 주문은 종목마다 한 장이에요. 고치면 그 종목의 주문 전체를 새로 써서 서명해요. PC는 서명이 맞고 더 새로운 것만 받아요.
 *  - PC가 올리는 것: pc.json(상태, 보유 종목, 주문, 체결), px.json(지금 가격과 오늘 봉), log.json(지난 수익률과 끝난 매매). 수량과 금액은 들어 있지 않아요.
 *  - PC 프로그램이 도는 바로 그 PC에서 열었으면, 저장소를 거치지 않고 127.0.0.1에서 1초마다 시세와 분봉을 바로 받아요. 다른 기기에서는 이 길을 쓰지 않아요.
 *    서명한 주문도 이 길로 바로 건네요(저장소로도 똑같이 가고, PC는 먼저 온 것만 받아요). 체결과 보유 종목은 언제나 저장소로만 와요.
 * ========================================================= */
(function () {
  'use strict';
  const KEY_DEV = 'cr_trade_dev_v1', KEY_PC = 'cr_trade_pc_v1', KEY_LOG = 'cr_trade_log_v1', MIN = 6e4, SALT = 'curve-trade/1', TURNS = 200000;
  const get = (k) => { try { return JSON.parse(localStorage.getItem(k)); } catch { return null; } }, put = (k, v) => { try { if (v == null) localStorage.removeItem(k); else localStorage.setItem(k, JSON.stringify(v)); } catch { /* 막힌 곳 */ } };
  const te = new TextEncoder(), b64u = (b) => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  let host = null, pc = get(KEY_PC), log = get(KEY_LOG), px = null, dev = get(KEY_DEV), key = null, subs = [], seenAt = 0, pxAt = 0, busy = false, fails = 0, sentAt = 0, timer = null;
  const sync = () => window.CR_SYNC, on = () => !!sync()?.isEnabled();

  // ── 이 기기의 열쇠. IndexedDB에 꺼낼 수 없는 모양으로 넣어 둬요
  function db(mode, f) {
    return new Promise((ok, no) => {
      const r = indexedDB.open('cr_trade', 1);
      r.onupgradeneeded = () => r.result.createObjectStore('k');
      r.onerror = () => no(r.error);
      r.onsuccess = () => { const t = r.result.transaction('k', mode), q = f(t.objectStore('k')); t.oncomplete = () => { r.result.close(); ok(q && q.result); }; t.onerror = t.onabort = () => { r.result.close(); no(t.error); }; };
    });
  }
  async function myKey() {
    if (key) return key;
    if (!dev) return null;
    try { key = (await db('readonly', s => s.get(dev.id))) || null; } catch { key = null; }
    return key;
  }

  // ── 상태
  const near = () => { const s = pc && pc.ses, n = Date.now(); return !!s && n > Date.parse(s.open) - 15 * MIN && n < Date.parse(s.close) + 5 * MIN; };
  function st() {
    const s = pc && pc.ses, n = Date.now(), age = pc ? n - Date.parse(pc.at) : Infinity, mine = !!(pc && dev && dev.ok && (pc.devs || []).some(d => d.id === dev.id));
    return {
      sync: on(), seen: !!pc, alive: age < (near() ? 4 : 25) * MIN, at: pc ? pc.at : '', paired: mine, waiting: !!(dev && !mine && dev.asked && n - dev.asked < 10 * MIN), mode: pc ? pc.mode : 'sim', live: !!(pc && pc.mode === 'live'), once: !!(pc && pc.once), near: !!(loc.on && local() && local().o), ready: !pc || pc.ready !== false, pause: !!(pc && pc.pause), err: (pc && pc.err) || '',
      ses: s || null, open: !!s && n >= Date.parse(s.open) && n < Date.parse(s.close), late: !!s && n >= Date.parse(s.last) && n < Date.parse(s.close), rule: pc ? pc.rule : 0, stock: pc ? pc.stock : null, cash: pc && pc.cash != null ? pc.cash : null, fast: loc.on && Date.now() - loc.got < 12e3 && loc.n > 0, room: pc ? pc.room : null, notes: (pc && pc.notes) || [], devs: (pc && pc.devs) || [],
    };
  }
  const item = (t) => (host ? host.getOrders() : []).find(o => o.id === t) || null;
  const doc = (t) => { const o = item(t); try { return o ? JSON.parse(o.body) : null; } catch { return null; } };
  const acked = (t) => { const o = item(t); return !o || !!(pc && pc.ack && pc.ack[t] >= o.at); };
  const tell = () => { for (const f of subs) try { f(); } catch (e) { console.error(e); } };

  // ── 보내기
  async function sign(id, body) {
    const k = await myKey();
    if (!k) throw new Error('이 기기는 아직 PC와 연결되지 않았어요');
    const last = item(id), at = new Date(Math.max(Date.now(), last ? Date.parse(last.at) + 1 : 0, pc && pc.ack && pc.ack[id] ? Date.parse(pc.ack[id]) + 1 : 0)).toISOString(), text = JSON.stringify(Object.assign({ v: 1, t: id, at }, body));
    return { id, dev: dev.id, at, body: text, sig: b64u(await crypto.subtle.sign({ name: 'ECDSA', hash: 'SHA-256' }, k, te.encode(text))) };
  }
  function drop(it) { host.saveOrders([...host.getOrders().filter(o => o.id !== it.id), it]); sentAt = Date.now(); soon(1500); hand(it); }
  // 같은 PC의 프로그램에는 바로도 건네요. 여기서 못 건네도 저장소로 가는 길이 있어 몇 초 늦을 뿐이에요
  async function hand(it) {
    const k = local(); if (!loc.on || !k || !k.o) return;
    try { const r = await fetch(`http://127.0.0.1:${k.port}/order?k=${encodeURIComponent(k.key)}`, { method: 'POST', body: JSON.stringify(it), headers: { 'Content-Type': 'text/plain;charset=utf-8' }, signal: AbortSignal.timeout(4000), cache: 'no-store', credentials: 'omit', referrerPolicy: 'no-referrer' }); if (r.ok && (await r.json()).ok) soon(1000); } catch { /* 저장소로 간다 */ }
  }
  async function send(t, body) { const s = st(); if (!s.sync) throw new Error('먼저 기기 간 동기화를 켜 주세요'); if (!s.paired) throw new Error('이 기기는 아직 PC와 연결되지 않았어요'); drop(await sign(t, Object.assign({ mode: s.mode }, body))); tell(); }
  async function halt(v) { drop(await sign('*', { pause: !!v })); tell(); }

  // ── 연결: PC 창에 뜬 코드를 이 기기에 한 번 넣어요. 코드는 저장하지 않아요
  async function pair(code) {
    const c = String(code || '').toUpperCase().replace(/[^0-9A-Z]/g, '');
    if (c.length !== 8) throw new Error('코드는 여덟 글자예요');
    if (!on()) throw new Error('먼저 기기 간 동기화를 켜 주세요');
    const id = 'd_' + [...crypto.getRandomValues(new Uint8Array(8))].map(x => x.toString(16).padStart(2, '0')).join(''), k = await crypto.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, false, ['sign', 'verify']);
    const pub = b64u(await crypto.subtle.exportKey('spki', k.publicKey)), base = await crypto.subtle.importKey('raw', te.encode(c), 'PBKDF2', false, ['deriveKey']);
    const h = await crypto.subtle.deriveKey({ name: 'PBKDF2', salt: te.encode(SALT), iterations: TURNS, hash: 'SHA-256' }, base, { name: 'HMAC', hash: 'SHA-256', length: 256 }, false, ['sign']);
    const mac = b64u(await crypto.subtle.sign('HMAC', h, te.encode(`pair\n${id}\n${pub}`))), old = dev && dev.id;
    await db('readwrite', s => s.put(k.privateKey, id));
    if (old) db('readwrite', s => s.delete(old)).catch(() => {});
    key = k.privateKey; dev = { id, ok: false, asked: Date.now() }; put(KEY_DEV, dev);
    host.saveOrders([...host.getOrders().filter(o => o.id !== old && !(o.pub && Date.now() - Date.parse(o.at) > 60 * MIN)), { id, pub, mac, name: sync().deviceLabel(), at: new Date().toISOString() }]);
    sentAt = Date.now(); soon(1500); tell();
  }
  async function forget() { const id = dev && dev.id; dev = null; key = null; put(KEY_DEV, null); if (id) { try { await db('readwrite', s => s.delete(id)); } catch { /* 없다 */ } } tell(); }

  // ── 초 단위 시세. 이 PC의 프로그램이 1초마다 바뀐 종목만 보내요. 이어지지 않으면 1분마다 저장소로 오는 값을 그대로 써요
  const KEY_LOC = 'cr_trade_local_v1', WIN = /^Win/.test(navigator.platform || '') && !/Mobile/.test(navigator.userAgent), loc = { on: false, n: 0, got: 0, d: '', s: '', p: {}, b: {}, t: {} };
  let want = '', ctl = null, ticks = [], again = 0, lost = 0;
  const local = () => { const k = pc && pc.link; return k && k.port > 1023 && k.port < 65536 && /^[\w-]{16,64}$/.test(k.key || '') ? k : null; };
  function hang() { if (ctl) ctl.abort(); ctl = null; loc.on = false; }
  async function listen() {                                         // 끊기면 다시 이어요. 한 번도 이어진 적이 없는 기기(다른 PC)는 여섯 시간에 한 번만 해 봐요
    const k = local(), m = get(KEY_LOC) || {}; if (ctl || !WIN || !k || !want || document.visibilityState !== 'visible' || !st().alive || Date.now() < again || (!m.ok && m.no && Date.now() - m.no < 6 * 60 * MIN)) return;
    const c = ctl = new AbortController(); let ok = false, dog = null; const bark = () => { clearTimeout(dog); dog = setTimeout(() => c.abort(), 14e3); };
    try {
      const r = await fetch(`http://127.0.0.1:${k.port}/live?k=${encodeURIComponent(k.key)}&t=${encodeURIComponent(want)}`, { signal: c.signal, cache: 'no-store', credentials: 'omit', referrerPolicy: 'no-referrer' });
      if (!r.ok || !r.body) throw new Error('local ' + r.status);
      ok = loc.on = true; lost = 0; loc.got = Date.now(); if (!m.ok) put(KEY_LOC, { ok: Date.now() }); bark();
      const rd = r.body.getReader(), td = new TextDecoder(); let b = '';
      for (;;) { const { value, done } = await rd.read(); if (done) break; bark(); loc.got = Date.now(); b += td.decode(value, { stream: true }); let i; while ((i = b.indexOf('\n')) >= 0) { const x = b.slice(0, i); b = b.slice(i + 1); try { heard(JSON.parse(x)); } catch { /* 깨진 줄은 버려요 */ } } if (b.length > 1e6) b = ''; }
    } catch { if (!ok && !c.signal.aborted && !m.ok) put(KEY_LOC, { no: Date.now() }); } finally { clearTimeout(dog); if (ctl === c) { ctl = null; loc.on = false; lost++; again = Date.now() + Math.min(MIN, 2000 * 2 ** Math.min(lost, 5)); if (ok) tell(); } }
  }
  // ── 분봉. 보고 있는 종목 하나를 보는 동안만 받아요. 끊기면 3초 뒤에 다시 잇고, 그때는 지난 봉부터 다시 와요. 받은 것은 저장하지 않아요
  const canMin = () => WIN && !!(local() && local().m) && st().alive && !!(get(KEY_LOC) || {}).ok;
  function mins(t, n, f) {
    let off = false, c = null, tm = null;
    async function go() {
      const k = local(); if (off) return; if (!canMin()) { f({ lost: 1 }); tm = setTimeout(go, 3000); return; }
      const a = c = new AbortController(); let dog = null; const bark = () => { clearTimeout(dog); dog = setTimeout(() => a.abort(), 14e3); };
      try {
        bark(); const r = await fetch(`http://127.0.0.1:${k.port}/mins?k=${encodeURIComponent(k.key)}&t=${encodeURIComponent(t)}&n=${n}`, { signal: a.signal, cache: 'no-store', credentials: 'omit', referrerPolicy: 'no-referrer' }); if (!r.ok || !r.body) throw new Error('mins ' + r.status);
        const rd = r.body.getReader(), td = new TextDecoder(); let b = '';
        for (;;) { const { value, done } = await rd.read(); if (done || off) break; bark(); b += td.decode(value, { stream: true }); let i; while ((i = b.indexOf('\n')) >= 0) { const x = b.slice(0, i); b = b.slice(i + 1); let m = null; try { m = JSON.parse(x); } catch { /* 깨진 줄은 버려요 */ } if (m && !off) f(m); } }
      } catch { /* 아래에서 다시 이어요 */ } finally { clearTimeout(dog); if (!off) { f({ lost: 1 }); tm = setTimeout(go, 3000); } }
    }
    go(); return () => { off = true; clearTimeout(tm); if (c) c.abort(); };
  }
  function heard(m) {
    if (m && m.up) soon(60);                                        // PC가 새 결과를 막 올렸어요
    if (!m || !m.p) return; if (m.d !== loc.d) Object.assign(loc, { p: {}, b: {}, t: {} }); Object.assign(loc, { n: m.n, d: m.d, s: m.s });
    const K = Object.keys(m.p); for (const t of K) { loc.p[t] = +m.p[t]; loc.t[t] = m.n; if (m.b && m.b[t]) loc.b[t] = m.b[t]; } for (const f of ticks) try { f(K); } catch (e) { console.error(e); }
  }
  let turn = null;
  function follow(T) { const w = [...new Set(T)].filter(t => /^[A-Z][A-Z.]{0,7}$/.test(t)).slice(0, 110).join(','); if (w === want) return; want = w; clearTimeout(turn); turn = setTimeout(() => { hang(); again = 0; listen(); }, 350); }
  const newer = (t) => loc.p[t] > 0 && (!px || loc.d > px.d || (loc.d === px.d && loc.t[t] >= Date.parse(px.at) - 3000));      // 저장소로 온 값보다 새로운지

  // ── 받기
  async function pull(all) {
    if (busy || !on()) return;
    busy = true;
    try {
      const a = await sync().readFile('pc.json', 'pc'), b = all || near() || !px ? await sync().readFile('px.json', 'pc') : undefined;
      if (all || near() || !px) pxAt = Date.now();
      let ch = false;
      if (a && a.v === 1) { pc = a; ch = true; put(KEY_PC, { ...a, fills: (a.fills || []).slice(-20) }); if (dev && !dev.ok && (a.devs || []).some(d => d.id === dev.id)) { dev = { id: dev.id, ok: true }; put(KEY_DEV, dev); host.saveOrders(host.getOrders().filter(o => o.id !== dev.id)); } }
      if (b && b.p) { px = b; ch = true; }
      if (pc && pc.log && (!log || log.at !== pc.log)) { const c = await sync().readFile('log.json', 'pc'); if (c && c.v === 1) { log = c; ch = true; put(KEY_LOG, c); } }      // 하루에 한두 번만 바뀌어요
      fails = 0; seenAt = Date.now();
      if (ch) tell();
    } catch { fails++; } finally { busy = false; }
  }
  const wait = () => {                                              // 보낸 것이 있으면 자주, 장중이면 20초마다, 나머지는 천천히
    if (fails) return Math.min(5 * MIN, 5000 * 2 ** Math.min(fails, 6));
    const w = st().waiting || (host && host.getOrders().some(o => !o.pub && !acked(o.id)));
    return w && Date.now() - sentAt < 3 * MIN ? 3000 : near() ? 20e3 : 90e3;
  };
  function soon(ms) { clearTimeout(timer); timer = setTimeout(async () => { if (document.visibilityState === 'visible') await pull(); soon(wait()); }, ms); }
  setInterval(listen, 3000); document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') { again = 0; listen(); } else setTimeout(() => { if (document.visibilityState !== 'visible') hang(); }, 60e3); });
  let was = '';
  setInterval(() => { const s = st(), k = [s.alive, s.open, s.late, s.waiting].join(); if (was && k !== was) tell(); was = k; }, 5000);      // 시간이 흘러 바뀌는 것(장이 열림, PC가 꺼짐)

  window.CR_TRADE = {
    init(h) { host = h; myKey(); soon(300); document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible' && Date.now() - seenAt > 5000) soon(100); }); },
    st, doc, acked, send, halt, pair, forget, pull, follow, mins, canMin, mayMin: () => WIN && !!(pc && pc.link && pc.link.m), knock: () => { if (!(get(KEY_LOC) || {}).ok) put(KEY_LOC, null); again = 0; listen(); }, on: (f) => { subs.push(f); }, tick: (f) => { ticks.push(f); },
    item, holds: () => (pc && pc.hold) || [], known: () => !!(pc && pc.hold),      // known: PC가 잔고를 읽은 적이 있는지. 못 읽었을 때의 빈 목록과 정말 아무것도 없는 것을 가른다
    orders: () => (pc && pc.orders) || [], order: (id) => ((pc && pc.orders) || []).find(o => o.id === id) || null, fills: () => (pc && pc.fills) || [], log: () => (pc && log) || null,
    // 지금 가격. last보다 뒤의 거래일 것만 돌려줘요(아침에 종가가 들어온 뒤에는 그 종가가 앞서요)
    px: (t, last) => { if (newer(t) && loc.d > (last || '')) return { p: loc.p[t], at: new Date(loc.t[t]).toISOString(), s: loc.s, d: loc.d, now: loc.on }; const p = px && px.p && px.d > (last || '') ? px.p[t] : null; return p > 0 ? { p, at: px.at, s: px.s, d: px.d } : null; },
    // 아직 끝나지 않은 오늘 봉 [시가, 고가, 저가]. 종가 자리는 지금 가격이에요. 장이 열리기 전에는 없어요
    bar: (t, last) => { const f = (o) => o && o.b && o.b[t] && o.s !== 'pre' && o.d > (last || '') ? o.b[t] : null; return (newer(t) && f(loc)) || f(px); },
  };
})();
