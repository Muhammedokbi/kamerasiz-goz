"""Sinyal işleme ve dosya okuma birim testleri."""
import glob
import os

import numpy as np
import pytest

import config
import csi_ortak as co

VERI = os.path.join(config.KAYNAK_KLASORU, "veri")


def _satir(sira=1, zus=1000, rssi=-60, g=None):
    g = g if g is not None else list(range(64))
    return "CSI," + ",".join(str(x) for x in [sira, zus, rssi] + list(g))


def test_satir_coz_gecerli():
    c = co.satir_coz(_satir(5, 2000, -55))
    assert c[0] == 5 and c[1] == 2000 and c[2] == -55 and c[3].shape == (64,)


@pytest.mark.parametrize("satir", ["", "CSI,1,2", "XYZ,1,2,3," + ",".join("0" * 64), _satir()[:-3] + "a,b"])
def test_satir_coz_bozuk(satir):
    assert co.satir_coz(satir) is None


def test_satir_coz_rx2_on_eki():
    s = _satir().replace("CSI,", "CSI2,", 1)
    assert co.satir_coz(s) is None
    assert co.satir_coz(s, "CSI2,") is not None


def test_kayip_doldur_bosluk_doldurulur():
    A = np.array([[0.0], [1.0], [4.0]])
    B = co.kayip_doldur(A, [10, 11, 14])
    assert B.shape == (5, 1)
    np.testing.assert_allclose(B[:, 0], [0, 1, 2, 3, 4])


def test_kayip_doldur_tekrar_ve_sifirlanma():
    A = np.arange(4, dtype=float)[:, None]
    assert co.kayip_doldur(A, [1, 2, 2, 3]).shape == (3, 1)        # tekrar atılır
    assert co.kayip_doldur(A, [5, 6, 0, 1]).shape == (4, 1)        # sıfırlanma: dokunulmaz


def test_kayip_doldur_dev_bosluk_uydurulmaz():
    A = np.arange(3, dtype=float)[:, None]
    B = co.kayip_doldur(A, [0, 1, 5000])
    assert len(B) == 3


def test_bozuk_dosya_veri_hatasi(tmp_path):
    yol = tmp_path / "dusme__k__o__000__1.csv"
    yol.write_text("zaman_pc,sira\n1,2\n")
    with pytest.raises(co.VeriHatasi):
        co.deneme_oku(str(yol))
    yol.write_text("")
    with pytest.raises(co.VeriHatasi):
        co.deneme_oku(str(yol))


def test_tum_denemeler_karantina_atlanir(tmp_path):
    satir = ",".join(["1"] * 68)
    for alt in ("oda1", "_karantina"):
        (tmp_path / alt).mkdir()
        (tmp_path / alt / "dusme__k__oda1__000__1.csv").write_text(",".join(co.CSV_BASLIK) + "\n" + satir + "\n")
    bulunan = co.tum_denemeler(str(tmp_path))
    assert len(bulunan) == 1 and os.path.basename(os.path.dirname(bulunan[0]["yol"])) == "oda1"


def test_alt_siniflar_normale_eslenir(tmp_path):
    satir = ",".join(["1"] * 68)
    (tmp_path / "yurume__k__o__000__1.csv").write_text(",".join(co.CSV_BASLIK) + "\n" + satir + "\n")
    m = co.tum_denemeler(str(tmp_path))[0]
    assert m["sinif"] == "normal" and m["ham_sinif"] == "yurume"


def test_oznitelik_boyutlari():
    r = np.random.default_rng(0)
    W1 = 20 + r.normal(0, 1, (300, 51))
    W2 = 20 + r.normal(0, 1, (300, 51))
    f = co.oznitelikler_cift(W1, np.full(300, -60.0), W2, np.full(300, -62.0))
    assert f.shape == (len(co.CIFT_OZNITELIK_ADLARI),) == (54,)
    assert np.isfinite(f).all()
    assert co.cnn_girdisi_cift(W1, W2).shape == (102, 150)
    assert co.oznitelikler_cift(W1, np.full(300, -60.0)).shape == (54,)   # tek alıcı


def test_baskin_hat_yon_bagimsiz():
    """RX1 ve RX2 yer değiştirse de çift hat öznitelikleri aynı olmalı (kör açı çözümü)."""
    r = np.random.default_rng(1)
    W1 = 20 + r.normal(0, 3, (300, 51))
    W2 = 20 + r.normal(0, 0.5, (300, 51))
    R = np.full(300, -60.0)
    a = co.oznitelikler_cift(W1, R, W2, R)
    b = co.oznitelikler_cift(W2, R, W1, R)
    np.testing.assert_allclose(a, b, rtol=1e-5, atol=1e-5)


@pytest.mark.skipif(not glob.glob(os.path.join(VERI, "**", "*.csv"), recursive=True), reason="gerçek veri yok")
def test_gercek_kayit_pencereler():
    m = [d for d in co.tum_denemeler(VERI) if d["sinif"] == "dusme"][0]
    Xf1, r1, Xf2, r2, cift = co.deneme_cift_oku(m["yol"])
    assert Xf1.shape[1] == 51
    p = co.pencereler_cift(Xf1, r1, Xf2, r2, m["ham_sinif"])
    assert len(p) >= 1
    assert all(w[0].shape == (int(config.PENCERE_SN * config.FS), 51) for w in p)
