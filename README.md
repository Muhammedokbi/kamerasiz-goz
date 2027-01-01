# Kamerasız Göz: Wi-Fi CSI ile Düşme ve Hareketsizlik Tespiti

İki ESP32 kart odadaki Wi-Fi sinyalini ölçer. Bilgisayardaki yapay zekâ bu sinyale bakıp düşme olup olmadığına karar verir. Düşme olursa Telegram ile aileye bildirim gönderir. Sistem kamera, bileklik ya da mikrofon kullanmaz.

## Hızlı başlangıç (Windows, kurulum gerektirmez)
1. [Releases](../../releases) sayfasından **KamerasizGoz.exe** dosyasını indir.
2. Çift tıkla. Alıcı ESP32 USB'ye takılıysa otomatik bulunur; takılı değilse program **demo moduyla** (sahte veri) açılır.
3. Tarayıcıda `http://127.0.0.1:8765/` arayüzü kendiliğinden açılır. Kapatmak için siyah pencerede `Ctrl+C`.

Ayarları değiştirmek için exe'nin yanına `ayarlar.json` koy (örnek: `paketleme/ayarlar.ornek.json`):
```json
{"COM_PORT": "COM4", "COM_PORT_2": "otomatik", "INAKTIVITE_DK": 30}
```
Kalibrasyon, kayıtlar (`veri/`), olay günlüğü ve konum öğretme dosyaları exe'nin bulunduğu klasöre yazılır.

## Dosyalar
```
BASLAT.bat                         ÇİFT TIKLA: Python ile sunucuyu başlatır ve arayüzü açar (geliştirme için)
derle.bat                          Testleri çalıştırır ve dist\KamerasizGoz.exe dosyasını derler
paketleme/                         PyInstaller tarifi, simge, sürüm bilgisi, örnek ayarlar.json
firmware/                          ESP32 kodları: tx_verici, rx_alici (RX1 + ESP-NOW köprüsü), rx2_alici (pasif dinleyici)
python/config.py                   TÜM ayarlar burada (COM portu, eşikler, sınıflar); exe'de ayarlar.json ile değişir
python/kamerasiz_goz.py            Exe giriş noktası (kart yoksa demo moduna geçer)
python/csi_web.py                  ANA ARAYÜZ: tarayıcıda 3D oda, durum, varlık, yapay zekâ, veri toplama
python/motor.py                    Kalibrasyon, hibrit düşme / varlık kararı, 2B konum
python/web/                        Arayüz: index.html, stil.css, sahne.js (3D oda), panel.js; three.js yerel, internet gerekmez
python/kayit_topla.py              Rehberli veri toplama (komut satırı)
python/veri_denetle.py             VERİ KALİTE DENETİMİ: paket hızı, kayıp, RSSI, şüpheli etiket, manifest, karantina
python/veri_raporu.py              DETAYLI VERİ RAPORU: rapor/VERI_RAPORU.md + 14 şekil
python/egit.py                     Random Forest ve 1D-CNN eğitimi, veri artırma, otomatik düşme eşiği
python/canli_tespit.py             Komut satırından canlı tespit + Telegram
python/sahte_veri.py               Donanım gelmeden yazılımı denemek için sentetik CSI üretir
python/csi_ortak.py, modeller.py   Ortak kodlar (okuma, filtreler, öznitelikler, model tanımları)
python/tests/                      Otomatik testler (python -m pytest python/tests)
rapor/VERI_RAPORU.md               Veri setinin ayrıntılı analizi
eskiveri/                          İlk tek alıcılı 18 kayıt (arşiv; eğitime alınmaz, nedeni raporda)
```

## Veri raporu ve veri kalitesi
```bash
cd python
python veri_denetle.py             # her kaydı denetler, veri/manifest.csv yazar
python veri_denetle.py --karantina # bozuk kayıtları veri/_karantina/ klasörüne taşır (silmez, eğitime girmez)
python veri_raporu.py              # rapor/VERI_RAPORU.md (yaklaşık 3-4 dk)
```
Rapor özeti: 60 deneme, kayıt kalitesi çok iyi (≈99.6 Hz, %0 kayıp); asıl darboğaz düşme sınıfının küçüklüğü (10 deneme) ve tek kişi / tek oda olması. Ayrıntılar [rapor/VERI_RAPORU.md](rapor/VERI_RAPORU.md) dosyasında.

