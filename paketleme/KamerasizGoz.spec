# -*- mode: python ; coding: utf-8 -*-
# PyInstaller tarifi:  pyinstaller paketleme/KamerasizGoz.spec   (proje kökünden; derle.bat bunu yapar)
# Tek dosya exe: arayüz (web/), Random Forest modeli ve tüm Python kütüphaneleri içinde.
# PyTorch boyutu ~1 GB büyüttüğü için pakete girmez: exe Random Forest ile çalışır.
import os

KOK = os.path.abspath(os.path.join(SPECPATH, ".."))
PY = os.path.join(KOK, "python")

datas = [(os.path.join(PY, "web"), "web")]
if os.path.exists(os.path.join(PY, "modeller", "rf.joblib")):
    datas.append((os.path.join(PY, "modeller", "rf.joblib"), "modeller"))

a = Analysis(
    [os.path.join(PY, "kamerasiz_goz.py")],
    pathex=[PY],
    datas=datas,
    hiddenimports=["canli_tespit", "kamera_referans", "cv2", "sklearn.ensemble._forest", "sklearn.tree._classes",
                   "serial.tools.list_ports", "scipy.signal"],
    excludes=["torch", "torchvision", "matplotlib", "docx", "tkinter", "pytest", "IPython",
              "PIL", "pandas", "notebook", "sympy"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name="KamerasizGoz",
    console=True,
    icon=os.path.join(SPECPATH, "simge.ico"),
    version=os.path.join(SPECPATH, "surum_bilgisi.txt"),
    upx=False,
)
