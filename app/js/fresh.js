/* =========================================================
 * fresh.js — 시세와 종목 목록을 차트 작업대 자료(bench/data)에서 같이 써요
 *   예전에는 리포트를 올릴 때마다 data/sample_bundle.js를 새로 만들어 현재가를 바꿨어요.
 *   지금은 GitHub가 매일 아침 bench/data를 새로 받으니, 내 포트폴리오의 현재가와 리포트 속 종목 링크도 여기서 가져와요.
 *   못 받으면 예전 값 그대로 보여요.
 * ========================================================= */
(function () {
  'use strict';
  const E = window.CR_ENGINE, DIR = 'bench/data/', KEEP = 300; // KEEP: 종목마다 가져오는 봉 수
  const json = async (u, o) => { const r = await fetch(u, o); if (!r.ok) throw new Error(u + ' ' + r.status); return r.json(); };
  let by = {}, ver = '', cal = null;
  const files = {}, done = new Map();                              // done: 종목 → 넣어 둔 봉 수

  // 묶어 둔 봉을 푼다. 앞 값과의 차이로 적혀 있다(scripts/bench_update.py의 pack)
  function open(r, days, keep) {
    const k = 10 ** (by[r.t].m ?? 2), n = r.q.length / 5, out = [];
    let p = 0, j = 0, a = 0;
    for (let i = 0; i < n; i++) {
      const v = [0, 0, 0, 0].map(() => (p += r.q[j++]) / k), vol = r.q[j++] * r.u;
      const time = r.d ? new Date((a += r.d[i]) * 864e5).toISOString().slice(0, 10) : days[r.s + i].d;
      out.push({ time, open: v[0], high: v[1], low: v[2], close: v[3], volume: Math.round(vol * 1e4) });
    }
    return out.slice(-keep);
  }

  const F = window.CR_FRESH = {
    asof: '',
    has: (t) => !!by[t],
    stocks: () => Object.values(by).filter(q => !q.x),
    name: (t) => (by[t] ? by[t].n : ''),
    days: () => cal,                                               // 거래일마다의 S&P 500 종가(p)와 새로 살 때의 주식 비중 한도(r). need를 부른 뒤에 채워진다
    have: (ts, keep = KEEP) => ts.every(t => done.get(t) >= keep),
    // 종목들의 봉을 받아 화면이 쓰는 자리에 넣는다. 새로 넣은 것이 있으면 true
    async need(ts, keep = KEEP) {
      ts = ts.filter(t => !(done.get(t) >= keep));
      ts.forEach(t => done.set(t, keep));
      if (!await F.ready) return false;
      const want = ts.filter(t => by[t]);
      if (!want.length) return ts.length > 0;
      try {
        cal = cal || await json(`${DIR}days.json?v=${ver}`);
        const rows = {};
        await Promise.all([...new Set(want.map(t => by[t].f))].map(async (k) => {
          files[k] = files[k] || json(`${DIR}p${String(k).padStart(2, '0')}.json?v=${ver}`);
          for (const r of await files[k]) rows[r.t] = r;
        }));
        want.forEach(t => rows[t] && E.putBars(t, open(rows[t], cal, keep)));
        return true;
      } catch (_) { return false; }
    },
  };
  F.ready = (async () => {
    const m = await json(DIR + 'meta.json', { cache: 'no-cache' });
    ver = m.v;
    by = Object.fromEntries((await json(`${DIR}stocks.json?v=${ver}`)).map(q => [q.t, q]));
    F.asof = m.asof;
    return true;
  })().catch(() => false);
})();
