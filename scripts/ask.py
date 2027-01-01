#!/usr/bin/env python3
"""마지막 리포트와, 모든 종목을 리포트의 규칙으로 잰 표를 글로 보여 준다. 파이썬 기본 기능만 쓴다.

  python3 ask.py                       결론, 오늘 밤 할 일, 장과 위험 신호, 묶음, 종목, 틀렸을 때, 앞으로 볼 날
  python3 ask.py PANW TMO              종목마다: 리포트에 적은 판단(있으면)과, 규칙으로 잰 지금 자리와 살 자리
  python3 ask.py --read                펼쳐 둔 글을 처음부터 끝까지
  python3 ask.py --map                 모든 업종을 같은 잣대로 잰 표와 매크로 지표 열 줄
  python3 ask.py --highs               52주 신고가 관찰 목록. 최근 열흘(거래일) 안에 종가로 신고가를 쓴 종목 전부, 업종별로
  python3 ask.py --date 2026-12-31 …   그날 리포트로 (규칙으로 잰 표는 늘 마지막 것 하나뿐이다)
  python3 ask.py --weekly              마지막 위클리로
  python3 ask.py --bars PANW           그 종목의 날짜, 시가, 고가, 저가, 종가(쉼표로 나눔). 리포트에 나온 종목만. 차트는 로그 눈금으로 그린다

이 파일이 저장소 사본 안에 있으면 그 사본을 읽고, 아니면 깃허브에서 받는다.
숫자는 모두 리포트를 만든 코드가 계산한 것이다. 여기서 새로 재는 것은 없다(표를 만드는 곳: 리포트 폴더의 engine/ruler.py).
"""
import functools
import json
import os
import re
import subprocess
import sys
import urllib.request

RAW = 'https://raw.githubusercontent.com/yfcharmer29-glitch/curve-report/main/'
SITE = 'https://yfcharmer29-glitch.github.io/curve-report/'
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCAL = os.path.isdir(os.path.join(HERE, 'app', 'v4'))


@functools.lru_cache(None)
def get(path):
    p = os.path.join(HERE, *path.split('/'))
    if LOCAL and os.path.exists(p):
        with open(p, encoding='utf-8') as f:
            return f.read()
    try:
        with urllib.request.urlopen(urllib.request.Request(RAW + path, headers={'User-Agent': 'ask.py'}), timeout=60) as f:
            return f.read().decode('utf-8')
    except Exception:           # 회사나 샌드박스의 인증서 때문에 파이썬 연결만 막힐 때가 있다
        p = subprocess.run(['curl', '-fsSL', '--max-time', '90', RAW + path], capture_output=True)
        if p.returncode:
            raise SystemExit(f'{path}를 받지 못했어요: {p.stderr.decode(errors="replace").strip()[:200]}')
        return p.stdout.decode('utf-8')


def dates(mode):                # 새 방식(v4)으로 나온 리포트의 날짜. 최근 것부터
    s = get('app/js/report.js')
    i = s.find('const V3_WEEKLIES' if mode == 'weekly' else 'const V3_DAILIES')
    return re.findall(r"key: '(\d{4}-\d\d-\d\d)-v4'", s[i:s.find('];', i)])


def page(mode, date):
    s = get(f'app/v4/{mode}/{date}/index.html')
    return json.JSONDecoder().raw_decode(s[s.index('{', s.index('window.R')):])[0]


def md(d):
    return f'{int(d[5:7])}월 {int(d[8:10])}일' if isinstance(d, str) and re.fullmatch(r'\d{4}-\d\d-\d\d', d) else str(d or '')


def cl(s):                      # 굵게, 형광펜, 꼬리표를 뗀다
    return re.sub(r'\*\*|==|\{[^{}]*\}', '', str(s or '')).strip()


def sg(v, k=1):
    return '?' if v is None else f'{v:+.{k}f}%'


def say(*a):
    for s in a:
        if s:
            print(s)


def tonight(R):
    T, o = R.get('tonight') or {}, []
    for k, n in (('buy', '신규 매수'), ('add', '비중 추가'), ('hold', '홀딩'), ('sell', '정리'), ('waits', '대기')):
        o.append(f"{n}: {', '.join(T.get(k) or []) or '없음'}")
    o += [f"목록에서 뺌: {', '.join(f'{a}({b})' for a, b in T['gone'])}"] if T.get('gone') else []
    return ' / '.join(o) + (f"\n{T['shut']}" if T.get('shut') else '')


