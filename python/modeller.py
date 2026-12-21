"""Model tanımları: Random Forest (klasik) ve 1D-CNN (derin öğrenme)."""
import numpy as np

import config
from sklearn.ensemble import RandomForestClassifier

try:
    import torch
    import torch.nn as nn
    TORCH_VAR = True
except ImportError:
    TORCH_VAR = False


def rf_yeni(tohum=0):
    """Random Forest. Sınıf ağırlığı her ağacın kendi önyükleme örneğine göre dengelenir
    (balanced_subsample): azınlık sınıfı (düşme) her ağaçta eşit söz hakkı alır. Karar eşiği
    sabit 0.5 değil, egit.py'nin çapraz doğrulamayla seçtiği düşme eşiğidir (meta['dusme_esigi'])."""
    return RandomForestClassifier(n_estimators=500, min_samples_leaf=2, max_features="sqrt",
                                  class_weight="balanced_subsample", n_jobs=-1, random_state=tohum)


if TORCH_VAR:
    class CNN1D(nn.Module):
        """Aktif alt taşıyıcıları (51) kanal gibi gören küçük 1 boyutlu evrişimli ağ (~60 bin parametre)."""

        def __init__(self, n_sinif, n_kanal=len(config.AKTIF_TASIYICILAR) * 2):
            super().__init__()

            def blok(g, c, k):
                return nn.Sequential(nn.Conv1d(g, c, k, padding=k // 2), nn.BatchNorm1d(c),
                                     nn.ReLU(), nn.MaxPool1d(2))
            self.oz = nn.Sequential(blok(n_kanal, 64, 7), blok(64, 64, 5), blok(64, 96, 3))
            self.bas = nn.Sequential(nn.AdaptiveAvgPool1d(1), nn.Flatten(), nn.Dropout(0.3),
                                     nn.Linear(96, n_sinif))

        def forward(self, x):
            return self.bas(self.oz(x))


def _artir(xb, r):
    """Veri artırma: zaman kaydırma, genlik ölçekleme, gürültü, alt taşıyıcı silme."""
    xb = xb.copy()
    for i in range(len(xb)):
        xb[i] = np.roll(xb[i], r.integers(-8, 9), axis=1)
        xb[i] *= r.uniform(0.8, 1.2)
        xb[i] += r.normal(0, 0.05, xb[i].shape)
        xb[i, r.random(xb.shape[1]) < 0.1] = 0
    return xb


def cnn_egit(X, y, n_sinif, epok=45, tohum=0, sessiz=True):
    torch.manual_seed(tohum)
    r = np.random.default_rng(tohum)
    model = CNN1D(n_sinif, X.shape[1])
    opt = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-3)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, epok)
    # sınıf dengesizliği için ağırlık (düşme azınlık sınıfını kaçırmamak için hafif destek)
    sayim = np.bincount(y, minlength=n_sinif).astype(float)
    w = sayim.sum() / (n_sinif * np.maximum(sayim, 1))
    if "dusme" in config.SINIFLAR:
        di = config.SINIFLAR.index("dusme")
        if di < n_sinif:
            w[di] *= 1.35
    agirlik = torch.tensor(w, dtype=torch.float32)
    kayip_fn = nn.CrossEntropyLoss(weight=agirlik, label_smoothing=0.02)
    for ep in range(epok):
        model.train()
        sira = r.permutation(len(X))
        toplam = 0.0
        for b in range(0, len(X), 64):
            idx = sira[b:b + 64]
            xb = torch.from_numpy(_artir(X[idx], r))
            yb = torch.from_numpy(y[idx]).long()
            opt.zero_grad()
            kayip = kayip_fn(model(xb), yb)
            kayip.backward()
            opt.step()
            toplam += kayip.item() * len(idx)
        sched.step()
        if not sessiz and (ep % 5 == 0 or ep == epok - 1):
            print(f"   epok {ep + 1}/{epok}  kayıp={toplam / len(X):.3f}")
    model.eval()
    return model


def cnn_olasilik(model, X):
    with torch.no_grad():
        return torch.softmax(model(torch.from_numpy(np.asarray(X, dtype=np.float32))), dim=1).numpy()
