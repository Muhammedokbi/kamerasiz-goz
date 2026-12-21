"""
CANLI CSI MONİTÖRÜ  (3D oda + kalibrasyon + anlaşılır durum + yapay zekâ paneli)
=================================================================================
    python csi_monitor.py                    # ESP32 (alıcı kart otomatik bulunur)
    python csi_monitor.py --sahte            # donanımsız deneme
    python csi_monitor.py --kalibrasyon-sn 15

Açılınca önce KALİBRASYON yapılır: odadan çık ya da kıpırdamadan dur.
Program bu sürede odanın "boş" halini öğrenir ve hareket eşiğini ona göre ayarlar.
Tuşlar:  K = yeniden kalibre et    Q = çık    (3D odayı fareyle döndürebilirsin)

Ekran:
  Üst bant   : büyük durum yazısı (KALİBRASYON / SAKİN / HAREKET VAR / OLASI DÜŞME)
  3D oda     : verici, alıcı, sinyal akışı, algılama bölgesi ve kişinin DURUMU
               (yürüyor / yerde yatıyor). Tek verici-alıcı ile kişinin odadaki YERİ
               bulunamaz; figür algılama bölgesinde çizilir, konumu temsil etmez.
  Hareket    : hareket skoru, son 20 sn. Kesikli çizgi (1.0) = kalibre edilmiş eşik.
  Yapay zekâ : egit.py ile model eğitildiyse sınıf olasılıkları
  Ham veri   : 51 alt taşıyıcının ortalamaya göre değişimi (ısı haritası)
"""
import argparse
import json
import os
import time
from collections import deque
from datetime import datetime

import matplotlib.animation as animation
import matplotlib.pyplot as plt
import numpy as np

import config
import csi_ortak as co

FS = config.FS
GECMIS_SN = 20                       # hareket grafiğinde gösterilen süre
ISI_SN = 10                          # ısı haritasında gösterilen süre
TAMPON = GECMIS_SN * FS + 200
KAL_DOSYA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kalibrasyon.json")

# Hareket skoru seviyeleri (1.0 = kalibre edilmiş eşik)
GUCLU = 4.0                          # ani/güçlü hareket (düşme tepesi adayı)
DUSME_SAKIN_SN = 2.0                 # tepeden sonra bu kadar süre sakinlik -> olası düşme
DUSME_GOSTER_SN = 12.0               # olası düşme yazısı ne kadar ekranda kalsın
KALKAMADI_SN = 15.0                  # düşmeden sonra bu kadar hareketsizlik -> acil

RENK = {"kal": "#455a64", "bekle": "#455a64", "sakin": "#1b5e20", "hareket": "#e65100",
        "guclu": "#bf360c", "dusme": "#b71c1c", "acil": "#880e4f"}
SAHNE_RENK = {"kal": "#90a4ae", "bekle": "#90a4ae", "sakin": "#00e676", "hareket": "#ff9100",
              "guclu": "#ff3d00", "dusme": "#ff1744", "acil": "#ff4081"}


def aktivite(Xf, fs=FS, pencere_sn=0.5):
    """Her an için hareket miktarı: son 0.5 sn'de her alt taşıyıcının zaman içindeki
    standart sapması (seviyeye göre %), sonra alt taşıyıcıların ortalaması.
    Boş odada küçük ve düz; biri hareket edince belirgin şekilde büyür."""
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


def model_yukle(tur="rf"):
    """Eğitilmiş model varsa yükler, yoksa (None, açıklama) döndürür."""
    yol = os.path.join(config.MODEL_KLASORU, "rf.joblib" if tur == "rf" else "cnn.pt")
    if not os.path.exists(yol):
        return None, "Henüz eğitilmiş model yok."
    try:
        from canli_tespit import Siniflandirici
        return Siniflandirici(tur), ""
    except BaseException as e:          # SystemExit dahil
        return None, f"Model yüklenemedi: {e}"