def head(R, mode):
    say(f"# {R['title']} {R['date']} ({md(R['basis'])} 종가까지)", f"{SITE}v4/{mode}/{R['date']}/index.html", '', '결론: ' + cl(R.get('head')), *[cl(p) for p in R.get('lead') or []], '')


def summary(R, mode):
    head(R, mode)
    S = R.get('signals') or []
    say(f"장: {R.get('regime')}. 위험 신호 {sum(bool(q['on']) for q in S)}개" + (f". 새로 사서 채울 수 있는 데까지: {R['tonight']['roomt']}" if (R.get('tonight') or {}).get('roomt') else ''))
    say(*[f"- {q['name']}: {'켜짐' if q['on'] else '꺼짐'}({md(q.get('since'))}부터). {cl(q.get('now'))}" for q in S], '')
    for q in (R.get('market') or {}).get('two') or []:
        lv = [f"{v['edge']}({cl(v['why'])})" for v in q.get('levels') or []]
        say(f"{q['name']}({q['tk']}) {q['v'][-1]}, 200일선 {q['ma'][-1]}. 볼 가격: {', '.join(lv)}" if q.get('v') and q.get('ma') else '')
    print()
    if mode == 'daily':
        say('## 오늘 밤 할 일', tonight(R), '')
    for k, n in ((1, '## 앞에 세운 종목'), (2, '## 뒤에 둔 종목')):
        L = [c for c in R.get('cards') or [] if c.get('tier') == k]
        if L:
            say(n, *[f"- {c['name']}({c['tk']}) [{c.get('tag') or ''}] {cl(c.get('concl') or c.get('later'))}" for c in L], '')
    if R.get('packs'):
        say('## 업종 묶음', *[f"- {cl(p['h'])}. 왜 돈이 오나: {cl((p.get('flow') or {}).get('text'))}" + (f" 전고점을 넘을 힘: {cl(' '.join(words(p.get('power')))[:260])}" if p.get('power') else '') for p in R['packs']], '')
    if (R.get('board') or {}).get('rows'):
        say('## 가장 크게 갈 수 있다고 본 순서', *[f"{i}. {q['name']}({q['tk']}): {cl(q.get('why'))} 틀렸다고 볼 때: {cl(q.get('wrong'))}" for i, q in enumerate(R['board']['rows'], 1)], '')
    if (R.get('next') or {}).get('rows'):
        say('## 전고점 바로 앞', *[f"- {q['name']}({q['tk']}) {q.get('p')}까지 {sg(q.get('gap'))}: {cl(q.get('text'))}" for q in R['next']['rows']], '')
    say('## 글의 칸', *[f"- {cl(b.get('h'))}" for b in R.get('body') or []], '')
    say('## 틀렸을 때', *[f"- {q.get('kind')}: {cl(q.get('text'))}" for q in R.get('wrong') or []], '')
    say('## 고친 생각', *([f"- {cl(a)}: {cl(b)}" for a, b in R.get('fixes') or []] or [cl(R.get('no_fix'))]), '')
    say('## 앞으로 볼 날', *[f"- {cl(q.get('when'))}: {cl(q.get('what'))} ({cl(q.get('who'))})" for q in R.get('dates') or []])


def words(o):                   # 덩어리 안의 글만 차례로. 그림의 숫자와 주소는 건너뛴다
    if isinstance(o, str):
        return [cl(o)] if re.search('[가-힣]', o) else []
    if isinstance(o, list):
        return [w for v in o for w in words(v)]
    if isinstance(o, dict):
        return [w for k, v in o.items() if k not in ('src', 'd', 'v', 'figs', 'id', 'tk', 'tks') for w in words(v)]
    return []


