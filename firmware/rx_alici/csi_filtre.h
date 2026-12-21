/*
 * KAMERASIZ GÖZ - kart üzerindeki CSI filtresi (rx_alici ve rx2_alici klasörlerinde BİREBİR AYNI tutulmalı)
 * =========================================================================================================
 * Her CSI ölçümü bilgisayara gitmeden önce şu süzgeçlerden geçer:
 *   1. Kaynak filtresi   : sadece vericinin MAC adresi (komşu modemler, telefonlar atılır)
 *   2. Çerçeve filtresi  : sadece 802.11n (HT, MCS0) paketler; beacon gibi eski b/g çerçeveler atılır
 *   3. Hata filtresi     : alıcının hatalı işaretlediği (rx_state != 0), kısa ya da tamamen sıfır CSI atılır
 *   4. Tekrar filtresi   : 802.11 yeniden gönderim (retry) kopyaları atılır. Çekirdek 3.x'te çerçevenin
 *                          sıra numarasıyla (kesin), 2.x'te zaman farkıyla (< 6.5 ms) yapılır
 *   5. Kayıp tespiti     : ESP32 zaman damgasından paket aralığı ölçülür; arada kaçan paket kadar <sira>
 *                          numarası atlatılır. Böylece python kayip_doldur() boşluğu doğru zamanda doldurur
 *   6. (İsteğe bağlı) Hampel: her alt taşıyıcıda 5 örneklik kayan medyan + 3 MAD aykırı değer bastırma.
 *                          VARSAYILAN KAPALI: model ham genlikle eğitildi; python zaten AGC düzeltmesi ve
 *                          Butterworth filtresi uyguluyor. Açarsan yeni kayıtla modeli yeniden eğit.
 * İstatistikler 5 sn'lik durum satırında raporlanır.
 */
#pragma once
#include <Arduino.h>
#include <esp_arduino_version.h>
#include "esp_wifi.h"

#ifndef CSI_HAMPEL
#define CSI_HAMPEL 0
#endif

struct Ornek {
  uint32_t sira;
  uint32_t zaman;
  int8_t   rssi;
  uint8_t  g[64];
};

struct CsiIstatistik {
  uint32_t kabul, yabanci, eski_tip, hatali, tekrar, kayip;
  int8_t   gurultu_tabani;
};

class CsiFiltre {
 public:
  uint8_t mac[6] = {0};
  volatile bool hazir = false;
  CsiIstatistik ist = {};

  explicit CsiFiltre(uint32_t paketHz) : periyotUs(1000000UL / paketHz) {}

  void sifirla() {           // yeni verici / yeniden bağlanma
    sonVar = false;
#if CSI_HAMPEL
    hDolu = 0;
#endif
  }

  // CSI geri çağrısında çağrılır. true dönerse 'o' bilgisayara gönderilecek geçerli bir ölçümdür.
  bool isle(const wifi_csi_info_t* b, Ornek& o) {
    if (!hazir || !b || !b->buf) return false;
    if (memcmp(b->mac, mac, 6) != 0) { ist.yabanci++; return false; }
    if (b->rx_ctrl.sig_mode == 0) { ist.eski_tip++; return false; }
    if (b->rx_ctrl.rx_state != 0 || b->len < 128) { ist.hatali++; return false; }

    uint32_t zaman = b->rx_ctrl.timestamp;
#if ESP_ARDUINO_VERSION_MAJOR >= 3
    uint16_t seq = b->rx_seq & 0x0FFF;
    if (sonVar && seq == sonSeq) { ist.tekrar++; return false; }          // aynı çerçevenin retry kopyası
#else
    if (sonVar && (uint32_t)(zaman - sonZaman) < 6500) { ist.tekrar++; return false; }
#endif

    // genlik: tampon [sanal, gerçek] çiftleri, 64 alt taşıyıcı (0..31, -32..-1)
    const int8_t* t = b->buf;
    uint32_t toplam = 0;
    for (int k = 0; k < 64; k++) {
      int im = t[2 * k], re = t[2 * k + 1];
      int a = (int)(sqrtf((float)(re * re + im * im)) + 0.5f);
      o.g[k] = a > 255 ? 255 : (uint8_t)a;
      toplam += o.g[k];
    }
    if (b->first_word_invalid) { o.g[0] = 0; o.g[1] = 0; }               // donanım kısıtı: ilk 4 bayt geçersiz
    if (toplam == 0) { ist.hatali++; return false; }

    // kayıp paket: verici tam periyotla gönderir; büyük aralık = arada kaçan paketler
    if (sonVar) {
      uint32_t aralik = zaman - sonZaman;
      if (aralik > periyotUs + periyotUs / 2 && aralik < 50 * periyotUs) {
        uint32_t kacan = (aralik + periyotUs / 2) / periyotUs - 1;
        sira += kacan;
        ist.kayip += kacan;
      }
    }
#if ESP_ARDUINO_VERSION_MAJOR >= 3
    sonSeq = seq;
#endif
    sonZaman = zaman;
    sonVar = true;

#if CSI_HAMPEL
    hampel(o.g);
#endif
    o.sira = sira++;
    o.zaman = zaman;
    o.rssi = b->rx_ctrl.rssi;
    ist.gurultu_tabani = b->rx_ctrl.noise_floor;
    ist.kabul++;
    return true;
  }

 private:
  uint32_t periyotUs;
  uint32_t sira = 0, sonZaman = 0;
  uint16_t sonSeq = 0;
  bool sonVar = false;

#if CSI_HAMPEL
  uint8_t hTampon[5][64];
  uint8_t hDolu = 0, hYaz = 0;
  static uint8_t medyan5(uint8_t* v) {        // 5 elemanlı küçük sıralama
    for (int i = 1; i < 5; i++) { uint8_t x = v[i]; int j = i - 1; while (j >= 0 && v[j] > x) { v[j + 1] = v[j]; j--; } v[j + 1] = x; }
    return v[2];
  }
  void hampel(uint8_t* g) {
    memcpy(hTampon[hYaz], g, 64);
    hYaz = (hYaz + 1) % 5;
    if (hDolu < 5) { hDolu++; return; }
    for (int k = 0; k < 64; k++) {
      uint8_t v[5], d[5];
      for (int i = 0; i < 5; i++) v[i] = hTampon[i][k];
      uint8_t m = medyan5(v);
      for (int i = 0; i < 5; i++) d[i] = (uint8_t)abs((int)hTampon[i][k] - (int)m);
      float mad = 1.4826f * medyan5(d) + 0.5f;
      if (fabsf((float)g[k] - m) > 3.0f * mad) g[k] = m;     // anlık sıçramayı medyanla değiştir
    }
  }
#endif
};
