// 신고가 선과 그 위의 두 선. 데일리 리포트의 돌파 기준(engine/calc.py의 breakout)과 같은 정의라, 고치면 둘을 같이 고친다.
// 신고가 선: 그때까지의 1년 고점이고, 그 뒤 하루 폭 두 배 넘게 눌려 스윙 저점이 나온 가장 최근 고점. 종가로 넘으면 신고가 돌파다
// 0.236과 목표가: 돌파 전 스윙 저점에서 신고가 선까지의 폭을 그 위로 더한 가격(로그). 목표가에 닿았으면 그다음은 1.618, 2.618
const HIGH = (() => {
  const PULL = 2, SWING = 3, DAYS = 63, NEAR = 1.1, STEP = [.236, 1, 1.618, 2.618, 4.236], CLOSE = .03;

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
    let top = 0, ok = false; const c = STEP.concat(5.236, 6.236, 7.236, 8.236).map(k => [k, hi * (hi / lo) ** k]);
    for (let z = i; z <= t; z++) { top = Math.max(top, H[z]); ok = ok || C[z] >= Math.round(100 * c[0][1]) / 100; }
    const g = c.slice(1).find(q => top < Math.round(100 * q[1]) / 100) || c[c.length - 1];
    return { on: true, hi, lo, j: r[0] + b.s, i: i + b.s, ok, lines: [['0.236', c[0][1]], ['목표가', g[1]]] };
  }

  // 내가 그은 추세 기반 피보나치의 0.236과 목표가(1, 닿았으면 그다음)가 신고가의 선과 겹치는 자리
  function meet(b, upto, q, fibs) {
    const o = [];
    if (!q) return o;
    const mine = [];
    for (const L of fibs) {
      if (!L.a || !L.b || !L.c || !(L.b[1] > L.a[1]) || L.c[0] > upto) continue;
      const at = f => L.c[1] * (L.b[1] / L.a[1]) ** f; let top = 0;
      for (let k = Math.max(0, L.c[0] - b.s); k <= Math.min(upto - b.s, b.c.length - 1); k++) top = Math.max(top, b.h[k]);
      const g = [1, 1.618, 2.618].find(f => top < at(f)) || 4.236;
      for (const f of new Set([.236, 1, g])) mine.push([f, at(f), L.c[0]]);
    }
    for (const [n, p] of [['신고가 선', q.hi], ...(q.lines || []).map(([n, p]) => ['신고가 ' + n, p])]) {
      const m = mine.filter(v => Math.abs(Math.log(v[1] / p)) <= CLOSE).sort((x, y) => Math.abs(Math.log(x[1] / p)) - Math.abs(Math.log(y[1] / p)))[0];
      if (m) o.push({ n, f: m[0], a: Math.min(p, m[1]), z: Math.max(p, m[1]), i: Math.max(m[2], q.i || q.j) });
    }
    return o;
  }
  return { find, meet };
})();
if (typeof module !== 'undefined') module.exports = HIGH;
