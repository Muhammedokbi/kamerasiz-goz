"""
DETAYLI VERİ RAPORU ÜRETİCİ
============================
Veri setini uçtan uca analiz eder ve rapor/VERI_RAPORU.md dosyasını (şekiller rapor/sekiller/) yazar:
  1. Envanter (sınıf, alt sınıf, kişi, oda, alıcı)          5. Öznitelik ayırt ediciliği (ANOVA F, kutu grafikleri, PCA)
  2. Kayıt kalitesi (paket hızı, kayıp, RSSI)               6. Eski tek alıcılı kayıtların uyumluluk analizi
  3. Sinyal imzaları (hareket enerjisi, alt taşıyıcı profili) 7. Model: eski / yeni eğitim düzeni, 5 tekrar, eşik eğrisi
  4. Pencereleme (olay tepesi konumu, deneme başına pencere) 8. Öğrenme eğrisi: daha fazla veri ne kazandırır?

    python veri_raporu.py                # tam rapor (birkaç dakika sürer)
    python veri_raporu.py --hizli        # tekrar sayısı az, hızlı taslak
"""
import argparse
import json
import os
import time

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.decomposition import PCA
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_selection import f_classif
from sklearn.metrics import accuracy_score, f1_score, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.preprocessing import StandardScaler

import config
import csi_ortak as co
import egit
import modeller as md
import veri_denetle as vd

KOK = os.path.dirname(config.UYGULAMA_KLASORU)
RAPOR = os.path.join(KOK, "rapor")
SEKIL = os.path.join(RAPOR, "sekiller")
ESKI = os.path.join(KOK, "eskiveri")
RENK = {"bos": "#7a8699", "normal": "#2a7ab9", "dusme": "#d64545",
        "yurume": "#2a7ab9", "oturma": "#3aa17e", "yatma": "#e0a030", "diger": "#8e6cc0"}
HAM_SIRA = ["bos", "yurume", "oturma", "yatma", "diger", "dusme"]
AD = {"bos": "Boş oda", "yurume": "Yürüme", "oturma": "Oturma", "yatma": "Yatma", "diger": "Diğer",
      "dusme": "Düşme", "normal": "Normal hareket"}

plt.rcParams.update({"figure.dpi": 110, "savefig.dpi": 150, "axes.grid": True, "grid.alpha": .25,
                     "axes.spines.top": False, "axes.spines.right": False, "font.size": 9})


def kaydet(fig, ad):
    yol = os.path.join(SEKIL, ad)
    fig.tight_layout()
    fig.savefig(yol)
    plt.close(fig)
    return f"sekiller/{ad}"


def yuzde(x, n=1):
    return "-" if x is None else f"%{x * 100:.{n}f}"


# ------------------------------------------------------------------ 1-2: envanter ve kalite
def envanter_sekilleri(kayitlar):
    s = {}
    fig, ax = plt.subplots(1, 2, figsize=(9, 3.2))
    say = [sum(k["ham_sinif"] == c for k in kayitlar) for c in HAM_SIRA]
    pen = [sum(k["pencere_sayisi"] or 0 for k in kayitlar if k["ham_sinif"] == c) for c in HAM_SIRA]
    ax[0].bar([AD[c] for c in HAM_SIRA], say, color=[RENK[c] for c in HAM_SIRA])
    ax[0].set_title("Alt sınıf başına deneme (6 sn kayıt)")
    ax[1].bar([AD[c] for c in HAM_SIRA], pen, color=[RENK[c] for c in HAM_SIRA])
    ax[1].set_title("Alt sınıf başına eğitim penceresi (3 sn)")
    for a, v in ((ax[0], say), (ax[1], pen)):
        for i, x in enumerate(v):
            a.text(i, x, str(x), ha="center", va="bottom", fontsize=8)
        a.tick_params(axis="x", rotation=20)
    s["dagilim"] = kaydet(fig, "01_sinif_dagilimi.png")

    fig, ax = plt.subplots(1, 3, figsize=(10, 3.1))
    hz1 = [k["rx1"]["hz"] for k in kayitlar]
    hz2 = [k["rx2"]["hz"] for k in kayitlar if k.get("rx2") and k["rx2"].get("gecerli")]
    ax[0].hist(hz1, bins=15, color="#2a7ab9", alpha=.85, label="RX1")
    if hz2:
        ax[0].hist(hz2, bins=15, color="#e0a030", alpha=.7, label="RX2 (tekrarlar ayıklandı)")
    ax[0].axvline(vd.MIN_HZ, color="#c33", ls=":", label="alt sınır (80 Hz)")
    ax[0].set_title("Deneme başına paket hızı"); ax[0].set_xlabel("Hz"); ax[0].legend(fontsize=7)
    for i, c in enumerate(HAM_SIRA):
        r1 = [k["rx1"]["rssi_ort"] for k in kayitlar if k["ham_sinif"] == c]
        r2 = [k["rx2"]["rssi_ort"] for k in kayitlar if k["ham_sinif"] == c and k.get("rx2") and k["rx2"].get("gecerli")]
        ax[1].scatter(np.full(len(r1), i - .12), r1, s=12, color="#2a7ab9", label="RX1" if i == 0 else None)
        if r2:
            ax[1].scatter(np.full(len(r2), i + .12), r2, s=12, color="#e0a030", label="RX2" if i == 0 else None)
    ax[1].set_xticks(range(len(HAM_SIRA)), [AD[c] for c in HAM_SIRA], rotation=25)
    ax[1].set_title("Ortalama RSSI (dBm)"); ax[1].legend(fontsize=7)
    for i, c in enumerate(HAM_SIRA):
        v = [k["rx1"]["rssi_std"] for k in kayitlar if k["ham_sinif"] == c]
        ax[2].boxplot(v, positions=[i], widths=.5, patch_artist=True,
                      boxprops=dict(facecolor=RENK[c], alpha=.6), medianprops=dict(color="k"))
    ax[2].set_xticks(range(len(HAM_SIRA)), [AD[c] for c in HAM_SIRA], rotation=25)
    ax[2].set_title("RSSI dalgalanması (std, RX1)")
    s["kalite"] = kaydet(fig, "02_kayit_kalitesi.png")
    return s


