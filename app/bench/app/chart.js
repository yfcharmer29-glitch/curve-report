// 차트와 작도. 봉은 라이브러리가 그리고, 작도와 주문선은 그 위에 직접 그린다.
// 이 파일은 계좌도 저장도 모른다. 바뀐 것은 on.*으로 알린다: pick 고름, edit 옮김, make 새로 그음, hover 봉 정보, plus 가격축 +, menu 오른쪽 클릭
const CHART = (() => {
  const LC = window.LightweightCharts, css = k => getComputedStyle(document.documentElement).getPropertyValue(k).trim();
  const ORDER = { buy: 1, stop: 1, take: 1 };                       // 주문선. 나머지(ref, chan, fib, fibx, rr, rect)는 작도
  const FIB = [0, .236, .382, .5, .618, .786, 1], FIBX = [0, .236, .382, .5, .618, .786, 1, 1.272, 1.618, 2, 2.618], MAS = [5, 10, 20, 50, 100, 200, 400];
  const KIND = { trend: 'ref', ext: 'ref', chan: 'chan', chan2: 'chan', fib: 'fib', fibx: 'fibx', rect: 'rect' }, THREE = { chan: 1, chan2: 1, fibx: 1 };   // 점을 세 번 찍는 도구
  // two 2단 평행 채널: 셋째 점은 가운데 선이고, 같은 폭으로 한 칸이 더 이어진다
  // 예전 작업대에서 온 모양: seg 두 점 사이만, xr 박스를 오른쪽 끝까지, lin 되돌림을 차이로 잼, tri 삼각형, gid 한 쌍으로 묶은 선, col 따로 정한 색
  let chart, cs, vs, rs = null, ma = {}, host, over, on = {}, W = 0, H = 0, req = () => {}, C = {}, extra = null;
  let b = null, days = [], cols = [], upto = 0, range = 252;
  const st = { week: false, log: true, ma: {}, vol: true, rs: false, magnet: true, hide: false, lock: false, dec: 2, lines: [], sel: null, tags: [], fills: [], piv: [], narrow: false, live: null };          // live: 지금 가격 {p, up, d, bar: [시, 고, 저]}. PC 프로그램이 알려 줄 때만 있다. bar는 아직 끝나지 않은 오늘 봉이고, 그리기만 한다(이동평균, 신호, 하루 폭에는 넣지 않는다)
  let drawn = '';                                                   // 지금 그려 둔 오늘 봉
  const geo = new Map(), nodes = new Map();
  let axis = [], act = null, busy = false, rest = 0, pen = null, ruler = null, touched = matchMedia('(pointer:coarse)').matches;

  // ── 날짜 번호와 가로 자리. 주봉에서는 한 주의 날들을 봉 너비 안에 고르게 편다
  const inWeek = (c, k, i) => k + (i - c.i0 - (c.i1 - c.i0) / 2) / (c.i1 - c.i0 + 1);
  const colOf = i => {
    if (!st.week) return i - b.s;
    if (i > upto) return colOf(upto) + (i - upto) / 5;
    if (i < cols[0].i0) return (i - cols[0].i0) / 5;
    let lo = 0, hi = cols.length - 1;
    while (lo < hi) { const m = lo + hi + 1 >> 1; if (cols[m].i0 <= i) lo = m; else hi = m - 1; }
    return inWeek(cols[lo], lo, i);
  };
  const dayOf = c => {
    if (!st.week) return c + b.s;
    const e = colOf(upto);
    if (c >= e) return upto + (c - e) * 5;
    const k = Math.max(0, Math.min(cols.length - 1, Math.round(c))), q = cols[k];
    return q.i0 + (q.i1 - q.i0) / 2 + (c - k) * (q.i1 - q.i0 + 1);
  };
  const xAt = c => { const t = chart.timeScale(), f = Math.floor(c), a = t.logicalToCoordinate(f); return c === f ? a : a + (t.logicalToCoordinate(f + 1) - a) * (c - f); };
  const X = i => xAt(colOf(i)), Y = p => cs.priceToCoordinate(p), P = y => cs.coordinateToPrice(y);
  const logical = x => chart.timeScale().coordinateToLogical(x) ?? cols.length - 1;
  const wide = L => L.c ? Math.log(L.c[1]) - Math.log(ENG.val(L, L.c[0])) : 0;          // 채널 폭(로그)
  const val = (L, i, q) => ENG.val(L, i) * (q ? Math.exp(q * wide(L)) : 1);
  const r2 = x => { const k = 10 ** st.dec; return Math.round(x * k) / k; }, num = (x, d = st.dec) => x.toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
  // base에서 p0→p1만큼의 움직임을 f배 한 가격. 로그 눈금이면 비율로, 아니면 차이로 잰다
  const lev = (base, p0, p1, f, lin) => st.log && !lin ? base * Math.exp(f * Math.log(p1 / p0)) : base + f * (p1 - p0);
  const fibs = L => L.k === 'fib' ? FIB.map(f => [f, lev(L.b[1], L.b[1], L.a[1], f, L.lin)]) : FIBX.map(f => [f, lev(L.c[1], L.a[1], L.b[1], f)]).filter(x => x[1] > 0);

  // ── 그리기
  const run = (g, pts) => { g.beginPath(); pts.forEach(([x, y], k) => k ? g.lineTo(x, y) : g.moveTo(x, y)); };
  function curve(L, i0, i1, q) { const n = L.b ? (st.log && !st.week ? 1 : 24) : 1, o = []; for (let k = 0; k <= n; k++) { const i = i0 + (i1 - i0) * k / n; o.push([X(i), Y(val(L, i, q))]); } return o; }
  function text(g, s, x, y, col, side) {
    g.font = `500 13px ${C.font}`; g.textAlign = side || 'left';
    const w = g.measureText(s).width, x0 = side === 'right' ? x - w : x;
    g.globalAlpha = .82; g.fillStyle = C.bg; g.fillRect(x0 - 3, y - 12, w + 6, 14.5); g.globalAlpha = 1; g.fillStyle = col; g.fillText(s, x, y);
  }
  function shape(g, L, iL, iR) {
    const me = L.id === st.sel || (pen && pen.L === L), col = L.col || C.draw, paths = [], lo0 = L.b && Math.min(L.a[0], L.b[0]), hi0 = L.b && Math.max(L.a[0], L.b[0]);
    if (L.seg && L.k !== 'fib' && L.k !== 'fibx' && L.k !== 'rect') iR = Math.min(iR, hi0);
    g.strokeStyle = col; g.lineWidth = me ? 2.25 : 1.5; g.setLineDash([]);
    if (L.k === 'ref') { if (L.b && !L.ext && lo0 > iR) return void geo.set(L.id, { L, paths });
      const p = L.b ? curve(L, L.ext ? iL : Math.max(iL, lo0), iR) : [[0, Y(L.a[1])], [W, Y(L.a[1])]]; run(g, p); g.stroke(); paths.push(p); }
    else if (L.k === 'chan') {
      const i0 = Math.max(iL, lo0), lo = curve(L, i0, iR, 0);
      run(g, lo); g.stroke(); paths.push(lo);
      if (L.c) {
        let up = lo;
        for (const q of L.two ? [1, 2] : [1]) { up = curve(L, i0, iR, q); run(g, up); g.stroke(); paths.push(up); }
        g.globalAlpha = .08; g.fillStyle = col; run(g, [...up, ...[...lo].reverse()]); g.fill(); g.globalAlpha = .65;
        g.lineWidth = 1; g.setLineDash([4, 4]); for (const q of L.two ? [.25, .5, .75, 1.25, 1.5, 1.75] : [.25, .5, .75]) { run(g, curve(L, i0, iR, q)); g.stroke(); } g.setLineDash([]); g.globalAlpha = 1;
      }
    } else if (L.k === 'fib' || L.k === 'fibx') {
      const at = [L.a, L.b, L.c].filter(Boolean).map(q => [X(q[0]), Y(q[1])]), x0 = L.c ? at[2][0] : Math.min(at[0][0], at[1][0]), x1 = !L.seg ? W : L.c ? Math.max(x0 + 120, ...at.map(q => q[0])) : Math.max(at[0][0], at[1][0]);
      g.globalAlpha = .55; g.lineWidth = 1; g.setLineDash([3, 4]); run(g, at); g.stroke(); g.setLineDash([]); paths.push(at);
      const nm = [];
      if (L.k === 'fib' || L.c) for (const [f, p] of fibs(L)) {
        // 추세 기반은 0.236(돌파 확인)과 1(목표가)만 굵게, 그 사이는 쉬어 가는 길목이라 옅게
        const y = Y(p), key = L.c ? f === .236 || f === 1 : f === .5 || f === .618 || f === .382 || f === 1.618, way = L.c && f > .236 && f < 1;
        if (y == null || y < -20 || y > H + 20) continue;
        g.globalAlpha = me || key ? 1 : way ? .4 : .6; g.strokeStyle = key ? col : C.mu; g.lineWidth = L.c ? key ? me ? 2.2 : 1.6 : 1 : me ? 1.6 : 1;
        const q = [[x0, y], [x1, y]]; run(g, q); g.stroke(); paths.push(q); nm.push([way ? 3 : !key ? 2 : f === .382 ? 1 : 0, y, `${f} (${num(p)})`, 0, L.c && key ? C.fg : C.mu, way && !me ? .6 : 1]);
      }
      g.globalAlpha = 1; g.font = `500 13px ${C.font}`;
      // 이름은 선이 시작하는 곳의 왼쪽 바깥에 적어 봉을 가리지 않는다. 자리가 없으면 선 위에. 선이 촘촘해 이름이 겹치면 앞선 것만 적고, 폰에서는 골랐을 때만 적는다
      if (me || !st.narrow) nm.sort((a, b) => a[0] - b[0]).forEach((v, i) => {
        if (nm.slice(0, i).some(u => u[3] && Math.abs(u[1] - v[1]) < 12)) return;
        const w = g.measureText(v[2]).width, out = x0 - 7 - w >= 6; v[3] = 1; g.globalAlpha = v[5];
        text(g, v[2], out ? x0 - 7 - w : Math.max(6, Math.min(x0 + 4, W - 6 - w)), v[1] + (out ? 4.5 : -4), v[4]); g.globalAlpha = 1;
      });
    } else if (L.k === 'rr') {
      const x0 = X(L.a[0]), x1 = X(L.b[0]), [e, t, z] = [L.a[1], L.b[1], L.c[1]], [ye, yt, yz] = [Y(e), Y(t), Y(z)], side = (y, y2, c, w) => { g.strokeStyle = c; g.lineWidth = w; const q = [[x0, y], [x1, y2]]; run(g, q); g.stroke(); paths.push(q); };
      g.globalAlpha = me ? .2 : .13; g.fillStyle = C.take; g.fillRect(x0, yt, x1 - x0, ye - yt); g.fillStyle = C.stop; g.fillRect(x0, ye, x1 - x0, yz - ye); g.globalAlpha = 1;
      side(yt, yt, C.take, me ? 2 : 1.25); side(yz, yz, C.stop, me ? 2 : 1.25); side(ye, ye, C.fg, 1.25);
      const o = (p, y, c) => { g.font = `500 13px ${C.font}`; text(g, p, Math.max(4, Math.min(x0 + 6, W - 6 - g.measureText(p).width)), y, c); };
      o(`목표 ${num(t)}  +${(100 * (t / e - 1)).toFixed(1)}%`, yt - 5, C.take); o(`손절 ${num(z)}  −${(100 * (1 - z / e)).toFixed(1)}%`, yz + 16, C.stop); o(`손익비 ${((t - e) / (e - z)).toFixed(1)}`, ye - 5, C.fg);
    } else if (L.k === 'rect') {
      const xs = L.xr ? [X(lo0), W + 4] : [X(L.a[0]), X(L.b[0])], ys = [Y(L.a[1]), Y(L.b[1])], q = [[xs[0], ys[0]], [xs[1], ys[0]], [xs[1], ys[1]], [xs[0], ys[1]], [xs[0], ys[0]]];
      g.globalAlpha = .1; g.fillStyle = col; run(g, q); g.fill(); g.globalAlpha = 1; run(g, q); g.stroke(); paths.push(q);
    } else if (L.k === 'tri') {
      const q = [L.a, L.b, L.c, L.a].map(z => [X(z[0]), Y(z[1])]);
      g.globalAlpha = .08; g.fillStyle = col; run(g, q); g.fill(); g.globalAlpha = 1; run(g, q); g.stroke(); paths.push(q);
    }
    geo.set(L.id, { L, paths });
    if (me) for (const k of ['a', 'b', 'c']) if (L[k] && (k !== 'a' || L.b)) { g.beginPath(); g.arc(X(L[k][0]), Y(L[k][1]), st.narrow ? 7 : 5.5, 0, 7); g.fillStyle = C.bg; g.fill(); g.lineWidth = 2; g.strokeStyle = L.lock ? C.mu : col; g.stroke(); }
  }
  // 한 쌍으로 묶은 두 선 사이를 옅게 칠한다. 만나는 곳이 있으면 거기까지만
  function pairs(g, iR) {
    const by = {};
    for (const L of st.lines) if (L.gid && L.k === 'ref' && L.b && L.a[0] !== L.b[0]) (by[L.gid] = by[L.gid] || []).push(L);
    for (const q of Object.values(by)) {
      if (q.length !== 2) continue;
      const [A, B] = q, m = L => Math.log(L.b[1] / L.a[1]) / (L.b[0] - L.a[0]), i0 = Math.max(Math.min(A.a[0], A.b[0]), Math.min(B.a[0], B.b[0])), d = Math.log(val(B, i0) / val(A, i0)), x = m(A) === m(B) ? Infinity : i0 + d / (m(A) - m(B)), i1 = x > i0 ? Math.min(iR, x) : iR;
      if (!(i1 > i0)) continue;
      g.globalAlpha = .06; g.fillStyle = A.col || C.draw; run(g, [...curve(A, i0, i1), ...curve(B, i0, i1).reverse()]); g.fill(); g.globalAlpha = 1;
    }
  }
  // 다섯 점 수렴의 윗변과 아랫변, 그리고 1~5. 5는 윗변을 종가로 넘은 봉이다. 윗변이 3번에 안 닿는 것(큰 추세선)이면 번호는 적지 않는다
  // 아직 안 뚫린 수렴이면(F) 5가 없고, 두 변을 오른쪽 끝까지(만나면 거기까지) 잇는다. 돌려주는 값은 윗변의 오른쪽 끝 높이
  function wedge(g, T, F) {
    const u = T.up0, l = T.low0, n = st.log && !st.week ? 1 : 16, su = Math.log((F ? T.now : T.p) / u[1]) / (T.d - u[0]), sl = Math.log(T.dn / l[1]) / (T.d - l[0]);
    const e = F ? Math.max(T.d + 1, Math.min(T.d + Math.max(1, Math.floor((W - X(T.d)) / Math.max(.01, X(T.d) - X(T.d - 1)))), T.d + Math.log(T.now / T.dn) / Math.max(1e-9, sl - su))) : T.d;
    const go = (q, s) => Array.from({ length: n + 1 }, (_, k) => { const i = q[0] + (e - q[0]) * k / n; return [X(i), Y(q[1] * Math.exp(s * (i - q[0])))]; }), up = go(u, su), dn = go(l, sl);
    if (up[n][0] < 0) return;
    g.globalAlpha = .06; g.fillStyle = C.draw; run(g, [...up, ...[...dn].reverse()]); g.fill();
    g.globalAlpha = .8; g.strokeStyle = C.draw; g.lineWidth = 1.25; for (const q of [up, dn]) { run(g, q); g.stroke(); }
    g.globalAlpha = 1; g.fillStyle = C.draw; g.font = `650 12px ${C.font}`; g.textAlign = 'center';
    if (T.full) [...T.pts.map((q, k) => [q, k % 2 ? 16 : -8]), ...(F ? [] : [[[T.d, ENG.bar(b, T.d).h], -8]])].forEach(([[i, p], y], k) => g.fillText(k + 1, X(i), Y(p) + y));
    return up[n][1];
  }
  // 위에서 막는 큰 추세선: 더 앞선 고점에서 내려오는 선 하나만 긋는다. 후행 선(late)은 더 옅은 점선이다. 내가 거의 같은 자리에 그어 둔 선이 있으면 그것만 보인다. 돌려주는 값은 다음 거래일의 높이
  function lid(g, O, late) {
    const u = O.up0, s = Math.log(O.now / u[1]) / (O.d - u[0]), n = st.log && !st.week ? 1 : 16, e = O.d + Math.max(1, Math.floor((W - X(O.d)) / Math.max(.01, X(O.d) - X(O.d - 1))));
    if (!st.hide && st.lines.some(L => L.k === 'ref' && L.b && L.a[0] !== L.b[0] && Math.abs(Math.log(val(L, O.d) / O.now)) < .012)) return null;
    const q = Array.from({ length: n + 1 }, (_, k) => { const i = u[0] + (e - u[0]) * k / n; return [X(i), Y(u[1] * Math.exp(s * (i - u[0])))]; }); if (q[n][0] < 0) return null;
    g.globalAlpha = late ? .7 : .8; g.strokeStyle = late ? C.mu : C.draw; g.lineWidth = late ? 1 : 1.25; g.setLineDash(late ? [2, 4] : [9, 5]); run(g, q); g.stroke(); g.setLineDash([]); g.globalAlpha = 1;
    return Y(O.p);
  }
  // 뚫은 선(신고가 선이나 수렴 윗변)과 그 위의 0.236, 목표가. 수렴을 뚫은 종목이면 수렴도 함께 긋는다. 내가 이미 추세 기반 피보나치를 그어 둔 수렴이면 그것만 보인다
  // 선은 작도 밑에 깔고, 이름은 돌려주어 작도까지 다 그린 뒤에 적는다
  function rise(g) {
    const E = st.rise && st.edge, N = [], T = [], mine = E && E.T && !st.hide && st.lines.some(L => L.k === 'fibx' && HIGH.own(E.T, L)), R = HIGH.list(E, st.rise && st.high).filter(r => !mine || r[0] === HIGH.LINE), F = st.rise && !E && st.wait, late = st.rise && !st.over && st.trail, O = st.rise && (st.over || st.trail); if (!R.length && !F && !O) return T;
    const out = y => y == null || y < -10 || y > H + 10, top = st.narrow ? 54 : 34, room = W - X(upto) - 20;   // top: 왼쪽 위 글이 있는 자리, room: 마지막 봉 오른쪽의 빈 폭
    if (E && E.T && !mine) wedge(g, E.T);
    if (F && wedge(g, F, true) != null) {                            // 아직 안 뚫린 가장 큰 수렴. 값은 다음 거래일의 윗변이고, 종가가 넘으면 1차다. 이름은 마지막 봉 바로 오른쪽, 선 위에(신고가 선이 바로 위면 선 아래에). 좁으면 1번 고점의 왼쪽에
      g.font = `500 13px ${C.font}`;
      const names = [`수렴 윗변 ${num(F.p)}`, `윗변 ${num(F.p)}`], x = X(F.d) + 12, y = Y(F.p) + ([...R.map(r => r[1]), ...(O ? [O.p] : [])].some(p => Math.abs(Y(p) - Y(F.p)) < 30) ? 18 : -8), s = names.find(s => x + g.measureText(s).width < W - 4);
      if (s && y > top && y < H - 4) T.push([s, x + g.measureText(s).width, y, C.fg, g.measureText(s).width]); else if (!out(Y(F.up0[1]))) N.push([0, names, F.up0[0], [], [Y(F.up0[1]) - 6, Y(F.up0[1]) + 16], C.fg]);
    }
    const yo = O ? lid(g, O, late) : null, oc = late ? C.mu : C.fg;
    if (yo != null) {                                                // 이름은 수렴 윗변과 같은 자리에. 다른 선이 바로 위에 있으면 선 아래에
      g.font = `500 13px ${C.font}`;
      const names = [`${late ? HIGH.LAG : HIGH.LID} ${num(O.p)}`, `${late ? '후행' : '추세선'} ${num(O.p)}`], x = X(O.d) + 12, y = yo + (R.some(r => r[1] > O.p && yo - Y(r[1]) < 30) ? 18 : -8), s = names.find(s => x + g.measureText(s).width < W - 4);
      if (s && y > top && y < H - 4) T.push([s, x + g.measureText(s).width, y, oc, g.measureText(s).width]); else if (!out(Y(O.up0[1]))) N.push([late ? 3 : 1, names, O.up0[0], [], [Y(O.up0[1]) - 6, Y(O.up0[1]) + 16], oc]);
    }
    for (const [n, p, i, old, f] of R) {
      const y = Y(p), line = !f, goal = f >= 1;                           // 목표가는 수렴과 같은 색으로 또렷하게
      if (out(y)) { if (goal && y != null && y < 0) N.push([0, [`목표가 ${num(p)} ↑`], i, [top + 14, top + 32], [top + 14, top + 32], C.fg]); continue; }      // 화면 위쪽 밖이면 이름만 맨 위에
      g.strokeStyle = goal ? C.draw : C.fg; g.globalAlpha = goal ? .9 : old ? .25 : .5; g.lineWidth = goal ? 1.5 : 1; g.setLineDash(line ? [] : [6, 4]); run(g, [[Math.max(0, X(i)), y], [W, y]]); g.stroke(); g.setLineDash([]); g.globalAlpha = 1;
      if (!(old && st.narrow)) N.push([goal ? 0 : line ? 2 : old ? 3 : 1, [`${n} ${num(p)}${f > 1 ? ` (높이 ${f}배)` : ''}`, `${n.split(' ')[line && n !== HIGH.LINE ? 1 : 0]} ${num(p)}`], i, line ? [y + 15, y - 5] : [y - 5, y + 15], line ? [y + 4.5, y + 15] : [y - 5, y + 15, y + 20], goal ? C.fg : C.mu]);
    }
    // 이름은 봉이 없는 곳에: 마지막 봉 오른쪽이 넉넉하면 거기(모자라면 줄인 이름), 좁으면 선이 시작하는 날의 왼쪽(신고가라 그 왼쪽은 비어 있다). 겹치면 다음 높이로, 다 겹치면 적지 않는다
    g.font = `500 13px ${C.font}`;
    for (const [, names, i, right, left, col] of N.sort((x, y) => x[0] - y[0])) {
      const s = names.find(s => g.measureText(s).width <= room) || names[0], w = g.measureText(s).width, x0 = X(i) - 6, at = w > room && x0 - w > 3 && x0 < W, x = at ? x0 : W - 8;
      const y = (at ? left : right).find(y => y > top && y < H - 4 && !T.some(v => Math.abs(v[2] - y) < 16 && v[1] - v[4] < x + 6 && x - w < v[1] + 6)); if (y) T.push([s, x, y, col, w]);
    }
    return T;
  }
  // 주문선과 포지션선
  function level(g, t, iL, iR) {
    const col = C[t.k] || C.mu, q = t.L && t.L.b && !t.L.mkt ? curve(t.L, Math.max(iL, Math.min(t.L.a[0], t.L.b[0])), iR) : [[t.from == null || W < 640 ? 0 : Math.max(0, X(t.from)), Y(t.p)], [W, Y(t.p)]];
    g.strokeStyle = col; g.lineWidth = t.k === 'pos' || t.k === 'hard' ? 1 : 1.5; g.globalAlpha = t.k === 'pos' ? .6 : t.ghost || t.k === 'hard' ? .75 : 1;
    g.setLineDash(t.k === 'hard' ? [2, 4] : t.ghost ? [6, 5] : []);
    run(g, q); g.stroke(); g.setLineDash([]); g.globalAlpha = 1;
    geo.set('t' + t.id, { L: t.L, paths: [q], tag: t, fixed: !t.drag });
  }
  function measure(g) {
    const { a, z } = ruler, x0 = X(a[0]), x1 = X(z[0]), y0 = Y(a[1]), y1 = Y(z[1]), d = z[1] / a[1] - 1, col = d < 0 ? C.dn : C.up, n = Math.abs(z[0] - a[0]);
    g.globalAlpha = .14; g.fillStyle = col; g.fillRect(x0, y0, x1 - x0, y1 - y0); g.globalAlpha = 1; g.strokeStyle = col; g.lineWidth = 1; g.strokeRect(x0, y0, x1 - x0, y1 - y0);
    const s = `${d < 0 ? '−' : '+'}${Math.abs(d * 100).toFixed(1)}%  ${num(Math.abs(z[1] - a[1]))}  ${n}거래일`;
    g.font = `600 13px ${C.font}`; g.textAlign = 'center';
    const w = g.measureText(s).width + 16, cx = Math.max(w / 2 + 4, Math.min(W - w / 2 - 4, (x0 + x1) / 2)), cy = y1 < y0 ? Math.max(20, y1 - 12) : Math.min(H - 12, y1 + 22);
    g.fillStyle = col; g.beginPath(); g.roundRect(cx - w / 2, cy - 15, w, 22, 5); g.fill(); g.fillStyle = '#fff'; g.fillText(s, cx, cy + .5);
  }
  function aim(g) {                                                 // 긋는 동안의 십자
    const { x, y } = pen.cur;
    g.strokeStyle = C.fg; g.globalAlpha = .55; g.lineWidth = 1; g.setLineDash([4, 4]); run(g, [[0, y], [W, y]]); g.stroke(); run(g, [[x, 0], [x, H]]); g.stroke(); g.setLineDash([]); g.globalAlpha = 1;
    g.beginPath(); g.arc(x, y, 5, 0, 7); g.fillStyle = C.bg; g.fill(); g.strokeStyle = C.draw; g.lineWidth = 2; g.stroke();
  }
  function fills(g) {                                               // 체결 자리: 산 봉은 왼쪽, 판 봉은 오른쪽에 작은 회색 세모. 끝이 체결 가격을 가리킨다
    g.fillStyle = C.mu; g.globalAlpha = .8;
    for (const f of st.fills) {
      const y = Y(f.p), d = f.w === 'buy' ? -1 : 1, x = X(f.i) + d;
      if (x < -10 || x > W + 10 || y == null) continue;
      g.beginPath(); g.moveTo(x, y); g.lineTo(x + 7 * d, y - 4); g.lineTo(x + 7 * d, y + 4); g.closePath(); g.fill();
    }
    g.globalAlpha = 1;
  }
  function paint(g, size) {
    W = size.width; H = size.height;
    if (!b || !cols.length) return;
    const v = chart.timeScale().getVisibleLogicalRange();
    if (!v) return;
    geo.clear();
    const iL = dayOf(Math.max(-.5, v.from)) - 1, iR = dayOf(v.to) + 2;
    g.save(); g.lineJoin = 'round';
    const names = rise(g);
    if (!st.hide) pairs(g, iR);
    if (!st.hide) for (const L of st.lines.filter(L => !ORDER[L.k]).sort((x, y) => (x.id === st.sel) - (y.id === st.sel))) shape(g, L, iL, iR);
    if (pen && pen.L && pen.L.b) shape(g, pen.L, iL, iR);
    for (const [s, x, y, col] of names) text(g, s, x, y, col, 'right');
    if (st.live) { const y = Y(st.live.p); if (y != null) { g.strokeStyle = st.live.up ? C.up : C.dn; g.lineWidth = 1; g.globalAlpha = .7; g.setLineDash([1, 3]); run(g, [[0, y], [W, y]]); g.stroke(); g.setLineDash([]); g.globalAlpha = 1; } }
    for (const t of st.tags) if (t.p > 0) level(g, t, iL, iR);
    fills(g);
    if (ruler && ruler.z) measure(g);
    if (pen && pen.cur) aim(g);
    g.restore();
    place();
  }

  // ── 가격축 이름표. 겹치면 위아래로 벌린다
  function labels() {
    axis = [];
    if (!b || !cols.length) return;
    const z = cols[cols.length - 1], put = (p, bg, top, fg) => { const y = Y(p); if (y != null && y > -12 && y < H + 12) axis.push({ y, t: num(p), bg, fg: fg || C.on, top: top || 0 }); };
    for (const t of st.tags) if (t.p > 0) t.k === 'pos' ? put(t.p, C.soft, 0, C.mu) : put(t.p, C[t.k] || C.mu, 1);
    if (!st.hide) for (const L of st.lines) if (!ORDER[L.k] && L.k === 'ref' && (!L.b || L.id === st.sel)) put(L.b ? val(L, upto + 1) : L.a[1], L.col || C.draw);
    if (pen && pen.cur) put(P(pen.cur.y), C.fg, 3);
    if (st.live) put(st.live.p, st.live.up ? C.up : C.dn, 2); else put(z.c, z.c >= z.o ? C.up : C.dn, 2);
    axis.sort((x, y) => x.y - y.y);
    for (let n = 0; n < 6; n++) for (let k = 1; k < axis.length; k++) { const d = 19 - (axis[k].y - axis[k - 1].y); if (d > 0) { const w = axis[k].top === axis[k - 1].top ? .5 : axis[k].top > axis[k - 1].top ? 1 : 0; axis[k - 1].y -= d * w; axis[k].y += d * (1 - w); } }
    fitIn(axis, 19, 10);
  }

  // 벌린 뒤 위아래로 넘친 것을 화면 안으로 밀어 넣는다
  function fitIn(o, gap, edge) {
    for (let k = 0, y = edge; k < o.length; k++, y += gap) { if (o[k].y >= y) y = o[k].y; else o[k].y = y; }
    for (let k = o.length - 1, y = H - edge; k >= 0; k--, y -= gap) { if (o[k].y <= y) y = o[k].y; else o[k].y = y; }
  }
  // ── 주문 꼬리표. 넓으면 오른쪽, 좁으면 왼쪽에 놓고 겹치면 비킨다
  function tags() {
    const want = new Set();
    for (const t of st.tags) {
      want.add(t.id);
      let e = nodes.get(t.id);
      if (!e) {
        e = document.createElement('div'); e.className = 'tag'; e.innerHTML = '<button type="button" class="tx"></button>';
        e.firstChild.addEventListener('pointerdown', ev => { if (ev.button > 0) return; ev.preventDefault(); ev.stopPropagation(); const r = host.getBoundingClientRect(), q = e._t; grab(ev, q.drag ? { L: q.L, part: 'body' } : { L: q.L, tag: q, fixed: true }, ev.clientX - r.left, ev.clientY - r.top); });
        e.firstChild.addEventListener('keydown', ev => { const d = { ArrowUp: 1, ArrowDown: -1 }[ev.key]; if (d && e._t.drag) { ev.preventDefault(); ev.stopPropagation(); nudge(e._t.L, 0, d, ev.shiftKey); } });
        e.firstChild.addEventListener('click', ev => { if (ev.detail) return; if (e._t.L) on.pick(e._t.L); else on.tag(e._t); });   // 키보드로 눌렀을 때만
        over.append(e); nodes.set(t.id, e);
      }
      e._t = t; e.dataset.k = t.k; { const c = 'tag' + (t.ghost ? ' ghost' : '') + (t.drag ? ' drag' : '') + (t.L && t.L.id === st.sel ? ' me' : ''); if (c !== e.className) { e.className = c; e._w = 0; } }
      const s = t.text + '|' + (t.pl == null ? '' : t.plt);
      if (e._s !== s) { e._s = s; e._w = 0; e.firstChild.replaceChildren(t.text, ...(t.pl == null ? [] : [Object.assign(document.createElement('b'), { textContent: t.plt })])); }
      const k = t.btn.map(q => q[0] + q[2]).join();
      if (e._k !== k) { e._k = k; e._w = 0; [...e.children].slice(1).forEach(x => x.remove()); t.btn.forEach((q, n) => { const x = document.createElement('button'); x.type = 'button'; x.className = q[2] || ''; x.textContent = q[0]; if (q[3]) x.setAttribute('aria-label', q[3]); x.addEventListener('pointerdown', ev => ev.stopPropagation()); x.addEventListener('click', ev => { ev.stopPropagation(); e._t.btn[n][1](); }); e.append(x); }); }
    }
    for (const [id, e] of nodes) if (!want.has(id)) { e.remove(); nodes.delete(id); }
  }
  function place() {
    over.style.width = W + 'px'; over.style.height = H + 'px';
    const o = [], left = W < 640;                                     // 좁으면 최근 봉을 가리지 않게 왼쪽에 둔다
    for (const e of nodes.values()) {
      const t = e._t, w = e._w || (e._w = e.offsetWidth || 120), tilt = t.L && t.L.b && !t.L.mkt, x = left && !tilt ? 6 : W - w - (left ? 6 : 34), y = t.p > 0 ? Y(tilt ? val(t.L, dayOf(logical(x + w / 2))) : t.p) : null;   // 기운 주문선은 꼬리표가 선 위에 오게
      if (y == null || y < -6 || y > H + 6) { e.style.visibility = 'hidden'; continue; }
      e.style.visibility = ''; o.push({ e, y, w, x });
    }
    o.sort((p, q) => p.y - q.y);
    if (left) for (let n = 0; n < 5; n++) for (let k = 1; k < o.length; k++) { const d = 27 - (o[k].y - o[k - 1].y); if (d > 0) { o[k - 1].y -= d / 2; o[k].y += d / 2; } }
    if (left) fitIn(o, 27, 15);
    else o.forEach((p, k) => { for (let n = 0; n < 5; n++) { const h = o.slice(0, k).find(q => Math.abs(q.y - p.y) < 27 && p.x < q.x + q.w + 5 && q.x < p.x + p.w + 5); if (!h) break; p.x = h.x - p.w - 6; } if (p.x < 4) p.x = 4; });
    for (const p of o) p.e.style.transform = `translate(${Math.round(p.x)}px,${Math.round(Math.max(2, Math.min(H - 26, p.y - 12.5)))}px)`;
  }

  // ── 잡기: 고른 작도의 점 → 선 몸통 차례로 찾는다
  const far = (x, y, [x1, y1], [x2, y2]) => { const dx = x2 - x1, dy = y2 - y1, l = dx * dx + dy * dy, t = l ? Math.max(0, Math.min(1, ((x - x1) * dx + (y - y1) * dy) / l)) : 0; return Math.hypot(x - x1 - t * dx, y - y1 - t * dy); };
  const held = L => st.lock || L.lock;
  function seek(x, y, tol) {
    const S = st.lines.find(L => L.id === st.sel && !ORDER[L.k]);
    if (S && !st.hide) for (const k of ['c', 'b', 'a']) if (S[k] && (k !== 'a' || S.b) && Math.hypot(X(S[k][0]) - x, Y(S[k][1]) - y) < tol + 7) return { L: S, part: k };
    let best = null, bd = tol;
    for (const G of geo.values()) if (!(G.tag && G.tag.L && G.tag.L.src && !st.hide)) for (const s of G.paths) for (let k = 1; k < s.length; k++) { const d = far(x, y, s[k - 1], s[k]) + (G.tag ? 0 : .5); if (d < bd) { bd = d; best = G; } }
    return best && { L: best.L, part: 'body', fixed: best.fixed, tag: best.tag };
  }
  const snapC = x => Math.max(0, Math.min(cols.length - 1, Math.round(logical(x))));
  // 자석: 봉의 시가, 고가, 저가, 종가 가운데 가까운 곳에 붙는다
  function magnet(x, y, tol) {
    const q = cols[snapC(x)];
    let best = null, bd = st.magnet ? tol : 0;
    for (let i = q.i0; i <= q.i1; i++) { const d = ENG.bar(b, i); if (d) for (const p of st.week ? [d.h, d.l] : [d.h, d.l, d.o, d.c]) { const u = Math.abs(Y(p) - y); if (u < bd) { bd = u; best = [i, p]; } } }
    return best || [q.i1, r2(P(y))];
  }
  function step(L, y) {                                             // 수평 주문선은 전고점과 전저점에 붙는다. 손절은 저점 바로 밑
    let best = null, bd = st.magnet ? 6 : 0;
    for (const v of st.piv) { const d = Math.abs(Y(v.p) - y); if (d < bd) { bd = d; best = v; } }
    return best ? [L.k === 'stop' ? r2(best.p - ENG.R.TUCK * (ENG.atr(b, upto) || 0)) : best.p, best] : [r2(P(y)), null];
  }
  function grab(e, h, x, y) {
    busy = true;
    act = { ...h, x, y, o: h.L && JSON.parse(JSON.stringify(h.L)), moved: false, tol: e.pointerType === 'mouse' ? 9 : 15, id: e.pointerId, drag: h.L && !h.fixed && !(held(h.L) && !ORDER[h.L.k]) };
    if (act.drag && h.L && !h.L.b) act.dy = Y(h.L.a[1]) - y;
  }
  function pull(x, y) {
    const d = act, L = d.L;
    if (!d.moved && Math.hypot(x - d.x, y - d.y) < 3) return;
    d.moved = true;
    if (!d.drag) return;
    y = Math.max(2, Math.min(H - 2, y)); x = Math.max(0, Math.min(W, x));
    if (d.part === 'body' && !L.b) { const [p, s] = step(L, Math.max(2, Math.min(H - 2, y + d.dy))); L.a = [L.a[0], p]; L.at = s ? [s.i, s.w] : null; }
    else if (d.part === 'body') {
      const k = P(y) / P(Math.max(2, Math.min(H - 2, d.y))), ks = ['a', 'b', 'c'].filter(q => d.o[q]), n = Math.round((logical(x) - logical(d.x)) * (st.week ? 5 : 1)), n1 = Math.max(Math.min(0, b.s - Math.min(...ks.map(q => d.o[q][0]))), Math.min(Math.max(0, upto - Math.max(...ks.filter(q => L.k !== 'rr' || q === 'a').map(q => d.o[q][0]))), n));   // 손익비 상자의 오른쪽 끝은 마지막 봉을 넘어도 된다
      for (const q of ks) L[q] = [d.o[q][0] + n1, r2(d.o[q][1] * k)];
    } else if (L.k === 'rr') bracket(L, d.part, x, y, d.tol);
    else {
      const q = L.k === 'tri' && logical(x) > cols.length - .5 ? [Math.round(dayOf(logical(x))), r2(P(y))] : magnet(x, y, d.tol), o = d.part === 'a' ? 'b' : 'a';
      if (d.part !== 'c' && L.k !== 'rect' && L.k !== 'tri' && q[0] === L[o][0]) return;
      L[d.part] = q;
    }
    on.edit(L, false); req();
  }
  // 손익비 상자의 점: a 진입가, b 목표가와 상자 너비, c 손절가. 손절가 < 진입가 < 목표가를 지킨다
  function bracket(L, k, x, y, tol) {
    const p = logical(x) > cols.length - .5 ? r2(P(y)) : magnet(x, y, tol)[1], i0 = L.a[0];
    if (k === 'a') L.a = [i0, r2(Math.max(L.c[1] * 1.002, Math.min(L.b[1] * .998, p)))];
    else if (k === 'b') L.b = [Math.max(i0 + 2, Math.round(dayOf(logical(x)))), r2(Math.max(p, L.a[1] * 1.002))];
    else L.c = [i0, r2(Math.min(p, L.a[1] * .998))];
  }
  function plan([i, e]) {                                           // 첫 모양: 손절은 전저점 바로 아래, 목표는 손절 폭의 두 배
    const q = ENG.stopFor(b, Math.max(b.s + 1, i), e).p, z = q > 0 && q < e * .998 ? q : e * .93;
    return { k: 'rr', a: [i, e], b: [Math.max(i + 3, Math.round(dayOf(logical(Math.min(X(i) + Math.min(170, W * .3), Math.max(X(i) + 40, W - 50)))))), r2(e + 2 * (e - z))], c: [i, r2(z)] };
  }
  function nudge(L, dx, dy, big) {
    const m = 1 + (big ? .005 : .001) * dy;
    if (L.k === 'rr' && L.a[0] + dx > upto) dx = 0;
    for (const q of ['a', 'b', 'c']) if (L[q]) { const i = L[q][0]; L[q] = [Math.max(Math.min(b.s, i), L.k === 'rr' ? i + dx : Math.min(Math.max(upto, i), i + dx)), r2(L[q][1] * m)]; }
    L.at = null; stretch(); on.edit(L, true); req();
  }

  // ── 긋기. 마우스는 누른 자리에, 손가락은 십자를 끌어 맞춘 뒤 톡 치면 찍힌다
  function tool(k) {
    pen = k ? { k, n: 0, L: null, cur: null } : null; ruler = null;
    host.classList.toggle('pen', !!k); on.tool(k, 0); req();
    if (k && touched && b) { move1(W * (st.narrow ? .55 : .6), H * .45, 20); }
  }
  function move1(x, y, tol) {
    x = Math.max(0, Math.min(W, x)); y = Math.max(2, Math.min(H - 2, y));
    const p = magnet(x, y, tol), one = pen.k === 'line';
    pen.at = [x, y]; pen.p = p; pen.cur = { x: one ? x : X(p[0]), y: Y(p[1]) };
    if (pen.L) { if (pen.n === 1) { pen.L.b = p[0] === pen.L.a[0] && pen.k !== 'rect' ? [p[0] + (p[0] < upto ? 1 : -1), p[1]] : p; } else pen.L.c = p; }
    if (pen.k === 'rule' && ruler && !ruler.done) ruler.z = p;
    req();
  }
  function dot() {
    const p = pen.p;
    if (!p) return;
    if (pen.k === 'rule') { if (!ruler) ruler = { a: p, z: p }; else { ruler.z = p; ruler.done = true; pen = null; host.classList.remove('pen'); on.tool(null); } req(); return; }
    if (pen.k === 'line') { done({ k: 'ref', a: p, b: null }); return; }
    if (pen.k === 'rr') { done(plan(p)); return; }
    if (!pen.n) { pen.L = { id: '_', k: KIND[pen.k], ...(pen.k === 'ext' ? { ext: true } : pen.k === 'chan2' ? { two: true } : {}), a: p, b: [p[0] < upto ? p[0] + 1 : p[0] - 1, p[1]] }; pen.n = 1; on.tool(pen.k, 1); req(); return; }
    if (pen.n === 1) {
      if (p[0] === pen.L.a[0]) return;
      pen.L.b = p;
      if (!THREE[pen.k]) { done(pen.L); return; }
      if (touched) { pen.L.c = pen.L.k === 'chan' ? opposite(pen.L) : back(pen.L); done(pen.L); return; }   // 손가락으로는 셋째 점을 알아서 찍고, 끌어서 고친다
      pen.n = 2; on.tool(pen.k, 2); return;
    }
    pen.L.c = p; done(pen.L);
  }
  function done(L) { pen = null; host.classList.remove('pen'); on.tool(null); on.make(L); req(); }
  function opposite(L) {                                            // 채널 반대쪽: 두 점을 이은 선에서 가장 먼 고점이나 저점
    let c = null, g = 0;
    for (let i = Math.min(L.a[0], L.b[0]); i <= upto; i++) { const d = ENG.bar(b, i); if (!d) continue; const v = val(L, i); for (const p of [d.h, d.l]) { const u = Math.abs(Math.log(p / v)); if (u > g) { g = u; c = [i, p]; } } }
    if (c && L.two) { const v = val(L, c[0]); c[1] = r2(v * Math.sqrt(c[1] / v)); }      // 2단이면 가장 먼 점이 바깥 선에 오게, 가운데 선은 그 절반에
    return c || [L.b[0], r2(L.b[1] * 1.05)];
  }

  function back(L) {                                                // 추세 기반 피보나치의 셋째 점: 둘째 점 뒤로 가장 깊이 되돌린 자리
    const up = L.b[1] > L.a[1];
    let c = null;
    for (let i = Math.max(L.a[0], L.b[0]) + 1; i <= upto; i++) { const d = ENG.bar(b, i), p = d && (up ? d.l : d.h); if (d && (!c || (up ? p < c[1] : p > c[1]))) c = [i, p]; }
    return c || [upto, ENG.lastClose(b, upto)];
  }

  function listen() {
    const spot = e => { const r = host.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
    host.addEventListener('pointerdown', e => {
      touched = e.pointerType !== 'mouse';
      if (rest) { clearTimeout(rest); rest = 0; busy = false; }          // 아주 빨리 다시 눌러도 놓치지 않는다
      if (e.button > 0 || !b || busy) return;
      const [x, y] = spot(e), t = touched;
      if (x > W || y > H) return;
      if (pen) {
        busy = true; pen.id = e.pointerId; pen.t = Date.now(); pen.s = [x, y]; pen.far = 0;
        if (t) pen.o = pen.at || [W * .55, H * .45]; else { move1(x, y, 10); if (!pen.n || pen.k !== 'line') pen.first = !pen.n && !ruler; dot(); }
        return;
      }
      if (ruler) { ruler = null; req(); }
      const h = seek(x, y, t ? 14 : 6);
      // 손가락으로는 고른 선만 바로 끌린다. 차트를 밀다가 선이 딸려 오지 않게
      if (!h || (t && !(h.L && h.L.id === st.sel) && !h.tag)) return;
      if (t && h.tag && !(h.L && h.L.id === st.sel)) return;
      grab(e, h, x, y);
    }, true);
    const free = () => { rest = setTimeout(() => { busy = false; rest = 0; }); };      // 손을 뗀 뒤 따라오는 mouse 사건까지 막고 나서 푼다
    const stop = e => { if (busy) { e.stopPropagation(); if (e.cancelable) e.preventDefault(); } };
    host.addEventListener('mousedown', stop, true); host.addEventListener('touchstart', stop, { capture: true, passive: false });
    addEventListener('pointermove', e => {
      const [x, y] = spot(e);
      if (act && e.pointerId === act.id) { pull(x, y); return; }
      if (!pen) return;
      if (e.pointerType === 'mouse') { if (x >= 0 && y >= 0 && x <= W && y <= H) move1(x, y, 10); }
      else if (busy && e.pointerId === pen.id) { pen.far = Math.max(pen.far, Math.hypot(x - pen.s[0], y - pen.s[1])); if (pen.far > 6) move1(pen.o[0] + x - pen.s[0], pen.o[1] + y - pen.s[1], 17); }
    });
    const up = e => {
      if (act && e.pointerId === act.id) { const d = act; act = null; free(); if (d.moved && d.drag) { stretch(); on.edit(d.L, true); } else if (!d.moved) { if (d.L && !d.tag) on.pick(d.L); else if (d.tag) { if (d.L) on.pick(d.L); else on.tag(d.tag); } } return; }
      if (pen && busy && e.pointerId === pen.id) {
        free();
        const [x, y] = spot(e);
        if (e.pointerType !== 'mouse') { if (pen.far <= 6 && Date.now() - pen.t < 600) dot(); }
        else if (pen.first && Math.hypot(x - pen.s[0], y - pen.s[1]) > 10) { move1(x, y, 10); dot(); }    // 누른 채 끌어도 그어진다
        return;
      }
      if (busy) free();
    };
    addEventListener('pointerup', up); addEventListener('pointercancel', up);
    host.addEventListener('contextmenu', e => { e.preventDefault(); if (touched || !b) return; const [x, y] = spot(e); if (x > W || y > H) return; if (pen) { tool(null); return; } on.menu(r2(P(y)), e.clientX, e.clientY, seek(x, y, 7)); });
  }

  // ── 자료와 화면
  const monday = s => Math.floor((new Date(s + 'T00:00:00Z') / 864e5 + 3) / 7);
  function stretch() {                                              // 주문선과 평단가가 화면 밖으로 나가지 않게
    if (!b) return;
    const c = ENG.lastClose(b, upto), v = [...st.tags.map(t => t.p).filter(x => x > c * .82 && x < c * 1.14), ...(st.live ? [st.live.p, ...(st.live.bar ? [st.live.bar[1], st.live.bar[2]] : [])] : []), ...(st.hide ? [] : st.lines.filter(L => L.k === 'rr').flatMap(L => [L.b[1] * 1.02, L.c[1] * .98]).filter(x => x > c * .6 && x < c * 1.6)),
      ...[st.rise && st.edge ? st.edge.goal.p : 0, ...(st.hide ? [] : st.lines.filter(L => L.k === 'fibx' && L.c && L.b[1] > L.a[1]).map(L => lev(L.c[1], L.a[1], L.b[1], 1)))].filter(x => x > c && x < c * 1.45).map(x => x * 1.03)];      // 아직 남은 목표가와, 내가 그은 추세 기반 피보나치의 1선까지
    extra = v.length ? [Math.min(...v), Math.max(...v)] : null;
    if (cs) cs.applyOptions({});
  }
  function colors() {
    C = { fg: css('--fg'), mu: css('--mu'), bg: css('--bg'), line: css('--line'), up: css('--up'), dn: css('--dn'), draw: css('--draw'), buy: css('--buy'), stop: css('--sl'), take: css('--tp'), hard: css('--sl'), pos: css('--mu'), soft: css('--hv'), on: css('--on'), font: css('--font') };
    if (!chart) return;
    const grid = css('--grid');
    chart.applyOptions({ layout: { background: { type: 'solid', color: C.bg }, textColor: C.mu, fontFamily: C.font, fontSize: 13, panes: { separatorColor: C.line } }, grid: { vertLines: { color: grid }, horzLines: { color: grid } }, rightPriceScale: { borderColor: C.line }, timeScale: { borderColor: C.line }, crosshair: { vertLine: { color: C.mu, labelBackgroundColor: css('--cross') }, horzLine: { color: C.mu, labelBackgroundColor: css('--cross') } } });
    cs.applyOptions({ upColor: C.up, downColor: C.dn, borderUpColor: C.up, borderDownColor: C.dn, wickUpColor: C.up, wickDownColor: C.dn });
    for (const n in ma) ma[n].applyOptions({ color: css('--m' + n) });
    if (rs) rs.applyOptions({ color: C.draw });
    if (b) fill();
  }
  const wd = '일월화수목금토', say = s => { const d = new Date(s + 'T00:00:00Z'); return `${s.slice(0, 4)}년 ${+s.slice(5, 7)}월 ${+s.slice(8)}일 (${wd[d.getUTCDay()]})`; };
  const str = t => typeof t === 'string' ? t : `${t.year}-${String(t.month).padStart(2, '0')}-${String(t.day).padStart(2, '0')}`;
  const tick = (t, k) => { const s = str(t); return k === 0 ? s.slice(0, 4) : k === 1 ? +s.slice(5, 7) + '월' : `${+s.slice(5, 7)}/${+s.slice(8)}`; };

  function init(h, layer, handlers) {
    host = h; over = layer; on = handlers;
    chart = LC.createChart(host, {
      autoSize: true, layout: { attributionLogo: true }, rightPriceScale: { mode: 1, scaleMargins: { top: .1, bottom: .2 } },
      timeScale: { minBarSpacing: .15, lockVisibleTimeRangeOnResize: true, tickMarkFormatter: tick }, crosshair: { mode: 0 },
      localization: { priceFormatter: p => num(p), timeFormatter: t => say(str(t)) },
    });
    cs = chart.addSeries(LC.CandlestickSeries, { priceLineVisible: false, lastValueVisible: false, autoscaleInfoProvider: f => { const r = f(); if (r && extra && r.priceRange) { r.priceRange.minValue = Math.min(r.priceRange.minValue, extra[0]); r.priceRange.maxValue = Math.max(r.priceRange.maxValue, extra[1]); } return r; } });
    vs = chart.addSeries(LC.HistogramSeries, { priceScaleId: 'vol', priceFormat: { type: 'volume' }, lastValueVisible: false, priceLineVisible: false });
    chart.priceScale('vol').applyOptions({ scaleMargins: { top: .85, bottom: 0 } });
    for (const n of MAS) ma[n] = chart.addSeries(LC.LineSeries, { lineWidth: n < 200 ? 1 : 2, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false, autoscaleInfoProvider: () => null });
    const views = [{ zOrder: () => 'top', renderer: () => ({ draw: t => t.useMediaCoordinateSpace(s => paint(s.context, s.mediaSize)) }) }];
    cs.attachPrimitive({
      attached: p => { req = p.requestUpdate; }, detached() {}, updateAllViews: labels, paneViews: () => views,
      priceAxisViews: () => axis.map(a => ({ coordinate: () => a.y, text: () => a.t, textColor: () => a.fg, backColor: () => a.bg })),
      hitTest: (x, y) => { if (pen || !b) return null; const h = seek(x, y, 6); return h ? { cursorStyle: h.fixed ? 'pointer' : h.part !== 'body' ? 'pointer' : h.L.b ? 'move' : 'ns-resize', externalId: h.L ? h.L.id : 'fixed', zOrder: 'top' } : null; },
    });
    chart.subscribeCrosshairMove(p => {
      if (!b) return;
      const n = now(), k = p.logical, live = n && k === (n.same ? cols.length - 1 : cols.length), c = k == null || !p.point ? null : live ? n : cols[k];
      on.hover(c ? { i: c.i1, i0: c.i0, o: c.o, h: c.h, l: c.l, c: c.c, v: c.v, y: k ? cols[k - 1].c : c.o, d: live ? c.d : '' } : null);
      on.cross(p.point && p.point.y <= H && p.point.x <= W && !pen && !act && !(p.point.x > W - 44 && seek(p.point.x, p.point.y, 7)) ? { y: p.point.y, p: r2(P(p.point.y)), x: p.point.x } : null, touched);
    });
    chart.subscribeClick(p => { if (!p.point || !b || pen) return; const h = seek(p.point.x, p.point.y, touched ? 16 : 7); if (!h) on.pick(null); else if (h.L) on.pick(h.L); else on.tag(h.tag); });
    listen();
    new MutationObserver(colors).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme', 'data-kr'] });
    matchMedia('(prefers-color-scheme:dark)').addEventListener('change', colors);
    colors();
  }
  function build() {
    cols = [];
    const e = Math.min(upto - b.s, b.c.length - 1);
    let key = null;
    for (let k = 0; k <= e; k++) {
      const d = { i0: k + b.s, i1: k + b.s, o: b.o[k], h: b.h[k], l: b.l[k], c: b.c[k], v: b.v[k] }, w = st.week ? monday(days[d.i0].d) : k;
      if (w !== key) { cols.push(d); key = w; continue; }
      const q = cols[cols.length - 1];
      q.i1 = d.i0; q.h = Math.max(q.h, d.h); q.l = Math.min(q.l, d.l); q.c = d.c; q.v += d.v;
    }
  }
  const avg = (n, i) => { const k = i - b.s; if (k + 1 < n) return null; let s = 0; for (let j = k - n + 1; j <= k; j++) s += b.c[j]; return s / n; };
  function fill() {
    build();
    const T = c => days[c.i0].d, S = [0];
    for (const x of b.c) S.push(S[S.length - 1] + x);
    cs.setData(cols.map(c => ({ time: T(c), open: c.o, high: c.h, low: c.l, close: c.c })));
    vs.setData(st.vol && b.vol ? cols.map(c => ({ time: T(c), value: c.v, color: css(c.c >= c.o ? '--vu' : '--vd') })) : []);
    for (const n in ma) ma[n].setData(st.ma[n] ? cols.filter(c => c.i1 - b.s + 1 >= n).map(c => { const k = c.i1 - b.s + 1; return { time: T(c), value: (S[k] - S[k - n]) / n }; }) : []);
    if (st.rs && !rs) { rs = chart.addSeries(LC.LineSeries, { lineWidth: 2, priceLineVisible: false, lastValueVisible: true, color: C.draw, priceFormat: { type: 'custom', minMove: .01, formatter: x => x.toFixed(1) } }, 1); try { chart.panes()[1].setHeight(90); } catch { /* 옛 판은 높이를 못 정한다 */ } }
    if (!st.rs && rs) { chart.removeSeries(rs); rs = null; }
    drawn = ''; { const q = now(); if (q) { drawn = [q.t, q.o, q.h, q.l, q.c].join(); cs.update({ time: q.t, open: q.o, high: q.h, low: q.l, close: q.c }); } }
    if (rs) { const z = cols[Math.max(0, cols.length - (st.week ? 52 : 252))], k0 = z.c / days[z.i1].p; rs.setData(cols.map(c => ({ time: T(c), value: 100 * c.c / days[c.i1].p / k0 }))); }
  }
  // 오늘 봉을 마지막 봉 오른쪽에 그린다. 주봉이고 같은 주면 그 주 봉에 합쳐 보인다
  function now() {
    const v = st.live, q = v && v.bar, z = cols[cols.length - 1]; if (!q || !z) return null;
    const o = { o: q[0], h: Math.max(q[1], v.p), l: Math.min(q[2], v.p), c: v.p }, same = st.week && monday(v.d) === monday(days[z.i1].d);
    return same ? { t: days[z.i0].d, i0: z.i0, i1: z.i1, o: z.o, h: Math.max(z.h, o.h), l: Math.min(z.l, o.l), c: o.c, v: z.v, d: v.d, same } : { t: v.d, i0: upto + 1, i1: upto + 1, ...o, v: 0, d: v.d };
  }
  function pulse() {
    const q = now(), k = q ? [q.t, q.o, q.h, q.l, q.c].join() : ''; if (k === drawn) return;
    if (!q || (drawn && drawn.split(',')[0] !== q.t)) { drawn = ''; if (!q) { fill(); return; } fill(); return; }
    drawn = k; cs.update({ time: q.t, open: q.o, high: q.h, low: q.l, close: q.c });
  }
  function view(n) {
    if (n) range = n;
    if (!b) return;
    const w = W || host.clientWidth - 60, k = cols.length, m = Math.min(k, Math.round(st.week ? range / 5 : range)), blank = w < 640 ? 34 : Math.min(190, w * .2), pad = Math.max(2, m * blank / Math.max(80, w - blank));
    chart.priceScale('right').applyOptions({ autoScale: true });
    chart.timeScale().setVisibleLogicalRange({ from: k - m - .5, to: k - 1 + pad });
  }
  // 종목이나 날짜가 바뀌었을 때. keep이면 보던 자리를 지키고 새 봉만큼 옆으로 민다
  function show(data, i, o, keep) {
    const was = keep && b === data ? chart.timeScale().getVisibleLogicalRange() : null, n0 = cols.length, w0 = st.week;
    b = data; upto = i; days = data.cal;
    Object.assign(st, o); build();                                 // 봉 묶음부터 새 종목의 것으로. 아래에서 차트가 부르는 십자선 함수가 앞 종목의 봉을 새 달력으로 읽지 않게(선물과 주식은 달력이 다르다)
    cs.applyOptions({ priceFormat: { type: 'price', precision: st.dec, minMove: 10 ** -st.dec } });
    st.piv = ENG.pivots(b, upto, 260); st.high = o.rise ? HIGH.find(b, upto) : null; st.edge = o.rise ? HIGH.edge(b, upto) : null; st.wait = o.rise ? HIGH.wait(b, upto) : null; st.over = o.rise ? HIGH.over(b, upto) : null; st.trail = o.rise ? HIGH.trail(b, upto) : null;
    chart.priceScale('right').applyOptions({ mode: st.log ? 1 : 0, scaleMargins: { top: st.narrow ? .12 : .13, bottom: st.vol && b.vol ? .2 : .08 } });
    tags(); stretch(); fill();
    if (was && w0 === st.week) { const d = cols.length - n0; chart.timeScale().setVisibleLogicalRange({ from: was.from + d, to: was.to + d }); } else view();
  }
  const clear = () => { if (b) { chart.clearCrosshairPosition(); on.hover(null); on.cross(null, true); } };      // 십자선과 그에 딸린 글을 거둔다
  function sync(o, grow) { Object.assign(st, o); if (b && 'live' in o) pulse(); tags(); if (grow) stretch(); req(); }
  function focus(i0, i1) { const a = colOf(i0), z = colOf(i1), p = Math.max(12, (z - a) * .6); chart.timeScale().setVisibleLogicalRange({ from: a - p, to: Math.min(cols.length + 6, z + p) }); }
  function last() { const c = cols[cols.length - 1], p = cols[cols.length - 2]; return c && { i: c.i1, i0: c.i0, o: c.o, h: c.h, l: c.l, c: c.c, v: c.v, y: p ? p.c : c.o }; }
  const strength = i => { const z = cols[Math.max(0, cols.length - (st.week ? 52 : 252))]; return 100 * ENG.lastClose(b, i) / days[i].p / (z.c / days[z.i1].p); };
  return { last, strength, clear, init, show, sync, view, tool, nudge, focus, avg, lev, num, say, wide, val, r2, ORDER, MAS, opts: st, get pen() { return pen && pen.k; }, get busy() { return !!(act || pen); }, get range() { return range; }, get box() { return [W, H]; }, xy: (i, p) => [X(i), Y(p)] };
})();
