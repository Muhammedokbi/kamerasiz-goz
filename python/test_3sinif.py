import numpy as np
from sklearn.metrics import accuracy_score, f1_score, confusion_matrix
from sklearn.model_selection import StratifiedGroupKFold
import config, egit, modeller as md

res = egit.veri_hazirla(config.VERI_KLASORU)
F, Xc, y6, grup = res[0], res[1], res[2], res[3]

# 6 sınıfı 3 ana sınıfa topla: 0=Boş oda, 1=Normal hareket, 2=DÜŞME
i_bos = config.SINIFLAR.index("bos")
i_dus = config.SINIFLAR.index("dusme")
y3 = np.where(y6 == i_bos, 0, np.where(y6 == i_dus, 2, 1))

bolme = list(StratifiedGroupKFold(5, shuffle=True, random_state=0).split(y3, y3, grup))

for ad_m in ["RF"] + (["CNN"] if md.TORCH_VAR else []):
    yg_list, tp_list = [], []
    for tr, te in bolme:
        if ad_m == "RF":
            m = md.rf_yeni().fit(F[tr], y3[tr])
            tp = m.predict(F[te])
        else:
            m = md.cnn_egit(Xc[tr], y3[tr], 3, epok=35)
            tp = md.cnn_olasilik(m, Xc[te]).argmax(1)
        yg_list.append(y3[te]); tp_list.append(tp)
    yg, tp = np.concatenate(yg_list), np.concatenate(tp_list)
    dus, tdus = (yg == 2), (tp == 2)
    print(f"\n=== 3 SINIF ({ad_m}) ===")
    print(f"Doğruluk         : %{accuracy_score(yg, tp)*100:.1f}")
    print(f"Makro F1         : %{f1_score(yg, tp, average='macro')*100:.1f}")
    print(f"Düşme Duyarlılığı: %{tdus[dus].mean()*100:.1f}")
    print(f"Yanlış Alarm     : %{tdus[~dus].mean()*100:.1f}")
    print("Karmaşıklık Matrisi [Boş, Normal, DÜŞME]:")
    print(confusion_matrix(yg, tp, labels=[0, 1, 2]))