# 미해결 감사 · 검사 항목 (`audit_open.md` · 고침 4회차 종료)

- 감사 판정: **REJECT** (고침 상한 2회 도달로 추가 재실행 중단 → 사람 검토 H로 넘김)
- Python 검사: `passed=False` · 실패 8건 · 경고 25건

## 독립 감사관 남은 지적 (장별)
### ch_dissect_PANW
- **[A1 · block] :** checks.json의 passed가 false예요. PANW earnings_track의 fcf_def 칸에 허용값('company_adjusted' 또는 'ocf_minus_capex') 대신 한국어 설명문('영업현금흐름에서 설비투자를 뺀 표준 FCF')이 들어가 Q9에서 4건이 불합격했어요. 규칙상 audit.passed는 반드시 false예요.
  - 권고: fcf_def 칸 값을 'ocf_minus_capex'로 바꾸고, 설명문은 note나 캡션 같은 표시용 칸으로 옮겨요. FTNT·ABNB 표는 이미 이 형식을 따르고 있어요.
- **[A10 · warn] :** '(지난 회계연도 연차 보고서·1분기 분기 보고서 기준)'이라고만 적고 각주 번호가 없어요. 이 숫자는 출처 [29]에 들어 있어요.
  - 권고: 해당 문장에 [29]를 달아요.
- **[A11 · note] :** 6문장 문단이고, '+0.48%에서 +2.51%까지, 평균 +1.22%'처럼 한 문장에 숫자가 3개 들어 있어요. 바로 아래 filing_excerpt 표에 같은 내용이 있어요.
  - 권고: 상회 폭 숫자는 표에 맡기고, 글은 '평소 상회 폭을 모두 넘어야 닿는 문턱'이라는 해석으로 줄여요.

### ch_dissect_AAPL
- **[A2 · block] :** AAPL earnings_track도 같은 원인으로 Q9에서 4건이 불합격했어요.
  - 권고: PANW와 똑같이 fcf_def를 'ocf_minus_capex'로 바꿔요.

### ch_calendar
- **[A3 · block] :** 애플 매출총이익률 근거를 담은 문단이 7문장이에요. 기준 10이 즉시 불합격으로 정한 '7~9문장 뭉침'에 해당해요. 근거 세 가지는 이미 애플 해부 장에 있는 내용을 되풀이한 것이기도 해요.
  - 권고: 주장(46.5% 이상과 불리한 기저 기록) 문단 하나와 근거 세 가지 문단 하나로 나눠요. 근거는 애플 해부 장을 가리키는 한 문장으로 줄여요.
- **[A4 · block] :** 포티넷의 지난 4분기 가이던스 대비 실적 문단이 6문장이에요. '2026년 1분기는 $1.70B~$1.76B 범위에서 $1.85B(+5.09%), 2분기는 $1.83B~$1.93B 범위에서 $2.05B(+6.11%)였어요'처럼 한 문장에 숫자가 6~8개 나열돼 있어요. 같은 장의 '시장 기대·우리 예측' 표와도 내용이 겹쳐요.
  - 권고: 분기별 가이던스 범위와 실적은 표(기존 포티넷 기준점 표에 행 추가)로 옮겨요. 글에는 '네 분기 중 세 번 상단을 넘었지만 직전 분기는 상단에 못 미쳤다'는 해석만 남겨요.
- **[A6 · warn] :** BP2(FTNT 2027년 가이던스 중간값 $9.20B 이상)는 exceeds_4q_beat_norm이 false예요. 본문도 스스로 '대담한 예측이라고 내세우지 않는다'고 적었어요. 2차 컨센서스보다 +1.77% 높다는 점만으로 '컨센서스와 다른 대담한 숫자'라는 요건을 채우는지 근거가 약해요. 전년 같은 기준 표본(+0.0%~+1.3%)도 한 번뿐이에요.
  - 권고: 문턱을 전년 첫 가이던스의 컨센서스 상회 폭을 분명히 넘는 수준으로 올리거나, 시장의 정점 가정과 정면으로 반대되는 1차 근거(청구액·이연매출 증가 속도)를 숫자로 보강해요. 둘 다 어렵다면 큰 예측 자리에서 내리는 쪽을 검토해요.
- **[A9 · warn] :** outline은 '갈래 전환 조건은 전환마다 한 번씩만 규칙 문장으로 둔다'고 정했어요. 그런데 STRESS·SLOWDOWN·PIVOT 켜기 규칙이 ch_break와 ch_calendar에 거의 같은 문장으로 두 번씩 나와요.
  - 권고: ch_calendar에서는 변수 대응표만 남기고, 규칙 문장은 ch_break를 가리키는 한 줄로 바꿔요.
