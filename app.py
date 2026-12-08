# app.py - GLOBAL SCREENER WEBSITE - Works on Phone + PC
# Deploy on Streamlit Cloud - No Python needed for users

import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import urllib.request, urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime

st.set_page_config(page_title="Global Screener - Live", page_icon="📈", layout="wide", initial_sidebar_state="expanded")

# ---------- CSS FOR PHONE - Makes it look like an App ----------
st.markdown("""
<style>
    .main { padding-top: 0rem; }
    .stMetric { background: #f0f2f6; padding: 10px; border-radius: 10px; }
    @media (max-width: 600px) {
        h1 { font-size: 22px !important; }
    }
</style>
""", unsafe_allow_html=True)

# ---------- SESSION STATE - PORTFOLIO (Per Student) ----------
if "cash" not in st.session_state:
    st.session_state.cash = 1000000
    st.session_state.holdings = {}  # ticker -> {qty, avg, name, type}
    st.session_state.history = []
if "watchlist" not in st.session_state:
    st.session_state.watchlist = ["RELIANCE.NS", "TCS.NS", "AAPL"]

# ---------- DATA FUNCTIONS (Cached for Speed) ----------
@st.cache_data(ttl=60)
def fetch_screener(tickers):
    rows=[]
    for t in tickers:
        try:
            s=yf.Ticker(t)
            info=s.info
            hist=s.history(period="5d")
            if hist.empty: continue
            curr=float(hist['Close'].iloc[-1]); prev=float(hist['Close'].iloc[-2]) if len(hist)>1 else curr
            chg=(curr-prev)/prev*100 if prev else 0
            # RSI
            h1=s.history(period="3mo")
            rsi=50
            if not h1.empty:
                delta=h1['Close'].diff(); gain=(delta.where(delta>0,0)).rolling(14).mean(); loss=(-delta.where(delta<0,0)).rolling(14).mean()
                rs=gain/loss; rsi_series=100-(100/(1+rs)); rsi=float(rsi_series.iloc[-1]) if not rsi_series.empty else 50
            rows.append({
                "Ticker": t, "Company": str(info.get("longName", t))[:32],
                "Sector": info.get("sector","N/A"), "Country": info.get("country","N/A"),
                "Price": curr, "Change %": round(chg,2),
                "P/E": round(info.get("trailingPE",0) or 0,1),
                "ROE %": round((info.get("returnOnEquity",0) or 0)*100,1),
                "Div %": round((info.get("dividendYield",0) or 0)*100,2),
                "Beta": round(info.get("beta",1.0) or 1.0,2),
                "Mcap (Cr)": round((info.get("marketCap",0) or 0)/1e7,0),
                "RSI": round(rsi,1),
                "52W High": info.get("fiftyTwoWeekHigh",0), "52W Low": info.get("fiftyTwoWeekLow",0),
            })
        except: continue
    return pd.DataFrame(rows)

@st.cache_data(ttl=60)
def fetch_chart(ticker, period, interval):
    try:
        df=yf.Ticker(ticker).history(period=period, interval=interval)
        return df
    except: return pd.DataFrame()

