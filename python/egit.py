"""
MODEL EĞİTİMİ VE KARŞILAŞTIRMA  (Random Forest  vs  1D-CNN)
=============================================================
veri/ klasöründeki tüm denemeleri okur, filtreler, pencerelere böler,
iki modeli de dürüst bir şekilde test eder ve sonuçları sonuclar/ klasörüne yazar.

Dürüst test = AYNI DENEMEDEN çıkan pencereler hiçbir zaman hem eğitimde
hem testte bulunmaz (yoksa doğruluk yapay olarak %99 çıkar - jüri bunu sorar!).

Veri artırma: eğitim kısmında olay pencereleri daha sık kaydırılarak çıkarılır
(config.EGITIM_OLAY_KAYDIRMALARI); test kısmı her zaman standart pencerelerle ölçülür.

Düşme eşiği: sabit 0.5 yerine, çapraz doğrulamadaki (katlar dışı) olasılıklardan
"yanlış alarm <= HEDEF_YANLIS_ALARM iken en yüksek düşme duyarlılığı" veren eşik seçilir
ve modelle birlikte kaydedilir. Canlı tespit bu eşiği kullanır.

Deney türleri:
    python egit.py                      # karışık: 5 katlı, deneme bazında ayrılmış
    python egit.py --deney oda          # bir odada eğit, diğer odada test et
    python egit.py --deney kisi         # bir kişide eğit, diğer kişide test et
    python egit.py --klasor veri/sahte  # sadece belli bir klasörü kullan
    python egit.py --artirma-yok        # veri artırmayı kapat (eski davranış)
Son olarak tüm veriyle eğitilen modeller modeller/ klasörüne kaydedilir.
"""
import argparse
import hashlib
import json
import os
import time

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold

import config
import csi_ortak as co
import modeller as md


def veri_hazirla(klasor, kaydirmalar=None, sessiz=False):
    """Denemeleri okur ve pencerelere böler.
    Dönüş: (F, Xc, y, grup, kisi, oda, esik)  - grup = deneme numarası (dosya sırasına göre)."""
    denemeler = co.tum_denemeler(klasor)
    if not denemeler:
        raise SystemExit(f"{klasor} içinde veri yok. Önce kayit_topla.py (ya da sahte_veri.py) çalıştır.")
    eski = getattr(config, "OLAY_KAYDIRMALARI", None)
    if kaydirmalar is not None:
        config.OLAY_KAYDIRMALARI = kaydirmalar
    F, Xc, y, grup, kisi, oda = [], [], [], [], [], []
    bos_enerji = []
    cift_sayac = 0
    atlanan = []
    try:
        for gi, m in enumerate(denemeler):
            try:
                Xf1, rssi1, Xf2, rssi2, cift_var = co.deneme_cift_oku(m["yol"])
            except co.VeriHatasi as e:
                atlanan.append(str(e))
                continue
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
    finally:
        config.OLAY_KAYDIRMALARI = eski
    if not y:
        raise SystemExit("Hiç pencere çıkarılamadı (kayıtlar çok kısa ya da bozuk).")
    if not sessiz:
        n_den = len(denemeler) - len(atlanan)
        print(f"{n_den} deneme ({cift_sayac} çift alıcı, {n_den - cift_sayac} tek alıcı) -> "
              f"{len(y)} pencere ({len(co.CIFT_OZNITELIK_ADLARI)} RF özniteliği, {np.asarray(Xc).shape[1]} CNN kanalı). "
              "Sınıf dağılımı:", {c: int((np.array(y) == i).sum()) for i, c in enumerate(config.SINIFLAR)})
        for a in atlanan:
            print("  ATLANDI:", a)
    esik = None
    if bos_enerji:
        e = np.concatenate(bos_enerji)
        esik = float(np.percentile(e, 99.5) * 1.5)
    return (np.array(F), np.array(Xc), np.array(y), np.array(grup), np.array(kisi), np.array(oda), esik)


def bolmeler(deney, y, grup, kisi, oda):
    """Deneme (grup) düzeyinde bölmeler. Dönüş: [(ad, egitim_gruplari, test_gruplari)]"""
    gruplar = np.unique(grup)
    g_sinif = np.array([y[grup == g][0] for g in gruplar])
    if deney == "karisik":
        sayim = np.bincount(g_sinif)
        k = max(2, min(5, int(sayim[sayim > 0].min())))   # her sınıftan her katta en az 1 deneme
        return [(f"kat{i + 1}", gruplar[tr], gruplar[te]) for i, (tr, te) in
                enumerate(StratifiedGroupKFold(k, shuffle=True, random_state=0).split(gruplar, g_sinif, gruplar))]
    alan = oda if deney == "oda" else kisi
    degerler = np.unique(alan)
    if len(degerler) < 2:
        raise SystemExit(f"'{deney}' deneyi için en az 2 farklı {deney} gerekir. Bulunan: {list(degerler)}")
    g_alan = np.array([alan[grup == g][0] for g in gruplar])
    return [(f"test={v}", gruplar[g_alan != v], gruplar[g_alan == v]) for v in degerler]


