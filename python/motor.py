"""
TESPİT MOTORU (Güncellenmiş):
- Boş oda kalibrasyonu + gerçekçi Ortam İzi (profil) eşiği
- Banyodan Çıkış vs. Düşme Sonrası Hareketsizlik ayrımı (profil kilidi)
- Eğitilmiş Yapay Zekâ (RF/CNN) + Kural Tabanlı Hibrit Karar Mekanizması
- Taban Zehirlenmesi (Baseline Poisoning) koruması (180 sn bekleme)
"""
import json
import os
import time
from collections import deque
from datetime import datetime

import numpy as np

import config
import csi_ortak as co

FS = config.FS
GECMIS_SN = 20
TAMPON = GECMIS_SN * FS + 200
KAL_DOSYA = config.KALIBRASYON_DOSYA
KONUM_DOSYA = config.KONUM_DOSYA

GUCLU = 4.0                  # ani / güçlü hareket eşiği (düşme tepesi adayı)
DUSME_SAKIN_SN = 2.0         # tepeden sonra bu kadar sakinlik -> olası düşme kontrolü
DUSME_GOSTER_SN = 12.0
KALKAMADI_SN = 15.0
MIKRO_SN = 4.0               # mikro hareket ortalama penceresi
PROFIL_SN = 2.0              # ortam izi penceresi
VARLIK_TUTMA_SN = 4.0        # varlık göstergesi düşünce "biri var" bu kadar daha tutulur
TABAN_GUNCELLEME_BEKLE_SN = 180.0  # Son hareketten 3 dk geçmeden boş oda tabanını güncelleme!

BASLIK = {
    "bekle": ("Bağlanıyor", "Alıcı karttan veri bekleniyor"),
    "kal": ("Kalibrasyon", "Odadan çık ya da kıpırdama. Boş oda öğreniliyor."),
    "bos": ("Oda boş", "Algılama bölgesinde kimse yok"),
    "var": ("Odada biri var", "Sakin oturuyor, dinleniyor ya da uyuyor"),
    "hareket": ("Hareket algılandı", "Biri yürüyor ya da hareket ediyor"),
    "guclu": ("Güçlü hareket", "Ani ve güçlü hareket"),
    "dusme": ("Düşme algılandı", "Ani güçlü hareket + içeride hareketsizlik"),
    "acil": ("Kişi kalkamadı", "Düşmeden sonra içeride hareket yok"),
    "hareketsiz": ("Uzun süredir hareketsiz", "Odada biri var ama hiç kıpırdamıyor"),
}


def aktivite(Xf, fs=FS, pencere_sn=0.5):
    w = max(2, int(pencere_sn * fs))
    if len(Xf) <= w:
        return np.zeros(len(Xf))
    Xn = Xf / (Xf.mean() + 1e-6)
    sifir = np.zeros((1, Xn.shape[1]))
    c1 = np.cumsum(np.vstack([sifir, Xn]), axis=0)
    c2 = np.cumsum(np.vstack([sifir, Xn ** 2]), axis=0)
    s1, s2 = c1[w:] - c1[:-w], c2[w:] - c2[:-w]
    a = np.sqrt(np.maximum(s2 / w - (s1 / w) ** 2, 0)).mean(axis=1) * 100
    return np.concatenate([np.full(w - 1, a[0]), a])


def pca_temizle(X, k=config.PCA_BILESEN):
    if not k or len(X) <= k:
        return X
    m = X.mean(axis=0)
    U, S, Vt = np.linalg.svd(X - m, full_matrices=False)
    return (U[:, :k] * S[:k]) @ Vt[:k] + m


class Kalman1D:
    def __init__(self, q=0.02, r=0.15, hizli=60.0):
        self.q, self.r, self.hizli = q, r, hizli
        self.x, self.p = None, 1.0

    def guncelle(self, z):
        if self.x is None:
            self.x = float(z)
            return self.x
        p_on = self.p + self.q
        yenilik = z - self.x
        if yenilik * yenilik > 9 * (p_on + self.r):
            p_on = self.p + self.q * self.hizli
        k = p_on / (p_on + self.r)
        self.x += k * yenilik
        self.p = (1 - k) * p_on
        return self.x


def kayan_ort(a, w):
    if len(a) <= w:
        return np.array([a.mean()]) if len(a) else np.zeros(1)
    c = np.cumsum(np.r_[0.0, a])
    return (c[w:] - c[:-w]) / w


def profil(X):
    m = X.mean(axis=0)
    return m / (m.mean() + 1e-6)


def profil_farki(X, taban):
    return float(np.abs(profil(X) - taban).mean() * 100)


def json_yaz(yol, nesne):
    """JSON'u önce geçici dosyaya yazıp sonra yerine koyar: yazarken elektrik kesilse bile dosya bozulmaz."""
    gecici = yol + ".tmp"
    with open(gecici, "w", encoding="utf-8") as f:
        json.dump(nesne, f, ensure_ascii=False, indent=2)
    os.replace(gecici, yol)


