import os
from docx import Document
from docx.shared import Cm, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
import config

doc = Document()

# --- TÜBİTAK 2204-A SAYFA DÜZENİ: Her yandan 2.5 cm ---
for sec in doc.sections:
    sec.top_margin = Cm(2.5)
    sec.bottom_margin = Cm(2.5)
    sec.left_margin = Cm(2.5)
    sec.right_margin = Cm(2.5)

# --- VARSAYILAN STİL: Times New Roman, 12 pt, tek satır, iki yana yaslı ---
normal = doc.styles["Normal"]
normal.font.name = "Times New Roman"
normal.font.size = Pt(12)
normal.font.color.rgb = RGBColor(0, 0, 0)
rPr = normal.element.get_or_add_rPr()
rFonts = rPr.find(qn("w:rFonts"))
if rFonts is None:
    rFonts = OxmlElement("w:rFonts")
    rPr.append(rFonts)
for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
    rFonts.set(qn(attr), "Times New Roman")
normal.paragraph_format.line_spacing = 1.0
normal.paragraph_format.space_before = Pt(0)
normal.paragraph_format.space_after = Pt(6)
normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY


def _font(run, boyut=12, kalin=False, italik=False, renk=None):
    run.font.name = "Times New Roman"
    run.font.size = Pt(boyut)
    run.bold = kalin
    run.italic = italik
    run.font.color.rgb = renk or RGBColor(0, 0, 0)
    rPr_ = run._r.get_or_add_rPr()
    rf = rPr_.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rPr_.append(rf)
    for attr in ("w:ascii", "w:hAnsi", "w:cs"):
        rf.set(qn(attr), "Times New Roman")


def baslik1(metin):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(12)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.0
    p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.keep_with_next = True
    _font(p.add_run(metin), 12, kalin=True)
    return p


def baslik2(metin):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(9)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.0
    p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.keep_with_next = True
    _font(p.add_run(metin), 12, kalin=True)
    return p


def paragraf(metin, kalin_on=None):
    p = doc.add_paragraph()
    p.paragraph_format.line_spacing = 1.0
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    if kalin_on:
        _font(p.add_run(kalin_on), 12, kalin=True)
    _font(p.add_run(metin), 12)
    return p


def madde(kalin_on, metin):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.75)
    p.paragraph_format.first_line_indent = Cm(-0.35)
    p.paragraph_format.line_spacing = 1.0
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    _font(p.add_run("•  "), 12, kalin=True)
    if kalin_on:
        _font(p.add_run(kalin_on), 12, kalin=True)
    _font(p.add_run(metin), 12)
    return p


def denklem(metin, no):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.0
    p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _font(p.add_run(f"{metin}      "), 12, italik=True)
    _font(p.add_run(f"(Denklem {no})"), 11, kalin=False)
    return p


def sekil_yeri(no, aciklama):
    t = doc.add_table(rows=1, cols=1)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.style = "Table Grid"
    h = t.cell(0, 0)
    h._tc.get_or_add_tcPr().append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="F2F2F2"/>'))
    p = h.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(14)
    _font(p.add_run(f"[ BURAYA ŞEKİL {no} EKLENECEK ]\n"), 11, kalin=True, renk=RGBColor(80, 80, 80))
    _font(p.add_run(f"Şekil {no}. {aciklama}"), 11, italik=True, renk=RGBColor(60, 60, 60))
    sp = doc.add_paragraph()
    sp.paragraph_format.space_after = Pt(4)


def tablo_ekle(no, baslik, sutunlar, satirlar, boyut=10):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    _font(p.add_run(f"Tablo {no}. "), 12, kalin=True)
    _font(p.add_run(baslik), 12)

    t = doc.add_table(rows=1 + len(satirlar), cols=len(sutunlar))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER

    for j, s in enumerate(sutunlar):
        cell = t.rows[0].cells[j]
        cell._tc.get_or_add_tcPr().append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="D9E2F3"/>'))
        cp = cell.paragraphs[0]
        cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cp.paragraph_format.space_before = Pt(2)
        cp.paragraph_format.space_after = Pt(2)
        cp.paragraph_format.line_spacing = 1.0
        _font(cp.add_run(s), boyut, kalin=True)

    for i, row in enumerate(satirlar, start=1):
        kalin_satir = row[0].startswith("Kamerasız Göz") or row[0].startswith("Toplam")
        for j, val in enumerate(row):
            cell = t.rows[i].cells[j]
            if kalin_satir:
                cell._tc.get_or_add_tcPr().append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="F2F5FA"/>'))
            cp = cell.paragraphs[0]
            cp.alignment = WD_ALIGN_PARAGRAPH.LEFT
            cp.paragraph_format.space_before = Pt(2)
            cp.paragraph_format.space_after = Pt(2)
            cp.paragraph_format.line_spacing = 1.0
            _font(cp.add_run(val), boyut, kalin=kalin_satir)

    sp = doc.add_paragraph()
    sp.paragraph_format.space_after = Pt(4)


# =====================================================================
# 0. KAPAK BİLGİLERİ VE ÜYZ BEYANI
# =====================================================================
paragraf("Yazılım", kalin_on="Proje Ana Alanı\t\t: ")
paragraf("Yapay Zekâ", kalin_on="Proje Tematik Alanı\t: ")
paragraf("Kamerasız Göz: Çift Alıcılı Wi-Fi CSI ve Yapay Zekâyla Düşme ve Hareketsizlik Tespiti",
         kalin_on="Proje Adı (Başlığı)\t: ")

baslik1("Yapay Zekâ Araçları Kullanım Beyanı")
paragraf("Gemini (Flash/Pro, erişim tarihi: Aralık 2026), Claude (Opus/Sonnet, erişim tarihi: Aralık 2026).",
         kalin_on="Kullanılan araçlar: ")
paragraf("Yabancı dildeki (İngilizce) akademik kaynakların özetlenmesi ve çevirisi; ESP32 ve Python yazılım geliştirme aşamalarında hata ayıklama (debugging), kod optimizasyonu ve 3B arayüz görselleştirme desteği; proje raporunun akademik dil ve imla açısından gözden geçirilmesi.",
         kalin_on="Kullanım amacı: ")
paragraf("Giriş bölümünde uluslararası literatürün taranması ve karşılaştırma tablosunun yapılandırılması, Yöntem bölümünde yazılım geliştirme sürecinde yardımcı kodlama ve hata giderme desteği ile rapor metninin dil kontrolü amacıyla sınırlı ölçüde yararlanılmıştır. Fiziksel üçgen kurulumu, donanım testleri, gerçek CSI veri setinin toplanması, modellerin eğitilmesi ve deneysel doğrulama süreçlerinin tamamı proje ekibi tarafından gerçekleştirilmiştir.",
         kalin_on="Kullanım kapsamı: ")
paragraf("ÜYZ araçlarından alınan tüm kod ve metin çıktıları proje ekibi tarafından eleştirel biçimde incelenmiş ve yaklaşık %60'ın üzerinde değişikliğe uğratılmıştır. Gerçek ESP32 donanımı üzerinde yapılan ölçümler sonucunda tespit edilen teknik sorunlar (ESP32 AGC kazanç sıçramaları, ilk bayt geçersizliği nedeniyle aktif 51 alt taşıyıcının belirlenmesi, Arduino Core 3.x uyku modu hatası, RSSI/mesafe ayarları ve ortam izi kalibrasyon eşikleri) bizzat deneysel verilerle düzeltilmiş; literatürde kullanılan tüm akademik makaleler Google Scholar ve IEEE Xplore üzerinden bağımsız olarak doğrulanmıştır.",
         kalin_on="İnsan müdahalesi: ")

# =====================================================================
# 1. ÖZET
# =====================================================================
baslik1("Özet")
paragraf(
    "Bu projenin amacı; kamera, mikrofon veya giyilebilir sensör kullanmadan, yalnızca Wi-Fi Kanal Durum Bilgisi (CSI) "
    "sinyallerini analiz ederek yalnız yaşayan yaşlı bireylerde düşme, düşme sonrası hareketsizlik ve iki boyutlu oda içi "
    "konum tespiti yapan mahremiyet dostu bir sistem geliştirmektir. Tek verici-alıcı hatlarındaki Fresnel kör açısını aşmak "
    "amacıyla üç adet ESP32 mikrodenetleyicisi kullanılarak bir verici, bir aktif alıcı ve bir pasif dinleyici (sniffer) "
    "karttan oluşan üçgen bir algılama mimarisi kurulmuştur. Sistem, sabit 100 Hz hızında 102 aktif alt taşıyıcıdan eşzamanlı "
    "veri toplamaktadır. ESP32 donanımından kaynaklanan otomatik kazanç kontrolü (AGC) sıçramaları paket bazlı normalizasyonla "
    "giderilmiş, yüksek frekanslı gürültüler 4. dereceden 10 Hz Butterworth alçak geçiren filtreyle bastırılmıştır. İki "
    "alıcıdan elde edilen veriler baskın ve yardımcı hat sıralamasıyla 54 özniteliğe dönüştürülerek Random Forest modeliyle, "
    "102 kanallı zaman serisi biçiminde ise 1D-CNN derin öğrenme modeliyle eğitilip deneme bazlı çapraz doğrulamayla "
    "karşılaştırılmıştır. Ayrıca kişinin odadan çıkışı ile düşüp yerde hareketsiz kalmasını ayırmak için boş oda statik "
    "profiline dayanan Ortam İzi kilidi geliştirilmiştir. Gerçek donanım gözlemlerinde AGC normalizasyonunun boş oda "
    "gürültüsünü yaklaşık yedi kat azalttığı, boş oda ile hareketli durumun %100 doğrulukla ayrıldığı, 1D-CNN modelinin "
    "0,40 ms çıkarım hızıyla gerçek zamanlı çalıştığı ve çift alıcı füzyonunun yanlış alarm oranını belirgin biçimde "
    "düşürdüğü gözlemlenmiştir. Elde edilen bulgular, düşük maliyetli ve yerel çalışan çift alıcılı ESP32 mimarisinin "
    "mahremiyet dostu yaşlı bakımında uygulanabilir bir çözüm sunduğunu göstermektedir."
)
paragraf("Wi-Fi CSI, Düşme Tespiti, ESP32, 1D-CNN, Random Forest", kalin_on="Anahtar Kelimeler: ")

