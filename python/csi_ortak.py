"""
Ortak fonksiyonlar: veri okuma, filtreleme, pencereleme, öznitelik çıkarma.
Diğer tüm scriptler bu dosyayı kullanır.
"""
import csv
import glob
import os
import time

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from scipy import signal, stats

import config

AKTIF = np.array(config.AKTIF_TASIYICILAR)


# =====================================================================
# 1) VERİ KAYNAKLARI  (gerçek ESP32 veya sahte üretici, aynı arayüz)
# =====================================================================
def satir_coz(satir, on_ek="CSI,"):
    """'CSI,sira,zaman_us,rssi,g0..g63' -> (sira, zaman_us, rssi, genlik[64]) ya da None."""
    if not satir.startswith(on_ek):
        return None
    p = satir.split(",")
    if len(p) != 68:
        return None
    try:
        return int(p[1]), int(p[2]), int(p[3]), np.array(p[4:], dtype=float)
    except ValueError:
        return None


class SeriKaynak:
    def __init__(self, port=config.COM_PORT, baud=config.BAUD, on_ek="CSI,"):
        import serial
        self.port = port
        self.on_ek = on_ek
        try:
            self.ser = serial.Serial(port, baud, timeout=0.05)
        except Exception as e:
            raise SystemExit(f"HATA: {port} açılamadı. Arduino Seri Port Ekranı açık mı? "
                             f"Port adı doğru mu?\nDetay: {e}")
        time.sleep(1.0)
        self.ser.reset_input_buffer()
        self._artik = b""
        self._rx2_tampon = []
        self.son_bilgi = ""

    def oku(self):
        """Şu an gelmiş tüm örnekleri döndürür: [(t_pc, sira, zaman_us, rssi, genlik64), ...]"""
        veri = self.ser.read(self.ser.in_waiting or 1)
        if not veri:
            return []
        veri = self._artik + veri
        satirlar = veri.split(b"\n")
        self._artik = satirlar.pop()
        t = time.time()
        cikti = []
        for s in satirlar:
            s = s.decode("ascii", errors="ignore").strip()
            if s.startswith("#"):
                self.son_bilgi = s
                print(s)
                continue
            c = satir_coz(s, self.on_ek)
            if c:
                cikti.append((t, *c))
                continue
            if self.on_ek == "CSI," and s.startswith("CSI2,"):
                c2 = satir_coz(s, "CSI2,")
                if c2:
                    self._rx2_tampon.append((t, *c2))
        return cikti

    def oku_rx2(self):
        """RX1 üzerinden kablosuz ESP-NOW köprüsüyle gelen RX2 örneklerini döndürür."""
        if not self._rx2_tampon:
            return []
        c, self._rx2_tampon = self._rx2_tampon, []
        return c

    def kapat(self):
        try:
            self.ser.close()
        except Exception:
            pass


class SahteKaynak:
    """Gerçek zamanlı sahte akış. senaryo: [(sinif, sure_sn), ...] döngüsel tekrar eder."""

    def __init__(self, senaryo=None, oda_tohum=1, hiz=1.0):
        from sahte_veri import Oda, SahteCSI
        self.gen = SahteCSI(Oda(oda_tohum), kisi_hiz=hiz)
        # İlk boş oda bölümü kalibrasyon süresinden (7-10 sn) ve port aramasından uzun olmalı
        self.senaryo = senaryo or [("bos", 14), ("yurume", 5), ("sabit", 4), ("oturma", 6),
                                   ("diger", 6), ("yatma", 6), ("sabit", 4), ("yurume", 4),
                                   ("dusme", 6), ("sabit", 20), ("diger", 6), ("sabit", 4)]
        self.i = 0
        self.tampon = []
        self.sira = 0
        self.t0 = time.time()
        self.uretilen = 0
        self.su_an = None
        self.son_bilgi = ""

    def _doldur(self):
        sinif, sure = self.senaryo[self.i % len(self.senaryo)]
        self.i += 1
        self.su_an = sinif
        print(f"[SAHTE SENARYO] şimdi: {sinif} ({sure} sn)")
        A, rssi = self.gen.uret(sinif, sure)
        self.tampon.extend(zip(rssi, A))

    def oku(self):
        hedef = int((time.time() - self.t0) * config.FS)
        cikti = []
        while self.uretilen < hedef:
            if not self.tampon:
                self._doldur()
            rssi, a = self.tampon.pop(0)
            cikti.append((time.time(), self.sira, int(self.sira * 1e6 / config.FS), int(rssi), a.astype(float)))
            self.sira += 1
            self.uretilen += 1
        if not cikti:
            time.sleep(0.005)
        return cikti

    def kapat(self):
        pass


