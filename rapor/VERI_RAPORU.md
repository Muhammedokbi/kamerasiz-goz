# Kamerasız Göz — Detaylı Veri Raporu

*Oluşturma: 21.12.2026 09:56 · Sürüm 1.0.0 · `python veri_raporu.py` ile yeniden üretilebilir (3.3 dk, 5 tekrarlı çapraz doğrulama)*

## Yönetici özeti

- Veri seti **60 deneme** (her biri 6 sn, iki alıcılı) ve **277 değerlendirme penceresinden** oluşuyor. Tüm kayıtlar **tek kişi** ve **tek oda** ile alınmış.
- Kayıt kalitesi çok iyi: RX1 ortalama **99.59 Hz**, kayıp paket **%0.00**, denetimden geçemeyen deneme **0**. Birebir kopya dosya: **0**.
- Asıl darboğaz **veri miktarı ve çeşitliliği**: düşme sınıfında yalnızca **10 deneme / 33 pencere** var; normal hareket düşmeden **5.3 kat** fazla.
- Yeni eğitim düzeni (veri artırma + dengeli Random Forest + çapraz doğrulamayla seçilen düşme eşiği), 5 tekrarın ortalamasında düşme AUC'sini **0.782 → 0.805**, makro F1'i **%75.9 → %77.9** yaptı. Düşme duyarlılığı %39.4 → %47.3, yanlış alarm %8.3 → %8.6. Farklar tekrarlar arası standart sapmayla karşılaştırılmalıdır (Bölüm 7).
- `eskiveri/` klasöründeki 18 eski kayıt (tek alıcı, farklı alt taşıyıcı profili) eğitime eklendiğinde düşme AUC'si **0.783 → 0.745** oluyor; bu yüzden bilinçli olarak **eğitim dışında** tutuldu.
- Öğrenme eğrisi hâlâ yükseliyor (eğim ≈ +0.0167 AUC / düşme denemesi): **daha fazla düşme kaydı en büyük kazancı getirecek**. Hedef: en az 30 düşme, 2. kişi ve 2. oda.

## 1. Envanter

| Alt sınıf | Eğitim sınıfı | Deneme | Pencere (değerlendirme) | Ortalama pencere / deneme |
|---|---|---|---|---|
| Boş oda | Boş oda | 10 | 68 | 6.8 |
| Yürüme | Normal hareket | 10 | 66 | 6.6 |
| Oturma | Normal hareket | 10 | 42 | 4.2 |
| Yatma | Normal hareket | 10 | 32 | 3.2 |
| Diğer | Normal hareket | 10 | 36 | 3.6 |
| Düşme | DÜŞME | 10 | 33 | 3.3 |

Eğitim sınıfları: **Boş oda** 68 pencere, **Normal hareket** 176 pencere, **DÜŞME** 33 pencere. Veri artırmayla eğitimde kullanılan pencere sayısı **465** (aynı gerçek kayıtlardan, daha sık kaydırılmış pencereler; test her zaman standart pencerelerle yapılır).

Kişi: kisi1 (60) · Oda: oda1 (60) · Çift alıcı oranı: %100

![Sınıf dağılımı](sekiller/01_sinif_dagilimi.png)

## 2. Kayıt kalitesi

| Ölçü | RX1 | RX2 |
|---|---|---|
| Paket hızı (ort / min / maks) | 99.59 / 99.0 / 100.0 Hz | 103.6 / 90.7 / 109.2 Hz |
| Kayıp paket (ortalama) | %0.00 | sıra numarası ESP-NOW/sniffer'da anlamsız |
| Ortalama RSSI | -68.4 dBm | -63.7 dBm |
| Ölü alt taşıyıcı (deneme başına en çok) | 0 | 0 |
| Genlik doygunluğu (en çok) | %0.00 | - |

Kalite sınıflaması: iyi: 60. Denetim ölçütleri: RX1 ≥ 80 Hz, kayıp ≤ %10, sıra numarası geriye gitmemeli, ≤ 3 ölü taşıyıcı, RX2 ≥ 25 Hz. Ayrıca her alt sınıfta hareket enerjisi sağlam z-skoruyla taranıp etiketi şüpheli denemeler işaretlenir (|z| > 3.5).
Etiketi şüpheli deneme: **0**.

