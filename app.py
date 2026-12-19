from __future__ import annotations

import time
from datetime import datetime
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
import pandas as pd
import requests
import streamlit as st
import yfinance as yf
from streamlit_autorefresh import st_autorefresh

# Akilli Piyasa - yeni tarama surumu. Yalnizca karar destek / sanal takip.
st.set_page_config(page_title="Akıllı Piyasa", page_icon="📊", layout="wide", initial_sidebar_state="collapsed")
TZ = ZoneInfo("Europe/Istanbul")
BINANCE = "https://data-api.binance.vision"
STABLES = {"USDC", "FDUSD", "TUSD", "DAI", "USDP", "PYUSD", "USDE", "USTC", "EUR", "AEUR", "EURI", "BUSD", "USDT"}

# İzleme amaçlı BIST 100 sembol listesi. Endeks üyeliği dönemsel değişebilir.
BIST100 = """A1CAP A1YEN ACSEL ADEL ADESE ADGYO AEFES AFYON AGHOL AGROT AHGAZ AKBNK AKCNS AKENR AKFGY AKFYE AKGRT AKSA AKSEN ALARK ALBRK ALFAS ALGYO ALTNY ANHYT ANSGR ARCLK ARDYZ ASELS ASGYO ASTOR ATATP AVPGY AYDEM AYEN AYGAZ BERA BFREN BIMAS BIOEN BJKAS BRSAN BRYAT BSOKE BTCIM CANTE CCOLA CEMTS CIMSA CLEBI CWENE DOAS DOHOL ECILC ECZYT EGEEN EKGYO ENERY ENJSA ENKAI EREGL ESCAR EUPWR FENER FROTO GARAN GENIL GESAN GOLTS GUBRF HALKB HEKTS ISCTR ISDMR ISFIN ISGYO ISMEN KARSN KCAER KCHOL KONTR KORDS KOZAA KOZAL KRDMD MAVI MGROS MIATK MPARK NTHOL ODAS OTKAR OYAKC PAPIL PASEU PETKM PGSUS QUAGR REEDR SAHOL""".split()

st.markdown("""<style>
.block-container{max-width:1550px;padding-top:1rem;padding-bottom:2rem}
.ap-muted{color:#91a0b4;font-size:.86rem}
.ap-card{border:1px solid rgba(130,150,180,.22);border-radius:14px;padding:13px 15px;margin:7px 0;background:rgba(100,120,150,.06)}
.ap-red{color:#ff6675;font-weight:800}.ap-yellow{color:#e8b84e;font-weight:800}
.ap-green{color:#21b77a;font-weight:800}.ap-blue{color:#54a9ff;font-weight:800}
.ap-small{font-size:.82rem;color:#aab7c8}
</style>""", unsafe_allow_html=True)

st.title("📊 AKILLI PİYASA")
st.caption("Günlük trend · 4 saatlik formasyon · 1 saatlik giriş takibi | Türkiye saati")
st.warning("Bu uygulama yatırım tavsiyesi veya otomatik al-sat robotu değildir. Emir göndermez. Sinyaller yalnızca inceleme ve sanal takip içindir.")

with st.sidebar:
    st.subheader("Tarama ayarları")
    markets = st.multiselect("Piyasalar", ["Kripto", "BIST 100"], default=["Kripto", "BIST 100"])
    coin_limit = st.select_slider("Likiditeye göre taranacak kripto", options=[300, 400, 500], value=300)
    refresh_min = st.selectbox("Otomatik yenileme", [5, 10, 15, 30], index=2, format_func=lambda n: f"{n} dakikada bir")
    st.caption("Sayfayı elle yenilediğinde de tarama otomatik başlar. Arama butonu yoktur.")
    st.caption("Kriptoda Binance Spot USDT pariteleri, 24 saatlik kotasyon hacmine göre seçilir. Stablecoinler ve kaldıraçlı tokenlar dışarıda bırakılır.")
    st.caption("BIST verisi Yahoo Finance üzerinden gelir; ücretsiz veri gecikmeli veya eksik olabilir.")

# Otomatik yenileme yalnızca ekranda açıkken taramayı tekrar çalıştırır.
st_autorefresh(interval=refresh_min * 60 * 1000, key="akilli_piyasa_auto_refresh")

# ---------- Göstergeler ----------
def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()

def rsi(s: pd.Series, n: int = 14) -> pd.Series:
    d = s.diff()
    up = d.clip(lower=0).ewm(alpha=1/n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1/n, adjust=False).mean()
    rs = up / dn.replace(0, np.nan)
    return 100 - 100 / (1 + rs)

