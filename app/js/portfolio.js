/* =========================================================
 * portfolio.js — [내 포트폴리오]
 *   세 덩어리만 보여 줘요: 계좌 수익률, 들고 있는 종목, 끝난 매매의 성적.
 *   사고팔기와 선 긋기는 차트 작업대에서 해요. 종목을 누르면 그 차트가 열려요.
 *
 *   보유 종목과 지난 매매는 PC의 '토스 매매' 프로그램이 토스에서 읽어 온 것이에요(js/trade.js). 수량과 금액은 받지 않아요.
 *   손절선은 PC가 지키는 것, 작업대에 그어 둔 것, 예전에 직접 적은 것 차례로 찾아 써요.
 *   산 까닭(note)은 작업대의 주문 계획과 같은 곳(plans)에 저장돼서 기기끼리 맞춰져요.
 * ========================================================= */
(function () {
  'use strict';
  const S = window.CR_SAMPLE, KEY = 'cr_pf_ui_v1', $ = (s, r) => r.querySelector(s);
  const V = Object.assign({ span: '', sim: false, all: false }, (() => { try { return JSON.parse(localStorage.getItem(KEY)); } catch { return null; } })()), keep = () => { try { localStorage.setItem(KEY, JSON.stringify(V)); } catch { /* 막힌 곳 */ } };
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const flat = (x) => Math.abs(x) < 5e-4, num1 = (x, d = 1) => (x < 0 && !flat(x) ? '−' : '') + Math.abs(100 * x).toFixed(d), pct = (x, d = 1) => (x > 0 && !flat(x) ? '+' : '') + num1(x, d) + '%', tone = (x) => (flat(x) ? '' : x > 0 ? 'up' : 'down');
  const share = (x) => { const v = 100 * x; return (v > 0 && v < 9.95 ? v.toFixed(1) : Math.round(v)) + '%'; }, md = (d) => `${+d.slice(5, 7)}/${+d.slice(8, 10)}`, ymd = (d) => `${d.slice(2, 4)}.${+d.slice(5, 7)}.${+d.slice(8, 10)}`, hm = (t) => { const d = new Date(t); return String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0'); };
  const gapDays = (a, b) => Math.max(0, Math.round((Date.parse(b) - Date.parse(a)) / 864e5)), today = () => new Date(Date.now() + 9 * 36e5).toISOString().slice(0, 10);
  const price = (r, v) => (v == null ? '' : r.kr ? Math.round(v).toLocaleString('ko-KR') + '원' : v.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
  // 로고. 차트 작업대와 같은 그림을 써요
  const cell = new Map(typeof LOGO === 'undefined' ? [] : LOGO.t.map((t, k) => [t, k]));
  const mark = (t, n) => { const k = cell.get(t); return k == null ? `<i class="pf-lo" aria-hidden="true">${esc(String(/^\d/.test(t) ? n || t : t).slice(0, 1))}</i>` : `<i class="pf-lo sp" aria-hidden="true" style="background-size:${100 * LOGO.cols}% auto;background-position:${100 * (k % LOGO.cols) / (LOGO.cols - 1)}% ${100 * Math.floor(k / LOGO.cols) / (LOGO.rows - 1)}%"></i>`; };

  // ── 자료 모으기 ─────────────────────────────────────────
  const line = (o, cal) => { const q = (p) => (p ? [ENG.idx(p.time, cal), +p.price] : null), a = q(o.p1); return a && a[1] > 0 ? ENG.val({ a, b: q(o.p2) }, cal.length) : null; };
  function gather(state, own) {                                    // own: 모의 계좌를 보고 있어도 토스 계좌로
    const T = window.CR_TRADE, F = window.CR_FRESH, X = T ? T.st() : { sync: false, seen: false }, H = T ? T.holds() : [], fills = T ? T.fills() : [], L = T ? T.log() : null, cal = (F && F.days()) || [], asof = (F && F.asof) || '';
    const plans = state.plans || [], hand = (state.portfolio && Array.isArray(state.portfolio.holdings) ? state.portfolio.holdings : []).map((h, i) => ({ ...h, i })), byHand = new Map(hand.map(h => [String(h.ticker).replace(/\.US$/, ''), h]));
    const canSim = X.mode === 'sim' && (H.some(h => h.sim) || fills.some(f => f.sim)), sim = !own && canSim && V.sim, real = H.filter(h => !h.sim), have = new Set(real.map(h => h.t));
    const over = (o, from) => !!(L && L.trips && o.since) && L.trips.some(x => x.t === o.ticker && o.since >= x.a && o.since <= x.z && (!from || x.a >= from));      // 이미 끝난 매매의 메모
    const note = (t, from) => { const n = plans.filter(o => o.kind === 'note' && o.ticker === t && (!from || !o.since || o.since >= from) && !over(o, from)).sort((a, b) => (a.updated_at < b.updated_at ? 1 : -1))[0]; return n ? n.memo : null; };
    function row(t, h, m) {
      const tail = L && L.tail && L.tail[t], known = !!(F && F.has(t)), B = known ? (S.BARS[t] || []).map(b => ({ d: b.time, c: b.close })) : tail ? tail.d.map((d, k) => ({ d, c: tail.c[k] })) : [], kr = !!(h && h.kr), n = B.length, last = n ? B[n - 1] : null, q = T && !kr ? T.px(t, last ? last.d : asof) : null;
      const fresh = kr ? h.last > 0 && last && Math.abs(h.last / last.c - 1) > 1e-6 : !!q, now = kr ? h.last || (last && last.c) : q ? q.p : last ? last.c : null, prev = fresh ? last && last.c : n > 1 ? B[n - 2].c : null;
      const avg = +(h ? h.avg : m && m.avg_price) || null, since = (h && h.d) || (h && !h.sim && L && L.open && L.open[t]) || (m && String(m.bought_at || m.buy_date || '').slice(0, 10)) || '';
      const r = { t, kr, sim: !!(h && h.sim), n: (known && F.name(t)) || (h && h.n) || t, avg, w: h && h.w > 0 ? h.w : null, now, prev, live: fresh, day0: q ? q.d : fresh ? today() : '', since, B, known, mine: h ? -1 : m.i, g: avg && now ? now / avg - 1 : null, day: prev && now ? now / prev - 1 : null };
      const n0 = note(t, since); r.memo = n0 != null ? n0 : (m && m.memo && !/^토스증권 자동/.test(m.memo) ? m.memo : '');
      const o = plans.find(p => p.kind === 'stop' && p.ticker === t), drawn = o && cal.length ? line(o, cal) : null;
      if (h && h.guard) { const p = Math.max(h.stop || 0, h.hard || 0); r.stop = p || null; r.auto = true; r.hard = !!p && p === h.hard && !(h.stop > h.hard); } else if (drawn) r.stop = drawn; else if (m && +m.stop_loss > 0 && !sim) r.stop = +m.stop_loss;
      r.state = h && h.exit ? (h.half ? '절반 팔림, 나머지는 종가에' : '파는 중') : h && h.lock ? '분할 확인 필요' : h && h.off ? '자동 손절 안 걸림' : '';
      if (r.stop && now && r.stop >= now) r.state = r.state || '손절선 아래';
      r.off = !!h && !kr && !h.guard && !h.exit && (!!h.sim || !!X.live) && !(!T.acked(t) && (T.doc(t) || {}).guard);                              // 자동 손절이 꺼진 종목: 손절선이 있어도 PC가 팔지 않아요
      return r;
    }
    const rows = sim ? H.filter(h => h.sim).map(h => row(h.t, h, null)) : [...real.map(h => row(h.t, h, byHand.get(h.t))), ...hand.filter(h => !have.has(String(h.ticker).replace(/\.US$/, ''))).map(h => row(String(h.ticker).replace(/\.US$/, ''), null, h))];
    rows.sort((a, b) => (b.w || 0) - (a.w || 0) || (b.g || 0) - (a.g || 0));
    // 하루 움직임. 지금 가격이 들어온 종목이 있으면 그것만 더해요(이미 지난 거래일의 움직임을 다시 세지 않게)
    const live = rows.some(r => r.live), stock = rows.reduce((a, r) => a + (r.w || 0), 0), pl = rows.reduce((a, r) => a + (r.w && r.prev && (r.live || !live) ? r.w * (1 - r.prev / r.now) : 0), 0), some = rows.some(r => r.w), now = rows.reduce((a, r) => (r.live && r.day0 > a ? r.day0 : a), '');
    return { T, F, X, L, cal, asof, sim, canSim, rows, stock, some, live, now, dayR: some ? pl / (1 - pl) : null, room: cal.length ? cal[cal.length - 1].r : null, fills, need: [...new Set(['NDX', 'SPY', 'QQQ', ...rows.filter(r => !r.kr).map(r => r.t), ...(fills.filter(f => f.sim).map(f => f.t))])] };
  }

  // ── 수익률 곡선 ────────────────────────────────────────
  // 모의: 체결 기록에서 날마다의 값을 다시 세요. 실제: PC가 토스 기록으로 센 것(log.json)을 써요. 오늘 몫은 지금 가격으로 이어요
  function curve(D) {
    let d = [], v = [];
    if (D.sim) {
      const f = D.fills.filter(x => x.sim).sort((a, b) => (a.at < b.at ? -1 : 1)); if (!f.length) return null;
      const days = D.cal.map(x => x.d).filter(x => x >= f[0].d), at = (t) => new Map((S.BARS[t] || []).map(b => [b.time, b.close])), C = {}, P = {}; let k = 0, won = 0;
      const all = [...days, ...(days.length && D.live && D.now > days[days.length - 1] ? ['now'] : [])]; if (!all.length || all[0] === 'now') return null;
      d = [D.cal[Math.max(0, D.cal.findIndex(x => x.d === days[0]) - 1)].d]; v = [1];
      for (const x of all) {
        for (; k < f.length && (x === 'now' || f[k].d <= x); k++) { const z = f[k], p = P[z.t] = P[z.t] || { u: 0, c: 0 }; if (z.k === 'buy') { p.u += (z.w || 0) / z.p; p.c += z.w || 0; } else { const s = z.part || 1; won += s * (p.u * z.p - p.c); p.u *= 1 - s; p.c *= 1 - s; } }
        let e = 1 + won; for (const t in P) if (P[t].u > 1e-12) { const m = C[t] = C[t] || at(t), r = D.rows.find(q => q.t === t); P[t].p = (x === 'now' ? r && r.now : m.get(x)) || P[t].p || P[t].c / P[t].u; e += P[t].u * P[t].p - P[t].c; }
        d.push(x); v.push(e);
      }
    } else {
      if (!D.L || !D.L.d) return null;
      let a = 1; const s = D.L.s > 0 ? D.L.s : 0; d = D.L.d.slice(s); v = D.L.r.slice(s).map((r, i) => (a *= i ? 1 + r / 100 : 1));                // s: 계좌가 비어 있던 때의 마지막 날. 그 뒤부터 세요
      if (D.live && D.dayR != null && D.now > d[d.length - 1] && d[d.length - 1] >= D.asof) { d.push('now'); v.push(a * (1 + D.dayR)); }      // 장이 끝나고 PC가 그날 몫을 이미 셌으면 더하지 않아요
      if (d.length < 2) return null;
    }
    const sp = new Map(D.cal.map(x => [x.d, x.p])), nd = new Map((S.BARS.NDX || []).map(b => [b.time, b.close])), last = d.filter(x => x !== 'now').pop();
    // 지수의 오늘 값은 지수 ETF의 지금 가격으로 이어요. 아침에 종가가 들어오기 전까지는 방금 끝난 날도 그렇게 채워요
    const track = (m, etf) => { const r = S.BARS[etf] || [], q = D.T && D.T.px(etf, D.asof), k = r.length && q ? q.p / r[r.length - 1].close : null; let p = null; return d.map(x => { const y = m.get(x); if (y != null) return p = y; return k && p != null && (x === 'now' ? q.d > last : x === q.d) ? p * k : p; }); };
    return { d, me: v, sp: track(sp, 'SPY'), nd: track(nd, 'QQQ') };
  }
  const SPAN = [['1개월', 21], ['3개월', 63], ['1년', 252], ['전체', 1e9]];
  function cut(c, n) { const k = Math.max(0, c.d.length - 1 - n), f = (a) => { const b = a[k]; return b ? a.slice(k).map(x => (x == null ? null : x / b - 1)) : null; }; return { d: c.d.slice(k), me: f(c.me), sp: f(c.sp), nd: f(c.nd) }; }

  function chart(c, W) {
    const phone = W < 560, H = phone ? 210 : 270, L = 0, R = phone ? 7 : 104, T = 14, Bm = 24, n = c.d.length, all = [c.me, c.sp, c.nd].filter(Boolean).flat().filter(x => x != null); let lo = Math.min(0, ...all), hi = Math.max(0, ...all); const pad = Math.max(.004, (hi - lo) * .07); lo -= pad; hi += pad;
    const x = (i) => L + (W - L - R) * (n > 1 ? i / (n - 1) : 1), y = (v) => T + (H - T - Bm) * (1 - (v - lo) / (hi - lo)), path = (a) => { let s = '', on = false; a.forEach((v, i) => { if (v == null) { on = false; return; } s += (on ? 'L' : 'M') + x(i).toFixed(1) + ' ' + y(v).toFixed(1); on = true; }); return s; };
    const step = [.005, .01, .02, .05, .1, .2, .5, 1, 2, 5].find(s => (hi - lo) / s <= (phone ? 4.6 : 6.2)) || 10, grid = []; for (let g = Math.ceil(lo / step) * step; g <= hi; g += step) grid.push(Math.abs(g) < 1e-9 ? 0 : g);
    const ends = [['me', '내 계좌'], ['sp', 'S&P 500'], ['nd', '나스닥 100']].filter(e => c[e[0]]).map(([k, t]) => ({ k, t, v: c[k][n - 1], y: y(c[k][n - 1]) })).sort((a, b) => a.y - b.y);
    for (let r = 0; r < 6; r++) for (let i = 1; i < ends.length; i++) { const g = 34 - (ends[i].y - ends[i - 1].y); if (g > 0) { ends[i].y += g / 2; ends[i - 1].y -= g / 2; } } const over = Math.min(0, (ends[0] || {}).y - 14), under = Math.max(0, (ends[ends.length - 1] || {}).y - (H - 14)); ends.forEach(e => { e.y -= over + under; });
    const ticks = []; if (n > 1) { const m = phone ? 4 : 6, st = Math.max(1, Math.ceil((n - 1) / m)); let was = ''; for (let i = n - 1; i >= 0; i -= st) { const d = c.d[i] === 'now' ? today() : c.d[i], t = n > 130 ? `${+d.slice(5, 7)}월` : md(d); if (t !== was) ticks.push([i, t]); was = t; } const z = ticks[ticks.length - 1]; if (z && z[0] > st * .6 && n <= 130) ticks.push([0, md(c.d[0])]); }
    const dot = (k) => `<circle class="pf-end ${k}" cx="${x(n - 1).toFixed(1)}" cy="${y(c[k][n - 1]).toFixed(1)}" r="${k === 'me' ? 4.5 : 3}"/>`;
    return `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-label="계좌 수익률과 지수의 비교">
      <defs><linearGradient id="pfg" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="var(--me)" stop-opacity=".2"/><stop offset="1" stop-color="var(--me)" stop-opacity="0"/></linearGradient></defs>
      ${grid.map(g => `<line class="pf-gl${g ? '' : ' z'}" x1="${L}" x2="${W - R}" y1="${y(g).toFixed(1)}" y2="${y(g).toFixed(1)}"/><text class="pf-gt" x="${L}" y="${(y(g) - 5).toFixed(1)}">${g ? pct(g, step < .01 ? 1 : 0) : '0%'}</text>`).join('')}
      ${ticks.map(([i, t]) => `<text class="pf-gt" text-anchor="${i === n - 1 ? 'end' : x(i) < 16 ? 'start' : 'middle'}" x="${x(i).toFixed(1)}" y="${H - 6}">${t}</text>`).join('')}
      <path fill="url(#pfg)" d="${path(c.me)}L${x(n - 1).toFixed(1)} ${y(Math.max(lo, 0)).toFixed(1)}L${x(0).toFixed(1)} ${y(Math.max(lo, 0)).toFixed(1)}Z"/>
      ${c.nd ? `<path class="pf-ln nd" d="${path(c.nd)}"/>` : ''}${c.sp ? `<path class="pf-ln sp" d="${path(c.sp)}"/>` : ''}<path class="pf-ln me" d="${path(c.me)}"/>
      ${c.nd ? dot('nd') : ''}${c.sp ? dot('sp') : ''}${dot('me')}
      ${phone ? '' : ends.map(e => `<text class="pf-et ${e.k}" x="${W - R + 14}" y="${(e.y - 2).toFixed(1)}">${esc(e.t)}</text><text class="pf-ev ${e.k}" x="${W - R + 14}" y="${(e.y + 14).toFixed(1)}">${pct(e.v)}</text>`).join('')}
      <g class="pf-hv" hidden><line y1="${T}" y2="${H - Bm}"/>${['nd', 'sp', 'me'].filter(k => c[k]).map(k => `<circle class="pf-end ${k}" r="${k === 'me' ? 4.5 : 3.5}"/>`).join('')}</g>
    </svg><div class="pf-tip" hidden></div>`;
  }
  // 손가락이나 마우스를 올린 날의 값
  function hover(box, c) {
    const svg = $('svg', box); if (!svg) return; const g = $('.pf-hv', svg), tip = $('.pf-tip', box), W = svg.viewBox.baseVal.width, R = W < 560 ? 7 : 104, n = c.d.length, K = ['nd', 'sp', 'me'].filter(k => c[k]), mine = $('.pf-ln.me', svg);
    const all = [c.me, c.sp, c.nd].filter(Boolean).flat().filter(x => x != null); let lo = Math.min(0, ...all), hi = Math.max(0, ...all); const pad = Math.max(.004, (hi - lo) * .07); lo -= pad; hi += pad; const H = svg.viewBox.baseVal.height, y = (v) => 14 + (H - 38) * (1 - (v - lo) / (hi - lo));
    const off = () => { g.setAttribute('hidden', ''); tip.hidden = true; }, on = (e) => {
      const b = svg.getBoundingClientRect(), i = Math.max(0, Math.min(n - 1, Math.round((e.clientX - b.left) * W / b.width / (W - R) * (n - 1)))), x = (W - R) * (n > 1 ? i / (n - 1) : 1); g.removeAttribute('hidden');
      $('line', g).setAttribute('x1', x); $('line', g).setAttribute('x2', x); K.forEach((k, j) => { const o = g.querySelectorAll('circle')[j]; o.setAttribute('cx', x); o.setAttribute('cy', y(c[k][i] || 0)); });
      tip.hidden = false; tip.innerHTML = `<b>${c.d[i] === 'now' ? '지금' : ymd(c.d[i])}</b>${[['me', '내 계좌'], ['sp', 'S&P 500'], ['nd', '나스닥 100']].filter(k => c[k[0]]).map(([k, t]) => `<span><i class="${k}"></i>${esc(t)}<em>${c[k][i] == null ? '' : pct(c[k][i])}</em></span>`).join('')}`;
      const w = tip.offsetWidth, px = x * b.width / W; tip.style.left = Math.max(0, Math.min(b.width - w, px + (px + w + 16 > b.width - (R > 50 ? 90 : 0) ? -w - 12 : 12))) + 'px';
    };
    box.onpointermove = on; box.onpointerdown = on; box.onpointerleave = off; if (!mine) off();
  }

  function hero(D, W) {
    const c = curve(D), X = D.X, dayT = D.dayR == null ? '' : `${D.live ? '오늘' : md(D.asof || today())} <b class="${tone(D.dayR)}">${pct(D.dayR)}</b>`;
    if (!c && !D.some) return { html: '', c: null };
    if (!c) return { html: `<section class="pf-hero"><p class="pf-k">${D.sim ? '모의 계좌' : '내 계좌'}의 ${D.live ? '오늘' : md(D.asof)} 수익률</p><p class="pf-big ${tone(D.dayR || 0)}">${D.dayR == null ? '-' : pct(D.dayR)}</p><p class="pf-say">${D.sim ? '모의로 하루가 지나면 수익률 곡선이 그려져요.' : 'PC 프로그램이 토스의 지난 기록을 읽으면 수익률 곡선이 그려져요.'}</p></section>`, c: null };
    const N = c.d.length - 1, opts = SPAN.filter(([, n], k) => k === SPAN.length - 1 || n < N * .97), sel = opts.find(o => o[0] === V.span) || opts.find(o => o[0] === '3개월') || opts[opts.length - 1], z = cut(c, sel[1]), k = z.me.length - 1, me = z.me[k], sp = z.sp ? z.sp[k] : null, diff = sp == null ? null : me - sp, long = !D.sim && D.L && D.L.d[D.L.d.length - 1] < D.asof;
    return { c: z, html: `<section class="pf-hero">
      <div class="pf-top"><div><p class="pf-k">${D.sim ? '모의 계좌 ' : ''}${sel[0] === '전체' ? `${ymd(c.d[0])}부터` : `최근 ${sel[0]}`} 수익률</p><p class="pf-big ${tone(me)}">${pct(me)}</p>
        <p class="pf-say">${diff == null ? '' : Math.abs(diff) < .0005 ? 'S&amp;P 500과 같아요' : `S&amp;P 500보다 <b class="${tone(diff)}">${num1(Math.abs(diff))}%p</b> ${diff > 0 ? '앞서요' : '뒤져요'}`}${dayT ? `<span class="pf-dv"></span>${dayT}` : ''}</p></div>
        ${opts.length > 1 ? `<div class="pf-seg" role="group" aria-label="기간">${opts.map(([t]) => `<button type="button" data-span="${t}" aria-pressed="${t === sel[0]}">${t}</button>`).join('')}</div>` : ''}</div>
      <div class="pf-chart">${chart(z, W)}</div>
      ${W < 560 ? `<p class="pf-lg">${[['me', '내 계좌'], ['sp', 'S&amp;P 500'], ['nd', '나스닥 100']].filter(q => z[q[0]]).map(([q, t]) => `<span><i class="${q}"></i>${t} <b>${pct(z[q][k])}</b></span>`).join('')}</p>` : ''}
      <p class="pf-nt">현금까지 넣은 계좌 전체예요. 넣고 뺀 돈은 수익으로 치지 않았어요.${!D.sim && D.L.idle ? ` 계좌가 비어 있던 ${md(D.L.idle[0])}~${md(D.L.idle[1])} 뒤부터 셌어요.` : ''}${long ? ` ${md(D.L.d[D.L.d.length - 1])}까지 셌고, PC가 켜지면 이어져요.` : ''}${!D.sim && (Math.abs(D.L.gap) > .03 || D.L.odd) ? ' 토스 기록 일부가 맞지 않아 조금 다를 수 있어요.' : ''}</p></section>` };
  }

  // ── 들고 있는 종목 ──────────────────────────────────────
  // 작은 차트: 산 뒤로 평단보다 위에 있던 때는 초록, 아래에 있던 때는 빨강으로 칠해요. 눈금은 로그예요
  let uid = 0;
  function spark(r, W, H) {
    const all = [...r.B, ...(r.live && r.now ? [{ d: 'now', c: r.now }] : [])], held = r.since ? all.filter(b => b.d === 'now' || b.d >= r.since).length : 0, B = all.slice(-Math.max(45, Math.min(120, held * 3))), n = B.length; if (n < 5) return '<span class="pf-sp none">차트를 그릴 시세가 없어요</span>';
    const e = r.since ? B.findIndex(b => b.d === 'now' || b.d >= r.since) : -1, near = (p) => p && p > r.now * .7 && p < r.now * 1.45, L = [...B.map(b => b.c), ...(near(r.avg) ? [r.avg] : []), ...(near(r.stop) ? [r.stop] : [])].map(Math.log); const lo = Math.min(...L), hi = Math.max(...L, lo + .01), top = 16, foot = near(r.stop) ? 16 : 6;
    const x = (i) => 1 + (W - 8) * i / (n - 1), y = (p) => +(top + (H - top - foot) * (hi - Math.log(p)) / (hi - lo)).toFixed(1), pt = (a, o) => a.map((b, i) => `${i ? 'L' : 'M'}${x(i + o).toFixed(1)} ${y(b.c)}`).join(''), id = 'pfs' + ++uid, k = e < 0 ? 0 : Math.max(0, e - 1), pre = B.slice(0, k + 1), post = B.slice(k), av = near(r.avg) ? y(r.avg) : null, st = near(r.stop) ? y(r.stop) : null, good = r.g >= 0;
    const area = av != null && e >= 0 ? `<clipPath id="${id}a"><rect x="0" y="0" width="${W}" height="${av}"/></clipPath><clipPath id="${id}b"><rect x="0" y="${av}" width="${W}" height="${Math.max(0, H - av)}"/></clipPath>${['a', 'b'].map(s => `<path clip-path="url(#${id}${s})" class="pf-ar ${s === 'a' ? 'up' : 'down'}" d="${pt(post, k)}L${x(n - 1).toFixed(1)} ${av}L${x(k).toFixed(1)} ${av}Z"/>`).join('')}` : '';
    const lab = (p, yy, t, c, above) => `<text class="pf-st ${c}" x="2" y="${(above ? yy - 5 : yy + 13).toFixed(1)}">${t} ${price(r, p)}</text>`, high = av == null || st == null || av <= st;      // 위에 있는 선의 이름은 선 위에, 아래 있는 선의 이름은 선 아래에 둬서 겹치지 않아요
    return `<svg class="pf-sp" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" height="${H}" aria-hidden="true">${area}
      ${e >= 0 ? `<path class="pf-sl pre" d="${pt(pre, 0)}"/><path class="pf-sl ${good ? 'up' : 'down'}" d="${pt(post, k)}"/>` : `<path class="pf-sl pre" d="${pt(B, 0)}"/>`}
      ${av != null ? `<line class="pf-av" x1="0" x2="${W}" y1="${av}" y2="${av}"/>` : ''}${st != null ? `<line class="pf-cut" x1="0" x2="${W}" y1="${st}" y2="${st}"/>` : ''}
      <circle class="pf-now ${good ? 'up' : 'down'}" cx="${x(n - 1).toFixed(1)}" cy="${y(B[n - 1].c)}" r="3.4"/>
      ${av != null ? lab(r.avg, av, '평단', 'av', high) : ''}${st != null ? lab(r.stop, st, '손절', 'cut', av != null && !high) : ''}</svg>`;
  }
  function card(r, W, D) {
    const g = r.g, days = r.since ? gapDays(r.since, today()) : null, away = r.stop && r.now ? r.stop / r.now - 1 : null;
    const stop = r.state || (r.off && r.stop) ? `<b class="down" ${r.off ? 'title="손절가 아래로 마감해도, 하드 스탑에 닿아도 팔지 않아요. CHART의 주문 창에서 켤 수 있어요."' : ''}>${[r.state, r.off && '자동 손절 꺼짐'].filter(Boolean).join(', ')}</b>` : away == null ? '<b class="warn">손절 미설정</b>' : `<span>${r.auto ? (r.hard ? '하드 스탑' : '자동 손절') : '손절'}까지</span> <b>${pct(away)}</b>`;
    return `<article class="pf-card" ${r.known ? `data-chart="${esc(r.t)}" tabindex="0" role="link" aria-label="${esc(r.n)} 차트 열기"` : ''}>
      <header>${mark(r.t, r.n)}<div class="pf-id"><b>${esc(r.n)}</b><span>${r.kr ? '국내 주식' : esc(r.t)}${r.mine >= 0 ? ' · 직접 적음' : ''}</span></div><div class="pf-gain"><b class="${g == null ? '' : tone(g)}">${g == null ? '' : pct(g)}</b><span>${r.day == null ? '' : `${r.live ? '오늘' : md(D.asof || today())} ${pct(r.day)}`}</span></div></header>
      ${spark(r, W, W > 330 ? 92 : 108)}
      <footer>${r.w ? `<span>비중 <b>${share(r.w)}</b></span>` : ''}<span>${stop}</span>${days != null ? `<span>${days ? `보유 ${days}일` : '오늘 매수'}</span>` : ''}${r.memo ? '' : `<button type="button" class="pf-pen" data-memo="${esc(r.t)}" data-since="${esc(r.since)}" title="진입 근거 적기" aria-label="진입 근거 적기"><svg viewBox="0 0 24 24"><path d="M4 20l1-4L16.500 4.500l3 3L8 19z"/><path d="M14 7l3 3"/></svg></button>`}${r.mine >= 0 ? `<button type="button" class="pf-x" data-gone="${r.mine}" title="이 종목을 목록에서 지워요">지우기</button>` : ''}</footer>
      ${r.memo ? `<p class="pf-memo" data-memo="${esc(r.t)}" data-since="${esc(r.since)}" tabindex="0" role="button" title="누르면 고쳐요">${esc(r.memo)}</p>` : ''}</article>`;
  }
  function holds(D, W) {
    const n = D.rows.length, lone = D.rows.filter(r => r.mine >= 0), cash = Math.max(0, 1 - D.stock), cols = W >= 900 ? 3 : W >= 600 ? 2 : 1, cw = Math.floor((W - (cols - 1) * 14) / cols) - 34;
    if (!n) return `<section class="pf-sec"><h2>보유 종목</h2><p class="pf-em">${D.sim ? '모의로 산 종목이 없어요.' : D.X.seen ? '보유 종목이 없어요. CHART에서 매수하면 여기에 나와요.' : 'PC의 토스 매매 프로그램이 켜지면 토스 보유 종목이 저절로 들어와요.'}</p></section>`;
    const heat = (g) => { const a = Math.abs(g || 0); return `background:color-mix(in srgb,var(--${g >= 0 ? 'up' : 'down'}) ${a < .005 ? 10 : a < .03 ? 22 : a < .08 ? 34 : a < .15 ? 46 : 58}%,var(--surface))`; };
    const cut = D.rows.filter(r => r.w && r.stop && r.now), risk = cut.reduce((a, r) => a + r.w * (Math.min(r.stop, r.now) / r.now - 1), 0), bare = D.rows.filter(r => !r.stop).length, off = D.rows.filter(r => r.off && r.stop).length, room = D.room != null && D.some ? D.room / 100 : null;
    const bar = D.some ? `<div class="pf-map" role="img" aria-label="계좌에서 차지하는 비중">${D.rows.filter(r => r.w).map(r => `<span style="flex:${r.w.toFixed(4)} 0 0;${heat(r.g)}" title="${esc(r.n)} ${share(r.w)}, ${r.g == null ? '' : pct(r.g)}">${W * r.w > (W < 560 ? 12 : 24) + 8.6 * Math.max(2.9, r.kr ? 1.6 * r.n.length : r.t.length) ? `<b>${esc(r.kr ? r.n : r.t)}</b><em>${share(r.w)}</em>` : ''}</span>`).join('')}${cash > .004 ? `<span class="cash" style="flex:${cash.toFixed(4)} 0 0" title="현금 ${share(cash)}">${W * cash > 44 ? `<b>현금</b><em>${share(cash)}</em>` : ''}</span>` : ''}${room != null && room < 1 ? `<i class="pf-room" style="left:${100 * room}%" title="위험 신호에 따라 신규 매수 때 지키는 주식 비중 한도예요"><u class="${room > .7 ? 'l' : ''}">신규 매수 한도 ${share(room)}</u></i>` : ''}</div>` : '';
    const say = [cut.length ? `<span>전부 손절되면 계좌 <b class="down">${pct(risk)}</b></span>` : '', bare ? `<span class="warn">손절 미설정 <b>${bare}종목</b></span>` : '', off ? `<span class="down">자동 손절 꺼짐 <b>${off}종목</b></span>` : ''].join('');
    return `<section class="pf-sec"><div class="pf-h"><h2>보유 종목 <span>${n}</span></h2>${say ? `<p>${say}</p>` : ''}</div>${bar}
      <div class="pf-cards" style="--cols:${cols}">${D.rows.map(r => card(r, cw, D)).join('')}</div>
      ${lone.length && D.X.seen && !D.sim ? `<p class="pf-nt">‘직접 적음’은 토스에 없는 종목이에요. 이미 판 것이면 지워 주세요.</p>` : ''}</section>`;
  }

  // ── 끝난 매매의 성적 ────────────────────────────────────
  function trips(D, state) {
    if (D.sim) { const o = {}, out = []; for (const f of D.fills.filter(x => x.sim).sort((a, b) => (a.at < b.at ? -1 : 1))) if (f.k === 'buy') o[f.t] = o[f.t] || f.d; else if (!f.part) { if (f.g != null) out.push({ t: f.t, a: o[f.t] || f.d, z: f.d, g: f.g, why: f.why }); delete o[f.t]; } return out; }
    const L = D.L && D.L.trips ? D.L.trips.map(x => ({ ...x })) : [], near = (a, b) => Math.abs(Date.parse(a) - Date.parse(b)) < 5 * 864e5, F = D.fills.filter(f => !f.sim && f.k === 'sell' && !f.part);
    for (const x of L) { const f = F.find(q => q.t === x.t && near(q.d, x.z)); if (f) x.why = f.why; }
    if (!D.L) for (const f of F) if (f.g != null) L.push({ t: f.t, a: '', z: f.d, g: f.g, why: f.why });
    for (const h of (state.portfolio && state.portfolio.trades) || []) if (h.action === 'sell' && h.pnl_pct != null && h.date && !L.some(x => x.t === String(h.ticker).replace(/\.US$/, '') && near(x.z, h.date))) L.push({ t: String(h.ticker).replace(/\.US$/, ''), a: '', z: h.date, g: h.pnl_pct / 100, memo: h.memo });      // 예전에 직접 적은 기록. 토스 기록에 있는 것은 겹치니 뺀다
    const N = (state.plans || []).filter(o => o.kind === 'note'); for (const x of L) { const n = N.find(o => o.ticker === x.t && o.since && (!x.a || o.since >= x.a) && o.since <= x.z); if (n) x.memo = n.memo; }
    return L.sort((a, b) => (a.z < b.z ? -1 : a.z > b.z ? 1 : 0));
  }
  const WHY = { hard: '하드 스탑', stop: '손절', take: '익절', now: '직접 매도' };                      // 청산한 까닭
  function score(D, state, W) {
    const T = trips(D, state), n = T.length;
    if (!n) return `<section class="pf-sec"><h2>매매 성적</h2><p class="pf-em">${D.sim ? '모의로 청산한 매매가 아직 없어요.' : '아직 청산한 매매가 없어요. 팔면 성적이 저절로 쌓여요.'}</p></section>`;
    const A = T.filter(x => x.g > 0), Z = T.filter(x => x.g <= 0), av = (a) => (a.length ? a.reduce((s, x) => s + x.g, 0) / a.length : 0), up = av(A), dn = av(Z), mean = av(T), S0 = T.slice(-Math.min(n, Math.max(12, Math.floor(W / 11)))), H = 168, m = S0.length, hi = Math.max(.02, ...S0.map(x => x.g)), lo = Math.min(-.02, ...S0.map(x => x.g)), y = (v) => 20 + (H - 40) * (hi - v) / (hi - lo), bw = Math.min(m > 40 ? 26 : 52, W / m), gap = bw > 8 ? 3 : 1.5, x0 = 0;
    const name = (t) => (D.F && D.F.name(t)) || (D.rows.find(r => r.t === t) || {}).n || t, top = S0.reduce((a, x) => (x.g > a.g ? x : a), S0[0]), low = S0.reduce((a, x) => (x.g < a.g ? x : a), S0[0]), tag = (x, v) => { const i = S0.indexOf(x), q = x0 + (i + .5) * bw, end = q > W * .75 ? 'end' : q < W * .25 ? 'start' : 'middle', px = end === 'end' ? q + bw / 2 - gap / 2 : end === 'start' ? q - bw / 2 + gap / 2 : q; return `<text class="pf-bt ${v}" text-anchor="${end}" x="${px.toFixed(1)}" y="${(v === 'up' ? y(x.g) - 6 : y(x.g) + 15).toFixed(1)}">${esc(x.t)} ${pct(x.g, 0)}</text>`; };
    const bars = `<div class="pf-bars"><svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-label="청산한 매매 하나하나의 수익률">${S0.map((x, i) => { const a = y(Math.max(0, x.g)), b = y(Math.min(0, x.g)), h = Math.max(2, b - a), w = Math.max(1.5, bw - gap); return `<rect class="${x.g > 0 ? 'up' : 'down'}" data-k="${n - m + i}" x="${(x0 + i * bw + gap / 2).toFixed(1)}" y="${a.toFixed(1)}" width="${w.toFixed(1)}" height="${h.toFixed(1)}" rx="${Math.min(3, w / 2).toFixed(1)}"/>`; }).join('')}<line class="pf-gl z" x1="0" x2="${W}" y1="${y(0).toFixed(1)}" y2="${y(0).toFixed(1)}"/>${top.g > 0 ? tag(top, 'up') : ''}${low.g < 0 ? tag(low, 'down') : ''}</svg><div class="pf-tip" hidden></div></div>`;
    const stat = (k, v, c, s) => `<div><span>${k}</span><b class="${c || ''}">${v}</b>${s ? `<em>${s}</em>` : ''}</div>`, show = V.all ? [...T].reverse() : [...T].reverse().slice(0, 6);
    const list = show.map(x => `<li ${D.F && D.F.has(x.t) ? `data-chart="${esc(x.t)}" tabindex="0" role="link"` : ''}>${mark(x.t, name(x.t))}<div class="pf-id"><b>${esc(name(x.t))}</b><span>${x.a && x.a !== x.z ? `${md(x.a)}~` : ''}${md(x.z)}${x.a ? ` · ${Math.max(1, gapDays(x.a, x.z))}일` : ''}${x.why ? ` · ${WHY[x.why] || ''}` : ''}${x.memo ? ` · ${esc(x.memo)}` : ''}</span></div><b class="${tone(x.g)}">${pct(x.g)}</b></li>`).join('');
    return `<section class="pf-sec"><div class="pf-h"><h2>매매 성적 <span>${n}</span></h2></div>
      <div class="pf-stats">${stat('승률', Math.round(100 * A.length / n) + '%', '', `${A.length}승 ${Z.length}패`)}${stat('평균 수익', A.length ? pct(up) : '-', A.length ? 'up' : '')}${stat('평균 손실', Z.length ? pct(dn) : '-', Z.length ? 'down' : '')}${stat('손익비', A.length && dn ? (up / -dn).toFixed(1) : '-', '', `매매당 ${pct(mean)}`)}</div>
      ${m > 1 ? bars : ''}<ul class="pf-list">${list}</ul>${n > 6 ? `<button type="button" class="pf-more" data-all>${V.all ? '접기' : `${n}번 모두 보기`}</button>` : ''}</section>`;
  }

  // 예전에 직접 적어 둔 종목 가운데 토스에서 이미 판 것을 목록에서 빼요. 토스 기록에 같은 때(또는 같은 값에) 산 매매가 있고 지금은 없는 것만이에요. 적어 둔 까닭은 매매 성적에 남겨요
  function settle(state, api) {
    const T = window.CR_TRADE, L = T && T.st().seen ? T.log() : null, P = state.portfolio, H = P && P.holdings; if (!L || !L.trips || !H || !H.length) return [];
    const have = new Set(T.holds().filter(h => !h.sim).map(h => h.t)), gone = [], notes = [];
    const left = H.filter(h => {
      const t = String(h.ticker).replace(/\.US$/, ''), d = String(h.bought_at || h.buy_date || '').slice(0, 10), p = +h.avg_price || 0; if (have.has(t)) return true;
      const x = L.trips.filter(q => q.t === t && ((d && Math.abs(Date.parse(q.a) - Date.parse(d)) <= 7 * 864e5) || (p > 0 && Math.abs(q.p / p - 1) < .01 && (!d || q.z >= d)))).pop(); if (!x) return true;
      gone.push(t); if (h.memo && !/^토스증권 자동/.test(h.memo)) notes.push({ id: `note-hand-${t}-${x.z}`, ticker: t, kind: 'note', memo: h.memo, since: x.a, updated_at: new Date().toISOString() }); return false;
    });
    if (!gone.length) return gone;
    const ids = new Set((state.plans || []).map(o => o.id)), add = notes.filter(n => !ids.has(n.id)); if (add.length) api.savePlans([...(state.plans || []), ...add]);
    api.savePortfolio({ ...P, holdings: left }, { quiet: true }); return gone;
  }

  // ── 맨 위 한 줄: 연결 상태와 모의 전환 ──────────────────
  function head(D) {
    const X = D.X, on = X.seen && X.alive && !X.err, s = !X.sync ? ['', '동기화가 꺼져 있어요', '<button type="button" data-sync>동기화 켜기</button>'] : !X.seen ? ['', 'PC와 아직 연결되지 않았어요', '<button type="button" data-link>연결하는 곳 열기</button>'] : X.err ? ['bad', esc(X.err), ''] : on ? ['ok', `토스와 연결됨 <span class="mu">${hm(X.at)}</span>`, ''] : ['bad', `PC 프로그램이 꺼져 있어요 <span class="mu">마지막 ${md(X.at)} ${hm(X.at)}</span>`, ''];
    return `<div class="pf-bar"><p class="${s[0]}"><i></i>${s[1]}${s[2]}</p>${D.canSim ? `<div class="pf-seg" role="group" aria-label="계좌">${[[false, '토스 계좌'], [true, '모의']].map(([v, t]) => `<button type="button" data-acct="${v ? 1 : 0}" aria-pressed="${v === D.sim}">${t}</button>`).join('')}</div>` : ''}</div>`;
  }

  let was = '', busy = false;
  function render(root, state, api) {
    const F = window.CR_FRESH, D = gather(state), W = Math.max(280, Math.floor(root.clientWidth || 340)), again = () => { if (root.isConnected && root.offsetParent) { was = ''; render(root, state, api); } };
    if (F && !(F.have(['NDX'], 1300) && F.have(D.need))) Promise.all([F.need(['NDX'], 1300), F.need(D.need)]).then(a => { if (a.some(Boolean)) again(); });
    if (busy && root.contains(document.activeElement) && document.activeElement.matches('input')) return;                          // 글을 적는 중에는 다시 그리지 않아요
    uid = 0; const Hh = hero(D, W), html = head(D) + Hh.html + holds(D, W) + score(D, state, W);
    if (html === was && root.firstElementChild) return;
    was = html; root.className = 'pf'; root.innerHTML = html; busy = false;
    const T = trips(D, state), box = $('.pf-chart', root); if (box && Hh.c) hover(box, Hh.c);
    const bars = $('.pf-bars', root); if (bars) { const tip = $('.pf-tip', bars), name = (t) => (F && F.name(t)) || t; bars.onpointermove = bars.onpointerdown = (e) => { const r = e.target.closest('rect'), x = r && T[+r.dataset.k]; tip.hidden = !x; if (!x) return; tip.innerHTML = `<b>${esc(name(x.t))}</b><span>${x.a ? md(x.a) + '~' : ''}${md(x.z)}<em class="${tone(x.g)}">${pct(x.g)}</em></span>`; const b = bars.getBoundingClientRect(), q = r.getBoundingClientRect(); tip.style.left = Math.max(0, Math.min(b.width - tip.offsetWidth, q.left - b.left + q.width / 2 - tip.offsetWidth / 2)) + 'px'; tip.style.top = (x.g > 0 ? q.bottom - b.top + 8 : q.top - b.top - tip.offsetHeight - 8) + 'px'; }; bars.onpointerleave = () => { tip.hidden = true; }; }
    // 산 까닭 고치기. 작업대의 주문 계획과 같은 곳에 넣어서 다른 기기에서도 보여요
    function memo(e) {
      const p = e.currentTarget, t = p.dataset.memo, i = document.createElement('input'), old = p.classList.contains('pf-memo') ? p.textContent : '', at = p.classList.contains('pf-memo') ? p : p.closest('footer'); e.stopPropagation(); e.preventDefault();
      i.type = 'text'; i.maxLength = 160; i.value = old; i.placeholder = '진입 근거. 예: 신고가 돌파'; i.className = 'pf-in'; if (at === p) p.replaceWith(i); else at.after(i); busy = true; i.focus(); let done = false; i.onclick = (z) => z.stopPropagation();
      const end = (save) => { if (done) return; done = true; busy = false; const v = i.value.trim(); if (save && v !== old) { const o = (state.plans || []).filter(q => !(q.kind === 'note' && q.ticker === t && (!p.dataset.since || !q.since || q.since >= p.dataset.since))); api.savePlans([...o, { id: 'note-' + t + '-' + Date.now().toString(36), ticker: t, kind: 'note', memo: v, since: p.dataset.since || today(), updated_at: new Date().toISOString() }]); } i.blur(); again(); };
      i.onkeydown = (z) => { z.stopPropagation(); if (z.key === 'Enter' && !z.isComposing) end(true); else if (z.key === 'Escape') end(false); }; i.onblur = () => end(true);
    }
    root.querySelectorAll('[data-memo]').forEach(p => { p.onclick = memo; p.onkeydown = (e) => { if (e.key === 'Enter' || e.key === ' ') memo(e); }; });
    root.querySelectorAll('[data-chart][tabindex]').forEach(p => p.addEventListener('keydown', (e) => { if (e.key === 'Enter' && e.target === p) p.click(); }));
    root.onclick = (e) => {
      const b = e.target.closest('button'); if (!b) return; const d = b.dataset;
      if (d.span) { V.span = d.span; keep(); again(); } else if (d.acct) { V.sim = d.acct === '1'; keep(); again(); } else if ('all' in d) { V.all = !V.all; keep(); again(); }
      else if ('sync' in d) window.CR_SYNC?.openDialog(); else if ('link' in d) window.CR_APP?.showTab('chart');
      else if (d.gone) { e.stopPropagation(); const h = state.portfolio.holdings[+d.gone]; if (h && confirm(`${h.ticker}을(를) 내 포트폴리오에서 지울까요? 토스 계좌와 지난 매매 기록에는 아무 영향이 없어요.`)) api.savePortfolio({ ...state.portfolio, holdings: state.portfolio.holdings.filter((_, i) => i !== +d.gone) }); }
    };
  }
  // 창 크기가 바뀌면 그림을 새로 그려요
  let wide = 0; window.addEventListener('resize', () => { const r = document.getElementById('pfRoot'); if (!r || !r.offsetParent || r.clientWidth === wide) return; wide = r.clientWidth; clearTimeout(render.t); render.t = setTimeout(() => { was = ''; const A = window.CR_APP; if (A) render(r, A.state, A.api); }, 120); });
  // 데일리 리포트의 '내 종목' 칸이 물어보면 답해요. 같은 기기의 화면끼리만 주고받고, 종목과 산 까닭과 손절선만 넘겨요(비중, 평단가, 수익률은 안 넘겨요)
  const mine = () => { const A = window.CR_APP; return A ? gather(A.state, true).rows.filter(r => !r.sim).map(r => ({ t: r.t, n: r.n, kr: r.kr, memo: r.memo || '', since: r.since || '', stop: r.stop || null })) : null; };
  window.CR_PORTFOLIO = { render, settle, mine };
})();
