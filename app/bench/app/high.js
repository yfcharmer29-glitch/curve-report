// 뚫은 선과 그 위의 두 자리. 수렴이든 박스든 신고가든 똑같다(2027-01-01 사용자가 정함). 데일리 리포트의 기준(engine/calc.py의 edge, breakout, tri, waiting)과 같은 정의라, 고치면 둘을 같이 고친다.
//   종가가 선을 넘으면 1차, 종가가 0.236을 넘으면 비중 추가, 종가가 다시 안으로 들어오면 손절, 목표가는 뚫은 자리에서 모양의 높이만큼 위(로그). 목표가에 닿았으면 같은 높이만큼 한 번 더
// 신고가 선: 그때까지의 1년 고점이고, 그 뒤 하루 폭 두 배 넘게 눌려 스윙 저점이 나온 가장 최근 고점. 높이는 그 고점에서 그 뒤의 가장 낮은 저점까지
// 수렴: 1 고점, 2 저점, 3 고점, 4 저점으로 오르내리다가 다섯째 다리가 윗변을 종가로 넘은 것. 윗변은 내려오거나 평평하고 아랫변은 올라오거나 평평하다(박스도 여기에 든다). 높이는 1번 고점에서 2번 저점까지
//   선은 봉의 몸통과 꼬리 끝 사이에서 가장 많은 고점(저점)에 닿는 자리에 긋는다(2027-01-02 사용자가 정함: '꼭 선을 꼬리에 그릴 필요는 없어. 더 잘 맞는 쪽으로 캔들과 꼬리 끝 사이에 그으면 돼'). 첫 점은 꼬리 끝에서 시작하고, 뚫었는지는 종가로만 본다
//   가장 큰 그림부터 본다(2027-01-02 사용자가 정함: '더 큰 유효한 그림이 있으면 그걸 봐야 해'). 안쪽의 작은 수렴은 큰 수렴의 윗변을 넘기 전까지 뚫은 것으로 치지 않는다
// 어느 모양으로 재나: 목표가가 남은 수렴이 먼저고, 없으면 신고가의 모양이다. 둘 다 닿았으면 나중에 뚫은 것. 살아 있는 선이 없으면 아직 안 뚫린 가장 큰 수렴(wait)
const HIGH = (() => {
  const PULL = 2, SWING = 3, DAYS = 63, NEAR = 1.1, OK = .236, LINE = '신고가 선', EDGE = '수렴 윗변';
  const ENTRY = true;                                                // 수렴의 윗변을 뚫은 것도 1차로 볼까. false면 신고가를 넘을 때까지 기다리고, 수렴은 높이를 재는 데만 쓴다. engine/rules.py의 TRI_ENTRY와 함께 바꾼다
  // 아래 배수는 engine/rules.py의 TRI_*와 같다. 적지 않은 것은 모두 하루 폭의 몇 배
  const LOOK = 252, DEEP = 126, LEAST = 15, LEG = 3.3, HALF = .5, LEGS = [1.2, .236], TOP = 1.5, CLOSE = .35, TOUCH = .15, MEET = 2, CUT = .25, SAME = .005;
  const r2 = p => Math.round(100 * p) / 100;

  // 수렴을 가장 큰 그림부터 찾는다. H, L, C는 로그, U, D는 몸통의 위끝과 아래끝(로그), a는 그날 하루 폭(로그). t0부터 마지막 봉까지 하루씩 지나간다. engine/calc.py의 _shapes와 한 줄씩 같다
  //   1번: 앞뒤 이틀보다 높은 고점. 1년 안에서 가장 앞선 것부터 / 2번: 1번 뒤로 가장 낮은 저점. 반년 안 / 3번: 2번 뒤에 윗변에 가까이 간 고점 / 4번: 3번 뒤의 저점
  //   윗변: 1번의 꼬리 끝에서 그 뒤 고점의 꼬리 끝이나 몸통 끝으로 그은 선, 또는 수평선. 종가가 넘은 적이 없고 몸통을 CUT보다 깊이 자르지 않는다. 가장 많은 고점에 닿는 것을 쓰고(몸통 끝과 꼬리 끝 사이를 지나면 닿은 것), 같으면 위의 것. 두 번은 닿아야 선이다
  //   아랫변: 2번의 꼬리 끝에서 4번의 꼬리 끝이나 몸통 끝으로 그은 선. 고르는 법은 같고, 같으면 가격에 가까운 것
  // 돌려주는 값: [뚫은 것들, 아직 안 뚫린 가장 큰 모양]. 모양: i 네 점의 봉, q 윗변이 닿은 고점의 봉들, b 윗변의 시작값, s 기울기, y 마지막 값, m 아랫변의 기울기, w 높이 / t 뚫은 봉, u 뚫은 자리, end 안으로 돌아온 봉(살아 있으면 -1)
  function shapes(H, L, C, U, D, a, t0) {
    const n = C.length, out = [], TH = [], TL = [], s0 = Math.max(0, t0 - LOOK - 1); let P = [];      // P: 1번 후보 { p 봉, hp 고점, lo 그 뒤로 가장 낮은 저점, i2 그 봉, top 그 뒤로 가장 높은 고가, sl 비스듬한 윗변의 가장 가파른 기울기, fl 평평한 윗변의 가장 낮은 높이, live 살아 있는 돌파, dead }
    const peak = (z, e) => H[z] >= H[z - 1] && H[z] >= H[z - 2] && (z + 1 > e || H[z] >= H[z + 1]) && (z + 2 > e || H[z] >= H[z + 2]), dip = (z, e) => L[z] <= L[z - 1] && L[z] <= L[z - 2] && (z + 1 > e || L[z] <= L[z + 1]) && (z + 2 > e || L[z] <= L[z + 2]);
    const meet = (T, lo, hi, tip, body, b, s, p, sg) => {            // 선이 몸통 끝과 꼬리 끝 사이를 지나는 꺾인 점들. 세 봉 안에 붙은 것은 하나로 센다
      const o = []; let last = -9, got = false;
      for (const z of T) {
        if (z < lo) continue; if (z > hi) break;
        got = got && z - last < 3; last = z; const v = b + s * (z - p), e = TOUCH * a[z];
        if (!got && sg * (v - tip[z]) <= e && sg * (body[z] - v) <= e) { got = true; o.push(z); }
      }
      return o;
    };
    const tops = (v, e) => {                                         // 1번에서 그을 수 있는 윗변들. 많이 닿는 것부터, 같으면 위의 것부터
      const o = [], S = new Set(), { p, hp } = v;
      for (const j of TH) {
        if (j < p + 2) continue;
        for (const y of [H[j], ...(H[j] - U[j] >= .05 * a[j] ? [U[j]] : []), ...(U[j] <= hp && hp <= H[j] ? [hp] : [])]) {
          const [b, s] = y >= hp ? [y, 0] : [hp, (y - hp) / (j - p)], k = b + '|' + s; if (S.has(k) || !(s === 0 ? b >= v.fl : s >= v.sl)) continue;
          S.add(k); const q = meet(TH, p, e, H, U, b, s, p, 1); if (q.length >= MEET) o.push([b + s * (e - p), b, s, q]);
        }
      }
      return o.sort((x, y) => y[3].length - x[3].length || y[0] - x[0] || x[1] - y[1] || x[2] - y[2]);
    };
    const good = (v, e) => {                                         // e일까지의 봉으로 모양이 성립하나
      const { p, hp, lo, i2 } = v, w = hp - lo, ae = a[e]; if (i2 > e - 3 || !(w >= LEG * ae)) return null;
      const T = tops(v, e); if (!T.length) return null;
      const top = [], low = [], n2 = new Map(); let lim = Infinity;  // lim: 몸통을 깊이 자르지 않는 아랫변의 가장 가파른 기울기
      for (let z = i2 + 1; z <= e; z++) { lim = Math.min(lim, (D[z] + CUT * a[z] - lo) / (z - i2)); if (z < e && peak(z, e)) top.push(z); if (z > i2 + 1 && dip(z, e)) low.push(z); }
      for (const [y, b, s, q] of T) {
        if (y - lo < HALF * w) continue;                             // 윗변이 높이의 절반보다 아래로 내려왔으면 하락 추세선이다. 다음 선을 본다
        const u = z => b + s * (z - p);
        for (const [, z3] of top.filter(z => u(z) - H[z] <= CLOSE * (u(z) - lo)).map(z => [Math.max(0, u(z) - H[z]), z]).sort((x, y) => x[0] - y[0] || x[1] - y[1])) {      // 윗변에 가장 가까이 간 고점부터, 아랫변이 그어지는 첫 것이 3번이다
          let best = null;
          for (const j of low) {
            if (j <= z3 || H[z3] - L[j] < Math.max(LEGS[0] * ae, LEGS[1] * w)) continue;
            for (const x of [L[j], D[j]]) {
              const m = (x - lo) / (j - i2), dn = lo + m * (e - i2); if (!(m >= 0 && m <= lim && y - dn >= 0 && y - dn <= w)) continue;
              if (!n2.has(m)) n2.set(m, meet(TL, i2, e, L, D, lo, m, i2, -1).length); const k = n2.get(m);
              if (!best || k > best[0] || k === best[0] && dn > best[1]) best = [k, dn, j, m];
            }
          }
          if (best) return { i: [p, i2, z3, best[2]], q, b, s, y, m: best[3], w };
        }
      }
      return null;
    };
    const first = e => {                                             // e일까지 성립한 가장 큰 모양. 살아 있는 돌파가 있으면, 그날까지 2번을 찍은 더 작은 모양은 그 안의 것이라 보지 않는다
      let until = -1;
      for (const v of P) {
        if (v.p > e + 1 - LEAST) break;
        if (v.live) until = Math.max(until, v.live.t); else if (!v.dead && v.p >= e - LOOK && v.i2 > until && v.i2 > e - DEEP) { const z = good(v, e); if (z) return [v, z]; }
      }
      return [null, null];
    };
    const body = z => { const v = U[z] - CUT * a[z]; return v > C[z] ? v : C[z]; };      // 윗변은 그날 이 값보다 아래로 지나갈 수 없다
    for (let t = s0; t < n; t++) {
      const c = C[t], h = H[t], l = L[t], k = t - 2;
      if (t >= t0) {
        for (const v of P) if (v.live && c < v.live.u) { v.live.end = t; v.live = null; }
        if (P.some(v => !v.live && !v.dead && (c > v.fl || v.sl <= 0 && c > v.hp + v.sl * (t - v.p)))) {      // 오늘 종가가 넘은 선이 있을 수 있는 날만 모양을 따져 본다
          const [v, z] = first(t - 1); if (z && c > z.b + z.s * (t - v.p)) out.push(v.live = { ...z, t, u: z.b + z.s * (t - v.p), end: -1 });
        }
      }
      const turn = k >= s0 + 2 && peak(k, t), x = body(t); if (turn) TH.push(k); if (k >= s0 + 2 && dip(k, t)) TL.push(k);
      for (const v of P) {
        if (v.dead) continue;
        if (l < v.lo) { v.lo = l; v.i2 = t; v.dead = v.top > v.hp; }      // 새 저점이 나왔는데 그 앞에 1번보다 높은 고가가 있었으면, 1번은 이 모양의 시작이 아니다
        v.top = Math.max(v.top, h); v.dead = v.dead || v.top > v.hp + TOP * a[t]; v.sl = Math.max(v.sl, (x - v.hp) / (t - v.p)); v.fl = Math.max(v.fl, x);
      }
      P = P.filter(v => v.live || !v.dead && v.p >= t - LOOK);
      if (turn) { const i = L[k + 1] <= L[k + 2] ? k + 1 : k + 2, x1 = body(k + 1), x2 = body(k + 2); P.push({ p: k, hp: H[k], lo: L[i], i2: i, top: Math.max(H[k + 1], H[k + 2]), sl: Math.max(x1 - H[k], (x2 - H[k]) / 2), fl: Math.max(x1, x2), live: null, dead: false }); }
    }
    return [out, first(n - 1)[1]];
  }
  const lowAt = (L, z, n) => { if (z < SWING || z > n - 1 - SWING) return false; for (let q = 1; q <= SWING; q++) if (!(L[z] < L[z - q] && L[z] <= L[z + q])) return false; return true; };
  // base 위로 높이(비율 k)의 0.236, 1, 2, 3…배: f 몇 배, p 가격, d 종가로 넘은 봉, hit 장중에라도 닿은 봉(없으면 -1). 안 닿은 목표가가 하나, 종가로 못 넘은 선이 둘 나올 때까지
  function steps(b, base, k, s, t) {
    for (let o = [], n = 0; ; n++) {
      const f = n || OK, p = r2(base * k ** f); let d = -1, hit = -1;
      for (let z = s; z <= t; z++) { if (hit < 0 && b.h[z] >= p) hit = z; if (b.c[z] >= p) { d = z; break; } }
      o.push({ f, p, d, hit }); if (o.filter(v => v.d < 0).length > 1 && o.some((v, i) => i && v.hit < 0)) return o;
    }
  }
  // 목표가 p까지 갔나: [상태, 할 일을 마친 봉]. 0 아직, 1 닿았음, 2 닿은 뒤 하루 폭 두 배 넘게 눌려 스윙 저점이 나왔음. 2면 할 일을 마친 수렴이라, 그다음은 새로 생긴 모양으로 본다
  function spent(b, A, t, t1, p) {
    let top = 0, hit = 0;
    for (let z = t; z <= t1; z++) { top = Math.max(top, b.h[z]); if (b.h[z] >= p) hit = 1; if (hit && lowAt(b.l, z, t1 + 1) && top - b.l[z] >= PULL * A(z)) return [2, z]; }
    return [hit, t1 + 1];
  }
  // [뚫은 자리를 지키고 있는 가장 큰 수렴(목표가가 남은 것), 닿았지만 아직 뚜렷하게 눌리지 않은 것까지, 할 일을 마친 것까지, 아직 안 뚫린 가장 큰 수렴]
  //   더 큰 수렴이 아직 안 뚫렸으면 앞의 둘은 null이다. 뚫은 것이 더 크고 목표가도 남았으면 넷째가 null이다
  function tris(b, upto) {
    const t1 = Math.min(upto - b.s, b.c.length - 1), cut = Math.max(0, t1 - 400), ln = v => v.slice(cut, t1 + 1).map(Math.log), H = ln(b.h), L = ln(b.l), C = ln(b.c), O = ln(b.o), n = C.length, A = k => ENG.atr(b, k + b.s), a = C.map((_, i) => i + cut < 19 ? NaN : A(i + cut) / b.c[i + cut]), X = Math.exp, at = z => z + cut + b.s;
    const [out, F] = shapes(H, L, C, C.map((c, i) => Math.max(c, O[i])), C.map((c, i) => Math.min(c, O[i])), a, n - 1 - 2 * DAYS), o = out.filter(v => v.end < 0 && v.t >= n - DAYS).map(v => [v, spent(b, A, v.t + cut, t1, r2(X(v.u + v.w)))[0]]).sort((x, y) => x[0].i[0] - y[0].i[0]);
    const best = [0, 1, 2].map(s => (o.find(v => v[1] <= s) || [null])[0]), big = F && !(best[0] && best[0].i[0] < F.i[0]);
    if (big) for (const s of [0, 1]) if (best[s] && best[s].i[0] >= F.i[0]) best[s] = null;
    const shape = (v, t) => { const [i1, i2, i3, i4] = v.i; return { k: X(v.w), flat: v.s === 0, pts: [[at(i1), b.h[i1 + cut]], [at(i2), b.l[i2 + cut]], [at(i3), b.h[i3 + cut]], [at(i4), b.l[i4 + cut]]], up0: [at(i1), X(v.b)], on: v.q.map(at), low0: [at(i2), b.l[i2 + cut]], dn: X(L[i2] + v.m * (t - i2)) }; };
    const done = new Map(best.filter(Boolean).map(v => [v, { ...shape(v, v.t), d: at(v.t), p: X(v.u), steps: steps(b, X(v.u), X(v.w), v.t + cut, t1) }]));
    return [...best.map(v => v && done.get(v)), big ? { ...shape(F, n - 1), d: at(n - 1), now: X(F.y), p: X(F.b + F.s * (n - F.i[0])) } : null];
  }
  const tri = (b, upto, seen = 0) => tris(b, upto)[seen];
  // 살아 있는 선이 없는 종목의, 아직 안 뚫린 가장 큰 수렴. p 다음 거래일의 윗변(종가가 넘으면 1차), now 마지막 거래일의 윗변, dn 마지막 거래일의 아랫변
  const wait = (b, upto) => edge(b, upto) ? null : tris(b, upto)[3];

  // 신고가 선. on이면 종가로 넘은 뒤 그 위에 있는 것: hi 넘은 고점, j 그 날, i 넘은 봉, bot 그 고점 뒤로 가장 낮은 저점 [날, 가격], steps 그 모양으로 잰 선. on이 아니면 넘을 선만
  function find(b, upto) {
    const H = b.h, L = b.l, C = b.c, t = Math.min(upto - b.s, C.length - 1);
    if (t < 252) return null;
    const A = k => ENG.atr(b, k + b.s), low = z => lowAt(L, z, t + 1);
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
    let w = r[0]; for (let z = r[0]; z < i; z++) if (L[z] < L[w]) w = z;
    return { on: true, hi, lo, j: r[0] + b.s, i: i + b.s, bot: [w + b.s, L[w]], k: hi / L[w], steps: steps(b, hi, hi / L[w], i, t) };
  }

  // 지금 쓸 선 하나와 그 위의 두 자리. 없으면 null. name, p 선의 가격, d 처음 종가로 넘은 날, from 그 가격이 시작하는 날, T 높이를 잰 수렴(없으면 신고가의 모양), steps, goal 아직 안 닿은 첫 목표가, ok 0.236을 넘었나, wait 아직 못 넘은 신고가 선
  function edge(b, upto) {
    const q = find(b, upto), [T0, T1] = tris(b, upto), on = q && q.on;
    const T = on ? T0 || (T1 && q.steps[1].hit >= 0 && T1.d > q.i ? T1 : null) : ENTRY ? T0 || T1 : null; if (!on && !T) return null;
    const tr = !on || !!T && Math.log(r2(T.p) / q.hi) > SAME, s = T ? T.steps : q.steps, base = T ? T.p : q.hi, k = T ? T.k : q.k;
    return { name: tr ? EDGE : LINE, p: tr ? r2(T.p) : q.hi, d: tr ? T.d : q.i, from: tr ? T.d : q.j, T, steps: s, ok: s[0].d >= 0, goal: s.find((v, i) => i && v.hit < 0), base, k, wait: on ? null : q };
  }

  // 그을 선: [이름, 가격, 시작하는 날, 이미 지난 선인가, 높이의 몇 배]. E: edge, q: find. 수렴만 뚫고 신고가는 아직 못 넘은 종목이면 신고가 선도 함께 긋는다
  function list(E, q) {
    const o = [];
    if (E) o.push(['0.236', E.steps[0].p, E.T ? E.T.d : E.d, E.ok, OK], ['목표가', E.goal.p, E.T ? E.T.d : E.d, false, E.goal.f], [E.name, E.p, E.from, false, 0]);
    if (q && (!E || E.name !== LINE)) o.push([LINE, q.hi, q.j, false, 0]);
    return o;
  }
  // 내가 그은 추세 기반 피보나치가 이 수렴에 그은 것인가: 높이가 같고, 셋째 점을 뚫은 자리 가까이에 찍었다. 그러면 내 것만 보인다
  const own = (T, L) => !!(L.a && L.b && L.c && L.b[1] > L.a[1] && Math.abs(Math.log(L.b[1] / L.a[1] / T.k)) <= .05 && Math.abs(Math.log(L.c[1] / T.p)) <= .04);
  return { edge, find, tri, wait, list, own, LINE, EDGE };
})();
if (typeof module !== 'undefined') module.exports = HIGH;
