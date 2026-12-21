"""KAMERASIZ GÖZ - tüm ayarlar tek yerde. Sadece bu dosyayı düzenle."""
import os

# ---------- Donanım / seri port ----------
# "otomatik": CSI gönderen alıcı kart kendiliğinden bulunur (kartları farklı USB girişine
# takınca COM numarası değişse bile çalışır). Elle vermek istersen: "COM4" gibi.
COM_PORT = "otomatik"
COM_PORT_2 = "otomatik"    # 2. alıcı (rx2_alici.ino) takılıysa otomatik bulunur; yoksa tek alıcı çalışır
BAUD = 921600              # rx_alici.ino'daki SERI_HIZ ile aynı olmalı
FS = 100                   # Örnekleme hızı (Hz) - tx_verici.ino'daki PAKET_HZ

# ---------- Alt taşıyıcılar ----------
# ESP32 LLTF tamponunda sıra: 0..31, -32..-1.
# Boş (sıfır) olanlar: 0 (DC), 27..31 ve -32..-27 (koruma bantları) -> indeks 0, 27..37
# DÜZELTME: PDF'teki range(6,32)+range(33,59) sırası yanlıştı; 5 boş taşıyıcı
# veriye karışıyor, 5 dolu taşıyıcı atılıyordu.
# Gerçek kartta ölçüldü: indeks 0 ve 1 sabit (std=0). ESP32 CSI tamponunun ilk 4 baytı
# geçersizdir (ESP-IDF: first_word_invalid). Bu yüzden 1. taşıyıcı da atılır.
AKTIF_TASIYICILAR = list(range(2, 27)) + list(range(38, 64))   # 51 adet

# ---------- Veri seti ----------
VERI_KLASORU = os.path.join(os.path.dirname(__file__), "veri")
MODEL_KLASORU = os.path.join(os.path.dirname(__file__), "modeller")
SONUC_KLASORU = os.path.join(os.path.dirname(__file__), "sonuclar")

# 3 Ana Klinik Sınıf:
#   bos    = Odada kimse yok
#   normal = Günlük düşme-dışı hareketler (yürüme, oturma, yatma, eğilme, ani durma)
#   dusme  = Acil durum (düşme + ardından hareketsizlik)
# Eski 6 sınıflı kayıtlar (yurume, oturma, yatma, diger) eğitimde otomatik 'normal' sınıfına eşlenir.
SINIFLAR = ["bos", "normal", "dusme"]
SINIF_ADLARI = {"bos": "Boş oda", "normal": "Normal hareket", "dusme": "DÜŞME"}
SINIF_ESLEME = {
    "bos": "bos",
    "normal": "normal",
    "dusme": "dusme",
    "yurume": "normal",
    "oturma": "normal",
    "yatma": "normal",
    "diger": "normal",
}

KAYIT_SURESI_SN = 6.0      # Her denemenin uzunluğu
PENCERE_SN = 3.0           # Modelin gördüğü pencere
ADIM_SN = 0.5              # Canlı modda kaç saniyede bir karar verilir

# ---------- Filtreler ----------
HAMPEL_PENCERE = 7         # örnek (her iki yan)
HAMPEL_ESIK = 3.0          # kaç MAD sapma "aykırı" sayılır
ALCAK_GECIREN_HZ = 10.0    # İnsan hareketi < 10 Hz
ALCAK_GECIREN = True       # Butterworth alçak geçiren filtre (hafif). True = açık
AGC_DUZELT = True          # Her paketi kendi ortalama genliğine böl (ESP32 kazanç sıçramalarını siler).
                           # Gerçek kartta boş oda gürültüsünü ~7 kat azalttı. Modeli eğittikten sonra
                           # bunu DEĞİŞTİRME (model hangi ayarla eğitildiyse onunla çalışmalı).
HAMPEL = False             # Hampel aykırı değer filtresi (her adımda tüm tamponda kayan medyan: AĞIR). True = açık
PCA_BILESEN = 0            # Arayüz göstergeleri: insan hareketi taşıyıcılarda ORTAK değişim yaratır,
                           # gürültü taşıyıcıya özeldir. İlk 3 ana bileşen tutulur, gerisi atılır.
                           # (Sahte veride hareket/gürültü oranını ~2.3 kat artırdı.) 0 = kapalı.
KALMAN = False             # Göstergeleri uyarlamalı Kalman filtresiyle izle (titreşimsiz, gecikmesiz)

# ---------- Canlı tespit ----------
DUSME_OLASILIK_ESIGI = 0.65    # Model "düşme" olasılığı bunun üstündeyse aday
DUSME_SONRASI_KONTROL_SN = 4.0 # Düşmeden sonra bu kadar süre hareketsizlik aranır
HAREKET_ESIGI = None           # None = boş oda kalibrasyonundan otomatik hesapla
INAKTIVITE_DK = 30             # Bu kadar dakika hiç hareket/mikro-hareket yoksa uyarı
HAREKETSIZLIK_SN = 1800        # Arayüz: 30 dk (1800 sn) tam hareketsizlikte alarm (oturma/dinlenme sahte alarmını önler)
UYKU_SAATLERI = (23, 7)        # 23:00-07:00 arası uzun hareketsizlik alarmı uyku moduna geçer (düşme 7/24 aktiftir; None=kapalı)
BILDIRIM_BEKLEME_SN = 60       # Aynı uyarıyı tekrar göndermeden önce bekle

# ---------- 3D oda görünümü ve gerçek kart üçgeni ----------
# Gerçek kurulum ölçüleri:
#   RX1 - RX2 arası = 1.0 m  |  TX - RX1 arası = 2.0 m  |  TX - RX2 arası = 2.5 m
# Kosinüs teoreminden birebir koordinatlar (metre cinsinden: x, y, z):
#ODA_BOYUT = (3.8, 3.2, 2.6)          # en (x), boy (y), yükseklik (z)
#VERICI_KONUM = (0.90, 0.68, 0.9)     # karşıdaki TX: RX1'e 2.00 m, RX2'ye 2.50 m
#ALICI_KONUM = (2.80, 1.30, 0.9)      # bilgisayardaki RX1
#ALICI2_KONUM = (2.80, 2.30, 0.9)     # bilgisayardaki RX2 (RX1'den tam 1.00 m uzakta)

#   RX1 - RX2 arası = 1.0 m  |  TX - RX1 arası = 1.5 m  |  TX - RX2 arası = 1.5 m
# İkizkenar üçgen / Pisagor teoreminden koordinatlar (metre cinsinden: x, y, z):
ODA_BOYUT = (3.8, 3.2, 2.6)          # en (x), boy (y), yükseklik (z)
VERICI_KONUM = (1.39, 1.80, 0.9)     # karşıdaki TX: RX1'e ~1.50 m, RX2'ye ~1.50 m (tam değer: 2.80 - √2 ≈ 1.3858)
ALICI_KONUM = (2.80, 1.30, 0.9)      # bilgisayardaki RX1
ALICI2_KONUM = (2.80, 2.30, 0.9)     # bilgisayardaki RX2 (RX1'den tam 1.00 m uzakta)



# ---------- Telegram ----------
# Güvenlik: anahtarı koda yazma; ortam değişkeni olarak ver:
#   Windows (PowerShell):  $env:TG_TOKEN="123:ABC"; $env:TG_CHAT_ID="123456"
#   Linux/Mac:             export TG_TOKEN=123:ABC; export TG_CHAT_ID=123456
TELEGRAM_TOKEN = os.environ.get("TG_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TG_CHAT_ID", "")
