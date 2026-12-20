from __future__ import annotations

import io
import sqlite3
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import streamlit as st
from streamlit_autorefresh import st_autorefresh

APP_NAME = "AKILLI PİYASA V2"
DB_PATH = "akilli_piyasa_midas.sqlite3"
TZ = ZoneInfo("Europe/Istanbul")
REQUIRED = {"Coin", "Zaman", "Acilis", "Yuksek", "Dusuk", "Kapanis", "Hacim"}

st.set_page_config(page_title=APP_NAME, page_icon="📊", layout="wide", initial_sidebar_state="collapsed")
st.markdown("""
<style>
.block-container{max-width:1600px;padding-top:1rem;padding-bottom:2rem}
.ap-brand{font-size:1rem;letter-spacing:.08em;font-weight:800;color:#3b82f6}
div[data-testid="stMetric"]{border:1px solid rgba(130,150,180,.22);padding:10px;border-radius:12px}
.small-note{font-size:.82rem;opacity:.78}
</style>
""", unsafe_allow_html=True)

st.title("📊 AKILLI PİYASA V2")
st.markdown('<div class="ap-brand">RESOBASKAN KATKILARIYLA</div>', unsafe_allow_html=True)
st.caption("Yalnızca Midas verisi · Günlük ana yön · 4 saatlik formasyon · Saatlik giriş teyidi")
st.warning("Bu uygulama analiz ve karar desteği içindir. Gerçek emir göndermez. Puan, kazanma olasılığı değildir.")

# Midas Türkiye için doğrulanmış, herkese açık geliştirici piyasa-verisi API'si bulunmadığından
# uygulama başka borsaya bağlanmaz ve Midas uygulamasının özel uç noktalarını taklit/scrape etmez.
# Veri, kullanıcı tarafından Midas kaynaklı OHLCV CSV olarak sağlandığında analiz edilir.

with st.sidebar:
    st.header("Tarama ayarları")
    refresh_min = st.selectbox("Ekran yenileme", [1, 5, 15], index=2, format_func=lambda x: f"{x} dakikada bir")
    st.caption("Ekran yenilemesi veri kaynağından yeni veri çekildiği anlamına gelmez.")
    st.caption("Bu sürüm yalnızca Midas kaynaklı yüklenen veriyi işler. Başka borsa bağlantısı yoktur.")
    uploaded = st.file_uploader("Midas OHLCV CSV dosyası", type=["csv"], help="Sütunlar: Coin, Zaman, Acilis, Yuksek, Dusuk, Kapanis, Hacim. Zaman dilimi ayrıca ZamanDilimi sütununda 1d / 4h / 1h olarak verilebilir.")
    show_all = st.checkbox("Tüm teknik ayrıntıları tabloda göster", value=True)

st_autorefresh(interval=refresh_min * 60 * 1000, key="ui_refresh")

# ---------- Kalıcı yerel veri deposu ----------
def db_conn():
    return sqlite3.connect(DB_PATH, check_same_thread=False)