def alici_portu_bul(baud=config.BAUD, sure=10.0):
    """Takılı kartlar arasında 'CSI,' satırı gönderen 1. ALICIYI bulur.
    Portlar DTR/RTS kapalı açılır, böylece verici kart yeniden başlatılmaz."""
    import serial
    from serial.tools import list_ports
    adaylar = [p.device for p in list_ports.comports()
               if any(k in (p.description or "") for k in ("CP210", "CH340", "CH910", "USB"))]
    for port in adaylar:
        try:
            s = serial.Serial()
            s.port, s.baudrate, s.timeout = port, baud, 0.2
            s.dtr = False; s.rts = False
            s.open()
        except Exception:
            continue
        t0, veri = time.time(), b""
        while time.time() - t0 < sure and b"CSI," not in veri:
            veri += s.read(4096)
            if b"CSI2," in veri and b"\nCSI," not in veri and not veri.startswith(b"CSI,"):
                break   # Bu port 2. alıcı (RX2), atla
        s.close()
        if veri.startswith(b"CSI,") or b"\nCSI," in veri:
            print(f"1. Alıcı (RX1) bulundu: {port}")
            return port
    raise SystemExit(f"Alıcı kart bulunamadı (denenen portlar: {adaylar or 'yok'}).\n"
                     "Alıcı USB'ye takılı mı, verici açık mı? Elle vermek için: --port COM4")


def ikinci_alici_portu_bul(baud=config.BAUD, sure=3.5, haric_port=None):
    """Takılı kartlar arasında 'CSI2,' satırı gönderen 2. ALICIYI (RX2) arar; yoksa None döner."""
    import serial
    from serial.tools import list_ports
    adaylar = [p.device for p in list_ports.comports()
               if p.device != haric_port and any(k in (p.description or "") for k in ("CP210", "CH340", "CH910", "USB"))]
    for port in adaylar:
        try:
            s = serial.Serial()
            s.port, s.baudrate, s.timeout = port, baud, 0.2
            s.dtr = False; s.rts = False
            s.open()
        except Exception:
            continue
        t0, veri = time.time(), b""
        while time.time() - t0 < sure and b"CSI2," not in veri:
            veri += s.read(4096)
            if veri.startswith(b"CSI,") or b"\nCSI," in veri:
                break
        s.close()
        if b"CSI2," in veri:
            print(f"2. Alıcı (RX2) bulundu: {port}")
            return port
    return None


def kaynak_ac(sahte=False, port=None):
    if sahte:
        return SahteKaynak()
    port = port or config.COM_PORT
    if not port or port.lower() == "otomatik":
        port = alici_portu_bul()
    return SeriKaynak(port, on_ek="CSI,")


def ikinci_kaynak_ac(sahte=False, port=None, haric_port=None):
    if sahte:
        return SahteKaynak(oda_tohum=7, hiz=1.0)
    port = port if port is not None else getattr(config, "COM_PORT_2", "otomatik")
    if not port or port.lower() in ("yok", "kapali", "none"):
        return None
    if port.lower() == "otomatik":
        port = ikinci_alici_portu_bul(haric_port=haric_port)
        if not port:
            return None
    try:
        return SeriKaynak(port, on_ek="CSI2,")
    except SystemExit:
        return None


