"""
VERİ SETİ DENETİMİ (kalite kontrol + manifest)
===============================================
veri/ klasöründeki her denemeyi tek tek inceler ve şunları ölçer:
  - örnek sayısı, ESP32 zaman damgasından gerçek paket hızı (Hz), kayıp paket oranı
  - tekrar eden / geriye giden sıra numaraları (kart yeniden başlamış mı?)
  - RSSI ortalaması ve dalgalanması, ölü (hiç değişmeyen) alt taşıyıcılar, doygunluk
  - 2. alıcı (RX2) dosyası var mı, tekrar paketleri ayıklandıktan sonra kaç Hz
  - hareket enerjisi (etiket tutarlılığı: "boş" kayıtta hareket, "düşme" kaydında sessizlik var mı?)
  - SHA-256 özeti (aynı dosyanın iki kez kopyalanmasını yakalar)

Her deneme "iyi", "uyari" ya da "kotu" olarak işaretlenir.
Çıktılar:  veri/manifest.csv   sonuclar/veri_denetimi.json

    python veri_denetle.py                    # sadece rapor
    python veri_denetle.py --karantina        # "kotu" denemeleri veri/_karantina/ klasörüne TAŞIR (silmez)
    python veri_denetle.py --klasor ../eskiveri --cikti-adi eskiveri   # başka bir klasörü denetle
"""
import argparse
import csv
import hashlib
import json
import os
import shutil

import numpy as np

import config
import csi_ortak as co

MIN_HZ = 0.8 * config.FS            # kayit_topla.py ile aynı ölçüt
MAKS_KAYIP = 0.10
RX2_MIN_HZ = 25.0


def _sha256(yol):
    h = hashlib.sha256()
    with open(yol, "rb") as f:
        for parca in iter(lambda: f.read(1 << 16), b""):
            h.update(parca)
    return h.hexdigest()


def hat_olc(yol, rx2=False):
    """Tek bir CSV dosyasının (RX1 ya da RX2) ham kalite ölçüleri."""
    okunan = co.deneme_zamanli_oku(yol)
    if okunan is None:
        return {"gecerli": False}
    t, A, rssi, sira = okunan
    n_ham = len(A)
    # ESP32 mikro saniye damgası: 4. sütun değil, satır içindeki zaman_us. _matris_oku tüm satırı döndürmediği
    # için zamanı yeniden okumak yerine sıra numarasından ve PC zamanından hesaplıyoruz.
    M = co._matris_oku(yol)
    zus = M[:, 2]
    if rx2:
        # 802.11 MAC tekrarlarını ESP32 zamanına göre ayıkla (< 6.5 ms) - motor.py ile aynı kural
        tut = [0]
        for i in range(1, len(zus)):
            if 0 <= zus[i] - zus[tut[-1]] < 6500:
                continue
            tut.append(i)
        tut = np.asarray(tut)
        A, rssi, sira, zus, t = A[tut], rssi[tut], sira[tut], zus[tut], t[tut]
    sure_us = float(zus[-1] - zus[0]) if len(zus) > 1 else 0.0
    sure = sure_us / 1e6 if sure_us > 0 else max(float(t[-1] - t[0]), 1e-3)
    hz = (len(A) - 1) / sure if len(A) > 1 and sure > 0 else 0.0
    fark = np.diff(sira)
    sira_span = float(sira[-1] - sira[0] + 1) if len(sira) > 1 else 1.0
    kayip = 0.0 if rx2 else max(0.0, 1.0 - len(A) / sira_span) if sira_span > 0 else 1.0
    X = A[:, co.AKTIF]
    std_t = X.std(axis=0)
    seviye = X.mean(axis=1)
    agc_sicrama = int((np.abs(np.diff(seviye)) / (seviye[:-1] + 1e-6) > 0.25).sum()) if len(seviye) > 1 else 0
    return {
        "gecerli": True,
        "ornek_ham": int(n_ham),
        "ornek": int(len(A)),
        "sure_sn": round(sure, 3),
        "hz": round(hz, 1),
        "kayip_orani": round(kayip, 4),
        "tekrar_sira": int((fark == 0).sum()) if not rx2 else int(n_ham - len(A)),
        "geri_sira": int((fark < 0).sum()),
        "rssi_ort": round(float(rssi.mean()), 2),
        "rssi_std": round(float(rssi.std()), 3),
        "rssi_min": int(rssi.min()),
        "rssi_maks": int(rssi.max()),
        "genlik_ort": round(float(X.mean()), 2),
        "olu_tasiyici": int((std_t < 1e-9).sum()),
        "doygun_orani": round(float((X >= 127).mean()), 5),
        "agc_sicrama": agc_sicrama,
    }


