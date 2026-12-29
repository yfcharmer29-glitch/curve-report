/* =========================================================
 * trade.js — 이 페이지에서 낸 주문을 내 PC의 '토스 매매' 프로그램에 전하고, 체결과 보유 종목을 받아 와요
 *
 *  - 이 페이지는 토스 키를 모르고, 토스에 직접 주문하지 않아요. 비공개 저장소에 서명한 주문을 넣으면 PC 프로그램이 읽어 가요.
 *  - 기기마다 자기 열쇠(ECDSA)를 만들어 써요. 개인 열쇠는 브라우저 밖으로 꺼낼 수 없게 만들고, PC에는 공개 열쇠만 한 번 등록해요(연결 코드).
 *  - 주문은 종목마다 한 장이에요. 고치면 그 종목의 주문 전체를 새로 써서 서명해요. PC는 서명이 맞고 더 새로운 것만 받아요.
 *  - PC가 올리는 것: pc.json(상태, 보유 종목, 주문, 체결), px.json(지금 가격), log.json(지난 수익률과 끝난 매매). 수량과 금액은 들어 있지 않아요.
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
      sync: on(), seen: !!pc, alive: age < (near() ? 4 : 25) * MIN, at: pc ? pc.at : '', paired: mine, waiting: !!(dev && !mine && dev.asked && n - dev.asked < 10 * MIN), mode: pc ? pc.mode : 'sim', live: !!(pc && pc.mode === 'live'), ready: !pc || pc.ready !== false, pause: !!(pc && pc.pause), err: (pc && pc.err) || '',
      ses: s || null, open: !!s && n >= Date.parse(s.open) && n < Date.parse(s.close), late: !!s && n >= Date.parse(s.last) && n < Date.parse(s.close), rule: pc ? pc.rule : 0, stock: pc ? pc.stock : null, room: pc ? pc.room : null, notes: (pc && pc.notes) || [], devs: (pc && pc.devs) || [],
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
  function drop(it) { host.saveOrders([...host.getOrders().filter(o => o.id !== it.id), it]); sentAt = Date.now(); soon(1500); }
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
  let was = '';
  setInterval(() => { const s = st(), k = [s.alive, s.open, s.late, s.waiting].join(); if (was && k !== was) tell(); was = k; }, 5000);      // 시간이 흘러 바뀌는 것(장이 열림, PC가 꺼짐)

  window.CR_TRADE = {
    init(h) { host = h; myKey(); soon(300); document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible' && Date.now() - seenAt > 5000) soon(100); }); },
    st, doc, acked, send, halt, pair, forget, pull, on: (f) => { subs.push(f); },
    item, holds: () => (pc && pc.hold) || [], orders: () => (pc && pc.orders) || [], order: (id) => ((pc && pc.orders) || []).find(o => o.id === id) || null, fills: () => (pc && pc.fills) || [], log: () => (pc && log) || null,
    // 지금 가격. last보다 뒤의 거래일 것만 돌려줘요(아침에 종가가 들어온 뒤에는 그 종가가 앞서요)
    px: (t, last) => { const p = px && px.p && px.d > (last || '') ? px.p[t] : null; return p > 0 ? { p, at: px.at, s: px.s, d: px.d } : null; },
  };
})();
