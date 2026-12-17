# Akıllı Piyasa V1

Türkçe, kripto + BIST tarama prototipi. 15 dakikada bir yenilenir; ücretsiz/kamuya açık kaynaklarla çalışır.

## Neler yapar?
- Binance herkese açık Spot API üzerinden USDT paritelerinin 1 saatlik mumlarını alır.
- Yahoo Finance üzerinden BIST hisselerinin 1 saatlik geçmiş verisini almaya çalışır.
- EMA20/50/200, RSI14, ADX14, hacim oranı ve son 20 mumun destek/direnç seviyelerini puanlar.
- Sonuçları ALIM ADAYI / BEKLE-TEYİT / RİSKLİ olarak listeler.
- CSV dışa aktarımı sunar.

## Önemli
Bu bir karar destek prototipidir; yatırım tavsiyesi, başarı garantisi veya otomatik işlem robotu değildir. BIST ücretsiz verisi gecikmeli olabilir ve Yahoo Finance kaynağı resmi BIST API'si değildir. İlk sürümde kurumsal net para akışı, gerçek zamanlı BIST derinliği, haber/KAP puanlaması ve otomatik emir yoktur.

## Çalıştırma
Python 3.10+ kurulu bilgisayarda:

```bash
pip install -r requirements.txt
streamlit run app.py
```

Uygulama tarayıcıda açılır. Telefonda aynı ağdaki bilgisayarın yerel IP adresiyle açılabilir.

## Streamlit Community Cloud ile yayınlama
1. ZIP'i açın.
2. İçindeki `app.py` ve `requirements.txt` dosyalarını GitHub'da yeni bir depoya yükleyin.
3. share.streamlit.io adresinde GitHub hesabıyla giriş yapın.
4. New app seçip depoyu ve `app.py` dosyasını seçin.
5. Deploy işleminden sonra oluşan bağlantıyı Android telefonda açın ve Chrome menüsünden "Ana ekrana ekle" seçin.

Not: Ücretsiz barındırma uykuya geçebilir veya kaynak sınırlarına takılabilir. Uygulama açık değilken 15 dakikalık taramanın kesin çalışacağı garanti edilmez. Kesintisiz arka plan taraması sonraki sürümde zamanlanmış sunucu gerektirir.
