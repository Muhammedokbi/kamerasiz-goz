"""
KAMERASIZ GÖZ - REFERANS KAMERA (OpenCV)
========================================
Wi-Fi sisteminin kararlarını bir kamerayla KARŞILAŞTIRMAK için yardımcı araçtır.
Ürünün parçası değildir: asıl sistem kamerasızdır. Bu betik yalnızca test sırasında
"gerçekte ne oldu?" sorusuna referans verir ve iki kararı yan yana kaydeder.

    python kamera_referans.py                   # pencereli (q: çık, k: yeniden kalibre)
    python kamera_referans.py --pencere-yok     # arka planda, yalnızca terminal + CSV
    python kamera_referans.py --kamera 1        # başka kamera
    python kamera_referans.py --wifi http://127.0.0.1:8765   # csi_web.py adresi (varsayılan)

Nasıl çalışır (derin öğrenme modeli indirmeden, yalnızca OpenCV):
  1. Kalibrasyon: ilk 3 sn oda BOŞKEN arka plan öğrenilir (MOG2). Sonra arka plan dondurulur,
     böylece kıpırdamadan yatan kişi de "ön plan" olarak kalır. Oda 10 sn boş görünürse arka plan
     yavaşça güncellenir (ışık değişimi).
  2. Varlık: en büyük ön plan bölgesi kare alanının %1,5'inden büyükse "BİRİ VAR".
  3. Düşme: kişinin çerçevesi (bbox) 1,5 sn içinde DİK (en/boy < 0,9) durumdan YATAY (> 1,2)
     duruma geçer ve ağırlık merkezi aşağı iner (> kare yüksekliğinin %10'u) -> "DÜŞME".
     Yatay kalır ve 15 sn hareket etmezse -> "KALKAMADI". Tekrar dik olursa -> normal.
  4. Kamera YANDAN bakmalı (tavan kamerasında en/boy kuralı çalışmaz).

Mahremiyet: görüntü KAYDEDİLMEZ. Yalnızca durum değişiklikleri kamera_olaylar.csv'ye yazılır:
zaman, kamera durumu, aynı andaki Wi-Fi durumu. Katılımcıdan kamera için ayrıca onay alınmalıdır.
"""
import argparse
import csv
import json
import os
import threading
import time
import urllib.request
from collections import deque
from datetime import datetime

import cv2
import numpy as np

try:
    import config
    KLASOR = config.UYGULAMA_KLASORU
except Exception:
    KLASOR = os.path.dirname(os.path.abspath(__file__))
OLAY_DOSYA = os.path.join(KLASOR, "kamera_olaylar.csv")

KALIB_SN = 3.0
ALAN_ORAN = 0.015          # varlık için en küçük ön plan alanı (kare alanına oranla)
DIK, YATAY = 0.9, 1.2      # en/boy oranı eşikleri
DUSME_PENCERE_SN = 1.5
DUSUS_Y = 0.10             # ağırlık merkezinin aşağı inmesi (normalize)
HAREKET_ESIK = 4.0         # bbox içi kare farkı ortalaması (0-255); altı = hareketsiz
KALKAMADI_SN = 15.0
BOS_GUNCELLE_SN = 10.0

ADLAR = {"kal": "KALIBRASYON (oda bos olmali)", "bos": "BOS ODA", "var": "BIRI VAR",
         "dusme": "DUSME!", "acil": "KALKAMADI!"}
RENK = {"kal": (200, 200, 200), "bos": (120, 200, 120), "var": (255, 180, 60),
        "dusme": (0, 0, 255), "acil": (0, 0, 180)}


