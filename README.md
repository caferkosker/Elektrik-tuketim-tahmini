# Türkiye Elektrik Tüketimi Tahmini

Türkiye'nin saatlik elektrik tüketimini makine öğrenmesi ile tahmin eden bir çalışma. EPİAŞ Şeffaflık Platformu'nun kamuya açık tüketim verisi ve Open-Meteo hava durumu verisi kullanılarak, doğrusal regresyondan Random Forest'a uzanan bir model karşılaştırması yapılmış ve gerçek bir gelecek tahmini üretilmiştir.

![Gelecek Tahmini](results/01_gelecek_tahmini.png)

---

## Problem

Elektrik depolanamadığı için, sisteme her an tüketilecek kadar üretim verilmesi gerekir. Bu yüzden yük tevzi merkezlerinin en temel işi, gelecekteki talebi önceden bilmektir. Tahmin sapması dengesizlik maliyeti, gereksiz yedek kapasite ve sistem güvenliği riski anlamına gelir.

Bu çalışmada amaç, geçmiş tüketim + takvim + hava durumu bilgilerinden yola çıkarak **henüz gerçekleşmemiş saatlerin tüketimini tahmin etmektir.**

---

## Sonuçlar

| Model | MAE (MWh) | RMSE (MWh) | R² |
|---|---|---|---|
| **Random Forest** | **860.3** | **1321.5** | **0.9597** |
| Karar Ağacı (max_depth=15) | 1086.2 | — | — |
| Lasso | 1350.7 | 1801.9 | 0.9251 |
| Ridge | 1352.2 | 1802.3 | 0.9251 |
| Doğrusal Regresyon | 1352.2 | 1802.3 | 0.9251 |
| Random Forest (lag'siz) | 1493.1 | — | — |
| EPİAŞ resmi yük tahmini | 1732 | — | — |
| ElasticNet | 1835.2 | 2377.6 | 0.8696 |

Final model **Random Forest**, test döneminde **%2.17 MAPE** ile çalışmaktadır.

> **Not:** EPİAŞ'ın resmi tahmini bir gün önceden üretilir; bu modelde ise `tuketim_lag_24` (dün aynı saat) gibi daha güncel bilgiler kullanılmaktadır. Karşılaştırma bu nedenle tam olarak eşit koşullarda değildir.

---

## Veri

| Kaynak | İçerik | Erişim |
|---|---|---|
| EPİAŞ Şeffaflık Platformu | Saatlik gerçek tüketim, resmi yük tahmin planı | `eptr2` paketi (ücretsiz kayıt) |
| Open-Meteo | 8 il için saatlik sıcaklık, nem, rüzgar | Anahtarsız, ücretsiz API |

**Kapsam:** 2023-01-01 → 2026-08-18, 31.632 saat, 28 sütun.

Hava verisi il bazında çekilip nüfus ağırlıklı ortalama alınmıştır (İstanbul 0.35, Ankara 0.15, İzmir 0.12, ...). Ağırlıklar il nüfuslarına göre yaklaşık olarak belirlenmiştir.

### Öznitelikler

- **Takvim:** saat, haftanın günü, ayın günü, yıl, yılın günü, hafta sonu bayrağı
- **Tatil:** resmi tatil, tatil öncesi/sonrası gün (`holidays` paketi ile, hicri bayramlar dahil)
- **Hava:** sıcaklık/nem/rüzgar ortalamaları, HDD, CDD, 24 saatlik ortalama sıcaklık
- **Gecikmeli tüketim:** t-24, t-48, t-168, hareketli ortalamalar
- **Döngüsel kodlama:** saat ve haftanın günü için sin/cos dönüşümü

### Veri sızıntısına karşı alınan önlemler

Üretim miktarı, piyasa takas fiyatı gibi **tahmin anında mevcut olmayacak** değişkenler bilinçli olarak dışarıda bırakılmıştır. Aynı saatteki üretim, tüketime eşit olduğundan modele dahil edilmesi yanıltıcı derecede iyi sonuç verirdi.

Ayrıca train/test ayrımı **kronolojik** yapılmıştır (ilk %80 eğitim, son %20 test). Zaman serisinde rastgele bölme, modelin geleceği görüp geçmişi tahmin etmesine yol açar.

---

## Bulgular

### 1. Çoklu doğrusallık doğrusal modeli patlattı

`sicaklik_ort`, `HDD` ve `CDD` matematiksel olarak birbirine bağımlıdır (`CDD − HDD = sıcaklık − 18`). Üçü birlikte modele verildiğinde katsayılar 10¹⁵ mertebesine ulaştı. Bağımlı sütunlar çıkarılınca katsayılar normale döndü.

### 2. Saat–tüketim ilişkisi doğrusal değil

Ham `saat` sütunu 0–23 arası doğrusal bir sayı olarak kodlandığında, doğrusal model bu değişkene neredeyse sıfır ağırlık verdi (katsayı: 83). Saat 23 ile saat 0 gerçekte komşu olmasına rağmen sayısal olarak en uzak iki değerdi. Sinüs/kosinüs dönüşümü bu sorunu çözdü.

Ağaç tabanlı modeller ise bu dönüşüme ihtiyaç duymadan aynı deseni yakaladı.

### 3. Karar ağacı ezberliyor, orman ezberlemiyor

![Aşırı Öğrenme](results/03_karar_agaci_overfitting.png)

Sınırsız derinlikte karar ağacı eğitim setinde **0.0 MAE** (tam ezber) yaparken test hatası 1112 MWh'de kaldı. Optimal derinlik 15 bulundu (test MAE 1086). Random Forest, 200 ağacın ortalamasıyla bunu 860'a düşürdü.

### 4. Öznitelik önemleri yanıltıcı olabilir

![Feature Importance](results/04_feature_importance.png)

Lag özniteliklerinin bulunduğu modelde `CDD`'nin önemi 0.003 çıktı — sıcaklık önemsiz gibi görünüyordu. Lag sütunları çıkarılınca **CDD'nin önemi 0.421'e fırladı (140 kat).**

Sebep: `tuketim_lag_168` zaten sıcaklık bilgisini dolaylı olarak içeriyordu. Geçen hafta hava sıcaksa tüketim yüksekti, model o değeri kullanıyordu. **Düşük önem skoru "bu değişken önemsiz" değil, "bu bilgi başka bir değişken üzerinden zaten modele giriyor" anlamına gelebilir.**

Lag öznitelikleri MAE'yi %42 düşürüyor (1493 → 860).

---

## Hata analizi

![Gerçek vs Tahmin](results/02_gercek_vs_tahmin.png)

### Gün tipine göre

| Gün tipi | MAPE | Saat sayısı |
|---|---|---|
| Normal gün | %2.04 | 6.039 |
| Resmi tatil | **%4.97** | 288 |
| Hafta içi | %2.20 | 4.503 |
| Hafta sonu | %2.09 | 1.824 |

Model hafta sonlarını sorunsuz öğrenmiş, ancak **resmi tatillerde hata 2.4 kat artıyor.** Sorun "farklı gün" değil, "nadir gün" — eğitim setinde her bayramdan yalnızca 2-3 örnek var ve hicri takvim kaydığı için model bayramları tarihle ilişkilendiremiyor.

### En büyük hatalar

| Tarih | Gerçek | Tahmin | Hata |
|---|---|---|---|
| 1 Ocak 2026, 10:00 | 32.974 | 43.640 | %32.3 |
| 19 Mart 2026, 09:00 | 30.480 | 38.949 | %27.8 |
| 3 Ağustos 2026, 10:00 | 53.976 | 46.326 | %14.2 |

İlk ikisi tatil günleri — model normal iş günü bekliyor, gerçek çok daha düşük. Üçüncüsü tersi yönde: sıcak dalgasında model tüketimi düşük tahmin ediyor.

### Saate göre

Gece saatleri (00–06) ~%1.5 MAPE ile en kolay, gündüz saatleri (10–16) ~%3.0 ile en zor dilim. Gece tüketimi öngörülebilirken gündüz insan aktivitesi, hava durumu ve ekonomik faaliyete bağlı olarak daha değişken.

---

## Kurulum ve kullanım

```bash
git clone <repo-url>
cd TEIAS_ML_Project

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

EPİAŞ Şeffaflık Platformu'na ücretsiz kayıt olun, ardından `.env.example` dosyasını `.env` olarak kopyalayıp bilgilerinizi girin:

```
EPTR_USERNAME=kullanici_adiniz
EPTR_PASSWORD=sifreniz
```

Veri setini oluşturun:

```bash
python veri_seti_olustur.py
```

Ardından `elektrik_tuketim_tahmini.ipynb` notebook'unu çalıştırın.

---

## Sınırlılıklar

- **Vekil lag değerleri:** Veri setinin bitiş tarihi ile tahmin günü arasında boşluk olduğundan, 21 Ağustos tahmininde `lag_24` ve `lag_48` için bir hafta önceki karşılık gelen günler vekil olarak kullanılmıştır.
- **EPİAŞ karşılaştırması eşit koşullarda değildir** (yukarıda belirtildi).
- **Tatil performansı zayıf:** Model nadir görülen günlerde belirgin şekilde daha kötü çalışmaktadır.
- **Nüfus ağırlıkları yaklaşıktır:** Resmi bir kaynaktan alınmamış, il nüfus büyüklüklerine göre kabaca belirlenmiştir.
- **Zirve değerlerde yumuşatma:** Random Forest ortalama aldığı için uç değerleri hafifçe düşük tahmin etme eğilimindedir.

---

## Gelecek çalışmalar

- **Bayram günü sırası özniteliği:** Bayramın 1./2./3. günü bilgisi eklenerek tatil hatası azaltılabilir.
- **Bölgesel modeller:** EPİAŞ'ın dağıtım bölgesi bazlı tüketim verileri kullanılarak her bölgeye kendi iklim verisi eşlenebilir. Akdeniz'de soğutma yükü, Doğu Anadolu'da ısıtma yükü baskın olduğundan bölgesel modeller doğruluğu artırabilir.
- **Özyinelemeli çok günlük tahmin:** Kendi tahminini bir sonraki adımın girdisi yaparak tahmin ufkunu uzatmak ve hatanın nasıl biriktiğini ölçmek.
- **Gradient boosting:** XGBoost/LightGBM ile karşılaştırma.

---

## Notlar

Bu çalışma, TEİAŞ'ta yürütülen bilgisayar mühendisliği stajı sırasında kişisel inisiyatifle geliştirilmiştir. Yalnızca **kamuya açık** veri kaynakları (EPİAŞ Şeffaflık Platformu, Open-Meteo) kullanılmış, hiçbir kurum içi veri işlenmemiştir.

## Kullanılan teknolojiler

Python · pandas · NumPy · scikit-learn · matplotlib · seaborn · eptr2 · holid