/* =========================================================
 * sync.js — 차트 선·주문 계획·포트폴리오를 모든 기기(폰·아이패드·PC)와 아침 리포트가 함께 쓰게 맞춰요
 *
 *  - 저장 위치: 사용자의 '비공개' 깃허브 저장소(기본 이름 curve-sync)의 lines.json · portfolio.json · plans.json(주문 계획) · orders.json(서명한 주문, js/trade.js)
 *  - 기기마다 열쇠(깃허브 토큰)를 한 번 붙여 넣어 연결해요. 열쇠는 그 기기 브라우저에만 저장돼요.
 *  - 바꾸면 1.5초 뒤 저장소에 올리고, 페이지를 열거나 다시 볼 때·90초마다 받아 와요.
 *  - 두 기기가 동시에 바꾸면 선(id)·종목(ticker) 단위로 합쳐요. 같은 항목을 둘 다 바꿨으면 나중에 올린 쪽이 남아요.
 *  - 아침 리포트(scripts/sync_pull.py)가 같은 저장소를 받아 data/lines.json · data/portfolio.json으로 써요.
 * ========================================================= */
(function () {
  'use strict';
  const KEY_CFG = 'cr_sync_cfg_v1';
  const KEY_BASE = 'cr_sync_base_v1';
  const KEY_DIRTY = 'cr_sync_dirty_v1';
  const API = 'https://api.github.com';
  const FILES = { lines: 'lines.json', portfolio: 'portfolio.json', plans: 'plans.json', orders: 'orders.json' };
  const KINDS = ['lines', 'portfolio', 'plans', 'orders'];
  const NAME = { lines: '차트 선', portfolio: '포트폴리오', plans: '주문 계획', orders: '주문' };
  const each = (f) => Object.fromEntries(KINDS.map(k => [k, f(k)]));
  const PUSH_DELAY_MS = 1500;
  const PULL_MIN_GAP_MS = 15000;
  const PULL_INTERVAL_MS = 90000;
  const MAX_CONFLICT_RETRY = 4;

  const ls = {
    get(k, d) { try { const v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch { return d; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (_) {} },
    del(k) { try { localStorage.removeItem(k); } catch (_) {} },
  };

  let hooks = null; // { getLocal(kind), applyRemote(kind, data, why), onStatus(st), onEvent(type, info) }
  const ver = each(() => 0);
  const timers = {};
  const queues = each(() => Promise.resolve());
  const kindState = each(() => 'off');
  let lastError = '';
  let lastOkAt = null;
  let lastPullAt = 0;
  let started = false;

  // ---------- 설정 ----------
  function cfg() { return ls.get(KEY_CFG, null); }
  function isEnabled() { const c = cfg(); return !!(c && c.enabled && c.owner && c.repo && c.token); }
  function deviceLabel() {
    const ua = navigator.userAgent || '';
    if (/iPad|Macintosh/.test(ua) && 'ontouchend' in document) return 'iPad';
    if (/iPhone/.test(ua)) return 'iPhone';
    if (/Android/.test(ua)) return /Mobile/.test(ua) ? 'Android 폰' : 'Android 태블릿';
    if (/Windows/.test(ua)) return 'Windows PC';
    if (/Macintosh/.test(ua)) return 'Mac';
    return '기기';
  }
  function guessOwner() {
    const h = location.hostname || '';
    return /\.github\.io$/.test(h) ? h.split('.')[0] : '';
  }

  // ---------- 상태 알림 ----------
  function emitStatus() {
    let state = 'off';
    if (isEnabled()) {
      const vals = KINDS.map(k => kindState[k]);
      state = vals.includes('error') ? 'error' : vals.includes('syncing') ? 'syncing' : vals.includes('pending') ? 'pending' : 'ok';
    }
    const st = { state, error: lastError, lastOkAt, dirty: KINDS.filter(isDirty) };
    try { hooks?.onStatus?.(st); } catch (_) {}
    renderButton(st);
    return st;
  }
  function setKind(kind, s, err) {
    kindState[kind] = s;
    if (s === 'error') lastError = err || lastError;
    if (s === 'ok') { lastOkAt = Date.now(); if (KINDS.every(k => kindState[k] !== 'error')) lastError = ''; }
    emitStatus();
  }

  // ---------- base64 ↔ UTF-8 (한글 메모 안전) ----------
  function b64encode(str) {
    const bytes = new TextEncoder().encode(str);
    let bin = '';
    for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
    return btoa(bin);
  }
  function b64decode(b64) {
    const bin = atob(String(b64 || '').replace(/\s/g, ''));
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return new TextDecoder().decode(bytes);
  }

  // ---------- 깃허브 API ----------
  class SyncError extends Error {
    constructor(code, msg, httpStatus) { super(msg); this.code = code; this.httpStatus = httpStatus; }
  }
  const repoPath = (c) => `/repos/${encodeURIComponent(c.owner)}/${encodeURIComponent(c.repo)}`;

  async function gh(method, path, body, c) {
    c = c || cfg();
    let res;
    try {
      res = await fetch(API + path, {
        method,
        cache: 'no-store',
        headers: Object.assign({
          Accept: 'application/vnd.github+json',
          Authorization: `Bearer ${c.token}`,
          'X-GitHub-Api-Version': '2022-11-28',
        }, body ? { 'Content-Type': 'application/json' } : {}),
        body: body ? JSON.stringify(body) : undefined,
      });
    } catch (e) {
      throw new SyncError('network', '인터넷에 연결되지 않았어요', 0);
    }
    if (res.ok) return res.json();
    let detail = '';
    try { detail = (await res.json()).message || ''; } catch (_) {}
    if (res.status === 401) throw new SyncError('auth', '열쇠(토큰)가 맞지 않거나 만료됐어요', 401);
    if (res.status === 403 && /rate limit/i.test(detail)) throw new SyncError('rate', '깃허브 요청 한도에 걸렸어요. 잠시 뒤 다시 해요', 403);
    if (res.status === 403) throw new SyncError('forbidden', '열쇠에 이 저장소 쓰기 권한이 없어요 (Contents: Read and write)', 403);
    if (res.status === 404) throw new SyncError('notfound', '찾을 수 없어요', 404);
    if (res.status === 409 || (res.status === 422 && /sha/i.test(detail))) throw new SyncError('conflict', '다른 기기가 먼저 바꿨어요', res.status);
    throw new SyncError('http', `깃허브 응답 오류(${res.status})${detail ? ' · ' + detail : ''}`, res.status);
  }

  function wrap(kind, data) {
    const head = { version: 2, updated_at: new Date().toISOString(), updated_by: deviceLabel() };
    if (kind === 'plans' || kind === 'orders') return Object.assign(head, { version: 1, [kind]: Array.isArray(data) ? data : [] });
    return kind === 'lines'
      ? Object.assign(head, { lines: Array.isArray(data) ? data : [] })
      : Object.assign(head, { holdings: (data && Array.isArray(data.holdings)) ? data.holdings : [] });
  }
  function unwrap(kind, j) {
    if (kind === 'lines') return Array.isArray(j?.lines) ? j.lines : [];
    if (kind === 'plans' || kind === 'orders') return Array.isArray(j?.[kind]) ? j[kind] : [];
    return { holdings: Array.isArray(j?.holdings) ? j.holdings : [] };
  }

  async function getFile(kind, c) {
    c = c || cfg();
    try {
      const j = await gh('GET', `${repoPath(c)}/contents/${FILES[kind]}`, null, c);
      return { exists: true, sha: j.sha, data: unwrap(kind, JSON.parse(b64decode(j.content))) };
    } catch (e) {
      if (e.code === 'notfound') return { exists: false, sha: null, data: null };
      throw e;
    }
  }
  async function putFile(kind, data, sha, c) {
    c = c || cfg();
    const body = {
      message: `sync: ${NAME[kind]} · ${deviceLabel()}`,
      content: b64encode(JSON.stringify(wrap(kind, data), null, 2) + '\n'),
    };
    if (sha) body.sha = sha;
    const j = await gh('PUT', `${repoPath(c)}/contents/${FILES[kind]}`, body, c);
    return j.content.sha;
  }

  // ---------- 합치기 (마지막으로 맞춘 상태 base 기준 3-way) ----------
  function stable(o) {
    if (Array.isArray(o)) return '[' + o.map(stable).join(',') + ']';
    if (o && typeof o === 'object') {
      return '{' + Object.keys(o).sort().filter(k => o[k] !== undefined).map(k => JSON.stringify(k) + ':' + stable(o[k])).join(',') + '}';
    }
    return JSON.stringify(o === undefined ? null : o);
  }
  const same = (a, b) => stable(a) === stable(b);

  function keyed(list, keyOf) {
    const m = new Map(), seen = {};
    (list || []).forEach(x => {
      const k0 = keyOf(x);
      seen[k0] = (seen[k0] || 0) + 1;
      m.set(seen[k0] > 1 ? `${k0}#${seen[k0]}` : k0, x);
    });
    return m;
  }
  function mergeList(base, local, remote, keyOf) {
    const bm = keyed(base, keyOf), lm = keyed(local, keyOf), rm = keyed(remote, keyOf);
    const out = new Map(rm);
    for (const k of bm.keys()) if (!lm.has(k)) out.delete(k);                                   // 이 기기에서 지운 것
    for (const [k, x] of lm) if (!bm.has(k) || !same(bm.get(k), x)) out.set(k, x);             // 이 기기에서 더하거나 바꾼 것
    const res = [], used = new Set();
    for (const k of rm.keys()) if (out.has(k)) { res.push(out.get(k)); used.add(k); }          // 저장소 순서 유지
    for (const k of lm.keys()) if (out.has(k) && !used.has(k)) { res.push(out.get(k)); used.add(k); }
    return res;
  }
  const lineKey = (l) => (l && l.id) ? String(l.id) : stable(l);
  const holdKey = (h) => String(h?.ticker || stable(h));
  function mergeKind(kind, base, local, remote) {
    // 주문은 종목마다 한 장이라, 두 기기가 같은 종목을 고쳤으면 나중에 서명한 쪽을 남겨요
    if (kind === 'orders') { const rm = keyed(remote, lineKey), lm = keyed(local, lineKey); return mergeList(base, local, remote, lineKey).map(x => { const k = lineKey(x), a = lm.get(k), b = rm.get(k); return a && b ? (String(b.at) > String(a.at) ? b : a) : x; }); }
    if (kind === 'lines' || kind === 'plans') return mergeList(base, local, remote, lineKey);
    return { holdings: mergeList(base?.holdings, local?.holdings, remote?.holdings, holdKey) };
  }

  // ---------- 기준 상태(base)·변경 표시(dirty) ----------
  function baseOf(kind) { return (ls.get(KEY_BASE, {}) || {})[kind] || null; }
  function setBase(kind, sha, data) { const b = ls.get(KEY_BASE, {}) || {}; b[kind] = { sha, data }; ls.set(KEY_BASE, b); }
  function isDirty(kind) { return !!(ls.get(KEY_DIRTY, {}) || {})[kind]; }
  function setDirty(kind, v) { const d = ls.get(KEY_DIRTY, {}) || {}; d[kind] = !!v; ls.set(KEY_DIRTY, d); }

  const local = (kind) => JSON.parse(JSON.stringify(hooks.getLocal(kind)));
  function apply(kind, data, why) { try { hooks.applyRemote(kind, JSON.parse(JSON.stringify(data)), why); } catch (e) { console.error(e); } }

  // ---------- 한 종류 맞추기 (한 번에 하나씩 줄 세움) ----------
  async function syncOnce(kind) {
    const remote = await getFile(kind);
    const loc = local(kind);
    const base = baseOf(kind);
    const v = ver[kind];

    if (!remote.exists) {                                   // 저장소에 아직 없음 → 이 기기 것을 처음으로 올림
      if ((kind === 'plans' || kind === 'orders') && !loc.length && !base) { if (ver[kind] === v) setDirty(kind, false); return 'same'; } // 세운 계획이 없으면 빈 파일을 만들지 않아요
      const sha = await putFile(kind, loc, null);
      setBase(kind, sha, loc);
      if (ver[kind] === v) setDirty(kind, false);
      return 'seeded';
    }
    if (!base) {                                            // 이 기기는 처음 → 저장소 것을 받음
      if (!same(loc, remote.data)) apply(kind, remote.data, 'pulled');
      setBase(kind, remote.sha, remote.data);
      setDirty(kind, false);
      return 'pulled';
    }
    if (isDirty(kind)) {                                    // 이 기기에서 바꾼 게 있음 → 합쳐서 올림
      const merged = mergeKind(kind, base.data, loc, remote.data);
      const gotRemote = !same(merged, loc);
      if (gotRemote) apply(kind, merged, 'merged');
      setBase(kind, remote.sha, remote.data);               // 받아 온 저장소 상태를 기준으로
      if (same(merged, remote.data)) { if (ver[kind] === v) setDirty(kind, false); return 'same'; }
      const sha = await putFile(kind, merged, remote.sha);  // 그 사이 다른 기기가 올렸으면 conflict → 다시
      setBase(kind, sha, merged);
      if (ver[kind] === v) setDirty(kind, false);
      return gotRemote ? 'merged' : 'pushed';
    }
    if (!same(loc, remote.data)) {                          // 바꾼 게 없음 → 저장소 것을 그대로 받음
      apply(kind, remote.data, 'pulled');
      setBase(kind, remote.sha, remote.data);
      return 'pulled';
    }
    setBase(kind, remote.sha, remote.data);
    return 'same';
  }

  function runSync(kind) {
    const job = async () => {
      if (!isEnabled() || !hooks) return 'off';
      setKind(kind, 'syncing');
      for (let attempt = 0; ; attempt++) {
        try {
          const r = await syncOnce(kind);
          setKind(kind, isDirty(kind) ? 'pending' : 'ok');
          if (r === 'pulled' || r === 'merged') hooks?.onEvent?.('received', { kind });
          if (r === 'pushed' || r === 'merged' || r === 'seeded') hooks?.onEvent?.('sent', { kind });
          if (isDirty(kind)) schedulePush(kind, 300);      // 올리는 동안 또 바뀐 것
          return r;
        } catch (e) {
          if (e.code === 'conflict' && attempt < MAX_CONFLICT_RETRY) continue;
          setKind(kind, 'error', e.message);
          hooks?.onEvent?.('error', { kind, message: e.message, code: e.code });
          return 'error';
        }
      }
    };
    const p = queues[kind].then(job, job);
    queues[kind] = p.catch(() => {});
    return p;
  }

  function schedulePush(kind, delay) {
    clearTimeout(timers[kind]);
    timers[kind] = setTimeout(() => { timers[kind] = null; runSync(kind); }, delay ?? PUSH_DELAY_MS);
  }

  /** 이 기기에서 선·포트폴리오를 저장할 때마다 부름 */
  function notifyLocalChange(kind, delay) {
    if (!isEnabled()) return;
    ver[kind]++;
    setDirty(kind, true);
    setKind(kind, 'pending');
    schedulePush(kind, delay);
  }

  // 저장소의 다른 가지에 있는 파일 읽기(PC 주문 프로그램이 올린 결과). 바뀌지 않았으면 undefined, 없으면 null
  const tags = {};
  async function readFile(name, ref) {
    const c = cfg(), k = `${c.owner}/${c.repo}/${ref}/${name}`;
    let res;
    try {
      res = await fetch(`${API}${repoPath(c)}/contents/${name}?ref=${encodeURIComponent(ref)}`, { cache: 'no-store', headers: Object.assign({ Accept: 'application/vnd.github.raw+json', Authorization: `Bearer ${c.token}`, 'X-GitHub-Api-Version': '2022-11-28' }, tags[k] ? { 'If-None-Match': tags[k] } : {}) });
    } catch (_) { throw new SyncError('network', '인터넷에 연결되지 않았어요', 0); }
    if (res.status === 304) return undefined;
    if (res.status === 404) return null;
    if (!res.ok) throw new SyncError('http', `깃허브 응답 오류(${res.status})`, res.status);
    const j = JSON.parse(await res.text()), t = res.headers.get('etag');
    if (t) tags[k] = t;
    return j;
  }

  function flushPending() {
    KINDS.forEach(k => { if (timers[k]) { clearTimeout(timers[k]); timers[k] = null; runSync(k); } });
  }

  async function syncAll() {
    if (!isEnabled()) return;
    lastPullAt = Date.now();
    await Promise.all(KINDS.map(runSync));
  }

  // ---------- 연결 ----------
  async function testRepo(c) {
    let j;
    try { j = await gh('GET', repoPath(c), null, c); } catch (e) {
      if (e.code === 'notfound') throw new SyncError('notfound', `저장소 ${c.owner}/${c.repo}를 못 찾았어요. 이름과 열쇠의 저장소 선택을 확인해 주세요`, 404);
      throw e;
    }
    if (j.private === false) throw new SyncError('public', '공개 저장소라 포트폴리오가 다른 사람에게 보일 수 있어요. 저장소를 비공개(Private)로 바꾼 뒤 다시 연결해 주세요', 0);
    return j;
  }

  /** 1단계: 열쇠·저장소 확인 + 저장소에 이미 있는지 살펴봄 */
  async function inspect(c) {
    await testRepo(c);
    const [rl, rp, rn, ro] = await Promise.all(KINDS.map(k => getFile(k, c)));
    return {
      remote: { lines: rl, portfolio: rp, plans: rn, orders: ro },
      cloudLines: rl.exists ? rl.data.length : null,
      cloudHoldings: rp.exists ? rp.data.holdings.length : null,
      localLines: (hooks.getLocal('lines') || []).length,
      localHoldings: ((hooks.getLocal('portfolio') || {}).holdings || []).length,
    };
  }

  /** 2단계: mode = 'cloud'(저장소 것으로 바꾸기) | 'merge'(이 기기 것도 합치기) */
  async function connect(c, mode, inspected) {
    const conf = { owner: c.owner.trim(), repo: c.repo.trim(), token: c.token.trim(), enabled: true, connected_at: new Date().toISOString() };
    const info = inspected || await inspect(conf);
    ls.set(KEY_CFG, conf);
    ls.del(KEY_BASE);
    ls.del(KEY_DIRTY);
    for (const kind of KINDS) {
      const r = info.remote[kind];
      // 저장소에 없으면 기준 없이 두면 처음 맞출 때 이 기기 것을 올려요.
      // 'cloud'는 기준 없이 두면 저장소 것을 그대로 받아요.
      // 'merge'는 '기본 상태'(앱이 처음 넣어 주는 기본 선)를 기준으로 해서, 이 기기에서 사람이 더하거나 바꾼 것만 합쳐요.
      //  → 새 기기에 자동으로 들어간 기본 선이 다른 기기에서 지운 걸 되살리지 않아요.
      if (r.exists && mode === 'merge') {
        const def = hooks.getDefaults ? hooks.getDefaults(kind) : null;
        setBase(kind, r.sha, def || (kind === 'portfolio' ? { holdings: [] } : []));
        setDirty(kind, true);
      }
    }
    start();
    await syncAll();
    return emitStatus();
  }

  function disconnect() {
    KINDS.forEach(k => { clearTimeout(timers[k]); timers[k] = null; kindState[k] = 'off'; });
    ls.del(KEY_CFG); ls.del(KEY_BASE); ls.del(KEY_DIRTY);
    lastError = '';
    emitStatus();
  }

  // ---------- 시작·자동 받아오기 ----------
  function start() {
    if (started) { emitStatus(); return; }
    started = true;
    document.addEventListener('visibilitychange', () => {
      if (!isEnabled()) return;
      if (document.visibilityState === 'hidden') { flushPending(); return; }
      if (Date.now() - lastPullAt > PULL_MIN_GAP_MS) syncAll();
    });
    window.addEventListener('online', () => { if (isEnabled()) syncAll(); });
    window.addEventListener('pagehide', flushPending);
    setInterval(() => { if (isEnabled() && document.visibilityState === 'visible') syncAll(); }, PULL_INTERVAL_MS);
    emitStatus();
  }

  function init(h) {
    hooks = h;
    start();
    if (isEnabled()) syncAll();
    else emitStatus();
  }

  // ---------- 화면: 상단 버튼 + 설정 창 ----------
  const fmtTime = (t) => { if (!t) return ''; const d = new Date(t); return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`; };
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));

  function renderButton(st) {
    const b = document.getElementById('btnSync');
    if (!b) return;
    const label = { off: '동기화 꺼짐', ok: '동기화됨', pending: '저장 대기', syncing: '동기화 중', error: '동기화 오류' }[st.state] || '동기화';
    b.dataset.state = st.state;
    b.innerHTML = `<span class="sync-dot"></span><span class="sync-label">${label}</span>`;
    b.title = st.state === 'error' ? `동기화 오류: ${st.error}` : st.state === 'off' ? '폰·아이패드·PC·아침 리포트가 같은 선과 포트폴리오를 쓰게 연결해요' : `마지막 동기화 ${fmtTime(st.lastOkAt)}`;
  }

  function openDialog() {
    const dlg = document.getElementById('syncDlg');
    if (!dlg) return;
    const c = cfg();
    const st = emitStatus();
    const body = isEnabled() ? `
      <h3>기기 간 동기화 · 켜짐</h3>
      <p class="muted small">저장소 <b>${esc(c.owner)}/${esc(c.repo)}</b> (비공개) · 이 기기: ${esc(deviceLabel())}</p>
      <p class="small">${st.state === 'error' ? `<span class="down">오류: ${esc(st.error)}</span>` : `마지막 동기화 ${fmtTime(st.lastOkAt) || '-'}`}${st.dirty.length ? ` · 아직 못 올린 것: ${st.dirty.map(k => NAME[k]).join(', ')}` : ''}</p>
      <p class="muted small">선을 긋거나 옮기거나 지우면, 주문 계획이나 포트폴리오를 고치면 1.5초 뒤 저장소에 올라가요. 다른 기기는 페이지를 다시 볼 때·90초마다 받아 와요. 아침 리포트도 이 저장소를 읽어요.</p>
      <div class="dlg-btns">
        <button type="button" class="btn danger" id="syncOff" style="margin-right:auto">이 기기 연결 끊기</button>
        <button type="button" class="btn" id="syncClose">닫기</button>
        <button type="button" class="btn primary" id="syncNow">지금 동기화</button>
      </div>` : `
      <h3>기기 간 동기화 켜기</h3>
      <p class="muted small">폰·아이패드·PC와 아침 리포트가 같은 차트 선과 포트폴리오를 쓰게 해요. 비공개 깃허브 저장소에 저장하고, 열쇠는 이 기기에만 저장돼요.</p>
      <div class="field"><label>깃허브 아이디<input id="syncOwner" type="text" autocomplete="off" autocapitalize="off" spellcheck="false" value="${esc(c?.owner || guessOwner())}"></label></div>
      <div class="field"><label>비공개 저장소 이름<input id="syncRepo" type="text" autocomplete="off" autocapitalize="off" spellcheck="false" value="${esc(c?.repo || 'curve-sync')}"></label></div>
      <div class="field"><label>열쇠 (Fine-grained 토큰 · github_pat_로 시작)<input id="syncToken" type="password" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="github_pat_..."></label></div>
      <p id="syncMsg" class="small"></p>
      <div id="syncChoice" style="display:none"></div>
      <div class="dlg-btns" id="syncBtns">
        <button type="button" class="btn" id="syncClose">닫기</button>
        <button type="button" class="btn primary" id="syncTest">연결</button>
      </div>`;
    dlg.innerHTML = `<form method="dialog" class="sync-form">${body}</form>`;
    const $ = (id) => dlg.querySelector('#' + id);
    $('syncClose')?.addEventListener('click', () => dlg.close());
    $('syncNow')?.addEventListener('click', async () => { await syncAll(); openDialog(); });
    $('syncOff')?.addEventListener('click', () => {
      if (!confirm('이 기기의 동기화 연결을 끊을까요? (이 기기에 있는 선·포트폴리오는 그대로 남고, 저장소도 그대로예요)')) return;
      disconnect(); dlg.close();
    });
    $('syncTest')?.addEventListener('click', async () => {
      const conf = { owner: $('syncOwner').value.trim(), repo: $('syncRepo').value.trim(), token: $('syncToken').value.trim() };
      const msg = $('syncMsg');
      if (!conf.owner || !conf.repo || !conf.token) { msg.innerHTML = '<span class="down">세 칸을 모두 채워 주세요</span>'; return; }
      msg.textContent = '확인하는 중…';
      let info;
      try { info = await inspect(conf); } catch (e) { msg.innerHTML = `<span class="down">${esc(e.message)}</span>`; return; }
      const hasCloud = info.cloudLines !== null || info.cloudHoldings !== null;
      if (!hasCloud) {
        msg.textContent = `저장소가 비어 있어요. 이 기기의 선 ${info.localLines}개 · 포트폴리오 ${info.localHoldings}종목을 처음으로 올려요…`;
        try { await connect(conf, 'cloud', info); msg.textContent = '연결됐어요. 다른 기기에서도 같은 열쇠로 연결해 주세요.'; setTimeout(() => dlg.close(), 1400); }
        catch (e) { msg.innerHTML = `<span class="down">${esc(e.message)}</span>`; }
        return;
      }
      msg.innerHTML = `저장소에 <b>선 ${info.cloudLines ?? 0}개 · 포트폴리오 ${info.cloudHoldings ?? 0}종목</b>이 있어요. 이 기기에는 선 ${info.localLines}개 · ${info.localHoldings}종목이 있어요.`;
      const ch = $('syncChoice');
      ch.style.display = '';
      ch.innerHTML = `
        <button type="button" class="btn primary" id="syncUseCloud" style="width:100%;margin:6px 0">저장소 것으로 바꾸기 (추천)</button>
        <p class="muted small" style="margin:0 0 8px">이 기기의 선·포트폴리오를 저장소 것과 똑같이 맞춰요. 다른 기기에서 지운 선이 되살아나지 않아요.</p>
        <button type="button" class="btn" id="syncMerge" style="width:100%;margin:6px 0">이 기기 것도 합치기</button>
        <p class="muted small" style="margin:0">이 기기에만 있는 선·종목을 저장소에 더해요. 다른 기기에서 일부러 지운 선이 다시 생길 수 있어요.</p>`;
      $('syncBtns').style.display = 'none';
      const go = async (mode) => {
        ch.innerHTML = '<p class="small">맞추는 중…</p>';
        try { await connect(conf, mode, info); msg.textContent = '연결됐어요.'; setTimeout(() => dlg.close(), 1000); }
        catch (e) { msg.innerHTML = `<span class="down">${esc(e.message)}</span>`; $('syncBtns').style.display = ''; }
      };
      $('syncUseCloud').addEventListener('click', () => go('cloud'));
      $('syncMerge').addEventListener('click', () => go('merge'));
    });
    if (!dlg.open) dlg.showModal();
  }

  document.addEventListener('DOMContentLoaded', () => {
    document.getElementById('btnSync')?.addEventListener('click', openDialog);
    emitStatus();
  });

  window.CR_SYNC = {
    init, isEnabled, notifyLocalChange, syncAll, connect, inspect, disconnect, openDialog, readFile, deviceLabel,
    status: emitStatus, config: () => { const c = cfg(); return c ? { owner: c.owner, repo: c.repo } : null; },
    _test: { mergeKind, mergeList, same, b64encode, b64decode },
  };
})();