def init_db():
    with db_conn() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS candles (
            coin TEXT NOT NULL, timeframe TEXT NOT NULL, ts TEXT NOT NULL,
            open REAL, high REAL, low REAL, close REAL, volume REAL,
            source TEXT NOT NULL DEFAULT 'MIDAS_CSV',
            PRIMARY KEY(coin,timeframe,ts)
        )""")


def normalize_upload(file) -> pd.DataFrame:
    raw = pd.read_csv(file)
    aliases = {
        "symbol":"Coin", "coin":"Coin", "kod":"Coin",
        "timestamp":"Zaman", "time":"Zaman", "date":"Zaman", "tarih":"Zaman",
        "open":"Acilis", "high":"Yuksek", "low":"Dusuk", "close":"Kapanis", "volume":"Hacim",
        "zaman_dilimi":"ZamanDilimi", "timeframe":"ZamanDilimi", "periyot":"ZamanDilimi"
    }
    rename = {c: aliases[c.strip().lower()] for c in raw.columns if c.strip().lower() in aliases}
    raw = raw.rename(columns=rename)
    if "ZamanDilimi" not in raw.columns:
        raw["ZamanDilimi"] = "1h"
    missing = REQUIRED - set(raw.columns)
    if missing:
        raise ValueError("Eksik sütunlar: " + ", ".join(sorted(missing)))
    raw["Coin"] = raw["Coin"].astype(str).str.strip().str.upper()
    raw["ZamanDilimi"] = raw["ZamanDilimi"].astype(str).str.strip().str.lower().replace({"1 saat":"1h", "saatlik":"1h", "4 saat":"4h", "4s":"4h", "gunluk":"1d", "günlük":"1d"})
    raw["Zaman"] = pd.to_datetime(raw["Zaman"], errors="coerce", utc=True)
    for c in ["Acilis", "Yuksek", "Dusuk", "Kapanis", "Hacim"]:
        raw[c] = pd.to_numeric(raw[c], errors="coerce")
    raw = raw.dropna(subset=["Coin", "Zaman", "Acilis", "Yuksek", "Dusuk", "Kapanis", "Hacim"])
    raw = raw[raw["ZamanDilimi"].isin(["1d", "4h", "1h"])]
    return raw


def save_candles(data: pd.DataFrame):
    rows = [(r.Coin, r.ZamanDilimi, r.Zaman.isoformat(), float(r.Acilis), float(r.Yuksek), float(r.Dusuk), float(r.Kapanis), float(r.Hacim), "MIDAS_CSV") for r in data.itertuples()]
    with db_conn() as con:
        con.executemany("INSERT OR REPLACE INTO candles(coin,timeframe,ts,open,high,low,close,volume,source) VALUES(?,?,?,?,?,?,?,?,?)", rows)


def load_candles() -> pd.DataFrame:
    with db_conn() as con:
        return pd.read_sql_query("SELECT coin AS Coin,timeframe AS ZamanDilimi,ts AS Zaman,open AS Acilis,high AS Yuksek,low AS Dusuk,close AS Kapanis,volume AS Hacim,source FROM candles ORDER BY coin,timeframe,ts", con)

init_db()
if uploaded is not None:
    try:
        incoming = normalize_upload(uploaded)
        save_candles(incoming)
        st.success(f"{len(incoming):,} Midas kaynaklı mum verisi yerel veri tabanına kaydedildi.")
    except Exception as exc:
        st.error(f"Dosya okunamadı: {exc}")

data = load_candles()

# ---------- Teknik göstergeler ----------
def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()


def rsi(s: pd.Series, n: int = 14) -> pd.Series:
    d = s.diff()
    up = d.clip(lower=0).ewm(alpha=1/n, adjust=False).mean()
    down = (-d.clip(upper=0)).ewm(alpha=1/n, adjust=False).mean()
    rs = up / down.replace(0, np.nan)
    return 100 - 100 / (1 + rs)


def atr(frame: pd.DataFrame, n: int = 10) -> pd.Series:
    pc = frame.Kapanis.shift(1)
    tr = pd.concat([(frame.Yuksek-frame.Dusuk), (frame.Yuksek-pc).abs(), (frame.Dusuk-pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1/n, adjust=False).mean()


def adx_di(frame: pd.DataFrame, n: int = 14):
    up = frame.Yuksek.diff()
    down = -frame.Dusuk.diff()
    plus = pd.Series(np.where((up > down) & (up > 0), up, 0), index=frame.index)
    minus = pd.Series(np.where((down > up) & (down > 0), down, 0), index=frame.index)
    a = atr(frame, n)
    pdi = 100 * plus.ewm(alpha=1/n, adjust=False).mean() / a.replace(0, np.nan)
    mdi = 100 * minus.ewm(alpha=1/n, adjust=False).mean() / a.replace(0, np.nan)
    dx = 100 * (pdi-mdi).abs() / (pdi+mdi).replace(0, np.nan)
    return dx.ewm(alpha=1/n, adjust=False).mean(), pdi, mdi


def ut_bot(frame: pd.DataFrame, key: float = 1.0, period: int = 10) -> pd.Series:
    x = frame.copy()
    x["ATR_UT"] = atr(x, period)
    loss = key * x.ATR_UT
    stop = pd.Series(index=x.index, dtype=float)
    src = x.Kapanis
    for i in range(len(x)):
        if i == 0 or pd.isna(loss.iloc[i]):
            stop.iloc[i] = src.iloc[i]
            continue
        prev_stop = stop.iloc[i-1]
        prev_src = src.iloc[i-1]
        cur = src.iloc[i]
        if cur > prev_stop and prev_src > prev_stop:
            stop.iloc[i] = max(prev_stop, cur-loss.iloc[i])
        elif cur < prev_stop and prev_src < prev_stop:
            stop.iloc[i] = min(prev_stop, cur+loss.iloc[i])
        elif cur > prev_stop:
            stop.iloc[i] = cur-loss.iloc[i]
        else:
            stop.iloc[i] = cur+loss.iloc[i]
    # Son durum etiketi: fiyat ATR tabanlı UT çizgisinin üstündeyse AL, altındaysa SAT.
    signal = pd.Series("BEKLE", index=x.index)
    signal[src > stop] = "AL"
    signal[src < stop] = "SAT"
    return signal


def enrich(frame: pd.DataFrame) -> pd.DataFrame:
    x = frame.copy().sort_values("Zaman").reset_index(drop=True)
    x = x.rename(columns={"Acilis":"Open", "Yuksek":"High", "Dusuk":"Low", "Kapanis":"Close", "Hacim":"Volume"})
    for n in (20, 50, 200):
        x[f"EMA{n}"] = ema(x.Close, n)
    x["RSI14"] = rsi(x.Close)
    # ADX için mevcut OHLC adları
    temp = x.rename(columns={"High":"Yuksek", "Low":"Dusuk", "Close":"Kapanis"})
    x["ADX14"], x["DI+"] , x["DI-"] = adx_di(temp)
    x["ATR14"] = atr(temp)
    x["HacimOrt20"] = x.Volume.rolling(20).mean()
    x["HacimX"] = x.Volume / x.HacimOrt20.replace(0, np.nan)
    x["UTBot"] = ut_bot(temp, key=1.0, period=10)
    return x


def find_pattern(frame: pd.DataFrame) -> str:
    x = frame.tail(70)
    if len(x) < 35:
        return "Yetersiz 4s veri"
    hi, lo, cl = x.High.to_numpy(), x.Low.to_numpy(), x.Close.to_numpy()
    piv_l = np.where((lo[1:-1] < lo[:-2]) & (lo[1:-1] < lo[2:]))[0] + 1
    piv_h = np.where((hi[1:-1] > hi[:-2]) & (hi[1:-1] > hi[2:]))[0] + 1
    if len(piv_l) >= 2:
        a,b = piv_l[-2:]
        if b-a >= 5 and abs(lo[a]-lo[b])/max(lo[a],lo[b]) < .025 and cl[-1] > max(hi[a:b+1]):
            return "Çift dip kırılımı adayı"
    if len(piv_h) >= 2:
        a,b = piv_h[-2:]
        if b-a >= 5 and abs(hi[a]-hi[b])/max(hi[a],hi[b]) < .025 and cl[-1] < min(lo[a:b+1]):
            return "Çift tepe / zayıflama adayı"
    if cl[-1] > max(hi[-21:-1]): return "Yatay direnç kırılımı"
    if cl[-1] < min(lo[-21:-1]): return "Destek kırılımı"
    recent_hi, recent_lo = hi[-24:], lo[-24:]
    if (max(recent_hi)-min(recent_hi))/max(max(recent_hi),1e-12) < .025 and np.mean(recent_lo[-8:]) > np.mean(recent_lo[:8])*1.008:
        return "Yükselen üçgen adayı"
    impulse = cl[-12]/max(cl[-30],1e-12)-1
    rng = (max(hi[-8:])-min(lo[-8:]))/max(cl[-1],1e-12)
    if impulse > .08 and rng < .075: return "Boğa bayrağı / flama adayı"
    return "Belirgin formasyon yok"


def latest(frame: pd.DataFrame):
    if frame.empty: return None
    return enrich(frame).iloc[-1]


def analyze_coin(coin: str, all_data: pd.DataFrame) -> dict:
    by_tf = {tf: all_data[(all_data.Coin == coin) & (all_data.ZamanDilimi == tf)].copy() for tf in ("1d","4h","1h")}
    if any(len(by_tf[t]) < (205 if t == "1d" else 55 if t == "4h" else 55) for t in by_tf):
        return {"Coin":coin,"Puan":0,"Karar":"VERİ EKSİK","Not":"Günlük EMA200 ve 4s/1s analizleri için yeterli Midas mum verisi yüklenmeli."}
    d, f, h = (enrich(by_tf[t]) for t in ("1d","4h","1h"))
    D,F,H = d.iloc[-1], f.iloc[-1], h.iloc[-1]
    prev_h = h.iloc[-2]
    price = float(H.Close)
    seven = (float(D.Close) / float(d.iloc[-8].Close)-1)*100 if len(d)>=8 else np.nan
    daily_bull = D.Close>D.EMA200 and D.EMA20>D.EMA50 and D.Close>D.EMA50
    daily_bear = D.Close<D.EMA200 and D.EMA20<D.EMA50
    hourly_bull = H.Close>H.EMA20 and H.EMA20>H.EMA50
    hourly_ut = H.UTBot
    pattern = find_pattern(f)
    support = float(by_tf["1h"].tail(30).Dusuk.min())
    resistance = float(by_tf["1h"].tail(30).Yuksek.max())
    volx = float(H.HacimX) if pd.notna(H.HacimX) else 0.0
    score = 0
    score += 15 if daily_bull else 0
    score += 5 if D.Close>D.EMA20 else 0
    score += 5 if D.EMA20>D.EMA50>D.EMA200 else 0
    score += 10 if hourly_bull else 0
    score += 10 if hourly_ut == "AL" else 5 if H.Close>H.EMA20 else 0
    score += 5 if H.RSI14>=prev_h.RSI14 else 0
    score += 5 if H["DI+"]>H["DI-"] else 0
    score += 5 if H.ADX14>=20 else 0
    score += 10 if volx>=1.5 else 5 if volx>=1 else 0
    score += 10 if price>support*1.01 and price<resistance*.99 else 5 if price>support else 0
    score += 10 if 0<=seven<=20 else 5 if -5<=seven<0 else 0
    score += 10 if any(k in pattern for k in ("Çift dip", "Yükselen üçgen", "Boğa bayrağı", "direnç kırılımı")) else 0
    score = min(100, int(score))
    overbought = H.RSI14>=75 or (seven>=35)
    if daily_bear or "Destek kırılımı" in pattern or "Çift tepe" in pattern:
        decision = "RİSKLİ / UZAK DUR"
    elif overbought:
        decision = "AŞIRI YÜKSELMİŞ"
    elif score>=85 and hourly_ut=="AL" and daily_bull:
        decision = "ALIM OLUMLU"
    elif score>=65:
        decision = "OLUMLU / TEYİT"
    else:
        decision = "BEKLE / TEYİT"
    return {
        "Coin":coin,"Puan":score,"Karar":decision,"Fiyat":price,"Destek":support,"Direnç":resistance,
        "7g %":seven,"Günlük yön":"YUKARI" if daily_bull else "AŞAĞI" if daily_bear else "YATAY",
        "1s yön":"YUKARI" if hourly_bull else "ZAYIF","UT Bot 1s":hourly_ut,
        "EMA20 1g":float(D.EMA20),"EMA50 1g":float(D.EMA50),"EMA200 1g":float(D.EMA200),
        "EMA20 1s":float(H.EMA20),"EMA50 1s":float(H.EMA50),"EMA200 1s":float(H.EMA200),
        "RSI 1s":float(H.RSI14),"ADX 1s":float(H.ADX14),"DI+ 1s":float(H["DI+"]),"DI- 1s":float(H["DI-"]),
        "Hacim x 1s":volx,"4s formasyon":pattern,"UT Bot 1g":D.UTBot,"UT Bot 4s":F.UTBot,
        "Son veri zamanı":str(H.Zaman),"Not":"Puan teknik uyum puanıdır; başarı yüzdesi değildir."
    }

# ---------- Arayüz ----------
if data.empty:
    st.info("Henüz Midas kaynaklı mum verisi yüklenmedi. Canlı otomatik bağlantı bu sürümde etkin değil; Midas Türkiye için herkese açık geliştirici API'si doğrulanmış değil. Uygulama başka borsadan veri çekmez.")
    st.markdown("### CSV veri biçimi")
    st.code("Coin,Zaman,ZamanDilimi,Acilis,Yuksek,Dusuk,Kapanis,Hacim\nPEPE,2026-12-20T10:00:00Z,1h,0.00001,0.000011,0.000009,0.0000105,1250000", language="csv")
    st.caption("Bu satır yalnızca biçim örneğidir, gerçek piyasa verisi değildir. Analiz için her coin adına 1d, 4h ve 1h mum geçmişi gerekir.")
else:
    coins = sorted(data.Coin.unique().tolist())
    results = [analyze_coin(c, data) for c in coins]
    out = pd.DataFrame(results)
    if "Puan" in out: out = out.sort_values(["Puan","Coin"], ascending=[False,True])
    c1,c2,c3,c4 = st.columns(4)
    c1.metric("Midas coin sayısı", len(coins))
    c2.metric("Alım olumlu", int((out.Karar=="ALIM OLUMLU").sum()))
    c3.metric("Bekle / teyit", int(out.Karar.str.contains("BEKLE|TEYİT|OLUMLU", regex=True).sum()))
    c4.metric("Riskli", int(out.Karar.str.contains("RİSKLİ|AŞIRI", regex=True).sum()))
    st.subheader("Tüm coinler · Puan sıralaması")
    preferred = ["Coin","Puan","Karar","Fiyat","Destek","Direnç","7g %","Günlük yön","1s yön","UT Bot 1s","Hacim x 1s","4s formasyon"]
    st.dataframe(out[[c for c in preferred if c in out.columns]], use_container_width=True, hide_index=True)
    selected = st.selectbox("Detayını incele", coins, index=0)
    row = out[out.Coin==selected].iloc[0]
    st.divider()
    st.subheader(f"{selected} · Ayrıntılı teknik analiz")
    a,b,c,dcol = st.columns(4)
    a.metric("Puan", f"{int(row.Puan)}/100")
    b.metric("Karar", str(row.Karar))
    c.metric("7 günlük", f"{row.get('7g %',np.nan):.2f}%" if pd.notna(row.get('7g %',np.nan)) else "-")
    dcol.metric("UT Bot 1 saat", str(row.get("UT Bot 1s","-")))
    if "EMA20 1g" in row.index:
        detail_cols = ["EMA20 1g","EMA50 1g","EMA200 1g","EMA20 1s","EMA50 1s","EMA200 1s","RSI 1s","ADX 1s","DI+ 1s","DI- 1s","Hacim x 1s","UT Bot 1g","UT Bot 4s","UT Bot 1s","4s formasyon","Son veri zamanı"]
        details = pd.DataFrame({"Gösterge":[x for x in detail_cols if x in row.index],"Değer":[row[x] for x in detail_cols if x in row.index]})
        st.dataframe(details, use_container_width=True, hide_index=True)
    st.caption(str(row.get("Not","")))
    if show_all:
        with st.expander("Bütün teknik sütunları göster"):
            st.dataframe(out, use_container_width=True, hide_index=True)
    csv = out.to_csv(index=False).encode("utf-8-sig")
    st.download_button("Analiz sonuçlarını CSV indir", csv, "akilli_piyasa_v2_analiz.csv", "text/csv")
    st.caption("Destek/direnç son 30 saatlik mumun en düşük/en yüksek değerinden hesaplanır. Formasyonlar algoritmik aday tespitidir, kesin formasyon değildir.")

st.divider()
st.markdown("### Puanlama mantığı")
st.write("Günlük trend ve EMA'lar 25 puan; saatlik trend ve UT Bot 20 puan; hacim 10 puan; RSI/ADX/DI 15 puan; destek-dirence göre konum 10 puan; 7 günlük performans 10 puan; 4 saatlik formasyon 10 puan. Toplam 100 puan üzerinden hesaplanır.")
st.markdown("### Sinyal eşikleri")
st.write("85–100: ALIM OLUMLU (günlük trend ve saatlik UT Bot da uyumlu olmalı) · 65–84: OLUMLU / TEYİT · 0–64: BEKLE / TEYİT. Günlük düşüş, destek kırılımı veya aşırı ısınma varsa yüksek puana rağmen risk etiketi önceliklidir.")
st.caption("RESOBASKAN KATKILARIYLA · Akıllı Piyasa V2 · Yalnızca Midas kaynaklı veriler")
