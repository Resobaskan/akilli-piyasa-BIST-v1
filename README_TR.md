# AKILLI PİYASA V2
## RESOBASKAN KATKILARIYLA

Türkçe, telefon uyumlu, yalnızca Midas kaynaklı kripto verisini analiz etmek üzere hazırlanmış teknik analiz paneli. Otomatik emir göndermez.

## Bu sürümde
- Günlük ana trend ve EMA20/50/200
- Saatlik giriş değerlendirmesi ve UT Bot AL/SAT/BEKLE
- 4 saatlik formasyon adayı tespiti
- RSI14, ADX14, DI+/DI-
- Hacim / 20 mumluk ortalama hacim oranı
- Son 30 saatlik mumdan destek ve direnç
- 7 günlük fiyat değişimi
- 100 puanlık teknik uyum skoru ve sinyal kategorisi
- Yerel SQLite veri tabanı ve CSV sonuç dışa aktarımı

## Önemli veri erişimi notu
Bu sürüm Midas Türkiye'nin özel uygulama uç noktalarını taklit etmez, ekran kazıma yapmaz ve Binance/başka borsalardan veri çekmez. Midas Türkiye için herkese açık, belgelenmiş geliştirici piyasa-verisi API'si doğrulanamadığı için otomatik canlı bağlantı etkin değildir. Program yalnızca kullanıcı tarafından yüklenen Midas kaynaklı OHLCV CSV verisini analiz eder.

Canlı Midas bağlantısı için Midas Kripto'nun yazılı olarak sağladığı resmi API/entegrasyon veya izinli veri dışa aktarma yöntemi gerekir. Midas destek ekibinden geliştirici API'si ve OHLCV veri erişimi teyit edilmeden canlı bağlantı varmış gibi gösterilmez.

## CSV biçimi

Zorunlu sütunlar:

`Coin,Zaman,ZamanDilimi,Acilis,Yuksek,Dusuk,Kapanis,Hacim`

- `ZamanDilimi`: `1d`, `4h` veya `1h`
- `Zaman`: ISO tarih/saat; UTC önerilir
- Her coin için EMA200 ve 7 günlük değişimi hesaplayabilmek üzere en az 205 günlük mum, ayrıca 4h ve 1h için en az 55 mum önerilir.

Örnek satır yalnızca biçimi gösterir, gerçek veri değildir:

`PEPE,2026-12-20T10:00:00Z,1h,0.00001,0.000011,0.000009,0.0000105,1250000`

## Kurulum

Python 3.10+:

```bash
pip install -r requirements.txt
streamlit run akilli_piyasa_v2.py
```

## Dosyalar
- `akilli_piyasa_v2.py`: Uygulama
- `requirements.txt`: Gerekli Python paketleri
- `README_TR.md`: Kurulum ve kullanım

## Puanlama
Günlük trend/EMA 25, saatlik trend/UT Bot 20, hacim 10, RSI/ADX/DI 15, destek-dirence göre konum 10, 7 günlük değişim 10 ve 4 saatlik formasyon 10 puanla toplam 100 puan üretir. Puan başarı olasılığı değildir. Risk filtreleri yüksek puandan önce gelir.
