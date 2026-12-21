# ESP32 kart kodları

| Kart | Dosya | Bağlantı | Seri hız |
|---|---|---|---|
| ESP32 #1 Verici (TX) | `tx_verici/tx_verici.ino` | Powerbank / USB şarj | 115200 |
| ESP32 #2 1. alıcı (RX1) | `rx_alici/rx_alici.ino` | Bilgisayar USB | 921600 |
| ESP32 #3 2. alıcı (RX2) | `rx2_alici/rx2_alici.ino` | Bilgisayar USB **ya da** powerbank (ölçümler ESP-NOW ile RX1 üzerinden gelir) | 921600 |

Arduino IDE: Boards Manager → "esp32 by Espressif" (3.x önerilir; 3.3.12 ile hatasız derlendiği doğrulandı). Kart: **ESP32 Dev Module**. Sadece klasik ESP32 (S3/C3/C6 değil).

Yükleme sırası: önce TX (seri ekranda `VERICI HAZIR`), sonra RX1 (`# BAGLANDI ...`, ardından `CSI,...` satırları ve 5 sn'de bir `# DURUM hz=...` 90-100 arası olmalı), en son RX2 (`# RX2 verici bulundu ...`).

Üç dosyanın en üstündeki AYARLAR bölümü aynı olmalı (`AP_SSID`, `AP_SIFRE`, kanal). Kanal yalnızca vericide seçilir; RX1 bağlanırken, RX2 ağı tarayarak kanalı kendisi bulur.

Çıktı biçimi (python/csi_ortak.py ile uyumlu, 68 alan):
```
CSI,<sira>,<zaman_us>,<rssi>,<g0>,...,<g63>     RX1 ölçümü
CSI2,<sira>,<zaman_us>,<rssi>,<g0>,...,<g63>    RX2 ölçümü (RX2 USB'sinden ya da RX1 üzerinden ESP-NOW ile)
# ...                                          durum satırları (python bunları ekrana yazar, veriye karıştırmaz)
```
`zaman_us` kartın kendi mikro saniye sayacıdır (yaklaşık 71 dakikada bir başa döner; python bunu dikkate alır).

## Kart üzerindeki filtreleme (`csi_filtre.h`)
RX1 ve RX2 her CSI ölçümünü bilgisayara göndermeden önce süzer (dosya iki klasörde birebir aynı tutulmalı):

| Süzgeç | Ne atılır | Durum satırındaki sayaç |
|---|---|---|
| Kaynak | Vericiden gelmeyen her paket (komşu modem, telefon) | `yabanci` |
| Çerçeve tipi | 802.11n olmayan çerçeveler (beacon vb.) | `eski_tip` |
| Hata | Alıcının hatalı işaretlediği, kısa ya da tamamen sıfır CSI | `hatali` |
| Tekrar | 802.11 retry kopyaları (çekirdek 3.x: çerçeve sıra numarası; 2.x: < 6.5 ms) | `tekrar` |
| Kayıp tespiti | Atılmaz; kaçan paket kadar `<sira>` numarası atlanır, python bu boşluğu ara değerle doldurur | `kayip=%` |
| Hampel (isteğe bağlı) | Alt taşıyıcı başına 5 örneklik medyan + 3 MAD dışındaki anlık sıçramalar | — |

Hampel varsayılan **kapalı**: model ham genlikle eğitildi ve python zaten AGC düzeltmesi + 4. derece Butterworth uyguluyor. Açmak için `csi_filtre.h` içinde `#define CSI_HAMPEL 1` yap ve yeni kayıtla modeli yeniden eğit.

Ayrıca üç kartta da `loop()` 5 sn takılırsa watchdog kartı yeniden başlatır; durum satırları boş bellek ve çalışma süresini de gösterir.

Örnek RX1 durum satırı:
```
# DURUM hz=99.8 rx2_hz=98.9 kayip=0.2% tekrar=0 hatali=0 yabanci=37 eski_tip=49 tasma=0 tasma2=0 rssi=-61 gurultu=-95 kanal=6 bellek=201344 calisma=320s
```
`hz` 90-100 arası, `kayip` %2'nin altı, `tasma` 0 olmalı. `tasma` artıyorsa seri hız yetmiyordur (kabloyu değiştir ya da ESPNOW_KOPRU'yu kapat).
