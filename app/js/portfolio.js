/* =========================================================
 * portfolio.js — [내 포트폴리오] (에디토리얼 스타일)
 * ========================================================= */
(function () {
  'use strict';
  const S = window.CR_SAMPLE, E = window.CR_ENGINE, U = window.CR_UI;
  const { esc } = U;

  function render(root, state, api) {
    const rows = state.portfolio.holdings.map((h, i) => ({ i, r: E.checkHolding(h, state.lines) }));
    const hasKrw = rows.some(({ r }) => r.amt_krw);
    let costKrw = 0, plKrw = 0, costUsd = 0, valUsd = 0;
    rows.forEach(({ r }) => {
      if (r.noData) return;
      if (r.amt_krw) { costKrw += r.amt_krw; plKrw += r.amt_krw * (r.pnl / 100); }
      costUsd += r.avg_price * (r.shares || 0);
      valUsd += r.st.close * (r.shares || 0);
    });
    const totPnl = hasKrw ? (costKrw ? plKrw / costKrw * 100 : 0) : (costUsd ? (valUsd / costUsd - 1) * 100 : 0);
    const fmtKrw = (v) => '₩' + Math.round(v).toLocaleString('ko-KR');

    root.innerHTML = `
      <div class="report-meta">${(() => {
        const sc = window.CR_SYNC && window.CR_SYNC.isEnabled() ? window.CR_SYNC.config() : null;
        return sc
          ? `내 포트폴리오 · 비공개 저장소(${esc(sc.owner)}/${esc(sc.repo)})에 저장돼 폰·아이패드·PC와 아침 리포트가 같은 내용을 써요`
          : '내 포트폴리오 · 지금은 이 기기(브라우저)에만 저장돼요 · 위의 [동기화]를 켜면 다른 기기와 아침 리포트에도 반영돼요';
      })()}</div>
      <div class="pf-sum">
        <div class="mcard"><small>${hasKrw ? '총 평가 금액' : '평가 금액'}</small><b class="tnum">${hasKrw ? fmtKrw(costKrw + plKrw) : '$' + valUsd.toLocaleString('en-US', { maximumFractionDigits: 0 })}</b></div>
        <div class="mcard"><small>${hasKrw ? '투자 원금' : '투자 원금'}</small><b class="tnum">${hasKrw ? fmtKrw(costKrw) : '$' + costUsd.toLocaleString('en-US', { maximumFractionDigits: 0 })}</b></div>
        <div class="mcard"><small>${hasKrw ? '평가 손익 · 수익률' : '전체 수익률'}</small><b class="tnum ${totPnl >= 0 ? 'up' : 'down'}">${hasKrw ? (plKrw >= 0 ? '+' : '') + fmtKrw(plKrw) + ' (' + E.fmtPct(totPnl) + ')' : E.fmtPct(totPnl)}</b></div>
        <div class="mcard"><small>보호선 점검 대상</small><b class="tnum">${rows.filter(x => x.r.protectOn).length}종목</b></div>
      </div>
      <section class="card">
        <h2>보유 종목</h2>
        <div class="table-scroll"><table class="simple pf">
          <thead><tr><th>종목</th><th>투자금 / 수량</th><th>평단가</th><th>현재가</th><th>손절선</th><th>수익률</th><th>수익 보호선 (+10% 이상)</th><th>경고</th><th>내 선</th><th></th></tr></thead>
          <tbody>${rows.map(({ i, r }) => r.noData ? `
            <tr><td><b>${esc(r.ticker)}</b></td><td class="tnum">${r.amt_krw ? fmtKrw(r.amt_krw) : r.shares}</td><td class="tnum">$${r.avg_price}</td><td colspan="6" class="muted">시세 없음</td><td><button class="btn xs danger" data-pdel="${i}">삭제</button></td></tr>` : `
            <tr>
              <td><b class="tk-link" data-chart="${r.ticker}">${r.ticker}</b><small class="muted" style="display:block;max-width:190px;white-space:normal">${esc((r.memo || '').slice(0, 60))}${(r.memo || '').length > 60 ? '…' : ''}</small></td>
              <td class="tnum">${r.amt_krw ? fmtKrw(r.amt_krw) : r.shares + '주'}</td>
              <td class="tnum">${E.fmtPrice(r.ticker, r.avg_price)}</td>
              <td class="tnum">${E.fmtPrice(r.ticker, r.st.close)}</td>
              <td class="tnum">${r.stop_loss ? E.fmtPrice(r.ticker, r.stop_loss) : '<span class="muted">-</span>'}</td>
              <td class="tnum ${r.pnl >= 0 ? 'up' : 'down'}"><b>${E.fmtPct(r.pnl)}</b></td>
              <td>${r.protectOn ? r.checks.map(c => U.toneChip(c.text, c.ok ? 'up' : 'down')).join(' ') : '<span class="muted">대상 아님</span>'}</td>
              <td>${r.warns.length ? r.warns.map(w => U.toneChip(w.text, 'warn')).join(' ') : '<span class="muted">없음</span>'}</td>
              <td>${r.lineCount ? `<button class="btn xs" data-chart="${r.ticker}">${r.lineCount}개 보기</button>` : `<button class="btn xs" data-chart="${r.ticker}">선 긋기</button>`}</td>
              <td class="pf-act"><button class="btn xs" data-pedit="${i}">수정</button> <button class="btn xs danger" data-pdel="${i}">삭제</button></td>
            </tr>`).join('')}
          </tbody></table></div>
      </section>
      <section class="card">
        <h2 id="pfFormTitle">종목 추가</h2>
        <form id="pfForm" class="pf-form">
          <label>종목<select name="ticker">${Object.entries(S.UNIVERSE).filter(([, u]) => u.group !== '해외선물' && u.group !== '기준 지표').map(([t, u]) => `<option value="${t}">${t} · ${u.name}</option>`).join('')}</select></label>
          <label>투자 원금(원)<input name="amt_krw" type="number" step="any" min="0" required placeholder="예: 900000"></label>
          <label>평단가($)<input name="avg_price" type="number" step="any" min="0" required placeholder="예: 171.83"></label>
          <label>손절선($, 선택)<input name="stop_loss" type="number" step="any" min="0" placeholder="예: 164"></label>
          <label class="wide">매수 이유 · 메모<input name="memo" maxlength="160" placeholder="예: 상승 추세선 겹침 지지"></label>
          <input type="hidden" name="idx" value="">
          <div class="pf-btns"><button class="btn primary" type="submit">저장</button><button class="btn" type="button" id="pfCancel">비우기</button>
          <button class="btn" type="button" id="pfExport">portfolio.json 내보내기</button>
          <label class="btn">portfolio.json 불러오기<input type="file" id="pfImport" accept=".json,application/json" hidden></label></div>
        </form>
        <p class="muted small" style="margin-top:12px">수익률이 +10%를 넘으면 본전·10일선·20일선 위치를 자동으로 점검해요. 20일선보다 15% 이상 위에 있으면 고이격 경고가 붙어요.</p>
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
        take_profit: null,
        memo: form.memo.value.trim(),
      };
      const list = [...state.portfolio.holdings];
      if (form.idx.value !== '') list[+form.idx.value] = { ...list[+form.idx.value], ...h }; else list.push(h);
      api.savePortfolio({ holdings: list });
    });
    root.querySelector('#pfCancel').addEventListener('click', resetForm);
    root.querySelector('#pfExport').addEventListener('click', () => {
      const blob = new Blob([JSON.stringify(state.portfolio, null, 2)], { type: 'application/json' });
      const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'portfolio.json'; a.click();
    });
    root.querySelector('#pfImport').addEventListener('change', (e) => {
      const f = e.target.files[0]; if (!f) return;
      const rd = new FileReader();
      rd.onload = () => {
        try {
          const j = JSON.parse(rd.result);
          if (!Array.isArray(j.holdings)) throw new Error('holdings 배열이 없어요');
          api.savePortfolio({ holdings: j.holdings });
        } catch (err) { alert('파일을 읽지 못했어요: ' + err.message); }
        e.target.value = '';
      };
      rd.readAsText(f);
    });
    root.querySelectorAll('[data-pdel]').forEach(b => b.addEventListener('click', () => {
      if (!confirm('이 종목을 포트폴리오에서 지울까요?')) return;
      api.savePortfolio({ holdings: state.portfolio.holdings.filter((_, i) => i !== +b.dataset.pdel) });
    }));
    root.querySelectorAll('[data-pedit]').forEach(b => b.addEventListener('click', () => {
      const h = state.portfolio.holdings[+b.dataset.pedit];
      form.ticker.value = h.ticker; form.amt_krw.value = h.amt_krw ?? ''; form.avg_price.value = h.avg_price;
      form.stop_loss.value = h.stop_loss ?? ''; form.memo.value = h.memo || ''; form.idx.value = b.dataset.pedit;
      root.querySelector('#pfFormTitle').textContent = `${h.ticker} 수정`;
      form.scrollIntoView({ behavior: 'smooth' });
    }));
  }

  window.CR_PORTFOLIO = { render };
})();