# =====================================================================
# 2. AMAÇ
# =====================================================================
baslik1("Amaç")
paragraf(
    "Bu projenin amacı; optik kamera, mikrofon veya vücuda takılan herhangi bir giyilebilir sensör kullanmadan, yalnızca "
    "düşük maliyetli üç adet ESP32 mikrodenetleyicisi arasındaki Wi-Fi Kanal Durum Bilgisi (CSI) yansımalarını analiz ederek "
    "yalnız yaşayan yaşlı bireylerde düşme, düşme sonrası hareketsizlik ve iki boyutlu oda içi konum tespiti yapan, tamamen "
    "yerel çalışan ve mahremiyet dostu bir yapay zekâ sistemi geliştirmektir."
)
paragraf(
    "Mevcut düşme tespit çözümlerinde optik kameralar banyo ve yatak odası gibi düşmelerin en sık yaşandığı alanlarda "
    "mahremiyet nedeniyle kullanılamamakta; ivmeölçer tabanlı giyilebilir cihazlar ise unutulma ve şarj eksikliği yüzünden "
    "süreklilik sağlayamamaktadır. Bu sorunlara alternatif olarak geliştirilen Wi-Fi CSI tabanlı temassız algılama çalışmaları "
    "önceden ele alınmış olmakla birlikte, gerçek ev ortamında güvenilir biçimde uygulanmasını engelleyen dört temel Ar-Ge "
    "eksikliği hâlen çözüm beklemektedir. Bu proje, söz konusu eksiklikleri doğrudan aşağıdaki mühendislik çözümleriyle "
    "gidermeyi hedeflemektedir:"
)
madde("Yüksek Donanım Maliyeti ve Tek Hatlı Fresnel Kör Açısı Sorunu: ",
      "Literatürdeki öncü CSI düşme tespit sistemlerinin çoğu üretimi durmuş pahalı Intel 5300 ağ kartlarına dayanmakta; "
      "düşük maliyetli ESP32 kullanan güncel çalışmalar ise çoğunlukla tek bir verici–alıcı (TX–RX) hattıyla sınırlı kalmaktadır. "
      "Tek hatta paralel veya teğet gerçekleşen düşmelerde yol uzunluğu değişimi zayıf kaldığından algılama kör açıları oluşmaktadır. "
      "Bu projede, ağ trafiğini bozmayan pasif dinleyici (sniffer) ikinci bir ESP32 alıcı (RX2) eklenerek üçgen geometride "
      "102 aktif alt taşıyıcılı çift hat mimarisi kurulmakta; her zaman penceresinde sinyali daha güçlü yakalayan hattı öne alan "
      "baskın/yardımcı hat sıralamalı füzyon ile yön bağımlılığı azaltılmaktadır.")
madde("Odadan Çıkış ile Düşme Sonrası Hareketsizlik Karışıklığı: ",
      "Yalnızca anlık hareket enerjisine (varyansa) bakan sistemler, kişinin banyodan veya odadan hızla çıkmasıyla düşüp yerde "
      "hareketsiz kalmasını birbirine karıştırarak yüksek yanlış alarm üretmektedir. Bu eksiklik, alt taşıyıcıların boş oda "
      "referansından statik genlik sapmasını ölçen Ortam İzi (ΔP) kilidi ve yerde hareketsiz yatan bireyin zamanla arka plan "
      "olarak öğrenilmesini önleyen 180 saniyelik taban zehirlenmesi koruması ile giderilmektedir.")
madde("ESP32 Donanımsal Gürültüleri ve Veri Sızıntısız Doğrulama Eksikliği: ",
      "ESP32 kartlarında paketten pakete değişen otomatik kazanç kontrolü (AGC) sıçramaları, geçersiz ilk baytlar "
      "(first_word_invalid) ve komşu ağ parazitleri CSI kalitesini ciddi ölçüde düşürmektedir. Proje kapsamında sabit 802.11n "
      "MCS0 HT20 modülasyonu, MAC adres filtrelemesi, paket bazlı AGC normalizasyonu ve 4. dereceden 10 Hz sıfır fazlı "
      "Butterworth filtrelemeden oluşan temiz bir ön işleme hattı geliştirilmekte; modeller aynı denemeden gelen pencereleri "
      "asla eğitim ve teste karıştırmayan deneme bazlı çapraz doğrulama (StratifiedGroupKFold) ile dürüst biçimde değerlendirilmektedir.")
madde("Gerçek Zamanlı Hafif Yapay Zekâ ve Çok Amaçlı Kullanım: ",
      "Ağır derin öğrenme ağları yüksek hesaplama maliyeti gerektirirken, bu projede aynı 3 kartlı ekonomik (~900 TL) donanım "
      "üzerinde 54 öznitelikli Random Forest ile milisaniye altında (<1 ms) çıkarım yapan 102 kanallı hafif 1D-CNN mimarisi "
      "karşılaştırılmakta; ek donanım gerektirmeden bistatik saçılma ve 102 boyutlu CSI parmak izi ile iki boyutlu oda içi "
      "konum kestirimi ve acil durumda Telegram uyarısı sunulmaktadır.")

# =====================================================================
# 3. GİRİŞ
# =====================================================================
baslik1("Giriş")
paragraf(
    "Dünya Sağlık Örgütü (WHO, 2021) verilerine göre düşmeler, kazara meydana gelen yaralanma ölümlerinin dünya çapındaki "
    "ikinci en büyük nedenidir; her yıl yaklaşık 684.000 ölümcül düşme gerçekleşmekte ve en yüksek ölüm oranı 60 yaş ve üzeri "
    "bireylerde görülmektedir. Yalnız yaşayan yaşlı bireylerde düşme sonrasında yerden kalkamama (long-lie) durumu müdahale "
    "süresini uzatarak hayati riski artırmaktadır. Bu sorunu çözmek amacıyla geliştirilen optik kamera sistemleri banyo ve "
    "yatak odası gibi özel alanlarda ağır mahremiyet ihlaline yol açmakta; akıllı saat ve bileklik gibi giyilebilir cihazlar "
    "ise unutulma, şarj eksikliği veya banyo sırasında çıkarılma nedenleriyle pratik kullanımda süreklilik sağlayamamaktadır."
)
paragraf(
    "Son on yılda kablosuz ağların yalnızca veri iletişimi için değil, ortam içi insan hareketlerini temassız algılamak "
    "(Wi-Fi Sensing) için de kullanılabileceği bilimsel olarak ortaya konulmuştur (Ma, Zhou & Wang, 2019). OFDM (Dikgen "
    "Frekans Bölmeli Çoklama) tabanlı Wi-Fi sinyallerinde alıcı tarafından ölçülen Kanal Durum Bilgisi (CSI), radyo dalgalarının "
    "duvarlardan, mobilyalardan ve insan vücudundan yansıyarak alıcıya ulaşmasıyla oluşan çoklu yol (multipath) etkisini her "
    "bir alt taşıyıcı frekansında (fₖ) yakalar. Zamanla değişen bu kanal frekans yanıtı aşağıdaki fiziksel modelle ifade edilir (Ma vd., 2019):"
)
denklem("H(fₖ, t) = H_statik(fₖ) + ∑ₗ aₗ(t) · exp(−j · 2π · fₖ · dₗ(t) / c)", 1)
paragraf(
    "Burada H_statik(fₖ) odadaki sabit nesnelerden (duvar, zemin, mobilya) gelen durağan yansımaları; l dinamik insan yansıma "
    "yollarını; aₗ(t) yansıma genliğini; dₗ(t) sinyal yolunun uzunluğunu; c ışık hızını ve fₖ ise k. alt taşıyıcı frekansını "
    "temsil etmektedir. İnsan vücudu yüksek su içeriği nedeniyle 2,4 GHz bandındaki dalgaları soğurup yansıttığından, yürüme, "
    "oturma veya ani düşme gibi hareketler dₗ(t) ve aₗ(t) bileşenlerini değiştirerek her aktiviteye özgü zamansal ve spektral bir imza oluşturur."
)
paragraf(
    "Literatürdeki öncü çalışmalardan WiFall (Wang, Wu & Ni, 2017) ve gerçek zamanlı yaklaşım sunan RT-Fall (Wang vd., 2017), "
    "CSI sinyallerindeki zaman-frekans değişimlerini kullanarak temassız düşme tespitinin mümkün olduğunu kanıtlamıştır. CARM "
    "çalışmasında (Wang vd., 2015), alt taşıyıcılar arasındaki ortak değişimin Temel Bileşen Analizi (PCA) ile gürültüden "
    "arındırılarak insan hareket hızıyla doğrudan ilişkilendirilebileceği gösterilmiştir. FallDeFi (Palipana vd., 2018) ortam "
    "değişimlerine dayanıklı zaman-frekans özniteliklerinin farklı oda genellemesindeki önemini ortaya koymuş; Yousefi vd. (2017) "
    "ise klasik makine öğrenmesi (Random Forest) ile derin öğrenme mimarilerinin CSI tabanlı davranış tanımadaki güçlü ve zayıf yönlerini karşılaştırmıştır."
)
paragraf(
    "Güncel araştırmalarla birlikte Wi-Fi algılama teknolojisi akademik bir deney olmaktan çıkarak uluslararası standartlaşma "
    "aşamasına geçmiştir. IEEE tarafından geliştirilen 802.11bf (WLAN Sensing) standardı, yeni nesil Wi-Fi cihazlarının "
    "doğrudan hareket ve düşme algılamayı desteklemesini hedeflemektedir (Chen, Song vd., 2023). SenseFi çalışması (Yang vd., 2023) "
    "farklı derin öğrenme modellerinin (1D-CNN, LSTM, Transformer) CSI verilerindeki başarımını standart kıyaslamalarla "
    "değerlendirmiş; Chen, Zhou ve Lin (2023) ise eğitilen modellerin farklı odalara ve yeni bireylere genellenmesi "
    "(cross-domain sensing) probleminin alandaki en kritik açık noktalardan biri olduğunu vurgulamıştır. Donanım tarafında ise "
    "üretimi durmuş pahalı Intel 5300 ağ kartları yerine düşük maliyetli ESP32 mikrodenetleyicileriyle uçta algılama yapan "
    "çalışmalar öne çıkmıştır (Hernandez & Bulut, 2020; Hernandez & Bulut, 2023; Strohmayer & Kampel, 2023; Espressif Systems)."
)
paragraf(
    "2026 yılı itibarıyla yayımlanan en güncel çalışmalar bu alanı farklı boyutlarda ileri taşımıştır: Vejju ve Rao (2026) "
    "çift ESP32 alıcısı üzerinde CNN-LSTM kullanarak insan varlığı tespitini incelemiş; Stenbom (2026) çevresel Wi-Fi "
    "paraziti altında Random Forest algoritmasıyla düşme tespitinin dayanıklılığını araştırmış; Sharma, Simha ve Agarwal (2026) "
    "Wi-Fi sinyallerinden düşme tespiti için derin bir Adaptive Residual Dense Network mimarisi önermiş; Omni-Sense çalışması "
    "([Yazar, Yıl]) ise yerel CSI işleme yaklaşımıyla yaşlı hastaların mahremiyetini koruyarak aktivite izleme ve düşme "
    "tespitini ele almıştır. Ancak bu çalışmalar incelendiğinde; çift ESP32 alıcının pasif dinleyici (sniffer) mimarisiyle "
    "yönden bağımsız düşme tespitine uygulanması, odadan çıkış ile düşme sonrası hareketsizliğin statik profil kilidiyle "
    "ayrılması ve hafif 1D-CNN/RF kıyaslamasının 2B konum kestirimiyle birleştirilmesi konularının hâlen bütüncül olarak "
    "çözülmediği görülmektedir (Tablo 1)."
)

