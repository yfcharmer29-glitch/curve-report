// 관심종목 목록의 재료: 섹션 나누기, 티커 앞의 로고, 섹션 옮기기, 창 폭 조절. 시세와 계획은 desk.js가 넣는다.
const LIST = (() => {
  const TOP = '해외선물', MINE = '보유·계획', ETC = '지수·환율', REST = '그 밖의 종목';
  // 해외선물에 보이는 차례. 여기 없는 지수, 환율, 원자재는 맨 아래 '지수·환율'에 들어간다
  const FUT = 'WTICOUSD BCOUSD VIX NQ=F ES=F RTY=F YM=F US02Y US10Y US30Y US03MY BTCUSDT XAUUSD XCUUSD'.split(' ');
  // 화면에 보이는 티커. 저장은 원래 이름으로 한다. ALSO는 검색에서 같은 것으로 치는 이름
  const NAME = { 'NQ=F': 'NQ1!', 'ES=F': 'ES1!', 'RTY=F': 'RTY1!', 'YM=F': 'YM1!' };
  const ALSO = { 'NQ=F': 'NAS100USD', 'ES=F': 'SPX500USD US500', 'RTY=F': 'US2000USD', 'YM=F': 'US30USD DJI', WTICOUSD: 'CL1! USOIL', BCOUSD: 'BZ1! UKOIL', XAUUSD: 'GC1! GOLD', XCUUSD: 'HG1! COPPER', NG: 'NG1! NATGAS', BTCUSDT: 'BTCUSD', NDX: 'NAS100' };

  // 섹션과 그 안에 들어가는 업종(stocks.json의 g). 위에서부터 이 차례로 놓인다
  const SEC = {
    '반도체': '반도체,반도체 장비', 'AI 클라우드': 'AI 모델,AI 클라우드', '보안': '보안 소프트웨어', '소프트웨어': '보안·시스템 소프트웨어,업무용 소프트웨어,소프트웨어',
    '하드웨어·네트워크': '네트워크 장비,전자부품,전자제품 제조,컴퓨터·저장장치,계측·전자장비,IT 유통,양자컴퓨터', '인터넷·플랫폼': '검색·소셜미디어,광고,인터넷 기반시설,온라인·종합 유통,소비자 서비스,차량 호출',
    '미디어·게임': '방송,영상·엔터,출판·신문,게임,음악·엔터', '통신': '이동통신,케이블·위성,통신', '전력 인프라': '전력기기,발전설비,건설·설비 공사,냉각 설비,전력 공사', '유틸리티': '전력,민간 발전,도시가스,수도,전기·가스 복합',
    '방산·우주': '항공우주·방산', '거래소·금융정보': '거래소·금융정보', '결제·핀테크': '결제,카드·소비자금융,핀테크,주택담보대출', '은행·증권': '대형 은행,지역 은행,투자은행·증권,자산운용,지주회사', '보험': '보험 중개,생명보험,손해보험,재보험,종합보험',
    '바이오·제약': '바이오,제약', '의료기기·진단': '의료기기,실험·진단 장비,의료 소모품', '의료 서비스': '건강보험,병원,의료 IT,의료 서비스,의약품 유통',
    '유통': '의류 유통,집수리 유통,전문 유통,전자제품 유통,가구 유통,부품 유통,자동차 유통,생필품 유통,식료품 유통,식자재 유통', '소비재·주택': '의류·잡화,신발,가전,소비자 전자기기,장난감·레저,주택 건설', '필수소비재': '곡물,담배,생활용품,식품,음료,주류,화장품·위생용품',
    '여행·외식': '외식,호텔·여행,카지노,항공사', '자동차': '자동차,자동차 부품', '산업재': '건축자재·설비,산업 복합기업,산업기계,산업재 유통,중장비·트럭,농기계,철도,택배·물류,트럭 운송,폐기물·시설 관리', '기업 서비스': '급여·인사,데이터 처리,조사·컨설팅,기업 지원,IT 서비스',
    '에너지': '석유·가스 시추,송유관·저장,유전 장비,정유,종합 석유', '소재·금속': '구리,금,금광,기초화학,비료,산업가스,시멘트·골재,철강,캔·용기,특수화학,포장재',
    '부동산': '개인창고 임대,단독주택 임대,데이터센터 임대,물류창고 임대,부동산 중개·정보,산림,상가 임대,아파트 임대,오피스 임대,의료시설 임대,통신탑 임대,특수 부동산,호텔 임대,헬스케어 리츠', 'ETF': '지수·ETF,업종 ETF,채권 ETF',
  };
  // 업종 이름만으로는 엉뚱한 곳에 들어가는 종목
  const ONE = { CRWD: '보안', FTNT: '보안', PANW: '보안', GEN: '보안', OKTA: '보안', NBIS: 'AI 클라우드', SNDK: '반도체', FSLR: '전력 인프라', OMC: '미디어·게임', LDOS: '방산·우주' };
  const OF = Object.fromEntries(Object.entries(SEC).flatMap(([s, g]) => g.split(',').map(x => [x, s]))), ALL = [TOP, MINE, ...Object.keys(SEC), REST, ETC];
  const sector = s => ONE[s.t] || OF[s.g] || REST;

  // 저장해 둔 차례대로 놓는다. 그 뒤에 새로 생긴 것은 원래 이웃 바로 뒤에 끼운다
  function arrange(ids, saved) {
    const o = (saved || []).filter((x, k, a) => ids.includes(x) && a.indexOf(x) === k);
    ids.forEach((x, k) => { if (o.includes(x)) return; let j = k - 1; while (j >= 0 && !o.includes(ids[j])) j--; o.splice(j < 0 ? 0 : o.indexOf(ids[j]) + 1, 0, x); });
    return o;
  }
  // 보이는 것들 사이에서 옮긴 자리를, 오늘은 비어서 안 보이는 섹션까지 넣은 전체 차례에 옮겨 적는다
  function moved(saved, shown, id) {
    const o = arrange(ALL, saved).filter(x => x !== id), k = shown.indexOf(id), next = shown[k + 1], prev = shown[k - 1];
    o.splice(next ? o.indexOf(next) : o.indexOf(prev) + 1, 0, id);
    return o;
  }

  // ── 로고. 회사 로고는 logo/logos.webp의 한 칸, 지수와 금리와 원자재는 여기서 그린 그림, 없으면 첫 글자
  const say = (s, z) => `<text x="12" y="${(12 + z * .36).toFixed(1)}" font-size="${z}" font-weight="700" text-anchor="middle" fill="#fff">${s}</text>`, ink = d => `<path d="${d}" fill="none" stroke="#fff" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>`;
  const oil = ['#2b323f', '<path d="M12 4.6c3 3.8 4.8 6.2 4.8 8.7a4.8 4.8 0 0 1-9.6 0c0-2.500 1.800-4.900 4.800-8.700z" fill="#fff"/>'], bars = '<path d="M8.900 6.600h6.200l1.300 4.300H7.600zM4.900 12.700h6l1.200 4.300H3.600zM13.100 12.700h6l1.300 4.300h-8.500z" fill="#fff"/>';
  const flag = ['#fff', '<path fill="#c8313e" d="M0 0h24v2.700H0zM0 5.300h24V8H0zM0 10.700h24v2.600H0zM0 16h24v2.700H0zM0 21.300h24V24H0z"/><path fill="#2b4a91" d="M0 0h13v13.300H0z"/><path stroke="#fff" stroke-width="1.700" stroke-linecap="round" d="M5 4h.01M9.500 4h.01M7.200 7.200h.01M5 10.300h.01M9.500 10.300h.01"/>'];
  const ART = {
    WTICOUSD: oil, BCOUSD: oil, NG: ['#2b6fd1', '<path d="M12.400 4.200c.4 2.700 4.400 4.400 4.400 8.700a4.800 4.800 0 0 1-9.600 0c0-2 1-3.200 2-4.200.2 1.300.8 1.900 1.500 2.200-.2-2.400.3-4.900 1.700-6.700z" fill="#fff"/>'], VIX: ['#12876a', ink('M4.800 13.400l2.800-3.800 2.900 6.200 3.200-8.600 2.200 5.200h3.300')],
    'NQ=F': ['#1482c5', say(100, 9.5)], NDX: ['#1482c5', say(100, 9.5)], 'ES=F': ['#cf2337', say(500, 9.5)], SPX: ['#cf2337', say(500, 9.5)], 'RTY=F': ['#6a3a78', say(2000, 7.8)], 'YM=F': ['#0c93ad', say(30, 11.5)],
    US02Y: flag, US10Y: flag, US30Y: flag, US03MY: flag, BTCUSDT: ['#ea8a17', ink('M9.300 7.200v9.600M9.300 7.200h3.900a2.300 2.300 0 0 1 0 4.700H9.300h4.500a2.450 2.450 0 0 1 0 4.900H9.300M11 5.200v2M13.300 5.200v2M11 16.800v2M13.300 16.800v2')],
    XAUUSD: ['#d29f13', bars], XCUUSD: ['#ae6539', bars], DXY: ['#2e7d51', say('$', 14)], USDJPY: ['#b4323c', say('¥', 13)], 'HYG/IEF': ['#5c6677', say('%', 13)],
  };
  const cell = new Map(typeof LOGO === 'undefined' ? [] : LOGO.t.map((t, k) => [t, k]));
  if (cell.size) document.documentElement.style.setProperty('--lc', 100 * LOGO.cols + '%');
  function mark(t) {
    const e = document.createElement('i'), k = cell.get(t), a = ART[t];
    e.className = 'lo'; e.setAttribute('aria-hidden', 'true');
    if (a) { e.style.background = a[0]; e.innerHTML = `<svg viewBox="0 0 24 24">${a[1]}</svg>`; }
    else if (k != null) { e.className = 'lo sp'; e.style.backgroundPosition = `${100 * (k % LOGO.cols) / (LOGO.cols - 1)}% ${100 * Math.floor(k / LOGO.cols) / (LOGO.rows - 1)}%`; }
    else e.textContent = (NAME[t] || t)[0];
    return e;
  }

  // ── 섹션 옮기기. 마우스는 조금 끌면, 손가락은 잠깐 누르고 있으면 잡힌다. 잡는 동안에는 목록을 접어 섹션 이름만 보여 준다
  let busy = false;
  function sortable(box, done) {
    let d = null, eat = false;
    const secs = () => [...box.querySelectorAll('.sc')], ids = () => secs().map(s => s.dataset.sec);
    function begin() {
      const H = d.head.offsetHeight, b = box.getBoundingClientRect(), g = d.head.cloneNode(true), at = d.y0 - b.top - H / 2;
      d.on = busy = true; d.was = ids().join(); d.H = H;
      box.classList.add('fold'); d.sec.classList.add('held');
      box.style.paddingTop = '0px'; box.style.paddingBottom = box.clientHeight + 'px';
      const top = d.sec.offsetTop;                                 // 접으면 줄이 올라간다. 잡은 이름이 손끝에 그대로 있도록 목록을 밀거나 당긴다
      box.style.paddingTop = Math.max(0, at - top) + 'px'; box.scrollTop = Math.max(0, top - at);
      g.className = 'sh lift'; Object.assign(g.style, { left: b.left + 'px', width: b.width + 'px', height: H + 'px' }); document.body.append(g); d.g = g;
      try { box.setPointerCapture(d.id); } catch { /* 이미 뗀 손가락 */ }
      if (!d.mouse && navigator.vibrate) navigator.vibrate(12);
      move(); roll();
    }
    function move() {
      d.g.style.transform = `translateY(${Math.round(d.y - d.H / 2)}px)`;
      const next = secs().find(s => { if (s === d.sec) return false; const r = s.firstChild.getBoundingClientRect(); return d.y < r.top + r.height / 2; }) || null;
      if (next !== d.sec.nextElementSibling) box.insertBefore(d.sec, next);
    }
    function roll() {                                               // 위아래 끝에 대고 있으면 목록이 따라 움직인다
      if (!d || !d.on) return;
      const b = box.getBoundingClientRect(), v = d.y < b.top + 26 ? -1 : d.y > b.bottom - 26 ? 1 : 0, last = secs().pop();
      if (v && (v < 0 || last.getBoundingClientRect().bottom > b.bottom - 8)) { box.scrollTop += v * 7; move(); }
      requestAnimationFrame(roll);
    }
    function end(ok) {
      const q = d; clearTimeout(q.t); d = null;
      if (!q.on) return;
      const now = ids(), at = q.y - box.getBoundingClientRect().top - q.H / 2;
      busy = false; q.g.remove(); box.classList.remove('fold'); q.sec.classList.remove('held'); box.style.paddingTop = box.style.paddingBottom = '';
      eat = true; setTimeout(() => { eat = false; });               // 끌고 나서 따라오는 클릭은 접기로 치지 않는다
      done(ok && now.join() !== q.was ? now : null, q.sec.dataset.sec);
      const s = secs().find(x => x.dataset.sec === q.sec.dataset.sec);
      if (s) box.scrollTop = s.offsetTop - Math.max(0, Math.min(box.clientHeight - 3 * q.H, at));
    }
    box.addEventListener('pointerdown', e => {
      const head = e.target.closest('.sh');
      if (!head || e.button > 0 || d) return;
      d = { head, sec: head.parentNode, x: e.clientX, y: e.clientY, y0: e.clientY, id: e.pointerId, mouse: e.pointerType === 'mouse' };
      if (!d.mouse) d.t = setTimeout(() => { if (d && !d.on) begin(); }, 330);
    });
    addEventListener('pointermove', e => {
      if (!d || e.pointerId !== d.id) return;
      if (!d.on) {
        const far = Math.hypot(e.clientX - d.x, e.clientY - d.y0);
        if (d.mouse ? far < 5 : far < 9) return;
        if (!d.mouse) { clearTimeout(d.t); d = null; return; }      // 손가락으로 목록을 넘기는 중
        d.y = e.clientY; begin(); return;
      }
      d.y = e.clientY; move();
    });
    addEventListener('pointerup', e => { if (d && e.pointerId === d.id) end(true); });
    addEventListener('pointercancel', e => { if (d && e.pointerId === d.id) end(false); });
    addEventListener('keydown', e => { if (d && d.on && e.key === 'Escape') { e.stopImmediatePropagation(); end(false); } }, true);
    box.addEventListener('touchmove', e => { if (d && d.on && e.cancelable) e.preventDefault(); }, { passive: false });
    box.addEventListener('contextmenu', e => { if (d && !d.mouse) e.preventDefault(); });
    box.addEventListener('click', e => { if (eat) { eat = false; e.stopPropagation(); e.preventDefault(); } }, true);
    box.addEventListener('keydown', e => {                          // 키보드로는 Alt와 위아래 화살표
      const head = e.target.closest('.sh'), v = { ArrowUp: -1, ArrowDown: 1 }[e.key];
      if (!head || !v || !e.altKey) return;
      e.preventDefault();
      const a = ids(), id = head.parentNode.dataset.sec, k = a.indexOf(id);
      if (k + v < 0 || k + v >= a.length) return;
      a.splice(k, 1); a.splice(k + v, 0, id); done(a, id);
      const s = secs().find(x => x.dataset.sec === id); if (s) s.firstChild.focus();
    });
  }

  // ── 창 폭: 왼쪽 경계를 끈다. 두 번 누르면 원래 폭
  function resizer(bar, get, set, home) {
    let d = null;
    bar.addEventListener('pointerdown', e => { if (e.button > 0) return; e.preventDefault(); bar.setPointerCapture(e.pointerId); d = { x: e.clientX, w: get() }; bar.classList.add('on'); });
    bar.addEventListener('pointermove', e => { if (d) set(d.w + d.x - e.clientX); });
    const end = () => { if (d) { d = null; bar.classList.remove('on'); set(get(), true); } };
    bar.addEventListener('pointerup', end); bar.addEventListener('pointercancel', end);
    bar.addEventListener('dblclick', home);
    bar.addEventListener('keydown', e => { const s = { ArrowLeft: 16, ArrowRight: -16 }[e.key]; if (s) { e.preventDefault(); e.stopPropagation(); set(get() + s, true); } });
  }

  return { TOP, MINE, ETC, FUT, NAME, ALSO, SEC, ALL, sector, arrange, moved, mark, sortable, resizer, get busy() { return busy; } };
})();