RX2'nin 100 Hz'in biraz üstünde görünmesi, pasif dinleyicinin 802.11 tekrar paketlerinden ayıklanamayan küçük bir kısmını yakalamasından kaynaklanır; eğitimde RX2 dizisi RX1 zaman eksenine yeniden örneklendiği için etkisi yoktur.

![Kayıt kalitesi](sekiller/02_kayit_kalitesi.png)

## 3. Sinyal imzaları

Hareket enerjisi, filtrelenmiş 51 alt taşıyıcının ardışık farklarının ortalamasıdır (iki alıcının büyüğü). Boş odada düz ve düşük bir taban, yürümede kayıt boyunca yüksek ve dalgalı bir enerji görülür. Düşmede 1-2. saniyede keskin bir tepe ve ardından enerjinin boş oda seviyesine inmesi (hareketsizlik) beklenir. Oturma, yatma ve 'diğer' hareketleri düşmeye benzer tek tepeli eğriler üretir: modelin zorlandığı yer burasıdır.

![Hareket enerjisi](sekiller/03_hareket_enerjisi_egrileri.png)

![Örnek düşme](sekiller/04_ornek_dusme_isi_haritasi.png)

## 4. Pencereleme analizi

Olay sınıflarında 3 sn'lik pencere, hareket tepesinin çevresine yerleştirilir. Tepe kaydın ilk ya da son 1.5 saniyesine düşerse kaydırılmış pencerelerin hepsi kenara yapışır ve aynı pencere tekrar eder; deneme beklenenden az pencere üretir.

| Alt sınıf | Tepesi kenarda kalan deneme | Ortalama pencere / deneme |
|---|---|---|
| Oturma | %30 | 4.2 |
| Yatma | %60 | 3.2 |
| Diğer | %50 | 3.6 |
| Düşme | %60 | 3.3 |

Bu bulgu iki iyileştirmeye yol açtı: (1) eğitimde 13 farklı kaydırmayla daha fazla gerçek pencere çıkarılıyor; (2) yeni kayıtlarda hareketin **BAŞLA sesinden 1-2 sn sonra** yapılması ve kaydın 6 sn'den 8 sn'ye uzatılması önerilir.

![Olay tepesi](sekiller/05_olay_tepesi_ve_pencereler.png)

## 5. Öznitelik analizi

Üç sınıfı en iyi ayıran öznitelikler (ANOVA F):

| # | Öznitelik | F |
|---|---|---|
| 1 | `baskin_tasiyici_korelasyon` | 2158.1 |
| 2 | `baskin_pc1_aciklanan` | 1609.0 |
| 3 | `yardimci_tasiyici_korelasyon` | 960.3 |
| 4 | `yardimci_pc1_aciklanan` | 899.6 |
| 5 | `baskin_e_yuksek_sure` | 598.3 |
| 6 | `baskin_e_son1sn_oran` | 294.3 |
| 7 | `yardimci_std_ort` | 289.4 |
| 8 | `baskin_e_ilk1sn_oran` | 281.0 |
| 9 | `yardimci_pc1_std` | 280.1 |
| 10 | `birlesik_son1sn_oran` | 276.3 |

Düşmeyi normal hareketten ayıran öznitelikler (asıl zor ayrım):

| # | Öznitelik | F |
|---|---|---|
| 1 | `yardimci_e_ilk1sn_oran` | 27.1 |
| 2 | `baskin_pc1_basiklik` | 23.9 |
| 3 | `yardimci_e_yuksek_sure` | 23.1 |
| 4 | `baskin_e_ilk1sn_oran` | 23.0 |
| 5 | `yardimci_pc1_basiklik` | 19.9 |
| 6 | `yardimci_pc1_maks_fark` | 15.2 |

![ANOVA](sekiller/07_oznitelik_anova.png)