def olc(y_true, y_pred):
    d = config.SINIFLAR.index("dusme")
    dus = y_true == d
    tahmin_dus = y_pred == d
    sinif_f1 = f1_score(y_true, y_pred, average=None, labels=range(len(config.SINIFLAR)), zero_division=0)
    return {
        "dogruluk": float(accuracy_score(y_true, y_pred)),
        "makro_f1": float(f1_score(y_true, y_pred, average="macro", labels=range(len(config.SINIFLAR)), zero_division=0)),
        "dusme_duyarlilik": float(tahmin_dus[dus].mean()) if dus.any() else None,   # düşmelerin kaçını yakaladı
        "yanlis_alarm_orani": float(tahmin_dus[~dus].mean()) if (~dus).any() else None,  # düşme olmayanların kaçına alarm
        "dusme_kesinlik": float(dus[tahmin_dus].mean()) if tahmin_dus.any() else None,
        "sinif_f1": {c: float(v) for c, v in zip(config.SINIFLAR, sinif_f1)},
    }


def esikli_tahmin(P, esik):
    """Düşme olasılığı eşiği aşarsa 'düşme', aşmazsa kalan sınıflardan en olasısı."""
    d = config.SINIFLAR.index("dusme")
    Q = P.copy()
    Q[:, d] = -1
    tp = Q.argmax(1)
    tp[P[:, d] >= esik] = d
    return tp


def esik_sec(y, P, hedef_fa=None):
    """Katlar dışı olasılıklardan düşme eşiğini seçer: yanlış alarm <= hedef iken en yüksek duyarlılık."""
    hedef_fa = config.HEDEF_YANLIS_ALARM if hedef_fa is None else hedef_fa
    d = config.SINIFLAR.index("dusme")
    dus = y == d
    egri = []
    for e in np.round(np.arange(0.10, 0.91, 0.025), 3):
        tahmin = P[:, d] >= e
        egri.append({"esik": float(e), "duyarlilik": float(tahmin[dus].mean()) if dus.any() else 0.0,
                     "yanlis_alarm": float(tahmin[~dus].mean()) if (~dus).any() else 0.0})
    uygun = [r for r in egri if r["yanlis_alarm"] <= hedef_fa]
    secilen = max(uygun, key=lambda r: (r["duyarlilik"], -r["yanlis_alarm"])) if uygun else egri[-1]
    return secilen, egri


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


def esik_egrisi_ciz(egriler, secilenler, yol):
    fig, ax = plt.subplots(figsize=(6, 4.2))
    for m, egri in egriler.items():
        ax.plot([r["yanlis_alarm"] * 100 for r in egri], [r["duyarlilik"] * 100 for r in egri], marker=".", label=m)
        s = secilenler[m]
        ax.scatter([s["yanlis_alarm"] * 100], [s["duyarlilik"] * 100], s=80, zorder=5,
                   label=f"{m} seçilen eşik {s['esik']:.2f}")
    ax.axvline(config.HEDEF_YANLIS_ALARM * 100, color="#c33", ls=":", lw=1, label="hedef yanlış alarm")
    ax.set_xlabel("Yanlış alarm oranı (%)"); ax.set_ylabel("Düşme duyarlılığı (%)")
    ax.set_title("Düşme eşiği: duyarlılık / yanlış alarm dengesi", fontsize=10)
    ax.grid(alpha=.3); ax.legend(fontsize=7); fig.tight_layout(); fig.savefig(yol, dpi=150); plt.close(fig)


