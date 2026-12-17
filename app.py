import time
import requests
import pandas as pd
import numpy as np
import streamlit as st
import yfinance as yf
from streamlit_autorefresh import st_autorefresh

st.set_page_config(page_title="Akıllı Piyasa V1", page_icon="📊", layout="wide")
st.title("📊 Akıllı Piyasa V1")
st.caption("Kripto + BIST | 15 dakikalık otomatik tarama | Türkçe karar destek sistemi")
st.warning("Bu uygulama yatırım tavsiyesi veya otomatik işlem robotu değildir. Veriler gecikmeli/eksik olabilir. İlk sürüm yalnızca izleme ve sanal değerlendirme içindir.")

CRYPTO = ["BTCUSDT","ETHUSDT","XRPUSDT","FETUSDT","SOLUSDT","BNBUSDT","ADAUSDT","DOGEUSDT","AVAXUSDT","LINKUSDT"]
BIST = ["ASELS.IS","ISMEN.IS","TUPRS.IS","AEFES.IS","MAVI.IS","TCELL.IS","GARAN.IS","EREGL.IS","ECILC.IS","AHGAZ.IS","TURSG.IS","TTRAK.IS"]

with st.sidebar:
    st.header("Tarama ayarları")
    interval = st.selectbox("Otomatik yenileme", [5, 15, 30, 60], index=1, format_func=lambda x: f"{x} dakikada bir")
    crypto_symbols = st.multiselect("Kripto listesi", CRYPTO, default=CRYPTO)
    bist_symbols = st.multiselect("BIST listesi", BIST, default=BIST)
    st.caption("İlk sürümde seçili semboller taranır. Tüm BIST evreni ve otomatik coin keşfi sonraki sürüme bırakılmıştır.")
    st.caption("BIST verisi Yahoo Finance üzerinden gelir; gecikmeli olabilir ve ücretsiz kaynak değişebilir.")

st_autorefresh(interval=interval*60*1000, key="refresh")
st.caption(f"Son tarama zamanı: {time.strftime('%d.%m.%Y %H:%M:%S')}")

def rsi(series, period=14):
    delta = series.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/period, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    return 100 - (100/(1+rs))