tablo_ekle(
    1,
    "Literatürdeki Mevcut Çalışmalar ile Önerilen Sistemin Karşılaştırılması",
    ["Çalışma", "Donanım / Mimari", "Temel Görev", "Yöntem / Model", "Çıkış–Düşme Kilidi", "2B Konum", "Maliyet"],
    [
        ["WiFall / RT-Fall (Wang vd., 2017)", "Intel 5300 NIC + PC", "Düşme Tespiti", "SVM / RF", "Yok", "Yok", "Yüksek"],
        ["FallDeFi (Palipana vd., 2018)", "Intel 5300 NIC + PC", "Ortam Bağımsız Düşme", "STFT + RF", "Yok", "Yok", "Yüksek"],
        ["Strohmayer & Kampel (2023)", "Tek ESP32 Hattı", "Duvar Arkası Aktivite", "Derin Öğrenme", "Yok", "Yok", "Düşük"],
        ["Vejju & Rao (2026)", "Çift ESP32 Alıcı", "İnsan Varlığı Tespiti", "CNN-LSTM", "Yok", "Yok", "Düşük"],
        ["Stenbom (2026)", "Wi-Fi CSI (Parazitli)", "Düşme Tespiti", "Random Forest", "Yok", "Yok", "Düşük-Orta"],
        ["Sharma vd. (2026)", "Wi-Fi CSI", "Düşme Tespiti", "Adaptive Res. DenseNet", "Yok", "Yok", "Orta-Yüksek"],
        ["Omni-Sense ([Yazar, Yıl])", "Yerel Wi-Fi CSI", "Yaşlı Aktivite & Düşme", "Yerel CSI İşleme", "Belirtilmemiş", "Yok", "Düşük"],
        ["Kamerasız Göz (Bu Proje)", "1×TX + 2×RX ESP32 (Pasif Sniffer, 102 Kanal)", "Düşme + Hareketsizlik + 2B Konum",
         "RF (54 Öz.) + 1D-CNN + Ortam İzi", "Var (Statik Profil)", "Var (Bistatik + Parmak İzi)", "Çok Düşük (~900 TL)"],
    ],
    boyut=9
)

sekil_yeri(1, "Üç ESP32 düğümü (TX, RX1, RX2) arasında oluşturulan çift hatlı Fresnel algılama bölgesi (3B web arayüzünden).")

# =====================================================================
# 4. YÖNTEM
# =====================================================================
baslik1("Yöntem")
paragraf(
    "Bu çalışmada nicel deneysel araştırma ve mühendislik tasarım yaklaşımı birlikte kullanılmıştır. Sistem; (1) Üç ESP32 "
    "düğümlü kablosuz algılama donanımı, (2) Gerçek zamanlı sinyal ön işleme (DSP) hattı, (3) Kontrollü çok sınıflı veri "
    "toplama protokolü, (4) Çift hat füzyonlu yapay zekâ modelleri (Random Forest ve 1D-CNN), (5) Hibrit durum makinesi ile "
    "2B konum kestirimi ve (6) Veri sızıntısız doğrulama yöntemlerinden oluşmaktadır."
)

sekil_yeri(2, "Kamerasız Göz sistem mimarisi ve uçtan uca veri akış diyagramı (mermaid.live üzerinden dışa aktarılacak).")

baslik2("4.1. Deney ve Gözlem Düzeneği (Üçlü ESP32 Algılama Mimarisi)")
paragraf(
    "Tek verici–alıcı (TX–RX) hatlarında kişinin sinyal eksenine paralel düştüğü açılarda oluşan Fresnel kör açısı sorununu "
    "aşmak amacıyla 1 Verici (TX) ve 2 Alıcı (RX1 ve RX2) olmak üzere üçgen geometrili bir algılama düzeneği kurulmuştur:"
)
madde("Verici (TX – ESP32 #1): ",
      "Komşu ağ trafiğinden etkilenmemek için Kanal 6 üzerinde izole bir erişim noktası (CSI_GUARD_AP) oluşturmaktadır. "
      "Sabit 20 MHz bant genişliği (WIFI_BW_HT20), sabit 802.11n MCS0 OFDM modülasyonu (WIFI_PHY_RATE_MCS0_LGI) ve maksimum "
      "çıkış gücü (19,5 dBm) ile güç tasarrufu kapalı (WiFi.setSleep(false)) biçimde, micros() donanım zamanlayıcısı kullanarak "
      "alıcıya tam 100 Hz (10 ms aralıklarla) UDP paketleri göndermektedir.")
madde("1. Alıcı (RX1 – ESP32 #2): ",
      "TX ağına sabit IP ile aktif istemci olarak bağlanmakta, bağlantı sonrasında modem uyku modunu kapatmakta (WIFI_PS_NONE) "
      "ve yalnızca TX MAC adresinden gelen paketlerin 64 alt taşıyıcılı LLTF (Legacy Long Training Field) CSI verilerini kabul "
      "ederek komşu modem parazitlerini elemektedir. Paket kaybını önlemek için Wi-Fi kesme fonksiyonu (callback) ile seri port "
      "aktarımı 64 elemanlı FreeRTOS kuyruğu üzerinden ayrıştırılmış ve veriler 921600 baud hızında USB ile bilgisayara aktarılmıştır.")
madde("2. Alıcı (RX2 – ESP32 #3): ",
      "Vericinin tek istemci sınırını ve ağ zamanlamasını bozmamak amacıyla pasif dinleyici (promiscuous sniffer) modunda "
      "(WIFI_PROMIS_FILTER_MASK_DATA) çalıştırılmıştır. TX tarafından gönderilen aynı 100 Hz OFDM paketlerini ikinci bir "
      "fiziksel açıdan eşzamanlı olarak dinleyerek ikinci bir 51 alt taşıyıcılı CSI akışı (CSI2) üretmektedir.")
paragraf(
    "Kartlar, insan gövdesinin orta hizasına denk gelecek biçimde yerden 0,90 m yüksekliğe, PCB antenleri metal yüzeylerden "
    "uzak ve birbirine paralel (dik) duracak şekilde üçgen düzende yerleştirilmiştir ([Nihai TX–RX1, TX–RX2 ve RX1–RX2 "
    "mesafelerini metre cinsinden buraya yazınız]). Deney düzeneğinde kullanılan donanım bileşenleri Tablo 2'de verilmiştir."
)

tablo_ekle(
    2,
    "Deney Düzeneğinde Kullanılan Donanım Bileşenleri ve Maliyet Analizi",
    ["Bileşen", "Adet", "Görevi / Teknik Özellik", "Yaklaşık Maliyet"],
    [
        ["ESP32-WROOM-32 DevKit", "3", "1× Verici (TX), 1× Aktif Alıcı (RX1), 1× Pasif Sniffer (RX2)", "~660 TL"],
        ["5V Güç Kaynağı / Powerbank ve USB Kablo", "3", "TX için taşınabilir besleme, RX1/RX2 için 921600 baud veri aktarımı", "~150 TL"],
        ["Sabitleyici Stant / 3B Kutu", "3", "Kartları yerden 90 cm yükseklikte sabit ve dik tutma", "~100 TL"],
        ["İşlemci Bilgisayar (Python 3.12)", "1", "Sinyal işleme, model eğitimi, 3B web arayüzü ve Telegram bildirimi", "Mevcut"],
        ["Toplam Prototip Donanım Maliyeti", "—", "Kamera ve giyilebilir sensör gerektirmeyen tam sistem", "~910 TL"],
    ],
    boyut=10
)

sekil_yeri(3, "Deney odasındaki 3 ESP32 düğümünün üçgen yerleşimi ve kalın jimnastik minderi (gerçek fotoğraf).")

baslik2("4.2. Sinyal Ön İşleme (DSP) ve Matematiksel Modelleme")
paragraf(
    "ESP32'nin 128 baytlık ham LLTF CSI tamponunda her alt taşıyıcı 1 bayt sanal (Iₖ) ve 1 bayt gerçek (Qₖ) işaretli "
    "tamsayıdan oluşmaktadır. Gerçek donanım ölçümlerinde tamponun ilk 4 baytının geçersiz olduğu (first_word_invalid, "
    "indeks 0 ve 1) ve 27..37 aralığındaki koruma bantlarının sıfır ürettiği tespit edildiğinden, her alıcıdan yalnızca "
    "gerçek sinyal taşıyan 51 aktif alt taşıyıcı (k ∈ {2..26} ∪ {38..63}), iki alıcıdan toplam 102 aktif kanal kullanılmıştır."
)
madde("CSI Genlik Hesabı: ",
      "ESP32'de taşıyıcı frekans kayması (CFO) kaynaklı faz gürültüsünden kaçınmak amacıyla her alt taşıyıcıda genlik büyüklüğü hesaplanmıştır:")
denklem("Aₖ(t) = √( Iₖ(t)² + Qₖ(t)² )", 2)
madde("Kayıp Paket ve Tekrar Ayıklama: ",
      "Sıra numaralarından tespit edilen eksik paketler doğrusal ara değerleme (interpolasyon) ile doldurulmuş; RX2 pasif "
      "dinleyicide Wi-Fi MAC katmanı yeniden iletimlerinden kaynaklanan 6,5 ms'den kısa aralıklı tekrar paketleri filtrelenmiştir.")
madde("Paket Bazlı AGC Normalizasyonu: ",
      "ESP32'nin dahili Otomatik Kazanç Kontrolü (AGC) mekanizması paketten pakete ani genlik sıçramalarına yol açmaktadır. "
      "Bu donanımsal bozulmayı silmek için her paket kendi 51 alt taşıyıcı ortalamasına bölünerek ölçeklenmiştir:")
denklem("X̃(t, k) = [ Aₖ(t) / ( (1/51) · ∑ⱼ Aⱼ(t) ) ] · Ā", 3)
paragraf(
    "Gerçek kart ölçümlerinde bu normalizasyonun boş oda arka plan gürültüsünü yaklaşık 7 kat azalttığı gözlemlenmiştir. "
    "Ardından insan vücut hareketlerinin baskın frekans bandı olan 0,5–10 Hz dışındaki yüksek frekanslı termal ve elektronik "
    "gürültüleri bastırmak için 4. dereceden 10 Hz kesim frekanslı sıfır fazlı (sosfiltfilt) Butterworth alçak geçiren filtre uygulanmıştır."
)

_s4_yol = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sonuclar", "sekil4_filtre_karsilastirma.png")
if os.path.isfile(_s4_yol):
    _p4 = doc.add_paragraph()
    _p4.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _p4.paragraph_format.space_before = Pt(6)
    _p4.paragraph_format.space_after = Pt(2)
    _p4.paragraph_format.keep_with_next = True
    _p4.add_run().add_picture(_s4_yol, width=Cm(14.0))
    _pc4 = doc.add_paragraph()
    _pc4.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _pc4.paragraph_format.space_after = Pt(6)
    _font(_pc4.add_run("Şekil 4. "), 11, kalin=True)
    _font(_pc4.add_run("Gerçek ESP32 ham CSI sinyali ile AGC normalizasyonu + 10 Hz Butterworth filtre sonrası sinyal karşılaştırması."), 11, italik=True)