## 0. Kurulum (bilgisayar, kaynak koddan)
```bash
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m pytest -q python/tests     # 23 test geçmeli
```
**Arduino IDE:** Boards Manager'dan "esp32 by Espressif" paketini kur (2.0.x ya da 3.x). Kart olarak **ESP32 Dev Module** seç.
**Kartlar:** İkisi de **klasik ESP32** olmalı (ESP32-WROOM / DevKit V1). ESP8266 ile çalışmaz. ESP32-S3, C3 ve C6 kartlarda CSI düzeni farklıdır.

## 1. Donanım gelmeden önce (bugün yapabilirsin)
```bash
cd python
python csi_monitor.py --sahte          # sahte sinyalle canlı ekran
python sahte_veri.py --adet 30         # sahte veri seti üretir
python egit.py --klasor veri/sahte     # modelleri eğitir
python canli_tespit.py --sahte         # sahte senaryoda düşme tespiti
```
> Sahte veriyle çıkan doğruluk **gerçek sonuç değildir**. Bu adım yalnızca kodun çalıştığını gösterir. Raporda sadece ESP32 ile topladığın gerçek verinin sonuçlarını kullan. Gerçek veriye geçmeden önce `veri/sahte`, `modeller` ve `sonuclar` klasörlerini sil.

## 2. İlk donanım testi
1. `tx_verici.ino` kodunu 1. karta yükle. Seri port ekranında (115200 baud) "VERICI HAZIR" yazısını görmelisin.
2. `rx_alici.ino` kodunu 2. karta yükle. Seri port ekranını **921600** baud yap. Ekranda `CSI,...` satırları akmalı. Ayrıca 5 saniyede bir `# DURUM hz=...` satırı gelir ve bu değer **90 ile 100** arasında olmalı.
3. Seri port ekranını **kapat**. `config.py` içindeki `COM_PORT` ayarını düzelt, sonra `python csi_monitor.py` komutunu çalıştır.
4. Kartları yerden 80–100 cm yükseğe koy. Aralarında 2,5–4 m olsun ve birbirlerine baksınlar. Sonra şunları dene:
   - Boş oda: 3. grafik yere yakın düz bir çizgi olmalı.
   - Aradan yürü: 3. grafikte dalgalanma görmelisin.
   - Mindere düş: 3. grafikte keskin bir tepe, ardından düz bir çizgi görmelisin.

Paket hızı (Hz) düşükse sırayla şunları dene: başka bir Wi-Fi kanalı seç (1, 6 ya da 11), kartları birbirine yaklaştır, kaliteli bir USB kablosu kullan. Kartın 921600 baud hızını desteklemiyorsa iki tarafta da hızı 460800 yap.

## 3. Veri toplama (asıl araştırma)
```bash
python kayit_topla.py --sinif bos    --kisi yok --oda sinif1 --adet 30
python kayit_topla.py --sinif dusme  --kisi ali --oda sinif1 --adet 30
...
```
| Sınıf | Ne yapılacak | Hedef |
|---|---|---|
| bos | Odada kimse yok | 100+ |
| yurume | Kartların arasında ve çevresinde yürüme | 100+ |
| oturma | Ayaktan sandalyeye oturma | 100+ |
| yatma | Ayaktan yatağa ya da yere yavaşça uzanma | 100+ |
| dusme | Ayaktan **mindere** düşüp hareketsiz kalma (öne, yana ve geriye) | 100+ |
| diger | **Zor negatifler:** yürüyüp aniden durma, eğilip yerden bir şey alma, sandalyeye hızlı çökme | 100+ |

Model 3 sınıfla çalışır (`bos`, `normal`, `dusme`); `yurume`, `oturma`, `yatma`, `diger` kayıtları eğitimde otomatik `normal` sınıfına bağlanır. Yine de **alt sınıfla kaydetmek önerilir**: bilgi kaybolmaz ve veri raporunda alt sınıf dağılımı görünür. Hareketi BAŞLA sesinden 1-2 sn sonra, kaydın ortasında yap (raporda: tepesi kaydın kenarına düşen olaylar daha az pencere üretiyor).