![Düşme ayırıcı öznitelikler](sekiller/08_dusme_ayirici_oznitelikler.png)

PCA görünümünde boş oda pencereleri ayrı bir küme oluşturur (doğruluk bu sınıfta neredeyse tamdır). Düşme pencereleri normal hareket bulutunun içinde dağınık durur: iki sınıf doğrusal olarak ayrışmıyor, bu yüzden daha fazla ve çeşitli düşme örneği gerekiyor.

![PCA](sekiller/09_pca.png)

## 6. Eski kayıtlar (`eskiveri/`)

18 deneme (Boş oda 4, Diğer 4, Düşme 3, Oturma 2, Yatma 2, Yürüme 3), tümü **tek alıcılı** (RX2 dosyası yok), RX1 ortalama 99.19 Hz.
Alt taşıyıcı genlik profili yeni kayıtlardan belirgin biçimde farklı (ortalama mutlak fark 0.366): negatif taşıyıcıların (38..63) genliği eski kayıtlarda çok düşük. Bu, anten / kart yerleşimi ya da firmware ayarının değiştiğini gösteriyor.

| Eğitim verisi | Doğruluk | Makro F1 | Düşme duyarlılığı | Yanlış alarm | Düşme AUC |
|---|---|---|---|---|---|
| Sadece yeni veri | %85.3 | %76.9 | %45.5 | %9.3 | 0.783 |
| Yeni + eski veri | %84.1 | %73.3 | %32.3 | %8.9 | 0.745 |

*Ölçüm her iki durumda da yalnızca yeni (çift alıcılı) kayıtlar üzerinde yapıldı; düşme eşiği her durumda yanlış alarm hedefine göre seçildi.* Karar: eski kayıtlar eğitime **alınmıyor**, ama silinmedi; `eskiveri/` klasöründe arşiv olarak duruyor.

![Alt taşıyıcı profili](sekiller/06_alt_tasiyici_profili.png)

## 7. Model sonuçları

5 katlı, **deneme bazında** ayrılmış çapraz doğrulama (aynı denemenin pencereleri asla hem eğitimde hem testte değil), 5 farklı rastgele bölmeyle tekrarlandı. Değerler ortalama ± standart sapma.

| Düzen | Doğruluk % | Makro F1 % | Düşme duyarlılığı % | Yanlış alarm % | Düşme AUC |
|---|---|---|---|---|---|
| Önceki düzen (RF 400 ağaç, sabit ağırlık, artırma yok, argmax) | 85.5 ± 1.4 | 75.9 ± 2.4 | 39.4 ± 7.7 | 8.3 ± 1.5 | 0.782 ± 0.044 |
| Yeni düzen (RF dengeli, veri artırma, öğrenilen eşik) | 86.1 ± 0.7 | 77.9 ± 0.8 | 47.3 ± 4.1 | 8.6 ± 1.1 | 0.805 ± 0.021 |

Yeni düzende düşme eşiği, yanlış alarmı %10'un altında tutan en yüksek duyarlılığa göre seçilir (ortalama eşik 0.28). Önceki düzende sabit sınıf ağırlığı (düşme ×10) ve en olası sınıf kuralı kullanılıyordu; bu, eşiği veri yerine elle belirliyordu.

Kayıtlı modellerin (`python egit.py`, tohum 0) sonuçları:

| Model | Doğruluk | Makro F1 | Düşme duyarlılığı | Yanlış alarm | AUC | Çıkarım |
|---|---|---|---|---|---|---|
| RF (en olası sınıf) | %88.4 | %70.5 | %12.1 | %1.2 | 0.806 | 42.64 ms |
| RF (eşik 0.30) | %85.2 | %76.3 | %42.4 | %9.0 |  |  |
| CNN (en olası sınıf) | %87.0 | %77.9 | %42.4 | %7.0 | 0.829 | 0.87 ms |
| CNN (eşik 0.42) | %85.6 | %77.6 | %48.5 | %9.4 |  |  |

![RF karmaşıklık matrisi](sekiller/egitim_karmasiklik_RF_karisik.png)