def read(R, mode):
    head(R, mode)
    if mode == 'daily':
        say('## 오늘 밤 할 일', tonight(R), '')
    if R.get('night'):
        say('## ' + cl(R['night'].get('h')), cl(R['night'].get('text')), '')
    for b in R.get('body') or []:
        say('## ' + cl(b.get('h')))
        for q in b.get('blocks') or []:
            say(('### ' + cl(q['h'])) if q.get('h') else '', cl(q.get('p')), *words({k: v for k, v in q.items() if k in ('story', 'list', 'cap')}), ('→ ' + cl(q['so'])) if q.get('so') else '')
        say(('→ ' + cl(b['so'])) if b.get('so') else '')
        print()
    for p in R.get('packs') or []:
        say('## ' + cl(p['h']), '왜 돈이 오나: ' + cl((p.get('flow') or {}).get('text')), *['- ' + ' → '.join(cl(v) for v in q) for q in p.get('pay') or []])
        for k, n in (('today', '어제 있었던 일'), ('power', '전고점을 넘을 힘이 있나'), ('base', '묻고 답하기'), ('best', '가장 크게 갈 종목')):
            q = p.get(k)
            if q:
                say(f'### {n}')
                for v in q if isinstance(q, list) else [q]:
                    say(*((['· ' + cl(v['h'])] if v.get('h') else []) + ([cl(v['p'])] if v.get('p') else []) or words(v)) if isinstance(v, dict) else words(v))
        print()
    for c in R.get('cards') or []:
        card(c)
        print()
    say('## 틀렸을 때', *[f"- {q.get('kind')}: {cl(q.get('text'))}" for q in R.get('wrong') or []], '', '## 고친 생각', *([f"- {cl(a)}: {cl(b)}" for a, b in R.get('fixes') or []] or [cl(R.get('no_fix'))]))


def card(c):                    # 리포트에 적은 판단
    say(f"[리포트의 판단] {c['name']}({c['tk']}): {'앞에 세움' if c.get('tier') == 1 else '뒤에 둠'}. {c.get('tag') or ''}" + (f". 지금 결정: {c['act'][1]}" if c.get('act') else ''))
    for k, n in (('concl', '결론'), ('later', '왜 뒤에 두나'), ('plain', '하는 일'), ('good', '추세가 좋은 까닭'), ('fuel', '더 갈 까닭'), ('turn', '바뀔 까닭'), ('drag', '걸리는 점'), ('read', '차트'), ('add', '비중을 추가할 때'), ('wrong', '접을 때'), ('own', '들고 갈 때 볼 것'), ('flip', '생각이 바뀔 날'), ('live', '신호대로 샀다면')):
        say(f'- {n}: {cl(c[k])}' if c.get(k) else '')
    say(*[f"- 살 자리: {q['way']} {q['buy']}({cl(q['sig'])}) → 손절선 {q['stop']}(종가, {cl(q.get('swhy'))}), 하드 스탑 {q['limit']}(장중), 1차 계좌의 {q['small']:.1f}%" + (f", 최대 {q['big']:.1f}%" if q.get('big') else ', 1차까지만') + f". 까닭: {cl(q.get('why'))}" for q in c.get('orders') or []])
    say(*[f"- {md(e['d'])} {sg(e.get('mv'))}: {cl(e.get('text'))}" for e in c.get('events') or [] if e.get('mv') is not None])
    say('- 출처: ' + ' / '.join(f'{a} {b}' for a, b in c['src'][:6]) if c.get('src') else '')


NAME = ('고점', '저점')