def adx_di(df: pd.DataFrame, n: int = 14):
    h, l, c = df.High, df.Low, df.Close
    up, down = h.diff(), -l.diff()
    pdm = pd.Series(np.where((up > down) & (up > 0), up, 0), index=df.index)
    mdm = pd.Series(np.where((down > up) & (down > 0), down, 0), index=df.index)
    tr = pd.concat([(h-l), (h-c.shift()).abs(), (l-c.shift()).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1/n, adjust=False).mean()
    pdi = 100 * pdm.ewm(alpha=1/n, adjust=False).mean() / atr.replace(0, np.nan)
    mdi = 100 * mdm.ewm(alpha=1/n, adjust=False).mean() / atr.replace(0, np.nan)
    dx = 100 * (pdi-mdi).abs() / (pdi+mdi).replace(0, np.nan)
    return dx.ewm(alpha=1/n, adjust=False).mean(), pdi, mdi, atr

def enrich(df: pd.DataFrame) -> pd.DataFrame:
    x = df.copy().dropna()
    x["EMA20"] = ema(x.Close, 20)
    x["EMA50"] = ema(x.Close, 50)
    x["EMA200"] = ema(x.Close, 200)
    x["RSI"] = rsi(x.Close)
    x["ADX"], x["+DI"], x["-DI"], x["ATR"] = adx_di(x)
    x["VOL20"] = x.Volume.rolling(20).mean()
    x["VOL_X"] = x.Volume / x.VOL20.replace(0, np.nan)
    return x.dropna()

# 4 saatlik mumlarda yaklaşık formasyon taraması. Formasyon tek başına alım sinyali değildir.
def detect_pattern(df: pd.DataFrame) -> str:
    x = df.tail(70)
    if len(x) < 35:
        return "Yeterli veri yok"
    close = x.Close.to_numpy(); high = x.High.to_numpy(); low = x.Low.to_numpy()
    # Son 35 mumda çift dip / çift tepe yaklaşımı
    lows = np.where((low[1:-1] < low[:-2]) & (low[1:-1] < low[2:]))[0] + 1
    highs = np.where((high[1:-1] > high[:-2]) & (high[1:-1] > high[2:]))[0] + 1
    if len(lows) >= 2:
        a, b = lows[-2], lows[-1]
        if b-a >= 5 and abs(low[a]-low[b]) / max(low[a], low[b]) < .025 and close[-1] > np.max(high[a:b+1]):
            return "Çift dip kırılımı"
    if len(highs) >= 2:
        a, b = highs[-2], highs[-1]
        if b-a >= 5 and abs(high[a]-high[b]) / max(high[a], high[b]) < .025 and close[-1] < np.min(low[a:b+1]):
            return "Çift tepe / zayıflama"
    # Yükselen üçgen: yataya yakın direnç ve yükselen dipler
    recent_h = high[-24:]; recent_l = low[-24:]
    resistance = np.max(recent_h)
    left_low = np.mean(recent_l[:8]); right_low = np.mean(recent_l[-8:])
    if (np.max(recent_h)-np.min(recent_h))/max(resistance, 1e-9) < .025 and right_low > left_low*1.008:
        return "Yükselen üçgen"
    # Boğa bayrağı / flama için önceki yükseliş ve son bölümde daralan-yatay dinlenme
    if len(close) >= 30:
        pole = close[-12] / max(close[-30], 1e-9) - 1
        recent_range = (np.max(high[-8:])-np.min(low[-8:])) / max(close[-1], 1e-9)
        if pole > .08 and recent_range < .075 and close[-1] >= np.mean(close[-8:]):
            return "Boğa bayrağı / flama adayı"
    if close[-1] > np.max(high[-21:-1]):
        return "Yatay direnç kırılımı"
    if close[-1] < np.min(low[-21:-1]):
        return "Destek kırılımı"
    return "Belirgin formasyon yok"

# ---------- Veri kaynakları ----------
def get_json(url: str, params=None, timeout=18):
    headers = {"User-Agent": "AkilliPiyasa/1.0"}
    last = None
    for attempt in range(3):
        try:
            r = requests.get(url, params=params, timeout=timeout, headers=headers)
            if r.status_code in (418, 429):
                time.sleep(1.5 * (attempt + 1))
                continue
            r.raise_for_status()
            return r.json()
        except Exception as exc:
            last = exc
            time.sleep(.35 * (attempt + 1))
    raise RuntimeError(str(last)[:140] if last else "Veri alınamadı")

def crypto_universe(limit: int) -> list[str]:
    info = get_json(f"{BINANCE}/api/v3/exchangeInfo", timeout=25)
    tickers = get_json(f"{BINANCE}/api/v3/ticker/24hr", timeout=25)
    volumes = {t["symbol"]: float(t.get("quoteVolume", 0) or 0) for t in tickers}
    candidates = []
    for item in info.get("symbols", []):
        base, symbol = item.get("baseAsset", ""), item.get("symbol", "")
        if (item.get("status") == "TRADING" and item.get("quoteAsset") == "USDT"
            and item.get("isSpotTradingAllowed", True) and base not in STABLES
            and not base.endswith(("UP", "DOWN", "BULL", "BEAR"))
            and volumes.get(symbol, 0) > 0):
            candidates.append((symbol, volumes[symbol]))
    return [s for s, _ in sorted(candidates, key=lambda z: z[1], reverse=True)[:limit]]

def get_crypto(symbol: str, interval: str, limit=250) -> pd.DataFrame:
    rows = get_json(f"{BINANCE}/api/v3/klines", {"symbol": symbol, "interval": interval, "limit": limit})
    cols = ["OpenTime","Open","High","Low","Close","Volume","CloseTime","QuoteVolume","Trades","TakerBuyBase","TakerBuyQuote","Ignore"]
    z = pd.DataFrame(rows, columns=cols)
    for c in ["Open", "High", "Low", "Close", "Volume"]:
        z[c] = pd.to_numeric(z[c], errors="coerce")
    now_ms = int(time.time() * 1000)
    z = z[pd.to_numeric(z.CloseTime, errors="coerce") < now_ms]
    z.index = pd.to_datetime(pd.to_numeric(z.OpenTime), unit="ms", utc=True)
    return z[["Open", "High", "Low", "Close", "Volume"]].dropna()

def get_bist(symbol: str, interval: str) -> pd.DataFrame:
    period = "2y" if interval == "1d" else "730d"
    z = yf.download(symbol + ".IS", period=period, interval=interval, auto_adjust=True, progress=False, threads=False)
    if z is None or z.empty:
        raise ValueError("Yahoo Finance verisi yok")
    if isinstance(z.columns, pd.MultiIndex):
        z.columns = z.columns.get_level_values(0)
    z = z[["Open", "High", "Low", "Close", "Volume"]].dropna()
    if len(z) > 1:  # son mumun açık olma ihtimaline karşı
        z = z.iloc[:-1]
    return z

def resample_4h(hourly: pd.DataFrame) -> pd.DataFrame:
    return hourly.resample("4h").agg({"Open":"first", "High":"max", "Low":"min", "Close":"last", "Volume":"sum"}).dropna()

def analyze(market: str, symbol: str):
    if market == "Kripto":
        daily_raw = get_crypto(symbol, "1d", 250)
        four_raw = get_crypto(symbol, "4h", 250)
        hour_raw = get_crypto(symbol, "1h", 250)
    else:
        daily_raw = get_bist(symbol, "1d")
        hour_raw = get_bist(symbol, "1h")
        four_raw = resample_4h(hour_raw)
    d, f, h = enrich(daily_raw), enrich(four_raw), enrich(hour_raw)
    if len(d) < 205 or len(f) < 35 or len(h) < 205:
        raise ValueError("EMA200 / formasyon için yeterli kapanmış mum yok")
    D, F, H = d.iloc[-1], f.iloc[-1], h.iloc[-1]
    HP = h.iloc[-2]
    daily_up = D.Close > D.EMA200 and D.EMA20 > D.EMA50 and D.EMA20 >= d.EMA20.iloc[-4]
    daily_early = D.EMA20 > D.EMA50 and D.RSI >= 45
    daily_down = D.Close < D.EMA200 and D.EMA20 < D.EMA50
    pattern = detect_pattern(f)
    pattern_bull = any(k in pattern for k in ["Çift dip", "Yükselen üçgen", "Boğa bayrağı", "direnç kırılımı"])
    pattern_bear = any(k in pattern for k in ["Çift tepe", "Destek kırılımı"])
    hourly_momentum = H.Close > H.EMA20 and H.EMA20 > H.EMA50
    rsi_recovery = H.RSI >= 45 and H.RSI <= 70 and H.RSI > HP.RSI
    di_bull = H["+DI"] > H["-DI"]
    adx_ok = H.ADX >= 18
    volume_ok = pd.notna(H.VOL_X) and H.VOL_X >= 1.10
    four_above = F.Close > F.EMA20 and F.EMA20 > F.EMA50
    score = 0
    score += 20 if daily_up else (10 if daily_early else 0)
    score += 15 if four_above else 0
    score += 15 if pattern_bull else 0
    score += 15 if hourly_momentum else 0
    score += 10 if rsi_recovery else 0
    score += 10 if di_bull else 0
    score += 10 if adx_ok else 0
    score += 5 if volume_ok else 0
    distance_atr = (H.Close - H.EMA200) / max(H.ATR, 1e-9)
    overextended = H.RSI >= 76 or distance_atr >= 2.7
    weak = daily_down or (H.Close < H.EMA200 and H.EMA20 < H.EMA50) or pattern_bear or pattern == "Destek kırılımı"
    if overextended:
        category, reason = "AŞIRI YÜKSELMİŞ", "Fiyat çok uzamış veya aşırı momentum var; peşinden koşma."
    elif weak:
        category, reason = "RİSKLİ / UZAK DUR", "Günlük yön veya saatlik yapı zayıf."
    elif daily_up and four_above and hourly_momentum and rsi_recovery and di_bull and score >= 75:
        category, reason = "ALIM OLUMLU / ADAY", "Günlük yön, 4 saatlik yapı ve saatlik momentum uyumlu."
    else:
        category, reason = "BEKLE / TEYİT", "Bazı koşullar olumlu; giriş için ek teyit bekleniyor."
    support = float(h.Low.tail(20).min())
    resistance = float(h.High.tail(20).max())
    change_24h = np.nan
    return {
        "Kategori": category, "Piyasa": market, "Coin": symbol, "Fiyat": float(H.Close),
        "24s %": change_24h, "Puan": int(score), "Günlük yön": "YÜKSELİŞ" if daily_up else "ERKEN DÖNÜŞ" if daily_early else "DÜŞÜŞ" if daily_down else "YATAY",
        "4s formasyon": pattern, "Saatlik RSI": float(H.RSI), "ADX": float(H.ADX),
        "Hacim x": float(H.VOL_X) if pd.notna(H.VOL_X) else np.nan,
        "Destek": support, "Direnç": resistance, "Son mum": str(h.index[-1]), "Açıklama": reason,
        "_sort": score,
    }

# 24 saatlik değişim verisi, kripto sembolleri için ayrıca doldurulur.
def ticker_changes() -> dict[str, float]:
    try:
        rows = get_json(f"{BINANCE}/api/v3/ticker/24hr", timeout=25)
        return {x["symbol"]: float(x.get("priceChangePercent", 0) or 0) for x in rows}
    except Exception:
        return {}

# ---------- Tarama: sayfa her açıldığında / yenilendiğinde otomatik çalışır ----------
local_now = datetime.now(TZ)
clock_col, status_col = st.columns([1, 2])
clock_col.metric("Türkiye saati", local_now.strftime("%d.%m.%Y · %H:%M:%S"))
status_col.markdown("<div class='ap-muted' style='padding-top:23px'>Sayfa yenilendiğinde tarama otomatik başlar · Son mum kapanışları kullanılır</div>", unsafe_allow_html=True)

symbols: list[tuple[str, str]] = []
errors: list[str] = []
if "Kripto" in markets:
    try:
        with st.spinner(f"Likidite sıralaması alınıyor: ilk {coin_limit} kripto..."):
            symbols.extend(("Kripto", s) for s in crypto_universe(coin_limit))
    except Exception as exc:
        errors.append("Kripto evreni: " + str(exc)[:150])
if "BIST 100" in markets:
    symbols.extend(("BIST 100", s) for s in BIST100)

results = []
progress = st.progress(0)
status = st.empty()
if symbols:
    max_workers = 10
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(analyze, market, symbol): (market, symbol) for market, symbol in symbols}
        for i, future in enumerate(as_completed(futures), 1):
            market, symbol = futures[future]
            try:
                results.append(future.result())
            except Exception as exc:
                errors.append(f"{symbol}: {str(exc)[:110]}")
            progress.progress(i / len(symbols))
            status.write(f"Taranıyor {i}/{len(symbols)} · {market}: {symbol}")
