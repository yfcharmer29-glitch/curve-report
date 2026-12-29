/* =========================================================
 * portfolio.js — [내 포트폴리오] (시장 대비 수익률 · 매매 기록 포함)
 *   보유 종목은 두 곳에서 와요. PC의 '토스 매매' 프로그램이 토스에서 읽어 온 것(js/trade.js)과 여기서 직접 적은 것.
 *   같은 종목이면 평단은 토스 것을 쓰고, 직접 적은 원금과 매수일과 메모는 그대로 둬요. 토스 것은 직접 적은 목록에 저장하지 않아요.
 * ========================================================= */
(function () {
  'use strict';
  const S = window.CR_SAMPLE, E = window.CR_ENGINE, U = window.CR_UI;
  const { esc } = U;

  // 기준일(fromDate) ~ 종료일(toDate, 생략 시 최신 종가) 구간 벤치마크 수익률(%)
  function benchReturn(sym, fromDate, toDate) {
    const bars = S.BARS && S.BARS[sym];
    if (!Array.isArray(bars) || bars.length < 2) return null;
    let endBar = bars[bars.length - 1];
    if (toDate) {
      for (let i = bars.length - 1; i >= 0; i--) {
        if (bars[i].time <= toDate) { endBar = bars[i]; break; }
      }
    }
    let startBar = null;
    if (fromDate) {
      for (let i = bars.length - 1; i >= 0; i--) {
        if (bars[i].time <= fromDate) { startBar = bars[i]; break; }
      }
      if (!startBar) startBar = bars[0];
    } else {
      startBar = bars[Math.max(0, bars.length - 21)];
    }
    if (!startBar || !endBar || !startBar.close) return null;
    return (endBar.close / startBar.close - 1) * 100;
  }

  // 고를 수 있는 종목: 예전부터 있던 것과 새 작업대에 있는 것
  function choices() {
    const o = Object.entries(S.UNIVERSE).filter(([, u]) => u.group !== '해외선물' && u.group !== '기준 지표').map(([t, u]) => [t, u.name]);
    const have = new Set(o.map(q => q[0]));
    return [...o, ...(window.CR_FRESH?.stocks() || []).filter(q => !have.has(q.t)).map(q => [q.t, q.n])].sort((a, b) => (a[0] < b[0] ? -1 : 1));
  }

  function fmtAlpha(v) {
    if (v === null || v === undefined || isNaN(v)) return '<span class="muted">-</span>';
    const cls = v >= 0 ? 'up' : 'down';
    return `<span class="${cls}">${v >= 0 ? '+' : ''}${v.toFixed(1)}%p</span>`;
  }

  function render(root, state, api) {
    const holdings = Array.isArray(state.portfolio?.holdings) ? state.portfolio.holdings : [];
    // 현재가와 시장 수익률은 차트 작업대가 매일 아침 받는 시세로 맞춰요. 받는 동안에는 있던 값으로 먼저 그려요
    const TR = window.CR_TRADE, X = TR ? TR.st() : { seen: false }, toss = new Map((TR ? TR.holds() : []).filter(h => !h.sim).map(h => [h.t, h])), have = new Set(holdings.map(h => h.ticker));
    const shown = [...holdings.map((h, i) => (toss.has(h.ticker) ? { ...h, avg_price: toss.get(h.ticker).avg, _i: i, _t: toss.get(h.ticker) } : { ...h, _i: i })), ...[...toss.values()].filter(h => !have.has(h.t)).map(h => ({ ticker: h.t, avg_price: h.avg, bought_at: h.d || '', memo: '', _i: -1, _t: h }))];
    const F = window.CR_FRESH, want = ['ES=F', 'NQ=F', ...shown.filter(h => !(h._t && h._t.kr)).map(h => E.resolveSymbol(h.ticker))];
    if (F && !F.have(want)) F.need(want).then(ok => { if (ok && root.isConnected && !root.contains(document.activeElement)) render(root, state, api); });
    const trades = Array.isArray(state.portfolio?.trades) ? state.portfolio.trades : [];
    const autoRules = Array.isArray(state.portfolio?.auto_rules) ? state.portfolio.auto_rules : [];
    const saveAll = (nextHoldings, nextTrades, nextRules = autoRules) => {
      api.savePortfolio({ holdings: nextHoldings, trades: nextTrades, auto_rules: nextRules });
    };

    const rows = shown.map((h) => {
      const i = h._i, r = E.checkHolding(h, state.lines), q = TR && !r.noData ? TR.px(h.ticker, F?.asof) : null;
      if (q) { r.now = q.p; r.pnl = (q.p / h.avg_price - 1) * 100; } else if (!r.noData) r.now = r.st.close;                    // 장중에는 PC가 받아 온 지금 가격으로 셈해요
      const bDate = h.bought_at || h.buy_date || '';
      const spxRet = r.noData ? null : benchReturn('ES=F', bDate);
      const ndxRet = r.noData ? null : benchReturn('NQ=F', bDate);
      const vsSpx = (spxRet !== null && !r.noData) ? (r.pnl - spxRet) : null;
      const vsNdx = (ndxRet !== null && !r.noData) ? (r.pnl - ndxRet) : null;
      return { i, h, r, bDate, spxRet, ndxRet, vsSpx, vsNdx };
    });

    const hasKrw = rows.some(({ r }) => r.amt_krw);
    let costKrw = 0, plKrw = 0, costUsd = 0, valUsd = 0;
    let wSum = 0, spxWSum = 0, ndxWSum = 0;
    let hasAnyDate = false;

    rows.forEach(({ r, bDate, spxRet, ndxRet }) => {
      if (r.noData) return;
      if (bDate) hasAnyDate = true;
      const w = r.amt_krw || (r.avg_price * (r.shares || 0)) || (hasKrw ? 0 : 1);
      if (r.amt_krw) { costKrw += r.amt_krw; plKrw += r.amt_krw * (r.pnl / 100); }
      costUsd += r.avg_price * (r.shares || 0);
      valUsd += r.now * (r.shares || 0);
      if (spxRet !== null && ndxRet !== null) {
        wSum += w;
        spxWSum += spxRet * w;
        ndxWSum += ndxRet * w;
      }
    });

    // 금액을 적어 둔 것이 없으면(토스에서 읽은 것뿐이면) 계좌 비중으로 평균을 내요
    let tw = 0, tp = 0; rows.forEach(({ r, h }) => { const w = h._t && h._t.w; if (w && !r.noData) { tw += w; tp += w * r.pnl; } });
    const bare = !costKrw && !costUsd;
    const totPnl = hasKrw ? (costKrw ? plKrw / costKrw * 100 : 0) : (costUsd ? (valUsd / costUsd - 1) * 100 : (tw ? tp / tw : 0));
    const portSpx = wSum ? (spxWSum / wSum) : benchReturn('ES=F', '');
    const portNdx = wSum ? (ndxWSum / wSum) : benchReturn('NQ=F', '');
    const alphaSpx = portSpx !== null ? (totPnl - portSpx) : null;
    const alphaNdx = portNdx !== null ? (totPnl - portNdx) : null;
    const fmtKrw = (v) => '₩' + Math.round(v).toLocaleString('ko-KR');

    // PC 프로그램이 실전에서 체결한 것도 매매 기록에 함께 보여요. 토스 매매 창에서 온 것이라 여기서는 지울 수 없어요
    const HOW = { hard: '하드 스탑', stop: '손절', take: '익절', now: '바로 매도' };
    const done = (TR ? TR.fills() : []).filter(f => !f.sim).map(f => ({ date: f.d, action: f.k, ticker: f.t, entry_price: f.k === 'buy' ? f.p : f.g != null ? f.p / (1 + f.g) : null, exit_price: f.k === 'sell' ? f.p : null, pnl_pct: f.g != null ? +(f.g * 100).toFixed(2) : null, vs_spx: null, memo: `PC 체결 · ${f.k === 'buy' ? (f.why === 'stop' ? '돌파 매수' : f.why === 'now' ? '시장가 매수' : '지정가 매수') : HOW[f.why] || '매도'}${f.part ? ' (일부)' : ''}`, _auto: true }));
    const log = [...done.reverse(), ...trades.map((t, k) => ({ ...t, _k: k }))].sort((a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : 0));
    // 청산(매도) 매매 기록 집계
    const closedTrades = log.filter(t => t.action === 'sell' && t.pnl_pct !== null && t.pnl_pct !== undefined);
    const wins = closedTrades.filter(t => Number(t.pnl_pct) > 0).length;
    const losses = closedTrades.length - wins;
    const winRate = closedTrades.length ? (wins / closedTrades.length * 100) : null;
    const avgRealized = closedTrades.length
      ? closedTrades.reduce((a, t) => a + Number(t.pnl_pct || 0), 0) / closedTrades.length
      : null;
    const closedWithAlpha = closedTrades.filter(t => t.vs_spx !== null && t.vs_spx !== undefined);
    const avgAlpha = closedWithAlpha.length
      ? closedWithAlpha.reduce((a, t) => a + Number(t.vs_spx || 0), 0) / closedWithAlpha.length
      : null;

    const todayIso = F?.asof || S.END || new Date().toISOString().slice(0, 10);

    root.innerHTML = `
      <div class="report-meta">${(() => {
        const sc = window.CR_SYNC && window.CR_SYNC.isEnabled() ? window.CR_SYNC.config() : null;
        return sc
          ? `내 포트폴리오 · 비공개 저장소(${esc(sc.owner)}/${esc(sc.repo)})에 저장돼 폰·아이패드·PC가 같은 내용을 써요`
          : '내 포트폴리오 · 지금은 이 기기(브라우저)에만 저장돼요 · 위의 [동기화]를 켜면 다른 기기에도 반영돼요';
      })()}</div>
      <div class="pf-sum">
        ${bare ? `<div class="mcard"><small>보유 종목</small><b class="tnum">${rows.length}종목</b></div>
        <div class="mcard"><small>계좌에서 주식 비중</small><b class="tnum">${X.stock > 0 && X.live ? Math.round(X.stock * 100) + '%' : tw ? Math.round(tw * 100) + '%' : '-'}</b></div>` : `
        <div class="mcard"><small>${hasKrw ? '총 평가 금액' : '평가 금액'}</small><b class="tnum">${hasKrw ? fmtKrw(costKrw + plKrw) : '$' + valUsd.toLocaleString('en-US', { maximumFractionDigits: 0 })}</b><small class="muted tnum" style="display:block;margin-top:2px">보유 ${rows.length}종목 · 보호선 ${rows.filter(x => x.r.protectOn).length}종목</small></div>
        <div class="mcard"><small>투자 원금</small><b class="tnum">${hasKrw ? fmtKrw(costKrw) : '$' + costUsd.toLocaleString('en-US', { maximumFractionDigits: 0 })}</b></div>`}
        <div class="mcard"><small>${hasKrw ? '평가 손익 · 수익률' : '전체 수익률'}</small><b class="tnum ${totPnl >= 0 ? 'up' : 'down'}">${hasKrw ? (plKrw >= 0 ? '+' : '') + fmtKrw(plKrw) + ' (' + E.fmtPct(totPnl) + ')' : E.fmtPct(totPnl)}</b></div>
        <div class="mcard"><small>시장 대비 (vs S&amp;P 500${hasAnyDate ? '' : ' · 20일'})</small><b class="tnum">${fmtAlpha(alphaSpx)}</b><small class="muted tnum" style="display:block;margin-top:2px">S&amp;P ${portSpx !== null ? E.fmtPct(portSpx) : '-'} · 나스닥 ${alphaNdx !== null ? (alphaNdx >= 0 ? '+' : '') + alphaNdx.toFixed(1) + '%p' : '-'}</small></div>
      </div>

      <section class="card">
        <h2>보유 종목 <small class="muted tnum" style="font-weight:400;margin-left:6px">${rows.some(x => x.r.now && x.r.st && x.r.now !== x.r.st.close) ? '지금 가격' : `${+todayIso.slice(5, 7)}월 ${+todayIso.slice(8, 10)}일 종가`}</small></h2>
        ${(() => {
          if (!TR) return '';
          const t = X.at ? new Date(X.at) : null, when = t ? `${t.getMonth() + 1}월 ${t.getDate()}일 ${String(t.getHours()).padStart(2, '0')}:${String(t.getMinutes()).padStart(2, '0')}` : '', lone = holdings.filter(h => !toss.has(h.ticker)).map(h => h.ticker);
          if (!X.sync || !X.seen) return `<p class="muted small" style="margin:0 0 10px">PC에서 토스 매매 프로그램을 켜면 토스 보유 종목과 평단가가 여기에 저절로 들어와요. 지금은 직접 적은 것만 보여요.</p>`;
          return `<p class="muted small" style="margin:0 0 10px">${toss.size ? `토스 ${toss.size}종목은 PC가 읽어 와서 평단가가 저절로 바뀌어요 (${when} 확인${X.alive ? '' : ', 지금은 PC 프로그램이 꺼져 있어요'}).` : `토스에서 읽은 보유 종목이 없어요 (${when} 확인).`}${lone.length ? ` 토스에는 없고 직접 적은 것: ${lone.map(esc).join(', ')}. 다른 증권사 것이 아니라 이미 판 것이면 [청산]이나 [삭제]를 눌러 주세요.` : ''}</p>`;
        })()}
        <div class="table-scroll"><table class="simple pf">
          <thead><tr><th>종목</th><th>투자금 / 수량</th><th>평단가</th><th>현재가</th><th>손절선</th><th>수익률 · 시장대비</th><th>보호선 (+10%)</th><th>경고</th><th>내 선</th><th></th></tr></thead>
          <tbody>${rows.map(({ i, h, r, bDate, vsSpx }) => {
            const subQty = r.shares ? `${Number(r.shares).toLocaleString('en-US', { maximumFractionDigits: 4 })}주${h.amt_usd ? ' · $' + Math.round(h.amt_usd).toLocaleString('en-US') : ''}` : '';
            const amtTxt = r.amt_krw
              ? `${fmtKrw(r.amt_krw)}${subQty ? `<small class="muted" style="display:block;margin-top:2px">${subQty}</small>` : ''}`
              : (subQty || (h._t && h._t.w > 0 ? `계좌의 ${(h._t.w * 100).toFixed(h._t.w < .1 ? 1 : 0)}%` : '<span class="muted">-</span>'));
            const mark = h._t ? '<small class="muted" style="margin-left:5px;white-space:nowrap">토스</small>' : '', acts = i < 0 ? '<span class="muted small">자동</span>' : null;
            if (r.noData) return `
            <tr>
              <td><b>${esc((h._t && h._t.n) || r.ticker)}</b>${mark}${bDate ? `<small class="muted tnum" style="margin-left:5px">${esc(bDate.slice(5).replace('-', '/'))}</small>` : ''}<small class="muted" style="display:block;max-width:170px;white-space:normal">${esc((r.memo || '').slice(0, 60))}</small></td>
              <td class="tnum" style="white-space:nowrap">${amtTxt}</td>
              ${(() => {
                const kr = h._t && h._t.kr, now = kr ? h._t.last : (TR && TR.px(r.ticker, '') || {}).p, f = v => (v ? (kr ? Math.round(v).toLocaleString('ko-KR') + '원' : '$' + v) : '<span class="muted">-</span>'), g = now && r.avg_price ? (now / r.avg_price - 1) * 100 : null;
                return `<td class="tnum" style="white-space:nowrap">${f(r.avg_price)}</td><td class="tnum" style="white-space:nowrap">${f(now)}</td><td><span class="muted">-</span></td><td class="tnum">${g == null ? '<span class="muted">-</span>' : `<b class="${g >= 0 ? 'up' : 'down'}">${E.fmtPct(g)}</b>`}</td><td colspan="3" class="muted">${kr ? '국내 주식이라 차트는 없어요' : '차트 작업대에 없는 종목이에요'}</td>`;
              })()}
              <td class="pf-act" style="white-space:nowrap">${acts || `<button class="btn xs" data-pedit="${i}">수정</button> <button class="btn xs danger" data-pdel="${i}">삭제</button>`}</td>
            </tr>`;
            return `
            <tr>
              <td><b class="tk-link" data-chart="${r.ticker}">${r.ticker}</b>${mark}${bDate ? `<small class="muted tnum" style="margin-left:5px">${esc(bDate.slice(5).replace('-', '/'))}</small>` : ''}<small class="muted" style="display:block;max-width:170px;white-space:normal">${esc((r.memo || '').slice(0, 60))}${(r.memo || '').length > 60 ? '…' : ''}</small></td>
              <td class="tnum" style="white-space:nowrap">${amtTxt}</td>
              <td class="tnum" style="white-space:nowrap">${E.fmtPrice(r.ticker, r.avg_price)}</td>
              <td class="tnum" style="white-space:nowrap">${E.fmtPrice(r.ticker, r.now)}</td>
              <td class="tnum" style="white-space:nowrap">${h._t && h._t.guard ? `${h._t.stop ? E.fmtPrice(r.ticker, h._t.stop) : E.fmtPrice(r.ticker, h._t.hard)}<small class="muted" style="display:block">자동</small>` : r.stop_loss ? E.fmtPrice(r.ticker, r.stop_loss) : '<span class="muted">-</span>'}</td>
              <td class="tnum" style="white-space:nowrap"><b class="${r.pnl >= 0 ? 'up' : 'down'}">${E.fmtPct(r.pnl)}</b><small style="display:block;margin-top:2px">S&amp;P ${fmtAlpha(vsSpx)}</small></td>
              <td>${r.protectOn ? `<div style="display:flex;flex-direction:column;gap:4px;align-items:flex-start">${r.checks.map(c => U.toneChip(c.text, c.ok ? 'up' : 'down')).join('')}</div>` : '<span class="muted" style="white-space:nowrap">대상 아님</span>'}</td>
              <td>${r.warns.length ? `<div style="display:flex;flex-direction:column;gap:4px;align-items:flex-start">${r.warns.map(w => U.toneChip(w.text, 'warn')).join('')}</div>` : '<span class="muted" style="white-space:nowrap">없음</span>'}</td>
              <td style="white-space:nowrap">${r.lineCount ? `<button class="btn xs" data-chart="${r.ticker}">${r.lineCount}개 보기</button>` : `<button class="btn xs" data-chart="${r.ticker}">선 긋기</button>`}</td>
              <td class="pf-act" style="white-space:nowrap">${acts || `<button class="btn xs" data-pedit="${i}">수정</button> <button class="btn xs" data-pclose="${i}" title="매매 기록에 남기고 보유 목록에서 청산">청산</button> <button class="btn xs danger" data-pdel="${i}">삭제</button>`}</td>
            </tr>`;
          }).join('')}
          </tbody></table></div>
      </section>

      <section class="card">
        <h2 id="pfFormTitle">종목 추가</h2>
        <form id="pfForm" class="pf-form">
          <label>종목<select name="ticker">${choices().map(([t, n]) => `<option value="${t}">${t} · ${esc(n)}</option>`).join('')}</select></label>
          <label>투자 원금(원)<input name="amt_krw" type="number" step="any" min="0" required placeholder="예: 900000"></label>
          <label>평단가($)<input name="avg_price" type="number" step="any" min="0" required placeholder="예: 171.83"></label>
          <label>손절선($, 선택)<input name="stop_loss" type="number" step="any" min="0" placeholder="예: 164"></label>
          <label>매수일(선택)<input name="bought_at" type="date" value=""></label>
          <label class="wide">매수 이유 · 메모<input name="memo" maxlength="160" placeholder="예: 상승 추세선 겹침 지지"></label>
          <input type="hidden" name="idx" value="">
          <div class="pf-btns"><button class="btn primary" type="submit">저장</button><button class="btn" type="button" id="pfCancel">비우기</button>
          <button class="btn" type="button" id="pfExport">portfolio.json 내보내기</button>
          <label class="btn">portfolio.json 불러오기<input type="file" id="pfImport" accept=".json,application/json" hidden></label></div>
        </form>
        <p class="muted small" style="margin-top:12px">매수일을 적어 두면 그날부터 오늘까지의 S&amp;P 500·나스닥 100 수익률과 자동으로 비교해요. 매수일이 비어 있으면 최근 20거래일 시장 수익률과 비교해요.</p>
      </section>

      <section class="card">
        <h2>매매 기록 <small class="muted tnum" style="font-weight:400;margin-left:6px">${closedTrades.length ? `청산 ${closedTrades.length}건 · 승률 ${winRate.toFixed(0)}% (${wins}승 ${losses}패) · 평균 ${E.fmtPct(avgRealized)}${avgAlpha !== null ? ' · S&amp;P 대비 ' + (avgAlpha >= 0 ? '+' : '') + avgAlpha.toFixed(1) + '%p' : ''}` : `총 ${log.length}건`}</small></h2>
        ${log.length ? `
        <div class="table-scroll"><table class="simple pf">
          <thead><tr><th>날짜</th><th>구분</th><th>종목</th><th>진입가</th><th>청산가</th><th>수익률</th><th>시장 대비 (S&amp;P)</th><th>사유 · 메모</th><th></th></tr></thead>
          <tbody>${log.map(t => `
            <tr>
              <td class="tnum">${esc(t.date || '-')}</td>
              <td>${t.action === 'sell' ? U.toneChip('매도·청산', Number(t.pnl_pct) >= 0 ? 'up' : 'down') : U.toneChip('매수', 'neutral')}</td>
              <td><b class="tk-link" data-chart="${esc(t.ticker)}">${esc(t.ticker)}</b></td>
              <td class="tnum">${t.entry_price ? E.fmtPrice(t.ticker, t.entry_price) : '-'}</td>
              <td class="tnum">${t.exit_price ? E.fmtPrice(t.ticker, t.exit_price) : '-'}</td>
              <td class="tnum ${t.pnl_pct >= 0 ? 'up' : 'down'}">${t.pnl_pct !== null && t.pnl_pct !== undefined ? `<b>${E.fmtPct(Number(t.pnl_pct))}</b>` : '<span class="muted">-</span>'}</td>
              <td class="tnum">${fmtAlpha(t.vs_spx)}</td>
              <td><small class="muted">${esc(t.memo || '')}</small></td>
              <td>${t._auto ? '<span class="muted small">자동</span>' : `<button class="btn xs danger" data-tdel="${t._k}">삭제</button>`}</td>
            </tr>`).join('')}
          </tbody></table></div>` : `<p class="muted small" style="margin:6px 0 12px">아직 매매 기록이 없어요. 위 보유 종목에서 <b>[청산]</b>을 누르거나 아래에서 직접 기록을 남길 수 있어요.</p>`}
        <form id="tradeForm" class="pf-form" style="margin-top:14px">
          <label>날짜<input name="date" type="date" value="${esc(todayIso)}" required></label>
          <label>구분<select name="action"><option value="sell">매도·청산</option><option value="buy">매수</option></select></label>
          <label>종목<input name="ticker" type="text" required placeholder="예: NVDA" style="text-transform:uppercase"></label>
          <label>진입가($)<input name="entry_price" type="number" step="any" min="0" placeholder="예: 125.0"></label>
          <label>청산가($)<input name="exit_price" type="number" step="any" min="0" placeholder="매도 시 입력"></label>
          <label>매수일(시장비교용)<input name="bought_at" type="date" value=""></label>
          <label class="wide">사유 · 복기 메모<input name="memo" maxlength="160" placeholder="예: 손절 기준 종가 이탈 / 목표가 분할 익절"></label>
          <div class="pf-btns"><button class="btn primary" type="submit">매매 기록 추가</button></div>
        </form>
      </section>

      <section class="card">
        <h2>자동 주문과 손절</h2>
        ${(() => {
          if (!TR || !X.paired) return `<p class="muted small" style="margin:6px 0 12px">${X.seen ? '이 기기를 PC와 연결하면' : 'PC에서 토스 매매 프로그램을 켜고 이 기기를 연결하면'} [차트 작업대]에서 바로 사고팔고, 손절선도 PC가 지켜요. 작업대 위쪽의 [주문 연결]에서 이어 주세요. 연결하기 전에는 어떤 주문도 나가지 않아요.</p>`;
          const on = TR.holds().filter(h => h.guard && (X.live ? !h.sim : h.sim)), wait = TR.orders().filter(o => o.k === 'buy' && /wait|hold|sent/.test(o.s)), li = (h) => `<b class="tk-link" data-chart="${esc(h.t)}">${esc(h.t)}</b>`;
          return `<p class="small" style="margin:6px 0 8px">지금은 <b>${X.live ? '실전' : '모의'}</b>예요. ${X.alive ? 'PC 프로그램이 켜져 있어요.' : '<span class="down">PC 프로그램이 꺼져 있어서 주문도 손절도 나가지 않아요.</span>'}${X.pause ? ' <span class="down">자동 주문을 모두 멈춰 둔 상태예요.</span>' : ''}</p>
          <p class="muted small" style="margin:0 0 4px">자동 손절을 건 종목: ${on.length ? on.map(li).join(', ') : '없음'}</p><p class="muted small" style="margin:0 0 12px">기다리는 매수 주문: ${wait.length ? wait.map(li).join(', ') : '없음'}</p>`;
        })()}
        ${autoRules.length ? `<p class="muted small" style="margin:0">예전에 여기에 적어 둔 자동 규칙 ${autoRules.length}개(${[...new Set(autoRules.map(r => esc(r.ticker)))].join(', ')})는 작동하지 않는 것이라 뺐어요. 필요하면 작업대에서 주문으로 다시 걸어 주세요. <button class="btn xs" id="oldRules">예전 규칙 지우기</button></p>` : ''}
      </section>`;

    const form = root.querySelector('#pfForm');
    const resetForm = () => { form.reset(); form.idx.value = ''; root.querySelector('#pfFormTitle').textContent = '종목 추가'; };
    form.addEventListener('submit', (e) => {
      e.preventDefault();
      const amtKrw = parseFloat(form.amt_krw.value);
      const avgP = parseFloat(form.avg_price.value);
      const h = {
        ticker: form.ticker.value,
        amt_krw: amtKrw,
        shares: Math.round((amtKrw / 1400) / avgP * 100) / 100,
        avg_price: avgP,
        stop_loss: form.stop_loss.value ? parseFloat(form.stop_loss.value) : null,
        bought_at: form.bought_at.value || '',
        take_profit: null,
        memo: form.memo.value.trim(),
      };
      const list = [...holdings];
      const nextTrades = [...trades];
      if (form.idx.value !== '') {
        list[+form.idx.value] = { ...list[+form.idx.value], ...h };
      } else {
        list.push(h);
        nextTrades.unshift({
          date: h.bought_at || todayIso,
          action: 'buy',
          ticker: h.ticker,
          entry_price: h.avg_price,
          exit_price: null,
          pnl_pct: null,
          vs_spx: null,
          memo: h.memo || '신규 편입',
        });
      }
      saveAll(list, nextTrades);
    });
    root.querySelector('#pfCancel').addEventListener('click', resetForm);
    root.querySelector('#pfExport').addEventListener('click', () => {
      const blob = new Blob([JSON.stringify({ holdings, trades, auto_rules: autoRules }, null, 2)], { type: 'application/json' });
      const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'portfolio.json'; a.click();
    });
    root.querySelector('#pfImport').addEventListener('change', (e) => {
      const f = e.target.files[0]; if (!f) return;
      const rd = new FileReader();
      rd.onload = () => {
        try {
          const j = JSON.parse(rd.result);
          if (!Array.isArray(j.holdings)) throw new Error('holdings 배열이 없어요');
          saveAll(j.holdings, Array.isArray(j.trades) ? j.trades : trades, Array.isArray(j.auto_rules) ? j.auto_rules : autoRules);
        } catch (err) { alert('파일을 읽지 못했어요: ' + err.message); }
        e.target.value = '';
      };
      rd.readAsText(f);
    });
    root.querySelectorAll('[data-pdel]').forEach(b => b.addEventListener('click', () => {
      if (!confirm('이 종목을 포트폴리오에서 지울까요?')) return;
      saveAll(holdings.filter((_, i) => i !== +b.dataset.pdel), trades);
    }));
    root.querySelectorAll('[data-pclose]').forEach(b => b.addEventListener('click', () => {
      const idx = +b.dataset.pclose;
      const row = rows[idx];
      if (!row) return;
      const defExit = row.r.st ? row.r.st.close : row.h.avg_price;
      const exitStr = prompt(`${row.h.ticker} 청산(매도) 가격($)을 입력해 주세요`, String(defExit));
      if (exitStr === null) return;
      const exitP = parseFloat(exitStr);
      if (isNaN(exitP) || exitP <= 0) { alert('올바른 가격을 입력해 주세요.'); return; }
      const reason = prompt(`${row.h.ticker} 청산 사유 · 복기 메모 (선택)`, row.h.memo || '') || '';
      const pnlPct = row.h.avg_price ? (exitP / row.h.avg_price - 1) * 100 : null;
      const spxRet = benchReturn('ES=F', row.bDate, todayIso);
      const vsSpx = (pnlPct !== null && spxRet !== null) ? +(pnlPct - spxRet).toFixed(2) : null;
      const nextTrades = [{
        date: todayIso,
        action: 'sell',
        ticker: row.h.ticker,
        entry_price: row.h.avg_price,
        exit_price: exitP,
        pnl_pct: pnlPct !== null ? +pnlPct.toFixed(2) : null,
        vs_spx: vsSpx,
        memo: reason.trim(),
      }, ...trades];
      saveAll(holdings.filter((_, i) => i !== idx), nextTrades);
    }));
    root.querySelectorAll('[data-pedit]').forEach(b => b.addEventListener('click', () => {
      const h = holdings[+b.dataset.pedit];
      form.ticker.value = h.ticker; form.amt_krw.value = h.amt_krw ?? ''; form.avg_price.value = h.avg_price;
      form.stop_loss.value = h.stop_loss ?? ''; form.bought_at.value = h.bought_at || h.buy_date || '';
      form.memo.value = h.memo || ''; form.idx.value = b.dataset.pedit;
      root.querySelector('#pfFormTitle').textContent = `${h.ticker} 수정`;
      form.scrollIntoView({ behavior: 'smooth' });
    }));

    const tradeForm = root.querySelector('#tradeForm');
    tradeForm.addEventListener('submit', (e) => {
      e.preventDefault();
      const tk = tradeForm.ticker.value.trim().toUpperCase();
      if (!tk) return;
      const action = tradeForm.action.value;
      const d = tradeForm.date.value || todayIso;
      const entryP = tradeForm.entry_price.value ? parseFloat(tradeForm.entry_price.value) : null;
      const exitP = tradeForm.exit_price.value ? parseFloat(tradeForm.exit_price.value) : null;
      const bDate = tradeForm.bought_at.value || '';
      const pnlPct = (action === 'sell' && entryP && exitP) ? +((exitP / entryP - 1) * 100).toFixed(2) : null;
      const spxRet = (action === 'sell' && pnlPct !== null) ? benchReturn('ES=F', bDate, d) : null;
      const vsSpx = (pnlPct !== null && spxRet !== null) ? +(pnlPct - spxRet).toFixed(2) : null;
      const nextTrades = [{
        date: d,
        action,
        ticker: tk,
        entry_price: entryP,
        exit_price: exitP,
        pnl_pct: pnlPct,
        vs_spx: vsSpx,
        memo: tradeForm.memo.value.trim(),
      }, ...trades];
      saveAll(holdings, nextTrades);
    });
    root.querySelectorAll('[data-tdel]').forEach(b => b.addEventListener('click', () => {
      if (!confirm('이 매매 기록을 지울까요?')) return;
      saveAll(holdings, trades.filter((_, i) => i !== +b.dataset.tdel));
    }));

    root.querySelector('#oldRules')?.addEventListener('click', () => { if (confirm('예전 자동 규칙을 이 기기에서 지울까요?')) saveAll(holdings, trades, []); });
  }

  window.CR_PORTFOLIO = { render };
})();