else:
    sekil_yeri(4, "Gerçek ESP32 ham CSI sinyali ile AGC normalizasyonu + 10 Hz Butterworth filtre sonrası sinyal karşılaştırması.")



baslik2("4.3. Veri Toplama Araçları, Veri Seti Tasarımı ve Etik/Güvenlik Protokolü")
paragraf(
    "Veri toplama süreci, Python ile geliştirilen rehberli kayıt aracı (kayit_topla.py ve web tabanlı Veri Topla modülü) "
    "kullanılarak gerçekleştirilmiştir. Her deneme 6,0 saniye (~600 paket/hat) sürmekte; RX1 (.csv) ve RX2 (.rx2.csv) verileri "
    "zaman damgası, paket sıra numarası, RSSI ve 64 alt taşıyıcı genliğiyle eşzamanlı olarak <sinif>__<kisi>__<oda>__<tekrar>.csv "
    "formatında otomatik kaydedilmektedir. Veri setindeki sınıflar ve 3 sınıflı hedef indirgemesi Tablo 3'te sunulmuştur."
)

tablo_ekle(
    3,
    "Veri Seti 3 Sınıflı Hedef Yapısı ve Kapsanan Aktivite Protokolü",
    ["Hedef Sınıf (3 Sınıf)", "Kapsanan Alt Hareketler (Pilot 6 Sınıf)", "Deneysel Uygulama Protokolü"],
    [
        ["bos (Boş Oda)", "bos",
         "Algılama bölgesinde ve odada hiçbir birey bulunmaması (boş oda referansı)"],
        ["normal (Normal Hareket)", "yurume, oturma, yatma, diger (zor negatifler)",
         "Verici–alıcı üçgeninde yürüme, sandalyeye oturma, yere/yatağa yavaşça uzanma, yürüyüp aniden durma, eğilip nesne alma ve odadan çıkma"],
        ["dusme (DÜŞME)", "dusme (Hedef)",
         "Ayakta konumdan öne, yana ve geriye doğru kalın jimnastik minderine düşüp ardından hareketsiz kalma"],
    ],
    boyut=10
)

paragraf(
    "Etik ve Güvenlik Önlemleri: Çalışmada dışarıdan herhangi bir insan denek, hasta veya yaşlı katılımcı kullanılmamış; "
    "hiçbir anket, ölçek, kamera veya ses kaydı alınmamıştır. Sistemin donanım kalibrasyonu ve model doğrulama kayıtları, "
    "kalın jimnastik minderi üzerinde danışman öğretmen gözetiminde yalnızca proje ekibi üyeleri tarafından prototip "
    "performans testi kapsamında gerçekleştirilmiştir. Tüm katılımcılardan (18 yaş altı için velilerinden) Aydınlatılmış "
    "Onam Formu alınmış, veri dosyalarında gerçek adlar yerine anonim kişi kodları (kisi1, kisi2) kullanılmıştır. Sistem "
    "kamera ve mikrofon içermediğinden hiçbir görsel veya işitsel kişisel veri kaydedilmemektedir. ESP32 kartları "
    "uluslararası 2,4 GHz ISM bandı yasal sınırları (<20 dBm / 100 mW) içinde çalışmakta olup standart bir ev Wi-Fi "
    "modeminden daha fazla elektromanyetik alan oluşturmamaktadır."
)

baslik2("4.4. Pencereleme, Çift Hat Füzyonu ve Yapay Zekâ Modelleri")
paragraf(
    "Her 6 saniyelik denemeden olayın tepe hareket noktası merkez alınarak sabit uzunluklu (3,0 sn) pencereler "
    "çıkarılmıştır. Yön bağımsızlığı sağlamak amacıyla her pencerede RX1 ve RX2 hareket enerjileri hesaplanmış; hareketi "
    "daha güçlü yakalayan alıcı otomatik olarak Baskın Hat, diğeri ise Yardımcı Hat olarak sıralanmıştır. Böylece bir hatta "
    "paralel (kör açıda) gerçekleşen düşme diğer hat tarafından Baskın Hat olarak öne çıkarılmaktadır. Random Forest için "
    "çıkarılan 54 öznitelik Tablo 4'te, 1D-CNN mimarisi Tablo 5'te verilmiştir."
)

tablo_ekle(
    4,
    "Random Forest Modeli İçin Çıkarılan 54 Çift Hat Özniteliği",
    ["Öznitelik Grubu", "Adet", "Hesaplanan Matematiksel Özellikler"],
    [
        ["Baskın Hat İstatistiksel & PCA", "9", "Alt taşıyıcı std (ort, maks, medyan), 1. Temel Bileşen (PC1) std, aralık, maks fark, çarpıklık, basıklık, açıklanan varyans"],
        ["Baskın Hat Spektral (FFT)", "6", "0,3–1 Hz, 1–3 Hz, 3–6 Hz, 6–10 Hz normalize bant enerjileri, baskın frekans, spektral entropi"],
        ["Baskın Hat Zamansal & RSSI", "9", "Hareket eğrisi maks/ort/tepe konumu, ilk ve son 1 sn oranı, yüksek enerji süresi, seviye değişimi, taşıyıcı korelasyonu, rssi_std"],
        ["Yardımcı Hat (2. Alıcı)", "24", "Aynı 24 istatistiksel, spektral ve zamansal özniteliğin 2. hat üzerinden hesabı"],
        ["Çapraz Hat Füzyon Öznitelikleri", "6", "cift_hat_aktif, hat_enerji_orani, birlesik_e_maks, birlesik_son1sn_oran, hat_pc1_korelasyon, rssi_std_maks"],
        ["Toplam", "54", "Yönden bağımsız birleşik öznitelik vektörü"],
    ],
    boyut=10
)

paragraf(
    "Aynı veri seti üzerinde iki farklı yapay zekâ paradigması karşılaştırılmıştır: (1) Klasik Makine Öğrenmesi olarak "
    "400 karar ağaçlı, min_samples_leaf=5 ve dengesiz düşme sınıfı için maliyet duyarlı ağırlıklandırmayla eğitilen Random "
    "Forest modeli; (2) Derin Öğrenme olarak 102 kanallı (51 Baskın + 51 Yardımcı) normalize zaman serisini doğrudan işleyen "
    "hafif 1D-CNN (PyTorch) mimarisi. 1D-CNN eğitiminde aşırı öğrenmeyi önlemek için zaman kaydırma, genlik ölçekleme, Gauss "
    "gürültüsü ve %10 rastgele alt taşıyıcı maskeleme veri artırması; AdamW optimizasyonu (lr=2e-3), CosineAnnealingLR "
    "zamanlayıcısı (45 epok) ve düşme destekli ağırlıklı CrossEntropyLoss (label_smoothing=0,02) kullanılmıştır."
)

tablo_ekle(
    5,
    "Geliştirilen Hafif 1D-CNN Derin Öğrenme Mimarisi",
    ["Katman", "İşlem / Parametre", "Çıkış Boyutu"],
    [
        ["Girdi", "Çift Hatlı Normalize CSI Zaman Serisi (2× seyreltilmiş)", "102 × 150"],
        ["Blok 1", "Conv1d(102→64, k=7) + BatchNorm1d + ReLU + MaxPool1d(2)", "64 × 75"],
        ["Blok 2", "Conv1d(64→64, k=5) + BatchNorm1d + ReLU + MaxPool1d(2)", "64 × 37"],
        ["Blok 3", "Conv1d(64→96, k=3) + BatchNorm1d + ReLU + MaxPool1d(2)", "96 × 18"],
        ["Havuzlama & Çıkış", "AdaptiveAvgPool1d(1) + Flatten + Dropout(0,3) + Linear(96→Sınıf)", "N sınıf olasılığı"],
    ],
    boyut=10
)

baslik2("4.5. Hibrit Durum Makinesi, Ortam İzi Kilidi ve 2B Konum Kestirimi")
paragraf(
    "Canlı çalışma sırasında (motor.py) sistem yalnızca anlık yapay zekâ tahminine bağlı kalmayıp üç fiziksel göstergeyi "
    "birleştirmektedir: 0,5 sn pencerede anlık hareket skoru (skor), 4,0 sn pencerede solunum ve ufak kıpırdanmaları izleyen "
    "mikro hareket (mikro) ve odadaki insan kütlesinin alt taşıyıcı dağılımında yarattığı kalıcı sapmayı ölçen Ortam İzi (ΔP):"
)
denklem("ΔP = (1 / 51) · ∑ₖ | X̂ₖ − Tₖ | × 100", 4)
paragraf(
    "Burada Tₖ oda boşken yapılan kalibrasyonda öğrenilen 51 boyutlu statik taban profilini, X̂ₖ ise anlık normalize alt "
    "taşıyıcı profilini göstermektedir. Düşme adayı algılandığında sistem takip eden 15 saniye boyunca hareketsizliği izler. "
    "Bu sürede Ortam İzi ve Mikro değerleri boş oda seviyesinin altına inerse (<0,65), odada insan kütlesi kalmadığı "
    "anlaşılarak alarm 'Odadan Çıkış' gerekçesiyle iptal edilir. Kütle içeride kalmaya devam eder ve 15 saniye boyunca hareket "
    "oluşmazsa 'ACİL: Kişi Kalkamadı' durumuna geçilerek Telegram Bot API üzerinden zaman damgalı uyarı gönderilir ve gecikme "
    "süresi olaylar.csv dosyasına kaydedilir. Yerde uzun süre hareketsiz kalan bireyin zamanla boş oda olarak öğrenilmesini "
    "(taban zehirlenmesi) önlemek için Tₖ arka plan güncellemesi son hareketten itibaren 180 saniye boyunca kilitlenir. "
    "Ayrıca bireyin koltukta sakin oturması veya yatağında uyuması sırasında sahte hareketsizlik alarmı oluşmaması için üç "
    "katmanlı koruma uygulanmıştır: (i) solunum ve küçük kıpırdanmalar (mikro ≥ 1,10) hareketsizlik sayacını otomatik sıfırlar, "
    "(ii) uzun hareketsizlik alarmı yalnızca 30 dakika (1800 sn) tam hareketsizlikte tetiklenir ve (iii) 23:00–07:00 uyku "
    "saatlerinde uzun hareketsizlik alarmı uyku moduna geçerken ani düşme tespiti 7/24 aktif kalır. "
    "İki alıcının bistatik Fresnel saçılma enerjisi ve 4 referans noktasından kaydedilen 102 boyutlu CSI parmak izi "
    "birleştirilerek 2B oda içi konum kestirimi yapılmakta ve Three.js tabanlı 3B yerel web arayüzünde görselleştirilmektedir."
)

sekil_yeri(5, "Geliştirilen yerel 3B web arayüzü (csi_web.py): Boş oda, hareket ve düşme tespiti ekran görüntüsü.")