def deneme_denetle(m):
    yol = m["yol"]
    kayit = {
        "dosya": os.path.basename(yol),
        "klasor": os.path.basename(os.path.dirname(yol)),
        "sinif": m["sinif"], "ham_sinif": m.get("ham_sinif", m["sinif"]),
        "kisi": m["kisi"], "oda": m["oda"], "tekrar": m["tekrar"],
        "boyut_kb": round(os.path.getsize(yol) / 1024, 1),
        "sha256": _sha256(yol),
        "sorunlar": [],
    }
    try:
        r1 = hat_olc(yol)
    except co.VeriHatasi as e:
        r1 = {"gecerli": False, "hata": str(e)}
    kayit["rx1"] = r1
    rx2_yol = yol[:-4] + ".rx2.csv"
    kayit["rx2_var"] = os.path.exists(rx2_yol)
    kayit["rx2"] = hat_olc(rx2_yol, rx2=True) if kayit["rx2_var"] else None

    s = kayit["sorunlar"]
    if not r1.get("gecerli"):
        s.append("RX1 okunamadı")
    else:
        if r1["hz"] < MIN_HZ:
            s.append(f"RX1 düşük paket hızı ({r1['hz']} Hz)")
        if r1["kayip_orani"] > MAKS_KAYIP:
            s.append(f"RX1 kayıp %{r1['kayip_orani'] * 100:.1f}")
        if r1["geri_sira"]:
            s.append("RX1 sıra numarası geriye gitti (kart yeniden başlamış)")
        if r1["sure_sn"] < config.PENCERE_SN:
            s.append(f"RX1 kayıt çok kısa ({r1['sure_sn']} sn)")
        if r1["olu_tasiyici"] > 3:
            s.append(f"{r1['olu_tasiyici']} ölü alt taşıyıcı")
        if r1["doygun_orani"] > 0.01:
            s.append("genlik doygunluğu")
    if not kayit["rx2_var"]:
        s.append("RX2 dosyası yok (tek alıcı)")
    elif not (kayit["rx2"] or {}).get("gecerli"):
        s.append("RX2 okunamadı")
    elif kayit["rx2"]["hz"] < RX2_MIN_HZ:
        s.append(f"RX2 düşük paket hızı ({kayit['rx2']['hz']} Hz)")

    # Hareket enerjisi (filtrelenmiş, çift hat) -> etiket tutarlılığı için
    try:
        Xf1, r1s, Xf2, r2s, cift = co.deneme_cift_oku(yol)
        e = co.hareket_egrisi(Xf1)
        if Xf2 is not None:
            e = np.maximum(e, co.hareket_egrisi(Xf2))
        kayit["enerji_maks"] = round(float(e.max()), 3)
        kayit["enerji_ort"] = round(float(e.mean()), 3)
        n1 = config.FS
        kayit["enerji_son1sn_oran"] = round(float(e[-n1:].mean() / (e.max() + 1e-9)), 3)
        kayit["tepe_sn"] = round(float(np.argmax(e) / config.FS), 2)
        kayit["pencere_sayisi"] = len(co.pencereler_cift(Xf1, r1s, Xf2, r2s, kayit["ham_sinif"]))
    except co.VeriHatasi as e:
        s.append(str(e))
        kayit.update(enerji_maks=None, enerji_ort=None, enerji_son1sn_oran=None, tepe_sn=None, pencere_sayisi=0)

    kritik = [x for x in s if not x.startswith("RX2 dosyası yok") and not x.startswith("RX2 düşük")]
    kayit["kalite"] = "kotu" if kritik else ("uyari" if s else "iyi")
    return kayit


