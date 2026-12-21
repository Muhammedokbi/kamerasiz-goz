"""
CANLI DÜŞME VE HAREKETSİZLİK TESPİTİ + TELEGRAM BİLDİRİMİ
===========================================================
    python canli_tespit.py                 # ESP32'den canlı, Random Forest ile
    python canli_tespit.py --model cnn     # 1D-CNN ile
    python canli_tespit.py --sahte         # donanımsız deneme (sahte senaryo akışı)
    python canli_tespit.py --test-telegram # sadece bir deneme mesajı gönderir

Karar mantığı (her 0.5 sn'de bir):
  1. Son 3 sn'lik pencere filtrelenir, hareket şiddeti ölçülür.
  2. Hareket eşiğin altındaysa: "sakin" (model hiç çalışmaz -> yanlış alarm azalır).
  3. Üstündeyse model sınıflandırır. Son 3 karardan en az 2'si "düşme" ve olasılık
     eşiğin üstündeyse -> DÜŞME ALARMI.
  4. Düşmeden sonra KALKAMADI_SN boyunca hareket yoksa ikinci, acil mesaj.
  5. INAKTIVITE_DK dakika boyunca hiç hareket yoksa "uzun süredir hareket yok" mesajı.
Her olay olaylar.csv dosyasına gecikme süresiyle birlikte yazılır (test raporu için).
"""
import argparse
import csv
import os
import threading
import time
from collections import deque
from datetime import datetime

import numpy as np
import requests

import config
import csi_ortak as co

KALKAMADI_SN = 15


# ------------------------------------------------------------------ Telegram
def telegram_gonder(metin):
    """Arka planda gönderir; internet yavaşsa tespit döngüsü durmaz."""
    def is_parcacigi():
        if not (config.TELEGRAM_TOKEN and config.TELEGRAM_CHAT_ID):
            print(f"  [TELEGRAM AYARSIZ - gönderilecekti]: {metin}")
            return
        try:
            r = requests.post(f"https://api.telegram.org/bot{config.TELEGRAM_TOKEN}/sendMessage",
                              data={"chat_id": config.TELEGRAM_CHAT_ID, "text": metin}, timeout=10)
            print("  Telegram:", "gönderildi" if r.ok else f"HATA {r.status_code} {r.text[:120]}")
        except Exception as e:
            print("  Telegram gönderilemedi:", e)
    threading.Thread(target=is_parcacigi, daemon=True).start()


# ------------------------------------------------------------------ Model
class Siniflandirici:
    """Eğitilmiş modeli (rf.joblib / cnn.pt) yükler ve pencere başına sınıf olasılıkları verir."""

    def __init__(self, tur):
        yol = os.path.join(config.MODEL_KLASORU, "rf.joblib" if tur == "rf" else "cnn.pt")
        if not os.path.exists(yol):
            raise SystemExit(f"Model bulunamadı: {yol}\nÖnce 'python egit.py' çalıştır.")
        self.tur = tur
        if tur == "rf":
            import joblib
            d = joblib.load(yol)
            self.model = d["model"]
        else:
            import torch
            import modeller as md
            if not md.TORCH_VAR:
                raise RuntimeError("PyTorch kurulu değil; CNN modeli kullanılamaz (--model rf kullan)")
            try:
                d = torch.load(yol, map_location="cpu", weights_only=True)
            except Exception:
                d = torch.load(yol, map_location="cpu", weights_only=False)   # eski kayıt biçimi
            n_kanal = int(d["meta"].get("cnn_kanal", len(config.AKTIF_TASIYICILAR)))
            self.model = md.CNN1D(len(d["meta"]["siniflar"]), n_kanal=n_kanal)
            self.model.load_state_dict(d["durum"]); self.model.eval()
            self._ol = md.cnn_olasilik
        self.meta = d["meta"]
        self.siniflar = list(self.meta["siniflar"])
        self.cift_hat = bool(self.meta.get("cift_hat", False))
        # Eğitimde çapraz doğrulamayla seçilen düşme eşiği; yoksa (eski model) config'deki sabit eşik
        self.dusme_esigi = float(self.meta.get("dusme_esigi") or config.DUSME_OLASILIK_ESIGI)
        if "DUSME_OLASILIK_ESIGI" in getattr(config, "KULLANICI_AYARLARI", ()):
            self.dusme_esigi = float(config.DUSME_OLASILIK_ESIGI)       # kullanıcı açıkça verdiyse o geçerli
        beklenen = self.meta.get("oznitelikler")
        if tur == "rf" and beklenen:
            simdiki = co.CIFT_OZNITELIK_ADLARI if self.cift_hat else co.OZNITELIK_ADLARI
            if list(beklenen) != list(simdiki):
                raise RuntimeError("Model farklı bir öznitelik listesiyle eğitilmiş; 'python egit.py' ile yeniden eğit")
        tas = self.meta.get("aktif_tasiyicilar")
        if tas and list(tas) != list(config.AKTIF_TASIYICILAR):
            raise RuntimeError("Model farklı alt taşıyıcı ayarıyla eğitilmiş; 'python egit.py' ile yeniden eğit")

    def olasiliklar(self, W, rssi=None, W2=None, rssi2=None):
        if self.tur == "rf":
            oz = co.oznitelikler_cift(W, rssi, W2, rssi2) if self.cift_hat else co.oznitelikler(W, rssi)
            return self.model.predict_proba(oz[None])[0]
        girdi = co.cnn_girdisi_cift(W, W2) if self.cift_hat else co.cnn_girdisi(W)
        return self._ol(self.model, girdi[None])[0]