# =====================================================================
# 2) DOSYA İŞLEMLERİ
# =====================================================================
CSV_BASLIK = ["zaman_pc", "sira", "zaman_us", "rssi"] + [f"g{i}" for i in range(64)]


def dosya_adi_coz(yol):
    """'dusme__ali__odaA__003__1733130000.csv' -> dict"""
    ad = os.path.basename(yol)[:-4].split("__")
    if len(ad) < 4:
        return None
    return {"sinif": ad[0], "kisi": ad[1], "oda": ad[2], "tekrar": ad[3], "yol": yol}


class VeriHatasi(ValueError):
    """Bozuk, boş ya da çok kısa kayıt dosyası."""


def _matris_oku(yol):
    """CSV'yi sağlam şekilde okur: başlığı, eksik/bozuk satırları ve sayı olmayan değerleri atlar."""
    satirlar = []
    try:
        with open(yol, newline="", encoding="utf-8", errors="ignore") as f:
            r = csv.reader(f)
            for row in r:
                if len(row) != 68:
                    continue
                try:
                    satirlar.append([float(x) for x in row])
                except ValueError:
                    continue                       # başlık ya da bozuk satır
    except OSError as e:
        raise VeriHatasi(f"{os.path.basename(yol)} okunamadı: {e}") from e
    if not satirlar:
        raise VeriHatasi(f"{os.path.basename(yol)} içinde geçerli CSI satırı yok")
    M = np.asarray(satirlar, dtype=float)
    if not np.isfinite(M).all():
        M = M[np.isfinite(M).all(axis=1)]
    return M


def deneme_oku(yol):
    """CSV dosyasını okur -> (genlik[N,64], rssi[N], sira[N])"""
    M = _matris_oku(yol)
    return M[:, 4:], M[:, 3], M[:, 1]


def deneme_zamanli_oku(yol):
    """CSV dosyasını zaman damgasıyla okur -> (zaman[N], genlik[N,64], rssi[N], sira[N])"""
    try:
        M = _matris_oku(yol)
    except VeriHatasi:
        return None
    return M[:, 0], M[:, 4:], M[:, 3], M[:, 1]


def _uzunluk_esitle(X, rssi, hedef_N):
    """İkinci alıcı dizisini doğrusal ara değerle 1. alıcının örnek sayısına (hedef_N) hizalar."""
    n = len(X)
    if n == hedef_N:
        return X, rssi
    eski = np.linspace(0.0, 1.0, n)
    yeni = np.linspace(0.0, 1.0, hedef_N)
    Xh = np.stack([np.interp(yeni, eski, X[:, j]) for j in range(X.shape[1])], axis=1)
    rh = np.interp(yeni, eski, rssi) if rssi is not None and len(rssi) == n else np.zeros(hedef_N)
    return Xh, rh


def deneme_cift_oku(yol):
    """Ana CSV (RX1) ve varsa eşlikçi .rx2.csv (RX2) dosyasını okuyup aynı zaman eksenine hizalar."""
    A1, rssi1, sira1 = deneme_oku(yol)
    if len(A1) < int(config.PENCERE_SN * config.FS):
        raise VeriHatasi(f"{os.path.basename(yol)} çok kısa ({len(A1)} örnek)")
    rssi1 = kayip_doldur(rssi1[:, None], sira1)[:, 0]
    A1 = kayip_doldur(A1, sira1)
    Xf1 = on_isle(A1)

    rx2_yol = yol[:-4] + ".rx2.csv"
    if os.path.exists(rx2_yol):
        okunan = deneme_zamanli_oku(rx2_yol)
        if okunan is not None and len(okunan[0]) >= 30:
            t2, A2, rssi2, _ = okunan
            # Tekrar paketlerini (< 6 ms) temizle
            tut = [0]
            for i in range(1, len(t2)):
                if t2[i] - t2[tut[-1]] >= 0.006:
                    tut.append(i)
            if len(tut) >= 30:
                A2, rssi2, t2 = A2[tut], rssi2[tut], t2[tut]
                sure2 = max(float(t2[-1] - t2[0]), 1.0)
                fs2 = max(25, min(100, int(round((len(A2) - 1) / sure2))))
                Xf2_ham = on_isle(A2, fs=fs2)
                Xf2, rssi2_h = _uzunluk_esitle(Xf2_ham, rssi2, len(Xf1))
                return Xf1, rssi1, Xf2, rssi2_h, True
    return Xf1, rssi1, None, None, False