class WifiIzleyici(threading.Thread):
    """csi_web.py'nin /saglik ucundan Wi-Fi sisteminin anlık durumunu okur."""

    def __init__(self, adres):
        super().__init__(daemon=True)
        self.adres = adres.rstrip("/") + "/saglik"
        self.durum = "baglanti yok"

    def run(self):
        while True:
            try:
                with urllib.request.urlopen(self.adres, timeout=1.5) as r:
                    self.durum = json.loads(r.read().decode("utf-8")).get("durum") or "?"
            except Exception:
                self.durum = "baglanti yok"
            time.sleep(1.0)


class KameraDusme:
    def __init__(self):
        self.bg = cv2.createBackgroundSubtractorMOG2(history=300, varThreshold=32, detectShadows=True)
        self.cekirdek = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
        self.kalibre_et()

    def kalibre_et(self):
        self.kal_bas = time.time()
        self.durum = "kal"
        self.gecmis = deque()             # (t, cy, oran)
        self.onceki_gri = None
        self.son_hareket_t = time.time()
        self.bos_bas = None
        self.dusme_t = None

    def isle(self, kare):
        simdi = time.time()
        H, W = kare.shape[:2]
        gri = cv2.GaussianBlur(cv2.cvtColor(kare, cv2.COLOR_BGR2GRAY), (5, 5), 0)

        if self.durum == "kal":
            self.bg.apply(kare, learningRate=-1)
            if simdi - self.kal_bas >= KALIB_SN:
                self.durum = "bos"
            self.onceki_gri = gri
            return None
        ogren = 0.01 if (self.bos_bas and simdi - self.bos_bas > BOS_GUNCELLE_SN) else 0.0
        maske = self.bg.apply(kare, learningRate=ogren)
        maske = cv2.threshold(maske, 200, 255, cv2.THRESH_BINARY)[1]          # gölgeleri (127) at
        maske = cv2.morphologyEx(maske, cv2.MORPH_OPEN, self.cekirdek)
        maske = cv2.dilate(cv2.morphologyEx(maske, cv2.MORPH_CLOSE, self.cekirdek, iterations=2), self.cekirdek)
        konturlar, _ = cv2.findContours(maske, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        en_buyuk = max(konturlar, key=cv2.contourArea) if konturlar else None
        kutu = None
        if en_buyuk is not None and cv2.contourArea(en_buyuk) > ALAN_ORAN * W * H:
            kutu = cv2.boundingRect(en_buyuk)

        if kutu is None:
            self.bos_bas = self.bos_bas or simdi
            self.gecmis.clear()
            if self.durum not in ("dusme", "acil") or simdi - self.bos_bas > 3:
                self.durum, self.dusme_t = "bos", None
            self.onceki_gri = gri
            return None
        self.bos_bas = None

        x, y, w, h = kutu
        oran = w / max(h, 1)
        cy = (y + h / 2) / H
        if self.onceki_gri is not None:
            fark = cv2.absdiff(gri[y:y + h, x:x + w], self.onceki_gri[y:y + h, x:x + w])
            if float(fark.mean()) > HAREKET_ESIK:
                self.son_hareket_t = simdi
        self.onceki_gri = gri
        self.gecmis.append((simdi, cy, oran))
        while self.gecmis and simdi - self.gecmis[0][0] > DUSME_PENCERE_SN:
            self.gecmis.popleft()

        dik_vardi = any(o < DIK for _, _, o in self.gecmis)
        cy_min = min(c for _, c, _ in self.gecmis)
        if self.dusme_t is None and dik_vardi and oran > YATAY and cy - cy_min > DUSUS_Y:
            self.dusme_t = simdi
            self.son_hareket_t = simdi
        if self.dusme_t is not None:
            if oran < DIK:                                   # tekrar dik: kalktı
                self.dusme_t = None
            elif simdi - self.son_hareket_t > KALKAMADI_SN:
                self.durum = "acil"
            else:
                self.durum = "dusme"
        if self.dusme_t is None:
            self.durum = "var"
        return kutu


def calistir(kamera_no=0, pencere=False, wifi_adres="http://127.0.0.1:8765", sure=0, dur=None):
    """Kamera döngüsü. dur (threading.Event) kurulunca biter."""
    kam = cv2.VideoCapture(kamera_no, cv2.CAP_DSHOW) if os.name == "nt" else cv2.VideoCapture(kamera_no)
    if not kam.isOpened():
        print(f"[KAMERA] Kamera {kamera_no} açılamadı; referans kamera kapalı.", flush=True)
        return
    wifi = WifiIzleyici(wifi_adres)
    wifi.start()
    algi = KameraDusme()
    yeni = not os.path.exists(OLAY_DOSYA)
    f = open(OLAY_DOSYA, "a", newline="", encoding="utf-8")
    yaz = csv.writer(f)
    if yeni:
        yaz.writerow(["zaman", "kamera", "wifi"])
    print(f"[KAMERA] Referans kamera açık (görüntü kaydedilmez). Olaylar: {OLAY_DOSYA}", flush=True)
    print("[KAMERA] Kalibrasyon: 3 sn oda boş kalsın.", flush=True)
    son, bas = None, time.time()
    try:
        while not (dur is not None and dur.is_set()):
            ok, kare = kam.read()
            if not ok:
                time.sleep(0.05)
                continue
            kutu = algi.isle(kare)
            if algi.durum != son:
                son = algi.durum
                z = datetime.now().strftime("%H:%M:%S")
                print(f"{z}  [KAMERA] {ADLAR[son]:<28} WI-FI: {wifi.durum}", flush=True)
                if son != "kal":
                    yaz.writerow([datetime.now().isoformat(timespec="seconds"), son, wifi.durum])
                    f.flush()
            if pencere:
                if kutu:
                    x, y, w, h = kutu
                    cv2.rectangle(kare, (x, y), (x + w, y + h), RENK[algi.durum], 2)
                cv2.rectangle(kare, (0, 0), (kare.shape[1], 54), (0, 0, 0), -1)
                cv2.putText(kare, f"KAMERA: {ADLAR[algi.durum]}", (10, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.65,
                            RENK[algi.durum], 2)
                cv2.putText(kare, f"WI-FI : {wifi.durum}", (10, 46), cv2.FONT_HERSHEY_SIMPLEX, 0.65,
                            (255, 255, 255), 2)
                cv2.imshow("Referans kamera (kaydedilmiyor)", kare)
                tus = cv2.waitKey(1) & 0xFF
                if tus == ord("q"):
                    break
                if tus == ord("k"):
                    algi.kalibre_et()
            if sure and time.time() - bas > sure:
                break
    finally:
        kam.release()
        f.close()
        if pencere:
            cv2.destroyAllWindows()


def arka_planda_baslat(kamera_no=0, pencere=False, wifi_adres="http://127.0.0.1:8765"):
    """Kamerayı ayrı bir iş parçacığında açar; ana programı bekletmez."""
    t = threading.Thread(target=calistir, kwargs=dict(kamera_no=kamera_no, pencere=pencere, wifi_adres=wifi_adres),
                         daemon=True, name="referans-kamera")
    t.start()
    return t


def main():
    ap = argparse.ArgumentParser(description="OpenCV referans kamera: varlık ve düşme (Wi-Fi ile karşılaştırma)")
    ap.add_argument("--kamera", type=int, default=0)
    ap.add_argument("--pencere-yok", action="store_true", help="görüntü penceresi açma (arka planda çalış)")
    ap.add_argument("--wifi", default="http://127.0.0.1:8765", help="csi_web.py adresi")
    ap.add_argument("--sure", type=float, default=0, help="saniye sonra kapan (0 = Ctrl+C / q ile)")
    a = ap.parse_args()
    try:
        calistir(a.kamera, not a.pencere_yok, a.wifi, a.sure)
    except KeyboardInterrupt:
        pass
    print(f"Olaylar: {OLAY_DOSYA}")

if __name__ == "__main__":
    main()