# ------------------------------------------------------------------ Ana döngü
def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", choices=["rf", "cnn"], default="rf")
    p.add_argument("--sahte", action="store_true")
    p.add_argument("--port", default=None)
    p.add_argument("--sure", type=float, default=0, help="Saniye sonra dur (0 = sonsuz)")
    p.add_argument("--test-telegram", action="store_true")
    args = p.parse_args()

    if args.test_telegram:
        telegram_gonder("Kamerasız Göz: test mesajı. Bildirimler çalışıyor.")
        time.sleep(5); return

    sf = Siniflandirici(args.model)
    # Eşik önceliği: config.py > csi_monitor.py'nin kalibrasyonu > eğitim verisi
    kal = None
    kal_esik = None
    kal_yol = config.KALIBRASYON_DOSYA
    if os.path.exists(kal_yol) and not args.sahte:
        import json
        try:
            with open(kal_yol, encoding="utf-8") as f:
                kal = json.load(f)
        except (OSError, ValueError) as e:
            print(f"UYARI: kalibrasyon dosyası okunamadı ({e}), yok sayılıyor.")
            kal = None
        kal_esik = kal.get("hareket_esigi") if kal else None
        if kal_esik is not None:
            print(f"Kalibrasyon kullanılıyor ({kal.get('zaman')}): hareket eşiği {kal_esik:.3f}")
    kal_taban = np.array(kal["taban"]) if (kal and "taban" in kal) else None
    kal_profil_esik = kal.get("profil_esigi") if kal else None
    esik = config.HAREKET_ESIGI or kal_esik or sf.meta.get("hareket_esigi") or 1.0
    di = sf.siniflar.index("dusme")
    L = int(config.PENCERE_SN * config.FS)
    tampon = deque(maxlen=L + 50)
    rssi_t = deque(maxlen=L + 50)
    tampon2 = deque(maxlen=L + 50)
    rssi_t2 = deque(maxlen=L + 50)
    kaynak = co.kaynak_ac(args.sahte, args.port)
    kaynak2 = co.ikinci_kaynak_ac(args.sahte, haric_port=getattr(kaynak, "port", None))

    olay_dosya = open(config.CANLI_OLAY_DOSYA, "a", newline="", encoding="utf-8")
    olay = csv.writer(olay_dosya)
    son_kararlar = deque(maxlen=3)
    son_hareket = time.time()
    son_alarm = 0.0
    dusme_ani = None
    kalkamadi_gonderildi = False
    inaktivite_gonderildi = False
    sonraki_karar = time.time() + config.ADIM_SN
    baslangic = time.time()
    hz_sayac, hz_t = 0, time.time()

    print(f"Model: {args.model.upper()}  Hareket eşiği: {esik:.3f}  Düşme eşiği: {sf.dusme_esigi:.2f}  "
          f"Pencere: {config.PENCERE_SN}s")
    print("Çıkmak için Ctrl+C\n")
    try:
        while True:
            for t, sira, zus, rssi, a in kaynak.oku():
                tampon.append(a); rssi_t.append(rssi); hz_sayac += 1
            if hasattr(kaynak, "oku_rx2"):
                for t, sira, zus, rssi, a in kaynak.oku_rx2():
                    tampon2.append(a); rssi_t2.append(rssi)
            if kaynak2:
                for t, sira, zus, rssi, a in kaynak2.oku():
                    tampon2.append(a); rssi_t2.append(rssi)
            simdi = time.time()
            if args.sure and simdi - baslangic > args.sure:
                break
            if simdi < sonraki_karar or len(tampon) < L:
                continue
            sonraki_karar += config.ADIM_SN
            t_karar0 = time.perf_counter()

            W = co.on_isle(np.array(tampon)[-L:])
            R = np.array(rssi_t)[-L:]
            W2 = co.on_isle(np.array(tampon2)[-L:]) if len(tampon2) >= L else None
            R2 = np.array(rssi_t2)[-L:] if len(tampon2) >= L else None
            e = co.hareket_egrisi(W)
            if W2 is not None:
                e = np.maximum(e, co.hareket_egrisi(W2))
            son1 = float(e[-config.FS:].max())
            if son1 > esik:
                son_hareket = simdi
                inaktivite_gonderildi = False

            if e.max() <= esik:
                etiket, olas = "sakin", 1.0
                son_kararlar.append(False)
            else:
                P = sf.olasiliklar(W, R, W2, R2)
                k = int(np.argmax(P))
                etiket, olas = sf.siniflar[k], float(P[k])
                son_kararlar.append(P[di] >= sf.dusme_esigi)
            gecikme_ms = (time.perf_counter() - t_karar0) * 1000

            hz = hz_sayac / max(simdi - hz_t, 1e-6)
            if simdi - hz_t > 2:
                hz_sayac, hz_t = 0, simdi
            gercek = f" | gerçek: {kaynak.su_an}" if args.sahte else ""
            print(f"{datetime.now():%H:%M:%S}  {hz:5.0f} Hz  hareket={e.max():5.2f}  "
                  f"-> {config.SINIF_ADLARI.get(etiket, etiket):8} ({olas:.2f})  [{gecikme_ms:4.0f} ms]{gercek}")

            # --- DÜŞME ---
            if sum(son_kararlar) >= 2 and simdi - son_alarm > config.BILDIRIM_BEKLEME_SN:
                son_alarm = simdi
                dusme_ani = simdi
                kalkamadi_gonderildi = False
                tepe_ani = simdi - (L - int(np.argmax(e))) / config.FS
                gecikme = simdi - tepe_ani
                print(f"\n  !!! DÜŞME ALGILANDI !!!  (hareket tepesinden {gecikme:.1f} sn sonra)\n")
                telegram_gonder(f"DÜŞME ALGILANDI - {datetime.now():%H:%M:%S}\n"
                                f"Lütfen hemen kontrol edin. (Kamerasız Göz)")
                olay.writerow([datetime.now().isoformat(), "dusme", f"{gecikme:.2f}", args.model,
                               kaynak.su_an if args.sahte else ""]); olay_dosya.flush()
                son_kararlar.clear()

            # --- DÜŞTÜ VE KALKAMADI ---
            if dusme_ani and not kalkamadi_gonderildi and simdi - dusme_ani > KALKAMADI_SN:
                if simdi - son_hareket > KALKAMADI_SN - 2:
                    telegram_gonder(f"ACİL: Düşmeden sonra {KALKAMADI_SN} sn'dir hareket yok. "
                                    f"Kişi kalkamamış olabilir!")
                    olay.writerow([datetime.now().isoformat(), "kalkamadi", "", args.model, ""]); olay_dosya.flush()
                kalkamadi_gonderildi = True
                dusme_ani = None

            # --- UZUN HAREKETSİZLİK (Sadece odada kütle/varlık varsa!) ---
            odada_biri_var = True
            if kal_taban is not None and kal_profil_esik:
                p_anlik = W.mean(axis=0)
                p_anlik = p_anlik / (p_anlik.mean() + 1e-6)
                p_fark = float(np.abs(p_anlik - kal_taban).mean() * 100) / kal_profil_esik
                odada_biri_var = (p_fark >= 0.80)

            uyku_aralik = getattr(config, "UYKU_SAATLERI", None)
            uykuda = False
            if uyku_aralik:
                saat = datetime.now().hour
                bas, bit = uyku_aralik
                uykuda = (saat >= bas or saat < bit) if bas > bit else (bas <= saat < bit)

            if not odada_biri_var or uykuda:
                son_hareket = simdi          # Oda boş veya uyku saatleri: inaktivite sayacını sıfırla!
                inaktivite_gonderildi = False
            elif not inaktivite_gonderildi and simdi - son_hareket > config.INAKTIVITE_DK * 60:
                telegram_gonder(f"Uyarı: {config.INAKTIVITE_DK} dakikadır içeride hareketsizlik var!")
                olay.writerow([datetime.now().isoformat(), "inaktivite", "", args.model, ""]); olay_dosya.flush()
                inaktivite_gonderildi = True
    except KeyboardInterrupt:
        pass
    finally:
        kaynak.kapat()
        if kaynak2:
            kaynak2.kapat()
        olay_dosya.close()
        print(f"Durduruldu. Olaylar: {config.CANLI_OLAY_DOSYA}")


if __name__ == "__main__":
    main()
