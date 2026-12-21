"""
KAMERASIZ GÖZ - TARAYICI ARAYÜZÜ (Tesla temalı, 3D oda)
=======================================================
    python csi_web.py                 # ESP32 (alıcı kart otomatik bulunur), tarayıcı kendiliğinden açılır
    python csi_web.py --sahte         # donanımsız deneme
    python csi_web.py --http 8765     # farklı port

Python tarafı kartı okur, motor.py ile kararı verir ve sonucu saniyede 10 kez
tarayıcıya gönderir (Server-Sent Events). Ek kütüphane gerekmez; arayüz web/ klasöründe.
Ayrıca:
  - Arayüzden VERİ TOPLAMA (kayit_topla.py ile aynı dosya biçimi; port paylaşma sorunu olmaz)
  - Alarm olunca TELEGRAM bildirimi (TG_TOKEN / TG_CHAT_ID ortam değişkenleri varsa)
  - Her alarm olaylar_arayuz.csv dosyasına yazılır (rapor için)
Kapatmak için terminalde Ctrl+C.
"""
import argparse
import csv
import json
import os
import re
import threading
import time
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import config
import csi_ortak as co
from motor import Motor

KLASOR = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(KLASOR, "web")
OLAY_DOSYA = os.path.join(KLASOR, "olaylar_arayuz.csv")
TURLER = {".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8",
          ".css": "text/css; charset=utf-8", ".json": "application/json"}
ALARMLAR = {"dusme": "DÜŞME ALGILANDI", "acil": "KİŞİ KALKAMADI", "hareketsiz": "UZUN SÜREDİR HAREKETSİZ"}


class Paylasim:
    def __init__(self):
        self.kilit = threading.Lock()
        self.son = "{}"
        self.son_isi = None
        self.kalibre_iste = False
        self.ayar = json.dumps({
            "oda": config.ODA_BOYUT, "verici": config.VERICI_KONUM, "alici": config.ALICI_KONUM,
            "alici2": getattr(config, "ALICI2_KONUM", (2.8, 0.4, 0.9)),
            "tasiyici": len(config.AKTIF_TASIYICILAR), "fs": config.FS,
            "siniflar": [[s, config.SINIF_ADLARI.get(s, s)] for s in config.SINIFLAR],
            "telegram": bool(config.TELEGRAM_TOKEN and config.TELEGRAM_CHAT_ID),
        })