**`diger` sınıfını atlama.** Sahte veriyle yaptığımız testte bu sınıf yokken model "yürüyüp aniden durmayı" düşme sandı. Bu sınıf yanlış alarmı en çok azaltan sınıf.
Genellemeyi test edebilmek için en az **2 kişi** ve **2 oda** kullan. Bir de duvar arkası düzeni kaydet (`--oda duvar`).
**Güvenlik:** Düşmeleri her zaman kalın minder üstünde ve bir öğretmen yanındayken yap. Yaşlı bireylerle düşme kaydı **yapılmaz**. Katılımcılardan onam al ve isim yerine kod kullan.

## 4. Eğitim ve karşılaştırma
```bash
python egit.py                 # 5 katlı çapraz doğrulama; aynı denemeden gelen pencereler asla hem eğitimde hem testte olmaz
python egit.py --deney oda     # bir odada eğitip diğer odada test eder
python egit.py --deney kisi    # bir kişide eğitip diğer kişide test eder
```
Sonuçlar `sonuclar/` klasörüne yazılır: karmaşıklık matrisleri, öznitelik önemi grafiği, **eşik eğrisi** ve `rapor_*.json`. Bu dosyada doğruluk, makro F1, **düşme duyarlılığı**, **yanlış alarm oranı**, düşme AUC'si ve çıkarım süresi bulunur.

- **Veri artırma:** eğitimde olay pencereleri daha sık kaydırılarak çıkarılır (`config.EGITIM_OLAY_KAYDIRMALARI`); test her zaman standart pencerelerle yapılır. Kapatmak için `--artirma-yok`.
- **Otomatik düşme eşiği:** çapraz doğrulamada yanlış alarmı `HEDEF_YANLIS_ALARM` (%10) altında tutan en yüksek duyarlılıklı eşik seçilir ve modelle birlikte kaydedilir; canlı tespit bu eşiği kullanır. Elle vermek için `ayarlar.json` içine `DUSME_OLASILIK_ESIGI`.
- Model dosyası, hangi alt taşıyıcı ve öznitelik ayarıyla eğitildiğini saklar; ayarlar değişirse canlı tespit uyarır.

## 5. Canlı tespit ve Telegram
1. Telegram'da **@BotFather** ile bir bot oluştur ve token'ı al. Bota bir mesaj yaz. Sonra `https://api.telegram.org/bot<TOKEN>/getUpdates` adresini aç ve oradaki `chat.id` değerini not et.
2. Token'ı ve chat id'yi koda yazma. Ortam değişkeni olarak ver:
   - Windows PowerShell: `$env:TG_TOKEN="..."; $env:TG_CHAT_ID="..."`
   - Linux/Mac: `export TG_TOKEN=...; export TG_CHAT_ID=...`
3. `python canli_tespit.py --test-telegram` komutuyla bir deneme mesajı gönder. Mesaj geldiyse `python canli_tespit.py` (ya da `--model cnn`) ile canlı tespiti başlat.

Her olay gecikme süresiyle birlikte `olaylar.csv` dosyasına yazılır. Bu dosya gecikme testinin kanıtıdır.

