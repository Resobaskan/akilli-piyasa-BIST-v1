# Akıllı Piyasa - Akıllı Kripto

Türkçe ve telefon uyumlu, yalnızca kripto piyasasını tarayan karar destek ve demo işlem uygulaması.

## Özellikler
- Binance Spot USDT paritelerini 24 saatlik kotasyon hacmine göre ilk 300 / 400 / 500 olarak seçer.
- Stablecoinleri ve kaldıraçlı UP/DOWN/BULL/BEAR tokenlarını dışarıda bırakır.
- Günlük grafik ana yönü, 4 saatlik grafik yaklaşık formasyon yapısını, 1 saatlik grafik giriş koşullarını değerlendirir.
- 7 günlük fiyat değişimini gösterir; yaklaşık %15 çevresini (varsayılan %8-%22 aralığı) arar.
- 1 saatlik RSI için 45-55 bandını temel alır.
- Bütün coinleri tek tabloda sinyal sırasına göre gösterir: yeşil Alım Olumlu, sarı Bekle/Teyit, kırmızı Riskli/Uzak Dur, mavi Aşırı Yükselmiş.
- Veri istekleri 15 dakika önbelleğe alınır ve tarama kademelidir: önce günlük, uygun adaylarda 4 saatlik ve 1 saatlik.
- Aynı sayfada sanal işlem açma, stop/hedef takibi, açık/kapanan işlem ve sanal kâr-zarar özeti bulunur.
- Demo kayıtları `akilli_kripto_demo.sqlite3` dosyasında saklanır.
- Türkiye saati kullanılır ve CSV dışa aktarımı vardır.

## Çalıştırma

```bash
pip install -r akilli_piyasa_requirements.txt
streamlit run akilli_piyasa_app.py
```

Streamlit Community Cloud kullanırken ana dosya olarak `akilli_piyasa_app.py` seçilmelidir. Platformda yerel dosya sistemi kalıcı depolama garantisi vermediğinden uygulama yeniden kurulursa/ortam sıfırlanırsa SQLite demo geçmişi silinebilir. Kalıcı ve güvenilir demo geçmişi için kalıcı disk/veritabanı gerekir.

## Önemli notlar
- İlk 300-500 coin taraması Binance hız sınırlarına ve barındırma kaynağına bağlı olarak uzun sürebilir. 15 dakikalık önbellek sonraki tekrarları hızlandırır; ilk tarama için süre garantisi yoktur.
- Tarayıcı açıkken otomatik yenileme çalışır. Ücretsiz barındırmada uygulama uykuya geçerse arka planda 15 dakikalık tarama garanti edilmez.
- 7 günlük filtre %8-%22 aralığıdır; %15 civarını yakalamak için başlangıç varsayımıdır, kesin piyasa kuralı değildir.
- Formasyon tespiti yaklaşık teknik kurallarla yapılır; görsel grafik analizi kadar güvenilir değildir.
- Demo işlemler basitleştirilmiştir; stop/hedef kontrolleri taramada görülen son kapanmış saatlik fiyatla yapılır, gerçek zamanlı değildir. Komisyon/kayma varsayılan olarak dahil değildir ve gerçek işlem sonucu değildir.
- Uygulama yatırım tavsiyesi değildir, otomatik emir göndermez ve kazanç garantisi vermez.
