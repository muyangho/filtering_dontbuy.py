import streamlit as st
import yfinance as yf
import pandas as pd
import re
import FinanceDataReader as fdr

# 페이지 설정
st.set_page_config(page_title="Smart Stock Filter", page_icon="🛡️", layout="wide")

st.markdown("""
    <style>
    .main { background-color: #f8f9fa; }
    .stButton>button { width: 100%; border-radius: 5px; height: 3em; font-weight: bold; }
    </style>
    """, unsafe_allow_html=True)

st.title("🛡️ 지능형 주식 리스크 필터 (US/KR)")
st.info("역사적으로 증명된 '피해야 할 종목'의 4가지 재무 원칙을 기준으로 분석합니다.")

# ----------------------------------------------------
# 1. 한국 주식 종목명/코드 맵핑 데이터 캐싱 (속도 최적화)
# ----------------------------------------------------
@st.cache_data
def load_krx_mapping():
    try:
        # KRX (코스피, 코스닥 등) 전체 종목 가져오기
        df_krx = fdr.StockListing('KRX')
        name_to_ticker = {}
        code_to_ticker = {}
        
        for _, row in df_krx.iterrows():
            code = str(row['Code']).zfill(6)
            name = str(row['Name'])
            market = str(row['Market'])
            
            # yfinance 검색을 위한 티커 접미사 생성
            if market == 'KOSPI':
                ticker = f"{code}.KS"
            elif market == 'KOSDAQ':
                ticker = f"{code}.KQ"
            else:
                ticker = f"{code}.KS"
                
            name_to_ticker[name] = ticker
            code_to_ticker[code] = ticker
            
        return name_to_ticker, code_to_ticker
    except Exception as e:
        st.error(f"한국 주식 목록을 불러오는 데 실패했습니다: {e}")
        return {}, {}

kr_name_dict, kr_code_dict = load_krx_mapping()

# ----------------------------------------------------
# 2. 시장 선택 기능
# ----------------------------------------------------
col_m1, col_m2 = st.columns(2)
with col_m1:
    us_mode = st.button("🇺🇸 미국 주식 모드", type="primary" if st.session_state.get('market') == 'US' else "secondary")
    if us_mode: st.session_state['market'] = 'US'
with col_m2:
    kr_mode = st.button("🇰🇷 한국 주식 모드", type="primary" if st.session_state.get('market') == 'KR' else "secondary")
    if kr_mode: st.session_state['market'] = 'KR'

if 'market' not in st.session_state:
    st.session_state['market'] = 'US'

current_market = st.session_state['market']
st.write(f"현재 선택된 시장: **{'미국' if current_market == 'US' else '한국'}**")

# ----------------------------------------------------
# 3. 티커 검색 로직
# ----------------------------------------------------
def search_ticker(query, market):
    query = query.strip()
    if market == 'KR':
        # 1) 정확한 회사 이름으로 검색 (예: 롯데케미칼)
        if query in kr_name_dict:
            return [kr_name_dict[query]]
        # 2) 6자리 숫자로 검색 (예: 011170)
        elif query in kr_code_dict:
            return [kr_code_dict[query]]
        elif query.isdigit() and len(query) == 6:
            return [f"{query}.KS", f"{query}.KQ"]
    else: 
        # 미국 시장 처리
        try:
            # 영어 티커일 경우 그대로 사용
            if len(query) <= 5 and query.isalpha():
                return [query.upper()]
            
            # 회사명일 경우 yfinance Search 활용
            search = yf.Search(query, max_results=2)
            for res in search.quotes:
                symbol = res['symbol']
                # OTC나 다른 국가 상장 주식 필터링
                if '.' not in symbol or symbol.endswith('.O') or symbol.endswith('.N'):
                    return [symbol]
        except:
            pass
    return []

# ----------------------------------------------------
# 4. 분석 실행 및 UI 출력
# ----------------------------------------------------
tickers_input = st.text_area(
    "종목명 또는 티커(코드)를 입력하세요", 
    placeholder="예: Apple, 테슬라, 삼성전자, 005930, 메가터치\n(띄어쓰기, 줄바꿈, 콤마로 구분 가능)",
    height=150
)

if st.button("🔍 재무 건전성 분석 시작"):
    raw_queries = re.split(r'[\s,]+', tickers_input.strip())
    queries = [q for q in raw_queries if q]

    if not queries:
        st.warning("분석할 종목을 입력해주세요.")
    else:
        results = []
        progress_bar = st.progress(0)
        
        for idx, q in enumerate(queries):
            target_tickers = search_ticker(q, current_market)
            
            if not target_tickers:
                results.append({
                    "입력값": q, "종목명": "-", "티커": "-",
                    "순이익 적자": "❌ 검색 실패", "현금흐름 마이너스": "-", 
                    "유동비율 100%↓": "-", "부채비율 200%↑": "-", "위험 점수": "-"
                })
                continue
                
            for ticker in target_tickers:
                try:
                    stock = yf.Ticker(ticker)
                    info = stock.info
                    name = info.get('longName', info.get('shortName', q))
                    
                    # 지표 추출
                    net_income = info.get('netIncomeToCommon')
                    op_cash = info.get('operatingCashflow')
                    cur_ratio = info.get('currentRatio')
                    debt_eq = info.get('debtToEquity')
                    
                    # 리스크 판별 로직 (데이터가 없으면 None 유지)
                    r1 = net_income < 0 if net_income is not None else None
                    r2 = op_cash < 0 if op_cash is not None else None
                    r3 = cur_ratio < 1 if cur_ratio is not None else None
                    r4 = debt_eq > 200 if debt_eq is not None else None
                    
                    # 데이터 존재 여부 확인
                    if r1 is None and r2 is None and r3 is None and r4 is None:
                        danger_status = "⚠️ 재무 데이터 없음"
                    else:
                        risk_score = sum(filter(None, [r1, r2, r3, r4]))
                        danger_status = f"{risk_score}/4"
                    
                    # 상태 출력 포매팅
                    def format_status(r):
                        if r is True: return "🚩 위험"
                        elif r is False: return "✅ 통과"
                        else: return "➖ 없음"

                    results.append({
                        "입력값": q,
                        "종목명": name,
                        "티커": ticker,
                        "순이익 적자": format_status(r1),
                        "현금흐름 마이너스": format_status(r2),
                        "유동비율 100%↓": format_status(r3),
                        "부채비율 200%↑": format_status(r4),
                        "위험 점수": danger_status
                    })
                except Exception as e:
                    results.append({
                        "입력값": q, "종목명": "-", "티커": ticker,
                        "순이익 적자": "❌ 에러 발생", "현금흐름 마이너스": "-", 
                        "유동비율 100%↓": "-", "부채비율 200%↑": "-", "위험 점수": "-"
                    })
                    
            progress_bar.progress((idx + 1) / len(queries))

        if results:
            df = pd.DataFrame(results)
            st.subheader("📊 리스크 분석 보고서")
            
            # 셀 색상 하이라이팅 함수
            def highlight_cells(val):
                if '🚩' in str(val) or '❌' in str(val):
                    return 'color: #ff4b4b; font-weight: bold'
                elif '✅' in str(val):
                    return 'color: #00cc66'
                elif '⚠️' in str(val) or '➖' in str(val):
                    return 'color: #f1c40f'
                return ''
                
            styled_df = df.style.map(highlight_cells)
            st.dataframe(styled_df, use_container_width=True, hide_index=True)