def ruler(x, q, Q, R):          # 규칙으로 잰 자리
    v = (R.get('all') or {}).get(x)
    say(f"[규칙으로 잰 자리] {q['n']}({x}), {q['g']}. {md(Q['basis'])} 종가 {q['c']}, 하루 폭 {q['atr']}%", f'- 추세: {v[1]}' if v else '')
    f = Q['fall']
    say(f"- 움직임: 하루 {sg(q.get('d1'))}, 일주일 {sg(q.get('w1'))}, 한 달 {sg(q.get('m1'))}, 석 달 {sg(q.get('m3'))}, 반년 {sg(q.get('m6'))}, 1년 {sg(q.get('y1'))}. 1년 고점에서 {sg(q['far'])}",
        f"- 지수가 가장 크게 내린 구간({md(f['a'])}~{md(f['b'])}, 지수 {sg(f['spy'])})에 {sg(q.get('fall'))}, 그 뒤(지수 {sg(f['back'])}) {sg(q.get('back'))}",
        f"- 주도주의 네 가지: 반년 힘 상위 20% {'맞음' if q['ok'][0] else '아님'}" + (f"(상위 {q['p6']}%)" if q.get('p6') else '') + f", 지수가 내릴 때 오름 {'맞음' if q['ok'][1] else '아님'}, 고점 5% 안 {'맞음' if q['ok'][2] else '아님'}, 50일선({sg(q.get('m50'))})과 200일선({sg(q.get('m200'))}) 위 {'맞음' if q['ok'][3] else '아님'}")
    if q.get('nh'):             # 52주 신고가 관찰 목록에 있는 종목
        h = q['nh']
        say(f"- 52주 신고가: {md(h['f'])}에 종가로 쓰기 시작했고" + (f" 마지막으로 쓴 날은 {md(h['d'])}이에요" if h['d'] != h['f'] else ' 그 뒤로는 새로 안 썼어요') + f". 넘은 가격 {h['p']} {'위에 있어요' if h['on'] else '아래로 되밀렸어요'}")
    u, z, e, w = q.get('up'), q.get('tri'), q.get('line'), q.get('wait')
    to = lambda p: sg(100 * (p / q['c'] - 1))
    if e:                       # 뚫은 선과 그 위의 두 자리. 수렴이든 박스든 신고가든 똑같다
        say(f"- 뚫은 선: {md(e['d'])}에 {e['n']} {e['p']}" + (f"({md(u['hi_d'])} 고점)" if u and e['n'] == '신고가 선' else '') + "을 종가로 넘었고 그 위에 있어요. 1차로 사는 선이고, 그 아래로 마감하면 이번 돌파는 실패한 거예요",
            f"- 0.236선: {e['k']}. " + (f"{md(e['k_d'])}에 종가로 넘었어요" if e.get('k_d') else f"아직이에요({to(e['k'])})") + (f". 다만 {e['no']}, 넘어도 1차까지고 비중 추가는 재료로 봐요" if e.get('no') else '. 이 선에서 비중을 추가하는 때는 지나갔어요. 뚫은 선까지 눌렸다 버틸 때를 봐요' if e.get('k_d') else '. 종가로 넘으면 비중을 추가하는 선이에요'),
            f"- 목표가: {e['g']}({to(e['g'])}). 뚫은 자리에서 모양의 높이({md(e['a'][0])} 고점 {e['a'][1]}, {md(e['b'][0])} 저점 {e['b'][1]})만큼 위" + (f"를 {e['gk']:g}번 더한 가격이에요" if e['gk'] > 1 else '예요') + '. 어디까지 볼지 정하는 자이고, 거기까지 간다는 뜻은 아니에요')
    if w:                       # 살아 있는 선이 없을 때만 나온다: 아직 안 뚫린 가장 큰 수렴
        say(f"- 아직 안 뚫린 수렴: {', '.join(f'{md(d)} {NAME[i % 2]} {p}' for i, (d, p) in enumerate(w['pts']))}. 윗변은 {md(w['on'][0])}과 {md(w['on'][-1])} 고점을 지나는 " + (f"수평선이고 {w['p']}" if w['flat'] else f"선이고, 다음 거래일에는 {w['p']}") + f"({to(w['p'])}). " + (f"종가로 넘으면 1차예요. 꼬리로만 넘은 날은 뚫은 것이 아니고, 이 안의 더 작은 수렴을 뚫은 것도 세지 않아요. 지금 뚫으면 목표가는 {w['g']}({to(w['g'])})" if w['p'] <= 1.1 * q['c'] else '아직 멀어요. 이 안의 더 작은 수렴을 뚫은 것은 세지 않아요'))
    k = q.get('over')
    if k:                       # 뚫었거나 기다리는 수렴보다 더 큰 추세선. 위에서 막는 선이다
        say(f"- 위에서 막는 큰 추세선: {md(k['by'][0])}과 {md(k['by'][1])} 고점을 지나는 선이고, 다음 거래일에는 {k['p']}({to(k['p'])}). " + ('', f"{md(k['on'][-1])}에 여기서 막히고 내려왔어요. ", '지금 여기서 막혀 있어요. ')[k['stuck']] + ('이미 뚫은 수렴은 그대로 돌파로 봐요. ' if e else '') + f"종가로 넘으면 더 큰 수렴까지 뚫은 것이라 그때도 1차예요(그때 목표가 {k['g']})")
    if q.get('trail'):          # 뚫고 올라온 뒤의 고점으로 그은 후행 선
        t = q['trail']
        say(f"- 참고로 {md(t['on'][0])}과 {md(t['on'][-1])} 고점을 이으면 {t['p']}({to(t['p'])})이에요. 올라온 뒤의 고점으로 그은 후행 선이라 오르는 동안에는 알 수 없던 자리예요. 지금 어디서 쉬는지만 읽고, 막는 선이나 사는 신호로는 안 써요")
    if u and u['s'] != 'on':
        say(f"- 신고가 돌파 실패: {md(u['d'])}에 신고가 선 {u['hi']}을 넘었다가 그 아래로 마감했어요")
    if q.get('next'):
        far = 100 * (q['next'] / q['c'] - 1)
        say(f"- 아직 못 넘은 신고가 선: {q['next']}({sg(far)}). " + ('종가로 넘으면 그때도 1차예요' if far <= 10 and e else '종가로 넘으면 신고가 돌파예요' if far <= 10 else '아직 멀어요'))
    if z:                       # 높이를 잰 수렴: 고점, 저점, 고점, 저점으로 오르내리다가 윗변을 종가로 넘은 것
        say(f"- 높이를 잰 수렴: {', '.join(f'{md(d)} {NAME[i % 2]} {p}' for i, (d, p) in enumerate(z['pts']))}으로 오르내리다가 {md(z['d'])}에 {'평평한' if z['flat'] else '내려오는'} 윗변을 {z['p']}에서 종가로 뚫었어요")
    elif not w and (u or q.get('next') and q['next'] <= 1.1 * q['c']):       # 신고가 선이 멀면 아직 쓸 데가 없다
        say('- 신고가 전의 수렴: ' + (f"{md(q['sq'])}에 내려오는 윗변을 먼저 뚫었어요. 신고가를 넘은 뒤 0.236선까지 넘으면 비중을 추가하는 쪽이에요" if q.get('sq') else '먼저 뚫은 것이 없어요. 신고가를 넘어도 1차까지고, 비중 추가는 재료로 봐요'))
    say(f"- 매출 증가율 {sg(q['rev'], 0)}(지난 분기, 1년 전과 견줌)" if q.get('rev') is not None else '- 매출 증가율: 자료 없음. 직접 찾아요', f"- 마지막 실적 {q['earn']}" if q.get('earn') else '')
    say(f"- 위로 막힌 가격: {', '.join(f'{a}~{b}' if a != b else str(a) for a, b in q['up_at']) or '최근 1년 안에 없음'} / 아래로 버틴 가격: {', '.join(f'{a}~{b}' if a != b else str(a) for a, b in q['dn_at']) or '없음'}")
    for o in q['buy']:
        if o['w'].startswith('신고가') and o['p'] > 1.1 * q['c']:      # 한참 아래에 있는 종목의 신고가 선은 지금 쓸 자리가 아니다
            continue
        if o['w'] == '넘으면' and any(v and abs(o['p'] / v - 1) < 5e-4 for v in (q.get('next'), (w or {}).get('p'), (k or {}).get('p'))):       # 바로 위 막힌 가격이 신고가 선이나 수렴 윗변이나 큰 추세선이면 위에서 이미 적었다
            continue
        o = dict(o, w='바로 위 막힌 가격을 넘으면. 참고로만, 이것만 보고 사지 않아요') if o['w'] == '넘으면' and not e else o
        sig = {'over': f"{o['p']} 위로 마감하면", 'dip': f"{o['p']}까지 눌리고 {o['lo']} 위로 마감하면", 'now': '참고: 지금 종가에 산다고 치면'}[o['k']]
        say(f"- {o['w']}({sig}): 손절선 {o['stop']}(종가, {o['how']} 밑)" .replace('하드 스탑 밑', '안쪽에 쓸 가격이 없어 하드 스탑과 같음') + f", 하드 스탑 {o['hard']}(장중), 1차 계좌의 {o['small']}%, 최대 {o['big']}%")
    g = next((s for s in (R.get('survey') or {}).get('rows') or [] if s['n'] == q['g']), None)
    if g:
        say(f"- 업종 묶음 {g['n']}({g['k']}종목, 가운데 종목): 반년 {sg(g['half'])}, 한 달 {sg(g['m1'])}, 되돌아온 구간 {sg(g['back'])}, 고점에서 {sg(g['far'])}, 고점 3% 안 {g['near']}종목")


