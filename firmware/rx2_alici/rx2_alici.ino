/*
 * KAMERASIZ GÖZ - ESP32 #3: 2. ALICI (RX2, pasif dinleyici)
 * ==========================================================
 * Görev: Vericinin ağına BAĞLANMADAN (verici tek istemci kabul eder) aynı kanalı pasif dinler ve
 * vericinin RX1'e gönderdiği paketlerin CSI'ını ikinci bir açıdan ölçer. Böylece kişi RX1 hattının
 * "kör açısına" (Fresnel elipsine teğet) düşse bile hareket yakalanır.
 *
 * Ölçümleri iki yoldan birden gönderir:
 *   1) USB (921600 baud):  CSI2,<sira>,<zaman_us>,<rssi>,<g0>,...,<g63>
 *   2) ESP-NOW ile RX1'e: RX1 bunları "CSI2," satırı olarak kendi USB'sinden aktarır.
 *      Bu sayede RX2 bilgisayara takılmadan bir powerbank'le de çalışabilir.
 * Python iki yolu da otomatik tanır (RX2 USB'ye takılıysa ayrı port olarak bulunur).
 *
 * Verici MAC adresi ve kanalı açılışta SSID taranarak otomatik bulunur; 5 sn paket gelmezse yeniden taranır.
 * Filtreleme kartın üzerinde yapılır (csi_filtre.h): sadece verici, sadece 802.11n, hatalı/sıfır CSI
 * atılır; pasif dinlemede sık görülen 802.11 retry kopyaları çerçeve sıra numarasıyla ayıklanır,
 * kaçan paketler <sira> numarasında boşluk bırakılarak işaretlenir. Döngü takılırsa watchdog yeniden başlatır.
 *
 * Kart: klasik ESP32. Arduino IDE -> "ESP32 Dev Module". Çekirdek 2.0.x ve 3.x.
 */
#include <WiFi.h>
#include <esp_now.h>
#include <esp_arduino_version.h>
#include "esp_wifi.h"
#include "csi_filtre.h"

// ---------------- AYARLAR (üç kartta da aynı olmalı) ----------------
const char*    AP_SSID  = "CSI_GUARD_AP";
const uint32_t SERI_HIZ = 921600;
const bool     ESPNOW_KOPRU = true;          // ölçümleri RX1'e kablosuz da gönder
const bool     USB_CIKTI    = true;          // ölçümleri USB'den de yaz
const uint32_t PAKET_HZ     = 100;           // tx_verici.ino ile aynı (kayıp paket tespiti için)
// --------------------------------------------------------------------

struct KopruPaketi {          // rx_alici.ino ile birebir aynı olmalı
  char     imza[3];
  uint32_t sira;
  uint32_t zaman;
  int8_t   rssi;
  uint8_t  g[64];
} __attribute__((packed));

