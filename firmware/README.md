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