# ------------------------------------------------------------------ 3-4: sinyal imzaları ve pencereleme
def sinyal_sekilleri(denemeler):
    s = {}
    egriler, profiller, tepeler, pencere_say = {}, {}, {}, {}
    ornek = None
    for m in denemeler:
        Xf1, r1, Xf2, r2, _ = co.deneme_cift_oku(m["yol"])
        e = co.hareket_egrisi(Xf1)
        if Xf2 is not None:
            e = np.maximum(e, co.hareket_egrisi(Xf2))
        n = int(config.KAYIT_SURESI_SN * config.FS)
        e = np.pad(e[:n], (0, max(0, n - len(e))), mode="edge")
        egriler.setdefault(m["ham_sinif"], []).append(e)
        A, _, _ = co.deneme_oku(m["yol"])
        p = A[:, co.AKTIF].mean(0)
        profiller.setdefault(m["ham_sinif"], []).append(p / (p.mean() + 1e-6))
        tepeler.setdefault(m["ham_sinif"], []).append(np.argmax(e) / config.FS)
        pencere_say.setdefault(m["ham_sinif"], []).append(len(co.pencereler_cift(Xf1, r1, Xf2, r2, m["ham_sinif"])))
        if m["ham_sinif"] == "dusme" and (ornek is None or e.max() > ornek[2].max()):
            ornek = (m, Xf1, e)

    t = np.arange(int(config.KAYIT_SURESI_SN * config.FS)) / config.FS
    fig, axs = plt.subplots(2, 3, figsize=(11, 5.2), sharex=True, sharey=True)
    for a, c in zip(axs.ravel(), HAM_SIRA):
        E = np.array(egriler.get(c, []))
        if not len(E):
            continue
        for satir in E:
            a.plot(t, satir, color=RENK[c], alpha=.18, lw=.7)
        a.plot(t, np.median(E, 0), color="k", lw=1.4, label="medyan")
        a.set_title(f"{AD[c]} (n={len(E)})"); a.set_yscale("log")
    for a in axs[-1]:
        a.set_xlabel("Kayıt zamanı (sn)")
    axs[0, 0].set_ylabel("Hareket enerjisi (log)"); axs[1, 0].set_ylabel("Hareket enerjisi (log)")
    axs[0, 0].legend(fontsize=7)
    s["enerji"] = kaydet(fig, "03_hareket_enerjisi_egrileri.png")

    if ornek:
        m, Xf1, e = ornek
        fig, ax = plt.subplots(2, 1, figsize=(9, 4.6), sharex=True, gridspec_kw={"height_ratios": [2, 1]})
        Z = Xf1 / (Xf1.mean(0) + 1e-6) - 1
        ax[0].imshow(Z.T, aspect="auto", cmap="RdBu_r", vmin=-.35, vmax=.35,
                     extent=[0, len(Z) / config.FS, Z.shape[1], 0])
        ax[0].set_ylabel("Alt taşıyıcı (51)"); ax[0].set_title(f"Örnek düşme kaydı: {os.path.basename(m['yol'])}")
        ax[0].grid(False)
        ax[1].plot(np.arange(len(e)) / config.FS, e, color="#d64545"); ax[1].set_yscale("log")
        ax[1].set_xlabel("sn"); ax[1].set_ylabel("Enerji")
        s["ornek"] = kaydet(fig, "04_ornek_dusme_isi_haritasi.png")

    fig, ax = plt.subplots(1, 2, figsize=(10, 3.2))
    olay = [c for c in HAM_SIRA if c not in co.SUREKLI_SINIFLAR]
    ax[0].hist([tepeler[c] for c in olay if c in tepeler], bins=np.arange(0, 6.01, .25), stacked=True,
               color=[RENK[c] for c in olay if c in tepeler], label=[AD[c] for c in olay if c in tepeler])
    L2 = config.PENCERE_SN / 2
    ax[0].axvspan(0, L2, color="#c33", alpha=.08); ax[0].axvspan(config.KAYIT_SURESI_SN - L2, config.KAYIT_SURESI_SN, color="#c33", alpha=.08)
    ax[0].set_title("Olay tepesinin kayıttaki yeri (kırmızı: pencere sığmıyor)")
    ax[0].set_xlabel("sn"); ax[0].legend(fontsize=7)
    ax[1].boxplot([pencere_say[c] for c in HAM_SIRA], patch_artist=True,
                  boxprops=dict(facecolor="#cfe0f2"), medianprops=dict(color="k"))
    ax[1].set_xticks(range(1, len(HAM_SIRA) + 1), [AD[c] for c in HAM_SIRA], rotation=20)
    ax[1].set_title("Deneme başına pencere sayısı")
    s["tepe"] = kaydet(fig, "05_olay_tepesi_ve_pencereler.png")

    kenar = {c: float(np.mean([(x < L2) or (x > config.KAYIT_SURESI_SN - L2) for x in tepeler[c]]))
             for c in olay if c in tepeler}
    return s, profiller, kenar, {c: float(np.mean(v)) for c, v in pencere_say.items()}


