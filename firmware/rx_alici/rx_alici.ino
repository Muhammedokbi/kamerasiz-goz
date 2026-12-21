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
 *
 * SERİ WİFİ TERMİNAL (telefondan izleme ve test):
 *  RX1 kendi küçük erişim noktasını da açar (verici ile aynı kanalda). Telefonda:
 *   1. Wi-Fi'dan "KG_TERMINAL" ağına bağlan (şifre aşağıda TERMINAL_SIFRE).
 *   2. "Serial WiFi Terminal" uygulamasında TCP bağlantısı ekle: 192.168.5.1, port 23, bağlan.
 *   3. Komut gönder:
 *        1 -> "BOŞ ODA" gösterir (test)
 *        2 -> "BİRİ VAR" gösterir (test)
 *        3 -> "DÜŞME VAR!" gösterir (test)
 *        4 -> NORMAL: kart, kendi ölçtüğü CSI verisine göre BOŞ ODA / BİRİ VAR kararını verir
 *        k -> oda boşken yeniden kalibre et (15 sn odadan çık)     ? -> yardım
 *  Normal modda karar basit bir hareket ölçüsüdür (alt taşıyıcı genliklerinin paketten pakete değişimi).
 *  Kımıldamadan yatan/oturan kişi "BOŞ ODA" görünebilir. Asıl düşme tespiti bilgisayardaki modeldir.
 *  Terminal mesajları USB'ye de "# TERMINAL ..." satırı olarak yazılır (Python bu satırları yok sayar).
 */
#include <WiFi.h>
#include <WiFiUdp.h>
#include <WiFiServer.h>
#include <WiFiClient.h>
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
// Seri WiFi Terminal (telefon) ayarları
const bool     TERMINAL_ACIK   = true;
const char*    TERMINAL_SSID   = "KG_TERMINAL";
const char*    TERMINAL_SIFRE  = "kamerasiz2204";    // en az 8 karakter
const uint16_t TERMINAL_PORT   = 23;
const float    KALIBRASYON_SN  = 15.0f;     // açılışta / 'k' komutunda boş oda tabanını öğrenme süresi
const float    VAR_ESIK        = 1.8f;      // hareket >= taban x 1.8, 2 sn sürerse "BİRİ VAR"
const float    YOK_ESIK        = 1.3f;      // hareket <  taban x 1.3, 8 sn sürerse "BOŞ ODA"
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

// ------------------------------------------------------------ Seri WiFi Terminal
void termYaz(const char* metin);
enum TermMod : uint8_t { MOD_NORMAL = 4, MOD_BOS = 1, MOD_VAR = 2, MOD_DUSME = 3 };
WiFiServer sunucu(TERMINAL_PORT);
WiFiClient istemci;
TermMod  mod = MOD_NORMAL;
bool     kisiVar = false;                  // normal moddaki veri temelli karar
float    hareket = 0, taban = 0, kalibToplam = 0;
uint32_t kalibSayi = 0, kalibBasMs = 0, sonTermMs = 0, varBasMs = 0, yokBasMs = 0;
bool     kalibrasyonda = true;
float    oncekiNorm[64];
bool     oncekiVar = false;

static inline bool aktifTasiyici(int k) { return (k >= 2 && k <= 26) || (k >= 38 && k <= 63); }

// Her RX1 ölçümünde: AGC'den bağımsız olsun diye genlikler ortalamaya bölünür, ardışık iki paket
// arasındaki ortalama mutlak fark alınır ve ~0,5 sn'lik üstel ortalamayla "hareket" değeri olur.
void hareketIsle(const Ornek& o) {
  float ort = 0; int n = 0;
  for (int k = 0; k < 64; k++) if (aktifTasiyici(k)) { ort += o.g[k]; n++; }
  ort /= n;
  if (ort < 1.0f) return;
  float fark = 0;
  for (int k = 0; k < 64; k++) {
    if (!aktifTasiyici(k)) continue;
    float v = o.g[k] / ort;
    if (oncekiVar) fark += fabsf(v - oncekiNorm[k]);
    oncekiNorm[k] = v;
  }
  if (!oncekiVar) { oncekiVar = true; hareket = 0; return; }
  fark /= n;
  hareket = hareket == 0 ? fark : hareket * 0.98f + fark * 0.02f;

  uint32_t simdi = millis();
  if (kalibrasyonda) {
    if (simdi - kalibBasMs > 2000) { kalibToplam += hareket; kalibSayi++; }   // ilk 2 sn oturma süresi
    if (simdi - kalibBasMs >= (uint32_t)(KALIBRASYON_SN * 1000) && kalibSayi > 100) {
      taban = kalibToplam / kalibSayi;
      kalibrasyonda = false;
      kisiVar = false; varBasMs = yokBasMs = 0;
      termYaz("# Kalibrasyon bitti. Normal mod veriye gore karar veriyor.");
    }
    return;
  }
  float oran = taban > 0 ? hareket / taban : 0;
  if (!kisiVar) {
    if (oran >= VAR_ESIK) { if (!varBasMs) varBasMs = simdi; if (simdi - varBasMs >= 2000) { kisiVar = true; yokBasMs = 0; } }
    else varBasMs = 0;
  } else {
    if (oran < YOK_ESIK) { if (!yokBasMs) yokBasMs = simdi; if (simdi - yokBasMs >= 8000) { kisiVar = false; varBasMs = 0; } }
    else yokBasMs = 0;
  }
}