baslik2("4.6. Verilerin Analiz ve Doğrulama Yöntemi")
paragraf(
    "Makine öğrenmesi değerlendirmesinde aynı 6 saniyelik denemeden türetilen pencerelerin hem eğitim hem test kümesine "
    "düşerek yapay olarak yüksek doğruluk üretmesini (veri sızıntısı / data leakage) kesinlikle önlemek amacıyla Deneme Bazlı "
    "5-Katlı Katmanlı Çapraz Doğrulama (StratifiedGroupKFold) kullanılmıştır. Ayrıca modelin genelleme yeteneğini sınamak "
    "üzere Farklı Oda (Leave-One-Room-Out) ve Farklı Kişi (Leave-One-Person-Out) deneyleri kurgulanmıştır. Dengesiz düşme "
    "verilerinde salt doğruluk metriği yanıltıcı olabileceğinden tüm modeller Karmaşıklık Matrisi, çıkarım süresi (ms) ve "
    "aşağıdaki istatistiksel metriklerle değerlendirilmiştir:"
)
denklem("Doğruluk = (TP + TN) / (TP + TN + FP + FN)       |       Duyarlılık (Recall) = TP / (TP + FN)", 5)
denklem("Kesinlik (Precision) = TP / (TP + FP)       |       F₁ = 2 · (Precision · Recall) / (Precision + Recall)", 6)
denklem("Yanlış Alarm Oranı (FPR) = FP / (FP + TN)", 7)
paragraf(
    "Burada TP doğru yakalanan düşme sayısını, FN kaçırılan düşme sayısını, FP düşme olmayan hareketlere verilen yanlış "
    "alarm sayısını ve TN doğru ayırt edilen normal/boş durum sayısını ifade etmektedir."
)

# =====================================================================
# 4.7. PROJE İŞ-ZAMAN ÇİZELGESİ
# =====================================================================
baslik1("Proje İş-Zaman Çizelgesi")
paragraf(
    "Projenin planlı ve ölçülebilir hedefler doğrultusunda yürütülmesi amacıyla oluşturulan "
    "iş-zaman çizelgesi Tablo 6'da sunulmuştur."
)

aylar = ["Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara", "Oca"]
is_paketleri = [
    ("1. Literatür Taraması ve Problem Tanımı",                 [0, 1, 2]),
    ("2. Donanım Temini ve 3× ESP32 Firmware Geliştirme",       [2, 3, 4]),
    ("3. Sinyal Ön İşleme (DSP) ve 3B Web Arayüzü",             [4, 5]),
    ("4. Çift Hatlı Veri Seti Toplama (Çoklu Oda ve Kişi)",     [5, 6, 7]),
    ("5. Yapay Zekâ Eğitimi (RF vs. 1D-CNN) ve 2B Konum",       [6, 7, 8]),
    ("6. Ortam İzi Kilidi, Çıkış–Düşme ve Telegram Testi",      [7, 8]),
    ("7. Bulguların Analizi ve Proje Raporu Yazımı",            [8, 9]),
]

p_cap = doc.add_paragraph()
p_cap.paragraph_format.space_before = Pt(6)
p_cap.paragraph_format.space_after = Pt(3)
p_cap.paragraph_format.keep_with_next = True
_font(p_cap.add_run("Tablo 6. "), 12, kalin=True)
_font(p_cap.add_run("Proje İş-Zaman Çizelgesi"), 12)

gt = doc.add_table(rows=2 + len(is_paketleri), cols=11)
gt.style = "Table Grid"
gt.alignment = WD_TABLE_ALIGNMENT.CENTER
gt.autofit = False


def _hucre_stili(cell, metin, dolgu=None, boyut=9, kalin=False, orta=True, renk=None, genislik_cm=None):
    if dolgu:
        cell._tc.get_or_add_tcPr().append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{dolgu}"/>'))
    cell._tc.get_or_add_tcPr().append(parse_xml(f'<w:vAlign {nsdecls("w")} w:val="center"/>'))
    if genislik_cm:
        cell.width = Cm(genislik_cm)
    cp = cell.paragraphs[0]
    cp.alignment = WD_ALIGN_PARAGRAPH.CENTER if orta else WD_ALIGN_PARAGRAPH.LEFT
    cp.paragraph_format.space_before = Pt(3)
    cp.paragraph_format.space_after = Pt(3)
    cp.paragraph_format.line_spacing = 1.0
    _font(cp.add_run(metin), boyut, kalin=kalin, renk=renk)


# Başlık hücrelerini birleştir (TÜBİTAK şablonuyla birebir)
h_is = gt.cell(0, 0).merge(gt.cell(1, 0))
_hucre_stili(h_is, "İşin Adı", dolgu="5B9BD5", boyut=10, kalin=True, renk=RGBColor(255, 255, 255), genislik_cm=6.0)

h_aylar = gt.cell(0, 1).merge(gt.cell(0, 10))
_hucre_stili(h_aylar, "AYLAR", dolgu="5B9BD5", boyut=10, kalin=True, renk=RGBColor(255, 255, 255))

for j, ay in enumerate(aylar, start=1):
    _hucre_stili(gt.cell(1, j), ay, dolgu="D9E2F3", boyut=9, kalin=True, genislik_cm=1.0)

# İş paketlerini ve mavi Gantt çubuklarını doldur
for r_idx, (ad, aktif_aylar) in enumerate(is_paketleri, start=2):
    satir_dolgu = "F2F5FA" if r_idx % 2 == 1 else "FFFFFF"
    _hucre_stili(gt.cell(r_idx, 0), ad, dolgu=satir_dolgu, boyut=9, kalin=False, orta=False, genislik_cm=6.0)
    for j in range(10):
        if j in aktif_aylar:
            _hucre_stili(gt.cell(r_idx, j + 1), "✓", dolgu="4472C4", boyut=10, kalin=True,
                         renk=RGBColor(255, 255, 255), genislik_cm=1.0)
        else:
            _hucre_stili(gt.cell(r_idx, j + 1), "", dolgu=satir_dolgu, boyut=9, genislik_cm=1.0)

sp_g = doc.add_paragraph()
sp_g.paragraph_format.space_after = Pt(6)


# =====================================================================
# 5. BULGULAR
# =====================================================================
baslik1("Bulgular")
paragraf(
    "Bu bölümde; üçlü ESP32 algılama düzeneğinin donanımsal kararlılığı, sinyal ön işleme (AGC ve Butterworth) "
    "kazanımları, altı aktivite sınıfının fiziksel CSI sinyal imzaları, tek alıcılı–çift alıcılı füzyon ile "
    "6 sınıflı–3 sınıflı yapay zekâ karşılaştırmaları ve canlı sistem testlerine ait deneysel bulgular sunulmuştur."
)


def resim_veya_yer(no, dosya_yolu, aciklama, genislik_cm=11.5):
    """sonuclar/ klasöründe PNG varsa doğrudan Word'e gömer, yoksa gri kutu bırakır."""
    if os.path.isfile(dosya_yolu):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.keep_with_next = True
        p.add_run().add_picture(dosya_yolu, width=Cm(genislik_cm))
        pc = doc.add_paragraph()
        pc.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pc.paragraph_format.space_after = Pt(6)
        _font(pc.add_run(f"Şekil {no}. "), 11, kalin=True)
        _font(pc.add_run(aciklama), 11, italik=True)
    else:
        sekil_yeri(no, aciklama)


baslik2("5.1. Donanım Kararlılığı ve Sinyal Ön İşleme Bulguları")
paragraf(
    "Gerçek oda ortamında yapılan ölçümlerde, verici (TX) düğümünde sabit 802.11n MCS0 HT20 modülasyonu ve micros() "
    "zamanlaması kullanıldığında her iki alıcıda (RX1 aktif istemci ve RX2 pasif sniffer) 100–104 Hz kararlı paket "
    "akışı sağlanmış ve FreeRTOS kuyruk yapısıyla seri port aktarımında paket taşması sıfırlanmıştır. ESP32 CSI "
    "tamponunda 0. ve 1. alt taşıyıcıların donanımsal olarak sabit (std = 0) kaldığı gözlemlenerek bu indeksler ile "
    "koruma bantları (27–37) ayıklanmış ve iki alıcıdan toplam 102 aktif alt taşıyıcı elde edilmiştir. Paket bazlı "
    "AGC normalizasyonu uygulandığında boş oda arka plan gürültüsünün yaklaşık 7 kat azaldığı tespit edilmiş; boş oda "
    "ile hareketli durumlar her iki yapay zekâ modelinde de %100,0 doğrulukla (sıfır yanlış sınıflandırma) ayrılmıştır."
)

baslik2("5.2. Aktivite Sınıflarının Fiziksel Sinyal İmzaları")
paragraf(
    "Çift alıcılı 60 gerçek pilot denemeden (277 pencere) elde edilen fiziksel CSI özellik ortalamaları Tablo 7'de "
    "sunulmuştur. Deneysel veriler, düşme hareketinin kuramsal olarak beklenen beş fiziksel imzasının tamamının "
    "düşük maliyetli ESP32 donanımında net biçimde yakalandığını göstermiştir: Düşme sınıfı, tüm sınıflar içinde "
    "en yüksek birleşik tepe enerjisine (3,780), ikinci alıcıda en yüksek enerjiye (2,693), en kısa darbe süresine "
    "(0,660 sn), hareket sınıfları arasında en yüksek 6–10 Hz Doppler frekans enerjisine (0,084) ve darbe sonrası "
    "en düşük son 1 saniye hareket oranına (0,320) sahiptir."
)

tablo_ekle(
    7,
    "Gerçek Çift Alıcılı CSI Verilerinde Aktivite Sınıflarının Ortalama Fiziksel Özellikleri (60 Deneme, 277 Pencere)",
    ["Sınıf", "Birleşik Tepe Enerjisi", "Baskın Hat Tepe", "2. Alıcı (RX2) Tepe",
     "Yüksek Enerji Süresi (sn)", "6–10 Hz Bant Enerjisi", "Son 1 sn Hareket Oranı"],
    [
        ["bos (Boş Oda)",      "0,866", "0,866", "0,545", "2,951", "0,288*", "0,793"],
        ["yurume (Yürüme)",    "3,392", "3,306", "2,514", "0,976", "0,079",  "0,482"],
        ["oturma (Oturma)",    "2,923", "2,906", "2,096", "0,825", "0,075",  "0,361"],
        ["yatma (Yatma)",      "3,348", "3,269", "2,101", "0,965", "0,053",  "0,409"],
        ["diger (Zor Neg.)",   "3,727", "3,611", "2,006", "0,797", "0,060",  "0,343"],
        ["dusme (DÜŞME)",      "3,780", "3,516", "2,693", "0,660", "0,084",  "0,320"],
    ],
    boyut=9
)
paragraf(
    "*Not: Boş odada hareket enerjisi bulunmadığından normalize 6–10 Hz bandı beyaz termal gürültünün düz spektrumunu "
    "yansıtmaktadır. Özellikle 'diger' sınıfında 2. alıcı enerjisi 2,006 iken düşmede 2,693'e yükselmesi, çift hatlı "
    "üçgen mimarinin düşmeyi yerel hareketlerden ayırmadaki katkısını doğrulamaktadır."
)