def adx(df, period=14):
    h, l, c = df["High"], df["Low"], df["Close"]
    up = h.diff()
    down = -l.diff()
    plus_dm = pd.Series(np.where((up > down) & (up > 0), up, 0), index=df.index)
    minus_dm = pd.Series(np.where((down > up) & (down > 0), down, 0), index=df.index)
    tr = pd.concat([(h-l), (h-c.shift()).abs(), (l-c.shift()).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1/period, adjust=False).mean()
    plus_di = 100 * plus_dm.ewm(alpha=1/period, adjust=False).mean() / atr.replace(0,np.nan)
    minus_di = 100 * minus_dm.ewm(alpha=1/period, adjust=False).mean() / atr.replace(0,np.nan)
    dx = 100 * (plus_di-minus_di).abs() / (plus_di+minus_di).replace(0,np.nan)
    return dx.ewm(alpha=1/period, adjust=False).mean(), plus_di, minus_di

def score_frame(df):
    df = df.copy().dropna()
    if len(df) < 210:
        raise ValueError("Yeterli geçmiş veri yok (en az 210 mum gerekli).")
    c = df["Close"]
    v = df["Volume"].replace(0, np.nan)
    ema20, ema50, ema200 = c.ewm(span=20).mean(), c.ewm(span=50).mean(), c.ewm(span=200).mean()
    rr = rsi(c)
    ax, pdi, mdi = adx(df)
    vol_ratio = v.iloc[-1] / v.tail(20).mean() if v.tail(20).mean() else np.nan
    # Yakın dönem destek/direnç: son 20 tamamlanmış mumun en düşük/yüksek değeri
    support = df["Low"].iloc[-21:-1].min()
    resistance = df["High"].iloc[-21:-1].max()
    price = float(c.iloc[-1])
    dist_support = (price-support)/price*100 if price else np.nan
    dist_res = (resistance-price)/price*100 if price else np.nan
    score = 0
    score += 20 if price > ema200.iloc[-1] else 0
    score += 10 if ema20.iloc[-1] > ema50.iloc[-1] else 0
    score += 10 if ema50.iloc[-1] > ema200.iloc[-1] else 0
    score += 10 if 45 <= rr.iloc[-1] <= 68 else (5 if 35 <= rr.iloc[-1] < 45 else 0)
    score += 10 if ax.iloc[-1] >= 20 and pdi.iloc[-1] > mdi.iloc[-1] else 0
    score += 15 if vol_ratio >= 1.5 else (8 if vol_ratio >= 1.15 else 0)
    score += 15 if 0 <= dist_support <= 3.0 else (8 if 3 < dist_support <= 5 else 0)
    score += 10 if dist_res > 3 else (5 if dist_res > 1.5 else 0)
    if score >= 75:
        decision = "ALIM ADAYI"
    elif score >= 55:
        decision = "BEKLE / TEYİT"
    else:
        decision = "RİSKLİ"
    return {
        "Fiyat": price, "Puan": int(score), "Karar": decision,
        "RSI": float(rr.iloc[-1]), "ADX": float(ax.iloc[-1]),
        "Hacim x": float(vol_ratio) if pd.notna(vol_ratio) else np.nan,
        "Destek": float(support), "Direnç": float(resistance),
        "Desteğe %": float(dist_support), "Dirence %": float(dist_res),
        "EMA200 üstü": bool(price > ema200.iloc[-1]),
        "DI yönü": "Alıcı" if pdi.iloc[-1] > mdi.iloc[-1] else "Satıcı"
    }

def get_crypto(symbol, interval="1h", limit=260):
    url = "https://data-api.binance.vision/api/v3/klines"
    r = requests.get(url, params={"symbol":symbol,"interval":interval,"limit":limit}, timeout=15)
    r.raise_for_status()
    rows = r.json()
    df = pd.DataFrame(rows, columns=["OpenTime","Open","High","Low","Close","Volume","CloseTime","QuoteVolume","Trades","TakerBuyBase","TakerBuyQuote","Ignore"])
    for col in ["Open","High","Low","Close","Volume"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df[["Open","High","Low","Close","Volume"]]

def get_bist(symbol):
    data = yf.download(symbol, period="1y", interval="1h", auto_adjust=True, progress=False, threads=False)
    if data is None or data.empty:
        raise ValueError("Yahoo Finance veri döndürmedi.")
    if isinstance(data.columns, pd.MultiIndex):
        data.columns = data.columns.get_level_values(0)
    return data[["Open","High","Low","Close","Volume"]].dropna()

rows, errors = [], []
progress = st.progress(0)
items = [("Kripto", s) for s in crypto_symbols] + [("BIST", s) for s in bist_symbols]
for i, (market, symbol) in enumerate(items):
    try:
        frame = get_crypto(symbol) if market == "Kripto" else get_bist(symbol)
        result = score_frame(frame)
        result.update({"Piyasa": market, "Kod": symbol})
        rows.append(result)
    except Exception as e:
        errors.append(f"{symbol}: {str(e)[:140]}")
    progress.progress((i+1)/max(len(items),1))

if rows:
    out = pd.DataFrame(rows).sort_values(["Puan","Hacim x"], ascending=False)
    st.subheader("Tarama sonuçları")
    c1,c2,c3 = st.columns(3)
    c1.metric("Taranan başarılı", len(rows))
    c2.metric("Alım adayı", int((out["Karar"]=="ALIM ADAYI").sum()))
    c3.metric("Riskli", int((out["Karar"]=="RİSKLİ").sum()))
    st.dataframe(out[["Piyasa","Kod","Puan","Karar","Fiyat","RSI","ADX","Hacim x","Destek","Direnç","Desteğe %","Dirence %","EMA200 üstü","DI yönü"]], use_container_width=True, hide_index=True)
    csv = out.to_csv(index=False).encode("utf-8-sig")
    st.download_button("Sonuçları CSV indir", csv, "akilli_piyasa_tarama.csv", "text/csv")
    st.subheader("En yüksek puanlı adaylar")
    st.dataframe(out.head(5)[["Piyasa","Kod","Puan","Karar","RSI","Hacim x","Destek","Direnç"]], use_container_width=True, hide_index=True)
else:
    st.error("Hiçbir sembolden veri alınamadı. İnternet bağlantısını veya veri kaynağını kontrol edin.")

if errors:
    with st.expander(f"Veri alınamayan semboller ({len(errors)})"):
        for err in errors:
            st.write("• " + err)

st.divider()
st.markdown("""
**Puanlama nasıl çalışıyor?** Trend (EMA20/50/200), RSI, ADX ve yönsel hareket, hacim oranı ve son 20 mumun destek/direnç konumu birlikte puanlanır. Puan bir olasılık veya başarı yüzdesi değildir.

**Önemli sınırlamalar**
- Kripto tarafı Binance Spot USDT paritelerinin herkese açık mum verisini kullanır; hesap/API anahtarı gerekmez.
- BIST tarafı ücretsiz Yahoo Finance verisini kullanır. Gecikme, eksik mum, sembol uyumsuzluğu ve erişim kesintisi olabilir.
- İlk sürüm gerçek aracı kurum net akışını, gerçek zamanlı BIST emir defterini veya güvenilir balina takibini ölçmez.
- Destek/direnç son 20 mumun basit en düşük/en yüksek değeridir; profesyonel emir seviyesi değildir.
- İşlem emri göndermez, hesap bilgisi istemez ve otomatik alım-satım yapmaz.
""")
