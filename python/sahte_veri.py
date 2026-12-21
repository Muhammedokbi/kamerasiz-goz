"""
SENTETİK (SAHTE) CSI ÜRETECİ
=============================
Donanım gelmeden önce tüm yazılım hattını (filtre -> öznitelik -> model ->
Telegram) test etmek için fiziksel bir çok-yollu yayılım modeliyle CSI üretir.

    H_k(t) = statik_yollar_k  +  a(t) * exp(-j*2*pi*(fc + k*df) * d(t) / c)

d(t): insan vücudundan yansıyan yolun uzunluğu, a(t): yansımanın gücü.
Yürüme, oturma, yatma ve düşme farklı d(t), a(t) eğrileri üretir.

ÖNEMLİ: Bu verilerle alınan doğruluk GERÇEK sonuç DEĞİLDİR. Sadece kodun
çalıştığını kanıtlar. Projede raporlanan tüm sonuçlar gerçek ESP32
kayıtlarından gelmelidir.

Kullanım:
    python sahte_veri.py --adet 40          # veri/ klasörüne sahte deneme dosyaları yazar
"""
import argparse
import csv
import os
import time

import numpy as np

import config

C = 3e8
FC = 2.437e9          # Kanal 6 merkez frekansı
DF = 312.5e3          # Alt taşıyıcı aralığı
K = np.array([i if i < 32 else i - 64 for i in range(64)])   # ESP32 LLTF sırası
BOS = np.zeros(64, dtype=bool)
BOS[[0] + list(range(27, 38))] = True
HAM_SINIFLAR = ["bos", "yurume", "oturma", "yatma", "dusme", "diger"]   # eğitimde 3 sınıfa eşlenir


class Oda:
    """Bir odanın sabit yansıma ortamı (duvarlar, mobilya)."""

    def __init__(self, tohum, duvar_arkasi=False):
        r = np.random.default_rng(tohum)
        n_yol = r.integers(4, 8)
        genlik = r.uniform(0.3, 1.0, n_yol)
        gecikme = r.uniform(5e-9, 80e-9, n_yol)
        faz = r.uniform(0, 2 * np.pi, n_yol)
        H = (genlik[None, :] * np.exp(-2j * np.pi * (K[:, None] * DF * gecikme[None, :]) + 1j * faz[None, :])).sum(1)
        self.statik = H / np.abs(H).mean() * 20.0
        self.insan_olcek = 0.35 if duvar_arkasi else r.uniform(0.25, 0.45)
        self.gurultu = 1.4 if duvar_arkasi else 0.7
        self.d_taban = r.uniform(3.0, 6.0)


def _smooth(s):
    s = np.clip(s, 0, 1)
    return s * s * (3 - 2 * s)