- **[A12 · note] :** 60E 지원 종료의 source_type이 '가이던스'로, 플레이북 조건 만기는 '연준'으로 잘못 붙어 있어요.
  - 권고: 각각 '제품 수명주기 공지', '내부 채점 일정'처럼 실제 성격에 맞게 바꿔요.

### ch_dissect_FTNT
- **[A5 · block] :** FTNT는 1년 동안 SPY보다 +109.8%p 앞선 후보 상위권 종목이에요. 그런데 '제품 이익률과 2027년 역기저에 대한 의심이 남아 있다'와 '시장이 의심을 거뒀다고 보기는 일러요'라는 진단의 핵심 근거가 10/28 하루 -20%~-25% 급락이라는 주가 움직임이에요. 기준 14는 시장 믿음 진단을 날짜가 찍힌 기관 의견·추정치·포지션 자료로만 하도록 정해요.
  - 권고: 의심 진단은 날짜가 찍힌 자료로만 해요(2026년 12월 2027년 매출 컨센서스 약 $9.04B와 브로커 의견 날짜). 10/28 급락은 '가격이 실적에 보인 반응'으로만 쓰고, 시장 믿음의 근거에서는 빼요.

### ch_dissect_FTNT, ch_dissect_ABNB
- **[A7 · warn] :** FTNT 폐기선은 종가 $173.11보다 약 21% 아래, ABNB는 22.79% 아래예요. PANW 장은 '200일선이 30% 넘게 아래라 폐기선으로 쓰지 않는다'며 작업대 박스와 50일선으로 두 단계 선을 세웠어요. 두 장은 그 기준이 일관되지 않고, 분기 안에 닿기 어려운 느슨한 선에 가까워요.
  - 권고: PANW처럼 가까운 1차 경계선(작업대 선이나 50일선)을 더해 두 단계 폐기선으로 맞춰요.

### ch_dissect_PANW, ch_dissect_FTNT
- **[A8 · warn] :** ABNB·AAPL은 200일선 이격률 수치가 있는데 PANW·FTNT는 null이에요. 그 자리에 '정확한 이격률은 장부 계산값을 써요'라는 도구 중심 문구가 들어가 있어요. 화면에 노출되면 기록원식 문장이고, 계산값이 빠져 있다는 뜻이기도 해요.
  - 권고: vs200_pct를 계산 단계에서 채우고, vs200_note의 장부 문구는 지워요.

## Python Q1~Q23 남은 실패 (8건)
- **[Q9] `story_blocks[60].reports[0].fcf_def`**: PANW earnings_track fcf_def가 허용값(['company_adjusted', 'ocf_minus_capex'])이 아니에요(영업현금흐름에서 설비투자를 뺀 표준 FCF)
- **[Q9] `story_blocks[60].reports[1].fcf_def`**: PANW earnings_track fcf_def가 허용값(['company_adjusted', 'ocf_minus_capex'])이 아니에요(영업현금흐름에서 설비투자를 뺀 표준 FCF)
- **[Q9] `story_blocks[60].reports[2].fcf_def`**: PANW earnings_track fcf_def가 허용값(['company_adjusted', 'ocf_minus_capex'])이 아니에요(영업현금흐름에서 설비투자를 뺀 표준 FCF)
- **[Q9] `story_blocks[60].reports[3].fcf_def`**: PANW earnings_track fcf_def가 허용값(['company_adjusted', 'ocf_minus_capex'])이 아니에요(영업현금흐름에서 설비투자를 뺀 표준 FCF)
- **[Q9] `story_blocks[142].reports[0].fcf_def`**: AAPL earnings_track fcf_def가 허용값(['company_adjusted', 'ocf_minus_capex'])이 아니에요(영업현금흐름에서 설비투자를 뺀 표준 FCF)
- **[Q9] `story_blocks[142].reports[1].fcf_def`**: AAPL earnings_track fcf_def가 허용값(['company_adjusted', 'ocf_minus_capex'])이 아니에요(영업현금흐름에서 설비투자를 뺀 표준 FCF)
- **[Q9] `story_blocks[142].reports[2].fcf_def`**: AAPL earnings_track fcf_def가 허용값(['company_adjusted', 'ocf_minus_capex'])이 아니에요(영업현금흐름에서 설비투자를 뺀 표준 FCF)
- **[Q9] `story_blocks[142].reports[3].fcf_def`**: AAPL earnings_track fcf_def가 허용값(['company_adjusted', 'ocf_minus_capex'])이 아니에요(영업현금흐름에서 설비투자를 뺀 표준 FCF)