# ===================================================================== 3D sahne
def _cubuk_adam(merkez, yon, durum, faz, olcek=1.0):
    """Çubuk adam çizgi parçaları (NaN ile ayrılmış) ve baş konumu.
    merkez: (x, y) zemindeki nokta, yon: birim vektör (bakış/uzanma yönü)."""
    x0, y0 = merkez
    ux, uy = yon
    px, py = -uy, ux                                  # yana doğru birim vektör
    P = []

    def seg(a, b):
        P.extend([a, b, (np.nan, np.nan, np.nan)])

    def nokta(ileri, yan, z):
        return (x0 + ux * ileri + px * yan, y0 + uy * ileri + py * yan, z)

    if durum in ("dusme", "acil"):
        # yerde yatan figür: boy yön vektörü boyunca uzanır
        z = 0.12
        bas = nokta(0.85, 0, z)
        seg(nokta(0.7, 0, z), nokta(0.05, 0, z))             # gövde
        seg(nokta(0.55, 0, z), nokta(0.75, 0.35, z))         # kollar
        seg(nokta(0.55, 0, z), nokta(0.35, -0.38, z))
        seg(nokta(0.05, 0, z), nokta(-0.75, 0.15, z))        # bacaklar
        seg(nokta(0.05, 0, z), nokta(-0.7, -0.2, z))
        return P, bas
    # ayakta / yürüyen figür
    s = olcek
    sal = np.sin(faz) * (0.28 if durum in ("hareket", "guclu") else 0.0)
    bas = nokta(0, 0, 1.62 * s)
    seg(nokta(0, 0, 1.45 * s), nokta(0, 0, 0.92 * s))        # gövde
    seg(nokta(0, 0, 1.38 * s), nokta(-sal, 0.22, 0.95 * s))  # kollar (zıt salınım)
    seg(nokta(0, 0, 1.38 * s), nokta(sal, -0.22, 0.95 * s))
    seg(nokta(0, 0, 0.92 * s), nokta(sal, 0.1, 0.0))         # bacaklar
    seg(nokta(0, 0, 0.92 * s), nokta(-sal, -0.1, 0.0))
    return P, bas