def tum_denemeler(klasor=config.VERI_KLASORU):
    dosyalar = sorted(glob.glob(os.path.join(klasor, "**", "*.csv"), recursive=True))
    esleme = getattr(config, "SINIF_ESLEME", {s: s for s in config.SINIFLAR})
    sonuc = []
    for d in dosyalar:
        if d.endswith(".rx2.csv"):
            continue
        parcalar = os.path.relpath(d, klasor).replace("\\", "/").split("/")
        if any(p.startswith("_") for p in parcalar[:-1]):
            continue                    # _karantina gibi alt çizgiyle başlayan klasörler eğitime girmez
        m = dosya_adi_coz(d)
        if m and m["sinif"] in esleme:
            m["ham_sinif"] = m["sinif"]
            m["sinif"] = esleme[m["sinif"]]
            if m["sinif"] in config.SINIFLAR:
                sonuc.append(m)
    return sonuc


# =====================================================================
# 3) SİNYAL İŞLEME
# =====================================================================
MAKS_BOSLUK = 50      # tek seferde en çok bu kadar kayıp paket doldurulur (0.5 sn)


def kayip_doldur(A, sira):
    """Kaybolan paketlerin yerini doğrusal ara değerle doldurur (zaman ekseni düzgün kalsın).

    Sağlamlık: sıra numarası geriye giderse (kart yeniden başladı / taşma) ya da tekrar ederse
    doldurma yapılmaz; tekrar eden numaralar atılır; çok büyük boşluklar (> MAKS_BOSLUK)
    sahte veri üretmemek için doldurulmaz, sadece sıkıştırılır."""
    A = np.asarray(A)
    sira = np.asarray(sira, dtype=float)
    if len(sira) < 2 or len(sira) != len(A):
        return A
    fark = np.diff(sira)
    if (fark < 0).any():
        return A                                    # sıra sıfırlanmış: güvenli taraf
    if (fark == 0).any():
        tut = np.r_[True, fark > 0]
        A, sira, fark = A[tut], sira[tut], np.diff(sira[tut])
        if len(sira) < 2:
            return A
    if fark.max() > MAKS_BOSLUK:
        fark = np.where(fark > MAKS_BOSLUK, 1, fark)   # dev boşluğu kapat, ara değer uydurma
        sira = np.r_[0.0, np.cumsum(fark)]
    sira = sira - sira[0]
    if sira[-1] == len(sira) - 1:
        return A
    tam = np.arange(int(sira[-1]) + 1)
    return np.stack([np.interp(tam, sira, A[:, j]) for j in range(A.shape[1])], axis=1)


def hampel(X, k=config.HAMPEL_PENCERE, esik=config.HAMPEL_ESIK):
    """Hampel filtresi: her alt taşıyıcıda, kayan medyandan esik*MAD'den uzak noktaları
    medyanla değiştirir. X: (N, S). (PDF'teki sadece medyan filtreydi.)"""
    N = X.shape[0]
    if N < 2 * k + 1:
        return X.copy()
    P = np.pad(X, ((k, k), (0, 0)), mode="edge")
    W = sliding_window_view(P, 2 * k + 1, axis=0)       # (N, S, 2k+1)
    med = np.median(W, axis=2)
    mad = 1.4826 * np.median(np.abs(W - med[..., None]), axis=2)
    aykiri = np.abs(X - med) > esik * (mad + 1e-6)
    Y = X.copy()
    Y[aykiri] = med[aykiri]
    return Y


_SOS = {}


