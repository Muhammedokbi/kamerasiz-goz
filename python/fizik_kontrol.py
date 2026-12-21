import os, joblib, numpy as np
import config, egit

res = egit.veri_hazirla(config.VERI_KLASORU)
F, y = res[0], res[2]
adlar = joblib.load(os.path.join(config.MODEL_KLASORU, "rf.joblib"))["meta"]["oznitelikler"]

hedefler = ["birlesik_e_maks", "baskin_e_maks", "yardimci_e_maks",
            "baskin_e_yuksek_sure", "baskin_bant_3_6", "baskin_bant_6_10", "birlesik_son1sn_oran"]
idx = [(a, adlar.index(a)) for a in hedefler if a in adlar]

print(f"{'SINIF':10}" + "".join(f"{a[:14]:>16}" for a, _ in idx))
print("-" * (10 + 16 * len(idx)))
for ci, sinif in enumerate(config.SINIFLAR):
    m = F[y == ci]
    print(f"{sinif:10}" + "".join(f"{m[:, j].mean():16.3f}" for _, j in idx))