class OdaSahnesi:
    def __init__(self, ax):
        self.ax = ax
        W, D, H = config.ODA_BOYUT
        self.tx = np.array(config.VERICI_KONUM, float)
        self.rx = np.array(config.ALICI_KONUM, float)
        self.orta = (self.tx + self.rx) / 2
        baglanti = self.rx - self.tx
        self.uzunluk = float(np.linalg.norm(baglanti))
        self.yon = baglanti / max(self.uzunluk, 1e-6)

        ax.set_xlim(0, W); ax.set_ylim(0, D); ax.set_zlim(0, H)
        try:
            ax.set_box_aspect((W, D, H), zoom=1.35)
        except TypeError:                      # eski matplotlib: zoom yok
            ax.set_box_aspect((W, D, H))
        except Exception:
            pass
        ax.view_init(elev=24, azim=-58)
        ax.set_xticks([]); ax.set_yticks([]); ax.set_zticks([])
        for eksen in (ax.xaxis, ax.yaxis, ax.zaxis):
            eksen.pane.set_facecolor((0.08, 0.09, 0.11, 1.0))
            eksen.pane.set_edgecolor("#37474f")
        ax.grid(False)

        # zemin ızgarası
        for gx in np.arange(0, W + 0.01, 0.5):
            ax.plot([gx, gx], [0, D], [0, 0], color="#263238", lw=0.6)
        for gy in np.arange(0, D + 0.01, 0.5):
            ax.plot([0, W], [gy, gy], [0, 0], color="#263238", lw=0.6)
        # oda kenarları
        for a, b in [((0, 0, 0), (0, 0, H)), ((W, 0, 0), (W, 0, H)), ((0, D, 0), (0, D, H)),
                     ((W, D, 0), (W, D, H)), ((0, 0, H), (W, 0, H)), ((0, D, H), (W, D, H)),
                     ((0, 0, H), (0, D, H)), ((W, 0, H), (W, D, H))]:
            ax.plot(*zip(a, b), color="#455a64", lw=0.8)

        # kartlar: ayak + kutu + etiket
        for p, ad, renk in [(self.tx, "VERİCİ", "#40c4ff"), (self.rx, "ALICI", "#69f0ae")]:
            ax.plot([p[0], p[0]], [p[1], p[1]], [0, p[2]], color="#78909c", lw=2)
            ax.scatter([p[0]], [p[1]], [p[2]], s=140, marker="s", color=renk, depthshade=False)
            ax.text(p[0], p[1], p[2] + 0.25, ad, color=renk, fontsize=9, ha="center", weight="bold")

        # doğrudan sinyal hattı
        self.l_hat, = ax.plot(*zip(self.tx, self.rx), color="#90a4ae", lw=1.2, ls="--", alpha=0.7)
        # sinyal akışı parçacıkları
        self.parcacik, = ax.plot([], [], [], "o", color="#40c4ff", ms=3, alpha=0.9)
        # algılama bölgesi (elipsoid) - her karede yeniden çizilir
        self.bolge = None
        u, v = np.mgrid[0:2 * np.pi:28j, 0:np.pi:14j]
        a, b, c = self.uzunluk / 2 + 0.15, 0.65, 0.55
        ex, ey, ez = a * np.cos(u) * np.sin(v), b * np.sin(u) * np.sin(v), c * np.cos(v)
        px, py = -self.yon[1], self.yon[0]
        self.bolge_xyz = (self.orta[0] + ex * self.yon[0] + ey * px,
                          self.orta[1] + ex * self.yon[1] + ey * py,
                          np.clip(self.orta[2] + ez, 0.02, None))
        # zemindeki algılama izi
        t = np.linspace(0, 2 * np.pi, 60)
        self.iz_xy = (self.orta[0] + a * np.cos(t) * self.yon[0] + 1.0 * np.sin(t) * px,
                      self.orta[1] + a * np.cos(t) * self.yon[1] + 1.0 * np.sin(t) * py)
        self.l_iz, = ax.plot(*self.iz_xy, np.zeros_like(t) + 0.01, color="#90a4ae", lw=1, alpha=0.5)

        # insan figürü
        self.l_adam, = ax.plot([], [], [], color="white", lw=3, solid_capstyle="round")
        self.l_bas, = ax.plot([], [], [], "o", color="white", ms=11)
        self.t_bilgi = ax.text2D(0.02, 0.97, "", transform=ax.transAxes, fontsize=10,
                                 color="white", va="top", weight="bold")
        ax.text2D(0.02, 0.02, "Figür kişinin DURUMUNU gösterir, odadaki yerini değil\n"
                  "(tek verici-alıcı ile konum bulunamaz).  Fareyle döndürebilirsin.",
                  transform=ax.transAxes, fontsize=7.5, color="#90a4ae", va="bottom")
        self.t0 = time.time()

    def guncelle(self, durum, skor):
        ax = self.ax
        renk = SAHNE_RENK.get(durum, "#90a4ae")
        t = time.time() - self.t0
        guc = float(np.clip(skor, 0, 8))

        # sinyal akışı: vericiden alıcıya akan noktalar; hareket varken titreşir
        k = (np.arange(10) / 10 + t * 0.6) % 1.0
        P = self.tx[None] + k[:, None] * (self.rx - self.tx)[None]
        if guc > 1:
            P = P + np.random.default_rng(int(t * 10)).normal(0, 0.03 * min(guc, 5), P.shape)
        self.parcacik.set_data_3d(P[:, 0], P[:, 1], P[:, 2])
        self.parcacik.set_color(renk if guc > 1 else "#40c4ff")
        self.l_hat.set_color(renk if guc > 1 else "#90a4ae")
        self.l_iz.set_color(renk)

        # algılama bölgesi: hareket arttıkça parlar
        if self.bolge is not None:
            self.bolge.remove()
        alfa = 0.05 + 0.05 * min(guc, 4) if durum not in ("dusme", "acil") else 0.18 + 0.08 * np.sin(t * 6) ** 2
        self.bolge = ax.plot_surface(*self.bolge_xyz, color=renk, alpha=alfa, linewidth=0,
                                     antialiased=False, shade=False)

        # insan figürü
        if durum in ("hareket", "guclu", "dusme", "acil"):
            faz = t * (7.0 if durum == "guclu" else 4.5)
            merkez = (self.orta[0], self.orta[1])
            yon = (self.yon[0], self.yon[1]) if durum in ("dusme", "acil") else (-self.yon[1], self.yon[0])
            P, bas = _cubuk_adam(merkez, yon, durum, faz)
            P = np.array(P, float)
            self.l_adam.set_data_3d(P[:, 0], P[:, 1], P[:, 2])
            self.l_bas.set_data_3d([bas[0]], [bas[1]], [bas[2]])
            self.l_adam.set_color(renk); self.l_bas.set_color(renk)
            self.l_adam.set_visible(True); self.l_bas.set_visible(True)
        else:
            self.l_adam.set_visible(False); self.l_bas.set_visible(False)

        yazi = {"kal": "Kalibrasyon: oda öğreniliyor", "bekle": "Veri bekleniyor",
                "sakin": "Algılama bölgesinde hareket yok", "hareket": "Bölgede hareket: biri geçiyor / hareket ediyor",
                "guclu": "Güçlü / ani hareket", "dusme": "OLASI DÜŞME: kişi yerde olabilir",
                "acil": "DÜŞME SONRASI HAREKET YOK"}.get(durum, "")
        self.t_bilgi.set_text(yazi); self.t_bilgi.set_color(renk)


