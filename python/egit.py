"""
MODEL EĞİTİMİ VE KARŞILAŞTIRMA  (Random Forest  vs  1D-CNN)
=============================================================
veri/ klasöründeki tüm denemeleri okur, filtreler, pencerelere böler,
iki modeli de dürüst bir şekilde test eder ve sonuçları sonuclar/ klasörüne yazar.

Dürüst test = AYNI DENEMEDEN çıkan pencereler hiçbir zaman hem eğitimde
hem testte bulunmaz (yoksa doğruluk yapay olarak %99 çıkar - jüri bunu sorar!).

Deney türleri:
    python egit.py                      # karışık: 5 katlı, deneme bazında ayrılmış
    python egit.py --deney oda          # bir odada eğit, diğer odada test et
    python egit.py --deney kisi         # bir kişide eğit, diğer kişide test et
    python egit.py --klasor veri/sahte  # sadece belli bir klasörü kullan
Son olarak tüm veriyle eğitilen modeller modeller/ klasörüne kaydedilir.
"""
import argparse
import json
import os
import time

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score
from sklearn.model_selection import StratifiedGroupKFold

import config
import csi_ortak as co
import modeller as md


def veri_hazirla(klasor):
    denemeler = co.tum_denemeler(klasor)
    if not denemeler:
        raise SystemExit(f"{klasor} içinde veri yok. Önce kayit_topla.py (ya da sahte_veri.py) çalıştır.")
    F, Xc, y, grup, kisi, oda = [], [], [], [], [], []
    bos_enerji = []
    cift_sayac = 0
    for gi, m in enumerate(denemeler):
        Xf1, rssi1, Xf2, rssi2, cift_var = co.deneme_cift_oku(m["yol"])
        if cift_var:
            cift_sayac += 1
        if m["sinif"] == "bos":
            e_bos = co.hareket_egrisi(Xf1)
            if Xf2 is not None:
                e_bos = np.maximum(e_bos, co.hareket_egrisi(Xf2))
            bos_enerji.append(e_bos)
        for W1, R1, W2, R2 in co.pencereler_cift(Xf1, rssi1, Xf2, rssi2, m.get("ham_sinif", m["sinif"])):
            F.append(co.oznitelikler_cift(W1, R1, W2, R2))
            Xc.append(co.cnn_girdisi_cift(W1, W2))
            y.append(config.SINIFLAR.index(m["sinif"]))
            grup.append(gi); kisi.append(m["kisi"]); oda.append(m["oda"])
    print(f"{len(denemeler)} deneme ({cift_sayac} çift alıcı, {len(denemeler) - cift_sayac} tek alıcı) -> "
          f"{len(y)} pencere ({len(co.CIFT_OZNITELIK_ADLARI)} RF özniteliği, 102 CNN kanalı). Sınıf dağılımı:",
          {c: int((np.array(y) == i).sum()) for i, c in enumerate(config.SINIFLAR)})
    esik = None
    if bos_enerji:
        e = np.concatenate(bos_enerji)
        esik = float(np.percentile(e, 99.5) * 1.5)
    return (np.array(F), np.array(Xc), np.array(y), np.array(grup), np.array(kisi), np.array(oda), esik)


def bolmeler(deney, y, grup, kisi, oda):
    if deney == "karisik":
        k = min(5, len(np.unique(grup)))
        return [(f"kat{i + 1}", tr, te) for i, (tr, te) in
                enumerate(StratifiedGroupKFold(k, shuffle=True, random_state=0).split(y, y, grup))]
    alan = oda if deney == "oda" else kisi
    degerler = np.unique(alan)
    if len(degerler) < 2:
        raise SystemExit(f"'{deney}' deneyi için en az 2 farklı {deney} gerekir. Bulunan: {list(degerler)}")
    return [(f"test={v}", np.where(alan != v)[0], np.where(alan == v)[0]) for v in degerler]


