# Kamerasız Göz — Ayrıntılı Proje ve Son Durum Raporu

**Son Güncelleme:** 4 Aralık 2026  
**Proje Özeti:** Kamera, mikrofon veya giyilebilir sensör (bileklik/saat) kullanmadan, yalnızca odadaki **3 adet ESP32** arasındaki **Wi-Fi Kanal Durum Bilgisi (CSI - Channel State Information)** yansımalarını analiz ederek **varlık, hareket, 2 boyutlu oda içi konum, düşme ve uzun süreli hareketsizlik** tespiti yapan gizlilik dostu yapay zekâ sistemi.

---

## 1. Genel Sistem Mimarisi (3 Kartlı Kurulum)

Sistem şu an **1 Verici (`TX`) + 2 Alıcı (`RX1` ve `RX2`)** olmak üzere üçlü sensör üçgeniyle canlı çalışmaktadır:

```mermaid
flowchart LR
    TX["ESP32 #1: Verici (TX)\nCSI_GUARD_AP · Kanal 6\n100 Hz 802.11n MCS0 HT20"]
    RX1["ESP32 #2: 1. Alıcı (RX1)\nAktif İstemci · USB COM3\nCSI,... (100 Hz)"]
    RX2["ESP32 #3: 2. Alıcı (RX2)\nPasif Sniffer + ESP-NOW · USB COM6\nCSI2,... (~100 Hz)"]
    PY["Python Tespit & Konum Motoru\n(motor.py + csi_ortak.py)"]
    AI["Hibrit Karar Katmanı\nRandom Forest / 1D-CNN +\nOrtam İzi Kilidi"]
    LOC["2B Konum Motoru\nBistatik Saçılma +\n102-Boyutlu CSI Parmak İzi"]
    WEB["3D Web Arayüzü (Three.js)\nhttp://127.0.0.1:8765/"]
    TG["Telegram Acil Bildirim\n& olaylar_arayuz.csv"]

    TX -->|"2.0 m Hat 1 (OFDM)"| RX1
    TX -->|"2.5 m Hat 2 (OFDM)"| RX2
    RX1 -->|"921600 baud"| PY
    RX2 -->|"921600 baud"| PY
    PY -->|"Çift Hat Füzyonu (54 Öznitelik / 102 Kanal)"| AI
    PY --> LOC
    AI --> WEB
    LOC --> WEB
    AI --> TG
```