## 6. Exe derleme
```bash
derle.bat          # testler + PyInstaller -> dist\KamerasizGoz.exe (tek dosya, ~60 MB)
```
Exe Random Forest modeliyle çalışır (PyTorch boyutu ~1 GB artırdığı için pakete alınmadı; `--model cnn` seçilirse otomatik RF'ye düşer). Yeniden eğitilmiş bir modeli exe'ye derlemeden kullanmak için exe'nin yanına `modeller/rf.joblib` koymak yeterli.

## 7. Bu sürümde yapılan güçlendirmeler (v1.0.0)
| Alan | Değişiklik |
|---|---|
| Sağlamlık | Bozuk / boş CSV, tekrar eden ya da geriye giden sıra numarası, dev paket boşluğu eğitimi çökertmiyor; USB kablosu çıkıp takılınca arayüz kapanmadan yeniden bağlanıyor |
| Güvenlik | Web sunucusunda `../` ile klasör dışı dosya okuma engellendi; istek gövdesi sınırlandı; ağa açmak için açık `--host` gerekir |
| Kullanım | Tek dosya exe, kart yoksa demo modu, port doluysa sıradaki port, `ayarlar.json` / `KG_*` ortam değişkenleri, `/saglik` ucu |
| Bildirim | Aynı alarm türü `BILDIRIM_BEKLEME_SN` içinde tekrar Telegram'a gönderilmiyor |
| Model | Dengeli Random Forest, veri artırma, öğrenilen düşme eşiği, AUC ve sınıf bazlı F1, model–ayar uyumluluk kontrolü |
| Veri | Kalite denetimi + manifest (SHA-256), karantina, alt sınıf etiketleri, eski kayıtların uyumluluk analizi |
| Hata düzeltmeleri | `sahte_veri.py` 3 sınıflı düzende çöküyordu; `kayit_topla.py` README'deki alt sınıfları kabul etmiyordu; kalibrasyon/konum dosyaları yarım yazılabiliyordu (artık atomik) |
| Test | `python/tests/` altında 23 otomatik test |

## PDF'teki koda göre yapılan düzeltmeler
| # | Sorun | Düzeltme |
|---|---|---|
| 1 | Aktif alt taşıyıcı indeksleri yanlıştı (`6..31, 33..58`). ESP32 LLTF tamponunda sıra 0..31, −32..−1'dir. Bu yüzden 5 boş taşıyıcı veriye karışıyor, 5 dolu taşıyıcı atılıyordu. | `2..26, 38..63` (gerçek kartta 1. taşıyıcının da sabit olduğu ölçüldü: CSI tamponunun ilk 4 baytı geçersiz) |
| 2 | Komşu modemlerden gelen paketlerin CSI'ı da veriye karışıyordu. | Sadece vericinin MAC adresinden gelen paketler kabul edilir. |
| 3 | `esp_wifi_set_csi_enable()` diye bir fonksiyon yok, kod derlenmezdi. | `esp_wifi_set_csi(true)` |
| 4 | Wi-Fi uyku modu açıktı ve paket kaçırılıyordu. | Her iki kartta `WiFi.setSleep(false)` |
| 5 | Vericide `delay(20)` kullanılıyordu, bu yüzden gerçek hız 50 Hz'in altına düşüyordu. | `micros()` ile tam 100 Hz zamanlama, sabit 802.11n MCS0 hızı, HT20 bant genişliği |
| 6 | Callback meşgulken gelen paketler sessizce atılıyordu. | FreeRTOS kuyruğu, taşma ve paket hızı raporu |
| 7 | Her sayı ayrı `Serial.print` ile gönderiliyordu, bu yavaştı. | Satır tek seferde gönderilir. Satırda sıra numarası ve zaman damgası da var, böylece kayıp paket tespit edilip doldurulabiliyor. |
| 8 | Filtre gerçek bir Hampel filtresi değildi, sadece medyandı. | Gerçek Hampel filtresi ve 4. derece Butterworth alçak geçiren filtre |
| 9 | Bağlantı koparsa sistem duruyordu. | Otomatik yeniden bağlanma |
| 10 | Wi-Fi şifresi ve Telegram token'ı kodun içindeydi. | Token ortam değişkeninden okunur |

## Lisans ve izin

Telif hakkı (c) 2027 Muhammed Okbi. Bu proje [Muhammed Okbi Lisansı 1.0](LICENSE) ile paylaşılır.

- **Kişisel kullanım:** ticari olmayan, kendi başına kullanım serbesttir.
- **Okul, üniversite, araştırma ve kurumlar:** ya Muhammed Okbi adı görünür biçimde yazılır ya da önceden yazılı izin alınır.
- **Paylaşma:** değiştirilmiş olsa bile her kopyada lisans ve şu satır kalır:
  `Copyright (c) 2027 Muhammed Okbi (https://github.com/Muhammedokbi)`
- **Ticari kullanım:** para kazanmak için veya şirkette kullanmadan önce yazılı izin şarttır.
- **İzin için iletişim:** [https://muhammedokbi.github.io/profile/](https://muhammedokbi.github.io/profile/)
- Başkalarına ait kütüphane, model, görsel ve yazı tipleri bu lisansa girmez, kendi lisanslarında kalır. Başkasına ait olan: `python/web/three.min.js` (Three.js, MIT).

**English:** Personal noncommercial use is free. Schools, universities, researchers and institutions must either visibly credit Muhammed Okbi or get prior written permission. Shared copies must keep the license and the copyright line above. Commercial use needs prior written permission: [contact](https://muhammedokbi.github.io/profile/). Third-party parts keep their own licenses.