# ------------------------------------------------------------------ veri toplama
class Kayitci:
    """Arayüzden rehberli kayıt: 3-2-1 geri sayım, 6 sn kayıt, ara; kayit_topla.py ile aynı CSV."""
    def __init__(self):
        self.kilit = threading.Lock()
        self.aktif = False
        self.durum = {"aktif": False}
        self.satirlar = None
        self.satirlar2 = None
        self.dur_iste = False

    def baslat(self, sinif, kisi, oda, adet, sure=config.KAYIT_SURESI_SN, ara=4.0):
        if self.aktif:
            return "Zaten bir kayıt sürüyor"
        if sinif not in config.SINIFLAR:
            return "Geçersiz sınıf"
        temiz = lambda s: re.sub(r"[^a-z0-9_]", "", s.lower().replace("ı", "i").replace("ş", "s").replace("ğ", "g")
                                 .replace("ü", "u").replace("ö", "o").replace("ç", "c"))[:24]
        kisi, oda = temiz(kisi) or "kisi1", temiz(oda) or "oda1"
        adet = max(1, min(100, int(adet)))
        self.aktif, self.dur_iste = True, False
        threading.Thread(target=self._calis, args=(sinif, kisi, oda, adet, sure, ara), daemon=True).start()
        return None

    def besle(self, ornekler):
        with self.kilit:
            if self.satirlar is not None:
                for t, sira, zus, rssi, a in ornekler:
                    self.satirlar.append([f"{t:.3f}", sira, zus, rssi] + [int(x) for x in a])

    def besle2(self, ornekler):
        with self.kilit:
            if self.satirlar2 is not None:
                for t, sira, zus, rssi, a in ornekler:
                    self.satirlar2.append([f"{t:.3f}", sira, zus, rssi] + [int(x) for x in a])

    def _yaz(self, **k):
        with self.kilit:
            self.durum = {**self.durum, **k}

    def _bekle(self, sn, faz, **k):
        bitis = time.time() + sn
        while time.time() < bitis and not self.dur_iste:
            self._yaz(faz=faz, kalan=round(bitis - time.time(), 1), **k)
            time.sleep(0.1)

    def _calis(self, sinif, kisi, oda, adet, sure, ara):
        klasor = os.path.join(config.VERI_KLASORU, oda)
        os.makedirs(klasor, exist_ok=True)
        mevcut = len([f for f in os.listdir(klasor)
                      if f.startswith(f"{sinif}__{kisi}__") and not f.endswith(".rx2.csv")])
        self.durum = {"aktif": True, "sinif": sinif, "ad": config.SINIF_ADLARI.get(sinif, sinif), "kisi": kisi, "oda": oda,
                      "adet": adet, "i": 0, "faz": "hazir", "kalan": 0, "sonuc": [], "mevcut": mevcut}
        try:
            for i in range(adet):
                if self.dur_iste:
                    break
                self._bekle(3.0, "geri", i=i + 1)
                if self.dur_iste:
                    break
                with self.kilit:
                    self.satirlar = []
                    self.satirlar2 = []
                self._bekle(sure, "kayit", i=i + 1)
                with self.kilit:
                    satirlar, self.satirlar = self.satirlar, None
                    satirlar2, self.satirlar2 = self.satirlar2, None
                if self.dur_iste:
                    break
                hz = len(satirlar) / sure
                kayip = 1 - len(satirlar) / (satirlar[-1][1] - satirlar[0][1] + 1) if len(satirlar) > 1 else 1
                tamam = hz >= 0.8 * config.FS and kayip < 0.1
                kok = f"{sinif}__{kisi}__{oda}__{mevcut + i:03d}__{int(time.time())}"
                ad = f"{kok}.csv"
                with open(os.path.join(klasor, ad), "w", newline="") as f:
                    w = csv.writer(f); w.writerow(co.CSV_BASLIK); w.writerows(satirlar)
                rx2_bilgi = ""
                if satirlar2 and len(satirlar2) >= 30:
                    with open(os.path.join(klasor, f"{kok}.rx2.csv"), "w", newline="") as f2:
                        w2 = csv.writer(f2); w2.writerow(co.CSV_BASLIK); w2.writerows(satirlar2)
                    rx2_bilgi = f" + RX2({len(satirlar2) / sure:.0f} Hz)"
                with self.kilit:
                    self.durum["sonuc"] = (self.durum["sonuc"] + [{"no": i + 1, "hz": round(hz), "tamam": tamam}])[-12:]
                print(f"[KAYIT] {ad}  {hz:.0f} Hz{rx2_bilgi}  {'TAMAM' if tamam else 'UYARI: düşük paket hızı'}")
                if i < adet - 1:
                    self._bekle(ara, "ara", i=i + 1)
            self._yaz(faz="bitti", kalan=0, klasor=os.path.relpath(klasor, KLASOR))
        except Exception as e:
            self._yaz(faz="hata", mesaj=str(e))
        finally:
            with self.kilit:
                self.satirlar = None
                self.satirlar2 = None
            self.aktif = False
            self._yaz(aktif=False)

    def ozet(self):
        with self.kilit:
            return dict(self.durum)