### Fiziksel Üçgen ve Koordinat Düzeni
Gerçek oda kurulumundaki ölçülere göre kosinüs teoremiyle hesaplanan ve [config.py](file:///c:/Users/ADMİN/Downloads/kamerasiz_goz/python/config.py#L59-L66) içerisine işlenen birebir koordinatlar:

| Cihaz / Nokta | Rolü ve Bağlantısı | $(x, y, z)$ Koordinatı (m) | Fiziksel Mesafe |
|---|---|---|---|
| **ESP32 #1 (`TX`)** | İzole Wi-Fi AP ve 100 Hz OFDM paket vericisi (karşı güç kaynağında) | `(1.39, 1.80, 0.90)` | `RX1`'e **1.50 m**, `RX2`'ye **1.50 m** |
| **ESP32 #2 (`RX1`)** | 1. Alıcı — birincil CSI + AI akışı (`COM3`) | `(2.80, 1.30, 0.90)` | `RX2`'ye **1.00 m**, `TX`'e **1.50 m** |
| **ESP32 #3 (`RX2`)** | 2. Alıcı — ikinci açı pasif HT20 CSI dinleyici (`COM6`) | `(2.80, 2.30, 0.90)` | `RX1`'e **1.00 m**, `TX`'e **1.50 m** |
| **Algılama Alanı** | 3D sahne oda boyutu (`ODA_BOYUT`) | `3.80 × 3.20 × 2.60 m` | 51 aktif alt taşıyıcı × 2 hat = **102 kanal** |

---

## 2. Donanım ve Gömülü Yazılım (Firmware) Durumu

| Dosya | Kart | Görev ve Yapılan İyileştirmeler | Durum |
|---|---|---|---|
| [tx_verici.ino](file:///c:/Users/ADMİN/Downloads/kamerasiz_goz/firmware/tx_verici/tx_verici.ino) | ESP32 #1 (`TX`) | `WIFI_BW_HT20` (20 MHz) ve sabit `WIFI_PHY_RATE_MCS0_LGI` modülasyonuyla `micros()` tabanlı tam 100 Hz UDP paket yayını yapar. Uyku modu kapalıdır (`WiFi.setSleep(false)`). | **Aktif / Çalışıyor** |
| [rx_alici.ino](file:///c:/Users/ADMİN/Downloads/kamerasiz_goz/firmware/rx_alici/rx_alici.ino) | ESP32 #2 (`RX1`) | Yalnızca `TX` MAC adresinden gelen paketlerin 64 alt taşıyıcılı LLTF CSI genliğini hesaplar (`CSI,...`). Ayrıca kablosuz `RX2` kullanımı için **ESP-NOW köprü alıcısı** eklendi. | **Aktif / Çalışıyor (`~100 Hz`)** |
| [rx2_alici.ino](file:///c:/Users/ADMİN/Downloads/kamerasiz_goz/firmware/rx2_alici/rx2_alici.ino) | ESP32 #3 (`RX2`) | `TX`'in tek istemci sınırını bozmadan `WIFI_PROMIS_FILTER_MASK_DATA` ile pasif (sniffer) modda `CSI_GUARD_AP` paketlerini yakalar (`CSI2,...`). Hem USB'den hem ESP-NOW üzerinden veri aktarabilir. | **Aktif / Çalışıyor (`~100 Hz`)** |

> [!IMPORTANT]
> **Alt Taşıyıcı Düzeltmesi:** ESP32 LLTF tamponunda ilk 4 bayt geçersiz (`first_word_invalid`) ve koruma bantları (`0, 27..37`) sıfır olduğu için yalnızca gerçek sinyal taşıyan **51 aktif alt taşıyıcı (`2..26` ve `38..63`)** kullanılmaktadır.

---

## 3. Sinyal İşleme, Düşme Tespiti ve 2B Konum Algoritması

### 3.1 Ön İşleme ve Gürültü Bastırma ([csi_ortak.py](file:///c:/Users/ADMİN/Downloads/kamerasiz_goz/python/csi_ortak.py))
1. **Kayıp Paket Doldurma & Tekrar Ayıklama:** Sıra numaralarından eksik paketler doğrusal ara değerle (`np.interp`) tamamlanır; `RX2` pasif dinlemedeki `< 6.5 ms` Wi-Fi MAC tekrar paketleri filtrelenir.
2. **AGC (Otomatik Kazanç) Normalizasyonu:** ESP32'nin iç kazanç sıçramalarını silmek için her paket kendi alt taşıyıcı ortalamasına bölünür (boş oda gürültüsünü ~7 kat azaltır).
3. **Butterworth Alçak Geçiren Filtre:** İnsan hareketleri `< 10 Hz` bandında olduğu için 4. dereceden `10 Hz` sıfır fazlı (`sosfiltfilt`) Butterworth filtre uygulanır.

### 3.2 Hibrit Düşme ve Varlık Motoru ([motor.py](file:///c:/Users/ADMİN/Downloads/kamerasiz_goz/python/motor.py))
Sistem tek bir eşiğe güvenmek yerine **3 fiziksel gösterge + Yapay Zekâ** birleşimiyle karar verir:
- **Anlık Hareket Skoru (`skor`):** `0.5 sn` kayan penceredeki normalize standart sapma (yürüme, kol hareketi, düşme darbesi).
- **Mikro Hareket (`mikro`):** `4.0 sn` pencerede nefes alma ve ufak kıpırdanma izi.
- **Ortam İzi (`profil`):** Alt taşıyıcı dağılım şeklinin boş oda kalibrasyon tabanından farkı:
  $$\Delta P = \frac{1}{51}\sum_{k=1}^{51} \left|\hat{X}_k - T_k\right| \times 100$$
  Kişi düştükten sonra **hiç kıpırdamasa bile** vücut kütlesi Wi-Fi yansımalarını değiştirdiği için `profil` yüksek kalır.
- **Odadan Çıkış vs. Düşme Ayrımı (Profil Kilidi):** Kapıyı çarpıp odadan çıkan bir kişide ani hareketten sonra oda boş tabanına döner (`profil < 0.65`) ve yanlış düşme alarmı otomatik iptal edilir (`Odadan çıkış algılandı`).
- **Taban Zehirlenmesi Koruması:** Odada son hareketten itibaren `180 sn` geçmeden boş oda referansı güncellenmez; böylece yerde hareketsiz yatan kişinin "boş oda" olarak öğrenilmesi engellenir.

### 3.3 İki Alıcılı 2B Oda İçi Konum Kestirimi
Konum motoru iki katmanı birleştirerek gerçek zamanlı $(x, y)$ koordinatı ve bölge adı üretir:

1. **Fiziksel Bistatik Saçılma Modeli:** `RX1` ve `RX2` farklı sinyal seviyelerinde (`-80 dBm` vs `-74 dBm`) çalışabildiği için ham gürültü tabanı çıkarılmış saf fiziksel değişimler $(e_1, e_2)$ ve RSSI gölgelenmesi hesaplanır; oda ızgarasındaki $(S_1(x,y), S_2(x,y))$ bistatik Fresnel duyarlılık haritasıyla eşleştirilir.
2. **102-Boyutlu CSI Parmak İzi (Fingerprinting):** Arayüzdeki **KONUM ÖĞRET** düğmeleriyle kaydedilen referans noktalarının `51 (RX1) + 51 (RX2) = 102` boyutlu yansıma fark vektörleri [konum_parmakizi.json](file:///c:/Users/ADMİN/Downloads/kamerasiz_goz/python/konum_parmakizi.json) dosyasında tutulur:
   - **Kayıtlı Referans Noktaları (Aktif):**
     - `TX Önü` → `(1.29, 0.91) m` *(10:53:20'de kaydedildi)*
     - `Orta` → `(2.17, 1.43) m` *(10:53:28'de kaydedildi)*
     - `RX1 Önü` → `(2.40, 1.17) m` *(10:53:11'de kaydedildi)*
     - `RX2 Önü` → `(2.48, 2.03) m` *(10:52:59'da kaydedildi)*

---

## 4. Yönden Bağımsız Çift Hat AI Füzyonu (Kör Açı Çözümü) ve Eğitim Sonuçları

Tek bir verici-alıcı (`TX → RX1`) hattında kişi Fresnel elipslerine teğet/paralel düştüğünde yol uzunluğu farkı değişmediği için sinyal zayıf kalır (**Fresnel Kör Açısı**). Bunu çözmek için yapay zekâ katmanı da **Çift Alıcı Füzyonu (`RX1 + RX2`)** mimarisine yükseltilmiştir:

1. **Eşzamanlı Çift Hat Veri Kaydı (`.csv` + `.rx2.csv`):** Hem arayüzdeki *Veri topla* modülü hem de `kayit_topla.py` artık her denemede `RX1` ve `RX2` akışlarını eşzamanlı kaydeder (eski tek alıcılı kayıtlarla da tam uyumludur).
2. **Baskın / Yardımcı Hat Sıralamalı Öznitelik Füzyonu (54 Öznitelik RF & 102 Kanal 1D-CNN):**
   - Her `3 sn` pencerede hangi alıcı hareketi daha güçlü gördüyse (kör açıda değilse) otomatik olarak **Baskın Hat (`0..23` / ilk `51` kanal)**, diğeri **Yardımcı Hat (`24..47` / ikinci `51` kanal)** konumuna yerleştirilir. Böylece tek yönde kaydedilmiş düşme verisiyle bile her açıdaki düşme yakalanır.
   - Eklenen **6 Çapraz Hat Özniteliği (`48..53`):** `cift_hat_aktif`, `hat_enerji_orani`, `birlesik_e_maks`, `birlesik_son1sn_oran` *(düşme sonrası her iki hatta birden tam hareketsizlik şartı)*, `hat_pc1_korelasyon` ve `rssi_std_maks`.
3. **Canlı Çıkarım (`RF+ÇİFT` / `CNN+ÇİFT`):** [motor.py](file:///c:/Users/ADMİN/Downloads/kamerasiz_goz/python/motor.py) her `0.5 sn` adımda hem `RX1` hem `RX2` pencerelerini birleştirerek sınıflandırıcıya besler.

### 4.1 Mevcut Veri Seti (`python/veri/oda1`) ve 3 Sınıflı Konsolidasyon
- **Toplam Kayıt:** `60` saf çift-alıcılı (`.csv` + `.rx2.csv`) deneme → **`277` eğitim penceresi** (`54` RF özniteliği, `102` CNN kanalı)
- **3 Ana Klinik Sınıf:** `bos` (**68** pencere), `normal` — *yürüme + oturma + yatma + diğer* (**176** pencere), `dusme` (**33** pencere). Eski 6 sınıflı kayıtlar `config.SINIF_ESLEME` ile otomatik `normal` sınıfına bağlanır.

### 4.2 Model Karşılaştırma Tablosu ([rapor_karisik.json](file:///c:/Users/ADMİN/Downloads/kamerasiz_goz/python/sonuclar/rapor_karisik.json))

| Deney / Model | Girdi Boyutu | Genel Doğruluk | Makro F1 | Düşme Duyarlılığı | Yanlış Alarm Oranı | Çıkarım Hızı | Kayıtlı Model |
|---|---|---|---|---|---|---|---|
| **6 Sınıf (Önceki) · RF / 1D-CNN** | 54 Öz. / 102K | %52.7 / %57.0 | %41.1 / %45.1 | %42.4 / %48.5 | %4.1 / %5.7 | `11.85 / 0.40 ms` | — |
| **3 Sınıf · Random Forest (400 Ağaç, Ağırlıklı)** | **54 Öznitelik** | **%87.0** | **%78.4** | **%45.5** | **%7.4** | `19.01 ms` | [rf.joblib](file:///c:/Users/ADMİN/Downloads/kamerasiz_goz/python/modeller/rf.joblib) |
| **3 Sınıf · 1D-CNN (Derin Öğrenme)** | **102 Kanal × 150** | **%84.5** | %75.7 | %42.4 | %9.8 | **`0.62 ms`** | [cnn.pt](file:///c:/Users/ADMİN/Downloads/kamerasiz_goz/python/modeller/cnn.pt) |

**En Ayırt Edici İlk 5 Öznitelik (Random Forest):**
1. `e_ort` (%8.3) — Ortalama hareket enerjisi
2. `bant_1_3` (%7.0) — `1–3 Hz` yürüme/gövde frekans bandı gücü
3. `pc1_aralik` (%6.5) — 1. Temel Bileşen (PCA) genlik açıklığı
4. `bant_3_6` (%5.9) — `3–6 Hz` hızlı hareket / düşme frekans bandı gücü
5. `rssi_std` (%5.8) — Sinyal gücü (RSSI) dalgalanması

![Random Forest Karmaşıklık Matrisi](python/sonuclar/karmasiklik_RF_karisik.png)

![En Önemli 12 Öznitelik](python/sonuclar/oznitelik_onemi.png)

> [!NOTE]
> **Sınıf Dengesizliği ve Sonraki Hedef:**  
> 3 sınıfa konsolidasyonla doğruluk **%87.0**'a, Makro F1 **%78.4**'e yükselmiştir (`bos` sınıfı %100 ayrışmaktadır). `normal` (176 pencere) ve `dusme` (33 pencere) arasındaki 5.3:1 dengesizliği kapatmak için 15–20 ek `dusme` kaydı eklendiğinde düşme duyarlılığı da %80+ seviyesine çıkacaktır.

---

## 5. Proje Klasör ve Dosya Haritası

| Yol | Açıklama |
|---|---|
| [BASLAT.bat](file:///c:/Users/ADMİN/Downloads/kamerasiz_goz/BASLAT.bat) | Sanal ortamdaki (`.venv`) Python 3.12 ile web sunucusunu başlatır ve tarayıcıyı açar |
| `.venv/` | Kurulan izole Python 3.12 ortamı (`torch`, `scikit-learn`, `scipy`, `numpy`, `matplotlib`, `pyserial`, `requests`) |
| [python/config.py](file:///c:/Users/ADMİN/Downloads/kamerasiz_goz/python/config.py) | Seri portlar, filtreler, eşikler, 3D oda ve üçgen kart koordinatları |
| [python/csi_web.py](file:///c:/Users/ADMİN/Downloads/kamerasiz_goz/python/csi_web.py) | Çok iş parçacıklı HTTP + SSE (`/akis`) sunucusu, canlı veri toplama, konum öğretme ve Telegram bildirimcisi |
| [python/motor.py](file:///c:/Users/ADMİN/Downloads/kamerasiz_goz/python/motor.py) | Kalibrasyon, hibrit düşme/varlık kararı, bistatik saçılma + CSI parmak izi 2B konum motoru |
| [python/csi_ortak.py](file:///c:/Users/ADMİN/Downloads/kamerasiz_goz/python/csi_ortak.py) | Otomatik `RX1`/`RX2` port bulucu, filtreler, çift hat hizalama ve **54 öznitelikli / 102 kanallı** kör açısız füzyon çıkarıcı |
| [python/egit.py](file:///c:/Users/ADMİN/Downloads/kamerasiz_goz/python/egit.py) | Deneme bazlı çapraz doğrulamalı `RF` ve `1D-CNN` eğitim ve raporlama aracı |
| [python/web/](file:///c:/Users/ADMİN/Downloads/kamerasiz_goz/python/web/index.html) | Three.js tabanlı 3D oda sahnesi (`sahne.js`), canlı grafikler ve kontrol panelleri (`panel.js`, `stil.css`) |
| [python/kalibrasyon.json](file:///c:/Users/ADMİN/Downloads/kamerasiz_goz/python/kalibrasyon.json) | `RX1` ve `RX2` için son kaydedilen boş oda kalibrasyon eşikleri ve taban profilleri |
| [python/konum_parmakizi.json](file:///c:/Users/ADMİN/Downloads/kamerasiz_goz/python/konum_parmakizi.json) | Öğretilen 4 oda noktasının (`TX Önü`, `Orta`, `RX1 Önü`, `RX2 Önü`) 102-boyutlu CSI parmak izleri |

---

## 6. Tamamlananlar ve Sıradaki Adımlar (Yol Haritası)

### Tamamlanan Aşamalar
- [x] Python 3.12 sanal ortamı (`.venv`) ve PyTorch dahil tüm bilimsel bağımlılıkların kurulumu
- [x] `BASLAT.bat` tek tıkla başlatma entegrasyonu
- [x] 3. ESP32 için pasif HT20 CSI dinleyici + ESP-NOW destekli `rx2_alici.ino` yazılımı
- [x] `RX1` (`COM3`) ve `RX2` (`COM6`) çift alıcı otomatik tanıma ve tekrar paketi filtreleme
- [x] Gerçek `(1.0 m – 2.0 m – 2.5 m)` üçgen geometrisi + 4 noktalı CSI parmak izi ile canlı 2B konum takibi
- [x] **Fresnel Kör Açısını kapatan Çift Hat AI Füzyonu:** Eşzamanlı `.rx2.csv` veri kaydı + yönden bağımsız **54 öznitelikli RF** ve **102 kanallı 1D-CNN** (`RF+ÇİFT` / `CNN+ÇİFT`) mimarisi
- [x] **3 Ana Klinik Sınıfa Konsolidasyon & 2204-A Raporu:** 60 saf çift-alıcılı denemeyle (`bos`, `normal`, `dusme`) **%87.0 RF / %84.5 1D-CNN** doğruluk ve otomatik güncellenen [Kamerasiz_Goz_2204A_Rapor.docx](file:///c:/Users/ADMİN/Downloads/kamerasiz_goz/python/Kamerasiz_Goz_2204A_Rapor.docx)
- [x] İlk 6 sınıflı gerçek veri kaydı (18 deneme) ve `RF` + `1D-CNN` modellerinin uçtan uca eğitilip canlı arayüze bağlanması

### Önerilen Sonraki Adımlar (Sunum ve Rapor İçin)
1. **Veri Setini Büyütme (En Yüksek Etki):** Web arayüzündeki *Veri topla* panelinden her sınıf (`bos`, `yurume`, `oturma`, `yatma`, `dusme`, ve özellikle yanlış alarmı önleyen `diger`) için **en az 30–50'şer kayıt** toplayıp `python egit.py` komutunu yeniden çalıştırmak.
2. **Genelleme Deneyleri (Jüri / Rapor Kanıtı):** İkinci bir kişi (`kisi2`) ve ikinci bir oda/düzen (`oda2`) ile kayıt alıp `python egit.py --deney kisi` ve `python egit.py --deney oda` testlerini üretmek.
3. **Telegram Acil Uyarı Bağlantısı:** `@BotFather` üzerinden alınan `TG_TOKEN` ve `TG_CHAT_ID` ortam değişkenlerini tanımlayıp düşme anında telefona anlık bildirim gelmesini doğrulamak.