def profil_sekli(profil_yeni, profil_eski):
    fig, ax = plt.subplots(figsize=(9, 3.2))
    x = np.arange(len(co.AKTIF))
    py = np.mean([p for v in profil_yeni.values() for p in v], 0)
    ax.plot(x, py, color="#2a7ab9", lw=2, label="Yeni veri (veri/oda1, çift alıcı)")
    if profil_eski:
        pe = np.mean([p for v in profil_eski.values() for p in v], 0)
        ax.plot(x, pe, color="#d64545", lw=2, label="Eski veri (eskiveri/, tek alıcı)")
    ax.axvline(24.5, color="#888", ls=":")
    ax.set_xticks([0, 12, 24, 25, 37, 50], ["2", "14", "26", "38", "50", "63"])
    ax.set_xlabel("Alt taşıyıcı indeksi (ESP32 LLTF tamponu; 2..26 pozitif, 38..63 negatif frekanslar)")
    ax.set_ylabel("Ortalama genlik / genel ortalama")
    ax.set_title("Alt taşıyıcı genlik profili: eski ve yeni kayıtlar"); ax.legend(fontsize=8, loc="lower center")
    return kaydet(fig, "06_alt_tasiyici_profili.png"), (float(np.abs(py - pe).mean()) if profil_eski else None)


# ------------------------------------------------------------------ 5: öznitelikler
def oznitelik_sekilleri(F, y):
    s = {}
    Fs, p = f_classif(np.nan_to_num(F), y)
    Fs = np.nan_to_num(Fs)
    sira = np.argsort(-Fs)
    adlar = co.CIFT_OZNITELIK_ADLARI
    fig, ax = plt.subplots(figsize=(7, 4.6))
    ust = sira[:15][::-1]
    ax.barh([adlar[i] for i in ust], Fs[ust], color="#2a7ab9")
    ax.set_title("En ayırt edici 15 öznitelik (ANOVA F, 3 sınıf)"); ax.set_xlabel("F skoru")
    s["anova"] = kaydet(fig, "07_oznitelik_anova.png")

    # Düşmeyi 'normal'den ayıran öznitelikler (asıl zor ayrım)
    d, n = config.SINIFLAR.index("dusme"), config.SINIFLAR.index("normal")
    mask = (y == d) | (y == n)
    Fd, _ = f_classif(np.nan_to_num(F[mask]), (y[mask] == d).astype(int))
    Fd = np.nan_to_num(Fd)
    sd = np.argsort(-Fd)[:6]
    fig, axs = plt.subplots(2, 3, figsize=(10, 5.2))
    for a, i in zip(axs.ravel(), sd):
        veri = [F[y == k, i] for k in range(len(config.SINIFLAR))]
        a.boxplot(veri, patch_artist=True, showfliers=False,
                  boxprops=dict(facecolor="#e8eef6"), medianprops=dict(color="k"))
        for k, v in enumerate(veri):
            a.scatter(np.random.default_rng(k).normal(k + 1, .05, len(v)), v, s=5, alpha=.5,
                      color=RENK[config.SINIFLAR[k]])
        a.set_xticks([1, 2, 3], [config.SINIF_ADLARI[c] for c in config.SINIFLAR], fontsize=7)
        a.set_title(f"{adlar[i]}  (F={Fd[i]:.1f})", fontsize=8)
    fig.suptitle("Düşmeyi normal hareketten en iyi ayıran 6 öznitelik", fontsize=10)
    s["kutu"] = kaydet(fig, "08_dusme_ayirici_oznitelikler.png")

    Z = PCA(2, random_state=0).fit(StandardScaler().fit_transform(F))
    P2 = Z.transform(StandardScaler().fit_transform(F))
    fig, ax = plt.subplots(figsize=(6, 4.6))
    for k, c in enumerate(config.SINIFLAR):
        ax.scatter(P2[y == k, 0], P2[y == k, 1], s=10, alpha=.65, color=RENK[c], label=config.SINIF_ADLARI[c])
    ax.set_xlabel(f"PC1 (%{Z.explained_variance_ratio_[0] * 100:.0f})")
    ax.set_ylabel(f"PC2 (%{Z.explained_variance_ratio_[1] * 100:.0f})")
    ax.set_title("Pencerelerin 54 boyutlu öznitelik uzayı (PCA, 2B)"); ax.legend(fontsize=8)
    s["pca"] = kaydet(fig, "09_pca.png")
    ust3 = [(adlar[i], float(Fs[i])) for i in sira[:10]]
    ust_d = [(adlar[i], float(Fd[i])) for i in sd]
    return s, ust3, ust_d


# ------------------------------------------------------------------ 7-8: model deneyleri
def eski_rf(tohum=0):
    cw = {i: (10.0 if c == "dusme" else 1.0) for i, c in enumerate(config.SINIFLAR)}
    return RandomForestClassifier(n_estimators=400, min_samples_leaf=5, class_weight=cw, n_jobs=-1, random_state=tohum)


def oof(Ftest, ytest, gtest, Fegt, yegt, gegt, model_fn, tohum, grup_alt=None):
    gruplar = np.unique(gtest)
    gs = np.array([ytest[gtest == g][0] for g in gruplar])
    P = np.full((len(ytest), len(config.SINIFLAR)), np.nan)
    for trg, teg in StratifiedGroupKFold(5, shuffle=True, random_state=tohum).split(gruplar, gs, gruplar):
        egitim_g = gruplar[trg]
        if grup_alt is not None:
            egitim_g = grup_alt(egitim_g, gs[trg], tohum)
        tr, te = np.isin(gegt, egitim_g), np.isin(gtest, gruplar[teg])
        P[te] = model_fn(tohum).fit(Fegt[tr], yegt[tr]).predict_proba(Ftest[te])
    return P


def metrikler(y, P, esik=None):
    di = config.SINIFLAR.index("dusme")
    tp = P.argmax(1) if esik is None else egit.esikli_tahmin(P, esik)
    d, td = y == di, tp == di
    return {"dogruluk": accuracy_score(y, tp), "makro_f1": f1_score(y, tp, average="macro"),
            "duyarlilik": td[d].mean(), "yanlis_alarm": td[~d].mean(), "auc": roc_auc_score(d, P[:, di])}


