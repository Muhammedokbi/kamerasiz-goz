@echo off
rem Kamerasiz Goz - Windows exe derleme (sonuc: dist\KamerasizGoz.exe)
chcp 65001 >nul
cd /d "%~dp0"
set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo .venv yok, olusturuluyor...
  python -m venv .venv || goto hata
  "%PY%" -m pip install -r requirements.txt pyinstaller || goto hata
)
"%PY%" -m pytest -q python\tests || goto hata
"%PY%" -m PyInstaller --noconfirm --clean --distpath dist --workpath build paketleme\KamerasizGoz.spec || goto hata
echo.
echo Tamam: dist\KamerasizGoz.exe
exit /b 0
:hata
echo Derleme basarisiz.
exit /b 1