class SahteCSI:
    def __init__(self, oda, kisi_hiz=1.0, tohum=None):
        self.oda = oda
        self.hiz = kisi_hiz
        self.r = np.random.default_rng(tohum)
        self.d = oda.d_taban + self.r.uniform(-0.5, 0.5)
        self.a = 1.0          # 0 = oda boş
        self.agc = 1.0

    # ---- insan yörüngeleri ----
    def _yorunge(self, sinif, N, fs):
        r, t = self.r, np.arange(N) / fs
        d = np.full(N, self.d)
        a = np.full(N, self.a)
        sallanma = 0.004 * np.sin(2 * np.pi * r.uniform(0.2, 0.33) * t + r.uniform(0, 6)) \
            + np.cumsum(r.normal(0, 0.0004, N))
        if sinif == "bos":
            a[:] = 0.0
            return d, a
        if sinif == "normal":                     # 3 sınıflı düzende karışık günlük hareket
            sinif = str(r.choice(["yurume", "oturma", "yatma", "diger"]))
        # Hareketler ayakta başlar: yansıma gücü "ayakta" seviyesine döner
        a0 = 1.0 if sinif != "sabit" else (self.a or 1.0)
        a[:] = a0
        if sinif == "yurume":
            v = r.uniform(0.6, 1.2) * self.hiz * r.choice([-1, 1])
            adim = r.uniform(1.6, 2.2) * self.hiz
            d = self.d + v * t + 0.03 * np.sin(2 * np.pi * adim * t)
            a = a0 * (1 + 0.25 * np.sin(2 * np.pi * 0.3 * t + r.uniform(0, 6)))
            return d, a
        if sinif == "sabit":
            return d + sallanma, a
        if sinif == "diger":                      # zor negatifler
            tur = r.integers(0, 3)
            t0 = r.uniform(0.8, 2.0)
            if tur == 0:                          # yürü, aniden dur
                v = r.uniform(0.7, 1.3) * self.hiz * r.choice([-1, 1])
                t_dur = t0 + r.uniform(1.5, 2.5)
                tt = np.clip(t, t0, t_dur) - t0
                d = self.d + v * tt + 0.03 * np.sin(2 * np.pi * 1.9 * t) * ((t > t0) & (t < t_dur)) + sallanma
            elif tur == 1:                        # eğil, yerden al, doğrul
                T = r.uniform(1.2, 2.0) / self.hiz
                s = np.sin(np.pi * np.clip((t - t0) / T, 0, 1))
                d = self.d + r.choice([-1, 1]) * r.uniform(0.3, 0.6) * s + sallanma
                a = a0 * (1 - 0.35 * s)
            else:                                 # hızlı oturma (sandalyeye çöker gibi)
                T = r.uniform(0.6, 0.9) / self.hiz
                s = _smooth((t - t0) / T)
                d = self.d + r.choice([-1, 1]) * r.uniform(0.25, 0.45) * s + sallanma
                a = a0 * (1 - 0.25 * s)
            return d, a
        # olay sınıfları: başlangıç anı rastgele
        t0 = r.uniform(1.0, 2.3)
        if sinif == "oturma":
            T, delta, a_son = r.uniform(1.2, 2.0) / self.hiz, r.uniform(0.25, 0.5), 0.75
            s = _smooth((t - t0) / T)
        elif sinif == "yatma":
            T, delta, a_son = r.uniform(2.0, 3.2) / self.hiz, r.uniform(0.5, 0.9), 0.45
            s = _smooth((t - t0) / T)
        elif sinif == "dusme":
            T, delta, a_son = r.uniform(0.45, 0.8) / self.hiz, r.uniform(0.8, 1.3), 0.4
            u = np.clip((t - t0) / T, 0, 1)
            s = u ** 2                                  # serbest düşme: hızlanarak
            sonra = np.clip(t - (t0 + T), 0, None)
            s = s + (sonra > 0) * 0.04 * np.exp(-sonra / 0.15) * np.sin(2 * np.pi * 4 * sonra)  # sekme
        else:
            raise ValueError(sinif)
        yon = r.choice([-1, 1])
        d = self.d + yon * delta * s + sallanma
        a = a0 * (1 + (a_son - 1) * np.clip(s, 0, 1))
        return d, a

    def uret(self, sinif, sure_sn, fs=config.FS):
        N = int(sure_sn * fs)
        d, a = self._yorunge(sinif, N, fs)
        r, oda = self.r, self.oda
        olcek = oda.insan_olcek * np.abs(oda.statik).mean()
        f = FC + K * DF
        H = oda.statik[None, :] + (a * olcek)[:, None] * np.exp(-2j * np.pi * f[None, :] * d[:, None] / C)
        H = H + oda.gurultu * (r.normal(size=H.shape) + 1j * r.normal(size=H.shape)) / np.sqrt(2)
        # Otomatik kazanç kontrolü (AGC): yavaş kayma + ara sıra basamak
        agc = self.agc * np.exp(np.cumsum(r.normal(0, 0.0015, N)))
        if r.random() < 0.15:
            agc[r.integers(0, N):] *= r.uniform(0.88, 1.12)
        self.agc = float(agc[-1])
        A = np.abs(H) * agc[:, None]
        # ESP32'de görülen ani dürtü (impulse) bozulmaları
        bozuk = r.random(N) < 0.004
        A[bozuk] *= r.uniform(0.2, 2.5, (bozuk.sum(), 64))
        A = np.round(np.clip(A, 0, 127))
        A[:, BOS] = 0
        rssi = np.round(-45 + 20 * np.log10(A[:, ~BOS].mean(1) / 20 + 1e-6) + r.normal(0, 0.7, N)).astype(int)
        self.d, self.a = float(d[-1]), float(a[-1])
        return A.astype(int), rssi


def dosya_yaz(yol, A, rssi, fs=config.FS):
    with open(yol, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["zaman_pc", "sira", "zaman_us", "rssi"] + [f"g{i}" for i in range(64)])
        t0 = time.time()
        for i in range(len(A)):
            w.writerow([f"{t0 + i / fs:.3f}", i, int(i * 1e6 / fs), int(rssi[i])] + A[i].tolist())


def main():
    p = argparse.ArgumentParser(description="Sahte CSI veri seti üret (sadece yazılım testi için)")
    p.add_argument("--adet", type=int, default=40, help="Her sınıf x kişi x oda için deneme sayısı")
    p.add_argument("--klasor", default=os.path.join(config.VERI_KLASORU, "sahte"))
    args = p.parse_args()
    os.makedirs(args.klasor, exist_ok=True)
    odalar = {"odaA": Oda(1), "odaB": Oda(2), "duvar": Oda(1, duvar_arkasi=True)}
    kisiler = {"ali": 1.0, "ayse": 0.85}
    say = 0
    for oda_adi, oda in odalar.items():
        for kisi, hiz in kisiler.items():
            adet = args.adet if oda_adi == "odaA" else max(5, args.adet // 3)
            for sinif in HAM_SINIFLAR:
                for i in range(adet):
                    gen = SahteCSI(oda, kisi_hiz=hiz * np.random.uniform(0.9, 1.1))
                    A, rssi = gen.uret(sinif, config.KAYIT_SURESI_SN)
                    ad = f"{sinif}__{kisi}__{oda_adi}__{i:03d}__sahte.csv"
                    dosya_yaz(os.path.join(args.klasor, ad), A, rssi)
                    say += 1
    print(f"{say} sahte deneme yazıldı -> {args.klasor}")


if __name__ == "__main__":
    main()