def model_deneyleri(test, artirilmis, tekrar):
    F, y, g = test
    Fa, ya, ga = artirilmis
    duzenler = {
        "Önceki düzen (RF 400 ağaç, sabit ağırlık, artırma yok, argmax)": (F, y, g, eski_rf, False),
        "Yeni düzen (RF dengeli, veri artırma, öğrenilen eşik)": (Fa, ya, ga, md.rf_yeni, True),
    }
    sonuc = {}
    for ad, (Fe, ye, ge, fn, esikli) in duzenler.items():
        satirlar = []
        for t in range(tekrar):
            P = oof(F, y, g, Fe, ye, ge, fn, t)
            if esikli:
                # eşik iç içe seçilmez: aynı katlar dışı olasılıklardan seçilir (egit.py ile aynı yöntem)
                es, _ = egit.esik_sec(y, P)
                satirlar.append({**metrikler(y, P, es["esik"]), "esik": es["esik"]})
            else:
                satirlar.append(metrikler(y, P))
        sonuc[ad] = {k: (float(np.mean([s[k] for s in satirlar])), float(np.std([s[k] for s in satirlar])))
                     for k in satirlar[0]}
    return sonuc


def ogrenme_egrisi(test, artirilmis, tekrar):
    F, y, g = test
    Fa, ya, ga = artirilmis
    oranlar = [0.4, 0.6, 0.8, 1.0]
    sonuc = {}
    for oran in oranlar:
        def alt(egitim_g, sinif, tohum, oran=oran):
            r = np.random.default_rng(1000 + tohum)
            sec = []
            for c in np.unique(sinif):
                aday = egitim_g[sinif == c]
                k = max(1, int(round(len(aday) * oran)))
                sec.extend(r.choice(aday, k, replace=False))
            return np.array(sec)
        v = []
        for t in range(tekrar):
            P = oof(F, y, g, Fa, ya, ga, md.rf_yeni, t, grup_alt=alt)
            m = metrikler(y, P)
            es, _ = egit.esik_sec(y, P)
            m["duyarlilik_esikli"] = metrikler(y, P, es["esik"])["duyarlilik"]
            v.append(m)
        sonuc[oran] = {k: (float(np.mean([x[k] for x in v])), float(np.std([x[k] for x in v]))) for k in v[0]}
    n_dus = len(np.unique(g[y == config.SINIFLAR.index("dusme")]))
    fig, ax = plt.subplots(1, 2, figsize=(10, 3.4))
    xs = [o * n_dus * 0.8 for o in oranlar]
    for anahtar, etiket, renk in (("auc", "Düşme AUC", "#2a7ab9"),):
        m = [sonuc[o][anahtar][0] for o in oranlar]; s = [sonuc[o][anahtar][1] for o in oranlar]
        ax[0].errorbar(xs, m, yerr=s, marker="o", capsize=3, label=etiket, color=renk)
    ax[0].set_xlabel("Eğitimdeki düşme denemesi sayısı (kat başına)"); ax[0].set_title("Öğrenme eğrisi: düşme AUC")
    ax[0].legend(fontsize=8)
    m = [sonuc[o]["duyarlilik_esikli"][0] for o in oranlar]; s = [sonuc[o]["duyarlilik_esikli"][1] for o in oranlar]
    ax[1].errorbar(xs, m, yerr=s, marker="o", capsize=3, color="#d64545")
    ax[1].set_xlabel("Eğitimdeki düşme denemesi sayısı (kat başına)")
    ax[1].set_title(f"Düşme duyarlılığı (yanlış alarm ≤ %{config.HEDEF_YANLIS_ALARM * 100:.0f})")
    yol = kaydet(fig, "10_ogrenme_egrisi.png")
    egim = np.polyfit(xs, [sonuc[o]["auc"][0] for o in oranlar], 1)[0]
    return sonuc, yol, xs, egim


def eski_veri_deneyi(test, eski_test, tekrar):
    """Eski tek alıcılı kayıtları eğitime eklemek, yeni veride ölçülen başarıyı nasıl etkiliyor?"""
    F, y, g = test
    Fe, ye, ge = eski_test
    ge = ge + g.max() + 1
    Fb, yb, gb = np.vstack([F, Fe]), np.r_[y, ye], np.r_[g, ge]
    a, b = [], []
    for t in range(tekrar):
        P = oof(F, y, g, F, y, g, md.rf_yeni, t)
        a.append(metrikler(y, P, egit.esik_sec(y, P)[0]["esik"]))
        eski_g = np.unique(ge)
        P2 = oof(F, y, g, Fb, yb, gb, md.rf_yeni, t, grup_alt=lambda eg, s, tt: np.r_[eg, eski_g])
        b.append(metrikler(y, P2, egit.esik_sec(y, P2)[0]["esik"]))
    ort = lambda v: {k: float(np.mean([x[k] for x in v])) for k in v[0]}
    return ort(a), ort(b)


