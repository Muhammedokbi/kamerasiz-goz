/*
 * KAMERASIZ GÖZ - ESP32 #1: VERİCİ (TX)
 * ======================================
 * Görev: Kendi kapalı Wi-Fi ağını açar ve 1. alıcıya (RX1) saniyede PAKET_HZ adet küçük UDP paketi
 * gönderir. Alıcılar bu paketlerin CSI'ını (kanal durum bilgisi) ölçer. Powerbank'e takılı çalışabilir.
 *
 * Kart: klasik ESP32 (ESP32-WROOM / DevKit V1). Arduino IDE -> "ESP32 Dev Module".
 * Çekirdek: "esp32 by Espressif" 2.0.x ve 3.x ile derlenir.
 * Seri port ekranı: 115200 baud. Açılışta "VERICI HAZIR" yazmalı, 5 sn'de bir "# VERICI ..." durumu gelir.
 *
 * Neden böyle:
 *  - Sabit 802.11n MCS0 hızı + HT20: her paket aynı modülasyonla gider, CSI karşılaştırılabilir olur.
 *  - micros() ile zamanlama: delay() kullanılınca gerçek hız 50 Hz'in altına düşüyordu.
 *  - Uyku kapalı: güç tasarrufu modu paket kaçırtıyordu.
 *  - Paketler RX1'e TEK HEDEFLİ (unicast) gönderilir: yayın (broadcast) paketleri eski 802.11b/g
 *    hızında gider ve HT CSI üretmez. RX1 açılınca "MERHABA" yollar, verici hedefi buradan öğrenir.
 *  - En fazla 1 istemci: RX2 ağa bağlanmaz, pasif dinler (rx2_alici.ino).
 *  - Gönderim zamanlayıcısı geride kalırsa toparlanır (patlama yapmaz); döngü takılırsa watchdog yeniden başlatır.
 */
#include <WiFi.h>
#include <WiFiUdp.h>
#include "esp_wifi.h"

// ---------------- AYARLAR (üç kartta da aynı olmalı) ----------------
const char*    AP_SSID  = "CSI_GUARD_AP";
const char*    AP_SIFRE = "kamerasiz2204";   // en az 8 karakter; kapalı ağ, internete bağlı değil
const int      KANAL    = 6;                 // 1, 6 ya da 11 dene (komşu modemlerden en boş olanı)
const int      PAKET_HZ = 100;               // config.py FS ile aynı olmalı
const uint16_t UDP_PORT = 5005;
// --------------------------------------------------------------------

WiFiUDP udp;
IPAddress hedef(192, 168, 4, 2);     // RX1 "MERHABA" gönderince güncellenir
bool hedefVar = false;
uint32_t sira = 0, gonderilen = 0, hatali = 0;
uint32_t sonrakiUs = 0, sonRaporMs = 0, sonMerhabaMs = 0;
const uint32_t ARALIK_US = 1000000UL / PAKET_HZ;

void setup() {
  Serial.begin(115200);
  delay(300);
  WiFi.mode(WIFI_AP);
  WiFi.setSleep(false);
  esp_wifi_set_protocol(WIFI_IF_AP, WIFI_PROTOCOL_11B | WIFI_PROTOCOL_11G | WIFI_PROTOCOL_11N);
  if (!WiFi.softAP(AP_SSID, AP_SIFRE, KANAL, 0, 1)) {
    Serial.println("HATA: Wi-Fi erisim noktasi acilamadi, yeniden baslatiliyor...");
    delay(2000);
    ESP.restart();
  }
  esp_wifi_set_bandwidth(WIFI_IF_AP, WIFI_BW_HT20);
  esp_wifi_set_ps(WIFI_PS_NONE);
  esp_err_t e = esp_wifi_config_80211_tx_rate(WIFI_IF_AP, WIFI_PHY_RATE_MCS0_LGI);
  udp.begin(UDP_PORT);
  enableLoopWDT();                                   // loop() 5 sn takılırsa kart yeniden başlar
  Serial.printf("VERICI HAZIR ssid=%s kanal=%d mac=%s hiz=%d Hz mcs0=%s\n", AP_SSID, KANAL,
                WiFi.softAPmacAddress().c_str(), PAKET_HZ, e == ESP_OK ? "evet" : "HAYIR");
  sonrakiUs = micros();
}

void loop() {
  // RX1'den gelen "MERHABA": hedef adresi öğren (RX1 yeniden bağlanınca IP değişebilir)
  int n = udp.parsePacket();
  if (n > 0) {
    char tampon[16];
    udp.read(tampon, sizeof(tampon));
    if (!hedefVar || udp.remoteIP() != hedef) {
      Serial.printf("# VERICI hedef=%s\n", udp.remoteIP().toString().c_str());
    }
    hedef = udp.remoteIP();
    hedefVar = true;
    sonMerhabaMs = millis();
  }
  if (WiFi.softAPgetStationNum() == 0 || millis() - sonMerhabaMs > 10000) {
    hedefVar = false;   // istemci yok ya da 10 sn'dir ses yok: boşuna gönderme
  }

  uint32_t simdi = micros();
  if ((int32_t)(simdi - sonrakiUs) >= 0) {
    sonrakiUs += ARALIK_US;
    if ((int32_t)(simdi - sonrakiUs) > (int32_t)(10 * ARALIK_US)) sonrakiUs = simdi + ARALIK_US;  // çok geride kaldıysa toparla
    if (hedefVar) {
      uint8_t paket[12];
      memcpy(paket, "KG", 2);
      memcpy(paket + 2, &sira, 4);
      memcpy(paket + 6, &simdi, 4);
      paket[10] = paket[11] = 0;
      udp.beginPacket(hedef, UDP_PORT);
      udp.write(paket, sizeof(paket));
      if (udp.endPacket()) gonderilen++; else hatali++;
      sira++;
    }
  }

  if (millis() - sonRaporMs >= 5000) {
    float sure = (millis() - sonRaporMs) / 1000.0f;
    sonRaporMs = millis();
    Serial.printf("# VERICI istemci=%d hedef=%s hz=%.1f hata=%u bellek=%u calisma=%lus\n", WiFi.softAPgetStationNum(),
                  hedefVar ? hedef.toString().c_str() : "yok", gonderilen / sure, hatali, ESP.getFreeHeap(), millis() / 1000);
    gonderilen = hatali = 0;
  }
}
