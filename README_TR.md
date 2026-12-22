# Akıllı Piyasa BIST V1

## GitHub'a yükleme
1. GitHub'da mevcut boş BIST deposunu açın.
2. **Add file → Upload files** seçin.
3. `app.py`, `requirements.txt` ve `README_TR.md` dosyalarını yükleyip **Commit changes** yapın.
4. Streamlit Community Cloud'da **Create app** seçin, bu depoyu bağlayın ve ana dosya yoluna `app.py` yazıp **Deploy** edin.

## Kullanım
- Sol menüden taranacak hisse sayısını seçin.
- Daha geniş ve güncel hisse evreni için Borsa İstanbul/KAP'tan temin ettiğiniz kod listesini CSV olarak yükleyin. CSV'de `Hisse` adlı sütun önerilir; yoksa ilk sütun okunur.
- Taramayı başlatın. Sonuçları CSV indirebilirsiniz.

## İlk sürümün analiz mantığı
- Günlük yön: EMA20/50/200.
- Saatlik teyit: EMA20/50, RSI14, ADX14, +DI/-DI ve hacim.
- Haftalık yüzde: son kapanışın beş işlem seansı önceki kapanışa göre değişimi.
- Destek/direnç: son 20 tamamlanmış günlük mumun en düşük/en yüksek seviyesi.
- Kısa vadeli izleme hedefi: 3–15 gün.
- Gerçek alım/satım emri göndermez.

## Önemli sınırlamalar
Varsayılan kod listesi başlangıç listesidir; BIST 100 + Yıldız Pazar + Ana Pazar'ın eksiksiz ve güncel listesi değildir. Tam evren için güncel kod listesini CSV yükleyin. Veri Yahoo Finance/yfinance üzerinden gelir; gecikmeli, eksik veya bazı sembollerde erişilemez olabilir. Destek/direnç ilk sürümde yaklaşık seviyelerdir. İşlem öncesinde fiyatları kullandığınız aracı kurum/platformdan doğrulayın.
