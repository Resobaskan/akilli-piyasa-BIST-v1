import streamlit as st
import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime

st.set_page_config(page_title="Akıllı Piyasa BIST V1", page_icon="📈", layout="wide")
st.markdown("""<style>.block-container{padding-top:1.2rem}.metric-card{padding:.6rem;border-radius:10px}</style>""", unsafe_allow_html=True)
st.title("📈 AKILLI PİYASA BIST V1")
st.caption("RESOBASKAN KATKILARIYLA · Günlük yön + saatlik giriş teyidi · Yalnızca analiz, gerçek emir yok")

# Başlangıç listesi; tam/güncel pazar evreni için CSV yükleme kullanılmalıdır.
DEFAULT_TICKERS = "AEFES AGHOL AGROT AHGAZ AKBNK AKCNS AKFGY AKFYE AKSA AKSEN ALARK ALBRK ALFAS ANHYT ANSGR ARCLK ASELS ASTOR ASUZU BIMAS BIOEN BRSAN BRYAT BSOKE CANTE CCOLA CIMSA CLEBI DOAS DOHOL EGEEN ECILC EKGYO ENERY ENJSA ENKAI EREGL EUPWR FROTO GARAN GESAN GOLTS GUBRF HALKB HEKTS ISCTR ISDMR ISFIN ISGYO ISMEN KARSN KCAER KCHOL KONTR KONYA KOZAA KOZAL KRDMD MAVI MGROS MIATK ODAS OTKAR OYAKC PASEU PETKM PGSUS QUAGR SAHOL SASA SDTTR SISE SKBNK SMRTG SOKM TABGD TAVHL TCELL THYAO TKFEN TOASO TSKB TTKOM TTRAK TUKAS TUPRS TURSG ULKER VAKBN VESBE VESTL YKBNK ZOREN".split()

@st.cache_data(ttl=900, show_spinner=False)
def get_data(symbol, period, interval):
    try:
        df = yf.download(symbol, period=period, interval=interval, auto_adjust=True, progress=False, threads=False)
        if df is None or df.empty:
            return pd.DataFrame()
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        cols = ["Open", "High", "Low", "Close", "Volume"]
        if not set(cols).issubset(df.columns):
            return pd.DataFrame()
        return df[cols].dropna()
    except Exception:
        return pd.DataFrame()

def rsi(s, n=14):
    delta = s.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/n, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/n, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    return 100 - 100/(1+rs)