def alcak_geciren(X, fs=config.FS, fc=config.ALCAK_GECIREN_HZ):
    if X.shape[0] < 30:
        return X
    if (fs, fc) not in _SOS:
        _SOS[(fs, fc)] = signal.butter(4, fc / (fs / 2), output="sos")
    return signal.sosfiltfilt(_SOS[(fs, fc)], X, axis=0)


def on_isle(A64, fs=config.FS):
    """Ham genlik (N,64) -> filtrelenmiş aktif alt taşıyıcılar (N,51)."""
    X = A64[:, AKTIF].astype(float)
    if config.AGC_DUZELT:
        # ESP32 alıcı kazancını (AGC) paketten pakete kendisi değiştirir: tüm taşıyıcılar
        # birlikte %50'ye varan sıçramalar yapar (gerçek kartta ölçüldü). Her paketi kendi
        # ortalamasına bölmek bunu siler; genel ölçek korunur.
        satir = X.mean(axis=1, keepdims=True)
        X = X / np.maximum(satir, 1e-6) * max(float(satir.mean()), 1e-6)
    if getattr(config, "HAMPEL", True):
        X = hampel(X)
    if getattr(config, "ALCAK_GECIREN", True):
        X = alcak_geciren(X, fs)
    return X


def hareket_egrisi(Xf, fs=config.FS):
    """Her an için hareket şiddeti: alt taşıyıcıların ardışık farkının ortalaması,
    ortalama seviyeye bölünür (AGC ve odadan bağımsız olsun diye)."""
    seviye = Xf.mean() + 1e-6
    e = np.abs(np.diff(Xf, axis=0)).mean(axis=1) / seviye * 100
    e = np.concatenate([[e[0] if len(e) else 0.0], e])
    w = max(1, int(0.2 * fs))
    return np.convolve(e, np.ones(w) / w, mode="same")


# =====================================================================
# 4) PENCERELER VE ÖZNİTELİKLER
# =====================================================================
SUREKLI_SINIFLAR = {"bos", "yurume", "sabit"}


def olay_kaydirmalari(sinif):
    """Olay sınıflarında (düşme, oturma...) pencerenin tepeye göre kaydırma miktarları (sn).
    config.OLAY_KAYDIRMALARI sınıfa özel verilebilir; azınlık sınıfı (düşme) için daha sık kaydırma
    eğitimde daha fazla (ama hâlâ gerçek) pencere üretir."""
    tablo = getattr(config, "OLAY_KAYDIRMALARI", None) or {}
    return tablo.get(sinif, tablo.get("*", (-0.6, -0.3, 0.0, 0.3, 0.6)))