def olc(y_true, y_pred):
    d = config.SINIFLAR.index("dusme")
    dus = y_true == d
    tahmin_dus = y_pred == d
    return {
        "dogruluk": float(accuracy_score(y_true, y_pred)),
        "makro_f1": float(f1_score(y_true, y_pred, average="macro", labels=range(len(config.SINIFLAR)), zero_division=0)),
        "dusme_duyarlilik": float(tahmin_dus[dus].mean()) if dus.any() else None,   # düşmelerin kaçını yakaladı
        "yanlis_alarm_orani": float(tahmin_dus[~dus].mean()) if (~dus).any() else None,  # düşme olmayanların kaçına alarm
        "dusme_kesinlik": float(dus[tahmin_dus].mean()) if tahmin_dus.any() else None,
    }


def karmasiklik_ciz(cm, baslik, yol):
    adlar = [config.SINIF_ADLARI[c] for c in config.SINIFLAR]
    cmn = cm / np.maximum(cm.sum(1, keepdims=True), 1)
    fig, ax = plt.subplots(figsize=(5.6, 4.8))
    ax.imshow(cmn, cmap="Blues", vmin=0, vmax=1)
    for i in range(len(adlar)):
        for j in range(len(adlar)):
            ax.text(j, i, f"{cmn[i, j] * 100:.0f}%\n({cm[i, j]})", ha="center", va="center", fontsize=8,
                    color="white" if cmn[i, j] > 0.6 else "black")
    ax.set_xticks(range(len(adlar)), adlar, rotation=30)
    ax.set_yticks(range(len(adlar)), adlar)
    ax.set_xlabel("Tahmin"); ax.set_ylabel("Gerçek"); ax.set_title(baslik, fontsize=10)
    fig.tight_layout(); fig.savefig(yol, dpi=150); plt.close(fig)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--klasor", default=config.VERI_KLASORU)
    p.add_argument("--deney", choices=["karisik", "oda", "kisi"], default="karisik")
    p.add_argument("--epok", type=int, default=45)
    p.add_argument("--cnn-yok", action="store_true", help="CNN'i atla (hızlı deneme)")
    args = p.parse_args()
    os.makedirs(config.SONUC_KLASORU, exist_ok=True)
    os.makedirs(config.MODEL_KLASORU, exist_ok=True)

    F, Xc, y, grup, kisi, oda, esik = veri_hazirla(args.klasor)
    cnn_aktif = md.TORCH_VAR and not args.cnn_yok
    if not md.TORCH_VAR:
        print("UYARI: PyTorch kurulu değil, sadece Random Forest çalışacak (pip install torch).")

    modeller = ["RF"] + (["CNN"] if cnn_aktif else [])
    tum_gercek, tum_tahmin = [], {m: [] for m in modeller}
    kat_sonuc = []
    for ad, tr, te in bolmeler(args.deney, y, grup, kisi, oda):
        satir = {"bolme": ad, "egitim": int(len(tr)), "test": int(len(te))}
        rf = md.rf_yeni().fit(F[tr], y[tr])
        tp = rf.predict(F[te]); tum_tahmin["RF"].append(tp)
        satir["RF"] = olc(y[te], tp)
        if cnn_aktif:
            cnn = md.cnn_egit(Xc[tr], y[tr], len(config.SINIFLAR), epok=args.epok)
            tp = md.cnn_olasilik(cnn, Xc[te]).argmax(1); tum_tahmin["CNN"].append(tp)
            satir["CNN"] = olc(y[te], tp)
        tum_gercek.append(y[te])
        kat_sonuc.append(satir)
        print(f"[{ad}] " + "  ".join(f"{m}: doğruluk={satir[m]['dogruluk']:.3f} "
                                       f"düşme_duyarlılık={satir[m]['dusme_duyarlilik']}" for m in modeller))

    yg = np.concatenate(tum_gercek)
    ozet = {"deney": args.deney, "klasor": args.klasor, "pencere_sayisi": int(len(y)),
            "deneme_sayisi": int(len(np.unique(grup))), "katlar": kat_sonuc, "genel": {}}
    for m in modeller:
        tp = np.concatenate(tum_tahmin[m])
        ozet["genel"][m] = olc(yg, tp)
        cm = confusion_matrix(yg, tp, labels=range(len(config.SINIFLAR)))
        ozet["genel"][m]["karmasiklik"] = cm.tolist()
        karmasiklik_ciz(cm, f"{m} - {args.deney} deneyi  (doğruluk %{ozet['genel'][m]['dogruluk'] * 100:.1f})",
                        os.path.join(config.SONUC_KLASORU, f"karmasiklik_{m}_{args.deney}.png"))

    # ---- Son modeller: tüm veriyle eğit, kaydet, hız ölç ----
    print("\nTüm veriyle son modeller eğitiliyor...")
    rf = md.rf_yeni().fit(F, y)
    rf.set_params(n_jobs=1)   # tek pencere tahmininde daha hızlı
    meta = {"siniflar": config.SINIFLAR, "fs": config.FS, "pencere_sn": config.PENCERE_SN,
            "hareket_esigi": esik, "oznitelikler": co.CIFT_OZNITELIK_ADLARI,
            "cift_hat": True, "cnn_kanal": int(Xc.shape[1])}
    joblib.dump({"model": rf, "meta": meta}, os.path.join(config.MODEL_KLASORU, "rf.joblib"))
    t = time.perf_counter(); [rf.predict(F[:1]) for _ in range(20)]
    ozet["genel"]["RF"]["cikarim_ms"] = (time.perf_counter() - t) / 20 * 1000

    onem = sorted(zip(co.CIFT_OZNITELIK_ADLARI, rf.feature_importances_), key=lambda x: -x[1])
    ozet["oznitelik_onemi"] = [(a, float(v)) for a, v in onem]
    fig, ax = plt.subplots(figsize=(6, 5))
    ax.barh([a for a, _ in onem[:12]][::-1], [v for _, v in onem[:12]][::-1], color="#2a7ab9")
    ax.set_title("Random Forest - en önemli 12 öznitelik", fontsize=10); fig.tight_layout()
    fig.savefig(os.path.join(config.SONUC_KLASORU, "oznitelik_onemi.png"), dpi=150); plt.close(fig)

    if cnn_aktif:
        import torch
        cnn = md.cnn_egit(Xc, y, len(config.SINIFLAR), epok=args.epok, sessiz=False)
        torch.save({"durum": cnn.state_dict(), "meta": meta}, os.path.join(config.MODEL_KLASORU, "cnn.pt"))
        t = time.perf_counter(); [md.cnn_olasilik(cnn, Xc[:1]) for _ in range(20)]
        ozet["genel"]["CNN"]["cikarim_ms"] = (time.perf_counter() - t) / 20 * 1000

    with open(os.path.join(config.SONUC_KLASORU, f"rapor_{args.deney}.json"), "w", encoding="utf-8") as f:
        json.dump(ozet, f, ensure_ascii=False, indent=2)

    print("\n================ SONUÇ ================")
    print(f"Deney: {args.deney}   Deneme: {ozet['deneme_sayisi']}   Pencere: {ozet['pencere_sayisi']}")
    print(f"{'Model':6} {'Doğruluk':>9} {'Makro F1':>9} {'Düşme duyarl.':>14} {'Yanlış alarm':>13} {'Çıkarım':>9}")
    for m in modeller:
        g = ozet["genel"][m]
        print(f"{m:6} {g['dogruluk'] * 100:8.1f}% {g['makro_f1'] * 100:8.1f}% "
              f"{(g['dusme_duyarlilik'] or 0) * 100:13.1f}% {(g['yanlis_alarm_orani'] or 0) * 100:12.1f}% "
              f"{g['cikarim_ms']:7.2f}ms")
    print(f"Hareket eşiği (boş odadan): {esik}")
    print(f"Grafikler ve rapor: {config.SONUC_KLASORU}")


if __name__ == "__main__":
    main()
