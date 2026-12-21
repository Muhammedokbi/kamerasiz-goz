"""Tespit motoru ve web sunucusu duman testleri (donanımsız)."""
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

import numpy as np

import config
from motor import Motor
from sahte_veri import Oda, SahteCSI

KLASOR = config.KAYNAK_KLASORU


def _besle(motor, sinif, sure, gen):
    A, rssi = gen.uret(sinif, sure)
    t0 = time.time()
    motor.ekle([(t0 - sure + i / config.FS, i, i * 10000, int(rssi[i]), A[i].astype(float)) for i in range(len(A))])


def test_motor_kalibrasyon_ve_paket():
    m = Motor(kal_sn=0.2, model="rf", kaydet=False)
    gen = SahteCSI(Oda(1), tohum=0)
    m.kal_bas = time.time() - 30
    _besle(m, "bos", 8, gen)
    p = m.adim()
    for anahtar in ("durum", "baslik", "skor", "seri", "kal", "rx2"):
        assert anahtar in p
    assert m.kal is not None and not m.kal_aktif
    json.dumps(p, default=lambda x: x.item() if hasattr(x, "item") else str(x))


def test_web_sunucusu_uc_noktalar():
    import csi_web
    pay, kayitci = csi_web.Paylasim(), csi_web.Kayitci()
    m = Motor(kal_sn=5, model="rf", kaydet=False)
    sunucu, port = csi_web.sunucu_ac("127.0.0.1", 18765, csi_web.sunucu_yap(pay, kayitci, m))
    threading.Thread(target=sunucu.serve_forever, daemon=True).start()
    try:
        taban = f"http://127.0.0.1:{port}"
        ayar = json.loads(urllib.request.urlopen(taban + "/ayar", timeout=5).read())
        assert ayar["tasiyici"] == 51 and ayar["surum"] == config.SURUM
        assert json.loads(urllib.request.urlopen(taban + "/saglik", timeout=5).read())["ok"]
        assert urllib.request.urlopen(taban + "/", timeout=5).status == 200
        for kotu in ("/../config.py", "/%2e%2e/config.py", "/yok.html"):
            try:
                urllib.request.urlopen(taban + kotu, timeout=5)
                assert False, kotu
            except urllib.error.HTTPError as e:
                assert e.code == 404
        istek = urllib.request.Request(taban + "/kayit", data=b'{"sinif":"uydurma"}', method="POST",
                                       headers={"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(istek, timeout=5)
            assert False
        except urllib.error.HTTPError as e:
            assert e.code == 400
    finally:
        pay.kapaniyor = True
        sunucu.shutdown()
        sunucu.server_close()


def test_kullanici_ayarlari_ortam_degiskeni():
    kod = "import config; print(config.COM_PORT, config.DUSME_OLASILIK_ESIGI, config.UYKU_SAATLERI)"
    env = {**os.environ, "KG_COM_PORT": "COM9", "KG_DUSME_OLASILIK_ESIGI": "0.4", "KG_UYKU_SAATLERI": "[22, 6]"}
    cikti = subprocess.run([sys.executable, "-c", kod], cwd=KLASOR, env=env, capture_output=True, text=True, check=True)
    assert cikti.stdout.split() == ["COM9", "0.4", "(22,", "6)"]


def test_sahte_veri_tum_siniflar():
    gen = SahteCSI(Oda(3), tohum=1)
    for s in ("bos", "normal", "yurume", "oturma", "yatma", "dusme", "diger"):
        A, rssi = gen.uret(s, 1.0)
        assert A.shape == (100, 64) and np.isfinite(A).all()