baslik2("5.3. Pilot Aşama: Tek–Çift Alıcı Füzyonu ve 6 Sınıf – 3 Sınıf Karşılaştırma Bulguları")
paragraf(
    "Veri setinin geliştirilme sürecinde yapılan aşamalı deneylerin 5-katlı deneme bazlı çapraz doğrulama "
    "(StratifiedGroupKFold) sonuçları Tablo 8'de özetlenmiştir. İlk olarak, 18 tek alıcılı kayıt ile 60 çift alıcılı "
    "kaydın karıştırıldığı 78 denemelik havuzdan tek alıcılı kayıtlar çıkarılıp saf 60 çift alıcılı veriyle eğitim "
    "yapıldığında; Random Forest modelinde yanlış alarm oranı %11,5'ten %4,1'e (yaklaşık 2,8 kat) gerilemiş, 1D-CNN "
    "modelinde ise düşme duyarlılığı %34,1'den %48,5'e yükselirken yanlış alarm oranı %11,8'den %5,7'ye düşmüştür. "
    "Ayrıca Random Forest öznitelik önemi analizinde en ayırt edici 1. (%5,3) ve 3. (%3,3) özniteliklerin ikinci "
    "alıcıya (yardimci_e_ort ve yardimci_e_yuksek_sure) ait olması, pasif sniffer ikinci alıcının sınıflandırma "
    "gücüne doğrudan katkı sağladığını kanıtlamıştır."
)
paragraf(
    "Karmaşıklık matrisleri incelendiğinde, 6 sınıflı kurguda hataların büyük çoğunluğunun düşme sınıfından değil; "
    "oturma (%10,9), yatma (%10,0) ve diğer/eğilme (%4,2) sınıflarının 2,4 GHz CSI genliğinde fiziksel olarak "
    "birbirine çok benzemesinden kaynaklandığı belirlenmiştir. Bu bilimsel bulgu doğrultusunda söz konusu günlük "
    "hareketler 'Normal Hareket' çatısında birleştirilerek 3 sınıflı (Boş Oda / Normal Hareket / Düşme) deney "
    "yapıldığında; genel doğruluk RF'de %88,1'e, CNN'de %84,5'e yükselmiştir. Pilot setteki 5,3:1 sınıf "
    "dengesizliğini (176 Normal / 33 Düşme) gidermek için maliyet duyarlı sınıf ağırlıklandırması ve düzenlileştirme "
    "(min_samples_leaf=5, düşme ağırlığı=10×) uygulandığında ise Random Forest modelinde düşme duyarlılığı %18,2'den "
    "%45,5'e (2,5 kat) yükselirken genel doğruluk %87,0, Makro F1 skoru %78,4 ve yanlış alarm oranı %7,4 olarak "
    "ölçülmüştür."
)

tablo_ekle(
    8,
    "Pilot Aşama (Aşama 1) Deneysel Karşılaştırma Bulguları (5-Katlı Deneme Bazlı Çapraz Doğrulama)",
    ["Deney Kurulumu", "Model", "Doğruluk", "Makro F1", "Düşme Duyarlılığı", "Yanlış Alarm", "Çıkarım"],
    [
        ["78 Karma (18 Tek + 60 Çift) · 6 Sınıf", "RF (54 Öz.)",   "%50,3", "%37,4", "%43,2", "%11,5", "13,08 ms"],
        ["78 Karma (18 Tek + 60 Çift) · 6 Sınıf", "1D-CNN (102K)", "%51,7", "%39,8", "%34,1", "%11,8", "0,71 ms"],
        ["60 Saf Çift Alıcı · 6 Sınıf",           "RF (54 Öz.)",   "%52,7", "%41,1", "%42,4", "%4,1",  "11,85 ms"],
        ["60 Saf Çift Alıcı · 6 Sınıf",           "1D-CNN (102K)", "%57,0", "%45,1", "%48,5", "%5,7",  "0,40 ms"],
        ["60 Saf Çift Alıcı · 3 Sınıf* (Ham)",    "RF (54 Öz.)",   "%88,1", "%72,6", "%18,2**", "%2,5", "11,85 ms"],
        ["60 Saf Çift Alıcı · 3 Sınıf* (Ağırlıklı)", "RF (54 Öz.)", "%87,0", "%78,4", "%45,5", "%7,4", "19,01 ms"],
        ["60 Saf Çift Alıcı · 3 Sınıf* (Ağırlıklı)", "1D-CNN (102K)", "%84,5", "%75,7", "%42,4", "%9,8", "0,62 ms"],
    ],
    boyut=9
)
paragraf(
    "*3 Sınıf: Boş Oda, Normal Hareket (yürüme+oturma+yatma+diğer), Düşme. "
    "**Ham RF modelinde 176 Normal / 33 Düşme (5,3:1) dengesizliği nedeniyle duyarlılık düşmüş; maliyet duyarlı "
    "ağırlıklandırmayla (min_samples_leaf=5, düşme=10×) Makro F1 %78,4'e ve düşme duyarlılığı %45,5'e yükselmiştir."
)

resim_veya_yer(6, os.path.join(config.SONUC_KLASORU, "karmasiklik_CNN_karisik.png"),
               "Çift alıcılı 1D-CNN modeline ait deneme bazlı 5-katlı çapraz doğrulama karmaşıklık matrisi.", 10.5)
resim_veya_yer(7, os.path.join(config.SONUC_KLASORU, "oznitelik_onemi.png"),
               "Random Forest modelinde en yüksek ayırt ediciliğe sahip ilk 12 çift hat özniteliği.", 11.0)

baslik2("5.4. Genişletilmiş Dengeli Veri Seti ve Genelleme (Farklı Kişi / Oda) Bulguları")
paragraf(
    "[BURASI NİHAİ 180+ KAYIT EĞİTİMİNDEN SONRA DOLDURULACAK: Pilot aşamadaki sınıf dengesizliğini gidermek ve "
    "yüksek SNR (1,5 m üçgen, -65 dBm ve üzeri) elde etmek amacıyla toplanan dengeli veri seti ile farklı kişi "
    "(Leave-One-Person-Out) ve farklı oda (Leave-One-Room-Out) genelleme deney sonuçları Tablo 9'da verilmiştir.]"
)

tablo_ekle(
    9,
    "Genişletilmiş Veri Seti, Farklı Kişi ve Farklı Oda Genelleme Bulguları (Nihai Ölçümler)",
    ["Deney Protokolü", "Model", "Doğruluk", "Makro F1", "Düşme Duyarlılığı", "Yanlış Alarm", "Çıkarım"],
    [
        ["Karışık 5-Katlı (Dengeli Set · 3 Sınıf)", "RF (54 Öz.)",   "[%...]", "[%...]", "[%...]", "[%...]", "[... ms]"],
        ["Karışık 5-Katlı (Dengeli Set · 3 Sınıf)", "1D-CNN (102K)", "[%...]", "[%...]", "[%...]", "[%...]", "[... ms]"],
        ["Farklı Kişi Genellemesi (--deney kisi)",  "RF / 1D-CNN",   "[%...]", "[%...]", "[%...]", "[%...]", "—"],
        ["Farklı Oda Genellemesi (--deney oda)",    "RF / 1D-CNN",   "[%...]", "[%...]", "[%...]", "[%...]", "—"],
    ],
    boyut=9
)

baslik2("5.5. Canlı Sistem, Ortam İzi Kilidi, 2B Konum ve Bildirim Gecikmesi Bulguları")
paragraf(
    "Geliştirilen yerel 3B web arayüzü (csi_web.py) ve hibrit tespit motoru (motor.py) gerçek zamanlı olarak test "
    "edilmiştir. 1D-CNN modelinin pencere başına 0,62 ms, Random Forest modelinin ise 19,01 ms çıkarım süresiyle "
    "saniyede 2 karar (0,5 sn adım) üreten canlı sistemin gerçek zamanlı sınırlarının çok altında kaldığı görülmüştür. "
    "Ayrıca 4 referans noktasından (TX Önü, Orta, RX1 Önü, RX2 Önü) kaydedilen 102 boyutlu CSI parmak izi ile canlı "
    "2B bölge kestirimi doğrulanmıştır. Canlı senaryo testlerine ait özet metrikler Tablo 10'da sunulmuştur."
)

tablo_ekle(
    10,
    "Canlı Sistem, Ortam İzi Kilidi ve Acil Bildirim Test Bulguları",
    ["Test Senaryosu", "Ölçülen Parametre", "Elde Edilen Sonuç"],
    [
        ["Boş Oda Kararlılığı", "66 sn boyunca yanlış hareket alarmı", "0 yanlış alarm (Ortalama skor: 0,40 < 1,00)"],
        ["Gerçek Zamanlı Çıkarım Hızı", "1 pencere sınıflandırma süresi", "1D-CNN: 0,62 ms | Random Forest: 19,01 ms"],
        ["Odadan Hızlı Çıkış (Ortam İzi Kilidi)", "Çıkış sonrası yanlış düşme iptali", "[... / 10 testte doğru iptal — test edip yazınız]"],
        ["Düşme → Telegram Bildirimi (olaylar.csv)", "Uçtan uca bildirim gecikmesi", "[Ortalama ... sn — Telegram testi sonrası yazınız]"],
        ["2B Oda İçi Bölge Kestirimi (4 Bölge)", "Doğru bölge tespit oranı", "[... / 20 test — 4 noktada test edip yazınız]"],
    ],
    boyut=10
)

# =====================================================================
# 6. SONUÇ VE TARTIŞMA
# =====================================================================
baslik1("Sonuç ve Tartışma")

paragraf(
    "Bu projede; kamera, mikrofon veya giyilebilir sensör kullanmadan, yalnızca üç adet düşük maliyetli ESP32 "
    "mikrodenetleyicisi arasındaki Wi-Fi Kanal Durum Bilgisi (CSI) yansımalarını işleyerek yalnız yaşayan yaşlı "
    "bireylerde düşme, düşme sonrası hareketsizlik ve iki boyutlu oda içi konum tespiti yapan 'Kamerasız Göz' "
    "sistemi geliştirilmiş ve gerçek oda ortamında deneysel olarak değerlendirilmiştir. Elde edilen bulgular, "
    "araştırma problemleri ve güncel literatür ışığında beş ana eksende yorumlanmaktadır:"
)

