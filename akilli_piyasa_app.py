from __future__ import annotations

import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
import pandas as pd
import requests
import streamlit as st
from streamlit_autorefresh import st_autorefresh

# Akıllı Kripto: yalnızca analiz ve sanal işlem. Gerçek emir göndermez.
st.set_page_config(page_title="Akıllı Piyasa", page_icon="📊", layout="wide", initial_sidebar_state="collapsed")
TZ = ZoneInfo("Europe/Istanbul")
BINANCE = "https://data-api.binance.vision"
DB_PATH = "akilli_kripto_demo.sqlite3"
STABLES = {"USDC", "FDUSD", "TUSD", "DAI", "USDP", "PYUSD", "USDE", "USTC", "EUR", "AEUR", "EURI", "BUSD", "USDT"}
CATEGORY_ORDER = {"ALIM OLUMLU": 0, "BEKLE / TEYİT": 1, "RİSKLİ / UZAK DUR": 2, "AŞIRI YÜKSELMİŞ": 3}
CATEGORY_COLORS = {"ALIM OLUMLU": "#19a66a", "BEKLE / TEYİT": "#d69e18", "RİSKLİ / UZAK DUR": "#df4759", "AŞIRI YÜKSELMİŞ": "#3989df"}

st.markdown("""<style>
.block-container{max-width:1500px;padding-top:1rem;padding-bottom:2rem}
.ap-muted{color:#91a0b4;font-size:.86rem}
.ap-green{color:#19a66a;font-weight:800}.ap-yellow{color:#d69e18;font-weight:800}
.ap-red{color:#df4759;font-weight:800}.ap-blue{color:#3989df;font-weight:800}
div[data-testid="stMetric"]{border:1px solid rgba(130,150,180,.2);padding:10px;border-radius:12px}
</style>""", unsafe_allow_html=True)

st.title("📊 AKILLI PİYASA")
st.markdown("**RESOBASKAN KATKILARIYLA**")
st.caption("Kripto tarayıcı · Günlük yön + 4 saatlik formasyon + 1 saatlik giriş · Tek sayfa")
st.info("Bu araç karar desteği ve sanal işlem testi içindir. Gerçek emir göndermez; sinyaller başarı garantisi değildir.")

with st.sidebar:
    st.subheader("Tarama ayarları")
    coin_limit = st.select_slider("Hacme göre taranacak coin", options=[300, 400, 500], value=300)
    refresh_min = st.selectbox("Otomatik yenileme", [5, 10, 15, 30], index=2, format_func=lambda n: f"{n} dakikada bir")
    st.caption("Yalnızca Binance Spot USDT pariteleri. Stablecoinler ve kaldıraçlı tokenlar hariç.")
    st.caption("Veriler 15 dakika önbellekte tutulur. İlk tarama daha uzun, sonraki taramalar genellikle daha hızlıdır.")

st_autorefresh(interval=refresh_min * 60 * 1000, key="crypto_refresh")

# ---------- Göstergeler ----------
def ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False).mean()

def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    return 100 - 100 / (1 + rs)