def pencereler_rssi(Xf, rssi, sinif, fs=config.FS, pencere_sn=config.PENCERE_SN):
    """Hem Xf penceresini hem aynı zaman dilimindeki rssi parçasını döndürür."""
    L = int(pencere_sn * fs)
    N = len(Xf)
    if N < L:
        return []
    if sinif in SUREKLI_SINIFLAR:
        baslar = range(0, N - L + 1, int(0.5 * fs))
    else:
        e = hareket_egrisi(Xf, fs)
        tepe = int(np.argmax(e))
        baslar = sorted({int(np.clip(tepe - L // 2 + int(k * fs), 0, N - L))
                         for k in olay_kaydirmalari(sinif)})
    return [(Xf[b:b + L], rssi[b:b + L]) for b in baslar]


def pencereler_cift(Xf1, rssi1, Xf2, rssi2, sinif, fs=config.FS, pencere_sn=config.PENCERE_SN):
    """Çift alıcı pencereleri: olay tepesini max(e1, e2) üzerinden bularak kör açıyı önler."""
    L = int(pencere_sn * fs)
    N = len(Xf1)
    if N < L:
        return []
    if sinif in SUREKLI_SINIFLAR:
        baslar = range(0, N - L + 1, int(0.5 * fs))
    else:
        e1 = hareket_egrisi(Xf1, fs)
        e = np.maximum(e1, hareket_egrisi(Xf2, fs)) if Xf2 is not None else e1
        tepe = int(np.argmax(e))
        baslar = sorted({int(np.clip(tepe - L // 2 + int(k * fs), 0, N - L))
                         for k in olay_kaydirmalari(sinif)})
    cikti = []
    for b in baslar:
        w2 = Xf2[b:b + L] if Xf2 is not None else None
        r2 = rssi2[b:b + L] if rssi2 is not None else None
        cikti.append((Xf1[b:b + L], rssi1[b:b + L], w2, r2))
    return cikti

OZNITELIK_ADLARI = [
    "std_ort", "std_maks", "std_medyan",
    "pc1_std", "pc1_aralik", "pc1_maks_fark", "pc1_carpiklik", "pc1_basiklik", "pc1_aciklanan",
    "bant_0_1", "bant_1_3", "bant_3_6", "bant_6_10", "baskin_frekans", "spektral_entropi",
    "e_maks", "e_ort", "e_tepe_konum", "e_son1sn_oran", "e_ilk1sn_oran", "e_yuksek_sure",
    "seviye_degisimi", "tasiyici_korelasyon", "rssi_std",
]


def oznitelikler(W, rssi=None, fs=config.FS):
    """Tek pencere (L,51) -> öznitelik vektörü (24,)."""
    seviye = W.mean() + 1e-6
    Wn = W / seviye                       # AGC / odadan bağımsızlaştır
    Wc = Wn - Wn.mean(axis=0)
    s = Wc.std(axis=0)
    f = [s.mean(), s.max(), np.median(s)]

    U, S, Vt = np.linalg.svd(Wc, full_matrices=False)
    pc1 = U[:, 0] * S[0]
    f += [pc1.std(), np.ptp(pc1), np.abs(np.diff(pc1)).max(),
          float(stats.skew(pc1)), float(stats.kurtosis(pc1)),
          float(S[0] ** 2 / (np.sum(S ** 2) + 1e-12))]

    P = np.abs(np.fft.rfft(pc1 * np.hanning(len(pc1)))) ** 2
    fr = np.fft.rfftfreq(len(pc1), 1 / fs)
    top = P[fr > 0.3].sum() + 1e-12
    for a, b in [(0, 1), (1, 3), (3, 6), (6, 10)]:
        f.append(P[(fr >= max(a, 0.3)) & (fr < b)].sum() / top)
    gecerli = fr > 0.3
    f.append(float(fr[gecerli][np.argmax(P[gecerli])]))
    p = P[gecerli] / top
    f.append(float(-(p * np.log(p + 1e-12)).sum()))

    e = hareket_egrisi(W, fs)
    em = e.max() + 1e-9
    n1 = int(fs)
    f += [e.max(), e.mean(), np.argmax(e) / len(e), e[-n1:].mean() / em, e[:n1].mean() / em,
          (e > 0.5 * em).sum() / fs]

    yarim = int(0.5 * fs)
    f.append(np.abs(Wn[:yarim].mean(0) - Wn[-yarim:].mean(0)).mean())
    C = np.corrcoef(Wc.T)
    f.append(float(np.nanmean(np.abs(C[np.triu_indices_from(C, 1)]))))
    f.append(float(np.std(rssi)) if rssi is not None else 0.0)
    return np.nan_to_num(np.array(f, dtype=np.float32))


def cnn_girdisi(W):
    """CNN için pencere: (L,51) -> (51, L/2) float32, seviyeye göre normalize."""
    Wn = W[::2] / (W.mean() + 1e-6)
    Wn = (Wn - Wn.mean(axis=0)) * 10
    return Wn.T.astype(np.float32)


# ---- Yönden Bağımsız Çift Alıcı (Dual-Link MIMO) Füzyonu ----
CAPRAZ_OZNITELIK_ADLARI = [
    "cift_hat_aktif",
    "hat_enerji_orani",
    "birlesik_e_maks",
    "birlesik_son1sn_oran",
    "hat_pc1_korelasyon",
    "rssi_std_maks",
]

CIFT_OZNITELIK_ADLARI = (
    [f"baskin_{a}" for a in OZNITELIK_ADLARI]
    + [f"yardimci_{a}" for a in OZNITELIK_ADLARI]
    + CAPRAZ_OZNITELIK_ADLARI
)


def _pc1_seri(W):
    Wn = W / (W.mean() + 1e-6)
    Wc = Wn - Wn.mean(axis=0)
    U, S, _ = np.linalg.svd(Wc, full_matrices=False)
    return U[:, 0] * S[0]


def oznitelikler_cift(W1, rssi1=None, W2=None, rssi2=None, fs=config.FS):
    """İki alıcıyı enerjisine göre (Baskın, Yardımcı) sıralayıp çapraz özniteliklerle birleştirir (54,).
    Böylece kişi hangi açıya (RX1 veya RX2 kör açısına) düşerse düşsün model aynı imzayı görür."""
    cift_var = W2 is not None and len(W2) > 10
    if not cift_var:
        f1 = oznitelikler(W1, rssi1, fs)
        e1 = hareket_egrisi(W1, fs)
        em = float(e1.max()) + 1e-9
        n1 = int(fs)
        capraz = np.array([
            0.0,
            1.0,
            float(e1.max()),
            float(e1[-n1:].mean() / em),
            1.0,
            float(np.std(rssi1)) if rssi1 is not None else 0.0,
        ], dtype=np.float32)
        return np.nan_to_num(np.concatenate([f1, f1, capraz]))

    W2_h, r2_h = _uzunluk_esitle(W2, rssi2 if rssi2 is not None else np.zeros(len(W2)), len(W1))
    f1 = oznitelikler(W1, rssi1, fs)
    f2 = oznitelikler(W2_h, r2_h, fs)
    e1 = hareket_egrisi(W1, fs)
    e2 = hareket_egrisi(W2_h, fs)
    e1_ort, e2_ort = float(e1.mean()), float(e2.mean())

    # Hangi hat hareketi daha net gördüyse (kör açıda değilse) o Baskın Hat olur
    baskin, yardimci = (f1, f2) if e1_ort >= e2_ort else (f2, f1)
    e_birlesik = np.maximum(e1, e2)
    em = float(e_birlesik.max()) + 1e-9
    n1 = int(fs)

    pc1_1, pc1_2 = _pc1_seri(W1), _pc1_seri(W2_h)
    if np.std(pc1_1) > 1e-8 and np.std(pc1_2) > 1e-8:
        kor = float(abs(np.corrcoef(pc1_1, pc1_2)[0, 1]))
    else:
        kor = 0.0

    r1_std = float(np.std(rssi1)) if rssi1 is not None else 0.0
    r2_std = float(np.std(r2_h)) if rssi2 is not None else 0.0
    capraz = np.array([
        1.0,
        min(e1_ort, e2_ort) / (max(e1_ort, e2_ort) + 1e-6),
        float(e_birlesik.max()),
        float(e_birlesik[-n1:].mean() / em),
        kor,
        max(r1_std, r2_std),
    ], dtype=np.float32)
    return np.nan_to_num(np.concatenate([baskin, yardimci, capraz]))


def cnn_girdisi_cift(W1, W2=None, fs=config.FS):
    """1D-CNN için 102 kanallı (Baskın 51 + Yardımcı 51, L/2) yönden bağımsız tensör."""
    c1 = cnn_girdisi(W1)
    if W2 is None or len(W2) <= 10:
        return np.vstack([c1, c1]).astype(np.float32)
    W2_h, _ = _uzunluk_esitle(W2, np.zeros(len(W2)), len(W1))
    c2 = cnn_girdisi(W2_h)
    if hareket_egrisi(W1, fs).mean() >= hareket_egrisi(W2_h, fs).mean():
        return np.vstack([c1, c2]).astype(np.float32)
    return np.vstack([c2, c1]).astype(np.float32)