def flat(t):
    return re.sub(r'[\s·.,&-]', '', t or '').lower()


def named(Q, R):                # [(이름, 티커)]. 리포트의 카드와, CHART에 있는 종목의 우리말 이름과 영어 이름
    try:
        more = [(q[k], q['t']) for k in ('n', 'e') for q in json.loads(get('app/bench/data/stocks.json')) if q.get(k)]
    except (SystemExit, ValueError, OSError):
        more = []
    return [(n, t) for n, t in [(c['name'], c['tk']) for c in R.get('cards') or []] + more if t in Q['S']]


def ticker(w):                  # 티커로 적은 말인가. 이름의 한 토막과 헷갈리지 않게
    return w.isascii() and w.isupper() and len(w) <= 5


def find(w, Q, R):              # 티커, 우리말 이름, 영어 이름 → 티커
    for x in (w.upper(), w.upper().replace('.', '-')):
        if x in Q['S']:
            return x
    if ticker(w):
        return None
    L, v = [(flat(n), t) for n, t in named(Q, R)], flat(w)
    return next((t for n, t in L if n == v), None) or (len(v) > 1 and next((t for n, t in L if n.startswith(v)), None)) or (len(v) > 2 and next((t for n, t in L if v in n), None)) or next((t for t, q in Q['S'].items() if len(w) > 2 and re.search(r'\b' + re.escape(w), q['n'], re.I)), None)