def adx_di(frame: pd.DataFrame, period: int = 14):
    high, low, close = frame.High, frame.Low, frame.Close
    up, down = high.diff(), -low.diff()
    plus_dm = pd.Series(np.where((up > down) & (up > 0), up, 0), index=frame.index)
    minus_dm = pd.Series(np.where((down > up) & (down > 0), down, 0), index=frame.index)
    tr = pd.concat([high - low, (high - close.shift()).abs(), (low - close.shift()).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / period, adjust=False).mean()
    plus_di = 100 * plus_dm.ewm(alpha=1 / period, adjust=False).mean() / atr.replace(0, np.nan)
    minus_di = 100 * minus_dm.ewm(alpha=1 / period, adjust=False).mean() / atr.replace(0, np.nan)
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    return dx.ewm(alpha=1 / period, adjust=False).mean(), plus_di, minus_di, atr

def enrich(frame: pd.DataFrame, include_slow: bool = True) -> pd.DataFrame:
    x = frame.copy().dropna()
    x["EMA20"] = ema(x.Close, 20)
    x["EMA50"] = ema(x.Close, 50)
    if include_slow:
        x["EMA200"] = ema(x.Close, 200)
    x["RSI"] = rsi(x.Close)
    x["ADX"], x["+DI"], x["-DI"], x["ATR"] = adx_di(x)
    x["VOL20"] = x.Volume.rolling(20).mean()
    x["VOL_X"] = x.Volume / x.VOL20.replace(0, np.nan)
    return x.dropna()

# Basit teknik formasyon yaklaşımı; otomatik tespit kesin formasyon teşhisi değildir.
def detect_pattern(frame: pd.DataFrame) -> str:
    x = frame.tail(70)
    if len(x) < 35:
        return "Yeterli veri yok"
    close, high, low = x.Close.to_numpy(), x.High.to_numpy(), x.Low.to_numpy()
    lows = np.where((low[1:-1] < low[:-2]) & (low[1:-1] < low[2:]))[0] + 1
    highs = np.where((high[1:-1] > high[:-2]) & (high[1:-1] > high[2:]))[0] + 1
    if len(lows) >= 2:
        a, b = lows[-2], lows[-1]
        if b - a >= 5 and abs(low[a] - low[b]) / max(low[a], low[b]) < .025 and close[-1] > np.max(high[a:b + 1]):
            return "Çift dip kırılımı"
    if len(highs) >= 2:
        a, b = highs[-2], highs[-1]
        if b - a >= 5 and abs(high[a] - high[b]) / max(high[a], high[b]) < .025 and close[-1] < np.min(low[a:b + 1]):
            return "Çift tepe / zayıflama"
    recent_h, recent_l = high[-24:], low[-24:]
    resistance = np.max(recent_h)
    if (np.max(recent_h) - np.min(recent_h)) / max(resistance, 1e-9) < .025 and np.mean(recent_l[-8:]) > np.mean(recent_l[:8]) * 1.008:
        return "Yükselen üçgen"
    pole = close[-12] / max(close[-30], 1e-9) - 1
    recent_range = (np.max(high[-8:]) - np.min(low[-8:])) / max(close[-1], 1e-9)
    if pole > .08 and recent_range < .075 and close[-1] >= np.mean(close[-8:]):
        return "Boğa bayrağı / flama adayı"
    if close[-1] > np.max(high[-21:-1]):
        return "Yatay direnç kırılımı"
    if close[-1] < np.min(low[-21:-1]):
        return "Destek kırılımı"
    return "Belirgin formasyon yok"

BULL_PATTERNS = ("Çift dip", "Yükselen üçgen", "Boğa bayrağı", "direnç kırılımı")
BEAR_PATTERNS = ("Çift tepe", "Destek kırılımı")

# ---------- Binance verisi: 15 dakika önbellek ----------
@st.cache_data(ttl=900, show_spinner=False)
def get_json(url: str, params: dict | None = None):
    headers = {"User-Agent": "AkilliKripto/2.0"}
    last_error = None
    for attempt in range(3):
        try:
            response = requests.get(url, params=params, headers=headers, timeout=18)
            if response.status_code in (418, 429):
                time.sleep(1.2 * (attempt + 1))
                continue
            response.raise_for_status()
            return response.json()
        except Exception as exc:
            last_error = exc
            time.sleep(.25 * (attempt + 1))
    raise RuntimeError(str(last_error)[:140] if last_error else "Binance verisi alınamadı")

@st.cache_data(ttl=900, show_spinner=False)
def crypto_universe(limit: int) -> list[str]:
    info = get_json(f"{BINANCE}/api/v3/exchangeInfo")
    tickers = get_json(f"{BINANCE}/api/v3/ticker/24hr")
    volume_map = {t["symbol"]: float(t.get("quoteVolume", 0) or 0) for t in tickers}
    pairs = []
    for item in info.get("symbols", []):
        base, symbol = item.get("baseAsset", ""), item.get("symbol", "")
        if (item.get("status") == "TRADING" and item.get("quoteAsset") == "USDT"
                and item.get("isSpotTradingAllowed", True) and base not in STABLES
                and not base.endswith(("UP", "DOWN", "BULL", "BEAR"))
                and volume_map.get(symbol, 0) > 0):
            pairs.append((symbol, volume_map[symbol]))
    return [symbol for symbol, _ in sorted(pairs, key=lambda item: item[1], reverse=True)[:limit]]

@st.cache_data(ttl=900, show_spinner=False)
def get_crypto(symbol: str, interval: str, limit: int) -> pd.DataFrame:
    rows = get_json(f"{BINANCE}/api/v3/klines", {"symbol": symbol, "interval": interval, "limit": limit})
    columns = ["OpenTime", "Open", "High", "Low", "Close", "Volume", "CloseTime", "QuoteVolume", "Trades", "TakerBuyBase", "TakerBuyQuote", "Ignore"]
    frame = pd.DataFrame(rows, columns=columns)
    for col in ("Open", "High", "Low", "Close", "Volume", "CloseTime", "OpenTime"):
        frame[col] = pd.to_numeric(frame[col], errors="coerce")
    frame = frame[frame.CloseTime < int(time.time() * 1000)]
    frame.index = pd.to_datetime(frame.OpenTime, unit="ms", utc=True)
    return frame[["Open", "High", "Low", "Close", "Volume"]].dropna()

def analyze_coin(symbol: str) -> dict:
    # Kademeli tarama: önce günlük. Yalnızca uygun adaylarda 4s ve 1s indirilir.
    daily_raw = get_crypto(symbol, "1d", 230)
    if len(daily_raw) < 205:
        raise ValueError("Günlük EMA200 için yeterli mum yok")
    daily = enrich(daily_raw)
    if len(daily) < 5:
        raise ValueError("Günlük gösterge verisi eksik")
    d = daily.iloc[-1]
    seven_day = (float(daily_raw.Close.iloc[-1]) / float(daily_raw.Close.iloc[-8]) - 1) * 100
    daily_up = d.Close > d.EMA50 and d.EMA20 > d.EMA50 and d.EMA20 >= daily.EMA20.iloc[-4]
    daily_down = d.Close < d.EMA50 and d.EMA20 < d.EMA50
    result = {
        "Kategori": "BEKLE / TEYİT", "Coin": symbol, "Fiyat": float(d.Close), "7g %": seven_day,
        "Saatlik RSI": np.nan, "Günlük yön": "YÜKSELİŞ" if daily_up else "DÜŞÜŞ" if daily_down else "YATAY",
        "4s formasyon": "Günlük filtreden sonra incelenecek", "ADX": np.nan, "Hacim x": np.nan,
        "Destek": np.nan, "Direnç": np.nan, "Puan": 0, "Açıklama": "Günlük yön / 7 günlük hareket inceleniyor.",
        "_order": 1,
    }
    # Önce haftalık hareket ve günlük yön ile adayları daralt. %15 çevresi temel aralık.
    if seven_day > 22:
        result.update({"Kategori": "AŞIRI YÜKSELMİŞ", "Açıklama": "7 günlük yükseliş %22'yi aşmış; fiyatı kovalamamak için mavi grupta." , "_order": 3})
        return result
    if daily_down:
        result.update({"Kategori": "RİSKLİ / UZAK DUR", "Açıklama": "Günlük trend aşağı; olumlu saatlik sinyal tek başına yeterli değil.", "_order": 2})
        return result
    if not daily_up or not (8 <= seven_day <= 22):
        result["Açıklama"] = "Günlük yön veya 7 günlük yaklaşık %15 hareket filtresi henüz uygun değil."
        return result

    four_raw = get_crypto(symbol, "4h", 100)
    four = enrich(four_raw, include_slow=False)
    if len(four) < 35:
        result["Açıklama"] = "4 saatlik formasyon için yeterli veri yok."
        return result
    f = four.iloc[-1]
    pattern = detect_pattern(four)
    bull_pattern = any(key in pattern for key in BULL_PATTERNS)
    bear_pattern = any(key in pattern for key in BEAR_PATTERNS)
    four_trend = f.Close > f.EMA20 and f.EMA20 > f.EMA50
    result["4s formasyon"] = pattern
    result["Fiyat"] = float(f.Close)
    if bear_pattern:
        result.update({"Kategori": "RİSKLİ / UZAK DUR", "Açıklama": "4 saatlik yapıda düşüş formasyonu / destek kaybı tespit edildi.", "_order": 2})
        return result

    hour_raw = get_crypto(symbol, "1h", 100)
    hour = enrich(hour_raw, include_slow=False)
    if len(hour) < 35:
        result["Açıklama"] = "Saatlik giriş göstergeleri için yeterli veri yok."
        return result
    h, hp = hour.iloc[-1], hour.iloc[-2]
    hourly_rsi_ok = 45 <= float(h.RSI) <= 55
    hourly_recovery = h.RSI >= hp.RSI
    di_ok = h["+DI"] > h["-DI"]
    adx_ok = h.ADX >= 18
    volume_ok = pd.notna(h.VOL_X) and h.VOL_X >= 1.0
    hourly_price_ok = h.Close >= h.EMA20
    overextended = h.RSI >= 68 or seven_day >= 22 or (h.Close - h.EMA20) / max(h.ATR, 1e-9) >= 2.5
    score = (25 if daily_up else 0) + (20 if 8 <= seven_day <= 22 else 0) + (20 if bull_pattern else 0) + (10 if four_trend else 0) + (10 if hourly_rsi_ok else 0) + (5 if hourly_recovery else 0) + (5 if di_ok else 0) + (3 if adx_ok else 0) + (2 if volume_ok else 0)
    result.update({
        "Fiyat": float(h.Close), "Saatlik RSI": float(h.RSI), "ADX": float(h.ADX),
        "Hacim x": float(h.VOL_X) if pd.notna(h.VOL_X) else np.nan,
        "Destek": float(hour.Low.tail(20).min()), "Direnç": float(hour.High.tail(20).max()), "Puan": int(score),
    })
    core_ok = daily_up and 8 <= seven_day <= 22 and bull_pattern and four_trend and hourly_rsi_ok and hourly_price_ok and hourly_recovery and di_ok and adx_ok and volume_ok
    if overextended:
        result.update({"Kategori": "AŞIRI YÜKSELMİŞ", "Açıklama": "Saatlik RSI / ortalamadan uzaklık / 7 günlük yükseliş aşırı bölgeye girmiş.", "_order": 3})
    elif core_ok:
        result.update({"Kategori": "ALIM OLUMLU", "Açıklama": "7g hareket + günlük yükseliş + 4s olumlu formasyon + 1s RSI 45–55 ve teyitler uyumlu.", "_order": 0})
    else:
        missing = []
        if not bull_pattern: missing.append("4s olumlu formasyon")
        if not hourly_rsi_ok: missing.append("1s RSI 45–55")
        if not hourly_price_ok: missing.append("saatlik fiyat/EMA20")
        if not hourly_recovery: missing.append("RSI toparlanması")
        if not di_ok: missing.append("DI+ üstünlüğü")
        if not adx_ok: missing.append("ADX teyidi")
        if not volume_ok: missing.append("hacim teyidi")
        result.update({"Kategori": "BEKLE / TEYİT", "Açıklama": "Eksik teyit: " + ", ".join(missing) if missing else "Giriş koşulları henüz birlikte oluşmadı.", "_order": 1})
    return result

# ---------- Kalıcı sanal işlem defteri (SQLite) ----------
@contextmanager
def db_connect():
    con = sqlite3.connect(DB_PATH, check_same_thread=False)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()

def init_db():
    with db_connect() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS demo_trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT NOT NULL, entry REAL NOT NULL,
            quantity REAL NOT NULL, stake REAL NOT NULL, stop REAL NOT NULL, target REAL NOT NULL,
            opened_at TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'OPEN', exit REAL,
            closed_at TEXT, pnl REAL, close_reason TEXT)""")

def get_trades():
    with db_connect() as con:
        return pd.read_sql_query("SELECT * FROM demo_trades ORDER BY id DESC", con)

def open_trade(symbol: str, entry: float, stake: float, stop_pct: float, target_pct: float):
    if entry <= 0 or stake <= 0 or not (0 < stop_pct < 50) or not (0 < target_pct < 200):
        raise ValueError("Giriş, tutar, stop ve hedef değerlerini kontrol et.")
    quantity = stake / entry
    stop = entry * (1 - stop_pct / 100)
    target = entry * (1 + target_pct / 100)
    with db_connect() as con:
        con.execute("INSERT INTO demo_trades(symbol,entry,quantity,stake,stop,target,opened_at,status) VALUES(?,?,?,?,?,?,?, 'OPEN')",
                    (symbol, entry, quantity, stake, stop, target, datetime.now(TZ).isoformat()))

def close_trade(trade_id: int, exit_price: float, reason: str = "Elle kapatıldı"):
    with db_connect() as con:
        trade = con.execute("SELECT * FROM demo_trades WHERE id=? AND status='OPEN'", (trade_id,)).fetchone()
        if trade:
            pnl = (exit_price - trade["entry"]) * trade["quantity"]
            con.execute("UPDATE demo_trades SET status='CLOSED', exit=?, closed_at=?, pnl=?, close_reason=? WHERE id=?",
                        (exit_price, datetime.now(TZ).isoformat(), pnl, reason, trade_id))

def update_demo_stops(prices: dict[str, float]):
    # Tek bağlantıda güncelle: SQLite kilitlenmesini önler.
    with db_connect() as con:
        open_rows = con.execute("SELECT * FROM demo_trades WHERE status='OPEN'").fetchall()
        for trade in open_rows:
            price = prices.get(trade["symbol"])
            if price is None or not np.isfinite(price):
                continue
            exit_price, reason = None, None
            if price <= trade["stop"]:
                exit_price, reason = float(trade["stop"]), "Sanal stop"
            elif price >= trade["target"]:
                exit_price, reason = float(trade["target"]), "Sanal hedef"
            if exit_price is not None:
                pnl = (exit_price - float(trade["entry"])) * float(trade["quantity"])
                con.execute("UPDATE demo_trades SET status='CLOSED', exit=?, closed_at=?, pnl=?, close_reason=? WHERE id=?",
                            (exit_price, datetime.now(TZ).isoformat(), pnl, reason, int(trade["id"])))

init_db()

# ---------- Tarama ----------
now_tr = datetime.now(TZ)
left, right = st.columns([1, 2])
left.metric("Türkiye saati", now_tr.strftime("%d.%m.%Y %H:%M:%S"))
right.caption("Son kapanmış mumlar kullanılır · İlk tarama sırasında bekleme olabilir · Sonraki taramalarda önbellek devreye girer")

scan_started = time.time()
scan_errors: list[str] = []
rows: list[dict] = []
try:
    with st.spinner(f"Binance'ten hacme göre ilk {coin_limit} coin seçiliyor..."):
        symbols = crypto_universe(coin_limit)
    progress = st.progress(0)
    status = st.empty()
    workers = min(16, max(6, len(symbols) // 15))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(analyze_coin, symbol): symbol for symbol in symbols}
        for index, future in enumerate(as_completed(futures), 1):
            symbol = futures[future]
            try:
                rows.append(future.result())
            except Exception as exc:
                scan_errors.append(f"{symbol}: {str(exc)[:100]}")
            progress.progress(index / max(1, len(futures)))
            status.caption(f"Tarama: {index}/{len(symbols)} · {symbol}")
    progress.empty(); status.empty()
except Exception as exc:
    scan_errors.append("Tarama başlatılamadı: " + str(exc)[:160])

scan_seconds = time.time() - scan_started
results = pd.DataFrame(rows)
scan_time = datetime.now(TZ).strftime("%d.%m.%Y %H:%M:%S")
if not results.empty:
    results["_order"] = results["Kategori"].map(CATEGORY_ORDER).fillna(9)
    results = results.sort_values(["_order", "Puan", "7g %"], ascending=[True, False, False]).reset_index(drop=True)
    st.caption(f"Son tarama: {scan_time} (Türkiye) · {len(results)}/{len(symbols)} coin değerlendirildi · {len(scan_errors)} veri hatası · {scan_seconds:.1f} sn")
    counts = results["Kategori"].value_counts()
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("🟢 Alım olumlu", int(counts.get("ALIM OLUMLU", 0)))
    m2.metric("🟡 Bekle / teyit", int(counts.get("BEKLE / TEYİT", 0)))
    m3.metric("🔴 Riskli", int(counts.get("RİSKLİ / UZAK DUR", 0)))
    m4.metric("🔵 Aşırı yükselmiş", int(counts.get("AŞIRI YÜKSELMİŞ", 0)))

    st.subheader("Tüm coinler · Sinyale göre sıralı")
    st.caption("Tek liste. Yeşil → sarı → kırmızı → mavi. Her coin yalnızca bir kez görünür.")
    display_cols = ["Kategori", "Coin", "Fiyat", "7g %", "Saatlik RSI", "Günlük yön", "4s formasyon", "ADX", "Hacim x", "Destek", "Direnç", "Puan", "Açıklama"]
    display = results[display_cols].copy()
    for col in ("Fiyat", "Saatlik RSI", "ADX", "Hacim x", "Destek", "Direnç", "7g %"):
        display[col] = pd.to_numeric(display[col], errors="coerce").round(4)
    def color_category(row):
        color = CATEGORY_COLORS.get(row["Kategori"], "inherit")
        return [f"color: {color}; font-weight: 700" if c in ("Kategori", "Coin") else "" for c in row.index]
    st.dataframe(display.style.apply(color_category, axis=1), use_container_width=True, hide_index=True, height=650)
    st.download_button("Tarama listesini CSV indir", results.drop(columns=["_order"]).to_csv(index=False).encode("utf-8-sig"), "akilli_kripto_tarama.csv", "text/csv")
else:
    symbols = []
    st.error("Tarama sonucu alınamadı. Binance bağlantısını veya veri hatalarını kontrol et.")
    st.caption("İlk kurulumda Binance erişimi gerekir. Ağ bağlantısı yoksa tarama yapılamaz.")

if scan_errors:
    with st.expander(f"Veri hataları ({len(scan_errors)})"):
        for message in scan_errors[:100]:
            st.write("• " + message)

# ---------- Demo aynı sayfada ----------
st.divider()
st.subheader("🧪 Demo işlem laboratuvarı")
st.caption("Sanal para kullanır. Stop/hedef kontrolleri taramadaki son kapanmış saatlik fiyatla yapılır; gerçek zamanlı emir takibi değildir. Kayıtlar SQLite dosyasına yazılır.")
price_map = {r["Coin"]: float(r["Fiyat"]) for r in rows if np.isfinite(r.get("Fiyat", np.nan)) and float(r["Fiyat"]) > 0}
update_demo_stops(price_map)
trades = get_trades()
open_trades = trades[trades.status == "OPEN"] if not trades.empty else pd.DataFrame()
closed_trades = trades[trades.status == "CLOSED"] if not trades.empty else pd.DataFrame()
realized = float(closed_trades.pnl.sum()) if not closed_trades.empty else 0.0
unrealized = 0.0
if not open_trades.empty:
    for _, trade in open_trades.iterrows():
        current = price_map.get(trade.symbol, float(trade.entry))
        unrealized += (current - float(trade.entry)) * float(trade.quantity)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Açık demo", len(open_trades))
c2.metric("Kapanan demo", len(closed_trades))
c3.metric("Gerçekleşen sanal K/Z", f"{realized:+.2f} USDT")
c4.metric("Açık sanal K/Z", f"{unrealized:+.2f} USDT")

candidate_symbols = []
if not results.empty:
    candidate_symbols = results.loc[results.Kategori == "ALIM OLUMLU", "Coin"].tolist()
with st.form("open_demo_form"):
    st.markdown("**Yeni sanal işlem aç**")
    options = candidate_symbols if candidate_symbols else (results.Coin.tolist() if not results.empty else [])
    selected = st.selectbox("Coin", options=options, disabled=not bool(options), help="Alım olumlu adayları varsa önce onlar listelenir.")
    current_entry = price_map.get(selected, 0.0) if selected else 0.0
    stake = st.number_input("Sanal tutar (USDT)", min_value=10.0, max_value=100000.0, value=100.0, step=10.0)
    stop_pct = st.number_input("Stop (%)", min_value=0.5, max_value=30.0, value=3.0, step=0.5)
    target_pct = st.number_input("Hedef (%)", min_value=0.5, max_value=100.0, value=6.0, step=0.5)
    submitted = st.form_submit_button("Sanal işlemi aç", disabled=not bool(options))
    if submitted and selected and current_entry > 0:
        open_trade(selected, current_entry, float(stake), float(stop_pct), float(target_pct))
        st.success(f"{selected} için {current_entry:.8g} fiyatından sanal işlem açıldı.")
        st.rerun()

trades = get_trades()
open_trades = trades[trades.status == "OPEN"] if not trades.empty else pd.DataFrame()
closed_trades = trades[trades.status == "CLOSED"] if not trades.empty else pd.DataFrame()
if not open_trades.empty:
    st.markdown("**Açık sanal işlemler**")
    for _, trade in open_trades.iterrows():
        current = price_map.get(trade.symbol, float(trade.entry))
        pnl = (current - float(trade.entry)) * float(trade.quantity)
        col1, col2, col3 = st.columns([3, 2, 1])
        col1.write(f"**{trade.symbol}** · Giriş {trade.entry:.8g} · Şimdi {current:.8g}")
        col2.write(f"K/Z: **{pnl:+.2f} USDT** · Stop {trade.stop:.8g} · Hedef {trade.target:.8g}")
        if col3.button("Kapat", key=f"close_{trade.id}"):
            close_trade(int(trade.id), current)
            st.rerun()
else:
    st.caption("Açık sanal işlem yok. Alım olumlu adaylarından demo işlem açabilirsin.")
if not closed_trades.empty:
    with st.expander(f"Kapanan demo geçmişi ({len(closed_trades)})"):
        st.dataframe(closed_trades[["symbol", "entry", "exit", "stake", "pnl", "close_reason", "opened_at", "closed_at"]], use_container_width=True, hide_index=True)

st.divider()
st.markdown("<div class='ap-muted'>AKILLI PİYASA · RESOBASKAN KATKILARIYLA · Yalnızca kripto · Türkiye saati (UTC+3) · Sinyaller teknik filtrelere dayanır; yatırım tavsiyesi veya kazanç garantisi değildir.</div>", unsafe_allow_html=True)