# ------------------------------------------------------------------ alarm bildirimi + olay kaydı
class Bildirici:
    def __init__(self, sahte):
        self.sahte = sahte
        self.son_durum = None
        self.gonder = None
        if not sahte:
            try:
                from canli_tespit import telegram_gonder
                self.gonder = telegram_gonder
            except Exception as e:                       # requests yoksa vb.
                print("Telegram devre dışı:", e)
        if not os.path.exists(OLAY_DOSYA):
            with open(OLAY_DOSYA, "w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow(["zaman", "olay", "tepeden_sonra_sn", "hareketsiz_sn", "skor", "ortam_izi", "hz", "sahte"])

    def kontrol(self, p, motor):
        d = p.get("durum")
        if d == self.son_durum:
            return
        self.son_durum = d
        if d not in ALARMLAR:
            return
        simdi = time.time()
        tepe = round(simdi - motor.dusme_tepe_t, 1) if d == "dusme" and motor.dusme_tepe_t else ""
        with open(OLAY_DOSYA, "a", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow([datetime.now().isoformat(timespec="seconds"), d, tepe, p.get("hareketsiz_sn"),
                                    p.get("skor"), p.get("profil"), p.get("hz"), int(self.sahte)])
        if self.gonder:
            self.gonder(f"⚠️ Kamerasız Göz: {ALARMLAR[d]}\n{p.get('alt', '')}\n{datetime.now():%H:%M:%S}")


def rx2_izleyici(durum_rx2, haric_port, port2_arg, dur):
    """2. alıcı (RX2) sonradan USB'ye takılırsa sunucuyu kapatmadan otomatik bağlar."""
    from serial.tools import list_ports
    denenen_bos = {}
    while not dur.is_set():
        time.sleep(4.0)
        if durum_rx2["kaynak"] is not None:
            continue
        if port2_arg:
            k2 = co.ikinci_kaynak_ac(False, port2_arg, haric_port=haric_port)
            if k2:
                durum_rx2["kaynak"] = k2
            continue
        simdi = time.time()
        portlar = [p.device for p in list_ports.comports()
                   if p.device != haric_port and any(k in (p.description or "") for k in ("CP210", "CH340", "CH910", "USB"))]
        for prt in portlar:
            if simdi - denenen_bos.get(prt, 0) < 12.0:
                continue
            bul = co.ikinci_alici_portu_bul(sure=2.5, haric_port=haric_port)
            if bul:
                k2 = co.ikinci_kaynak_ac(False, bul, haric_port=haric_port)
                if k2:
                    durum_rx2["kaynak"] = k2
                    break
            else:
                denenen_bos[prt] = time.time()


def okuma_dongusu(kaynak, durum_rx2, motor, pay, kayitci, bildirici, dur):
    son, sayac = 0.0, 0
    while not dur.is_set():
        ornekler = kaynak.oku()
        motor.ekle(ornekler)
        kayitci.besle(ornekler)
        if hasattr(kaynak, "oku_rx2"):
            o2_kablosuz = kaynak.oku_rx2()
            if o2_kablosuz:
                motor.ekle2(o2_kablosuz)
                kayitci.besle2(o2_kablosuz)
        k2 = durum_rx2.get("kaynak")
        if k2 is not None:
            try:
                o2 = k2.oku()
                if o2:
                    motor.ekle2(o2)
                    kayitci.besle2(o2)
            except Exception as e:
                print(f"[RX2] Bağlantı kesildi ({e}), tekrar beklenecek.")
                k2.kapat()
                durum_rx2["kaynak"] = None
        if pay.kalibre_iste:
            pay.kalibre_iste = False
            motor.kalibrasyon_baslat()
        simdi = time.time()
        if simdi - son >= 0.1:
            son = simdi
            sayac += 1
            try:
                p = motor.adim(isi=(sayac % 2 == 0))
                bildirici.kontrol(p, motor)
            except Exception as e:                       # arayüz hiç donmasın
                print("motor hatası:", e)
                continue
            if "isi" in p:
                pay.son_isi = p["isi"]
            else:
                p["isi"] = pay.son_isi
            if getattr(kaynak, "su_an", None):
                p["sahte_sahne"] = kaynak.su_an
            p["kayit"] = kayitci.ozet()
            with pay.kilit:
                pay.son = json.dumps(p, ensure_ascii=False, default=lambda x: x.item() if hasattr(x, "item") else str(x))


def sunucu_yap(pay, kayitci, motor):
    class Isleyici(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _gonder(self, kod, tur, veri):
            self.send_response(kod)
            self.send_header("Content-Type", tur)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(veri)))
            self.end_headers()
            self.wfile.write(veri)

        def _json(self, kod, nesne):
            self._gonder(kod, TURLER[".json"], json.dumps(nesne, ensure_ascii=False).encode("utf-8"))

        def do_GET(self):
            yol = self.path.split("?")[0]
            if yol == "/akis":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                try:
                    while True:
                        with pay.kilit:
                            veri = pay.son
                        self.wfile.write(f"data: {veri}\n\n".encode("utf-8"))
                        self.wfile.flush()
                        time.sleep(0.1)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                    return
            if yol == "/ayar":
                return self._gonder(200, TURLER[".json"], pay.ayar.encode("utf-8"))
            ad = "index.html" if yol in ("/", "") else yol.lstrip("/")
            dosya = os.path.normpath(os.path.join(WEB, ad))
            if not dosya.startswith(WEB) or not os.path.isfile(dosya):
                return self._gonder(404, "text/plain", b"yok")
            with open(dosya, "rb") as f:
                self._gonder(200, TURLER.get(os.path.splitext(dosya)[1], "application/octet-stream"), f.read())

        def do_POST(self):
            if self.path == "/kalibre":
                pay.kalibre_iste = True
                return self._json(200, {"ok": True})
            if self.path == "/kayit":
                try:
                    n = min(int(self.headers.get("Content-Length", 0)), 4096)
                    g = json.loads(self.rfile.read(n) or b"{}")
                    hata = kayitci.baslat(str(g.get("sinif", "")), str(g.get("kisi", "")), str(g.get("oda", "")), g.get("adet", 10))
                except (ValueError, TypeError) as e:
                    hata = f"Geçersiz istek: {e}"
                return self._json(400 if hata else 200, {"ok": not hata, "hata": hata})
            if self.path == "/kayit/dur":
                kayitci.dur_iste = True
                return self._json(200, {"ok": True})
            if self.path == "/konum/ogret":
                try:
                    n = min(int(self.headers.get("Content-Length", 0)), 1024)
                    g = json.loads(self.rfile.read(n) or b"{}")
                    hata = motor.konum_ogret(str(g.get("nokta", "")))
                except Exception as e:
                    hata = f"Geçersiz istek: {e}"
                return self._json(400 if hata else 200, {"ok": not hata, "hata": hata})
            if self.path == "/konum/sifirla":
                motor.konum_sifirla()
                return self._json(200, {"ok": True})
            self._gonder(404, "text/plain", b"yok")

    return Isleyici


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--sahte", action="store_true")
    p.add_argument("--port", default=None, help="1. alıcı seri portu (boşsa otomatik)")
    p.add_argument("--port2", default=None, help="2. alıcı seri portu (boşsa otomatik)")
    p.add_argument("--http", type=int, default=8765)
    p.add_argument("--model", choices=["rf", "cnn"], default="rf")
    p.add_argument("--kalibrasyon-sn", type=float, default=None)
    p.add_argument("--tarayici-acma", action="store_true")
    args = p.parse_args()

    kaynak = co.kaynak_ac(args.sahte, args.port)
    haric = getattr(kaynak, "port", None)
    kaynak2 = co.ikinci_kaynak_ac(args.sahte, args.port2, haric_port=haric)
    if kaynak2 is None and not args.sahte:
        print("2. Alıcı (RX2) şimdilik takılı değil -> tek alıcıyla başlatılıyor (takıldığında otomatik bağlanır).")
    durum_rx2 = {"kaynak": kaynak2}

    motor = Motor(kal_sn=args.kalibrasyon_sn or (7.0 if args.sahte else 10.0),
                  model=args.model, kaydet=not args.sahte)
    pay, kayitci, bildirici = Paylasim(), Kayitci(), Bildirici(args.sahte)
    dur = threading.Event()
    threading.Thread(target=okuma_dongusu, args=(kaynak, durum_rx2, motor, pay, kayitci, bildirici, dur), daemon=True).start()
    if not args.sahte:
        threading.Thread(target=rx2_izleyici, args=(durum_rx2, haric, args.port2, dur), daemon=True).start()

    sunucu = ThreadingHTTPServer(("127.0.0.1", args.http), sunucu_yap(pay, kayitci, motor))
    sunucu.daemon_threads = True
    adres = f"http://127.0.0.1:{args.http}/"
    print(f"Arayüz: {adres}   (kapatmak için Ctrl+C)")
    print("Telegram:", "AÇIK" if (config.TELEGRAM_TOKEN and config.TELEGRAM_CHAT_ID) else "kapalı (TG_TOKEN / TG_CHAT_ID yok)")
    if not args.tarayici_acma:
        threading.Timer(1.0, lambda: webbrowser.open(adres)).start()
    try:
        sunucu.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        dur.set()
        sunucu.server_close()
        kaynak.kapat()
        if durum_rx2["kaynak"]:
            durum_rx2["kaynak"].kapat()
        print("Kapatıldı.")


if __name__ == "__main__":
    main()