def twins(w, x, Q, R):          # 같은 말로 시작하는 다른 종목. 컨스텔레이션이 맥주 회사인지 발전 회사인지는 이름만으로 모른다
    if ticker(w) or w.upper() in Q['S']:
        return ''
    o = {}
    for n, t in named(Q, R):
        if t != x and len(flat(w)) > 1 and flat(n).startswith(flat(w)):
            o.setdefault(t, n)
    return ('같은 말로 시작하는 다른 종목도 있어요: ' + ', '.join(f'{n}({t})' for t, n in list(o.items())[:6]) + '. 이쪽을 물은 거면 티커로 다시 불러요') if o else ''


def board(R):
    say('## 매크로 지표(위험 신호와는 상관없이 보여 주기만 한다)', *[f"- {q['n']}: {q['now']} ({q['s']}). 한 달 {q['m1']}, 석 달 {q['m3']}" for q in (R.get('gauge') or {}).get('rows') or []], '')
    say('## 모든 업종(묶음의 가운데 종목)', '업종 | 종목 수 | 반년 | 되돌아온 구간 | 한 달 | 1년 고점에서 | 고점 3% 안 | 반년 상위 5%')
    say(*[f"{q['n']} | {q['k']} | {sg(q['half'])} | {sg(q['back'])} | {sg(q['m1'])} | {sg(q['far'])} | {q['near']} | {', '.join(q.get('top') or [])}" for q in (R.get('survey') or {}).get('rows') or []])


def highs(R, Q):                # 52주 신고가는 수렴과 상관없이 관찰 대상이다. 사는 신호는 아니다
    L, by = {x: q for x, q in Q['S'].items() if q.get('nh')}, {}
    name, tier = {c['tk']: c['name'] for c in R.get('cards') or []}, {c['tk']: c['tier'] for c in R.get('cards') or []}
    for x, q in L.items():
        by.setdefault(q['g'], []).append(x)
    say(f"## 52주 신고가 관찰 목록({md(Q['basis'])} 종가까지 열흘 안에 종가로 쓴 종목 {len(L)}개). 지켜볼 종목이고, 이것만으로 사지 않아요")
    for g, V in sorted(by.items(), key=lambda v: -len(v[1])):
        say(f"- {g}({len(V)}): " + ' / '.join(f"{name.get(x) or L[x]['n']}({x}) {md(L[x]['nh']['f'])}{'부터' if L[x]['nh']['f'] != L[x]['nh']['d'] else ''}, 넘은 가격 {L[x]['nh']['p']} {'위' if L[x]['nh']['on'] else '아래로 되밀림'}, {'리포트가 앞에 세움' if tier.get(x) == 1 else '리포트가 뒤에 둠' if x in tier else '관찰만'}" for x in sorted(V, key=lambda x: L[x].get('p6') or 99)))
    say('' if L else '지금은 없어요', '왜 신고가인지와 더 갈 재료는 여기에 없어요. 따로 찾아요.')