status.empty(); progress.empty()

# 24 saatlik değişim alanı
if results:
    changes = ticker_changes() if "Kripto" in markets else {}
    for row in results:
        if row["Piyasa"] == "Kripto":
            row["24s %"] = changes.get(row["Coin"], np.nan)
            # 24 saatlik ani yükseliş varsa mavi kategori önceliklidir.
            if pd.notna(row["24s %"]) and row["24s %"] >= 20:
                row["Kategori"] = "AŞIRI YÜKSELMİŞ"
                row["Açıklama"] = "Son 24 saatte çok hızlı yükselmiş; fiyatı kovalamak riskli."

out = pd.DataFrame(results)
scan_time = datetime.now(TZ).strftime("%d.%m.%Y %H:%M:%S")
st.markdown(f"<div class='ap-muted'>Son tarama tamamlandı: <b>{scan_time} (Türkiye saati)</b> · Taranan: <b>{len(out)}</b> · Veri alınamayan: <b>{len(errors)}</b></div>", unsafe_allow_html=True)

# Her varlık yalnızca bir kategoriye atanır. Öncelik: mavi, kırmızı, yeşil, sarı.
CATEGORIES = [
    ("ALIM OLUMLU / ADAY", "🟢", "#21b77a", "Yeşil"),
    ("BEKLE / TEYİT", "🟡", "#e8b84e", "Sarı"),
    ("AŞIRI YÜKSELMİŞ", "🔵", "#54a9ff", "Mavi"),
    ("RİSKLİ / UZAK DUR", "🔴", "#ff6675", "Kırmızı"),
]
if not out.empty:
    # Kategori listelerini daima ana ekranda ve birbirinden ayrı göster.
    counts = {cat: int((out["Kategori"] == cat).sum()) for cat, *_ in CATEGORIES}
    cols = st.columns(4)
    for col, (cat, emoji, color, label) in zip(cols, CATEGORIES):
        col.markdown(f"<div class='ap-card'><div style='color:{color};font-weight:800'>{emoji} {label}</div><div style='font-size:1.7rem;font-weight:800'>{counts[cat]}</div><div class='ap-small'>{cat}</div></div>", unsafe_allow_html=True)
    st.subheader("Canlı tarama listeleri")
    st.caption("Listeler her sayfa yenilemesinde yeniden taranır. Coinler aynı anda yalnızca tek kategoride görünür.")
    display_cols = ["Piyasa", "Coin", "Fiyat", "24s %", "Puan", "Günlük yön", "4s formasyon", "Saatlik RSI", "ADX", "Hacim x", "Destek", "Direnç"]
    for cat, emoji, color, label in CATEGORIES:
        subset = out[out.Kategori == cat].copy()
        if cat == "ALIM OLUMLU / ADAY":
            subset = subset.sort_values("_sort", ascending=False)
        elif cat == "BEKLE / TEYİT":
            subset = subset.sort_values("_sort", ascending=False)
        elif cat == "AŞIRI YÜKSELMİŞ":
            subset = subset.sort_values("24s %", ascending=False, na_position="last")
        else:
            subset = subset.sort_values("_sort", ascending=True)
        with st.container(border=True):
            st.markdown(f"<h3 style='color:{color};margin-bottom:0'>{emoji} {cat} <span style='font-size:.8em'>({len(subset)})</span></h3>", unsafe_allow_html=True)
            if subset.empty:
                st.caption("Bu kategoride şu an varlık yok.")
            else:
                st.dataframe(subset[display_cols], use_container_width=True, hide_index=True)
                with st.expander(f"{cat} açıklamaları"):
                    for _, item in subset.iterrows():
                        st.write(f"**{item['Coin']}** · {item['Açıklama']}")
    st.download_button("Tarama sonuçlarını CSV indir", out.drop(columns=["_sort"]).to_csv(index=False).encode("utf-8-sig"), "akilli_piyasa_tarama.csv", "text/csv")
else:
    st.error("Tarama sonucu alınamadı. Veri sağlayıcıya erişimi veya seçilen piyasaları kontrol edin.")

if errors:
    with st.expander(f"Veri alınamayan semboller / kaynaklar ({len(errors)})"):
        for err in errors:
            st.write("• " + err)

st.divider()
st.markdown("<div class='ap-muted'>Akıllı Piyasa · Türkiye saati UTC+3 · Günlük yön + 4 saatlik formasyon + 1 saatlik değerlendirme · Emir göndermez. Formasyon tespiti yaklaşık teknik kurallara dayanır; kesin formasyon veya başarı garantisi değildir.</div>", unsafe_allow_html=True)