![1D-CNN karmaşıklık matrisi](sekiller/egitim_karmasiklik_CNN_karisik.png)

![Eşik eğrisi](sekiller/egitim_esik_egrisi_karisik.png)

![RF öznitelik önemi](sekiller/egitim_oznitelik_onemi.png)

## 8. Daha fazla veri ne kazandırır? (öğrenme eğrisi)

Her katta eğitim denemelerinin %40, %60, %80 ve %100'ü (sınıf oranları korunarak) kullanıldı; test kümesi sabit tutuldu.

| Eğitimdeki düşme denemesi (kat başına) | Düşme AUC | Düşme duyarlılığı (yanlış alarm ≤ %10) |
|---|---|---|
| 3.2 | 0.719 ± 0.019 | %25.3 ± 3.8 |
| 4.8 | 0.758 ± 0.024 | %38.4 ± 7.6 |
| 6.4 | 0.767 ± 0.018 | %43.4 ± 8.0 |
| 8.0 | 0.805 ± 0.003 | %47.5 ± 3.8 |

![Öğrenme eğrisi](sekiller/10_ogrenme_egrisi.png)

Eğri doymadı: düşme denemesi arttıkça AUC yükselmeye devam ediyor. Bu, modeli değiştirmekten çok **veri toplamanın** başarıyı artıracağını gösteriyor.

## 9. Veri seti iyileştirmeleri (bu sürümde yapılanlar)

1. **Kalite denetimi ve manifest** (`python veri_denetle.py`): her deneme için paket hızı, kayıp, RSSI, ölü taşıyıcı, RX2 durumu, hareket enerjisi ve SHA-256 özeti `veri/manifest.csv` dosyasına yazılıyor. Bozuk kayıtlar `--karantina` ile `veri/_karantina/` klasörüne taşınıp eğitimden çıkarılabiliyor (silinmez).
2. **Sağlam okuma**: boş/bozuk satırlar, tekrar eden ya da geriye giden sıra numaraları ve dev boşluklar artık eğitimi çökertmiyor; kayıp paket doldurmada RSSI de hizalanıyor.
3. **Veri artırma**: eğitimde olay pencereleri 5 yerine 13 kaydırmayla çıkarılıyor (277 → 465 eğitim penceresi). Test hep standart pencerelerle yapılıyor.
4. **Alt sınıf etiketleri korunuyor**: arayüz ve `kayit_topla.py` artık yurume/oturma/yatma/diger ile kayıt alabiliyor; eğitimde 'normal' sınıfına eşleniyor, raporda alt sınıf dağılımı görünüyor.
5. **Eski kayıtların analizi**: uyumsuz oldukları ölçülerek gösterildi ve eğitim dışında bırakıldı.
6. **Öğrenilen düşme eşiği**: model dosyasına kaydediliyor, canlı tespit bu eşiği kullanıyor.

## 10. Sınırlılıklar ve sonraki adımlar

- **Genelleme ölçülemiyor**: tek kişi ve tek oda olduğu için `egit.py --deney kisi/oda` çalıştırılamıyor. Sunulan doğruluklar aynı kişi ve odaya yeni denemelerdeki başarıdır.
- **Düşme sınıfı küçük** (10 deneme). Öneri: farklı yönlerde (öne, yana, geriye, kayarak, yavaş çökerek) en az 30 düşme, ayrıca yanlış alarmı azaltan 'diğer' sınıfından 20+ kayıt.
- **Kayıt süresi**: tepesi kenarda kalan olaylar için 8 sn kayıt ve hareketin kaydın ortasında yapılması.
- **2. kişi ve 2. oda** (ya da duvar arkası düzeni) kaydı, raporda en çok sorulacak genelleme sorusunu yanıtlar.
- Sentetik veri (`sahte_veri.py`) yalnızca yazılım testidir; raporlanan hiçbir sonuç sentetik veriden gelmez.

---
*Bu rapordaki tüm sayılar `python/veri/` altındaki gerçek ESP32 kayıtlarından hesaplanmıştır.*