def etiket_tutarliligi(kayitlar):
    """Sınıf içi sağlam z-skoruyla şüpheli etiketleri işaretler (silmez, sadece uyarır)."""
    for sinif in sorted({k["ham_sinif"] for k in kayitlar}):
        grup = [k for k in kayitlar if k["ham_sinif"] == sinif and k.get("enerji_maks") is not None]
        if len(grup) < 4:
            continue
        v = np.log(np.array([k["enerji_maks"] for k in grup]) + 1e-6)
        med = np.median(v)
        mad = 1.4826 * np.median(np.abs(v - med)) + 1e-6
        for k, x in zip(grup, v):
            z = (x - med) / mad
            k["enerji_z"] = round(float(z), 2)
            if abs(z) > 3.5:
                yon = "yüksek" if z > 0 else "düşük"
                k["sorunlar"].append(f"sınıfına göre hareket enerjisi çok {yon} (z={z:.1f}) - etiketi kontrol et")
                if k["kalite"] == "iyi":
                    k["kalite"] = "uyari"


def ozet_cikar(kayitlar):
    def say(anahtar):
        d = {}
        for k in kayitlar:
            d[k[anahtar]] = d.get(k[anahtar], 0) + 1
        return dict(sorted(d.items()))
    hz = [k["rx1"]["hz"] for k in kayitlar if k["rx1"].get("gecerli")]
    kayip = [k["rx1"]["kayip_orani"] for k in kayitlar if k["rx1"].get("gecerli")]
    rx2hz = [k["rx2"]["hz"] for k in kayitlar if k.get("rx2") and k["rx2"].get("gecerli")]
    hash_say = {}
    for k in kayitlar:
        hash_say.setdefault(k["sha256"], []).append(k["dosya"])
    kopyalar = [v for v in hash_say.values() if len(v) > 1]
    return {
        "deneme": len(kayitlar),
        "sinif": say("sinif"), "ham_sinif": say("ham_sinif"), "kisi": say("kisi"), "oda": say("oda"),
        "kalite": say("kalite"),
        "cift_alici_orani": round(float(np.mean([k["rx2_var"] for k in kayitlar])), 3) if kayitlar else 0,
        "rx1_hz": {"ort": round(float(np.mean(hz)), 2), "min": round(float(np.min(hz)), 2),
                   "maks": round(float(np.max(hz)), 2)} if hz else None,
        "rx1_kayip_ort": round(float(np.mean(kayip)), 4) if kayip else None,
        "rx2_hz": {"ort": round(float(np.mean(rx2hz)), 2), "min": round(float(np.min(rx2hz)), 2),
                   "maks": round(float(np.max(rx2hz)), 2)} if rx2hz else None,
        "pencere": int(sum(k.get("pencere_sayisi") or 0 for k in kayitlar)),
        "kopya_dosyalar": kopyalar,
    }