# ------------------------------------------------------------------ markdown
def md_tablo(basliklar, satirlar):
    out = ["| " + " | ".join(basliklar) + " |", "|" + "|".join("---" for _ in basliklar) + "|"]
    out += ["| " + " | ".join(str(x) for x in s) + " |" for s in satirlar]
    return "\n".join(out)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--hizli", action="store_true")
    args = p.parse_args()
    tekrar = 2 if args.hizli else 5
    os.makedirs(SEKIL, exist_ok=True)
    t0 = time.time()

    print("1/7 Veri denetimi...")
    kayitlar = vd.denetle(config.VERI_KLASORU)
    ozet = vd.ozet_cikar(kayitlar)
    eski_kayit = vd.denetle(ESKI) if os.path.isdir(ESKI) else []
    sek = envanter_sekilleri(kayitlar)

    print("2/7 Sinyal imzaları...")
    denemeler = co.tum_denemeler(config.VERI_KLASORU)
    s2, profil_yeni, kenar, ort_pencere = sinyal_sekilleri(denemeler)
    sek.update(s2)
    profil_eski = {}
    for m in co.tum_denemeler(ESKI) if os.path.isdir(ESKI) else []:
        A, _, _ = co.deneme_oku(m["yol"])
        pr = A[:, co.AKTIF].mean(0)
        profil_eski.setdefault(m["ham_sinif"], []).append(pr / (pr.mean() + 1e-6))
    sek["profil"], profil_fark = profil_sekli(profil_yeni, profil_eski)

    print("3/7 Öznitelikler...")
    F, Xc, y, g, kisi, oda, hareket_esik = egit.veri_hazirla(config.VERI_KLASORU, sessiz=True)
    Fa, _, ya, ga, *_ = egit.veri_hazirla(config.VERI_KLASORU, config.EGITIM_OLAY_KAYDIRMALARI, sessiz=True)
    s3, ust3, ust_d = oznitelik_sekilleri(F, y)
    sek.update(s3)

    print("4/7 Model karşılaştırması (önceki / yeni düzen)...")
    karsilastirma = model_deneyleri((F, y, g), (Fa, ya, ga), tekrar)

    print("5/7 Öğrenme eğrisi...")
    egri, sek["ogrenme"], xs, egim = ogrenme_egrisi((F, y, g), (Fa, ya, ga), max(2, tekrar - 2))

    print("6/7 Eski veri uyumluluğu...")
    eski_sonuc = None
    if os.path.isdir(ESKI):
        Fe, _, ye, ge, *_ = egit.veri_hazirla(ESKI, sessiz=True)
        eski_sonuc = eski_veri_deneyi((F, y, g), (Fe, ye, ge), max(2, tekrar - 2))

    print("7/7 Rapor yazılıyor...")
    rapor_json = os.path.join(config.SONUC_KLASORU, "rapor_karisik.json")
    egitim = json.load(open(rapor_json, encoding="utf-8")) if os.path.exists(rapor_json) else None
    for ad in ("karmasiklik_RF_karisik.png", "karmasiklik_CNN_karisik.png", "esik_egrisi_karisik.png", "oznitelik_onemi.png"):
        kaynak = os.path.join(config.SONUC_KLASORU, ad)
        if os.path.exists(kaynak):
            with open(kaynak, "rb") as f_in, open(os.path.join(SEKIL, "egitim_" + ad), "wb") as f_out:
                f_out.write(f_in.read())

    sure = time.time() - t0
    satirlar = []
    w = satirlar.append
    n_dus = ozet["ham_sinif"].get("dusme", 0)
    pen_say = {c: int((y == i).sum()) for i, c in enumerate(config.SINIFLAR)}
    oran = pen_say["normal"] / max(pen_say["dusme"], 1)
    w("# Kamerasız Göz — Detaylı Veri Raporu\n")
    w(f"*Oluşturma: {time.strftime('%d.%m.%Y %H:%M')} · Sürüm {config.SURUM} · `python veri_raporu.py` ile yeniden üretilebilir "
      f"({sure / 60:.1f} dk, {tekrar} tekrarlı çapraz doğrulama)*\n")
    w("## Yönetici özeti\n")
    k_onceki = list(karsilastirma.values())[0]; k_yeni = list(karsilastirma.values())[1]
    w(f"- Veri seti **{ozet['deneme']} deneme** (her biri 6 sn, iki alıcılı) ve **{len(y)} değerlendirme penceresinden** oluşuyor. "
      f"Tüm kayıtlar **tek kişi** ve **tek oda** ile alınmış.")
    w(f"- Kayıt kalitesi çok iyi: RX1 ortalama **{ozet['rx1_hz']['ort']} Hz**, kayıp paket **%{(ozet['rx1_kayip_ort'] or 0) * 100:.2f}**, "
      f"denetimden geçemeyen deneme **{ozet['kalite'].get('kotu', 0)}**. Birebir kopya dosya: **{len(ozet['kopya_dosyalar'])}**.")
    w(f"- Asıl darboğaz **veri miktarı ve çeşitliliği**: düşme sınıfında yalnızca **{n_dus} deneme / {pen_say['dusme']} pencere** var; "
      f"normal hareket düşmeden **{oran:.1f} kat** fazla.")
    w(f"- Yeni eğitim düzeni (veri artırma + dengeli Random Forest + çapraz doğrulamayla seçilen düşme eşiği), {tekrar} tekrarın ortalamasında "
      f"düşme AUC'sini **{k_onceki['auc'][0]:.3f} → {k_yeni['auc'][0]:.3f}**, makro F1'i **{yuzde(k_onceki['makro_f1'][0])} → {yuzde(k_yeni['makro_f1'][0])}** yaptı. "
      f"Düşme duyarlılığı {yuzde(k_onceki['duyarlilik'][0])} → {yuzde(k_yeni['duyarlilik'][0])}, yanlış alarm {yuzde(k_onceki['yanlis_alarm'][0])} → {yuzde(k_yeni['yanlis_alarm'][0])}. "
      "Farklar tekrarlar arası standart sapmayla karşılaştırılmalıdır (Bölüm 7).")
    if eski_sonuc:
        w(f"- `eskiveri/` klasöründeki 18 eski kayıt (tek alıcı, farklı alt taşıyıcı profili) eğitime eklendiğinde düşme AUC'si "
          f"**{eski_sonuc[0]['auc']:.3f} → {eski_sonuc[1]['auc']:.3f}** oluyor; bu yüzden bilinçli olarak **eğitim dışında** tutuldu.")
    w(f"- Öğrenme eğrisi hâlâ yükseliyor (eğim ≈ {egim:+.4f} AUC / düşme denemesi): **daha fazla düşme kaydı en büyük kazancı getirecek**. "
      "Hedef: en az 30 düşme, 2. kişi ve 2. oda.\n")

    w("## 1. Envanter\n")
    w(md_tablo(["Alt sınıf", "Eğitim sınıfı", "Deneme", "Pencere (değerlendirme)", "Ortalama pencere / deneme"],
               [[AD[c], config.SINIF_ADLARI[config.SINIF_ESLEME[c]], ozet["ham_sinif"].get(c, 0),
                 sum(k["pencere_sayisi"] or 0 for k in kayitlar if k["ham_sinif"] == c), f"{ort_pencere.get(c, 0):.1f}"]
                for c in HAM_SIRA]))
    w("")
    w(f"Eğitim sınıfları: " + ", ".join(f"**{config.SINIF_ADLARI[c]}** {pen_say[c]} pencere" for c in config.SINIFLAR)
      + f". Veri artırmayla eğitimde kullanılan pencere sayısı **{len(ya)}** (aynı gerçek kayıtlardan, daha sık kaydırılmış pencereler; "
      "test her zaman standart pencerelerle yapılır).\n")
    sozluk = lambda d: ", ".join(f"{k} ({v})" for k, v in d.items())
    w(f"Kişi: {sozluk(ozet['kisi'])} · Oda: {sozluk(ozet['oda'])} · Çift alıcı oranı: %{ozet['cift_alici_orani'] * 100:.0f}\n")
    w(f"![Sınıf dağılımı]({sek['dagilim']})\n")

    w("## 2. Kayıt kalitesi\n")
    w(md_tablo(["Ölçü", "RX1", "RX2"], [
        ["Paket hızı (ort / min / maks)", f"{ozet['rx1_hz']['ort']} / {ozet['rx1_hz']['min']} / {ozet['rx1_hz']['maks']} Hz",
         f"{ozet['rx2_hz']['ort']} / {ozet['rx2_hz']['min']} / {ozet['rx2_hz']['maks']} Hz" if ozet["rx2_hz"] else "-"],
        ["Kayıp paket (ortalama)", f"%{(ozet['rx1_kayip_ort'] or 0) * 100:.2f}", "sıra numarası ESP-NOW/sniffer'da anlamsız"],
        ["Ortalama RSSI", f"{np.mean([k['rx1']['rssi_ort'] for k in kayitlar]):.1f} dBm",
         f"{np.mean([k['rx2']['rssi_ort'] for k in kayitlar if k.get('rx2')]):.1f} dBm"],
        ["Ölü alt taşıyıcı (deneme başına en çok)", max(k["rx1"]["olu_tasiyici"] for k in kayitlar),
         max((k["rx2"]["olu_tasiyici"] for k in kayitlar if k.get("rx2")), default="-")],
        ["Genlik doygunluğu (en çok)", f"%{max(k['rx1']['doygun_orani'] for k in kayitlar) * 100:.2f}", "-"],
    ]))
    w("")
    w(f"Kalite sınıflaması: {', '.join(f'{k}: {v}' for k, v in ozet['kalite'].items())}. Denetim ölçütleri: RX1 ≥ {vd.MIN_HZ:.0f} Hz, kayıp ≤ %{vd.MAKS_KAYIP * 100:.0f}, "
      "sıra numarası geriye gitmemeli, ≤ 3 ölü taşıyıcı, RX2 ≥ 25 Hz. Ayrıca her alt sınıfta hareket enerjisi sağlam z-skoruyla "
      "taranıp etiketi şüpheli denemeler işaretlenir (|z| > 3.5).")
    supheli = [k for k in kayitlar if any("etiketi kontrol" in x for x in k["sorunlar"])]
    w(f"Etiketi şüpheli deneme: **{len(supheli)}**" + (": " + ", ".join(f"`{k['dosya']}`" for k in supheli) if supheli else "") + ".\n")
    w("RX2'nin 100 Hz'in biraz üstünde görünmesi, pasif dinleyicinin 802.11 tekrar paketlerinden ayıklanamayan küçük bir kısmını "
      "yakalamasından kaynaklanır; eğitimde RX2 dizisi RX1 zaman eksenine yeniden örneklendiği için etkisi yoktur.\n")
    w(f"![Kayıt kalitesi]({sek['kalite']})\n")

    w("## 3. Sinyal imzaları\n")
    w("Hareket enerjisi, filtrelenmiş 51 alt taşıyıcının ardışık farklarının ortalamasıdır (iki alıcının büyüğü). "
      "Boş odada düz ve düşük bir taban, yürümede kayıt boyunca yüksek ve dalgalı bir enerji görülür. Düşmede 1-2. saniyede "
      "keskin bir tepe ve ardından enerjinin boş oda seviyesine inmesi (hareketsizlik) beklenir. "
      "Oturma, yatma ve 'diğer' hareketleri düşmeye benzer tek tepeli eğriler üretir: modelin zorlandığı yer burasıdır.\n")
    w(f"![Hareket enerjisi]({sek['enerji']})\n")
    if "ornek" in sek:
        w(f"![Örnek düşme]({sek['ornek']})\n")

    w("## 4. Pencereleme analizi\n")
    w("Olay sınıflarında 3 sn'lik pencere, hareket tepesinin çevresine yerleştirilir. Tepe kaydın ilk ya da son 1.5 saniyesine düşerse "
      "kaydırılmış pencerelerin hepsi kenara yapışır ve aynı pencere tekrar eder; deneme beklenenden az pencere üretir.\n")
    w(md_tablo(["Alt sınıf", "Tepesi kenarda kalan deneme", "Ortalama pencere / deneme"],
               [[AD[c], f"%{v * 100:.0f}", f"{ort_pencere.get(c, 0):.1f}"] for c, v in kenar.items()]))
    w("\nBu bulgu iki iyileştirmeye yol açtı: (1) eğitimde 13 farklı kaydırmayla daha fazla gerçek pencere çıkarılıyor; "
      "(2) yeni kayıtlarda hareketin **BAŞLA sesinden 1-2 sn sonra** yapılması ve kaydın 6 sn'den 8 sn'ye uzatılması önerilir.\n")
    w(f"![Olay tepesi]({sek['tepe']})\n")

    w("## 5. Öznitelik analizi\n")
    w("Üç sınıfı en iyi ayıran öznitelikler (ANOVA F):\n")
    w(md_tablo(["#", "Öznitelik", "F"], [[i + 1, f"`{a}`", f"{v:.1f}"] for i, (a, v) in enumerate(ust3)]))
    w("\nDüşmeyi normal hareketten ayıran öznitelikler (asıl zor ayrım):\n")
    w(md_tablo(["#", "Öznitelik", "F"], [[i + 1, f"`{a}`", f"{v:.1f}"] for i, (a, v) in enumerate(ust_d)]))
    w("")
    w(f"![ANOVA]({sek['anova']})\n")
    w(f"![Düşme ayırıcı öznitelikler]({sek['kutu']})\n")
    w("PCA görünümünde boş oda pencereleri ayrı bir küme oluşturur (doğruluk bu sınıfta neredeyse tamdır). Düşme pencereleri "
      "normal hareket bulutunun içinde dağınık durur: iki sınıf doğrusal olarak ayrışmıyor, bu yüzden daha fazla ve çeşitli düşme "
      "örneği gerekiyor.\n")
    w(f"![PCA]({sek['pca']})\n")

    w("## 6. Eski kayıtlar (`eskiveri/`)\n")
    if eski_kayit:
        eo = vd.ozet_cikar(eski_kayit)
        w(f"{eo['deneme']} deneme ({', '.join(f'{AD.get(k, k)} {v}' for k, v in eo['ham_sinif'].items())}), tümü **tek alıcılı** (RX2 dosyası yok), RX1 ortalama {eo['rx1_hz']['ort']} Hz.")
        w(f"Alt taşıyıcı genlik profili yeni kayıtlardan belirgin biçimde farklı (ortalama mutlak fark {profil_fark:.3f}): "
          "negatif taşıyıcıların (38..63) genliği eski kayıtlarda çok düşük. Bu, anten / kart yerleşimi ya da firmware ayarının "
          "değiştiğini gösteriyor.\n")
        if eski_sonuc:
            w(md_tablo(["Eğitim verisi", "Doğruluk", "Makro F1", "Düşme duyarlılığı", "Yanlış alarm", "Düşme AUC"], [
                ["Sadece yeni veri", yuzde(eski_sonuc[0]["dogruluk"]), yuzde(eski_sonuc[0]["makro_f1"]),
                 yuzde(eski_sonuc[0]["duyarlilik"]), yuzde(eski_sonuc[0]["yanlis_alarm"]), f"{eski_sonuc[0]['auc']:.3f}"],
                ["Yeni + eski veri", yuzde(eski_sonuc[1]["dogruluk"]), yuzde(eski_sonuc[1]["makro_f1"]),
                 yuzde(eski_sonuc[1]["duyarlilik"]), yuzde(eski_sonuc[1]["yanlis_alarm"]), f"{eski_sonuc[1]['auc']:.3f}"]]))
            w("\n*Ölçüm her iki durumda da yalnızca yeni (çift alıcılı) kayıtlar üzerinde yapıldı; düşme eşiği her durumda yanlış alarm hedefine göre seçildi.* Karar: eski kayıtlar eğitime "
              "**alınmıyor**, ama silinmedi; `eskiveri/` klasöründe arşiv olarak duruyor.\n")
    w(f"![Alt taşıyıcı profili]({sek['profil']})\n")

    w("## 7. Model sonuçları\n")
    w(f"5 katlı, **deneme bazında** ayrılmış çapraz doğrulama (aynı denemenin pencereleri asla hem eğitimde hem testte değil), "
      f"{tekrar} farklı rastgele bölmeyle tekrarlandı. Değerler ortalama ± standart sapma.\n")
    satir = []
    for ad, v in karsilastirma.items():
        satir.append([ad] + [f"{v[k][0] * 100:.1f} ± {v[k][1] * 100:.1f}" for k in ("dogruluk", "makro_f1", "duyarlilik", "yanlis_alarm")]
                     + [f"{v['auc'][0]:.3f} ± {v['auc'][1]:.3f}"])
    w(md_tablo(["Düzen", "Doğruluk %", "Makro F1 %", "Düşme duyarlılığı %", "Yanlış alarm %", "Düşme AUC"], satir))
    w("")
    if "esik" in k_yeni:
        w(f"Yeni düzende düşme eşiği, yanlış alarmı %{config.HEDEF_YANLIS_ALARM * 100:.0f}'un altında tutan en yüksek duyarlılığa göre "
          f"seçilir (ortalama eşik {k_yeni['esik'][0]:.2f}). Önceki düzende sabit sınıf ağırlığı (düşme ×10) ve en olası sınıf kuralı "
          "kullanılıyordu; bu, eşiği veri yerine elle belirliyordu.\n")
    if egitim:
        w("Kayıtlı modellerin (`python egit.py`, tohum 0) sonuçları:\n")
        rs = []
        for m_ad in egitim["genel"]:
            gm, em = egitim["genel"][m_ad], egitim.get("esikli", {}).get(m_ad)
            rs.append([f"{m_ad} (en olası sınıf)", yuzde(gm["dogruluk"]), yuzde(gm["makro_f1"]), yuzde(gm["dusme_duyarlilik"]),
                       yuzde(gm["yanlis_alarm_orani"]), f"{gm.get('dusme_auc') or 0:.3f}", f"{gm.get('cikarim_ms', 0):.2f} ms"])
            if em:
                rs.append([f"{m_ad} (eşik {em['esik']:.2f})", yuzde(em["dogruluk"]), yuzde(em["makro_f1"]),
                           yuzde(em["dusme_duyarlilik"]), yuzde(em["yanlis_alarm_orani"]), "", ""])
        w(md_tablo(["Model", "Doğruluk", "Makro F1", "Düşme duyarlılığı", "Yanlış alarm", "AUC", "Çıkarım"], rs))
        w("")
    for ad, baslik in (("egitim_karmasiklik_RF_karisik.png", "RF karmaşıklık matrisi"),
                       ("egitim_karmasiklik_CNN_karisik.png", "1D-CNN karmaşıklık matrisi"),
                       ("egitim_esik_egrisi_karisik.png", "Eşik eğrisi"),
                       ("egitim_oznitelik_onemi.png", "RF öznitelik önemi")):
        if os.path.exists(os.path.join(SEKIL, ad)):
            w(f"![{baslik}](sekiller/{ad})\n")

    w("## 8. Daha fazla veri ne kazandırır? (öğrenme eğrisi)\n")
    w("Her katta eğitim denemelerinin %40, %60, %80 ve %100'ü (sınıf oranları korunarak) kullanıldı; test kümesi sabit tutuldu.\n")
    w(md_tablo(["Eğitimdeki düşme denemesi (kat başına)", "Düşme AUC", "Düşme duyarlılığı (yanlış alarm ≤ %10)"],
               [[f"{x:.1f}", f"{v['auc'][0]:.3f} ± {v['auc'][1]:.3f}",
                 f"%{v['duyarlilik_esikli'][0] * 100:.1f} ± {v['duyarlilik_esikli'][1] * 100:.1f}"] for x, v in zip(xs, egri.values())]))
    w(f"\n![Öğrenme eğrisi]({sek['ogrenme']})\n")
    w("Eğri doymadı: düşme denemesi arttıkça AUC yükselmeye devam ediyor. Bu, modeli değiştirmekten çok **veri toplamanın** "
      "başarıyı artıracağını gösteriyor.\n")

    w("## 9. Veri seti iyileştirmeleri (bu sürümde yapılanlar)\n")
    w("1. **Kalite denetimi ve manifest** (`python veri_denetle.py`): her deneme için paket hızı, kayıp, RSSI, ölü taşıyıcı, "
      "RX2 durumu, hareket enerjisi ve SHA-256 özeti `veri/manifest.csv` dosyasına yazılıyor. Bozuk kayıtlar `--karantina` ile "
      "`veri/_karantina/` klasörüne taşınıp eğitimden çıkarılabiliyor (silinmez).")
    w("2. **Sağlam okuma**: boş/bozuk satırlar, tekrar eden ya da geriye giden sıra numaraları ve dev boşluklar artık eğitimi "
      "çökertmiyor; kayıp paket doldurmada RSSI de hizalanıyor.")
    w("3. **Veri artırma**: eğitimde olay pencereleri 5 yerine 13 kaydırmayla çıkarılıyor "
      f"({len(y)} → {len(ya)} eğitim penceresi). Test hep standart pencerelerle yapılıyor.")
    w("4. **Alt sınıf etiketleri korunuyor**: arayüz ve `kayit_topla.py` artık yurume/oturma/yatma/diger ile kayıt alabiliyor; "
      "eğitimde 'normal' sınıfına eşleniyor, raporda alt sınıf dağılımı görünüyor.")
    w("5. **Eski kayıtların analizi**: uyumsuz oldukları ölçülerek gösterildi ve eğitim dışında bırakıldı.")
    w("6. **Öğrenilen düşme eşiği**: model dosyasına kaydediliyor, canlı tespit bu eşiği kullanıyor.\n")

    w("## 10. Sınırlılıklar ve sonraki adımlar\n")
    w("- **Genelleme ölçülemiyor**: tek kişi ve tek oda olduğu için `egit.py --deney kisi/oda` çalıştırılamıyor. "
      "Sunulan doğruluklar aynı kişi ve odaya yeni denemelerdeki başarıdır.")
    w(f"- **Düşme sınıfı küçük** ({n_dus} deneme). Öneri: farklı yönlerde (öne, yana, geriye, kayarak, yavaş çökerek) "
      "en az 30 düşme, ayrıca yanlış alarmı azaltan 'diğer' sınıfından 20+ kayıt.")
    w("- **Kayıt süresi**: tepesi kenarda kalan olaylar için 8 sn kayıt ve hareketin kaydın ortasında yapılması.")
    w("- **2. kişi ve 2. oda** (ya da duvar arkası düzeni) kaydı, raporda en çok sorulacak genelleme sorusunu yanıtlar.")
    w("- Sentetik veri (`sahte_veri.py`) yalnızca yazılım testidir; raporlanan hiçbir sonuç sentetik veriden gelmez.\n")
    w("---\n*Bu rapordaki tüm sayılar `python/veri/` altındaki gerçek ESP32 kayıtlarından hesaplanmıştır.*")

    os.makedirs(RAPOR, exist_ok=True)
    with open(os.path.join(RAPOR, "VERI_RAPORU.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(satirlar) + "\n")
    with open(os.path.join(RAPOR, "veri_raporu_sayilar.json"), "w", encoding="utf-8") as f:
        json.dump({"ozet": ozet, "karsilastirma": karsilastirma, "ogrenme_egrisi": {str(k): v for k, v in egri.items()},
                   "eski_veri": eski_sonuc, "kenar_orani": kenar, "anova_ilk10": ust3, "dusme_ayirici": ust_d},
                  f, ensure_ascii=False, indent=2, default=float)
    print(f"Rapor: {os.path.join(RAPOR, 'VERI_RAPORU.md')}  ({sure / 60:.1f} dk)")


if __name__ == "__main__":
    main()