QueueHandle_t kuyruk;
uint32_t tasma = 0, sayac = 0;
CsiFiltre filtre(PAKET_HZ);
int kanal = 0;
uint32_t sonPaketMs = 0, sonRaporMs = 0, espnowHata = 0;
const uint8_t YAYIN[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
static char satir[400];

void csiGeriCagri(void* ctx, wifi_csi_info_t* bilgi) {
  Ornek o;
  if (!filtre.isle(bilgi, o)) return;
  if (xQueueSend(kuyruk, &o, 0) != pdTRUE) tasma++;
}

void dinleyiciPaket(void* buf, wifi_promiscuous_pkt_type_t tur) { /* CSI için promiscuous açık olmalı; içerik kullanılmıyor */ }

bool vericiyiBul() {
  filtre.hazir = false;
  esp_wifi_set_promiscuous(false);
  int n = WiFi.scanNetworks(false, true);
  for (int i = 0; i < n; i++) {
    if (WiFi.SSID(i) == AP_SSID) {
      memcpy(filtre.mac, WiFi.BSSID(i), 6);
      filtre.sifirla();
      kanal = WiFi.channel(i);
      WiFi.scanDelete();
      wifi_promiscuous_filter_t pFiltre = {};
      pFiltre.filter_mask = WIFI_PROMIS_FILTER_MASK_DATA;
      esp_wifi_set_promiscuous_filter(&pFiltre);
      esp_wifi_set_promiscuous_rx_cb(&dinleyiciPaket);
      esp_wifi_set_promiscuous(true);
      esp_wifi_set_channel(kanal, WIFI_SECOND_CHAN_NONE);
      filtre.hazir = true;
      sonPaketMs = millis();
      Serial.printf("# RX2 verici bulundu mac=%02X:%02X:%02X:%02X:%02X:%02X kanal=%d\n", filtre.mac[0], filtre.mac[1],
                    filtre.mac[2], filtre.mac[3], filtre.mac[4], filtre.mac[5], kanal);
      return true;
    }
  }
  WiFi.scanDelete();
  return false;
}

void espnowHazirla() {
  if (!ESPNOW_KOPRU) return;
  esp_now_deinit();
  if (esp_now_init() != ESP_OK) { Serial.println("# UYARI: ESP-NOW baslatilamadi"); return; }
  esp_now_peer_info_t es = {};
  memcpy(es.peer_addr, YAYIN, 6);
  es.channel = kanal;
  es.ifidx = WIFI_IF_STA;
  es.encrypt = false;
  esp_now_add_peer(&es);
}

void setup() {
  Serial.setTxBufferSize(8192);
  Serial.begin(SERI_HIZ);
  delay(300);
  kuyruk = xQueueCreate(64, sizeof(Ornek));
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  WiFi.disconnect();
  esp_wifi_set_ps(WIFI_PS_NONE);
  Serial.println("# RX2 baslatiliyor, verici araniyor...");
  while (!vericiyiBul()) { Serial.println("# RX2: verici agi bulunamadi, tekrar deneniyor..."); delay(1000); }
  enableLoopWDT();

  wifi_csi_config_t ayar = {};
  ayar.lltf_en = true;
  ayar.htltf_en = false;
  ayar.stbc_htltf2_en = false;
  ayar.ltf_merge_en = false;
  ayar.channel_filter_en = false;
  ayar.manu_scale = false;
  ayar.shift = 0;
  esp_wifi_set_csi_config(&ayar);
  esp_wifi_set_csi_rx_cb(&csiGeriCagri, NULL);
  esp_wifi_set_csi(true);
  espnowHazirla();
  sonRaporMs = millis();
}

void loop() {
  Ornek o;
  int islenen = 0;
  while (islenen < 16 && xQueueReceive(kuyruk, &o, 0) == pdTRUE) {
    islenen++; sayac++;
    sonPaketMs = millis();
    if (USB_CIKTI) {
      int n = snprintf(satir, sizeof(satir), "CSI2,%u,%u,%d", o.sira, o.zaman, o.rssi);
      for (int k = 0; k < 64 && n < (int)sizeof(satir) - 6; k++) n += snprintf(satir + n, sizeof(satir) - n, ",%u", o.g[k]);
      satir[n++] = '\n';
      Serial.write((const uint8_t*)satir, n);
    }
    if (ESPNOW_KOPRU) {
      KopruPaketi p;
      memcpy(p.imza, "KG2", 3);
      p.sira = o.sira; p.zaman = o.zaman; p.rssi = o.rssi;
      memcpy(p.g, o.g, 64);
      if (esp_now_send(YAYIN, (const uint8_t*)&p, sizeof(p)) != ESP_OK) espnowHata++;
    }
  }

  uint32_t simdi = millis();
  if (simdi - sonPaketMs > 5000) {          // verici kapandı / kanal değişti: yeniden ara
    Serial.println("# RX2: 5 sn'dir paket yok, verici yeniden araniyor...");
    if (vericiyiBul()) espnowHazirla();
    sonPaketMs = millis();
  }
  if (simdi - sonRaporMs >= 5000) {
    float sure = (simdi - sonRaporMs) / 1000.0f;
    sonRaporMs = simdi;
    CsiIstatistik& i = filtre.ist;
    uint32_t beklenen = i.kabul + i.kayip;
    Serial.printf("# RX2 DURUM hz=%.1f kayip=%.1f%% tekrar=%u hatali=%u yabanci=%u eski_tip=%u tasma=%u espnow_hata=%u "
                  "gurultu=%d kanal=%d bellek=%u\n", sayac / sure, beklenen ? 100.0f * i.kayip / beklenen : 0.0f,
                  i.tekrar, i.hatali, i.yabanci, i.eski_tip, tasma, espnowHata, i.gurultu_tabani, kanal, ESP.getFreeHeap());
    sayac = 0;
    i = CsiIstatistik{};
  }
  if (!islenen) delay(1);
}
