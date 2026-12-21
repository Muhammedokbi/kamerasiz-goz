/*
 * KAMERASIZ GÖZ - ESP32 #2: 1. ALICI (RX1)
 * =========================================
 * Görev: Vericinin ağına bağlanır, vericiden gelen her paketin CSI genliğini (64 alt taşıyıcı) ölçer
 * ve USB üzerinden bilgisayara gönderir. Ayrıca 2. alıcının (RX2) ESP-NOW ile kablosuz gönderdiği
 * ölçümleri de "CSI2," satırı olarak aynı USB'den aktarır (RX2'yi bilgisayara takmak gerekmez).
 *
 * Kart: klasik ESP32. Arduino IDE -> "ESP32 Dev Module". Çekirdek 2.0.x ve 3.x.
 * Seri port ekranı: 921600 baud (python/config.py BAUD ile aynı).
 *
 * Çıktı biçimi (python/csi_ortak.py satir_coz() bunu okur, 68 alan):
 *   CSI,<sira>,<zaman_us>,<rssi>,<g0>,...,<g63>
 *   CSI2,<sira>,<zaman_us>,<rssi>,<g0>,...,<g63>      (RX2'den ESP-NOW ile gelen)
 *   # DURUM hz=99.8 rx2_hz=98.1 tasma=0 rssi=-61 kanal=6   (5 sn'de bir; 90-100 Hz olmalı)
 * g0..g63 ESP32 LLTF tamponu sırasıyla (0..31, -32..-1) genliklerdir. Python yalnızca 2..26 ve
 * 38..63 aktif taşıyıcıları kullanır (ilk 4 bayt geçersiz, 0 ve 27..37 boş).
 *
 * Sağlamlık:
 *  - Kart üzerinde filtreleme (csi_filtre.h): sadece verici, sadece 802.11n, hatalı/sıfır CSI ve
 *    retry kopyaları atılır, kaçan paketler <sira> numarasında boşluk bırakılarak işaretlenir.
 *  - CSI geri çağrısı yalnızca kuyruğa yazar; yazdırma loop()'ta yapılır. Kuyruk taşarsa sayılır (tasma).
 *  - Döngü 5 sn takılırsa bekçi köpeği (watchdog) kartı yeniden başlatır.
 *  - Her satır tek seferde gönderilir (her sayı ayrı Serial.print yavaştı).
 *  - Bağlantı koparsa otomatik yeniden bağlanır; vericiye 2 sn'de bir "MERHABA" gönderir.
 */
#include <WiFi.h>
#include <WiFiUdp.h>
#include <esp_now.h>
#include <esp_arduino_version.h>
#include "esp_wifi.h"
#include "csi_filtre.h"

// ---------------- AYARLAR (üç kartta da aynı olmalı) ----------------
const char*    AP_SSID  = "CSI_GUARD_AP";
const char*    AP_SIFRE = "kamerasiz2204";
const uint16_t UDP_PORT = 5005;
const uint32_t SERI_HIZ = 921600;            // kart desteklemiyorsa 460800 (config.py BAUD da değişmeli)
const bool     ESPNOW_KOPRU = true;          // RX2 ölçümlerini kablosuz al ve aktar
const uint32_t PAKET_HZ = 100;               // tx_verici.ino ile aynı (kayıp paket tespiti için)
// --------------------------------------------------------------------

struct KopruPaketi {          // rx2_alici.ino ile birebir aynı olmalı
  char     imza[3];           // "KG2"
  uint32_t sira;
  uint32_t zaman;
  int8_t   rssi;
  uint8_t  g[64];
} __attribute__((packed));

QueueHandle_t kuyruk1, kuyruk2;
uint32_t tasma1 = 0, tasma2 = 0, sayac1 = 0, sayac2 = 0;
CsiFiltre filtre(PAKET_HZ);
bool wdtAcik = false;
WiFiUDP udp;
uint32_t sonMerhabaMs = 0, sonRaporMs = 0, kopukMs = 0;
static char satir[400];

// ------------------------------------------------------------ CSI
void csiGeriCagri(void* ctx, wifi_csi_info_t* bilgi) {
  Ornek o;
  if (!filtre.isle(bilgi, o)) return;
  if (xQueueSend(kuyruk1, &o, 0) != pdTRUE) tasma1++;
}

void csiBaslat() {
  wifi_csi_config_t ayar = {};
  ayar.lltf_en = true;            // sadece LLTF: 64 alt taşıyıcı = 128 bayt
  ayar.htltf_en = false;
  ayar.stbc_htltf2_en = false;
  ayar.ltf_merge_en = false;
  ayar.channel_filter_en = false;
  ayar.manu_scale = false;
  ayar.shift = 0;
  esp_wifi_set_csi_config(&ayar);
  esp_wifi_set_csi_rx_cb(&csiGeriCagri, NULL);
  esp_wifi_set_csi(true);
}