void kalibrasyonBaslat() {
  kalibrasyonda = true; kalibBasMs = millis(); kalibToplam = 0; kalibSayi = 0;
  termYaz("# Kalibrasyon: odayi bos birakin (15 sn)...");
}

void termYaz(const char* metin) {
  Serial.printf("# TERMINAL %s\n", metin);
  if (istemci && istemci.connected()) { istemci.print(metin); istemci.print("\r\n"); }
}

void durumGonder() {
  char m[96];
  float oran = taban > 0 ? hareket / taban : 0;
  switch (mod) {
    case MOD_BOS:   snprintf(m, sizeof(m), "[TEST 1] BOŞ ODA"); break;
    case MOD_VAR:   snprintf(m, sizeof(m), "[TEST 2] BİRİ VAR"); break;
    case MOD_DUSME: snprintf(m, sizeof(m), "[TEST 3] DÜŞME VAR!"); break;
    default:
      if (WiFi.status() != WL_CONNECTED || !filtre.hazir) snprintf(m, sizeof(m), "[NORMAL] Verici yok, olcum bekleniyor");
      else if (kalibrasyonda) snprintf(m, sizeof(m), "[NORMAL] Kalibrasyon suruyor (oda bos olmali)");
      else snprintf(m, sizeof(m), "[NORMAL] %s  hareket=%.1fx", kisiVar ? "BİRİ VAR" : "BOŞ ODA", oran);
  }
  termYaz(m);
}

void yardimGonder() {
  if (!istemci || !istemci.connected()) return;
  istemci.print("KAMERASIZ GOZ - RX1 terminali\r\n"
                " 1 = BOŞ ODA (test)\r\n 2 = BİRİ VAR (test)\r\n 3 = DÜŞME VAR (test)\r\n"
                " 4 = NORMAL (veriye göre)\r\n k = boş oda kalibrasyonu   ? = yardım\r\n");
}

void terminalIsle() {
  if (!TERMINAL_ACIK) return;
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  if (sunucu.hasClient()) { WiFiClient yeni = sunucu.accept(); if (istemci) istemci.stop(); istemci = yeni; istemci.setNoDelay(true); yardimGonder(); durumGonder(); }
#else
  if (sunucu.hasClient()) { WiFiClient yeni = sunucu.available(); if (istemci) istemci.stop(); istemci = yeni; istemci.setNoDelay(true); yardimGonder(); durumGonder(); }
#endif
  while (istemci && istemci.connected() && istemci.available()) {
    char c = istemci.read();
    if (c >= '1' && c <= '4') { mod = (TermMod)(c - '0'); durumGonder(); }
    else if (c == 'k' || c == 'K') { mod = MOD_NORMAL; kalibrasyonBaslat(); }
    else if (c == '?') yardimGonder();
  }
  if (millis() - sonTermMs >= 2000) { sonTermMs = millis(); durumGonder(); }
}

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
  WiFi.mode(TERMINAL_ACIK ? WIFI_AP_STA : WIFI_STA);
  WiFi.setSleep(false);
  WiFi.setAutoReconnect(true);
  Serial.println("# RX1 baslatiliyor, vericiye baglaniliyor...");
  while (!baglan(10000)) Serial.println("# Verici bulunamadi (acik mi, ayni SSID/sifre mi?). Tekrar deneniyor...");
  esp_wifi_set_ps(WIFI_PS_NONE);
  if (TERMINAL_ACIK) {   // telefon için erişim noktası: vericiyle aynı kanal (kanal değişirse CSI bozulur)
    WiFi.softAPConfig(IPAddress(192, 168, 5, 1), IPAddress(192, 168, 5, 1), IPAddress(255, 255, 255, 0));
    if (WiFi.softAP(TERMINAL_SSID, TERMINAL_SIFRE, WiFi.channel(), 0, 2)) {
      sunucu.begin();
      sunucu.setNoDelay(true);
      Serial.printf("# TERMINAL hazir: Wi-Fi '%s' -> TCP 192.168.5.1:%u (komutlar: 1 2 3 4 k ?)\n", TERMINAL_SSID, TERMINAL_PORT);
    } else {
      Serial.println("# UYARI: Terminal erisim noktasi acilamadi");
    }
  }
  kalibrasyonBaslat();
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
  while (yazilan < 16 && xQueueReceive(kuyruk1, &o, 0) == pdTRUE) { yazdir("CSI", o); hareketIsle(o); sayac1++; yazilan++; }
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
  terminalIsle();
  if (!yazilan) delay(1);
}