def veri_parmak_izi(klasor):
    """Eğitimde kullanılan dosya listesinin özeti (model hangi veriyle eğitildi?)."""
    h = hashlib.sha256()
    dosyalar = [m["yol"] for m in co.tum_denemeler(klasor)]
    for d in dosyalar:
        h.update(os.path.basename(d).encode()); h.update(str(os.path.getsize(d)).encode())
    return {"deneme": len(dosyalar), "ozet": h.hexdigest()[:16]}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--klasor", default=config.VERI_KLASORU)
    p.add_argument("--deney", choices=["karisik", "oda", "kisi"], default="karisik")
    p.add_argument("--epok", type=int, default=45)
    p.add_argument("--cnn-yok", action="store_true", help="CNN'i atla (hızlı deneme)")
    p.add_argument("--artirma-yok", action="store_true", help="Eğitimde veri artırmayı kapat")
    p.add_argument("--hedef-fa", type=float, default=config.HEDEF_YANLIS_ALARM, help="Kabul edilen yanlış alarm oranı")
    args = p.parse_args()
    os.makedirs(config.SONUC_KLASORU, exist_ok=True)
    os.makedirs(config.MODEL_KLASORU, exist_ok=True)
    t_bas = time.time()

    F, Xc, y, grup, kisi, oda, esik = veri_hazirla(args.klasor)
    if args.artirma_yok:
        Fe, Xce, ye, ge = F, Xc, y, grup
    else:
        Fe, Xce, ye, ge, *_ = veri_hazirla(args.klasor, config.EGITIM_OLAY_KAYDIRMALARI, sessiz=True)
        print(f"Veri artırma: eğitim için {len(ye)} pencere (test {len(y)} standart pencereyle ölçülür).")
    cnn_aktif = md.TORCH_VAR and not args.cnn_yok
    if not md.TORCH_VAR:
        print("UYARI: PyTorch kurulu değil, sadece Random Forest çalışacak (pip install torch).")

    modeller = ["RF"] + (["CNN"] if cnn_aktif else [])
    di = config.SINIFLAR.index("dusme")
    P_oof = {m: np.zeros((len(y), len(config.SINIFLAR))) for m in modeller}
    kat_sonuc = []
    for ad, tr_g, te_g in bolmeler(args.deney, y, grup, kisi, oda):
        tr, te = np.isin(ge, tr_g), np.isin(grup, te_g)
        satir = {"bolme": ad, "egitim": int(tr.sum()), "test": int(te.sum())}
        rf = md.rf_yeni().fit(Fe[tr], ye[tr])
        P_oof["RF"][te] = rf.predict_proba(F[te])
        satir["RF"] = olc(y[te], P_oof["RF"][te].argmax(1))
        if cnn_aktif:
            cnn = md.cnn_egit(Xce[tr], ye[tr], len(config.SINIFLAR), epok=args.epok)
            P_oof["CNN"][te] = md.cnn_olasilik(cnn, Xc[te])
            satir["CNN"] = olc(y[te], P_oof["CNN"][te].argmax(1))
        kat_sonuc.append(satir)
        print(f"[{ad}] " + "  ".join(f"{m}: doğruluk={satir[m]['dogruluk']:.3f} "
                                       f"düşme_duyarlılık={satir[m]['dusme_duyarlilik']}" for m in modeller))

    ozet = {"deney": args.deney, "klasor": os.path.relpath(args.klasor, config.UYGULAMA_KLASORU),
            "pencere_sayisi": int(len(y)), "egitim_pencere_sayisi": int(len(ye)),
            "deneme_sayisi": int(len(np.unique(grup))), "veri_artirma": not args.artirma_yok,
            "hedef_yanlis_alarm": args.hedef_fa, "katlar": kat_sonuc, "genel": {}, "esikli": {}}
    egriler, secilenler = {}, {}
    for m in modeller:
        tp = P_oof[m].argmax(1)
        ozet["genel"][m] = olc(y, tp)
        try:
            ozet["genel"][m]["dusme_auc"] = float(roc_auc_score(y == di, P_oof[m][:, di]))
        except ValueError:
            ozet["genel"][m]["dusme_auc"] = None
        cm = confusion_matrix(y, tp, labels=range(len(config.SINIFLAR)))
        ozet["genel"][m]["karmasiklik"] = cm.tolist()
        karmasiklik_ciz(cm, f"{m} - {args.deney} deneyi  (doğruluk %{ozet['genel'][m]['dogruluk'] * 100:.1f})",
                        os.path.join(config.SONUC_KLASORU, f"karmasiklik_{m}_{args.deney}.png"))
        secilen, egri = esik_sec(y, P_oof[m], args.hedef_fa)
        egriler[m], secilenler[m] = egri, secilen
        tpe = esikli_tahmin(P_oof[m], secilen["esik"])
        ozet["esikli"][m] = {**olc(y, tpe), "esik": secilen["esik"],
                             "karmasiklik": confusion_matrix(y, tpe, labels=range(len(config.SINIFLAR))).tolist()}
        ozet["esikli"][m]["egri"] = egri
    esik_egrisi_ciz(egriler, secilenler, os.path.join(config.SONUC_KLASORU, f"esik_egrisi_{args.deney}.png"))

    # ---- Son modeller: tüm veriyle eğit, kaydet, hız ölç ----
    print("\nTüm veriyle son modeller eğitiliyor...")
    meta = {"siniflar": config.SINIFLAR, "fs": config.FS, "pencere_sn": config.PENCERE_SN,
            "hareket_esigi": esik, "oznitelikler": co.CIFT_OZNITELIK_ADLARI,
            "cift_hat": True, "cnn_kanal": int(Xc.shape[1]),
            "aktif_tasiyicilar": list(config.AKTIF_TASIYICILAR), "agc_duzelt": bool(config.AGC_DUZELT),
            "veri": veri_parmak_izi(args.klasor), "egitim_zamani": time.strftime("%Y-%m-%d %H:%M:%S"),
            "veri_artirma": not args.artirma_yok}
    rf = md.rf_yeni().fit(Fe, ye)
    rf.set_params(n_jobs=1)   # tek pencere tahmininde daha hızlı
    joblib.dump({"model": rf, "meta": {**meta, "dusme_esigi": secilenler["RF"]["esik"]}},
                os.path.join(config.MODEL_KLASORU, "rf.joblib"), compress=3)
    t = time.perf_counter(); [rf.predict_proba(F[:1]) for _ in range(20)]
    ozet["genel"]["RF"]["cikarim_ms"] = (time.perf_counter() - t) / 20 * 1000

    onem = sorted(zip(co.CIFT_OZNITELIK_ADLARI, rf.feature_importances_), key=lambda x: -x[1])
    ozet["oznitelik_onemi"] = [(a, float(v)) for a, v in onem]
    fig, ax = plt.subplots(figsize=(6, 5))
    ax.barh([a for a, _ in onem[:12]][::-1], [v for _, v in onem[:12]][::-1], color="#2a7ab9")
    ax.set_title("Random Forest - en önemli 12 öznitelik", fontsize=10); fig.tight_layout()
    fig.savefig(os.path.join(config.SONUC_KLASORU, "oznitelik_onemi.png"), dpi=150); plt.close(fig)

    if cnn_aktif:
        import torch
        cnn = md.cnn_egit(Xce, ye, len(config.SINIFLAR), epok=args.epok, sessiz=False)
        torch.save({"durum": cnn.state_dict(), "meta": {**meta, "dusme_esigi": secilenler["CNN"]["esik"]}},
                   os.path.join(config.MODEL_KLASORU, "cnn.pt"))
        t = time.perf_counter(); [md.cnn_olasilik(cnn, Xc[:1]) for _ in range(20)]
        ozet["genel"]["CNN"]["cikarim_ms"] = (time.perf_counter() - t) / 20 * 1000

    ozet["sure_sn"] = round(time.time() - t_bas, 1)
    with open(os.path.join(config.SONUC_KLASORU, f"rapor_{args.deney}.json"), "w", encoding="utf-8") as f:
        json.dump(ozet, f, ensure_ascii=False, indent=2)

    print("\n================ SONUÇ ================")
    print(f"Deney: {args.deney}   Deneme: {ozet['deneme_sayisi']}   Pencere: {ozet['pencere_sayisi']}")
    print(f"{'Model':14} {'Doğruluk':>9} {'Makro F1':>9} {'Düşme duyarl.':>14} {'Yanlış alarm':>13} {'AUC':>6}")
    for m in modeller:
        for etiket, g in ((m + " (argmax)", ozet["genel"][m]), (f"{m} (eşik {ozet['esikli'][m]['esik']:.2f})", ozet["esikli"][m])):
            print(f"{etiket:14} {g['dogruluk'] * 100:8.1f}% {g['makro_f1'] * 100:8.1f}% "
                  f"{(g['dusme_duyarlilik'] or 0) * 100:13.1f}% {(g['yanlis_alarm_orani'] or 0) * 100:12.1f}% "
                  f"{(ozet['genel'][m].get('dusme_auc') or 0):6.3f}")
    for m in modeller:
        print(f"{m} çıkarım süresi: {ozet['genel'][m]['cikarim_ms']:.2f} ms / pencere")
    print(f"Hareket eşiği (boş odadan): {esik}")
    print(f"Grafikler ve rapor: {config.SONUC_KLASORU}")


if __name__ == "__main__":
    main()
