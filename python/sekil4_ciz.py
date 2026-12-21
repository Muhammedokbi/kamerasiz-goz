"""
ŞEKİL 4 ÜRETİCİ (300 DPI Akademik Makale Formatı - Times New Roman)
Gerçek ESP32 düşme kaydından:
  (a) Ham CSI Genliği (AGC sıçramaları + yüksek frekanslı gürültü)
  (b) Paket Bazlı AGC Normalizasyonu + 4. Derece 10 Hz Butterworth Filtre Sonrası
  (c) Hareket Enerjisi Eğrisi (Düşme darbesi + sonrası hareketsizlik)
grafiğini çizer ve sonuclar/sekil4_filtre_karsilastirma.png olarak kaydeder.

Kullanım:
  ..\.venv\Scripts\python.exe sekil4_ciz.py
  ..\.venv\Scripts\python.exe sekil4_ciz.py --dosya veri\oda1\dusme__kisi1__oda1__001.csv
"""
import argparse
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import config
import csi_ortak as co


def en_net_dusme_sec(klasor):
    denemeler = [m for m in co.tum_denemeler(klasor)
                 if m["sinif"] == "dusme" and not m["yol"].endswith(".rx2.csv")]
    if not denemeler:
        raise SystemExit(f"HATA: {klasor} içinde hiç 'dusme' CSV kaydı bulunamadı.")

    en_iyi_yol, en_iyi_oran = None, -1.0
    for m in denemeler:
        try:
            res = co.deneme_oku(m["yol"])
            A, sira = res[0], res[2]
            A = co.kayip_doldur(A, sira)
            Xf = co.on_isle(A)
            e = co.hareket_egrisi(Xf)
            oran = float(np.max(e) / (np.median(e) + 1e-6))
            if oran > en_iyi_oran:
                en_iyi_oran = oran
                en_iyi_yol = m["yol"]
        except Exception:
            continue
    return en_iyi_yol


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dosya", default=None, help="Belirli bir dusme .csv dosyası (boşsa en net olan seçilir)")
    args = p.parse_args()

    yol = args.dosya or en_net_dusme_sec(config.VERI_KLASORU)
    print(f"Grafik için seçilen gerçek kayıt: {yol}")

    res = co.deneme_oku(yol)
    A, sira = res[0], res[2]
    A = co.kayip_doldur(A, sira)

    aktif_idx = np.array(config.AKTIF_TASIYICILAR)
    X_ham = A[:, aktif_idx].astype(float)     # (N, 51) ham genlik
    Xf = co.on_isle(A)                        # (N, 51) AGC + 10 Hz Butterworth sonrası
    e = co.hareket_egrisi(Xf)                 # (N,) hareket enerjisi
    t = np.arange(len(Xf)) / float(config.FS)

    # Temsili 5 aktif alt taşıyıcı seç
    secili = [4, 14, 24, 34, 44]
    renkler = ["#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#ff7f0e"]

    # Tepe düşme anını bul
    tepe_i = int(np.argmax(e))
    tepe_t = t[tepe_i]
    bolge_bas = max(0.0, tepe_t - 0.5)
    bolge_bit = min(t[-1], tepe_t + 0.5)

    # Akademik beyaz arka plan + Times New Roman
    plt.rcParams["font.family"] = "Times New Roman"
    plt.rcParams["axes.unicode_minus"] = False

    fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(8.8, 7.6), sharex=True)

    # Panel (a): Ham CSI
    for idx, r in zip(secili, renkler):
        ax1.plot(t, X_ham[:, idx], lw=0.9, alpha=0.85, color=r, label=f"Taşıyıcı #{aktif_idx[idx]}")
    ax1.axvspan(bolge_bas, bolge_bit, color="#ffcccc", alpha=0.35)
    ax1.set_title("(a) Ham ESP32 CSI Genlik Sinyali (AGC Sıçramaları ve Yüksek Frekanslı Gürültü)",
                  fontsize=11, fontweight="bold", pad=6)
    ax1.set_ylabel("Ham Genlik", fontsize=10)
    ax1.grid(True, linestyle="--", alpha=0.35)
    ax1.legend(loc="upper right", ncol=5, fontsize=8, framealpha=0.9)

    # Panel (b): AGC + Butterworth Filtreli CSI
    for idx, r in zip(secili, renkler):
        ax2.plot(t, Xf[:, idx], lw=1.2, alpha=0.92, color=r, label=f"Taşıyıcı #{aktif_idx[idx]}")
    ax2.axvspan(bolge_bas, bolge_bit, color="#ffcccc", alpha=0.35, label="Düşme Darbesi Bölgesi")
    ax2.set_title("(b) Paket Bazlı AGC Normalizasyonu ve 4. Dereceden 10 Hz Butterworth Filtre Sonrası",
                  fontsize=11, fontweight="bold", pad=6)
    ax2.set_ylabel("Filtreli Genlik", fontsize=10)
    ax2.grid(True, linestyle="--", alpha=0.35)

    # Panel (c): Hareket Enerjisi Eğrisi
    ax3.plot(t, e, lw=1.8, color="#b71c1c", label="Hareket Enerjisi Eğrisi")
    ax3.fill_between(t, 0, e, color="#ef5350", alpha=0.20)
    ax3.axvspan(bolge_bas, bolge_bit, color="#ffcccc", alpha=0.35)
    ax3.axvline(tepe_t, color="#b71c1c", linestyle=":", lw=1.2)
    ax3.annotate(f"Düşme Tepesi ({tepe_t:.2f} sn)", xy=(tepe_t, e[tepe_i]),
                 xytext=(min(t[-1] - 1.6, tepe_t + 0.35), e[tepe_i] * 0.88),
                 arrowprops=dict(arrowstyle="->", color="#333333", lw=1.0),
                 fontsize=9.5, fontweight="bold", color="#b71c1c")
    ax3.set_title("(c) Normalize Hareket Enerjisi (Keskin Düşme Darbesi ve Sonrası Hareketsizlik)",
                  fontsize=11, fontweight="bold", pad=6)
    ax3.set_xlabel("Zaman (sn)", fontsize=10.5)
    ax3.set_ylabel("Hareket Enerjisi", fontsize=10)
    ax3.set_xlim(0, t[-1])
    ax3.grid(True, linestyle="--", alpha=0.35)
    ax3.legend(loc="upper right", fontsize=9, framealpha=0.9)

    fig.tight_layout()
    os.makedirs(config.SONUC_KLASORU, exist_ok=True)
    cikti = os.path.join(config.SONUC_KLASORU, "sekil4_filtre_karsilastirma.png")
    fig.savefig(cikti, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"BASARILI! Sekil 4 kaydedildi -> {cikti}")


if __name__ == "__main__":
    main()