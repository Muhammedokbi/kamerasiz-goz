"""KAMERASIZ GÖZ - tüm ayarlar tek yerde. Sadece bu dosyayı düzenle.

Derlenmiş (.exe) sürümde bu dosya değiştirilemez. Bunun yerine exe'nin yanına
"ayarlar.json" dosyası konur; oradaki anahtarlar buradaki değerlerin üzerine yazılır.
Örnek:  {"COM_PORT": "COM4", "COM_PORT_2": "yok", "DUSME_OLASILIK_ESIGI": 0.6}
Ayrıca her ayar "KG_<AYAR_ADI>" ortam değişkeniyle de verilebilir (örn. KG_COM_PORT=COM4).
"""
import json
import os
import sys

SURUM = "1.0.0"

# ---------- Klasörler ----------
# KAYNAK_KLASORU : programla gelen salt okunur dosyalar (web/, modeller/) -> exe içinde paketlenir
# UYGULAMA_KLASORU: yazılabilir dosyalar (veri/, kalibrasyon, olay kayıtları) -> exe'nin yanında
DONDURULMUS = bool(getattr(sys, "frozen", False))
if DONDURULMUS:
    KAYNAK_KLASORU = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    UYGULAMA_KLASORU = os.path.dirname(os.path.abspath(sys.executable))
else:
    KAYNAK_KLASORU = os.path.dirname(os.path.abspath(__file__))
    UYGULAMA_KLASORU = KAYNAK_KLASORU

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
VERI_KLASORU = os.path.join(UYGULAMA_KLASORU, "veri")
SONUC_KLASORU = os.path.join(UYGULAMA_KLASORU, "sonuclar")
WEB_KLASORU = os.path.join(KAYNAK_KLASORU, "web")
# Model: exe'nin yanında "modeller" klasörü varsa (yeniden eğitilmiş) o kullanılır, yoksa paketteki
MODEL_KLASORU = os.path.join(UYGULAMA_KLASORU, "modeller")
if DONDURULMUS and not os.path.isdir(MODEL_KLASORU):
    MODEL_KLASORU = os.path.join(KAYNAK_KLASORU, "modeller")
KALIBRASYON_DOSYA = os.path.join(UYGULAMA_KLASORU, "kalibrasyon.json")
KONUM_DOSYA = os.path.join(UYGULAMA_KLASORU, "konum_parmakizi.json")
OLAY_DOSYA = os.path.join(UYGULAMA_KLASORU, "olaylar_arayuz.csv")
CANLI_OLAY_DOSYA = os.path.join(UYGULAMA_KLASORU, "olaylar.csv")

# 3 Ana Klinik Sınıf:
#   bos    = Odada kimse yok
#   normal = Günlük düşme-dışı hareketler (yürüme, oturma, yatma, eğilme, ani durma)
#   dusme  = Acil durum (düşme + ardından hareketsizlik)
# Eski 6 sınıflı kayıtlar (yurume, oturma, yatma, diger) eğitimde otomatik 'normal' sınıfına eşlenir.
# Yeni kayıtlarda da alt sınıfla (yurume, oturma...) kaydetmek önerilir: bilgi kaybolmaz,
# eğitimde yine 'normal' sınıfına bağlanır, veri raporunda alt sınıf dağılımı görünür.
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
KAYIT_SINIFLARI = [
    ("bos", "Boş oda"), ("yurume", "Yürüme"), ("oturma", "Oturma"), ("yatma", "Yatma"),
    ("diger", "Diğer (zor negatif)"), ("normal", "Normal (karışık)"), ("dusme", "DÜŞME"),
]

KAYIT_SURESI_SN = 6.0      # Her denemenin uzunluğu
PENCERE_SN = 3.0           # Modelin gördüğü pencere
ADIM_SN = 0.5              # Canlı modda kaç saniyede bir karar verilir

