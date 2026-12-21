"""
KAMERASIZ GÖZ - masaüstü uygulama girişi (KamerasizGoz.exe bu dosyadan derlenir)
================================================================================
Çift tıklayınca:
  1. ESP32 alıcı kart(lar)ı otomatik aranır.
  2. Kart bulunamazsa program kapanmaz, DEMO MODU (sahte veri) ile açılır.
  3. Tarayıcıda http://127.0.0.1:8765/ arayüzü açılır.
Komut satırından csi_web.py'nin tüm seçenekleri verilebilir, örn:
    KamerasizGoz.exe --port COM4 --model rf
    KamerasizGoz.exe --sahte
    KamerasizGoz.exe --kamera-pencere   # referans kamerayı pencerede göster
    KamerasizGoz.exe --kamera-yok       # referans kamerayı açma
Ayarlar için exe'nin yanına ayarlar.json konabilir (bkz. config.py).
"""
import os
import sys


def _konsol_hazirla():
    for akis in (sys.stdout, sys.stderr):
        try:
            akis.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
        except (AttributeError, ValueError):
            pass
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.kernel32.SetConsoleOutputCP(65001)
            ctypes.windll.kernel32.SetConsoleTitleW("Kamerasız Göz")
        except Exception:
            pass


def main():
    _konsol_hazirla()
    import config
    import csi_web
    argv = sys.argv[1:]
    kamera_kapali = "--kamera-yok" in argv
    kamera_pencere = "--kamera-pencere" in argv
    argv = [x for x in argv if x not in ("--kamera-yok", "--kamera-pencere")]
    if "--sahte" not in argv and "--demo-yedek" not in argv:
        argv = ["--demo-yedek"] + argv
    print("=" * 64)
    print(f"  KAMERASIZ GÖZ {config.SURUM}  -  Wi-Fi CSI ile düşme ve hareketsizlik tespiti")
    print(f"  Çalışma klasörü: {config.UYGULAMA_KLASORU}")
    print("=" * 64)
    if getattr(config, "REFERANS_KAMERA", False) and not kamera_kapali:
        try:
            import kamera_referans
            http = argv[argv.index("--http") + 1] if "--http" in argv else "8765"
            kamera_referans.arka_planda_baslat(config.REFERANS_KAMERA_NO,
                                               kamera_pencere or config.REFERANS_KAMERA_PENCERE,
                                               f"http://127.0.0.1:{http}")
        except Exception as e:                    # OpenCV yoksa ya da kamera açılmazsa program yine çalışır
            print(f"[KAMERA] Referans kamera başlatılamadı: {e}")
    try:
        csi_web.main(argv)
    except SystemExit as e:
        if e.code not in (0, None):
            print(f"\n{e.code}")
            if getattr(config, "DONDURULMUS", False):
                input("\nKapatmak için ENTER'a bas...")
        raise
    except Exception as e:                        # beklenmeyen hata: pencere hemen kapanmasın
        import traceback
        traceback.print_exc()
        print(f"\nBeklenmeyen hata: {e}")
        if getattr(config, "DONDURULMUS", False):
            input("\nKapatmak için ENTER'a bas...")
        sys.exit(1)


if __name__ == "__main__":
    main()