@st.cache_data(ttl=300)
def fetch_news(ticker, company_name):
    out=[]
    # Yahoo News
    try:
        news=yf.Ticker(ticker).news
        if news:
            for n in news[:10]:
                if "content" in n:
                    c=n["content"]; title=c.get("title","News")
                    link=c.get("canonicalUrl",{}).get("url","") if isinstance(c.get("canonicalUrl"),dict) else ""
                    provider=c.get("provider",{}).get("displayName","Yahoo") if isinstance(c.get("provider"),dict) else "Yahoo"
                    out.append({"Title":title,"Link":link,"Source":provider})
                else:
                    out.append({"Title":n.get("title","News"),"Link":n.get("link",""),"Source":"Yahoo"})
    except: pass
    # Google News RSS
    try:
        q=f"{company_name} stock {ticker}"
        url=f"https://news.google.com/rss/search?q={urllib.parse.quote(q)}&hl=en-IN&gl=IN&ceid=IN:en"
        req=urllib.request.Request(url, headers={"User-Agent":"Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            root=ET.fromstring(resp.read())
            for item in root.findall(".//item")[:10]:
                title=item.findtext("title","")
                if " - " in title: title=title.rsplit(" - ",1)[0]
                out.append({"Title":title,"Link":item.findtext("link",""),"Source":item.find("source").text if item.find("source") is not None else "Google"})
    except: pass
    # Dedupe
    seen=set(); uniq=[]
    for n in out:
        if n["Title"] not in seen: seen.add(n["Title"]); uniq.append(n)
    return uniq[:15]

# ---------- UNIVERSE ----------
GROUPS={
    "🇮🇳 India - Nifty 50": ["RELIANCE.NS","TCS.NS","HDFCBANK.NS","INFY.NS","ICICIBANK.NS","SBIN.NS","ITC.NS","LT.NS","TITAN.NS","TATAMOTORS.NS","WIPRO.NS","BHARTIARTL.NS","HINDUNILVR.NS","MARUTI.NS","TATAPOWER.NS","HCLTECH.NS","SUNPHARMA.NS","TATASTEEL.NS","ONGC.NS","NTPC.NS","BAJFINANCE.NS","ADANIENT.NS","JSWSTEEL.NS","ULTRACEMCO.NS","POWERGRID.NS","COALINDIA.NS","EICHERMOT.NS","BAJAJ-AUTO.NS","BRITANNIA.NS","NESTLEIND.NS","DIVISLAB.NS","DRREDDY.NS","CIPLA.NS","APOLLOHOSP.NS","TECHM.NS","ZOMATO.NS","DMART.NS","TRENT.NS"],
    "🇺🇸 US - S&P / Nasdaq": ["AAPL","MSFT","GOOGL","AMZN","NVDA","META","TSLA","JPM","V","UNH","COST","NFLX","AMD","CRM","ADBE","SHOP","PLTR","UBER","COIN"],
    "🌍 Global": ["HSBA.L","SAP.DE","MC.PA","7203.T","0700.HK","BHP.AX","SHOP.TO","PETR4.SA","ASML"],
    "🥇 Commodities & Crypto": ["GC=F","SI=F","CL=F","NG=F","HG=F","BTC-USD","ETH-USD"],
    "🇮🇳 India - Midcap": ["PERSISTENT.NS","COFORGE.NS","DIXON.NS","POLYCAB.NS","KEI.NS","ASTRAL.NS","HAVELLS.NS","PIDILIT.NS","TATAELXSI.NS","MPHASIS.NS"],
}
INDIAN_MAP={"RELIANCE.NS":("RELIANCE","500325"),"TCS.NS":("TCS","532540"),"HDFCBANK.NS":("HDFCBANK","500180"),"INFY.NS":("INFY","500209"),"ICICIBANK.NS":("ICICIBANK","532174"),"SBIN.NS":("SBIN","500112"),"ITC.NS":("ITC","500875"),"LT.NS":("LT","500510"),"TITAN.NS":("TITAN","500114"),"TATAMOTORS.NS":("TATAMOTORS","500570"),"ZOMATO.NS":("ETERNAL","543320"),"DMART.NS":("DMART","540376"),"TRENT.NS":("TRENT","500251")}

# ---------- TOP BAR ----------
st.title("🌍 Global Stock Screener - Live")
st.caption("Screener.in + TradingView + StockEdge Style | Works on Phone & PC | Paper Trading ₹10,00,000")

# Live Ticker Tape - NIFTY, SENSEX, GOLD, BTC
with st.spinner("Loading live market..."):
    tape_df=fetch_screener(["^NSEI","^BSESN","^NSEBANK","^GSPC","GC=F","BTC-USD"])
if not tape_df.empty:
    cols=st.columns(6)
    for i,(_,r) in enumerate(tape_df.iterrows()):
        name={"^NSEI":"NIFTY 50","^BSESN":"SENSEX","^NSEBANK":"BANK NIFTY","^GSPC":"S&P 500","GC=F":"GOLD","BTC-USD":"BITCOIN"}.get(r["Ticker"],r["Ticker"])
        cols[i].metric(name, f"{r['Price']:,.0f}", f"{r['Change %']:+.2f}%")
    st.markdown("---")

# ---------- SIDEBAR - PORTFOLIO SUMMARY ----------
# Calculate live portfolio value
port_value=st.session_state.cash
port_rows=[]
if st.session_state.holdings:
    live_map={}
    tickers=list(st.session_state.holdings.keys())
    live_df=fetch_screener(tickers)
    for _,r in live_df.iterrows(): live_map[r["Ticker"]]=r["Price"]
    for ticker,h in st.session_state.holdings.items():
        live=live_map.get(ticker, h["avg"])
        # Convert USD to INR
        if ticker.endswith("=F") or "-USD" in ticker or ("." not in ticker and not ticker.startswith("^")):
            live=live*83 if ticker not in ["^NSEI"] else live
        curr_val=h["qty"]*live
        pnl=(live-h["avg"])*h["qty"]
        if h["type"]=="FUTURE": pnl*=5
        port_value+=curr_val
        port_rows.append({"Ticker":ticker,"Name":h["name"],"Type":h["type"],"Qty":h["qty"],"Avg":round(h["avg"],2),"Live":round(live,2),"Value":round(curr_val,2),"P&L":round(pnl,2)})
total_pnl=port_value-1000000
st.sidebar.header("💼 My Portfolio - ₹10L Paper")
st.sidebar.metric("Cash", f"₹{st.session_state.cash:,.0f}")
st.sidebar.metric("Total Value", f"₹{port_value:,.0f}", f"{total_pnl:+,.0f} ({total_pnl/1000000*100:+.2f}%)")
if st.sidebar.button("🔄 Refresh Live Prices"):
    st.cache_data.clear(); st.rerun()
if st.sidebar.button("🗑️ Reset to ₹10L"):
    st.session_state.cash=1000000; st.session_state.holdings={}; st.session_state.history=[]; st.rerun()
st.sidebar.markdown("---")
st.sidebar.info("📱 On phone? Tap ☰ top-left to open this menu. Tap `Refresh` every 2-3 min for live prices.")

# ---------- TABS ----------
tab1, tab2, tab3, tab4, tab5 = st.tabs(["📈 Screener","📉 Live Chart","📰 News & Docs","🥇 Commodities & F&O","💼 Portfolio"])

# ---- TAB 1: SCREENER ----
with tab1:
    st.subheader("📈 Live Screener - Like Screener.in")
    c1,c2,c3=st.columns(3)
    with c1: market=st.selectbox("Market", list(GROUPS.keys()), index=0)
    with c2: max_pe=st.slider("Max P/E", 5, 100, 60)
    with c3: min_roe=st.slider("Min ROE %", 0, 40, 0)
    c4,c5=st.columns(2)
    with c4: sort_by=st.selectbox("Sort By", ["Change %","P/E","ROE %","Mcap (Cr)","RSI"])
    with c5: search_ticker=st.text_input("🔎 Search ANY Ticker (e.g. RELIANCE.NS, AAPL, 7203.T, BTC-USD)", placeholder="Type ticker and press Enter")

    tickers=GROUPS[market].copy()
    if search_ticker:
        tickers=[search_ticker.strip().upper()] + tickers
    # Limit for speed on phone
    tickers=tickers[:40]

    with st.spinner(f"Fetching {len(tickers)} stocks live..."):
        df=fetch_screener(tickers)
    if df.empty:
        st.warning("No data. Check internet / ticker.")
    else:
        df=df[(df["P/E"]<=max_pe) | (df["P/E"]==0)]
        df=df[df["ROE %"]>=min_roe]
        # Verdict
        def verdict(r):
            s=0
            if r["P/E"] and r["P/E"]<20: s+=1
            if r["ROE %"]>15: s+=1
            if r["Change %"]>0: s+=1
            return "🟢 STRONG" if s>=3 else "🟡 WATCH" if s==2 else "🔴 WEAK"
        df["Verdict"]=df.apply(verdict, axis=1)
        df=df.sort_values(sort_by, ascending=False if sort_by!="P/E" else True)
        # Color Change %
        def color_chg(v):
            return f"color: {'green' if v>0 else 'red' if v<0 else 'black'}"
        st.dataframe(df.style.map(color_chg, subset=["Change %"]).format({"Price":"{:.2f}","Change %":"{:+.2f}%","P/E":"{:.1f}","RSI":"{:.1f}"}), use_container_width=True, hide_index=True)
        st.download_button("📥 Download CSV", df.to_csv(index=False).encode(), "screener.csv", "text/csv")
        # BUY
        st.markdown("### 🛒 Buy Stock - Paper Trading")
        b1,b2,b3=st.columns(3)
        with b1: buy_ticker=st.selectbox("Select Stock to Buy", df["Ticker"].tolist())
        with b2: buy_qty=st.number_input("Quantity", min_value=1, value=1)
        with b3:
            if st.button("BUY @ Live Price", type="primary"):
                row=df[df["Ticker"]==buy_ticker].iloc[0]
                price=float(row["Price"])
                # USD -> INR
                if buy_ticker.endswith("=F") or "-USD" in buy_ticker or ("." not in buy_ticker and not buy_ticker.startswith("^")):
                    price=price*83
                cost=buy_qty*price
                if cost>st.session_state.cash: st.error(f"Not enough cash! Need ₹{cost:,.0f}")
                else:
                    st.session_state.cash-=cost
                    key=buy_ticker
                    if key in st.session_state.holdings:
                        o=st.session_state.holdings[key]; tq=o["qty"]+buy_qty; o["avg"]=(o["avg"]*o["qty"]+price*buy_qty)/tq; o["qty"]=tq
                    else: st.session_state.holdings[key]={"qty":buy_qty,"avg":price,"name":row["Company"],"type":"EQUITY"}
                    st.session_state.history.append(f"{datetime.now().strftime('%d-%m %H:%M')} BUY {buy_qty} x {row['Company']} @ ₹{price:,.2f}")
                    st.success(f"Bought {buy_qty} x {row['Company']} @ ₹{price:,.2f}"); st.rerun()

# ---- TAB 2: CHART ----
with tab2:
    st.subheader("📉 Live Chart - TradingView Style")
    cc1,cc2,cc3=st.columns(3)
    with cc1: chart_ticker=st.text_input("Symbol", value="RELIANCE.NS", key="chart_sym")
    with cc2: chart_tf=st.selectbox("Timeframe", ["1D (5-min)","5D","1M","6M","1Y","5Y"])
    with cc3:
        if st.button("Load Chart"): st.cache_data.clear()
    tf_map={"1D (5-min)":("1d","5m"),"5D":("5d","15m"),"1M":("1mo","1d"),"6M":("6mo","1d"),"1Y":("1y","1wk"),"5Y":("5y","1mo")}
    period, interval=tf_map[chart_tf]
    dfc=fetch_chart(chart_ticker, period, interval)
    if not dfc.empty:
        dfc['SMA20']=dfc['Close'].rolling(20).mean(); dfc['SMA50']=dfc['Close'].rolling(50).mean()
        # RSI
        delta=dfc['Close'].diff(); gain=(delta.where(delta>0,0)).rolling(14).mean(); loss=(-delta.where(delta<0,0)).rolling(14).mean(); dfc['RSI']=100-(100/(1+gain/loss))
        curr=float(dfc['Close'].iloc[-1]); prev=float(dfc['Close'].iloc[-2]) if len(dfc)>1 else curr; chg=(curr-prev)/prev*100 if prev else 0
        st.metric(chart_ticker, f"{curr:,.2f}", f"{chg:+.2f}%")
        fig=make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.05, subplot_titles=("Price + SMA 20/50","Volume","RSI"), row_heights=[0.6,0.2,0.2])
        fig.add_trace(go.Candlestick(x=dfc.index, open=dfc['Open'], high=dfc['High'], low=dfc['Low'], close=dfc['Close'], name="Price"), row=1, col=1)
        fig.add_trace(go.Scatter(x=dfc.index, y=dfc['SMA20'], name="SMA 20", line=dict(color="orange")), row=1, col=1)
        fig.add_trace(go.Scatter(x=dfc.index, y=dfc['SMA50'], name="SMA 50", line=dict(color="blue")), row=1, col=1)
        colors=['green' if dfc['Close'].iloc[i]>=dfc['Open'].iloc[i] else 'red' for i in range(len(dfc))]
        fig.add_trace(go.Bar(x=dfc.index, y=dfc['Volume'], name="Volume", marker_color=colors), row=2, col=1)
        fig.add_trace(go.Scatter(x=dfc.index, y=dfc['RSI'], name="RSI", line=dict(color="purple")), row=3, col=1)
        fig.add_hline(y=70, row=3, col=1, line_dash="dash", line_color="red"); fig.add_hline(y=30, row=3, col=1, line_dash="dash", line_color="green")
        fig.update_layout(height=700, showlegend=True, xaxis_rangeslider_visible=False)
        st.plotly_chart(fig, use_container_width=True)
        st.info("🟢 Green Candle = Up | 🔴 Red = Down | Price above SMA 50 = Uptrend | RSI >70 Overbought, <30 Oversold")
        # Buy from chart
        if st.button(f"🛒 BUY {chart_ticker} @ Live Price", key="buy_chart"):
            price=curr*83 if ("." not in chart_ticker and not chart_ticker.startswith("^")) or chart_ticker.endswith("=F") else curr
            if price>st.session_state.cash: st.error("Not enough cash")
            else:
                st.session_state.cash-=price
                if chart_ticker in st.session_state.holdings:
                    o=st.session_state.holdings[chart_ticker]; tq=o["qty"]+1; o["avg"]=(o["avg"]*o["qty"]+price)/tq; o["qty"]=tq
                else: st.session_state.holdings[chart_ticker]={"qty":1,"avg":price,"name":chart_ticker,"type":"EQUITY"}
                st.success(f"Bought 1 x {chart_ticker}"); st.rerun()
    else:
        st.warning("No chart data. Try another ticker / timeframe.")

# ---- TAB 3: NEWS & DOCS ----
with tab3:
    st.subheader("📰 News, Announcements & BSE/NSE Documents")
    nc1,nc2=st.columns([3,1])
    with nc1: news_ticker=st.text_input("Enter Ticker for News", value="RELIANCE.NS", key="news_sym")
    with nc2:
        if st.button("Load News"): st.cache_data.clear()
    if news_ticker:
        # Company Profile
        try:
            info=yf.Ticker(news_ticker).info
            c1,c2,c3,c4=st.columns(4)
            c1.metric("Company", info.get("longName", news_ticker)[:25])
            c2.metric("Sector", info.get("sector","N/A"))
            c3.metric("P/E", f"{info.get('trailingPE','N/A')}")
            c4.metric("ROE", f"{round((info.get('returnOnEquity',0) or 0)*100,1)}%")
            st.write(f"**About:** {info.get('longBusinessSummary','No description')[:800]}")
            st.write(f"**Website:** {info.get('website','')} | **Country:** {info.get('country','')} | **Employees:** {info.get('fullTimeEmployees','')}")
        except: st.write("Profile loading...")
        st.markdown("### 📄 BSE / NSE Official Documents")
        sym=news_ticker.replace(".NS","").replace(".BO","")
        bse_code=INDIAN_MAP.get(news_ticker, (sym,""))[1]
        d1,d2,d3,d4=st.columns(4)
        with d1:
            if news_ticker.endswith(".NS"):
                st.link_button("📄 BSE Announcements", f"https://www.bseindia.com/stock-share-price/{sym}/{bse_code}/")
            else: st.link_button("📄 Yahoo News", f"https://finance.yahoo.com/quote/{news_ticker}/news/")
        with d2: st.link_button("📄 NSE Announcements", f"https://www.nseindia.com/get-quotes/equity?symbol={sym}")
        with d3: st.link_button("📊 Screener.in Page", f"https://www.screener.in/company/{sym}/consolidated/")
        with d4: st.link_button("👥 Shareholding", f"https://www.screener.in/company/{sym}/shareholding/")
        st.markdown("---")
        st.markdown("### 📰 Latest News")
        # Filter buttons
        f1,f2,f3=st.columns(3)
        with f1: news_filter=st.selectbox("Filter News", ["All","Results / Earnings","Dividend / Bonus","Deal / Order"])
        news_list=fetch_news(news_ticker, info.get("longName", news_ticker) if 'info' in locals() else news_ticker)
        # Announcements auto-detect
        keywords=["result","quarter","profit","dividend","bonus","split","board","merger","order","buyback"]
        announces=[n for n in news_list if any(k in n["Title"].lower() for k in keywords)]
        if announces:
            st.markdown("#### 📢 Corporate Announcements (Auto-detected)")
            for a in announces[:5]:
                st.warning(f"📢 {a['Title']} - [{a['Source']}]")
                if a["Link"]: st.markdown(f"[Read Full →]({a['Link']})")
        if news_filter=="Results / Earnings": news_list=[n for n in news_list if any(k in n["Title"].lower() for k in ["result","quarter","profit","earning"])]
        elif news_filter=="Dividend / Bonus": news_list=[n for n in news_list if any(k in n["Title"].lower() for k in ["dividend","bonus","split","buyback"])]
        elif news_filter=="Deal / Order": news_list=[n for n in news_list if any(k in n["Title"].lower() for k in ["deal","order","merger","contract"])]
        for n in news_list:
            st.markdown(f"**{n['Title']}** - *{n['Source']}*")
            if n["Link"]: st.markdown(f"[Read Full Article →]({n['Link']})")
            st.markdown("---")
        if not news_list: st.info("No news found. Try another ticker.")

# ---- TAB 4: COMMODITIES & F&O ----
with tab4:
    st.subheader("🥇 Commodities - Live")
    comm_df=fetch_screener(["GC=F","SI=F","CL=F","NG=F","BTC-USD","ETH-USD"])
    if not comm_df.empty:
        st.dataframe(comm_df[["Ticker","Price","Change %","RSI"]], use_container_width=True, hide_index=True)
        c_ticker=st.selectbox("Buy Commodity", comm_df["Ticker"].tolist())
        c_qty=st.number_input("Qty", min_value=1, value=1, key="comm_qty")
        if st.button("BUY Commodity"):
            row=comm_df[comm_df["Ticker"]==c_ticker].iloc[0]; price=float(row["Price"])*83; cost=c_qty*price
            if cost>st.session_state.cash: st.error("Not enough cash")
            else:
                st.session_state.cash-=cost
                if c_ticker in st.session_state.holdings:
                    o=st.session_state.holdings[c_ticker]; tq=o["qty"]+c_qty; o["avg"]=(o["avg"]*o["qty"]+price*c_qty)/tq; o["qty"]=tq
                else: st.session_state.holdings[c_ticker]={"qty":c_qty,"avg":price,"name":c_ticker,"type":"COMMODITY"}
                st.success(f"Bought {c_qty} x {c_ticker}"); st.rerun()
    st.markdown("---")
    st.subheader("📊 F&O - Futures & Options (5x Leverage)")
    st.warning("FUTURE: Pay 20% margin, P&L 5x | CALL: Bet market UP | PUT: Bet market DOWN | Max loss in Option = Premium")
    f1,f2,f3,f4=st.columns(4)
    with f1: fno_under=st.selectbox("Underlying", ["NIFTY 50","BANK NIFTY","SENSEX","S&P 500"])
    with f2: fno_type=st.selectbox("Type", ["FUTURE","OPTION - CALL","OPTION - PUT"])
    with f3: fno_strike=st.number_input("Strike (for Option)", value=24000)
    with f4: fno_qty=st.number_input("Qty", min_value=1, value=1)
    fno_map={"NIFTY 50":"^NSEI","BANK NIFTY":"^NSEBANK","SENSEX":"^BSESN","S&P 500":"^GSPC"}
    live_fno=fetch_screener([fno_map[fno_under]])
    if not live_fno.empty:
        live_price=float(live_fno.iloc[0]["Price"]); st.metric(f"{fno_under} Live", f"{live_price:,.2f}", f"{live_fno.iloc[0]['Change %']:+.2f}%")
        if st.button("🟢 BUY F&O @ Live Price", type="primary"):
            if "OPTION" in fno_type:
                intrinsic=max(0, live_price-fno_strike) if "CALL" in fno_type else max(0, fno_strike-live_price)
                premium=intrinsic + live_price*0.01 + 50; price=premium; typ="OPTION"; extra=f"{fno_type} Strike {fno_strike}"
            else: price=live_price; typ="FUTURE"; extra=f"FUTURE @ {live_price:,.0f}"
            margin=fno_qty*price*0.20
            if margin>st.session_state.cash: st.error(f"Need margin ₹{margin:,.0f}")
            else:
                st.session_state.cash-=margin
                key=f"{typ}:{fno_map[fno_under]}:{extra}"
                if key in st.session_state.holdings:
                    o=st.session_state.holdings[key]; tq=o["qty"]+fno_qty; o["avg"]=(o["avg"]*o["qty"]+price*fno_qty)/tq; o["qty"]=tq
                else: st.session_state.holdings[key]={"qty":fno_qty,"avg":price,"name":f"{fno_under} {extra}","type":typ}
                st.success(f"Bought F&O! Margin used ₹{margin:,.0f} | Leverage 5x"); st.rerun()

# ---- TAB 5: PORTFOLIO ----
with tab5:
    st.subheader("💼 My Portfolio - Live P&L")
    st.metric("Total Portfolio Value", f"₹{port_value:,.0f}", f"{total_pnl:+,.0f} ({total_pnl/1000000*100:+.2f}%)")
    if port_rows:
        pdf=pd.DataFrame(port_rows)
        st.dataframe(pdf.style.format({"Avg":"{:.2f}","Live":"{:.2f}","Value":"{:.2f}","P&L":"{:.2f}"}), use_container_width=True, hide_index=True)
        # Sell
        s1,s2,s3=st.columns(3)
        with s1: sell_ticker=st.selectbox("Select to Sell", [r["Ticker"] for r in port_rows])
        with s2: sell_qty=st.number_input("Qty to Sell", min_value=1, value=1)
        with s3:
            if st.button("💰 SELL @ Live Price", type="primary"):
                # Find holding
                for k,h in list(st.session_state.holdings.items()):
                    if k==sell_ticker or h["name"]==sell_ticker or k.startswith(sell_ticker):
                        if sell_qty>h["qty"]: st.error("Not enough qty"); break
                        live_df2=fetch_screener([h.get("ticker", sell_ticker) if "ticker" in h else sell_ticker])
                        # Use port_rows live
                        live_val=[r["Live"] for r in port_rows if r["Ticker"]==sell_ticker]
                        live=live_val[0] if live_val else h["avg"]
                        if h["type"] in ["FUTURE","OPTION"]:
                            margin=sell_qty*h["avg"]*0.20; pnl=(live-h["avg"])*sell_qty
                            if h["type"]=="FUTURE": pnl*=5
                            st.session_state.cash+=margin+pnl
                        else: st.session_state.cash+=sell_qty*live
                        h["qty"]-=sell_qty
                        if h["qty"]==0: del st.session_state.holdings[k]
                        st.session_state.history.append(f"SELL {sell_qty} x {sell_ticker} @ ₹{live:,.2f}")
                        st.success(f"Sold {sell_qty} x {sell_ticker}"); st.rerun(); break
    else:
        st.info("No holdings yet. Go to Screener and BUY a stock to start. You have ₹10,00,000 paper money.")
    st.markdown("### 📜 Transaction History")
    for h in reversed(st.session_state.history[-20:]):
        st.write(f"- {h}")
    st.markdown("---")
    st.caption("For Education Only. Not investment advice. Data: Yahoo Finance. Prices may be 15-min delayed.")

# ---------- FOOTER FOR PHONE ----------
st.markdown("---")
st.markdown("**How to use on Phone:** Open this link in Chrome → Tap `⋮` → `Add to Home Screen` → It becomes an App icon like StockEdge!")