def manifest_yaz(kayitlar, yol):
    alanlar = ["dosya", "klasor", "sinif", "ham_sinif", "kisi", "oda", "tekrar", "kalite", "rx2_var",
               "rx1_hz", "rx1_kayip", "rx1_rssi_ort", "rx1_rssi_std", "rx2_hz", "rx2_rssi_ort",
               "enerji_maks", "enerji_ort", "enerji_son1sn_oran", "tepe_sn", "pencere_sayisi",
               "boyut_kb", "sha256", "sorunlar"]
    with open(yol, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(alanlar)
        for k in kayitlar:
            r1, r2 = k["rx1"], k.get("rx2") or {}
            w.writerow([k["dosya"], k["klasor"], k["sinif"], k["ham_sinif"], k["kisi"], k["oda"], k["tekrar"],
                        k["kalite"], int(k["rx2_var"]), r1.get("hz"), r1.get("kayip_orani"), r1.get("rssi_ort"),
                        r1.get("rssi_std"), r2.get("hz"), r2.get("rssi_ort"), k.get("enerji_maks"),
                        k.get("enerji_ort"), k.get("enerji_son1sn_oran"), k.get("tepe_sn"),
                        k.get("pencere_sayisi"), k["boyut_kb"], k["sha256"], " | ".join(k["sorunlar"])])


def karantinaya_al(kayitlar, klasor):
    hedef = os.path.join(klasor, "_karantina")
    tasinan = 0
    for k in kayitlar:
        if k["kalite"] != "kotu":
            continue
        os.makedirs(hedef, exist_ok=True)
        kaynak = os.path.join(klasor, k["klasor"], k["dosya"]) if k["klasor"] != os.path.basename(klasor) \
            else os.path.join(klasor, k["dosya"])
        for yol in (kaynak, kaynak[:-4] + ".rx2.csv"):
            if os.path.exists(yol):
                shutil.move(yol, os.path.join(hedef, os.path.basename(yol)))
                tasinan += 1
    return tasinan


def denetle(klasor):
    denemeler = co.tum_denemeler(klasor)
    kayitlar = [deneme_denetle(m) for m in denemeler]
    etiket_tutarliligi(kayitlar)
    return kayitlar


def main():
    p = argparse.ArgumentParser(description="Veri seti kalite denetimi")
    p.add_argument("--klasor", default=config.VERI_KLASORU)
    p.add_argument("--karantina", action="store_true", help="'kotu' denemeleri _karantina klasörüne taşı")
    p.add_argument("--cikti-adi", default="veri_denetimi")
    args = p.parse_args()

    kayitlar = denetle(args.klasor)
    if not kayitlar:
        raise SystemExit(f"{args.klasor} içinde deneme bulunamadı.")
    ozet = ozet_cikar(kayitlar)
    os.makedirs(config.SONUC_KLASORU, exist_ok=True)
    manifest = os.path.join(args.klasor, "manifest.csv") if args.cikti_adi == "veri_denetimi" \
        else os.path.join(config.SONUC_KLASORU, f"manifest_{args.cikti_adi}.csv")
    manifest_yaz(kayitlar, manifest)
    with open(os.path.join(config.SONUC_KLASORU, f"{args.cikti_adi}.json"), "w", encoding="utf-8") as f:
        json.dump({"klasor": os.path.relpath(args.klasor, config.UYGULAMA_KLASORU), "ozet": ozet,
                   "denemeler": kayitlar}, f, ensure_ascii=False, indent=1)

    print(f"\n{ozet['deneme']} deneme denetlendi -> kalite: {ozet['kalite']}")
    print(f"Sınıflar: {ozet['ham_sinif']}   Kişi: {ozet['kisi']}   Oda: {ozet['oda']}")
    print(f"RX1 hız: {ozet['rx1_hz']}   Ortalama kayıp: {ozet['rx1_kayip_ort']}   RX2 hız: {ozet['rx2_hz']}")
    print(f"Çift alıcı oranı: {ozet['cift_alici_orani']}   Eğitim penceresi: {ozet['pencere']}")
    if ozet["kopya_dosyalar"]:
        print("UYARI: birebir aynı dosyalar:", ozet["kopya_dosyalar"])
    for k in kayitlar:
        if k["sorunlar"] and k["kalite"] != "iyi":
            print(f"  [{k['kalite']:5}] {k['dosya']}: {'; '.join(k['sorunlar'])}")
    print(f"Manifest: {manifest}")
    if args.karantina:
        n = karantinaya_al(kayitlar, args.klasor)
        print(f"{n} dosya _karantina klasörüne taşındı (eğitime girmez, silinmedi).")


if __name__ == "__main__":
    main()
