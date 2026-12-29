/* =========================================================
 * portfolio.js — [내 포트폴리오] (시장 대비 수익률 · 매매 기록 포함)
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
    const F = window.CR_FRESH, want = ['ES=F', 'NQ=F', ...holdings.map(h => E.resolveSymbol(h.ticker))];
    if (F && !F.have(want)) F.need(want).then(ok => { if (ok && root.isConnected && !root.contains(document.activeElement)) render(root, state, api); });
    const trades = Array.isArray(state.portfolio?.trades) ? state.portfolio.trades : [];
    const autoRules = Array.isArray(state.portfolio?.auto_rules) ? state.portfolio.auto_rules : [];
    const saveAll = (nextHoldings, nextTrades, nextRules = autoRules) => {
      api.savePortfolio({ holdings: nextHoldings, trades: nextTrades, auto_rules: nextRules });
    };

    const rows = holdings.map((h, i) => {
      const r = E.checkHolding(h, state.lines);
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
      const w = r.amt_krw || (r.avg_price * (r.shares || 0)) || 1;
      if (r.amt_krw) { costKrw += r.amt_krw; plKrw += r.amt_krw * (r.pnl / 100); }
      costUsd += r.avg_price * (r.shares || 0);
      valUsd += r.st.close * (r.shares || 0);
      if (spxRet !== null && ndxRet !== null) {
        wSum += w;
        spxWSum += spxRet * w;
        ndxWSum += ndxRet * w;
      }
    });

    const totPnl = hasKrw ? (costKrw ? plKrw / costKrw * 100 : 0) : (costUsd ? (valUsd / costUsd - 1) * 100 : 0);
    const portSpx = wSum ? (spxWSum / wSum) : benchReturn('ES=F', '');
    const portNdx = wSum ? (ndxWSum / wSum) : benchReturn('NQ=F', '');
    const alphaSpx = portSpx !== null ? (totPnl - portSpx) : null;
    const alphaNdx = portNdx !== null ? (totPnl - portNdx) : null;
    const fmtKrw = (v) => '₩' + Math.round(v).toLocaleString('ko-KR');

    // 청산(매도) 매매 기록 집계
    const closedTrades = trades.filter(t => t.action === 'sell' && t.pnl_pct !== null && t.pnl_pct !== undefined);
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
        <div class="mcard"><small>${hasKrw ? '총 평가 금액' : '평가 금액'}</small><b class="tnum">${hasKrw ? fmtKrw(costKrw + plKrw) : '$' + valUsd.toLocaleString('en-US', { maximumFractionDigits: 0 })}</b><small class="muted tnum" style="display:block;margin-top:2px">보유 ${rows.length}종목 · 보호선 ${rows.filter(x => x.r.protectOn).length}종목</small></div>
        <div class="mcard"><small>투자 원금</small><b class="tnum">${hasKrw ? fmtKrw(costKrw) : '$' + costUsd.toLocaleString('en-US', { maximumFractionDigits: 0 })}</b></div>
        <div class="mcard"><small>${hasKrw ? '평가 손익 · 수익률' : '전체 수익률'}</small><b class="tnum ${totPnl >= 0 ? 'up' : 'down'}">${hasKrw ? (plKrw >= 0 ? '+' : '') + fmtKrw(plKrw) + ' (' + E.fmtPct(totPnl) + ')' : E.fmtPct(totPnl)}</b></div>
        <div class="mcard"><small>시장 대비 (vs S&amp;P 500${hasAnyDate ? '' : ' · 20일'})</small><b class="tnum">${fmtAlpha(alphaSpx)}</b><small class="muted tnum" style="display:block;margin-top:2px">S&amp;P ${portSpx !== null ? E.fmtPct(portSpx) : '-'} · 나스닥 ${alphaNdx !== null ? (alphaNdx >= 0 ? '+' : '') + alphaNdx.toFixed(1) + '%p' : '-'}</small></div>
      </div>

      <section class="card">
        <h2>보유 종목 <small class="muted tnum" style="font-weight:400;margin-left:6px">${+todayIso.slice(5, 7)}월 ${+todayIso.slice(8, 10)}일 종가</small></h2>
        <div class="table-scroll"><table class="simple pf">
          <thead><tr><th>종목</th><th>투자금 / 수량</th><th>평단가</th><th>현재가</th><th>손절선</th><th>수익률 · 시장대비</th><th>보호선 (+10%)</th><th>경고</th><th>내 선</th><th></th></tr></thead>
          <tbody>${rows.map(({ i, h, r, bDate, vsSpx }) => {
            const subQty = r.shares ? `${Number(r.shares).toLocaleString('en-US', { maximumFractionDigits: 4 })}주${h.amt_usd ? ' · $' + Math.round(h.amt_usd).toLocaleString('en-US') : ''}` : '';
            const amtTxt = r.amt_krw
              ? `${fmtKrw(r.amt_krw)}${subQty ? `<small class="muted" style="display:block;margin-top:2px">${subQty}</small>` : ''}`
              : (subQty || '<span class="muted">-</span>');
            if (r.noData) return `
            <tr>
              <td><b>${esc(r.ticker)}</b>${bDate ? `<small class="muted tnum" style="margin-left:5px">${esc(bDate.slice(5).replace('-', '/'))}</small>` : ''}<small class="muted" style="display:block;max-width:170px;white-space:normal">${esc((r.memo || '').slice(0, 60))}</small></td>
              <td class="tnum" style="white-space:nowrap">${amtTxt}</td>
              <td class="tnum" style="white-space:nowrap">$${r.avg_price}</td>
              <td colspan="6" class="muted">시세 동기화 대기 중</td>
              <td class="pf-act" style="white-space:nowrap"><button class="btn xs" data-pedit="${i}">수정</button> <button class="btn xs danger" data-pdel="${i}">삭제</button></td>
            </tr>`;
            return `
            <tr>
              <td><b class="tk-link" data-chart="${r.ticker}">${r.ticker}</b>${bDate ? `<small class="muted tnum" style="margin-left:5px">${esc(bDate.slice(5).replace('-', '/'))}</small>` : ''}<small class="muted" style="display:block;max-width:170px;white-space:normal">${esc((r.memo || '').slice(0, 60))}${(r.memo || '').length > 60 ? '…' : ''}</small></td>
              <td class="tnum" style="white-space:nowrap">${amtTxt}</td>
              <td class="tnum" style="white-space:nowrap">${E.fmtPrice(r.ticker, r.avg_price)}</td>
              <td class="tnum" style="white-space:nowrap">${E.fmtPrice(r.ticker, r.st.close)}</td>
              <td class="tnum" style="white-space:nowrap">${r.stop_loss ? E.fmtPrice(r.ticker, r.stop_loss) : '<span class="muted">-</span>'}</td>
              <td class="tnum" style="white-space:nowrap"><b class="${r.pnl >= 0 ? 'up' : 'down'}">${E.fmtPct(r.pnl)}</b><small style="display:block;margin-top:2px">S&amp;P ${fmtAlpha(vsSpx)}</small></td>
              <td>${r.protectOn ? `<div style="display:flex;flex-direction:column;gap:4px;align-items:flex-start">${r.checks.map(c => U.toneChip(c.text, c.ok ? 'up' : 'down')).join('')}</div>` : '<span class="muted" style="white-space:nowrap">대상 아님</span>'}</td>
              <td>${r.warns.length ? `<div style="display:flex;flex-direction:column;gap:4px;align-items:flex-start">${r.warns.map(w => U.toneChip(w.text, 'warn')).join('')}</div>` : '<span class="muted" style="white-space:nowrap">없음</span>'}</td>
              <td style="white-space:nowrap">${r.lineCount ? `<button class="btn xs" data-chart="${r.ticker}">${r.lineCount}개 보기</button>` : `<button class="btn xs" data-chart="${r.ticker}">선 긋기</button>`}</td>
              <td class="pf-act" style="white-space:nowrap"><button class="btn xs" data-pedit="${i}">수정</button> <button class="btn xs" data-pclose="${i}" title="매매 기록에 남기고 보유 목록에서 청산">청산</button> <button class="btn xs danger" data-pdel="${i}">삭제</button></td>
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
        <h2>매매 기록 <small class="muted tnum" style="font-weight:400;margin-left:6px">${closedTrades.length ? `청산 ${closedTrades.length}건 · 승률 ${winRate.toFixed(0)}% (${wins}승 ${losses}패) · 평균 ${E.fmtPct(avgRealized)}${avgAlpha !== null ? ' · S&amp;P 대비 ' + (avgAlpha >= 0 ? '+' : '') + avgAlpha.toFixed(1) + '%p' : ''}` : `총 ${trades.length}건`}</small></h2>
        ${trades.length ? `
        <div class="table-scroll"><table class="simple pf">
          <thead><tr><th>날짜</th><th>구분</th><th>종목</th><th>진입가</th><th>청산가</th><th>수익률</th><th>시장 대비 (S&amp;P)</th><th>사유 · 메모</th><th></th></tr></thead>
          <tbody>${trades.map((t, ti) => `
            <tr>
              <td class="tnum">${esc(t.date || '-')}</td>
              <td>${t.action === 'sell' ? U.toneChip('매도·청산', Number(t.pnl_pct) >= 0 ? 'up' : 'down') : U.toneChip('매수', 'neutral')}</td>
              <td><b class="tk-link" data-chart="${esc(t.ticker)}">${esc(t.ticker)}</b></td>
              <td class="tnum">${t.entry_price ? E.fmtPrice(t.ticker, t.entry_price) : '-'}</td>
              <td class="tnum">${t.exit_price ? E.fmtPrice(t.ticker, t.exit_price) : '-'}</td>
              <td class="tnum ${t.pnl_pct >= 0 ? 'up' : 'down'}">${t.pnl_pct !== null && t.pnl_pct !== undefined ? `<b>${E.fmtPct(Number(t.pnl_pct))}</b>` : '<span class="muted">-</span>'}</td>
              <td class="tnum">${fmtAlpha(t.vs_spx)}</td>
              <td><small class="muted">${esc(t.memo || '')}</small></td>
              <td><button class="btn xs danger" data-tdel="${ti}">삭제</button></td>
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
        <h2>자동 매매 규칙 <small class="muted" style="font-weight:400;margin-left:6px">토스증권 · 일봉 종가 확정 후 시가/종가 분할 실행</small></h2>
        ${autoRules.length ? `
        <div class="table-scroll"><table class="simple pf">
          <thead><tr><th>상태</th><th>구분</th><th>종목</th><th>일봉 기준가</th><th>분할 · 금액</th><th>메모</th><th></th></tr></thead>
          <tbody>${autoRules.map((ar, ri) => {
            const splitLbl = ar.split === 'open' ? '시가 100%' : (ar.split === 'close' ? '종가 100%' : '시가 50% + 종가 50%');
            const condLbl = ar.side === 'BUY'
              ? `종가 &gt; ${E.fmtPrice(ar.ticker, ar.trigger_close_above)}`
              : `종가 &lt; ${E.fmtPrice(ar.ticker, ar.trigger_close_below)}`;
            const amtLbl = ar.side === 'BUY' ? `$${Number(ar.total_amount_usd || 0).toLocaleString('en-US')}` : '보유분';
            return `
            <tr>
              <td><button class="btn xs ${ar.enabled ? 'primary' : ''}" data-artoggle="${ri}">${ar.enabled ? 'ON' : 'OFF'}</button></td>
              <td>${ar.side === 'BUY' ? U.toneChip('자동 매수', 'up') : U.toneChip('자동 손절', 'down')}</td>
              <td><b class="tk-link" data-chart="${esc(ar.ticker)}">${esc(ar.ticker)}</b></td>
              <td class="tnum">${condLbl}</td>
              <td class="tnum">${splitLbl} · ${amtLbl}</td>
              <td><small class="muted">${esc(ar.memo || '')}</small></td>
              <td><button class="btn xs danger" data-ardel="${ri}">삭제</button></td>
            </tr>`;
          }).join('')}</tbody></table></div>` : `<p class="muted small" style="margin:6px 0 12px">등록된 자동 매매 규칙이 없어요. 아래에서 추가해 두면 비공개 저장소로 동기화돼 내 PC 토스증권 실행기가 미국장 시가·종가에 자동으로 확인해요.</p>`}
        <form id="autoRuleForm" class="pf-form" style="margin-top:14px">
          <label>구분<select name="side"><option value="BUY">자동 매수 (일봉 종가 돌파)</option><option value="SELL">자동 손절 (일봉 종가 이탈)</option></select></label>
          <label>종목<input name="ticker" type="text" required placeholder="예: PANW" style="text-transform:uppercase"></label>
          <label>일봉 기준가($)<input name="trigger_price" type="number" step="any" min="0" required placeholder="예: 468.78"></label>
          <label>총 매수 금액($, 매수 시)<input name="total_amount_usd" type="number" step="any" min="0" placeholder="예: 400 (소수점 가능)"></label>
          <label>분할 방식<select name="split"><option value="half">시가 50% + 종가 50%</option><option value="open">시가 100%</option><option value="close">종가 100%</option></select></label>
          <label class="wide">메모<input name="memo" maxlength="120" placeholder="예: 목표선 돌파 확정 시 소수점 분할 매수"></label>
          <div class="pf-btns"><button class="btn primary" type="submit">자동 규칙 추가</button></div>
        </form>
        <p class="muted small" style="margin-top:10px">여기서 ON/OFF나 기준가를 바꾸면 비공개 저장소로 바로 동기화돼요. 실주문은 내 PC에서 실거래 모드를 켠 경우에만 나가고, 기본은 모의(DRY_RUN)로 안전하게 동작해요.</p>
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

    const autoForm = root.querySelector('#autoRuleForm');
    autoForm.addEventListener('submit', (e) => {
      e.preventDefault();
      const tk = autoForm.ticker.value.trim().toUpperCase();
      const side = autoForm.side.value;
      const trig = parseFloat(autoForm.trigger_price.value);
      const amtUsd = autoForm.total_amount_usd.value ? parseFloat(autoForm.total_amount_usd.value) : 0;
      if (!tk || isNaN(trig) || trig <= 0) return;
      if (side === 'BUY' && (!amtUsd || amtUsd <= 0)) {
        alert('자동 매수는 총 매수 금액($)을 입력해 주세요.');
        return;
      }
      const rule = {
        enabled: true,
        ticker: tk,
        side,
        split: autoForm.split.value || 'half',
        order_type: 'MARKET',
        memo: autoForm.memo.value.trim(),
      };
      if (side === 'BUY') {
        rule.trigger_close_above = trig;
        rule.total_amount_usd = amtUsd;
      } else {
        rule.trigger_close_below = trig;
      }
      saveAll(holdings, trades, [rule, ...autoRules]);
    });
    root.querySelectorAll('[data-artoggle]').forEach(b => b.addEventListener('click', () => {
      const idx = +b.dataset.artoggle;
      const next = autoRules.map((r, i) => i === idx ? { ...r, enabled: !r.enabled } : r);
      saveAll(holdings, trades, next);
    }));
    root.querySelectorAll('[data-ardel]').forEach(b => b.addEventListener('click', () => {
      if (!confirm('이 자동 매매 규칙을 지울까요?')) return;
      saveAll(holdings, trades, autoRules.filter((_, i) => i !== +b.dataset.ardel));
    }));
  }

  window.CR_PORTFOLIO = { render };
})();