def model_yukle(tur="rf"):
    yol = os.path.join(config.MODEL_KLASORU, "rf.joblib" if tur == "rf" else "cnn.pt")
    if not os.path.exists(yol):
        return None, "Henüz eğitilmiş model yok"
    try:
        from canli_tespit import Siniflandirici
        return Siniflandirici(tur), ""
    except BaseException as e:            # SystemExit dahil: arayüz modelsiz de çalışmalı
        if tur != "rf":
            sf, _ = model_yukle("rf")
            if sf is not None:
                return sf, f"{tur.upper()} yüklenemedi ({e}); Random Forest kullanılıyor"
        return None, f"Model yüklenemedi: {e}"


class Motor:
    def __init__(self, kal_sn=10.0, model="rf", kaydet=True):
        self.kal_sn = kal_sn
        self.kaydet = kaydet
        self.ham = deque(maxlen=TAMPON)
        self.zaman = deque(maxlen=TAMPON)
        self.rssi = deque(maxlen=TAMPON)  # AI penceresiyle eşleşsin diye TAMPON yapıldı
        self.ham2 = deque(maxlen=TAMPON)
        self.zaman2 = deque(maxlen=TAMPON)
        self.rssi2 = deque(maxlen=TAMPON)
        self.sf, self.model_notu = model_yukle(model)
        self.model_turu = self.sf.tur if self.sf is not None else model
        self.dusme_esigi = self.sf.dusme_esigi if self.sf is not None else config.DUSME_OLASILIK_ESIGI
        self.L = int(config.PENCERE_SN * FS)
        self.kal = None
        self.taban = None
        self.kal2 = None
        self.taban2 = None
        self.kal_bas = time.time()
        self.kal_aktif = True
        self.dusme_t = None
        self.dusme_tepe_t = 0.0
        self.son_hareket_t = time.time()
        self.son_mikro_t = time.time()
        self.son_varlik_t = 0.0
        self.son_ai_t = 0.0
        self.ai_P = None
        self.ai_dusme_gecmis = deque(maxlen=3)
        self.durum = "bekle"
        self.olaylar = deque(maxlen=8)
        self._son_olay_kod = None
        self.kf = {k: Kalman1D() for k in ("skor", "mikro", "profil")}
        self.hareket_aktif = self.var_aktif = False
        self._konum_hazirla()

    def _konum_hazirla(self):
        W, D, _ = config.ODA_BOYUT
        alici2 = getattr(config, "ALICI2_KONUM", (2.80, 2.30, 0.9))
        gx = np.linspace(0.30, W - 0.30, 29)
        gy = np.linspace(0.30, D - 0.30, 25)
        self._GX, self._GY = np.meshgrid(gx, gy)
        tx = np.array(config.VERICI_KONUM[:2], dtype=float)
        rx1 = np.array(config.ALICI_KONUM[:2], dtype=float)
        rx2 = np.array(alici2[:2], dtype=float)
        self._tx2d, self._rx1_2d, self._rx2_2d = tx, rx1, rx2
        L1 = max(float(np.hypot(*(rx1 - tx))), 0.1)
        L2 = max(float(np.hypot(*(rx2 - tx))), 0.1)
        d_tx = np.maximum(np.hypot(self._GX - tx[0], self._GY - tx[1]), 0.32)
        d_rx1 = np.maximum(np.hypot(self._GX - rx1[0], self._GY - rx1[1]), 0.32)
        d_rx2 = np.maximum(np.hypot(self._GX - rx2[0], self._GY - rx2[1]), 0.32)
        self._dd1 = d_tx + d_rx1 - L1
        self._dd2 = d_tx + d_rx2 - L2
        # Bistatik Fresnel saçılma modeli: dar V-üçgeninde bile RX1 / RX2 oranını ve TX yakınlığını çözer
        F1 = np.exp(-np.maximum(self._dd1, 0.0) / 0.30)
        F2 = np.exp(-np.maximum(self._dd2, 0.0) / 0.30)
        G1 = (0.5 * L1 / (d_tx * d_rx1)) ** 0.65
        G2 = (0.5 * L2 / (d_tx * d_rx2)) ** 0.65
        self._S1 = (0.12 + 0.88 * F1) * G1
        self._S2 = (0.12 + 0.88 * F2) * G2
        self._R_grid = self._S1 / (self._S1 + self._S2 + 1e-6)
        self._E_grid = 0.5 * (self._S1 + self._S2)
        duvar_mes = np.minimum(np.minimum(self._GX, W - self._GX), np.minimum(self._GY, D - self._GY))
        self._prior = np.clip(duvar_mes / 0.45, 0.35, 1.0)
        merkez = (tx + rx1 + rx2) / 3.0
        self.konum_xy = [float(merkez[0]), float(merkez[1])]
        self._son_zus2 = None
        self._son_Xf1 = None
        self._son_Xf2 = None

        # 4 referans nokta koordinatı (kart üçgenine göre otomatik hesaplanır)
        u_tx = (0.5 * (rx1 + rx2) - tx)
        u_tx /= max(float(np.hypot(*u_tx)), 1e-6)
        u_r1 = (tx - rx1) / max(float(np.hypot(*(tx - rx1))), 1e-6)
        u_r2 = (tx - rx2) / max(float(np.hypot(*(tx - rx2))), 1e-6)
        self.referans_noktalar = {
            "tx":   {"ad": "TX Önü",  "xy": [round(float(tx[0] + u_tx[0] * 0.45), 2), round(float(tx[1] + u_tx[1] * 0.45), 2)]},
            "orta": {"ad": "Orta",    "xy": [round(float(merkez[0]), 2), round(float(merkez[1]), 2)]},
            "rx1":  {"ad": "RX1 Önü", "xy": [round(float(rx1[0] + u_r1[0] * 0.42), 2), round(float(rx1[1] + u_r1[1] * 0.42), 2)]},
            "rx2":  {"ad": "RX2 Önü", "xy": [round(float(rx2[0] + u_r2[0] * 0.42), 2), round(float(rx2[1] + u_r2[1] * 0.42), 2)]},
        }
        self.konum_izleri = {}
        if os.path.exists(KONUM_DOSYA):
            try:
                with open(KONUM_DOSYA, encoding="utf-8") as f:
                    self.konum_izleri = json.load(f)
            except Exception:
                self.konum_izleri = {}

    def _anlik_parmak_izi(self):
        if self._son_Xf1 is None or self.taban is None:
            return None
        d1 = (profil(self._son_Xf1) - self.taban) * 100.0
        if self._son_Xf2 is not None and self.taban2 is not None:
            d2 = (profil(self._son_Xf2) - self.taban2) * 100.0
        else:
            d2 = np.zeros_like(d1)
        return np.concatenate([d1, d2])

    def konum_ogret(self, kod):
        if kod not in self.referans_noktalar:
            return "Geçersiz referans noktası"
        iz = self._anlik_parmak_izi()
        if iz is None:
            return "Önce boş oda kalibrasyonunun bitmesini bekle"
        ref = self.referans_noktalar[kod]
        self.konum_izleri[kod] = {
            "ad": ref["ad"],
            "xy": ref["xy"],
            "vektor": [round(float(v), 4) for v in iz],
            "zaman": datetime.now().strftime("%H:%M:%S"),
        }
        if self.kaydet:
            try:
                json_yaz(KONUM_DOSYA, self.konum_izleri)
            except OSError as e:
                print(f"UYARI: konum parmak izi kaydedilemedi: {e}")
        print(f"[KONUM ÖĞRETİLDİ] {ref['ad']} -> {ref['xy']}")
        return None

    def konum_sifirla(self):
        self.konum_izleri = {}
        if os.path.exists(KONUM_DOSYA):
            try:
                os.remove(KONUM_DOSYA)
            except OSError:
                pass

    def ekle(self, ornekler):
        for t, sira, zus, rssi, a in ornekler:
            self.ham.append(a)
            self.zaman.append(t)
            self.rssi.append(rssi)

    def ekle2(self, ornekler):
        for t, sira, zus, rssi, a in ornekler:
            # 802.11 MAC katmanı tekrar paketlerini (< 6.5 ms) ayıkla -> tam ~100 Hz akış
            if self._son_zus2 is not None and 0 <= (zus - self._son_zus2) < 6500:
                continue
            self._son_zus2 = zus
            self.ham2.append(a)
            self.zaman2.append(t)
            self.rssi2.append(rssi)

    def kalibrasyon_baslat(self):
        self.kal_bas = time.time()
        self.kal_aktif = True
        self.kal2 = None
        self.taban2 = None
        self.dusme_t = None
        self.ai_dusme_gecmis.clear()
        print("[KALİBRASYON] başladı: odadan çık ya da kıpırdama...")

    def _hat_kalibre_hesapla(self, A, R=None, fs=FS):
        fs = max(25, int(round(fs)))
        Xf = co.on_isle(A, fs=fs)
        a = aktivite(pca_temizle(Xf), fs=fs)[fs // 2:]
        e = co.hareket_egrisi(Xf, fs=fs)[fs // 2:]
        esik = float(max(np.percentile(a, 99) * 1.5, np.median(a) * 2.5, 1e-3))
        m = kayan_ort(a, max(2, int(MIKRO_SN * fs)))
        esik_mikro = float(max(np.percentile(m, 99) * 1.3, np.median(a) * 1.4, 1e-3))
        taban = profil(Xf)
        pw = max(2, int(PROFIL_SN * fs))
        farklar = [profil_farki(Xf[i:i + pw], taban) for i in range(0, len(Xf) - pw + 1, max(1, fs // 4))]
        esik_profil = float(max(np.percentile(farklar, 95) * 1.6, np.median(farklar) * 2.2, 1.1))
        uyari = bool(np.percentile(a, 99) > 4 * np.median(a))
        kal = {
            "zaman": datetime.now().isoformat(timespec="seconds"),
            "aktivite_esigi": esik,
            "mikro_esigi": esik_mikro,
            "profil_esigi": esik_profil,
            "hareket_esigi": float(max(np.percentile(e, 99) * 1.5, np.median(e) * 2.5, 1e-3)),
            "rssi_taban": float(np.median(R)) if (R is not None and len(R)) else None,
            "hareket_uyarisi": uyari,
            "ornek": int(len(A)),
            "taban": [round(float(v), 5) for v in taban],
        }
        return kal, taban

    def _kalibrasyonu_bitir(self):
        z = np.array(self.zaman)
        mask = z >= self.kal_bas + 1.0
        A = np.array(self.ham)[mask]
        R = np.array(self.rssi)[mask] if len(self.rssi) == len(z) else None
        if len(A) < 4 * FS:
            print("[KALİBRASYON] yeterli veri yok, tekrar deneniyor.")
            self.kalibrasyon_baslat()
            return
        self.kal, self.taban = self._hat_kalibre_hesapla(A, R)
        esik = self.kal["aktivite_esigi"]
        esik_mikro = self.kal["mikro_esigi"]
        esik_profil = self.kal["profil_esigi"]
        uyari = self.kal["hareket_uyarisi"]

        if len(self.zaman2) >= 120:
            z2 = np.array(self.zaman2)
            m2 = z2 >= self.kal_bas + 1.0
            A2 = np.array(self.ham2)[m2]
            R2 = np.array(self.rssi2)[m2] if len(self.rssi2) == len(z2) else None
            z2_m = z2[m2]
            if len(A2) >= 120 and z2_m[-1] > z2_m[0]:
                fs2_kal = (len(z2_m) - 1) / max(z2_m[-1] - z2_m[0], 0.5)
                self.kal2, self.taban2 = self._hat_kalibre_hesapla(A2, R2, fs=fs2_kal)
                print(f"[KALİBRASYON RX2] bitti: hareket={self.kal2['aktivite_esigi']:.3f} profil={self.kal2['profil_esigi']:.3f}")

        self.kf = {k: Kalman1D() for k in ("skor", "mikro", "profil")}
        self.hareket_aktif = self.var_aktif = False
        self.kal_aktif = False
        self.son_hareket_t = time.time()
        self.son_mikro_t = time.time()
        self.son_varlik_t = 0.0
        self.ai_dusme_gecmis.clear()

        if self.kaydet:
            try:
                kayit_obj = dict(self.kal)
                if self.kal2:
                    kayit_obj["rx2"] = self.kal2
                json_yaz(KAL_DOSYA, kayit_obj)
            except OSError as e:
                print(f"UYARI: kalibrasyon kaydedilemedi: {e}")
        print(f"[KALİBRASYON] bitti: hareket={esik:.3f} mikro={esik_mikro:.3f} profil={esik_profil:.3f}"
              + ("  UYARI: kalibrasyonda hareket vardı!" if uyari else ""))
        self._olay("kalibrasyon")

    def _olay(self, kod):
        if kod == self._son_olay_kod:
            return
        self._son_olay_kod = kod
        ozel = {
            "kalibrasyon": "Kalibrasyon tamamlandı",
            "cikis": "Odadan çıkış algılandı (alarm iptal)",
        }
        ad = ozel.get(kod, BASLIK.get(kod, (kod,))[0])
        self.olaylar.appendleft({"saat": datetime.now().strftime("%H:%M:%S"), "kod": kod, "ad": ad})

    def _bolge_adi(self, x, y):
        p = np.array([x, y])
        d_tx = float(np.hypot(*(p - self._tx2d)))
        d_r1 = float(np.hypot(*(p - self._rx1_2d)))
        d_r2 = float(np.hypot(*(p - self._rx2_2d)))
        if d_tx < 0.78 and d_tx <= min(d_r1, d_r2):
            return "Verici (TX) Önü"
        if d_r1 < 0.72 and d_r1 <= d_r2:
            return "Alıcı 1 (RX1) Önü"
        if d_r2 < 0.72 and d_r2 < d_r1:
            return "Alıcı 2 (RX2) Önü"
        merkez = (self._tx2d + self._rx1_2d + self._rx2_2d) / 3.0
        if float(np.hypot(*(p - merkez))) < 0.70:
            return "Orta Alan"
        return "RX1 Tarafı" if d_r1 <= d_r2 else "RX2 Tarafı"

    def _konum_hesapla(self, rx2_aktif, e1_net, e2_net, rssi1_dus, rssi2_dus, hareketli):
        yontem = "fiziksel"
        if rx2_aktif:
            # 1) Fiziksel bistatik saçılma modeli: (S1, S2) doğrudan (e1, e2) çiftiyle eşleşir
            #    - S1 yüksek, S2 düşük -> RX1 Önü
            #    - S1 düşük, S2 yüksek -> RX2 Önü
            #    - İkisi de çok yüksek -> TX Önü (ortak tepe)
            #    - İkisi de orta       -> Üçgenin Orta Alanı
            e1 = max(e1_net + 0.85 * max(0.0, rssi1_dus - 1.5), 0.05)
            e2 = max(e2_net + 0.85 * max(0.0, rssi2_dus - 1.5), 0.05)
            s1_obs = float(np.clip(e1 / 9.0, 0.08, 1.85))
            s2_obs = float(np.clip(e2 / 9.0, 0.08, 1.85))
            r_obs = (e1 + 0.35) / (e1 + e2 + 0.70)
            logL = (
                -0.5 * ((self._S1 - s1_obs) / 0.38) ** 2
                -0.5 * ((self._S2 - s2_obs) / 0.38) ** 2
                -0.5 * ((self._R_grid - r_obs) / 0.14) ** 2
            )
            P = np.exp(logL - logL.max()) * self._prior
            P /= P.sum() + 1e-12
            hx, hy = float((P * self._GX).sum()), float((P * self._GY).sum())

            # 2) Öğretilmiş CSI parmak izi noktaları varsa (en az 2 nokta) birleştir
            if len(self.konum_izleri) >= 2:
                iz = self._anlik_parmak_izi()
                if iz is not None:
                    noktalar, uzakliklar = [], []
                    for kayit in self.konum_izleri.values():
                        v = np.asarray(kayit["vektor"], dtype=float)
                        if len(v) == len(iz):
                            noktalar.append(kayit["xy"])
                            uzakliklar.append(float(np.mean(np.abs(iz - v))))
                    if len(noktalar) >= 2:
                        u = np.asarray(uzakliklar)
                        ag = np.exp(-(u - u.min()) / max(1.8, float(np.std(u)) * 0.85))
                        ag /= ag.sum() + 1e-12
                        xy_arr = np.asarray(noktalar, dtype=float)
                        fx, fy = float((ag * xy_arr[:, 0]).sum()), float((ag * xy_arr[:, 1]).sum())
                        oran = 0.78 if len(noktalar) >= 3 else 0.60
                        hx = oran * fx + (1.0 - oran) * hx
                        hy = oran * fy + (1.0 - oran) * hy
                        yontem = "parmak_izi"
        else:
            orta = 0.5 * (self._tx2d + self._rx1_2d)
            yon = self._rx1_2d - self._tx2d
            dik = np.array([-yon[1], yon[0]])
            dik /= max(float(np.hypot(*dik)), 1e-6)
            sapma = np.clip(0.65 / (1.0 + 0.35 * max(e1_net, 0.1)), 0.0, 0.55)
            hedef = orta + dik * sapma
            W, D, _ = config.ODA_BOYUT
            hx = float(np.clip(hedef[0], 0.4, W - 0.4))
            hy = float(np.clip(hedef[1], 0.4, D - 0.4))

        alfa = 0.28 if hareketli else 0.12
        self.konum_xy[0] += alfa * (hx - self.konum_xy[0])
        self.konum_xy[1] += alfa * (hy - self.konum_xy[1])
        kx, ky = self.konum_xy
        return {
            "x": round(kx, 2),
            "y": round(ky, 2),
            "bolge": self._bolge_adi(kx, ky),
            "cift": bool(rx2_aktif),
            "yontem": yontem,
        }

    def adim(self, isi=True):
        simdi = time.time()
        z = np.array(self.zaman)
        hz = 0.0
        if len(z) > FS and z[-1] > z[0]:
            hz = len(z[z > simdi - 2.0]) / 2.0 if len(z) > 2 * FS else (len(z) - 1) / (z[-1] - z[0])
        son_rssi = list(self.rssi)[-FS:]
        rssi1_ort = float(np.mean(son_rssi)) if son_rssi else None

        z2 = np.array(self.zaman2)
        hz2 = 0.0
        if len(z2) > FS // 2 and z2[-1] > z2[0]:
            hz2 = len(z2[z2 > simdi - 2.0]) / 2.0 if len(z2) > 2 * FS else (len(z2) - 1) / max(z2[-1] - z2[0], 0.1)
            if simdi - z2[-1] > 3.0:
                hz2 = 0.0
        son_rssi2 = list(self.rssi2)[-FS:]
        rssi2_ort = float(np.mean(son_rssi2)) if (son_rssi2 and hz2 > 0) else None
        rx2_aktif = bool(hz2 >= 15.0 and len(self.ham2) >= 50)

        cikti = {
            "hz": round(hz, 1),
            "rssi": round(rssi1_ort, 1) if rssi1_ort is not None else None,
            "rx2": {
                "aktif": rx2_aktif,
                "hz": round(hz2, 1),
                "rssi": round(rssi2_ort, 1) if rssi2_ort is not None else None,
            },
            "konum": None,
            "konum_noktalar": list(self.konum_izleri.keys()),
            "kal": None,
            "ai": None,
            "model_notu": self.model_notu,
        }

        if len(self.ham) < FS:
            self.durum = "bekle"
            return self._paket(cikti, 0, 0, 0, 0, [], None)

        Xf = co.on_isle(np.array(self.ham))
        akt = aktivite(pca_temizle(Xf))
        hz_x = max(hz, 1.0)
        self._son_Xf1 = Xf[-max(2, int(PROFIL_SN * hz_x)):]

        if self.kal_aktif and simdi - self.kal_bas >= self.kal_sn:
            self._kalibrasyonu_bitir()
        k = self.kal
        esik = k["aktivite_esigi"] if k else max(np.percentile(akt, 90), 1e-3)
        skor = akt / esik
        ham_akt1 = float(akt[-max(1, int(0.4 * hz_x)):].mean())
        simdiki1 = float(skor[-max(1, int(0.3 * hz_x)):].mean())
        mikro1 = profil1 = ham_prof1 = 0.0
        if k and self.taban is not None:
            mikro1 = float(akt[-max(1, int(MIKRO_SN * hz_x)):].mean() / k["mikro_esigi"])
            ham_prof1 = profil_farki(self._son_Xf1, self.taban)
            profil1 = ham_prof1 / k["profil_esigi"]

        # 2. Alıcı (RX2) sinyali ve sonradan takılırsa otomatik kalibrasyonu
        simdiki2 = mikro2 = profil2 = ham_akt2 = ham_prof2 = 0.0
        esik2 = 1.0
        if rx2_aktif:
            A2_ham = np.array(self.ham2)
            hz2_x = max(25.0, hz2)
            fs2 = int(round(min(100.0, hz2_x)))
            kal_penc = max(150, int(4 * hz2_x))
            if self.kal2 is None and not self.kal_aktif and len(A2_ham) >= kal_penc and self.durum == "bos":
                self.kal2, self.taban2 = self._hat_kalibre_hesapla(A2_ham[-kal_penc:], np.array(self.rssi2)[-kal_penc:], fs=fs2)
                print(f"[KALİBRASYON RX2 - OTOMATİK] hareket={self.kal2['aktivite_esigi']:.3f} profil={self.kal2['profil_esigi']:.3f}")
            Xf2 = co.on_isle(A2_ham, fs=fs2)
            akt2 = aktivite(pca_temizle(Xf2), fs=fs2)
            self._son_Xf2 = Xf2[-max(2, int(PROFIL_SN * hz2_x)):]
            esik2 = self.kal2["aktivite_esigi"] if self.kal2 else max(np.percentile(akt2, 90), 1e-3)
            skor2_dizi = akt2 / esik2
            ham_akt2 = float(akt2[-max(1, int(0.4 * hz2_x)):].mean())
            simdiki2 = float(skor2_dizi[-max(1, int(0.3 * hz2_x)):].mean())
            if self.kal2 and self.taban2 is not None:
                mikro2 = float(akt2[-max(1, int(MIKRO_SN * hz2_x)):].mean() / self.kal2["mikro_esigi"])
                ham_prof2 = profil_farki(self._son_Xf2, self.taban2)
                profil2 = ham_prof2 / self.kal2["profil_esigi"]
            cikti["rx2"]["skor"] = round(simdiki2, 2)
            cikti["rx2"]["profil"] = round(profil2, 2)
        else:
            self._son_Xf2 = None

        simdiki = max(simdiki1, 0.9 * simdiki2) if rx2_aktif else simdiki1
        mikro = max(mikro1, mikro2) if rx2_aktif else mikro1
        profil_s = max(profil1, profil2) if rx2_aktif else profil1
        ham_simdiki = simdiki
        if config.KALMAN and k:
            simdiki = self.kf["skor"].guncelle(simdiki)
            mikro = self.kf["mikro"].guncelle(mikro)
            profil_s = self.kf["profil"].guncelle(profil_s)
        varlik = max(mikro, profil_s)

        # DÜZELTME: Yapay zekâyı _karar()'dan ÖNCE çalıştır (RX1 + RX2 çift hat füzyonuyla kör açıyı kapatır!)
        if self.sf and len(Xf) >= self.L and simdi - self.son_ai_t > config.ADIM_SN:
            self.son_ai_t = simdi
            try:
                rssi_w = np.array(self.rssi)[-self.L:]
                W2_ai = r2_ai = None
                if rx2_aktif:
                    L2 = max(30, int(round(config.PENCERE_SN * fs2)))
                    if len(Xf2) >= L2:
                        W2_ai = Xf2[-L2:]
                        r2_ai = np.array(self.rssi2)[-L2:]
                try:
                    self.ai_P = self.sf.olasiliklar(Xf[-self.L:], rssi_w, W2_ai, r2_ai)
                except TypeError:
                    self.ai_P = self.sf.olasiliklar(Xf[-self.L:], rssi_w)
                if "dusme" in self.sf.siniflar:
                    di = self.sf.siniflar.index("dusme")
                    self.ai_dusme_gecmis.append(float(self.ai_P[di]) >= self.dusme_esigi)
            except Exception as e:
                self.model_notu = f"Model hatası: {e}"

        if self.sf and self.ai_P is not None:
            mod_ek = "+ÇİFT" if (getattr(self.sf, "cift_hat", False) and rx2_aktif) else ""
            cikti["ai"] = {
                "siniflar": [config.SINIF_ADLARI.get(s, s) for s in self.sf.siniflar],
                "kodlar": list(self.sf.siniflar),
                "P": [round(float(p), 3) for p in self.ai_P],
                "model": self.model_turu.upper() + mod_ek,
                "esik": round(float(self.dusme_esigi), 3),
            }

        if self.kal_aktif:
            self.durum = "kal"
        else:
            self._karar(simdi, skor, simdiki, ham_simdiki, profil_s, mikro, varlik, hz_x)
            if self.durum not in ("bekle", "kal", "bos"):
                r1_dus = (k["rssi_taban"] - rssi1_ort) if (k and k.get("rssi_taban") is not None and rssi1_ort is not None) else 0.0
                r2_dus = (self.kal2["rssi_taban"] - rssi2_ort) if (self.kal2 and self.kal2.get("rssi_taban") is not None and rssi2_ort is not None) else 0.0
                net_akt1 = max(0.0, ham_akt1 - esik / 1.5)
                net_prof1 = max(0.0, ham_prof1 - (k["profil_esigi"] / 1.6 if k else 1.1))
                net_akt2 = max(0.0, ham_akt2 - esik2 / 1.5)
                net_prof2 = max(0.0, ham_prof2 - (self.kal2["profil_esigi"] / 1.6 if self.kal2 else 1.1))
                e1_net = max(net_prof1, 1.25 * net_akt1)
                e2_net = max(net_prof2, 1.25 * net_akt2)
                cikti["konum"] = self._konum_hesapla(rx2_aktif, e1_net, e2_net, r1_dus, r2_dus, self.durum in ("hareket", "guclu"))
            # DÜZELTME (Taban Zehirlenmesi Koruması):
            # Son hareketin üzerinden 3 dk geçmeden ve düşme şüphesi varken boş oda tabanını ASLA kaydırma!
            if (self.durum == "bos"
                    and self.dusme_t is None
                    and self.taban is not None
                    and varlik < 0.4
                    and (simdi - self.son_hareket_t) > TABAN_GUNCELLEME_BEKLE_SN):
                self.taban = 0.998 * self.taban + 0.002 * profil(Xf[-int(PROFIL_SN * hz_x):])

        adim = max(1, int(round(hz_x / 10)))
        seri = [round(float(v), 2) for v in skor[::-1][::adim][::-1][-200:]]
        isi_v = None
        if isi:
            m = min(len(Xf), int(10 * hz_x))
            Z = Xf[-m:] / (Xf[-m:].mean(axis=0) + 1e-6) - 1.0
            idx = np.linspace(0, m - 1, 200).astype(int)
            isi_v = np.clip(np.round(Z[idx] * 100), -40, 40).astype(int).tolist()
        cikti["kal"] = {
            "aktif": self.kal_aktif,
            "kalan": round(max(0.0, self.kal_sn - (simdi - self.kal_bas)), 1),
            "zaman": k["zaman"][11:] if k else None,
            "uyari": k["hareket_uyarisi"] if k else False,
            "esik": round(esik, 3),
        }
        return self._paket(cikti, simdiki, mikro, profil_s, varlik, seri, isi_v)

    def _karar(self, simdi, skor, simdiki, ham_simdiki, profil_s, mikro, varlik, hz_x):
        n = len(skor)
        if simdiki > 1.0:
            self.hareket_aktif = True
        elif simdiki < 0.7:
            self.hareket_aktif = False

        if varlik > 1.0:
            self.var_aktif = True
        elif varlik < 0.75:
            self.var_aktif = False

        if self.hareket_aktif:
            self.son_hareket_t = simdi
            self.son_mikro_t = simdi
        elif mikro >= 1.10:
            # Nefes alma, koltukta hafif kıpırdanma veya yatakta dönme -> kişi canlı/normal, sayacı sıfırla
            self.son_mikro_t = simdi
        if self.hareket_aktif or self.var_aktif:
            self.son_varlik_t = simdi

        # 1) DÜŞME ADAYI TESPİTİ (Banyodan çıkış vs. Düşme filtresiyle!)
        i0, i1 = max(0, n - int(6 * hz_x)), n - int(DUSME_SAKIN_SN * hz_x)
        ai_dusme_onayi = (self.sf is not None and sum(self.ai_dusme_gecmis) >= 2)
        iceride_kutle_var = (profil_s >= 0.80) or (mikro >= 0.85)

        if self.dusme_t is None:
            if ai_dusme_onayi and iceride_kutle_var:
                # Eğitilmiş AI düşme gördü VE odada kütle hâlâ mevcut
                self.dusme_t = simdi
                self.dusme_tepe_t = simdi
                self.ai_dusme_gecmis.clear()
                print(f"{datetime.now():%H:%M:%S}  AI DÜŞME TESPİTİ (profil={profil_s:.2f})")
            elif self.sf is None and i1 > i0:
                # Henüz AI modeli yoksa kural tabanlı tespit + Ortam İzi kilidi
                parca = skor[i0:i1]
                j = int(np.argmax(parca))
                tepe = float(parca[j])
                tepe_t = simdi - (n - (i0 + j)) / hz_x
                if tepe > GUCLU and skor[i1:].max() < 1.2 and tepe_t > self.dusme_tepe_t + 3:
                    if iceride_kutle_var:
                        self.dusme_t, self.dusme_tepe_t = simdi, tepe_t
                        print(f"{datetime.now():%H:%M:%S}  OLASI DÜŞME (tepe={tepe:.1f}, profil={profil_s:.2f})")
                    else:
                        # Güçlü hareket oldu ama ardından oda BOŞ tabanına döndü -> Kişi çıktı!
                        self.dusme_tepe_t = tepe_t
                        self._olay("cikis")
                        print(f"{datetime.now():%H:%M:%S}  ODADAN ÇIKIŞ (tepe={tepe:.1f}, profil={profil_s:.2f} -> boş)")

        # 2) DÜŞME SONRASI TAKİP (Kalktı mı / Çıktı mı / Kalkamadı mı?)
        if self.dusme_t is not None:
            gecen, hareketsiz = simdi - self.dusme_t, simdi - self.son_hareket_t
            if ham_simdiki > 2.0 and gecen > 1.0:
                self.dusme_t = None                         # kişi tekrar hareket etti / kalktı
            elif gecen > 2.5 and profil_s < 0.65 and mikro < 0.65:
                self.dusme_t = None                         # oda boşaldı -> kişi odadan çıkmış!
                self._olay("cikis")
                print(f"{datetime.now():%H:%M:%S}  ODA BOŞALDI -> Düşme alarmı iptal (profil={profil_s:.2f})")
            elif hareketsiz > KALKAMADI_SN:
                self.durum = "acil"
            elif gecen < DUSME_GOSTER_SN or hareketsiz > DUSME_SAKIN_SN:
                self.durum = "dusme"
            else:
                self.dusme_t = None

        # 3) NORMAL DURUM KARARI
        if self.dusme_t is None:
            if simdiki > GUCLU:
                self.durum = "guclu"
            elif self.hareket_aktif:
                self.durum = "hareket"
            elif simdi - self.son_varlik_t < VARLIK_TUTMA_SN:
                # Oturma / uyuma sahte alarm koruması:
                # 1) Nefes/kıpırdanma (mikro >= 1.1) sayacı sıfırlar
                # 2) Gece uyku saatlerinde (UYKU_SAATLERI) uzun hareketsizlik alarmı bastırılır (düşme 7/24 aktiftir)
                uyku_aralik = getattr(config, "UYKU_SAATLERI", None)
                uykuda = False
                if uyku_aralik:
                    saat = datetime.now().hour
                    bas, bit = uyku_aralik
                    uykuda = (saat >= bas or saat < bit) if bas > bit else (bas <= saat < bit)
                tam_hareketsiz_sn = simdi - max(self.son_hareket_t, self.son_mikro_t)
                self.durum = ("hareketsiz" if (not uykuda and tam_hareketsiz_sn > config.HAREKETSIZLIK_SN)
                              else "var")
            else:
                self.durum = "bos"

        if self.durum in ("hareket", "var", "bos", "dusme", "acil", "hareketsiz"):
            self._olay(self.durum)

    def _paket(self, c, skor, mikro, profil_s, varlik, seri, isi):
        baslik, alt = BASLIK[self.durum]
        simdi = time.time()
        if self.durum == "kal" and c.get("kal"):
            alt = f"{c['kal']['kalan']:.0f} sn — odadan çık ya da kıpırdama. Boş oda öğreniliyor."
        elif self.durum == "dusme":
            alt = f"Ani hareket + içeride {simdi - self.son_hareket_t:.0f} sn hareketsizlik (Ortam izi: {profil_s:.1f})"
        elif self.durum == "acil":
            alt = f"{simdi - self.son_hareket_t:.0f} sn'dir hareket yok — kişi kalkamamış olabilir"
        elif self.durum == "hareketsiz":
            alt = f"Odada biri var ama {simdi - self.son_hareket_t:.0f} sn'dir hiç kıpırdamıyor — kontrol edin"
        elif self.durum == "bos":
            alt = f"{simdi - self.son_varlik_t:.0f} sn'dir algılama bölgesinde kimse yok" if self.son_varlik_t else alt
        c.update({
            "durum": self.durum, "baslik": baslik, "alt": alt, "skor": round(skor, 2),
            "mikro": round(mikro, 2), "profil": round(profil_s, 2), "varlik": round(varlik, 2),
            "seri": seri, "olaylar": list(self.olaylar), "guclu": GUCLU,
            "hareketsiz_sn": round(simdi - self.son_hareket_t, 1), "kalkamadi_sn": KALKAMADI_SN,
            "hareketsizlik_sn": config.HAREKETSIZLIK_SN,
        })
        if isi is not None:
            c["isi"] = isi
        return c