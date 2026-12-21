# Kamerasız Göz: Wi-Fi CSI ile Düşme ve Hareketsizlik Tespiti

İki ESP32 kart odadaki Wi-Fi sinyalini ölçer. Bilgisayardaki yapay zekâ bu sinyale bakıp düşme olup olmadığına karar verir. Düşme olursa Telegram ile aileye bildirim gönderir. Sistem kamera, bileklik ya da mikrofon kullanmaz.

```
BASLAT.bat                         ÇİFT TIKLA: sunucuyu başlatır ve arayüzü tarayıcıda açar (açıksa yalnızca tarayıcıyı açar)
firmware/tx_verici/tx_verici.ino   ESP32 #1: Wi-Fi ağı açar, saniyede 100 paket gönderir (powerbank'e takılır)
firmware/rx_alici/rx_alici.ino     ESP32 #2: CSI'ı ölçer ve USB ile bilgisayara yollar (bilgisayara bağlı kalır)
python/config.py                   TÜM ayarlar burada (COM portu, eşikler, sınıflar)
python/csi_web.py                  ANA ARAYÜZ: tarayıcıda 3D oda, durum, varlık, yapay zekâ (sunum için)
python/motor.py                    Kalibrasyon, PCA + Kalman, hareket / varlık / düşme kuralları
python/web/                        Arayüz: index.html, stil.css, sahne.js (3D oda), panel.js (grafikler, alarm); three.js yerel, internet gerekmez
python/csi_monitor.py              Eski matplotlib ekranı (yedek)
python/kayit_topla.py              Rehberli veri toplama (geri sayım ve otomatik dosya adı)
python/egit.py                     Random Forest ve 1D-CNN modellerini eğitir ve karşılaştırır, grafik çizer
python/canli_tespit.py             Canlı düşme ve hareketsizlik tespiti, Telegram bildirimi
python/sahte_veri.py               Donanım gelmeden yazılımı denemek için sentetik CSI üretir
python/csi_ortak.py, modeller.py   Ortak kodlar (filtreler, öznitelikler, model tanımları)
```

## 0. Kurulum (bilgisayar)
```bash
pip install -r requirements.txt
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

**`diger` sınıfını atlama.** Sahte veriyle yaptığımız testte bu sınıf yokken model "yürüyüp aniden durmayı" düşme sandı. Bu sınıf yanlış alarmı en çok azaltan sınıf.
Genellemeyi test edebilmek için en az **2 kişi** ve **2 oda** kullan. Bir de duvar arkası düzeni kaydet (`--oda duvar`).
**Güvenlik:** Düşmeleri her zaman kalın minder üstünde ve bir öğretmen yanındayken yap. Yaşlı bireylerle düşme kaydı **yapılmaz**. Katılımcılardan onam al ve isim yerine kod kullan.

## 4. Eğitim ve karşılaştırma
```bash
python egit.py                 # 5 katlı çapraz doğrulama; aynı denemeden gelen pencereler asla hem eğitimde hem testte olmaz
python egit.py --deney oda     # bir odada eğitip diğer odada test eder
python egit.py --deney kisi    # bir kişide eğitip diğer kişide test eder
```
Sonuçlar `sonuclar/` klasörüne yazılır: karmaşıklık matrisleri, öznitelik önemi grafiği ve `rapor_*.json`. Bu dosyada doğruluk, makro F1, **düşme duyarlılığı**, **yanlış alarm oranı** ve çıkarım süresi bulunur.

## 5. Canlı tespit ve Telegram
1. Telegram'da **@BotFather** ile bir bot oluştur ve token'ı al. Bota bir mesaj yaz. Sonra `https://api.telegram.org/bot<TOKEN>/getUpdates` adresini aç ve oradaki `chat.id` değerini not et.
2. Token'ı ve chat id'yi koda yazma. Ortam değişkeni olarak ver:
   - Windows PowerShell: `$env:TG_TOKEN="..."; $env:TG_CHAT_ID="..."`
   - Linux/Mac: `export TG_TOKEN=...; export TG_CHAT_ID=...`
3. `python canli_tespit.py --test-telegram` komutuyla bir deneme mesajı gönder. Mesaj geldiyse `python canli_tespit.py` (ya da `--model cnn`) ile canlı tespiti başlat.

Her olay gecikme süresiyle birlikte `olaylar.csv` dosyasına yazılır. Bu dosya gecikme testinin kanıtıdır.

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