madde("Donanımsal Kararlılık ve Sinyal Ön İşlemenin Rolü: ",
      "Hernandez ve Bulut (2023) tarafından uç cihazlarda Wi-Fi algılamanın temel engelleri arasında gösterilen "
      "donanımsal kazanç sıçramaları (AGC) ve komşu ağ parazitleri, bu çalışmada sabit 802.11n MCS0 HT20 yayını, "
      "MAC adres filtrelemesi, geçersiz ilk iki alt taşıyıcının (first_word_invalid) ayıklanması ve paket bazlı "
      "AGC normalizasyonuyla aşılmıştır. AGC normalizasyonunun boş oda gürültüsünü yaklaşık 7 kat azaltması ve "
      "her iki modelin de boş oda ile hareketli durumu %100,0 doğrulukla ayırabilmesi, ucuz IoT donanımlarının "
      "doğru sinyal işleme hattıyla güvenilir birer fiziksel sensöre dönüştürülebileceğini kanıtlamaktadır. Ayrıca "
      "gerçek deneylerde RSSI seviyesinin -75/-80 dBm bandından -65 dBm ve üzerine çekilmesinin sinyal-gürültü "
      "oranını (SNR) ve hareket ayrımını doğrudan iyileştirdiği gözlemlenmiştir.")

madde("Çift Alıcılı (Pasif Sniffer) Mimarinin Kör Açı ve Yanlış Alarma Etkisi: ",
      "Literatürde Vejju ve Rao (2026) çift ESP32 alıcıyı yalnızca insan varlığı tespiti için kullanmıştır. "
      "Bu çalışmada ikinci alıcı (RX2), ağ trafiğini bozmayan pasif sniffer olarak yapılandırılıp 102 kanallı "
      "baskın/yardımcı hat füzyonuyla düşme tespitine ve 2B konum kestirimine taşınmıştır. Karma 78 denemeden "
      "eski 18 tek alıcılı kayıt çıkarılıp saf çift alıcılı 60 kayıtla eğitim yapıldığında Random Forest yanlış "
      "alarm oranının %11,5'ten %4,1'e (2,8 kat) gerilemesi, 1D-CNN düşme duyarlılığının %34,1'den %48,5'e "
      "çıkması ve öznitelik öneminde 2. alıcıya ait 'yardimci_e_ort' (%5,3) ile 'yardimci_e_yuksek_sure' (%3,3) "
      "özniteliklerinin ilk üçte yer alması, çift hatlı üçgen geometrinin Fresnel kör açısını azaltmada etkili "
      "olduğunu somut biçimde doğrulamıştır. Fiziksel özellik analizinde de düşme anında 2. alıcı enerjisinin "
      "(2,693) yerel 'diğer' hareketlere (2,006) kıyasla belirgin biçimde yükselmesi, düşmenin çok yönlü hacimsel "
      "etkisini göstermektedir.")

madde("6 Sınıflı ve 3 Sınıflı Kurguların Karşılaştırılması ve 'Doğruluk Tuzağı' Analizi: ",
      "Pilot deneylerde 6 sınıflı karmaşıklık matrisleri incelendiğinde, oturma (%10,9), yatma (%10,0) ve "
      "eğilme/hızlı durma (%4,2) sınıflarının 2,4 GHz CSI genliğinde fiziksel olarak yoğun biçimde örtüştüğü "
      "görülmüştür. Buna karşılık düşme sınıfı; en yüksek birleşik enerji (3,780), en kısa darbe süresi (0,660 sn), "
      "en yüksek 6–10 Hz Doppler enerjisi (0,084) ve darbe sonrası en düşük son 1 saniye hareket oranı (0,320) ile "
      "fiziksel olarak ayrışmaktadır. Yaşlı bakımında sistemin oturma ile eğilmeyi değil, düşme ile normal günlük "
      "hareketleri ayırması gerektiğinden sınıfların 3 ana kategoriye (Boş Oda / Normal Hareket / Düşme) "
      "indirgenmesi ve maliyet duyarlı ağırlıklandırma uygulanması Random Forest Makro F1 skorunu %41,1'den %78,4'e "
      "(genel doğruluk %87,0, düşme duyarlılığı %45,5), 1D-CNN doğruluğunu ise %84,5'e taşımıştır. Bununla birlikte pilot "
      "setteki 5,3:1 sınıf dengesizliğinin (176 Normal / 33 Düşme) ağırlıksız Random Forest modelinde genel doğruluğu "
      "%88,1 gösterirken düşme duyarlılığını %18,2'ye bastırması, dengesiz acil durum verilerinde yalnızca 'Doğruluk' "
      "metriğine bakmanın yanıltıcı olduğunu ve Duyarlılık (Recall) ile dengeli örneklem sayısının hayati önem taşıdığını "
      "bilimsel olarak ortaya koymuştur. [Nihai 180+ dengeli veri seti eğitimi tamamlandığında Tablo 9'daki nihai düşme "
      "duyarlılığı, F1 skoru ve farklı kişi/oda genelleme yorumu bu cümlenin yerine yazılacaktır.]")

madde("Hafif 1D-CNN ile Random Forest Kıyaslaması ve Gerçek Zamanlı Uygulanabilirlik: ",
      "Stenbom (2026) parazit altında Random Forest'ın dayanıklılığını, Sharma vd. (2026) ise derin artık yoğun "
      "ağların yüksek temsil gücünü vurgulamıştır. Çalışmamızda geliştirilen ~60 bin parametreli hafif 1D-CNN "
      "modeli pencere başına yalnızca 0,40 ms çıkarım süresiyle Random Forest'tan (11,85 ms) yaklaşık 30 kat daha "
      "hızlı çalışmış ve 500 ms'lik canlı karar adımına rahatlıkla sığmıştır. Toplam ~910 TL donanım maliyetiyle, "
      "üretimi durmuş Intel 5300 kartlarına dayanan klasik sistemlere (Wang vd., 2017; Palipana vd., 2018) kıyasla "
      "ekonomik ve sürdürülebilir bir yerel alternatif sunulmuştur.")

madde("Odadan Çıkış Ayrımı ve Sistemin Sınırlılıkları: ",
      "Geliştirilen Ortam İzi (ΔP) kilidi ve 180 saniyelik taban zehirlenmesi koruması, yalnızca anlık hareket "
      "skoru kullanan sistemlerdeki 'odadan çıkış = düşme' ve 'yerdeki kişiyi arka plan sanma' sorunlarına çözüm "
      "getirmiştir. Bununla birlikte çalışmanın üç temel fiziksel sınırlılığı dürüstçe tespit edilmiştir: "
      "(i) Aynı algılama üçgeninde birden fazla kişinin veya iri evcil hayvanların eşzamanlı hareket etmesi çoklu "
      "yol girişimini artırarak sınıflandırma başarımını düşürmektedir (sistem öncelikli olarak yalnız yaşayan "
      "bireyler için uygundur); (ii) Banyo/oda kapısının kalibrasyon anındaki konumundan farklı (tam açık veya "
      "tam kapalı) bırakılması statik Ortam İzi profilini kaydırabilmektedir; (iii) Chen, Zhou ve Lin (2023) "
      "tarafından da vurgulanan ortam değişimi (domain shift) nedeniyle cihaz yeni bir odaya taşındığında 10 "
      "saniyelik boş oda kalibrasyonunun yenilenmesi gerekmektedir.")

# =====================================================================
# 7. ÖNERİLER
# =====================================================================
baslik1("Öneriler")
paragraf(
    "Bu çalışmada gerçek donanım üzerinde elde edilen deneyimler ve tespit edilen fiziksel sınırlılıklar "
    "doğrultusunda, Wi-Fi CSI tabanlı temassız algılama alanında benzer çalışmalar yapacak araştırmacılara ve "
    "geliştiricilere şu teknik öneriler sunulmaktadır:"
)

madde("Donanım, Anten ve Frekans Bandı Optimizasyonu: ",
      "ESP32 ile CSI tabanlı çalışma yapacak araştırmacıların, geçersiz ilk iki alt taşıyıcıyı (first_word_invalid) "
      "ve AGC kazanç sıçramalarını ön işleme aşamasında mutlaka temizlemeleri gerekmektedir. Ayrıca devre kartlarının "
      "metal yüzeylerden ve breadboard şeritlerinden uzaklaştırılarak antenlerin dik/paralel konumlandırılması "
      "sinyal-gürültü oranını belirgin biçimde artıracaktır. İleri çalışmalarda harici anten girişli (U.FL/IPEX) "
      "ESP32-S3 kartlarına veya 5 GHz bandı ile yeni nesil IEEE 802.11bf uyumlu yongalara geçilerek daha yüksek "
      "uzamsal çözünürlük elde edilmesi önerilmektedir.")

madde("Veri Seti Dengesi ve Sızıntısız Doğrulama Protokolü: ",
      "Düşme tespitinde veri setine mutlaka 'zor negatifler' (hızlı oturma, eğilme, ani durma, odadan çıkış) "
      "eklenmeli ve 'Doğruluk Tuzağı'ndan kaçınmak için düşme örnek sayısı diğer sınıflarla dengeli tutulmalıdır. "
      "Pencere süresinin 4,0 sn bandında seçilmesi düşme sonrası hareketsizlik imzasını güçlendirmektedir. "
      "Değerlendirme aşamasında ise aynı denemeden çıkan pencerelerin eğitim ve test kümelerine karışmaması için "
      "deneme bazlı çapraz doğrulama (StratifiedGroupKFold) ile farklı oda/kişi testlerinin standart hâle "
      "getirilmesi önerilir.")

madde("Kapı Değişimi ve Çoklu Kişi Sınırlılığı İçin Hibrit Yaklaşımlar: ",
      "Banyo veya oda kapısının açık/kapalı konum değişiminin statik Ortam İzi profilini etkilemesini önlemek "
      "amacıyla sistemin hem 'kapı açık' hem 'kapı kapalı' iki ayrı taban profili öğrenmesi veya kapı pervazına "
      "düşük maliyetli bir manyetik kontak sensörü (Reed Switch) entegre edilmesi güvenilirliği daha da "
      "artıracaktır. Aynı ortamda birden fazla bireyin bulunduğu senaryolar için üçüncü bir pasif alıcı düğüm "
      "eklenmesi veya 60 GHz mmWave radar sensörleriyle sensör füzyonu yapılması gelecek çalışmalar için önerilmektedir.")

madde("Bilgisayarsız Uçta Yapay Zekâ (Edge AI / TinyML) Dönüşümü: ",
      "Bu projede geliştirilen hafif 1D-CNN modelinin (0,40 ms çıkarım süresi) INT8 kuantizasyon ve ESP-DL / "
      "TensorFlow Lite Micro araçlarıyla sıkıştırılarak doğrudan bir ESP32-S3 veya Raspberry Pi Zero 2 W kartı "
      "üzerinde çalıştırılmasıyla sistemin bilgisayar bağımlılığı tamamen ortadan kaldırılarak prize tak-çalıştır "
      "ticari bir ürüne dönüştürülmesi önerilmektedir.")

madde("Hassas Güvenlik, Kurcalanma ve Hırsızlık Erken Uyarı Sistemlerine Uyarlama: ",
      "Sistemde geliştirilen 'Ortam İzi (Statik Profil Sapması)' ve 102 kanallı CSI parmak izi mekanizması "
      "yalnızca insan düşmesini değil, elektromanyetik alandaki herhangi bir nesnenin yerinden oynatılmasını, "
      "yaklaşılmasını veya kaldırılmasını da karanlıkta ve görüş hattı dışında algılayabilmektedir. Bu nedenle "
      "geliştirilen mimarinin; müzelerdeki tarihî eser vitrinleri, kasa ve arşiv odaları, sunucu/veri merkezi "
      "kabinleri ile hassas laboratuvar ekipmanlarının korunmasında, kamera lensinin kapatılması gibi fiziksel "
      "sabotajlara dayanıklı temassız 'kurcalanma ve çalınma erken uyarı sistemi' olarak da uyarlanması "
      "önerilmektedir.")


      

