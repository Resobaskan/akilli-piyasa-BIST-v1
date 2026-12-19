# Akıllı Piyasa - Yeni Sürüm

Türkçe, telefon uyumlu karar destek uygulaması. Gerçek emir göndermez.

## Özellikler
- Kripto: Binance Spot USDT paritelerinde 24 saatlik kotasyon hacmine göre ilk 300/400/500 likit coin.
- Stablecoinler ve kaldıraçlı tokenlar tarama dışında bırakılır.
- BIST: izleme amaçlı BIST 100 sembol listesi, Yahoo Finance verisi.
- Zaman dilimleri: günlük trend, 4 saatlik formasyon/ yapı, 1 saatlik giriş değerlendirmesi.
- Ana ekranda sürekli ayrı dört kategori: yeşil Alım Olumlu/Aday, sarı Bekle/Teyit, mavi Aşırı Yükselmiş, kırmızı Riskli/Uzak Dur.
- Sayfa açıldığında veya elle yenilendiğinde tarama otomatik başlar. Varsayılan otomatik yenileme 15 dakikadır.
- Ekranda Türkiye saati (Europe/Istanbul, UTC+3) gösterilir.
- CSV dışa aktarma.

## Kurulum

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Önemli notlar
- İlk açılışta 300-500 kripto ve BIST taraması, veri sağlayıcı hızına göre birkaç dakika sürebilir.
- Binance herkese açık API'si hız sınırı uygulayabilir. Tarama hataları ekranda listelenir.
- BIST saatlik veri Yahoo Finance kapsamına ve gecikmesine bağlıdır.
- 4 saatlik formasyon tespiti yaklaşık kurallarla yapılır; tek başına alım sinyali oluşturmaz.
- Uygulama yatırım tavsiyesi değildir ve emir göndermez. Önce sanal takip / geçmiş test yapılmalıdır.
