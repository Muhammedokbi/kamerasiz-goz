"""Eğitim yardımcıları ve kayıtlı model testleri."""
import os

import numpy as np
import pytest

import config
import egit


def test_esikli_tahmin():
    P = np.array([[0.7, 0.1, 0.2], [0.1, 0.5, 0.4], [0.05, 0.9, 0.05]])
    tp = egit.esikli_tahmin(P, 0.3)
    assert tp.tolist() == [0, 2, 1]


def test_esik_sec_hedefe_uyar():
    r = np.random.default_rng(0)
    y = np.r_[np.zeros(80, int), np.full(20, 2)]
    P = np.zeros((100, 3))
    P[:, 2] = np.r_[r.uniform(0, 0.5, 80), r.uniform(0.3, 1.0, 20)]
    P[:, 0] = 1 - P[:, 2]
    s, egri = egit.esik_sec(y, P, hedef_fa=0.05)
    assert s["yanlis_alarm"] <= 0.05
    assert s["duyarlilik"] == max(e["duyarlilik"] for e in egri if e["yanlis_alarm"] <= 0.05)


def test_bolmeler_denemeyi_bolmez():
    y = np.repeat([0, 1, 2], 20)
    grup = np.repeat(np.arange(12), 5)
    y = np.repeat(np.array([0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2]), 5)
    for ad, tr, te in egit.bolmeler("karisik", y, grup, None, None):
        assert not set(tr) & set(te)


@pytest.mark.skipif(not os.path.exists(os.path.join(config.MODEL_KLASORU, "rf.joblib")), reason="model yok")
def test_kayitli_rf_modeli():
    from canli_tespit import Siniflandirici
    sf = Siniflandirici("rf")
    assert sf.siniflar == config.SINIFLAR
    assert 0.05 <= sf.dusme_esigi <= 0.95
    r = np.random.default_rng(0)
    P = sf.olasiliklar(20 + r.normal(0, 1, (300, 51)), np.full(300, -60.0),
                       20 + r.normal(0, 1, (300, 51)), np.full(300, -61.0))
    assert P.shape == (3,) and abs(P.sum() - 1) < 1e-6
