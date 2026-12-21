"""
REHBERLİ VERİ TOPLAMA
=====================
Her denemeyi geri sayımla kaydeder ve doğru adla veri/ klasörüne yazar:
    <sinif>__<kisi>__<oda>__<tekrar>__<zaman>.csv

    python kayit_topla.py --sinif dusme --kisi ali --oda sinif1 --adet 20
    python kayit_topla.py --sinif bos   --kisi yok --oda sinif1 --adet 20
    python kayit_topla.py --sahte --sinif yurume --kisi test --oda sahte --adet 2   # donanımsız deneme

Sınıflar: bos, yurume, oturma, yatma, dusme, diger
  - bos    : odada kimse yok (sen de dışarı çık!)
  - yurume : verici-alıcı arasında ve çevresinde normal yürü
  - oturma : ayaktan sandalyeye otur
  - yatma  : ayaktan yere/yatağa yavaşça uzan
  - dusme  : ayaktan MİNDERİN üstüne düş (öne, yana, geriye - çeşitlendir), sonra hareketsiz kal
  - diger  : yürüyüp aniden dur, eğilip yerden bir şey al, sandalyeye hızlı çök, çanta bırak
Her denemede hareketi "BAŞLA" sesinden 1-2 sn sonra yap. Kayıt 6 sn sürer.
"""
import argparse
import csv
import os
import sys
import time

import config
import csi_ortak as co


def bip():
    sys.stdout.write("\a"); sys.stdout.flush()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--sinif", required=True, choices=list(config.SINIF_ESLEME),
                   help="alt sınıfla kaydetmek önerilir (yurume, oturma...): eğitimde 'normal' sınıfına bağlanır")
    p.add_argument("--kisi", required=True, help="kişi kodu, örn. ali (gerçek ad yerine kod önerilir)")
    p.add_argument("--oda", required=True, help="oda kodu, örn. sinif1, banyo, duvar_arkasi")
    p.add_argument("--adet", type=int, default=10)
    p.add_argument("--sure", type=float, default=config.KAYIT_SURESI_SN)
    p.add_argument("--ara", type=float, default=4.0, help="denemeler arası bekleme (sn)")
    p.add_argument("--sahte", action="store_true")
    p.add_argument("--port", default=None)
    args = p.parse_args()

    klasor = os.path.join(config.VERI_KLASORU, args.oda)
    os.makedirs(klasor, exist_ok=True)
    mevcut = len([f for f in os.listdir(klasor)
                  if f.startswith(f"{args.sinif}__{args.kisi}__") and not f.endswith(".rx2.csv")])
    kaynak = co.kaynak_ac(args.sahte, args.port)
    kaynak2 = co.ikinci_kaynak_ac(args.sahte, haric_port=getattr(kaynak, "port", None))
    if args.sahte:
        kaynak.senaryo = [(args.sinif, args.sure + args.ara + 3)]

    print(f"\n=== {dict(config.KAYIT_SINIFLARI).get(args.sinif, args.sinif).upper()} | kişi={args.kisi} | oda={args.oda} | "
          f"{args.adet} deneme (bu klasörde zaten {mevcut} var) ===")
    input("Hazır olunca ENTER'a bas...")
    sorunlu = 0
    for i in range(args.adet):
        no = mevcut + i
        for s in (3, 2, 1):
            print(f"  Deneme {i + 1}/{args.adet}: {s}...", end="\r"); time.sleep(1)
        kaynak.oku()                       # bekleyen eski veriyi at
        if kaynak2:
            kaynak2.oku()
        bip(); print(f"  Deneme {i + 1}/{args.adet}: >>> BAŞLA <<<          ")
        satirlar, satirlar2, t0 = [], [], time.time()
        while time.time() - t0 < args.sure:
            for t, sira, zus, rssi, a in kaynak.oku():
                satirlar.append([f"{t:.3f}", sira, zus, rssi] + [int(x) for x in a])
            if hasattr(kaynak, "oku_rx2"):
                for t, sira, zus, rssi, a in kaynak.oku_rx2():
                    satirlar2.append([f"{t:.3f}", sira, zus, rssi] + [int(x) for x in a])
            if kaynak2:
                for t, sira, zus, rssi, a in kaynak2.oku():
                    satirlar2.append([f"{t:.3f}", sira, zus, rssi] + [int(x) for x in a])
        bip()
        hz = len(satirlar) / args.sure
        kayip = 0
        if len(satirlar) > 1:
            kayip = 1 - len(satirlar) / (satirlar[-1][1] - satirlar[0][1] + 1)
        durum = "TAMAM" if hz >= 0.8 * config.FS and kayip < 0.1 else "UYARI: düşük paket hızı!"
        if durum != "TAMAM":
            sorunlu += 1
        kok = f"{args.sinif}__{args.kisi}__{args.oda}__{no:03d}__{int(time.time())}"
        ad = f"{kok}.csv"
        with open(os.path.join(klasor, ad), "w", newline="") as f:
            w = csv.writer(f); w.writerow(co.CSV_BASLIK); w.writerows(satirlar)
        if len(satirlar2) >= 30:
            with open(os.path.join(klasor, f"{kok}.rx2.csv"), "w", newline="") as f2:
                w2 = csv.writer(f2); w2.writerow(co.CSV_BASLIK); w2.writerows(satirlar2)
        print(f"  DUR. RX1:{len(satirlar)} ({hz:.0f} Hz) RX2:{len(satirlar2)} örnek, kayıp %{kayip * 100:.1f} -> {durum}  [{ad}]")
        if i < args.adet - 1:
            print(f"  {args.ara:.0f} sn ara... (yerine dön)")
            time.sleep(args.ara)
    kaynak.kapat()
    if kaynak2:
        kaynak2.kapat()
    print(f"\nBitti. {args.adet} deneme kaydedildi, {sorunlu} sorunlu. Klasör: {klasor}")
    if sorunlu:
        print("Sorunlu denemeleri silip tekrar kaydet (dosya adında deneme numarası var).")


if __name__ == "__main__":
    main()