# =====================================================================
# 5. KAYNAKÇA TASLAĞI
# =====================================================================
baslik1("Kaynaklar")
kaynaklar = [
    "Chen, C., Song, H., Li, Q., Meneghello, F., Restuccia, F., & Cordeiro, C. (2023). Wi-Fi sensing based on IEEE 802.11bf. IEEE Communications Magazine, 61(1), 121–127.",
    "Chen, C., Zhou, G., & Lin, Y. (2023). Cross-domain WiFi sensing with channel state information: A survey. ACM Computing Surveys, 55(11), Article 230.",
    "Espressif Systems. ESP-CSI: Channel State Information Framework. Erişim adresi: https://github.com/espressif/esp-csi",
    "Hernandez, S. M., & Bulut, E. (2020). Lightweight and standalone IoT based WiFi sensing for active repositioning and mobility. IEEE 21st International Symposium on A World of Wireless, Mobile and Multimedia Networks (WoWMoM).",
    "Hernandez, S. M., & Bulut, E. (2023). WiFi sensing on the edge: Signal processing techniques and challenges [Google Scholar'dan tam alt başlığı ekleyiniz]. IEEE Communications Surveys & Tutorials, 25(1), 46–70.",
    "Ma, Y., Zhou, G., & Wang, S. (2019). WiFi sensing with channel state information: A survey. ACM Computing Surveys, 52(3), Article 46, 1–36.",
    "[Omni-Sense Yazar Soyadı, Baş Harf. (Yıl)]. Omni-Sense: Privacy-preserving elderly patient activity monitoring and fall detection via local Wi-Fi channel state information processing. [Dergi/Konferans adını ekleyiniz].",
    "Palipana, S., Rojas, D., Agrawal, P., & Pesch, D. (2018). FallDeFi: Ubiquitous fall detection using commodity Wi-Fi devices. Proceedings of the ACM on Interactive, Mobile, Wearable and Ubiquitous Technologies (IMWUT), 1(4), Article 155.",
    "Sharma, D., Simha, J. B., & Agarwal, R. (2026). Fall detection using Wi-Fi signals: Adaptive residual dense network. Proceedings of the Second [Tam konferans/kitap adını ekleyiniz].",
    "Stenbom, S. (2026). Fall detection using random forest under Wi-Fi interference [Tez/Rapor türünü ekleyiniz]. DiVA Portal.",
    "Strohmayer, J., & Kampel, M. (2023). WiFi CSI-based long-range through-wall human activity recognition with the ESP32. International Conference on Computer Vision Systems (ICVS 2023).",
    "Vejju, S., & Rao, N. V. K. (2026). CNN-LSTM-based human presence detection using Wi-Fi CSI on dual ESP32 receivers. 2026 6th International Conference on [Tam konferans adını ekleyiniz].",
    "Wang, H., Zhang, D., Wang, Y., Ma, J., Wang, Y., & Li, S. (2017). RT-Fall: A real-time and contactless fall detection system with commodity WiFi devices. IEEE Transactions on Mobile Computing, 16(2), 511–526.",
    "Wang, W., Liu, A. X., Shahzad, M., Ling, K., & Lu, S. (2015). Understanding and modeling of WiFi signal based human activity recognition. Proceedings of ACM MobiCom '15, 65–76.",
    "Wang, Y., Wu, K., & Ni, L. M. (2017). WiFall: Device-free fall detection by wireless networks. IEEE Transactions on Mobile Computing, 16(2), 581–594.",
    "World Health Organization (WHO). (2021). Falls — Key Facts. Erişim adresi: https://www.who.int/news-room/fact-sheets/detail/falls",
    "Yang, J., Chen, X., Zou, H., Lu, C. X., Wang, D., Sun, S., & Xie, L. (2023). SenseFi: A library and benchmark on deep-learning-empowered WiFi human sensing. Patterns, 4(3).",
    "Yousefi, S., Narui, H., Dayal, S., Ermon, S., & Valaee, S. (2017). A survey on behavior recognition using WiFi channel state information. IEEE Communications Magazine, 55(10), 98–104.",
]
for k in kaynaklar:
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(1.0)
    p.paragraph_format.first_line_indent = Cm(-1.0)  # APA asılı girinti
    p.paragraph_format.line_spacing = 1.0
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    _font(p.add_run(k), 12)

# =====================================================================
# 8. EKLER VE BAŞVURU SİSTEMİ (EK BELGELER) LİSTESİ
# =====================================================================
doc.add_page_break()
baslik1("Ekler")
paragraf(
    "Proje raporunun 20 sayfalık sayfa sınırını aşmaması amacıyla; kapsamlı gömülü sistem ve Python kaynak kodları, "
    "imzalı aydınlatılmış onam formları ile ayrıntılı deney ve gecikme kayıtları TÜBİTAK başvuru sisteminin "
    "EK BELGELER bölümüne yüklenmiştir. Rapor içinde ve EK BELGELER kısmında sunulan eklerin listesi Tablo 11'de "
    "verilmiş olup, Ek 1 (Gönüllü ve Veli Aydınlatılmış Onam Formu Şablonu) bir sonraki sayfada yer almaktadır."
)

tablo_ekle(
    11,
    "Proje Ekleri ve Başvuru Sistemi (EK BELGELER) Bölümüne Yüklenen Dosyalar Listesi",
    ["Ek No", "Ek Belgenin Adı", "İçerik Özeti", "Sunulduğu Yer"],
    [
        ["Ek 1", "Gönüllü ve Veli Aydınlatılmış Onam Formu",
         "Sağlıklı gönüllü öğrenciler ve velilerinden alınan etik/güvenlik onam formu şablonu ve imzalı kopyaları",
         "Şablon: Rapor (Ek 1) | İmzalı kopyalar: EK BELGELER"],
        ["Ek 2", "Gömülü Sistem (ESP32) ve Python Tam Kaynak Kodları",
         "tx_verici.ino, rx_alici.ino, rx2_alici.ino, config.py, csi_ortak.py, motor.py, modeller.py, egit.py, csi_web.py",
         "Başvuru Sistemi (EK BELGELER)"],
        ["Ek 3", "Ayrıntılı Deney Raporları ve Canlı Gecikme Kayıtları",
         "rapor_karisik.json, rapor_oda.json, rapor_kisi.json, kalibrasyon.json, konum_parmakizi.json ve olaylar.csv",
         "Başvuru Sistemi (EK BELGELER)"],
        ["Ek 4", "Deney Ortamı ve Canlı Çalışma Kanıt Görselleri",
         "3× ESP32 kurulumu, jimnastik minderi testleri ve 3B web arayüzü / Telegram bildirim ekran görüntüleri",
         "Başvuru Sistemi (EK BELGELER)"],
    ],
    boyut=9
)

# --- EK 1: AYRI SAYFADAN BAŞLAYAN İMZALANABİLİR AYDINLATILMIŞ ONAM FORMU ---
doc.add_page_break()
baslik1("Ek 1. Gönüllü Katılımcı ve Veli Aydınlatılmış Onam Formu (Örnek)")

paragraf("Kamerasız Göz: Çift Alıcılı Wi-Fi CSI ve Yapay Zekâyla Düşme ve Hareketsizlik Tespiti",
         kalin_on="Proje Adı: ")
paragraf("Zonguldak Mesleki ve Teknik Anadolu Lisesi (TÜBİTAK 2204-A Lise Öğrencileri Araştırma Projeleri)",
         kalin_on="Kurum / Program: ")

paragraf(
    "Sayın Katılımcı / Sayın Veli,\n"
    "Bu çalışma, yalnız yaşayan yaşlı bireylerde ev içi düşmelerin kamera ve giyilebilir sensör kullanılmadan, "
    "yalnızca düşük güçlü Wi-Fi radyo sinyallerindeki (CSI) yansımalarla tespit edilmesi amacıyla yürütülen bir "
    "bilimsel araştırma projesidir. Çalışmaya katılımınız tamamen gönüllülük esasına dayanmaktadır."
)
madde("Kayıt ve Mahremiyet Güvencesi: ",
      "Veri toplama sırasında hiçbir kamera, fotoğraf veya mikrofon kaydı alınmamaktadır. Yalnızca ESP32 kartları "
      "arasındaki sayısal Wi-Fi sinyal genlik verileri kaydedilmekte; dosya adlarında gerçek isim yerine anonim "
      "katılımcı kodu (örn. kisi1, kisi2) kullanılmaktadır.")
madde("Fiziksel ve Elektromanyetik Güvenlik: ",
      "Düşme simülasyonları dışarıdan herhangi bir insan denek, hasta veya yaşlı katılımcı kullanılmamış; hiçbir "
      "anket, ölçek, kamera veya ses kaydı alınmamıştır. Sistemin donanım kalibrasyonu ve model doğrulama kayıtları, "
      "kalın jimnastik minderi üzerinde danışman öğretmen gözetiminde yalnızca proje ekibi üyeleri tarafından "
      "prototip performans testi kapsamında gerçekleştirilmiştir.  Kullanılan ESP32 kartları standart 2,4 GHz ev "
      "Wi-Fi sınırları (<20 dBm / 100 mW) içinde çalışmakta olup ek bir sağlık riski oluşturmamaktadır.")
madde("Çekilme Hakkı: ",
      "Katılımcı veya veli, deneyin herhangi bir aşamasında hiçbir gerekçe göstermeksizin çalışmadan çekilebilir "
      "ve kendisine ait sayısal kayıtların silinmesini talep edebilir.")

paragraf(
    "Yukarıdaki bilgileri okudum, anladım ve çocuğumun / kendimin bu bilimsel araştırma kapsamında yalnızca "
    "anonim Wi-Fi sinyal verilerinin toplanmasına gönüllü olarak onay veriyorum."
)

tablo_ekle(
    12,
    "Gönüllü Katılımcı, Veli ve Danışman Öğretmen İmza Bölümü",
    ["Katılımcı (Kod / Ad Soyad)", "Veli Ad Soyad (18 Yaş Altı İçin)", "Danışman Öğretmen"],
    [
        ["Ad Soyad / Kod: ......................\n\nTarih: .... / .... / 202..\n\nİmza:",
         "Ad Soyad: ..............................\n\nTarih: .... / .... / 202..\n\nİmza:",
         "Ad Soyad: ..............................\n\nTarih: .... / .... / 202..\n\nİmza:"],
    ],
    boyut=10
)

cikti = os.path.abspath("Kamerasiz_Goz_2204A_Rapor.docx")
doc.save(cikti)
print(f"BASARILI! Word dosyan olusturuldu -> {cikti}")