# Olay sınıflarında (düşme, oturma, yatma, diğer) pencere, hareket tepesinin etrafına bu kaydırmalarla (sn) yerleştirilir.
# TEST/DEĞERLENDİRME her zaman OLAY_KAYDIRMALARI ile yapılır (önceki sonuçlarla birebir karşılaştırılabilir).
# EĞİTİM ise daha sık kaydırma kullanır: canlı modda pencere her 0.5 sn kaydığı için olay pencerenin
# her yerinde görülebilir. Bu, yeni kayıt uydurmadan gerçek veriden daha çok pencere üretir (veri artırma).
OLAY_KAYDIRMALARI = {"*": (-0.6, -0.3, 0.0, 0.3, 0.6)}
EGITIM_OLAY_KAYDIRMALARI = {"*": (-0.9, -0.75, -0.6, -0.45, -0.3, -0.15, 0.0, 0.15, 0.3, 0.45, 0.6, 0.75, 0.9)}
HEDEF_YANLIS_ALARM = 0.10  # egit.py düşme eşiğini, çapraz doğrulamada yanlış alarm bu oranı aşmayacak şekilde seçer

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

# ---------- Referans kamera (OpenCV, yalnızca Wi-Fi kararını doğrulamak için) ----------
REFERANS_KAMERA = True          # exe açılınca kamera arka planda açılır (kamera yoksa sessizce atlanır)
REFERANS_KAMERA_NO = 0
REFERANS_KAMERA_PENCERE = False # True: kamera görüntüsü ayrı pencerede gösterilir

# ---------- Kullanıcı ayarları (ayarlar.json / KG_* ortam değişkenleri) ----------
_DEGISTIRILEBILIR = {
    "COM_PORT", "COM_PORT_2", "BAUD", "FS", "DUSME_OLASILIK_ESIGI", "DUSME_SONRASI_KONTROL_SN",
    "HAREKET_ESIGI", "INAKTIVITE_DK", "HAREKETSIZLIK_SN", "UYKU_SAATLERI", "BILDIRIM_BEKLEME_SN",
    "ODA_BOYUT", "VERICI_KONUM", "ALICI_KONUM", "ALICI2_KONUM", "TELEGRAM_TOKEN", "TELEGRAM_CHAT_ID",
    "KALMAN", "PCA_BILESEN", "REFERANS_KAMERA", "REFERANS_KAMERA_NO", "REFERANS_KAMERA_PENCERE",
}
AYAR_DOSYA = os.path.join(UYGULAMA_KLASORU, "ayarlar.json")
AYAR_UYARILARI = []
KULLANICI_AYARLARI = set()      # kullanıcının ayarlar.json / KG_* ile açıkça değiştirdiği ayarlar


def _tur_uydur(eski, yeni):
    """Kullanıcı değerini varsayılan değerin türüne çevirir (liste -> demet vb.)."""
    if isinstance(eski, tuple) and isinstance(yeni, list):
        return tuple(yeni)
    if isinstance(eski, bool) and isinstance(yeni, str):
        return yeni.strip().lower() in ("1", "true", "evet", "acik", "açık", "on")
    if isinstance(eski, (int, float)) and not isinstance(eski, bool) and isinstance(yeni, str):
        return type(eski)(float(yeni))
    if eski is None and isinstance(yeni, str):
        try:
            return json.loads(yeni)          # "1.5" -> 1.5, "null" -> None
        except ValueError:
            return yeni
    return yeni


def _kullanici_ayarlarini_uygula():
    g = globals()
    if os.path.exists(AYAR_DOSYA):
        try:
            with open(AYAR_DOSYA, encoding="utf-8-sig") as f:
                veri = json.load(f)
            for k, v in veri.items():
                if k in _DEGISTIRILEBILIR:
                    g[k] = _tur_uydur(g.get(k), v)
                    KULLANICI_AYARLARI.add(k)
                elif not k.startswith("_"):
                    AYAR_UYARILARI.append(f"ayarlar.json: bilinmeyen ayar '{k}' yok sayıldı")
        except (OSError, ValueError) as e:
            AYAR_UYARILARI.append(f"ayarlar.json okunamadı: {e}")
    for k in _DEGISTIRILEBILIR:
        v = os.environ.get(f"KG_{k}")
        if v is not None:
            try:
                g[k] = _tur_uydur(g.get(k), json.loads(v) if v[:1] in ("[", "{") else v)
                KULLANICI_AYARLARI.add(k)
            except (ValueError, TypeError) as e:
                AYAR_UYARILARI.append(f"KG_{k} geçersiz: {e}")


_kullanici_ayarlarini_uygula()