# ===================================================================== ana program
def main():
    p = argparse.ArgumentParser()
    p.add_argument("--sahte", action="store_true")
    p.add_argument("--port", default=None)
    p.add_argument("--model", choices=["rf", "cnn"], default="rf")
    p.add_argument("--kalibrasyon-sn", type=float, default=None)
    args = p.parse_args()
    kal_sn = args.kalibrasyon_sn or (7.0 if args.sahte else 10.0)

    kaynak = co.kaynak_ac(args.sahte, args.port)
    sf, model_notu = model_yukle(args.model)
    L = int(config.PENCERE_SN * FS)

    ham = deque(maxlen=TAMPON)
    zaman = deque(maxlen=TAMPON)
    rssi_son = deque(maxlen=FS)

    d = {  # durum
        "kal_bas": time.time(), "kal_aktif": True, "esik": None, "hareket_esigi": None,
        "kal_zaman": None, "kal_uyari": False, "dusme_t": None, "dusme_tepe_t": 0.0,
        "son_hareket_t": time.time(), "son_ai_t": 0.0, "ai_P": None, "durum": "bekle",
        "skor": 0.0,
    }

    # ------------------------------------------------------------ çizim düzeni
    plt.style.use("dark_background")
    fig = plt.figure(figsize=(14, 9.5))
    try:
        fig.canvas.manager.set_window_title("Kamerasız Göz - Canlı Monitör")
    except Exception:
        pass
    gs = fig.add_gridspec(4, 3, height_ratios=[0.55, 2.6, 1.25, 1.25], hspace=0.55, wspace=0.28,
                          left=0.05, right=0.97, top=0.975, bottom=0.06)
    ax_b = fig.add_subplot(gs[0, :])
    ax_3d = fig.add_subplot(gs[1, :2], projection="3d")
    ax_ai = fig.add_subplot(gs[1, 2])
    ax_h = fig.add_subplot(gs[2, :2])
    ax_s = fig.add_subplot(gs[2:, 2])
    ax_isi = fig.add_subplot(gs[3, :2])

    # Üst bant
    ax_b.set_xticks([]); ax_b.set_yticks([])
    for s in ax_b.spines.values():
        s.set_visible(False)
    t_buyuk = ax_b.text(0.5, 0.64, "", ha="center", va="center", fontsize=26, weight="bold",
                        color="white", transform=ax_b.transAxes)
    t_kucuk = ax_b.text(0.5, 0.16, "", ha="center", va="center", fontsize=11,
                        color="white", transform=ax_b.transAxes)

    sahne = OdaSahnesi(ax_3d)
    k = ax_3d.get_position()                   # 3D eksenin boş kenarlarını kullan: odayı büyüt
    ax_3d.set_position([k.x0 - 0.05, k.y0 - 0.02, k.width + 0.08, k.height + 0.06])

    # Hareket skoru
    l_skor, = ax_h.plot([], [], color="#00e5ff", lw=2)
    ax_h.axhline(1.0, color="white", ls="--", lw=1, alpha=0.7)
    ax_h.axhline(GUCLU, color="#ff5252", ls=":", lw=1, alpha=0.6)
    ax_h.text(-GECMIS_SN + 0.2, 1.08, "eşik", fontsize=8, color="white", alpha=0.8)
    ax_h.text(-GECMIS_SN + 0.2, GUCLU + 0.12, "güçlü / ani", fontsize=8, color="#ff5252", alpha=0.8)
    ax_h.set_xlim(-GECMIS_SN, 0)
    ax_h.set_title("Hareket skoru (son 20 sn): kesikli çizginin altı = sakin, üstü = hareket", fontsize=9)
    ax_h.grid(alpha=0.15)
    dolgu = [None]

    # Yapay zekâ paneli
    ai_cubuklar = None
    if sf:
        adlar = [config.SINIF_ADLARI.get(s, s) for s in sf.siniflar]
        ai_cubuklar = ax_ai.barh(adlar, np.zeros(len(adlar)), color="#546e7a")
        ax_ai.set_xlim(0, 1); ax_ai.invert_yaxis()
        ax_ai.axvline(config.DUSME_OLASILIK_ESIGI, color="#ff5252", ls=":", lw=1)
        ax_ai.set_xlabel("Olasılık")
        ax_ai.set_title(f"YAPAY ZEKÂ ({args.model.upper()})", fontsize=10)
    else:
        ax_ai.set_xticks([]); ax_ai.set_yticks([])
        ax_ai.set_title("YAPAY ZEKÂ", fontsize=10)
        ax_ai.text(0.5, 0.5, f"{model_notu}\n\nModel eğitilince kararı\nburada görünür:\n\n"
                   "1) python kayit_topla.py ...\n2) python egit.py\n\n"
                   "Şimdilik üstteki durum\nkural tabanlı tahmindir.",
                   ha="center", va="center", fontsize=9, color="#b0bec5", transform=ax_ai.transAxes)

    # Isı haritası (ham veri)
    n_tas = len(config.AKTIF_TASIYICILAR)
    im = ax_isi.imshow(np.zeros((n_tas, ISI_SN * FS)), aspect="auto", cmap="RdBu_r",
                       origin="lower", extent=[-ISI_SN, 0, 0, n_tas], vmin=-0.3, vmax=0.3)
    ax_isi.set_title(f"Ham veri: {n_tas} alt taşıyıcı, ortalamaya göre değişim "
                     "(beyaz = sabit, mavi/kırmızı = sinyal değişiyor)", fontsize=9)
    ax_isi.set_ylabel("Taşıyıcı"); ax_isi.set_xlabel("Zaman (sn)")
    fig.colorbar(im, ax=ax_isi, pad=0.01, fraction=0.03)

    # Sağlık paneli
    ax_s.set_xticks([]); ax_s.set_yticks([])
    ax_s.set_title("Bağlantı ve kalibrasyon", fontsize=10)
    t_saglik = ax_s.text(0.05, 0.95, "", ha="left", va="top", fontsize=10, family="monospace",
                         transform=ax_s.transAxes)

    def kalibrasyonu_baslat():
        d["kal_bas"] = time.time(); d["kal_aktif"] = True
        d["dusme_t"] = None
        print("\n[KALİBRASYON] başladı: odadan çık ya da kıpırdama...")

    def tus(ev):
        if ev.key and ev.key.lower() == "k":
            kalibrasyonu_baslat()
    fig.canvas.mpl_connect("key_press_event", tus)

    def kalibrasyonu_bitir():
        z = np.array(zaman)
        A = np.array(ham)[z >= d["kal_bas"] + 1.0]          # ilk 1 sn'yi at (yerine geçme payı)
        if len(A) < 3 * FS // 2:
            print("[KALİBRASYON] yeterli veri yok, tekrar deneniyor (paket gelmiyor olabilir).")
            kalibrasyonu_baslat(); return
        Xf = co.on_isle(A)
        a = aktivite(Xf)[FS // 2:]
        e = co.hareket_egrisi(Xf)[FS // 2:]
        d["esik"] = float(max(np.percentile(a, 99) * 1.5, np.median(a) * 2.5, 1e-3))
        d["hareket_esigi"] = float(max(np.percentile(e, 99) * 1.5, np.median(e) * 2.5, 1e-3))
        # Kalibrasyonda biri hareket ettiyse tepe değerler medyanın çok üstüne çıkar
        d["kal_uyari"] = bool(np.percentile(a, 99) > 4 * np.median(a))
        if d["kal_uyari"]:
            print("[KALİBRASYON] UYARI: ölçüm sırasında hareket vardı gibi görünüyor. K ile tekrarla.")
        d["kal_zaman"] = datetime.now()
        d["kal_aktif"] = False
        d["son_hareket_t"] = time.time()
        kayit = {"zaman": d["kal_zaman"].isoformat(timespec="seconds"),
                 "aktivite_esigi": d["esik"], "hareket_esigi": d["hareket_esigi"],
                 "ornek": int(len(A)), "sure_sn": kal_sn, "hareket_uyarisi": d["kal_uyari"]}
        if not args.sahte:                     # sahte kalibrasyon gerçeğin üstüne yazılmasın
            try:
                with open(KAL_DOSYA, "w", encoding="utf-8") as f:
                    json.dump(kayit, f, ensure_ascii=False, indent=2)
            except OSError:
                pass
        print(f"[KALİBRASYON] bitti. aktivite eşiği={d['esik']:.3f}  "
              f"hareket eşiği={d['hareket_esigi']:.3f}  -> {KAL_DOSYA}")

    def bant(kod, baslik, alt):
        d["durum"] = kod
        t_buyuk.set_text(baslik); t_kucuk.set_text(alt)
        ax_b.set_facecolor(RENK[kod])

    def guncelle(_):
        for t, sira, zus, rssi, a in kaynak.oku():
            ham.append(a); zaman.append(t); rssi_son.append(rssi)
        simdi = time.time()

        z = np.array(zaman)
        hz = (len(z) - 1) / (z[-1] - z[0]) if len(z) > FS and z[-1] > z[0] else 0.0
        if len(z) > 2 * FS:  # son 2 sn'deki hız (daha güncel)
            hz = len(z[z > simdi - 2.0]) / 2.0

        if len(ham) < FS:
            bant("bekle", "VERİ BEKLENİYOR...", "Alıcı karttan paket gelmedi. Verici açık mı?")
            sahne.guncelle("bekle", 0.0)
            return ()

        A = np.array(ham)
        Xf = co.on_isle(A)
        akt = aktivite(Xf)
        hz_x = max(hz, 1.0)
        x = (np.arange(len(akt)) - len(akt)) / hz_x

        # ---------------- kalibrasyon
        kalan = kal_sn - (simdi - d["kal_bas"])
        if d["kal_aktif"]:
            if kalan <= 0:
                kalibrasyonu_bitir()
            else:
                bant("kal", f"KALİBRASYON  {kalan:4.1f} sn",
                     "Odadan çık ya da kıpırdamadan dur. Program boş odanın sinyalini öğreniyor.")
        esik = d["esik"] or max(np.percentile(akt, 90), 1e-3)
        skor = akt / esik
        simdiki = float(skor[-max(1, int(0.3 * hz_x)):].mean())

        # ---------------- durum kararı (kural tabanlı)
        if not d["kal_aktif"]:
            n = len(skor)
            if simdiki > 1.0:
                d["son_hareket_t"] = simdi
            # Düşme kuralı: son 2-6 sn içinde ani güçlü tepe, ardından >= 2 sn sakinlik
            i0, i1 = max(0, n - int(6 * hz_x)), n - int(DUSME_SAKIN_SN * hz_x)
            if i1 > i0 and d["dusme_t"] is None:
                parca = skor[i0:i1]
                k = int(np.argmax(parca))
                tepe = float(parca[k])
                tepe_t = simdi - (n - (i0 + k)) / hz_x
                if tepe > GUCLU and skor[i1:].max() < 1.2 and tepe_t > d["dusme_tepe_t"] + 3:
                    d["dusme_t"], d["dusme_tepe_t"] = simdi, tepe_t
                    print(f"{datetime.now():%H:%M:%S}  OLASI DÜŞME (tepe skoru {tepe:.1f})")
            if d["dusme_t"] is not None:
                gecen = simdi - d["dusme_t"]
                hareketsiz = simdi - d["son_hareket_t"]
                if simdiki > 2.0 and gecen > 1.0:          # kişi tekrar hareket etti
                    d["dusme_t"] = None
                elif hareketsiz > KALKAMADI_SN:
                    bant("acil", "DÜŞME SONRASI HAREKET YOK",
                         f"{hareketsiz:.0f} sn'dir hareket yok. Kişi kalkamamış olabilir!")
                elif gecen < DUSME_GOSTER_SN or hareketsiz > DUSME_SAKIN_SN:
                    bant("dusme", "OLASI DÜŞME!",
                         f"Ani güçlü hareket, ardından hareketsizlik ({hareketsiz:.0f} sn). "
                         "Kural tabanlı tahmin.")
                else:
                    d["dusme_t"] = None
            if d["dusme_t"] is None:
                if simdiki > GUCLU:
                    bant("guclu", "GÜÇLÜ HAREKET", f"Hareket skoru {simdiki:.1f} (eşiğin {simdiki:.0f} katı)")
                elif simdiki > 1.0:
                    bant("hareket", "HAREKET VAR", f"Hareket skoru {simdiki:.1f}  (eşik = 1.0)")
                else:
                    bant("sakin", "SAKİN",
                         f"Hareket yok ({simdi - d['son_hareket_t']:.0f} sn). Skor {simdiki:.2f} < 1.0")

        # ---------------- 3D sahne
        sahne.guncelle(d["durum"], simdiki if not d["kal_aktif"] else 0.0)

        # ---------------- hareket grafiği
        l_skor.set_data(x, skor)
        if dolgu[0] is not None:
            dolgu[0].remove()
        dolgu[0] = ax_h.fill_between(x, 1.0, skor, where=skor > 1.0, color="#ff9100", alpha=0.35,
                                     interpolate=True)
        ax_h.set_ylim(0, max(GUCLU * 1.4, float(np.percentile(skor, 99.5)) * 1.15))

        # ---------------- ısı haritası (son ISI_SN saniye, taşıyıcı ortalamasına göre değişim)
        m = min(len(Xf), int(ISI_SN * hz_x))
        Z = Xf[-m:] / (Xf[-m:].mean(axis=0) + 1e-6) - 1.0
        im.set_data(Z.T)
        im.set_extent([-m / hz_x, 0, 0, n_tas])
        ax_isi.set_xlim(-ISI_SN, 0)

        # ---------------- yapay zekâ
        if sf and len(Xf) >= L and simdi - d["son_ai_t"] > config.ADIM_SN:
            d["son_ai_t"] = simdi
            try:
                d["ai_P"] = sf.olasiliklar(Xf[-L:])
            except Exception as e:
                ax_ai.set_title(f"Model hatası: {e}"[:60], fontsize=8)
        if sf and d["ai_P"] is not None:
            P = d["ai_P"]; kk = int(np.argmax(P))
            for i, c in enumerate(ai_cubuklar):
                c.set_width(P[i])
                c.set_color("#ff1744" if sf.siniflar[i] == "dusme" and P[i] >= config.DUSME_OLASILIK_ESIGI
                            else ("#00e5ff" if i == kk else "#546e7a"))
            ax_ai.set_title(f"YAPAY ZEKÂ ({args.model.upper()}): "
                            f"{config.SINIF_ADLARI.get(sf.siniflar[kk], sf.siniflar[kk])} %{P[kk] * 100:.0f}",
                            fontsize=10)

        # ---------------- sağlık paneli
        hz_durum = "iyi" if hz >= 90 else ("düşük" if hz >= 60 else "ÇOK DÜŞÜK")
        satirlar = [
            f"Paket hızı : {hz:4.0f} Hz ({hz_durum})",
            f"RSSI       : {np.mean(rssi_son) if rssi_son else 0:4.0f} dBm",
            f"Eşik       : {d['esik']:.3f}" if d["esik"] else "Eşik       : ölçülüyor",
            f"Kalibrasyon: {d['kal_zaman']:%H:%M:%S}" if d["kal_zaman"] else "Kalibrasyon: sürüyor",
            "",
            "K = yeniden kalibre et",
            "Q = çık",
        ]
        if d["kal_uyari"]:
            satirlar += ["", "! Kalibrasyonda hareket", "  vardı: odayı boşalt,", "  K'ye basıp tekrarla"]
        if hz < 60:
            satirlar += ["", "! Paket hızı düşük:", "  kartları 2-3 m ayır,", "  vericiyi powerbank'e tak"]
        if args.sahte:
            satirlar += ["", f"Sahte sahne: {kaynak.su_an}"]
        t_saglik.set_text("\n".join(satirlar))
        t_saglik.set_color("#ffab40" if hz < 60 or d["kal_uyari"] else "white")
        return ()

    ani = animation.FuncAnimation(fig, guncelle, interval=100, blit=False, cache_frame_data=False)  # noqa
    plt.show()
    kaynak.kapat()


if __name__ == "__main__":
    main()