def main():
    a, mode = sys.argv[1:], 'daily'
    if '-h' in a or '--help' in a:
        return print(__doc__)
    date = a.pop(a.index('--date') + 1) if '--date' in a else ''
    if '--weekly' in a:
        mode = 'weekly'
    L = dates(mode)
    if not L and not date:
        raise SystemExit('새 방식으로 나온 위클리가 아직 없어요. 첫 글은 2027년 1월 3일이에요' if mode == 'weekly' else '새 방식의 리포트를 찾지 못했어요')
    R = page(mode, date or L[0])
    T = [w for w in a if not w.startswith('--')]
    if '--read' in a:
        return read(R, mode)
    if '--map' in a:
        return board(R)
    if '--highs' in a:
        return highs(R, json.loads(get('app/v4/ruler.json')))
    if '--bars' in a:
        x = find(T[0], json.loads(get('app/v4/ruler.json')), R) if T else None
        D, B = (R.get('ydays'), (R.get('year') or {}).get(x)) if x in (R.get('year') or {}) else (R.get('days'), (R.get('bars') or {}).get(x))
        if not B:
            raise SystemExit('봉은 리포트에 나온 종목만 있어요: ' + ', '.join(sorted({*(R.get('year') or {}), *(R.get('bars') or {})})))
        return say('date,open,high,low,close', *[','.join([d, *map(str, b)]) for d, b in zip(D, B) if b and None not in b])
    if not T:
        return summary(R, mode)
    Q = json.loads(get('app/v4/ruler.json'))
    say(f"리포트 {R['date']}({md(R['basis'])} 종가), 규칙으로 잰 표 {Q['made']}({md(Q['basis'])} 종가). 장: {R.get('regime')}, 위험 신호 {sum(bool(q['on']) for q in R.get('signals') or [])}개, 새로 사서 채울 수 있는 데까지 {(R.get('tonight') or {}).get('roomt') or '?'}", '')
    for w in T:
        x = find(w, Q, R)
        say(twins(w, x, Q, R) if x else '')
        c = next((c for c in R.get('cards') or [] if c['tk'] == (x or w.upper())), None)
        if c:
            card(c)
        if x:
            if not c:
                say('[52주 신고가를 써서 관찰 대상이에요. 리포트가 카드로 다룬 종목은 아니에요] 왜 신고가인지와 더 갈 재료가 있는지부터 찾고, 그다음에 아래 선과 가격을 써요' if Q['S'][x].get('nh') else '[리포트가 고른 종목이 아니에요] 아래 선과 가격은 재료와 시나리오로 더 갈 수 있다고 본 다음에, 언제 사고 어디서 자를지를 확인하는 데만 써요. 수렴을 뚫었다는 것은 고르는 까닭이 아니에요')
            ruler(x, Q['S'][x], Q, R)
        elif w.upper() in (Q.get('miss') or []):
            say(f'{w}: 상장한 지 얼마 안 돼서 규칙으로 잴 수 없어요. 신고가 선도 손절선도 아직 뜻이 없는 종목이에요')
        elif not c and not (w.isascii() and len(w) <= 6):
            say(f'{w}: 이 이름으로는 못 찾았어요. 표에 없다는 뜻이 아니니 티커로 다시 불러요(예: python3 ask.py GOOGL)')
        elif not c:
            say(f'{w}: 이 표에 없어요. S&P 500과 나스닥 100, 리포트가 따로 넣은 종목만 있고, 상장한 지 얼마 안 된 종목은 빠져요. 값을 어림해서 말하지 말고, 시세를 직접 확인한 뒤 인수인계 글의 계산법으로 재요')
        print()
    say('손절선은 정규장 종가로만, 하드 스탑은 장중에도 봐요. 이 뒤에 나온 소식과 시세는 여기에 없으니 따로 찾아요.')


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except AttributeError:
        pass
    try:
        main()
    except BrokenPipeError:     # head로 앞부분만 볼 때
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