def indicators(df):
    x = df.copy()
    for n in (20, 50, 200):
        x[f"EMA{n}"] = x.Close.ewm(span=n, adjust=False).mean()
    x["RSI14"] = rsi(x.Close)
    up, down = x.High.diff(), -x.Low.diff()
    plus_dm = pd.Series(np.where((up > down) & (up > 0), up, 0), index=x.index)
    minus_dm = pd.Series(np.where((down > up) & (down > 0), down, 0), index=x.index)
    tr = pd.concat([x.High-x.Low, (x.High-x.Close.shift()).abs(), (x.Low-x.Close.shift()).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1/14, adjust=False).mean().replace(0, np.nan)
    x["PDI"] = 100*plus_dm.ewm(alpha=1/14, adjust=False).mean()/atr
    x["MDI"] = 100*minus_dm.ewm(alpha=1/14, adjust=False).mean()/atr
    dx = 100*(x.PDI-x.MDI).abs()/(x.PDI+x.MDI).replace(0, np.nan)
    x["ADX14"] = dx.ewm(alpha=1/14, adjust=False).mean()
    x["VOL20"] = x.Volume.rolling(20).mean()
    return x

def analyze(ticker):
    d0 = get_data(ticker + ".IS", "2y", "1d")
    h0 = get_data(ticker + ".IS", "60d", "1h")
    if len(d0) < 205 or len(h0) < 30:
        return None
    d, h = indicators(d0), indicators(h0)
    last = d.iloc[-1]
    # Haftalık oran: son günlük kapanış / beş seans önceki kapanış.
    base = d.iloc[-6]
    hour = h.iloc[-1]
    price = float(last.Close)
    weekly_pct = (price / float(base.Close) - 1) * 100 if base.Close else np.nan
    # Yaklaşık destek/direnç: son 20 tamamlanmış günlük mumun dip/tepe aralığı.
    window = d.iloc[-21:-1]
    support, resistance = float(window.Low.min()), float(window.High.max())
    support_gap = (price / support - 1) * 100 if support else np.nan
    resistance_room = (resistance / price - 1) * 100 if price else np.nan
    daily_trend = bool(last.Close > last.EMA50 > last.EMA200 and last.EMA20 > last.EMA50)
    hourly_confirm = bool(hour.Close > hour.EMA20 > hour.EMA50 and hour.PDI > hour.MDI)
    rsi_ok = bool(48 <= hour.RSI14 <= 72)
    adx_ok = bool(hour.ADX14 >= 18)
    volume_ratio = float(hour.Volume/hour.VOL20) if pd.notna(hour.VOL20) and hour.VOL20 else np.nan
    volume_ok = bool(pd.notna(volume_ratio) and volume_ratio >= .8)
    support_ok, room_ok = bool(support_gap <= 6), bool(resistance_room >= 3)
    score = 25*daily_trend + 20*hourly_confirm + 15*rsi_ok + 10*adx_ok + 10*volume_ok + 10*support_ok + 10*room_ok
    if daily_trend and hourly_confirm and rsi_ok and adx_ok and support_ok and room_ok:
        signal = "ALIM ADAYI"
    elif daily_trend and hourly_confirm:
        signal = "TEYİT / KONUM BEKLE"
    else:
        signal = "BEKLE"
    return {"Hisse":ticker,"Sinyal":signal,"Puan":int(score),"Haftalık %":weekly_pct,"Fiyat":price,
            "Destek":support,"Direnç":resistance,"Desteğe Uzaklık %":support_gap,
            "Dirence Potansiyel %":resistance_room,"RSI (1s)":float(hour.RSI14),"ADX (1s)":float(hour.ADX14),
            "+DI (1s)":float(hour.PDI),"-DI (1s)":float(hour.MDI),"Hacim/Ort. (1s)":volume_ratio,
            "Günlük EMA20":float(last.EMA20),"Günlük EMA50":float(last.EMA50),"Günlük EMA200":float(last.EMA200)}

with st.sidebar:
    st.header("Tarama ayarları")
    uploaded = st.file_uploader("Hisse evreni CSV yükle", type=["csv"], help="CSV içinde Hisse adlı sütun veya ilk sütunda BIST kodları olmalı.")
    if uploaded:
        try:
            frame = pd.read_csv(uploaded)
            col = "Hisse" if "Hisse" in frame.columns else frame.columns[0]
            universe = frame[col].dropna().astype(str).str.upper().str.strip().tolist()
        except Exception:
            universe = DEFAULT_TICKERS
            st.error("CSV okunamadı; başlangıç listesi kullanılacak.")
    else:
        universe = DEFAULT_TICKERS
    universe = list(dict.fromkeys(t.replace(".IS", "") for t in universe if t and t != "NAN"))
    count = st.slider("Taranacak hisse sayısı", 10, max(10, len(universe)), min(80, len(universe)), 10)
    universe = universe[:count]
    start = st.button("🔎 TARAMAYI BAŞLAT", type="primary", use_container_width=True)
    st.caption("Veri kaynağı Yahoo Finance / yfinance. Veri gecikmeli, eksik veya erişilemez olabilir.")

st.subheader("Tarama sonuçları")
st.write(f"Evren: **{len(universe)} hisse** · {datetime.now().strftime('%d.%m.%Y %H:%M')}")
st.info("Destek/direnç, son 20 tamamlanmış günlük mumun en düşük/en yüksek seviyelerinden türetilen yaklaşık seviyelerdir; kesin işlem seviyesi değildir.")
if start:
    results=[]
    bar=st.progress(0)
    status=st.empty()
    for i, ticker in enumerate(universe):
        status.write(f"Veri inceleniyor: {ticker} ({i+1}/{len(universe)})")
        row=analyze(ticker)
        if row is not None:
            results.append(row)
        bar.progress((i+1)/len(universe))
    status.empty(); bar.empty()
    if results:
        st.session_state["results"] = pd.DataFrame(results).sort_values(["Puan","Haftalık %"], ascending=[False,False])
        st.success(f"{len(results)} hisse için veri alındı. Veri alınamayan semboller listelenmedi.")
    else:
        st.error("Veri alınamadı. Sembol biçimini ve veri kaynağı erişimini kontrol edin.")

if "results" in st.session_state:
    data=st.session_state["results"]
    a,b,c=st.columns(3)
    a.metric("ALIM ADAYI", int((data.Sinyal=="ALIM ADAYI").sum()))
    b.metric("TEYİT / KONUM BEKLE", int((data.Sinyal=="TEYİT / KONUM BEKLE").sum()))
    c.metric("Verisi gelen", len(data))
    signals=st.multiselect("Sinyal filtresi", data.Sinyal.unique().tolist(), default=data.Sinyal.unique().tolist())
    view=data[data.Sinyal.isin(signals)]
    columns=["Hisse","Sinyal","Puan","Haftalık %","Fiyat","Destek","Direnç","Desteğe Uzaklık %","Dirence Potansiyel %","RSI (1s)","ADX (1s)","+DI (1s)","-DI (1s)"]
    st.dataframe(view[columns].style.format({"Haftalık %":"{:+.2f}%","Fiyat":"{:.2f}","Destek":"{:.2f}","Direnç":"{:.2f}","Desteğe Uzaklık %":"{:.2f}%","Dirence Potansiyel %":"{:.2f}%","RSI (1s)":"{:.1f}","ADX (1s)":"{:.1f}","+DI (1s)":"{:.1f}","-DI (1s)":"{:.1f}"}), use_container_width=True, height=560)
    st.download_button("📥 Sonuçları CSV indir", view.to_csv(index=False).encode("utf-8-sig"), file_name="akilli_piyasa_bist_sonuclari.csv", mime="text/csv")
    if not view.empty:
        selected=st.selectbox("Hisse detayını gör", view.Hisse.tolist())
        r=view[view.Hisse==selected].iloc[0]
        st.markdown(f"### {selected} · {r['Sinyal']}")
        m1,m2,m3,m4=st.columns(4)
        m1.metric("Haftalık değişim",f"{r['Haftalık %']:+.2f}%")
        m2.metric("Fiyat",f"{r['Fiyat']:.2f} TL")
        m3.metric("Destek",f"{r['Destek']:.2f} TL")
        m4.metric("Direnç",f"{r['Direnç']:.2f} TL")
else:
    st.warning("Henüz tarama yapılmadı. Soldan hisse evrenini seçip taramayı başlat.")

st.caption("Bu uygulama karar destek amaçlıdır; yatırım tavsiyesi veya kâr garantisi değildir. İlk sürümde veri kaynağı ve destek/direnç yöntemi sınırlıdır.")
