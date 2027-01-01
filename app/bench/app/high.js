// 신고가 선과 그 위의 두 선, 그리고 다섯 점 수렴. 데일리 리포트의 기준(engine/calc.py의 breakout, tri, goal)과 같은 정의라, 고치면 둘을 같이 고친다.
// 신고가 선: 그때까지의 1년 고점이고, 그 뒤 하루 폭 두 배 넘게 눌려 스윙 저점이 나온 가장 최근 고점. 종가로 넘으면 신고가 돌파다
// 0.236과 목표가: 돌파 전 스윙 저점에서 신고가 선까지의 폭을 그 위로 더한 가격(로그). 목표가에 닿았으면 그다음은 1.618, 2.618
// 수렴: 1 고점, 2 저점, 3 고점, 4 저점으로 좁아지다가 다섯째 다리가 윗변을 종가로 넘은 것. 목표가는 첫 폭(1→2)을 뚫은 자리 위로 더한 가격이다(사용자가 옥타에 그은 방법, 2027-01-01)
const HIGH = (() => {
  const PULL = 2, SWING = 3, DAYS = 63, NEAR = 1.1, STEP = [.236, 1, 1.618, 2.618, 4.236], CLOSE = .03, LINE = '신고가 선';

  // t일에 종가로 뚫은 다섯 점 수렴. H, L, C는 로그, a는 전날 하루 폭(로그). 여럿이면 큰 것. 없으면 null
  const LEG = [3.3, 11], TURN = 2.5, TIGHT = .6, FIRST = .6, LEN = [15, 90], SAME = .005;
  function five(H, L, C, a, t) {
    const e = t - 1; let best = null, low = Infinity;
    for (let i2 = e; i2 >= Math.max(20, t - LEN[1]); i2--) {
      const lo = L[i2]; if (lo > low) continue;
      low = lo; if (i2 > e - 4 || L[i2 - 1] < lo || L[i2 - 2] < lo || L[i2 - 3] < lo) continue;      // 2번: 앞 사흘부터 돌파 전까지 가장 낮은 저점
      let i1 = -1, h1 = -Infinity;                                   // 1번: 2번으로 내려오기 시작한 고점
      for (let z = i2 - 1; z >= Math.max(3, i2 - 90) && L[z] >= lo; z--) { if (H[z] > h1) { h1 = H[z]; i1 = z; } else if (h1 - L[z] >= TURN * a) break; }
      const w = h1 - lo; if (i1 < 0 || w < LEG[0] * a || w > LEG[1] * a || i2 - i1 > FIRST * (t - i1) || t - i1 < LEN[0]) continue;
      for (let i4 = i2 + 2; i4 <= e; i4++) {                         // 4번: 2번에서 그은 아랫변이 닿는 저점
        const l4 = L[i4]; if (l4 > L[i4 - 1] || (i4 < e && l4 > L[i4 + 1]) || l4 - lo < .5 * a) continue;
        const m2 = (l4 - lo) / (i4 - i2); let ok = true;
        for (let z = i2 + 1; z <= e && ok; z++) { const y = lo + m2 * (z - i2); if (L[z] < y - .75 * a || C[z] < y - .25 * a) ok = false; }
        if (!ok) continue;
        let i3 = i2 + 1; for (let z = i2 + 2; z < i4; z++) if (H[z] > H[i3]) i3 = z;
        const h3 = H[i3]; if (h3 - lo < 1.2 * a || h3 - l4 < 1.2 * a) continue;
        // 윗변: 1번에서 그어 뒤의 고가를 모두 덮는 선. 뒤에 더 높은 고점이 있으면 그 높이의 수평선. 돌파 직전 사흘의 윗꼬리는 넘어도 되지만 종가가 먼저 넘으면 안 된다
        const f = Math.min(e, Math.max(i4, e - 3)); let top = h1, m1 = -Infinity;
        for (let z = i1 + 1; z <= f; z++) { if (H[z] > top) top = H[z]; m1 = Math.max(m1, (H[z] - h1) / (z - i1)); }
        if (top > h1) m1 = 0;
        const U = z => top + m1 * (z - i1); if (top - h1 > 1.5 * a) continue;
        for (let z = i1 + 1; z <= e && ok; z++) if (C[z] > U(z) + .1 * a || H[z] > U(z) + a) ok = false;
        if (!ok) continue;
        const u3 = U(i3), l3 = lo + m2 * (i3 - i2), gap = U(e) - lo - m2 * (e - i2), u = U(t);
        if (u3 - h3 > .35 * (u3 - l3) + .35 * a || gap > TIGHT * w || gap < -.3 * a || !(C[t] > u + .1 * a)) continue;
        const s = (t - i1) / 10 - 2 * gap / w - .5 * (u3 - h3) / a + Math.min(3, w / a / 4);
        if (!best || s > best.s) best = { s, i: [i1, i2, i3, i4], u, up: U(i1), dn: lo + m2 * (t - i2), w, flat: m1 === 0 };
      }
    }
    return best;
  }
  // 살아 있는 수렴 가운데 가장 큰 것: 석 달 안에 뚫었고, 그 뒤 뚫은 자리 아래로 마감한 적이 없고, 아직 목표가에 닿지 않았다
  function tri(b, upto) {
    const t1 = Math.min(upto - b.s, b.c.length - 1), ln = v => v.map(Math.log), cut = Math.max(0, t1 - 320), H = ln(b.h.slice(cut, t1 + 1)), L = ln(b.l.slice(cut, t1 + 1)), C = ln(b.c.slice(cut, t1 + 1)), n = C.length; let best = null, lowc = Infinity, top = -Infinity;
    for (let t = n - 1; t >= Math.max(120, n - DAYS); t--) {
      top = Math.max(top, H[t]);
      if (C[t] > C[t - 1]) { const k = t - 1 + cut, q = five(H, L, C, ENG.atr(b, k + b.s) / b.c[k], t); if (q && lowc >= q.u && top < q.u + q.w && (!best || q.s > best.s)) best = { ...q, t }; }
      lowc = Math.min(lowc, C[t]);
    }
    if (!best) return null;
    let ok = false; for (let z = best.t; z < n; z++) ok = ok || C[z] >= best.u + .236 * best.w;
    const at = z => z + cut + b.s, [i1, i2, i3, i4] = best.i, X = Math.exp, p = X(best.u);
    return { d: at(best.t), p, k: X(best.w), flat: best.flat, pts: [[at(i1), b.h[i1 + cut]], [at(i2), b.l[i2 + cut]], [at(i3), b.h[i3 + cut]], [at(i4), b.l[i4 + cut]]], up: X(best.up), dn: X(best.dn), step: p * X(.236 * best.w), goal: p * X(best.w), ok };
  }

  function find(b, upto) {
    const H = b.h, L = b.l, C = b.c, t = Math.min(upto - b.s, C.length - 1);
    if (t < 252) return null;
    const A = k => ENG.atr(b, k + b.s);
    const low = z => { if (z < SWING || z > t - SWING) return false; for (let q = 1; q <= SWING; q++) if (!(L[z] < L[z - q] && L[z] <= L[z + q])) return false; return true; };
    // k일에 종가로 넘으면 돌파가 되는 고점: [고점, 돌파 전 스윙 저점, 1년 최고가]
    const peak = (a, k) => {
      const s = k - 252, top = []; let m = 0, mc = 0, w = -1;
      for (let z = s; z < k; z++) top.push(m = Math.max(m, H[z]));
      for (let z = k - 1; z >= s; z--) {
        if (H[z] === top[z - s] && w >= 0 && H[z] - L[w] >= PULL * a) { if (mc > H[z]) return null; let q = k - SWING; while (!(low(q) && H[z] - L[q] >= PULL * a)) q--; return [z, q, m]; }
        mc = Math.max(mc, C[z]);
        if (low(z) && z <= k - SWING && (w < 0 || L[z] < L[w])) w = z;
      }
      return null;
    };
    const next = peak(A(t), t + 1), wait = z => z && H[z[0]] > C[t] && H[z[0]] <= C[t] * NEAR ? { on: false, hi: H[z[0]], j: z[0] + b.s } : null;        // 아직 못 넘은 신고가 선은 가까울 때만
    let r = null, i = t;
    for (; i >= Math.max(252, t - DAYS); i--) { const q = peak(A(i), i); if (q && C[i] > Math.max(H[q[0]], .85 * q[2])) { r = q; break; } }
    if (!r) return wait(next);
    const hi = H[r[0]], lo = L[r[1]];
    for (let z = i; z <= t; z++) if (C[z] < lo) return wait(next);
    if (C[t] < hi) return { on: false, hi, j: r[0] + b.s };                          // 넘었다가 그 아래로 되밀림
    if (next && next[0] >= i) return wait(next);                                     // 다시 뚜렷하게 눌려 새 신고가 선이 생김
    const T = tri(b, upto), same = T && Math.abs(Math.log(Math.round(100 * T.p) / 100 / hi)) <= SAME && Math.abs(T.d - b.s - i) <= 3, wide = same ? T.k : hi / lo;      // 신고가 선이 곧 수렴의 윗변이면(옥타) 폭은 수렴의 첫 폭이다
    let top = 0, ok = false; const c = STEP.concat(5.236, 6.236, 7.236, 8.236).map(k => [k, hi * wide ** k]);
    for (let z = i; z <= t; z++) { top = Math.max(top, H[z]); ok = ok || C[z] >= Math.round(100 * c[0][1]) / 100; }
    const g = c.slice(1).find(q => top < Math.round(100 * q[1]) / 100) || c[c.length - 1];
    const low1 = T && !same && T.goal > hi;                                           // 더 낮은 곳에서 먼저 뚫은 수렴의 목표가가 남아 있으면 그것을 쓴다(아리스타)
    return { on: true, hi, lo, j: r[0] + b.s, i: i + b.s, ok, tri: T, same: !!same, lines: [['0.236', c[0][1]], ['목표가', low1 ? T.goal : g[1]]] };
  }

  // 그을 선: [이름, 가격, 시작하는 날, 이미 지난 선인가]. 수렴의 폭으로 그은 것은 '수렴', 돌파 전 스윙 저점에서 그은 것은 '신고가'를 앞에 붙인다
  function list(q, T) {
    const o = [];
    if (q && q.on) q.lines.forEach(([n, p], k) => { const t = q.tri && (q.same || (k && p === q.tri.goal)); if (!t || T) o.push([(t ? '수렴 ' : '신고가 ') + n, p, t ? q.tri.d : q.i, !k && q.ok]); });
    else if (T) o.push(['수렴 0.236', T.step, T.d, T.ok], ['수렴 목표가', T.goal, T.d, false]);
    if (q) o.push([LINE, q.hi, q.j]);
    return o;
  }
  // 내가 이미 같은 수렴에 추세 기반 피보나치를 그어 두었나. 그러면 내 것만 보이게 한다
  const mine = (T, fibs) => fibs.some(L => L.a && L.b && L.c && L.b[1] > L.a[1] && Math.abs(Math.log(L.c[1] / T.p)) <= .04 && Math.abs(Math.log(L.c[1] * L.b[1] / L.a[1] / T.goal)) <= .05);

  // 내가 그은 추세 기반 피보나치의 0.236과 목표가(1, 닿았으면 그다음)가 저절로 그은 선과 겹치는 자리
  function meet(b, upto, lines, fibs) {
    const o = [], got = [];
    for (const L of fibs) {
      if (!L.a || !L.b || !L.c || !(L.b[1] > L.a[1]) || L.c[0] > upto) continue;
      const at = f => L.c[1] * (L.b[1] / L.a[1]) ** f; let top = 0;
      for (let k = Math.max(0, L.c[0] - b.s); k <= Math.min(upto - b.s, b.c.length - 1); k++) top = Math.max(top, b.h[k]);
      const g = [1, 1.618, 2.618].find(f => top < at(f)) || 4.236;
      for (const f of new Set([.236, 1, g])) got.push([f, at(f), L.c[0]]);
    }
    for (const [n, p, i] of lines) {
      const m = got.filter(v => Math.abs(Math.log(v[1] / p)) <= CLOSE).sort((x, y) => Math.abs(Math.log(x[1] / p)) - Math.abs(Math.log(y[1] / p)))[0];
      if (m) o.push({ n, f: m[0], a: Math.min(p, m[1]), z: Math.max(p, m[1]), i: Math.max(m[2], i) });
    }
    return o;
  }
  return { find, meet, tri, five, list, mine, LINE };
})();
if (typeof module !== 'undefined') module.exports = HIGH;