// ------------------------------------------------------------ ESP-NOW (RX2 köprüsü)
static void kopruIsle(const uint8_t* veri, int uzunluk) {
  if (uzunluk != (int)sizeof(KopruPaketi) || memcmp(veri, "KG2", 3) != 0) return;
  const KopruPaketi* p = (const KopruPaketi*)veri;
  Ornek o;
  o.sira = p->sira; o.zaman = p->zaman; o.rssi = p->rssi;
  memcpy(o.g, p->g, 64);
  if (xQueueSend(kuyruk2, &o, 0) != pdTRUE) tasma2++;
}
#if ESP_ARDUINO_VERSION_MAJOR >= 3
void espnowAl(const esp_now_recv_info_t* bilgi, const uint8_t* veri, int uzunluk) { kopruIsle(veri, uzunluk); }
#else
void espnowAl(const uint8_t* mac, const uint8_t* veri, int uzunluk) { kopruIsle(veri, uzunluk); }
#endif

// ------------------------------------------------------------ bağlantı
bool baglan(uint32_t zamanAsimiMs) {
  filtre.hazir = false;
  WiFi.begin(AP_SSID, AP_SIFRE);
  uint32_t t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < zamanAsimiMs) { delay(100); if (wdtAcik) feedLoopWDT(); }
  if (WiFi.status() != WL_CONNECTED) return false;
  memcpy(filtre.mac, WiFi.BSSID(), 6);
  filtre.sifirla();
  filtre.hazir = true;
  Serial.printf("# BAGLANDI verici=%s kanal=%d ip=%s\n", WiFi.BSSIDstr().c_str(), WiFi.channel(),
                WiFi.localIP().toString().c_str());
  return true;
}

void yazdir(const char* onEk, const Ornek& o) {
  int n = snprintf(satir, sizeof(satir), "%s,%u,%u,%d", onEk, o.sira, o.zaman, o.rssi);
  for (int k = 0; k < 64 && n < (int)sizeof(satir) - 6; k++) n += snprintf(satir + n, sizeof(satir) - n, ",%u", o.g[k]);
  satir[n++] = '\n';
  Serial.write((const uint8_t*)satir, n);
}

void setup() {
  Serial.setTxBufferSize(8192);
  Serial.begin(SERI_HIZ);
  delay(300);
  kuyruk1 = xQueueCreate(64, sizeof(Ornek));
  kuyruk2 = xQueueCreate(64, sizeof(Ornek));
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  WiFi.setAutoReconnect(true);
  Serial.println("# RX1 baslatiliyor, vericiye baglaniliyor...");
  while (!baglan(10000)) Serial.println("# Verici bulunamadi (acik mi, ayni SSID/sifre mi?). Tekrar deneniyor...");
  esp_wifi_set_ps(WIFI_PS_NONE);
  csiBaslat();
  if (ESPNOW_KOPRU) {
    if (esp_now_init() == ESP_OK) {
      esp_now_register_recv_cb(espnowAl);
      Serial.println("# ESP-NOW kopru hazir (RX2 olcumleri CSI2 satiri olarak aktarilir)");
    } else {
      Serial.println("# UYARI: ESP-NOW baslatilamadi, RX2 kablosuz kopru kapali");
    }
  }
  udp.begin(UDP_PORT);
  enableLoopWDT();                                   // loop() 5 sn takılırsa kart yeniden başlar
  wdtAcik = true;
  sonRaporMs = millis();
}

void loop() {
  Ornek o;
  int yazilan = 0;
  while (yazilan < 16 && xQueueReceive(kuyruk1, &o, 0) == pdTRUE) { yazdir("CSI", o); sayac1++; yazilan++; }
  while (yazilan < 32 && xQueueReceive(kuyruk2, &o, 0) == pdTRUE) { yazdir("CSI2", o); sayac2++; yazilan++; }

  uint32_t simdi = millis();
  if (WiFi.status() == WL_CONNECTED) {
    kopukMs = 0;
    if (simdi - sonMerhabaMs >= 2000) {              // vericiye "buradayım" (hedef IP'yi öğrensin)
      sonMerhabaMs = simdi;
      udp.beginPacket(WiFi.gatewayIP(), UDP_PORT);
      udp.write((const uint8_t*)"MERHABA", 7);
      udp.endPacket();
    }
  } else {
    filtre.hazir = false;
    if (kopukMs == 0) kopukMs = simdi;
    if (simdi - kopukMs > 3000) {
      Serial.println("# Baglanti koptu, yeniden baglaniliyor...");
      WiFi.disconnect();
      baglan(8000);
      kopukMs = 0;
    }
  }

  if (simdi - sonRaporMs >= 5000) {
    float sure = (simdi - sonRaporMs) / 1000.0f;
    sonRaporMs = simdi;
    CsiIstatistik& i = filtre.ist;
    uint32_t beklenen = i.kabul + i.kayip;
    Serial.printf("# DURUM hz=%.1f rx2_hz=%.1f kayip=%.1f%% tekrar=%u hatali=%u yabanci=%u eski_tip=%u tasma=%u tasma2=%u "
                  "rssi=%d gurultu=%d kanal=%d bellek=%u calisma=%lus\n",
                  sayac1 / sure, sayac2 / sure, beklenen ? 100.0f * i.kayip / beklenen : 0.0f, i.tekrar, i.hatali,
                  i.yabanci, i.eski_tip, tasma1, tasma2, WiFi.RSSI(), i.gurultu_tabani, WiFi.channel(),
                  ESP.getFreeHeap(), millis() / 1000);
    sayac1 = 0; sayac2 = 0;
    i = CsiIstatistik{};
  }
  if (!yazilan) delay(1);
}
